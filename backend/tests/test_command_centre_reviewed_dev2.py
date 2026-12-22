import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from app.command_centre_reviewed import classify_pair, direct_intelligence, date_bounds, saved_labels, matches_record, empty_perspective, add_record, add_potential_violation_record, direct_exclusion, publication_day, unavailable_summary
from app.inbox_gate_integrity import source_integrity_digest
from fastapi import HTTPException
# Include the pure coverage tests in the existing targeted DEV2 image CI suite.
from test_electoral_issue_coverage import ElectoralIssueCoverageTests


class ReviewedCommandCentreTests(unittest.TestCase):
    def setUp(self):
        self.campaign = SimpleNamespace(id=12, name="Ordinary campaign")
        self.source = SimpleNamespace(id=42, provider="SOCIALCRAWL", provider_result_id="ordinary", text_content="test")
        self.digest = source_integrity_digest(self.source)

    def decision(self, relevance="RELEVANT", violation="POTENTIAL_VIOLATION", **extra):
        payload = dict(decision=dict(election_relevance=relevance,violation_assessment=violation),
                       source_integrity_digest=self.digest,canonical_ai_assessment_preserved=True,qa_audit_only=False)
        payload.update(extra)
        return SimpleNamespace(id=1,changes_json=json.dumps(payload))

    def fields(self, **extra):
        payload = dict(source_integrity_digest=self.digest,qa_audit_only=False,snapshot={
            "incident_jurisdiction":json.dumps({"country":"Indonesia","province":"Jawa Barat"}),
            "candidate_names":json.dumps([{"name":"Example","role":"Reported party"}])})
        payload.update(extra)
        return SimpleNamespace(id=2,changes_json=json.dumps(payload))

    def test_gate_matrix(self):
        self.assertIsNone(classify_pair(self.campaign,self.source,None))
        for relevance in ("NOT_RELEVANT","UNCERTAIN","INSUFFICIENT_INFORMATION","UNABLE_TO_DETERMINE"):
            self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(relevance)))
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(violation="INSUFFICIENT_INFORMATION")))
        self.assertFalse(classify_pair(self.campaign,self.source,self.decision(violation="NON_VIOLATION"),self.fields())["operations"])
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision()))
        result=classify_pair(self.campaign,self.source,self.decision(),self.fields())
        self.assertTrue(result["operations"])
        self.assertEqual(result["province"],"Jawa Barat")
        self.assertEqual(result["case_key"],"12:42")

    def test_stale_and_qa_excluded(self):
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(source_integrity_digest="old"),self.fields()))
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(qa_audit_only=True),self.fields()))
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(),self.fields(source_integrity_digest="old")))
        self.source.provider_result_id="GATE1-QA-123"
        self.assertIsNone(classify_pair(self.campaign,self.source,self.decision(),self.fields()))

    def test_dates_and_incomplete_totals(self):
        self.assertEqual(str(publication_day("2026-12-07T01:00:00+08:00")),"2026-12-06")
        self.assertIsNone(publication_day("unknown"))
        self.assertEqual(str(publication_day("2026-12-17T17:00:00Z",wib=True)),"2026-12-18")
        self.assertEqual(str(publication_day("2026-12-17T16:59:59Z",wib=True)),"2026-12-17")
        self.assertEqual(str(publication_day("2026-12-17T18:00:00",wib=True)),"2026-12-18")
        self.assertEqual(str(publication_day("2026-12-18T00:30:00+08:00",wib=True)),"2026-12-17")
        self.assertIsNone(publication_day("unknown",wib=True))
        with self.assertRaises(HTTPException):
            date_bounds("2026-12-07","2026-12-01")
        result=unavailable_summary("REVIEWED_PAIR_SCAN_LIMIT")
        self.assertFalse(result["complete"])
        self.assertIsNone(result["operations"])
        self.assertIsNone(result["reputation"])

    def test_permission_before_read(self):
        from app.inbox_human_decisions import command_centre_summary
        with patch("app.inbox_human_gate._read_enabled"), patch("app.inbox_human_decisions._grant",side_effect=HTTPException(403)), patch("app.command_centre_reviewed.reviewed_summary") as read:
            with self.assertRaises(HTTPException):
                command_centre_summary(user=object(),db=object())
            read.assert_not_called()

    def test_compact_admission_wait_releases_connection(self):
        from unittest.mock import Mock
        from app.inbox_human_decisions import command_centre_summary
        db=Mock()
        with patch("app.inbox_human_gate._read_enabled"), \
             patch("app.inbox_human_decisions._grant",return_value={"id":"test"}), \
             patch("app.inbox_human_decisions._electoral_scan_slots") as slots, \
             patch("app.command_centre_reviewed.reviewed_summary") as read:
            def unavailable(*args,**kwargs):
                db.rollback.assert_called_once()
                return False
            slots.acquire.side_effect=unavailable
            with self.assertRaises(HTTPException) as failure:
                command_centre_summary(user=object(),db=db,electoral_workspace=True,electoral_compact=True)
            self.assertEqual(failure.exception.status_code,503)
            read.assert_not_called()
            slots.release.assert_not_called()

    def test_exact_text_caches_do_not_reuse_changed_text(self):
        from app.inbox_provinces import matching_source_provinces
        from app.command_centre_executive import source_theme_matches
        original=matching_source_provinces("Jawa Barat dan Bali")
        self.assertIn("Bali",original)
        original.clear()
        self.assertIn("Bali",matching_source_provinces("Jawa Barat dan Bali"))
        self.assertNotIn("Bali",matching_source_provinces("Jawa Barat saja"))
        self.assertIn("money_politics",dict(source_theme_matches("operations","tentang politik uang")))
        self.assertNotIn("money_politics",dict(source_theme_matches("operations","tentang daftar pemilih")))

    def test_sentiment_precedence_and_unknown(self):
        from app.inbox_publication_gate import reputation_sentiment
        self.assertEqual(reputation_sentiment(SimpleNamespace(id=1,sentiment="NEGATIVE"),SimpleNamespace(id=2,sentiment="POSITIVE"))["label"],"POSITIVE")
        self.assertEqual(reputation_sentiment(None,None)["label"],"UNCLASSIFIED")

    def test_direct_monitoring_without_officer_decision(self):
        assessment = SimpleNamespace(relevance_label="RELEVANT", model_version="SAVED",
            relevance_confidence="0.9", topic_labels_json='["Electoral Operations"]',
            potential_issue_signals_json="[]", public_concern_signals_json="[]")
        self.assertEqual(direct_intelligence(self.campaign,self.source,assessment),
                         {"operations":True,"reputation":False})
        assessment.topic_labels_json='["BAWASLU Reputation"]'
        self.assertEqual(direct_intelligence(self.campaign,self.source,assessment),
                         {"operations":False,"reputation":True})
        assessment.topic_labels_json='["Electoral Operations"]'
        assessment.public_concern_signals_json='[{"concern":"complaint procedure"}]'
        self.assertEqual(direct_intelligence(self.campaign,self.source,assessment),
                         {"operations":True,"reputation":True})

    def test_direct_monitoring_never_bypasses_existing_review_or_qa(self):
        assessment = SimpleNamespace(relevance_label="RELEVANT", model_version="SAVED",
            relevance_confidence="0.9", topic_labels_json='["Electoral Operations"]',
            potential_issue_signals_json="[]", public_concern_signals_json="[]")
        self.assertIsNone(direct_intelligence(self.campaign,self.source,assessment,decision_exists=True))
        self.assertIsNone(direct_intelligence(self.campaign,self.source,assessment,
                          review_state={"information_review_status":"HELD"}))
        self.assertIsNone(direct_intelligence(self.campaign,self.source,assessment,legacy_flag="FLAG_CONFIRMED"))
        self.assertIsNone(direct_intelligence(SimpleNamespace(id=9,name="Politik Uang"),self.source,assessment))
        assessment.potential_issue_signals_json='[{"signal_type":"POTENTIAL_VIOLATION","category_id":1,"evidence_quote":"not present in original"}]'
        self.assertIsNone(direct_intelligence(self.campaign,self.source,assessment))
        assessment.potential_issue_signals_json="[]"
        assessment.model_version="PRISM_PENDING_OPENAI"
        self.assertIsNone(direct_intelligence(self.campaign,self.source,assessment))

    def test_aggregate_and_evidence_use_same_record_filter(self):
        record = dict(reviewed=False, topics=["Campaign Rules", "Campaign Rules"],
                      concerns=["Information request"], mentions=["Jawa Barat"],
                      province="", date="2026-12-01", platform="News", sentiment="NEUTRAL")
        summary = empty_perspective()
        add_record(summary, record)
        self.assertEqual(summary["eligible_cases"], 1)
        self.assertEqual(summary["direct_records"], 1)
        self.assertEqual(summary["topics"]["Campaign Rules"], 1)
        self.assertEqual(summary["mentions"]["Jawa Barat"], 1)
        self.assertFalse(summary["provinces"])
        self.assertTrue(matches_record(record, "Jawa Barat", "Campaign Rules", "mention", "Jawa Barat"))
        self.assertFalse(matches_record(record, detail_kind="province", detail_key="Jawa Barat"))
        self.assertFalse(matches_record(record, topic="Other"))
        self.assertTrue(matches_record(record, detail_kind="sentiment", detail_key="NEUTRAL"))

    def test_potential_violation_helper_uses_explicit_flag_sources_only(self):
        summary=empty_perspective()
        # Merely seeing 265 records with saved relevance assessments is not
        # evidence of 265 potential violations.
        summary["eligible_cases"]=265
        summary["ai_assessed_records"]=265
        self.assertFalse(add_potential_violation_record(summary,"AI_RELEVANCE_ONLY"))
        self.assertFalse(add_potential_violation_record(summary,"UNVERIFIED_KEYWORD"))
        self.assertNotIn("potential_violation_records",summary)
        self.assertTrue(add_potential_violation_record(summary,"officer_flagged"))
        self.assertTrue(add_potential_violation_record(summary,"ai_review_leads"))
        self.assertEqual(summary["potential_violation_records"],2)
        self.assertEqual(summary["potential_violation_breakdown"],
                         {"officer_flagged":1,"ai_review_leads":1})

    def test_saved_labels_only_and_audit_reason(self):
        assessment = SimpleNamespace(topic_labels_json='["Campaign Rules","Campaign Rules",null]',
            public_concern_signals_json='[{"concern":"Information request"},{"evidence_quote":"not a concern label"}]')
        self.assertEqual(saved_labels(assessment), (["Campaign Rules"], ["Information request"]))
        self.assertEqual(direct_exclusion(None, self.source, {}, None), "NO_SAVED_ASSESSMENT")

    def test_region_basis_separates_mentions_and_jurisdiction(self):
        record = dict(mentions=["Jawa Barat"], province="Jawa Tengah", topics=["Campaign Rules"])
        self.assertTrue(matches_record(record, "Jawa Barat", region_basis="mention"))
        self.assertFalse(matches_record(record, "Jawa Barat", region_basis="jurisdiction"))
        self.assertTrue(matches_record(record, "Jawa Tengah", region_basis="jurisdiction"))
        self.assertFalse(matches_record(record, "Jawa Tengah", region_basis="mention"))

    def test_groups_use_officer_basis_not_ai_topic_and_exact_evidence_match(self):
        from app.command_centre_reviewed import evidence_groups, add_group
        record=dict(reviewed=True,violation_assessment="POTENTIAL_VIOLATION",correction_basis="MONEY_POLITICS",
                    topics=["Wrong AI label"],concerns=[],province="Jawa Barat",mentions=["Banten"],sentiment="NEUTRAL")
        groups=evidence_groups(record,"operations")
        self.assertEqual(len(groups),1)
        self.assertEqual((groups[0]["type"],groups[0]["label"]),("verify","MONEY_POLITICS"))
        record["groups"]=groups
        self.assertTrue(matches_record(record, detail_kind="group", detail_key=groups[0]["id"]))
        self.assertFalse(matches_record(record, detail_kind="group", detail_key="wrong"))
        totals={}
        add_group(totals,groups[0],record)
        self.assertEqual(totals[groups[0]["id"]]["reviewed"],1)
        self.assertEqual(totals[groups[0]["id"]]["jurisdictions"]["Jawa Barat"],1)
        self.assertEqual(totals[groups[0]["id"]]["mentions"]["Banten"],1)
        self.assertEqual(evidence_groups(record,"reputation")[0]["type"],"monitor")
        self.assertEqual(evidence_groups({**record,"reviewed":False},"operations")[0]["type"],"monitor")

    def test_region_aliases_are_equivalent(self):
        record=dict(province="DI Yogyakarta",mentions=[],topics=[])
        self.assertTrue(matches_record(record,"Daerah Istimewa Yogyakarta",region_basis="jurisdiction"))

    def test_executive_briefing_grounded_and_counted_per_record(self):
        from app.command_centre_executive import empty_briefing, add_briefing_record, finish_briefing
        b=empty_briefing()
        r={"reviewed":False,"date":"2026-12-01"}
        add_briefing_record(b,"operations","daftar pemilih dan politik uang; daftar pemilih",r,"1:2")
        add_briefing_record(b,"operations","no specific subject",r,"1:3")
        add_briefing_record(b,"operations","",{"reviewed":False},"1:4")
        result=finish_briefing(b)
        self.assertEqual((result["matched_records"],result["unmatched_records"],result["no_text_records"],result["undated_records"]),(1,2,1,1))
        self.assertEqual({x["key"]:x["records"] for x in result["themes"]},{"voter_data":1,"money_politics":1})
        self.assertTrue(all(x["evidence_refs"]==["1:2"] for x in result["themes"]))

    def test_executive_briefing_preserves_officer_classification_and_perspective(self):
        from app.command_centre_executive import record_themes
        r={"reviewed":True,"violation_assessment":"POTENTIAL_VIOLATION","correction_basis":"MONEY_POLITICS"}
        self.assertEqual(record_themes("operations","daftar pemilih",r),["money_politics"])
        self.assertEqual(record_themes("reputation","status laporan",r),["complaint_followup"])
        self.assertEqual(record_themes("operations","adptx",{}),[])
        self.assertEqual(record_themes("operations","",dict(r,correction_basis="OTHER_SPECIFIED")),["other_officer_basis"])

    def test_semantic_quote_validation_and_scope_fingerprint(self):
        from app import command_centre_semantic as s
        from copy import deepcopy
        records=[{"id":"1:2","excerpt":"A discussion of money politics in historical context."}]
        raw={"headline":"Discussion of reported practices","summary":"Historical discussion needs context.",
             "focus":"Check the source context","prevention":"If relevant, review guidance","direction":"Review original evidence",
             "gaps":["Event date uncertain"],"observations":[{"title":"Historical discussion","finding":"Source discusses money politics.",
             "context":"Discussion, not confirmed incident","evidence":[{"record_number":1,"segment_number":1}]}]}
        evidence=s.validate(raw,records)["observations"][0]["evidence"][0]
        self.assertEqual(evidence,{"id":"1:2","quote":records[0]["excerpt"]})
        for rn,sn in [(9,1),(1,9),(0,1),(1,0),(True,1),(1,"1")]:
            bad=deepcopy(raw);bad["observations"][0]["evidence"]=[{"record_number":rn,"segment_number":sn}]
            with self.assertRaises(ValueError):s.validate(bad,records)
        first=s.fingerprint_start();second=s.fingerprint_start()
        s.fingerprint_record(first,"1:2","same",{"reviewed":True},1,2,3)
        s.fingerprint_record(second,"1:2","same",{"reviewed":True},2,2,3)
        self.assertNotEqual(first.hexdigest(),second.hexdigest())
        a={"id":"1","role":"National Administrator"};b={"id":"2","role":"National Administrator"}
        self.assertNotEqual(s.cache_key(a,{},"operations","en","abc"),s.cache_key(b,{},"operations","en","abc"))
        self.assertNotEqual(s.cache_key(a,{},"operations","en","abc"),s.cache_key(a,{},"reputation","en","abc"))

    def test_semantic_no_provider_on_read_and_denial(self):
        from app import command_centre_semantic as s
        with patch.object(s,"enabled",return_value=True),patch("app.command_centre_semantic.httpx.Client") as client:
            state=s.semantic_state({"id":"viewer"},{}, "operations","test",1)
            self.assertFalse(state["can_generate"])
            with self.assertRaises(HTTPException):s.generate({"id":"viewer"},{}, "operations","en","test",[],1)
            client.assert_not_called()

    def test_semantic_failed_request_cooldown(self):
        from app import command_centre_semantic as s
        key="unit-test-failure-key"
        try:
            self.assertFalse(s.failure_pending(key))
            s.mark_failure(key)
            self.assertTrue(s.failure_pending(key))
            self.assertFalse(s.failure_pending("another-key"))
        finally:
            with s.CACHE_LOCK:s.FAILURES.pop(key,None)

    def test_saved_briefing_reuses_only_exact_quote_and_preserves_officer(self):
        from types import SimpleNamespace
        from app.command_centre_saved_briefing import saved_context, empty_saved, add_saved
        from app.command_centre_semantic import input_record
        source="A public discussion of complaint procedures and access to reports."
        a=SimpleNamespace(model_version="SAVED",public_concern_signals_json='[{"concern":"Complaint procedure access","evidence_quote":"discussion of complaint procedures"},{"concern":"Unsupported","evidence_quote":"fabricated statement"}]')
        ctx=saved_context(a,source,{"reviewed":False})
        self.assertEqual(len(ctx),1)
        self.assertEqual(ctx[0]["description"],"Complaint procedure access")
        self.assertEqual(saved_context(a,source,{"reviewed":True}),[])
        self.assertEqual(saved_context(SimpleNamespace(model_version="PRISM_PENDING_OPENAI"),source,{}),[])
        out=empty_saved()
        add_saved(out,ctx,{},"1:2")
        add_saved(out,ctx,{},"1:3")
        self.assertEqual(out["annotated_records"],2)
        self.assertEqual(len(out["observations"]),1)
        row=input_record("1:2","x"*2000+source,{},ctx)
        self.assertIn(ctx[0]["quote"],row["excerpt"])
        self.assertEqual(row["saved_annotation"],ctx[0]["description"])
        self.assertTrue(row["truncated"])

    def test_semantic_diagnostics_and_exact_whitespace_recovery(self):
        import httpx
        from app import command_centre_semantic as s
        self.assertEqual(s.original_quote("report describes election concerns","The report describes\n  election concerns today"),"report describes\n  election concerns")
        self.assertIsNone(s.original_quote("report invents election concerns","The report describes election concerns today"))
        self.assertIsNone(s.original_quote("report describes, election concerns","The report describes election concerns today"))
        self.assertEqual(s.failure_code(ValueError("incomplete response")),"OUTPUT_INCOMPLETE")
        self.assertEqual(s.failure_code(ValueError("unrecognized evidence or inexact quote")),"EVIDENCE_VALIDATION")
        self.assertEqual(s.failure_code(httpx.ReadTimeout("private content")),"PROVIDER_TIMEOUT")
        req=httpx.Request("POST","https://example.invalid")
        res=httpx.Response(429,request=req)
        self.assertEqual(s.failure_code(httpx.HTTPStatusError("private body",request=req,response=res)),"PROVIDER_HTTP_429")
        self.assertEqual(s.failure_code(ValueError("private content")),"OUTPUT_VALIDATION")

    def test_numbered_source_segments_are_exact_and_scoped(self):
        from app import command_centre_semantic as s
        source=("Kalimat sumber asli dengan konteks pemilihan.\n"*24).strip()
        records=[{"id":"22:70","excerpt":source,"saved_annotation":"AI draft"},
                 {"id":"22:71","excerpt":"Another authorized source describes a procedural concern."}]
        sent=s.provider_records(records)
        self.assertEqual(sent[0]["record_number"],1)
        self.assertEqual(sent[1]["record_number"],2)
        self.assertNotIn("id",sent[0])
        self.assertNotIn("excerpt",sent[0])
        for segment in sent[0]["segments"].values():
            self.assertIn(segment,source)
            self.assertTrue(12<=len(segment)<=240)
        self.assertEqual(list(sent[0]["segments"].values()),s.source_segments(source))
        self.assertEqual(s.source_segments("   "),[])
        raw={"headline":"Procedural concern","summary":"Source raises an issue.",
             "focus":"Examine the procedure","prevention":"Review guidance","direction":"Confirm the source context",
             "gaps":["Timing is uncertain"],"observations":[{"title":"Reported issue","finding":"A procedure is discussed.",
             "context":"Unverified source","evidence":[{"record_number":1,"segment_number":2},{"record_number":2,"segment_number":1}]}]}
        refs=s.validate(raw,records)["observations"][0]["evidence"]
        self.assertEqual(refs,[{"id":"22:70","quote":sent[0]["segments"]["2"]},{"id":"22:71","quote":sent[1]["segments"]["1"]}])
        raw["observations"][0]["evidence"].append({"record_number":3,"segment_number":1})
        with self.assertRaises(ValueError):s.validate(raw,records)

    def test_v114_saved_production_summary_uses_source_quote_and_hash(self):
        import hashlib,json
        from app.command_centre_saved_briefing import inspect_saved,empty_saved,add_saved
        source="Original Source discusses a procedural concern in an election."
        draft={"player":"Public Concerns","summary":"A procedural concern is described.",
               "source_quote":"original source discusses a procedural concern",
               "source_text_sha256":hashlib.sha256(source.strip().encode("utf-8")).hexdigest(),
               "provenance":"PRODUCTION_AI_PIPELINE","status":"AI_DRAFT_REQUIRES_HUMAN_REVIEW",
               "legal_violation_confirmed":False}
        a=SimpleNamespace(model_version="SAVED",player_summaries_json=json.dumps([draft]),
                          attention_assessment_json=json.dumps({"evidence_quote":source}),
                          sentiment_explanation="Saved explanation")
        items,c=inspect_saved(a,source,{"reviewed":False})
        self.assertEqual(items[0]["quote"],"Original Source discusses a procedural concern")
        self.assertTrue(c["fields"]["SAVED_SUMMARY"]["reusable"])
        self.assertTrue(c["attention_source_anchored"])
        self.assertTrue(c["sentiment_explanation_present"])
        out=empty_saved()
        add_saved(out,items,{},"1:2",c)
        self.assertEqual(out["coverage"]["fields"]["SAVED_SUMMARY"]["reusable"],1)
        self.assertEqual(out["coverage"]["eligible_records"],1)
        self.assertEqual(inspect_saved(a,source,{"reviewed":True})[0],[])
        self.assertEqual(inspect_saved(a,source+" Changed.",{})[0],[])
        self.assertTrue(inspect_saved(a,source+" Changed.",{})[1]["summary_fingerprint_mismatch"])
        a.player_summaries_json=json.dumps([{**draft,"player":"Potential Violations"}])
        self.assertEqual(inspect_saved(a,source,{})[0],[])
        self.assertTrue(inspect_saved(a,source,{})[1]["summary_nonreusable_player"])
        a.player_summaries_json=json.dumps([{**draft,"source_text_sha256":None}])
        self.assertTrue(inspect_saved(a,source,{})[1]["summary_fingerprint_missing"])

    def test_v114_dry_run_matches_provider_payload_and_no_call(self):
        from app import command_centre_semantic as s
        selection={"date_from":None,"date_to":None,"topic":""}
        records=[s.input_record("1:2","An original source describes a procedural concern.",{})]
        with patch.object(s.httpx,"Client") as client:
            d=s.input_diagnostics(selection,"operations",records,1)
            self.assertTrue(d["ready"])
            self.assertFalse(d["provider_called"])
            self.assertEqual(d["payload_chars"],len(s.input_body(selection,"operations","en",records)))
            self.assertEqual(d["payload_chars"],len(s.input_body(selection,"operations","id",records)))
            self.assertEqual(s.input_diagnostics(selection,"operations",records,161)["reason"],"RECORD_LIMIT_OR_INCOMPLETE")
            self.assertEqual(s.input_diagnostics(selection,"operations",[],0)["reason"],"NO_ELIGIBLE_RECORDS")
            with patch.object(s,"MAX_PAYLOAD_CHARS",10):
                self.assertEqual(s.input_diagnostics(selection,"operations",records,1)["reason"],"PAYLOAD_LIMIT")
            client.assert_not_called()
        with self.assertRaises(HTTPException) as error:
            s.reject("BUSY","A semantic briefing is already running","operations",1)
        self.assertEqual(error.exception.status_code,409)
        self.assertIn("(BUSY)",error.exception.detail)

    def test_priority_group_saved_example_and_actual_distribution(self):
        from app.command_centre_reviewed import add_group
        group={"id":"group","type":"monitor","basis":"SAVED_AI_TOPIC","label":"Public Concern"}
        record={"reviewed":False,"province":"","mentions":[],"sentiment":"NEUTRAL","platform":"News","date":"2026-12-01"}
        context=[{"kind":"SAVED_CONCERN","description":"A procedural concern","quote":"Original quoted source"}]
        totals={}
        add_group(totals,group,record,context,"1:2")
        add_group(totals,group,{**record,"platform":"Forum","date":"2026-12-02"},[],"1:3")
        add_group(totals,group,{**record,"reviewed":True},context,"1:4")
        g=totals["group"]
        self.assertEqual(g["total"],3)
        self.assertEqual(g["annotated_records"],1)
        self.assertEqual(g["sample_annotation"]["case_key"],"1:2")
        self.assertEqual(g["sample_annotation"]["quote"],"Original quoted source")
        self.assertEqual(dict(g["platforms"]),{"News":2,"Forum":1})
        self.assertEqual(dict(g["publication_days"]),{"2026-12-01":2,"2026-12-02":1})

    def test_regional_context_topics_and_jurisdiction_are_separate_and_scoped(self):
        from app.command_centre_regional_context import add_regional,finish_regional
        out={}
        officer={"geographic_scope":"Nationwide"}
        add_regional(out,officer,{"mentions":["Jawa Barat","Bali"],"province":"","reviewed":False,"date":"2026-12-01"},
                     "Jawa Barat dan Bali membahas data pemilih dan politik uang.",[],"1:2")
        add_regional(out,officer,{"mentions":["Jawa Barat"],"province":"Jawa Barat","reviewed":True,"correction_basis":"MONEY_POLITICS"},
                     "Laporan politik uang di Jawa Barat.",[],"1:3")
        add_regional(out,officer,{"mentions":["Jawa Barat"],"province":"","reviewed":False},
                     "Diskusi umum.",[],"1:4")
        finish_regional(out)
        self.assertEqual(out["32"]["mentions"]["records"],3)
        self.assertEqual(out["32"]["mentions"]["unmatched_records"],1)
        self.assertEqual(out["32"]["mentions"]["themes"][0]["key"],"money_politics")
        self.assertEqual(out["32"]["mentions"]["themes"][0]["records"],2)
        self.assertIn("politik uang",out["32"]["mentions"]["themes"][0]["example"]["quote"])
        self.assertEqual(out["32"]["jurisdiction"]["officer_bases"]["MONEY_POLITICS"],1)
        self.assertEqual(out["51"]["jurisdiction"]["records"],0)
        limited={}
        add_regional(limited,{"geographic_scope":"Province","province":"Bali"},
                     {"mentions":["Jawa Barat","Bali"],"province":"","reviewed":False},"data pemilih",[],"1:2")
        self.assertEqual(set(limited),{"51"})

    def test_regional_brief_scoped_counts_overlap_and_recorded_city(self):
        from app.command_centre_regional_context import add_regional,finish_regional
        out={}
        officer={"geographic_scope":"Nationwide"}
        record={"mentions":["Jawa Barat","Bali"],"province":"Jawa Barat","city":"Kota Bandung","reviewed":True,"correction_basis":"MONEY_POLITICS","platform":"News","date":"2026-12-01"}
        add_regional(out,officer,record,"politik uang",[],"1:2",target_code="32")
        add_regional(out,officer,{"mentions":["Jawa Barat"],"province":"","reviewed":False},"data pemilih",[],"1:3",target_code="32")
        finish_regional(out)
        self.assertEqual(set(out),{"32"})
        row=out["32"]
        self.assertEqual(row["related_records"],2)
        self.assertEqual(row["overlap_records"],1)
        self.assertEqual(row["mentions"]["records"],2)
        self.assertEqual(row["jurisdiction"]["records"],1)
        self.assertEqual(row["regencies"]["Kota Bandung"],1)
        self.assertEqual(row["platforms"]["News"],1)
        self.assertEqual(row["undated_records"],1)

    def test_priority_source_subjects_count_only_supplied_group_matches(self):
        from app.command_centre_reviewed import add_group
        group={"id":"group","type":"monitor","basis":"SAVED_AI_TOPIC","label":"Public Concern"}
        record={"reviewed":False,"province":"","mentions":[],"sentiment":"NEUTRAL","platform":"News","date":"2026-12-01"}
        totals={}
        add_group(totals,group,record,source_themes=["voter_data","money_politics","voter_data"])
        add_group(totals,group,record,source_themes=["money_politics"])
        add_group(totals,group,record)
        self.assertEqual(totals["group"]["source_themes"],{"voter_data":1,"money_politics":2})
        self.assertEqual(totals["group"]["source_theme_records"],2)
        self.assertEqual(totals["group"]["total"],3)

    def test_electoral_workspace_saved_mixed_classification_and_alert_gate(self):
        from app.command_centre_reviewed import electoral_review_alert
        assessment=SimpleNamespace(relevance_label="RELEVANT", model_version="SAVED",
            relevance_confidence="0.9",topic_labels_json='["Public Information","BAWASLU Reputation"]',
            potential_issue_signals_json="[]",public_concern_signals_json="[]")
        self.assertEqual(direct_intelligence(self.campaign,self.source,assessment,electoral_workspace=True),
                         {"operations":True,"reputation":True})
        for value in ("UNCERTAIN","INSUFFICIENT_INFORMATION","UNABLE_TO_DETERMINE"):
            pending=self.decision(relevance=value,violation=None)
            self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment,event=pending))
            self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment,event=self.decision(violation=value)))
        self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment,event=self.decision()))
        jurisdiction_only=self.fields(snapshot={"incident_jurisdiction":json.dumps({"country":"Indonesia","province":"Jawa Barat"})})
        parties_only=self.fields(snapshot={"candidate_names":json.dumps([{"name":"Example","role":"Reported party"}])})
        for snapshot,group,missing in [(jurisdiction_only,"involved_parties",{"involved_party"}),
                                       (parties_only,"incident_jurisdiction",{"country","province"})]:
            incomplete=electoral_review_alert(self.campaign,self.source,assessment,event=self.decision(),field_event=snapshot)
            self.assertEqual(incomplete["status"],"OFFICER_FIELDS_INCOMPLETE")
            self.assertEqual(incomplete["missing_group"],group)
            self.assertEqual(set(incomplete["missing_fields"]),missing)
        self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment,event=self.decision(),field_event=self.fields(source_integrity_digest="stale")))
        self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment,event=self.decision(),field_event=self.fields()))
        self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment,event=self.decision(relevance="NOT_RELEVANT")))
        self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment,event=self.decision(qa_audit_only=True)))
        assessment.model_version="PRISM_PENDING_OPENAI"
        self.assertIsNone(electoral_review_alert(self.campaign,self.source,assessment))

    def test_ai_priority_requires_explicit_source_supported_high_relevance_signal(self):
        from app.command_centre_reviewed import ai_priority_signals, direct_intelligence
        from copy import deepcopy
        source = SimpleNamespace(text_content="Example actor allegedly distributed cash to voters in Jawa Barat.")
        signal = {"category_id":1,"signal_type":"POTENTIAL_VIOLATION",
                  "evidence_quote":source.text_content,"alleged_actor":"Example actor",
                  "alleged_activity":"distributed cash to voters",
                  "attribution_status":"SOURCE_ALLEGATION_UNVERIFIED"}
        assessment = SimpleNamespace(model_version="SAVED",relevance_label="RELEVANT",relevance_confidence="HIGH",
                                     topic_labels_json='["Electoral Operations"]',potential_issue_signals_json=json.dumps([signal]))
        self.assertEqual(len(ai_priority_signals(assessment,source)),1)
        # This never changes the direct operational review gate.
        self.assertIsNone(direct_intelligence(self.campaign,source,assessment,electoral_workspace=True))
        for confidence in ("MEDIUM","LOW",""):
            weak=deepcopy(assessment);weak.relevance_confidence=confidence
            self.assertEqual(ai_priority_signals(weak,source),[])
        for label in ("UNCERTAIN","IRRELEVANT"):
            weak=deepcopy(assessment);weak.relevance_label=label
            self.assertEqual(ai_priority_signals(weak,source),[])
        for change in ({"evidence_quote":"invented unsupported quote"},{"alleged_actor":"Unmentioned actor"},
                       {"signal_provenance":"KEYWORD_SCREENING"},{"attribution_status":""},{"signal_type":"OTHER"}):
            weak=deepcopy(assessment);weak.potential_issue_signals_json=json.dumps([{**signal,**change}])
            self.assertEqual(ai_priority_signals(weak,source),[])
        for status in ("HELD","REVALIDATION_REQUIRED","EXCLUDED"):
            self.assertEqual(ai_priority_signals(assessment,source,state={"information_review_status":status}),[])
        for flag in ("FLAG_DISMISSED","FURTHER_INVESTIGATION","FLAG_CONFIRMED"):
            self.assertEqual(ai_priority_signals(assessment,source,legacy_flag=flag),[])
        reported={"category_id":1,"signal_type":"REPORTED_INCIDENT","signal_provenance":"AI_REPORTED_INCIDENT",
                  "evidence_quote":source.text_content,"explanation":"Source reports a specific alleged payment.","time_context":"CURRENT"}
        assessment.potential_issue_signals_json=json.dumps([reported])
        self.assertEqual(len(ai_priority_signals(assessment,source)),1)
        assessment.model_version="PRISM_PENDING_OPENAI"
        self.assertEqual(ai_priority_signals(assessment,source),[])

    def test_situation_analysis_preserves_provenance_and_deduplicates_text(self):
        from app.command_centre_situation import empty_situation, add_situation, finish_situation
        state=empty_situation()
        monitor={"reviewed":False,"groups":[],"date":"2026-12-01"}
        officer={"reviewed":True,"correction_basis":"MONEY_POLITICS",
                 "officer_review":{"violation_rationale":"Officer rationale retained"},
                 "province":"Jawa Barat","date":"2026-12-02"}
        body="The public discussion of money politics is historical."
        add_situation(state,body,monitor,[{"description":"Saved AI interpretation","quote":"discussion of money politics"}],"12:1")
        add_situation(state,body.upper(),monitor,[],"13:1")
        # Distinct text contains another phrase, but the officer basis takes precedence.
        add_situation(state,"Daftar pemilih is discussed in the original report.",officer,
                      [{"description":"Do not resurrect old AI","quote":"Daftar pemilih"}],"12:2")
        add_situation(state,"A routine unclassified announcement.",monitor,[],"12:3")
        result=finish_situation(state)
        self.assertEqual((result["eligible_records"],result["classified_records"],result["unclassified_records"]),(4,3,1))
        self.assertEqual(len(result["observations"]),1)
        row=result["observations"][0]
        self.assertEqual(row["key"],"money_politics")
        self.assertEqual((row["distinct_texts"],row["direct_records"],row["reviewed_records"]),(2,2,1))
        self.assertEqual((row["distinct_reviewed_texts"],row["distinct_monitoring_texts"]),(1,1))
        self.assertEqual([e["case_key"] for e in row["examples"]],["12:2","12:1"])
        self.assertEqual([e["description"] for e in row["examples"]],["Officer rationale retained","Saved AI interpretation"])
        self.assertEqual(row["examples"][1]["quote"],"discussion of money politics")
        self.assertFalse(result["provider_called"])
        # Reposted content across routes is still only one distinct text.
        same=empty_situation()
        add_situation(same,body,monitor,[],"12:1")
        add_situation(same,body,officer,[],"13:1")
        row=finish_situation(same)["observations"][0]
        self.assertEqual((row["distinct_texts"],row["distinct_reviewed_texts"],row["distinct_monitoring_texts"]),(1,1,0))
        self.assertEqual(row["examples"][0]["basis"],"OFFICER_DECISION")
        self.assertEqual(finish_situation(empty_situation())["observations"],[])

    def test_situation_narrative_uses_volume_and_distinct_recurring_references(self):
        from app.command_centre_situation import empty_situation, add_situation, finish_situation
        from app.command_centre_narrative import METHOD
        state=empty_situation()
        monitor={"reviewed":False,"groups":[],"date":"2026-12-01"}
        officer={"reviewed":True,"correction_basis":"VOTER_REGISTRATION_VOTING_IRREGULARITIES",
                 "officer_review":{"violation_rationale":"Current officer rationale"}}
        texts=[
            "Politik uang. KDM Cek Sistem E-Voting Pilkades Karawang. Pembahasan pertama.",
            "Politik uang. KDM Cek Sistem E-Voting Pilkades Karawang. Pembahasan kedua.",
            "Politik uang. KDM Cek Sistem E-Voting Pilkades Karawang. Pembahasan ketiga.",
            "Politik uang. Denny Indrayana Bahas Oligarki. Sumber pertama.",
            "Politik uang. Denny Indrayana Bahas Oligarki. Sumber kedua.",
        ]
        for i,body in enumerate(texts,1):
            add_situation(state,body,monitor,[],"12:"+str(i))
        # A duplicate campaign link and a verbatim repost are not distinct text.
        add_situation(state,texts[0],monitor,[],"13:1")
        add_situation(state,texts[0].upper(),monitor,[],"12:9")
        add_situation(state,"Daftar pemilih memerlukan pemeriksaan.",officer,[],"12:6")
        result=finish_situation(state)
        narrative=result["narrative"]
        self.assertEqual(narrative["method"],METHOD)
        self.assertEqual(len(narrative["highlights"]),2)
        self.assertEqual([h["distinct_texts"] for h in narrative["highlights"]],[3,2])
        for h in narrative["highlights"]:
            self.assertTrue(any(h["phrase"] in body for body in texts))
            self.assertTrue(h["case_key"].startswith("12:"))
        for lang in ("id","en"):
            p=narrative["paragraphs"][lang]
            self.assertEqual(len(p),2)
            self.assertIn("7",p[0])
            self.assertIn("1",p[1])
            self.assertIn("7",p[1])
            self.assertIn(narrative["highlights"][0]["phrase"],p[0])
            self.assertLessEqual(len((" ".join(p)).split()),130)
        self.assertIn("politik uang",narrative["paragraphs"]["id"][0])
        self.assertIn("pendaftaran dan akurasi data pemilih",narrative["paragraphs"]["id"][1])
        self.assertFalse(result["provider_called"])

    def test_situation_narrative_omits_unsupported_and_duplicate_references(self):
        from app.command_centre_situation import empty_situation, add_situation, finish_situation
        m={"reviewed":False,"groups":[]}
        state=empty_situation()
        body="Politik uang. KDM Cek Sistem E-Voting Pilkades Karawang."
        for ref in ("12:1","13:1","12:2"):
            add_situation(state,body,m,[] ,ref)
        add_situation(state,"Politik uang. Other unrelated evidence.",m,
                      [{"quote":"Invented Named Event Alpha Beta","description":"Not in source"}],"12:3")
        output=finish_situation(state)["narrative"]
        self.assertEqual(output["highlights"],[])
        self.assertIn("Belum ditemukan rujukan spesifik berulang",output["paragraphs"]["id"][0])
        self.assertNotIn("Invented",str(output))
        self.assertEqual(finish_situation(empty_situation())["narrative"]["paragraphs"],{"id":[],"en":[]})
        unmatched=empty_situation()
        add_situation(unmatched,"General text",m,[],"12:7")
        words=finish_situation(unmatched)["narrative"]["paragraphs"]["id"]
        self.assertEqual(len(words),2)
        self.assertIn("belum ada topik spesifik",words[0])

    def test_electoral_workspace_live_pair_integration_and_revision(self):
        """Exercise the real bounded ORM scan in an isolated in-memory database."""
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.db import Base
        from app.models import (MonitoringCampaign, SocialListeningRun, SocialListeningResult,
                                CampaignEvidence, EvidenceAssessment, AuditEvent, EvidenceReview)
        from app.officer_sentiment import OfficerSentimentCorrection
        from app.inbox_gate_integrity import GATE1_AUDIT_SUBJECT
        from app.inbox_publication_gate import OPERATIONAL_ACTION
        from app.command_centre_reviewed import reviewed_summary, DECISION_ACTION
        engine=create_engine("sqlite://")
        models=(MonitoringCampaign,SocialListeningRun,SocialListeningResult,CampaignEvidence,
                EvidenceAssessment,AuditEvent,EvidenceReview,OfficerSentimentCorrection)
        Base.metadata.create_all(engine,tables=[m.__table__ for m in models])
        self.addCleanup(engine.dispose)
        officer={"id":"test","role":"National Analyst","status":"Active","geographic_scope":"Nationwide"}
        with Session(engine) as db, patch("app.command_centre_reviewed._result_in_scope",
                side_effect=lambda db,p,source:source.run_id==1):
            db.add_all([MonitoringCampaign(id=i,name="Campaign "+str(i),created_by="test",status="ACTIVE")
                        for i in (12,13,9)])
            db.add_all([SocialListeningRun(id=1),SocialListeningRun(id=2)])
            texts="Public discussion in Jawa Barat about electoral procedures and potential inducements."
            sources={}
            for i in range(1,16):
                source=SocialListeningResult(id=i,run_id=2 if i==9 else 1,
                    provider="SOCIALCRAWL",provider_result_id="ordinary-"+str(i),
                    platform="youtube",published_at="2026-12-01T12:00:00Z",text_content=texts)
                db.add(source);sources[i]=source
                db.add(CampaignEvidence(campaign_id=9 if i==8 else 12,result_id=i,
                    match_method="WATCHLIST_ACCOUNT" if i==10 else "KEYWORD"))
            db.add(CampaignEvidence(campaign_id=13,result_id=1))
            db.flush()
            def assessed(cid,rid,version=1,relevance="RELEVANT",model="SAVED",topics=None,signals=None):
                db.add(EvidenceAssessment(campaign_id=cid,result_id=rid,
                    assessment_version=version,model_version=model,relevance_label=relevance,
                    relevance_confidence="0.9",topic_labels_json=json.dumps(topics or ["Electoral Operations"]),
                    potential_issue_signals_json=json.dumps(signals or []),public_concern_signals_json="[]"))
            for i in range(1,16):
                assessed(9 if i==8 else 12,i,relevance="IRRELEVANT" if i==2 else "UNCERTAIN" if i==11 else "RELEVANT",
                    model="PRISM_PENDING_OPENAI" if i==7 else "SAVED",
                    signals=[{"signal_type":"POTENTIAL_VIOLATION","category_id":1,
                              "evidence_quote":"electoral procedures and potential inducements"}] if i==3 else None)
            assessed(12,1,version=2,topics=["Public Information","BAWASLU Reputation"])
            assessed(13,1)
            def event(rid,relevance,violation=None,basis=""):
                row=AuditEvent(subject_type=GATE1_AUDIT_SUBJECT,subject_id=f"12:{rid}",action=DECISION_ACTION,
                    changes_json=json.dumps({"decision":{"election_relevance":relevance,
                        "violation_assessment":violation,"correction_basis":basis,
                        "violation_rationale":"Current saved rationale for verification"},
                        "source_integrity_digest":source_integrity_digest(sources[rid]),
                        "canonical_ai_assessment_preserved":True,"qa_audit_only":False}))
                db.add(row);db.flush();return row.id
            def fields(rid,complete,jurisdiction=True):
                db.add(AuditEvent(subject_type=GATE1_AUDIT_SUBJECT,subject_id=f"12:{rid}",action=OPERATIONAL_ACTION,
                    changes_json=json.dumps({"source_integrity_digest":source_integrity_digest(sources[rid]),
                        "qa_audit_only":False,"snapshot":{"incident_jurisdiction":json.dumps(
                        {"country":"Indonesia","province":"Jawa Barat"} if jurisdiction else {}),
                        "candidate_names":json.dumps([{"name":"Example","role":"Reported party"}] if complete else [])}})))
            revision=event(2,"RELEVANT","POTENTIAL_VIOLATION","MONEY_POLITICS")
            fields(2,True)
            event(4,"UNCERTAIN")
            event(5,"RELEVANT","POTENTIAL_VIOLATION","MONEY_POLITICS")
            fields(5,False)
            event(6,"NOT_RELEVANT")
            event(12,"RELEVANT","NON_VIOLATION")
            event(13,"RELEVANT","POTENTIAL_VIOLATION","MONEY_POLITICS")
            event(14,"RELEVANT","POTENTIAL_VIOLATION","MONEY_POLITICS")
            fields(14,True,jurisdiction=False)
            event(15,"RELEVANT","UNABLE_TO_DETERMINE")
            # Include a fresh saved information event to catch accidental lazy
            # loads of actor/time after the compact path releases its connection.
            assessment=db.query(EvidenceAssessment).filter_by(campaign_id=12,result_id=1,assessment_version=2).one()
            db.add(AuditEvent(subject_type=GATE1_AUDIT_SUBJECT,subject_id="12:1",
                action="GATE1_INFORMATION_DECISION",actor_id="test",occurred_at="2026-12-02T00:00:00Z",
                changes_json=json.dumps({"status":"OFFICER_VERIFIED","assessment_id":assessment.id,
                    "sentiment_correction_id":None,"source_integrity_digest":source_integrity_digest(sources[1])})))
            db.commit()
            def summary(**kwargs):
                return reviewed_summary(db,officer,electoral_workspace=True,**kwargs)
            def compact(**kwargs):
                # HTTP path has its own read-only session. Assert that heavy
                # analysis runs without holding a database connection.
                from app.command_centre_reviewed import add_situation
                with Session(engine) as read_db:
                    def connection_free(*args,**kw):
                        self.assertFalse(read_db.in_transaction())
                        return add_situation(*args,**kw)
                    with patch("app.command_centre_reviewed.add_situation",side_effect=connection_free), \
                         patch("app.command_centre_reviewed.semantic.input_diagnostics",side_effect=AssertionError("legacy diagnostics not requested")):
                        result=reviewed_summary(read_db,officer,electoral_workspace=True,electoral_compact=True,**kwargs)
                    self.assertFalse(read_db.in_transaction())
                    return result
            response=summary()
            compact_response=compact()
            self.assertTrue(compact_response["complete"])
            self.assertIsNone(compact_response["reputation"])
            self.assertNotIn("semantic",compact_response["operations"])
            self.assertEqual(compact_response["operations"]["ai_briefing"]["status"],"DISABLED")
            for key,value in compact_response["operations"].items():
                if key != "ai_briefing":
                    self.assertEqual(value,response["operations"][key],key)
            self.assertEqual(compact_response["filter_options"]["operations"],response["filter_options"]["operations"])
            self.assertTrue(response["complete"])
            op=response["operations"]
            self.assertEqual((op["eligible_cases"],op["direct_records"],op["reviewed_cases"]),(3,2,1))
            # All three eligible pairs have saved completed AI assessments,
            # including the officer-reviewed pair. The count is not direct_records.
            self.assertEqual(op["ai_assessed_records"],3)
            # Exactly three officer-recorded POTENTIAL_VIOLATION decisions:
            # one complete operational case and two missing-field review leads.
            # Another 3 AI relevance assessments do not imply three AI flags.
            self.assertEqual(op["potential_violation_records"],3)
            self.assertEqual(op["potential_violation_breakdown"],
                             {"officer_flagged":3,"ai_review_leads":0})
            self.assertEqual(compact(region="Jawa Barat")["operations"]["potential_violation_records"],3)
            self.assertEqual(compact(region="Jawa Tengah")["operations"]["potential_violation_records"],0)
            self.assertEqual(compact(region="Jawa Barat")["operations"]["ai_assessed_records"],3)
            self.assertEqual(compact(region="Jawa Tengah")["operations"]["ai_assessed_records"],0)
            analysis=op["situation_analysis"]
            self.assertEqual((analysis["eligible_records"],analysis["classified_records"],analysis["distinct_texts"]),(3,3,1))
            self.assertFalse(analysis["provider_called"])
            self.assertEqual(len(analysis["narrative"]["paragraphs"]["id"]),2)
            self.assertEqual(analysis["narrative"]["highlights"],[])
            self.assertIn("1 catatan telah ditinjau petugas",analysis["narrative"]["paragraphs"]["id"][1])
            self.assertEqual(analysis["observations"][0]["examples"][0]["case_key"],"12:2")
            exact=summary(detail_view="operations",detail_kind="case",detail_key="12:2")
            self.assertEqual(exact["evidence"]["total"],1)
            self.assertEqual(exact["evidence"]["items"][0]["result_id"],"2")
            for excluded in ("12:5","12:9","9:8","12:13","12:14"):
                self.assertEqual(summary(detail_view="operations",detail_kind="case",detail_key=excluded)["evidence"]["total"],0)
            self.assertEqual(summary(region="Jawa Tengah",detail_view="operations",detail_kind="case",detail_key="12:2")["evidence"]["total"],0)
            self.assertEqual(summary(region="Jawa Barat")["operations"]["situation_analysis"]["eligible_records"],3)
            regional_full=summary(region="Jawa Barat")["operations"]
            for key,value in compact(region="Jawa Barat")["operations"].items():
                if key != "ai_briefing":
                    self.assertEqual(value,regional_full[key],key)
            for query in (dict(detail_kind="all"),dict(detail_kind="case",detail_key="12:2"),
                          dict(detail_kind="additional_violation"),dict(detail_kind="review_alert"),
                          dict(detail_kind="all",detail_offset=1),dict(detail_kind="all",region="Jawa Tengah")):
                full_detail=summary(detail_view="operations",**query)
                compact_detail=compact(detail_view="operations",**query)
                self.assertEqual(compact_detail["evidence"],full_detail["evidence"])
                self.assertIsNone(compact_detail["operations"])
                self.assertIsNone(compact_detail["reputation"])
            self.assertEqual(op["review_alerts"]["total"],2)
            self.assertEqual(dict(op["review_alerts"]["by_status"]),{"AI_REVIEW_REQUIRED":2})
            self.assertEqual(op["additional_violation_insights"]["total"],2)
            self.assertEqual(dict(op["additional_violation_insights"]["by_missing_group"]),
                             {"incident_jurisdiction":1,"involved_parties":1})
            group=next(g for g in op["groups"] if g["type"]=="verify")
            self.assertEqual(compact(detail_view="operations",detail_kind="group",detail_key=group["id"])["evidence"],
                summary(detail_view="operations",detail_kind="group",detail_key=group["id"])["evidence"])
            self.assertEqual(group["sample_officer_review"]["decision_revision"],revision)
            self.assertIsNone(group["sample_annotation"])
            self.assertEqual(group["sample_officer_review"]["violation_rationale"],"Current saved rationale for verification")
            all_evidence=summary(detail_view="operations",detail_kind="all")["evidence"]
            self.assertEqual(all_evidence["total"],3)
            self.assertEqual({(r["campaign_id"],r["result_id"]) for r in all_evidence["items"]},
                             {("12","1"),("13","1"),("12","2")})
            saved=next(r for r in all_evidence["items"] if r["campaign_id"]=="12" and r["result_id"]=="1")
            self.assertEqual(saved["assessment_version"],2)
            self.assertEqual(saved["ai_screening"],"NO_POTENTIAL_VIOLATION_IDENTIFIED")
            alert_evidence=summary(detail_view="operations",detail_kind="review_alert")["evidence"]
            self.assertEqual(alert_evidence["total"],2)
            self.assertEqual({r["result_id"] for r in alert_evidence["items"]},{"3","11"})
            ai_alert=next(r for r in alert_evidence["items"] if r["result_id"]=="3")
            self.assertEqual((ai_alert["ai_screening"],ai_alert["ai_signal_count"]),("POTENTIAL_VIOLATION",1))
            incomplete=summary(topic="MONEY_POLITICS",detail_view="operations",
                               detail_kind="additional_violation",detail_key="involved_parties")
            self.assertEqual(incomplete["operations"]["eligible_cases"],1)
            self.assertEqual(incomplete["evidence"]["total"],1)
            self.assertEqual(incomplete["evidence"]["items"][0]["missing_fields"],["involved_party"])
            pending_details=summary(detail_view="operations",detail_kind="additional_violation")["evidence"]
            self.assertEqual({r["result_id"] for r in pending_details["items"]},{"5","14"})
            snapshot_input = {}
            compact(briefing_input=snapshot_input)
            snapshot = snapshot_input["snapshot"]
            self.assertEqual(set(snapshot.records), {"12:1","13:1","12:2","12:5","12:14"})
            self.assertEqual({k for k,r in snapshot.records.items() if r["priority_eligible"]},{"12:2","12:5","12:14"})
            self.assertEqual(snapshot.records["12:5"]["source_stage"],"OFFICER_FIELDS_INCOMPLETE")
            self.assertNotIn("12:3",snapshot.records)  # AI-only review-required stays in Human Review
            self.assertEqual(summary(region="Jawa Barat")["operations"]["review_alerts"]["total"],2)
            self.assertEqual(summary(region="Jawa Barat")["operations"]["additional_violation_insights"]["total"],2)
            # Same real field snapshots drive the Human Review queue/counts.
            from app.inbox_human_queue import campaign_decision_status_counts, paginated_review_queue
            with patch("app.inbox_human_queue._result_in_scope",side_effect=lambda db,p,source:source.run_id==1):
                counts=campaign_decision_status_counts(db,officer,12)
                self.assertEqual(counts["completed_violation"],1)
                self.assertEqual(counts["pending"],3)
                self.assertEqual(counts["unable_to_determine"],2)
                queue=paginated_review_queue(db,officer,12,decision_status="pending")
                self.assertEqual({r["result_id"] for r in queue["items"]},{"5","13","14"})
                queue=paginated_review_queue(db,officer,12,decision_status="unable_to_determine")
                self.assertEqual({r["result_id"] for r in queue["items"]},{"4","15"})
            # Completing missing parties promotes to operational; clearing all
            # remaining fields removes from Additional Insights without promoting.
            fields(5,True);fields(14,False,jurisdiction=False);db.commit()
            updated=summary()["operations"]
            self.assertEqual(compact()["operations"]["additional_violation_insights"],updated["additional_violation_insights"])
            self.assertEqual(compact()["operations"]["reviewed_cases"],2)
            self.assertEqual(updated["reviewed_cases"],2)
            self.assertEqual(updated["potential_violation_records"],2)
            self.assertEqual(updated["potential_violation_breakdown"],
                             {"officer_flagged":2,"ai_review_leads":0})
            self.assertEqual(updated["additional_violation_insights"]["total"],0)
            event(2,"NOT_RELEVANT");event(5,"NOT_RELEVANT");db.commit()
            revised=summary()["operations"]
            self.assertEqual(compact()["operations"]["situation_analysis"],revised["situation_analysis"])
            self.assertEqual((revised["eligible_cases"],revised["reviewed_cases"]),(2,0))
            self.assertEqual(revised["potential_violation_records"],0)
            self.assertFalse(any(g["type"]=="verify" for g in revised["groups"]))
            self.assertEqual(revised["situation_analysis"]["eligible_records"],2)
            self.assertIn("tanpa keputusan petugas",revised["situation_analysis"]["narrative"]["paragraphs"]["id"][1])
            self.assertFalse(any(o["reviewed_records"] for o in revised["situation_analysis"]["observations"]))
            self.assertEqual(summary(detail_view="operations",detail_kind="case",detail_key="12:2")["evidence"]["total"],0)
            self.assertEqual(revised["review_alerts"]["total"],2)
            self.assertEqual(revised["additional_violation_insights"]["total"],0)
            self.assertFalse(response["paid_provider_called"])
            # Strong saved AI signals participate in the AI draft without
            # becoming audited operational records or changing map totals.
            source=sources[3]
            source.text_content="Example actor allegedly distributed cash to voters in Jawa Barat."
            assessment=db.query(EvidenceAssessment).filter_by(campaign_id=12,result_id=3).one()
            assessment.relevance_confidence="HIGH"
            assessment.potential_issue_signals_json=json.dumps([{
                "category_id":1,"signal_type":"POTENTIAL_VIOLATION","evidence_quote":source.text_content,
                "alleged_actor":"Example actor","alleged_activity":"distributed cash to voters",
                "attribution_status":"SOURCE_ALLEGATION_UNVERIFIED"}])
            db.commit()
            strong_inputs={}
            strong_summary=compact(briefing_input=strong_inputs)
            strong_snapshot=strong_inputs["snapshot"]
            self.assertEqual(strong_summary["operations"]["eligible_cases"],2)
            self.assertEqual(strong_summary["operations"]["reviewed_cases"],0)
            self.assertEqual(strong_summary["operations"]["potential_violation_records"],1)
            self.assertEqual(strong_summary["operations"]["potential_violation_breakdown"],
                             {"officer_flagged":0,"ai_review_leads":1})
            self.assertEqual(strong_snapshot.records["12:3"]["priority_basis"],"AI_SOURCE_SUPPORTED_SIGNAL")
            self.assertTrue(strong_snapshot.records["12:3"]["priority_eligible"])
            self.assertEqual(strong_snapshot.evidence["12:3"]["source_stage"],"AI_PRIORITY_REVIEW_REQUIRED")
            self.assertFalse(strong_snapshot.evidence["12:3"]["reviewed"])
            self.assertIsNone(strong_snapshot.evidence["12:3"]["officer_review"])
            self.assertTrue(strong_snapshot.provider_records()[0]["priority_eligible"])
            self.assertEqual(summary(detail_view="operations",detail_kind="case",detail_key="12:3")["evidence"]["total"],0)
            outside={}
            compact(region="Jawa Tengah",briefing_input=outside)
            self.assertNotIn("12:3",outside["snapshot"].records)
            # A later human rejection wins; the saved positive AI signal is
            # not resurrected through the new priority route.
            event(3,"NOT_RELEVANT");db.commit()
            after={}
            after_decision=compact(briefing_input=after)
            self.assertNotIn("12:3",after["snapshot"].records)
            self.assertEqual(after_decision["operations"]["potential_violation_records"],0)
            # Selected publication dates apply WIB midnight in the dedicated
            # Electoral view only; source instants remain untouched.
            db.add(SocialListeningResult(id=16,run_id=1,provider="SOCIALCRAWL",
                provider_result_id="wib-boundary",platform="youtube",
                published_at="2026-12-01T17:30:00Z",text_content=texts))
            db.add(CampaignEvidence(campaign_id=12,result_id=16,match_method="KEYWORD"))
            assessed(12,16)
            db.commit()
            detail={"detail_view":"operations","detail_kind":"case","detail_key":"12:16"}
            dec1=compact(date_from="2026-12-01",date_to="2026-12-01",**detail)
            dec2=compact(date_from="2026-12-02",date_to="2026-12-02",**detail)
            self.assertEqual(dec1["publication_date_basis"],"SOURCE_PUBLISHED_AT_WIB")
            self.assertEqual(dec1["evidence"]["total"],0)
            self.assertEqual(dec2["evidence"]["total"],1)
            self.assertEqual(dec2["evidence"]["items"][0]["published_at"],"2026-12-01T17:30:00Z")
            utc=summary(date_from="2026-12-01",date_to="2026-12-01",**detail)
            self.assertEqual(utc["publication_date_basis"],"SOURCE_PUBLISHED_AT_UTC")
            self.assertEqual(utc["evidence"]["total"],1)
            wib_input={}
            compact(date_from="2026-12-02",date_to="2026-12-02",briefing_input=wib_input)
            self.assertIn("12:16",wib_input["snapshot"].records)

    def test_bawaslu_workspace_feedback_projection_and_live_scope(self):
        from app import command_centre_bawaslu as feedback
        from app.command_centre_reviewed import reviewed_summary, DECISION_ACTION
        from app.inbox_gate_integrity import GATE1_AUDIT_SUBJECT
        from app.db import Base
        from app.models import MonitoringCampaign, SocialListeningRun, SocialListeningResult, CampaignEvidence, EvidenceAssessment, AuditEvent, EvidenceReview, ElectoralBriefingCache
        from app.officer_sentiment import OfficerSentimentCorrection
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        record={"topics":["BAWASLU Reputation"],"concerns":["Complaint access & follow-up"],"sentiment":"NEGATIVE","reviewed":True}
        f=feedback.feedback_record(record,"Bawaslu Provinsi Jawa Barat menjelaskan cara melapor dan status laporan. Bawaslu Kota Bandung menyampaikan status laporan.")
        self.assertEqual(f["province_codes"],["32"])
        self.assertEqual(len(f["offices"]),2)
        self.assertEqual(f["subjects"]["complaints"],["followup","reporting"])
        self.assertTrue(feedback.matches_feedback(f,"Jawa Barat","complaints","followup","province:32"))
        self.assertFalse(feedback.matches_feedback(f,"Jawa Tengah"))
        self.assertIsNone(feedback.feedback_record({"topics":["Public Information"],"concerns":[]},"A discussion in Jawa Barat."))
        neutral=feedback.feedback_record({"topics":["BAWASLU Reputation"],"concerns":[]},"Bawaslu membahas pemilu di Jawa Barat.")
        self.assertEqual(neutral["province_codes"],[])
        self.assertEqual(neutral["sentiment"],"UNCLASSIFIED")
        self.assertEqual(feedback.feedback_record(record,"Bawaslu Papua Barat Daya")["province_codes"],["96"])
        bucket=feedback.empty_landscape()
        feedback.add_feedback(bucket,f)
        self.assertEqual(bucket["totals"]["records"],1)
        self.assertEqual(bucket["regions"]["32"]["records"],1)
        self.assertEqual(bucket["topics"]["complaints"]["records"],1)
        self.assertEqual(bucket["totals"]["reviewed"],1)
        self.assertEqual(bucket["totals"]["sentiments"]["NEGATIVE"],1)
        self.assertEqual(sum(o["records"] for o in bucket["offices"].values()),2)
        engine=create_engine("sqlite://")
        models=(MonitoringCampaign,SocialListeningRun,SocialListeningResult,CampaignEvidence,EvidenceAssessment,AuditEvent,EvidenceReview,OfficerSentimentCorrection,ElectoralBriefingCache)
        Base.metadata.create_all(engine,tables=[m.__table__ for m in models])
        self.addCleanup(engine.dispose)
        officer={"id":"test","role":"National Analyst","status":"Active","geographic_scope":"Nationwide"}
        with Session(engine) as db, patch("app.command_centre_reviewed._result_in_scope",side_effect=lambda db,p,s:s.run_id==1):
            db.add(MonitoringCampaign(id=12,name="Feedback",created_by="test",status="ACTIVE"))
            db.add_all([SocialListeningRun(id=1),SocialListeningRun(id=2)])
            sources={}
            for i in range(1,6):
                body=("Bawaslu Provinsi Jawa Barat menjelaskan cara melapor dan status laporan." if i!=3 else "Information about a public meeting in Jawa Barat.")
                source=SocialListeningResult(id=i,run_id=2 if i==5 else 1,provider="SOCIALCRAWL",provider_result_id="feedback-"+str(i),
                    platform="youtube",published_at="2026-12-0"+str(i)+("T17:00:00Z" if i==1 else "T12:00:00Z"),text_content=body,
                    engagement_json=json.dumps({"engagement_total":{1:80,2:15,3:999,4:999,5:999}[i]}))
                sources[i]=source;db.add(source);db.add(CampaignEvidence(campaign_id=12,result_id=i,match_method="KEYWORD"))
                db.add(EvidenceAssessment(campaign_id=12,result_id=i,assessment_version=1,model_version="SAVED",
                    relevance_label="RELEVANT",relevance_confidence="0.9",topic_labels_json=json.dumps(["Public Information"] if i==3 else ["BAWASLU Reputation"]),
                    potential_issue_signals_json="[]",public_concern_signals_json=json.dumps([] if i==3 else [{"concern":"Complaint access & follow-up"}]),
                    sentiment="NEGATIVE" if i==2 else "NEUTRAL"))
            db.flush()
            for i,rel,viol in [(2,"RELEVANT","NON_VIOLATION"),(4,"UNCERTAIN",None)]:
                db.add(AuditEvent(subject_type=GATE1_AUDIT_SUBJECT,subject_id=f"12:{i}",action=DECISION_ACTION,
                    changes_json=json.dumps({"decision":{"election_relevance":rel,"violation_assessment":viol},
                        "source_integrity_digest":source_integrity_digest(sources[i]),"canonical_ai_assessment_preserved":True,"qa_audit_only":False})))
            db.commit()
        def read(**kw):
            with Session(engine) as db, patch("app.command_centre_reviewed._result_in_scope",side_effect=lambda db,p,s:s.run_id==1):
                response=reviewed_summary(db,officer,bawaslu_workspace=True,**kw)
                self.assertFalse(db.in_transaction())
                self.assertFalse(response["paid_provider_called"])
                self.assertIsNone(response["operations"])
                return response
        result=read()
        self.assertTrue(result["complete"])
        self.assertEqual(result["publication_date_basis"],"SOURCE_PUBLISHED_AT_WIB")
        first_day=read(date_from="2026-12-01",date_to="2026-12-01")
        second_day=read(date_from="2026-12-02",date_to="2026-12-02")
        self.assertEqual(first_day["reputation"]["feedback_landscape"]["totals"]["records"],0)
        self.assertEqual(second_day["reputation"]["feedback_landscape"]["totals"]["records"],2)
        day_inputs={}
        read(date_from="2026-12-02",date_to="2026-12-02",reputation_input=day_inputs)
        self.assertEqual({c["input"]["id"] for c in day_inputs["candidates"]},{"12:1","12:2"})
        landscape=result["reputation"]["feedback_landscape"]
        self.assertEqual(landscape["totals"]["records"],2)
        self.assertEqual(landscape["totals"]["reviewed"],1)
        self.assertEqual(landscape["totals"]["sentiments"]["NEGATIVE"],1)
        self.assertEqual(landscape["regions"]["32"]["records"],2)
        self.assertEqual(landscape["topics"]["pending"]["records"],2)
        self.assertEqual(read(topic="complaints",region="Jawa Barat")["reputation"]["feedback_landscape"]["totals"]["records"],0)
        # Cache only exact current authorized pairs; the existing region/topic
        # filters and evidence drawer must consume the same exclusive AI label.
        inputs={}
        read(reputation_input=inputs)
        self.assertEqual(len(inputs["candidates"]),2)
        with Session(engine) as db:
            for candidate in inputs["candidates"]:
                db.add(ElectoralBriefingCache(key=candidate["key"],signature=candidate["signature"],
                    payload_json=json.dumps({"topic":"complaints","subtopic":"followup","quote":"status laporan"})))
            db.commit()
        from app import bawaslu_ai_briefing as briefing
        # The generation snapshot must match the exact authorized dashboard scope.
        with patch.object(briefing,"enabled",return_value=True):
            briefing_inputs={}
            read(topic="complaints",region="Jawa Barat",bawaslu_briefing_input=briefing_inputs)
            snapshot=briefing_inputs["snapshot"]
            self.assertEqual(set(snapshot.records),{"12:1","12:2"})
            self.assertEqual(snapshot.pending_records,0)
            self.assertEqual(snapshot.records["12:1"]["published_at"],"2026-12-01")
            day_input={}
            read(date_from="2026-12-02",date_to="2026-12-02",bawaslu_briefing_input=day_input)
            self.assertEqual(day_input["snapshot"].signature,snapshot.signature)
            self.assertEqual(snapshot.records["12:2"]["sentiment"],"NEGATIVE")
            self.assertTrue(snapshot.records["12:2"]["officer_reviewed"])
            self.assertEqual(snapshot.evidence["12:1"]["institutional_topics"],{"complaints":["followup"]})
            self.assertNotIn("source_url",snapshot.records["12:1"])
            unrelated={}
            read(region="Jawa Tengah",bawaslu_briefing_input=unrelated)
            self.assertEqual(unrelated["snapshot"].records,{})
            self.assertEqual(read(topic="complaints",region="Jawa Barat")["reputation"]["ai_briefing"]["signature"],snapshot.signature)
        classified=read()["reputation"]
        self.assertEqual(classified["feedback_landscape"]["topics"]["complaints"]["records"],2)
        self.assertEqual(classified["topic_classification"]["status"],"CURRENT")
        self.assertEqual(sum(b["records"] for b in classified["feedback_landscape"]["topics"].values()),2)
        self.assertEqual(read(topic="complaints",region="Jawa Barat")["reputation"]["feedback_landscape"]["totals"]["records"],2)
        self.assertEqual(read(region="Jawa Tengah")["reputation"]["feedback_landscape"]["totals"]["records"],0)
        def detail(**kw):
            return read(detail_view="reputation",detail_kind="all",**kw)["evidence"]
        self.assertEqual([r["result_id"] for r in detail()["items"]],["2","1"])
        self.assertEqual([r["result_id"] for r in detail(date_from="2026-12-02",date_to="2026-12-02")["items"]],["2","1"])
        self.assertEqual(detail(date_from="2026-12-01",date_to="2026-12-01")["total"],0)
        self.assertEqual(detail()["items"][1]["published_at"],"2026-12-01T17:00:00Z")
        self.assertEqual([r["result_id"] for r in detail(feedback_status="monitoring")["items"]],["1"])
        self.assertEqual([r["result_id"] for r in detail(feedback_status="reviewed",feedback_sentiment="NEGATIVE",feedback_office="province:32",feedback_platform="YouTube",feedback_search="status laporan")["items"]],["2"])
        self.assertEqual(detail(feedback_search="not present")["total"],0)
        self.assertEqual(detail(feedback_sort="old")["items"][0]["result_id"],"1")
        ranked=detail(feedback_sort="engagement",topic="complaints",
                      date_from="2026-12-02",date_to="2026-12-02")["items"]
        self.assertEqual([(r["result_id"],r["engagement"]) for r in ranked],[("1",80),("2",15)])
        self.assertEqual([r["result_id"] for r in detail(feedback_sort="engagement",feedback_sentiment="NEGATIVE")["items"]],["2"])
        def exact(key,**kw):
            return read(detail_view="reputation",detail_kind="case",detail_key=key,**kw)["evidence"]
        self.assertEqual([r["result_id"] for r in exact("12:1",topic="complaints",region="Jawa Barat")["items"]],["1"])
        self.assertEqual(exact("12:1",date_from="2026-12-01",date_to="2026-12-01")["total"],0)
        self.assertEqual(exact("12:1",feedback_sentiment="NEGATIVE")["total"],0)
        self.assertEqual(exact("12:5")["total"],0)
        self.assertEqual(exact("12:3")["total"],0)



    def test_bawaslu_capture_legacy_topic_classifier_without_operational_promotion(self):
        """Replay the export's 21 legacy topic-classified + 3 full records, with synthetic content."""
        from app.command_centre_reviewed import reviewed_summary, DECISION_ACTION
        from app.inbox_gate_integrity import GATE1_AUDIT_SUBJECT
        from app.db import Base
        from app.models import MonitoringCampaign, SocialListeningRun, SocialListeningResult, CampaignEvidence, EvidenceAssessment, AuditEvent, EvidenceReview
        from app.officer_sentiment import OfficerSentimentCorrection
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from collections import Counter
        engine=create_engine("sqlite://")
        models=(MonitoringCampaign,SocialListeningRun,SocialListeningResult,CampaignEvidence,EvidenceAssessment,AuditEvent,EvidenceReview,OfficerSentimentCorrection)
        Base.metadata.create_all(engine,tables=[m.__table__ for m in models])
        self.addCleanup(engine.dispose)
        officer={"id":"test","role":"National Analyst","status":"Active","geographic_scope":"Nationwide"}
        with Session(engine) as db:
            db.add(MonitoringCampaign(id=12,name="Feedback",created_by="test",status="ACTIVE"))
            db.add_all([SocialListeningRun(id=1),SocialListeningRun(id=2)])
            sources={}
            assessments={}
            text="Bawaslu Provinsi Jawa Barat menjelaskan status laporan dan pengawasan pemilu."
            def add(i,model="PRISM_OPENAI_TOPIC_CLASSIFIER",relevance="RELEVANT",topics=None,signals=None,run=1,method="KEYWORD"):
                source=SocialListeningResult(id=i,run_id=run,provider="SOCIALCRAWL",provider_result_id="capture-"+str(i),
                    platform="youtube",published_at="2026-10-01T12:00:00Z",text_content=text)
                sources[i]=source
                db.add(source)
                db.add(CampaignEvidence(campaign_id=12,result_id=i,match_method=method))
                row=EvidenceAssessment(campaign_id=12,result_id=i,assessment_version=1,model_version=model,
                    relevance_label=relevance,relevance_confidence="" if i<=21 else "HIGH",
                    topic_labels_json=json.dumps(["BAWASLU Reputation"] if topics is None else topics),
                    potential_issue_signals_json=json.dumps(signals or []),public_concern_signals_json="[]",
                    sentiment="NEGATIVE" if i<=13 else "NEUTRAL" if i<=19 else "POSITIVE")
                assessments[i]=row
                db.add(row)
            for i in range(1,25):
                add(i,model="PRISM_OPENAI_TOPIC_CLASSIFIER" if i<=21 else "SAVED",
                    signals=[{"category_id":4,"signal_type":"REPORTED_INCIDENT","evidence_quote":text}] if i==24 else [])
            add(25,model="PRISM_PENDING_OPENAI")  # provider-only placeholder, even if mislabeled
            add(26,relevance="IRRELEVANT")
            add(27,topics=["Public Information"])  # Bawaslu mention alone is not a reputation label
            add(28,run=2)  # unauthorized source
            add(29,method="WATCHLIST_ACCOUNT")
            add(30)  # subsequent human rejection
            add(31)  # held source
            add(32)  # latest saved classification supersedes old reputation tag
            add(33)  # current unable to determine decision
            db.flush()
            db.add(EvidenceAssessment(campaign_id=12,result_id=32,assessment_version=2,model_version="SAVED",
                relevance_label="RELEVANT",topic_labels_json='["Public Information"]',
                potential_issue_signals_json="[]",public_concern_signals_json="[]"))
            for i,rel in ((30,"NOT_RELEVANT"),(33,"UNABLE_TO_DETERMINE")):
                db.add(AuditEvent(subject_type=GATE1_AUDIT_SUBJECT,subject_id=f"12:{i}",action=DECISION_ACTION,
                    changes_json=json.dumps(dict(decision=dict(election_relevance=rel),
                        source_integrity_digest=source_integrity_digest(sources[i]),canonical_ai_assessment_preserved=True,qa_audit_only=False))))
            db.add(AuditEvent(subject_type=GATE1_AUDIT_SUBJECT,subject_id="12:31",action="GATE1_INFORMATION_DECISION",
                changes_json=json.dumps(dict(status="HELD",assessment_id=assessments[31].id,sentiment_correction_id=None,
                    source_integrity_digest=source_integrity_digest(sources[31])))))
            db.commit()
        def read(**kw):
            with Session(engine) as db, patch("app.command_centre_reviewed._result_in_scope",side_effect=lambda db,p,s:s.run_id==1):
                return reviewed_summary(db,officer,**kw)
        summary=read(bawaslu_workspace=True)
        self.assertTrue(summary["complete"])
        landscape=summary["reputation"]["feedback_landscape"]
        self.assertEqual(landscape["totals"]["records"],24)
        self.assertEqual(landscape["topics"]["pending"]["records"],24)
        self.assertEqual(landscape["totals"]["reviewed"],0)
        self.assertEqual(landscape["totals"]["sentiments"],{"NEGATIVE":13,"NEUTRAL":6,"POSITIVE":5,"UNCLASSIFIED":0})
        self.assertEqual(landscape["regions"]["32"]["records"],24)
        self.assertEqual(read(bawaslu_workspace=True,date_from="2026-12-01")["reputation"]["feedback_landscape"]["totals"]["records"],0)
        results=[]
        for offset in (0,10,20):
            detail=read(bawaslu_workspace=True,detail_view="reputation",detail_kind="all",detail_offset=offset,
                        feedback_status="monitoring")["evidence"]
            self.assertEqual(detail["total"],24)
            results.extend(detail["items"])
        self.assertEqual({r["result_id"] for r in results},{str(i) for i in range(1,25)})
        self.assertEqual(Counter(r["source_stage"] for r in results),
                         {"AI_TOPIC_CLASSIFIED":21,"SAVED_AI_MONITORING":2,"AI_REVIEW_REQUIRED":1})
        self.assertTrue(all(not r["reviewed"] for r in results))
        # Neither the preliminary reputation topic nor its dashboard status
        # becomes an Electoral Intelligence operational case.
        electoral=read(electoral_workspace=True,electoral_compact=True,detail_view="operations",detail_kind="case",detail_key="12:1")
        self.assertEqual(electoral["evidence"]["total"],0)


class BawasluReputationClassificationTests(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.models import ElectoralBriefingCache
        from app import bawaslu_reputation_ai as ai
        self.ai=ai
        self.engine=create_engine("sqlite:///:memory:")
        ElectoralBriefingCache.__table__.create(self.engine)
        self.db=Session(self.engine)
        self.officer={"id":"1","role":"National Administrator","status":"Active","geographic_scope":"Nationwide",
                      "permissions":{"view_intelligence":True,"administration":True}}
        self.env=patch.dict("os.environ",{"OPENAI_API_KEY":"test-only","OPENAI_BASE_URL":"https://api.openai.com/v1",
                                         "OPENAI_MODEL":"mock-model","BAWASLU_REPUTATION_AI_ENABLED":"true"})
        self.env.start()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.env.stop()

    def make(self,i,body="Bawaslu menjelaskan status laporan.",assessment_id=None,officer=None):
        source=SimpleNamespace(text_content=body)
        assessment=SimpleNamespace(id=assessment_id or i,assessment_version=1,model_version="SAVED",
            public_concern_signals_json="[]")
        record={"topics":["BAWASLU Reputation"],"reviewed":bool(officer),"date":"2026-12-01","sentiment":"NEUTRAL"}
        return self.ai.candidate(f"12:{i}",source,assessment,None,record,officer)

    def labels(self,batch):
        return {c["key"]:{"topic":"complaints","subtopic":"followup","quote":"status laporan"} for c in batch}

    def status(self,rows):
        _,state=self.ai.read(self.db,self.officer,rows)
        self.db.rollback()
        return state

    def test_registry_and_topic_validation(self):
        from app.bawaslu_reputation_registry import REGISTRY, TOPIC_KEYS
        self.assertEqual(len(REGISTRY),8)
        self.assertEqual(TOPIC_KEYS[-2:],("unclassified","pending"))
        item=self.make(1)
        row={"id":"12:1","topic":"complaints","subtopic":"followup","quote":"status laporan"}
        self.assertEqual(self.ai.validate({"records":[row]},[item])[item["key"]]["topic"],"complaints")
        for changed in ({"topic":"integrity"},{"topic":"pending"},{"quote":"invented source"},
                        {"id":"99:1"},{"topic":"unclassified","subtopic":"unspecified"}):
            with self.assertRaises(self.ai.BriefingFailure):
                self.ai.validate({"records":[{**row,**changed}]},[item])
        with self.assertRaises(self.ai.BriefingFailure):
            self.ai.validate({"records":[row,row]},[item])
        result=self.ai.validate({"records":[{"id":"12:1","topic":"unclassified","subtopic":"unspecified","quote":""}]},[item])
        self.assertEqual(result[item["key"]]["topic"],"unclassified")

    def test_manual_batch_cache_reuse_and_invalidation(self):
        rows=[self.make(i) for i in range(1,32)]
        with patch.object(self.ai,"provider_call",side_effect=self.labels) as provider:
            initial=self.status(rows)
            self.assertEqual(initial["pending_records"],31)
            self.assertEqual(initial["status"],"READY")
            provider.assert_not_called()
            result=self.ai.generate(self.db,self.officer,rows,initial["signature"])
            self.assertEqual(result["classified_records"],30)
            after=self.status(rows)
            self.assertEqual(after["pending_records"],1)
            self.assertEqual(after["processed_records"],30)
            with self.assertRaises(HTTPException) as stale:
                self.ai.generate(self.db,self.officer,rows,initial["signature"])
            self.assertEqual(stale.exception.status_code,409)
            self.ai.generate(self.db,self.officer,rows,after["signature"])
            current=self.status(rows)
            self.assertEqual(current["status"],"CURRENT")
            self.assertEqual(current["processed_records"],31)
            self.assertFalse(self.ai.generate(self.db,self.officer,rows,current["signature"])["paid_provider_called"])
            self.assertEqual(provider.call_count,2)
            changed=[self.make(1,body="Bawaslu menjelaskan status laporan. Perkembangan baru.")]+rows[1:]
            self.assertEqual(self.status(changed)["pending_records"],1)
            revised=[self.make(1,assessment_id=900)]+rows[1:]
            self.assertEqual(self.status(revised)["pending_records"],1)
            reviewed=[self.make(1,officer={"decision_revision":5,"election_relevance":"RELEVANT"})]+rows[1:]
            self.assertEqual(self.status(reviewed)["pending_records"],1)
            with self.assertRaises(HTTPException) as denied:
                self.ai.generate(self.db,{**self.officer,"role":"National Analyst"},rows,current["signature"])
            self.assertEqual(denied.exception.status_code,403)
            self.assertEqual(provider.call_count,2)

    def test_failed_output_never_cached_and_budget_cooldown(self):
        rows=[self.make(1)]
        initial=self.status(rows)
        with patch.object(self.ai,"provider_call",return_value={rows[0]["key"]:{"topic":"integrity","subtopic":"ethics","quote":"invented"}}) as provider:
            with self.assertRaises(HTTPException) as failed:
                self.ai.generate(self.db,self.officer,rows,initial["signature"])
            self.assertEqual(failed.exception.status_code,502)
            state=self.status(rows)
            self.assertEqual(state["pending_records"],1)
            self.assertEqual(state["status"],"COOLDOWN")
            with self.assertRaises(HTTPException) as blocked:
                self.ai.generate(self.db,self.officer,rows,state["signature"])
            self.assertEqual(blocked.exception.status_code,429)
            provider.assert_called_once()

    def test_disabled_and_daily_limit(self):
        rows=[self.make(1),self.make(2)]
        with patch.dict("os.environ",{"OPENAI_BASE_URL":"https://unapproved.example/v1"}):
            self.assertEqual(self.status(rows)["status"],"DISABLED")
        with patch.object(self.ai,"DAILY_LIMIT",1), patch.object(self.ai,"BATCH_SIZE",1), patch.object(self.ai,"provider_call",side_effect=self.labels) as provider:
            self.ai.generate(self.db,self.officer,rows,self.status(rows)["signature"])
            state=self.status(rows)
            self.assertEqual(state["status"],"DAILY_LIMIT")
            self.assertEqual(state["pending_records"],1)
            with self.assertRaises(HTTPException) as err:
                self.ai.generate(self.db,self.officer,rows,state["signature"])
            self.assertEqual(err.exception.status_code,429)
            provider.assert_called_once()


class ElectoralBilingualGenerationTests(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.models import ElectoralBriefingCache
        from app import electoral_ai_briefing as ai
        self.ai = ai
        self.engine = create_engine("sqlite:///:memory:")
        ElectoralBriefingCache.__table__.create(self.engine)
        self.db = Session(self.engine)
        self.officer = {"id":"1","role":"National Administrator","status":"Active","geographic_scope":"Nationwide",
                        "permissions":{"view_intelligence":True,"administration":True}}
        self.selection = {"date_from":"","date_to":"","topic":"","region":"","region_basis":"either"}
        self.env = patch.dict("os.environ", {"ELECTORAL_BRIEFING_AI_ENABLED":"true","OPENAI_API_KEY":"test-only",
                       "OPENAI_BASE_URL":"https://api.openai.com/v1","OPENAI_MODEL":"fake-model",
                       "ELECTORAL_BRIEFING_MODEL":"","ELECTORAL_BRIEFING_DAILY_LIMIT":"2"})
        self.env.start()
        self.snapshot = self.make_snapshot()
        phrase = lambda en,id: {"en":en,"id":id}
        self.raw = {"overview":{"paragraph1":phrase("A reported event.","Peristiwa yang dilaporkan."),
                                "paragraph2":phrase("It warrants attention.","Hal ini patut diperhatikan."),"evidence_ids":["12:1","12:2"]},
                    "priorities":[{"title":phrase("Reported incident","Kejadian dilaporkan"),"intelligence":phrase("Report details.","Rincian laporan."),
                    "why":phrase("Electoral concern.","Perhatian elektoral."),"actions":[phrase("Check evidence.","Periksa bukti."),phrase("Verify context.","Verifikasi konteks.")],"evidence_ids":["12:1"]}],
                    "fyi":[{"title":phrase("Election discussion","Diskusi pemilu"),"intelligence":phrase("Public discussion.","Diskusi publik."),"evidence_ids":["12:2"]}]}

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.env.stop()

    def make_snapshot(self,revision=1):
        snapshot = self.ai.Snapshot()
        for key,priority in (("12:1",True),("12:2",False)):
            source = SimpleNamespace(text_content="Public source " + key)
            decision = {"violation_assessment":"POTENTIAL_VIOLATION"} if priority else None
            evidence={"officer_review":decision,"violation_assessment":"POTENTIAL_VIOLATION" if priority else "",
                      "excerpt":source.text_content,"topics":["Electoral Operations"],"source_stage":"OFFICER_REVIEWED" if priority else "SAVED_AI_MONITORING"}
            snapshot.add(key,source,None,None,{},evidence,revision if priority else None)
        return snapshot

    def test_one_provider_request_persists_both_languages_and_no_repeated_cost(self):
        from unittest.mock import MagicMock
        self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["status"],"READY")
        client = MagicMock()
        client.__enter__.return_value.post.return_value.json.return_value = {"status":"completed","output_text":json.dumps(self.raw)}
        with patch.object(self.ai.httpx,"Client",return_value=client):
            result = self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(result,{"status":"GENERATED","paid_provider_called":True})
            client.__enter__.return_value.post.assert_called_once()
            payload=client.__enter__.return_value.post.call_args.kwargs["json"]
            self.assertFalse(payload["store"])
            self.assertTrue(payload["text"]["format"]["strict"])
            self.db.close()
            from sqlalchemy.orm import Session
            self.db=Session(self.engine)
            state=self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(state["status"],"CURRENT")
            self.assertEqual(state["result"]["output"],self.raw)
            self.assertEqual(set(state["result"]["evidence"]),{"12:1","12:2"})
            self.assertEqual(state["result"]["expected_action_coverage"], [{
                "records": 1, "classified": 1, "topicCount": 1, "expected": 1,
                "total": 2, "remaining": 1, "overlap": False,
                "rows": [{"key": "Electoral Operations", "records": 1,
                          "expected": 1, "total": 2, "remaining": 1}],
            }])
            read_only={**self.officer,"id":"2","role":"National Leadership","permissions":{"view_intelligence":True}}
            self.assertEqual(self.ai.state(self.db,read_only,self.selection,self.snapshot)["status"],"CURRENT")
            self.assertFalse(self.ai.state(self.db,read_only,self.selection,self.snapshot)["can_generate"])
            self.assertEqual(self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)["status"],"CURRENT")
            client.__enter__.return_value.post.assert_called_once()
            changed=self.make_snapshot(revision=2)
            stale=self.ai.state(self.db,self.officer,self.selection,changed)
            self.assertEqual(stale["status"],"UPDATED_DATA")
            self.assertIsNone(stale["result"])
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,self.officer,self.selection,changed,self.snapshot.signature)
            self.assertEqual(exc.exception.status_code,409)

    def test_expected_coverage_uses_full_snapshot_not_provider_or_cached_evidence_subset(self):
        from app.models import ElectoralBriefingCache
        # A third authorized source is in the current snapshot but not in
        # any generated text. It must still contribute to the denominator.
        extra = SimpleNamespace(text_content="Additional authorized source")
        self.snapshot.add("12:3", extra, None, None, {},
                          {"topics": ["Electoral Operations"], "source_stage": "SAVED_AI_MONITORING"}, None)
        payload = {"output": self.raw, "sampled_records": 2, "total_records": 3,
                   "generated_at": "2026-12-17T07:59:00+00:00"}
        key = self.ai.selection_key(self.officer, self.selection)
        self.db.add(ElectoralBriefingCache(key=key, signature=self.snapshot.signature,
                                         payload_json=json.dumps(payload)))
        self.db.commit()
        with patch.object(self.ai, "provider_call") as provider:
            saved = self.ai.state(self.db, self.officer, self.selection, self.snapshot)
            coverage, = saved["result"]["expected_action_coverage"]
            self.assertEqual((coverage["expected"], coverage["remaining"], coverage["total"]), (1, 2, 3))
            self.assertEqual(set(saved["result"]["evidence"]), {"12:1", "12:2"})
            self.assertEqual(json.loads(self.ai._key_row(self.db, key).payload_json), payload)
            provider.assert_not_called()

    def test_inline_reference_markers_removed_from_new_and_cached_bilingual_text(self):
        from copy import deepcopy
        raw = deepcopy(self.raw)
        # Every displayed bilingual field can accidentally contain internal IDs.
        def mark(pair):
            return {lang: text.rstrip(".") + " [12:1, 12:2]." if text.endswith(".") else text + " [12:1]"
                    for lang, text in pair.items()}
        for name in ("paragraph1", "paragraph2"):
            raw["overview"][name] = mark(raw["overview"][name])
        for card in raw["priorities"] + raw["fyi"]:
            for name in ("title", "intelligence", "why"):
                if name in card:
                    card[name] = mark(card[name])
            if "actions" in card:
                card["actions"] = [mark(action) for action in card["actions"]]
        self.assertEqual(self.ai.validate(raw, self.snapshot.provider_records()), self.raw)
        self.assertEqual(self.ai._display_text("At 07:59 WIB on 2026-12-17 (Article 191), 27 records [12:1; 12:2]."),
                         "At 07:59 WIB on 2026-12-17 (Article 191), 27 records.")
        self.assertEqual(self.ai._display_text("A [1:191, 1:241]. B [12:1] [12:2]!"), "A. B!")
        self.assertEqual(self.ai._display_text("Article [191] at 07:59 WIB"), "Article [191] at 07:59 WIB")
        with self.assertRaises(ValueError):
            self.ai._text_pair({"en":"[12:1]", "id":"[12:2]"}, 220)
        # Simulate an already saved provider response from before this cleanup.
        payload = {"output": raw, "generated_at": "2026-12-17T07:59:00+00:00",
                   "sampled_records": 2, "total_records": 2}
        from app.models import ElectoralBriefingCache
        key = self.ai.selection_key(self.officer, self.selection)
        self.db.add(ElectoralBriefingCache(key=key, signature=self.snapshot.signature, payload_json=json.dumps(payload)))
        self.db.commit()
        with patch.object(self.ai, "provider_call") as provider:
            saved = self.ai.state(self.db, self.officer, self.selection, self.snapshot)
            self.assertEqual(saved["status"], "CURRENT")
            self.assertEqual(saved["result"]["output"], self.raw)
            self.assertEqual(saved["result"]["generated_at"], payload["generated_at"])
            self.assertEqual(saved["result"]["evidence"], self.snapshot.evidence)
            self.assertEqual(json.loads(self.ai._key_row(self.db, key).payload_json), payload)
            self.assertFalse(self.ai.generate(self.db, self.officer, self.selection, self.snapshot, self.snapshot.signature)["paid_provider_called"])
            provider.assert_not_called()

    def test_one_time_refresh_is_admin_only_and_shared_across_selections(self):
        from copy import deepcopy
        original = {"output":self.raw,"sampled_records":2,"total_records":2,"generated_at":"2026-12-17T00:00:00+00:00"}
        updated = deepcopy(original)
        updated["output"]["overview"]["paragraph1"]["en"] = "Updated compact event."
        updated["generated_at"] = "2026-12-17T01:00:00+00:00"
        other_selection = {**self.selection,"region":"West Java"}
        with patch.dict("os.environ",{"ELECTORAL_BRIEFING_DAILY_LIMIT":"5"}), patch.object(self.ai,"provider_call",side_effect=[original,original,updated]) as call:
            self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.ai.generate(self.db,self.officer,other_selection,self.snapshot,self.snapshot.signature)
            before = self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(before["status"],"CURRENT")
            self.assertEqual(before["test_refresh"]["status"],"READY")
            # Normal update still does not spend on identical data.
            self.assertFalse(self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)["paid_provider_called"])
            viewer = {**self.officer,"role":"National Leadership","permissions":{"view_intelligence":True}}
            self.assertNotIn("test_refresh",self.ai.state(self.db,viewer,self.selection,self.snapshot))
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,viewer,self.selection,self.snapshot,self.snapshot.signature,test_refresh=True)
            self.assertEqual(exc.exception.status_code,403)
            self.assertEqual(call.call_count,2)
            out = self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature,test_refresh=True)
            self.assertTrue(out["paid_provider_called"])
            after = self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(after["status"],"CURRENT")
            self.assertEqual(after["test_refresh"]["status"],"USED")
            self.assertEqual(after["result"]["output"],updated["output"])
            # One-time grant is global and persists after success.
            self.db.close()
            from sqlalchemy.orm import Session
            self.db = Session(self.engine)
            for selection in (self.selection,other_selection):
                self.assertEqual(self.ai.state(self.db,self.officer,selection,self.snapshot)["test_refresh"]["status"],"USED")
                self.assertFalse(self.ai.generate(self.db,self.officer,selection,self.snapshot,self.snapshot.signature,test_refresh=True)["paid_provider_called"])
            self.assertEqual(call.call_count,3)

    def test_test_refresh_failure_keeps_cached_result_and_respects_cooldown(self):
        original = {"output":self.raw,"sampled_records":2,"total_records":2,"generated_at":"2026-12-17T00:00:00+00:00"}
        with patch.dict("os.environ",{"ELECTORAL_BRIEFING_DAILY_LIMIT":"4"}), patch.object(self.ai,"provider_call",side_effect=[original,ValueError("mock failure"),original]) as call:
            self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature,test_refresh=True)
            self.assertEqual(exc.exception.status_code,502)
            state = self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(state["status"],"CURRENT")
            self.assertEqual(state["result"]["output"],self.raw)
            self.assertEqual(state["test_refresh"]["status"],"COOLDOWN")
            with self.assertRaises(HTTPException) as retry:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature,test_refresh=True)
            self.assertEqual(retry.exception.status_code,429)
            self.assertEqual(call.call_count,2)
            with patch.object(self.ai,"now",return_value=self.ai.now()+61):
                self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["test_refresh"]["status"],"READY")
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature,test_refresh=True)
            self.assertEqual(call.call_count,3)
            self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["test_refresh"]["status"],"USED")

    def test_test_refresh_cannot_bypass_daily_budget_or_evidence_signature(self):
        original = {"output":self.raw,"sampled_records":2,"total_records":2,"generated_at":"2026-12-17T00:00:00+00:00"}
        with patch.dict("os.environ",{"ELECTORAL_BRIEFING_DAILY_LIMIT":"1"}), patch.object(self.ai,"provider_call",return_value=original) as call:
            self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["test_refresh"]["status"],"DAILY_LIMIT")
            with self.assertRaises(HTTPException) as blocked:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature,test_refresh=True)
            self.assertEqual(blocked.exception.status_code,429)
            self.assertEqual(blocked.exception.detail["code"],"DAILY_LIMIT")
            with self.assertRaises(HTTPException) as stale:
                self.ai.generate(self.db,self.officer,self.selection,self.make_snapshot(revision=2),self.snapshot.signature,test_refresh=True)
            self.assertEqual(stale.exception.status_code,409)
            call.assert_called_once()

    def test_ai_only_strong_signal_can_support_priority_but_not_fyi(self):
        from copy import deepcopy
        source=SimpleNamespace(text_content="Example actor allegedly distributed cash to voters.")
        self.snapshot.add("12:3",source,None,None,{},{
            "source_stage":"AI_PRIORITY_REVIEW_REQUIRED","officer_review":None,
            "ai_priority_signals":[{"category_id":1,"signal_type":"POTENTIAL_VIOLATION","quote":source.text_content}],
            "ai_relevance_confidence":"HIGH","topics":["Electoral Operations"],
            "ai_screening":"POTENTIAL_VIOLATION"},None)
        records=self.snapshot.provider_records()
        self.assertEqual([r["priority_basis"] for r in records],
                         ["OFFICER_POTENTIAL_VIOLATION","AI_SOURCE_SUPPORTED_SIGNAL","MONITORING"])
        raw=deepcopy(self.raw)
        raw["priorities"][0]["evidence_ids"]=["12:3"]
        self.assertEqual(self.ai.validate(raw,records)["priorities"][0]["evidence_ids"],["12:3"])
        raw["fyi"][0]["evidence_ids"]=["12:3"]
        with self.assertRaises(ValueError):
            self.ai.validate(raw,records)

    def test_invalid_bilingual_or_ineligible_evidence_is_rejected(self):
        import copy
        for change in ("missing_language","unreviewed_priority","invented_id","duplicate_group"):
            raw=copy.deepcopy(self.raw)
            if change=="missing_language": del raw["priorities"][0]["title"]["id"]
            elif change=="unreviewed_priority": raw["priorities"][0]["evidence_ids"]=["12:2"]
            elif change=="invented_id": raw["fyi"][0]["evidence_ids"]=["999:9"]
            else: raw["priorities"].append(copy.deepcopy(raw["priorities"][0]))
            with self.assertRaises(ValueError):
                self.ai.validate(raw,self.snapshot.provider_records())

    def test_provider_failure_leaves_no_result_and_counts_attempt(self):
        with patch.object(self.ai,"provider_call",side_effect=ValueError("mock failure")) as call:
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(exc.exception.status_code,502)
            state=self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(state["status"],"COOLDOWN")
            self.assertGreater(state["retry_after_seconds"],0)
            self.assertEqual(exc.exception.detail["code"],"GENERATION_FAILED")
            self.assertIsNone(state["result"])
            with self.assertRaises(HTTPException) as again:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(again.exception.status_code,429)
            self.assertEqual(again.exception.detail["code"],"COOLDOWN")
            with patch.object(self.ai,"now",return_value=self.ai.now()+61):
                self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["status"],"READY")
            call.assert_called_once()

    def test_busy_cooldown_daily_limit_are_distinct_and_reads_do_not_spend(self):
        from app.models import ElectoralBriefingCache
        ts = self.ai.now()
        self.ai._ensure_row(self.db,self.ai.GLOBAL_KEY)
        budget = self.db.get(ElectoralBriefingCache,self.ai.GLOBAL_KEY)
        budget.budget_day = self.ai.today()
        budget.attempts = 1
        budget.lease_until = ts + 90
        self.db.commit()
        with patch.object(self.ai,"now",return_value=ts), patch.object(self.ai,"provider_call") as call:
            state = self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual((state["status"],state["retry_after_seconds"]),("BUSY",90))
            budget.lease_until = 0
            budget.retry_after = ts + 25
            self.db.commit()
            state = self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual((state["status"],state["retry_after_seconds"]),("COOLDOWN",25))
            budget.attempts = 2
            self.db.commit()
            state = self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(state["status"],"DAILY_LIMIT")
            self.assertEqual(state["daily_limit"],2)
            self.assertIn("reset_at",state)
            call.assert_not_called()

    def test_provider_limit_is_distinct_from_application_daily_limit(self):
        request = self.ai.httpx.Request("POST","https://api.openai.com/v1/responses")
        response = self.ai.httpx.Response(429,request=request,text="sensitive mock response")
        error = self.ai.httpx.HTTPStatusError("sensitive mock error",request=request,response=response)
        with patch.object(self.ai,"provider_call",side_effect=error) as call, self.assertLogs("uvicorn.error",level="WARNING") as logs:
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(exc.exception.detail["code"],"PROVIDER_LIMIT")
            self.assertNotIn("sensitive",str(exc.exception.detail))
            self.assertNotIn("sensitive"," ".join(logs.output))
            self.assertIn("PROVIDER_LIMIT"," ".join(logs.output))
            call.assert_called_once()

    def test_incomplete_provider_response_reports_token_limit(self):
        from unittest.mock import MagicMock
        client = MagicMock()
        client.__enter__.return_value.post.return_value.json.return_value = {"status":"incomplete","incomplete_details":{"reason":"max_output_tokens"}}
        with patch.object(self.ai.httpx,"Client",return_value=client):
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(exc.exception.detail["code"],"OUTPUT_TOKEN_LIMIT")
            client.__enter__.return_value.post.assert_called_once()

    def test_disabling_feature_and_read_only_role_never_call_provider(self):
        viewer={**self.officer,"role":"National Leadership","permissions":{"view_intelligence":True}}
        with patch.object(self.ai,"provider_call") as call:
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,viewer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(exc.exception.status_code,403)
            with patch.dict("os.environ",{"ELECTORAL_BRIEFING_AI_ENABLED":"false"}):
                self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["status"],"DISABLED")
                with self.assertRaises(HTTPException):
                    self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            call.assert_not_called()

    def test_missing_cache_schema_does_not_break_summary_or_spend(self):
        from app.models import ElectoralBriefingCache
        self.db.rollback()
        ElectoralBriefingCache.__table__.drop(self.engine)
        with patch.object(self.ai,"provider_call") as call:
            state=self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(state["status"],"CACHE_UNAVAILABLE")
            self.assertIsNone(state["result"])
            with self.assertRaises(HTTPException) as exc:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(exc.exception.status_code,503)
            call.assert_not_called()


    def test_existing_openai_configuration_needs_no_new_environment_variables(self):
        import os
        from unittest.mock import MagicMock
        with patch.dict(os.environ):
            for key in ("ELECTORAL_BRIEFING_AI_ENABLED","ELECTORAL_BRIEFING_MODEL","ELECTORAL_BRIEFING_DAILY_LIMIT"):
                os.environ.pop(key,None)
            self.assertEqual(self.ai.daily_limit(),12)
            self.assertTrue(self.ai.enabled())
            client=MagicMock()
            client.__enter__.return_value.post.return_value.json.return_value={"status":"completed","output_text":json.dumps(self.raw)}
            with patch.object(self.ai.httpx,"Client",return_value=client):
                self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["status"],"READY")
                client.__enter__.return_value.post.assert_not_called()
                result=self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
                self.assertEqual(result,{"status":"GENERATED","paid_provider_called":True})
                client.__enter__.return_value.post.assert_called_once()
                self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["status"],"CURRENT")
                client.__enter__.return_value.post.assert_called_once()
            for key, value in (("OPENAI_API_KEY",""),("OPENAI_MODEL",""),("OPENAI_BASE_URL","https://other.example/v1"),("ELECTORAL_BRIEFING_AI_ENABLED","false")):
                with patch.dict(os.environ,{key:value}), patch.object(self.ai,"provider_call") as call:
                    self.assertFalse(self.ai.enabled())
                    self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["status"],"DISABLED")
                    with self.assertRaises(HTTPException) as exc:
                        self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
                    self.assertEqual(exc.exception.status_code,503)
                    call.assert_not_called()


    def test_overview_compact_target_does_not_discard_valid_bilingual_result(self):
        import copy
        records = self.snapshot.provider_records()
        self.assertEqual(self.ai.validate(self.raw,records)["overview"],self.raw["overview"])
        for lang in ("en","id"):
            valid = copy.deepcopy(self.raw)
            valid["overview"]["paragraph1"][lang] = "word " * 55 + "first"
            valid["overview"]["paragraph2"][lang] = "word " * 55 + "second"
            self.assertEqual(self.ai.validate(valid,records)["overview"],valid["overview"])
        self.assertEqual(self.ai.OVERVIEW_TARGET_MAX_WORDS,65)
        self.assertIn("45-60 words TOTAL",self.ai.PROMPT)
        self.assertIn("FINAL OVERVIEW CHECK",self.ai.PROMPT)
        self.assertIn("Do not shorten the separate priorities or FYI narratives",self.ai.PROMPT)
        valid = copy.deepcopy(self.raw)
        valid["overview"]["paragraph1"]["en"] = "A reported\n event."
        self.assertEqual(self.ai.validate(valid,records)["overview"]["paragraph1"]["en"],"A reported event.")

    def test_compact_overview_template_change_requires_manual_regeneration(self):
        # The template version participates in the cache identity. Changing it
        # does not silently spend an OpenAI request or present an old draft as current.
        with patch.object(self.ai,"VERSION","electoral-bilingual-v3"), patch.object(self.ai,"provider_call",return_value={
                "output":self.raw,"sampled_records":2,"total_records":2,"generated_at":"2026-12-17T00:00:00+00:00"}):
            self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
        with patch.object(self.ai,"provider_call") as call:
            state = self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(state["status"],"READY")
            self.assertIsNone(state["result"])
            call.assert_not_called()


class BawasluBriefingGenerationTests(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.models import ElectoralBriefingCache
        from app import bawaslu_ai_briefing as ai
        self.ai=ai
        self.engine=create_engine("sqlite://")
        ElectoralBriefingCache.__table__.create(self.engine)
        self.db=Session(self.engine)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self.officer={"id":"1","role":"National Administrator","status":"Active","geographic_scope":"Nationwide",
                      "permissions":{"administration":True,"view_intelligence":True}}
        self.viewer={**self.officer,"role":"National Analyst","permissions":{"view_intelligence":True}}
        self.selection={"date_from":"","date_to":"","topic":"","region":""}
        self.env=patch.dict("os.environ",{"OPENAI_API_KEY":"test-only","OPENAI_MODEL":"fake-model",
                   "OPENAI_BASE_URL":"https://api.openai.com/v1","BAWASLU_BRIEFING_AI_ENABLED":"true","BAWASLU_BRIEFING_DAILY_LIMIT":"1"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.snapshot=self.make()
        pair=lambda en,id:{"en":en,"id":id}
        self.raw={"overview":{"paragraph1":pair("Public questions about complaint status.","Pertanyaan publik tentang status pengaduan."),
             "paragraph2":pair("Clarifying procedures may support trust.","Kejelasan prosedur dapat mendukung kepercayaan."),
             "evidence_ids":["12:1"]},"priorities":[{"title":pair("Complaint status","Status pengaduan"),
             "intelligence":pair("Sources ask about complaint status.","Sumber menanyakan status pengaduan."),
             "why":pair("Uncertainty may affect trust.","Ketidakpastian dapat memengaruhi kepercayaan."),
             "actions":[pair("Review source context.","Tinjau konteks sumber."),pair("Check available procedures.","Periksa prosedur yang tersedia.")],
             "evidence_ids":["12:1"]}]}

    def make(self,signature="old",pending=False):
        snapshot=self.ai.Snapshot()
        candidate={"signature":signature,"input":{"id":"12:1","source_excerpt":"Bawaslu complaint status",
                   "excerpt_truncated":False,"source_anchored_concerns":[],"current_officer_context":{}}}
        snapshot.add(candidate,{"date":"2026-12-16","platform":"News"},
            {"sentiment":"NEGATIVE","reviewed":False,"offices":[]},
            {"source_stage":"AI_TOPIC_CLASSIFIED","source_url":"https://example.test","institutional_topics":{"complaints":["followup"]}},
            None if pending else {"topic":"complaints","subtopic":"followup","quote":"complaint status"})
        return snapshot

    def test_separate_cache_bilingual_reuse_budget_and_stale(self):
        from app import electoral_ai_briefing as electoral
        output=self.ai.validate(self.raw,self.snapshot.provider_records())
        payload={"output":output,"sampled_records":1,"total_records":1,"generated_at":"2026-12-17T00:00:00+00:00"}
        self.assertNotEqual(self.ai.selection_key(self.officer,self.selection),electoral.selection_key(self.officer,self.selection))
        with patch.object(self.ai,"provider_call",return_value=payload) as provider:
            state=self.ai.state(self.db,self.officer,self.selection,self.snapshot)
            self.assertEqual(state["status"],"READY")
            provider.assert_not_called()
            with self.assertRaises(HTTPException) as viewer:
                self.ai.generate(self.db,self.viewer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(viewer.exception.status_code,403)
            self.assertTrue(self.ai.generate(self.db,self.officer,self.selection,self.snapshot,state["signature"])["paid_provider_called"])
            saved=self.ai.state(self.db,self.viewer,self.selection,self.snapshot)
            self.assertEqual(saved["status"],"CURRENT")
            self.assertEqual(saved["result"]["output"],output)
            self.assertEqual(list(saved["result"]["evidence"]),["12:1"])
            self.assertNotIn("test_refresh",saved)
            self.assertNotIn("expected_action_coverage",saved["result"])
            self.assertFalse(self.ai.generate(self.db,self.officer,self.selection,self.snapshot,state["signature"])["paid_provider_called"])
            changed=self.make(signature="new")
            self.assertNotEqual(changed.signature,self.snapshot.signature)
            with self.assertRaises(HTTPException) as stale:
                self.ai.generate(self.db,self.officer,self.selection,changed,state["signature"])
            self.assertEqual(stale.exception.status_code,409)
            self.assertEqual(self.ai.state(self.db,self.officer,self.selection,changed)["status"],"DAILY_LIMIT")
            self.assertIsNone(electoral._key_row(self.db,electoral.GLOBAL_KEY))
            provider.assert_called_once()

    def test_bawaslu_inline_reference_cleanup_preserves_evidence_and_cached_timestamp(self):
        from copy import deepcopy
        from app.models import ElectoralBriefingCache
        raw = deepcopy(self.raw)
        raw["overview"]["paragraph1"]["en"] = "Public questions about complaint status [12:1]."
        raw["priorities"][0]["intelligence"]["id"] = "Sumber menanyakan status pengaduan [12:1]."
        raw["priorities"][0]["actions"][0]["en"] = "Review source context [12:1]."
        clean = {**self.raw, "fyi": []}
        self.assertEqual(self.ai.validate(raw, self.snapshot.provider_records()), clean)
        payload = {"output": {**raw, "fyi": []}, "sampled_records": 1, "total_records": 1,
                   "generated_at": "2026-12-17T07:59:00+00:00"}
        key = self.ai.selection_key(self.officer, self.selection)
        self.db.add(ElectoralBriefingCache(key=key, signature=self.snapshot.signature, payload_json=json.dumps(payload)))
        self.db.commit()
        with patch.object(self.ai, "provider_call") as provider:
            result = self.ai.state(self.db, self.viewer, self.selection, self.snapshot)
            self.assertEqual(result["status"], "CURRENT")
            self.assertEqual(result["result"]["output"], clean)
            self.assertEqual(result["result"]["generated_at"], payload["generated_at"])
            self.assertEqual(result["result"]["evidence"], self.snapshot.evidence)
            self.assertFalse(self.ai.generate(self.db, self.officer, self.selection, self.snapshot, self.snapshot.signature)["paid_provider_called"])
            provider.assert_not_called()

    def test_pending_and_invalid_evidence_do_not_generate(self):
        pending=self.make(pending=True)
        with patch.object(self.ai,"provider_call") as provider:
            self.assertEqual(self.ai.state(self.db,self.officer,self.selection,pending)["status"],"AWAITING_CLASSIFICATION")
            with self.assertRaises(HTTPException) as err:
                self.ai.generate(self.db,self.officer,self.selection,pending,pending.signature)
            self.assertEqual(err.exception.status_code,409)
            provider.assert_not_called()
        from copy import deepcopy
        for ids in (["missing:1"],["12:1","12:1"]):
            bad=deepcopy(self.raw)
            bad["priorities"][0]["evidence_ids"]=ids
            with self.assertRaises(ValueError):
                self.ai.validate(bad,self.snapshot.provider_records())
        self.assertNotIn("source_url",self.snapshot.provider_records()[0])

    def test_failed_generation_cooldown_and_no_cache(self):
        with patch.object(self.ai,"provider_call",side_effect=ValueError("test failure")) as provider:
            with self.assertRaises(HTTPException) as failure:
                self.ai.generate(self.db,self.officer,self.selection,self.snapshot,self.snapshot.signature)
            self.assertEqual(failure.exception.status_code,502)
            self.assertIsNone(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["result"])
            # Failed attempts count toward the same budget as successful attempts.
            self.assertEqual(self.ai.state(self.db,self.officer,self.selection,self.snapshot)["status"],"DAILY_LIMIT")
            provider.assert_called_once()
