#!/usr/bin/env python3
"""Realign every PostgreSQL id sequence with the data it already holds.

Why this exists: the sandbox database is a replica. `refresh-replica.py` deletes each
table and re-inserts the deployment rows with their explicit ids, which does not advance
the table's sequence. The next insert then collides with an existing primary key - on
2026-12-23 the audit log had 350 rows but its sequence sat at 6, so the first paid test
reservation failed with `duplicate key value violates unique constraint
"audit_events_pkey"` before any AI request was sent.

Run it after any replica refresh, and before a paid round:

    docker compose ... exec -T api python scripts/realign_sequences.py

It only ever moves a sequence forward to `max(id)`, never backwards, so it is safe to run
at any time and running it twice changes nothing.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal  # noqa: E402

TABLES_SQL = """
select c.relname as table_name,
       pg_get_serial_sequence(quote_ident(c.relname), 'id') as seq
from pg_class c
join pg_attribute a on a.attrelid = c.oid and a.attname = 'id' and a.attnum > 0
where c.relkind = 'r' and c.relnamespace = 'public'::regnamespace
order by c.relname
"""


def realign(db):
    """Move each drifted sequence forward. Returns (checked, realigned) lists."""
    rows = db.execute(text(TABLES_SQL)).all()
    checked, realigned = [], []
    for table, seq in rows:
        if not seq:
            continue
        checked.append(table)
        max_id = db.execute(text('select coalesce(max(id), 0) from "%s"' % table)).scalar() or 0
        if not max_id:
            continue
        last = db.execute(text("select last_value from %s" % seq)).scalar() or 0
        if max_id > last:
            db.execute(text("select setval(:seq, :value, true)"), {"seq": seq, "value": max_id})
            realigned.append({"table": table, "sequence": seq, "last_value": last,
                              "max_id": max_id})
    return checked, realigned


def main():
    db = SessionLocal()
    try:
        checked, realigned = realign(db)
        db.commit()
    finally:
        db.close()
    print("checked %d sequences, realigned %d" % (len(checked), len(realigned)))
    for row in realigned:
        print("  %(table)s: %(sequence)s %(last_value)s -> %(max_id)s" % row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
