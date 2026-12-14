import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from app.command_centre_reviewed import classify_pair, direct_intelligence, date_bounds, saved_labels, matches_record, empty_perspective, add_record, direct_exclusion, publication_day, unavailable_summary
from app.inbox_gate_integrity import source_integrity_digest
from fastapi import HTTPException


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
        for relevance in ("NOT_RELEVANT","UNCERTAIN","INSUFFICIENT_INFORMATION"):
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
