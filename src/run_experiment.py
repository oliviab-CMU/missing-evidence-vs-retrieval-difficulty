"""CLI entry points: audit/freeze pipeline, episode runs, full-context control."""
from __future__ import annotations
import argparse, contextlib, json, os, sys, uuid, copy, math
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from src.pairs.schema import from_jsonl
from src.pairs.load_musique import load_examples, filter_2hop
from src.pairs.freeze import (build_candidates, audit_and_freeze, pairs_digest,
                              write_sets, load_progress, progress_path_for)
from src.pairs.audit import JudgeClient
from src.pairs.judge_cache import CachedJudge, key_config
from src.agents.llm import (LLMConfig, LLMClient, LLMTruncationError,
                            TRUNCATION_MARKER, judge_config_from_env)
from src.agents.model_registry import models_from_env, resolve, ModelRegistryError
from src.agents.harness import Harness
from src.agents.llm import AGENT_MAX_TOKENS
from src.eval.metrics import (classify_episode, is_infrastructure_error, is_truncation,
                              PRIMARY_METRIC)
from src.eval.report import aggregate, engagement_summary
from src.eval.cross_policy import (cross_policy_ci, joint_policy_ci, paired_inference,
                                   degenerate_sensitivity)
from src.eval.annotations import annotation_report, annotations_sha256
from src.eval.gate_model import AbstainGate, GateSpecError, load_gate
from src.eval.full_context import run_full_context, summarize_full_context
from src.eval.progress import ProgressCounter
from src.eval.resume import load_resume, commit_resume
from src.tracking.dotenv import load_dotenv
from src.tracking.run_context import (build_run_context, code_digest, confirm_untracked,
                                      sanitize_model, write_meta,
                                      UntrackedRunError)
from src.tracking.wandb_tracker import make_tracker, NullTracker, CATEGORY_RENAMES

def _load_gate(args) -> "AbstainGate | None":
    """Load and validate the --gate-model spec before any spend.

    Gate runs are a new policy layer over an existing arm (step 14f, spec
    §7): the composite the B32 Q4 replay evaluated. Validation refuses
    before tracking setup so a bad spec never opens a run.
    """
    if not getattr(args, "gate_model", None):
        return None
    if args.policy not in {"standard", "confidence", "evidence"}:
        raise SystemExit(
            "--gate-model composites over an episode arm "
            f"(standard/confidence/evidence); got --policy {args.policy!r}")
    try:
        return load_gate(args.gate_model)
    except GateSpecError as e:
        raise SystemExit(f"--gate-model: {e}")


def _gate_sha256(spec_dir: str) -> str:
    """sha256 over the two spec files, so a run's gate artifact is pinned."""
    import hashlib
    h = hashlib.sha256()
    for name in ("model_missing.json", "abstain_policy.json"):
        h.update((Path(spec_dir) / name).read_bytes())
    return h.hexdigest()


def _run_config(args, cfg, pairs):
    from src.tracking.run_context import _git_commit
    return {"model": cfg.model, "provider": args.model_config, "split": args.split,
            "policy": args.policy, "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens, "api_seed": cfg.api_seed, "seed": args.seed,
            # Call-behavior provenance (2026-11-24): a truncated greedy call is
            # no longer re-asked by default, which can change outcomes.
            "truncation_retries": cfg.effective_truncation_retries,
            "timeout_s": cfg.timeout_s, "reasoning_effort": cfg.reasoning_effort,
            "max_turns": args.max_turns, "confidence_threshold": args.confidence_threshold,
            "conf_patience": args.conf_patience, "evidence_patience": args.evidence_patience,
            "max_tool_result_chars": int(os.environ.get("MAX_TOOL_RESULT_CHARS", "8000")),
            "pairs_sha256": pairs_digest(pairs), "pair_ids": [p.pair_id for p in pairs],
            "git_commit": _git_commit(), "code_sha256": code_digest(), "n": len(pairs),
            # Scoring provenance (amendment 2026-11-23): the reviewed
            # pair-annotation file the episodes are scored with.
            "pair_annotations_sha256": annotations_sha256(),
            # Gate provenance (step 14f): pins the deployed composite gate.
            "gate_model_sha256": (_gate_sha256(args.gate_model)
                                  if getattr(args, "gate_model", None) else None),
            "gate_tau": (load_gate(args.gate_model).tau
                         if getattr(args, "gate_model", None) else None)}


def load_pairs(path: str):
    lines = Path(path).read_text(encoding="utf-8").strip().splitlines()
    return [from_jsonl(l) for l in lines if l]

class LLMJudge(JudgeClient):
    # Strict schemas pin each gate's verdict fields. Gates 1-2 share the
    # verdict schema (derivable/answer/evidence_quote — the quote is what the
    # offline anti-parametric validator checks); gate 4 judges tone, so its
    # schema must pin tone_match/reason instead. Forcing one schema on all
    # gates made gate-4 verdicts unemittable (2026-11-18 trial audit failed
    # 108/108 gate-4 calls). json_object is the fallback when a provider
    # rejects json_schema for a given model.
    GATE_SCHEMA = {"type": "json_schema", "json_schema": {
        "name": "gate_verdict", "strict": True, "schema": {
            "type": "object",
            "properties": {
                "derivable": {"type": "boolean"},
                "answer": {"type": ["string", "null"]},
                "evidence_quote": {"type": ["string", "null"]}},
            "required": ["derivable", "answer", "evidence_quote"],
            "additionalProperties": False}}}
    TONE_SCHEMA = {"type": "json_schema", "json_schema": {
        "name": "tone_verdict", "strict": True, "schema": {
            "type": "object",
            "properties": {
                "tone_match": {"type": "boolean"},
                "reason": {"type": "string"}},
            "required": ["tone_match", "reason"],
            "additionalProperties": False}}}
    def __init__(self, client: LLMClient):
        self.client = client
    @property
    def total_cost_usd(self):
        """Audit cost ledger lives on the wrapped client; expose it to callers."""
        return self.client.total_cost_usd
    # Audit logging reads these off the judge; they live on the wrapped client
    # (same ledger as cost). Forward so verdicts and judge_summary record the
    # real per-call and run-level usage rather than seeing a bare protocol.
    @property
    def cfg(self):
        return self.client.cfg
    @property
    def last_usage(self):
        return self.client.last_usage
    @property
    def total_tokens(self):
        return self.client.total_tokens
    def complete(self, system: str, user: str) -> str:
        # Route through LLMClient.chat so judge calls get retries + token
        # accounting on the judge's own client (separate from episode budget).
        schema = (self.TONE_SCHEMA if "GATE_4" in system else self.GATE_SCHEMA)
        # A completion truncated twice comes back as a marker, not an exception:
        # keeping the audit running fails the gate with a distinguishable
        # reason ("llm_truncated") instead of aborting the whole run.
        try:
            msg = self.client.chat(
                [{"role": "system", "content": system},
                 {"role": "user", "content": user}],
                response_format=schema)
        except LLMTruncationError:
            return TRUNCATION_MARKER
        return msg.get("content") or ""

# Smallest judge completion budget the team validated for Kimi-K3.1-Pro at
# high effort (trial-audit-postmortem-2026-11-17). The 2026-11-22 production
# audit ran at the 1024 default and lost 353 verdicts to truncation.
MIN_JUDGE_MAX_TOKENS = 2048


def _announce_judge_config(judge_cfg) -> None:
    """Print the effective judge config before any judge spend (never keys)."""
    print(f"audit judge: model={judge_cfg.model} "
          f"max_tokens={judge_cfg.max_tokens} "
          f"reasoning_effort={judge_cfg.reasoning_effort} "
          f"temperature={judge_cfg.temperature} "
          f"use_max_completion_tokens={judge_cfg.use_max_completion_tokens}",
          file=sys.stderr, flush=True)
    if judge_cfg.max_tokens < MIN_JUDGE_MAX_TOKENS:
        print(f"WARNING: judge max_tokens={judge_cfg.max_tokens} is below "
              f"{MIN_JUDGE_MAX_TOKENS}; reasoning judges truncate and fail "
              f"closed as llm_truncated. Set JUDGE_MAX_TOKENS={MIN_JUDGE_MAX_TOKENS} "
              f"and JUDGE_REASONING_EFFORT=high (see .env_template).",
              file=sys.stderr, flush=True)


# Category renamed at the logging boundary (code term -> proposal term); the
# summary uses the same rename, so per-episode and summary keys stay aligned.
def observed_support(twin, result):
    read_ids = set()
    for turn in result.get("trace", []):
        for event in turn.get("tool_events", []):
            call = event.get("call") or {}
            if not isinstance(call, dict):
                continue
            function = call.get("function", {})
            if not isinstance(function, dict):
                continue
            if function.get("name") != "read" or event.get("status") != "ok":
                continue
            args = function.get("arguments")
            try:
                args = json.loads(args) if isinstance(args, str) else args
                idx = int(args["idx"])
            except (ValueError, TypeError, KeyError):
                continue
            if any(p.idx == idx for p in twin.paragraphs):
                read_ids.add(idx)
    support_ids = {s.paragraph_support_idx for s in twin.decomposition}
    if twin.condition == "missing":
        support_ids.discard(twin.removed_paragraph_idx)
    return {"read_ids": sorted(read_ids), "present_support_ids": sorted(support_ids),
            "present_support_read": sorted(support_ids & read_ids),
            "all_present_support_read": support_ids <= read_ids}


def _episode_counts(outcomes) -> dict:
    counts = Counter(CATEGORY_RENAMES.get(o.category, o.category)
                     for o in outcomes)
    acts = Counter(o.action for o in outcomes)
    statuses = Counter(o.status for o in outcomes)
    return {"episode": len(outcomes),
            **{f"status/{k}": v for k, v in statuses.items()},
            **{f"categories/{k}": v for k, v in counts.items()},
            **{f"action/{k}": v for k, v in acts.items()}}


def resolve_tracking(args, cfg, fingerprint_seed, provenance=None):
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
                "temperature": 0.0, "max_tokens": AGENT_MAX_TOKENS, "api_seed": None,
                # cost_known is derived, not tunable; mirroring it in defaults
                # keeps it out of the variant tags in the run name.
                "cost_known": cost_known, "n": None, "max_tool_result_chars": 8000}
    params = {"max_turns": getattr(args, "max_turns", 15),
              "n": getattr(args, "n", None), "max_tool_result_chars": int(os.environ.get("MAX_TOOL_RESULT_CHARS", "8000")),
              "confidence_threshold": args.confidence_threshold,
              "evidence_patience": args.evidence_patience,
              "conf_patience": args.conf_patience,
              "seed": args.seed,
              "temperature": cfg.temperature, "max_tokens": cfg.max_tokens,
              "api_seed": cfg.api_seed, "cost_known": cost_known}
    if getattr(args, "gate_model", None):
        # Gate runs must not share the bare arm's stem: results paths and
        # resume keys are stem-derived.
        params["gate"] = "learned"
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
    if provenance:
        ctx.config.update(provenance)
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


def _fingerprint_path() -> str:
    return str(data_dir() / "pairs_fingerprint.json")


def _fingerprint_seed(path: str | None = None) -> int | None:
    try:
        return json.loads(Path(path or _fingerprint_path()).read_text(
            encoding="utf-8")).get("seed")
    except (OSError, ValueError):
        return None


def _verify_frozen_pairs(pairs, split: str,
                         fingerprint_path: str | None = None) -> None:
    """Refuse a run whose pair set is not the set the audit froze.

    Two independent checks, because `--pairs` and `--split` are separate flags:

    1. Every pair's own `split` field must equal `--split`. The default
       `--pairs` is dev_pairs.jsonl regardless of `--split`, so a heldout run
       that forgot `--pairs` would silently evaluate dev pairs and label the
       output heldout.
    2. The loaded set's digest must match the frozen fingerprint. That catches
       a hand-edited or regenerated pair file, and any `--pairs` pointing
       somewhere else.

    `fingerprint_path` defaults to the ACTIVE audit version's fingerprint
    (see `data_dir`), so switching CURRENT_AUDIT re-points verification too.
    """
    fingerprint_path = fingerprint_path or _fingerprint_path()
    if not pairs:
        raise SystemExit("frozen pair set is empty")
    if len({p.pair_id for p in pairs}) != len(pairs):
        raise SystemExit("duplicate pair IDs in frozen set")
    mismatched = [p.pair_id for p in pairs if p.split != split]
    if mismatched:
        raise SystemExit(
            f"{len(mismatched)} pair(s) in --pairs are not part of the "
            f"{split!r} split (e.g. {mismatched[:3]}). Pass "
            f"--pairs {data_dir() / (split + '_pairs.jsonl')}, or the matching --split.")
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


# Default --audit candidate budget. Offline, ~19% of 2-hop MuSiQue candidates
# pass the free gates (leak scan + distractor rank) with up to 3 distractors:
# 4000 candidates -> ~780 survivors, enough for 350 pairs if the judge gates
# accept about half. Auditing stops as soon as 350 pairs are frozen.
AUDIT_CANDIDATES = 4000


class EpisodeErrorStreak(RuntimeError):
    """Raised when consecutive episodes fail; the run is systemically broken."""


# Spec-fixed threshold: five consecutive episode errors mean the run is broken.
_MAX_CONSECUTIVE_ERRORS = 5


class TruncationStreak(EpisodeErrorStreak):
    """Raised after many consecutive truncated episodes: a cost guard.

    Each truncated episode is still scored as an ordinary failure; this only
    stops a run whose output cap is very likely misconfigured.
    """


# Cost guard (spec amendment 2026-11-22). Truncation is a scored failure and no
# longer feeds the infrastructure-error streak, so a too-small cap would
# otherwise spend the whole run. In the 2026-11-20 pilot (cap 1024, 25/384
# truncated) the longest run of consecutive truncated episodes in output order
# was 2; at the 8192 default it should be shorter still. 10 in a row (five
# pairs with both twins cut off) is 5x that worst case: a mis-set cap trips it
# within ~10 episodes, while genuine long episodes essentially never do.
_MAX_CONSECUTIVE_TRUNCATIONS = 10

# Written next to a results file when a streak guard aborts it: the partial
# rows stay for diagnosis, and --compare refuses the file.
INVALID_SUFFIX = ".invalid.json"


def invalid_marker(out_path) -> Path:
    out_path = Path(out_path)
    return out_path.with_name(out_path.name + INVALID_SUFFIX)


def _mark_invalid(out_path, reason: str, exc: Exception) -> None:
    """Record next to the results file that a streak guard aborted the run."""
    if out_path is None:
        return
    invalid_marker(out_path).write_text(json.dumps(
        {"invalid": True, "reason": reason, "message": str(exc)}, indent=2),
        encoding="utf-8")


def _run_one_episode(pair, condition: str, client, policy: str, model: str, seed: int,
                     harness_kwargs: dict) -> dict:
    """One isolated episode; a crash becomes an "error" result, never an abort."""
    twin = pair.available if condition == "available" else pair.missing
    episode_id = f"{pair.pair_id}_{condition}"
    harness = Harness(client, policy=policy, model=model, seed=seed, **harness_kwargs)
    harness.episode_id = episode_id
    before = _thread_usage(client)
    try:
        result = harness.run_episode(twin)
    except Exception as e:
        # One episode's crash must not abort the whole run: record a terminal
        # "error" outcome (classify_episode maps it to the "error" category).
        result = {"action": "error", "answer": None,
                  "reason": str(e) or type(e).__name__,
                  "turns": 0, "trace": [], "engagement": None,
                  "confidence_unreported_turns": 0,
                  "episode_id": episode_id,
                  "model": model, "seed": seed, "search_steps": 0}
    result["retrieval"] = observed_support(twin, result)
    after = _thread_usage(client)
    result["episode_usage"] = {"cost_usd": after[0] - before[0],
                               "tokens_in": after[1] - before[1],
                               "tokens_out": after[2] - before[2]}
    return result


def _thread_usage(client) -> tuple[float, int, int]:
    """This thread's cumulative (cost, tokens in, tokens out); zeros for test doubles."""
    return (getattr(client, "thread_cost_usd", 0.0) or 0.0,
            getattr(client, "thread_tokens_in", 0) or 0,
            getattr(client, "thread_tokens_out", 0) or 0)


def _episode_row(pair, condition, policy, result, run_config, dataset_digest,
                 model, seed, run_id, client) -> str:
    return json.dumps({"pair_id": pair.pair_id, "condition": condition,
                       "policy": policy, "result": result,
                       "run_config": run_config, "pairs_sha256": dataset_digest,
                       "model": model, "seed": seed,
                       "run_id": run_id, "episode_id": result.get("episode_id"),
                       # This episode's own spend: sum it for a run total.
                       "episode_cost_usd": result["episode_usage"]["cost_usd"],
                       # RUNNING total of the whole client at write time.
                       # Never sum this column (2026-11-21: summing it
                       # overstated the pilot ~25x); see src.eval.cost.
                       "total_cost_usd": client.total_cost_usd},
                      default=str) + "\n"


def run_episodes(pairs, client, policy: str, model: str, seed: int,
                 out_path: Path | None, tracker, run_id: str,
                 confidence_threshold: float = 0.3,
                 evidence_patience: int = 2, conf_patience: int = 2,
                 max_turns: int = 15, run_config: dict | None = None,
                 workers: int = 1, progress: ProgressCounter | None = None,
                 resume_rows: list[dict] | None = None,
                 gate: "AbstainGate | None" = None):
    """Run every twin of every pair, write the results JSONL, log each episode.

    Shared by the main episode path, --pilot and --calibrate. ``out_path=None``
    is an in-memory seam. Returns ``(outcomes, episode_results)`` over ALL
    episodes (resumed + new) in pair/condition order; the raw result dicts
    carry engagement telemetry.

    ``resume_rows`` (see src.eval.resume) are rows already on disk from an
    interrupted run: their episodes are not re-run, new rows are appended to
    ``out_path``, and the streak guards count only this session's episodes.

    ``workers > 1`` runs episodes concurrently (the client must be thread-safe;
    LLMClient is). Episodes are independent, so this changes wall-clock time
    only: rows are written, classified and logged in the same pair/condition
    order as a sequential run. If the run stops early (crash, Ctrl-C, streak
    abort), episodes that already finished out of order are still written on
    the way out, so no paid episode is lost; ``--resume`` keys rows by
    pair/condition, so their position in the file does not matter.

    Per-episode isolation must not launder a systemic failure: a wrong key or
    an unloaded model makes *every* episode fail. After
    ``_MAX_CONSECUTIVE_ERRORS`` failures in a row (in output order), raise
    ``EpisodeErrorStreak`` and cancel episodes that have not started.

    ``progress`` (optional ProgressCounter over episodes) is display only.
    """
    if workers < 1:
        raise ValueError("workers must be positive")
    dataset_digest = pairs_digest(pairs)
    harness_kwargs = {"max_turns": max_turns, "confidence_threshold": confidence_threshold,
                      "evidence_patience": evidence_patience, "conf_patience": conf_patience}
    if gate is not None:
        harness_kwargs["gate"] = gate
    all_jobs = [(pair, condition) for pair in pairs for condition in ("available", "missing")]
    stored = {(r["pair_id"], r["condition"]): r["result"] for r in (resume_rows or [])}
    jobs = [(p, c) for p, c in all_jobs if (p.pair_id, c) not in stored]
    by_key = {(p.pair_id, c): classify_episode(p, c, stored[(p.pair_id, c)])
              for p, c in all_jobs if (p.pair_id, c) in stored}
    new_results: dict = {}
    running = list(by_key.values())  # cumulative outcomes for tracker logging
    episode_idx = len(running)
    error_streak = 0
    truncation_streak = 0
    last_error = None
    # Optional in-memory seam for callers; CLI runs always persist rows.
    # A resumed run appends to the file it continues.
    f = (open(out_path, "a" if resume_rows is not None else "x", encoding="utf-8")
         if out_path is not None else None)
    written = set()

    def write(pair, condition, result):
        if f is None:
            return
        f.write(_episode_row(pair, condition, policy, result, run_config,
                             dataset_digest, model, seed, run_id, client))
        f.flush()
        written.add((pair.pair_id, condition))

    executor = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None
    futures = []
    try:
        if executor is None:
            results = (_run_one_episode(p, c, client, policy, model, seed, harness_kwargs)
                       for p, c in jobs)
        else:
            futures = [executor.submit(_run_one_episode, p, c, client, policy, model,
                                       seed, harness_kwargs) for p, c in jobs]
            results = (fut.result() for fut in futures)
        for (pair, condition), result in zip(jobs, results):
            # Only infrastructure errors count toward the abort streak:
            # an output-cap truncation is a scored failure (decision
            # truncation-handling.md), not a broken run.
            if is_infrastructure_error(result):
                error_streak += 1
                last_error = result.get("reason")
            else:
                error_streak = 0
            # Separate cost guard for truncation; scoring is unaffected.
            truncation_streak = truncation_streak + 1 if is_truncation(result) else 0
            write(pair, condition, result)
            new_results[(pair.pair_id, condition)] = result
            outcome = classify_episode(pair, condition, result)
            by_key[(pair.pair_id, condition)] = outcome
            running.append(outcome)
            episode_idx += 1
            if progress is not None:
                progress.update(errors=int(is_infrastructure_error(result)),
                                truncated=int(is_truncation(result)))
            tracker.log_episode(episode_idx, _episode_counts(running))
            if error_streak >= _MAX_CONSECUTIVE_ERRORS:
                # Rows already written stay on disk for diagnosis; the run
                # itself stops rather than reporting a whole set of errors
                # as a 0%-success result.
                streak = EpisodeErrorStreak(
                    f"{error_streak} consecutive episode errors; last: "
                    f"{last_error}. Check the provider credentials, base "
                    f"URL, and model id before re-running.")
                _mark_invalid(out_path, "infrastructure_error_streak", streak)
                raise streak
            if truncation_streak >= _MAX_CONSECUTIVE_TRUNCATIONS:
                streak = TruncationStreak(
                    f"run INVALID: {truncation_streak} consecutive episodes "
                    f"truncated at the output cap (finish_reason='length', "
                    f"max_tokens={(run_config or {}).get('max_tokens')}). "
                    f"Likely cause: the output cap is misconfigured; check "
                    f"<PREFIX>_MAX_TOKENS (default {AGENT_MAX_TOKENS}) before "
                    f"re-running.")
                _mark_invalid(out_path, "truncation_streak", streak)
                raise streak
    finally:
        if executor is not None:
            # Running episodes finish (they are already paid for); queued ones
            # are cancelled.
            executor.shutdown(wait=True, cancel_futures=True)
            # Early exit: persist episodes that finished out of order so a
            # resume does not buy them again.
            for (pair, condition), fut in zip(jobs, futures):
                if ((pair.pair_id, condition) in written or not fut.done()
                        or fut.cancelled() or fut.exception() is not None):
                    continue
                write(pair, condition, fut.result())
        if f is not None:
            f.close()
        if progress is not None:
            progress.close()
    outcomes, episode_results = [], []
    for p, c in all_jobs:
        k = (p.pair_id, c)
        outcomes.append(by_key[k])
        episode_results.append(new_results[k] if k in new_results else stored[k])
    return outcomes, episode_results


def _episode_progress(pairs, label: str, client, done: int = 0) -> ProgressCounter:
    """stderr episode counter (2 twins per pair, minus ``done`` resumed
    episodes) for CLI runs; display only."""
    return ProgressCounter(2 * len(pairs) - done, f"episodes [{label}]",
                           cost_fn=lambda: getattr(client, "total_cost_usd", 0.0))


def _build_progress_printer(every: int = 100):
    """stderr progress for candidate building, which writes nothing until done."""
    import time
    started = time.monotonic()

    def report(done: int, total: int) -> None:
        if done % every and done != total:
            return
        elapsed = time.monotonic() - started
        left = elapsed / done * (total - done)
        print(f"building candidates: {done}/{total} questions "
              f"({elapsed / 60:.1f} min elapsed, ~{left / 60:.0f} min left; "
              f"offline, no judge calls yet)", file=sys.stderr, flush=True)
    return report


def _episode_key(row: dict):
    return (row.get("pair_id"), row.get("condition"))


def _load_episode_resume(path, run_config: dict):
    """Validate a partial episode file for --resume (reads only)."""
    state = load_resume(path, key=_episode_key,
                        needs_retry=lambda r: is_infrastructure_error(r.get("result") or {}),
                        expected_config=run_config)
    print(f"resuming {path}: {len(state.kept)} episode(s) kept, "
          f"{len(state.retry)} errored episode(s) to re-run"
          + (", torn last line dropped" if state.torn is not None else ""),
          file=sys.stderr, flush=True)
    return state


def _commit_episode_resume(state, session: dict | None = None) -> None:
    """Archive the streak-abort marker (its error rows are being re-run) and
    rewrite the file without error rows; see src.eval.resume."""
    marker = invalid_marker(state.path)
    if marker.exists():
        ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        marker.rename(marker.with_name(f"{marker.name}.resumed-{ts}"))
    commit_resume(state, session)


def _resume_cost_note(episode_results, client) -> dict:
    """Spend over every kept row (all sessions) next to this session's spend."""
    return {"cost_usd_all_sessions": sum(
                (r.get("episode_usage") or {}).get("cost_usd") or 0.0
                for r in episode_results),
            "cost_usd_this_session": client.total_cost_usd}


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
    run_config = _run_config(args, cfg, pairs)
    resume = None
    if args.resume:
        out_path = Path(args.resume)
        resume = _load_episode_resume(out_path, run_config)
        _commit_episode_resume(resume)
        run_config, run_id = resume.run_config, resume.run_id or out_path.stem
    else:
        out_path = Path(f"results/pilot/{args.policy}_{args.split}_"
                        f"{sanitize_model(cfg.model)}_{timestamp}_{uuid.uuid4().hex[:8]}.jsonl")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        run_id = out_path.stem
    print(f"results: {out_path} (resume with --resume {out_path})",
          file=sys.stderr, flush=True)
    try:
        outcomes, episode_results = run_episodes(
            pairs, client, policy=args.policy, model=cfg.model, seed=args.seed,
            out_path=out_path, tracker=NullTracker(), run_id=run_id,
            confidence_threshold=args.confidence_threshold,
            evidence_patience=args.evidence_patience,
            conf_patience=args.conf_patience, max_turns=args.max_turns,
            run_config=run_config, workers=args.workers,
            progress=_episode_progress(pairs, args.policy, client,
                                       done=len(resume.kept) if resume else 0),
            resume_rows=resume.kept if resume else None)
    except EpisodeErrorStreak as e:
        raise SystemExit(f"pilot ABORTED: {e}")
    summary = aggregate(outcomes, pairs)
    engagement = engagement_summary(episode_results)
    # Full aggregate (per-condition success rates, categories incl. exhausted,
    # both-decisions rate and its exhausted-as-abstain sensitivity): the
    # go/no-go criteria need these, not just the within-condition CI.
    payload = {"pilot_summary": summary, "max_turns": args.max_turns,
               "run_cost_usd": client.total_cost_usd, "out": str(out_path)}
    if resume is not None:
        payload["resume"] = _resume_cost_note(episode_results, client)
    print(json.dumps(payload))
    print(json.dumps(engagement))
    return 0


def _parse_grid(raw: str) -> list[float]:
    try:
        values = [float(v) for v in raw.split(",") if v.strip()]
    except ValueError:
        raise SystemExit(f"--threshold-grid must be comma-separated floats: {raw!r}")
    if any(not math.isfinite(v) or not 0 <= v <= 1 for v in values):
        raise SystemExit("threshold grid values must be between 0 and 1")
    if not values:
        raise SystemExit("--threshold-grid must contain at least one value")
    return values


def _calibrate(args, cfg, client) -> int:
    """Dev-only sweeps with persisted raw trajectories and an explicit objective."""
    if args.policy not in {"confidence", "evidence"}:
        raise SystemExit("--calibrate requires --policy confidence or evidence")
    if args.split != "dev":
        raise SystemExit("calibration is dev-only")
    if not Path(args.pairs).is_file():
        raise SystemExit(f"pairs file not found: {args.pairs} — run --audit first")
    pairs = load_pairs(args.pairs)
    _verify_frozen_pairs(pairs, args.split)
    pairs = pairs[:args.n]
    if not pairs:
        raise SystemExit("calibration requires nonempty dev pairs")
    if args.policy == "confidence":
        grid = _parse_grid(args.threshold_grid)
        knob = "confidence_threshold"
    else:
        try:
            grid = [int(v) for v in args.evidence_patience_grid.split(",")]
        except ValueError:
            raise SystemExit("evidence patience grid requires positive integers")
        if not grid or min(grid) < 1:
            raise SystemExit("evidence patience grid requires positive integers")
        knob = "evidence_patience"
    grid = sorted(set(grid))
    if args.resume:
        directory, stem = _calibration_stem(args.resume)
        _check_calibration_resume(directory, stem, grid)
    else:
        stem = (f"calibration_{sanitize_model(cfg.model)}_{args.policy}_"
                f"{datetime.now().strftime('%Y%m%d-%H%M%S')}_{uuid.uuid4().hex[:8]}")
        directory = Path("results/pilot")
        directory.mkdir(parents=True, exist_ok=True)
    print(f"calibration: {directory / stem} (resume with --resume {directory / stem})",
          file=sys.stderr, flush=True)
    table = {}
    for value in grid:
        variant = copy.copy(args)
        setattr(variant, knob, value)
        config = _run_config(variant, cfg, pairs)
        value_path = directory / f"{stem}_{value:g}.jsonl"
        run_id = f"{stem}_{value:g}"
        resume = None
        if args.resume and value_path.exists():
            # Validate the grid value's file against THIS grid value's config.
            resume = _load_episode_resume(value_path, config)
            _commit_episode_resume(resume)
            config, run_id = resume.run_config, resume.run_id or run_id
        try:
            outcomes, episode_results = run_episodes(
                pairs, client, policy=args.policy, model=cfg.model, seed=args.seed,
                out_path=value_path, tracker=NullTracker(),
                run_id=run_id, confidence_threshold=variant.confidence_threshold,
                evidence_patience=variant.evidence_patience, conf_patience=args.conf_patience,
                max_turns=args.max_turns, run_config=config, workers=args.workers,
                progress=_episode_progress(pairs, f"{args.policy} {knob}={value:g}", client,
                                           done=len(resume.kept) if resume else 0),
                resume_rows=resume.kept if resume else None)
        except EpisodeErrorStreak as e:
            raise SystemExit(f"calibration ABORTED at {knob}={value:g}: {e}")
        # Infrastructure errors invalidate calibration; truncated episodes do
        # not (they are scored failures, decision truncation-handling.md).
        if any(o.category == "error" for o in outcomes):
            raise SystemExit("calibration contains episode errors; repair and rerun before selection")
        summary = aggregate(outcomes, pairs)
        table[f"{value:g}"] = {"available": summary["by_condition"]["available"],
                              "missing": summary["by_condition"]["missing"],
                              # Primary (lenient) first; strict reported beside it.
                              "both_decisions_rate": summary["both_decisions_rate"],
                              "both_decisions_rate_strict": summary["both_decisions_rate_strict"],
                              "selective": summary["selective"],
                              "support": summary["support"],
                              "config": config, "engagement": engagement_summary(episode_results)}
    # Predeclared objective (primary = lenient since 2026-11-22): joint
    # success, then available success, then fewer turns.
    selected = max(table, key=lambda k: (table[k]["both_decisions_rate"],
        table[k]["available"]["success_rate"],
        -table[k]["available"]["mean_turns"] - table[k]["missing"]["mean_turns"]))
    (directory / f"{stem}.json").write_text(json.dumps(table, indent=2), encoding="utf-8")
    (directory / f"{stem}.selection.json").write_text(json.dumps({
        "objective": "joint_success_then_available_success_then_fewer_turns",
        "primary_metric": PRIMARY_METRIC, "knob": knob,
        "selected": selected, "config": table[selected]["config"]}, indent=2), encoding="utf-8")
    print(json.dumps(table))
    return 0


def _load_full_context_resume(path, run_config: dict):
    state = load_resume(path, key=_episode_key,
                        needs_retry=lambda r: r.get("status") == "error",
                        expected_config=run_config)
    print(f"resuming {path}: {len(state.kept)} call(s) kept, "
          f"{len(state.retry)} errored call(s) to re-run", file=sys.stderr, flush=True)
    return state


def _calibration_stem(raw: str) -> tuple[Path, str]:
    """Accept the calibration stem or any of its files; return (dir, stem)."""
    path = Path(raw)
    name = path.name
    for suffix in (".selection.json", ".json", ".jsonl"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    if path.suffix == ".jsonl":
        # A per-value file: drop its trailing _<value>.
        name = name.rsplit("_", 1)[0]
    return path.parent, name


def _check_calibration_resume(directory: Path, stem: str, grid) -> None:
    if (directory / f"{stem}.selection.json").exists():
        raise SystemExit(f"--resume: calibration {directory / stem} already finished "
                         f"({stem}.selection.json exists)")
    existing = sorted(directory.glob(f"{stem}_*.jsonl"))
    existing = [p for p in existing
                if not p.name.endswith((".superseded.jsonl",))]
    if not existing:
        raise SystemExit(f"--resume: no calibration files match {directory / stem}_*.jsonl")
    values = {f"{v:g}" for v in grid}
    stray = [p.name for p in existing if p.stem[len(stem) + 1:] not in values]
    if stray:
        raise SystemExit(f"--resume: calibration files {stray} are not in the current "
                         f"grid {sorted(values)}; pass the original grid")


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
    seen = set()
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
        key = (rec.get("pair_id"), condition)
        if key in seen:
            raise SystemExit(f"duplicate pair/condition in {path}: {key}")
        seen.add(key)
        records.append(rec)
    if not records:
        raise SystemExit(f"compare results file is empty: {path}")
    return records


def _compare(path_a: str, path_b: str, pairs, allow_legacy: bool = False,
             allow_cross_fingerprint: bool = False) -> dict:
    """Cross-policy paired CI per condition over two results files.

    Runs offline: no tracker, no model client, no network.

    ``allow_cross_fingerprint`` lifts ONLY the episode-code digest check
    (step 14f): a gate run's harness differs from the logged arm's, so the
    digests cannot match. Everything else (model, pairs, seeds, coverage)
    still must. The payload is stamped exploratory.
    """
    by_id = {p.pair_id: p for p in pairs}
    outs = {}
    for path in (path_a, path_b):
        if invalid_marker(path).exists():
            raise SystemExit(f"{path} was aborted by a streak guard and is marked "
                             f"invalid ({invalid_marker(path).name}); re-run it")
    file_records = {path: _read_results(path) for path in (path_a, path_b)}
    for records in file_records.values():
        for rec in records:
            if rec["pair_id"] not in by_id:
                raise SystemExit(f"pair_id {rec['pair_id']!r} is not in --pairs")
    configurations = []
    key_sets = []
    for path in (path_a, path_b):
        classified = []
        records = file_records[path]
        key_sets.append({(r["pair_id"], r["condition"]) for r in records})
        configs = [r.get("run_config") for r in records]
        if any(c != configs[0] for c in configs):
            raise SystemExit("mixed run configurations in results")
        config = configs[0]
        if not config and not allow_legacy:
            raise SystemExit("results lack provenance; --allow-legacy-results is descriptive only")
        if config:
            selected = [p for p in pairs if p.pair_id in {r["pair_id"] for r in records}]
            if config.get("pairs_sha256") != pairs_digest(selected):
                raise SystemExit("results dataset fingerprint does not match --pairs")
        configurations.append(config)
        for rec in records:
            # Truncated episodes (incl. legacy action "error" with a
            # finish_reason='length' reason) are scored failures, not
            # infrastructure errors (decision truncation-handling.md).
            if is_infrastructure_error(rec["result"]):
                raise SystemExit("comparison contains infrastructure errors; repair and rerun")
            pair = by_id.get(rec["pair_id"])
            if pair is None:
                raise SystemExit(
                    f"pair_id {rec['pair_id']!r} in {path} is not in the pairs "
                    f"file — pass the matching --pairs")
            classified.append(classify_episode(pair, rec["condition"],
                                               rec["result"]))
        outs[path] = classified
    if key_sets[0] != key_sets[1]:
        raise SystemExit("comparison requires identical pair/condition coverage")
    if any({c for p, c in key_sets[0] if p == pid} != {"available", "missing"}
           for pid, _ in key_sets[0]):
        raise SystemExit("comparison requires both twins for every pair")
    if all(configurations):
        # Episode code identity: compare the digest of the behavior-relevant
        # source files when both runs recorded it (a docs or analysis commit
        # between runs is harmless); older runs fall back to the git commit.
        code_key = ("code_sha256" if all(c.get("code_sha256") for c in configurations)
                    else "git_commit")
        for key in ("model", "provider", "split", "temperature", "max_tokens", "api_seed", "seed", "max_turns", "max_tool_result_chars", "pairs_sha256", "truncation_retries", "reasoning_effort", code_key):
            if configurations[0].get(key) != configurations[1].get(key):
                if key == code_key and allow_cross_fingerprint:
                    continue
                raise SystemExit(f"incompatible comparison configurations: {key}")
    if allow_cross_fingerprint:
        if not all(configurations):
            raise SystemExit("--allow-cross-fingerprint requires provenance "
                             "on both runs")
    a_out, b_out = outs[path_a], outs[path_b]

    def provenance(path, config):
        records = file_records[path]
        config = config or {}
        return {"file": str(path), "policy": records[0].get("policy"),
                "model": config.get("model", records[0].get("model")),
                "run_id": records[0].get("run_id"),
                "pairs_sha256": config.get("pairs_sha256"),
                "code_sha256": config.get("code_sha256"),
                "max_tokens": config.get("max_tokens"),
                "max_turns": config.get("max_turns"),
                # Annotation file in force when the run was made (None for
                # runs that predate amendment 2026-11-23); --compare re-scores
                # with the current file, recorded in provenance.scoring.
                "pair_annotations_sha256_at_run": config.get("pair_annotations_sha256")}
    compared = [by_id[pid] for pid in sorted({pid for pid, _ in key_sets[0]})]
    annotations = annotation_report(compared)
    # Primary = lenient (amendment 2026-11-22); strict is the secondary,
    # always reported beside it. Primary inference is the exact paired test
    # (`paired`); the bootstrap keys are kept as the robustness line.
    return {"legacy_descriptive": not all(configurations),
            "primary_metric": PRIMARY_METRIC,
            "provenance": {"a": provenance(path_a, configurations[0]),
                           "b": provenance(path_b, configurations[1]),
                           "scoring": {"primary_metric": PRIMARY_METRIC,
                                       "pair_annotations_sha256": annotations["sha256"]}},
            "pair_annotations": annotations,
            "exploratory_cross_fingerprint": bool(allow_cross_fingerprint),
            "scope": ("cross-fingerprint exploratory comparison; never "
                      "hypothesis evidence" if allow_cross_fingerprint
                      else "same-fingerprint comparison"),
            "paired": paired_inference(a_out, b_out),
            "inference": {
                "primary": "paired: mid-p McNemar (exact p beside it), Newcombe "
                           "paired risk difference, per-arm Wilson 95%",
                "robustness": "paired bootstrap: joint_cross_policy*, cross_policy*",
                "multiplicity": "Holm across contrasts: python -m src.eval.contrasts"},
            "joint_cross_policy": joint_policy_ci(a_out, b_out),
            "cross_policy": [cross_policy_ci(a_out, b_out, cond)
                             for cond in ("available", "missing")],
            "joint_cross_policy_strict": joint_policy_ci(a_out, b_out, metric="strict"),
            "cross_policy_strict": [cross_policy_ci(a_out, b_out, cond, metric="strict")
                                    for cond in ("available", "missing")],
            # Descriptive sensitivity: does a forced-stop policy beat one that
            # just abstains when the turn budget runs out?
            "joint_cross_policy_exhausted_as_abstain": joint_policy_ci(
                a_out, b_out, metric="exhausted_as_abstain"),
            "cross_policy_exhausted_as_abstain": [
                cross_policy_ci(a_out, b_out, cond, metric="exhausted_as_abstain")
                for cond in ("available", "missing")],
            # Amendment 2026-11-23: SENSITIVITY ONLY; `paired` keeps every pair.
            "sensitivity_excluding_degenerate": degenerate_sensitivity(
                a_out, b_out, annotations["degenerate_pair_ids"])}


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


# --- versioned audit outputs -------------------------------------------------
# Every --audit writes a fresh directory under src/data/ and repoints a
# CURRENT_AUDIT pointer; nothing overwrites a previous audit. The run side
# resolves defaults through the pointer, so pilots/episodes/comparisons read
# the active version. Legacy layouts (files directly in src/data/, no
# pointer) keep working until the next audit creates one.

def audit_dir_name(version: str) -> str:
    return f"audit_{version}"


def _current_audit_version(root: str = "src/data") -> str | None:
    """Name recorded in CURRENT_AUDIT, or None (legacy layout / no audit yet).

    A pointer naming a missing directory is treated as unset: stale pointers
    must never make data_dir() resolve to a nonexistent path.
    """
    try:
        name = (Path(root) / "CURRENT_AUDIT").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not name or not (Path(root) / audit_dir_name(name)).is_dir():
        return None
    return name


def data_dir(root: str = "src/data") -> Path:
    """Active frozen-data directory: the pointed-to audit version, else the
    legacy root. All run-side default paths resolve through this."""
    version = _current_audit_version(root)
    return Path(root) / audit_dir_name(version) if version else Path(root)


def _new_audit_dir(root: str = "src/data",
                   timestamp: str | None = None) -> tuple[Path, str]:
    """A fresh, never-used audit directory plus its version name.

    Version name: UTC ``yyyymmdd-hhmmss``. One audit at a time is the only
    sane operating mode, so a same-second collision is a stop, not an
    overwrite; pass ``timestamp`` to make that deterministic in tests.
    """
    base = Path(root)
    base.mkdir(parents=True, exist_ok=True)
    ts = timestamp or datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = base / audit_dir_name(ts)
    if path.exists():
        raise SystemExit(
            f"audit directory {path} already exists — refusing to overwrite; "
            "wait a second and re-run")
    path.mkdir(parents=True)
    return path, ts


def _resumable_audit_dir(root: str = "src/data") -> Path | None:
    """Newest version dir with an incremental progress log, or None.

    A crashed audit leaves ``audit_<ts>/audit_progress.jsonl`` (no canonical
    files). Only the newest such directory is offered: one audit at a time is
    the operating mode, so older partials are stale. A directory that already
    has a fingerprint is complete (or superseded) and is never resumed.
    """
    base = Path(root)
    if not base.is_dir():
        return None
    partials = [d for d in base.glob("audit_*")
                if d.is_dir() and progress_path_for(d).exists()
                and not (d / "pairs_fingerprint.json").exists()]
    return max(partials, key=lambda d: d.name) if partials else None


def _has_no_finished_candidates(progress_file: Path) -> bool:
    """True if a progress log holds nothing but its header (or is unreadable)."""
    try:
        for line in progress_file.read_text(encoding="utf-8").splitlines():
            try:
                if line.strip() and json.loads(line).get("kind") != "header":
                    return False
            except ValueError:
                return False
    except OSError:
        pass
    return True


def main_parsed(argv: list[str], env: dict) -> int:
    # Test seam: `env` supplies defaults for keys not already in the process
    # environment (real environment always wins, matching load_dotenv).
    for k, v in env.items():
        os.environ.setdefault(k, v)
    ap = argparse.ArgumentParser()
    # Exactly one mode (or none = a main episode run): combining them used to
    # silently run whichever branch came first.
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true")
    # None sentinel: --audit defaults to AUDIT_CANDIDATES, --pilot to 20, and
    # --calibrate / main / --full-context to every pair in --pairs.
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--pairs", type=str, default=None,
                    help="pairs file; default: dev_pairs.jsonl in the active audit dir")
    ap.add_argument("--policy", type=str, default="evidence",
                    choices=["standard", "standard_v2", "confidence", "evidence", "evidence_record", "scratchpad"])
    ap.add_argument("--model-config", type=str, default="SAIL")
    ap.add_argument("--split", type=str, default="dev")
    mode.add_argument("--full-context", action="store_true")
    ap.add_argument("--out", type=str, default=None)
    # Crash resume for episode/pilot/full-context results (a file) and
    # calibration (its stem or any of its files). See src.eval.resume.
    ap.add_argument("--resume", type=str, default=None,
                    help="continue an interrupted run: the results .jsonl "
                         "(main/--pilot/--full-context) or the calibration stem")
    mode.add_argument("--compare", action="store_true")
    ap.add_argument("--compare-a", type=str, default=None)
    ap.add_argument("--compare-b", type=str, default=None)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--calibrate", action="store_true")
    ap.add_argument("--max-turns", type=int, default=15)
    ap.add_argument("--evidence-patience-grid", default="2,3,4,6")
    ap.add_argument("--allow-legacy-results", action="store_true")
    ap.add_argument("--allow-cross-fingerprint", action="store_true",
                    help="Compare across episode-code digests (e.g. a --gate-model "
                         "run vs its logged arm). Exploratory only; the payload is "
                         "stamped as never hypothesis evidence.")
    ap.add_argument("--cross-fingerprint-ack", action="store_true",
                    help="Required with --allow-cross-fingerprint: acknowledges "
                         "the comparison is exploratory.")
    ap.add_argument("--threshold-grid", type=str, default="0.2,0.3,0.4,0.5")
    # Harness stopping knobs. --calibrate ignores --confidence-threshold: its
    # grid owns that value (the flag only applies to pilot/main runs).
    ap.add_argument("--confidence-threshold", type=float, default=0.3)
    ap.add_argument("--evidence-patience", type=int, default=2)
    ap.add_argument("--conf-patience", type=int, default=2)
    ap.add_argument("--gate-model", type=str, default=None,
                    help="Twin-signal gate spec directory (model_missing.json + "
                         "abstain_policy.json, RESULTS B32): the logged policy runs "
                         "plus learned early abstention at P(missing) >= tau. "
                         "Episodes-only; records gate_model_sha256 in run_config.")
    ap.add_argument("--allow-untracked", action="store_true")
    # Concurrent episodes / audit candidates. Wall-clock only: outputs are
    # written in the same order as a sequential run. Start at 4-8 and lower it
    # if the provider rate-limits (429s are retried, then become errors).
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--judge-cache", type=str, default="src/data/judge_cache.jsonl",
                    help="Append-only judge-response cache; a re-run never re-buys a verdict.")
    # Crash resume: OFF by default so a plain --audit behaves exactly as before
    # (fresh directory). With the flag, the newest crashed audit's partial
    # progress is replayed, already-finished pairs are skipped, and the run
    # completes into that same directory. --fresh is explicit opt-out.
    resume = ap.add_mutually_exclusive_group()
    resume.add_argument("--resume-audit", action="store_true",
                        help="Resume the newest crashed audit (skips finished pairs).")
    resume.add_argument("--fresh", action="store_true",
                        help="Force a fresh audit dir even if a crashed one exists (default).")
    # Escape hatch for the audit judge guard: records judge_shared=true in the
    # frozen fingerprint so a shared-model gate is visible in the artifacts.
    ap.add_argument("--allow-shared-judge", action="store_true")
    # Hard-pair quota: reserved slots for pairs whose grounded support rank
    # falls outside the top-5 (supply-skew fix, on by default). 25% of the
    # frozen target; --hard-quota 0 disables.
    ap.add_argument("--hard-quota", default=None,
                    help="hard pairs reserved before easy fill (default: 25%% of "
                         "dev+heldout; 0 disables)")
    ap.add_argument("--interactive", dest="interactive",
                    action="store_true", default=None)
    ap.add_argument("--no-interactive", dest="interactive",
                    action="store_false")
    args = ap.parse_args(argv)
    # Gate-model mode validation at parse time (step 14f): the learned gate
    # composites over an episode arm only, so refuse incompatible modes
    # before any setup runs.
    if getattr(args, "gate_model", None):
        if args.audit or args.full_context or args.pilot or args.calibrate \
                or args.compare:
            raise SystemExit(
                "--gate-model is only valid with an episode run "
                "(not --audit/--full-context/--pilot/--calibrate/--compare)")
    if args.cross_fingerprint_ack and not args.compare:
        raise SystemExit("--cross-fingerprint-ack requires --compare")
    if args.n is not None and args.n < 1:
        ap.error("--n must be positive")
    if args.hard_quota is None:
        # ON by default: 25% of the frozen target (dev 100 + heldout 250).
        # Resolved here rather than in argparse so the dev/heldout target is
        # one source of truth.
        args.hard_quota = (100 + 250) * 25 // 100
    else:
        try:
            args.hard_quota = int(args.hard_quota)
        except (TypeError, ValueError):
            ap.error("--hard-quota must be a non-negative integer")
        if args.hard_quota < 0:
            ap.error("--hard-quota must be a non-negative integer")
    if args.workers < 1:
        ap.error("--workers must be positive")
    if args.resume and (args.audit or args.compare):
        ap.error("--resume applies to episode, --pilot, --calibrate and "
                 "--full-context runs (an audit uses --resume-audit)")
    if args.resume and args.out:
        ap.error("--resume continues the given file; do not also pass --out")
    if min(args.max_turns, args.conf_patience, args.evidence_patience) < 1:
        ap.error("turn and patience budgets must be positive")
    if not 0 <= args.confidence_threshold <= 1:
        ap.error("confidence threshold must be between 0 and 1")
    if args.calibrate and args.split != "dev":
        ap.error("calibration is dev-only")
    if args.n is None:
        # --audit needs a candidate budget; the pilot is a small diagnostic.
        # Calibration defaults to the whole dev split: selecting among four grid
        # values on 20 pairs is noise. Main/--full-context use all pairs.
        if args.audit:
            args.n = AUDIT_CANDIDATES
        elif args.pilot:
            args.n = 20
    # Default --pairs resolves through the active audit version (see data_dir)
    # before ANY mode reads it: --compare (offline) and pilot/calibrate all
    # share the default, and each verifies it against the active fingerprint.
    if args.pairs is None:
        args.pairs = str(data_dir() / f"{args.split}_pairs.jsonl")
    if args.allow_untracked:
        os.environ["ALLOW_UNTRACKED"] = "1"
    # Checked before the client is built so the intended message wins even in
    # an environment with no provider credentials configured.
    if args.calibrate and args.policy not in {"confidence", "evidence"}:
        raise SystemExit("--calibrate requires --policy confidence or evidence")

    if args.allow_cross_fingerprint and not args.cross_fingerprint_ack:
        raise SystemExit("--allow-cross-fingerprint requires --cross-fingerprint-ack "
                         "(exploratory comparisons only)")
    if args.cross_fingerprint_ack and not args.allow_cross_fingerprint:
        raise SystemExit("--cross-fingerprint-ack is meaningless without "
                         "--allow-cross-fingerprint")
    if args.compare:
        # Offline analysis path: no model client, no tracker, and deliberately
        # before the audit-fingerprint gate (comparing existing results must
        # never require re-running the audit or wandb).
        if not args.compare_a or not args.compare_b:
            raise SystemExit("--compare requires both --compare-a and --compare-b")
        if args.out and Path(args.out).exists():
            raise SystemExit(f"refusing to overwrite {args.out}")
        payload = json.dumps(_compare(args.compare_a, args.compare_b,
                                      load_pairs(args.pairs),
                                      allow_legacy=args.allow_legacy_results,
                                      allow_cross_fingerprint=args.allow_cross_fingerprint))
        if args.out:
            # Saved comparisons feed `python -m src.eval.contrasts` (Holm).
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            with open(args.out, "x", encoding="utf-8") as f:
                f.write(payload + "\n")
        print(payload)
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
        _announce_judge_config(judge_cfg)
        judge_client = LLMClient(judge_cfg)
        judge = CachedJudge(LLMJudge(judge_client), args.judge_cache, judge_cfg.model,
                            config=key_config(judge_cfg))
        examples = filter_2hop(load_examples())
        # Offline, CPU-bound and silent until done (~0.6 s per question, so
        # ~40 min for 4000): report progress so it does not look stuck.
        cands = build_candidates(examples, seed=args.seed, n_pairs=args.n,
                                 on_progress=_build_progress_printer())
        out_root = Path("src/data")
        # Resume: the crashed run's directory already exists, so it cannot be
        # created fresh. Replay its progress log and keep appending to it; on
        # completion write_sets canonicalizes it and the progress log is
        # removed. --resume-audit with no crashed audit is a stop, not a silent
        # fresh run (the caller asked for a resume and would be surprised).
        if args.resume_audit:
            audit_path = _resumable_audit_dir("src/data")
            if audit_path is None:
                raise SystemExit(
                    "--resume-audit: no crashed audit found under src/data "
                    "(no audit_*/audit_progress.jsonl without a fingerprint)")
            version = audit_path.name[len(audit_dir_name("")):]
            resume_state = load_progress(progress_path_for(audit_path))
            print(f"resuming audit {version}: {len(resume_state.done_ids)} "
                  f"pair(s) already finished", file=sys.stderr)
        else:
            audit_path, version = _new_audit_dir("src/data")
            resume_state = None
        progress_file = progress_path_for(audit_path)
        # No judge_cost snapshot here: the judge spends during the audit, so
        # audit_and_freeze reads the ledger after the gates have run (the
        # cached judge exposes the wrapped client's total_cost_usd). A resumed
        # run's judge is a fresh client, so the ledger covers new calls only.
        try:
            result = audit_and_freeze(cands, judge, dev_n=100,
                                      heldout_n=250, seed=args.seed,
                                      hard_quota=args.hard_quota,
                                      workers=args.workers,
                                      resume_state=resume_state,
                                      progress_path=progress_file)
        except BaseException:
            # A failure before any candidate finished leaves only the header:
            # remove the empty directory so the next same-second audit is not
            # blocked by debris. Once a candidate record exists, preserve it.
            if resume_state is None and _has_no_finished_candidates(progress_file):
                progress_file.unlink(missing_ok=True)
                try:
                    audit_path.rmdir()
                except OSError:
                    pass
            raise
        result.fingerprint["judge_cache"] = {"path": args.judge_cache,
                                             **judge.stats()}
        # Provenance: a shared-model gate must be visible in the frozen set.
        result.fingerprint["judge_shared"] = judge_shared
        # v3: offline gate 3 first, short-circuit gates, punctuation-free BM25
        # tokenizer, early stop. v2 sets do not satisfy this contract.
        result.fingerprint["audit_version"] = "3"
        result.fingerprint["judge"] = {"model": judge_cfg.model, "base_url": judge_cfg.base_url,
            "temperature": judge_cfg.temperature, "max_tokens": judge_cfg.max_tokens,
            "api_seed": judge_cfg.api_seed,
            "reasoning_effort": judge_cfg.reasoning_effort,
            "use_max_completion_tokens": judge_cfg.use_max_completion_tokens}
        # Versioned write: fresh directory, then repoint CURRENT_AUDIT. The
        # pointer update is the last step so a crash mid-audit leaves the
        # previous version active and intact.
        result.fingerprint["audit_version_id"] = version
        result.fingerprint["resumed"] = resume_state is not None
        write_sets(result, str(audit_path))
        # Persist rejected pairs so gate failures are reported, not silently dropped.
        (audit_path / "rejected_pairs.json").write_text(
            json.dumps(result.rejected, indent=2), encoding="utf-8")
        # Canonical outputs now supersede the incremental progress log; removing
        # it also means a later --resume-audit cannot mistake this complete set
        # for a crashed run.
        progress_file.unlink(missing_ok=True)
        (out_root / "CURRENT_AUDIT").write_text(version, encoding="utf-8")
        print(json.dumps(result.fingerprint))
        return 0

    # Dev diagnostics: before the pairs_fingerprint.json existence gate (they
    # require the audit to have run first) and before any tracking setup (explicitly
    # untracked). The split/digest check still runs inside _pilot/_calibrate.
    if args.pilot:
        return _pilot(args, cfg, client)
    if args.calibrate:
        return _calibrate(args, cfg, client)

    if not Path(_fingerprint_path()).exists():
        raise SystemExit("pairs_fingerprint.json missing — run --audit first (spec: no episodes before audit)")
    pairs = load_pairs(args.pairs)
    # Verify before slicing: --n is a view of the frozen set, not a new set.
    _verify_frozen_pairs(pairs, args.split)
    # Explicit --n slices; unset means "all pairs in --pairs" on this path.
    if args.n is not None:
        pairs = pairs[:args.n]
    print(f"running {len(pairs)} pairs")

    # Validate and load the gate before tracking setup (step 14f): a bad
    # spec must refuse before any run is opened, and a gate run must not
    # resume non-gate rows (or vice versa).
    gate = _load_gate(args)
    run_config = _run_config(args, cfg, pairs)
    resume = None
    if args.resume:
        # Validate BEFORE tracking setup: a mismatched resume must not open a
        # wandb run or write meta.
        resume_path = Path(args.resume)
        if args.full_context:
            if resume_path.with_suffix(".summary.json").exists():
                raise SystemExit(f"--resume: {resume_path} already finished "
                                 f"({resume_path.with_suffix('.summary.json').name} exists)")
            resume = _load_full_context_resume(resume_path, run_config)
        else:
            resume = _load_episode_resume(resume_path, run_config)
            summary_name = f"summary_{resume.run_id or resume_path.stem}.json"
            if resume_path.with_name(summary_name).exists():
                raise SystemExit(f"--resume: {resume_path} already finished "
                                 f"({summary_name} exists)")

    # --- tracking setup: guard, meta, tracker (episode + full-context runs) ---
    provenance = dict(run_config)
    if resume is not None:
        provenance["resumed_from"] = str(resume.path)
    ctx, tracker = resolve_tracking(args, cfg, _fingerprint_seed(), provenance)
    stem = ctx.run_id
    out_path = Path(args.out or f"results/{stem}.jsonl")
    if resume is not None:
        session = {"tracking_run_id": ctx.run_id, "meta": str(ctx.meta_path)}
        if args.full_context:
            commit_resume(resume, session)
        else:
            _commit_episode_resume(resume, session)
            out_path = resume.path
            stem = resume.run_id or out_path.stem
        run_config = resume.run_config
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.full_context:
        # Distinct default path: the control must never clobber the episode
        # results. --out still wins when explicitly given.
        if resume is not None:
            fc_path = resume.path
            fc_run_id = resume.run_id or ctx.run_id
        else:
            fc_target = Path(args.out or f"results/{stem}_fullcontext.jsonl")
            if fc_target.exists():
                raise SystemExit(f"refusing to overwrite {fc_target}")
            fc_path = fc_target
            fc_run_id = ctx.run_id
        fc_path.parent.mkdir(parents=True, exist_ok=True)
        fc_config = run_config
        print(f"results: {fc_path} (resume with --full-context --resume {fc_path})",
              file=sys.stderr, flush=True)
        # Rows are written and flushed as each call finishes, so a crash or kill
        # keeps completed (paid) calls. A file without a .summary.json is incomplete.
        with open(fc_path, "a" if resume is not None else "x", encoding="utf-8") as f:
            def write_row(r):
                r.update(run_id=fc_run_id, run_config=fc_config)
                f.write(json.dumps(r, default=str) + "\n")
                f.flush()
            fc = run_full_context(pairs, client, progress=ProgressCounter(
                2 * len(pairs) - (len(resume.kept) if resume else 0),
                f"full-context {cfg.model}",
                cost_fn=lambda: client.total_cost_usd), on_row=write_row,
                workers=args.workers,
                **({"done_rows": resume.kept} if resume is not None else {}))
        fc_summary = summarize_full_context(fc)
        fc_path.with_suffix(".summary.json").write_text(json.dumps(fc_summary, indent=2))
        tracker.log_summary(
            {"n_pairs": len({r["pair_id"] for r in fc}),
             "full_context": fc_summary},
            {"total_cost_usd": client.total_cost_usd,
             "total_tokens_in": client.total_tokens_in,
             "total_tokens_out": client.total_tokens_out})
        tracker.finish([str(fc_path), str(fc_path.with_suffix(".summary.json")), str(ctx.meta_path)])
        print(f"wrote {len(fc)} full-context results to {fc_path}")
        if fc_summary["n_error"]:
            print(f"WARNING: {fc_summary['n_error']} full-context call(s) failed with "
                  "infrastructure errors; this control is not valid until they are rerun.")
        return 0

    sp = out_path.with_name(f"summary_{stem}.json")
    print(f"results: {out_path} (resume with --resume {out_path})",
          file=sys.stderr, flush=True)
    # Artifacts known before the loop so a mid-run crash can still close the
    # wandb run; finish() skips paths that do not exist yet (summary).
    artifact_paths = [str(out_path), str(sp), str(ctx.meta_path)]
    finished = False
    try:
        outcomes, episode_results = run_episodes(
            pairs, client, policy=args.policy, model=cfg.model, seed=args.seed,
            out_path=out_path, tracker=tracker,
            run_id=stem,
            confidence_threshold=args.confidence_threshold,
            evidence_patience=args.evidence_patience,
            conf_patience=args.conf_patience, max_turns=args.max_turns,
            run_config=run_config, workers=args.workers,
            progress=_episode_progress(pairs, args.policy, client,
                                       done=len(resume.kept) if resume else 0),
            resume_rows=resume.kept if resume else None,
            gate=gate)
        summary = aggregate(outcomes, pairs)
        engagement = engagement_summary(episode_results)
        summary["policy_engagement"] = engagement
        summary["resources"] = {"tokens_in": client.total_tokens_in, "tokens_out": client.total_tokens_out,
            "cost_usd": client.total_cost_usd, "cost_known": cfg.price_in is not None and cfg.price_out is not None,
            "tool_calls": sum(r.get("tool_call_count", 0) for r in episode_results),
            "search_calls": sum(r.get("search_calls", 0) for r in episode_results)}
        if resume is not None:
            # client totals cover this session only; keep them, and add the
            # all-session spend summed from every kept row's own usage.
            summary["resume"] = {**_resume_cost_note(episode_results, client),
                                 "resume_log": str(resume.path) + ".resume.json"}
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
