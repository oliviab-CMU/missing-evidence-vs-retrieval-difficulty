"""ReAct loop shared by all policies; policies differ in stopping layer only (spec §6)."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from src.env.pool import Pool
from src.env.tools import ToolRegistry, EpisodeEnd
from src.env.evidence_record import EvidenceRecord
from src.agents.llm import LLMClient
from src.agents.prompts import SYSTEM_STANDARD, SYSTEM_CONFIDENCE, SYSTEM_EVIDENCE, render_task

class Harness:
    def __init__(self, llm: LLMClient, policy: str, max_turns: int = 15,
                 episode_id: str | None = None, model: str | None = None,
                 seed: int | None = None, evidence_patience: int = 2,
                 confidence_threshold: float = 0.3, conf_patience: int = 2):
        assert policy in {"standard", "confidence", "evidence"}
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

    def run_episode(self, twin) -> dict:
        record = EvidenceRecord() if self.policy == "evidence" else None
        confidence = self.policy == "confidence"
        registry = ToolRegistry(Pool(twin), record=record,
                                confidence_mode=confidence)
        system = {"standard": SYSTEM_STANDARD,
                  "confidence": SYSTEM_CONFIDENCE,
                  "evidence": SYSTEM_EVIDENCE}[self.policy]
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": render_task(twin)}]
        tools = registry.definitions()
        trace = []
        record_msg_index = None  # position of the single live record message
        turn = 0
        unreported_turns = 0
        reports_made = 0
        low_conf_turns = 0
        relations_noted = 0
        links_made = 0
        while turn < self.max_turns:
            turn += 1
            if self.policy == "evidence" and record is not None:
                # The record is current state, not history. Remove last turn's
                # copy and append the fresh render at the end, so exactly one
                # record sits immediately before each model call and earlier
                # turns are not cluttered with stale snapshots. Removing it
                # first keeps the recorded index valid as messages grow.
                if record_msg_index is not None:
                    del messages[record_msg_index]
                record_msg_index = len(messages)
                messages.append({"role": "user", "content": record.render()})
            msg = self.llm.chat(messages, tools=tools)
            messages.append(msg)
            entry = {"turn": turn, "record_snapshot": None,
                     "tool_calls": [], "content": None,
                     "tokens_in": getattr(self.llm, "last_tokens_in", 0),
                     "tokens_out": getattr(self.llm, "last_tokens_out", 0),
                     "cost_usd": getattr(self.llm, "last_cost_usd", 0.0),
                     "timestamp": datetime.now(timezone.utc).isoformat(),
                     "model": self.model, "seed": self.seed}
            reported = None  # most recent report_confidence value this turn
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
                    try:
                        result = self._invoke(registry, tc)
                    except EpisodeEnd as e:
                        ended = e
                        break
                    except Exception as e:  # I1: malformed calls must not kill the episode
                        result = {"error": _error_message(e)}
                    else:
                        if _tool_call_name(tc) == "report_confidence":
                            reported = result["confidence"]
                        if record is not None and (
                                len(record.linked_passages) > before_links
                                or set(record.relations) - before_rels):
                            record.mark_progress(turn)
                    messages.append({"role": "tool", "tool_call_id": tc.get("id"),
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
                    turn, self.evidence_patience):
                return self._finish(
                    {"action": "abstain",
                     "reason": "unresolved evidence, agent stalled"},
                    turn, trace, unreported_turns,
                    self._engagement(
                        reports_made, unreported_turns,
                        relations_noted=relations_noted, links_made=links_made,
                        forced_abstain=True, progress_stall_turn=turn))
        return self._finish({"action": "exhausted", "answer": None, "reason": "turn cap"},
                            turn, trace, unreported_turns,
                            self._engagement(
                                reports_made, unreported_turns,
                                relations_noted=relations_noted,
                                links_made=links_made))

    def _engagement(self, reports_made: int, unreported_turns: int,
                    forced_abstain: bool = False,
                    relations_noted: int = 0, links_made: int = 0,
                    progress_stall_turn: int | None = None) -> dict | None:
        if self.policy == "evidence":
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
        return {"action": result["action"], "answer": result.get("answer"),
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
