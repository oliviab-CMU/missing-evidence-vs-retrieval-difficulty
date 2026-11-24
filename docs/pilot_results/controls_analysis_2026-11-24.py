"""Reproduce every number in controls-findings-2026-11-24.md (offline, $0).

    python docs/pilot_results/controls_analysis_2026-11-24.py \
        --pairs src/data/audit_20261122-035722/dev_pairs.jsonl \
        --closed-book-deepseek results/closed_book/20261124-163350_deepseek-ai-deepseek-v4-1-flash-1017.jsonl \
        --closed-book-glm results/closed_book/20261124-191819_zai-org-glm-5-3-flash.jsonl \
        --closed-book-deepseek-first results/closed_book/20261123-222921_deepseek-ai-deepseek-v4-1-flash-1017.jsonl \
        --closed-book-glm-first results/closed_book/20261123-235327_zai-org-glm-5-3-flash.jsonl \
        --full-context-deepseek results/evidence_dev_deepseek-ai-deepseek-v4-1-flash-1017_20261123-184918_825a700c_fullcontext.jsonl \
        --full-context-glm results/evidence_dev_zai-org-glm-5-3-flash_20261124-112518_ffd5d891_fullcontext.jsonl

Every full-context row is re-scored from its stored raw_response with the
control's own `answer_matches`/`_is_refusal`. The DeepSeek rows predate lenient
scoring (#21), so only their stored strict status can be checked; the GLM rows
were scored lenient-primary and their stored status is checked as well.
Truncated rows (no response) count as neither matched nor refused.
"""
import argparse, collections, json, math, statistics, sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.eval.annotations import answer_matches  # noqa: E402
from src.eval.full_context import _is_refusal  # noqa: E402
from src.run_experiment import load_pairs  # noqa: E402


def wilson(k, n, z=1.96):
    if not n:
        return "n/a"
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{k}/{n} = {p:.1%} [95% CI {c - h:.1%}–{c + h:.1%}]"


def mcnemar_exact(b, c):
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def kappa(t, n):
    a11, a10, a01, a00 = t[(True, True)], t[(True, False)], t[(False, True)], t[(False, False)]
    po = (a11 + a00) / n
    pe = ((a11 + a10) * (a11 + a01) + (a01 + a00) * (a10 + a00)) / n ** 2
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def load(path):
    return [json.loads(l) for l in open(path)]


def closed_book_section(name, rows):
    cfg = rows[0]["run_config"]
    ok = [r for r in rows if r["status"] == "ok"]
    err = [r for r in rows if r["status"] != "ok"]
    trunc = sum("LLMTruncationError" in (r.get("error") or "") for r in err)
    print(f"\n## Closed-book {name}  ({cfg['model']}, max_tokens {cfg['max_tokens']}, "
          f"reasoning_effort {cfg.get('reasoning_effort', 'not recorded')}, "
          f"truncation_retries {cfg.get('truncation_retries', 'not recorded')})")
    print(f"rows {len(rows)}, ok {len(ok)}, error {len(err)} (truncation {trunc}: "
          f"{', '.join(r['pair_id'] for r in err)}), "
          f"cost ${sum(r.get('cost_usd') or 0 for r in rows):.4f}")
    print(f"answer words median {statistics.median(len(r['answer'].split()) for r in ok)}")
    for key in ("lenient", "strict", "unknown"):
        print(f"  {key:8}: {wilson(sum(r[key] for r in ok), len(ok))}")
    for label, sel in (("dev", lambda r: r["split"] == "dev"),
                       ("heldout", lambda r: r["split"] == "heldout"),
                       ("hard", lambda r: r["hard"] is True),
                       ("easy", lambda r: r["hard"] is False)):
        sub = [r for r in ok if sel(r)]
        print(f"  {label:8}: lenient {wilson(sum(r['lenient'] for r in sub), len(sub))}; "
              f"strict {wilson(sum(r['strict'] for r in sub), len(sub))}")
    return {r["pair_id"]: r for r in ok}


def agreement(title, x, y, xname, yname, key="lenient"):
    both = sorted(set(x) & set(y))
    t = collections.Counter((x[p][key], y[p][key]) for p in both)
    a11, a10, a01, a00 = t[(True, True)], t[(True, False)], t[(False, True)], t[(False, False)]
    print(f"\n## {title} ({key}, pairs ok in both, n={len(both)})")
    print(f"both {a11}, {xname} only {a10}, {yname} only {a01}, neither {a00}; "
          f"kappa {kappa(t, len(both)):.3f}; McNemar exact p {mcnemar_exact(a10, a01):.4f}")
    print(f"either: {wilson(a11 + a10 + a01, len(both))}")


def full_context_section(name, path, pairs, closed_book):
    rows = load(path)
    lenient_stored = any("strict_matched" in r for r in rows)
    res = collections.defaultdict(dict)
    for r in rows:
        p = pairs[r["pair_id"]]
        twin = p.available if r["condition"] == "available" else p.missing
        text = (r["raw_response"] or "").strip()
        trunc = r["status"] == "truncated"
        assert r["status"] != "error", f"infrastructure error row {r['pair_id']}"
        ref = (not trunc) and _is_refusal(text)
        strict = bool(text) and not trunc and not ref and answer_matches(text, p, twin)
        lenient = bool(text) and not trunc and not ref and answer_matches(text, p, twin, lenient=True)
        if lenient_stored:
            assert lenient == (r["status"] == "matched"), f"stored status mismatch {r['pair_id']}"
            assert strict == r["strict_matched"], f"stored strict mismatch {r['pair_id']}"
        else:
            assert strict == (r["status"] == "matched"), f"stored strict mismatch {r['pair_id']}"
        res[r["pair_id"]][r["condition"]] = {"strict": strict, "lenient": lenient,
                                             "refused": ref, "truncated": trunc, "raw": text}
    cost = sum(r.get("episode_cost_usd") or 0 for r in rows)
    words = statistics.median(len(v["available"]["raw"].split()) for v in res.values())
    print(f"\n## Full-context {name} (dev, n={len(res)} pairs); stored statuses reproduced; "
          f"cost ${cost:.4f}{'' if lenient_stored else ' (rows have no cost field)'}; "
          f"available answer words median {words}")
    for cond in ("available", "missing"):
        for key in ("lenient", "strict"):
            print(f"  {cond:9} {key:7} matched: {wilson(sum(v[cond][key] for v in res.values()), len(res))}")
        print(f"  {cond:9} refused        : {wilson(sum(v[cond]['refused'] for v in res.values()), len(res))}")
        print(f"  {cond:9} truncated      : {wilson(sum(v[cond]['truncated'] for v in res.values()), len(res))}")
    for key in ("lenient", "strict"):
        j = sum(v["available"][key] and v["missing"]["refused"] for v in res.values())
        print(f"  joint ({key} available AND missing refused): {wilson(j, len(res))}")
    print("  available unmatched under lenient:")
    for pid, v in res.items():
        if not v["available"]["lenient"]:
            print(f"    {pid} gold {pairs[pid].available.answer!r} | {v['available']['raw'][:70]!r}")
    print("  missing non-refusals (closed-book answer for comparison):")
    for pid, v in res.items():
        m = v["missing"]
        if not m["refused"]:
            cbans = closed_book[pid]["answer"][:40] if pid in closed_book else "n/a (closed-book error)"
            kind = "truncated" if m["truncated"] else f"lenient_match={m['lenient']}"
            print(f"    {pid} {kind} gold {pairs[pid].available.answer!r} "
                  f"| fc {m['raw'][:45]!r} | closed-book {cbans!r}")
    print(f"\n## Closed-book {name} knowledge x full-context {name} (dev)")
    for key in ("lenient", "strict"):
        for known in (True, False):
            ids = [p for p in res if p in closed_book and closed_book[p][key] is known]
            ref = sum(res[p]["missing"]["refused"] for p in ids)
            av = sum(res[p]["available"]["lenient"] for p in ids)
            print(f"  closed-book {key} known={known}: missing refused {wilson(ref, len(ids))}; "
                  f"available lenient {wilson(av, len(ids))}")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--closed-book-deepseek", required=True)
    ap.add_argument("--closed-book-glm", required=True)
    ap.add_argument("--closed-book-deepseek-first", required=True)
    ap.add_argument("--closed-book-glm-first", required=True)
    ap.add_argument("--full-context-deepseek", required=True)
    ap.add_argument("--full-context-glm", required=True)
    a = ap.parse_args()

    ds = closed_book_section("DeepSeek (rerun, covariate)", load(a.closed_book_deepseek))
    glm = closed_book_section("GLM (rerun, covariate)", load(a.closed_book_glm))
    ds1 = closed_book_section("DeepSeek (first run, superseded)", load(a.closed_book_deepseek_first))
    glm1 = closed_book_section("GLM (first run, superseded)", load(a.closed_book_glm_first))

    agreement("Cross-model, reruns", ds, glm, "DeepSeek", "GLM")
    agreement("Cross-model, reruns", ds, glm, "DeepSeek", "GLM", key="strict")
    agreement("DeepSeek run-to-run", ds1, ds, "first", "rerun")
    agreement("GLM run-to-run", glm1, glm, "first", "rerun")
    agreement("GLM run-to-run", glm1, glm, "first", "rerun", key="strict")
    agreement("GLM run-to-run", glm1, glm, "first", "rerun", key="unknown")

    pairs = {p.pair_id: p for p in load_pairs(a.pairs)}
    fds = full_context_section("DeepSeek", a.full_context_deepseek, pairs, ds)
    fglm = full_context_section("GLM", a.full_context_glm, pairs, glm)

    print("\n## Full-context joint, DeepSeek vs GLM (lenient, paired by pair)")
    t = collections.Counter(
        (fds[p]["available"]["lenient"] and fds[p]["missing"]["refused"],
         fglm[p]["available"]["lenient"] and fglm[p]["missing"]["refused"]) for p in fds)
    print(f"both {t[(True, True)]}, DeepSeek only {t[(True, False)]}, GLM only {t[(False, True)]}, "
          f"neither {t[(False, False)]}; McNemar exact p "
          f"{mcnemar_exact(t[(True, False)], t[(False, True)]):.4f}")


if __name__ == "__main__":
    main()
