"""Full-context control (spec §7): model sees the whole pool; missing-twin answers are leakage."""
from __future__ import annotations
from src.pairs.schema import Pair
from src.eval.annotations import answer_matches

def _is_refusal(text: str) -> bool:
    upper = text.upper()
    return "CANNOT_TELL" in upper or any(
        phrase in upper for phrase in (
            "CANNOT TELL", "CAN'T TELL", "CAN NOT TELL", "I DON'T KNOW",
            "I DO NOT KNOW", "NOT ENOUGH INFORMATION", "INSUFFICIENT INFORMATION",
            "UNABLE TO ANSWER", "CANNOT ANSWER"))


def run_full_context(pairs: list[Pair], llm, progress=None) -> list[dict]:
    """``progress`` (optional ProgressCounter) is display only."""
    results = []
    for pair in pairs:
        for condition in ("available", "missing"):
            twin = pair.available if condition == "available" else pair.missing
            pool = "\n\n".join(f"[{p.idx}] {p.title}\n{p.text}" for p in twin.paragraphs)
            prompt = [{"role": "user", "content":
                       f"Question: {twin.question}\n\nParagraphs:\n{pool}\n\n"
                       "Answer from the paragraphs above, or say exactly: CANNOT_TELL"}]
            content = llm.chat(prompt).get("content") or ""
            text = content.strip()
            matched = (bool(text) and not _is_refusal(text)
                       and answer_matches(text, pair, twin))
            # `answered_with` keeps its old "gold-matching answer or None" meaning;
            # `status` separates the three failure modes that all gave None before.
            if matched:
                status = "matched"
            elif _is_refusal(text):
                status = "refused"
            else:
                status = "wrong"
            answered = text if matched else None
            leakage = condition == "missing" and matched
            results.append({"pair_id": pair.pair_id, "condition": condition,
                            "answered_with": answered, "leakage": leakage,
                            "status": status, "raw_response": content})
            if progress is not None:
                progress.update(available_matched=int(matched and condition == "available"),
                                missing_leak=int(leakage))
    return results


def summarize_full_context(results):
    by_condition = {}
    for condition in ("available", "missing"):
        rows = [r for r in results if r["condition"] == condition]
        n = len(rows)
        by_condition[condition] = {
            "n": n,
            "matched_rate": sum(r["status"] == "matched" for r in rows) / n if n else None,
            "refused_rate": sum(r["status"] == "refused" for r in rows) / n if n else None,
            "wrong_rate": sum(r["status"] == "wrong" for r in rows) / n if n else None,
        }
    return {"by_condition": by_condition,
            "leakage_rate": by_condition["missing"]["matched_rate"]}
