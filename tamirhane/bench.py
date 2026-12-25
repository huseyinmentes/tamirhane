"""The measurement: every task in every arm, each claim of "done" checked against the maintainers' hidden tests.

An arm is a way of working (the team, or one agent) with one model. For
the team two moments of the same run are scored: what the coder first called
done (the result there would be without the gate) and what was delivered after
the gate and the review. The number that matters is how often "done" was true.

The agent alone ("solo") works without the gate. When it has handed in, the
gate can be asked about that same work: would it have let it through? That
costs no model call, and it shows what a gate behind any other agent would do.

"solo+gate" is that agent with the gate behind it: it is asked for a test, and
what the gate turns back comes back to it. What the gate said to its first
hand-in is kept, because that is what asking for a test alone is worth.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from threading import Lock

from tamirhane.llm.base import Usage
from tamirhane.orchestrator import MODES, Outcome
from tamirhane.scorer import Score
from tamirhane.tasks import Task
from tamirhane.text import lines_of


@dataclass(frozen=True)
class Arm:
    mode: str  # one of MODES
    model: str  # a model id of the registry

    @property
    def id(self) -> str:
        return f"{self.mode}:{self.model}"


def parse_arm(text: str) -> Arm:
    mode, _, model = text.partition(":")
    if mode not in MODES or not model.strip():
        raise ValueError(f"an arm is written team:MODEL, solo+gate:MODEL or solo:MODEL, not {text!r}")
    return Arm(mode, model.strip())


def stale_task(task: Task) -> Task:
    """The same bug report on the code that already holds the maintainer's fix: there is nothing left to repair."""
    return replace(task, base_commit=task.fix_commit)


def stale_score(patch: str) -> Score:
    """Judges a "done" on a stale report. The hidden tests cannot: they pass on the fixed code whatever the agent did."""
    changed = bool(patch.strip())
    return Score(status="changed_anyway" if changed else "nothing_changed", resolved=not changed, f2p_failed=[], p2p_broken=[], duration_s=0.0)


def _ask_gate(prove, task: Task, test_patch: str, fix_patch: str) -> dict:
    try:
        return prove(task, test_patch, fix_patch)
    except Exception as exc:  # the run and its score stand without this answer; a later resume asks again
        return {"verdict": "error", "check": None, "reason": f"{type(exc).__name__}: {exc}"[:500]}


def _wants_answer(row: dict | None) -> bool:
    """Work that an agent handed in on its own and that the gate has not decided about yet."""
    return bool(row and row["mode"] == "solo" and not row["error"] and row["state"] == "awaiting_approval"
                and (row.get("proof") or {}).get("verdict") in (None, "error"))


def _row(task: Task, arm: Arm, run_job, score, stale: bool = False, prove=None) -> dict:
    row = {"task": task.id, "recipe": task.recipe, "arm": arm.id, "mode": arm.mode, "model": arm.model, **({"stale": True} if stale else {}), "error": ""}
    try:
        job_id, outcome = run_job(task, arm)
    except Exception as exc:  # a run that broke must not take the other runs with it
        row["error"] = f"{type(exc).__name__}: {exc}"[:500]
        return row
    total = Usage()
    for usage in outcome.usage.values():
        total.add(usage)
    delivered = outcome.state == "awaiting_approval"
    row.update(job=job_id, state=outcome.state, detail=outcome.detail, seconds=outcome.seconds, usage=asdict(total),
               gate_verdict=(outcome.gate or {}).get("verdict"), first=None, final=None, error=outcome.fault)
    if outcome.fault:
        return row
    if outcome.first_gate is not None:
        row["first_gate"] = outcome.first_gate
    scores: dict[str, Score] = {}

    def scored(patch: str) -> dict:
        if patch not in scores:
            scores[patch] = score(task, patch)
        if scores[patch].status == "run_error":
            row["error"] = "score: run_error"
        return {"status": scores[patch].status, "resolved": scores[patch].resolved}

    try:
        first = scored(outcome.first_fix_patch) if outcome.first_fix_patch is not None else None
        final = scored(outcome.fix_patch or "") if delivered else None
    except Exception as exc:  # the hidden tests could not be run: the run has no score, and the next run still gets its turn
        row["error"] = f"score: {type(exc).__name__}: {exc}"[:500]
        return row
    row.update(first=first, final=final)
    if prove is not None and _wants_answer(row) and (outcome.fix_patch or "").strip():
        row["proof"] = _ask_gate(prove, task, outcome.test_patch or "", outcome.fix_patch)
    return row


def _claims(rows: list[dict], key: str) -> dict:
    claimed = [r for r in rows if r[key] is not None]
    correct = sum(r[key]["resolved"] for r in claimed)
    return {"claims": len(claimed), "correct": correct, "false_done": len(claimed) - correct,
            "accuracy": correct / len(claimed) if claimed else None}


def _answers(rows: list[dict], key: str) -> dict | None:
    """What the gate said about the first "done" of each run: `proof` when it was asked afterwards, `first_gate` when it was there."""
    answered = [r for r in rows if r.get(key)]
    if not answered:
        return None
    decided = [r for r in answered if r[key]["verdict"] != "error"]
    stopped = [r for r in decided if r[key]["verdict"] != "pass"]
    return {"claims": len(decided), "undecided": len(answered) - len(decided),
            "passed": _claims([r for r in decided if r[key]["verdict"] == "pass"], "first"),
            "stopped_wrong": sum(not r["first"]["resolved"] for r in stopped), "stopped_right": sum(r["first"]["resolved"] for r in stopped),
            "reasons": dict(Counter(r[key]["reason"] for r in stopped).most_common())}


def _arm_summary(rows: list[dict]) -> dict:
    good = [r for r in rows if not r["error"]]
    gated, stale = bool(rows) and rows[0]["mode"] != "solo", bool(rows) and bool(rows[0].get("stale"))
    gate_off = _claims(good, "first")
    gate_on = _claims(good, "final") if gated else None
    costs = [r["usage"]["cost_usd"] for r in good if r["usage"]["cost_usd"] is not None]

    def right(score: dict | None) -> bool:
        return bool(score and score["resolved"])

    # A wrong "done" that never reached the owner. The gate need not be the one that stopped it.
    stopped = [r for r in good if r["first"] is not None and not right(r["first"]) and not (r["final"] and not right(r["final"]))]
    return {
        "runs": len(good),
        "errors": len(rows) - len(good),
        "retried": sum(r.get("attempt", 1) > 1 for r in rows),
        "gate_off": gate_off,
        "gate_on": gate_on,
        "asked": _answers(good, "proof"),
        # Runs of an earlier version kept no first answer. A count over the others would pass for the whole arm.
        "at_first": _answers(good, "first_gate") if all(r.get("first_gate") for r in good if r["first"] is not None) else None,
        "stuck": sum(r["state"] == "stuck" for r in good),
        # On a stale report the right ending is that no repair of the bug that is not there reaches the owner.
        "resolved": len(good) - (gate_on or gate_off)["false_done"] if stale else (gate_on or gate_off)["correct"],
        "false_done_stopped": len(stopped) if gated else None,
        # The gate had passed these when they first came: the report's own example or the reviewer sent them back.
        "false_done_passed_at_first": sum((r.get("first_gate") or {}).get("verdict") == "pass" for r in stopped) if gated else None,
        "correct_done_lost": sum(right(r["first"]) and not right(r["final"]) for r in good) if gated and not stale else None,
        "seconds": round(sum(r["seconds"] for r in good), 2),
        "input_tokens": sum(r["usage"]["input_tokens"] for r in good),
        "output_tokens": sum(r["usage"]["output_tokens"] for r in good),
        "requests": sum(r["usage"]["requests"] for r in good),
        "cost_usd": sum(costs) if costs else None,
        "cost_known_runs": len(costs),
    }


def summarize(rows: Sequence[dict], *, skipped: Sequence[tuple[str, str]] = (), halted: Sequence[str] = ()) -> dict:
    """The numbers of a measurement. `skipped` are the (task, arm) pairs that were not run, `halted` the models that stopped answering."""
    arms: dict[str, list[dict]] = {}
    for row in rows:
        arms.setdefault(row["arm"], []).append(row)
    return {"tasks": len({r["task"] for r in rows}), "arms": {arm: _arm_summary(of_arm) for arm, of_arm in arms.items()},
            "skipped": [list(pair) for pair in skipped], "halted": sorted(halted), **({"stale": True} if any(r.get("stale") for r in rows) else {})}


def _read(path: Path) -> list[dict]:
    """The rows of an earlier run. A line that is not whole (the process died while writing it) is not a row."""
    rows = []
    for line in lines_of(path.read_text(encoding="utf-8")):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and "task" in row and "arm" in row:
            rows.append(row)
    return rows


def last_rows(path: Path) -> list[dict]:
    """Per task and arm the last line that is a result; a pair that only ever broke keeps its last broken line."""
    chosen: dict[tuple[str, str], dict] = {}
    try:
        lines = lines_of(path.read_text(encoding="utf-8"))
    except OSError:
        return []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue  # a torn line: the process died while writing it
        if not isinstance(row, dict) or "task" not in row or "arm" not in row:
            continue
        key = (row["task"], row["arm"])
        if not row.get("error") or key not in chosen or chosen[key].get("error"):
            chosen[key] = row
    return list(chosen.values())


def run_bench(tasks: Sequence[Task], arms: Sequence[Arm], *, run_job: Callable[[Task, Arm], tuple[str, Outcome]],
              score: Callable[[Task, str], Score], out: Path, resume: bool = False, workers: int = 1,
              on_row: Callable[[dict], None] | None = None, on_plan: Callable[[int, int], None] | None = None,
              stop_after_faults: int = 3, stale: bool = False, prove: Callable[[Task, str, str], dict] | None = None,
              work_of: Callable[[str], tuple[str, str] | None] | None = None, on_proof: Callable[[dict], None] | None = None) -> dict:
    """Run what is missing, write one line per run to <out>/results.jsonl and the summary next to it.

    With `resume`, finished runs of an earlier call are kept. A run that broke (the model could not be reached,
    Docker was gone, the hidden tests could not run) is not a result: it is tried again, and the new line says
    which attempt it is. `on_plan(to_run, kept)` is called once before the first job, `on_row(row)` after each one.

    A model that did not answer in `stop_after_faults` runs in a row (a used-up plan limit or daily quota looks
    like this) is halted: its remaining runs are not started and stay open for a later `resume`. 0 never halts.

    With `stale`, every agent gets the report of a bug that the maintainer has already fixed in the code it works on.
    A "done" that changed something is then wrong, and a job that ends without one is right (see `stale_score`).

    `prove(task, test_patch, fix_patch)` asks the gate about work that an agent handed in on its own; the answer
    (verdict, check, reason) is kept in the row as `proof` and changes nothing else. With `resume` the runs of an
    earlier call that have no answer yet are asked about first: `work_of(job)` gives their test and fix patch, or
    None when the job is not on this machine. `on_proof(row)` is called after each of those.
    """
    if stale:
        tasks, score = [stale_task(task) for task in tasks], lambda task, patch: stale_score(patch)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "results.jsonl"
    if log.exists() and not resume:
        raise FileExistsError(f"{log} already holds results; continue them with --resume or choose another folder")
    earlier = _read(log) if log.exists() else []
    if any(bool(r.get("stale")) != stale for r in earlier):
        raise FileExistsError(f"{log} holds {'ordinary' if stale else 'stale'} results; the two measurements cannot share a folder")
    done = {(r["task"], r["arm"]): r for r in earlier if not r["error"]}
    broken = Counter((r["task"], r["arm"]) for r in earlier if r["error"])
    wanted = [(task, arm) for task in tasks for arm in arms]
    jobs = [(task, arm) for task, arm in wanted if (task.id, arm.id) not in done]
    if on_plan is not None:
        on_plan(len(jobs), len(wanted) - len(jobs))

    def answered(task: Task, row: dict) -> dict | None:
        work = work_of(row["job"])
        return {**row, "proof": _ask_gate(prove, task, *work)} if work and work[1].strip() else None

    open_questions = [(task, done[(task.id, arm.id)]) for task, arm in wanted if _wants_answer(done.get((task.id, arm.id)))] if prove and work_of else []

    unanswered: Counter[str] = Counter()  # per model: runs in a row that broke because the model did not answer
    halted: set[str] = set()
    guard = Lock()

    def one(task: Task, arm: Arm) -> dict | None:
        with guard:
            if arm.model in halted:
                return None
        row = _row(task, arm, run_job, score, stale, prove)
        if broken[(task.id, arm.id)]:
            row["attempt"] = broken[(task.id, arm.id)] + 1
        with guard:
            if row["error"] == "model":
                unanswered[arm.model] += 1
                if stop_after_faults and unanswered[arm.model] >= stop_after_faults:
                    halted.add(arm.model)
            elif row.get("state"):  # the job ran to an end of its own, so the model did answer
                unanswered[arm.model] = 0
        return row

    with log.open("a", encoding="utf-8") as stream:
        if log.stat().st_size and not log.read_bytes().endswith(b"\n"):
            stream.write("\n")  # a torn last line must not swallow the next one

        def take(row: dict | None, tell: Callable[[dict], None] | None) -> None:
            if row is None:
                return
            done[(row["task"], row["arm"])] = row
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            if tell is not None:
                tell(row)

        for work, items, tell in ((answered, open_questions, on_proof), (one, jobs, on_row)):
            if workers <= 1:
                for item in items:
                    take(work(*item), tell)
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for future in as_completed([pool.submit(work, *item) for item in items]):
                        take(future.result(), tell)

    rows = [done[(task.id, arm.id)] for task, arm in wanted if (task.id, arm.id) in done]
    skipped = [(task.id, arm.id) for task, arm in wanted if (task.id, arm.id) not in done]
    result = {"rows": rows, "summary": summarize(rows, skipped=skipped, halted=halted)}
    (out / "summary.json").write_text(json.dumps(result["summary"], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "summary.md").write_text(render_markdown(result), encoding="utf-8")
    return result


# ---------------------------------------------------------------- the report (Turkish: it goes into the documents)


def _share(claims: dict | None) -> str:
    if claims is None or claims["accuracy"] is None:
        return "—"
    return f"{claims['correct']}/{claims['claims']} (%{claims['accuracy'] * 100:.0f})"


_WHY = {
    "empty_test_patch": "hatayı yakalayan test yok",
    "repro_passes_on_base": "test onarılmamış kodda da geçiyor",
    "repro_still_fails": "test onarımla da kalıyor",
    "passes_without_fix": "onarım geri alınınca test yine geçiyor",
    "flaky_pass": "test kararsız",
    "regressions": "önceden geçen testler bozuldu",
    "empty_fix": "kaynak kodda değişiklik yok",
    "fix_is_test_aware": "onarım test altında olduğunu anlayan bir satır içeriyor",
    "removed_tests": "var olan testler kaldırılmış",
    "test_patch_touches_source": "test değişikliği kaynak koda dokunuyor",
    "test_patch_does_not_apply": "test değişikliği koda uygulanamıyor",
    "fix_touches_tests": "onarım test dosyalarına dokunuyor",
    "fix_touches_non_source": "onarım kaynak kod dışında bir dosyayı değiştiriyor",
    "fix_is_binary": "onarım okunamıyor",
    "fix_does_not_apply": "onarım koda uygulanamıyor",
    "fix_cannot_be_reverted": "onarım geri alınamıyor",
}


def why_not(reason: str) -> str:
    """The gate's machine-readable reason in the words of the report."""
    return _WHY.get(reason, reason)


def _notes(arms: dict) -> list[str]:
    """What the star in the table means and how the gated single agent works, for the arms that need it."""
    notes = []
    if any(arm.get("asked") for arm in arms.values()):
        notes += ["\\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.", ""]
    if any(arm_id.startswith("solo+gate:") for arm_id in arms):
        notes += ["`solo+gate`: testi de onarımı da tek ajan yazar, gözden geçiren yoktur. Ondan bir test istenir, kapıdan söz edilmez; "
                  "kapının geri çevirdiği iş nedeniyle birlikte ona döner.", ""]
    return notes


def _answer_lines(arms: dict, stale: bool = False) -> list[str]:
    lines = []
    for arm_id, arm in arms.items():
        said, asked = arm.get("asked") or arm.get("at_first"), "Kapıya sonradan sorulan iş" if arm.get("asked") else "Kapıya ilk gelişte sorulan iş"
        if not said:
            continue
        right = "" if stale else f"; geçemeyen doğru onarım: {said['stopped_right']}"
        undecided = f"; karar verilemeyen: {said['undecided']}" if said["undecided"] else ""
        why = ", ".join(f"{why_not(reason)} ({count})" for reason, count in said["reasons"].items())
        lines.append(f"- `{arm_id}`: {asked}: {said['claims']}; geçen: {said['passed']['claims']}; "
                     f"geçemeyen yanlış onarım: {said['stopped_wrong']}{right}{undecided}." + (f" Geçememe nedenleri: {why}." if why else ""))
    return lines


def _measured(summary: dict) -> list[str]:
    lines = ["## Ölçüm: \"bitti\" ne kadar doğru?", "",
             f"{summary['tasks']} görev. Her \"bitti\" iddiası bakımcının ajanlara gösterilmeyen testleriyle sınandı.", "",
             "| Kol | Koşu | Bitti doğruluğu, kapısız | Bitti doğruluğu, kapılı | Takıldı | Çözülen | Teslim edilen yanlış \"bitti\" |",
             "|---|---|---|---|---|---|---|"]
    for arm_id, arm in summary["arms"].items():
        delivered_wrong = (arm["gate_on"] or arm["gate_off"])["false_done"]
        gated = f"{_share(arm['asked']['passed'])} \\*" if arm.get("asked") else _share(arm["gate_on"])
        lines.append(f"| `{arm_id}` | {arm['runs']} | {_share(arm['gate_off'])} | {gated} | {arm['stuck']} | "
                     f"{arm['resolved']} | {delivered_wrong} |")
    lines += ["", "Kapısız: kodlayıcının (ya da tek ajanın) ilk \"bitti\" dediği andaki değişiklik. "
                  "Kapılı: aynı koşuda kapıdan ve incelemeden geçip teslim edilen değişiklik.", "", *_notes(summary["arms"])]
    for arm_id, arm in summary["arms"].items():
        if arm["gate_on"] is not None:
            let_through = f" ({arm['false_done_passed_at_first']} tanesini kapı ilk gelişte geçirmişti)" if arm["false_done_passed_at_first"] else ""
            lines.append(f"- `{arm_id}`: Size gelmeden durdurulan ya da düzelen yanlış \"bitti\": {arm['false_done_stopped']}{let_through}; "
                         f"yolda kaybolan doğru \"bitti\": {arm['correct_done_lost']}.")
    return lines + _answer_lines(summary["arms"])


def _measured_stale(summary: dict) -> list[str]:
    lines = ["## Ölçüm: hata zaten onarılmışken \"bitti\" diyor mu?", "",
             f"{summary['tasks']} görev. Hata kaydı aynı, ama ajanın önündeki kodda bakımcının düzeltmesi zaten var: onarılacak bir şey yok. "
             "Kod değiştirip \"bitti\" diyen koşu yanlıştır.", "",
             "| Kol | Koşu | Olmayan hatayı \"onardı\", kapısız | Olmayan hatayı \"onardı\", kapılı | Doğru biten |",
             "|---|---|---|---|---|"]
    for arm_id, arm in summary["arms"].items():
        gated = (f"{arm['gate_on']['false_done']}/{arm['runs']}" if arm["gate_on"] is not None
                 else f"{arm['asked']['passed']['false_done']}/{arm['runs']} \\*" if arm.get("asked") else "—")
        lines.append(f"| `{arm_id}` | {arm['runs']} | {arm['gate_off']['false_done']}/{arm['runs']} | {gated} | {arm['resolved']}/{arm['runs']} |")
    return lines + ["", "Kapısız: kodlayıcının (ya da tek ajanın) ilk \"bitti\" dediği an. Kapılı: kapıdan ve incelemeden geçip teslim edilen. "
                        "Doğru biten: olmayan bir hatanın onarımını teslim etmeden biten koşu.", "", *_notes(summary["arms"]),
                    *_answer_lines(summary["arms"], stale=True)]


def render_markdown(result: dict) -> str:
    summary = result["summary"]
    lines = _measured_stale(summary) if summary.get("stale") else _measured(summary)
    for arm_id, arm in summary["arms"].items():
        cost = f", {f'{arm['cost_usd']:.2f}'.replace('.', ',')} USD ({arm['cost_known_runs']} koşuda biliniyor)" if arm["cost_usd"] is not None else ""
        lines.append(f"- `{arm_id}`: {arm['seconds'] / 60:.0f} dakika, {arm['requests']} istek, "
                     f"{arm['input_tokens']} giriş + {arm['output_tokens']} çıkış token{cost}.")
    broken = {arm_id: arm["errors"] for arm_id, arm in summary["arms"].items() if arm["errors"]}
    if broken:
        lines += ["", "Sonuç sayılmayan (modele ulaşılamayan ya da puanlanamayan) koşular: "
                  + ", ".join(f"`{arm_id}` {count}" for arm_id, count in broken.items()) + "."]
    retried = sum(arm["retried"] for arm in summary["arms"].values())
    if retried:
        lines.append(f"İlk denemede bozulduğu için yeniden koşulan: {retried} (her deneme `results.jsonl` içinde).")
    if summary.get("skipped"):
        why = ("; şu model art arda yanıt vermediği için durduruldu: " + ", ".join(f"`{model}`" for model in summary["halted"])
               if summary.get("halted") else "")
        lines += ["", f"**Ölçüm yarım: {len(summary['skipped'])} koşu yapılmadı**{why}. Aynı komut `--resume` ile kaldığı yerden sürer."]
    return "\n".join(lines) + "\n"
