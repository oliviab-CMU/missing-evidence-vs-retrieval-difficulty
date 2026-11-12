"""Distractor candidates: entity-matched primary, same-pool fallback (spec §5)."""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Literal
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex

@dataclass
class DistractorCandidate:
    paragraph: object  # Paragraph
    source: Literal["entity_matched", "same_pool"]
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

def generate_candidates(ex: MusiqueExample, index: EntityIndex,
                        max_candidates: int = 3) -> list[DistractorCandidate]:
    bridge_idx = ex.decomposition[1].paragraph_support_idx
    bridge_len = len(ex.paragraphs[bridge_idx].text)
    # A candidate duplicating an existing pool paragraph would swap in content
    # the agent already has: exact (title, text) match, so a same-title but
    # different-text paragraph remains a valid candidate.
    pool_keys = {(p.title, p.text) for p in ex.paragraphs}
    hop1_entities = {ex.decomposition[0].answer} | set(ex.answer_aliases)
    # entity-matched: from other examples mentioning the hop-1 answer entity
    matched = []
    seen = set()
    for entity in sorted(hop1_entities):
        for p in _find_entity_paragraphs(entity, index, exclude_example_ids={ex.id}):
            if p.is_supporting:  # never steal another question's supporting paragraph
                continue
            if (p.title, p.text) in pool_keys:
                continue
            # Dedupe on identity: (title, idx) collides across examples.
            key = id(p)
            if key in seen:
                continue
            seen.add(key)
            matched.append(p)
    matched.sort(key=lambda p: abs(len(p.text) - bridge_len))
    cands = [DistractorCandidate(p, "entity_matched",
                                 f"mentions hop-1 entity '{ex.decomposition[0].answer}'")
             for p in matched[:max_candidates]]
    # fallback: same-pool distractors
    if len(cands) < max_candidates:
        pool_d = [p for p in ex.paragraphs if not p.is_supporting]
        pool_d.sort(key=lambda p: abs(len(p.text) - bridge_len))
        emitted: set[tuple[str, str]] = set()
        for p in pool_d:
            if len(cands) >= max_candidates:
                break
            if p.idx == bridge_idx:  # never return the bridge paragraph itself
                continue
            key = (p.title, p.text)
            if key in emitted:  # a repeated pool entry adds nothing new
                continue
            emitted.add(key)
            cands.append(DistractorCandidate(p, "same_pool", "same-question MuSiQue distractor"))
    return cands
