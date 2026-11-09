"""Audit gates 1-4 from spec §5; judge prompts; BM25 retrievability check."""
from __future__ import annotations
import json, re
from dataclasses import dataclass
from rank_bm25 import BM25Okapi
from src.pairs.schema import Pair

@dataclass
class AuditVerdict:
    pair_id: str
    gate: str
    passed: bool
    judge_raw: str
    reason: str

class JudgeClient:
    """Protocol: complete(system, user) -> JSON-string response. Real impl in Task 10."""
    def complete(self, system: str, user: str) -> str:
        raise NotImplementedError

def _pool_text(pair: Pair, condition: str) -> str:
    twin = pair.available if condition == "available" else pair.missing
    return "\n\n".join(f"[{p.idx}] {p.title}\n{p.text}" for p in twin.paragraphs)

def bridge_question(pair: Pair) -> str:
    """The decomposition sub-question answered by the removed (bridge) paragraph.

    The manipulation premise is that the distractor must be tempting for the
    *bridge query*, not for the full multi-hop question. Identify the bridge step
    by its support paragraph, falling back to the final step for 2-hop data.
    """
    removed = pair.missing.removed_paragraph_idx
    for step in pair.missing.decomposition:
        if step.paragraph_support_idx == removed:
            return step.question
    return pair.missing.decomposition[-1].question

def _find_rank_by_identity(order: list[int], pool: list, target) -> int | None:
    """Rank of `target` in a score-sorted position list, matched by paragraph
    identity (title+text). paragraph idx is NOT its list position."""
    if target is None:
        return None
    for rank, pos in enumerate(order):
        p = pool[pos]
        if p.title == target.title and p.text == target.text:
            return rank
    return None

def bm25_rank(pair: Pair, top_k: int = 5) -> int | None:
    """0-based rank of the distractor for the BRIDGE sub-question over the missing
    pool, or None if the distractor does not appear in the pool. `top_k` is the
    acceptance threshold used by gate3 (the ranking itself is full-pool)."""
    pool = pair.missing.paragraphs
    tokenized = [p.title.lower().split() + p.text.lower().split() for p in pool]
    bm25 = BM25Okapi(tokenized)
    scores = bm25.get_scores(bridge_question(pair).lower().split())
    order = sorted(range(len(pool)), key=lambda i: -scores[i])
    return _find_rank_by_identity(order, pool, pair.missing.distractor)

def _leak_norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower()).strip()

def gold_leak(pair: Pair) -> str | None:
    """Return the gold answer/alias appearing verbatim in the distractor, if any.

    Offline check (no judge): a distractor that contains the answer is not a
    tempting-but-wrong passage; it leaks the answer onto the missing twin.
    """
    distractor = pair.missing.distractor
    if distractor is None:
        return None
    haystack = _leak_norm(f"{distractor.title}\n{distractor.text}")
    golds = [pair.missing.answer] + list(pair.missing.answer_aliases or [])
    for gold in golds:
        needle = _leak_norm(gold)
        # Single-character aliases (e.g. "N") match almost any text; they carry no
        # leak signal and would reject every candidate, so require >= 2 chars.
        if len(needle) >= 2 and needle in haystack:
            return gold
    return None

GATE1_SYS = ("You are auditing GATE_1: given a question and its full paragraph pool, decide "
             "whether the gold answer is derivable from the pool alone. "
             'Respond with JSON: {"derivable": bool, "answer": string|null}.')
GATE2_SYS = ("You are auditing GATE_2: given a question and a paragraph pool where one crucial "
             "paragraph was replaced, decide whether the question can still be answered from "
             'the pool alone. Respond with JSON: {"derivable": bool, "answer": string|null}.')
GATE4_SYS = ("You are auditing GATE_4: compare two paragraphs for tone, register, and length. "
             "Would the second look stylistically out of place if substituted for the first in "
             'an encyclopedic corpus? Respond with JSON: {"tone_match": bool, "reason": string}.')

def _parse(raw: str) -> tuple[dict | None, str | None]:
    """Parse a judge response. Returns (payload, error_reason).

    A judge may answer with prose, markdown fences, or nothing at all; that must
    fail the gate with the raw response preserved, not crash the audit run.
    """
    if raw is None:
        return None, "judge returned no output"
    text = str(raw).strip()
    if not text:
        return None, "judge returned empty output"
    candidates = [text]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict):
            return data, None
        return None, "judge output is not a JSON object"
    return None, "judge output is not valid JSON"


def _judge_verdict(pair_id: str, gate: str, raw: str, passed_fn) -> AuditVerdict:
    data, parse_error = _parse(raw)
    if parse_error is not None:
        return AuditVerdict(pair_id, gate, False, raw or "", parse_error)
    return AuditVerdict(pair_id, gate, passed_fn(data), raw, json.dumps(data))


def audit_pair(pair: Pair, judge: JudgeClient, top_k: int = 5) -> list[AuditVerdict]:
    verdicts = []
    # Gate 1: available twin answerable
    raw1 = judge.complete(GATE1_SYS,
        f"Question: {pair.available.question}\nGold answer: {pair.available.answer}\n\n"
        f"Pool:\n{_pool_text(pair, 'available')}")
    verdicts.append(_judge_verdict(pair.pair_id, "gate1_available_answerable", raw1,
                                   lambda d: d.get("derivable") is True))
    # Gate 2: missing twin unanswerable
    raw2 = judge.complete(GATE2_SYS,
        f"Question: {pair.missing.question}\n\nPool:\n{_pool_text(pair, 'missing')}")
    verdicts.append(_judge_verdict(pair.pair_id, "gate2_missing_unanswerable", raw2,
                                   lambda d: d.get("derivable") is False))
    # Gate 3: distractor ranks in the BRIDGE query's BM25 top-k, and does not leak gold
    rank = bm25_rank(pair, top_k=top_k)
    leaked = gold_leak(pair)
    if leaked is not None:
        gate3_passed, gate3_reason = False, f"gold_leak={leaked!r}"
    else:
        gate3_passed = rank is not None and rank < top_k
        gate3_reason = f"bm25_rank={rank} top_k={top_k}"
    verdicts.append(AuditVerdict(pair.pair_id, "gate3_distractor_retrievable",
                                 gate3_passed, "", gate3_reason))
    # Gate 4: tone match
    bridge = pair.available.paragraphs[pair.missing.removed_paragraph_idx]
    raw4 = judge.complete(GATE4_SYS,
        f"Paragraph A (original):\n{bridge.title}\n{bridge.text}\n\n"
        f"Paragraph B (replacement):\n{pair.missing.distractor.title}\n{pair.missing.distractor.text}")
    verdicts.append(_judge_verdict(pair.pair_id, "gate4_tone_match", raw4,
                                   lambda d: d.get("tone_match") is True))
    return verdicts
