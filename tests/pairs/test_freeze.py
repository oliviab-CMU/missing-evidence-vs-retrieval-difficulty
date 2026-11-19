import json
from pathlib import Path
from src.pairs.schema import Pair, Twin, Paragraph, DecompositionStep, to_jsonl
from src.pairs.load_musique import MusiqueExample
from src.pairs.distractor import DistractorCandidate
from src.pairs.audit import JudgeClient
from src.pairs.freeze import build_candidates, audit_and_freeze, write_sets, FreezeResult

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
            return json.dumps({"derivable": True, "answer": "north"})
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
                return json.dumps({"derivable": True, "answer": "north"})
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
                return json.dumps({"derivable": True, "answer": "north"})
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
                return json.dumps({"derivable": True, "answer": "north"})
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
