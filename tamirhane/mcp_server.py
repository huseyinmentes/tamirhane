"""The evidence gate as an MCP server.

Any agent that speaks MCP, whichever model drives it, can ask the gate before it
says "done". The server talks over stdin and stdout, so nothing here may print.
"""

from __future__ import annotations

import re
from importlib.metadata import version
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from tamirhane.envs import EnvError
from tamirhane.recipe import Recipe, RecipeError
from tamirhane.runtime import Runtime, build_runtime
from tamirhane.sandbox import SandboxError
from tamirhane.tree import GitError

# A commit is named by its id and nothing else: a branch name can move, and text that
# starts with a dash would be read by git as an option.
COMMIT_ID = re.compile(r"[0-9a-fA-F]{7,40}")

INSTRUCTIONS = """\
Tamirhane's evidence gate decides, by running tests and without any model, whether a bug fix is proven. \
Before you say that a bug is fixed, call gate_check with the test that reproduces the bug and with your fix, \
as two separate patches. Call list_recipes first: it names the repositories the gate knows and tells which \
paths count as tests."""

LIST_RECIPES = """\
List the repositories the gate can test. Each entry has the recipe name to pass to gate_check, the \
repository, and the path patterns that separate test files (they belong in test_patch) from source files \
(they belong in fix_patch)."""

GATE_CHECK = """\
Decide by running tests whether a bug fix is proven. Nothing is changed in any repository: the patches are \
applied to fresh copies of base_commit, and the tests run in a sandbox without network.

The checks, in order (the gate stops at the first one that fails):
- hygiene: test_patch changes only test files and fix_patch only source files.
- fails_before: the tests that test_patch adds or changes fail on the untouched code.
- passes_with_fix: with fix_patch applied they pass, in two separate runs.
- fails_when_reverted: with fix_patch taken out again they fail again.
- no_regressions: every test that passed before the fix still passes.

The answer has "verdict" ("pass" or "fail"), "repro_tests" (the tests that reproduce the bug) and "checks": \
for each check its id, a status (pass, fail, error or skipped), a short reason code and details such as the \
tests concerned and the end of the test log. A call can take several minutes."""


def _known_recipe(rt: Runtime, name: str) -> Recipe:
    """Only recipes the owner installed: a client must not make the gate run a recipe file of its own."""
    known = rt.recipe_names()
    if name not in known:
        raise ToolError(f"unknown recipe {name!r}; known recipes: {', '.join(known)}")
    return rt.recipe(name)


def build_server(rt: Runtime) -> MCPServer:
    server = MCPServer("tamirhane", instructions=INSTRUCTIONS, version=version("tamirhane"))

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
            str, Field(description="Unified diff (git diff) against base_commit that adds or changes the reproducing tests. Test files only.")
        ],
        fix_patch: Annotated[
            str, Field(description="Unified diff (git diff) against base_commit that fixes the bug. Source files only.")
        ],
    ) -> dict[str, Any]:
        chosen = _known_recipe(rt, recipe)
        if not COMMIT_ID.fullmatch(base_commit):
            raise ToolError("base_commit must be a commit id: 7 to 40 hex digits, not a branch name or another expression")
        try:
            try:
                commit = rt.cache.resolve(chosen, base_commit)
            except GitError:
                raise ToolError(f"the repository of recipe {chosen.name!r} has no commit {base_commit}") from None
            return rt.gate.evaluate(chosen, commit, test_patch, fix_patch).to_json()
        except (GitError, EnvError, SandboxError, RecipeError) as exc:
            raise ToolError(str(exc)) from exc

    return server


def serve() -> None:
    """Serve over stdin and stdout until the client closes them."""
    build_server(build_runtime()).run("stdio")
