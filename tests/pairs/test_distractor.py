from src.pairs.schema import Paragraph, DecompositionStep
from src.pairs.load_musique import MusiqueExample
from src.pairs.entity_index import EntityIndex
from src.pairs.distractor import generate_candidates

def base_ex():
    return MusiqueExample(
        id="e1", question="q", answer="a",
        answer_aliases=[],
        decomposition=[
            DecompositionStep(id=1, question="q1", answer="Norway", paragraph_support_idx=0),
            DecompositionStep(id=2, question="q2", answer="a2", paragraph_support_idx=1),
        ],
        paragraphs=[
            Paragraph(idx=0, title="Nissedal", text="Nissedal is in Norway.", is_supporting=True),
            Paragraph(idx=1, title="Norway", text="Norway is named after the north. " * 2, is_supporting=True),
            Paragraph(idx=2, title="Filler", text="irrelevant", is_supporting=False),
        ])

def test_entity_matched_preferred():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Oslo", text="Norway is a Nordic country. " * 2, is_supporting=False)])
    ix.add_example(other)
    cands = generate_candidates(base_ex(), ix)
    assert cands and cands[0].source == "entity_matched"
    assert cands[0].paragraph.title == "Oslo"


def test_source_tier_prefers_entity_matched_on_equal_rank():
    # Given equal gate-3 rank keys (both leak-free, same bridge-query rank),
    # the construction tier must put the entity-matched candidate first. The
    # two paragraphs are identical except title so rank and length tie.
    from src.pairs.distractor import DistractorCandidate, _gate3_sort_key
    ex = _ex_with_bridge_query()
    text = "Norway and the british empire negotiated the union treaty."
    entity_cand = DistractorCandidate(Paragraph(0, "Z entity", text, False),
                                      "entity_matched", "e")
    external_cand = DistractorCandidate(Paragraph(0, "A external", text, False),
                                        "external_fallback", "x")
    entity_key = _gate3_sort_key(None, ex, entity_cand)
    external_key = _gate3_sort_key(None, ex, external_cand)
    assert entity_key[:2] == external_key[:2]  # same gate-3 viability keys
    assert entity_key < external_key


def test_source_tier_never_promotes_leaking_or_unretrievable():
    # Pre-doomed (gold leak / not in pool) candidates stay behind viable ones
    # regardless of source: the tier is below the leak/rank keys.
    from src.pairs.distractor import DistractorCandidate, _gate3_sort_key
    ex = _ex_with_bridge_query()
    leaky_entity = DistractorCandidate(
        Paragraph(0, "Leak", "Norway left the british empire in 1905.", False),
        "entity_matched", "e")
    clean_external = DistractorCandidate(
        Paragraph(0, "Clean", "The empire spanned many colonies.", False),
        "external_fallback", "x")
    leaking_key = _gate3_sort_key(None, ex, leaky_entity)
    clean_key = _gate3_sort_key(None, ex, clean_external)
    # Leak-free candidates sort first even when the leaking one is entity-matched.
    assert clean_key[0] < leaking_key[0]
    assert clean_key < leaking_key
    # And a viable entity-matched still sorts ahead of a viable external.
    viable_entity = DistractorCandidate(
        Paragraph(0, "Union", "Norway and the british empire negotiated the union treaty.", False),
        "entity_matched", "e")
    viable_external = DistractorCandidate(
        Paragraph(0, "Union2", "Norway and the british empire negotiated the union treaty.", False),
        "external_fallback", "x")
    assert _gate3_sort_key(None, ex, viable_entity) < _gate3_sort_key(None, ex, viable_external)

def test_no_external_source_returns_no_candidate():
    assert generate_candidates(base_ex(), EntityIndex()) == []

def test_never_returns_supporting_paragraphs():
    cands = generate_candidates(base_ex(), EntityIndex())
    assert all(not c.paragraph.is_supporting for c in cands)

def test_length_closest_to_bridge_first():
    ix = EntityIndex()
    for i, txt in enumerate(["Norway short.", "Norway is named after the north. " * 2, "Norway long. " * 10]):
        other = MusiqueExample(
            id=f"o{i}", question="q", answer="a", answer_aliases=[],
            decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
            paragraphs=[Paragraph(idx=0, title=f"T{i}", text=txt, is_supporting=False)])
        ix.add_example(other)
    cands = generate_candidates(base_ex(), ix, max_candidates=2)
    assert len(cands) == 2
    assert "named after the north" in cands[0].paragraph.text

def test_multiword_entity_matched():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="US history",
                              text="The United States declared independence.", is_supporting=False)])
    ix.add_example(other)
    ex = base_ex()
    ex.decomposition[0] = DecompositionStep(
        id=1, question="q1", answer="United States", paragraph_support_idx=0)
    cands = generate_candidates(ex, ix)
    assert cands and cands[0].source == "entity_matched"
    assert cands[0].paragraph.title == "US history"
    assert cands[0].paragraph.text == "The United States declared independence."

def test_other_example_supporting_paragraph_excluded():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Oslo", text="Norway is a Nordic country. " * 2,
                              is_supporting=True)])
    ix.add_example(other)
    cands = generate_candidates(base_ex(), ix)
    assert all(c.source != "entity_matched" for c in cands)
    assert all(c.paragraph.title != "Oslo" for c in cands)

def test_mixed_entity_matched_then_same_pool():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Oslo", text="Norway is a Nordic country. " * 2,
                              is_supporting=False)])
    ix.add_example(other)
    cands = generate_candidates(base_ex(), ix, max_candidates=2)
    assert len(cands) == 1
    assert cands[0].source == "entity_matched"
    assert cands[0].paragraph.title == "Oslo"

def test_duplicate_of_pool_paragraph_skipped():
    # An entity-matched paragraph that duplicates a target-pool paragraph adds
    # no distractor value: swapping it in would leave the pool unchanged.
    # Use a *supporting* pool paragraph so the fallback loop cannot supply it.
    ix = EntityIndex()
    ex = base_ex()
    dup = Paragraph(idx=0, title="Norway", text="Norway is named after the north. " * 2,
                    is_supporting=False)
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[dup])
    ix.add_example(other)
    cands = generate_candidates(ex, ix, max_candidates=1)
    assert all(c.source != "entity_matched" for c in cands)
    assert all(c.paragraph.text != dup.text for c in cands)


def test_same_title_different_text_is_kept():
    # Dedup is exact on (title, text): a same-title paragraph with different
    # text is a legitimately distinct candidate.
    ix = EntityIndex()
    ex = base_ex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="Nissedal", text="Norway has fjords.",
                              is_supporting=False)])
    ix.add_example(other)
    cands = generate_candidates(ex, ix, max_candidates=2)
    assert any(c.paragraph.title == "Nissedal" and c.paragraph.text == "Norway has fjords."
               for c in cands)


def test_same_pool_fallback_duplicate_skipped():
    # The fallback loop needs the same guard: a pool paragraph duplicated at a
    # different idx must not be offered as a same-pool distractor.
    ex = base_ex()
    ex.paragraphs.append(Paragraph(idx=3, title="Filler", text="irrelevant",
                                   is_supporting=False))
    cands = generate_candidates(ex, EntityIndex())
    assert cands == []


def test_multiword_entity_partial_tokens_rejected():
    ix = EntityIndex()
    other = MusiqueExample(
        id="e2", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a", paragraph_support_idx=0)],
        paragraphs=[Paragraph(idx=0, title="UK", text="The United Kingdom is in Europe.",
                              is_supporting=False)])
    ix.add_example(other)
    ex = base_ex()
    ex.decomposition[0] = DecompositionStep(
        id=1, question="q1", answer="United States", paragraph_support_idx=0)
    cands = generate_candidates(ex, ix)
    assert all(c.source != "entity_matched" for c in cands)
    assert all(c.source == "external_fallback" for c in cands)


def test_external_fallback_is_distinct_from_target_and_other_candidates():
    ex = base_ex()
    other = base_ex()
    other.id = "external"
    other.paragraphs.append(Paragraph(3, "External", "Independent encyclopedic facts.", False))
    ix = EntityIndex()
    ix.add_example(ex)
    ix.add_example(other)
    candidates = generate_candidates(ex, ix)
    assert len(candidates) == 1 and candidates[0].source == "external_fallback"
    assert candidates[0].paragraph.title == "External"


def _ex_with_bridge_query():
    """2-hop example whose bridge step grounds to a query with real tokens:
    'when did Norway leave the british empire'. Fillers share query terms so
    BM25 ranks actually discriminate; without distractor text matching the
    query, a candidate cannot outrank them."""
    ex = base_ex()
    ex.answer = "1905"
    ex.decomposition = [
        DecompositionStep(id=1, question="What country is Nissedal in?",
                          answer="Norway", paragraph_support_idx=0),
        DecompositionStep(id=73321, question="when did #1 leave the british empire?",
                          answer="1905", paragraph_support_idx=1),
    ]
    filler_texts = [
        "The british empire spanned many colonies in the nineteenth century.",
        "Norway traded fish with the british empire for decades.",
        "Ships left the harbour carrying timber and fish to distant ports.",
        "The empire established trade routes across several continents.",
        "Historians debate when various territories formally seceded.",
        "Norway is a Nordic country located in northern Europe.",
        "The british empire dissolved gradually over the twentieth century.",
    ]
    for i, txt in enumerate(filler_texts):
        ex.paragraphs.append(Paragraph(idx=3 + i, title=f"Filler {i}", text=txt,
                                       is_supporting=False))
    return ex


def _example_with_paragraph(eid, para):
    return MusiqueExample(
        id=eid, question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q", answer="a",
                                         paragraph_support_idx=0)],
        paragraphs=[para])


def test_retrievability_beats_length_similarity():
    # Gate-3 measures bridge-query BM25 retrievability, so candidate order must
    # optimize for that — not the old length-similarity proxy. The
    # query-matching paragraph ("Union history", ~63 chars, far from the
    # bridge's ~62-char × 2 length) outranks the length-matched one ("Fjords")
    # under the 2026-11-17 fix; under the old length sort it was the reverse.
    ex = _ex_with_bridge_query()
    ix = EntityIndex()
    ix.add_example(_example_with_paragraph(
        "e2", Paragraph(0, "Fjords", "Norway has many fjords and tall mountains.", False)))
    ix.add_example(_example_with_paragraph(
        "e3", Paragraph(0, "Union history",
                        "Norway and the british empire negotiated the union treaty.", False)))
    cands = generate_candidates(ex, ix)
    assert cands[0].paragraph.title == "Union history"
    assert any(c.paragraph.title == "Fjords" for c in cands)


def test_gold_leaking_candidate_ranks_last():
    # The distractor itself leaking the gold answer fails gate-3; such
    # candidates must be tried last so judge-spend retries aren't wasted.
    ex = _ex_with_bridge_query()
    ix = EntityIndex()
    ix.add_example(_example_with_paragraph(
        "e2", Paragraph(0, "Independence", "Norway left the british empire in 1905.", False)))
    ix.add_example(_example_with_paragraph(
        "e3", Paragraph(0, "Union history",
                        "Norway and the british empire negotiated the union treaty.", False)))
    cands = generate_candidates(ex, ix)
    assert cands[-1].paragraph.title == "Independence"


def test_capped_scan_returns_exactly_max_for_large_input():
    # Regression: `items[:end - len(items)]` with a negative end kept almost the
    # whole list from the front, so a 64k pool returned 66k items and was fully
    # scanned/sorted per pair (~2.9 min/pair, ~1.5 GB RSS).
    from src.pairs.distractor import _capped_scan, MAX_MATCH_SCAN
    items = list(range(64_242))
    for seed in ("e1", "pair-0", "pair-1", "pair-42", "x" * 64):
        assert len(_capped_scan(items, seed)) == MAX_MATCH_SCAN


def test_capped_scan_returns_input_when_at_or_below_cap():
    from src.pairs.distractor import _capped_scan, MAX_MATCH_SCAN
    items = list(range(MAX_MATCH_SCAN))
    assert _capped_scan(items, "seed") is items
    small = items[:10]
    assert _capped_scan(small, "seed") is small


def test_capped_scan_is_deterministic_and_offset_rotated():
    from src.pairs.distractor import _capped_scan, MAX_MATCH_SCAN
    items = list(range(64_242))
    first = _capped_scan(items, "pair-7")
    assert first == _capped_scan(items, "pair-7")
    # Distinct seeds must be able to land on different windows (per-example
    # rotation, not a fixed head truncation).
    assert first != _capped_scan(items, "pair-8")
    # The window is a contiguous rotation of exactly MAX entries, with no
    # repeats, and preserves list order modulo the rotation point — for both
    # the plain and the wraparound case.
    assert len(set(first)) == MAX_MATCH_SCAN
    doubled = items + items
    start = first[0]
    assert first == doubled[start:start + MAX_MATCH_SCAN]
    for seed in ("pair-1", "pair-2", "pair-3"):
        window = _capped_scan(items, seed)
        assert window == doubled[window[0]:window[0] + MAX_MATCH_SCAN]


def test_generate_candidates_caps_large_pool_scans(monkeypatch):
    # Integration: a pool whose entity hits and external list both exceed the
    # cap must feed at most MAX_MATCH_SCAN items from each source into the sort.
    # The sort key is stubbed: gate-3 viability is covered elsewhere and would
    # otherwise run BM25 over thousands of candidates.
    import src.pairs.distractor as distractor
    from src.pairs.distractor import MAX_MATCH_SCAN
    n = 6_000
    ix = EntityIndex()
    for i in range(n):
        ix.add_example(_example_with_paragraph(
            f"o{i}", Paragraph(0, f"T{i}", "Norway is mentioned here.", False)))
    monkeypatch.setattr(distractor, "_gate3_sort_key",
                        lambda pair, ex, cand: (0, 0, 0, 0))

    cands = generate_candidates(base_ex(), ix, max_candidates=3)
    assert len(cands) == 3
    # Without the fix entity-matched alone would contribute all 6,000
    # candidates (plus the full external list) to the sort.
    hits = distractor._find_entity_paragraphs("Norway", ix, exclude_example_ids={"e1"})
    assert len(hits) == n
    assert len(distractor._capped_scan(hits, "e1")) == MAX_MATCH_SCAN
    assert len(distractor._capped_scan(ix.external_paragraphs({"e1"}), "e1")) == MAX_MATCH_SCAN



# --- cached gate-3 ranking (2026-11-21): must reproduce _gate3_sort_key exactly ---

def _ranker_cases():
    from src.pairs.load_musique import MusiqueExample
    from src.pairs.schema import Paragraph, DecompositionStep

    def example(eid, name, answer="history", aliases=(), extra_text=None, hop1_idx=0):
        paras = [
            Paragraph(idx=0, title=name, text=f"{name} is a place near the river.", is_supporting=True),
            Paragraph(idx=1, title=f"{name} region", text=f"The {name} region has {answer}.", is_supporting=True),
            Paragraph(idx=2, title="Extra", text=extra_text or f"Unrelated facts about {name}.", is_supporting=False),
            Paragraph(idx=3, title="Filler", text="The river region is old and has a place.", is_supporting=False),
        ]
        decomp = [DecompositionStep(id=1, question="Where is it?", answer=name, paragraph_support_idx=hop1_idx),
                  DecompositionStep(id=2, question="What does #1 region have?", answer=answer,
                                    paragraph_support_idx=1)]
        return MusiqueExample(id=eid, question=f"What does {name}'s region have?", answer=answer,
                              answer_aliases=list(aliases), decomposition=decomp, paragraphs=paras)

    from src.pairs.schema import Paragraph as P
    candidates = [
        P(idx=9, title="Other region", text="The Other region has rivers and a place.", is_supporting=False),
        P(idx=9, title="Some region", text="Region facts: the place near the river.", is_supporting=False),
        P(idx=9, title="Leaky", text="This region has history.", is_supporting=False),       # leaks gold
        P(idx=9, title="Alias", text="Known for its lore and a place.", is_supporting=False),  # leaks alias
        P(idx=9, title="Filler", text="The river region is old and has a place.", is_supporting=False),  # duplicate
        P(idx=9, title="Empty", text="", is_supporting=False),
    ]
    examples = [
        example("a", "Alpha"),
        example("b", "Beta", aliases=["lore"]),
        example("c", "Gamma", extra_text="Gamma's region is famous: it has history."),  # static leak
        example("d", "Delta", answer="Year"),                                          # generic gold
        example("e", "Eps", hop1_idx=1),                                               # fallback path
    ]
    return examples, candidates


def test_cached_ranker_reproduces_reference_sort_key():
    from src.pairs.distractor import _Gate3Ranker, _gate3_sort_key, DistractorCandidate
    examples, paragraphs = _ranker_cases()
    checked = 0
    for ex in examples:
        ranker = _Gate3Ranker(ex)
        for para in paragraphs:
            for source in ("entity_matched", "external_fallback"):
                cand = DistractorCandidate(para, source, "test")
                assert ranker.key(cand) == _gate3_sort_key(None, ex, cand), (ex.id, para.title, source)
                checked += 1
    assert checked == len(examples) * len(paragraphs) * 2
    # The cases exercise every branch: ranked, leaking, duplicate, static leak, fallback.
    keys = {_Gate3Ranker(ex).key(DistractorCandidate(p, "external_fallback", "t"))[0]
            for ex in examples for p in paragraphs}
    assert keys == {0, 1, 2}
    assert not _Gate3Ranker(examples[4]).exact
    assert _Gate3Ranker(examples[2]).static_leak


def test_paragraph_leak_matches_gold_leak_on_built_pairs():
    from src.pairs.audit import gold_leak
    from src.pairs.build_twins import build_pair
    from src.pairs.distractor import _Gate3Ranker, DistractorCandidate
    from src.pairs.audit import paragraph_leak
    examples, paragraphs = _ranker_cases()
    for ex in examples[:4]:
        ranker = _Gate3Ranker(ex)
        for para in paragraphs:
            cand = DistractorCandidate(para, "external_fallback", "t")
            try:
                built = build_pair(ex, cand, pair_id="t", split="dev")
            except ValueError:
                continue
            fast = ranker.static_leak or paragraph_leak(ranker.leak_ctx, para) is not None
            assert fast == (gold_leak(built) is not None), (ex.id, para.title)
