import unittest
from sqlalchemy import create_engine, update
from app.assessment_registry_snapshot_20261207 import (
    snapshot_table, save_review_snapshot, read_review_snapshot,
    geographic_inventory, load_historical_schedules, SNAPSHOT_VERSION
)

class ReviewSnapshotTests(unittest.TestCase):
    def test_geographic_inventory(self):
        geo=geographic_inventory()
        self.assertEqual(geo["province_count"],38)
        self.assertEqual(geo["regency_city_count"],514)
        self.assertEqual(len(geo["source_digest"]),64)
    def test_historical_schedules(self):
        rows=load_historical_schedules()["records"]
        self.assertEqual(len(rows),11)
        stages={(r["election_id"],r["id"]):r for r in rows}
        self.assertEqual(stages["PEMILU-2024","VOTING"]["start_date"],"2024-02-14")
        self.assertEqual(stages["PILKADA-2024","QUIET"]["end_date"],"2024-11-26")
    def test_save_read_and_detect_corruption(self):
        engine=create_engine("sqlite:///:memory:")
        table=snapshot_table()
        table.metadata.create_all(engine)
        with engine.begin() as conn:
            self.assertIsNone(read_review_snapshot(conn,table,SNAPSHOT_VERSION))
            first=save_review_snapshot(conn,table)
            self.assertEqual(first,save_review_snapshot(conn,table))
            result=read_review_snapshot(conn,table,SNAPSHOT_VERSION)
            self.assertFalse(result["active"])
            self.assertEqual(len(result["catalog"]["registries"]["R03"]["records"]),25)
            conn.execute(update(table).values(payload="{}"))
            with self.assertRaises(ValueError):
                read_review_snapshot(conn,table,SNAPSHOT_VERSION)
            with self.assertRaises(ValueError):
                save_review_snapshot(conn,table)
        engine.dispose()
