"""Build the private V6 calibration review bundle and verify each case's sampling provenance.

Run inside the api container:

    PYTHONPATH=/workspace/backend python scripts/v6_review_export.py

It reads the proposed package from the restricted store, re-derives every provenance fact from
the database and the store (never from the package's own claims), writes the review page and
its companion JSON back into the store, and prints a summary that carries no post text.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal  # noqa: E402
from app.models import EvidenceAssessment, SocialListeningResult  # noqa: E402
from app import benchmark_private_20261229 as store  # noqa: E402
from app import benchmark_v6_calibration_20261230 as calibration
from app import benchmark_v6_calibration_20261229 as calibration_v1  # noqa: E402
from app import v6_review_20261230 as review  # noqa: E402

COLLECTION_CUTOFF = "2026-12-29"


def _check(checks, name, passed, detail):
    checks.append({"check": name, "passed": bool(passed), "detail": detail})


def provenance_for(db, case, exposed, package):
    rid = case["result_id"]
    row = db.get(SocialListeningResult, rid)
    checks = []
    if row is None:
        _check(checks, "source row present", False, "no social_listening_results row %s" % rid)
        return {"status": "UNVERIFIED", "checks": checks,
                "disclosure": "The source row is missing, so nothing about this case is verified."}

    _check(checks, "source row present", True, "social_listening_results id %s" % rid)
    _check(checks, "source text matches the package", (row.text_content or "") == case["text"],
           "stored text and package text are %s" % (
               "identical" if (row.text_content or "") == case["text"] else "DIFFERENT"))
    _check(checks, "source metadata matches the package",
           (row.platform or "") == (case.get("platform") or "")
           and (row.published_at or "") == (case.get("published_at") or ""),
           "platform %s, published_at %s" % (row.platform, row.published_at))
    fingerprint = row.content_fingerprint or ""
    _check(checks, "content fingerprint recorded", bool(fingerprint),
           "content_fingerprint %s" % ("present" if fingerprint else "ABSENT"))
    _check(checks, "not in V4/V5 or a public dataset (fingerprint)", fingerprint not in exposed["fingerprints"],
           "checked against %d exposed fingerprints" % len(exposed["fingerprints"]))
    _check(checks, "result id not previously exposed", str(rid) not in exposed["result_ids"],
           "checked against %d exposed result ids" % len(exposed["result_ids"]))
    worst = 0.0
    for text in exposed["texts"]:
        worst = max(worst, calibration_v1.similarity(case["text"], text))
    _check(checks, "no near duplicate of an exposed post", worst < calibration_v1.NEAR_DUPLICATE_THRESHOLD,
           "highest shingle overlap with an exposed text is %.3f (threshold %.2f)"
           % (worst, calibration_v1.NEAR_DUPLICATE_THRESHOLD))
    assessed = db.query(EvidenceAssessment).filter(EvidenceAssessment.result_id == rid).count()
    _check(checks, "no prior C4/C5 assessment", assessed == 0,
           "%d stored assessment row(s) for this result" % assessed)
    collected = row.collected_at.strftime("%Y-%m-%d") if row.collected_at else "unknown"
    _check(checks, "collected before 29 December 2026", collected < COLLECTION_CUTOFF,
           "collected_at %s" % collected)
    status = "VERIFIED" if all(item["passed"] for item in checks) else "REVIEW_REQUIRED"
    return {"status": status, "checks": checks, "collected_at": collected,
            "disclosure": ("Collected %s, before 29 December 2026. Not part of the contaminated "
                           "V5 holdout, not previously used for a C4/C5 model evaluation and not "
                           "in any publicly exposed benchmark dataset. A provisional V6 "
                           "calibration candidate, not a new unseen holdout." % collected)}


def main():
    package = calibration.load_private()
    path = store.directory() / calibration.STORE_PACKAGE_PATH
    package_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    exposed = calibration_v1.exposed_corpus()
    db = SessionLocal()
    try:
        provenance = {case["public_id"]: provenance_for(db, case, exposed, package)
                      for case in package["cases"]}
    finally:
        db.close()
    written = review.write_bundle(package, package_sha, provenance=provenance)
    bundle = review.build_bundle(package, package_sha, provenance=provenance)
    print(json.dumps({
        "review_version": review.REVIEW_VERSION,
        "criteria_version": bundle["criteria_version"],
        "package_sha256": package_sha,
        "package_status": package["status"],
        "review_bundle_sha256": written["history"]["companion_sha256"],
        "supersedes": written["supersedes"],
        "criteria": bundle["criteria_summary"],
        "attention": {"high": sum(1 for row in bundle["attention"]
                                  if row["attention"] == review.ATTENTION_HIGH),
                      "medium": sum(1 for row in bundle["attention"]
                                    if row["attention"] == review.ATTENTION_MEDIUM)},
        "cases": [{"public_id": case["public_id"],
                   "case_class": case["case_class"],
                   "status": provenance[case["public_id"]]["status"],
                   "failed_checks": [c["check"] for c in provenance[case["public_id"]]["checks"]
                                     if not c["passed"]],
                   "collected_at": provenance[case["public_id"]].get("collected_at"),
                   "criteria": case["criteria_counts"],
                   "flags": [flag["flag"] for flag in case["flags"]]}
                  for case in bundle["cases"]],
        "written": written["files"],
    }, indent=2))


if __name__ == "__main__":
    main()
