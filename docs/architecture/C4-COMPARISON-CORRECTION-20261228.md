# C4 comparison correction — `unknown_outcome` (2026-12-28)

Implements the comparison fix the calibration round had recorded as an open harness finding, as
`C4_COMPARISON_20261228_2`, on `feat/dev1-intelligence-engine` only. No provider request was
made, the prompt, schema, resolver, anchor vocabulary and date checks are unchanged, the frozen
V5-079 reference is byte-identical, and the preserved V5-079 canary result keeps its own numbers.

## 1. The finding, reproduced before the change

The canary compared the reference's `unknown_outcome` object with the answer's boolean flag by
serialising both and comparing the strings. Measured on the unmodified code:

```
_compare({"unknown_outcome": {"provinces": [], "fields": ["kabupaten_kota",
                                                          "incident_location",
                                                          "incident_date"]}},
         {"unknown": False})
-> [{"field": "unknown_outcome", "status": "MISMATCH", ...}]
```

The preserved V5-079 canary row records exactly that, so every structured reference would have
scored a guaranteed miss on the field regardless of the answer. It was a measurement artefact,
not a model error.

## 2. What each representation actually says

The review spec allows both shapes (`ai_test_set_v5_review_20261225.FIELD_GUIDE`:
`{"provinces": [...], "fields": [...]} or true/false`). They are not interchangeable.

| Representation | Meaning | Counterpart in the validated answer |
| --- | --- | --- |
| `true` / `false` | the post's outcome as a whole is undetermined / determined | yes — the canary's `unknown` flag, `True` when the answer identified no province |
| `{"provinces": [...]}` | which province identities the post leaves unknown | **none** — the answer carries no per-province unknown list |
| `{"fields": [...]}` | which label fields the post cannot determine | **none** — the answer carries no per-field unknown list |

So a boolean reference states the same proposition as the flag and can be scored against it. A
structured reference states something the answer never states, and nothing in the answer can be
compared with it. Expanding the flag into `fields` would invent the reference's content;
comparing the object with the flag produces a miss that measures the harness.

## 3. The corrected rules

`backend/app/c4_comparison_20261228.py`:

| Reference shape | Result | Scored dimensions |
| --- | --- | --- |
| boolean, flag present | `MATCH` / `MISMATCH` on `outcome_unknown` | 1 |
| boolean, flag absent | `NOT_COMPARABLE` — never a `MATCH` for missing information | 0 |
| `{provinces, fields}` | `NOT_COMPARABLE`, one row per dimension with its reason | 0 |
| `{…, extra}` | `NOT_COMPARABLE`, the extra dimension named as uncarried | 0 |
| `{fields}` only | `NOT_COMPARABLE`; the omitted dimension is reported as not stated, not assumed | 0 |
| string, list, number, `null`, a dict of unknown keys | `NOT_COMPARABLE` — incompatible representation | 0 |

Every row carries `comparison_version`. `NOT_COMPARABLE` is deliberately distinct from both
`MATCH` and `MISMATCH`: the reference's field list was never checked, and the answer never made
the claim.

## 4. The scored denominator

`comparison.score(checks)` reports `fields`, `scored_fields`, `scored_dimensions`, `matched`,
`mismatched`, `not_comparable` and `no_ground_truth`. Only rows that carry a verdict count.

For a full eight-field reference:

| Reference | `fields` | `scored_fields` | `scored_dimensions` |
| --- | --- | --- | --- |
| boolean `unknown_outcome` | 8 | 8 | 8 |
| structured `unknown_outcome` | 8 | **7** | **7** |

A field with no reference label is `NO_GROUND_TRUTH` and is counted in neither, as before. The
denominator is therefore stated by the record rather than inferred from a list length, which is
what makes a structured reference readable: it is scored on seven fields and the eighth is
named as not comparable.

## 5. Where the version travels

| Location | What it carries |
| --- | --- |
| `backend/app/c4_comparison_20261228.py` | `COMPARISON_VERSION = "C4_COMPARISON_20261228_2"` |
| `backend/scripts/c4_canary.py` | `plan["comparison_version"]`, `record["comparison_version"]`, `report["comparison_version"]`, `report["score"]`, and the durable history report |
| `backend/app/c4_calibration_20261228.py` | `baseline()["comparison_version"]` |

The comparison version is not a model-facing identifier, so it is recorded beside the
identifiers rather than inside `identifiers()`; the preflight drift check stays about the objects
a request uses.

## 6. Historical results are preserved, not re-scored

* The preserved canary record `/data/uploads/v5-review/c4_canary_V5-079_20261228.json` has no
  `comparison_version` and no `score` key, and its `unknown_outcome` row is still `MISMATCH`.
  `test_c4_comparison_20261228.py` asserts that, and asserts that the same answer compared under
  the corrected definition is `NOT_COMPARABLE`.
* The durable run row `BAWASLU_AI_TEST_SET_V5_C4_CANARY` v1 keeps its own report unchanged.
* The frozen V5-079 labels are byte-identical: content fingerprint
  `1adcf378…`, label fingerprint `c52fca58…`.
* `docs/architecture/C4-CANARY-V5-079-RESULT-20261228.md` still reports 4 match / 4 mismatch, with
  `unknown_outcome` labelled a comparison artefact. That reading is now the harness's, and the
  score is unchanged.

## 7. What this does not fix

* **The field list is still unverifiable.** A structured reference's `fields` cannot be scored
  until the answer carries a per-field unknown list, which would be a schema and prompt change.
  Until then the field is reported, never scored. A batch run will show `unknown_outcome` as
  `NOT_COMPARABLE` for every post whose reference uses the structured shape.
* **`unresolved_ambiguity` remains uncompared.** It is a reviewer's free-text note and has no
  counterpart in the answer.
* **No accuracy claim.** Nothing here measures a model. It changes how a recorded answer would
  be read, and only for runs made from now on.
