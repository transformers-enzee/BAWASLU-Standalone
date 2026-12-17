-- DANIA Dev3 only. Apply to verified independent DANIA database after approval.
-- No startup DDL and no change to AI-5 tables or existing KD approval.
BEGIN;
CREATE TABLE IF NOT EXISTS public.dania_knowledge_deletion_events (
 document_id varchar(36) PRIMARY KEY,
 actor_user_id integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
 deleted_at timestamptz NOT NULL DEFAULT now(),
 version_ids jsonb NOT NULL,
 prior_audit jsonb NOT NULL DEFAULT '[]'::jsonb,
 prior_assignments jsonb NOT NULL DEFAULT '[]'::jsonb,
 pending_storage_paths jsonb NOT NULL DEFAULT '[]'::jsonb,
 storage_cleaned_at timestamptz
);
CREATE INDEX IF NOT EXISTS ix_dania_deletion_actor ON public.dania_knowledge_deletion_events(actor_user_id,deleted_at DESC);
ALTER TABLE public.dania_knowledge_deletion_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.dania_knowledge_deletion_events FROM PUBLIC,anon,authenticated,service_role;
COMMIT;
