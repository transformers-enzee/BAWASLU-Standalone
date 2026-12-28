# C4 date representation — implementation (2026-12-28)

Implements the approved correction from `C4-DATE-REPRESENTATION-PROPOSAL-20261228.md` as
`C4_DATE_CHECKS_20261228_1`, on `feat/dev1-intelligence-engine` only. No provider request was
made, no prompt or strict JSON Schema text changed, the frozen V5-079 reference is byte-identical
and the recorded canary result is untouched.

**This correction makes source-supported date forms representable. It does not make the model
better at reporting them.** The weekday-only omission described in §7 of the proposal stays
open: the validator no longer rejects a weekday the model reports, and still cannot supply one
it omits.

## 1. What changed, and only this

| File | Change |
| --- | --- |
| `backend/app/assessment_context_c4_20261225.py` | `DATE_CHECKS_VERSION`, `DATE_PRECISIONS`, `WEEKDAYS`, `WEEKDAY_ONLY_EXCLUDED`, `WEEKDAY_ORDER`, `_split_weekday`, `parse_c4_date`, `supported_incident_dates`; `_date_row` uses `parse_c4_date` and records `C4_DATE_WEEKDAY_MISMATCH`; the validated context carries `date_checks_version`; `identifiers()` gains `date_checks` |
| `backend/app/assessment_layer1_c4_20261225.py` | `EXPECTED_DATE_CHECKS`; the preflight loads `date_checks` from the live module and fails on drift |
| `backend/app/ai_test_set_c4_20261225.py` | the cache identity names `date_checks` (a cached validated answer must not be reused under a different date-checks version), the preflight compares it, and a run report records it |
| `backend/scripts/c4_canary.py` | `EXPECTED["date_checks"]`, the plan, the run record and the durable history report carry `date_checks_version` |
| `backend/tests/test_c4_date_representation_20261228.py` (new) | the 13 fixtures, the parser/version/preflight assertions, and the frozen V5-079 pipeline checks |
| `backend/tests/fixtures/c4_date_representation_fixtures_20261228.json` (new) | the 13 synthetic date fixtures |
| `backend/tests/fixtures/c4_date_fixtures_20261228.json` | D-06 and D-09 move from "unrepresentable" to the corrected expectations |
| `backend/tests/test_c4_offline_calibration_20261228.py` | the two D-06/D-09 assertions and the identifier assertion follow the correction |
| `docs/architecture/C4-DATE-REPRESENTATION-PROPOSAL-20261228.md` | status header; the one approved deviation from the proposal's §4/§5 is named |

`assessment_context_c3_20261225.parse_source_date` is **not** modified. C3, C2 and C1 are
untouched, and `parse_c4_date` delegates the calendar portion to C3's parser, so a form C3 reads
is read here identically.

## 2. Parser behaviour

`parse_c4_date(value, quote)` accepts a value only when it is a verbatim part of its quote.

| Source form | Result |
| --- | --- |
| `Rabu, 20 Maret 2024` | `iso 2024-03-20`, `precision DAY`, `weekday WEDNESDAY`, `weekday_consistent true` |
| `Selasa` | `iso ""`, `precision WEEKDAY`, `weekday TUESDAY` — no calendar date is inferred |
| `20 Maret 2024` | `iso 2024-03-20`, `precision DAY`, no `weekday` key |
| `Maret 2024` | `iso 2024-03`, `precision MONTH` |
| `2024` | `iso 2024`, `precision YEAR` |
| `20 Maret` (no year) | rejected — unchanged |
| `kemarin` | rejected — unchanged |
| `Selasa, 20 Maret 2024` when the post says only `Selasa` | rejected — the value is not verbatim in its quote |

`minggu` is accepted only as a prefix: alone it is the ordinary word for "week". `ahad` is
unambiguous and accepted both ways. English weekday names are read too, from the same table.

## 3. Canonical representation

A kept row is `{value, quote, kind, iso, precision}` plus, when the source states a weekday,
`weekday` and — for a `DAY` precision — `weekday_consistent`. `precision` gains one value,
`WEEKDAY`, and no existing value changes. `value` and `quote` stay the source's own words.

A weekday that contradicts its calendar date is **reported, not repaired**: both parts are kept
as written, `weekday_consistent` is `false`, and `C4_DATE_WEEKDAY_MISMATCH` is recorded with the
parsed `iso` and the stated weekday. Nothing is silently corrected, so the expression is never
presented as unambiguously validated.

## 4. No semantic reclassification

The approved instruction forbids rewriting a predicted kind so a date fits the canonical shape.
The proposal's `C4_WEEKDAY_NOT_AN_INCIDENT_DATE` demotion is therefore **not** implemented.

* A weekday-only `INCIDENT_DATE` keeps `INCIDENT_DATE` in `dates` and is **not** demoted to
  `OTHER_DATE`. `C4_INCIDENT_DATE_UNSUPPORTED` (reason `WEEKDAY_ONLY`) is recorded instead.
* A `PUBLICATION_DATE` is never rewritten to `STATEMENT_DATE`, a hearing date is never made an
  incident date, and no incident date is manufactured from publication metadata.
* `incident_dates` — the derived field downstream code reads as the incident's calendar date —
  now contains only an `INCIDENT_DATE` row with a resolved `iso` and no contradictory weekday.
  An unsupported row is excluded from that derived field with `C4_INCIDENT_DATE_UNSUPPORTED`
  (reason `WEEKDAY_ONLY`, `WEEKDAY_MISMATCH` or `NO_ISO`) and stays in `dates` as the model
  gave it.
* The evidence-based demotions the contract already had are unchanged: a date quoted from a
  statement, a hearing or a bare election reference, or attached to a proposed action, is still
  demoted with `C4_STATEMENT_DATE_AS_INCIDENT`, `C4_HEARING_DATE_AS_INCIDENT`,
  `C4_GENERIC_REFERENCE_DATE` or `C4_PROPOSED_ACTION_INCIDENT_DATE`.

## 5. Version

The current version is `C4_DATE_CHECKS_20261228_2`; §9 records the bracketed form that advanced
it from `_1`. Everything below applies to both versions.

`DATE_CHECKS_VERSION`, recorded as:

* `identifiers()["date_checks"]` on the C4 context module and through the execution layer;
* `context["date_checks_version"]` in every validated context, which is what the restricted
  diagnostic record stores as its `validated` material;
* the canary preflight (`EXPECTED_DATE_CHECKS`, plan, drift report), the canary record, and the
  durable run history report;
* the C4 test-set cache identity and run report identifiers.

Earlier C4 runs keep their own recorded identifiers and comparison results; nothing is
re-scored or rewritten. Because the date-checks version is part of the cache identity, an answer
cached under an older version is not reused as if the new checks had produced it.

## 6. Fixtures

Thirteen synthetic cases (`R-01`…`R-13`) cover: a full Indonesian date with its weekday, a
weekday alone, a date with no weekday in the post, a contradictory weekday, two dates for two
events, a publication date labelled as the incident date, a hearing date labelled as the
incident date, a month-and-year partial date, a day-and-month date with no year, a post stating
no date, a relative word, an invented value the post does not contain, and a weekday-only
incident date.

Each case asserts the kept kinds, the canonical fields, the demotions, the recorded diagnostic
codes and the rejected values. `test_no_date_kind_is_rewritten_to_make_a_form_fit` asserts that
the only rewrites in the whole set are the two evidence-based demotions, and that no row becomes
`OTHER_DATE`.

**These fixtures are not accuracy evidence.** Every post is synthetic, every row is written by
hand, and no provider is called.

## 7. The frozen V5-079 reference

The reference is unchanged and still names `Rabu, 20 Maret 2024` as `EVENT_DATE` and `Selasa` as
`HEARING_DATE`. Both rows now pass through `_date_row`, `demote_incident_dates` and the derived
`incident_dates`, and the canary's `dates` comparison over `{value, kind}` reports `MATCH` for a
faithful answer. `incident_dates` stays empty: neither row is an incident date, which is what the
reference says.

## 8. Remaining limitations

* **The prompt-level omission is unresolved.** The prompt already forbids adding a day, a month
  or a year, and the schema already allows a weekday. A model may still omit a weekday-only
  reference entirely; the validator can no longer reject one, but it cannot supply one either.
  A one-line prompt clarification would be its own prompt-version bump and is not part of this
  change.
* **Exact-string comparison is unchanged.** `_compare` still compares `{value, kind}` exactly, so
  an equivalent rendering (`20/3/2024` for `20 Maret 2024`) still scores differently. Changing
  that would retroactively re-score recorded results.
* **A contradictory weekday is reported, not rejected.** A reviewer may prefer rejection; that
  is a one-line change of the diagnostic into a refusal, and it is left as the source disagrees
  rather than the validator guessing which part is wrong.
* **A weekday-only row may still carry any kind except the derived incident date.** Whether a
  weekday alone should ever be an `EVENT_DATE` is a policy question the frozen labels do not
  settle.
* **`minggu` alone is not a date.** Where a post means Sunday by the bare word, the row is
  rejected; the ambiguity is resolved in favour of the common noun.
* **A weekday/date mismatch inside a quote still cannot be checked against the post's own
  publication date.** The check is internal to the expression the source writes.

## 9. The bracketed weekday form — `C4_DATE_CHECKS_20261228_2`

An Indonesian post often writes the weekday and the date with the date in brackets:

> … di Gedung MK, Jakarta, **Rabu (23/9/2026)** malam.

Measured on `C4_DATE_CHECKS_20261228_1`, that expression was unrepresentable:

| Probe | Result before |
| --- | --- |
| `_split_weekday("Rabu (23/9/2026)")` | `("WEDNESDAY", "(23/9/2026)")` — the weekday is read |
| `parse_source_date("(23/9/2026)", quote)` | `None` — C3 reads no bracketed form |
| `parse_c4_date("Rabu (23/9/2026)", quote)` | `None` → the row is rejected as `C4_DATE_REJECTED` |

The comma form worked, the bracketed form did not, so a reference had to record the bare
`23/9/2026` and silently drop the weekday the post states — the same class of loss the earlier
correction was made to stop.

**The extension.** `_unbracketed()` removes brackets only when they wrap the *whole* remainder,
and `parse_c4_date` hands the bare form to C3's parser. Nothing else changes: C3's
`parse_source_date` is still untouched and still reads no bracketed form, and the value must
still be a verbatim part of its quote.

| Source form | Result |
| --- | --- |
| `Rabu (23/9/2026)` | `iso 2026-09-23`, `precision DAY`, `weekday WEDNESDAY`, `weekday_consistent true` |
| `Rabu, 23/9/2026` | identical to the line above |
| `(23/9/2026)` | `iso 2026-09-23`, `precision DAY`, no `weekday` key |
| `Rabu (24/9/2026)` | `iso 2026-09-24`, `weekday WEDNESDAY`, `weekday_consistent false`, `C4_DATE_WEEKDAY_MISMATCH` |
| `Rabu` (the bracketed date sits elsewhere in the quote) | `precision WEEKDAY`, `iso ""` — the date is not borrowed |
| `kemarin (23/9/2026)` | rejected — a relative word is still not a stated date |
| `(23/9/2026) malam` | rejected — the brackets do not wrap the whole remainder |
| `Rabu (23/9/2026)` when the quote says only `Rabu malam` | rejected — not source-supported |

**Fixtures.** `R-14`…`R-18` were added to
`backend/tests/fixtures/c4_date_representation_fixtures_20261228.json` (now eighteen cases,
fixture version `_2`): the bracketed form with a consistent weekday, one with a contradictory
weekday, a bracketed date with no weekday, a relative word with a bracketed date, and a
bracketed value the post never states.

**Version.** `DATE_CHECKS_VERSION = "C4_DATE_CHECKS_20261228_2"`, propagated to
`EXPECTED_DATE_CHECKS`, the C4 preflight drift check, the cache identity (which now also names
`anchor_checks`), the canary `EXPECTED`, its plan and record, the durable history report and the
calibration baseline. A run made under `_1` keeps its own recorded version.

**The reference this unblocks.** `V5-028` writes its hearing date as `Rabu (23/9/2026)`. The
proposed reference now carries that expression as the source writes it, and it parses to
`2026-09-23` / `DAY` / `WEDNESDAY` / consistent, with no weekday lost. The proposed reference is
still PROPOSED: this makes the representation reachable, it does not confirm the label.
