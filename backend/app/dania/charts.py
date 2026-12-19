"""Optional, evidence-gated charts for DANIA only. No retrieval or model calls."""
import math
import re
from datetime import date
from . import statistics

CHART_SCHEMA = {"type":"array","items":{"type":"object","additionalProperties":False,
    "required":["type","title","unit","period","points"],"properties":{
        "type":{"type":"string","enum":["bar","line","doughnut"]},
        "title":{"type":"string"},"unit":{"type":"string"},"period":{"type":"string"},
        "points":{"type":"array","items":{"type":"object","additionalProperties":False,
            "required":["label","value","source_id","quote"],"properties":{
                "label":{"type":"string"},"value":{"type":"number"},"source_id":{"type":"string"},"quote":{"type":"string"}}}}}}}
GUIDANCE = (
    " Automatically supply one or two charts whenever the question/context benefits from visualization and comparable measured evidence is available. First decide whether the visualization adds value; do not chart a qualitative question merely because the sources contain incidental numbers. "
    "Each chart must have a descriptive title, a common measurement unit and the actual reporting period (empty if not stated). "
    "For each point provide the label, literal numeric value, one already cited eligible source ID, and an exact short quote from that source containing the label and value. "
    "Explain the figures, key findings, scope, limitations and comparisons in the cited body before the chart; include the values and labels in the body or a cited table. "
    "Never chart legal article numbers, dates without measured values, durations of unrelated legal procedures, invented numbers, forecasts, qualitative rankings or unsupported calculations. "
    "Choose a horizontal bar for categories/comparisons, line only for ordered dated measurements, doughnut only for a documented complete mutually exclusive percentage distribution. "
    "For SmartRadar summarize the saved aggregate counts with their correct units, explicitly distinguishing source groups/assessments from unique posts, sentiment polls and confirmed violations; the server builds aggregate charts from the cited monitoring summary. If server-supplied chart_metrics are relevant to requested trends, explain their measured date counts (explicit date: value), coverage and limitations; only observed periods, not zero-filled missing dates.  "
    "Search and compare the same measure, geography, reporting population, denominator, stage and revision across periods. Distinguish DPT from turnout, domestic-only counts, supplementary registers and provisional lists. For numerical comparisons calculate the change and percentage change from the actual cited figures where meaningful; explain why it matters without unsupported causal claims. If one requested period is unavailable, explain that once, leave it unplotted (never zero or interpolated), and chart remaining comparable verified observations when at least two remain. Cite each numeric table row even when its source is also cited in the prose. Use a bar for incomplete/non-contiguous periods rather than implying continuous observations. "
    "If data or context is insufficient, if it is not comparable, or if the user requests no chart, return an empty charts array. Do not separate PDF and WWW explanations. ")
NO_CHART = re.compile(r"\b(?:no charts?|without (?:a )?(?:charts?|graphs?|visuals?)|do not (?:make|show|generate) (?:a )?(?:charts?|graphs?)|(?:tanpa|jangan (?:buat|tampilkan|paparkan))\s+(?:grafik|graf|carta|diagram|chart))\b",re.I)
DATA_INTENT = re.compile(r"\b(?:statistics?|statistik|data|dataset|survey|survei|trend[s]?|tren|perbandingan|comparison|compare|bandingkan|distribution|distribusi|sentiment|sentimen|percentage|percent|persen(?:tase)?|peratus|jumlah|total|counts?|angka|mentions?|percakapan|posts?|records?|rekod|pemilih|voters?|votes?|suara|population|populasi|penduduk|turnout|partisipasi|growth|pertumbuhan|rates?|kadar|cases?|kasus|kes|figures?)\b",re.I)
CITE = re.compile(r"\[\[([A-Z0-9:_-]{3,80})\]\]")
NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)*(?!\w)")
LABEL_ALIASES = (("positive","positif"),("negative","negatif"),("neutral","netral","neutral"),("mixed","campuran"))
PCT = re.compile(r"^(?:%|percent(?:age)?|persen(?:tase)?|peratus)$",re.I)
LEGAL_UNIT = re.compile(r"\b(?:article|pasal|ayat|regulation|peraturan|perbawaslu|law number|nomor|nombor|section|clause|paragraph|bab|undang-undang|deadline|tenggat|tempoh|hours?|jam|working days?|hari kerja)\b",re.I)
PALETTE=("#802536","#B65A68","#365C71","#64748B","#9C755F","#75618C","#4A7864","#9A853D","#485A74","#C07D60","#7D6173","#536B6E")


# Presentation intent only; neither grants access nor changes evidence validation.
BAR_REQUEST=re.compile(r"\b(?:bar\s+(?:chart|graph)|column chart|diagram batang|grafik batang|carta bar|graf bar)\b",re.I)
LINE_REQUEST=re.compile(r"\b(?:line\s+(?:chart|graph)|grafik garis|diagram garis|carta garis|graf garis|time series|timeline|trends?|tren)\b",re.I)
PIE_REQUEST=re.compile(r"\b(?:pie\s+chart|doughnut|donut chart|diagram lingkaran|carta pai)\b",re.I)
VISUAL_REQUEST=re.compile(r"\b(?:charts?|graphs?|visuali[sz]ation|visuali[sz]e|grafik|graf|carta|diagram|timeline)\b",re.I)
TABLE_REQUEST=re.compile(r"\b(?:in (?:a )?table|as (?:a )?table|show (?:a |the )?table|include (?:a |the )?table|table format|dalam (?:bentuk )?(?:tabel|jadual)|tampilkan tabel|buat tabel)\b",re.I)
NO_TABLE=re.compile(r"\b(?:no tables?|without (?:a )?table|not (?:a )?table|tanpa (?:tabel|jadual)|jangan (?:buat|tampilkan) tabel)\b",re.I)
def visual_requested(question):
    return bool(VISUAL_REQUEST.search(question or "") and not NO_CHART.search(question or ""))
def distribution_requested(question):
    """Presentation preference only; recovery still validates a complete,
    mutually exclusive distribution and its denominator/source."""
    if NO_CHART.search(question or "") or BAR_REQUEST.search(question or ""):return False
    return bool(PIE_REQUEST.search(question or "") or (statistics.general_intent_enabled() and re.search(
        r"\b(?:percentage distribution|percent distribution|percentage breakdown|proportion of|share of|distribution by percentage|distribusi persentase|proporsi|pecahan peratusan|bahagian daripada)\b",question or "",re.I)))
def table_requested(question):
    return bool(TABLE_REQUEST.search(question or "") and not NO_TABLE.search(question or ""))
def prefer_type(visual,question):
    """Honor explicit vertical bars; never force invented temporal order/shares."""
    if NO_CHART.search(question or ""):return []
    if BAR_REQUEST.search(question or ""):
        return [dict(c,type="bar") if c["type"] in ("line","doughnut") else c for c in visual]
    if LINE_REQUEST.search(question or ""):
        return [dict(c,type="line",points=sorted(c["points"],key=lambda p:chrono(p["label"])))
                if c["type"]=="bar" and not c.get("missing_periods") and all(chrono(p["label"]) for p in c["points"]) else c for c in visual]
    # A pie chart must be approved by the existing distribution validator.
    # Summing percentages alone does not prove mutually exclusive categories.
    return visual

def norm(s):
    return " ".join(str(s or "").replace("**","").replace("__","").split()).casefold()


def number(s):
    """Exact literal, including unambiguous grouped/decimal separators."""
    try:
        raw=str(s).strip()
        if "," in raw and "." in raw:
            sep="," if raw.rfind(",")>raw.rfind(".") else "."
            group="." if sep=="," else ","
            left,right=raw.rsplit(sep,1)
            if not right.isdigit() or not re.fullmatch(r"[-+]?\d{1,3}(?:"+re.escape(group)+r"\d{3})+",left):return None
            raw=left.replace(group,"")+"."+right
        elif "," in raw or "." in raw:
            sep="," if "," in raw else "."
            pieces=raw.split(sep)
            if len(pieces)>1 and all(len(x)==3 for x in pieces[1:]):
                if not re.fullmatch(r"[-+]?\d{1,3}",pieces[0]):return None
                raw="".join(pieces)
            elif len(pieces)==2:
                raw=raw.replace(",",".")
            else:return None
        value=float(raw)
        return value if math.isfinite(value) and abs(value)<=1e15 else None
    except (TypeError,ValueError):return None


def aliases(label):
    n=norm(label)
    return next((g for g in LABEL_ALIASES if n in g),(n,))


def supported_pair(text,label,value):
    """Associate a literal value with its label; reject loose number matching."""
    text=norm(text)
    for alias in aliases(label):
        if not alias:continue
        for m in re.finditer(r"(?<!\w)"+re.escape(alias)+r"(?!\w)",text):
            after=text[m.end():m.end()+70]
            # First numeric value after the label, without crossing into another
            # clause, row, citation or independent category.
            after=re.split(r"[;|\[\]\n]|,(?!\s*\d)",after,1)[0]
            n=NUM.search(after)
            if n and n.start()<=48 and number(n.group())==value:return True
            before=text[max(0,m.start()-60):m.start()]
            # Support '48 positive' / '48 posts classified as positive'. Do not
            # cross category punctuation (e.g. positive:48, negative:229).
            n=re.search(r"("+NUM.pattern+r")\s*%?\s*(?:[a-zÀ-ÿ]+\s+){0,4}$",before)
            if n and number(n.group(1))==value:return True
    return False


def segments(answer,sources):
    """Only visible explanation/table rows and their actual citation owners."""
    body=str(answer.get("body") or "")
    # Do not treat example code or numbers in fenced code as research data.
    body=re.sub(r"```[\s\S]*?```","",body)
    def ids(text):
        out=set(CITE.findall(text))
        for i,s in sources.items():
            if ("#dania-source-"+i+")" in text or any(u and u in text for u in [s.get("url"),s.get("resolved_url")])):out.add(i)
        return out
    parts=[]
    for p in re.split(r"\n\s*\n",body):
        found=ids(p)
        if found:parts.append((re.sub(r"\[[^\]]+\]\((?:https?://|#dania-source-)[^)]+\)|https?://[^\s]+","",CITE.sub("",p)),found))
    table=answer.get("table") or {}
    title=str(table.get("title") or "")
    for row in table.get("rows") or []:
        if not isinstance(row,list):continue
        text=" | ".join(str(x) for x in row)
        found=ids(text)|ids(title)
        if found:parts.append((CITE.sub("",text).replace("|"," ")+" "+CITE.sub("",title)+" "+" ".join(str(c) for c in table.get("columns") or []),found))
    return parts


def eligible(s):
    return s.get("id") and s.get("read_status") in ("READ","SAVED_SNAPSHOT") and not s.get("duplicate_of") and s.get("excerpt")


def clean_field(s,size):
    if not isinstance(s,str):return ""
    s=" ".join(s.split())
    return s if 0<len(s)<=size and not re.search(r"[<>\[\]`]",s) else ""


def chrono(label):
    # Exact annual or ISO date/month measurements only, never categorical order.
    if re.fullmatch(r"(?:19|20)\d{2}",label):return label+"-00-00"
    if re.fullmatch(r"(?:19|20)\d{2}-\d{2}(?:-\d{2})?",label):
        try:return date.fromisoformat(label+("-01" if len(label)==7 else "")).isoformat()
        except ValueError:return None
    return None


def _chart(candidate,parts,srcs,body,question="",unit_matches=None):
    if not isinstance(candidate,dict):return None
    title=clean_field(candidate.get("title"),130);unit=clean_field(candidate.get("unit"),60)
    period=clean_field(candidate.get("period"),100)
    typ=candidate.get("type")
    pts=candidate.get("points")
    if typ not in ("bar","line","doughnut") or not title or not unit or LEGAL_UNIT.search(unit) or not isinstance(pts,list) or not 2<=len(pts)<=12:return None
    # The unit and period must have been stated in the visible explanation,
    # or in the cited material. The chart is an additional reference, not a
    # source of new factual prose.
    # A descriptive title must not assert a new legal or causal finding.
    if re.search(r"\b(?:confirmed violations?|proven fraud|actual violations?|pelanggaran terbukti|pelanggaran terkonfirmasi|pelanggaran disahkan)\b",title,re.I):return None
    context=norm(body)
    matches_unit=unit_matches or (lambda u,t: norm(u) in norm(t) or bool(PCT.fullmatch(u) and "%" in t))
    if not matches_unit(unit,context):return None
    if period and norm(period) not in context:period=""
    if not any(w in context for w in re.findall(r"[\w-]{4,}",norm(title))):return None
    out=[];seen=set()
    for point in pts:
        if not isinstance(point,dict):return None
        label=clean_field(point.get("label"),48);value=point.get("value");sid=point.get("source_id")
        quote=point.get("quote")
        if not label or norm(label) in seen or type(value) not in (int,float) or abs(value)>1e15 or not math.isfinite(value):return None
        source=srcs.get(sid) if isinstance(sid,str) else None
        if not source or str(source.get("type","")).startswith("SAVED_") and source.get("type")!="SAVED_LEGAL":return None
        if not isinstance(quote,str) or not 3<=len(quote)<=650 or norm(quote) not in norm(source["excerpt"]) or not supported_pair(quote,label,value):return None
        if not matches_unit(unit,source["excerpt"]):return None
        if not any(sid in ids and supported_pair(p,label,value) for p,ids in parts):return None
        out.append({"label":label,"value":value,"source_id":sid});seen.add(norm(label))
    if not any(p["value"]!=0 for p in out):return None
    if PCT.fullmatch(unit) and any(abs(p["value"])>100 for p in out):return None
    dated=[bool(chrono(p["label"])) for p in out]
    if any(dated) and not all(dated):return None
    # Do not compare figures across distinct sources with an unstated common
    # reporting period. A genuinely dated line series is the exception.
    owners={p["source_id"] for p in out}
    annual=all(re.fullmatch(r"(?:19|20)\d{2}",p["label"]) for p in out)
    if annual and len(owners)>1:
        key=statistics.metric(unit) or statistics.metric(title) or statistics.metric(question)
        scopes=[_metric_observation(srcs[p["source_id"]],p["label"],p["value"],key,question) for p in out]
        if not all(scopes) or (key!="dpt" and not set.intersection(*(set(x) for x in scopes))):return None
    if period and not all(norm(period) in norm(srcs[sid]["excerpt"]) for sid in owners):period=""
    if len(owners)>1 and not annual and not (typ=="line" and all(chrono(p["label"]) for p in out)):
        if not period or any(norm(period) not in norm(srcs[sid]["excerpt"]) for sid in owners):return None
    # Avoid inventing a temporal sequence or a part-to-whole comparison.
    if typ=="line":
        times=[chrono(p["label"]) for p in out]
        if not all(times) or times!=sorted(times) or len(set(times))!=len(times):typ="bar"
    if typ=="doughnut" and (not PCT.fullmatch(unit) or any(p["value"]<0 for p in out) or abs(sum(p["value"] for p in out)-100)>.05 or not re.search(r"mutually exclusive|complete distribution|total\s*[:=]?\s*100\s*%|jumlah\s*[:=]?\s*100\s*%",context,re.I)):
        typ="bar"
    return {"type":typ,"title":title,"unit":unit,"period":period,"points":out}


def _radar(parts,srcs,language,question):
    """Counts come only from deterministic SmartRadar summaries, not prose estimates."""
    labels={"English":("Recorded sentiment","Matched source groups","Recorded topics","Preliminary flagged issue labels"),
            "Indonesian":("Sentimen tercatat","Kelompok sumber yang cocok","Topik tercatat","Label isu indikatif"),
            "Malay":("Sentimen direkodkan","Kumpulan sumber sepadan","Topik direkodkan","Label isu awal")}.get(language,("Recorded sentiment","Matched source groups","Recorded topics","Preliminary flagged issue labels"))
    translated={"POSITIVE":("Positive","Positif","Positif"),"NEGATIVE":("Negative","Negatif","Negatif"),"NEUTRAL":("Neutral","Netral","Neutral")}
    lang={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    out=[]
    for sid,s in srcs.items():
        if s.get("type")!="SAVED_RADAR_SUMMARY":continue
        excerpt=s["excerpt"]
        # Multiple captures / label overlap are possible. Always use bars.
        metrics=s.get("chart_metrics") or {}
        if re.search(r"\b(?:trends?|tren|time series|over time|daily|monthly|yearly|harian|bulanan|tahunan|periode|period)\b",question+" "+ " ".join(p for p,_ in parts),re.I):
            points=[{"label":p["label"],"value":p["value"],"source_id":sid}
                for p in metrics.get("publication_counts",[]) if isinstance(p,dict) and isinstance(p.get("label"),str)
                and type(p.get("value")) is int and p["value"]>0 and chrono(p["label"])
                and any(sid in ids and supported_pair(text,p["label"],p["value"]) for text,ids in parts)]
            if 2<=len(points)<=12:
                title=("Publication-date trend","Tren tanggal publikasi","Trend tarikh penerbitan")[lang]
                out.append({"type":"line","title":title,"unit":labels[1],"period":points[0]["label"]+" – "+points[-1]["label"],
                            "points":points,"monitoring":True,"monitoring_time":True})
        patterns=[(r"Recorded sentiment distribution \(matched source groups, not public-opinion polling\): ([^.]+)",labels[0]),
                  (r"Recurring saved topics: ([^.]+)",labels[2]),
                  (r"Flagged issue labels: ([^.]+)",labels[3])]
        for pattern,title in patterns:
            match=re.search(pattern,excerpt)
            if not match:continue
            points=[]
            for item in match[1].split(", "):
                pair=re.fullmatch(r"(.{1,48}): (\d+)",item.strip())
                if not pair:continue
                label=translated.get(pair[1].upper(),(pair[1],)*3)[lang]
                val=int(pair[2])
                if any(sid in ids and supported_pair(p,label,val) for p,ids in parts):
                    points.append({"label":label,"value":val,"source_id":sid})
            if 2<=len(points)<=12 and any(p["value"] for p in points):
                # Explicitly chart only the supported labels, not a full population.
                period_match=re.search(r"Publication dates: (\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2})",excerpt)
                out.append({"type":"bar","title":title,"unit":labels[1],"period":period_match[1].replace(" to "," – ") if period_match else "",
                            "points":points,"monitoring":True})
            if len(out)>=2:return out
    return out


def _fallback(parts,srcs,language):
    """Conservative deterministic fallback for explicit, cited label:value lists.

    Covers private document finding lists and numeric tables without another model
    call; never generates a chart from legal numbering or an unlabelled count.
    """
    # Only literal, common measurement units on every point. Require a real
    # statistical label: explicit colon or table row with a known unit.
    units=r"%|percent|persen|peratus|posts?|mentions?|records?|cases?|voters?|votes?|pemilih|suara|kasus|rekod|sebutan|unggahan|postingan|catatan"
    pattern=re.compile(r"(?:(?<=^)|(?<=[\n;,:.!?]))\s*(?:[-*•]\s*)?([^:\n;,.!?]{1,48}):\s*([-+]?\d+(?:[.,]\d+)*)\s*("+units+r")(?!\w)",re.I)
    groups={}
    cited_parts=list(parts)
    cited_parts.extend((s["excerpt"],{sid}) for sid,s in srcs.items() if any(sid in ids for _,ids in parts))
    for p,ids in cited_parts:
        p=p.replace("**","")
        for m in pattern.finditer(p):
            label=clean_field(m[1],48);value=number(m[2]);unit=m[3].lower()
            if not label or value is None or LEGAL_UNIT.search(label):continue
            # A prose introduction is not a category. When it ends with a
            # proper name, the trailing proper name is the candidate label.
            if len(label.split())>4:
                proper=re.search(r"(?:[A-Z][\w-]*(?:\s+[A-Z][\w-]*){0,3}|(?:19|20)\d{2})$",label)
                if not proper:continue
                label=proper[0]
            if PCT.fullmatch(unit):
                unit="%"
                if abs(value)>100:continue
            for sid in sorted(ids):
                source=srcs.get(sid)
                if not source or str(source.get("type","")).startswith("SAVED_") and source.get("type")!="SAVED_LEGAL":continue
                excerpt=source.get("excerpt","")
                if not supported_pair(excerpt,label,value) or not any(sid in owners and supported_pair(text,label,value) for text,owners in parts):continue
                # Unit needs to be in this evidence, not only the answer.
                if unit=="%":
                    if "%" not in excerpt and not re.search(r"\b(?:percent|persen|peratus)\b",excerpt,re.I):continue
                elif norm(unit) not in norm(excerpt):continue
                rows=groups.setdefault((sid,unit,"dated" if chrono(label) else "category"),{})
                if label in rows and (rows[label] is None or rows[label]["value"]!=value):rows[label]=None
                elif label not in rows:rows[label]={"label":label,"value":value,"source_id":sid}
                break
    out=[]
    for (sid,unit,family),rows in groups.items():
        if any(x is None for x in rows.values()) or not 2<=len(rows)<=12 or not any(x["value"] for x in rows.values()):continue
        points=list(rows.values())
        title={"English":"Reported values","Indonesian":"Angka yang dilaporkan","Malay":"Angka yang dilaporkan"}.get(language,"Reported values")
        times=[chrono(p["label"]) for p in points]
        typ="line" if family=="dated" and all(times) else "bar"
        if typ=="line":points.sort(key=lambda p:chrono(p["label"]))
        # Show a single stated year only when it is shared by the source and
        # written explanation, and not itself a plotted time category.
        body_years=set(re.findall(r"\b(?:19|20)\d{2}\b"," ".join(text for text,owners in parts if sid in owners)))
        source_years=set(re.findall(r"\b(?:19|20)\d{2}\b",srcs[sid]["excerpt"]))
        period=next(iter(body_years)) if family!="dated" and len(body_years)==1 and body_years==source_years else ""
        out.append({"type":typ,"title":title,"unit":unit,"period":period,"points":points})
        if len(out)>=2:break
    return out



def _annual_label(text):
    raw=norm(text)
    found=statistics.years(raw)
    if len(found)!=1:return None
    # Restrict to a reporting-year label rather than a category with a year.
    return found[0] if re.fullmatch(r"(?:(?:pemilu|pilkada|pemilihan|election|tahun|year)\s+)?(?:19|20)\d{2}",raw) else None


def _year_value(text,year,value):
    """Find literal numbers near the correct year, allowing value-before-year.

    Delimit clauses so a different year's number cannot validate a point.
    """
    raw=norm(text)
    for hit in NUM.finditer(raw):
        if number(hit[0])!=value or hit[0]==year:continue
        lo=max(0,hit.start()-110);hi=min(len(raw),hit.end()+75)
        near=raw[lo:hi]
        # Prefer an explicit value-before-year construction ("204 ... pada
        # Pemilu 2024", "204 voters in 2024") over a previous year's label
        # separated by 'to/menjadi'.
        following=raw[hit.end():hit.end()+70]
        direct=re.match(r"\s*(?:%|[a-zÀ-ÿ]+\s+){0,3}(?:pada|in|for|untuk|bagi|tahun|year)\s+(?:(?:pemilu|pemilihan|election|tahun|year)\s+)?((?:19|20)\d{2})\b",following,re.I)
        if direct:
            if direct[1]==year:return True
            continue
        pos=hit.start()-lo
        date_hits=list(statistics.YEAR.finditer(near))
        if not date_hits:continue
        # The nearest named reporting year must be the requested one.
        def distance(y):return min(abs(y.end()-pos),abs(y.start()-(pos+len(hit[0]))))
        ordered=sorted(date_hits,key=distance)
        if ordered[0][0]==year and (len(ordered)==1 or distance(ordered[0])<distance(ordered[1])):return True
    return False


def _dpt_recap_total(source,year):
    """Read only a reconciled KPU national presidential recap's DPT block."""
    from urllib.parse import urlsplit
    try:host=(urlsplit(source.get("resolved_url") or source.get("url") or "").hostname or "").lower()
    except ValueError:return None
    if not (host=="kpu.go.id" or host.endswith(".kpu.go.id")) or source.get("type")!="PUBLIC_OFFICIAL" or source.get("read_status")!="READ":return None
    for page in re.split(r'(?m)^\[Page \d+\]\s*$',str(source.get("excerpt") or "")):
        if not re.search(r'\b(?:pemilu|pemilihan umum) presiden dan wakil presiden tahun\s+'+re.escape(year)+r'\b',page,re.I):continue
        if not re.search(r'luar negeri.*jumlah akhir.*dalam negeri',page,re.I|re.S):continue
        match=re.search(r'jumlah pemilih terdaftar dalam daftar pemilih tetap\s*\(DPT\)(.{0,1800})',page,re.I|re.S)
        if not match:continue
        groups={}
        for line in match[1].splitlines():
            row=re.search(r'(?:^\s*|\s{2,})(LK|PR|JML)\s+(.*)',line,re.I)
            if not row:continue
            vals=[number(n[0]) for n in NUM.finditer(row[2])]
            if len(vals)>=3 and all(v is not None and v==int(v) for v in vals[-3:]):
                overseas,total,domestic=vals[-3:]
                if overseas+domestic==total:groups[row[1].upper()]=(overseas,total,domestic)
            if len(groups)==3:break
        if set(groups)=={"LK","PR","JML"} and all(a+b==c for a,b,c in zip(groups["LK"],groups["PR"],groups["JML"])):
            total=groups["JML"][1]
            if 1_000_000<=total<=1_000_000_000:return total
    return None


def _metric_observation(source,year,value,key,question):
    """Validate a year/value against literal source evidence and metric scope.

    For DPT, only the published aggregate national register is eligible for
    a cross-publisher annual comparison, not DPTb or component counts. Other
    metrics require an explicit literal metric and compatible context.
    """
    if not key or key not in statistics.METRICS:return None
    if key=='dpt' and _dpt_recap_total(source,year)==value:return 'national-dpt'
    raw=norm(source.get("excerpt"));pattern=statistics.METRICS[key]
    # The statistical reader preserves literal column headers alongside each
    # row. Use the exact column index, not the nearest unrelated cell.
    for line in str(source.get("excerpt") or "").splitlines():
        if " :: " not in line:continue
        headers,cells=line.split(" :: ",1)
        headers=re.sub(r"^\[[^\]]+\]\s*","",headers).split("|")
        cells=cells.split("|")
        if len(headers)!=len(cells) or len(headers)<2:continue
        date_cols=[i for i,h in enumerate(headers) if re.search(r"\b(?:year|tahun|periode|period|pemilu|election)\b",h,re.I)]
        if not any(cells[i].strip()==year for i in date_cols):continue
        for i,h in enumerate(headers):
            if not pattern.search(h) or number(cells[i].strip().rstrip("%"))!=value or not statistics.comparable_scope(h,key):continue
            if key=='dpt':
                if re.search(r"\b(?:dalam negeri|luar negeri|domestic|overseas|male|female|provinsi|kabupaten|kota)\b",h,re.I):continue
                if not re.search(r"\b(?:nasional|national|nationwide|seluruh indonesia)\b",h,re.I):continue
                if value<=0 or value!=int(value):continue
                return 'national-dpt'
            context=norm(" ".join([str(source.get("title") or ""),line]))
            words={w for w in re.findall(r"[a-zÀ-ÿ]{4,}",norm(question)) if w not in _SCOPE_STOP and not pattern.fullmatch(w)}
            scope=tuple(sorted(w for w in words if re.search(r"\b"+re.escape(w)+r"\b",context)))
            if scope:return scope

    for n in NUM.finditer(raw):
        if number(n[0])!=value or n[0]==year:continue
        # Closest metric phrase before a number or immediately after it; do
        # not use an unrelated occurrence farther away in a long article.
        before=raw[max(0,n.start()-170):n.start()]
        after=raw[n.end():n.end()+75]
        matches=list(pattern.finditer(before));m=matches[-1] if matches else None
        following=pattern.search(after)
        # Never accept a subsequent category's metric through a separator.
        if m:
            between=before[m.end():]
            if len(between)>115 or re.search(r"[;.!?](?:\s|$)",between) or NUM.search(between) and any(not statistics.YEAR.fullmatch(x[0]) for x in NUM.finditer(between)):
                m=None
        if not m and (not following or following.start()>36 or re.search(r"[;.!?]",after[:following.start()])):continue
        local=(before[max(0,m.start()-35):] if m else before[-42:])+n[0]+after[:(following.end() if not m else 18)]
        if not statistics.comparable_scope(local,key):continue
        if key in ("turnout","inflation","unemployment") and not re.match(r"\s*(?:%|percent|persen|peratus)",after,re.I):continue
        if key=='dpt':
            # Exclude any explicitly named component or preliminary register
            # before the value; 'total ... consists of domestic and overseas'
            # after the value is a valid national aggregate.
            if re.search(r"\b(?:dalam negeri|luar negeri|domestic|overseas|foreign|abroad|laki-laki|perempuan|male|female|provinsi|kabupaten|kota)\b",before[m.end():] if m else before[-42:]):continue
            full=raw[max(0,n.start()-260):n.end()+330]
            national=bool(re.search(r"\b(?:tingkat nasional|nasional|national|nationwide|seluruh indonesia|across indonesia)\b",full)) or bool(re.search(r"\b(?:dalam negeri|domestic)\b",full) and re.search(r"\b(?:luar negeri|overseas|abroad)\b",full) and re.search(r"\b(?:jumlah|total|sebanyak|register)\b",local))
            if not national:continue
            # Nearby component values are never a national DPT observation.
            if value<1 or value!=int(value):continue
        # Year must be linked to this measurement, not a publication date.
        short=raw[max(0,n.start()-135):n.end()+75]
        if not _year_value(short,year,value):
            # Support a metric sentence preceded by a contextual election
            # year, e.g. an official report with the year in the introduction.
            preceding=raw[max(0,n.start()-550):n.start()]
            prior=list(statistics.YEAR.finditer(preceding))
            subsequent=statistics.YEAR.search(after)
            if not prior or prior[-1][0]!=year or subsequent and subsequent[0]!=year:continue
            if re.search(r"\b(?:published|publication|diterbitkan|diundangkan|publication date)\b",preceding[max(0,prior[-1].start()-25):prior[-1].end()+10]):continue
        if key=='dpt':return 'national-dpt'
        # For generic cross-source series, require a shared substantive
        # scope term from the question (not just a unit or a calendar year).
        context=raw[max(0,n.start()-350):n.end()+170]
        words={w for w in re.findall(r"[a-zÀ-ÿ]{4,}",norm(question)) if w not in _SCOPE_STOP and not pattern.fullmatch(w)}
        scope=tuple(sorted(w for w in words if re.search(r"\b"+re.escape(w)+r"\b",context)))
        if scope:return scope
    return None


_SCOPE_STOP=set("what which when how where compare comparison comparing data statistics statistical trend trends year years between across from with about show chart graph total number reported official figure figures count counts increase growth rate rates average percent percentage changes change tingkat jumlah tahun antara bandingkan perbandingan statistik angka data pemilu tersebut untuk dalam dari dengan bagaimana apakah berapa mengenai grafik carta perubahan perkembangan meningkat pertumbuhan berdasarkan jumlah yang pada hingga nilai peratus persen tahunan laporan sumber resmi rasmi".split())


def _annual_table(answer,parts,sources,question):
    """Build an annual series from visible cited numeric table rows.

    Missing cells are not observations. Cross-source values must be verified
    against the same metric and compatible scope, not just a nearby digit.
    """
    table=answer.get("table") or {};cols=table.get("columns") or [];rows=table.get("rows") or []
    if len(cols)<2 or not 2<=len(rows)<=24:return []
    body=str(answer.get("body") or "")
    if len(body.strip())<40 or not statistics.COMPARISON.search(question+" "+body):return []
    years=[_annual_label(CITE.sub("",str(r[0]))) if isinstance(r,list) and r else None for r in rows]
    if not all(years) or len(set(years))!=len(years):return []
    for col in range(1,len(cols)):
        unit=clean_field(cols[col],60);title=clean_field(CITE.sub("",str(table.get("title") or "")),130) or unit
        key=statistics.metric(unit) or statistics.metric(title) or statistics.metric(question)
        if re.search(r"\b(?:change|difference|growth|perubahan|selisih|pertumbuhan|kenaikan|penurunan)\b",unit,re.I):continue
        if not key or not unit or LEGAL_UNIT.search(unit) or not DATA_INTENT.search(unit+" "+title+" "+question):continue
        # A change/percentage/turnout column cannot inherit a DPT-count metric.
        if key=='dpt' and re.search(r"%|persen|percentage|turnout|partisipasi|perubahan|change|growth|selisih",unit,re.I):continue
        points=[];scopes=[]
        for row,year in zip(rows,years):
            if len(row)<=col:continue
            raw=CITE.sub("",str(row[col])).replace("**","").strip()
            match=re.fullmatch(r"([-+]?\d+(?:[.,]\d+)*)(?:\s*%)?",raw)
            value=number(match[1]) if match else None
            if value is None:continue
            if key=='dpt' and (value<=0 or value!=int(value)):continue
            explicit=set(CITE.findall(" ".join(str(x) for x in row)+" "+str(table.get("title") or "")))
            # Row citation is preferred. For an uncited row, use only a
            # citation attached to prose that explicitly states this year/value.
            owners=explicit or set().union(*(ids for text,ids in parts if _year_value(text,year,value)))
            candidates=[]
            for sid in sorted(owners):
                src=sources.get(sid)
                if not src or not str(src.get("type","")).startswith("PUBLIC_"):continue
                if key=="dpt" and src.get("type")!="PUBLIC_OFFICIAL":continue
                scope=_metric_observation(src,year,value,key,question)
                if scope:candidates.append((0 if src.get("type")=="PUBLIC_OFFICIAL" else 1,sid,scope))
            if not candidates:continue
            _,sid,scope=min(candidates,key=lambda x:(x[0],x[1]));scopes.append(scope)
            points.append({"label":year,"value":value,"source_id":sid})
        if not 2<=len(points)<=12 or not any(p["value"] for p in points):continue
        if key!='dpt' and len({p["source_id"] for p in points})>1:
            # Generic cross-source comparisons require a common substantive
            # scope term, as well as the same measured metric.
            if not set.intersection(*(set(x) for x in scopes)):continue
        points.sort(key=lambda p:p["label"])
        requested=set(statistics.requested_years(question))|set(years)
        missing=sorted(requested-{p["label"] for p in points})
        # Independent election rounds/observed years are discrete. A bar does
        # not imply an observed trajectory between the available periods.
        typ="bar" if key=="dpt" or missing or len(points)==2 or any(int(b["label"])-int(a["label"])!=1 for a,b in zip(points,points[1:])) else "line"
        return [{"type":typ,"title":title,"unit":unit,"period":"","points":points,"missing_periods":missing,"annual_series":True}]
    return []



def _annual_prose(answer,parts,sources,question,language):
    key=statistics.metric(question)
    if not key or not statistics.COMPARISON.search(question+" "+str(answer.get("body") or "")):return []
    targets=statistics.requested_years(question) or statistics.years(str(answer.get("body") or ""))
    if not 2<=len(targets)<=12:return []
    names={"dpt":("Registered voters (DPT)","Jumlah pemilih terdaftar (DPT)","Jumlah pengundi berdaftar (DPT)"),
           "population":("Population","Jumlah penduduk","Jumlah penduduk"),
           "cases":("Reported cases","Jumlah kasus yang dilaporkan","Jumlah kes yang dilaporkan"),
           "turnout":("Voter turnout (%)","Partisipasi pemilih (%)","Kadar penyertaan (%)"),
           "inflation":("Inflation (%)","Inflasi (%)","Inflasi (%)"),
           "unemployment":("Unemployment rate (%)","Tingkat pengangguran (%)","Kadar pengangguran (%)")}
    if key not in names:return []
    lang={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    unit=names[key][lang];rows=[]
    source_values={};checked={}
    for year in targets:
        observed={}
        for text,ids in parts:
            if year not in text:continue
            # Only numeric literals actually discussed in the cited answer.
            for n in list(NUM.finditer(text))[:80]:
                value=number(n[0])
                if value is None or n[0]==year or statistics.YEAR.fullmatch(n[0]) or not _year_value(text,year,value):continue
                if key in ("turnout","inflation","unemployment") and not re.match(r"\s*(?:%|percent|persen|peratus)",text[n.end():],re.I):continue
                for sid in sorted(ids):
                    src=sources.get(sid)
                    if not src or not str(src.get("type","")).startswith("PUBLIC_"):continue
                    if sid not in source_values:source_values[sid]={number(m[0]) for m in NUM.finditer(str(src.get("excerpt") or ""))}
                    if value not in source_values[sid]:continue
                    cache_key=(sid,year,value)
                    if cache_key not in checked:checked[cache_key]=_metric_observation(src,year,value,key,question)
                    if checked[cache_key]:observed.setdefault(value,set()).add(sid)
        if len(observed)==1:
            value,owners=next(iter(observed.items()))
            rows.append([year,str(int(value)) if value==int(value) else str(value)," ".join("[["+sid+"]]" for sid in sorted(owners))])
        else:rows.append([year,"",""])
    return _annual_table({**answer,"table":{"title":unit,"columns":["Year",unit,"Source"],"rows":rows}},parts,sources,question)


def explain_annual(answer,visual,language):
    """Add a deterministic measured change only when not already explained.

    The source IDs are exactly the plotted endpoints; no causal claim or
    interpolation. Keep the main answer ahead of the visualization.
    """
    for chart in visual:
        if not chart.get("annual_series"):continue
        pts=chart["points"];first,last=pts[0],pts[-1]
        delta=last["value"]-first["value"]
        body=str(answer.get("body") or "")
        if any(number(n[0]) is not None and abs(number(n[0]))==abs(delta) for n in NUM.finditer(body)) and statistics.COMPARISON.search(body):continue
        is_rate="%" in chart["unit"] or statistics.metric(chart["unit"]) in ("turnout","inflation","unemployment")
        def fmt(value):
            shown=f"{value:,.2f}".rstrip("0").rstrip(".") if value!=int(value) else f"{int(value):,}"
            return shown.translate(str.maketrans(",.",".,")) if language=="Indonesian" else shown
        change=fmt(abs(delta));sign="+" if delta>0 else "−" if delta<0 else ""
        suffix={"English":" percentage points","Indonesian":" poin persentase","Malay":" mata peratusan"}.get(language," percentage points") if is_rate else ""
        pct=(" ("+sign+fmt(abs(delta/first["value"]*100))+"%)") if not is_rate and first["value"] and delta else ""
        template={"English":"**Measured change ({a}–{b}):** {sign}{change}{suffix}{pct}, calculated from the cited published observations.",
                  "Indonesian":"**Perubahan terukur ({a}–{b}):** {sign}{change}{suffix}{pct}, dihitung dari angka publikasi yang dirujuk.",
                  "Malay":"**Perubahan terukur ({a}–{b}):** {sign}{change}{suffix}{pct}, dikira daripada angka penerbitan yang dirujuk."}.get(language,"**Measured change ({a}–{b}):** {sign}{change}{suffix}{pct}.")
        refs=" ".join("[["+sid+"]]" for sid in dict.fromkeys([first["source_id"],last["source_id"]]))
        answer["body"]=body+"\n\n"+template.format(a=first["label"],b=last["label"],sign=sign,change=change,suffix=suffix,pct=pct)+" "+refs
        break


def _table_candidate(answer,sources):
    table=answer.get("table") or {};cols=table.get("columns") or [];rows=table.get("rows") or []
    if len(cols)<2 or not 2<=len(rows)<=12:return []
    for column in range(1,len(cols)):
        unit=clean_field(cols[column],60)
        if not unit or LEGAL_UNIT.search(unit) or not DATA_INTENT.search(unit):continue
        points=[]
        for row in rows:
            if not isinstance(row,list) or len(row)<=column:break
            label=clean_field(CITE.sub("",str(row[0])),48)
            raw=CITE.sub("",str(row[column])).strip()
            match=re.fullmatch(r"([-+]?\d+(?:[.,]\d+)*)(?:\s*%)?",raw)
            value=number(match[1]) if match else None
            if not label or value is None:break
            ids=set(CITE.findall(" ".join(str(x) for x in row)+" "+str(table.get("title") or "")))
            for sid in sorted(ids):
                source=sources.get(sid)
                if not source:continue
                excerpt=source["excerpt"]
                # Locate a narrow contiguous evidence span; never invent a quote.
                for hit in re.finditer(re.escape(label),excerpt,re.I):
                    quote=excerpt[max(0,hit.start()-64):hit.end()+70].strip()
                    if supported_pair(quote,label,value):
                        points.append({"label":label,"value":value,"source_id":sid,"quote":quote})
                        break
                else:continue
                break
            else:break
        if len(points)==len(rows):
            title=clean_field(table.get("title"),130) or unit
            return [{"type":"line" if all(chrono(x["label"]) for x in points) else "bar","title":title,"unit":unit,"period":"","points":points}]
    return []


def official_column_chart(answer,rows,question,language):
    """Recover a chart from an actual official table column, not loose nearby
    numbers. This is used only in ordinary Web-only statistical answers.
    """
    if NO_CHART.search(question) or not statistics.requested(question) or re.search(r"\b(?:hypothetical|fictional|hipotetis|simulasi|rekaan)\b",question,re.I):return []
    table=answer.get("table") or {};cols=table.get("columns") or [];entries=table.get("rows") or []
    if len(cols)<2 or not 2<=len(entries)<=12:return []
    sources={s["id"]:s for s in rows if eligible(s) and s.get("type")=="PUBLIC_OFFICIAL" and s.get("read_status")=="READ" and str(s.get("url") or "").startswith("https://")}
    for j in range(1,len(cols)):
        unit=clean_field(cols[j],60)
        if not unit or LEGAL_UNIT.search(unit) or not DATA_INTENT.search(unit) or norm(unit) in ("value","values","figure","figures","number","numbers","data","nilai","angka","jumlah","total","bilangan"):continue
        wanted=[]
        for row in entries:
            if len(row)<=j:break
            label=clean_field(CITE.sub("",str(row[0])),48)
            raw=CITE.sub("",str(row[j])).strip().rstrip("%").strip()
            v=number(raw)
            ids=set(CITE.findall(" ".join(map(str,row))+" "+str(table.get("title") or "")))
            if not label or v is None or not ids:break
            wanted.append((label,v,ids))
        if len(wanted)!=len(entries) or len({norm(x[0]) for x in wanted})!=len(wanted):continue
        for sid,source in sources.items():
            if not all(sid in ids for _,_,ids in wanted):continue
            groups={}
            for line in str(source["excerpt"]).splitlines():
                if " :: " not in line:continue
                h,r=line.split(" :: ",1)
                location=re.match(r"^\[Table (\d+) row \d+\]\s*",h)
                if not location:continue # only distinct HTML tables with actual headers
                h=h[location.end():]
                headers=[norm(x) for x in h.split("|")];cells=[x.strip() for x in r.split("|")]
                if len(headers)!=len(cells) or len(headers)<2:continue
                # Require the identical source measurement heading and category
                # heading, not a generic value column or mixed metrics.
                if norm(cols[0])!=headers[0] or norm(unit) not in headers[1:]:continue
                column=headers.index(norm(unit))
                context=tuple(norm(cells[k]) for k in range(1,len(headers)) if k!=column and re.search(r"\b(?:unit|satuan|period|periode|scope|wilayah|year|tahun|stage|tahap|definition|definisi)\b",headers[k]))
                key=(location[1],tuple(headers),context)
                value=number(cells[column].strip().rstrip("%"))
                if value is not None:groups.setdefault(key,{}).setdefault(norm(cells[0]),set()).add(value)
            for group,found in groups.items():
                if not all(found.get(norm(label))=={value} for label,value,_ in wanted):continue
                required=statistics.requested_years(question)
                if required and not all(y in statistics.YEAR.findall(" ".join([*group[1],*group[2],*found])) for y in required):continue
                points=[{"label":label,"value":value,"source_id":sid} for label,value,_ in wanted]
                title=clean_field(str(table.get("title") or ""),130) or unit
                if re.search(r"\b(?:confirmed violations?|proven fraud|actual violations?|pelanggaran terbukti|pelanggaran terkonfirmasi|pelanggaran disahkan)\b",title,re.I):continue
                if not any(p["value"]!=0 for p in points):continue
                if all(chrono(p["label"]) for p in points):
                    points.sort(key=lambda p:chrono(p["label"]));typ="line"
                    # Unobserved requested years stay missing; avoid implied continuation.
                    missing=sorted(set(statistics.requested_years(question))-{p["label"] for p in points})
                    if missing:typ="bar"
                else:typ="bar";missing=[]
                return [{"type":typ,"title":title,"unit":unit,"period":"","points":points,"language":language,"missing_periods":missing}]
    return []


def build(answer,rows,question,language="English",candidates=None,private_parts=None):
    """Fail closed: no chart if the actual answer and cited data cannot be matched."""
    if NO_CHART.search(question or "") or re.search(r"\b(?:hypothetical|fictional|simulasi|andaikan|hipotetis|rekaan)\b",question or "",re.I):return []
    sources={s["id"]:s for s in rows if isinstance(s,dict) and eligible(s)}
    if private_parts is None and len(CITE.sub("",str(answer.get("body") or "")).strip())<35:return []
    parts=private_parts if private_parts is not None else segments(answer,sources)
    body=" ".join(p for p,_ in parts)
    if len(body.strip())<40 or not (DATA_INTENT.search(str(question)+" "+body) or (statistics.evidence_comparison(question) and statistics.implicit_requested(question))):return []
    # Do not produce a visual from incidental numbers in a procedure or
    # qualitative explanation. Actual quantitative questions, comparisons and
    # explicit chart requests remain eligible (including cited follow-ups).
    if not statistics.requested(question) and not statistics.COMPARISON.search(question or "") and not re.search(r"\b(?:sentimen|sentiment|statistik|statistics|trends?|tren|distribution|distribusi)\b",body,re.I):return []
    if statistics.LEGAL.search(question or "") and not statistics.requested(question):return []
    charts=_radar(parts,sources,language,question)
    proposals=(candidates if isinstance(candidates,list) else [])[:4]
    annual=_annual_table(answer,parts,sources,question)
    if not annual and private_parts is None:annual=_annual_prose(answer,parts,sources,question,language)
    if annual:charts.extend(annual)
    # When a candidate fails, fall back to a separately verified table.
    # Never discard supported table rows because a model proposal was invalid.
    if not proposals:proposals=_table_candidate(answer,sources)
    for candidate in ([] if annual else proposals):
        chart=_chart(candidate,parts,sources,body,question)
        if chart:charts.append(chart)
        if len(charts)>=2:break
    if not charts:
        for candidate in _table_candidate(answer,sources):
            chart=_chart(candidate,parts,sources,body,question)
            if chart:charts.append(chart)
    if not charts:charts=_fallback(parts,sources,language)
    seen=set();result=[]
    for chart in charts:
        key=tuple(sorted((p["source_id"],norm(p["label"]),p["value"]) for p in chart["points"]))
        if key not in seen:seen.add(key);result.append(dict(chart,language=language))
        if len(result)>=2:break
    return result


def private(result,question):
    """Document findings have source-specific, already verified excerpts."""
    if result.get("owner_private_draft"):return []
    sources=[dict(s,read_status="READ" if s.get("group")=="WEB" else "SAVED_SNAPSHOT",
                  type="PUBLIC_REPORT" if s.get("group")=="WEB" else "SAVED_LEGAL")
             for s in result.get("sources",[]) if s.get("group") in ("WEB","DOCUMENTS")]
    # Use only final presented findings, never omitted or draft-only claims.
    findings=result.get("presentation_findings",result.get("findings",[]))
    parts=[(str(f.get("text") or ""),{e.get("id") for e in f.get("evidence",[])}) for f in findings]
    return build({},sources,question,result.get("response_language") or "English",private_parts=parts)


def dpt_observations(rows,targets,question):
    """Collect all verified values, including conflicts, for each year."""
    sources=[s for s in rows[:40] if eligible(s) and s.get('type')=='PUBLIC_OFFICIAL']
    found={}
    for year in sorted(targets):
        matches={}
        for s in sources:
            excerpt=str(s.get('excerpt') or '')[:18000]
            if year not in excerpt:continue
            # DPT observations are whole counts. Validate the actual metric and
            # national scope, not merely a number printed beside a year.
            values=set()
            recap=_dpt_recap_total(s,year)
            if recap is not None:values.add(recap)
            for m in statistics.METRICS['dpt'].finditer(excerpt):
                for hit in NUM.finditer(excerpt[max(0,m.start()-45):m.end()+150]):
                    val=number(hit[0])
                    if val is not None and val>=1 and val==int(val) and not statistics.YEAR.fullmatch(hit[0]):values.add(val)
                if len(values)>40:break
            for val in sorted(values)[:40]:
                if _metric_observation(s,year,val,'dpt',question):matches.setdefault(val,[]).append(s['id'])
        if matches:found[year]=matches
    return found


def recover_national_dpt(rows,question,language):
    """Conservative degraded-mode answer for a failed national DPT synthesis.

    Not a new general answer generator. Match only literal, unambiguous official
    national DPT observations; incompatible, unread or conflicting years stay
    missing. Never infer a local population, a causal explanation or a vote total.
    """
    targets=statistics.years(question)
    if statistics.metric(question)!='dpt' or not 2<=len(targets)<=5 or not statistics.COMPARISON.search(question):return None
    if statistics.LEGAL.search(question) or re.search(r"\b(?:provinsi|province|kabupaten|kota|district|daerah|region|local|candidate|calon|perempuan|laki-laki|male|female|domestic|overseas|dalam negeri|luar negeri)\b",question,re.I):return None
    if not re.search(r"\b(?:pemilu|election|kpu|indonesia|nasional|national)\b",question,re.I):return None
    lang={"English":0,"Indonesian":1,"Malay":2}.get(language,0)
    labels=("National registered voters (DPT)","Jumlah pemilih terdaftar nasional (DPT)","Jumlah pengundi berdaftar nasional (DPT)")
    intro=("The following national DPT figures are supported by the official publications retrieved.","Angka DPT nasional berikut didukung oleh publikasi resmi yang berhasil dibaca.","Angka DPT nasional berikut disokong oleh penerbitan rasmi yang berjaya dibaca.")
    limitation=("This comparison uses only the verified official register figures, not voter turnout or ballots cast. The 2014 presidential register may differ from the legislative election register.","Perbandingan ini hanya mencakup angka DPT resmi yang terverifikasi, bukan partisipasi atau surat suara. DPT Pilpres 2014 dapat berbeda dari DPT pemilu legislatif.","Perbandingan ini terhad kepada angka DPT rasmi yang disahkan, bukan kadar penyertaan atau kertas undi. Daftar Pilpres 2014 mungkin berbeza daripada daftar pilihan raya legislatif.")
    unavailable=("Not verified","Belum terverifikasi","Belum disahkan")
    found=dpt_observations(rows,targets,question)
    output=[];lines=[];ids=[]
    for year in sorted(targets):
        matches=found.get(year,{})
        if len(matches)!=1:
            output.append([year,unavailable[lang],""]);continue
        value,owners=next(iter(matches.items()));sid=owners[0];ids.append(sid)
        shown=f'{int(value):,}'.replace(',','.') if lang==1 else f'{int(value):,}'
        cite='[['+sid+']]';lines.append(f'{year}: **{shown}** {cite}')
        output.append([year,shown,cite])
    if not ids:return None
    missing=[row[0] for row in output if not row[2]]
    note=("Unverified or conflicting periods: ","Periode yang belum terverifikasi atau datanya bertentangan: ","Tempoh yang belum disahkan atau mempunyai data bercanggah: ")
    body=intro[lang]+'\n\n'+ '\n\n'.join(lines)+(('\n\n'+note[lang]+', '.join(missing)+'.') if missing else '')+'\n\n'+limitation[lang]
    # Written trend remains available even when the user opts out of charts.
    verified=[(row[0],number(row[1]),row[2]) for row in output if row[2]]
    if len(verified)>=2:
        first,last=verified[0],verified[-1]
        delta=last[1]-first[1]
        sign='+' if delta>0 else '−' if delta<0 else ''
        change=f'{abs(int(delta)):,}'
        pct=f'{abs(delta/first[1]*100):.2f}'
        if lang==1:change=change.replace(',','.');pct=pct.replace('.',',')
        trend=("**Measured change ({a}–{b}):** {sign}{d} voters ({sign}{p}%).", "**Perubahan terukur ({a}–{b}):** {sign}{d} pemilih ({sign}{p}%).", "**Perubahan terukur ({a}–{b}):** {sign}{d} pengundi ({sign}{p}%).")[lang]
        body+='\n\n'+trend.format(a=first[0],b=last[0],sign=sign,d=change,p=pct)+' '+first[2]+' '+last[2]
    return {'title':labels[lang],'body':body,'draft':'','table':{'title':labels[lang],'columns':[("Year","Tahun","Tahun")[lang],labels[lang],("Source","Sumber","Sumber")[lang]],'rows':output},'source_ids':list(dict.fromkeys(ids)),'open_questions':[],'follow_up_suggestions':[]}
