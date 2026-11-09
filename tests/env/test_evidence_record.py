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
    # Noted at turn 0 with no mark_progress since: by turn 5 this is stale
    # (>= patience) with unresolved evidence, so abstention is warranted.
    assert r.should_abstain(turn=5) is True
    r.link_passage(1, 0)
    r.mark_progress(2)                            # harness records progress at the link
    r.note_relation(2, "r2")
    assert r.should_abstain(turn=3) is False      # progress at turn 2, only 1 turn stale
    assert r.should_abstain(turn=6) is True       # 2+ turns stale with unresolved r2


def test_render_and_snapshot_roundtrip():
    r = EvidenceRecord()
    r.note_relation(1, "country of Nissedal")
    r.link_passage(1, 0)
    text = r.render()
    assert "country of Nissedal" in text and "[0]" in text
    snap = r.snapshot()
    assert json.dumps(snap)  # serializable
    assert snap["relations"]["1"]["description"] == "country of Nissedal"
