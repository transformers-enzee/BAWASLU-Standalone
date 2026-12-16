-- DANIA-only additive compatibility update. Apply only to the independent DANIA DB.
-- Preserve actual zero extraction counts for validated PDFs instead of fake text.
BEGIN;
ALTER TABLE public.dania_knowledge_versions
 DROP CONSTRAINT IF EXISTS dania_knowledge_versions_readable_pages_check,
 DROP CONSTRAINT IF EXISTS dania_knowledge_versions_extracted_chars_check,
 DROP CONSTRAINT IF EXISTS dania_knowledge_zero_extraction;
ALTER TABLE public.dania_knowledge_versions
 ADD CONSTRAINT dania_knowledge_zero_extraction
 CHECK (readable_pages BETWEEN 0 AND pages AND extracted_chars BETWEEN 0 AND 160000
   AND ((readable_pages=0 AND extracted_chars=0) OR (readable_pages>0 AND extracted_chars>0))
   AND (file_format='PDF' OR readable_pages>0));
COMMIT;
