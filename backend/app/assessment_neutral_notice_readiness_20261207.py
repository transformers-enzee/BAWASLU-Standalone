"""Offline readiness reporting for the fixed fictional museum/library review pack.

This is not an execution or approval gate. It exposes outstanding independent
review tasks and checks deterministic scorer consistency, not model accuracy.
"""
from .assessment_neutral_notice_review_20261207 import review_pack,prepared_scoring_demo,FIELDS
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

VERSION="NEUTRAL_NOTICE_READINESS_20261207_V1"

def readiness():
    pack=review_pack()
    demo=prepared_scoring_demo()
    rows=pack["cases"]
    # Reconstruct the exact pinned input, excluding derived source fingerprints.
    original={"version":pack["version"],"status":pack["status"],
        "cases":[{k:v for k,v in r.items() if k!="source_digest"} for r in rows]}
    intact=digest_text(canonical_json(original))==pack["digest"]
    fingerprints=all(r["source_digest"]==digest_text(r["text"]) for r in rows)
    compatible=all(demo[k]["dataset_digest"]==pack["digest"] for k in ("reference","deliberate_errors"))
    balanced=all(sum(r["field"]==f and r["expected"] is not None for r in rows)==2 and
        sum(r["field"]==f and r["expected"] is None for r in rows)==2 for f in FIELDS)
    scorer_ok=(demo["reference"]["summary"]["strict_correct"]==12 and
        demo["deliberate_errors"]["summary"]["strict_correct"]==8)
    checks={"dataset_integrity":intact,"source_fingerprints":fingerprints,
        "scorer_dataset_compatibility":compatible,"balanced_draft_examples":balanced,
        "prepared_scoring_contract":scorer_ok}
    pending=sum(r["review_status"]=="INDEPENDENT_REVIEW_PENDING" for r in rows)
    return {"version":VERSION,"dataset_version":pack["version"],"dataset_digest":pack["digest"],
        "case_count":len(rows),"local_checks":checks,"local_checks_passed":sum(checks.values()),
        "local_checks_total":len(checks),"independent_review_pending":pending,
        "status":"LOCAL_CHECKS_PASSED_REVIEW_PENDING" if all(checks.values()) else "LOCAL_CHECKS_FAILED",
        "required_next_steps":["INDEPENDENT_FACT_AND_QUOTE_REVIEW","FREEZE_SEPARATE_UNSEEN_VALIDATION_SET",
            "SEPARATE_AUTHORIZED_MODEL_EVALUATION","REPORT_MEASURED_RESULTS_WITH_SAMPLE_SIZE"],
        "model_evaluation_performed":False,"independent_review_verified":False,
        "execution_allowed":False,"real_world_accuracy_measured":False,"actual_provider_requests":0}
