import json

import pytest

from src.eval import failure_mode as fm
from tests.eval.test_analysis import mk_pair, res, write_pairs, write_run


@pytest.fixture
def pairs():
    return [mk_pair(i) for i in range(1, 6)]


def outcomes(pairs, missing_results):
    """pid -> (available, missing); available twins always answered correctly."""
    return {p.pair_id: (res("answer", "north", support=True), m)
            for p, m in zip(pairs, missing_results)}


def test_predict_rule_and_tie():
    assert fm.predict(5, 2) == "evidence"
    assert fm.predict(2, 5) == "confidence"
    assert fm.predict(3, 3) is None
    assert fm.predict(0, 0) is None


def test_diagnose_counts_missing_twins_only_and_predicts_evidence(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    missing = [res("answer", "x"), res("answer", "y"), res("exhausted"), res("abstain"),
               res("abstain")]
    run = write_run(tmp_path, "std", pairs, outcomes(pairs, missing))
    out = fm.diagnose([run], [pp])
    r = out["runs"][0]
    assert r["n_missing"] == 5
    assert (r["unsupported_answer"], r["exhausted"]) == (2, 1)
    assert r["missing_counts"]["correct_abstention"] == 2
    assert r["predicted_better_gate"] == "evidence"
    assert r["unsupported_share"] == pytest.approx(0.4)


def test_diagnose_predicts_confidence_when_turn_cap_dominates(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    missing = [res("exhausted"), res("exhausted"), res("answer", "x"), res("abstain"),
               res("abstain")]
    run = write_run(tmp_path, "std", pairs, outcomes(pairs, missing))
    assert fm.diagnose([run], [pp])["runs"][0]["predicted_better_gate"] == "confidence"


def test_diagnose_tie_makes_no_prediction(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    missing = [res("exhausted"), res("answer", "x")] + [res("abstain")] * 3
    run = write_run(tmp_path, "std", pairs, outcomes(pairs, missing))
    assert fm.diagnose([run], [pp])["runs"][0]["predicted_better_gate"] is None


def test_available_twin_failures_do_not_enter_the_rule(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    # every available twin runs out of turns; every missing twin abstains
    oc = {p.pair_id: (res("exhausted"), res("abstain")) for p in pairs}
    run = write_run(tmp_path, "std", pairs, oc)
    r = fm.diagnose([run], [pp])["runs"][0]
    assert (r["unsupported_answer"], r["exhausted"]) == (0, 0)
    assert r["predicted_better_gate"] is None


def test_diagnose_refuses_non_standard_policy(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "ev", pairs, policy="evidence")
    with pytest.raises(fm.FailureModeError, match="standard runs only"):
        fm.diagnose([run], [pp])


def test_diagnose_refuses_two_standard_runs_for_one_model(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    a = write_run(tmp_path, "s1", pairs)
    b = write_run(tmp_path, "s2", pairs, config={"seed": 1})
    with pytest.raises(fm.FailureModeError, match="never pool"):
        fm.diagnose([a, b], [pp])


@pytest.mark.parametrize("predicted,rd,p,expected", [
    ("evidence", 0.08, 0.001, "confirmed"),
    ("evidence", 0.02, 0.40, "directional"),
    ("evidence", -0.08, 0.001, "contradicted"),
    ("evidence", -0.01, 0.70, "null"),
    ("evidence", 0.0, 1.0, "null"),
    ("confidence", -0.10, 0.0005, "confirmed"),
    ("confidence", -0.02, 0.30, "directional"),
    ("confidence", 0.09, 0.01, "contradicted"),
    ("confidence", 0.0, 1.0, "null"),
    (None, 0.2, 0.0001, "no_prediction"),
])
def test_classify_verdict(predicted, rd, p, expected):
    assert fm.classify_verdict(predicted, rd, p) == expected


def compare_json(tmp_path, *, a="evidence", b="confidence", model="model-a", code="code1",
                 rd=0.08, p=0.001, name="cmp.json"):
    block = {"risk_difference": rd, "risk_difference_ci": [rd - 0.04, rd + 0.04],
             "mcnemar_midp_p": p}
    data = {"provenance": {"a": {"policy": a, "model": model, "code_sha256": code},
                           "b": {"policy": b, "model": model, "code_sha256": code}},
            "paired": {"lenient": {"both_decisions": block},
                       "strict": {"both_decisions": dict(block, risk_difference=rd / 2,
                                                         mcnemar_midp_p=0.2)}}}
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


PRED = {"model": "model-a", "code_sha256": "code1", "predicted_better_gate": "evidence"}


def test_verdict_for_scores_lenient_primary_and_strict_secondary(tmp_path):
    out = fm.verdict_for(PRED, compare_json(tmp_path))
    assert out["verdict"] == "confirmed"
    assert out["rd_evidence_minus_confidence"] == 0.08
    assert out["strict"]["verdict"] == "directional"


def test_verdict_refuses_wrong_arm_order(tmp_path):
    with pytest.raises(fm.FailureModeError, match="A=evidence, B=confidence"):
        fm.verdict_for(PRED, compare_json(tmp_path, a="confidence", b="evidence"))


def test_verdict_refuses_comparison_against_standard(tmp_path):
    with pytest.raises(fm.FailureModeError, match="A=evidence, B=confidence"):
        fm.verdict_for(PRED, compare_json(tmp_path, b="standard"))


def test_verdict_refuses_model_mismatch(tmp_path):
    with pytest.raises(fm.FailureModeError, match="does not match"):
        fm.verdict_for(PRED, compare_json(tmp_path, model="model-b"))


def test_verdict_refuses_code_mismatch(tmp_path):
    with pytest.raises(fm.FailureModeError, match="code_sha256"):
        fm.verdict_for(PRED, compare_json(tmp_path, code="code2"))


def test_verdict_refuses_model_without_diagnosis(tmp_path):
    diag = tmp_path / "diag.json"
    diag.write_text(json.dumps({"runs": [PRED]}), encoding="utf-8")
    with pytest.raises(fm.FailureModeError, match="no diagnosis"):
        fm.verdict(diag, [("model-z", str(compare_json(tmp_path)))])


def test_cli_end_to_end_and_refuses_existing_out(tmp_path, pairs, capsys):
    pp = write_pairs(tmp_path, pairs)
    missing = [res("answer", "x"), res("answer", "y")] + [res("abstain")] * 3
    run = write_run(tmp_path, "std", pairs, outcomes(pairs, missing))
    diag = tmp_path / "diag.json"
    assert fm.main(["diagnose", "--results", str(run), "--pairs", str(pp),
                    "--out", str(diag)]) == 0
    assert json.loads(diag.read_text())["runs"][0]["predicted_better_gate"] == "evidence"
    cmp = compare_json(tmp_path)
    ver = tmp_path / "ver.json"
    assert fm.main(["verdict", "--diagnosis", str(diag), "--compare", f"model-a={cmp}",
                    "--out", str(ver)]) == 0
    assert json.loads(ver.read_text())["verdicts"][0]["verdict"] == "confirmed"
    with pytest.raises(SystemExit, match="exists"):
        fm.main(["diagnose", "--results", str(run), "--pairs", str(pp), "--out", str(diag)])


def test_cli_model_ids_with_slashes_parse(tmp_path):
    assert fm._parse_compare("google/gemma-4-31B-it=results/x.json") == (
        "google/gemma-4-31B-it", "results/x.json")
