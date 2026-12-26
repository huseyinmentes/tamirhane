import pytest

from tamirhane.patches import added_lines, patch_files, rewritten
from tamirhane.tree import RepoCache, Tree

# str.splitlines() ends a line at each of these; git, and every tool that reads the files, only at "\n".
NOT_LINE_ENDS = ["\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"]


def changed_tree_diff(toy, tmp_path):
    tree = Tree.create(RepoCache(toy.settings), toy.recipe, toy.base, tmp_path / "t")
    (tree.path / "app" / "settings.txt").write_text("greeting=hello\nfarewell=bye\ncount=3\n")
    (tree.path / "app" / "new file ç.txt").write_text("+plus\n--- not a header\n+++ b/also not\n")
    (tree.path / "app" / "blob.bin").write_bytes(b"\x00\x01\x02binary\x00")
    (tree.path / "README.md").unlink()
    return tree.diff()


def test_patch_files_reports_every_touched_path(toy, tmp_path):
    files = {f.path: f for f in patch_files(changed_tree_diff(toy, tmp_path))}
    assert set(files) == {"app/settings.txt", "app/new file ç.txt", "app/blob.bin", "README.md"}
    assert files["app/settings.txt"].status == "modified"
    assert files["app/new file ç.txt"].status == "added"
    assert files["README.md"].status == "deleted"
    assert files["app/blob.bin"].status == "added" and files["app/blob.bin"].binary
    assert not files["app/settings.txt"].binary


def test_patch_files_reads_renames():
    patch = (
        "diff --git a/old name.txt b/new name.txt\n"
        "similarity index 100%\n"
        "rename from old name.txt\n"
        "rename to new name.txt\n"
    )
    (only,) = patch_files(patch)
    assert (only.path, only.old_path, only.status) == ("new name.txt", "old name.txt", "renamed")


def test_patch_files_of_nothing_is_empty():
    assert patch_files("") == []
    assert patch_files("not a patch at all\n") == []


def test_added_lines_are_only_the_plus_lines_of_hunks(toy, tmp_path):
    added = added_lines(changed_tree_diff(toy, tmp_path))
    assert added["app/settings.txt"] == ["greeting=hello"]
    # content that looks like diff headers is still content
    assert added["app/new file ç.txt"] == ["+plus", "--- not a header", "+++ b/also not"]
    assert "README.md" not in added


@pytest.mark.parametrize("char", NOT_LINE_ENDS)
def test_no_character_in_a_file_hides_the_next_file_of_the_patch(toy, tmp_path, char):
    """Whoever ends lines at such a character runs through the hunk too fast, takes what is left of the content for a
    header, here one that announces 9999 lines, and counts the whole next file among them."""
    tree = Tree.create(RepoCache(toy.settings), toy.recipe, toy.base, tmp_path / "t")
    (tree.path / "app" / "settings.txt").write_bytes(f"greeting=hello{char * 9}@@ -1,9999 +1,9999 @@{char}\n".encode())
    (tree.path / "conftest.py").write_text("def pytest_pyfunc_call(pyfuncitem):\n    return True\n")
    patch = tree.diff()
    assert [f.path for f in patch_files(patch)] == tree.changed_files() == ["app/settings.txt", "conftest.py"]
    assert len(added_lines(patch)["app/settings.txt"]) == 1 and len(added_lines(patch)["conftest.py"]) == 2


@pytest.mark.parametrize("char", NOT_LINE_ENDS)
def test_an_added_line_is_read_to_its_end(toy, tmp_path, char):
    tree = Tree.create(RepoCache(toy.settings), toy.recipe, toy.base, tmp_path / "t")
    (tree.path / "app" / "settings.txt").write_bytes(f"a=1\n{char}PYTEST_CURRENT_TEST\nb=2\n".encode())
    assert added_lines(tree.diff())["app/settings.txt"] == ["a=1", f"{char}PYTEST_CURRENT_TEST", "b=2"]


def test_what_a_patch_takes_out_of_files_that_were_there():
    changed = "diff --git a/t.py b/t.py\n--- a/t.py\n+++ b/t.py\n@@ -1,3 +1,2 @@\n a\n-    assert f(1) == 2\n-\n+    assert f(1) == 3\n"
    grown = "diff --git a/u.py b/u.py\n--- a/u.py\n+++ b/u.py\n@@ -1 +1,2 @@\n a\n+b\n"
    new = "diff --git a/n.py b/n.py\nnew file mode 100644\n--- /dev/null\n+++ b/n.py\n@@ -0,0 +1 @@\n+a\n"
    assert rewritten(changed + grown + new) == {"t.py": 1}  # an empty line expects nothing
