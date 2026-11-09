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
    if len(tokens) <= 1:
        return index.find_paragraphs(entity, exclude_example_ids=exclude_example_ids)
    candidates: dict[tuple[str, int], object] = {}
    for tok in tokens:
        for p in index.find_paragraphs(tok, exclude_example_ids=exclude_example_ids):
            candidates.setdefault((p.title, p.idx), p)
    wanted = set(tokens)
    return [p for p in candidates.values() if wanted <= _paragraph_tokens(p)]

def generate_candidates(ex: MusiqueExample, index: EntityIndex,
                        max_candidates: int = 3) -> list[DistractorCandidate]:
    bridge_len = len(ex.paragraphs[ex.decomposition[1].paragraph_support_idx].text)
    hop1_entities = {ex.decomposition[0].answer}
    hop1_entities |= {a for a in ex.answer_aliases if a == ex.decomposition[0].answer}
    # entity-matched: from other examples mentioning the hop-1 answer entity
    matched = []
    seen = set()
    for entity in hop1_entities:
        for p in _find_entity_paragraphs(entity, index, exclude_example_ids={ex.id}):
            if p.is_supporting:  # never steal another question's supporting paragraph
                continue
            key = (p.title, p.idx)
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
        for p in pool_d:
            if len(cands) >= max_candidates:
                break
            cands.append(DistractorCandidate(p, "same_pool", "same-question MuSiQue distractor"))
    return cands
