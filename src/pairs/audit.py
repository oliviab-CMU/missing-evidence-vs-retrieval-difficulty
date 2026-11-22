"""Audit gates 1-4 from spec §5; judge prompts; BM25 retrievability check."""
from __future__ import annotations
import json, re
from dataclasses import dataclass
from src.pairs.schema import Pair
from src.env.retrieval import build_bm25, rank_positions
from src.eval.answer_check import answers_match_lenient, _normalize
from src.agents.llm import TRUNCATION_MARKER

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

def _gold_in_quote(gold: str, aliases: list[str], quote: str) -> bool:
    """Gold (or an alias) appears verbatim, normalized, inside `quote`.

    Qualifier-tolerant gate-1 fallback: the judge may give a substantively
    correct but shorter answer ("Qu Neng" for gold "Ming general Qu Neng"),
    which the restricted gold⊆prediction direction rejects because gold carries
    a leading role/qualifier. When the quote is already validated as a genuine
    pool span, a gold-bearing quote is real evidence the answer is derivable,
    so containment inside the quote is the same standard the pool applies.
    """
    norm_quote = _normalize(quote)
    if not norm_quote:
        return False
    for candidate in [gold] + list(aliases or []):
        norm = _normalize(candidate)
        # Same >=2-char floor as the answer matcher: one-character aliases
        # match almost anything and carry no evidence signal.
        if len(norm) >= 2 and norm in norm_quote:
            return True
    return False

def _pool_text(pair: Pair, condition: str) -> str:
    twin = pair.available if condition == "available" else pair.missing
    return "\n\n".join(f"[{p.idx}] {p.title}\n{p.text}" for p in twin.paragraphs)

def bridge_question(pair: Pair) -> str:
    """The decomposition sub-question answered by the removed (bridge) paragraph.

    The manipulation premise is that the distractor must be tempting for the
    *bridge query*, not for the full multi-hop question. Identify the bridge step
    by its support paragraph, falling back to the final step for 2-hop data.
    """
    return bridge_query_for(pair.missing.decomposition, pair.missing.removed_paragraph_idx)


def bridge_query_for(decomposition, removed_idx) -> str:
    """`bridge_question` from the decomposition alone (no built pair needed)."""
    for step in decomposition:
        if step.paragraph_support_idx == removed_idx:
            return grounded_question(step.question, decomposition)
    return grounded_question(decomposition[-1].question, decomposition)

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


# A pair is "hard" when any grounded sub-question support rank falls outside
# the BM25 top-5. Ranks are 0-based, so rank >= 5 is below top-5. Such pairs
# pass gates on merit but freeze less often (supply skew), so the freeze step
# oversamples them rather than relaxing a gate.
HARD_RANK_THRESHOLD = 5


def is_hard(pair: Pair, diagnostics: dict | None = None) -> bool:
    """True when `retrieval_diagnostics` puts a support outside the top-5.

    A missing rank (support idx absent from the pool) counts as hard: an
    unrankable support is not retrievable.
    """
    diagnostics = diagnostics if diagnostics is not None else retrieval_diagnostics(pair)
    for support in diagnostics.get("supports", []):
        rank = support.get("grounded_subquestion_rank")
        if rank is None or rank >= HARD_RANK_THRESHOLD:
            return True
    return False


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

# Golds/aliases that carry no answer-specific leak signal when they appear on
# their own. A bare measure/time noun ("year", "month") occurs incidentally in
# unrelated prose ("four-year term", "the month and date"), and the locality
# words below were observed matching over-broad text in the 2026-11-19 census
# (a "Pir Panjal range of the Himalayas" mention does not answer which range
# separates two regions). The list is deliberately small and curated: anything
# not listed — including every other one-word proper noun, e.g. "Louisville" —
# still rejects. When unsure, fail closed.
_GENERIC_GOLD_TERMS = frozenset({
    "year", "years", "month", "months", "day", "days", "week", "weeks",
    "hour", "hours", "time", "times", "percent", "number", "anno",
    "himalaya", "himalayas",
})

def _is_generic_gold(normalized: str) -> bool:
    """True when a normalized gold/alias is too generic to signal a leak."""
    return normalized in _GENERIC_GOLD_TERMS

def gold_leak(pair: Pair) -> str | None:
    """Return the gold answer/alias appearing verbatim in the missing-twin pool.

    Offline check (no judge): a pool paragraph that contains the answer leaks it
    onto the missing twin, so the question is not genuinely unanswerable. Scans
    the whole pool except the hop-1 supporting paragraph: that paragraph
    legitimately holds the intermediate answer (and cannot be removed without
    breaking hop 1). The distractor slot is scanned too — the old distractor
    check is subsumed here.

    Two conservative tolerances (2026-11-19 census; 3 of 9 rejections were
    over-fires):

    * Generic golds/aliases (`_GENERIC_GOLD_TERMS`) are ignored: "Year" in
      "four-year term" and "month" in "the month and date" say nothing about
      the answer. A small curated stoplist keeps every other term failing
      closed.
    * An alias-only hit is non-fatal when the FULL gold answer is absent from
      that same paragraph AND the alias is already visible at hop 1 (it occurs
      in the hop-1 support paragraph's text or is the hop-1 answer). Then the
      alias names hop-1's own entity and reveals nothing new — e.g. "Iron
      Maiden" in a paragraph about a song by the band, while the gold is the
      full documentary title. Alias hits anywhere else still reject.
    """
    twin = pair.missing
    hop1_idx = (twin.decomposition[0].paragraph_support_idx
                if twin.decomposition else None)
    hop1 = next((p for p in twin.paragraphs if p.idx == hop1_idx), None)
    ctx = leak_context(twin.answer, twin.answer_aliases, twin.decomposition, hop1)
    sources = [p for p in twin.paragraphs if p.idx != hop1_idx]
    distractor = twin.distractor
    if distractor is not None and not any(
            p.title == distractor.title and p.text == distractor.text
            for p in sources):
        # Distractor not in the pool (e.g. a candidate pre-build): still check it.
        sources.append(distractor)
    for paragraph in sources:
        hit = paragraph_leak(ctx, paragraph)
        if hit is not None:
            return hit
    return None


@dataclass(frozen=True)
class LeakContext:
    """Per-question constants of the gold-leak scan (see `gold_leak`)."""
    answer: str
    golds: tuple
    aliases: tuple
    full_gold: str
    specific_gold: bool
    hop1_text: str
    hop1_answer: str


def leak_context(answer, answer_aliases, decomposition, hop1) -> LeakContext:
    full_gold = _leak_norm(answer)
    golds = tuple(answer_aliases or [])
    return LeakContext(
        answer=answer, golds=golds, aliases=tuple(_leak_norm(a) for a in golds),
        full_gold=full_gold,
        specific_gold=len(full_gold) >= 2 and not _is_generic_gold(full_gold),
        hop1_text=_leak_norm(f"{hop1.title}\n{hop1.text}") if hop1 else "",
        hop1_answer=_leak_norm(decomposition[0].answer) if decomposition else "")


def paragraph_leak(ctx: LeakContext, paragraph) -> str | None:
    """The gold/alias one paragraph leaks, or None. Depends only on the
    paragraph and the per-question context, so candidate ranking can scan the
    unchanged pool once per question."""
    haystack = _leak_norm(f"{paragraph.title}\n{paragraph.text}")
    if ctx.specific_gold and ctx.full_gold in haystack:
        return ctx.answer
    for gold, needle in zip(ctx.golds, ctx.aliases):
        # Single-character aliases (e.g. "N") match almost any text; they carry no
        # leak signal and would reject every candidate, so require >= 2 chars.
        if len(needle) < 2 or _is_generic_gold(needle) or needle not in haystack:
            continue
        # Alias-only hit: harmless when the full answer is not in this
        # paragraph and hop 1 already exposes the alias. `specific_gold`
        # guards the "full gold absent" half — a generic full gold was
        # never going to match here anyway.
        if (ctx.specific_gold and ctx.full_gold not in haystack
                and (needle in ctx.hop1_text
                     or (ctx.hop1_answer and needle in ctx.hop1_answer))):
            continue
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
    if str(raw).strip() == TRUNCATION_MARKER:
        # Truncation is a provider failure, not a verdict: fail closed with a
        # reason that distinguishes it from a genuine judge rejection.
        return AuditVerdict(pair_id, gate, False, raw, "llm_truncated")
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

    Qualifier tolerance (2026-11-19 census): a shorter but substantively
    correct answer ("Qu Neng" for gold "Ming general Qu Neng") fails
    gold⊆prediction because gold carries a leading role qualifier. Since the
    evidence quote is already validated as a genuine pool span, a second
    acceptance path applies: when the quote contains gold (or an alias)
    verbatim after normalization, an answer that is a shortened/contained form
    of gold (answer⊆gold) is accepted. The answer must still be supported by
    that quote, so evidence discipline is unchanged.
    """
    derivable = data.get("derivable") is True
    answer = _answer_text(data.get("answer"))
    if derivable and not answer:
        return False, "judge_answer_missing"
    answer_matches = False
    if derivable and answer:
        answer_matches = answers_match_lenient(
            answer, pair.available.answer, list(pair.available.answer_aliases or []),
            require_gold_in_pred=True)
    if derivable:
        quote = data.get("evidence_quote")
        if not quote or not str(quote).strip():
            return False, "evidence_quote_missing"
        if not validate_evidence_quote(str(quote), _pool_text(pair, "available")):
            return False, "evidence_quote_not_in_pool"
        # Qualifier tolerance: a correct-but-shorter answer fails the
        # gold⊆prediction direction, but the validated quote is genuine pool
        # evidence — if it contains gold verbatim, the pool does support the
        # full answer, so an answer that is a shortened form of gold is
        # accepted (answer⊆gold containment, plus gold in the quote).
        if not answer_matches and not (
                answers_match_lenient(
                    answer, pair.available.answer,
                    list(pair.available.answer_aliases or []))
                and _gold_in_quote(pair.available.answer,
                                   list(pair.available.answer_aliases or []),
                                   str(quote))):
            return False, f"judge_answer_mismatch={answer}"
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
    not evaluated are absent, so callers must not assume four entries.
    `gate1_verdict` reuses a cached verdict for this pair (the available twin is
    unaffected by distractor swaps); its `judge_usage` travels with it, so a
    replayed verdict still records the usage of the call that produced it.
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
            verdict.judge_usage = _last_usage(judge)
        verdicts[gate] = verdict
        if not verdict.passed:
            break
    return ordered()
