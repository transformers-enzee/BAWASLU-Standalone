import unittest
from app.assessment_public_document_phase2_run_20261207 import parse_revision_response
class Phase2ResponseTests(unittest.TestCase):
    def test_strict_response_contract(self):
        def raw(s,finish="stop"):
            return {"choices":[{"finish_reason":finish,"message":{"content":s}}]}
        self.assertEqual(parse_revision_response(raw('{"predictions":{}}')), {})
        for s in ('{"predictions":{},"predictions":{}}','{"predictions":[]}','{"predictions":{},"extra":1}'):
            with self.assertRaises(ValueError):parse_revision_response(raw(s))
        with self.assertRaises(ValueError):parse_revision_response(raw('{"predictions":{}}',"length"))

    def test_partial_revision_and_old_failed_receipt(self):
        import json
        from app.assessment_public_document_phase2_run_20261207 import execute_plans,failure_info,_comparison
        from app.assessment_public_document_phase2_preview_20261207 import plan
        from app.assessment_public_document_benchmark_20261207 import load_cases
        gold={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in load_cases("challenge")["cases"]}
        a={**gold,"AD01":{"value":None,"quote":None}}
        originals={"layer1":a,"layer2":gold}
        plans=[plan("challenge",originals[l],l) for l in originals]
        def fake(req,key):
            rows=json.loads(req["messages"][1]["content"])["cases"]
            proposed={c["id"]:gold[c["id"]] for c in rows}
            proposed["AD02"]={"value":"2025-06-08","quote":"7 Juni 2025"}
            return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"predictions":proposed})}}],"usage":{"prompt_tokens":30,"completion_tokens":20}}
        status,packet=execute_plans(originals,plans,"mock",fake)
        self.assertEqual(status,"PARTIAL_COMPLETED")
        self.assertEqual(packet["attempted_requests"],2)
        self.assertEqual(packet["revision_issues"]["layer1"]["AD02"],"DATE_NOT_SUPPORTED_BY_QUOTE")
        self.assertNotIn("AD02",packet["revisions"]["layer1"])
        self.assertIn("AD01",packet["revisions"]["layer1"])
        scores=_comparison(originals,plans,packet["revisions"],partial=True)
        self.assertEqual(scores[0]["after"]["correct"],12)
        self.assertFalse(next(c for c in scores[0]["changes"] if c["id"]=="AD02")["revision_applied"])
        old=failure_info({"status":"FAILED_OR_UNCERTAIN","result":{"attempted_requests":1,"token_usage":[]}})
        self.assertEqual(old["attempted_requests"],1)
        self.assertEqual(old["stage"],"NOT_RECORDED")
        calls=[]
        def fail_second(req,key):
            calls.append(1)
            if len(calls)==2:raise RuntimeError("not logged")
            return fake(req,key)
        status,packet=execute_plans(originals,plans,"mock",fail_second)
        self.assertEqual(status,"FAILED_OR_UNCERTAIN")
        self.assertEqual(packet["failure_stage"],"PROVIDER_REQUEST")
        self.assertEqual(packet["failure_layer"],"layer2")
        self.assertIn("AD01",packet["revisions"]["layer1"])
        self.assertNotIn("layer2",packet["revisions"])

    def test_recovery_prompt_identity_and_revision_validation(self):
        from app.assessment_public_document_phase2_preview_20261207 import plan,review_revisions,validate_revisions
        from app.assessment_public_document_benchmark_20261207 import load_cases
        from app.assessment_public_document_phase2_run_20261207 import _execution_identity
        gold={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in load_cases("challenge")["cases"]}
        a={**gold,"AD01":{"value":None,"quote":None}}
        old=plan("challenge",a,"layer1")
        new=plan("challenge",a,"layer1",variant="recovery")
        self.assertNotEqual(old["plan_digest"],new["plan_digest"])
        self.assertEqual(old["selected_ids"],new["selected_ids"])
        self.assertEqual(old["request"]["messages"][1],new["request"]["messages"][1])
        self.assertIn("number AND regulation year",new["request"]["messages"][0]["content"])
        self.assertNotEqual(_execution_identity({"pair_digest":"fixture"},[old]),_execution_identity({"pair_digest":"fixture"},[new]))
        revisions={i:gold[i] for i in new["selected_ids"]}
        accepted,issues=review_revisions("challenge",a,"layer1",new["plan_digest"],revisions,variant="recovery")
        self.assertFalse(issues)
        self.assertEqual(validate_revisions("challenge",a,"layer1",new["plan_digest"],accepted,variant="recovery")["after"]["correct"],12)
        with self.assertRaises(ValueError):validate_revisions("challenge",a,"layer1",new["plan_digest"],accepted)
