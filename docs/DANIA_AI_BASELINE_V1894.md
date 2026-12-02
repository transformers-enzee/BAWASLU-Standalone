# DANIA AI — independent AI5 baseline, Dev3 189.4

Source: AI5 files in Dev3 parent 0f4e84731d43a5141bf203298de101a657ae661a;
core AI5 files and selected dependencies match integration commit
9270440f2406f534ef0220e24c351e839faa246b. This is not proof of the live AI5 deployment version.

Independent backend, frontend, attachment cache, routes, source anchors and
saved-chat/shared-snapshot tables. Model config falls back to existing AI5
settings, prompts retain baseline behavior apart from DANIA identity.
Shared authentication, authorization and read-only source services are reused.
No AI5 file is modified. No production data is copied.

## Integration gate
Technical Lead approval required for changes to backend/app/main.py,
frontend/src/App.jsx and frontend/src/components/intel/AccessNavigation.jsx.
Register app.dania.api.router as dania_router beside AI5; add DANIAAssistant
for /dania-ai and /management/dania-ai with existing access protections.
Add separate menu item; leave AI5 in place. Enable BAWASLU_DANIA_ENABLED=true
only in verified isolated Dev3 service. No environment changes made here.
DANIA is disabled by default.

## Database
First verify Dev3 DATABASE_URL points to independent development database
with base users/auth/permissions and SmartRadar schema already initialized.
Manually apply database/dania_migrations/202612020001_dania_saved_shares.sql
ONLY on verified isolated PostgreSQL with the expected users table and
Supabase roles. SQL is additive; do not run against production or AI5.
No migration has been executed. Keep startup read-only and do not run
unreviewed migrations/workers. Confirm appropriate test users.

## Acceptance
Run copied AI5 synthetic regression suites against DANIA alongside unchanged
AI5 tests, plus isolation tests. Frontend route registration and imported
page build, authentication, live web search, attachment, history, share and
export QA still required. CI tests use in-memory SQLite and mock providers.
No live external AI calls intended in CI. No new enhancements in this batch.
