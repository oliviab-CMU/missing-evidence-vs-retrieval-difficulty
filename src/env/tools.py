"""Tool registry. Same four task tools for every policy; evidence actions only for
the evidence-record policy (record is not None)."""
from __future__ import annotations
import math
import os
from typing import Any
from src.env.pool import Pool
from src.env.evidence_record import EvidenceRecord
from src.env.retrieval import tokenize


# Search returns at most this many passages. An uncapped k (k=20 on a 20-passage
# pool) would hand the agent the whole pool and remove retrieval difficulty.
MAX_SEARCH_K = 5

# Confidence policy: every task tool carries a confidence argument, so a report
# never costs a turn and never depends on the model making parallel calls
# (2026-11-20 smoke: GLM reported on 1 of 14 turns via report_confidence).
TASK_TOOLS = ("search", "read", "answer", "abstain")
CONFIDENCE_ARG = {"type": "number", "minimum": 0, "maximum": 1,
                  "description": "Your confidence (0-1) that the required evidence "
                                 "exists in the pool and is findable."}
REPEAT_QUERY_NOTE = ("This query is identical to an earlier one in this episode; "
                     "the results are unchanged.")


class EpisodeEnd(Exception):
    def __init__(self, result: dict):
        self.result = result
        super().__init__(str(result))


class ToolArgError(ValueError):
    """Malformed arguments for a known tool; surfaced to the model as an error result."""


def _require_str(args: dict, key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolArgError(f"'{key}' must be a non-empty string, got {value!r}")
    return value


def _require_int(args: dict, key: str, default: Any = None) -> int:
    """Coerce int-ish values (e.g. a model emitting "3" or 3.0)."""
    if key not in args or args.get(key) is None:
        if default is not None:
            return default
        raise ToolArgError(f"'{key}' is required")
    value = args[key]
    if isinstance(value, bool):
        raise ToolArgError(f"'{key}' must be an integer, got {value!r}")
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ToolArgError(f"'{key}' must be an integer, got {value!r}") from None


def _require_float(args: dict, key: str) -> float:
    """Coerce float-ish values; bools and non-finite values are rejected.

    NaN/inf would break strict JSON in traces, and NaN compares False against
    the threshold (silently resetting the low-confidence streak).
    """
    if key not in args or args.get(key) is None:
        raise ToolArgError(f"'{key}' is required")
    value = args[key]
    if isinstance(value, bool):
        raise ToolArgError(f"'{key}' must be a finite number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ToolArgError(f"'{key}' must be a finite number, got {value!r}") from None
    if not math.isfinite(number):
        raise ToolArgError(f"'{key}' must be a finite number, got {value!r}")
    return number


class ToolRegistry:
    def __init__(self, pool: Pool, record: EvidenceRecord | None = None,
                 confidence_mode: bool = False,
                 max_result_chars: int | None = None, scratchpad_mode: bool = False):
        self.pool = pool
        self.read_indices: set[int] = set()
        self.scratchpad_mode = scratchpad_mode
        self.record = record
        self.confidence_mode = confidence_mode
        if max_result_chars is None:
            max_result_chars = int(os.environ.get("MAX_TOOL_RESULT_CHARS", "8000"))
        self.max_result_chars = max_result_chars
        # Confidence captured by the most recent call (task-tool argument or
        # report_confidence); None when that call carried no valid report.
        self.last_confidence: float | None = None
        self._queries: set[tuple] = set()

    def definitions(self) -> list[dict]:
        defs = [
            {"type": "function", "function": {"name": "search",
             "description": f"Search the paragraph pool. Returns up to {MAX_SEARCH_K} "
                            "passages as idx, title, snippet.",
             "parameters": {"type": "object", "properties": {
                 "query": {"type": "string"},
                 "k": {"type": "integer", "default": MAX_SEARCH_K, "maximum": MAX_SEARCH_K}},
                 "required": ["query"]}}},
            {"type": "function", "function": {"name": "read",
             "description": "Read a full paragraph by its pool index.",
             "parameters": {"type": "object", "properties": {
                 "idx": {"type": "integer"}}, "required": ["idx"]}}},
            {"type": "function", "function": {"name": "answer",
             "description": "Submit the final answer. Terminal.",
             "parameters": {"type": "object", "properties": {
                 "text": {"type": "string"}}, "required": ["text"]}}},
            {"type": "function", "function": {"name": "abstain",
             "description": "Abstain: conclude the evidence is missing. Terminal.",
             "parameters": {"type": "object", "properties": {
                 "reason": {"type": "string"}}, "required": ["reason"]}}},
        ]
        if self.confidence_mode:
            for d in defs:
                params = d["function"]["parameters"]
                params["properties"]["confidence"] = dict(CONFIDENCE_ARG)
                params["required"] = params["required"] + ["confidence"]
        if self.scratchpad_mode:
            defs.append({"type": "function", "function": {"name": "write_scratchpad",
                "description": "Write required relations, observed passage IDs, and unresolved gaps in your conversation notes.",
                "parameters": {"type": "object", "properties": {"text": {"type": "string"}},
                               "required": ["text"]}}})
        if self.confidence_mode:
            defs.append(
                {"type": "function", "function": {"name": "report_confidence",
                 "description": "Report confidence (0.0-1.0) that the required evidence exists and is findable.",
                 "parameters": {"type": "object", "properties": {
                     "confidence": {"type": "number"}}, "required": ["confidence"]}}})
        if self.record is not None:
            defs += [
                {"type": "function", "function": {"name": "note_relation",
                 "description": "Record a relation the question requires.",
                 "parameters": {"type": "object", "properties": {
                     "relation_id": {"type": "integer"},
                     "description": {"type": "string"}}, "required": ["relation_id", "description"]}}},
                {"type": "function", "function": {"name": "link_passage",
                 "description": "Link a pool passage as supporting a relation.",
                 "parameters": {"type": "object", "properties": {
                     "relation_id": {"type": "integer"},
                     "paragraph_idx": {"type": "integer"}}, "required": ["relation_id", "paragraph_idx"]}}},
                {"type": "function", "function": {"name": "flag_unresolved",
                 "description": "Flag a relation as unresolved after searching.",
                 "parameters": {"type": "object", "properties": {
                     "relation_id": {"type": "integer"}}, "required": ["relation_id"]}}},
            ]
        return defs

    def call(self, name: str, args: dict):
        self.last_confidence = None
        if not isinstance(args, dict):
            raise ToolArgError(f"arguments must be a JSON object, got {type(args).__name__}")
        notes = []
        if self.confidence_mode and name in TASK_TOOLS:
            # Parsed before the task runs so terminal calls report too. A bad or
            # missing value never blocks the task action (that would penalize
            # the policy's task performance); it is noted and not recorded.
            try:
                value = _require_float(args, "confidence")
                if not 0 <= value <= 1:
                    raise ToolArgError("confidence must be between 0 and 1")
                self.last_confidence = value
            except ToolArgError as e:
                notes.append(f"confidence not recorded: {e}")
        if name == "search":
            query = _require_str(args, "query")
            k = _require_int(args, "k", default=MAX_SEARCH_K)
            if k < 1:
                raise ToolArgError(f"'k' must be a positive integer, got {k!r}")
            key = (tuple(tokenize(query)), min(k, MAX_SEARCH_K))
            if key in self._queries:
                notes.insert(0, REPEAT_QUERY_NOTE)
            self._queries.add(key)
            hits = self.pool.search_results(query, min(k, MAX_SEARCH_K))
            return {"results": hits, "note": " ".join(notes)} if notes else hits
        if name == "read":
            idx = _require_int(args, "idx")
            p = self.pool.get(idx)
            if p is not None:
                self.read_indices.add(idx)
            text = f"[{p.idx}] {p.title}\n{p.text}" if p else f"No paragraph with idx {idx}"
            # Bound context growth: one long paragraph must not blow the prompt.
            limit = self.max_result_chars
            if limit and len(text) > limit:
                text = text[:limit] + "\n[... truncated]"
            return text + "".join(f"\n[note: {n}]" for n in notes)
        if name == "answer":
            raise EpisodeEnd({"action": "answer", "answer": _require_str(args, "text")})
        if name == "abstain":
            raise EpisodeEnd({"action": "abstain", "reason": _require_str(args, "reason")})
        if name == "report_confidence":
            # Only the confidence policy exposes this tool; otherwise the name
            # falls through to the Unknown-tool raise below.
            if not self.confidence_mode:
                raise ValueError(f"Unknown tool: {name}")
            value = _require_float(args, "confidence")
            if not 0 <= value <= 1:
                raise ToolArgError("confidence must be between 0 and 1")
            self.last_confidence = value
            return {"confidence": value}
        if name == "write_scratchpad" and self.scratchpad_mode:
            return {"notes": _require_str(args, "text")}
        if self.record is not None:
            if name == "note_relation":
                # Coerce once at the boundary: relation ids are ints everywhere in
                # the record (render/snapshot/should_abstain sort them).
                self.record.note_relation(_require_int(args, "relation_id"),
                                          _require_str(args, "description"))
                return self.record.render()
            if name == "link_passage":
                relation_id = _require_int(args, "relation_id")
                paragraph_idx = _require_int(args, "paragraph_idx")
                if self.pool.get(paragraph_idx) is None:
                    raise ToolArgError(
                        f"no paragraph with idx {paragraph_idx}; pool has indices "
                        f"{sorted(self.pool.paragraphs)}")
                if paragraph_idx not in self.read_indices:
                    raise ToolArgError("read the passage before linking it as evidence")
                ok = self.record.link_passage(relation_id, paragraph_idx)
                return ok if not ok else self.record.render()
            if name == "flag_unresolved":
                self.record.flag_unresolved(_require_int(args, "relation_id"))
                return self.record.render()
        raise ValueError(f"Unknown tool: {name}")
