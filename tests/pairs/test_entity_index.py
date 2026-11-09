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
