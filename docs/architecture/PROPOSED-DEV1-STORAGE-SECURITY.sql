-- PROPOSAL ONLY: PostgreSQL server-only storage security; execute in the
-- same approved transaction as table creation. No direct Data API access.
-- The actual backend DB login role and its rights require separate review.
-- No global default privilege changes and no other tables are affected.
ALTER TABLE public.dev1_v13_assessment_runs ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.dev1_v13_assessment_runs FROM PUBLIC, anon, authenticated, service_role;
ALTER TABLE public.dev1_v13_incident_edges ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.dev1_v13_incident_edges FROM PUBLIC, anon, authenticated, service_role;
ALTER TABLE public.dev1_watchlist_policy_revisions ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.dev1_watchlist_policy_revisions FROM PUBLIC, anon, authenticated, service_role;
ALTER TABLE public.dev1_watchlist_alias_decisions ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.dev1_watchlist_alias_decisions FROM PUBLIC, anon, authenticated, service_role;
ALTER TABLE public.dev1_candidate_projects ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.dev1_candidate_projects FROM PUBLIC, anon, authenticated, service_role;
