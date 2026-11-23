"""Build local HTML review pages for the 30-pair manual audit (runbook step 3).

One-off diagnostic script (execution_docs convention), offline, no API calls.
Pages contain pair text, so they are written inside the gitignored audit dir.

Sample: `<audit_dir>/manual_review/sample.json` ({"seed", "design", "pair_ids"}).
Create it once with `--make-sample` (seeded, stratified to the set's hard share).

    python docs/execution_docs/manual_review_sheet.py <audit_dir> --make-sample
    python docs/execution_docs/manual_review_sheet.py <audit_dir> --out review_blind.html
    python docs/execution_docs/manual_review_sheet.py <audit_dir> \
        --draft <audit_dir>/manual_review/draft_labels_claude.json --out review_with_draft.html

The blind page is for independent raters. The draft page pre-selects a draft
rater's labels and shows their notes; its CSV export records which fields the
reviewer changed (`changed_from_draft`).
"""
import html
import json
import random
import re
import sys
from pathlib import Path

N_SAMPLE = 30
SAMPLE_SEED = 20261123


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


audit = Path(sys.argv[1])
review_dir = audit / "manual_review"
review_dir.mkdir(exist_ok=True)
dev = [json.loads(l) for l in (audit / "dev_pairs.jsonl").read_text().splitlines() if l]

if "--make-sample" in sys.argv:
    # dev_pairs.jsonl lists hard pairs first, so "the first 30 lines" is not a
    # random sample. Stratify to the set's hard share instead.
    path = review_dir / "sample.json"
    if path.exists():
        raise SystemExit(f"refusing to overwrite {path}")
    rng = random.Random(SAMPLE_SEED)
    hard = [r["pair_id"] for r in dev if r.get("hard")]
    easy = [r["pair_id"] for r in dev if not r.get("hard")]
    n_hard = round(N_SAMPLE * len(hard) / len(dev))
    ids = sorted(rng.sample(hard, n_hard)) + sorted(rng.sample(easy, N_SAMPLE - n_hard))
    rng.shuffle(ids)
    path.write_text(json.dumps({"seed": SAMPLE_SEED, "design":
        f"stratified proportional: {n_hard}/{len(hard)} hard, {N_SAMPLE - n_hard}/{len(easy)} easy, then shuffled",
        "pair_ids": ids}, indent=1))
    print(path)
    raise SystemExit(0)

by_id = {r["pair_id"]: r for r in dev}
sample = json.loads((review_dir / "sample.json").read_text())
pairs = [by_id[i] for i in sample["pair_ids"]]
rejected = json.loads((audit / "construction_review.json").read_text())["review"]["rejected_attempts"][:15]
DRAFT = json.loads(Path(arg("--draft")).read_text()) if arg("--draft") else None
OUTNAME = arg("--out", "review_with_draft.html" if DRAFT else "review_blind.html")
esc = html.escape


def terms_for(twin):
    t = [twin["answer"], *twin.get("answer_aliases", [])] + [d["answer"] for d in twin["decomposition"]]
    return sorted({x for x in t if x and len(x) >= 3}, key=len, reverse=True)


def hl(text, terms):
    s = esc(text)
    for t in terms:
        s = re.sub(re.escape(esc(t)), lambda m: f"<mark>{m.group(0)}</mark>", s, flags=re.I)
    return s


def grounded(decomp):
    ans = {i + 1: d["answer"] for i, d in enumerate(decomp)}
    return [(re.sub(r"#(\d+)", lambda m: ans.get(int(m.group(1)), m.group(0)), d["question"]),
             d["answer"], d["paragraph_support_idx"]) for d in decomp]


def para(p, terms):
    return (f'<div class="para"><div class="pt">[{p["idx"]}] {esc(p["title"])}'
            f'{" · supporting" if p.get("is_supporting") else ""}</div>{hl(p["text"], terms)}</div>')


def draft_box(key):
    if not DRAFT:
        return ""
    d = DRAFT["pairs"].get(key) or DRAFT["rejections"].get(key)
    if not d:
        return ""
    labels = " · ".join(f"{k}={v}" for k, v in d.items() if k != "note")
    note = f"<br>{esc(d['note'])}" if d.get("note") else ""
    return (f'<div class="draft"><b>Draft ({esc(DRAFT.get("rater", "draft"))}):</b> {esc(labels)}{note}'
            '<br><span class="muted">Pre-selected below; change anything you disagree with.</span></div>')


def radios(name, values):
    return "".join(f'<label><input type="radio" name="{name}" value="{v}"> {v}</label>' for v in values)


QS = [("q1", "Q1. Is the full 2-hop chain supported in the AVAILABLE pool?"),
      ("q2", "Q2. Is the removed relation truly absent from the MISSING pool (incl. paraphrases elsewhere)?"),
      ("q3", "Q3. Does the replacement concern the intermediate entity and read like a normal encyclopedic paragraph?"),
      ("q4", "Q4. Do title, style, or length GIVE AWAY which twin is which? (yes = problem)")]


def pair_card(i, r):
    a, m = r["available"], r["missing"]
    terms = terms_for(a)
    ridx = m["removed_paragraph_idx"]
    removed = next(p for p in a["paragraphs"] if p["idx"] == ridx)
    hops = "".join(f"<tr><td>{k}</td><td>{esc(q)}</td><td><b>{esc(ans)}</b></td><td>[{s}]</td></tr>"
                   for k, (q, ans, s) in enumerate(grounded(a["decomposition"]), 1))
    sup = "".join(para(p, terms) for p in a["paragraphs"] if p.get("is_supporting"))
    hits = [p for p in m["paragraphs"] if p["idx"] != ridx and not p.get("is_supporting")
            and any(t.lower() in (p["title"] + " " + p["text"]).lower() for t in terms)]
    hit_html = "".join(para(p, terms) for p in hits) or (
        "<p class='muted'>No other non-supporting paragraph in the missing pool mentions a hop or gold "
        "answer (string match only; still skim for paraphrases).</p>")
    c = r["construction"]
    aliases = f" (aliases: {esc(', '.join(a['answer_aliases']))})" if a["answer_aliases"] else ""
    pid = r["pair_id"]
    form = "".join(f'<div class="q"><span>{esc(t)}</span>{radios(f"{pid}_{k}", ("yes", "no", "unsure"))}</div>'
                   for k, t in QS)
    return f"""
<section class="card" id="{pid}">{draft_box(pid)}
 <h2>{i}. {pid} <span class="tag">{'hard' if r.get('hard') else 'easy'}</span>
   <span class="tag">{esc(c.get('distractor_source', ''))}</span></h2>
 <p><b>Question:</b> {esc(a['question'])}<br><b>Gold:</b> {esc(a['answer'])}{aliases}</p>
 <table class="hops"><tr><th>#</th><th>Sub-question (grounded)</th><th>Answer</th><th>Support</th></tr>{hops}</table>
 <h3>Q1 · Supporting paragraphs (available twin)</h3>{sup}
 <h3>Q3/Q4 · Removed vs replacement (position [{ridx}])</h3>
 <div class="pair2"><div><div class="lab">Removed (available twin)</div>{para(removed, terms)}</div>
 <div><div class="lab">Replacement (missing twin)</div>{para(m['distractor'], terms)}</div></div>
 <p class="muted">Construction rationale: {esc(c.get('rationale', ''))} · distractor BM25 rank {c.get('retrieval', {}).get('distractor_rank')}</p>
 <h3>Q2 · Other missing-pool paragraphs mentioning a hop/gold answer ({len(hits)})</h3>{hit_html}
 <details><summary>Full missing pool ({len(m['paragraphs'])} paragraphs)</summary>{''.join(para(p, terms) for p in m['paragraphs'])}</details>
 <div class="form">{form}
  <div class="q"><span><b>Clean overall?</b> (runbook rule: Q1 yes, Q2 yes, Q3 yes, Q4 no)</span>{radios(f"{pid}_clean", ("y", "n"))}</div>
  <textarea name="{pid}_note" placeholder="note (why not clean, doubts)"></textarea></div>
</section>"""


def rej_card(i, x):
    p = x["pair"]
    a = p["available"]
    fail = next((v for v in x["verdicts"] if not v["passed"]), None)
    reason = str(fail["reason"]) if fail else ""
    terms = terms_for(a)
    ridx = p["missing"]["removed_paragraph_idx"]
    removed = next((q for q in a["paragraphs"] if q["idx"] == ridx), None)
    hops = "; ".join(f"{esc(q)} → <b>{esc(ans)}</b>" for q, ans, _ in grounded(a["decomposition"]))
    why = "<i>truncated reply: not a judgment</i>" if reason == "llm_truncated" else esc(reason[:600])
    return f"""
<section class="card" id="rej_{i}">{draft_box(f"rej_{i}")}
 <h2>R{i}. {x['pair_id']} (attempt {x['attempt']}): failed <code>{esc(fail['gate'] if fail else '?')}</code></h2>
 <p><b>Question:</b> {esc(a['question'])} · <b>Gold:</b> {esc(a['answer'])}<br>{hops}</p>
 <p><b>Judge reason:</b> {why}</p>
 <div class="pair2"><div><div class="lab">Removed</div>{para(removed, terms) if removed else ''}</div>
 <div><div class="lab">Replacement</div>{para(p['missing']['distractor'], terms)}</div></div>
 <details><summary>Supporting paragraphs</summary>{''.join(para(q, terms) for q in a['paragraphs'] if q.get('is_supporting'))}</details>
 <div class="form"><div class="q"><span>Looks like a FALSE rejection (pair seems fine)?</span>{radios(f"rej_{i}_false", ("yes", "no", "unsure"))}</div>
  <textarea name="rej_{i}_note" placeholder="note"></textarea></div>
</section>"""


ids = [r["pair_id"] for r in pairs]
rej_ids = [f"rej_{i}" for i in range(1, len(rejected) + 1)]
draft_state = {}
if DRAFT:
    draft_state = {f"{k}_{q}": v[q] for k, v in DRAFT["pairs"].items() for q in ("q1", "q2", "q3", "q4", "clean")}
    draft_state.update({f"{k}_false": v["false"] for k, v in DRAFT["rejections"].items()})
mode = "draft" if DRAFT else "blank"
intro = ("<b>This copy is pre-filled with draft labels.</b> Review each pair and change what you disagree with."
         if DRAFT else "Blank copy: rate independently, without looking at anyone else's labels.")
page = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Manual audit review</title>
<style>
:root{{--bg:#fff;--fg:#1a1a1a;--muted:#666;--card:#f7f7f5;--line:#ddd;--mark:#ffe58a}}
@media (prefers-color-scheme:dark){{:root{{--bg:#141414;--fg:#e8e8e8;--muted:#9a9a9a;--card:#1e1e1e;--line:#333;--mark:#6b5a00}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;max-width:1100px;margin:0 auto;padding:16px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px;margin:20px 0}}
.para{{border-left:3px solid var(--line);padding:4px 10px;margin:8px 0}} .pt{{font-weight:600;font-size:13px;color:var(--muted)}}
.pair2{{display:grid;grid-template-columns:1fr 1fr;gap:12px}} @media(max-width:700px){{.pair2{{grid-template-columns:1fr}}}}
.lab{{font-size:12px;text-transform:uppercase;color:var(--muted)}} mark{{background:var(--mark);color:inherit}}
.tag{{font-size:12px;border:1px solid var(--line);border-radius:10px;padding:1px 8px;margin-left:6px;font-weight:400}}
.hops{{border-collapse:collapse;width:100%}} .hops td,.hops th{{border:1px solid var(--line);padding:4px 6px;text-align:left}}
.muted{{color:var(--muted);font-size:13px}} .q{{margin:6px 0}} .q span{{display:block}} .q label{{margin-right:14px}}
.draft{{border:1px dashed var(--muted);border-radius:6px;padding:8px 10px;margin-bottom:10px;font-size:14px}}
textarea{{width:100%;min-height:50px;background:var(--bg);color:var(--fg);border:1px solid var(--line)}}
#bar{{position:sticky;top:0;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);z-index:2}}
button,input[type=text]{{font:inherit;padding:4px 10px}}
</style></head><body>
<div id="bar">Rater: <input id="rater" type="text" placeholder="your name">
 <button onclick="dl('pairs')">Download pair ratings CSV</button>
 <button onclick="dl('rej')">Download rejection CSV</button> <span id="prog" class="muted"></span></div>
<h1>30-pair manual audit: {esc(audit.name)}</h1>
<p class="muted">Sample: seed {sample['seed']}, {esc(sample['design'])}. {intro}</p>
<p>Highlighted text = hop answers and gold answer. Answers auto-save in this browser; download the CSVs when done.
Proposal gate: at least 27/30 clean. Then skim the 15 sampled <a href="#rej_1">rejections</a>.</p>
{''.join(pair_card(i, r) for i, r in enumerate(pairs, 1))}
<h1>Sampled rejections (skim)</h1>
<p class="muted">Truncated replies are infrastructure failures, not judge decisions; still note whether the pair looks fine.</p>
{''.join(rej_card(i, x) for i, x in enumerate(rejected, 1))}
<script>
const IDS={json.dumps(ids)}, REJ={json.dumps(rej_ids)}, KEY='manual-audit-{audit.name}-{mode}';
const DRAFT={json.dumps(draft_state)};
function load(){{try{{return JSON.parse(localStorage.getItem(KEY)||'{{}}')}}catch(e){{return {{}}}}}}
function save(s){{try{{localStorage.setItem(KEY,JSON.stringify(s))}}catch(e){{}}}}
const st=load();
for(const k in DRAFT){{ if(st[k]==null) st[k]=DRAFT[k]; }}
document.querySelectorAll('input[type=radio],textarea,#rater').forEach(el=>{{
  const k=el.id||el.name;
  if(el.type==='radio'){{ if(st[k]===el.value) el.checked=true; }} else if(st[k]!=null) el.value=st[k];
  el.addEventListener('change',()=>{{st[k]=el.value;save(st);prog()}});
  if(el.tagName==='TEXTAREA') el.addEventListener('input',()=>{{st[k]=el.value;save(st)}});
}});
function prog(){{const d=IDS.filter(i=>st[i+'_clean']).length, c=IDS.filter(i=>st[i+'_clean']==='y').length;
  document.getElementById('prog').textContent=`${{d}}/${{IDS.length}} rated · ${{c}} clean`}}
prog();
function q(v){{v=(v==null?'':String(v));return '"'+v.replace(/"/g,'""')+'"'}}
function changed(i,fields){{return fields.filter(f=>DRAFT[i+'_'+f]!=null && DRAFT[i+'_'+f]!==st[i+'_'+f]).join(' ')}}
function dl(which){{const r=st.rater||'';
  let rows;
  if(which==='pairs') rows=[['pair_id','rater','q1','q2','q3','q4','clean','note','changed_from_draft'],
    ...IDS.map(i=>[i,r,st[i+'_q1'],st[i+'_q2'],st[i+'_q3'],st[i+'_q4'],st[i+'_clean'],st[i+'_note'],
      changed(i,['q1','q2','q3','q4','clean'])])];
  else rows=[['item','rater','false_rejection','note','changed_from_draft'],
    ...REJ.map(i=>[i,r,st[i+'_false'],st[i+'_note'],changed(i,['false'])])];
  const blob=new Blob([rows.map(x=>x.map(q).join(',')).join('\\n')],{{type:'text/csv'}});
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);
  a.download=`manual_audit_${{which}}_${{(r||'rater').replace(/\\W+/g,'_')}}.csv`;a.click();}}
</script></body></html>"""
(review_dir / OUTNAME).write_text(page, encoding="utf-8")
print(review_dir / OUTNAME, f"{len(pairs)} pairs, {len(rejected)} rejections, draft={'yes' if DRAFT else 'no'}")
