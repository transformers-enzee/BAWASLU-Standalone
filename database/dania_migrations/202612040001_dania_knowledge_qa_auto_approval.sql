-- Application-owned DANIA QA migration only; apply manually after backup and verified target.
-- Not a Supabase CLI migration. Do not apply to AI5/shared production.
BEGIN;
ALTER TABLE public.dania_knowledge_versions
 ADD COLUMN approval_method varchar(16) CHECK (approval_method IN ('HUMAN','AUTO_QA')),
 ADD COLUMN processed_at timestamptz,
 ADD COLUMN validation_results jsonb NOT NULL DEFAULT '{}'::jsonb;
UPDATE public.dania_knowledge_versions
 SET approval_method='HUMAN',processed_at=reviewed_at
 WHERE reviewed_by IS NOT NULL AND review_status IN ('APPROVED','SUPERSEDED','WITHDRAWN');
ALTER TABLE public.dania_knowledge_versions DROP CONSTRAINT dania_knowledge_review_provenance;
ALTER TABLE public.dania_knowledge_versions ADD CONSTRAINT dania_knowledge_review_provenance CHECK (
 review_status NOT IN ('APPROVED','SUPERSEDED') OR
 (authority_rank IS NOT NULL AND (
   (approval_method IS NOT DISTINCT FROM 'HUMAN' AND reviewed_by IS NOT NULL AND reviewed_by<>uploaded_by AND reviewed_at IS NOT NULL)
   OR
   (approval_method IS NOT DISTINCT FROM 'AUTO_QA' AND reviewed_by IS NULL AND reviewed_at IS NULL
    AND processed_at IS NOT NULL AND classification<>'RESTRICTED'
    AND validation_results->>'policy' IS NOT DISTINCT FROM 'DANIA-QA-SYNTHETIC-V1'
    AND validation_results->>'fixture_hash' IS NOT DISTINCT FROM 'PASS'
    AND validation_results->>'storage_and_index' IS NOT DISTINCT FROM 'PASS')
 )));
COMMIT;
