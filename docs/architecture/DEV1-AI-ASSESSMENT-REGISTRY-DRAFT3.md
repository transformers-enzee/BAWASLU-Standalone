# Dev1-206.1 — registry review storage and historical election schedule references

Continues 206.0. Read-only audit of the shared bawaslu Supabase public schema found existing Watchlist, source-account, issue-category and assessment tables, no dedicated six-registry tables in public. No row-level content read or database mutation. Preserve existing identity records, relationships and assessment receipts. Other schemas and database role ownership not audited.

Existing regions.json inventory: 38 provinces, 514 Kabupaten/Kota, unique codes and no missing province parent links. Structural check only; official dataset currency and alias ambiguity review pending. Reuse source, no duplicated geography table or inference about personal locations.

R06: 11 original historical national schedule entries transcribed from PKPU 3/2022 annex page 8, PKPU 2/2024 annex pages 7–8, and PKPU 13/2024 annex I page 37. Last source text inspected; screenshot unavailable. Dates are source-reported original schedules, not case-specific legal determinations. Verify amendments, local contest variations and exceptions before approval.

Draft review snapshot code writes only bundled inactive content with version and digest; immutable-version conflict and corruption checks. Tested via isolated SQLite in combined QA. PostgreSQL private-schema SQL is a proposal, not an applied migration or tested production security setup. Explicit DB ownership, least-privilege role, isolated PostgreSQL QA and approved migration remain pending. No live API, user-facing UI, active retrieval or AI dispatch. No shared DB schema changes or paid requests.

D1.4.10 and .23: reference content/structural checks advanced, not complete. D1.4.25: review snapshot foundation only. D1.7: offline integrity tests; no measured AI accuracy. D1.5 and D1.6 unchanged. Preserve existing combined QA+GHCR workflow. No manual QA or Render change for isolated content and storage foundation.
