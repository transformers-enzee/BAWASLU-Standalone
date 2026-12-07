-- Independent DANIA database only, after 202612070001 and verified backup.
BEGIN;
CREATE TABLE public.dania_knowledge_departments (
 id varchar(36) PRIMARY KEY,
 code varchar(64) NOT NULL UNIQUE CHECK (length(btrim(code))>0),
 name varchar(200) NOT NULL CHECK (length(btrim(name))>0),
 created_by integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
 creation_reason varchar(1000) NOT NULL CHECK (length(btrim(creation_reason))>0),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE public.dania_knowledge_department_memberships (
 id varchar(36) PRIMARY KEY,
 department_id varchar(36) NOT NULL REFERENCES public.dania_knowledge_departments(id) ON DELETE RESTRICT,
 user_id integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
 granted_by integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
 grant_reason varchar(1000) NOT NULL CHECK (length(btrim(grant_reason))>0),
 granted_at timestamptz NOT NULL DEFAULT now(),
 revoked_at timestamptz,
 revoked_by integer REFERENCES public.users(id) ON DELETE RESTRICT,
 revoke_reason varchar(1000),
 CHECK ((revoked_at IS NULL AND revoked_by IS NULL AND revoke_reason IS NULL)
  OR (revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoke_reason IS NOT NULL AND length(btrim(revoke_reason))>0 AND revoked_at>=granted_at))
);
CREATE UNIQUE INDEX ix_dania_dept_membership_active ON public.dania_knowledge_department_memberships(department_id,user_id) WHERE revoked_at IS NULL;
ALTER TABLE public.dania_knowledge_departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dania_knowledge_department_memberships ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.dania_knowledge_departments,public.dania_knowledge_department_memberships FROM PUBLIC,anon,authenticated,service_role;
ALTER TABLE public.dania_knowledge_assignments ADD COLUMN department_id varchar(36) REFERENCES public.dania_knowledge_departments(id) ON DELETE RESTRICT;
DO $constraints$
DECLARE item record; n integer := 0;
BEGIN
 FOR item IN SELECT conname FROM pg_constraint WHERE conrelid='public.dania_knowledge_assignments'::regclass AND contype='c' AND strpos(pg_get_constraintdef(oid),'audience_kind')>0 LOOP
  EXECUTE format('ALTER TABLE public.dania_knowledge_assignments DROP CONSTRAINT %I',item.conname);
  n:=n+1;
 END LOOP;
 IF n<>2 THEN RAISE EXCEPTION 'Unexpected DANIA assignment constraints'; END IF;
END $constraints$;
ALTER TABLE public.dania_knowledge_assignments ADD CONSTRAINT dania_assignment_kind_v2 CHECK (audience_kind IN ('USER','REGION','DEPARTMENT','ALL_USERS'));
ALTER TABLE public.dania_knowledge_assignments ADD CONSTRAINT dania_assignment_selector_v2 CHECK (
 (audience_kind='USER' AND recipient_user_id IS NOT NULL AND region_province_code='' AND region_regency_code='' AND department_id IS NULL)
 OR (audience_kind='REGION' AND recipient_user_id IS NULL AND region_province_code<>'' AND department_id IS NULL)
 OR (audience_kind='ALL_USERS' AND recipient_user_id IS NULL AND region_province_code='' AND region_regency_code='' AND department_id IS NULL)
 OR (audience_kind='DEPARTMENT' AND department_id IS NOT NULL AND recipient_user_id IS NULL AND region_province_code='' AND region_regency_code='')
);
DROP INDEX public.ix_dania_assignments_active_unique;
CREATE UNIQUE INDEX ix_dania_assignments_active_unique ON public.dania_knowledge_assignments
(version_id,audience_kind,COALESCE(recipient_user_id,0),region_province_code,region_regency_code,COALESCE(department_id,''))
WHERE revoked_at IS NULL;
COMMIT;
