# C4 independent calibration — preparation and diagnostic readiness (2026-12-28)

Milestone 5 of the C4 line, on `feat/dev1-intelligence-engine`. It prepares an evaluation of
C4's updated semantic behaviour on calibration posts that have never been evaluated, and it
sends **no provider request**: no paid call was made, no prompt, schema, validator, resolver or
frozen reference was changed, and the 120-post holdout was not read.

The four completed milestones this baseline freezes:

| Milestone | Identifier |
| --- | --- |
| Conduct-class validation | `C4_ANCHOR_CHECKS_20261228_2` |
| Date representation | `C4_DATE_CHECKS_20261228_1` |
| Geographic-role diagnostics | `C4_GEO_CHECKS_20261228_1` |
| C4 prompt | `LAYER1_PROMPT_20261225_9` |

## 1. The frozen baseline

Recorded by `scripts/prepare_c4_calibration_20261228.py --baseline` into
`/data/uploads/v5-review/c4-calibration-20261228/c4_baseline_20261228.json` — outside the
repository, with the counters and the reference fingerprint it belongs with.

| Item | Value |
| --- | --- |
| Contract | `LAYER1_20261225_COMPACT_5` |
| Wire contract | `PHASE1_CONTEXT_20261225_C4` |
| Prompt | `LAYER1_PROMPT_20261225_9` |
| Resolver / aliases | `BAWASLU_GEO_RESOLVER_20261225_1` / `BAWASLU_GEO_ALIASES_20261225_1` |
| Anchor vocabulary | `C4_EVENT_ANCHOR_20261225_1` |
| Anchor / date / geo checks | `C4_ANCHOR_CHECKS_20261228_2` / `C4_DATE_CHECKS_20261228_1` / `C4_GEO_CHECKS_20261228_1` |
| Schema | `PHASE1_CONTEXT_20261225_C4` in both the object and the strict enum; 4 anchorable classes, 3 anchor statuses, 6 date kinds; strict schema problems `[]` |
| Schema mode | `JSON_OBJECT` in this environment (`BAWASLU_LAYER1_STRICT_SCHEMA` unset); the canary switches the process to `STRICT_JSON_SCHEMA` before it prepares a request |
| Provider | `OPENAI_MODEL` / `OPENAI_BASE_URL` configuration; seed 7, 16,000 output tokens. The resolved model id is a deployment secret and is recorded in the durable run row, not in the repository |
| Commit | `f9065db587c1c871303c44e0fc4c76b66a826935` |
| V5-079 reference | `V5_079_DURABLE_GROUND_TRUTH_20261225_1`, fingerprint `1adcf378c1bb338605d21d6b797f2e7dd048bf0169fbb5960d26fe4ec1d00595`, `FROZEN` |
| Paid calls | 44 of 60 lifetime, 1 of 30 today |
| Canary records | `V3_CANARY` v1–v2, `V4_C3_CANARY` v1, `V5_C4_CANARY` v1 (prompt `_8`) |
| Preflight | `problems: []`, `identifier_drift: {}` |

The V5-079 canary ran on prompt `LAYER1_PROMPT_20261225_8`. The current baseline is `_9`
(the geographic-role clarification), so no paid result exists for the prompt this round
prepares.

### Where `GEO_NOTE` actually sits

The previous report described `GEO_NOTE` as both a system-prompt addition and part of the
assembled user message. Measured on the request a provider would receive:

* the **system** message is the shared compact prompt (1,878 characters). It states the
  evidence-screening role and the quoting rules, and contains **none** of the five C4 blocks;
* `ANCHOR_NOTE`, `ROLE_NOTE`, `GEO_NOTE`, `DATE_NOTE` and `PROVINCE_NOTE` are assembled once
  each, in that order, by `context_prompt()` into the **user** message;
* `GEO_NOTE` begins 15,049 characters into a 22,604-character user message: after the relevance
  criteria, violation types and screening/interpretation notes, and before `RESPONSE SCHEMA`
  and `POST`;
* it occurs **exactly once** in the whole request (system + user), and no other C4 block is
  duplicated either.

So the geographic-role clarification is an instruction in the user message, not a system-prompt
addition. Both readings in the earlier report were half right about the same single occurrence.

### Drift, duplication and leakage

* identifier drift: none — every identifier the context module owns matches the baseline;
* instruction duplication: none — each block appears once, in one message;
* reference-label leakage: none — for all six selected posts the assembled request contains no
  post key, content fingerprint, stratum, label, `ground_truth`, `scored_expectations` or
  `proposed_expected` string. The request carries criteria, the schema and the post only.

## 2. The six selected calibration posts

Selected from the 29 remaining calibration posts, for coverage rather than convenience. Every
one is in the calibration subset, disjoint from the holdout, and has no frozen ground truth.

| Key | Stratum | Coverage axis | Why this post |
| --- | --- | --- | --- |
| `V5-103` | ROLE_COVERAGE (Sulawesi Selatan) | explicit physical incident geography; reported wrongdoing | A crowd storming a Bawaslu office over an unelaborated alleged Pilkada violation — an incident place stated outright, no date, no province name |
| `V5-030` | PROVINCE_EXPLICIT (Jawa Tengah) | affected geography with no incident place | Victims of suspected food poisoning in one regency: affected place named, event place unstated, nothing electoral |
| `V5-096` | MULTI_OR_AMBIGUOUS (DKI Jakarta, Kalimantan Barat) | multiple roles; multiple/incomplete dates | A biography with four places in four different roles, a birth date, a year-only conduct date, and a snapshot truncated mid-word at 2,000 characters |
| `V5-140` | NO_GEOGRAPHY_OR_OUT_OF_SCOPE | ordinary formal administration; insufficient evidence | A flyer announcing a published decision: no wrongdoing, no date, and geography only inside a hashtag |
| `V5-043` | REGENCY_RESOLUTION (Jawa Tengah) | insufficient evidence; ordinary administration | A 90-character headline with no body, where the violation vocabulary is a training topic rather than an act |
| `V5-028` | PROVINCE_EXPLICIT (DKI Jakarta) | multiple roles; no incident place | A reported statement inside a named court hearing: venue and city only, with the reported inaccessibility placeless |

All five strata and all six coverage axes are covered; two posts carry two axes each. Two posts
are deliberately not about electoral wrongdoing at all, and two are short enough that a
reference can only be built from what the post does not say.

## 3. Proposed references — outside the repository

The six proposed references are written to
`/data/uploads/v5-review/c4-calibration-20261228/` (`c4_proposed_references_20261228.json` and
`C4-CALIBRATION-REVIEW-20261228.md`), never into the repository, an application route or a log.

Each carries the twelve existing review fields, a verbatim excerpt per field, the source
metadata from the committed snapshot, field-level reasoning, the findings the deterministic
checks are expected to raise, and the fields a developer has to decide.

`proposal_problems()` refuses a package unless: it is marked `PROPOSED`, `frozen: false`,
`not_ground_truth: true`; it carries exactly the six selected posts in order; every field is
present and uses the engine's closed vocabularies; every excerpt is a verbatim part of the
post; every mention is the post's own text; every province is supported by the post or the
registry; every role is one of the six; and every non-empty label has at least one excerpt.
Nothing is frozen without a developer's explicit confirmation.

Two questions are recorded for that round rather than guessed:

1. **Hashtag geography (`V5-140`).** The only geographic signal is `#BawasluGunungkidul`. The
   proposal records no mention, because a hashtag names the publishing account and a
   publisher's geography is not event geography; if the round decides a hashtag place counts,
   the post gains one `PUBLISHER` mention resolving to DI Yogyakarta (34).
2. **Anchor value for `V5-103`.** The class is `REPORTED_ALLEGED_CONDUCT` either way; whether
   the anchor is the alleged violation or the storming that protested it changes only the
   value.

## 4. Diagnostic readiness

Verified offline with a synthetic sender — no provider request, no key, no model. The mechanism
now records, in the restricted store (`/data/uploads/history/ai_assessment_diagnostics.jsonl`):

| Requirement | How it holds |
| --- | --- |
| Exact raw JSON, not reconstructed | `raw_text` keeps the provider's own content string byte for byte, beside `raw` (the parsed object). A re-serialisation artefact can no longer be mistaken for a model difference |
| Validated output separate | `validated` holds the validated result; `raw`, `raw_text` and `validated` are three distinct keys |
| Source identity | `post_sha256` and `post_chars`; the post text itself is never stored |
| Run identity | `run_id`, `test_key`, `dataset_id`, plus `contract`, `prompt_version`, `schema_mode` and `recorded_at` |
| Restricted | file created `0600`, owner-only, outside the repository |
| Not served | the store lives under `/data/uploads/history`, the tree `/uploads` refuses with 404 |
| No credentials | a synthetic `OPENAI_API_KEY` never reaches the file; no credential-shaped key exists in an entry |
| No overwrite | append-only; an earlier line stays byte-identical after a later run |
| No prompt or schema change | the record is written beside the request, not into it |

What changed to make that true:

* `assessment_diagnostics.record()` accepts and stores `raw_text`, `run_id`, `test_key` and
  `dataset_id`;
* `assessment_layer1_c4.run()` accepts a `diagnostic_context` and passes the provider's exact
  content string through, including on a truncated or unparseable answer — the case where the
  raw answer matters most;
* `scripts/c4_canary.py` now derives the durable run id **before** the request, stamps it on
  both the diagnostic line and the durable row, and switches `BAWASLU_ASSESSMENT_DIAGNOSTICS`
  on for every canary, so the V5-079 gap (raw answer lost because the switch was off) cannot
  recur.

Limits worth stating: the store keeps a bounded window (500 entries / 30 days by default), so a
paid batch must be exported before pruning; and the store is a development artefact, not a
benchmark archive.

## 5. Verification

```
pytest tests/test_c4_calibration_preparation_20261228.py           26 passed
pytest tests/test_context_c2_20261223.py tests/test_c4_canary_20261225.py \
       tests/test_c4_offline_calibration_20261228.py tests/test_c4_conduct_class_20261228.py \
       tests/test_c4_date_representation_20261228.py tests/test_c4_geography_roles_20261228.py \
       tests/test_c4_integration_20261225.py tests/test_v5_079_durable_ground_truth_20261225.py \
       tests/test_v5_developer_confirmation_20261225.py tests/test_v5_ground_truth_freeze_20261225.py \
       tests/test_uploads_private_trees.py                          332 passed
```

The full-suite result and the standing baseline failures are in the milestone report; nothing
in this milestone adds a failing test.

## 6. What is still blocked

* **No frozen ground truth for the six.** A paid evaluation is never scored against a proposal,
  and the canary refuses an unfrozen post (`BLOCKED_GROUND_TRUTH_NOT_CONFIRMED`).
* **No paid result on prompt `_9`.** The only live C4 result predates the geographic-role
  clarification, so the prompt's effect on model behaviour is unmeasured.
* **Six posts cannot measure accuracy.** They support a per-post diagnosis, not a rate; the
  evaluation plan says so explicitly.
* **The unnamed four Kabupaten/Kota of V5-079 remain unrepresentable** by the current extraction
  contract, and no schema change is proposed here.

## 7. Reference-quality review (round 2)

The six proposals were reviewed before freezing, to remove ambiguous or internally inconsistent
expected answers. Every reference stays **PROPOSED**; nothing was frozen, no prompt, schema,
resolver, validator or frozen record was changed, and no provider request was sent.

The revised package is written outside the repository to
`/data/uploads/v5-review/c4-calibration-20261228-review2/` —
`c4_proposed_references_20261228.json`, `C4-CALIBRATION-DECISION-SHEET-20261228.md` and
`c4_reference_quality_review_20261228.json`. The round-1 package stays unchanged beside it for
provenance. The revised package passes `proposal_problems()`: twelve fields per post, every
excerpt verbatim in its post, every mention the post's own text, every province supported by the
post or the registry, every date value verbatim, `status: PROPOSED`, `frozen: false`.

### What changed, and why

| Key | Change | Reason |
| --- | --- | --- |
| `V5-103` | anchor value → the reported storming; class unchanged | the old anchor (the bare allegation) put an incident location beside a matter whose own place is unstated, which reads as if the violation happened at that office |
| `V5-030` | geography and `unknown_outcome` emptied | C4 moves every location of an out-of-scope post to `rejected_unsupported`, so scored geography would be a guaranteed false miss; electoral unknowns would contradict the irrelevance decision |
| `V5-096` | `JAKARTA` → `MENTION_ONLY`; `Pontianak` recorded as the Kota the post names | a dateline is not a jurisdiction over the reported conduct; birth province, birth town and city of education stay mention-only |
| `V5-140` | class → `NO_QUALIFYING_SUBSTANTIVE_EVENT`; the hashtag place added as `MENTION_ONLY` | publishing an internal information-security decision is not one of the enumerated election-process events; see the hashtag policy below |
| `V5-043` | unchanged | a training topic is not a reported act, and a training is not an enumerated formal administration event |
| `V5-028` | anchor value → the reported access limitation; date value → the verbatim `23/9/2026` | the old value implied the verification happened; the parenthesised date form does not parse |

### Validator compatibility

Every revised reference was run through the frozen validator offline (`validate_context_c4` plus
`reject_out_of_scope_context`) — no provider, no model. Four are fully representable. Two are
not, and the limitation is in the deterministic checks, not in the reference:

* **`V5-096`** — `REPORTED_ALLEGED_CONDUCT` on a bribery case fails
  `CLASS_SUPPORTED_BY_EVIDENCE`: the conduct cue list carries `penyuapan`/`menyuap` but no noun
  `suap`, `korupsi` or `skandal`, and the post's own sentences carry none of the listed cues, so
  the anchor is rejected and the status becomes `UNRESOLVED`. This reproduces the shape already
  recorded for V5-079, whose canary row also returned `UNRESOLVED` for an anchor of that class.
* **`V5-028`** — `FORMAL_ELECTORAL_ADMIN_EVENT` on the candidate-verification step fails the same
  check: the cue matcher needs the whole word `verifikasi` while the post writes `memverifikasi`.
  The diagnostic taxonomy, which matches substrings, classes the same value as a substantive
  electoral matter.

Both keep the class the frozen vocabulary supports and record the rejection as a measured engine
limitation. Replacing them with a representable but less faithful class would hide the limitation
instead of measuring it.

Three smaller compatibility facts the round established:

* **`V5-103`** is representable only when the anchor's quote spans both sentences: a
  storming-only quote carries no conduct cue and is rejected. Two warning-only geographic
  findings fire on the correct row — `INSTITUTION_AS_INCIDENT` (the mention contains `bawaslu`)
  and `ROLE_UNSUPPORTED` (the incident cue list has no verb for a storming). Neither changes the
  role.
* **`V5-028`'s** `Rabu (23/9/2026)` does not pass the C4 date parser: the parentheses are not a
  form it reads. The verbatim `23/9/2026` parses to 2026-09-23 at day precision, and that date is
  a Wednesday, so the stated weekday is consistent; the parsed row simply does not carry it.
* **`V5-140`'s** former `FORMAL_ELECTORAL_ADMIN_EVENT` anchor was rejected outright: the class
  cue list has no cue for `menerbitkan Keputusan` or `produk hukum`.

### Hashtag geography

`#BawasluGunungkidul` is the only geographic signal in `V5-140`. The policy this round applies,
recorded as a decision rather than a silent benchmark change:

* a hashtag place name may be recorded as an explicit mention when it is unambiguous and
  registry-supported (`Gunungkidul` → Kabupaten Gunungkidul, province 34);
* a hashtag never establishes incident, activity or affected geography, and never `PUBLISHER`
  without source provenance;
* no extraction schema change is made.

The asymmetry this exposes is documented, not fixed: the resolver's post-level scan cannot see
inside a concatenated tag (`post_provinces` returns nothing for this post), while a row-level
mention of the bare place name resolves to 34. A reviewer who prefers the post-level reading can
drop the mention; the decision sheet asks for that choice explicitly.

### Fingerprint discrepancy — resolved

Two different fingerprint types, not a conflict:

| Hash | Value | Identifies | Recomputation |
| --- | --- | --- | --- |
| content | `1adcf378c1bb338605d21d6b797f2e7dd048bf0169fbb5960d26fe4ec1d00595` | the V5-079 source snapshot's content identity, carried from the collection record through the dataset and the durable artifact | not reproducible from the text; it is the source record's identity |
| labels | `c52fca58847d363ee132fbbe15cdb1b97ca1d236f02681a34415bc75279287ae` | the frozen expected labels: `sha256` of the sorted JSON of the developer confirmation's labels | recomputed, equal |
| scored view | `5a0d617e1b1ecf822e5078cafff044514a2cacc1c4afddef218f09914c50fb95` | the derived scored view of the same labels | recomputed, equal |

The earlier reports quoted the label fingerprint and the latest baseline quoted the content
fingerprint; each was correct about its own object. The frozen V5-079 record is unchanged.

### Harness finding

The canary compares the reference's `unknown_outcome` object against the engine's boolean UNKNOWN
flag. The preserved V5-079 canary row already records that as `MISMATCH`
(`{'provinces': [], 'fields': [...]}` against `False`), so every post would show a spurious miss
on that field.

**Corrected on 2026-12-28** as `C4_COMPARISON_20261228_2`, in its own change as this note asked:
a boolean reference is still scored against the flag, a structured reference is reported
`NOT_COMPARABLE` with one row per dimension and is excluded from the scored denominator, and no
MATCH is ever awarded for missing information. The preserved row keeps its own result and the
frozen labels are unchanged. See `C4-COMPARISON-CORRECTION-20261228.md`.
