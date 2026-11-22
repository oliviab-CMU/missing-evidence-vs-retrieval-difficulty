"""Spend of episode-results JSONL files, computed correctly.

Each row's ``episode_cost_usd`` is that episode's own spend, so a run's cost is
their sum. ``total_cost_usd`` is the client's RUNNING total when the row was
written. Summing it counts early episodes once per later row (2026-11-21: the
trial-pair pilot was reported as $23.52 when it cost about $0.95). Files written
before ``episode_cost_usd`` existed fall back to their largest running total,
which is the run's final spend.

    python -m src.eval.cost results/pilot/*.jsonl
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path


def run_cost(rows: list[dict]) -> dict:
    """Spend of one run's rows: {"cost_usd", "method", "episodes"}."""
    if not rows:
        return {"cost_usd": 0.0, "method": "empty", "episodes": 0}
    if all(isinstance(r.get("episode_cost_usd"), (int, float)) for r in rows):
        return {"cost_usd": sum(r["episode_cost_usd"] for r in rows),
                "method": "sum_of_episode_cost", "episodes": len(rows)}
    running = [r["total_cost_usd"] for r in rows
               if isinstance(r.get("total_cost_usd"), (int, float))]
    return {"cost_usd": max(running) if running else None,
            "method": "legacy_final_running_total", "episodes": len(rows)}


def file_cost(path: str | Path) -> dict:
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()]
    return {"file": str(path), **run_cost(rows)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    args = ap.parse_args(argv)
    total = 0.0
    for path in args.files:
        c = file_cost(path)
        total += c["cost_usd"] or 0.0
        print(f"${(c['cost_usd'] or 0):8.4f}  {c['episodes']:4d} eps  {c['method']:27}  {path}")
    print(f"${total:8.4f}  total over {len(args.files)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
