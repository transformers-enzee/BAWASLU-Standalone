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

**Proposed first batch: `V5-103`, `V5-043`, `V5-028` — one request each, 3 paid calls.** This is
a proposed batch, not an authorisation: it runs only after those three references are confirmed
and frozen.

* 3 calls takes the lifetime counter to **47 of 60** and the day from 1 to 4 of 30, leaving 13
  calls for a later batch and for a repair round if a post fails technically.
* The three are chosen to span the failure modes this round found: an incident anchor whose
  class cue appears only in the quote (`V5-103`), a headline where the violation word is a
  training topic (`V5-043`), and a matter the deterministic anchor checks cannot represent at
  all because of a cue-morphology gap (`V5-028`). One of the three is therefore expected to
  produce an anchor-class miss caused by validation, not by the model; it is reported as such.
* The other three confirmed posts (`V5-030`, `V5-096`, `V5-140`) are held for a second batch:
  `V5-030` needs the empty-geography scoring treatment confirmed, and `V5-096` and `V5-140` each
  carry a reference decision the developer has to settle first.
* **Updated 2026-12-28:** `V5-096` is now fully representable (the base-form noun `suap` is a
  conduct cue under `C4_ANCHOR_CHECKS_20261228_3`), while `V5-028`'s anchor class is confirmed
  unrepresentable by the five-class taxonomy. `C4-CALIBRATION-CONFIRMATION-20261228.md` §5 offers
  `V5-103`, `V5-043`, `V5-096` as the alternative first batch, so that every scored field is
  meaningful; the choice is the developer's, and the batch stays 3 calls either way.
* One request per post, `max_attempts=1`: no repair re-ask, no seed retry, no mode fallback. A
  technical failure is reported as a failure, not retried into a different result.

If the first three show a systematic failure that a validator fix could address, stop and report;
do not spend the remaining calls on a second batch before that decision.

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
