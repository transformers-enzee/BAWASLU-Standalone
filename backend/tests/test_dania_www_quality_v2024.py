"""Dev3 202.4: longer verified WEB_ONLY answers, BAWASLU official priority and truthful caveats.

Synthetic fixtures only. No live web calls; no AI-5, KD or private-source changes.
"""
from app.dania import ai5_brain, engine, web, www_response_quality as quality


QUESTION=(
    "What are the main duties, responsibilities, and authorities of BAWASLU "
    "in Indonesia? Explain how BAWASLU supervises elections, handles "
    "reported violations, and takes follow-up action. Refer to official "
    "BAWASLU sources and provide citations."
)
CFG={
    "question":QUESTION,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
    "response_language":"English","today":"2026-12-18",
    "_dania_ai5_brain_active":True,"recent":False,
}
OFFICIAL={
    "id":"WEB-PRIMARY","type":"PUBLIC_OFFICIAL","read_status":"READ",
    "url":"https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban",
    "excerpt":("Tugas Bawaslu adalah melakukan pencegahan dan penindakan terhadap "
               "pelanggaran pemilu serta sengketa proses pemilu; mengawasi "
               "tahapan pemilu dan menindaklanjuti laporan dugaan pelanggaran. "*18),
}
SECOND={
    "id":"WEB-SECOND","type":"PUBLIC_OFFICIAL","read_status":"READ",
    "url":"https://jakartapusat.bawaslu.go.id/profil/tugas",
    "excerpt":("Bawaslu kabupaten kota mengawasi tahapan pemilu di wilayah kerja "
               "serta melaksanakan tugas penanganan laporan dan pengawasan. "*16),
}
SHORT={
    "body":"Bawaslu supervises elections and handles alleged violations. [[WEB-PRIMARY]]",
    "source_ids":["WEB-PRIMARY"],"draft":"","table":{},
}
LONG={**SHORT,"body":("BAWASLU supervises preparations, polling and counting. "
    "It distinguishes prevention from handling allegations. "+
    "The election-supervision stages require different checks. "*90+
    " [[WEB-PRIMARY]] [[WEB-SECOND]]")}


def test_detailed_scope_recognizes_multi_part_request_and_remains_topic_neutral():
    plan=ai5_brain.plan(CFG)
    assert plan["comprehensive"] is True
    assert plan["depth"]=="explanation"
    assert quality.depth(QUESTION)==2
    assert ai5_brain.comprehensive(
        "Explain in detail how coastal flood drainage affects residents.")
    assert not ai5_brain.comprehensive("What is BAWASLU?")


def test_full_explanation_requires_depth_when_actual_evidence_supports_it():
    issues=ai5_brain.depth_issues(SHORT,CFG,[OFFICIAL,SECOND])
    assert issues and "disproportionately brief" in issues[0]
    assert not ai5_brain.depth_issues(LONG,CFG,[OFFICIAL,SECOND])


def test_partial_coverage_can_expand_only_supported_read_sources():
    partial={**CFG,"research_coverage":[{"name":"process details","status":"MISSING"}]}
    issues=ai5_brain.depth_issues(SHORT,partial,[OFFICIAL,SECOND])
    assert issues and "source-backed" not in str(issues) or "disproportionately brief" in str(issues)


def test_no_readable_sources_never_trigger_length_padding():
    assert ai5_brain.depth_issues(SHORT,CFG,[{**OFFICIAL,"read_status":"SNIPPET_ONLY"}])==[]
    assert ai5_brain.depth_issues(SHORT,CFG,[])==[]


def test_unattributed_multi_part_answer_prompts_for_real_citations():
    bare={**SHORT,"body":"BAWASLU duties are extensive, according to an unnamed page."}
    issue=ai5_brain.depth_issues(bare,CFG,[OFFICIAL])
    assert issue and "cite" in issue[0]


def test_sanitizer_does_not_claim_no_public_sources_when_cited_source_was_read():
    result=engine.sanitize(SHORT,[OFFICIAL],CFG,"NO_READABLE_PAGES")
    assert result["body"].startswith("Bawaslu supervises")
    assert "I could not confirm this from current public sources" not in result["body"]
    assert "[[WEB-PRIMARY]]" in result["body"]


def test_sanitizer_keeps_real_uncertainty_if_no_eligible_source_supports_it():
    unsourced={**SHORT,"body":"The claim lacks sources. [[FAKE-WEB]]"}
    result=engine.sanitize(unsourced,[{**OFFICIAL,"read_status":"SNIPPET_ONLY"}],
                           CFG,"NO_READABLE_PAGES")
    assert result["body"].startswith("I could not confirm this from current public sources")
    assert "[[FAKE-WEB]]" not in result["body"]


def test_sanitizer_strips_generic_prefix_but_keeps_specific_caveats():
    body=("I could not confirm this from current public sources. "
          "Bawaslu supervises elections. [[WEB-PRIMARY]] "
          "The exact present-day deadline needs an updated legal check.")
    result=engine.sanitize({**SHORT,"body":body},[OFFICIAL],CFG,"NO_READABLE_PAGES")
    assert result["body"].startswith("Bawaslu supervises")
    assert "deadline needs an updated legal check" in result["body"]


def test_original_bawaslu_mandate_is_prioritized_not_assumed_read():
    assert web.bawaslu_mandate_question(QUESTION)
    assert not web.bawaslu_mandate_question(
        "What are BAWASLU duties? Use only independent news sources.")
    assert not web.bawaslu_mandate_question("Explain Malaysia election authority duties.")
    assert web.safe_url(web._BAWASLU_OFFICIAL_MANDATE_URL)


def test_existing_specialized_modes_remain_outside_depth_gate():
    for mode in ("WEB_SMARTRADAR","SMARTRADAR_ONLY"):
        assert ai5_brain.depth_issues(SHORT,{**CFG,"source_mode":mode},[OFFICIAL])==[]
    assert ai5_brain.depth_issues(SHORT,{**CFG,"mode":"BAWASLU_ACTION"},[OFFICIAL])==[]
    assert ai5_brain.depth_issues(SHORT,{**CFG,"_dania_ai5_brain_active":False},[OFFICIAL])==[]
