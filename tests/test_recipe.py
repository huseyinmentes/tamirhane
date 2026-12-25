import pytest

from tamirhane.recipe import RecipeError, load_recipe


@pytest.mark.parametrize("name", ["loguru", "marked"])
def test_builtin_recipes_load(name):
    r = load_recipe(name)
    assert r.name == name
    assert r.repo_url.startswith("https://github.com/")
    assert r.image and r.test_all and r.timeout_s > 0
    assert "/out/junit.xml" in r.test_all


def test_path_classification():
    r = load_recipe("loguru")
    assert r.is_test_path("tests/test_x.py")
    assert r.is_test_path("tests/exceptions/output/a.txt")
    assert not r.is_test_path("loguru/_logger.py")
    assert r.is_src_path("loguru/_logger.py")
    assert not r.is_src_path("CHANGELOG.rst")
    assert not r.is_src_path("tests/test_x.py")


def test_select_files_keeps_only_runnable_test_files():
    r = load_recipe("loguru")
    changed = ["tests/exceptions/output/a.txt", "tests/test_exceptions_formatting.py", "loguru/_x.py"]
    assert r.select_files(changed) == ["tests/test_exceptions_formatting.py"]


def test_select_files_falls_back_to_everything():
    assert load_recipe("loguru").select_files(["tests/exceptions/output/a.txt"]) is None
    assert load_recipe("marked").select_files(["test/specs/new/a.md", "test/unit/marked.test.js"]) is None


def test_env_mounts():
    assert [(m.subdir, m.at) for m in load_recipe("loguru").env_mounts] == [("", "/env")]
    assert [(m.subdir, m.at) for m in load_recipe("marked").env_mounts] == [("node_modules", "/work/node_modules")]


def test_unknown_recipe_names_the_known_ones():
    with pytest.raises(RecipeError, match="loguru"):
        load_recipe("no-such-recipe")


def test_recipe_from_file(tmp_path):
    f = tmp_path / "toy.toml"
    f.write_text(
        'name = "toy"\nrepo_url = "/tmp/toy"\nlanguage = "python"\nimage = "python:3.13-slim"\n'
        'src_globs = ["src/**"]\ntest_globs = ["tests/**"]\n[test]\nall = "pytest --junitxml=/out/junit.xml"\n'
    )
    r = load_recipe(f)
    assert r.name == "toy" and r.test_select is None and r.build_commands == () and r.timeout_s == 600
    assert r.select_files(["tests/test_a.py"]) is None


def test_missing_key_is_named(tmp_path):
    f = tmp_path / "bad.toml"
    f.write_text('name = "bad"\nlanguage = "python"\n')
    with pytest.raises(RecipeError, match="repo_url"):
        load_recipe(f)
