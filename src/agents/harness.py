"""ReAct loop shared by all policies; policies differ in stopping layer only (spec §6)."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from src.env.pool import Pool
from src.env.tools import ToolRegistry, EpisodeEnd
from src.env.evidence_record import EvidenceRecord
from src.agents.llm import LLMClient
from src.agents.prompts import SYSTEM_STANDARD, SYSTEM_CONFIDENCE, SYSTEM_EVIDENCE, render_task

CONFIDENCE_THRESHOLD = 0.3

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
        registry = ToolRegistry(Pool(twin), record=record)
        system = {"standard": SYSTEM_STANDARD,
                  "confidence": SYSTEM_CONFIDENCE,
                  "evidence": SYSTEM_EVIDENCE}[self.policy]
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": render_task(twin)}]
        tools = registry.definitions()
        trace = []
        turn = 0
        parse_failures = 0
        while turn < self.max_turns:
            turn += 1
            if self.policy == "evidence" and record is not None:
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
            if msg.get("tool_calls"):
                entry["tool_calls"] = [_tool_call_name(tc) for tc in msg["tool_calls"]]
                # Any tool call counts as activity: an agent that keeps acting is
                # never force-abstained, even without new evidence (C1).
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
                        if record is not None and (
                                len(record.linked_passages) > before_links
                                or set(record.relations) - before_rels):
                            record.mark_progress(turn)
                    messages.append({"role": "tool", "tool_call_id": tc.get("id"),
                                     "content": json.dumps(result, default=str)})
                if ended is not None:
                    # Snapshot after the turn's tool calls (I4); on a terminal call
                    # the mutation from that call is captured too.
                    entry["record_snapshot"] = record.snapshot() if record else None
                    trace.append(entry)
                    return self._finish(ended.result, turn, trace, parse_failures)
            else:
                entry["content"] = msg.get("content")
                if self.policy == "confidence":
                    conf = self._parse_confidence(msg.get("content") or "")
                    if conf is None:
                        parse_failures += 1  # I8: make degeneration visible
                    elif conf < self.confidence_threshold:
                        entry["record_snapshot"] = record.snapshot() if record else None
                        trace.append(entry)
                        return self._finish(
                            {"action": "abstain",
                             "reason": f"confidence {conf} below threshold"},
                            turn, trace, parse_failures)
            # Post-mutation snapshot: traces show unresolved state after this turn.
            entry["record_snapshot"] = record.snapshot() if record else None
            trace.append(entry)
            if self.policy == "evidence" and record is not None and record.should_abstain(
                    turn, self.evidence_patience):
                return self._finish(
                    {"action": "abstain",
                     "reason": "unresolved evidence, agent stalled"},
                    turn, trace, parse_failures)
        return self._finish({"action": "exhausted", "answer": None, "reason": "turn cap"},
                            turn, trace, parse_failures)

    @staticmethod
    def _invoke(registry: ToolRegistry, tc: dict):
        raw_args = tc["function"]["arguments"]
        args = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or "{}")
        return registry.call(tc["function"]["name"], args)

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
            if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                return None
            if isinstance(value, str):
                return float(value.strip())  # e.g. "0.85"
            return float(value)
        except (ValueError, TypeError, json.JSONDecodeError):
            return None

    def _finish(self, result: dict, turn: int, trace: list[dict],
                confidence_parse_failures: int = 0) -> dict:
        search_steps = sum(
            1 for t in trace if "search" in (t.get("tool_calls") or []))
        return {"action": result["action"], "answer": result.get("answer"),
                "reason": result.get("reason"), "turns": turn, "trace": trace,
                "confidence_parse_failures": confidence_parse_failures,
                "episode_id": self.episode_id, "model": self.model,
                "seed": self.seed, "search_steps": search_steps}


def _tool_call_name(tc) -> str:
    try:
        return tc["function"]["name"]
    except (KeyError, TypeError):
        return "<malformed>"


def _error_message(e: Exception) -> str:
    return str(e) or type(e).__name__
