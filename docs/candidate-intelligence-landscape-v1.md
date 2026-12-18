# Candidate Intelligence — HTML-aligned global briefing V1

## Source of truth
- Visual structure: `BAWASLU_Workspace.html`, Candidate Intelligence sections 03/04.
- Read evidence from **authorized, deduplicated saved Candidate Listening posts** (both official-account and related mentions), never fictional Candidate A/B fixtures.
- `/workspace-status/candidate` metrics and charts remain independently driven by the saved Watchlist metrics contract.

## Situation Briefing (03)
- Single **cross-candidate** scope across the selected jurisdiction, reporting period and candidate tier. Clicking a candidate chart or overview row does not silently turn this into one candidate's briefing.
- Existing HTML hierarchy: tinted Intelligence Summary panel; Supervision Focus and What BAWASLU Needs to Know twin cards; evidence basis footer.
- AI produces one consistent English+Indonesian report, with cached source IDs. Real counts and timestamps are backend-derived and never invented by a model.

## Priority Intelligence & Actions (04)
- Up to five issues, fewer if fewer are supported, never filler.
- Each expandable card: observed finding, Recommended action, Expected outcome, Information gaps, Suggested responsible unit, Supporting steps. These are suggestions for **human verification**, not automated legal determinations.
- Evidence drawer is right aligned and retrieves only the *specific original source IDs cited in the saved report*, rechecking the viewer's current source permissions.
- Search, platform, candidate association, review-state filter, sorting and pagination work on those retrieved saved sources. There is no search for merely similar posts.
- Assignment preparation is an explicit officer-controlled draft and copy into the authorized Case Management workspace. Clicking it does not auto-create or dispatch a case.

## Backend contracts
- `candidateIntelligenceLandscapeStatus`: read cached bilingual report for (actor, period, jurisdiction, tier, eligible candidate IDs), no paid API calls.
- `candidateIntelligenceLandscapeGenerate`: explicit paid API request from an authorized analyst, or a shared nationwide automated report created by the already opt-in paid worker.
- `candidateIntelligenceLandscapeEvidence`: exact underlying saved source rows, permission checked every time; includes only current officer review markers, never inferred violation labels.
- Table: `candidate_intelligence_landscape_briefs`, per-actor/authorization scope, RLS enabled and direct Supabase anon/authenticated grants revoked.
- Automatic paid generation is opt-in from Administration, with a database-stored daily call ceiling and refresh interval. No new Render env variables; keep the existing server-side API key.
- Automatic worker generates **one nationwide landscape snapshot** instead of separate per-candidate summaries. Narrower filters can be generated manually; automatic subset snapshots only appear where their scope matches exactly.
- Unchanged chunks are reused. Newly saved sources trigger one refreshed evidence-grounded synthesis, not a call per post. No report is returned as complete from a truncated source population.
- No automatic potential violation identification, law-enforcement referral, citizen author profiling or candidate scoring.

## Deployment and verification
- Apply the additive `backend/sql/20261216_candidate_intelligence_landscape.sql` to the actual BAWASLU DB before deploying code to read-only staging.
- Keep automatic paid AI disabled until an authorized administrator opts in. Test with saved posts, inspect bilingual equivalence and open original URLs before the showcase.
- Core Python unit tests: `backend/tests/test_candidate_intelligence_landscape.py`.
- Browser regression: `frontend/e2e/dev1-candidate-intelligence.spec.js`.
