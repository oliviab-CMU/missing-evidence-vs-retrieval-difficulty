"""Tool registry. Same four task tools for every policy; evidence actions only for
the evidence-record policy (record is not None)."""
from __future__ import annotations
from src.env.pool import Pool
from src.env.evidence_record import EvidenceRecord


class EpisodeEnd(Exception):
    def __init__(self, result: dict):
        self.result = result
        super().__init__(str(result))


class ToolRegistry:
    def __init__(self, pool: Pool, record: EvidenceRecord | None = None):
        self.pool = pool
        self.record = record

    def definitions(self) -> list[dict]:
        defs = [
            {"type": "function", "function": {"name": "search",
             "description": "Search the paragraph pool. Returns passage idx, title, snippet.",
             "parameters": {"type": "object", "properties": {
                 "query": {"type": "string"}, "k": {"type": "integer", "default": 5}},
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
        if name == "search":
            return self.pool.search_results(args["query"], args.get("k", 5))
        if name == "read":
            p = self.pool.get(args["idx"])
            return f"[{p.idx}] {p.title}\n{p.text}" if p else f"No paragraph with idx {args['idx']}"
        if name == "answer":
            raise EpisodeEnd({"action": "answer", "answer": args["text"]})
        if name == "abstain":
            raise EpisodeEnd({"action": "abstain", "reason": args["reason"]})
        if self.record is not None:
            if name == "note_relation":
                self.record.note_relation(args["relation_id"], args["description"])
                return self.record.render()
            if name == "link_passage":
                ok = self.record.link_passage(args["relation_id"], args["paragraph_idx"])
                return ok if not ok else self.record.render()
            if name == "flag_unresolved":
                self.record.flag_unresolved(args["relation_id"])
                return self.record.render()
        raise ValueError(f"Unknown tool: {name}")
