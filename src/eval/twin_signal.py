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

from collections import Counter

import numpy as np

from src.eval.trajectory_features import PER_TURN_FEATURES, precommit_features

SEED = 0
LAMBDAS = (0.01, 0.1, 1.0, 10.0)
N_FOLDS = 5
BOOT_REPS = 2000
EVAL_TURNS = (1, 2, 3, 4, 5, 6)
STAMP = {"exploratory": True, "scope": "post-hoc, never hypothesis evidence"}
FORBIDDEN_FEATURES = frozenset({"condition", "pair_id", "answer", "gold", "retrieval",
                                "category", "success", "missing"})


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
             "category": outcome.category, "turn": f["turn_index"], "last": False}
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
