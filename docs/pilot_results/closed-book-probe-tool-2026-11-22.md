# Closed-book probe on frozen pairs: tool added (2026-11-22)

**Purpose.** The retrieval-off probe (2026-11-17) was a 30-question screen on
random MuSiQue questions. The minimal publishable plan (E1.5) needs a
memorization flag for each frozen pair, to use as a covariate when relating
pair features to outcomes (E5.2). The trial pilot suggested GLM often answers
from recognition, which makes this covariate more important.

**Design.**
- `python -m src.eval.closed_book --pairs <files>` asks the probe's verbatim
  system prompt once per pair. Twins share the question, so one call covers
  both.
- Each row records strict match, lenient match, `UNKNOWN`, cost and
  difficulty.
- The summary splits the strict rate by hard and easy.
- Infrastructure errors are recorded per row, make the exit status non-zero,
  and never count as "not memorized".
- It is an explicit untracked diagnostic, like `--pilot`. An existing
  `--out` file is refused.

**Results.** Not run yet (no live calls). Offline tests in
`tests/eval/test_closed_book.py` (7 tests) use FakeLLM.

**Interpretation.** None yet. Once run, pairs answered closed-book mark
missing-twin "answers" that may be recognition rather than retrieval. Report
outcomes with and without them as a sensitivity analysis, never as an
exclusion rule chosen after seeing results.

**Spend.** $0.

## Adaptations
- None. The prompt is unchanged from the 2026-11-17 probe so rates stay
  comparable.
