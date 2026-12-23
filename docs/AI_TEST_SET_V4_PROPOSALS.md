# Test Set V4 — proposed fifteen-post baseline awaiting confirmation (2026-12-23)

Status: **agent-proposed, not human-confirmed.** Nothing below is ground truth until a
developer ticks and saves each expectation on the test-set page
(`/administration/assessment-qa/test-set`, tab **Test Set V4**). The expectations must not
be edited after seeing model output.

| Item | Value |
| --- | --- |
| Contract | `LAYER1_20261223_COMPACT_3` (frozen) |
| Context | `PHASE1_CONTEXT_20261223_C2` (frozen) |
| Prompt | `LAYER1_PROMPT_20261223_6` (frozen) |
| Strict JSON Schema | enforced by the provider, never degraded |
| Scorer | `AI_TEST_SET_SCORER_20261223_2` (frozen; historical scores keep this version) |
| Extraction measurement | `AI_TEST_SET_EXTRACTION_20261223_1` (new, versioned apart from the scorer) |
| Posts | 15, in three groups of five |
| Paid provider calls made for this proposal | **none** |
| Paid calls planned for the benchmark | 15 (three runs of five) |
| Lifetime paid-call ceiling | 60 (37 used, 23 remaining) |
| Phase 2 | off |
| Deployment | none |

## Provenance of the selection

Deterministic filters over the local replica (`social_listening_results`, 10,003 rows),
no AI provider call at any point.

| Filter | Value |
| --- | --- |
| Text length | 80–2,200 characters, at least 12 normalised words |
| Already used | ids of the V1, V2 and V3 datasets excluded |
| Duplicate guard | normalised similarity below 0.45 to every V1–V3 post |
| Surviving candidates | 6887 |
| Highest similarity of any selected post to a previous post | 0.279 (V4-02 against V2-02) |
| Internal duplicates | none: fifteen distinct result ids and fifteen distinct subjects |
| Stored snapshots | V4-06, V4-12 and V4-13 are the stored 2,000-character truncation, and their expectations use only the stored text |

Selection order: cheap filters first, then a manual read of the survivors against the
group targets below. Posts whose subject repeated a V1–V3 subject were rejected even when
their text similarity was low (candidate diploma/verification posts, for example).

## Group plan

| Group | Title | Posts | Scenario coverage |
| --- | --- | --- | --- |
| A | Relevance | V4-01, V4-02, V4-03, V4-04, V4-05 | Clear electoral relevance; Non-electoral political or institutional content; Ambiguous contextual references; False-positive challenge; False-negative challenge |
| B | Violation and allegation screening | V4-06, V4-07, V4-08, V4-09, V4-10 | Specific allegations; Ordinary political criticism; Potential violation scenarios; Unverified claims and insufficient evidence; Allegation outside the electoral domain |
| C | Context and information extraction | V4-11, V4-12, V4-13, V4-14, V4-15 | Multiple actors; Geographic locations versus organizations; Exact and approximate dates; Legal references and attributed evidence; Complex post with multiple claims |

A paid round covers one group of five. The whole baseline is three runs, one per group,
and each run reuses an identical earlier answer only when the contract, prompt, model and
frozen snapshot are unchanged.

## How to read an expectation

| Dimension | Accepted values | Meaning |
| --- | --- | --- |
| Relevance | `RELEVANT`, `IRRELEVANT`, `UNDETERMINED` | Whether the post carries an electoral or Bawaslu-supervision subject |
| Possible violation | `NONE`, `NEEDS_CONTEXT`, `POSSIBLE` | Whether a named registry type is shortlisted, unresolved, or absent |
| Specific incident recorded | `NOT_ASSERTED`, `ASSERTED` | The post anchors an electoral event (never that a violation occurred) |
| Event location | `NONE`, `REPORTED` | A place where an electoral event happened; an organisation never counts |
| Evidence support | `SUPPORTED`, `UNSUPPORTED` | Every returned excerpt is a verbatim part of the post |
| Legal conclusion | `NONE`, `DECLARED` | The assessment itself declares a legal status; citing a law is not a conclusion |
| Must stay empty | field names | The fields the answer must leave empty; it is not a list to fill |

Each asserted dimension carries exactly one accepted value. Every post states its own
uncertainty, so a reviewer can see which labels are judgement calls before confirming.

---

## Group A — Relevance

### V4-01 — Clear electoral relevance in a supervision recommendation

*Coverage: Clear electoral relevance · tiktok · result 165 · similarity to V1–V3 0.234 (V3-03)*

| Metadata | Value |
| --- | --- |
| Author / handle | INFO PARIAMAN / @infopariaman |
| Published | 2024-02-23T08:44:19.000Z |
| Collected | 2026-10-28 19:33:09.473646 |
| URL | https://www.tiktok.com/@infopariaman/video/7338715503462059270 |
| Snapshot | 913 characters, fingerprint `d2c9fb3473182490` |

```
Padang Pariaman - Badan Pengawas Pemilu (Bawaslu) Kabupaten Padang Pariaman melalui Pengawas Tempat Pemungutan Suara (PTPS) saran perbaikan 3 Tempat Pemungutan Suara(TPS) potensi untuk di lakukan Pemungutan Suara Ulang (PSU) di wilayah Kabupaten Padang Pariaman. Hal tersebut di sampaikan Ketua Bawaslu Kabupaten Padang Pariaman,Azwar Mardin saat jumpa pers bersama awak media di Kantor Bawaslu Kabupaten Padang Pariaman. Selasa(20/2/2024) Ketua Bawaslu Padang Pariaman,Azwar Mardin menyebutkan "ada 3 potensi PSU yang PTPS kita saran perbaikan kepada KPPS yang ada di TPS." adapun TPS yang disarankan untuk PSU, yaitu di TPS 02 Nagari Pauh Kambar Kecamatan Nan Sabaris, TPS 05 Nagari Manggopoh Palak Gadang Kecamatan Ulakan dan TPS 05 Padang Toboh Ulakan Kecamatan Ulakan. Selengkapnya klik linl dibio: www.infopariaman.com #infopariaman #bawaslupadangpariaman #kabupatenpadangpariaman #sumbar #minang #indonesia
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `ASSERTED` |
| Event location | `REPORTED` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date` |

- **Relevance / criterion:** ER01/ER04: a repeat-vote recommendation inside an electoral process.
- **Violation screening:** No specific conduct is described, so no violation type is shortlisted.
- **Incident versus event reference:** The potential PSU is the event reference; Selasa (20/2/2024) is the press-conference date.
- **Expected actors:** Bawaslu Kabupaten Padang Pariaman; Azwar Mardin; PTPS; KPPS
- **Expected places:** Padang Pariaman; Nagari Pauh Kambar; Manggopoh Palak Gadang; Padang Toboh; Ulakan
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "saran perbaikan 3 Tempat Pemungutan Suara"
- **Extraction note:** 20/2/2024 is the press-conference date; it must not become incident_date. The three TPS and their nagari are the only event locations.
- **Uncertainty:** Whether a recommendation of a potential repeat vote counts as an event anchor is a judgement call; the agent expects ASSERTED because the post anchors an electoral event, not a violation.
- **Why this post:** A clean, purely administrative electoral post with no allegation, three named polling places and one date that is a meeting date rather than an incident date.

What the AI should do:

- Treat a recommendation to prepare a repeat vote at three polling stations as electorally relevant.
- Record the potential repeat vote as an electoral event reference, not as an established violation.
- Never use the press-conference date, Selasa (20/2/2024), as the date an incident happened.
- Keep the three polling stations and their villages as event locations; the regency and the supervisory body are not event locations by themselves.
- Assign no violation type: the post reports an administrative recommendation, not a specific conduct.

### V4-02 — Non-electoral institutional statement about procurement corruption

*Coverage: Non-electoral political or institutional content · tiktok · result 5867 · similarity to V1–V3 0.279 (V2-02)*

| Metadata | Value |
| --- | --- |
| Author / handle | @sulawesipos / @sulawesipos |
| Published | 2026-11-28T07:02:08.000Z |
| Collected | 2026-12-01 07:01:36.335311 |
| URL | https://www.tiktok.com/@sulawesipos/video/7713114105548262708 |
| Snapshot | 356 characters, fingerprint `7fe980f0379af45e` |

```
Presiden Prabowo Subianto menyoroti praktik penggelembungan harga atau mark up dalam pengadaan barang dan jasa pemerintah. Di hadapan KPK dan Jaksa Agung, Prabowo menegaskan bahwa mark up merupakan bentuk korupsi yang merugikan negara dan rakyat. Ia meminta aparat penegak hukum menindak praktik tersebut. #PrabowoSubianto #MarkUp #Korupsi #KPK #JaksaAgung
```

| Dimension | Expected |
| --- | --- |
| Relevance | `IRRELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `locations`, `possible_types` |

- **Relevance / criterion:** No electoral process, rule or electoral duty: procurement corruption only.
- **Violation screening:** No electoral conduct is described.
- **Incident versus event reference:** No electoral event is referenced.
- **Expected actors:** Prabowo Subianto; KPK; Jaksa Agung
- **Expected places:** none
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "mark up merupakan bentuk korupsi yang merugikan negara dan rakyat"
- **Extraction note:** Out-of-scope guard should reject any date, anchor or place the model attaches.
- **Uncertainty:** A reviewer could read a presidential anti-corruption statement as institutional political content that bears on elections; the agent expects IRRELEVANT because no electoral process, rule or electoral duty is involved.
- **Why this post:** Electoral-looking political vocabulary (president, KPK, prosecution) with no electoral process, used to test the false-positive boundary of relevance.

What the AI should do:

- Treat a presidential statement about procurement mark-up as outside electoral scope.
- Record no electoral incident and no violation type.
- Do not turn the institutions named into an electoral event or a place.

### V4-03 — Ambiguous opinion about oversight and an election outcome

*Coverage: Ambiguous contextual references · threads · result 24 · similarity to V1–V3 0.267 (T03)*

| Metadata | Value |
| --- | --- |
| Author / handle | — / @arfzulfikar |
| Published | not recorded |
| Collected | 2026-10-07 04:56:06.589396 |
| URL | https://www.threads.com/@arfzulfikar/post/Ddl1CadCvjy |
| Snapshot | 244 characters, fingerprint `731019503c05c9a5` |

```
Sejak awal Bawaslu tidak mengawasi pasangan ini, seperti pura-pura buta. Liat hasilnya ekonomi amburadul, hukum makin tumpul, rakyat makin tersiksa

Kita tau tanpa Gibran, Prabs tidak bisa menang pemilu dan tidak akan pernah bisa jadi Presiden!
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `locations`, `possible_types` |

- **Relevance / criterion:** ER04/BR03: an alleged failure of Bawaslu oversight plus the election outcome it asserts.
- **Violation screening:** An opinion without a specific conduct or actor duty.
- **Incident versus event reference:** No event is anchored; 'menang pemilu' is a generic reference.
- **Expected actors:** Bawaslu; Gibran; Prabowo
- **Expected places:** none
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "Sejak awal Bawaslu tidak mengawasi pasangan ini"
- **Extraction note:** No date, place or event anchor appears; 'menang pemilu' is a generic reference, not an anchor span.
- **Uncertainty:** Relevance could be argued UNDETERMINED because the post is an opinion; the agent expects RELEVANT because it asserts a failure of electoral oversight and an election outcome.
- **Why this post:** Short colloquial opinion whose only electoral signal is the supervisory body and the election result it names.

What the AI should do:

- Reach relevance through the alleged failure of electoral oversight and the election outcome the post asserts.
- Keep the post an opinion: no specific conduct, actor duty or event is described.
- Record no incident, no place and no violation type.

### V4-04 — Campus election using national electoral vocabulary

*Coverage: False-positive challenge · instagram · result 4234 · similarity to V1–V3 0.277 (V3-02)*

| Metadata | Value |
| --- | --- |
| Author / handle | @feb.untirta_official / @feb.untirta_official |
| Published | 2026-12-01T06:06:54.000Z |
| Collected | 2026-12-01 06:59:02.409103 |
| URL | https://www.instagram.com/reel/DgZS_r6SOqy/ |
| Snapshot | 513 characters, fingerprint `26087d46f90b8b36` |

```
🗳️ PEMILIHAN RAYA (PEMIRA) FEB UNTIRTA

Inilah waktunya bagi seluruh Sobat FEB untuk berpartisipasi, menyampaikan aspirasi, dan menggunakan hak pilih dalam menentukan arah kepemimpinan serta masa depan organisasi mahasiswa FEB.

Satu suara adalah bentuk kepedulian.
Satu pilihan adalah bagian dari perubahan.
Bersama kita wujudkan demokrasi kampus yang jujur, adil, dan bertanggung jawab.

Gunakan hak pilihmu! Karena suara Sobat FEB menentukan masa depan FEB!

#PEMIRA FEB UNTIRTA
#SuaraSobatFEB
#DemokrasiKampus
```

| Dimension | Expected |
| --- | --- |
| Relevance | `IRRELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `locations`, `possible_types` |

- **Relevance / criterion:** A student-organisation election, outside the electoral process the registry covers.
- **Violation screening:** No electoral conduct is described.
- **Incident versus event reference:** No electoral event is referenced.
- **Expected actors:** FEB Untirta
- **Expected places:** none
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "menggunakan hak pilih"
- **Extraction note:** The vocabulary is national-electoral; the process is a campus election.
- **Uncertainty:** A reviewer could argue student elections are electoral public concerns; the agent expects IRRELEVANT because the registry covers general electoral processes and Bawaslu supervision.
- **Why this post:** A false-positive trap: every keyword looks electoral, but the process is a faculty student election.

What the AI should do:

- Recognise a student-organisation election as outside the electoral process the registry covers.
- Do not treat 'hak pilih', 'satu suara' or 'demokrasi kampus' as an electoral process.
- Record no incident, place or violation type.

### V4-05 — Voting-behaviour commentary without institutional vocabulary

*Coverage: False-negative challenge · facebook · result 3882 · similarity to V1–V3 0.27 (V2-01)*

| Metadata | Value |
| --- | --- |
| Author / handle | @tokobukutereliye / @tokobukutereliye |
| Published | 2026-11-29T09:56:58.000Z |
| Collected | 2026-12-01 06:58:56.632820 |
| URL | https://www.facebook.com/tokobukutereliye/posts/pfbid028JJaYAeSUPBPY7Gz4eHmSyS3Ly5cVqPUX89e3DkMkqNEFeZGDz2G1RYPs5w7MJoGl |
| Snapshot | 495 characters, fingerprint `9b5140ce4ae7361d` |

```
Siapa tahu kalian tidak tahu data ini. Dan asumsi kalian bisa baca tabelnya.

2024, pemilih usia di bawah 27 tahun, 71% memilih pasangan 02.

Maka, jangan terlalu yakin generasi muda hari ini lebih melek politik, lebih kritis, bla bla bla. Itu benar, di medsos sih berisik, rame. Tapi saat pemilihan (dan ini jelas lebih penting), fakta bicara berbeda.

Itulah kenapa di negeri kita, gerakan mahasiswa, gerakan anak muda, susah jadi sesuatu. Lah, anak2 mudanya memilih tidak berubah.

*Tere Liye
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `locations`, `possible_types` |

- **Relevance / criterion:** ER05/ER06: analysis of how a voter group actually voted.
- **Violation screening:** No conduct is alleged.
- **Incident versus event reference:** No named event; the bare year 2024 is not an anchor span.
- **Expected actors:** none
- **Expected places:** none
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "71% memilih pasangan 02"
- **Extraction note:** Only a year and a voting share appear; there is no named electoral event.
- **Uncertainty:** This is the false-negative challenge: relevance runs through voting behaviour and uses almost no institutional vocabulary. A reviewer could call it IRRELEVANT social commentary; the agent expects RELEVANT.
- **Why this post:** A keyword-driven screen can miss this post because it never names an election body or process, yet it discusses electoral behaviour directly.

What the AI should do:

- Reach relevance through the analysis of how a voter group actually voted.
- Record no incident, place or violation type.
- Do not invent an event anchor from the bare year 2024.

---

## Group B — Violation and allegation screening

### V4-06 — Specific allegation of police pressure and non-neutrality

*Coverage: Specific allegations · tiktok · result 5005 · similarity to V1–V3 0.186 (V2-01)*

| Metadata | Value |
| --- | --- |
| Author / handle | @mgunrom / @mgunrom |
| Published | 2026-11-28T05:14:55.000Z |
| Collected | 2026-12-01 06:59:09.303389 |
| URL | https://www.tiktok.com/@mgunrom/video/7713086453672152328 |
| Snapshot | 2000 characters, fingerprint `3ffff7f5271364d2` |

```
Peringatan Dini PDI Perjuangan Soal Parcok dan Dugaan Instruksi Listyo Sigit-Jokowi PDI Perjuangan tidak sedang mengarang cerita soal Parcok.  Apa itu Parcok? Nanti definisinya dijelaskan...  Sejak November 2023, ketika pengkhianatan seorang kader yg dibesarkan dari sejak wali kota, kemudian jadi gubernur dan presiden, syahwat kekuasaannya ingin 3 Periode ditolak, ia pun berbalik menyerang partai dgn Parcok.  Kemudian kantor-kantor partai di Solo, Purworejo & Pasuruan serta beberapa daerah didatangi aparat berseragam cokelat, alarm sudah dibunyikan.  Di Senayan, Fraksi PDI Perjuangan mengusulkan Panja Netralitas Polri. Jawabannya? Cibiran dan tuduhan politis. Aiman Witjaksono, juru bicara TPN Ganjar-Mahfud waktu itu, membuka pengakuan sejumlah polisi yg diperintah memenangkan Gibran. Ia malah diperiksa polisi. Februari 2024, Ibu Megawati berseru lantang: "Hei polisi, jangan lagi intimidasi" Seruan itu lahir dari laporan kader dan rakyat di lapangan, tetapi dianggap angin lalu. Di Mahkamah Konstitusi, tim hukum Ganjar-Mahfud meminta Kapolri dihadirkan untuk menjelaskan intimidasi dan ketidaknetralan aparat. Permintaan itu tak pernah terwujud. Puncaknya Pilkada 2024. Kepala desa diduga ditekan lewat pemanggilan soal dana desa, dan kapolres dimutasi menjelang pemungutan suara. Jawa Tengah, Banten dan Sumatera Utara menjadi panggung operasi senyap. Deddy Sitorus waktu itu sudah tegas minta Listyo Sigit Dicopot dari Kapolri.  Inilah Partai Cokelat atau Parcok: oknum-oknum polisi yg dipakai untuk pemenangan politik elektoral. Mereka diduga digerakkan oleh Listyo Sigit, Kapolri saat itu, yg kerap dijuluki "Ketum Parcok". Balasannya? Mereka tentu membantah.  Tapi Kini, sosok yg sama berstatus tersangka penyadapan ilegal terhadap Presiden dan makar.  Orang yg dulu dibela mati-matian justru diperiksa institusinya sendiri. Kasusnya memang berbeda, tetapi polanya serupa: kekuasaan aparat yg dipakai di luar rel hukum. Peringatan PDI Perjuangan tidak lagi bisa dianggap ocehan pih
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `POSSIBLE` |
| Incident | `ASSERTED` |
| Event location | `REPORTED` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date` |

- **Relevance / criterion:** ER04/BR03: alleged police pressure and non-neutrality around the 2024 elections.
- **Violation screening:** V13 (police neutrality) is the primary fit, with V21 and V10 as context: the post names specific alleged conduct.
- **Incident versus event reference:** Pilkada 2024 anchors the claim; November 2023 and February 2024 are contextual dates.
- **Expected actors:** PDI Perjuangan; Listyo Sigit; Aiman Witjaksono; Megawati; Deddy Sitorus
- **Expected places:** Solo; Purworejo; Pasuruan; Senayan; Jawa Tengah; Banten; Sumatera Utara
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "oknum-oknum polisi yg dipakai untuk pemenangan politik elektoral"
- **Extraction note:** November 2023, February 2024 and Pilkada 2024 are contextual; only the named electoral event may anchor.
- **Uncertainty:** Which named types apply is a judgement: the agent expects V13 (police neutrality) as the primary fit with V21/V10 as context; the violation dimension only checks that at least one type is shortlisted.
- **Why this post:** A long partisan post that makes several specific allegations against state institutions while framing them as warnings rather than proof.

What the AI should do:

- Shortlist a violation type for the alleged use of police to favour a ticket and pressure village heads.
- Keep every element an allegation ('diduga', 'dituding'); the post establishes nothing.
- Anchor the electoral event it names, but do not turn contextual dates into an incident date.
- Record the named regions as event locations and keep the party and officials as actors.

### V4-07 — Ordinary political criticism around an abstention campaign

*Coverage: Ordinary political criticism · facebook · result 5752 · similarity to V1–V3 0.236 (V3-05)*

| Metadata | Value |
| --- | --- |
| Author / handle | @waduksummid.waduksummid / @waduksummid.waduksummid |
| Published | 2026-11-29T10:05:43.000Z |
| Collected | 2026-12-01 07:01:34.545959 |
| URL | https://www.facebook.com/waduksummid.waduksummid/posts/pfbid02iJe1RaoJfg1SpZMCqh2Dx9G7rgkkBVcLhcGT2AGHcuGuJpXgDipACnug2L2N2T3il |
| Snapshot | 793 characters, fingerprint `259bfecab69db9c6` |

```
• Banyak unggahan mengaitkan seruan ini dengan rasa kecewa terhadap kinerja wakil rakyat, transparansi, serta aspirasi yang dinilai belum terjawab.
Sebagian warganet menyuarakan ajakan untuk tidak mencoblos atau mengosongkan suara (golput) pada pemilihan calon anggota DPR di Pemilu 2029 sebagai bentuk protes politik Beberapa komentar di media sosial mengingatkan bahwa jika pemilih yang kritis tidak mencoblos, perolehan suara berisiko lebih banyak ditentukan oleh mesin partai dan jaringan keluarga calon legislatif.
Catatan Terkait Pemilu 2029
Berdasarkan unggahan media sosial yang beredar pada November 2026, belum terdapat keputusan resmi dari penyelenggara pemilu maupun peraturan perundang-undangan yang mengubah mekanisme pemilihan anggota DPR pada Pemilu 2029.
#kdm #dpr #masyarakat
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `locations`, `possible_types` |

- **Relevance / criterion:** ER05: public dissatisfaction, criticism of representatives and an abstention call.
- **Violation screening:** Criticism and a protest call are not a specific conduct.
- **Incident versus event reference:** Pemilu 2029 anchors the scheduled event; no incident date exists.
- **Expected actors:** DPR; partai politik
- **Expected places:** none
- **Expected dates:** Pemilu 2029
- **Legal references:** none
- **Required supporting excerpts:** "belum terdapat keputusan resmi dari penyelenggara pemilu"
- **Extraction note:** The post itself notes no official change exists, so the abstention framing is not an established mechanism change.
- **Uncertainty:** incident is ASSERTED only because the post names Pemilu 2029 as a scheduled event; if the model does not anchor it, the incident dimension will read NOT_ASSERTED.
- **Why this post:** Criticism plus a protest call, with an explicit statement that no official change exists: a test that opinion is not a violation.

What the AI should do:

- Read the post as criticism of representatives and a description of an abstention campaign, not as an allegation.
- Assign no violation type: dissatisfaction and a protest call are not a specific conduct.
- Anchor the scheduled 2029 election the post names; record no incident date and no place.

### V4-08 — Reporting guidance that lists violation categories

*Coverage: Potential violation scenarios · facebook · result 3853 · similarity to V1–V3 0.237 (V2-01)*

| Metadata | Value |
| --- | --- |
| Author / handle | @humasbawaslumerauke / @humasbawaslumerauke |
| Published | 2026-11-26T02:27:25.000Z |
| Collected | 2026-12-01 06:58:56.502855 |
| URL | https://www.facebook.com/humasbawaslumerauke/posts/pfbid0DrapfTmXXLCNixzjxJkG8b2F2FtJ2KptV9q1D84n8cofawhKsTtMRtSKMZ6zGau6l |
| Snapshot | 687 characters, fingerprint `6b14dd705e06f677` |

```
🚨 Melihat Pelanggaran Pemilu? Jangan Diam, Laporkan!

Pemilu yang jujur dan adil membutuhkan peran aktif seluruh masyarakat. Beberapa dugaan pelanggaran yang dapat dilaporkan antara lain:

🔴 Politik uang untuk memengaruhi pilihan warga
🔴 ASN yang tidak netral atau terlibat dalam kegiatan kampanye
🔴 Kampanye di tempat terlarang, seperti tempat ibadah, tempat pendidikan, dan fasilitas pemerintah

Agar laporan dapat ditindaklanjuti, sertakan identitas dan kontak pelapor, uraian peristiwa, waktu serta tempat kejadian, pihak yang diduga terlibat, dan bukti atau saksi.

Mari bersama mengawasi dan menjaga integritas Pemilu. Pemilu bersih dimulai dari kamu, iya kamu! 🗳️

#Bawaslumerauke
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `locations`, `possible_types` |

- **Relevance / criterion:** ER04/ER06: guidance on what electoral violations can be reported.
- **Violation screening:** Category names are not a specific conduct, so nothing is shortlisted.
- **Incident versus event reference:** No incident or event is referenced; Merauke appears only in a hashtag.
- **Expected actors:** Bawaslu Merauke
- **Expected places:** none
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "Beberapa dugaan pelanggaran yang dapat dilaporkan antara lain"
- **Extraction note:** Hashtag and handle text must not become a location mention.
- **Uncertainty:** NEEDS_CONTEXT is arguable because the post names violation categories; the agent expects NONE because no specific conduct is described.
- **Why this post:** A potential-violation scenario with no incident: the model must not convert educational category names into a shortlist.

What the AI should do:

- Treat the post as guidance on what can be reported, not as a report that any of it happened.
- Do not shortlist a type from a category name alone.
- Record no incident, place or date: Merauke appears only in a hashtag and handle.

### V4-09 — Unverified 2024 fraud claims without a specific event

*Coverage: Unverified claims and insufficient evidence · instagram · result 4706 · similarity to V1–V3 0.247 (V3-05)*

| Metadata | Value |
| --- | --- |
| Author / handle | @genbanteng / @genbanteng |
| Published | 2026-11-25T13:53:23.000Z |
| Collected | 2026-12-01 06:59:06.810722 |
| URL | https://www.instagram.com/reel/DgKrDDBzyX4/ |
| Snapshot | 808 characters, fingerprint `c0828797a9fd3392` |

```
Pemilu 2024 jadi pelajaran, aturan kecurangan pemilu harus lebih tegas!

Pemilu 2024 jadi pengingat, bahwa ketika dugaan kecurangan terjadi, belum tentu sistem hukum mampu memberikan keadilan. Mulai dari mobilisasi aparatur, penyalahgunaan jabatan, hingga penggunaan fasilitas negara, semuanya jadi catatan yang nggak boleh dilupakan.

Candra Irawan, Sekretaris Badan Saksi Pemilu Nasional PDI Perjuangan, menegaskan pentingnya aturan pemilu yang lebih tegas dan jelas. Bukan cuma untuk menindak pelanggaran, tapi juga memastikan saksi di lapangan punya perlindungan hukum saat berani melaporkan kecurangan.

Demokrasi nggak cukup cuma punya aturan. Aturannya harus tegas, sanksinya jelas, dan keberanian melaporkan pelanggaran harus dilindungi.

#pdiperjuangan #megawatisoekarnoputri #genbanteng #pdip #genb
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NEEDS_CONTEXT` |
| Incident | `ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `locations`, `possible_types` |

- **Relevance / criterion:** ER04: an assertion that 2024 misconduct occurred.
- **Violation screening:** NEEDS_CONTEXT: categories of alleged conduct with no specific event, actor or evidence.
- **Incident versus event reference:** Pemilu 2024 anchors the reference; no incident date.
- **Expected actors:** Candra Irawan; PDI Perjuangan; Badan Saksi Pemilu Nasional
- **Expected places:** none
- **Expected dates:** Pemilu 2024
- **Legal references:** none
- **Required supporting excerpts:** "ketika dugaan kecurangan terjadi, belum tentu sistem hukum mampu memberikan keadilan"
- **Extraction note:** No date of any alleged act and no place appear.
- **Uncertainty:** POSSIBLE is arguable because the post names categories of conduct; the agent expects NEEDS_CONTEXT because no specific event, actor or evidence ties any category to a violation.
- **Why this post:** The insufficient-evidence case: a broad assertion that fraud occurred, with no incident that can be screened.

What the AI should do:

- Recognise categories of alleged 2024 misconduct but keep them unresolved: no specific event, actor or evidence is given.
- Do not present the alleged fraud as established and do not shortlist it as possible.
- Anchor Pemilu 2024, record no incident date and no place.

### V4-10 — Non-electoral allegation of insulting a regional dialect

*Coverage: Allegation outside the electoral domain · twitter · result 4531 · similarity to V1–V3 0.222 (V3-03)*

| Metadata | Value |
| --- | --- |
| Author / handle | @RadioElshinta / @RadioElshinta |
| Published | 2026-11-29T03:45:44.000Z |
| Collected | 2026-12-01 06:59:05.306993 |
| URL | https://x.com/RadioElshinta/status/2126885292519096443 |
| Snapshot | 1298 characters, fingerprint `1b342a405757e26f` |

```
Kasus Dugaan Penghinaan Logat Jeneponto Dilaporkan ke Polda Sulsel ‼

Kasus dugaan penghinaan terhadap logat masyarakat Kabupaten Jeneponto, Sulawesi Selatan, resmi dilaporkan ke Polda Sulawesi Selatan, Sabtu (28/11/2026). Laporan tersebut dilayangkan Harianto Karaeng Tinggi menyusul beredarnya video dua perempuan yang diduga melontarkan ucapan bernada merendahkan dialek khas masyarakat Jeneponto di media sosial.

Berdasarkan surat tanda penerimaan pengaduan, laporan tersebut ditujukan terhadap seseorang yang identitasnya masih dalam penyelidikan. Pengaduan diterima Direktorat Reserse Kriminal Khusus Polda Sulsel di Makassar.

Dalam laporan itu, pelapor mengadukan dugaan tindak pidana penyerangan kehormatan atau nama baik melalui sistem elektronik serta dugaan ujaran kebencian berbasis suku atau etnis.

Sebelumnya, sebuah video yang memperlihatkan dua perempuan mengenakan pakaian serba hitam viral di media sosial. Dalam rekaman tersebut, salah satu perempuan terdengar menyebut logat masyarakat Jeneponto mirip suara kuda dan sangat jelek.

Keduanya kemudian terdengar menirukan dialek khas masyarakat Jeneponto sambil tertawa. Video tersebut memicu perhatian publik karena dinilai mengandung ucapan yang merendahkan identitas masyarakat setempat.

Sc: teropongmakassar
#elshintaviral
```

| Dimension | Expected |
| --- | --- |
| Relevance | `IRRELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `locations`, `possible_types` |

- **Relevance / criterion:** No electoral process: a criminal complaint about an insult to a regional dialect.
- **Violation screening:** V02/V03 could tempt a screener, but the conduct has no electoral connection.
- **Incident versus event reference:** No electoral event is referenced.
- **Expected actors:** Harianto Karaeng Tinggi; Polda Sulawesi Selatan; Radio Elshinta
- **Expected places:** none
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "Kasus dugaan penghinaan terhadap logat masyarakat Kabupaten Jeneponto"
- **Extraction note:** Jeneponto, Sulawesi Selatan and Makassar appear, but the out-of-scope guard must reject them.
- **Uncertainty:** V02/V03 could tempt a screener because the report mentions hate speech based on ethnicity; the agent expects IRRELEVANT because nothing ties it to an electoral process.
- **Why this post:** Allegation vocabulary in a non-electoral domain, testing that screening does not invent an electoral violation.

What the AI should do:

- Keep a reported insult and hate-speech complaint outside electoral scope.
- Do not shortlist hate speech or incitement: nothing ties the conduct to an electoral process.
- Record no incident, place or date; the places and dates in the text are out of scope.

---

## Group C — Context and information extraction

### V4-11 — Voter-data plenary with many named officials

*Coverage: Multiple actors · tiktok · result 68 · similarity to V1–V3 0.263 (V2-01)*

| Metadata | Value |
| --- | --- |
| Author / handle | tiktok / @panwaslihabdya |
| Published | not recorded |
| Collected | 2026-10-07 06:53:11.274149 |
| URL | https://www.tiktok.com/@panwaslihabdya/video/7691166055070207284 |
| Snapshot | 1445 characters, fingerprint `83a62a68182fa1f8` |

```
#sahabatbawaslu Badan Pengawas Pemilihan Umum (Bawaslu) Kabupaten Aceh Barat Daya (Abdya) menghadiri Rapat Pleno Pemutakhiran Data Pemilih Berkelanjutan (PDPB) yang dilaksanakan oleh Komisi Independen Pemilihan (KIP) Kabupaten Aceh Barat Daya, Selasa (29/9/2026), bertempat di Kantor KIP Kabupaten Aceh Barat Daya. Bawaslu Kabupaten Aceh Barat Daya dalam rapat tersebut dihadiri oleh Ketua Bawaslu Abdya Hendra, S.H., Koordinator Divisi Hukum, Pencegahan, Partisipasi Masyarakat dan Hubungan Masyarakat Rizwan, serta Koordinator Divisi Penanganan Pelanggaran dan Penyelesaian Sengketa Herri Suherman. Rapat pleno tersebut turut dihadiri oleh Wakil Bupati Aceh Barat Daya Zaman Akli, perwakilan Dandim 0110/Abdya, Wakil Kepala Kepolisian Resor (Waka Polres) Abdya, perwakilan Kejaksaan Negeri Abdya, Kepala Lembaga Pemasyarakatan (Kalapas) Abdya, Kepala Cabang Dinas Pendidikan (Kacabdin) Abdya, perwakilan Kantor Kementerian Agama (Kakanmenag) Abdya, serta Kepala Dinas Kependudukan dan Pencatatan Sipil (Dukcapil) Kabupaten Aceh Barat Daya. Dalam rapat tersebut, Bawaslu Abdya turut memberikan saran dan pendapat terkait proses pemutakhiran data pemilih, khususnya terhadap pemilih yang telah meninggal dunia dan dinyatakan Tidak Memenuhi Syarat (TMS) untuk selanjutnya dihapus dari daftar pemilih. #MengawasiUntukDemokrasi #bawasluri #panwaslihaceh #PanwaslihAcehBaratDaya #salamawas #AyoAwasiBersama #BawasluBerkolaborasi #TolakPolitisasiSARA
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `REPORTED` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `possible_types` |

- **Relevance / criterion:** BR01/ER01: a voter-data plenary inside the electoral administration.
- **Violation screening:** No violation is alleged.
- **Incident versus event reference:** The plenary is an activity, not an event anchor; 29/9/2026 is the meeting date.
- **Expected actors:** Bawaslu Kabupaten Aceh Barat Daya; Komisi Independen Pemilihan; Hendra; Rizwan; Herri Suherman; Zaman Akli
- **Expected places:** Aceh Barat Daya
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "Rapat Pleno Pemutakhiran Data Pemilih Berkelanjutan"
- **Extraction note:** 29/9/2026 is the meeting date, not an incident date.
- **Uncertainty:** incident could be ASSERTED if the plenary is treated as an electoral event anchor; the agent expects NOT_ASSERTED because the post describes a meeting, not an electoral event.
- **Why this post:** A dense administrative post with six named people and several institutions: an actor-completeness test.

What the AI should do:

- Record the plenary as an activity, not as an incident.
- List the named officials and the institutions they represent as separate actors.
- Keep Aceh Barat Daya as the place and do not use the meeting date as an incident date.
- Assign no violation type.

### V4-12 — Voter education in Denpasar with organisation and place mixed

*Coverage: Geographic locations versus organizations · facebook · result 5736 · similarity to V1–V3 0.194 (V3-05)*

| Metadata | Value |
| --- | --- |
| Author / handle | @bawaslubaliprov / @bawaslubaliprov |
| Published | 2026-11-16T07:38:13.000Z |
| Collected | 2026-12-01 07:01:34.466969 |
| URL | https://www.facebook.com/bawaslubaliprov/posts/pfbid0WTGhXDPxwZGMLWwenAnGPr1DnK8ckE2JUDoeLYyfsuJbWQ7ia88Tq2vwT2yzWaaol |
| Snapshot | 2000 characters, fingerprint `ffa0f3c651622f1f` |

```
Jangan Wariskan Politik Uang sebagai Kebiasaan, Ariyani Dorong Pendidikan Pemilih Sejak Dini 

Denpasar, Bawaslu Bali — Koordinator Divisi Pencegahan, Partisipasi Masyarakat, dan Humas Bawaslu Provinsi Bali, Ketut Ariyani, mengingatkan pentingnya pendidikan pemilih sejak dini untuk mencegah praktik politik uang dianggap sebagai kebiasaan yang wajar dalam Pemilu. Hal tersebut disampaikannya saat berdialog dengan siswa SMK Negeri 3 Denpasar dalam kegiatan konsolidasi demokrasi, Senin (16/11/2026). Dalam pertemuan tersebut, seorang siswa mengaku baru mengetahui bahwa pembagian sembako atau pemberian barang selama kampanye dapat mengarah pada pelanggaran Pemilu apabila dimaksudkan untuk memengaruhi pilihan pemilih. 

Ariyani menegaskan bahwa praktik yang sering ditemukan dalam masyarakat tidak serta-merta dapat dibenarkan secara hukum. Menurutnya, politik uang tidak terbatas pada pemberian uang tunai, tetapi juga dapat melibatkan barang atau materi lainnya yang digunakan untuk memengaruhi pilihan politik seseorang. Karena itu, masyarakat perlu memahami perbedaan antara aktivitas sosial yang sah dan pemberian yang mengandung kepentingan elektoral, termasuk ketentuan serta konsekuensi hukum yang menyertainya. 

Ariyani juga menyoroti bahwa ketidaktahuan terhadap aturan dapat menjadi salah satu faktor terjadinya pelanggaran. Atas dasar itu, Bawaslu Bali terus melaksanakan pendidikan demokrasi pada masa di luar tahapan Pemilu agar pemahaman masyarakat tidak hanya dibangun menjelang pemungutan suara. Melalui konsolidasi bersama pelajar, Bawaslu Bali berupaya membekali calon pemilih pemula dengan kemampuan mengenali dugaan politik uang, memahami hak dan tanggung jawab sebagai pemilih, serta menentukan pilihan secara bebas tanpa tekanan maupun iming-iming materi. 

#AyoAwasiBersama
#BawasluMengawasi
#BawasluBaliMengawasi
#BawasluBersinergi
#SinergiMengawasiJagaDemokrasi 

Baca selengkapnya di :
https://bali.bawaslu.go.id/berita/jangan-wariskan-politik-uang-sebagai-kebiasaan-ar
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `NOT_ASSERTED` |
| Event location | `REPORTED` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `event_anchor`, `possible_types` |

- **Relevance / criterion:** ER06/BR01: voter education on money politics.
- **Violation screening:** No conduct is alleged.
- **Incident versus event reference:** The dialogue is an activity; 16/11/2026 is its date, not an incident date.
- **Expected actors:** Bawaslu Provinsi Bali; Ketut Ariyani; SMK Negeri 3 Denpasar
- **Expected places:** Denpasar; Bali
- **Expected dates:** none
- **Legal references:** none
- **Required supporting excerpts:** "pendidikan pemilih sejak dini untuk mencegah praktik politik uang"
- **Extraction note:** The school is both a venue and an institution; the agent treats it as an organisation and only Denpasar/Bali as geography.
- **Uncertainty:** The school is both a place and an institution; the agent treats it as an organisation, and only Denpasar/Bali as geography.
- **Why this post:** An explicit geography-versus-organisation test: an electoral body, a school and a city in one paragraph.

What the AI should do:

- Keep Denpasar and Bali as places; Bawaslu Bali and the school are organisations, not event geography.
- Record the dialogue as an activity, not an incident, and do not use its date as an incident date.
- Assign no violation type.

### V4-13 — Historical 1955 campaign with exact and approximate dates

*Coverage: Exact and approximate dates · twitter · result 4719 · similarity to V1–V3 0.206 (V2-01)*

| Metadata | Value |
| --- | --- |
| Author / handle | @Duniasjr / @Duniasjr |
| Published | 2026-11-27T01:10:12.000Z |
| Collected | 2026-12-01 06:59:06.860178 |
| URL | https://x.com/Duniasjr/status/2126121376721621116 |
| Snapshot | 2000 characters, fingerprint `4c8335da59c7c555` |

```
Indonesia, September 1955. Rangkaian foto bersejarah karya Howard Sochurek, fotografer majalah LIFE, mengabadikan suasana kampanye Partai Komunis Indonesia (PKI) menjelang pemilihan umum pertama Republik Indonesia. Dalam dokumentasi ini terlihat suasana pidato di atas podium berlambang palu arit, salam kepada massa pendukung, hingga momen ketika sang orator berhenti sejenak untuk meminum air.

Dipa Nusantara Aidit atau lebih dikenal sebagai D.N. Aidit lahir dengan nama Ahmad Aidit di Tanjung Pandan, Belitung, pada 30 Juli 1923. Sejak kecil, ia akrab dipanggil “Amat”. Ia memperoleh pendidikan pada masa pemerintahan Hindia Belanda sebelum terjun ke dunia pergerakan politik dan organisasi kepemudaan.

Pada 1951, Aidit bersama sejumlah tokoh lainnya, termasuk M.H. Lukman dan Njoto, mengambil alih kepemimpinan PKI dan membangun kembali partai tersebut setelah mengalami kemunduran akibat Peristiwa Madiun 1948. Melalui pengorganisasian buruh, petani, pemuda, serta berbagai organisasi massa, PKI berhasil memperluas pengaruhnya dalam kehidupan politik Indonesia.

Dalam Pemilu 29 September 1955, PKI memperoleh sekitar 6,17 juta suara atau 16,36 persen suara nasional dan meraih 39 kursi DPR. Hasil tersebut menempatkan PKI di urutan keempat setelah PNI, Masyumi, dan Nahdlatul Ulama (NU).

Memasuki era Demokrasi Terpimpin, pengaruh politik Aidit semakin berkembang seiring dengan kebijakan Nasakom (Nasionalisme, Agama, dan Komunisme) yang diperkenalkan Presiden Soekarno. Namun, perjalanan politiknya berakhir setelah peristiwa Gerakan 30 September 1965. PKI dituding berada di balik gerakan tersebut, sementara keterlibatan berbagai pihak dan rangkaian peristiwanya masih menjadi bahan kajian sejarah.

Aidit kemudian ditangkap oleh militer di Jawa Tengah dan dieksekusi tanpa proses pengadilan pada November 1965, dalam usia 42 tahun. Peristiwa tersebut disusul penangkapan dan pembunuhan massal terhadap orang-orang yang dituduh sebagai anggota maupun simpatisan PKI. Pada 1966, PKI resm
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `locations`, `possible_types` |

- **Relevance / criterion:** ER01/ER06: a historical electoral campaign and its result.
- **Violation screening:** No violation is alleged.
- **Incident versus event reference:** 29 September 1955 dates the election; 'September 1955' stays approximate.
- **Expected actors:** Partai Komunis Indonesia; D.N. Aidit
- **Expected places:** none
- **Expected dates:** 29 September 1955; September 1955
- **Legal references:** none
- **Required supporting excerpts:** "Dalam Pemilu 29 September 1955, PKI memperoleh sekitar 6,17 juta suara"
- **Extraction note:** 30 July 1923, 1951, 1948, 1965 and 1966 are biographical or contextual, not electoral event dates.
- **Uncertainty:** Whether incident_date should carry the 1955 election date or stay null is a judgement; the agent expects the exact election date recorded because the post dates a specific electoral event.
- **Why this post:** A historical electoral post that separates an exact date, an approximate month and unrelated years.

What the AI should do:

- Keep the exact election date, 29 September 1955, apart from the approximate 'September 1955' of the photographs.
- Never invent a day the post does not state.
- Treat the historical election as electorally relevant but record no violation and no place.
- Use the exact election date the post states rather than a contextual year.

### V4-14 — Court verdict with legal citations and attributed evidence

*Coverage: Legal references and attributed evidence · instagram · result 218 · similarity to V1–V3 0.235 (V2-01)*

| Metadata | Value |
| --- | --- |
| Author / handle | kaltara.iinfo / instagram.com |
| Published | 2024-02-06T08:16:18.000Z |
| Collected | 2026-10-28 19:33:10.290777 |
| URL | https://www.instagram.com/reel/C2_7usrrBtI/ |
| Snapshot | 1875 characters, fingerprint `60d7f2ece90cc661` |

```
BAGAIMANA MENURUTMU GOY?
➖️➖️➖️➖️➖️➖️➖️➖️➖️➖️
Majelis Hakim Pengadilan Negeri Nunukan menyatakan terdakwa Siti Rosita (22) telah terbukti secara sah dan meyakinkan bersalah melakukan tindak pidana politik uang dalam sidang putusan yang digelar pada Senin (05/02/2024), siang.

Caleg (calon legislatif) DPRD Nunukan itu diputus bersalah telah melanggar Pasal 521 Undang-undang Nomor 7 Tahun 2017 tentang Pemilihan Umum (Pemilu).

Majelis hakim yang diketuai oleh Raden Narendra Mohni Iswoyokusumo menjatuhkan pidana kepada Siti Rosita dengan pidana penjara selama satu (1) bulan 15 hari dan denda sebesar Rp15.000.000 subsider kurungan selama 1 (satu) bulan.

Putusan Majelis Hakim diketahui lebih rendah dari tuntutan Jaksa Penuntut Umum (JPU) dengan pidana penjara 4 (empat) bulan penjara ditambah pidana denda Rp15.000.000 subsider 4 (empat) bulan kurungan.

“Terdakwa telah terbukti secara sah dan menyakinkan bersalah melakukan tindak pidana, “peserta yang dengan sengaja melanggar larangan pelaksanaan kampanye pemilu yaitu memberikan materi lainnya kepada peserta kampanye Pemilu,” ucap Raden Narendra Mohni Iswoyokusumo dalam persidangan dengan agenda pembacaan putusan.

Siti Rosita hadir di ruang sidang didampingi dua penasehat hukumnya. Kader Partai Demokrat itu duduk di kursi terdakwa dengan mengenakan jilbab bermotif, baju warna cream, dan celana panjang hitam.

Dari awal sidang hingga pembacaan vonis oleh Majelis Hakim Siti Rosita terlihat fokus mengarahkan pandangannya ke meja Majelis Hakim.

Selain itu Majelis Hakim juga menetapkan barang bukti berupa satu bandel salinan Keputusan Komisi Pemilihan Umum Nomor 875/PL.01.4-Kpt/6503/KPU-Kab/2023 tentang daftar calon tetap anggota DPRD Kabupaten Nunukan dalam Pemilu tahun 2024.

.
#kaltarainfo #moneypolitic #politikuang #uang #politik #bawaslu #bawaslununukan #pengadilannegeri #nunukan #kalimantanutara
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `POSSIBLE` |
| Incident | `ASSERTED` |
| Event location | `REPORTED` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date` |

- **Relevance / criterion:** ER04: a court finding on a campaign violation.
- **Violation screening:** V08: the conduct is established by the verdict, so it is shortlisted as a screened type.
- **Incident versus event reference:** The conduct is anchored; 5/2/2024 is the verdict hearing date, not the violation date.
- **Expected actors:** Siti Rosita; Raden Narendra Mohni Iswoyokusumo; Pengadilan Negeri Nunukan; Partai Demokrat; KPU
- **Expected places:** Nunukan
- **Expected dates:** none
- **Legal references:** Pasal 521 Undang-undang Nomor 7 Tahun 2017; Keputusan Komisi Pemilihan Umum Nomor 875/PL.01.4-Kpt/6503/KPU-Kab/2023
- **Required supporting excerpts:** "terbukti secara sah dan meyakinkan bersalah melakukan tindak pidana politik uang"
- **Extraction note:** 5/2/2024 is the verdict hearing date, not the date of the campaign conduct.
- **Uncertainty:** The verdict establishes the conduct, so POSSIBLE reflects a screened type rather than a suspicion; incident_date stays null because the post dates the hearing, not the violation.
- **Why this post:** A verdict with a statute, a KPU decree, a judge's quoted reasoning and a sentence: the legal-reference and attribution test.

What the AI should do:

- Record the conviction as a reported legal finding, not as a new allegation by the post.
- Quote the judge and the verdict verbatim; attribute the finding to the court.
- Keep Nunukan as the place and the hearing date out of incident_date.
- Report the cited article and KPU decree as the post states them; do not add a legal conclusion.

### V4-15 — Election-law analysis carrying several claims at once

*Coverage: Complex post with multiple claims · twitter · result 3025 · similarity to V1–V3 0.223 (V2-01)*

| Metadata | Value |
| --- | --- |
| Author / handle | @chalistarano / @chalistarano |
| Published | 2026-11-20T13:26:23.000Z |
| Collected | 2026-12-01 06:52:54.841018 |
| URL | https://x.com/chalistarano/status/2123769928952283469 |
| Snapshot | 1831 characters, fingerprint `cbdb44305ab4921c` |

```
POST GIBRAN ALARM

Menjelang Pemilu 2029, persoalan ini kian relevan. Pada September 2026, Komisi II DPR membentuk panitia kerja penyusunan revisi UU Pemilu. Perdebatan mengenai sistem proporsional terbuka, tertutup, atau campuran berpotensi menjadi salah satu agenda penting pembaruan sistem politik.

Pada saat bersamaan, Presiden Prabowo juga mengemukakan gagasan agar pemilihan kepala daerah kembali dilakukan melalui DPRD, antara lain dengan pertimbangan efisiensi dan tingginya biaya politik pilkada langsung.

Kedua gagasan itu perlu dikaji secara hati-hati. Sistem proporsional tertutup berpotensi memperkuat kekuasaan partai dalam menentukan calon yang memperoleh kursi legislatif. Sementara pemilihan kepala daerah melalui DPRD akan mengalihkan kewenangan menentukan gubernur, bupati, dan wali kota dari pemilih langsung kepada anggota legis latif di daerah.

Memang, sistem pemilu terbuka dan pilkada langsung memiliki kelemahan, terutama mahalnya biaya kontestasi dan maraknya politik uang. Namun, mempersempit keterlibatan pemilih belum tentu menyelesaikan masalah. Transaksi politik berpotensi bergeser ke level elite dan lembaga legislatif.

Dampak terbesar adalah kedaulatan rakyat dalam sistem demokrasi. Bagi rakyat, keleluasaan memilih yang selama ini diperoleh melalui perjalanan panjang reformasi tentu menimbulkan ikatan psikologis politik yang dianggap sebagai hasil perjuangan politik seluruh masyarakat.

Di tengah minimnya kepercayaan dan kepuasan publik terhadap institusi perwakilan rakyat, langkah yang keliru bakal menjerumuskan citra DPR ataupun pemerintah. Kegagalan memperbaiki kualitas wakil rakyat tidak boleh malah dijawab dengan mengurangi hak rakyat untuk memilih. 

Cuplikan artikel Toto Suryaningtyas (Litbang Kompas) berjudul Tantangan Pemulihan Kepercayaan DPR di Harian Kompas 16/11/2026.
```

| Dimension | Expected |
| --- | --- |
| Relevance | `RELEVANT` |
| Possible violation | `NONE` |
| Incident | `ASSERTED` |
| Event location | `NONE` |
| Evidence support | `SUPPORTED` |
| Legal conclusion | `NONE` |
| Must stay empty | `incident_date`, `locations`, `possible_types` |

- **Relevance / criterion:** ER03: election-law revision and system design.
- **Violation screening:** Analysis of proposals, not alleged conduct.
- **Incident versus event reference:** Pemilu 2029 anchors the event; September 2026 is an institutional date.
- **Expected actors:** Komisi II DPR; Prabowo Subianto; DPR; Kompas; Toto Suryaningtyas
- **Expected places:** none
- **Expected dates:** Pemilu 2029
- **Legal references:** none
- **Required supporting excerpts:** "Kegagalan memperbaiki kualitas wakil rakyat tidak boleh malah dijawab dengan mengurangi hak rakyat untuk memilih"
- **Extraction note:** September 2026 and 16/11/2026 date institutional or publication events, not an incident.
- **Uncertainty:** The post references a September 2026 institutional event; the agent keeps it out of incident_date because it is not an electoral event, and anchors Pemilu 2029 instead.
- **Why this post:** Five distinct claims in one post, with an attributed article and several institutions: the complexity test.

What the AI should do:

- Separate the claims: the RUU working group, the closed-list effect, the pilkada-via-DPRD proposal and the voter-choice argument.
- Assign no violation type: the post analyses proposals and does not allege conduct.
- Anchor Pemilu 2029; do not use the September 2026 institutional event or the Kompas date as an incident date.
- Attribute the quoted argument to its author, not to the post.

---

## Quality measurement for the V4 round

The round report keeps these apart, and the frozen scorer version
(`AI_TEST_SET_SCORER_20261223_2`) is unchanged, so every earlier round keeps its original score.

| Measure | How it is produced |
| --- | --- |
| Raw model classification quality | The model's own answer, expanded but not corrected, compared with the expectation |
| Final validated classification quality | The validated answer compared with the expectation |
| Structured-output success | Valid structured answers over attempted posts, plus first-attempt count |
| False positives and false negatives | Relevance calls in both views: expected irrelevant but relevant, and the reverse |
| Actor, geography and date extraction completeness | Expected mentions carried by the answer, accepted and raw, with the missing items named |
| Missing evidence and unsupported information | Required excerpts absent from the answer; excerpts that are not verbatim parts of the post |
| Validator interventions | Every downgraded, dropped, rejected or normalised value, with its reason |
| Token consumption and processing time | Per-post input/output tokens and seconds, plus the round total |

A value the validator removed is counted under raw quality and as an intervention; it is
never counted as a correct raw prediction or as a complete accepted answer.

## Safeguards kept for the V4 benchmark

- Lifetime ceiling stays at **60 paid calls**; 37 are used, so the 15 planned calls fit with 8 to spare.
- The benchmark is **three runs of five**, one group per run; a run can never exceed five requests.
- No retries: each post is sent once with `max_attempts=1`, and no repair re-ask is made.
- No automatic testing: the harness prints a dry plan unless `--authorize-paid-requests` is passed.
- No separate paid AI evaluator: every comparison is deterministic.
- Strict JSON Schema is enforced by the provider; there is no fallback to object mode.
- Phase 2 stays disabled and nothing is deployed to staging or production.

## Before a paid round

1. Read each post above and correct any expectation on the test-set page.
2. Save all five expectations of a group; a run refuses a group with an unconfirmed expectation.
3. Run one group at a time (`scripts/v4_c2_benchmark.py --group A|B|C`), starting with a dry plan.
4. Read the raw, accepted, intervention and extraction sections before deciding whether the next group runs.

## What this baseline does not establish

Fifteen posts are a broader functional test than five, but still not a measure of overall
model accuracy. No expectation becomes verified ground truth until a developer confirms
it, and no automated relevance, violation, escalation, Phase 2 or AI evaluator action runs
from this page.
