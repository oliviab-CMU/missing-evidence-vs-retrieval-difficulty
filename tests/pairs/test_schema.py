from src.pairs.schema import (
    SCHEMA_VERSION, Paragraph, DecompositionStep, Twin, Pair, to_jsonl, from_jsonl,
)

def make_pair():
    avail_para = Paragraph(idx=0, title="Nissedal", text="Nissedal is a valley in Norway.", is_supporting=True)
    bridge = Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True)
    distractor = Paragraph(idx=1, title="Norway", text="Norway has long winters.", is_supporting=False)
    decomp = [
        DecompositionStep(id=1, question="Nissedal >> country", answer="Norway", paragraph_support_idx=0),
        DecompositionStep(id=2, question="The #1 was named for whom?", answer="north", paragraph_support_idx=1),
    ]
    available = Twin(condition="available", question="What is the country where Nissedal is located named after?",
                     answer="north", answer_aliases=["North", "N"], paragraphs=[avail_para, bridge],
                     removed_paragraph_idx=None, distractor=None, decomposition=decomp)
    missing = Twin(condition="missing", question=available.question, answer=available.answer,
                   answer_aliases=available.answer_aliases, paragraphs=[avail_para, distractor],
                   removed_paragraph_idx=1, distractor=distractor, decomposition=decomp)
    return Pair(pair_id="p001", musique_id="2hop__269805_135710", available=available,
                missing=missing, split="dev", status="candidate")

def test_jsonl_roundtrip():
    p = make_pair()
    restored = from_jsonl(to_jsonl(p))
    assert restored == p

def test_jsonl_roundtrip_preserves_per_twin_decomposition():
    p = make_pair()
    p.missing.decomposition = [
        DecompositionStep(id=1, question="Nissedal >> country", answer="Norway", paragraph_support_idx=0),
        DecompositionStep(id=2, question="The #1 was named for whom?", answer="north", paragraph_support_idx=1),
        DecompositionStep(id=3, question="Nissedal >> region", answer="Vestland", paragraph_support_idx=0),
    ]
    restored = from_jsonl(to_jsonl(p))
    assert restored == p
    assert restored.available.decomposition is not restored.missing.decomposition

def test_twins_same_question_and_pool_size():
    p = make_pair()
    assert p.available.question == p.missing.question
    assert len(p.available.paragraphs) == len(p.missing.paragraphs)
    diffs = [i for i, (a, b) in enumerate(zip(p.available.paragraphs, p.missing.paragraphs)) if a != b]
    assert diffs == [p.missing.removed_paragraph_idx]

def test_missing_twin_tracks_removal():
    p = make_pair()
    assert p.missing.removed_paragraph_idx == 1
    assert p.missing.distractor is not None
    assert p.available.distractor is None


def test_schema_version_roundtrip():
    # L1: the version ships with every serialized Pair and survives a round-trip.
    p = make_pair()
    assert p.schema_version == SCHEMA_VERSION
    import json
    assert json.loads(to_jsonl(p))["schema_version"] == SCHEMA_VERSION
    restored = from_jsonl(to_jsonl(p))
    assert restored.schema_version == SCHEMA_VERSION
    assert restored == p


def test_unknown_schema_version_warns():
    import json, warnings
    d = json.loads(to_jsonl(make_pair()))
    d["schema_version"] = "999"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        restored = from_jsonl(json.dumps(d))
    assert restored.schema_version == "999"
    assert any("schema_version" in str(w.message) for w in caught)


def test_legacy_record_without_schema_version_defaults():
    import json
    d = json.loads(to_jsonl(make_pair()))
    del d["schema_version"]
    assert from_jsonl(json.dumps(d)).schema_version == SCHEMA_VERSION


def test_pre_hard_roundtrip_omits_hard():
    # Records frozen before the `hard` field existed carry no `hard` key.
    # Re-serializing them with an explicit null shifted `pairs_digest` and
    # made the frozen-set verification reject sound files. A None `hard` must
    # round-trip to the same bytes the audit froze.
    import json
    d = json.loads(to_jsonl(make_pair()))
    assert "hard" not in d  # candidate pairs never carry the key
    restored = from_jsonl(json.dumps(d))
    assert restored.hard is None
    assert "hard" not in json.loads(to_jsonl(restored))


def test_frozen_hard_value_roundtrip():
    import json
    p = make_pair()
    p.hard = True
    d = json.loads(to_jsonl(p))
    assert d["hard"] is True
    restored = from_jsonl(to_jsonl(p))
    assert restored.hard is True
    assert restored == p


def test_frozen_hard_false_is_emitted_not_omitted():
    # The None guard must not be a falsy check: an easy frozen pair (hard=False)
    # must keep its key, or difficulty stratification would silently vanish.
    import json
    p = make_pair()
    p.hard = False
    d = json.loads(to_jsonl(p))
    assert d["hard"] is False
    restored = from_jsonl(to_jsonl(p))
    assert restored.hard is False
    assert restored == p
