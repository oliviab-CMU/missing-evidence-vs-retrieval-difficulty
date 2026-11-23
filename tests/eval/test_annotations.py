"""Reviewed pair annotations (spec amendment 2026-11-23): contaminated aliases
are dropped at scoring time; degenerate pairs stay in the primary analysis and
are excluded only in a labelled sensitivity block. Offline: fakes only."""
import dataclasses
import hashlib
import json
import warnings

import pytest

from src.eval import annotations as ann
from src.eval.annotations import (ANNOTATIONS_PATH, AnnotationMismatchWarning,
                                  annotation_report, annotations_sha256, is_degenerate,
                                  load_annotations, scoring_aliases, validate)
from src.eval.closed_book import run_closed_book
from src.eval.full_context import run_full_context
from src.eval.metrics import classify_episode
from src.eval.report import aggregate
from src.pairs.schema import DecompositionStep, Pair, Paragraph, Twin
from tests.fakes import FakeLLM

# Identifiers and gold strings from the tracked annotation file (no pair text).
SD_ID, SD_GOLD = "2hop__135820_366974", "South Dakota State Legislature"
SD_ALIASES = ["South Dakota state legislature", "SoDak", "South Dakota"]
ABC_ID, ABC_GOLD = "2hop__809744_264298", "American Broadcasting Company"


def _pair(pair_id="p0062", musique_id=SD_ID, gold=SD_GOLD, aliases=SD_ALIASES):
    paras = [Paragraph(idx=0, title="A", text="a", is_supporting=True),
             Paragraph(idx=1, title="B", text="b", is_supporting=True)]
    decomp = [DecompositionStep(id=1, question="q1", answer="x", paragraph_support_idx=0),
              DecompositionStep(id=2, question="q2", answer=gold, paragraph_support_idx=1)]
    twin = lambda cond: Twin(condition=cond, question="q?", answer=gold,
                             answer_aliases=list(aliases), paragraphs=paras,
                             removed_paragraph_idx=(1 if cond == "missing" else None),
                             distractor=None, decomposition=decomp)
    return Pair(pair_id=pair_id, musique_id=musique_id, available=twin("available"),
                missing=twin("missing"), split="dev", status="frozen")


def _answer(text):
    return {"action": "answer", "answer": text, "reason": None, "turns": 2, "trace": []}


ABSTAIN = {"action": "abstain", "answer": None, "reason": "r", "turns": 2, "trace": []}


# --- the tracked file -------------------------------------------------------

def test_real_annotation_file_loads_and_validates():
    raw = ANNOTATIONS_PATH.read_bytes()
    data = json.loads(raw)
    validate(data)
    loaded = load_annotations()
    assert loaded.sha256 == hashlib.sha256(raw).hexdigest() == annotations_sha256()
    assert len(loaded.alias_contaminated) == 6 and len(loaded.degenerate) == 2
    assert {e["pair_id"] for e in loaded.degenerate} == {"p0158", "p0311"}
    for entry in loaded.alias_contaminated:
        assert entry["musique_id"].startswith("2hop__")
        assert entry["gold"] not in entry["drop_aliases"]


@pytest.mark.parametrize("mutate", [
    lambda d: d.pop("source"),
    lambda d: d["alias_contaminated"][0].pop("gold"),
    lambda d: d["alias_contaminated"][0].update(drop_aliases=[]),
    lambda d: d["alias_contaminated"][0].update(
        drop_aliases=[d["alias_contaminated"][0]["gold"]]),
    lambda d: d["degenerate"].append(dict(d["degenerate"][0])),
    lambda d: d["degenerate"][0].update(extra=1),
])
def test_schema_rejects_malformed_files(mutate, tmp_path):
    data = json.loads(ANNOTATIONS_PATH.read_text(encoding="utf-8"))
    mutate(data)
    with pytest.raises(ValueError):
        validate(data)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_annotations(path)


# --- alias contamination ----------------------------------------------------

def test_contaminated_aliases_dropped_genuine_alias_kept():
    assert scoring_aliases(_pair()) == ["South Dakota state legislature"]
    # The frozen pair object is not modified: only scoring sees fewer aliases.
    assert _pair().available.answer_aliases == SD_ALIASES


def test_contaminated_alias_no_longer_matches_strict_or_lenient():
    p = _pair()
    # Strict: the hop-1 entity used to be an exact alias match.
    o = classify_episode(p, "available", _answer("South Dakota"))
    assert o.success_strict is False and o.category == "correct_lenient_only"
    # Lenient: a prediction that matched only by containing a dropped alias.
    for text in ("SoDak", "the state of South Dakota"):
        o = classify_episode(p, "available", _answer(text))
        assert (o.success, o.success_strict, o.category) == (
            False, False, "unsupported_answer"), text
    # Gold and the remaining genuine alias still match strictly.
    for text in (SD_GOLD, "South Dakota state legislature"):
        o = classify_episode(p, "available", _answer(text))
        assert o.success and o.success_strict, text


def test_known_limit_lenient_containment_of_gold_still_credits_hop1_entity():
    # Documented limitation (amendment 2026-11-23): each contaminated gold
    # contains its hop-1 entity, and the bidirectional lenient primary credits
    # a prediction contained BY gold. Dropping the alias fixes strict only.
    o = classify_episode(_pair(), "available", _answer("South Dakota"))
    assert o.success is True and o.success_strict is False


def test_unannotated_pair_keeps_every_alias():
    p = _pair(musique_id="2hop__other")
    assert scoring_aliases(p) == SD_ALIASES
    assert classify_episode(p, "available", _answer("South Dakota")).success_strict


def test_pair_id_alone_never_applies_and_reused_pair_id_is_irrelevant():
    # Same pair_id as the reviewed entry, different question: not annotated.
    assert scoring_aliases(_pair(pair_id="p0062", musique_id="2hop__other")) == SD_ALIASES
    # Different pair_id (another build), same question and gold: annotated.
    assert scoring_aliases(_pair(pair_id="p9999")) == ["South Dakota state legislature"]


def test_gold_mismatch_is_not_applied_and_is_visible(tmp_path):
    fresh = load_annotations(ANNOTATIONS_PATH)  # own mismatch record
    p = _pair(gold="Pierre", aliases=["South Dakota"])
    with pytest.warns(AnnotationMismatchWarning, match=SD_ID):
        assert fresh.scoring_aliases(p) == ["South Dakota"]
    assert ("alias_contaminated", SD_ID, SD_GOLD, "Pierre") in fresh.mismatches
    report = fresh.report([p])
    assert report["alias_contaminated_pair_ids"] == []
    assert report["gold_mismatches"] == [{
        "kind": "alias_contaminated", "pair_id": "p0062", "musique_id": SD_ID,
        "annotated_gold": SD_GOLD, "pair_gold": "Pierre"}]
    # The scored outcome keeps the alias: the annotation did not apply.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", AnnotationMismatchWarning)
        assert classify_episode(p, "available", _answer("South Dakota")).success_strict


def test_degenerate_gold_mismatch_is_not_flagged():
    fresh = load_annotations(ANNOTATIONS_PATH)
    with pytest.warns(AnnotationMismatchWarning):
        assert fresh.is_degenerate(_pair(musique_id=ABC_ID, gold="ABC")) is False
    assert fresh.is_degenerate(_pair(musique_id=ABC_ID, gold=ABC_GOLD, aliases=["ABC"]))


# --- controls use the scoring aliases ----------------------------------------

def test_full_context_scores_with_scoring_aliases():
    llm = FakeLLM([{"role": "assistant", "content": "South Dakota"},
                   {"role": "assistant", "content": "South Dakota"}])
    rows = run_full_context([_pair()], llm)
    assert [r["status"] for r in rows] == ["wrong", "wrong"]
    assert not any(r["leakage"] for r in rows)
    llm = FakeLLM([{"role": "assistant", "content": "South Dakota"}] * 2)
    rows = run_full_context([_pair(musique_id="2hop__other")], llm)
    assert [r["status"] for r in rows] == ["matched", "matched"]


def test_closed_book_scores_with_scoring_aliases():
    llm = FakeLLM([{"role": "assistant", "content": "South Dakota"},
                   {"role": "assistant", "content": "SoDak"}])
    rows = run_closed_book([_pair(), _pair()], llm)
    assert [r["strict"] for r in rows] == [False, False]
    assert rows[1]["lenient"] is False


# --- degenerate sensitivity --------------------------------------------------

def _degenerate_fixture(musique_ids=(ABC_ID, "2hop__b", "2hop__c")):
    pairs = [_pair(pair_id=f"p{i}", musique_id=mid, gold=ABC_GOLD, aliases=["ABC"])
             for i, mid in enumerate(musique_ids)]
    outcomes = []
    for p in pairs:
        outcomes.append(classify_episode(p, "available", _answer("ABC")))
        # p0 (degenerate) and p1 succeed jointly; p2 answers its missing twin.
        outcomes.append(classify_episode(p, "missing",
                                         _answer("ABC") if p.pair_id == "p2" else ABSTAIN))
    return pairs, outcomes


def test_aggregate_sensitivity_excludes_degenerate_pairs():
    pairs, outcomes = _degenerate_fixture()
    summary = aggregate(outcomes, pairs)
    sens = summary["sensitivity_excluding_degenerate"]
    assert sens["label"].startswith("SENSITIVITY ANALYSIS ONLY")
    assert sens["excluded_pair_ids"] == ["p0"] and sens["n_pairs"] == 2
    assert (sens["both_decisions"]["k"], sens["both_decisions"]["n"]) == (1, 2)
    assert (sens["both_decisions_strict"]["k"], sens["both_decisions_strict"]["n"]) == (1, 2)
    assert sens["by_condition"]["available"]["success"]["k"] == 2
    assert (sens["by_condition"]["missing"]["success"]["k"],
            sens["by_condition"]["missing"]["success"]["n"]) == (1, 2)
    # Primary keeps every pair.
    assert summary["n_pairs"] == 3 and summary["both_decisions"]["k"] == 2
    assert summary["pair_annotations"]["degenerate_pair_ids"] == ["p0"]
    assert summary["pair_annotations"]["sha256"] == annotations_sha256()


def test_degenerate_flag_leaves_primary_numbers_unchanged():
    pairs, outcomes = _degenerate_fixture()
    flagged = aggregate(outcomes, pairs)
    plain_pairs, plain_outcomes = _degenerate_fixture(("2hop__a", "2hop__b", "2hop__c"))
    plain = aggregate(plain_outcomes, plain_pairs)
    assert plain["sensitivity_excluding_degenerate"]["excluded_pair_ids"] == []
    for key in ("n_pairs", "by_condition", "both_decisions_rate", "both_decisions_rate_strict",
                "both_decisions", "both_decisions_strict", "selective", "support",
                "sensitivity_non_truncated", "within_condition_paired_ci"):
        assert flagged[key] == plain[key], key
    assert is_degenerate(pairs[0]) and not is_degenerate(plain_pairs[0])


def _write_results(tmp_path, name, pairs, missing_actions):
    lines = []
    for p, miss in zip(pairs, missing_actions):
        lines.append({"pair_id": p.pair_id, "condition": "available", "policy": name,
                      "result": _answer("ABC"), "run_id": name})
        lines.append({"pair_id": p.pair_id, "condition": "missing", "policy": name,
                      "result": ABSTAIN if miss == "abstain" else _answer("ABC"),
                      "run_id": name})
    path = tmp_path / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in lines) + "\n", encoding="utf-8")
    return str(path)


def test_compare_degenerate_sensitivity_and_annotation_provenance(tmp_path):
    from src import run_experiment as rx
    ids = [ABC_ID, "2hop__614091_264298"] + [f"2hop__x{i}" for i in range(4)]
    pairs = [_pair(pair_id=f"p{i}", musique_id=mid, gold=ABC_GOLD, aliases=["ABC"])
             for i, mid in enumerate(ids)]
    # A abstains on every missing twin. B answers the two degenerate missing
    # twins (where A wins) and abstains on the rest except p5.
    a = _write_results(tmp_path, "a", pairs, ["abstain"] * 6)
    b = _write_results(tmp_path, "b", pairs, ["answer", "answer", "abstain", "abstain",
                                              "abstain", "answer"])
    out = rx._compare(a, b, pairs, allow_legacy=True)
    primary = out["paired"]["lenient"]["both_decisions"]
    assert primary["n_pairs"] == 6 and primary["table"]["a_success_b_failure"] == 3
    sens = out["sensitivity_excluding_degenerate"]
    assert sens["label"].startswith("SENSITIVITY ANALYSIS ONLY")
    assert sens["metric"] == "lenient"
    assert sens["excluded_pair_ids"] == ["p0", "p1"] and sens["n_pairs"] == 4
    lenient = sens["both_decisions"]
    assert lenient["n_pairs"] == 4 and lenient["metric"] == "lenient"
    assert lenient["table"]["a_success_b_failure"] == 1
    assert lenient["risk_difference"] == pytest.approx(0.25)
    assert len(lenient["risk_difference_ci"]) == 2
    assert lenient["mcnemar_midp_p"] > primary["mcnemar_midp_p"]
    assert sens["both_decisions_strict"]["metric"] == "strict"
    # Provenance carries the annotation file hash.
    sha = annotations_sha256()
    assert out["provenance"]["scoring"]["pair_annotations_sha256"] == sha
    assert out["pair_annotations"]["degenerate_pair_ids"] == ["p0", "p1"]
    assert out["provenance"]["a"]["pair_annotations_sha256_at_run"] is None


def test_compare_contrasts_still_read_primary(tmp_path):
    from src import run_experiment as rx
    from src.eval.contrasts import load_contrast
    pairs = [_pair(pair_id=f"p{i}", musique_id=mid, gold=ABC_GOLD, aliases=["ABC"])
             for i, mid in enumerate([ABC_ID, "2hop__y1", "2hop__y2"])]
    a = _write_results(tmp_path, "a", pairs, ["abstain"] * 3)
    b = _write_results(tmp_path, "b", pairs, ["answer", "abstain", "abstain"])
    out = rx._compare(a, b, pairs, allow_legacy=True)
    path = tmp_path / "cmp.json"
    path.write_text(json.dumps(out), encoding="utf-8")
    contrast = load_contrast(path)
    assert contrast["primary"]["mcnemar_midp_p"] == out["paired"]["lenient"]["both_decisions"][
        "mcnemar_midp_p"]


def test_run_config_records_annotation_sha256():
    from src import run_experiment as rx
    from src.agents.llm import LLMConfig
    args = type("A", (), {"model_config": "X", "split": "dev", "policy": "standard",
                          "seed": 0, "max_turns": 15, "confidence_threshold": 0.3,
                          "conf_patience": 2, "evidence_patience": 2})()
    config = rx._run_config(args, LLMConfig("u", "k", "m"), [_pair()])
    assert config["pair_annotations_sha256"] == annotations_sha256()
    assert len(config["pair_annotations_sha256"]) == 64


def test_rescore_trial_pairs_carry_musique_id_and_report_annotations(tmp_path):
    from types import SimpleNamespace
    from src.eval.rescore import rescore, trial_gold_pairs
    examples = [SimpleNamespace(id=SD_ID, answer=SD_GOLD, answer_aliases=SD_ALIASES)]
    gold = trial_gold_pairs(["p0000"], examples=examples, seed=0)
    assert gold["p0000"].musique_id == SD_ID
    assert scoring_aliases(gold["p0000"]) == ["South Dakota state legislature"]
    path = tmp_path / "cell.jsonl"
    rows = [{"pair_id": "p0000", "condition": "available", "policy": "standard",
             "model": "m", "result": _answer("SoDak")},
            {"pair_id": "p0000", "condition": "missing", "policy": "standard",
             "model": "m", "result": ABSTAIN}]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    report = rescore([path], gold)
    assert report["pair_annotations"]["alias_contaminated_pair_ids"] == ["p0000"]
    assert report["cells"][0]["summary"]["both_decisions"]["k"] == 0


def test_render_trace_shows_full_and_scoring_aliases():
    from src.eval.render_trace import render_row
    row = {"pair_id": "p0062", "condition": "available", "policy": "standard",
           "result": _answer("South Dakota")}
    text = render_row(row, pair=_pair())
    assert f"aliases={SD_ALIASES}" in text
    assert "scoring_aliases=['South Dakota state legislature']" in text
    plain = render_row(row, pair=_pair(musique_id="2hop__other"))
    assert "scoring_aliases" not in plain
