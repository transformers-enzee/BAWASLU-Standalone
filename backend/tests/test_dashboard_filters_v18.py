"""Dashboard filtering remains a scoped, provider-free read-only operation."""
import unittest
from app.dashboard_filters_v18 import parse_filters,matches_source,source_provinces,reported_engagement

class DashboardFiltersV18Tests(unittest.TestCase):
 def test_multi_select_platform_and_sentiment(self):
  filters=parse_filters({'platforms':['x','instagram'],'sentiments':['negative']})
  def match(platform,tone):
   return matches_source(filters,platform=platform,author='source',handle='src',text='abc',
      geography='{}',sentiment=tone,engagement='{}')
  self.assertTrue(match('twitter-ai-search','Negative'))
  self.assertTrue(match('instagram','Negative'))
  self.assertFalse(match('youtube','Negative'))
  self.assertFalse(match('instagram','Positive'))

 def test_region_mentions_are_not_assumed_to_be_incident_jurisdiction(self):
  filters=parse_filters({'province':'Jawa Barat'})
  self.assertTrue(matches_source(filters,platform='tiktok',author='a',handle='',
   text='Berita dari Jabar',geography='{}',sentiment='Pending assessment',engagement='{}'))
  self.assertFalse(matches_source(filters,platform='tiktok',author='a',handle='',
   text='Berita dari Bali',geography='{}',sentiment='Pending assessment',engagement='{}'))
  self.assertEqual(source_provinces('Di DKI Jakarta dan Jabar','{}'),{'DKI Jakarta','Jawa Barat'})

 def test_missing_engagement_is_not_zero(self):
  filters=parse_filters({'engagement_min':0})
  self.assertFalse(matches_source(filters,platform='instagram',author='a',handle='',
      text='',geography='{}',sentiment='Neutral',engagement='{}'))
  self.assertTrue(matches_source(filters,platform='instagram',author='a',handle='',
      text='',geography='{}',sentiment='Neutral',engagement='{"likes":0}'))
  self.assertEqual(reported_engagement('{"likes":10,"comments":3}'),13)

 def test_invalid_inputs_blocked(self):
  for data in ({'platforms':'instagram'},{'classifications':['invented']},
               {'engagement_min':-1},{'engagement_min':30,'engagement_max':10},
               {'province':'Fictional'}):
   with self.assertRaises(ValueError):parse_filters(data)
