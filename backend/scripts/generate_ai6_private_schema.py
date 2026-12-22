"""Offline generator for a review-only AI-6 PostgreSQL schema script.

Never connects to a database. It touches only the new owner-private AI-6
chat table and expects a pre-existing BAWASLU public.users table.
"""
import sys
from pathlib import Path
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable, CreateIndex
from app.models import User  # register referenced users table in SQLAlchemy metadata
from app.ai6.history import AI6SavedChat

TABLE=AI6SavedChat.__table__


def statements():
    if TABLE.name!="ai6_saved_chats" or TABLE.schema not in (None,"public"):
        raise RuntimeError("Unexpected AI-6 schema metadata")
    dialect=postgresql.dialect()
    rows=[
        """DO $$
BEGIN
  IF to_regclass('public.users') IS NULL THEN
    RAISE EXCEPTION 'Refused: expected existing BAWASLU users table';
  END IF;
END $$;""",
        str(CreateTable(TABLE,if_not_exists=True).compile(dialect=dialect)).strip()+";",
    ]
    rows.extend(str(CreateIndex(index,if_not_exists=True).compile(dialect=dialect)).strip()+";"
                for index in sorted(TABLE.indexes,key=lambda item:item.name))
    rows.extend([
        "ALTER TABLE public.ai6_saved_chats ENABLE ROW LEVEL SECURITY;",
        "REVOKE ALL PRIVILEGES ON TABLE public.ai6_saved_chats FROM PUBLIC;",
        """DO $$
DECLARE restricted_role text;
BEGIN
  FOR restricted_role IN
    SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
  LOOP
    EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE public.ai6_saved_chats FROM ' || quote_ident(restricted_role);
  END LOOP;
END $$;""",
        """DO $$
DECLARE missing_columns text;
BEGIN
  SELECT string_agg(required.name,', ') INTO missing_columns
  FROM (VALUES ('id'),('owner_user_id'),('conversation_id'),('title'),
               ('turns_json'),('scope_fingerprint'),('created_at'),('updated_at'))
       AS required(name)
  WHERE NOT EXISTS (
    SELECT 1 FROM information_schema.columns c
    WHERE c.table_schema='public' AND c.table_name='ai6_saved_chats'
      AND c.column_name=required.name
  );
  IF missing_columns IS NOT NULL THEN
    RAISE EXCEPTION USING MESSAGE = 'AI-6 schema mismatch, missing columns: ' || missing_columns;
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relname='ai6_saved_chats'
      AND c.relrowsecurity AND c.relkind IN ('r','p')
  ) THEN
    RAISE EXCEPTION 'AI-6 private table RLS is not enabled';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid='public.ai6_saved_chats'::regclass
      AND conname='uq_ai6_saved_owner_conversation' AND contype='u'
  ) THEN
    RAISE EXCEPTION 'AI-6 owner/conversation unique constraint missing';
  END IF;
END $$;""",
    ])
    return rows


def generate():
    return ("-- REVIEW ONLY: confirm the target project before any authorized execution.\n"
            "-- No AI-5, DANIA, existing users, or operational records are modified.\n"
            "BEGIN;\nSET LOCAL search_path TO public;\n\n"
            +"\n\n".join(statements())+"\n\nCOMMIT;\n")


if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("Expected output .sql filename")
    target=Path(sys.argv[1])
    target.write_text(generate(),encoding="utf-8")
    print("Generated offline AI-6 schema artifact:",target)
