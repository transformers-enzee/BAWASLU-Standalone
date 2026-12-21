"""Recover missing public statistical charts from cited, read evidence.

No searches, stored figures, model calls or private-source access. Keep the
existing chart validator and annual-series checks as the first choice.
"""
import re
import math
from urllib.parse import urlsplit
from . import charts, statistics, statistical_leads

# Only equivalent classifications; no numeric data is encoded here.
VIOLATION_TYPES = (
    ("Ethical-code violations", "Pelanggaran kode etik", "Pelanggaran kod etika",
     ("ethical-code violations", "ethical code violations", "ethical violations", "ethics violations", "code of ethics violations", "pelanggaran kode etik", "pelanggaran kod etika", "kode etik")),
    ("Administrative violations", "Pelanggaran administrasi", "Pelanggaran pentadbiran",
     ("administrative violations", "administration violations", "administrative electoral violations", "pelanggaran administrasi", "pelanggaran administratif", "pelanggaran pentadbiran")),
    ("Other statutory violations", "Pelanggaran peraturan perundang-undangan lainnya", "Pelanggaran undang-undang lain",
     ("other statutory violations", "other legal violations", "violations of other laws", "violations of other legislation", "pelanggaran peraturan perundang-undangan lainnya", "pelanggaran hukum lainnya", "pelanggaran undang-undang lain")),
    ("Criminal violations", "Pelanggaran tindak pidana", "Pelanggaran jenayah",
     ("criminal violations", "criminal offences", "criminal offenses", "pelanggaran tindak pidana", "pelanggaran pidana", "pelanggaran jenayah")),
)
MAX_PUBLIC_POINTS=40
COUNT = r"\d+(?:[.,]\d{3})*"
UNIT_GROUPS = (
    ("cases", "case", "kasus", "kes", "perkara"),
    ("applications", "application", "permohonan"),
    ("activities", "activity", "kegiatan", "aktivitas", "aktiviti"),
    ("people", "persons", "population", "orang", "penduduk", "populasi"),
    ("voters", "voter", "pemilih", "pengundi"),
    ("reports", "report", "laporan"),
    ("findings", "finding", "temuan"),
    ("posts", "post", "unggahan", "postingan", "hantaran"),
    ("mentions", "mention", "sebutan"),
    ("responses", "response", "jawaban", "respons"),
    ("households", "household", "rumah tangga", "isi rumah"),
    ("incidents", "incident", "kejadian", "insiden"),
    ("votes", "vote", "suara"),
    ("ballots", "ballot", "surat suara"),
    ("tonnes", "tonne", "tons", "ton"),
    ("hectares", "hectare", "hektar", "ha"),
    ("kilometres", "kilometers", "kilometre", "kilometer", "km"),
    ("rupiah", "idr", "rp"),
    ("%", "percent", "percentage", "persen", "persentase", "peratus", "peratusan"),
)
# A single clause must couple the numeric value to the category and unit.
# Never read the first arbitrary number after a label across another clause.
def _pair(text, labels, units, implicit_before=False):
    label="(?:"+"|".join(re.escape(x) for x in sorted(labels,key=len,reverse=True))+")"
    unit="(?:"+"|".join(re.escape(x) for x in sorted(units,key=len,reverse=True))+")"
    prefix=r"\s*(?:(?:sebanyak|sebesar|mencapai|berjumlah|tercatat|was|were|at|of|highest at|were highest at|was the largest category at|were the largest category at|with|recorded|reported|totalled|totaled|stood at)\s+)*[:=,]?\s*\(?\s*"
    after=re.compile(r"(?<![\w-])"+label+r"(?![\w-])"+prefix+r"("+charts.NUM.pattern+r")\s*(?:"+unit+r")?(?=\s*(?:[,;.)]|$|\band\b|\bdan\b|\bfollowed\b))",re.I)
    before=re.compile(r"(?<!\w)("+charts.NUM.pattern+r")\s+"+(r"(?:"+unit+r"\s+(?:of\s+)?)?" if implicit_before else unit+r"\s+(?:of\s+)?")+label+r"(?![\w-])",re.I)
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
    options=[]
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
        if year not in cited and year not in question:continue
        for hit in anchor.finditer(source):
            tail=source[hit.end():hit.end()+1100]
            stop=cutoff.search(tail)
            block=tail[:stop.start()] if stop else tail
            points=[]
            for family in VIOLATION_TYPES:
                values=_pair(block,family[3],("kasus","perkara"),implicit_before=True)
                stated=_pair(cited,family[3],("cases","case","kasus","perkara","kes"),implicit_before=True)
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
            typ="doughnut" if charts.distribution_requested(question) and complete and len(points)<=12 else "bar"
            points.sort(key=lambda p:-p["value"])
            title=("Classified electoral violations by type","Pelanggaran Pemilu menurut jenis","Pelanggaran pilihan raya mengikut jenis")[index]
            chart={"type":typ,"title":title,"unit":("Cases","Kasus","Kes")[index],"period":year,"points":points,"language":language}
            # A final paragraph with a single owner is stronger than the earlier
            # discussion of two conflicting datasets. Never mix their figures.
            complete_parts=[(len(ids)==1,i) for i,(p,ids) in enumerate(parts) if sid in ids and
                all(point["value"] in _pair(p,family[3],("cases","case","kasus","perkara","kes"),implicit_before=True)
                    for family in VIOLATION_TYPES for point in points if point["label"]==family[index])]
            if complete_parts:
                options.append((max(complete_parts),chart))
            else:
                options.append(((False,-1),chart))
    if not options:return []
    options.sort(key=lambda x:x[0],reverse=True)
    # Do not silently elect a preferred figure where the answer does not
    # select one publication. Display alternative, individually cited sets.
    if len(options)>1 and options[0][0]==options[1][0]:
        distinct={}
        for score,c in options:
            if score==options[0][0]:
                key=tuple((p["label"],p["value"]) for p in c["points"])
                distinct.setdefault(key,c)
        if len(distinct)>1:
            for c in distinct.values():
                c["type"]="bar"
                row=sources[c["points"][0]["source_id"]]
                short=charts.clean_field(row.get("title"),100)
                c["title"]=(c["title"]+" — "+(short or "Source "+c["points"][0]["source_id"]))[:130]
            return list(distinct.values())[:2]
    return [options[0][1]]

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
    if not (statistics.COMPARISON.search(question) or charts.visual_requested(question) or statistics.evidence_comparison(question)):return []
    years=statistics.requested_years(question)
    if len(years)>1:return []  # annual validation belongs to the existing series path
    # A list with multiple process stages or different units is not a distribution.
    unit_pattern="|".join(re.escape(x) for group in UNIT_GROUPS for x in group)
    pattern=re.compile(r"(?:^|(?<=[;:\n,])|(?<= and )|(?<= dan )|(?<= disusul ))\s*(?:[-•]\s*)?([\w][\w -]{0,46}?)\s*(?:[:=]\s*|\(\s*|\s+(?:recorded|reported|reached|at|mencapai|sebanyak|sebesar|berjumlah|tercatat)\s+)("+charts.NUM.pattern+r")\s*("+unit_pattern+r")\s*\)?(?=\s*(?:[,;.\n]|\band\b|\bdan\b|$))",re.I)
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
                if not label or len(label.split())>5 or charts.LEGAL_UNIT.search(label) or not group or value is None or value<0:continue
                if re.search(r"\b(?:total|jumlah|overall|subtotal|keseluruhan)\b",label,re.I):continue
                if value not in _pair(cited,(label,),group,implicit_before=True):continue
                groups.setdefault(group,{}).setdefault(charts.norm(label),[]).append((label,value))
            # Never select a convenient subset from mixed measures.
            if len(groups)!=1 or len(encountered)!=1:continue
            group,items=next(iter(groups.items()))
            if not 2<=len(items)<=MAX_PUBLIC_POINTS or any(len(set(v))!=1 for v in items.values()):continue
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
            typ="doughnut" if charts.distribution_requested(question) and complete and len(points)<=12 else "bar"
            if all(re.fullmatch(r"(?:19|20)\d{2}",p["label"]) for p in points) and statistics.metric(question):continue
            chart=_dated_visual({"type":typ,"title":title,"unit":group[0],"period":years[0] if years else "","points":points,"language":language},question)
            if chart:return [chart]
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

def _dispute_applications(answer,sources,parts,question,language):
    """Recover a documented application-count series, not resolved disputes.

    The direct official publication is a lead only. Require an actual read
    Table 9 with the two ordered year columns and a single exact total row,
    plus both year/value pairs and the application measure in cited prose.
    """
    if not statistical_leads.dispute_request(question):return []
    # If the user explicitly requests a particular outcome, do not substitute
    # the volume of received applications for it.
    if re.search(r"\b(?:resolved|settled|successful|mediation|adjudication|dismissed|rejected|dikabulkan|ditolak|diselesaikan|mediasi|adjudikasi)\b",question,re.I):return []
    for sid,row in sources.items():
        try:host=(urlsplit(row.get("resolved_url") or row["url"]).hostname or "").lower()
        except (ValueError,KeyError):continue
        if not (host=="bawaslu.go.id" or host.endswith(".bawaslu.go.id")):continue
        if row.get("read_status")!="READ":continue
        raw=str(row["excerpt"])
        # Keep the original line/column boundaries, rejecting other tables.
        block=re.search(r"\bTabel\s+9\s+Rekapitulasi\s+Hasil\s+Penyelesaian\s+Sengketa\s+Proses\s+Pemilu\b([\s\S]{0,2400})",raw,re.I)
        if not block:continue
        text=re.split(r"\bTabel\s+\d+\b",block[1],maxsplit=1,flags=re.I)[0]
        head=re.search(r"Kategori[\s|]+Klasifikasi[\s|]+Pemilu\s+2019[\s|]+Pemilu\s+2024",text,re.I)
        if not head:continue
        values=re.findall(r"(?m)^\s*\|?\s*Permohonan[ \t|]+Jumlah[ \t|]+("+COUNT+r")[ \t|]+("+COUNT+r")[ \t|]*$",text[head.end():],re.I)
        if len(values)!=1:continue
        numbers=[charts.number(v) for v in values[0]]
        if any(v is None or v<0 or int(v)!=v for v in numbers) or not any(numbers):continue
        cited=" ".join(t for t,ids in parts if sid in ids)
        if not re.search(r"\b(?:applications?|permohonan)\b",cited,re.I):continue
        if not all(charts._year_value(cited,y,v) for y,v in zip(("2019","2024"),numbers)):continue
        title={"English":"Election-process dispute applications","Indonesian":"Permohonan sengketa proses Pemilu","Malay":"Permohonan pertikaian proses pilihan raya"}.get(language,"Election-process dispute applications")
        unit={"English":"Applications","Indonesian":"Permohonan","Malay":"Permohonan"}.get(language,"Applications")
        return [{"type":"bar","title":title,"unit":unit,"period":"","language":language,
            "points":[{"label":year,"value":int(value),"source_id":sid} for year,value in zip(("2019","2024"),numbers)]}]
    return []

def recover(answer, rows, question, language="English", candidates=None, *, evidence_driven=False):
    if charts.NO_CHART.search(question or "") or not (statistics.requested(question) or charts.visual_requested(question) or (evidence_driven and statistics.evidence_comparison(question))):
        return []
    if re.search(r"\b(?:hypothetical|fictional|hipotetis|simulasi|rekaan)\b",question,re.I):return []
    sources={r["id"]:r for r in rows if _official(r)}
    parts=charts.segments(answer,sources)
    official_result=(_violation_chart(answer,sources,parts,question,language) or _dispute_applications(answer,sources,parts,question,language) or _native_proposals(answer,sources,parts,question,language,candidates) or _table_recovery(answer,sources,parts,question,language) or _explicit_lists(answer,sources,parts,question,language) or _localized_candidates(answer,sources,parts,question,language,candidates))
    if official_result:return [dict(c,public_statistical=True) for c in official_result]
    # Existing public research may also cite a read non-government publication.
    # Require a source-native proposal independently matched to its cited answer;
    # do not treat it as an official national statistic.
    reports={r["id"]:r for r in rows if charts.eligible(r) and r.get("read_status")=="READ" and r.get("type")=="PUBLIC_REPORT" and str(r.get("url") or "").startswith("https://")}
    return [dict(c,public_statistical=True) for c in _native_proposals(answer,reports,charts.segments(answer,reports),question,language,candidates)]

# Generic public evidence-to-chart recovery. Measurement names are not limited
# to elections; exact source row values and citation ownership govern plotting.
_MONTHS = {
    "jan":1,"january":1,"januari":1,"feb":2,"february":2,"februari":2,
    "mar":3,"march":3,"maret":3,"mac":3,"apr":4,"april":4,
    "may":5,"mei":5,"jun":6,"june":6,"juni":6,"jul":7,"july":7,"juli":7,"julai":7,
    "aug":8,"august":8,"agustus":8,"ogos":8,"sep":9,"sept":9,"september":9,
    "oct":10,"october":10,"okt":10,"oktober":10,"nov":11,"november":11,
    "dec":12,"december":12,"des":12,"desember":12,"dis":12,"disember":12,
}
_GENERIC_HEADS = re.compile(r"^(?:value|values|figure|figures|number|numbers|data|nilai|angka|jumlah|total|bilangan|no\.?|nomor|nombor|rank|ranking|index|id)$",re.I)
_TOTAL = re.compile(r"^(?:all|total|overall|subtotal|jumlah|jumlah keseluruhan|keseluruhan|grand total|national total)$",re.I)
_TRANSLATED_LABELS = (
    ("male","men","laki-laki","laki laki","lelaki","pria"),("female","women","perempuan","wanita"),
    ("urban","perkotaan","bandar"),("rural","perdesaan","pedesaan","luar bandar"),
    ("yes","ya"),("no","tidak"),("positive","positif"),("negative","negatif"),("neutral","netral"),
)
def _labels(label):
    name=charts.norm(label)
    for family in VIOLATION_TYPES:
        if name in set(map(charts.norm,(*family[:3],*family[3]))):
            return tuple(dict.fromkeys(map(charts.norm,(*family[:3],*family[3]))))
    return next((g for g in _TRANSLATED_LABELS if name in g),(name,))

def _date_key(label, fallback_year=None):
    """Chronological measured dates, including translated months/quarters."""
    n=charts.norm(label)
    if re.fullmatch(r"(?:19|20)\d{2}-\d{2}",n) and charts.chrono(n):return n+"-00"
    direct=charts.chrono(n)
    if direct:return direct
    q=re.fullmatch(r"(?:q|quarter\s*|triwulan\s*|suku\s*)\s*([1-4])(?:\s+((?:19|20)\d{2}))?",n)
    if q and (q[2] or fallback_year):
        return f"{q[2] or fallback_year}-{(int(q[1])-1)*3+1:02d}-00"
    m=re.fullmatch(r"([a-z]+)\.?\s*((?:19|20)\d{2})?",n)
    if m and m[1] in _MONTHS and (m[2] or fallback_year):
        return f"{m[2] or fallback_year}-{_MONTHS[m[1]]:02d}-00"
    m=re.fullmatch(r"(\d{1,2})\s+([a-z]+)\.?\s+((?:19|20)\d{2})",n)
    if m and m[2] in _MONTHS:
        from datetime import date
        try:return date(int(m[3]),_MONTHS[m[2]],int(m[1])).isoformat()
        except ValueError:return None
    return None

def _dated_visual(chart,question):
    years=statistics.requested_years(question)
    year=years[0] if len(years)==1 else None
    pts=chart["points"]
    dates=[_date_key(p["label"],year) for p in pts]
    if any(dates) and not all(dates):return None
    if not all(dates):return chart
    if len(set(dates))!=len(dates):return None
    ordered=sorted(zip(dates,pts),key=lambda item:item[0])
    chart=dict(chart,points=[p for _,p in ordered])
    if charts.BAR_REQUEST.search(question):return dict(chart,type="bar")
    # Ordered observations are allowed only where the date and the value are
    # both supported. Unobserved dates are never filled with zero.
    if charts.LINE_REQUEST.search(question) or statistics.COMPARISON.search(question):
        if not chart.get("missing_periods"):
            requested=set(statistics.requested_years(question))
            if all(re.fullmatch(r"(?:19|20)\d{2}",p["label"]) for p in pts):
                missing=sorted(requested-{p["label"] for p in pts})
                if missing:return dict(chart,type="bar",missing_periods=missing)
            return dict(chart,type="line")
    return dict(chart,type="bar")

def _answer_point(parts, sid, labels, value, units=(), year=None):
    for text,ids in parts:
        if sid not in ids:continue
        # Only exact source-linked numeric pairs, not arbitrary co-occurrence.
        if value in _pair(text,labels,units or ("cases","kasus","orang","people","%"),implicit_before=True):
            return True
        if year and year in labels and charts._year_value(text,year,value):return True
    return False

def _measure_group(unit):
    n=charts.norm(unit)
    return next((g for g in UNIT_GROUPS if n in g),(n,))

def _heading_group(unit):
    n=charts.norm(unit)
    direct=_measure_group(unit)
    if len(direct)>1:return direct
    matches=[g for g in UNIT_GROUPS if any(re.search(r"(?<!\w)"+re.escape(w)+r"(?!\w)",n) for w in g)]
    return matches[0] if len(matches)==1 else direct

def _table_blocks(excerpt):
    """Actual structured HTML/CSV/XLSX rows retained by the public reader."""
    result={}
    for line in str(excerpt).splitlines():
        m=re.match(r"^\[([^\]]{0,110}?)\s*[Rr]ow\s+(\d+)\]\s+(.+?)\s+::\s+(.+)$",line.strip())
        if not m:continue
        headers=[x.strip() for x in m[3].split("|")]
        cells=[x.strip() for x in m[4].split("|")]
        if len(headers)!=len(cells) or len(headers)<2:continue
        result.setdefault((m[1].strip(),tuple(headers)),[]).append(cells)
    return result

def _table_recovery(answer,sources,parts,question,language):
    """Derive chart points from one actual source column, even when the AI did
    not emit a table/chart proposal. The cited answer must confirm each point.
    """
    years=statistics.requested_years(question)
    fallback_year=years[0] if len(years)==1 else None
    results=[]
    for sid,row in sources.items():
        cited=" ".join(p for p,ids in parts if sid in ids)
        if not cited:continue
        for (table_id,headers),cells in _table_blocks(row["excerpt"]).items():
            for label_col,heading in enumerate(headers):
                if not re.search(r"\b(?:category|type|kategori|jenis|province|provinsi|wilayah|region|district|kabupaten|kota|country|negara|year|tahun|month|bulan|date|tanggal|tarikh|period|periode|quarter|triwulan|area|sex|gender|kelamin|jantina|item|indicator|indikator)\b",heading,re.I):continue
                for j,raw_unit in enumerate(headers):
                    if j==label_col or charts.LEGAL_UNIT.search(raw_unit) or _GENERIC_HEADS.fullmatch(raw_unit):continue
                    unit=charts.clean_field(raw_unit,60)
                    if not unit or _date_key(unit):continue
                    # The measured column must be relevant and described, not a
                    # row number, dimension, arbitrary identifier or legal date.
                    if not (charts.DATA_INTENT.search(unit) or _unit_matches(unit,cited) or statistics.metric(unit) or any(_unit_matches(g[0],unit) for g in UNIT_GROUPS)):continue
                    if re.search(r"\b(?:year|tahun|month|bulan|date|tanggal|tarikh|code|kode|rank|peringkat|stage|tahap|revision|revisi)\b",unit,re.I) and not charts.DATA_INTENT.search(unit):continue
                    requested_metric=statistics.metric(question);column_metric=statistics.metric(unit)
                    if requested_metric and column_metric and requested_metric!=column_metric:continue
                    header_context=" ".join(headers)+" "+str(row.get("title",""))
                    if not _requested_scope(question,header_context+" "+table_id+" "+" ".join(" ".join(r) for r in cells)):continue
                    observed={}
                    for r in cells:
                        label=charts.clean_field(r[label_col],48)
                        raw=r[j].strip().rstrip("%").strip()
                        if not label or _TOTAL.fullmatch(label) or re.search(r"[<>]",raw):continue
                        value=charts.number(raw)
                        if value is None or (charts.PCT.fullmatch(unit) and not 0<=value<=100):continue
                        if years:
                            row_years=set(statistics.years(" ".join(headers)+" "+r[label_col]+" "+str(row.get("title",""))))
                            if fallback_year and fallback_year not in row_years:continue
                            if fallback_year and row_years-set(years):continue
                            if len(years)>1 and not _date_key(label):continue
                            dy=_date_key(label)
                            if len(years)>1 and dy and dy[:4] not in years:continue
                        group=_heading_group(unit)
                        # Exact period/value or the source's (possibly translated)
                        # category plus identical value in the paragraph it owns.
                        aliases=_labels(label)
                        if not _answer_point(parts,sid,aliases,value,group,label if re.fullmatch(r"(?:19|20)\d{2}",label) else None):continue
                        key=charts.norm(label)
                        observed.setdefault(key,set()).add((label,value))
                    if not 2<=len(observed)<=MAX_PUBLIC_POINTS or any(len(v)!=1 for v in observed.values()):continue
                    points=[{"label":next(iter(v))[0],"value":next(iter(v))[1],"source_id":sid} for v in observed.values()]
                    if not any(p["value"] for p in points):continue
                    # National DPT and known annual metrics retain their stricter
                    # independent validators rather than this generic table path.
                    if all(re.fullmatch(r"(?:19|20)\d{2}",p["label"]) for p in points) and statistics.metric(question):
                        if not all(charts._metric_observation(row,p["label"],p["value"],statistics.metric(question),question) for p in points):continue
                    period=fallback_year or ""
                    title=charts.clean_field(str((answer.get("table") or {}).get("title") or ""),130) or unit
                    chart=_dated_visual({"type":"bar","title":title,"unit":unit,"period":period,"points":points,"language":language},question)
                    if chart:results.append(chart)
    return [max(results,key=lambda c:len(c["points"]))] if results else []

def _source_table_point(row, quote, label, unit, value):
    q=charts.norm(quote)
    for (table_id,headers),rows in _table_blocks(row["excerpt"]).items():
        if charts.norm(" | ".join(headers)) not in q:continue
        for cells in rows:
            if charts.norm(" | ".join(cells)) not in q:continue
            labels=[j for j,c in enumerate(cells) if charts.norm(c)==charts.norm(label)]
            for col,header in enumerate(headers):
                if col in labels or not labels:continue
                if _heading_group(header)!=_heading_group(unit):continue
                v=charts.number(cells[col].strip().rstrip("%").strip())
                if v==value:
                    # Scope columns (if present) must match across all rows.
                    context=tuple(charts.norm(cells[k]) for k,h in enumerate(headers)
                                  if k!=col and k not in labels and re.search(r"\b(?:unit|satuan|scope|wilayah|stage|tahap|definition|definisi|revision|revisi)\b",h,re.I))
                    return (table_id,headers,col,context)
    return None

def _native_proposals(answer,sources,parts,question,language,candidates):
    """Validate source-native chart labels/quotes separately from translations.

    A display label may be translated, but its number must occur beside the
    original label in the retrieved source AND beside the display label in
    the cited answer. No proposal can create or change a numeric observation.
    """
    years=statistics.requested_years(question)
    fallback_year=years[0] if len(years)==1 else None
    for candidate in (candidates if isinstance(candidates,list) else [])[:4]:
        if not isinstance(candidate,dict):continue
        pts=candidate.get("points")
        unit=charts.clean_field(candidate.get("unit"),60)
        title=charts.clean_field(candidate.get("title"),130)
        if not unit or not title or charts.LEGAL_UNIT.search(unit) or _GENERIC_HEADS.fullmatch(unit):continue
        if re.search(r"\b(?:confirmed violations?|proven fraud|actual violations?|pelanggaran terbukti|pelanggaran terkonfirmasi)\b",title,re.I):continue
        if not isinstance(pts,list) or not 2<=len(pts)<=MAX_PUBLIC_POINTS or not all(isinstance(p,dict) for p in pts):continue
        ids={p.get("source_id") for p in pts if isinstance(p.get("source_id"),str)}
        if len(ids)!=1:continue # never stitch different publication series
        sid=next(iter(ids));row=sources.get(sid)
        if not row:continue
        cited=" ".join(t for t,owners in parts if sid in owners)
        if not cited:continue
        excerpt=charts.norm(row["excerpt"]);out=[];locations=[];seen=set();original=set()
        source_units=set();table_keys=[]
        for p in pts:
            label=charts.clean_field(p.get("label"),48)
            native=charts.clean_field(p.get("source_label") or p.get("label"),80)
            native_unit=charts.clean_field(p.get("source_unit") or unit,60)
            quote=p.get("quote");value=p.get("value")
            if not label or not native or not native_unit or _TOTAL.fullmatch(label) or type(value) not in (int,float) or not math.isfinite(value) or abs(value)>1e15:break
            if charts.norm(label) in seen or charts.norm(native) in original:break
            if not isinstance(quote,str) or not 3<=len(quote)<=650:break
            q=charts.norm(quote);hits=[m.start() for m in re.finditer(re.escape(q),excerpt)]
            if not hits:break
            group=_heading_group(native_unit);display_group=_heading_group(unit)
            if group!=display_group:break # units may translate, never change measure
            a,b=set(_labels(label)),set(_labels(native))
            if (len(a)>1 or len(b)>1) and not a.intersection(b):break
            table_key=_source_table_point(row,quote,native,native_unit,value)
            table_keys.append(table_key)
            if not table_key and not _unit_matches(native_unit,quote):break
            if not table_key and value not in _pair(quote,_labels(native),group,implicit_before=True):
                # An annual/date label can have a short intervening measured phrase,
                # but still needs exact year and number in this quoted source span.
                if not re.fullmatch(r"(?:19|20)\d{2}",native) or not charts._year_value(quote,native,value):break
            if not _answer_point(parts,sid,_labels(label),value,display_group,label if re.fullmatch(r"(?:19|20)\d{2}",label) else None):break
            src_date=_date_key(native,fallback_year);disp_date=_date_key(label,fallback_year)
            if bool(src_date)!=bool(disp_date) or src_date!=disp_date:break
            source_units.add(group)
            locations.append((hits,len(q)));seen.add(charts.norm(label));original.add(charts.norm(native))
            out.append({"label":label,"value":value,"source_id":sid})
        if len(out)!=len(pts) or len(source_units)!=1 or not any(p["value"] for p in out):continue
        if charts.PCT.fullmatch(unit) and any(not 0<=p["value"]<=100 for p in out):continue
        # Keep a consistent reporting block, allowing one paragraph across
        # several sentences instead of requiring every quote in one sentence.
        windows=[]
        for start in locations[0][0]:
            closest=[min(hits,key=lambda h:abs(h-start)) for hits,_ in locations]
            lo=min(closest);hi=max(h+n for h,(_,n) in zip(closest,locations))
            if hi-lo<=2000:windows.append(excerpt[max(0,lo-220):hi])
        dated=all(_date_key(p["label"],fallback_year) for p in out)
        good=[b for b in windows if _requested_scope(question,b) and
              (not fallback_year or fallback_year in b) and
              (dated or not fallback_year or set(statistics.years(b))<={fallback_year})]
        if table_keys and all(k is not None and k==table_keys[0] for k in table_keys):
            shared=" ".join(table_keys[0][1])+" "+table_keys[0][0]+" "+str(row.get("title",""))
            if _requested_scope(question,shared) and (not fallback_year or fallback_year in shared):
                good.append(charts.norm(shared))
        if not good:continue
        if len(years)>1 and not dated:continue
        if dated and all(re.fullmatch(r"(?:19|20)\d{2}",p["label"]) for p in out) and statistics.metric(question):
            # Known annual measures must pass their preexisting strict checks.
            k=statistics.metric(question)
            scope=[charts._metric_observation(row,p["label"],p["value"],k,question) for p in out]
            if not all(scope):continue
        if not any(_unit_matches(u,cited) for u in _heading_group(unit)):continue
        typ="bar"
        # Explicit, complete percentages from a source-proven mutually
        # exclusive distribution can be rendered as a pie; otherwise bar.
        if charts.distribution_requested(question) and len(out)<=12 and all(p["value"]>=0 for p in out):
            exclusive=[b for b in good if re.search(r"\b(?:mutually exclusive|saling eksklusif|saling lepas|kategori tidak bertindih)\b",b,re.I)]
            total=sum(p["value"] for p in out)
            if exclusive and charts.PCT.fullmatch(unit) and abs(total-100)<=.05:typ="doughnut"
            elif exclusive:
                group=_heading_group(unit)
                pattern=r"\b(?:total|jumlah keseluruhan|jumlah total)\s*[:=]?\s*("+COUNT+r")\s*(?:"+"|".join(re.escape(u) for u in group)+r")"
                totals={charts.number(m[1]) for b in exclusive for m in re.finditer(pattern,b,re.I)}
                if totals=={total}:typ="doughnut"
        chart={"type":typ,"title":title,"unit":unit,"period":fallback_year or "","points":out,"language":language}
        formatted=_dated_visual(chart,question)
        if formatted:return [formatted]
    return []


def preferred_classification(answer, rows, question, language):
    if charts.NO_CHART.search(question or "") or re.search(r"\b(?:hypothetical|fictional|hipotetis|simulasi|rekaan)\b",question,re.I):return []
    sources={r["id"]:r for r in rows if _official(r)}
    parts=charts.segments(answer,sources)
    return _violation_chart(answer,sources,parts,question,language) or _dispute_applications(answer,sources,parts,question,language)
