"""Recover missing public statistical charts from cited, read evidence.

No searches, stored figures, model calls or private-source access. Keep the
existing chart validator and annual-series checks as the first choice.
"""
import re
from urllib.parse import urlsplit
from . import charts, statistics

# Only equivalent classifications; no numeric data is encoded here.
VIOLATION_TYPES = (
    ("Ethical-code violations", "Pelanggaran kode etik", "Pelanggaran kod etika",
     ("ethical-code violations", "ethical code violations", "ethics violations", "code of ethics violations", "pelanggaran kode etik", "pelanggaran kod etika")),
    ("Administrative violations", "Pelanggaran administrasi", "Pelanggaran pentadbiran",
     ("administrative violations", "administration violations", "pelanggaran administrasi", "pelanggaran administratif", "pelanggaran pentadbiran")),
    ("Other statutory violations", "Pelanggaran peraturan perundang-undangan lainnya", "Pelanggaran undang-undang lain",
     ("other statutory violations", "other legal violations", "violations of other laws", "pelanggaran peraturan perundang-undangan lainnya", "pelanggaran hukum lainnya", "pelanggaran undang-undang lain")),
    ("Criminal violations", "Pelanggaran tindak pidana", "Pelanggaran jenayah",
     ("criminal violations", "criminal offences", "criminal offenses", "pelanggaran tindak pidana", "pelanggaran jenayah")),
)
COUNT = r"\d+(?:[.,]\d{3})*"
UNIT_GROUPS = (
    ("cases", "case", "kasus", "kes", "perkara"),
    ("activities", "activity", "kegiatan", "aktivitas", "aktiviti"),
    ("people", "persons", "orang", "penduduk"),
    ("voters", "voter", "pemilih", "pengundi"),
    ("reports", "report", "laporan"),
    ("findings", "finding", "temuan"),
    ("posts", "post", "unggahan", "postingan", "hantaran"),
    ("mentions", "mention", "sebutan"),
    ("responses", "response", "jawaban", "respons"),
    ("households", "household", "rumah tangga", "isi rumah"),
    ("incidents", "incident", "kejadian", "insiden"),
    ("%", "percent", "persen", "peratus"),
)
# A single clause must couple the numeric value to the category and unit.
# Never read the first arbitrary number after a label across another clause.
def _pair(text, labels, units):
    label="(?:"+"|".join(re.escape(x) for x in sorted(labels,key=len,reverse=True))+")"
    unit="(?:"+"|".join(re.escape(x) for x in sorted(units,key=len,reverse=True))+")"
    prefix=r"\s*(?:(?:sebanyak|sebesar|mencapai|berjumlah|was|were|at|of|highest at|were highest at|with|recorded|totalled|totaled)\s+)*[:=]?\s*\(?\s*"
    after=re.compile(r"(?<![\w-])"+label+r"(?![\w-])"+prefix+r"("+charts.NUM.pattern+r")\s*(?:"+unit+r")?(?=\s*(?:[,;.)]|$|\band\b|\bdan\b|\bfollowed\b))",re.I)
    before=re.compile(r"(?<!\w)("+charts.NUM.pattern+r")\s*"+unit+r"\s+(?:of\s+)?"+label+r"(?![\w-])",re.I)
    return {charts.number(m[1]) for pattern in (after,before) for m in pattern.finditer(charts.norm(text))}

def _official(row):
    return (charts.eligible(row) and row.get("type")=="PUBLIC_OFFICIAL"
            and row.get("read_status")=="READ"
            and str(row.get("url") or "").startswith("https://"))

def _violation_chart(answer, sources, parts, question, language):
    # Narrow scope: general-election classification, not allegations, local
    # elections, money politics, or processing-stage percentages.
    if not re.search(r"\b(?:violation types?|types? of (?:electoral |election )?violations?|categorized by violation type|jenis pelanggaran|kategori pelanggaran)\b",question,re.I):return []
    if len(statistics.years(question))!=1 or re.search(r"\b(?:money politics|vote buying|politik uang|politik wang|pilkada|pemilihan kepala daerah|registered|investigated|followed up|registrasi|ditindaklanjuti|province|provinsi|kabupaten|kota|district|regional|allegations?|dugaan)\b",question,re.I):return []
    year=statistics.years(question)[0]
    index={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    for sid,row in sources.items():
        try:host=(urlsplit(row.get("resolved_url") or row["url"]).hostname or "").lower()
        except ValueError:continue
        if not (host=="bawaslu.go.id" or host.endswith(".bawaslu.go.id")):continue
        # The official article has different election years and Pemilu /
        # Pemilihan in the same document. Isolate the requested Pemilu block.
        source=charts.norm(row["excerpt"])
        anchor=re.compile(r"\b(?:pada\s+)?pemilu\s+(?:serentak\s+)?(?:tahun\s+)?"+year+r"\b")
        cutoff=re.compile(r"\b(?:pemilu|pemilihan|pilkada)\s+(?:serentak\s+)?(?:tahun\s+)?(?:19|20)\d{2}\b")
        cited=" ".join(p for p,ids in parts if sid in ids)
        if year not in cited:continue
        for hit in anchor.finditer(source):
            tail=source[hit.end():hit.end()+1100]
            stop=cutoff.search(tail)
            block=tail[:stop.start()] if stop else tail
            points=[]
            for family in VIOLATION_TYPES:
                values=_pair(block,family[3],("kasus","perkara"))
                stated=_pair(cited,family[3],("cases","case","kasus","perkara","kes"))
                if len(values)!=1 or not values.issubset(stated):break
                value=next(iter(values))
                if value is None or value<0 or value!=int(value):break
                points.append({"label":family[index],"value":int(value),"source_id":sid})
            if len(points)!=len(VIOLATION_TYPES):continue
            if not any(p["value"] for p in points):continue
            # Preserve count comparisons even when the publication's overall
            # case count disagrees. Never manufacture a missing pie segment.
            totals=set()
            for total_hit in anchor.finditer(source):
                context=source[total_hit.end():total_hit.end()+360]
                stop=cutoff.search(context)
                if stop:context=context[:stop.start()]
                total=re.search(r"\b(?:jumlah perkara yang dapat dikategorikan sebagai pelanggaran|jumlah (?:kasus )?pelanggaran)\s+(?:sebanyak|sebesar|mencapai)\s+("+COUNT+r")\s+kasus\b",context)
                if total:totals.add(charts.number(total[1]))
            complete=totals=={sum(p["value"] for p in points)} and bool(re.search(r"\b(?:empat jenis|four types)\b",source))
            typ="doughnut" if charts.PIE_REQUEST.search(question) and complete else "bar"
            points.sort(key=lambda p:-p["value"])
            title=("Classified electoral violations by type","Pelanggaran Pemilu menurut jenis","Pelanggaran pilihan raya mengikut jenis")[index]
            return [{"type":typ,"title":title,"unit":("Cases","Kasus","Kes")[index],"period":year,"points":points,"language":language}]
    return []

def _requested_scope(question, block):
    # A chart request about a specific subtopic must not be fulfilled using
    # merely adjacent general election statistics.
    for pattern in (
        r"\b(?:money politics|vote buying|politik uang|politik wang)\b",
        r"\b(?:registration|registered|registrasi|terdaftar|diregistrasi|berdaftar)\b",
        r"\b(?:investigat\w*|penyelidikan|penyidikan|diperiksa|disiasat)\b",
        r"\b(?:followed up|follow.up|tindak lanjut|ditindaklanjuti|tindakan susulan)\b",
        r"\b(?:pilkada|pemilihan kepala daerah|regional election)\b",
    ):
        if re.search(pattern,question,re.I) and not re.search(pattern,block,re.I):return False
    return True

def _explicit_lists(answer, sources, parts, question, language):
    """Generic literal labelled counts in a single official evidence block.

    Recover lists omitted by the model's chart proposal. Require an explicit
    shared measurement on each source item, identical values in cited prose,
    distinct labels, one source block and a matching reporting period.
    """
    if not (statistics.COMPARISON.search(question) or charts.visual_requested(question)):return []
    years=statistics.requested_years(question)
    if len(years)>1:return []  # annual validation belongs to the existing series path
    # A list with multiple process stages or different units is not a distribution.
    unit_pattern="|".join(re.escape(x) for group in UNIT_GROUPS for x in group)
    pattern=re.compile(r"(?:^|(?<=[;:\n,]))\s*(?:[-•]\s*)?([\w][\w -]{0,46}?)\s*(?:[:=]\s*|\(\s*)("+charts.NUM.pattern+r")\s*("+unit_pattern+r")\s*\)?(?=\s*(?:[,;.\n]|$))",re.I)
    for sid,row in sources.items():
        cited="\n".join(p for p,ids in parts if sid in ids)
        if not cited:continue
        for block in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])",str(row["excerpt"])):
            if len(block)>3000 or not _requested_scope(question,block) or (years and (years[0] not in block or years[0] not in cited)):continue
            if len(set(statistics.years(block)))>1:continue
            groups={}
            encountered=set()
            for m in pattern.finditer(block):
                label=charts.clean_field(m[1],48);value=charts.number(m[2]);unit=m[3].lower()
                group=next((g for g in UNIT_GROUPS if unit in g),None)
                if group:encountered.add(group)
                if not label or len(label.split())>5 or charts.LEGAL_UNIT.search(label) or charts.chrono(label) or not group or value is None or value<0:continue
                if re.search(r"\b(?:total|jumlah|overall|subtotal|keseluruhan)\b",label,re.I):continue
                if value not in _pair(cited,(label,),group):continue
                groups.setdefault(group,{}).setdefault(charts.norm(label),[]).append((label,value))
            # Never select a convenient subset from mixed measures.
            if len(groups)!=1 or len(encountered)!=1:continue
            group,items=next(iter(groups.items()))
            if not 2<=len(items)<=12 or any(len(set(v))!=1 for v in items.values()):continue
            points=[{"label":v[0][0],"value":v[0][1],"source_id":sid} for v in items.values()]
            if not any(p["value"] for p in points):continue
            if group[0]=="%" and any(p["value"]>100 for p in points):continue
            # A reported total is not another category.
            if any(re.search(r"\b(?:total|jumlah|overall|subtotal|keseluruhan)\b",p["label"],re.I) for p in points):continue
            title={"English":"Reported statistical breakdown","Indonesian":"Rincian statistik yang dilaporkan","Malay":"Pecahan statistik yang dilaporkan"}.get(language,"Reported statistical breakdown")
            # Count-based pie only when the publication explicitly establishes
            # mutually exclusive/complete categories and the reported total.
            # Include every source list item, not a selected subset.
            total_pattern=r"\b(?:total|jumlah keseluruhan|jumlah total)\s*[:=]?\s*("+COUNT+r")\s*(?:"+"|".join(re.escape(x) for x in group)+r")"
            totals={charts.number(m[1]) for m in re.finditer(total_pattern,block,re.I)}
            complete=(bool(re.search(r"\b(?:mutually exclusive|saling eksklusif|saling lepas|kategori tidak bertindih)\b",block,re.I))
                      and totals=={sum(p["value"] for p in points)}
                      and len([m for m in pattern.finditer(block) if not re.search(r"\b(?:total|jumlah|overall|subtotal|keseluruhan)\b",m[1],re.I)])==len(points))
            typ="doughnut" if charts.PIE_REQUEST.search(question) and complete else "bar"
            return [{"type":typ,"title":title,"unit":group[0],"period":years[0] if years else "","points":points,"language":language}]
    return []

def _unit_matches(unit, text):
    n=charts.norm(unit)
    equivalents=next((g for g in UNIT_GROUPS if n in g),(n,))
    return any(re.search(r"(?<!\w)"+re.escape(u)+r"(?!\w)",charts.norm(text)) for u in equivalents)

def _localized_candidates(answer,sources,parts,question,language,candidates):
    body=" ".join(p for p,_ in parts)
    years=statistics.requested_years(question)
    if len(years)>1:return []  # do not relax annual comparability
    for candidate in (candidates if isinstance(candidates,list) else [])[:4]:
        if not isinstance(candidate,dict):continue
        points=candidate.get("points") or []
        if not isinstance(points,list) or not 2<=len(points)<=12 or not all(isinstance(p,dict) for p in points):continue
        owners={p.get("source_id") for p in points if isinstance(p.get("source_id"),str)}
        if len(owners)!=1:continue
        row=sources.get(next(iter(owners)))
        if not row:continue
        unit=candidate.get("unit")
        if not isinstance(unit,str) or not any(charts.norm(unit) in g for g in UNIT_GROUPS):continue
        # Exact original quotations and a common explicit measurement and
        # period in one source sentence/paragraph; no nearby-year substitution.
        quotes=[p.get("quote") for p in points]
        if not all(isinstance(q,str) and q.strip() and _unit_matches(unit,q) for q in quotes):continue
        group=next(g for g in UNIT_GROUPS if charts.norm(unit) in g)
        if not all(isinstance(p.get("label"),str) and type(p.get("value")) in (int,float)
                   and p["value"] in _pair(q,(p["label"],),group) for p,q in zip(points,quotes)):continue
        blocks=re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])",str(row["excerpt"]))
        if not any(len(b)<=3000 and _requested_scope(question,b) and (not years or years[0] in b) and len(set(statistics.years(b)))<=1
                   and _unit_matches(unit,b) and all(charts.norm(q) in charts.norm(b) for q in quotes) for b in blocks):continue
        chart=charts._chart(candidate,parts,sources,body,question,unit_matches=_unit_matches)
        if chart:
            if chart["type"]=="doughnut" and not re.search(r"\b(?:mutually exclusive|saling eksklusif|saling lepas|kategori tidak bertindih)\b",row["excerpt"],re.I):chart["type"]="bar"
            return [dict(chart,language=language)]
    return []

def recover(answer, rows, question, language="English", candidates=None):
    if charts.NO_CHART.search(question or "") or not (statistics.requested(question) or charts.visual_requested(question)):
        return []
    if re.search(r"\b(?:hypothetical|fictional|hipotetis|simulasi|rekaan)\b",question,re.I):return []
    sources={r["id"]:r for r in rows if _official(r)}
    parts=charts.segments(answer,sources)
    return _violation_chart(answer,sources,parts,question,language) or _explicit_lists(answer,sources,parts,question,language) or _localized_candidates(answer,sources,parts,question,language,candidates)
