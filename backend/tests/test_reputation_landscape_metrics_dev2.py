from datetime import date
import unittest

from app.command_centre_bawaslu import add_feedback, empty_landscape, reported_engagement


class ReputationLandscapeMetricsTests(unittest.TestCase):
    def test_provider_values(self):
        self.assertIsNone(reported_engagement("{}"))
        self.assertIsNone(reported_engagement('{"views":100}'))
        self.assertEqual(reported_engagement('{"engagement_total":0,"likes":10}'),0)
        self.assertEqual(reported_engagement('{"likes":2,"comments":3,"shares":4}'),9)

    def test_scoped_metrics_and_publication_buckets(self):
        landscape = empty_landscape(date(2026,12,1),date(2026,12,7))
        def feedback(topic, engagement, day, sentiment="NEUTRAL"):
            return {"subjects":{topic:["unspecified"]},"offices":[],"province_codes":[],
                    "reviewed":False,"sentiment":sentiment,"engagement":engagement,
                    "publication_date":day}
        for row in [feedback("integrity",20,"2026-12-02","NEGATIVE"),
                    feedback("integrity",0,"2026-12-02"),
                    feedback("integrity",None,"2026-12-03"),
                    feedback("complaints",4,None),
                    feedback("complaints",8,"invalid")]:
            add_feedback(landscape,row)
        totals=landscape["totals"]
        self.assertEqual((totals["records"],totals["engagement"],totals["engagement_known"],totals["dated_records"]),(5,32,4,3))
        self.assertEqual(landscape["period"],{"from":"2026-12-01","to":"2026-12-07"})
        self.assertEqual(landscape["topics"]["integrity"]["engagement"],20)
        self.assertEqual(landscape["topics"]["integrity"]["engagement_known"],2)
        self.assertNotIn("complaints",landscape["activity"])
        daily=landscape["activity"]["integrity"]
        self.assertEqual((daily["2026-12-02"]["records"],daily["2026-12-02"]["engagement_known"]),(2,2))
        self.assertEqual(daily["2026-12-03"]["engagement_known"],0)
        self.assertEqual(daily["2026-12-02"]["engagement_by_sentiment"],
                         {"POSITIVE":0,"NEUTRAL":0,"NEGATIVE":20,"UNCLASSIFIED":0})
        self.assertEqual(daily["2026-12-02"]["sentiments"],
                         {"POSITIVE":0,"NEUTRAL":1,"NEGATIVE":1,"UNCLASSIFIED":0})
        self.assertEqual(sum(daily["2026-12-03"]["engagement_by_sentiment"].values()),0)
        add_feedback(landscape,feedback("integrity",7,"2026-12-02","POSITIVE"))
        add_feedback(landscape,feedback("integrity",4,"2026-12-02","UNCLASSIFIED"))
        self.assertEqual(daily["2026-12-02"]["engagement_by_sentiment"],
                         {"POSITIVE":7,"NEUTRAL":0,"NEGATIVE":20,"UNCLASSIFIED":4})
        self.assertEqual(sum(daily["2026-12-02"]["engagement_by_sentiment"].values()),
                         daily["2026-12-02"]["engagement"])
        historical=empty_landscape()
        add_feedback(historical,feedback("integrity",3,"2025-11-02"))
        add_feedback(historical,feedback("complaints",9,"2026-12-01"))
        self.assertEqual(historical["period"],{"from":"2025-11-02","to":"2026-12-01"})
