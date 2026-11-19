"""Inverted index: entity token -> paragraphs mentioning it (case-insensitive, whole word)."""
from __future__ import annotations
import re
from collections import defaultdict
from src.pairs.load_musique import MusiqueExample

_TOKEN_RE = re.compile(r"\w+")

class EntityIndex:
    def __init__(self):
        self._mentions: dict[str, list[tuple[str, object]]] = defaultdict(list)
        self._paragraphs = []
        # Deduped non-supporting paragraphs, built on first `external_paragraphs`
        # call. The full corpus is ~287k paragraphs, so rebuilding this list per
        # pair is far too slow; the set of example ids per paragraph preserves
        # the "exists in some non-excluded example" semantics.
        self._external: list[tuple[object, set[str]]] | None = None

    def add_example(self, ex: MusiqueExample) -> None:
        for p in ex.paragraphs:
            self._paragraphs.append((ex.id, p))
            tokens = set(_TOKEN_RE.findall((p.title + " " + p.text).lower()))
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

    def _external_index(self) -> list[tuple[object, set[str]]]:
        if self._external is None:
            by_key: dict[tuple[str, str], tuple[object, set[str]]] = {}
            for eid, p in self._paragraphs:
                if p.is_supporting:
                    continue
                key = (p.title, p.text)
                entry = by_key.get(key)
                if entry is None:
                    by_key[key] = (p, {eid})
                else:
                    entry[1].add(eid)
            self._external = list(by_key.values())
        return self._external

    def external_paragraphs(self, exclude_example_ids: set[str]) -> list:
        return [p for p, eids in self._external_index()
                if eids - exclude_example_ids]
