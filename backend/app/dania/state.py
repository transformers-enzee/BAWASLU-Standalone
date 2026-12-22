"""DANIA AI owner-scoped, permission-bound conversation store.

Independent namespace on the existing short-lived, in-process attachment cache.
The conversation can switch modes without changing its identity. This is an
evaluation store, not durable or multi-worker safe; no history migration.
"""
import copy
import json
import re
from fastapi import HTTPException
from app.dania import attachments as storage

MAX_TURNS=50
MAX_HISTORY_CHARS=18000


def owner(user):
    return "dania:"+str(user.id)


def fingerprint(grant):
    return json.dumps({
        "role":grant.get("role"),"status":grant.get("status"),
        "geographic_scope":grant.get("geographic_scope"),
        "province":grant.get("province"),"province_code":grant.get("province_code"),
        "regency_city":grant.get("regency_city"),"regency_city_code":grant.get("regency_city_code"),
        "permissions":grant.get("permissions")
    },sort_keys=True,default=str)


def conversation(user,conversation_id,grant,create=False):
    key=owner(user)
    with storage.LOCK:
        record=storage.session(key,conversation_id,grant,create)
        if record is None:return None
        fp=fingerprint(grant)
        existing=record.get("dania_scope")
        if existing and existing!=fp:
            storage.clear(key,conversation_id,grant)
            raise HTTPException(403,"Your permissions changed. Start a new DANIA AI conversation.")
        record.setdefault("dania_scope",fp)
        record.setdefault("dania_turns",[])
        return record



def restore(user,conversation_id,grant,saved_turns):
    """Rebuild only the bounded working context from durable turns.

    The saved snapshot is viewable, but previously uploaded file contents and
    internal saved records are NOT reintroduced as trusted model context.
    """
    key=owner(user)
    with storage.LOCK:
        try:storage.clear(key,conversation_id,grant)
        except HTTPException:
            # Clearing a stale in-process cache must not prevent a safe
            # public-only saved chat from reopening under current access.
            pass
        record=conversation(user,conversation_id,grant,True)
        restored=[]
        for source in saved_turns[-MAX_TURNS:]:
            t=copy.deepcopy(source)
            t["restored_from_saved"]=True
            restored.append(t)
        record["dania_turns"]=restored
        # The saved-open path checks exact-version authorization before restore.
        private={t["turn_id"]:copy.deepcopy(t["private_context"])
                 for t in restored if t.get("private_knowledge") and t.get("private_context")}
        if private:
            record["dania_private_context"]=dict(list(private.items())[-8:])
            last=restored[-1]
            if last["turn_id"] in private:record["dania_private_active"]=last["turn_id"]
        return len(restored)

def remove_conversation(user,conversation_id,grant):
    conversation(user,conversation_id,grant,False)
    return storage.clear(owner(user),conversation_id,grant)


def add_turn(user,conversation_id,grant,turn):
    with storage.LOCK:
        state=conversation(user,conversation_id,grant,True)
        state["dania_turns"].append(copy.deepcopy(turn))
        state["dania_turns"]=state["dania_turns"][-MAX_TURNS:]
        return len(state["dania_turns"])


def history_turns(user,conversation_id,grant):
    state=conversation(user,conversation_id,grant,False)
    return copy.deepcopy(state.get("dania_turns",[])) if state else []


def turns(user,conversation_id,grant):
    # Ordinary reasoning, export and response actions cannot consume document history.
    return [t for t in history_turns(user,conversation_id,grant) if not t.get("private_knowledge")]


def get_turn(user,conversation_id,grant,turn_id):
    for t in reversed(turns(user,conversation_id,grant)):
        if t["turn_id"]==turn_id:return t
    raise HTTPException(404,"DANIA AI answer was not found or has expired")


def attachments_for(user,conversation_id,grant):
    conversation(user,conversation_id,grant,False)
    return storage.evidence(owner(user),conversation_id,grant)


def add_file(user,conversation_id,grant,name,raw):
    conversation(user,conversation_id,grant,True)
    return storage.add_file(owner(user),conversation_id,grant,name,raw)


def add_link(user,conversation_id,grant,url):
    conversation(user,conversation_id,grant,True)
    return storage.add_link(owner(user),conversation_id,grant,url)


def attachment_list(user,conversation_id,grant):
    conversation(user,conversation_id,grant,False)
    return storage.list_items(owner(user),conversation_id,grant)


def remove_file(user,conversation_id,grant,aid):
    conversation(user,conversation_id,grant,False)
    return storage.remove(owner(user),conversation_id,grant,aid)


def filter_evidence(rows,source_mode,current_att_ids):
    """A Web-only answer cannot inherit earlier private SmartRadar evidence."""
    out=[]
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or not r.get("id"):continue
        kind=str(r.get("type") or "")
        if source_mode=="WEB_ONLY" and (
            kind.startswith("SAVED_") or r.get("basis")=="FIXED_SAVED_SNAPSHOT"):
            continue
        if source_mode=="SMARTRADAR_ONLY" and kind.startswith("PUBLIC_"):
            continue
        if kind.startswith("ATTACHMENT_") and r["id"] not in current_att_ids:
            continue
        if r["id"] not in seen:
            seen.add(r["id"]);out.append(r)
    return out


def attachment_lineage(old_sources,valid_attachment_ids,current_sources=None):
    """Only freshly reattached identical sections can restore PDF provenance.

    Old saved file text is never reused as evidence; the currently parsed
    attachment is required, under the same owner/session and permission scope.
    """
    active=[r for r in (current_sources or []) if isinstance(r,dict)
            and r.get("read_status")=="READ"
            and str(r.get("type") or "").startswith("ATTACHMENT_")]
    by_fingerprint={(r.get("section_sha256"),r.get("title")):r["id"]
                    for r in active if r.get("section_sha256") and r.get("title")}
    current_ids={r["id"] for r in active}
    mapped={}
    for row in old_sources or []:
        if not isinstance(row,dict):continue
        sid=row.get("id")
        if not sid or not str(row.get("type") or "").startswith("ATTACHMENT_"):continue
        if sid in valid_attachment_ids and sid in current_ids:
            mapped[sid]=sid
        else:
            key=(row.get("section_sha256"),row.get("title"))
            if key[0] and key in by_fingerprint:mapped[sid]=by_fingerprint[key]
    return mapped


def attachments_current(old_sources,valid_attachment_ids,current_sources=None):
    mapping=attachment_lineage(old_sources,valid_attachment_ids,current_sources)
    # Legacy direct callers provide IDs only and must retain the prior behavior.
    if current_sources is None:
        return all(not str(row.get("type") or "").startswith("ATTACHMENT_")
                   or row.get("id") in valid_attachment_ids for row in (old_sources or [])
                   if isinstance(row,dict))
    return all(not str(row.get("type") or "").startswith("ATTACHMENT_")
               or row.get("id") in mapping for row in (old_sources or [])
               if isinstance(row,dict))


def _remap_answer_citations(value,mapping):
    if not mapping:return str(value or "")
    return re.sub(r"\[\[([A-Z0-9:_-]{3,80})\]\]",
        lambda match:"[["+mapping.get(match.group(1),match.group(1))+"]]",
        str(value or ""))


def history_context(prior,source_mode,valid_attachment_ids,current_sources=None):
    """Never launder old internal AI answers into Web-only synthesis."""
    summaries=[]
    remaining=MAX_HISTORY_CHARS
    for t in reversed(prior[-7:]):
        # Saved private sources must be re-retrieved under current permissions
        # before they can support new synthesis.
        if t.get("restored_from_saved") and (
            t.get("used_saved") or
            (current_sources is None and any(
                str(x.get("type") or "").startswith("ATTACHMENT_")
                for x in t.get("sources",[]) if isinstance(x,dict))) or
            not attachments_current(
                t.get("sources",[]),valid_attachment_ids,current_sources)):
            continue
        if source_mode=="WEB_ONLY" and t.get("used_saved"):
            continue
        if source_mode=="SMARTRADAR_ONLY" and t.get("used_public"):
            continue
        old_sources=filter_evidence(t.get("sources",[]),source_mode,valid_attachment_ids)
        if not attachments_current(t.get("sources",[]),
                                   valid_attachment_ids,current_sources):
            # A removed file must not survive as an AI-written paraphrase.
            continue
        mapping=attachment_lineage(t.get("sources",[]),
                                   valid_attachment_ids,current_sources)
        answer=t.get("answer") or {}
        excerpt=_remap_answer_citations(str(answer.get("body") or "")[:2500],mapping)
        detail={"question":str(t.get("question") or "")[:1000],
                "answer":excerpt,
                "draft":str(answer.get("draft") or "")[:2300],
                "open_questions":[str(x)[:220] for x in (answer.get("open_questions") or [])[:4]],
                "comparison":(answer.get("table") or {}).get("rows",[])[:6],
                "mode":t.get("mode"),
                "source_ids":list(dict.fromkeys([r["id"] for r in old_sources]+list(mapping.values())))[:12]}
        size=len(json.dumps(detail,ensure_ascii=False))
        if size>remaining:break
        remaining-=size
        summaries.append(detail)
    return list(reversed(summaries))


def latest_relevant(prior,source_mode,valid_attachment_ids,current_sources=None):
    for t in reversed(prior):
        if t.get("restored_from_saved") and (
            t.get("used_saved") or
            (current_sources is None and any(
                str(x.get("type") or "").startswith("ATTACHMENT_")
                for x in t.get("sources",[]) if isinstance(x,dict))) or
            not attachments_current(
                t.get("sources",[]),valid_attachment_ids,current_sources)):
            continue
        if source_mode=="WEB_ONLY" and t.get("used_saved"):continue
        if source_mode=="SMARTRADAR_ONLY" and t.get("used_public"):
            # A transform may use earlier original words, but cannot treat
            # public findings as SmartRadar-only sourced evidence.
            continue
        if not attachments_current(t.get("sources",[]),
                                   valid_attachment_ids,current_sources):
            continue
        return t
    return None


# Private context is isolated from ordinary reasoning and shared history.
def remember_private(user,conversation_id,grant,turn_id,version_id,question,findings,*,web_enrichment_blocked=False,web_topic=None,prior=None):
    if not conversation_id:return
    with storage.LOCK:
        record=conversation(user,conversation_id,grant,True)
        history=record.setdefault("dania_private_context",{})
        prior=prior or {}
        current=[f["text"][:400] for f in findings if f.get("group")=="DOCUMENTS" or (f.get("group")=="COMPARISON" and any(e.get("id","").startswith("D") for e in f.get("evidence",[])))][:8]
        history[turn_id]={"turn_id":turn_id,"version_id":version_id,"question":question[:600],
            "anchor_question":prior.get("anchor_question") or prior.get("question") or question[:600],
            "anchor_findings":prior.get("anchor_findings") or prior.get("findings") or current,
            "web_enrichment_blocked":bool(web_enrichment_blocked),"web_topic":web_topic,
            "findings":current or prior.get("findings",[])}
        while len(history)>8:history.pop(next(iter(history)))
        record["dania_private_active"]=turn_id

def private_context(user,conversation_id,grant,turn_id=None):
    if not conversation_id:return None
    with storage.LOCK:
        record=conversation(user,conversation_id,grant,False)
        if not record:return None
        key=turn_id or record.get("dania_private_active")
        return copy.deepcopy(record.get("dania_private_context",{}).get(key))

def clear_private_active(user,conversation_id,grant):
    if not conversation_id:return
    with storage.LOCK:
        record=conversation(user,conversation_id,grant,False)
        if record:record.pop("dania_private_active",None)
