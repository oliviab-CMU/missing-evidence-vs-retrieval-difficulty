"""Tests for --allow-cross-fingerprint compare mode (step 14f). $0, offline.

The gate run changes the episode code digest, so comparing it against its
logged arm must be a deliberate, acknowledged, exploratory action. Only the
code-digest key may differ; every other provenance key still must match.
"""
import json

import pytest

from src.pairs.schema import to_jsonl
from src.run_experiment import pairs_digest
from tests.test_run_experiment_tracking import _pair


def _config(**over):
    cfg = {"model": "m", "provider": "X", "split": "heldout", "temperature": 0.0,
           "max_tokens": 8192, "api_seed": None, "seed": 0, "max_turns": 15,
           "max_tool_result_chars": 8000, "pairs_sha256": "PLACEHOLDER",
           "truncation_retries": 0, "reasoning_effort": None,
           "code_sha256": "aaaa", "policy": "standard",
           "pair_annotations_sha256": "ann"}
    cfg.update(over)
    return cfg


def _fixture(tmp_path, b_code="bbbb", b_policy="standard", extra_b=None):
    """Two results files sharing every key except (optionally) code_sha256."""
    pairs = [_pair(f"p{i}") for i in range(1, 4)]
    pairs_path = tmp_path / "pairs.jsonl"
    pairs_path.write_text("\n".join(to_jsonl(p) for p in pairs) + "\n",
                          encoding="utf-8")

    def rec(pid, cond, cfg):
        return json.dumps({"pair_id": pid, "condition": cond, "policy": cfg["policy"],
                           "result": {"action": "answer", "answer": "y",
                                      "reason": None, "turns": 2, "trace": []},
                           "run_config": cfg, "model": "m", "seed": 0,
                           "run_id": "r", "episode_id": f"{pid}_{cond}",
                           "total_cost_usd": 0.0})

    digest = pairs_digest(pairs)
    a_cfg, b_cfg = _config(pairs_sha256=digest), _config(
        pairs_sha256=digest, code_sha256=b_code, policy=b_policy)
    if extra_b:
        b_cfg.update(extra_b)
    lines = lambda cfg: [rec(p.pair_id, c, cfg) for p in pairs
                         for c in ("available", "missing")]
    a_path = tmp_path / "a.jsonl"
    b_path = tmp_path / "b.jsonl"
    a_path.write_text("\n".join(lines(a_cfg)) + "\n", encoding="utf-8")
    b_path.write_text("\n".join(lines(b_cfg)) + "\n", encoding="utf-8")
    return pairs_path, a_path, b_path


def _compare(monkeypatch, tmp_path, argv):
    from src import run_experiment as rx
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    return rx.main_parsed(argv, env={"X_BASE_URL": "u", "X_API_KEY": "k",
                                     "X_MODEL": "m"})


def test_cross_fingerprint_refused_without_ack(monkeypatch, tmp_path):
    pairs_path, a_path, b_path = _fixture(tmp_path)
    with pytest.raises(SystemExit, match="--cross-fingerprint-ack"):
        _compare(monkeypatch, tmp_path,
                 ["--compare", "--compare-a", str(a_path), "--compare-b", str(b_path),
                  "--pairs", str(pairs_path), "--no-interactive", "--model-config", "X",
                  "--allow-cross-fingerprint"])


def test_ack_without_flag_refused(monkeypatch, tmp_path):
    pairs_path, a_path, b_path = _fixture(tmp_path)
    with pytest.raises(SystemExit, match="without"):
        _compare(monkeypatch, tmp_path,
                 ["--compare", "--compare-a", str(a_path), "--compare-b", str(b_path),
                  "--pairs", str(pairs_path), "--no-interactive", "--model-config", "X",
                  "--cross-fingerprint-ack"])


def test_ack_without_compare_refused(monkeypatch, tmp_path):
    with pytest.raises(SystemExit, match="requires --compare"):
        _compare(monkeypatch, tmp_path,
                 ["--no-interactive", "--model-config", "X",
                  "--cross-fingerprint-ack"])


def test_cross_fingerprint_compare_allowed_and_stamped(
        monkeypatch, tmp_path, capsys):
    pairs_path, a_path, b_path = _fixture(tmp_path, b_code="bbbb")
    rc = _compare(monkeypatch, tmp_path,
                  ["--compare", "--compare-a", str(a_path), "--compare-b", str(b_path),
                   "--pairs", str(pairs_path), "--no-interactive", "--model-config", "X",
                   "--allow-cross-fingerprint", "--cross-fingerprint-ack"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert payload["exploratory_cross_fingerprint"] is True
    assert "never hypothesis evidence" in payload["scope"]


def test_cross_fingerprint_flag_does_not_mask_other_mismatches(
        monkeypatch, tmp_path):
    # seed differs too: the flag lifts the digest check only.
    pairs_path, a_path, b_path = _fixture(tmp_path, b_code="bbbb",
                                          extra_b={"seed": 1})
    with pytest.raises(SystemExit, match="seed"):
        _compare(monkeypatch, tmp_path,
                 ["--compare", "--compare-a", str(a_path), "--compare-b", str(b_path),
                  "--pairs", str(pairs_path), "--no-interactive", "--model-config", "X",
                  "--allow-cross-fingerprint", "--cross-fingerprint-ack"])


def test_same_fingerprint_compare_without_flag_unchanged(
        monkeypatch, tmp_path, capsys):
    # Identical digests: the flag is absent and the scope says same-fingerprint.
    pairs_path, a_path, b_path = _fixture(tmp_path, b_code="aaaa")
    rc = _compare(monkeypatch, tmp_path,
                  ["--compare", "--compare-a", str(a_path), "--compare-b", str(b_path),
                   "--pairs", str(pairs_path), "--no-interactive", "--model-config", "X"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert payload["exploratory_cross_fingerprint"] is False
    assert "same-fingerprint" in payload["scope"]
