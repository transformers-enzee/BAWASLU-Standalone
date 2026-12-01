import unittest
from app.candidate_identity_v13 import CandidateResolver, normalize_name, clean_references
from app.intelligence_assessment_v13 import Evidence, assess, OPERATIONS, POTENTIAL, NEGATIVE

A={'id':'candidate:1','name':'Example Person','aliases':['Example','Pak Example'],
   'participations':[{'verified':True,'election_year':2024,'election_type':'PEMILU',
      'position':'PRESIDENT','constituency':'NATIONAL','ballot_number':2}],
   'channels':[{'account_id':'10','platform':'instagram','handle':'example','registered':True}]}
B={'id':'candidate:2','name':'Other Person','aliases':['Other'],
   'participations':[{'verified':True,'election_year':2024,'election_type':'PILKADA',
      'position':'MAYOR','constituency':'CITY A','ballot_number':2}]}
CTX={'verified':True,'election_year':2024,'election_type':'PEMILU','position':'PRESIDENT','constituency':'NATIONAL'}

class IdentityTests(unittest.TestCase):
    def setUp(self):self.r=CandidateResolver([A,B])

    def test_normalization_dedup(self):
        self.assertEqual(normalize_name('  PAK  ＥＸＡＭＰＬＥ  Person '),'example person')
        out=self.r.resolve('Example Person met EXAMPLE and Pak Example.')
        self.assertEqual(out['canonical_candidate_ids'],['candidate:1'])
        self.assertEqual(len(out['candidates']),1)

    def test_no_candidate_valid(self):
        out=self.r.resolve('A report alleges unlawful cash distribution.',potential_violation=True)
        self.assertEqual(out['status'],'NO_CANDIDATE')
        self.assertFalse(out['requires_identity_review'])

    def test_generic_unidentified(self):
        out=self.r.resolve('Seorang calon dilaporkan membagikan uang.',potential_violation=True)
        self.assertEqual(out['status'],'UNIDENTIFIED')
        self.assertTrue(out['requires_identity_review'])

    def test_ballot_requires_verified_context(self):
        t='Paslon nomor 02 menghadiri pertemuan.'
        for ctx in (None,{**CTX,'verified':False},{'verified':True,'election_year':2024}):
            self.assertEqual(self.r.resolve(t,election_context=ctx)['canonical_candidate_ids'],[])
        self.assertEqual(self.r.resolve(t,election_context=CTX)['canonical_candidate_ids'],['candidate:1'])
        city={**CTX,'election_type':'PILKADA','position':'MAYOR','constituency':'CITY A'}
        self.assertEqual(self.r.resolve(t,election_context=city)['canonical_candidate_ids'],['candidate:2'])

    def test_multiple_candidate_roles(self):
        t='Example alleges Other distributed cash.'
        p=[{'mention':'Example','quote':t,'relationship':'ALLEGATION_SOURCE'},
           {'mention':'Other','quote':t,'relationship':'ALLEGED_ACTOR'}]
        out=self.r.resolve(t,p,p,potential_violation=True)
        self.assertEqual(out['canonical_candidate_ids'],['candidate:1','candidate:2'])
        by_id={x['candidate_id']:x for x in out['candidates']}
        self.assertIn({'type':'ALLEGED_ACTOR','status':'AI_AGREEMENT_UNVERIFIED'},by_id['candidate:2']['relationships'])
        self.assertFalse(out['publication_authorized'])

    def test_attribution_disagreement(self):
        t='Example attended an event.'
        p=[{'mention':'Example','quote':t,'relationship':'ALLEGED_ACTOR'}]
        v=[{'mention':'Example','quote':t,'relationship':'ACTIVITY_PARTICIPANT'}]
        out=self.r.resolve(t,p,v,potential_violation=True)
        self.assertTrue(out['attribution_disagreement'])
        self.assertTrue(out['requires_identity_review'])

    def test_quote_requires_reference(self):
        refs,rejected=clean_references([{'mention':'Other','quote':'Example attended.',
                                         'relationship':'ALLEGED_ACTOR'}],'Example attended.')
        self.assertEqual(refs,[])
        self.assertEqual(rejected,1)

    def test_collision_proposal(self):
        r=CandidateResolver([A,{**B,'aliases':['Example']}])
        self.assertEqual(r.resolve('Example spoke.')['status'],'AMBIGUOUS')
        self.assertEqual(r.resolve('Example Person spoke.')['canonical_candidate_ids'],['candidate:1'])
        self.assertEqual(r.duplicate_proposals()[0]['candidate_ids'],['candidate:1','candidate:2'])

    def test_fuzzy_proposal_only(self):
        t='Exampel Person spoke.'
        out=self.r.resolve(t,[{'mention':'Exampel Person','quote':t,'relationship':'MENTIONED'}])
        self.assertEqual(out['status'],'INFERRED')
        self.assertEqual(out['canonical_candidate_ids'],[])

    def test_unknown_no_create(self):
        t='Unknown Name spoke.'
        self.assertEqual(self.r.resolve(t,[{'mention':'Unknown Name','quote':t,'relationship':'MENTIONED'}])['status'],'UNREGISTERED')
        self.assertEqual(len(self.r.rows),2)

    def test_channel_requires_link(self):
        c={'account_id':'10','platform':'instagram','handle':'EXAMPLE','evidence_link_verified':True}
        out=self.r.resolve('Hari ini berkunjung ke desa.',channel=c)
        self.assertEqual(out['canonical_candidate_ids'],['candidate:1'])
        self.assertEqual(out['candidates'][0]['relationships'][0]['type'],'REGISTERED_CHANNEL')
        self.assertEqual(self.r.resolve('Hari ini berkunjung.',channel={**c,'account_id':'11'})['canonical_candidate_ids'],[])
        self.assertEqual(self.r.resolve('Hari ini berkunjung.',channel={**c,'evidence_link_verified':False})['canonical_candidate_ids'],[])

    def test_no_substring(self):
        self.assertEqual(self.r.resolve('Examples are useful.')['canonical_candidate_ids'],[])
        self.assertEqual(self.r.resolve('No matching reference.',not_applicable=True)['status'],'NOT_APPLICABLE')

    def test_independent_attribution(self):
        t='Example attended an event.';calls=[]
        def provider(model,messages):
            calls.append(messages)
            role='ACTIVITY_PARTICIPANT' if len(calls)==1 else 'MENTIONED'
            return {'categories':[OPERATIONS],'screening':NEGATIVE,'risk':'LOW','fields':{},
                    'candidate_references':[{'mention':'Example','quote':t,'relationship':role}]}
        result=assess(Evidence('1',t,'KEYWORD_SEARCH'),model='fixture',provider=provider,
                      sample_percent=0,candidate_resolver=self.r)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][1],calls[1][1])
        self.assertTrue(result['candidate_identity']['attribution_disagreement'])
        self.assertFalse(result['publication_authorized'])

    def test_potential_without_candidate(self):
        t='Source alleges cash distribution during election.'
        def provider(model,messages):
            return {'categories':[OPERATIONS],'screening':POTENTIAL,'risk':'LOW','fields':{},
                    'evidence_quote':'alleges cash distribution','candidate_references':[]}
        result=assess(Evidence('2',t,'KEYWORD_SEARCH'),model='fixture',provider=provider,
                      sample_percent=0,candidate_resolver=self.r)
        self.assertEqual(result['screening'],POTENTIAL)
        self.assertEqual(result['candidate_identity']['status'],'NO_CANDIDATE')
        self.assertTrue(result['requires_human_review'])

    def test_literal_watchlist_guard_retains_normalized_discovery_without_identity(self):
        r=CandidateResolver([{'id':'candidate:1','name':'Example Person','aliases':['Pak Wowo']}],require_literal_alias=True)
        text='Wowo attended a meeting.'
        out=r.resolve(text,potential_violation=True)
        self.assertEqual(out['canonical_candidate_ids'],[])
        self.assertEqual(out['status'],'INFERRED')
        self.assertEqual(out['candidates'][0]['possible_candidate_ids'],['candidate:1'])
        self.assertTrue(out['requires_identity_review'])
        refs=[{'mention':'Wowo','quote':text,'relationship':'MENTIONED'}]
        self.assertEqual(r.resolve(text,refs,refs)['canonical_candidate_ids'],[])
        self.assertEqual(r.resolve('Pak Wowo attended.')['canonical_candidate_ids'],['candidate:1'])
        self.assertEqual(r.resolve('Example Person attended.')['canonical_candidate_ids'],['candidate:1'])
        self.assertEqual(r.resolve('Wowowowo attended.')['canonical_candidate_ids'],[])
