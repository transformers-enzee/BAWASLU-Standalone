-- PROPOSAL ONLY. Do not apply to shared infrastructure without explicit approval.
-- No frontend, Data API or service-role access. No automatic startup migration.
CREATE SCHEMA dev1_document_qa;
REVOKE ALL ON SCHEMA dev1_document_qa FROM PUBLIC, anon, authenticated, service_role;
CREATE TABLE dev1_document_qa.attempts (
    id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{32}$'),
    utc_day date NOT NULL,
    request_digest text NOT NULL CHECK (request_digest ~ '^[0-9a-f]{64}$'),
    dataset_digest text NOT NULL CHECK (dataset_digest ~ '^[0-9a-f]{64}$'),
    model text NOT NULL CHECK (model IN ('gpt-4o-mini','gpt-4o-mini-2024-07-18')),
    split text NOT NULL CHECK (split IN ('refine','validation')),
    status text NOT NULL CHECK (status IN ('RESERVED','COMPLETED','FAILED_OR_UNCERTAIN')),
    input_tokens integer CHECK (input_tokens BETWEEN 0 AND 100000000),
    output_tokens integer CHECK (output_tokens BETWEEN 0 AND 100000000),
    response_digest text CHECK (response_digest ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    CHECK ((status='RESERVED')=(finished_at IS NULL)),
    CHECK ((status='COMPLETED')=(response_digest IS NOT NULL))
);
ALTER TABLE dev1_document_qa.attempts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE dev1_document_qa.attempts FROM PUBLIC, anon, authenticated, service_role;
-- Deliberately no runtime grants or RLS policies until the authorized backend
-- role and direct connection configuration are reviewed.
