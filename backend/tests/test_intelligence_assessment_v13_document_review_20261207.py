import copy
import unittest
from app.assessment_methodology_20261207 import ER, BR
from app.assessment_phase1_contract_20261207 import CONTRACT, NAMED, SCREEN_QUESTIONS
from app.assessment_contextual_phase1_20261207 import CONTEXT_CONTRACT
from app.assessment_registry_cache_20261207 import DraftRegistryCache
from app.assessment_document_review_20261207 import (
    review_relevance, compare_public_documents, legal_source_review, load_legal_leads,
)
SOURCE="Jadwal pemungutan suara disebutkan, tetapi jenis pemungutannya belum jelas."
def answer(state="NO",quote=None):
    return {"state":state,"quote":quote,"reason_en":"Fictional review.","reason_id":"Contoh fiktif."}
def packet():
    p={"contract":CONTEXT_CONTRACT,"assessment":{"contract":CONTRACT,
        "relevance":{k:answer() for k in ER+BR},
        "named_screening":{k:{q:answer() for q in SCREEN_QUESTIONS} for k in NAMED},
        "others":{k:answer() for k in ("specific_conduct","in_scope","not_covered")}},
        "context":{"locations":[],"activities":[],"incident_date":None,"event_anchor":None,
            "summary_en":"Fictional public document.","summary_id":"Dokumen publik fiktif.",
            "clues":[{"kind":"RELEVANCE","quote":"Jadwal pemungutan suara","question":"What is the subject?"}]}}
    p["assessment"]["relevance"]["ER06"]=answer("UNDETERMINED",SOURCE)
    return p

class DocumentReviewTests(unittest.TestCase):
    def test_relevance_proposal_retains_original(self):
        cache=DraftRegistryCache();p=packet();before=copy.deepcopy(p)
        r=review_relevance(p,SOURCE,cache,{"ER06":answer("YES",SOURCE)})
        self.assertEqual(p,before)
        self.assertEqual(r["original_relevance"]["ER06"]["state"],"UNDETERMINED")
        self.assertEqual(r["proposed_summary"]["relevance"],"RELEVANT")
        self.assertFalse(r["publication_allowed"])
        for updates in ({"ER01":answer("YES",SOURCE)},{"ER06":answer("YES","invented")},{"ER06":answer("NO")}):
            with self.assertRaises(ValueError):review_relevance(p,SOURCE,cache,updates)
    def test_comparison_provenance_and_limits(self):
        kw=dict(original="Synthetic bulletin: date A.",comparison="Synthetic schedule: date B.",
            original_quote="date A",comparison_quote="date B",original_source_id="DOC-A",
            comparison_source_id="DOC-B",relation="CONTRADICTS",same_subject=True,
            same_period=True,same_scope=True,rationale="Fictional document comparison.")
        r=compare_public_documents(**kw)
        self.assertEqual(r["factual_verification"],"UNVERIFIED")
        self.assertFalse(r["independence_verified"])
        self.assertEqual(compare_public_documents(**(kw|{"same_period":False}))["relation"],"NOT_COMPARABLE")
        for change in ({"comparison_source_id":"DOC-A"},{"comparison_quote":"invented"},{"comparison":kw["original"],"comparison_quote":"date A"}):
            with self.assertRaises(ValueError):compare_public_documents(**(kw|change))
    def test_legal_leads_not_approval(self):
        self.assertEqual(len(load_legal_leads()["records"]),3)
        before=legal_source_review("UU-7-2023","PEMILU","2023-05-03")
        self.assertIn("BEFORE_DOCUMENT_EFFECTIVE_DATE",before["reasons"])
        self.assertFalse(before["execution_allowed"])
        after=legal_source_review("UU-7-2023","PEMILU","2024-02-14")
        self.assertIsNone(after["legal_conclusion"])
        self.assertIn("CONSOLIDATED_PROVISION_REVIEW_REQUIRED",after["reasons"])
        self.assertIn("REGIME_NOT_MATCHED",legal_source_review("UU-7-2023","PILKADA",None)["reasons"])
