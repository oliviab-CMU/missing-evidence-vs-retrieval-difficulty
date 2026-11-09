import json
from src.pairs.schema import Pair, Twin, Paragraph, DecompositionStep
from src.pairs.audit import audit_pair, bm25_rank, bridge_question, gold_leak, JudgeClient

def make_pair(distractor_text="Norway has long winters.",
              distractor_title="Norway", distractor_idx=1):
    avail_para = Paragraph(idx=0, title="Nissedal", text="Nissedal is a valley in Norway.", is_supporting=True)
    bridge = Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True)
    distractor = Paragraph(idx=distractor_idx, title=distractor_title, text=distractor_text,
                           is_supporting=False)
    decomp = [
        DecompositionStep(id=1, question="Nissedal >> country", answer="Norway", paragraph_support_idx=0),
        DecompositionStep(id=2, question="The #1 was named for whom?", answer="north", paragraph_support_idx=1),
    ]
    q = "What is the country where Nissedal is located named after?"
    available = Twin(condition="available", question=q, answer="north", answer_aliases=["North"],
                     paragraphs=[avail_para, bridge], removed_paragraph_idx=None, distractor=None,
                     decomposition=decomp)
    missing = Twin(condition="missing", question=q, answer="north", answer_aliases=["North"],
                   paragraphs=[avail_para, distractor], removed_paragraph_idx=1,
                   distractor=distractor, decomposition=decomp)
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

def test_bridge_question_is_bridge_step():
    assert bridge_question(make_pair()) == "The #1 was named for whom?"

def test_gate3_ranks_against_bridge_query_not_full_question():
    # Distractor matches the BRIDGE query ("named for whom") but not the full
    # multi-hop question. It must pass gate3 on the bridge query.
    pair = make_pair(distractor_text="Historians ask who the region was named for.")
    rank = bm25_rank(pair)
    assert rank is not None and rank < 5
    verdicts = audit_pair(pair, FakeJudge())
    gate3 = [v for v in verdicts if v.gate == "gate3_distractor_retrievable"][0]
    assert gate3.passed is True
    assert "bm25_rank=" in gate3.reason and "top_k=5" in gate3.reason

def test_gate3_uses_top_k_parameter():
    pair = make_pair(distractor_text="Historians ask who the region was named for.")
    passed_tight = [v for v in audit_pair(pair, FakeJudge(), top_k=1)
                    if v.gate == "gate3_distractor_retrievable"][0]
    assert passed_tight.reason.endswith("top_k=1")
    assert passed_tight.passed == (bm25_rank(pair) < 1)

def test_gate3_rank_uses_identity_not_idx():
    # Distractor idx (7) is not its list position (1). Identity matching must find it.
    pair = make_pair(distractor_idx=7)
    assert bm25_rank(pair) is not None

def test_gate3_rejects_gold_leak_in_distractor():
    pair = make_pair(distractor_text="Nothing here about the NORTHERN regions.")
    assert gold_leak(pair) == "north"
    gate3 = [v for v in audit_pair(pair, FakeJudge())
             if v.gate == "gate3_distractor_retrievable"][0]
    assert gate3.passed is False
    assert "gold_leak" in gate3.reason

def test_gate3_rejects_gold_leak_in_distractor_title():
    pair = make_pair(distractor_title="North", distractor_text="Unrelated winters.")
    gate3 = [v for v in audit_pair(pair, FakeJudge())
             if v.gate == "gate3_distractor_retrievable"][0]
    assert gate3.passed is False and "gold_leak" in gate3.reason

def test_gold_leak_checks_aliases_case_insensitively():
    pair = make_pair(distractor_text="the region is NORTHern")
    pair.missing.answer = "south"
    pair.missing.answer_aliases = ["North", "N"]
    assert gold_leak(pair) == "North"

def test_gate3_no_leak_for_clean_distractor():
    assert gold_leak(make_pair()) is None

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


def _judge_with_gate1(raw):
    class ProseJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_1" in system:
                return raw
            return super().complete(system, user)
    return ProseJudge()


def test_gate_fails_gracefully_on_prose_judge_output():
    # L3: unparseable judge output fails the gate (no crash) with judge_raw kept.
    verdicts = audit_pair(make_pair(), _judge_with_gate1("Sure, this looks derivable to me!"))
    gate1 = verdicts[0]
    assert gate1.gate == "gate1_available_answerable"
    assert gate1.passed is False
    assert gate1.judge_raw == "Sure, this looks derivable to me!"
    assert "not valid JSON" in gate1.reason


def test_gate_fails_gracefully_on_empty_judge_output():
    verdicts = audit_pair(make_pair(), _judge_with_gate1("   "))
    assert verdicts[0].passed is False and "empty" in verdicts[0].reason


def test_gate_fails_gracefully_on_none_judge_output():
    verdicts = audit_pair(make_pair(), _judge_with_gate1(None))
    assert verdicts[0].passed is False and verdicts[0].judge_raw == ""


def test_gate_parses_json_wrapped_in_prose():
    verdicts = audit_pair(
        make_pair(),
        _judge_with_gate1('Here you go: {"derivable": true, "answer": "north"} — done.'))
    assert verdicts[0].passed is True


def test_gate_rejects_non_object_json():
    verdicts = audit_pair(make_pair(), _judge_with_gate1("[true]"))
    assert verdicts[0].passed is False and "not a JSON object" in verdicts[0].reason

