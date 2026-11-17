from src.pairs.inspect import inspect_pairs
from tests.pairs.test_freeze import toy_pair


def test_inspection_reports_duplicate_content_and_cross_split_question_overlap():
    a, b = toy_pair("a", "dev"), toy_pair("b", "heldout")
    b.missing.paragraphs.append(b.missing.paragraphs[0])
    report = inspect_pairs([a, b])
    assert report["question_overlap"] == [a.available.question.lower()]
    assert report["duplicate_pools"] == [{"pair_id": "b", "condition": "missing"}]
    assert report["counts"] == {"dev": 1, "heldout": 1}
    assert report["difficulty"]["dev"]["n"] == 1
