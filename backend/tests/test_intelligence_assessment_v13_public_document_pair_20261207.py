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
