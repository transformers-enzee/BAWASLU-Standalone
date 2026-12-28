"""AI6-only model authentication boundary; no real HTTP, keys or deployments."""
import json

import httpx
import pytest

from app.ai6 import ai5_replica
from app.ai6 import ai5_brain_snapshot as frozen


class FakeResponse:
    status_code = 401

    def __init__(self, payload=None, invalid_json=False):
        self.payload = payload
        self.invalid_json = invalid_json

    def json(self):
        if self.invalid_json:
            raise ValueError("provider returned invalid JSON with secret-name")
        return self.payload


@pytest.mark.parametrize("provider_code,expected", [
    ("invalid_api_key", "MODEL_HTTP_401_INVALID_API_KEY"),
    ("ip_not_authorized", "MODEL_HTTP_401_IP_NOT_AUTHORIZED"),
    ("insufficient_permissions", "MODEL_HTTP_401_PERMISSION_DENIED"),
    ("other_provider_code", "MODEL_HTTP_401"),
    (None, "MODEL_HTTP_401"),
])
def test_model_401_diagnostics_only_expose_allowlisted_error_codes(
        monkeypatch, provider_code, expected):
    sent = []
    secret = "synthetic-private-key-never-output"
    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            sent.append((url, json, headers))
            return FakeResponse({"error": {
                "code": provider_code,
                "message": "confidential response with " + secret,
                "param": "secret-" + secret,
            }})

    monkeypatch.setattr(httpx, "Client", Client)
    answer, status = ai5_replica._generate_request(
        {"user_request": "Explain the main responsibilities."},
        secret, "fixed-model", "https://fixture.invalid/v1")
    assert answer is None
    assert status == expected
    assert secret not in status
    assert "confidential" not in status
    assert len(sent) == 1
    assert sent[0][0] == "https://fixture.invalid/v1/responses"
    assert sent[0][1]["model"] == "fixed-model"
    assert sent[0][1]["input"][0]["content"] == frozen.SYSTEM
    assert sent[0][1]["text"]["format"]["schema"] == frozen._schema()
    assert sent[0][2]["Authorization"] == "Bearer " + secret


def test_malformed_provider_401_does_not_leak_response(monkeypatch):
    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, *args, **kwargs):
            return FakeResponse(invalid_json=True)

    monkeypatch.setattr(httpx, "Client", Client)
    assert ai5_replica._generate_request(
        {"user_request": "Test"}, "synthetic", "fixed-model",
        "https://fixture.invalid/v1") == (None, "MODEL_HTTP_401")


def test_non_auth_http_error_contract_stays_unchanged():
    class Response:
        status_code = 429
        def json(self):
            raise AssertionError("Non-auth HTTP errors must not parse response")

    assert ai5_replica._model_http_failure(Response()) == "MODEL_HTTP_429"
