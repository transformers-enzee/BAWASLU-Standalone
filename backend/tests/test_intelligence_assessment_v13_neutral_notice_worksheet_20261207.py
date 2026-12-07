import csv
import io
import unittest
from app.assessment_neutral_notice_review_20261207 import review_pack
from app.assessment_neutral_notice_worksheet_20261207 import COLUMNS,compare_worksheet

class NeutralWorksheetTests(unittest.TestCase):
    def rows(self):
        p=review_pack()
        return [dict(dataset_version=p["version"],dataset_digest=p["digest"],id=c["id"],field=c["field"],text=c["text"],
            source_digest=c["source_digest"],reviewer_decision="FACT_PRESENT" if c["expected"] is not None else "NOT_ESTABLISHED",
            reviewer_value=c["expected"] or "",reviewer_quote=c["quote"] or "",reviewer_comment="") for c in p["cases"]]
    def render(self,rows):
        s=io.StringIO();w=csv.DictWriter(s,fieldnames=COLUMNS);w.writeheader();w.writerows(rows)
        return s.getvalue()
    def test_comparison_is_not_approval(self):
        rows=self.rows()
        rows[0].update(reviewer_value="2025-01-04",reviewer_quote="4 Januari 2025")
        rows[2].update(reviewer_decision="NEEDS_REVIEW")
        out=compare_worksheet(self.render(rows))
        self.assertEqual(out["counts"],{"AGREES":10,"DIFFERENT":1,"UNRESOLVED":1})
        self.assertFalse(out["independence_verified"])
        self.assertFalse(out["execution_allowed"])
        self.assertEqual(out["actual_provider_requests"],0)
    def test_fail_closed(self):
        for key,value in (("source_digest","changed"),("text","changed"),("reviewer_quote","invented"),("reviewer_decision","")):
            rows=self.rows();rows[0][key]=value
            with self.assertRaises(ValueError):compare_worksheet(self.render(rows))
        rows=self.rows()
        with self.assertRaises(ValueError):compare_worksheet(self.render(rows[:-1]))
        with self.assertRaises(ValueError):compare_worksheet(self.render(rows+[rows[0]]))
