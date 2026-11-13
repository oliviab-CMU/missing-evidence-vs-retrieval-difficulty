"""CLI entry points: audit/freeze pipeline, episode runs, full-context control."""
from __future__ import annotations
import argparse, contextlib, json, os, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from src.pairs.schema import from_jsonl
from src.pairs.load_musique import load_examples, filter_2hop
from src.pairs.freeze import build_candidates, audit_and_freeze, pairs_digest, write_sets
from src.pairs.audit import JudgeClient
from src.agents.llm import LLMConfig, LLMClient, judge_config_from_env
from src.agents.model_registry import models_from_env, resolve, ModelRegistryError
from src.agents.harness import Harness
from src.eval.metrics import classify_episode
from src.eval.report import aggregate, engagement_summary
from src.eval.cross_policy import cross_policy_ci
from src.eval.full_context import run_full_context
from src.tracking.dotenv import load_dotenv
from src.tracking.run_context import (build_run_context, confirm_untracked,
                                      sanitize_model, write_meta,
                                      UntrackedRunError)
from src.tracking.wandb_tracker import make_tracker, NullTracker, CATEGORY_RENAMES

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
def _episode_counts(outcomes) -> dict:
    counts = Counter(CATEGORY_RENAMES.get(o.category, o.category)
                     for o in outcomes)
    acts = Counter(o.action for o in outcomes)
    return {"episode": len(outcomes),
            **{f"categories/{k}": v for k, v in counts.items()},
            **{f"action/{k}": v for k, v in acts.items()}}


def resolve_tracking(args, cfg, fingerprint_seed):
    """Build run context, enforce the untracked-run guard, and make a tracker.

    Episode runs only: callers return before this for --audit. --full-context
    also goes through here so the untracked-run guard applies to it.
    """
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    cost_known = cfg.price_in is not None and cfg.price_out is not None
    defaults = {"max_turns": 15, "confidence_threshold": 0.3,
                "evidence_patience": 2, "conf_patience": 2,
                # seed defaults to 0; without this every default run would be
                # tagged seed0. Only non-zero seeds are variants.
                "seed": 0,
                # Sampling defaults mirror LLMConfig; at default there is no
                # tag, matching the seed convention above.
                "temperature": 0.0, "max_tokens": 1024, "api_seed": None,
                # cost_known is derived, not tunable; mirroring it in defaults
                # keeps it out of the variant tags in the run name.
                "cost_known": cost_known}
    params = {"max_turns": 15,
              "confidence_threshold": args.confidence_threshold,
              "evidence_patience": args.evidence_patience,
              "conf_patience": args.conf_patience,
              "seed": args.seed,
              "temperature": cfg.temperature, "max_tokens": cfg.max_tokens,
              "api_seed": cfg.api_seed, "cost_known": cost_known}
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


def _validate_model_in_registry(prefix: str, model: str) -> None:
    """If `<PREFIX>_MODELS` is configured, the selected model must be an entry.

    The serve side resolves parsers from this registry; validating the run side
    against it keeps one source of truth for valid ids. Unset registry = no-op
    (providers like SAIL need no self-hosted parser).
    """
    if not models_from_env(prefix):
        return
    try:
        resolve(prefix, model)
    except ModelRegistryError as e:
        raise SystemExit(str(e))


def _fingerprint_seed(path: str = "src/data/pairs_fingerprint.json") -> int | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("seed")
    except (OSError, ValueError):
        return None


def _verify_frozen_pairs(pairs, split: str,
                         fingerprint_path: str = "src/data/pairs_fingerprint.json") -> None:
    """Refuse a run whose pair set is not the set the audit froze.

    Two independent checks, because `--pairs` and `--split` are separate flags:

    1. Every pair's own `split` field must equal `--split`. The default
       `--pairs` is dev_pairs.jsonl regardless of `--split`, so a heldout run
       that forgot `--pairs` would silently evaluate dev pairs and label the
       output heldout.
    2. The loaded set's digest must match the frozen fingerprint. That catches
       a hand-edited or regenerated pair file, and any `--pairs` pointing
       somewhere else.
    """
    mismatched = [p.pair_id for p in pairs if p.split != split]
    if mismatched:
        raise SystemExit(
            f"{len(mismatched)} pair(s) in --pairs are not part of the "
            f"{split!r} split (e.g. {mismatched[:3]}). Pass "
            f"--pairs src/data/{split}_pairs.jsonl, or the matching --split.")
    try:
        fp = json.loads(Path(fingerprint_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fp = {}
    expected = (fp.get("split_sha256") or {}).get(split)
    if expected is None:
        # Fingerprints written before per-split digests existed: the split-field
        # check above still holds, and requiring a re-audit would cost credits.
        return
    if pairs_digest(pairs) != expected:
        raise SystemExit(
            f"--pairs does not match the frozen {split} set recorded in "
            f"{fingerprint_path}. Re-run --audit (spends judge credits) or "
            f"point --pairs at the frozen file.")


class EpisodeErrorStreak(RuntimeError):
    """Raised when consecutive episodes fail; the run is systemically broken."""


# Spec-fixed threshold: five consecutive episode errors mean the run is broken.
_MAX_CONSECUTIVE_ERRORS = 5


def run_episodes(pairs, client, policy: str, model: str, seed: int,
                 out_path: Path | None, tracker, run_id: str,
                 confidence_threshold: float = 0.3,
                 evidence_patience: int = 2, conf_patience: int = 2):
    """Run every twin of every pair, write the results JSONL, log each episode.

    Shared by the main episode path and --pilot (which passes a NullTracker).
    ``out_path=None`` skips writing (--calibrate only needs the aggregates).
    Returns ``(outcomes, episode_results)`` where ``episode_results`` are the
    raw per-episode result dicts (engagement telemetry lives there).

    Per-episode isolation (Decision 4) must not launder a systemic failure: a
    wrong key or an unloaded model makes *every* episode fail. After
    ``_MAX_CONSECUTIVE_ERRORS`` failures in a row, raise ``EpisodeErrorStreak``
    instead of finishing the run and reporting 0% success as a finding.
    """
    outcomes = []
    episode_results = []
    episode_idx = 0
    error_streak = 0
    last_error = None
    # --calibrate passes out_path=None: it only needs the aggregates.
    handle = (open(out_path, "w", encoding="utf-8") if out_path is not None
              else contextlib.nullcontext())
    with handle as f:
        for pair in pairs:
            harness = Harness(client, policy=policy, model=model, seed=seed,
                              confidence_threshold=confidence_threshold,
                              evidence_patience=evidence_patience,
                              conf_patience=conf_patience)
            for condition in ("available", "missing"):
                twin = pair.available if condition == "available" else pair.missing
                episode_id = f"{pair.pair_id}_{condition}"
                harness.episode_id = episode_id
                try:
                    result = harness.run_episode(twin)
                except Exception as e:
                    # One episode's crash must not abort the whole run: record a
                    # terminal "error" outcome and continue (classify_episode
                    # maps it to the "error" category).
                    result = {"action": "error", "answer": None,
                              "reason": str(e) or type(e).__name__,
                              "turns": 0, "trace": [], "engagement": None,
                              "confidence_unreported_turns": 0,
                              "episode_id": episode_id,
                              "model": model, "seed": seed, "search_steps": 0}
                if result.get("action") == "error":
                    error_streak += 1
                    last_error = result.get("reason")
                else:
                    error_streak = 0
                episode_results.append(result)
                if f is not None:
                    f.write(json.dumps({"pair_id": pair.pair_id, "condition": condition,
                                        "policy": policy, "result": result,
                                        "model": model, "seed": seed,
                                        "run_id": run_id, "episode_id": episode_id,
                                        "total_cost_usd": client.total_cost_usd},
                                       default=str) + "\n")
                outcomes.append(classify_episode(pair, condition, result))
                episode_idx += 1
                tracker.log_episode(episode_idx, _episode_counts(outcomes))
                if error_streak >= _MAX_CONSECUTIVE_ERRORS:
                    # Rows already written stay on disk for diagnosis; the run
                    # itself stops rather than reporting a whole set of errors
                    # as a 0%-success result.
                    raise EpisodeErrorStreak(
                        f"{error_streak} consecutive episode errors; last: "
                        f"{last_error}. Check the provider credentials, base "
                        f"URL, and model id before re-running.")
    return outcomes, episode_results


def _pilot(args, cfg, client) -> int:
    """Credit-light diagnostic: small subset, local logging, no tracking.

    Deliberately skips the untracked-run guard (resolve_tracking, meta, wandb):
    a pilot is explicitly allowed to be untracked. It reads the frozen
    --pairs file (audit runs first). Output is
    ``results/pilot/<policy>_<split>_<model>_<timestamp>.jsonl``.
    """
    if not Path(args.pairs).is_file():
        raise SystemExit(f"pairs file not found: {args.pairs} — run --audit first, or pass --pairs")
    pairs = load_pairs(args.pairs)
    # Verify before slicing: --n is a view of the frozen set, not a new set.
    _verify_frozen_pairs(pairs, args.split)
    os.environ["ALLOW_UNTRACKED"] = "1"
    print("pilot run: credit-light diagnostic, local logging only")
    pairs = pairs[:args.n]
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    # Model name in the filename: pilots for two models in the same second
    # must not overwrite each other.
    out_path = Path(f"results/pilot/{args.policy}_{args.split}_"
                    f"{sanitize_model(cfg.model)}_{timestamp}.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        outcomes, episode_results = run_episodes(
            pairs, client, policy=args.policy, model=cfg.model, seed=args.seed,
            out_path=out_path, tracker=NullTracker(), run_id="pilot",
            confidence_threshold=args.confidence_threshold,
            evidence_patience=args.evidence_patience,
            conf_patience=args.conf_patience)
    except EpisodeErrorStreak as e:
        raise SystemExit(f"pilot ABORTED: {e}")
    summary = aggregate(outcomes, pairs)
    engagement = engagement_summary(episode_results)
    print(json.dumps(summary["within_condition_paired_ci"]))
    print(json.dumps(engagement))
    return 0


def _parse_grid(raw: str) -> list[float]:
    try:
        values = [float(v) for v in raw.split(",") if v.strip()]
    except ValueError:
        raise SystemExit(f"--threshold-grid must be comma-separated floats: {raw!r}")
    if not values:
        raise SystemExit("--threshold-grid must contain at least one value")
    return values


def _calibrate(args, cfg, client) -> int:
    """Sweep confidence_threshold; print + persist per-threshold diagnostics.

    No wandb and no untracked-run guard, but the same split/digest gate as the
    main path: a diagnostic must not evaluate mislabeled pairs either.
    """
    if args.policy != "confidence":
        raise SystemExit("--calibrate requires --policy confidence")
    if not Path(args.pairs).is_file():
        raise SystemExit(f"pairs file not found: {args.pairs} — run --audit first, or pass --pairs")
    pairs = load_pairs(args.pairs)
    # Verify before slicing: --n is a view of the frozen set, not a new set.
    _verify_frozen_pairs(pairs, args.split)
    pairs = pairs[:args.n]
    table = {}
    for threshold in _parse_grid(args.threshold_grid):
        try:
            outcomes, episode_results = run_episodes(
                pairs, client, policy="confidence", model=cfg.model,
                seed=args.seed, out_path=None, tracker=NullTracker(),
                run_id="calibrate", confidence_threshold=threshold,
                evidence_patience=args.evidence_patience,
                conf_patience=args.conf_patience)
        except EpisodeErrorStreak as e:
            # Abort the whole sweep: a systemic failure would otherwise
            # produce a table of equally broken thresholds.
            raise SystemExit(f"calibration ABORTED at threshold {threshold:g}: {e}")
        summary = aggregate(outcomes, pairs)
        table[f"{threshold:g}"] = {
            "available": summary["by_condition"]["available"],
            "missing": summary["by_condition"]["missing"],
            "engagement": engagement_summary(episode_results),
        }
    payload = json.dumps(table)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    cal_path = Path(f"results/pilot/calibration_{sanitize_model(cfg.model)}"
                    f"_{timestamp}.json")
    cal_path.parent.mkdir(parents=True, exist_ok=True)
    cal_path.write_text(json.dumps(table, indent=2), encoding="utf-8")
    print(payload)
    return 0


def _read_results(path: str) -> list[dict]:
    """Read an episode-loop results JSONL file; SystemExit if absent/empty.

    Each record's ``condition`` is validated here: a typo would otherwise be
    silently filtered out by the per-condition cross-policy pairing, yielding
    an ``n_pairs: 0`` row instead of an error.
    """
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"compare results file not found: {path}")
    records = []
    for lineno, line in enumerate(
            p.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        rec = json.loads(line)
        condition = rec.get("condition")
        if condition not in ("available", "missing"):
            raise SystemExit(
                f"compare results file {path} line {lineno}: invalid "
                f"condition {condition!r} (expected 'available' or 'missing')")
        records.append(rec)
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
            classified.append(classify_episode(pair, rec["condition"],
                                               rec["result"]))
        outs[path] = classified
    a_out, b_out = outs[path_a], outs[path_b]
    return {"cross_policy": [cross_policy_ci(a_out, b_out, cond)
                             for cond in ("available", "missing")],
            "cross_policy_lenient": [cross_policy_ci(a_out, b_out, cond,
                                                     metric="lenient")
                                     for cond in ("available", "missing")]}


def main():
    load_dotenv()
    raise SystemExit(main_parsed(sys.argv[1:], env=dict(os.environ)))


def _same_model(a: str, b: str) -> bool:
    """True if two model ids name the same model.

    Ignores case, separator style, and a provider path prefix: ``Qwen/Qwen3.5-9B``
    and ``qwen3_5_9b`` are the same model. A raw ``==`` would miss that and let
    an audit quietly run on the agents' own model family.
    """
    def norm(m: str) -> str:
        return sanitize_model(m.strip().rsplit("/", 1)[-1])
    return norm(a) == norm(b)


def main_parsed(argv: list[str], env: dict) -> int:
    # Test seam: `env` supplies defaults for keys not already in the process
    # environment (real environment always wins, matching load_dotenv).
    for k, v in env.items():
        os.environ.setdefault(k, v)
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", action="store_true")
    # None sentinel: --pilot/--calibrate default --n to 20, everything else 1400.
    ap.add_argument("--n", type=int, default=None)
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
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--threshold-grid", type=str, default="0.2,0.3,0.4,0.5")
    # Harness stopping knobs. --calibrate ignores --confidence-threshold: its
    # grid owns that value (the flag only applies to pilot/main runs).
    ap.add_argument("--confidence-threshold", type=float, default=0.3)
    ap.add_argument("--evidence-patience", type=int, default=2)
    ap.add_argument("--conf-patience", type=int, default=2)
    ap.add_argument("--allow-untracked", action="store_true")
    # Escape hatch for the audit judge guard: records judge_shared=true in the
    # frozen fingerprint so a shared-model gate is visible in the artifacts.
    ap.add_argument("--allow-shared-judge", action="store_true")
    ap.add_argument("--interactive", dest="interactive",
                    action="store_true", default=None)
    ap.add_argument("--no-interactive", dest="interactive",
                    action="store_false")
    args = ap.parse_args(argv)
    if args.n is None:
        # --audit needs a candidate budget; pilot/calibrate are small diagnostics.
        # Main and --full-context runs default to all pairs in --pairs.
        if args.audit:
            args.n = 1400
        elif args.pilot or args.calibrate:
            args.n = 20
    if args.allow_untracked:
        os.environ["ALLOW_UNTRACKED"] = "1"
    # Checked before the client is built so the intended message wins even in
    # an environment with no provider credentials configured.
    if args.calibrate and args.policy != "confidence":
        raise SystemExit("--calibrate requires --policy confidence")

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
    _validate_model_in_registry(args.model_config, cfg.model)
    client = LLMClient(cfg)

    if args.audit:
        # Gate verdicts must not come from the model under test: a judge that
        # shares the agent's model shares its blindspots and biases the frozen
        # set toward what that model happens to get right.
        judge_cfg, judge_separate = judge_config_from_env(cfg)
        same_model = _same_model(judge_cfg.model, cfg.model)
        judge_shared = (not judge_separate) or same_model
        if judge_shared:
            if not args.allow_shared_judge:
                raise SystemExit(
                    "audit judge shares the agent's model — set JUDGE_BASE_URL/"
                    "JUDGE_API_KEY/JUDGE_MODEL to a different model, or pass "
                    "--allow-shared-judge (records judge_shared=true).")
            print("WARNING: auditing with the agent's own model family — "
                  "gate verdicts share its blindspots", file=sys.stderr)
        judge_client = LLMClient(judge_cfg)
        judge = LLMJudge(judge_client)
        examples = filter_2hop(load_examples())
        cands = build_candidates(examples, seed=args.seed, n_pairs=args.n)
        # No judge_cost snapshot here: the judge spends during the audit, so
        # audit_and_freeze reads the ledger after the gates have run (LLMJudge
        # exposes the wrapped client's total_cost_usd for that read).
        result = audit_and_freeze(cands, judge, dev_n=100,
                                  heldout_n=250, seed=args.seed)
        # Provenance: a shared-model gate must be visible in the frozen set.
        result.fingerprint["judge_shared"] = judge_shared
        write_sets(result, "src/data")
        # Persist rejected pairs so gate failures are reported, not silently dropped.
        Path("src/data/rejected_pairs.json").write_text(
            json.dumps(result.rejected, indent=2), encoding="utf-8")
        print(json.dumps(result.fingerprint))
        return 0

    # Dev diagnostics: before the pairs_fingerprint.json existence gate (they
    # require the audit to have run first) and before any tracking setup (explicitly
    # untracked). The split/digest check still runs inside _pilot/_calibrate.
    if args.pilot:
        return _pilot(args, cfg, client)
    if args.calibrate:
        return _calibrate(args, cfg, client)

    if not Path("src/data/pairs_fingerprint.json").exists():
        raise SystemExit("pairs_fingerprint.json missing — run --audit first (spec: no episodes before audit)")
    pairs = load_pairs(args.pairs)
    # Verify before slicing: --n is a view of the frozen set, not a new set.
    _verify_frozen_pairs(pairs, args.split)
    # Explicit --n slices; unset means "all pairs in --pairs" on this path.
    if args.n is not None:
        pairs = pairs[:args.n]
    print(f"running {len(pairs)} pairs")

    # --- tracking setup: guard, meta, tracker (episode + full-context runs) ---
    ctx, tracker = resolve_tracking(args, cfg, _fingerprint_seed())
    stem = ctx.artifact_stem
    out_path = Path(args.out or f"results/{stem}.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.full_context:
        # Distinct default path: the control must never clobber the episode
        # results. --out still wins when explicitly given.
        fc = run_full_context(pairs, client)
        fc_path = Path(args.out or f"results/{stem}_fullcontext.jsonl")
        fc_path.parent.mkdir(parents=True, exist_ok=True)
        with open(fc_path, "w", encoding="utf-8") as f:
            for r in fc:
                f.write(json.dumps(r, default=str) + "\n")
        leaked = sum(1 for r in fc if r.get("leakage"))
        refused = sum(1 for r in fc if r.get("status") == "refused")
        tracker.log_summary(
            {"n_pairs": len({r["pair_id"] for r in fc}),
             "full_context": {"leakage_rate": leaked / len(fc) if fc else 0.0,
                              "refused_rate": refused / len(fc) if fc else 0.0}},
            {"total_cost_usd": client.total_cost_usd,
             "total_tokens_in": client.total_tokens_in,
             "total_tokens_out": client.total_tokens_out})
        tracker.finish([str(fc_path)])
        print(f"wrote {len(fc)} full-context results to {fc_path}")
        return 0

    sp = out_path.with_name(f"summary_{stem}.json")
    # Artifacts known before the loop so a mid-run crash can still close the
    # wandb run; finish() skips paths that do not exist yet (summary).
    artifact_paths = [str(out_path), str(sp)]
    finished = False
    try:
        outcomes, episode_results = run_episodes(
            pairs, client, policy=args.policy, model=cfg.model, seed=args.seed,
            out_path=out_path, tracker=tracker, run_id=ctx.run_id,
            confidence_threshold=args.confidence_threshold,
            evidence_patience=args.evidence_patience,
            conf_patience=args.conf_patience)
        summary = aggregate(outcomes, pairs)
        engagement = engagement_summary(episode_results)
        summary["policy_engagement"] = engagement
        sp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        tracker.log_summary(summary, {"total_cost_usd": client.total_cost_usd,
                                       "total_tokens_in": client.total_tokens_in,
                                       "total_tokens_out": client.total_tokens_out})
        finished = True  # set before the call: finish runs at most once
        tracker.finish(artifact_paths)
        print(json.dumps(summary["within_condition_paired_ci"]))
        print(json.dumps(engagement))
        return 0
    except EpisodeErrorStreak as e:
        # A systemic failure (bad key, unloaded model) is not a 0% success
        # result: exit non-zero and keep the partial file for diagnosis.
        print(f"ABORTED: {e}", file=sys.stderr)
        raise SystemExit(2)
    finally:
        # Crash mid-run: close the wandb run with whatever artifacts exist.
        if not finished:
            tracker.finish(artifact_paths)

if __name__ == "__main__":
    main()
