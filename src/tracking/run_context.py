"""Run identity: per-model wandb project, self-describing run names, metadata."""
from __future__ import annotations
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

PROMPT_SYSTEM_VERSION = "1"

# Parameter-key -> tag abbreviation for run names (longest match first).
_ABBREVIATIONS = {
    "confidence_threshold": "thresh",
    "evidence_patience": "evpatience",
    "conf_patience": "confpat",
    "max_turns": "maxturns",
    "seed": "seed",
    "temperature": "temp",
    "max_tokens": "maxtok",
    "api_seed": "apiseed",
    "fullcontext": "fullcontext",
}


class UntrackedRunError(Exception):
    pass


def sanitize_model(model: str) -> str:
    lowered = model.lower()
    dashed = re.sub(r"[^a-z0-9]+", "-", lowered)
    return dashed.strip("-")


def variant_tags(params: dict, defaults: dict) -> list[str]:
    tags = []
    for key, value in params.items():
        if key in defaults and params[key] == defaults[key]:
            continue
        abbr = _ABBREVIATIONS.get(key, key[:8])
        tags.append(f"{abbr}{value}")
    return sorted(tags)


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return "unknown"


@dataclass
class RunContext:
    run_id: str
    run_name: str
    project: str          # entity-qualified wandb project
    entity: str
    model: str
    provider: str
    policy: str
    split: str
    seed: int
    config: dict
    git_commit: str
    wandb_available: bool
    meta_path: Path


def build_run_context(model: str, provider: str, policy: str, split: str,
                      seed: int, params: dict, defaults: dict, timestamp: str,
                      run_root: str = "runs",
                      interactive: bool | None = None) -> RunContext:
    if interactive is None:
        interactive = sys.stdin.isatty()
    wandb_available = (bool(os.environ.get("WANDB_API_KEY"))
                       and os.environ.get("WANDB_MODE") != "disabled")
    if not wandb_available:
        allowed = os.environ.get("ALLOW_UNTRACKED") == "1"
        if not allowed and not interactive:
            raise UntrackedRunError(
                "wandb tracking unavailable (no WANDB_API_KEY or "
                "WANDB_MODE=disabled). Refusing to start a credit-spending run "
                "untracked. Pass --allow-untracked on the CLI or set "
                "ALLOW_UNTRACKED=1 to proceed with local-only logging.")
    run_id = f"{policy}_{split}_{timestamp}"
    tags = variant_tags(params, defaults)
    run_name = "_".join([policy, split] + tags + [timestamp]) if tags else run_id
    entity = os.environ.get("WANDB_ENTITY", "")
    # No entity configured: fall back to a bare (unqualified) project name.
    project = f"{entity}/{sanitize_model(model)}" if entity else sanitize_model(model)
    config = {
        "model": model,
        "provider": provider,
        "policy": policy,
        "split": split,
        "seed": seed,
        "params": dict(params),
        "cost_known": params.get("cost_known", False),
        "git_commit": _git_commit(),
        "prompt_system_version": PROMPT_SYSTEM_VERSION,
    }
    return RunContext(run_id=run_id, run_name=run_name, project=project,
                      entity=entity, model=model, provider=provider,
                      policy=policy, split=split, seed=seed, config=config,
                      git_commit=config["git_commit"],
                      wandb_available=wandb_available,
                      meta_path=Path(run_root) / run_id / "meta.json")


def confirm_untracked(interactive: bool) -> bool:
    """Interactive [y/N] prompt; never prompts when ALLOW_UNTRACKED=1."""
    if os.environ.get("ALLOW_UNTRACKED") == "1":
        return True
    if not interactive:
        return False
    print("WARNING: wandb tracking unavailable. Episodes will call "
          "the model provider and may spend credits while logging only "
          "locally.")
    answer = input("Proceed without wandb tracking? [y/N] ").strip().lower()
    return answer in ("y", "yes")


def write_meta(ctx: RunContext) -> Path:
    ctx.meta_path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(ctx.config)
    payload.update({"run_id": ctx.run_id, "run_name": ctx.run_name,
                    "wandb_project": ctx.project})
    ctx.meta_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return ctx.meta_path
