import copy
import unittest
from app.incident_context_v13 import clean_context, resolve_context, location_candidates, source_date
from app.incident_correlation_v13 import propose_link
from app.candidate_identity_v13 import CandidateResolver
from app.intelligence_assessment_v13 import assess, Evidence, OPERATIONS, POTENTIAL

IDENTITY={'candidates':[]}
TEXT='Laporan dugaan pelanggaran di Kota Bandung, Jawa Barat pada 2026-11-25. Media beralamat di Jakarta.'
LOC={'mention':'Kota Bandung','quote':'Laporan dugaan pelanggaran di Kota Bandung, Jawa Barat pada 2026-11-25',
     'role':'INCIDENT','province':'Jawa Barat'}
PUB={'mention':'Jakarta','quote':'Media beralamat di Jakarta','role':'PUBLISHER'}

class ContextTests(unittest.TestCase):
    def test_city_regency_ambiguity(self):
        self.assertGreaterEqual(len(location_candidates('Bandung','','Bandung')),2)
        self.assertEqual(len(location_candidates('Kota Bandung','Jawa Barat','Kota Bandung, Jawa Barat')),1)
        self.assertEqual(location_candidates('Kota Bandung','Jawa Timur','Kota Bandung, Jawa Timur'),[])
        self.assertEqual(location_candidates('Kota Bandung','Jawa Barat','Kota Bandung'),[])

    def test_publisher_not_incident(self):
        p=clean_context({'locations':[PUB]},TEXT)
        out=resolve_context(p,p,IDENTITY)
        self.assertIsNone(out['incident_location_proposal'])
        self.assertEqual(out['locations'][0]['role'],'PUBLISHER')

    def test_incident_location_agreement(self):
        p=clean_context({'locations':[LOC,PUB]},TEXT)
        out=resolve_context(p,p,IDENTITY)
        self.assertEqual(out['incident_location_proposal']['regency_city'],'Kota Bandung')
        self.assertFalse(out['jurisdiction_verified'])
        self.assertFalse(out['publication_authorized'])

    def test_location_disagreement(self):
        p=clean_context({'locations':[LOC]},TEXT)
        v=clean_context({'locations':[{**LOC,'role':'PUBLISHER'}]},TEXT)
        out=resolve_context(p,v,IDENTITY)
        self.assertIsNone(out['incident_location_proposal'])
        self.assertTrue(out['location_disagreement'])

    def test_unsupported_quote(self):
        p=clean_context({'locations':[{**LOC,'quote':'fabricated Kota Bandung'}]},TEXT)
        self.assertEqual(p['rejected'],1)
        self.assertEqual(p['locations'],[])

    def test_date_no_publication_fallback(self):
        self.assertEqual(source_date('25 November 2026','pada 25 November 2026'),'2026-11-25')
        self.assertIsNone(source_date('kemarin','kejadian kemarin'))
        self.assertIsNone(source_date('2026-02-30','2026-02-30'))

    def test_activity_not_derived_from_channel(self):
        t='Example visited a public gathering.'
        a={'mention':'Example','quote':t,'activity_type':'PUBLIC_APPEARANCE','activity_quote':'visited a public gathering'}
        p=clean_context({'activities':[a]},t)
        identity={'candidates':[{'candidate_id':'candidate:1','references':[{'mention':'Example','source':'CHANNEL'}],
            'relationships':[{'type':'REGISTERED_CHANNEL','status':'ACCOUNT_LINK_ONLY_NOT_PERSONAL_AUTHORSHIP'}]}]}
        out=resolve_context(p,p,identity)
        self.assertIsNone(out['activities'][0]['candidate_id'])

    def test_activity_requires_agreed_participation(self):
        t='Example visited a public gathering.'
        a={'mention':'Example','quote':t,'activity_type':'PUBLIC_APPEARANCE','activity_quote':'visited a public gathering'}
        p=clean_context({'activities':[a]},t)
        identity={'candidates':[{'candidate_id':'candidate:1','references':[{'mention':'Example','source':'PRIMARY'}],
            'relationships':[{'type':'ACTIVITY_PARTICIPANT','status':'AI_AGREEMENT_UNVERIFIED'}]}]}
        out=resolve_context(p,p,identity)
        self.assertEqual(out['activities'][0]['candidate_id'],'candidate:1')
        self.assertEqual(out['activities'][0]['status'],'AI_AGREEMENT_UNVERIFIED')
        self.assertFalse(out['activities'][0]['verified'])

    def test_core_context_verification(self):
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            return {'categories':[OPERATIONS],'screening':POTENTIAL,'risk':'LOW','fields':{},
                    'evidence_quote':'dugaan pelanggaran','locations':[LOC,PUB]}
        out=assess(Evidence('example',TEXT,'CANDIDATE_TRACKING'),model='fixture',provider=provider,sample_percent=0)
        self.assertEqual(len(calls),2)
        self.assertEqual(out['incident_context']['incident_location_proposal']['regency_city'],'Kota Bandung')
        self.assertTrue(out['requires_human_review'])

    def test_correlation_requires_distinct_sources_and_specific_context(self):
        a={'source_id':'1','source_digest':'a','scope_id':'scope1','screening':POTENTIAL,'verification_status':'COMPLETE',
           'fields':{'violation_type':{'value':'reported money politics'}},
           'incident_context':{'incident_location_proposal':{'regency_city_code':'32.73'},
              'incident_date_proposal':{'value':'2026-11-25'},'event_anchor_proposal':{'value':'laporan bernomor 1234'}}}
        b=copy.deepcopy(a);b.update(source_id='2',source_digest='b')
        self.assertEqual(propose_link(a,b)['status'],'POSSIBLE_SAME_INCIDENT')
        self.assertFalse(propose_link(a,b)['automatic_merge'])
        self.assertEqual(propose_link(a,{**b,'scope_id':'scope2'})['status'],'SCOPE_MISMATCH')
        self.assertEqual(propose_link(a,{**b,'source_digest':'a'})['status'],'DUPLICATE_CONTENT_PROPOSAL')
        b['incident_context']['event_anchor_proposal']=None
        self.assertEqual(propose_link(a,b)['status'],'INSUFFICIENT_EVIDENCE')


    def test_current_projection_pairwise_and_activity_observations(self):
        from app.incident_correlation_v13 import preview_current_links
        a={'source_id':'1','source_digest':'a','screening':POTENTIAL,'verification_status':'COMPLETE',
           'fields':{'violation_type':{'value':'reported money politics'}},
           'incident_context':{'incident_location_proposal':{'regency_city_code':'32.73'},
             'incident_date_proposal':{'value':'2026-11-25'},'event_anchor_proposal':{'value':'laporan bernomor 1234'},
             'activities':[{'candidate_id':'candidate:1','activity_type':'MEETING','activity_quote':'attended public meeting','quote':'Example attended public meeting','status':'AI_AGREEMENT_UNVERIFIED'}]}}
        b=copy.deepcopy(a);b.update(source_id='2',source_digest='b')
        c=copy.deepcopy(a);c.update(source_id='3',source_digest='a')
        def projection(x):
            return {'contract':'BAWASLU_DEV1_ADVISORY_PROJECTION_V1','available':True,'publication_authorized':False,
                    'scope_id':'fixture-scope','run_id':'run-'+x['source_id'],'revision':1,'assessment':x}
        result=preview_current_links([projection(a),projection(b),projection(c)])
        self.assertEqual(result['pair_count'],3)
        self.assertEqual(len(result['links']),3)
        self.assertEqual(sum(x['status']=='DUPLICATE_CONTENT_PROPOSAL' for x in result['links']),1)
        self.assertFalse(result['automatic_merge'])
        self.assertTrue(all(not x['independent_corroboration_established'] for x in result['links']))
        activity=result['activity_observations'][0]
        self.assertEqual(len(activity['observations']),3)
        self.assertFalse(activity['same_event_confirmed'])
        with self.assertRaises(PermissionError):preview_current_links([projection(a),{**projection(b),'scope_id':'other'}])
        with self.assertRaises(ValueError):preview_current_links([projection(a),projection(a)])

    def test_date_and_anchor_disagreement_is_reviewed(self):
        t=TEXT+' Laporan bernomor 1234. Kejadian lain pada 2026-11-26.'
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            date='2026-11-25' if len(calls)==1 else '2026-11-26'
            return {'categories':[OPERATIONS],'screening':POTENTIAL,'risk':'LOW','fields':{},
                    'evidence_quote':'dugaan pelanggaran','locations':[LOC],
                    'incident_date':{'value':date,'quote':t}}
        out=assess(Evidence('date-conflict',t,'KEYWORD_SEARCH'),model='fixture',provider=provider,sample_percent=0)
        self.assertIsNone(out['incident_context']['incident_date_proposal'])
        self.assertIn('incident_date_context',out['differences'])
        self.assertIn('INCIDENT_CONTEXT_REVIEW',out['review_reasons'])


    def test_activity_timeline_preserves_date_role_and_candidate_boundaries(self):
        from app.incident_correlation_v13 import activity_publication_timeline
        quote='Example attended a public meeting in Kota Bandung.'
        place={'province_code':'32','province':'Jawa Barat','regency_city_code':'32.73','regency_city':'Kota Bandung'}
        activity={'candidate_id':'candidate:1','activity_type':'MEETING','activity_quote':'attended a public meeting',
                  'quote':quote,'status':'AI_AGREEMENT_UNVERIFIED'}
        location={'role':'ACTIVITY','status':'AI_AGREEMENT_UNVERIFIED','resolution':'MATCHED','options':[place],
                  'source_quotes':[{'assessor':x,'quote':quote} for x in ('PRIMARY','VERIFIER')]}
        def project(sid,day,activities,locations):
            return {'contract':'BAWASLU_DEV1_ADVISORY_PROJECTION_V1','available':True,'publication_authorized':False,
                    'scope_id':'fixture','run_id':'run-'+sid,'revision':1,'published_at':day,
                    'assessment':{'source_id':sid,'verification_status':'COMPLETE','incident_context':{
                        'activities':activities,'locations':locations,'incident_date_proposal':{'value':'2026-11-01'},
                        'incident_location_proposal':place}}}
        one=project('1','2026-11-20T09:00:00Z',[activity],[location])
        two=project('2','2026-11-21',[activity,{**activity,'candidate_id':'candidate:2'}],[{**location,'role':'PUBLISHER'}])
        three=project('3','invalid',[activity,{**activity,'status':'UNRESOLVED_OR_DISPUTED'}],[{**location,'source_quotes':[{'assessor':'PRIMARY','quote':quote},{'assessor':'VERIFIER','quote':'another sentence'}]}])
        out=activity_publication_timeline([one,two,three],candidate_id='candidate:1')
        self.assertEqual([x['source_id'] for x in out['entries']],['2','1','3'])
        self.assertIsNone(out['entries'][0]['reported_location_context'])
        self.assertEqual(out['entries'][1]['reported_location_context'],place)
        self.assertIsNone(out['entries'][2]['reported_location_context'])
        self.assertTrue(all(x['activity_date'] is None for x in out['entries']))
        self.assertEqual(out['undated_observations'],1)
        self.assertEqual(out['unresolved_candidate_observations'],1)
        self.assertFalse(out['complete_activity_coverage'])
        self.assertFalse(out['paid_provider_called'])
        with self.assertRaises(PermissionError):
            activity_publication_timeline([one,{**two,'scope_id':'other'}],candidate_id='candidate:1')


    def test_same_public_source_variants_are_not_incident_corroboration(self):
        from app.incident_correlation_v13 import preview_current_links
        from app.collection_identity_v13 import source_keys
        a={'source_id':'1','source_digest':'a','screening':POTENTIAL,'verification_status':'COMPLETE',
           'fields':{'violation_type':{'value':'reported money politics'}},
           'incident_context':{'incident_location_proposal':{'regency_city_code':'32.73'},
             'incident_date_proposal':{'value':'2026-11-25'},'event_anchor_proposal':{'value':'laporan bernomor 1234'}}}
        b=copy.deepcopy(a);b.update(source_id='2',source_digest='b')
        c=copy.deepcopy(a);c.update(source_id='3',source_digest='c')
        c['incident_context']['incident_date_proposal']=None
        def p(x,provider,rid,url):
            return {'contract':'BAWASLU_DEV1_ADVISORY_PROJECTION_V1','available':True,'publication_authorized':False,
                    'scope_id':'fixture','run_id':'run-'+x['source_id'],'revision':1,'assessment':x,
                    'capture_identity_keys':source_keys(provider,'instagram','post',rid,url)}
        one=p(a,'SOCIALCRAWL','1','https://instagram.com/p/same')
        two=p(b,'SOCIALCRAWL_PRISM','2','https://instagram.com/p/same')
        three=p(c,'SOCIALCRAWL','3','https://instagram.com/p/other')
        result=preview_current_links([one,two,three])
        self.assertEqual(result['pair_count'],3)
        self.assertEqual(result['pair_outcomes'],{'DUPLICATE_CONTENT_PROPOSAL':1,'INSUFFICIENT_EVIDENCE':2})
        self.assertEqual(result['non_link_reasons'],{'MATCHING_EXPLICIT_INCIDENT_DATE_REQUIRED':2})
        self.assertEqual(result['links'][0]['reasons'],['SAME_CAPTURED_SOURCE_IDENTITY'])
        self.assertFalse(result['links'][0]['independent_corroboration_established'])
        three=p({**a,'source_id':'3','source_digest':'c'},'SOCIALCRAWL','3','https://instagram.com/p/other')
        distinct=preview_current_links([one,three])
        self.assertEqual(distinct['links'][0]['status'],'POSSIBLE_SAME_INCIDENT')
        self.assertFalse(distinct['links'][0]['independent_corroboration_established'])
