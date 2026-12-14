import unittest
import json
from app.assessment_public_document_phase2_preview_20261207 import plan,validate_revisions,preview,prepared_revision_demo
from app.assessment_public_document_benchmark_20261207 import load_cases
from app.assessment_public_document_pair_diagnostics_20261207 import prepared_diagnostics

class FictionalPhase2(unittest.TestCase):
    def setUp(self):
        self.gold={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in load_cases("challenge")["cases"]}
        self.a={k:dict(v) for k,v in self.gold.items()}
        self.b={k:dict(v) for k,v in self.gold.items()}
        self.a["AD01"]={"value":None,"quote":None}

    def test_layer_independent_and_no_gold_in_requests(self):
        a=plan("challenge",self.a,"layer1");b=plan("challenge",self.b,"layer2")
        self.assertIn("AD01",a["selected_ids"])
        self.assertNotEqual(a["plan_digest"],b["plan_digest"])
        rows=json.loads(a["request"]["messages"][1]["content"])["cases"]
        row=next(r for r in rows if r["id"]=="AD01")
        self.assertIsNone(row["original"]["value"])
        self.assertEqual(set(row),{"id","field","text","original","reason","literal_clues"})
        self.assertEqual([c["value"] for c in row["literal_clues"]],["2025-05-10","2025-05-12"])
        self.assertNotIn("expected",json.dumps(rows))
        self.assertFalse(a["execution_allowed"])
        self.assertEqual(preview("challenge",self.a,self.b,basis="SAVED_MODEL_FIXTURES")["actual_provider_requests"],0)

    def test_revision_validation_and_immutable_original(self):
        p=plan("challenge",self.a,"layer1")
        revisions={i:self.gold[i] for i in p["selected_ids"]}
        r=validate_revisions("challenge",self.a,"layer1",p["plan_digest"],revisions)
        self.assertEqual(r["before"]["correct"],11)
        self.assertEqual(r["after"]["correct"],12)
        self.assertEqual(r["improved"],1)
        self.assertIsNone(self.a["AD01"]["value"])
        with self.assertRaises(ValueError):validate_revisions("challenge",self.a,"layer1","stale",revisions)
        with self.assertRaises(ValueError):validate_revisions("challenge",self.a,"layer1",p["plan_digest"],{})
        invalid={**revisions,"AD01":{"value":"2025-05-13","quote":"12 Mei 2025"}}
        with self.assertRaises(ValueError):validate_revisions("challenge",self.a,"layer1",p["plan_digest"],invalid)

    def test_prepared_only_demo(self):
        d=prepared_diagnostics("challenge")
        self.assertEqual(d["phase2_preview"]["planned_requests"],2)
        self.assertEqual(d["prepared_revision_demo"]["status"],"PREPARED_REFERENCE_REVISIONS_ONLY")
        self.assertEqual(d["prepared_revision_demo"]["layers"][0]["before"]["correct"],10)
        self.assertEqual(d["prepared_revision_demo"]["layers"][0]["after"]["correct"],12)
        self.assertEqual(d["prepared_revision_demo"]["layers"][1]["after"]["correct"],12)
