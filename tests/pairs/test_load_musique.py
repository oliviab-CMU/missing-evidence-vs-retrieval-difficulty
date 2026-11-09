from src.pairs.load_musique import MusiqueExample, filter_2hop
from src.pairs.schema import Paragraph, DecompositionStep

def ex(n_steps=2, null_idx=False, supporting=True):
    paras = [Paragraph(idx=0, title="A", text="ta", is_supporting=supporting),
             Paragraph(idx=1, title="B", text="tb", is_supporting=supporting)]
    decomp = []
    for i in range(n_steps):
        decomp.append(DecompositionStep(id=i+1, question=f"q{i}", answer=f"a{i}",
                                        paragraph_support_idx=None if (null_idx and i == 1) else i))
    return MusiqueExample(id="x", question="qq", answer="aa", answer_aliases=["aa"],
                          decomposition=decomp, paragraphs=paras)

def test_filter_keeps_clean_2hop():
    out = filter_2hop([ex()])
    assert len(out) == 1 and out[0].id == "x"

def test_filter_drops_non_2hop():
    assert filter_2hop([ex(n_steps=3)]) == []

def test_filter_drops_null_support_idx():
    assert filter_2hop([ex(null_idx=True)]) == []

def test_filter_drops_unsupported_target():
    assert filter_2hop([ex(supporting=False)]) == []
