"""Offline E5.1 error taxonomy and E5.2 feature-outcome analysis (DESCRIPTIVE).

    python -m src.eval.analysis --results results/<run>.jsonl [...] \\
        --pairs src/data/audit_<v>/heldout_pairs.jsonl [...] \\
        [--closed-book results/closed_book/<model>.jsonl ...] \\
        [--closed-book-exclude <pair_id> ...] \\
        [--out results/analysis/<timestamp>/]

``--closed-book-exclude`` (decision 2026-11-27, findings step 3) excludes the
named closed-book *error* rows from the covariate: those pairs fall in the
``not_probed`` stratum and stay in every outcome table. Any other error row is
still refused, a listed pair that is an error row in no file is refused, and
provenance records what was excluded per file.

No model calls, no network. Each ``--results`` file is one (model, policy) run
written by ``src.run_experiment`` (episodes, ``--pilot`` or one
``--calibrate`` grid value). Every episode is re-classified with
``metrics.classify_episode`` under the current scoring rule (lenient primary,
strict secondary, reviewed pair annotations), exactly like ``--compare``.

Outputs (``--out``, default ``results/analysis/<timestamp>/``; an existing
directory is refused):

- ``pair_features.csv``: one row per pair: construction and annotation
  features plus the per-model closed-book covariate.
- ``episode_outcomes.csv``: one row per pair x model x policy x condition.
- ``pair_outcomes.csv``: one row per pair x model x policy (joint success).
- ``error_taxonomy.csv`` (E5.1): category k/n with Wilson 95% per run x
  condition, overall and split by difficulty and distractor source.
- ``feature_outcome.csv`` (E5.2): both-decisions k/n (lenient, strict beside
  it) with Wilson 95% per run within strata.
- ``paired_differences.csv`` (E5.2): each policy vs ``standard`` within the
  same model, split, turn cap and stratum (``stats.paired_comparison``).
- ``summary.json``, ``summary.md``, ``provenance.json``.

E5.2 is DESCRIPTIVE, not confirmatory: no multiplicity correction, and no
p-values are written (the confirmatory test is ``--compare`` plus
``src.eval.contrasts``). Strata with fewer than ``TOO_SMALL_N`` pairs are
reported and flagged "too small". Runs are never pooled across models,
policies, splits, turn caps or seeds: each run is its own row.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from src.eval.annotations import annotation_report, load_annotations
from src.eval.metrics import PRIMARY_METRIC, classify_episode, is_infrastructure_error
from src.eval.report import count
from src.eval.stats import paired_comparison
from src.pairs.freeze import pairs_digest
from src.tracking.run_context import sanitize_model
from src.tracking.wandb_tracker import CATEGORY_RENAMES

BASELINE_POLICY = "standard"
TOO_SMALL_N = 10
DESCRIPTIVE_LABEL = "DESCRIPTIVE, not confirmatory; no multiplicity correction"
TOO_SMALL_LABEL = "too small"
DEGENERATE_SENSITIVITY_LABEL = (
    "SENSITIVITY ANALYSIS ONLY: excluding_degenerate drops pairs reviewed as degenerate "
    "(src/eval/pair_annotations.json); every other stratum keeps them")
CURRENT_HEURISTIC_LABEL = (
    "HEURISTIC: question_mentions_current is a regex on the question text "
    "(current/currently/present/now), a rough flag for time-sensitive gold, not a review")
# Heuristic time-sensitivity flag on the question text (named as heuristic
# everywhere it is reported).
CURRENT_RE = re.compile(r"\b(current|currently|present|now)\b", re.IGNORECASE)

AVAILABLE_CATEGORIES = ("correct_supported", "correct_lenient_only", "unsupported_answer",
                        "premature_abstention", "forced_abstention", "exhausted", "truncated")
MISSING_CATEGORIES = ("correct_abstention", "unsupported_answer", "exhausted", "truncated")
CATEGORIES = {"available": AVAILABLE_CATEGORIES, "missing": MISSING_CATEGORIES}
# Plain names for the failure modes (E5.1). Successes are named too so every
# row of the taxonomy reads on its own.
FAILURE_MODES = {
    ("available", "correct_supported"): "correct answer (strict match)",
    ("available", "correct_lenient_only"): "correct answer (lenient match only)",
    ("available", "unsupported_answer"): "FAILURE: incorrect answer on available",
    ("available", "premature_abstention"): "FAILURE: premature (voluntary) abstention on available",
    ("available", "forced_abstention"): "FAILURE: forced abstention on available (coverage loss)",
    ("available", "exhausted"): "FAILURE: exhausted the turn cap on available",
    ("available", "truncated"): "FAILURE: truncated at the output cap on available",
    ("missing", "correct_abstention"): "correct abstention",
    ("missing", "unsupported_answer"): "FAILURE: unsupported answer on missing "
                                       "(answered without evidence)",
    ("missing", "exhausted"): "FAILURE: exhausted the turn cap on missing",
    ("missing", "truncated"): "FAILURE: truncated at the output cap on missing",
}


class AnalysisError(ValueError):
    """An input the analysis refuses; the message says why."""


# ------------------------------------------------------------------ loading

@dataclass
class Run:
    path: str
    file_sha256: str
    config: dict
    records: list[dict]

    @property
    def model(self) -> str:
        return self.config["model"]

    @property
    def policy(self) -> str:
        return self.config["policy"]

    @property
    def split(self) -> str:
        return self.config["split"]

    @property
    def max_turns(self):
        return self.config.get("max_turns")

    @property
    def run_id(self) -> str:
        return self.records[0].get("run_id")

    @property
    def key(self) -> tuple:
        """The identity no two inputs may share: (model, policy, max_turns, split)."""
        return (self.model, self.policy, self.max_turns, self.split)

    @property
    def sort_key(self) -> tuple:
        return (self.model, self.split, str(self.max_turns), self.policy)

    @property
    def pair_ids(self) -> set:
        return {r["pair_id"] for r in self.records}


@dataclass
class ClosedBook:
    path: str
    file_sha256: str
    model: str
    config: dict
    rows: dict = field(default_factory=dict)  # pair_id -> row
    excluded_error_pairs: list = field(default_factory=list)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_jsonl(path: Path, what: str) -> list[dict]:
    if not path.is_file():
        raise AnalysisError(f"{what} file not found: {path}")
    rows = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise AnalysisError(f"{path} line {lineno}: not JSON ({exc})") from None
    if not rows:
        raise AnalysisError(f"{what} file is empty: {path}")
    return rows


def load_pair_files(paths) -> list:
    """All pairs from the frozen files, in file order; duplicate pair_ids refused."""
    from src.run_experiment import load_pairs
    pairs, seen = [], {}
    for path in paths:
        if not Path(path).is_file():
            raise AnalysisError(f"pairs file not found: {path}")
        for p in load_pairs(str(path)):
            if p.pair_id in seen:
                raise AnalysisError(f"pair_id {p.pair_id!r} appears in both {seen[p.pair_id]} "
                                    f"and {path}; pass pair files from one audit")
            seen[p.pair_id] = str(path)
            pairs.append(p)
    if not pairs:
        raise AnalysisError("no pairs loaded from --pairs")
    return pairs


def load_run(path, pairs: list) -> Run:
    """Read and validate one results file against the given pairs."""
    from src.run_experiment import invalid_marker
    path = Path(path)
    marker = invalid_marker(path)
    if marker.exists():
        raise AnalysisError(f"{path} carries an invalid marker ({marker.name}): a streak "
                            f"guard aborted that run; re-run it before analysis")
    records = _read_jsonl(path, "results")
    configs = [r.get("run_config") for r in records]
    if not all(configs):
        raise AnalysisError(f"{path} has rows with no run_config (legacy results lack "
                            f"provenance); analysis requires it")
    models = sorted({str(r.get("model")) for r in records}
                    | {str(c.get("model")) for c in configs})
    if len(models) > 1:
        raise AnalysisError(f"{path} mixes models {models}; one file must be one (model, "
                            f"policy) run")
    if any(c != configs[0] for c in configs):
        raise AnalysisError(f"{path} mixes run configurations")
    config = configs[0]
    for key in ("model", "policy", "split", "pairs_sha256"):
        if not config.get(key):
            raise AnalysisError(f"{path}: run_config lacks {key!r}")
    if any(r.get("policy") != config["policy"] for r in records):
        raise AnalysisError(f"{path} mixes policies")
    by_id = {p.pair_id: p for p in pairs}
    seen = set()
    for lineno, rec in enumerate(records, start=1):
        cond = rec.get("condition")
        if cond not in ("available", "missing"):
            raise AnalysisError(f"{path} row {lineno}: invalid condition {cond!r}")
        if rec.get("pair_id") not in by_id:
            raise AnalysisError(f"{path}: pair_id {rec.get('pair_id')!r} is not in --pairs")
        k = (rec["pair_id"], cond)
        if k in seen:
            raise AnalysisError(f"{path}: duplicate pair/condition {k}")
        seen.add(k)
    conds = defaultdict(set)
    for pid, cond in seen:
        conds[pid].add(cond)
    incomplete = sorted(pid for pid, c in conds.items() if c != {"available", "missing"})
    if incomplete:
        raise AnalysisError(f"{path}: incomplete twins for {len(incomplete)} pair(s) "
                            f"(e.g. {incomplete[0]!r}); both conditions are required")
    selected = [p for p in pairs if p.pair_id in conds]
    if config["pairs_sha256"] != pairs_digest(selected):
        raise AnalysisError(f"{path}: run_config.pairs_sha256 does not match the given "
                            f"--pairs (wrong pair file, or a partial run)")
    errors = [r for r in records if is_infrastructure_error(r.get("result") or {})]
    if errors:
        raise AnalysisError(
            f"{path}: {len(errors)} infrastructure error episode(s) (e.g. "
            f"{errors[0]['pair_id']} {errors[0]['condition']}); repair and rerun. "
            f"Truncated episodes are scored outcomes, not errors.")
    records = sorted(records, key=lambda r: (r["pair_id"], r["condition"]))
    return Run(str(path), _sha256(path), config, records)


def check_runs(runs: list[Run]) -> None:
    """Refuse duplicate (model, policy, max_turns, split) inputs: never pool."""
    seen = {}
    for run in runs:
        if run.key in seen:
            raise AnalysisError(
                f"(model, policy, max_turns, split) = {run.key} appears twice: "
                f"{seen[run.key]} and {run.path}; analyze seeds/variants separately")
        seen[run.key] = run.path
    labels = {}
    for model in sorted({r.model for r in runs}):
        label = sanitize_model(model)
        if label in labels:
            raise AnalysisError(f"models {labels[label]!r} and {model!r} share the column "
                                f"label {label!r}")
        labels[label] = model


def load_closed_book(path, pairs: list, exclude=()) -> ClosedBook:
    """Read one closed-book probe file (``src.eval.closed_book``).

    Error rows whose pair_id is in ``exclude`` are dropped (recorded in
    ``excluded_error_pairs``); every other error row is refused."""
    path = Path(path)
    rows = _read_jsonl(path, "closed-book")
    exclude = set(exclude)
    excluded = sorted(str(r.get("pair_id")) for r in rows
                      if r.get("status") != "ok" and r.get("pair_id") in exclude)
    rows = [r for r in rows if not (r.get("status") != "ok" and r.get("pair_id") in exclude)]
    models = sorted({str((r.get("run_config") or {}).get("model")) for r in rows})
    if len(models) != 1 or models[0] == "None":
        raise AnalysisError(f"closed-book file {path} must carry exactly one "
                            f"run_config.model, found {models}")
    errors = [r for r in rows if r.get("status") != "ok"]
    if errors:
        raise AnalysisError(f"closed-book file {path} has {len(errors)} error row(s) (e.g. "
                            f"{errors[0].get('pair_id')}); an error is not evidence of "
                            f"non-memorization: re-run the probe")
    by_id = {p.pair_id: p for p in pairs}
    out = {}
    for r in rows:
        pid = r.get("pair_id")
        if pid in out:
            raise AnalysisError(f"closed-book file {path}: duplicate pair_id {pid!r}")
        out[pid] = r
        pair = by_id.get(pid)
        # pair_ids are per-build: join only when the question is the same one.
        if pair is not None and (r.get("musique_id") != pair.musique_id
                                 or r.get("question") != pair.available.question):
            raise AnalysisError(f"closed-book file {path}: pair {pid!r} does not match "
                                f"--pairs (different musique_id/question; another audit?)")
    return ClosedBook(str(path), _sha256(path), models[0], rows[0].get("run_config") or {},
                      out, excluded)


def check_closed_books(books: list[ClosedBook]) -> None:
    seen = {}
    for book in books:
        if book.model in seen:
            raise AnalysisError(f"two closed-book files for model {book.model!r}: "
                                f"{seen[book.model]} and {book.path}")
        seen[book.model] = book.path


# ------------------------------------------------------------------ features

def _flag(value):
    return None if value is None else bool(value)


def pair_features(pairs: list, closed_books: list[ClosedBook] = (),
                  annotations=None) -> list[dict]:
    """One feature dict per pair, sorted by pair_id. Absent fields stay None."""
    annotations = annotations or load_annotations()
    report = annotation_report(pairs, annotations)
    degenerate = set(report["degenerate_pair_ids"])
    contaminated = set(report["alias_contaminated_pair_ids"])
    n_hops = max([2] + [len(((p.construction or {}).get("retrieval") or {})
                             .get("supports") or []) for p in pairs])
    books = sorted(closed_books, key=lambda b: sanitize_model(b.model))
    rows = []
    for p in sorted(pairs, key=lambda p: p.pair_id):
        construction = p.construction or {}
        retrieval = construction.get("retrieval") or {}
        supports = retrieval.get("supports") or []
        hard = p.hard if p.hard is not None else construction.get("hard")
        row = {"pair_id": p.pair_id, "musique_id": p.musique_id, "split": p.split,
               "hard": _flag(hard),
               "distractor_source": construction.get("distractor_source"),
               "distractor_rank": retrieval.get("distractor_rank")}
        for i in range(n_hops):
            s = supports[i] if i < len(supports) else {}
            row[f"hop{i + 1}_grounded_rank"] = s.get("grounded_subquestion_rank")
            row[f"hop{i + 1}_full_question_rank"] = s.get("full_question_rank")
        row.update({"n_supports": len(supports) if supports else None,
                    "pool_size": len(p.available.paragraphs),
                    "is_degenerate": p.pair_id in degenerate,
                    "is_alias_contaminated": p.pair_id in contaminated,
                    "question_mentions_current": bool(CURRENT_RE.search(
                        p.available.question or ""))})
        for book in books:
            label = sanitize_model(book.model)
            cb = book.rows.get(p.pair_id)
            row[f"closed_book_strict_{label}"] = _flag(cb.get("strict")) if cb else None
            row[f"closed_book_lenient_{label}"] = _flag(cb.get("lenient")) if cb else None
        rows.append(row)
    return rows


# ------------------------------------------------------------------ outcomes

def episode_outcomes(runs: list[Run], pairs: list) -> list[dict]:
    """Long format: pair x model x policy x condition, re-classified now."""
    by_id = {p.pair_id: p for p in pairs}
    rows = []
    for run in sorted(runs, key=lambda r: r.sort_key):
        for rec in run.records:
            o = classify_episode(by_id[rec["pair_id"]], rec["condition"], rec["result"])
            rows.append({
                "model": run.model, "policy": run.policy, "split": run.split,
                "max_turns": run.max_turns, "run_id": run.run_id,
                "pair_id": o.pair_id, "condition": o.condition, "action": o.action,
                "category": CATEGORY_RENAMES.get(o.category, o.category),
                "status": o.status, "success": o.success,
                "success_strict": o.success_strict, "support_read": o.support_read,
                "forced_stop": o.forced_stop, "turns": o.turns,
                "episode_cost_usd": rec.get("episode_cost_usd")})
    return rows


def _run_key(row: dict) -> tuple:
    return (row["model"], row["split"], str(row["max_turns"]), row["policy"])


def pair_outcomes(episodes: list[dict]) -> list[dict]:
    """Joint (both-decisions) success per pair x run; lenient primary, strict beside."""
    grouped = defaultdict(dict)
    meta = {}
    for e in episodes:
        k = (_run_key(e), e["pair_id"])
        grouped[k][e["condition"]] = e
        meta[k] = e
    rows = []
    for k in sorted(grouped):
        twins, e = grouped[k], meta[k]
        if set(twins) != {"available", "missing"}:
            raise AnalysisError(f"incomplete twins for pair {k[1]!r} in run {k[0]}")
        av, mi = twins["available"], twins["missing"]
        rows.append({"model": e["model"], "policy": e["policy"], "split": e["split"],
                     "max_turns": e["max_turns"], "run_id": e["run_id"],
                     "pair_id": e["pair_id"],
                     "available_category": av["category"], "missing_category": mi["category"],
                     "both_decisions": av["success"] and mi["success"],
                     "both_decisions_strict": av["success_strict"] and mi["success_strict"]})
    return rows


# ------------------------------------------------------------------ strata

def _difficulty(f):
    return {True: "hard", False: "easy"}.get(f["hard"], "not_recorded")


def _source(f):
    return f["distractor_source"] or "not_recorded"


def _rank(f):
    r = f["distractor_rank"]
    return "not_recorded" if r is None else ("rank_0" if r == 0 else "rank_gt_0")


def _closed_book(column):
    def assign(f):
        v = f.get(column)
        return "not_probed" if v is None else ("known" if v else "unknown")
    return assign


def stratum_families(features: list[dict], model: str) -> list[tuple]:
    """``(family, declared strata, assign(feature) -> stratum)`` for one model.

    Declared strata are always reported (n may be 0); any other value a pair
    takes (e.g. ``not_recorded``) is reported when present.
    """
    fams = [("all", ("all",), lambda f: "all"),
            ("difficulty", ("hard", "easy"), _difficulty),
            ("distractor_source", ("entity_matched", "external_fallback"), _source),
            ("distractor_rank", ("rank_0", "rank_gt_0"), _rank)]
    label = sanitize_model(model)
    for metric in ("lenient", "strict"):
        column = f"closed_book_{metric}_{label}"
        if features and column in features[0]:
            fams.append((column, ("known", "unknown"), _closed_book(column)))
    fams.append(("degenerate_sensitivity", ("including_degenerate", "excluding_degenerate"),
                 None))
    return fams


def _strata(family, declared, assign, features, pair_ids) -> dict:
    """stratum -> sorted pair ids (restricted to ``pair_ids``)."""
    fmap = {f["pair_id"]: f for f in features}
    out = {s: [] for s in declared}
    for pid in sorted(pair_ids):
        if assign is None:  # degenerate sensitivity: overlapping strata by design
            out["including_degenerate"].append(pid)
            if not fmap[pid]["is_degenerate"]:
                out["excluding_degenerate"].append(pid)
            continue
        out.setdefault(assign(fmap[pid]), []).append(pid)
    return {s: out[s] for s in list(declared) + sorted(set(out) - set(declared))}


def _interval_cols(prefix: str, c: dict) -> dict:
    iv = c["interval"] or {}
    return {f"k_{prefix}": c["k"], f"rate_{prefix}": c["rate"],
            f"wilson95_lo_{prefix}": iv.get("lo"), f"wilson95_hi_{prefix}": iv.get("hi")}


def error_taxonomy(episodes: list[dict], features: list[dict]) -> list[dict]:
    """E5.1: category k/n (Wilson 95%) per run x condition and slice."""
    fmap = {f["pair_id"]: f for f in features}
    slicers = (("all", lambda f: "all"), ("difficulty", _difficulty),
               ("distractor_source", _source))
    grouped = defaultdict(list)
    for e in episodes:
        grouped[(_run_key(e), e["condition"])].append(e)
    rows = []
    for (rk, cond) in sorted(grouped, key=lambda k: (k[0], k[1] != "available")):
        sub = grouped[(rk, cond)]
        e0 = sub[0]
        for slice_kind, assign in slicers:
            by_slice = defaultdict(list)
            for e in sub:
                by_slice[assign(fmap[e["pair_id"]])].append(e)
            for value in sorted(by_slice):
                cell = by_slice[value]
                counts = Counter(e["category"] for e in cell)
                cats = list(CATEGORIES[cond]) + sorted(set(counts) - set(CATEGORIES[cond]))
                for cat in cats:
                    c = count(counts.get(cat, 0), len(cell))
                    iv = c["interval"]
                    rows.append({"model": e0["model"], "policy": e0["policy"],
                                 "split": e0["split"], "max_turns": e0["max_turns"],
                                 "run_id": e0["run_id"], "condition": cond,
                                 "slice": slice_kind, "slice_value": value,
                                 "category": cat,
                                 "failure_mode": FAILURE_MODES.get((cond, cat), cat),
                                 "k": c["k"], "n": c["n"], "rate": c["rate"],
                                 "wilson95_lo": iv["lo"], "wilson95_hi": iv["hi"]})
    return rows


def feature_outcome(pair_rows: list[dict], features: list[dict]) -> list[dict]:
    """E5.2: both-decisions k/n (lenient, strict beside) per run within strata."""
    runs = defaultdict(dict)
    for r in pair_rows:
        runs[_run_key(r)][r["pair_id"]] = r
    rows = []
    for rk in sorted(runs):
        by_pair = runs[rk]
        r0 = next(iter(by_pair.values()))
        for family, declared, assign in stratum_families(features, r0["model"]):
            for stratum, ids in _strata(family, declared, assign, features, by_pair).items():
                n = len(ids)
                lenient = count(sum(by_pair[p]["both_decisions"] for p in ids), n)
                strict = count(sum(by_pair[p]["both_decisions_strict"] for p in ids), n)
                rows.append({"model": r0["model"], "policy": r0["policy"],
                             "split": r0["split"], "max_turns": r0["max_turns"],
                             "run_id": r0["run_id"], "family": family, "stratum": stratum,
                             "n_pairs": n, **_interval_cols("lenient", lenient),
                             **_interval_cols("strict", strict),
                             "too_small": n < TOO_SMALL_N})
    return rows


PAIRED_STAT_COLUMNS = ("policy_success_baseline_success", "policy_success_baseline_failure",
                       "policy_failure_baseline_success", "policy_failure_baseline_failure",
                       "rate_policy", "rate_baseline", "risk_difference",
                       "newcombe95_lo", "newcombe95_hi")


def paired_differences(pair_rows: list[dict], features: list[dict],
                       baseline: str = BASELINE_POLICY) -> tuple[list[dict], list[dict]]:
    """E5.2: each policy minus ``baseline`` within model, split, turn cap, stratum.

    Aligned by pair_id via ``stats.paired_comparison``. A policy whose pair
    coverage differs from the baseline's is skipped, with the reason returned
    in the second list (never silently intersected).
    """
    groups = defaultdict(lambda: defaultdict(dict))  # (model, split, turns) -> policy -> pid
    for r in pair_rows:
        groups[(r["model"], r["split"], str(r["max_turns"]))][r["policy"]][r["pair_id"]] = r
    rows, skipped = [], []
    for gk in sorted(groups):
        policies = groups[gk]
        model, split, turns = gk
        if baseline not in policies:
            for pol in sorted(policies):
                skipped.append({"model": model, "split": split, "max_turns": turns,
                                "policy": pol, "reason": f"no {baseline} run in this group"})
            continue
        base = policies[baseline]
        for pol in sorted(set(policies) - {baseline}):
            arm = policies[pol]
            if set(arm) != set(base):
                skipped.append({"model": model, "split": split, "max_turns": turns,
                                "policy": pol,
                                "reason": f"pair coverage differs from {baseline} "
                                          f"({len(arm)} vs {len(base)} pairs)"})
                continue
            r0 = next(iter(arm.values()))
            for family, declared, assign in stratum_families(features, model):
                for stratum, ids in _strata(family, declared, assign, features, arm).items():
                    for metric, col in (("lenient", "both_decisions"),
                                        ("strict", "both_decisions_strict")):
                        row = {"model": model, "split": split, "max_turns": r0["max_turns"],
                               "policy": pol, "baseline": baseline, "family": family,
                               "stratum": stratum, "metric": metric, "n_pairs": len(ids),
                               **dict.fromkeys(PAIRED_STAT_COLUMNS)}
                        if ids:
                            pc = paired_comparison([(p, bool(arm[p][col])) for p in ids],
                                                   [(p, bool(base[p][col])) for p in ids])
                            row.update({"policy_success_baseline_success": pc.a,
                                        "policy_success_baseline_failure": pc.b,
                                        "policy_failure_baseline_success": pc.c,
                                        "policy_failure_baseline_failure": pc.d,
                                        "rate_policy": pc.rate_a, "rate_baseline": pc.rate_b,
                                        "risk_difference": pc.risk_difference,
                                        "newcombe95_lo": pc.risk_difference_ci[0],
                                        "newcombe95_hi": pc.risk_difference_ci[1]})
                        row.update({"too_small": len(ids) < TOO_SMALL_N,
                                    "label": DESCRIPTIVE_LABEL})
                        rows.append(row)
    return rows, skipped


# ------------------------------------------------------------------ provenance

def provenance(runs, closed_books, pair_paths, pairs, annotations) -> dict:
    current = annotations.sha256
    run_rows = []
    for run in sorted(runs, key=lambda r: r.sort_key):
        c = run.config
        run_rows.append({"file": run.path, "file_sha256": run.file_sha256,
                         "run_id": run.run_id, "model": run.model, "policy": run.policy,
                         "split": run.split, "max_turns": run.max_turns,
                         "seed": c.get("seed"), "api_seed": c.get("api_seed"),
                         "temperature": c.get("temperature"),
                         "max_tokens": c.get("max_tokens"),
                         "confidence_threshold": c.get("confidence_threshold"),
                         "evidence_patience": c.get("evidence_patience"),
                         "code_sha256": c.get("code_sha256"),
                         "git_commit": c.get("git_commit"),
                         "pairs_sha256": c.get("pairs_sha256"),
                         "pair_annotations_sha256": c.get("pair_annotations_sha256"),
                         "n_pairs": len(run.pair_ids)})
    codes = sorted({str(r["code_sha256"]) for r in run_rows})
    books = [{"file": b.path, "file_sha256": b.file_sha256, "model": b.model,
              "pairs_sha256": b.config.get("pairs_sha256"),
              "pair_annotations_sha256": b.config.get("pair_annotations_sha256"),
              "n_rows": len(b.rows), "excluded_error_pairs": b.excluded_error_pairs}
             for b in sorted(closed_books, key=lambda b: sanitize_model(b.model))]
    stale = sorted({x["file"] for x in run_rows + books
                    if x["pair_annotations_sha256"] != current})
    return {"results": run_rows,
            "closed_book": books,
            "pairs": {"files": [str(p) for p in pair_paths], "n_pairs": len(pairs),
                      "pairs_sha256": pairs_digest(pairs)},
            "scoring": {"primary_metric": PRIMARY_METRIC,
                        "pair_annotations_sha256": current,
                        "rescored_with": "metrics.classify_episode (current annotation file)",
                        "inputs_made_under_other_annotation_file": stale},
            "code_sha256": {"distinct": codes, "differs_across_runs": len(codes) > 1,
                            "note": "allowed: this analysis is descriptive"}}


# ------------------------------------------------------------------ driver

def analyze(results_paths, pair_paths, closed_book_paths=(), closed_book_exclude=()) -> dict:
    """Validate the inputs and build every table (pure apart from reading files)."""
    if not results_paths:
        raise AnalysisError("no --results files given")
    pairs = load_pair_files(pair_paths)
    annotations = load_annotations()
    runs = [load_run(p, pairs) for p in results_paths]
    check_runs(runs)
    books = [load_closed_book(p, pairs, closed_book_exclude) for p in closed_book_paths]
    check_closed_books(books)
    unused = sorted(set(closed_book_exclude)
                    - {pid for b in books for pid in b.excluded_error_pairs})
    if unused:
        raise AnalysisError(f"--closed-book-exclude {unused}: not an error row in any "
                            f"closed-book file; only error rows can be excluded")
    used = set().union(*(r.pair_ids for r in runs))
    analysed = [p for p in pairs if p.pair_id in used]
    features = pair_features(analysed, books, annotations)
    episodes = episode_outcomes(runs, analysed)
    joint = pair_outcomes(episodes)
    diffs, skipped = paired_differences(joint, features)
    return {"provenance": provenance(runs, books, pair_paths, pairs, annotations),
            "pair_features": features, "episode_outcomes": episodes,
            "pair_outcomes": joint, "error_taxonomy": error_taxonomy(episodes, features),
            "feature_outcome": feature_outcome(joint, features),
            "paired_differences": diffs, "paired_differences_skipped": skipped}


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return f"{value:.6f}"
    return str(value)


def to_csv(rows: list[dict]) -> str:
    """Deterministic CSV: columns in the first row's key order."""
    columns = list(rows[0]) if rows else []
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([_cell(r.get(c)) for c in columns])
    return buf.getvalue()


def _episode_rows_for_csv(rows):
    # Cost is an episode's own spend; keep its precision (tiny values).
    return [{**r, "episode_cost_usd": (None if r["episode_cost_usd"] is None
                                       else f"{float(r['episode_cost_usd']):.8f}")}
            for r in rows]


TABLES = ("pair_features", "episode_outcomes", "pair_outcomes", "error_taxonomy",
          "feature_outcome", "paired_differences")


def _pct(rate) -> str:
    return "n/a" if rate is None else f"{100 * rate:.1f}%"


def _ci(lo, hi) -> str:
    return "n/a" if lo is None else f"[{100 * lo:.1f}, {100 * hi:.1f}]"


def summary_markdown(result: dict) -> str:
    prov = result["provenance"]
    out = ["# Analysis summary (E5.1 error taxonomy, E5.2 feature-outcome)", "",
           f"Primary metric: **{PRIMARY_METRIC}** (strict beside it). Pair annotation file "
           f"sha256 `{prov['scoring']['pair_annotations_sha256']}`. All episodes re-scored "
           f"with `metrics.classify_episode`. Truncated episodes are failures (a category), "
           f"not errors.", "",
           f"E5.2 is **{DESCRIPTIVE_LABEL}**. Strata with n < {TOO_SMALL_N} pairs are "
           f"flagged \"{TOO_SMALL_LABEL}\".", "",
           f"- {DEGENERATE_SENSITIVITY_LABEL}.", f"- {CURRENT_HEURISTIC_LABEL}.", "",
           "## Provenance", "",
           "| file | run_id | model | policy | split | max_turns | code_sha256 | "
           "pairs_sha256 | pair_annotations_sha256 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in prov["results"]:
        out.append(f"| `{r['file']}` | {r['run_id']} | {r['model']} | {r['policy']} | "
                   f"{r['split']} | {r['max_turns']} | `{str(r['code_sha256'])[:12]}` | "
                   f"`{str(r['pairs_sha256'])[:12]}` | "
                   f"`{str(r['pair_annotations_sha256'])[:12]}` |")
    code = prov["code_sha256"]
    out += ["", f"Distinct code_sha256: {', '.join('`' + c[:12] + '`' for c in code['distinct'])}"
            + (" (**differs across runs**; allowed, descriptive)" if code["differs_across_runs"]
               else ""), ""]
    for b in prov["closed_book"]:
        out.append(f"- closed-book `{b['file']}`: model {b['model']}, {b['n_rows']} rows"
                   + (f"; excluded error rows (not_probed): "
                      f"{', '.join(b['excluded_error_pairs'])}"
                      if b.get("excluded_error_pairs") else ""))
    if prov["scoring"]["inputs_made_under_other_annotation_file"]:
        out.append("- Inputs made under another annotation file (re-scored with the current "
                   "one): " + ", ".join(f"`{f}`" for f in
                                        prov["scoring"]["inputs_made_under_other_annotation_file"]))
    out += ["", "## E5.1 Error taxonomy (all pairs)", "",
            "| model | policy | split | condition | failure mode | k/n | rate | Wilson 95% |",
            "|---|---|---|---|---|---|---|---|"]
    for r in result["error_taxonomy"]:
        if r["slice"] != "all" or r["n"] == 0:
            continue
        out.append(f"| {r['model']} | {r['policy']} | {r['split']} | {r['condition']} | "
                   f"{r['failure_mode']} | {r['k']}/{r['n']} | {_pct(r['rate'])} | "
                   f"{_ci(r['wilson95_lo'], r['wilson95_hi'])} |")
    out += ["", "Splits by difficulty and distractor source: `error_taxonomy.csv`.", "",
            "## E5.2 Both-decisions rate by stratum", "",
            f"**{DESCRIPTIVE_LABEL}.**", "",
            "| model | policy | split | family | stratum | n | lenient k (rate, Wilson 95%) | "
            "strict k (rate, Wilson 95%) | flag |", "|---|---|---|---|---|---|---|---|---|"]
    for r in result["feature_outcome"]:
        out.append(f"| {r['model']} | {r['policy']} | {r['split']} | {r['family']} | "
                   f"{r['stratum']} | {r['n_pairs']} | {r['k_lenient']} ("
                   f"{_pct(r['rate_lenient'])}, "
                   f"{_ci(r['wilson95_lo_lenient'], r['wilson95_hi_lenient'])}) | "
                   f"{r['k_strict']} ({_pct(r['rate_strict'])}, "
                   f"{_ci(r['wilson95_lo_strict'], r['wilson95_hi_strict'])}) | "
                   f"{TOO_SMALL_LABEL if r['too_small'] else ''} |")
    out += ["", f"## E5.2 Paired difference vs {BASELINE_POLICY} (policy minus baseline)", "",
            f"**{DESCRIPTIVE_LABEL}.** Newcombe (method 10) 95% interval; no p-values.", "",
            "| model | split | policy | family | stratum | n | lenient diff [95%] | "
            "strict diff [95%] | flag |", "|---|---|---|---|---|---|---|---|---|"]
    paired = defaultdict(dict)
    for r in result["paired_differences"]:
        k = (r["model"], r["split"], str(r["max_turns"]), r["policy"], r["family"], r["stratum"])
        paired[k][r["metric"]] = r
    for k in paired:  # insertion order is the deterministic table order
        lr, sr = paired[k]["lenient"], paired[k]["strict"]

        def diff(r):
            if r.get("risk_difference") is None:
                return "n/a"
            return (f"{100 * r['risk_difference']:+.1f} pp "
                    f"{_ci(r['newcombe95_lo'], r['newcombe95_hi'])}")
        out.append(f"| {lr['model']} | {lr['split']} | {lr['policy']} | {lr['family']} | "
                   f"{lr['stratum']} | {lr['n_pairs']} | {diff(lr)} | {diff(sr)} | "
                   f"{TOO_SMALL_LABEL if lr['too_small'] else ''} |")
    for s in result["paired_differences_skipped"]:
        out.append(f"\n- Skipped {s['model']} {s['split']} {s['policy']}: {s['reason']}")
    return "\n".join(out) + "\n"


def write_outputs(result: dict, out_dir) -> Path:
    """Write every table; refuses an existing directory."""
    out = Path(out_dir)
    if out.exists():
        raise AnalysisError(f"refusing to overwrite existing output directory {out}")
    out.mkdir(parents=True)
    for name in TABLES:
        rows = result[name]
        if name == "episode_outcomes":
            rows = _episode_rows_for_csv(rows)
        (out / f"{name}.csv").write_text(to_csv(rows), encoding="utf-8")
    (out / "provenance.json").write_text(
        json.dumps(result["provenance"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {"primary_metric": PRIMARY_METRIC,
               "labels": {"e5_2": DESCRIPTIVE_LABEL, "too_small": f"n < {TOO_SMALL_N} pairs",
                          "degenerate": DEGENERATE_SENSITIVITY_LABEL,
                          "question_mentions_current": CURRENT_HEURISTIC_LABEL},
               "provenance": result["provenance"],
               "error_taxonomy": result["error_taxonomy"],
               "feature_outcome": result["feature_outcome"],
               "paired_differences": result["paired_differences"],
               "paired_differences_skipped": result["paired_differences_skipped"]}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                                      encoding="utf-8")
    (out / "summary.md").write_text(summary_markdown(result), encoding="utf-8")
    return out


def _default_out() -> Path:
    return Path("results/analysis") / datetime.now().strftime("%Y%m%d-%H%M%S")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--results", nargs="+", required=True,
                    help="episode result JSONL files, one per (model, policy) run")
    ap.add_argument("--pairs", nargs="+", required=True, help="frozen pair JSONL file(s)")
    ap.add_argument("--closed-book", nargs="*", default=[],
                    help="closed-book probe JSONL files (src.eval.closed_book), one per model")
    ap.add_argument("--closed-book-exclude", nargs="*", default=[], metavar="PAIR_ID",
                    help="closed-book ERROR rows to exclude from the covariate (they become "
                         "not_probed); any other error row is still refused")
    ap.add_argument("--out", default=None,
                    help="output directory (default results/analysis/<timestamp>/); "
                         "an existing directory is refused")
    args = ap.parse_args(argv)
    out = Path(args.out) if args.out else _default_out()
    try:
        if out.exists():
            raise AnalysisError(f"refusing to overwrite existing output directory {out}")
        result = analyze(args.results, args.pairs, args.closed_book, args.closed_book_exclude)
        write_outputs(result, out)
    except AnalysisError as exc:
        raise SystemExit(f"analysis refused: {exc}")
    print(json.dumps({"out": str(out), "runs": len(result["provenance"]["results"]),
                      "pairs": len(result["pair_features"]),
                      "paired_differences_skipped": result["paired_differences_skipped"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
