"""Build candidate pairs, audit with fallback distractors, freeze dev/heldout sets (spec §1, §5)."""
from __future__ import annotations
import hashlib, json, random
from dataclasses import dataclass, asdict, field
from pathlib import Path
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex
from src.pairs.distractor import generate_candidates, DistractorCandidate
from src.pairs.build_twins import build_pair
from src.pairs.audit import audit_pair, JudgeClient, AuditVerdict, retrieval_diagnostics
from src.pairs.schema import Pair, to_jsonl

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


def _judge_summary(judge: JudgeClient, gate_stats: dict) -> dict:
    """Run-level judge metadata; never raises on a judge that lacks accounting.

    Fakes and alternate clients may omit `cfg`/`total_tokens` entirely; those
    fields degrade to None rather than aborting the audit over logging.
    """
    cfg = getattr(judge, "cfg", None)
    config = ({name: getattr(cfg, name) for name in _JUDGE_CONFIG_FIELDS
               if hasattr(cfg, name)} if cfg is not None else {})
    by_gate = {gate: {"calls": stats["calls"],
                      "total_tokens": stats["total_tokens"]}
               for gate, stats in sorted(gate_stats.items())}
    return {
        "model": getattr(cfg, "model", None),
        "config": config,
        "judge_calls": sum(s["calls"] for s in by_gate.values()),
        "total_tokens": getattr(judge, "total_tokens", None),
        "by_gate": by_gate,
    }


def build_candidates(examples: list[MusiqueExample], seed: int = 0,
                     n_pairs: int = 400) -> list[tuple[Pair, list[DistractorCandidate]]]:
    rng = random.Random(seed)
    pool = list(examples)
    rng.shuffle(pool)
    pool = pool[:n_pairs]
    index = EntityIndex()
    for ex in pool:
        index.add_example(ex)
    # Index is built over the sampled pool only; entity-matched distractors can only
    # come from examples inside that pool.
    out = []
    for i, ex in enumerate(pool):
        cands = generate_candidates(ex, index, max_candidates=3)
        if not cands:
            continue
        out.append((build_pair(ex, cands[0], pair_id=f"p{i:04d}", split="dev"), cands))
    return out

def pairs_digest(pairs: list[Pair]) -> str:
    """sha256 over a pair set's JSONL, order-independent.

    Matches the combined-set digest in the fingerprint so a reader can verify
    that the file it loaded is the file the audit froze.
    """
    lines = sorted(to_jsonl(p) for p in pairs)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def audit_and_freeze(pairs_with_cands, judge: JudgeClient,
                     dev_n: int = 100, heldout_n: int = 250,
                     seed: int = 0, judge_cost: float | None = None) -> FreezeResult:
    frozen, rejected, audit_log = [], [], []
    gate1_cache: dict[str, AuditVerdict] = {}
    # Per-gate judge-call accounting. A verdict with usage is a judge call for
    # that gate; gate 3 (offline BM25) has usage None and is not counted.
    gate_stats: dict[str, dict] = {}
    for pair, cands in pairs_with_cands:
        # try the current pair first, then remaining candidate distractors
        ex_cands = [c for c in cands[1:]]
        current = pair
        attempt = 0
        while True:
            # Gate 1 tests the available twin, which a distractor swap never
            # touches -- reuse the first verdict for retries of the same pair.
            cached_gate1 = gate1_cache.get(current.pair_id)
            verdicts = audit_pair(current, judge, gate1_verdict=cached_gate1)
            if current.pair_id not in gate1_cache:
                gate1_cache[current.pair_id] = verdicts[0]
            attempt += 1
            # Count judge calls once: a cached gate-1 verdict was already
            # counted on the attempt that made the call, and gate 3 is offline.
            for v in verdicts:
                if v is cached_gate1 or v.gate in _OFFLINE_GATES:
                    continue
                stats = gate_stats.setdefault(v.gate, {"calls": 0, "total_tokens": 0})
                stats["calls"] += 1
                tokens = _usage_tokens(v.judge_usage)
                if tokens is not None:
                    stats["total_tokens"] += tokens
            failed = [v for v in verdicts if not v.passed]
            audit_log.append({"pair_id": current.pair_id, "attempt": attempt,
                              "pair": asdict(current), "passed": not failed,
                              "verdicts": [asdict(v) for v in verdicts]})
            if not failed:
                current.construction["retrieval"] = retrieval_diagnostics(current)
                frozen.append(current)
                break
            # Gate 1 tests the available twin, which a distractor swap never
            # touches: a gate-1 failure is guaranteed rejection for every
            # candidate, so stop here instead of spending fresh gate-2/gate-4
            # judge calls on distractors that cannot rescue the pair.
            gate1 = next((v for v in verdicts
                          if v.gate == "gate1_available_answerable"), None)
            if gate1 is not None and not gate1.passed:
                rejected.append((current.pair_id, gate1.gate))
                break
            if not ex_cands:
                rejected.append((current.pair_id, failed[0].gate))
                break
            # rebuild pair with the next candidate distractor
            next_cand = ex_cands.pop(0)
            current = _rebuild(current, next_cand)
    dev, heldout = [], []
    for p in frozen:
        if len(dev) < dev_n:
            p = _retag(p, "dev")
            dev.append(p)
        elif len(heldout) < heldout_n:
            p = _retag(p, "heldout")
            heldout.append(p)
    lines = sorted([to_jsonl(p) for p in dev + heldout])
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    requested = dev_n + heldout_n
    obtained = len(dev) + len(heldout)
    candidates = len(pairs_with_cands)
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
        "yield": {"passed": passed, "candidates": candidates,
                  "rate": passed / candidates if candidates else 0.0},
        "audit_cost_usd": judge_cost,
    }
    if fingerprint["undersized"]:
        print(_undersized_warning(fingerprint))
    return FreezeResult(dev, heldout, rejected, fingerprint, audit_log,
                        judge_summary=_judge_summary(judge, gate_stats))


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
