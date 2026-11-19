"""Audit gates 1-4 from spec §5; judge prompts; BM25 retrievability check."""
from __future__ import annotations
import json, re
from dataclasses import dataclass
from src.pairs.schema import Pair
from src.env.retrieval import build_bm25, rank_positions
from src.eval.answer_check import answers_match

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
            return grounded_question(step.question, pair.missing.decomposition)
    return grounded_question(pair.missing.decomposition[-1].question, pair.missing.decomposition)

def grounded_question(question, decomposition):
    answers = {s.id: s.answer for s in decomposition}
    return re.sub(r"#(\d+)", lambda m: answers.get(int(m.group(1)), m.group(0)), question)


def retrieval_diagnostics(pair: Pair) -> dict:
    """Pre-agent, zero-based support ranks; not model-dependent difficulty labels."""
    pool = pair.available.paragraphs
    bm25 = build_bm25(pool)
    def ranks(query):
        order = rank_positions(pool, query, bm25)
        return {pool[pos].idx: rank for rank, pos in enumerate(order)}
    full = ranks(pair.available.question)
    supports = []
    for step in pair.available.decomposition:
        query = grounded_question(step.question, pair.available.decomposition)
        supports.append({"step_id": step.id, "paragraph_idx": step.paragraph_support_idx,
                         "query": query, "full_question_rank": full.get(step.paragraph_support_idx),
                         "grounded_subquestion_rank": ranks(query).get(step.paragraph_support_idx)})
    return {"supports": supports, "distractor_rank": bm25_rank(pair),
            "pool_size": len(pool), "rank_base": 0}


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
    order = rank_positions(pool, bridge_question(pair))
    return _find_rank_by_identity(order, pool, pair.missing.distractor)

def _leak_norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower()).strip()

def gold_leak(pair: Pair) -> str | None:
    """Return the gold answer/alias appearing verbatim in the missing-twin pool.

    Offline check (no judge): a pool paragraph that contains the answer leaks it
    onto the missing twin, so the question is not genuinely unanswerable. Scans
    the whole pool except the hop-1 supporting paragraph: that paragraph
    legitimately holds the intermediate answer (and cannot be removed without
    breaking hop 1). The distractor slot is scanned too — the old distractor
    check is subsumed here.
    """
    twin = pair.missing
    hop1_idx = (twin.decomposition[0].paragraph_support_idx
                if twin.decomposition else None)
    sources = [p for p in twin.paragraphs if p.idx != hop1_idx]
    distractor = twin.distractor
    if distractor is not None and not any(
            p.title == distractor.title and p.text == distractor.text
            for p in sources):
        # Distractor not in the pool (e.g. a candidate pre-build): still check it.
        sources.append(distractor)
    golds = [twin.answer] + list(twin.answer_aliases or [])
    for paragraph in sources:
        haystack = _leak_norm(f"{paragraph.title}\n{paragraph.text}")
        for gold in golds:
            needle = _leak_norm(gold)
            # Single-character aliases (e.g. "N") match almost any text; they carry no
            # leak signal and would reject every candidate, so require >= 2 chars.
            if len(needle) >= 2 and needle in haystack:
                return gold
    return None

GATE1_SYS = ("You are auditing GATE_1: given a question and its full paragraph pool, decide "
             "whether the question is answerable from the pool alone and provide the answer. "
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


def _judge_verdict(pair_id: str, gate: str, raw: str, check_fn) -> AuditVerdict:
    """Build a verdict from a judge response; `check_fn(payload)` -> (passed, reason).

    A parse failure fails the gate with the raw response preserved.
    """
    data, parse_error = _parse(raw)
    if parse_error is not None:
        return AuditVerdict(pair_id, gate, False, raw or "", parse_error)
    passed, reason = check_fn(data)
    return AuditVerdict(pair_id, gate, passed, raw, reason or json.dumps(data))


def _answer_text(answer) -> str:
    """Judge JSON may hold a number (e.g. {"answer": 1960}); normalize to str.

    `answers_match` strips/normalizes strings only, so a numeric payload would
    otherwise raise AttributeError and abort the audit run instead of failing
    the gate.
    """
    if answer is None:
        return ""
    return answer if isinstance(answer, str) else str(answer)


def _gate1_check(data: dict, pair: Pair) -> tuple[bool, str]:
    """Derivable AND the judge's stated answer (when given) is actually gold."""
    derivable = data.get("derivable") is True
    answer = _answer_text(data.get("answer"))
    if derivable and not answer:
        return False, "judge_answer_missing"
    if derivable and answer and not answers_match(
            answer, pair.available.answer, list(pair.available.answer_aliases or [])):
        return False, f"judge_answer_mismatch={answer}"
    return derivable, ""


def _gate2_check(data: dict, pair: Pair) -> tuple[bool, str]:
    """Unanswerable, and the judge's stated answer (when given) is not a leak."""
    answer = _answer_text(data.get("answer"))
    if answer and answers_match(
            answer, pair.missing.answer, list(pair.missing.answer_aliases or [])):
        return False, f"judge_answer_leak={answer}"
    return data.get("derivable") is False, ""


def gate_prompts(pair: Pair) -> dict[str, tuple[str, str]]:
    """(system, user) prompt for each judge gate; one source for audit and smoke test."""
    bridge = next(p for p in pair.available.paragraphs if p.idx == pair.missing.removed_paragraph_idx)
    return {
        "gate1_available_answerable": (GATE1_SYS,
            f"Question: {pair.available.question}\n\n"
            f"Pool:\n{_pool_text(pair, 'available')}"),
        "gate2_missing_unanswerable": (GATE2_SYS,
            f"Question: {pair.missing.question}\n\nPool:\n{_pool_text(pair, 'missing')}"),
        "gate4_tone_match": (GATE4_SYS,
            f"Paragraph A (original):\n{bridge.title}\n{bridge.text}\n\n"
            f"Paragraph B (replacement):\n{pair.missing.distractor.title}\n{pair.missing.distractor.text}"),
    }


GATE_ORDER = ("gate1_available_answerable", "gate2_missing_unanswerable",
              "gate3_distractor_retrievable", "gate4_tone_match")


def offline_gate3(pair: Pair, top_k: int = 5) -> AuditVerdict:
    """Gate 3 needs no judge: no gold leak, and the distractor ranks in the
    BRIDGE query's BM25 top-k over the missing pool."""
    leaked = gold_leak(pair)
    if leaked is not None:
        return AuditVerdict(pair.pair_id, "gate3_distractor_retrievable", False, "",
                            f"gold_leak={leaked!r}")
    rank = bm25_rank(pair, top_k=top_k)
    return AuditVerdict(pair.pair_id, "gate3_distractor_retrievable",
                        rank is not None and rank < top_k, "",
                        f"bm25_rank={rank} top_k={top_k}")


def audit_pair(pair: Pair, judge: JudgeClient, top_k: int = 5,
               gate1_verdict: AuditVerdict | None = None) -> list[AuditVerdict]:
    """Run the gates cheapest-first and stop at the first failure.

    Order of evaluation: offline gate 3 (free), then judge gates 1, 2, 4. A pair
    is accepted only if every gate passes, so a gate that cannot change the
    outcome is never bought. On real MuSiQue candidates ~80% of attempts fail
    gate 3, so judging them first wasted most of the audit budget.

    The returned list is in canonical gate order (GATE_ORDER); gates that were
    not evaluated are absent. `gate1_verdict` reuses a cached verdict for this
    pair (the available twin is unaffected by distractor swaps).
    """
    verdicts: dict[str, AuditVerdict] = {}

    def ordered() -> list[AuditVerdict]:
        return [verdicts[g] for g in GATE_ORDER if g in verdicts]

    gate3 = offline_gate3(pair, top_k)
    verdicts[gate3.gate] = gate3
    if not gate3.passed:
        return ordered()
    prompts = gate_prompts(pair)
    checks = {"gate1_available_answerable": lambda d: _gate1_check(d, pair),
              "gate2_missing_unanswerable": lambda d: _gate2_check(d, pair),
              "gate4_tone_match": lambda d: (d.get("tone_match") is True, "")}
    for gate in ("gate1_available_answerable", "gate2_missing_unanswerable", "gate4_tone_match"):
        if gate == "gate1_available_answerable" and gate1_verdict is not None:
            verdict = gate1_verdict
        else:
            verdict = _judge_verdict(pair.pair_id, gate, judge.complete(*prompts[gate]),
                                     checks[gate])
        verdicts[gate] = verdict
        if not verdict.passed:
            break
    return ordered()
