from src.eval.answer_check import answers_match, answers_match_lenient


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


def test_strips_leading_answer_phrasing():
    assert answers_match("The answer is 1960.", "1960", [])
    assert answers_match("the answer is Norway.", "Norway", [])
    assert answers_match("Answer: Norway", "Norway", [])
    assert answers_match("Answer: Norway.", "Norway", [])
    assert answers_match("Final answer: Norway", "Norway", [])


def test_strips_surrounding_quotes_and_trailing_period():
    assert answers_match('"1960"', "1960", [])
    assert answers_match("'Norway'", "norway", [])
    assert answers_match("Norway.", "norway", [])
    assert answers_match('"The answer is 1960."', "1960", [])


def test_phrasing_strip_does_not_create_false_positives():
    assert not answers_match("The answer is unknown", "1960", [])
    assert not answers_match('""', "1960", [])
    assert not answers_match("answer: south", "north", ["North"])


def test_lenient_containment_both_directions():
    assert answers_match_lenient("Paris, France", "Paris", [])
    assert answers_match_lenient("Paris", "Paris, France", [])
    assert answers_match_lenient("the north", "north", [])


def test_lenient_min_length_guard():
    assert not answers_match_lenient("Norway", "N", ["N"])
    assert not answers_match_lenient("", "north", [])


def test_lenient_mismatch():
    assert not answers_match_lenient("south", "north", [])
