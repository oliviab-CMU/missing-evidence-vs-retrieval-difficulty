"""Append-only on-disk cache of raw judge responses.

The audit is the most expensive step and runs for hours. Without a cache, a
crash, a provider outage, or a deliberate re-run buys every verdict again.
Candidate construction is seeded, so a re-run issues the same prompts and every
completed call is replayed from disk at no cost.

The key covers the judge model id, the generation config that can change the
reply (`KEY_CONFIG_FIELDS`), and the exact system/user prompts, so a different
judge, a different budget/effort, or an edited prompt never reuses a stale
verdict. The raw response is stored verbatim; the audit log keeps it too.

Key scheme history: before 2026-11-22 the key was sha256([model, system,
user]) with no generation config. Entries written under that scheme stay in
the file (it is append-only and never rewritten) but intentionally no longer
hit: they lack config provenance (the 2026-11-22 production audit ran the
judge at the 1024-token default, and those replies must not be replayed under
a different budget or effort).

Truncated replies (`TRUNCATION_MARKER`) are provider failures, not verdicts:
they are returned to the caller (the gate fails closed as `llm_truncated`) but
never persisted, and any already on disk are skipped on load and counted in
`skipped_truncated`, so a re-run with a larger budget re-judges them.
"""
from __future__ import annotations
import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from src.agents.llm import TRUNCATION_MARKER
from src.pairs.audit import JudgeClient

_MISSING = object()

# Generation-config fields that can change a reply, hence part of the key.
# Deliberately excluded: api_key/base_url (credentials/routing, never keyed or
# stored), prices (accounting only) and service_tier (latency/price tier of
# the same model).
KEY_CONFIG_FIELDS = ("temperature", "max_tokens", "api_seed",
                     "reasoning_effort", "use_max_completion_tokens")


def key_config(cfg) -> dict:
    """Cache-key config of an LLMConfig-like object ({} when there is none)."""
    if cfg is None:
        return {}
    return {name: getattr(cfg, name) for name in KEY_CONFIG_FIELDS
            if hasattr(cfg, name)}


def _is_truncated(raw) -> bool:
    return str(raw).strip() == TRUNCATION_MARKER


class CachedJudge(JudgeClient):
    def __init__(self, judge: JudgeClient, path: str | Path, model: str,
                 config: dict | None = None):
        self.judge = judge
        self.path = Path(path)
        self.model = model
        # An explicit config wins; otherwise it is read off the wrapped judge's
        # cfg so a caller cannot forget it. A judge without cfg keys on {}.
        self.config = (dict(config) if config is not None
                       else key_config(getattr(judge, "cfg", None)))
        self.hits = 0
        self.misses = 0
        # Truncated replies bought by THIS invocation (returned, not cached),
        # and truncated records found on disk and ignored at load.
        self.truncated_not_cached = 0
        self.skipped_truncated = 0
        self._lock = threading.Lock()
        self._tls = threading.local()
        self._cache: dict[str, str | None] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                try:
                    record = json.loads(line)
                except ValueError:
                    continue  # a line torn by a crash mid-write; that call is simply re-bought
                if not isinstance(record, dict) or "key" not in record:
                    continue
                if _is_truncated(record.get("raw")):
                    # Cached before truncations were refused: re-judge instead.
                    self.skipped_truncated += 1
                    continue
                self._cache[record["key"]] = record.get("raw")

    def key(self, system: str, user: str) -> str:
        payload = json.dumps([self.model, sorted(self.config.items()),
                              system, user], ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    # Forwarded so the audit's judge_summary records the real model/config and
    # run-level tokens through this wrapper (both were null on 2026-11-22).
    @property
    def cfg(self):
        return getattr(self.judge, "cfg", None)

    @property
    def total_tokens(self):
        """Tokens of THIS invocation only; cache hits spend none."""
        return getattr(self.judge, "total_tokens", None)

    def stats(self) -> dict:
        """Cache counters for provenance (the fingerprint's `judge_cache`)."""
        return {"hits": self.hits, "misses": self.misses,
                "truncated_not_cached": self.truncated_not_cached,
                "skipped_truncated_on_load": self.skipped_truncated}

    @property
    def total_cost_usd(self):
        """Spend of THIS invocation only; cache hits cost nothing."""
        return getattr(self.judge, "total_cost_usd", None)

    @property
    def last_usage(self):
        """Per-call usage of the most recent complete() on this thread.

        The audit reads this immediately after its own complete() and --workers
        shares one judge across threads, so the snapshot is thread-local (as it
        is on the wrapped client). A cache hit spent no tokens and reports None
        -- its verdict records no usage, like an offline gate; a miss forwards
        the wrapped judge's snapshot so per-verdict judge_usage survives caching.
        """
        return getattr(self._tls, "last_usage", None)

    def complete(self, system: str, user: str) -> str:
        key = self.key(system, user)
        with self._lock:
            cached = self._cache.get(key, _MISSING)
        if cached is not _MISSING:
            with self._lock:
                self.hits += 1
            self._tls.last_usage = None
            return cached
        raw = self.judge.complete(system, user)
        # Snapshot the wrapped judge on the SAME thread that just called it; a
        # parallel worker's call cannot overwrite this thread's value.
        usage = getattr(self.judge, "last_usage", None)
        self._tls.last_usage = dict(usage) if isinstance(usage, dict) else None
        with self._lock:
            self.misses += 1
            if _is_truncated(raw):
                # Returned so the gate fails closed, but never cached: a re-run
                # with a larger budget must re-judge rather than replay the cut.
                self.truncated_not_cached += 1
                return raw
            self._cache[key] = raw
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "model": self.model,
                                    "config": self.config,
                                    "system": system[:40], "raw": raw,
                                    "cached_at": datetime.now(timezone.utc).isoformat()},
                                   ensure_ascii=False) + "\n")
        return raw
