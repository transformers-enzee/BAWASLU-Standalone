"""Synthetic public-document fixtures only."""
import copy
import unittest
from app.assessment_methodology_20261207 import ER, BR
from app.assessment_phase1_contract_20261207 import CONTRACT, NAMED, SCREEN_QUESTIONS
from app.assessment_contextual_phase1_20261207 import CONTEXT_CONTRACT
from app.assessment_phase2_contract_20261207 import CONTRACT as P2
from app.assessment_phase1_compact_20261207 import encode,decode,payload_comparison,COUNT
from app.assessment_registry_cache_20261207 import DraftRegistryCache
from app.assessment_registry_manifest_20261207 import build_manifest,manifest_identity
from app.assessment_synthetic_replay_20261207 import replay_fixture
SOURCE="Contoh fiktif: pengumuman jadwal pemungutan suara."
def answer(state="NO",quote=None):
    return {"state":state,"quote":quote,"reason_en":"Fictional test rationale.","reason_id":"Alasan pengujian fiktif."}
def layer():
    p={"contract":CONTEXT_CONTRACT,"assessment":{"contract":CONTRACT,
        "relevance":{k:answer() for k in ER+BR},
        "named_screening":{k:{q:answer() for q in SCREEN_QUESTIONS} for k in NAMED},
        "others":{k:answer() for k in ("specific_conduct","in_scope","not_covered")}},
        "context":{"locations":[],"activities":[],"incident_date":None,"event_anchor":None,
            "summary_en":"Fictional public announcement.","summary_id":"Pengumuman publik fiktif.","clues":[]}}
    p["assessment"]["relevance"]["ER06"]=answer("YES",SOURCE)
    return {"phase1":p,"phase2":None,"relevance_updates":None}
class IntegratedReplayTests(unittest.TestCase):
    def setUp(self):self.cache=DraftRegistryCache()
    def test_compact_lossless_and_size(self):
        p=layer()["phase1"]["assessment"];c=encode(p,SOURCE)
        self.assertEqual(COUNT,111)
        self.assertEqual(decode(c,SOURCE),p)
        self.assertGreater(payload_comparison(p,SOURCE)["bytes_saved"],0)
        for change in ("missing","bool_index","unused","unknown_quote"):
            q=copy.deepcopy(c)
            if change=="missing":q["answers"].pop()
            if change=="bool_index":q["answers"][0][0]=True
            if change=="unused":q["reasons"].append(["unused","tidak digunakan"])
            if change=="unknown_quote":q["quotes"][0]="invented"
            with self.assertRaises(ValueError):decode(q,SOURCE)
    def test_manifest_preserves_base(self):
        old=self.cache.identity;m=build_manifest(self.cache)
        self.assertEqual(len(m["legal_document_leads"]),6)
        self.assertEqual(self.cache.identity,old)
        self.assertEqual(m["base_snapshot_digest"],old[1])
        self.assertFalse(m["production_reference_allowed"])
        self.assertEqual(manifest_identity(self.cache),manifest_identity(self.cache))
    def test_routine_two_layer_replay(self):
        a=layer();b=layer();before=copy.deepcopy(a)
        r=replay_fixture(source=SOURCE,layer1=a,layer2=b,cache=self.cache,max_requests=2)
        self.assertEqual(a,before)
        self.assertEqual(r["simulated_requests"],2)
        self.assertEqual(r["actual_provider_requests"],0)
        self.assertFalse(r["comparison"]["relevance_differs"])
        self.assertFalse(r["comparison"]["independence_verified"])
        self.assertFalse(r["publication_allowed"])
    def test_revision_replay_and_budget(self):
        a=layer();b=layer()
        b["phase1"]["assessment"]["relevance"]["ER06"]=answer("UNDETERMINED")
        b["phase1"]["context"]["clues"]=[{"kind":"RELEVANCE","quote":"jadwal pemungutan suara","question":"Which context?"}]
        b["relevance_updates"]={"ER06":answer("YES",SOURCE)}
        with self.assertRaises(ValueError):
            replay_fixture(source=SOURCE,layer1=a,layer2=b,cache=self.cache,max_requests=2)
        r=replay_fixture(source=SOURCE,layer1=a,layer2=b,cache=self.cache,max_requests=3)
        self.assertTrue(r["comparison"]["relevance_differs"])
        self.assertEqual(r["simulated_requests"],3)
        self.assertEqual(r["layers"][1]["relevance_revision"]["proposed_summary"]["relevance"],"RELEVANT")
    def test_detailed_replay_and_ceiling(self):
        a=layer();b=layer()
        for item in (a,b):
            for q in ("VS01","VS02","VS03"):
                item["phase1"]["assessment"]["named_screening"]["V22"][q]=answer("YES",SOURCE)
            criteria={f"V22-C{i:02}":{"state":"UNKNOWN","reason_en":"Unknown.","reason_id":"Belum diketahui.","evidence_ids":[]} for i in range(1,6)}
            item["phase2"]={"contract":P2,"evidence":[],"findings":{"V22":{"criteria":criteria,"claim_status":"UNVERIFIED","reason_en":"Fictional.","reason_id":"Fiktif."}}}
        with self.assertRaises(ValueError):
            replay_fixture(source=SOURCE,layer1=a,layer2=b,cache=self.cache,max_requests=3)
        r=replay_fixture(source=SOURCE,layer1=a,layer2=b,cache=self.cache,max_requests=4)
        self.assertEqual(r["simulated_requests"],4)
        self.assertEqual(r["actual_provider_requests"],0)
        self.assertFalse(r["layers"][0]["phase2"]["legal_rule_execution_allowed"])
