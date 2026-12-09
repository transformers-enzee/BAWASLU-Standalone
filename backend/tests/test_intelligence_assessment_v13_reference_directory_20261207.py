import unittest
from app.assessment_reference_readonly_20261207 import reference_review
ADMIN={"status":"Active","permissions":{"view_intelligence":True,"administration":True}}

class ReferenceDirectoryTests(unittest.TestCase):
    def test_all_geographic_records_and_hierarchy(self):
        result=reference_review(ADMIN,{"section":"R02"})
        rows=result["directory"]["provinces"]
        self.assertEqual(len(rows),38)
        self.assertEqual(sum(r["regency_city_count"] for r in rows),514)
        self.assertNotIn("regencies_cities",result["directory"])
        all_codes=set()
        for p in rows:
            detail=reference_review(ADMIN,{"section":"R02","province_code":p["code"]})
            children=detail["directory"]["regencies_cities"]
            self.assertEqual(len(children),p["regency_city_count"])
            self.assertTrue(all(c["province_code"]==p["code"] for c in children))
            self.assertTrue(all(c["code"] not in all_codes for c in children))
            all_codes.update(c["code"] for c in children)
            self.assertEqual(detail["digest"],result["digest"])
        self.assertEqual(len(all_codes),514)
    def test_invalid_province_and_access(self):
        for d in ({"section":"R02","province_code":"bad"},{"section":"R03","province_code":"11"}):
            with self.assertRaises(ValueError):reference_review(ADMIN,d)
        with self.assertRaises(PermissionError):
            reference_review({"status":"Active","permissions":{}},{"section":"R02"})
    def test_candidate_coverage_is_not_person_list(self):
        result=reference_review(ADMIN,{"section":"R01"})
        self.assertEqual(result["readiness"]["draft_records"],0)
        self.assertNotIn("records",result)
        self.assertFalse(result["active"])
