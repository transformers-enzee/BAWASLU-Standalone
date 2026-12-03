-- Dev3 only. Apply manually in the verified independent DANIA database.
-- Not a Supabase CLI-managed migration. No existing application tables are changed.
-- Do not run on AI5 or shared production. Back up first; do not rerun blindly.
BEGIN;
DO $guard$
BEGIN
  IF to_regclass('public.users') IS NULL OR to_regclass('public.access_grants') IS NULL
     OR to_regclass('public.dania_saved_chats') IS NULL THEN
    RAISE EXCEPTION 'Expected initialized DANIA development database';
  END IF;
END $guard$;
CREATE TABLE public.dania_knowledge_documents (
  id varchar(36) PRIMARY KEY,
  title varchar(240) NOT NULL,
  document_type varchar(24) NOT NULL CHECK (document_type IN ('REGULATION','SOP','GUIDANCE','REPORT','REPORT_TEMPLATE','OTHER')),
  issuer varchar(220) NOT NULL,
  document_number varchar(120) NOT NULL DEFAULT '',
  scope varchar(16) NOT NULL CHECK (scope IN ('NATIONAL','PROVINCE','REGENCY_CITY')),
  province_code varchar(32) NOT NULL DEFAULT '',
  regency_city_code varchar(32) NOT NULL DEFAULT '',
  uploaded_by integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((scope='NATIONAL' AND province_code='' AND regency_city_code='') OR
         (scope='PROVINCE' AND province_code<>'' AND regency_city_code='') OR
         (scope='REGENCY_CITY' AND province_code<>'' AND regency_city_code<>''))
);
CREATE TABLE public.dania_knowledge_versions (
  id varchar(36) PRIMARY KEY,
  document_id varchar(36) NOT NULL REFERENCES public.dania_knowledge_documents(id) ON DELETE RESTRICT,
  version_label varchar(120) NOT NULL,
  filename varchar(220) NOT NULL,
  content_sha256 varchar(64) NOT NULL,
  content_bytes bytea NOT NULL CHECK (octet_length(content_bytes) BETWEEN 1 AND 5242880),
  pages integer NOT NULL CHECK (pages BETWEEN 1 AND 80),
  readable_pages integer NOT NULL CHECK (readable_pages BETWEEN 1 AND pages),
  extracted_chars integer NOT NULL CHECK (extracted_chars BETWEEN 1 AND 160000),
  review_status varchar(24) NOT NULL DEFAULT 'PENDING_REVIEW' CHECK (review_status IN ('PENDING_REVIEW','APPROVED','REJECTED','SUPERSEDED','WITHDRAWN')),
  ai_processing_allowed boolean NOT NULL DEFAULT false,
  authority_rank integer CHECK (authority_rank BETWEEN 1 AND 7),
  effective_date date,
  expires_on date,
  supersedes_version_id varchar(36) REFERENCES public.dania_knowledge_versions(id) ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(document_id,version_label),
  CHECK (expires_on IS NULL OR effective_date IS NULL OR expires_on>=effective_date)
);
CREATE TABLE public.dania_knowledge_chunks (
  id varchar(36) PRIMARY KEY,
  version_id varchar(36) NOT NULL REFERENCES public.dania_knowledge_versions(id) ON DELETE RESTRICT,
  page integer NOT NULL CHECK (page>=1),
  sequence integer NOT NULL CHECK (sequence>=1),
  section_label varchar(240) NOT NULL DEFAULT '',
  text_content text NOT NULL CHECK (char_length(text_content) BETWEEN 1 AND 1800),
  UNIQUE(version_id,page,sequence)
);
CREATE TABLE public.dania_knowledge_audit_events (
  id varchar(36) PRIMARY KEY,
  document_id varchar(36) NOT NULL REFERENCES public.dania_knowledge_documents(id) ON DELETE RESTRICT,
  version_id varchar(36) NOT NULL REFERENCES public.dania_knowledge_versions(id) ON DELETE RESTRICT,
  actor_user_id integer NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
  action varchar(40) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_dania_k_documents_scope ON public.dania_knowledge_documents(scope,province_code,regency_city_code);
CREATE INDEX ix_dania_k_documents_owner ON public.dania_knowledge_documents(uploaded_by,created_at DESC);
CREATE INDEX ix_dania_k_versions_hash ON public.dania_knowledge_versions(content_sha256);
CREATE INDEX ix_dania_k_chunks_fts ON public.dania_knowledge_chunks USING gin(to_tsvector('simple',text_content));
CREATE INDEX ix_dania_k_audit_document ON public.dania_knowledge_audit_events(document_id,created_at);
-- App bearer-session auth is not Supabase Auth. Do not grant direct Data API access.
ALTER TABLE public.dania_knowledge_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dania_knowledge_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dania_knowledge_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dania_knowledge_audit_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.dania_knowledge_documents,public.dania_knowledge_versions,public.dania_knowledge_chunks,public.dania_knowledge_audit_events FROM PUBLIC,anon,authenticated,service_role;
COMMIT;
