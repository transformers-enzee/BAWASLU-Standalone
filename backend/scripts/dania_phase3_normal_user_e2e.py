"""Live Phase-3 normal-user DANIA HTTP behaviour checks on a disposable database.

Public WWW packets were retrieved and READ independently earlier in this QA
workflow. No production credentials, private records, Knowledge Depository,
SmartRadar, or application deployments are touched.
"""
import json
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import User,AccessGrant
from app.dania import api,state


ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"dania-live-qa-results"
FALLBACKS=("I could not verify the answer's claims",
           "A source-verified BAWASLU answer could not be completed",
           "I could not verify the answer against its cited sources",
           "Official BAWASLU sources were sought",
           "The available verified WWW evidence does not support",
           "I could not read relevant public sources")


def citation_ids(body):
    return list(dict.fromkeys(re.findall(
        r"\[\[([A-Z0-9:_-]{3,80})\]\]",body or "")))


def classify(response):
    answer=response.get("answer") or {}
    body=str(answer.get("body") or "")
    trail=response.get("research_trail") or {}
    verified=trail.get("semantic_citation_audit") or {}
    return {
        "status":response.get("synthesis_status"),"word_count":len(body.split()),
        "fallback":any(body.startswith(f) for f in FALLBACKS),
        "body":body,"citation_ids":citation_ids(body),
        "citation_verification":verified,
        "claim_source_audit":trail.get("claim_source_audit"),
        "official_answer_gate":trail.get("official_answer_gate"),
        "public_status":trail.get("public_status"),
        "read_public_count":trail.get("read_public_count"),
        "attachment_count":trail.get("attachment_count"),
        "sources":trail.get("sources",[]),
        "saved_chat_id":response.get("saved_chat_id"),
        "save_status":response.get("save_status")
    }


def run():
    assert os.getenv("OPENAI_API_KEY",""),"Authorized QA LLM credential missing"
    inputs=json.loads((OUT/"inputs.json").read_text())
    public=[dict(x) for x in inputs["sources"].get("phase3_bawaslu_www",[])
            if x.get("read_status")=="READ" and x.get("excerpt") and x.get("id")]
    international=[dict(x) for x in inputs["sources"].get("08_international_www",[])
                   if x.get("read_status")=="READ" and x.get("excerpt") and x.get("id")]
    assert public,"No independently READ question-matched BAWASLU public WWW packet"
    os.environ["BAWASLU_DANIA_ENABLED"]="true"
    os.environ["BAWASLU_DANIA_KNOWLEDGE_ENABLED"]="false"
    os.environ["OPENAI_DANIA_MODEL"]=inputs["model"]

    database=create_engine("sqlite://",connect_args={"check_same_thread":False},
                           poolclass=StaticPool)
    Base.metadata.create_all(database)
    results={"model":inputs["model"],"tests":[],"public_source_count":len(public),
             "international_source_count":len(international),
             "environment":"DISPOSABLE_QA_SQLITE",
             "response_generator":"restored_exact_Build_199_9",
             "replay_only_independently_READ_public_evidence":True}
    try:
        with Session(database) as db:
            officer=User(email="phase3-qa@example.invalid",full_name="Synthetic Phase 3 Officer",
                         password_hash="qa-only")
            db.add(officer);db.flush()
            db.add(AccessGrant(user_id=officer.id,access_role="National Analyst",
                geographic_scope="Nationwide",province="",
                permissions_json=json.dumps({"view_intelligence":True}),status="Active"))
            db.commit();db.refresh(officer)
            app=FastAPI()
            app.include_router(api.router)
            app.dependency_overrides[api.current_user]=lambda:officer
            app.dependency_overrides[api.get_db]=lambda:db
            calls=[]
            def replay(question,*args,**kwargs):
                q=str(question or "")
                if "international observation" in q.casefold() or "osce" in q.casefold():
                    rows=international
                    category="international_www"
                elif "neighbor's message" in q.casefold():
                    rows=[]
                    category="general_no_evidence"
                else:
                    rows=public
                    category="bawaslu_www"
                calls.append({"category":category,"source_count":len(rows)})
                return {"status":"READ_SOURCES_AVAILABLE" if rows else "NO_READABLE_SOURCES",
                    "sources":[dict(x) for x in rows],"read_count":len(rows),
                    "source_reader_verified":bool(rows),
                    "attempts":[{"phase":"replayed independently READ public QA packet",
                                 "status":"READ_SOURCES_AVAILABLE" if rows else "NOT_READABLE"}],
                    "as_of":"2026-12-22T00:00:00Z","dimensions":[],
                    "coverage":[],"evidence_intent":"GENERAL"}

            def ask(client,kind,q,conversation_id=None):
                cid=conversation_id or str(uuid.uuid4())
                response=client.post("/api/dania-ai/chat",json={
                    "conversationId":cid,"question":q,
                    "mode":"GENERAL_RESEARCH","sourceMode":"WEB_ONLY"})
                assert response.status_code==200,(kind,response.status_code,
                                                  response.text[:1200])
                data=response.json()
                result=classify(data)
                assert result["body"],kind+" empty response"
                assert result["save_status"]=="SAVED",kind+" save failed"
                result["kind"]=kind
                result["question"]=q
                result["conversation_id"]=cid
                results["tests"].append(result)
                return result

            with TestClient(app) as client,patch.object(api.web,"research",replay):
                general=ask(client,"general_natural_reasoning",
                    "I received a neighbor's message about a recurring community "
                    "problem. How can I respond constructively and respectfully, "
                    "explain what I can and cannot promise, and propose practical "
                    "next steps without inventing evidence?")
                # A general conceptual question must not become a hard citation
                # fallback merely because the public web has no matching page.
                assert not general["fallback"],"GENERAL_QUESTION_UNNECESSARY_FALLBACK"

                official=ask(client,"bawaslu_public_www",
                    "Explain the difference between a reported election "
                    "violation and a verified finding in BAWASLU oversight. "
                    "Cite relevant independently readable official pages.")

                follow=ask(client,"bawaslu_persisted_followup",
                    "Regarding your previous answer, explain the safeguards "
                    "needed before treating an allegation as verified. "
                    "Keep each public-source citation beside the supported "
                    "claim and identify what the sources do not establish.",
                    official["conversation_id"])
                assert follow["saved_chat_id"]==official["saved_chat_id"]
                row=client.get("/api/dania-ai/saved/"+official["saved_chat_id"])
                assert row.status_code==200 and row.json()["message_count"]==4
                assert row.json()["messages"][3]["data"]["answer"]["body"]==follow["body"]
                results["persisted_public_followup"]={"status":"PASS",
                     "messages":4,"same_chat":True,
                     "citation_ids_first":official["citation_ids"],
                     "citation_ids_followup":follow["citation_ids"]}

                international_case=ask(client,"international_www",
                    "In international observation guidance such as OSCE/ODIHR, "
                    "how are impartiality and transparent evidence collection "
                    "described? Distinguish international guidance from "
                    "binding Indonesian election law, and cite what the read "
                    "pages actually support.")

                difficult=ask(client,"difficult_retrieval",
                    "Does the publicly readable BAWASLU material establish "
                    "a mandatory 48-hour final-resolution deadline for every "
                    "incomplete election complaint? If the inspected text "
                    "does not establish that exact rule, explain the evidence "
                    "limitation instead of inventing a legal requirement.")

                results["replayed_research_calls"]=calls
    finally:
        state.storage.STORES.clear()
        database.dispose()
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/"phase3_normal_user_http.json").write_text(
            json.dumps(results,ensure_ascii=False,indent=2))
    cases={r["kind"]:r for r in results["tests"]}
    issues=[]
    official=cases.get("bawaslu_public_www") or {}
    if (official.get("fallback") or not official.get("citation_ids")
            or official.get("word_count",0)<90):
        issues.append("BAWASLU_INITIAL_ANSWER_NOT_USEFULLY_CITED")
    follow=cases.get("bawaslu_persisted_followup") or {}
    if follow.get("fallback") or not follow.get("citation_ids"):
        issues.append("PERSISTED_PUBLIC_FOLLOWUP_LOST_CITATIONS")
    international_primary=[]
    for source in international:
        host=(urlsplit(str(source.get("resolved_url") or source.get("url")
                       or "")).hostname or "").lower()
        description=(str(source.get("title") or "")+" "+
                     str(source.get("excerpt") or "")).lower()
        if ((host=="osce.org" or host.endswith(".osce.org"))
                and "observ" in description):
            international_primary.append(source)
    if not international_primary:
        issues.append("OSCE_ODIHR_PRIMARY_PAGES_NOT_READ")
    intl=cases.get("international_www") or {}
    if international_primary and (intl.get("fallback") or not intl.get("citation_ids")):
        issues.append("INTERNATIONAL_ANSWER_NOT_SOURCE_SUPPORTED")
    results["acceptance_issues"]=issues
    results["international_primary_read_count"]=len(international_primary)
    (OUT/"phase3_normal_user_http.json").write_text(
        json.dumps(results,ensure_ascii=False,indent=2))
    print("DANIA_PHASE3_HTTP_SUMMARY="+json.dumps({
        "status":"PASS" if not issues else "NOT_READY_FOR_MANUAL_QA",
        "acceptance_issues":issues,
        "cases":[{"kind":r["kind"],"synthesis":r["status"],
             "words":r["word_count"],"fallback":r["fallback"],
             "verified_citations":r["citation_verification"].get("verified_attributions",0)}
             for r in results["tests"]],
        "replayed_public_source_count":len(public),
        "international_source_count":len(international),
        "international_primary_read_count":len(international_primary)
    },ensure_ascii=False))
    if issues:
        raise AssertionError("Phase 3 real-response acceptance failed: "+", ".join(issues))


if __name__=="__main__":
    run()
