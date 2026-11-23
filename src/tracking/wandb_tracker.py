"""wandb tracking behind a tracker interface; NullTracker fallback, degrade-not-crash."""
from __future__ import annotations
import os
from typing import Protocol

from src.tracking.run_context import RunContext

# Summary keys renamed at the log boundary (code category -> proposal term).
# Shared with run_experiment's per-episode counters so both stay aligned.
CATEGORY_RENAMES = {"premature_refusal": "premature_abstention"}


class Tracker(Protocol):
    degraded: bool
    def log_episode(self, episode_idx: int, outcome_summary: dict) -> None:
        ...
    def log_summary(self, summary: dict, totals: dict) -> None:
        ...
    def finish(self, artifact_paths: list[str]) -> None:
        ...


class NullTracker:
    degraded = False

    def log_episode(self, episode_idx: int, outcome_summary: dict) -> None:
        pass

    def log_summary(self, summary: dict, totals: dict) -> None:
        pass

    def finish(self, artifact_paths: list[str]) -> None:
        pass


class WandbTracker:
    def __init__(self, ctx: RunContext):
        self.ctx = ctx
        self.degraded = False
        self._wandb = None
        try:
            import wandb  # lazy: only inside a live-tracking run
            entity, sep, project = ctx.project.partition("/")
            wandb.init(project=project if sep else entity, entity=entity if sep else None, name=ctx.run_name,
                       config=ctx.config,
                       tags=[ctx.policy, ctx.split, ctx.provider])
            self._wandb = wandb
        except Exception as e:
            self._degrade(f"wandb init failed: {e}")

    def _degrade(self, reason: str) -> None:
        # Warn at most once: any later failure is already degraded to no-op.
        if self.degraded:
            return
        self.degraded = True
        print(f"WARNING: wandb tracking unavailable ({reason}); "
              "continuing with local-only logging.")

    def _guard(self) -> bool:
        return not self.degraded

    def log_episode(self, episode_idx: int, outcome_summary: dict) -> None:
        if not self._guard():
            return
        try:
            self._wandb.log(outcome_summary, commit=True)
        except Exception as e:
            self._degrade(f"wandb.log failed: {e}")

    def log_summary(self, summary: dict, totals: dict) -> None:
        if not self._guard():
            return
        try:
            s = self._wandb.run.summary
            s["n_pairs"] = summary.get("n_pairs")
            # Primary = lenient (amendment 2026-11-22); strict beside it.
            s["primary_metric"] = summary.get("primary_metric", "strict")
            s["both_decisions_rate"] = summary.get("both_decisions_rate")
            if "both_decisions_rate_strict" in summary:
                s["both_decisions_rate_strict"] = summary["both_decisions_rate_strict"]
            # k/n blocks (selective / support): log the rate and its counts.
            for group in ("selective", "support"):
                for key, val in (summary.get(group) or {}).items():
                    if isinstance(val, dict):
                        s[f"{group}/{key}"] = val.get("rate")
                        s[f"{group}/{key}/k"] = val.get("k")
                        s[f"{group}/{key}/n"] = val.get("n")
                    elif val is not None:
                        s[f"{group}/{key}"] = val
            ci = summary.get("within_condition_paired_ci") or {}
            s["within_condition_paired_ci/mean_diff"] = ci.get("mean_diff")
            s["within_condition_paired_ci/lo"] = ci.get("lo")
            s["within_condition_paired_ci/hi"] = ci.get("hi")
            for cond in ("available", "missing"):
                block = (summary.get("by_condition") or {}).get(cond) or {}
                s[f"by_condition/{cond}/success_rate"] = block.get("success_rate")
                if "success_rate_strict" in block:
                    s[f"by_condition/{cond}/success_rate_strict"] = block["success_rate_strict"]
                for status, n in (block.get("status_counts") or {}).items():
                    s[f"{cond}/status/{status}"] = n
                s[f"by_condition/{cond}/mean_turns"] = block.get("mean_turns")
                s[f"by_condition/{cond}/mean_turns_to_abstain"] = block.get("mean_turns_to_abstain")
                for cat, n in (block.get("categories") or {}).items():
                    s[f"{cond}/{CATEGORY_RENAMES.get(cat, cat)}"] = n
            # Per-policy engagement means; fields a policy does not emit are
            # None in the summary and stay absent from run.summary.
            for key, val in (summary.get("policy_engagement") or {}).items():
                if isinstance(val, dict):  # k/n count (engagement floors)
                    s[f"engagement/{key}/k"] = val.get("k")
                    s[f"engagement/{key}/n"] = val.get("n")
                elif val is not None:
                    s[f"engagement/{key}"] = val
            fc = summary.get("full_context", {})
            if fc:
                s["full_context/leakage_rate"] = fc["leakage_rate"]
                for cond, block in fc["by_condition"].items():
                    for key, value in block.items():
                        s[f"full_context/{cond}/{key}"] = value
            for key, val in totals.items():
                s[key] = val
        except Exception as e:
            self._degrade(f"wandb summary failed: {e}")

    def finish(self, artifact_paths: list[str]) -> None:
        if not self._guard():
            return
        try:
            art = self._wandb.Artifact("results", type="run-results")
            for p in artifact_paths:
                if os.path.exists(p):
                    art.add_file(p)
            self._wandb.log_artifact(art)
        except Exception as e:
            self._degrade(f"wandb finish failed: {e}")
        finally:
            # Always close the run, even if artifact logging failed.
            try:
                self._wandb.finish()
            except Exception as e:
                self._degrade(f"wandb finish failed: {e}")


def make_tracker(ctx: RunContext) -> Tracker:
    if ctx.wandb_available:
        return WandbTracker(ctx)
    return NullTracker()
