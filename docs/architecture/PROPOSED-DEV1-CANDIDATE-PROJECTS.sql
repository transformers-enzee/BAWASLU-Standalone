-- PROPOSAL ONLY: coordinate approval and all shared writer versions before activation.
CREATE TABLE IF NOT EXISTS dev1_candidate_projects (
    campaign_id INTEGER PRIMARY KEY REFERENCES monitoring_campaigns(id),
    watchlist_id INTEGER NOT NULL REFERENCES watchlist_items(id),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    created_by VARCHAR(128) NOT NULL,
    created_at TEXT NOT NULL,
    retired_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_dev1_active_candidate_project ON dev1_candidate_projects(watchlist_id) WHERE retired_at IS NULL;
