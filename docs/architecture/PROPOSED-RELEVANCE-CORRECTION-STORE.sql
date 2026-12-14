-- PROPOSAL ONLY: Dev2 owns migration and authorized human writes.
-- No automatic DDL, shared Supabase application, or client access.
-- Correction scope is independent of assessment actor and revision.
-- Dev2 must validate source and scope, current advisory receipt, authorization,
-- acquire a transaction-scoped stream lock, re-read expected revision, and
-- insert an immutable event. Restrict UPDATE/DELETE through database privileges.
CREATE TABLE proposed_relevance_correction_events (
  scope_kind VARCHAR(32) NOT NULL CHECK (scope_kind IN ('PROJECT','WATCHLIST_OWN','WATCHLIST_RELATED')),
  scope_id VARCHAR(32) NOT NULL,
  source_id VARCHAR(32) NOT NULL,
  revision INTEGER NOT NULL CHECK (revision > 0),
  actor_id VARCHAR(32) NOT NULL,
  ai_run_id VARCHAR(64) NOT NULL REFERENCES dev1_v13_assessment_runs(run_id),
  action VARCHAR(32) NOT NULL CHECK (action IN ('MARK_RELEVANT','MARK_IRRELEVANT','RESTORE_AI')),
  prior_override VARCHAR(32) CHECK (prior_override IN ('RELEVANT','IRRELEVANT')),
  override_label VARCHAR(32) CHECK (override_label IN ('RELEVANT','IRRELEVANT')),
  reason TEXT NOT NULL CHECK (length(reason) BETWEEN 10 AND 1500),
  created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (scope_kind,scope_id,source_id,revision),
  CHECK ((action='MARK_RELEVANT' AND override_label IS NOT NULL AND override_label='RELEVANT')
      OR (action='MARK_IRRELEVANT' AND override_label IS NOT NULL AND override_label='IRRELEVANT')
      OR (action='RESTORE_AI' AND override_label IS NULL AND prior_override IS NOT NULL))
);
