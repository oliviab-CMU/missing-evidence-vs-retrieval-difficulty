"""Live learned abstain gate: load a twin-signal gate spec and score traces.

A gate spec is the offline-trained artifact from the step-14 twin-signal
analysis (RESULTS B32): `model_missing.json` (L2 logistic P(missing) over
pre-commit trajectory rows) plus the dev-chosen abstain threshold tau from
`abstain_policy.json`. The deployed object is the composite evaluated in
B32's Q4 replay: the logged arm (its own gate still active) plus learned
early abstention at the first pre-commit turn where P(missing) >= tau.

Offline and live share one scorer so the B32 replay is exactly reproducible:
score_trace uses src.eval.twin_signal.score over
src.eval.trajectory_features.turn_features rows, never a reimplementation.

Usage (live, via run_experiment --gate-model):
  the harness consults load_gate(spec_dir) once per episode set and calls
  gate.missing_probability(trace) after each non-terminal turn.

Refuses: missing keys, a model whose label is not "missing", a tau outside
(0, 1], or feature columns absent from PER_TURN_FEATURES.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from src.eval.trajectory_features import PER_TURN_FEATURES, turn_features
from src.eval import twin_signal


class GateSpecError(ValueError):
    """Refusal with an explanatory message."""


_REQUIRED_MODEL_KEYS = ("label", "features", "mean", "sd", "intercept", "coef")


@dataclass(frozen=True)
class AbstainGate:
    """The composite stopping rule: P(missing) >= tau fires a forced abstain."""

    tau: float
    features: tuple[str, ...]
    mean: tuple[float, ...]
    sd: tuple[float, ...]
    intercept: float
    coef: tuple[float, ...]
    spec_dir: str

    def missing_probability(self, trace: list[dict]) -> float:
        """P(missing) at the latest pre-commit row of a (possibly partial) trace.

        The harness calls this after appending a non-terminal turn; the trace
        so far is all pre-commit because the episode has not committed. The
        last row of turn_features(trace) is therefore the latest pre-commit
        feature row, identical to the offline rows Q4 replayed.
        """
        if not trace:
            raise GateSpecError("empty trace has no pre-commit row")
        rows = turn_features(trace)
        model = {"features": list(self.features),
                 "mean": list(self.mean), "sd": list(self.sd),
                 "intercept": self.intercept,
                 "coef": dict(zip(self.features, self.coef))}
        return float(twin_signal.score(model, [{"features": rows[-1]}])[0])

    def should_abstain(self, trace: list[dict]) -> bool:
        return self.missing_probability(trace) >= self.tau


def load_gate(spec_dir: str | Path) -> AbstainGate:
    """Load model_missing.json + tau from a twin_signal cell directory."""
    spec_dir = Path(spec_dir)
    model_path = spec_dir / "model_missing.json"
    policy_path = spec_dir / "abstain_policy.json"
    for path in (model_path, policy_path):
        if not path.is_file():
            raise GateSpecError(f"gate spec missing {path.name}: {path}")
    model = json.loads(model_path.read_text(encoding="utf-8"))
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    for key in _REQUIRED_MODEL_KEYS:
        if model.get(key) is None:
            raise GateSpecError(f"model_missing.json lacks {key!r}")
    if model["label"] != "missing":
        raise GateSpecError(
            f"gate must score P(missing); got label {model['label']!r}")
    features = tuple(model["features"])
    unknown = set(features) - set(PER_TURN_FEATURES)
    if unknown:
        raise GateSpecError(f"unknown feature columns: {sorted(unknown)}")
    mean, sd = model["mean"], model["sd"]
    if not isinstance(mean, list) or not isinstance(sd, list) or \
            len(mean) != len(features) or len(sd) != len(features):
        raise GateSpecError("mean/sd must be lists matching the features")
    if set(model["coef"]) != set(features):
        raise GateSpecError("coef keys do not match features")
    if not isinstance(model["intercept"], (int, float)):
        raise GateSpecError("intercept must be numeric")
    tau = policy.get("tau")
    if tau is None:
        raise GateSpecError(
            "abstain_policy.json chose tau=None (never fire) on dev; "
            "there is no gate to deploy for this cell")
    if not isinstance(tau, (int, float)) or not 0 < tau <= 1:
        raise GateSpecError(f"tau must lie in (0, 1]; got {tau!r}")
    try:
        coef_vals = tuple(float(model["coef"][f]) for f in features)
        mean_vals = tuple(float(v) for v in mean)
        sd_vals = tuple(float(v) for v in sd)
    except (TypeError, ValueError) as exc:
        raise GateSpecError(f"non-numeric model field: {exc}") from exc
    return AbstainGate(
        tau=float(tau), features=features,
        mean=mean_vals,
        sd=sd_vals,
        intercept=float(model["intercept"]),
        coef=coef_vals,
        spec_dir=str(spec_dir))
