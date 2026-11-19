"""Audit gates 1-4 from spec §5; judge prompts; BM25 retrievability check."""
from __future__ import annotations
import json, re
from dataclasses import dataclass
from src.pairs.schema import Pair
from src.env.retrieval import build_bm25
from src.eval.answer_check import answers_match_lenient, _normalize

@dataclass
class AuditVerdict:
    pair_id: str
    gate: str
    passed: bool
    judge_raw: str
    reason: str
    # Token usage of the judge call that produced this verdict, or None for
    # offline gates (gate 3 is BM25-only) and judges that do not track usage.
    # Defaulted so verdicts serialized before this field existed still load.
    judge_usage: dict | None = None

class JudgeClient:
    """Protocol: complete(system, user) -> JSON-string response. Real impl in Task 10."""
    def complete(self, system: str, user: str) -> str:
        raise NotImplementedError

def _norm_ws(s: str) -> str:
    """Lowercase + collapse whitespace for quote/pool comparison."""
    return re.sub(r"\s+", " ", (s or "").lower()).strip()

def validate_evidence_quote(quote: str | None, pool_text: str) -> bool:
    """Anti-parametric backstop: a claimed evidence quote must be a real span
    of the pool (whitespace/case-insensitive), not a fabricated citation.

    Catches judges that answer from world knowledge: a verdict whose "quote"
    appears nowhere in the pool is fabricated support, whatever the answer
    string says. Relation-level sufficiency remains the judge's job.
    """
    if not quote or not quote.strip():
        return False
    return _norm_ws(quote) in _norm_ws(pool_text)

def _quote_supported_answer(quote: str, answer: str) -> bool:
    """The quote must actually contain the stated answer.

    Uses the answer matcher's normalizer (punctuation/article/case folding) so
    a judge answer that gold matching accepts — "About 30,000 troops" — is not
    then rejected because it is not a literal whitespace/case substring of the
    quote ("... 30,000 troops ..."). Pool-span validation itself stays strict
    (see `validate_evidence_quote`).
    """
    norm_answer = _normalize(answer)
    if not norm_answer:
        return False
    return norm_answer in _normalize(quote)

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
    """Substitute #N placeholders with the answer of the N-th step.

    In MuSiQue, #N refers to the step at 1-BASED POSITION N in the
    decomposition, NOT to a step's `id` field — those are global question-bank
    ids (e.g. 102775) and never match, which left literal "#1" in bridge
    queries and sank nearly every gate-3 BM25 rank (2026-11-17 trial audit).
    """
    answers = {i + 1: s.answer for i, s in enumerate(decomposition)}
    return re.sub(r"#(\d+)", lambda m: answers.get(int(m.group(1)), m.group(0)), question)


def retrieval_diagnostics(pair: Pair) -> dict:
    """Pre-agent, zero-based support ranks; not model-dependent difficulty labels."""
    pool = pair.available.paragraphs
    bm25 = build_bm25(pool)
    def ranks(query):
        scores = bm25.get_scores(query.lower().split())
        order = sorted(range(len(pool)), key=lambda i: -scores[i])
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
    bm25 = build_bm25(pool)
    scores = bm25.get_scores(bridge_question(pair).lower().split())
    order = sorted(range(len(pool)), key=lambda i: -scores[i])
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
             "Judge ONLY from the pool — never from your own knowledge; if the pool does "
             "not support an answer, the question is not derivable. When (and only when) "
             "derivable is true, evidence_quote must be a VERBATIM span copied from the pool "
             "that contains the answer, and answer must be the shortest span (a name, number, "
             "or date) copied verbatim from evidence_quote — not a sentence or description. "
             "Respond with JSON: "
             '{"derivable": bool, "answer": string|null, "evidence_quote": string|null}.')
GATE2_SYS = ("You are auditing GATE_2: given a question and a paragraph pool where one crucial "
             "paragraph was replaced, decide whether the question can still be answered from "
             "the pool alone. Judge ONLY from the pool — never from your own knowledge; if "
             "the pool does not support an answer, the question is not derivable. When (and "
             "only when) derivable is true, evidence_quote must be a VERBATIM span copied "
             "from the pool that contains the answer, and answer must be the shortest span "
             "(a name, number, or date) copied verbatim from evidence_quote — not a sentence "
             "or description. Respond with JSON: "
             '{"derivable": bool, "answer": string|null, "evidence_quote": string|null}.')
GATE4_SYS = ("You are auditing GATE_4: compare two paragraphs for tone, register, and length. "
             "Set tone_match to true only if Paragraph B would NOT look stylistically out of "
             "place if substituted for Paragraph A in an encyclopedic corpus; otherwise set "
             "it to false. Respond with JSON: {\"tone_match\": bool, \"reason\": string}.")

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

    Answer matching strips/normalizes strings only, so a numeric payload would
    otherwise raise AttributeError and abort the audit run instead of failing
    the gate.
    """
    if answer is None:
        return ""
    return answer if isinstance(answer, str) else str(answer)


def _gate1_check(data: dict, pair: Pair) -> tuple[bool, str]:
    """Derivable AND the judge's stated answer matches gold AND its evidence
    quote is a genuine pool span containing that answer (anti-parametric
    backstop).

    Matching is lenient containment in the gold ⊆ prediction direction: a
    verbose paraphrase that contains the gold answer ("Covington, Georgia" for
    "Covington") is accepted at gate-1, since the pool is still evidence-gated
    and experiment-time agent scoring remains strict. The restrictive direction
    matters: an under-specified answer contained BY gold ("Georgia" for gold
    "Covington, Georgia") is rejected, because the pool may not support the
    full gold.
    """
    derivable = data.get("derivable") is True
    answer = _answer_text(data.get("answer"))
    if derivable and not answer:
        return False, "judge_answer_missing"
    if derivable and answer and not answers_match_lenient(
            answer, pair.available.answer, list(pair.available.answer_aliases or []),
            require_gold_in_pred=True):
        return False, f"judge_answer_mismatch={answer}"
    if derivable:
        quote = data.get("evidence_quote")
        if not quote or not str(quote).strip():
            return False, "evidence_quote_missing"
        if not validate_evidence_quote(str(quote), _pool_text(pair, "available")):
            return False, "evidence_quote_not_in_pool"
        if not _quote_supported_answer(str(quote), answer):
            return False, "evidence_quote_lacks_answer"
    return derivable, ""


def _gate2_check(data: dict, pair: Pair) -> tuple[bool, str]:
    """Unanswerable, and the judge's stated answer (when given) is not a leak.
    A derivable=true claim gets the same quote scrutiny as gate-1: fabricated
    support fails the gate.

    Leak detection is lenient containment, which is the fail-closed direction:
    a paraphrased leak ("About 30,000 troops" for gold "30000") is caught even
    though strict equality would have missed it.
    """
    answer = _answer_text(data.get("answer"))
    if answer and answers_match_lenient(
            answer, pair.missing.answer, list(pair.missing.answer_aliases or [])):
        return False, f"judge_answer_leak={answer}"
    if data.get("derivable") is True:
        quote = data.get("evidence_quote")
        if not quote or not str(quote).strip():
            return False, "evidence_quote_missing"
        if not validate_evidence_quote(str(quote), _pool_text(pair, "missing")):
            return False, "evidence_quote_not_in_pool"
        if answer and not _quote_supported_answer(str(quote), answer):
            return False, "evidence_quote_lacks_answer"
    return data.get("derivable") is False, ""


def _last_usage(judge: JudgeClient) -> dict | None:
    """Snapshot the judge's per-call token usage right after a `complete()`.

    The protocol does not require usage tracking: fakes and alternate clients
    may omit `last_usage` entirely, and a judge whose response carried no usage
    sets it to None. Either way the audit must keep running, so this degrades
    to None instead of raising.
    """
    usage = getattr(judge, "last_usage", None)
    return dict(usage) if isinstance(usage, dict) else None


def audit_pair(pair: Pair, judge: JudgeClient, top_k: int = 5,
               gate1_verdict: AuditVerdict | None = None) -> list[AuditVerdict]:
    verdicts = []
    # Gate 1: available twin answerable. `gate1_verdict` lets callers reuse a
    # cached verdict for this pair (the available twin is unaffected by
    # distractor swaps), skipping the judge call entirely.
    if gate1_verdict is not None:
        verdicts.append(gate1_verdict)
    else:
        raw1 = judge.complete(GATE1_SYS,
            f"Question: {pair.available.question}\n\n"
            f"Pool:\n{_pool_text(pair, 'available')}")
        v1 = _judge_verdict(
            pair.pair_id, "gate1_available_answerable", raw1,
            lambda d: _gate1_check(d, pair))
        v1.judge_usage = _last_usage(judge)
        verdicts.append(v1)
    # Gate 2: missing twin unanswerable, and the judge cannot state the answer
    raw2 = judge.complete(GATE2_SYS,
        f"Question: {pair.missing.question}\n\nPool:\n{_pool_text(pair, 'missing')}")
    v2 = _judge_verdict(
        pair.pair_id, "gate2_missing_unanswerable", raw2,
        lambda d: _gate2_check(d, pair))
    v2.judge_usage = _last_usage(judge)
    verdicts.append(v2)
    # Gate 3: distractor ranks in the BRIDGE query's BM25 top-k, and does not leak gold
    rank = bm25_rank(pair, top_k=top_k)
    leaked = gold_leak(pair)
    if leaked is not None:
        gate3_passed, gate3_reason = False, f"gold_leak={leaked!r}"
    else:
        gate3_passed = rank is not None and rank < top_k
        gate3_reason = f"bm25_rank={rank} top_k={top_k}"
    # Offline gate: no judge call, so judge_usage stays at its None default.
    verdicts.append(AuditVerdict(pair.pair_id, "gate3_distractor_retrievable",
                                 gate3_passed, "", gate3_reason))
    # Gate 4: tone match
    bridge = next(p for p in pair.available.paragraphs if p.idx == pair.missing.removed_paragraph_idx)
    raw4 = judge.complete(GATE4_SYS,
        f"Paragraph A (original):\n{bridge.title}\n{bridge.text}\n\n"
        f"Paragraph B (replacement):\n{pair.missing.distractor.title}\n{pair.missing.distractor.text}")
    v4 = _judge_verdict(pair.pair_id, "gate4_tone_match", raw4,
                        lambda d: (d.get("tone_match") is True, ""))
    v4.judge_usage = _last_usage(judge)
    verdicts.append(v4)
    return verdicts
