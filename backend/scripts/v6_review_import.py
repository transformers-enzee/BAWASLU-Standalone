"""Record developer review decisions for the V6 calibration package.

    PYTHONPATH=/workspace/backend python scripts/v6_review_import.py /path/to/decisions.json

The decisions file is the single consolidated JSON the review page exports once all five cases
are finished. It is refused unless it names the authoritative review bundle, the current
package, calibration, registry and criteria versions, a reviewer and an export timestamp, and
unless it carries a decision for every field of every case. Every decision is then appended to
an append-only audit log in the restricted store. This script cannot confirm, freeze or rewrite
a proposed reference: the package keeps ``PROPOSED_AI_ASSISTED`` /
``PENDING_DEVELOPER_CONFIRMATION`` afterwards, and every audit entry is
``RECORDED_ONLY_NOT_CONFIRMED``.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import benchmark_private_20261229 as store  # noqa: E402
from app import benchmark_v6_calibration_20261230 as calibration  # noqa: E402
from app import v6_review_20261230 as review  # noqa: E402


def main(argv):
    if len(argv) != 2:
        raise SystemExit("usage: v6_review_import.py <decisions.json>")
    payload = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    package = calibration.load_private()
    package_sha = hashlib.sha256(
        (store.directory() / calibration.STORE_PACKAGE_PATH).read_bytes()).hexdigest()
    result = review.record_decisions(payload, package, package_sha)
    print(json.dumps({"recorded": result["recorded"], "reviewer": result["reviewer"],
                      "audit": result["audit"],
                      "review_bundle_sha256": result["review_bundle_sha256"],
                      "package_status": package["status"],
                      "reference_status": package["reference_status"],
                      "provenance_changed": False,
                      "reference_effect": "RECORDED_ONLY_NOT_CONFIRMED",
                      "audit_entries": len(review.audit_log())}, indent=2))


if __name__ == "__main__":
    main(sys.argv)
