-- Apply ONLY to the dedicated BAWASLU database, not GovIntel.
-- Required for BAWASLU_STARTUP_READ_ONLY deployments before manual AI generation.
-- No new environment variable is required with existing valid OpenAI configuration.
-- This additive migration does not touch sources,
-- assessments, existing review decisions or existing operational tables.
BEGIN;
CREATE TABLE IF NOT EXISTS public.electoral_briefing_cache (
    key varchar(80) PRIMARY KEY,
    signature varchar(64) NOT NULL DEFAULT '',
    payload_json text NOT NULL DEFAULT '',
    lease varchar(64) NOT NULL DEFAULT '',
    lease_until integer NOT NULL DEFAULT 0,
    budget_day varchar(10) NOT NULL DEFAULT '',
    attempts integer NOT NULL DEFAULT 0,
    retry_after integer NOT NULL DEFAULT 0
);
ALTER TABLE public.electoral_briefing_cache ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.electoral_briefing_cache FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON public.electoral_briefing_cache FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON public.electoral_briefing_cache FROM authenticated;
    END IF;
END
$$;
COMMIT;
-- Backend service connection must be authorized to read/write this table.
-- No client-side policies are created. No model requests are made by this SQL.
