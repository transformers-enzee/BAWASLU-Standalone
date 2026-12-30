"""Rebuild the V6 calibration package with corrected references and an explicit negative-control set.

    PYTHONPATH=/workspace/backend python scripts/v6_recalibrate_20261230.py

Reads the version-1 package and the candidate registry, keeps the cases that demonstrate their
class (with their public ids), replaces the ones that do not from the already screened eligible
pool, rebuilds every proposed reference from the corrected rules, and writes:

* ``review/v6_calibration_proposed_package_20261230.json`` - the new proposed package;
* ``review/v6_negative_controls_20261230.json`` - the removed cases, whole and with provenance.

Nothing is confirmed, frozen or sent to a provider, and no post text is printed.
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal  # noqa: E402
from app.models import SocialListeningResult  # noqa: E402
from app import assessment_candidate_involvement_20261229 as involvement  # noqa: E402
from app import benchmark_private_20261229 as store  # noqa: E402
from app import benchmark_v6_calibration_20261229 as v1  # noqa: E402
from app import benchmark_v6_calibration_20261230 as v2  # noqa: E402
from app import v6_criteria_20261230 as criteria  # noqa: E402
from app import v6_reference_builder_20261230 as builder  # noqa: E402
from app import v6_review_20261230 as review  # noqa: E402

# The five cases, in class order. ``key`` and ``public_id`` are kept for a retained case.
SELECTION = [
    {"result_id": 2039, "case_class": "CANDIDATE_SUPPORTED", "key": "V6-CAL-06",
     "role": "REPLACEMENT", "replaces": "V6-CAL-01"},
    {"result_id": 5812, "case_class": "CANDIDATE_NOT_INVOLVED", "key": "V6-CAL-07",
     "role": "REPLACEMENT", "replaces": "V6-CAL-02"},
    {"result_id": 1503, "case_class": "R03_CATEGORY", "key": "V6-CAL-03",
     "public_id": "f43cf6277ee021ba", "role": "RETAINED_CORRECTED"},
    {"result_id": 3156, "case_class": "AMBIGUOUS_ALLEGATION", "key": "V6-CAL-08",
     "role": "REPLACEMENT", "replaces": "V6-CAL-04"},
    {"result_id": 5842, "case_class": "MULTI_GEOGRAPHY_OR_ALIAS", "key": "V6-CAL-05",
     "public_id": "be1f73d09f6b25c3", "role": "RETAINED_CORRECTED"},
]

NEGATIVE_CONTROLS = {
    "V6-CAL-01": ("OUT_OF_MANDATE_NON_ELECTORAL_CRIME",
                  "the post reports a secret-bunker and wiretapping allegation about public "
                  "figures; the criteria resolve to IRRELEVANT under NON_ELECTORAL_CRIME"),
    "V6-CAL-02": ("OUT_OF_MANDATE_CONSTITUTIONAL_SUCCESSION",
                  "the post reports the MPR filling a vacant vice-presidency; the criteria "
                  "resolve to IRRELEVANT under CONSTITUTIONAL_SUCCESSION"),
    "V6-CAL-04": ("OUT_OF_MANDATE_PILKADES",
                  "the post is a village-election commentary; BAWASLU has no operational "
                  "jurisdiction over Pilkades, so no R03 category applies and the criteria "
                  "resolve to IRRELEVANT"),
}

# The authored case readings quote post text, so they live in the restricted private store:
# ``review/v6_reference_overlays_20261230.json``. A missing overlay set is an error, never a
# silent default - the builder would otherwise produce a reference with no authored reading.
OVERLAYS = v2.load_overlays()

def main():
    old = v1.load_private()
    registry_criteria = review.registry_records()["criteria"]
    db = SessionLocal()
    registry_rows = involvement.registry_snapshot(db)
    controls = []
    for case in old["cases"]:
        if case["key"] in NEGATIVE_CONTROLS:
            code, detail = NEGATIVE_CONTROLS[case["key"]]
            controls.append(v2.negative_control(case, code, detail))

    cases, summary = [], []
    for entry in SELECTION:
        row = db.get(SocialListeningResult, entry["result_id"])
        if row is None:
            raise SystemExit("missing source row %s" % entry["result_id"])
        text = row.text_content or ""
        reference = builder.build_reference(text, registry_rows, OVERLAYS[entry["result_id"]],
                                            registry_criteria)
        issues = builder.consistency(reference)
        if issues:
            raise SystemExit("inconsistent reference for %s: %s" % (entry["key"], issues))
        payload = {"result_id": row.id, "platform": row.platform,
                   "published_at": row.published_at, "language": row.language,
                   "text": text, "case_class": entry["case_class"],
                   "screening": {"exposure": {"status": "ELIGIBLE"}, "case_class": entry["case_class"]}}
        case = v2.proposed_case(payload, reference, entry["key"], entry.get("public_id"))
        case["selection_role"] = entry["role"]
        if entry.get("replaces"):
            case["replaces"] = entry["replaces"]
        cases.append(case)
        proposals = reference["relevance"]["proposed"]["criteria"]
        tally = criteria.counts({code: {"state": state, "basis": "DERIVED", "unresolved": False}
                                 for code, state in proposals.items()})
        summary.append({
            "key": entry["key"], "public_id": case["public_id"],
            "case_class": entry["case_class"], "role": entry["role"],
            "jurisdiction": reference["jurisdiction"]["primary"],
            "overall": reference["relevance"]["proposed"]["label"],
            "criteria": tally, "issues": issues,
            "human_review": reference["human_review"]["proposed"]["recommendation"],
            "phase2_p203": reference["phase2"]["proposed"].get("P203"),
        })
    db.close()

    selection = {"version": v2.CALIBRATION_VERSION, "seed": 0, "size": len(cases),
                 "covered": [case["case_class"] for case in cases], "missing": [],
                 "shortages": [],
                 "replaced": [{"key": entry["key"], "replaces": entry["replaces"],
                               "role": entry["role"]}
                              for entry in SELECTION if entry.get("replaces")],
                 "retained": [entry["key"] for entry in SELECTION if not entry.get("replaces")]}
    package = v2.build_package(cases, selection)
    written = v2.write_private(package)
    controls_written = v2.write_negative_controls(controls)
    print(json.dumps({"package": written, "negative_controls": controls_written,
                      "cases": summary}, indent=2, default=str))


if __name__ == "__main__":
    main()
