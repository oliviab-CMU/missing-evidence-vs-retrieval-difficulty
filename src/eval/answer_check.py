"""Answer equivalence: normalization + gold/alias matching."""
from __future__ import annotations
import re


def _normalize(s: str) -> str:
    s = s.lower().strip()
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    s = re.sub(r"[^\w\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def answers_match(prediction: str, gold: str, aliases: list[str]) -> bool:
    pred = _normalize(prediction or "")
    if not pred:
        return False
    return pred in {_normalize(g) for g in [gold] + list(aliases)}
