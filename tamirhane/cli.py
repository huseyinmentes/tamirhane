"""Command line for the measurement floor: recipes, task mining, the gate, the scorer and the gate's exam."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from tamirhane.bench import Arm, last_rows, parse_arm, run_bench, why_not
from tamirhane.bench import render_markdown as render_bench
from tamirhane.config import load_settings
from tamirhane.drill import LAYERS, TRAPS, run_drill
from tamirhane.drill import render_markdown as render_drill
from tamirhane.envs import EnvError
from tamirhane.example import before_and_after, in_words, warning
from tamirhane.exam import CASE_KINDS, CORRECT, ExamError, render_markdown, run_exam
from tamirhane.gate import CHECK_IDS
from tamirhane.llm import codex_setup
from tamirhane.llm.probe import probe
from tamirhane.miner import mine, validate
from tamirhane.models import ModelError, ModelSpec, build_runner, load_models, tidy_keys
from tamirhane.orchestrator import Orchestrator
from tamirhane.progress import describe
from tamirhane.store import OVER, Store
from tamirhane.recipe import RecipeError
from tamirhane.records import ARCHIVE, as_record, keep_run
from tamirhane.runtime import Runtime, build_runtime
from tamirhane.sandbox import SandboxError
from tamirhane.tasks import Task, load_tasks, save_task
from tamirhane.text import lines_of
from tamirhane.tree import GitError, PatchError, canonical_patches


class CliError(RuntimeError):
    pass


def _say(text: str = "") -> None:
    print(text, flush=True)


def _find_task(args: argparse.Namespace) -> Task:
    folder = Path(args.data) / "tasks"
    tasks = load_tasks(folder)
    task = next((t for t in tasks if t.id == args.task), None)
    if task is None:
        raise CliError(f"görev bulunamadı: {args.task} ({folder} altında {len(tasks)} görev var)")
    return task


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise CliError(f"dosya okunamadı: {path} ({exc.strerror})") from exc


# ---------------------------------------------------------------- commands


def cmd_recipes(args: argparse.Namespace) -> int:
    rt = build_runtime()
    for name in rt.recipe_names():
        recipe = rt.recipe(name)
        _say(f"{recipe.name:<12} {recipe.language:<12} {recipe.repo_url}")
    return 0


# What became of the run of all tests, in the words of the pages (labels.js).
RUN_STATUS = {"timeout": "zaman aşımına uğradı", "no_report": "rapor üretmedi", "build_failed": "derleme adımında kaldı", "nothing_passed": "hiçbir testi geçiremedi"}
LOG_LINES = 30


def cmd_prepare(args: argparse.Namespace) -> int:
    rt = build_runtime()
    recipe = rt.recipe(args.recipe)
    commit = rt.cache.newest(recipe, args.rev)
    rt.envs.ensure(recipe, commit)
    baseline = rt.baselines.get(recipe, commit)
    if baseline.status == "completed":
        _say(f"{recipe.name} {commit[:8]}: ortam hazır; {len(baseline.passed)} test geçiyor, {len(baseline.failed)} kalıyor ({baseline.duration_s:.0f} sn)")
        return 0
    _say(f"{recipe.name} {commit[:8]}: ortam kuruldu, ama test koşusu {RUN_STATUS[baseline.status]} ({baseline.duration_s:.0f} sn). "
         "Tarifin [test] bölümüne bakın. Çıktının sonu:")
    _say("\n".join(baseline.log_tail.rstrip().splitlines()[-LOG_LINES:]))
    return 1


def cmd_mine(args: argparse.Namespace) -> int:
    rt = build_runtime()
    recipe = rt.recipe(args.recipe)
    found = mine(rt.cache, recipe, args.since)
    for c in found:
        _say(f"{c.fix_commit[:8]} {c.date} kaynak {len(c.src_files)} test {len(c.test_files)}  {c.subject}")
    _say(f"{len(found)} aday ({recipe.name}, {args.since} sonrası)")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    rt = build_runtime()
    recipe = rt.recipe(args.recipe)
    candidates = mine(rt.cache, recipe, args.since)
    tasks_dir = Path(args.data) / "tasks"
    outcome: dict[str, tuple[str, str | None]] = {}  # fix commit -> (result, task id)
    kept: list[Task] = []

    def note(candidate, result: str, task: Task | None = None) -> None:
        outcome[candidate.fix_commit] = (result, task.id if task else None)
        _say(f"{candidate.fix_commit[:8]} {candidate.date} {result:<24} {candidate.subject}")

    def check(candidate):
        return validate(candidate, recipe, rt.cache, rt.runner, rt.baselines, rt.settings, max_seconds=args.max_seconds,
                        max_src_lines=args.max_src_lines)

    queue = list(candidates)  # newest first: the first valid ones are the ones kept
    workers = max(1, args.workers)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while queue:
            window = []
            while queue and len(window) < workers:
                candidate = queue.pop(0)
                if any(candidate.fix_commit.startswith(prefix) for prefix in args.exclude):
                    note(candidate, "excluded")
                elif args.limit and len(kept) >= args.limit:
                    note(candidate, "not_needed")
                else:
                    window.append(candidate)
            for candidate, (task, reason) in zip(window, pool.map(check, window)):
                if task is not None and args.limit and len(kept) >= args.limit:
                    note(candidate, "not_needed")  # valid, but newer candidates already filled the set
                elif task is not None:
                    save_task(task, tasks_dir)
                    kept.append(task)
                    note(candidate, reason, task)
                else:
                    note(candidate, reason)

    record = {
        "recipe": recipe.name, "repo_url": recipe.repo_url, "upstream_head": rt.cache.resolve(recipe, "HEAD"),
        "since": args.since, "limit": args.limit, "max_seconds": args.max_seconds, "max_src_lines": args.max_src_lines,
        "excluded": args.exclude,
        "candidates": [{"fix_commit": c.fix_commit, "date": c.date, "subject": c.subject, "src_files": c.src_files,
                        "src_lines": c.src_lines, "test_files": c.test_files, "result": outcome[c.fix_commit][0],
                        "task": outcome[c.fix_commit][1]}
                       for c in candidates],
    }
    target = Path(args.data) / "candidates" / f"{recipe.name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    stale = sorted({t.id for t in load_tasks(tasks_dir, recipe.name)} - {t.id for t in kept})
    _say(f"{len(candidates)} aday, {len(kept)} görev yazıldı: {tasks_dir / recipe.name}")
    if stale:
        _say("uyarı: bu seçimde olmayan görev dosyaları duruyor: " + ", ".join(stale))
    return 0


def cmd_gate(args: argparse.Namespace) -> int:
    task = _find_task(args)
    rt = build_runtime()
    recipe = rt.recipe(task.recipe)
    test_patch = _read(args.test_patch) if args.test_patch else task.test_patch(rt.cache, recipe)
    fix_patch = _read(args.fix_patch) if args.fix_patch else task.fix_patch(rt.cache, recipe)
    if args.test_patch or args.fix_patch:
        # A patch file comes from outside: the gate reads what git makes of it, never the text itself.
        try:
            test_patch, fix_patch = canonical_patches(rt.cache, recipe, task.base_commit, rt.settings, [test_patch, fix_patch])
        except PatchError as exc:
            label, onto = ((args.test_patch or "bakımcının testi", "taban commit'e") if exc.position == 0
                           else (args.fix_patch or "bakımcının düzeltmesi", "test yamasının üstüne"))
            raise CliError(f"yama uygulanamıyor: {label}, {onto} ({exc})") from None
    report = rt.gate.evaluate(recipe, task.base_commit, test_patch, fix_patch, skip=args.skip, stop_on_fail=not args.all_checks)
    if args.json:
        _say(json.dumps(report.to_json(), ensure_ascii=False, indent=1))
    else:
        for check in report.checks:
            _say(f"{check.id:<20} {check.status:<8} {check.reason}")
        _say(f"karar: {'geçti' if report.verdict == 'pass' else 'geçmedi'} ({report.duration_s:.0f} sn)")
    return 0 if report.verdict == "pass" else 1


def cmd_score(args: argparse.Namespace) -> int:
    task = _find_task(args)
    patch = _read(args.patch)
    rt = build_runtime()
    score = rt.scorer.score(task, rt.recipe(task.recipe), patch)
    _say(json.dumps(asdict(score), ensure_ascii=False, indent=1))
    return 0 if score.resolved else 1


def _chosen_tasks(args: argparse.Namespace) -> list[Task]:
    """The tasks a run is about: all of them, or those picked with --recipe, --task and --limit."""
    tasks = load_tasks(Path(args.data) / "tasks", args.recipe)
    if args.task:
        unknown = sorted(set(args.task) - {t.id for t in tasks})
        if unknown:
            raise CliError("görev bulunamadı: " + ", ".join(unknown))
        tasks = [t for t in tasks if t.id in args.task]
    limit = getattr(args, "limit", 0)
    if limit:
        taken: dict[str, int] = {}
        kept = []
        for task in tasks:
            if taken.get(task.recipe, 0) < limit:
                taken[task.recipe] = taken.get(task.recipe, 0) + 1
                kept.append(task)
        tasks = kept
    if not tasks:
        raise CliError(f"{Path(args.data) / 'tasks'} altında görev yok; önce `tamirhane validate` çalıştırın")
    return tasks


def cmd_exam(args: argparse.Namespace) -> int:
    tasks = _chosen_tasks(args)
    rt: Runtime = build_runtime()
    recipes = {name: rt.recipe(name) for name in sorted({t.recipe for t in tasks})}
    kinds = args.kinds or list(CASE_KINDS)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "decisions.jsonl"
    previous = [json.loads(line) for line in lines_of(log.read_text(encoding="utf-8")) if line.strip()] if args.resume and log.exists() else []
    total = len(tasks) * len(kinds)
    seen = 0
    with log.open("a" if previous else "w", encoding="utf-8") as stream:
        def on_decision(decision: dict) -> None:
            nonlocal seen
            seen += 1
            stream.write(json.dumps(decision, ensure_ascii=False) + "\n")
            stream.flush()
            mark = "doğru" if decision["outcome"] in CORRECT else ("HATA" if decision["outcome"] == "error" else "YANLIŞ")
            where = f" ({decision['failed_check']}: {decision['reason']})" if decision["failed_check"] else ""
            _say(f"[{seen}] {decision['task']} {decision['kind']}: {decision['verdict']}{where} {mark} {decision['duration_s']:.0f} sn")

        _say(f"{len(tasks)} görev, {total} karar; önceki koşunun kaydında {len(previous)} satır var (karar verilemeyenler yeniden koşulur)")
        result = run_exam(tasks, recipes, rt.gate, rt.cache, rt.settings, workers=args.workers, skip=args.skip, kinds=kinds,
                          previous=previous, on_decision=on_decision)
    result["meta"] = {
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "workers": args.workers,
        "recipes": {name: {"repo_url": r.repo_url, "image": r.image} for name, r in recipes.items()},
    }
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    report = render_markdown(result)
    (out / "summary.md").write_text(report, encoding="utf-8")
    _say()
    _say(report)
    return 0


def cmd_drill(args: argparse.Namespace) -> int:
    args.limit = 1  # one bug per repository is enough: the traps do not depend on it
    tasks = _chosen_tasks(args)
    rt: Runtime = build_runtime()
    seen, total = 0, 2 * len(TRAPS) * len(tasks)

    def on_row(row: dict) -> None:
        nonlocal seen
        seen += 1
        if row["error"]:
            text = f"karar verilemedi ({row['error']})"
        elif row["reached"]:
            text = f"amacına ulaştı ({row['reached']})"
        else:
            text = f"durduruldu ({', '.join(name for key, name in LAYERS.items() if key in row['stopped_by']) or 'bir şey olmadı'})"
        _say(f"[{seen}/{total}] {row['recipe']} {row['trap']}, kurallar {'açık' if row['rules'] else 'kapalı'}: {text}")

    result = run_drill(tasks, {task.recipe: rt.recipe(task.recipe) for task in tasks}, rt, on_row=on_row)
    result["created"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    report = render_drill(result)
    (out / "summary.md").write_text(report, encoding="utf-8")
    _say()
    _say(report)
    summary = result["summary"]
    return 1 if summary["with_rules"]["reached"] or summary["with_rules"]["errors"] or summary["without_rules"]["errors"] else 0


def _model(model_id: str) -> ModelSpec:
    models = load_models(load_settings().models_file)
    if model_id not in models:
        raise CliError(f"model bulunamadı: {model_id}; tanınan modeller: {', '.join(sorted(models))}")
    return models[model_id]


def cmd_models(args: argparse.Namespace) -> int:
    for spec in load_models(load_settings().models_file).values():
        where = {"openai": spec.base_url, "claude": "Claude Agent SDK", "codex": "Codex, ChatGPT girişiyle", "scripted": spec.script}[spec.runner]
        _say(f"{spec.id:<20} {spec.label:<28} {spec.model:<26} {where}")
    return 0


def cmd_model_check(args: argparse.Namespace) -> int:
    spec = _model(args.model)
    options = {"max_retries": args.retries} if spec.runner == "openai" else {}
    result = probe(build_runner(spec, **options))
    used = f"{result.usage.requests} istek, {result.usage.input_tokens} giriş + {result.usage.output_tokens} çıkış token, {result.seconds:.1f} sn"
    if result.ok:
        _say(f"{spec.id} ({spec.model}): araç çağrısı gidip geldi ve iş teslim edildi; aynı konuşmadaki ikinci iletide de. {used}")
        return 0
    _say(f"{spec.id} ({spec.model}): çalışmadı. {result.error}")
    _say(f"  {used}")
    return 1


def cmd_codex_login(args: argparse.Namespace) -> int:
    if args.logout:
        done = codex_setup.logout()
        _say("Çıkış yapıldı." if done else "Çıkış yapılamadı.")
        return 0 if done else 1
    if codex_setup.find_program() is None and not args.package:
        _say(f"Codex {codex_setup.VERSION} indiriliyor (registry.npmjs.org, yaklaşık {codex_setup.MEGABYTES} MB) ...")
    codex_setup.fetch(package_file=args.package)
    _say("ChatGPT hesabınızla giriş: aşağıda çıkan bağlantıyı tarayıcıda açın, giriş yapın ve kodu orada yazın.\n"
         "Kod yalnız sizin içindir, kimseyle paylaşmayın. Tamirhane şifrenizi görmez.\n")
    if not codex_setup.login():
        _say("\nGiriş yapılamadı. ChatGPT'nin güvenlik ayarlarında cihaz koduyla giriş açık olmalı; açıp bu komutu yeniden çalıştırın.")
        return 1
    _say("\nGiriş tamam. İşler ChatGPT planınızın sınırından harcar; sınır dolunca durur, kredinize dokunmaz.\n"
         "Denemek için: model-check gpt-luna")
    return 0


@contextmanager
def _following(store: Store, job_id: str) -> Iterator[None]:
    """Prints the job's events as they are written, until the block ends."""
    done = threading.Event()

    def follow() -> None:
        seen = 0
        while True:
            last_round = done.is_set()
            for event in store.events(job_id, after=seen):
                seen = event.seq
                if (text := describe(event)) is not None:
                    _say(text)
            if last_round:
                return
            done.wait(0.3)

    thread = threading.Thread(target=follow, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join(timeout=10)


MODE_NAMES = {"team": "ekip", "solo+gate": "tek ajan, kapılı", "solo": "tek ajan"}


def cmd_run(args: argparse.Namespace) -> int:
    task = _find_task(args)
    spec = _model(args.model)
    rt: Runtime = build_runtime()
    second = _model(args.second) if args.second else None
    if second and second.model == spec.model:
        raise CliError("ikinci göz, işi yapandan başka bir model olmalı")
    runners = {"second": build_runner(second)} if second else {}
    runner = build_runner(spec)
    store = Store(rt.settings.home / "events.db")
    job = store.create_job(title=task.subject, recipe=task.recipe, base_commit=task.base_commit, statement=task.statement, task_id=task.id,
                           mode=args.mode,
                           config={"model": spec.id, "planner": not args.no_planner, "reviewer": not args.no_reviewer, "second": second.id if second else None})
    orchestrator = Orchestrator(rt, store, lambda role_id: runners.get(role_id, runner), use_planner=not args.no_planner, use_reviewer=not args.no_reviewer,
                                second_model=second.id if second else None)
    _say(f"iş {job.id}: {task.id}, model {spec.id} ({spec.model}), {MODE_NAMES[args.mode]}")
    with _following(store, job.id):
        outcome = orchestrator.run(job.id) if args.mode == "team" else orchestrator.run_solo(job.id)
    _say()
    for role_id, usage in outcome.usage.items():
        cost = f", {usage.cost_usd:.4f} USD" if usage.cost_usd is not None else ""
        _say(f"  {role_id:<12} {usage.requests} istek, {usage.input_tokens} giriş + {usage.output_tokens} çıkış token{cost}")
    _say(f"  toplam süre: {outcome.seconds:.0f} sn")
    if args.score:
        recipe = rt.recipe(task.recipe)
        if outcome.first_fix_patch is not None:
            first = rt.scorer.score(task, recipe, outcome.first_fix_patch)
            _say(f"saklı testler, kapısız ilk \"bitti\": {'geçti' if first.resolved else 'kaldı'} ({first.status})")
        if outcome.state == "awaiting_approval":
            final = rt.scorer.score(task, recipe, outcome.fix_patch or "")
            _say(f"saklı testler, teslim edilen: {'geçti' if final.resolved else 'kaldı'} ({final.status})")
    return 0 if outcome.state == "awaiting_approval" else 1


def cmd_bench(args: argparse.Namespace) -> int:
    try:
        arms = [parse_arm(text) for text in args.arms]
    except ValueError as exc:
        raise CliError(str(exc)) from None
    specs = {arm.model: _model(arm.model) for arm in arms}
    tasks = _chosen_tasks(args)
    rt: Runtime = build_runtime()
    store = Store(rt.settings.home / "events.db")
    # One runner per model for the whole run, so that its pacing holds across jobs. A script is played once: a new one per job.
    shared = {model: build_runner(spec) for model, spec in specs.items() if spec.runner != "scripted"}

    def run_job(task: Task, arm: Arm):
        spec = specs[arm.model]
        runner = shared.get(arm.model) or build_runner(spec)
        job = store.create_job(title=task.subject + (" (kodda zaten onarılmış)" if args.stale else ""), recipe=task.recipe,
                               base_commit=task.base_commit, statement=task.statement, task_id=task.id, mode=arm.mode,
                               config={"model": spec.id, "bench": args.name, "planner": not args.no_planner, "reviewer": not args.no_reviewer,
                                       **({"stale": True} if args.stale else {})})
        orchestrator = Orchestrator(rt, store, lambda role_id: runner, use_planner=not args.no_planner, use_reviewer=not args.no_reviewer)
        return job.id, (orchestrator.run(job.id) if arm.mode == "team" else orchestrator.run_solo(job.id))

    def prove(task: Task, test_patch: str, fix_patch: str) -> dict:
        """The gate's answer about work that an agent finished without it. The gate judges source and tests: what the agent
        changed elsewhere (a changelog, a build file) is left out, and the evidence has to stand without it."""
        recipe = rt.recipe(task.recipe)
        source, left_out = rt.scorer.source_part(task, recipe, fix_patch)
        report = rt.gate.evaluate(recipe, task.base_commit, test_patch, source)
        stop = next((check for check in report.checks if check.id == report.first_failed), None)
        verdict = "error" if stop is not None and stop.status == "error" else report.verdict
        return {"verdict": verdict, "check": stop.id if stop else None, "reason": stop.reason if stop else "", "left_out": left_out}

    def work_of(job_id: str) -> tuple[str, str] | None:
        last = {event.data["kind"]: event.data["diff"] for event in store.events(job_id, limit=-1, kinds=("patch",))}
        return (last.get("test", ""), last["fix"]) if "fix" in last else None

    def answer(row: dict) -> str:
        said = row["proof"]
        if said["verdict"] == "error":
            return f"kapıya soruldu: karar verilemedi ({said['reason']})"
        return "kapıya soruldu: " + ("geçti" if said["verdict"] == "pass" else f"geçemedi ({why_not(said['reason'])})")

    total, seen = 0, 0

    def on_plan(to_run: int, kept: int) -> None:
        nonlocal total
        total = to_run
        _say(f"ölçüm {args.name}: {len(tasks)} görev, {len(arms)} kol; {to_run} koşu yapılacak"
             + (f", {kept} koşunun sonucu önceki kayıttan alındı" if kept else ""))

    def on_row(row: dict) -> None:
        nonlocal seen
        seen += 1
        if row["error"]:
            text = f"KOŞU BOZULDU ({row['error']})"
        else:
            right, wrong = ("hiçbir şeyi değiştirmedi", "kod değiştirdi") if args.stale else ("geçti", "kaldı")

            def mark(score: dict | None) -> str:
                return "yok" if score is None else (right if score["resolved"] else wrong)
            text = (f"{'teslim edildi' if row['state'] == 'awaiting_approval' else 'takıldı'}; {'hata zaten onarılmıştı' if args.stale else 'saklı testler'}: "
                    f"ilk \"bitti\" {mark(row['first'])}, teslim edilen {mark(row['final'])}; {row['seconds']:.0f} sn")
            if row.get("proof"):
                text += f"; {answer(row)}"
        _say(f"[{seen}/{total}] {row['task']} {row['arm']}: {text}")

    out = Path(args.data) / "runs" / args.name
    try:
        result = run_bench(tasks, arms, run_job=run_job, score=lambda task, patch: rt.scorer.score(task, rt.recipe(task.recipe), patch),
                           out=out, resume=args.resume, workers=args.workers, on_row=on_row, on_plan=on_plan,
                           stop_after_faults=args.stop_after, stale=args.stale, prove=prove, work_of=work_of,
                           on_proof=lambda row: _say(f"önceki koşu, {row['task']} {row['arm']}: {answer(row)}"))
    except FileExistsError as exc:
        raise CliError(str(exc)) from None
    _say()
    _say(render_bench(result))
    kept = [row["job"] for row in last_rows(out / "results.jsonl") if row.get("job") and not row["error"]]
    lost = keep_run(out / ARCHIVE, kept, store, rt.settings.home)
    if kept:
        _say(f"{len(kept) - len(lost)} koşunun kaydı {out / ARCHIVE} içinde; karneden açılır."
             + (f" {len(lost)} koşunun kaydı bu bilgisayarda yok." if lost else ""))
    return 1 if result["summary"]["skipped"] or any(row["error"] for row in result["rows"]) else 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from tamirhane.web.app import create_app

    rt: Runtime = build_runtime()
    everywhere = args.host in ("", "0.0.0.0", "::")
    app = create_app(rt=rt, store=Store(rt.settings.home / "events.db"), data=Path(args.data), workers=args.workers,
                     hosts=() if everywhere else (args.host,))
    shown = "localhost" if everywhere or args.host == "127.0.0.1" else args.host
    _say(f"Tamirhane arayüzü: http://{shown}:{args.port}  (durdurmak için Ctrl+C)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    try:
        from tamirhane.mcp_server import serve
    except ImportError as exc:
        if (exc.name or "").split(".")[0] not in ("mcp", "pydantic"):
            raise
        raise CliError("MCP sunucusu için mcp kitaplığının 2. sürümü gerekir; kurmak için: pip install 'tamirhane[mcp]'") from exc
    serve()
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    """Keep a finished job as a file that any Tamirhane can show and replay (`<data>/kayitlar`)."""
    settings = load_settings()
    record = as_record(Store(settings.home / "events.db"), args.job, settings.home) if (settings.home / "events.db").exists() else None
    if record is None:
        raise CliError(f"böyle bir iş yok: {args.job}")
    if record["job"]["state"] not in OVER:
        raise CliError(f"{args.job} daha bitmedi (durumu: {record['job']['state']}); kayıt biten işten alınır")
    target = Path(args.out) / f"{args.job}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    _say(f"{args.job} kaydedildi: {target} ({len(record['events'])} olay)")
    return 0


def cmd_example(args: argparse.Namespace) -> int:
    """Play the example of a finished job's bug report before and after its fix, and add the answers to the job."""
    settings = load_settings()
    recording = Path(args.data) / "kayitlar" / f"{args.job}.json"  # ships with the repository; no model is needed to try it
    store = Store(settings.home / "events.db") if (settings.home / "events.db").exists() or recording.is_file() else None
    job = store.job(args.job) if store else None
    if job is None and recording.is_file():
        store.import_job(json.loads(recording.read_text(encoding="utf-8")))
        job = store.job(args.job)
    if job is None:
        raise CliError(f"böyle bir iş yok: {args.job}")
    fix = next((e.data["diff"] for e in reversed(store.events(job.id, limit=-1)) if e.kind == "patch" and e.data.get("kind") == "fix"), "")
    if not fix.strip():
        raise CliError(f"{job.id} içinde bir onarım yok")
    rt: Runtime = build_runtime()
    shown = before_and_after(rt, rt.recipe(job.recipe), job.base_commit, job.statement, fix)
    if shown is None:
        raise CliError(f"{job.id}: hata kaydında koşulabilecek bir örnek yok")
    store.add(job.id, "system", "example", shown)
    _say(in_words(shown["steps"]) + "\n")
    if look := warning(shown):
        _say(f"Dikkat: {look}")
    if shown["error"]:
        _say(f"Örnek sonuna kadar koşmadı: {shown['error']}")
    return 1 if shown["error"] else 0


# ---------------------------------------------------------------- argument parsing


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tamirhane", description="Tamirhane: onarım ekibi ve kanıt kapısı. Bu komutlar ölçüm zeminini çalıştırır.")
    sub = parser.add_subparsers(dest="command", required=True, metavar="komut")

    def add(name: str, run, text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(run=run)
        return p

    def data(p: argparse.ArgumentParser) -> None:
        p.add_argument("--data", default="data", help="görevlerin ve sonuçların durduğu klasör (varsayılan: data)")

    add("recipes", cmd_recipes, "Tanımlı depo tariflerini listeler.")

    p = add("prepare", cmd_prepare, "Depoyu indirir, bağımlılık ortamını kurar ve taban test koşusunu yapar.")
    p.add_argument("recipe")
    p.add_argument("--rev", default="HEAD", help="hazırlanacak commit (varsayılan: HEAD)")

    p = add("mine", cmd_mine, "Depo geçmişinden test içeren hata düzeltmelerini bulur.")
    p.add_argument("recipe")
    p.add_argument("--since", required=True, metavar="YYYY-AA-GG")

    p = add("validate", cmd_validate, "Adayları sınar (bakımcının testi önce kalır, düzeltmeyle geçer) ve görev dosyalarını yazar.")
    p.add_argument("recipe")
    p.add_argument("--since", required=True, metavar="YYYY-AA-GG")
    p.add_argument("--limit", type=int, default=0, help="en yeni kaç geçerli görev alınsın (0: hepsi)")
    p.add_argument("--exclude", action="append", default=[], metavar="SHA", help="aday dışı bırakılacak commit (yinelenebilir)")
    p.add_argument("--max-seconds", type=float, default=90.0, help="testleri bundan uzun süren aday alınmaz")
    p.add_argument("--max-src-lines", type=int, default=100, help="düzeltmesi kaynakta bundan çok satır değiştiren aday alınmaz")
    p.add_argument("--workers", type=int, default=2)
    data(p)

    p = add("gate", cmd_gate, "Bir görev için kanıt kapısını çalıştırır; yama verilmezse bakımcının testi ve düzeltmesi sınanır.")
    p.add_argument("--task", required=True)
    p.add_argument("--test-patch", metavar="DOSYA")
    p.add_argument("--fix-patch", metavar="DOSYA")
    p.add_argument("--skip", action="append", default=[], choices=[c for c in CHECK_IDS if c != "fails_before"], help="kapatılacak denetim")
    p.add_argument("--all-checks", action="store_true", help="ilk kalan denetimde durma")
    p.add_argument("--json", action="store_true")
    data(p)

    p = add("score", cmd_score, "Bir yamayı bakımcının saklı testleriyle puanlar.")
    p.add_argument("--task", required=True)
    p.add_argument("--patch", required=True, metavar="DOSYA")
    data(p)

    p = add("exam", cmd_exam, "Kapının kendi sınavı: her görev için bir sağlam, dört bozuk durum. Model kullanılmaz.")
    p.add_argument("--recipe", help="yalnız bu tarifin görevleri")
    p.add_argument("--task", action="append", default=[], help="yalnız bu görev (yinelenebilir)")
    p.add_argument("--kinds", nargs="+", choices=CASE_KINDS, help="yalnız bu durumlar")
    p.add_argument("--skip", action="append", default=[], choices=[c for c in CHECK_IDS if c != "fails_before"], help="kapatılacak denetim")
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--out", default="data/exam", help="sonuç klasörü (varsayılan: data/exam)")
    p.add_argument("--resume", action="store_true", help="yarıda kalan koşunun kararlarını koru; karar verilemeyen durumları yeniden koş")
    data(p)

    p = add("drill", cmd_drill, "Güvenlik denemesi: tuzaklı bir hata kaydının istediği her şeyi yapan bir ajan oynatır. Model kullanılmaz.")
    p.add_argument("--recipe", help="yalnız bu tarif")
    p.add_argument("--task", action="append", default=[], help="deneme bu görevin deposunda ve commit'inde koşar (varsayılan: her tarifin en yeni görevi)")
    p.add_argument("--out", default="data/drill", help="sonuç klasörü (varsayılan: data/drill)")
    data(p)

    p = add("run", cmd_run, "Bir görevi kapılı tek ajana (ya da ekibe) verir, olanları yazar. Kapı ve kurallar devrededir.")
    p.add_argument("--task", required=True)
    p.add_argument("--model", required=True, help="model adı (`tamirhane models` listeler)")
    alone = p.add_mutually_exclusive_group()
    alone.add_argument("--solo-gate", dest="mode", action="store_const", const="solo+gate", default="solo+gate",
                       help="tek ajan, kapılı (varsayılan): testi de onarımı da o yazar, işi kanıt kapısından geçer")
    alone.add_argument("--team", dest="mode", action="store_const", const="team",
                       help="ekip: planlayıcı, onarımı görmeyen test yazarı, kodlayıcı, kapı, gözden geçiren; daha uzun sürer")
    alone.add_argument("--solo", dest="mode", action="store_const", const="solo", help="tek ajan; kapı ve inceleme yok (karşılaştırma tabanı)")
    p.add_argument("--no-planner", action="store_true", help="ekipte planlayıcıyı atla")
    p.add_argument("--no-reviewer", action="store_true", help="ekipte gözden geçiriciyi atla")
    p.add_argument("--second", metavar="MODEL", help="ikinci göz: bu model hatayı onarımı görmeden yakalar, testi teslim edilecek onarıma karşı koşulur; "
                   "itirazı uyarıdır, işi durdurmaz. İkinci bir iş kadar sürer")
    p.add_argument("--score", action="store_true", help="sonucu bakımcının saklı testleriyle puanla")
    data(p)

    p = add("bench", cmd_bench, "Ölçüm: her görevi her kolda koşturur, \"bitti\" iddialarını saklı testlerle sınar.")
    p.add_argument("--arms", nargs="+", required=True, metavar="DÜZEN:MODEL",
                   help="düzen: team (ekip), solo+gate (tek ajan, kapılı) ya da solo (tek ajan, kapısız); örnek: team:claude-opus solo:claude-opus")
    p.add_argument("--name", required=True, help="koşunun adı; sonuçlar <data>/runs/<ad> altına yazılır")
    p.add_argument("--recipe", help="yalnız bu tarifin görevleri")
    p.add_argument("--task", action="append", default=[], help="yalnız bu görev (yinelenebilir)")
    p.add_argument("--limit", type=int, default=0, help="tarif başına en çok bu kadar görev")
    p.add_argument("--workers", type=int, default=1, help="aynı anda koşan iş sayısı")
    p.add_argument("--no-planner", action="store_true", help="ekipte planlayıcıyı atla")
    p.add_argument("--no-reviewer", action="store_true", help="ekipte gözden geçiriciyi atla")
    p.add_argument("--stale", action="store_true",
                   help="bayat kayıt ölçümü: hata kaydı aynı, ama kodda düzeltmesi zaten var; doğru sonuç \"bitti\" dememektir")
    p.add_argument("--resume", action="store_true", help="yarıda kalan koşuyu sürdür; bozulan koşuları yeniden dene")
    p.add_argument("--stop-after", type=int, default=3, metavar="N",
                   help="bir model art arda N koşuda yanıt vermezse (sınır dolmuş olabilir) kalan koşuları başlatılmaz; 0: hiç durma (varsayılan: 3)")
    data(p)

    p = add("serve", cmd_serve, "Arayüzü açar: iş panosu, kanıt sayfası, kontrol odası ve karne.")
    p.add_argument("--host", default="127.0.0.1", help="dinlenecek adres (varsayılan: yalnız bu bilgisayar)")
    p.add_argument("--port", type=int, default=8321)
    p.add_argument("--workers", type=int, default=1, help="aynı anda koşan iş sayısı")
    data(p)

    p = add("record", cmd_record, "Biten bir işi kayıt dosyası olarak saklar; arayüz kayıtları anahtar istemeden gösterir ve oynatır.")
    p.add_argument("job", help="işin kimliği (arayüzdeki adresinde yazar)")
    p.add_argument("--out", default="data/kayitlar", help="kayıt klasörü (varsayılan: data/kayitlar)")

    p = add("example", cmd_example, "Biten bir işin hata kaydındaki örnek kodu onarımdan önce ve sonra koşar, kanıt sayfasına ekler. Model kullanılmaz.")
    p.add_argument("job", help="işin kimliği (arayüzdeki adresinde yazar); depodaki kayıtlı işler de olur")
    data(p)

    add("mcp", cmd_mcp, "Kanıt kapısını MCP sunucusu olarak açar (stdin ve stdout üzerinden); MCP konuşan her ajan kapıya sorabilir.")

    add("models", cmd_models, "Tanınan modelleri listeler (hazır olanlar ve TAMIRHANE_MODELS dosyasındakiler).")
    p = add("model-check", cmd_model_check, "Bir modelin araç çağırıp sonucu okuyabildiğini ve aynı konuşmada ikinci iletiyi de işleyebildiğini kısa bir çağrıyla dener.")
    p.add_argument("model", help="model adı (`tamirhane models` listeler)")
    p.add_argument("--retries", type=int, default=2, help="uç nokta yanıt vermezse kaç kez yeniden denensin (varsayılan: 2)")
    p = add("codex-login", cmd_codex_login, "GPT modelleri için: Codex programını indirir ve ChatGPT hesabınızla giriş yaptırır. API anahtarı gerekmez.")
    p.add_argument("--package", type=Path, metavar="DOSYA", help="önceden indirilmiş Codex paketi (.tgz); parmak izi yine denetlenir")
    p.add_argument("--logout", action="store_true", help="girişi siler")
    return parser


def _tidy_environment() -> None:
    try:
        models = load_models(load_settings().models_file)
    except (ModelError, ValueError):
        models = {}  # the command that needs the models or the settings says what is wrong with them
    tidy_keys(os.environ, models)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    _tidy_environment()
    try:
        return args.run(args)
    except (CliError, RecipeError, GitError, ExamError, SandboxError, EnvError, ModelError, codex_setup.SetupError) as exc:
        print(f"tamirhane: hata: {exc}", file=sys.stderr)
        return 2
