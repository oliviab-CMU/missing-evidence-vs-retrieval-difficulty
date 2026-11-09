"""Inverted index: entity token -> paragraphs mentioning it (case-insensitive, whole word)."""
from __future__ import annotations
import re
from collections import defaultdict
from src.pairs.load_musique import MusiqueExample

class EntityIndex:
    def __init__(self):
        self._mentions: dict[str, list[tuple[str, object]]] = defaultdict(list)

    def add_example(self, ex: MusiqueExample) -> None:
        for p in ex.paragraphs:
            tokens = set(re.findall(r"\w+", (p.title + " " + p.text).lower()))
            for tok in tokens:
                self._mentions[tok].append((ex.id, p))

    def find_paragraphs(self, entity: str, exclude_example_ids: set[str]):
        hits = []
        seen = set()
        for eid, p in self._mentions.get(entity.lower().strip(), []):
            if eid in exclude_example_ids:
                continue
            key = (eid, p.idx)
            if key not in seen:
                seen.add(key)
                hits.append(p)
        return hits

    def titles_for(self, entity: str) -> set[str]:
        return {p.title for _, p in self._mentions.get(entity.lower().strip(), [])}
