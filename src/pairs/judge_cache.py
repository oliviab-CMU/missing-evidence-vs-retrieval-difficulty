"""Append-only on-disk cache of raw judge responses.

The audit is the most expensive step and runs for hours. Without a cache, a
crash, a provider outage, or a deliberate re-run buys every verdict again.
Candidate construction is seeded, so a re-run issues the same prompts and every
completed call is replayed from disk at no cost.

The key covers the judge model id and the exact system/user prompts, so a
different judge or an edited prompt never reuses a stale verdict. The raw
response is stored verbatim; the audit log keeps it too.
"""
from __future__ import annotations
import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from src.pairs.audit import JudgeClient


class CachedJudge(JudgeClient):
    def __init__(self, judge: JudgeClient, path: str | Path, model: str):
        self.judge = judge
        self.path = Path(path)
        self.model = model
        self.hits = 0
        self.misses = 0
        self._lock = threading.Lock()
        self._cache: dict[str, str | None] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                try:
                    record = json.loads(line)
                except ValueError:
                    continue  # a line torn by a crash mid-write; that call is simply re-bought
                self._cache[record["key"]] = record["raw"]

    def key(self, system: str, user: str) -> str:
        payload = json.dumps([self.model, system, user], ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @property
    def total_cost_usd(self):
        """Spend of THIS invocation only; cache hits cost nothing."""
        return getattr(self.judge, "total_cost_usd", None)

    def complete(self, system: str, user: str) -> str:
        key = self.key(system, user)
        with self._lock:
            if key in self._cache:
                self.hits += 1
                return self._cache[key]
        raw = self.judge.complete(system, user)
        with self._lock:
            self.misses += 1
            self._cache[key] = raw
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "model": self.model,
                                    "system": system[:40], "raw": raw,
                                    "cached_at": datetime.now(timezone.utc).isoformat()},
                                   ensure_ascii=False) + "\n")
        return raw
