from src.env.retrieval import build_bm25
from src.pairs.schema import Paragraph


def test_build_bm25_indexes_title_plus_text():
    paras = [Paragraph(idx=0, title="Oslo", text="Oslo is the capital of Norway.", is_supporting=False),
             Paragraph(idx=1, title="Bergen", text="Bergen is a rainy city.", is_supporting=False),
             Paragraph(idx=2, title="Filler", text="unrelated text", is_supporting=False)]
    bm25 = build_bm25(paras)
    # split() keeps trailing punctuation, so the indexed token is "norway.".
    query = "norway.".split()
    # Term occurs in 1 of 3 docs, so idf is positive and the hit scores above zero.
    assert len(bm25.get_scores(query)) == 3 and bm25.get_scores(query)[0] > 0
    # Title and text are both indexed: a title-only term ("filler", which
    # appears in no text) scores in its document.
    assert bm25.get_scores("filler".split())[2] > 0
