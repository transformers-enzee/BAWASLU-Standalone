# C4 controlled calibration evaluation — plan (2026-12-28)

A small, bounded, paid evaluation of C4 on posts that have never been evaluated, to be run only
after the proposed references for the batch in question are confirmed. Nothing in this document has been executed: no
provider request was made, and no model output exists for prompt `LAYER1_PROMPT_20261225_9`.

## What the evaluation is for

To find out how C4's updated semantic behaviour (typed anchor, weekday-aware dates, clarified
geographic roles, warning-only geographic checks) performs on unseen calibration posts, and to
keep the four things a single number would hide apart:

1. what the **model** answered;
2. what **deterministic validation** changed, and why;
3. what the **validated** answer says;
4. what the answer is **supported by** in the post.

It is not a generalisation measurement. Six posts support a per-post diagnosis; they do not
support an accuracy rate, and no result from this batch may be reported as one.

## Preconditions — all must hold before the first paid request

| Precondition | Why |
| --- | --- |
| The batch's references are confirmed and frozen by a developer | The canary refuses an unfrozen post; a proposal is never a scoring reference |
| The V5-079 reference is unchanged | It is the regression example, not a calibration label |
| `pytest tests/test_c4_calibration_preparation_20261228.py` and the C4 regression set pass | A drifting identifier or a duplicated instruction invalidates the batch |
| Diagnostics on (`BAWASLU_ASSESSMENT_DIAGNOSTICS=1`) | A paid answer that cannot be re-read is not evidence — the canary now sets this itself |
| Strict schema on (`BAWASLU_LAYER1_STRICT_SCHEMA=1`) | The canary sets this itself; the provider must enforce the C4 schema, never degrade |
| ~~The canary's `unknown_outcome` comparison is fixed~~ — **done**: `C4_COMPARISON_20261228_2` | the comparison mapped a label object against a boolean, so every structured reference scored a spurious miss (visible in the preserved V5-079 row). A structured reference is now `NOT_COMPARABLE` and is excluded from the scored denominator; see `C4-COMPARISON-CORRECTION-20261228.md` |
| Paid-call headroom | 44 of 60 lifetime and 1 of 30 today at the time of writing |

## Batch design

**Selected first batch: `V5-103`, `V5-043`, `V5-096` — one request each, 3 paid calls.** The
selection is decided; the batch itself still does not run until those three references are
confirmed and frozen.

* 3 calls takes the lifetime counter from 44 to **47 of 60** and the day from 1 to 4 of 30,
  leaving 13 calls for a later batch and for a repair round if a post fails technically.
* The three span the failure modes this round found: an incident anchor whose class cue appears
  only in the quote (`V5-103`), a headline where the violation word is a training topic
  (`V5-043`), and a matter whose anchor depends on a scope- and topic-gated conduct noun
  (`V5-096`, `suap`).
* `V5-028` is **deferred**: its substantive event is not representable by the existing five-class
  event-anchor taxonomy, and the proposed sixth class is not introduced in this milestone. A
  deferred post keeps its proposal; it is not scored and not replaced.
* `V5-030` and `V5-140` are held for a later batch — `V5-030` needs the empty-geography scoring
  treatment confirmed, and `V5-140` carries a resolver limitation (the concatenated
  `#BawasluGunungkidul` hashtag) that has to be settled first.
* One request per post, `max_attempts=1`: no repair re-ask, no seed retry, no mode fallback. A
  technical failure is reported as a failure, not retried into a different result.

If the first three show a systematic failure that a validator fix could address, stop and report;
do not spend the remaining calls on a second batch before that decision.

## Preflight — verified 2026-12-28, nothing sent

Read from the objects that own them by `scripts/prepare_c4_calibration_20261228.py --baseline`,
which reports `identifier_drift: {}` and empty `prompt_problems`, `preflight_problems`,
`selection_problems` and `leakage_problems`.

| Item | Verified state |
| --- | --- |
| Prompt / contract | `LAYER1_PROMPT_20261225_9` / `LAYER1_20261225_COMPACT_5`, wire `PHASE1_CONTEXT_20261225_C4` |
| Comparison | `C4_COMPARISON_20261228_2` |
| Anchor checks | `C4_ANCHOR_CHECKS_20261228_3` (vocabulary `C4_EVENT_ANCHOR_20261225_1`) |
| Date checks | `C4_DATE_CHECKS_20261228_2` |
| Geographic checks | `C4_GEO_CHECKS_20261228_1` |
| Resolver / aliases | `BAWASLU_GEO_RESOLVER_20261225_1` / `BAWASLU_GEO_ALIASES_20261225_1` |
| Identifier drift | none |
| Raw response diagnostics | on for every run — the canary passes `run_id`/`test_key`/`dataset_id` and the layer always writes `raw` and `raw_text` |
| Provider requests per post | 1 (`max_attempts=1`) |
| Retries / fallback | none — no repair re-ask, no seed retry, no mode fallback |
| Phase 2 | disabled |
| Reference labels in the request | none — no post key, fingerprint, stratum, label or ground-truth block appears in the assembled user message |
| V5-079 | unchanged: `FROZEN`, 12 fields, `content_fingerprint 1adcf378…`, not rescored |
| Lifetime paid usage | 44 of 60 used, 1 of 30 today — reconciled against the durable canary rows and the append-only audit rows the ceiling reads |

## Procedure, per post

```
docker compose --project-name app --project-directory "$BASE44_PROJECT_ROOT" \
  -f "$BASE44_CONFIG_ROOT/docker-compose.base44.yml" exec -T api \
  python scripts/c4_canary.py --key V5-103 --authorize-paid-request
```

The script prints `READY_NOT_SENT` with the full plan when `--authorize-paid-request` is
omitted, and refuses with `BLOCKED_GROUND_TRUTH_NOT_CONFIRMED`, `HOLDOUT_POST` or
`PREFLIGHT_ABORTED` before anything leaves the machine. Each run writes:

* the restricted diagnostic line (`run_id`, `test_key`, `dataset_id`, `raw_text`, `raw`,
  `validated`, diagnostics) in `/data/uploads/history`;
* the durable `BAWASLU_AI_TEST_SET_V5_C4_CANARY` row with the same `run_id`;
* the append-only paid-call audit row the lifetime ceiling reads.

Preserve the printed record for each post outside the repository. Never commit a raw or
validated answer, a post body or a scoring sheet.

## What is measured, per post

| Dimension | How it is read | Kept apart from |
| --- | --- | --- |
| Raw model accuracy | `raw` / `raw_text` against the confirmed reference, field by field | validated accuracy |
| Final validated accuracy | `validated` against the same reference | the raw answer |
| Deterministic corrections | every diagnostic whose code starts `C4_`, with its field, from-value and to-value | model error |
| Geographic-role consistency | `geo_checks` findings (`CONSTITUENCY_AS_INCIDENT`, `VENUE_AS_INCIDENT`, `INSTITUTION_AS_INCIDENT`, `ROLE_UNSUPPORTED`, `ROLES_CONFLATED`) against `role_raw` and `role` | role accuracy — the checks never change a role |
| Evidence support | every quote the answer relies on must be a verbatim part of the post (`unsupported_quotes`) | correctness — a grounded wrong answer is still wrong |
| Date interpretation | each date row's value, kind, precision and weekday consistency, and `incident_dates` | the event anchor |
| Event-anchor classification | `event_anchor.anchor_class` and `anchor_status`, plus `anchor_checks` pass/fail per check | the reported-via activity |
| Missing-information handling | the reference's `unknown_outcome.fields` against what the answer invented, omitted or marked unknown | relevance |
| Cost and latency | provider-reported input/output tokens, `duration_ms`, `cost_status` | — |

A field with no confirmed reference stays `NO_GROUND_TRUTH`; it is never counted as either a
match or a miss.

## Reporting rules

* Report per post and per field. With n = 6, give counts and name the posts, never a percentage
  presented as an accuracy estimate.
* Report raw and validated accuracy as two columns, with the deterministic corrections that
  explain the difference listed between them.
* A geographic-role warning is reported as a finding of the check, not as a model error, until a
  developer confirms whether the role was wrong.
* `cost_status: NOT_REPORTED_BY_PROVIDER` means no billed amount is claimed. Any dollar figure
  is an estimate at an explicit assumed rate, labelled as an assumption (the V5-079 run used
  6,618 input and 2,438 output tokens; ~$0.03 per post at $1.25/$10 per million is an
  assumption, so six posts is ~$0.20 assumed, not billed).

## Report template, per live result

Every post in the batch is written up under the same ten headings, in this order. The template
is fixed before the first request so a result cannot be reported under a friendlier structure
after the fact.

1. **Raw AI assessment** — the model's own answer as returned, with `raw_text` preserved.
2. **Final validated assessment** — the same answer after deterministic validation.
3. **Comparison against confirmed references** — per field, match / miss / `NOT_COMPARABLE`.
4. **Geographic accuracy and role attribution** — mention, `role_raw`, `role`, province and basis.
5. **Event-anchor accuracy** — class, value, `anchor_status` and each anchor check's verdict.
6. **Relevance and violation screening** — the two screening fields, against the reference.
7. **Date extraction** — value, kind, precision, weekday consistency and `incident_dates`.
8. **Evidence support and hallucinations** — every quote checked verbatim against the post.
9. **Warning-only diagnostics** — findings of the checks, kept apart from model error.
10. **Token usage, latency and estimated cost** — provider-reported tokens, `duration_ms`,
    `cost_status`. A dollar figure is an estimate at a stated assumed rate, never a billed amount.

Rules that apply to every result:

* a structured `unknown_outcome` reference is `NOT_COMPARABLE` against the answer's boolean flag;
  it is reported in its own block and excluded from the scored denominator;
* no accuracy percentage is reported for a field without a confirmed reference, and with n = 3
  a count with the posts named replaces any rate;
* a geographic-role warning is a finding of the check until a developer says the role was wrong;
* a technical failure is reported as a failure with its raw text kept, never retried.

## How V5-079 is used

V5-079 is the **regression example only**:

* it is re-run, or its preserved record re-read, to check that a change did not move a known
  result — the same prompt, contract and checks must reproduce the same deterministic
  corrections and the same anchor rejection;
* it is **never** counted as independent evidence of generalisation, because it has been
  inspected, reviewed and discussed, and one confirmed post cannot represent unseen posts;
* its preserved record is not rescored, and its frozen reference is not edited.

## Out of scope for this evaluation

No prompt tuning, no schema or validator change, no new anchor class, no resolver change, no
C5 work, no holdout post, no Human Review / Command Center / Case Management integration, no
merge or Render deployment. Any correction the batch suggests is written up as a proposal and
waits for approval.

## Stop conditions

* an identifier drift or a preflight problem before the batch: stop, fix nothing in a hurry;
* a provider rejection or truncation: report it, keep the raw text, do not retry;
* the lifetime or daily ceiling refusing a reservation: stop the batch and report where it
  stopped;
* a result that suggests the reference itself is wrong: stop scoring and put the post back to
  the developer rather than adjusting the reference to fit the model.
