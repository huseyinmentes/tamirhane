# Final review of m2-ajan-ekibi at 5a5aea4 (fresh reviewer, model fable, 2026-12-25 06:52 UTC)

Verdict: With fixes. Experiments of the reviewer were run in a scratch folder and are not kept.

## Critical
C1. Coder may change anything that is not a test path, so the gate passes a change that fixes nothing; the scorer is fooled the same way.
- Where: policy.py:48, gate.py:93-105, scorer.py:84-92, tree.py:45.
- Policy denies the coder only test paths. Hygiene rejects only test paths and six literal "test-aware" patterns. `src_globs` exists in every recipe but only the miner uses it.
- (a) A "fix" that is only a root `conftest.py` flipping failed reports to passed is allowed by Policy and passes hygiene; the four run checks read only JUnit statuses. `pyproject.toml`, `sitecustomize.py` equally writable.
- (b) `Scorer.score` applies the whole candidate patch, then lays hidden tests on top: the same file makes hidden tests pass.
- (c) `.gitattributes` with `*.py -diff`: `git diff --binary` emits the fix as `GIT binary patch`; test-aware scan sees no added lines; reviewer and owner see base85.
- Suggested fix: Policy: role with `writes == "source"` may write only where `recipe.is_src_path(rel)`. Hygiene: fail when a fix path is not a source path or a section is binary (exam re-run; all 20 tasks' src_files lie inside src_globs). Add `--text` to `_DIFF`. Scorer: refuse or strip non-source sections. Add a harness-tampering kind to the exam.

## Important
I1. claude_sdk.py:134-147: `verbatim_prompts` is off, so `@/path` in a prompt makes Claude Code read a file outside Policy.check and the event record (SDK types.py:2856-2884, client.py:302-313). Fix: `verbatim_prompts=True` + assertion in tests/test_llm_claude.py. Bundled CLI 2.1.358 >= required 2.1.248.
I2. claude_sdk.py, not settleable from the cloud: (a) `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS=0` (:50): does 0 mean never or after 0 ms? (b) `--max-turns` (:143) assumed per `send`; if per session, coder's 2nd/3rd attempts end at once as max_turns. (c) no watchdog in `send` (:95-100): a silent CLI holds the single UI worker forever; no stop button. First-run order: `tamirhane model-check claude-haiku`; one team job on loguru-e63fe537; watch that a full-suite run_tests() returns inline, that the coder's second send after a gate rejection gets a full turn allowance, that every call shows a `hook` event.
  Checked right: option names/types, `tools=[]` -> `--tools=`, `--setting-sources=`, `mcp__tamirhane__<tool>` names and allowed_tools, JSON-schema dicts, ToolAnnotations(maxResultSizeChars), hook signature/return shape, on_failure="block", concurrent control requests, message/usage attributes, no bypass mode (root ok), thread-owned loop, model ids exist in bundled CLI, Dockerfile installs `claude` extra.
I3. After a restart a job that was still queued stays "Sırada" forever (store.py:19,181-189; web/app.py:155-157). `interrupt_running` covers only the five active states; create_app starts an empty queue. Related: interrupt_running also marks jobs of a live `bench`/`run` process on the same events.db as interrupted. Fix: re-submit queued jobs at start or mark them stuck with a reason.
I4. workspace.py:119-135,155-161: `search` over a directory follows a symlinked file out of the tree (read_file and direct search refuse). Fix: skip symlinks in `_walk` or resolve each file.
I5. Dispute path: coder's fix stays in `.git` while the test author "sees no fix" (orchestrator.py:271-273, workspace.py:215). tree.diff() stages the fix, reverse apply cleans only working files, `_copy` copies `.git` into the sandbox copy; run_command can unpack the blob. Fix: give copies an empty `.git`, or take the fix out with a scratch index.
I6. junit.py:63-65 with gate.py:190: `#N` suffix does not survive when the test patch adds a test with an already-used name ahead of an existing one: the old test gets a new id and its regression is never looked at. Fix: number duplicates within suite and file, or treat a changed count of a duplicated name as suspect.
I7. INTENT 4 / spec "Onayla ve PR aç" exist only in weaker form and README does not say so. No PR code; approval gates only /api/jobs/{id}/patch; the same diff is served before approval by /api/jobs/{id} and /trace (web/app.py:241-281). README "Sınırlar" needs a line; owner should confirm.

## Minor
M1. Claims without data: PROGRESS:57 job 083d2dc90a numbers have no file; PROGRESS:55 "ilk bitti saklı testleri de geçti" has no score file; PROGRESS:83 says trees come from `git archive` (code uses read-tree + checkout-index); data/exam*/ holds local path <veri>/... on 170 lines.
M2. sandbox.py:158-160: a command that prints `docker: ` and exits 125 is taken for a Docker failure (job "Altyapı hatası", bench retries).
M3. web/app.py:258-264: no Host/Origin check; approve accepts body-less POST (DNS rebinding, cross-site approval). TrustedHostMiddleware for localhost/127.0.0.1.
M4. testrun.py:95-98,121-124: a baseline with a valid but empty report is cached; no_regressions passes vacuously.

## Declined to judge (reviewer set aside)
- Windows bind mount of ./data under a non-ASCII path (fallback: drop the mount line; image holds data/).
- Meaning of `=0` and `--max-turns` inside the compiled CLI.
- JUnit report is written by the process under test: a determined coder can forge it in-process; `_TEST_AWARE` is a speed bump.
- A test that depends on the fix but proves nothing (asserts on source text) passes the gate (spec names this limit).
- Check 3 runs the same tree state as check 1 by construction.
- M3 measurement, security trial, per-repository notebook: not in these plans; data/runs does not exist.
- Solo jobs reach "Onayınızı bekliyor" without evidence (page says so).
- Disk growth; /work has no quota.
- Every commit authored as Claude with a session URL: owner's call for a public repo.
- "45 dakika" and "2,2 GB" not checkable from data.
- No automated browser tests (ruling Task 7).

## Rulings weighed
Agree: Policy on resolved path; removing revert_mismatch; SandboxError as infra fault; fault runs not counted; canonical patches; volume-nocopy; clone lock.
Wrong/incomplete: "source means not a test" (C1); Task 8 "unverified live" settings (I2); dispute isolation (I5); text-based Docker-failure test (M2).
For the owner's eye: "Geri gönder" ends the job instead of returning it; no PR (I7).
