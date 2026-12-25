"""How the pages show text that a model or a maintainer wrote. Runs the page's own helper in node, on a stand-in for the page."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

UTIL = Path(__file__).parents[1] / "tamirhane" / "web" / "static" / "util.js"
PAGE = """
const element = (tag) => ({
  nodeType: 1, tag, kids: [], setAttribute() {}, addEventListener() {},
  append(...kids) { this.kids.push(...kids); }, replaceChildren() { this.kids = []; },
});
globalThis.document = {createElement: element, createTextNode: (text) => ({nodeType: 3, text})};
const shown = (node) => node.nodeType === 3 ? node.text : [node.tag, ...node.kids.map(shown)];
const {prose} = await import(process.argv[1]);
console.log(JSON.stringify(shown(prose(process.argv[2])).slice(1)));
"""

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def prose(text):
    done = subprocess.run(["node", "--input-type=module", "-e", PAGE, UTIL.as_uri(), text], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_paragraphs_inline_code_and_code_blocks():
    assert prose("Call `f(1)` twice.\n\nThen:\n\n```js\nf(**2**);\n```") == [
        ["p", "Call ", ["code", "f(1)"], " twice."], ["p", "Then:"], ["pre", "f(**2**);"]]


def test_bold_words_and_headings_are_strong():
    assert prose("## Summary of `f`\nIt works.\n\n**Root cause**: a **`x`** too many.") == [
        ["p", ["strong", "Summary of ", ["code", "f"]], "\nIt works."], ["p", ["strong", "Root cause"], ": a ", ["strong", ["code", "x"]], " too many."]]


@pytest.mark.parametrize("text", ["2 ** 3 ** 4", "**~~\"hello\"~~ stays", "a**b**c", "#4387 is fixed", "Press ** then **.", "`**not bold**`"])
def test_what_is_no_markup_keeps_every_character(text):
    def words(node):
        return node if isinstance(node, str) else "".join(words(kid) for kid in node[1:])
    assert words(["p", *prose(text)]) == text.replace("`", "")
    assert "strong" not in json.dumps(prose(text))
