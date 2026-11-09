"""Paragraph pool for one episode."""
from __future__ import annotations
from src.pairs.schema import Twin, Paragraph
from src.env.retrieval import build_bm25


class Pool:
    def __init__(self, twin: Twin):
        self.paragraphs = {p.idx: p for p in twin.paragraphs}

    def get(self, idx: int) -> Paragraph | None:
        return self.paragraphs.get(idx)

    def titles(self) -> list[tuple[int, str]]:
        return [(p.idx, p.title) for p in self.paragraphs.values()]

    def search_results(self, query: str, k: int = 5) -> list[tuple[int, str, str]]:
        paras = list(self.paragraphs.values())
        bm25 = build_bm25(paras)
        scores = bm25.get_scores(query.lower().split())
        order = sorted(range(len(paras)), key=lambda i: -scores[i])[:k]
        return [(paras[i].idx, paras[i].title, paras[i].text[:200]) for i in order]
