"""Reproduce every number in controls-findings-2026-11-24.md (offline, $0).

    python docs/pilot_results/controls_analysis_2026-11-24.py \
        --pairs src/data/audit_20261122-035722/dev_pairs.jsonl \
        --closed-book-deepseek results/closed_book/20261123-222921_deepseek-ai-deepseek-v4-1-flash-1017.jsonl \
        --closed-book-glm results/closed_book/20261123-235327_zai-org-glm-5-3-flash.jsonl \
        --full-context-deepseek results/evidence_dev_deepseek-ai-deepseek-v4-1-flash-1017_20261123-184918_825a700c_fullcontext.jsonl

The full-context rows predate lenient scoring of the control (fixed in #21), so
they are re-scored here from the stored raw_response with the same
`answer_matches` and `_is_refusal` the control uses. Stored strict statuses are
asserted to reproduce exactly before the lenient numbers are reported.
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


def load(path):
    return [json.loads(l) for l in open(path)]


def closed_book_section(name, rows):
    ok = [r for r in rows if r["status"] == "ok"]
    err = [r for r in rows if r["status"] != "ok"]
    trunc = sum("LLMTruncationError" in (r.get("error") or "") for r in err)
    print(f"\n## Closed-book {name}  ({rows[0]['run_config']['model']}, max_tokens "
          f"{rows[0]['run_config']['max_tokens']})")
    print(f"rows {len(rows)}, ok {len(ok)}, error {len(err)} (truncation {trunc}), "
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--closed-book-deepseek", required=True)
    ap.add_argument("--closed-book-glm", required=True)
    ap.add_argument("--full-context-deepseek", required=True)
    a = ap.parse_args()

    ds = closed_book_section("DeepSeek", load(a.closed_book_deepseek))
    glm = closed_book_section("GLM", load(a.closed_book_glm))

    both = sorted(set(ds) & set(glm))
    t = collections.Counter((ds[p]["lenient"], glm[p]["lenient"]) for p in both)
    a11, a10, a01, a00 = t[(True, True)], t[(True, False)], t[(False, True)], t[(False, False)]
    n = len(both); po = (a11 + a00) / n
    pe = ((a11 + a10) * (a11 + a01) + (a01 + a00) * (a10 + a00)) / n ** 2
    print(f"\n## Cross-model (lenient, pairs ok in both, n={n})")
    print(f"both {a11}, DeepSeek only {a10}, GLM only {a01}, neither {a00}; "
          f"kappa {(po - pe) / (1 - pe):.3f}; McNemar exact p {mcnemar_exact(a10, a01):.4f}")
    print(f"either model: {wilson(a11 + a10 + a01, n)}")

    pairs = {p.pair_id: p for p in load_pairs(a.pairs)}
    fc = load(a.full_context_deepseek)
    res = collections.defaultdict(dict)
    for r in fc:
        p = pairs[r["pair_id"]]
        twin = p.available if r["condition"] == "available" else p.missing
        text = (r["raw_response"] or "").strip()
        ref = _is_refusal(text)
        strict = bool(text) and not ref and answer_matches(text, p, twin)
        lenient = bool(text) and not ref and answer_matches(text, p, twin, lenient=True)
        assert strict == (r["status"] == "matched"), f"stored strict status mismatch {r['pair_id']}"
        res[r["pair_id"]][r["condition"]] = {"strict": strict, "lenient": lenient,
                                             "refused": ref, "raw": text}
    print(f"\n## Full-context DeepSeek (dev, n={len(res)} pairs); stored strict reproduced")
    for cond in ("available", "missing"):
        for key in ("lenient", "strict"):
            print(f"  {cond:9} {key:7} matched: {wilson(sum(v[cond][key] for v in res.values()), len(res))}")
        print(f"  {cond:9} refused        : {wilson(sum(v[cond]['refused'] for v in res.values()), len(res))}")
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
            cbans = ds[pid]["answer"][:40] if pid in ds else "n/a"
            print(f"    {pid} lenient_match={m['lenient']} gold {pairs[pid].available.answer!r} "
                  f"| fc {m['raw'][:45]!r} | closed-book {cbans!r}")

    print("\n## Closed-book DeepSeek knowledge x full-context DeepSeek (dev)")
    for key in ("lenient", "strict"):
        for known in (True, False):
            ids = [p for p in res if p in ds and ds[p][key] is known]
            ref = sum(res[p]["missing"]["refused"] for p in ids)
            av = sum(res[p]["available"]["lenient"] for p in ids)
            print(f"  closed-book {key} known={known}: missing refused {wilson(ref, len(ids))}; "
                  f"available lenient {wilson(av, len(ids))}")


if __name__ == "__main__":
    main()
