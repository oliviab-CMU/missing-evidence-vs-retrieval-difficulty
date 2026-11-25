"""src.eval.resume: validate a partial results file, then rewrite it safely."""
import json

import pytest

from src.eval.resume import (commit_resume, load_resume, resume_log_path,
                             superseded_path)

CFG = {"model": "m", "n": 2, "git_commit": "aaa", "code_sha256": "c1"}


def _row(pid, cond, status="ok", cfg=CFG):
    return {"pair_id": pid, "condition": cond, "status": status,
            "run_id": "run-1", "run_config": cfg}


def _write(path, rows, tail=""):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + tail)


def _load(path, expected=CFG):
    return load_resume(path, key=lambda r: (r["pair_id"], r["condition"]),
                       needs_retry=lambda r: r["status"] == "error",
                       expected_config=expected)


def test_keeps_finished_rows_and_marks_errors_for_rerun(tmp_path):
    f = tmp_path / "r.jsonl"
    _write(f, [_row("p1", "available"), _row("p1", "missing", "error")])
    state = _load(f)
    assert state.done_keys == {("p1", "available")}
    assert [r["condition"] for r in state.retry] == ["missing"]
    assert state.run_config == CFG and state.run_id == "run-1"
    # load_resume never writes.
    assert not superseded_path(f).exists() and not resume_log_path(f).exists()


def test_commit_moves_errors_aside_and_logs_session(tmp_path):
    f = tmp_path / "r.jsonl"
    _write(f, [_row("p1", "available"), _row("p1", "missing", "error")])
    commit_resume(_load(f), {"tracking_run_id": "t2"})
    kept = [json.loads(l) for l in f.read_text().splitlines()]
    assert [(r["pair_id"], r["condition"]) for r in kept] == [("p1", "available")]
    moved = [json.loads(l) for l in superseded_path(f).read_text().splitlines()]
    assert moved[0]["status"] == "error"  # raw error row preserved, not deleted
    log = json.loads(resume_log_path(f).read_text())
    assert log["sessions"][0]["rows_kept"] == 1
    assert log["sessions"][0]["rows_rerun"] == 1
    assert log["sessions"][0]["tracking_run_id"] == "t2"


def test_torn_last_line_is_dropped_and_archived(tmp_path):
    f = tmp_path / "r.jsonl"
    _write(f, [_row("p1", "available")], tail='{"pair_id": "p1", "cond')
    state = _load(f)
    assert state.torn is not None and len(state.kept) == 1
    commit_resume(state)
    assert len(f.read_text().splitlines()) == 1
    assert "torn_line" in superseded_path(f).read_text()


def test_corrupt_line_before_the_end_is_refused(tmp_path):
    f = tmp_path / "r.jsonl"
    f.write_text("not json\n" + json.dumps(_row("p1", "available")) + "\n")
    with pytest.raises(SystemExit, match="not the last line"):
        _load(f)


def test_config_mismatch_is_refused_and_names_the_key(tmp_path):
    f = tmp_path / "r.jsonl"
    _write(f, [_row("p1", "available")])
    with pytest.raises(SystemExit, match=r"n: file=2 now=5"):
        _load(f, dict(CFG, n=5))


def test_git_commit_alone_may_differ(tmp_path):
    f = tmp_path / "r.jsonl"
    _write(f, [_row("p1", "available")])
    state = _load(f, dict(CFG, git_commit="bbb"))
    # New rows reuse the recorded config verbatim, keeping one config per file.
    assert state.run_config["git_commit"] == "aaa"


def test_code_change_is_refused(tmp_path):
    f = tmp_path / "r.jsonl"
    _write(f, [_row("p1", "available")])
    with pytest.raises(SystemExit, match="code_sha256"):
        _load(f, dict(CFG, code_sha256="c2"))


@pytest.mark.parametrize("rows,match", [
    ([_row("p1", "available"), _row("p1", "available")], "duplicate"),
    ([_row("p1", "available"), _row("p1", "missing", cfg=dict(CFG, n=3))], "mixes"),
    ([_row("p1", "available", cfg=None)], "legacy"),
])
def test_unsafe_files_are_refused(tmp_path, rows, match):
    f = tmp_path / "r.jsonl"
    _write(f, rows)
    with pytest.raises(SystemExit, match=match):
        _load(f)


def test_missing_or_empty_file_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="not found"):
        _load(tmp_path / "nope.jsonl")
    (tmp_path / "e.jsonl").write_text("")
    with pytest.raises(SystemExit, match="no complete rows"):
        _load(tmp_path / "e.jsonl")
