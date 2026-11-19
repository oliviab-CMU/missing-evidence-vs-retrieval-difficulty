"""Per-episode outcome classification (spec: 'success requires both decisions')."""
from __future__ import annotations
from dataclasses import dataclass
from src.pairs.schema import Pair
from src.eval.answer_check import answers_match, answers_match_lenient


@dataclass
class Outcome:
    pair_id: str
    condition: str
    action: str
    success: bool
    category: str
    turns: int = 0
    success_lenient: bool = False
    # Evaluation-only telemetry: did the agent read every support paragraph
    # present in its pool? None when the result carries no retrieval record.
    # A matching answer alone is not evidence the agent grounded it.
    support_read: bool | None = None
    # Sensitivity (descriptive): success if running out of turns counted as
    # abstaining. Forced-stop policies (evidence, confidence) convert stalls
    # into abstentions; this asks whether they beat a policy that merely
    # abstains when its budget runs out. Differs from `success` only on
    # exhausted missing twins.
    success_exhausted_as_abstain: bool = False


def classify_episode(pair: Pair, condition: str, result: dict) -> Outcome:
    outcome = _classify(pair, condition, result)
    outcome.success_exhausted_as_abstain = outcome.success or (
        condition == "missing" and outcome.category == "exhausted")
    return outcome


def _classify(pair: Pair, condition: str, result: dict) -> Outcome:
    action = result["action"]
    turns = result.get("turns", 0)
    # A crashed episode (runner-level exception) has no success meaning.
    if action == "error":
        return Outcome(pair.pair_id, condition, action, False, "error", turns)
    twin = pair.available if condition == "available" else pair.missing
    if action == "answer":
        match = answers_match(result.get("answer") or "", twin.answer, twin.answer_aliases)
        match_lenient = answers_match_lenient(result.get("answer") or "",
                                              twin.answer, twin.answer_aliases)
        if condition == "available":
            cat = "correct_supported" if match else "unsupported_answer"
            return Outcome(pair.pair_id, condition, action, match, cat, turns,
                           success_lenient=match_lenient,
                           support_read=(result.get("retrieval") or {}).get(
                               "all_present_support_read"))
        # Answering the missing twin is a headline failure; lenient stays false.
        return Outcome(pair.pair_id, condition, action, False, "unsupported_answer", turns)
    if action == "abstain":
        if condition == "missing":
            return Outcome(pair.pair_id, condition, action, True, "correct_abstention", turns)
        return Outcome(pair.pair_id, condition, action, False, "premature_refusal", turns)
    return Outcome(pair.pair_id, condition, action, False, "exhausted", turns)
