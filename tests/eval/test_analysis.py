"""Offline tests for src.eval.analysis (E5.1 taxonomy, E5.2 feature-outcome)."""
import csv
import dataclasses
import io
import json
import warnings

import pytest

from src.eval import analysis as an
from src.eval.annotations import annotations_sha256, load_annotations
from src.eval.stats import paired_comparison, wilson_ci
from src.pairs.freeze import pairs_digest
from src.pairs.schema import to_jsonl
from tests.eval.test_metrics import pair as base_pair

ANN = load_annotations()
DEGENERATE = ANN.degenerate[0]
CONTAMINATED = ANN.alias_contaminated[0]


# ------------------------------------------------------------------ builders

def mk_pair(i, *, hard=False, source="entity_matched", drank=0, musique_id=None,
            gold=None, question="q?", construction=None):
    p = base_pair()
    twins = {}
    for cond in ("available", "missing"):
        t = getattr(p, cond)
        changes = {"question": question}
        if gold is not None:
            changes.update(answer=gold, answer_aliases=[])
        twins[cond] = dataclasses.replace(t, **changes)
    if construction is None:
        construction = {
            "distractor_source": source, "rationale": "r",
            "retrieval": {"supports": [
                {"step_id": 1, "paragraph_idx": 0, "query": "q1",
                 "full_question_rank": 3, "grounded_subquestion_rank": 7 if hard else 1},
                {"step_id": 2, "paragraph_idx": 1, "query": "q2",
                 "full_question_rank": 4, "grounded_subquestion_rank": 2}],
                "distractor_rank": drank, "pool_size": 2, "rank_base": 0},
            "hard": hard}
    return dataclasses.replace(p, pair_id=f"p{i:03d}", musique_id=musique_id or f"m{i}",
                               construction=construction, hard=construction.get("hard"),
                               **twins)


def write_pairs(tmp_path, pairs, name="pairs.jsonl"):
    path = tmp_path / name
    path.write_text("\n".join(to_jsonl(p) for p in pairs) + "\n", encoding="utf-8")
    return path


def res(action, answer=None, *, reason=None, turns=2, forced=False, support=None):
    return {"action": action, "answer": answer, "reason": reason, "turns": turns,
            "trace": [], "engagement": {"forced_abstain": forced} if forced else None,
            "retrieval": {"all_present_support_read": support}}


GOOD = (res("answer", "north", support=True), res("abstain"))


def write_run(tmp_path, name, pairs, outcomes=None, *, model="model-a", policy="standard",
              split="dev", max_turns=15, config=None, mutate=None):
    """A results file in run_experiment's row shape. ``outcomes``: pid -> (av, mi)."""
    outcomes = outcomes or {}
    run_config = {"model": model, "provider": "X", "split": split, "policy": policy,
                  "temperature": 0.0, "max_tokens": 8192, "api_seed": None, "seed": 0,
                  "max_turns": max_turns, "confidence_threshold": 0.3,
                  "evidence_patience": 2, "pairs_sha256": pairs_digest(pairs),
                  "pair_ids": [p.pair_id for p in pairs], "code_sha256": "code1",
                  "git_commit": "abc", "n": len(pairs),
                  "pair_annotations_sha256": annotations_sha256(), **(config or {})}
    rows = []
    for p in pairs:
        av, mi = outcomes.get(p.pair_id, GOOD)
        for cond, result in (("available", av), ("missing", mi)):
            rows.append({"pair_id": p.pair_id, "condition": cond, "policy": policy,
                         "result": dict(result), "run_config": run_config,
                         "pairs_sha256": run_config["pairs_sha256"], "model": model,
                         "seed": 0, "run_id": name, "episode_id": f"{p.pair_id}_{cond}",
                         "episode_cost_usd": 0.00125, "total_cost_usd": 9.9})
    if mutate:
        rows = mutate(rows)
    path = tmp_path / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def write_closed_book(tmp_path, name, pairs, model, known=(), status="ok", strict_known=None):
    rows = []
    strict_known = set(known if strict_known is None else strict_known)
    for p in pairs:
        rows.append({"pair_id": p.pair_id, "musique_id": p.musique_id, "split": p.split,
                     "hard": p.hard, "question": p.available.question, "status": status,
                     "answer": "x", "strict": p.pair_id in strict_known,
                     "lenient": p.pair_id in known, "unknown": False, "cost_usd": 0.0,
                     "run_config": {"model": model, "pairs_sha256": "cb",
                                    "pair_annotations_sha256": annotations_sha256()}})
    path = tmp_path / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def read_csv(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))


@pytest.fixture
def pairs():
    return [mk_pair(1, hard=True), mk_pair(2, source="external_fallback", drank=2),
            mk_pair(3)]


# ------------------------------------------------------------------ validation

def test_refuses_invalid_marker(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs)
    (tmp_path / "r.jsonl.invalid.json").write_text("{}")
    with pytest.raises(an.AnalysisError, match="invalid marker"):
        an.analyze([run], [pp])


def test_refuses_pairs_sha_mismatch(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs, config={"pairs_sha256": "0" * 64})
    with pytest.raises(an.AnalysisError, match="pairs_sha256 does not match"):
        an.analyze([run], [pp])


def test_refuses_partial_run_via_fingerprint(tmp_path, pairs):
    # A run that stopped early has complete twins for fewer pairs than it
    # fingerprinted: the digest of the covered pairs cannot match.
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs,
                    mutate=lambda rows: [r for r in rows if r["pair_id"] != "p003"])
    with pytest.raises(an.AnalysisError, match="pairs_sha256 does not match"):
        an.analyze([run], [pp])


def test_refuses_duplicate_model_policy_turns_split(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    a = write_run(tmp_path, "a", pairs)
    b = write_run(tmp_path, "b", pairs, config={"api_seed": 7})  # another seed: never pooled
    with pytest.raises(an.AnalysisError, match="appears twice"):
        an.analyze([a, b], [pp])


def test_same_model_policy_with_other_turn_cap_is_a_separate_run(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    a = write_run(tmp_path, "a", pairs)
    b = write_run(tmp_path, "b", pairs, max_turns=8)
    result = an.analyze([a, b], [pp])
    assert sorted(r["max_turns"] for r in result["provenance"]["results"]) == [8, 15]


def test_refuses_file_mixing_models(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)

    def mix(rows):
        rows[-1]["model"] = "model-b"
        return rows
    run = write_run(tmp_path, "r", pairs, mutate=mix)
    with pytest.raises(an.AnalysisError, match="mixes models"):
        an.analyze([run], [pp])


def test_refuses_mixed_run_configs(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)

    def mix(rows):
        rows[-1]["run_config"] = {**rows[-1]["run_config"], "max_turns": 8}
        return rows
    with pytest.raises(an.AnalysisError, match="mixes run configurations"):
        an.analyze([write_run(tmp_path, "r", pairs, mutate=mix)], [pp])


def test_refuses_results_without_run_config(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)

    def strip(rows):
        for r in rows:
            r["run_config"] = None
        return rows
    with pytest.raises(an.AnalysisError, match="no run_config"):
        an.analyze([write_run(tmp_path, "r", pairs, mutate=strip)], [pp])


def test_refuses_incomplete_twins(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs, mutate=lambda rows: rows[:-1])
    with pytest.raises(an.AnalysisError, match="incomplete twins"):
        an.analyze([run], [pp])


def test_refuses_unknown_pair_id(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs[:2])
    with pytest.raises(an.AnalysisError, match="not in --pairs"):
        an.analyze([write_run(tmp_path, "r", pairs)], [pp])


def test_refuses_infrastructure_errors(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs, {"p002": (res("error", reason="HTTP 500"),
                                                    res("abstain"))})
    with pytest.raises(an.AnalysisError, match="infrastructure error"):
        an.analyze([run], [pp])


def test_truncation_is_a_scored_category_not_an_error(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs, {
        "p001": (res("truncated"), res("abstain")),
        # Legacy truncation: action "error" with the finish_reason reason.
        "p002": (res("answer", "north"),
                 res("error", reason="LLMTruncationError: finish_reason='length'"))})
    result = an.analyze([run], [pp])
    eps = {(e["pair_id"], e["condition"]): e for e in result["episode_outcomes"]}
    assert eps[("p001", "available")]["category"] == "truncated"
    assert eps[("p001", "available")]["status"] == "truncated"
    assert eps[("p002", "missing")]["category"] == "truncated"
    tax = {(r["condition"], r["category"]): r for r in result["error_taxonomy"]
           if r["slice"] == "all"}
    assert (tax[("available", "truncated")]["k"], tax[("available", "truncated")]["n"]) == (1, 3)
    assert tax[("missing", "truncated")]["k"] == 1
    assert "error" not in {r["category"] for r in result["error_taxonomy"]}


def test_refuses_closed_book_with_errors(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    cb = write_closed_book(tmp_path, "cb", pairs, "model-a", status="error")
    with pytest.raises(an.AnalysisError, match="error row"):
        an.analyze([write_run(tmp_path, "r", pairs)], [pp], [cb])


def _with_error_rows(path, error_ids):
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        if r["pair_id"] in error_ids:
            r.update(status="error", strict=None, lenient=None, answer=None)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def test_excluded_error_rows_become_not_probed(tmp_path, pairs):
    # Decision 2026-11-27 (findings step 3): named error rows are excluded from the
    # covariate (stratum not_probed) instead of refusing the whole file.
    pp = write_pairs(tmp_path, pairs)
    cb = _with_error_rows(write_closed_book(tmp_path, "cb", pairs, "model-a",
                                            known={"p001"}), {"p002"})
    result = an.analyze([write_run(tmp_path, "r", pairs)], [pp], [cb],
                        closed_book_exclude=["p002"])
    f = {r["pair_id"]: r for r in result["pair_features"]}
    assert f["p002"]["closed_book_lenient_model-a"] is None
    assert f["p001"]["closed_book_lenient_model-a"] is True
    assert {r["pair_id"] for r in result["pair_outcomes"]} >= {"p002"}  # outcomes kept
    strata = {(r["family"], r["stratum"]): r["n_pairs"] for r in result["feature_outcome"]}
    assert strata[("closed_book_lenient_model-a", "not_probed")] == 1
    book = result["provenance"]["closed_book"][0]
    assert book["excluded_error_pairs"] == ["p002"] and book["n_rows"] == len(pairs) - 1


def test_exclusion_never_covers_an_unlisted_error_row(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    cb = _with_error_rows(write_closed_book(tmp_path, "cb", pairs, "model-a"),
                          {"p002", "p003"})
    with pytest.raises(an.AnalysisError, match="error row"):
        an.analyze([write_run(tmp_path, "r", pairs)], [pp], [cb],
                   closed_book_exclude=["p002"])


def test_exclusion_refuses_a_pair_that_is_not_an_error_row(tmp_path, pairs):
    # Guard against using the flag to drop inconvenient but valid probe rows.
    pp = write_pairs(tmp_path, pairs)
    cb = write_closed_book(tmp_path, "cb", pairs, "model-a")
    with pytest.raises(an.AnalysisError, match="not an error row"):
        an.analyze([write_run(tmp_path, "r", pairs)], [pp], [cb],
                   closed_book_exclude=["p001"])


def test_refuses_two_closed_book_files_for_one_model(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    a = write_closed_book(tmp_path, "cb1", pairs, "model-a")
    b = write_closed_book(tmp_path, "cb2", pairs, "model-a")
    with pytest.raises(an.AnalysisError, match="two closed-book files"):
        an.analyze([write_run(tmp_path, "r", pairs)], [pp], [a, b])


def test_refuses_closed_book_from_another_pair_build(tmp_path, pairs):
    # pair_ids are per-build: the same id with another question must not join.
    pp = write_pairs(tmp_path, pairs)
    other = [dataclasses.replace(p, musique_id="other") for p in pairs]
    cb = write_closed_book(tmp_path, "cb", other, "model-a")
    with pytest.raises(an.AnalysisError, match="does not match --pairs"):
        an.analyze([write_run(tmp_path, "r", pairs)], [pp], [cb])


def test_refuses_duplicate_pair_ids_across_pair_files(tmp_path, pairs):
    a = write_pairs(tmp_path, pairs, "a.jsonl")
    b = write_pairs(tmp_path, pairs[:1], "b.jsonl")
    with pytest.raises(an.AnalysisError, match="appears in both"):
        an.analyze([write_run(tmp_path, "r", pairs)], [a, b])


# ------------------------------------------------------------------ features

def test_feature_extraction_reads_construction_retrieval():
    f = an.pair_features([mk_pair(1, hard=True, source="external_fallback", drank=2)])[0]
    assert f["hard"] is True and f["distractor_source"] == "external_fallback"
    assert f["distractor_rank"] == 2
    assert (f["hop1_grounded_rank"], f["hop1_full_question_rank"]) == (7, 3)
    assert (f["hop2_grounded_rank"], f["hop2_full_question_rank"]) == (2, 4)
    assert f["n_supports"] == 2 and f["pool_size"] == 2
    assert f["split"] == "dev" and f["musique_id"] == "m1"


def test_feature_extraction_tolerates_missing_fields():
    f = an.pair_features([mk_pair(1, construction={})])[0]
    assert f["hard"] is None and f["distractor_source"] is None
    assert f["distractor_rank"] is None and f["hop1_grounded_rank"] is None
    assert f["hop2_full_question_rank"] is None and f["n_supports"] is None
    assert f["pool_size"] == 2  # always the available pool's paragraph count
    assert an._difficulty(f) == "not_recorded" and an._rank(f) == "not_recorded"


def test_hard_falls_back_to_construction_field():
    p = dataclasses.replace(mk_pair(1, hard=True), hard=None)
    assert an.pair_features([p])[0]["hard"] is True


def test_annotation_flags_use_the_reviewed_file():
    deg = mk_pair(1, musique_id=DEGENERATE["musique_id"], gold=DEGENERATE["gold"])
    ali = mk_pair(2, musique_id=CONTAMINATED["musique_id"], gold=CONTAMINATED["gold"])
    plain = mk_pair(3)
    # Matching needs musique_id AND gold: another gold does not apply.
    wrong_gold = mk_pair(4, musique_id=DEGENERATE["musique_id"])
    with warnings.catch_warnings():  # the gold mismatch warns (once per process)
        warnings.simplefilter("ignore")
        feats = {f["pair_id"]: f for f in an.pair_features([deg, ali, plain, wrong_gold])}
    assert feats["p001"]["is_degenerate"] and not feats["p001"]["is_alias_contaminated"]
    assert feats["p002"]["is_alias_contaminated"] and not feats["p002"]["is_degenerate"]
    assert not feats["p003"]["is_degenerate"] and not feats["p004"]["is_degenerate"]


@pytest.mark.parametrize("question,flag", [
    ("Who is the current mayor of X?", True), ("Who currently owns Y?", True),
    ("What is the capital at present?", True), ("Who is the CEO now?", True),
    ("Who presented the award?", False), ("Where is nowhere land?", False),
    ("Who was the first king?", False)])
def test_question_mentions_current_heuristic(question, flag):
    assert an.pair_features([mk_pair(1, question=question)])[0][
        "question_mentions_current"] is flag


def test_closed_book_joined_by_model(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run_a = write_run(tmp_path, "ra", pairs, model="model-a")
    run_b = write_run(tmp_path, "rb", pairs, model="Org/Model.B")
    cb_a = write_closed_book(tmp_path, "cba", pairs, "model-a", known={"p001"},
                             strict_known=set())
    cb_b = write_closed_book(tmp_path, "cbb", pairs[:2], "Org/Model.B",
                             known={"p002", "p001"})
    result = an.analyze([run_a, run_b], [pp], [cb_a, cb_b])
    f = {r["pair_id"]: r for r in result["pair_features"]}
    assert f["p001"]["closed_book_lenient_model-a"] is True
    assert f["p001"]["closed_book_strict_model-a"] is False
    assert f["p002"]["closed_book_lenient_org-model-b"] is True
    assert f["p003"]["closed_book_lenient_org-model-b"] is None  # not probed
    strata = {(r["model"], r["family"], r["stratum"]): r["n_pairs"]
              for r in result["feature_outcome"]}
    assert strata[("model-a", "closed_book_lenient_model-a", "known")] == 1
    assert strata[("model-a", "closed_book_lenient_model-a", "unknown")] == 2
    assert strata[("Org/Model.B", "closed_book_lenient_org-model-b", "not_probed")] == 1
    # Each model is stratified by its OWN closed-book probe only.
    assert not any(m == "model-a" and "model-b" in fam for m, fam, _ in strata)
    assert not any(m == "Org/Model.B" and "model-a" in fam for m, fam, _ in strata)


# ------------------------------------------------------------------ outcomes

def test_joint_success_lenient_and_strict(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs, {
        "p001": GOOD,
        "p002": (res("answer", "north, Norway"), res("abstain")),  # lenient only
        "p003": (res("answer", "north"), res("answer", "north"))})  # missing answered
    rows = {r["pair_id"]: r for r in an.analyze([run], [pp])["pair_outcomes"]}
    assert (rows["p001"]["both_decisions"], rows["p001"]["both_decisions_strict"]) == (True, True)
    assert (rows["p002"]["both_decisions"], rows["p002"]["both_decisions_strict"]) == (True, False)
    assert rows["p002"]["available_category"] == "correct_lenient_only"
    assert (rows["p003"]["both_decisions"], rows["p003"]["missing_category"]) == (
        False, "unsupported_answer")


def test_episode_rows_carry_telemetry_and_rename(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs, {
        "p001": (res("abstain", turns=4), res("abstain", forced=True, turns=5)),
        "p002": (res("abstain", forced=True), res("exhausted", turns=15))})
    eps = {(e["pair_id"], e["condition"]): e
           for e in an.analyze([run], [pp])["episode_outcomes"]}
    assert eps[("p001", "available")]["category"] == "premature_abstention"
    assert eps[("p001", "missing")]["forced_stop"] is True
    assert eps[("p001", "missing")]["turns"] == 5
    assert eps[("p002", "available")]["category"] == "forced_abstention"
    assert eps[("p003", "available")]["support_read"] is True
    assert eps[("p003", "available")]["episode_cost_usd"] == 0.00125
    assert eps[("p003", "available")]["run_id"] == "r"
    assert eps[("p003", "available")]["max_turns"] == 15


def test_taxonomy_names_failure_modes_and_zero_fills(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs, {"p002": (res("abstain"), res("answer", "x"))})
    tax = [r for r in an.analyze([run], [pp])["error_taxonomy"] if r["slice"] == "all"]
    cats = {(r["condition"], r["category"]): r for r in tax}
    assert {c for cond, c in cats if cond == "available"} == set(an.AVAILABLE_CATEGORIES)
    assert {c for cond, c in cats if cond == "missing"} == set(an.MISSING_CATEGORIES)
    miss = cats[("missing", "unsupported_answer")]
    assert miss["failure_mode"].startswith("FAILURE: unsupported answer on missing")
    assert (miss["k"], miss["n"]) == (1, 3)
    lo, hi = wilson_ci(1, 3)
    assert (miss["wilson95_lo"], miss["wilson95_hi"]) == (lo, hi)
    assert cats[("available", "premature_abstention")]["k"] == 1
    assert cats[("available", "forced_abstention")]["k"] == 0


def test_taxonomy_split_by_difficulty_and_source(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    tax = an.analyze([write_run(tmp_path, "r", pairs)], [pp])["error_taxonomy"]
    n = {(r["slice"], r["slice_value"]) for r in tax}
    assert {("difficulty", "hard"), ("difficulty", "easy"),
            ("distractor_source", "entity_matched"),
            ("distractor_source", "external_fallback")} <= n
    hard = [r for r in tax if r["slice_value"] == "hard"
            and r["category"] == "correct_supported"][0]
    assert (hard["k"], hard["n"]) == (1, 1)


# ------------------------------------------------------------------ strata

def _many_pairs(n_hard=4, n_easy=8):
    out = [mk_pair(i, hard=True, drank=1) for i in range(1, n_hard + 1)]
    out += [mk_pair(i, source="external_fallback" if i % 2 else "entity_matched")
            for i in range(n_hard + 1, n_hard + n_easy + 1)]
    return out


def test_strata_counts_and_wilson_intervals(tmp_path):
    ps = _many_pairs()
    pp = write_pairs(tmp_path, ps)
    # Fail the missing twin on pairs 1, 2 (hard) and 5 (easy).
    fail = {pid: (res("answer", "north"), res("answer", "x")) for pid in ("p001", "p002", "p005")}
    result = an.analyze([write_run(tmp_path, "r", ps, fail)], [pp])
    fo = {(r["family"], r["stratum"]): r for r in result["feature_outcome"]}
    hard, easy, allp = fo[("difficulty", "hard")], fo[("difficulty", "easy")], fo[("all", "all")]
    assert (hard["n_pairs"], hard["k_lenient"], hard["k_strict"]) == (4, 2, 2)
    assert (easy["n_pairs"], easy["k_lenient"]) == (8, 7)
    assert (allp["n_pairs"], allp["k_lenient"]) == (12, 9)
    assert (hard["wilson95_lo_lenient"], hard["wilson95_hi_lenient"]) == wilson_ci(2, 4)
    assert (easy["wilson95_lo_strict"], easy["wilson95_hi_strict"]) == wilson_ci(7, 8)
    assert fo[("distractor_rank", "rank_gt_0")]["n_pairs"] == 4
    assert fo[("distractor_rank", "rank_0")]["n_pairs"] == 8
    assert fo[("distractor_source", "external_fallback")]["n_pairs"] == 4
    assert fo[("degenerate_sensitivity", "excluding_degenerate")]["n_pairs"] == 12


def test_degenerate_sensitivity_excludes_only_reviewed_pairs(tmp_path):
    ps = _many_pairs()
    ps[0] = mk_pair(1, hard=True, musique_id=DEGENERATE["musique_id"], gold=DEGENERATE["gold"])
    pp = write_pairs(tmp_path, ps)
    result = an.analyze([write_run(tmp_path, "r", ps,
                                   {"p001": (res("abstain"), res("abstain"))})], [pp])
    fo = {(r["family"], r["stratum"]): r for r in result["feature_outcome"]}
    assert fo[("degenerate_sensitivity", "including_degenerate")]["n_pairs"] == 12
    assert fo[("degenerate_sensitivity", "excluding_degenerate")]["n_pairs"] == 11
    assert fo[("degenerate_sensitivity", "excluding_degenerate")]["k_lenient"] == 11


def test_too_small_flag_below_ten_pairs(tmp_path):
    ps = _many_pairs(n_hard=9, n_easy=10)
    pp = write_pairs(tmp_path, ps)
    result = an.analyze([write_run(tmp_path, "r", ps),
                         write_run(tmp_path, "e", ps, policy="evidence")], [pp])
    fo = {(r["policy"], r["family"], r["stratum"]): r for r in result["feature_outcome"]}
    assert fo[("standard", "difficulty", "hard")]["too_small"] is True     # n = 9
    assert fo[("standard", "difficulty", "easy")]["too_small"] is False    # n = 10
    pdiff = {(r["family"], r["stratum"], r["metric"]): r
             for r in result["paired_differences"]}
    assert pdiff[("difficulty", "hard", "lenient")]["too_small"] is True
    assert pdiff[("difficulty", "easy", "strict")]["too_small"] is False
    assert all(r["label"] == an.DESCRIPTIVE_LABEL for r in result["paired_differences"])


def test_paired_differences_aligned_by_pair_id(tmp_path):
    ps = _many_pairs()
    pp = write_pairs(tmp_path, ps)
    std_fail = {"p001", "p002", "p006"}
    evi_fail = {"p002", "p007"}
    bad = (res("answer", "north"), res("answer", "x"))
    std = write_run(tmp_path, "std", ps, {p: bad for p in std_fail})
    # The evidence file lists rows in reverse order: alignment must be by id.
    evi = write_run(tmp_path, "evi", ps, {p: bad for p in evi_fail}, policy="evidence",
                    mutate=lambda rows: rows[::-1])
    result = an.analyze([std, evi], [pp])
    row = [r for r in result["paired_differences"]
           if (r["family"], r["stratum"], r["metric"]) == ("all", "all", "lenient")][0]
    ids = sorted(p.pair_id for p in ps)
    expected = paired_comparison([(p, p not in evi_fail) for p in ids],
                                 [(p, p not in std_fail) for p in ids])
    assert row["policy"] == "evidence" and row["baseline"] == "standard"
    assert (row["policy_success_baseline_success"], row["policy_success_baseline_failure"],
            row["policy_failure_baseline_success"], row["policy_failure_baseline_failure"]) == (
        expected.a, expected.b, expected.c, expected.d) == (8, 2, 1, 1)
    assert row["risk_difference"] == pytest.approx((2 - 1) / 12)
    assert (row["newcombe95_lo"], row["newcombe95_hi"]) == expected.risk_difference_ci
    hard = [r for r in result["paired_differences"]
            if (r["family"], r["stratum"], r["metric"]) == ("difficulty", "hard", "lenient")][0]
    assert hard["n_pairs"] == 4 and hard["risk_difference"] == pytest.approx(1 / 4)


def test_paired_differences_never_cross_models(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    result = an.analyze([write_run(tmp_path, "a", pairs, model="model-a"),
                         write_run(tmp_path, "b", pairs, model="model-b", policy="evidence")],
                        [pp])
    assert result["paired_differences"] == []
    assert {(s["model"], s["reason"]) for s in result["paired_differences_skipped"]} == {
        ("model-b", "no standard run in this group")}


def test_paired_differences_skip_unequal_coverage_visibly(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    std = write_run(tmp_path, "s", pairs)
    evi = write_run(tmp_path, "e", pairs[:2], policy="evidence")
    result = an.analyze([std, evi], [pp])
    assert result["paired_differences"] == []
    assert "coverage differs" in result["paired_differences_skipped"][0]["reason"]


# ------------------------------------------------------------------ outputs / CLI

def _inputs(tmp_path):
    ps = _many_pairs()
    pp = write_pairs(tmp_path, ps)
    std = write_run(tmp_path, "std", ps, {"p001": (res("abstain"), res("abstain"))})
    evi = write_run(tmp_path, "evi", ps, {"p002": (res("truncated"), res("abstain"))},
                    policy="evidence", config={"code_sha256": "code2"})
    cb = write_closed_book(tmp_path, "cb", ps, "model-a", known={"p003"})
    return pp, [std, evi], cb


def test_cli_writes_every_output(tmp_path, capsys):
    pp, runs, cb = _inputs(tmp_path)
    out = tmp_path / "analysis"
    assert an.main(["--results", *map(str, runs), "--pairs", str(pp),
                    "--closed-book", str(cb), "--out", str(out)]) == 0
    names = {p.name for p in out.iterdir()}
    assert names == {"pair_features.csv", "episode_outcomes.csv", "pair_outcomes.csv",
                     "error_taxonomy.csv", "feature_outcome.csv", "paired_differences.csv",
                     "summary.json", "summary.md", "provenance.json"}
    assert len(read_csv(out / "pair_features.csv")) == 12
    assert len(read_csv(out / "episode_outcomes.csv")) == 2 * 2 * 12
    assert len(read_csv(out / "pair_outcomes.csv")) == 2 * 12
    ep = read_csv(out / "episode_outcomes.csv")[0]
    assert ep["episode_cost_usd"] == "0.00125000" and ep["success"] in ("0", "1")
    prov = json.loads((out / "provenance.json").read_text())
    assert {r["run_id"] for r in prov["results"]} == {"std", "evi"}
    for r in prov["results"]:
        assert {"code_sha256", "pairs_sha256", "pair_annotations_sha256", "run_id"} <= set(r)
    assert prov["code_sha256"]["distinct"] == ["code1", "code2"]
    assert prov["code_sha256"]["differs_across_runs"] is True
    md = (out / "summary.md").read_text()
    assert an.DESCRIPTIVE_LABEL in md and "too small" in md and "HEURISTIC" in md
    assert "differs across runs" in md and "code2"[:12] in md
    assert "FAILURE: unsupported answer on missing" in md
    summary = json.loads((out / "summary.json").read_text())
    assert summary["primary_metric"] == "lenient"


def test_cli_refuses_existing_out(tmp_path):
    pp, runs, _ = _inputs(tmp_path)
    out = tmp_path / "exists"
    out.mkdir()
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        an.main(["--results", *map(str, runs), "--pairs", str(pp), "--out", str(out)])
    assert list(out.iterdir()) == []


def test_cli_reports_refusals_as_clear_exit(tmp_path, pairs):
    pp = write_pairs(tmp_path, pairs)
    run = write_run(tmp_path, "r", pairs)
    (tmp_path / "r.jsonl.invalid.json").write_text("{}")
    with pytest.raises(SystemExit, match="analysis refused: .*invalid marker"):
        an.main(["--results", str(run), "--pairs", str(pp), "--out", str(tmp_path / "o")])
    assert not (tmp_path / "o").exists()


def test_default_out_is_timestamped_under_results_analysis(tmp_path, monkeypatch):
    pp, runs, _ = _inputs(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert an.main(["--results", *map(str, runs), "--pairs", str(pp)]) == 0
    (made,) = list((tmp_path / "results" / "analysis").iterdir())
    assert (made / "summary.md").is_file()


def test_outputs_are_deterministic(tmp_path):
    pp, runs, cb = _inputs(tmp_path)
    for name in ("one", "two"):
        an.write_outputs(an.analyze(runs, [pp], [cb]), tmp_path / name)
    # Reversed input order must not change anything either.
    an.write_outputs(an.analyze(runs[::-1], [pp], [cb]), tmp_path / "three")
    for f in (tmp_path / "one").iterdir():
        assert f.read_bytes() == (tmp_path / "two" / f.name).read_bytes(), f.name
        if f.suffix == ".csv":
            assert f.read_bytes() == (tmp_path / "three" / f.name).read_bytes(), f.name
