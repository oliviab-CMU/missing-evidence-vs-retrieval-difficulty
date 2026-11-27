# Offline Learned-Policy Analysis Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the spec at `docs/superpowers/specs/2026-11-27-offline-learned-policy-design.md`: an offline learned stopping gate + policy selector over logged runs, an exploratory cross-fingerprint compare mode, and live deployment of the gate as a new `--policy learned`.

**Architecture:** One shared feature module (`src/eval/trajectory_features.py`) feeds three consumers: the offline gate trainer/evaluator (`src/eval/learned_gate.py`), the policy selector (`src/eval/policy_selector.py`), and the live harness branch for `--policy learned` (which calls the same per-turn extractor over its in-progress trace). Labels come from the existing scorer (`src/eval/metrics.classify_episode`); statistics from the existing `src/eval/stats`.

**Tech Stack:** Python 3.11, scikit-learn 1.9 (LogisticRegression, HistGradientBoostingClassifier — already installed and the only ML dependency; **no new packages**), pytest with the existing `tests/fakes.py` doubles.

## Global Constraints (from the spec, verbatim requirements)

- **Tasks 1–6 touch only `src/eval/`, `scripts/`, `tests/`, `docs/`.** Never modify `src/agents/`, `src/env/`, or `src/run_experiment.py` in Tasks 1–6 (the offline phase must keep `code_sha256` = `5e4d4255bc31` valid).
- **Task 7 (live phase) is the only task that changes agent code** (`src/agents/harness.py`, `src/agents/prompts.py`, `src/run_experiment.py`, `src/smoke_test.py`). It adds a NEW policy; the five existing policies and their prompts must behave byte-identically (existing tests must pass unchanged).
- Train on dev logs only; evaluate once on held-out logs. Never fit anything on held-out data.
- Models in scope: DeepSeek-V4.1-Flash, GLM-5.3-Flash, gemma-4-31B-it. GLM-5.3 excluded.
- Every output JSON the new tools write carries `"exploratory": true` and `"scope": "post-hoc, never hypothesis evidence"`.
- Fixed seeds everywhere: `random_state=0` in every sklearn estimator, `--seed` CLI default 0.
- No live runs in any task. The live runs themselves are human procedures (RUNBOOK B8), executed by the team after sign-off, not part of this plan.
- Existing `--out` paths are always refused (match `_write` in `src/eval/failure_mode.py`).
- No new pip dependencies. Use `sklearn` (installed, 1.9.0) and `joblib` (sklearn dep, already present) only.
- Match module style: docstring header with CLI usage, `from __future__ import annotations`, argparse `main(argv=None) -> int`, `SystemExit`/custom `ValueError` refusals with explanatory messages.
- Every task: run the FULL suite `python -m pytest tests/ -q` before committing; it must pass with zero changes to existing tests.

## File Structure

| File | Responsibility |
|---|---|
| Create `src/eval/trajectory_features.py` | Pure feature extraction from trace entries: per-turn cumulative features, prefix features, leakage-safe by construction (left-to-right fold). |
| Create `src/eval/learned_gate.py` | Turn-row dataset building + label rule, CV model selection (logistic vs HistGB), model save/load with SHA256, held-out replay evaluation, `train`/`replay` CLI. |
| Create `src/eval/policy_selector.py` | Prefix-row dataset across policy arms, k ∈ {3,4} selection, off-policy evaluation vs fixed arms, CLI. |
| Create `tests/eval/test_trajectory_features.py` | Leakage-guard and feature-value tests. |
| Create `tests/eval/test_learned_gate.py` | Label rule, CV, save/load, replay tests (fakes, tiny synthetic traces). |
| Create `tests/eval/test_policy_selector.py` | Prefix dataset, k selection, off-policy lift tests. |
| Modify `src/run_experiment.py` (Task 6 only: `--compare` block) | Exploratory cross-fingerprint mode. |
| Modify `src/agents/harness.py`, `src/agents/prompts.py`, `src/run_experiment.py`, `src/smoke_test.py` (Task 7 only) | `--policy learned` live branch. |
| Create `tests/agents/test_harness_learned.py` | Harness gate-firing tests with FakeLLM + a fake gate. |
| Modify `docs/RUNBOOK.md` (Task 8) | Fill the B8 command placeholders with the real commands. |

**Shared interface contract (all tasks code against these exact names):**

```python
# src/eval/trajectory_features.py
PER_TURN_FEATURES: tuple[str, ...]          # ordered feature names
def turn_features(trace: list[dict]) -> list[dict]:
    """Per-turn feature rows for a FULL trace, computed left-to-right.
    Row t uses only trace[:t] (the entry at index t included, its
    downstream effects excluded). One dict per turn, keys = PER_TURN_FEATURES."""
def latest_turn_features(trace: list[dict]) -> dict:
    """Features for the last turn only; same fold, so calling it on
    trace[:t] gives exactly row t of turn_features(trace)."""
def prefix_features(trace: list[dict], k: int) -> dict:
    """Aggregate of the first k turn rows (k rows or fewer if shorter),
    suffixed `_prefix`. Never reads beyond turn k."""

# src/eval/learned_gate.py
class GateModel:                            # wrapper persisted with joblib
    def decide(self, features: dict) -> bool   # True = stop now (fire)
def load_gate(path) -> GateModel
def gate_sha256(path) -> str
```

---

### Task 1: Trajectory feature extraction (pure module)

**Files:**
- Create: `src/eval/trajectory_features.py`
- Test: `tests/eval/test_trajectory_features.py`

**Interfaces:**
- Produces: `PER_TURN_FEATURES`, `turn_features`, `latest_turn_features`, `prefix_features` (exact signatures above). Tasks 2, 3, 4, 7 consume them.

- [ ] **Step 1: Write the failing tests**

Create `tests/eval/test_trajectory_features.py`. The tests build a small synthetic `trace` (the exact entry shape `src/agents/harness.py` writes: keys `turn`, `tool_calls`, `content`, `confidence`, `read_grace`, `reminded`, `tokens_in`, `tokens_out`, `record_snapshot`, `tool_events` where each event has `call.function.name`/`call.function.arguments`/`result`). Two episodes' worth of scenarios: searches with result lists, a read, a confidence report.

```python
"""Offline tests for trajectory feature extraction: values and the leakage guard."""
from src.eval.trajectory_features import (PER_TURN_FEATURES, turn_features,
                                          latest_turn_features, prefix_features)


def _search_event(query, titles):
    # tool_events shape written by the harness: call.function.{name,arguments}, result
    return {"call": {"function": {"name": "search",
                                  "arguments": f'{{"query": "{query}"}}'}},
            "status": "ok",
            "result": [[3, t, "body"] for t in titles]}


def _turn(turn, events, confidence=None, read_grace=False, reminded=False,
          record_snapshot=None, tokens_in=100, tokens_out=50):
    return {"turn": turn, "tool_calls": [e["call"]["function"]["name"] for e in events],
            "content": None, "confidence": confidence, "read_grace": read_grace,
            "reminded": reminded, "tokens_in": tokens_in, "tokens_out": tokens_out,
            "record_snapshot": record_snapshot, "tool_events": events,
            "successful_relations": 0, "successful_links": 0}


TRACE = [
    _turn(1, [_search_event("guam tourists", ["Guam", "Pacific War"])]),
    _turn(2, [_search_event("japanese capture", ["Pacific War"]),
              {"call": {"function": {"name": "read", "arguments": '{"idx": 4}'}},
               "status": "ok", "result": "passage text"}],
         confidence=0.6, read_grace=True),
    _turn(3, [_search_event("kohima defences", ["Kohima", "Guam"])]),
]


def test_row_count_and_order():
    rows = turn_features(TRACE)
    assert len(rows) == 3
    assert all(set(r) == set(PER_TURN_FEATURES) for r in rows)


def test_first_turn_values():
    r = turn_features(TRACE)[0]
    assert r["turn_index"] == 1
    assert r["searches_so_far"] == 1
    assert r["distinct_queries"] == 1
    assert r["distinct_result_titles"] == 2   # Guam, Pacific War
    assert r["reads_so_far"] == 0
    assert r["mean_confidence"] == 0 or r["mean_confidence"] is None


def test_cumulative_counts_accumulate():
    r2, r3 = turn_features(TRACE)[1], turn_features(TRACE)[2]
    assert r2["searches_so_far"] == 2
    assert r2["reads_so_far"] == 1
    assert r2["read_grace_this_turn"] == 1
    assert r2["mean_confidence"] == 0.6
    assert r3["distinct_queries"] == 3
    assert r3["distinct_result_titles"] == 3   # Guam, Pacific War, Kohima


def test_leakage_guard_prefix_equals_truncated_call():
    # latest_turn_features over trace[:t] must equal row t-1 of the full call:
    # features never depend on later turns.
    full = turn_features(TRACE)
    for t in (1, 2, 3):
        assert latest_turn_features(TRACE[:t]) == full[t - 1]


def test_prefix_features_do_not_read_beyond_k():
    base = prefix_features(TRACE, 2)
    # Mutating turn 3 must not change the k=2 prefix aggregation.
    mutated = [dict(TRACE[0]), dict(TRACE[1]),
               _turn(3, [_search_event("zzz", ["Totally Different"])])]
    assert prefix_features(mutated, 2) == base


def test_prefix_features_shape():
    p = prefix_features(TRACE, 2)
    assert p["turns_used"] == 2
    assert p["searches_so_far_prefix"] == 2
    assert p["mean_confidence_prefix"] == 0.3   # (0.0 + 0.6) / 2


def test_record_snapshot_features():
    snap = {"relations": {"r1": "x"}, "linked_passages": [4, 7],
            "unresolved": ["b2"]}
    t = _turn(1, [_search_event("q", ["T"])], record_snapshot=snap)
    r = turn_features([t])[0]
    assert r["record_relations"] == 1
    assert r["record_links"] == 2
    assert r["record_unresolved"] == 1
    assert r["record_last_progress_turn"] == 0 or r["record_last_progress_turn"] is None
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/eval/test_trajectory_features.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.eval.trajectory_features'`

- [ ] **Step 3: Implement `src/eval/trajectory_features.py`**

```python
"""Per-turn and prefix trajectory features for the learned-gate analysis
(design spec 2026-11-27, offline phase). Pure: reads trace entries written by
src/agents/harness.py and never mutates them.

Leakage rule (spec §3): the row for turn t is computed by a left-to-right
fold over trace[:t] only. latest_turn_features(trace[:t]) is identical to
turn_features(trace)[t-1] by construction, and the tests assert it.
"""
from __future__ import annotations

import json

PER_TURN_FEATURES: tuple[str, ...] = (
    "turn_index",
    "searches_so_far",        # cumulative search calls
    "searches_this_turn",
    "distinct_queries",       # cumulative distinct search arguments
    "distinct_result_titles", # cumulative distinct passage titles returned
    "reads_so_far",           # cumulative read calls
    "read_grace_this_turn",   # 1 if this turn read a new passage
    "reminded_this_turn",     # 1 if the text-turn reminder fired
    "record_relations", "record_links", "record_unresolved",
    "record_last_progress_turn",
    "mean_confidence",         # mean of confidence reports so far (None -> 0.0)
    "min_confidence",
    "tokens_in_so_far", "tokens_out_so_far",
)

_FLOAT = float


def _arguments(event: dict) -> dict:
    raw = event["call"]["function"].get("arguments")
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}


def _snapshot_ints(snapshot: dict | None) -> tuple[int, int, int, int | None]:
    if not isinstance(snapshot, dict):
        return 0, 0, 0, None
    relations = snapshot.get("relations") or {}
    return (len(relations), len(snapshot.get("linked_passages") or []),
            len(snapshot.get("unresolved") or []),
            snapshot.get("last_progress_turn"))


def _fold_one_turn(entry: dict, state: dict) -> None:
    """Update cumulative `state` with everything visible in THIS entry."""
    events = entry.get("tool_events") or []
    names = [e.get("call", {}).get("function", {}).get("name") for e in events]
    state["searches_so_far"] += names.count("search")
    state["searches_this_turn"] = names.count("search")
    state["reads_so_far"] += names.count("read")
    state["read_grace_this_turn"] = 1 if entry.get("read_grace") else 0
    state["reminded_this_turn"] = 1 if entry.get("reminded") else 0
    for event, name in zip(events, names):
        if name == "search":
            query = str(_arguments(event).get("query", ""))
            if query:
                state["queries"].add(query)
            result = event.get("result") or []
            if isinstance(result, list):
                for item in result:
                    if isinstance(item, (list, tuple)) and len(item) >= 2:
                        state["titles"].add(str(item[1]))
    conf = entry.get("confidence")
    if conf is not None:
        try:
            conf = _FLOAT(conf)
            state["confidences"].append(conf)
        except (TypeError, ValueError):
            pass
    state["tokens_in_so_far"] += entry.get("tokens_in") or 0
    state["tokens_out_so_far"] += entry.get("tokens_out") or 0


def _row(state: dict, entry: dict) -> dict:
    rel, links, unresolved, progress = _snapshot_ints(entry.get("record_snapshot"))
    confs = state["confidences"]
    return {
        "turn_index": entry.get("turn") or len(state["rows"]) + 1,
        "searches_so_far": state["searches_so_far"],
        "searches_this_turn": state["searches_this_turn"],
        "distinct_queries": len(state["queries"]),
        "distinct_result_titles": len(state["titles"]),
        "reads_so_far": state["reads_so_far"],
        "read_grace_this_turn": state["read_grace_this_turn"],
        "reminded_this_turn": state["reminded_this_turn"],
        "record_relations": rel, "record_links": links,
        "record_unresolved": unresolved, "record_last_progress_turn": progress,
        "mean_confidence": (sum(confs) / len(confs)) if confs else 0.0,
        "min_confidence": min(confs) if confs else 0.0,
        "tokens_in_so_far": state["tokens_in_so_far"],
        "tokens_out_so_far": state["tokens_out_so_far"],
    }


def _fresh_state() -> dict:
    return {"searches_so_far": 0, "searches_this_turn": 0, "reads_so_far": 0,
            "read_grace_this_turn": 0, "reminded_this_turn": 0,
            "queries": set(), "titles": set(), "confidences": [],
            "tokens_in_so_far": 0, "tokens_out_so_far": 0, "rows": 0}


def turn_features(trace: list[dict]) -> list[dict]:
    """Per-turn feature rows, one per trace entry, left-to-right (leakage-safe)."""
    state = _fresh_state()
    rows = []
    for entry in trace:
        _fold_one_turn(entry, state)
        rows.append(_row(state, entry))
        state["rows"] += 1
    return rows


def latest_turn_features(trace: list[dict]) -> dict:
    """Features for the final entry only; identical to turn_features(t)[-1]."""
    rows = turn_features(trace)
    if not rows:
        raise ValueError("empty trace")
    return rows[-1]


def prefix_features(trace: list[dict], k: int) -> dict:
    """Aggregate the first k turn rows, suffixed `_prefix`; never reads past k."""
    if k < 1:
        raise ValueError("k must be positive")
    rows = turn_features(trace[:k])
    if not rows:
        raise ValueError("empty trace")
    numeric = {name: [r[name] for r in rows] for name in PER_TURN_FEATURES}
    out = {"turns_used": len(rows)}
    for name, values in numeric.items():
        nums = [v for v in values if isinstance(v, (int, float))]
        out[f"{name}_prefix"] = (sum(nums) / len(nums)) if name == "mean_confidence" \
            else (max(nums) if name.startswith(("searches", "distinct", "reads",
                                                 "record_", "tokens"))
                  else nums[-1])
        # cumulative features -> max (they are monotone); flow features -> last;
        # mean_confidence -> mean of the per-turn means weighted evenly.
    return out
```

Note on `prefix_features`: the aggregation rule per feature family is written out in the branchless conditional above; if a reviewer finds a feature misclassified, fix the mapping and update `test_prefix_features_shape` accordingly — the test pins `searches_so_far_prefix` = cumulative total (max), `mean_confidence_prefix` = even mean of per-turn means.

- [ ] **Step 4: Run the new tests to verify they pass**

Run: `python -m pytest tests/eval/test_trajectory_features.py -q`
Expected: PASS (7 tests)

- [ ] **Step 5: Run the full suite**

Run: `python -m pytest tests/ -q`
Expected: PASS, zero changes to any existing test.

- [ ] **Step 6: Commit**

```bash
git add src/eval/trajectory_features.py tests/eval/test_trajectory_features.py
git commit -m "feat(eval): trajectory feature extraction with leakage guard (spec step 14a)"
```

---

### Task 2: Learned stopping gate — dataset, training, replay

**Files:**
- Create: `src/eval/learned_gate.py`
- Create: `tests/eval/_trace_helpers.py` (shared synthetic-trace builders; refactor Task 1's test to import from it)
- Test: `tests/eval/test_learned_gate.py`

**Interfaces:**
- Consumes: `turn_features`, `PER_TURN_FEATURES` (Task 1); `load_run`, `load_pair_files` from `src/eval/analysis`; `classify_episode` from `src/eval/metrics`; `joblib`, `numpy`, `sklearn` (all installed).
- Produces (exact names later tasks rely on):
  - `GateModel` — `decide(self, features: dict) -> bool` (True = stop now), attribute `.family` (`"logistic"` | `"hist_gb"`), `.save(path)`
  - `load_gate(path) -> GateModel`, `gate_sha256(path) -> str` (64 hex chars)
  - `train_gate(rows: list[dict], labels: list[bool], seed: int = 0) -> GateModel` — 5-fold GroupKFold by `pair_id` CV selects the family; refuses empty/misaligned/single-class input with `ValueError`
  - `label_rule(success: bool, action: str) -> bool`
  - `episode_turn_rows(record: dict, success: bool) -> list[dict]` — per-turn rows, each with `stop_now` (bool) and `pair_id` stamped
  - `replay(gate, records: list[dict]) -> dict` — fires at the first turn the gate says stop; never-firing runs to the logged end. Returns `{"episodes", "mean_stop_turn", "exploratory": True, ...}`
  - CLI subcommands: `rows --results <run.jsonl>... --pairs <pairs.jsonl> --out <rows.csv>`, `train --rows <rows.csv> --out <model.joblib>`, `replay --model <m> --rows <x.csv> --out <scores.json>`

- [ ] **Step 1: Refactor shared trace builders, keep Task 1 green**

Move the `_search_event` / `_turn` builders from `tests/eval/test_trajectory_features.py` into a new `tests/eval/_trace_helpers.py` (same code, public names `search_event`, `make_turn`), import them in Task 1's test, and run:

```bash
python -m pytest tests/eval/test_trajectory_features.py -q
```

Expected: PASS (7 tests) — refactor only.

- [ ] **Step 2: Write the failing tests**

Create `tests/eval/test_learned_gate.py`:

```python
"""Offline tests for the learned stopping gate: label rule, dataset, CV, persistence, replay."""
import pytest

from src.eval.learned_gate import (GateModel, train_gate, replay,
                                   episode_turn_rows, label_rule)


def _episode(action, trace_len=3):
    from tests.eval._trace_helpers import make_turn
    return {"pair_id": "p0001", "condition": "available", "policy": "standard",
            "result": {"action": action, "answer": "x" if action == "answer" else None,
                       "turns": trace_len,
                       "trace": [make_turn(i) for i in range(1, trace_len + 1)]}}


def test_label_rule_positive_only_for_correct_answer():
    assert label_rule(success=True, action="answer") is True
    assert label_rule(success=False, action="answer") is False
    assert label_rule(success=False, action="exhausted") is False
    assert label_rule(success=True, action="abstain") is False


def test_episode_turn_rows_one_row_per_turn():
    rows = episode_turn_rows(_episode("answer", trace_len=3), success=True)
    assert len(rows) == 3
    assert all(r["stop_now"] is True for r in rows)
    rows_neg = episode_turn_rows(_episode("exhausted", trace_len=2), success=False)
    assert all(r["stop_now"] is False for r in rows_neg)
    assert all("pair_id" in r for r in rows_neg)


def test_train_gate_selects_family_and_decides():
    rows = []
    for i in range(20):
        rows.extend(episode_turn_rows(_episode("answer", trace_len=2), success=i % 2 == 0))
    gate = train_gate(rows, [r["stop_now"] for r in rows], seed=0)
    assert isinstance(gate, GateModel)
    assert gate.family in ("logistic", "hist_gb")
    assert isinstance(gate.decide(rows[0]), bool)


def test_train_gate_refuses_bad_input():
    with pytest.raises(ValueError):
        train_gate([], [])
    with pytest.raises(ValueError):
        train_gate([{"turn_index": 1, "pair_id": "p"}], [True, False])
    single = [{"turn_index": i, "pair_id": f"p{i%4}"} for i in range(10)]
    with pytest.raises(ValueError):
        train_gate(single, [False] * 10)


def test_gate_persistence_roundtrip(tmp_path):
    rows = []
    for i in range(20):
        rows.extend(episode_turn_rows(_episode("answer", trace_len=2), success=i % 2 == 0))
    gate = train_gate(rows, [r["stop_now"] for r in rows], seed=0)
    path = tmp_path / "gate.joblib"
    gate.save(path)
    from src.eval.learned_gate import load_gate, gate_sha256
    loaded = load_gate(path)
    assert loaded.family == gate.family
    assert loaded.decide(rows[0]) == gate.decide(rows[0])
    assert len(gate_sha256(path)) == 64


def test_replay_always_fire_stops_at_turn_one():
    class AlwaysFire(GateModel):
        def __init__(self):
            self.family = "logistic"
        def decide(self, features):
            return True
    out = replay(AlwaysFire(), [_episode("answer", trace_len=4)])
    assert out["episodes"] == 1
    assert out["mean_stop_turn"] == 1.0
    assert out["exploratory"] is True


def test_replay_never_fire_runs_to_end():
    class NeverFire(GateModel):
        def __init__(self):
            self.family = "logistic"
        def decide(self, features):
            return False
    out = replay(NeverFire(), [_episode("answer", trace_len=4)])
    assert out["mean_stop_turn"] == 4.0
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/eval/test_learned_gate.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.eval.learned_gate'`

- [ ] **Step 4: Implement `src/eval/learned_gate.py`**

Module docstring in the house style (see `src/eval/failure_mode.py`): describe the three subcommands, note "Offline, $0. Exploratory/post-hoc (never hypothesis evidence). Labels come from `metrics.classify_episode` via the `analysis` loaders; no re-judging."

Core implementation (exact):

```python
# NOTE on joblib/pickle security: joblib.load executes arbitrary code if the
# file is untrusted. The gate model file is a local artifact produced by this
# repo's own `train` subcommand (trusted, same-machine pipeline); it is never
# downloaded or received from a third party. load_gate refuses any payload
# whose "version" tag is not MODEL_PAYLOAD, so a foreign file fails closed
# before reaching estimator deserialization.
SEED = 0
EXPLORATORY = {"exploratory": True,
               "scope": "post-hoc, never hypothesis evidence"}
MODEL_PAYLOAD = "learned_gate_v1"   # version tag persisted with the joblib


class GateModel:
    """Persisted gate; decide() is True when the model says stop now."""

    def __init__(self, estimator, family: str):
        self.estimator = estimator
        self.family = family

    def decide(self, features: dict) -> bool:
        row = np.array([[float(features[name]) for name in PER_TURN_FEATURES]])
        return bool(self.estimator.predict(row)[0])

    def save(self, path) -> None:
        joblib.dump({"version": MODEL_PAYLOAD, "family": self.family,
                     "estimator": self.estimator, "features": PER_TURN_FEATURES},
                    Path(path))


def load_gate(path) -> GateModel:
    payload = joblib.load(Path(path))
    if payload.get("version") != MODEL_PAYLOAD:
        raise ValueError(f"{path}: unknown gate format {payload.get('version')!r}")
    return GateModel(payload["estimator"], payload["family"])


def gate_sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def label_rule(success: bool, action: str) -> bool:
    """Spec §4: positive answer-now example iff answered and scored correct."""
    return bool(success and action == "answer")


def episode_turn_rows(record: dict, success: bool) -> list[dict]:
    rows = []
    for feats in turn_features(record["result"]["trace"]):
        row = dict(feats)
        row["stop_now"] = label_rule(success, record["result"]["action"])
        row["pair_id"] = record["pair_id"]
        rows.append(row)
    return rows


def train_gate(rows, labels, seed: int = SEED) -> GateModel:
    if len(rows) != len(labels):
        raise ValueError(f"rows/labels misaligned: {len(rows)} vs {len(labels)}")
    if not rows:
        raise ValueError("no training rows")
    for r in rows:
        missing = [name for name in PER_TURN_FEATURES if name not in r]
        if missing:
            raise ValueError(f"training row for pair {r.get('pair_id')!r} lacks "
                             f"features {missing}")
    X = np.array([[float(r[name]) for name in PER_TURN_FEATURES] for r in rows])
    y = np.array([1 if lab else 0 for lab in labels])
    if len(set(y)) < 2:
        raise ValueError("single-class training set; the gate would be constant")
    groups = np.array([r["pair_id"] for r in rows])
    n_groups = len(set(groups))
    if n_groups < 2:
        raise ValueError("training rows must span at least two pairs for CV")
    families = {"logistic": LogisticRegression(max_iter=1000, random_state=seed),
                "hist_gb": HistGradientBoostingClassifier(random_state=seed)}
    cv = GroupKFold(n_splits=min(5, n_groups))
    best_family, best_score = None, float("-inf")
    for family, est in families.items():
        score = cross_val_score(est, X, y, groups=groups, cv=cv,
                                scoring="balanced_accuracy").mean()
        if score > best_score:
            best_family, best_score = family, score
    estimator = families[best_family]
    estimator.fit(X, y)
    return GateModel(estimator, best_family)
```

`replay` as specified in the Interfaces block (first firing turn via `turn_features`; never-firing = last logged turn; output dict includes `EXPLORATORY` spread).

`rows` subcommand: for each `--results` file, `analysis.load_run(path, pairs)` then `classify_episode` per record (mirroring `failure_mode.diagnose_run`) to get `success`, refuse infrastructure-error files with the same message shape as `--compare`; emit `episode_turn_rows` rows; write CSV sorted by `pair_id, turn_index`. `train` reads the CSV back (feature cols + `stop_now` + `pair_id`) and calls `train_gate`. `replay` reads rows CSV + model, groups rows by `pair_id`, and reconstructs per-episode turn sequences to call `replay`. `_write` refusing existing outputs, exactly as `failure_mode._write`.

- [ ] **Step 5: Run new tests**

Run: `python -m pytest tests/eval/test_learned_gate.py -q`
Expected: PASS (7 tests)

- [ ] **Step 6: Full suite**

Run: `python -m pytest tests/ -q`
Expected: PASS, no existing test changed.

- [ ] **Step 7: Commit**

```bash
git add src/eval/learned_gate.py tests/eval/test_learned_gate.py tests/eval/_trace_helpers.py tests/eval/test_trajectory_features.py
git commit -m "feat(eval): learned stopping gate: rows/train/replay (spec step 14b)"
```

---

### Task 3: Episode-level policy selector

**Files:**
- Create: `src/eval/policy_selector.py`
- Test: `tests/eval/test_policy_selector.py`

**Interfaces:**
- Consumes: `prefix_features` (Task 1); `load_run`, `load_pair_files` from `src/eval/analysis`; `classify_episode` from `src/eval/metrics`; `train_gate`'s CV pattern (but independent code — no import from `learned_gate`).
- Produces:
  - `ARMS = ("standard", "evidence", "confidence")` — module constant
  - `episode_prefix_row(record: dict, k: int) -> dict` — prefix features + `pair_id` + `model`; **never includes `condition` or the gold answer** (leakage rule, spec §3)
  - `select_model(records: list[dict], arm_labels: list[str], seed: int = 0) -> dict` — takes raw episode records (same shape `analysis.load_run` yields), builds prefix rows at k=3 and k=4 internally via `episode_prefix_row`, and grouped-CV selects the (k, family) pair; returns `{"family", "estimator", "k", "feature_names"}` with the estimator fitted on all rows at the winning k
  - `off_policy_eval(selector: dict, by_arm: dict[str, list[dict]]) -> dict` — `by_arm[arm]` is a list of `{"pair_id", "success"}` aligned across arms by pair_id; returns per-model lift of the selector's choices vs each fixed arm plus the best fixed arm, using `stats.paired_comparison` for the paired test
  - CLI: `python -m src.eval.policy_selector --results <eval run(s)> --pairs <heldout_pairs> --train-results <dev run(s)> --train-pairs <dev_pairs> --out <dir>` — train rows come only from `--train-results` runs (whose `run_config.split` must all be `dev`), eval rows from `--results` (all `heldout`). Refuse any run file with an unexpected split, and refuse a role with fewer than all three arms. Train and eval files are separate arguments so the two pairs files stay distinct.

- [ ] **Step 1: Write the failing tests**

Create `tests/eval/test_policy_selector.py`:

```python
"""Offline tests for the episode-level policy selector: leakage, k selection, off-policy lift."""
import pytest

from src.eval.policy_selector import (ARMS, episode_prefix_row, select_model,
                                      off_policy_eval)
from tests.eval._trace_helpers import make_turn, search_event


def _record(pair_id="p0001", split="dev", policy="standard", trace_len=3, model="m1"):
    return {"pair_id": pair_id, "condition": "available", "policy": policy,
            "model": model,
            "run_config": {"split": split},
            "result": {"action": "answer", "answer": "x", "turns": trace_len,
                       "trace": [make_turn(i) for i in range(1, trace_len + 1)]}}


def test_arms_constant():
    assert ARMS == ("standard", "evidence", "confidence")


def test_prefix_row_has_no_leakage_keys():
    row = episode_prefix_row(_record(), k=3)
    assert "condition" not in row
    assert "answer" not in row
    assert "gold" not in row
    assert row["pair_id"] == "p0001"
    assert row["turns_used"] == 3


def test_prefix_row_reads_only_first_k():
    long_rec = _record(trace_len=5)
    base = episode_prefix_row(long_rec, k=3)
    # Appending more turns must not change the k=3 prefix row.
    longer = _record(trace_len=8)
    assert episode_prefix_row(longer, k=3) == base


def test_select_model_chooses_k_and_family():
    records, labels = [], []
    for i in range(30):
        records.append(_record(pair_id=f"p{i:04d}", trace_len=5))
        labels.append(ARMS[i % 3])
    selector = select_model(records, labels, seed=0)
    assert selector["k"] in (3, 4)
    assert selector["family"] in ("logistic", "hist_gb")


def test_select_model_refuses_bad_input():
    with pytest.raises(ValueError):
        select_model([], [])
    with pytest.raises(ValueError):
        select_model([_record()], ["standard", "evidence"])  # misaligned
    with pytest.raises(ValueError):
        select_model([_record()], ["nonsense_arm"])  # unknown label


def test_off_policy_eval_reports_per_arm_and_best_fixed():
    # Perfect selector: on p0 the best arm is standard, on p1 evidence.
    by_arm = {
        "standard":   [{"pair_id": "p0", "success": True},  {"pair_id": "p1", "success": False}],
        "evidence":   [{"pair_id": "p0", "success": False}, {"pair_id": "p1", "success": True}],
        "confidence": [{"pair_id": "p0", "success": False}, {"pair_id": "p1", "success": False}],
    }
    class Oracle:
        def __init__(self):
            self.k, self.family = 3, "logistic"
        def choose(self, row):
            return "standard" if row["pair_id"] == "p0" else "evidence"
    out = off_policy_eval(Oracle(), by_arm)
    assert out["n_pairs"] == 2
    assert out["selector_success_rate"] == 1.0
    assert set(out["vs_fixed_arms"]) == {"standard", "evidence", "confidence"}
    assert out["vs_best_fixed_arm"]["rate"] == 0.5  # best fixed arm: 1/2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/eval/test_policy_selector.py -q`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement `src/eval/policy_selector.py`**

House-style docstring (multi-class instead of binary; same exploratory stamp `EXPLORATORY` spread into every output). Key decisions:

- Features: `prefix_features(trace, k)` for k ∈ {3, 4}; the feature vector is the union of prefix keys (turns_used plus all `<name>_prefix` keys). Vectorization: build a sorted `FEATURE_NAMES` tuple once from the first row; all rows must have identical keys (`ValueError` otherwise).
- Model: `LogisticRegression(max_iter=1000, random_state=seed)` vs `HistGradientBoostingClassifier(random_state=seed)` with `GroupKFold(min(5, n_groups))` by `pair_id`, `scoring="accuracy"` (3-class balanced target; use `"f1_macro"` if a reviewer finds accuracy inadequate for imbalance — record the choice in the docstring either way).
- `select_model` returns `{"family", "estimator", "k", "feature_names"}` where `estimator` is fitted on ALL rows at the winning k (fit after selection, same as Task 2).
- `off_policy_eval(selector, by_arm)`: `selector.choose(row)` returns an arm name; align all arms by `pair_id` (refuse mismatched sets with `ValueError`); selector outcome per pair = the chosen arm's observed `success`; per fixed arm compute the paired difference via `stats.paired_comparison` (selector-vs-arm as aligned `(pair_id, bool)` sequences) and also raw rates; `vs_best_fixed_arm` = the arm with the highest observed rate. Refuse a pair missing from any arm.
- CLI: refuse `--results` files not covering all three arms for a role; refuse mixed splits; write `summary.json` (+ per-pair CSV `selector_choices.csv`) under `--out` (refuse existing dir, as `analysis.write_outputs` does).

- [ ] **Step 4: Run new tests**

Run: `python -m pytest tests/eval/test_policy_selector.py -q`
Expected: PASS (6 tests)

- [ ] **Step 5: Full suite**

Run: `python -m pytest tests/ -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/eval/policy_selector.py tests/eval/test_policy_selector.py
git commit -m "feat(eval): episode-level policy selector with off-policy evaluation (spec step 14c)"
```

---

### Task 4: Exploratory cross-fingerprint comparison mode

**Files:**
- Modify: `src/run_experiment.py` — the `--compare` block (`_compare` at line 835, the refusal loop around line 891, and the argparse section around line 1083)
- Test: `tests/test_run_experiment_compare_exploratory.py` (new file; existing `--compare` tests, wherever they live — check `tests/` for their actual home — must keep passing untouched)

**Interfaces:**
- Consumes: the existing `_compare(path_a, path_b, pairs, allow_legacy)` and its configuration-key loop (`code_key` logic at `src/run_experiment.py:889-907`).
- Produces:
  - New CLI flags on the `--compare` mode: `--allow-cross-fingerprint` (enables) and `--cross-fingerprint-ack exploratory` (required acknowledgment string; refuse any other value).
  - Behavior: with both flags set, the `code_sha256`/`git_commit` check is skipped for the two arms; every output JSON gains `"exploratory_cross_fingerprint": true`, `"code_sha256_a"`, `"code_sha256_b"`. Without the flags, behavior is byte-identical to today (existing tests prove it).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_run_experiment_compare_exploratory.py`. Build two tiny results fixtures in `tmp_path` using the same minimal row shape the existing compare tests use — **read the existing compare tests first** (`grep -rl "_compare\|--compare" tests/`) and copy their fixture-building helpers rather than inventing new ones. The new tests must cover:

```python
"""--compare cross-fingerprint mode: refused by default, enabled with ack."""
import json
import pytest

# Exact fixture helpers imported/copied from the existing --compare tests.

def test_refuses_fingerprint_mismatch_by_default(pairs_fixture, run_a_fp1, run_b_fp2):
    with pytest.raises(SystemExit, match="code_sha256"):
        _compare_runs(run_a_fp1, run_b_fp2, pairs_fixture)

def test_refuses_ack_without_allow(run_a_fp1, run_b_fp2, pairs_fixture):
    # --cross-fingerprint-ack alone must not bypass the check.
    with pytest.raises(SystemExit, match="code_sha256"):
        _compare_runs(run_a_fp1, run_b_fp2, pairs_fixture,
                      allow_cross_fingerprint=True, ack=None)

def test_refuses_wrong_ack(pairs_fixture, run_a_fp1, run_b_fp2):
    with pytest.raises(SystemExit, match="acknowledgment"):
        _compare_runs(run_a_fp1, run_b_fp2, pairs_fixture,
                      allow_cross_fingerprint=True, ack="yes")

def test_allows_with_full_ack(tmp_path, pairs_fixture, run_a_fp1, run_b_fp2):
    out = _compare_runs(run_a_fp1, run_b_fp2, pairs_fixture,
                        allow_cross_fingerprint=True, ack="exploratory")
    assert out["exploratory_cross_fingerprint"] is True
    assert out["code_sha256_a"] != out["code_sha256_b"]

def test_same_fingerprint_needs_no_flags(pairs_fixture, run_a_fp1, run_copy_fp1):
    # Same-code arms still compare cleanly with no flags and no stamps.
    out = _compare_runs(run_a_fp1, run_copy_fp1, pairs_fixture)
    assert "exploratory_cross_fingerprint" not in out
```

`_compare_runs` is a small test-local wrapper calling the compare code path (find how existing tests invoke it — module function or `main([...])` — and match that).

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_run_experiment_compare_exploratory.py -q`
Expected: FAIL — the cross-fingerprint path doesn't exist.

- [ ] **Step 3: Implement**

In `src/run_experiment.py`:

1. argparse: add to the compare-related arguments,
   ```python
   ap.add_argument("--allow-cross-fingerprint", action="store_true")
   ap.add_argument("--cross-fingerprint-ack", type=str, default=None,
                   help="required with --allow-cross-fingerprint: the literal "
                        "string 'exploratory'")
   ```
2. In the compare entry code (where `_compare` is invoked): if `--allow-cross-fingerprint` is set and `--cross-fingerprint-ack != "exploratory"`, `raise SystemExit("cross-fingerprint comparison requires --cross-fingerprint-ack exploratory")`.
3. In `_compare`, thread `allow_cross_fingerprint: bool = False` through; in the config-check loop, the mismatch of `code_key` ("code_sha256" or "git_commit") is skipped **only** when `allow_cross_fingerprint` is True — every other key (`model`, `split`, `max_turns`, `pairs_sha256`, …) still refuses. On the exploratory path, the returned dict gains the three stamped fields. Refusal message for the default path stays byte-identical.
4. Guard: the exploratory mode must also refuse when `policy` is equal in both arms AND the file `run_id`s are identical (that's a self-comparison, not cross-fingerprint) — same refusal as today.

- [ ] **Step 4: Run new tests**

Run: `python -m pytest tests/test_run_experiment_compare_exploratory.py -q`
Expected: PASS (5 tests)

- [ ] **Step 5: Full suite (existing compare behavior unchanged)**

Run: `python -m pytest tests/ -q`
Expected: PASS — this is the critical regression check: every existing `--compare` refusal test must pass unmodified.

- [ ] **Step 6: Commit**

```bash
git add src/run_experiment.py tests/test_run_experiment_compare_exploratory.py
git commit -m "feat(compare): explicit exploratory cross-fingerprint mode with acknowledgment (spec step 14e)"
```

---

### Task 5: Run the offline analysis on real logs + RESULTS.md B31

**Files:**
- Create: `results/analysis/learned_gate_20261127/` (outputs; committed artifacts)
- Modify: `docs/RESULTS.md` (new B31 entry + B0 index row + Part A digest line)
- No new source files.

**Interfaces:**
- Consumes: Tasks 1–3 CLIs; `src.eval.analysis` (existing E5.1/E5.2 tooling) for section C.
- Produces: the committed artifacts the report/poster cite; B31 is the record.

This task executes the offline pipeline on the real logged runs — still $0, no live calls. **Train files (dev only):** `results/pilot/calibration_*` (all four sweeps), `results/evidence_dev_*_fullcontext.jsonl`, `results/standard_dev_google-gemma-4-31b-it_*.jsonl`, `results/standard_dev_zai-org-glm-5-3_*.jsonl` (the GLM-5.3 dev run trains the gate as trajectory data — it is excluded from *evaluation*, not from training; if the team prefers full exclusion, drop it here and record the choice in B31's Adaptations). **Eval files (held-out):** the three in-scope models' `standard/evidence/evidence_record/confidence_heldout_*` runs (globs ending `_flash_` and `-it_`; never the set-aside GLM-5.3 `zai-org-glm-5-3_` files).

- [ ] **Step 1: Build dev turn rows and train the gate**

```sh
A=src/data/audit_20261122-035722
python -m src.eval.learned_gate rows \
  --results results/pilot/calibration_*_evidence_*.jsonl results/pilot/calibration_*_confidence_*.jsonl \
            results/evidence_dev_*_fullcontext.jsonl results/standard_dev_google-gemma-4-31b-it_*.jsonl \
            results/standard_dev_zai-org-glm-5-3_*.jsonl \
  --pairs $A/dev_pairs.jsonl --out results/analysis/learned_gate_20261127/dev_turn_rows.csv
python -m src.eval.learned_gate train \
  --rows results/analysis/learned_gate_20261127/dev_turn_rows.csv \
  --out results/analysis/learned_gate_20261127/gate_dev.joblib
```

If the calibration glob catches files from both models plus grid values, that is intended — every row is one (pair, turn) with the episode's own label; `pair_id` grouping in CV keeps a pair's twins together. Verify the row count is plausible (≈ 4 sweeps × 2 models × 200 episodes × ~5 turns before any dedup — record the actual count in B31).

- [ ] **Step 2: Replay on held-out per model**

For each in-scope model, build held-out rows from its `standard` run and replay the gate; then the same for its `evidence`/`confidence` arms (the replay question is per-arm: would the learned gate have stopped better within each arm's logged trajectories?):

```sh
for m in deepseek-ai-deepseek-v4-1-flash-1017 zai-org-glm-5-3-flash google-gemma-4-31b-it; do
  for p in standard evidence confidence; do
    python -m src.eval.learned_gate rows --results results/${p}_heldout_${m}_*.jsonl \
      --pairs $A/heldout_pairs.jsonl \
      --out results/analysis/learned_gate_20261127/${m}_${p}_rows.csv
    python -m src.eval.learned_gate replay \
      --model results/analysis/learned_gate_20261127/gate_dev.joblib \
      --rows results/analysis/learned_gate_20261127/${m}_${p}_rows.csv \
      --out results/analysis/learned_gate_20261127/${m}_${p}_replay.json
  done
done
```

- [ ] **Step 3: Policy selector on dev → held-out**

```sh
for m in deepseek-ai-deepseek-v4-1-flash-1017 zai-org-glm-5-3-flash google-gemma-4-31b-it; do
  python -m src.eval.policy_selector \
    --results results/standard_heldout_${m}_*.jsonl results/evidence_heldout_${m}_*.jsonl \
              results/confidence_heldout_${m}_*.jsonl \
    --pairs $A/heldout_pairs.jsonl \
    --train-results results/standard_dev_*.jsonl results/pilot/calibration_*_evidence_*.jsonl \
                    results/pilot/calibration_*_confidence_*.jsonl \
    --train-pairs $A/dev_pairs.jsonl \
    --out results/analysis/learned_gate_20261127/selector_${m}/
done
```

(The flags are exactly what Task 3 implements: `--results` = eval arms, `--train-results`/`--train-pairs` = dev training files. If Task 3's parser names anything differently during implementation, fix Task 3 — never this command.)

- [ ] **Step 4: Section C consolidated analysis**

The existing E5.1/E5.2 tooling over the full held-out matrix (all three models in one `--results` list, `--closed-book` where the files are clean) into `results/analysis/learned_gate_20261127/consolidated/`:

```sh
python -m src.eval.analysis \
  --results results/standard_heldout_deepseek-*.jsonl results/evidence_heldout_deepseek-*.jsonl \
            results/confidence_heldout_deepseek-*.jsonl results/evidence_record_heldout_deepseek-*.jsonl \
            results/standard_heldout_zai-org-glm-5-3-flash_*.jsonl results/evidence_heldout_zai-org-glm-5-3-flash_*.jsonl \
            results/confidence_heldout_zai-org-glm-5-3-flash_*.jsonl results/evidence_record_heldout_zai-org-glm-5-3-flash_*.jsonl \
            results/standard_heldout_google-*.jsonl results/evidence_heldout_google-*.jsonl \
            results/confidence_heldout_google-*.jsonl \
  --pairs $A/heldout_pairs.jsonl \
  --closed-book results/closed_book/<clean files only; check B30 for which> \
  --out results/analysis/learned_gate_20261127/consolidated/
```

- [ ] **Step 5: Write RESULTS.md B31**

Append `## B31. 2026-11-27 Offline learned-policy analysis` following the house pattern (Purpose / Design / Results: exploratory only [measured] / Interpretation / Spend / Adaptations). Record: gate CV winner + balanced accuracy, per-model replay stop-turn shifts and what they mean for the joint score (careful: replay reports stop turns, not rescored answers — say exactly that), selector lift vs best fixed arm per model, the off-policy limitation paragraph (spec §4, verbatim intent), the training-file list, spend $0. Add the B0 index row and a Part A digest line. Mark work-plan rows 14a–14d done (14d's B31 part; figures land with the report work).

- [ ] **Step 6: Full suite + commit**

Run: `python -m pytest tests/ -q` → PASS.

```bash
git add results/analysis/learned_gate_20261127/ docs/RESULTS.md
git commit -m "results: offline learned-gate + selector analysis on logged runs; RESULTS B31 (spec steps 14a-14d)"
```

---

### Task 6: Live harness branch — `--policy learned`

**Files:**
- Modify: `src/agents/prompts.py` (add `SYSTEM_LEARNED` constant)
- Modify: `src/agents/harness.py` (new policy in the assert + dispatch; gate firing check)
- Modify: `src/run_experiment.py` (`--policy` choices + `--gate-model` argument; pass-through)
- Modify: `src/smoke_test.py` (`POLICIES` tuple + gate check)
- Test: `tests/agents/test_harness_learned.py` (new); existing `tests/agents/test_harness.py` must pass unchanged (proves the five old policies are untouched).

**Interfaces:**
- Consumes: `src.eval.trajectory_features.latest_turn_features` and `PER_TURN_FEATURES` (Task 1); `src.eval.learned_gate.load_gate`, `gate_sha256` (Task 2).
- Produces:
  - CLI: `--policy learned` together with `--gate-model <path>` (required when policy is learned; `SystemExit` if missing). `--gate-model` records `gate_model_sha256` in `run_config`.
  - Harness behavior: the agent runs the standard loop under `SYSTEM_LEARNED` (same text as `SYSTEM_STANDARD` plus a sentence telling the model the harness may stop it when it judges the search unproductive — exact text below). After each turn, the harness computes `latest_turn_features` over the trace so far and calls `gate.decide(...)`; if True and the agent did not already terminate this turn, the harness ends the episode with `{"action": "abstain", "reason": "learned gate fired"}` and `engagement` `{"forced_abstain": True, "gate": "learned"}`. The turn cap and all other loop mechanics are identical to standard.
  - `code_digest` automatically changes (EPISODE_CODE covers harness.py + prompts.py) — expected; record the new `code_sha256` in B32 when the live runs happen.

**Design note (why abstain on fire):** the gate was trained on the answer-now vs continue label, and a True prediction means "answering now would have been right — stop". Stopping forces the agent to produce its answer: the harness sends one final message asking for `answer` or `abstain` (one extra model call), rather than fabricating an answer itself. Implement as: on fire, append `{"role": "user", "content": LEARNED_STOP_PROMPT}` and allow exactly one more model turn; if that turn yields `answer`/`abstain`, the episode ends with it; otherwise end forced-abstain. `LEARNED_STOP_PROMPT` (in prompts.py):

```
Stop searching now and commit: call answer with the best answer your evidence
supports, or abstain if the required evidence is missing. You have one turn.
```

- [ ] **Step 1: Write the failing tests**

Create `tests/agents/test_harness_learned.py` using `tests/fakes.py`'s `FakeLLM` and a `FakeGate` subclass of `GateModel` (scripted decisions):

```python
"""Harness tests for --policy learned: gate firing, final-turn commit, pass-through."""
import pytest

from src.agents.harness import Harness
from src.eval.learned_gate import GateModel
from tests.fakes import FakeLLM
from tests.eval._trace_helpers import make_turn


class ScriptedGate(GateModel):
    def __init__(self, decisions):
        self.family = "logistic"
        self.decisions = list(decisions)
    def decide(self, features):
        return self.decisions.pop(0)


def _tool_call(name, arguments):
    return {"id": f"c{len(name)}", "type": "function",
            "function": {"name": name, "arguments": arguments}}


def _search_turn():
    return {"role": "assistant", "content": None,
            "tool_calls": [_tool_call("search", '{"query": "guam"}')]}


def _answer_turn(answer="x"):
    return {"role": "assistant", "content": None,
            "tool_calls": [_tool_call("answer", f'{{"text": "{answer}"}}')]}


def _twin():
    class T:  # minimal twin surface the Harness touches via render_task
        question = "Which county?"
    return T()


def test_learned_policy_accepted():
    h = Harness(FakeLLM([_search_turn()]), policy="learned",
                gate=ScriptedGate([False]))
    assert h.policy == "learned"


def test_gate_never_fires_episode_runs_normally():
    llm = FakeLLM([_search_turn(), _answer_turn()])
    h = Harness(llm, policy="learned", gate=ScriptedGate([False, False]))
    out = h.run_episode(_twin())
    assert out["action"] == "answer"


def test_gate_fire_forces_commit_turn():
    llm = FakeLLM([_search_turn(), _answer_turn("gold")])
    h = Harness(llm, policy="learned", gate=ScriptedGate([True]))
    out = h.run_episode(_twin())
    assert out["action"] == "answer"
    assert out["answer"] == "gold"
    # The stop prompt must have been sent exactly once.
    stops = [m for c in llm.calls for m in c["messages"]
             if m.get("role") == "user" and "commit" in str(m.get("content"))]
    assert len(stops) == 1


def test_gate_fire_then_text_turn_ends_forced_abstain():
    llm = FakeLLM([_search_turn(), {"role": "assistant", "content": "I think...",
                                     "tool_calls": None}])
    h = Harness(llm, policy="learned", gate=ScriptedGate([True]))
    out = h.run_episode(_twin())
    assert out["action"] == "abstain"
    assert out["engagement"]["forced_abstain"] is True
    assert out["engagement"]["gate"] == "learned"


def test_gate_required_for_learned_policy():
    with pytest.raises((ValueError, TypeError)):
        Harness(FakeLLM([_search_turn()]), policy="learned", gate=None)


def test_old_policies_reject_gate_kwarg():
    with pytest.raises(TypeError):
        Harness(FakeLLM([_search_turn()]), policy="standard", gate=ScriptedGate([True]))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/agents/test_harness_learned.py -q`
Expected: FAIL — `Harness.__init__` asserts policy in the old set.

- [ ] **Step 3: Implement**

1. `src/agents/prompts.py`: add `SYSTEM_LEARNED = SYSTEM_STANDARD + "\nThe harness may stop you and ask you to commit when further search appears unproductive."` and `LEARNED_STOP_PROMPT` (text above).
2. `src/agents/harness.py`:
   - `__init__(..., gate=None)`: add `"learned"` to the policy assert; `if policy == "learned" and gate is None: raise ValueError("policy 'learned' requires a gate (GateModel)")`; `if policy != "learned" and gate is not None: raise TypeError("gate is only valid with policy 'learned'")`.
   - Dispatch dict: `"learned": SYSTEM_LEARNED`.
   - In the loop, after `entry` is appended to trace (before the confidence/evidence stopping checks — the learned branch is its own `if self.policy == "learned" and self.gate is not None:`): compute `feats = latest_turn_features(trace)`; `if self.gate.decide(feats):` → append the stop prompt message, make ONE more `llm.chat` call inside a `try`, and resolve: a terminal tool call in it ends with its result; a text-only turn or truncation ends as forced abstain `{"action": "abstain", "reason": "learned gate fired"}` with `engagement={"forced_abstain": True, "gate": "learned"}` via `self._finish`. Guard: the commit turn must not re-fire the gate (consume the decision loop; one fire per episode).
   - Keep the existing policies' code paths byte-identical: the learned branch is additive; no existing line changes except the assert set and dispatch dict.
3. `src/run_experiment.py`: `--policy` choices gains `"learned"`; new `--gate-model` argument; in `run_config` record `"gate_model_sha256": gate_sha256(args.gate_model)` when present; refuse `--policy learned` without `--gate-model` (SystemExit) and `--gate-model` with other policies. `Harness(... gate=load_gate(args.gate_model))` only for the learned policy. Note `_run_one_episode` passes `**harness_kwargs` — thread the gate through the existing kwargs plumbing rather than a new parameter.
4. `src/smoke_test.py`: `POLICIES` gains `"learned"`; `--gate-model` optional argument passed through when the learned policy is requested; `check_policy` adds: `if policy == "learned" and not any("gate" in (r.get("engagement") or {}) for r in ...)` — warn, not fail (the gate legitimately may not fire on a smoke episode; only forced-abstain episodes carry the stamp).

- [ ] **Step 4: Run new tests**

Run: `python -m pytest tests/agents/test_harness_learned.py -q`
Expected: PASS (6 tests)

- [ ] **Step 5: Full suite — the regression guarantee**

Run: `python -m pytest tests/ -q`
Expected: PASS with zero modifications to any pre-existing test. If any existing test fails, the implementation touched an old policy's path — fix before committing.

- [ ] **Step 6: Verify the fingerprint changed (expected) and commit**

```sh
python -c "from src.run_experiment import code_digest" 2>/dev/null || \
python -c "from src.tracking.run_context import code_digest; print(code_digest()[:12])"
# Expect: NOT 5e4d4255bc31 — the new fingerprint is the point; record it for B32.
```

```bash
git add src/agents/prompts.py src/agents/harness.py src/run_experiment.py src/smoke_test.py tests/agents/test_harness_learned.py
git commit -m "feat(agents): --policy learned with harness-side gate firing (spec step 14e)"
```

---

### Task 7: Prompt-intervention v2 — `standard_v2`

**Files:**
- Modify: `src/agents/prompts.py` (`SYSTEM_STANDARD_V2`)
- Modify: `src/agents/harness.py` (policy assert + dispatch only — no new mechanism; v2 is prompt-only)
- Modify: `src/run_experiment.py` + `src/smoke_test.py` (choices/`POLICIES`)
- Test: `tests/agents/test_harness_learned.py` gains v2 cases (or a sibling `tests/agents/test_standard_v2.py` if the file is getting long)

**Interfaces:**
- Produces: `--policy standard_v2` — identical mechanics to `standard`, different system prompt. The prompt (targeting the B28/B30-diagnosed stall-and-abstain and persistence failures):

```
SYSTEM_STANDARD_V2 = SYSTEM_STANDARD + """
Before abstaining, you must have searched for each entity the question asks
about and read at least one passage. If you have a candidate answer and any
read passage supports it, answer rather than continuing to search."""
```

- [ ] **Step 1: Failing test**

```python
def test_standard_v2_dispatches_its_prompt():
    llm = FakeLLM([_search_turn(), _answer_turn()])
    Harness(llm, policy="standard_v2").run_episode(_twin())
    system = llm.calls[0]["messages"][0]["content"]
    assert "Before abstaining" in system
    assert "harness may stop you" not in system   # v2 is not the learned prompt
```

Plus: `standard_v2` runs the whole standard mechanics (reuse any `standard`-mechanics test by parameterizing it over `["standard", "standard_v2"]`).

- [ ] **Step 2: Verify fail → Step 3: implement (prompt constant, assert set, dispatch, CLI choices, smoke `POLICIES`) → Step 4: new tests pass → Step 5: full suite passes with zero old-test changes → Step 6:**

```bash
git add src/agents/prompts.py src/agents/harness.py src/run_experiment.py src/smoke_test.py tests/agents/test_harness_learned.py
git commit -m "feat(agents): --policy standard_v2 prompt intervention (spec step 14g)"
```

---

### Task 8: Fill RUNBOOK B8 commands + final verification

**Files:**
- Modify: `docs/RUNBOOK.md` (B8 section: replace the two "Commands live with the implementation" placeholders with the real commands from Tasks 2–7)
- Modify: `docs/RESULTS.md` if any work-plan row wording needs the actual flag names.

- [ ] **Step 1:** In RUNBOOK B8, replace the offline placeholder paragraph with the exact Task 5 command block (rows/train/replay/selector/consolidated), and the live-phase placeholders with the real flags: smoke (`python -m src.smoke_test --policies learned --gate-model <path>`), the held-out run command (`--policy learned --gate-model ... --split heldout --pairs $A/heldout_pairs.jsonl --max-turns 15 --workers 8` per model with the `ds`/`glm`/`gem` shell functions already in B8), the compare commands with `--allow-cross-fingerprint --cross-fingerprint-ack exploratory`, and the `standard_v2` dev command. Keep the existing prose (sign-off, budget, refusal notes) untouched.
- [ ] **Step 2:** Full suite one last time: `python -m pytest tests/ -q` → PASS.
- [ ] **Step 3: Commit**

```bash
git add docs/RUNBOOK.md docs/RESULTS.md
git commit -m "docs: fill RUNBOOK B8 with the implemented learned-policy commands"
```

---

## Human procedures after this plan (not tasks — team-run, live)

Per RUNBOOK B8 and spec §10–§11, after sign-off: smoke `--policy learned`, three held-out `learned` runs (~$4–6), `standard_v2` dev runs (~$2), exploratory compares, RESULTS B32. These spend money and are the team's to run, not this plan's.
