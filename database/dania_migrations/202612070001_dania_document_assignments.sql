-- DANIA V2.1 Stage 01: version-scoped distribution records.
-- Apply manually only to verified independent DANIA database after approval.
-- No existing shared tables, authentication, storage or rows are modified.
BEGIN;
CREATE TABLE public.dania_knowledge_assignments (
 id varchar(36) PRIMARY KEY,
 version_id varchar(36) NOT NULL REFERENCES public.dania_knowledge_versions(id) ON DELETE RESTRICT,
 audience_kind varchar(16) NOT NULL CHECK (audience_kind IN ('USER','REGION','ALL_USERS')),
 recipient_user_id integer REFERENCES public.users(id) ON DELETE RESTRICT,
 region_province_code varchar(32) NOT NULL DEFAULT '',
 region_regency_code varchar(32) NOT NULL DEFAULT '',
 granted_by integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
 grant_reason varchar(1000) NOT NULL CHECK (length(btrim(grant_reason))>0),
 granted_at timestamptz NOT NULL DEFAULT now(),
 revoked_at timestamptz,
 revoked_by integer REFERENCES public.users(id) ON DELETE RESTRICT,
 revoke_reason varchar(1000),
 CHECK (
  (audience_kind='USER' AND recipient_user_id IS NOT NULL AND region_province_code='' AND region_regency_code='')
  OR (audience_kind='REGION' AND recipient_user_id IS NULL AND region_province_code<>'')
  OR (audience_kind='ALL_USERS' AND recipient_user_id IS NULL AND region_province_code='' AND region_regency_code='')
 ),
 CHECK ((revoked_at IS NULL AND revoked_by IS NULL AND revoke_reason IS NULL)
  OR (revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoke_reason IS NOT NULL AND length(btrim(revoke_reason))>0 AND revoked_at>=granted_at))
);
CREATE UNIQUE INDEX ix_dania_assignments_active_unique ON public.dania_knowledge_assignments
 (version_id,audience_kind,COALESCE(recipient_user_id,0),region_province_code,region_regency_code)
 WHERE revoked_at IS NULL;
CREATE INDEX ix_dania_assignments_version ON public.dania_knowledge_assignments(version_id,revoked_at);
ALTER TABLE public.dania_knowledge_assignments ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.dania_knowledge_assignments FROM PUBLIC,anon,authenticated,service_role;
COMMIT;
