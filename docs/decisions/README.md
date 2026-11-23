# Pre-calibration decisions — 2026-11-22

Four team decisions were pending after the trial-pair pilot
(`trial-pair-pilot-2026-11-20.md`, Next section). On 2026-11-22 we ran a
literature review per decision (four parallel research agents), then an
independent verification agent re-checked every claim against its cited source
before anything here was frozen. Course constraints
(`course-requirements-2026.md`): workshop-level scope, report due Dec 4 2026.

| Doc | Decision | Status |
|---|---|---|
| [truncation-handling.md](truncation-handling.md) | Raise output cap to 8192; truncated episodes stay failures with a `truncated` status column | Frozen, pending team sign-off |
| [scoring-rule.md](scoring-rule.md) | Lenient primary + strict secondary + mandatory evidence-quote support gate under both | Frozen, pending team sign-off |
| [evidence-policy-forced-abstains.md](evidence-policy-forced-abstains.md) | Keep evidence/evidence_record contrast; report forced-abstain rate as its own axis; re-run render-controlled before attribution | Frozen, pending team sign-off |
| [../pilot_results/production-audit-2026-11-22.md](../pilot_results/production-audit-2026-11-22.md#decision-keep-the-frozen-set-recommended-2026-11-22) | Keep `audit_20261122-035722` despite 1024-token judge truncation; report selection effect; fix cache/config before any future audit | Recommended 2026-11-22, pending team sign-off |
| [thresholds-and-statistics.md](thresholds-and-statistics.md) | Keep 0.5/0.8 engagement floors, reframed as pre-registered bounds (claim at pooled level); Wilson CIs, mid-p McNemar on twin pairs, Holm correction, stated MDE | Frozen, pending team sign-off |

Each doc records the decision, the rationale, the citations it rests on, and
which citations could not be verified. Sources marked **[preprint]** were not
peer-reviewed at verification time; none of the decisions rests on a preprint
alone.

**Process note (for the report's method section).** The review was run before
looking at new pilot data (preregistration rationale: Nosek et al. 2018,
https://doi.org/10.1073/pnas.1708274114), and the scoring/threshold decisions
were frozen before calibration runs, so the held-out evaluation has no
researcher degrees of freedom in these choices (Simmons et al. 2011,
https://doi.org/10.1177/0956797611417632).
