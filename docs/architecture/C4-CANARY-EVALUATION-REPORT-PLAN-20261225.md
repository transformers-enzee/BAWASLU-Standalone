# C4 canary evaluation report — plan and evidence map (20261225)

Prepared for the first live C4 AI Assessment evaluation. **No paid request has been sent.**
The canary reports `READY_NOT_SENT`; the single paid request runs only after an explicit
authorisation from the owner of this milestone.

## 1. Security precondition (verified, not yet deployed)

The benchmark and review trees are blocked in this branch only.

| Where | `/uploads/history/…` | `/uploads/v5-review/…` | Evidence |
| --- | --- | --- | --- |
| This branch (`e3cd686e`, sandbox) | 404 | 404 | probe files written into both trees returned 404; `/uploads/_probe.txt` returned 200. Double-slash, `%68istory`, `./` and `..`-traversal variants of both trees also returned 404 |
| `bawaslu-standalone-hirz.onrender.com` (build 223.11, commit `260319c9`) | 404 | 404 | no file present; that commit still mounts plain `StaticFiles` at `/uploads` |
| `bawaslu-standalone-staging.onrender.com` | 404 | 404 | no file present; staging is image-backed from a branch that has no guard |
| `bawaslu-intelligence.onrender.com` | not probeable | not probeable | Cloudflare interstitial on every path, including `/api/health` |

The guard (`PRIVATE_UPLOAD_TREES = ('history', 'v5-review')` and `_PublicUploads` in
`backend/app/main.py`) exists in exactly one commit, on this branch. No deployed service
runs it, so the route is unguarded there: any file later written into `UPLOAD_DIR/history`
or `UPLOAD_DIR/v5-review` on those services would be publicly downloadable. Nothing was
reachable at the documented paths today.

Minimum security-only deployment, if approved: backport only the `_PublicUploads` mount and
its regression test to `main`, deploy, then re-probe. No feature work travels with it.

## 2. Canary readiness (verified)

Command used for the preflight (reads the restored record, sends nothing):

```
docker compose ... exec -T api python scripts/restore_v5_ground_truth.py
docker compose ... exec -T api python scripts/c4_canary.py --key V5-079 \
    --dataset /data/uploads/v5-review/v5_frozen_V5-079.json
```

| Item | Verified value |
| --- | --- |
| Status | `READY_NOT_SENT` |
| Ground truth | `FROZEN`, scope `POST`, `SINGLE_DEVELOPER_CONFIRMATION`, reviewer Bryan, basis `HUMAN_DEVELOPER` |
| Label fingerprint | recomputed `c52fca58847d363ee132fbbe15cdb1b97ca1d236f02681a34415bc75279287ae` = committed value |
| Restore side effects | 1 of 150 posts frozen; the other 149 byte-identical to the committed dataset |
| Contract | `LAYER1_20261225_COMPACT_5` |
| Prompt | `LAYER1_PROMPT_20261225_8` |
| Wire contract | `PHASE1_CONTEXT_20261225_C4` (the schema's only accepted enum value) |
| Geographic resolver | `BAWASLU_GEO_RESOLVER_20261225_1` |
| Anchor vocabulary | `C4_EVENT_ANCHOR_20261225_1` |
| Schema mode | `STRICT_JSON_SCHEMA`, no schema problems |
| Identifier drift | none |
| Provider requests | 1 (`max_attempts=1`) |
| Retries / fallback | false / false |
| Phase 2 | disabled by the frozen C4 validator, which returns `phase2_plan: null` and `phase2_enabled: false` |
| Reference labels in the request | none — the 2 assembled messages (25,989 chars) contain only schema enum tokens, no reference quote, province, date or anchor value |

## 3. What the authorised run reports

One authorised run produces one record from `scripts/c4_canary.py` (`_run`). Each report
section below names the field it is read from, so nothing in the report is retyped by hand.

1. **Raw AI Assessment output** — `record.diagnostics_file` (restricted diagnostic record,
   written outside the repository) plus `record.report.raw_interpretation`: the anchor the
   model claimed, its raw locations and raw dates, before validation.
2. **Validated assessment output** — `record.actual` and
   `record.report.validated_interpretation`: provinces with their basis, geographic roles,
   anchor with its check status, dates, incident dates.
3. **Comparison against the frozen V5-079 reference** — `record.comparison`, one row per
   field with `MATCH`, `MISMATCH` or `NO_GROUND_TRUTH`, carrying both the expected and the
   actual value. `record.report.views` groups them.
4. **Electoral relevance accuracy** — `views.classification.relevance`.
5. **Violation screening accuracy** — `views.classification.violation_screening`.
6. **Province extraction and geographic role accuracy** — `views.province.identification`,
   `views.province.basis`, `views.geographic_role`. A province the post and registry do not
   support is reported through `views.province.unknown`, not counted as an extraction
   failure.
7. **Event-anchor accuracy** — `views.event_anchor` plus `record.anchor_checks` and
   `record.report.correctly_rejected` / `incorrectly_rejected`: an anchor the frozen labels
   also reject is a correct rejection; an anchor the labels wanted is an incorrect one.
8. **Date classification accuracy** — `views.dates`, with `actual.dates[].kind` and
   `actual.incident_dates` kept apart so a statement date is never scored as an incident
   date.
9. **Unknown-field handling** — `views.province.unknown` and the `unknown_outcome` row of
   `record.comparison`.
10. **Usage, latency and cost** — `record.tokens` (input/output), `record.duration_ms`,
    `record.provider_status`, `record.schema_mode`. The provider adapter reports tokens only
    (`cost_status = NOT_REPORTED_BY_PROVIDER`, `cost_usd = null`); no price table is stored in
    this repository, so a dollar estimate is stated as an estimate from the token counts at
    the rate the owner supplies, never presented as a billed amount.

### Raw model error versus deterministic correction

Kept apart in the report, never merged into one score:

* raw model error — a mismatch between `raw_interpretation` and the frozen labels;
* deterministic correction — a `diagnostics` code (`JSON_WRAPPER_STRIPPED`, anchor and
  geography normalisation, resolver assignment), a `correctly_rejected` anchor, a retained
  `ambiguous_retained` warning, or a quote in `evidence.unsupported_quotes` that the post
  does not contain.

A `MISMATCH` that a diagnostic also touched is reported as both, with the diagnostic named.

## 4. Boundaries

* The frozen reference is read-only in scoring. It is never edited to make a model pass; a
  disputed label needs a new attributed confirmation that supersedes the old one.
* One request, one attempt: no repair re-ask, no seed retry, no mode fallback. A rejected
  answer is reported as rejected.
* The paid call is additionally bounded by the daily round ceiling
  (`BAWASLU_AI_TEST_SET_DAILY_RUN_LIMIT`, 30 in the sandbox) and the lifetime call ceiling
  (`BAWASLU_AI_TEST_SET_TOTAL_CALL_LIMIT`, 60 by default when unset), reserved before sending
  and written to the append-only audit row.
* Out of scope for this milestone: C5, prompt tuning, Human Review integration, Command
  Center and Case Management changes.
