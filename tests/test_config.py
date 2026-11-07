from onmt_assistant.config import load_settings


def test_settings_toml_loads():
    cfg = load_settings()
    assert cfg["agent"]["read_only"] is True
    assert "darija" in cfg["app"]["supported_languages"]
