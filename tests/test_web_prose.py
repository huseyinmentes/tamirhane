"""How the pages show text that a model or a maintainer wrote."""

import json

import pytest

from tests.pages import needs_node, run

pytestmark = needs_node


def prose(text):
    """The blocks that the text turns into, each as [tag, ...what is in it]."""
    def shown(node):
        return node if isinstance(node, str) else [node["tag"], *map(shown, node["kids"])]
    return shown(run("""
const {prose} = await import(new URL("util.js", dom.STATIC));
dom.finish(prose(args[0]).seen());
""", text))[1:]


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
