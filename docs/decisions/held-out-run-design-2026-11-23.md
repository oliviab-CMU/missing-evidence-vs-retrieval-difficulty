# Decision: held-out run design — 2026-11-23

**Status:** accepted by Olivia Brown 2026-11-23 (this doc records the calls
and rationale; Q&A context in the session log)
**Depends on:** framework audit (in progress 2026-11-23) — any fatal finding
there supersedes the spend authorization below. Prerequisite: the production
frozen set `src/data/audit_20261122-035722` must be copied to any machine
that runs episodes (this machine's `src/data/CURRENT_AUDIT` still points at
the 16-pair trial set; verify via `pairs_sha256` in
`pairs_fingerprint.json`).

## Q1. Holm-correction family

**Two per-model families of 4** (each model's 4 policy-vs-standard contrasts
controlled separately). Not one pooled family of 8. The design claim is
replication across two models, so within-model control matches the claim
structure and the plan's "do not pool across providers" rule. Resolves the
"per model (open question)" note in `findings.md` §4.

## Q2. Primary model for the held-out ablations

**GLM-5.3-Flash.** The phenomenon (answering missing twins from
recognition, low support-read, wording gap) is strongest there, so the
ablations test the mechanism where it is most visible. Caveat: this choice
assumes the truncation diagnostic (Q4) comes back clean at the 8192 cap —
if truncation persists on GLM, revisit before reading GLM ablation numbers.

## Q3. Held-out matrix composition

**Core, both models:** standard, evidence, evidence_record (the E1.3
mechanism claim: forced stopping vs record rendering vs plain baseline).
**Ablations, GLM only:** confidence (fifth policy arm) and turn budget
(cap 8 probe). Scratchpad is confined to dev.

## Q4. Truncation diagnostic

**Fold into calibration, don't run a dedicated probe first.** The 8192 cap
is already the default; per-cell `truncated` status counts on the
calibration runs are the diagnostic for free. Compare truncation rate vs
the pilot's 25/384 concentrated in GLM missing twins; investigate further
only if truncation persists.

## Q5. Spend authorization

**Controls authorized now; calibration gated on the framework audit.**
Full-context control + closed-book probe on the frozen set (~$2–10 and
~$0.15/model, at measured $0.0025/episode pricing) may run as soon as the
frozen artifact is present. Calibration (~$5–10) and the held-out matrix
(~$10) wait for the audit's verdict on stats/classification correctness.
Total planned remaining spend ≈ $20–25 beyond the ~$28 audit already spent.

## Q6. Manual-audit second rater

**Blind second rater before the report (Dec 4), not the poster (Dec 1).**
The poster states "one author-verified rater; second rater in progress";
the report adds raw agreement and Cohen's κ once the second rater labels
`review_blind.html`.

## Sequencing (after the audit returns clean)

1. Copy the frozen artifact; verify fingerprint.
2. Full-context control + closed-book probe (both models).
3. Calibration on 100 dev pairs per model (this is also the truncation
   diagnostic — record `truncated` counts).
4. Freeze calibrated knobs.
5. Held-out matrix per Q3; Holm per Q1 on the primary endpoint
   (joint both-decisions contrast).
