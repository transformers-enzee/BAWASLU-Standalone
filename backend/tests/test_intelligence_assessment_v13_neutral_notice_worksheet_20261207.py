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

    def test_report_and_cli(self):
        import json
        import tempfile
        from pathlib import Path
        from app.assessment_neutral_notice_worksheet_cli_20261207 import main
        rows=self.rows()
        rows[0].update(reviewer_value="2025-01-04",reviewer_quote="4 Januari 2025",reviewer_comment="not included in report")
        rows[2].update(reviewer_decision="NEEDS_REVIEW")
        payload=self.render(list(reversed(rows)))
        out=compare_worksheet(payload)
        self.assertEqual(out["adjudication_required_ids"],["NR01","NR03"])
        self.assertEqual(out["by_field"]["event_date"],{"AGREES":2,"DIFFERENT":1,"UNRESOLVED":1})
        self.assertEqual(out["cases"][0]["id"],"NR01")
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"review.csv"
            path.write_bytes(payload.encode("utf-8"))
            stdout=io.StringIO();stderr=io.StringIO()
            self.assertEqual(main([str(path)],stdout=stdout,stderr=stderr),0)
            self.assertEqual(json.loads(stdout.getvalue()),out)
            self.assertNotIn("not included in report",stdout.getvalue())
            self.assertEqual(stderr.getvalue(),"")
            for raw in (b"bad header",b"\xff",b"a"*64001):
                path.write_bytes(raw)
                stdout=io.StringIO();stderr=io.StringIO()
                self.assertEqual(main([str(path)],stdout=stdout,stderr=stderr),2)
                self.assertEqual(stdout.getvalue(),"")
                self.assertIn("Worksheet rejected",stderr.getvalue())
