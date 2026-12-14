-- PROPOSAL ONLY. Not a migration. Do not apply without Dev1/Dev2 DBA approval.
-- Private draft review snapshot storage; no API exposure, no active registry publication.
BEGIN;
CREATE SCHEMA dev1_reference_review;
REVOKE ALL ON SCHEMA dev1_reference_review FROM PUBLIC, anon, authenticated, service_role;
CREATE TABLE dev1_reference_review.dev1_reference_review_snapshots (
  version varchar(64) PRIMARY KEY,
  status varchar(32) NOT NULL CHECK (status = 'DRAFT_NOT_APPROVED'),
  digest varchar(64) NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
  payload text NOT NULL
);
ALTER TABLE dev1_reference_review.dev1_reference_review_snapshots ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE dev1_reference_review.dev1_reference_review_snapshots
FROM PUBLIC, anon, authenticated, service_role;
-- No runtime role grant, RLS policy, API schema exposure, or seed execution in this proposal.
-- Future least-privilege server-only role must be separately reviewed.
COMMIT;
