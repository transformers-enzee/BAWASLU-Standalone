"""Prepare ONLY the local disposable Playwright database. Never import app.db."""
import os
import sqlite3
from pathlib import Path

if os.getenv('BAWASLU_DEV1_LOCAL_LIFECYCLE_QA')!='YES' or os.getenv('DATABASE_URL')!='sqlite:///./playwright.db':
    raise SystemExit('Explicit disposable Playwright database required')
backend=Path(__file__).resolve().parents[1]
if Path.cwd().resolve()!=backend or (backend/'playwright.db').exists():
    raise SystemExit('Fresh local fixture file required')
sql=backend.parent/'docs/architecture/PROPOSED-DEV1-CANDIDATE-PROJECTS.sql'
with sqlite3.connect(backend/'playwright.db') as db:
    db.executescript(sql.read_text(encoding='utf-8'))
