"""ReAct loop shared by all policies; policies differ in stopping layer only (spec §6)."""
from __future__ import annotations
import json
import copy
from datetime import datetime, timezone
from src.env.pool import Pool
from src.env.tools import ToolRegistry, EpisodeEnd
from src.env.evidence_record import EvidenceRecord
from src.agents.llm import LLMClient, LLMTruncationError
from src.agents.prompts import (SYSTEM_STANDARD, SYSTEM_CONFIDENCE, SYSTEM_EVIDENCE,
                                SYSTEM_RECORD_ONLY, SYSTEM_SCRATCHPAD, TEXT_TURN_REMINDER,
                                render_task)

class Harness:
    def __init__(self, llm: LLMClient, policy: str, max_turns: int = 15,
                 episode_id: str | None = None, model: str | None = None,
                 seed: int | None = None, evidence_patience: int = 2,
                 confidence_threshold: float = 0.3, conf_patience: int = 2,
                 gate=None):
        assert policy in {"standard", "confidence", "evidence", "evidence_record", "scratchpad"}
        if max_turns < 1 or evidence_patience < 1 or conf_patience < 1:
            raise ValueError("turn and patience budgets must be positive")
        if not 0 <= confidence_threshold <= 1:
            raise ValueError("confidence threshold must be between 0 and 1")
        self.llm = llm
        self.policy = policy
        self.max_turns = max_turns
        self.episode_id = episode_id
        self.model = model if model is not None else getattr(
            getattr(llm, "cfg", None), "model", None)
        self.seed = seed
        self.evidence_patience = evidence_patience
        self.confidence_threshold = confidence_threshold
        self.conf_patience = conf_patience
        self.gate = gate

    def run_episode(self, twin) -> dict:
        record = EvidenceRecord() if self.policy in {"evidence", "evidence_record"} else None
        confidence = self.policy == "confidence"
        registry = ToolRegistry(Pool(twin), record=record,
                                confidence_mode=confidence, scratchpad_mode=self.policy == "scratchpad")
        system = {"standard": SYSTEM_STANDARD,
                  "confidence": SYSTEM_CONFIDENCE,
                  "evidence": SYSTEM_EVIDENCE, "evidence_record": SYSTEM_RECORD_ONLY,
                  "scratchpad": SYSTEM_SCRATCHPAD}[self.policy]
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": render_task(twin, self.max_turns)}]
        tools = registry.definitions()
        trace = []
        record_msg_index = None  # position of the single live record message
        turn = 0
        unreported_turns = 0
        reports_made = 0
        low_conf_turns = 0
        relations_noted = 0
        links_made = 0
        successful_relations = 0
        successful_links = 0
        while turn < self.max_turns:
            turn += 1
            if record is not None:
                # The record is current state, not history. Remove last turn's
                # copy and append the fresh render at the end, so exactly one
                # record sits immediately before each model call and earlier
                # turns are not cluttered with stale snapshots. Removing it
                # first keeps the recorded index valid as messages grow.
                if record_msg_index is not None:
                    del messages[record_msg_index]
                record_msg_index = len(messages)
                messages.append({"role": "user", "content": record.render()})
            try:
                msg = self.llm.chat(messages, tools=tools)
            except LLMTruncationError as exc:
                # The completion hit the output cap (finish_reason='length')
                # on the client's retry too. A scored FAILURE with its own
                # terminal status, not an infrastructure error (decision
                # truncation-handling.md); completed work is kept.
                return self._finish(
                    {"action": "truncated", "reason": _error_message(exc)}, turn, trace,
                    unreported_turns, self._engagement(
                        reports_made, unreported_turns, relations_noted=relations_noted,
                        links_made=links_made))
            except Exception as exc:
                # Keep completed work on a provider failure for diagnosis/cost analysis.
                return self._finish(
                    {"action": "error", "reason": _error_message(exc)}, turn, trace,
                    unreported_turns, self._engagement(
                        reports_made, unreported_turns, relations_noted=relations_noted,
                        links_made=links_made))
            messages.append(msg)
            entry = {"turn": turn, "record_snapshot": None,
                     "tool_calls": [], "content": None,
                     "tokens_in": getattr(self.llm, "last_tokens_in", 0),
                     "tokens_out": getattr(self.llm, "last_tokens_out", 0),
                     "cost_usd": getattr(self.llm, "last_cost_usd", 0.0),
                     "timestamp": datetime.now(timezone.utc).isoformat(),
                     "model": self.model, "seed": self.seed}
            read_before = set(registry.read_indices)
            entry["tool_events"] = []
            entry["assistant_message"] = copy.deepcopy(msg)
            entry["confidence"] = None
            entry["read_grace"] = False
            entry["reminded"] = False
            reported = None  # most recent valid confidence report this turn (any source)
            if msg.get("tool_calls"):
                entry["tool_calls"] = [_tool_call_name(tc) for tc in msg["tool_calls"]]
                # Engagement telemetry for the evidence policy: count record
                # mutations the model attempted (call names, per the spec).
                if record is not None:
                    relations_noted += entry["tool_calls"].count("note_relation")
                    links_made += entry["tool_calls"].count("link_passage")
                # Activity is logged for trace analysis; stopping is
                # progress-based (see EvidenceRecord.should_abstain).
                if record is not None:
                    record.mark_activity(turn)
                ended = None
                for tc in msg["tool_calls"]:
                    before_links = len(record.linked_passages) if record is not None else 0
                    before_rels = set(record.relations) if record is not None else set()
                    event = {"call": copy.deepcopy(tc), "status": "ok"}
                    entry["tool_events"].append(event)
                    registry.last_confidence = None
                    try:
                        result = self._invoke(registry, tc)
                    except EpisodeEnd as e:
                        event.update(status="terminal", result=e.result)
                        ended = e
                        if registry.last_confidence is not None:
                            reported = registry.last_confidence
                        break
                    except Exception as e:  # I1: malformed calls must not kill the episode
                        result = {"error": _error_message(e)}
                        event["status"] = "error"
                    else:
                        if record is not None and (
                                len(record.linked_passages) > before_links
                                or set(record.relations) - before_rels):
                            record.mark_progress(turn)
                            successful_links += len(record.linked_passages) - before_links
                            successful_relations += len(set(record.relations) - before_rels)
                    # Confidence rides on task-tool arguments or report_confidence;
                    # the turn's value is the most recent valid report.
                    if registry.last_confidence is not None:
                        reported = registry.last_confidence
                    event["result"] = copy.deepcopy(result)
                    messages.append({"role": "tool", "tool_call_id": tc.get("id") if isinstance(tc, dict) else None,
                                     "content": json.dumps(result, default=str)})
                # Count this turn's reports (or lack of them) before any early
                # return so a terminal turn is still accounted for.
                # reports_made counts REPORTING TURNS, not report calls: a turn
                # with several report_confidence calls counts once (engagement
                # measures participation, not call volume).
                if confidence:
                    if reported is None:
                        unreported_turns += 1  # I8: make degeneration visible
                    else:
                        reports_made += 1
                        low_conf_turns = (low_conf_turns + 1
                                          if reported < self.confidence_threshold else 0)
                entry["confidence"] = reported
                entry["successful_relations"] = successful_relations
                entry["successful_links"] = successful_links
                if ended is not None:
                    # Snapshot after the turn's tool calls (I4); on a terminal call
                    # the mutation from that call is captured too.
                    entry["record_snapshot"] = record.snapshot() if record else None
                    trace.append(entry)
                    return self._finish(ended.result, turn, trace,
                                        unreported_turns,
                                        self._engagement(
                                            reports_made, unreported_turns,
                                            relations_noted=relations_noted,
                                            links_made=links_made))
            else:
                entry["content"] = msg.get("content")
                if confidence:
                    unreported_turns += 1  # plain-text turn: no report possible
                messages.append({"role": "user", "content": TEXT_TURN_REMINDER})
                entry["reminded"] = True
            entry["read_grace"] = bool(registry.read_indices - read_before)
            # Post-mutation snapshot: traces show unresolved state after this turn.
            entry["record_snapshot"] = record.snapshot() if record else None
            trace.append(entry)
            if confidence and low_conf_turns >= self.conf_patience:
                return self._finish(
                    {"action": "abstain",
                     "reason": f"confidence below threshold for "
                               f"{self.conf_patience} consecutive reports"},
                    turn, trace, unreported_turns,
                    self._engagement(reports_made, unreported_turns,
                                     forced_abstain=True))
            if self.policy == "evidence" and record is not None and record.should_abstain(
                    turn, self.evidence_patience) and not (registry.read_indices - read_before):
                return self._finish(
                    {"action": "abstain",
                     "reason": "unresolved evidence, agent stalled"},
                    turn, trace, unreported_turns,
                    self._engagement(
                        reports_made, unreported_turns,
                        relations_noted=relations_noted, links_made=links_made,
                        forced_abstain=True, progress_stall_turn=turn))
            # Learned abstain gate (step 14f): fires at the first completed
            # non-terminal turn where P(missing) >= tau — exactly the composite
            # the B32 Q4 replay evaluated (logged arm + learned early
            # abstention). The turn just appended is a pre-commit row; the
            # agent's own terminal action and the arm gate above take
            # precedence. Scored as a forced abstention.
            if self.gate is not None and self.gate.should_abstain(trace):
                trace[-1]["gate_fired"] = True
                return self._finish(
                    {"action": "abstain",
                     "reason": "learned abstain gate: P(missing) >= "
                               f"{self.gate.tau:g}"},
                    turn, trace, unreported_turns,
                    self._engagement(
                        reports_made, unreported_turns, relations_noted=relations_noted,
                        links_made=links_made, forced_abstain=True, gate_fired=True))
        return self._finish({"action": "exhausted", "answer": None, "reason": "turn cap"},
                            turn, trace, unreported_turns,
                            self._engagement(
                                reports_made, unreported_turns,
                                relations_noted=relations_noted,
                                links_made=links_made))

    def _engagement(self, reports_made: int, unreported_turns: int,
                    forced_abstain: bool = False,
                    relations_noted: int = 0, links_made: int = 0,
                    progress_stall_turn: int | None = None,
                    gate_fired: bool = False) -> dict | None:
        # The learned abstain gate fires under any arm; its forced abstention
        # must carry forced_abstain for scoring (metrics.forced_stop) even
        # under policies whose own engagement block would be None (standard).
        if gate_fired:
            block = (self._engagement(reports_made, unreported_turns,
                                      forced_abstain=False,
                                      relations_noted=relations_noted,
                                      links_made=links_made,
                                      progress_stall_turn=progress_stall_turn)
                     or {})
            block["forced_abstain"] = True
            block["gate_fired"] = True
            return block
        if self.policy in {"evidence", "evidence_record"}:
            return {"relations_noted": relations_noted, "links_made": links_made,
                    "forced_abstain": forced_abstain,
                    "progress_stall_turn": progress_stall_turn}
        if self.policy != "confidence":
            return None
        return {"reports_made": reports_made, "unreported_turns": unreported_turns,
                "forced_abstain": forced_abstain}

    @staticmethod
    def _invoke(registry: ToolRegistry, tc: dict):
        raw_args = tc["function"]["arguments"]
        args = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or "{}")
        return registry.call(tc["function"]["name"], args)

    def _finish(self, result: dict, turn: int, trace: list[dict],
                confidence_unreported_turns: int = 0,
                engagement: dict | None = None) -> dict:
        search_steps = sum(
            1 for t in trace if "search" in (t.get("tool_calls") or []))
        if engagement is not None and self.policy in {"evidence", "evidence_record"}:
            engagement["successful_relations"] = max((t.get("successful_relations", 0) for t in trace), default=0)
            engagement["successful_links"] = max((t.get("successful_links", 0) for t in trace), default=0)
        return {"tool_call_count": sum(len(t.get("tool_events", [])) for t in trace),
                "search_calls": sum(_tool_call_name(e["call"]) == "search" for t in trace for e in t.get("tool_events", [])),
                "action": result["action"], "answer": result.get("answer"),
                "reason": result.get("reason"), "turns": turn, "trace": trace,
                "confidence_unreported_turns": confidence_unreported_turns,
                "engagement": engagement,
                "episode_id": self.episode_id, "model": self.model,
                "seed": self.seed, "search_steps": search_steps}


def _tool_call_name(tc) -> str:
    try:
        return tc["function"]["name"]
    except (KeyError, TypeError):
        return "<malformed>"


def _error_message(e: Exception) -> str:
    return str(e) or type(e).__name__
