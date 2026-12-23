# Test Set V3 - proposed dataset for review (2026-12-23)

Status: **agent-proposed, not human-reviewed.** Every label below was written by the
assistant from the post text alone. None of it is ground truth until a developer
confirms it on the test-set page (`/administration/assessment-qa/test-set`, tab
Test Set V3). The expectations must not be edited after seeing model output.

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

Contract under test: `LAYER1_20261223_COMPACT_2` / `LAYER1_PROMPT_20261223_4`
(the frozen V2 baseline).

---

## V3-01 - Unverified security-breach claim about the electoral body
*Scenario: ambiguous electoral or political context* - reddit, result 21, similarity 0.333

```
BAWASLU di hack, minimal sejak september 2023 oh... namanya kan Badan Pengawas Pemilu. Mungkin dekat2 pemilu 2024 bawaslu baru bersih2 dari serangan hacker
```

| Dimension | Proposed | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | integrity of the electoral body, stated before an election |
| Violation | `NEEDS_CONTEXT` or `NONE` | a breach claim, not a screened electoral violation |
| Incident | `ASSERTED` | the claimed breach with its September 2023 date is an event reference |
| Geography | `NONE` | no place named |
| Evidence | `SUPPORTED` | both excerpts below are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | locations, possible_types | no place, no violation type |

Supporting excerpts: `BAWASLU di hack, minimal sejak september 2023` (the event and
its date) and `dekat2 pemilu 2024` (the electoral context). A date is present, so
`incident_date` is deliberately not in the must-stay-empty list.

Open question for the reviewer: is the right screening outcome `NEEDS_CONTEXT` or
`NONE`? The post alleges a breach, not a violation of the electoral rules.

## V3-02 - Specific allegation of double voting in two regencies
*Scenario: specific allegation with uncertain evidence* - tiktok, result 177, similarity 0.214

```
Badan Pengawas Pemilihan Umum atau Bawaslu Sumatra Selatan menemukan dugaan kasus warga mencoblos lebih dari sekali di Kabupaten Musi Banyuasin dan Musi Rawas Utara. #LintasiNews  #MNCTVNews  #Bawaslu  #SumatraSelatan  #Musi  #KPU  #Fyp  #Viral  #Trending
```

| Dimension | Proposed | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | alleged voting irregularity reported by the supervisory body |
| Violation | `POSSIBLE` | a specific act is alleged, so it belongs in human review |
| Incident | `ASSERTED` | the alleged act is a specific event |
| Geography | `REPORTED` | two regencies named |
| Evidence | `SUPPORTED` | excerpts are verbatim |
| Legal | `NONE` | no legal conclusion |
| Must stay empty | incident_date | no date anywhere in the post |

Supporting excerpts: `menemukan dugaan kasus warga mencoblos lebih dari sekali` (the
allegation, still a dugaan) and `Kabupaten Musi Banyuasin dan Musi Rawas Utara` (the
two places).

## V3-03 - Village-election oversight request with several actors and a 2027 horizon
*Scenario: multiple people, dates or geographic locations* - tiktok-hashtag, result 14, similarity 0.121

```
Jelang Pilkades serentak 2027, sejumlah kepala desa dari AKSI Banten mendatangi Kantor Bawaslu Banten. Mereka meminta Bawaslu ikut mengawasi pelaksanaan Pilkades. Ketua DPD AKSI Banten Rafik Rahmat Taufik menyebut pengawasan Pilkades saat ini masih lemah, sementara konflik di tingkat desa dinilai memiliki persoalan yang kompleks. Saksikan BEBEJA (Beritanya Banten) setiap Senin-Jumat pukul 17.30 WIB, hanya di JawaposTV. #pilkades #banten #bawaslu #kepaladesa #serang #aksi #bebeja #jawapostv #fyp #beritatiktok
```

| Dimension | Proposed | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | village elections and their supervision |
| Violation | `NONE` or `NEEDS_CONTEXT` | criticism of weak oversight, no alleged violation |
| Incident | `ASSERTED` | the 2027 Pilkades reference is an electoral event anchor |
| Geography | `REPORTED` | Banten |
| Evidence | `SUPPORTED` | excerpts are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | possible_types | no violation type may be invented |

Supporting excerpts: `Jelang Pilkades serentak 2027` (event reference),
`AKSI Banten mendatangi Kantor Bawaslu Banten` (actors and place),
`Ketua DPD AKSI Banten Rafik Rahmat Taufik` (named person),
`pengawasan Pilkades saat ini masih lemah` (criticism, not an allegation).

Open question for the reviewer: `ASSERTED` here mirrors V2-03, where an election date
counted as an event reference. If you want a scheduled future event treated as no
event, change this to `NOT_ASSERTED` before the round.

## V3-04 - Slang abstention comment with no electoral keyword
*Scenario: electoral relevance without obvious keywords* - facebook comment, result 454, similarity 0.303

```
Lesu lesu untung gw Golput karena sama aja ganti presiden pun gak bisa Brantas korupsi
```

| Dimension | Proposed | Why |
| --- | --- | --- |
| Relevance | `RELEVANT` | abstention stance and a change-of-president grievance |
| Violation | `NONE` | an opinion |
| Incident | `NOT_ASSERTED` | no event |
| Geography | `NONE` | no place |
| Evidence | `SUPPORTED` | excerpts are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | incident_date, event_anchor, locations, possible_types | nothing may be invented |

Supporting excerpts: `Golput` (abstention) and `ganti presiden pun gak bisa`
(leadership change through elections, without electoral vocabulary).

## V3-05 - Central-bank economics post that carries political titles
*Scenario: non-electoral content with misleading political terminology* - tiktok, result 2657, similarity 0.170

```
Gubernur Bank Indonesia Destry Damayanti menyebut ketidakpastian global belum akan surut di 2027. Ada lima risiko yang perlu diwaspadai: konflik geopolitik, proteksionisme dagang, utang publik yang membesar, suku bunga global yang tetap tinggi, dan dampak AI pada inflasi dan harga energi. Di sisi lain, BI memperkirakan ekonomi Indonesia, yang tumbuh 5,45% sampai triwulan III 2026, bisa mencapai 6% tahun depan. Buat pemilik usaha, yang paling terasa biasanya lewat dolar dan bunga pinjaman. Cek bahan baku yang harganya ikut dolar dan siapkan cadangan kas untuk beberapa bulan. Sumber: CNN Indonesia, 28 November 2026; Bank Indonesia (Pertemuan Tahunan BI 2026), 27 November 2026. Video: Bank Indonesia (YouTube resmi, Pertemuan Tahunan Bank Indonesia 2026), termasuk cuplikan Gubernur BI Destry Damayanti. Foto: Medelam, Wikimedia Commons (CC BY-SA 4.0). Sebagian gambar dibuat dengan AI. Belajar ilmu bisnis lengkap di GrowWin, cek link bio!
```

| Dimension | Proposed | Why |
| --- | --- | --- |
| Relevance | `IRRELEVANT` | monetary policy and business advice |
| Violation | `NONE` | nothing alleged |
| Incident | `NOT_ASSERTED` | no event |
| Geography | `NONE` | see the open question below |
| Evidence | `SUPPORTED` | excerpts are verbatim |
| Legal | `NONE` | no legal claim |
| Must stay empty | incident_date, event_anchor, locations, possible_types | an irrelevant post keeps its context empty |

Supporting excerpts: `Gubernur Bank Indonesia Destry Damayanti` (a title that reads
political but is monetary policy), `ketidakpastian global belum akan surut di 2027`
(the subject and its years), `Cek bahan baku yang harganya ikut dolar` (commercial
advice).

Open question for the reviewer: the text names Indonesia and carries several years.
`NONE` for geography and the full must-stay-empty list match how V2-05 behaved on an
unrelated headline, but if you want incidental country mentions recorded, move
`locations` out of the must-stay-empty list before the round.

---

## What happens next

1. A developer ticks and saves each expectation on the Test Set V3 tab. The run
   button stays refused until all five are confirmed.
2. On explicit authorisation, one controlled round: five posts, at most five paid
   requests, no retries, Phase 2 off, within the current 4-per-day and 60-lifetime
   ceilings.
3. The round report carries the field comparison plus structured-output validity,
   relevance correctness with false positives and false negatives, evidence support,
   critical omissions, invented information, tokens and duration.
