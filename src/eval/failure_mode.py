"""Pre-registered failure-mode prediction rule (offline, $0; amendment 2026-11-26).

    python -m src.eval.failure_mode diagnose --results <standard dev run(s)> --pairs <pairs>
        [--out results/failure_mode/diagnose_<ts>.json]
    python -m src.eval.failure_mode verdict --diagnosis <diagnose output> \
        --compare <model>: <evidence_vs_confidence compare json> [...]
        [--out results/failure_mode/verdict_<ts>.json]

``diagnose`` reads a STANDARD-policy run and counts the missing-twin outcomes using
``metrics.classify_episode``, the same scoring as everywhere else. The rule:

- ``unsupported_answer`` > ``exhausted``  ->  predict **evidence** beats confidence
- ``exhausted`` > ``unsupported_answer``  ->  predict **confidence** beats evidence
- equal                                   ->  no directional prediction

Truncated and correct-abstention outcomes do not enter the rule. Only standard
runs are accepted: the rule is a property of the ungated agent.

``verdict`` scores each prediction against a saved ``--compare`` whose A arm is
``evidence`` and B arm is ``confidence`` on the same model (held-out). The primary
outcome is the lenient joint both-decisions risk difference RD = evidence − confidence:

- ``confirmed``: RD has the predicted sign and mid-p McNemar p < 0.05
- ``directional``: predicted sign, p >= 0.05
- ``contradicted``: opposite sign and p < 0.05
- ``null``: opposite sign or RD = 0, p >= 0.05
- ``no_prediction``: the diagnosis made none

Existing ``--out`` paths are refused.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from src.eval.analysis import AnalysisError, load_pair_files, load_run
from src.eval.metrics import classify_episode

ALPHA = 0.05
OUTCOME = "both_decisions"
PRIMARY = "lenient"


class FailureModeError(ValueError):
    """An input the rule refuses; the message says why."""


def predict(unsupported: int, exhausted: int) -> str | None:
    if unsupported > exhausted:
        return "evidence"
    if exhausted > unsupported:
        return "confidence"
    return None


def diagnose_run(path, pairs) -> dict:
    run = load_run(path, pairs)
    if run.policy != "standard":
        raise FailureModeError(f"{path}: policy is {run.policy!r}; the rule is defined on "
                               f"standard runs only")
    by_id = {p.pair_id: p for p in pairs}
    counts = Counter()
    for rec in run.records:
        if rec["condition"] != "missing":
            continue
        counts[classify_episode(by_id[rec["pair_id"]], "missing", rec["result"]).category] += 1
    n = sum(counts.values())
    unsupported, exhausted = counts["unsupported_answer"], counts["exhausted"]
    return {"file": str(path), "file_sha256": run.file_sha256, "run_id": run.run_id,
            "model": run.model, "split": run.split, "max_turns": run.max_turns,
            "code_sha256": run.config.get("code_sha256"),
            "pairs_sha256": run.config.get("pairs_sha256"),
            "n_missing": n, "missing_counts": dict(sorted(counts.items())),
            "unsupported_answer": unsupported, "exhausted": exhausted,
            "unsupported_share": unsupported / n if n else None,
            "exhausted_share": exhausted / n if n else None,
            "predicted_better_gate": predict(unsupported, exhausted)}


def diagnose(paths, pair_paths) -> dict:
    pairs = load_pair_files(pair_paths)
    runs = [diagnose_run(p, pairs) for p in paths]
    models = [r["model"] for r in runs]
    dupes = sorted({m for m in models if models.count(m) > 1})
    if dupes:
        raise FailureModeError(f"more than one standard run for {dupes}; diagnose each "
                               f"run separately, never pool")
    return {"rule": "unsupported_answer > exhausted -> evidence; exhausted > "
                    "unsupported_answer -> confidence; tie -> none (missing twins, standard)",
            "pair_files": [str(p) for p in pair_paths], "runs": runs}


def classify_verdict(predicted: str | None, rd: float, p: float) -> str:
    if predicted is None:
        return "no_prediction"
    # RD is evidence minus confidence: a positive RD favours evidence.
    sign_ok = rd > 0 if predicted == "evidence" else rd < 0
    if sign_ok:
        return "confirmed" if p < ALPHA else "directional"
    return "contradicted" if (rd != 0 and p < ALPHA) else "null"


def verdict_for(prediction: dict, compare_path) -> dict:
    data = json.loads(Path(compare_path).read_text(encoding="utf-8"))
    if "paired" not in data or "provenance" not in data:
        raise FailureModeError(f"{compare_path}: not a --compare output with paired "
                               f"inference")
    a, b = data["provenance"]["a"], data["provenance"]["b"]
    if (a.get("policy"), b.get("policy")) != ("evidence", "confidence"):
        raise FailureModeError(f"{compare_path}: arms are {a.get('policy')!r} vs "
                               f"{b.get('policy')!r}; the test needs A=evidence, "
                               f"B=confidence")
    if a.get("model") != prediction["model"]:
        raise FailureModeError(f"{compare_path}: model {a.get('model')!r} does not match "
                               f"the diagnosis model {prediction['model']!r}")
    if a.get("code_sha256") != prediction.get("code_sha256"):
        raise FailureModeError(f"{compare_path}: code_sha256 differs from the diagnosis "
                               f"run; the prediction and test must share agent code")
    block = data["paired"][PRIMARY][OUTCOME]
    rd, p = block["risk_difference"], block["mcnemar_midp_p"]
    strict = data["paired"]["strict"][OUTCOME]
    return {"model": prediction["model"], "compare_file": str(compare_path),
            "predicted_better_gate": prediction["predicted_better_gate"],
            "rd_evidence_minus_confidence": rd,
            "rd_ci": block["risk_difference_ci"], "mcnemar_midp_p": p,
            "verdict": classify_verdict(prediction["predicted_better_gate"], rd, p),
            "strict": {"rd": strict["risk_difference"],
                       "mcnemar_midp_p": strict["mcnemar_midp_p"],
                       "verdict": classify_verdict(prediction["predicted_better_gate"],
                                                   strict["risk_difference"],
                                                   strict["mcnemar_midp_p"])}}


def verdict(diagnosis_path, compares: list[tuple[str, str]]) -> dict:
    diag = json.loads(Path(diagnosis_path).read_text(encoding="utf-8"))
    by_model = {r["model"]: r for r in diag["runs"]}
    results = []
    for model, path in compares:
        if model not in by_model:
            raise FailureModeError(f"no diagnosis for model {model!r} in {diagnosis_path}")
        results.append(verdict_for(by_model[model], path))
    return {"diagnosis_file": str(diagnosis_path), "alpha": ALPHA,
            "primary": "lenient joint both-decisions, mid-p McNemar, per model "
                       "(one pre-registered test per model, not Holm-pooled)",
            "verdicts": results}


def _write(obj: dict, out: str | None, stem: str) -> Path:
    path = Path(out) if out else Path("results/failure_mode") / (
        f"{stem}_{datetime.now().strftime('%Y%m%d-%H%M%S')}.json")
    if path.exists():
        raise SystemExit(f"refused: {path} exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    return path


def _parse_compare(spec: str) -> tuple[str, str]:
    model, sep, path = spec.rpartition("=")
    if not sep or not model or not path:
        raise argparse.ArgumentTypeError(f"expected MODEL=PATH, got {spec!r}")
    return model, path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diagnose")
    d.add_argument("--results", nargs="+", required=True)
    d.add_argument("--pairs", nargs="+", required=True)
    d.add_argument("--out")
    v = sub.add_parser("verdict")
    v.add_argument("--diagnosis", required=True)
    v.add_argument("--compare", nargs="+", required=True, type=_parse_compare,
                   metavar="MODEL=PATH")
    v.add_argument("--out")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "diagnose":
            obj = diagnose(args.results, args.pairs)
            path = _write(obj, args.out, "diagnose")
            for r in obj["runs"]:
                print(f"{r['model']}: unsupported_answer {r['unsupported_answer']} vs "
                      f"exhausted {r['exhausted']} (n={r['n_missing']}) -> predict "
                      f"{r['predicted_better_gate']}")
        else:
            obj = verdict(args.diagnosis, args.compare)
            path = _write(obj, args.out, "verdict")
            for r in obj["verdicts"]:
                print(f"{r['model']}: predicted {r['predicted_better_gate']}, RD "
                      f"{r['rd_evidence_minus_confidence']:+.3f} p={r['mcnemar_midp_p']:.3g}"
                      f" -> {r['verdict']}")
    except (AnalysisError, FailureModeError) as exc:
        raise SystemExit(f"failure_mode refused: {exc}")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
