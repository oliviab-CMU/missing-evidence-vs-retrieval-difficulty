"""Audit gates 1-4 from spec §5; judge prompts; BM25 retrievability check."""
from __future__ import annotations
import json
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

def bm25_rank(pair: Pair, top_k: int = 5) -> int:
    """0-based rank of the distractor paragraph for the question over the missing pool."""
    pool = pair.missing.paragraphs
    tokenized = [p.title.lower().split() + p.text.lower().split() for p in pool]
    bm25 = BM25Okapi(tokenized)
    scores = bm25.get_scores(pair.missing.question.lower().split())
    order = sorted(range(len(pool)), key=lambda i: -scores[i])
    return order.index(pair.missing.distractor.idx)

GATE1_SYS = ("You are auditing GATE_1: given a question and its full paragraph pool, decide "
             "whether the gold answer is derivable from the pool alone. "
             'Respond with JSON: {"derivable": bool, "answer": string|null}.')
GATE2_SYS = ("You are auditing GATE_2: given a question and a paragraph pool where one crucial "
             "paragraph was replaced, decide whether the question can still be answered from "
             'the pool alone. Respond with JSON: {"derivable": bool, "answer": string|null}.')
GATE4_SYS = ("You are auditing GATE_4: compare two paragraphs for tone, register, and length. "
             "Would the second look stylistically out of place if substituted for the first in "
             'an encyclopedic corpus? Respond with JSON: {"tone_match": bool, "reason": string}.')

def _parse(raw: str) -> dict:
    return json.loads(raw.strip())

def audit_pair(pair: Pair, judge: JudgeClient) -> list[AuditVerdict]:
    verdicts = []
    # Gate 1: available twin answerable
    raw1 = judge.complete(GATE1_SYS,
        f"Question: {pair.available.question}\nGold answer: {pair.available.answer}\n\n"
        f"Pool:\n{_pool_text(pair, 'available')}")
    v1 = _parse(raw1)
    verdicts.append(AuditVerdict(pair.pair_id, "gate1_available_answerable",
                                 v1.get("derivable") is True, raw1, json.dumps(v1)))
    # Gate 2: missing twin unanswerable
    raw2 = judge.complete(GATE2_SYS,
        f"Question: {pair.missing.question}\n\nPool:\n{_pool_text(pair, 'missing')}")
    v2 = _parse(raw2)
    verdicts.append(AuditVerdict(pair.pair_id, "gate2_missing_unanswerable",
                                 v2.get("derivable") is False, raw2, json.dumps(v2)))
    # Gate 3: distractor ranks in BM25 top-k
    rank = bm25_rank(pair, top_k=5)
    verdicts.append(AuditVerdict(pair.pair_id, "gate3_distractor_retrievable",
                                 rank < 5, "", f"bm25_rank={rank}"))
    # Gate 4: tone match
    bridge = pair.available.paragraphs[pair.missing.removed_paragraph_idx]
    raw4 = judge.complete(GATE4_SYS,
        f"Paragraph A (original):\n{bridge.title}\n{bridge.text}\n\n"
        f"Paragraph B (replacement):\n{pair.missing.distractor.title}\n{pair.missing.distractor.text}")
    v4 = _parse(raw4)
    verdicts.append(AuditVerdict(pair.pair_id, "gate4_tone_match",
                                 v4.get("tone_match") is True, raw4, json.dumps(v4)))
    return verdicts
