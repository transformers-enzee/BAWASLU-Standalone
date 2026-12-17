"""Public-safe research planning for authorized document answers.

Private text is inspected locally ONLY to select public vocabulary. No raw
question, document title, excerpt, number, person or generated query can enter
the search service. Each selected facet has independent evidence coverage.
"""
import re

# Each facet is a public subject, not a document-specific rule or citation.
# The query combines a public jurisdiction, topic, and research objective.
# English/Indonesian/Malay matching is independent of the search language.
FACETS=(
    ("online", r"\b(?:social media|media sosial|online content|konten daring|konten digital|digital campaigns?|kampanye digital|kampanye daring|cyber patrol|patroli siber)\b", "pengawasan konten media sosial dan kampanye daring", "social media and online campaign oversight", "pengawasan media sosial dan kempen dalam talian"),
    ("intake", r"\b(?:receiv\w* (?:reports?|complaints?|information)|report intake|report registration|record\w* (?:reports?|complaints?)|penerimaan (?:informasi|laporan|pengaduan)|menerima (?:informasi|laporan|pengaduan)|pencatatan laporan|pendaftaran laporan|terima laporan|merekod laporan)\b", "penerimaan informasi awal, temuan, laporan dan pencatatan", "intake, recording and registration of information and reports", "penerimaan dan perekodan maklumat serta laporan"),
    ("evidence", r"\b(?:digital evidence|electronic evidence|screenshots?|metadata|chain of custody|bukti digital|bukti elektronik|tangkapan layar|tangkapan skrin|preserv\w* evidence|mengamankan bukti|pengamanan bukti|penyimpanan bukti|bukti asal|bukti asli)\b", "pengamanan bukti elektronik, dokumentasi, integritas dan verifikasi bukti", "digital evidence preservation, documentation and integrity", "pemeliharaan, dokumentasi dan integriti bukti digital"),
    ("verification", r"\b(?:verif\w*|completeness|corroborat\w*|fact[- ]check\w*|kelengkapan|pemeriksaan|pengesahan|semakan|klarifikasi|penelusuran|kajian awal)\b", "pemeriksaan kelengkapan, verifikasi, klarifikasi dan kajian awal", "completeness checks, verification and preliminary assessment", "semakan kelengkapan, pengesahan dan penilaian awal"),
    ("referral", r"\b(?:escalat\w*|referr\w*|follow[- ]up|handover|eskalasi|pelimpahan|rujukan|tindak lanjut|menindaklanjuti|tindakan susulan|serah terima|serahan|penanganan dugaan pelanggaran)\b", "kewenangan penanganan dugaan pelanggaran, penerusan dan tindak lanjut", "authority, referral and follow-up of potential violations", "bidang kuasa, rujukan dan tindakan susulan"),
    ("deadlines", r"\b(?:deadlines?|time limits?|working days?|tenggat(?:nya)?|batas waktu(?:nya)?|jangka waktu(?:nya)?|hari kerja|tempoh(?:nya)?|tarikh akhir)\b", "tenggat, jangka waktu dan persyaratan yang berlaku", "applicable deadlines and time limits", "tempoh dan tarikh akhir yang terpakai"),
    ("records", r"\b(?:records? management|retention|record keeping|archive|archiving|arsip|kearsipan|pengarsipan|retensi|penyimpanan catatan|penyimpanan dokumen|rekod|dokumentasi)\b", "dokumentasi, pengelolaan arsip, retensi dan akses", "documentation, records management and retention", "dokumentasi, pengurusan rekod dan penyimpanan"),
    ("voters", r"\b(?:voter registration|voter lists?|voter data|coklit|data pemilih|daftar pemilih|pemutakhiran pemilih|daftar pengundi)\b", "pengawasan pemutakhiran data dan daftar pemilih", "voter data and registration oversight", "pengawasan data dan daftar pengundi"),
    ("campaign", r"\b(?:campaigns?|campaign funding|money politics|kampanye|politik uang|kempen|politik wang|dana kampanye)\b", "pengawasan kampanye, dana kampanye dan pencegahan politik uang", "campaign supervision, finance and money politics prevention", "pengawasan kempen, dana dan pencegahan politik wang"),
    ("neutrality", r"\b(?:neutrality|impartiality|netralitas|kenetralan|berkecuali|asn|conflict of interest|benturan kepentingan)\b", "netralitas ASN dan pencegahan konflik kepentingan", "civil service neutrality and conflict-of-interest prevention", "keberkecualian penjawat awam dan konflik kepentingan"),
    ("logistics", r"\b(?:logistics|ballot materials|ballots?|logistik|surat suara|kertas undi|perlengkapan pemungutan)\b", "pengawasan pengadaan, kesiapan dan distribusi logistik pemilu", "election logistics readiness and distribution oversight", "pengawasan kesediaan dan pengedaran logistik"),
    ("polling", r"\b(?:polling|vote counting|pemungutan suara|penghitungan suara|tps|pengundian|pengiraan undi)\b", "pengawasan pemungutan dan penghitungan suara", "polling and vote-counting oversight", "pengawasan pengundian dan pengiraan undi"),
    ("results", r"\b(?:recapitulation|election results|rekapitulasi|penetapan hasil|keputusan pilihan raya)\b", "pengawasan rekapitulasi dan penetapan hasil", "recapitulation and determination of results", "rekapitulasi dan penetapan keputusan"),
    ("disputes", r"\b(?:disputes?|appeals?|sengketa|keberatan|pertikaian|rayuan)\b", "penyelesaian sengketa proses dan mekanisme keberatan", "process dispute resolution and review", "penyelesaian pertikaian dan mekanisme rayuan"),
    ("privacy", r"\b(?:data protection|data privacy|access control|perlindungan data|privasi data|hak akses|kontrol akses|kawalan akses)\b", "perlindungan data pribadi, pengendalian akses dan keamanan informasi", "data protection and access control", "perlindungan data peribadi dan kawalan akses"),
    ("risk", r"\b(?:risk assessment|risk classification|risk matrix|risk mitigation|risiko|klasifikasi risiko|mitigasi risiko|matriks risiko)\b", "penilaian risiko, mitigasi dan prioritas pengawasan", "risk assessment, mitigation and review priorities", "penilaian risiko, mitigasi dan keutamaan pengawasan"),
    ("quality", r"\b(?:quality assurance|quality control|audit trail|audit logging|jaminan mutu|pengendalian mutu|jejak audit|kawalan kualiti)\b", "jaminan mutu, pencatatan audit dan akuntabilitas", "quality assurance, audit trail and accountability", "jaminan kualiti, jejak audit dan akauntabiliti"),
    ("procurement", r"\b(?:procurement|tender|pengadaan barang|pengadaan jasa|perolehan|kontrak)\b", "pengadaan barang dan jasa pemerintah, prosedur dan akuntabilitas", "public procurement procedures and accountability", "perolehan kerajaan dan akauntabiliti"),
    ("training", r"\b(?:training|capacity building|pelatihan|bimbingan teknis|pembinaan|latihan)\b", "pelatihan, pembinaan dan peningkatan kapasitas petugas", "training and officer capacity building", "latihan dan pembangunan kapasiti pegawai"),
)
# Narrow stage-risk facets are deliberately not part of the generic planner.
# These fixed public queries contain no document identifiers or private text.
POLLING_RISK_REGIONAL="Official Bawaslu and KPU polling and vote-counting vulnerabilities in Indonesian regional head elections (Pemilihan Pilkada)"
POLLING_RISK_GENERAL="Official Bawaslu and KPU polling and vote-counting vulnerabilities in Indonesian elections"
POLLING_RISK_TOPICS=frozenset((POLLING_RISK_REGIONAL,POLLING_RISK_GENERAL))
_POLLING_STAGE=re.compile(r"\b(?:pemungutan(?: dan penghitungan)? suara|penghitungan suara|pengundian|pengiraan undi|polling(?: stations?| day)?|voting|vote[- ]?counting|counting votes|TPS)\b",re.I)
_POLLING_RISK=re.compile(r"\b(?:kerawanan|risiko|rawan|risks?|vulnerabilit(?:y|ies)|irregularit(?:y|ies)|potential (?:violations?|problems?)|potensi pelanggaran|potensi masalah)\b",re.I)
_REGIONAL=re.compile(r"\b(?:pilkada|pemilihan kepala daerah|regional (?:head )?elections?|dalam Pemilihan(?!\s+umum)|pada Pemilihan(?!\s+umum)|pemilihan (?:gubernur|bupati|wali kota))\b",re.I)
_POLLING_RISK_FACETS=(
    ("polling_eligibility",r"\b(?:pemilih|DPT(?:b|k)?|DPK|daftar pemilih|hak pilih|identitas|voter eligibility|voter lists?|voter identification|pengundi)\b","kelayakan pemilih, daftar pemilih dan penggunaan hak pilih di TPS","voter eligibility and access at polling stations","kelayakan pengundi dan hak mengundi"),
    ("polling_materials",r"\b(?:logistik|surat suara|kertas undi|perlengkapan|kotak suara|ballots?|ballot boxes|polling materials|logistics|surat pemberitahuan)\b","ketersediaan, ketepatan dan keamanan logistik pemungutan suara di TPS","polling materials readiness and security","kesediaan dan keselamatan bahan pengundian"),
    ("polling_conduct",r"\b(?:intimidasi|intimidation|coercion|politik uang|money politics|vote buying|aksesibilitas|accessibility|kerahasiaan|secrecy|netralitas|neutrality|pemungutan suara|voting procedures?|pemungutan ulang|pungutan suara|pengundian|KPPS)\b","pelaksanaan pemungutan suara yang sah, bebas, aman dan aksesibel; pencegahan intimidasi dan pelanggaran di TPS","lawful, accessible and free polling procedures and safeguards","prosedur pengundian yang sah, bebas dan mudah diakses"),
    ("polling_count",r"\b(?:penghitungan(?: suara)?|pengiraan undi|vote[- ]?counting|counting votes|tally|surat suara sah|suara tidak sah|hasil penghitungan|berita acara|sertifikat hasil|formulir hasil|saksi|witnesses|selisih suara)\b","keabsahan surat suara, keterbukaan dan akurasi penghitungan suara, pencocokan hasil serta dokumentasi hasil di TPS","ballot validity, transparent counting and accurate polling-station records","kesahan kertas undi, pengiraan dan ketepatan rekod keputusan"),
)
_INDEX={f[0]:f for f in FACETS+_POLLING_RISK_FACETS}
_POLLING_FACET_IDS=tuple(f[0] for f in _POLLING_RISK_FACETS)
_OUTSIDE_STAGE=re.compile(r"\b(?:kampanye|campaign|media sosial|social media|pencalonan|nomination|PPID|permohonan informasi|rekapitulasi|recapitulation|penetapan hasil|determination of results)\b",re.I)
_DIRECT_STAGE=re.compile(r"\b(?:TPS|pemungutan(?: dan penghitungan)? suara|penghitungan suara|pengundian|pengiraan undi|polling stations?|polling day|vote[- ]?counting|counting votes|ballots?|surat suara|kotak suara|hak pilih|voter eligibility|KPPS)\b",re.I)

def polling_risk_topic(question):
    current=question.split("\nPrevious discussion",1)[0]
    current=re.sub(r"[\w.-]+\.(?:pdf|docx|xlsx|csv)\b"," ",current,flags=re.I)
    if not (_POLLING_STAGE.search(current) and _POLLING_RISK.search(current)):return None
    return POLLING_RISK_REGIONAL if _REGIONAL.search(current) else POLLING_RISK_GENERAL

def outside_polling_stage(text):
    # Reject obvious different-stage digressions, not relevant safeguards
    # merely because they mention a campaign or the handover of TPS results.
    return bool(_OUTSIDE_STAGE.search(text) and not _DIRECT_STAGE.search(text))

def polling_finding_relevant(finding):
    text=finding.get("text","")
    return not outside_polling_stage(text) and any(
        matches(facet,text) and any(matches(facet,e.get("quote","")) and
            not outside_polling_stage(e.get("quote","")) for e in finding.get("evidence",[]))
        for facet in _POLLING_FACET_IDS)

_ELECTION=re.compile(r"\b(?:bawaslu|kpu|pemilu|pemilihan|election|electoral|pilihan raya)\b",re.I)
_BROAD=re.compile(r"\b(?:explain|describe|summari[sz]e|overview|main|process|procedure|workflow|steps|jelaskan|terangkan|ringkas|tahapan|prosedur|langkah|alur|utama|peringkat)\b",re.I)
_GENERAL_BASES=("Public authoritative guidance on institutional","Public guidance on quality assurance","Public Indonesian election oversight regulations","Public nonpartisan election administration oversight")
_OFFICIAL="; prioritaskan sumber resmi Bawaslu (bawaslu.go.id dan jdih.bawaslu.go.id), KPU dan JDIH pemerintah Indonesia; baca substansi, cek status berlaku serta perubahan atau pencabutan peraturan, ruang lingkup dan konteks pemilu yang sesuai"
_GOVERNMENT="; prioritaskan publikasi resmi pemerintah Indonesia dan sumber primer; baca substansi, cek status berlaku dan perubahan peraturan yang relevan"
_MAX_FACETS=5

def matches(facet,text):
    return bool(re.search(_INDEX[facet][1],str(text),re.I))

def label(facet,language):
    f=_INDEX[facet]
    return f[2 if language=="Indonesian" else 4 if language=="Malay" else 3]

def plan(base,question,documents):
    """Return distinct scoped public queries, bounded to five topics.

    Explicit question concepts outrank excerpt concepts. For a narrow question,
    avoid unrelated document sections. For an overview, cover the leading
    distinct substantive procedures found in the retrieved authorized passages.
    """
    current=question.split("\nPrevious discussion",1)[0]
    # Strip file tokens before classification: titles and identifiers are never
    # search strings and a filename alone should not drive the specific topic.
    current=re.sub(r"[\w.-]+\.(?:pdf|docx|xlsx|csv)\b"," ",current,flags=re.I)
    text=" ".join(str(d.get("excerpt",""))[:9000] for d in documents[:24])
    domain=bool(_ELECTION.search(current) or _ELECTION.search(text) or _ELECTION.search(base))
    polling_topic=polling_risk_topic(current)
    if not polling_topic:polling_topic=next((topic for topic in POLLING_RISK_TOPICS if base.startswith(topic)),None)
    if polling_topic==POLLING_RISK_REGIONAL or any(base.startswith(topic) for topic in POLLING_RISK_TOPICS):
        scope="Pemilihan kepala daerah (Pilkada) Indonesia" if polling_topic==POLLING_RISK_REGIONAL else "Pemilu atau Pemilihan Indonesia sesuai jenis dan cakupan sumber"
        focus="; fokus hanya pada risiko dan pengawasan pemungutan serta penghitungan di TPS, bukan tahapan kampanye, pencalonan, rekapitulasi tingkat lanjut atau penetapan hasil; jangan campurkan peraturan Pemilu dan Pemilihan; jelaskan substansi dan konteks penerapan"
        selected=_POLLING_RISK_FACETS
        if not polling_risk_topic(current):
            specific=[f for f in selected if matches(f[0],current)]
            if specific:selected=specific
        return [(facet,scope+": "+topic+focus+_OFFICIAL) for facet,_,topic,_,_ in selected]
    requested=[f[0] for f in FACETS if matches(f[0],current)]
    from_doc=[f[0] for f in FACETS if matches(f[0],text)]
    broad=base.startswith(_GENERAL_BASES)
    # Keep established narrow topic routes. The richer plan is useful for
    # multi-procedure questions, online evidence and general document queries.
    if not (broad or "online" in requested or "online" in from_doc or "evidence" in requested or "evidence" in from_doc or len(requested)>=2):
        return []
    if len(requested)==1 and (not _BROAD.search(current) or requested[0]=="deadlines"):
        selected=requested
    else:
        selected=list(dict.fromkeys(requested+from_doc))
    if not selected or (not requested and selected==["verification"]):return []
    # Do not allow generic discussion of documentation to dominate a clearly
    # focused question; retain requested facets first and only related facets.
    if requested and not broad and len(requested)==1 and requested[0] not in ("online","evidence","intake","verification","referral"):
        selected=requested
    domain_prefix="Pengawasan dan penanganan pelanggaran Pemilu Indonesia: " if domain else "Praktik kelembagaan dan ketentuan Indonesia: "
    # A deadline query alone needs the subject of the document as context.
    context=next((x for x in requested+from_doc if x not in ("deadlines","verification","records")),None)
    queries=[]
    for facet in selected[:_MAX_FACETS]:
        topic=_INDEX[facet][2]
        if facet in ("intake","evidence","verification","referral","deadlines") and "online" in requested+from_doc:
            topic=_INDEX["online"][2]+" — "+topic+"; bedakan informasi awal hasil pengawasan dari laporan formal"
        if facet in ("deadlines","verification","records") and context and context!=facet and not topic.startswith(_INDEX[context][2]+" — "):
            topic=_INDEX[context][2]+" — "+topic
        queries.append((facet,domain_prefix+topic+(_OFFICIAL if domain else _GOVERNMENT)))
    return queries

def covers(facet,finding):
    # Evidence itself must address the facet; a model's claim cannot mark a
    # search as successful solely by repeating the requested subject.
    if facet in _POLLING_FACET_IDS and outside_polling_stage(finding.get("text","")):return False
    return matches(facet,finding.get("text","")) and any(
        e.get("id","").startswith("W") and matches(facet,e.get("quote","")) and
        (facet not in _POLLING_FACET_IDS or not outside_polling_stage(e.get("quote",""))) for e in finding.get("evidence",[]))

def document_covers(facet,finding):
    return matches(facet,finding.get("text","")) and any(
        e.get("id","").startswith("D") and matches(facet,e.get("quote","")) for e in finding.get("evidence",[]))
