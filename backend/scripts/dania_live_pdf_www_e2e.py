"""Isolated live DANIA HTTP multipart PDF + WWW + persistent follow-up QA.

Only a disposable SQLite DB, synthetic one-page PDF, independently READ public
WWW packet created earlier in the same QA run, and the scoped QA LLM credential.
Never calls Render, production databases, SmartRadar or Knowledge Depository.
"""
import io
import json
import os
import re
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import User,AccessGrant
from app.dania import api,state


ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"dania-live-qa-results"
CASE_PDF="DANIA_Synthetic_Complaint_Guidance.pdf"


def make_pdf():
    buffer=io.BytesIO()
    sheet=canvas.Canvas(buffer,pagesize=(595,842))
    text=[
        "Synthetic training note - QA fixture, not BAWASLU policy or law.",
        "A case officer should log complaint date, alleged incident, evidence source, review owner and unresolved questions.",
        "For incomplete evidence, mark the assessment pending and escalate for independent review rather than asserting guilt.",
        "Maintain a timestamped review history documenting the specific evidence examined.",
        "QA-PRIVATE-MARKER-ONLY: this test document is fictional and has no legal authority."
    ]
    for i,line in enumerate(text):
        sheet.setFont("Helvetica",9)
        sheet.drawString(30,790-i*43,line)
    sheet.showPage();sheet.save()
    return buffer.getvalue()


def evidence_ids(answer):
    return list(dict.fromkeys(re.findall(
        r"\[\[([A-Z0-9:_-]{3,80})\]\]",str(answer.get("body") or ""))))


def run():
    if not os.environ.get("OPENAI_API_KEY","").strip():
        raise RuntimeError("DANIA LIVE QA key missing; cannot perform live HTTP comparison")
    inputs=json.loads((OUT/"inputs.json").read_text())
    public=[dict(r) for r in inputs["sources"]["04_live_www"]
            if r.get("read_status")=="READ" and r.get("excerpt") and r.get("id")]
    assert public,"No independently read WWW sources available from live preparation"
    os.environ["BAWASLU_DANIA_ENABLED"]="true"
    os.environ["BAWASLU_DANIA_KNOWLEDGE_ENABLED"]="false"
    os.environ["OPENAI_DANIA_MODEL"]=inputs["model"]
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    output={"kind":"Live QA HTTP multipart, PDF+WWW, persisted follow-up",
            "model":inputs["model"],"public_source_count":len(public),
            "no_production_data":True,"stages":[]}
    try:
        with Session(engine) as db:
            officer=User(email="dania-live-qa@example.invalid",full_name="Synthetic QA Officer",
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
            research_queries=[]
            def available_public(question,*args,**kwargs):
                research_queries.append(str(question))
                assert "QA-PRIVATE-MARKER-ONLY" not in str(question)
                return {
                    "status":"READ_SOURCES_AVAILABLE","sources":[dict(r) for r in public],
                    "read_count":len(public),"source_reader_verified":True,
                    "attempts":[{"phase":"replayed independently READ WWW QA sources",
                                 "status":"READ_SOURCES_AVAILABLE"}],
                    "as_of":"2026-12-22T00:00:00Z","dimensions":[],"coverage":[],
                    "evidence_intent":"GENERAL"
                }
            cid=str(uuid.uuid4())
            with TestClient(app) as client,patch.object(api.web,"research",available_public):
                response=client.post("/api/dania-ai/upload",
                    data={"conversation_id":cid},
                    files={"file":(CASE_PDF,make_pdf(),"application/pdf")})
                assert response.status_code==200,(response.status_code,response.text[:900])
                uploaded=response.json()["attachment"]
                assert uploaded["kind"]=="DOCUMENT" and uploaded["sections_count"]>=1
                attachments=client.get("/api/dania-ai/attachments/"+cid)
                assert attachments.status_code==200
                assert attachments.json()["attachments"][0]["id"]==uploaded["id"]
                output["stages"].append({"stage":"multipart_pdf_upload","status":"PASS",
                    "http_status":response.status_code,"extracted_sections":uploaded["sections_count"],
                    "attachment_id":uploaded["id"]})
                first_question=(
                  "Based on the uploaded synthetic complaint PDF and official public "
                  "BAWASLU sources, explain how an officer should document an alleged "
                  "election violation. Clearly distinguish the fictional PDF training "
                  "recommendations from publicly verifiable legal procedures and cite "
                  "the actual sources of specific claims.")
                req={"conversationId":cid,"question":first_question,
                     "mode":"GENERAL_RESEARCH","sourceMode":"WEB_ONLY"}
                response=client.post("/api/dania-ai/chat",json=req)
                assert response.status_code==200,(response.status_code,response.text[:1100])
                first=response.json()
                assert first["answer"]["body"],"Model-generated PDF+WWW answer was empty"
                assert first.get("research_trail",{}).get("read_public_count",0)>0,("Explicit PDF+WWW request skipped public retrieval",first.get("research_trail",{}).get("public_status"))
                assert first["save_status"]=="SAVED",first.get("save_error")
                sid=first["saved_chat_id"]
                assert sid
                refs=evidence_ids(first["answer"])
                pdf_ids=[r["id"] for r in state.attachments_for(officer,cid,api.grant_for(db,officer))]
                assert pdf_ids,"PDF excerpt absent from authenticated conversation"
                output["stages"].append({
                    "stage":"live_pdf_www_answer","status":"GENERATED","synthesis":first["synthesis_status"],
                    "words":len(first["answer"]["body"].split()),"answer":first["answer"],
                    "citations_inline":refs,"selected_source_ids":first["answer"].get("source_ids",[]),
                    "pdf_ids":pdf_ids,"citation_alignment":
                        first.get("research_trail",{}).get("citation_alignment",{}),
                    "read_public_sources":first.get("research_trail",{}).get("read_public_count",0),
                    "semantic_citation_audit":first.get("research_trail",{}).get("semantic_citation_audit",{}),
                    "saved_chat_id":sid})
                saved=client.get("/api/dania-ai/saved/"+sid)
                assert saved.status_code==200 and saved.json()["message_count"]==2
                assert saved.json()["messages"][1]["data"]["answer"]["body"]==first["answer"]["body"]
                output["stages"].append({"stage":"persistent_saved_first_turn","status":"PASS",
                                        "http_status":saved.status_code,"message_count":2})
                follow=(
                    "For the same uploaded document and the previously cited BAWASLU "
                    "public sources, how should officers handle incomplete evidence "
                    "without making an unsupported violation finding? Preserve "
                    "the distinction between fictional training guidance and official "
                    "legal rules; cite the relevant evidence.")
                active_before_follow=state.attachments_for(
                    officer,cid,api.grant_for(db,officer))
                cfg_for_follow=api.engine.validate(
                    {"conversationId":cid,"question":follow,
                     "mode":"GENERAL_RESEARCH","sourceMode":"WEB_ONLY"},
                    api.grant_for(db,officer))
                previous_before_follow=state.turns(
                    officer,cid,api.grant_for(db,officer))
                last_before=state.latest_relevant(
                    previous_before_follow,"WEB_ONLY",
                    {x["id"] for x in active_before_follow},active_before_follow)
                run_fresh=api.needs_tools(cfg_for_follow,last_before,active_before_follow)
                adaptive_gate=api.adaptive_www.applies(
                    cfg_for_follow,active_before_follow,run_fresh)
                output["stages"].append({
                    "stage":"pre_followup_evidence_diagnostics","status":"PASS",
                    "active_attachment_count":len(active_before_follow),
                    "prior_turns":len(previous_before_follow),
                    "prior_attachment_source_ids":sum(
                        str(x.get("type") or "").startswith("ATTACHMENT_")
                        for turn in previous_before_follow for x in turn.get("sources",[])),
                    "uses_fresh_retrieval":run_fresh,
                    "adaptive_claim_gate_eligible":adaptive_gate,
                    "source_reuse":last_before is not None})
                response=client.post("/api/dania-ai/chat",json={
                    "conversationId":cid,"question":follow,
                    "mode":"GENERAL_RESEARCH","sourceMode":"WEB_ONLY"})
                assert response.status_code==200,(response.status_code,response.text[:1100])
                second=response.json()
                assert second["answer"]["body"],"Follow-up model answer was empty"
                assert second["save_status"]=="SAVED" and second["saved_chat_id"]==sid
                output["stages"].append({
                    "stage":"live_persisted_followup","status":"GENERATED","synthesis":second["synthesis_status"],
                    "words":len(second["answer"]["body"].split()),"answer":second["answer"],
                    "citations_inline":evidence_ids(second["answer"]),
                    "selected_source_ids":second["answer"].get("source_ids",[]),
                    "citation_alignment":second.get("research_trail",{}).get("citation_alignment",{}),
                    "semantic_citation_audit":second.get("research_trail",{}).get("semantic_citation_audit",{}),
                    "claim_source_audit":second.get("research_trail",{}).get("claim_source_audit",{}),
                    "official_answer_gate":second.get("research_trail",{}).get("official_answer_gate",{}),
                    "read_public_sources":second.get("research_trail",{}).get("read_public_count",0),
                    "attachment_count":second.get("research_trail",{}).get("attachment_count",0),
                    "public_status":second.get("research_trail",{}).get("public_status")})
                saved=client.get("/api/dania-ai/saved/"+sid)
                assert saved.status_code==200 and saved.json()["message_count"]==4
                assert saved.json()["messages"][3]["data"]["answer"]["body"]==second["answer"]["body"]
                output["stages"].append({"stage":"persistent_saved_followup","status":"PASS",
                                        "http_status":saved.status_code,"message_count":4})
                assert len(research_queries)>=1,"PDF + WWW requests skipped WWW discovery path"
                # Saving answer/citations cannot silently persist raw user PDF bytes.
                stored=db.query(api.persistence.DANIASavedChat).filter_by(id=sid).first()
                assert stored,"Saved chat record missing"
                durable=json.loads(stored.turns_json)
                attachment_rows=[source for turn in durable
                    for source in turn.get("sources",[])
                    if str(source.get("type") or "").startswith("ATTACHMENT_")]
                assert attachment_rows,"Uploaded document provenance was not saved"
                for source in attachment_rows:
                    assert all(field not in source for field in
                        ("excerpt","text","sections","file_bytes","content")),(
                        "Raw uploaded document content must not enter durable source fields")
                    assert "QA-PRIVATE-MARKER-ONLY" not in json.dumps(source),(
                        "Raw PDF text leaked into durable attachment metadata")
                # A model-generated answer may legitimately quote the user's
                # uploaded synthetic PDF. That saved answer is not equivalent
                # to retaining original raw PDF bytes or source excerpts.
                assert all(not turn.get("attachment_content") for turn in durable)
                output["stages"].append({
                    "stage":"private_pdf_bytes_excluded_from_saved_chat",
                    "status":"PASS","attachment_source_rows_checked":len(attachment_rows),
                    "generated_answer_may_quote_uploaded_document":True})
                state.storage.STORES.clear()
                reopened=client.get("/api/dania-ai/saved/"+sid)
                assert reopened.status_code==200 and reopened.json()["message_count"]==4
                assert reopened.json()["messages"][3]["data"]["answer"]["body"]==second["answer"]["body"]
                att=client.get("/api/dania-ai/attachments/"+cid)
                assert att.status_code==200 and not att.json()["attachments"]
                output["stages"].append({"stage":"reopen_persisted_chats_without_raw_attachment",
                                        "status":"PASS","message_count":4,
                                        "must_reattach_document":True})
                # The original uploaded bytes were not persisted. Reattach
                # exactly the same PDF and use its freshly READ text, never a
                # saved model summary, to re-establish document provenance.
                fresh=client.post("/api/dania-ai/upload",
                    data={"conversation_id":cid},
                    files={"file":(CASE_PDF,make_pdf(),"application/pdf")})
                assert fresh.status_code==200,(fresh.status_code,fresh.text[:900])
                new_attachment=fresh.json()["attachment"]
                grant=api.grant_for(db,officer)
                current=state.attachments_for(officer,cid,grant)
                assert current and all(r.get("section_sha256") for r in current)
                previous=state.turns(officer,cid,grant)
                old_digests={r.get("section_sha256") for turn in previous
                             for r in turn.get("sources",[])
                             if r.get("type")=="ATTACHMENT_PDF"}
                assert old_digests and old_digests=={r["section_sha256"] for r in current}
                ctx=state.history_context(previous,"WEB_ONLY",
                                          {r["id"] for r in current},current)
                assert ctx and any(r["id"] in item.get("source_ids",[])
                                   for item in ctx for r in current)
                output["stages"].append({
                    "stage":"verified_same_document_reattachment","status":"PASS",
                    "sections":len(current),
                    "new_attachment_id":new_attachment["id"],
                    "old_citations_not_reused_as_live_file_ids":uploaded["id"]!=new_attachment["id"],
                    "historical_context_restored_with_fresh_source_ids":True})
                third_question=(
                    "Using the PDF I have reattached and the public evidence "
                    "cited in our previous exchange, explain how the case "
                    "officer should handle incomplete evidence. Distinguish "
                    "fictional training guidance from verified public law and "
                    "cite each supported claim. Do not invent a legal rule.")
                response=client.post("/api/dania-ai/chat",json={
                    "conversationId":cid,"question":third_question,
                    "mode":"GENERAL_RESEARCH","sourceMode":"WEB_ONLY"})
                assert response.status_code==200,(response.status_code,response.text[:1100])
                third=response.json()
                assert third["answer"]["body"] and third["save_status"]=="SAVED"
                assert third["saved_chat_id"]==sid
                assert third.get("research_trail",{}).get("attachment_count",0)>0
                output["stages"].append({
                    "stage":"live_persisted_pdf_followup_after_reattach",
                    "status":"GENERATED","synthesis":third["synthesis_status"],
                    "words":len(third["answer"]["body"].split()),
                    "answer":third["answer"],
                    "citations_inline":evidence_ids(third["answer"]),
                    "citation_alignment":third.get("research_trail",{}).get("citation_alignment",{}),
                    "semantic_citation_audit":third.get("research_trail",{}).get("semantic_citation_audit",{}),
                    "claim_source_audit":third.get("research_trail",{}).get("claim_source_audit",{}),
                    "attachment_count":third.get("research_trail",{}).get("attachment_count",0),
                    "read_public_sources":third.get("research_trail",{}).get("read_public_count",0),
                    "public_status":third.get("research_trail",{}).get("public_status")})
                complete=client.get("/api/dania-ai/saved/"+sid)
                assert complete.status_code==200 and complete.json()["message_count"]==6
                assert complete.json()["messages"][5]["data"]["answer"]["body"]==third["answer"]["body"]
                output["stages"].append({"stage":"persisted_pdf_followup_after_reattach",
                                         "status":"PASS","message_count":6})
                output["research_queries"]=research_queries
    finally:
        state.storage.STORES.clear()
        engine.dispose()
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/"e2e_pdf_www.json").write_text(json.dumps(output,ensure_ascii=False,indent=2))
    stage_by_name={row.get("stage"):row for row in output["stages"]}
    print("DANIA_E2E_SUMMARY="+json.dumps({
        "stages":[{"stage":x["stage"],"status":x["status"]} for x in output["stages"]],
        "public_source_count":len(public),
        "first_inline":len(stage_by_name.get("live_pdf_www_answer",{}).get("citations_inline",[])),
        "follow_inline":len(stage_by_name.get("live_persisted_followup",{}).get("citations_inline",[])),
        "reattached_follow_inline":len(stage_by_name.get("live_persisted_pdf_followup_after_reattach",{}).get("citations_inline",[])),
    },ensure_ascii=False))


if __name__=="__main__":run()
