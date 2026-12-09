import unittest
from app.assessment_public_document_evidence_review_20261207 import exact_quote_candidate,evidence_review
from app.assessment_public_document_benchmark_20261207 import load_cases

class EvidenceReviewTests(unittest.TestCase):
    def test_unique_case_only_repair(self):
        self.assertEqual(exact_quote_candidate("Lokasi Kota Banda Aceh.","lokasi Kota Banda Aceh.")["quote"],"Lokasi Kota Banda Aceh.")
        for source,quote in (("Lokasi A. Lokasi A.","lokasi A."),("Lokasi A.","Lokasi B."),("Lokasi A.","Lokasi  A."),("Lokasi A.","Lokasi A.")):
            self.assertIsNone(exact_quote_candidate(source,quote))
    def test_saved_scores_unchanged_and_value_separate(self):
        cases=load_cases("challenge")["cases"]
        gold={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in cases}
        a={**gold,"AD06":{"value":"Kota Banda Aceh","quote":"lokasi kegiatan yang ditetapkan adalah Kota Banda Aceh."},
            "AD09":{"value":"PKPU-25-2023","quote":"PKPU Nomor 25 Tahun 2023"}}
        result=evidence_review("challenge",a,a,basis="SAVED_MODEL_FIXTURES")
        l=result["layers"][0]
        self.assertEqual(l["summary"]["value_correct"],11)
        self.assertEqual(l["summary"]["strict_correct"],10)
        self.assertEqual(l["summary"]["proposed_strict_correct"],11)
        self.assertEqual(result["shared_incorrect_value_count"],1)
        self.assertEqual(a["AD06"]["quote"][0],"l")
        self.assertEqual(result["new_provider_requests"],0)
        self.assertTrue(next(x for x in l["cases"] if x["id"]=="AD09")["context_review_required"])
        self.assertIsNone(next(x for x in l["cases"] if x["id"]=="AD09")["quote_repair_proposal"])
