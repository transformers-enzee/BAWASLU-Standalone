"""Local review worksheet validation for fixed fictional museum/library fixtures.

Not an upload endpoint, approval mechanism, or provider execution path.
A returned worksheet is a reviewer declaration, not proof of independence.
"""
import csv
import io
from .assessment_neutral_notice_review_20261207 import review_pack,FIELDS
from .assessment_registry_snapshot_20261207 import digest_text

COLUMNS=("dataset_version","dataset_digest","id","field","text","source_digest",
         "reviewer_decision","reviewer_value","reviewer_quote","reviewer_comment")
DECISIONS=("FACT_PRESENT","NOT_ESTABLISHED","NEEDS_REVIEW")

def compare_worksheet(payload):
    if not isinstance(payload,str) or len(payload.encode("utf-8"))>64000:
        raise ValueError("Bounded worksheet required")
    reader=csv.DictReader(io.StringIO(payload.lstrip("\ufeff")),strict=True)
    if tuple(reader.fieldnames or ())!=COLUMNS:
        raise ValueError("First-pass worksheet columns required")
    pack=review_pack()
    by={r["id"]:r for r in pack["cases"]}
    seen=set()
    results=[]
    for row in reader:
        ident=row.get("id")
        if set(row)!=set(COLUMNS) or any(not isinstance(v,str) for v in row.values()) or ident not in by or ident in seen:
            raise ValueError("Unexpected or duplicate worksheet row")
        seen.add(ident)
        c=by[ident]
        expected={"dataset_version":pack["version"],"dataset_digest":pack["digest"],
                  "field":c["field"],"text":c["text"],"source_digest":c["source_digest"]}
        if any(row[k]!=v for k,v in expected.items()):
            raise ValueError("Worksheet provenance mismatch")
        decision=row["reviewer_decision"]
        value=row["reviewer_value"];quote=row["reviewer_quote"]
        comment=row["reviewer_comment"]
        if decision not in DECISIONS or len(value)>200 or len(quote)>1200 or len(comment)>1000:
            raise ValueError("Invalid review declaration")
        if decision=="FACT_PRESENT":
            if not value.strip() or not quote.strip() or quote not in c["text"]:
                raise ValueError("Fact requires exact source quotation")
            outcome="AGREES" if value==c["expected"] and c["quote"] and c["quote"] in quote else "DIFFERENT"
        else:
            if value or quote:raise ValueError("Non-fact declaration must leave value and quote blank")
            outcome="UNRESOLVED" if decision=="NEEDS_REVIEW" else "AGREES" if c["expected"] is None else "DIFFERENT"
        results.append({"id":ident,"field":c["field"],"decision":decision,"comparison":outcome})
    if seen!=set(by):raise ValueError("All 12 fixed worksheet rows required")
    results.sort(key=lambda r:r["id"])
    def counts(items):
        return {k:sum(r["comparison"]==k for r in items) for k in ("AGREES","DIFFERENT","UNRESOLVED")}
    return {"report_version":"NEUTRAL_WORKSHEET_COMPARISON_V1",
            "dataset_version":pack["version"],"dataset_digest":pack["digest"],
            "worksheet_text_digest":digest_text(payload),"case_count":len(results),
            "counts":counts(results),"by_field":{f:counts([r for r in results if r["field"]==f]) for f in FIELDS},
            "adjudication_required_ids":[r["id"] for r in results if r["comparison"]!="AGREES"],
            "cases":results,"status":"DECLARATIONS_COMPARED_NOT_APPROVED",
            "independence_verified":False,"execution_allowed":False,"actual_provider_requests":0}
