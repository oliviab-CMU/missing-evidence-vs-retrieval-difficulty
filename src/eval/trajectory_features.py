"""Per-turn trajectory features for the offline twin-signal analysis
(spec docs/superpowers/specs/2026-11-27-offline-learned-policy-design.md, v2 §3).

Pure: reads trace entries written by src/agents/harness.py, never mutates them.
Leakage rule: row t is a left-to-right fold over trace[:t] only, so
latest_turn_features(trace[:t]) == turn_features(trace)[t-1]. Analyses use
precommit_features(), which drops the final entry (the terminal call, or the
turn before a forced stop), so the agent's decision never enters a feature.

No CLI: imported by src.eval.twin_signal
(python -m src.eval.twin_signal cell|reliability ...).
"""
from __future__ import annotations

import json

PER_TURN_FEATURES: tuple[str, ...] = (
    "turn_index",
    "searches_so_far", "searches_this_turn", "distinct_queries", "distinct_result_titles",
    "reads_so_far", "read_grace_this_turn", "reminded_this_turn",
    "record_relations", "record_links", "record_unresolved", "turns_since_progress",
    "last_confidence", "mean_confidence", "min_confidence",
    "context_tokens", "tokens_out_so_far",
)


def _arguments(event: dict) -> dict:
    raw = (event.get("call") or {}).get("function", {}).get("arguments")
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _name(event: dict) -> str | None:
    return (event.get("call") or {}).get("function", {}).get("name")


def _fresh_state() -> dict:
    return {"searches": 0, "reads": 0, "queries": set(), "titles": set(),
            "confidences": [], "tokens_out": 0, "rows": 0}


def _fold(entry: dict, state: dict) -> dict:
    events = entry.get("tool_events") or []
    names = [_name(e) for e in events]
    state["searches"] += names.count("search")
    state["reads"] += names.count("read")
    for event, name in zip(events, names):
        if name != "search":
            continue
        query = str(_arguments(event).get("query", "")).strip()
        if query:
            state["queries"].add(query)
        result = event.get("result")
        if isinstance(result, list):
            for item in result:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    state["titles"].add(str(item[1]))
    conf = entry.get("confidence")
    if conf is not None:
        try:
            state["confidences"].append(float(conf))
        except (TypeError, ValueError):
            pass
    state["tokens_out"] += entry.get("tokens_out") or 0
    state["rows"] += 1

    turn = entry.get("turn") or state["rows"]
    snap = entry.get("record_snapshot")
    if isinstance(snap, dict):
        rel = len(snap.get("relations") or {})
        links = len(snap.get("linked_passages") or [])
        unresolved = len(snap.get("unresolved") or [])
        progress = snap.get("last_progress_turn")
        since = turn - progress if isinstance(progress, int) else 0
    else:
        rel = links = unresolved = since = 0
    confs = state["confidences"]
    return {
        "turn_index": turn,
        "searches_so_far": state["searches"],
        "searches_this_turn": names.count("search"),
        "distinct_queries": len(state["queries"]),
        "distinct_result_titles": len(state["titles"]),
        "reads_so_far": state["reads"],
        "read_grace_this_turn": 1 if entry.get("read_grace") else 0,
        "reminded_this_turn": 1 if entry.get("reminded") else 0,
        "record_relations": rel, "record_links": links,
        "record_unresolved": unresolved, "turns_since_progress": since,
        "last_confidence": confs[-1] if confs else 0.0,
        "mean_confidence": sum(confs) / len(confs) if confs else 0.0,
        "min_confidence": min(confs) if confs else 0.0,
        "context_tokens": entry.get("tokens_in") or 0,
        "tokens_out_so_far": state["tokens_out"],
    }


def turn_features(trace: list[dict]) -> list[dict]:
    """One feature row per trace entry, computed left to right (leakage-safe)."""
    state = _fresh_state()
    return [_fold(entry, state) for entry in trace]


def latest_turn_features(trace: list[dict]) -> dict:
    """Features for the final entry only; identical to turn_features(trace)[-1]."""
    if not trace:
        raise ValueError("empty trace")
    return turn_features(trace)[-1]


def precommit_features(trace: list[dict]) -> list[dict]:
    """Rows for every entry except the last (the commit / forced-stop turn)."""
    return turn_features(trace)[:-1]
