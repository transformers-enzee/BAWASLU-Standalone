"""Authenticated staging showcase. A demo credential is never a normal user session."""
import hashlib
import hmac
import os
import re
import secrets
import time
from collections import deque
from contextvars import ContextVar
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

DEMO_EMAIL = "demo@bawaslu.id"
DEMO_USER_ID = -2026
TOKEN_PREFIX = "demo_v1_"
DEMO_REQUEST = ContextVar("bawaslu_read_only_demo", default=False)
TOKEN_LIFETIME = 6 * 60 * 60
router = APIRouter(prefix="/api/demo", tags=["Read-only staging demo"])

# Deliberately deny by default, including new routes and action names. Some
# legacy POST endpoints are read-only query RPCs; no wildcard POST permission.
READ_ACTIONS = {
    "/api/functions/registry": frozenset({
        "myAccess", "list", "watchlistSummary", "independentWatchlistCounts",
        "independentWatchlistFeed", "watchlistCapturedFeed", "watchlistSyncStatus",
        "candidateProjectStatus", "candidateIntelligenceMetricsBatch",
        "candidateIntelligenceLandscapeStatus", "candidateIntelligenceLandscapeEvidence",
        "candidateIntelligenceBriefStatus", "candidateIntelligenceAutoSettingsGet",
        "watchlistReferenceReadiness", "watchlistAssessmentStatus",
        "watchlistAssessmentBatchStatus", "watchlistRelevanceReason", "watchlistPolicyDraft",
    }),
    "/api/functions/socialListening": frozenset({
        "listCampaigns", "getCampaign", "campaignEvidence", "campaignDashboard",
        "campaignCapturedPosts", "campaignEvidenceById", "campaignDateTopPosts",
        "campaignIntelligenceInbox", "campaignInsightStatus", "campaignClassificationSummary",
        "campaignDiscoverLastRunDiagnostics", "campaignHistory",
        "campaignCentralAssessmentReadiness", "campaignSearchEvidenceAudit",
    }),
    "/api/functions/intelligence": frozenset({"list", "get", "activity"}),
}
READ_POSTS = frozenset({"/api/functions/getMyEffectiveAccess", "/api/functions/commandCenter"})
READ_GETS = frozenset({
    "/api/auth/me", "/api/public-settings", "/api/health", "/api/banner-assets",
    "/api/monitoring/overview", "/api/smart-radar/dashboard",
    "/api/smart-radar/issue-distribution", "/api/smart-radar/issue-distribution/posts",
    "/api/inbox/human-review/campaigns", "/api/inbox/human-review/command-centre/summary",
    "/api/relevance-gates",
})
READ_GET_PATTERNS = (
    re.compile(r"/api/inbox/human-review/campaign/[0-9]+/(?:queue|feedback|sample|pilot-readiness)$"),
    re.compile(r"/api/inbox/human-review/campaign/[0-9]+/source/[0-9]+(?:/(?:feedback|full-review|history|officer-decision|audit-events|gate2-readiness|routing-eligibility))?$"),
    re.compile(r"/api/smart-radar/(?:finding|history)/[0-9]+$"),
)
_attempt_lock = Lock()
_attempts = deque()


def _configuration():
    password = os.getenv("BAWASLU_DEMO_PASSWORD", "")
    secret = os.getenv("BAWASLU_DEMO_SESSION_SECRET", "")
    if not password or len(secret) < 32:
        return None
    return password, secret


def _signature(payload, password, secret):
    return hmac.new(secret.encode(), (password + "\0" + payload).encode(), hashlib.sha256).hexdigest()


def issue_demo_token(now=None):
    config = _configuration()
    if not config:
        raise HTTPException(503, "Live demo is not configured")
    password, secret = config
    expiry = int(time.time() if now is None else now) + TOKEN_LIFETIME
    payload = f"{TOKEN_PREFIX}{expiry}_{secrets.token_hex(16)}"
    return f"{payload}_{_signature(payload, password, secret)}"


def valid_demo_token(token, now=None):
    config = _configuration()
    if not config or not isinstance(token, str) or not re.fullmatch(r"demo_v1_[0-9]{1,12}_[0-9a-f]{32}_[0-9a-f]{64}", token):
        return False
    payload, sig = token.rsplit("_", 1)
    expiry = int(payload.split("_")[2])
    timestamp = int(time.time() if now is None else now)
    return timestamp < expiry <= timestamp + TOKEN_LIFETIME and hmac.compare_digest(sig, _signature(payload, *config))


class DemoLogin(BaseModel):
    email: str
    password: str


@router.post("/login")
def demo_login(body: DemoLogin, request: Request):
    config = _configuration()
    if not config:
        raise HTTPException(503, "Live demo is not configured")
    # A bounded per-process throttle. Shared credential, never a production user.
    now = time.monotonic()
    with _attempt_lock:
        while _attempts and _attempts[0] <= now - 60:
            _attempts.popleft()
        if len(_attempts) >= 20:
            raise HTTPException(429, "Too many demo sign-in attempts. Please try again shortly.")
        _attempts.append(now)
    if (len(body.email) > 255 or len(body.password) > 256 or
        not hmac.compare_digest(body.email.strip().lower().encode(), DEMO_EMAIL.encode()) or
        not hmac.compare_digest(body.password.encode(), config[0].encode())):
        raise HTTPException(401, "Invalid demo credentials")
    return JSONResponse({"access_token": issue_demo_token(), "expires_in": TOKEN_LIFETIME},
                        headers={"Cache-Control": "no-store"})


def demo_request_allowed(method, path, body=None):
    if method == "GET":
        return path in READ_GETS or any(pattern.fullmatch(path) for pattern in READ_GET_PATTERNS)
    if method != "POST":
        return False
    if path in READ_POSTS:
        return True
    return (path in READ_ACTIONS and isinstance(body, dict)
            and isinstance(body.get("action"), str) and body["action"] in READ_ACTIONS[path])


async def enforce_demo_read_only(request, call_next):
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer " + TOKEN_PREFIX):
        return await call_next(request)
    token = authorization[7:]
    if not valid_demo_token(token):
        return JSONResponse({"detail": "Demo session expired or invalid"}, status_code=401)
    path, method = request.url.path, request.method
    # Single dedicated write exception. The feedback route independently checks
    # the demo token and only inserts into its isolated feedback table.
    if method == "POST" and path == "/api/demo/feedback":
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    body = None
    if method == "POST" and path in READ_ACTIONS:
        try:
            body = await request.json()
        except (ValueError, UnicodeError):
            return JSONResponse({"detail": "Invalid demo query"}, status_code=400)
    if not demo_request_allowed(method, path, body):
        return JSONResponse({"detail": "This operation is disabled in the read-only demo"}, status_code=403)
    marker = DEMO_REQUEST.set(True)
    try:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        DEMO_REQUEST.reset(marker)
