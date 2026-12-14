# dev1-212.3 — Captured-post relevance-only research API

This is an actual integration with the authenticated Social Listening API, not an anonymous aggregate prototype.

## API usage
`POST /api/functions/socialListening` with authorized login bearer token:

Preview (no provider cost):
```json
{"action":"campaignRelevanceResearchPreview","id":"10","data":{"result_id":"24"}}
```

Manually run exactly the previewed post:
```json
{"action":"campaignRelevanceResearchRun","id":"10","data":{"result_id":"24","confirm_ai_cost":true,"request_fingerprint":"<from preview>"}}
```

Requires environment variables `OPENAI_API_KEY` and
`BAWASLU_DEV1_SL_RESEARCH_RELEVANCE_ENABLED=true`. Optional:
`BAWASLU_DEV1_SL_RESEARCH_RELEVANCE_MODEL=gpt-4o-mini`. No API key is stored in the repository.

## Scope and safeguards
- Assesses one **already-collected, campaign-linked** text post for research topic relevance. Does not collect, crawl, process URLs, or accept arbitrary caller-provided content.
- Exact existing campaign membership, authorized editor role, permission and geographic scoping checked before exposing information or invoking AI.
- 12 predefined ER/BR subject topic checks, separately YES/NO/UNDETERMINED; returns ELECTORAL, BAWASLU, BOTH, NEITHER or UNCERTAIN.
- ER04 tests discussion of electoral integrity as a **topic only**, never actual or alleged culpability.
- Requires explicit paid confirmation, exact current content fingerprint and a default-off deployment flag. One API request per manual invocation. No automatic retry.
- No candidate or personality analysis; no violation detection, legal assessment, risk scoring or investigative recommendation.
- No automated batch processing, scheduling, existing assessment writes, archival changes, Inbox routing or Command Centre updates.
- Raw posts remain available whether classified relevant or not. No persistence means results do not yet support a saved cross-post filter or automatic relevant-post list.
- Independent non-investigative research only. This is not authorization to repurpose labels as an investigative review queue.

## Testing / release
CI runs ten offline unit tests in the existing single combined workflow. No live provider request was made, and no real-world accuracy has been measured. No UI changes and no database migration. Deployment configuration and any paid test require separate authorization.
