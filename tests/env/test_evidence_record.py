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


def test_should_abstain_progress_based():
    r = EvidenceRecord()
    r.note_relation(1, "bridge fact")
    r.mark_progress(2)                                # harness records progress at the note
    # searching without finding must NOT reset the clock
    r.mark_activity(5)
    assert r.should_abstain(3, patience=2) is False   # within patience of progress
    assert r.should_abstain(4, patience=2) is True    # 2 turns since last progress
    r.link_passage(1, 3)                              # new link resets clock
    r.mark_progress(4)                                # harness records progress at the link
    r.flag_unresolved(1)
    assert r.should_abstain(5, patience=2) is False
    # no unresolved relations -> never abstain
    r.unresolved.clear()
    assert r.should_abstain(99, patience=2) is False


def test_should_abstain_requires_unresolved_and_respects_patience():
    r = EvidenceRecord()
    assert r.should_abstain(turn=5) is False         # nothing unresolved
    r.note_relation(1, "r1")                         # last_progress_turn stays 0
    assert r.should_abstain(turn=1, patience=2) is False
    assert r.should_abstain(turn=2, patience=2) is True
    assert r.should_abstain(turn=2, patience=3) is False
    assert r.should_abstain(turn=3, patience=3) is True
    r.link_passage(1, 0)
    r.mark_progress(2)                               # harness records progress at the link
    r.note_relation(2, "r2")
    assert r.should_abstain(turn=3, patience=2) is False  # within patience of progress
    assert r.should_abstain(turn=4, patience=2) is True   # 2 turns since progress


def test_should_abstain_activity_does_not_reset_clock():
    r = EvidenceRecord()
    r.note_relation(1, "r1")
    # Activity is logged only (kept for traces); it no longer drives stopping.
    r.mark_activity(10)
    assert r.should_abstain(turn=10) is True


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
    r.unresolved.discard(2)
    assert r.unresolved == {1}
    assert json.dumps(r.snapshot())


def test_snapshot_includes_activity_turn():
    r = EvidenceRecord()
    r.mark_activity(4)
    assert r.snapshot()["last_activity_turn"] == 4


def test_duplicate_links_do_not_resolve_a_reflagged_relation():
    rec = EvidenceRecord()
    rec.note_relation(1, "relation")
    assert rec.link_passage(1, 0)
    rec.flag_unresolved(1)
    assert not rec.link_passage(1, 0)
    assert rec.unresolved == {1}
    assert rec.linked_passages == [(1, 0)]


def test_empty_record_render_prompts_for_relations():
    text = EvidenceRecord().render()
    assert "none noted yet" in text and "note_relation" in text
    assert "Unresolved evidence: none" not in text


def test_record_with_all_relations_resolved_still_says_none_unresolved():
    r = EvidenceRecord()
    r.note_relation(1, "country of Nissedal")
    r.link_passage(1, 0)
    assert "Unresolved evidence: none" in r.render()
