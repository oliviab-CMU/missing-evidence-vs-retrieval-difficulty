import json
import random
from types import SimpleNamespace
from src.eval.rescore import (direction_changes, main, rescore, trial_gold_pairs,
                              _gold_pair)
from src.pairs.schema import to_jsonl
from tests.eval.test_metrics import pair as make_pair


def _row(pid, condition, action, answer=None, **result):
    return {"pair_id": pid, "condition": condition, "policy": "evidence",
            "model": "org/m", "run_config": {"max_turns": 15, "max_tokens": 1024},
            "result": dict({"action": action, "answer": answer, "reason": None,
                            "turns": 3, "trace": []}, **result)}


def _write(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_trial_gold_follows_build_candidates_shuffle_rule():
    examples = [SimpleNamespace(answer=f"a{i}", answer_aliases=[f"alias{i}"])
                for i in range(30)]
    pool = list(examples)
    random.Random(0).shuffle(pool)
    gold = trial_gold_pairs(["p0000", "p0007"], examples=examples, seed=0)
    assert gold["p0007"].available.answer == pool[7].answer
    assert gold["p0000"].missing.answer_aliases == pool[0].answer_aliases


def test_direction_changes_counts_only_underspecified_predictions():
    pairs = {"p1": _gold_pair("p1", "Covington, Georgia", []),
             "p2": _gold_pair("p2", "Covington", [])}
    rows = [_row("p1", "available", "answer", "Covington"),        # flips
            _row("p2", "available", "answer", "Covington, Georgia"),  # gold in pred
            _row("p1", "missing", "answer", "Covington")]           # not counted
    d = direction_changes(rows, pairs)
    assert d["answered_available"] == 2 and d["changed"] == 1
    assert d["episodes"][0]["pair_id"] == "p1"


def test_rescore_reports_cells_truncation_forced_and_pooled_engagement(tmp_path):
    p = make_pair()
    legacy_trunc = "completion truncated (finish_reason='length') on 2 attempts"
    _write(tmp_path / "a.jsonl", [
        _row("p001", "available", "abstain", engagement={"forced_abstain": True,
                                                        "successful_relations": 1}),
        _row("p001", "missing", "error", reason=legacy_trunc,
             engagement={"forced_abstain": False, "successful_relations": 0})])
    report = rescore([tmp_path / "a.jsonl"], {"p001": p})
    cell = report["cells"][0]
    s = cell["summary"]
    assert s["selective"]["forced_abstain"]["k"] == 1
    assert s["by_condition"]["missing"]["status_counts"]["truncated"] == 1
    assert s["both_decisions_rate"] == 0.0
    assert report["pooled_engagement"]["all_cells"]["relation_engaged"]["k"] == 1
    assert report["pooled_engagement"]["all_cells"]["relation_engaged"]["n"] == 2


def test_cli_with_pairs_file_prints_markdown(tmp_path, capsys):
    p = make_pair()
    (tmp_path / "pairs.jsonl").write_text(to_jsonl(p) + "\n", encoding="utf-8")
    _write(tmp_path / "a.jsonl", [_row("p001", "available", "answer", "north, Norway"),
                                  _row("p001", "missing", "abstain")])
    assert main([str(tmp_path / "a.jsonl"), "--pairs", str(tmp_path / "pairs.jsonl")]) == 0
    out = capsys.readouterr().out
    # Lenient primary 1.00, strict 0.00 for the wordy-but-right answer.
    assert "| evidence (15) | m | 1.00 | 0.00 |" in out
    assert "Lenient direction: 0 of 1" in out
