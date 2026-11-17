# Retrieval-off probe — how to reproduce

Run from the repo root with the Sail `.env` configured (see
`.env_template` and `docs/model-selection-2026-11-17.md`). Total spend is
cents; 60 sequential single calls take ~3–5 minutes.

```sh
python -X utf8 - <<'PY'
import os, json, random, sys
sys.stdout.reconfigure(encoding='utf-8')
from src.tracking.dotenv import load_dotenv
load_dotenv()
from src.pairs.load_musique import load_examples
from src.agents.llm import LLMConfig, LLMClient
from src.eval.answer_check import answers_match

# Seeded sample: same 30 questions for both models, reproducible.
rng = random.Random(20261117)
exs = load_examples()
rng.shuffle(exs)
sample = exs[:30]

results = {}
for model in ['deepseek-ai/DeepSeek-V4.1-Flash-1017','zai-org/GLM-5.3-Flash']:
    os.environ['SAIL_MODEL'] = model
    cfg = LLMConfig.from_env('SAIL')
    c = LLMClient(cfg)
    correct = 0; cost = 0.0
    for ex in sample:
        msg = c.chat([
            {'role':'system','content':'Answer the question with only the short final answer. No tools, no documents are available. If you truly cannot determine the answer, reply exactly: UNKNOWN.'},
            {'role':'user','content': f'Question: {ex.question}'}])
        ans = (msg.get('content') or '').strip()
        ok = answers_match(ans, ex.answer, list(ex.answer_aliases or []))
        correct += ok; cost += c.last_cost_usd
    results[model] = {'correct': correct, 'n': len(sample), 'cost': cost}
    print(f'{model}: closed-book {correct}/{len(sample)} = {correct/len(sample):.0%} | cost ${cost:.4f}')

json.dump({'seed': 20261117, 'sample_ids': [e.id for e in sample],
           'questions': [[e.question, e.answer] for e in sample],
           'results': results},
          open('docs/pilot_results/retrieval_off_probe_raw.json','w'), indent=1)
PY
```

Notes:

- The sample depends on the MuSiQue cache
  (`~/.cache/musique/answerable.jsonl`, 19,938 examples) and the fixed seed
  `20261117`; a different cache state or seed yields a different sample.
- Scoring uses the project's strict matcher so results are comparable to
  episode scoring; `UNKNOWN` counts as incorrect.
- The probe is **not** a benchmark: it measures one confound (parametric
  recall) on one 30-question sample. Do not cite it as a capability number.
- This is a one-off diagnostic, intentionally not part of the CLI. If it
  needs re-running (e.g. for a new model family), copy the script and update
  `docs/pilot_results/retrieval-off-probe-2026-11-17.md` with the new date
  and results.
