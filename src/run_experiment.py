"""CLI entry points: audit/freeze pipeline, episode runs, full-context control."""
from __future__ import annotations
import argparse, json, os, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from src.pairs.schema import from_jsonl
from src.pairs.load_musique import load_examples, filter_2hop
from src.pairs.freeze import build_candidates, audit_and_freeze, write_sets
from src.pairs.audit import JudgeClient
from src.agents.llm import LLMConfig, LLMClient, judge_config_from_env
from src.agents.harness import Harness
from src.eval.metrics import classify_episode
from src.eval.report import aggregate
from src.eval.cross_policy import cross_policy_ci, outcome_from_record
from src.eval.full_context import run_full_context
from src.tracking.dotenv import load_dotenv
from src.tracking.run_context import (build_run_context, confirm_untracked,
                                      write_meta, UntrackedRunError)
from src.tracking.wandb_tracker import make_tracker

def load_pairs(path: str):
    lines = Path(path).read_text(encoding="utf-8").strip().splitlines()
    return [from_jsonl(l) for l in lines if l]

class LLMJudge(JudgeClient):
    def __init__(self, client: LLMClient):
        self.client = client
    @property
    def total_cost_usd(self):
        """Audit cost ledger lives on the wrapped client; expose it to callers."""
        return self.client.total_cost_usd
    def complete(self, system: str, user: str) -> str:
        # Route through LLMClient.chat so judge calls get retries + token
        # accounting on the judge's own client (separate from episode budget).
        msg = self.client.chat(
            [{"role": "system", "content": system},
             {"role": "user", "content": user}],
            response_format={"type": "json_object"})
        return msg.get("content") or ""

# Category renamed at the logging boundary (code term -> proposal term); the
# summary uses the same rename, so per-episode and summary keys stay aligned.
_CATEGORY_RENAMES = {"premature_refusal": "premature_abstention"}


def _episode_counts(outcomes) -> dict:
    counts = Counter(_CATEGORY_RENAMES.get(o.category, o.category)
                     for o in outcomes)
    acts = Counter(o.action for o in outcomes)
    return {"episode": len(outcomes),
            **{f"categories/{k}": v for k, v in counts.items()},
            **{f"action/{k}": v for k, v in acts.items()}}


def resolve_tracking(args, cfg, fingerprint_seed):
    """Build run context, enforce the untracked-run guard, and make a tracker.

    Episode runs only: callers return before this for --audit/--full-context.
    """
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    cost_known = cfg.price_in is not None and cfg.price_out is not None
    defaults = {"max_turns": 15, "confidence_threshold": 0.3, "patience": 2,
                # seed defaults to 0; without this every default run would be
                # tagged seed0. Only non-zero seeds are variants.
                "seed": 0,
                # cost_known is derived, not tunable; mirroring it in defaults
                # keeps it out of the variant tags in the run name.
                "cost_known": cost_known}
    params = {"max_turns": 15, "seed": args.seed, "cost_known": cost_known}
    interactive = args.interactive  # None => build_run_context resolves via TTY
    try:
        ctx = build_run_context(
            model=cfg.model, provider=args.model_config, policy=args.policy,
            split=args.split, seed=args.seed, params=params, defaults=defaults,
            timestamp=timestamp, interactive=interactive)
    except UntrackedRunError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise SystemExit(1)
    # build_run_context got the tri-state; confirm_untracked needs a real bool
    # (None is falsy and would silently decline the prompt on a real TTY).
    can_prompt = interactive if interactive is not None else sys.stdin.isatty()
    if ctx.wandb_available is False and not confirm_untracked(can_prompt):
        print("Aborted: run without wandb tracking declined.", file=sys.stderr)
        raise SystemExit(1)
    # Provenance for the frozen pair set; kept out of params so it cannot
    # produce a variant tag in the run name.
    ctx.config["fingerprint_seed"] = fingerprint_seed
    write_meta(ctx)  # hard failure here (OSError propagates) — before episodes
    tracker = make_tracker(ctx)
    # wandb key present but unusable (bad/expired key, 401): WandbTracker
    # degrades to a no-op at init. That is the same credit risk as no key at
    # all, so re-apply the untracked-run protection before any episode starts.
    if tracker.degraded and not confirm_untracked(can_prompt):
        print("Aborted: untracked run declined "
              "(wandb initialization failed).", file=sys.stderr)
        raise SystemExit(1)
    return ctx, tracker


def _fingerprint_seed(path: str = "src/data/pairs_fingerprint.json") -> int | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("seed")
    except (OSError, ValueError):
        return None


def _read_results(path: str) -> list[dict]:
    """Read an episode-loop results JSONL file; SystemExit if absent/empty."""
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"compare results file not found: {path}")
    records = [json.loads(line) for line in
               p.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not records:
        raise SystemExit(f"compare results file is empty: {path}")
    return records


def _compare(path_a: str, path_b: str, pairs) -> dict:
    """Cross-policy paired CI per condition over two results files.

    Runs offline: no tracker, no model client, no network.
    """
    by_id = {p.pair_id: p for p in pairs}
    outs = {}
    for path in (path_a, path_b):
        classified = []
        for rec in _read_results(path):
            pair = by_id.get(rec["pair_id"])
            if pair is None:
                raise SystemExit(
                    f"pair_id {rec['pair_id']!r} in {path} is not in the pairs "
                    f"file — pass the matching --pairs")
            classified.append(outcome_from_record(pair, rec["condition"],
                                                  rec["result"]))
        outs[path] = classified
    a_out, b_out = outs[path_a], outs[path_b]
    return {"cross_policy": [cross_policy_ci(a_out, b_out, cond)
                             for cond in ("available", "missing")]}


def main():
    load_dotenv()
    raise SystemExit(main_parsed(sys.argv[1:], env=dict(os.environ)))


def main_parsed(argv: list[str], env: dict) -> int:
    # Test seam: `env` supplies defaults for keys not already in the process
    # environment (real environment always wins, matching load_dotenv).
    for k, v in env.items():
        os.environ.setdefault(k, v)
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--n", type=int, default=1400)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--pairs", type=str, default="src/data/dev_pairs.jsonl")
    ap.add_argument("--policy", type=str, default="evidence",
                    choices=["standard", "confidence", "evidence"])
    ap.add_argument("--model-config", type=str, default="SAIL")
    ap.add_argument("--split", type=str, default="dev")
    ap.add_argument("--full-context", action="store_true")
    ap.add_argument("--out", type=str, default=None)
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--compare-a", type=str, default=None)
    ap.add_argument("--compare-b", type=str, default=None)
    ap.add_argument("--allow-untracked", action="store_true")
    ap.add_argument("--interactive", dest="interactive",
                    action="store_true", default=None)
    ap.add_argument("--no-interactive", dest="interactive",
                    action="store_false")
    args = ap.parse_args(argv)
    if args.allow_untracked:
        os.environ["ALLOW_UNTRACKED"] = "1"

    if args.compare:
        # Offline analysis path: no model client, no tracker, and deliberately
        # before the audit-fingerprint gate (comparing existing results must
        # never require re-running the audit or wandb).
        if not args.compare_a or not args.compare_b:
            raise SystemExit("--compare requires both --compare-a and --compare-b")
        print(json.dumps(_compare(args.compare_a, args.compare_b,
                                  load_pairs(args.pairs))))
        return 0

    cfg = LLMConfig.from_env(args.model_config)
    client = LLMClient(cfg)

    if args.audit:
        # Gate verdicts must not come from the model under test: a judge that
        # shares the agent's model shares its blindspots and biases the frozen
        # set toward what that model happens to get right.
        judge_cfg, judge_separate = judge_config_from_env(cfg)
        if not judge_separate:
            print("WARNING: audit uses the same model as the agent "
                  "(JUDGE_* unset or incomplete) — gate verdicts share the "
                  "agent's blindspots", file=sys.stderr)
        judge_client = LLMClient(judge_cfg)
        judge = LLMJudge(judge_client)
        examples = filter_2hop(load_examples())
        cands = build_candidates(examples, seed=args.seed, n_pairs=args.n)
        # No judge_cost snapshot here: the judge spends during the audit, so
        # audit_and_freeze reads the ledger after the gates have run (LLMJudge
        # exposes the wrapped client's total_cost_usd for that read).
        result = audit_and_freeze(cands, judge, dev_n=100,
                                  heldout_n=250, seed=args.seed)
        write_sets(result, "src/data")
        # Persist rejected pairs so gate failures are reported, not silently dropped.
        Path("src/data/rejected_pairs.json").write_text(
            json.dumps(result.rejected, indent=2), encoding="utf-8")
        print(json.dumps(result.fingerprint))
        return 0

    if not Path("src/data/pairs_fingerprint.json").exists():
        raise SystemExit("pairs_fingerprint.json missing — run --audit first (spec: no episodes before audit)")
    pairs = load_pairs(args.pairs)
    out_path = Path(args.out or f"results/{args.split}_{args.policy}.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.full_context:
        fc = run_full_context(pairs, client)
        with open(out_path, "w", encoding="utf-8") as f:
            for r in fc:
                f.write(json.dumps(r, default=str) + "\n")
        print(f"wrote {len(fc)} full-context results to {out_path}")
        return 0

    # --- tracking setup: guard, meta, tracker (episode runs only) ---
    ctx, tracker = resolve_tracking(args, cfg, _fingerprint_seed())

    outcomes = []
    episode_idx = 0
    sp = out_path.with_name(f"summary_{args.split}_{args.policy}.json")
    # Artifacts known before the loop so a mid-run crash can still close the
    # wandb run; finish() skips paths that do not exist yet (summary).
    artifact_paths = [str(out_path), str(sp)]
    finished = False
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            for pair in pairs:
                harness = Harness(client, policy=args.policy, model=cfg.model,
                                  seed=args.seed)
                for condition in ("available", "missing"):
                    twin = pair.available if condition == "available" else pair.missing
                    episode_id = f"{pair.pair_id}_{condition}"
                    harness.episode_id = episode_id
                    result = harness.run_episode(twin)
                    f.write(json.dumps({"pair_id": pair.pair_id, "condition": condition,
                                        "policy": args.policy, "result": result,
                                        "model": cfg.model, "seed": args.seed,
                                        "run_id": ctx.run_id, "episode_id": episode_id,
                                        "total_cost_usd": client.total_cost_usd},
                                       default=str) + "\n")
                    outcomes.append(classify_episode(pair, condition, result))
                    episode_idx += 1
                    tracker.log_episode(episode_idx, _episode_counts(outcomes))
        summary = aggregate(outcomes, pairs)
        sp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        tracker.log_summary(summary, {"total_cost_usd": client.total_cost_usd,
                                       "total_tokens_in": client.total_tokens_in,
                                       "total_tokens_out": client.total_tokens_out})
        finished = True  # set before the call: finish runs at most once
        tracker.finish(artifact_paths)
        print(json.dumps(summary["within_condition_paired_ci"]))
        return 0
    finally:
        # Crash mid-run: close the wandb run with whatever artifacts exist.
        if not finished:
            tracker.finish(artifact_paths)

if __name__ == "__main__":
    main()
