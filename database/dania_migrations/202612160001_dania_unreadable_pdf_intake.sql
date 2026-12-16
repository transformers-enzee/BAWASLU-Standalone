-- DANIA-only compatibility update. Apply only to the independent DANIA DB.
-- Preserve actual zero extraction counts for validated PDFs instead of fake text.
BEGIN;
-- PostgreSQL names the original cross-column readable_pages/pages CHECK
-- dania_knowledge_versions_check, not necessarily ..._readable_pages_check.
-- Identify it by the exact referenced columns, preserving unrelated CHECKs
-- (including effective/expiry date and format constraints).
DO $$
DECLARE
  old_check record;
  expected_columns smallint[];
BEGIN
  SELECT array_agg(attnum ORDER BY attnum) INTO expected_columns
    FROM pg_attribute
    WHERE attrelid='public.dania_knowledge_versions'::regclass
      AND attname IN ('readable_pages','pages') AND NOT attisdropped;
  FOR old_check IN
    SELECT conname FROM pg_constraint
      WHERE conrelid='public.dania_knowledge_versions'::regclass
        AND contype='c'
        AND conkey @> expected_columns AND conkey <@ expected_columns
  LOOP
    EXECUTE format('ALTER TABLE public.dania_knowledge_versions DROP CONSTRAINT %I',old_check.conname);
  END LOOP;
END $$;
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
