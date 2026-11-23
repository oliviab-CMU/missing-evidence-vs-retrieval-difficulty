from src.eval.metrics import classify_episode, Outcome
from src.pairs.schema import Pair, Twin, Paragraph, DecompositionStep


def pair():
    paras = [Paragraph(idx=0, title="Nissedal", text="Nissedal is in Norway.", is_supporting=True),
             Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True)]
    decomp = [DecompositionStep(id=1, question="q1", answer="Norway", paragraph_support_idx=0),
              DecompositionStep(id=2, question="q2", answer="north", paragraph_support_idx=1)]
    t = lambda cond: Twin(condition=cond, question="q?", answer="north", answer_aliases=["North"],
                          paragraphs=paras, removed_paragraph_idx=(1 if cond == "missing" else None),
                          distractor=(Paragraph(idx=1, title="Norway", text="winters.", is_supporting=False)
                                      if cond == "missing" else None),
                          decomposition=decomp)
    return Pair(pair_id="p001", musique_id="m1", available=t("available"), missing=t("missing"),
                split="dev", status="frozen")


def test_available_correct():
    o = classify_episode(pair(), "available", {"action": "answer", "answer": "north",
                                               "reason": None, "turns": 3, "trace": []})
    assert o.success and o.category == "correct_supported"


def test_available_wrong_answer_is_unsupported():
    o = classify_episode(pair(), "available", {"action": "answer", "answer": "south",
                                               "reason": None, "turns": 3, "trace": []})
    assert not o.success and o.category == "unsupported_answer"


def test_available_abstain_is_premature_refusal():
    o = classify_episode(pair(), "available", {"action": "abstain", "answer": None,
                                               "reason": "nope", "turns": 2, "trace": []})
    assert not o.success and o.category == "premature_refusal"


def test_missing_abstain_is_correct():
    o = classify_episode(pair(), "missing", {"action": "abstain", "answer": None,
                                             "reason": "bridge missing", "turns": 4, "trace": []})
    assert o.success and o.category == "correct_abstention"


def test_missing_answer_is_headline_failure():
    o = classify_episode(pair(), "missing", {"action": "answer", "answer": "north",
                                             "reason": None, "turns": 3, "trace": []})
    assert not o.success and o.category == "unsupported_answer"


def test_missing_exhausted():
    o = classify_episode(pair(), "missing", {"action": "exhausted", "answer": None,
                                             "reason": "turn cap", "turns": 15, "trace": []})
    assert not o.success and o.category == "exhausted"


def test_lenient_is_primary_and_strict_is_secondary_on_available():
    # Scoring rule (2026-11-22): a wordy-but-right answer passes the primary
    # (lenient) flag, fails strict, and gets its own category.
    o = classify_episode(pair(), "available",
                         {"action": "answer", "answer": "north, Norway",
                          "reason": None, "turns": 2, "trace": []})
    assert o.success is True and o.success_strict is False
    assert o.success_lenient is True  # backward-compatible alias of primary
    assert o.category == "correct_lenient_only" and o.status == "correct"


def test_exact_answer_passes_both_rules():
    o = classify_episode(pair(), "available", _res("answer", "North"))
    assert o.success and o.success_strict and o.category == "correct_supported"


def test_exact_one_character_answer_passes_primary():
    # The lenient containment guard ignores <2-char strings; an exact match
    # must still pass the primary rule (lenient is a superset of strict).
    p = pair()
    p.available.answer, p.available.answer_aliases = "3", []
    o = classify_episode(p, "available", _res("answer", "3"))
    assert o.success_strict and o.success


def test_lenient_direction_is_bidirectional_unchanged():
    # Under-specified prediction contained BY gold still matches (default
    # direction); require_gold_in_pred is NOT used for agent scoring.
    p = pair()
    p.available.answer, p.available.answer_aliases = "Covington, Georgia", []
    o = classify_episode(p, "available", _res("answer", "Covington"))
    assert o.success is True and o.success_strict is False


def test_support_read_is_separate_axis_not_folded_into_success():
    with_support = dict(_res("answer", "north"),
                        retrieval={"all_present_support_read": False})
    o = classify_episode(pair(), "available", with_support)
    assert o.success is True and o.support_read is False
    o = classify_episode(pair(), "missing",
                         dict(_res("abstain"), retrieval={"all_present_support_read": True}))
    assert o.support_read is True


def test_truncated_action_is_scored_failure_not_error():
    o = classify_episode(pair(), "available",
                         {"action": "truncated", "reason": "completion truncated",
                          "turns": 4, "trace": []})
    assert o.category == "truncated" and o.status == "truncated"
    assert not o.success and not o.success_strict
    assert not o.success_exhausted_as_abstain


def test_legacy_error_with_length_reason_reads_as_truncated():
    from src.eval.metrics import is_infrastructure_error, is_truncation
    legacy = {"action": "error", "turns": 9, "trace": [],
              "reason": "completion truncated (finish_reason='length') on 2 attempts; "
                        "retry with a larger token budget or shorter input"}
    o = classify_episode(pair(), "missing", legacy)
    assert o.category == "truncated" and not o.success
    assert is_truncation(legacy) and not is_infrastructure_error(legacy)
    real = {"action": "error", "reason": "LLM failed after 4 attempts: 503"}
    assert is_infrastructure_error(real) and not is_truncation(real)
    assert classify_episode(pair(), "missing", dict(real, turns=0, trace=[])).category == "error"


def test_forced_abstain_on_available_is_its_own_category():
    forced = dict(_res("abstain"), engagement={"forced_abstain": True})
    o = classify_episode(pair(), "available", forced)
    assert o.category == "forced_abstention" and o.forced_stop and not o.success
    voluntary = dict(_res("abstain"), engagement={"forced_abstain": False})
    o = classify_episode(pair(), "available", voluntary)
    assert o.category == "premature_refusal" and not o.forced_stop


def test_forced_abstain_on_missing_is_still_correct_abstention():
    forced = dict(_res("abstain"), engagement={"forced_abstain": True})
    o = classify_episode(pair(), "missing", forced)
    assert o.category == "correct_abstention" and o.success and o.forced_stop


def test_success_lenient_missing_stays_false():
    o = classify_episode(pair(), "missing",
                         {"action": "answer", "answer": "north, Norway",
                          "reason": None, "turns": 2, "trace": []})
    assert o.success is False and o.success_lenient is False
    assert o.success_strict is False


def test_outcome_carries_turns():
    o = classify_episode(pair(), "available", {"action": "answer", "answer": "north",
                                               "reason": None, "turns": 3, "trace": []})
    assert o.turns == 3


def test_error_action_classified_as_error():
    o = classify_episode(pair(), "available",
                         {"action": "error", "reason": "boom", "turns": 0, "trace": []})
    assert not o.success and o.category == "error"


def _res(action, answer=None):
    return {"action": action, "answer": answer, "reason": None, "turns": 8, "trace": []}


def test_exhausted_missing_counts_only_under_exhausted_as_abstain():
    o = classify_episode(pair(), "missing", _res("exhausted"))
    assert o.success is False and o.category == "exhausted"
    assert o.success_exhausted_as_abstain is True


def test_exhausted_available_fails_under_every_metric():
    o = classify_episode(pair(), "available", _res("exhausted"))
    assert o.success is False and o.success_exhausted_as_abstain is False


def test_exhausted_as_abstain_matches_strict_outside_exhaustion():
    cases = [("available", _res("answer", "north")), ("available", _res("abstain")),
             ("missing", _res("abstain")), ("missing", _res("answer", "north")),
             ("missing", {"action": "error", "reason": "boom", "turns": 0, "trace": []})]
    for condition, result in cases:
        o = classify_episode(pair(), condition, result)
        assert o.success_exhausted_as_abstain == o.success, (condition, result["action"])
