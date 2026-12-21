-- DANIA Dev3 isolated database only. No historical row is rewritten or deleted.
BEGIN;
ALTER TABLE public.dania_knowledge_documents ALTER COLUMN document_type TYPE varchar(40);
ALTER TABLE public.dania_knowledge_documents DROP CONSTRAINT IF EXISTS dania_knowledge_documents_document_type_check;
ALTER TABLE public.dania_knowledge_documents ADD CONSTRAINT dania_knowledge_documents_document_type_check
 CHECK (document_type IN ('LEGAL','SOP','ELECTION_PROCEDURES','ENFORCEMENT','DISPUTE_RESOLUTION','INTERNAL_POLICIES','TECHNICAL_OPERATIONAL','REPORTS_DOCUMENTATION','PREVENTION_PARTICIPATORY','PUBLIC_RELATIONS','INSTITUTIONAL_COOPERATION','HR_TRAINING','ELECTORAL_DATA_RESEARCH','ARCHIVES_RECORDS','POLICY','GUIDANCE','REPORT','CASE_ENFORCEMENT','ADMIN_FORMS','TRAINING','CORRESPONDENCE','STRATEGY','REGULATION','REPORT_TEMPLATE','OTHER'));
ALTER TABLE IF EXISTS public.dania_knowledge_intake ALTER COLUMN document_type TYPE varchar(40);
COMMIT;
