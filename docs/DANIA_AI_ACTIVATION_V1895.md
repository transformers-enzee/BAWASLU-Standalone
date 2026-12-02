# DANIA AI v189.5 activation — Dev3 only

DANIA's separate router and sidebar entry are now registered, behind the
server-controlled BAWASLU_DANIA_ENABLED flag (default false). The application
public settings expose only a boolean; both operational and management routes
retain the existing AccessGate. The demo route does not expose DANIA.
The original AI5 router, page, prompt and tables are unchanged.
No merge or production activation is authorized by this commit.

## Database setup
Use only the new Dev3 project with the three existing auth tables and one active
development administrator. Verify the project ref against the Render DATABASE_URL
without exposing the password. Download the dania-development-schema artifact from
the successful Dev3 GitHub workflow. Read the SQL and run it in the new project's
SQL Editor. It creates missing ORM tables, applies the two saved/share migrations,
enables RLS and revokes direct public client access. It refuses a schema other
than the expected three auth tables. No rows are imported or changed. Do not run
the chat migrations separately first. This is an ORM-based development bootstrap,
not a full Alembic migration history or production schema clone; optional pgvector,
migration-only SQL and reference/operational data are not included. No production
data or sessions are copied. Do not run Alembic against this bootstrap without
review. Keep BAWASLU_STARTUP_READ_ONLY=1 and unrelated workers disabled.
Check SQL Editor table inventory, RLS and actual login before activation.

## Deploy
After schema and CI verification, use the immutable Dev3 image in the Actions
summary. Set BAWASLU_DANIA_ENABLED=true exclusively on the DANIA Render service.
Keep the existing model configuration. Check login, both AI5 and DANIA, source
modes, saved chats, share, export, and independent histories. Web-only baseline
can be validated with no institutional data. Internal retrieval requires approved
synthetic or authorized records; empty source results are expected otherwise.
No Render deploy or database change is performed by this workflow.
