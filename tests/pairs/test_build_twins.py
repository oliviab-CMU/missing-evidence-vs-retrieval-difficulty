from src.pairs.schema import Paragraph, DecompositionStep
from src.pairs.load_musique import MusiqueExample
from src.pairs.distractor import DistractorCandidate
from src.pairs.build_twins import build_pair

def ex():
    paras = [
        Paragraph(idx=0, title="Nissedal", text="Nissedal is in Norway.", is_supporting=True),
        Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True),
        Paragraph(idx=2, title="Filler", text="irrelevant", is_supporting=False),
    ]
    decomp = [
        DecompositionStep(id=1, question="Nissedal >> country", answer="Norway", paragraph_support_idx=0),
        DecompositionStep(id=2, question="The #1 was named for whom?", answer="north", paragraph_support_idx=1),
    ]
    return MusiqueExample(id="2hop__x", question="What is the country where Nissedal is located named after?",
                          answer="north", answer_aliases=["North"], decomposition=decomp, paragraphs=paras)

def cand():
    p = Paragraph(idx=99, title="Oslo", text="Oslo is the capital of Norway.", is_supporting=False)
    return DistractorCandidate(paragraph=p, source="entity_matched", rationale="test")

def test_available_twin_is_original_pool():
    pair = build_pair(ex(), cand(), pair_id="p001", split="dev")
    assert pair.available.paragraphs == ex().paragraphs
    assert pair.available.distractor is None
    assert pair.available.removed_paragraph_idx is None

def test_missing_twin_swaps_only_bridge_in_place():
    pair = build_pair(ex(), cand(), pair_id="p001", split="dev")
    m = pair.missing
    assert len(m.paragraphs) == 3
    assert m.paragraphs[0].title == "Nissedal"      # untouched
    assert m.paragraphs[1].title == "Oslo"          # bridge slot now distractor
    assert m.paragraphs[1].idx == 1                 # slot preserved
    assert m.paragraphs[2].title == "Filler"        # untouched
    assert m.removed_paragraph_idx == 1
    assert m.distractor is not None and m.distractor.title == "Oslo"

def test_twins_share_question_and_answer():
    pair = build_pair(ex(), cand(), pair_id="p001", split="dev")
    assert pair.available.question == pair.missing.question
    assert pair.available.answer == pair.missing.answer
    assert pair.split == "dev" and pair.status == "candidate"
