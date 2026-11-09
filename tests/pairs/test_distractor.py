from src.pairs.schema import Paragraph, DecompositionStep
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex
from src.pairs.distractor import generate_candidates

def base_ex():
    return MusiqueExample(
        id="e1", question="q", answer="a",
        answer_aliases=[],
        decomposition=[
            DecompositionStep(id=1, question="q1", answer="Norway", paragraph_support_idx=0),
            DecompositionStep(id=2, question="q2", answer="a2", paragraph_support_idx=1),
        ],
        paragraphs=[
            Paragraph(idx=0, title="Nissedal", text="Nissedal is in Norway.", is_supporting=True),
            Paragraph(idx=1, title="Norway", text="Norway is named after the north. " * 2, is_supporting=True),
            Paragraph(idx=2, title="Filler", text="irrelevant", is_supporting=False),
        ])

def test_entity_matched_preferred():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Oslo", text="Norway is a Nordic country. " * 2, is_supporting=False)])
    ix.add_example(other)
    cands = generate_candidates(base_ex(), ix)
    assert cands and cands[0].source == "entity_matched"
    assert cands[0].paragraph.title == "Oslo"

def test_falls_back_to_same_pool():
    cands = generate_candidates(base_ex(), EntityIndex())
    assert cands and cands[0].source == "same_pool"
    assert cands[0].paragraph.title == "Filler"

def test_never_returns_supporting_paragraphs():
    cands = generate_candidates(base_ex(), EntityIndex())
    assert all(not c.paragraph.is_supporting for c in cands)

def test_length_closest_to_bridge_first():
    ix = EntityIndex()
    for i, txt in enumerate(["Norway short.", "Norway is named after the north. " * 2, "Norway long. " * 10]):
        other = MusiqueExample(
            id=f"o{i}", question="q", answer="a", answer_aliases=[],
            decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
            paragraphs=[Paragraph(idx=0, title=f"T{i}", text=txt, is_supporting=False)])
        ix.add_example(other)
    cands = generate_candidates(base_ex(), ix, max_candidates=2)
    assert len(cands) == 2
    assert "named after the north" in cands[0].paragraph.text

def test_multiword_entity_matched():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="US history",
                              text="The United States declared independence.", is_supporting=False)])
    ix.add_example(other)
    ex = base_ex()
    ex.decomposition[0] = DecompositionStep(
        id=1, question="q1", answer="United States", paragraph_support_idx=0)
    cands = generate_candidates(ex, ix)
    assert cands and cands[0].source == "entity_matched"
    assert cands[0].paragraph.title == "US history"
    assert cands[0].paragraph.text == "The United States declared independence."

def test_other_example_supporting_paragraph_excluded():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Oslo", text="Norway is a Nordic country. " * 2,
                              is_supporting=True)])
    ix.add_example(other)
    cands = generate_candidates(base_ex(), ix)
    assert all(c.source != "entity_matched" for c in cands)
    assert all(c.paragraph.title != "Oslo" for c in cands)

def test_mixed_entity_matched_then_same_pool():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Oslo", text="Norway is a Nordic country. " * 2,
                              is_supporting=False)])
    ix.add_example(other)
    cands = generate_candidates(base_ex(), ix, max_candidates=2)
    assert len(cands) == 2
    assert cands[0].source == "entity_matched"
    assert cands[0].paragraph.title == "Oslo"
    assert cands[1].source == "same_pool"
    assert cands[1].paragraph.title == "Filler"

def test_multiword_entity_partial_tokens_rejected():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="UK", text="The United Kingdom is in Europe.",
                              is_supporting=False)])
    ix.add_example(other)
    ex = base_ex()
    ex.decomposition[0] = DecompositionStep(
        id=1, question="q1", answer="United States", paragraph_support_idx=0)
    cands = generate_candidates(ex, ix)
    assert all(c.source != "entity_matched" for c in cands)
    assert all(c.paragraph.title != "UK" for c in cands)
