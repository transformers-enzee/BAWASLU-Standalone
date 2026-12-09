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

    def test_count_only_relation_and_dedup_preserves_separate_roles(self):
        from app.watchlist_independent import count_grouped_sources
        row=lambda id,**kw:self.row(id=id,**kw)
        rows=[
            row(1,observed_handle='@example'),
            row(2,observed_handle='@example'),  # repeated original source
            row(3,observed_handle='@news',text_content='Example Person spoke.',canonical_url='https://site.test/a'),
            row(4,observed_handle='@news',text_content='Example Person spoke.',canonical_url='https://site.test/a'),
            row(5,observed_handle='@news',text_content='No words',canonical_url='https://site.test/b'),
            row(6,observed_handle='@news',text_content='Irrelevant text',canonical_url='https://site.test/c')
        ]
        counts=count_grouped_sources(rows,{('instagram','example')},['Example Person'],{5:[]},lambda r:r.id!=6)
        self.assertEqual(counts,{'OWN_POST':1,'THIRD_PARTY_MENTION':2})
    def test_directory_count_contract_references_scope_and_source_group_identity(self):
        from pathlib import Path
        import app.watchlist_independent as module
        source=Path(module.__file__).read_text(encoding='utf-8')
        block=source.split('def directory_counts(',1)[1].split('def profile_feed(',1)[0]
        self.assertIn("authorized_candidate(db,p,key)",block)
        self.assertIn("scoped_source(db,p,spec['candidate'],row)",block)
        self.assertIn("role=relation(row,spec['accounts'],spec['names'])",block)
        self.assertIn("source_key(row),role",block)
        self.assertIn("'paid_provider_called':False",block)
