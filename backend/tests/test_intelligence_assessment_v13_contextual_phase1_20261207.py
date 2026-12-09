"""Synthetic regression only; no provider execution, model accuracy or legal labels."""
import json
import unittest
from pathlib import Path
from app.assessment_methodology_20261207 import ER, BR
from app.assessment_phase1_contract_20261207 import CONTRACT, NAMED, SCREEN_QUESTIONS
from app.assessment_contextual_phase1_20261207 import (
    CONTEXT_CONTRACT, contextual_schema, validate_contextual_phase1,
)
from app.assessment_registry_cache_20261207 import DraftRegistryCache

def answer(state="NO",quote=None):
    return {"state":state,"quote":quote,"reason_en":"Synthetic fixture.","reason_id":"Contoh fiktif."}

def packet():
    return {"contract":CONTEXT_CONTRACT,
        "assessment":{"contract":CONTRACT,"relevance":{k:answer() for k in ER+BR},
        "named_screening":{k:{q:answer() for q in SCREEN_QUESTIONS} for k in NAMED},
        "others":{k:answer() for k in ("specific_conduct","in_scope","not_covered")}},
        "context":{"locations":[],"activities":[],"incident_date":None,"event_anchor":None,
        "summary_en":"Synthetic public event context.","summary_id":"Konteks peristiwa publik fiktif.","clues":[]}}

class ContextualPhase1Tests(unittest.TestCase):
    def setUp(self):
        self.cache=DraftRegistryCache()
    def test_fixture_suite(self):
        path=Path(__file__).parent/"fixtures"/"dev1_phase1_context_20261207.json"
        cases=json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(len(cases),7)
        for c in cases:
            with self.subTest(case=c["id"]):
                p=packet();source=c["source"]
                if c["criterion"]:
                    state="YES" if c["relevance"]=="RELEVANT" else "UNDETERMINED"
                    p["assessment"]["relevance"][c["criterion"]]=answer(state,source)
                for field,role in (("location","INCIDENT"),("publisher","PUBLISHER")):
                    if field in c:
                        p["context"]["locations"].append({"mention":c[field],"quote":source,"role":role,"province":""})
                if "date" in c:p["context"]["incident_date"]={"value":c["date"],"quote":source}
                if "clue" in c:p["context"]["clues"].append(c["clue"])
                r=validate_contextual_phase1(p,source,self.cache)
                self.assertEqual(r["assessment"]["relevance"]["relevance"],c["relevance"])
                self.assertEqual(r["phase2_plan"]["status"],c["expected"])
                self.assertFalse(r["phase2_plan"]["execution_allowed"])
                if c["id"]=="geo-01":
                    self.assertEqual(r["context"]["incident_geography"]["province_code"],"11")
                    self.assertEqual(r["context"]["incident_date"]["value"],"2024-02-14")
                if c["id"] in ("publisher-01","unresolved-geo-01"):
                    self.assertIsNone(r["context"]["incident_geography"])
    def test_scope_conflict_blocks_detail(self):
        p=packet();source="Laporan fiktif mengenai penyimpangan prosedur pemungutan suara."
        for q in ("VS01","VS02","VS03"):
            p["assessment"]["named_screening"]["V22"][q]=answer("YES",source)
        r=validate_contextual_phase1(p,source,self.cache)
        self.assertEqual(r["phase2_plan"]["status"],"SCOPE_CONSISTENCY_REQUIRED")
        self.assertEqual(r["phase2_plan"]["targeted_types"],[])
        self.assertIn("V22",r["phase2_plan"]["unresolved_types"])
    def test_targeted_draft_only(self):
        p=packet();source="Laporan fiktif mengenai penyimpangan prosedur pemungutan suara."
        p["assessment"]["relevance"]["ER04"]=answer("YES",source)
        for q in ("VS01","VS02","VS03"):
            p["assessment"]["named_screening"]["V22"][q]=answer("YES",source)
        r=validate_contextual_phase1(p,source,self.cache)
        plan=r["phase2_plan"]
        self.assertEqual(plan["triggers"],["P203"])
        self.assertEqual(plan["targeted_types"],["V22"])
        self.assertFalse(plan["draft_violation_references"]["active"])
        self.assertFalse(plan["execution_allowed"])
    def test_bad_evidence(self):
        p=packet();source="Informasi pemungutan suara."
        p["context"]["clues"]=[{"kind":"GEOGRAPHY","quote":"fabricated","question":"Where?"}]
        with self.assertRaises(ValueError):validate_contextual_phase1(p,source,self.cache)
        p=packet();p["context"]["incident_date"]={"value":"2024-01-01","quote":source}
        with self.assertRaises(ValueError):validate_contextual_phase1(p,source,self.cache)
    def test_schema(self):
        self.assertEqual(set(contextual_schema()["required"]),{"contract","assessment","context"})
