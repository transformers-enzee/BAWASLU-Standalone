# C4 dateline versus `PUBLISHER` — investigation and proposal (2026-12-28)

**Status: approved and implemented** as `LAYER1_PROMPT_20261225_10` / `C4_GEO_CHECKS_20261228_3`
on `feat/dev1-intelligence-engine`. See `C4-DATELINE-PUBLISHER-20261228.md` for what was built
and measured. The analysis below is the pre-implementation record; two measured details were
corrected during implementation and are marked in place.

Scope: `feat/dev1-intelligence-engine`. No prompt, schema, resolver, validator, reference or
canary change was made for this document, and no provider request was sent. The only write is
this file. C4 Calibration Batch 1 stands as frozen and reported: `V5-103` 7/7, `V5-043` 7/7,
`V5-096` 6/7, aggregate 20/21 comparable fields.

Everything below was read from, or measured against, the code and the stored Batch 1 answers.
Where a claim is a measurement it says so and gives the command's output shape; where it is an
inference from reading the code it is labelled as one. No post body and no frozen label set from
the private review tree is reproduced here.

---

## 1. The decision this milestone has to make

Batch 1 has exactly one remaining comparable-field mismatch. On `V5-096` the model reported the
dateline capital as `PUBLISHER`; the frozen reference reports it as `MENTION_ONLY`, because a
dateline does not establish the publisher's location. The question is not "which answer is
nicer" but **which component is allowed to decide it, and on what evidence**:

* is the model's reading a defensible reading of the current instruction (a prompt gap), or
* is the model's reading unsupported and the pipeline merely failed to notice (a check gap), or
* is it both, and if a deterministic check is added, may that check *change* the role?

The third question is the one that touches scoring, so it is answered last and separately.

---

## 2. Task 1 — how the roles are actually defined and interpreted

### 2.1 The C4 prompt

`backend/app/assessment_context_c4_20261225.py` assembles five blocks for the request:
`ANCHOR_NOTE`, `ROLE_NOTE`, `GEO_NOTE`, `DATE_NOTE`, `PROVINCE_NOTE`
(`system_prompt()`), and `assessment_layer1_c4_20261225.build_messages` places them in the
**user** message via `context_prompt()`. `c4_calibration.prompt_placement()` measures this
rather than asserting it — measured now: every block has `in_system = 0`, `in_user = 1`,
`geo_occurrences = 1`, and `prompt_problems()` returns `[]`.

The two sentences that govern the role in question:

```
ROLE_NOTE (C3, unchanged, imported verbatim):
- PUBLISHER: the location of the account or publisher, never incident geography.

GEO_NOTE (C4):
- PUBLISHER is the publisher's or the account's own geography. It is not event geography.
```

What the prompt does **not** say:

* what evidence establishes `PUBLISHER` (an office? an address? an account's stated base? a
  masthead?);
* that a dateline is not that evidence, or that a dateline exists at all — the token
  `dateline` appears nowhere in `assessment_context_c4_20261225.py`,
  `assessment_context_c3_20261225.py` or `assessment_layer1_c4_20261225.py` (it appears only in
  this repo's own C4 documentation and calibration prose);
* how to treat a place name that opens a news section but says nothing about the outlet.

The one adjacent principle that *could* have covered it — "No place takes a role from its name
alone" — is written inside the constituency/`INCIDENT_LOCATION` bullet and reads as scoped to
constituencies, not to `PUBLISHER`.

**Consequence.** `PUBLISHER` is defined by *what it is about* (the publisher), never by *what
would prove it*. The only publisher-adjacent signal in the post is the dateline, so the dateline
is the only thing the model can attach the role to. This is a specification gap, not an
arbitrary answer: the model applied a real journalistic convention (a dateline marks the desk
the copy was filed from) that the instruction neither confirms nor denies.

### 2.2 The geographic-role contract

The wire schema (`wire_schema()`) carries one row shape:

```python
{"mention": str, "quote": str, "role": <one of the six>, "province": str}
```

`_location_row()` enforces: `mention` is a verbatim part of `quote`; `role` is in `ROLE_ORDER`;
`province` is verbatim or dropped (`C4_PROVINCE_UNSUPPORTED`). Nothing else. There is **no
evidence channel**: the contract has no field in which an answer states *why* a role holds, so
"the role the answer asserted" and "the role the row's evidence supports" are indistinguishable
by construction. Every role is, structurally, an assertion.

### 2.3 Source metadata

`build_messages(post_text, …)` takes the post text and nothing else. The canary passes
`case["snapshot"]["text_content"]` (`c4_canary.py:146`). The snapshot's `author_name`,
`platform`, `canonical_url` and `published_at` are **never sent to the model**.

So for `V5-096` the request contained no statement about the publishing account at all. A
`PUBLISHER` role therefore could not have been grounded in metadata even in principle; it could
only come from the text. This also means "metadata versus text interaction" is **not** a cause of
this mismatch — there is no metadata in the request to interact. It would become one the moment
publisher metadata were supplied without a contract field to carry it (see §3.6).

### 2.4 Geographic-role validation

Two mechanisms exist, and neither judges publisher evidence:

1. `demote_incident_locations()` — the only rule that changes a role. It is keyed on the anchor
   class (`PROPOSED_ELECTORAL_ACTION` ⇒ `INCIDENT_LOCATION` → `AFFECTED_LOCATION`), not on
   vocabulary, and it cannot touch `PUBLISHER`.
2. `geo_role_checks()` — five **warning-only** consistency checks (`GEO_CHECKS_VERSION =
   C4_GEO_CHECKS_20261228_2`). `PUBLISHER` is guarded only by the generic `ROLE_UNSUPPORTED`
   check, which asks whether the mention or its sentence contains any of:

```python
"PUBLISHER": ("akun", "berbasis", "penerbit", "media", "unggahan", "instagram", "tiktok",
              "youtube", "facebook", "twitter", "@")
```

That list is *vocabulary presence*, not *evidence type*. It is worth being precise about what
that means, because it decides whether a warning-only strategy can work at all (measured, §2.8):

* it fires on a bare dateline **by accident** — no listed word is there;
* it **misses** a dateline whose sentence happens to contain an unrelated listed word
  (`… dilaporkan media massa …`);
* it **fires on a genuine publisher statement** whose wording it does not contain
  (`Kantor redaksi kami berada di …`).

The module's own doctrine already states the limit: the checks "cannot judge semantic
correctness … a cue list is a guard against the failures already seen, not an understanding of
the sentence." The `PUBLISHER` entry is the weakest in the table because publisher evidence is a
*relation* (a place tied to an outlet), and a bag of words cannot express a relation.

### 2.5 Registry attribution

`attribute_geography()` maps roles to buckets through `ROLE_BUCKETS`, which contains
`INCIDENT_LOCATION`, `AFFECTED_LOCATION`, `ACTIVITY_LOCATION`,
`INSTITUTIONAL_JURISDICTION` — and **not** `MENTION_ONLY` or `PUBLISHER`. The scored `provinces`
list is built from *every* resolved place regardless of role.

Measured on a `V5-096`-shaped probe with only the dateline role varied:

```
PUBLISHER     provinces=['31','61'] basis={'31':'EXPLICIT','61':'EXPLICIT'}
              event=[] affected=[] activity=[] jurisdiction=[]  geo_codes=['C4_GEO_ROLE_UNSUPPORTED']
MENTION_ONLY  provinces=['31','61'] basis={'31':'EXPLICIT','61':'EXPLICIT'}
              event=[] affected=[] activity=[] jurisdiction=[]  geo_codes=[]
```

So `PUBLISHER ↔ MENTION_ONLY` is the **narrowest possible** role change: it moves exactly one
scored field (`geographic_roles`) and no province, basis or bucket. That is good news for the
blast radius of any future decision, and it is also the reason a demotion would be *invisible*
in every other reported number — the score would improve and nothing else would look different.

### 2.6 Warning-only consistency checks

Covered in §2.4. One further detail matters for detection design: `_mention_sentence()` returns
the first sentence containing the mention, splitting on `(?<=[.!?])\s+|\n+`. For `V5-096` the
dateline opens a *section*, several paragraphs in, and the checker did scan that sentence — the
stored diagnostic is

```
C4_GEO_ROLE_UNSUPPORTED  mention=JAKARTA  check=ROLE_UNSUPPORTED
                         role_raw=PUBLISHER  role=PUBLISHER
```

**A detection rule therefore must not assume a dateline is the first line of the post.** In this
post it is the head of a later news section. Any "first line only" rule would have missed the
real case.

### 2.7 Final geographic comparison

`c4_canary._actual()` builds `roles` as `{mention: role}` from the validated rows, and
`_compare()` scores `geographic_roles` with exact JSON equality against the reference map.
Consequences:

* one wrong role, or one missing mention, makes the whole field `MISMATCH` — there is no
  per-mention credit;
* the key is the mention **verbatim**, so `JAKARTA` and `Jakarta` are different keys — a latent
  brittleness that can turn a casing difference into a scored role error (observed as a risk, not
  as a cause here: this post's keys match).

`V5-096`'s stored comparison also shows the second, now-corrected mismatch that the offline
replay fixed (dates order). The replay restores the `Pontianak` row that the pre-correction
province rule had rejected, so the *only* remaining difference in that field is the dateline
role. That is worth stating plainly: **`geographic_roles` on `V5-096` is now a single-defect
field.**

### 2.8 Measured behaviour of the current check on dateline-shaped inputs

Run offline against the frozen validator and checker (`validate_context_c4` with
`GEO_CHECKS_20261228_2`), synthetic posts only:

| Probe | Row as answered | Current finding |
| --- | --- | --- |
| bare dateline, `PUBLISHER` | `JAKARTA` → `PUBLISHER` | `C4_GEO_ROLE_UNSUPPORTED` (correct, by accident) |
| bare dateline, `MENTION_ONLY` | `JAKARTA` → `MENTION_ONLY` | none |
| newsroom address, `PUBLISHER` | `Jakarta Pusat` → `PUBLISHER` | `C4_GEO_ROLE_UNSUPPORTED` (**false positive**) |
| account base, `PUBLISHER` | `Jakarta` → `PUBLISHER` | none |
| dateline sentence names `media massa` | `JAKARTA` → `PUBLISHER` | **none (false negative)** |
| reporting-city dateline, `PUBLISHER` | `SURABAYA` → `PUBLISHER` | `C4_GEO_ROLE_UNSUPPORTED` |

Two conclusions follow. First, the current `PUBLISHER` guard is not an evidence test, so it
cannot be the basis of the rule. Second, **a warning-only strategy is only defensible if the
warning is re-based on evidence type** — otherwise it would keep flagging correct newsroom
statements and keep missing the datelines it was written for.

### 2.9 Root cause, ranked

| Rank | Candidate | Verdict |
| --- | --- | --- |
| 1 | **Insufficient prompt guidance** | **Primary.** `PUBLISHER` is defined by subject, never by evidence; the dateline is never mentioned; the only "no role from a name alone" principle is scoped to constituencies |
| 2 | **Incomplete evidence requirements** | **Primary, and structural.** The wire contract has no evidence field, and no source metadata reaches the request, so the model had exactly one publisher-adjacent signal and no way to state a justification |
| 3 | **Geographic-role validation limitations** | **Contributing, not causal.** The check did fire; it fired for the wrong reason (no cue word) and would have missed a dateline with an incidental cue word. Warning-only by design, so it could not have changed the answer |
| 4 | **Source metadata / post text interaction** | **Not a factor.** No metadata is sent (`build_messages` takes the text only), so nothing interacted; it becomes a future factor only if publisher metadata is added without a contract field |

In one sentence: the ambiguity originates in **1 + 2** — the instruction says what `PUBLISHER`
means but not what proves it, and the contract gives the answer no place to say why — while the
validator (**3**) could neither cause nor cure it, and (**4**) is absent from this pipeline.

---

## 3. Task 2 — a conservative evidence-based rule

### 3.1 The six distinctions

| # | Geographic fact | What establishes it | Role |
| --- | --- | --- | --- |
| 1 | **Publication dateline** — a bare place name opening a news section, usually capitalised, followed by a dash or full stop (optionally an outlet name): `JAKARTA – …`, `JAKARTA, KOMPAS.com – …`, `JAKARTA. …` | the *form alone*, which records where the text was filed | `MENTION_ONLY` — unless the same text separately ties the place to the publisher, the account, the conduct or an activity |
| 2 | **Publisher's established geographic location** — a newsroom, editorial office, headquarters or an account's stated base | an explicit tie in the text: `kantor redaksi`, `kantor pusat`, `berkedudukan di`, `berbasis di`, `akun … di`, `media ini … di`, `editorial office`, `headquarters` | `PUBLISHER` |
| 3 | **Reported activity location** — where a hearing, press conference, meeting, announcement happened | the activity and its place in the same statement | `ACTIVITY_LOCATION` |
| 4 | **Institutional jurisdiction** — the jurisdiction of a named institution | the institution and its jurisdiction | `INSTITUTIONAL_JURISDICTION` |
| 5 | **Incident location** — where the post establishes the conduct or incident happened | conduct/incident evidence at that place | `INCIDENT_LOCATION` |
| 6 | **Generic geographic mention** — a place named with no evidence for another role | absence of any of the above | `MENTION_ONLY` |

### 3.2 The rule, stated as a decision order

Evaluate each place in this order and take the first that the text supports:

1. is the conduct/incident established **at** this place? → `INCIDENT_LOCATION`
2. is a reported activity established **at** this place? → `ACTIVITY_LOCATION`
3. is this the jurisdiction of an institution named here? → `INSTITUTIONAL_JURISDICTION`
4. is this place **explicitly tied to the publisher or the account** (office, address, stated
   base)? → `PUBLISHER`
5. is the place reported as **affected** by conduct or by an action? → `AFFECTED_LOCATION`
6. otherwise → `MENTION_ONLY`, **and every dateline lands here by default**

Two properties make this conservative:

* **`PUBLISHER` is never inferred from position, capitalisation or punctuation.** It requires a
  statement that ties a place to the publisher or the account. A dateline has none, so it cannot
  reach step 4.
* **Nothing is *prohibited*.** Where the source does state the publisher's location, step 4
  applies normally. The rule constrains *evidence*, not vocabulary.

### 3.3 Dateline versus reporting location

A dateline frequently marks the *reporting* place (where the correspondent filed from) rather
than the outlet's headquarters, and the two can differ within one post. Because the six-role
vocabulary has no `REPORTING_LOCATION`, both readings must resolve the same way:

* **reporting dateline with no publisher tie** → `MENTION_ONLY` (there is no role that means
  "where the reporter stood");
* **reporting dateline plus an explicit newsroom/base statement** → the base is `PUBLISHER`, the
  dateline is `MENTION_ONLY`.

### 3.4 The semantic claim being avoided

The reference's semantics is **evidential**: `MENTION_ONLY` means "the post gives no evidence for
another role". It does **not** claim the publisher is elsewhere, and it does not claim the outlet
is not in Jakarta. A deterministic rule of the form "dateline ⇒ not `PUBLISHER`" would encode a
stronger, false proposition ("a dateline proves the publisher is elsewhere"), which the text
cannot support either. This asymmetry — an evidence rule can *withhold* a role but cannot
*assign* one — is the decisive argument in §4 against strategy C.

### 3.5 The taxonomy gap, stated not hidden

There is no role for "reporting location", no role for "where the text was filed", and no
evidence field for a role. Representing any of these needs a schema and prompt change with its
own approval; this milestone does not propose one. The conservative fallback (`MENTION_ONLY`)
loses nothing observable, because `MENTION_ONLY` fills no geography bucket (§2.5).

### 3.6 If publisher metadata is ever supplied

The request currently carries no `author_name`, `platform` or profile location. If a later
milestone sends it, then a metadata-established publisher location is a legitimate `PUBLISHER`
basis — and the prompt must say so explicitly, and the answer needs a place to record that the
basis was metadata rather than text. Until then, no fixture may assume the model can see
metadata (see fixture `DL-04`).

---

## 4. Task 3 — three implementation strategies

Assessed independently. "Offline measurable" means: can the effect be established without a
provider call, using the stored Batch 1 answers.

### A. Prompt-only clarification

| Dimension | Assessment |
| --- | --- |
| Semantic benefit | High. The model is the only component that reads the sentence; the clarification reaches every dateline form, every outlet, every language mix, with no vocabulary to maintain |
| False positives | None from the pipeline (nothing is demoted). The risk moves into the model: an over-corrected answer could mark a genuine newsroom statement `MENTION_ONLY` — mitigated by the positive half of the rule ("a newsroom/office/account base *is* `PUBLISHER`") and by positive controls |
| False negatives | Total: a model that still says `PUBLISHER` is not caught, and no machine-visible record distinguishes "the prompt worked" from "the model ignored it" |
| Generalization | Best in class — the rule is about evidence, not about a word list |
| Complexity | Lowest: one paragraph in `GEO_NOTE`, a prompt-version bump, and the pinned-expectation updates that follow from it |
| Benchmarks | Historical rows keep their own prompt version and stay readable, but a new prompt breaks strict comparability with `_9` runs — any future number must be reported against `_10`. The replay is untouched (no model call) and stays 20/21 |
| Raw error observable | Yes, fully |
| Provider calls | **Required to measure anything.** Offline measurable: **no** |

### B. Prompt clarification + warning-only evidence checks (developer's initial preference)

Adds to A a deterministic, **warning-only** detector whose test is evidence type, not vocabulary:
a `PUBLISHER` row whose own evidence is only a publication dateline, and whose sentence carries
no publisher tie (§6.4).

| Dimension | Assessment |
| --- | --- |
| Semantic benefit | High, and it is the only strategy that makes the mismatch **machine-visible in the run record**. A reviewer sees `mention`, `role_raw`, `role` and the dateline form without re-reading the prose |
| False positives | Low and non-destructive: a warning on a genuine publisher statement phrased unusually (e.g. `Kami berkantor di …`) costs review noise, never a role. It also **removes** an existing false positive: re-basing the `PUBLISHER` cue entry on tie phrases stops flagging `Kantor redaksi kami di …` (measured, §2.8) |
| False negatives | Bounded and stated: a dateline with no separator, a dateline inside an image caption, or a place that is both the desk and the event. A warning that does not fire leaves the record exactly as it is today — no regression versus A |
| Generalization | Good: the rule is form-based (position + separator + absence of a tie), not place-based, so it covers all cities and all outlets. It deliberately does **not** cover `INCIDENT_LOCATION` on a dateline — that is a separate failure class, out of scope |
| Complexity | Moderate: one check function, one new code, a geo-checks version bump, a 14-case fixture file and its tests. No schema change: `context.geo_checks` already carries findings |
| Benchmarks | Validated scores are unchanged (warning only) — the replay stays 6/7 on `V5-096`, so no score is manufactured. Historical rows keep `C4_GEO_CHECKS_20261228_2`; new rows record `_3` |
| Raw error observable | Yes: `role_raw` is preserved, the comparison stays `MISMATCH`, and the raw score stays 20/21 |
| Provider calls | **Not needed for detection.** Offline measurable: **yes** — the new check can be applied to the stored Batch 1 raw answer and to synthetic fixtures |

### C. Prompt clarification + deterministic role correction (demotion)

| Dimension | Assessment |
| --- | --- |
| Semantic benefit | Highest *reported* score: `V5-096`'s field would become a `MATCH` (validated 21/21) with no model change |
| False positives | **Material.** "Dateline ⇒ demote" is false for a Jakarta-based outlet filing from Jakarta, and the text cannot distinguish the two. Any tie-phrase list will also miss an unusual but valid publisher statement, demoting a correct `PUBLISHER` |
| False negatives | Structural: the rule cannot ever *promote* a missed publisher, so it only ever removes information from the validated answer |
| Generalization | Poor, and against the module's stated doctrine: the one existing role-changing rule is keyed on an explicit anchor class, not on surface form. A keyword demotion is exactly the class of rule the geographic-role milestone rejected |
| Complexity | Highest: role mutation, `role_raw` discipline, a scoring change, and re-baselining across milestones |
| Benchmarks | **The problem.** It converts a model error into a validated match, so the validated figure stops measuring the model. Replay would report 21/21 validated against 20/21 raw — a raw/validated gap that hides precisely the defect Batch 1 was built to expose |
| Raw error observable | Only through `role_raw` and the replay's raw view; the headline number would not show it |
| Provider calls | None needed |

### Recommendation

**B**, with one mandatory correction to how it is built: the `PUBLISHER` entry of
`ROLE_EVIDENCE_CUES` is **replaced** by the tie-phrase/evidence-type test rather than
supplemented by a parallel check. Otherwise the milestone ships a rule that still flags correct
newsroom statements and still misses incidental-cue datelines (§2.8), and the warning would be
noise.

B is the smallest defensible strategy because it is the smallest one that is *verifiable without
spending a paid request*: A cannot be measured offline at all, and C buys its score by deleting
the error. B keeps the model's claim intact, records the disagreement, and leaves the scoring
definition alone.

Two limits are stated rather than papered over: B does not make the model answer better (only A
can, and only measurably), and B does not remove the mismatch from the validated score.

---

## 5. Task 4 — regression fixtures (14 cases, synthetic, holdout untouched)

All posts below are synthetic; none is drawn from the 120-post holdout or from the private
review tree. "Current" is the measured behaviour of `C4_GEO_CHECKS_20261228_2`; "Proposed" is the
expected result under §7.4. Role controls are included so the rule cannot quietly convert a valid
`PUBLISHER` or `ACTIVITY_LOCATION` into `MENTION_ONLY`.

The matrix is prepared as a **design**: every case was run through the frozen validator and the
current checks, so the "Current" column is measured, but no fixture JSON is committed in this
milestone — that file belongs to the implementation milestone (§7.5).

### DL-01 — bare uppercase dateline (positive)

```
JAKARTA – Sidang dugaan pelanggaran kampanye digelar pekan lalu. Majelis hakim menunda putusan.
JAKARTA → PUBLISHER
```
Current: `ROLE_UNSUPPORTED` (by accident). Proposed: `C4_GEO_DATELINE_AS_PUBLISHER` (WARN),
`dateline_form=UPPERCASE_DASH`.

### DL-02 — dateline followed by unrelated biographical geography

```
JAKARTA – Seorang pejabat negara divonis penjara. Ia lahir di Putussibau, Kalimantan Barat,
dan bersekolah di Pontianak.
JAKARTA → PUBLISHER ; Putussibau → MENTION_ONLY ; Pontianak → MENTION_ONLY
```
Current: warns on `JAKARTA` only. Proposed: same single finding; the biographical places stay
untouched (a dateline rule must never spread to other mentions).

### DL-03 — explicit publisher headquarters (positive control, currently a false positive)

```
Kantor redaksi kami berada di Jalan Wahid Hasyim, Jakarta Pusat. Dugaan pelanggaran kampanye
dilaporkan ke Bawaslu Kota Bandung.
Jakarta Pusat → PUBLISHER ; Kota Bandung → ACTIVITY_LOCATION
```
Current: **warns** on `Jakarta Pusat`. Proposed: **no finding** (tie phrase `kantor redaksi …
kami`). This case is the reason the cue list must be re-based.

### DL-04 — publisher location established in source metadata (control, and a boundary)

```
Akun @wartajakarta yang berbasis di Bandung melaporkan dugaan pelanggaran kampanye di Kota
Surakarta.
Bandung → PUBLISHER ; Kota Surakarta → INCIDENT_LOCATION
```
Current: no finding. Proposed: no finding. Note the boundary explicitly: metadata
(`author_name`, profile location) is **not** in the request, so a fixture may only assert a
publisher base the *text* states. A metadata-only publisher is not representable today (§3.6).

### DL-05 — reporting location different from publisher location

```
JAKARTA – Laporan ini disusun dari Jakarta. Kantor redaksi kami di Surabaya. Dugaan politik uang
terjadi di Kota Malang.
JAKARTA → PUBLISHER ; Surabaya → PUBLISHER ; Kota Malang → INCIDENT_LOCATION
```
Current: warns on both `JAKARTA` and `Surabaya`. Proposed: WARN on `JAKARTA` only; `Surabaya`
is a valid `PUBLISHER` (tie phrase), `Kota Malang` keeps `INCIDENT_LOCATION`.

### DL-06 — explicit incident venue (role control)

```
JAKARTA – Massa menyerbu kantor Bawaslu Kota Bulukumba pada 4 Maret 2024.
JAKARTA → MENTION_ONLY ; Kota Bulukumba → INCIDENT_LOCATION
```
Current: warns on the incident row as `ROLE_UNSUPPORTED` — the conduct verb `menyerbu` is not an
incident cue, a pre-existing false positive unrelated to the publisher rule. (This paragraph
originally said `INSTITUTION_AS_INCIDENT`; that was wrong, and the measurement corrected it.)
Proposed: unchanged, and **no demotion**: the incident role survives. The implemented fixture
places the office in `Kota Makassar` instead of `Kota Bulukumba`, because Bulukumba is not in the
registry and the row fell back to the post's single province, which would have encoded an
unrelated resolver fallback in the fixture; the scenario is unchanged.

### DL-07 — explicit hearing venue (role control)

```
JAKARTA – Sidang lanjutan digelar di Pengadilan Negeri Jakarta Pusat.
JAKARTA → MENTION_ONLY ; Pengadilan Negeri Jakarta Pusat → ACTIVITY_LOCATION
```
Current: no finding. Proposed: no finding; `ACTIVITY_LOCATION` preserved.

### DL-08 — institutional jurisdiction (role control)

```
JAKARTA – Bawaslu Provinsi Jawa Timur menindaklanjuti laporan dugaan pelanggaran kampanye.
JAKARTA → MENTION_ONLY ; Bawaslu Provinsi Jawa Timur → INSTITUTIONAL_JURISDICTION
```
Current: no finding. Proposed: no finding.

### DL-09 — dateline and incident in the same city (two variants)

```
JAKARTA – Dugaan politik uang terjadi di Kecamatan Tebet, Jakarta Selatan, pada 3 Maret 2024.
(a) JAKARTA → MENTION_ONLY ; Kecamatan Tebet → INCIDENT_LOCATION
(b) JAKARTA → PUBLISHER      ; Kecamatan Tebet → INCIDENT_LOCATION
```
Current: (a) no finding, (b) `ROLE_UNSUPPORTED`. Proposed: (a) no finding, (b)
`C4_GEO_DATELINE_AS_PUBLISHER`; in both variants `Kecamatan Tebet` keeps `INCIDENT_LOCATION` and
the geography is identical (measured: `provinces ['31']`, `event_provinces ['31']` under both
roles). This is the case that proves the rule keys on the *row*, not on "a city name appears".

### DL-10 — multiple cities with different roles

```
SURABAYA – Bawaslu Kota Semarang mencatat dugaan pelanggaran kampanye di Kecamatan Gajahmungkur.
SURABAYA → PUBLISHER ; Bawaslu Kota Semarang → INSTITUTIONAL_JURISDICTION ;
Kecamatan Gajahmungkur → INCIDENT_LOCATION
```
Current: warns on `SURABAYA` only. Proposed: WARN on `SURABAYA` only; both other roles preserved.

### DL-11 — quoted or syndicated news content

```
Dikutip dari Warta Nusantara: JAKARTA – Dugaan pelanggaran kampanye dilaporkan ke Bawaslu Kota
Depok.
JAKARTA → PUBLISHER ; Kota Depok → ACTIVITY_LOCATION
```
Current: warns on `JAKARTA`. Proposed: WARN on `JAKARTA`, `dateline_scope=SYNDICATED`: the
dateline belongs to the cited outlet, so attributing it to *this* publisher is doubly
unsupported.

### DL-12 — ambiguous or insufficient geographic evidence

```
JAKARTA. Kasus itu masih ditelusuri.
JAKARTA → PUBLISHER
```
Current: warns. Proposed: WARN, `dateline_form=UPPERCASE_DOT`.

### DL-13 — negative control: a stated account base (no dateline)

```
Akun @wartajakarta yang berbasis di Jakarta melaporkan dugaan pelanggaran kampanye di Kota
Surakarta.
Jakarta → PUBLISHER ; Kota Surakarta → INCIDENT_LOCATION
```
Current: no finding. Proposed: no finding. (Same shape as the existing `GR-09` fixture; kept so
the dateline suite is self-contained.)

### DL-14 — negative control that defeats the current cue list

```
JAKARTA – Kasus itu dilaporkan media massa secara luas. Sidang berlangsung pekan lalu.
JAKARTA → PUBLISHER
```
Current: **no finding** (the word `media` satisfies the cue list). Proposed:
`C4_GEO_DATELINE_AS_PUBLISHER`. This fixture exists to prove the warning is evidence-based, not
word-based.

### Coverage against the brief

| Required scenario | Fixture |
| --- | --- |
| 1 bare uppercase dateline | DL-01, DL-12 |
| 2 dateline + unrelated biographical geography | DL-02 |
| 3 explicit publisher headquarters | DL-03 |
| 4 publisher location from source metadata | DL-04 (boundary stated) |
| 5 reporting location ≠ publisher location | DL-05 |
| 6 explicit incident venue | DL-06, DL-09 |
| 7 explicit hearing/activity venue | DL-07 |
| 8 institutional jurisdiction | DL-08, DL-10 |
| 9 dateline and incident in the same city | DL-09 |
| 10 multiple cities, different roles | DL-02, DL-05, DL-10 |
| 11 quoted or syndicated content | DL-11 |
| 12 ambiguous or insufficient evidence | DL-12 |
| positive control (`PUBLISHER` must survive) | DL-03, DL-04, DL-13 |
| control (`ACTIVITY_LOCATION` / `INCIDENT_LOCATION` must survive) | DL-06, DL-07, DL-09 |
| control that fails the current cue list | DL-03 (false positive), DL-14 (false negative) |

---

## 6. Task 5 — `V5-096` assessed

### 6.1 Why the raw answer selected `PUBLISHER`

1. The request carried the post text only — no author, platform or profile location (§2.3), so no
   metadata could contradict a publisher reading.
2. The dateline opens a **news section** (`JAKARTA – …`), all-capitals and dash-separated: the
   conventional journalistic mark of the desk that filed the copy. Under
   "`PUBLISHER` is the publisher's or the account's own geography", a filing desk is a natural
   reading of "own geography".
3. The prompt offered no counter-rule. `MENTION_ONLY` is described as "a place named with no
   evidence for another role" — and the model *had* a reason (the dateline form), so the tie broke
   toward `PUBLISHER` rather than `MENTION_ONLY`.
4. The post's other three places are plainly biographical (birth province, birth town, city of
   education); the model marked all three `MENTION_ONLY`, which shows it was discriminating
   between place types, not guessing. It treated the dateline as the one *publisher-ish* place.

That is why the answer is best described as **prompt-underdetermined** rather than arbitrary:
the model applied a real convention the instruction neither permits nor forbids.

### 6.2 Why `MENTION_ONLY` is the evidence-supported reference

The reference's semantics is evidential (§3.4). For this post: the reported conduct has no stated
place; the dateline's own sentence says nothing about the publisher or the account; the account is
a personal social-media account whose base the text never states. So no row-level evidence ties
the dateline capital to the publisher, and `MENTION_ONLY` is the only role the row's own evidence
supports. The frozen reference's own ambiguity note says as much in the reviewer's words, and the
milestone's independence rule is that the reference is not adjusted to fit the model.

### 6.3 Which proposed check detects it, and what it does

`C4_GEO_DATELINE_AS_PUBLISHER` (§6.4) fires on the `JAKARTA` row: the mention opens a paragraph,
is followed by an en dash, and its sentence carries no publisher tie.

* **Warn — never reject, never correct.** The role stays `PUBLISHER`, `role_raw` equals it, the
  comparison stays `MISMATCH`, and the replay stays 6/7.
* The finding records `mention`, `role_raw`, `role`, `dateline_form` and the sentence that was
  scanned, so a reviewer can audit the judgement without the post body in the log.

### 6.4 Is the model mistake still observable?

Yes, on four independent surfaces: the validated `roles` map keeps `PUBLISHER`; the diagnostic
carries `role_raw`; the comparison row keeps `MISMATCH` with both maps; the replay's
`raw_prediction` and `raw_score` (20/21) stay separate from the validated view. Nothing about
`V5-096`'s frozen reference, stored canary record or offline replay is rewritten by this
proposal.

---

## 7. Task 6 — the proposed implementation (not built)

### 7.1 Root cause

`PUBLISHER` is defined by subject, never by evidence, and the contract has no evidence field, so
the only publisher-adjacent signal in the text — the dateline — is the only thing the role can be
attached to. The existing guard is a vocabulary test that fires for the wrong reason, misses a
dateline with an incidental cue word, and flags correct newsroom statements. Nothing in the
pipeline can distinguish "the answer asserted a publisher" from "the answer proved one".

### 7.2 The semantic rule

§3.1–§3.2: six evidence types, one decision order, `PUBLISHER` only on an explicit publisher/account
tie, every dateline defaulting to `MENTION_ONLY`, reporting location resolving to `MENTION_ONLY`
because the vocabulary has no role for it.

### 7.3 Prompt clarification (justified — it is the only component that can improve the answer)

Replace the single `PUBLISHER` bullet in `GEO_NOTE` with three bullets. Measured cost: the
current `GEO_NOTE` is 1,495 characters (≈ 326 tokens at 4.58 chars/token); the replacement adds
699 characters (≈ +153 tokens), so `GEO_NOTE` grows to 2,194 characters (≈ 479 tokens, +47%). As
a share of the whole request it is small — ≈ +2.3% of a ~29.9k-character request whose post is
~5.4k characters — and it grows as the post shrinks. Proposed text:

```
- PUBLISHER is the publisher's or the account's own geography: a newsroom or editorial office,
  or an account's stated base. Use it only when the post itself ties the place to the publisher
  or the account - an office, an address, a stated base. It is never event geography.
- A publication dateline is not PUBLISHER. A bare place name that opens a news section, usually
  capitalised and followed by a dash or a full stop ("JAKARTA - "), records where the text was
  filed. It establishes neither the publisher's base nor any event geography: report it as
  MENTION_ONLY unless the post separately ties that place to the publisher, the account, the
  conduct or an activity.
- When a post states both a dateline and the publisher's own base, the base is PUBLISHER and the
  dateline is MENTION_ONLY.
```

The second bullet is the negative rule; the first and third are the positive controls that keep
the model from over-correcting. No prompt text is changed for any other role.

### 7.4 Validator logic (warning only)

One new check inside `geo_role_checks()`, plus a re-based `PUBLISHER` cue entry. Pseudocode:

```python
DATELINE_SEPARATORS = ("\u2013", "\u2014", "-", ".", ",")   # en dash, em dash, hyphen, full stop, comma
PUBLISHER_TIE_CUES = ("kantor redaksi", "redaksi", "kantor pusat", "berkedudukan di",
                      "berbasis di", "bermarkas di", "akun", "media ini", "kami di",
                      "editorial office", "headquarters")

def _dateline_form(source, mention, quote):
    """The separator that makes this mention a dateline, or "" when it is not one.

    A dateline is a bare place name at the start of a paragraph or sentence, immediately
    followed by a separator (optionally an outlet name then a dash). Position matters because
    the dateline may open a later news section, not the post.
    """
    for match in re.finditer(r"(?:^|\n|[.!?]\s+)\s*" + re.escape(mention) + r"\s*(\u2013|\u2014|-|\.|,)",
                             source or "", re.IGNORECASE):
        token = source[match.start():match.end()]
        if mention.isupper():
            return "UPPERCASE_" + _name_of(match.group(1))
        return "TITLE_" + _name_of(match.group(1))
    return ""
```

and in `geo_role_checks()`, for a `PUBLISHER` row:

```python
if role == "PUBLISHER":
    sentence = _mention_sentence(source, mention) or quote
    if not _has(sentence, PUBLISHER_TIE_CUES):
        form = _dateline_form(source, mention, quote)
        if form:
            add(row, "DATELINE_AS_PUBLISHER",
                "the place is a publication dateline (%s) and its sentence states no tie to the "
                "publisher or the account" % form)
        else:
            add(row, "ROLE_UNSUPPORTED",
                "no publisher tie in the mention or in its own sentence")
```

Design decisions, each tied to a measurement:

* **Position, not first line.** `V5-096`'s dateline opens a *later* section; a first-line rule
  would miss it (§2.6).
* **Separator required.** The separator is what distinguishes a dateline from an ordinary
  sentence-initial city name.
* **The tie test is relational.** `PUBLISHER_TIE_CUES` are phrases that tie a place to an outlet
  or account; the old word list is dropped for `PUBLISHER` so `Kantor redaksi kami di …` stops
  being flagged (§2.8).
* **Two codes, one outcome.** A dateline-only `PUBLISHER` gets `DATELINE_AS_PUBLISHER`; any other
  unsupported `PUBLISHER` keeps the existing `ROLE_UNSUPPORTED`. Both are `WARN`.
* **No role change.** No demotion, no promotion; `role_raw` continues to equal `role` for these
  rows.
* **Scope limit.** A dateline asserted as `INCIDENT_LOCATION` is a related but different failure;
  it is **not** included, to keep this milestone to one decision.

### 7.5 Files that would be affected (for the implementation milestone)

| File | Change |
| --- | --- |
| `backend/app/assessment_context_c4_20261225.py` | `GEO_NOTE` bullets; `ROLE_EVIDENCE_CUES["PUBLISHER"]` → tie phrases; new dateline test + `DATELINE_AS_PUBLISHER`; `GEO_CHECKS_VERSION` → `_3`; module docstring |
| `backend/app/assessment_layer1_c4_20261225.py` | `EXPECTED_PROMPT` → `_10`; `EXPECTED_GEO_CHECKS` → `_3` |
| `backend/app/c4_calibration_20261228.py` | `EXPECTED["prompt_version"]`, `EXPECTED["geo_checks"]` |
| `backend/app/ai_test_set_c4_20261225.py` | docstring identifier line only (it names the prompt version) |
| `backend/scripts/c4_canary.py` | `EXPECTED["prompt_version"]`, `EXPECTED["geo_checks"]` |
| `backend/tests/fixtures/c4_dateline_role_fixtures_20261228.json` | new 14-case fixture file (§5) |
| `backend/tests/test_c4_dateline_roles_20261228.py` | new tests: findings, role preservation, province/bucket invariance |
| `backend/tests/test_c4_geography_roles_20261228.py` | geo-checks version assertion; `GR-09` unchanged |
| `backend/tests/test_c4_deterministic_corrections_20261228.py` | geo-checks version assertion |
| `backend/tests/test_c4_calibration_preparation_20261228.py` | pinned prompt/geo-checks expectations |
| `backend/tests/test_c4_canary_20261225.py`, `test_c4_contract_20261225.py`, `test_c4_integration_20261225.py`, `test_c4_offline_calibration_20261228.py`, `test_c4_conduct_class_20261228.py`, `test_v5_079_ground_truth_preparation_20261225.py` | prompt/geo-checks version pins (all currently assert `LAYER1_PROMPT_20261225_9` and/or `C4_GEO_CHECKS_20261228_2`) |
| `docs/architecture/C4-DATELINE-PUBLISHER-20261228.md` | implementation record after approval |

### 7.6 Proposed version identifiers

| Identifier | From | To |
| --- | --- | --- |
| `PROMPT_VERSION` | `LAYER1_PROMPT_20261225_9` | `LAYER1_PROMPT_20261225_10` |
| `GEO_CHECKS_VERSION` | `C4_GEO_CHECKS_20261228_2` | `C4_GEO_CHECKS_20261228_3` |
| fixture file | — | `C4_DATELINE_FIXTURES_20261228_1` (`fixture_version`) |
| contract / wire / resolver / anchor / date / comparison | unchanged | unchanged |

The prompt and the checks are versioned separately on purpose: a run made under `_9` with
`C4_GEO_CHECKS_20261228_2` must stay readable, and a checks-only change must be distinguishable
from a prompt change.

### 7.7 Risks and limitations

1. **The check is a guard, not an understanding.** It recognises dateline *form*. A dateline with
   no separator, one inside an image caption, or one in a language it does not recognise will not
   fire. Stated, not hidden; a missed warning changes nothing.
2. **Comma-form datelines are ambiguous** (`Jakarta, Bandung, dan Surabaya` is a list, not a
   dateline). Mitigation: the comma separator is only recognised when the mention is fully
   uppercase and opens a paragraph, and the finding records the form so a reviewer can weigh it.
3. **The tie-phrase list is finite.** A genuine publisher statement phrased outside it will draw
   a warning. Warning-only, so the cost is review noise — but it is a real cost, and the list
   should be extended only from observed cases.
4. **Prompt changes are unmeasurable offline.** The prompt half of B can only be assessed by a
   paid run; this proposal claims no behaviour change from it.
5. **The comparison's verbatim mention keys** remain a latent measurement brittleness
   (`JAKARTA` ≠ `Jakarta`). Out of scope here; worth its own small correction.
6. **No new role.** "Reporting location" is still not representable; the fallback is
   `MENTION_ONLY`. A seventh role would be a schema and prompt change requiring its own approval.
7. **Scores do not move.** Under B, `V5-096` stays 6/7 and the batch stays 20/21. Anyone expecting
   the number to change should expect the opposite.

### 7.8 Expected behaviour for `V5-096` under B

* `roles` unchanged: the dateline capital stays `PUBLISHER`; the three biographical places stay
  `MENTION_ONLY`.
* one new diagnostic `C4_GEO_DATELINE_AS_PUBLISHER` with `mention=JAKARTA`, `role_raw=PUBLISHER`,
  `role=PUBLISHER`, `dateline_form=UPPERCASE_DASH`.
* the previous `ROLE_UNSUPPORTED` finding on that row is replaced by the specific code (same
  outcome, better reason).
* `geographic_roles` remains `MISMATCH`; replay stays 6/7; raw stays 20/21; frozen reference,
  canary record and offline replay untouched.

### 7.9 Would another paid evaluation be useful?

Not for this milestone — the whole proposal is verifiable offline against the stored answers and
synthetic fixtures, and a paid call would add no information about a warning-only check.

For the prompt half, a paid round is only meaningful **after** the clarification ships, and even
then three posts cannot separate a prompt effect from ordinary variance; five to eight posts with
dateline coverage would be the minimum useful size. The Batch 1 result rows record a lifetime
count of 48 against the 60-call ceiling (`BAWASLU_AI_TEST_SET_TOTAL_CALL_LIMIT`), so a small,
separately authorised round is affordable — but it should not be spent before the prompt text is
agreed. Recommendation: **no paid request now; consider one small round only after the prompt
change is approved and implemented.**

---

## 8. Constraints honoured in this milestone

* No code, prompt, schema, resolver or validator change; this document is the only write.
* No provider request; no paid call; nothing charged.
* Frozen references, stored canary results, the offline replay and `V5-079` untouched.
* No geographic-role demotion, no C5 work, no holdout access, no main/staging change, no merge or
  deployment, no Human Review / Command Center / Case Management change.
* No private benchmark record, post body or label set reproduced in this repository.

## 9. Approval requested

Approve one of:

* **B as specified** — prompt bullets (§7.3) + evidence-based warning (§7.4), versions per §7.6;
* **A only** — prompt bullets, no new check;
* **C** — prompt plus deterministic demotion (recorded here with its scoring consequence);
* or send the rule back with changes before any implementation starts.
