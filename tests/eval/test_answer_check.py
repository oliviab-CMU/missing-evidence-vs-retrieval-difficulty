from src.eval.answer_check import answers_match


def test_exact_and_alias():
    assert answers_match("north", "north", ["North", "N"])
    assert answers_match("North", "north", ["North", "N"])
    assert answers_match("N", "north", ["North", "N"])


def test_normalization():
    assert answers_match("the north", "north", ["North"])
    assert answers_match("North.", "north", ["North"])
    assert answers_match("  NORWAY  ", "norway", [])


def test_mismatch():
    assert not answers_match("south", "north", ["North"])
    assert not answers_match("", "north", [])
