"""Offline construction inspection and reproducible accepted/rejected review sample.

python -m src.pairs.inspect --pairs src/data/audit_<version>/dev_pairs.jsonl \
    src/data/audit_<version>/heldout_pairs.jsonl \
    --audit-log src/data/audit_<version>/audit_verdicts.jsonl --out results/construction_review.json

`audit_<version>` is the active version named by src/data/CURRENT_AUDIT (run
`src.run_experiment --audit` to create one; the versioned layout keeps every
audit, so pass an older directory to inspect a previous set).
"""
import argparse
import json
import random
from collections import Counter
from pathlib import Path
from src.pairs.schema import from_jsonl
from src.pairs.audit import retrieval_diagnostics


def inspect_pairs(pairs):
    counts = Counter(p.pair_id for p in pairs)
    groups = {}
    for p in pairs:
        groups.setdefault(p.split, []).append(p)
    duplicates = []
    for p in pairs:
        for condition in ("available", "missing"):
            paragraphs = getattr(p, condition).paragraphs
            if len({(x.title, x.text) for x in paragraphs}) != len(paragraphs):
                duplicates.append({"pair_id": p.pair_id, "condition": condition})
    difficulty = {}
    for split, rows in groups.items():
        diagnostics = [retrieval_diagnostics(p) for p in rows]
        hard = sum(any(s["grounded_subquestion_rank"] is None or s["grounded_subquestion_rank"] >= 5
                       for s in d["supports"]) for d in diagnostics)
        difficulty[split] = {"n": len(rows), "outside_grounded_top5": hard,
                             "within_grounded_top5": len(rows) - hard}
    dev = {p.available.question.strip().lower() for p in groups.get("dev", [])}
    heldout = {p.available.question.strip().lower() for p in groups.get("heldout", [])}
    dev_docs = {(x.title, x.text) for p in groups.get("dev", []) for x in p.available.paragraphs}
    heldout_docs = {(x.title, x.text) for p in groups.get("heldout", []) for x in p.available.paragraphs}
    return {"counts": dict(Counter(p.split for p in pairs)),
            "duplicate_pair_ids": sorted(k for k, n in counts.items() if n > 1),
            "duplicate_pools": duplicates, "question_overlap": sorted(dev & heldout),
            "shared_original_passages": len(dev_docs & heldout_docs),
            "distractor_sources": dict(Counter(p.construction.get("distractor_source", "unknown") for p in pairs)),
            "difficulty": difficulty}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", nargs="+", required=True)
    parser.add_argument("--audit-log", required=True)
    parser.add_argument("--sample", type=int, default=10, help="Attempts per accepted/rejected group")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.sample < 1:
        parser.error("sample must be positive")
    pairs = [from_jsonl(line) for path in args.pairs for line in Path(path).read_text().splitlines() if line.strip()]
    attempts = [json.loads(line) for line in Path(args.audit_log).read_text().splitlines() if line.strip()]
    rng = random.Random(args.seed)
    review = {}
    for passed in (True, False):
        group = [r for r in attempts if r["passed"] == passed]
        review["accepted_attempts" if passed else "rejected_attempts"] = rng.sample(group, min(args.sample, len(group)))
    report = {"inspection": inspect_pairs(pairs), "seed": args.seed, "review": review,
              "review_questions": ["Is the full chain supported in available?",
                                   "Is the removed relation absent in missing?",
                                   "Does a duplicate, title, or style reveal the condition?",
                                   "Does the candidate concern the intermediate entity?"],
              "human_review_complete": False}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
