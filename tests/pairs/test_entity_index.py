from src.pairs.schema import Paragraph, DecompositionStep
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex

def mk(eid, title, text):
    return MusiqueExample(
        id=eid, question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q1", answer="a1", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title=title, text=text, is_supporting=False)])

def test_finds_entity_paragraphs_excluding_self():
    ix = EntityIndex()
    ix.add_example(mk("e1", "Norway", "Norway is a Nordic country."))
    ix.add_example(mk("e2", "Oslo", "The capital of Norway is Oslo."))
    hits = ix.find_paragraphs("Norway", exclude_example_ids={"e1"})
    assert len(hits) == 1 and "Oslo" == hits[0].title
    assert ix.find_paragraphs("Norway", exclude_example_ids={"e1", "e2"}) == []

def test_case_insensitive_token_match():
    ix = EntityIndex()
    ix.add_example(mk("e9", "X", "norway is called something in lowercase."))
    hits = ix.find_paragraphs("Norway", exclude_example_ids=set())
    assert len(hits) == 1

def test_no_substring_false_positive():
    ix = EntityIndex()
    ix.add_example(mk("e10", "X", "Norwegian ships sail far."))
    assert ix.find_paragraphs("Norway", exclude_example_ids=set()) == []


def test_multiword_lookup_intersects_tokens():
    # Multi-token entities resolve to paragraphs containing every token (the
    # index does not key multi-word strings directly).
    from src.pairs.distractor import _find_entity_paragraphs
    ix = EntityIndex()
    ix.add_example(mk("e1", "US", "The United States declared independence."))
    ix.add_example(mk("e2", "UK", "The United Kingdom is in Europe."))
    hits = _find_entity_paragraphs("United States", ix, set())
    assert [p.title for p in hits] == ["US"]


def test_external_paragraphs_track_example_membership():
    # Deduped external list: a paragraph is returned when at least one owning
    # example is not excluded, even if another owner is.
    ix = EntityIndex()
    shared = Paragraph(idx=0, title="Shared", text="Same text here.", is_supporting=False)
    ix.add_example(MusiqueExample(
        id="e1", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a",
                                         paragraph_support_idx=0)],
        paragraphs=[shared]))
    ix.add_example(MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a",
                                         paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Shared", text="Same text here.",
                              is_supporting=False)]))
    assert [p.title for p in ix.external_paragraphs({"e1"})] == ["Shared"]
    assert ix.external_paragraphs({"e1", "e2"}) == []
    # Supporting paragraphs never enter the external list.
    ix.add_example(mk("e3", "Support", "A supporting paragraph."))
    ix._paragraphs[-1][1].is_supporting = True
    assert all(p.title != "Support" for p in ix.external_paragraphs(set()))
