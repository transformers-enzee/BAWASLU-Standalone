"""V6 calibration package, version 2: corrected references and an explicit negative-control set.

Version 1 of the package carried five proposals whose semantics did not survive review: an
ordinary criminal allegation read as electoral, a constitutional succession read as an election,
a village election treated as a BAWASLU matter, a witness recorded as the subject of an
allegation, and a bank listed as a geographic jurisdiction. This version keeps the screening,
selection and private-storage machinery of :mod:`benchmark_v6_calibration_20261229` and changes
what a case must contain:

* every case records the jurisdiction it was read under, and an electoral criterion cannot be
  ``YES`` outside the supervisory mandate;
* the overall relevance outcome is derived from the twelve criteria, so a case cannot carry a
  label its own criteria contradict;
* a case that fails its class requirement is moved to a **negative-control set** with its
  provenance intact, never silently relabelled;
* ``validate_package`` refuses a package whose criteria contradict its overall outcome, whose
  matched candidate has no registry id, or that claims a confirmation nobody gave.

Nothing here writes post text into the repository and nothing sets ``HUMAN_CONFIRMED``.

``BAWASLU_V6_CALIBRATION_20261230_2``.
"""
import hashlib
import json
import os
from pathlib import Path

from . import assessment_relevance_20261230 as overall
from . import benchmark_private_20261229 as store
from . import benchmark_v6_calibration_20261229 as v1
from . import v6_criteria_20261230 as criteria

CALIBRATION_VERSION = "BAWASLU_V6_CALIBRATION_20261230_2"
EXPOSURE_VERSION = v1.EXPOSURE_VERSION
DATASET_ID = v1.DATASET_ID
STORE_PACKAGE_PATH = "review/v6_calibration_proposed_package_20261230.json"
NEGATIVE_CONTROL_PATH = "review/v6_negative_controls_20261230.json"
OVERLAY_PATH = "review/v6_reference_overlays_20261230.json"

PROPOSED = "PROPOSED_AI_ASSISTED"
PENDING = "PENDING_DEVELOPER_CONFIRMATION"
HUMAN_CONFIRMED = "HUMAN_CONFIRMED"
REVIEWER = v1.REVIEWER
REVIEWER_STATUS = v1.REVIEWER_STATUS
CASE_CLASSES = v1.CASE_CLASSES
REFERENCE_FIELDS = v1.REFERENCE_FIELDS + ("jurisdiction",)

# What a case has to demonstrate to stay in its class. A case that cannot is a negative control.
CLASS_REQUIREMENT = {
    "CANDIDATE_SUPPORTED":
        "a registry-matched candidate whose own candidacy or electoral participation is the "
        "subject of an in-scope electoral post",
    "CANDIDATE_NOT_INVOLVED":
        "a registry-matched candidate named in an in-scope electoral post with no conduct "
        "attributed to them",
    "R03_CATEGORY":
        "a specific reported act that an R03 category covers inside the supervisory mandate",
    "AMBIGUOUS_ALLEGATION":
        "a generic allegation inside the supervisory mandate that needs context before any "
        "category",
    "MULTI_GEOGRAPHY_OR_ALIAS":
        "genuine independent geographic roles or an unresolved identity alias",
}

NEGATIVE_CONTROL_REASONS = {
    "OUT_OF_MANDATE_NON_ELECTORAL_CRIME":
        "the post is a criminal allegation involving public figures, not an electoral act",
    "OUT_OF_MANDATE_CONSTITUTIONAL_SUCCESSION":
        "the post reports an appointment or succession through a constitutional body, not an "
        "election BAWASLU supervises",
    "OUT_OF_MANDATE_PILKADES":
        "the post is about a village election, which BAWASLU does not supervise operationally, "
        "so no R03 category applies to the event",
    "CLASS_REQUIREMENT_NOT_MET":
        "the post does not demonstrate the case class it was selected for",
}


def _repository_root():
    return Path(__file__).resolve().parents[2]


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def proposed_case(row, reference, key, public_id=None):
    """One calibration case with a complete proposed reference."""
    return {
        "key": key,
        "public_id": public_id or store.public_identifier(DATASET_ID, key),
        "result_id": row["result_id"],
        "platform": row.get("platform"),
        "language": row.get("language"),
        "published_at": row.get("published_at"),
        "case_class": row["case_class"],
        "text": row["text"],
        "screening": row.get("screening") or {},
        "proposed_reference": reference,
        "confirmation": {field: None for field in REFERENCE_FIELDS},
        "reviewer": {"name": REVIEWER, "status": REVIEWER_STATUS},
        "human_confirmed": False,
        "frozen": False,
        "confirmed_at": None,
    }


def negative_control(case, reason_code, detail):
    """A case removed from the batch, kept whole so its provenance is not lost."""
    reference = case.get("proposed_reference") or {}
    return {
        "key": case["key"],
        "public_id": case["public_id"],
        "result_id": case["result_id"],
        "case_class": case["case_class"],
        "platform": case.get("platform"),
        "language": case.get("language"),
        "published_at": case.get("published_at"),
        "text": case["text"],
        "screening": case.get("screening"),
        "reason_code": reason_code,
        "reason": NEGATIVE_CONTROL_REASONS[reason_code],
        "detail": detail,
        "superseded_proposal": reference,
        "provenance": {
            "source": "V6_CALIBRATION_20261229_1",
            "public_id_preserved": True,
            "moved_by": CALIBRATION_VERSION,
            "provider_requests_made": 0,
            "committed_to_repository": False,
        },
        "status": "NEGATIVE_CONTROL_NOT_A_REFERENCE",
        "human_confirmed": False,
        "frozen": False,
    }


def build_package(cases, selection, reviewer=REVIEWER):
    return {
        "dataset_id": DATASET_ID,
        "calibration_version": CALIBRATION_VERSION,
        "exposure_version": EXPOSURE_VERSION,
        "supersedes": v1.CALIBRATION_VERSION,
        "status": PENDING,
        "reference_status": PROPOSED,
        "reviewer": {"name": reviewer, "status": REVIEWER_STATUS},
        "instructions": (
            "Confirm each field independently from the post text. Every proposal is "
            "AI-assisted: the twelve criteria and the overall outcome are derived by rule, and "
            "the screening, category, claim, date and unknown fields are authored readings. "
            "Change a field where the post does not support it, leave a field null where the "
            "post does not carry it, and record the excerpt for every confirmed item. "
            "Confirming a case is what sets HUMAN_CONFIRMED, in a later explicit step."),
        "class_requirements": CLASS_REQUIREMENT,
        "selection": {key: selection[key] for key in
                      ("version", "seed", "size", "covered", "missing", "shortages")},
        "cases": list(cases),
        "provenance": {
            "source": "CAPTURED_SOCIAL_LISTENING_AND_CANDIDATE_LISTENING",
            "collection": "EXISTING_CAPTURED_CORPUS_ONLY",
            "provider_requests_made": 0,
            "holdout_posts_inspected": 0,
            "committed_to_repository": False,
            "reference_builder": "BAWASLU_V6_REFERENCE_BUILDER_20261230_1",
            "criteria_version": criteria.CRITERIA_VERSION,
        },
    }


def validate_package(package):
    """Refuse a package that contradicts itself, claims a confirmation or loses its provenance."""
    if package.get("dataset_id") != DATASET_ID:
        raise ValueError("not a V6 calibration package")
    if package.get("calibration_version") != CALIBRATION_VERSION:
        raise ValueError("unknown calibration version")
    if package.get("status") == HUMAN_CONFIRMED or package.get("reference_status") == HUMAN_CONFIRMED:
        raise ValueError("this module never produces a confirmed reference")
    if package.get("status") != PENDING or package.get("reference_status") != PROPOSED:
        raise ValueError("a package starts as PROPOSED_AI_ASSISTED and PENDING")
    if package["reviewer"]["status"] == HUMAN_CONFIRMED:
        raise ValueError("the reviewer is a proposal until the developer confirms")
    keys = [case["key"] for case in package["cases"]]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate case key")
    if len(package["cases"]) > 5:
        raise ValueError("the calibration batch holds at most five posts")
    for case in package["cases"]:
        if case.get("human_confirmed") or case.get("frozen"):
            raise ValueError("a proposed case is neither confirmed nor frozen")
        reference = case["proposed_reference"]
        if reference.get("status") != PROPOSED:
            raise ValueError("every proposed reference is PROPOSED_AI_ASSISTED")
        if set(case["confirmation"]) != set(REFERENCE_FIELDS):
            raise ValueError("every reference field needs an empty confirmation slot")
        if any(value is not None for value in case["confirmation"].values()):
            raise ValueError("nothing may be pre-confirmed")
        if not case.get("text"):
            raise ValueError("a case carries its source text for review")
        jurisdiction = reference.get("jurisdiction") or {}
        if not jurisdiction.get("primary"):
            raise ValueError("a case records the jurisdiction it was read under")
        relevance = reference.get("relevance") or {}
        states = (relevance.get("proposed") or {}).get("criteria") or {}
        if set(states) != set(criteria.RULES):
            raise ValueError("a case carries all twelve criteria")
        verdict = overall.check((relevance.get("proposed") or {}).get("label"), states)
        if not verdict["consistent"]:
            raise ValueError("the overall relevance contradicts the criteria: %s"
                             % verdict["reason"])
        for row in (reference.get("candidate_identity") or {}).get("proposed") or []:
            if row.get("identity_status") == "MATCHED" and not row.get("candidate_id"):
                raise ValueError("a matched candidate needs a registry id")
            if row.get("involvement") == "ALLEGED_ACTOR" and not row.get("roles"):
                raise ValueError("an alleged actor needs the evidence that supports the role")
    if package["selection"]["missing"] and not package["selection"]["shortages"]:
        raise ValueError("a missing case class must state its shortage")
    return True


def write_private(package, directory=None):
    v1.validate_package  # noqa: B018 - the version-1 validator stays the historical contract
    validate_package(package)
    target = store.directory(directory)
    if target.resolve() == _repository_root() or _repository_root() in target.resolve().parents:
        raise SystemExit("Refusing to write calibration post text into the repository: %s"
                         % target)
    path = target / STORE_PACKAGE_PATH
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    path.write_text(json.dumps(package, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(path, 0o600)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": _sha(path)}


def write_negative_controls(controls, directory=None):
    target = store.directory(directory)
    if target.resolve() == _repository_root() or _repository_root() in target.resolve().parents:
        raise SystemExit("Refusing to write negative controls into the repository: %s" % target)
    path = target / NEGATIVE_CONTROL_PATH
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    payload = {
        "dataset_id": DATASET_ID,
        "calibration_version": CALIBRATION_VERSION,
        "status": "NEGATIVE_CONTROLS_NOT_REFERENCES",
        "reason": ("posts removed from the calibration batch because they do not demonstrate "
                   "their class; kept whole, with their public ids and original proposals, so "
                   "the decision is auditable"),
        "cases": list(controls),
        "provenance": {"provider_requests_made": 0, "committed_to_repository": False},
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(path, 0o600)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": _sha(path),
            "cases": len(controls)}


def write_overlays(overlays, directory=None):
    """The authored case readings, which quote post text, so they live in the private store."""
    target = store.directory(directory)
    if target.resolve() == _repository_root() or _repository_root() in target.resolve().parents:
        raise SystemExit("Refusing to write reference overlays into the repository: %s" % target)
    path = target / OVERLAY_PATH
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    path.write_text(json.dumps({str(key): value for key, value in overlays.items()}, indent=2,
                               ensure_ascii=False), encoding="utf-8")
    os.chmod(path, 0o600)
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": _sha(path),
            "cases": len(overlays)}


def load_overlays(directory=None):
    """Read the authored readings back; a missing overlay set is an error, never a default."""
    path = store.directory(directory) / OVERLAY_PATH
    if not path.exists():
        raise store.PrivateBenchmarkUnavailable(
            "no reference overlays at %s; the authored case readings are private" % path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {int(key): value for key, value in payload.items()}


def load_private(directory=None):
    path = store.directory(directory) / STORE_PACKAGE_PATH
    if not path.exists():
        raise store.PrivateBenchmarkUnavailable("no calibration package at %s" % path)
    package = json.loads(path.read_text(encoding="utf-8"))
    validate_package(package)
    return package


def load_negative_controls(directory=None):
    path = store.directory(directory) / NEGATIVE_CONTROL_PATH
    if not path.exists():
        return {"cases": []}
    return json.loads(path.read_text(encoding="utf-8"))


__all__ = ["CALIBRATION_VERSION", "EXPOSURE_VERSION", "DATASET_ID", "STORE_PACKAGE_PATH",
           "NEGATIVE_CONTROL_PATH", "OVERLAY_PATH", "PROPOSED", "PENDING", "HUMAN_CONFIRMED", "REVIEWER",
           "REVIEWER_STATUS", "CASE_CLASSES", "REFERENCE_FIELDS", "CLASS_REQUIREMENT",
           "NEGATIVE_CONTROL_REASONS", "proposed_case", "negative_control", "build_package",
           "validate_package", "write_private", "write_negative_controls", "write_overlays",
           "load_overlays", "load_private",
           "load_negative_controls"]
