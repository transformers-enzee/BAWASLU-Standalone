"""AI-6 database creation is never implicit during application startup."""
from app.main import application_startup_tables
from app.ai6.history import AI6SavedChat
from app.db import Base


def test_ai6_private_chat_table_requires_explicit_schema_setup():
    assert AI6SavedChat.__tablename__=="ai6_saved_chats"
    assert "ai6_saved_chats" in Base.metadata.tables
    assert "ai6_saved_chats" not in {table.name for table in application_startup_tables()}
    assert "users" in {table.name for table in application_startup_tables()}
