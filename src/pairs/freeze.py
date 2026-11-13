"""Build candidate pairs, audit with fallback distractors, freeze dev/heldout sets (spec §1, §5)."""
from __future__ import annotations
import hashlib, json, random
from dataclasses import dataclass
from pathlib import Path
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex
from src.pairs.distractor import generate_candidates, DistractorCandidate
from src.pairs.build_twins import build_pair
from src.pairs.audit import audit_pair, JudgeClient, AuditVerdict
from src.pairs.schema import Pair, to_jsonl

@dataclass
class FreezeResult:
    dev: list[Pair]
    heldout: list[Pair]
    rejected: list[tuple[str, str]]  # (pair_id, gate that finally failed)
    fingerprint: dict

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
    frozen, rejected = [], []
    gate1_cache: dict[str, AuditVerdict] = {}
    for pair, cands in pairs_with_cands:
        # try the current pair first, then remaining candidate distractors
        ex_cands = [c for c in cands[1:]]
        current = pair
        while True:
            # Gate 1 tests the available twin, which a distractor swap never
            # touches -- reuse the first verdict for retries of the same pair.
            verdicts = audit_pair(current, judge,
                                  gate1_verdict=gate1_cache.get(current.pair_id))
            if current.pair_id not in gate1_cache:
                gate1_cache[current.pair_id] = verdicts[0]
            failed = [v for v in verdicts if not v.passed]
            if not failed:
                frozen.append(current)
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
    return FreezeResult(dev, heldout, rejected, fingerprint)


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
    new.missing.paragraphs[new.missing.removed_paragraph_idx] = slot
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
    dump("dev_pairs.jsonl", result.dev)
    dump("heldout_pairs.jsonl", result.heldout)
    # `undersized` travels in the fingerprint; audit_and_freeze already warned.
    (out / "pairs_fingerprint.json").write_text(
        json.dumps(result.fingerprint, indent=2), encoding="utf-8")
