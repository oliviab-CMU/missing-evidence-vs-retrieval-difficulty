"""Distinct external distractors, preferring bridge-retrievable matches.

Candidates are ranked by what gate-3 actually measures — BM25 retrievability
of the bridge sub-question — rather than surface proxies (length similarity),
plus entity-match on the hop-1 answer as a semantic prior.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Literal
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex
from src.pairs.audit import bridge_question, bm25_rank, gold_leak

@dataclass
class DistractorCandidate:
    paragraph: object  # Paragraph
    source: Literal["entity_matched", "external_fallback", "same_pool"]
    rationale: str

def _paragraph_tokens(p) -> set[str]:
    return set(re.findall(r"\w+", (p.title + " " + p.text).lower()))

def _find_entity_paragraphs(entity: str, index: EntityIndex,
                            exclude_example_ids: set[str]) -> list:
    """Find paragraphs mentioning an entity.

    EntityIndex keys on single tokens, so multi-word entities (e.g. "United
    States") must be resolved by intersecting the hits for each of their
    tokens. Single-token entities keep the index's native lookup.
    """
    tokens = re.findall(r"\w+", entity.lower())
    if not tokens:
        return []
    if len(tokens) == 1:
        # Use the normalized token: raw answers may carry punctuation ("Norway.").
        return index.find_paragraphs(tokens[0], exclude_example_ids=exclude_example_ids)
    # Dedupe on object identity: the index returns the same Paragraph object for
    # every token lookup, while distinct examples may legitimately reuse (title, idx).
    candidates: dict[int, object] = {}
    for tok in tokens:
        for p in index.find_paragraphs(tok, exclude_example_ids=exclude_example_ids):
            candidates.setdefault(id(p), p)
    wanted = set(tokens)
    return [p for p in candidates.values() if wanted <= _paragraph_tokens(p)]

def _gate3_sort_key(pair, ex, cand: DistractorCandidate) -> tuple:
    """Order candidates by gate-3's own criteria, best first.

    Rank 0: the swap fails gate-3 deterministically before the judge is ever
    consulted (distractor not in pool, or leaks gold) — try those last so
    judge retries are not wasted on pre-doomed candidates.
    Rank 1: bridge-query BM25 rank of the swapped-in distractor (lower first);
    this is exactly what gate-3 accepts (rank < top_k).
    Rank 2: length similarity to the bridge paragraph as a weak tie-break.
    """
    try:
        # Lazy import: build_twins imports this module, so a module-level
        # import of build_pair would be circular.
        from src.pairs.build_twins import build_pair
        built = build_pair(ex, cand, pair_id="probe", split="dev")
        leak = gold_leak(built)
        rank = bm25_rank(built)
    except ValueError:
        # build_pair refuses duplicates of pool paragraphs (belt-and-braces;
        # generate_candidates already filters those out).
        return (2, 0, 0)
    if leak is not None or rank is None:
        return (1, 0, 0)
    return (0, rank, 0)

def generate_candidates(ex: MusiqueExample, index: EntityIndex,
                        max_candidates: int = 3) -> list[DistractorCandidate]:
    bridge_idx = ex.decomposition[1].paragraph_support_idx
    bridge_len = len(next(p for p in ex.paragraphs if p.idx == bridge_idx).text)
    # A candidate duplicating an existing pool paragraph would swap in content
    # the agent already has: exact (title, text) match, so a same-title but
    # different-text paragraph remains a valid candidate.
    pool_keys = {(p.title, p.text) for p in ex.paragraphs}
    hop1_entities = {ex.decomposition[0].answer}
    # entity-matched: from other examples mentioning the hop-1 answer entity
    matched = []
    seen = set()
    for entity in sorted(hop1_entities):
        for p in _find_entity_paragraphs(entity, index, exclude_example_ids={ex.id}):
            if p.is_supporting:  # never steal another question's supporting paragraph
                continue
            if (p.title, p.text) in pool_keys:
                continue
            # Deduplicate content: (title, idx) can collide across examples.
            key = (p.title, p.text)
            if key in seen:
                continue
            seen.add(key)
            matched.append(p)
    # A replacement must not duplicate any target-pool passage or another
    # candidate, even across sources (the same paragraph may be both
    # entity-matched and external).
    fallback = [p for p in index.external_paragraphs(exclude_example_ids={ex.id})
                if (p.title, p.text) not in pool_keys
                and (p.title, p.text) not in seen]
    pool_all = [(p, "entity_matched",
                 f"mentions hop-1 entity '{ex.decomposition[0].answer}'") for p in matched]
    pool_all += [(p, "external_fallback", "distinct external non-supporting paragraph")
                 for p in fallback]
    # Rank by gate-3's own criteria (bridge-query retrievability, leak-free),
    # tie-broken by length similarity to the bridge paragraph.
    cands = [DistractorCandidate(p, src, why) for p, src, why in pool_all]
    cands.sort(key=lambda c: _gate3_sort_key(None, ex, c)
               + (abs(len(c.paragraph.text) - bridge_len), c.paragraph.title, c.paragraph.text))
    return cands[:max_candidates]
