"""Evidence-first, bounded fresh public-news search for DANIA Web Only.

No old conversation sources or institutional mandate pages are treated as
recent news. Every news source must be independently READ and dated.
"""
from datetime import date,timedelta,datetime,timezone
import os,re,secrets
from . import web,research_budget as budget

NEWS=re.compile(r"\b(?:news|headlines?|breaking|berita|kabar|new developments?|recent developments?|latest developments?|new incidents?|recent incidents?|perkembangan terbaru|peristiwa terbaru)\b",re.I)
UPDATE=re.compile(r"\b(?:updates?|developments?|perkembangan|kejadian|insiden)\b",re.I)
NEW=re.compile(r"\b(?:recent|latest|new|newest|today|this week|this month|terbaru|terkini|baru|hari ini|minggu ini|bulan ini)\b",re.I)
ELECTION=re.compile(r"\b(?:bawaslu|pemilu|pilkada)\b",re.I)

def applies(cfg,attached,use_tools):
    """Route *news roundups* only; keep document, discourse and charts intact."""
    q=str(cfg.get("question") or "")
    if (not use_tools or attached or cfg.get("mode")!="GENERAL_RESEARCH"
            or cfg.get("source_mode")!="WEB_ONLY"
            or cfg.get("reference_turn_id")):
        return False
    # "Latest development in AI" is ordinary general research, while
    # "recent news about Bawaslu" is a date-sensitive news roundup.
    news_word=re.search(r"\b(?:news|headlines?|breaking|berita|kabar)\b",q,re.I)
    election_event=(ELECTION.search(q) and
                    re.search(r"\b(?:recent|latest|new|terbaru|terkini)\s+"
                              r"(?:developments?|updates?|incidents?|cases?|"
                              r"perkembangan|kasus|kejadian)\b",q,re.I))
    if not news_word and not election_event:
        return False
    from . import public_discourse,sentiment,statistics
    # A request about the frequency of themes in news is NOT a news brief.
    # Preserve source-local quantitative and public-discourse contracts.
    if (public_discourse.requested(q) or sentiment.requested(q)
            or statistics.requested(q)):
        return False
    return True

def window(q,as_of):
    try:today=date.fromisoformat(str(as_of)[:10])
    except (ValueError,TypeError):today=datetime.now(timezone.utc).date()
    m=re.search(r"\b(?:last|past)\s+(\d{1,2})\s+days?\b",q or "",re.I)
    n=min(90,max(1,int(m[1]))) if m else (1 if re.search(r"\b(?:today|hari ini)\b",q or "",re.I)
                                 else 7 if re.search(r"\b(?:this week|minggu ini)\b",q or "",re.I) else 30)
    return today-timedelta(days=n-1),today

def eligible(row,q,as_of):
    if not isinstance(row,dict) or row.get("read_status")!="READ" or not row.get("excerpt") or row.get("duplicate_of"):
        return False
    try:published=date.fromisoformat(str(row.get("published_at") or "")[:10])
    except ValueError:return False
    lo,hi=window(q,as_of)
    if not lo<=published<=hi:return False
    if ELECTION.search(q):
        text=" ".join((str(row.get("title") or ""),str(row.get("excerpt") or "")[:2600],
                       str(row.get("url") or "")))
        if not ELECTION.search(text):return False
    return True

def research(q,key,model,base,as_of):
    now=datetime.now(timezone.utc).isoformat()
    lo,hi=window(q,as_of)
    result={"status":"NO_RECENT_DATED_SOURCES","sources":[],"attempts":[],"as_of":now,
            "dimensions":[],"coverage":[],"read_count":0,
            "freshness_window":{"from":lo.isoformat(),"to":hi.isoformat()}}
    if not web.safe_for_public(q):return {**result,"status":"PUBLIC_QUERY_BLOCKED"}
    if not key:return {**result,"status":"SEARCH_NOT_CONFIGURED"}
    if os.getenv("BAWASLU_ASSISTANT_WEB_SEARCH","true").lower() in ("off","false","no","0"):
        return {**result,"status":"SEARCH_DISABLED"}
    month=hi.strftime("%Y-%m")
    if ELECTION.search(q):
        queries=[
            ("official Bawaslu news",f"site:bawaslu.go.id Bawaslu pengawasan pemilu pilkada temuan kasus putusan berita terbaru {month}"),
            ("Bawaslu dated developments",f"Bawaslu pemilu pilkada pengawasan laporan penanganan pelanggaran terbaru {month}"),
            ("independent attributed reporting",f"Bawaslu pemilu pilkada kasus berita terkini ANTARA liputan Indonesia {month}")]
    else:
        topic=q[:240]
        queries=[("dated primary reporting",f"{topic} official original announcements {month} latest"),
                 ("attributed reporting",f"{topic} news events reporting {month}")]
    search_model=(os.getenv("OPENAI_WEB_SEARCH_MODEL") or model).strip()
    def discover(item):
        label,query=item
        return label,web.scoped_discover(query,key,search_model,base,as_of,True,
                                        web.international_sources_requested(q))
    with budget.limit(35):
        results=budget.ordered(queries,discover,
            lambda item:(item[0],{"status":"TIMEOUT","rows":[]}),22,"recent news search")
        buckets=[];failed=0
        for name,payload in results:
            status=str(payload.get("status") or "UNKNOWN")
            if status in ("TIMEOUT","NETWORK_ERROR","INVALID_PROVIDER_RESPONSE",
                          "WEB_SEARCH_NOT_EXECUTED","SEARCH_ERROR") or status.startswith("PROVIDER_HTTP_"):
                failed+=1
            rows=payload.get("rows") or []
            buckets.append((name,rows))
            result["attempts"].append({"phase":"fresh news discovery","dimension":name,
                         "status":status,"discovered":len(rows)})
        candidates=web._select_candidates(buckets,set(),10)
        pages=web._read_batch(candidates)
    accepted=0;readable=0;token=secrets.token_hex(3).upper()
    for i,row in enumerate(pages,1):
        row["id"]=f"WEB-{token}-{i}"
        row.setdefault("duplicate_of","")
        row["basis"]="LIVE_PUBLIC_LOOKUP"
        row["consulted_at"]=now
        row["reliability"]=("PUBLIC_OFFICIAL_READ_NOT_ADJUDICATED"
                             if row.get("type")=="PUBLIC_OFFICIAL"
                             else "PUBLIC_REPORT_READ_NOT_VERIFIED")
        if row.get("read_status")=="READ":readable+=1
        if eligible(row,q,as_of):
            accepted+=1
        else:
            if row.get("read_status")=="READ":row["read_status"]="OUT_OF_NEWS_WINDOW"
            row["excerpt"]=""
            row["reason"]="No verified, relevant publication date in requested news period"
    result.update({"sources":pages,"read_count":accepted,"budget":{"read_pages":len(pages),"dated_news":accepted},
                   "status":"READ_SOURCES_AVAILABLE" if accepted else
                       "RECENT_SEARCH_UNAVAILABLE" if failed==len(queries) and not readable else
                       "NO_RECENT_DATED_SOURCES" if readable else "NO_RECENT_READABLE_NEWS"})
    return result

def fallback(result,language):
    lo=(result.get("freshness_window") or {}).get("from","requested period")
    hi=(result.get("freshness_window") or {}).get("to","today")
    status=result.get("status")
    if status in ("SEARCH_DISABLED","SEARCH_NOT_CONFIGURED","PUBLIC_QUERY_BLOCKED"):
        en="Live public-news research was not available for this request. I cannot verify new developments without a fresh search."
        id_="Pencarian berita publik langsung tidak tersedia untuk permintaan ini. Perkembangan terbaru belum dapat diverifikasi."
    elif status=="RECENT_SEARCH_UNAVAILABLE":
        en=f"The fresh-news search for {lo} to {hi} did not complete. I cannot verify additional news from this attempt; that does not mean no developments occurred."
        id_=f"Pencarian berita terbaru dari {lo} hingga {hi} tidak berhasil diselesaikan. Hal ini bukan berarti tidak ada perkembangan baru."
    else:
        en=f"I searched for news from {lo} to {hi}, but could not read and verify a relevant report dated within that period. This does not establish that no new developments occurred."
        id_=f"Saya menelusuri berita dari {lo} hingga {hi}, tetapi belum dapat membaca dan memverifikasi laporan relevan bertanggal dalam periode tersebut. Ini bukan berarti tidak ada perkembangan."
    msg=id_ if language=="Indonesian" else en
    return {"title":"","body":msg,"draft":"","table":{"title":"","columns":[],"rows":[]},
            "source_ids":[],"open_questions":[],"follow_up_suggestions":[],"charts":[]}

def finalize(answer,result,cfg,status):
    from . import engine
    q=cfg.get("question","");as_of=cfg.get("today","")
    allowed={row["id"]:row for row in result.get("sources",[])
             if row.get("id") and eligible(row,q,as_of)}
    cited=[s for s in dict.fromkeys(engine.SOURCE_TAG.findall(str(answer.get("body") or "")))
           if s in allowed]
    if cited:return answer,status
    language=engine.general_response_language(cfg)
    if not allowed:return fallback(result,language),"PARTIAL"
    intro=("Dated sources retrieved for review; individual allegations and outcomes still require assessment:"
           if language!="Indonesian" else "Sumber bertanggal untuk ditinjau; dugaan dan hasil kasus tetap memerlukan penilaian:")
    lines=[]
    for sid,row in list(allowed.items())[:4]:
        title=re.sub(r"[\[\]<>]","",str(row.get("title") or "Public report"))[:155]
        lines.append(f"- **{title}** ({row['published_at']}) [[{sid}]]")
    return {**fallback(result,language),"body":intro+"\n\n"+"\n".join(lines),
            "source_ids":list(allowed)[:4]},"PARTIAL"
