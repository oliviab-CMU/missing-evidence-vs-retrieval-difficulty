"""Paragraph pool for one episode."""
from __future__ import annotations
from src.pairs.schema import Twin, Paragraph
from src.env.retrieval import rank_positions


class Pool:
    def __init__(self, twin: Twin):
        self.paragraphs = {p.idx: p for p in twin.paragraphs}

    def get(self, idx: int) -> Paragraph | None:
        return self.paragraphs.get(idx)

    def search_results(self, query: str, k: int = 5) -> list[tuple[int, str, str]]:
        paras = list(self.paragraphs.values())
        order = rank_positions(paras, query)[:k]
        return [(paras[i].idx, paras[i].title, paras[i].text[:200]) for i in order]
