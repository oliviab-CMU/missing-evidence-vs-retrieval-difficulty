"""Closed-book (retrieval-off) probe on a frozen pair set: a per-pair
memorization covariate (ablation plan E1.5).

Each pair's twins share one question and gold answer, so one call per pair
asks the model with no tools and no documents. A pair the model answers
closed-book can be solved from parametric memory, so an agent "answering" its
missing twin may be recognition, not retrieval. The flag is a covariate for
feature-outcome analysis (E5.2); it never enters an agent prompt.

The prompt is the 2026-11-17 probe's verbatim (docs/execution_docs/
retrieval-off-probe.md), so rates stay comparable with that screen.

This is an explicit untracked diagnostic (like --pilot): it writes a local
JSONL plus summary and spends roughly one short call per pair. Rows are written
and flushed as each call finishes, so an interrupted run keeps its completed
rows (the summary is written only at the end).

    python -m src.eval.closed_book --pairs src/data/audit_<v>/dev_pairs.jsonl \
        [--model-config SAIL] [--out results/closed_book/<name>.jsonl]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from src.eval.annotations import annotations_sha256, answer_matches
from src.eval.parallel import call_cost, map_in_order
from src.pairs.schema import Pair

SYSTEM_PROMPT = ("Answer the question with only the short final answer. No tools, "
                 "no documents are available. If you truly cannot determine the "
                 "answer, reply exactly: UNKNOWN.")


def run_closed_book(pairs: list[Pair], llm, progress=None, on_row=None,
                    workers: int = 1, done_rows: list[dict] | None = None) -> list[dict]:
    """One closed-book call per pair; infrastructure errors are recorded, not raised.

    ``progress`` (optional ProgressCounter) is display only. ``on_row(row)`` is
    called as each pair finishes (ok or error) so callers can persist rows
    incrementally. ``workers > 1`` runs calls concurrently; the returned rows
    are in input order, ``on_row`` sees completion order. ``done_rows``
    (``--resume``) are rows already on disk: those pairs are not re-asked and
    their rows fill their input-order slots in the return value."""
    def one(pair):
        twin = pair.available
        row = {"pair_id": pair.pair_id, "musique_id": pair.musique_id,
               "split": pair.split, "hard": pair.hard, "question": twin.question}
        # Cost of THIS call on this thread, including a truncation retry or an
        # attempt that later raised (last_cost_usd counted only the final attempt).
        before = call_cost(llm)
        try:
            msg = llm.chat([{"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": f"Question: {twin.question}"}])
        except Exception as exc:  # recorded so one failure cannot pass as "not memorized"
            row.update(status="error", error=f"{type(exc).__name__}: {exc}",
                       answer=None, strict=None, lenient=None, unknown=None,
                       cost_usd=call_cost(llm) - before)
            return row
        answer = (msg.get("content") or "").strip()
        unknown = answer.upper().strip(" .") == "UNKNOWN"
        # Annotation-aware match (amendment 2026-11-23).
        strict = (not unknown) and answer_matches(answer, pair, twin)
        lenient = (not unknown) and answer_matches(answer, pair, twin, lenient=True)
        row.update(status="ok", answer=answer, strict=strict, lenient=lenient,
                   unknown=unknown, cost_usd=call_cost(llm) - before)
        return row

    def done(row):
        if on_row is not None:
            on_row(row)
        if progress is not None:
            if row["status"] == "ok":
                progress.update(strict=int(row["strict"]), unknown=int(row["unknown"]))
            else:
                progress.update(error=1)

    finished = {r["pair_id"]: r for r in (done_rows or [])}
    todo = [p for p in pairs if p.pair_id not in finished]
    new = iter(map_in_order(todo, one, workers=workers, on_result=done))
    return [finished[p.pair_id] if p.pair_id in finished else next(new) for p in pairs]


def summarize_closed_book(rows: list[dict]) -> dict:
    """Rates over successful calls only; errors are counted and must be zero
    before the covariate is used (an error is not evidence of non-memorization)."""
    ok = [r for r in rows if r["status"] == "ok"]
    summary = {"n": len(rows), "n_ok": len(ok),
               "n_error": len(rows) - len(ok),
               "cost_usd": round(sum(r.get("cost_usd") or 0.0 for r in rows), 6)}
    for key in ("strict", "lenient", "unknown"):
        k = sum(1 for r in ok if r[key])
        summary[key] = {"k": k, "n": len(ok), "rate": (k / len(ok)) if ok else None}
    by_hard = {}
    for label, flag in (("hard", True), ("easy", False)):
        sub = [r for r in ok if r.get("hard") is flag]
        k = sum(1 for r in sub if r["strict"])
        by_hard[label] = {"k": k, "n": len(sub), "rate": (k / len(sub)) if sub else None}
    summary["strict_by_difficulty"] = by_hard
    return summary


def _default_out(model: str) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    safe = model.replace("/", "-").replace(".", "-").lower()
    return Path("results/closed_book") / f"{ts}_{safe}.jsonl"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--pairs", required=True, nargs="+",
                    help="frozen pair JSONL file(s), e.g. dev_pairs.jsonl heldout_pairs.jsonl")
    ap.add_argument("--model-config", default="SAIL",
                    help="env prefix for the model (<PREFIX>_MODEL etc.)")
    ap.add_argument("--out", default=None, help="output JSONL; refused if it exists")
    ap.add_argument("--resume", default=None,
                    help="continue an interrupted run's JSONL: finished pairs are "
                         "kept, errored ones re-asked (see src.eval.resume)")
    ap.add_argument("--workers", type=int, default=1,
                    help="concurrent calls (rows keep input order in the return "
                         "value; the JSONL is in completion order)")
    args = ap.parse_args(argv)
    if args.workers < 1:
        ap.error("--workers must be positive")
    if args.resume and args.out:
        ap.error("--resume continues the given file; do not also pass --out")

    from src.tracking.dotenv import load_dotenv
    from src.agents.llm import LLMClient, LLMConfig
    from src.pairs.freeze import pairs_digest
    from src.run_experiment import load_pairs

    load_dotenv()
    pairs = [p for path in args.pairs for p in load_pairs(path)]
    cfg = LLMConfig.from_env(args.model_config)
    out = Path(args.resume or args.out or _default_out(cfg.model))
    if not args.resume and out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    if args.resume and out.with_suffix(".summary.json").exists():
        raise SystemExit(f"--resume: {out} already finished "
                         f"({out.with_suffix('.summary.json').name} exists)")
    client = LLMClient(cfg)
    meta = {"model": cfg.model, "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens, "pairs_files": args.pairs,
            "truncation_retries": cfg.effective_truncation_retries,
            "timeout_s": cfg.timeout_s, "reasoning_effort": cfg.reasoning_effort,
            "workers": args.workers,
            "pairs_sha256": pairs_digest(pairs), "prompt": SYSTEM_PROMPT,
            "pair_annotations_sha256": annotations_sha256(),
            "diagnostic": "closed_book", "untracked": True}
    resume = None
    if args.resume:
        from src.eval.resume import load_resume, commit_resume
        # `workers` is wall-clock only; it may change between sessions.
        resume = load_resume(out, key=lambda r: r.get("pair_id"),
                             needs_retry=lambda r: r.get("status") == "error",
                             expected_config=meta,
                             ignored_keys=("git_commit", "workers"))
        commit_resume(resume)
        meta = resume.run_config
        print(f"resuming {out}: {len(resume.kept)} pair(s) kept, "
              f"{len(resume.retry)} errored pair(s) to re-ask", file=sys.stderr)
    from src.eval.progress import ProgressCounter
    progress = ProgressCounter(len(pairs) - (len(resume.kept) if resume else 0),
                               f"closed-book {cfg.model}",
                               cost_fn=lambda: client.total_cost_usd)
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"results: {out} (resume with --resume {out})", file=sys.stderr)
    # Rows are written and flushed as each call finishes, so a crash or kill
    # keeps completed (paid) calls. A file without a .summary.json is incomplete.
    with open(out, "a" if resume else "x", encoding="utf-8") as f:
        def write_row(r):
            f.write(json.dumps({**r, "run_config": meta}, ensure_ascii=False) + "\n")
            f.flush()
        rows = run_closed_book(pairs, client, progress=progress, on_row=write_row,
                               workers=args.workers,
                               done_rows=resume.kept if resume else None)
    summary = {**summarize_closed_book(rows), "run_config": meta}
    out.with_suffix(".summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("n", "n_error", "strict", "lenient",
                                             "strict_by_difficulty", "cost_usd")}))
    return 1 if summary["n_error"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
