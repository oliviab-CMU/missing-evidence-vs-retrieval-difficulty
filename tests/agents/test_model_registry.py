import pytest
from src.agents.model_registry import (ModelSpec, parse_models,
                                       models_from_env, resolve,
                                       ModelRegistryError)


def test_parse_single_and_multiple():
    assert parse_models("a:p1") == [ModelSpec("a", "p1")]
    assert parse_models(" a:p1 , b:p2 ") == [ModelSpec("a", "p1"), ModelSpec("b", "p2")]


def test_parse_ignores_blank_entries():
    assert parse_models("a:p1,,b:p2,") == [ModelSpec("a", "p1"), ModelSpec("b", "p2")]


def test_parse_requires_parser_and_names_entry():
    with pytest.raises(ModelRegistryError) as e:
        parse_models("a:p1,no-parser")
    assert "no-parser" in str(e.value)


def test_models_from_env(monkeypatch):
    monkeypatch.setenv("MODAL_MODELS", "a:p1,b:p2")
    assert models_from_env("MODAL") == [ModelSpec("a", "p1"), ModelSpec("b", "p2")]


def test_resolve_by_id_rejects_unknown(monkeypatch):
    monkeypatch.setenv("MODAL_MODELS", "a:p1,b:p2")
    assert resolve("MODAL", "b").parser == "p2"
    with pytest.raises(ModelRegistryError) as e:
        resolve("MODAL", "zzz")
    assert "zzz" in str(e.value) and "a" in str(e.value)


def test_resolve_none_prefers_prefix_model_then_first(monkeypatch):
    monkeypatch.setenv("MODAL_MODELS", "a:p1,b:p2")
    assert resolve("MODAL", None).id == "a"
    monkeypatch.setenv("MODAL_MODEL", "b")
    assert resolve("MODAL", None).id == "b"


def test_resolve_without_registry_errors(monkeypatch):
    monkeypatch.delenv("MODAL_MODELS", raising=False)
    with pytest.raises(ModelRegistryError):
        resolve("MODAL", None)
