"""Build 203.2: fail-closed evidence QA and worldwide scope routing.

All sources are synthetic. No public HTTP, PDF, Supabase, SmartRadar or AI-5
operations are performed by these tests.
"""
from app.dania import adaptive_www as adaptive
from app.dania import web, claim_evidence as evidence

CFG={"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
     "response_language":"English",
     "question":"What are the major challenges facing election management bodies in the world?"}
SRC={"id":"WEB-A","type":"PUBLIC_OFFICIAL","read_status":"READ",
     "reason":"Source content retrieved and parsed","duplicate_of":"",
     "url":"https://www.idea.int/publications/catalogue/electoral-management-design-revised-edition",
     "title":"Election management research",
     "excerpt":"Election management bodies face limited funding in many settings. "
               "Region North recorded 24000 voters. "
               "Region South recorded 55000 voters."}

def accept(system,payload,schema,name,credentials):
    assert name=="dania_www_claim_source_review"
    return {"checks":[{"index":c["index"],"supported":True,
             "evidence":[{"source_id":"WEB-A",
                          "quote":"Election management bodies face limited funding"}]}
             for c in payload["claims"]]}

def test_world_and_global_words_trigger_worldwide_not_bawaslu():
    for q in (
        "What are the main election administration challenges in the world?",
        "What are the main worldwide election administration challenges?",
        "What are the main global election administration challenges?"):
        with adaptive.context():
            assert web.web_only_source_policy(q)["kind"]=="WORLDWIDE"
            assert web.worldwide_research_question(q)
            assert web.general_www_sources_allowed(q)
            assert not web.bawaslu_official_question(q)

def test_malaysia_and_named_bawaslu_still_preserve_routing():
    with adaptive.context():
        assert web.web_only_source_policy("How does Malaysia supervise elections?")["kind"]=="MALAYSIA"
        assert web.web_only_source_policy("How does Bawaslu supervise elections?")["kind"]=="BAWASLU"
        assert web.bawaslu_official_question("How does Bawaslu supervise elections?")

def test_live_default_does_not_promote_other_publisher_for_bawaslu_answer():
    q="How can election supervision prevent misinformation?"
    candidate={"title":"Election monitoring","read_status":"READ",
               "reason":"Source content retrieved and parsed",
               "url":"https://www.idea.int/elections",
               "excerpt":"Election supervision can address misinformation."}
    with adaptive.context():
        assert web.web_only_source_policy(q)["kind"]=="DEFAULT_BAWASLU"
        assert not web.default_bawaslu_relevant(q,candidate)
        assert web.default_bawaslu_relevant(
            q,{**candidate,"url":"https://bawaslu.go.id/id/berita/pengawasan",
               "excerpt":"Bawaslu mengawasi pemilu untuk mencegah hoaks dan disinformasi."})
        assert not web.default_bawaslu_relevant(
            q,{**candidate,"url":"https://bawaslu.go.id/id/berita/lainnya",
               "excerpt":"Rapat koordinasi anggaran pemeliharaan gedung."})

def test_nonlive_synthetic_tests_keep_prior_routing_contract():
    q="Compare the economics of solar and wind power."
    with adaptive.context():
        fixture={"title":"Solar power","url":"https://example.org/research",
                 "excerpt":"Economics of solar power","read_status":"READ"}
        assert web.default_bawaslu_relevant(q,fixture)

def test_numeric_decimal_never_matches_different_integer():
    assert evidence._number_key("1.5")!=evidence._number_key("15")
    assert evidence._number_key("12.34")!=evidence._number_key("1,234")
    assert evidence._number_key("1.500")!=evidence._number_key("1500")
    assert evidence._number_key("2,5")==evidence._number_key("2.5")
    assert evidence._number_key("1,500")==evidence._number_key("1500")
    assert not evidence._numbers_supported("The reported value was 15.",
                                          [{"excerpt":"The measured value was 1.5."}])

def test_numeric_claim_requires_matching_read_excerpt():
    assert evidence._numbers_supported(
        "Region North recorded 24,000 voters. [[WEB-A]]",[SRC])
    assert not evidence._numbers_supported(
        "Region North recorded 22,000 voters. [[WEB-A]]",[SRC])

def test_table_number_and_label_must_appear_in_same_source_clause():
    good={"table":{"rows":[["Region North","24000 [[WEB-A]]"]]}}
    wrong={"table":{"rows":[["Region North","55000 [[WEB-A]]"]]}}
    sources={"WEB-A":SRC}
    assert evidence._table_supported(good,sources,{"WEB-A"})
    assert not evidence._table_supported(wrong,sources,{"WEB-A"})

def test_uncited_visual_without_supported_explanation_is_blocked():
    answer={"body":"## Election figures","charts":[{"type":"bar",
            "points":[{"label":"North","value":999999}]}],
            "table":{"title":"Voters","columns":["Region","Voters"],
                     "rows":[["North","999999"]]}}
    out,status,audit=evidence.audit(
        answer,CFG,[SRC],"COMPLETE",("key","model","base"),accept)
    assert audit["result"]=="BLOCKED_UNCITED_VISUAL"
    assert status=="PARTIAL" and not out["charts"] and not out["table"]["rows"]
    assert not out["source_ids"]

def test_supported_paragraph_survives_rejection_of_invented_figure():
    a={"body":"Election management bodies face limited funding. [[WEB-A]]"
              "\n\nAll elections stopped in 2099. [[WEB-A]]",
       "source_ids":["WEB-A"],"table":{}}
    out,status,audit=evidence.audit(
        a,CFG,[SRC],"COMPLETE",("key","model","base"),accept)
    assert status=="PARTIAL"
    assert audit["result"]=="PARTIAL_VERIFIED_CLAIMS"
    assert "face limited funding" in out["body"]
    assert "2099" not in out["body"]

def test_unread_page_cannot_support_an_answer_or_chart():
    notread={**SRC,"reason":"HTTP 403","read_status":"INACCESSIBLE"}
    answer={"body":"Election management bodies face limited funding. [[WEB-A]]"}
    out,status,audit=evidence.audit(
        answer,CFG,[notread],"COMPLETE",("key","model","base"),accept)
    assert status=="PARTIAL" and audit["result"]=="BLOCKED_UNVERIFIED_CLAIMS"
    assert "face limited funding" not in out["body"]

def test_other_source_modes_not_changed():
    answer={"body":"Existing saved source content.","charts":[{"type":"bar"}]}
    for mode in ("WEB_SMARTRADAR","SMARTRADAR_ONLY","DOCUMENTS_ONLY"):
        unchanged,status,audit=evidence.audit(
            answer,{**CFG,"source_mode":mode},[],"COMPLETE",("", "", ""),accept)
        assert unchanged is answer
        assert status=="COMPLETE" and audit["result"]=="NOT_APPLICABLE"


def test_long_public_answer_uses_two_bounded_strict_claim_review_batches():
    reviewed=[]
    long_source={**SRC,"excerpt":SRC["excerpt"]+" Unrelated background text."*1200}
    body="\n\n".join(
        "Election management bodies face limited funding. [[WEB-A]]"
        for _ in range(10))
    def reviewer(system,packet,schema,name,credentials):
        assert name=="dania_www_claim_source_review"
        reviewed.append(packet)
        assert all(len(row["passage"])<=2200
                   for item in packet["claims"]
                   for row in item["cited_sources"])
        return {"checks":[{"index":item["index"],"supported":True,
                           "evidence":[{"source_id":"WEB-A",
                             "quote":"Election management bodies face limited funding"}]}
                          for item in packet["claims"]]}
    answer={"body":body,"source_ids":["WEB-A"],"table":{}}
    out,status,audit=evidence.audit(
        answer,CFG,[long_source],"COMPLETE",("key","model","base"),reviewer)
    assert len(reviewed)==2
    assert sorted(len(packet["claims"]) for packet in reviewed)==[2,8]
    assert status=="COMPLETE" and audit["result"]=="PASSED"
    assert out["body"]==body


def test_late_verified_claim_survives_unverified_early_claims():
    body="\n\n".join(
        "Election management bodies face limited funding. [[WEB-A]]"
        for _ in range(10))
    def reviewer(system,packet,schema,name,credentials):
        # A stalled or empty first packet must not starve independently
        # verifiable later paragraphs. The first eight still fail closed.
        if packet["claims"][0]["index"]==0:
            return None
        return {"checks":[{"index":item["index"],"supported":True,
                           "evidence":[{"source_id":"WEB-A",
                             "quote":"Election management bodies face limited funding"}]}
                          for item in packet["claims"]]}
    answer={"body":body,"source_ids":["WEB-A"],"table":{}}
    out,status,audit=evidence.audit(
        answer,CFG,[SRC],"COMPLETE",("key","model","base"),reviewer)
    assert status=="PARTIAL"
    assert audit["result"]=="PARTIAL_VERIFIED_CLAIMS"
    assert audit["accepted"]==2 and audit["rejected"]==8
    assert out["body"].count("Election management bodies")==2


def test_false_evidence_in_second_batch_stays_rejected():
    body="\n\n".join(
        "Election management bodies face limited funding. [[WEB-A]]"
        for _ in range(10))
    def reviewer(system,packet,schema,name,credentials):
        if packet["claims"][0]["index"]==0:return None
        return {"checks":[{"index":item["index"],"supported":True,
                           "evidence":[{"source_id":"WEB-A",
                                       "quote":"This is an invented quotation."}]}
                          for item in packet["claims"]]}
    out,status,audit=evidence.audit(
        {"body":body,"source_ids":["WEB-A"],"table":{}},
        CFG,[SRC],"COMPLETE",("key","model","base"),reviewer)
    assert status=="PARTIAL" and audit["result"]=="BLOCKED_UNVERIFIED_CLAIMS"
    assert "Election management bodies face limited funding" not in out["body"]


def test_unsourced_general_advice_does_not_get_unnecessary_www_disclaimer():
    from app.dania import engine
    cfg={**CFG,"question":"How can I respond constructively to a neighbor?",
         "recent":False,"evidence_intent":"GENERAL"}
    reply=engine.sanitize(
        {"body":"Respond respectfully and be clear about what you can do."},
        [],cfg,"NO_READABLE_SOURCES")
    assert reply["body"].startswith("Respond respectfully")
    assert "could not confirm this from current public sources" not in reply["body"]


def test_explicit_citation_request_still_discloses_missing_www_evidence():
    from app.dania import engine
    cfg={**CFG,"question":"Cite official BAWASLU sources for the reported finding.",
         "recent":False,"evidence_intent":"GENERAL"}
    reply=engine.sanitize(
        {"body":"The alleged finding needs independent verification."},
        [],cfg,"NO_READABLE_SOURCES")
    assert reply["body"].startswith(
        "I could not confirm this from current public sources.")


def test_blocked_legal_claim_explains_limitation_without_inventing_deadline():
    answer={"body":"All reports must be resolved within 48 hours. [[WEB-A]]",
            "source_ids":["WEB-A"]}
    out,status,audit=evidence.audit(
        answer,{**CFG,"question":"Does the material establish a mandatory 48-hour deadline?"},
        [SRC],"COMPLETE",("key","model","base"),accept)
    assert status=="PARTIAL" and audit["result"]=="BLOCKED_UNVERIFIED_CLAIMS"
    assert "48 hours" not in out["body"]
    assert "not proof" in out["body"]
    assert "primary regulation" in out["body"]


def test_odihr_observation_question_reaches_international_primary_sources_only_in_www():
    q=("Explain OSCE/ODIHR international election observation impartiality "
       "and verifiable evidence collection, with official source citations.")
    assert not web.worldwide_research_question(q)
    assert web.worldwide_source_leads(q)==[]
    with adaptive.context():
        assert web.web_only_source_policy(q)["kind"]=="WORLDWIDE"
        assert web.worldwide_research_question(q)
        leads=web.worldwide_source_leads(q)
        assert len(leads)>=2
        assert all((row["url"].split("/")[2].lower()=="osce.org"
                    or row["url"].split("/")[2].lower().endswith(".osce.org"))
                   for row in leads)
        assert len({row["url"].split("/")[2] for row in leads})>=2
        assert not any("bawaslu.go.id" in row["url"] for row in leads)
    # Leads are not evidence: they still require the public safe reader.
    assert not any("excerpt" in row or "read_status" in row for row in leads)


def test_odihr_primary_leads_do_not_change_bawaslu_or_domestic_scope():
    with adaptive.context():
        for q in ("How does BAWASLU investigate complaints in Indonesia?",
                  "What are the statutory BAWASLU duties?",
                  "How does Malaysia supervise elections?"):
            assert not any("odihr.osce.org" in s["url"]
                           for s in web.worldwide_source_leads(q))


def test_grouped_model_citation_ids_normalize_to_individually_clickable_sources():
    from app.dania import engine
    cfg={**CFG,"recent":False,"evidence_intent":"GENERAL"}
    second={**SRC,"id":"WEB-B",
            "url":"https://www.idea.int/publications/catalogue/electoral-management"}
    answer=engine.sanitize({
        "body":"Read the two named public sources. [[WEB-A], [WEB-B]]",
        "source_ids":[]},[SRC,second],cfg,"READ_SOURCES_AVAILABLE")
    assert "[[WEB-A]] [[WEB-B]]" in answer["body"]
    assert answer["source_ids"]==["WEB-A","WEB-B"]


def test_grouped_citation_with_unread_unknown_id_does_not_promote_sources():
    from app.dania import engine
    cfg={**CFG,"recent":False,"evidence_intent":"GENERAL"}
    answer=engine.sanitize({
        "body":"Unsupported finding. [[WEB-A], [WEB-IMAGINARY]]",
        "source_ids":[]},[SRC],cfg,"READ_SOURCES_AVAILABLE")
    assert "WEB-IMAGINARY" not in answer["body"]
    assert "[[WEB-A]]" not in answer["body"]
    assert answer["source_ids"]==[]


def test_unverified_bawaslu_deadline_shows_only_inspected_official_sources():
    q="Does BAWASLU law impose a mandatory 48-hour deadline for all complaints?"
    official={**SRC,"id":"WEB-BAWASLU",
              "url":"https://berau.bawaslu.go.id/tata-cara-pelaporan",
              "title":"Tata Cara Lapor Penanganan Pelanggaran Pemilu",
              "excerpt":"Laporan dugaan pelanggaran pemilu diterima dan diperiksa oleh pengawas."}
    answer={"body":"BAWASLU must resolve all complaints in 48 hours. [[WEB-BAWASLU]]",
            "source_ids":["WEB-BAWASLU"]}
    out,status,report=evidence.audit(
        answer,{**CFG,"question":q},[official],"COMPLETE",
        ("key","model","base"),accept)
    assert status=="PARTIAL" and report["result"]=="BLOCKED_UNVERIFIED_CLAIMS"
    assert "must resolve all complaints in 48 hours" not in out["body"]
    assert "Official pages inspected" in out["body"]
    assert "Tata Cara Lapor Penanganan Pelanggaran Pemilu [[WEB-BAWASLU]]" in out["body"]
    assert out["source_ids"]==["WEB-BAWASLU"]
    assert "not proof of the proposed rule" in out["body"]


def test_unsupported_legal_claim_never_lists_unread_or_lookalike_sources():
    q="Does BAWASLU law impose a mandatory 48-hour deadline?"
    base={**SRC,"id":"WEB-BAWASLU",
          "title":"Tata Cara Lapor Penanganan Pelanggaran Pemilu",
          "url":"https://berau.bawaslu.go.id/tata-cara-pelaporan"}
    answer={"body":"Unverified mandatory 48-hour deadline. [[WEB-BAWASLU]]",
            "source_ids":["WEB-BAWASLU"]}
    for source in ({**base,"read_status":"INACCESSIBLE"},
                   {**base,"url":"https://bawaslu.go.id.malicious.example/x"}):
        out,status,report=evidence.audit(
            answer,{**CFG,"question":q},[source],"COMPLETE",
            ("key","model","base"),accept)
        assert status=="PARTIAL"
        assert "Official pages inspected" not in out["body"]
        assert out["source_ids"]==[]


def test_international_source_failure_blocks_unsourced_memo_draft():
    cfg={**CFG,"question":"Cite official OSCE ODIHR international election observation guidance.",
         "recent":False}
    generated={"body":"OSCE requires every observer to file a report within 12 hours.",
               "draft":"Unverified memorandum describing mandatory OSCE rules",
               "source_ids":[],"table":{}}
    out,status,trace=adaptive.finalize(
        generated,cfg,{"status":"NO_READABLE_SOURCES","sources":[]},
        [],"COMPLETE",("key","model","base"),raw=generated)
    assert status=="PARTIAL"
    assert "12 hours" not in out["body"]
    assert not out.get("draft") and not out.get("source_ids")
    assert trace["evidence_status"]=="NO_READABLE_WWW_EVIDENCE"


def test_general_conceptual_advice_keeps_original_draft_without_web_sources():
    cfg={**CFG,"question":"How can I respond politely to a neighbor?",
         "recent":False}
    generated={"body":"Acknowledge their concern and offer realistic next steps.",
               "draft":"Thank you for writing; I will check available options.",
               "source_ids":[],"table":{}}
    out,status,trace=adaptive.finalize(
        generated,cfg,{"status":"NO_READABLE_SOURCES","sources":[]},
        [],"COMPLETE",("key","model","base"),raw=generated)
    assert status=="COMPLETE"
    assert out["body"]==generated["body"]
    assert out["draft"]==generated["draft"]


def test_compound_public_paragraph_keeps_only_independently_verified_sentence():
    """A disputed second sentence must not erase the supported first one."""
    first=("Election management bodies face limited funding, and this documented "
           "resource challenge calls for careful attention in public oversight.")
    invented=("An international commission conclusively ordered all election "
              "management bodies to close in 2099 without any exceptions.")
    body=first+" "+invented+" [[WEB-A]]"
    def reviewer(system,packet,schema,name,credentials):
        return {"checks":[{"index":item["index"],
                  "supported":"2099" not in item["text"],
                  "evidence":([{"source_id":"WEB-A",
                               "quote":"Election management bodies face limited funding"}]
                              if "2099" not in item["text"] else [])}
                 for item in packet["claims"]]}
    out,status,audit=evidence.audit(
        {"body":body,"source_ids":["WEB-A"],"table":{}},
        CFG,[SRC],"COMPLETE",("key","model","base"),reviewer)
    assert status=="PARTIAL"
    assert audit["checked"]==2 and audit["accepted"]==1
    assert audit["result"]=="PARTIAL_VERIFIED_CLAIMS"
    assert first in out["body"] and invented not in out["body"]
    assert first+" [[WEB-A]]" in out["body"]
    assert out["source_ids"]==["WEB-A"]


def test_compound_public_paragraph_never_launders_false_citation():
    first=("Election management bodies face limited funding, and this documented "
           "resource challenge calls for careful attention in public oversight.")
    invented=("An international commission conclusively ordered all election "
              "management bodies to close in 2099 without any exceptions.")
    body=first+" "+invented+" [[WEB-A]]"
    def reject(system,packet,schema,name,credentials):
        return {"checks":[{"index":item["index"],"supported":False,"evidence":[]}
                          for item in packet["claims"]]}
    out,status,audit=evidence.audit(
        {"body":body,"source_ids":["WEB-A"],"table":{}},
        CFG,[SRC],"COMPLETE",("key","model","base"),reject)
    assert status=="PARTIAL" and audit["accepted"]==0
    assert first not in out["body"] and invented not in out["body"]
    assert "[[WEB-A]]" not in out["body"]
    assert out["source_ids"]==[]


def test_missing_read_evidence_never_inherits_citation_from_compound_paragraph():
    original=("Election management bodies face limited funding, according to "
              "several independently published official studies. There is no "
              "reason to verify this claim further in any public record. [[WEB-A]]")
    unread={**SRC,"read_status":"INACCESSIBLE","reason":"HTTP 403"}
    out,status,audit=evidence.audit(
        {"body":original,"source_ids":["WEB-A"],"table":{}},
        CFG,[unread],"COMPLETE",("key","model","base"),accept)
    assert status=="PARTIAL" and audit["accepted"]==0
    assert original not in out["body"]
    assert not out["source_ids"]


def test_strict_same_request_semantic_proof_can_be_reused_without_second_model_call():
    import hashlib
    claim="Election management bodies face limited funding."
    proof={"source_id":"WEB-A",
           "claim_sha256":hashlib.sha256(claim.encode()).hexdigest(),
           "source_sha256":hashlib.sha256(SRC["excerpt"].encode()).hexdigest(),
           "quote_sha256":hashlib.sha256(
               b"Election management bodies face limited funding").hexdigest(),
           "verification":"existing_strict_reviewer_exact_quote"}
    def should_not_review(*args):
        raise AssertionError("An unchanged strict verifier proof must not incur a second paid review")
    answer={"body":claim+" [[WEB-A]]","source_ids":["WEB-A"],"table":{}}
    out,status,audit=evidence.audit(
        answer,CFG,[SRC],"COMPLETE",("key","model","base"),
        reviewer=should_not_review,verified_attributions=[proof])
    assert status=="COMPLETE" and audit["result"]=="PASSED"
    assert audit["same_request_verified"]==1
    assert out["body"]==answer["body"]


def test_old_verification_cannot_support_changed_claim_or_source_excerpt():
    import hashlib
    claim="Election management bodies face limited funding."
    proof={"source_id":"WEB-A",
           "claim_sha256":hashlib.sha256(claim.encode()).hexdigest(),
           "source_sha256":hashlib.sha256(SRC["excerpt"].encode()).hexdigest(),
           "quote_sha256":hashlib.sha256(
               b"Election management bodies face limited funding").hexdigest(),
           "verification":"existing_strict_reviewer_exact_quote"}
    for answer,source in [
        ({"body":"All election management bodies were closed immediately. [[WEB-A]]",
          "source_ids":["WEB-A"],"table":{}},SRC),
        ({"body":claim+" [[WEB-A]]","source_ids":["WEB-A"],"table":{}},
         {**SRC,"excerpt":"Unrelated verified passage about coastal protection."})
    ]:
        out,status,audit=evidence.audit(
            answer,CFG,[source],"COMPLETE",("key","model","base"),
            reviewer=lambda *args:None,verified_attributions=[proof])
        assert status=="PARTIAL" and audit["accepted"]==0
        assert audit["same_request_verified"]==0
        assert out["source_ids"]==[]


def test_source_selector_deduplicates_tracking_variants_but_keeps_regulation_ids():
    url="https://jdih.bawaslu.go.id/peraturan/view/1721158934"
    buckets=[
        ("direct",[{"url":url,"title":"Official regulation"}]),
        ("tracked",[{"url":url+"?utm_source=openai","title":"Duplicate official link"}]),
        ("another",[{"url":url+"?id=2","title":"Separate original query"}]),
    ]
    selected=web._select_candidates(buckets,set(),8)
    assert len(selected)==2
    assert selected[0]["url"]==url
    assert selected[1]["url"]==url+"?id=2"


def test_source_selector_preserves_distinct_full_text_pages():
    one="https://www.bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban"
    two="https://www.bawaslu.go.id/id/berita/penanganan-dugaan-pelanggaran"
    rows=web._select_candidates([
        ("first",[{"url":one+"?utm_campaign=test","title":"Mandate"},
                  {"url":two,"title":"Complaint handling"}]),
        ("second",[{"url":one,"title":"Duplicate mandate"}])
    ],set(),8)
    assert len(rows)==2
    assert rows[1]["url"]==two
