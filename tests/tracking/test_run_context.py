import json
import pytest
from src.tracking.run_context import (sanitize_model, variant_tags,
                                      build_run_context, write_meta,
                                      confirm_untracked, UntrackedRunError)

def test_sanitize_model():
    assert sanitize_model("Qwen3.5-9B") == "qwen3-5-9b"
    assert sanitize_model("DeepSeek V4.1 Flash") == "deepseek-v4-1-flash"
    assert sanitize_model("gpt-oss-20b--") == "gpt-oss-20b"

def test_variant_tags_sorted_and_abbreviated():
    tags = variant_tags({"seed": 42, "evidence_patience": 5,
                         "confidence_threshold": 0.5},
                        {"seed": 0, "evidence_patience": 2,
                         "confidence_threshold": 0.3})
    assert tags == ["evpatience5", "seed42", "thresh0.5"]

def test_variant_tags_empty_when_defaults():
    assert variant_tags({"seed": 0}, {"seed": 0}) == []

def test_variant_tags_abbreviate_harness_stopping_args():
    tags = variant_tags(
        {"confidence_threshold": 0.5, "evidence_patience": 3,
         "conf_patience": 3},
        {"confidence_threshold": 0.3, "evidence_patience": 2,
         "conf_patience": 2})
    assert tags == ["confpat3", "evpatience3", "thresh0.5"]

def test_sampling_variant_tags():
    defaults = {"temperature": 0.0, "max_tokens": 1024, "api_seed": None}
    tags = variant_tags({"temperature": 0.7, "max_tokens": 2048,
                         "api_seed": 42}, defaults)
    assert "temp0.7" in tags and "maxtok2048" in tags and "apiseed42" in tags

def test_sampling_defaults_produce_no_tags():
    defaults = {"temperature": 0.0, "max_tokens": 1024, "api_seed": None}
    assert variant_tags({"temperature": 0.0, "max_tokens": 1024,
                         "api_seed": None}, defaults) == []

def test_build_context_names(monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    monkeypatch.setenv("WANDB_ENTITY", "my-team")
    ctx = build_run_context(
        model="Qwen3.5-9B", provider="SAIL", policy="evidence", split="dev",
        seed=42, params={"evidence_patience": 2},
        defaults={"evidence_patience": 2, "max_turns": 15},
        timestamp="20261109-153012", run_root=str(tmp_path))
    assert ctx.project == "my-team/qwen3-5-9b"
    assert ctx.run_id.startswith("evidence_dev_qwen3-5-9b_20261109-153012_")
    assert ctx.run_name == "evidence_dev_20261109-153012"  # no non-default params
    assert ctx.artifact_stem == "evidence_dev_qwen3-5-9b"
    assert ctx.wandb_available is True
    assert ctx.config["model"] == "Qwen3.5-9B"
    assert ctx.config["provider"] == "SAIL"
    assert "git_commit" in ctx.config

def test_build_context_name_with_variant_tags(monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    ctx = build_run_context(
        model="m", provider="SAIL", policy="evidence", split="dev",
        seed=42, params={"seed": 42, "confidence_threshold": 0.5},
        defaults={"seed": 0, "confidence_threshold": 0.3},
        timestamp="20261109-153012", run_root=str(tmp_path))
    assert ctx.run_id.startswith("evidence_dev_m_seed42_thresh0.5_20261109-153012_")
    assert ctx.artifact_stem == "evidence_dev_m_seed42_thresh0.5"
    assert ctx.run_name == "evidence_dev_seed42_thresh0.5_20261109-153012"

def test_build_context_name_with_patience_variant_tags(monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    ctx = build_run_context(
        model="m", provider="SAIL", policy="evidence", split="dev", seed=0,
        params={"seed": 0, "confidence_threshold": 0.5,
                "evidence_patience": 3, "conf_patience": 3},
        defaults={"seed": 0, "confidence_threshold": 0.3,
                  "evidence_patience": 2, "conf_patience": 2},
        timestamp="20261109-153012", run_root=str(tmp_path))
    assert ctx.run_name == (
        "evidence_dev_confpat3_evpatience3_thresh0.5_20261109-153012")

def test_confirm_untracked_short_circuit_and_noninteractive(monkeypatch):
    def _boom(_prompt=""):
        raise AssertionError("must not prompt when ALLOW_UNTRACKED=1")

    monkeypatch.setattr("builtins.input", _boom)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    assert confirm_untracked(interactive=True) is True

    monkeypatch.delenv("ALLOW_UNTRACKED", raising=False)
    assert confirm_untracked(interactive=False) is False

def test_guard_noninteractive_refuses(monkeypatch, tmp_path):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.delenv("ALLOW_UNTRACKED", raising=False)
    with pytest.raises(UntrackedRunError, match="allow-untracked"):
        build_run_context(model="m", provider="SAIL", policy="evidence",
                           split="dev", seed=0, params={}, defaults={},
                           timestamp="t", run_root=str(tmp_path),
                           interactive=False)

def test_guard_disabled_mode_counts_as_absent(monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.setenv("WANDB_MODE", "disabled")
    monkeypatch.delenv("ALLOW_UNTRACKED", raising=False)
    with pytest.raises(UntrackedRunError):
        build_run_context(model="m", provider="SAIL", policy="evidence",
                          split="dev", seed=0, params={}, defaults={},
                          timestamp="t", run_root=str(tmp_path),
                          interactive=False)

def test_guard_allow_untracked_env(monkeypatch, tmp_path):
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    ctx = build_run_context(model="m", provider="SAIL", policy="evidence",
                            split="dev", seed=0, params={}, defaults={},
                            timestamp="t", run_root=str(tmp_path),
                            interactive=False)
    assert ctx.wandb_available is False

def test_write_meta_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    monkeypatch.setenv("WANDB_ENTITY", "my-team")
    ctx = build_run_context(model="m", provider="SAIL", policy="evidence",
                            split="dev", seed=0, params={}, defaults={},
                            timestamp="t", run_root=str(tmp_path))
    path = write_meta(ctx)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["model"] == "m"
    assert path.parent.name == ctx.run_id


def test_artifact_stem_disambiguates_model_and_seed(monkeypatch, tmp_path):
    # Two runs differing only in model or seed must not share a results path;
    # each run gets a distinct meta directory even in the same second.
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    common = dict(provider="SAIL", policy="evidence", split="dev",
                  timestamp="20261109-153012", run_root=str(tmp_path))
    defaults = {"seed": 0}
    a = build_run_context(model="Qwen3.5-9B", seed=0, params={}, defaults=defaults,
                          **common)
    b = build_run_context(model="Llama-3.1-8B", seed=0, params={},
                          defaults=defaults, **common)
    c = build_run_context(model="Qwen3.5-9B", seed=42, params={"seed": 42},
                          defaults=defaults, **common)
    assert len({a.artifact_stem, b.artifact_stem, c.artifact_stem}) == 3
    assert "seed42" in c.artifact_stem
    paths = {write_meta(ctx) for ctx in (a, b, c)}
    assert len(paths) == 3 and all(p.exists() for p in paths)


def test_same_second_same_config_gets_a_fresh_meta_dir(monkeypatch, tmp_path):
    # run_id is second-resolution; a second launch in the same second must not
    # overwrite the first run's metadata.
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_MODE", raising=False)
    kw = dict(model="m", provider="SAIL", policy="evidence", split="dev",
              seed=0, params={}, defaults={}, timestamp="t",
              run_root=str(tmp_path))
    first = write_meta(build_run_context(**kw))
    second = write_meta(build_run_context(**kw))
    assert first != second
    assert first.exists() and second.exists()


def test_identical_configuration_launches_have_distinct_run_ids(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLOW_UNTRACKED", "1")
    kwargs = dict(model="m", provider="X", policy="standard", split="dev", seed=0,
                  params={}, defaults={}, timestamp="same", run_root=str(tmp_path), interactive=False)
    a, b = build_run_context(**kwargs), build_run_context(**kwargs)
    assert a.run_id != b.run_id
    assert a.artifact_stem == b.artifact_stem


def test_code_digest_tracks_episode_code_only(tmp_path):
    from src.tracking.run_context import EPISODE_CODE, code_digest
    for rel in EPISODE_CODE:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n")
    before = code_digest(tmp_path)
    (tmp_path / "README.md").write_text("docs change")
    assert code_digest(tmp_path) == before
    (tmp_path / "src/agents/prompts.py").write_text("x = 2\n")
    assert code_digest(tmp_path) != before
