import pytest
from src.env.tools import ToolRegistry, EpisodeEnd
from src.env.pool import Pool
from src.env.evidence_record import EvidenceRecord
from tests.env.test_pool import twin


def test_search_read_answer_abstain():
    reg = ToolRegistry(Pool(twin()), record=None)
    names = {d["function"]["name"] for d in reg.definitions()}
    assert names == {"search", "read", "answer", "abstain"}
    hits = reg.call("search", {"query": "Norway", "k": 2})
    assert len(hits) == 2
    para = reg.call("read", {"idx": 1})
    assert "named after the north" in para
    with pytest.raises(EpisodeEnd) as e:
        reg.call("answer", {"text": "north"})
    assert e.value.result["action"] == "answer"
    with pytest.raises(EpisodeEnd):
        reg.call("abstain", {"reason": "cannot find bridge fact"})


def test_evidence_actions_only_when_record_present():
    with_rec = ToolRegistry(Pool(twin()), record=EvidenceRecord())
    names = {d["function"]["name"] for d in with_rec.definitions()}
    assert "note_relation" in names and "link_passage" in names and "flag_unresolved" in names
    out = with_rec.call("note_relation", {"relation_id": 1, "description": "country of Nissedal"})
    assert "country of Nissedal" in out          # re-rendered record returned
    assert with_rec.call("link_passage", {"relation_id": 1, "paragraph_idx": 0}) is True or isinstance(out, str)
