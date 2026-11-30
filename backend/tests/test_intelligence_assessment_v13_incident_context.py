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
