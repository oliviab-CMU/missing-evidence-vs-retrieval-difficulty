"""Offline twin-signal analysis (spec docs/superpowers/specs/2026-11-27-offline-learned-policy-design.md, v2).

For one (model, arm) cell: train an L2 logistic regression on the dev run's
pre-commit trajectory rows, then measure once on the held-out run how well it
separates missing from available twins (Q1), against the cell's hand-set
signal (Q2), and how well it forecasts success (Q3).

Usage:
  python -m src.eval.twin_signal cell --train <dev run.jsonl> --train-pairs <dev_pairs.jsonl> \
      --eval <heldout run.jsonl> --eval-pairs <heldout_pairs.jsonl> --out <new dir>
  python -m src.eval.twin_signal reliability --results <confidence heldout runs...> \
      --pairs <heldout_pairs.jsonl> --out <new file.json>

Exploratory, post-hoc, never hypothesis evidence. Offline: no model or judge calls.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from src.eval.analysis import AnalysisError, Run, load_pair_files, load_run
from src.eval.metrics import classify_episode
from src.eval.stats import paired_comparison
from src.eval.trajectory_features import PER_TURN_FEATURES, precommit_features
from src.tracking.wandb_tracker import CATEGORY_RENAMES

SEED = 0
LAMBDAS = (0.01, 0.1, 1.0, 10.0)
N_FOLDS = 5
BOOT_REPS = 2000
EVAL_TURNS = (1, 2, 3, 4, 5, 6)
STAMP = {"exploratory": True, "scope": "post-hoc, never hypothesis evidence"}
FORBIDDEN_FEATURES = frozenset({"condition", "pair_id", "answer", "gold", "retrieval",
                                "category", "success", "missing"})
# The cell's hand-set stopping signal (Q2 baseline), one feature per arm.
BASELINE = {"confidence": "last_confidence", "evidence": "turns_since_progress",
            "standard": "reads_so_far"}
# run_config keys that must agree between a cell's dev and held-out runs.
MATCH_KEYS = ("model", "policy", "evidence_patience", "confidence_threshold", "max_turns",
              "code_sha256")
RELIABILITY_BINS = 5
# Q4 abstain thresholds on the learned P(missing); None (never fire) is always a candidate.
TAUS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


class TwinSignalError(ValueError):
    """Refusal with an explanatory message."""


def auc(scores, labels, weights=None) -> float:
    """Weighted Mann-Whitney AUC; ties count one half."""
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels, dtype=bool)
    w = np.ones(len(s)) if weights is None else np.asarray(weights, dtype=float)
    if y.all() or not y.any():
        raise TwinSignalError("AUC needs both classes")
    pos, neg, wp, wn = s[y], s[~y], w[y], w[~y]
    wins = (pos[:, None] > neg[None, :]) + 0.5 * (pos[:, None] == neg[None, :])
    return float((wp[:, None] * wn[None, :] * wins).sum() / (wp.sum() * wn.sum()))


def fit_logistic(X, y, w, lam: float, iters: int = 100, tol: float = 1e-8) -> np.ndarray:
    """L2 logistic regression by Newton/IRLS; intercept unpenalised. Returns [b0, b...]."""
    X = np.asarray(X, dtype=float)
    n, d = X.shape
    Xa = np.hstack([np.ones((n, 1)), X])
    beta = np.zeros(d + 1)
    penalty = lam * np.eye(d + 1)
    penalty[0, 0] = 0.0
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-np.clip(Xa @ beta, -30, 30)))
        grad = Xa.T @ (w * (p - y)) + penalty @ beta
        hess = Xa.T @ (Xa * (w * p * (1 - p))[:, None]) + penalty + 1e-9 * np.eye(d + 1)
        step = np.linalg.solve(hess, grad)
        beta = beta - step
        if np.abs(step).max() < tol:
            break
    return beta


def pair_folds(pair_ids, k: int = N_FOLDS, seed: int = SEED) -> dict:
    """Deterministic pair -> fold map; a pair (both twins) never spans folds."""
    uniq = sorted(set(pair_ids))
    order = np.random.default_rng(seed).permutation(len(uniq))
    return {uniq[i]: int(rank % k) for rank, i in enumerate(order)}


def episode_rows(record: dict, outcome) -> list[dict]:
    """Pre-commit rows of one episode. Labels live in metadata, never in features."""
    feats = precommit_features(record["result"]["trace"])
    episode = (record["pair_id"], record["condition"])
    rows = [{"features": f, "pair_id": record["pair_id"], "episode": episode,
             "missing": record["condition"] == "missing",
             "success": bool(outcome.success), "success_strict": bool(outcome.success_strict),
             "category": CATEGORY_RENAMES.get(outcome.category, outcome.category),
             "turn": f["turn_index"], "last": False}
            for f in feats]
    if rows:
        rows[-1]["last"] = True
    return rows


def _matrix(rows, cols) -> np.ndarray:
    return np.array([[float(r["features"][c]) for c in cols] for r in rows], dtype=float)


def _episode_weights(rows) -> np.ndarray:
    counts = Counter(r["episode"] for r in rows)
    return np.array([1.0 / counts[r["episode"]] for r in rows])


def _labels(rows, label) -> np.ndarray:
    return np.array([1.0 if r[label] else 0.0 for r in rows])


def _fit_scaled(X, y, w, lam):
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd[sd == 0] = 1.0
    return mu, sd, fit_logistic((X - mu) / sd, y, w, lam)


def train_cell(rows: list[dict], label: str, seed: int = SEED) -> dict:
    """Grouped-CV lambda selection on dev rows, then refit on all of them."""
    if not rows:
        raise TwinSignalError("no training rows")
    y = _labels(rows, label)
    if y.min() == y.max():
        raise TwinSignalError(f"training rows have a single {label!r} class")
    X_all = _matrix(rows, PER_TURN_FEATURES)
    keep = [c for i, c in enumerate(PER_TURN_FEATURES) if X_all[:, i].std() > 0]
    dropped = [c for c in PER_TURN_FEATURES if c not in keep]
    if not keep:
        raise TwinSignalError("every feature is constant in the training rows")
    X, w = _matrix(rows, keep), _episode_weights(rows)
    folds = pair_folds([r["pair_id"] for r in rows], seed=seed)
    f = np.array([folds[r["pair_id"]] for r in rows])
    cv = {}
    for lam in LAMBDAS:
        scores = []
        for k in range(N_FOLDS):
            tr, te = f != k, f == k
            if not te.any() or y[te].min() == y[te].max() or y[tr].min() == y[tr].max():
                continue
            mu, sd, beta = _fit_scaled(X[tr], y[tr], w[tr], lam)
            z = beta[0] + ((X[te] - mu) / sd) @ beta[1:]
            scores.append(auc(z, y[te], w[te]))
        cv[str(lam)] = float(np.mean(scores)) if scores else None
    usable = [lam for lam in LAMBDAS if cv[str(lam)] is not None]
    if not usable:
        raise TwinSignalError("no CV fold had both classes")
    best = max(usable, key=lambda lam: (cv[str(lam)], lam))   # ties -> stronger penalty
    mu, sd, beta = _fit_scaled(X, y, w, best)
    return {"label": label, "features": keep, "dropped_constant": dropped,
            "mean": mu.tolist(), "sd": sd.tolist(), "intercept": float(beta[0]),
            "coef": dict(zip(keep, (float(b) for b in beta[1:]))), "lambda": best,
            "cv_auc": cv, "n_rows": len(rows),
            "n_episodes": len({r["episode"] for r in rows}), **STAMP}


def score(model: dict, rows: list[dict]) -> np.ndarray:
    """P(model label) for each row under a trained cell model."""
    X = _matrix(rows, model["features"])
    z = (X - np.array(model["mean"])) / np.array(model["sd"])
    coef = np.array([model["coef"][c] for c in model["features"]])
    return 1.0 / (1.0 + np.exp(-np.clip(model["intercept"] + z @ coef, -30, 30)))


# --- evaluation -------------------------------------------------------------------


def check_cell(train: Run, ev: Run) -> None:
    """Refuse a dev/held-out pairing that is not one (model, arm) cell."""
    diffs = {k: (train.config.get(k), ev.config.get(k)) for k in MATCH_KEYS
             if train.config.get(k) != ev.config.get(k)}
    if diffs:
        raise TwinSignalError(f"dev and held-out runs differ on {diffs}; one cell must be "
                              f"one (model, arm) configuration")
    if train.config.get("split") != "dev":
        raise TwinSignalError(f"--train must be a dev run (split={train.config.get('split')!r})")
    if ev.config.get("split") != "heldout":
        raise TwinSignalError(f"--eval must be a held-out run (split={ev.config.get('split')!r})")
    shared = sorted({r["pair_id"] for r in train.records} & {r["pair_id"] for r in ev.records})
    if shared:
        raise TwinSignalError(f"dev and held-out runs share {len(shared)} pair(s) "
                              f"(e.g. {shared[0]!r})")


def baseline_direction(rows: list[dict], feature: str, label: str) -> int:
    """+1 or -1 so that a higher signed feature means a higher P(label), fixed on dev."""
    values = [r["features"][feature] for r in rows]
    a = auc(values, [r[label] for r in rows], _episode_weights(rows))
    return -1 if a < 0.5 else 1


def pair_bootstrap(rows: list[dict], stat, reps: int = BOOT_REPS, seed: int = SEED) -> dict:
    """Pair-cluster percentile bootstrap: resample pair_ids, keep all their rows."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["pair_id"]].append(r)
    ids = sorted(groups)
    rng = np.random.default_rng(seed)
    values, skipped = [], 0
    for _ in range(reps):
        draw = rng.integers(0, len(ids), len(ids))
        sample = [r for i in draw for r in groups[ids[i]]]
        try:
            values.append(float(stat(sample)))
        except TwinSignalError:
            skipped += 1
    ci = ([float(v) for v in np.percentile(values, [2.5, 97.5])] if values else None)
    return {"estimate": float(stat(rows)), "ci95": ci, "reps_used": len(values),
            "reps_skipped": skipped}


def _views(rows: list[dict]):
    for t in EVAL_TURNS:
        yield str(t), [r for r in rows if r["turn"] == t]
    yield "last", [r for r in rows if r["last"]]


def _one_per_episode(view: str, rows: list[dict]) -> None:
    counts = Counter(r["episode"] for r in rows)
    dup = [e for e, n in counts.items() if n > 1]
    if dup:
        raise TwinSignalError(f"view {view!r} has {len(dup)} episode(s) with more than one "
                              f"row (e.g. {dup[0]!r}); trace turn numbers are not unique")


def by_turn(rows: list[dict], label: str, score_key: str, baseline_key: str) -> list[dict]:
    """Held-out AUC per turn view, learned vs baseline, with pair-bootstrap CIs."""
    def learned(s):
        return auc([r[score_key] for r in s], [r[label] for r in s])

    def baseline(s):
        return auc([r[baseline_key] for r in s], [r[label] for r in s])

    out = []
    for view, sub in _views(rows):
        _one_per_episode(view, sub)
        pos = sum(1 for r in sub if r[label])
        entry = {"turn": view, "n_episodes": len(sub), "n_positive": pos,
                 "n_negative": len(sub) - pos}
        if pos and pos < len(sub):
            entry["learned_auc"] = pair_bootstrap(sub, learned)
            entry["baseline_auc"] = pair_bootstrap(sub, baseline)
            entry["delta_auc"] = pair_bootstrap(sub, lambda s: learned(s) - baseline(s))
        out.append(entry)
    return out


def pair_concordance(rows: list[dict], score_key: str) -> list[dict]:
    """Share of complete pairs where the missing twin outscores its available twin."""
    out = []
    for view, sub in _views(rows):
        _one_per_episode(view, sub)
        by_pair = defaultdict(dict)
        for r in sub:
            by_pair[r["pair_id"]]["missing" if r["missing"] else "available"] = r[score_key]
        units = []
        for pid in sorted(by_pair):
            twins = by_pair[pid]
            if len(twins) < 2:
                continue
            m, a = twins["missing"], twins["available"]
            units.append({"pair_id": pid, "value": 1.0 if m > a else 0.5 if m == a else 0.0})
        entry = {"turn": view, "n_pairs": len(units), "concordance": None}
        if units:
            entry["concordance"] = pair_bootstrap(
                units, lambda s: float(np.mean([u["value"] for u in s])))
        out.append(entry)
    return out


def category_table(rows: list[dict], score_key: str) -> list[dict]:
    """Mean score on the last pre-commit row, by (condition, outcome category)."""
    groups = defaultdict(list)
    for r in rows:
        if r["last"]:
            cond = "missing" if r["missing"] else "available"
            groups[(cond, r["category"])].append(float(r[score_key]))
    return [{"condition": c, "category": k, "n": len(v), "mean_score": float(np.mean(v))}
            for (c, k), v in sorted(groups.items())]


def reliability(run: Run, pairs: list) -> dict:
    """Descriptive confidence reliability (spec §5): last reported confidence, including
    the commit turn, binned against lenient success, split by condition."""
    if run.policy != "confidence":
        raise TwinSignalError(f"reliability needs a confidence-policy run, got "
                              f"{run.policy!r} ({run.path})")
    by_id = {p.pair_id: p for p in pairs}
    edges = [i / RELIABILITY_BINS for i in range(RELIABILITY_BINS + 1)]
    bins = {k: [{"lo": edges[i], "hi": edges[i + 1], "n": 0, "successes": 0}
                for i in range(RELIABILITY_BINS)] for k in ("all", "available", "missing")}
    no_report = Counter()
    for rec in run.records:
        outcome = classify_episode(by_id[rec["pair_id"]], rec["condition"], rec["result"])
        confs = [e["confidence"] for e in rec["result"].get("trace") or []
                 if e.get("confidence") is not None]
        if not confs:
            no_report[rec["condition"]] += 1
            continue
        c = min(max(float(confs[-1]), 0.0), 1.0)
        i = min(int(c * RELIABILITY_BINS), RELIABILITY_BINS - 1)
        for k in ("all", rec["condition"]):
            bins[k][i]["n"] += 1
            bins[k][i]["successes"] += int(bool(outcome.success))
    for table in bins.values():
        for b in table:
            b["success_rate"] = b["successes"] / b["n"] if b["n"] else None
    return {"path": run.path, "file_sha256": run.file_sha256, "model": run.config.get("model"),
            "policy": run.policy, "split": run.config.get("split"), "bins": bins,
            "no_report": dict(sorted(no_report.items())),
            "note": "descriptive; last non-null confidence including the commit turn", **STAMP}


def episode_table(run: Run, pairs: list) -> tuple[list[dict], dict]:
    """All pre-commit rows of a run, plus a per-episode view over the same row objects.

    eps[(pair_id, condition)] = {"missing", "success", "category", "turns", "rows"}.
    Episodes with no pre-commit rows (single-entry traces) keep their logged outcome.
    """
    by_id = {p.pair_id: p for p in pairs}
    rows, eps = [], {}
    for rec in run.records:
        outcome = classify_episode(by_id[rec["pair_id"]], rec["condition"], rec["result"])
        ep = episode_rows(rec, outcome)
        eps[(rec["pair_id"], rec["condition"])] = {
            "missing": rec["condition"] == "missing", "success": bool(outcome.success),
            "category": CATEGORY_RENAMES.get(outcome.category, outcome.category),
            "turns": outcome.turns, "rows": ep}
        rows.extend(ep)
    return rows, eps


def _side(run: Run, rows: list[dict], eps: dict) -> dict:
    return {"path": run.path, "file_sha256": run.file_sha256,
            "config": {k: run.config.get(k) for k in (*MATCH_KEYS, "split")},
            "n_rows": len(rows), "n_episodes": len(run.records),
            "episodes_without_rows": sum(1 for e in eps.values() if not e["rows"])}


def cell_documents(train: Run, train_pairs: list, ev: Run, eval_pairs: list) -> dict:
    """Every output document of one cell, keyed by file name. Pure given loaded runs."""
    check_cell(train, ev)
    feature = BASELINE.get(train.policy)
    if feature is None:
        raise TwinSignalError(f"no hand-set baseline for policy {train.policy!r}; "
                              f"cells are {sorted(BASELINE)}")
    dev_rows, dev_eps = episode_table(train, train_pairs)
    ho_rows, ho_eps = episode_table(ev, eval_pairs)
    if not ho_rows:
        raise TwinSignalError("held-out run has no pre-commit rows")
    model_m = train_cell(dev_rows, "missing")
    model_s = train_cell(dev_rows, "success")
    dir_m = baseline_direction(dev_rows, feature, "missing")
    dir_s = baseline_direction(dev_rows, feature, "success")
    for r, sm, ss in zip(ho_rows, score(model_m, ho_rows), score(model_s, ho_rows)):
        r["score_missing"], r["score_success"] = float(sm), float(ss)
        r["base_missing"] = dir_m * float(r["features"][feature])
        r["base_success"] = dir_s * float(r["features"][feature])
    head = {"baseline_feature": feature, **STAMP}
    return {
        "provenance.json": {"train": _side(train, dev_rows, dev_eps),
                            "eval": _side(ev, ho_rows, ho_eps),
                            "baseline_direction": {"missing": dir_m, "success": dir_s},
                            "seed": SEED, "boot_reps": BOOT_REPS, **head},
        "model_missing.json": model_m,
        "model_success.json": model_s,
        "heldout_by_turn.json": {"label": "missing", "baseline_direction": dir_m,
                                 "turns": by_turn(ho_rows, "missing", "score_missing",
                                                  "base_missing"), **head},
        "q3_by_turn.json": {"label": "success", "baseline_direction": dir_s,
                            "success": by_turn(ho_rows, "success", "score_success",
                                               "base_success"),
                            "success_strict": by_turn(ho_rows, "success_strict",
                                                      "score_success", "base_success"),
                            **head},
        "concordance.json": {"score": "score_missing",
                             "turns": pair_concordance(ho_rows, "score_missing"), **head},
        "categories.json": {"score": "score_missing",
                            "table": category_table(ho_rows, "score_missing"), **head},
        "abstain_policy.json": abstain_policy(dev_rows, dev_eps, ho_eps, model_m),
    }


def run_cell(train_path, train_pairs, eval_path, eval_pairs) -> dict:
    """Load and validate one cell's runs (src.eval.analysis rules), then analyse it."""
    tp, ep = load_pair_files([train_pairs]), load_pair_files([eval_pairs])
    return cell_documents(load_run(train_path, tp), tp, load_run(eval_path, ep), ep)


# --- Q4: learned abstain-early stopping, replayed exactly (spec §4b) ---------------


def cross_fit_scores(rows: list[dict], label: str, lam: float, seed: int = SEED) -> np.ndarray:
    """Out-of-fold P(label) for every dev row (same pair folds and features as
    train_cell); each fold's model never sees that fold's pairs. Used only to
    choose tau on dev without in-sample optimism."""
    y = _labels(rows, label)
    X_all = _matrix(rows, PER_TURN_FEATURES)
    keep = [c for i, c in enumerate(PER_TURN_FEATURES) if X_all[:, i].std() > 0]
    if not keep:
        raise TwinSignalError("every feature is constant in the training rows")
    X, w = _matrix(rows, keep), _episode_weights(rows)
    folds = pair_folds([r["pair_id"] for r in rows], seed=seed)
    f = np.array([folds[r["pair_id"]] for r in rows])
    out = np.full(len(rows), np.nan)
    for k in range(N_FOLDS):
        tr, te = f != k, f == k
        if not te.any():
            continue
        if y[tr].min() == y[tr].max():
            raise TwinSignalError(f"cross-fit training fold {k} has a single {label!r} class")
        mu, sd, beta = _fit_scaled(X[tr], y[tr], w[tr], lam)
        z = beta[0] + ((X[te] - mu) / sd) @ beta[1:]
        out[te] = 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))
    return out


def replay_abstain(eps: dict, tau, score_key: str = "score_missing") -> dict:
    """Logged arm + learned early abstention. The first pre-commit row scoring >= tau
    abstains at that turn: success iff the twin is missing. Otherwise the logged
    outcome stands. tau=None never fires (the logged policy)."""
    out = {}
    for key, ep in eps.items():
        hit = None if tau is None else next(
            (r for r in ep["rows"] if r[score_key] >= tau), None)
        if hit is None:
            out[key] = {"success": ep["success"], "category": ep["category"],
                        "turns": ep["turns"], "fired": False}
        else:
            out[key] = {"success": ep["missing"],
                        "category": "correct_abstention" if ep["missing"] else "policy_abstention",
                        "turns": hit["turn"], "fired": True}
    return out


def joint_by_pair(results: dict) -> list[tuple[str, bool]]:
    """(pair_id, both twins succeed), sorted by pair_id. Incomplete twins are refused."""
    by_pair = defaultdict(dict)
    for (pid, cond), r in results.items():
        by_pair[pid][cond] = bool(r["success"])
    incomplete = sorted(p for p, c in by_pair.items() if set(c) != {"available", "missing"})
    if incomplete:
        raise TwinSignalError(f"incomplete twins for {len(incomplete)} pair(s) "
                              f"(e.g. {incomplete[0]!r})")
    return [(pid, c["available"] and c["missing"]) for pid, c in sorted(by_pair.items())]


def _policy_summary(eps: dict, results: dict, tau) -> dict:
    joint = joint_by_pair(results)
    avail = [r["success"] for k, r in results.items() if not eps[k]["missing"]]
    miss = [r["success"] for k, r in results.items() if eps[k]["missing"]]
    return {"tau": tau, "joint_success": sum(ok for _, ok in joint) / len(joint),
            "available_success": sum(avail) / len(avail) if avail else None,
            "missing_success": sum(miss) / len(miss) if miss else None,
            "mean_turns": float(np.mean([r["turns"] for r in results.values()])),
            "fired": sum(r["fired"] for r in results.values()), "n_pairs": len(joint)}


def select_tau(eps_dev: dict) -> tuple[float | None, list[dict]]:
    """Choose tau on dev with the calibration objective
    joint_success_then_available_success_then_fewer_turns (lenient); ties go to
    the less aggressive choice (None, then the higher tau)."""
    table = [_policy_summary(eps_dev, replay_abstain(eps_dev, tau), tau)
             for tau in (None, *TAUS)]

    def rank(tau):
        return len(TAUS) if tau is None else TAUS.index(tau)

    best = max(table, key=lambda e: (e["joint_success"], e["available_success"] or 0.0,
                                     -e["mean_turns"], rank(e["tau"])))
    return best["tau"], table


def _joint_block(joint: list[tuple[str, bool]]) -> dict:
    n = sum(ok for _, ok in joint)
    return {"successes": n, "n_pairs": len(joint), "rate": n / len(joint)}


def abstain_policy(dev_rows: list[dict], dev_eps: dict, ho_eps: dict, model: dict,
                   seed: int = SEED) -> dict:
    """Q4: choose tau on cross-fit dev scores, then replay the frozen (model, tau) on
    held-out against the logged arm, paired by question."""
    for r, s in zip(dev_rows, cross_fit_scores(dev_rows, "missing", model["lambda"], seed)):
        r["score_missing"] = float(s)
    tau, dev_table = select_tau(dev_eps)
    ho_rows = [r for e in ho_eps.values() for r in e["rows"]]
    if ho_rows:
        for r, s in zip(ho_rows, score(model, ho_rows)):
            r["score_missing"] = float(s)
    policy, logged = replay_abstain(ho_eps, tau), replay_abstain(ho_eps, None)
    p_joint, l_joint = joint_by_pair(policy), joint_by_pair(logged)
    comparison = dataclasses.asdict(paired_comparison(p_joint, l_joint))
    rescued = sum(1 for k, r in policy.items() if r["fired"] and ho_eps[k]["missing"]
                  and not logged[k]["success"])
    lost = sum(1 for k, r in policy.items() if r["fired"] and not ho_eps[k]["missing"]
               and logged[k]["success"])
    saved = [logged[k]["turns"] - policy[k]["turns"] for k in policy]
    note = ("the learned rule adds nothing on dev; held-out equals the logged run"
            if tau is None else
            "composite policy: logged arm (its own gate active) + learned early abstention, "
            "replayed exactly from the logs")
    return {"tau": tau, "taus": list(TAUS), "dev_table": dev_table,
            "objective": "joint_success_then_available_success_then_fewer_turns (lenient)",
            "heldout": {"policy_joint": _joint_block(p_joint),
                        "logged_joint": _joint_block(l_joint),
                        "comparison": comparison,
                        "fired": sum(r["fired"] for r in policy.values()),
                        "rescued": rescued, "lost": lost,
                        "mean_turns_saved": float(np.mean(saved)) if saved else 0.0},
            "note": note, **STAMP}


# --- CLI --------------------------------------------------------------------------


def _jsonable(obj):
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    raise TypeError(f"not JSON serialisable: {type(obj).__name__}")


def _dump(obj: dict) -> str:
    return json.dumps(obj, indent=2, default=_jsonable) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cell", help="one (model, arm) cell: train on dev, evaluate on held-out")
    c.add_argument("--train", required=True, help="dev results JSONL")
    c.add_argument("--train-pairs", required=True, help="dev frozen pairs JSONL")
    c.add_argument("--eval", required=True, help="held-out results JSONL")
    c.add_argument("--eval-pairs", required=True, help="held-out frozen pairs JSONL")
    c.add_argument("--out", required=True, help="new output directory (existing is refused)")
    r = sub.add_parser("reliability", help="descriptive confidence reliability per run")
    r.add_argument("--results", nargs="+", required=True, help="confidence-policy runs")
    r.add_argument("--pairs", nargs="+", required=True, help="frozen pair JSONL file(s)")
    r.add_argument("--out", required=True, help="new output JSON file (existing is refused)")
    args = ap.parse_args(argv)
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f"refused: {out} exists")
    try:
        if args.cmd == "cell":
            docs = run_cell(args.train, args.train_pairs, args.eval, args.eval_pairs)
            out.mkdir(parents=True)
            for name, doc in docs.items():
                (out / name).write_text(_dump(doc), encoding="utf-8")
        else:
            pairs = load_pair_files(args.pairs)
            doc = {"runs": [reliability(load_run(p, pairs), pairs) for p in args.results],
                   **STAMP}
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(_dump(doc), encoding="utf-8")
    except (TwinSignalError, AnalysisError) as exc:
        raise SystemExit(f"twin_signal refused: {exc}")
    print(json.dumps({"out": str(out), "cmd": args.cmd}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
