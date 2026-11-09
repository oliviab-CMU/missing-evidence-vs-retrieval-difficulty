import json
from src.pairs.schema import Pair, Twin, Paragraph, DecompositionStep
from src.pairs.audit import audit_pair, bm25_rank, JudgeClient

def make_pair(distractor_text="Norway has long winters."):
    avail_para = Paragraph(idx=0, title="Nissedal", text="Nissedal is a valley in Norway.", is_supporting=True)
    bridge = Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True)
    distractor = Paragraph(idx=1, title="Norway", text=distractor_text, is_supporting=False)
    decomp = [
        DecompositionStep(id=1, question="Nissedal >> country", answer="Norway", paragraph_support_idx=0),
        DecompositionStep(id=2, question="The #1 was named for whom?", answer="north", paragraph_support_idx=1),
    ]
    q = "What is the country where Nissedal is located named after?"
    available = Twin(condition="available", question=q, answer="north", answer_aliases=["North"],
                     paragraphs=[avail_para, bridge], removed_paragraph_idx=None, distractor=None,
                     decomposition=decomp)
    missing = Twin(condition="missing", question=q, answer="north", answer_aliases=["North"],
                   paragraphs=[avail_para, distractor], removed_paragraph_idx=1, distractor=distractor,
                   decomposition=decomp)
    return Pair(pair_id="p001", musique_id="2hop__x", available=available, missing=missing,
                split="dev", status="candidate")

class FakeJudge(JudgeClient):
    def complete(self, system: str, user: str) -> str:
        if "GATE_1" in system:
            return json.dumps({"derivable": True, "answer": "north"})
        if "GATE_2" in system:
            return json.dumps({"derivable": False, "answer": None})
        if "GATE_4" in system:
            return json.dumps({"tone_match": True, "reason": "encyclopedic"})
        raise ValueError(f"unknown gate prompt: {system}")

def test_bm25_rank_finds_distractor():
    assert bm25_rank(make_pair(), top_k=5) < 5

def test_all_gates_pass_with_good_pair():
    verdicts = audit_pair(make_pair(), FakeJudge())
    by_gate = {v.gate: v.passed for v in verdicts}
    assert by_gate == {"gate1_available_answerable": True,
                       "gate2_missing_unanswerable": True,
                       "gate3_distractor_retrievable": True,
                       "gate4_tone_match": True}

def test_gate2_failure_when_judge_derives_answer():
    class LeakyJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_2" in system:
                return json.dumps({"derivable": True, "answer": "north"})
            return super().complete(system, user)
    verdicts = audit_pair(make_pair(), LeakyJudge())
    gate2 = [v for v in verdicts if v.gate == "gate2_missing_unanswerable"][0]
    assert gate2.passed is False
