"""Full-context control (spec §7): model sees the whole pool; missing-twin answers are leakage.

One call never aborts the control. A completion truncated twice
(`LLMTruncationError`) is status ``truncated``, which is a failure (never matched,
never leakage), per the 2026-11-18 amendment. Its partial text is kept. Any other
`LLMError` is status ``error``, an infrastructure failure. Errors are excluded
from the rates and counted in ``n_error``. The summary is ``valid`` only when
``n_error == 0``.

Scoring follows the 2026-11-22 amendment: lenient answer matching is primary
(``status``, ``answered_with``, ``leakage``, ``matched_rate``, ``leakage_rate``)
and strict is secondary (``strict_matched`` per row, plus ``strict_matched_rate``
and ``strict_leakage_rate``). Before 2026-11-24 this control scored strict only.
"""
from __future__ import annotations
from src.agents.llm import LLMError, LLMTruncationError
from src.eval.parallel import call_cost, map_in_order
from src.pairs.schema import Pair
from src.eval.annotations import answer_matches

def _is_refusal(text: str) -> bool:
    upper = text.upper()
    return "CANNOT_TELL" in upper or any(
        phrase in upper for phrase in (
            "CANNOT TELL", "CAN'T TELL", "CAN NOT TELL", "I DON'T KNOW",
            "I DO NOT KNOW", "NOT ENOUGH INFORMATION", "INSUFFICIENT INFORMATION",
            "UNABLE TO ANSWER", "CANNOT ANSWER"))


def run_full_context(pairs: list[Pair], llm, progress=None, on_row=None,
                     workers: int = 1, done_rows: list[dict] | None = None) -> list[dict]:
    """``progress`` (optional ProgressCounter) is display only. ``on_row(row)`` is
    called as each call finishes (including truncated/error rows) so callers can
    persist results incrementally. ``workers > 1`` runs calls concurrently; the
    returned rows are in input order (pair, then available/missing).

    ``done_rows`` (``--resume``) are rows already on disk: those calls are not
    re-made, ``on_row`` is not called for them, and they are returned in their
    input-order position alongside the new rows."""
    all_items = [(pair, condition) for pair in pairs
                 for condition in ("available", "missing")]
    done = {(r["pair_id"], r["condition"]): r for r in (done_rows or [])}
    items = [(p, c) for p, c in all_items if (p.pair_id, c) not in done]

    def one(item):
        pair, condition = item
        twin = pair.available if condition == "available" else pair.missing
        pool = "\n\n".join(f"[{p.idx}] {p.title}\n{p.text}" for p in twin.paragraphs)
        prompt = [{"role": "user", "content":
                   f"Question: {twin.question}\n\nParagraphs:\n{pool}\n\n"
                   "Answer from the paragraphs above, or say exactly: CANNOT_TELL"}]
        error = None
        # Per-row spend on this thread, so retries and calls that later raised
        # are included and concurrent calls do not mix (src.eval.cost sums it).
        cost_before = call_cost(llm)
        try:
            content = llm.chat(prompt).get("content") or ""
        except LLMTruncationError as exc:
            content, error = exc.partial_content or "", f"{type(exc).__name__}: {exc}"
            status = "truncated"
        except LLMError as exc:
            content, error = "", f"{type(exc).__name__}: {exc}"
            status = "error"
        text = content.strip()
        # Truncated or errored calls are never scored as a match (or leakage).
        scorable = error is None and bool(text) and not _is_refusal(text)
        matched = scorable and answer_matches(text, pair, twin, lenient=True)
        strict_matched = scorable and answer_matches(text, pair, twin)
        # `answered_with` keeps its old "gold-matching answer or None" meaning;
        # `status` separates the failure modes that all gave None before.
        if error is not None:
            pass
        elif matched:
            status = "matched"
        elif _is_refusal(text):
            status = "refused"
        else:
            status = "wrong"
        answered = text if matched else None
        leakage = condition == "missing" and matched
        strict_leakage = condition == "missing" and strict_matched
        return {"pair_id": pair.pair_id, "condition": condition,
                "answered_with": answered, "leakage": leakage,
                "strict_matched": strict_matched, "strict_leakage": strict_leakage,
                "status": status, "raw_response": content, "error": error,
                "episode_cost_usd": call_cost(llm) - cost_before}

    def finished(row):
        if on_row is not None:
            on_row(row)
        if progress is not None:
            progress.update(
                available_matched=int(row["status"] == "matched" and row["condition"] == "available"),
                missing_leak=int(row["leakage"]),
                truncated=int(row["status"] == "truncated"),
                errors=int(row["status"] == "error"))

    new = iter(map_in_order(items, one, workers=workers, on_result=finished))
    # Positional merge (input order); done rows fill their own slots.
    return [done[(p.pair_id, c)] if (p.pair_id, c) in done else next(new)
            for p, c in all_items]


def summarize_full_context(results):
    """Rates are over scored rows (errors excluded); truncated rows stay in the
    denominator as failures. ``n`` counts every row, ``n_error`` the excluded ones."""
    by_condition = {}
    n_error_total = 0
    for condition in ("available", "missing"):
        rows = [r for r in results if r["condition"] == condition]
        scored = [r for r in rows if r["status"] != "error"]
        n_error = len(rows) - len(scored)
        n_error_total += n_error
        m = len(scored)

        def rate(status):
            return sum(r["status"] == status for r in scored) / m if m else None
        by_condition[condition] = {
            "n": len(rows), "n_scored": m, "n_error": n_error,
            "matched_rate": rate("matched"), "refused_rate": rate("refused"),
            "wrong_rate": rate("wrong"), "truncated_rate": rate("truncated"),
            "strict_matched_rate": (sum(bool(r.get("strict_matched")) for r in scored) / m
                                    if m else None),
        }
    return {"by_condition": by_condition,
            "leakage_rate": by_condition["missing"]["matched_rate"],
            "strict_leakage_rate": by_condition["missing"]["strict_matched_rate"],
            "n_error": n_error_total, "valid": n_error_total == 0}
