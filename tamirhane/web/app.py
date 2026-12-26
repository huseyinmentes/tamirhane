"""The web server: a thin HTTP face over the event log, and the worker that runs the jobs opened from the page.

The pages only ever read: what a job looks like is worked out from its events
(see views.py). The two things a person can change are opening a job and
deciding on a delivered one.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import queue
import subprocess
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterable, Mapping
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from tamirhane.llm.base import Runner
from tamirhane.models import CLAUDE_KEYS, ModelSpec, build_runner, load_models
from tamirhane.orchestrator import MODES, Orchestrator
from tamirhane.recipe import RecipeError
from tamirhane.records import ARCHIVE, unpack
from tamirhane.runtime import Runtime
from tamirhane.store import ACTIVE, OVER, Event, Job, Store
from tamirhane.tasks import load_tasks
from tamirhane.tree import GitError
from tamirhane.web.door import OnlyThisComputer
from tamirhane.web.note import evidence_note
from tamirhane.web.views import board_row, evidence, measured, scoreboard

log = logging.getLogger("tamirhane.web")
STATIC = Path(__file__).parent / "static"
BATCH = 500  # events sent per read
KEEP_ALIVE_S = 15.0
DETAIL_CHARS = 500


class NewJob(BaseModel):
    model: str
    mode: str = "team"
    planner: bool = True
    reviewer: bool = True
    second: str | None = None  # a second model that looks at the change that stands
    task_id: str | None = None  # either a task of the measurement set ...
    recipe: str | None = None  # ... or any report on a repository that has a recipe
    base_commit: str | None = None
    title: str | None = None
    statement: str | None = None


class Decision(BaseModel):
    note: str = ""


class JobQueue:
    """Runs the opened jobs in background threads, `workers` at a time, in the order they were opened."""

    def __init__(self, rt: Runtime, store: Store, models: Mapping[str, ModelSpec], runner_factory: Callable[[ModelSpec], Runner],
                 workers: int = 1):
        self.rt, self.store, self.models, self.runner_factory = rt, store, models, runner_factory
        self._waiting: queue.Queue[str] = queue.Queue()
        self._shared: dict[str, Runner] = {}
        self._lock = threading.Lock()
        for number in range(max(1, workers)):
            threading.Thread(target=self._work, name=f"tamirhane-job-{number}", daemon=True).start()

    def submit(self, job_id: str) -> None:
        self._waiting.put(job_id)

    def _runner(self, spec: ModelSpec) -> Runner:
        if spec.runner == "scripted":
            return self.runner_factory(spec)  # a script is played once
        with self._lock:  # one runner per model, so that its pacing holds across jobs
            if spec.id not in self._shared:
                self._shared[spec.id] = self.runner_factory(spec)
            return self._shared[spec.id]

    def _work(self) -> None:
        while True:
            job_id = self._waiting.get()
            try:
                self._run(job_id)
            except Exception:  # the orchestrator has marked the job; the next job still gets its turn
                log.exception("job %s broke", job_id)

    def _run(self, job_id: str) -> None:
        job = self.store.job(job_id)
        try:
            runner = self._runner(self.models[job.config["model"]])
        except Exception as exc:
            self.store.set_state(job_id, "stuck", f"Model çalıştırıcısı kurulamadı: {type(exc).__name__}: {exc}"[:DETAIL_CHARS])
            return
        second = job.config.get("second")

        def runner_for(role_id: str) -> Runner:  # the second model is only reached for when it is its turn
            return self._runner(self.models[second]) if role_id == "second" else runner

        orchestrator = Orchestrator(self.rt, self.store, runner_for, use_planner=bool(job.config.get("planner", True)),
                                    use_reviewer=bool(job.config.get("reviewer", True)), second_model=second)
        (orchestrator.run if job.mode == "team" else orchestrator.run_solo)(job_id)


SUBPATH_ENGINE = 26  # the first Docker Engine that can mount a part of a volume (`volume-subpath`)


def engine_verdict(version: str, *, volume: bool) -> dict:
    """Whether this Docker Engine can run the sandboxes. With the data in a volume, each sandbox mounts a part of it."""
    major = version.split(".")[0]
    if volume and major.isdigit() and int(major) < SUBPATH_ENGINE:
        return {"ok": False, "version": version,
                "error": f"Docker Engine {version} eski: veriler bir Docker biriminde dururken {SUBPATH_ENGINE} ya da yenisi gerekir "
                         "(Docker Desktop 4.29 ve sonrası)."}
    return {"ok": True, "version": version}


def _docker_check(docker_bin: str, volume: bool) -> Callable[[], dict]:
    cached: dict = {"at": 0.0, "answer": None}

    def check() -> dict:
        if cached["answer"] is None or time.monotonic() - cached["at"] > 15:
            try:
                done = subprocess.run([docker_bin, "version", "--format", "{{.Server.Version}}"], capture_output=True, timeout=5)
                answer = engine_verdict(done.stdout.decode().strip(), volume=volume) if done.returncode == 0 else \
                    {"ok": False, "error": done.stderr.decode(errors="replace").strip()[-300:]}
            except (OSError, subprocess.TimeoutExpired) as exc:
                answer = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
            cached.update(at=time.monotonic(), answer=answer)
        return cached["answer"]

    return check


def _load_recordings(store: Store, folder: Path) -> int:
    """Recorded jobs that ship with the repository: something to look at for a visitor who has no model key."""
    loaded = 0
    for path in sorted(folder.glob("*.json")):
        try:
            loaded += store.import_job(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("recording %s was not loaded: %s", path.name, exc)
    return loaded


def _fetch_measured(store: Store, data: Path, job_id: str) -> None:
    """Take a run that was measured elsewhere out of the archive it came in. From then on it is here like any other recording."""
    for archive in sorted((data / "runs").glob(f"*/{ARCHIVE}")):
        record = unpack(archive, job_id)
        if record is None:
            continue
        try:
            store.import_job(record)
            return
        except (KeyError, TypeError) as exc:
            log.warning("the record of %s in %s was not loaded: %s", job_id, archive, exc)


def _wire(event: Event) -> dict:
    return asdict(event)


def create_app(*, rt: Runtime, store: Store, data: Path, models: Mapping[str, ModelSpec] | None = None,
               runner_factory: Callable[[ModelSpec], Runner] = build_runner, docker_check: Callable[[], dict] | None = None,
               workers: int = 1, poll_s: float = 0.4, hosts: Iterable[str] = ()) -> FastAPI:
    models = models if models is not None else load_models(rt.settings.models_file)
    docker_check = docker_check or _docker_check(rt.settings.docker_bin, bool(rt.settings.volume))
    store.interrupt_running()  # nobody is working on what an earlier server left half done
    _load_recordings(store, data / "kayitlar")
    picked = {path.stem for path in (data / "kayitlar").glob("*.json")}
    jobs = JobQueue(rt, store, models, runner_factory, workers)
    app = FastAPI(title="Tamirhane", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(OnlyThisComputer, hosts=(*rt.settings.hosts, *hosts))

    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        problems = "; ".join(f"{'.'.join(str(part) for part in error['loc'][1:]) or 'body'}: {error['msg']}" for error in exc.errors())
        return JSONResponse({"detail": problems}, status_code=400)

    def known(job_id: str) -> Job:
        job = store.job(job_id)
        if job is None:
            _fetch_measured(store, data, job_id)
            job = store.job(job_id)
        if job is None:
            raise HTTPException(404, f"iş bulunamadı: {job_id}")
        return job

    def on_the_card(job: Job) -> bool:
        """A finished run of a measurement: there are many of them, and their place is the report card, not the board."""
        return bool(job.config.get("bench")) and job.state in OVER and job.id not in picked

    def as_shown(row: dict) -> dict:
        """A run that was picked as a recording is shown as one, not as a part of its measurement."""
        return {**row, "bench": None} if row["id"] in picked else row

    def page(job_id: str) -> dict:
        found = evidence(known(job_id), store.events(job_id, limit=-1))
        return {**found, "job": as_shown(found["job"]), "measured": measured(data, job_id)}

    @app.get("/api/health")
    def health() -> dict:
        jobs = store.jobs()
        measured_here = sum(on_the_card(job) and not job.config.get("recorded") for job in jobs)
        return {"ok": True, "docker": docker_check(),
                "jobs": {"total": len(jobs), "active": sum(job.state in ACTIVE for job in jobs), "measured": measured_here}}

    @app.get("/api/tasks")
    def tasks() -> list[dict]:
        return [{"id": t.id, "recipe": t.recipe, "subject": t.subject, "date": t.date, "statement": t.statement}
                for t in load_tasks(data / "tasks")]

    @app.get("/api/recipes")
    def recipes() -> list[dict]:
        found = []
        for name in rt.recipe_names():
            recipe = rt.recipe(name)
            found.append({"name": recipe.name, "repo_url": recipe.repo_url, "language": recipe.language})
        return found

    @app.get("/api/models")
    def model_list() -> list[dict]:
        listed = []
        for spec in models.values():
            if spec.runner == "claude":
                needs, ready = " ya da ".join(CLAUDE_KEYS), any(os.environ.get(key) for key in CLAUDE_KEYS)
            else:
                needs, ready = spec.api_key_env or None, not spec.api_key_env or bool(os.environ.get(spec.api_key_env))
            listed.append({"id": spec.id, "label": spec.label, "runner": spec.runner, "model": spec.model, "needs": needs, "ready": ready})
        return listed

    @app.get("/api/jobs")
    def job_list() -> list[dict]:
        return [as_shown(board_row(job, store.events(job.id, limit=-1, kinds=("state", "gate", "usage", "hook", "outcome", "review", "second_eye"))))
                for job in store.jobs() if not on_the_card(job)]

    @app.post("/api/jobs", status_code=201)
    def open_job(body: NewJob) -> dict:
        if body.model not in models:
            raise HTTPException(400, f"model tanınmıyor: {body.model}. Tanınanlar: {', '.join(models)}")
        if body.second and body.second not in models:
            raise HTTPException(400, f"model tanınmıyor: {body.second}. Tanınanlar: {', '.join(models)}")
        if body.second and models[body.second].model == models[body.model].model:
            raise HTTPException(400, "ikinci göz, işi yapandan başka bir model olmalı")
        if body.mode not in MODES:
            raise HTTPException(400, f"mode {body.mode!r} olamaz; şunlardan biri olmalı: {', '.join(MODES)}")
        if body.task_id:
            task = next((t for t in load_tasks(data / "tasks") if t.id == body.task_id), None)
            if task is None:
                raise HTTPException(404, f"görev bulunamadı: {body.task_id}")
            fields = dict(title=task.subject, recipe=task.recipe, base_commit=task.base_commit, statement=task.statement, task_id=task.id)
        else:
            missing = [name for name in ("recipe", "base_commit", "title", "statement") if not (getattr(body, name) or "").strip()]
            if missing == ["recipe", "base_commit", "title", "statement"]:
                raise HTTPException(400, "ya task_id verilmeli ya da recipe, base_commit, title ve statement")
            if missing:
                raise HTTPException(400, f"eksik alan: {', '.join(missing)}")
            try:
                recipe = rt.recipe(body.recipe.strip())
                commit = rt.cache.newest(recipe, body.base_commit.strip())
            except RecipeError as exc:
                raise HTTPException(400, f"tarif bulunamadı: {body.recipe} ({exc})") from None
            except GitError as exc:
                raise HTTPException(400, f"commit bulunamadı: {body.base_commit} ({exc})") from None
            fields = dict(title=body.title.strip(), recipe=recipe.name, base_commit=commit, statement=body.statement.strip(), task_id=None)
        job = store.create_job(**fields, mode=body.mode, config={"model": body.model, "planner": body.planner, "reviewer": body.reviewer,
                                                                    "second": body.second or None})
        jobs.submit(job.id)
        return board_row(job, store.events(job.id, limit=-1))

    @app.get("/api/jobs/{job_id}")
    def job_page(job_id: str) -> dict:
        return page(job_id)

    def decide(job_id: str, action: str, note: str) -> dict:
        job = known(job_id)
        if job.config.get("recorded"):
            raise HTTPException(409, "bu bir kayıt: izlenir, hakkında karar verilmez")
        if job.state != "awaiting_approval":
            raise HTTPException(409, "bu iş onay beklemiyor" if job.state != "approved" else "bu iş zaten onaylandı")
        found = page(job_id)
        if action == "approve" and not (found["fix"] or found["test"]):
            raise HTTPException(409, "bu işte hiçbir şey değişmedi; onaylanacak bir değişiklik yok")
        store.add(job_id, "human", "decision", {"action": action, "note": note})
        if action == "approve":
            store.set_state(job_id, "approved", job.detail)
        else:
            store.set_state(job_id, "stuck", ("Sahibi geri gönderdi: " + note if note else "Sahibi geri gönderdi.")[:DETAIL_CHARS])
        return page(job_id)

    @app.post("/api/jobs/{job_id}/approve")
    def approve(job_id: str, body: Decision | None = None) -> dict:
        return decide(job_id, "approve", (body.note if body else "").strip())

    @app.post("/api/jobs/{job_id}/return")
    def send_back(job_id: str, body: Decision | None = None) -> dict:
        return decide(job_id, "return", (body.note if body else "").strip())

    def approved(job_id: str) -> dict:
        """The page of a job whose change the owner has let out. Nothing leaves before that: not the patch, not the note that goes with it."""
        job, found = known(job_id), page(job_id)
        if job.state == "awaiting_approval":
            raise HTTPException(409, "bu değişiklik sahibinin onayını bekliyor; onaylanmadan dışarı verilmez")
        if job.state != "approved" or found["fix"] is None:
            raise HTTPException(409, "bu işin teslim edilmiş bir değişikliği yok")
        return found

    def download(text: str, media_type: str, name: str) -> Response:
        return Response(text, media_type=f"{media_type}; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/jobs/{job_id}/patch")
    def patch(job_id: str) -> Response:
        found = approved(job_id)
        text = (found["test"]["diff"].rstrip("\n") + "\n" if found["test"] else "") + found["fix"]
        return download(text, "text/x-diff", f"tamirhane-{job_id}.patch")

    @app.get("/api/jobs/{job_id}/evidence.md")
    def note(job_id: str) -> Response:
        return download(evidence_note(approved(job_id)), "text/markdown", f"tamirhane-{job_id}.md")

    @app.get("/api/jobs/{job_id}/trace")
    def trace(job_id: str, after: int = 0, limit: int = -1) -> list[dict]:
        known(job_id)
        return [_wire(event) for event in store.events(job_id, after=after, limit=limit)]

    @app.get("/api/jobs/{job_id}/events")
    def events(job_id: str, request: Request, after: int = 0) -> StreamingResponse:
        known(job_id)
        resumed = request.headers.get("last-event-id", "")
        start = max(after, int(resumed)) if resumed.isdigit() else after

        async def stream() -> AsyncIterator[str]:
            last, quiet_since = start, time.monotonic()
            while True:
                # The state is read before the events: when it says "over", everything up to that point is already in the log.
                state = known(job_id).state
                batch = store.events(job_id, after=last, limit=BATCH)
                for event in batch:
                    last = event.seq
                    yield f"id: {event.seq}\ndata: {json.dumps(_wire(event), ensure_ascii=False)}\n\n"
                if len(batch) == BATCH:
                    continue
                if not batch and state in OVER:
                    yield "event: end\ndata: {}\n\n"
                    return
                if batch:
                    quiet_since = time.monotonic()
                elif time.monotonic() - quiet_since > KEEP_ALIVE_S:
                    quiet_since = time.monotonic()
                    yield ": bekliyor\n\n"
                await asyncio.sleep(poll_s)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/scoreboard")
    def scores() -> dict:
        board, here = scoreboard(data), {job.id for job in store.jobs()}
        for row in (row for run in board["runs"] for row in run["rows"]):
            row["recorded"] = row["recorded"] or row.get("job") in here
        return board

    @app.get("/")
    def home() -> FileResponse:
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
