import json
from src.eval.render_trace import main, render_row
from tests.pairs.test_freeze import toy_pair


def _row(condition="missing"):
    return {"pair_id": "p1", "condition": condition, "policy": "evidence", "result": {
        "action": "abstain", "reason": "no paragraph names the namesake", "turns": 2,
        "tool_call_count": 3,
        "retrieval": {"read_ids": [0], "present_support_read": [0], "all_present_support_read": True},
        "engagement": {"successful_relations": 1},
        "trace": [
            {"turn": 1, "tokens_in": 100, "tokens_out": 20, "cost_usd": 0.001,
             "assistant_message": {"content": "Let me search."},
             "tool_events": [
                 {"call": {"function": {"name": "search", "arguments": json.dumps({"query": "Nissedal"})}},
                  "status": "ok", "result": [[0, "Nissedal", "snippet"]]},
                 {"call": {"function": {"name": "read", "arguments": {"idx": 0}}},
                  "status": "ok", "result": "[0] Nissedal\nNissedal is a valley in Norway."}],
             "record_snapshot": {"relations": {"1": {}}, "linked_passages": [[1, 0]], "unresolved": [2]},
             "reminded": False},
            {"turn": 2, "tokens_in": 120, "tokens_out": 5, "cost_usd": 0.001,
             "assistant_message": {}, "tool_events": [
                 {"call": {"function": {"name": "abstain", "arguments": "{\"reason\": \"x\"}"}},
                  "status": "terminal"}], "reminded": False}]}}


def test_render_row_shows_actions_and_evaluator_annotations():
    text = render_row(_row(), toy_pair("p1"))
    assert "search(query='Nissedal')" in text and "[0] Nissedal" in text
    assert "read(idx=0)" in text and "[TERMINAL]" in text
    assert "[evaluator only] gold='north'" in text
    assert "REPLACED by distractor" in text
    assert "scored correct_abstention" in text
    assert "unresolved=[2]" in text
    assert text.endswith("FINAL: abstain — no paragraph names the namesake")


def test_render_row_without_pairs_and_malformed_arguments():
    row = _row("available")
    row["result"]["trace"][0]["tool_events"][0]["call"]["function"]["arguments"] = "{oops"
    text = render_row(row)
    assert "unparseable arguments" in text and "[evaluator only]" not in text


def test_cli_filters_by_condition(tmp_path, capsys):
    path = tmp_path / "e.jsonl"
    path.write_text(json.dumps(_row("available")) + "\n" + json.dumps(_row("missing")) + "\n")
    assert main([str(path), "--condition", "missing"]) == 0
    out = capsys.readouterr().out
    assert "| missing |" in out and "| available |" not in out


def test_annotated_search_result_renders_hits_and_note():
    from src.eval.render_trace import _result_text
    text = _result_text("search", {"results": [[0, "Nissedal", "snip"]], "note": "repeat"}, 200)
    assert "[0] Nissedal" in text and "repeat" in text


def test_render_row_shows_primary_strict_support_and_forced_stop():
    row = _row("available")
    row["result"]["engagement"] = {"forced_abstain": True}
    text = render_row(row, toy_pair("p1"))
    assert "scored forced_abstention" in text
    assert "status=incorrect" in text and "[lenient, primary]" in text
    assert "strict=False" in text and "support_read=True" in text
    assert "forced_stop" in text
