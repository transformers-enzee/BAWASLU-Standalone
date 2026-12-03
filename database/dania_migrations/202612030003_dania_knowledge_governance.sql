-- DANIA independent governance only; apply after 202612030002.
BEGIN;
ALTER TABLE public.dania_knowledge_versions
 ADD COLUMN uploaded_by integer REFERENCES public.users(id) ON DELETE RESTRICT,
 ADD COLUMN classification varchar(20) NOT NULL DEFAULT 'INTERNAL' CHECK (classification IN ('PUBLIC_REFERENCE','INTERNAL','RESTRICTED')),
 ADD COLUMN reviewed_by integer REFERENCES public.users(id) ON DELETE RESTRICT,
 ADD COLUMN reviewed_at timestamptz,
 ADD COLUMN review_note varchar(1000) NOT NULL DEFAULT '';
UPDATE public.dania_knowledge_versions v SET uploaded_by=d.uploaded_by FROM public.dania_knowledge_documents d WHERE d.id=v.document_id;
ALTER TABLE public.dania_knowledge_versions ALTER COLUMN uploaded_by SET NOT NULL;
ALTER TABLE public.dania_knowledge_versions
 ADD CONSTRAINT dania_knowledge_review_provenance CHECK (
 review_status NOT IN ('APPROVED','SUPERSEDED') OR (reviewed_by IS NOT NULL AND reviewed_by<>uploaded_by AND reviewed_at IS NOT NULL AND authority_rank IS NOT NULL)),
 ADD CONSTRAINT dania_knowledge_ai_consent CHECK (
 NOT ai_processing_allowed OR (review_status IN ('APPROVED','SUPERSEDED') AND classification<>'RESTRICTED'));
CREATE UNIQUE INDEX ix_dania_k_one_approved ON public.dania_knowledge_versions(document_id) WHERE review_status='APPROVED';
ALTER TABLE public.dania_knowledge_audit_events ADD COLUMN note varchar(1000) NOT NULL DEFAULT '';
COMMIT;
