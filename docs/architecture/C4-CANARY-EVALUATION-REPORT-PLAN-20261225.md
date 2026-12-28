# C4 canary evaluation report — plan and evidence map (20261225, updated 20261228)

Prepared for the first live C4 AI Assessment evaluation. **No paid request has been sent.**
The canary reports `READY_NOT_SENT`; the single paid request runs only after an explicit
authorisation from the owner of this milestone.

Scope (2026-12-28): all AI Assessment development, testing and evaluation stays on
`feat/dev1-intelligence-engine` inside the Base44 development environment. Nothing here
modifies, merges into or deploys from `main`, staging or production, and nothing touches
Human Review, Command Center or Case Management.

## 1. Execution environment — isolated to the Base44 dev environment (verified 2026-12-28)

| Question | Finding |
| --- | --- |
| Which database does a run write to? | The sandbox replica only: the API's `DATABASE_URL` resolves to host `db`, port 5432, database `bawaslu`. No staging, production or hosted database is reachable from a run. |
| Does a run need a deployed service? | No. `scripts/c4_canary.py` is a CLI script inside the `api` container; it calls the provider directly and needs no Render deployment, no GitHub merge and no running application traffic. |
| Is the API publicly reachable? | No. Only the web dev server publishes a host port (3000); the API publishes none, and the dev server proxies `/api` and `/uploads` to it. |
| Are the benchmark trees publicly readable through the dev entry? | No. Probe files written into `history/` and `v5-review/` returned **404** through `http://localhost:3000` (the public preview path), while an ordinary upload returned **200**. Double-slash, `./`, `..`, `%68` and `%2F` variants are refused too. |
| Are the frozen reference answers sent to the provider? | No. The assembled request is 2 messages / 25,989 chars; no marker (`ground_truth`, `scored_expectations`, `labels_fingerprint`, reviewer name, fingerprint) and no reference label value appears — only schema enum tokens. |
| What does a run write? | One `AuditEvent` row (`PAID_TEST_SET_CALL_RESERVED`, `officer_records_changed: false`), one durable row in `/data/uploads/history/ai_test_set_runs.jsonl` under `BAWASLU_AI_TEST_SET_V5_C4_CANARY`, and the restricted diagnostic record in `/data/uploads/history/ai_assessment_diagnostics.jsonl`. No campaign, assessment, Human Review, Command Center or Case Management record. |
| Does it need a migration or module change? | No. The audit and usage tables already exist in the sandbox replica (7 prior test-set runs, 1,657 usage rows). |

**Conclusion:** the canary can run safely in the isolated development environment. The
earlier "deploy the uploads fix to `main` first" requirement was a scope decision, not a
property of the canary, and it is no longer part of this milestone.

## 2. Separate confidentiality issue (reported, not fixed here)

`transformers-enzee/BAWASLU-Standalone` is a **public** GitHub repository, so the committed
benchmark artefacts are world-readable on GitHub even though the dev application refuses to
serve them:

* `docs/review/ground_truth/V5-079_durable_ground_truth.json` — frozen labels with the post,
* `docs/review/V5-079_developer_review.json` / `.md` — the review sheet,
* `backend/app/ai_test_set_v5_dataset.json` — the 150 post snapshots.

This does not affect the canary's safety (the canary never reads from GitHub and the run adds
nothing to the exposure), and it is not fixed by a deployment. It needs its own decision —
private repository or history rewrite — tracked separately from this milestone.

## 3. Canary readiness (re-verified 2026-12-28)

Command used for the preflight (reads the restored record, sends nothing):

```
docker compose ... exec -T api python scripts/restore_v5_ground_truth.py
docker compose ... exec -T api python scripts/c4_canary.py --key V5-079 \
    --dataset /data/uploads/v5-review/v5_frozen_V5-079.json
```

| Item | Verified value |
| --- | --- |
| Status | `READY_NOT_SENT` |
| Ground truth | `FROZEN`, scope `POST`, `SINGLE_DEVELOPER_CONFIRMATION`, reviewer Bryan, basis `HUMAN_DEVELOPER`, frozen 2026-12-24T07:53:40Z |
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
| Prior V5-079 canary executions | **0** — no `BAWASLU_AI_TEST_SET_V5_C4_CANARY` row in the sandbox database or in the durable history |
| Paid-call ceilings | lifetime 43 of 60 used, 0 of 30 daily rounds used today; one canary would take the lifetime count to 44 |
| Model | the sandbox's configured `OPENAI_MODEL` (held as a secret here; not displayed) |

## 4. What the authorised run reports

One authorised run produces one record from `scripts/c4_canary.py` (`_run`). Each item names
the field it is read from, so nothing in the report is retyped by hand.

### Priority order for the first read

1. Province identification — `views.province.identification`.
2. Geographic roles — `views.geographic_role`.
3. Substantive event interpretation — `views.event_anchor` with `record.anchor_checks`.
4. Electoral relevance — `views.classification.relevance`.
5. Potential-violation screening — `views.classification.violation_screening`.
6. Date classification — `views.dates`.
7. Evidence grounding — `record.report.evidence.unsupported_quotes` and the quote-carrying
   fields of `raw_interpretation`.

### The ten reported sections

1. **Raw AI Assessment output** — `record.diagnostics_file` (restricted record written
   outside the repository) plus `record.report.raw_interpretation`: the anchor the model
   claimed, its raw locations and raw dates, before validation.
2. **Validated assessment output** — `record.actual` and
   `record.report.validated_interpretation`: provinces with their basis, geographic roles,
   anchor with its check status, dates, incident dates.
3. **Comparison against all 12 frozen fields** — `record.comparison`, one row per field with
   `MATCH`, `MISMATCH` or `NO_GROUND_TRUTH`, carrying both the expected and the actual value.
4. **Relevance and violation screening** — `views.classification.relevance` and
   `views.classification.violation_screening`.
5. **Province extraction and attribution** — `views.province.identification` and
   `views.province.basis`; a province the post and registry do not support is reported through
   `views.province.unknown`, not counted as an extraction failure.
6. **Geographic role accuracy** — `views.geographic_role` (`INCIDENT_LOCATION`,
   `AFFECTED_LOCATION`, `ACTIVITY_LOCATION`, `INSTITUTIONAL_JURISDICTION`, `MENTION_ONLY`,
   `PUBLISHER`).
7. **Event-anchor classification and extraction** — `views.event_anchor`, `record.anchor_checks`,
   and `record.report.correctly_rejected` / `incorrectly_rejected`: an anchor the frozen labels
   also reject is a correct rejection; an anchor the labels wanted is an incorrect one.
8. **Date classification** — `views.dates`, with `actual.dates[].kind` and
   `actual.incident_dates` kept apart so a statement date is never scored as an incident date.
9. **Unknown-field handling** — `views.province.unknown` and the `unknown_outcome` row of
   `record.comparison`.
10. **Usage, latency and cost** — `record.tokens` (input/output), `record.duration_ms`,
    `record.provider_status`, `record.schema_mode`, and the updated lifetime count
    (`record.lifetime_calls_after`, `record.daily_rounds_after`). The provider adapter reports
    tokens only (`cost_status = NOT_REPORTED_BY_PROVIDER`, `cost_usd = null`); no price table
    is stored in this repository, so a dollar figure is an estimate from the token counts at a
    rate the owner supplies, never presented as a billed amount.

### Source-derived allegation versus formally reported finding

Kept apart in every section of the report, never collapsed into one "finding":

* `REPORTED_ALLEGED_CONDUCT` — conduct a source alleges; it stays an allegation, and a
  screening result of `POSSIBLE` is a screening outcome, not a finding;
* `FORMAL_ELECTORAL_ADMIN_EVENT` — an event formally reported by an electoral body;
* `NAMED_ELECTORAL_EVENT_REFERENCE` and `PROPOSED_ELECTORAL_ACTION` — a named reference and a
  planned action, which affects a place rather than happening there.

The report states which class the model claimed, which class the frozen reference holds, and
whether the anchor check accepted, warned or rejected it.

### Raw model error versus deterministic correction

Kept apart, never merged into one score:

* raw model error — a mismatch between `raw_interpretation` and the frozen labels;
* deterministic correction — a `diagnostics` code (`JSON_WRAPPER_STRIPPED`, anchor and
  geography normalisation, resolver assignment), a `correctly_rejected` anchor, a retained
  `ambiguous_retained` warning, or a quote in `evidence.unsupported_quotes` that the post does
  not contain.

A `MISMATCH` that a diagnostic also touched is reported as both, with the diagnostic named.

## 5. Boundaries

* The frozen reference is read-only in scoring. It is never edited to make a model pass; a
  disputed label needs a new attributed confirmation that supersedes the old one.
* One request, one attempt: no repair re-ask, no seed retry, no mode fallback. A rejected
  answer is reported as rejected, and a provider failure is not retried.
* No additional paid test posts in this milestone.
* The C4 prompt, schema, contract, resolver and anchor vocabulary stay frozen for this run.
* Out of scope for this milestone: C5, prompt tuning, Human Review integration, Command
  Center and Case Management changes, and any deployment of the C4 engine to staging or
  production.
