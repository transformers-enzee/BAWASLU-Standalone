import unittest
from copy import deepcopy
from app.assessment_feedback_v13 import feedback_diagnostics

def row(event=1,**changes):
    return {'correction_event_id':event,'campaign_id':'1','result_id':'2','field':'relevance',
            'previous_effective_value':'IRRELEVANT','officer_value':'RELEVANT',
            'correction_current':True,'information_review_status':'OFFICER_VERIFIED',
            'triage_decision':'ACCEPT_OFFLINE_EVALUATION','triage_revision':10,
            'offline_evaluation_candidate':True,'training_approved':False,
            'training_triggered':False,'model_promotion_approved':False,
            'reason':'PRIVATE_REASON','officer_id':'PRIVATE_OFFICER',**changes}

def page(*items):
    return {'items':list(items),'training_enabled':False,'automatic_publication':False}

class FeedbackTests(unittest.TestCase):
    def test_accepted_transitions_and_duplicate_pages(self):
        first=row()
        second=row(2,field='sentiment',previous_effective_value='NEGATIVE',officer_value='NEUTRAL')
        result=feedback_diagnostics([page(first,second),page(first)])
        self.assertEqual(result['distinct_correction_events'],2)
        self.assertEqual(result['duplicate_rows_ignored'],1)
        self.assertEqual(result['distinct_sources_with_eligible_transitions'],1)
        self.assertEqual(result['status_counts'],{'ELIGIBLE_FIELD_TRANSITION':2})
        self.assertEqual(len(result['transitions']),2)
        self.assertNotIn('PRIVATE',str(result))
        for key in ('original_ai_baseline_established','production_accuracy_measured','gold_labels_created','training_triggered','publication_authorized','paid_provider_called'):
            self.assertFalse(result[key])

    def test_current_and_offline_acceptance_required(self):
        stale=row(1,correction_current=False,offline_evaluation_candidate=False)
        unreviewed=row(2,triage_decision='UNREVIEWED',triage_revision=0,offline_evaluation_candidate=False)
        blocked=row(3,information_review_status='REVALIDATION_REQUIRED',offline_evaluation_candidate=False)
        result=feedback_diagnostics([page(stale,unreviewed,blocked)])
        self.assertEqual(result['status_counts'],{'SUPERSEDED_OR_STALE':1,'NOT_ACCEPTED_FOR_OFFLINE_EVALUATION':2})
        self.assertEqual(result['transitions'],[])

    def test_enrichment_is_not_a_field_label(self):
        result=feedback_diagnostics([page(row(field='enrichment',officer_value={'candidate':'private'},previous_effective_value=[]))])
        self.assertEqual(result['status_counts'],{'STRUCTURED_FIELD_REVIEW_REQUIRED':1})
        self.assertNotIn('private',str(result))
        self.assertFalse(result['gold_labels_created'])

    def test_conflicting_snapshots_and_current_corrections(self):
        with self.assertRaises(ValueError):
            feedback_diagnostics([page(row()),page(row(triage_revision=11))])
        result=feedback_diagnostics([page(row(),row(2,officer_value='UNCERTAIN'))])
        self.assertEqual(result['status_counts'],{'CONFLICTING_CURRENT_CORRECTIONS':2})
        self.assertEqual(result['transitions'],[])

    def test_inconsistent_flags_and_unknown_values(self):
        for bad in (row(training_approved=True),row(offline_evaluation_candidate=False),row(triage_revision=0)):
            with self.assertRaises(ValueError):feedback_diagnostics([page(bad)])
        result=feedback_diagnostics([page(row(officer_value='UNASSESSED'))])
        self.assertEqual(result['status_counts'],{'UNSUPPORTED_OR_UNCHANGED_TRANSITION':1})
