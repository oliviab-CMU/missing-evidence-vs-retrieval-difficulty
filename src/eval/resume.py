"""Crash-resume for row-per-call result files (episodes, full-context, closed-book).

Every paid call is appended (and flushed) as one JSONL row the moment it is
written, so an interrupted run leaves a valid prefix of its results on disk.
``--resume <file>`` continues that file instead of starting over:

* rows already on disk are kept and their calls are NOT re-made;
* rows that recorded an infrastructure error are re-run (an error is never a
  scientific result, and a comparison refuses a file that still has one);
  the replaced rows are moved, not deleted, to ``<file>.superseded.jsonl``;
* a torn last line (process killed mid-write) is moved there too;
* the run configuration must match the file's recorded ``run_config``
  (except ``git_commit``: a docs-only commit between sessions is harmless;
  ``code_sha256`` still guards episode code). New rows reuse the recorded
  config verbatim, so the finished file has one configuration, exactly as an
  uninterrupted run would, and ``--compare`` accepts it;
* each resume appends a session record to ``<file>.resume.json``.

Truncated episodes are scored failures, not errors, so they are kept.
Re-running them would resample only the outcomes we disliked.

Reading/validating (``load_resume``) is separate from rewriting
(``commit_resume``) so a run can refuse a bad resume before touching any file.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Hashable, Iterable

SUPERSEDED_SUFFIX = ".superseded.jsonl"
RESUME_LOG_SUFFIX = ".resume.json"
# Provenance keys allowed to differ between sessions of one run.
DEFAULT_IGNORED_KEYS = ("git_commit",)


def superseded_path(path) -> Path:
    path = Path(path)
    return path.with_name(path.name + SUPERSEDED_SUFFIX)


def resume_log_path(path) -> Path:
    path = Path(path)
    return path.with_name(path.name + RESUME_LOG_SUFFIX)


@dataclass
class ResumeState:
    path: Path
    kept: list[dict]                  # rows that stay, in file order
    retry: list[dict]                 # error rows that will be re-run
    torn: str | None                  # unparseable last line, if any
    run_config: dict | None           # recorded config, reused for new rows
    run_id: str | None                # recorded run id, reused for new rows
    done_keys: set = field(default_factory=set)


def _describe_diff(stored: dict, current: dict, ignored: Iterable[str]) -> list[str]:
    keys = sorted((set(stored) | set(current)) - set(ignored))
    out = []
    for k in keys:
        if stored.get(k) != current.get(k):
            a, b = stored.get(k), current.get(k)
            if isinstance(a, list) and isinstance(b, list) and max(len(a), len(b)) > 6:
                a, b = f"<{len(a)} items>", f"<{len(b)} items>"
            out.append(f"{k}: file={a!r} now={b!r}")
    return out


def load_resume(path, *, key: Callable[[dict], Hashable],
                needs_retry: Callable[[dict], bool],
                expected_config: dict | None,
                ignored_keys: Iterable[str] = DEFAULT_IGNORED_KEYS,
                config_of: Callable[[dict], dict | None] = lambda r: r.get("run_config")
                ) -> ResumeState:
    """Read and validate a partial results file. Never writes."""
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"--resume: results file not found: {path}")
    lines = path.read_text(encoding="utf-8").splitlines()
    rows: list[dict] = []
    torn = None
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            # Only the final line can be torn by a kill mid-write; anything
            # earlier means the file was edited or corrupted.
            if any(l.strip() for l in lines[i + 1:]):
                raise SystemExit(f"--resume: {path} line {i + 1} is not valid JSON "
                                 f"and is not the last line; refusing to guess")
            torn = line
    if not rows:
        raise SystemExit(f"--resume: {path} has no complete rows; start a new run")
    configs = [config_of(r) for r in rows]
    if any(c != configs[0] for c in configs):
        raise SystemExit(f"--resume: {path} mixes run configurations; refusing")
    stored = configs[0]
    if expected_config is not None:
        if not stored:
            raise SystemExit(f"--resume: {path} has no recorded run_config "
                             f"(legacy file); it cannot be resumed safely")
        diff = _describe_diff(stored, expected_config, ignored_keys)
        if diff:
            raise SystemExit(
                f"--resume: this invocation does not match the run in {path}. "
                f"Pass the same flags/env as the original run.\n  "
                + "\n  ".join(diff))
    seen = set()
    kept, retry = [], []
    for r in rows:
        k = key(r)
        if k in seen:
            raise SystemExit(f"--resume: duplicate row {k!r} in {path}; refusing")
        seen.add(k)
        (retry if needs_retry(r) else kept).append(r)
    run_id = next((r.get("run_id") for r in rows if r.get("run_id")), None)
    return ResumeState(path=path, kept=kept, retry=retry, torn=torn,
                       run_config=stored, run_id=run_id,
                       done_keys={key(r) for r in kept})


def commit_resume(state: ResumeState, session: dict | None = None) -> None:
    """Move error/torn rows aside, rewrite the file atomically, log the session."""
    path = state.path
    if state.retry or state.torn is not None:
        with superseded_path(path).open("a", encoding="utf-8") as f:
            for r in state.retry:
                f.write(json.dumps(r, default=str) + "\n")
            if state.torn is not None:
                f.write(json.dumps({"torn_line": state.torn}) + "\n")
            f.flush()
            os.fsync(f.fileno())
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for r in state.kept:
                f.write(json.dumps(r, default=str) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    log_path = resume_log_path(path)
    try:
        log = json.loads(log_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log = {"sessions": []}
    log["sessions"].append({
        "resumed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows_kept": len(state.kept), "rows_rerun": len(state.retry),
        "torn_line_dropped": state.torn is not None, **(session or {})})
    log_path.write_text(json.dumps(log, indent=2), encoding="utf-8")
