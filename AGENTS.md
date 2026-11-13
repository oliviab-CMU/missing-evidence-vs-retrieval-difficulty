# AGENTS.md

Orientation for coding/research agents (and people) new to this repo.

## What this project is

CMU 11-768 research project (Olivia Brown & Juliana Bermudez, Fall 2026):
**can search agents tell missing evidence from difficult retrieval?**
We build matched MuSiQue question pairs — an *available twin* whose bridge
paragraph is present and a *missing twin* where it is swapped for a
distractor — and run three agent stopping policies over both twins. Success
requires both decisions: answer correctly on available twins, abstain on
missing twins. The headline comparison is **between policies**, measured by
the cross-policy paired CI (`--compare`), not the within-condition gap.

Hypothesis: an explicit evidence record helps agents stop when evidence is
missing and persist when retrieval is difficult.

Key documents, in the order a newcomer should read them:

1. `README.md` — project summary, CLI usage, timeline.
2. `docs/superpowers/specs/2026-11-09-experiment-framework-design.md` — the
   core experimental design (pairs, distractors, audit gates, three
   policies, full-context control).
3. `docs/superpowers/specs/2026-11-12-policy-engagement-and-validity-fixes.md` —
   the methodological fixes: tool-based confidence reporting, progress-based
   evidence patience, separate `JUDGE_*` audit judge with answer verification,
   cross-policy CI as primary statistic. The 11-09 spec's §5/§6 are amended
   to match this spec (as of 2026-11-12), so the two documents agree; read
   this one for the rationale behind those amendments.
4. `docs/superpowers/specs/2026-11-09-tracking-scaffolding-design.md` —
   tracking/provider scaffolding.

## Layout

```
src/pairs/        # pair construction: load MuSiQue, mine distractors,
                  #   build twins, audit gates, freeze dev/heldout sets
src/agents/       # ReAct Harness (harness.py), three policy system prompts
                  #   (prompts.py), LLM client + JUDGE_* config (llm.py)
src/env/          # tools (search/read/answer/abstain/report_confidence/
                  #   evidence-record actions), BM25 retrieval, pool state,
                  #   EvidenceRecord (progress-based stopping)
src/eval/         # classify_episode, answer matching, aggregate + engagement
                  #   summary (report.py), paired CIs, cross_policy.py
                  #   (the primary statistic), full-context control
src/tracking/     # wandb tracker, run naming + variant tags, dotenv loader
src/run_experiment.py  # the CLI (see below)
src/data/         # frozen pairs (dev_pairs.jsonl, heldout_pairs.jsonl) +
                  #   pairs_fingerprint.json — produced by --audit
modal/            # Modal scaffolding (vLLM serve, in-cloud runs)
tests/            # mirror tests per module; FakeLLM doubles, no network
```

## The three policies (one harness, stopping layer only differs)

- **standard**: model judgment + turn cap; may call `abstain` itself.
- **confidence**: model must call `report_confidence` (0.0–1.0) alongside
  task tools; the harness force-abstains after `conf_patience` (default 2)
  *consecutive* sub-threshold reports (threshold default 0.3; the prompt
  deliberately does not state the number). Unreported turns are logged
  (`confidence_unreported_turns`) but do not break the streak.
- **evidence**: model maintains a structured evidence record via
  `note_relation`/`link_passage`/`flag_unresolved`; the harness re-injects
  the rendered record each turn and force-abstains when unresolved relations
  remain and there has been no *progress* (new link or new relation) for
  `evidence_patience` turns. **Progress-based, not activity-based** —
  searching without finding does not reset the clock. This is deliberate
  (see 11-12 spec Decision 2); do not "fix" it back to activity-based.
  The record is current state, not history: the harness keeps exactly one
  record message at the end of the context, replacing it each turn (see
  11-12 spec Decision 9).

All three share identical task tools, context limits, and turn caps. Episode
results carry `engagement` dicts (relations_noted/links_made for evidence;
reports_made/unreported_turns for confidence) — these exist to detect a
silently inert policy; don't remove them.

## The audit gates (--audit) — data validity lives here

`build_candidates` → `audit_and_freeze` with 4 gates per pair, retrying up
to 3 candidate distractors:

1. Available twin answerable (judge; judge's stated answer must match gold —
   `judge_answer_mismatch` otherwise). Cached per pair across retries.
2. Missing twin unanswerable; a judge answer matching gold is definitive
   leakage (`judge_answer_leak`) regardless of `derivable`.
3. Distractor retrievable (BM25 top-k for the bridge sub-question) and no
   gold leak anywhere in the missing pool except the hop-1 paragraph.
4. Tone/register/length match between bridge and distractor (judge).

Judge model: `JUDGE_BASE_URL`/`JUDGE_API_KEY`/`JUDGE_MODEL`. `--audit` refuses
to run on a shared judge — either a partial/missing `JUDGE_*` set or the same
model as the agent — unless `--allow-shared-judge` is passed (which records
`judge_shared: true` in the fingerprint). "Same model" is decided after
normalization (case, separators, provider prefix), so `Qwen/Qwen3.5-9B` and
`qwen3_5_9b` count as one model. **Never audit with the same model
family as the agents under test if you can avoid it** — the agent model's
blindspots bias the frozen set. The fingerprint
(`src/data/pairs_fingerprint.json`) records yield, audit cost, and
`judge_shared`; size `--n` as `350 / observed_yield`. No episodes run before
the fingerprint exists (the CLI enforces it).

The fingerprint also carries per-split sha256 digests (`split_sha256`). Before
any episode, the runner checks that every pair in `--pairs` belongs to
`--split` and that the file matches the frozen digest for that split; a
mismatch exits before spending credits. The check runs before `--n` slicing
(`--n` is a view of the frozen set). Fingerprints written before per-split
digests existed still run on the split-field check alone.

## CLI (`python -m src.run_experiment`)

| Mode | What it does | Credits? |
|---|---|---|
| `--audit` | Build + audit + freeze pair sets | Yes (judge API) |
| *(default)* | Episode run over a frozen set | Yes |
| `--pilot` | Small untracked diagnostic (`--n` defaults 20) | Yes, small |
| `--calibrate` | Confidence-threshold grid sweep | Yes, small |
| `--compare` | Cross-policy paired CI from two results files | No |
| `--full-context` | Full-context control | Yes |

Stopping knobs (defaults): `--confidence-threshold 0.3`,
`--conf-patience 2`, `--evidence-patience 2`. Non-default values tag the
wandb run name (`thresh0.5`, `confpat3`, `evpatience3`). `--calibrate`
sweeps the threshold from `--threshold-grid` and ignores
`--confidence-threshold`.

Default artifact paths carry policy, split, model slug, and any non-default
params: `results/<policy>_<split>_<model>[_<tags>].jsonl`, with
`_fullcontext` / `summary_` variants alongside. Two runs that differ only in
model or in a stopping/sampling parameter therefore cannot overwrite each
other. `--out` still overrides. Per-episode errors are isolated, but 5
consecutive errors abort the run (`EpisodeErrorStreak`, exit 2) rather than
report 0% success as a finding; partial rows stay on disk for diagnosis.

## Hard constraints

1. **Never spend credits or start containers as part of code changes.**
   All tests use `FakeLLM` (src/agents/llm.py) and fake wandb modules; the
   suite runs fully offline. Real runs are the users' decision.
2. **All work on a branch** (this is a research repo on a
   deadline; main stays for merges the team approves).
3. **Full suite must pass**: `python -m pytest tests/ -q` from repo root
   (~276 tests, <30s). Imports are `from src.<pkg> import ...` (conftest
   puts the root on sys.path).
4. `.env` is gitignored; `.env_template` documents every variable. Real
   environment variables always override `.env` values.
5. Episode runs refuse to start without wandb tracking unless
   `--allow-untracked`/`ALLOW_UNTRACKED=1` (credit protection) — keep that
   guard intact; `--pilot` sets it internally and that is the sanctioned
   bypass.
6. Methodology decisions live in the specs under `docs/superpowers/specs/`
   and supersede individual preferences. If code and spec disagree, either
   fix the code or (if the spec is outdated) update the spec in the same
   change — never leave them disagreeing.

## Conventions worth knowing

- **Mirror test files**: every module change lands with its test file in the
  same task (`tests/<pkg>/test_<module>.py`). TDD is the norm.
- **Paired everything**: outcomes are paired per pair_id. Any new metric
  that mixes conditions or policies without pairing is probably wrong —
  ask first.
- `results/` and `runs/` are run artifacts; `src/data/` is frozen data with
  a sha256 fingerprint. Don't hand-edit either; regenerate via the CLI.
- Summary key naming: the within-condition CI is
  `within_condition_paired_ci` (descriptive); cross-policy is the
  `cross_policy` table from `--compare` (primary). `premature_refusal` is
  renamed to `premature_abstention` at the logging boundary — search for
  both. The lenient metric (`success_rate_lenient`) is descriptive only;
  strict matching (`success_rate` / `cross_policy`) stays the primary metric.
- The BM25 tokenization in `src/env/retrieval.py` MUST match
  `src/pairs/audit.py`'s `bm25_rank` (whitespace lowercase). Don't change
  one without the other.

## Timeline context (as of Nov 2026)

Nov 12: data decision → Nov 19: freeze → Nov 20–23: evaluate → Nov 24–30:
analyze/write/poster. Before the data decision, run `--pilot` per policy
(engagement check — verify the interventions actually engage) and size
`--n` for `--audit` from measured yield. Calibrate the confidence threshold
on dev only; never tune on held-out.
