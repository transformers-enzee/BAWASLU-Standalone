"""Single-page, read-only Instagram feed diagnostic. No database or application imports.
Run from backend: python -m app.watchlist_instagram_probe HANDLE PROFILE_ID
Add --confirm-one-credit to actually call the provider. Never prints raw posts,
credentials, author identifiers, checkpoint IDs, or cursor tokens.
"""
import argparse
import json
import os
from collections import Counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from .watchlist_author_v13 import post_attribution, author_observations, token

ENDPOINT = "/v1/instagram/profile/posts"
BASE = "https://www.socialcrawl.dev"

def summarize(env, handle, profile_id):
    if not isinstance(env, dict) or env.get("success") is not True or env.get("endpoint") != ENDPOINT:
        raise ValueError("Unexpected provider response envelope")
    data = env.get("data")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError("Missing provider item list")
    reasons, observations = Counter(), Counter()
    accepted = 0
    for raw in items:
        if not isinstance(raw, dict):
            reasons["MALFORMED_ITEM"] += 1
            continue
        post = raw.get("post") if isinstance(raw.get("post"), dict) else raw
        if any(token(v) != "instagram" for v in (raw.get("platform"), post.get("platform")) if v not in (None, "")):
            reasons["SOURCE_PLATFORM_CONFLICT"] += 1
            continue
        ok, reason = post_attribution(post, handle, profile_id, False)
        reasons[reason] += 1
        accepted += int(ok)
        if not ok:
            observations.update(k + ":" + v for k, v in author_observations(post, handle, profile_id).items())
    pagination = env.get("pagination")
    pagination = pagination if isinstance(pagination, dict) else {}
    return {"endpoint": ENDPOINT, "request_id": env.get("request_id"), "credits_used": env.get("credits_used"),
            "returned_items": len(items), "author_identity_matches": accepted,
            "reasons": dict(reasons), "rejected_author_fields": dict(observations),
            "has_more": pagination.get("has_more"), "cursor_present": bool(pagination.get("next_cursor")),
            "stopped_at": pagination.get("stopped_at")}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("handle")
    p.add_argument("profile_id")
    p.add_argument("--stop-at-id")
    p.add_argument("--confirm-one-credit", action="store_true")
    args = p.parse_args()
    handle = token(args.handle)
    if not handle or not args.profile_id.strip():
        p.error("Exact handle and independently verified profile ID required")
    params = {"handle": handle, "max_pages": 1, "max_credits": 1}
    if args.stop_at_id:
        params["stop_at_id"] = args.stop_at_id
    if not args.confirm_one_credit:
        print(json.dumps({"endpoint": ENDPOINT, "mode": "dry-run", "max_credits": 1,
                          "checkpoint_supplied": bool(args.stop_at_id)}))
        return
    key = os.getenv("SOCIALCRAWL_API_KEY")
    if not key:
        p.error("SOCIALCRAWL_API_KEY is not configured")
    req = Request(BASE + ENDPOINT + "?" + urlencode(params),
                  headers={"x-api-key": key, "Accept": "application/json"})
    try:
        with urlopen(req, timeout=65) as response:
            env = json.load(response)
        print(json.dumps(summarize(env, handle, args.profile_id.strip()), sort_keys=True))
    except Exception:
        raise SystemExit("Probe failed or outcome uncertain; do not automatically retry.")

if __name__ == "__main__":
    main()
