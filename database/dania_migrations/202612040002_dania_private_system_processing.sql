-- DANIA application-owned migration; replaces the optional 191.5 provenance migration.
-- Requires base migrations 001-004, not 005. Run on verified isolated DANIA only, after backup.
BEGIN;
ALTER TABLE public.dania_knowledge_versions
 ADD COLUMN IF NOT EXISTS approval_method varchar(16),
 ADD COLUMN IF NOT EXISTS processed_at timestamptz,
 ADD COLUMN IF NOT EXISTS validation_results jsonb NOT NULL DEFAULT '{}'::jsonb;
UPDATE public.dania_knowledge_versions SET approval_method='HUMAN',processed_at=reviewed_at
 WHERE approval_method IS NULL AND reviewed_by IS NOT NULL AND review_status IN ('APPROVED','SUPERSEDED','WITHDRAWN');
ALTER TABLE public.dania_knowledge_versions DROP CONSTRAINT IF EXISTS dania_knowledge_versions_approval_method_check;
ALTER TABLE public.dania_knowledge_versions ADD CONSTRAINT dania_knowledge_versions_approval_method_check
 CHECK (approval_method IN ('HUMAN','AUTO_QA','SYSTEM_AUTO'));
ALTER TABLE public.dania_knowledge_chunks ADD COLUMN IF NOT EXISTS embedding real[];
ALTER TABLE public.dania_knowledge_chunks DROP CONSTRAINT IF EXISTS dania_knowledge_system_embedding_size;
ALTER TABLE public.dania_knowledge_chunks ADD CONSTRAINT dania_knowledge_system_embedding_size
 CHECK (embedding IS NULL OR (array_ndims(embedding)=1 AND cardinality(embedding)=128 AND array_position(embedding,NULL) IS NULL));
ALTER TABLE public.dania_knowledge_versions DROP CONSTRAINT dania_knowledge_review_provenance;
ALTER TABLE public.dania_knowledge_versions ADD CONSTRAINT dania_knowledge_review_provenance CHECK (
 review_status NOT IN ('APPROVED','SUPERSEDED') OR (
  (approval_method IS NOT DISTINCT FROM 'HUMAN' AND reviewed_by IS NOT NULL AND reviewed_by<>uploaded_by AND reviewed_at IS NOT NULL AND authority_rank IS NOT NULL)
  OR (approval_method IS NOT DISTINCT FROM 'AUTO_QA' AND reviewed_by IS NULL AND reviewed_at IS NULL AND processed_at IS NOT NULL AND authority_rank IS NOT NULL
      AND classification<>'RESTRICTED' AND validation_results->>'policy' IS NOT DISTINCT FROM 'DANIA-QA-SYNTHETIC-V1'
      AND validation_results->>'fixture_hash' IS NOT DISTINCT FROM 'PASS' AND validation_results->>'storage_and_index' IS NOT DISTINCT FROM 'PASS')
  OR (approval_method IS NOT DISTINCT FROM 'SYSTEM_AUTO' AND reviewed_by IS NULL AND reviewed_at IS NULL AND processed_at IS NOT NULL AND authority_rank IS NULL
      AND classification<>'RESTRICTED' AND coalesce(validation_results->>'policy','')<>''
      AND validation_results->>'embedding_algorithm' IS NOT DISTINCT FROM 'LOCAL_HASHED_LEXICAL_V1'
      AND validation_results->>'file_integrity' IS NOT DISTINCT FROM 'PASS'
      AND validation_results->>'readability' IS NOT DISTINCT FROM 'PASS'
      AND validation_results->>'storage_and_index' IS NOT DISTINCT FROM 'PASS')
  OR (approval_method IS NOT DISTINCT FROM 'HUMAN' AND reviewed_by IS NOT NULL AND reviewed_by=uploaded_by
      AND reviewed_at IS NOT NULL AND authority_rank IS NOT NULL AND classification<>'RESTRICTED'
      AND review_note='Authorized reviewer self-approval via dedicated DANIA login.')
 ));
-- No direct browser/Data API access, including the new embedding column.
REVOKE ALL ON TABLE public.dania_knowledge_documents,public.dania_knowledge_versions,public.dania_knowledge_chunks,public.dania_knowledge_audit_events FROM PUBLIC,anon,authenticated,service_role;
COMMIT;
