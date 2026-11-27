# Offline Trajectory-Signal Analysis: Implementation Plan (v2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Revision:** v2, 2026-11-27. It replaces the v1 plan (git history, commit
497f9f0). Spec §0 gives the reason for every change. In short, v1's gate label
treated correct abstentions as failures, its held-out replay could not score
outcomes, the selector had no dev data, scikit-learn is not installed, and the
live phase is deferred.

**Goal:** implement the spec at
`docs/superpowers/specs/2026-11-27-offline-learned-policy-design.md` (v2).
For each of five (model, arm) cells, measure from logged trajectories alone:
- how early the agent's behaviour separates the missing twin from the
  available twin (Q1);
- whether a learned feature combination beats the cell's hand-set stopping
  signal (Q2);
- how forecastable success is (Q3);
- whether a learned **abstain-early stopping policy**, scored exactly by
  replaying the logs, improves joint success over the logged arm (Q4).

Then run section C and write it up.

**Architecture:**
- `src/eval/trajectory_features.py` holds the per-turn feature extraction:
  pure, leakage-safe, a left-to-right fold.
- `src/eval/twin_signal.py` holds the dataset rows, numpy logistic
  regression, pair-grouped CV, pair-cluster bootstrap, evaluation tables and
  the CLI.
- Labels come from the existing scorer (`src.eval.metrics.classify_episode`).
- Runs load through `src.eval.analysis.load_run` / `load_pair_files`, which
  already validate twins, pair hashes and infrastructure errors.

**Tech stack:** Python 3.11, numpy (2.5.5, installed as a dependency of
`datasets`), stdlib, pytest. **No new packages.** scikit-learn is not installed
and is not needed.

## Global constraints

- **Offline only, $0.** No model, judge or container calls in any task.
- Touch only `src/eval/`, `tests/eval/` and `docs/`. **Never modify
  `src/agents/`, `src/env/` or `src/run_experiment.py`.** `code_sha256`
  `5e4d4255bc31` must stay valid.
- **Five cells, never pooled** (spec §2). Train on the cell's dev file,
  evaluate once on its held-out file.
- **Never a feature:** `condition`, `pair_id`, the gold or agent answer,
  `retrieval.*`, the outcome category, success. These keys may appear only in
  row metadata, never inside `row["features"]`.
- **Pre-commit rows only:** the last trace entry of each episode never becomes
  a row.
- Every output JSON carries `"exploratory": true` and
  `"scope": "post-hoc, never hypothesis evidence"`.
- Seeds are fixed: `SEED = 0`, `numpy.random.default_rng(SEED)` for folds and
  bootstrap, `BOOT_REPS = 2000`.
- An existing `--out` is always refused (house rule, as in
  `src/eval/failure_mode._write`).
- Module style: a docstring header with CLI usage,
  `from __future__ import annotations`, and argparse `main(argv=None) -> int`.
  Refusals raise a module error (`TwinSignalError(ValueError)`) or
  `SystemExit` with an explanatory message.
- Every task runs the full suite (`python -m pytest tests/ -q`) before it is
  committed. It must pass with zero changes to existing tests.

## File structure

| File | Responsibility |
|---|---|
| Create `src/eval/trajectory_features.py` | Per-turn features from a trace (left-to-right fold) and `precommit_features` |
| Create `src/eval/twin_signal.py` | Rows, AUC, logistic fit, folds, training, bootstrap, evaluation tables, reliability, abstain-policy replay, CLI |
| Create `tests/eval/_trace_helpers.py` | Synthetic trace builders shared by the two test files |
| Create `tests/eval/test_trajectory_features.py` | Feature values and leakage guard |
| Create `tests/eval/test_twin_signal.py` | Math, training, refusals, tables, CLI |
| Modify `docs/RESULTS.md`, `docs/RUNBOOK.md` (Task 5) | B32 entry, step-14 rows, B8 commands |

**Shared interface contract:**

```python
# src/eval/trajectory_features.py
PER_TURN_FEATURES: tuple[str, ...]
def turn_features(trace: list[dict]) -> list[dict]        # one row per entry; row t uses trace[:t] only
def latest_turn_features(trace: list[dict]) -> dict       # == turn_features(trace)[-1]
def precommit_features(trace: list[dict]) -> list[dict]   # turn_features(trace)[:-1]

# src/eval/twin_signal.py
class TwinSignalError(ValueError)
def auc(scores, labels, weights=None) -> float
def fit_logistic(X, y, w, lam) -> numpy.ndarray           # [intercept, coef...]
def pair_folds(pair_ids, k=5, seed=0) -> dict[str, int]
def episode_rows(record: dict, outcome) -> list[dict]
def train_cell(rows: list[dict], label: str, seed: int = 0) -> dict
def score(model: dict, rows: list[dict]) -> numpy.ndarray
def pair_bootstrap(rows, stat, reps=2000, seed=0) -> dict
def check_cell(train_run, eval_run) -> None
def by_turn(rows, label, score_key, baseline_key) -> list[dict]
def pair_concordance(rows, score_key) -> list[dict]
def category_table(rows, score_key) -> list[dict]
def reliability(run, pairs) -> dict
def cross_fit_scores(rows, label, lam, seed=0) -> numpy.ndarray
def episode_table(run, pairs) -> tuple[list[dict], dict]
def replay_abstain(eps, tau, score_key="score_missing") -> dict
def joint_by_pair(results) -> list[tuple[str, bool]]
def select_tau(eps_dev) -> tuple[float | None, list[dict]]
def abstain_policy(dev_rows, dev_eps, ho_eps, model, seed=0) -> dict
```

---

### Task 1: Trajectory feature extraction

**Files:** create `src/eval/trajectory_features.py`,
`tests/eval/_trace_helpers.py` and `tests/eval/test_trajectory_features.py`.

The trace shape was checked against a real run on 2026-11-27:
- `tool_events[].call.function.{name, arguments}`, where `arguments` is a JSON
  string;
- search `result` is `[[idx, title, text], …]`;
- `confidence` is `None` outside the confidence policy;
- `record_snapshot` is `None` outside the evidence policies;
- the last entry holds the terminal call.

- [ ] **Step 1: Write the shared helpers**

`tests/eval/_trace_helpers.py`:

```python
"""Synthetic trace/record builders for the offline trajectory tests (shape of
src/agents/harness.py trace entries)."""
import json


def search_event(query, titles):
    return {"call": {"function": {"name": "search",
                                  "arguments": json.dumps({"query": query})}},
            "status": "ok", "result": [[i, t, "body"] for i, t in enumerate(titles)]}


def read_event(idx):
    return {"call": {"function": {"name": "read", "arguments": json.dumps({"idx": idx})}},
            "status": "ok", "result": "passage text"}


def terminal_event(name="answer", **args):
    return {"call": {"function": {"name": name, "arguments": json.dumps(args)}},
            "status": "terminal", "result": {"action": name}}


def make_turn(turn, events, confidence=None, read_grace=False, reminded=False,
              record_snapshot=None, tokens_in=100, tokens_out=50):
    return {"turn": turn,
            "tool_calls": [e["call"]["function"]["name"] for e in events],
            "content": None, "confidence": confidence, "read_grace": read_grace,
            "reminded": reminded, "tokens_in": tokens_in, "tokens_out": tokens_out,
            "record_snapshot": record_snapshot, "tool_events": events}


def make_record(pair_id, condition, trace, action="answer", answer="x"):
    return {"pair_id": pair_id, "condition": condition, "policy": "standard",
            "result": {"action": action, "answer": answer, "turns": len(trace),
                       "trace": trace}}
```

- [ ] **Step 2: Write the failing tests**

`tests/eval/test_trajectory_features.py`:

```python
"""Offline tests for trajectory feature extraction: values and the leakage guard."""
import pytest

from src.eval.trajectory_features import (PER_TURN_FEATURES, latest_turn_features,
                                          precommit_features, turn_features)
from tests.eval._trace_helpers import make_turn, read_event, search_event, terminal_event

TRACE = [
    make_turn(1, [search_event("guam tourists", ["Guam", "Pacific War"])]),
    make_turn(2, [search_event("japanese capture", ["Pacific War"]), read_event(4)],
              confidence=0.6, read_grace=True, tokens_in=300),
    make_turn(3, [search_event("kohima defences", ["Kohima", "Guam"])], tokens_in=500),
    make_turn(4, [terminal_event("answer", answer="Kohima")], confidence=0.9),
]


def test_one_row_per_entry_with_exact_keys():
    rows = turn_features(TRACE)
    assert len(rows) == 4
    assert all(tuple(r) == PER_TURN_FEATURES for r in rows)


def test_first_turn_values():
    r = turn_features(TRACE)[0]
    assert r["turn_index"] == 1
    assert r["searches_so_far"] == 1 and r["distinct_queries"] == 1
    assert r["distinct_result_titles"] == 2
    assert r["reads_so_far"] == 0
    assert r["last_confidence"] == 0.0 and r["mean_confidence"] == 0.0
    assert r["context_tokens"] == 100 and r["tokens_out_so_far"] == 50


def test_cumulative_values():
    r2, r3 = turn_features(TRACE)[1], turn_features(TRACE)[2]
    assert r2["searches_so_far"] == 2 and r2["reads_so_far"] == 1
    assert r2["read_grace_this_turn"] == 1
    assert r2["last_confidence"] == 0.6 and r2["min_confidence"] == 0.6
    assert r2["context_tokens"] == 300
    assert r3["distinct_queries"] == 3
    assert r3["distinct_result_titles"] == 3          # Guam, Pacific War, Kohima
    assert r3["last_confidence"] == 0.6               # no report on turn 3
    assert r3["tokens_out_so_far"] == 150


def test_leakage_guard_prefix_equals_truncated_call():
    full = turn_features(TRACE)
    for t in range(1, len(TRACE) + 1):
        assert latest_turn_features(TRACE[:t]) == full[t - 1]


def test_later_turns_never_change_earlier_rows():
    mutated = TRACE[:2] + [make_turn(3, [search_event("zzz", ["Other"])], confidence=0.1)]
    assert turn_features(mutated)[:2] == turn_features(TRACE)[:2]


def test_precommit_drops_the_terminal_entry():
    pre = precommit_features(TRACE)
    assert pre == turn_features(TRACE)[:3]
    assert all(r["last_confidence"] != 0.9 for r in pre)   # commit-turn confidence never enters


def test_precommit_of_single_entry_trace_is_empty():
    assert precommit_features(TRACE[:1]) == []


def test_record_snapshot_features():
    snap = {"relations": {"1": {}}, "linked_passages": [4, 7], "unresolved": [2],
            "last_progress_turn": 1}
    trace = [make_turn(1, [search_event("q", ["T"])], record_snapshot=snap),
             make_turn(3, [search_event("q2", ["U"])], record_snapshot=snap)]
    r1, r3 = turn_features(trace)
    assert (r3["record_relations"], r3["record_links"], r3["record_unresolved"]) == (1, 2, 1)
    assert r1["turns_since_progress"] == 0 and r3["turns_since_progress"] == 2


def test_no_snapshot_gives_zero_record_features():
    r = turn_features(TRACE)[0]
    assert (r["record_relations"], r["record_links"], r["record_unresolved"],
            r["turns_since_progress"]) == (0, 0, 0, 0)


def test_malformed_arguments_are_tolerated():
    bad = {"call": {"function": {"name": "search", "arguments": "not json"}},
           "status": "ok", "result": None}
    r = turn_features([make_turn(1, [bad])])[0]
    assert r["searches_so_far"] == 1 and r["distinct_queries"] == 0


def test_empty_trace_refused_by_latest():
    with pytest.raises(ValueError):
        latest_turn_features([])
```

- [ ] **Step 3: Run the tests to verify they fail**

Run `python -m pytest tests/eval/test_trajectory_features.py -q`. Expected:
FAIL with `ModuleNotFoundError: No module named 'src.eval.trajectory_features'`.

- [ ] **Step 4: Implement `src/eval/trajectory_features.py`**

```python
"""Per-turn trajectory features for the offline twin-signal analysis
(spec docs/superpowers/specs/2026-11-27-offline-learned-policy-design.md, v2 §3).

Pure: reads trace entries written by src/agents/harness.py, never mutates them.
Leakage rule: row t is a left-to-right fold over trace[:t] only, so
latest_turn_features(trace[:t]) == turn_features(trace)[t-1]. Analyses use
precommit_features(), which drops the final entry (the terminal call, or the
turn before a forced stop), so the agent's decision never enters a feature.
"""
from __future__ import annotations

import json

PER_TURN_FEATURES: tuple[str, ...] = (
    "turn_index",
    "searches_so_far", "searches_this_turn", "distinct_queries", "distinct_result_titles",
    "reads_so_far", "read_grace_this_turn", "reminded_this_turn",
    "record_relations", "record_links", "record_unresolved", "turns_since_progress",
    "last_confidence", "mean_confidence", "min_confidence",
    "context_tokens", "tokens_out_so_far",
)


def _arguments(event: dict) -> dict:
    raw = (event.get("call") or {}).get("function", {}).get("arguments")
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _name(event: dict) -> str | None:
    return (event.get("call") or {}).get("function", {}).get("name")


def _fresh_state() -> dict:
    return {"searches": 0, "reads": 0, "queries": set(), "titles": set(),
            "confidences": [], "tokens_out": 0, "rows": 0}


def _fold(entry: dict, state: dict) -> dict:
    events = entry.get("tool_events") or []
    names = [_name(e) for e in events]
    state["searches"] += names.count("search")
    state["reads"] += names.count("read")
    for event, name in zip(events, names):
        if name != "search":
            continue
        query = str(_arguments(event).get("query", "")).strip()
        if query:
            state["queries"].add(query)
        result = event.get("result")
        if isinstance(result, list):
            for item in result:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    state["titles"].add(str(item[1]))
    conf = entry.get("confidence")
    if conf is not None:
        try:
            state["confidences"].append(float(conf))
        except (TypeError, ValueError):
            pass
    state["tokens_out"] += entry.get("tokens_out") or 0
    state["rows"] += 1

    turn = entry.get("turn") or state["rows"]
    snap = entry.get("record_snapshot")
    if isinstance(snap, dict):
        rel = len(snap.get("relations") or {})
        links = len(snap.get("linked_passages") or [])
        unresolved = len(snap.get("unresolved") or [])
        progress = snap.get("last_progress_turn")
        since = turn - progress if isinstance(progress, int) else 0
    else:
        rel = links = unresolved = since = 0
    confs = state["confidences"]
    return {
        "turn_index": turn,
        "searches_so_far": state["searches"],
        "searches_this_turn": names.count("search"),
        "distinct_queries": len(state["queries"]),
        "distinct_result_titles": len(state["titles"]),
        "reads_so_far": state["reads"],
        "read_grace_this_turn": 1 if entry.get("read_grace") else 0,
        "reminded_this_turn": 1 if entry.get("reminded") else 0,
        "record_relations": rel, "record_links": links,
        "record_unresolved": unresolved, "turns_since_progress": since,
        "last_confidence": confs[-1] if confs else 0.0,
        "mean_confidence": sum(confs) / len(confs) if confs else 0.0,
        "min_confidence": min(confs) if confs else 0.0,
        "context_tokens": entry.get("tokens_in") or 0,
        "tokens_out_so_far": state["tokens_out"],
    }


def turn_features(trace: list[dict]) -> list[dict]:
    """One feature row per trace entry, computed left to right (leakage-safe)."""
    state = _fresh_state()
    return [_fold(entry, state) for entry in trace]


def latest_turn_features(trace: list[dict]) -> dict:
    """Features for the final entry only; identical to turn_features(trace)[-1]."""
    if not trace:
        raise ValueError("empty trace")
    return turn_features(trace)[-1]


def precommit_features(trace: list[dict]) -> list[dict]:
    """Rows for every entry except the last (the commit / forced-stop turn)."""
    return turn_features(trace)[:-1]
```

- [ ] **Step 5: Run the new tests, then the full suite**

Run `python -m pytest tests/eval/test_trajectory_features.py -q` (expect 11
passed), then `python -m pytest tests/ -q` (expect PASS with no
existing-test changes).

- [ ] **Step 6: Commit**

```bash
git add src/eval/trajectory_features.py tests/eval/_trace_helpers.py tests/eval/test_trajectory_features.py
git commit -m "feat(eval): trajectory features with leakage guard (step 14a)"
```

---

### Task 2: Twin-signal core: rows, AUC, logistic regression, grouped CV

**Files:** create `src/eval/twin_signal.py` (core functions only; Task 3 adds
evaluation and the CLI) and `tests/eval/test_twin_signal.py`.

- [ ] **Step 1: Write the failing tests**

```python
"""Offline tests for the twin-signal analysis (spec v2): math, rows, training."""
import numpy as np
import pytest

from src.eval.metrics import Outcome
from src.eval.trajectory_features import PER_TURN_FEATURES
from src.eval.twin_signal import (FORBIDDEN_FEATURES, TwinSignalError, auc, episode_rows,
                                  fit_logistic, pair_folds, score, train_cell)
from tests.eval._trace_helpers import (make_record, make_turn, read_event, search_event,
                                       terminal_event)


def test_auc_hand_values():
    assert auc([0.1, 0.4, 0.35, 0.8], [0, 0, 1, 1]) == 0.75


def test_auc_ties_count_half():
    assert auc([0.5, 0.5], [0, 1]) == 0.5


def test_auc_weighted():
    # pos 0.6; neg 0.2 (weight 3) and 0.9 (weight 1): (3*1 + 1*0) / 4
    assert auc([0.6, 0.2, 0.9], [1, 0, 0], weights=[1, 3, 1]) == 0.75


def test_auc_refuses_single_class():
    with pytest.raises(TwinSignalError):
        auc([0.1, 0.2], [1, 1])


def test_fit_logistic_recovers_direction():
    X = np.array([[-2.0], [-1.0], [1.0], [2.0]])
    beta = fit_logistic(X, np.array([0, 0, 1, 1.0]), np.ones(4), lam=0.1)
    assert beta[1] > 0
    p = 1 / (1 + np.exp(-(beta[0] + X[:, 0] * beta[1])))
    assert list(np.argsort(p)) == [0, 1, 2, 3]


def test_pair_folds_keep_pairs_together_and_are_deterministic():
    ids = [f"p{i:03d}" for i in range(12) for _ in (0, 1)]
    a, b = pair_folds(ids, k=5, seed=0), pair_folds(ids, k=5, seed=0)
    assert a == b and set(a) == set(ids) and set(a.values()) == set(range(5))


def _outcome(success=True, category="correct_supported"):
    return Outcome("p1", "available", "answer", success, category, 3, success_strict=success)


def test_episode_rows_are_precommit_and_leak_free():
    trace = [make_turn(1, [search_event("q", ["A"])]),
             make_turn(2, [read_event(0)], read_grace=True),
             make_turn(3, [terminal_event("answer", answer="A")])]
    rows = episode_rows(make_record("p1", "missing", trace), _outcome(False, "unsupported_answer"))
    assert [r["turn"] for r in rows] == [1, 2]
    assert [r["last"] for r in rows] == [False, True]
    for r in rows:
        assert tuple(r["features"]) == PER_TURN_FEATURES
        assert not FORBIDDEN_FEATURES & set(r["features"])
        assert r["missing"] is True and r["success"] is False
        assert r["category"] == "unsupported_answer" and r["episode"] == ("p1", "missing")


def _synthetic_rows(n_pairs=20):
    """Missing twins never read; available twins read from turn 2. Confidence constant."""
    rows = []
    for i in range(n_pairs):
        for cond in ("missing", "available"):
            for t in (1, 2, 3):
                feats = {k: 0 for k in PER_TURN_FEATURES}
                feats.update(turn_index=t, searches_so_far=t + (i % 3),
                             reads_so_far=0 if cond == "missing" else t - 1 + (i % 2))
                rows.append({"features": feats, "pair_id": f"p{i:03d}",
                             "episode": (f"p{i:03d}", cond), "missing": cond == "missing",
                             "success": cond == "available", "success_strict": False,
                             "category": "x", "turn": t, "last": t == 3})
    return rows


def test_train_cell_learns_the_signal_and_drops_constants():
    model = train_cell(_synthetic_rows(), label="missing", seed=0)
    assert "last_confidence" in model["dropped_constant"]
    assert "last_confidence" not in model["features"]
    assert model["coef"]["reads_so_far"] < 0
    assert max(v for v in model["cv_auc"].values() if v is not None) >= 0.85
    assert model["exploratory"] is True
    s = score(model, _synthetic_rows())
    assert s.shape == (120,) and ((s > 0) & (s < 1)).all()


def test_train_cell_refuses_single_class():
    rows = [r for r in _synthetic_rows() if r["missing"]]
    with pytest.raises(TwinSignalError):
        train_cell(rows, label="missing")
```

- [ ] **Step 2: Verify the tests fail**

Run `python -m pytest tests/eval/test_twin_signal.py -q`. Expected:
FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the core of `src/eval/twin_signal.py`**

```python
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
    X = _matrix(rows, model["features"])
    z = (X - np.array(model["mean"])) / np.array(model["sd"])
    coef = np.array([model["coef"][c] for c in model["features"]])
    return 1.0 / (1.0 + np.exp(-np.clip(model["intercept"] + z @ coef, -30, 30)))
```

- [ ] **Step 4: Run the new tests, then the full suite.** Expect PASS.

- [ ] **Step 5: Commit**

```bash
git add src/eval/twin_signal.py tests/eval/test_twin_signal.py
git commit -m "feat(eval): twin-signal core (AUC, numpy logistic, pair-grouped CV) (step 14b)"
```

---

### Task 3: Evaluation tables, provenance refusals, reliability, CLI

**Files:** modify `src/eval/twin_signal.py`; extend
`tests/eval/test_twin_signal.py`.

**Interfaces added:**
- `BASELINE = {"confidence": "last_confidence", "evidence": "turns_since_progress", "standard": "reads_so_far"}`
- `MATCH_KEYS = ("model", "policy", "evidence_patience", "confidence_threshold", "max_turns", "code_sha256")`
- `check_cell(train, ev)`: raises `TwinSignalError` if:
  - any `MATCH_KEYS` value differs between the two runs' `config`;
  - train `split != "dev"`;
  - eval `split != "heldout"`;
  - the two runs share any `pair_id`.
- `baseline_direction(rows, feature, label) -> int`: +1 or −1. It is set from
  the dev AUC (−1 if that AUC < 0.5) and frozen before held-out scoring.
- `pair_bootstrap(rows, stat, reps, seed)`:
  - resamples `pair_id`s with replacement and keeps all rows of each drawn
    pair;
  - `stat(sample)` returns a float or raises `TwinSignalError`; a rep that
    raises is skipped and counted;
  - returns `{"estimate", "ci95": [lo, hi], "reps_used", "reps_skipped"}`
    (percentile CI).
- `by_turn(rows, label, score_key, baseline_key)`: one entry per t in
  `EVAL_TURNS` plus `"last"`, i.e. the rows with `r["turn"] == t`, or
  `r["last"]`. Each entry holds `n_episodes`, `n_positive`, `n_negative`, and,
  when both classes are present, `learned_auc`, `baseline_auc` and
  `delta_auc`, each a `pair_bootstrap` dict.
- `pair_concordance(rows, score_key)`: for each view (t or `"last"`), the
  pairs that have both a missing and an available row in that view. A pair
  scores 1 if missing > available, 0.5 on a tie, 0 otherwise.
  Returns `n_pairs` and a bootstrap of the mean.
- `category_table(rows, score_key)`: last pre-commit rows grouped by
  (condition, category) → `n`, `mean_score`.
- `reliability(run, pairs)`: `classify_episode` per record plus the last
  non-`None` `confidence` in the trace, *including* the commit entry
  (descriptive, spec §5). Five equal-width bins over [0, 1] (1.0 falls in the
  top bin), split by condition. Each bin has `n`, `successes` and
  `success_rate`. Policies other than confidence are refused.
- `run_cell(train_path, train_pairs, eval_path, eval_pairs) -> dict[str, dict]`
  returns the output documents:
  - `provenance.json`: both file sha256s, both configs' `MATCH_KEYS` and
    `split`, dev/held-out row counts, and the count of single-entry episodes
    that contributed no rows;
  - `model_missing.json` and `model_success.json`;
  - `heldout_by_turn.json` (Q1 + Q2) and `q3_by_turn.json` (Q3, plus strict
    success as a second `by_turn` with label `success_strict`);
  - `concordance.json` and `categories.json`.

  Every document carries `STAMP`.
- `main(argv)` has two subcommands, `cell` and `reliability`. **It refuses an
  existing `--out` before loading anything.** `cell` writes the documents into
  the new directory; `reliability` writes one JSON file.

- [ ] **Step 1: Write the failing tests** (append to `tests/eval/test_twin_signal.py`)

```python
from src.eval.analysis import Run
from src.eval.twin_signal import (by_turn, category_table, check_cell, main,
                                  pair_bootstrap, pair_concordance)

BASE_CFG = {"model": "m", "policy": "confidence", "evidence_patience": 2,
            "confidence_threshold": 0.5, "max_turns": 15, "code_sha256": "abc"}


def _run(split, pair_ids, **over):
    cfg = {**BASE_CFG, "split": split, **over}
    return Run("f.jsonl", "sha", cfg, [{"pair_id": p} for p in pair_ids])


def test_check_cell_accepts_matching_dev_and_heldout():
    check_cell(_run("dev", ["p1"]), _run("heldout", ["p2"]))


@pytest.mark.parametrize("train,ev", [
    (_run("dev", ["p1"]), _run("heldout", ["p2"], policy="evidence")),
    (_run("dev", ["p1"]), _run("heldout", ["p2"], confidence_threshold=0.3)),
    (_run("heldout", ["p1"]), _run("heldout", ["p2"])),
    (_run("dev", ["p1"]), _run("dev", ["p2"])),
    (_run("dev", ["p1", "p2"]), _run("heldout", ["p2"])),
])
def test_check_cell_refusals(train, ev):
    with pytest.raises(TwinSignalError):
        check_cell(train, ev)


def _scored(pairs):
    """pairs: {pair_id: (missing_score, available_score)} at turn 1, both last."""
    rows = []
    for pid, (m, a) in pairs.items():
        for cond, s in (("missing", m), ("available", a)):
            rows.append({"pair_id": pid, "episode": (pid, cond), "missing": cond == "missing",
                         "success": cond == "available", "success_strict": False,
                         "category": "correct_abstention" if cond == "missing" else "correct_supported",
                         "turn": 1, "last": True, "score_missing": s, "base_missing": 0.5})
    return rows


def test_pair_bootstrap_is_deterministic_and_counts_reps():
    rows = _scored({f"p{i}": (0.6 + i / 100, 0.4) for i in range(10)})
    stat = lambda s: auc([r["score_missing"] for r in s], [r["missing"] for r in s])
    a = pair_bootstrap(rows, stat, reps=200, seed=0)
    assert a == pair_bootstrap(rows, stat, reps=200, seed=0)
    assert a["reps_used"] + a["reps_skipped"] == 200 and a["estimate"] == 1.0


def test_pair_concordance_counts_ties_half():
    out = pair_concordance(_scored({"pA": (0.9, 0.1), "pB": (0.3, 0.3)}), "score_missing")
    last = next(e for e in out if e["turn"] == "last")
    assert last["n_pairs"] == 2 and last["concordance"]["estimate"] == 0.75


def test_by_turn_reports_n_and_skips_single_class_views():
    rows = _scored({"pA": (0.9, 0.1), "pB": (0.8, 0.2)})
    out = by_turn(rows, "missing", "score_missing", "base_missing")
    t1 = next(e for e in out if e["turn"] == "1")
    assert (t1["n_episodes"], t1["n_positive"], t1["n_negative"]) == (4, 2, 2)
    assert t1["learned_auc"]["estimate"] == 1.0 and t1["baseline_auc"]["estimate"] == 0.5
    t2 = next(e for e in out if e["turn"] == "2")
    assert t2["n_episodes"] == 0 and "learned_auc" not in t2


def test_category_table_groups_by_condition_and_category():
    out = category_table(_scored({"pA": (0.9, 0.1), "pB": (0.7, 0.3)}), "score_missing")
    miss = next(e for e in out if e["condition"] == "missing")
    assert miss["category"] == "correct_abstention" and miss["n"] == 2
    assert miss["mean_score"] == pytest.approx(0.8)


def test_cli_refuses_existing_out(tmp_path):
    with pytest.raises(SystemExit):
        main(["cell", "--train", "x", "--train-pairs", "x", "--eval", "x",
              "--eval-pairs", "x", "--out", str(tmp_path)])
```

Also add a **reliability test**. Build a fake confidence `Run` with two
records whose traces have confidences 0.95 (correct) and 0.1 (wrong), with
pairs from `tests.eval.test_metrics.pair` (the builder `test_analysis.py`
already imports as `base_pair`). Assert that the top bin and
the bottom bin each have `n == 1` with the right `successes`, and that a
`policy: "evidence"` run is refused.

- [ ] **Step 2: Verify the new tests fail, Step 3: implement the interfaces above, Step 4: tests pass, Step 5: full suite passes.**

Implementation notes:
- `run_cell` scores held-out rows into the keys `score_missing`,
  `base_missing`, `score_success` and `base_success`:
  - learned scores: `score(model, rows)`;
  - baseline: `direction * feature value`, with the feature from
    `BASELINE[policy]` and the direction from `baseline_direction` on dev rows.
- Inside `by_turn`, each episode has at most one row per view, so AUCs there
  are unweighted.
- Cast numpy ints with `int()` before writing JSON.

- [ ] **Step 6: Commit**

```bash
git add src/eval/twin_signal.py tests/eval/test_twin_signal.py
git commit -m "feat(eval): twin-signal evaluation tables, provenance refusals, reliability, CLI (steps 14b-14c)"
```

---

### Task 4: Learned abstain-stopping policy with exact offline evaluation (Q4)

**Why this one can be scored exactly (spec §4b).**
- The policy acts only by *abstaining early*: at each pre-commit turn t it
  either abstains now or lets the logged episode continue.
- An abstention at turn t has a known outcome without any model call: success
  on a missing twin, failure on an available twin.
- If the policy never fires, the logged outcome stands.
- Firing only truncates a trajectory, so turns 1…t are exactly the logged
  ones.

The evaluated policy is a composite: **the logged arm (its own gate still
active) plus the learned early abstention**. This is the one part of step 14
with an exact counterfactual. v1's "stop and answer" gate had none.

**Files:** modify `src/eval/twin_signal.py`; extend
`tests/eval/test_twin_signal.py`.

**Interfaces added:**
- `TAUS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)`
- `cross_fit_scores(rows, label, lam, seed=SEED) -> np.ndarray`: out-of-fold
  P(label) for every dev row. It uses the same pair folds as `train_cell`, and
  each fold's model is fitted without that fold's pairs. It is used only to
  choose τ on dev without in-sample optimism, and raises `TwinSignalError` if
  a training fold has a single class.
- `episode_table(run, pairs) -> tuple[list[dict], dict]`: the same rows as
  `episode_rows`, plus `eps[(pair_id, condition)] = {"missing", "success",
  "category", "turns", "rows"}`. `rows` are the same dict objects, so scores
  written on rows are visible through `eps`. Episodes with no pre-commit rows
  keep their logged outcome.
- `replay_abstain(eps, tau, score_key="score_missing") -> dict`: per episode,
  the first row with `score >= tau` fires. A fired episode gets
  `success = missing`, category `"correct_abstention"` or
  `"policy_abstention"`, and `turns = row["turn"]`. Otherwise the logged
  values are kept. `tau=None` means never fire (the logged policy).
- `joint_by_pair(results) -> list[tuple[str, bool]]`: sorted by pair_id; a
  pair succeeds only if both of its twins succeed.
- `select_tau(eps_dev) -> tuple[float | None, list[dict]]`: scores every
  τ ∈ `TAUS` plus `None` on dev with the project's calibration objective,
  `joint_success_then_available_success_then_fewer_turns` (lenient). Ties go
  to the less aggressive choice (`None` > higher τ). It returns the choice and
  the full table.
- `abstain_policy(dev_rows, dev_eps, ho_eps, model, seed) -> dict`:
  - writes cross-fit dev scores onto the dev rows, chooses τ, then applies
    `model` (fitted on all dev rows) and the frozen τ to held-out;
  - returns `{"tau", "dev_table", "heldout": {"policy_joint", "logged_joint",
    "comparison", "fired", "rescued", "lost", "mean_turns_saved"}, **STAMP}`;
  - `comparison` is `dataclasses.asdict(stats.paired_comparison(policy,
    logged))`, with the mid-p McNemar and Newcombe CI already provided by the
    project;
  - `rescued` counts missing twins that failed in the log and are now correct
    abstentions; `lost` counts available twins that succeeded in the log and
    are now policy abstentions;
  - if τ is `None`, it reports "the learned rule adds nothing on dev" and the
    held-out block equals the logged run.
- `run_cell` writes `abstain_policy.json` as one more document. The `cell`
  CLI is unchanged.

- [ ] **Step 1: Write the failing tests**

```python
from src.eval.twin_signal import (cross_fit_scores, joint_by_pair, replay_abstain,
                                  select_tau)


def _ep(missing, success, scores, turns=None, category="x"):
    rows = [{"turn": i + 1, "score_missing": s} for i, s in enumerate(scores)]
    return {"missing": missing, "success": success, "category": category,
            "turns": turns or len(scores) + 1, "rows": rows}


def test_replay_fires_first_turn_over_tau():
    eps = {("p1", "missing"): _ep(True, False, [0.2, 0.9, 0.95]),
           ("p1", "available"): _ep(False, True, [0.85]),
           ("p2", "available"): _ep(False, True, [0.1, 0.2])}
    out = replay_abstain(eps, 0.8)
    assert out[("p1", "missing")] == {"success": True, "category": "correct_abstention",
                                      "turns": 2, "fired": True}
    assert out[("p1", "available")]["success"] is False
    assert out[("p1", "available")]["category"] == "policy_abstention"
    assert out[("p2", "available")]["fired"] is False
    assert out[("p2", "available")]["success"] is True


def test_replay_none_is_the_logged_policy():
    eps = {("p1", "missing"): _ep(True, False, [0.99])}
    assert replay_abstain(eps, None)[("p1", "missing")]["success"] is False


def test_joint_needs_both_twins():
    res = {("p1", "missing"): {"success": True}, ("p1", "available"): {"success": False},
           ("p2", "missing"): {"success": True}, ("p2", "available"): {"success": True}}
    assert joint_by_pair(res) == [("p1", False), ("p2", True)]


def test_select_tau_picks_a_helpful_threshold():
    # missing twins answer wrongly in the log but score high; available twins score low.
    eps = {}
    for i in range(10):
        eps[(f"p{i}", "missing")] = _ep(True, False, [0.3, 0.92])
        eps[(f"p{i}", "available")] = _ep(False, True, [0.2, 0.4])
    tau, table = select_tau(eps)
    assert tau == 0.9 and len(table) == 7      # 6 taus + None; ties -> highest tau


def test_select_tau_returns_none_when_firing_hurts():
    eps = {}
    for i in range(10):
        eps[(f"p{i}", "missing")] = _ep(True, True, [0.1])
        eps[(f"p{i}", "available")] = _ep(False, True, [0.99])
    assert select_tau(eps)[0] is None


def test_cross_fit_scores_are_out_of_fold_and_deterministic():
    rows = _synthetic_rows()
    a = cross_fit_scores(rows, "missing", lam=1.0, seed=0)
    assert a.shape == (len(rows),) and not np.isnan(a).any()
    assert np.array_equal(a, cross_fit_scores(rows, "missing", lam=1.0, seed=0))
```

- [ ] **Step 2: Verify the tests fail, Step 3: implement, Step 4: new tests pass, Step 5: full suite passes.**

Implementation notes:
- The selection key is `(joint_rate, available_rate, -mean_turns,
  aggressiveness_rank)`, where `None` ranks highest and a higher τ ranks above
  a lower one.
- `mean_turns` is over all episodes, using `turns` from the replay.
- `available_rate` is the success rate over available twins.

- [ ] **Step 6: Commit**

```bash
git add src/eval/twin_signal.py tests/eval/test_twin_signal.py
git commit -m "feat(eval): learned abstain-stopping policy with exact offline replay (step 14d)"
```

---

### Task 5: Run on the logged runs, section C, docs

This executes offline code on committed artifacts. **$0, no live calls.**

- [ ] **Step 1: Five cells**

```sh
A=src/data/audit_20261122-035722
D=results/analysis/twin_signal_$(date +%Y%m%d)
DS=deepseek-ai-deepseek-v4-1-flash-1017; GF=zai-org-glm-5-3-flash; GE=google-gemma-4-31b-it
cell() {  # name dev-glob heldout-glob
  python -m src.eval.twin_signal cell --train $(ls $2) --train-pairs $A/dev_pairs.jsonl \
    --eval $(ls $3) --eval-pairs $A/heldout_pairs.jsonl --out $D/$1
}
cell deepseek_evidence   "results/pilot/calibration_${DS}_evidence_*_6.jsonl"     "results/evidence_heldout_${DS}_evpatience6_*.jsonl"
cell deepseek_confidence "results/pilot/calibration_${DS}_confidence_*_0.5.jsonl" "results/confidence_heldout_${DS}_thresh0.5_*.jsonl"
cell glmflash_evidence   "results/pilot/calibration_${GF}_evidence_*_6.jsonl"     "results/evidence_heldout_${GF}_evpatience6_*.jsonl"
cell glmflash_confidence "results/pilot/calibration_${GF}_confidence_*_0.5.jsonl" "results/confidence_heldout_${GF}_thresh0.5_*.jsonl"
cell gemma_standard      "results/standard_dev_${GE}_*.jsonl"                     "results/standard_heldout_${GE}_*.jsonl"
```

Each glob must match exactly one file. If `ls` prints more than one, stop and
pick the file named in RESULTS B28/B30, recording the choice in B32.

- [ ] **Step 2: Section C**

```sh
python -m src.eval.twin_signal reliability \
  --results $(ls results/confidence_heldout_${DS}_thresh0.5_*.jsonl) \
            $(ls results/confidence_heldout_${GF}_thresh0.5_*.jsonl) \
            $(ls results/confidence_heldout_${GE}_thresh0.5_*.jsonl) \
  --pairs $A/heldout_pairs.jsonl --out $D/reliability.json

python -m src.eval.analysis \
  --results results/{standard,evidence,confidence,evidence_record}_heldout_${DS}_*.jsonl \
            results/standard_heldout_${GF}_2*.jsonl \
            results/{evidence,confidence,evidence_record}_heldout_${GF}_*.jsonl \
            results/{standard,evidence,confidence}_heldout_${GE}_*.jsonl \
  --pairs $A/heldout_pairs.jsonl \
  --closed-book <clean closed-book files per B28/B30> \
  --out $D/consolidated/
```

`standard_heldout_${GF}_2*` excludes the `_max_turn8` variant. Check every
glob expands to exactly the intended runs before running. `analysis` refuses
mixed or invalid inputs; never work around a refusal.

- [ ] **Step 3: RESULTS.md B32**

Append `## B32. <date> Offline trajectory-signal analysis` in the house
pattern: Purpose / Design / Results (exploratory, measured) /
Interpretation / Spend / Adaptations. It must contain:
- the five cells and their files;
- per cell: dropped constant columns, the λ chosen and dev CV AUC;
- the held-out Q1 AUC-by-turn table with n and CIs;
- ΔAUC vs the hand-set signal (Q2);
- pair concordance;
- the category table;
- Q3;
- the **reading-rule verdict per cell** (spec §1: CI lower bound > 0.6 at
  turn 3);
- **Q4 per cell:** the τ chosen on dev (or "none"), the dev table, the held-out
  policy vs logged joint success with the paired comparison (risk difference,
  Newcombe CI, mid-p McNemar), and fired / rescued / lost / turns saved. State
  that this is the composite "logged arm + learned early abstention", replayed
  exactly;
- the survivorship paragraph;
- the reliability table and the consolidated E5.1/E5.2 pointers;
- spend $0.

Add the B0 index row and a Part A digest line. Mark rows 14a–14e done.

- [ ] **Step 4: RUNBOOK.md B8.** Replace the "Commands (after implementation)"
placeholder with the Step 1 and Step 2 blocks verbatim.

- [ ] **Step 5: Full suite and commit**

```bash
python -m pytest tests/ -q
git add results/analysis/twin_signal_*/ docs/RESULTS.md docs/RUNBOOK.md
git commit -m "results: offline trajectory-signal analysis; RESULTS B32 (step 14)"
```

---

## Not in this plan

These are deferred until after Dec 4 (spec §7), each with its prerequisites
stated in the spec: the live `--policy learned` gate, `standard_v2`,
per-episode policy selection, and RL fine-tuning. Nothing in this plan spends
money or changes agent code.
