"""Private developer review bundle for the V6 calibration package.

The five proposed calibration references have to be read by a developer before anything is
frozen, and the reading has to happen without the post text leaving restricted storage. This
module builds that reading surface: one self-contained HTML page (no network, no external
assets, no application route) plus a machine-readable companion, written owner-only into the
private benchmark store.

What the page shows, and how it separates the three authorities:

* **Direct source evidence** - the post's own text, platform, publication date and every
  verbatim basis excerpt, marked in the text itself.
* **Registry-derived information** - the R03 violation definitions and the ER/BR criterion
  definitions exactly as the draft registry holds them, each carrying ``DRAFT_NOT_APPROVED``.
* **Proposed AI interpretation** - every value proposed, with its confidence, its basis excerpt
  and the basis it came from (authored proposal, deterministic text evidence, recorded pipeline
  read, or verified absence). Nothing proposed is presented as a reference.

All twelve ER/BR criteria are proposed for every case by :mod:`v6_criteria_20261229`, so no
criterion reaches the reviewer as an empty slot: it carries either a state with its quoted span
or an explicit ``UNDETERMINED`` naming the evidence that would settle it.

Fields that need a human decision - low-confidence candidate identities, ambiguous geography,
potential-violation categories, cases thin on source evidence, unresolved criteria - are flagged
and sorted to the top of the page rather than left to be discovered.

The page itself is rendered by :mod:`v6_review_page_20261230`, which lays the bundle out as five
case reviews instead of one 120-field list: the original post pinned beside its assessment, each
case ordered by scrutiny level, a progress bar per case and for all 120 fields, and one
"confirm remaining reviewed fields" action per case. That action may never touch a field flagged
for the reviewer's judgment, an unresolved criterion, overall relevance over unresolved criteria,
a violation-category proposal, or a proposal citing textual evidence it does not carry; every
field it confirms still gets its own decision row, marked ``BULK_CONFIRM`` in the audit log.

Every field carries three reviewer actions - confirm, correct, unresolved - that the page records
locally and exports as **one consolidated file for all five cases**. The export is refused until
every field of every case has a decision. :func:`record_decisions` validates package identity,
review-bundle identity, reference versions, completeness and provenance, then appends the
decisions to an append-only audit log; it never edits the package, never sets ``HUMAN_CONFIRMED``
and never promotes a proposal to a reference. Freezing is a later, explicitly authorized step
that this module deliberately cannot perform.

Regenerating the page changes its digest, so every generation is recorded in an append-only
version ledger: the previous digest is kept as superseded and only the newest bundle can accept
decisions.

Two semantic-safety checks sit between the proposals and the bulk action, because a field that
contradicts itself must not be confirmed on the reviewer's behalf:

* **a category is shown with the criterion that carries it** - the pipeline's two categories are
  group labels (``ELECTORAL_OPERATIONS`` for the ER criteria, ``BAWASLU_REPUTATION`` for the BR
  criteria), so their names can disagree with the criterion a reader would look for. The basis is
  printed beside each category, and a category that no criterion supports - or a group that has a
  ``YES`` criterion and no category - is flagged and cannot be bulk-confirmed;
* **an election's location is not the place of the reported matter** - when the post's subject is
  outside the electoral mandate and its only active place is the election's own location, the
  province attribution is left to the reviewer instead of the bulk action.

``BAWASLU_V6_REVIEW_20261230_6``. The page no longer asks for the reviewer's name; the exported
provenance carries ``UNNAMED_REVIEWER`` instead, and the decisions file is validated the same way.
"""
import hashlib
import json
import os
import time
from datetime import datetime
from pathlib import Path

from . import assessment_registry_identity_20261230 as registry_identity
from . import assessment_relevance_20261230 as overall
from . import benchmark_private_20261229 as store
from . import benchmark_v6_calibration_20261230 as calibration
from . import v6_criteria_20261230 as criteria
from . import v6_review_page_20261230 as page

REVIEW_VERSION = "BAWASLU_V6_REVIEW_20261230_6"
STORE_DIR = "review/v6-review"
PAGE_NAME = "v6-calibration-review.html"
COMPANION_NAME = "v6-calibration-review.json"
AUDIT_NAME = "decisions.jsonl"
HISTORY_NAME = "history.jsonl"

DECISIONS = ("CONFIRM", "CORRECT", "UNRESOLVED")
# How a decision was taken. A bulk confirmation still produces one decision row - and one audit
# entry - per field, so the log always shows which fields the reviewer confirmed individually.
DECISION_SOURCES = ("INDIVIDUAL", "BULK_CONFIRM")
DECISION_SOURCE_INDIVIDUAL = "INDIVIDUAL"
ATTENTION_HIGH = "HIGH"
ATTENTION_MEDIUM = "MEDIUM"

# Registry-backed fields the reviewer confirms, in the order the page presents them.
FIELD_LABELS = {
    "relevance": "Overall relevance",
    "geography": "Geographic locations and roles",
    "province_regency": "Province / regency attribution",
    "candidate_identity": "Candidate identities and involvement",
    "screening": "Potential-violation screening",
    "r03_categories": "R03 violation proposals",
    "claim_attribution": "Allegation versus reported finding",
    "dates": "Dates",
    "unknowns": "Unknown and insufficient information",
    "phase2": "Conditional Phase 2 decision",
    "human_review": "HR01–HR03 recommendation",
    "jurisdiction": "Electoral jurisdiction",
}

ASSESSMENT_FIELDS = ("jurisdiction", "geography", "province_regency", "candidate_identity",
                     "screening", "r03_categories", "claim_attribution", "dates", "unknowns",
                     "phase2", "human_review")

AMBIGUOUS_ATTRIBUTION = ("AMBIGUOUS", "INFERRED", "IMPLICIT", "MULTIPLE", "PARTIAL",
                         "MIXED", "UNKNOWN")

# The pipeline carries two relevance categories and both are *group* labels: ELECTORAL_OPERATIONS
# carries the ER criteria and BAWASLU_REPUTATION the BR criteria (see
# ``assessment_methodology_20261207``). Their names are legacy, so a case whose only institutional
# criterion is BR01 shows a category named after BR04 - which reads as a contradiction unless the
# criterion that carries it is printed beside it. That basis is therefore part of the field, and a
# category that no criterion supports (or a group that has no category) is a real contradiction:
# it is flagged and cannot be bulk-confirmed.
CATEGORY_GROUPS = {"ELECTORAL_OPERATIONS": overall.ER, "BAWASLU_REPUTATION": overall.BR}
CATEGORY_NAMESAKE = {"ELECTORAL_OPERATIONS": "ER01", "BAWASLU_REPUTATION": "BR04"}

BACKEND = Path(__file__).resolve().parent
SEED = BACKEND / "assessment_reference_seed_20261207.json"


def _repository_root():
    return Path(__file__).resolve().parents[2]


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def registry_records():
    """The draft registry's own definitions - never an invented label."""
    bundle = json.loads(SEED.read_text(encoding="utf-8"))
    if bundle.get("active") is not False:
        raise ValueError("unexpected registry state")
    records = {row["id"]: {"label": row["label"], "definition": row["definition"]}
               for row in bundle["relevance"]}
    violations = {row["id"]: {"label": row["label"], "definition": row["definition"],
                              "exclusion": row.get("exclusion", ""), "status": row["status"]}
                  for row in bundle["registries"]["R03"]["records"]}
    return {"version": bundle["version"], "status": registry_identity.STATUS,
            "identity": registry_identity.identity(),
            "criteria": records, "violations": violations}


def _excerpts(case):
    found = []
    for block in (case.get("proposed_reference") or {}).values():
        if isinstance(block, dict):
            excerpt = block.get("basis_excerpt")
            if isinstance(excerpt, str) and excerpt.strip():
                found.append(excerpt.strip())
    for item in (case.get("proposed_reference") or {}).get("r03_categories", {}).get("proposed", {}).get("proposed", []) or []:
        evidence = item.get("evidence")
        if isinstance(evidence, str) and evidence.strip():
            found.append(evidence.strip())
    seen, ordered = set(), []
    for excerpt in found:
        if excerpt not in seen:
            seen.add(excerpt)
            ordered.append(excerpt)
    return ordered


def _summary(path, block, registry):
    """A readable line for one proposed field, never a reinterpretation of it."""
    proposed = block.get("proposed")
    if path == "relevance":
        proposed = proposed or {}
        criteria_states = proposed.get("criteria") or {}
        named = ", ".join("%s=%s" % (k, v) for k, v in sorted(criteria_states.items())) \
            or "no criterion stated"
        basis = proposed.get("category_basis") or {}
        categories = ", ".join(
            "%s ← %s" % (category, ", ".join(basis.get(category) or [])
                         or "no supporting criterion")
            for category in (proposed.get("categories") or [])) or "none"
        return "%s · categories: %s · criteria: %s · %s" % (
            proposed.get("label", "UNKNOWN"), categories, named, proposed.get("reason", ""))
    if path.startswith("relevance."):
        return str(proposed)
    if path == "geography":
        return " · ".join("%s — %s — %s" % (row.get("mention"), row.get("role"), row.get("reason", ""))
                          for row in (proposed or [])) or "no location proposed"
    if path == "province_regency":
        proposed = proposed or {}
        return "province: %s (%s) · regency/city: %s" % (
            proposed.get("province") or "none", proposed.get("attribution") or "none",
            proposed.get("regency_city") or "none")
    if path == "candidate_identity":
        return " · ".join("%s — %s — %s — %s" % (row.get("mention"), row.get("canonical_name"),
                                                row.get("identity_status"), row.get("involvement"))
                          for row in (proposed or [])) or "no candidate proposed"
    if path == "screening":
        proposed = proposed or {}
        possible = ", ".join(proposed.get("possible_types") or []) or "none"
        context = ", ".join(proposed.get("needs_context_types") or []) or "none"
        return "%s · possible: %s · needs context: %s · %s" % (
            proposed.get("status", "UNKNOWN"), possible, context, proposed.get("reason", ""))
    if path == "r03_categories":
        rows = (proposed or {}).get("proposed") or []
        if not rows:
            return "no category proposed · %s" % (proposed or {}).get("rule", "")
        parts = []
        for row in rows:
            record = registry["violations"].get(row.get("code"), {})
            parts.append("%s %s — %s — %s (registry %s)" % (
                row.get("code"), record.get("label", row.get("label", "")), row.get("status"),
                row.get("reported_act", ""), row.get("registry_status", record.get("status", ""))))
        return " · ".join(parts)
    if path == "claim_attribution":
        proposed = proposed or {}
        return "speaker: %s · nature: %s · attributed to: %s" % (
            proposed.get("speaker") or "not stated", proposed.get("nature") or "not stated",
            proposed.get("attributed_to") or proposed.get("alleged_actor") or "not stated")
    if path == "dates":
        proposed = proposed or {}
        rows = proposed.get("dates") or []
        return ("%s (precision %s)" % (", ".join("%s [%s]" % (r.get("value"), r.get("kind")) for r in rows) or "no date",
                                       proposed.get("temporal_precision", "NONE")))
    if path == "unknowns":
        return " · ".join(proposed or []) or "no unknown recorded"
    if path == "phase2":
        proposed = proposed or {}
        gates = ", ".join("%s=%s" % (k, proposed.get(k)) for k in ("P201", "P202", "P203", "P204"))
        return "%s · execution allowed: %s" % (gates, proposed.get("execution_allowed"))
    if path == "jurisdiction":
        proposed = proposed or {}
        return "%s · mandate %s · %s" % (proposed.get("primary"), proposed.get("mandate"),
                                         proposed.get("note", ""))
    if path == "human_review":
        proposed = proposed or {}
        return "%s · reasons: %s · automatic referral: %s" % (
            proposed.get("recommendation"), ", ".join(proposed.get("reasons") or []) or "none",
            proposed.get("automatic_referral"))
    return json.dumps(proposed, ensure_ascii=False)[:400]


def _category_note(note, categories, states):
    """Why a category is shown under the criterion that carries it, when its name says another."""
    lines = [note] if note else []
    for category in categories:
        supporting = [code for code in CATEGORY_GROUPS.get(category, ())
                      if states.get(code) == criteria.YES]
        namesake = CATEGORY_NAMESAKE.get(category)
        if namesake and supporting and states.get(namesake) != criteria.YES:
            lines.append(
                "%s is the group label the pipeline uses for the %s criteria: %s %s it here "
                "and %s itself is %s" % (category, category.split("_")[0],
                                         ", ".join(supporting),
                                         "carries" if len(supporting) == 1 else "carry",
                                         namesake, states.get(namesake)))
    return " · ".join(lines) or None


def _attention(path, block, context):
    """Which fields a reviewer must look at first, and why. Never a verdict on the field."""
    level = None
    reasons = []

    def add(severity, reason):
        nonlocal level
        reasons.append(reason)
        if level == ATTENTION_HIGH or severity == ATTENTION_HIGH:
            level = ATTENTION_HIGH
        else:
            level = ATTENTION_MEDIUM

    block = block if isinstance(block, dict) else {}
    confidence = block.get("confidence")
    proposed = block.get("proposed")

    if path == "candidate_identity":
        rows = proposed or []
        if not rows:
            add(ATTENTION_HIGH, "no candidate identity was proposed for a candidate case")
        for row in rows:
            status = row.get("identity_status")
            if status and status != "MATCHED":
                add(ATTENTION_HIGH, "identity %s is not matched to the registry" % status)
            if (row.get("involvement") or "NOT_STATED") in ("NOT_STATED", "UNKNOWN"):
                add(ATTENTION_HIGH, "involvement is not stated in the post")
            if row.get("confidence") == "LOW":
                add(ATTENTION_MEDIUM, "low-confidence candidate read")
        if confidence == "LOW":
            add(ATTENTION_HIGH, "low-confidence candidate proposal")
    elif path == "province_regency":
        proposed = proposed or {}
        attribution = proposed.get("attribution")
        if attribution and attribution.upper() in AMBIGUOUS_ATTRIBUTION:
            add(ATTENTION_HIGH, "geographic attribution is %s" % attribution)
        if confidence == "LOW":
            add(ATTENTION_HIGH, "low-confidence geographic attribution")
        # An election's location is not the place of the reported matter. When the post's subject
        # is outside the electoral mandate, a province read from the election alone cannot be
        # confirmed on the reviewer's behalf.
        places = (context or {}).get("places") or []
        roles = {(row.get("mention") or "").upper(): (row.get("role") or "").upper()
                 for row in places}
        province = proposed.get("province")
        outside = ((context or {}).get("jurisdiction") or {}).get("in_bawaslu_scope") is False
        if (province and outside and roles.get(province.upper()) == "ELECTION_LOCATION"
                and "INCIDENT_LOCATION" not in roles.values()):
            add(ATTENTION_HIGH,
                "the only place with an active role is the election's own location (%s), and the "
                "post's subject is outside the electoral mandate: confirm this is the attribution "
                "meant rather than the place of the reported matter" % province)
    elif path == "geography":
        rows = proposed or []
        if len(rows) > 1:
            add(ATTENTION_HIGH, "several geographic roles are proposed (%d)" % len(rows))
        for row in rows:
            role = (row.get("role") or "").upper()
            if role in ("MENTION_ONLY", "AMBIGUOUS", "UNKNOWN"):
                add(ATTENTION_MEDIUM, "a location is proposed as %s" % role)
        if confidence == "LOW":
            add(ATTENTION_HIGH, "low-confidence geographic read")
    elif path == "r03_categories":
        add(ATTENTION_HIGH, "potential-violation category proposals always need developer judgment")
    elif path == "screening":
        needs_context = (proposed or {}).get("needs_context_types") or []
        if needs_context:
            add(ATTENTION_HIGH, "screening needs context for %s" % ", ".join(needs_context))
        elif (proposed or {}).get("possible_types"):
            add(ATTENTION_MEDIUM, "screening proposes a possible violation type")
    elif path == "relevance":
        proposed = proposed or {}
        states = proposed.get("criteria") or {}
        shown = list(proposed.get("categories") or [])
        for category in shown:
            if not [code for code in CATEGORY_GROUPS.get(category, ())
                    if states.get(code) == criteria.YES]:
                add(ATTENTION_HIGH,
                    "the category %s is shown but no criterion supports it" % category)
        for category, codes in CATEGORY_GROUPS.items():
            if category not in shown and any(states.get(code) == criteria.YES for code in codes):
                add(ATTENTION_HIGH,
                    "a %s criterion is YES but the %s category is not shown"
                    % (codes[0][:2], category))
        if confidence == "LOW":
            add(ATTENTION_HIGH, "low-confidence relevance proposal")
        elif confidence == "MEDIUM":
            add(ATTENTION_MEDIUM, "relevance proposal is only medium confidence")
    elif path == "claim_attribution":
        proposed = proposed or {}
        if (proposed.get("nature") or "").upper() == "ALLEGATION" and not (
                proposed.get("attributed_to") or proposed.get("alleged_actor")):
            add(ATTENTION_HIGH, "an allegation is recorded without its attributed actor")
    elif path == "dates":
        if (proposed or {}).get("temporal_precision", "NONE") in ("NONE", ""):
            add(ATTENTION_MEDIUM, "the post carries no resolvable date")
    elif path == "unknowns":
        if proposed:
            add(ATTENTION_MEDIUM, "the proposal records open unknowns")
    return level, reasons


def _criterion_field(code, record, proposal, stated_state=None):
    """One ER/BR criterion, always with a state, a basis and its evidence."""
    level = None
    reasons = []
    if stated_state and stated_state != proposal["state"]:
        level, reasons = ATTENTION_HIGH, [
            "the package states %s here but the corrected rule reads %s"
            % (stated_state, proposal["state"])]
    elif proposal["state"] == criteria.UNDETERMINED:
        level, reasons = ATTENTION_MEDIUM, [
            "relevance criterion requires developer judgment: %s" % (
                proposal.get("settling_evidence") or "no supporting span was found")]
    elif proposal["state"] == criteria.NO:
        level, reasons = ATTENTION_MEDIUM, [
            "proposed NO from a verified absence - confirm the post really cannot cover it"]
    elif proposal["basis"] == criteria.TEXT and proposal["confidence"] != "HIGH":
        level, reasons = ATTENTION_MEDIUM, ["supported by a single span in the post"]
    return {
        "path": "relevance." + code,
        "label": "%s — %s" % (code, record["label"]),
        "group": "12 ER/BR criteria",
        "evidence_kind": "REGISTRY + PROPOSED_AI",
        "status": criteria.PROPOSED,
        "summary": proposal["state"],
        "registry_definition": record["definition"],
        "basis": proposal["basis"],
        "justification": proposal["justification"],
        "evidence": proposal["evidence"],
        "basis_excerpt": proposal["evidence"][0] if proposal["evidence"] else None,
        "confidence": proposal["confidence"],
        "note": proposal.get("settling_evidence"),
        "requires_developer_judgment": proposal["requires_developer_judgment"],
        "corroboration": proposal.get("corroboration") or [],
        "proposed": proposal["state"],
        "attention": level,
        "attention_reasons": reasons,
    }


def _field(path, label, block, registry, group, evidence_kind, context=None):
    block = block if isinstance(block, dict) else {"proposed": block}
    level, reasons = _attention(path, block, context)
    return {
        "path": path, "label": label, "group": group, "evidence_kind": evidence_kind,
        "status": block.get("status", criteria.PROPOSED),
        "summary": _summary(path, block, registry),
        "basis": "AUTHORED_PROPOSAL",
        "justification": block.get("note"),
        "evidence": [block["basis_excerpt"]] if block.get("basis_excerpt") else [],
        "basis_excerpt": block.get("basis_excerpt"),
        "confidence": block.get("confidence"),
        "note": block.get("note"),
        "proposed": block.get("proposed"),
        "attention": level,
        "attention_reasons": reasons,
    }


def case_fields(case, registry):
    reference = case["proposed_reference"]
    relevance = reference.get("relevance") or {}
    stated = (relevance.get("proposed") or {}).get("criteria") or {}
    proposals, jurisdiction_result = criteria.derive_all(case, registry["criteria"])
    derived = criteria.overall_relevance(proposals)

    relevance_block = dict(relevance)
    relevance_block["proposed"] = dict(relevance.get("proposed") or {})
    relevance_block["proposed"]["label"] = derived["label"]
    relevance_block["derived"] = derived
    relevance_block["consistency"] = overall.check(
        (relevance.get("proposed") or {}).get("label"), stated)
    states = {code: proposal["state"] for code, proposal in proposals.items()}
    shown = list(relevance_block["proposed"].get("categories") or [])
    relevance_block["proposed"]["category_basis"] = {
        category: [code for code in CATEGORY_GROUPS.get(category, ())
                   if states.get(code) == criteria.YES]
        for category in shown}
    relevance_block["note"] = _category_note(relevance_block.get("note"), shown, states)
    fields = [_field("relevance", FIELD_LABELS["relevance"], relevance_block, registry,
                     "Relevance", "DERIVED_FROM_CRITERIA")]
    for code, record in registry["criteria"].items():
        fields.append(_criterion_field(code, record, proposals[code], stated.get(code)))
    jurisdiction_block = {"status": criteria.PROPOSED, "proposed": jurisdiction_result,
                          "confidence": "MEDIUM",
                          "note": "read from the post's own jurisdiction markers"}
    places = (reference.get("geography") or {}).get("proposed") or []
    for key in ASSESSMENT_FIELDS:
        block = jurisdiction_block if key == "jurisdiction" else reference.get(key, {})
        fields.append(_field(key, FIELD_LABELS[key], block, registry, "Assessment",
                             "DERIVED_BY_RULE" if key == "jurisdiction" else "PROPOSED_AI",
                             context={"places": places, "jurisdiction": jurisdiction_result}))
    for field in fields:
        if field["path"] == "r03_categories":
            rows = ((reference.get("r03_categories") or {}).get("proposed") or {}).get("proposed") or []
            field["registry_records"] = [
                dict(code=row.get("code"), **(registry["violations"].get(row.get("code")) or {}))
                for row in rows]
    return fields, proposals, jurisdiction_result, derived, stated


def _case_flags(case, proposals, provenance, jurisdiction_result=None, derived=None,
                stated=None):
    """Case-level reasons a reviewer should slow down, stated as facts about this case."""
    flags = []
    affirmative = sum(1 for item in proposals.values() if item["state"] == criteria.YES)
    if affirmative < 3:
        flags.append({"flag": "INSUFFICIENT_SOURCE_EVIDENCE",
                      "detail": "only %d of 12 criteria have a supporting span in the post"
                                % affirmative})
    if jurisdiction_result and jurisdiction_result.get("primary") == "UNKNOWN":
        flags.append({"flag": "NO_ELECTORAL_ANCHOR",
                      "detail": "the post carries no jurisdiction marker this rule recognises"})
    if provenance and provenance.get("status") not in (None, "VERIFIED"):
        flags.append({"flag": "PROVENANCE_" + str(provenance.get("status")),
                      "detail": "sampling provenance is not fully verified for this case"})
    if stated and derived:
        disagreements = [code for code, state in stated.items()
                         if code in proposals and state != proposals[code]["state"]]
        if disagreements:
            flags.append({"flag": "PACKAGE_STATE_DISAGREES_WITH_RULE",
                          "detail": "%d criterion state(s) differ from the corrected rule: %s"
                                    % (len(disagreements), ", ".join(sorted(disagreements)))})
    if jurisdiction_result and jurisdiction_result.get("in_bawaslu_scope") is False:
        flags.append({"flag": "OUTSIDE_SUPERVISORY_MANDATE",
                      "detail": "%s: %s" % (jurisdiction_result["primary"],
                                            jurisdiction_result.get("note"))})
    if derived and derived["label"] == overall.IRRELEVANT:
        flags.append({"flag": "NO_ELECTORAL_OR_INSTITUTIONAL_RELEVANCE",
                      "detail": "all twelve criteria are NO, so this case is a control for "
                                "extraction rather than for relevance"})
    return flags


def build_bundle(package, package_sha256, registry=None, provenance=None, previous=None,
                 revision=None):
    registry = registry or registry_records()
    cases, tallies = [], None
    for case in package["cases"]:
        reference = case["proposed_reference"]
        fields, proposals, jurisdiction_result, derived, stated = case_fields(case, registry)
        tally = criteria.counts(proposals)
        tallies = tally if tallies is None else {k: tallies[k] + tally[k] for k in tally}
        evidence = _excerpts(case)
        for proposal in proposals.values():
            evidence.extend(proposal["evidence"])
        seen, ordered = set(), []
        for excerpt in evidence:
            if excerpt not in seen:
                seen.add(excerpt)
                ordered.append(excerpt)
        case_provenance = (provenance or {}).get(case["public_id"])
        cases.append({
            "public_id": case["public_id"],
            "case_class": case["case_class"],
            "platform": case.get("platform"),
            "published_at": case.get("published_at"),
            "language": case.get("language"),
            "text": case["text"],
            "excerpts": ordered,
            "screening": case.get("screening"),
            "fields": fields,
            "criteria": proposals,
            "criteria_counts": tally,
            "jurisdiction": jurisdiction_result,
            "overall_relevance": derived,
            "flags": _case_flags(case, proposals, case_provenance, jurisdiction_result, derived,
                                 stated),
            "reference_provenance": reference.get("provenance"),
            "sampling_provenance": case_provenance,
        })
    attention = []
    for index, case in enumerate(cases, 1):
        for field in case["fields"]:
            if field["attention"]:
                attention.append({"case": index, "public_id": case["public_id"],
                                  "case_class": case["case_class"], "field": field["path"],
                                  "label": field["label"], "attention": field["attention"],
                                  "reasons": field["attention_reasons"]})
    order = {ATTENTION_HIGH: 0, ATTENTION_MEDIUM: 1}
    attention.sort(key=lambda row: (order.get(row["attention"], 2), row["case"]))
    return {
        "review_version": REVIEW_VERSION,
        "criteria_version": criteria.CRITERIA_VERSION,
        "calibration_version": package["calibration_version"],
        "dataset_id": package["dataset_id"],
        "package_sha256": package_sha256,
        "package_status": package["status"],
        "reference_status": package["reference_status"],
        "reviewer": package.get("reviewer"),
        "supersedes": previous,
        "revision": revision,
        "registry": {"version": registry["version"], "status": registry["status"]},
        "criteria_summary": tallies,
        "attention": attention,
        "cases": cases,
    }


def render_html(bundle, bundle_sha256):
    """The page itself lives in :mod:`v6_review_page_20261230`; this keeps the entry point."""
    return page.render_html(bundle, bundle_sha256)


def build(package, package_sha256, registry=None, provenance=None, previous=None, revision=None):
    bundle = build_bundle(package, package_sha256, registry, provenance, previous, revision)
    companion = json.dumps(bundle, indent=2, ensure_ascii=False)
    bundle_sha256 = hashlib.sha256(companion.encode("utf-8")).hexdigest()
    return {"bundle": bundle, "html": render_html(bundle, bundle_sha256),
            "companion": companion, "bundle_sha256": bundle_sha256}


def review_history(directory=None):
    path = store.directory(directory) / STORE_DIR / HISTORY_NAME
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def authoritative_review(directory=None):
    """The newest review bundle, the only one whose decisions may be imported."""
    history = review_history(directory)
    if not history:
        raise ValueError("the review package has no recorded version; regenerate it first")
    return history[-1]


def write_bundle(package, package_sha256, directory=None, provenance=None):
    """Write the review surface into the private store, never into the repository."""
    calibration.validate_package(package)
    target = store.directory(directory)
    root = _repository_root()
    resolved = target.resolve()
    if resolved == root or root in resolved.parents:
        raise SystemExit("Refusing to write calibration review into the repository: %s" % resolved)
    previous = None
    history = review_history(directory)
    if history:
        last = history[-1]
        previous = {"review_version": last["review_version"],
                    "companion_sha256": last["companion_sha256"],
                    "page_sha256": last["page_sha256"],
                    "package_sha256": last["package_sha256"]}
    revision = len(history) + 1
    built = build(package, package_sha256, registry=None, provenance=provenance,
                  previous=previous, revision=revision)
    folder = resolved / STORE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    written = {}
    for name, text in ((PAGE_NAME, built["html"]), (COMPANION_NAME, built["companion"])):
        path = folder / name
        path.write_text(text, encoding="utf-8")
        os.chmod(path, 0o600)
        written[name] = {"path": str(path), "bytes": path.stat().st_size,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    entry = {
        "recorded_at": _stamp(), "review_version": REVIEW_VERSION, "revision": revision,
        "package_sha256": package_sha256,
        "companion_sha256": written[COMPANION_NAME]["sha256"],
        "page_sha256": written[PAGE_NAME]["sha256"],
        "supersedes": previous, "authoritative": True}
    path = folder / HISTORY_NAME
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    os.chmod(path, 0o600)
    return {"files": written, "history": entry, "supersedes": previous}


def _expected_keys(package, package_sha256):
    bundle = build_bundle(package, package_sha256)
    return ["%s|%s" % (case["public_id"], field["path"])
            for case in bundle["cases"] for field in case["fields"]]


def _parse_stamp(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("the decisions file carries no export timestamp")
    text = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        raise ValueError("unreadable export timestamp: %r" % value)


def _final_relevance(rows, bundle):
    """The reviewer's own criterion decisions, and the outcome they require."""
    index = {(row.get("case_public_id"), row.get("field")): row for row in rows}
    verdicts = []
    for case in bundle["cases"]:
        states = {}
        for field in case["fields"]:
            if not field["path"].startswith("relevance."):
                continue
            code = field["path"].split(".", 1)[1]
            row = index.get((case["public_id"], field["path"])) or {}
            decision = row.get("decision")
            if decision == "CONFIRM":
                states[code] = field["proposed"]
            elif decision == "CORRECT":
                value = (row.get("corrected_value") or "").strip().upper()
                if value not in overall.STATES:
                    raise ValueError("a corrected criterion must be YES, NO or UNDETERMINED: %s"
                                     % field["path"])
                states[code] = value
            else:
                states[code] = criteria.UNDETERMINED
        overall_row = index.get((case["public_id"], "relevance")) or {}
        decision = overall_row.get("decision")
        if decision == "CORRECT":
            stated = (overall_row.get("corrected_value") or "").strip().upper()
        elif decision == "CONFIRM":
            proposed = next(field["proposed"] for field in case["fields"]
                            if field["path"] == "relevance")
            stated = proposed.get("label") if isinstance(proposed, dict) else proposed
        else:
            stated = overall.UNDETERMINED
        verdict = overall.check(stated, states)
        verdicts.append({"case_public_id": case["public_id"], "stated": stated,
                         "required": verdict["expected"]["label"],
                         "consistent": verdict["consistent"], "reason": verdict["reason"]})
    return verdicts


def validate_decisions(payload, package, package_sha256, directory=None):
    """Refuse anything that is not one complete, current, attributable decision set."""
    identity = payload.get("package_identity") or {}
    authoritative = authoritative_review(directory)
    required = {
        "dataset_id": package["dataset_id"],
        "calibration_version": package["calibration_version"],
        "review_version": REVIEW_VERSION,
        "package_sha256": package_sha256,
        "review_bundle_sha256": authoritative["companion_sha256"],
    }
    for key, expected in required.items():
        if identity.get(key) != expected:
            raise ValueError("package identity mismatch on %s: the decisions file does not "
                             "belong to the authoritative review bundle" % key)
    versions = payload.get("reference_versions") or {}
    registry = registry_records()
    # A decisions file may name any compatible label of the same R03 vocabulary (the catalog or
    # the composed snapshot as well as the executable bundle); it may not name a foreign one.
    declared = registry_identity.resolve(versions.get("registry_version"))
    if not declared["compatible"] or declared["version"] != registry["version"]:
        raise ValueError("registry version mismatch: decisions were made against %r (%s)"
                         % (versions.get("registry_version"), declared["reason"]))
    if versions.get("criteria_version") != criteria.CRITERIA_VERSION:
        raise ValueError("criteria version mismatch: decisions were made against %r"
                         % (versions.get("criteria_version"),))
    provenance = payload.get("provenance") or {}
    reviewer = (provenance.get("reviewer") or "").strip()
    if len(reviewer) < 2:
        raise ValueError("the decisions file does not name its reviewer")
    exported_at = _parse_stamp(provenance.get("exported_at"))

    completeness = payload.get("completeness") or {}
    expected = _expected_keys(package, package_sha256)
    rows = payload.get("decisions") or []
    keys = ["%s|%s" % (row.get("case_public_id"), row.get("field")) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("a field is decided twice in the same file")
    missing = [key for key in expected if key not in set(keys)]
    unknown = [key for key in keys if key not in set(expected)]
    if missing or unknown:
        raise ValueError("the decisions file is not complete: %d field(s) missing, %d unknown; "
                         "all five reviews must be finished before a consolidated file is accepted"
                         % (len(missing), len(unknown)))
    if completeness.get("complete") is not True or completeness.get("expected_fields") != len(expected):
        raise ValueError("the decisions file does not declare itself complete against this bundle")
    for row in rows:
        if row.get("decision") not in DECISIONS:
            raise ValueError("unknown decision: %r" % (row.get("decision"),))
        if "source" in row and row["source"] not in DECISION_SOURCES:
            raise ValueError("unknown decision source: %r" % (row["source"],))
        if row["decision"] == "CORRECT" and not ((row.get("corrected_value") or "").strip()
                                                 or (row.get("note") or "").strip()):
            raise ValueError("a corrected field needs its corrected value or a note: %s"
                             % row.get("field"))
        if row["decision"] == "UNRESOLVED" and not (row.get("note") or "").strip():
            raise ValueError("an unresolved field needs a reason: %s" % row.get("field"))
    verdicts = _final_relevance(rows, build_bundle(package, package_sha256))
    contradictions = [row for row in verdicts if not row["consistent"]]
    if contradictions:
        raise ValueError("the decisions would export a contradictory relevance outcome: %s"
                         % "; ".join("%s stated %s but %s"
                                     % (row["case_public_id"], row["stated"], row["reason"])
                                     for row in contradictions))
    return {"reviewer": reviewer, "exported_at": exported_at, "rows": rows,
            "authoritative": authoritative, "expected": len(expected),
            "relevance": verdicts}


def record_decisions(payload, package, package_sha256, directory=None):
    """Append one complete, validated decision set to the audit log. Never confirms anything."""
    validated = validate_decisions(payload, package, package_sha256, directory)
    audit = store.directory(directory) / STORE_DIR / AUDIT_NAME
    audit.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(audit.parent, 0o700)
    recorded_at = _stamp()
    identity = payload["package_identity"]
    with audit.open("a", encoding="utf-8") as handle:
        for row in validated["rows"]:
            handle.write(json.dumps({
                "recorded_at": recorded_at,
                "reviewer": validated["reviewer"],
                "exported_at": payload["provenance"]["exported_at"],
                "package_sha256": package_sha256,
                "review_bundle_sha256": identity["review_bundle_sha256"],
                "review_version": identity["review_version"],
                "calibration_version": identity["calibration_version"],
                "registry_version": payload["reference_versions"]["registry_version"],
                "criteria_version": payload["reference_versions"]["criteria_version"],
                "case_public_id": row["case_public_id"],
                "field": row["field"],
                "decision": row["decision"],
                "corrected_value": row.get("corrected_value") or "",
                "note": row.get("note") or "",
                "decision_source": row.get("source") or DECISION_SOURCE_INDIVIDUAL,
                "reference_effect": "RECORDED_ONLY_NOT_CONFIRMED",
            }, ensure_ascii=False) + "\n")
    os.chmod(audit, 0o600)
    return {"audit": str(audit), "recorded": len(validated["rows"]),
            "reviewer": validated["reviewer"],
            "review_bundle_sha256": identity["review_bundle_sha256"],
            "package_unchanged": True}


def audit_log(directory=None):
    path = store.directory(directory) / STORE_DIR / AUDIT_NAME
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


__all__ = ["REVIEW_VERSION", "STORE_DIR", "PAGE_NAME", "COMPANION_NAME", "AUDIT_NAME",
           "HISTORY_NAME", "DECISIONS", "DECISION_SOURCES", "DECISION_SOURCE_INDIVIDUAL",
           "ATTENTION_HIGH", "ATTENTION_MEDIUM", "FIELD_LABELS",
           "registry_records", "case_fields", "build_bundle", "render_html", "build",
           "write_bundle", "review_history", "authoritative_review", "validate_decisions",
           "record_decisions", "audit_log"]
