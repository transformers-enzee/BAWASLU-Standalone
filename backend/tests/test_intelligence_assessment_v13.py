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

    def test_registered_activity_profile_selects_one_call_but_risk_still_escalates(self):
        from app.candidate_identity_v13 import CandidateResolver
        body='Example Person attended a public meeting.'
        resolver=CandidateResolver([{'id':'candidate:1','name':'Example Person','aliases':[],
           'channels':[{'account_id':'10','platform':'instagram','handle':'example','registered':True}]}])
        channel={'account_id':'10','platform':'instagram','handle':'example','evidence_link_verified':True}
        scope={'kind':'WATCHLIST','name':'Example Person','capture_relation':'OWN_POST','tracked_candidate_id':'candidate:1'}
        e=Evidence('activity-fixture',body,'CANDIDATE_TRACKING',monitoring_context=scope)
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            return {**response(), 'relevance':{'label':'RELEVANT','quote':body,'reason':'fixture'},
                    'candidate_references':[{'mention':'Example Person','quote':body,'relationship':'ACTIVITY_PARTICIPANT'}],
                    'activities':[{'mention':'Example Person','quote':body,'activity_type':'MEETING','activity_quote':'attended a public meeting'}],
                    'sentiment':{'label':'POSITIVE','quote':body}}
        out=assess(e,model='fixture',provider=provider,sample_percent=0,candidate_resolver=resolver,channel=channel)
        self.assertEqual(len(calls),1)
        self.assertEqual(out['assessment_profile'],'REGISTERED_ACCOUNT_ACTIVITY')
        self.assertEqual(out['verification_status'],'NOT_SELECTED')
        self.assertFalse(out['sentiment']['public_sentiment_eligible'])
        self.assertEqual(out['relevance']['monitoring_retention'],'REGISTERED_ACCOUNT_RETAIN_ALL')
        self.assertFalse(out['publication_authorized'])
        calls.clear()
        out=assess(e,model='fixture',provider=provider,sample_percent=0,candidate_resolver=resolver)
        self.assertEqual(len(calls),2)
        self.assertEqual(out['assessment_profile'],'THIRD_PARTY_COMPREHENSIVE')
        calls.clear()
        def risky(model,messages):
            return {**provider(model,messages),'screening':POTENTIAL,'evidence_quote':body}
        out=assess(e,model='fixture',provider=risky,sample_percent=0,candidate_resolver=resolver,channel=channel)
        self.assertEqual(len(calls),2)
        self.assertEqual(out['screening'],POTENTIAL)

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


class OutputContractTests(unittest.TestCase):
    def test_exact_schema_and_malformed_output_diagnostics(self):
        from app.intelligence_assessment_v13 import assessment_response_schema, PROMPT_A, PROMPT_B
        schema=assessment_response_schema()
        self.assertEqual(set(schema['required']),set(schema['properties']))
        self.assertFalse(schema['additionalProperties'])
        self.assertIn('NOT_APPLICABLE',schema['properties']['screening']['enum'])
        self.assertIn('OUTPUT CONTRACT',PROMPT_A)
        self.assertIn('OUTPUT CONTRACT',PROMPT_B)
        def wrong(model,messages):return {'risk':'LOW','relevance':{'label':'RELEVANT','quote':TEXT,'reason':'fixture'}}
        result=assess(EVIDENCE,model='fixture',provider=wrong,sample_percent=0)
        self.assertEqual(result['output_quality'],'FORMAT_REVIEW_REQUIRED')
        self.assertIn('INVALID_SCREENING',result['format_diagnostics']['PRIMARY'])
        self.assertIn('INVALID_CATEGORIES',result['format_diagnostics']['VERIFIER'])
        self.assertFalse(result['publication_authorized'])

    def test_ordinary_non_electoral_content_keeps_supported_activity(self):
        body='Menerima para tamu di Balai Kota.'
        e=Evidence('ordinary-fixture',body,'CANDIDATE_TRACKING')
        def send(model,messages):return response(NA,categories=[],fields={'activity_summary':{'value':'Account reports receiving guests.','quote':body}})
        out=assess(e,model='fixture',provider=send,sample_percent=0)
        self.assertEqual(out['screening'],NA)
        self.assertEqual(out['output_quality'],'FORMAT_VALID')
        self.assertEqual(out['fields']['activity_summary']['quote'],body)
        self.assertFalse(out['legal_violation_confirmed'])


class IssueTaxonomyTests(unittest.TestCase):
    def test_taxonomy_and_legal_classification_are_distinct(self):
        from app.issue_taxonomy_v13 import ISSUES,LEGAL,EXTENSIONS,normalize_issue_proposals,resolve_issue_proposals
        self.assertEqual(len(ISSUES),19)
        self.assertEqual(len(EXTENSIONS),5)
        self.assertEqual(len(LEGAL),4)
        body='Warga melaporkan dugaan pemberian uang kepada pemilih.'
        raw={'issue_proposals':[{'code':'MONEY','priority':'PRIMARY','quote':body}]}
        a=normalize_issue_proposals(raw,body,POTENTIAL)
        out=resolve_issue_proposals(a,a,POTENTIAL)
        self.assertEqual(out['issues'][0]['code'],'MONEY')
        self.assertEqual(out['issues'][0]['status'],'AI_AGREEMENT_UNVERIFIED')
        self.assertEqual(out['legal_category_status'],'UNRESOLVED')
        self.assertFalse(out['legal_violation_confirmed'])
        self.assertEqual(normalize_issue_proposals(raw,body,NEGATIVE)['issues'],[])
        self.assertEqual(normalize_issue_proposals(raw,body,NA)['issues'],[])
        wrong=normalize_issue_proposals({'issue_proposals':[{'code':'UNKNOWN_CODE','priority':'PRIMARY','quote':body}]},body,POTENTIAL)
        self.assertEqual(wrong['rejected'],1)
        self.assertEqual(wrong['issues'],[])
        self.assertTrue(resolve_issue_proposals(a,wrong,POTENTIAL)['disagreement'])
    def test_prevention_message_not_automatically_an_issue(self):
        from app.issue_taxonomy_v13 import normalize_issue_proposals
        body='Pemilihan harus bebas politik uang.'
        a=normalize_issue_proposals({'issue_proposals':[{'code':'MONEY','priority':'PRIMARY','quote':body}]},body,NEGATIVE)
        self.assertEqual(a['issues'],[])
    def test_privacy_and_geographic_scope(self):
        from app.issue_taxonomy_v13 import normalize_issue_proposals
        from app.intelligence_assessment_v13 import assessment_response_schema
        body='Laporan dugaan kebocoran data pemilih.'
        a=normalize_issue_proposals({'issue_proposals':[{'code':'DATA_PRIV','priority':'PRIMARY','quote':body}]},body,POTENTIAL)
        self.assertIsNone(a['issues'][0]['quote'])
        self.assertTrue(a['issues'][0]['source_reference_only'])
        schema=assessment_response_schema()
        self.assertEqual(set(schema['properties']['locations']['items']['properties']),{'mention','quote','role','province'})
        self.assertIn('issue_proposals',schema['required'])


class SingleScreeningWireTests(unittest.TestCase):
    def test_single_screening_derives_electoral_category(self):
        from app.intelligence_assessment_v13 import _normalized,assessment_response_schema
        schema=assessment_response_schema()['properties']
        self.assertNotIn('categories',schema)
        self.assertIn('bawaslu_reputation',schema)
        e=Evidence('fixture','Pemilihan harus bebas politik uang.','KEYWORD_SEARCH')
        raw={'screening':NEGATIVE,'bawaslu_reputation':False,'risk':'LOW','fields':{}}
        result=_normalized(raw,e)
        self.assertFalse(result['malformed'])
        self.assertEqual(result['categories'],[OPERATIONS])
        self.assertEqual(result['screening'],NEGATIVE)
        raw['screening']=NA
        self.assertEqual(_normalized(raw,e)['categories'],[])
        raw['screening']='ELECTORAL_UNDETERMINED'
        result=_normalized(raw,e)
        self.assertEqual(result['categories'],[OPERATIONS])
        self.assertEqual(result['screening'],UNKNOWN)
        raw['categories']=[]
        self.assertTrue(_normalized(raw,e)['malformed'])

    def test_compound_venue_explicit_province_no_city_guess(self):
        from app.incident_context_v13 import location_candidates,clean_context
        quote='Menerima para tamu di Istana Merdeka, Jakarta.'
        rows=location_candidates('Istana Merdeka, Jakarta','',quote)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['province_code'],'31')
        self.assertIsNone(rows[0]['regency_city_code'])
        result=clean_context({'locations':[{'mention':'Istana Merdeka, Jakarta','quote':quote,'role':'ACTIVITY','province':''}]},quote)
        self.assertEqual(result['locations'][0]['options'],rows)
        self.assertEqual(result['locations'][0]['role'],'ACTIVITY')
        self.assertEqual(location_candidates('Istana Merdeka','',quote),[])
        self.assertEqual(location_candidates('Venue, Jakarta','','No matching source.'),[])


class RegisteredAliasVerificationTests(unittest.TestCase):
    def test_account_alias_proposal_gets_independent_check(self):
        from app.candidate_identity_v13 import CandidateResolver
        body='Example Person dikenal sebagai Wowo.'
        resolver=CandidateResolver([{'id':'candidate:1','name':'Example Person','aliases':[],
            'channels':[{'account_id':'10','platform':'instagram','handle':'example','registered':True}]}])
        channel={'account_id':'10','platform':'instagram','handle':'example','evidence_link_verified':True}
        scope={'kind':'WATCHLIST','name':'Example Person','capture_relation':'OWN_POST','tracked_candidate_id':'candidate:1'}
        e=Evidence('alias-account-fixture',body,'CANDIDATE_TRACKING',monitoring_context=scope)
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            return {**response(NA,categories=[]),'relevance':{'label':'RELEVANT','quote':body,'reason':'fixture'},
                    'alias_proposals':[{'canonical_name':'Example Person','alias':'Wowo','quote':body}]}
        out=assess(e,model='fixture',provider=provider,sample_percent=0,candidate_resolver=resolver,channel=channel)
        self.assertEqual(out['assessment_profile'],'REGISTERED_ACCOUNT_ACTIVITY')
        self.assertTrue(out['verification_selection']['mandatory'])
        self.assertEqual(len(calls),2)
        self.assertEqual(out['verification_status'],'COMPLETE')
        self.assertTrue(out['alias_review_proposals'][0]['assessor_agreement'])
        self.assertFalse(out['alias_review_proposals'][0]['automatic_registration'])
        self.assertFalse(out['publication_authorized'])


class ReversibleRelevanceTests(unittest.TestCase):
    def test_dimensions_separate_and_exclusion_requires_two_negatives(self):
        from app.relevance_v13 import relevance_dimensions
        def vote(label):
            return {'label':label,'quote':'Example evidence','reason':'fixture'}
        p={'relevance':vote('RELEVANT'),'candidate_relevance':vote('RELEVANT'),
           'electoral_relevance':vote('IRRELEVANT'),'bawaslu_relevance':vote('IRRELEVANT')}
        scope={'kind':'PROJECT','tracked_candidate_id':'candidate:1'}
        d=relevance_dimensions(p,p,scope=scope,screening=NA,categories=[])
        self.assertEqual(d['project']['label'],'RELEVANT')
        self.assertEqual(d['candidate']['label'],'RELEVANT')
        self.assertTrue(d['routing']['operational_exclusion_candidate'])
        self.assertTrue(d['routing']['retain_evidence'])
        self.assertFalse(d['routing']['publication_authorized'])
        d=relevance_dimensions(p,None,scope=scope,screening=NA,categories=[])
        self.assertEqual(d['electoral']['label'],'UNDETERMINED')
        self.assertFalse(d['routing']['operational_exclusion_candidate'])
        d=relevance_dimensions(p,p,scope=scope,screening=POTENTIAL,categories=[OPERATIONS])
        self.assertFalse(d['routing']['operational_exclusion_candidate'])
        self.assertTrue(d['routing']['potential_violation_review_required'])
        d=relevance_dimensions(p,{**p,'electoral_relevance':vote('RELEVANT')},scope=scope,screening=NA,categories=[])
        self.assertEqual(d['electoral']['label'],'UNDETERMINED')

    def test_manual_full_verification_and_relevance_reasons_are_independent(self):
        e=Evidence('reversible-1','Discussion of ordinary economic policy.','KEYWORD_SEARCH',
            monitoring_context={'kind':'PROJECT','name':'Economy','objective':'Economic developments'})
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            vote=lambda label:{'label':label,'quote':e.text,'reason':'fixture'}
            return {**response(NA,categories=[]),'relevance':vote('RELEVANT'),
                    'electoral_relevance':vote('IRRELEVANT'),'bawaslu_relevance':vote('IRRELEVANT'),
                    'candidate_relevance':vote('UNDETERMINED')}
        result=assess(e,model='fixture',provider=provider,sample_percent=0,force_verification=True)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][1],calls[1][1])
        self.assertNotEqual(calls[0][0],calls[1][0])
        self.assertTrue(result['relevance_dimensions']['routing']['operational_exclusion_candidate'])
        self.assertFalse(result['requires_human_review'])
        self.assertFalse(result['publication_authorized'])

    def test_inspection_and_human_override_contract(self):
        from app.project_relevance_inspection_v13 import inspection_label
        from app.relevance_correction_contract_v13 import effective_relevance
        self.assertEqual(inspection_label('NOT_ASSESSED'),'UNASSESSED')
        self.assertEqual(inspection_label('INPUT_CHANGED'),'UNDETERMINED')
        self.assertEqual(inspection_label('COMPATIBLE_SAVED_ASSESSMENT',{'relevance':{'label':'IRRELEVANT'}}),'UNDETERMINED')
        neg={'label':'IRRELEVANT'}
        self.assertEqual(inspection_label('COMPATIBLE_SAVED_ASSESSMENT',{'relevance':{'label':'IRRELEVANT','primary':neg,'verifier':neg}}),'IRRELEVANT')
        for ai in ('RELEVANT','IRRELEVANT','UNDETERMINED'):
            out=effective_relevance(ai,'IRRELEVANT',potential_violation=True)
            self.assertTrue(out['mandatory_violation_review'])
            self.assertTrue(out['retain_evidence'])
            self.assertFalse(out['publication_authorized'])
            self.assertEqual(out['effective_label'],'IRRELEVANT')
            self.assertEqual(effective_relevance(ai,None)['effective_label'],ai)


class RelevanceCorrectionAndWatchlistTests(unittest.TestCase):
    def test_candidate_dimension_is_independent_and_missing_is_uncertain(self):
        from app.project_relevance_inspection_v13 import inspection_label
        positive={'label':'RELEVANT'}
        negative={'label':'IRRELEVANT'}
        saved={'relevance':{'label':'RELEVANT'},'relevance_dimensions':{'candidate':{'label':'IRRELEVANT','primary':negative,'verifier':negative}}}
        self.assertEqual(inspection_label('COMPATIBLE_SAVED_ASSESSMENT',saved,'candidate'),'IRRELEVANT')
        self.assertEqual(inspection_label('INPUT_CHANGED',saved,'candidate'),'UNDETERMINED')
        self.assertEqual(inspection_label('COMPATIBLE_SAVED_ASSESSMENT',saved,'electoral'),'UNDETERMINED')
        saved['relevance_dimensions']['candidate']['verifier']=positive
        self.assertEqual(inspection_label('COMPATIBLE_SAVED_ASSESSMENT',saved,'candidate'),'UNDETERMINED')
    def test_correction_stream_is_independent_of_ai_run_and_restore_is_explicit(self):
        from app.relevance_correction_contract_v13 import correction_event,effective_relevance
        base=dict(scope_kind='WATCHLIST_RELATED',scope_id=2,source_id=12,actor_id=1,ai_run_id='old',current_revision=0,expected_revision=0,action='MARK_RELEVANT',reason='Correct contextual match.')
        first=correction_event(**base)
        self.assertEqual(first['override'],'RELEVANT')
        self.assertEqual(first['revision'],1)
        self.assertEqual(effective_relevance('IRRELEVANT',first['override'])['effective_label'],'RELEVANT')
        with self.assertRaises(ValueError):correction_event(**{**base,'current_revision':1})
        restored=correction_event(**{**base,'ai_run_id':'new','current_revision':1,'expected_revision':1,'previous_override':'RELEVANT','action':'RESTORE_AI'})
        self.assertIsNone(restored['override'])
        self.assertEqual(restored['revision'],2)
        self.assertTrue(effective_relevance('IRRELEVANT',restored['override'],potential_violation=True)['mandatory_violation_review'])
        self.assertFalse(restored['publication_authorized'])
