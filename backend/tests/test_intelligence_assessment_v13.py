import unittest

from app.intelligence_assessment_v13 import (
    Evidence, assess, OPERATIONS, REPUTATION, POTENTIAL, NEGATIVE, UNKNOWN, NA,
)


TEXT = "A public post reports a campaign meeting in Desa A and alleges cash distribution."
EVIDENCE = Evidence("fixture-1", TEXT, "CANDIDATE_TRACKING", "candidate-1")


def response(screening=NEGATIVE, categories=None, risk="LOW", fields=None, quote=None):
    return {"screening": screening, "categories": [OPERATIONS] if categories is None else categories,
            "risk": risk, "fields": fields or {}, "evidence_quote": quote}


class AssessmentCoreTests(unittest.TestCase):
    def run_case(self, *outputs, sample=0):
        calls = []
        def provider(model, messages):
            calls.append((model, messages))
            output = outputs[len(calls)-1]
            if isinstance(output, Exception):
                raise output
            return output
        return assess(EVIDENCE, model="fixture-model", provider=provider, sample_percent=sample), calls

    def test_primary_flag_cannot_be_dismissed(self):
        result, calls = self.run_case(response(POTENTIAL, quote="alleges cash distribution"), response())
        self.assertEqual(result["screening"], POTENTIAL)
        self.assertTrue(result["requires_human_review"])
        self.assertFalse(result["publication_authorized"])
        self.assertFalse(result["legal_violation_confirmed"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], calls[1][0])
        self.assertNotEqual(calls[0][1][0], calls[1][1][0])
        self.assertEqual(calls[0][1][1], calls[1][1][1])
        self.assertEqual(len(calls[1][1]), 2)

    def test_verifier_detects_missed_violation(self):
        result, _ = self.run_case(response(risk="HIGH"), response(POTENTIAL, quote="alleges cash distribution"))
        self.assertEqual(result["screening"], POTENTIAL)
        self.assertIn("ASSESSOR_DISAGREEMENT", result["review_reasons"])

    def test_routine_negative_does_not_trigger_second_call(self):
        result, calls = self.run_case(response())
        self.assertEqual(len(calls), 1)
        self.assertFalse(result["requires_human_review"])
        self.assertEqual(result["verification_status"], "NOT_SELECTED")

    def test_indonesian_risk_cue_selects_verifier_without_asserting_violation(self):
        evidence=Evidence('cue-fixture','Laporan membantah tuduhan politik uang di desa.', 'KEYWORD_SEARCH')
        calls=[]
        def provider(model,messages):
            calls.append(messages);return response()
        result=assess(evidence,model='fixture',provider=provider,sample_percent=0)
        self.assertEqual(len(calls),2)
        self.assertEqual(result['screening'],NEGATIVE)
        self.assertEqual(result['verification_selection']['negative_risk_cues'],['politik uang'])
        self.assertFalse(result['legal_violation_confirmed'])
        self.assertFalse(result['requires_human_review'])

    def test_negative_risk_cue_can_recover_missed_violation(self):
        evidence=Evidence('cue-miss','Warga melaporkan dugaan politik uang di desa.', 'KEYWORD_SEARCH')
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            return response() if len(calls)==1 else response(POTENTIAL,quote='dugaan politik uang')
        result=assess(evidence,model='fixture',provider=provider,sample_percent=0)
        self.assertEqual(result['screening'],POTENTIAL)
        self.assertIn('ASSESSOR_DISAGREEMENT',result['review_reasons'])

    def test_ambiguous_requires_review_even_if_verifier_negative(self):
        result, _ = self.run_case(response(UNKNOWN), response())
        self.assertEqual(result["screening"], UNKNOWN)
        self.assertTrue(result["requires_human_review"])

    def test_reputation_gets_secondary_screening(self):
        result, calls = self.run_case(response(NA, [REPUTATION]), response(NA, [REPUTATION]))
        self.assertEqual(len(calls), 2)
        self.assertFalse(result["requires_human_review"])

    def test_sample_routes_to_human_review(self):
        result, _ = self.run_case(response(), response(), sample=100)
        self.assertIn("QUALITY_SAMPLE", result["review_reasons"])

    def test_verifier_failure_is_not_clean(self):
        result, _ = self.run_case(response(risk="HIGH"), RuntimeError("offline"))
        self.assertEqual(result["verification_status"], "ERROR")
        self.assertTrue(result["requires_human_review"])
        self.assertEqual(result["screening"], UNKNOWN)

    def test_malformed_primary_cannot_pass(self):
        result, _ = self.run_case({"screening": []}, response())
        self.assertEqual(result["screening"], UNKNOWN)
        self.assertTrue(result["requires_human_review"])

    def test_unsupported_candidate_and_location_are_not_published(self):
        result, _ = self.run_case(response(fields={"candidate": {"value": "Candidate A", "quote": "not in source"}}), response())
        self.assertIsNone(result["fields"]["candidate"])
        self.assertIn("UNSUPPORTED_CONTEXT", result["review_reasons"])
        self.assertIsNone(result["fields"]["incident_location"])

    def test_candidate_value_not_supported_by_real_quote(self):
        result, _ = self.run_case(response(fields={"candidate": {"value": "Candidate X", "quote": "meeting in Desa A"}}), response())
        self.assertIsNone(result["fields"]["candidate"])
        self.assertIn("UNSUPPORTED_CONTEXT", result["review_reasons"])

    def test_primary_provider_failure_not_retried(self):
        result, calls = self.run_case(RuntimeError("offline"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["verification_status"], "ERROR")
        self.assertTrue(result["requires_human_review"])

    def test_conflicting_context_is_unresolved(self):
        a = response(risk="HIGH", fields={"incident_location": {"value": "Desa A", "quote": "meeting in Desa A"}})
        b = response()
        result, _ = self.run_case(a, b)
        self.assertIn("incident_location", result["differences"])
        self.assertIsNone(result["fields"]["incident_location"])

    def test_unsupported_violation_quote_still_flags(self):
        result, _ = self.run_case(response(POTENTIAL, quote="fabricated"), response())
        self.assertEqual(result["screening"], POTENTIAL)
        self.assertIsNone(result["primary"]["evidence_quote"])
        self.assertTrue(result["requires_human_review"])

    def test_dual_category_and_provenance(self):
        result, _ = self.run_case(response(categories=[OPERATIONS, REPUTATION]), response(categories=[OPERATIONS, REPUTATION]))
        self.assertEqual(set(result["categories"]), {OPERATIONS, REPUTATION})
        self.assertEqual(result["provenance"], "CANDIDATE_TRACKING")
        self.assertEqual(len(result["source_digest"]), 64)


if __name__ == "__main__":
    unittest.main()
