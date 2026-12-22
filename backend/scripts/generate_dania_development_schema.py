"""Generate SQL locally/offline; never connects to a live database.

For the isolated Dev3 Supabase project which has exactly the three manually
created auth tables. Preserves users, sessions and grants; no production rows.
SQLAlchemy model catalog plus the original private chat migrations. Optional
pgvector and migration-only objects are deliberately not provisioned here.
"""
import os
import sys
from pathlib import Path

# Refuse to read a real DSN, even accidentally.
os.environ["DATABASE_URL"]="sqlite:///:memory:"
os.environ["BAWASLU_STARTUP_READ_ONLY"]="1"

from sqlalchemy import create_mock_engine
from app import main  # noqa: F401 - registers application models, never runs lifespan
from app.dania import persistence as _dania_persistence  # noqa: F401 - register DANIA table metadata only; do not mount runtime routes
from app.db import Base

AUTH={"users","session_tokens","access_grants"}
CHATS={"ai5_saved_chats","ai5_shared_snapshots","dania_saved_chats","dania_shared_snapshots"}
# AI-6 is provisioned separately; DANIA's historical schema may not create it.
AI6_OWNED={"ai6_saved_chats"}
ROOT=Path(__file__).resolve().parents[2]


def generate():
    tables=list(Base.metadata.tables.values())
    names={t.name for t in tables}
    if not (AUTH|CHATS|AI6_OWNED)<=names or any(t.schema not in (None,"public") for t in tables):
        raise RuntimeError("Unexpected application metadata")
    out=["-- DANIA Dev3 only. Confirm the new Supabase project in the dashboard.",
         "-- Never run in original BAWASLU production. No application rows copied.",
         "BEGIN;", "SET LOCAL search_path TO public;",
         """DO $$
BEGIN
    IF (SELECT array_agg(tablename::text ORDER BY tablename::text)
        FROM pg_tables WHERE schemaname='public')
        IS DISTINCT FROM ARRAY['access_grants','session_tokens','users']::text[]
    THEN
        RAISE EXCEPTION 'Refused: expected only the three Dev3 auth tables';
    END IF;
    IF (SELECT count(*) FROM public.users) <> 1
       OR NOT EXISTS (SELECT 1 FROM public.users u
                      JOIN public.access_grants g ON g.user_id=u.id
                      WHERE u.platform_admin AND g.status='Active'
                      AND g.access_role='National Administrator')
    THEN
        RAISE EXCEPTION 'Refused: expected one initialized development administrator';
    END IF;
END $$;"""]
    def emit(ddl,*args,**kwargs):
        out.append(str(ddl.compile(dialect=mock.dialect)).strip()+";")
    mock=create_mock_engine("postgresql://",emit)
    Base.metadata.create_all(mock,tables=[t for t in tables if t.name not in AUTH|CHATS|AI6_OWNED],checkfirst=False)
    for rel in ("database/migrations/20261124090000_ai5_saved_shares_v1808.sql",
                "database/dania_migrations/202612020001_dania_saved_shares.sql"):
        sql=(ROOT/rel).read_text(encoding="utf-8")
        out.extend(line for line in sql.splitlines() if line.strip() not in {"BEGIN;","COMMIT;"})
    for name in sorted(names-AI6_OWNED):
        ident=mock.dialect.identifier_preparer.quote(name)
        out.append("ALTER TABLE public."+ident+" ENABLE ROW LEVEL SECURITY;")
        out.append("REVOKE ALL ON TABLE public."+ident+" FROM PUBLIC, anon, authenticated;")
    out.append("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, anon, authenticated;")
    out.append("COMMIT;")
    out.append("-- Verify expected model table count: "+str(len(names-AI6_OWNED)))
    return "\n\n".join(out)+"\n"


if __name__=="__main__":
    target=Path(sys.argv[1])
    target.write_text(generate(),encoding="utf-8")
    print("Generated schema-only SQL for",len(Base.metadata.tables)-len(AI6_OWNED),"model tables (including existing auth).")
