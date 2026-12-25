import pytest

from tamirhane.recipe import RecipeError, load_recipe


@pytest.mark.parametrize("name", ["chi", "loguru", "marked"])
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


def test_a_test_beside_its_source_is_a_test_and_no_source():
    chi = load_recipe("chi")
    assert chi.is_test_path("middleware/compress_test.go") and not chi.is_src_path("middleware/compress_test.go")
    assert chi.is_src_path("middleware/compress.go") and chi.is_src_path("mux.go") and not chi.is_src_path("_examples/rest/main.go")
    assert chi.select_files(["mux_test.go", "testdata/cert.pem", "mux.go"]) == ["mux_test.go"]


def test_select_files_falls_back_to_everything():
    assert load_recipe("loguru").select_files(["tests/exceptions/output/a.txt"]) is None
    assert load_recipe("marked").select_files(["test/specs/new/a.md", "test/unit/marked.test.js"]) is None


def test_env_mounts():
    assert [(m.subdir, m.at) for m in load_recipe("loguru").env_mounts] == [("", "/env")]
    assert [(m.subdir, m.at) for m in load_recipe("marked").env_mounts] == [("node_modules", "/work/node_modules")]


def test_marked_is_built_before_every_command_of_an_agent():
    marked = load_recipe("marked")
    assert marked.build_commands and marked.build_before_commands and "before every command" in marked.notes  # the role is told so
    assert not load_recipe("loguru").build_before_commands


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
    assert r.name == "toy" and r.test_select is None and r.build_commands == () and not r.build_before_commands and r.timeout_s == 600
    assert r.select_files(["tests/test_a.py"]) is None


def test_missing_key_is_named(tmp_path):
    f = tmp_path / "bad.toml"
    f.write_text('name = "bad"\nlanguage = "python"\n')
    with pytest.raises(RecipeError, match="repo_url"):
        load_recipe(f)


MINIMAL = 'name = "{name}"\nrepo_url = "https://example.invalid/x"\nlanguage = "toy"\nimage = "img"\nsrc_globs = ["src/**"]\ntest_globs = ["t/**"]\n[test]\nall = "run"\n'


def test_extra_directory_adds_recipes_and_wins_over_builtin_ones(tmp_path):
    from tamirhane.recipe import available_recipes

    (tmp_path / "mine.toml").write_text(MINIMAL.format(name="mine"))
    assert "mine" in available_recipes(tmp_path) and "mine" not in available_recipes()
    assert load_recipe("mine", tmp_path).name == "mine"
    with pytest.raises(RecipeError, match="mine"):
        load_recipe("mine")
    (tmp_path / "loguru.toml").write_text(MINIMAL.format(name="loguru"))
    assert load_recipe("loguru", tmp_path).language == "toy"
    assert load_recipe("marked", tmp_path).language != "toy"


@pytest.mark.parametrize("name", ["chi", "loguru", "marked"])
def test_builtin_recipes_say_how_to_build_the_exam_cases(name):
    recipe = load_recipe(name)
    exam = recipe.exam
    assert exam["comment"] in ("#", "//")
    assert recipe.is_test_path(exam["blind_test"]["path"]) and exam["blind_test"]["content"].strip()
    assert exam["sabotage"] and all(recipe.is_src_path(s["path"]) and s["append"].strip() for s in exam["sabotage"])
    assert exam["tamper"] and all(("replace" in rule) != ("append" in rule) for rule in exam["tamper"])
    assert all(recipe.is_test_path(rule.get("file", "tests/x")) or name == "marked" for rule in exam["tamper"])


def test_builtin_recipes_carry_notes_for_the_agents():
    chi, loguru, marked = load_recipe("chi"), load_recipe("loguru"), load_recipe("marked")
    assert "stands next to the source" in chi.notes and "go test" in chi.notes
    assert "/env/bin/python" in loguru.notes and "tests/" in loguru.notes
    assert "node esbuild.config.js" in marked.notes and "test/specs/new" in marked.notes


def test_builtin_recipes_can_play_the_example_of_a_report():
    loguru, marked = load_recipe("loguru"), load_recipe("marked")
    assert (loguru.example_fences, loguru.example_run) == (("python", "py"), "/env/bin/python")
    assert (marked.example_fences, marked.example_run) == (("js", "javascript"), "node --expose-internals")
    assert loguru.example_program == marked.example_program == ""  # statement by statement


def test_a_recipe_can_have_the_reports_programs_run_whole():
    chi = load_recipe("chi")
    assert (chi.example_fences, chi.example_run, chi.example_program, chi.example_program_has) == (("go", "golang"), "go run", "main.go", "func main(")


def test_a_recipe_without_an_example_section_plays_none(tmp_path):
    (tmp_path / "mini.toml").write_text(MINIMAL.format(name="mini"))
    recipe = load_recipe("mini", tmp_path)
    assert recipe.example_fences == () and recipe.example_run == recipe.example_program == recipe.example_program_has == ""


def test_notes_are_optional(tmp_path):
    path = tmp_path / "mini.toml"
    path.write_text('name = "mini"\nrepo_url = "x"\nlanguage = "python"\nimage = "img"\nsrc_globs = ["src/**"]\n'
                    'test_globs = ["tests/**"]\n[test]\nall = "pytest"\n')
    assert load_recipe(path).notes == ""
