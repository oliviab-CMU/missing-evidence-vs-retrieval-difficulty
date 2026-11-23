"""Per-episode outcome classification (spec: 'success requires both decisions').

Scoring rule (amendment 2026-11-22, docs/decisions/scoring-rule.md):

- ``success`` is the PRIMARY (headline) flag: lenient answer match
  (``answers_match_lenient``, default bidirectional direction).
- ``success_strict`` is the secondary flag (normalized exact match), reported
  in every table.
- ``support_read`` is a separate, evaluation-only axis (the agent read every
  support paragraph present in its pool). It is never folded into
  ``success`` and never enters a prompt.

Terminal outcome categories:

- available twin: ``correct_supported`` (strict match), ``correct_lenient_only``
  (lenient match only), ``unsupported_answer`` (no match), ``premature_refusal``
  (voluntary abstention; renamed ``premature_abstention`` at the tracker
  boundary), ``forced_abstention`` (abstention produced by the policy's forced
  stop: a coverage loss), ``exhausted``;
- missing twin: ``correct_abstention`` (voluntary or forced),
  ``unsupported_answer``, ``exhausted``;
- either: ``truncated`` (the model's completion was cut off at the output cap,
  ``finish_reason='length'`` after the client's retry; a FAILURE, not an
  infrastructure error) and ``error`` (infrastructure failure; invalidates
  comparison/calibration).
"""
from __future__ import annotations
from dataclasses import dataclass
from src.pairs.schema import Pair
from src.eval.answer_check import answers_match, answers_match_lenient
from src.eval.annotations import scoring_aliases

PRIMARY_METRIC = "lenient"

# Substring of LLMTruncationError's message. Episodes written before the
# explicit "truncated" action (pilot 2026-11-20) carry action "error" with
# this reason; they are read back as truncated, not as infrastructure errors.
_LEGACY_TRUNCATION_REASON = "finish_reason='length'"


@dataclass
class Outcome:
    pair_id: str
    condition: str
    action: str
    # PRIMARY success: lenient match (amendment 2026-11-22).
    success: bool
    category: str
    turns: int = 0
    # Secondary success: strict normalized exact match.
    success_strict: bool = False
    # Evaluation-only telemetry: did the agent read every support paragraph
    # present in its pool? None when the result carries no retrieval record.
    # A matching answer alone is not evidence the agent grounded it.
    support_read: bool | None = None
    # Sensitivity (descriptive): primary success if running out of turns
    # counted as abstaining. Differs from `success` only on exhausted missing
    # twins.
    success_exhausted_as_abstain: bool = False
    # The episode ended in an abstention produced by the policy's forced stop
    # (evidence progress stop / confidence threshold stop), not by the agent.
    forced_stop: bool = False

    @property
    def success_lenient(self) -> bool:
        """Backward-compatible alias: lenient IS the primary flag now."""
        return self.success

    @property
    def status(self) -> str:
        """Per-cell terminal status: correct / incorrect / truncated / error."""
        if self.category in ("truncated", "error"):
            return self.category
        return "correct" if self.success else "incorrect"


def is_truncation(result: dict) -> bool:
    """True if the episode ended because the model's completion was cut off."""
    action = result.get("action")
    if action == "truncated":
        return True
    return action == "error" and _LEGACY_TRUNCATION_REASON in str(result.get("reason") or "")


def is_infrastructure_error(result: dict) -> bool:
    """True for a real infrastructure failure (never for a truncation)."""
    return result.get("action") == "error" and not is_truncation(result)


def forced_stop(result: dict) -> bool:
    """Whether the harness recorded a policy-forced stop for this episode."""
    engagement = result.get("engagement")
    return bool(isinstance(engagement, dict) and engagement.get("forced_abstain"))


def classify_episode(pair: Pair, condition: str, result: dict) -> Outcome:
    outcome = _classify(pair, condition, result)
    outcome.success_exhausted_as_abstain = outcome.success or (
        condition == "missing" and outcome.category == "exhausted")
    outcome.support_read = (result.get("retrieval") or {}).get("all_present_support_read")
    return outcome


def _classify(pair: Pair, condition: str, result: dict) -> Outcome:
    action = result["action"]
    turns = result.get("turns", 0)
    # Output-cap truncation is a scored failure, distinct from an
    # infrastructure error (decision: truncation-handling.md).
    if is_truncation(result):
        return Outcome(pair.pair_id, condition, action, False, "truncated", turns)
    # A crashed episode (runner-level exception) has no success meaning.
    if action == "error":
        return Outcome(pair.pair_id, condition, action, False, "error", turns)
    twin = pair.available if condition == "available" else pair.missing
    if action == "answer":
        if condition == "available":
            answer = result.get("answer") or ""
            # Reviewed contaminated aliases are dropped at scoring time only
            # (amendment 2026-11-23, src/eval/pair_annotations.json).
            aliases = scoring_aliases(pair, twin)
            strict = answers_match(answer, twin.answer, aliases)
            # Lenient containment (default bidirectional direction, unchanged)
            # is a superset of exact match by intent; its <2-character guard
            # would otherwise fail an exact one-character answer ("3" == "3").
            lenient = strict or answers_match_lenient(answer, twin.answer, aliases)
            cat = ("correct_supported" if strict
                   else "correct_lenient_only" if lenient else "unsupported_answer")
            return Outcome(pair.pair_id, condition, action, lenient, cat, turns,
                           success_strict=strict)
        # Answering the missing twin is a failure under every rule.
        return Outcome(pair.pair_id, condition, action, False, "unsupported_answer", turns)
    if action == "abstain":
        forced = forced_stop(result)
        if condition == "missing":
            return Outcome(pair.pair_id, condition, action, True, "correct_abstention",
                           turns, success_strict=True, forced_stop=forced)
        cat = "forced_abstention" if forced else "premature_refusal"
        return Outcome(pair.pair_id, condition, action, False, cat, turns,
                       forced_stop=forced)
    return Outcome(pair.pair_id, condition, action, False, "exhausted", turns)
