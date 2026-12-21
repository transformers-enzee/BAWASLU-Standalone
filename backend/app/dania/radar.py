"""DANIA-only analysis of authorized saved Social Listening and Watchlist records.

Reuse current read-only selectors with the authenticated grant. No provider
collection, AI assessment jobs, writes, or change to the shared AI-5 selector.
"""
from collections import Counter, deque
from contextlib import nullcontext
import logging
import time
import hashlib
import re
from app.unified_ai.saved import make, score, terms, SOCIAL_IDS, FORMAL_IDS
from app.unified_ai.contract import window

# Bounded cumulative scan. The actual coverage is always disclosed if capped
# or an authorized selector is unavailable. Model receives computed summaries
# of the whole matched scan plus representative traceable original records.
MAX_PAGES = 240
MAX_EXAMPLES = 24
LOG = logging.getLogger(__name__)
GENERIC = set("""smart radar smartradar social listening project projects watchlist watchlists
monitoring pemantauan pantauan records data findings temuan record rekod saved available tersedia
analyse analyze analysis analisis analisa main key penting utama summarize ringkasan rangkum
patterns pola recurring berulang trends trend tren issues issue isu masalah emerging public
sentiment sentimen masyarakat mention mentions percakapan keywords keyword kata kunci violation
violations pelanggaran potensi potential election elections pemilihan pengawasan oversight
identify identifikasi group kelompokkan relevant relevan semua seluruh all evidence bukti sumber
find berikan jelaskan explain assess check verify verification human manusia perlu apakah non
list compare bandingkan results hasil terbaru current last days hari minggu bulan tahun
source sources records laporan report reports from based basedon dengan berdasarkan dalam
frequently frequency often frequent common paling sering terbanyak terbukti dugaan allegations alleged
dasar hukum legal law rules regulation regulations peraturan resmi official konteks context
perlu further dinginkan verify distinct duplicates duplicate duplikat berbeda terkait mengenai
tolong saya ingin give me provide please review summary overall dataset population actual
yang dan untuk pada tentang apa bagaimana most often paling selalu show detail
publik public awam dikumpulkan terkumpul dikutip dikumpul collected captured capture captures
proyek projek campaign campaigns kegiatan program from across across all keseluruhan
ringkas ringkasan ringkaskan rangkumkan merangkum merumuskan rumuskan rumusan tampilkan
jelaskan berikan uraikan paparkan terangkan senaraikan sebutkan gambaran overview keseluruhan
percakapan perbualan perbincangan conversation conversations discussions discourse
pantau dipantau dipantauan pemantauan pengawasan monitoring monitored terkini terbaru
calon candidate candidates kandidat listening tracking berdasarkan terdapat tersedia
minggu month months setiap serta sebutkan berhubungan hubungan mengenai mengenai antara
registered terdaftar berdaftar profile profiles profil daftar senarai accounts account akun akaun
posts post posting postings unggahan unggahan-unggahan kiriman mentions mention publikasi publication
sendiri own pihak third party ketiga related keterkaitan saling keseluruhan ringkasan
semak lihat tunjukkan cari carikan paparkan tanggal dates date waktu tempoh rentang periode period
laporkan laporan lengkap komprehensif comprehensive detailed detail utama penting isi content
dibicarakan diperbincangkan dibahas dibahaskan dibagikan dibincangkan masyarakat awam
menunjukkan memperlihatkan terkandung terkumpul dipantau terpantau berdasarkan berikut diketahui
berkembang dominan menonjol ramai banyak perhatian reaksi tanggapan respon respons
indonesian indonesia indonesian-language
january february march april june july august september october november december januari februari maret mei juni juli agustus oktober november desember
""".split())



# Distinguish a request to retrieve monitoring material from a request to
# rewrite a previous answer. Source words never become mandatory post text.
RADAR_REQUEST = re.compile(r"\b(?:smart\s*radar|social listening|candidate listening|candidate tracking|watchlists?|daftar pantauan|senarai pantau|proyek pemantauan|projek pemantauan|SOCIAL-\d+)\b", re.I)
PROFILE_REQUEST = re.compile(r"\b(?:registered accounts?|source accounts?|watchlist profiles?|akun (?:resmi|terdaftar)|akaun berdaftar|profil (?:watchlist|calon|kandidat)|configured keywords|kata kunci (?:proyek|projek)|monitoring keywords)\b", re.I)
IRRELEVANT = {"IRRELEVANT", "NOT_RELEVANT", "UNRELATED", "NOT RELEVANT"}
_PROJECT_ID=re.compile(r"\b(?:project|campaign|proyek|projek)\s*"
                       r"(?:id\s*|#\s*)?(\d+)\b",re.I)
_WATCHLIST_ID=re.compile(r"\bwatchlist\s*(?:id\s*|#\s*)?(\d+)\b",re.I)


def assessment_overview_requested(question):
    """All-record, multi-metric overview for an explicit SmartRadar project."""
    from . import sentiment
    q=str(question or "")
    return bool(_PROJECT_ID.search(q) and
                re.search(r"\b(?:all|seluruh|semua|keseluruhan)\b",q,re.I) and
                sentiment.multifaceted_radar_request(q))



def public_context_query(question):
    # Only approved fixed public legal topics derived from generic keywords
    # in the user's request, not from evidence or registry contents.
    facets = (
        (r"\b(?:netralitas|neutrality|ASN|civil servants?)\b", "ASN neutrality and election supervision"),
        (r"\b(?:politik uang|money politics|vote buying)\b", "vote buying and campaign finance restrictions"),
        (r"\b(?:hoaks|hoax|disinformasi|misinformation|disinformation)\b", "election disinformation and campaign oversight"),
        (r"\b(?:kampanye|campaign)\b", "election campaign rules and restrictions"),
        (r"\b(?:TPS|pemungutan suara|penghitungan suara|vote counting|polling)\b", "polling and vote-counting supervision"),
    )
    matched = [topic for pattern, topic in facets if re.search(pattern, question, re.I)]
    return "Official Bawaslu and JDIH Bawaslu Indonesian election and regional election regulations on " + (
        "; ".join(matched) if matched else "election monitoring, preliminary violation reports and verification of public social media evidence")


def retrieval_terms(question):
    return {t for t in terms(question) - GENERIC if not t.isdigit()} | {
        t.casefold() for t in re.findall(r"\b(?:ASN|TPS|DPT|KPU|PKD|KPPS|PPK)\b", question, re.I)}


# Mixed-mode questions often include instructions about public sources and
# legal support. Those words are not required to occur in a captured post.
MIXED_GENERIC=set("""using combine combined combining alongside together blend integrate
integration cross crosscheck corroborate support supporting supported enrich clarify
official authoritative website websites internet worldwide online external internal
publications publication cite citations citation references reference links link
according actual existing accessible authorized authorised available retrieved
retrieval based evidence evidencebased attributed attribution perspective
contextual reliable credible trusted findings observations observation monitoring
related regarding compare comparison assessment analysis interpret interpretation
findings sumber situs laman internet eksternal internal gabungkan menggabungkan
padukan terpadu dukung mendukung pendukung lengkapi memperkuat klarifikasi
verifikasi validasi konfirmasi referensi rujukan kutipan sitasi sumbernya
bandingkan perbandingan analisis kajian temuan fakta informasi informasi
bersumber bersamaan secara gabungan ringkasan berdasar gunakan menggunakan
membantu berikan seperti berdasarkan serta tinjau kaitkan hubungkan kontribusi
berkaitan secara lengkap gunakan rasmi sokong menyokong rujukan pautan
overview summarize summaries summary discussion discussions conversations conversation
reported recorded reporting analysed analyzed captured stored leads lead
perbincangan perbincangan naratif narratives narrative key major patterns issue
issues primary assess assessed assessments crossreference between combined
relevant relevance trends context across statistics statistical distribution
numbers figures examples example explain explanation insights insight findings
these those their ours yours your each which whose should could would must both
dominant supervision responsibilities responsibility relate relates roles role
obligations obligation measures measures appropriate implications implications
regulations regulation laws legal context official published activities activity
checks checking review verification compare sources source website web www
utama dominan tugas tanggungjawab kewajiban tanggung jawab pengawasan langkah
berkaitan hubungannya mendukung peraturan ketentuan aturan rekomendasi cadangan
""".split())
TOPIC_ALIASES=(
    ("netralitas","neutrality","netral","asn","civil servants","civil servant","civil service","aparatur sipil negara","penjawat awam"),
    ("politik uang","politik wang","money politics","vote buying","suap","sogokan","money-politics"),
    ("hoaks","hoax","disinformasi","misinformation","disinformation","berita palsu","fake news","maklumat palsu"),
    ("pemungutan suara","vote counting","penghitungan suara","polling station","polling stations","tps","pengundian","pungut hitung"),
    ("kampanye","campaigning","campaign rules","campaign violations","election campaign","kempen","kampanye hitam","black campaign"),
    ("aksesibilitas","accessibility","disabilitas","disability","disabilities","difabel"),
    ("daftar pemilih","voter register","registered voters","dpt","pendaftaran pemilih"),
    ("intimidasi","intimidation","ancaman","threats"),
    ("pelanggaran administrasi","administrative violation","administrative violations","pelanggaran administratif"),
    ("kode etik","code of ethics","ethical violations","ethics violations"),
    ("tindak pidana","criminal violations","election crime","pidana pemilu"),
)
MIXED_OPERATIONAL=re.compile(r"\b(?:internal (?:monitoring|records?|data|oversight|intelligence|findings|posts?|evidence|leads?)|saved (?:posts?|records?|data|evidence)|our (?:records?|monitoring|data)|monitoring (?:records?|data|findings)|data (?:internal|pemantauan)|hasil pemantauan|catatan pemantauan|rekod pemantauan|project\s+(?:id\s*)?\d+|campaign\s+(?:id\s*)?\d+)\b",re.I)

def mixed_query_terms(question,selected_contexts=()):
    """Local-only topic matching; preserve explicit named scopes and IDs."""
    text=_norm(question)
    for label in selected_contexts:
        name=_norm(label.partition(":")[2])
        if name:text=re.sub(r"(?<!\w)"+re.escape(name)+r"(?!\w)"," ",text)
    # Remove retrieval/source instructions, not the subject itself. Keep
    # aliases as phrases and do not turn English connective words into
    # mandatory matches against an Indonesian monitoring corpus.
    aliases=set()
    for group in TOPIC_ALIASES:
        if any(re.search(r"(?<!\w)"+re.escape(_norm(a))+r"(?!\w)",text) for a in group):
            aliases.update(_norm(a) for a in group)
            for a in group:
                text=re.sub(r"(?<!\w)"+re.escape(_norm(a))+r"(?!\w)"," ",text)
    words=retrieval_terms(text)-MIXED_GENERIC
    return aliases if aliases else words

def _phrase_match(query_terms,hay):
    return any(re.search(r"(?<!\w)"+re.escape(t)+r"(?!\w)",hay) for t in query_terms)

def _read(db, operation):
    # Isolate a failed read so a missing optional selector does not poison the
    # remaining PostgreSQL transaction. No commit, provider request or write.
    from sqlalchemy.orm import Session
    with db.begin_nested() if isinstance(db, Session) else nullcontext():
        return operation()


def _project_relevance(db, project_id, captured):
    """Latest saved labels for already-authorized captured IDs only."""
    from sqlalchemy.orm import Session
    if not isinstance(db, Session):
        return {}
    from app.models import EvidenceAssessment
    ids = [int(_safe_id(r)) for r in captured if _safe_id(r)]
    if not ids:
        return {}
    rows = (db.query(EvidenceAssessment.result_id, EvidenceAssessment.relevance_label, EvidenceAssessment.model_version)
        .filter(EvidenceAssessment.campaign_id == int(project_id), EvidenceAssessment.result_id.in_(ids))
        .order_by(EvidenceAssessment.assessment_version.desc(), EvidenceAssessment.id.desc()).all())
    latest = {}
    for rid, label, version in rows:
        latest.setdefault(str(rid), "" if version == "PRISM_PENDING_OPENAI" else str(label or "").upper())
    return latest


def _project_assessments(db, project_id, captured):
    """Latest existing assessments for already-authorized captured IDs.
    No new assessment, no fallback to another project, no writes.
    """
    from sqlalchemy.orm import Session
    if not isinstance(db,Session):return {}
    from app.models import EvidenceAssessment
    import json
    ids=[int(_safe_id(r)) for r in captured if _safe_id(r)]
    if not ids:return {}
    a=EvidenceAssessment
    rows=(db.query(a.result_id,a.relevance_label,a.model_version,a.sentiment,a.topic_labels_json)
          .filter(a.campaign_id==int(project_id),a.result_id.in_(ids))
          .order_by(a.assessment_version.desc(),a.id.desc()).all())
    latest={}
    for rid,relevance,version,sentiment,topics in rows:
        if str(rid) in latest:continue
        if version=="PRISM_PENDING_OPENAI":latest[str(rid)]={};continue
        try:labels=_labels(json.loads(topics or "[]"))
        except (ValueError,TypeError):labels=[]
        latest[str(rid)]={"relevance_label":str(relevance or "").upper(),
                           "sentiment":str(sentiment or "").upper(),"topic_labels":labels}
    return latest

def _sentiment_corrections(db,project_id,captured):
    from sqlalchemy.orm import Session
    if not isinstance(db,Session):return {}
    from app.officer_sentiment import latest_corrections
    keys=[(int(project_id),int(_safe_id(r))) for r in captured if _safe_id(r)]
    corrected=latest_corrections(db,keys)
    return {str(rid):obj.sentiment for (cid,rid),obj in corrected.items() if str(cid)==str(project_id)}

def _norm(value):
    return " ".join(re.findall(r"\w+", str(value or "").casefold()))


def _labels(value):
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if isinstance(item, dict):
            item = next((item[k] for k in ("category_name", "category", "label", "topic", "name", "type", "signal_type")
                         if isinstance(item.get(k), str) and item[k]), "")
        if isinstance(item, str) and item.strip():
            out.append(item.strip()[:120])
    return list(dict.fromkeys(out))


def _safe_id(row):
    value = str(row.get("id") or "")
    return value if value.isdigit() else ""


def _scan(fetch, rows_key, budget, warnings, name, *, cursor=False, size=100):
    page, token, seen = 1, None, set()
    while budget[0] > 0:
        budget[0] -= 1
        args = {"page_size": size, **({"paged": True, "cursor": token} if cursor else {"page": page})}
        try:
            result = fetch(args)
            rows = result.get(rows_key)
            if not isinstance(rows, list):
                raise ValueError("Unexpected saved-source response")
        except Exception as exc:
            LOG.warning("DANIA SmartRadar selector failed: %s", type(exc).__name__)
            warnings.append(name + ": saved records could not be fully read.")
            return
        try:
            if cursor:
                pagination = result.get("pagination") or {}
                more = pagination.get("has_more")
                next_token = pagination.get("next_cursor")
                if more is True:
                    if not next_token or next_token in seen:
                        raise ValueError("Incomplete cursor")
                    seen.add(next_token)
                    token = next_token
                elif more is not False:
                    raise ValueError("Missing cursor coverage")
            else:
                total = result.get("total")
                more = result.get("has_more")
                if more is False or (isinstance(total, int) and page * size >= total):
                    more = False
                elif not rows or (more is not True and not isinstance(total, int)):
                    raise ValueError("Missing page coverage")
                else:
                    more = True
                page += 1
        except ValueError:
            warnings.append(name + ": saved records could not be fully read.")
            more = False
        yield [r for r in rows if isinstance(r, dict)], more
        if not more:
            return


def _minimal_project_directory(db, grant):
    # If the dashboard listing is capped or optional view fields fail, use
    # the same authorized campaign records, without dashboard-only queries.
    from app.access import allowed
    from app.models import MonitoringCampaign
    import json
    out = []
    for c in db.query(MonitoringCampaign).order_by(MonitoringCampaign.id.desc()).all():
        if not allowed(grant, c) or str(c.status or "").upper() in {"DELETED", "RETIRED"}:
            continue
        item = {"id": str(c.id), "name": c.name, "status": c.status}
        for key in ("primary_keywords", "secondary_keywords"):
            try:
                item[key] = _labels(json.loads(getattr(c, key + "_json") or "[]"))
            except (ValueError, TypeError):
                item[key] = []
        out.append(item)
    return out


def _minimal_watchlist_directory(db, grant):
    from app.access import allowed
    from app.models import WatchlistItem, SourceAccount
    from app.serializers import watchlist, source_account
    visible = [w for w in db.query(WatchlistItem).all() if allowed(grant, w)]
    ids = [w.id for w in visible]
    accounts = [source_account(a) for a in db.query(SourceAccount).filter(SourceAccount.watchlist_id.in_(ids)).all()
                if allowed(grant, a)] if ids else []
    return [watchlist(w) for w in visible], accounts


def _minimal_project_captures(db, grant, project_id, args, *, lightweight=False):
    # Read-only fallback on dashboard enrichment failure. Identical campaign,
    # account-only exclusion, and geographic checks as campaignCapturedPosts.
    from app.access import has, allowed
    from app.models import MonitoringCampaign, CampaignEvidence, SocialListeningResult
    from app.socialcrawl import _result_in_scope
    campaign = db.get(MonitoringCampaign, int(project_id))
    if not campaign or not has(grant, "view_intelligence") or not allowed(grant, campaign):
        raise PermissionError("Campaign unavailable")
    query = (db.query(SocialListeningResult)
             .join(CampaignEvidence, CampaignEvidence.result_id == SocialListeningResult.id)
             .filter(CampaignEvidence.campaign_id == campaign.id,
                     CampaignEvidence.match_method != "WATCHLIST_ACCOUNT")
             .order_by(CampaignEvidence.id.desc()))
    page, size = args["page"], args["page_size"]
    start = (page - 1) * size
    rows, total = [], 0
    if lightweight and grant.get("geographic_scope")=="Nationwide":
        # Avoid re-reading all captures per page and loading large raw
        # provider payloads or thumbnail blobs for a research request.
        total=query.order_by(None).count()
        cols=query.with_entities(SocialListeningResult.id,SocialListeningResult.text_content,
            SocialListeningResult.canonical_url,SocialListeningResult.platform,SocialListeningResult.published_at)
        rows=[{"id":str(r.id),"text_content":r.text_content,"canonical_url":r.canonical_url,
               "platform":r.platform,"published_at":r.published_at} for r in cols.offset(start).limit(size).all()]
        return {"evidence":rows,"total":total,"has_more":page*size<total}
    for post in query.yield_per(200):
        if not _result_in_scope(db, grant, post):
            continue
        if start <= total < start + size:
            rows.append({"id": str(post.id), "text_content": post.text_content,
                         "canonical_url": post.canonical_url, "platform": post.platform,
                         "published_at": post.published_at})
        total += 1
    return {"evidence": rows, "total": total, "has_more": page * size < total}


def _group(records, row, label, collection, *, assessed=False):
    rid = _safe_id(row)
    text = str(row.get("text_content") or row.get("text") or "").strip()
    if not rid or not text:
        return
    # Same original record across projects and watchlists: preserve all
    # provenance and assessment disagreements. Exact URL+text repeats are
    # grouped later, not merged by fuzzy similarity or by allegation.
    entry = records.setdefault(rid, {"id": rid, "text": text, "url": row.get("canonical_url") or row.get("url") or "",
        "date": str(row.get("published_at") or ""), "platform": str(row.get("platform") or ""),
        "contexts": set(), "projects": set(), "watchlists": set(), "relations": set(), "sentiments": set(),
        "topics": set(), "issues": set(), "reviews": set(), "relevance_labels": set(), "relevant": False, "flagged": False,
        "captures": {rid}})
    entry["contexts"].add(label)
    entry["projects" if collection == "project" else "watchlists"].add(label)
    if row.get("relation"):
        entry["relations"].add(str(row["relation"]))
    assessments = [row] if assessed else row.get("saved_assessments") or []
    if not isinstance(assessments, list):
        assessments = []
    for item in [row, *[x for x in assessments if isinstance(x, dict)]]:
        sentiment = str(item.get("sentiment") or "").upper()
        if sentiment in {"POSITIVE", "NEGATIVE", "NEUTRAL"}:
            entry["sentiments"].add(sentiment)
            if item.get("_sentiment_correction"):
                entry.setdefault("corrected_sentiments",set()).add(sentiment)
        relevance=str(item.get("relevance_label") or item.get("relevance") or "").upper()
        if relevance:
            entry["relevance_labels"].add(relevance[:64])
        if relevance in {"RELEVANT", "HIGHLY_RELEVANT"}:
            entry["relevant"] = True
        entry["topics"].update(_labels(item.get("topic_labels")))
        review = str(item.get("flag_review_status") or item.get("review_status") or "").upper()
        if review:
            entry["reviews"].add(review[:100])
        if item.get("is_flagged") is True and review != "FLAG_DISMISSED":
            entry["flagged"] = True
            entry["issues"].update(_labels(item.get("potential_issues")))


def _deduplicate(records):
    groups = {}
    for row in records:
        # Same canonical URL AND identical normalized text only. Different
        # texts or URLs remain distinct evidence, even for the same issue.
        key = (str(row["url"]).split("#")[0], _norm(row["text"])) if row["url"] else ("", row["id"])
        if key not in groups:
            groups[key] = row
            continue
        original = groups[key]
        for field in ("contexts", "projects", "watchlists", "relations", "sentiments", "topics", "issues", "reviews", "relevance_labels", "captures"):
            original[field].update(row[field])
        if row.get("corrected_sentiments"):
            original.setdefault("corrected_sentiments",set()).update(row["corrected_sentiments"])
        original["relevant"] |= row["relevant"]
        original["flagged"] |= row["flagged"]
    return list(groups.values())


def _joined(values, cap=12):
    return "; ".join(sorted(values)[:cap])


def _source(row):
    context = _joined(row["contexts"])
    text = (row["text"][:1400] + "\nSaved context: " + context +
        "\nRelation: " + (_joined(row["relations"]) or "project capture") +
        "; recorded sentiment: " + (_joined(row["sentiments"]) or "unclassified") +
        "; saved relevance: " + ("relevant assessment recorded" if row["relevant"] else "not established") +
        "; review: " + (_joined(row["reviews"]) or "not established") +
        "; preliminary flagged issues: " + (_joined(row["issues"]) or ("flagged, category unspecified" if row["flagged"] else "none recorded; not a finding of no violation")) +
        "; source record IDs: " + ", ".join(sorted(row["captures"])[:20]))
    source = make("SOCIAL-" + row["id"], "SAVED_SOCIAL", "Saved post " + row["id"] + " · " + row["platform"],
                  text, row["url"], row["date"], review="MONITORING_EVIDENCE_NOT_LEGAL_DETERMINATION")
    source["section"] = context[:500]
    source["reason"] = ("Authorized saved source; repeated captures are not independent evidence. Original record IDs: "
                        + ", ".join(sorted(row["captures"])[:20]))
    return source


def _summary(rows, scanned, warnings, question, projects, watchlists):
    sentiments, topics, issues, affiliations, relations, relevances = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()
    for r in rows:
        sentiment = next(iter(r["sentiments"])) if len(r["sentiments"]) == 1 else "CONFLICTING" if r["sentiments"] else "UNCLASSIFIED"
        sentiments[sentiment] += 1
        recorded=r.get("relevance_labels") or set()
        relevance=(next(iter(recorded)) if len(recorded)==1 else
                   "MULTIPLE_RECORDED_LABELS" if recorded else "NOT_ASSESSED")
        relevances[relevance] += 1
        topics.update(r["topics"])
        if r["flagged"]:
            issues.update(r["issues"] or {"Flagged; category unspecified"})
        affiliations.update(r["contexts"])
        relations.update(r["relations"])
    def top(counter):
        return ", ".join(f"{k}: {v}" for k, v in counter.most_common(8)) or "none recorded"
    dates = sorted(r["date"][:10] for r in rows if re.match(r"\d{4}-\d{2}-\d{2}", r["date"]))
    text = (f"Coverage: {'partial' if warnings else 'completed within available selectors'}; "
            f"{projects} project(s), {watchlists} watchlist(s) checked; {scanned} distinct saved record IDs scanned. "
            f"{len(rows)} matched source groups after exact-repeat grouping; {sum(len(r['captures'])-1 for r in rows)} additional matching captures grouped. "
            f"Publication dates: {dates[0]+' to '+dates[-1] if dates else 'not established'}. "
            f"Recurring saved topics: {top(topics)}. Flagged issue labels: {top(issues)}. "
            f"Account/mention relations (overlapping): {top(relations)}. "
            f"{sum(not r['relevant'] for r in rows)} groups have no recorded relevant assessment in these feeds. "
            f"Recorded relevance classifications (matched groups, excluding explicitly irrelevant project captures): {top(relevances)}. "
            f"Recorded sentiment distribution (matched source groups, not public-opinion polling): {top(sentiments)}. "
            f"{sum(r['flagged'] for r in rows)} groups carry preliminary flags; "
            f"{sum(r['flagged'] and not r['reviews'].intersection({'FLAG_CONFIRMED','FLAG_DISMISSED','FURTHER_INVESTIGATION'}) for r in rows)} flagged groups have no recorded officer triage decision; "
            f"{sum('FURTHER_INVESTIGATION' in r['reviews'] for r in rows)} marked for further investigation; "
            f"{sum('FLAG_DISMISSED' in r['reviews'] for r in rows)} have dismissed flags in at least one scope; "
            f"{sum(not r['flagged'] for r in rows)} have no current recorded flag, not a finding of no violation. "
            "Flags, flag confirmations and dismissals are review states, not legal determinations. "
            f"Project/watchlist associations (overlapping): {top(affiliations)}. "
            "Counts describe retrieved matching saved records, not unique incidents, confirmed violations or nationwide trends. "
            f"Up to {MAX_EXAMPLES} representative source excerpts accompany these totals.")
    # Unique query snapshot ID; no user identifiers or private content in ID.
    ident = hashlib.sha256((question + "|" + str(len(rows))).encode()).hexdigest()[:12].upper()
    source = make("RADAR-SUMMARY-" + ident, "SAVED_RADAR_SUMMARY",
                  "SmartRadar · matched saved-record analysis", text)
    source["reason"] = "Computed from authorized saved records; counts are not legal decisions. See original cited records for examples."
    # Derived visualization metadata only: same deduplicated, authorized
    # matched source groups. Missing publication dates are never zero-filled.
    from datetime import date
    dated=[]
    for raw in dates:
        try:dated.append(date.fromisoformat(raw))
        except ValueError:continue
    if dated:
        for granularity,fmt in (("day","%Y-%m-%d"),("month","%Y-%m"),("year","%Y")):
            counts=Counter(d.strftime(fmt) for d in dated)
            if 2<=len(counts)<=12:
                source["chart_metrics"]={"publication_counts":[{"label":key,"value":counts[key]} for key in sorted(counts)],
                    "granularity":granularity,"dated_groups":len(dated),"matched_groups":len(rows),
                    "basis":"One recorded publication date per matched source group; only observed periods; not new collection, unique people or confirmed violations."}
                break
    return source


def collect(db, grant, question, selected, date_window=None):
    if not selected.get("smartRadar"):
        return [], []
    from app.access import has
    sentiment_intent=selected.get("sentiment_intent") is True
    assessment_intent=selected.get("assessment_intent") is True
    diagnostics=selected.get("sentiment_diagnostics")
    if sentiment_intent and diagnostics is None:diagnostics={}
    if not has(grant,"view_intelligence"):
        if sentiment_intent:diagnostics["status"]="ACCESS_DENIED"
        return [], ["SmartRadar access is not authorized."]
    from app.campaigns import campaign_action
    from app.registry import registry_action
    from app.domain import list_intelligence
    mixed=selected.get("mixed_mode") is True
    from sqlalchemy.orm import Session
    direct=(mixed or sentiment_intent or assessment_intent) and isinstance(db,Session)
    warnings, records = [], {}
    scanned_ids = set()
    accounts = []
    budget = [MAX_PAGES]
    mixed_deadline=time.monotonic()+(25 if sentiment_intent else 30) if mixed or sentiment_intent else None
    projects, watchlists = [], []
    try:
        listing = ({"campaigns":_read(db, lambda: _minimal_project_directory(db,grant))}
                   if direct else _read(db, lambda: campaign_action(db, grant, "listCampaigns", {})))
        projects = [x for x in listing.get("campaigns", []) if _safe_id(x) and str(x.get("status") or "").upper() not in {"DELETED", "RETIRED"}]
        if isinstance(listing.get("total"), int) and listing["total"] > len(listing.get("campaigns", [])):
            projects = _read(db, lambda: _minimal_project_directory(db, grant))
    except Exception:
        try:
            projects = _read(db, lambda: _minimal_project_directory(db, grant))
        except Exception:
            warnings.append("Social Listening project directory unavailable.")
    try:
        listing = _read(db, lambda: registry_action(db, grant, "list", {}))
        watchlists = [x for x in listing.get("items", []) if _safe_id(x)]
        accounts = [x for x in listing.get("accounts", []) if _safe_id(x)]
    except Exception:
        try:
            watchlists, accounts = _read(db, lambda: _minimal_watchlist_directory(db, grant))
        except Exception:
            warnings.append("Watchlist directory unavailable.")

    # Enumerate projects and watchlists, not a single recent inbox page or only
    # two named candidates. Prioritize explicitly named scopes before scan.
    def named(item):
        label = _norm(item.get("name"))
        return bool(label and (label not in {"bawaslu", "pemilu", "pilkada"} or re.search(r"\b(?:project|proyek|projek|watchlist|daftar pantauan)\b", question, re.I)) and re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", _norm(question)))
    project_ids=set(_PROJECT_ID.findall(question))
    watchlist_ids=set(_WATCHLIST_ID.findall(question))
    # An explicit project-only query must not scan or merge different
    # projects' assessments or candidate-watchlist posts. Keep the same
    # authorized scope checks; do not elevate permissions.
    if project_ids and not watchlist_ids:
        projects=[p for p in projects if str(p["id"]) in project_ids]
        watchlists=[]
    elif watchlist_ids and not project_ids:
        watchlists=[w for w in watchlists if str(w["id"]) in watchlist_ids]
        projects=[]
    projects.sort(key=lambda x: not (named(x) or str(x["id"]) in project_ids))
    watchlists.sort(key=lambda x: not (named(x) or str(x["id"]) in watchlist_ids))
    # Round-robin one page per authorized feed. A large watchlist cannot
    # exhaust the shared budget before project captures have been inspected.
    feeds = deque()
    seen_projects, seen_watchlists = set(), set()
    def project_captures(item, args):
        try:
            if direct:
                return _read(db, lambda: _minimal_project_captures(db,grant,item["id"],args,lightweight=True))
            return _read(db, lambda: campaign_action(db, grant, "campaignCapturedPosts", args, item["id"]))
        except Exception:
            result = _read(db, lambda: _minimal_project_captures(db, grant, item["id"], args))
            warnings.append("Project: " + str(item.get("name") or item["id"]) + ": captured posts read without optional dashboard enrichment.")
            return result
    for item in projects:
        label = "Project: " + str(item.get("name") or item["id"])
        feeds.append((item, label, "project", False, _scan(
            lambda args, i=item: project_captures(i, args),
            "evidence", budget, warnings, label + " captures", size=200)))
        if not (sentiment_intent and direct):feeds.append((item, label, "project", True, _scan(
            lambda args, i=item: _read(db, lambda: campaign_action(db, grant, "campaignIntelligenceInbox", {**args, "campaign_id": str(i["id"])})),
            "findings", budget, warnings, label + " assessed inbox", cursor=True, size=100)))
    for item in watchlists:
        label = "Watchlist: " + str(item.get("name") or item["id"])
        action = "independentWatchlistFeed" if item.get("type") == "Candidate" else "watchlistCapturedFeed"
        feeds.append((item, label, "watchlist", False, _scan(
            lambda args, i=item, a=action: _read(db, lambda: registry_action(db, grant, a, {**args, **({"sort": "latest"} if a == "independentWatchlistFeed" else {})}, i["id"])),
            "posts", budget, warnings, label, size=50)))
    feeds = deque(sorted(feeds, key=lambda f: (f[3], not (named(f[0]) or str(f[0]["id"]) in (project_ids if f[2]=="project" else watchlist_ids)))))
    while feeds and budget[0] > 0:
        if mixed_deadline is not None and time.monotonic()>=mixed_deadline:
            warnings.append("SmartRadar retrieval time limit reached; coverage is partial.")
            break
        item, label, collection, assessed, feed = feeds.popleft()
        next_page = next(feed, None)
        if next_page is None:
            continue
        batch, more = next_page
        (seen_projects if collection == "project" else seen_watchlists).add(str(item["id"]))
        relevance, metadata, corrections = {}, {}, {}
        if collection == "project" and not assessed:
            try:
                if direct:
                    metadata=_read(db,lambda: _project_assessments(db,item["id"],batch))
                    relevance={rid:a.get("relevance_label") for rid,a in metadata.items()}
                else:
                    relevance = _read(db, lambda: _project_relevance(db, item["id"], batch))
            except Exception:
                warnings.append(label + ": saved relevance labels could not be read.")
                if direct:
                    try:relevance=_read(db,lambda: _project_relevance(db,item["id"],batch))
                    except Exception:pass
            if direct:
                try:corrections=_read(db,lambda: _sentiment_corrections(db,item["id"],batch))
                except Exception:warnings.append(label+": officer sentiment corrections could not be read.")
        for row in batch:
            if _safe_id(row):
                scanned_ids.add(_safe_id(row))
            if relevance.get(_safe_id(row)) in IRRELEVANT:
                continue
            if direct and collection=="project" and not assessed:
                rid=_safe_id(row)
                # A saved correction takes precedence over an automated
                # sentiment. Topic labels do not imply a confirmed violation.
                row={**row,**metadata.get(rid,{})}
                if rid in corrections:
                    row["sentiment"]=corrections[rid]
                    if sentiment_intent:row["_sentiment_correction"]=True
            _group(records, row, label, collection, assessed=assessed)
            # The source selector already groups candidate captures. Keep
            # original IDs and available distinct text variants; never reuse
            # an assessment for a different capture.
            if collection == "watchlist":
                source_group = row.get("source_group") or {}
                for variant in source_group.get("other_captures", []):
                    if not isinstance(variant, dict) or not _safe_id(variant):
                        continue
                    scanned_ids.add(_safe_id(variant))
                    same_text = _norm(variant.get("text")) == _norm(row.get("text") or row.get("text_content"))
                    if same_text and _safe_id(row) in records:
                        records[_safe_id(row)]["captures"].add(_safe_id(variant))
                    else:
                        _group(records, {**variant, "relation": row.get("relation")}, label, collection)
                if source_group.get("additional_captures_omitted"):
                    warnings.append(label + ": some duplicate capture variants are not exposed by the existing feed.")
        if more:
            feeds.append((item, label, collection, assessed, feed))
    # Report the cap only if a feed actually has another page.
    if feeds and not budget[0]:
        warnings.append("SmartRadar retrieval page limit reached; coverage is partial.")
    checked_projects, checked_watchlists = len(seen_projects), len(seen_watchlists)
    if checked_projects < len(projects):
        warnings.append("Not all authorized projects were scanned.")
    if checked_watchlists < len(watchlists):
        warnings.append("Not all authorized watchlists were scanned.")

    explicit_ids = set(SOCIAL_IDS.findall(question))
    requested_formal = {x.upper() for x in FORMAL_IDS.findall(question)}
    period = date_window if sentiment_intent else date_window or window(question)
    search_terms = (set() if assessment_intent and
                    assessment_overview_requested(question) else
                    retrieval_terms(question))
    selected_contexts = {"Project: " + str(x.get("name") or x["id"]) for x in projects if named(x) or str(x["id"]) in project_ids}
    selected_contexts |= {"Watchlist: " + str(x.get("name") or x["id"]) for x in watchlists if named(x) or str(x["id"]) in watchlist_ids}
    missing_scope=bool(project_ids-{str(x["id"]) for x in projects} or watchlist_ids-{str(x["id"]) for x in watchlists})
    if missing_scope:
        warnings.append("One or more named project or watchlist IDs are unavailable within authorized scope.")
    # A name explicitly selected by the user scopes the matched records; the
    # other feeds are still inspected for overlapping source provenance.
    for label in selected_contexts:
        search_terms -= terms(label)
    if sentiment_intent:
        from . import sentiment
        search_terms=sentiment.query_terms(question,selected_contexts)
    elif mixed:search_terms=mixed_query_terms(question,selected_contexts)
    matched = []
    excluded_dates=0
    for r in records.values():
        if missing_scope and not selected_contexts and not explicit_ids:
            continue
        if requested_formal and not explicit_ids:
            continue
        if explicit_ids and not explicit_ids.intersection(r["captures"]):
            continue
        if selected_contexts and not selected_contexts.intersection(r["contexts"]) and not explicit_ids:
            continue
        if period and not (period["start"] <= r["date"][:10] <= period["end"]):
            if sentiment_intent and not re.fullmatch(r"\d{4}-\d{2}-\d{2}",r["date"][:10]):excluded_dates+=1
            continue
        hay = _norm(r["text"] + " " + _joined(r["topics"] | r["issues"] | (set() if sentiment_intent else r["contexts"])))
        if not explicit_ids and search_terms and not _phrase_match(search_terms,hay):
            continue
        # For an overview, authorized project captures are valid evidence
        # even if awaiting assessment; explicit NOT_RELEVANT project rows
        # were excluded above. The model must label unassessed captures.
        if not explicit_ids and not search_terms and not selected_contexts and not (r["projects"] or r["watchlists"]):
            continue
        matched.append(r)
    matched = _deduplicate(matched)
    matched.sort(key=lambda r: (score(question, r["text"] + " " + _joined(r["topics"] | r["issues"])), r["flagged"], r["date"]), reverse=True)
    if explicit_ids - {rid for r in records.values() for rid in r["captures"]}:
        warnings.append("One or more named social records are unavailable in the authorized scan.")
    # Diversify representative evidence rather than allowing the largest feed
    # or most repeated topic to exhaust the entire model context.
    chosen, seen_ids, seen_topics = [], set(), set()
    for row in matched:
        keys = row["contexts"] | row["topics"] | row["issues"]
        if keys - seen_topics and len(chosen) < MAX_EXAMPLES // 2:
            chosen.append(row); seen_ids.add(row["id"]); seen_topics.update(keys)
    for row in matched:
        if len(chosen) >= MAX_EXAMPLES:
            break
        if row["id"] not in seen_ids:
            chosen.append(row); seen_ids.add(row["id"])
    rows = [_source(r) for r in chosen]
    if sentiment_intent:
        # Capture-only calculation, never formal reports or registered profiles.
        diagnostics.update({"period":period,"scanned":len(scanned_ids),"projects":checked_projects,
            "watchlists":checked_watchlists,"partial":bool(warnings),"excluded_undated":excluded_dates,
            "status":"MATCHED" if matched else "RETRIEVAL_FAILED" if warnings else "NO_FEEDS" if not (projects or watchlists) else "NO_MATCHES"})
        if matched:
            metrics=sentiment.summarize(matched,diagnostics,selected.get("sentiment_credentials"))
            summary=_summary(matched,len(scanned_ids),warnings,question,checked_projects,checked_watchlists)
            # Compact, authoritative numerical snapshot comes first; generic
            # source excerpts remain representative evidence, not the denominator.
            summary["excerpt"]=(f"Sentiment distribution from {metrics['matched']} deduplicated matching captured conversations; "
                f"{metrics['classified']} classified; " + "; ".join(k+": "+str(v) for k,v in metrics["counts"].items())+
                f"; unclassified: {metrics['unclassified']}; conflicting: {metrics['conflicting']}; saved labels: {metrics['saved_labels']}; "
                f"temporary AI labels: {metrics['transient_labels']}; period: {period}; "
                f"projects: {checked_projects}; watchlists: {checked_watchlists}; examined: {len(scanned_ids)}; partial: {bool(warnings)}. "
                "Not a representative opinion poll. Duplicate captures grouped; classifications from latest saved assessments or transient analysis, not legal findings.")[:2200]
            summary["sentiment_metrics"]=metrics
            summary["monitoring_stats"]={"matched_groups":len(matched),"projects":checked_projects,"watchlists":checked_watchlists,"scanned_records":len(scanned_ids),"partial":bool(warnings)}
            summary.pop("chart_metrics",None)
            summary["reason"]="Sentiment calculated from authorized deduplicated captured records; only usable classifications enter the denominator."
            rows.insert(0,summary)
        return rows,list(dict.fromkeys(warnings))
    if matched:
        rows.insert(0, _summary(matched, len(scanned_ids), warnings, question, checked_projects, checked_watchlists))
        if mixed:
            rows[0]["monitoring_stats"]={"matched_groups":len(matched),"projects":checked_projects,
                "watchlists":checked_watchlists,"scanned_records":len(scanned_ids),
                "flagged_groups":sum(r["flagged"] for r in matched),
                "relevant_groups":sum(r["relevant"] for r in matched),"partial":bool(warnings)}
        # Context and representative IDs preserve traceability. A keyword list
        # is a configured monitoring query, not proof a post matches it.
        keyword_groups=[]
        for project in projects:
            label="Project: "+str(project.get("name") or project["id"])
            if not any(label in row["projects"] for row in chosen):continue
            keywords=_labels(project.get("primary_keywords"))+_labels(project.get("secondary_keywords"))
            if keywords:keyword_groups.append(label+": "+", ".join(keywords[:6]))
        if keyword_groups:
            rows[0]["section"]=("Configured monitoring keywords (not verified findings): "+"; ".join(keyword_groups))[:500]
    else:
        warnings.append(f"No matching saved monitoring posts; {checked_projects} authorized project(s), "
                        f"{checked_watchlists} watchlist(s) yielded pages; {len(scanned_ids)} distinct saved records examined.")
    if PROFILE_REQUEST.search(question) and not missing_scope and not explicit_ids and not requested_formal:
        for item in [*projects, *watchlists]:
            is_project = item in projects
            label = ("Project: " if is_project else "Watchlist: ") + str(item.get("name") or item["id"])
            if selected_contexts and label not in selected_contexts:
                continue
            if search_terms and not any(t in _norm(label) for t in search_terms):
                continue
            if is_project:
                if not re.search(r"\b(?:keywords?|kata kunci)\b", question, re.I):
                    continue
                detail = "Configured monitoring keywords: " + ", ".join(_labels(item.get("primary_keywords")) + _labels(item.get("secondary_keywords")))
            else:
                if not re.search(r"\b(?:accounts?|akun|akaun|profiles?|profil)\b", question, re.I):
                    continue
                registered = [a for a in accounts if str(a.get("watchlist_id")) == str(item["id"])]
                detail = "Registered account associations (not verified personal authorship): " + "; ".join(
                    f"{a.get('platform','')} {a.get('handle','')} {a.get('url','')}" for a in registered)
                if not registered:
                    detail += "none returned."
            rows.append(make(("RADAR-PROJECT-" if is_project else "RADAR-WATCHLIST-") + str(item["id"]),
                             "SAVED_RADAR_PROFILE", label, detail + "\nConfiguration only; not evidence of monitoring findings or violations."))
            if len(rows) >= MAX_EXAMPLES + 10:
                break
    # Preserve existing officer-reviewed intelligence support; never silently
    # use old legal-library pages for a question without a KD reference.
    try:
        formal = []
        formal_rows = _read(db, lambda: list_intelligence(db, grant)) if requested_formal or rows or not RADAR_REQUEST.search(question) else []
        for item in formal_rows:
            rid = str(getattr(item, "intelligence_id", "") or "")
            content = str(getattr(item, "original_content", "") or "")
            title = str(getattr(item, "title", "") or "")
            rank = score(question, title + " " + content)
            if rid and (rid.upper() in requested_formal or (not requested_formal and not explicit_ids and search_terms and rank)):
                formal.append((rank, make(rid, "SAVED_INTELLIGENCE", title or rid, content or title,
                    getattr(item, "source_url", ""), getattr(item, "publication_datetime", "") or getattr(item, "publication_date", ""),
                    review=getattr(item, "verification_status", "") or getattr(item, "review_status", ""))))
        rows.extend(s for _, s in sorted(formal, key=lambda pair: pair[0], reverse=True)[:8])
    except Exception:
        warnings.append("Authorized reviewed intelligence could not be read.")
    return rows, list(dict.fromkeys(warnings))
