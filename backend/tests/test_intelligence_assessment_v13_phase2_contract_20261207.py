"""Fictional public-procedure fixtures; no real-person data, provider or legal verdict."""
import unittest
from app.assessment_methodology_20261207 import ER, BR
from app.assessment_phase1_contract_20261207 import CONTRACT as P1, NAMED, SCREEN_QUESTIONS
from app.assessment_contextual_phase1_20261207 import CONTEXT_CONTRACT
from app.assessment_registry_cache_20261207 import DraftRegistryCache
from app.assessment_phase2_contract_20261207 import CONTRACT, phase2_schema, validate_phase2, schedule_reference

SOURCE="Contoh fiktif: laporan penyimpangan prosedur pemungutan suara belum diverifikasi."
def answer(state="NO",quote=None):
    return {"state":state,"quote":quote,"reason_en":"Synthetic rationale.","reason_id":"Alasan fiktif."}
def phase1(target=True):
    raw={"contract":CONTEXT_CONTRACT,
        "assessment":{"contract":P1,"relevance":{k:answer() for k in ER+BR},
        "named_screening":{k:{q:answer() for q in SCREEN_QUESTIONS} for k in NAMED},
        "others":{k:answer() for k in ("specific_conduct","in_scope","not_covered")}},
        "context":{"locations":[],"activities":[],"incident_date":None,"event_anchor":None,
            "summary_en":"Fictional report.","summary_id":"Laporan fiktif.","clues":[]}}
    raw["assessment"]["relevance"]["ER04"]=answer("YES",SOURCE)
    if target:
        for q in ("VS01","VS02","VS03"):
            raw["assessment"]["named_screening"]["V22"][q]=answer("YES",SOURCE)
    return raw
def phase2():
    criteria={f"V22-C{i:02}":{"state":"UNKNOWN","reason_en":"Unverified.","reason_id":"Belum terverifikasi.","evidence_ids":[]} for i in range(1,6)}
    criteria["V22-C01"]["state"]="MET"
    criteria["V22-C01"]["evidence_ids"]=["E1"]
    return {"contract":CONTRACT,"evidence":[{"id":"E1","quote":SOURCE}],
        "findings":{"V22":{"criteria":criteria,"claim_status":"ALLEGED","reason_en":"Reported, not verified.","reason_id":"Dilaporkan, belum terverifikasi."}}}

class Phase2ContractTests(unittest.TestCase):
    def setUp(self):
        self.cache=DraftRegistryCache()
    def test_target_schema_and_validation(self):
        schema=phase2_schema(phase1(),SOURCE,self.cache)
        self.assertEqual(schema["properties"]["findings"]["required"],["V22"])
        result=validate_phase2(phase2(),phase1(),SOURCE,self.cache)
        self.assertFalse(result["active"])
        self.assertFalse(result["publication_allowed"])
        self.assertFalse(result["legal_rule_execution_allowed"])
        self.assertIsNone(result["findings"][0]["legal_classification"])
        self.assertEqual(len(result["findings"][0]["unresolved_criteria"]),4)
    def test_incomplete_or_unsolicited_findings_rejected(self):
        for change in ("missing","extra","no_plan"):
            with self.subTest(change=change):
                p=phase2();p1=phase1(change!="no_plan")
                if change=="missing":del p["findings"]["V22"]["criteria"]["V22-C01"]
                if change=="extra":p["findings"]["V01"]=p["findings"]["V22"]
                with self.assertRaises(ValueError):validate_phase2(p,p1,SOURCE,self.cache)
    def test_evidence_errors(self):
        for change in ("invented","missing","unused","duplicate","unsupported_claim"):
            with self.subTest(change=change):
                p=phase2()
                if change=="invented":p["evidence"][0]["quote"]="Invented evidence"
                if change=="missing":p["findings"]["V22"]["criteria"]["V22-C01"]["evidence_ids"]=[]
                if change=="unused":p["evidence"].append({"id":"E2","quote":SOURCE})
                if change=="duplicate":p["evidence"].append(p["evidence"][0])
                if change=="unsupported_claim":p["findings"]["V22"]["claim_status"]="CORROBORATED"
                with self.assertRaises(ValueError):validate_phase2(p,phase1(),SOURCE,self.cache)
    def test_historical_schedule_boundaries(self):
        for day,expected in (("2024-02-10","CAMPAIGN"),("2024-02-11","QUIET"),("2024-02-13","QUIET"),("2024-02-14","VOTING")):
            result=schedule_reference(self.cache,"PEMILU-2024",day)
            self.assertIn(expected,[r["id"] for r in result["matches"]])
            self.assertEqual(result["applicability"],"NOT_ESTABLISHED")
            self.assertIsNone(result["legal_conclusion"])
        self.assertEqual(schedule_reference(self.cache,"PILKADA-2024","2024-02-11")["status"],"NO_DRAFT_DATE_OVERLAP")
        self.assertEqual(schedule_reference(self.cache,None,"2024-02-11")["status"],"UNRESOLVED")
        self.assertEqual(schedule_reference(self.cache,"PEMILU-2024","2024-02-30")["status"],"UNRESOLVED")
