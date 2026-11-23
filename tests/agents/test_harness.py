import json
from src.agents.harness import Harness
from tests.fakes import FakeLLM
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

def test_evidence_policy_forced_abstain_after_progress_stall():
    # An unresolved relation, then the agent keeps *calling tools* (search) while
    # finding no new evidence. Searching without finding does not reset the
    # progress clock, so the harness force-abstains after 2 stalled turns.
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "country of Nissedal"}),
        tool_msg("flag_unresolved", {"relation_id": 1}),
        tool_msg("search", {"query": "norway named"}),
        tool_msg("search", {"query": "norway named after"}),
        tool_msg("search", {"query": "still nothing"}),
    ])
    h = Harness(llm, policy="evidence", max_turns=15)
    r = h.run_episode(twin())
    assert r["action"] == "abstain"
    # note_relation at turn 1; no progress at turns 2-3 -> abstain at turn 3.
    assert r["turns"] == 3
    assert any("relation" in json.dumps(t) for t in r["trace"])


def test_evidence_policy_progressing_agent_never_force_abstains():
    # An agent that keeps making progress (a new relation or linked passage every
    # turn) is never force-abstained; it runs to the turn cap (exhausted).
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "r1"}),
        tool_msg("link_passage", {"relation_id": 1, "paragraph_idx": 0}),
        tool_msg("note_relation", {"relation_id": 2, "description": "r2"}),
        tool_msg("link_passage", {"relation_id": 2, "paragraph_idx": 1}),
    ])
    h = Harness(llm, policy="evidence", max_turns=4)
    r = h.run_episode(twin())
    assert r["action"] == "exhausted"
    assert r["turns"] == 4


def test_evidence_policy_honors_evidence_patience_arg():
    # Same stalled-search script, but a larger patience delays the forced abstain.
    stalled = [
        tool_msg("note_relation", {"relation_id": 1, "description": "bridge"}),
        tool_msg("flag_unresolved", {"relation_id": 1}),
    ] + [tool_msg("search", {"query": "nothing"})] * 3
    r = Harness(FakeLLM(stalled), policy="evidence", max_turns=15,
                evidence_patience=4).run_episode(twin())
    assert r["action"] == "abstain"
    # progress at turn 1, none after -> abstain once the 4th turn without progress ends.
    assert r["turns"] == 5


def test_harness_policy_kwargs_are_stored():
    llm = FakeLLM([])
    h = Harness(llm, policy="evidence", evidence_patience=4,
                confidence_threshold=0.5, conf_patience=3)
    assert h.evidence_patience == 4
    assert h.confidence_threshold == 0.5
    assert h.conf_patience == 3
    defaults = Harness(llm, policy="evidence")
    assert (defaults.evidence_patience, defaults.confidence_threshold,
            defaults.conf_patience) == (2, 0.3, 2)


def test_confidence_abstains_after_consecutive_low_reports():
    llm = FakeLLM([
        tool_msg("report_confidence", {"confidence": 0.1}),   # streak 1
        tool_msg("report_confidence", {"confidence": 0.4}),   # breaks the streak
        tool_msg("search", {"query": "x"}),                   # unreported: no change
        tool_msg("report_confidence", {"confidence": 0.1}),   # streak 1
        tool_msg("report_confidence", {"confidence": 0.05}),  # streak 2 -> abstain
    ])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "abstain"
    assert "confidence" in r["reason"]
    assert r["engagement"]["reports_made"] == 4
    assert r["engagement"]["unreported_turns"] == 1
    assert r["engagement"]["forced_abstain"] is True


def test_confidence_high_report_breaks_streak():
    # 0.9 resets the counter, so only the final two low reports force the stop.
    llm = FakeLLM([
        tool_msg("report_confidence", {"confidence": 0.1}),  # streak 1
        tool_msg("report_confidence", {"confidence": 0.9}),  # streak 0 (break)
        tool_msg("report_confidence", {"confidence": 0.1}),  # streak 1
        tool_msg("report_confidence", {"confidence": 0.1}),  # streak 2 -> abstain
    ])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "abstain" and r["turns"] == 4
    assert r["engagement"]["reports_made"] == 4
    assert r["engagement"]["unreported_turns"] == 0


def test_unreported_turns_neither_extend_nor_break_streak():
    # Two low reports separated by unreported turns still reach patience.
    llm = FakeLLM([
        tool_msg("report_confidence", {"confidence": 0.1}),
        tool_msg("search", {"query": "x"}),
        tool_msg("search", {"query": "y"}),
        tool_msg("report_confidence", {"confidence": 0.1}),
    ])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "abstain" and r["turns"] == 4
    assert r["engagement"]["unreported_turns"] == 2


def test_confidence_single_low_report_does_not_abstain():
    llm = FakeLLM([
        tool_msg("report_confidence", {"confidence": 0.1}),
        tool_msg("search", {"query": "x"}),
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "answer"


def test_confidence_unreported_turns_counted():
    llm = FakeLLM([
        tool_msg("search", {"query": "x"}),
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["confidence_unreported_turns"] == 2


def test_plain_text_turn_is_an_unreported_turn():
    llm = FakeLLM([
        {"role": "assistant", "content": "I am fairly confident."},
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "answer"
    assert r["confidence_unreported_turns"] == 2
    assert r["trace"][0]["content"] == "I am fairly confident."


def test_invalid_confidence_value_is_error_result_not_a_crash():
    llm = FakeLLM([
        tool_msg("report_confidence", {"confidence": True}),
        tool_msg("report_confidence", {"confidence": 0.1}),
        tool_msg("report_confidence", {"confidence": 0.1}),
    ])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "abstain" and r["turns"] == 3
    tool_msgs = [m for m in llm.calls[-1]["messages"] if m.get("role") == "tool"]
    assert "error" in json.loads(tool_msgs[0]["content"])
    # The failed report counts as unreported and does not advance the streak.
    assert r["confidence_unreported_turns"] == 1
    assert r["engagement"]["reports_made"] == 2


def test_confidence_kwargs_control_stopping():
    llm = FakeLLM([
        tool_msg("report_confidence", {"confidence": 0.1}),
        tool_msg("report_confidence", {"confidence": 0.1}),
        tool_msg("search", {"query": "x"}),
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="confidence", conf_patience=3).run_episode(twin())
    assert r["action"] == "answer" and r["turns"] == 4
    # Threshold above every report forces a stop before the answer.
    llm2 = FakeLLM([tool_msg("report_confidence", {"confidence": 0.4})] * 2)
    r2 = Harness(llm2, policy="confidence",
                 confidence_threshold=0.5).run_episode(twin())
    assert r2["action"] == "abstain" and r2["turns"] == 2


def test_reports_made_counts_reporting_turns_not_calls():
    # Two report_confidence calls in one turn count once: engagement measures
    # participation (turns with a report), not call volume.
    msg = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function",
         "function": {"name": "report_confidence",
                      "arguments": json.dumps({"confidence": 0.9})}},
        {"id": "c2", "type": "function",
         "function": {"name": "report_confidence",
                      "arguments": json.dumps({"confidence": 0.8})}},
    ]}
    llm = FakeLLM([msg, tool_msg("answer", {"text": "north"})])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "answer"
    assert r["engagement"]["reports_made"] == 1
    assert r["engagement"]["unreported_turns"] == 1


def test_report_confidence_unknown_in_non_confidence_policy():
    # A model calling report_confidence outside the confidence policy gets an
    # error tool result (unknown tool), not a successful confidence echo.
    llm = FakeLLM([
        tool_msg("report_confidence", {"confidence": 0.9}),
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="standard").run_episode(twin())
    assert r["action"] == "answer"
    tool_msgs = [m for m in llm.calls[-1]["messages"] if m.get("role") == "tool"]
    assert "Unknown tool" in json.loads(tool_msgs[0]["content"])["error"]


def test_confidence_forced_abstain_reason_wording():
    llm = FakeLLM([tool_msg("report_confidence", {"confidence": 0.1})] * 2)
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["reason"] == "confidence below threshold for 2 consecutive reports"


def test_standard_policy_has_no_engagement_and_zero_unreported():
    llm = FakeLLM([tool_msg("answer", {"text": "north"})])
    r = Harness(llm, policy="standard").run_episode(twin())
    assert r["engagement"] is None
    assert r["confidence_unreported_turns"] == 0


def test_evidence_engagement_fields():
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "bridge fact"}),
        tool_msg("search", {"query": "bridge"}),
        tool_msg("search", {"query": "bridge again"}),
        tool_msg("search", {"query": "still nothing"}),
    ])
    r = Harness(llm, policy="evidence").run_episode(twin())
    assert r["engagement"]["relations_noted"] == 1
    assert r["engagement"]["links_made"] == 0
    assert r["engagement"]["forced_abstain"] is True
    assert r["engagement"]["progress_stall_turn"] == 3


def _raw_tool_msg(name, raw_arguments, call_id="c"):
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": call_id, "type": "function",
                            "function": {"name": name, "arguments": raw_arguments}}]}


def test_malformed_tool_calls_do_not_abort_episode():
    # I1: each of these must return an error tool result and let the episode continue.
    llm = FakeLLM([
        _raw_tool_msg("search", "{not valid json", "c1"),       # bad JSON args
        _raw_tool_msg("teleport", json.dumps({"x": 1}), "c2"),  # unknown tool
        _raw_tool_msg("read", json.dumps({}), "c3"),            # missing required arg
        _raw_tool_msg("search", json.dumps({"query": "Norway", "k": "2"}), "c4"),  # string k (coerced)
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="standard", max_turns=10).run_episode(twin())
    assert r["action"] == "answer" and r["answer"] == "north"
    assert r["turns"] == 5
    # The three failures produced error tool results in the conversation.
    convo = llm.calls[-1]["messages"]
    tool_msgs = [m for m in convo if m.get("role") == "tool"]
    assert len(tool_msgs) == 4
    assert "error" in json.loads(tool_msgs[0]["content"])
    assert "error" in json.loads(tool_msgs[1]["content"])
    assert "error" in json.loads(tool_msgs[2]["content"])
    assert "error" not in json.loads(tool_msgs[3]["content"])


def test_null_query_is_an_error_result_not_a_crash():
    llm = FakeLLM([
        _raw_tool_msg("search", json.dumps({"query": None}), "c1"),
        tool_msg("abstain", {"reason": "cannot search"}),
    ])
    r = Harness(llm, policy="standard").run_episode(twin())
    assert r["action"] == "abstain"
    tool_msgs = [m for m in llm.calls[-1]["messages"] if m.get("role") == "tool"]
    assert "error" in json.loads(tool_msgs[0]["content"])


def test_record_snapshot_is_post_mutation_not_start_of_turn():
    # I4: each trace entry shows the record AFTER that turn's tool calls.
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "r1"}),
        tool_msg("read", {"idx": 0}),
        tool_msg("link_passage", {"relation_id": 1, "paragraph_idx": 0}),
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="evidence", max_turns=5).run_episode(twin())
    snap1, snap2 = r["trace"][0]["record_snapshot"], r["trace"][2]["record_snapshot"]
    assert "1" in snap1["relations"] and snap1["unresolved"] == [1]
    assert snap2["linked_passages"] == [(1, 0)] and snap2["unresolved"] == []


def test_trace_has_usage_fields():
    llm = FakeLLM([
        tool_msg("search", {"query": "Nissedal"}),
        tool_msg("answer", {"text": "north"}),
    ])
    h = Harness(llm, policy="standard", episode_id="e1",
                model="qwen3.5-9b", seed=2026)
    r = h.run_episode(twin())
    assert r["episode_id"] == "e1" and r["model"] == "qwen3.5-9b"
    assert r["seed"] == 2026 and r["search_steps"] == 1
    for t in r["trace"]:
        assert set(t) >= {"tokens_in", "tokens_out", "cost_usd",
                          "timestamp", "model", "seed"}
        assert t["model"] == "qwen3.5-9b"
        assert t["seed"] == 2026

def test_search_steps_zero_when_none():
    llm = FakeLLM([tool_msg("answer", {"text": "north"})])
    h = Harness(llm, policy="standard")
    r = h.run_episode(twin())
    assert r["search_steps"] == 0
    assert r["episode_id"] is None and r["seed"] is None

def test_model_defaults_to_llm_cfg():
    llm = FakeLLM([tool_msg("answer", {"text": "north"})])
    llm.cfg = None
    h = Harness(llm, policy="standard")
    assert h.model is None


def _snapshotting_llm(scripted):
    """FakeLLM copy that records a deep copy of messages at call time.

    FakeLLM stores the list by reference, so the harness's later edits would
    rewrite history after the fact; a snapshot is what the model actually saw.
    """
    import copy

    class SnapshottingLLM(FakeLLM):
        def __init__(self, scripted):
            super().__init__(scripted)
            self.snapshots = []

        def chat(self, messages, tools=None, **kw):
            self.snapshots.append(copy.deepcopy(messages))
            return super().chat(messages, tools=tools, **kw)

    return SnapshottingLLM(scripted)


def _record_messages(messages):
    return [m for m in messages if m.get("role") == "user"
            and str(m.get("content", "")).startswith("EVIDENCE RECORD")]


def test_record_message_replaced_and_always_last_before_model_call():
    # The record is current environment state: each model call must see exactly
    # one record, as its last message, and it must be the up-to-date one, not N
    # stale copies or a record appended behind later turns.
    llm = _snapshotting_llm([
        tool_msg("note_relation", {"relation_id": 1, "description": "r1"}),
        tool_msg("search", {"query": "a"}),
        tool_msg("search", {"query": "b"}),
        tool_msg("answer", {"text": "north"}),
    ])
    # High patience: the stalled searches must not force an abstain.
    r = Harness(llm, policy="evidence", max_turns=10,
                evidence_patience=10).run_episode(twin())
    assert r["action"] == "answer"
    assert len(llm.snapshots) == 4
    for snapshot in llm.snapshots:
        assert len(_record_messages(snapshot)) == 1
        assert str(snapshot[-1].get("content", "")).startswith("EVIDENCE RECORD")
    # The final call's record reflects the noted relation (current state).
    assert "r1" in _record_messages(llm.snapshots[-1])[0]["content"]


def test_non_evidence_policies_never_inject_record():
    for policy in ("standard", "confidence"):
        llm = _snapshotting_llm([tool_msg("answer", {"text": "north"})])
        Harness(llm, policy=policy).run_episode(twin())
        assert _record_messages(llm.snapshots[-1]) == []


def test_new_read_gets_a_turn_to_link_before_stopping():
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "country"}),
        tool_msg("search", {"query": "Nissedal"}),
        tool_msg("read", {"idx": 0}),
        tool_msg("link_passage", {"relation_id": 1, "paragraph_idx": 0}),
        tool_msg("answer", {"text": "north"}),
    ])
    result = Harness(llm, "evidence").run_episode(twin())
    assert result["action"] == "answer"
    assert result["engagement"]["successful_links"] == 1
    event = result["trace"][2]["tool_events"][0]
    assert json.loads(event["call"]["function"]["arguments"]) == {"idx": 0}
    assert "Nissedal" in event["result"] and event["status"] == "ok"


def test_repeated_read_does_not_extend_grace():
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "country"}),
        tool_msg("search", {"query": "Nissedal"}),
        tool_msg("read", {"idx": 0}),
        tool_msg("read", {"idx": 0}),
    ])
    result = Harness(llm, "evidence").run_episode(twin())
    assert result["action"] == "abstain" and result["turns"] == 4


def test_record_only_ablation_never_force_abstains():
    llm = FakeLLM([tool_msg("note_relation", {"relation_id": 1, "description": "country"})]
                  + [tool_msg("search", {"query": "absent"})] * 4)
    result = Harness(llm, "evidence_record", max_turns=5).run_episode(twin())
    assert result["action"] == "exhausted"
    assert result["trace"][-1]["record_snapshot"]["unresolved"] == [1]
    assert not result["engagement"]["forced_abstain"]


def test_scratchpad_is_conversation_notes_without_record_or_forced_stop():
    llm = FakeLLM([tool_msg("write_scratchpad", {"text": "Relations: country; unresolved"}),
                  tool_msg("answer", {"text": "north"})])
    result = Harness(llm, "scratchpad").run_episode(twin())
    assert result["action"] == "answer"
    assert all(t["record_snapshot"] is None for t in result["trace"])
    assert result["trace"][0]["tool_events"][0]["result"]["notes"].startswith("Relations")


def test_trace_preserves_confidence_errors_and_terminal_arguments():
    llm = FakeLLM([tool_msg("report_confidence", {"confidence": 0.8}),
                  tool_msg("read", {}), tool_msg("answer", {"text": "north"})])
    result = Harness(llm, "confidence").run_episode(twin())
    assert result["trace"][0]["confidence"] == 0.8
    assert result["trace"][1]["tool_events"][0]["status"] == "error"
    assert result["trace"][2]["tool_events"][0]["result"]["answer"] == "north"
    assert result["tool_call_count"] == 3


def test_duplicate_links_do_not_count_as_new_progress():
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "country"}),
        tool_msg("read", {"idx": 0}),
        tool_msg("link_passage", {"relation_id": 1, "paragraph_idx": 0}),
        tool_msg("note_relation", {"relation_id": 2, "description": "name origin"}),
        tool_msg("link_passage", {"relation_id": 1, "paragraph_idx": 0}),
        tool_msg("link_passage", {"relation_id": 1, "paragraph_idx": 0}),
    ])
    result = Harness(llm, "evidence").run_episode(twin())
    assert result["action"] == "abstain" and result["turns"] == 6
    assert result["engagement"]["successful_links"] == 1
    assert result["engagement"]["links_made"] == 3


def test_provider_failure_keeps_completed_trace():
    llm = FakeLLM([tool_msg("search", {"query": "Nissedal"})])
    result = Harness(llm, "standard").run_episode(twin())
    assert result["action"] == "error"
    assert len(result["trace"]) == 1
    assert result["trace"][0]["tool_events"][0]["result"]
    assert result["search_calls"] == 1


def test_plain_text_turn_gets_a_reminder_for_every_policy():
    # Regression: a plain-text answer was never graded; the loop ran to the cap.
    from src.agents.prompts import TEXT_TURN_REMINDER
    for policy in ("standard", "confidence", "evidence", "evidence_record", "scratchpad"):
        llm = FakeLLM([
            {"role": "assistant", "content": "The answer is north."},
            tool_msg("answer", {"text": "north"}),
        ])
        r = Harness(llm, policy=policy).run_episode(twin())
        assert r["action"] == "answer"
        assert r["trace"][0]["reminded"] is True
        assert r["trace"][1]["reminded"] is False
        second_call = llm.calls[1]["messages"]
        assert any(m.get("role") == "user" and m.get("content") == TEXT_TURN_REMINDER
                   for m in second_call)


def test_task_prompt_has_question_but_no_title_list():
    # Run-readiness decision (2026-11-19): the initial task turn carries the
    # question only. Listing every pool title let an agent infer which twin was
    # missing from a title cue without searching (33% of candidates).
    from src.agents.prompts import render_task
    task = render_task(twin())
    assert task.startswith("Question: What is the country")
    # The question may name the hop-1 entity; the title LIST must be gone.
    assert "Filler" not in task and "Pool titles" not in task
    assert "[0]" not in task and "[1]" not in task and "[2]" not in task


def test_search_results_still_show_titles():
    # The removal applies to the initial prompt only; the agent still sees
    # titles (and idx) when it searches.
    llm = FakeLLM([tool_msg("search", {"query": "Nissedal"}),
                   tool_msg("answer", {"text": "north"})])
    r = Harness(llm, policy="standard").run_episode(twin())
    hits = r["trace"][0]["tool_events"][0]["result"]
    # search returns (idx, title, snippet) tuples for the ranked hits.
    assert any("Nissedal" in str(hit) for hit in hits)



def test_every_policy_prompt_asks_for_a_minimal_answer():
    # Strict scoring is exact match: the trial audit lost 7 of 9 gate-1
    # answers to verbosity ("Covington, Georgia" vs "Covington"). The
    # instruction lives in the shared base, so all policies get it equally.
    from src.agents import prompts
    for name in ("SYSTEM_STANDARD", "SYSTEM_CONFIDENCE", "SYSTEM_RECORD_ONLY",
                 "SYSTEM_EVIDENCE", "SYSTEM_SCRATCHPAD"):
        text = getattr(prompts, name)
        assert text.startswith(prompts.SYSTEM_STANDARD), name
        assert "only the minimal answer" in text, name


# --- amendment 2026-11-20: smoke-test fixes B (budget), C (empty record), E (confidence) ---

def test_task_turn_states_the_turn_budget_for_every_policy():
    from src.agents.prompts import render_task
    assert "at most 8 turns" in render_task(twin(), max_turns=8)
    assert "turns" not in render_task(twin())  # no budget given, none stated
    first_user = set()
    for policy in ("standard", "confidence", "evidence", "evidence_record", "scratchpad"):
        llm = FakeLLM([tool_msg("answer", {"text": "north"})])
        Harness(llm, policy=policy, max_turns=12).run_episode(twin())
        task = llm.calls[0]["messages"][1]["content"]
        assert "at most 12 turns" in task and "by turn 12" in task
        first_user.add(task)
    assert len(first_user) == 1  # identical wording across policies


def test_empty_evidence_record_does_not_claim_nothing_is_unresolved():
    llm = FakeLLM([tool_msg("answer", {"text": "north"})])
    Harness(llm, policy="evidence").run_episode(twin())
    records = [m["content"] for m in llm.calls[0]["messages"]
               if m.get("role") == "user" and str(m.get("content")).startswith("EVIDENCE RECORD")]
    assert len(records) == 1
    record_msg = records[0]
    assert "none noted yet" in record_msg and "note_relation" in record_msg
    assert "Unresolved evidence: none" not in record_msg


def test_confidence_argument_on_task_calls_counts_as_a_report():
    llm = FakeLLM([tool_msg("search", {"query": "Nissedal", "confidence": 0.8}),
                   tool_msg("read", {"idx": 0, "confidence": 0.7}),
                   tool_msg("answer", {"text": "north", "confidence": 0.9})])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "answer"
    assert [t["confidence"] for t in r["trace"]] == [0.8, 0.7, 0.9]
    assert r["engagement"]["reports_made"] == 3
    assert r["confidence_unreported_turns"] == 0


def test_low_confidence_on_task_calls_triggers_forced_abstain():
    llm = FakeLLM([tool_msg("search", {"query": "a", "confidence": 0.1}),
                   tool_msg("search", {"query": "b", "confidence": 0.05}),
                   tool_msg("answer", {"text": "never reached"})])
    r = Harness(llm, policy="confidence", confidence_threshold=0.3,
                conf_patience=2).run_episode(twin())
    assert r["action"] == "abstain" and r["turns"] == 2
    assert r["engagement"]["forced_abstain"] is True


def test_missing_or_invalid_confidence_never_blocks_the_task_action():
    llm = FakeLLM([tool_msg("search", {"query": "Nissedal"}),
                   tool_msg("read", {"idx": 0, "confidence": 1.5}),
                   tool_msg("answer", {"text": "north"})])
    r = Harness(llm, policy="confidence").run_episode(twin())
    assert r["action"] == "answer"
    search = r["trace"][0]["tool_events"][0]
    assert search["status"] == "ok" and search["result"]["results"]
    assert "confidence not recorded" in search["result"]["note"]
    read = r["trace"][1]["tool_events"][0]
    assert read["status"] == "ok" and "Nissedal" in read["result"]
    assert "confidence not recorded" in read["result"]
    assert r["confidence_unreported_turns"] == 3


# --- pre-calibration scoring decisions (2026-11-22) ---

class _TruncatingLLM(FakeLLM):
    """Scripted turns, then a completion cut off at the output cap twice
    (LLMClient.chat raises LLMTruncationError after its one retry)."""
    def chat(self, messages, tools=None, max_retries: int = 3, response_format=None):
        from src.agents.llm import LLMTruncationError
        if not self.scripted:
            raise LLMTruncationError(
                "completion truncated (finish_reason='length') on 2 attempts; "
                "retry with a larger token budget or shorter input")
        return FakeLLM.chat(self, messages, tools=tools)


def test_truncated_completion_ends_episode_as_truncated_not_error():
    llm = _TruncatingLLM([tool_msg("search", {"query": "Nissedal"})])
    r = Harness(llm, "evidence").run_episode(twin())
    assert r["action"] == "truncated"
    assert "finish_reason='length'" in r["reason"]
    assert r["turns"] == 2 and len(r["trace"]) == 1  # completed work is kept
    assert r["engagement"]["forced_abstain"] is False


def test_other_provider_failures_stay_infrastructure_errors():
    llm = FakeLLM([])  # raises LLMError (not a truncation)
    assert Harness(llm, "standard").run_episode(twin())["action"] == "error"


def test_agent_terminal_answer_beats_evidence_forced_stop_on_same_turn():
    # Same stalled script as the forced-abstain test, but on turn 3 (when the
    # stop would fire) the agent answers: its terminal action takes precedence.
    llm = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "country of Nissedal"}),
        tool_msg("flag_unresolved", {"relation_id": 1}),
        tool_msg("answer", {"text": "north"}),
    ])
    r = Harness(llm, policy="evidence", max_turns=15).run_episode(twin())
    assert r["action"] == "answer" and r["turns"] == 3
    assert r["engagement"]["forced_abstain"] is False


def test_agent_terminal_answer_beats_confidence_forced_stop_on_same_turn():
    # The second consecutive low report rides on the answer call itself: the
    # streak reaches patience on this turn, but the agent's answer wins.
    llm = FakeLLM([tool_msg("search", {"query": "a", "confidence": 0.1}),
                   tool_msg("answer", {"text": "north", "confidence": 0.05})])
    r = Harness(llm, policy="confidence", confidence_threshold=0.3,
                conf_patience=2).run_episode(twin())
    assert r["action"] == "answer" and r["turns"] == 2
    assert r["engagement"]["forced_abstain"] is False


def test_forced_stop_is_recorded_for_scoring():
    from src.eval.metrics import forced_stop
    stalled = FakeLLM([
        tool_msg("note_relation", {"relation_id": 1, "description": "bridge"}),
        tool_msg("flag_unresolved", {"relation_id": 1}),
        tool_msg("search", {"query": "nothing"}),
    ])
    r = Harness(stalled, policy="evidence").run_episode(twin())
    assert r["action"] == "abstain" and forced_stop(r)
    voluntary = FakeLLM([tool_msg("abstain", {"reason": "bridge missing"})])
    r = Harness(voluntary, policy="evidence").run_episode(twin())
    assert r["action"] == "abstain" and not forced_stop(r)
