"""Play the example of a bug report one statement at a time and say what each one did.

Runs inside the sandbox, with the repository's own Python: `python python.py example.py`. Every statement's code
(with the comments that follow it, where reports like to write what they expect) and everything it said come back
as one line of JSON.
"""

import ast
import io
import json
import sys
from types import FunctionType

MARK = "TAMIRHANE-STEP "
answers, heard = sys.stdout, io.StringIO()


def shown(text):
    """Control characters as text: an escape sequence in the answer is what the reader has to see."""
    return "".join(c if c in "\n\t" or ord(c) >= 32 and ord(c) != 127 else "\\x%02x" % ord(c) for c in text)


def say(text):
    """What the player itself has to say starts on a line of its own."""
    heard.write(("" if heard.getvalue()[-1:] in ("", "\n") else "\n") + text + "\n")


def answer(code, raised):
    print(MARK + json.dumps({"code": code.strip("\n"), "said": shown(heard.getvalue()), "raised": raised}), file=answers, flush=True)
    heard.seek(0)
    heard.truncate()


def first_line(node):
    return min([node.lineno] + [decorator.lineno for decorator in getattr(node, "decorator_list", [])])


def statements(path):
    """Every statement of the file as (its text, a function that runs it and returns the value of an expression)."""
    with open(path, encoding="utf-8") as file:
        source = file.read()
    try:
        body = ast.parse(source).body
    except SyntaxError as exc:
        say(f"SyntaxError: {exc}")
        answer(source, True)
        return
    lines, scope = source.split("\n"), {"__name__": "__main__"}
    starts = [first_line(node) for node in body] + [len(lines) + 1]
    for node, start, end in zip(body, starts, starts[1:]):
        # Compiled under the file's own name, so that a traceback can quote the example's lines. A function made of the
        # code adds no frame of ours around it.
        if isinstance(node, ast.Expr):
            code = compile(ast.Expression(node.value), path, "eval")
        else:
            code = compile(ast.Module([node], []), path, "exec")
        yield "\n".join(lines[start - 1:max(end - 1, start)]), FunctionType(code, scope)


if __name__ == "__main__":
    sys.stdout = sys.stderr = heard  # before the first import: libraries keep the stream they find
    for text, run in statements(sys.argv[1]):
        try:
            value, raised = run(), False
        except BaseException as exc:  # SystemExit too: the next statement has its own answer to give
            value, raised = None, True
            say(f"{type(exc).__name__}: {exc}")
        if value is not None:
            say(repr(value))
        answer(text, raised)
