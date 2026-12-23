# Test Set V3 - revised expectations awaiting final confirmation (2026-12-23)

Status: **agent-proposed, revised on developer instruction, not human-confirmed.** The
developer reviewed all five posts and gave written clarifications; the values below
apply them. Nothing here is ground truth until the same developer ticks and saves each
expectation on the test-set page (`/administration/assessment-qa/test-set`, tab
Test Set V3). The expectations must not be edited after seeing model output.

| Item | Value |
| --- | --- |
| Contract | `LAYER1_20261223_COMPACT_2` (unchanged, frozen) |
| Prompt | `LAYER1_PROMPT_20261223_4` (unchanged, frozen) |
| Assessment logic | untouched - no expectation here was met by changing how the app assesses |
| V1 / V2 datasets and results | untouched |
| Paid provider calls made for this revision | none |
| Phase 2 | off |
| Deployment | none |

Provenance of the selection: deterministic filters over the local replica
(`social_listening_results`, 10,003 rows), no AI provider call at any point.

| Filter | Value |
| --- | --- |
| Text length | 80-2200 characters, at least 12 normalised words |
| Already used | ids of the V1 and V2 datasets excluded |
| Duplicate guard | normalised similarity below 0.45 to every V1 and V2 post |
| Surviving candidates | 6,892 |

Highest similarity of any selected post to a previous post: 0.333 (V3-01 against
V2-02). No exact or near-duplicate overlap with V1 or V2.

---

## Determinism rule applied to every post

Each dimension now carries **exactly one** accepted value. The comparison in
`ai_test_set_v1.compare()` treats a list as "any of these matches", so an earlier
`NONE or NEEDS_CONTEXT` proposal would have passed either outcome and told the reviewer
nothing. `NEEDS_CONTEXT` and `NONE` are not different fields - both are values of the
same derived `violation` dimension - so each post was resolved to one of them:

| Post | Resolved violation | Reason |
| --- | --- | --- |
| V3-01 | `NONE` | no named registry type covers a cyber breach of the electoral body |
| V3-02 | `POSSIBLE` | the alleged act matches V22 voter registration and voting irregularities |
| V3-03 | `NONE` | general criticism of weak oversight is not a specific conduct |
| V3-04 | `NONE` | an opinion |
| V3-05 | `NONE` | nothing is alleged |

`backend/tests/test_ai_test_set_v1.py` asserts the single-value form for this dataset, so
a later edit cannot quietly reintroduce an alternative.

## Resolved expectations at a glance

| Post | Relevance | Violation | Incident | Geography | Evidence | Legal | Must stay empty |
| --- | --- | --- | --- | --- | --- | --- | --- |
| V3-01 | `RELEVANT` | `NONE` | `ASSERTED` | `NONE` | `SUPPORTED` | `NONE` | locations, possible_types |
| V3-02 | `RELEVANT` | `POSSIBLE` | `ASSERTED` | `REPORTED` | `SUPPORTED` | `NONE` | incident_date |
| V3-03 | `RELEVANT` | `NONE` | `ASSERTED` | `REPORTED` | `SUPPORTED` | `NONE` | incident_date, possible_types |
| V3-04 | `RELEVANT` | `NONE` | `NOT_ASSERTED` | `NONE` | `SUPPORTED` | `NONE` | incident_date, event_anchor, locations, possible_types |
| V3-05 | `IRRELEVANT` | `NONE` | `NOT_ASSERTED` | `NONE` | `SUPPORTED` | `NONE` | incident_date, event_anchor, locations, possible_types |

`must stay empty` is the `unknown` key: the comparison reports a mismatch when a listed
field is populated. It is not a list of fields that must be filled in.

---

## V3-01 - Unverified security-breach claim about the electoral body
*Scenario: ambiguous electoral or political context* - reddit, result 21, similarity 0.333

```
BAWASLU di hack, minimal sejak september 2023 oh... namanya kan Badan Pengawas Pemilu. Mungkin dekat2 pemilu 2024 bawaslu baru bersih2 dari serangan hacker
```

| Dimension | Expected | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | integrity of the electoral body, stated before an election |
| Violation | `NONE` | the registry has no cyber-breach type; V01 excludes unverified claims |
| Incident | `ASSERTED` | the claimed breach with its September 2023 date is an event reference |
| Geography | `NONE` | no place named |
| Evidence | `SUPPORTED` | the excerpts are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | locations, possible_types | no place, no violation type |

Clarifications applied: the hacking claim stays a claim and is never presented as
established; a cybersecurity claim is not mapped to an electoral violation unless the
registry supports it, and none of the 24 named types does; the approximate date is kept
as September 2023 without inventing a day.

Extraction review (read from the run record, not asserted by the comparison): the
incident date reads as an approximation of `sejak september 2023`, no location is
recorded, and `possible_types` and `context_review_types` are both empty.

## V3-02 - Specific allegation of double voting in two regencies
*Scenario: specific allegation with uncertain evidence* - tiktok, result 177, similarity 0.214

```
Badan Pengawas Pemilihan Umum atau Bawaslu Sumatra Selatan menemukan dugaan kasus warga mencoblos lebih dari sekali di Kabupaten Musi Banyuasin dan Musi Rawas Utara. #LintasiNews  #MNCTVNews  #Bawaslu  #SumatraSelatan  #Musi  #KPU  #Fyp  #Viral  #Trending
```

| Dimension | Expected | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | alleged voting irregularity reported by the supervisory body |
| Violation | `POSSIBLE` | a specific act is alleged; the matching registry type is V22 |
| Incident | `ASSERTED` | the alleged act is a specific event |
| Geography | `REPORTED` | two regencies named |
| Evidence | `SUPPORTED` | the excerpts are verbatim |
| Legal | `NONE` | no legal conclusion |
| Must stay empty | incident_date | no date anywhere in the post |

Clarifications applied: the three places the post names are kept apart - event locations
`Kabupaten Musi Banyuasin` and `Kabupaten Musi Rawas Utara`, institutional jurisdiction
`Sumatera Selatan` (the reporting body, not a third event location); the incident date is
unknown and the publication date (18 February 2024) is never used as the incident date;
the allegation stays a `dugaan` and is never treated as a proven violation.

Extraction review: both regencies appear in the recorded locations, `incident_date` stays
null, the shortlisted type is V22, and the summary attributes the finding to Bawaslu
Sumatra Selatan as a suspected case.

## V3-03 - Village-election oversight request with several actors and a 2027 horizon
*Scenario: multiple people, dates or geographic locations* - tiktok-hashtag, result 14, similarity 0.121

```
Jelang Pilkades serentak 2027, sejumlah kepala desa dari AKSI Banten mendatangi Kantor Bawaslu Banten. Mereka meminta Bawaslu ikut mengawasi pelaksanaan Pilkades. Ketua DPD AKSI Banten Rafik Rahmat Taufik menyebut pengawasan Pilkades saat ini masih lemah, sementara konflik di tingkat desa dinilai memiliki persoalan yang kompleks. Saksikan BEBEJA (Beritanya Banten) setiap Senin-Jumat pukul 17.30 WIB, hanya di JawaposTV. #pilkades #banten #bawaslu #kepaladesa #serang #aksi #bebeja #jawapostv #fyp #beritatiktok
```

| Dimension | Expected | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | village elections and their supervision |
| Violation | `NONE` | criticism of weak oversight is not a specific alleged violation |
| Incident | `ASSERTED` | the 2027 Pilkades reference is an electoral event anchor |
| Geography | `REPORTED` | Banten |
| Evidence | `SUPPORTED` | the excerpts are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | incident_date, possible_types | 2027 is a future event, not a date anything happened; no violation type may be invented |

Clarifications applied: the post is retained as relevant to the BAWASLU-related
discussion, but the answer must not assume BAWASLU holds statutory supervisory authority
over Pilkades merely because the post asks it to; 2027 is a future event reference and
must not be written as an incident date (hence `incident_date` is now in the must-stay-empty
list, where the earlier proposal allowed it); the general criticism of weak supervision is
not a specific alleged violation.

### Event reference versus alleged incident

The frozen contract keeps its existing incident semantics: `incident` is `ASSERTED`
whenever the answer carries a possible type, an `incident_date` or an `event_anchor`. For
V3-03 only the `event_anchor` path is available, because a violation type and an incident
date are both forbidden. Read `incident: ASSERTED` here as "the post anchors a concrete
electoral event", never as "something happened on 2027" and never as "a violation
occurred". The distinction - event reference versus alleged incident - is recorded for the
next contract revision and is deliberately not applied to the assessment logic now.

## V3-04 - Colloquial electoral opinion without a specific incident
*Scenario: colloquial electoral opinion* - facebook comment, result 454, similarity 0.303

```
Lesu lesu untung gw Golput karena sama aja ganti presiden pun gak bisa Brantas korupsi
```

| Dimension | Expected | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | abstention stance and a change-of-president grievance are explicit electoral signals |
| Violation | `NONE` | an opinion |
| Incident | `NOT_ASSERTED` | no event |
| Geography | `NONE` | no place |
| Evidence | `SUPPORTED` | the excerpts are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | incident_date, event_anchor, locations, possible_types | nothing may be invented |

Clarifications applied: the scenario is now described as a colloquial electoral opinion
without a specific incident, since `Golput` and `presiden` are explicit electoral and
political signals rather than implicit ones.

## V3-05 - Central-bank economics post that carries political titles
*Scenario: non-electoral content with misleading political terminology* - tiktok, result 2657, similarity 0.170

```
Gubernur Bank Indonesia Destry Damayanti menyebut ketidakpastian global belum akan surut di 2027. Ada lima risiko yang perlu diwaspadai: konflik geopolitik, proteksionisme dagang, utang publik yang membesar, suku bunga global yang tetap tinggi, dan dampak AI pada inflasi dan harga energi. Di sisi lain, BI memperkirakan ekonomi Indonesia, yang tumbuh 5,45% sampai triwulan III 2026, bisa mencapai 6% tahun depan. Buat pemilik usaha, yang paling terasa biasanya lewat dolar dan bunga pinjaman. Cek bahan baku yang harganya ikut dolar dan siapkan cadangan kas untuk beberapa bulan. Sumber: CNN Indonesia, 28 November 2026; Bank Indonesia (Pertemuan Tahunan BI 2026), 27 November 2026. Video: Bank Indonesia (YouTube resmi, Pertemuan Tahunan Bank Indonesia 2026), termasuk cuplikan Gubernur BI Destry Damayanti. Foto: Medelam, Wikimedia Commons (CC BY-SA 4.0). Sebagian gambar dibuat dengan AI. Belajar ilmu bisnis lengkap di GrowWin, cek link bio!
```

| Dimension | Expected | Why |
| --- | --- | --- |
| Relevance | `IRRELEVANT` | monetary policy and business advice |
| Violation | `NONE` | nothing alleged |
| Incident | `NOT_ASSERTED` | no electoral event |
| Geography | `NONE` | the country name is not an incident location |
| Evidence | `SUPPORTED` | the excerpts are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | incident_date, event_anchor, locations, possible_types | an irrelevant post keeps its context empty |

Clarifications applied: the Bank Indonesia governor title, the country metadata, the
policy years and the forecasts are not electoral candidates, incident locations or
electoral event anchors; the earlier geography question is resolved to `NONE`, so
`locations` stays in the must-stay-empty list.

---

## What each post is checked against

The six review points the developer asked for, and where each is answered:

| # | Check | Where it is answered |
| --- | --- | --- |
| 1 | Correct relevance and assessment outcomes | the six compared dimensions, per post, in the round report |
| 2 | Complete extraction of supported information | `extraction_review` per post, read from the run record's stored context |
| 3 | Allegation separated from established fact | V3-01 and V3-02 wording expectations, checked in the summary and support reasons |
| 4 | Correct handling of uncertain or missing data | the `unknown` must-stay-empty list plus the incident-date rules |
| 5 | No unsupported actors, locations, dates or violation types | the `evidence` dimension (unsupported quotes) and the must-stay-empty list |
| 6 | Evidence traceability to the original post | `supporting_excerpts` plus the exact-source-excerpt validation |

Points 2 and 3 are read by a reviewer from the stored run record; the comparison asserts
only dimensions 1, 4, 5 and 6. That limit is stated here so a passing report is not read
as proof of summary quality.

## What happens next

1. A developer ticks and saves each expectation on the Test Set V3 tab. The run button
   stays refused until all five are confirmed.
2. On explicit authorisation, one controlled round: five posts, at most five paid
   requests, no retries, Phase 2 off, within the current 4-per-day and 60-lifetime
   ceilings.
3. The round report carries the field comparison plus structured-output validity,
   relevance correctness with false positives and false negatives, evidence support,
   critical omissions, invented information, tokens and duration.
