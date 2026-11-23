"""Build candidate pairs, audit with fallback distractors, freeze dev/heldout sets (spec §1, §5)."""
from __future__ import annotations
import hashlib, json, os, random
from typing import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict, field
from pathlib import Path
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex
from src.pairs.distractor import generate_candidates, DistractorCandidate
from src.pairs.build_twins import build_pair
from src.pairs.audit import (audit_pair, JudgeClient,
                             retrieval_diagnostics, is_hard)
from src.pairs.schema import Pair, to_jsonl, from_jsonl

@dataclass
class FreezeResult:
    dev: list[Pair]
    heldout: list[Pair]
    rejected: list[tuple[str, str]]  # (pair_id, gate that finally failed)
    fingerprint: dict
    audit_log: list[dict] = field(default_factory=list)
    # Run-level judge-call accounting; written to judge_summary.json by write_sets.
    judge_summary: dict = field(default_factory=dict)


# Judge config fields worth persisting for reproducibility. Curated (not
# `dataclasses.fields`) so credentials such as `api_key`/`base_url` can never
# leak into an artifact. Fields absent from a given LLMConfig are skipped.
_JUDGE_CONFIG_FIELDS = ("model", "temperature", "max_tokens", "api_seed",
                        "reasoning_effort", "use_max_completion_tokens")


# Gates computed without a judge call; their verdicts carry no usage and must
# not be counted as judge calls in the summary.
_OFFLINE_GATES = frozenset({"gate3_distractor_retrievable"})


def _usage_tokens(usage) -> int | None:
    """Total tokens from a `last_usage` snapshot, tolerating a partial dict."""
    if not isinstance(usage, dict):
        return None
    total = usage.get("total_tokens")
    if total is not None:
        return total
    prompt, completion = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if prompt is None and completion is None:
        return None
    return (prompt or 0) + (completion or 0)


def _whole_audit_by_gate(audit_log: list[dict]) -> dict:
    """Per-gate judge verdicts/tokens over the WHOLE verdict log.

    The log of a resumed audit includes the entries replayed from earlier
    invocations, so this covers every finished candidate, unlike the
    per-invocation `by_gate`. Gate 1 is counted once per pair_id: a retried
    distractor attempt replays attempt 1's gate-1 verdict, usage included.
    `billed_calls` counts verdicts carrying usage (a cache hit carries none).
    Candidates in flight when an invocation crashed never reached the log, so
    this is a lower bound on calls actually made.
    """
    stats: dict[str, dict] = {}
    gate1_seen: set = set()
    for entry in audit_log:
        for verdict in entry.get("verdicts") or []:
            gate = verdict.get("gate")
            if gate is None or gate in _OFFLINE_GATES:
                continue
            if gate == "gate1_available_answerable":
                pid = verdict.get("pair_id", entry.get("pair_id"))
                if pid in gate1_seen:
                    continue
                gate1_seen.add(pid)
            s = stats.setdefault(gate, {"verdicts": 0, "billed_calls": 0,
                                        "total_tokens": 0})
            s["verdicts"] += 1
            tokens = _usage_tokens(verdict.get("judge_usage"))
            if verdict.get("judge_usage") is not None:
                s["billed_calls"] += 1
            if tokens is not None:
                s["total_tokens"] += tokens
    return dict(sorted(stats.items()))


def _judge_summary(judge: JudgeClient, gate_stats: dict,
                   audit_log: list[dict] | None = None,
                   resumed: bool = False) -> dict:
    """Run-level judge metadata; never raises on a judge that lacks accounting.

    Fakes and alternate clients may omit `cfg`/`total_tokens` entirely; those
    fields degrade to None rather than aborting the audit over logging.
    `judge_calls`/`total_tokens`/`by_gate` cover THIS invocation only (named by
    `scope`); `whole_audit` aggregates the full verdict log across resumes.
    """
    cfg = getattr(judge, "cfg", None)
    config = ({name: getattr(cfg, name) for name in _JUDGE_CONFIG_FIELDS
               if hasattr(cfg, name)} if cfg is not None else {})
    by_gate = {gate: {"calls": stats["calls"],
                      "total_tokens": stats["total_tokens"]}
               for gate, stats in sorted(gate_stats.items())}
    whole = _whole_audit_by_gate(audit_log or [])
    return {
        "model": getattr(cfg, "model", None),
        "config": config,
        "scope": "this_invocation",
        "resumed": resumed,
        "judge_calls": sum(s["calls"] for s in by_gate.values()),
        "total_tokens": getattr(judge, "total_tokens", None),
        "by_gate": by_gate,
        "whole_audit": {
            "scope": "whole_audit_from_verdict_log",
            "judge_verdicts": sum(s["verdicts"] for s in whole.values()),
            "billed_calls": sum(s["billed_calls"] for s in whole.values()),
            "total_tokens": sum(s["total_tokens"] for s in whole.values()),
            "by_gate": whole,
        },
    }


# --- incremental progress (crash-resume) ------------------------------------
# The audit is a multi-hour spend. Results are appended here as each candidate
# finishes so a crash loses at most the in-flight chunk, not every pair frozen
# so far. The canonical write_sets outputs supersede this file: the runner
# deletes it once they are written.
_PROGRESS_FILENAME = "audit_progress.jsonl"


def progress_path_for(audit_dir: str | Path) -> Path:
    """Location of the incremental progress log for an audit directory."""
    return Path(audit_dir) / _PROGRESS_FILENAME


@dataclass
class _ResumeState:
    """Finished candidates replayed from a partial progress log."""
    frozen: list[Pair]
    rejected: list[tuple[str, str]]
    audit_log: list[dict]
    # First-line metadata (seed, candidate count, judge model) written when the
    # log was created. Callers use it to refuse a resume whose inputs differ.
    header: dict | None = None

    @property
    def done_ids(self) -> set[str]:
        return ({p.pair_id for p in self.frozen}
                | {pid for pid, _ in self.rejected})


def load_progress(path: str | Path | None) -> _ResumeState:
    """Replay an incremental progress log; tolerates a torn final line.

    Each line is one finished candidate: either a frozen pair (the full record
    plus its verdict log) or a rejection (pair id and the gate that failed). A
    duplicated pair id is ignored after its first occurrence, so a crash that
    tore an append cannot double-count a pair on resume. A missing file is an
    empty state, not an error.
    """
    frozen, rejected, audit_log = [], [], []
    seen: set[str] = set()
    header = None
    if not path:
        return _ResumeState(frozen, rejected, audit_log)
    p = Path(path)
    if not p.exists():
        return _ResumeState(frozen, rejected, audit_log)
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue  # torn line from a crash mid-write; that pair is re-audited
        if rec.get("kind") == "header":
            header = rec
            continue
        pid = rec.get("pair_id")
        if not pid or pid in seen:
            continue
        try:
            if rec.get("kind") == "frozen" and rec.get("pair"):
                pair = from_jsonl(json.dumps(rec["pair"], ensure_ascii=False))
                frozen.append(pair)
            elif rec.get("kind") == "rejected" and rec.get("gate"):
                rejected.append((pid, rec["gate"]))
            else:
                continue
        except (KeyError, TypeError, ValueError):
            continue  # malformed record: re-audit the pair rather than crash
        seen.add(pid)
        audit_log.extend(rec.get("log") or [])
    return _ResumeState(frozen, rejected, audit_log, header)


def _progress_header(items, seed: int) -> dict:
    """Inputs that must match for a progress log to be resumable.

    The candidate order is a function of the corpus and seed, so the same seed
    and candidate count re-yields the same pair ids; a different judge would
    make the replayed verdicts incomparable. Recorded once at log creation.
    """
    return {"kind": "header", "seed": seed, "candidates": len(items),
            "first_pair": items[0][0].pair_id if items else None,
            "last_pair": items[-1][0].pair_id if items else None}


# Full-corpus index cache, keyed by the exact example objects supplied. Building
# the index over ~14k examples / ~287k paragraphs takes ~1 minute, and
# build_candidates may be called repeatedly in one process (tests, diagnostics,
# re-audits), so an id-identity cache keeps that a one-off cost. The signature
# is the tuple of example ids; callers that pass a different list rebuild.
_INDEX_CACHE: dict[tuple, EntityIndex] = {}


def _corpus_index(examples: list[MusiqueExample]) -> EntityIndex:
    key = tuple(id(ex) for ex in examples)
    index = _INDEX_CACHE.get(key)
    if index is None:
        index = EntityIndex()
        for ex in examples:
            index.add_example(ex)
        # One entry is enough: keeping many full-corpus indexes would defeat
        # the memory savings of not rebuilding. Tests use small toy corpora, so
        # an id-keyed single entry still hits across calls with the same list.
        _INDEX_CACHE.clear()
        _INDEX_CACHE[key] = index
    return index


def build_candidates(examples: list[MusiqueExample], seed: int = 0,
                     n_pairs: int = 400,
                     on_progress: Callable[[int, int], None] | None = None,
                     ) -> list[tuple[Pair, list[DistractorCandidate]]]:
    """Sample n_pairs questions, each with ranked distractor candidates.

    Candidate ranking is CPU-bound; `generate_candidates` caches per-question
    work (see `_Gate3Ranker`), about 0.6 s per question on the full corpus.
    ``on_progress(done, total)`` is called as each question finishes, because
    nothing else is written until the whole set is built.

    The entity index is built over the FULL filtered corpus, not the sampled
    pool: entity-matched distractor supply must not depend on the audit n. On
    the sampled-pool index, a pair's hop-1 entity could only match paragraphs
    from the ~n sampled examples (4/36 entity-matched primaries at n=36);
    against the full corpus the same pair sees every candidate the corpus can
    offer.
    """
    rng = random.Random(seed)
    pool = list(examples)
    rng.shuffle(pool)
    pool = pool[:n_pairs]
    index = _corpus_index(examples)
    ranked = list(_with_progress(
        (generate_candidates(ex, index, max_candidates=3) for ex in pool),
        len(pool), on_progress))
    out = []
    for i, (ex, cands) in enumerate(zip(pool, ranked)):
        if not cands:
            continue
        out.append((build_pair(ex, cands[0], pair_id=f"p{i:04d}", split="dev"), cands))
    return out


def _with_progress(items, total: int, on_progress):
    for done, item in enumerate(items, start=1):
        if on_progress is not None:
            on_progress(done, total)
        yield item

def pairs_digest(pairs: list[Pair]) -> str:
    """sha256 over a pair set's JSONL, order-independent.

    Matches the combined-set digest in the fingerprint so a reader can verify
    that the file it loaded is the file the audit froze.
    """
    lines = sorted(to_jsonl(p) for p in pairs)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _audit_candidate(pair: Pair, cands: list[DistractorCandidate], judge: JudgeClient):
    """Audit one candidate, retrying its alternate distractors.

    Returns ``(frozen_pair_or_None, log_entries, failed_gate_or_None)``. Gate 1
    depends only on the available twin, so it is judged at most once per pair,
    and a gate-1 failure ends the pair: no distractor swap can fix it.
    """
    log = []
    remaining = list(cands[1:])
    current = pair
    gate1 = None
    attempt = 0
    while True:
        verdicts = audit_pair(current, judge, gate1_verdict=gate1)
        attempt += 1
        gate1 = next((v for v in verdicts if v.gate == "gate1_available_answerable"), gate1)
        failed = [v for v in verdicts if not v.passed]
        log.append({"pair_id": current.pair_id, "attempt": attempt,
                    "pair": asdict(current), "passed": not failed,
                    "verdicts": [asdict(v) for v in verdicts]})
        if not failed:
            current.construction["retrieval"] = retrieval_diagnostics(current)
            # Difficulty label (support rank outside the BM25 top-5) is computed
            # only for pairs that passed every gate: the frozen set is what the
            # hard-quota stratification draws from.
            current.construction["hard"] = is_hard(
                current, current.construction["retrieval"])
            current.hard = current.construction["hard"]
            return current, log, None
        if not remaining or failed[0].gate == "gate1_available_answerable":
            return None, log, failed[0].gate
        current = _rebuild(current, remaining.pop(0))


def audit_and_freeze(pairs_with_cands, judge: JudgeClient,
                     dev_n: int = 100, heldout_n: int = 250,
                     seed: int = 0, judge_cost: float | None = None,
                     hard_quota: int = 0,
                     workers: int = 1,
                     resume_state: _ResumeState | None = None,
                     progress_path: str | Path | None = None) -> FreezeResult:
    """Audit candidates in order until dev_n + heldout_n pairs are frozen.

    `hard_quota` guarantees that many hard pairs (any grounded support rank
    >= 5; see `audit.is_hard`) reach the frozen split before easy pairs fill
    the remainder, and distributes hard pairs across dev and heldout in
    proportion to the requested split sizes. Dev-first filling would leave the
    heldout split easy-only, so calibration (hard-enriched dev) and evaluation
    (easy-only heldout) would no longer measure the same policy. Gates are
    never relaxed to fill the quota: when fewer hard pairs pass, the shortfall
    is logged and the quota goes unmet.

    Candidates are processed in chunks of ``workers`` (in parallel when
    ``workers > 1``; the judge must then be thread-safe) and auditing stops
    after the chunk that fills the target, so no judge spend goes to pairs
    that could never be used. Results are consumed in candidate order, so the
    frozen set does not depend on thread scheduling.

    Crash resilience: when ``progress_path`` is given, each finished candidate
    is appended to it (a one-line JSON record) as soon as its chunk is
    consumed, and fsynced. ``resume_state`` (see ``load_progress``) supplies
    candidates already finished by an earlier invocation; those are skipped
    (by pair id) and their frozen pairs/rejections/log are carried into this
    result, so the resumed run yields the same frozen set as an uninterrupted
    one. ``judge_summary`` counts only calls made by THIS invocation (`judge`
    is a fresh client), so a resumed run's `audit_cost_usd`/tokens reflect
    only new spend; the judge cache makes replayed calls free.
    """
    if workers < 1:
        raise ValueError("workers must be positive")
    frozen, rejected, audit_log = [], [], []
    hard_flags: dict[str, bool] = {}
    # Per-gate judge-call accounting. A verdict with usage is a judge call for
    # that gate; gate 3 (offline BM25) has usage None and is not counted.
    gate_stats: dict[str, dict] = {}
    items = list(pairs_with_cands)
    resumed = resume_state or _ResumeState([], [], [])
    done_ids = resumed.done_ids
    if done_ids:
        frozen.extend(resumed.frozen)
        rejected.extend(resumed.rejected)
        audit_log.extend(resumed.audit_log)
        for p in resumed.frozen:
            hard_flags[p.pair_id] = bool(getattr(p, "hard", False))
    progress = None
    if progress_path is not None:
        pp = Path(progress_path)
        pp.parent.mkdir(parents=True, exist_ok=True)
        header = _progress_header(items, seed)
        if pp.exists() and pp.stat().st_size:
            # Existing log: the header must agree with this invocation's
            # inputs, or the replayed pairs are from a different audit.
            prior = resumed.header
            if prior:
                mismatch = [k for k in ("seed", "candidates", "first_pair",
                                        "last_pair")
                            if prior.get(k) != header[k]]
                if mismatch:
                    raise ValueError(
                        "cannot resume audit progress: inputs differ in "
                        f"{', '.join(mismatch)} (log {prior} vs now "
                        f"{ {k: header[k] for k in mismatch} })")
            progress = pp.open("a", encoding="utf-8")
        else:
            progress = pp.open("w", encoding="utf-8")
            progress.write(json.dumps(header, ensure_ascii=False) + "\n")

    def _flush(outcomes) -> None:
        """Append each finished candidate and fsync the batch once."""
        if progress is None:
            return
        for accepted, log, failed_gate in outcomes:
            pid = log[-1]["pair_id"] if log else None
            if accepted is not None:
                rec = {"kind": "frozen", "pair_id": accepted.pair_id,
                       "pair": asdict(accepted), "log": log}
            elif pid is not None:
                rec = {"kind": "rejected", "pair_id": pid,
                       "gate": failed_gate, "log": log}
            else:
                continue
            progress.write(json.dumps(rec, ensure_ascii=False) + "\n")
        progress.flush()
        os.fsync(progress.fileno())

    target = dev_n + heldout_n
    wanted_hard = max(0, min(hard_quota, target))
    audited = 0
    # Candidates this result accounts for from the prior invocation. Counted
    # over the whole list, not just the chunks reached: a resumed run can stop
    # on its first chunk with the target already filled by replayed pairs.
    skipped = sum(1 for p, _ in items if p.pair_id in done_ids)
    executor = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None
    try:
        for start in range(0, len(items), workers):
            # Early stop must still leave room for the hard quota: with the
            # quota unmet, hard candidates later in the audit order could not
            # fill their reserved slots, so keep auditing until the target AND
            # the quota are met (or candidates run out).
            if len(frozen) >= target and sum(hard_flags.values()) >= wanted_hard:
                break
            chunk = items[start:start + workers]
            # A candidate finished by the prior invocation is replayed from the
            # progress log; auditing it again would only re-buy cached calls.
            pending = [(p, c) for p, c in chunk if p.pair_id not in done_ids]
            if not pending:
                continue
            if executor is None:
                outcomes = [_audit_candidate(p, c, judge) for p, c in pending]
            else:
                outcomes = list(executor.map(lambda item: _audit_candidate(*item, judge), pending))
            _flush(outcomes)
            for accepted, log, failed_gate in outcomes:
                audited += 1
                audit_log.extend(log)
                for entry in log:
                    for verdict in entry["verdicts"]:
                        gate = verdict["gate"]
                        if gate in _OFFLINE_GATES:
                            continue
                        # A retried attempt replays attempt 1's gate-1 verdict
                        # (the available twin never changes); counting it again
                        # would inflate the per-gate call count.
                        if gate == "gate1_available_answerable" and entry["attempt"] > 1:
                            continue
                        stats = gate_stats.setdefault(gate,
                                                      {"calls": 0, "total_tokens": 0})
                        stats["calls"] += 1
                        tokens = _usage_tokens(verdict.get("judge_usage"))
                        if tokens is not None:
                            stats["total_tokens"] += tokens
                if accepted is not None:
                    frozen.append(accepted)
                    hard_flags[accepted.pair_id] = bool(
                        getattr(accepted, "hard", False))
                else:
                    rejected.append((log[-1]["pair_id"], failed_gate))
    finally:
        if executor is not None:
            executor.shutdown(wait=True)
        if progress is not None:
            progress.close()
    dev, heldout = [], []
    # Stratified selection: hard pairs get reserved slots up to `hard_quota`
    # before easy pairs fill the rest. Hard pairs were the supply-skew victim
    # (27% freeze vs 52% easy): they pass gates on merit but were crowded out
    # of the frozen set, so they must not simply queue behind easy candidates.
    # The reservation is then stratified WITHIN each split: filling dev first
    # would leave heldout easy-only, so calibration (hard-enriched dev) and
    # evaluation (easy-only heldout) would select a policy under different
    # difficulty compositions. Order within each stratum is the audit order
    # (deterministic given seed).
    hard_frozen = [p for p in frozen if hard_flags.get(p.pair_id)]
    easy_frozen = [p for p in frozen if not hard_flags.get(p.pair_id)]
    quota = max(0, min(hard_quota, dev_n + heldout_n))
    if quota:
        # quota 0 disables stratification entirely and keeps the original
        # audit order; otherwise hard pairs are dealt to the splits in
        # proportion to the requested sizes, and easy pairs fill the rest.
        if len(hard_frozen) < quota:
            print(_hard_shortfall_warning(len(hard_frozen), quota))
        hard_dev_n, hard_heldout_n = _hard_split_counts(
            len(hard_frozen), dev_n, heldout_n)
        if len(hard_frozen) and dev_n and heldout_n and not (
                hard_dev_n and hard_heldout_n):
            print(_hard_unstratified_warning(
                len(hard_frozen), hard_dev_n, hard_heldout_n))
        dev = [_retag(p, "dev") for p in hard_frozen[:hard_dev_n]]
        heldout = [_retag(p, "heldout")
                   for p in hard_frozen[hard_dev_n:hard_dev_n + hard_heldout_n]]
        # Any hard pairs not allocated (only possible when a split's capacity
        # clips its proportional share) keep priority over easy pairs.
        filler = hard_frozen[hard_dev_n + hard_heldout_n:] + easy_frozen
    else:
        filler = frozen
    for p in filler:
        if len(dev) < dev_n:
            dev.append(_retag(p, "dev"))
        elif len(heldout) < heldout_n:
            heldout.append(_retag(p, "heldout"))
    dev_hard = sum(1 for p in dev if hard_flags.get(p.pair_id))
    heldout_hard = sum(1 for p in heldout if hard_flags.get(p.pair_id))
    lines = sorted([to_jsonl(p) for p in dev + heldout])
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    requested = dev_n + heldout_n
    obtained = len(dev) + len(heldout)
    # Candidates this result accounts for: audited now plus those replayed
    # from a prior invocation. Passing `passed` includes resumed frozen pairs,
    # so the yield rate stays comparable across a crash/resume.
    candidates = audited + skipped
    passed = len(frozen)
    if judge_cost is None:
        # Callers need not thread the ledger: a judge that tracks cost exposes
        # `total_cost_usd`, and reading it here (after the gates ran) reports
        # the actual audit spend. Fakes without the attribute yield None.
        judge_cost = getattr(judge, "total_cost_usd", None)
    fingerprint = {
        "sha256": digest,
        # Per-split digests let the runner verify whichever file it loaded.
        "split_sha256": {"dev": pairs_digest(dev), "heldout": pairs_digest(heldout)},
        "counts": {"dev": len(dev), "heldout": len(heldout), "rejected": len(rejected)},
        "requested": {"dev": dev_n, "heldout": heldout_n},
        "undersized": obtained < requested,
        "seed": seed,
        # Audit yield lets `--n` be sized from observed data: n = wanted / rate.
        # `candidates` counts AUDITED candidates; auditing stops once the
        # target is filled, so `candidates_built` may be larger.
        "yield": {"passed": passed, "candidates": candidates,
                  "rate": passed / candidates if candidates else 0.0},
        # Difficulty stratification of the frozen set (hard = any grounded
        # support rank >= 5); downstream analysis can stratify on this. The
        # per-split counts (`dev`/`heldout`) make the composition auditable
        # from the artifact alone: a heldout split with zero hard pairs would
        # silently make the headline evaluation easy-only. With early stop,
        # `shortfall` is measured against what the run could have frozen: a
        # quota the run never had candidates to fill is still a shortfall for
        # the frozen set, but `stopped_early` below says whether more supply
        # existed.
        "hard": {"frozen": len(hard_frozen), "quota": quota,
                 "shortfall": max(0, quota - len(hard_frozen)),
                 "dev": dev_hard, "heldout": heldout_hard},
        "candidates_built": len(items),
        "stopped_early": audited + skipped < len(items),
        "audit_cost_usd": judge_cost,
    }
    if fingerprint["undersized"]:
        print(_undersized_warning(fingerprint))
    return FreezeResult(dev, heldout, rejected, fingerprint, audit_log,
                        judge_summary=_judge_summary(judge, gate_stats, audit_log,
                                                     resumed=bool(done_ids)))


def _hard_split_counts(hard_total: int, dev_n: int, heldout_n: int) -> tuple[int, int]:
    """Allocate `hard_total` hard pairs across dev/heldout proportionally.

    Dev receives ``round(dev_n / (dev_n + heldout_n) * hard_total)`` and
    heldout the rest, so the hard rate is comparable across splits (dev-first
    filling would make heldout easy-only). Each requested (non-empty) split is
    guaranteed one hard pair when supply allows; when hard supply cannot cover
    both, everything goes to dev (or heldout if dev is empty). Capacity is
    never exceeded; unallocated surplus is returned to the frozen pool.
    """
    if hard_total <= 0:
        return 0, 0
    total = dev_n + heldout_n
    if total <= 0:
        return 0, 0
    split_count = int(dev_n > 0) + int(heldout_n > 0)
    if hard_total < split_count:
        return (min(hard_total, dev_n), 0) if dev_n > 0 else (
            0, min(hard_total, heldout_n))
    dev_min = 1 if dev_n > 0 else 0
    held_min = 1 if heldout_n > 0 else 0
    dev_hard = round(dev_n / total * hard_total)
    dev_hard = max(dev_min, min(dev_hard, hard_total - held_min))
    dev_hard = min(dev_hard, dev_n)
    heldout_hard = min(hard_total - dev_hard, heldout_n)
    return dev_hard, heldout_hard


def _hard_unstratified_warning(hard_frozen: int, dev_hard: int,
                               heldout_hard: int) -> str:
    return (f"WARNING: hard pairs too few to stratify — {hard_frozen} hard "
            f"pairs frozen; allocating dev {dev_hard}, heldout {heldout_hard} "
            f"rather than splitting proportionally across both.")


def _hard_shortfall_warning(hard_frozen: int, quota: int) -> str:
    return (f"WARNING: hard-pair quota unmet — {hard_frozen} hard pairs passed "
            f"gates, quota {quota}; freezing what passed (gates are not "
            f"relaxed to fill the quota).")


def _undersized_warning(fingerprint: dict) -> str:
    counts = fingerprint["counts"]
    requested = fingerprint["requested"]
    obtained = counts["dev"] + counts["heldout"]
    wanted = requested["dev"] + requested["heldout"]
    return (f"WARNING: undersized pair set — requested {wanted} pairs "
            f"(dev {requested['dev']} + heldout {requested['heldout']}), "
            f"obtained {obtained} (dev {counts['dev']} + heldout {counts['heldout']}); "
            f"shortfall {wanted - obtained}. Increase --n or relax gates.")

def _rebuild(pair: Pair, cand: DistractorCandidate) -> Pair:
    """Swap in a different distractor, preserving ids. Reuses build_pair logic via twin surgery."""
    import copy
    new = copy.deepcopy(pair)
    slot = copy.deepcopy(cand.paragraph)
    slot.idx = new.missing.removed_paragraph_idx
    if any((p.title, p.text) == (slot.title, slot.text) for p in new.available.paragraphs):
        raise ValueError("replacement duplicates a paragraph in the target pool")
    pos = next(i for i, p in enumerate(new.missing.paragraphs) if p.idx == new.missing.removed_paragraph_idx)
    new.missing.paragraphs[pos] = slot
    new.construction = {"distractor_source": cand.source, "rationale": cand.rationale}
    new.missing.distractor = slot
    return new

def _retag(pair: Pair, split: str) -> Pair:
    pair.split = split
    pair.status = "frozen"
    return pair

def write_sets(result: FreezeResult, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    def dump(name, pairs):
        with open(out / name, "w", encoding="utf-8") as f:
            for p in pairs:
                f.write(to_jsonl(p) + "\n")
    with open(out / "audit_verdicts.jsonl", "w", encoding="utf-8") as f:
        for entry in result.audit_log:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    dump("dev_pairs.jsonl", result.dev)
    dump("heldout_pairs.jsonl", result.heldout)
    # `undersized` travels in the fingerprint; audit_and_freeze already warned.
    (out / "pairs_fingerprint.json").write_text(
        json.dumps(result.fingerprint, indent=2), encoding="utf-8")
    # Run-level judge metadata (model/config/tokens/calls) lives beside the
    # fingerprint so a run's judge spend is reproducible without the raw log.
    if result.judge_summary:
        (out / "judge_summary.json").write_text(
            json.dumps(result.judge_summary, indent=2), encoding="utf-8")
