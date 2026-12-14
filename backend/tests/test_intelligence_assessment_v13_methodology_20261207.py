"""Offline acceptance fixtures; no claims about real AI accuracy."""
import itertools
import unittest
from app.assessment_methodology_20261207 import (
    ER, BR, VIOLATIONS, load_draft_bundle, three_state_or,
    classify_relevance, further_assessment, nominal_request_ceiling,
)

class MethodologyFoundationTests(unittest.TestCase):
    def test_draft_registry_catalog(self):
        b=load_draft_bundle()
        self.assertFalse(b["active"])
        self.assertEqual(len(b["relevance"]),12)
        self.assertEqual(len(b["registries"]),6)
        rows=b["registries"]["R03"]["records"]
        self.assertEqual(tuple(x["id"] for x in rows), VIOLATIONS)
        self.assertTrue(all(x["definition"] and x["exclusion"] and x["status"]=="DRAFT_NOT_APPROVED" and not x["legal_mappings"] for x in rows))
        self.assertEqual(len(b["registries"]["R06"]["records"]),2)
    def test_all_group_combinations(self):
        for a,b in itertools.product(("YES","NO","UNDETERMINED"),repeat=2):
            result=classify_relevance(dict.fromkeys(ER,a)|dict.fromkeys(BR,b))
            expected="RELEVANT" if "YES" in (a,b) else "UNDETERMINED" if "UNDETERMINED" in (a,b) else "IRRELEVANT"
            self.assertEqual(result["relevance"],expected)
            self.assertEqual(len(result["categories"]),sum(x=="YES" for x in (a,b)))
            self.assertEqual(len(result["pending"]),sum(x=="UNDETERMINED" for x in (a,b)))
    def test_independent_criterion_or(self):
        x=dict.fromkeys(ER+BR,"NO")
        x["ER06"]="YES";x["BR04"]="UNDETERMINED"
        self.assertEqual(classify_relevance(x)["relevance"],"RELEVANT")
        self.assertEqual(classify_relevance(x)["pending"],["BR"])
        del x["ER01"]
        with self.assertRaises(ValueError):classify_relevance(x)
        with self.assertRaises(ValueError):three_state_or(["NO",None])
    def test_conditional_phase(self):
        self.assertFalse(further_assessment(eligible=False,violation=True,ai_needed=True)["phase2_ai"])
        self.assertFalse(further_assessment(eligible=True)["further_assessment"])
        self.assertTrue(further_assessment(eligible=True,context=True)["further_assessment"])
        self.assertFalse(further_assessment(eligible=True,context=True)["phase2_ai"])
        self.assertTrue(further_assessment(eligible=True,violation=True,ai_needed=True)["phase2_ai"])
    def test_request_ceiling_is_only_a_primitive(self):
        self.assertEqual(nominal_request_ceiling(21),84)
        with self.assertRaises(ValueError):nominal_request_ceiling(True)

if __name__=="__main__":
    unittest.main()
