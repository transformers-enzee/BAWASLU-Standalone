"""Review-only DDL contract and explicitly disposable PostgreSQL execution."""
import os
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from scripts.generate_ai6_private_schema import generate, statements


def test_ai6_schema_generator_isolated():
    sql=generate()
    assert "CREATE TABLE IF NOT EXISTS ai6_saved_chats" in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql
    assert "REVOKE ALL PRIVILEGES" in sql
    assert "'service_role'" in sql
    assert "%" not in sql  # psycopg may mistake SQL formatting for client placeholders
    assert "uq_ai6_saved_owner_conversation" in sql
    assert sql.strip().endswith("COMMIT;")
    assert "ai5_saved_chats" not in sql
    assert "dania_saved_chats" not in sql
    assert "DROP TABLE" not in sql
    assert "DELETE FROM" not in sql


def test_ai6_sql_on_explicitly_disposable_postgres_only():
    dsn=os.environ.get("DANIA_KNOWLEDGE_QA_DATABASE_URL","")
    safe=os.environ.get("BAWASLU_AI6_DISPOSABLE_PG")=="YES"
    try:
        url=make_url(dsn)
        safe=safe and url.host in ("127.0.0.1","localhost") and url.database=="dania_ci"
    except Exception:
        safe=False
    if not safe:
        pytest.skip("No explicitly disposable local PostgreSQL")
    engine=create_engine(dsn,connect_args={"prepare_threshold":None})
    try:
        with engine.begin() as conn:
            # Only the ephemeral local CI database is eligible for DDL tests.
            conn.exec_driver_sql("CREATE TABLE IF NOT EXISTS public.users (id INTEGER PRIMARY KEY)")
            conn.exec_driver_sql("SET LOCAL search_path TO public")
            for item in statements():conn.exec_driver_sql(item)
            rls=conn.execute(text(
                "SELECT relrowsecurity FROM pg_class WHERE oid='public.ai6_saved_chats'::regclass")).scalar()
            assert rls is True
            constraint=conn.execute(text(
                "SELECT count(*) FROM pg_constraint "
                "WHERE conrelid='public.ai6_saved_chats'::regclass "
                "AND conname='uq_ai6_saved_owner_conversation' AND contype='u'")).scalar()
            assert constraint==1
            # Synthetic Supabase-like roles receive temporary SELECT grants to
            # prove the AI-6 setup removes direct Data API access on rerun.
            for role in ("anon","authenticated","service_role"):
                present=conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname=:name"),{"name":role}).scalar()
                if not present:conn.exec_driver_sql("CREATE ROLE "+role)
                conn.exec_driver_sql("GRANT SELECT ON TABLE public.ai6_saved_chats TO "+role)
            for item in statements():conn.exec_driver_sql(item)
            for role in ("anon","authenticated","service_role"):
                assert conn.execute(text(
                    "SELECT has_table_privilege(:role, 'public.ai6_saved_chats', 'SELECT')"),
                    {"role":role}).scalar() is False
            assert conn.execute(text(
                "SELECT count(*) FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name='ai6_saved_chats'")).scalar()==8
    finally:
        engine.dispose()
