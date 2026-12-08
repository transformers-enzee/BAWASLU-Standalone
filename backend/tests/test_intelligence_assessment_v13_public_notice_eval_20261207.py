import unittest
import json
from unittest.mock import patch
from app.assessment_public_notice_eval_20261207 import official_url,validate_approval,approved_source,build_notice_request,parse_notice,APPROVALS
from app.assessment_registry_snapshot_20261207 import digest_text

SOURCE="Contoh latihan: Pemungutan suara berlangsung pada 14 Februari 2024. Rujukan PKPU Nomor 25 Tahun 2023."
URL="https://jdih.kpu.go.id/example"
ROW={"campaign_id":"1","result_id":"2","source_url":URL,"source_digest":digest_text(SOURCE),"excerpt":SOURCE,
 "scope":"REVIEWED_INSTITUTIONAL_NOTICE_NO_PERSON_DATA","expected":{"event_date":{"value":"2024-02-14","quote":"14 Februari 2024"},
 "administrative_location":{"value":None,"quote":None},"regulation_id":{"value":"PKPU-25-2023","quote":"PKPU Nomor 25 Tahun 2023"}}}
KW={"campaign_id":"1","result_id":"2","url":URL,"source":SOURCE}

class NoticeContractTests(unittest.TestCase):
    def test_approval_exact_scope_and_excerpt(self):
        self.assertEqual(validate_approval(ROW,**KW),ROW)
        for invalid in ("https://facebook.com/KPU","https://jdih.kpu.go.id.evil.test/a","http://jdih.kpu.go.id/a","https://jdih.kpu.go.id@evil.test/a"):
            self.assertFalse(official_url(invalid))
        with patch.dict("os.environ",{APPROVALS:json.dumps([ROW])}):
            self.assertIsNotNone(approved_source(**KW))
            self.assertIsNone(approved_source(**{**KW,"source":SOURCE+" changed"}))
            self.assertIsNone(approved_source(**{**KW,"result_id":"3"}))
        with patch.dict("os.environ",{APPROVALS:json.dumps([ROW,ROW])}):
            self.assertIsNone(approved_source(**KW))
    def test_request_and_exact_output(self):
        req,digest=build_notice_request(ROW)
        self.assertEqual(json.loads(req["messages"][1]["content"]),{"notice":SOURCE})
        self.assertEqual(req["max_tokens"],600)
        self.assertEqual(len(digest),64)
        raw={"choices":[{"finish_reason":"stop","message":{"content":json.dumps(ROW["expected"])}}]}
        self.assertTrue(all(r["status"]=="MATCH" for r in parse_notice(raw,ROW)))
        bad={**ROW["expected"],"event_date":{"value":"2024-02-14","quote":"fabricated"}}
        raw["choices"][0]["message"]["content"]=json.dumps(bad)
        with self.assertRaises(ValueError):parse_notice(raw,ROW)

    def test_reference_identity_and_noncontent_receipt(self):
        from app.assessment_public_notice_reference_20261207 import reference_match,evaluation_identity,result_receipt
        from copy import deepcopy
        match=reference_match("PKPU-25-2023")
        self.assertEqual(match["status"],"DRAFT_METADATA_MATCH")
        self.assertEqual(match["legal_applicability"],"NOT_ESTABLISHED")
        self.assertIsNone(reference_match("PKPU-999-2024")["document"])
        self.assertIsNone(reference_match(None)["document"])
        req,digest=build_notice_request(ROW)
        raw={"choices":[{"finish_reason":"stop","message":{"content":json.dumps(ROW["expected"])}}]}
        results=parse_notice(raw,ROW)
        receipt=result_receipt(results,ROW,digest)
        self.assertEqual(receipt["matched_fields"],3)
        self.assertNotIn("quote",json.dumps(receipt))
        self.assertNotIn(SOURCE,json.dumps(receipt))
        revised=deepcopy(ROW)
        revised["expected"]["regulation_id"]={"value":None,"quote":None}
        self.assertNotEqual(evaluation_identity(ROW,digest),evaluation_identity(revised,digest))

    def test_reviewed_document_reproduction_is_exact_and_not_account_based(self):
        from app.assessment_public_notice_eval_20261207 import REPRODUCED_SCOPE
        social="https://x.com/fictional-institution/status/123"
        params={**KW,"url":social}
        row={**ROW,"source_url":social,"scope":REPRODUCED_SCOPE,
            "official_document_url":URL,"official_excerpt":SOURCE,
            "independent_review_date":"2024-01-01","document_kind":"PUBLIC_ADMINISTRATIVE_PROCEDURE"}
        with patch.dict("os.environ",{APPROVALS:json.dumps([row])}):
            approved=approved_source(**params)
            self.assertEqual(approved,row)
            request,_=build_notice_request(approved)
            self.assertEqual(json.loads(request["messages"][1]["content"]),{"notice":SOURCE})
            self.assertNotIn(social,json.dumps(request))
        for changed in ({"official_excerpt":SOURCE+" different"},{"official_document_url":social},
                        {"document_kind":"OTHER"},{"independent_review_date":"invalid"},
                        {"source_digest":"a"*64}):
            with self.assertRaises(ValueError):
                validate_approval({**row,**changed},**params)
        with patch.dict("os.environ",{APPROVALS:"[]"}):
            self.assertIsNone(approved_source(**params))
        with self.assertRaises(ValueError):
            validate_approval({**ROW,"source_url":social},**params)

    def test_execution_preflight_preserves_existing_limits(self):
        from app.assessment_public_notice_eval_20261207 import execution_blockers,DAILY_LIMIT,TOTAL_LIMIT
        self.assertEqual((DAILY_LIMIT,TOTAL_LIMIT),(2,4))
        ready=dict(enabled=True,key_configured=True,protected_accounting=True,
            budget={"remaining_today":1,"remaining_total":1},receipt_status="NOT_RESERVED")
        self.assertEqual(execution_blockers(**ready),[])
        self.assertEqual(execution_blockers(**{**ready,"budget":{"remaining_today":0,"remaining_total":1}}),["DAILY_ALLOWANCE_EXHAUSTED"])
        self.assertEqual(execution_blockers(**{**ready,"budget":{"remaining_today":1,"remaining_total":0}}),["TOTAL_ALLOWANCE_EXHAUSTED"])
        self.assertEqual(execution_blockers(**{**ready,"receipt_status":"RESERVED_OR_UNCERTAIN"}),["EXISTING_RECEIPT"])
        self.assertEqual(execution_blockers(**{**ready,"enabled":False,"key_configured":False,"protected_accounting":False}),
            ["EXECUTION_DISABLED","PROVIDER_KEY_NOT_CONFIGURED","PROTECTED_ACCOUNTING_REQUIRED"])

    def test_receipt_projection_and_failure_metadata(self):
        from app.assessment_public_notice_eval_20261207 import receipt_metadata
        from app.assessment_public_notice_reference_20261207 import result_receipt
        _,digest=build_notice_request(ROW)
        summary=result_receipt([{"field":f,"status":"MATCH"} for f in ROW["expected"]],ROW,digest)
        raw={"evaluation_summary":{**summary,"extra":"private text"},"token_usage":{"input_tokens":10,"output_tokens":5,"extra":"private text"},
             "failure_stage":"RESPONSE_VALIDATION","extra":"private text"}
        clean=receipt_metadata(raw,ROW,digest)
        self.assertEqual(clean["evaluation_summary"],summary)
        self.assertEqual(clean["failure_stage"],"RESPONSE_VALIDATION")
        self.assertEqual(clean["token_usage"]["input_tokens"],10)
        self.assertNotIn("private text",json.dumps(clean))
        for change in ({"matched_fields":2},{"field_count":4},{"reference_digest":"wrong"},{"fields":{"event_date":"MATCH"}}):
            self.assertIsNone(receipt_metadata({**raw,"evaluation_summary":{**summary,**change}},ROW,digest)["evaluation_summary"])
        self.assertIsNone(receipt_metadata({**raw,"failure_stage":"raw provider response"},ROW,digest)["failure_stage"])
        self.assertIsNone(receipt_metadata(raw,{**ROW,"result_id":"3"},digest)["evaluation_summary"])
        legacy=receipt_metadata({"input_tokens":20,"output_tokens":10},ROW,digest)
        self.assertEqual(legacy["token_usage"]["input_tokens"],20)
        self.assertIsNone(legacy["evaluation_summary"])

    def test_independent_approved_pair_contract(self):
        from app.assessment_public_notice_pair_20261208 import pair_preview,execute_pair
        from copy import deepcopy
        calls=[]
        # Existing contract fixture, mock transport only; not an accuracy benchmark.
        def sender(req):
            calls.append(deepcopy(req))
            fields=json.loads(req["messages"][1]["content"])["requested_fields"]
            packet={f:ROW["expected"][f] for f in fields}
            return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps(packet)}}]}
        with patch.dict("os.environ",{APPROVALS:json.dumps([ROW])}):
            preview=pair_preview(**KW)
            self.assertEqual(preview["maximum_requests"],4)
            self.assertFalse(preview["execution_available"])
            self.assertEqual(preview["actual_provider_requests"],0)
            result=execute_pair(**KW,sender=sender)
            self.assertEqual(result["sender_calls"],4)
            self.assertEqual(result["reference_matches"],{"layer1":3,"layer2":3})
            self.assertEqual(result["public_service_schedule_comparison"]["status"],"NOT_ASSESSED")
            self.assertEqual(result["reference_phase_comparison"]["layers"]["layer1"]["initial_matches"],3)
            self.assertEqual(result["reference_phase_comparison"]["layers"]["layer2"]["final_matches"],3)
            self.assertEqual(result["reconciled"]["administrative_location"]["status"],"BOTH_ABSTAINED")
            self.assertEqual(result["reconciled"]["event_date"]["status"],"AGREEMENT_NOT_VERIFIED")
            self.assertFalse(result["publication_allowed"])
            a,b=[json.loads(r["messages"][1]["content"]) for r in calls[:2]]
            self.assertEqual(a,b)
            self.assertNotEqual(calls[0]["messages"][0]["content"],calls[1]["messages"][0]["content"])
            self.assertNotIn("own_provisional_answers",a)
            self.assertNotIn("expected",a)
            for req in calls[2:]:
                body=json.loads(req["messages"][1]["content"])
                self.assertEqual(set(body["own_provisional_answers"]),set(body["requested_fields"]))
                self.assertEqual(body["notice"],SOURCE)
            with self.assertRaises(PermissionError):
                execute_pair(**{**KW,"source":SOURCE+" modified"},sender=sender)
            self.assertEqual(len(calls),4)
        with patch.dict("os.environ",{APPROVALS:"[]"}):
            with self.assertRaises(PermissionError):execute_pair(**KW,sender=sender)
        self.assertEqual(len(calls),4)

    def test_approved_pair_phase_comparison(self):
        from app.assessment_public_notice_pair_20261208 import reference_phase_comparison
        from copy import deepcopy
        original={layer:deepcopy(ROW["expected"]) for layer in ("layer1","layer2")}
        final=deepcopy(original)
        original["layer1"]["event_date"]={"value":None,"quote":None}
        final["layer2"]["event_date"]={"value":None,"quote":None}
        followups={"layer1":["event_date"],"layer2":["event_date"]}
        before=deepcopy((original,final,followups))
        result=reference_phase_comparison(ROW["expected"],original,final,followups)
        self.assertEqual(result["basis"],"APPROVED_REVIEWER_REFERENCE")
        self.assertEqual(result["additional_provider_requests"],0)
        self.assertFalse(result["real_world_accuracy_measured"])
        first,second=result["layers"]["layer1"],result["layers"]["layer2"]
        self.assertEqual((first["initial_matches"],first["final_matches"],first["improved"],first["regressed"]),(2,3,1,0))
        self.assertEqual((second["initial_matches"],second["final_matches"],second["improved"],second["regressed"]),(3,2,0,1))
        self.assertEqual(first["fields"]["event_date"]["change"],"IMPROVED")
        self.assertEqual(second["fields"]["event_date"]["change"],"REGRESSED")
        self.assertFalse(first["fields"]["administrative_location"]["followup_selected"])
        self.assertEqual(first["fields"]["administrative_location"]["change"],"MATCH_UNCHANGED")
        self.assertEqual((original,final,followups),before)
        self.assertNotIn(SOURCE,json.dumps(result))

    def test_institutional_location_reference(self):
        from app.assessment_public_notice_location_20261208 import institutional_location_reference
        def agreed(value):
            return {"status":"AGREEMENT_NOT_VERIFIED","value":value,"quotes":[value]}
        r=institutional_location_reference(agreed("Kabupaten Sleman"))
        self.assertEqual(r["status"],"UNIQUE_DRAFT_MATCH")
        self.assertEqual(r["province"]["code"],"34")
        self.assertEqual(r["kabupaten_kota"]["name"],"Kabupaten Sleman")
        self.assertFalse(r["event_location_verified"])
        self.assertEqual(r["approval_status"],"SOURCE_APPROVAL_PENDING")
        self.assertEqual(institutional_location_reference(agreed("Kab. Sleman"))["province"]["code"],"34")
        r=institutional_location_reference(agreed("Provinsi Jawa Barat"))
        self.assertEqual(r["province"]["code"],"32")
        self.assertIsNone(r["kabupaten_kota"])
        self.assertEqual(institutional_location_reference(agreed("Lokasi tidak dikenal"))["status"],"NO_DRAFT_MATCH")
        self.assertIsNone(institutional_location_reference({"status":"UNRESOLVED","value":"Kabupaten Sleman","quotes":[]})["province"])
        self.assertIsNone(institutional_location_reference({"status":"AGREEMENT_NOT_VERIFIED","value":"Kabupaten Sleman","quotes":["Jawa Barat"]})["province"])

    def test_public_service_schedule_comparison(self):
        from app.assessment_public_service_schedule_20261208 import CONFIG,PURPOSE,public_service_schedule_comparison
        from app.assessment_public_notice_eval_20261207 import REPRODUCED_SCOPE
        source="Layanan informasi publik dijadwalkan pada 14 Februari 2024."
        approval={**ROW,"source_url":"https://x.com/example/status/123",
                  "source_digest":digest_text(source),"excerpt":source,
                  "scope":REPRODUCED_SCOPE,"document_kind":"PUBLIC_ADMINISTRATIVE_PROCEDURE",
                  "official_document_url":URL}
        reference={"campaign_id":"1","result_id":"2","source_digest":approval["source_digest"],
                   "approved_excerpt_digest":digest_text(source),"purpose":PURPOSE,
                   "reference_url":"https://bawaslu.go.id/example-public-service",
                   "reference_date":"2024-02-15","reference_quote":"Layanan pada 15 Februari 2024.",
                   "reviewed_on":"2024-02-01","same_public_service_event_reviewed":True}
        event={"status":"AGREEMENT_NOT_VERIFIED","value":"2024-02-14","quotes":["14 Februari 2024"]}
        with patch.dict("os.environ",{CONFIG:json.dumps([reference])}):
            r=public_service_schedule_comparison(approval,event)
            self.assertEqual(r["status"],"POSSIBLE_DISCREPANCY")
            self.assertEqual(r["issue_type"],"PUBLIC_SERVICE_SCHEDULE_DATE_MISMATCH")
            self.assertFalse(r["legal_violation_assessed"])
            self.assertFalse(r["publication_allowed"])
            self.assertEqual(public_service_schedule_comparison(ROW,event)["status"],"NOT_ASSESSED")
            self.assertEqual(public_service_schedule_comparison(approval,{**event,"quotes":["15 Februari 2024"]})["status"],"UNDETERMINED")
            self.assertEqual(public_service_schedule_comparison(approval,{**event,"status":"UNRESOLVED"})["status"],"UNDETERMINED")
        same={**reference,"reference_date":"2024-02-14","reference_quote":"14 Februari 2024"}
        with patch.dict("os.environ",{CONFIG:json.dumps([same])}):
            self.assertEqual(public_service_schedule_comparison(approval,event)["status"],"NO_DISCREPANCY")
        for invalid in ({**reference,"source_digest":"wrong"},{**reference,"approved_excerpt_digest":"wrong"},
                        {**reference,"reference_url":URL},{**reference,"reference_quote":"15 Februari 2024 atau 16 Februari 2024"},
                        {**reference,"same_public_service_event_reviewed":False}):
            with patch.dict("os.environ",{CONFIG:json.dumps([invalid])}):
                self.assertEqual(public_service_schedule_comparison(approval,event)["status"],"NOT_ASSESSED")
        with patch.dict("os.environ",{CONFIG:"[]"}):
            self.assertEqual(public_service_schedule_comparison(approval,event)["status"],"NOT_ASSESSED")

    def test_reviewed_service_information_is_extracted_in_existing_pair(self):
        from app.assessment_public_notice_pair_20261208 import execute_pair,pair_preview
        from app.assessment_public_service_schedule_20261208 import CONFIG,PURPOSE
        from app.assessment_public_notice_eval_20261207 import REPRODUCED_SCOPE
        source="Layanan informasi publik pada 14 Februari 2024. Gunakan formulir daring. Jam layanan 09.00 sampai 12.00."
        social="https://x.com/example/status/123"
        row={**ROW,"source_url":social,"source_digest":digest_text(source),"excerpt":source,
             "scope":REPRODUCED_SCOPE,"document_kind":"PUBLIC_ADMINISTRATIVE_PROCEDURE",
             "official_document_url":URL,"official_excerpt":source,"independent_review_date":"2024-02-01",
             "expected":{"event_date":{"value":"2024-02-14","quote":"14 Februari 2024"},
                         "administrative_location":{"value":None,"quote":None},
                         "regulation_id":{"value":None,"quote":None}}}
        ref={"campaign_id":"1","result_id":"2","source_digest":row["source_digest"],
             "approved_excerpt_digest":digest_text(source),"purpose":PURPOSE,
             "reference_url":"https://bawaslu.go.id/example-service",
             "reference_date":"2024-02-14","reference_quote":"Layanan pada 14 Februari 2024.",
             "reviewed_on":"2024-02-01","same_public_service_event_reviewed":True}
        args={**KW,"source":source,"url":social}
        calls=[]
        def sender(req):
            body=json.loads(req["messages"][1]["content"])
            calls.append(body)
            values={**row["expected"],
                    "public_service_access_method":{"value":"formulir daring","quote":"Gunakan formulir daring."},
                    "public_service_hours":{"value":"09.00 sampai 12.00","quote":"Jam layanan 09.00 sampai 12.00."}}
            return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps({f:values[f] for f in body["requested_fields"]})}}]}
        with patch.dict("os.environ",{APPROVALS:json.dumps([row]),CONFIG:"[]"}):
            before=pair_preview(**args)
        with patch.dict("os.environ",{APPROVALS:json.dumps([row]),CONFIG:json.dumps([ref])}):
            after=pair_preview(**args)
            self.assertNotEqual(before["plan_digest"],after["plan_digest"])
            self.assertEqual(after["maximum_requests"],4)
            result=execute_pair(**args,sender=sender)
        self.assertEqual(len(calls),4)
        self.assertEqual(calls[0],calls[1])
        self.assertIn("public_service_access_method",calls[0]["requested_fields"])
        self.assertNotIn("public_service_hours",calls[2]["requested_fields"])
        self.assertNotIn("expected",calls[0])
        information=result["public_service_information"]
        self.assertEqual(information["fields"]["public_service_hours"]["value"],"09.00 sampai 12.00")
        self.assertEqual(information["fields"]["public_service_access_method"]["status"],"AGREEMENT_NOT_VERIFIED")
        self.assertFalse(information["legal_compliance_assessed"])
        self.assertEqual(information["additional_provider_requests"],0)
        self.assertEqual(result["reference_matches"],{"layer1":3,"layer2":3})

    def test_public_service_fact_validation(self):
        from app.assessment_public_notice_pair_20261208 import _validate_service_fact
        source="Formulir daring. Jam 09.00. https://example.test."
        _validate_service_fact("public_service_access_method",{"value":"Formulir daring","quote":"Formulir daring."},source)
        _validate_service_fact("public_service_hours",{"value":None,"quote":None},source)
        for field,item in (
            ("public_service_access_method",{"value":"other","quote":"Formulir daring."}),
            ("public_service_access_method",{"value":"https://example.test","quote":"https://example.test."}),
            ("public_service_hours",{"value":"Formulir daring","quote":"Formulir daring."})):
            with self.assertRaises(ValueError):_validate_service_fact(field,item,source)

    def test_reviewed_public_service_requirements_comparison(self):
        from app.assessment_public_service_requirements_20261208 import CONFIG,reviewed_requirements,compare_requirements
        from app.assessment_public_service_schedule_20261208 import CONFIG as SCHEDULE_CONFIG,PURPOSE
        from app.assessment_public_notice_eval_20261207 import REPRODUCED_SCOPE
        source="Gunakan formulir daring. Jam layanan 09.00 sampai 12.00."
        row={**ROW,"source_url":"https://x.com/example/status/123","source_digest":digest_text(source),
             "excerpt":source,"scope":REPRODUCED_SCOPE,"document_kind":"PUBLIC_ADMINISTRATIVE_PROCEDURE",
             "official_document_url":URL}
        schedule={"campaign_id":"1","result_id":"2","source_digest":row["source_digest"],
                  "approved_excerpt_digest":digest_text(source),"purpose":PURPOSE,
                  "reference_url":"https://bawaslu.go.id/example-service","reference_date":"2024-02-14",
                  "reference_quote":"Layanan 14 Februari 2024.","reviewed_on":"2024-02-01",
                  "same_public_service_event_reviewed":True}
        rules={"campaign_id":"1","result_id":"2","source_digest":row["source_digest"],
               "excerpt_digest":digest_text(source),"reviewed_on":"2024-02-01",
               "reference_url":"https://bawaslu.go.id/example-requirements",
               "same_notice_requirement_reviewed":True,
               "requirements":{"public_service_access_method":{"value":"formulir online","quote":"Gunakan formulir online."},
                               "public_service_hours":{"value":"10:00-12:00","quote":"Jam layanan 10:00-12:00."}}}
        info={"fields":{"public_service_access_method":{"status":"AGREEMENT_NOT_VERIFIED",
                   "value":"formulir daring","quotes":["Gunakan formulir daring."]},
              "public_service_hours":{"status":"AGREEMENT_NOT_VERIFIED","value":"09.00 sampai 12.00",
                   "quotes":["Jam layanan 09.00 sampai 12.00."]}}}
        with patch.dict("os.environ",{CONFIG:json.dumps([rules]),SCHEDULE_CONFIG:json.dumps([schedule])}):
            ref=reviewed_requirements(row)
            self.assertEqual(ref,rules)
            result=compare_requirements(row,info,ref)
            self.assertEqual(result["status"],"POSSIBLE_DISCREPANCY")
            self.assertEqual({c["field"]:c["status"] for c in result["checks"]},
                 {"public_service_access_method":"MATCH","public_service_hours":"POSSIBLE_DISCREPANCY"})
            self.assertFalse(result["legal_violation_assessed"])
            self.assertFalse(result["publication_allowed"])
            from copy import deepcopy
            changed=deepcopy(info)
            changed["fields"]["public_service_hours"]={"status":"UNRESOLVED","value":None,"quotes":[]}
            self.assertEqual(compare_requirements(row,changed,ref)["status"],"UNDETERMINED")
            changed=deepcopy(info)
            changed["fields"]["public_service_hours"]["quotes"]=["made up"]
            self.assertEqual(compare_requirements(row,changed,ref)["status"],"UNDETERMINED")
            self.assertEqual(compare_requirements(row,None,ref)["status"],"NOT_ASSESSED")
        for invalid in ({**rules,"source_digest":"wrong"},{**rules,"same_notice_requirement_reviewed":False},
                        {**rules,"requirements":{"unknown":{"value":"x","quote":"x"}}}):
            with patch.dict("os.environ",{CONFIG:json.dumps([invalid]),SCHEDULE_CONFIG:json.dumps([schedule])}):
                self.assertIsNone(reviewed_requirements(row))
        with patch.dict("os.environ",{CONFIG:json.dumps([rules]),SCHEDULE_CONFIG:"[]"}):
            self.assertIsNone(reviewed_requirements(row))

    def test_pair_run_guards_and_summary(self):
        from app.assessment_public_notice_pair_run_20261208 import blockers,_summary,action
        ready=dict(enabled=True,key=True,protected=True,remaining=1,status="NOT_RESERVED")
        self.assertEqual(blockers(**ready),[])
        self.assertIn("PAIR_EXECUTION_DISABLED",blockers(**{**ready,"enabled":False}))
        self.assertIn("PAIR_PILOT_ALLOWANCE_EXHAUSTED",blockers(**{**ready,"remaining":0}))
        self.assertIn("EXISTING_PAIR_RECEIPT",blockers(**{**ready,"status":"RESERVED_OR_UNCERTAIN"}))
        with patch.dict("os.environ",{APPROVALS:"[]"}):
            with self.assertRaises(PermissionError):
                action(None,**KW,mode="pair_run",data={"confirmed":True,"request_digest":"untrusted"})
        raw={"evaluation_digest":"test","reference_matches":{"layer1":3,"layer2":2},
             "reconciliation":{f:"BOTH_ABSTAINED" for f in ROW["expected"]},"attempted_requests":2,"raw":"private"}
        clean=_summary(raw,"test")
        self.assertEqual(clean["attempted_requests"],2)
        self.assertNotIn("raw",clean)
        self.assertIsNone(_summary({**raw,"attempted_requests":5},"test"))
        self.assertIsNone(_summary(raw,"other"))

    def test_pair_run_mock_transport_only(self):
        from unittest.mock import MagicMock
        from app import assessment_public_notice_pair_run_20261208 as runner
        db=MagicMock()
        db.get_bind().dialect.name="postgresql"
        query=MagicMock()
        query.filter_by.return_value.count.return_value=0
        calls=[]
        def sender(req,key):
            calls.append(req)
            fields=json.loads(req["messages"][1]["content"])["requested_fields"]
            return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps({f:ROW["expected"][f] for f in fields})}}],
                    "usage":{"prompt_tokens":10,"completion_tokens":5}}
        with patch.dict("os.environ",{APPROVALS:json.dumps([ROW]),runner.FLAG:"true",runner.PAIR_FLAG:"true","OPENAI_API_KEY":"mock-only"}), patch.object(runner,"_query",return_value=query), patch.object(runner,"_receipt",return_value={"status":"NOT_RESERVED"}), patch.object(runner,"_reserve") as reserve, patch.object(runner,"_write") as write, patch.object(runner,"_send",side_effect=sender):
            preview=runner.action(db,**KW,mode="pair_preview",data={})
            self.assertTrue(preview["execution_available"])
            self.assertEqual(calls,[])
            with self.assertRaises(PermissionError):runner.action(db,**KW,mode="pair_run",data={"confirmed":True,"request_digest":"wrong"})
            reserve.assert_not_called()
            result=runner.action(db,**KW,mode="pair_run",data={"confirmed":True,"request_digest":preview["plan_digest"]})
            self.assertEqual(len(calls),4)
            reserve.assert_called_once()
            self.assertEqual(result["receipt"]["status"],"COMPLETED")
            self.assertEqual(result["receipt"]["token_usage"]["input_tokens"],40)
            self.assertFalse(result["execution_available"])
            self.assertNotIn(SOURCE,json.dumps(write.call_args.args[3]))
            self.assertNotIn("reference_phase_comparison",json.dumps(write.call_args.args[3]))
            self.assertEqual(result["results"]["reference_phase_comparison"]["additional_provider_requests"],0)
            self.assertEqual(result["remaining_pilot_pairs"],0)
