"""DANIA public sentiment collection. Reuses the configured WWW provider and
pinned HTTPS reader, without changing general research or private capture paths.

The search provider supplies URL leads only. No provider snippets, model
summaries, published survey totals, or inaccessible content become records.
"""
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import logging
import json
import os
import re
import secrets
import httpx
from app.unified_ai.web import read_page, safe_url, official
from . import research_budget as budget, web

LOG=logging.getLogger(__name__)
MAX_PAGES=18
MAX_BLOCKS=48
# Public Indonesia-focused discussion communities on international platforms
# are allowed only when the returned URL and final URL identify that community.
# No login, private social API, access challenge, or restricted content bypass.
PUBLIC_COMMUNITIES={"reddit.com":re.compile(r"^/r/(?:indonesia|indonesian|indonesia_news)(?:/|$)",re.I)}
# Only individual publicly accessible social permalinks. No feeds, logins,
# private accounts, unofficial APIs or authentication bypass.
SOCIAL_PERMALINKS={
    "x.com":re.compile(r"^/[^/]+/status/\d+(?:/|$)",re.I),
    "twitter.com":re.compile(r"^/[^/]+/status/\d+(?:/|$)",re.I),
    "instagram.com":re.compile(r"^/(?:p|reel)/[A-Za-z0-9_-]+(?:/|$)",re.I),
    "tiktok.com":re.compile(r"^/@[^/]+/video/\d+(?:/|$)",re.I),
    "facebook.com":re.compile(r"^/[^/]+/(?:posts|videos)/[^/]+(?:/|$)",re.I),
}

def public_social(url):
    p=urlsplit(url);host=(p.hostname or "").lower().removeprefix("www.")
    return host in SOCIAL_PERMALINKS and bool(SOCIAL_PERMALINKS[host].search(p.path))

def local_social_evidence(row):
    # Global platforms require positive jurisdiction evidence upon reading,
    # not just an Indonesian search query. No page snippets are accepted.
    text=" ".join([str(row.get("title","")),str(row.get("sentiment_article_text",""))]+[str(r.get("text","")) for r in row.get("sentiment_records",[]) if isinstance(r,dict)])
    return bool(row.get("sentiment_records") and (re.search(r"\b(?:Indonesia|Bawaslu|KPU|Pemilu|Pilkada|politik uang|pemungutan suara|TPS)\b",text,re.I)))

SKIP={"script","style","svg","noscript","nav","footer","form","template","iframe","button","aside"}
VOID={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
TYPE=re.compile(r"(?:^|[/#])(?:Comment|DiscussionForumPosting|SocialMediaPosting|BlogPosting)$",re.I)
DIRECT_MARKER=re.compile(r"^(?:comment|comment-item|comment-body|comment-content|post-item|forum-post|discussion-post|reply-item|user-comment|komentar|komentar-item)$",re.I)
AUTHOR=re.compile(r"^(?:author|comment-author|username|user-name|post-author|commenter|byline|nama-pengguna)$",re.I)
TEXT_MARKER=re.compile(r"^(?:comment-text|comment-body|comment-content|post-text|post-content|reply-text|isi-komentar|isi-posting)$",re.I)
TRACKING={"fbclid","gclid","igshid","ref","ref_src","mc_cid","mc_eid"}


def normalize(value):
    return " ".join(str(value or "").split())


def canonical(url):
    p=urlsplit(url)
    return urlunsplit((p.scheme,p.netloc.lower(),p.path.rstrip("/") or "/",urlencode(sorted((k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith("utm_") and k.lower() not in TRACKING)),""))


def allowed(url,international=False):
    if not safe_url(url):return False
    p=urlsplit(url);host=(p.hostname or "").lower().removeprefix("www.").removeprefix("old.")
    return (international or web.indonesian_publisher(url) or host in PUBLIC_COMMUNITIES and bool(PUBLIC_COMMUNITIES[host].search(p.path)) or public_social(url))


def publisher(url):
    """Count independently hosted reporting sources without using search rank."""
    host=(urlsplit(str(url or "")).hostname or "").lower()
    return host.removeprefix("www.").removeprefix("m.")


def _tags(attrs):
    return set(re.split(r"\s+",attrs.get("class",""))) | {attrs.get("id","")}


class DiscussionHTML(HTMLParser):
    """Read only visible, server-returned markup, preserving short comments
    and their local timestamps. Explicit discussion markers are required;
    arbitrary anonymous article paragraphs are not treated as conversations.
    """
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.hidden=0;self.blocks=[];self.context=[];self.meta={};self.heading=[]
        self.active=[];self.block_text=None;self.jsonld=[];self.jsonld_active=None
        self.publication_marks=[];self.semantic_article=False
    def handle_starttag(self,tag,attrs):
        a={k:(v or "") for k,v in attrs}
        if len(self.stack)>512:raise ValueError("HTML nesting limit")
        hidden=tag in SKIP or "hidden" in a or a.get("aria-hidden","").lower()=="true" or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",a.get("style",""),re.I))
        ignore=hidden or self.hidden>0
        if tag=="script" and a.get("type","").lower()=="application/ld+json" and not self.hidden and not self.active and len(self.jsonld)<8:self.jsonld_active=[]
        if not ignore and tag=="article" and not self.active:self.semantic_article=True
        if not ignore and tag=="meta" and not self.active:
            name=(a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if name:self.meta[name]=a.get("content","")[:300]
        if tag in VOID:
            if not ignore and self.active and a.get("itemprop","").lower()=="datepublished":
                self.active[-1]["date"]=a.get("content","")[:35]
            if tag=="br" and not ignore:self.handle_data(" ")
            return
        tags=_tags(a);prop=a.get("itemprop","").lower()
        structured=(bool(TYPE.search(a.get("itemtype",""))) and "blogposting" not in a.get("itemtype","").lower()) or tag in ("shreddit-post","shreddit-comment") or prop=="comment"
        marker=any(DIRECT_MARKER.fullmatch(k) for k in tags)
        # Do not treat an inner .comment-body as a second record.
        container_marker=any(DIRECT_MARKER.fullmatch(k) and not TEXT_MARKER.fullmatch(k) for k in tags)
        start=(not ignore and (structured or marker) and (not self.active or structured or container_marker) and len(self.blocks)+len(self.active)<MAX_BLOCKS)
        if start:
            self.active.append({"text":[],"author":[a.get("author","")[:150]] if tag in ("shreddit-post","shreddit-comment") else [],"all":[],"date":a.get("created-timestamp","")[:35] if tag in ("shreddit-post","shreddit-comment") else "","id":(a.get("id") or a.get("thingid") or "")[:120],"kind":"public_post" if tag=="shreddit-post" or structured and "posting" in a.get("itemtype","").lower() else "public_comment"})
        author=bool(self.active and (prop=="author" or any(AUTHOR.fullmatch(k) for k in tags)))
        body=bool(self.active and (prop in ("text","articlebody") or any(TEXT_MARKER.fullmatch(k) for k in tags) or tag in ("p","blockquote")))
        if not ignore and tag=="time":
            dt=a.get("datetime","")[:35]
            if self.active and dt and prop!="datemodified":self.active[-1]["date"]=dt
            elif dt and prop=="datepublished":self.meta.setdefault("datepublished",dt)
        publication_mark=not ignore and not self.active and (prop=="datepublished" or any(re.fullmatch(r"(?:publish(?:ed)?[-_]date|date[-_]published|post[-_]date|article[-_]date|date-display-single|field--name-created|article__date|post__date)",k,re.I) for k in tags))
        frame={"tag":tag,"hidden":hidden,"start":start,"author":author,"body":body,"time":tag=="time","time_text":[],"date_prop":prop,"publication_mark":publication_mark,"publication_text":[a.get("datetime","")] if publication_mark and a.get("datetime") else []}
        self.stack.append(frame)
        if hidden:self.hidden+=1
        if not ignore and not self.active and tag in ("p","blockquote","li","h1","h2","h3","title","td","th") and self.block_text is None:
            self.block_text=(len(self.stack),tag,[])
    def handle_data(self,data):
        if self.jsonld_active is not None and len(self.jsonld_active)<50:self.jsonld_active.append(data[:12000])
        if self.hidden:return
        if self.active:
            if self.stack and self.stack[-1]["time"] and self.stack[-1]["date_prop"]!="datemodified":self.stack[-1]["time_text"].append(data[:90])
            b=self.active[-1]
            current=self.stack[next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i]["start"]),0):]
            if len(b["all"])<150:b["all"].append(data[:1200])
            if any(f["author"] for f in current) and len(b["author"])<20:b["author"].append(data[:120])
            if any(f["body"] for f in current) and not any(f["author"] or f["time"] for f in current) and len(b["text"])<100:b["text"].append(data[:1200])
        elif self.block_text is not None and len(self.block_text[2])<60:
            self.block_text[2].append(data[:1200])
        if not self.active:
            for frame in reversed(self.stack):
                if frame["publication_mark"] and len(frame["publication_text"])<10:
                    frame["publication_text"].append(data[:160])
                    break
    def handle_endtag(self,tag):
        idx=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i]["tag"]==tag),None)
        if idx is None:return
        while len(self.stack)>idx:
            depth=len(self.stack);f=self.stack.pop()
            if f["hidden"]:self.hidden=max(0,self.hidden-1)
            if f["publication_mark"] and len(self.publication_marks)<8:
                self.publication_marks.append(normalize(" ".join(f["publication_text"]))[:160])
            if f["tag"]=="script" and self.jsonld_active is not None:
                try:self.jsonld.append(json.loads("".join(self.jsonld_active)))
                except (ValueError,TypeError,RecursionError):pass
                self.jsonld_active=None
            if f["time"] and self.active and not self.active[-1]["date"] and f["date_prop"]!="datemodified":
                self.active[-1]["date"]=normalize(" ".join(f["time_text"]))[:35]
            if self.block_text is not None and self.block_text[0]==depth:
                _,kind,parts=self.block_text;self.block_text=None;value=normalize(" ".join(parts))
                if kind in ("title","h1") and value and not self.heading:self.heading.append(value[:180])
                if kind!="title" and len(value)>=5 and len(self.context)<220:self.context.append(value[:1800])
            if f["start"] and self.active:
                b=self.active.pop()
                # Require actual marked body text, not navigation/author/date.
                text=normalize(" ".join(b["text"]))
                if 5<=len(text)<=3000:
                    self.blocks.append({"text":text,"author":normalize(" ".join(b["author"]))[:150],"date":b["date"],"record_id":b["id"],"kind":b["kind"]})
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)


def article_metadata(objects,url):
    """Use only article-level public JSON-LD date metadata, never hidden
    comment/post bodies. Reject unrelated article entities."""
    items=[]
    def visit(v,depth=0):
        if depth>5 or len(items)>=20:return
        if isinstance(v,list):
            for x in v[:30]:visit(x,depth+1)
        elif isinstance(v,dict):
            t=v.get("@type",[]);t=[t] if isinstance(t,str) else t if isinstance(t,list) else []
            if any(str(x).split("/")[-1] in ("Article","NewsArticle","ReportageNewsArticle","BlogPosting") for x in t):
                items.append(v)
            if "@graph" in v:visit(v["@graph"],depth+1)
    for obj in objects:visit(obj)
    for row in items:
        ident=row.get("url") or row.get("mainEntityOfPage") or row.get("@id")
        if isinstance(ident,dict):ident=ident.get("@id") or ident.get("url")
        if isinstance(ident,str) and safe_url(ident) and canonical(ident)==canonical(url):
            return str(row.get("datePublished") or "")[:35]
    if len(items)==1 and not (items[0].get("url") or items[0].get("mainEntityOfPage") or items[0].get("@id")):
        return str(items[0].get("datePublished") or "")[:35]
    return ""


def parse_discussion(raw,url):
    p=DiscussionHTML()
    try:p.feed(raw.decode("utf-8",errors="replace"));p.close()
    except (ValueError,AssertionError,UnicodeError,RecursionError):return None
    excerpt=normalize(" ".join(p.context))[:20000]
    # No first <time> fallback: a comment timestamp is not the article date.
    published=next((p.meta[k] for k in ("article:published_time","datepublished","pubdate","dc.date","date") if p.meta.get(k)),"") or article_metadata(p.jsonld,url)
    if not published:
        from .sentiment_public import _date
        dates={d for value in p.publication_marks if (d:=_date(value))}
        if len(dates)==1:published=next(iter(dates))
    # Include explicit visible body evidence in the source excerpt as well,
    # so citation/export can link to the independently retrieved source.
    direct=p.blocks[:MAX_BLOCKS]
    def news_object(obj,depth=0):
        if depth>4:return False
        if isinstance(obj,list):return any(news_object(x,depth+1) for x in obj[:20])
        if not isinstance(obj,dict):return False
        kind=obj.get("@type",[])
        kind=[kind] if isinstance(kind,str) else kind if isinstance(kind,list) else []
        return any(str(v).split("/")[-1] in ("NewsArticle","ReportageNewsArticle","OpinionNewsArticle","AnalysisNewsArticle") for v in kind) or news_object(obj.get("@graph"),depth+1)
    # Several real news pages omit schema.org and og:type. A visible semantic
    # <article> with its own publication date, heading and substantial body
    # is still verifiable original coverage. Exclude pages with marked social
    # records; those must be counted as individual posts, never news articles.
    semantic_news=bool(p.semantic_article and published and p.heading and len(excerpt)>=180 and not direct)
    is_news=any(news_object(o) for o in p.jsonld) or p.meta.get("og:type","").lower()=="article" or semantic_news
    if not excerpt and not direct:return None
    if len(excerpt)<30 and not direct:return None
    return {"excerpt":excerpt or normalize(" ".join(b["text"] for b in direct))[:9000],
            "sentiment_article_text":excerpt,"sentiment_records":direct,"sentiment_news_article":bool(is_news),
            "title":(p.meta.get("og:title") or p.meta.get("twitter:title") or next(iter(p.heading),"") or urlsplit(url).hostname or "Public discussion")[:180],
            "published_at":published,"updated_at":p.meta.get("article:modified_time","")[:35],"document_type":"PUBLIC_DISCUSSION_HTML"}


def discover(query,key,model,base,as_of,international=False,*,purpose="sentiment"):
    system=("Find actual publicly accessible discussion records and original reporting containing public reactions, direct quotes, comments or interviews. "
            "Use web_search. Return attributable original page URLs only; prioritize readable dated material. Do not seek ready-made sentiment statistics, general laws or search snippets as records. "
            "Use Indonesian reporting and discussions for Indonesian subjects unless another jurisdiction is requested. Search in Bahasa Indonesia and English as appropriate. Today: "+as_of+". "
            "Do not invent URLs, dates or quotation evidence. The application reads every selected page independently.")
    if purpose=="discourse":
        system=("Find independently readable original news articles, official public updates, and actual public discussion posts/comments related to the requested topic and date range. "
                "Use web_search and return original attributable URLs; do not require a ready-made statistical report. Choose varied publishers and public threads; never treat search snippets or search rankings as measured frequencies. "
                "Respect Indonesia-focused publisher scope unless another jurisdiction is explicitly requested. Search Indonesian and English as appropriate. Today: "+as_of+". Do not invent URLs or dates.")
    try:
        timeout=budget.remaining(22)
        if timeout<.1:return {"status":"TIMEOUT","rows":[]}
        body={"model":model,"store":False,"tools":[{"type":"web_search"}],"tool_choice":"required",
              "include":["web_search_call.action.sources"],"max_output_tokens":1000,
              "input":[{"role":"system","content":system},{"role":"user","content":query}]}
        with httpx.Client(timeout=httpx.Timeout(timeout,connect=min(timeout,5)),follow_redirects=False) as client:
            res=client.post(base.rstrip("/")+"/responses",headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},json=body)
        if res.status_code>=400:return {"status":"PROVIDER_HTTP_"+str(res.status_code),"rows":[]}
        calls,rows=web._source_rows(res.json())
        valid=[r for r in rows if allowed(r.get("url"),international)]
        return {"status":"FOUND" if valid else "SOURCE_SCOPE_FILTERED" if rows else "NO_ATTRIBUTABLE_URLS" if calls else "WEB_SEARCH_NOT_EXECUTED","rows":valid}
    except httpx.TimeoutException:return {"status":"TIMEOUT","rows":[]}
    except httpx.HTTPError:return {"status":"NETWORK_ERROR","rows":[]}
    except (ValueError,TypeError,AttributeError,KeyError):return {"status":"INVALID_PROVIDER_RESPONSE","rows":[]}


def discourse_subject(question):
    """Search the substantive subject, not instructions to rank or chart it.

    Preserve geography and topical terms; the full user question still goes
    to the classification stage. Search does not supply measured rankings.
    """
    original=str(question or "").split(". Published or posted from",1)[0].strip()
    subject=re.sub(
        r"^\s*(?:identify|list|rank|show|summari[sz]e|analyse|analyze)\s+(?:the\s+)?"
        r"(?:(?:top\s+\d+|most\s+(?:frequently|commonly)\s+(?:discussed|mentioned|reported)|main|primary|recurring)\s+)?"
        r"(?:concerns?|issues?|topics?|themes?|narratives?)\s+(?:regarding|about|related to|around|on)\s+",
        "",original,flags=re.I)
    subject=re.sub(
        r"\s+(?:using|based on|from)\s+(?:recent\s+)?(?:public\s+)?"
        r"(?:discussions?|conversations?|news coverage|news reports?|online discussions?)"
        r"(?:\s+and\s+(?:news coverage|news reports?|public discussions?))?\.?$",
        "",subject,flags=re.I).strip(" .;?")
    return subject if len(subject)>=12 else original


def research(question,key,model,base,as_of,recent=None,*,period=None,purpose="sentiment"):
    """Collect URL leads with parallel independent queries, then read actual
    text. A bounded second round is allowed if first-round evidence is poor.
    Results and failure stages stay in the normal DANIA Research Trail.
    """
    now=datetime.now(timezone.utc).isoformat()
    res={"status":"NOT_SELECTED","sources":[],"as_of":now,"attempts":[],"read_count":0,"dimensions":[],"coverage":[]}
    if not web.safe_for_public(question):return {**res,"status":"PUBLIC_QUERY_BLOCKED"}
    if not key:return {**res,"status":"SEARCH_NOT_CONFIGURED"}
    if os.getenv("BAWASLU_ASSISTANT_WEB_SEARCH","true").lower() in ("off","false","no","0"):return {**res,"status":"SEARCH_DISABLED"}
    model=(os.getenv("OPENAI_WEB_SEARCH_MODEL") or model).strip()
    international=web.international_sources_requested(question)
    window=f" from {period['start']} through {period['end']}" if period else ""
    # Keep topic and date terms prominent; discovery_query includes a long
    # instruction suffix which formerly displaced the actual query facets.
    q=question.split(". Published from",1)[0].split(". Use available dated",1)[0][:490]
    if purpose=="discourse":q=discourse_subject(q)
    queries=[("direct public reactions",q+"; original dated articles quoting reactions"+window),
             ("Indonesian discussion search",q+"; tanggapan warga, komentar publik, pendapat masyarakat, wawancara, perbincangan"+window),
             ("public threads and comments",q+"; publicly readable discussion threads, comments, posts, interviews"+window)]
    if purpose=="discourse":
        queries=[("independent WWW reporting",q+"; credible independent Indonesian reporting, multiple publishers and original dated coverage"+window),
                 ("original news coverage",q+"; original news reporting and date"+window),
                 ("official public updates",q+("; BAWASLU KPU and government public updates, original dated publications" if re.search(r"\b(?:elections?|electoral|pemilu|pilkada|bawaslu|kpu)\b",q,re.I) else "; relevant official government or institutional public updates, original dated publications")+window),
                 ("public discussion records",q+"; perbincangan publik, komentar, unggahan, forum, tanggapan masyarakat; readable original public post or thread"+window)]
    pages=[];seen=set();resolved=set();statuses=[]
    def search(item):
        if purpose!="discourse":
            return discover(item[1][:800],key,model,base,as_of,international)
        if item[0]=="independent WWW reporting":
            # Run the ordinary DANIA WWW discovery alongside the specialized
            # searches, not after they have consumed the shared time budget.
            # Both provide URL leads only; original pages must still be read.
            result=web.scoped_discover(item[1][:700],key,model,base,as_of,False,international)
            leads=[r for r in (result.get("rows") or [])
                   if isinstance(r,dict) and allowed(r.get("url"),international)]
            return {"status":"FOUND" if leads else result.get("status","NO_ATTRIBUTABLE_URLS"),
                    "rows":leads,"general_www":True}
        first=discover(item[1][:800],key,model,base,as_of,international,purpose=purpose)
        # The original-reporting prompt and ordinary WWW prompt use the same
        # authorized public provider but often yield different URL leads.
        # Retry only empty, non-authentication failures while budget remains.
        # This does not use SmartRadar or loosen the public URL scope.
        if first.get("rows") or first.get("status") in ("PROVIDER_HTTP_401","PROVIDER_HTTP_403","SEARCH_DISABLED","SEARCH_NOT_CONFIGURED") or budget.remaining(9)<2:
            return first
        alternate=web.scoped_discover(item[1][:700],key,model,base,as_of,False,international)
        rows=[r for r in (alternate.get("rows") or []) if isinstance(r,dict) and allowed(r.get("url"),international)]
        if rows:return {"status":"FOUND","rows":rows,"fallback_discovery":True}
        return first
    def read(item):
        return read_page(item,html_parser=parse_discussion)
    def failed(item):
        return {"url":item["url"],"title":item.get("title",""),"read_status":"INACCESSIBLE","excerpt":"","reason":"Public record read timed out" if purpose=="discourse" else "Public sentiment read timed out","type":"PUBLIC_REPORT"}
    def phase(items,label,search_seconds,read_seconds,limit):
        found=budget.ordered(items,search,lambda _:{"status":"TIMEOUT","rows":[]},search_seconds,"sentiment-discovery")
        buckets=[]
        for (name,query),result in zip(items,found):
            rows=result.get("rows") or [];statuses.append(result.get("status"));buckets.append((name,rows))
            res["attempts"].append({"phase":label,"dimension":name,"query":query[:500],"status":result.get("status"),"discovered":len(rows),"fallback_discovery":bool(result.get("fallback_discovery")),"general_www":bool(result.get("general_www")),"leads":[{"url":r["url"],"title":r.get("title","")} for r in rows[:12]]})
        selected=[]
        # One source can publish many near-identical stories. Diversify the
        # actual pages read so the initial batch is not captured by one outlet.
        publisher_counts=Counter(publisher(r.get("resolved_url") or r.get("url"))
                                 for r in pages if r.get("read_status")=="READ")
        for i in range(max((len(rs) for _,rs in buckets),default=0)):
            for name,rs in buckets:
                if len(selected)>=limit:break
                if i>=len(rs):continue
                row=rs[i]
                if not allowed(row.get("url"),international):continue
                identity=canonical(row["url"])
                if identity in seen:continue
                host=publisher(row["url"])
                if purpose=="discourse" and publisher_counts[host]>=2:continue
                seen.add(identity);selected.append({**row,"search_dimensions":[name]})
                publisher_counts[host]+=1
            if len(selected)>=limit:break
        read_results=budget.ordered(selected,read,failed,read_seconds,"sentiment-reading")
        for lead,row in zip(selected,read_results):
            final=row.get("resolved_url") or row.get("url") or lead["url"]
            if not allowed(final,international):
                row={**failed(lead),"reason":"Final URL outside permitted public source scope"}
                final=lead["url"]
            elif public_social(final) and row.get("read_status")=="READ" and not international and not local_social_evidence(row):
                row={**failed(lead),"reason":"Public social permalink did not expose visible Indonesia-related dated record content"}
            identity=canonical(final)
            if identity in resolved and row.get("read_status")=="READ":continue
            if row.get("read_status")=="READ":resolved.add(identity)
            row.update({"search_dimensions":lead["search_dimensions"],"id":"WEB-"+secrets.token_hex(5).upper(),"consulted_at":now,"basis":"LIVE_PUBLIC_LOOKUP",
                "reliability":"PUBLIC_OFFICIAL_READ_NOT_ADJUDICATED" if row.get("type")=="PUBLIC_OFFICIAL" else "PUBLIC_REPORT_READ_NOT_VERIFIED"})
            pages.append(row)
        res["attempts"].append({"phase":label+" read","status":"READ_SOURCES_AVAILABLE" if any(r.get("read_status")=="READ" for r in pages) else "NO_READABLE_PAGES","discovered":len(selected),"read":sum(r.get("read_status")=="READ" for r in read_results),
                                "independent_publishers":len({publisher(r.get("resolved_url") or r.get("url")) for r in pages if r.get("read_status")=="READ"})})
    # Do not run general-purpose model planning or coverage synthesis. Reserve
    # time for actual reads and a bounded alternative query if needed.
    with budget.limit(49 if purpose=="discourse" else 56):
        phase(queries,"discourse initial discovery" if purpose=="discourse" else "sentiment initial discovery",17 if purpose=="discourse" else 18,12 if purpose=="discourse" else 16,12)
        n=sum(r.get("read_status")=="READ" for r in pages)
        # Page count is not record coverage. Even twelve readable press
        # releases may contain no usable comments or current reactions.
        from .sentiment_public import _date, _within, _ATTRIBUTION
        likely=sum(bool(any(_within(_date(x.get("date")),period,as_of) for x in r.get("sentiment_records",[])) or
                    _within(_date(r.get("published_at")),period,as_of) and _ATTRIBUTION.search(r.get("sentiment_article_text","")))
                   for r in pages if r.get("read_status")=="READ")
        if purpose=="discourse":
            likely=sum(bool(any(_within(_date(x.get("date")),period,as_of) for x in r.get("sentiment_records",[])) or
                         _within(_date(r.get("published_at")),period,as_of) and len(r.get("sentiment_article_text",""))>=180)
                       for r in pages if r.get("read_status")=="READ")
        # A broad research question needs independent source coverage, not
        # merely several pages from a single newsroom.
        independent=len({publisher(r.get("resolved_url") or r.get("url")) for r in pages if r.get("read_status")=="READ"})
        thin=(n<5 or likely<4 or independent<4) if purpose=="discourse" else (n<4 or likely<4)
        if thin and budget.remaining()>=5 and not (statuses and all(s in ("PROVIDER_HTTP_401","PROVIDER_HTTP_403","SEARCH_NOT_CONFIGURED","SEARCH_DISABLED") for s in statuses)):
            retry=(q+"; alternative independently readable dated publications, public discussions, original news and institution announcements"+window
                   if purpose=="discourse" else q+"; tanggapan publik, reaksi masyarakat, wawancara, opini, komentar, pro kontra, suara warga; alternative original news reports, independently accessible news with attributed views or public discussion threads"+window)
            from . import adaptive_www
            if adaptive_www.active():
                extra=(q+"; berita Indonesia, laporan asli, wawancara dan tanggapan publik yang dapat dibaca, tanggal publikasi"+window)
                retry_queries=[("alternative public reporting",retry),("alternative Indonesian source records",extra)]
                phase(retry_queries,"discourse follow-up" if purpose=="discourse" else "sentiment follow-up",min(9,budget.remaining()/2),min(10,budget.remaining(10)),MAX_PAGES-len(pages))
            else:
                phase([("alternative public reporting",retry)],"discourse follow-up" if purpose=="discourse" else "sentiment follow-up",min(7,budget.remaining()/2) if purpose=="discourse" else min(12,budget.remaining(12)),min(11,budget.remaining(11)),MAX_PAGES-len(pages))
    counts=Counter(r.get("reason","") for r in pages if r.get("read_status")!="READ")
    n=sum(r.get("read_status")=="READ" for r in pages)
    status="READ_SOURCES_AVAILABLE" if n else "NO_READABLE_PAGES" if pages else next((s for s in statuses if s not in ("FOUND",None)), "NO_ATTRIBUTABLE_URLS")
    LOG.info("DANIA public sentiment collection status=%s discoveries=%s read=%s failures=%s",status,len(seen),n,dict(counts))
    return {**res,"status":status,"sources":pages,"read_count":n,
            "independent_publishers":len({publisher(r.get("resolved_url") or r.get("url")) for r in pages if r.get("read_status")=="READ"})}
