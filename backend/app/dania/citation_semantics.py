"""Post-synthesis semantic citation alignment for DANIA general public research.

This is NOT a DANIA prompt or replacement answer generator. Reuses the
existing strict claim_evidence reviewer and structured schema. Verifies exact
READ source quotations before annotating claims. Fails closed on every error.
"""
import hashlib
import re
from . import claim_evidence, research_budget as budget
from app.unified_ai.web import safe_url

_TAG=re.compile(r"\[\[([A-Z0-9:_-]{3,80})\]\]")
_SRC_HEADER=re.compile(r"^\s*(?:#{1,5}\s+|\*\*)?(?:sources|references|sumber|rujukan)(?:\s*:|\*\*)?\s*$",re.I)
_HEADING=re.compile(r"^\s*(?:#{1,5}\s+|[*]{2})")
_WORD=re.compile(r"[^\W_]{3,}",re.UNICODE)
_STOP=set("the and for from that this with into their about also these those under are have were where will "
          "bawaslu official public evidence source report reports election elections documents uploaded "
          "claim claims document officer officers according must should".split())
_BREAK=re.compile(r"(?<=[.!?])(\s+)(?=[A-Z*])")
_PDF=re.compile(r"\b(?:synthetic|fictional|uploaded|attached|training|internal|pdf|test note)\b",re.I)
_WEB=re.compile(r"\b(?:official|public|legal|law|regulation|peraturan|perbawaslu|www)\b",re.I)

# Bilingual discovery hints rank candidate READ passages; they never prove a
# claim. Only the existing independent semantic reviewer may approve a cite.
_BILINGUAL={
    "complaint":("lapor","laporan","pengaduan","pelapor"),
    "complaints":("lapor","laporan","pengaduan","pelapor"),
    "reporting":("lapor","laporan","pelaporan"),
    "reported":("laporan","dilaporkan","dugaan"),
    "allegation":("dugaan","laporan","temuan"),
    "allegations":("dugaan","laporan","temuan"),
    "alleged":("dugaan","diduga","laporan"),
    "finding":("temuan","hasil","kajian","putusan"),
    "findings":("temuan","hasil","kajian","putusan"),
    "confirmed":("terbukti","diputus","ditetapkan"),
    "verified":("verifikasi","terbukti","hasil","kajian"),
    "violation":("pelanggaran","dugaan"),
    "violations":("pelanggaran","dugaan"),
    "oversight":("pengawasan","pengawas"),
    "supervision":("pengawasan","pengawas"),
    "screening":("kajian","syarat","pemeriksaan"),
    "verify":("verifikasi","klarifikasi"),
    "verification":("verifikasi","klarifikasi"),
    "clarification":("klarifikasi",),
    "formal":("formal",),
    "substantive":("materiil",),
    "law":("peraturan","undang"),
    "regulation":("peraturan",),
    "evidence":("bukti","informasi"),
    "procedure":("tata","cara","mekanisme","prosedur"),
    "process":("tata","cara","prosedur")
}


def _text_words(value):
    return {s.casefold() for s in _WORD.findall(_TAG.sub("",str(value or "")))
            if s.casefold() not in _STOP}


def _sources(rows,permitted_ids=None):
    """Candidates were actually READ and in the model-delivered packet."""
    eligible={}
    for row in rows:
        if not isinstance(row,dict):continue
        sid=row.get("id")
        if (not isinstance(sid,str) or not sid or sid in eligible
                or permitted_ids is not None and sid not in permitted_ids
                or row.get("duplicate_of") or not str(row.get("excerpt") or "").strip()):
            continue
        typ=str(row.get("type") or "")
        if typ.startswith("PUBLIC_"):
            if not claim_evidence._eligible(row):continue
        elif typ in ("ATTACHMENT_PDF","ATTACHMENT_DOCX","ATTACHMENT_TXT"):
            if (row.get("read_status")!="READ" or
                    row.get("basis")!="OFFICER_UPLOADED_UNVERIFIED"):
                continue
        elif typ=="ATTACHMENT_PUBLIC_LINK":
            if (row.get("read_status")!="READ" or
                    not safe_url(str(row.get("url") or ""))):continue
        else:continue
        eligible[sid]=row
    return eligible


def _claims(body):
    """Return exact source spans without changing original answer wording."""
    pieces=[];source_section=False;context=""
    for raw in body.splitlines(keepends=True):
        line=raw.rstrip("\r\n");ending=raw[len(line):]
        if _SRC_HEADER.fullmatch(line.strip()):source_section=True
        if source_section or not line.strip() or line.lstrip().startswith(("~~~",chr(96)*3,"|",">")):
            pieces.append((raw,None,context));continue
        if _HEADING.match(line):
            context=line
            pieces.append((raw,None,context));continue
        segments=_BREAK.split(line)
        combined=[]
        for i,part in enumerate(segments):
            if i%2:
                combined.append((part,None,context));continue
            words=_text_words(part)
            # Existing inline citations are preserved, never overwritten.
            if _TAG.search(part) or len(words)<5 or len(part)<38 or "http" in part:
                combined.append((part,None,context))
            else:combined.append((part,part,context))
        for i,(txt,claim,scope) in enumerate(combined):
            if i==len(combined)-1:txt+=ending
            pieces.append((txt,claim,scope))
    return pieces


def _rank(claim,context,eligible,model_selected):
    words=_text_words(claim)
    requested={w for w in words if len(w)>3}
    for term in list(words):
        requested.update(_BILINGUAL.get(term,()))
    nums=claim_evidence._number_keys(claim)
    context_pdf=bool(_PDF.search(context)) and not bool(_WEB.search(context))
    context_web=bool(_WEB.search(context)) and not bool(_PDF.search(context))
    own_pdf=bool(_PDF.search(claim)) and not bool(_WEB.search(claim))
    own_web=bool(_WEB.search(claim)) and not bool(_PDF.search(claim))
    scored=[]
    for sid,row in eligible.items():
        is_pdf=str(row.get("type") or "").startswith(("ATTACHMENT_PDF","ATTACHMENT_DOCX","ATTACHMENT_TXT"))
        if (context_pdf or own_pdf) and not (context_web or own_web) and not is_pdf:continue
        if (context_web or own_web) and not (context_pdf or own_pdf) and is_pdf:continue
        if nums and not nums.issubset(claim_evidence._number_keys(row.get("excerpt") or "")):
            continue
        source_terms=_text_words(str(row.get("title") or "")+" "+str(row.get("excerpt") or ""))
        overlap=len(requested&source_terms)
        if overlap<1 and len(eligible)>6 and not is_pdf:continue
        score=(min(overlap,12),int(sid in model_selected),int(is_pdf and (context_pdf or own_pdf)))
        scored.append((score,sid,row))
    scored.sort(key=lambda x:x[0],reverse=True)
    return [(sid,row) for _,sid,row in scored[:3]]


def _relevant_read_window(excerpt,claim,limit=1500):
    """Send an unmodified bounded window of a READ passage to the reviewer."""
    excerpt=str(excerpt or "")
    if len(excerpt)<=limit:return excerpt
    words=_text_words(claim)
    for term in list(words):
        words.update(_BILINGUAL.get(term,()))
    matches=[]
    lowered=excerpt.casefold()
    for word in words:
        if len(word)<4:continue
        hit=lowered.find(word)
        if hit>=0:matches.append(hit)
    center=min(matches) if matches else 0
    start=max(0,min(center-240,len(excerpt)-limit))
    return excerpt[start:start+limit]


def _exact_verified_quote(quote,source):
    return claim_evidence._check_quote(quote,source)


def refine(answer,sources,cfg,credentials,*,reviewer=None,permitted_ids=None):
    """Attach only independently verified citations; never rewrite model prose.

    Reviewer uses existing strict claim_evidence._SYSTEM and _SCHEMA.
    Raw quotes stay in-memory; durable trace stores hashes and source metadata.
    """
    output=dict(answer or {})
    body=str(output.get("body") or "")
    key=credentials[0] if credentials else ""
    info={"result":"NO_VERIFIED_PARAPHRASES","candidates_tested":0,
          "verified_attributions":0,"claims_considered":0,
          "claims_unattributed":0,"model_prompt_modified":False,
          "source_ids_are_not_proof":True,"attributions":[]}
    if not body or not (key or reviewer):
        info["result"]="REVIEWER_UNAVAILABLE" if body else "EMPTY_ANSWER"
        return output,info
    eligible=_sources(sources,permitted_ids)
    if not eligible:
        info["result"]="NO_ELIGIBLE_READ_EVIDENCE"
        return output,info
    original_selected=set(output.get("source_ids") or [])
    pieces=_claims(body)
    # Cover each supported claim before spending the bounded review budget
    # on second/third candidates for earlier paragraphs. This changes only
    # candidate ordering, never the strict reviewer or support requirements.
    ranked_claims=[]
    for index,(text,claim,context) in enumerate(pieces):
        if not claim:continue
        info["claims_considered"]+=1
        ranked_claims.append((index,claim,_rank(
            claim,context,eligible,original_selected)))
    # A live request often has budget for one completed semantic-review
    # packet, not two. Prioritize a representative span from beginning to
    # end instead of sending 16 candidates and losing a late batch.
    # This only changes which READ candidates reach the strict verifier.
    selected_claims=ranked_claims
    if len(ranked_claims)>8:
        indexes=list(dict.fromkeys(round(i*(len(ranked_claims)-1)/7)
                                   for i in range(8)))
        selected_claims=[ranked_claims[i] for i in indexes]
    candidates=[]
    for depth in range(3):
        for index,claim,ranked in selected_claims:
            if len(candidates)>=8:break
            if depth>=len(ranked):continue
            sid,source=ranked[depth]
            candidates.append((index,claim,sid,source))
        if len(candidates)>=8:break
    if not candidates:
        info["claims_unattributed"]=info["claims_considered"]
        return output,info
    info["candidates_tested"]=len(candidates)
    entries=[{"index":n,"text":claim[:1800],
        "cited_sources":[{"id":sid,"title":str(source.get("title") or "")[:180],
            "url":str(source.get("resolved_url") or source.get("url") or ""),
            "passage":_relevant_read_window(source.get("excerpt"),claim)}]}
        for n,(_,claim,sid,source) in enumerate(candidates)]
    if reviewer is None:
        from .knowledge import orchestrator
        reviewer=orchestrator._call
    # At most two compact, independently checked batches. Live QA proved
    # 12 claims x ~1900 excerpt characters frequently exceeded the
    # strict reviewer's response deadline; 8 x 1500 stays bounded while
    # still giving late answer paragraphs a chance of verification.
    # This changes capacity only, never source eligibility or the
    # existing strict reviewer's instructions.
    packets=[{"question":cfg.get("question",""),
              "language":cfg.get("response_language","English"),
              "claims":entries[i:i+8]} for i in range(0,len(entries),8)]
    limit=max(0,min(28,budget.request_remaining(cfg,32)-3))
    if limit<1:
        info["result"]="REVIEW_BUDGET_EXHAUSTED"
        info["claims_unattributed"]=info["claims_considered"]
        return output,info
    requests=[(claim_evidence._SYSTEM,packet,claim_evidence._SCHEMA,
               "dania_www_claim_source_review",credentials) for packet in packets]
    with budget.limit(limit):
        replies=budget.ordered(requests,lambda args:reviewer(*args),
            lambda _:None,limit,"DANIA citation-only semantic review")
    checks=[]
    valid_replies=0
    for response in replies:
        value=(response or {}).get("checks") if isinstance(response,dict) else None
        if isinstance(value,list):
            checks.extend(value)
            valid_replies+=1
    info["review_batches_completed"]=valid_replies
    info["review_batches_requested"]=len(packets)
    if not valid_replies:
        info["result"]="REVIEWER_UNAVAILABLE"
        info["claims_unattributed"]=info["claims_considered"]
        return output,info
    accepted={}
    for check in checks:
        if not isinstance(check,dict) or check.get("supported") is not True:continue
        index=check.get("index")
        if type(index) is not int or index<0 or index>=len(candidates):continue
        line,claim,sid,source=candidates[index]
        evidence=check.get("evidence")
        if not isinstance(evidence,list) or len(evidence)!=1:continue
        item=evidence[0]
        if not isinstance(item,dict) or item.get("source_id")!=sid:continue
        quote=item.get("quote")
        if not _exact_verified_quote(quote,source):continue
        if not claim_evidence._numbers_supported(claim,[source]):continue
        if line in accepted:continue
        accepted[line]=(sid,source,str(quote))
    rebuilt=[]
    for index,(raw,claim,_) in enumerate(pieces):
        if index not in accepted:
            rebuilt.append(raw);continue
        sid,source,quote=accepted[index]
        ending="\r\n" if raw.endswith("\r\n") else "\n" if raw.endswith("\n") else ""
        substantive=raw[:-len(ending)] if ending else raw
        rebuilt.append(substantive.rstrip()+f" [[{sid}]]"+ending)
        info["attributions"].append({
            "source_id":sid,"source_type":source.get("type"),
            "source_title":str(source.get("title") or "")[:160],
            "source_url":str(source.get("resolved_url") or source.get("url") or "")[:800],
            "source_section":str(source.get("section") or "")[:120],
            "source_sha256":hashlib.sha256(str(source.get("excerpt") or "").encode()).hexdigest(),
            "claim_sha256":hashlib.sha256(claim.strip().encode()).hexdigest(),
            "quote_sha256":hashlib.sha256(quote.encode()).hexdigest(),
            "verification":"existing_strict_reviewer_exact_quote"
        })
    output["body"]="".join(rebuilt)
    if accepted:
        from_body=list(dict.fromkeys(_TAG.findall(output["body"])))
        output["source_ids"]=list(dict.fromkeys(
            [*from_body,*(output.get("source_ids") or [])]))[:18]
    info["verified_attributions"]=len(accepted)
    info["claims_unattributed"]=max(0,info["claims_considered"]-len(accepted))
    info["result"]="VERIFIED" if accepted else "NO_VERIFIED_PARAPHRASES"
    return output,info
