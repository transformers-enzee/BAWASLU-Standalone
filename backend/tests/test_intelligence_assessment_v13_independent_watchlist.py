import unittest
from types import SimpleNamespace
from app.watchlist_independent_contract import approved_names,name_match,relation,source_key,preview_key,collection_association

class IndependentTests(unittest.TestCase):
    def row(self,**kw):
        return SimpleNamespace(**{'id':1,'platform':'instagram','observed_handle':'@example','text_content':'A public update',
             'content_type':'post','canonical_url':'https://instagram.com/p/example/','provider':'SOCIALCRAWL',
             'provider_result_id':'12',**kw})
    def test_approved_aliases_and_whole_words(self):
        names=approved_names('Example Person',['example person','EXAMPLE','candidate'])
        self.assertEqual(names,['Example Person','EXAMPLE'])
        self.assertTrue(name_match('Media mentions Example Person.',names))
        self.assertFalse(name_match('Examples are useful.',names))
    def test_own_post_without_name(self):
        self.assertEqual(relation(self.row(),{('instagram','example')},['Example Person']),'OWN_POST')
    def test_related_not_owner(self):
        self.assertEqual(relation(self.row(observed_handle='news',text_content='Example Person spoke.'),
                                  {('instagram','example')},['Example Person']),'THIRD_PARTY_MENTION')
        self.assertIsNone(relation(self.row(content_type='comment'),{('instagram','example')},['Example Person']))
    def test_no_text_only_dedup_or_parent_comment_collision(self):
        a=self.row();b=self.row(id=2,canonical_url='https://instagram.com/p/other/',provider_result_id='13')
        self.assertNotEqual(source_key(a),source_key(b))
        self.assertEqual(source_key(a),source_key(self.row(id=3)))
        self.assertNotEqual(source_key(self.row(content_type='comment')),source_key(self.row(content_type='comment',provider_result_id='13')))
    def test_preview_and_association(self):
        self.assertNotEqual(preview_key('1',{'query':'A'}),preview_key('2',{'query':'A'}))
        self.assertEqual(collection_association('1',[2,'2',3])['source_ids'],['2','3'])
        self.assertFalse(collection_association('1',[2])['publication_authorized'])

    def test_literal_approved_variants_remain_distinct(self):
        self.assertEqual(approved_names('Example Person',['Pak Wowo','Wowo','wowo']),
                         ['Example Person','Pak Wowo','Wowo'])
