"""Isolated live LLM comparison: historical DANIA Build 199.9 vs restoration.

Only synthetic PDF and public WWW sources. Never reads application credentials,
databases, officer material, production endpoints or saved SmartRadar records.
Actual OpenAI Responses API calls occur only when OPENAI_API_KEY is configured.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BASE="67d03251f431186f2e9e5eadd26247ed2596ddbc"
MODEL=os.getenv("DANIA_QA_MODEL","gpt-4.1-mini")
URL="https://api.openai.com/v1"
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"dania-live-qa-results"
CASES=[
 ("01_natural_reasoning","Explain how an independent public oversight body can handle citizen complaints fairly, from intake to resolution. Give a practical, well-reasoned explanation with exceptions and trade-offs."),
 ("02_no_statistics","Explain how a public agency should communicate uncertainty to citizens during a developing incident. Discuss practical wording, verification steps, escalation, and risks; no dataset has been supplied."),
 ("03_qualitative_comparison","Compare centralized and decentralized training for election observers. Discuss benefits, drawbacks and safeguards using qualitative reasoning, without inventing numerical findings."),
 ("04_live_www","Based on independently verified public sources, explain BAWASLU's main election supervision responsibilities and how alleged violations should be handled. Cite evidence, distinguish allegations from findings."),
 ("05_pdf_plus_www","Using the attached test policy PDF alongside the independently read public WWW sources, explain how an officer should document a public complaint, distinguishing internal test guidance from official law."),
 ("06_followup_context","Following the previous answer, revise the recommended escalation approach for a complaint that has incomplete evidence. Preserve the distinction between the attached test document and public legal guidance."),
 ("07_explicit_numerical","Using the fictional counts supplied in the attached test fixture only, calculate annual absolute changes and percentage changes for 2023 to 2025, and explain what the numbers do and do not establish. Include exact arithmetic; do not invent additional years."),
 ("08_international_www","Based on independently readable international public sources, explain two principles of impartial election observation and distinguish international guidance from Indonesian binding law. Cite each sourced claim."),
 ("09_difficult_retrieval","Do the available BAWASLU public documents explicitly establish a mandatory nationwide 48-hour deadline for every incomplete election-violation complaint? Verify the exact legal provision if present; otherwise explain what the inspected evidence does and does not establish without fabricating a rule."),
]

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")

def prepare():
    if not os.getenv("OPENAI_API_KEY","").strip():
        save(OUT/"status.json",{"status":"BLOCKED_MISSING_LLM_CREDENTIAL","reason":"GitHub Actions secret OPENAI_API_KEY is unavailable to the isolated branch job; no calls were made."})
        print("LIVEQA_STATUS=BLOCKED_MISSING_LLM_CREDENTIAL")
        return 3
    sys.path.insert(0,str(ROOT/"backend"))
    from app.dania import web, attachments, adaptive_www
    from reportlab.pdfgen import canvas
    import io, uuid
    text=[
        "Synthetic training note - QA fixture, not BAWASLU policy or law.",
        "A case officer should log complaint date, alleged incident, evidence source, review owner and unresolved questions.",
        "For incomplete evidence, mark the assessment pending and escalate for independent review instead of asserting guilt.",
        "Keep a timestamped review history and document what evidence was actually checked.",
        "This document is a fictional testing aid only and has no legal authority."
    ]
    buf=io.BytesIO()
    pdf=canvas.Canvas(buf,pagesize=(595,842))
    for i,line in enumerate(text):
        pdf.drawString(45,795-34*i,line)
    pdf.showPage();pdf.save()
    parsed,sections,trimmed=attachments.file_sections("synthetic-complaint-guidance.pdf",buf.getvalue())
    assert not trimmed and sections and "Synthetic training note" in sections[0]["text"]
    synthetic_sources=[{
       "id":"FILE-QA-TEST-1","type":"ATTACHMENT_PDF","title":parsed+" page 1",
       "read_status":"READ","excerpt":sections[0]["text"],"duplicate_of":"",
       "basis":"OFFICER_UPLOADED_UNVERIFIED","section":"page 1","published_at":"",
       "reason":"Synthetic QA-only uploaded PDF"
    }]
    numeric=[{
       "id":"FILE-QA-NUM-1","type":"ATTACHMENT_TXT",
       "title":"Fictional QA-only annual cases",
       "read_status":"READ","duplicate_of":"","section":"synthetic data",
       "basis":"OFFICER_UPLOADED_UNVERIFIED","published_at":"",
       "excerpt":"Fictional demonstration dataset, not real BAWASLU statistics: 2023: 120 recorded reports. 2024: 150 recorded reports. 2025: 180 recorded reports. Same metric and reporting scope for each year. These counts do not establish violations or causation."
    }]
    public={"status":"NOT_ATTEMPTED","sources":[],"attempts":[]}
    try:
        public=web.research("Apa tugas dan wewenang Bawaslu dalam pengawasan pemilu serta penanganan laporan dugaan pelanggaran?",os.environ["OPENAI_API_KEY"],MODEL,URL,"2026-12-22",False)
    except Exception as exc:
        public={"status":"PUBLIC_RESEARCH_EXCEPTION","sources":[],"attempts":[],"error_type":type(exc).__name__}
    public_rows=[r for r in public.get("sources",[]) if r.get("read_status")=="READ" and r.get("excerpt") and r.get("id") and not r.get("duplicate_of")][:12]
    if public_rows:
        # Same externally read evidence packet is replayed to both exact code revisions.
        for row in public_rows:row["excerpt"]=row["excerpt"][:3200]
    # Phase 3 normal-user HTTP questions must use their own independently
    # retrieved evidence. Replaying a general BAWASLU duties packet for an
    # allegation-vs-finding question creates false retrieval and citation
    # failures unrelated to how the actual Web-only endpoint searches.
    phase3_question=("Explain the difference between a reported election "
        "violation and a verified finding in BAWASLU oversight. Cite relevant "
        "independently readable official pages.")
    phase3_public={"status":"NOT_ATTEMPTED","sources":[],"attempts":[]}
    try:
        with adaptive_www.context():
            phase3_public=web.research(
                phase3_question,os.environ["OPENAI_API_KEY"],MODEL,URL,
                "2026-12-22",False)
    except Exception as exc:
        phase3_public={"status":"PUBLIC_RESEARCH_EXCEPTION","sources":[],
                       "attempts":[],"error_type":type(exc).__name__}
    phase3_rows=[r for r in phase3_public.get("sources",[])
                 if r.get("read_status")=="READ" and r.get("excerpt")
                 and r.get("id") and not r.get("duplicate_of")][:12]
    for row in phase3_rows:
        row["excerpt"]=row["excerpt"][:3200]
    international={"status":"NOT_ATTEMPTED","sources":[],"attempts":[]}
    try:
        # This fixture must use the same Web-only worldwide routing context
        # as /api/dania-ai/chat; the legacy direct reader otherwise excludes
        # non-Indonesian publishers even for an explicitly OSCE/ODIHR query.
        with adaptive_www.context():
            international=web.research(
                "OSCE ODIHR election observation handbook impartiality transparency "
                "observation method international guidance",
                os.environ["OPENAI_API_KEY"],MODEL,URL,"2026-12-22",False)
    except Exception as exc:
        international={"status":"PUBLIC_RESEARCH_EXCEPTION","sources":[],
                       "attempts":[],"error_type":type(exc).__name__}
    international_rows=[r for r in international.get("sources",[])
                        if r.get("read_status")=="READ" and r.get("excerpt")
                        and r.get("id") and not r.get("duplicate_of")][:8]
    for row in international_rows:row["excerpt"]=row["excerpt"][:3200]
    save(OUT/"inputs.json",{
       "baseline_commit":BASE,"restored_branch_sha":os.getenv("GITHUB_SHA",""),
       "model":MODEL,"source_date":"2026-12-22","cases":CASES,
       "public_research":{"status":public.get("status"),"readable_sources":len(public_rows),
          "sources":[{"id":r["id"],"title":r.get("title"),"url":r.get("url"),"read_status":r.get("read_status")} for r in public_rows],
          "attempt_count":len(public.get("attempts",[]))},
       "phase3_bawaslu_research":{"status":phase3_public.get("status"),
          "readable_sources":len(phase3_rows),
          "read_page_diagnostics":[{"url":r.get("url"),"status":r.get("read_status"),
                                    "reason":str(r.get("reason") or "")[:160]}
              for r in phase3_public.get("sources",[])[:16]],
          "attempt_count":len(phase3_public.get("attempts",[]))},
       "international_research":{"status":international.get("status"),
         "readable_sources":len(international_rows),
         "titles":[r.get("title") for r in international_rows[:8]],
         "read_page_diagnostics":[{"url":r.get("url"),"status":r.get("read_status"),
                                   "reason":str(r.get("reason") or "")[:160]}
              for r in international.get("sources",[])[:16]]},
       "pdf_parse":{"file":parsed,"sections":len(sections),"text_extracted":True},
       "sources":{
           "01_natural_reasoning":[],"02_no_statistics":[],"03_qualitative_comparison":[],
           "04_live_www":public_rows,
           "phase3_bawaslu_www":phase3_rows,
           "05_pdf_plus_www":synthetic_sources+public_rows,
           "06_followup_context":synthetic_sources+public_rows,
           "07_explicit_numerical":numeric,
           "08_international_www":international_rows,
           "09_difficult_retrieval":public_rows
       }
    })
    print("LIVEQA_PREPARED="+json.dumps({"public_status":public.get("status"),"readable_www":len(public_rows),"pdf_sections":len(sections),"model":MODEL},ensure_ascii=False))
    return 0

def evaluate_variant(variant,backend_root):
    sys.path.insert(0,str(backend_root))
    from app.dania import engine
    inputs=json.loads((OUT/"inputs.json").read_text())
    history=[]
    results=[]
    for cid,question in CASES:
        cfg={"question":question,"response_language":"English","today":"2026-12-22",
           "mode":"GENERAL_RESEARCH","action_mode":"MANAGEMENT","source_mode":"WEB_ONLY",
           "recent":False}
        sources=inputs["sources"][cid]
        context_history=history if cid=="06_followup_context" else []
        try:
            raw,status=engine.generate(cfg,context_history,sources,
                 "READ_SOURCES_AVAILABLE" if sources else "NOT_NEEDED",{},
                 os.environ["OPENAI_API_KEY"],MODEL,URL)
            if isinstance(raw,dict):
                sanitized=engine.sanitize(raw,sources,cfg,"READ_SOURCES_AVAILABLE" if sources else "NOT_NEEDED")
            else:sanitized={}
            citation_alignment=None
            semantic_citation_audit=None
            if variant=="restored" and isinstance(sanitized,dict):
                from app.dania import citation_consistency,citation_semantics
                sanitized,citation_alignment=citation_consistency.refine(sanitized,sources)
                sanitized,semantic_citation_audit=citation_semantics.refine(
                    sanitized,sources,cfg,
                    (os.environ["OPENAI_API_KEY"],MODEL,URL),
                    permitted_ids=set(engine.model_trace(cfg,sources)["source_ids"]))
        except Exception as exc:
            raw=None;sanitized={};status="QA_EXCEPTION_"+type(exc).__name__
            citation_alignment=None;semantic_citation_audit=None
        body=str(sanitized.get("body") or "")
        draft=str(sanitized.get("draft") or "")
        citations=list(dict.fromkeys(re.findall(r"\[\[([A-Z0-9:_-]{3,80})\]\]",body+" "+draft)))
        eligible={s["id"] for s in sources if s.get("read_status")=="READ"}
        entry={"case_id":cid,"question":question,"status":status,
          "answer":sanitized,"raw_answer":raw,
          "words":len(re.findall(r"\b\w+\b",body)),
          "citation_ids":citations,"citation_ids_valid":set(citations).issubset(eligible),
          "source_count":len(sources),"charts":len((sanitized.get("charts") or [])),
          "answer_has_chart_language":bool(re.search(r"\b(?:chart|graph|grafik|statistical analysis|statistical summary)\b",body,re.I)),
          "citation_alignment":citation_alignment,
          "semantic_citation_audit":semantic_citation_audit}
        results.append(entry)
        if cid=="05_pdf_plus_www":
            history=[{"question":question,"answer":body[:4000],
               "draft":draft[:1200],"open_questions":sanitized.get("open_questions",[])[:4],
               "source_ids":citations,"mode":"GENERAL_RESEARCH"}]
        print("LIVEQA_RESULT="+json.dumps({
          "variant":variant,"case_id":cid,"status":status,"words":entry["words"],
          "source_count":len(sources),"citation_ids":citations,
          "citation_ids_valid":entry["citation_ids_valid"],
          "charts":entry["charts"],
          "citation_alignment":citation_alignment,
          "semantic_citation_audit":{k:v for k,v in (semantic_citation_audit or {}).items() if k!="attributions"},
          "answer_excerpt":body[:2600]
        },ensure_ascii=False))
    save(OUT/(variant+".json"),{"variant":variant,"model":MODEL,"results":results})
    # Continue to the second revision even when one model response is incomplete;
    # the final comparison must report BOTH versions, and fail if either is incomplete.
    return 0

def summary():
    a=json.loads((OUT/"baseline_199_9.json").read_text())["results"]
    b=json.loads((OUT/"restored.json").read_text())["results"]
    rows=[]
    for x,y in zip(a,b):
        rows.append({"case_id":x["case_id"],"baseline_status":x["status"],
          "restored_status":y["status"],"baseline_words":x["words"],
          "restored_words":y["words"],"baseline_citations":x["citation_ids"],
          "restored_citations":y["citation_ids"],
          "baseline_charts":x["charts"],"restored_charts":y["charts"],
          "baseline_chart_language":x["answer_has_chart_language"],
          "restored_chart_language":y["answer_has_chart_language"]})
    inputs=json.loads((OUT/"inputs.json").read_text())
    passed=all(x["status"]=="COMPLETE" for x in a+b)
    coverage=(inputs["public_research"]["readable_sources"]>0)
    save(OUT/"comparison_summary.json",{
      "llm_called":True,"all_generation_complete":passed,
      "live_www_evidence_available":coverage,"results":rows,
      "limitations":["No deployment was performed.",
        "LLM generation is stochastic; lexical identity is not expected.",
        "Synthetic PDF and numerical fixtures; no confidential or production data.",
        "WWW verification depends on accessible independently read public pages.",
        "These are live model requests in an isolated CI runner, not an HTTP staging deployment."]})
    print("LIVEQA_SUMMARY="+json.dumps({"all_complete":passed,
      "live_www_evidence_available":coverage,"cases":rows},ensure_ascii=False))
    return 0 if passed and coverage else 2

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--prepare",action="store_true")
    p.add_argument("--variant",choices=["baseline_199_9","restored"])
    p.add_argument("--backend-root")
    p.add_argument("--summary",action="store_true")
    args=p.parse_args()
    if args.prepare:sys.exit(prepare())
    if args.variant:sys.exit(evaluate_variant(args.variant,Path(args.backend_root)))
    if args.summary:sys.exit(summary())
    p.error("Choose an action")
