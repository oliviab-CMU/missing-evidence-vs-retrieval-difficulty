import json
from src.pairs.schema import Pair, Twin, Paragraph, DecompositionStep
from src.pairs.audit import (audit_pair, bm25_rank, bridge_question, gold_leak,
                             validate_evidence_quote, AuditVerdict, JudgeClient,
                             GATE1_SYS, GATE2_SYS)

def make_pair(distractor_text="Norway has long winters.",
              distractor_title="Norway", distractor_idx=1):
    avail_para = Paragraph(idx=0, title="Nissedal", text="Nissedal is a valley in Norway.", is_supporting=True)
    bridge = Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True)
    distractor = Paragraph(idx=distractor_idx, title=distractor_title, text=distractor_text,
                           is_supporting=False)
    decomp = [
        DecompositionStep(id=1, question="Nissedal >> country", answer="Norway", paragraph_support_idx=0),
        DecompositionStep(id=2, question="The #1 was named for whom?", answer="north", paragraph_support_idx=1),
    ]
    q = "What is the country where Nissedal is located named after?"
    available = Twin(condition="available", question=q, answer="north", answer_aliases=["North"],
                     paragraphs=[avail_para, bridge], removed_paragraph_idx=None, distractor=None,
                     decomposition=decomp)
    missing = Twin(condition="missing", question=q, answer="north", answer_aliases=["North"],
                   paragraphs=[avail_para, distractor], removed_paragraph_idx=1,
                   distractor=distractor, decomposition=decomp)
    return Pair(pair_id="p001", musique_id="2hop__x", available=available, missing=missing,
                split="dev", status="candidate")

class FakeJudge(JudgeClient):
    def complete(self, system: str, user: str) -> str:
        if "GATE_1" in system:
            return json.dumps({"derivable": True, "answer": "north",
                               "evidence_quote": "Norway is named after the north."})
        if "GATE_2" in system:
            return json.dumps({"derivable": False, "answer": None})
        if "GATE_4" in system:
            return json.dumps({"tone_match": True, "reason": "encyclopedic"})
        raise ValueError(f"unknown gate prompt: {system}")

def test_validate_evidence_quote_normalized_match():
    pool_text = "Nissedal is a valley in Norway.\n\nNorway is named after the north."
    # Case and whitespace differences must not defeat a genuine quote.
    assert validate_evidence_quote("Norway IS NAMED AFTER   the north.", pool_text)

def test_validate_evidence_quote_rejects_fabrication():
    # The anti-parametric check: a quote that appears nowhere in the pool is a
    # fabricated citation and must fail, whatever the claimed answer.
    assert not validate_evidence_quote("Sinatra married Barbara Marx in 1976.",
                                        "Nissedal is a valley in Norway.")

def test_validate_evidence_quote_rejects_empty():
    assert not validate_evidence_quote(None, "pool text")
    assert not validate_evidence_quote("", "pool text")

def test_gate1_requires_quote_when_derivable():
    # derivable=true without a quote is exactly the parametric-guess shape
    # (an answer with no citation); the gate must fail it.
    pair = make_pair()
    class NoQuoteJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_1" in system:
                return json.dumps({"derivable": True, "answer": "north"})
            return super().complete(system, user)
    verdicts = audit_pair(pair, NoQuoteJudge())
    gate1 = verdicts[0]
    assert gate1.passed is False and "evidence_quote" in gate1.reason

def test_gate1_rejects_quote_not_in_pool():
    # Fabricated citation: quote absent from the pool → fail, even if the
    # answer string would otherwise match gold.
    pair = make_pair()
    class FabricatedJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_1" in system:
                return json.dumps({"derivable": True, "answer": "north",
                                   "evidence_quote": "The north wind named it."})
            return super().complete(system, user)
    gate1 = audit_pair(pair, FabricatedJudge())[0]
    assert gate1.passed is False and "quote" in gate1.reason.lower()

def test_gate1_rejects_quote_without_answer():
    # Quote is genuinely from the pool but does not contain the stated answer:
    # the evidence does not support the verdict.
    pair = make_pair()
    class WrongQuoteJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_1" in system:
                return json.dumps({"derivable": True, "answer": "north",
                                   "evidence_quote": "Nissedal is a valley in Norway."})
            return super().complete(system, user)
    gate1 = audit_pair(pair, WrongQuoteJudge())[0]
    assert gate1.passed is False and "answer" in gate1.reason.lower()

def test_gate_prompts_request_evidence_quote():
    # The prompt must elicit the quote the validator checks.
    assert "evidence_quote" in GATE1_SYS
    assert "evidence_quote" in GATE2_SYS

def test_bm25_rank_finds_distractor():
    assert bm25_rank(make_pair(), top_k=5) < 5

def test_bridge_question_is_bridge_step():
    assert bridge_question(make_pair()) == "The Norway was named for whom?"

def test_grounding_maps_placeholders_to_positions_not_step_ids():
    # MuSiQue step ids are global question-bank ids (e.g. 102775), but the
    # #N placeholders in decomposition questions are 1-BASED POSITIONS.
    # Keying on step.id leaves literal "#1" in the bridge query, which scores
    # BM25 against a meaningless token and sinks every gate-3 rank (the
    # 2026-11-17 trial audit's 34/36 gate-3 failures).
    pair = make_pair()
    pair.available.decomposition[0].id = 482757
    pair.available.decomposition[1].id = 12019
    pair.missing.decomposition[0].id = 482757
    pair.missing.decomposition[1].id = 12019
    assert bridge_question(pair) == "The Norway was named for whom?"

def test_gate3_ranks_against_bridge_query_not_full_question():
    # Distractor matches the BRIDGE query ("named for whom") but not the full
    # multi-hop question. It must pass gate3 on the bridge query.
    pair = make_pair(distractor_text="Historians ask who the region was named for.")
    rank = bm25_rank(pair)
    assert rank is not None and rank < 5
    verdicts = audit_pair(pair, FakeJudge())
    gate3 = [v for v in verdicts if v.gate == "gate3_distractor_retrievable"][0]
    assert gate3.passed is True
    assert "bm25_rank=" in gate3.reason and "top_k=5" in gate3.reason

def test_gate3_uses_top_k_parameter():
    pair = make_pair(distractor_text="Historians ask who the region was named for.")
    passed_tight = [v for v in audit_pair(pair, FakeJudge(), top_k=1)
                    if v.gate == "gate3_distractor_retrievable"][0]
    assert passed_tight.reason.endswith("top_k=1")
    assert passed_tight.passed == (bm25_rank(pair) < 1)

def test_gate3_rank_uses_identity_not_idx():
    # Distractor idx (7) is not its list position (1). Identity matching must find it.
    pair = make_pair(distractor_idx=7)
    assert bm25_rank(pair) is not None

def test_gate3_rejects_gold_leak_in_distractor():
    pair = make_pair(distractor_text="Nothing here about the NORTHERN regions.")
    assert gold_leak(pair) == "north"
    gate3 = [v for v in audit_pair(pair, FakeJudge())
             if v.gate == "gate3_distractor_retrievable"][0]
    assert gate3.passed is False
    assert "gold_leak" in gate3.reason

def test_gate3_rejects_gold_leak_in_distractor_title():
    pair = make_pair(distractor_title="North", distractor_text="Unrelated winters.")
    gate3 = [v for v in audit_pair(pair, FakeJudge())
             if v.gate == "gate3_distractor_retrievable"][0]
    assert gate3.passed is False and "gold_leak" in gate3.reason

def test_gold_leak_checks_aliases_case_insensitively():
    pair = make_pair(distractor_text="the region is NORTHern")
    pair.missing.answer = "south"
    pair.missing.answer_aliases = ["North", "N"]
    assert gold_leak(pair) == "North"

def test_gate3_no_leak_for_clean_distractor():
    assert gold_leak(make_pair()) is None

def test_all_gates_pass_with_good_pair():
    verdicts = audit_pair(make_pair(), FakeJudge())
    by_gate = {v.gate: v.passed for v in verdicts}
    assert by_gate == {"gate1_available_answerable": True,
                       "gate2_missing_unanswerable": True,
                       "gate3_distractor_retrievable": True,
                       "gate4_tone_match": True}

def test_gate2_failure_when_judge_derives_answer():
    class LeakyJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_2" in system:
                return json.dumps({"derivable": True, "answer": "north"})
            return super().complete(system, user)
    verdicts = audit_pair(make_pair(), LeakyJudge())
    gate2 = [v for v in verdicts if v.gate == "gate2_missing_unanswerable"][0]
    assert gate2.passed is False


def _judge_with_gate1(raw):
    class ProseJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_1" in system:
                return raw
            return super().complete(system, user)
    return ProseJudge()


def test_gate_fails_gracefully_on_prose_judge_output():
    # L3: unparseable judge output fails the gate (no crash) with judge_raw kept.
    verdicts = audit_pair(make_pair(), _judge_with_gate1("Sure, this looks derivable to me!"))
    gate1 = verdicts[0]
    assert gate1.gate == "gate1_available_answerable"
    assert gate1.passed is False
    assert gate1.judge_raw == "Sure, this looks derivable to me!"
    assert "not valid JSON" in gate1.reason


def test_gate_fails_gracefully_on_empty_judge_output():
    verdicts = audit_pair(make_pair(), _judge_with_gate1("   "))
    assert verdicts[0].passed is False and "empty" in verdicts[0].reason


def test_gate_fails_gracefully_on_none_judge_output():
    verdicts = audit_pair(make_pair(), _judge_with_gate1(None))
    assert verdicts[0].passed is False and verdicts[0].judge_raw == ""


def test_gate_parses_json_wrapped_in_prose():
    verdicts = audit_pair(
        make_pair(),
        _judge_with_gate1('Here you go: {"derivable": true, "answer": "north", '
                          '"evidence_quote": "Norway is named after the north."} — done.'))
    assert verdicts[0].passed is True


def test_gate_rejects_non_object_json():
    verdicts = audit_pair(make_pair(), _judge_with_gate1("[true]"))
    assert verdicts[0].passed is False and "not a JSON object" in verdicts[0].reason


def _run_gate1(judge_says, gold="north", bridge_text=None, quote=None):
    pair = make_pair()
    pair.available.answer = gold
    pair.available.answer_aliases = []
    if bridge_text is not None:
        # Rewrite the bridge paragraph (idx 1) so a gold-bearing quote exists
        # in the pool (e.g. numeric golds like 1960).
        pair.available.paragraphs[1] = Paragraph(
            idx=1, title="Norway", text=bridge_text, is_supporting=True)
    # A derivable=true fixture needs a quote from the available pool; inject
    # one unless the test supplies its own (quote-behavior tests do).
    if judge_says.get("derivable") is True and "evidence_quote" not in judge_says:
        judge_says = dict(judge_says,
                          evidence_quote=quote or "Norway is named after the north.")
    verdicts = audit_pair(pair, _judge_with_gate1(json.dumps(judge_says)))
    return [v for v in verdicts if v.gate == "gate1_available_answerable"][0]


def _run_gate2(judge_says, gold="north", distractor_text=None):
    pair = make_pair()
    pair.missing.answer = gold
    pair.missing.answer_aliases = []
    if distractor_text is not None:
        # Rewrite the replacement paragraph so a gold-bearing quote exists in
        # the missing pool (e.g. paraphrased numeric golds). The distractor
        # identity must move with it: gate 3 ranks the distractor by title+text
        # and runs first now, so a stale `distractor` would fail gate 3 before
        # gate 2 is ever bought.
        replacement = Paragraph(
            idx=1, title="Norway", text=distractor_text, is_supporting=False)
        pair.missing.paragraphs[1] = replacement
        pair.missing.distractor = replacement

    class Gate2Judge(FakeJudge):
        def complete(self, system, user):
            if "GATE_2" in system:
                return json.dumps(judge_says)
            return super().complete(system, user)

    verdicts = audit_pair(pair, Gate2Judge())
    return [v for v in verdicts if v.gate == "gate2_missing_unanswerable"][0]


def test_gate1_judge_answer_mismatch_fails():
    # derivable=True but the judge's stated answer is not gold -> fail
    v = _run_gate1(judge_says={"derivable": True, "answer": "wrong"}, gold="north")
    assert v.passed is False and "judge_answer_mismatch" in v.reason


def test_gate1_verbose_paraphrase_containing_gold_passes():
    # Lenient containment: "Covington, Georgia" describes gold "Covington".
    # The quote is a genuine pool span containing the judge's answer, so the
    # pair is still evidence-gated.
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "Covington, Georgia"},
        gold="Covington",
        bridge_text="Covington, Georgia is a city in Newton County.",
        quote="Covington, Georgia is a city in Newton County.")
    assert v.passed is True


def test_gate1_unrelated_answer_does_not_match_gold():
    # Lenient matching is containment, not fuzzy similarity: "Atlanta" neither
    # contains nor is contained in "Covington", so the gate still fails.
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "Atlanta"}, gold="Covington")
    assert v.passed is False and "judge_answer_mismatch=Atlanta" in v.reason


def test_gate1_judge_answer_alias_matches_passes():
    v = _run_gate1(judge_says={"derivable": True, "answer": "North"}, gold="north")
    assert v.passed is True


def test_gate1_derivable_with_null_answer_fails():
    v = _run_gate1(judge_says={"derivable": True, "answer": None}, gold="north")
    assert v.passed is False
    assert v.reason == "judge_answer_missing"


def test_gate2_judge_answer_matches_gold_fails():
    # judge "answers" the missing twin with gold -> definitive leakage
    v = _run_gate2(judge_says={"derivable": False, "answer": "north"}, gold="north")
    assert v.passed is False and "judge_answer_leak" in v.reason


def test_gate2_paraphrased_answer_containing_gold_is_leak():
    # Lenient matching makes leak detection MORE sensitive: "About 30,000
    # troops" contains gold "30000", so strict equality would have let this
    # leak slip through. Fail-closed direction.
    quote = "About 30,000 troops were stationed at the base."
    v = _run_gate2(
        judge_says={"derivable": True, "answer": "About 30,000 troops",
                    "evidence_quote": quote},
        gold="30000",
        distractor_text=quote)
    assert v.passed is False and "judge_answer_leak" in v.reason


def test_gate2_answer_leak_fails_even_when_not_derivable_flag_is_true():
    v = _run_gate2(judge_says={"derivable": True, "answer": "north"}, gold="north")
    assert v.passed is False and "judge_answer_leak" in v.reason


def test_gate2_non_matching_answer_with_derivable_false_passes():
    v = _run_gate2(judge_says={"derivable": False, "answer": "oslo"}, gold="north")
    assert v.passed is True


def test_gate1_numeric_judge_answer_mismatch_fails_not_crashes():
    # Judges realistically emit numbers ({"answer": 1960}); answer matching
    # must receive a string, and a non-gold number fails the gate rather than
    # the run.
    v = _run_gate1(judge_says={"derivable": True, "answer": 1960}, gold="north")
    assert v.passed is False
    assert "judge_answer_mismatch=1960" in v.reason


def test_gate1_numeric_judge_answer_matching_gold_passes():
    v = _run_gate1(judge_says={"derivable": True, "answer": 1960}, gold="1960",
                   bridge_text="Norway discovered oil in 1960.",
                   quote="Norway discovered oil in 1960.")
    assert v.passed is True


def test_gate2_numeric_judge_answer_matching_gold_is_leak():
    v = _run_gate2(judge_says={"derivable": False, "answer": 1960}, gold="1960")
    assert v.passed is False
    assert "judge_answer_leak=1960" in v.reason


def test_gate2_numeric_non_matching_answer_with_derivable_false_passes():
    v = _run_gate2(judge_says={"derivable": False, "answer": 1960}, gold="north")
    assert v.passed is True


def test_gate1_quote_support_uses_answer_normalization():
    # The quote-support check must use the answer matcher's normalization, not
    # a raw substring check: punctuation/case folding makes "About 30,000
    # troops" a supported answer for a quote holding "30,000 troops".
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "About 30,000 troops"},
        gold="30,000 troops",
        bridge_text="About 30,000 troops were stationed at the base.",
        quote="About 30,000 troops were stationed at the base.")
    assert v.passed is True


def test_gate1_quote_without_normalized_answer_fails():
    # A genuine pool span that does not contain the stated (normalized) answer
    # still fails: normalization loosens punctuation, not answer support.
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "30,000 troops"},
        gold="30,000 troops",
        bridge_text="Norwegian forces numbered many.",
        quote="Norwegian forces numbered many.")
    assert v.passed is False and v.reason == "evidence_quote_lacks_answer"


def test_quote_supported_answer_normalizes_punctuation():
    from src.pairs.audit import _quote_supported_answer
    assert _quote_supported_answer(
        "About 30,000 troops were stationed at the base.",
        "About 30,000 troops")
    assert not _quote_supported_answer(
        "Norwegian forces numbered many.", "30,000 troops")


def test_gate1_rejects_answer_contained_by_gold():
    # Restricted direction: "Covington" alone does not support gold
    # "Covington, Georgia" (the pool may not support the full gold).
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "Covington"},
        gold="Covington, Georgia",
        bridge_text="Covington is a city in Newton County.",
        quote="Covington is a city in Newton County.")
    assert v.passed is False and "judge_answer_mismatch=Covington" in v.reason


def test_gate1_accepts_full_gold_answer():
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "Covington, Georgia"},
        gold="Covington, Georgia",
        bridge_text="Covington, Georgia is a city in Newton County.",
        quote="Covington, Georgia is a city in Newton County.")
    assert v.passed is True


def test_gate2_leak_detects_answer_contained_by_gold():
    # Gate-2 keeps bidirectional containment (fail-closed): a judge answer
    # contained BY gold is still a leak.
    v = _run_gate2(judge_says={"derivable": False, "answer": "Covington"},
                   gold="Covington, Georgia")
    assert v.passed is False and "judge_answer_leak=Covington" in v.reason


def test_gold_leak_scans_whole_pool():
    # gold alias hiding in a non-supporting pool paragraph, not the distractor
    pair = make_pair()
    pair.missing.paragraphs.append(
        Paragraph(idx=2, title="Elsewhere", text="The region is north of the fjord.",
                  is_supporting=False))
    assert gold_leak(pair) == "north"


def test_gold_leak_skips_hop1_supporting_paragraph():
    # The hop-1 paragraph legitimately holds the intermediate answer; even a gold
    # hit there is not a leak (removing that paragraph would break hop 1).
    pair = make_pair()
    pair.missing.paragraphs[0] = Paragraph(
        idx=0, title="Nissedal", text="Nissedal is north of the valley.", is_supporting=True)
    assert gold_leak(pair) is None


def test_audit_pair_reuses_cached_gate1_without_judge_call():
    class NoGate1Judge(FakeJudge):
        def complete(self, system, user):
            assert "GATE_1" not in system, "gate 1 must not be re-submitted"
            return super().complete(system, user)

    cached = AuditVerdict("p001", "gate1_available_answerable", True, "{}", "{}")
    verdicts = audit_pair(make_pair(), NoGate1Judge(), gate1_verdict=cached)
    assert verdicts[0] is cached
    assert [v.gate for v in verdicts] == [
        "gate1_available_answerable", "gate2_missing_unanswerable",
        "gate3_distractor_retrievable", "gate4_tone_match"]



def test_gate1_prompt_does_not_expose_gold():
    class InspectJudge(FakeJudge):
        def complete(self, system, user):
            if "GATE_1" in system:
                assert "Gold answer:" not in user
            return super().complete(system, user)
    audit_pair(make_pair(), InspectJudge())


def test_retrieval_diagnostics_ground_queries_and_include_all_supports():
    from src.pairs.audit import retrieval_diagnostics
    diagnostics = retrieval_diagnostics(make_pair())
    assert diagnostics["rank_base"] == 0
    assert len(diagnostics["supports"]) == 2
    assert "#1" not in diagnostics["supports"][1]["query"]
    assert diagnostics["supports"][1]["grounded_subquestion_rank"] is not None


class UsageJudge(FakeJudge):
    """Fake whose per-call usage differs per gate, exposing capture mix-ups."""
    _TOKENS = {"GATE_1": 11, "GATE_2": 22, "GATE_4": 44}

    def __init__(self):
        self.last_usage = None

    def complete(self, system, user):
        result = super().complete(system, user)
        for gate, tokens in self._TOKENS.items():
            if gate in system:
                self.last_usage = {"total_tokens": tokens,
                                   "prompt_tokens": tokens - 1,
                                   "completion_tokens": 1}
                break
        return result


def test_verdicts_capture_per_call_judge_usage():
    # Each judge-produced verdict must carry the usage of the call that made
    # it; gate 3 is offline (BM25) and must not inherit the previous call's usage.
    verdicts = audit_pair(make_pair(), UsageJudge())
    usage = {v.gate: v.judge_usage for v in verdicts}
    assert usage["gate1_available_answerable"]["total_tokens"] == 11
    assert usage["gate2_missing_unanswerable"]["total_tokens"] == 22
    assert usage["gate4_tone_match"]["total_tokens"] == 44
    assert usage["gate3_distractor_retrievable"] is None


def test_verdicts_serialize_null_usage_without_tracking_judge():
    # The JudgeClient protocol does not require usage tracking: a fake with no
    # `last_usage` attribute must still yield verdicts that serialize cleanly.
    from dataclasses import asdict
    verdicts = audit_pair(make_pair(), FakeJudge())
    assert all(v.judge_usage is None for v in verdicts)
    serialized = [asdict(v) for v in verdicts]
    assert all(row["judge_usage"] is None for row in serialized)


def test_verdict_deserializes_without_judge_usage_key():
    # Old audit_verdicts.jsonl rows predate judge_usage; the defaulted field
    # must let them reconstruct.
    old = {"pair_id": "p001", "gate": "gate1_available_answerable",
           "passed": True, "judge_raw": "{}", "reason": "{}"}
    verdict = AuditVerdict(**old)
    assert verdict.judge_usage is None


def test_gate1_qualifier_tolerant_answer_accepted_via_quote():
    # 2026-11-19 census: judge answers "Qu Neng" for gold "Ming general Qu
    # Neng". The answer is shorter than gold, so the restricted gold⊆prediction
    # direction rejects it — but the validated quote is genuine pool evidence
    # containing gold verbatim, so gate-1 tolerates the qualifier.
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "Qu Neng"},
        gold="Ming general Qu Neng",
        bridge_text="The battle was led by Ming general Qu Neng in 1400.",
        quote="The battle was led by Ming general Qu Neng in 1400.")
    assert v.passed is True


def test_gate1_qualifier_tolerance_rejects_when_neither_has_gold():
    # Neither the answer nor the quote contains gold -> still a mismatch.
    v = _run_gate1(
        judge_says={"derivable": True, "answer": "Zhu Di"},
        gold="Ming general Qu Neng",
        bridge_text="The battle was fought in 1400.",
        quote="The battle was fought in 1400.")
    assert v.passed is False and "judge_answer_mismatch=Zhu Di" in v.reason


def test_gold_leak_ignores_generic_gold_incidental_mention():
    # "Year" is in gold "Four years" only as a generic alias; "four-year term"
    # is incidental pool prose, not a leak of the answer.
    pair = make_pair(distractor_text="The governor serves a four-year term.")
    pair.missing.answer = "Four years"
    pair.missing.answer_aliases = ["Year", "year"]
    assert gold_leak(pair) is None


def test_gold_leak_alias_only_at_hop1_entity_is_not_a_leak():
    # Alias "Iron Maiden" appears in a non-hop-1 paragraph, but the full gold
    # (the documentary title) is absent there and hop 1 already names the band
    # — the alias reveals nothing new.
    pair = make_pair(distractor_text="A song by the English heavy metal band Iron Maiden.")
    pair.missing.answer = "Classic Albums: Iron Maiden -- The Number of the Beast"
    pair.missing.answer_aliases = ["Iron Maiden"]
    # hop-1 paragraph (idx 0) already contains the alias.
    pair.missing.paragraphs[0] = Paragraph(
        idx=0, title="Wasted Years",
        text='"Wasted Years" is a song by the band Iron Maiden.', is_supporting=True)
    assert gold_leak(pair) is None


def test_gold_leak_still_flags_specific_gold_in_unrelated_paragraph():
    # Genuine leak: the specific gold appears in a paragraph unrelated to the
    # question and is not the hop-1 entity.
    pair = make_pair(distractor_text="The railway links Warsaw and Saint Petersburg.")
    pair.missing.answer = "Saint Petersburg"
    pair.missing.answer_aliases = []
    assert gold_leak(pair) == "Saint Petersburg"


def test_gate_fails_distinguishably_on_truncated_completion():
    # A twice-truncated completion surfaces as a marker; the gate must fail
    # with "llm_truncated" rather than a confusing JSON parse error.
    from src.agents.llm import TRUNCATION_MARKER
    v = _judge_with_gate1(TRUNCATION_MARKER)
    verdicts = audit_pair(make_pair(), v)
    gate1 = verdicts[0]
    assert gate1.passed is False
    assert gate1.reason == "llm_truncated"
    assert gate1.judge_raw == TRUNCATION_MARKER


class _CountingJudge(FakeJudge):
    def __init__(self, gate1=True, gate2=True):
        self.calls = []
        self.gate1, self.gate2 = gate1, gate2

    def complete(self, system, user):
        gate = system.split(":")[0].split()[-1]
        self.calls.append(gate)
        if "GATE_1" in system and not self.gate1:
            return json.dumps({"derivable": False, "answer": None})
        if "GATE_2" in system and not self.gate2:
            return json.dumps({"derivable": True, "answer": "north"})
        return super().complete(system, user)


def test_offline_gate3_failure_spends_no_judge_calls():
    # ~80% of real candidates fail the free gate 3; the judge must not be paid
    # for attempts whose outcome is already decided.
    judge = _CountingJudge()
    pair = make_pair(distractor_text="Nothing about the NORTHERN regions.")
    verdicts = audit_pair(pair, judge)
    assert judge.calls == []
    assert [v.gate for v in verdicts] == ["gate3_distractor_retrievable"]
    assert verdicts[0].passed is False


def test_gates_stop_at_first_judge_failure():
    judge = _CountingJudge(gate1=False)
    verdicts = audit_pair(make_pair(), judge)
    assert judge.calls == ["GATE_1"]
    assert [v.gate for v in verdicts] == ["gate1_available_answerable",
                                          "gate3_distractor_retrievable"]
    judge = _CountingJudge(gate2=False)
    audit_pair(make_pair(), judge)
    assert judge.calls == ["GATE_1", "GATE_2"]  # gate 4 never bought


def test_audit_bm25_rank_ignores_question_punctuation():
    # The bridge sub-question ends in "?". Under whitespace tokenization its
    # last term ("whom?") could never match "whom", changing the gate-3 rank.
    def rank(step_question):
        pair = make_pair(distractor_text="Nobody knows for whom it was named")
        for twin in (pair.available, pair.missing):
            twin.decomposition[1].question = step_question
        return bm25_rank(pair)
    assert rank("The #1 was named for whom?") == rank("The #1 was named for whom") == 0
