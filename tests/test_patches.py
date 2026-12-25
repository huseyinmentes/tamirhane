from tamirhane.patches import added_lines, patch_files
from tamirhane.tree import RepoCache, Tree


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
