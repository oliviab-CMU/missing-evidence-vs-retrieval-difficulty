import json
from src.env.evidence_record import EvidenceRecord


def test_note_link_resolve_flow():
    r = EvidenceRecord()
    r.note_relation(1, "where Nissedal is located")
    assert r.link_passage(1, 0) is True
    assert r.link_passage(99, 0) is False        # unknown relation
    assert r.unresolved == set()                  # resolved by the link
    r.note_relation(2, "what that country is named after")
    assert r.unresolved == {2}
    r.flag_unresolved(2)
    assert r.unresolved == {2}


def test_should_abstain_requires_stale_unresolved():
    r = EvidenceRecord()
    r.note_relation(1, "r1")
    # No tool calls ever occurred (last_activity_turn stays 0): by turn 5 this is
    # stalled (>= patience) with unresolved evidence, so abstention is warranted.
    assert r.should_abstain(turn=5, last_activity_turn=0) is True
    r.link_passage(1, 0)
    r.mark_progress(2)                            # harness records progress at the link
    r.note_relation(2, "r2")
    assert r.should_abstain(turn=3, last_activity_turn=2) is False  # acted at turn 2
    assert r.should_abstain(turn=4, last_activity_turn=2) is True   # 2 turns stalled


def test_should_abstain_respects_patience_and_unresolved():
    r = EvidenceRecord()
    assert r.should_abstain(turn=5, last_activity_turn=0) is False  # nothing unresolved
    r.note_relation(1, "r1")
    assert r.should_abstain(turn=1, last_activity_turn=0, patience=2) is False
    assert r.should_abstain(turn=2, last_activity_turn=0, patience=2) is True
    # Still acting (tool calls every turn): never stalled, regardless of progress.
    assert r.should_abstain(turn=15, last_activity_turn=15) is False


def test_should_abstain_activity_based_not_progress_based():
    r = EvidenceRecord()
    r.note_relation(1, "r1")
    # No new relation/link for many turns, but the agent kept calling tools.
    r.mark_progress(0)
    assert r.should_abstain(turn=10, last_activity_turn=10) is False


def test_render_and_snapshot_roundtrip():
    r = EvidenceRecord()
    r.note_relation(1, "country of Nissedal")
    r.link_passage(1, 0)
    text = r.render()
    assert "country of Nissedal" in text and "[0]" in text
    snap = r.snapshot()
    assert json.dumps(snap)  # serializable
    assert snap["relations"]["1"]["description"] == "country of Nissedal"


def test_mixed_type_relation_ids_are_coerced():
    # I2: note_relation(1) then note_relation('2') must not crash sorted() on render.
    r = EvidenceRecord()
    r.note_relation(1, "one")
    r.note_relation("2", "two")
    r.link_passage("1", 0)
    assert r.relations == {1: {"description": "one"}, 2: {"description": "two"}}
    text = r.render()
    assert "[1] one (resolved)" in text and "[2] two (UNRESOLVED)" in text
    assert r.unresolved == {2}
    r.flag_unresolved("1")
    assert r.unresolved == {1, 2}
    r.resolve("2")
    assert r.unresolved == {1}
    assert json.dumps(r.snapshot())


def test_snapshot_includes_activity_turn():
    r = EvidenceRecord()
    r.mark_activity(4)
    assert r.snapshot()["last_activity_turn"] == 4
