# Candidate Intelligence — saved-post auto refresh (Dev1)

## Source of truth
- Candidate Listening / Independent Watchlist saved posts, including registered
  account posts and public posts about a registered candidate.
- No fresh social crawling is started by this feature.
- Candidate attribution, authorization, source grouping and publication-date scope
  are identical to Independent Watchlist. A newly captured duplicate does not
  count as new evidence.
- No AI relevance, sentiment, violation classification, finding, or human-review
  assignment is performed here. The summaries only describe public discussions,
  with saved post links. They are not verified facts or a public-opinion survey.

## Behavior
1. The auto worker starts only when explicitly enabled in a writable runtime.
2. Periodically it inspects registered active candidates and computes a source
   fingerprint from all distinct saved text posts in the configured reporting
   period (default 30 days).
3. Unchanged evidence -> **zero paid AI calls**.
4. Changed evidence -> one refresh for the batch, not one request per post.
5. Unchanged previous 35-post analysis batches are reused; new/changed batches
   and the final synthesis use paid API requests.
6. One bilingual EN/ID report is saved as a single scope-specific snapshot with
   supporting source IDs/URLs, timestamp, provider model and coverage caveats.
7. Status reads and language switching are read-only and make no paid API calls.
8. The shared automatic snapshot is accessible only to officers with Nationwide
   scope and existing Candidate Intelligence access. Regional officers retain
   per-officer, scope-filtered manual snapshots; nationwide summaries must not
   leak out-of-scope source content.
9. The last successful snapshot is retained when generation fails, rather than
   being replaced with invented text. No automatic violation recommendation.

## Controls: Administration, not Render environment variables

- Visit **Administration → Candidate Intelligence AI Settings** using a
  Nationwide Administrator account. This is restricted by server-side
  `manage_users` and `administration` permissions.
- Toggle automatic paid refresh explicitly. Defaults **OFF**.
- Set a positive **Maximum paid model calls / 24 hours** (e.g. 20). This is
  a conservative count of reserved paid model calls, not a monetary limit.
- Select a **Reporting period** (7/14/30/90 days) and a **minimum refresh
  interval** (default 15 minutes). Select specific candidates if desired;
  otherwise all active candidates are eligible.
- Check the separate cost authorization checkbox and save. The settings are
  saved in the application database, audited, and picked up by the worker
  without restarting the service.
- The backend scans for changes every three minutes. No new environment
  settings are necessary for this feature.

**Keep existing server secrets and deployment safety flags where they belong:**
`OPENAI_API_KEY` remains a Render secret and is never transmitted to the
browser. `BAWASLU_STARTUP_READ_ONLY=true` disables automated writes as
before. The worker is not started in read-only mode. The application shows
the reason when paid refresh cannot be enabled. Do not disable read-only
protection blindly on shared staging.

The database table `candidate_intelligence_auto_settings` stores one
non-secret settings row. The table is created by the application's existing
SQLAlchemy startup schema mechanism in an authorized writable environment,
with RLS enabled and direct anon/authenticated grants revoked on PostgreSQL.
No settings row means no paid calls, regardless of legacy feature env vars.

## Operational safety
- The only automatic paid requests are source-text summarization and concise
  source-grounded rollup. The text cannot flag alleged violations or assign
  enforcement cases.
- The worker reserves a conservative estimate of model calls in the audit log
  **before** the chargeable calls. Failed attempts still consume budget.
- A PostgreSQL advisory transaction lock serializes the budget reservation
  between application instances.
- The worker processes at most one candidate per scan cycle.
- The backend refuses scopes over 1,500 eligible saved posts rather than silently
  sampling a subset and calling it complete.
- Existing cached AI results from previous source windows remain available
  until a successfully generated replacement is saved; report timestamp and
  processed-post count identify the snapshot's limits.
- If quota, model configuration, or source data is insufficient, no fabricated
  summary or priority card is generated.

## QA
- `backend/tests/test_candidate_intelligence_auto.py`: defaults, budget,
  evidence fingerprint, scope protection, no-charge status and changed-source
  refresh.
- `frontend/e2e/dev1-candidate-intelligence.spec.js`: bilingual automatically
  saved briefing without issuing any paid generate call.

## Demo preparation
Run an approved writable Dev1 environment with the positive daily call budget
and provider API key. The background worker will generate a 30-day snapshot for
active candidates as quota allows. Check that the displayed report carries
real source citations, post count and generated timestamp before presentation.
The frontend must never substitute placeholder candidate briefings.
