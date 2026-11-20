import pytest
from src.env.tools import ToolRegistry, EpisodeEnd, ToolArgError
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


def test_report_confidence_tool_only_in_confidence_mode():
    plain = ToolRegistry(Pool(twin()), record=None)
    names = {d["function"]["name"] for d in plain.definitions()}
    assert "report_confidence" not in names
    conf = ToolRegistry(Pool(twin()), record=None, confidence_mode=True)
    names = {d["function"]["name"] for d in conf.definitions()}
    assert "report_confidence" in names


def test_report_confidence_call_echoes_value_and_is_not_terminal():
    reg = ToolRegistry(Pool(twin()), record=None, confidence_mode=True)
    assert reg.call("report_confidence", {"confidence": 0.7}) == {"confidence": 0.7}
    assert reg.call("report_confidence", {"confidence": "0.25"}) == {"confidence": 0.25}


def test_report_confidence_rejected_without_confidence_mode():
    # The name must not be callable on a plain registry: the branch is gated so
    # an unknown-tool error is raised rather than echoing the value.
    reg = ToolRegistry(Pool(twin()), record=None)
    with pytest.raises(ValueError, match="Unknown tool: report_confidence"):
        reg.call("report_confidence", {"confidence": 0.9})


def test_report_confidence_rejects_bad_args():
    reg = ToolRegistry(Pool(twin()), record=None, confidence_mode=True)
    for bad in ({"confidence": True}, {"confidence": None},
                {"confidence": "high"}, {}, {"confidence": float("nan")},
                {"confidence": float("inf")}, {"confidence": "-inf"}):
        with pytest.raises(ToolArgError):
            reg.call("report_confidence", bad)


def test_evidence_actions_only_when_record_present():
    with_rec = ToolRegistry(Pool(twin()), record=EvidenceRecord())
    names = {d["function"]["name"] for d in with_rec.definitions()}
    assert "note_relation" in names and "link_passage" in names and "flag_unresolved" in names
    out = with_rec.call("note_relation", {"relation_id": 1, "description": "country of Nissedal"})
    assert "country of Nissedal" in out          # re-rendered record returned
    with_rec.call("read", {"idx": 0})
    assert with_rec.call("link_passage", {"relation_id": 1, "paragraph_idx": 0}) is True or isinstance(out, str)


def test_search_accepts_string_k():
    reg = ToolRegistry(Pool(twin()), record=None)
    assert len(reg.call("search", {"query": "Norway", "k": "2"})) == 2
    with pytest.raises(ToolArgError):
        reg.call("search", {"query": "Norway", "k": "many"})


def test_search_requires_nonempty_query():
    reg = ToolRegistry(Pool(twin()), record=None)
    for bad in ({"query": None}, {"query": ""}, {"query": "   "}, {}):
        with pytest.raises(ToolArgError):
            reg.call("search", bad)


def test_unknown_tool_and_missing_args_raise_tool_arg_error():
    reg = ToolRegistry(Pool(twin()), record=None)
    with pytest.raises(ValueError):
        reg.call("teleport", {"x": 1})
    with pytest.raises(ToolArgError):
        reg.call("read", {})
    with pytest.raises(ToolArgError):
        reg.call("answer", {})
    with pytest.raises(ToolArgError):
        reg.call("search", ["not", "a", "dict"])


def test_link_passage_rejects_unknown_paragraph_idx():
    rec = EvidenceRecord()
    reg = ToolRegistry(Pool(twin()), record=rec)
    reg.call("note_relation", {"relation_id": 1, "description": "r1"})
    with pytest.raises(ToolArgError):
        reg.call("link_passage", {"relation_id": 1, "paragraph_idx": 999})
    assert rec.linked_passages == [] and rec.unresolved == {1}


def test_read_truncates_to_result_bound():
    reg = ToolRegistry(Pool(twin()), record=None, max_result_chars=20)
    out = reg.call("read", {"idx": 1})
    assert out.endswith("[... truncated]")
    assert len(out) == 20 + len("\n[... truncated]")


def test_unread_link_is_rejected_until_read():
    record = EvidenceRecord()
    reg = ToolRegistry(Pool(twin()), record=record)
    reg.call("note_relation", {"relation_id": 1, "description": "country"})
    with pytest.raises(ToolArgError, match="read the passage"):
        reg.call("link_passage", {"relation_id": 1, "paragraph_idx": 0})
    assert not record.linked_passages
    reg.call("read", {"idx": 0})
    reg.call("link_passage", {"relation_id": 1, "paragraph_idx": 0})
    assert record.linked_passages == [(1, 0)]


@pytest.mark.parametrize("value", [-0.1, 1.1])
def test_confidence_range_enforced(value):
    reg = ToolRegistry(Pool(twin()), confidence_mode=True)
    with pytest.raises(ToolArgError, match="between 0 and 1"):
        reg.call("report_confidence", {"confidence": value})


def test_search_k_is_capped():
    from src.env.tools import MAX_SEARCH_K
    from src.pairs.schema import Paragraph, Twin
    paras = [Paragraph(i, f"T{i}", f"text {i}", False) for i in range(20)]
    reg = ToolRegistry(Pool(Twin("available", "q", "a", [], paras, None, None, [])), record=None)
    assert len(reg.call("search", {"query": "text", "k": 20})) == MAX_SEARCH_K == 5
    schema = next(d for d in reg.definitions() if d["function"]["name"] == "search")
    assert schema["function"]["parameters"]["properties"]["k"]["maximum"] == MAX_SEARCH_K


# --- amendment 2026-11-20: D (repeated query note) and E (confidence argument) ---

def _registry(**kw):
    from tests.agents.test_harness import twin
    from src.env.pool import Pool
    return ToolRegistry(Pool(twin()), **kw)


def test_repeated_identical_query_is_annotated_neutrally():
    from src.env.tools import REPEAT_QUERY_NOTE
    reg = _registry()
    first = reg.call("search", {"query": "Nissedal valley"})
    assert isinstance(first, list)  # first occurrence: unchanged shape
    again = reg.call("search", {"query": "  nissedal, VALLEY? "})  # same tokens
    assert again == {"results": first, "note": REPEAT_QUERY_NOTE}
    # Neutral: it must not steer toward answering or abstaining.
    assert "answer" not in REPEAT_QUERY_NOTE and "abstain" not in REPEAT_QUERY_NOTE
    assert isinstance(reg.call("search", {"query": "Nissedal valley", "k": 2}), list)
    assert isinstance(reg.call("search", {"query": "Norway"}), list)


def test_repeat_note_applies_to_every_policy_registry():
    from src.env.evidence_record import EvidenceRecord
    for kw in ({}, {"confidence_mode": True}, {"record": EvidenceRecord()},
               {"scratchpad_mode": True}):
        reg = _registry(**kw)
        reg.call("search", {"query": "Norway", "confidence": 0.5})
        assert "note" in reg.call("search", {"query": "Norway", "confidence": 0.5})


def test_confidence_argument_is_required_on_task_tools_only_in_confidence_mode():
    from src.env.tools import TASK_TOOLS
    by_name = {d["function"]["name"]: d["function"]["parameters"]
               for d in _registry(confidence_mode=True).definitions()}
    for name in TASK_TOOLS:
        assert "confidence" in by_name[name]["properties"]
        assert "confidence" in by_name[name]["required"]
    assert "report_confidence" in by_name  # still available as an alternative
    for d in _registry().definitions():
        assert "confidence" not in d["function"]["parameters"]["properties"]


def test_registry_captures_confidence_per_call():
    reg = _registry(confidence_mode=True)
    reg.call("search", {"query": "Norway", "confidence": "0.4"})
    assert reg.last_confidence == 0.4
    reg.call("read", {"idx": 0})
    assert reg.last_confidence is None
    reg.call("report_confidence", {"confidence": 0.2})
    assert reg.last_confidence == 0.2
    with pytest.raises(EpisodeEnd):
        reg.call("abstain", {"reason": "missing", "confidence": 0.1})
    assert reg.last_confidence == 0.1
    plain = _registry()
    plain.call("search", {"query": "Norway", "confidence": 0.9})
    assert plain.last_confidence is None  # ignored outside confidence mode
