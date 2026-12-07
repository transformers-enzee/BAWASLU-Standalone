"""Fictional, offline contract fixtures; not training labels or measured accuracy."""
import copy
import itertools
import unittest
from app.assessment_methodology_20261207 import ER, BR, VIOLATIONS
from app.assessment_phase1_contract_20261207 import (
    CONTRACT, NAMED, SCREEN_QUESTIONS, phase1_schema, prepare_draft_reference,
    screen_status, validate_phase1,
)
from app.assessment_registry_cache_20261207 import DraftRegistryCache

SOURCE="Pengumuman jadwal pemungutan suara diterbitkan."
def answer(state="NO", quote=None):
    return {"state":state,"quote":quote,"reason_en":"Synthetic fixture rationale.",
            "reason_id":"Alasan contoh fiktif."}
def packet():
    return {"contract":CONTRACT,"relevance":{k:answer() for k in ER+BR},
            "named_screening":{k:{q:answer() for q in SCREEN_QUESTIONS} for k in NAMED},
            "others":{k:answer() for k in ("specific_conduct","in_scope","not_covered")}}

class Phase1ContractTests(unittest.TestCase):
    def test_schema_and_cache(self):
        schema=phase1_schema()
        self.assertEqual(len(schema["properties"]["relevance"]["required"]),12)
        self.assertEqual(len(schema["properties"]["named_screening"]["required"]),24)
        cache=DraftRegistryCache()
        a=prepare_draft_reference(cache);b=prepare_draft_reference(cache)
        self.assertEqual(a,b)
        self.assertEqual(cache.statistics()["hits"],1)
        self.assertFalse(a["active"])
    def test_routine_announcement(self):
        p=packet();p["relevance"]["ER06"]=answer("YES",SOURCE)
        r=validate_phase1(p,SOURCE)
        self.assertEqual(r["relevance"]["relevance"],"RELEVANT")
        self.assertEqual(r["possible_types"],[])
        self.assertEqual(set(r["screening"]),set(VIOLATIONS))
        self.assertFalse(r["publication_allowed"])
    def test_unknown_not_no(self):
        p=packet();p["relevance"]["ER01"]=answer("UNDETERMINED")
        self.assertEqual(validate_phase1(p,SOURCE)["relevance"]["relevance"],"UNDETERMINED")
        self.assertEqual(screen_status(dict.fromkeys(SCREEN_QUESTIONS,"UNDETERMINED")),"UNDETERMINED")
    def test_screening_truth_table(self):
        for values in itertools.product(("YES","NO","UNDETERMINED"),repeat=4):
            r=screen_status(dict(zip(SCREEN_QUESTIONS,values)))
            if r=="POSSIBLE":
                self.assertEqual(values,("YES","YES","YES","NO"))
            if values[3]=="YES" or values[1]=="NO":
                self.assertEqual(r,"NOT_APPLICABLE")
    def test_scope_conflict_not_autocleared(self):
        p=packet()
        for q in ("VS01","VS02","VS03"):
            p["named_screening"]["V22"][q]=answer("YES",SOURCE)
        r=validate_phase1(p,SOURCE)
        self.assertTrue(r["scope_consistency_required"])
        self.assertFalse(r["publication_allowed"])
    def test_others_not_uncertainty_bucket(self):
        p=packet()
        p["others"]={k:answer("UNDETERMINED") for k in p["others"]}
        self.assertNotIn("V99",validate_phase1(p,SOURCE)["possible_types"])
    def test_reject_incomplete_fabricated_and_unexpected_fields(self):
        p=packet();del p["relevance"]["ER01"]
        with self.assertRaises(ValueError):validate_phase1(p,SOURCE)
        p=packet();p["relevance"]["ER01"]=answer("YES","fabricated")
        with self.assertRaises(ValueError):validate_phase1(p,SOURCE)
        p=packet();p["relevance"]["ER01"]=answer("YES")
        with self.assertRaises(ValueError):validate_phase1(p,SOURCE)
        p=packet();p["named_screening"]["V01"]["VS01"]["reason_id"]=""
        with self.assertRaises(ValueError):validate_phase1(p,SOURCE)
        p=packet();p["legal_verdict"]="confirmed"
        with self.assertRaises(ValueError):validate_phase1(p,SOURCE)
