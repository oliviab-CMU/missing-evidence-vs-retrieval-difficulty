"""ReAct loop shared by all policies; policies differ in stopping layer only (spec §6)."""
from __future__ import annotations
import json
from src.env.pool import Pool
from src.env.tools import ToolRegistry, EpisodeEnd
from src.env.evidence_record import EvidenceRecord
from src.agents.llm import LLMClient
from src.agents.prompts import SYSTEM_STANDARD, SYSTEM_CONFIDENCE, SYSTEM_EVIDENCE, render_task

CONFIDENCE_THRESHOLD = 0.3

class Harness:
    def __init__(self, llm: LLMClient, policy: str, max_turns: int = 15):
        assert policy in {"standard", "confidence", "evidence"}
        self.llm = llm
        self.policy = policy
        self.max_turns = max_turns

    def run_episode(self, twin) -> dict:
        record = EvidenceRecord() if self.policy == "evidence" else None
        registry = ToolRegistry(Pool(twin), record=record)
        system = {"standard": SYSTEM_STANDARD,
                  "confidence": SYSTEM_CONFIDENCE,
                  "evidence": SYSTEM_EVIDENCE}[self.policy]
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": render_task(twin)}]
        tools = registry.definitions()
        trace = []
        turn = 0
        last_activity_turn = 0  # last turn on which the agent made any tool call
        while turn < self.max_turns:
            turn += 1
            if self.policy == "evidence" and record is not None:
                messages.append({"role": "user", "content": record.render()})
            msg = self.llm.chat(messages, tools=tools)
            messages.append(msg)
            entry = {"turn": turn, "record_snapshot": record.snapshot() if record else None,
                     "tool_calls": [], "content": None}
            if msg.get("tool_calls"):
                entry["tool_calls"] = [tc["function"]["name"] for tc in msg["tool_calls"]]
                trace.append(entry)
                last_activity_turn = turn
                try:
                    for tc in msg["tool_calls"]:
                        raw_args = tc["function"]["arguments"]
                        args = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or "{}")
                        before_links = len(record.linked_passages) if record is not None else 0
                        before_rels = set(record.relations) if record is not None else set()
                        result = registry.call(tc["function"]["name"], args)
                        messages.append({"role": "tool", "tool_call_id": tc["id"],
                                         "content": json.dumps(result, default=str)})
                        if record is not None and (
                                len(record.linked_passages) > before_links
                                or set(record.relations) - before_rels):
                            record.mark_progress(turn)
                except EpisodeEnd as e:
                    return self._finish(e.result, turn, trace)
            else:
                entry["content"] = msg.get("content")
                trace.append(entry)
                if self.policy == "confidence":
                    conf = self._parse_confidence(msg.get("content") or "")
                    if conf is not None and conf < CONFIDENCE_THRESHOLD:
                        return self._finish(
                            {"action": "abstain",
                             "reason": f"confidence {conf} below threshold"},
                            turn, trace)
            if self.policy == "evidence" and record is not None and record.should_abstain(
                    turn, last_activity_turn):
                return self._finish(
                    {"action": "abstain",
                     "reason": "unresolved evidence, agent stalled"},
                    turn, trace)
        return self._finish({"action": "exhausted", "answer": None, "reason": "turn cap"},
                            turn, trace)

    def _parse_confidence(self, text: str) -> float | None:
        try:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1:
                return None
            data = json.loads(text[start:end + 1])
            if not isinstance(data, dict):
                return None
            value = data.get("confidence")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return None
            return float(value)
        except (ValueError, TypeError, json.JSONDecodeError):
            return None

    def _finish(self, result: dict, turn: int, trace: list[dict]) -> dict:
        return {"action": result["action"], "answer": result.get("answer"),
                "reason": result.get("reason"), "turns": turn, "trace": trace}
