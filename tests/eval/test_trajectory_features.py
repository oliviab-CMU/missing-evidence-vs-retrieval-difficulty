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
