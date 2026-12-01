# DEV2-189.12 — D2.1 field correction audit

Baseline: exact restored 189.8 source, rollback commit ed911cd74c6164cb8c42c278a447b133dab071ad. D2.1 planned 2–4 Dec 2026.

## Inventory and confirmed gaps
- Existing full-field API distinguishes assessment, source exceptions and technical read-only fields; legacy relevance and sentiment have separate revision-aware endpoint. Campaign 9 audit-only scope and permissions retained. Source, assessment and operational projections are not overwritten.
- Electoral relevance, type, potential issue, people, parties, organizations, jurisdiction, chronology, evidence quality, verification gaps, narrative and public concerns are available as existing assessment or correction fields. Not all are populated by the AI. Structured candidate links, verified geography and deduplicated incident identity are not established by free text. Reputation sentiment is not a measure of institutional performance. These are downstream contract gaps, not grounds to infer missing data.
- Confirmed: asynchronous child save completion could call parent refresh and next-source navigation after an officer moved to a different evidence record. Use captured campaign, evidence and generation; combine refresh and optional next in one guarded callback. A stale completion is ignored for UI navigation only, not a cancellation of an authorized write.
- Confirmed: date regex admitted impossible calendar dates and times. Retain existing format rules and validate with datetime.fromisoformat; reject before appending a ledger event. Do not infer dates or modify stored originals.

## QA
Existing DEV2 workflow runs expanded request scope regression, assessment projection checks and isolated PostgreSQL full workbench integration with new invalid date and unchanged revision assertions, plus valid/invalid date unit cases. Browser QA still required. No global localization, shared workflow, schema, production permissions, publication or training changes. Manual write QA only in an explicitly isolated authorized environment with synthetic evidence. D2.1 not accepted yet.
