import unittest
import inspect
from unittest.mock import patch

from app.inbox_human_decisions import validate_officer_decision, save_officer_decision
from app.inbox_gate_integrity import officer_decision_is_current
from app.inbox_human_queue import _officer_decision_status


class UnifiedOfficerDecisionValidationTests(unittest.TestCase):
    def payload(self, **overrides):
        value = {
            "election_relevance": "RELEVANT",
            "violation_assessment": "NON_VIOLATION",
            "relevance_rationale": "",
            "violation_rationale": "",
            "correction_basis": "",
            "additional_information": "",
        }
        value.update(overrides)
        return value

    def test_officer_submit_does_not_require_completed_ai_assessment(self):
        source = inspect.getsource(save_officer_decision)
        self.assertNotIn("PRISM_PENDING_OPENAI", source)
        self.assertNotIn("PRISM_OPENAI_TOPIC_CLASSIFIER", source)
        self.assertNotIn('relevance_label or "").upper() in ("", "UNASSESSED")', source)
        self.assertIn("source.text_content or source.canonical_url", source)
        self.assertIn("source_integrity_digest(source)", source)
        self.assertIn("assessment.id != body.expected_assessment_id", source)

    def test_officer_decision_remains_current_when_ai_assessment_changes(self):
        payload = {
            "source_integrity_digest": "a" * 64,
            "canonical_ai_assessment_preserved": True,
            "assessment_id": 123,
            "assessment_version": 1,
        }
        with patch("app.inbox_gate_integrity.source_integrity_digest", return_value="a" * 64):
            self.assertTrue(officer_decision_is_current(payload, object()))

    def test_officer_decision_becomes_stale_when_source_changes(self):
        payload = {
            "source_integrity_digest": "a" * 64,
            "canonical_ai_assessment_preserved": True,
        }
        with patch("app.inbox_gate_integrity.source_integrity_digest", return_value="b" * 64):
            self.assertFalse(officer_decision_is_current(payload, object()))

    def test_officer_decision_requires_preservation_marker(self):
        payload = {"source_integrity_digest": "a" * 64,
                   "canonical_ai_assessment_preserved": False}
        with patch("app.inbox_gate_integrity.source_integrity_digest", return_value="a" * 64):
            self.assertFalse(officer_decision_is_current(payload, object()))

    def test_campaign_totals_count_unique_case_ids_not_duplicate_evidence_links(self):
        import inspect
        from app.inbox_human_queue import campaign_decision_status_counts
        source = inspect.getsource(campaign_decision_status_counts)
        self.assertIn("seen_result_ids = set()", source)
        self.assertIn("if result_id in seen_result_ids:", source)
        self.assertIn("seen_result_ids.add(result_id)", source)

    def test_queue_population_eligibility_shared_by_filter_and_counts(self):
        from app.inbox_human_queue import _queue_eligible
        with patch("app.inbox_human_queue.review_status_matches", return_value=True):
            self.assertFalse(_queue_eligible(None, "all", "all", "all"))
            entry = {"action": "CHECK_RELEVANT_EVIDENCE", "requires_human_attention": False}
            self.assertTrue(_queue_eligible(entry, "all", "all", "all"))
            self.assertFalse(_queue_eligible(entry, "excluded", "all", "all"))
            self.assertFalse(_queue_eligible(entry, "all", "all", "attention"))

    def test_campaign_count_status_mapping_covers_all_outcomes(self):
        def entry(decision=None, current=False, review_status="NEEDS_REVIEW", complete=False):
            return {
                "officer_decision": decision,
                "officer_decision_current": current,
                "information_review_status": review_status,
                "operational_completeness": {"complete": complete},
            }

        self.assertEqual(_officer_decision_status(entry()), "unreviewed")
        self.assertEqual(_officer_decision_status(entry(
            {"election_relevance": "RELEVANT", "violation_assessment": "NON_VIOLATION"}, True
        )), "completed_non_violation")
        self.assertEqual(_officer_decision_status(entry(
            {"election_relevance": "RELEVANT", "violation_assessment": "POTENTIAL_VIOLATION"},
            True, "NEEDS_REVIEW", complete=True
        )), "completed_violation")
        self.assertEqual(_officer_decision_status(entry(
            {"election_relevance": "RELEVANT", "violation_assessment": "POTENTIAL_VIOLATION"},
            True, "OFFICER_VERIFIED", complete=False
        )), "pending")
        self.assertEqual(_officer_decision_status(entry(
            {"election_relevance": "NOT_RELEVANT"}, True
        )), "completed_not_relevant")
        for value in ("UNCERTAIN", "INSUFFICIENT_INFORMATION", "UNABLE_TO_DETERMINE"):
            self.assertEqual(_officer_decision_status(entry(
                {"election_relevance": value}, True
            )), "unable_to_determine")
            self.assertEqual(_officer_decision_status(entry(
                {"election_relevance": "RELEVANT", "violation_assessment": value}, True
            )), "unable_to_determine")
        self.assertEqual(_officer_decision_status(entry(
            {"election_relevance": "RELEVANT", "violation_assessment": "NON_VIOLATION"},
            False
        )), "pending")

    def test_additional_violation_requires_exactly_one_complete_section(self):
        from app.inbox_publication_gate import additional_violation_missing_group, evaluate_eligibility
        for jurisdiction, party, expected in ((True, True, None), (False, False, None),
                 (True, False, "involved_parties"), (False, True, "incident_jurisdiction")):
            self.assertEqual(additional_violation_missing_group(
                {"country": jurisdiction, "province": jurisdiction, "involved_party": party}), expected)
        for value in ("UNCERTAIN", "INSUFFICIENT_INFORMATION", "UNABLE_TO_DETERMINE"):
            route = evaluate_eligibility(12,7,{"election_relevance":value},current=True,operational_complete=True)
            self.assertEqual(route["reason"],"UNABLE_TO_DETERMINE")
            self.assertFalse(any(route["operational_eligibility"].values()))

    def test_canonical_unable_to_determine_is_valid_at_either_step(self):
        relevance = validate_officer_decision(self.payload(
            election_relevance="UNABLE_TO_DETERMINE", violation_assessment=None))
        self.assertEqual(relevance["election_relevance"], "UNABLE_TO_DETERMINE")
        violation = validate_officer_decision(self.payload(
            violation_assessment="UNABLE_TO_DETERMINE"))
        self.assertEqual(violation["violation_assessment"], "UNABLE_TO_DETERMINE")

    def test_relevant_requires_violation_decision(self):
        with self.assertRaisesRegex(ValueError, "required"):
            validate_officer_decision(self.payload(violation_assessment=None))

    def test_not_relevant_must_not_have_violation_decision(self):
        with self.assertRaisesRegex(ValueError, "must be empty"):
            validate_officer_decision(self.payload(
                election_relevance="NOT_RELEVANT",
                violation_assessment="NON_VIOLATION",
                relevance_rationale="Outside the election oversight scope."
            ))

    def test_legacy_uncertain_relevance_still_valid(self):
        result = validate_officer_decision(self.payload(
            election_relevance="UNCERTAIN",
            violation_assessment=None,
            relevance_rationale="The source does not provide enough election context."
        ))
        self.assertEqual(result["election_relevance"], "UNCERTAIN")
        self.assertIsNone(result["violation_assessment"])

    def test_legacy_insufficient_relevance_still_valid(self):
        result = validate_officer_decision(self.payload(
            election_relevance="INSUFFICIENT_INFORMATION",
            violation_assessment=None,
            relevance_rationale="The source evidence is incomplete for relevance assessment."
        ))
        self.assertIsNone(result["violation_assessment"])

    def test_relevant_non_violation_is_valid_without_extra_rationale(self):
        result = validate_officer_decision(self.payload())
        self.assertEqual(result["violation_assessment"], "NON_VIOLATION")

    def test_potential_violation_requires_correction_basis(self):
        with self.assertRaisesRegex(ValueError, "correction basis"):
            validate_officer_decision(self.payload(violation_assessment="POTENTIAL_VIOLATION"))

    def test_potential_violation_with_correction_basis_and_optional_information_is_valid(self):
        result = validate_officer_decision(self.payload(
            violation_assessment="POTENTIAL_VIOLATION",
            correction_basis="MONEY_POLITICS",
            additional_information=""
        ))
        self.assertEqual(result["violation_assessment"], "POTENTIAL_VIOLATION")
        self.assertEqual(result["correction_basis"], "MONEY_POLITICS")
        self.assertEqual(result["additional_information"], "")

    def test_additional_information_is_optional_for_non_relevant(self):
        result = validate_officer_decision(self.payload(
            election_relevance="NOT_RELEVANT",
            violation_assessment=None,
            additional_information=""
        ))
        self.assertEqual(result["additional_information"], "")

    def test_additional_information_is_optional_for_insufficient_violation(self):
        result = validate_officer_decision(self.payload(
            violation_assessment="INSUFFICIENT_INFORMATION",
            additional_information=""
        ))
        self.assertEqual(result["violation_assessment"], "INSUFFICIENT_INFORMATION")

    def test_revision_requires_justification_and_rejects_duplicates(self):
        from app.inbox_human_decisions import validate_decision_revision
        previous = validate_officer_decision(self.payload())
        revised = validate_officer_decision(self.payload(election_relevance="NOT_RELEVANT", violation_assessment=None))
        self.assertEqual(validate_decision_revision(None, previous, ""), "")
        with self.assertRaisesRegex(ValueError, "No decision changes"):
            validate_decision_revision(previous, previous, "Already reviewed")
        with self.assertRaisesRegex(ValueError, "Revision justification"):
            validate_decision_revision(previous, revised, "short")
        self.assertEqual(validate_decision_revision(previous, revised, "New source context"), "New source context")
        self.assertEqual(validate_decision_revision(previous, previous, "Source revalidated", False), "Source revalidated")

    def test_audit_event_projection_distinguishes_revisions_and_current_decision(self):
        from types import SimpleNamespace
        import json
        from app.inbox_human_decisions import audit_event_projection, DECISION_ACTION
        row = SimpleNamespace(id=123, action=DECISION_ACTION, actor_id="7", actor_name="Officer", occurred_at="2026-12-07T00:00:00Z", changes_json=json.dumps({"decision":{"election_relevance":"RELEVANT"}, "previous_decision":{"election_relevance":"NOT_RELEVANT"}}))
        result = audit_event_projection(row, 123, True)
        self.assertEqual(result["event_kind"], "decision_revision")
        self.assertTrue(result["is_current_decision"])
        self.assertEqual(result["reviewer_name"], "Officer")
        self.assertFalse(audit_event_projection(row, 124, True)["is_current_decision"])
        self.assertFalse(audit_event_projection(row, 123, False)["is_current_decision"])
        row.changes_json = "{}"
        self.assertEqual(audit_event_projection(row, 123, True)["event_kind"], "initial_decision")
        row.action = "GATE1_FIELD_CORRECTED"
        self.assertEqual(audit_event_projection(row, 123, True)["event_kind"], "information_event")
        self.assertFalse(audit_event_projection(row, 123, True)["is_current_decision"])

    def test_invalid_relevance_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid election relevance"):
            validate_officer_decision(self.payload(election_relevance="MAYBE"))


class PublicationGateEligibilityTests(unittest.TestCase):
    def test_routing_matrix(self):
        from app.inbox_publication_gate import evaluate_eligibility
        cases = [
            (None, False, False, False, False),
            ({"election_relevance":"NOT_RELEVANT"}, True, True, False, False),
            ({"election_relevance":"UNCERTAIN"}, True, True, False, False),
            ({"election_relevance":"INSUFFICIENT_INFORMATION"}, True, True, False, False),
            ({"election_relevance":"RELEVANT","violation_assessment":"INSUFFICIENT_INFORMATION"}, True, True, False, False),
            ({"election_relevance":"RELEVANT","violation_assessment":"NON_VIOLATION"}, True, False, False, True),
            ({"election_relevance":"RELEVANT","violation_assessment":"POTENTIAL_VIOLATION"}, True, False, False, False),
            ({"election_relevance":"RELEVANT","violation_assessment":"POTENTIAL_VIOLATION"}, True, True, True, True),
            ({"election_relevance":"RELEVANT","violation_assessment":"POTENTIAL_VIOLATION"}, False, True, False, False),
        ]
        for decision,current,complete,operations,reputation in cases:
            with self.subTest(decision=decision,current=current,complete=complete):
                result=evaluate_eligibility(21,7,decision,current=current,operational_complete=complete)
                self.assertEqual(result["operational_eligibility"],{"electoral_operations":operations,"reputation":reputation})
                self.assertFalse(result["dispatch_performed"])
                self.assertFalse(result["automatic_publication"])

    def test_qa_simulation_and_campaign_identity(self):
        from app.inbox_publication_gate import evaluate_eligibility
        decision={"election_relevance":"RELEVANT","violation_assessment":"POTENTIAL_VIOLATION"}
        qa=evaluate_eligibility(9,7,decision,current=True,operational_complete=True)
        self.assertTrue(qa["qa_simulation"])
        self.assertTrue(qa["eligibility"]["electoral_operations"])
        self.assertFalse(any(qa["operational_eligibility"].values()))
        first=evaluate_eligibility(21,7,decision,current=True)
        second=evaluate_eligibility(22,7,decision,current=True)
        self.assertNotEqual(first["case_key"],second["case_key"])
        self.assertEqual(first,evaluate_eligibility(21,7,decision,current=True))

    def test_endpoint_uses_latest_authorized_snapshot(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app.inbox_human_decisions import routing_eligibility
        import json
        campaign,source=SimpleNamespace(id=21),SimpleNamespace(id=7)
        latest=SimpleNamespace(id=123,changes_json=json.dumps({"decision":{"election_relevance":"RELEVANT","violation_assessment":"POTENTIAL_VIOLATION"}}))
        with patch("app.inbox_human_decisions._authorize",return_value=({},campaign,source)) as auth, \
             patch("app.inbox_human_decisions._decision_events") as events, \
             patch("app.inbox_publication_gate.officer_decision_is_current",return_value=True), patch("app.inbox_publication_gate.resolve_operational_completeness",return_value={"resolved":False,"complete":False}), patch("app.inbox_publication_gate.resolve_reputation_sentiment",return_value={"label":"NEUTRAL","basis":"SAVED_ASSESSMENT"}):
            events.return_value.first.return_value=latest
            db=Mock()
            result=routing_eligibility(21,7,user=object(),db=db)
            auth.assert_called_once()
            self.assertEqual(result["decision_revision"],123)
            self.assertFalse(result["eligibility"]["reputation"])
            self.assertFalse(result["eligibility"]["electoral_operations"])
            self.assertFalse(result["operational_completeness_resolved"])
            db.commit.assert_not_called()


class OperationalCompletenessTests(unittest.TestCase):
    def test_required_fields_and_explicit_role(self):
        from app.inbox_publication_gate import operational_completeness
        fields={
            "incident_jurisdiction":{"effective":'{"country":"Indonesia","province":"Jawa Barat"}'},
            "candidate_names":{"effective":'[{"name":"Example","role":"Candidate"}]'},
        }
        self.assertTrue(operational_completeness(fields)["complete"])
        for bad in ('{}','{"country":"Indonesia"}','{"country":"Indonesia","province":"Unknown"}','invalid'):
            self.assertFalse(operational_completeness({**fields,"incident_jurisdiction":{"effective":bad}})["complete"])
        for bad in ('[]','["Example"]','[{"name":"Example"}]','[{"name":"Example","role":" "}]'):
            self.assertFalse(operational_completeness({**fields,"candidate_names":{"effective":bad}})["complete"])
        self.assertFalse(operational_completeness({**fields,"candidate_names":{"effective":fields["candidate_names"]["effective"],"mode":"UNAVAILABLE"}})["complete"])
        self.assertTrue(operational_completeness({**fields,"candidate_names":{"effective":"[]"},"organizations":{"effective":[{"label":"Example organization","type":"Observer"}]}})["complete"])

    def test_operational_storage_gap_fails_closed_without_query(self):
        from app.inbox_publication_gate import resolve_operational_completeness
        from unittest.mock import Mock
        db=Mock()
        from types import SimpleNamespace
        with patch("app.inbox_gate_real_qa_v1867.is_qa_campaign",return_value=False), patch("app.inbox_publication_gate.operational_fields",return_value={"fields":{}}):
            result=resolve_operational_completeness(db,SimpleNamespace(id=21),object())
        self.assertTrue(result["resolved"])
        self.assertFalse(result["complete"])
        db.query.assert_not_called()

    def test_qa_resolver_uses_persisted_fields_and_isolates_routing(self):
        from app.inbox_publication_gate import resolve_operational_completeness, evaluate_eligibility
        from types import SimpleNamespace
        from unittest.mock import Mock
        campaign,source=SimpleNamespace(id=9),SimpleNamespace(id=7)
        fields={"incident_jurisdiction":{"effective":{"country":"Indonesia","province":"Jawa Barat"}},"political_parties":{"effective":[{"name":"Example","type":"Party"}]}}
        with patch("app.inbox_gate_real_qa_v1867.is_qa_campaign",return_value=True), patch("app.inbox_human_corrections._latest_assessment",return_value=object()), patch("app.inbox_human_full_review_v1868.full_projection",return_value={"fields":fields}) as projection:
            complete=resolve_operational_completeness(Mock(),campaign,source)
            self.assertTrue(complete["complete"])
            projection.return_value={"fields":fields,"history_truncated":True}
            self.assertFalse(resolve_operational_completeness(Mock(),campaign,source)["complete"])
        result=evaluate_eligibility(9,7,{"election_relevance":"RELEVANT","violation_assessment":"POTENTIAL_VIOLATION"},current=True,operational_complete=complete["complete"])
        self.assertTrue(result["eligibility"]["electoral_operations"])
        self.assertFalse(any(result["operational_eligibility"].values()))


if __name__ == "__main__":
    unittest.main()

class OperationalSnapshotTests(unittest.TestCase):
    def test_latest_snapshot_only_and_stale_source(self):
        import json
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app.inbox_publication_gate import operational_fields
        db=Mock()
        event=SimpleNamespace(id=11,changes_json=json.dumps({"source_integrity_digest":"a","qa_audit_only":False,"snapshot":{"incident_jurisdiction":"{}"}}))
        db.query.return_value.filter_by.return_value.order_by.return_value.first.return_value=event
        with patch("app.inbox_gate_integrity.source_integrity_digest",return_value="a"):
            result=operational_fields(db,SimpleNamespace(id=21),SimpleNamespace(id=7))
        self.assertEqual(result["fields"]["incident_jurisdiction"]["effective"],"{}")
        self.assertEqual(result["revision"],11)
        with patch("app.inbox_gate_integrity.source_integrity_digest",return_value="b"):
            result=operational_fields(db,SimpleNamespace(id=21),SimpleNamespace(id=7))
        self.assertTrue(result["stale"])
        self.assertEqual(result["fields"]["incident_jurisdiction"]["effective"],"")
        with self.assertRaises(ValueError):
            operational_fields(db,SimpleNamespace(id=9),SimpleNamespace(id=7))



class ReputationSentimentTests(unittest.TestCase):
    def test_officer_correction_precedence_and_unclassified(self):
        from types import SimpleNamespace
        from app.inbox_publication_gate import reputation_sentiment
        assessment=SimpleNamespace(id=8,sentiment="NEGATIVE")
        correction=SimpleNamespace(id=11,sentiment="positive")
        self.assertEqual(reputation_sentiment(assessment,correction)["label"],"POSITIVE")
        self.assertEqual(reputation_sentiment(assessment,None)["label"],"NEGATIVE")
        self.assertEqual(reputation_sentiment(None,None)["label"],"UNCLASSIFIED")
        correction.sentiment="UNKNOWN"
        self.assertEqual(reputation_sentiment(assessment,correction)["label"],"NEGATIVE")
        self.assertEqual(reputation_sentiment(None,correction)["label"],"UNCLASSIFIED")

    def test_qa_override_precedence(self):
        from types import SimpleNamespace
        from app.inbox_publication_gate import reputation_sentiment
        correction=SimpleNamespace(id=11,sentiment="POSITIVE")
        qa={"sentiment_basis":"QA_OFFICER_OVERRIDE","effective_sentiment":"NEGATIVE","qa_sentiment_event":14}
        self.assertEqual(reputation_sentiment(None,correction,qa)["label"],"NEGATIVE")
        qa["sentiment_basis"]="SAVED_ASSESSMENT"
        self.assertEqual(reputation_sentiment(None,correction,qa)["label"],"POSITIVE")

    def test_pending_case_skips_sentiment_queries(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app.inbox_human_decisions import routing_eligibility
        campaign,source=SimpleNamespace(id=21),SimpleNamespace(id=7)
        with patch("app.inbox_human_decisions._authorize",return_value=({},campaign,source)), patch("app.inbox_human_decisions._decision_events") as events, patch("app.inbox_publication_gate.resolve_reputation_sentiment") as sentiment:
            events.return_value.first.return_value=None
            result=routing_eligibility(21,7,user=object(),db=Mock())
            self.assertIsNone(result["reputation_sentiment"])
            sentiment.assert_not_called()


class PublicationGateFinalRegressionTests(unittest.TestCase):
    def test_qa_identity_and_synthetic_relink_are_never_operational(self):
        from types import SimpleNamespace as NS
        from app.inbox_publication_gate import latest_snapshot_eligibility
        import json
        event=NS(id=10,changes_json=json.dumps({"decision":{"election_relevance":"RELEVANT","violation_assessment":"POTENTIAL_VIOLATION"}}))
        for campaign,source in [
            (NS(id=9),NS(id=7)),
            (NS(id=21,name="BAWASLU Gate 1 QA Pilot"),NS(id=7)),
            (NS(id=21),NS(id=7,provider="GATE1_QA_SYNTHETIC")),
            (NS(id=21),NS(id=7,provider_result_id="GATE1-QA-example")),
        ]:
            with patch("app.inbox_publication_gate.officer_decision_is_current",return_value=True):
                result=latest_snapshot_eligibility(campaign,source,event,operational_complete=True)
            self.assertTrue(result["qa_simulation"])
            self.assertFalse(any(result["operational_eligibility"].values()))

    def test_scoped_endpoint_recomputes_revision_completeness_and_sentiment(self):
        from types import SimpleNamespace as NS
        from unittest.mock import Mock
        from app.inbox_human_decisions import routing_eligibility
        import json
        campaign,source=NS(id=21),NS(id=7)
        db=Mock()
        def event(revision,relevance,violation):
            return NS(id=revision,changes_json=json.dumps({"decision":{"election_relevance":relevance,"violation_assessment":violation}}))
        with patch("app.inbox_human_decisions._authorize",return_value=({},campaign,source)), patch("app.inbox_human_decisions._decision_events") as events, patch("app.inbox_publication_gate.officer_decision_is_current",return_value=True), patch("app.inbox_publication_gate.resolve_operational_completeness") as completeness, patch("app.inbox_publication_gate.resolve_reputation_sentiment") as sentiment:
            events.return_value.first.return_value=event(1,"RELEVANT","POTENTIAL_VIOLATION")
            completeness.return_value={"resolved":True,"complete":False}
            sentiment.return_value={"label":"NEGATIVE"}
            first=routing_eligibility(21,7,user=object(),db=db)
            self.assertEqual(first["operational_eligibility"],{"electoral_operations":False,"reputation":False})
            self.assertIsNone(first["reputation_sentiment"])
            completeness.return_value={"resolved":True,"complete":True}
            sentiment.return_value={"label":"POSITIVE"}
            second=routing_eligibility(21,7,user=object(),db=db)
            self.assertEqual(second["operational_eligibility"],{"electoral_operations":True,"reputation":True})
            self.assertEqual(second["reputation_sentiment"]["label"],"POSITIVE")
            self.assertEqual(first["case_key"],second["case_key"])
            events.return_value.first.return_value=event(2,"RELEVANT","NON_VIOLATION")
            third=routing_eligibility(21,7,user=object(),db=db)
            self.assertEqual(third["decision_revision"],2)
            self.assertFalse(third["operational_eligibility"]["electoral_operations"])
            events.return_value.first.return_value=event(3,"NOT_RELEVANT",None)
            fourth=routing_eligibility(21,7,user=object(),db=db)
            self.assertFalse(any(fourth["operational_eligibility"].values()))
            self.assertIsNone(fourth["reputation_sentiment"])
            self.assertEqual(completeness.call_count,2)
            self.assertEqual(sentiment.call_count,2)
        db.add.assert_not_called()
        db.commit.assert_not_called()

    def test_authorization_denial_prevents_all_routing_reads(self):
        from fastapi import HTTPException
        from unittest.mock import Mock
        from app.inbox_human_decisions import routing_eligibility
        db=Mock()
        with patch("app.inbox_human_decisions._authorize",side_effect=HTTPException(403,"Denied")), patch("app.inbox_human_decisions._decision_events") as events:
            with self.assertRaises(HTTPException):
                routing_eligibility(21,7,user=object(),db=db)
            events.assert_not_called()
        db.query.assert_not_called()


class QueueCountEfficiencyTests(unittest.TestCase):
    def test_page_only_skips_population_scan_but_preserves_authorization(self):
        from unittest.mock import Mock
        from app.inbox_human_gate import review_queue
        db=Mock()
        with patch("app.inbox_human_gate._read_enabled"), patch("app.inbox_human_gate._grant",return_value={"id":1}), patch("app.inbox_human_gate._campaign") as campaign, patch("app.inbox_human_gate.paginated_review_queue",return_value={"items":[]}), patch("app.inbox_human_gate.campaign_decision_status_counts",return_value={"all":10}) as counts:
            result=review_queue(21,user=object(),db=db,include_counts=False)
            self.assertNotIn("decision_status_counts",result)
            counts.assert_not_called()
            campaign.assert_called_once()
            result=review_queue(21,user=object(),db=db)
            self.assertEqual(result["decision_status_counts"]["all"],10)
            counts.assert_called_once()


class QueueBatchEfficiencyTests(unittest.TestCase):
    def test_adaptive_batch_limits(self):
        from app.inbox_human_queue import queue_batch_size, MAX_SCAN_PER_REQUEST, FETCH_BATCH
        self.assertEqual(queue_batch_size(10,0),20)
        self.assertEqual(queue_batch_size(10,20),40)
        self.assertEqual(queue_batch_size(10,40),80)
        self.assertLessEqual(queue_batch_size(10,500),FETCH_BATCH)
        self.assertEqual(queue_batch_size(10,MAX_SCAN_PER_REQUEST-3),3)
        self.assertEqual(queue_batch_size(100,0),200)

    def test_payload_projection_retains_integrity(self):
        import inspect
        from app.inbox_human_queue import _classified_batch, paginated_review_queue, campaign_decision_status_counts
        for fn in (paginated_review_queue,campaign_decision_status_counts):
            self.assertIn("load_only(CampaignEvidence.id, CampaignEvidence.result_id)",inspect.getsource(fn))
        source=inspect.getsource(_classified_batch)
        self.assertIn("defer(SocialListeningResult.raw_payload_json)",source)
        self.assertIn("load_only(EvidenceReview.id, EvidenceReview.assessment_id, EvidenceReview.decision)",source)
        self.assertIn("officer_decision_is_current",source)


class QueueRequestEfficiencyTests(unittest.TestCase):
    def test_scope_memo_is_local_and_run_based(self):
        import inspect
        from app.inbox_human_queue import _classified_batch
        source=inspect.getsource(_classified_batch)
        self.assertIn("run_scope = {}",source)
        self.assertIn("if source.run_id not in run_scope:",source)
        self.assertIn("run_scope[source.run_id] = _result_in_scope(db, officer, source)",source)
        self.assertIn("if run_scope[source.run_id]:",source)

class OfficerBasisReferenceTests(UnifiedOfficerDecisionValidationTests):
    def test_all_new_bases_and_legacy_preservation(self):
        from app.inbox_human_decisions import CORRECTION_BASES
        self.assertEqual(len(CORRECTION_BASES), 25)
        for basis in CORRECTION_BASES:
            result = validate_officer_decision(self.payload(violation_assessment="POTENTIAL_VIOLATION", correction_basis=basis, additional_information="Explanation" if basis == "OTHER_SPECIFIED" else ""))
            self.assertEqual(result["correction_basis"], basis)
        legacy = self.payload(violation_assessment="POTENTIAL_VIOLATION", correction_basis="MISSING_CONTEXT")
        with self.assertRaises(ValueError):
            validate_officer_decision(legacy)
        self.assertEqual(validate_officer_decision(legacy, previous_basis="MISSING_CONTEXT")["correction_basis"], "MISSING_CONTEXT")
        with self.assertRaises(ValueError):
            validate_officer_decision(self.payload(violation_assessment="POTENTIAL_VIOLATION", correction_basis="OTHER_SPECIFIED"))
