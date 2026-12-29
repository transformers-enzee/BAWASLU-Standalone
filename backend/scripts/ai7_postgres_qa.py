"""Exercise the review-only AI-7 migration on a disposable local database."""

import json
import os
import uuid
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.ai7 import storage


def main():
    url = make_url(os.environ["AI7_DISPOSABLE_URL"])
    if (
        url.host not in ("localhost", "127.0.0.1")
        or url.database != "ai7_ci"
        or url.get_backend_name() != "postgresql"
    ):
        raise SystemExit("Requires disposable loopback ai7_ci")
    db = create_engine(url)
    sql = (Path(__file__).resolve().parents[2] / "database/ai7_private.sql").read_text()
    with db.connect() as conn:
        if conn.scalar(text("select current_database()")) != "ai7_ci":
            raise SystemExit("Unexpected database")
        conn.execute(
            text("create table if not exists public.users(id integer primary key)")
        )
        conn.execute(
            text("insert into public.users(id) values(11),(12) on conflict do nothing")
        )
        conn.commit()
        for _ in range(2):
            conn.connection.driver_connection.execute(sql, prepare=False)
            conn.commit()
    chat = str(uuid.uuid4())
    t = dict(
        id=str(uuid.uuid4()),
        chat_id=chat,
        source="web",
        title="Example",
        attachments=[],
        blocks=[],
    )
    grant = dict(role="Viewer", geographic_scope="Nationwide")
    with Session(db) as session:
        storage.schema(session)
        storage.save(session, 11, grant, t)
        assert storage.save(session, 11, grant, t) == t
    with Session(db) as session:
        rows = storage.rows(session, 11, grant, chat, "turn")
        assert len(rows) == 1 and json.loads(rows[0].data) == t
        assert not storage.rows(session, 12, grant, chat, "turn")
        assert not storage.rows(
            session, 11, dict(grant, role="National Analyst"), chat, "turn"
        )
        assert not session.scalar(
            text(
                "SELECT count(*) FROM information_schema.table_privileges WHERE table_name='ai7_entries' AND grantee IN ('anon','authenticated','service_role','PUBLIC')"
            )
        )
    print(
        "AI-7 PostgreSQL migration, RLS, idempotence, scope and owner isolation passed"
    )


if __name__ == "__main__":
    main()
