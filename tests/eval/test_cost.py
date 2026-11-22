"""Run spend from episode rows (2026-11-21: summing the running total overstated
the trial-pair pilot ~25x). Offline only."""
import json
from src.eval.cost import run_cost, file_cost, main


def test_new_rows_sum_their_own_episode_cost():
    rows = [{"episode_cost_usd": 0.01, "total_cost_usd": 0.01},
            {"episode_cost_usd": 0.02, "total_cost_usd": 0.03},
            {"episode_cost_usd": 0.03, "total_cost_usd": 0.06}]
    c = run_cost(rows)
    assert c["method"] == "sum_of_episode_cost" and abs(c["cost_usd"] - 0.06) < 1e-12
    # The trap: summing the running total gives 0.10 for a run that cost 0.06.
    assert abs(sum(r["total_cost_usd"] for r in rows) - 0.10) < 1e-12


def test_legacy_rows_use_the_final_running_total_not_its_sum():
    rows = [{"total_cost_usd": t} for t in (0.01, 0.03, 0.06)]
    c = run_cost(rows)
    assert c["method"] == "legacy_final_running_total" and c["cost_usd"] == 0.06


def test_empty_and_cli(tmp_path, capsys):
    assert run_cost([])["cost_usd"] == 0.0
    f = tmp_path / "run.jsonl"
    f.write_text("\n".join(json.dumps({"episode_cost_usd": 0.5, "total_cost_usd": x})
                           for x in (0.5, 1.0)) + "\n", encoding="utf-8")
    assert file_cost(f)["cost_usd"] == 1.0
    assert main([str(f)]) == 0
    assert "$  1.0000  total over 1 file(s)" in capsys.readouterr().out
