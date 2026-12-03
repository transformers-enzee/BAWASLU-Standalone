-- App-owned, independent DANIA database only. Run after 202612030003.
-- Reuse the existing original-file column for every supported format.
-- Private bucket compatibility is retained; no records are moved or rewritten.
BEGIN;
ALTER TABLE public.dania_knowledge_versions
 DROP CONSTRAINT dania_knowledge_original_location;
ALTER TABLE public.dania_knowledge_versions
 ADD CONSTRAINT dania_knowledge_original_location_v2 CHECK (
   (storage_path IS NULL AND content_bytes IS NOT NULL AND file_size_bytes=octet_length(content_bytes))
   OR (storage_path IS NOT NULL AND content_bytes IS NULL AND storage_path=('versions/'||document_id||'/'||id||'.'||lower(file_format)))
 );
COMMIT;
