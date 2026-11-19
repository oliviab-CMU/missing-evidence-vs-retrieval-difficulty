"""BM25 over pool paragraphs: the single tokenizer and ranking for env and audit.

Documents AND queries go through `tokenize`. Splitting on whitespace kept
punctuation attached ("born?" never matched "born"), which silently depressed
scores for every MuSiQue question (they end in "?") and distorted the audit's
distractor-rank gate and difficulty strata.
"""
from __future__ import annotations
import re
from rank_bm25 import BM25Okapi
from src.pairs.schema import Paragraph

_TOKEN = re.compile(r"\w+")


def tokenize(text: str) -> list[str]:
    """Lowercased word tokens; punctuation is a separator, never part of a token."""
    return _TOKEN.findall((text or "").lower())


def build_bm25(paragraphs: list[Paragraph]) -> BM25Okapi:
    return BM25Okapi([tokenize(p.title) + tokenize(p.text) for p in paragraphs])


def rank_positions(paragraphs: list[Paragraph], query: str,
                   bm25: BM25Okapi | None = None) -> list[int]:
    """List positions of `paragraphs`, best BM25 match first.

    Ties keep pool order (stable sort), so rankings are deterministic. Pass a
    prebuilt `bm25` to rank several queries against one pool.
    """
    bm25 = bm25 if bm25 is not None else build_bm25(paragraphs)
    scores = bm25.get_scores(tokenize(query))
    return sorted(range(len(paragraphs)), key=lambda i: -scores[i])
