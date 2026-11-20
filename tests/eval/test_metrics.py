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


def test_success_lenient_available():
    o = classify_episode(pair(), "available",
                         {"action": "answer", "answer": "north, Norway",
                          "reason": None, "turns": 2, "trace": []})
    assert o.success is False and o.success_lenient is True


def test_success_lenient_missing_stays_false():
    o = classify_episode(pair(), "missing",
                         {"action": "answer", "answer": "north, Norway",
                          "reason": None, "turns": 2, "trace": []})
    assert o.success is False and o.success_lenient is False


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
