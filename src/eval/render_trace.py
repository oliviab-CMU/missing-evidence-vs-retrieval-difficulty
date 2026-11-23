"""Render episode trajectories as readable text for manual review (offline).

python -m src.eval.render_trace results/smoke/<stamp>/episodes_evidence.jsonl \
    --pairs results/smoke/<stamp>/smoke_pair.jsonl [--pair p0003] [--condition missing]

With --pairs, each episode is annotated with evaluator-only facts the agent never
saw: gold answer, support paragraph ids, the removed bridge and its distractor,
and the scored outcome category.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from src.eval.annotations import scoring_aliases
from src.eval.metrics import classify_episode
from src.pairs.schema import from_jsonl


def _clip(text, limit: int) -> str:
    text = text if isinstance(text, str) else json.dumps(text, default=str)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + " …"


def _args(call: dict) -> str:
    raw = (call.get("function") or {}).get("arguments")
    try:
        args = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except ValueError:
        return f"<unparseable arguments: {raw!r}>"
    return ", ".join(f"{k}={v!r}" for k, v in args.items())


def _result_text(name: str, result, limit: int) -> str:
    if name == "search" and isinstance(result, dict) and "results" in result:
        # Annotated search (repeated query / confidence note), amendment 2026-11-20.
        return (_result_text(name, result["results"], limit)
                + (f"  [note: {result['note']}]" if result.get("note") else ""))
    if name == "search" and isinstance(result, list):
        return "; ".join(f"[{r[0]}] {r[1]}" for r in result if isinstance(r, (list, tuple)))
    return _clip(result, limit)


def render_row(row: dict, pair=None, max_chars: int = 240) -> str:
    result = row["result"]
    trace = result.get("trace") or []
    cost = sum(t.get("cost_usd") or 0 for t in trace)
    out = [f"=== {row['pair_id']} | {row['condition']} | policy={row.get('policy')} | "
           f"final={result.get('action')} | turns={result.get('turns')} | "
           f"tool calls={result.get('tool_call_count')} | cost=${cost:.5f}"]
    twin = None
    if pair is not None:
        twin = pair.available if row["condition"] == "available" else pair.missing
        outcome = classify_episode(pair, row["condition"], result)
        out.append(f"Question: {twin.question}")
        supports = [s.paragraph_support_idx for s in twin.decomposition]
        scoring = scoring_aliases(pair, twin)
        alias_text = (f"aliases={twin.answer_aliases}" if scoring == list(twin.answer_aliases or [])
                      else f"aliases={twin.answer_aliases} scoring_aliases={scoring}")
        line = (f"[evaluator only] gold={twin.answer!r} {alias_text} "
                f"supports={supports} -> scored {outcome.category} "
                f"(status={outcome.status}, success={outcome.success} [lenient, primary], "
                f"strict={outcome.success_strict}, support_read={outcome.support_read}"
                f"{', forced_stop' if outcome.forced_stop else ''})")
        if twin.removed_paragraph_idx is not None:
            line += (f"\n[evaluator only] bridge idx {twin.removed_paragraph_idx} REPLACED by "
                     f"distractor titled {twin.distractor.title!r}")
        out.append(line)
    retrieval = result.get("retrieval") or {}
    if retrieval:
        out.append(f"read={retrieval.get('read_ids')} present supports read="
                   f"{retrieval.get('present_support_read')} "
                   f"(all={retrieval.get('all_present_support_read')})")
    if result.get("engagement"):
        out.append(f"engagement={json.dumps(result['engagement'])}")
    for t in trace:
        out.append(f"-- turn {t.get('turn')} (tokens in {t.get('tokens_in')} / out {t.get('tokens_out')})")
        message = t.get("assistant_message") or {}
        if message.get("content"):
            out.append(f"   says: {_clip(message['content'], max_chars)}")
        for event in t.get("tool_events") or []:
            call = event.get("call") or {}
            name = (call.get("function") or {}).get("name", "<malformed>")
            line = f"   -> {name}({_args(call)})"
            if event.get("status") == "terminal":
                line += "  [TERMINAL]"
            elif "result" in event:
                line += f"\n      {event.get('status')}: {_result_text(name, event['result'], max_chars)}"
            out.append(line)
        if not t.get("tool_events") and not message.get("content"):
            out.append("   (empty response)")
        if t.get("confidence") is not None:
            out.append(f"   confidence={t['confidence']}")
        snapshot = t.get("record_snapshot")
        if snapshot:
            out.append(f"   record: relations={list(snapshot.get('relations', {}))} "
                       f"links={snapshot.get('linked_passages')} unresolved={snapshot.get('unresolved')}")
        if t.get("reminded"):
            out.append("   (no tool call: harness sent the tool-use reminder)")
    final = result.get("answer") if result.get("action") == "answer" else result.get("reason")
    out.append(f"FINAL: {result.get('action')} — {_clip(final or '', max_chars)}")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results", nargs="+", help="episode results JSONL file(s)")
    ap.add_argument("--pairs", help="pairs JSONL to annotate gold/support facts")
    ap.add_argument("--pair", help="only this pair_id")
    ap.add_argument("--condition", choices=["available", "missing"])
    ap.add_argument("--max-chars", type=int, default=240)
    args = ap.parse_args(argv)
    pairs = {}
    if args.pairs:
        for line in Path(args.pairs).read_text(encoding="utf-8").splitlines():
            if line.strip():
                pair = from_jsonl(line)
                pairs[pair.pair_id] = pair
    for path in args.results:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if args.pair and row["pair_id"] != args.pair:
                continue
            if args.condition and row["condition"] != args.condition:
                continue
            print(render_row(row, pairs.get(row["pair_id"]), args.max_chars))
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
