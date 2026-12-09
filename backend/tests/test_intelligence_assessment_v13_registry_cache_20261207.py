import unittest
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import create_engine
from app.assessment_registry_snapshot_20261207 import (
    build_review_snapshot, snapshot_table, save_review_snapshot,
    canonical_json, SNAPSHOT_VERSION,
)
from app.assessment_registry_cache_20261207 import (
    DraftRegistryCache, read_bundled_review, read_pinned_review,
)
from app.assessment_registry_projection_20261207 import compact_review, detailed_review

class DraftRegistryCacheTests(unittest.TestCase):
    def test_local_cache_expiry_and_isolation(self):
        now=[0.0]
        cache=DraftRegistryCache(ttl_seconds=5,clock=lambda:now[0])
        first=read_bundled_review(cache)
        first["active"]=True
        self.assertFalse(read_bundled_review(cache)["active"])
        self.assertEqual(cache.statistics()["hits"],1)
        self.assertGreater(cache.statistics()["estimated_payload_bytes_avoided"],0)
        now[0]=5
        read_bundled_review(cache)
        self.assertEqual(cache.statistics()["loader_attempts"],2)
        cache.invalidate()
        self.assertEqual(cache.statistics()["cached_payload_bytes"],0)
        read_bundled_review(cache)
        self.assertEqual(cache.statistics()["loader_attempts"],3)

    def test_database_read_reuse(self):
        engine=create_engine("sqlite:///:memory:")
        table=snapshot_table()
        table.metadata.create_all(engine)
        cache=DraftRegistryCache()
        version,digest=cache.identity
        with engine.begin() as conn:
            self.assertEqual(save_review_snapshot(conn,table),digest)
            for _ in range(10):
                self.assertFalse(read_pinned_review(cache,connection=conn,table=table,version=version,digest=digest)["active"])
        stats=cache.statistics()
        self.assertEqual(stats["loader_attempts"],1)
        self.assertEqual(stats["hits"],9)
        engine.dispose()

    def test_concurrent_cold_reads(self):
        cache=DraftRegistryCache()
        v,d=cache.identity
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:cache.read(version=v,digest=d,loader=build_review_snapshot),range(16)))
        self.assertTrue(all(x["version"]==v for x in results))
        self.assertEqual(cache.statistics()["loader_attempts"],1)
        self.assertEqual(cache.statistics()["hits"],15)

    def test_wrong_version_digest_and_failure_not_cached(self):
        cache=DraftRegistryCache()
        v,d=cache.identity
        with self.assertRaises(ValueError):
            cache.read(version="unknown",digest=d,loader=build_review_snapshot)
        with self.assertRaises(ValueError):
            cache.read(version=v,digest="0"*64,loader=build_review_snapshot)
        with self.assertRaises(LookupError):
            cache.read(version=v,digest=d,loader=lambda:None)
        def modified():
            obj=build_review_snapshot()
            obj["geographic_inventory"]["province_count"]=99
            return obj
        with self.assertRaises(ValueError):
            cache.read(version=v,digest=d,loader=modified)
        self.assertEqual(cache.statistics()["cached_payload_bytes"],0)
        read_bundled_review(cache)
        self.assertEqual(cache.statistics()["loader_attempts"],3)
        self.assertEqual(cache.statistics()["loader_errors"],2)

    def test_compact_and_targeted_projection(self):
        snapshot=read_bundled_review(DraftRegistryCache())
        compact=compact_review(snapshot)
        detail=detailed_review(snapshot,["V08","V17"])
        self.assertEqual(len(compact["relevance"]),12)
        self.assertEqual(len(compact["violations"]),25)
        self.assertTrue(all("detailed_criteria" not in x for x in compact["violations"]))
        self.assertEqual([x["id"] for x in detail["records"]],["V08","V17"])
        self.assertLess(len(canonical_json(compact).encode()),len(canonical_json(snapshot).encode()))
        self.assertFalse(detail["active"])
        detail["records"][0]["name_id"]="changed"
        self.assertEqual(detailed_review(snapshot,["V08"])["records"][0]["name_id"],"Politik Uang")
        for ids in ([],["V08","V08"],["V00"]):
            with self.assertRaises(ValueError):
                detailed_review(snapshot,ids)
