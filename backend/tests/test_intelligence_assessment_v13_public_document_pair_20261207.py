import unittest
import json
from app.assessment_public_document_pair_20261207 import prepare,compare
from app.assessment_public_document_benchmark_20261207 import load_cases,evaluate

class PairContract(unittest.TestCase):
    def test_distinct_prompts_identical_fixture_input(self):
        requests,plan=prepare("validation")
        self.assertEqual(plan["planned_requests"],2)
        self.assertEqual(plan["case_count"],6)
        self.assertEqual(requests[0]["messages"][1],requests[1]["messages"][1])
        self.assertNotEqual(requests[0]["messages"][0],requests[1]["messages"][0])
        self.assertNotEqual(plan["layers"][0]["request_digest"],plan["layers"][1]["request_digest"])
        for c in json.loads(requests[0]["messages"][1]["content"])["cases"]:
            self.assertEqual(set(c),{"id","field","text"})
        self.assertNotEqual(plan["pair_digest"],prepare("refine")[1]["pair_digest"])
    def test_comparison_preserves_both_answers(self):
        cases=[c for c in load_cases()["cases"] if c["split"]=="validation"]
        a={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in cases}
        b={k:dict(v) for k,v in a.items()}
        c=next(c for c in cases if c["expected"] is not None)
        b[c["id"]]={"value":None,"quote":None}
        result=compare("validation",[(a,evaluate(a,split="validation")),(b,evaluate(b,split="validation"))])
        self.assertEqual(result["layer1_score"]["correct"],6)
        self.assertEqual(result["layer2_score"]["correct"],5)
        self.assertEqual(result["value_disagreements"],1)
        self.assertEqual(result["review_required"],1)

    def test_prepared_diagnostics_shared_error_and_reference_context(self):
        from app.assessment_public_document_pair_diagnostics_20261207 import prepared_diagnostics
        d=prepared_diagnostics("validation")
        self.assertEqual(d["basis"],"PREPARED_EXAMPLES")
        self.assertEqual(d["outcomes"],{"BOTH_CORRECT":3,"LAYER1_ONLY":1,"LAYER2_ONLY":1,"BOTH_INCORRECT":1})
        self.assertEqual(d["shared_wrong_value_count"],1)
        self.assertEqual(d["errors"]["MISSED_FACT"]["layer1"],1)
        self.assertEqual(d["errors"]["MISSED_FACT"]["layer2"],1)
        self.assertFalse(d["reference_context"]["used_in_model_prompt"])
        self.assertEqual(d["reference_context"]["document_examples"][0]["document"]["id"],"PKPU-17-2024")
        self.assertEqual(d["new_provider_requests"],0)
    def test_saved_diagnostics_checks_fixture_identity(self):
        from app.assessment_public_document_pair_diagnostics_20261207 import saved_diagnostics
        cases=[c for c in load_cases()["cases"] if c["split"]=="validation"]
        a={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in cases}
        _,plan=prepare("validation")
        score=evaluate(a,split="validation")
        result={**{k:plan[k] for k in ("pair_digest","dataset_digest","version")},
            "actual_provider_requests":2,"comparison":compare("validation",[(a,score),(a,score)])}
        d=saved_diagnostics("validation",result,plan)
        self.assertEqual(d["outcomes"]["BOTH_CORRECT"],6)
        result["comparison"]["cases"][0]["text"]="changed"
        with self.assertRaises(ValueError):saved_diagnostics("validation",result,plan)

    def test_advanced_challenge_preserves_baseline_and_balances_fields(self):
        from app.assessment_public_document_pair_diagnostics_20261207 import reference_context,prepared_diagnostics
        baseline=load_cases()
        self.assertEqual(len(baseline["cases"]),12)
        self.assertEqual(load_cases("validation"),baseline)
        self.assertEqual(prepare("validation")[1]["output_token_ceiling"],2400)
        advanced=load_cases("challenge")
        self.assertEqual(len(advanced["cases"]),12)
        self.assertTrue(set(c["id"] for c in baseline["cases"]).isdisjoint(c["id"] for c in advanced["cases"]))
        a,plan=prepare("challenge")
        self.assertEqual(plan["case_count"],12)
        self.assertEqual(plan["output_token_ceiling"],4800)
        self.assertEqual(a[0]["messages"][1],a[1]["messages"][1])
        self.assertNotEqual(plan["dataset_digest"],prepare("validation")[1]["dataset_digest"])
        pred={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in advanced["cases"]}
        scored=evaluate(pred,split="challenge")
        self.assertEqual(scored["summary"]["correct"],12)
        for field,v in scored["by_field"].items():
            self.assertEqual(v["count"],4)
        d=prepared_diagnostics("challenge")
        self.assertEqual(d["outcomes"]["BOTH_CORRECT"],9)
        context=reference_context("challenge")
        self.assertFalse(context["used_in_model_prompt"])
        self.assertEqual(len(context["document_examples"]),2)
        self.assertEqual(len(context["geographic_examples"]),2)
        self.assertEqual(context["geographic_examples"][0]["reference"]["name"],"Kabupaten Aceh Selatan")
        self.assertEqual(context["geographic_examples"][0]["reference"]["province_code"],"11")
