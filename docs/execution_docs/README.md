# Execution docs — how to reproduce live runs

One document per live procedure. These are the reproduction instructions for
anything that spends credits or produces a recorded result; results and
decisions live in `docs/pilot_results/` and the specs.

| Doc | What it reproduces | Status |
|---|---|---|
| [retrieval-off-probe.md](retrieval-off-probe.md) | Closed-book memorization probe (30 Qs, 2 models) | Run 2026-11-17 |
| [trial-audit.md](trial-audit.md) | Trial `--audit` run + judge-config diagnostics | Run 2026-11-17 |
| [trial-pair-pilot.md](trial-pair-pilot.md) | Early 5-policy × 2-model pilot on the 16 trial pairs | Run 2026-11-20 |
| [production-audit.md](production-audit.md) | Production `--audit` (+ `--resume-audit`) → frozen dev/held-out sets | Run 2026-11-21/22 |
| [manual-audit.md](manual-audit.md) | 30-pair manual audit: seeded stratified sample, blind and draft review pages | Run 2026-11-23 (one author-verified rater) |
| [remaining-runs-reference.md](remaining-runs-reference.md) | Every remaining live command (setup → controls → calibration split across two machines → held-out → compare → analysis) | Reference 2026-11-24 |
| [heldout-analysis.md](heldout-analysis.md) | Offline: held-out `--compare` ×6, Holm per model, `src.eval.analysis`, trace tally (`heldout_trace_tally.py`), cost | Run 2026-11-26 ($0) |
| [generalization-extension.md](generalization-extension.md) | Pre-registered extension: GLM-5.3 + gemma-4-31B, Stage A (dev diagnosis) → push → Stage B (held-out) → verdict | Ready 2026-11-26 (projected $40–75, cap $150) |

## Conventions

- Every doc states: exact command(s), environment prerequisites, expected
  cost, expected runtime, and which result file it produces.
- If a procedure is adapted for a reason (different n, different model,
  different knobs), add a dated **Adaptations** note in the doc *and* the
  matching results doc in `docs/pilot_results/` — never silently diverge.
- One-off diagnostics (like the probe) stay as scripts in these docs rather
  than CLI modes; promote to the CLI only if they become recurring
  methodology.
