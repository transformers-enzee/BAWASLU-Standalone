import os
import unittest
from unittest.mock import patch
from app.assessment_public_document_quota_20261207 import PAIR_DAILY,PAIR_TOTAL,PHASE2_TOTAL,pair_limits,phase2_limits

class FictionalQuota(unittest.TestCase):
    def test_defaults_and_configured_bounds(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(pair_limits(),{"valid":True,"daily":1,"total":2})
            self.assertEqual(phase2_limits(),{"valid":True,"total":1})
        with patch.dict(os.environ,{PAIR_DAILY:"10",PAIR_TOTAL:"50",PHASE2_TOTAL:"50"}):
            self.assertEqual(pair_limits(),{"valid":True,"daily":10,"total":50})
            self.assertEqual(phase2_limits(),{"valid":True,"total":50})
    def test_invalid_values_fail_closed(self):
        for bad in ("","-1","1.5","unlimited","1000"," 2","11"):
            with patch.dict(os.environ,{PAIR_DAILY:bad,PAIR_TOTAL:"50"}):
                self.assertEqual(pair_limits(),{"valid":False,"daily":0,"total":0})
        for bad in ("51","-1","unlimited",""):
            with patch.dict(os.environ,{PHASE2_TOTAL:bad}):
                self.assertEqual(phase2_limits(),{"valid":False,"total":0})
        with patch.dict(os.environ,{PAIR_DAILY:"0",PAIR_TOTAL:"0",PHASE2_TOTAL:"0"}):
            self.assertEqual(pair_limits(),{"valid":True,"daily":0,"total":0})
            self.assertEqual(phase2_limits(),{"valid":True,"total":0})
