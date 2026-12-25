from pathlib import Path

from tamirhane.config import load_settings


def test_defaults_need_no_environment():
    s = load_settings({})
    assert s.home == Path("var").resolve()
    assert s.volume is None
    assert s.docker_bin == "docker"
    assert (s.cpus, s.memory, s.pids_limit) == (2.0, "2g", 512)
    assert s.prepare_network == "bridge"
    assert s.ca_bundle is None
    assert s.proxy_env == {}
    assert s.models_file is None


def test_environment_overrides(tmp_path):
    s = load_settings(
        {
            "TAMIRHANE_HOME": str(tmp_path / "data"),
            "TAMIRHANE_VOLUME": "th_data",
            "TAMIRHANE_CPUS": "1.5",
            "TAMIRHANE_MEMORY": "1g",
            "TAMIRHANE_PIDS": "64",
            "TAMIRHANE_PREPARE_NETWORK": "host",
            "TAMIRHANE_CA_BUNDLE": "/etc/ca.crt",
            "TAMIRHANE_SANDBOX_USER": "1234:1234",
            "HTTPS_PROXY": "http://127.0.0.1:9",
            "no_proxy": "localhost",
            "TAMIRHANE_MODELS": "/etc/tamirhane/models.toml",
            "UNRELATED": "x",
        }
    )
    assert s.models_file == Path("/etc/tamirhane/models.toml")
    assert s.home == (tmp_path / "data").resolve()
    assert s.volume == "th_data"
    assert (s.cpus, s.memory, s.pids_limit) == (1.5, "1g", 64)
    assert s.prepare_network == "host"
    assert s.ca_bundle == Path("/etc/ca.crt")
    assert s.sandbox_user == "1234:1234"
    assert s.proxy_env == {"HTTPS_PROXY": "http://127.0.0.1:9", "no_proxy": "localhost"}


def test_blank_values_mean_unset():
    s = load_settings({"TAMIRHANE_VOLUME": "", "TAMIRHANE_CA_BUNDLE": " "})
    assert s.volume is None and s.ca_bundle is None


def test_sandbox_user_is_never_root():
    assert load_settings({}).sandbox_user.split(":")[0] != "0"


def test_extra_recipe_directory(tmp_path):
    assert load_settings({}).recipes_dir is None
    assert load_settings({"TAMIRHANE_RECIPES": str(tmp_path)}).recipes_dir == tmp_path


def test_names_the_page_may_be_opened_under():
    assert load_settings({}).hosts == ()
    assert load_settings({"TAMIRHANE_HOSTS": " kutu.ornek, tamirhane.ev ,"}).hosts == ("kutu.ornek", "tamirhane.ev")
