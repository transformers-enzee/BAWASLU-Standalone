-- PROPOSAL ONLY. Do not apply to shared Supabase or run automatically on startup.
-- Names, permissions, retention and migration owner require Developer 2/3 agreement.
-- No app client role should get direct access to raw evidence assessment snapshots.
CREATE TABLE dev1_v13_assessment_runs (
    run_id VARCHAR(64) PRIMARY KEY,
    scope_id VARCHAR(200) NOT NULL,
    source_id VARCHAR(100) NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    previous_run_id VARCHAR(64),
    input_key VARCHAR(64) NOT NULL,
    state VARCHAR(32) NOT NULL CHECK (state IN ('CLAIMED','COMPLETE','HELD')),
    result_json TEXT,
    created_at VARCHAR(40) NOT NULL,
    completed_at VARCHAR(40),
    UNIQUE (scope_id, source_id, revision),
    FOREIGN KEY (previous_run_id) REFERENCES dev1_v13_assessment_runs(run_id)
);
CREATE TABLE dev1_v13_incident_edges (
    scope_id VARCHAR(200) NOT NULL,
    left_run_id VARCHAR(64) NOT NULL REFERENCES dev1_v13_assessment_runs(run_id),
    right_run_id VARCHAR(64) NOT NULL REFERENCES dev1_v13_assessment_runs(run_id),
    proposal_json TEXT NOT NULL,
    created_at VARCHAR(40) NOT NULL,
    PRIMARY KEY (scope_id,left_run_id,right_run_id),
    CHECK (left_run_id < right_run_id)
);
