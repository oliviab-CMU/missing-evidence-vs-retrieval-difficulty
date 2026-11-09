from rank_bm25 import BM25Okapi
from src.env.retrieval import build_bm25
from src.pairs.schema import Paragraph


def test_build_bm25_matches_audit_tokenization():
    paras = [Paragraph(idx=0, title="Oslo", text="Oslo is the capital of Norway.", is_supporting=False),
             Paragraph(idx=1, title="Bergen", text="Bergen is a rainy city.", is_supporting=False),
             Paragraph(idx=2, title="Filler", text="unrelated text", is_supporting=False)]
    bm25 = build_bm25(paras)
    # Audit tokenization (src/pairs/audit.py bm25_rank) must be reproduced exactly.
    audit_tokenized = [p.title.lower().split() + p.text.lower().split() for p in paras]
    expected = BM25Okapi(audit_tokenized)
    # split() keeps trailing punctuation, so the indexed token is "norway.".
    query = "norway.".split()
    assert bm25.doc_freqs == expected.doc_freqs
    assert list(bm25.get_scores(query)) == list(expected.get_scores(query))
    # Term occurs in 1 of 3 docs, so idf is positive and the hit scores above zero.
    assert len(bm25.get_scores(query)) == 3 and bm25.get_scores(query)[0] > 0
