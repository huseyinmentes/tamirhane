"""The evidence gate as an MCP server.

Any agent that speaks MCP, whichever model drives it, can ask the gate before it
says "done". The server talks over stdin and stdout, so nothing here may print.
"""

from __future__ import annotations

import secrets
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from importlib.metadata import version
from typing import Annotated, Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from tamirhane.envs import EnvError
from tamirhane.example import before_and_after, told_to_a_role
from tamirhane.recipe import Recipe, RecipeError
from tamirhane.runtime import Runtime, build_runtime
from tamirhane.sandbox import SandboxError
from tamirhane.tree import COMMIT_ID, GitError, PatchError, canonical_patches

# A commit is named by its id and nothing else: a branch name can move, and text that
# starts with a dash would be read by git as an option.

# One call never holds a client longer than this unless the client asks for more: many MCP clients give a
# tool call 60 seconds, and a check runs a repository's tests several times.
DEFAULT_WAIT_S = 45
LONGEST_WAIT_S = 600
KEPT_CHECKS = 200

INSTRUCTIONS = """\
Tamirhane's evidence gate decides, by running tests and without any model, whether a bug fix is proven. \
Before you say that a bug is fixed, call gate_check with the test that reproduces the bug and with your fix, \
as two separate patches, and with the text of the bug report. Call list_recipes first: it names the repositories \
the gate knows and tells which paths count as tests. A check can take minutes: when gate_check answers with state \
"running", call gate_result with its check_id until the state is "done". The gate cannot see whether your test asks \
what the report asks: hold the answers in "report_example" against the report yourself."""

LIST_RECIPES = """\
List the repositories the gate can test. Each entry has the recipe name to pass to gate_check, the \
repository, and the path patterns that separate test files (they belong in test_patch) from source files \
(they belong in fix_patch)."""

GATE_CHECK = """\
Decide by running tests whether a bug fix is proven. Nothing is changed in any repository: the patches are \
applied to fresh copies of base_commit, and the tests run in a sandbox without network.

The gate judges what git applies, not what the text of a patch says: test_patch is applied to base_commit with \
`git apply`, fix_patch on top of it, and each is read back as git writes it before any check looks at it. \
A patch that git cannot apply is an error and gets no verdict.

The checks, in order (the gate stops at the first one that fails):
- hygiene: test_patch changes only test files and fix_patch only source files.
- fails_before: the tests that test_patch adds or changes fail on the untouched code.
- passes_with_fix: with fix_patch applied they pass, in two separate runs.
- fails_when_reverted: with fix_patch taken out again they fail again.
- no_regressions: every test that passed before the fix still passes.

The answer has "state" and "check_id". With state "done" it also has "verdict" ("pass" or "fail"), \
"repro_tests" (the tests that reproduce the bug) and "checks": for each check its id, a status (pass, fail, \
error or skipped), a short reason code and details such as the tests concerned and the end of the test log.

A verdict "pass" says that the test and the fix belong together. It does not say that the test asks what the bug \
report asks: a test written from a misread report passes with a fix that follows it. So send the report too: the \
code example in it is run without your fix and with it, and "report_example" says what each of its lines answered. \
This is no part of the verdict. Compare the answers with what the report expects before you say that the bug is fixed.

A check can take minutes, and this call waits at most wait_s seconds for it. If the verdict is not in by \
then, the answer has state "running" and no verdict: the check goes on, and gate_result with the same \
check_id brings the verdict."""

GATE_RESULT = """\
The verdict of a check that gate_check started and that was still running when gate_check answered. Waits at \
most wait_s seconds. The answer has the same form as gate_check's: state "running" (call again) or "done" with \
the verdict and the checks. A check is known only to the server that started it and only while that server runs."""

WAIT = "Longest time in seconds this call waits for the verdict. Raise it only if your client allows long tool calls."


class Checks:
    """The gate checks of this server process. One runs at a time; the others wait their turn."""

    def __init__(self):
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gate-check")
        self._lock = threading.Lock()
        self._futures: dict[str, Future] = {}

    def start(self, work: Callable[[], dict[str, Any]]) -> str:
        check_id = secrets.token_hex(6)
        with self._lock:
            finished = [known for known, future in self._futures.items() if future.done()]
            for known in finished[: max(0, len(self._futures) + 1 - KEPT_CHECKS)]:
                del self._futures[known]  # the oldest verdicts make room; a running check is never dropped
            self._futures[check_id] = self._pool.submit(work)
        return check_id

    def answer(self, check_id: str, wait_s: float) -> dict[str, Any]:
        with self._lock:
            future = self._futures.get(check_id)
        if future is None:
            raise ToolError(f"no check {check_id!r} in this server: a check is known only to the server that started it, "
                            "and only while that server runs. Start it again with gate_check.")
        try:
            report = future.result(timeout=wait_s)
        except TimeoutError:
            return {"state": "running", "check_id": check_id,
                    "next": "The check is still running. Call gate_result with this check_id for the verdict."}
        except (GitError, EnvError, SandboxError, RecipeError) as exc:
            raise ToolError(str(exc)) from exc
        return {"state": "done", "check_id": check_id, **report}


def _example_of(rt: Runtime, recipe: Recipe, commit: str, report: str, fix_patch: str) -> str:
    """What the report's own example answers without the fix and with it, or why there is nothing to say."""
    try:
        shown = before_and_after(rt, recipe, commit, report, fix_patch)
    except (GitError, SandboxError, EnvError, OSError) as exc:  # the example judges nothing, so it takes no verdict away either
        return f"The example could not be run: {exc}"
    if shown:
        return told_to_a_role(shown) or f"The example gave no answer ({shown['error']})."
    if not recipe.example_run:
        return "Nothing was run: this repository's recipe does not say how to run an example."
    none = f"Nothing was run: the report has no fenced code block marked as one of these: {', '.join(recipe.example_fences)}"
    return f"{none}, or none of them is a whole program (one with \"{recipe.example_program_has}\")." if recipe.example_program else f"{none}."


def _known_recipe(rt: Runtime, name: str) -> Recipe:
    """Only recipes the owner installed: a client must not make the gate run a recipe file of its own."""
    known = rt.recipe_names()
    if name not in known:
        raise ToolError(f"unknown recipe {name!r}; known recipes: {', '.join(known)}")
    return rt.recipe(name)


def build_server(rt: Runtime) -> MCPServer:
    server = MCPServer("tamirhane", instructions=INSTRUCTIONS, version=version("tamirhane"))
    checks = Checks()

    @server.tool(description=LIST_RECIPES)
    def list_recipes() -> dict[str, Any]:
        recipes = []
        for name in rt.recipe_names():
            try:
                recipe = rt.recipe(name)
            except RecipeError:
                continue  # one unreadable recipe file does not hide the others
            recipes.append(
                {
                    "name": recipe.name,
                    "language": recipe.language,
                    "repository": recipe.repo_url,
                    "source_paths": list(recipe.src_globs),
                    "test_paths": list(recipe.test_globs),
                }
            )
        return {"recipes": recipes}

    @server.tool(description=GATE_CHECK)
    def gate_check(
        recipe: Annotated[str, Field(description="Name of the repository's recipe, as list_recipes gives it.")],
        base_commit: Annotated[
            str, Field(description="Id (7 to 40 hex digits) of the commit both patches are made against: the code with the bug.")
        ],
        test_patch: Annotated[
            str,
            Field(description="Unified diff, as `git diff` prints it, that adds or changes the reproducing tests. "
                              "Applies to base_commit. Test files only."),
        ],
        fix_patch: Annotated[
            str,
            Field(description="Unified diff, as `git diff` prints it, that fixes the bug. Applies to base_commit with "
                              "test_patch already applied. Source files only."),
        ],
        report: Annotated[
            str, Field(description="The bug report's text, as Markdown. Optional; needed for \"report_example\" in the answer.")
        ] = "",
        wait_s: Annotated[float, Field(description=WAIT, ge=0, le=LONGEST_WAIT_S)] = DEFAULT_WAIT_S,
    ) -> dict[str, Any]:
        chosen = _known_recipe(rt, recipe)
        if not COMMIT_ID.fullmatch(base_commit):
            raise ToolError("base_commit must be a commit id: 7 to 40 hex digits, not a branch name or another expression")

        def work() -> dict[str, Any]:
            try:
                commit = rt.cache.newest(chosen, base_commit)
            except GitError:
                raise ToolError(f"the repository of recipe {chosen.name!r} has no commit {base_commit}") from None
            try:
                # Patch text from outside: the gate reads what git made of it, never the text itself.
                test, fix = canonical_patches(rt.cache, chosen, commit, rt.settings, [test_patch, fix_patch])
            except PatchError as exc:
                where = (f"test_patch to base_commit {commit[:12]}" if exc.position == 0
                         else f"fix_patch on top of test_patch (base_commit {commit[:12]})")
                raise ToolError(f"git cannot apply {where}: {exc}. Send each patch as `git diff` prints it, "
                                "with paths from the root of the repository.") from None
            judged = rt.gate.evaluate(chosen, commit, test, fix).to_json()
            return {**judged, "report_example": _example_of(rt, chosen, commit, report, fix)} if report.strip() else judged

        return checks.answer(checks.start(work), wait_s)

    @server.tool(description=GATE_RESULT)
    def gate_result(
        check_id: Annotated[str, Field(description="The check_id that gate_check answered with.")],
        wait_s: Annotated[float, Field(description=WAIT, ge=0, le=LONGEST_WAIT_S)] = DEFAULT_WAIT_S,
    ) -> dict[str, Any]:
        return checks.answer(check_id, wait_s)

    return server


def serve() -> None:
    """Serve over stdin and stdout until the client closes them."""
    build_server(build_runtime()).run("stdio")
