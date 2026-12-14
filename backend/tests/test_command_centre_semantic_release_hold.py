"""Release containment: automated semantic briefing remains offline."""
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from app import command_centre_semantic as semantic


def test_semantic_flag_cannot_activate_external_provider(monkeypatch):
    monkeypatch.setenv("COMMAND_CENTRE_SEMANTIC_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-not-a-real-key")
    monkeypatch.setenv("COMMAND_CENTRE_SEMANTIC_MODEL", "synthetic-model")
    assert semantic.enabled() is False
    with patch.object(semantic, "can_generate", return_value=True), patch.object(semantic.httpx, "Client") as client:
        with pytest.raises(HTTPException, match="DISABLED"):
            semantic.generate({}, {}, "operations", "en", "fixture", [], 0)
        client.assert_not_called()
