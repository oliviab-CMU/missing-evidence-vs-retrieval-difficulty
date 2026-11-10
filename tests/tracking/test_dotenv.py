import os
from pathlib import Path
from src.tracking.dotenv import load_dotenv


def test_loads_pairs_and_strips_quotes(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nKEY_A="value a"\nKEY_B=plain\n\n', encoding="utf-8")
    assert load_dotenv(str(env_file)) is True
    assert os.environ["KEY_A"] == "value a"
    assert os.environ["KEY_B"] == "plain"


def test_real_env_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("KEY_C", "from-shell")
    env_file = tmp_path / ".env"
    env_file.write_text("KEY_C=from-file\n", encoding="utf-8")
    load_dotenv(str(env_file))
    assert os.environ["KEY_C"] == "from-shell"


def test_missing_file_returns_false():
    assert load_dotenv(".env_does_not_exist") is False
