# V5 developer confirmation: V5-079

Workflow: `AI_TEST_SET_V5_DEVELOPER_CONFIRMATION_20261225_1`
Sheet version: `AI_TEST_SET_V5_DEVELOPER_REVIEW_20261225_1`
Reviewer: ________________

## Original post (complete)

> Majelis Sidang sekaligus Ketua Bawaslu RI Rahmat Bagja memutuskan KPU terbukti melakukan pelanggaran terkait kasus dugaan penggelembungan suara Partai Golkar di empat kabupaten/kota daerah pemilihan (dapil) Jawa Timur VI.
> 
> Adapun perkara yang teregister dengan nomor 003/LP/ADM.PL/BWSL/00.00/III/2024 itu dilaporkan oleh saksi dari Partai Demokrat, Saman.
> 
> "Memutuskan, menyatakan terlapor terbukti secara sah dan meyakinkan melakukan perbuatan yang melanggar tata cara prosedur dan mekanisme pada pelaksanaan rekapitulasi hasil penghitungan perolehan suara tingkat nasional," ujar Bagja di ruang sidang, Kantor Bawaslu RI, Jakarta, Selasa.
> 
> Selain itu, Bawaslu memberikan sanksi teguran kepada KPU. Bagja meminta agar KPU tidak mengulangi perbuatan tersebut.
> 
> "Memberikan teguran kepada terlapor untuk tidak mengulangi atau melakukan perbuatan yang melanggar ketentuan peraturan perundang-perundangan," katanya.
> 
> Sementara itu, Anggota Majelis Sidang, Puadi mengungkapkan bahwa perselisihan perolehan suara hasil pemilu itu harus diselesaikan di Mahkamah Konstitusi (MK).
> 
> Pasalnya, KPU sudah menetapkan hasil Pemilu 2024 dalam Surat Keputusan KPU pada Rabu, 20 Maret 2024.
> 
> "Adanya penetapan hasil pemilu secara nasional, setiap perselisihan mengenai perolehan suara hasil pemilu diselesaikan oleh lembaga yang berwenang dalam hal ini MK. Sehingga dengan alasan hukum tersebut, majelis tidak memberikan sanksi berupa perbaikan administrasi pada pelaksanaan rekapitulasi hasil perolehan suara. Namun diperlukan sanksi administrasi lain kepada terlapor atas pelanggaran yang telah ditetapkan," jelas Puadi.
> 
> Bawaslu menilai KPU terbukti melanggar administrasi pemilu karena tidak menjalankan ketentuan pasal 91 ayat 3 PKPU Nomor 5 Tahun 2024 tentang Rekapitulasi Hasil Penghitungan Perolehan Suara dan Penetapan Hasil Pemilihan Umum.
> 
> #iNews #KPU #Bawaslu #PelanggaranAdministrasi #TeguranBawaslu

Source: https://www.instagram.com/reel/C4_Fb1RK1Fo/
Platform: instagram · Published: 2024-03-26T17:23:34.000Z · Author: officialinewstv
Content fingerprint: `1adcf378c1bb338605d21d6b797f2e7dd048bf0169fbb5960d26fe4ec1d00595`

## The nine review areas

### 1. `relevance`

Is the post about an electoral matter at all? RELEVANT, IRRELEVANT or UNDETERMINED, and quote the sentence that decides it.

### 2. `violation_screening`

Should a violation type be shortlisted for review (POSSIBLE), does it need more context (NEEDS_CONTEXT), or is there none (NONE)? An allegation stays an allegation.

### 3. `event_anchor_class`, `event_anchor_value`

Which substantive electoral matter is the post about, and which C4 class is it: PROPOSED_ELECTORAL_ACTION, FORMAL_ELECTORAL_ADMIN_EVENT, NAMED_ELECTORAL_EVENT_REFERENCE, REPORTED_ALLEGED_CONDUCT or NO_QUALIFYING_SUBSTANTIVE_EVENT? Copy the value from the post.

### 4. `registry_derived_province`, `kabupaten_kota`

Which province and which Kabupaten/Kota does each place belong to? UNKNOWN is a correct answer when the post and the registry do not support one.

### 5. `explicit_geographic_mentions`, `geographic_roles`

Every place the post names, quoted from the post, with its role: INCIDENT_LOCATION, AFFECTED_LOCATION, ACTIVITY_LOCATION, INSTITUTIONAL_JURISDICTION, MENTION_ONLY or PUBLISHER.

### 6. `registry_derived_province`

For each province: is it EXPLICIT (the post names it) or REGISTRY_DERIVED (a Kabupaten/Kota in the post supplies it)?

### 7. `incident_vs_affected_geography`

Which places did the conduct happen at, and which are only affected, named or institutional? A proposed action affects a place; it does not happen there.

### 8. `dates`

Every date the post states with its role: INCIDENT_DATE only for the date of the conduct itself, otherwise STATEMENT_DATE, EVENT_DATE, HEARING_DATE, PUBLICATION_DATE or OTHER_DATE.

### 9. `unknown_outcome`, `unresolved_ambiguity`

Record the words from the post that support each answer in `evidence`. Which fields must stay empty or UNKNOWN, and what does the post leave genuinely open? An ambiguity is recorded, never guessed away.

## Editable expected answer

Fill `expected_labels` in `/data/uploads/v5-review/V5-079_developer_review.json`. Every field must be answered; an empty list, object or string is a considered answer, not a blank.

```json
{
  "relevance": "",
  "violation_screening": "",
  "event_anchor_class": "",
  "event_anchor_value": "",
  "registry_derived_province": {},
  "kabupaten_kota": {},
  "explicit_geographic_mentions": [],
  "geographic_roles": {},
  "incident_vs_affected_geography": {},
  "dates": [],
  "unknown_outcome": {},
  "unresolved_ambiguity": ""
}
```

## Evidence

Record the words from the post that support each field in `evidence` (JSON).

## Material ambiguity

Leave `flagged` false when the post is unambiguous. Set it true and give a reason when the expected answer depends on a reading the post does not settle; a flagged post needs a second independent review before it can freeze.

## Agent proposal (reference only - never a confirmation)

```json
{
  "geography": {
    "provinces": [
      "31",
      "35"
    ],
    "regencies": [],
    "roles": [],
    "unknown": false,
    "basis": {
      "31": "EXPLICIT",
      "35": "EXPLICIT"
    },
    "resolver_version": "BAWASLU_GEO_RESOLVER_20261225_1",
    "proposed_by": "AGENT_OFFLINE_RESOLVER"
  },
  "role_signals": [
    "INCIDENT",
    "INSTITUTIONAL"
  ]
}
```

## Attestation

Confirm with basis HUMAN_DEVELOPER only if you are an authorised developer, you read the whole post yourself, and these labels are your own reading - not the agent's proposal.

## Confirm and freeze

```
python scripts/prepare_v5_review.py --confirm "<this JSON file>" --confirmed-by "<your name>"
```
