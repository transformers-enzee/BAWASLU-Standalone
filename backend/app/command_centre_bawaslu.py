"""Read-only institutional feedback projection over authorized reputation records.

Topics are recognized stored labels or bounded source phrases, never generated
sentiment, claims, verified office attribution or service performance findings.
"""
import re
from datetime import date
from .dashboard_filters_v18 import reported_engagement
from .geography import INDONESIAN_PROVINCE_ALIASES, PROVINCE_BY_CODE, REGENCIES, province_code_for

# HTML feedback model: eight topics with source-supported subtopics.
# Each subtopic has conservative bilingual phrases. Stored assessment/concern
# labels may also map via the explicit aliases below.
PATTERNS = {
    "integrity": {
        "impartiality": r"netralitas bawaslu|ketidaknetralan bawaslu|impartiality|keberpihakan bawaslu|ketidakberpihakan",
        "independence": r"independensi bawaslu|institutional independence|independensi lembaga",
        "fairness": r"procedural fairness|keadilan prosedur|konsistensi prosedur|perlakuan yang adil",
    },
    "complaints": {
        "reporting": r"cara melapor|cara membuat laporan|prosedur pelaporan|mekanisme pelaporan|complaint procedure|submit a complaint|complaint access|pengaduan masyarakat",
        "followup": r"tindak lanjut laporan|status laporan|perkembangan laporan|penanganan laporan|complaint status|complaint follow.up|complaint handling",
        "delays": r"keterlambatan penanganan laporan|laporan belum ditindaklanjuti|response delays|lambat menanggapi laporan",
    },
    "information": {
        "regulations": r"aturan pemilu|peraturan pemilu|regulasi pemilu|election regulations|ketentuan pemilu",
        "announcements": r"pengumuman resmi|official announcements|informasi pemilu|informasi pemilihan",
        "availability": r"akses informasi|permintaan informasi|public information|information availability|information access",
    },
    "supervision": {
        "activities": r"pengawasan pemilu|pengawasan pemilihan|supervision activities|election oversight|kinerja pengawasan",
        "prevention": r"pencegahan pelanggaran|preventive measures|upaya pencegahan|pengawasan preventif",
        "coordination": r"koordinasi pengawasan|field coordination|koordinasi lapangan",
    },
    "transparency": {
        "decisions": r"penjelasan keputusan|alasan keputusan|decision explanations|penjelasan putusan",
        "documents": r"keterbukaan informasi|akses dokumen|public access to information|permohonan informasi publik",
        "processes": r"transparansi bawaslu|akuntabilitas bawaslu|institutional transparency|procedural transparency|akuntabilitas lembaga",
    },
    "education": {
        "voter_education": r"pendidikan pemilih|voter education|edukasi pemilih|pendidikan politik",
        "outreach": r"sosialisasi bawaslu|public outreach|pengawasan partisipatif|sosialisasi pengawasan",
        "materials": r"materi edukasi|educational materials|bahan sosialisasi",
    },
    "access": {
        "channels": r"kanal pengaduan|saluran pengaduan|kontak bawaslu|contact channels|nomor kontak",
        "accessibility": r"aksesibilitas layanan|service accessibility|akses pelayanan|pelayanan publik",
        "response": r"respons petugas|respon petugas|responsivitas|pelayanan bawaslu|service responsiveness|public service",
    },
    "claims": {
        "procedural_claims": r"procedural claims|klaim prosedur|dugaan penyimpangan prosedur",
        "activity_claims": r"institutional activity claims|klaim terhadap bawaslu|tuduhan terhadap bawaslu",
        "clarification": r"klarifikasi bawaslu|permintaan klarifikasi|context clarification|factual clarification",
    },
}
ALIASES = {
    "integrity": ("Impartiality & Integrity","Institutional impartiality","Institutional independence","Procedural fairness","Bawaslu neutrality","Institutional integrity","Netralitas Bawaslu"),
    "complaints": ("Complaint Handling","Complaint access & follow-up","Complaint follow-up","Complaint access","Complaint handling and follow-up","Reporting procedures","Penanganan pengaduan"),
    "information": ("Public Information","Information availability","Official announcements","Election regulations","Informasi publik"),
    "supervision": ("Supervision Effectiveness","Supervision activities","Electoral supervision","Preventive measures","Field coordination","Efektivitas pengawasan"),
    "transparency": ("Institutional Transparency","Transparency & information","Transparency","Institutional accountability","Public access to information","Procedural transparency","Keterbukaan informasi"),
    "education": ("Public Education","Voter education","Public outreach","Educational materials","Edukasi publik"),
    "access": ("Accessibility & Responsiveness","Service responsiveness","Service accessibility","Service access","Contact channels","Public service","Responsivitas layanan"),
    "claims": ("Institutional Claims & Clarification","Institutional claims","Factual clarification","Context clarification","Klarifikasi institusional"),
}
from .bawaslu_reputation_registry import TOPIC_KEYS
SENTIMENTS = ("POSITIVE", "NEUTRAL", "NEGATIVE", "UNCLASSIFIED")

def normalized(value):
    return " ".join(re.sub(r"[^a-z0-9]+"," ",str(value or "").casefold()).split())

_ALIAS = {normalized(label): key for key, labels in ALIASES.items() for label in labels}
_MATCH = {topic: {sub:re.compile(r"(?<!\w)(?:"+expr+r")(?!\w)",re.I) for sub,expr in subs.items()}
          for topic,subs in PATTERNS.items()}
_SUB_LABELS = {
    "complaints": {"complaint access":"reporting","reporting procedures":"reporting","complaint follow up":"followup","response delays":"delays"},
    "information": {"election regulations":"regulations","official announcements":"announcements","information availability":"availability"},
    "access": {"service accessibility":"accessibility","service responsiveness":"response","contact channels":"channels"},
    "transparency": {"public access to information":"documents","procedural transparency":"processes"},
}
# Only explicit office-name references are attributed, not unrelated mentions of
# provinces, source author location or the officer's incident jurisdiction.
def _office_patterns():
    names = {}
    for code,aliases in INDONESIAN_PROVINCE_ALIASES.items():
        for name in aliases + [PROVINCE_BY_CODE.get(code,{}).get("name","")]:
            if name:
                names["provinsi "+name.casefold()] = (code,"province:"+code,"Bawaslu Provinsi "+aliases[0])
                names[name.casefold()] = (code,"province:"+code,"Bawaslu Provinsi "+aliases[0])
    for row in REGENCIES:
        name = str(row.get("name") or "")
        code = str(row.get("province_code") or "")
        if name and code and name.casefold().startswith(("kabupaten ","kota ")):
            names[name.casefold()] = (code,"regency:"+str(row["code"]),"Bawaslu "+name)
            if name.casefold().startswith("kabupaten "):
                names["kab. "+name[10:].casefold()] = names[name.casefold()]
    for name in ("ri","republik indonesia","pusat"):
        names[name] = ("","national","Bawaslu RI")
    expression = "|".join(re.escape(k).replace(r"\ ",r"\s+") for k in sorted(names,key=len,reverse=True))
    return names,re.compile(r"(?<!\w)bawaslu\s+("+expression+r")(?!\w)",re.I)

_OFFICES,_OFFICE_RE = _office_patterns()

def _office_refs(text):
    found={}
    for match in _OFFICE_RE.finditer(text):
        key=" ".join(match.group(1).casefold().split())
        if key in _OFFICES:
            province,office,label=_OFFICES[key]
            found[office]={"id":office,"label":label,"province_code":province}
    return tuple((x["id"],x["label"],x["province_code"]) for x in found.values())

def feedback_record(record, text):
    """Restrict to institutional context within the already-routed reputation view."""
    body=str(text or "")[:50000]
    labels=[normalized(v) for v in record.get("topics",[])+record.get("concerns",[])]
    # Explicit institutional classifications, named references, or a recognized
    # saved institutional concern. Generic Public Information alone is insufficient.
    mapped={_ALIAS[v] for v in labels if v in _ALIAS}
    institutional=("bawaslu reputation" in labels or bool(re.search(r"(?<!\w)bawaslu(?!\w)",body,re.I))
                   or bool(mapped-{"information","education","supervision"}))
    if not institutional:
        return None
    subjects={}
    for topic,patterns in _MATCH.items():
        subs={sub for sub,pattern in patterns.items() if pattern.search(body)}
        subs.update(_SUB_LABELS.get(topic,{}).get(v) for v in labels if v in _SUB_LABELS.get(topic,{}))
        if subs or topic in mapped:
            subjects[topic]=sorted(subs) or ["unspecified"]
    if not subjects:
        subjects={"unclassified":["unspecified"]}
    refs=[{"id":k,"label":label,"province_code":code} for k,label,code in _office_refs(body)]
    sentiment=str(record.get("sentiment") or "").upper()
    return {"subjects":subjects,"offices":refs,"province_codes":sorted({r["province_code"] for r in refs if r["province_code"]}),
            "sentiment":sentiment if sentiment in SENTIMENTS else "UNCLASSIFIED",
            "reviewed":bool(record.get("reviewed"))}

def empty_bucket():
    return {"records":0,"reviewed":0,"sentiments":{s:0 for s in SENTIMENTS},
            "engagement":0,"engagement_known":0,"dated_records":0}

def add_bucket(bucket, feedback):
    bucket["records"]+=1
    bucket["reviewed"]+=int(feedback["reviewed"])
    bucket["sentiments"][feedback["sentiment"]]+=1
    value = feedback.get("engagement")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        bucket["engagement"] += value
        bucket["engagement_known"] += 1
        if "engagement_by_sentiment" in bucket:
            bucket["engagement_by_sentiment"][feedback["sentiment"]] += value
    if feedback.get("publication_date"):
        bucket["dated_records"] += 1

def empty_landscape(start=None, end=None):
    return {"method":"AI_EXCLUSIVE_REPUTATION_TOPIC_V1","totals":empty_bucket(),
            "period":{"from":start.isoformat() if start else None,"to":end.isoformat() if end else None},
            "activity":{},"topics":{},"regions":{},"offices":{},"unattributed":empty_bucket(),"unlocated":empty_bucket()}

def add_feedback(landscape, feedback):
    # Publication dates come from the authorized WIB reporting population.
    # Historical records without a valid date remain in totals, not the timeline.
    day = feedback.get("publication_date")
    try:
        day = date.fromisoformat(day).isoformat() if day else None
    except (TypeError, ValueError):
        day = None
    feedback = {**feedback, "publication_date":day}
    if day:
        bounds = landscape["period"]
        bounds["from"] = min(bounds["from"] or day, day)
        bounds["to"] = max(bounds["to"] or day, day)
    add_bucket(landscape["totals"],feedback)
    for topic,subs in feedback["subjects"].items():
        b=landscape["topics"].setdefault(topic,{**empty_bucket(),"subtopics":{}})
        add_bucket(b,feedback)
        if day:
            daily = landscape["activity"].setdefault(topic,{}).setdefault(day,{**empty_bucket(),
                "engagement_by_sentiment":{s:0 for s in SENTIMENTS}})
            add_bucket(daily,feedback)
        for sub in subs:
            add_bucket(b["subtopics"].setdefault(sub,empty_bucket()),feedback)
    for code in feedback["province_codes"]:
        add_bucket(landscape["regions"].setdefault(code,empty_bucket()),feedback)
    for ref in feedback["offices"]:
        add_bucket(landscape["offices"].setdefault(ref["id"],{**ref,**empty_bucket()}),feedback)
    if not feedback["offices"]:
        add_bucket(landscape["unattributed"],feedback)
    if not feedback["province_codes"]:
        add_bucket(landscape["unlocated"],feedback)

def matches_feedback(feedback, region="", topic="", subtopic="", office=""):
    if region and province_code_for(region) not in feedback["province_codes"]:
        return False
    if topic and topic not in feedback["subjects"]:
        return False
    if subtopic and (not topic or subtopic not in feedback["subjects"].get(topic,[])):
        return False
    if office == "unassigned":
        return not feedback["offices"]
    if office and office not in {r["id"] for r in feedback["offices"]}:
        return False
    return True
