import json
import pytest
from src.eval.contrasts import ContrastError, holm_contrasts, main
from src.eval.stats import holm


def _block(midp, exact=None, rd=0.1):
    return {"n_pairs": 100, "mcnemar_midp_p": midp, "mcnemar_exact_p": exact or midp,
            "risk_difference": rd, "risk_difference_ci": [rd - 0.1, rd + 0.1],
            "table": {"a_success_b_success": 50, "a_success_b_failure": 20,
                      "a_failure_b_success": 10, "a_failure_b_failure": 20}}


def _compare_file(tmp_path, policy, midp, strict_midp=0.5, model="m1", pairs="P",
                  code="C", baseline="standard"):
    prov = lambda pol: {"policy": pol, "model": model, "pairs_sha256": pairs,
                        "code_sha256": code}
    data = {"legacy_descriptive": False, "primary_metric": "lenient",
            "provenance": {"a": prov(policy), "b": prov(baseline)},
            "paired": {"lenient": {"both_decisions": _block(midp)},
                       "strict": {"both_decisions": _block(strict_midp)}}}
    path = tmp_path / f"{policy}_{model}_vs_{baseline}.json"
    path.write_text(json.dumps(data))
    return path


def test_holm_within_one_family_on_primary_midp_and_separately_on_strict(tmp_path):
    paths = [_compare_file(tmp_path, p, m, s) for p, m, s in
             [("confidence", 0.01, 0.2), ("evidence", 0.04, 0.03),
              ("evidence_record", 0.03, 0.5), ("scratchpad", 0.5, 0.01)]]
    report = holm_contrasts(paths)
    fam = report["families"][0]
    assert fam["m"] == 4 and fam["shared"]["model"] == "m1"
    got = [c["primary"]["mcnemar_midp_p_holm"] for c in fam["contrasts"]]
    assert got == holm([0.01, 0.04, 0.03, 0.5])
    got_strict = [c["secondary"]["mcnemar_midp_p_holm"] for c in fam["contrasts"]]
    assert got_strict == holm([0.2, 0.03, 0.5, 0.01])


@pytest.mark.parametrize("field,value,needle", [("model", "m2", "model"),
                                                 ("pairs", "Q", "pairs_sha256"),
                                                 ("code", "D", "code_sha256")])
def test_refuses_to_pool_across_models_pair_sets_or_code(tmp_path, field, value, needle):
    a = _compare_file(tmp_path, "confidence", 0.01)
    b = _compare_file(tmp_path, "evidence", 0.02, **{field: value})
    with pytest.raises(ContrastError, match=needle):
        holm_contrasts([a, b])
    # Explicitly separate families are allowed: no adjustment (m = 1 each).
    report = holm_contrasts([a, b], family="per-contrast")
    assert [f["m"] for f in report["families"]] == [1, 1]
    assert report["families"][1]["contrasts"][0]["primary"]["mcnemar_midp_p_holm"] == 0.02


def test_refuses_wrong_baseline_repeated_policy_and_old_outputs(tmp_path):
    a = _compare_file(tmp_path, "confidence", 0.01)
    with pytest.raises(ContrastError, match="baseline"):
        holm_contrasts([a, _compare_file(tmp_path, "evidence", 0.02, baseline="scratchpad")])
    dup = tmp_path / "dup.json"
    dup.write_text(a.read_text())
    with pytest.raises(ContrastError, match="repeated"):
        holm_contrasts([a, dup])
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"joint_cross_policy": {}}))
    with pytest.raises(ContrastError, match="paired inference"):
        holm_contrasts([old])


def test_cli_writes_default_output_and_refuses_overwrite(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    paths = [str(_compare_file(tmp_path, p, m)) for p, m in
             [("confidence", 0.01), ("evidence", 0.04)]]
    assert main(paths + ["--out", "results/contrasts/holm_test.json"]) == 0
    saved = json.loads((tmp_path / "results/contrasts/holm_test.json").read_text())
    assert saved["family_mode"] == "single" and saved["baseline"] == "standard"
    assert "confidence vs standard" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        main(paths + ["--out", "results/contrasts/holm_test.json"])
    with pytest.raises(SystemExit, match="contrasts: "):
        main([paths[0], str(_compare_file(tmp_path, "scratchpad", 0.2, model="m9"))])
