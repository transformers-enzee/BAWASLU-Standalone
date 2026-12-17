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
_INDEX={f[0]:f for f in FACETS}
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
    return matches(facet,finding.get("text","")) and any(
        e.get("id","").startswith("W") and matches(facet,e.get("quote","")) for e in finding.get("evidence",[]))

def document_covers(facet,finding):
    return matches(facet,finding.get("text","")) and any(
        e.get("id","").startswith("D") and matches(facet,e.get("quote","")) for e in finding.get("evidence",[]))
