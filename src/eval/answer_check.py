"""Answer equivalence: normalization + gold/alias matching."""
from __future__ import annotations
import re

_LEADING_PHRASE = re.compile(
    r"^(?:the\s+answer\s+is|final\s+answer|answer)\s*[:\-]\s*", re.IGNORECASE)
_LEADING_ANSWER_IS = re.compile(r"^the\s+answer\s+is\s+", re.IGNORECASE)
_QUOTES = "\"'`‘’“”"


def _strip_answer_formatting(s: str) -> str:
    """Remove common chat-answer framing ("The answer is ...", "answer:", quotes)."""
    s = s.strip()
    # Strip quotes first: '"The answer is 1960."' is framed like '"1960"'.
    s = s.strip(_QUOTES).strip()
    # `answer:` needs its colon/hyphen; "the answer is" also appears without
    # punctuation ("The answer is 1960"), so handle it separately.
    s = _LEADING_PHRASE.sub("", s)
    s = _LEADING_ANSWER_IS.sub("", s)
    s = s.strip().strip(_QUOTES).strip()
    s = s.rstrip(".").strip()
    return s


def _normalize(s: str) -> str:
    s = _strip_answer_formatting(s or "")
    s = s.lower().strip()
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    s = re.sub(r"[^\w\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def answers_match(prediction: str, gold: str, aliases: list[str]) -> bool:
    pred = _normalize(prediction or "")
    if not pred:
        return False
    return pred in {_normalize(g) for g in [gold] + list(aliases)}
