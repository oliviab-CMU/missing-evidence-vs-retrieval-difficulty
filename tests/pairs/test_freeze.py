import json
from pathlib import Path
from src.pairs.schema import Pair, Twin, Paragraph, DecompositionStep, to_jsonl
from src.pairs.load_musique import MusiqueExample
from src.pairs.distractor import DistractorCandidate
from src.pairs.audit import JudgeClient
from src.pairs.freeze import (build_candidates, audit_and_freeze, write_sets,
                              FreezeResult, load_progress, progress_path_for)

def toy_pair(pid, split="dev"):
    avail_para = Paragraph(idx=0, title="Nissedal", text="Nissedal is a valley in Norway.", is_supporting=True)
    bridge = Paragraph(idx=1, title="Norway", text="Norway is named after the north.", is_supporting=True)
    distractor = Paragraph(idx=1, title="Norway", text="Norway has long winters.", is_supporting=False)
    decomp = [DecompositionStep(id=1, question="q1", answer="Norway", paragraph_support_idx=0),
              DecompositionStep(id=2, question="q2", answer="north", paragraph_support_idx=1)]
    q = "What is the country where Nissedal is located named after?"
    available = Twin(condition="available", question=q, answer="north", answer_aliases=["North"],
                     paragraphs=[avail_para, bridge], removed_paragraph_idx=None, distractor=None,
                     decomposition=decomp)
    missing = Twin(condition="missing", question=q, answer="north", answer_aliases=["North"],
                   paragraphs=[avail_para, distractor], removed_paragraph_idx=1, distractor=distractor,
                   decomposition=decomp)
    return Pair(pair_id=pid, musique_id=f"2hop__{pid}", available=available, missing=missing,
                split=split, status="candidate")

class AllPassJudge(JudgeClient):
    def complete(self, system, user):
        if "GATE_1" in system:
            return json.dumps({"derivable": True, "answer": "north",
                               "evidence_quote": "Norway is named after the north."})
        if "GATE_2" in system:
            return json.dumps({"derivable": False, "answer": None})
        return json.dumps({"tone_match": True, "reason": "ok"})

def test_freeze_splits_and_writes(tmp_path):
    pairs = [(toy_pair(f"p{i:03d}"), []) for i in range(5)]
    result = audit_and_freeze(pairs, AllPassJudge(), dev_n=3, heldout_n=2, seed=7)
    assert len(result.dev) == 3 and len(result.heldout) == 2
    assert all(p.status == "frozen" for p in result.dev + result.heldout)
    assert result.fingerprint["counts"] == {"dev": 3, "heldout": 2, "rejected": 0}
    assert result.fingerprint["seed"] == 7
    assert result.fingerprint["undersized"] is False
    out = tmp_path / "sets"
    write_sets(result, str(out))
    assert (out / "dev_pairs.jsonl").exists()
    assert (out / "heldout_pairs.jsonl").exists()
    fp = json.loads((out / "pairs_fingerprint.json").read_text())
    assert "sha256" in fp and fp["counts"]["dev"] == 3
    assert fp["seed"] == 7 and fp["undersized"] is False


def test_undersized_freeze_is_flagged(tmp_path, capsys):
    # C2: fewer survivors than dev_n+heldout_n must be visible in the fingerprint
    # (and warned about), not silently presented as a complete frozen set.
    pairs = [(toy_pair(f"p{i:03d}"), []) for i in range(2)]
    result = audit_and_freeze(pairs, AllPassJudge(), dev_n=3, heldout_n=2, seed=7)
    assert len(result.dev) == 2 and result.heldout == []
    assert result.fingerprint["undersized"] is True
    assert result.fingerprint["requested"] == {"dev": 3, "heldout": 2}
    assert "shortfall 3" in capsys.readouterr().out
    out = tmp_path / "sets"
    write_sets(result, str(out))
    fp = json.loads((out / "pairs_fingerprint.json").read_text())
    assert fp["undersized"] is True
    # The counts still reflect what was actually frozen.
    assert fp["counts"]["dev"] == 2 and fp["counts"]["heldout"] == 0


def test_rejected_pairs_are_reported():
    class FailJudge(JudgeClient):
        def complete(self, system, user):
            if "GATE_1" in system:
                return json.dumps({"derivable": True, "answer": "north",
                               "evidence_quote": "Norway is named after the north."})
            if "GATE_2" in system:
                return json.dumps({"derivable": True, "answer": "leak"})  # gate 2 fails
            return json.dumps({"tone_match": True, "reason": "ok"})
    pairs = [(toy_pair("p000"), [])]
    result = audit_and_freeze(pairs, FailJudge(), dev_n=1, heldout_n=1)
    assert result.dev == [] and result.heldout == []
    assert result.rejected == [("p000", "gate2_missing_unanswerable")]

def test_fingerprint_reports_yield_and_cost():
    # Yield must be measurable so `--n` can be sized from observed audit costs.
    class TwoPassJudge(AllPassJudge):
        def __init__(self):
            self.gate2_calls = 0
        def complete(self, system, user):
            if "GATE_2" in system:
                self.gate2_calls += 1
                if self.gate2_calls > 2:
                    return json.dumps({"derivable": True, "answer": "leak"})
            return super().complete(system, user)

    pairs = [(toy_pair(f"p{i:03d}"), []) for i in range(5)]
    result = audit_and_freeze(pairs, TwoPassJudge(), dev_n=5, heldout_n=0,
                              judge_cost=0.25)
    assert result.fingerprint["yield"] == {"passed": 2, "candidates": 5,
                                           "rate": 0.4}
    assert result.fingerprint["audit_cost_usd"] == 0.25


def test_fingerprint_yield_with_no_candidates():
    result = audit_and_freeze([], AllPassJudge(), dev_n=1, heldout_n=1)
    assert result.fingerprint["yield"] == {"passed": 0, "candidates": 0,
                                           "rate": 0.0}
    # No cost source supplied -> explicit None, not a fabricated zero.
    assert result.fingerprint["audit_cost_usd"] is None


def test_fingerprint_reads_cost_from_judge_ledger():
    # The --audit path does not thread a cost arg: the judge's own ledger is
    # read after the gates ran, so the fingerprint reflects real audit spend.
    class CostlyJudge(AllPassJudge):
        total_cost_usd = 0.0
        def complete(self, system, user):
            self.total_cost_usd += 0.01
            return super().complete(system, user)

    judge = CostlyJudge()
    result = audit_and_freeze([(toy_pair("p000"), [])], judge, dev_n=1, heldout_n=0)
    assert result.fingerprint["audit_cost_usd"] == judge.total_cost_usd
    assert result.fingerprint["audit_cost_usd"] > 0


def test_gate1_failure_stops_distractor_retries():
    # Gate-1 failures are guaranteed rejections (the available twin never
    # changes), so retrying further distractors only burns gate-2/gate-4 judge
    # calls. Exactly one candidate must be evaluated.
    class Gate1FailJudge(JudgeClient):
        def __init__(self):
            self.calls = {"gate1": 0, "gate2": 0, "gate4": 0}
        def complete(self, system, user):
            if "GATE_1" in system:
                self.calls["gate1"] += 1
                return json.dumps({"derivable": False, "answer": None})
            if "GATE_2" in system:
                self.calls["gate2"] += 1
                return json.dumps({"derivable": False, "answer": None})
            self.calls["gate4"] += 1
            return json.dumps({"tone_match": True, "reason": "ok"})
    cands = [
        DistractorCandidate(
            Paragraph(idx=0, title="Norway", text="Norway has long winters.", is_supporting=False),
            "same_pool", "first"),
        DistractorCandidate(
            Paragraph(idx=0, title="Norway", text="Norway has cold winters.", is_supporting=False),
            "same_pool", "second"),
    ]
    judge = Gate1FailJudge()
    result = audit_and_freeze([(toy_pair("p000"), cands)], judge, dev_n=1, heldout_n=1)
    assert result.rejected == [("p000", "gate1_available_answerable")]
    # Cheapest-first ordering + gate-1 short-circuit: the offline gate 3 passes
    # on this fixture (the distractor itself matches the bridge query), then
    # gate 1 fails and stops the attempt -- gate 2 and gate 4 are never bought.
    assert judge.calls == {"gate1": 1, "gate2": 0, "gate4": 0}
    assert len(result.audit_log) == 1


def toy_example(eid, name):
    paras = [
        Paragraph(idx=0, title=name, text=f"{name} is a place.", is_supporting=True),
        Paragraph(idx=1, title=f"{name} region", text=f"The {name} region has history.", is_supporting=True),
        Paragraph(idx=2, title="Extra", text=f"Unrelated facts about {name} surroundings.", is_supporting=False),
    ]
    decomp = [DecompositionStep(id=1, question="q1", answer=name, paragraph_support_idx=0),
              DecompositionStep(id=2, question="q2", answer="history", paragraph_support_idx=1)]
    return MusiqueExample(id=eid, question=f"Question about {name}?", answer="history",
                          answer_aliases=[], decomposition=decomp, paragraphs=paras)

def test_build_candidates_is_deterministic():
    examples = [toy_example(f"ex{i}", f"Name{i}") for i in range(6)]
    first = [(p.pair_id, p.musique_id) for p, _ in build_candidates(examples, seed=0)]
    again = [(p.pair_id, p.musique_id) for p, _ in build_candidates(examples, seed=0)]
    other = [(p.pair_id, p.musique_id) for p, _ in build_candidates(examples, seed=1)]
    assert first == again and len(first) > 1
    assert other != first

def test_candidate_fallback_retries_next_distractor():
    class FlipJudge(JudgeClient):
        def __init__(self):
            self.gate2_calls = 0
        def complete(self, system, user):
            if "GATE_1" in system:
                return json.dumps({"derivable": True, "answer": "north",
                               "evidence_quote": "Norway is named after the north."})
            if "GATE_2" in system:
                self.gate2_calls += 1
                # first attempt leaks; the rebuilt pair is unanswerable
                ok = self.gate2_calls > 1
                return json.dumps({"derivable": False if ok else True,
                                   "answer": None if ok else "leak"})
            return json.dumps({"tone_match": True, "reason": "ok"})
    pair = toy_pair("p000")
    first_cand = DistractorCandidate(
        Paragraph(idx=0, title="Norway", text="Norway has long winters.", is_supporting=False),
        "same_pool", "first")
    second_cand = DistractorCandidate(
        Paragraph(idx=0, title="Norway", text="Norway has cold winters.", is_supporting=False),
        "same_pool", "second")
    result = audit_and_freeze([(pair, [first_cand, second_cand])], FlipJudge(),
                              dev_n=1, heldout_n=1)
    assert result.rejected == []
    assert len(result.dev) == 1 and result.heldout == []
    accepted = result.dev[0]
    assert accepted.status == "frozen"
    assert accepted.missing.distractor.text == "Norway has cold winters."


def test_gate1_is_cached_across_distractor_retries():
    # Gate 1 tests the available twin, identical across retries for the same pair;
    # it must be submitted to the judge exactly once.
    class CountingFlipJudge(JudgeClient):
        def __init__(self):
            self.gate1_prompts = []
            self.gate2_calls = 0
        def complete(self, system, user):
            if "GATE_1" in system:
                self.gate1_prompts.append(system)
                return json.dumps({"derivable": True, "answer": "north",
                               "evidence_quote": "Norway is named after the north."})
            if "GATE_2" in system:
                self.gate2_calls += 1
                ok = self.gate2_calls > 1
                return json.dumps({"derivable": False if ok else True,
                                   "answer": None if ok else "leak"})
            return json.dumps({"tone_match": True, "reason": "ok"})
    pair = toy_pair("p000")
    cands = [
        DistractorCandidate(
            Paragraph(idx=0, title="Norway", text="Norway has long winters.", is_supporting=False),
            "same_pool", "first"),
        DistractorCandidate(
            Paragraph(idx=0, title="Norway", text="Norway has cold winters.", is_supporting=False),
            "same_pool", "second"),
    ]
    judge = CountingFlipJudge()
    result = audit_and_freeze([(pair, cands)], judge, dev_n=1, heldout_n=1)
    assert result.rejected == [] and len(result.dev) == 1
    assert len(judge.gate1_prompts) == 1
    assert judge.gate2_calls == 2


def test_gate1_cached_only_per_pair_id():
    # Two different pairs must each get their own gate-1 evaluation.
    class CountingJudge(AllPassJudge):
        def __init__(self):
            self.gate1_calls = 0
        def complete(self, system, user):
            if "GATE_1" in system:
                self.gate1_calls += 1
            return super().complete(system, user)
    judge = CountingJudge()
    pairs = [(toy_pair("p000"), []), (toy_pair("p001"), [])]
    audit_and_freeze(pairs, judge, dev_n=2, heldout_n=0)
    assert judge.gate1_calls == 2


def test_fingerprint_carries_per_split_digests(tmp_path):
    # The runner verifies whichever split file it loaded against these.
    from src.pairs.freeze import pairs_digest
    pairs = [(toy_pair(f"p{i:03d}"), []) for i in range(5)]
    result = audit_and_freeze(pairs, AllPassJudge(), dev_n=3, heldout_n=2, seed=7)
    assert result.fingerprint["split_sha256"]["dev"] == pairs_digest(result.dev)
    assert result.fingerprint["split_sha256"]["heldout"] == pairs_digest(result.heldout)
    assert (result.fingerprint["split_sha256"]["dev"]
            != result.fingerprint["split_sha256"]["heldout"])


def test_build_candidates_uses_full_corpus_index():
    # Entity-matched supply must not depend on audit n: a match living outside
    # the sampled slice must still be offered. "Matchi" is hop-1 of the only
    # example inside the n=1 sample; its match paragraph lives in an example
    # that the sample never includes.
    examples = [toy_example("ex0", "Matchi")] + [toy_example(f"ex{i}", f"Other{i}") for i in range(1, 6)]
    from src.pairs.schema import Paragraph as P
    examples.append(MusiqueExample(
        id="far", question="q", answer="a", answer_aliases=[],
        decomposition=[DecompositionStep(id=1, question="q",
                                         answer="Matchi", paragraph_support_idx=0)],
        paragraphs=[P(idx=0, title="Far away",
                      text="Matchi appeared in a distant sample.", is_supporting=False)]))
    # n_pairs=1 with seed chosen so ex0 is the sample is fragile; assert on
    # whichever single example is sampled by scanning seeds for ex0.
    sampled = None
    for seed in range(20):
        cands = build_candidates(examples, seed=seed, n_pairs=1)
        if cands and cands[0][0].musique_id == "ex0":
            sampled = cands[0][1]
            break
    assert sampled is not None
    assert any(c.source == "entity_matched" and c.paragraph.title == "Far away"
               for c in sampled)


def toy_hard_pair(pid):
    """Pair whose hop-2 support is outranked beyond the top-5.

    Eight filler paragraphs contain every bridge-query token, the hop-2
    support contains none, and ten neutral paragraphs keep the query terms'
    IDF positive. The replacement distractor matches the bridge query (so it
    passes gate-3) and does not leak the gold.
    """
    q = "where was the treaty signed?"
    supports = [
        Paragraph(idx=0, title="Treaty", text="The treaty was signed in 1905.",
                  is_supporting=True),
        Paragraph(idx=1, title="Venue", text="A hall in the old quarter.",
                  is_supporting=True),
    ]
    fillers = [Paragraph(idx=2 + i, title=f"Filler{i}",
                         text=("was the treaty signed where the treaty was signed "
                               f"that was where it was signed {i}"),
                         is_supporting=False) for i in range(8)]
    neutral = [Paragraph(idx=10 + i, title=f"Neutral{i}",
                         text=f"Unrelated encyclopedic facts number {i}.",
                         is_supporting=False) for i in range(10)]
    distractor = Paragraph(idx=1, title="Venue",
                           text=("was the treaty signed where the treaty was signed "
                                 "that was where it was signed"),
                           is_supporting=False)
    decomp = [DecompositionStep(id=1, question="what was signed?",
                                answer="treaty", paragraph_support_idx=0),
              DecompositionStep(id=2, question="where was the #1 signed?",
                                answer="1905", paragraph_support_idx=1)]
    available = Twin(condition="available", question=q, answer="1905",
                     answer_aliases=[], paragraphs=supports + fillers + neutral,
                     removed_paragraph_idx=None, distractor=None,
                     decomposition=decomp)
    missing = Twin(condition="missing", question=q, answer="1905",
                   answer_aliases=[],
                   paragraphs=supports[:1] + [distractor] + fillers + neutral,
                   removed_paragraph_idx=1, distractor=distractor,
                   decomposition=decomp)
    return Pair(pair_id=pid, musique_id=f"2hop__{pid}", available=available,
                missing=missing, split="dev", status="candidate")


class HardPassJudge(AllPassJudge):
    """All-pass judge for both toy fixtures: gate-1 quotes match each pool."""
    def complete(self, system, user):
        if "GATE_1" in system:
            if "Nissedal" in user:
                return json.dumps({"derivable": True, "answer": "north",
                                   "evidence_quote": "Norway is named after the north."})
            return json.dumps({"derivable": True, "answer": "1905",
                               "evidence_quote": "The treaty was signed in 1905."})
        return super().complete(system, user)


def test_hard_quota_reserves_hard_pairs_even_when_easy_sorts_earlier():
    # Easy candidates appear first in the audit order; the two hard passers
    # must still be frozen when dev_n equals the quota.
    pair_cands = [(toy_pair(f"e{i}"), []) for i in range(5)]
    pair_cands += [(toy_hard_pair(f"h{i}"), []) for i in range(2)]
    result = audit_and_freeze(pair_cands, HardPassJudge(), dev_n=2, heldout_n=0,
                              hard_quota=2)
    assert {p.pair_id for p in result.dev} == {"h0", "h1"}
    assert all(p.hard is True for p in result.dev)
    assert result.fingerprint["hard"] == {"frozen": 2, "quota": 2,
                                          "shortfall": 0, "dev": 2, "heldout": 0}


def test_hard_quota_shortfall_logs_and_proceeds(capsys):
    # Only one hard pair passes gates; quota 2 cannot be met. The audit must
    # log the shortfall, freeze what passed, and fill the rest with easy pairs
    # -- never relax a gate.
    class HardFailsJudge(HardPassJudge):
        def __init__(self):
            self.gate2_calls = 0
        def complete(self, system, user):
            if "GATE_2" in system:
                self.gate2_calls += 1
                # Hard pairs are audited first, in order: call 2 is hard1.
                if self.gate2_calls == 2:
                    return json.dumps({"derivable": True, "answer": "leak"})
            return super().complete(system, user)
    pair_cands = [(toy_hard_pair("hard0"), []),
                  (toy_hard_pair("hard1"), []),
                  (toy_pair("easy0"), []), (toy_pair("easy1"), [])]
    result = audit_and_freeze(pair_cands, HardFailsJudge(), dev_n=3, heldout_n=0,
                              hard_quota=2)
    out = capsys.readouterr().out
    assert "hard-pair quota unmet" in out and "quota 2" in out
    assert result.fingerprint["hard"] == {"frozen": 1, "quota": 2,
                                          "shortfall": 1, "dev": 1, "heldout": 0}
    ids = {p.pair_id for p in result.dev}
    assert "hard0" in ids
    # hard1 legitimately fails gate-2 — the gate is not relaxed to fill quota.
    assert result.rejected == [("hard1", "gate2_missing_unanswerable")]
    assert len(result.dev) == 3
    hard_records = [p for p in result.dev if p.pair_id == "hard0"]
    assert hard_records[0].hard is True
    assert all(p.hard is False for p in result.dev if p.pair_id.startswith("easy"))
    # Round-trip: the frozen record's hard flag survives serialization.
    from src.pairs.schema import from_jsonl, to_jsonl
    assert from_jsonl(to_jsonl(hard_records[0])).hard is True


def test_hard_quota_stratifies_hard_pairs_across_both_splits():
    # Dev-first filling put nearly every hard pair in dev, leaving heldout
    # easy-only -- calibration and evaluation then measured different
    # difficulty mixes. With 8 hard frozen, dev 5 / heldout 10, dev gets
    # round(5/15 * 8) = 3 and heldout the other 5.
    pair_cands = [(toy_hard_pair(f"h{i}"), []) for i in range(8)]
    pair_cands += [(toy_pair(f"e{i}"), []) for i in range(7)]
    result = audit_and_freeze(pair_cands, HardPassJudge(), dev_n=5,
                              heldout_n=10, hard_quota=8)
    assert len(result.dev) == 5 and len(result.heldout) == 10
    dev_hard = [p.pair_id for p in result.dev if p.hard]
    heldout_hard = [p.pair_id for p in result.heldout if p.hard]
    assert len(dev_hard) == 3 and len(heldout_hard) == 5
    # Audit order preserved within each split's hard stratum.
    assert dev_hard == ["h0", "h1", "h2"]
    assert heldout_hard == ["h3", "h4", "h5", "h6", "h7"]
    # No split is easy-only; easy pairs fill the remaining capacity.
    assert all(not p.hard for p in result.dev[3:])
    assert all(not p.hard for p in result.heldout[5:])
    assert result.fingerprint["hard"] == {"frozen": 8, "quota": 8,
                                          "shortfall": 0, "dev": 3, "heldout": 5}


def test_hard_quota_dev_first_enrichment_is_impossible():
    # Regression for the original bug: with 8 hard frozen and dev 5 / heldout
    # 10, dev-first filling produced 5 hard in dev and 0 in heldout.
    pair_cands = [(toy_hard_pair(f"h{i}"), []) for i in range(8)]
    pair_cands += [(toy_pair(f"e{i}"), []) for i in range(7)]
    result = audit_and_freeze(pair_cands, HardPassJudge(), dev_n=5,
                              heldout_n=10, hard_quota=8)
    assert sum(1 for p in result.dev if p.hard) == 3
    assert sum(1 for p in result.heldout if p.hard) == 5


def test_hard_quota_zero_preserves_original_ordering():
    # quota 0 must reproduce the pre-stratification behavior exactly: the
    # frozen set in audit order, dev filled first.
    pair_cands = [(toy_pair("e0"), []), (toy_hard_pair("h0"), []),
                  (toy_pair("e1"), []), (toy_hard_pair("h1"), []),
                  (toy_pair("e2"), [])]
    result = audit_and_freeze(pair_cands, HardPassJudge(), dev_n=5,
                              heldout_n=0, hard_quota=0)
    assert [p.pair_id for p in result.dev] == ["e0", "h0", "e1", "h1", "e2"]
    assert result.fingerprint["hard"] == {"frozen": 2, "quota": 0,
                                          "shortfall": 0, "dev": 2, "heldout": 0}


def test_hard_too_few_to_cover_both_splits_logs_and_goes_to_dev(capsys):
    # A single hard pair cannot seed both splits; all of it goes to dev and
    # the run says so rather than silently leaving heldout easy-only.
    pair_cands = [(toy_hard_pair("h0"), []), (toy_pair("e0"), []),
                  (toy_pair("e1"), [])]
    result = audit_and_freeze(pair_cands, HardPassJudge(), dev_n=2,
                              heldout_n=1, hard_quota=1)
    assert "hard pairs too few to stratify" in capsys.readouterr().out
    assert sum(1 for p in result.dev if p.hard) == 1
    assert sum(1 for p in result.heldout if p.hard) == 0
    assert result.fingerprint["hard"]["dev"] == 1
    assert result.fingerprint["hard"]["heldout"] == 0


def test_fingerprint_records_per_split_hard_counts(tmp_path):
    # The composition must be auditable from the artifact alone.
    pair_cands = [(toy_hard_pair(f"h{i}"), []) for i in range(6)]
    pair_cands += [(toy_pair(f"e{i}"), []) for i in range(6)]
    result = audit_and_freeze(pair_cands, HardPassJudge(), dev_n=4,
                              heldout_n=4, hard_quota=6)
    write_sets(result, str(tmp_path))
    fp = json.loads((tmp_path / "pairs_fingerprint.json").read_text())
    # round(4/8 * 6) = 3 in dev, the other 3 in heldout.
    assert fp["hard"] == {"frozen": 6, "quota": 6, "shortfall": 0,
                          "dev": 3, "heldout": 3}
    assert sum(1 for p in result.dev if p.hard) == 3
    assert sum(1 for p in result.heldout if p.hard) == 3


def test_hard_flag_defaults_off_and_is_backward_compatible():
    pairs = [(toy_pair("p000"), [])]
    result = audit_and_freeze(pairs, AllPassJudge(), dev_n=1, heldout_n=0)
    assert result.dev[0].hard is False
    # Records written before the field existed still deserialize (None).
    from src.pairs.schema import from_jsonl, to_jsonl
    import json as _json
    d = _json.loads(to_jsonl(toy_pair("old")))
    assert "hard" not in d  # a None hard serializes as an omission
    assert from_jsonl(_json.dumps(d)).hard is None


def test_pairs_digest_is_order_independent():
    from src.pairs.freeze import pairs_digest
    a, b = toy_pair("p001"), toy_pair("p002")
    assert pairs_digest([a, b]) == pairs_digest([b, a])


def test_audit_preserves_raw_verdicts_and_retrieval_metadata(tmp_path):
    result = audit_and_freeze([(toy_pair("p"), [])], AllPassJudge(), dev_n=1, heldout_n=0)
    write_sets(result, str(tmp_path))
    entries = [json.loads(s) for s in (tmp_path / "audit_verdicts.jsonl").read_text().splitlines()]
    assert entries[0]["pair"]["musique_id"] == "2hop__p"
    assert entries[0]["verdicts"][0]["judge_raw"]
    assert entries[0]["passed"]
    assert "retrieval" in result.dev[0].construction


class UsageJudge(AllPassJudge):
    """All-pass judge with a config and per-call usage, like the real client."""
    def __init__(self, tokens_per_call=10):
        from types import SimpleNamespace
        self.cfg = SimpleNamespace(model="judge-m", temperature=0.0,
                                   max_tokens=1024, api_seed=None,
                                   reasoning_effort="high",
                                   use_max_completion_tokens=False,
                                   api_key="secret")
        self._tokens = tokens_per_call
        self.last_usage = None
        self.total_tokens = 0

    def complete(self, system, user):
        self.last_usage = {"total_tokens": self._tokens,
                           "prompt_tokens": self._tokens - 2,
                           "completion_tokens": 2}
        self.total_tokens += self._tokens
        return super().complete(system, user)


def test_judge_summary_counts_calls_and_tokens_per_gate(tmp_path):
    pairs = [(toy_pair(f"p{i:03d}"), []) for i in range(3)]
    judge = UsageJudge(tokens_per_call=10)
    result = audit_and_freeze(pairs, judge, dev_n=3, heldout_n=0)
    summary = result.judge_summary
    # 3 pairs x (gate1 + gate2 + gate4) judge calls; gate3 is offline.
    assert set(summary["by_gate"]) == {
        "gate1_available_answerable", "gate2_missing_unanswerable", "gate4_tone_match"}
    assert summary["judge_calls"] == 9
    for gate in summary["by_gate"].values():
        assert gate == {"calls": 3, "total_tokens": 30}
    assert summary["total_tokens"] == judge.total_tokens == 90
    assert summary["model"] == "judge-m"
    # The summary mirrors the reproducible judge config; the api_key never leaks.
    assert summary["config"]["reasoning_effort"] == "high"
    assert summary["config"]["use_max_completion_tokens"] is False
    assert summary["config"]["model"] == "judge-m"
    assert "api_key" not in summary["config"]
    write_sets(result, str(tmp_path))
    on_disk = json.loads((tmp_path / "judge_summary.json").read_text())
    assert on_disk == summary


def test_judge_summary_tolerates_judge_without_accounting(tmp_path):
    # The base AllPassJudge has no cfg/last_usage/total_tokens: the audit must
    # still finish and record what it can rather than crash over logging.
    result = audit_and_freeze([(toy_pair("p"), [])], AllPassJudge(),
                              dev_n=1, heldout_n=0)
    summary = result.judge_summary
    assert summary["model"] is None
    assert summary["config"] == {}
    assert summary["total_tokens"] is None
    assert summary["judge_calls"] == 3  # gate1 + gate2 + gate4
    assert summary["by_gate"]["gate2_missing_unanswerable"] == {
        "calls": 1, "total_tokens": 0}
    write_sets(result, str(tmp_path))
    assert (tmp_path / "judge_summary.json").exists()


def test_cached_gate1_calls_counted_once_in_summary():
    # A cached gate-1 verdict is reused across retries; its call was counted on
    # the attempt that made it and must not inflate the per-gate call count.
    class FlipJudge(UsageJudge):
        def __init__(self):
            super().__init__()
            self.gate2_calls = 0
        def complete(self, system, user):
            if "GATE_2" in system:
                self.gate2_calls += 1
                ok = self.gate2_calls > 1
                self.last_usage = {"total_tokens": 5, "prompt_tokens": 4,
                                   "completion_tokens": 1}
                return json.dumps({"derivable": False if ok else True,
                                   "answer": None if ok else "leak"})
            return super().complete(system, user)
    # `ex_cands = cands[1:]` is the retry list: the second candidate drives the
    # retry, so two candidates are needed for gate 2 to run twice.
    cands = [
        DistractorCandidate(
            Paragraph(idx=0, title="Norway", text="Norway has long winters.",
                      is_supporting=False), "same_pool", "first"),
        DistractorCandidate(
            Paragraph(idx=0, title="Norway", text="Norway has cold winters.",
                      is_supporting=False), "same_pool", "second"),
    ]
    result = audit_and_freeze([(toy_pair("p000"), cands)], FlipJudge(),
                              dev_n=1, heldout_n=0)
    by_gate = result.judge_summary["by_gate"]
    assert by_gate["gate1_available_answerable"]["calls"] == 1
    assert by_gate["gate2_missing_unanswerable"]["calls"] == 2


def test_audit_stops_once_target_is_filled():
    # Candidates past the target could never be used; auditing them is waste.
    class CountingJudge(AllPassJudge):
        calls = 0
        def complete(self, system, user):
            CountingJudge.calls += 1
            return super().complete(system, user)
    judge = CountingJudge()
    pairs = [(toy_pair(f"p{i:03d}"), []) for i in range(10)]
    result = audit_and_freeze(pairs, judge, dev_n=2, heldout_n=1)
    assert [p.pair_id for p in result.dev + result.heldout] == ["p000", "p001", "p002"]
    assert judge.calls == 3 * 3  # three pairs x gates 1, 2, 4
    assert result.fingerprint["yield"]["candidates"] == 3
    assert result.fingerprint["candidates_built"] == 10
    assert result.fingerprint["stopped_early"] is True


def test_gate1_failure_does_not_retry_other_distractors():
    class Gate1FailJudge(AllPassJudge):
        def __init__(self):
            self.calls = 0
        def complete(self, system, user):
            self.calls += 1
            return json.dumps({"derivable": False, "answer": None})
    cands = [DistractorCandidate(Paragraph(idx=0, title="Norway", text=t, is_supporting=False),
                                 "entity_matched", t)
             for t in ("Norway has long winters.", "Norway has cold winters.", "Norway has dark winters.")]
    judge = Gate1FailJudge()
    result = audit_and_freeze([(toy_pair("p000"), cands)], judge, dev_n=1, heldout_n=0)
    assert result.rejected == [("p000", "gate1_available_answerable")]
    assert judge.calls == 1
    assert len(result.audit_log) == 1


def test_parallel_audit_freezes_the_same_set_as_sequential():
    import threading
    class ThreadSafeFlakyJudge(JudgeClient):
        """Gate 2 leaks for every third pair; deterministic per prompt."""
        def __init__(self):
            self.lock = threading.Lock()
        def complete(self, system, user):
            if "GATE_2" in system and "p003" in user:
                return json.dumps({"derivable": True, "answer": "leak"})
            return AllPassJudge().complete(system, user)
    def build():
        out = []
        for i in range(9):
            pair = toy_pair(f"p{i:03d}")
            pair.missing.question = pair.available.question = f"{pair.available.question} p{i:03d}"
            out.append((pair, []))
        return out
    seq = audit_and_freeze(build(), ThreadSafeFlakyJudge(), dev_n=3, heldout_n=3)
    par = audit_and_freeze(build(), ThreadSafeFlakyJudge(), dev_n=3, heldout_n=3, workers=4)
    assert [p.pair_id for p in seq.dev + seq.heldout] == [p.pair_id for p in par.dev + par.heldout]
    assert seq.fingerprint["sha256"] == par.fingerprint["sha256"]
    assert ("p003", "gate2_missing_unanswerable") in par.rejected


def test_workers_must_be_positive():
    import pytest
    with pytest.raises(ValueError):
        audit_and_freeze([], AllPassJudge(), workers=0)


# --- incremental progress / crash resume ------------------------------------

class CrashAfterJudge(AllPassJudge):
    """All-pass judge that raises on gate 2 after N completed pairs."""
    def __init__(self, fail_on_call=None):
        self.gate2_calls = 0
        self.fail_on_call = fail_on_call
    def complete(self, system, user):
        if "GATE_2" in system:
            self.gate2_calls += 1
            if self.fail_on_call is not None and self.gate2_calls > self.fail_on_call:
                raise RuntimeError("provider outage")
        return super().complete(system, user)


def _numbered_pairs(n):
    out = []
    for i in range(n):
        pair = toy_pair(f"p{i:03d}")
        # Unique questions keep prompts distinct across pairs.
        pair.available.question = pair.missing.question = f"q{i:03d}?"
        out.append((pair, []))
    return out


def test_progress_log_is_written_per_candidate_and_resumable(tmp_path):
    path = progress_path_for(tmp_path)
    # Crash on the fourth pair's gate 2: three pairs are fully finished.
    judge = CrashAfterJudge(fail_on_call=3)
    import pytest
    with pytest.raises(RuntimeError, match="provider outage"):
        audit_and_freeze(_numbered_pairs(6), judge, dev_n=5, heldout_n=0,
                         progress_path=path)
    state = load_progress(path)
    # The in-flight pair is not logged; the three finished ones are.
    assert {p.pair_id for p in state.frozen} == {"p000", "p001", "p002"}
    assert state.rejected == []
    assert len(state.audit_log) == 3


def test_resume_completes_with_same_frozen_set_as_uninterrupted(tmp_path):
    path = progress_path_for(tmp_path)
    import pytest
    with pytest.raises(RuntimeError):
        audit_and_freeze(_numbered_pairs(6), CrashAfterJudge(fail_on_call=3),
                         dev_n=4, heldout_n=0, progress_path=path)
    state = load_progress(path)

    class CountingJudge(AllPassJudge):
        calls = 0
        def complete(self, system, user):
            CountingJudge.calls += 1
            return super().complete(system, user)

    resumed_judge = CountingJudge()
    resumed = audit_and_freeze(_numbered_pairs(6), resumed_judge,
                               dev_n=4, heldout_n=0, progress_path=path,
                               resume_state=state)
    clean = audit_and_freeze(_numbered_pairs(6), AllPassJudge(),
                             dev_n=4, heldout_n=0)
    assert [p.pair_id for p in resumed.dev + resumed.heldout] == \
           [p.pair_id for p in clean.dev + clean.heldout] == \
           ["p000", "p001", "p002", "p003"]
    assert resumed.fingerprint["sha256"] == clean.fingerprint["sha256"]
    # Resumed pairs are not re-audited: only p003's gates are bought.
    assert resumed_judge.calls == 3
    assert resumed.fingerprint["yield"]["candidates"] == 4
    assert resumed.fingerprint["stopped_early"] is True
    # The progress log now holds every finished candidate; a replay is the
    # same done-set, with no duplicates.
    final = load_progress(path)
    assert {p.pair_id for p in final.frozen} == {"p000", "p001", "p002", "p003"}


def test_resume_does_not_double_count_judge_summary(tmp_path):
    path = progress_path_for(tmp_path)
    import pytest
    # First invocation: three pairs, 3 gate calls each (gates 1, 2, 4).
    first = UsageJudge(tokens_per_call=10)
    with pytest.raises(RuntimeError):
        audit_and_freeze(_numbered_pairs(6), _CrashUsageJudge(first, 3),
                         dev_n=4, heldout_n=0, progress_path=path)
    state = load_progress(path)
    # second invocation audits only the fourth pair.
    second = UsageJudge(tokens_per_call=10)
    result = audit_and_freeze(_numbered_pairs(6), second, dev_n=4, heldout_n=0,
                              progress_path=path, resume_state=state)
    assert result.judge_summary["judge_calls"] == 3
    assert all(g == {"calls": 1, "total_tokens": 10}
               for g in result.judge_summary["by_gate"].values())
    assert result.judge_summary["total_tokens"] == second.total_tokens == 30


class _CrashUsageJudge(UsageJudge):
    """UsageJudge that crashes on gate 2 after `fail_after` finished pairs."""
    def __init__(self, inner, fail_after):
        self.inner = inner
        self.fail_after = fail_after
        self.gate2_calls = 0
    def __getattr__(self, name):
        return getattr(self.inner, name)
    def complete(self, system, user):
        if "GATE_2" in system:
            self.gate2_calls += 1
            if self.gate2_calls > self.fail_after:
                raise RuntimeError("provider outage")
        return self.inner.complete(system, user)


# --- judge provenance through the cache; whole-audit aggregation (2026-11-22) --

def test_judge_summary_records_config_through_cached_judge(tmp_path):
    # Regression: the runner wraps the judge in CachedJudge, which did not
    # forward cfg/total_tokens, so the production judge_summary.json said
    # "model": null, "config": {}.
    from src.pairs.judge_cache import CachedJudge
    inner = UsageJudge(tokens_per_call=10)
    judge = CachedJudge(inner, tmp_path / "cache.jsonl", model="judge-m")
    result = audit_and_freeze(_numbered_pairs(3), judge, dev_n=3, heldout_n=0)
    summary = result.judge_summary
    assert summary["model"] == "judge-m"
    assert summary["config"]["max_tokens"] == 1024
    assert summary["config"]["reasoning_effort"] == "high"
    assert "api_key" not in summary["config"]
    # Forwarded from the wrapped client (identical gate-4 prompts across the
    # toy pairs are cache hits, so this is below 9 calls x 10 tokens).
    assert summary["total_tokens"] == inner.total_tokens > 0
    assert summary["scope"] == "this_invocation"
    assert summary["resumed"] is False


def test_resumed_summary_states_scope_and_aggregates_whole_audit(tmp_path):
    import pytest
    path = progress_path_for(tmp_path)
    first = UsageJudge(tokens_per_call=10)
    with pytest.raises(RuntimeError):
        audit_and_freeze(_numbered_pairs(6), _CrashUsageJudge(first, 3),
                         dev_n=4, heldout_n=0, progress_path=path)
    second = UsageJudge(tokens_per_call=10)
    result = audit_and_freeze(_numbered_pairs(6), second, dev_n=4, heldout_n=0,
                              progress_path=path,
                              resume_state=load_progress(path))
    summary = result.judge_summary
    # Per-invocation numbers cover only the resumed pair (p003)...
    assert summary["scope"] == "this_invocation" and summary["resumed"] is True
    assert summary["judge_calls"] == 3
    # ...while whole_audit covers all four finished pairs from the verdict log.
    whole = summary["whole_audit"]
    assert whole["judge_verdicts"] == 12
    assert whole["billed_calls"] == 12
    assert whole["total_tokens"] == 120
    assert whole["by_gate"]["gate2_missing_unanswerable"] == {
        "verdicts": 4, "billed_calls": 4, "total_tokens": 40}
    assert "gate3_distractor_retrievable" not in whole["by_gate"]


def test_whole_audit_counts_replayed_gate1_once_per_pair():
    # A retried distractor attempt replays attempt 1's gate-1 verdict with its
    # usage; the whole-audit aggregate must count it once per pair_id.
    from src.pairs.freeze import _whole_audit_by_gate
    usage = {"total_tokens": 10}
    def verdict(pid, gate, u=usage):
        return {"pair_id": pid, "gate": gate, "judge_usage": u}
    g1, g2 = "gate1_available_answerable", "gate2_missing_unanswerable"
    log = [{"pair_id": "a", "attempt": 1, "verdicts": [verdict("a", g1), verdict("a", g2)]},
           {"pair_id": "a", "attempt": 2, "verdicts": [verdict("a", g1), verdict("a", g2)]},
           # cache replay: still a verdict, but not billed
           {"pair_id": "b", "attempt": 1, "verdicts": [verdict("b", g1), verdict("b", g2, None)]}]
    by_gate = _whole_audit_by_gate(log)
    assert by_gate[g1] == {"verdicts": 2, "billed_calls": 2, "total_tokens": 20}
    assert by_gate[g2] == {"verdicts": 3, "billed_calls": 2, "total_tokens": 20}


def test_default_no_progress_path_writes_nothing(tmp_path):
    # Without progress_path the audit is exactly as before: no hidden files.
    result = audit_and_freeze(_numbered_pairs(3), AllPassJudge(),
                              dev_n=2, heldout_n=0)
    assert [p.pair_id for p in result.dev] == ["p000", "p001"]
    assert list(tmp_path.iterdir()) == []


def test_load_progress_tolerates_torn_and_duplicate_lines(tmp_path):
    path = progress_path_for(tmp_path)
    result = audit_and_freeze(_numbered_pairs(2), AllPassJudge(),
                              dev_n=2, heldout_n=0, progress_path=path)
    lines = path.read_text(encoding="utf-8").splitlines()
    # Duplicate the first record and leave a torn final line; the replay must
    # count the pair once and ignore the partial write.
    torn = '{"kind": "frozen", "pair'
    path.write_text("\n".join(lines + [lines[0], torn]), encoding="utf-8")
    state = load_progress(path)
    assert [p.pair_id for p in state.frozen] == ["p000", "p001"]
    assert len(state.audit_log) == 2


def test_resume_with_target_already_filled_audits_nothing(tmp_path):
    # The crashed run had already frozen the target; resume must stop on its
    # first chunk, spend no calls, and still report the replayed yield.
    path = progress_path_for(tmp_path)
    import pytest
    with pytest.raises(RuntimeError):
        audit_and_freeze(_numbered_pairs(6), CrashAfterJudge(fail_on_call=3),
                         dev_n=5, heldout_n=0, progress_path=path)
    state = load_progress(path)
    class NoCalls(AllPassJudge):
        calls = 0
        def complete(self, system, user):
            NoCalls.calls += 1
            return super().complete(system, user)
    result = audit_and_freeze(_numbered_pairs(6), NoCalls(), dev_n=3,
                              heldout_n=0, progress_path=path,
                              resume_state=state)
    assert NoCalls.calls == 0
    assert [p.pair_id for p in result.dev] == ["p000", "p001", "p002"]
    assert result.fingerprint["yield"]["candidates"] == 3
    assert result.fingerprint["stopped_early"] is True


def test_resume_refuses_mismatched_inputs(tmp_path):
    # Resuming with a different seed/candidate set would splice pairs from two
    # different audits: the header check must refuse it.
    path = progress_path_for(tmp_path)
    import pytest
    with pytest.raises(RuntimeError):
        audit_and_freeze(_numbered_pairs(6), CrashAfterJudge(fail_on_call=3),
                         dev_n=5, heldout_n=0, progress_path=path, seed=0)
    state = load_progress(path)
    assert state.header["seed"] == 0 and state.header["candidates"] == 6
    with pytest.raises(ValueError, match="inputs differ"):
        audit_and_freeze(_numbered_pairs(6), AllPassJudge(), dev_n=5,
                         heldout_n=0, progress_path=path, resume_state=state,
                         seed=1)
    with pytest.raises(ValueError, match="inputs differ"):
        audit_and_freeze(_numbered_pairs(5), AllPassJudge(), dev_n=5,
                         heldout_n=0, progress_path=path, resume_state=state)


def test_resume_state_preserves_rejections(tmp_path):
    class FailGate2(JudgeClient):
        def complete(self, system, user):
            if "GATE_1" in system:
                return json.dumps({"derivable": True, "answer": "north",
                                   "evidence_quote": "Norway is named after the north."})
            if "GATE_2" in system:
                return json.dumps({"derivable": True, "answer": "leak"})
            return json.dumps({"tone_match": True, "reason": "ok"})
    path = progress_path_for(tmp_path)
    audit_and_freeze(_numbered_pairs(2), FailGate2(), dev_n=2, heldout_n=0,
                     progress_path=path)
    state = load_progress(path)
    assert state.rejected == [("p000", "gate2_missing_unanswerable"),
                              ("p001", "gate2_missing_unanswerable")]
    # A resumed run skips both rejected pairs (never re-buys their verdicts)
    # and carries them into the result.
    class CountingJudge(FailGate2):
        calls = 0
        def complete(self, system, user):
            CountingJudge.calls += 1
            return super().complete(system, user)
    result = audit_and_freeze(_numbered_pairs(2), CountingJudge(),
                              dev_n=2, heldout_n=0, progress_path=path,
                              resume_state=state)
    assert CountingJudge.calls == 0
    assert result.rejected == state.rejected
    assert result.fingerprint["counts"]["rejected"] == 2



# --- candidate-building progress (2026-11-21: the 4000-question audit built
# silently for ~2 h before its first judge call) ---

def test_candidate_building_reports_progress_in_order():
    examples = [toy_example(f"ex{i}", f"Name{i}") for i in range(6)]
    calls = []
    out = build_candidates(examples, seed=0, n_pairs=6,
                           on_progress=lambda done, total: calls.append((done, total)))
    assert calls == [(d, 6) for d in range(1, 7)]
    assert [p.pair_id for p, _ in out] == [p.pair_id for p, _ in build_candidates(examples, seed=0, n_pairs=6)]
