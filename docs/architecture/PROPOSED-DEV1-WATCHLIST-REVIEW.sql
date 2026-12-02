-- PROPOSAL ONLY: separately provision in an isolated test store after coordination.
-- Never apply on startup. No client direct access. Requires reviewed permissions,
-- FK types, retention, and migration ownership before any shared deployment.
CREATE TABLE dev1_watchlist_policy_revisions (
    watchlist_id INTEGER NOT NULL REFERENCES watchlist_items(id),
    revision INTEGER NOT NULL CHECK (revision > 0),
    scope_snapshot TEXT NOT NULL,
    actor_id VARCHAR(128) NOT NULL,
    policy_json TEXT NOT NULL,
    created_at VARCHAR(40) NOT NULL,
    PRIMARY KEY (watchlist_id,revision)
);
CREATE TABLE dev1_watchlist_alias_decisions (
    run_id VARCHAR(64) NOT NULL REFERENCES dev1_v13_assessment_runs(run_id),
    alias_key VARCHAR(255) NOT NULL,
    watchlist_id INTEGER NOT NULL REFERENCES watchlist_items(id),
    actor_id VARCHAR(128) NOT NULL,
    decision VARCHAR(16) NOT NULL CHECK (decision IN ('APPROVE','REJECT')),
    source_id VARCHAR(100) NOT NULL,
    evidence_json TEXT NOT NULL,
    created_at VARCHAR(40) NOT NULL,
    PRIMARY KEY (run_id,alias_key)
);
