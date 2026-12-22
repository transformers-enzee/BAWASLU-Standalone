"""Evidence-only citation presentation regression (no model calls or test secrets)."""
import copy

from app.dania import citation_consistency as citations

PDF={
    "id":"FILE-SYNTHETIC-1","type":"ATTACHMENT_PDF","read_status":"READ",
    "duplicate_of":"","title":"Synthetic test note, page 1",
    "excerpt":"Synthetic training note - not BAWASLU policy or law. A case officer "
    "should log complaint date, alleged incident, evidence source, review "
    "owner and unresolved questions. For incomplete evidence, mark the "
    "assessment pending and escalate for independent review rather than "
    "asserting guilt. This fictional test document has no legal authority."
}
WWW={
    "id":"WEB-SYNTHETIC-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
    "duplicate_of":"","title":"Bawaslu official complaint explanation",
    "excerpt":"Peraturan Bawaslu Nomor 7 Tahun 2022 tentang Penanganan Temuan "
    "dan Laporan Pelanggaran Pemilu. This explanatory source describes "
    "the public process for submitting an allegation, reviewing formal "
    "and material information, and seeking clarification when incomplete."
}

def body(text,ids=None):
    return {"title":"","body":text,"source_ids":ids or [],
            "draft":"","table":{"title":"","rows":[],"columns":[]}}


def test_verbatim_source_claim_gets_local_citation_without_changing_wording():
    text="A case officer should log complaint date, alleged incident, evidence source, review owner and unresolved questions."
    output,trace=citations.refine(body(text,[PDF["id"]]),[PDF])
    assert output["body"]==text+" [[FILE-SYNTHETIC-1]]"
    assert output["source_ids"]==[PDF["id"]]
    assert trace["markers_added"]==1 and trace["source_ids_alone_are_not_proof"]


def test_unverified_numbers_and_invented_claims_stay_uncited():
    text="A case officer must approve every allegation within 17 days according to a mandatory judicial procedure."
    output,trace=citations.refine(body(text,[PDF["id"]]),[PDF])
    assert output["body"]==text and trace["markers_added"]==0
    assert trace["sentences_unmatched"]>=1


def test_source_metadata_never_automatically_cites_unrelated_claim():
    text="All election supervisors must certify findings from ten independent courts."
    output,trace=citations.refine(body(text,[WWW["id"]]),[WWW])
    assert output["body"]==text and trace["markers_added"]==0


def test_unread_and_duplicate_sources_cannot_supply_citation():
    text="A case officer should log complaint date, alleged incident, evidence source, review owner and unresolved questions."
    for source in [dict(PDF,read_status="SNIPPET_ONLY"),dict(PDF,duplicate_of="FILE-ORIGINAL")]:
        output,trace=citations.refine(body(text,[PDF["id"]]),[source])
        assert output["body"]==text
        assert trace["eligible_model_selected_sources"]==0


def test_unique_pdf_section_header_gets_file_provenance_only():
    text=("**According to the attached synthetic test document (non-authoritative):**\n"
          "- Check details, then determine if any evidence is missing.\n"
          "**Official public law:**\n"
          "- Do not mistake a training note for an official legal requirement.")
    output,trace=citations.refine(body(text,[PDF["id"],WWW["id"]]),[PDF,WWW])
    assert "**According to the attached synthetic test document (non-authoritative):** [[FILE-SYNTHETIC-1]]" in output["body"]
    assert "**Official public law:** [[FILE-SYNTHETIC-1]]" not in output["body"]
    assert trace["markers_added"]>=1


def test_model_written_inline_citations_and_reference_list_are_unchanged():
    text=("The independently read report describes complaint review. [[WEB-SYNTHETIC-1]]\n\n"
          "Sources:\n- Official report [[WEB-SYNTHETIC-1]]")
    result,trace=citations.refine(body(text,[WWW["id"]]),[WWW])
    assert result["body"]==text
    assert trace["markers_added"]==0


def test_only_verbatim_legal_title_is_attributed_not_an_inferred_procedure():
    title="Peraturan Bawaslu Nomor 7 Tahun 2022 tentang Penanganan Temuan dan Laporan Pelanggaran Pemilu."
    out,_=citations.refine(body(title,[WWW["id"]]),[WWW])
    assert "[[WEB-SYNTHETIC-1]]" in out["body"]
    unsupported="Peraturan Bawaslu Nomor 7 Tahun 2022 mandates immediate imprisonment of complaint authors."
    out,_=citations.refine(body(unsupported,[WWW["id"]]),[WWW])
    assert out["body"]==unsupported
    wrong=title.replace("2022","2025")
    out,_=citations.refine(body(wrong,[WWW["id"]]),[WWW])
    assert out["body"]==wrong


def test_explicit_citations_survive_followup_history_and_unchanged_generation_prompt():
    from types import SimpleNamespace
    from app.dania import state,engine
    user=SimpleNamespace(id=551199)
    grant={"status":"Active","role":"National Analyst",
           "geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    import uuid
    cid=str(uuid.uuid4())
    text="A case officer should log complaint date, alleged incident, evidence source, review owner and unresolved questions."
    refined,trace=citations.refine(body(text,[PDF["id"]]),[PDF])
    turn={"turn_id":uuid.uuid4().hex,"question":"What does the attached test note say?",
          "answer":refined,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
          "sources":[PDF],"used_attachment":True,"used_public":False,"used_saved":False}
    try:
        state.add_turn(user,cid,grant,turn)
        next_context=state.history_context(state.turns(user,cid,grant),"WEB_ONLY",{PDF["id"]})
        assert "[[FILE-SYNTHETIC-1]]" in next_context[-1]["answer"]
        assert PDF["id"] in next_context[-1]["source_ids"]
    finally:
        state.remove_conversation(user,cid,grant)
    assert engine.SYSTEM.startswith("You are DANIA AI:")
    assert "Automatically supply one or two charts" not in engine.SYSTEM


def test_explicit_public_www_alongside_uploaded_pdf_does_not_shortcircuit_retrieval():
    from app.dania import api
    attached=[PDF]
    cfg={"question":"Based on the uploaded synthetic complaint PDF and official public BAWASLU sources, explain complaint handling.",
         "mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY"}
    assert api.NEW_EXTERNAL.search(cfg["question"])
    assert api.needs_tools(cfg,None,attached)
    followup=dict(cfg,question="For the same uploaded document and the previously cited BAWASLU public sources, how should officers handle incomplete evidence?")
    assert api.NEW_EXTERNAL.search(followup["question"])
    assert api.needs_tools(followup,None,attached)
    pdf_only=dict(cfg,question="Summarise the uploaded PDF only.")
    assert not api.NEW_EXTERNAL.search(pdf_only["question"])
    assert not api.needs_tools(pdf_only,None,attached)
