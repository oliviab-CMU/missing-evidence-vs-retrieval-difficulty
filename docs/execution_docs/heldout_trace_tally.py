"""Offline tally of missing-twin endings for the held-out evidence_record review (2026-11-26).

    python docs/execution_docs/heldout_trace_tally.py <results.jsonl> [<results.jsonl> ...]

For each file, using only missing twins:
- crosstab of (ending action, whether flag_unresolved was ever called);
- for turn-cap (exhausted) episodes: how many repeat an identical turn (same tool
  names and arguments) within their last 3 turns, and the last turn number with
  an evidence-record call;
- mean distinct passages read, by ending action.

Reads local result files only: no network and no spend.
"""
import collections
import json
import statistics
import sys

RECORD_TOOLS = {"note_relation", "link_passage", "flag_unresolved"}


def turn_signature(turn):
    return tuple(sorted((e["call"]["function"]["name"], e["call"]["function"]["arguments"])
                        for e in turn.get("tool_events") or []))


def tally(path):
    ending_flag = collections.Counter()
    repeat_last3 = n_exhausted = 0
    last_record_turn = collections.Counter()
    distinct_reads = collections.defaultdict(list)
    for line in open(path, encoding="utf-8"):
        row = json.loads(line)
        if row["condition"] != "missing":
            continue
        trace, action = row["result"]["trace"], row["result"]["action"]
        flagged = any("flag_unresolved" in (t.get("tool_calls") or []) for t in trace)
        ending_flag[(action, flagged)] += 1
        if action == "exhausted":
            n_exhausted += 1
            sigs = [turn_signature(t) for t in trace]
            if any(sigs[i] in sigs[:i] for i in range(max(0, len(sigs) - 3), len(sigs))):
                repeat_last3 += 1
            last = max([i + 1 for i, t in enumerate(trace)
                        if set(t.get("tool_calls") or []) & RECORD_TOOLS] or [0])
            last_record_turn[last] += 1
        reads = set()
        for t in trace:
            for e in t.get("tool_events") or []:
                if e["call"]["function"]["name"] == "read":
                    try:
                        reads.add(json.loads(e["call"]["function"]["arguments"])["idx"])
                    except (ValueError, KeyError, TypeError):
                        pass
        distinct_reads[action].append(len(reads))
    print(path)
    print("  (ending, flagged):", dict(sorted(ending_flag.items())))
    print(f"  exhausted: {n_exhausted}; identical turn repeated in last 3: {repeat_last3}")
    print("  last turn with a record call (exhausted; 0 = none):", sorted(last_record_turn.items()))
    print("  mean distinct passages read:",
          {a: round(statistics.mean(v), 1) for a, v in sorted(distinct_reads.items())})


if __name__ == "__main__":
    for p in sys.argv[1:]:
        tally(p)
