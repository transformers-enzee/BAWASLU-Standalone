# C4 date representation and classification — proposal (2026-12-28)

**Status: approved and implemented** on `feat/dev1-intelligence-engine` as
`C4_DATE_CHECKS_20261228_1`, with one deliberate change to §4 and §5 below: a weekday-only
row is **not** demoted to `OTHER_DATE`. The approved instruction forbids reclassifying an
AI-predicted kind to make a date fit the canonical shape, so the row keeps its predicted kind
and is reported instead. See `C4-DATE-REPRESENTATION-20261228.md` for what was built.

Analysis only. Nothing here is implemented: the parser, the schema, the validator, the scoring,
the frozen V5-079 reference and every recorded canary result are unchanged. No provider was
called.

## 1. The pipeline, stage by stage

| # | Stage | Component | Can it express the frozen answers? |
| --- | --- | --- | --- |
| 1 | Source text | `ai_test_set_v5_dataset.json`, V5-079 | Yes — the post writes `Rabu, 20 Maret 2024` and `Selasa` verbatim |
| 2 | Model output schema | `wire_schema()` / `strict_wire_schema()`, `dates.items` = `{value, quote, kind}`, `kind` enum `DATE_KINDS` | **Yes.** `EVENT_DATE` and `HEARING_DATE` are both in the enum; the row carries the source wording and nothing derived. No schema change is needed for representability |
| 3 | Extraction and parsing | `assessment_context_c4_20261225._date_row` → `assessment_context_c3_20261225.parse_source_date` | **No.** The parser uses `re.fullmatch` over four shapes: ISO, `d/m/yyyy`, `d Month yyyy`, `Month yyyy`, `yyyy`. A weekday prefix breaks the full match, and a weekday alone matches nothing |
| 4 | Deterministic validation | `_date_row` raises when `parse_source_date` returns `None`; `demote_incident_dates` then re-kinds rows | **No.** Both references are rejected with `C4_DATE_REJECTED`, so neither row survives to be compared |
| 5 | Canonical representation | `_day()` → `{iso, precision}`; `parse_source_date` → `DAY`/`MONTH`/`YEAR` | **No.** There is no canonical form for a weekday, and no `precision` that means "weekday only". A weekday attached to a full date is silently dropped even when the date parses |
| 6 | Ground-truth comparison | `c4_canary._actual` reports `[{value, kind}]`; `_compare` does exact JSON equality on that list | **Yes for the reference, but brittle.** The canonical form is never scored, so the score depends on the exact source spelling the model copies |

Measured on the frozen post:

| Input | Today |
| --- | --- |
| `Rabu, 20 Maret 2024` as a date row | `C4_DATE_REJECTED` |
| `Selasa` as a date row | `C4_DATE_REJECTED` |
| Both frozen expected dates in one context | `dates: []`, two `C4_DATE_REJECTED` → the recorded `dates` check cannot be anything but `MISMATCH` |
| `20 Maret 2024` (the model's actual answer) | accepted, `iso 2024-03-20`, `precision DAY` |
| `Maret 2024` | accepted, `iso 2024-03`, `precision MONTH` |
| `20 Maret` (no year) | rejected — correct, no inference |
| `kemarin` | rejected — correct, no inference |
| `Selasa, 20 Maret 2024` when the post says only `Selasa` | rejected — the value is not verbatim in the post, so invention is already structurally impossible |

**Confirmed root causes, in order of blame:**

1. **Deterministic parsing.** `parse_source_date` has no weekday-prefixed form and no
   weekday-only form. This is what rejects both references.
2. **Canonical representation.** The row contract is `{iso, precision}` with precision
   `DAY`/`MONTH`/`YEAR`. A weekday-only reference has no day, no month and no year, so even a
   parser that read `Selasa` would have nothing valid to return; and a parsed
   `Rabu, 20 Maret 2024` would lose the weekday it came with.
3. **Scoring sensitivity (not a blocker).** Comparison is exact string equality over
   `{value, kind}`. The frozen value is the source wording, so a faithful answer copies the
   weekday prefix and matches; the recorded answer wrote `20 Maret 2024` and did not. The
   scoring logic can represent the expected answer — it is strict about rendering, not unable.

The schema is not at fault. The prompt is not at fault either: `DATE_NOTE` already says "Keep
the post's own form in value. Do not add a day, a month or a year the post does not state."

## 2. The two references

The frozen V5-079 contract (`expected` in the private record) is exactly:

```json
"dates": [{"value": "Rabu, 20 Maret 2024", "kind": "EVENT_DATE"},
          {"value": "Selasa", "kind": "HEARING_DATE"}]
```

**Reference A — `Rabu, 20 Maret 2024`, `EVENT_DATE`.** Source: "KPU sudah menetapkan hasil
Pemilu 2024 dalam Surat Keputusan KPU pada Rabu, 20 Maret 2024." The calendar is consistent:
20 March 2024 is a Wednesday. The weekday is redundant information attached to a complete
date, so it must never block the parse, and the canonical day is `2024-03-20`.

**Reference B — `Selasa`, `HEARING_DATE`.** Source: "ujar Bagja di ruang sidang, Kantor
Bawaslu RI, Jakarta, Selasa." No calendar date is stated anywhere for that hearing, so no day
may be inferred. The weekday is the whole evidence and must survive as a weekday, not become
`2024-03-19` and not be dropped.

## 3. What the representation must hold

| Case | Representable today | Minimal addition |
| --- | --- | --- |
| Full calendar date | Yes (`DAY`) | — |
| Calendar date with weekday prefix | Parsed only after the prefix is stripped | `weekday` on the row |
| Weekday-only reference | **No** | `precision: WEEKDAY`, `iso: ""`, `weekday` |
| Partial date (month+year, year) | Yes (`MONTH`, `YEAR`) | — |
| Unknown date | Yes (row rejected, `dates: []`) | — |
| Multiple dates, distinct events | Yes (one row per date, own `kind`) | — |

The correction belongs in **deterministic parsing and canonical representation together**, and
in nothing else. The wire schema, the `kind` enum and the ground-truth contract already carry
everything the model must say; the derived fields are the validator's business.

## 4. Proposed code-level change (pseudocode, C4 module only)

`parse_source_date` is C3's and is shared with C3, so it is left byte-identical. The C4 module
gains a weekday-aware wrapper and calls it from `_date_row`.

```python
DATE_CHECKS_VERSION = "C4_DATE_CHECKS_20261228_1"

WEEKDAYS = {"senin": "MONDAY", "selasa": "TUESDAY", "rabu": "WEDNESDAY",
            "kamis": "THURSDAY", "jumat": "FRIDAY", "jum'at": "FRIDAY",
            "sabtu": "SATURDAY", "minggu": "SUNDAY", "ahad": "SUNDAY",
            "monday": "MONDAY", ... }          # English names, same table
WEEKDAY_ONLY_EXCLUDED = {"minggu"}             # "minggu" alone is usually "week", not Sunday

def _split_weekday(text):
    """(weekday or "", remainder or None) for a weekday-prefixed or weekday-only value."""
    match = re.fullmatch(r"([A-Za-z']+),?\s+(.+)", text)      # "Rabu, 20 Maret 2024"
    if match and match[1].casefold() in WEEKDAYS:
        return WEEKDAYS[match[1].casefold()], match[2]
    if text.casefold() in WEEKDAYS and text.casefold() not in WEEKDAY_ONLY_EXCLUDED:
        return WEEKDAYS[text.casefold()], None                # "Selasa"
    return "", text

def parse_c4_date(value, quote):
    """A source-verbatim date -> canonical fields, or None. Never invents a day."""
    text = str(value or "").strip()
    if not text or not isinstance(quote, str) or text not in quote:
        return None
    weekday, rest = _split_weekday(text)
    if rest is None:
        return {"iso": "", "precision": "WEEKDAY", "weekday": weekday}
    parsed = parse_source_date(rest, quote)
    if parsed is None:
        return None
    out = dict(parsed)
    if weekday:
        out["weekday"] = weekday
        if out["precision"] == "DAY":
            if WEEKDAYS_OF[date.fromisoformat(out["iso"]).weekday()] != weekday:
                out["weekday_consistent"] = False
    return out
```

`_date_row` calls `parse_c4_date` instead of `parse_source_date`, and records
`C4_DATE_WEEKDAY_MISMATCH` when `weekday_consistent` is `False` — the row is **kept**, because
the source itself is what disagrees and the validator reports rather than repairs.

`demote_incident_dates` gains one rule: a `WEEKDAY` row is never an incident date, so an
`INCIDENT_DATE` weekday-only row is demoted to `OTHER_DATE` with
`C4_WEEKDAY_NOT_AN_INCIDENT_DATE`. That keeps `incident_dates` free of empty `iso` values.

Nothing else changes: `DATE_KINDS`, the wire and strict schemas, `MAX_DATES`, the anchor checks,
geography, and `parse_source_date` itself.

**Version recording.** `DATE_CHECKS_VERSION` joins `identifiers()` as `date_checks`, every
validated context carries `date_checks_version`, the C4 preflight loads and drift-checks it
(`EXPECTED_DATE_CHECKS`), and the canary plan and record carry it. Runs made before this change
keep their own recorded identifiers and comparison results, so they stay reproducible.

## 5. Proposed regression fixtures (drafted, not written)

| # | Source evidence | Kind | Raw value | Canonical | Outcome |
| --- | --- | --- | --- | --- | --- |
| 1 | "…pada Rabu, 20 Maret 2024." | `EVENT_DATE` | `Rabu, 20 Maret 2024` | `2024-03-20`, `DAY`, `WEDNESDAY` | kept |
| 2 | "…Jakarta, Selasa." | `HEARING_DATE` | `Selasa` | `iso ""`, `WEEKDAY`, `TUESDAY` | kept, no date invented |
| 3 | "…pada Rabu, 20 Maret 2024." | `EVENT_DATE` | `20 Maret 2024` | `2024-03-20`, `DAY`, no `weekday` key | kept, unchanged |
| 4 | "…pada Rabu, 21 Maret 2024." (21 March 2024 is a Thursday) | `EVENT_DATE` | `Rabu, 21 Maret 2024` | `2024-03-21`, `DAY`, `weekday_consistent false` | kept, `C4_DATE_WEEKDAY_MISMATCH`, not repaired |
| 5 | two dates, two events | `INCIDENT_DATE` + `HEARING_DATE` | `12 April 2023`, `7 September 2023` | both `DAY` | both kept, kinds separate |
| 6 | "Bawaslu merilis laporan … 5 Januari 2024." labelled incident | `INCIDENT_DATE` | `5 Januari 2024` | `2024-01-05`, demoted | `STATEMENT_DATE`, `C4_STATEMENT_DATE_AS_INCIDENT` |
| 7 | "Sidang lanjutan … 7 September 2023." labelled incident | `INCIDENT_DATE` | `7 September 2023` | `2023-09-07`, demoted | `HEARING_DATE`, `C4_HEARING_DATE_AS_INCIDENT` |
| 8 | "…pada Maret 2024." | `EVENT_DATE` | `Maret 2024` | `2024-03`, `MONTH` | kept |
| 9 | "…pada 20 Maret." | `EVENT_DATE` | `20 Maret` | none | rejected, unresolved |
| 10 | a post stating no date | — | — | — | `dates: []`, no diagnostic |
| 11 | "kemarin" | `STATEMENT_DATE` | `kemarin` | none | rejected, unresolved |
| 12 | post says only `Selasa`; answer says `Selasa, 20 Maret 2024` | `HEARING_DATE` | invented value | — | rejected: value not verbatim in the post |
| 13 | weekday-only labelled incident | `INCIDENT_DATE` | `Selasa` | `iso ""`, `WEEKDAY` | demoted to `OTHER_DATE`, `C4_WEEKDAY_NOT_AN_INCIDENT_DATE` |

Fixtures D-06 and D-09 in `c4_date_fixtures_20261228.json` currently assert the defect
("unrepresentable, rejected"); they move to the corrected expectations when this is implemented.

## 6. Compatibility and regression risk

| Area | Effect |
| --- | --- |
| C4 wire and strict schema | Unchanged. `{value, quote, kind}` with the same `kind` enum already covers both references |
| Recorded canary results | Unchanged. The stored V5-079 record keeps its own comparison and identifiers; it is not re-scored or rewritten |
| Identifiers | One new key (`date_checks`); contract, prompt, resolver, anchor vocabulary and anchor checks untouched. Preflight drift check and canary `EXPECTED` must learn the new key in the same change |
| Ground-truth comparison | **Recommend no change.** Exact equality over `{value, kind}` still matches a faithful answer that copies the source wording, which is what the contract asks for. A normalised comparison would re-score the earlier `MISMATCH` as a match and is a separate, versioned decision |
| C1 / C2 / C3 | None. `parse_source_date` is untouched; `v3_c2_benchmark` reads C2/C3 rows only |
| Geographic and anchor validation | None. Both run on separate paths and read `row["kind"]` only |
| Existing C4 date rows | Byte-identical: `weekday` appears only when the source states a weekday, and `precision` gains a value rather than changing one |

## 7. Prompt

**Not necessary for representability** — the schema already allows both rows and the prompt
already forbids adding a day, a month or a year. A one-line clarification is *recommended
later*, as its own prompt version bump: "a weekday the post states is a date reference; report
it as the post writes it, and never supply the day it falls on." Without it the model may keep
omitting weekday-only references, which the validator will no longer reject but also cannot
supply.

## 8. Remaining ambiguities

* `Selasa` in V5-079 is attached to a statement made in a hearing room. The frozen label is
  `HEARING_DATE`; a model could reasonably say `STATEMENT_DATE`. The validator's `sidang` cue
  demotes an incident-labelled row to `HEARING_DATE`, but the hearing-versus-statement choice
  stays the model's.
* `minggu` alone usually means "week", so it is excluded as a weekday-only value and accepted
  only as a prefix. `ahad` is unambiguous and accepted both ways.
* A weekday that contradicts its date is reported, not rejected. A reviewer may prefer
  rejection; that is a one-line change of the diagnostic into a rejection.
* A weekday-only row may carry any kind except `INCIDENT_DATE`. Whether a weekday alone should
  ever be an `EVENT_DATE` is a policy question the frozen labels do not settle.
* Exact-string comparison still penalises equivalent renderings (`20/3/2024` versus
  `20 Maret 2024`). Left as is deliberately, to keep historical results reproducible.
