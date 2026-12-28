# C4 conduct-class validation — proposed correction (2026-12-28)

Approved and implemented on 2026-12-28 (section 9 records the final design and its deviations
from this draft). The C4 prompt, schema, resolver, the frozen V5-079 reference and every frozen
identifier are unchanged; only the deterministic anchor checks changed, under a new
`ANCHOR_CHECKS_VERSION`. No provider was called.

## 1. Exact root cause

`CLASS_SUPPORTED_BY_EVIDENCE` is a **lexical** check. `_has()` matches a cue as a whole word
after casefolding and punctuation folding, so `pelanggaran` and `melanggar` are different
tokens. The `REPORTED_ALLEGED_CONDUCT` cue list holds nouns only:

```
dugaan, diduga, terduga, dituduh, dilaporkan, politik uang, money politics,
serangan fajar, intimidasi, kecurangan, penggelembungan, penyuapan, gratifikasi,
pelanggaran, alleged, bribery
```

The frozen V5-079 anchor value uses the **verb**:

> "…melakukan perbuatan yang **melanggar** tata cara prosedur dan mekanisme pada pelaksanaan
> **rekapitulasi** hasil penghitungan perolehan suara tingkat nasional"

Measured against the frozen module:

| Probe | Result |
| --- | --- |
| `_has(value, ALLEGED cues)` | `''` — no cue |
| `_has(adjudication sentence, ALLEGED cues)` | `''` — no cue |
| `_has(first paragraph, ALLEGED cues)` | `'dugaan'` — cue, so that quote only warns |
| `_has("terlapor melanggar tata cara", ALLEGED cues)` | `''` |
| `_has("terlapor melakukan pelanggaran", ALLEGED cues)` | `'pelanggaran'` |

So the anchor is rejected for the class the reference expects, and accepted only if the model
happens to quote a sentence that also contains `dugaan`.

**The cue lists also invert the class for this sentence.** The same value contains
`rekapitulasi`, a `FORMAL_ELECTORAL_ADMIN_EVENT` cue. Measured:

| Class chosen for the reference value + adjudication sentence | `CLASS_SUPPORTED_BY_EVIDENCE` |
| --- | --- |
| `REPORTED_ALLEGED_CONDUCT` (the frozen expectation) | **FAIL** → anchor rejected |
| `FORMAL_ELECTORAL_ADMIN_EVENT` | **PASS** → anchor accepted |

That answers the Task 1 question directly: `FORMAL_ELECTORAL_ADMIN_EVENT` **should** continue
to exclude adjudicated wrongdoing, and today it does not — it can absorb an adjudication
whenever the quoted sentence mentions a recapitulation.

**Locus of the failure:** exact lexical cues interacting with class semantics. Evidence
matching is sound (`EXACT_SOURCE_SUPPORT` passes: value verbatim in quote, quote verbatim in
post), the class is semantically right, and the validator's cue list cannot express it.

**The four distinctions, as the frozen validator handles them today:**

| Distinction | Intended class | Today |
| --- | --- | --- |
| Formal electoral administration | `FORMAL_ELECTORAL_ADMIN_EVENT` | Correct, accepted |
| An adjudication reporting an administrative violation | `REPORTED_ALLEGED_CONDUCT` (the contract already says "including conduct a court has ruled on") | **Rejected as conduct, accepted as formal — inverted** |
| An unproven allegation | `REPORTED_ALLEGED_CONDUCT` via `dugaan` | Correct, accepted |
| A source reporting an allegation without establishing it | `REPORTED_ALLEGED_CONDUCT`; the class name itself keeps attribution | Correct, but a **negated** finding also passes: `_has("tidak terbukti melakukan pelanggaran")` returns `pelanggaran` |

The last row is a pre-existing precision hole that this proposal should close at the same time,
because it is the same cue and the same sentence shape.

## 2. Proposed minimal change (pseudocode, not applied)

All edits are inside `backend/app/assessment_context_c4_20261225.py`. No schema, prompt or
resolver change.

```python
# (a) Morphological closure: the verbal forms of conduct nouns already in the list.
#     Each added cue is the same conduct as an existing noun, not a new concept.
ALLEGED_CONDUCT_CUES = CLASS_CUES[REPORTED_ALLEGED_CONDUCT] + (
    "melanggar", "menggelembungkan", "mengintimidasi", "menyuap")

NEGATORS = ("tidak", "bukan", "belum")
FINDING_MARKERS = ("terbukti", "memutuskan", "menyatakan", "putusan", "majelis", "vonis")

# (b) A conduct cue counts only when it is not negated in its own clause.
def _conduct_cue(text):
    plain = _plain(text)
    for cue in ALLEGED_CONDUCT_CUES:
        for match in re.finditer(_cue_pattern(cue), plain):
            window = plain[max(0, match.start() - 24):match.start()]
            if not any(re.search(r"(?<!\w)" + n + r"(?!\w)", window) for n in NEGATORS):
                return cue
    return ""

# (c) An adjudication of conduct is not an administration event.
def _adjudicated_conduct(text):
    return bool(_conduct_cue(text)) and bool(_has(text, FINDING_MARKERS))
```

In `anchor_checks()`:

```python
if anchor_class == FORMAL_ADMIN_EVENT and (_adjudicated_conduct(value)
                                           or _adjudicated_conduct(quote)):
    add("CLASS_SUPPORTED_BY_EVIDENCE", FAIL,
        "the anchor reports an adjudication of conduct, not an administration event")
else:
    declared = _conduct_cue(value) if anchor_class == ALLEGED_CONDUCT \
               else _has(value, CLASS_CUES[anchor_class])
    ...   # existing PASS / WARN / FAIL logic, unchanged
```

Three properties to preserve, and why the change is narrow:

* The added cues are verbs of conduct nouns already accepted — no `memutuskan`, `sidang`,
  `keputusan` or bare institution name becomes a conduct cue. A BAWASLU decision that decides
  nothing about conduct still fails the class check.
* The acceptance still requires a **verbatim** quote in the post, and now also requires the
  conduct wording to be unnegated. Nothing is inferred from the post's topic.
* Attribution is untouched: the class stays `REPORTED_ALLEGED_CONDUCT`, the validator never
  rewrites the anchor, never sets a "proven" state, and a rejected anchor is still recorded
  with its value, quote and class under `rejected_unsupported`.

Versioning: a validator behaviour change must be visible. Add
`ANCHOR_CHECKS_VERSION = "C4_ANCHOR_CHECKS_20261228_2"` to the module, include it in
`identifiers()` and in the canary's `EXPECTED`, so a run records which validator produced it.
This is a deliberate version bump, not a silent edit.

## 3. Proposed regression tests (drafted, not written)

Each row is a fixture with a verbatim quote from its own synthetic post, except T1 and T9,
which use the frozen reference value against the real post text.

| # | Fixture | Class | Expected after the change | Today |
| --- | --- | --- | --- | --- |
| T1 | Frozen V5-079 value + adjudication sentence (private record; skip when absent) | `REPORTED_ALLEGED_CONDUCT` | `PASS` (cue `melanggar`), anchor kept | FAIL → rejected |
| T2 | "Majelis … memutuskan terlapor terbukti melanggar tata cara … pelaksanaan rekapitulasi" | `REPORTED_ALLEGED_CONDUCT` | `PASS` | FAIL |
| T3 | "Bawaslu … memutuskan laporan tidak dapat ditindaklanjuti karena tidak memenuhi syarat formil" | `REPORTED_ALLEGED_CONDUCT` | FAIL (no conduct cue) | FAIL |
| T4 | "KPU menetapkan hasil rekapitulasi … dalam rapat pleno terbuka" | `FORMAL_ELECTORAL_ADMIN_EVENT` | `PASS`, no adjudication pattern | PASS |
| T5 | Value "laporan masyarakat", quote without any conduct word | `REPORTED_ALLEGED_CONDUCT` | FAIL | FAIL |
| T6 | Press conference reporting "dugaan politik uang" | `REPORTED_ALLEGED_CONDUCT` | `PASS` (unchanged) | PASS |
| T7 | Anchor whose value is not in its quote | any | rejected, `C4_ANCHOR_REJECTED`, status `UNRESOLVED` | same |
| T8 | "majelis menyatakan terlapor tidak terbukti melakukan pelanggaran" | `REPORTED_ALLEGED_CONDUCT` | **FAIL** (negated cue) | PASS — closes the hole |
| T9 | Frozen V5-079 value + adjudication sentence | `FORMAL_ELECTORAL_ADMIN_EVENT` | **FAIL** (adjudication of conduct) | PASS — closes the inversion |

Plus: `identifiers()` gains `anchor_checks` and the other five identifiers are unchanged; the
C1/C2/C3 modules are asserted untouched; and the existing C4 suite (contract, integration,
anchor regression, canary) must still pass with only the T8/T9 expectations newly asserted.

## 4. Expected corrected behaviour

* The frozen V5-079 reference anchor becomes **representable**: a model that quotes the
  adjudication sentence and labels it `REPORTED_ALLEGED_CONDUCT` now passes.
* The model's actual V5-079 answer (`FORMAL_ELECTORAL_ADMIN_EVENT`, "KPU terbukti melakukan
  pelanggaran") **still fails** — the proposal does not retroactively rescue a mislabelled
  answer, and it must not. The V5-079 score does not change.
* The inversion closes: the same value labelled `FORMAL` is now rejected instead of accepted.
* A negated finding no longer counts as conduct.

## 5. Risks and limitations

* **Negation window.** A 24-character pre-window catches `tidak`/`bukan`/`belum` before the
  cue but not a negation elsewhere in the sentence ("tidak ada bukti bahwa … melakukan
  pelanggaran"). Bounded heuristic, not parsing; it improves precision without guaranteeing it.
* **`melanggar` in a non-electoral sense** ("melanggar lalu lintas") would now count as conduct.
  Rare in this corpus, and the class is "reported conduct", but it is a real widening.
* **Formal exclusion is quote-level.** A long formal quote that happens to contain both a
  finding marker and a conduct word is rejected. If that proves noisy, the check can be
  narrowed to a same-sentence window; that is a follow-up, not part of the minimal change.
* **Behaviour change without a prompt change** means the model may keep choosing `FORMAL` for
  adjudications; the validator then rejects rather than reclassifies. That is the intended
  division of labour, and it caps the gain: label selection is still the model's job.
* **Cross-run comparability.** A validator change makes results from before and after
  incomparable unless the version is recorded — hence `ANCHOR_CHECKS_VERSION`.

## 6. Prompt and schema

* **Schema: unnecessary.** `REPORTED_ALLEGED_CONDUCT` is already an allowed class; nothing in
  the wire shape blocks an adjudication anchor.
* **Prompt: not required for this fix.** The prompt note already says the class covers
  "conduct a court has ruled on". The defect is in the validator's cue list. A one-line
  clarification ("a decision that finds a violation is reported conduct, not a formal
  administration event") is *recommended later* to reduce label-selection errors, but it is a
  prompt version bump and belongs in its own change, not in this minimal validator fix.

## 7. Downstream impact

| Area | Effect |
| --- | --- |
| C1 / C2 / C3 | None. `CLASS_CUES` exists only in the C4 module; C3 has no such cue table and C4 checks run only on the C4 path |
| Other C4 classes | `PROPOSED_ELECTORAL_ACTION`, `NAMED_ELECTORAL_EVENT_REFERENCE`, `NO_QUALIFYING` untouched; `FORMAL` gains an exclusion; `ALLEGED` gains cues and the negation guard |
| Evidence grounding | Unchanged and never relaxed: `EXACT_SOURCE_SUPPORT` still requires a verbatim value inside a verbatim quote |
| False positives | Improves for negated findings; widens slightly for the verb forms |
| Model vs validator | The validator still only accepts or rejects the model's chosen class; it never substitutes its own class, never edits the anchor, never invents evidence |

## 8. Milestones retained after this one

1. **This change:** conduct-class validator correction (approval pending).
2. **Next:** date representation — a weekday alone and a weekday-prefixed date are
   unrepresentable, so the frozen V5-079 date field cannot be matched by any valid answer.
3. **Then:** geographic-role consistency — nothing compares a row's role with its own quote,
   so the INCIDENT/AFFECTED confusion passes untouched.

## 9. Implemented (2026-12-28)

Applied on `feat/dev1-intelligence-engine` with four refinements over the draft above.

* **Negation is clause-scoped, not distance-based.** `CLAUSE_BREAKS` splits a text at sentence
  ends and contrastive conjunctions (`tetapi`, `namun`, `sedangkan`, `padahal`, `melainkan`,
  `meskipun`…); a conduct cue is denied when a negator (`tidak`, `bukan`, `belum`, `tanpa`)
  sits within the six tokens before it **in the same clause**, and an emphatic affirmative
  (`tidak hanya`, `bukan hanya`, `tidak sekadar`, `bukan sekadar`, `tidak semata`) is never a
  denial. Text that cannot be read clearly stays unsupported instead of being accepted.
* **Verb cues are gated on electoral scope.** `melanggar`, `menggelembungkan`,
  `mengintimidasi` and `menyuap` count only where the same text carries electoral scope
  (`ELECTORAL_SCOPE_CUES`), so "melanggar lalu lintas" is not electoral conduct. The noun cues
  are unchanged, so no existing acceptance moves.
* **The formal exclusion is scoped to the anchor and its own sentence.**
  `_sentence_containing(quote, value)` selects the sentence that carries the value, so a
  genuine formal event survives a separate allegation elsewhere in the paragraph, while an
  adjudication sentence that mentions `rekapitulasi` no longer passes as administration.
* **`ANCHOR_CHECKS_VERSION = "C4_ANCHOR_CHECKS_20261228_2"`** is recorded in `identifiers()`,
  in every validated context (`anchor_checks_version`), in the C4 preflight (with a drift
  check against `EXPECTED_ANCHOR_CHECKS`) and in the canary plan and record. Earlier results
  keep their own recorded version, so they stay reproducible and are not re-scored.

Fixtures A-07 and A-08 in `c4_anchor_class_fixtures_20261228.json` were updated to the
corrected expectations: A-07 (the V5-079 shape) is now accepted, and A-08 keeps exercising the
WARN path with a value that carries no conduct cue of its own. The frozen V5-079 reference was
not touched, and its fingerprint and developer-confirmation suites still pass.

The correction changes what the validator accepts. It is **not** evidence of model accuracy:
no provider was called, so nothing here says the model now classifies conduct better.

## 10. The bribery and corruption nouns — `C4_ANCHOR_CHECKS_20261228_3`

A second lexical omission, found on the calibration subset and measured before the change:

| Probe | Result before |
| --- | --- |
| `_conduct_cue("kasus suap sengketa Pilkada")` | `''` — no cue |
| `_conduct_cue("perkara korupsi")` | `''` — no cue |
| `_conduct_cue("kasus penyuapan")` | `'penyuapan'` |

The list held the nominalisation `penyuapan` and not the base form `suap`, and it held no form of
`korupsi` at all. `V5-096`'s anchor value is `kasus suap sengketa Pilkada`, so the class was
right and the check refused it — the same failure shape as V5-079, one noun further on.

### The change

`suap` and `korupsi` are added to the `REPORTED_ALLEGED_CONDUCT` cue list, with two gates rather
than one:

* **electoral scope**, exactly like the existing verbal forms — `SCOPE_GATED_CUES` is now
  `melanggar, menggelembungkan, mengintimidasi, menyuap, suap, korupsi`. A harbour bribe is not
  electoral conduct.
* **topic framing**, which the existing nouns do not have — `TOPIC_CUES`
  (`seminar, pelatihan, bimtek, sosialisasi, pendalaman materi, diskusi, workshop, lokakarya,
  kuliah, indeks`) suppress the two new nouns inside the clause that frames them. This is the
  "discussing corruption is not reporting it" distinction, applied only where the new nouns were
  added: `politik uang` and every other existing cue keep their behaviour exactly as it was, so
  no existing acceptance or rejection moves.

Clause-scoped negation, exact source evidence, the `reported_via` check and the formal-class
exclusion are unchanged. A judicial finding of bribery is still conduct and still cannot pass as
a `FORMAL_ELECTORAL_ADMIN_EVENT`: `_adjudicated_conduct` reads the same cue list.

### Measured after

| Probe | Result after |
| --- | --- |
| `_conduct_cue("kasus suap sengketa Pilkada")` | `'suap'` → `CLASS_SUPPORTED_BY_EVIDENCE` **PASS** |
| `_conduct_cue("perkara korupsi terkait sengketa Pilkada")` | `'korupsi'` → **PASS** |
| `_conduct_cue("pelaku suap di pelabuhan")` | `''` → **FAIL** (no electoral scope) |
| `_conduct_cue("seminar korupsi dan integritas pemilu")` | `''` → **FAIL** (topic framing) |
| `_conduct_cue("tidak ada suap dalam Pilkada")` | `''` → **FAIL** (negated) |
| `V5-096` anchor `kasus suap sengketa Pilkada` through the validator | `ANCHORED`, `PASS` |

`ANCHOR_CHECKS_VERSION = "C4_ANCHOR_CHECKS_20261228_3"`, propagated to `EXPECTED_ANCHOR_CHECKS`,
the preflight drift check, the cache identity, the canary `EXPECTED`, plan, record and durable
report, and the calibration baseline. Runs made under `_2` keep their own version.

### What is still not covered

* **`V5-028` is not fixed by this and must not be.** Its value says `memverifikasi`, and the
  verification was *denied*. Adding that verb as a formal cue would let an incomplete
  verification pass as a completed formal event. See
  `C4-REFERENCE-LIMITS-20261228.md`.
* **`politik uang` still has no topic gate.** `V5-043`'s headline names it as a training topic
  and the cue still fires; that is the existing documented limitation, deliberately unchanged
  here.
* **No accuracy claim.** The validator accepts or refuses the class an answer chose. It never
  chooses one, and no provider was called.
