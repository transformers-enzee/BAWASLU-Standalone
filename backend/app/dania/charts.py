"""Optional, evidence-gated charts for DANIA only. No retrieval or model calls."""
import math
import re
from datetime import date

CHART_SCHEMA = {"type":"array","items":{"type":"object","additionalProperties":False,
    "required":["type","title","unit","period","points"],"properties":{
        "type":{"type":"string","enum":["bar","line","doughnut"]},
        "title":{"type":"string"},"unit":{"type":"string"},"period":{"type":"string"},
        "points":{"type":"array","items":{"type":"object","additionalProperties":False,
            "required":["label","value","source_id","quote"],"properties":{
                "label":{"type":"string"},"value":{"type":"number"},"source_id":{"type":"string"},"quote":{"type":"string"}}}}}}}
GUIDANCE = (
    " When a statistical answer contains comparable, explicitly explained quantitative evidence, optionally supply one or two charts. "
    "Each chart must have a descriptive title, a common measurement unit and the actual reporting period (empty if not stated). "
    "For each point provide the label, literal numeric value, one already cited eligible source ID, and an exact short quote from that source containing the label and value. "
    "Explain the figures, key findings, scope, limitations and comparisons in the cited body before the chart; include the values and labels in the body or a cited table. "
    "Never chart legal article numbers, dates without measured values, durations of unrelated legal procedures, invented numbers, forecasts, qualitative rankings or unsupported calculations. "
    "Choose a horizontal bar for categories/comparisons, line only for ordered dated measurements, doughnut only for a documented complete mutually exclusive percentage distribution. "
    "For SmartRadar summarize the saved aggregate counts with their correct units, explicitly distinguishing source groups/assessments from unique posts, sentiment polls and confirmed violations; the server builds aggregate charts from the cited monitoring summary. If server-supplied chart_metrics are relevant to requested trends, explain their measured date counts (explicit date: value), coverage and limitations; only observed periods, not zero-filled missing dates.  "
    "If data or context is insufficient, if it is not comparable, or if the user requests no chart, return an empty charts array. Do not separate PDF and WWW explanations. ")
NO_CHART = re.compile(r"\b(?:no charts?|without (?:a )?(?:charts?|graphs?|visuals?)|do not (?:make|show|generate) (?:a )?(?:charts?|graphs?)|(?:tanpa|jangan (?:buat|tampilkan|paparkan))\s+(?:grafik|graf|carta|diagram|chart))\b",re.I)
DATA_INTENT = re.compile(r"\b(?:statistics?|statistik|data|dataset|survey|survei|trend[s]?|tren|perbandingan|comparison|compare|bandingkan|distribution|distribusi|sentiment|sentimen|percentage|percent|persen(?:tase)?|peratus|jumlah|total|counts?|angka|mentions?|percakapan|posts?|records?|rekod|pemilih|voters?|votes?|suara|population|populasi|penduduk|turnout|partisipasi|growth|pertumbuhan|rates?|kadar|cases?|kasus|kes|figures?)\b",re.I)
CITE = re.compile(r"\[\[([A-Z0-9:_-]{3,80})\]\]")
NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)*(?!\w)")
LABEL_ALIASES = (("positive","positif"),("negative","negatif"),("neutral","netral","neutral"),("mixed","campuran"))
PCT = re.compile(r"^(?:%|percent(?:age)?|persen(?:tase)?|peratus)$",re.I)
LEGAL_UNIT = re.compile(r"\b(?:article|pasal|ayat|regulation|peraturan|perbawaslu|law number|nomor|nombor|section|clause|paragraph|bab|undang-undang|deadline|tenggat|tempoh|hours?|jam|working days?|hari kerja)\b",re.I)
PALETTE=("#802536","#B65A68","#365C71","#64748B","#9C755F","#75618C","#4A7864","#9A853D","#485A74","#C07D60","#7D6173","#536B6E")


def norm(s):
    return " ".join(str(s or "").replace("**","").replace("__","").split()).casefold()


def number(s):
    """Exact literal, including unambiguous grouped/decimal separators."""
    try:
        raw=str(s).strip()
        if "," in raw and "." in raw:
            sep="," if raw.rfind(",")>raw.rfind(".") else "."
            raw=raw.replace("." if sep=="," else ",","").replace(sep,".")
        elif "," in raw or "." in raw:
            sep="," if "," in raw else "."
            pieces=raw.split(sep)
            if len(pieces)>1 and all(len(x)==3 for x in pieces[1:]):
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


def _chart(candidate,parts,srcs,body):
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
    if norm(unit) not in context and not (PCT.fullmatch(unit) and "%" in context):return None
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
        if norm(unit) not in norm(source["excerpt"]) and not (PCT.fullmatch(unit) and "%" in source["excerpt"]):return None
        if not any(sid in ids and supported_pair(p,label,value) for p,ids in parts):return None
        out.append({"label":label,"value":value,"source_id":sid});seen.add(norm(label))
    if not any(p["value"]!=0 for p in out):return None
    if PCT.fullmatch(unit) and any(abs(p["value"])>100 for p in out):return None
    dated=[bool(chrono(p["label"])) for p in out]
    if any(dated) and not all(dated):return None
    # Do not compare figures across distinct sources with an unstated common
    # reporting period. A genuinely dated line series is the exception.
    owners={p["source_id"] for p in out}
    if period and not all(norm(period) in norm(srcs[sid]["excerpt"]) for sid in owners):period=""
    if len(owners)>1 and not (typ=="line" and all(chrono(p["label"]) for p in out)):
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


def build(answer,rows,question,language="English",candidates=None,private_parts=None):
    """Fail closed: no chart if the actual answer and cited data cannot be matched."""
    if NO_CHART.search(question or "") or re.search(r"\b(?:hypothetical|fictional|simulasi|andaikan|hipotetis|rekaan)\b",question or "",re.I):return []
    sources={s["id"]:s for s in rows if isinstance(s,dict) and eligible(s)}
    parts=private_parts if private_parts is not None else segments(answer,sources)
    body=" ".join(p for p,_ in parts)
    if len(body.strip())<40 or not DATA_INTENT.search(str(question)+" "+body):return []
    charts=_radar(parts,sources,language,question)
    proposals=(candidates if isinstance(candidates,list) else [])[:4]
    if not proposals:proposals=_table_candidate(answer,sources)
    for candidate in proposals:
        chart=_chart(candidate,parts,sources,body)
        if chart:charts.append(chart)
        if len(charts)>=2:break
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
