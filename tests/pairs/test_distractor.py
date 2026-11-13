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

def test_no_external_source_returns_no_candidate():
    assert generate_candidates(base_ex(), EntityIndex()) == []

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
    assert len(cands) == 1
    assert cands[0].source == "entity_matched"
    assert cands[0].paragraph.title == "Oslo"

def test_duplicate_of_pool_paragraph_skipped():
    # An entity-matched paragraph that duplicates a target-pool paragraph adds
    # no distractor value: swapping it in would leave the pool unchanged.
    # Use a *supporting* pool paragraph so the fallback loop cannot supply it.
    ix = EntityIndex()
    ex = base_ex()
    dup = Paragraph(idx=0, title="Norway", text="Norway is named after the north. " * 2,
                    is_supporting=False)
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[dup])
    ix.add_example(other)
    cands = generate_candidates(ex, ix, max_candidates=1)
    assert all(c.source != "entity_matched" for c in cands)
    assert all(c.paragraph.text != dup.text for c in cands)


def test_same_title_different_text_is_kept():
    # Dedup is exact on (title, text): a same-title paragraph with different
    # text is a legitimately distinct candidate.
    ix = EntityIndex()
    ex = base_ex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Nissedal", text="Norway has fjords.",
                              is_supporting=False)])
    ix.add_example(other)
    cands = generate_candidates(ex, ix, max_candidates=2)
    assert any(c.paragraph.title == "Nissedal" and c.paragraph.text == "Norway has fjords."
               for c in cands)


def test_same_pool_fallback_duplicate_skipped():
    # The fallback loop needs the same guard: a pool paragraph duplicated at a
    # different idx must not be offered as a same-pool distractor.
    ex = base_ex()
    ex.paragraphs.append(Paragraph(idx=3, title="Filler", text="irrelevant",
                                   is_supporting=False))
    cands = generate_candidates(ex, EntityIndex())
    assert cands == []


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
    assert all(c.source == "external_fallback" for c in cands)


def test_external_fallback_is_distinct_from_target_and_other_candidates():
    ex = base_ex()
    other = base_ex()
    other.id = "external"
    other.paragraphs.append(Paragraph(3, "External", "Independent encyclopedic facts.", False))
    ix = EntityIndex()
    ix.add_example(ex)
    ix.add_example(other)
    candidates = generate_candidates(ex, ix)
    assert len(candidates) == 1 and candidates[0].source == "external_fallback"
    assert candidates[0].paragraph.title == "External"
