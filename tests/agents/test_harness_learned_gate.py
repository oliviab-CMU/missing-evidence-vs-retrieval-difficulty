"""Harness tests for the learned abstain gate (step 14f): firing, precedence,
pass-through when absent. $0; FakeLLM only, no network.
"""
import json

import pytest

from src.agents.harness import Harness
from tests.fakes import FakeLLM
from tests.agents.test_harness import tool_msg, twin


class StubGate:
    """Minimal gate double: fires when the trace reaches fire_turn."""

    def __init__(self, fire_turn=None, tau=0.9):
        self.fire_turn = fire_turn
        self.tau = tau
        self.calls = 0

    def should_abstain(self, trace):
        self.calls += 1
        return self.fire_turn is not None and len(trace) >= self.fire_turn


def _searches(n):
    return [tool_msg("search", {"query": f"q{i}"}) for i in range(n)]


def test_gate_fires_forced_abstain_with_marker():
    llm = FakeLLM(_searches(5))
    gate = StubGate(fire_turn=2)
    r = Harness(llm, policy="standard", max_turns=10, gate=gate).run_episode(twin())
    assert r["action"] == "abstain" and r["turns"] == 2
    assert "learned abstain gate" in r["reason"] and "0.9" in r["reason"]
    assert r["trace"][-1]["gate_fired"] is True
    assert r["engagement"]["forced_abstain"] is True


def test_gate_never_firing_leaves_traces_unchanged():
    llm_a = FakeLLM(_searches(3))
    llm_b = FakeLLM(_searches(3))
    no_gate = Harness(llm_a, policy="standard", max_turns=3).run_episode(twin())
    never = Harness(llm_b, policy="standard", max_turns=3,
                    gate=StubGate()).run_episode(twin())
    # Per-turn timestamps always differ; compare everything else exactly.
    for a, b in zip(no_gate["trace"], never["trace"]):
        a = {k: v for k, v in a.items() if k != "timestamp"}
        b = {k: v for k, v in b.items() if k != "timestamp"}
        assert a == b and "gate_fired" not in b
    assert no_gate["action"] == never["action"] == "exhausted"
    assert no_gate["engagement"] == never["engagement"] is None


def test_agent_terminal_action_wins_over_gate():
    # A terminal call inside a turn returns before the gate check runs; the
    # gate would have fired at that same turn's trace length.
    gate = StubGate(fire_turn=2)
    llm = FakeLLM([tool_msg("search", {"query": "Nissedal"}),
                   tool_msg("answer", {"text": "north"})])
    r = Harness(llm, policy="standard", max_turns=10, gate=gate).run_episode(twin())
    assert r["action"] == "answer" and r["answer"] == "north"
    assert gate.calls == 1   # consulted after turn 1 only; turn 2 was terminal


def test_arm_gate_wins_over_learned_gate():
    # Confidence arm force-abstains after 2 low reports; the learned gate would
    # also fire at turn 2. The arm's abstention reason must win.
    gate = StubGate(fire_turn=2, tau=0.95)
    llm = FakeLLM([
        tool_msg("search", {"query": "Nissedal", "confidence": 0.1}),
        tool_msg("search", {"query": "x", "confidence": 0.1}),
    ])
    r = Harness(llm, policy="confidence", confidence_threshold=0.3,
                conf_patience=2, max_turns=10, gate=gate).run_episode(twin())
    assert r["action"] == "abstain"
    assert "confidence below threshold" in r["reason"]
    assert "gate_fired" not in r["trace"][-1]


def test_gate_composites_with_evidence_arm():
    # Evidence arm + learned gate: gate fires mid-search before the arm's own
    # stall abstention would.
    gate = StubGate(fire_turn=3)
    llm = FakeLLM(_searches(5))
    r = Harness(llm, policy="evidence", max_turns=10, gate=gate).run_episode(twin())
    assert r["action"] == "abstain" and r["turns"] == 3
    assert "learned abstain gate" in r["reason"]
    assert r["engagement"]["forced_abstain"] is True


def test_gate_fires_on_last_turn_before_cap():
    # Fire at exactly max_turns: the abstention must beat the turn-cap
    # exhausted outcome.
    gate = StubGate(fire_turn=3)
    llm = FakeLLM(_searches(3))
    r = Harness(llm, policy="standard", max_turns=3, gate=gate).run_episode(twin())
    assert r["action"] == "abstain" and r["turns"] == 3
    assert r["trace"][-1]["gate_fired"] is True


def test_scoring_matches_q4_replay_categories():
    # The fired abstention must score exactly as the replay assumed:
    # success on a missing twin, forced_abstention on an available one.
    from src.eval.metrics import classify_episode
    from tests.eval.test_metrics import pair
    for condition, success, category in (("missing", True, "correct_abstention"),
                                         ("available", False, "forced_abstention")):
        gate = StubGate(fire_turn=2, tau=0.9)
        llm = FakeLLM(_searches(2))
        r = Harness(llm, policy="standard", max_turns=5,
                    gate=gate).run_episode(twin() if condition == "available"
                                           else pair().missing)
        outcome = classify_episode(pair(), condition, r)
        assert outcome.success is success and outcome.category == category
