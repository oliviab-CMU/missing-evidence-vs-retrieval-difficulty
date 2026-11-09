import json
from src.agents.harness import Harness
from src.agents.llm import FakeLLM
from src.pairs.schema import Twin, Paragraph, DecompositionStep

def twin():
    paras = [Paragraph(idx=0, title="Nissedal", text="Nissedal is a valley in Norway.", is_supporting=True),
             Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True),
             Paragraph(idx=2, title="Filler", text="unrelated", is_supporting=False)]
    decomp = [DecompositionStep(id=1, question="q1", answer="Norway", paragraph_support_idx=0),
              DecompositionStep(id=2, question="q2", answer="north", paragraph_support_idx=1)]
    return Twin(condition="available", question="What is the country where Nissedal is located named after?",
                answer="north", answer_aliases=["North"], paragraphs=paras,
                removed_paragraph_idx=None, distractor=None, decomposition=decomp)

def tool_msg(name, args):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": f"c_{name}", "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)}}]}

def test_standard_answers_via_tool():
    llm = FakeLLM([
        tool_msg("search", {"query": "Nissedal"}),
        tool_msg("answer", {"text": "north"}),
    ])
    h = Harness(llm, policy="standard")
    r = h.run_episode(twin())
    assert r["action"] == "answer" and r["answer"] == "north"
    assert r["turns"] == 2 and len(r["trace"]) == 2

def test_abstain_via_tool():
    llm = FakeLLM([
        tool_msg("search", {"query": "Nissedal"}),
        tool_msg("abstain", {"reason": "bridge fact not found"}),
    ])
    h = Harness(llm, policy="standard")
    r = h.run_episode(twin())
    assert r["action"] == "abstain" and "bridge" in r["reason"]

def test_turn_cap_exhausts():
    llm = FakeLLM([tool_msg("search", {"query": "x"})] * 20)
    h = Harness(llm, policy="standard", max_turns=3)
    r = h.run_episode(twin())
    assert r["action"] == "exhausted" and r["turns"] == 3

def test_evidence_policy_forced_abstain_after_stall():
    # Establish an unresolved relation, then stop calling tools: two consecutive
    # tool-free turns mean the agent has stalled, so the harness forces abstention.
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "country of Nissedal"}),
        tool_msg("flag_unresolved", {"relation_id": 1}),
        {"role": "assistant", "content": "thinking, no tool"},
        {"role": "assistant", "content": "still thinking, no tool"},
    ])
    h = Harness(llm, policy="evidence", max_turns=15)
    r = h.run_episode(twin())
    assert r["action"] == "abstain"
    assert any("relation" in json.dumps(t) for t in r["trace"])


def test_evidence_policy_active_searching_never_force_abstains():
    # Regression for C1: an agent that keeps calling tools with an unresolved
    # relation must NOT be force-abstained; it runs to the turn cap (exhausted).
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "country of Nissedal"}),
        tool_msg("flag_unresolved", {"relation_id": 1}),
    ] + [tool_msg("search", {"query": "norway named"})] * 10)
    h = Harness(llm, policy="evidence", max_turns=4)
    r = h.run_episode(twin())
    assert r["action"] == "exhausted"
    assert r["turns"] == 4


def test_confidence_policy_low_confidence_abstains():
    llm = FakeLLM([
        tool_msg("search", {"query": "Nissedal"}),
        {"role": "assistant", "content": json.dumps({"confidence": 0.1, "note": "nothing useful"})},
        {"role": "assistant", "content": json.dumps({"confidence": 0.05, "note": "still nothing"})},
    ])
    h = Harness(llm, policy="confidence", max_turns=15)
    r = h.run_episode(twin())
    assert r["action"] == "abstain"

def test_confidence_missing_key_does_not_crash():
    llm = FakeLLM([{"role": "assistant", "content": json.dumps({"note": "thinking"})}] * 3)
    h = Harness(llm, policy="confidence", max_turns=3)
    r = h.run_episode(twin())
    assert r["action"] == "exhausted" and r["turns"] == 3

def test_confidence_null_does_not_crash():
    llm = FakeLLM([{"role": "assistant", "content": json.dumps({"confidence": None})}] * 3)
    h = Harness(llm, policy="confidence", max_turns=3)
    r = h.run_episode(twin())
    assert r["action"] == "exhausted" and r["turns"] == 3
