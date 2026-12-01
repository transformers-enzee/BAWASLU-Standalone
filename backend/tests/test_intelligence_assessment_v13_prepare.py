import unittest
from app.assessment_prepare_v13 import prepare_review
from app.assessment_dimensions_v13 import validate_dataset

class BenchmarkPreparationTests(unittest.TestCase):
    def test_same_incident_same_partition_and_no_auto_labels(self):
        rows=prepare_review([{'source_id':'a','group_id':'g','text':'First excerpt'},
            {'source_id':'b','group_id':'g','text':'Second excerpt'}])
        self.assertEqual(rows[0]['split'],rows[1]['split'])
        self.assertEqual(rows[0]['label_status'],'PENDING_HUMAN_REVIEW')
        self.assertIsNone(rows[0]['expected']['candidate_ids'])
        with self.assertRaises(ValueError):validate_dataset(rows)
    def test_duplicate_excerpt_is_not_counted_twice(self):
        a={'source_id':'a','group_id':'g','text':'Same excerpt'}
        self.assertEqual(len(prepare_review([a,{**a,'source_id':'b'}])),1)
        with self.assertRaises(ValueError):prepare_review([a,{**a,'source_id':'b','group_id':'other'}])
    def test_invalid_inputs(self):
        a={'source_id':'a','group_id':'g','text':'Source'}
        with self.assertRaises(ValueError):prepare_review([a,a])
        with self.assertRaises(ValueError):prepare_review([a],holdout_percent=100)
        with self.assertRaises(ValueError):prepare_review([{**a,'text':'x'*5001}])
