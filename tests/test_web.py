"""The web API, driven through HTTP with scripted models and the toy repository (no Docker, no network)."""

import argparse
import json
import re
import time
import tomllib
import zipfile
from dataclasses import fields
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tamirhane.cli import _parser as cli_parser
from tamirhane.llm.scripted import ScriptedRunner
from tamirhane.models import ModelSpec
from tamirhane.recipe import RecipeError
from tamirhane.records import keep_run
from tamirhane.store import Store
from tamirhane.tasks import save_task
from tamirhane.web.app import create_app, engine_verdict
from tests.conftest import git
from tests.test_miner import make_task
from tests.test_orchestrator import FIX, GIVE_UP, NEW_TEST, REJECT, STATEMENT, SUBMIT_FIX, WRONG_FIX, Kit, script

MODELS = {"script": ModelSpec(id="script", label="Senaryo", runner="scripted", model="script", script="unused.json"),
          "keyed": ModelSpec(id="keyed", label="Anahtarlı", runner="openai", model="m", base_url="http://127.0.0.1:9/v1", api_key_env="SOME_KEY")}
TERMINAL = ("awaiting_approval", "stuck", "approved")


def alone():
    """The same work done by one agent: its test and its fix, handed in together."""
    steps = script()
    return {"solo": [*steps["test_author"][:-1], *steps["coder"]]}


class Site:
    def __init__(self, toy, tmp_path, *, before=None, hosts=()):
        kit = Kit(toy, tmp_path)

        class SiteRuntime(type(kit.rt)):
            def recipe(self, name):
                if name != "toy":
                    raise RecipeError(f"unknown recipe: {name}")
                return toy.recipe

            def recipe_names(self):
                return ["toy"]

        self.toy, self.store, self.data = toy, kit.store, tmp_path / "data"
        self.rt = SiteRuntime(**{f.name: getattr(kit.rt, f.name) for f in fields(kit.rt)})
        self.task = make_task(toy, id="toy-1", statement=STATEMENT)
        save_task(self.task, self.data / "tasks")
        self.steps = script()
        self.built: list[str] = []
        if before:
            before(self)
        self.app = create_app(rt=self.rt, store=self.store, data=self.data, models=MODELS, runner_factory=lambda spec: self.runner_for(spec),
                              docker_check=lambda: {"ok": True, "version": "29.0-test"}, poll_s=0.02, hosts=hosts)
        self.client = TestClient(self.app, base_url="http://localhost:8321")

    def runner_for(self, spec):
        self.built.append(spec.id)
        if isinstance(self.steps, Exception):
            raise self.steps
        return ScriptedRunner(self.steps)

    def open(self, **body):
        answer = self.client.post("/api/jobs", json={"task_id": "toy-1", "model": "script", "mode": "team", **body})
        assert answer.status_code == 201, answer.text
        return answer.json()["id"]

    def wait(self, job_id, *states, timeout=20.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            page = self.client.get(f"/api/jobs/{job_id}").json()
            if page["job"]["state"] in (states or TERMINAL):
                return page
            time.sleep(0.02)
        raise AssertionError(f"job {job_id} is still {page['job']['state']}")

    def delivered(self, **body):
        job_id = self.open(**body)
        return job_id, self.wait(job_id)


@pytest.fixture
def site(toy, tmp_path):
    return Site(toy, tmp_path)


def test_health_says_what_is_there(site):
    health = site.client.get("/api/health").json()
    assert health["ok"] is True and health["docker"] == {"ok": True, "version": "29.0-test"}
    assert health["jobs"] == {"total": 0, "active": 0, "measured": 0}


def test_tasks_are_listed_without_what_must_stay_hidden(site):
    tasks = site.client.get("/api/tasks").json()
    assert tasks == [{"id": "toy-1", "recipe": "toy", "subject": site.task.subject, "date": site.task.date, "statement": STATEMENT}]


def test_models_say_what_they_need(site, monkeypatch):
    monkeypatch.delenv("SOME_KEY", raising=False)
    models = {m["id"]: m for m in site.client.get("/api/models").json()}
    assert models["script"] == {"id": "script", "label": "Senaryo", "runner": "scripted", "model": "script", "ready": True, "needs": None, "login": None}
    assert (models["keyed"]["ready"], models["keyed"]["needs"], models["keyed"]["login"]) == (False, "SOME_KEY", None)
    monkeypatch.setenv("SOME_KEY", "k")
    assert {m["id"]: m for m in site.client.get("/api/models").json()}["keyed"]["ready"] is True


def test_job_opened_from_a_task_runs_to_the_owners_desk(site):
    job_id, page = site.delivered()
    row = page["job"]
    assert (row["state"], row["task_id"], row["model"], row["mode"], row["title"]) == ("awaiting_approval", "toy-1", "script", "team", site.task.subject)
    assert [c["status"] for c in row["checks"]] == ["pass"] * 5
    assert page["plan"].startswith("PLAN:") and "test_new.txt" in page["test"]["diff"] and "+greeting=hello" in page["fix"]
    assert [a["verdict"] for a in page["attempts"]] == ["pass"] and page["reviews"][0]["verdict"] == "approve"
    listed = site.client.get("/api/jobs").json()
    assert [(j["id"], j["state"]) for j in listed] == [(job_id, "awaiting_approval")]
    assert site.built == ["script"]


def test_a_job_is_done_by_one_gated_agent_unless_the_team_is_asked_for(site):
    answer = site.client.post("/api/jobs", json={"task_id": "toy-1", "model": "script"})
    assert answer.status_code == 201 and answer.json()["mode"] == "solo+gate"


def test_job_can_be_opened_for_any_report_on_a_known_repository(site):
    site.steps = {"solo": [{"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=helo", "new": "greeting=hello"}},
                           {"tool": "submit_fix", "args": {"summary": "done"}}]}
    answer = site.client.post("/api/jobs", json={"recipe": "toy", "base_commit": site.toy.base, "title": "Selam yanlış yazılmış",
                                                 "statement": STATEMENT, "model": "script", "mode": "solo"})
    assert answer.status_code == 201
    row = answer.json()
    assert (row["title"], row["task_id"], row["mode"], row["recipe"]) == ("Selam yanlış yazılmış", None, "solo", "toy")
    page = site.wait(row["id"])
    assert page["job"]["state"] == "awaiting_approval" and page["attempts"] == [] and "+greeting=hello" in page["fix"]


def test_job_on_a_branch_starts_from_its_newest_commit(site):
    def base_of(branch: str) -> str:
        answer = site.client.post("/api/jobs", json={"recipe": "toy", "base_commit": branch, "title": "x", "statement": STATEMENT, "model": "script"})
        assert answer.status_code == 201, answer.text
        return site.store.job(answer.json()["id"]).base_commit

    main = git(site.toy.origin, "branch", "--show-current")
    assert base_of(main) == git(site.toy.origin, "rev-parse", "HEAD")
    git(site.toy.origin, "commit", "-q", "--allow-empty", "-m", "One more")
    assert base_of(main) == git(site.toy.origin, "rev-parse", "HEAD")


def test_job_can_be_given_to_one_agent_with_the_gate_behind_it(site):
    site.steps = alone()
    answer = site.client.post("/api/jobs", json={"task_id": "toy-1", "model": "script", "mode": "solo+gate"})
    assert answer.status_code == 201 and answer.json()["mode"] == "solo+gate"
    page = site.wait(answer.json()["id"])
    assert page["job"]["state"] == "awaiting_approval" and [a["verdict"] for a in page["attempts"]] == ["pass"]
    assert page["reviews"] == [] and page["test"]["repro_tests"] and "+greeting=hello" in page["fix"]


@pytest.mark.parametrize("body, status, word", [
    ({"task_id": "no-such-task", "model": "script"}, 404, "no-such-task"),
    ({"task_id": "toy-1", "model": "no-such-model"}, 400, "no-such-model"),
    ({"task_id": "toy-1", "model": "script", "mode": "duo"}, 400, "solo+gate"),
    ({"recipe": "toy", "base_commit": "HEAD", "title": "x", "statement": "  ", "model": "script"}, 400, "statement"),
    ({"recipe": "nowhere", "base_commit": "HEAD", "title": "x", "statement": "bug", "model": "script"}, 400, "nowhere"),
    ({"recipe": "toy", "base_commit": "not-a-commit", "title": "x", "statement": "bug", "model": "script"}, 400, "not-a-commit"),
    ({"model": "script"}, 400, "task_id"),
])
def test_job_that_cannot_be_opened_is_refused_with_the_reason(site, body, status, word):
    answer = site.client.post("/api/jobs", json=body)
    assert answer.status_code == status and word in answer.json()["detail"]
    assert site.client.get("/api/jobs").json() == []


def test_owner_approves_a_delivered_job_once(site):
    job_id, _ = site.delivered()
    answer = site.client.post(f"/api/jobs/{job_id}/approve", json={})
    assert answer.status_code == 200 and answer.json()["job"]["state"] == "approved"
    assert answer.json()["decision"]["action"] == "approve"
    again = site.client.post(f"/api/jobs/{job_id}/approve", json={})
    assert again.status_code == 409 and "onay" in again.json()["detail"]


def test_owner_sends_a_job_back_with_a_note(site):
    job_id, _ = site.delivered()
    page = site.client.post(f"/api/jobs/{job_id}/return", json={"note": "Renk ayarı da düzelsin."}).json()
    assert page["job"]["state"] == "stuck" and "Renk ayarı da düzelsin." in page["job"]["detail"]
    assert (page["decision"]["action"], page["decision"]["note"]) == ("return", "Renk ayarı da düzelsin.")
    assert page["job"]["stuck_at"] == "awaiting_approval"


def test_a_page_of_another_site_can_neither_read_the_jobs_nor_approve_one(site):
    """There is no login, so the browser is the door: every page open in it can knock at localhost."""
    job = site.open()
    site.wait(job)
    rebound = site.client.get("/api/jobs", headers={"Host": "kotu.example:8321"})  # a domain pointed at this computer: the browser would show it the answers
    assert rebound.status_code == 403 and "kotu.example" in rebound.json()["detail"]
    assert site.client.get("/", headers={"Host": "kotu.example"}).status_code == 403
    for origin in ("https://kotu.example", "http://localhost:3000", "null"):  # a plain cross-site POST: unreadable for it, but the approval would count
        assert site.client.post(f"/api/jobs/{job}/approve", headers={"Origin": origin}).status_code == 403, origin
    assert site.client.get(f"/api/jobs/{job}").json()["job"]["state"] == "awaiting_approval"
    assert site.client.post(f"/api/jobs/{job}/approve", headers={"Origin": "http://localhost:8321"}).status_code == 200  # our own page


@pytest.mark.parametrize("host", ["localhost:8321", "LOCALHOST", "127.0.0.1:9000", "[::1]:8321"])
def test_this_computers_own_names_are_let_in(site, host):
    assert site.client.get("/api/health", headers={"Host": host}).status_code == 200


def test_a_name_that_was_allowed_is_let_in_too(toy, tmp_path):
    """Reached through a tunnel or a forwarded port, the page has another name."""
    site = Site(toy, tmp_path, hosts=("Kutu.ornek",))
    job = site.open()
    site.wait(job)
    assert site.client.get("/api/health", headers={"Host": "kutu.ornek"}).status_code == 200
    assert site.client.get("/api/health", headers={"Host": "alt.kutu.ornek"}).status_code == 403
    forwarded = {"Host": "localhost:8321", "Origin": "https://kutu.ornek"}  # the forwarder may put its own name into only one of the two
    assert site.client.post(f"/api/jobs/{job}/approve", headers=forwarded).status_code == 200


def test_a_job_that_changed_nothing_has_nothing_to_approve(site):
    """An agent that works alone may rightly change nothing, for example when the bug is long gone."""
    site.steps = {"solo": [SUBMIT_FIX]}
    job = site.open(mode="solo")
    page = site.wait(job)
    assert (page["job"]["state"], page["fix"] or None, page["test"]) == ("awaiting_approval", None, None)
    refused = site.client.post(f"/api/jobs/{job}/approve")
    assert refused.status_code == 409 and "hiçbir şey değişmedi" in refused.json()["detail"]
    assert site.client.post(f"/api/jobs/{job}/return", json={"note": "hata zaten yokmuş"}).json()["job"]["state"] == "stuck"


def test_only_a_delivered_job_can_be_decided(site):
    site.steps = script(coder=[GIVE_UP])
    job_id = site.open()
    assert site.wait(job_id)["job"]["state"] == "stuck"
    for action in ("approve", "return"):
        answer = site.client.post(f"/api/jobs/{job_id}/{action}", json={})
        assert answer.status_code == 409


def test_patch_leaves_only_after_the_owner_approves(site):
    job_id, _ = site.delivered()
    waiting = site.client.get(f"/api/jobs/{job_id}/patch")
    assert waiting.status_code == 409 and "onay" in waiting.json()["detail"]  # delivered, but nothing goes out before the owner says so
    assert site.client.post(f"/api/jobs/{job_id}/approve", json={}).status_code == 200
    answer = site.client.get(f"/api/jobs/{job_id}/patch")
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/x-diff")
    assert f"tamirhane-{job_id}.patch" in answer.headers["content-disposition"]
    assert "checks/test_new.txt" in answer.text and "+greeting=hello" in answer.text
    # A change that passed the gate but that the reviewer turned down twice was never delivered: there is nothing to take away.
    site.steps = script(coder=[FIX, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX], reviewer=[REJECT, REJECT])
    stuck = site.open()
    assert site.wait(stuck)["fix"] is not None
    answer = site.client.get(f"/api/jobs/{stuck}/patch")
    assert answer.status_code == 409 and "teslim" in answer.json()["detail"]


def test_the_evidence_leaves_with_the_patch_and_not_before(site):
    job_id, _ = site.delivered()
    waiting = site.client.get(f"/api/jobs/{job_id}/evidence.md")
    assert waiting.status_code == 409 and "onay" in waiting.json()["detail"]
    assert site.client.post(f"/api/jobs/{job_id}/approve", json={}).status_code == 200
    answer = site.client.get(f"/api/jobs/{job_id}/evidence.md")
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/markdown")
    assert f"tamirhane-{job_id}.md" in answer.headers["content-disposition"]
    assert "| Test hatayı yakalıyor | geçti |" in answer.text and job_id in answer.text


def events_of(text):
    """The events of a server-sent stream, and the name of the event that closed it."""
    events, last = [], None
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        last = fields.get("event", "message")
        if last == "message":
            event = json.loads(fields["data"])
            assert int(fields["id"]) == event["seq"]
            events.append(event)
    return events, last


def test_event_stream_of_a_finished_job_gives_everything_and_ends(site):
    job_id, _ = site.delivered()
    answer = site.client.get(f"/api/jobs/{job_id}/events")
    assert answer.headers["content-type"].startswith("text/event-stream")
    events, last = events_of(answer.text)
    assert last == "end"
    assert [e["data"]["to"] for e in events if e["kind"] == "state"] == ["queued", "planning", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval"]
    assert {"prompt", "tool_call", "hook", "tool_result", "gate", "patch", "review", "outcome"} <= {e["kind"] for e in events}
    assert all(e["job_id"] == job_id and e["ts"] > 0 for e in events)
    middle = events[len(events) // 2]["seq"]
    later, _ = events_of(site.client.get(f"/api/jobs/{job_id}/events?after={middle}").text)
    assert [e["seq"] for e in later] == [e["seq"] for e in events if e["seq"] > middle]
    resumed, _ = events_of(site.client.get(f"/api/jobs/{job_id}/events", headers={"Last-Event-ID": str(middle)}).text)
    assert resumed == later


def test_event_stream_follows_a_running_job_until_it_is_over(site):
    job_id = site.open()
    events, last = events_of(site.client.get(f"/api/jobs/{job_id}/events").text)  # asked while the job is at work
    assert last == "end" and events[-1]["kind"] == "state" and events[-1]["data"]["to"] == "awaiting_approval"


def test_trace_is_the_same_events_as_plain_data(site):
    job_id, _ = site.delivered()
    trace = site.client.get(f"/api/jobs/{job_id}/trace").json()
    stream, _ = events_of(site.client.get(f"/api/jobs/{job_id}/events").text)
    assert trace == stream
    assert site.client.get(f"/api/jobs/{job_id}/trace?after={trace[-2]['seq']}").json() == trace[-1:]


@pytest.mark.parametrize("call", ["get /api/jobs/nope", "get /api/jobs/nope/events", "get /api/jobs/nope/trace", "get /api/jobs/nope/patch", "get /api/jobs/nope/evidence.md",
                                  "post /api/jobs/nope/approve", "post /api/jobs/nope/return"])
def test_unknown_job_is_not_found(site, call):
    method, url = call.split()
    answer = site.client.request(method, url, json={} if method == "post" else None)
    assert answer.status_code == 404 and "nope" in answer.json()["detail"]


def test_runner_that_cannot_be_built_leaves_the_job_stuck_and_the_server_alive(site):
    site.steps = RuntimeError("no key for this model")
    job_id = site.open()
    page = site.wait(job_id)
    assert page["job"]["state"] == "stuck" and "no key for this model" in page["job"]["detail"]
    site.steps = script()
    assert site.delivered()[1]["job"]["state"] == "awaiting_approval"


def test_gate_rejection_is_on_the_evidence_page(site):
    site.steps = script(coder=[WRONG_FIX, SUBMIT_FIX, {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=hallo", "new": "greeting=hello"}}, SUBMIT_FIX])
    _, page = site.delivered()
    assert [(a["attempt"], a["verdict"], a["failed_check"]) for a in page["attempts"]] == [(1, "fail", "passes_with_fix"), (2, "pass", None)]
    assert page["job"]["rounds"]["gate"] == 2 and "+greeting=hallo" in page["first_fix"]


def test_scoreboard_serves_what_is_measured(site):
    (site.data / "exam").mkdir(parents=True)
    (site.data / "exam" / "result.json").write_text(json.dumps({"summary": {"decisions": 100, "false_accept": 0}}))
    assert site.client.get("/api/scoreboard").json() == {"exam": {"decisions": 100, "false_accept": 0}, "cases": [], "runs": [], "drill": None}


def test_recordings_are_loaded_at_start_and_marked(toy, tmp_path):
    def before(site):
        other = Store(tmp_path / "elsewhere.db")
        job = other.create_job(title="Kayıtlı iş", recipe="toy", base_commit="abc", statement="s", config={"model": "claude-opus"})
        other.set_state(job.id, "awaiting_approval", "fine")
        folder = site.data / "kayitlar"
        folder.mkdir(parents=True)
        (folder / f"{job.id}.json").write_text(json.dumps(other.export_job(job.id)), encoding="utf-8")
        (folder / "bozuk.json").write_text("{not json", encoding="utf-8")

    site = Site(toy, tmp_path, before=before)
    rows = site.client.get("/api/jobs").json()
    assert [(r["title"], r["recorded"], r["state"], r["model"]) for r in rows] == [("Kayıtlı iş", True, "awaiting_approval", "claude-opus")]
    assert site.client.post(f"/api/jobs/{rows[0]['id']}/approve", json={}).status_code == 409  # a recording is watched, not decided


def measured_run(site, *jobs, **row):
    """A measurement run in the data folder with one result per job."""
    folder = site.data / "runs" / "ilk"
    folder.mkdir(parents=True)
    rows = [{"task": f"toy-{n}", "arm": "solo:m", "mode": "solo", "error": "", "job": job, "first": None, "final": None, **row} for n, job in enumerate(jobs)]
    (folder / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (folder / "summary.json").write_text(json.dumps({"arms": {}}))
    return folder / "kayitlar.zip"


def bench_job(store, state="stuck", title="Ölçüm işi"):
    job = store.create_job(title=title, recipe="toy", base_commit="abc", statement="s", config={"model": "m", "bench": "ilk"})
    store.add(job.id, "solo", "message", {"text": "hello"})
    store.set_state(job.id, state)
    return job.id


def test_every_run_of_a_measurement_can_be_opened_from_its_record(site, tmp_path):
    elsewhere = Store(tmp_path / "elsewhere" / "events.db")
    job = bench_job(elsewhere, "awaiting_approval")
    keep_run(measured_run(site, job, first={"resolved": True}, final={"resolved": True}), [job], elsewhere, tmp_path / "elsewhere")

    row = site.client.get("/api/scoreboard").json()["runs"][0]["rows"][0]
    assert row["job"] == job and row["recorded"] is True
    page = site.client.get(f"/api/jobs/{job}").json()
    assert page["job"]["title"] == "Ölçüm işi" and page["job"]["recorded"] is True
    assert page["measured"] == {"run": "ilk", "stale": False, "first": True, "final": True, "proof": None}
    assert [event["kind"] for event in site.client.get(f"/api/jobs/{job}/trace").json()] == ["state", "message", "state"]
    assert site.client.post(f"/api/jobs/{job}/approve", json={}).status_code == 409
    assert site.client.get("/api/jobs").json() == []  # its place is the report card, not the board
    assert site.client.get("/api/health").json()["jobs"]["measured"] == 0  # looked at here, not measured here
    assert site.client.get("/api/jobs/0000000000").status_code == 404


def test_a_record_that_is_no_job_is_not_found(site):
    with zipfile.ZipFile(measured_run(site, "torn", "0000000000"), "w") as archive:
        archive.writestr("torn.json", json.dumps({"job": {"id": "torn"}, "events": []}))
        archive.writestr("0000000000.json", "{}")
    assert site.client.get("/api/jobs/torn").status_code == 404
    assert site.client.get("/api/jobs/0000000000").status_code == 404


def test_a_measurement_on_this_machine_is_on_the_board_only_while_it_runs(site):
    over, running = bench_job(site.store), bench_job(site.store, "fixing", "Süren ölçüm işi")
    assert [(row["id"], row["bench"]) for row in site.client.get("/api/jobs").json()] == [(running, "ilk")]
    assert site.client.get("/api/health").json()["jobs"] == {"total": 2, "active": 1, "measured": 1}
    measured_run(site, over)
    assert site.client.get("/api/scoreboard").json()["runs"][0]["rows"][0]["recorded"] is True  # no archive yet, but the job is here
    assert site.client.get(f"/api/jobs/{over}").json()["measured"]["run"] == "ilk"


def test_a_measured_run_that_was_picked_as_a_recording_stays_on_the_board(toy, tmp_path):
    def before(site):
        other = Store(tmp_path / "elsewhere" / "events.db")
        job = bench_job(other, title="Örnek kayıt")
        (site.data / "kayitlar").mkdir(parents=True)
        (site.data / "kayitlar" / f"{job}.json").write_text(json.dumps(other.export_job(job)), encoding="utf-8")

    client = Site(toy, tmp_path, before=before).client
    row, = client.get("/api/jobs").json()
    assert row["title"] == "Örnek kayıt" and row["bench"] is None  # shown as a recording, not as a part of its measurement
    assert client.get(f"/api/jobs/{row['id']}").json()["job"]["bench"] is None


def test_an_ordinary_job_has_no_measured_result(site):
    _, page = site.delivered()
    assert page["measured"] is None


def test_jobs_cut_off_by_a_restart_are_shown_as_stopped(toy, tmp_path):
    def before(site):
        job = site.store.create_job(title="Yarım", recipe="toy", base_commit="abc", statement="s")
        site.store.set_state(job.id, "fixing")

    site = Site(toy, tmp_path, before=before)
    row = site.client.get("/api/jobs").json()[0]
    assert (row["state"], row["stuck_at"], row["detail"]) == ("stuck", "fixing", "interrupted")


def test_job_that_was_still_waiting_at_a_restart_is_shown_as_stopped_not_as_waiting_for_ever(toy, tmp_path):
    site = Site(toy, tmp_path, before=lambda site: site.store.create_job(title="Sırada kalan", recipe="toy", base_commit="abc", statement="s"))
    row = site.client.get("/api/jobs").json()[0]
    assert (row["state"], row["stuck_at"], row["detail"]) == ("stuck", "queued", "interrupted")


def test_pages_are_served(site):
    home = site.client.get("/")
    assert home.status_code == 200 and "text/html" in home.headers["content-type"] and "Tamirhane" in home.text
    assert site.client.get("/static/app.js").status_code == 200 and site.client.get("/static/app.css").status_code == 200
    assert site.client.get("/api/nothing").status_code == 404


STATIC = Path(__file__).parent.parent / "tamirhane" / "web" / "static"


def test_every_script_and_font_the_page_asks_for_is_served(site):
    """One missing file leaves a visitor with an empty page, so everything the page refers to is fetched once."""
    home = site.client.get("/").text
    wanted, seen = re.findall(r'(?:src|href)="/static/([\w./-]+)"', home), set()
    assert {"app.js", "app.css"} <= set(wanted)
    while wanted:
        name = wanted.pop()
        if name in seen:
            continue
        seen.add(name)
        answer = site.client.get(f"/static/{name}")
        assert answer.status_code == 200, name
        folder = name.rsplit("/", 1)[0] + "/" if "/" in name else ""
        if name.endswith(".js"):
            assert "javascript" in answer.headers["content-type"], name
            wanted += [folder + found for found in re.findall(r'from "\./([\w./-]+)"', answer.text)]
        elif name.endswith(".css"):
            wanted += [folder + found for found in re.findall(r'url\("([\w./-]+)"\)', answer.text)]
    assert {"board.js", "job.js", "backstage.js", "karne.js", "diff.js", "util.js", "labels.js"} <= seen
    assert sum(name.endswith(".woff2") for name in seen) == 6


def test_page_never_builds_markup_from_text():
    """What a model or a repository wrote reaches the page only as text. No script may turn a string into markup."""
    for script in STATIC.glob("*.js"):
        source = script.read_text(encoding="utf-8")
        for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "DOMParser", "eval("):
            assert risky not in source, f"{script.name} uses {risky}"


def test_commands_shown_on_the_pages_exist():
    """A page that tells the visitor to run something must name a command and options that the command line knows."""
    commands = next(a for a in cli_parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
    shown = [found for script in STATIC.glob("*.js") for found in re.findall(r'"tamirhane ([a-z-]+)((?: [^"]*)?)"', script.read_text(encoding="utf-8"))]
    assert {name for name, _ in shown} >= {"bench", "exam"}
    for name, rest in shown:
        known = set(commands[name]._option_string_actions)
        assert set(re.findall(r"--[a-z-]+", rest)) <= known, f"tamirhane {name}{rest}"


def test_static_files_are_part_of_the_installed_package():
    patterns = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]["tamirhane"]
    shipped = {path for pattern in patterns for path in (Path(__file__).parent.parent / "tamirhane").glob(pattern)}
    missing = [path.name for path in STATIC.rglob("*") if path.is_file() and path not in shipped]
    assert not missing


@pytest.mark.parametrize(("version", "volume", "ok"), [
    ("29.1.3", True, True), ("26.0.0", True, True), ("25.0.5", True, False), ("24.0.7", True, False),
    ("25.0.5", False, True),  # bind mounts work on any engine
    ("dev", True, True),  # a version that cannot be read is not held against the engine
])
def test_data_volume_needs_an_engine_that_can_mount_a_part_of_it(version, volume, ok):
    verdict = engine_verdict(version, volume=volume)
    assert verdict["ok"] is ok and verdict["version"] == version
    if not ok:
        assert "26" in verdict["error"] and version in verdict["error"]


def test_every_way_a_role_can_stop_has_words_in_the_interface():
    """labels.js names the stops the control room shows; a stop without words would appear as a bare code."""
    import re

    from tamirhane.llm.base import STOPS
    from tamirhane.web.app import STATIC

    labels = (STATIC / "labels.js").read_text(encoding="utf-8")
    block = re.search(r"export const STOP = \{(.*?)\};", labels, re.S).group(1)
    named = set(re.findall(r"(\w+):", block))
    assert set(STOPS) - {"submitted"} <= named


def test_every_reason_the_hygiene_check_gives_has_words_in_the_interface():
    import inspect
    import re

    from tamirhane.gate import Gate
    from tamirhane.web.app import STATIC

    reasons = set(re.findall(r'fail\("(\w+)"', inspect.getsource(Gate.hygiene)))
    assert {"empty_fix", "fix_touches_tests", "fix_touches_non_source", "fix_is_binary"} <= reasons  # it reads what it means to read
    labels = (STATIC / "labels.js").read_text(encoding="utf-8")
    block = re.search(r"const REASON = \{(.*?)\};", labels, re.S).group(1)
    assert reasons <= set(re.findall(r"(\w+):", block))


def test_a_second_model_looks_at_the_change_when_the_owner_asked_for_it(site):
    site.steps = {**script(), "second": [NEW_TEST, FIX, SUBMIT_FIX]}
    _, page = site.delivered(second="keyed")
    assert (page["second"]["model"], page["second"]["verdict"]) == ("keyed", "agrees")
    assert "keyed" in site.built and page["job"]["second"] == "agrees"
    assert next(row for row in site.client.get("/api/jobs").json() if row["id"] == page["job"]["id"])["second"] == "agrees"
    _, page = site.delivered()
    assert page["second"] is None


def test_a_second_model_that_cannot_be_built_costs_nobody_the_job(site):
    ready = site.runner_for

    def broken(spec):
        if spec.id == "keyed":
            raise RuntimeError("no key")
        return ready(spec)

    site.runner_for = broken
    _, page = site.delivered(second="keyed")
    assert page["job"]["state"] == "awaiting_approval" and page["second"]["verdict"] == "none" and "no key" in page["second"]["reason"]


@pytest.mark.parametrize("second, words", [("nobody", "model tanınmıyor: nobody"), ("script", "başka bir model")])
def test_the_second_model_has_to_be_a_known_and_another_one(site, second, words):
    answer = site.client.post("/api/jobs", json={"task_id": "toy-1", "model": "script", "second": second})
    assert answer.status_code == 400 and words in answer.json()["detail"]
