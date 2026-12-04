-- DANIA app-owned additive update, verified independent database only.
-- Compatible with base 001-004 and optional 191.5/191.8 updates.
BEGIN;
CREATE TABLE IF NOT EXISTS public.dania_knowledge_intake (
 id varchar(36) PRIMARY KEY,
 uploaded_by integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
 filename varchar(220) NOT NULL,
 title varchar(240) NOT NULL,
 document_type varchar(24) NOT NULL,
 classification varchar(20) NOT NULL,
 scope varchar(16) NOT NULL,
 issuer varchar(220) NOT NULL,
 document_number varchar(120) NOT NULL,
 content_sha256 varchar(64) NOT NULL,
 original_bytes bytea,
 status varchar(24) NOT NULL CHECK (status IN ('PROCESSING','PROCESSING_FAILED','LINKED')),
 failure_reason varchar(240) NOT NULL DEFAULT '',
 version_id varchar(36) UNIQUE REFERENCES public.dania_knowledge_versions(id) ON DELETE RESTRICT,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 CHECK (original_bytes IS NULL OR octet_length(original_bytes) BETWEEN 1 AND 5242880),
 CHECK ((status='LINKED' AND version_id IS NOT NULL AND original_bytes IS NULL) OR
        (status<>'LINKED' AND version_id IS NULL AND original_bytes IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS ix_dania_intake_status ON public.dania_knowledge_intake(status,created_at DESC);
ALTER TABLE public.dania_knowledge_intake ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.dania_knowledge_intake FROM PUBLIC,anon,authenticated,service_role;
ALTER TABLE public.dania_knowledge_chunks ADD COLUMN IF NOT EXISTS embedding real[];
DO $guard$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.dania_knowledge_chunks'::regclass AND conname='dania_knowledge_system_embedding_size') THEN
  ALTER TABLE public.dania_knowledge_chunks ADD CONSTRAINT dania_knowledge_system_embedding_size
   CHECK (embedding IS NULL OR (array_ndims(embedding)=1 AND cardinality(embedding)=128 AND array_position(embedding,NULL) IS NULL));
 END IF;
END $guard$;
COMMIT;
