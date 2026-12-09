import unittest
from app.assessment_public_document_followup_20261207 import check_fact,followup
from app.assessment_public_document_benchmark_20261207 import load_cases
from app.assessment_public_document_pair_diagnostics_20261207 import prepared_diagnostics

class FictionalFollowup(unittest.TestCase):
    def test_deterministic_checks_do_not_need_gold(self):
        c={"field":"date","text":"Contoh latihan: kegiatan 7 Juni 2025."}
        self.assertEqual(check_fact(c,{"value":"2025-06-07","quote":"7 Juni 2025"})["status"],"EXPLICIT_FORM_CHECKED")
        self.assertEqual(check_fact(c,{"value":"2025-06-08","quote":"7 Juni 2025"})["reason"],"DATE_NOT_SUPPORTED_BY_QUOTE")
        self.assertEqual(check_fact(c,{"value":None,"quote":None})["reason"],"ABSTENTION_WITH_EXPLICIT_CLUES_CONTEXT_REVIEW")
        self.assertEqual(check_fact({"field":"date","text":"Contoh latihan: jadwal belum diumumkan."},{"value":None,"quote":None})["status"],"ABSTENTION_RETAINED")
        self.assertEqual(check_fact(c,{"value":"2025-06-07","quote":"invented"})["reason"],"EXACT_QUOTE_REQUIRED")
    def test_challenge_preserves_original_and_flags_competing_references(self):
        rows=load_cases("challenge")["cases"]
        answers={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in rows}
        r=followup("challenge",answers,answers,basis="PREPARED_EXAMPLES")
        by={c["id"]:c for c in r["cases"]}
        self.assertEqual(by["AD01"]["layer1"]["reason"],"MULTIPLE_EXPLICIT_DATES_CONTEXT_REVIEW")
        self.assertEqual(by["AD05"]["layer1"]["reference"]["record"]["name"],"Kabupaten Aceh Selatan")
        self.assertEqual(by["AD09"]["layer1"]["reason"],"MULTIPLE_DOCUMENT_IDS_CONTEXT_REVIEW")
        self.assertEqual(by["AD10"]["layer1"]["status"],"DRAFT_REFERENCE_MATCH")
        self.assertEqual(by["AD11"]["layer1"]["reason"],"ABSTENTION_WITH_EXPLICIT_CLUES_CONTEXT_REVIEW")
        self.assertEqual(by["AD05"]["layer1"]["reason"],"MULTIPLE_ADMINISTRATIVE_NAMES_CONTEXT_REVIEW")
        self.assertEqual(by["AD07"]["layer1"]["reason"],"ABSTENTION_WITH_EXPLICIT_CLUES_CONTEXT_REVIEW")
        self.assertEqual(by["AD04"]["layer1"]["status"],"ABSTENTION_RETAINED")
        self.assertIsNone(by["AD01"]["revised_answers"])
        self.assertEqual(r["revisions_performed"],0)
        self.assertFalse(r["original_answers_modified"])
        self.assertEqual(r["new_provider_requests"],0)
        self.assertEqual(answers["AD05"]["value"],"Kab. Aceh Selatan")
    def test_prepared_diagnostics_contains_followup(self):
        r=prepared_diagnostics("challenge")["followup"]
        self.assertEqual(r["basis"],"PREPARED_EXAMPLES")
        self.assertEqual(r["case_count"],12)
        self.assertGreater(r["review_required"],0)

    def test_shared_abstention_on_explicit_corrected_date_is_reviewed(self):
        r=prepared_diagnostics("challenge")["followup"]
        row=next(x for x in r["cases"] if x["id"]=="AD01")
        self.assertTrue(row["review_required"])
        self.assertEqual([x["value"] for x in row["source_candidates"]],["2025-05-10","2025-05-12"])
        for k in ("layer1","layer2"):
            self.assertIsNone(row[k]["original_value"])
            self.assertEqual(row[k]["reason"],"ABSTENTION_WITH_EXPLICIT_CLUES_CONTEXT_REVIEW")
        self.assertIsNone(row["revised_answers"])
    def test_publication_only_date_is_context_review_not_a_replacement(self):
        c={"field":"date","text":"Contoh latihan: dokumen diterbitkan pada 12 November 2024, tetapi tanggal kegiatan tidak dicantumkan."}
        self.assertEqual(check_fact(c,{"value":None,"quote":None})["reason"],"ABSTENTION_WITH_EXPLICIT_CLUES_CONTEXT_REVIEW")
