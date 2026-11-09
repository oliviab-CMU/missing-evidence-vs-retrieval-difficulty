"""BM25 over pool paragraphs; tokenization MUST match src/pairs/audit.py bm25_rank."""
from __future__ import annotations
from rank_bm25 import BM25Okapi
from src.pairs.schema import Paragraph


def build_bm25(paragraphs: list[Paragraph]) -> BM25Okapi:
    tokenized = [p.title.lower().split() + p.text.lower().split() for p in paragraphs]
    return BM25Okapi(tokenized)
