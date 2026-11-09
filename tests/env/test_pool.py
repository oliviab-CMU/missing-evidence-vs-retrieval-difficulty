from src.env.pool import Pool
from src.pairs.schema import Twin, Paragraph, DecompositionStep


def twin():
    paras = [Paragraph(idx=0, title="Nissedal", text="Nissedal is a valley in Norway.", is_supporting=True),
             Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True),
             Paragraph(idx=2, title="Filler", text="unrelated text", is_supporting=False)]
    decomp = [DecompositionStep(id=1, question="q1", answer="Norway", paragraph_support_idx=0),
              DecompositionStep(id=2, question="q2", answer="north", paragraph_support_idx=1)]
    return Twin(condition="available", question="q?", answer="north", answer_aliases=["North"],
                paragraphs=paras, removed_paragraph_idx=None, distractor=None, decomposition=decomp)


def test_get_and_titles():
    p = Pool(twin())
    assert p.get(1).title == "Norway"
    assert p.get(99) is None
    assert p.titles() == [(0, "Nissedal"), (1, "Norway"), (2, "Filler")]


def test_search_returns_snippets():
    p = Pool(twin())
    hits = p.search_results("Norway", k=2)
    assert len(hits) == 2
    idx, title, snippet = hits[0]
    assert isinstance(snippet, str) and len(snippet) <= 200
