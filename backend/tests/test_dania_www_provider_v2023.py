"""Offline regression: DANIA WWW provider failure classification and compatibility retry.

All provider responses are synthetic. These tests never call WWW or AI-5.
"""
from app.dania import web


URL="https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban"
QUESTION="What are BAWASLU duties and authority?"


class Reply:
    def __init__(self,status,payload):
        self.status_code=status
        self.payload=payload

    def json(self):
        return self.payload


class FakeClient:
    def __init__(self,replies,requests,**_kwargs):
        self.replies=replies
        self.requests=requests

    def __enter__(self):
        return self

    def __exit__(self,*_args):
        return False

    def post(self,url,headers,json):
        self.requests.append({"url":url,"body":json,"has_key":headers.get("Authorization")=="Bearer test"})
        return self.replies.pop(0)


def patch_provider(monkeypatch,replies,requests):
    monkeypatch.setattr(web.httpx,"Client",
        lambda **kw:FakeClient(replies,requests,**kw))
    monkeypatch.setattr(web.budget,"remaining",lambda _limit=45:12)
    monkeypatch.delenv("OPENAI_WEB_SEARCH_MODEL",raising=False)


def source_response():
    return Reply(200,{"status":"completed","output":[
        {"type":"web_search_call","status":"completed","action":{"sources":[
            {"url":URL,"title":"Tugas, Wewenang dan Kewajiban Bawaslu"}
        ]}}
    ]})


def test_unsupported_search_model_gets_one_bounded_compatible_retry(monkeypatch):
    requests=[]
    patch_provider(monkeypatch,[
        Reply(400,{"error":{"code":"unsupported_tool",
             "message":"web_search is not supported on this model"}}),
        source_response()],requests)
    result=web.discover(QUESTION,"test","incompatible-model",
                        "https://api.example.invalid/v1","2026-12-18")
    assert result["status"]=="FOUND"
    assert result["rows"][0]["url"]==URL
    assert len(requests)==2
    assert [request["body"]["model"] for request in requests]==[
        "incompatible-model","gpt-4.1-mini"]
    assert all(r["has_key"] for r in requests)


def test_authentication_failure_is_never_retried_or_leaked(monkeypatch,caplog):
    requests=[]
    patch_provider(monkeypatch,[
        Reply(401,{"error":{"code":"invalid_api_key",
               "message":"Never log bearer secret or user content"}})],requests)
    result=web.discover(QUESTION,"test","gpt-4.1-mini",
                        "https://api.example.invalid/v1","2026-12-18")
    assert result["status"]=="PROVIDER_HTTP_401"
    assert result["provider_error_code"]=="invalid_api_key"
    assert len(requests)==1
    assert "bearer secret" not in caplog.text.lower()
    assert QUESTION not in caplog.text


def test_explicit_web_search_model_disables_implicit_retry(monkeypatch):
    requests=[]
    patch_provider(monkeypatch,[
        Reply(400,{"error":{"code":"unsupported_tool",
                   "message":"web_search unsupported"}})],requests)
    monkeypatch.setenv("OPENAI_WEB_SEARCH_MODEL","chosen-by-admin")
    result=web.discover(QUESTION,"test","chosen-by-admin",
                        "https://api.example.invalid/v1","2026-12-18")
    assert result["status"]=="PROVIDER_HTTP_400"
    assert len(requests)==1


def test_unrelated_bad_request_does_not_retry(monkeypatch):
    requests=[]
    patch_provider(monkeypatch,[
        Reply(400,{"error":{"code":"invalid_request_error",
               "message":"A malformed unrelated field"}})],requests)
    result=web.discover(QUESTION,"test","random-model",
                        "https://api.example.invalid/v1","2026-12-18")
    assert result["status"]=="PROVIDER_HTTP_400"
    assert len(requests)==1


def test_completed_provider_without_attributed_urls_stays_unverified(monkeypatch):
    requests=[]
    patch_provider(monkeypatch,[
        Reply(200,{"status":"completed","output":[
            {"type":"web_search_call","status":"completed",
             "action":{"sources":[]}}]})],requests)
    result=web.discover(QUESTION,"test","gpt-4.1-mini",
                        "https://api.example.invalid/v1","2026-12-18")
    assert result["status"]=="NO_ATTRIBUTABLE_URLS"
    assert result["rows"]==[]
