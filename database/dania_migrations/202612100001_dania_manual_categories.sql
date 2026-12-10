-- DANIA KD only. Existing records and legacy type values are retained.
BEGIN;
ALTER TABLE public.dania_knowledge_documents DROP CONSTRAINT IF EXISTS dania_knowledge_documents_document_type_check;
ALTER TABLE public.dania_knowledge_documents ADD CONSTRAINT dania_knowledge_documents_document_type_check
 CHECK (document_type IN ('LEGAL','POLICY','SOP','GUIDANCE','REPORT','CASE_ENFORCEMENT','ADMIN_FORMS','TRAINING','CORRESPONDENCE','STRATEGY','REGULATION','REPORT_TEMPLATE','OTHER'));
COMMIT;
