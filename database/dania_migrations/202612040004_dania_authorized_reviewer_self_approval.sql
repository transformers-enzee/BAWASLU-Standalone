-- DANIA only. Explicit policy amendment: an authorized human reviewer may
-- approve their own eligible upload via the dedicated reviewer session.
-- Apply after verified target, backup and institutional authorization.
-- Compatible with the original governance schema and optional 191.5/191.8.
BEGIN;
DO $policy$
DECLARE
 old_rule text;
 self_rule text;
 has_method boolean;
 marker constant text := 'Authorized reviewer self-approval via dedicated DANIA login.';
BEGIN
 SELECT pg_get_expr(conbin,conrelid) INTO old_rule FROM pg_constraint
 WHERE conrelid='public.dania_knowledge_versions'::regclass
 AND conname='dania_knowledge_review_provenance' AND convalidated;
 IF old_rule IS NULL THEN RAISE EXCEPTION 'Expected existing DANIA governance constraint'; END IF;
 IF strpos(old_rule,marker)>0 THEN RETURN; END IF;
 SELECT EXISTS (SELECT 1 FROM information_schema.columns
 WHERE table_schema='public' AND table_name='dania_knowledge_versions'
 AND column_name='approval_method') INTO has_method;
 self_rule := format(
  '(review_status IN (''APPROVED'',''SUPERSEDED'') AND reviewed_by IS NOT NULL AND reviewed_by=uploaded_by AND reviewed_at IS NOT NULL AND authority_rank IS NOT NULL AND classification<>''RESTRICTED'' AND review_note=%L%s)',
  marker, CASE WHEN has_method THEN ' AND approval_method IS NOT DISTINCT FROM ''HUMAN''' ELSE '' END);
 -- Preserve every existing provenance branch; add only the audited human case.
 EXECUTE 'ALTER TABLE public.dania_knowledge_versions DROP CONSTRAINT dania_knowledge_review_provenance';
 EXECUTE 'ALTER TABLE public.dania_knowledge_versions ADD CONSTRAINT dania_knowledge_review_provenance CHECK (('||old_rule||') OR '||self_rule||')';
END $policy$;
COMMIT;
