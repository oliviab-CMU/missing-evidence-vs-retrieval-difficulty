from src.env.pool import Pool
from src.env.retrieval import build_bm25, rank_positions, tokenize
from src.pairs.schema import Paragraph, Twin


def _paras():
    return [Paragraph(idx=0, title="Oslo", text="Oslo is the capital of Norway.", is_supporting=False),
            Paragraph(idx=1, title="Bergen", text="Bergen is a rainy city.", is_supporting=False),
            Paragraph(idx=2, title="Filler", text="unrelated text", is_supporting=False)]


def test_build_bm25_indexes_title_plus_text():
    bm25 = build_bm25(_paras())
    assert bm25.get_scores(tokenize("norway"))[0] > 0
    # Title and text are both indexed: a title-only term scores in its document.
    assert bm25.get_scores(tokenize("filler"))[2] > 0


def test_tokenize_drops_punctuation():
    assert tokenize("When was Wozniak, Jr. born?") == ["when", "was", "wozniak", "jr", "born"]
    assert tokenize("") == [] and tokenize(None) == []


def test_question_mark_and_comma_do_not_break_matching():
    # Regression: whitespace splitting indexed "wozniak," and queried "born?",
    # so a question ending in "?" never matched "born" and scores halved.
    paras = [Paragraph(0, "Steve Wozniak", "Stephen Gary Wozniak, born August 11, 1950.", True)]
    paras += [Paragraph(i, f"F{i}", "Rivers and mountains of Europe.", False) for i in range(1, 20)]
    bm25 = build_bm25(paras)
    asked = bm25.get_scores(tokenize("When was Wozniak born?"))[0]
    bare = bm25.get_scores(tokenize("when was wozniak born"))[0]
    assert asked == bare > 0


def test_env_search_and_audit_ranking_share_one_order():
    paras = _paras()
    twin = Twin("available", "q", "a", [], paras, None, None, [])
    hits = Pool(twin).search_results("Capital of NORWAY?", k=3)
    assert [h[0] for h in hits] == [paras[i].idx for i in rank_positions(paras, "Capital of NORWAY?")]
    assert hits[0][0] == 0


def test_rank_positions_ties_keep_pool_order():
    assert rank_positions(_paras(), "zzz-no-match") == [0, 1, 2]
