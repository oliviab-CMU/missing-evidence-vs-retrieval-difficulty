"""Synthetic trace/record builders for the offline trajectory tests (shape of
src/agents/harness.py trace entries)."""
import json


def search_event(query, titles):
    return {"call": {"function": {"name": "search",
                                  "arguments": json.dumps({"query": query})}},
            "status": "ok", "result": [[i, t, "body"] for i, t in enumerate(titles)]}


def read_event(idx):
    return {"call": {"function": {"name": "read", "arguments": json.dumps({"idx": idx})}},
            "status": "ok", "result": "passage text"}


def terminal_event(name="answer", **args):
    return {"call": {"function": {"name": name, "arguments": json.dumps(args)}},
            "status": "terminal", "result": {"action": name}}


def make_turn(turn, events, confidence=None, read_grace=False, reminded=False,
              record_snapshot=None, tokens_in=100, tokens_out=50):
    return {"turn": turn,
            "tool_calls": [e["call"]["function"]["name"] for e in events],
            "content": None, "confidence": confidence, "read_grace": read_grace,
            "reminded": reminded, "tokens_in": tokens_in, "tokens_out": tokens_out,
            "record_snapshot": record_snapshot, "tool_events": events}


def make_record(pair_id, condition, trace, action="answer", answer="x"):
    return {"pair_id": pair_id, "condition": condition, "policy": "standard",
            "result": {"action": action, "answer": answer, "turns": len(trace),
                       "trace": trace}}
