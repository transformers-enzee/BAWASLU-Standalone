-- Additive, app-owned migration. Independent DANIA database only.
-- Run after 202612030001; back up and verify target project first.
-- No storage system tables, shared tables or AI5 objects are modified.
BEGIN;
ALTER TABLE public.dania_knowledge_versions
 ADD COLUMN file_format varchar(8) NOT NULL DEFAULT 'PDF' CHECK (file_format IN ('PDF','DOCX','XLSX','CSV')),
 ADD COLUMN storage_path text,
 ADD COLUMN file_size_bytes integer CHECK (file_size_bytes BETWEEN 1 AND 5242880),
 ALTER COLUMN content_bytes DROP NOT NULL;
UPDATE public.dania_knowledge_versions SET file_size_bytes=octet_length(content_bytes);
ALTER TABLE public.dania_knowledge_versions ALTER COLUMN file_size_bytes SET NOT NULL;
ALTER TABLE public.dania_knowledge_versions ADD CONSTRAINT dania_knowledge_original_location
 CHECK ((storage_path IS NULL AND content_bytes IS NOT NULL AND file_format='PDF' AND file_size_bytes=octet_length(content_bytes))
 OR (storage_path IS NOT NULL AND content_bytes IS NULL AND storage_path=('versions/'||document_id||'/'||id||'.'||lower(file_format))));
CREATE UNIQUE INDEX ix_dania_k_storage_path ON public.dania_knowledge_versions(storage_path) WHERE storage_path IS NOT NULL;
ALTER TABLE public.dania_knowledge_chunks ADD COLUMN locator_kind varchar(16) NOT NULL DEFAULT 'PDF_PAGE'
 CHECK (locator_kind IN ('PDF_PAGE','WORD_SECTION','SHEET_RANGE','CSV_ROW'));
COMMIT;
