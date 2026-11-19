"""Distinct external distractors, preferring bridge-retrievable matches.

Candidates are ranked by what gate-3 actually measures — BM25 retrievability
of the bridge sub-question — rather than surface proxies (length similarity),
plus entity-match on the hop-1 answer as a semantic prior.
"""
from __future__ import annotations
import hashlib, re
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

# Construction preference tier, appended to the gate-3 sort key. Only reorders
# candidates whose viability (leak-free + within top-k rank) is identical:
# entity-matched distractors are the spec's primary manipulation, external
# fallbacks are the substitute, and pre-doomed candidates are tried last.
# The leak/rank keys come first, so this can never promote an unviable
# candidate.
_SOURCE_TIER = {"entity_matched": 0, "external_fallback": 1, "same_pool": 1}
_DOOMED_TIER = 2

# Over the full corpus a common hop-1 entity can match thousands of paragraphs.
# Only the head of that list can survive the top-k candidate slice, so the scan
# is capped at a deterministic per-example rotation of the hits.
MAX_MATCH_SCAN = 2000

def _find_entity_paragraphs(entity: str, index: EntityIndex,
                            exclude_example_ids: set[str]) -> list:
    """Find paragraphs mentioning an entity.

    EntityIndex keys on single tokens, so multi-word entities (e.g. "United
    States") must be resolved by intersecting the hits for each of their
    tokens. Single-token entities keep the index's native lookup.

    The intersection runs over paragraph object identities: the index returns
    the same Paragraph object for every token lookup, so a paragraph matches
    exactly when it appears in every token's hit list. This avoids rescanning
    the paragraph text per candidate, which was ~4s per pair once the index
    covered the full ~287k-paragraph corpus.
    """
    tokens = list(dict.fromkeys(re.findall(r"\w+", entity.lower())))
    if not tokens:
        return []
    if len(tokens) == 1:
        # Use the normalized token: raw answers may carry punctuation ("Norway.").
        return index.find_paragraphs(tokens[0], exclude_example_ids=exclude_example_ids)
    hit_lists = []
    for tok in tokens:
        hits = [(id(p), p) for eid, p in index._mentions.get(tok, [])
                if eid not in exclude_example_ids]
        hit_lists.append(hits)
    # Drive from the rarest token: its list is the smallest candidate set.
    hit_lists.sort(key=len)
    common = set.intersection(*({i for i, _ in hits} for hits in hit_lists))
    idmap = dict(hit_lists[0])
    return [idmap[i] for i in idmap if i in common]


def _capped_scan(items: list, seed_key: str) -> list:
    """Deterministically cap a candidate scan at MAX_MATCH_SCAN.

    A common entity can match thousands of corpus paragraphs, and the external
    list is the whole corpus; scanning either in full per pair is prohibitively
    slow. The cap is a per-example rotation (so different pairs see different
    slices), not a truncation, so it does not systematically favour the corpus
    head.
    """
    if len(items) <= MAX_MATCH_SCAN:
        return items
    digest = hashlib.sha256(seed_key.encode("utf-8")).digest()
    offset = int.from_bytes(digest[:8], "big") % len(items)
    end = offset + MAX_MATCH_SCAN
    if end <= len(items):
        return items[offset:end]
    # Wrapped window: `end - len(items)` is positive here (offset > len - MAX),
    # so the prefix completes the rotation up to exactly MAX_MATCH_SCAN items.
    return items[offset:] + items[:end - len(items)]

def _gate3_sort_key(pair, ex, cand: DistractorCandidate) -> tuple:
    """Order candidates by gate-3's own criteria, best first.

    Rank 0: the swap fails gate-3 deterministically before the judge is ever
    consulted (distractor not in pool, or leaks gold) — try those last so
    judge retries are not wasted on pre-doomed candidates.
    Rank 1: bridge-query BM25 rank of the swapped-in distractor (lower first);
    this is exactly what gate-3 accepts (rank < top_k).
    Rank 2: construction preference tier (entity-matched before external);
    rank 3: length similarity to the bridge paragraph as a weak tie-break.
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
        return (2, 0, _DOOMED_TIER, 0)
    if leak is not None or rank is None:
        return (1, 0, _DOOMED_TIER, 0)
    return (0, rank, _SOURCE_TIER.get(cand.source, 1), 0)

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
        hits = _find_entity_paragraphs(entity, index, exclude_example_ids={ex.id})
        for p in _capped_scan(hits, ex.id):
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
    fallback = []
    for p in _capped_scan(index.external_paragraphs(exclude_example_ids={ex.id}), ex.id):
        if (p.title, p.text) not in pool_keys and (p.title, p.text) not in seen:
            fallback.append(p)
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
