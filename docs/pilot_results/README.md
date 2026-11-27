# Pilot results — dated record of live diagnostic runs and decisions

One document per live run or review, named `<thing>-<date>.md`. Each doc
records: purpose, design, results, interpretation, and an **Adaptations**
section updated whenever something was changed for a stated reason.

| Doc | Kind | Date |
|---|---|---|
| [model-fit-review-2026-11-17.md](model-fit-review-2026-11-17.md) | Difficulty/ceiling-risk review + pilot go/no-go criteria | 2026-11-17 |
| [retrieval-off-probe-2026-11-17.md](retrieval-off-probe-2026-11-17.md) | Closed-book memorization probe | 2026-11-17 |
| [harness-episode-smoke-2026-11-17.md](harness-episode-smoke-2026-11-17.md) | Full ReAct-loop episode, both agent models | 2026-11-17 |
| [trial-audit-postmortem-2026-11-17.md](trial-audit-postmortem-2026-11-17.md) | Trial audit 0/12: judge truncation; high-effort decision | 2026-11-17 |
| [gate3-root-cause-2026-11-17.md](gate3-root-cause-2026-11-17.md) | Gate-3 failures: ungrounded `#N` queries + retrievability-blind selection | 2026-11-17 |
| [judge-hardening-2026-11-17.md](judge-hardening-2026-11-17.md) | Strict schema + evidence-quote validator + API fixes; live verification | 2026-11-17 |
| [trial-audit-rerun-2026-11-18.md](trial-audit-rerun-2026-11-18.md) | Trial re-run: 11/36 frozen (30.6%); gate-1 strictness decision | 2026-11-18 |
| [trial-audit-rerun-2026-11-19.md](trial-audit-rerun-2026-11-19.md) | Trial re-run: 16/36 frozen (44.4%), lenient gate-1 | 2026-11-19 |
| [judge-validity-census-2026-11-19.md](judge-validity-census-2026-11-19.md) | Census of judge verdicts; judge fit as validity arbiter | 2026-11-19 |
| [pilot-readiness-review-2026-11-19.md](pilot-readiness-review-2026-11-19.md) | Pre-pilot review: budget confound, answer wording, turn cap, engagement thresholds | 2026-11-19 |
| [smoke-test-2026-11-20.md](smoke-test-2026-11-20.md) | Smoke test: all calls 401 (invalid Sail key); preflight + de-cascading added | 2026-11-20 |
| [trial-pair-pilot-2026-11-20.md](trial-pair-pilot-2026-11-20.md) | Trial-pair pilot: 12 runs, both models; go/no-go gates pass, cap 15 confirmed | 2026-11-20 |
| [session-summary-2026-11-20.md](session-summary-2026-11-20.md) | Session summary: smoke re-run, PR #8 round-trip fix, pilot, spend | 2026-11-20 |
| [candidate-building-speedup-2026-11-21.md](candidate-building-speedup-2026-11-21.md) | Audit build phase ~2.3 h → ~45 min, byte-identical; progress lines | 2026-11-21 |
| [cost-accounting-fix-2026-11-21.md](cost-accounting-fix-2026-11-21.md) | Pilot spend was $0.95, not $23.52 (running total summed); per-episode cost field | 2026-11-21 |
| [production-audit-2026-11-22.md](production-audit-2026-11-22.md) | Production audit: 350 frozen (88 hard), 49% yield, ~$28; judge truncation selects against hard pairs; keep-set decision | 2026-11-22 |
| [judge-cache-provenance-fix-2026-11-22.md](judge-cache-provenance-fix-2026-11-22.md) | Judge cache: no truncations cached, config in key; full judge provenance; resume-wide summary | 2026-11-22 |
| [closed-book-probe-tool-2026-11-22.md](closed-book-probe-tool-2026-11-22.md) | Per-pair closed-book (memorization) probe tool on frozen sets; not yet run | 2026-11-22 |
| [pre-calibration-scoring-2026-11-22.md](pre-calibration-scoring-2026-11-22.md) | Four decisions implemented (8192 cap, `truncated`, `forced_abstention`, lenient primary + support axis); pilot re-scored offline, $0 | 2026-11-22 |
| [manual-audit-2026-11-23.md](manual-audit-2026-11-23.md) | Manual audit: validity 29/30 (passes), literal 24/30; 2 degenerate + 6 alias-contaminated pairs found; LLM-drafted, author-verified | 2026-11-23 |
| [pair-annotations-2026-11-23.md](pair-annotations-2026-11-23.md) | Reviewed pair annotations: 6 contaminated aliases dropped at scoring, 2 degenerate pairs kept + sensitivity block; pilot re-score unchanged, $0 | 2026-11-23 |
| [analysis-tooling-2026-11-23.md](analysis-tooling-2026-11-23.md) | Offline E5.1 error taxonomy + E5.2 feature-outcome tool (`src.eval.analysis`); tested on fakes, not yet run, $0 | 2026-11-23 |
| [full-context-truncation-2026-11-24.md](full-context-truncation-2026-11-24.md) | Full-context control: truncation recorded (not a crash), incremental writes, lenient-primary scoring, per-row cost; $0 |  2026-11-24 |
| [controls-findings-2026-11-24.md](controls-findings-2026-11-24.md) | Complete controls, both models: closed-book memorization 43% DeepSeek / 36% GLM lenient (reruns clear truncation errors; run-to-run κ ≥ 0.78); full-context joint 90% DeepSeek / 85% GLM; memorized answers did not override abstention; no real leakage |  2026-11-24 |
| [resume-runs-2026-11-24.md](resume-runs-2026-11-24.md) | `--resume` for main/pilot/calibration/full-context/closed-book: keep finished rows, re-run errors, refuse config mismatch; early exit keeps out-of-order episodes; $0 | 2026-11-24 |
| [llm-call-performance-2026-11-24.md](llm-call-performance-2026-11-24.md) | Slow controls: no greedy truncation re-ask, SDK retries off + timeout, `--workers` for closed-book/full-context, full-attempt cost; spec amendment; $0 | 2026-11-24 |
| [heldout-matrix-2026-11-26.md](heldout-matrix-2026-11-26.md) | Held-out matrix (9 runs, 250 pairs): paired comparisons + Holm per model, E5.1/E5.2 analysis, GLM evidence_record trace review, spend $11.90; offline $0 | 2026-11-26 |
| [generalization-preregistration-2026-11-26.md](generalization-preregistration-2026-11-26.md) | Pre-registered failure-mode → better-gate rule; `src.eval.failure_mode`; GLM-5.3 + gemma-4-31B checked; post-hoc check on the original models (both consistent); $0 | 2026-11-26 |

Cross-experiment digest for the poster/report: [../findings.md](../findings.md).

Reproduction instructions for every live procedure live in
[docs/execution_docs/](../execution_docs/README.md).
