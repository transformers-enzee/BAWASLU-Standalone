import unittest
from app.intelligence_assessment_v13 import Evidence,assess,OPERATIONS,NEGATIVE
from app.candidate_identity_v13 import CandidateResolver
from app.candidate_alias_review_v13 import clean_alias_proposals,review_alias_proposals

class AliasReviewTests(unittest.TestCase):
    def setUp(self):
        self.r=CandidateResolver([{'id':'candidate:1','name':'Example Person','aliases':['Pak Wowo']},
                                  {'id':'candidate:2','name':'Other Person','aliases':['Other Nick']}],
                                 require_literal_alias=True)
        self.scope={'kind':'WATCHLIST','name':'Example Person','aliases':['Pak Wowo']}
        self.body='Example Person dikenal sebagai Wowo.'
        self.item={'canonical_name':'Example Person','alias':'Wowo','quote':self.body}
    def test_existing_assessment_returns_review_only_without_extra_call(self):
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            return {'categories':[OPERATIONS],'screening':NEGATIVE,'risk':'LOW','fields':{},
                    'relevance':{'label':'RELEVANT','quote':self.body,'reason':'Explicit reported alias'},
                    'alias_proposals':[self.item]}
        result=assess(Evidence('1',self.body,'CANDIDATE_TRACKING',monitoring_context=self.scope),
                      model='fixture',provider=provider,sample_percent=0,candidate_resolver=self.r)
        self.assertEqual(len(calls),2) # Existing explicit candidate reference verification.
        items=result['alias_review_proposals']
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['status'],'PENDING_OFFICER_REVIEW')
        self.assertEqual(items[0]['candidate_id'],'candidate:1')
        self.assertTrue(items[0]['assessor_agreement'])
        self.assertFalse(items[0]['automatic_registration'])
        self.assertFalse(items[0]['publication_authorized'])
        self.assertEqual(self.r.rows['candidate:1']['aliases'],['Pak Wowo'])
    def test_reject_unsupported_and_cooccurring_aliases(self):
        for quote in ['Example Person met Wowo.','Example Person dan Wowo hadir.']:
            self.assertEqual(clean_alias_proposals([{**self.item,'quote':quote}],quote),[])
        self.assertEqual(clean_alias_proposals([self.item],'Different source text.'),[])
        self.assertEqual(clean_alias_proposals([{'canonical_name':'Example Person','alias':'presiden',
                         'quote':'Example Person alias presiden.'}],'Example Person alias presiden.'),[])
    def test_collision_existing_and_wrong_scope(self):
        def project(items,scope=self.scope,error=False):
            return review_alias_proposals(items,None,scope=scope,resolver=self.r,
                    source_id='1',source_digest='fixture',error=error)
        for alias in ['Pak Wowo','Other Nick']:
            text='Example Person alias '+alias+'.'
            items=clean_alias_proposals([{'canonical_name':'Example Person','alias':alias,'quote':text}],text)
            self.assertEqual(project(items),[])
        items=clean_alias_proposals([self.item],self.body)
        self.assertEqual(project(items,scope={'kind':'PROJECT','name':'Example Person'}),[])
        self.assertEqual(project(items,error=True),[])
        self.assertFalse(project(items)[0]['assessor_agreement'])
