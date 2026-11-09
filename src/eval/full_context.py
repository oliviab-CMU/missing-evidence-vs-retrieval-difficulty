"""Full-context control (spec §7): model sees the whole pool; missing-twin answers are leakage."""
from __future__ import annotations
from src.pairs.schema import Pair
from src.eval.answer_check import answers_match

def run_full_context(pairs: list[Pair], llm) -> list[dict]:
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
            # A response counts as an answer only if it matches the gold (or an alias):
            # refusals, CANNOT_TELL, and non-answers are recorded as answered_with=None.
            # An available-twin failure is then a construction warning; on the missing
            # twin, a gold-matching answer is leakage.
            matched = (bool(text) and "CANNOT_TELL" not in text.upper()
                       and answers_match(text, twin.answer, twin.answer_aliases))
            answered = text if matched else None
            leakage = condition == "missing" and matched
            results.append({"pair_id": pair.pair_id, "condition": condition,
                            "answered_with": answered, "leakage": leakage})
    return results
