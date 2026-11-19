"""Run identity: per-model wandb project, self-describing run names, metadata."""
from __future__ import annotations
import json
import os
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

PROMPT_SYSTEM_VERSION = "2"

# Parameter-key -> tag abbreviation for run names (longest match first).
_ABBREVIATIONS = {
    "confidence_threshold": "thresh",
    "evidence_patience": "evpatience",
    "conf_patience": "confpat",
    "seed": "seed",
    "temperature": "temp",
    "max_tokens": "maxtok",
    "api_seed": "apiseed",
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


def artifact_stem(split: str, policy: str, model: str, tags: list[str]) -> str:
    """Local artifact filename stem: policy, split, model, non-default params.

    The model and variant tags belong in the filename: without them two runs
    that differ only in model or seed open the same results path and the second
    silently truncates the first.
    """
    return "_".join([policy, split, sanitize_model(model)] + list(tags))


# Files whose content determines episode behavior. Comparisons require equal
# digests of these, not equal git commits: a docs or analysis commit between two
# policy runs must not block their comparison, but a prompt or harness edit must.
EPISODE_CODE = ("src/agents/harness.py", "src/agents/prompts.py", "src/agents/llm.py",
                "src/env/tools.py", "src/env/pool.py", "src/env/retrieval.py",
                "src/env/evidence_record.py")


def code_digest(root: Path | None = None) -> str:
    """sha256 over the episode-behavior source files (path + content)."""
    import hashlib
    root = root or Path(__file__).resolve().parents[2]
    h = hashlib.sha256()
    for rel in EPISODE_CODE:
        h.update(rel.encode())
        h.update(b"\0")
        h.update((root / rel).read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return "unknown"


def _unique_meta_path(run_dir: Path) -> Path:
    """Return runs/<run_id>/meta.json, disambiguated if that directory exists.

    run_id has one-second resolution, so repeated or sequential launches within
    the same second would otherwise reuse a directory; a numeric suffix picks
    the next free name instead. Existing content is never overwritten. This is
    a check-then-create loop with no atomicity guarantee, so it does not defend
    against genuinely concurrent launches racing on the same name.
    """
    candidate, n = run_dir, 2
    while candidate.exists():
        candidate = run_dir.with_name(f"{run_dir.name}_{n}")
        n += 1
    return candidate / "meta.json"


@dataclass
class RunContext:
    run_id: str
    run_name: str
    artifact_stem: str     # filename stem for results/summary artifacts
    project: str          # entity-qualified wandb project
    provider: str
    policy: str
    split: str
    config: dict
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
    tags = variant_tags(params, defaults)
    stem = artifact_stem(split, policy, model, tags)
    run_id = f"{stem}_{timestamp}_{uuid.uuid4().hex[:8]}"
    # The wandb run name omits the model: the project is already per-model, so
    # repeating it in every run label adds noise but no information.
    run_name = "_".join([policy, split] + tags + [timestamp])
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
    return RunContext(run_id=run_id, run_name=run_name, artifact_stem=stem,
                      project=project, provider=provider,
                      policy=policy, split=split, config=config,
                      wandb_available=wandb_available,
                      meta_path=_unique_meta_path(Path(run_root) / run_id))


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
