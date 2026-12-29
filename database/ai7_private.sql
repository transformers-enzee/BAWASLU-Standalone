-- Apply separately as the authorized table owner on the intended server.
BEGIN;
CREATE TABLE IF NOT EXISTS public.ai7_entries (
 owner integer NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
 chat varchar(36) NOT NULL,
 id varchar(36) NOT NULL,
 scope text NOT NULL,
 kind varchar(12) NOT NULL CHECK (kind IN ('turn','file')),
 title varchar(160) NOT NULL,
 created varchar(40) NOT NULL,
 data text NOT NULL,
 PRIMARY KEY (owner,chat,id)
);
CREATE INDEX IF NOT EXISTS ai7_owner_recent ON public.ai7_entries(owner,chat,kind,created DESC);
ALTER TABLE public.ai7_entries ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.ai7_entries FROM PUBLIC;
DO $$
DECLARE r text;
BEGIN
 FOREACH r IN ARRAY ARRAY['anon','authenticated','service_role'] LOOP
  IF EXISTS (SELECT FROM pg_roles WHERE rolname=r) THEN
   EXECUTE format('REVOKE ALL ON TABLE public.ai7_entries FROM %I', r);
  END IF;
 END LOOP;
END $$;
COMMIT;
