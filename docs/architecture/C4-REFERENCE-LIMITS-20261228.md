# C4 reference limits — V5-028 and V5-140 (2026-12-28)

Two calibration references carry a matter the current C4 contract cannot express faithfully.
Both are recorded here rather than forced into a class or rewritten to match the engine. No
provider was called, no class, cue or resolver was added for them, and both references stay
PROPOSED.

---

## 1. V5-028 — a reported access limitation is not a formal administration event

### The matter

> Badan Pengawas Pemilu (Bawaslu) mengungkap, **pihaknya tidak diberi akses oleh Komisi Pemilihan
> Umum (KPU) untuk memverifikasi syarat pendidikan** Gibran Rakabuming Raka sebagai calon wakil
> presiden (cawapres) pada Pilpres 2024 … dalam sidang Nomor 01/PHPU.PRES-XXIV/2026, di Gedung
> MK, Jakarta, Rabu (23/9/2026) malam.

Bawaslu's chair, answering a Constitutional Court judge during a hearing, reports that KPU gave
Bawaslu no access to verify a candidate's education requirement. The proposed reference anchors
this as `FORMAL_ELECTORAL_ADMIN_EVENT`.

### The four states the post keeps apart

| State | What the post says | What C4 can express |
| --- | --- | --- |
| Verification performed | nothing — no verification is reported as done | `FORMAL_ELECTORAL_ADMIN_EVENT` (a candidate verification) |
| Verification attempted | Bawaslu wanted to verify it | nothing |
| Access to verification denied | "tidak diberi akses oleh KPU" — the reported fact | nothing |
| A court hearing in which the limitation was reported | the hearing, its venue, its date | `ACTIVITY_LOCATION` + `HEARING_DATE` (both already correct in the reference) |

The anchor note's own words make the class tempting — `FORMAL_ELECTORAL_ADMIN_EVENT` is
"a formal electoral administration event that happened or was decided … a candidate
verification" — and a *completed* verification would be exactly that. This post reports the
opposite: the verification did not happen.

### Measured: what the validator does with it

On `C4_ANCHOR_CHECKS_20261228_3`, the reference's own value and quote:

| Class | `CLASS_SUPPORTED_BY_EVIDENCE` | Anchor |
| --- | --- | --- |
| `FORMAL_ELECTORAL_ADMIN_EVENT` (the proposal) | **FAIL** — "no FORMAL_ELECTORAL_ADMIN_EVENT cue in the anchor value or its quote" | rejected → `UNRESOLVED` |
| `REPORTED_ALLEGED_CONDUCT` | FAIL | rejected |
| `PROPOSED_ELECTORAL_ACTION` | FAIL | rejected |
| `NAMED_ELECTORAL_EVENT_REFERENCE` | **PASS** — cue `pemilihan` | accepted |

The formal refusal is **correct behaviour**: no completed formal event is reported, so no formal
cue supports the class. The only class that accepts the value does so on a false positive —
`pemilihan` is matched inside **Komisi Pemilihan Umum**, an institution's name, not an electoral
event reference. Accepting `NAMED_ELECTORAL_EVENT_REFERENCE` on that basis would anchor the
institution, not the matter.

### Why `memverifikasi` must not be added as a formal cue

The formal cue list holds the noun `verifikasi`; the post writes the verb `memverifikasi`, which
the whole-word matcher does not see. Adding the verb would make the sentence pass — and would
also make `"tidak diberi akses … untuk memverifikasi"` pass, i.e. a **denied** verification
accepted as a **completed** formal administration event. The cue list cannot tell the two apart:

```
_has("Bawaslu telah melakukan verifikasi syarat pendidikan", FORMAL cues) -> 'verifikasi'
_has("Bawaslu tidak diberi akses … melakukan verifikasi …",   FORMAL cues) -> 'verifikasi'
```

`test_c4_reference_limits_20261228.py` pins both the refusal and the absence of the verb, so the
shortcut has to break a test that states why it is wrong.

### The proposal (needs a developer decision — not implemented)

The five-class taxonomy has no class for *a reported administrative process that was prevented*.
Two ways forward, in order of preference:

1. **Add a sixth class**, e.g. `REPORTED_ADMINISTRATIVE_OBSTRUCTION`, defined as a reported
   refusal, denial or limitation of an administrative step that was due to happen — an access
   denial, a refused submission, a prevented verification. It would need: a class constant, the
   wire and strict schemas, the anchor note, its own cue list, `ANCHOR_VOCABULARY` and
   `ANCHOR_CHECKS` version bumps, a cache-identity bump, and a schema-mode re-run. It changes
   what the model may answer, so it is a contract change, not a validator change.
2. **Keep five classes and record the post as `NO_QUALIFYING_SUBSTANTIVE_EVENT`.** Cheap, but
   false in the other direction: the post does report a substantive matter, and calling it
   nothing would teach the reference to under-report.

**Recommendation: option 1, as a separate milestone with its own approval.** Until then the
proposed reference keeps `FORMAL_ELECTORAL_ADMIN_EVENT` and is recorded as
**not validator-compatible**, with the reason above. Nothing is frozen, and the reference is not
rewritten to the engine's current vocabulary.

---

## 2. V5-140 — the concatenated hashtag

### The finding

The post's only geographic signal is the tag `#BawasluGunungkidul`. Measured on
`BAWASLU_GEO_RESOLVER_20261225_1`:

| Mention | Resolves to |
| --- | --- |
| `Gunungkidul` | Kabupaten Gunungkidul `34.03`, province `34`, `REGISTRY_DERIVED` |
| `#BawasluGunungkidul` | no province, `UNKNOWN` |
| `BawasluGunungkidul` | no province, `UNKNOWN` |
| the whole post (`post_provinces`) | `[]` — nothing else in it names a place |

So the resolver reads the place name perfectly well **when the mention is the name**. What it
cannot do is split a concatenated tag into an office and a place: the alias table is not the
problem, and no resolver change would help, because the mention the answer supplies is whatever
the model chose to copy.

### How it must appear in calibration reporting

1. **The reference is not rewritten.** It records `Gunungkidul` as the place the post names,
   `MENTION_ONLY`, province `34` `REGISTRY_DERIVED`. That is the truth about the post.
2. **The field stays in the scored denominator.** It is a real expectation, and excluding it
   would flatter the engine.
3. **The post's report row carries the limitation, tagged, next to the result.** The wording to
   use, in the per-post report and the decision sheet:

   > `explicit_geographic_mentions` / `registry_derived_province` — **hashtag-only mention.**
   > The post names the place only inside `#BawasluGunungkidul`. A mention recorded as
   > `Gunungkidul` resolves to 34.03 / 34; a mention recorded as `#BawasluGunungkidul` resolves to
   > nothing. Read a miss here as a hashtag-splitting difference first, and as a geography error
   > only after that.

4. **It is not counted as a geography error in the narrative.** The field's own verdict is
   whatever the comparison says; the sentence around it names the cause. The distinction matters
   because the two readings imply different work: a geography error points at the role or the
   resolver, a hashtag-splitting difference points at mention extraction.
5. **No schema or resolver change in this milestone.** Splitting `#` tags into place names would
   change the mention contract for every post and belongs to its own proposal, with its own
   examples and its own false-positive analysis (`#Bawaslu` is not a place).

The same convention applies to any future post whose only geographic signal is a hashtag.
