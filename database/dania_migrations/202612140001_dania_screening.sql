-- DANIA Dev3 only; apply to the isolated DANIA database before deployment.
BEGIN;
CREATE TABLE IF NOT EXISTS public.dania_knowledge_screening (
 version_id varchar(36) PRIMARY KEY REFERENCES public.dania_knowledge_versions(id) ON DELETE RESTRICT,
 content_sha256 varchar(64) NOT NULL,
 status varchar(24) NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED','RUNNING','RELEVANT','UNCERTAIN','IRRELEVANT','INCOMPLETE','BLOCKED','ERROR')),
 assessment jsonb NOT NULL DEFAULT '{}'::jsonb,
 attempts integer NOT NULL DEFAULT 0,
 claim_token varchar(36), lease_until timestamptz,
 next_attempt_at timestamptz NOT NULL DEFAULT now(),
 human_decision jsonb, updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_dania_screening_queue ON public.dania_knowledge_screening(status,next_attempt_at);
ALTER TABLE public.dania_knowledge_screening ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.dania_knowledge_screening FROM PUBLIC,anon,authenticated,service_role;
INSERT INTO public.dania_knowledge_screening(version_id,content_sha256)
 SELECT id,content_sha256 FROM public.dania_knowledge_versions
 WHERE review_status='PENDING_REVIEW' OR (review_status='APPROVED' AND reviewed_by IS NULL)
 ON CONFLICT (version_id) DO NOTHING;
COMMIT;
