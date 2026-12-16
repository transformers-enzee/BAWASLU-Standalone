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

    def test_hybrid_briefing_validates_facts_and_calls_provider_only_after_approval(self):
        import os
        from app import command_centre_hybrid as h
        from app.command_centre_situation import empty_situation, add_situation, finish_situation
        m={"reviewed":False,"groups":[],"date":"2026-12-01"}
        o={"reviewed":True,"correction_basis":"MONEY_POLITICS",
           "officer_review":{"violation_rationale":"PRIVATE_OFFICER_NOTE never external"}}
        state=empty_situation()
        add_situation(state,"Politik uang. KDM Cek Sistem E-Voting Pilkades Karawang. One source.",
                      m,[],"12:1")
        add_situation(state,"Politik uang. KDM Cek Sistem E-Voting Pilkades Karawang. Second source.",
                      m,[],"12:2")
        add_situation(state,"Politik uang. Report with private@example.org and https://example.org.",
                      o,[],"12:3")
        analysis=finish_situation(state)
        prepared=h.prepare(state,analysis,"en")
        payload=json.dumps(prepared["payload"])
        for forbidden in ("PRIVATE_OFFICER_NOTE","private@example.org","https://example.org","12:1","12:3"):
            self.assertNotIn(forbidden,payload)
        self.assertIn("OFFICER_DECISION",payload)
        self.assertIn("SAVED_AI_MONITORING",payload)
        self.assertIn("MONEY_POLITICS",payload)
        self.assertEqual(len(prepared["payload"]["recurring_references"]),1)
        raw={"overview":"Within monitored material, [[TOPIC_1]] leads with [[COUNT_1]] related records. Sources repeatedly refer to [[REF_1]], a discussion of preventing election misconduct rather than evidence of an incident.",
             "implications":"BAWASLU should distinguish reported conduct from educational material. [[REVIEWED]] records were officer-reviewed, concerning [[OFFICER_TOPIC]], and [[MONITORING]] came from monitoring. [[LIMITATION]]",
             "overview_evidence":["E1","E2"],"implications_evidence":["E1"]}
        result=h.validate(raw,prepared)
        self.assertEqual(len(result),2)
        self.assertIn("3 related records",result[0])
        self.assertIn("KDM Cek Sistem E-Voting Pilkades Karawang",result[0])
        for invalid in (
            {**raw,"overview":raw["overview"]+" 999 cases"},
            {**raw,"overview":raw["overview"].replace("[[COUNT_1]]","7")},
            {**raw,"overview_evidence":["E999"]},
            {**raw,"implications":raw["implications"].replace("[[LIMITATION]]","")},
            {**raw,"overview":raw["overview"]+" confirmed violations"}):
            with self.assertRaises(ValueError):h.validate(invalid,prepared)
        admin={"id":"admin-test","role":"National Administrator","status":"Active","geographic_scope":"Nationwide",
               "permissions":{"administration":True,"view_intelligence":True}}
        leadership={"id":"lead-test","role":"National Leadership","status":"Active","geographic_scope":"Nationwide",
                    "permissions":{"view_intelligence":True}}
        profile_scope={"region":"","region_basis":"either","topic":""}
        with patch.dict(os.environ,{"OPENAI_API_KEY":"test-api-key","ELECTORAL_BRIEFING_AI_ENABLED":"YES",
                                    "ELECTORAL_BRIEFING_AI_DATA_APPROVED":"NO"},clear=False), patch.object(h.httpx,"Client") as client:
            self.assertFalse(h.enabled())
            with self.assertRaises(HTTPException):h.generate(admin,"snap","en",prepared,True)
            client.assert_not_called()
        with patch.dict(os.environ,{"OPENAI_API_KEY":"test-api-key","ELECTORAL_BRIEFING_AI_ENABLED":"YES",
                                    "ELECTORAL_BRIEFING_AI_DATA_APPROVED":"YES"},clear=False), \
                patch.object(h,"CACHE",h.OrderedDict()),patch.object(h,"ATTEMPTS",{}),patch.object(h,"FAILURES",h.OrderedDict()),patch.object(h.httpx,"Client") as client:
            snapshot=h.selection_key(admin,profile_scope,"evidence-digest")
            self.assertEqual(snapshot,h.selection_key(leadership,profile_scope,"evidence-digest"))
            self.assertNotEqual(snapshot,h.selection_key(admin,profile_scope,"updated-digest"))
            self.assertFalse(h.status(leadership,profile_scope,"evidence-digest",analysis)["can_generate"])
            self.assertEqual(h.status(admin,profile_scope,"evidence-digest",analysis)["results"],{})
            with self.assertRaises(HTTPException):h.generate(leadership,snapshot,"en",prepared,True)
            with self.assertRaises(HTTPException):h.generate(admin,snapshot,"en",prepared,False)
            client.assert_not_called()
            response=client.return_value.__enter__.return_value.post.return_value
            response.json.return_value={"status":"completed","output_text":json.dumps(raw)}
            generated=h.generate(admin,snapshot,"en",prepared,True)
            self.assertTrue(generated["provider_called"])
            self.assertEqual(generated["result"]["paragraphs"],result)
            request=client.return_value.__enter__.return_value.post.call_args.kwargs["json"]
            self.assertFalse(request["store"])
            self.assertNotIn("PRIVATE_OFFICER_NOTE",str(request))
            self.assertEqual(h.status(leadership,profile_scope,"evidence-digest",analysis)["results"]["en"],generated["result"])
            self.assertFalse(h.generate(admin,snapshot,"en",prepared,True)["provider_called"])
            self.assertEqual(client.return_value.__enter__.return_value.post.call_count,1)
            self.assertEqual(h.status(admin,profile_scope,"updated-digest",analysis)["results"],{})
            # A failed model response never replaces the local briefing.
            response.json.return_value={"status":"completed","output_text":json.dumps({**raw,"overview":"Invented 999 events"})}
            with self.assertRaises(HTTPException):h.generate(admin,"new-snapshot","en",prepared,True)
            self.assertIsNone(h.cache_read("new-snapshot","en"))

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
            db.commit()
            def summary(**kwargs):
                return reviewed_summary(db,officer,electoral_workspace=True,**kwargs)
            response=summary()
            self.assertTrue(response["complete"])
            op=response["operations"]
            self.assertEqual((op["eligible_cases"],op["direct_records"],op["reviewed_cases"]),(3,2,1))
            analysis=op["situation_analysis"]
            self.assertEqual((analysis["eligible_records"],analysis["classified_records"],analysis["distinct_texts"]),(3,3,1))
            self.assertFalse(analysis["provider_called"])
            self.assertEqual(len(analysis["narrative"]["paragraphs"]["id"]),2)
            self.assertIn("snapshot",analysis["hybrid"])
            self.assertEqual(analysis["hybrid"]["results"],{})
            inputs={"expected_snapshot":"different","language":"en"}
            summary(hybrid_input=inputs)
            self.assertEqual(inputs["snapshot"],analysis["hybrid"]["snapshot"])
            self.assertNotIn("prepared",inputs)
            inputs={"expected_snapshot":analysis["hybrid"]["snapshot"],"language":"en"}
            summary(hybrid_input=inputs)
            self.assertTrue(inputs["prepared"]["payload"]["evidence"])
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
            self.assertEqual(op["review_alerts"]["total"],2)
            self.assertEqual(dict(op["review_alerts"]["by_status"]),{"AI_REVIEW_REQUIRED":2})
            self.assertEqual(op["additional_violation_insights"]["total"],2)
            self.assertEqual(dict(op["additional_violation_insights"]["by_missing_group"]),
                             {"incident_jurisdiction":1,"involved_parties":1})
            group=next(g for g in op["groups"] if g["type"]=="verify")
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
            self.assertEqual(updated["reviewed_cases"],2)
            self.assertEqual(updated["additional_violation_insights"]["total"],0)
            event(2,"NOT_RELEVANT");event(5,"NOT_RELEVANT");db.commit()
            revised=summary()["operations"]
            self.assertEqual((revised["eligible_cases"],revised["reviewed_cases"]),(2,0))
            self.assertFalse(any(g["type"]=="verify" for g in revised["groups"]))
            self.assertEqual(revised["situation_analysis"]["eligible_records"],2)
            self.assertNotEqual(revised["situation_analysis"]["hybrid"]["snapshot"],analysis["hybrid"]["snapshot"])
            self.assertIn("tanpa keputusan petugas",revised["situation_analysis"]["narrative"]["paragraphs"]["id"][1])
            self.assertFalse(any(o["reviewed_records"] for o in revised["situation_analysis"]["observations"]))
            self.assertEqual(summary(detail_view="operations",detail_kind="case",detail_key="12:2")["evidence"]["total"],0)
            self.assertEqual(revised["review_alerts"]["total"],2)
            self.assertEqual(revised["additional_violation_insights"]["total"],0)
            self.assertFalse(response["paid_provider_called"])
