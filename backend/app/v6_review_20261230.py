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

``BAWASLU_V6_REVIEW_20261229_2``.
"""
import hashlib
import html
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

from . import assessment_registry_identity_20261230 as registry_identity
from . import assessment_relevance_20261230 as overall
from . import benchmark_private_20261229 as store
from . import benchmark_v6_calibration_20261230 as calibration
from . import v6_criteria_20261230 as criteria

REVIEW_VERSION = "BAWASLU_V6_REVIEW_20261230_3"
STORE_DIR = "review/v6-review"
PAGE_NAME = "v6-calibration-review.html"
COMPANION_NAME = "v6-calibration-review.json"
AUDIT_NAME = "decisions.jsonl"
HISTORY_NAME = "history.jsonl"

DECISIONS = ("CONFIRM", "CORRECT", "UNRESOLVED")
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


def _highlight(text, excerpts):
    escaped = html.escape(text)
    for excerpt in excerpts:
        needle = html.escape(excerpt)
        if needle and needle in escaped:
            escaped = escaped.replace(needle, "<mark>" + needle + "</mark>", 1)
    return escaped


def _summary(path, block, registry):
    """A readable line for one proposed field, never a reinterpretation of it."""
    proposed = block.get("proposed")
    if path == "relevance":
        proposed = proposed or {}
        criteria_states = proposed.get("criteria") or {}
        named = ", ".join("%s=%s" % (k, v) for k, v in sorted(criteria_states.items())) \
            or "no criterion stated"
        categories = ", ".join(proposed.get("categories") or []) or "none"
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


def _attention(path, block, case):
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
        attribution = (proposed or {}).get("attribution")
        if attribution and attribution.upper() in AMBIGUOUS_ATTRIBUTION:
            add(ATTENTION_HIGH, "geographic attribution is %s" % attribution)
        if confidence == "LOW":
            add(ATTENTION_HIGH, "low-confidence geographic attribution")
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


def _field(path, label, block, registry, group, evidence_kind):
    block = block if isinstance(block, dict) else {"proposed": block}
    level, reasons = _attention(path, block, None)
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
    fields = [_field("relevance", FIELD_LABELS["relevance"], relevance_block, registry,
                     "Relevance", "DERIVED_FROM_CRITERIA")]
    for code, record in registry["criteria"].items():
        fields.append(_criterion_field(code, record, proposals[code], stated.get(code)))
    jurisdiction_block = {"status": criteria.PROPOSED, "proposed": jurisdiction_result,
                          "confidence": "MEDIUM",
                          "note": "read from the post's own jurisdiction markers"}
    for key in ASSESSMENT_FIELDS:
        block = jurisdiction_block if key == "jurisdiction" else reference.get(key, {})
        fields.append(_field(key, FIELD_LABELS[key], block, registry, "Assessment",
                             "DERIVED_BY_RULE" if key == "jurisdiction" else "PROPOSED_AI"))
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


CSS = """
:root{--ink:#0f172a;--muted:#5b6b7f;--line:#d7dee7;--bg:#f6f8fa;--card:#fff;
--source:#0b6b4f;--registry:#1d4ed8;--proposed:#8a4b00;--warn:#8a1c1c;--amber:#8a5a00}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
header{background:#0f172a;color:#fff;padding:20px 24px}
header h1{margin:0 0 6px;font-size:20px}
header p{margin:0;color:#c9d4e2;font-size:13px}
main{max-width:1080px;margin:0 auto;padding:24px}
.banner{border:1px solid #e0b4b4;background:#fdf2f2;color:var(--warn);
border-radius:8px;padding:12px 14px;margin-bottom:18px;font-size:13px}
.legend{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px;font-size:12px}
.tag{display:inline-block;padding:2px 8px;border-radius:999px;font-weight:600;font-size:11px;
letter-spacing:.02em;text-transform:uppercase}
.tag.source{background:#e6f5ef;color:var(--source)}
.tag.registry{background:#e8eefc;color:var(--registry)}
.tag.proposed{background:#fdf0e3;color:var(--proposed)}
.tag.attn-high{background:#fdecec;color:var(--warn)}
.tag.attn-medium{background:#fdf5e3;color:var(--amber)}
.tag.state-yes{background:#e6f5ef;color:var(--source)}
.tag.state-no{background:#eef1f5;color:#3d4a5c}
.tag.state-undetermined{background:#fdf5e3;color:var(--amber)}
nav{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:20px}
nav a{display:inline-block;margin:2px 12px 2px 0;color:var(--registry);text-decoration:none;font-size:13px}
.summary{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px 18px;
margin-bottom:20px}
.summary h2{margin:0 0 8px;font-size:15px}
.summary table{width:100%;border-collapse:collapse;font-size:13px}
.summary th,.summary td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line)}
.summary th{font-size:11.5px;text-transform:uppercase;letter-spacing:.03em;color:var(--muted)}
.summary td.num{font-variant-numeric:tabular-nums}
.attention-list{margin:8px 0 0;padding-left:0;list-style:none;font-size:13px}
.attention-list li{padding:5px 0;border-bottom:1px solid var(--line)}
.attention-list a{color:var(--registry);text-decoration:none}
.attention-list .why{color:var(--muted);font-size:12.5px}
section.case{background:var(--card);border:1px solid var(--line);border-radius:10px;
padding:20px;margin-bottom:26px}
section.case h2{margin:0 0 4px;font-size:17px}
.meta{color:var(--muted);font-size:12px;margin-bottom:14px}
.flag{border:1px solid #e0c9a0;background:#fdf8ee;color:var(--amber);border-radius:8px;
padding:8px 11px;margin:0 0 10px;font-size:12.5px}
pre.source{white-space:pre-wrap;background:#fbfcfd;border:1px solid var(--line);border-radius:8px;
padding:14px;font:14px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;margin:0 0 16px}
mark{background:#fff2a8;padding:0 2px}
.field{border-top:1px solid var(--line);padding:14px 0}
.field:first-of-type{border-top:none}
.field.attn-high{border-left:4px solid var(--warn);background:#fffafa;padding-left:12px}
.field.attn-medium{border-left:4px solid #d9a441;background:#fffdf6;padding-left:12px}
.field h3{margin:0 0 4px;font-size:14px}
.field .value{font-size:14px;margin:6px 0;font-weight:600}
.field .justification{font-size:13px;color:#334155;margin:4px 0}
.field .excerpt{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;
background:#fbfcfd;border-left:3px solid var(--line);padding:6px 10px;margin:6px 0;color:#334155}
.field .def{font-size:12.5px;color:var(--muted);margin:4px 0}
.field .note{font-size:12.5px;color:var(--warn)}
.field .why{font-size:12.5px;color:var(--amber);margin:4px 0}
.controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:8px}
.controls label{font-size:12.5px;border:1px solid var(--line);border-radius:6px;padding:4px 9px;
cursor:pointer;background:#fff}
.controls input{vertical-align:-2px;margin-right:5px}
.controls textarea{width:100%;min-height:44px;font:13px/1.45 inherit;border:1px solid var(--line);
border-radius:6px;padding:6px 8px;margin-top:6px}
.bar{position:sticky;top:0;background:#fff;border:1px solid var(--line);border-radius:8px;
padding:12px 14px;margin-bottom:18px;display:flex;gap:12px;align-items:center;flex-wrap:wrap;
box-shadow:0 1px 3px rgba(15,23,42,.06);z-index:5}
.bar button{font:600 13px/1 inherit;padding:9px 14px;border-radius:7px;border:1px solid #0f172a;
background:#0f172a;color:#fff;cursor:pointer}
.bar button.secondary{background:#fff;color:#0f172a}
.bar .count{font-size:12.5px;color:var(--muted)}
.gate{flex-basis:100%;font-size:12.5px;color:var(--warn);display:none}
footer{color:var(--muted);font-size:12px;padding:8px 0 40px}
@media print{.bar,nav{display:none}body{background:#fff}section.case{break-inside:avoid}}
"""

SCRIPT = """
(function(){
 var KEY='v6-review:'+document.body.dataset.bundle;
 var EXPECTED=JSON.parse(document.getElementById('expected').textContent);
 var mem={};
 try{var saved=JSON.parse(localStorage.getItem(KEY)||'{}');for(var k in saved)mem[k]=saved[k];}catch(e){}
 function store(){return mem}
 function save(v){mem=v;try{localStorage.setItem(KEY,JSON.stringify(v))}catch(e){}}
 function counts(){
  var v=store(),done=0,cases={};
  EXPECTED.forEach(function(key){
   var d=v[key]||{};var cid=key.split('|')[0];
   cases[cid]=cases[cid]||{total:0,done:0};cases[cid].total++;
   if(d.decision){done++;cases[cid].done++;}
  });
  return {done:done,total:EXPECTED.length,cases:cases};
 }
 function count(){
  var c=counts();var el=document.getElementById('count');
  if(el)el.textContent=c.done+' of '+c.total+' fields decided';
 }
 document.querySelectorAll('.field').forEach(function(f){
  var path=f.dataset.path, cid=f.dataset.case, key=cid+'|'+path;
  function sync(){var v=store()[key]||{};
   f.querySelectorAll('input[type=radio]').forEach(function(r){r.checked=(v.decision===r.value)});
   var t=f.querySelector('textarea');if(t)t.value=v.corrected_value||'';
   var n=f.querySelector('input.note');if(n)n.value=v.note||'';
  }
  function write(patch){var v=store();var cur=v[key]||{};for(var k in patch)cur[k]=patch[k];
   v[key]=cur;save(v);count();}
  f.querySelectorAll('input[type=radio]').forEach(function(r){
   r.addEventListener('change',function(){write({decision:r.value})})});
  var t=f.querySelector('textarea');
  if(t)t.addEventListener('input',function(){write({corrected_value:t.value})});
  var n=f.querySelector('input.note');
  if(n)n.addEventListener('input',function(){write({note:n.value})});
  sync();
 });
 document.getElementById('export').addEventListener('click',function(){
  var gate=document.getElementById('gate');var c=counts();
  var missing=[];var perCase={};
  EXPECTED.forEach(function(key){var d=store()[key]||{};
   if(!d.decision){var cid=key.split('|')[0];perCase[cid]=(perCase[cid]||0)+1;missing.push(key);}});
  if(missing.length){
   gate.style.display='block';
   gate.textContent='Export refused: '+missing.length+' of '+c.total+' fields still need a '+
    'decision ('+Object.keys(perCase).map(function(k){return perCase[k]+' in '+k}).join(', ')+
    '). All five cases must be complete before one consolidated decision file is exported.';
   return;
  }
  gate.style.display='none';
  var rows=EXPECTED.map(function(key){
   var d=store()[key]||{};var parts=key.split('|');
   return {case_public_id:parts[0],field:parts[1],decision:d.decision,
    corrected_value:d.corrected_value||'',note:d.note||''};
  });
  var body=document.body;
  var payload={
   package_identity:{dataset_id:body.dataset.dataset,calibration_version:body.dataset.calibration,
    review_version:body.dataset.review,package_sha256:body.dataset.package,
    review_bundle_sha256:body.dataset.bundle},
   reference_versions:{registry_version:body.dataset.registry,
    criteria_version:body.dataset.criteria,calibration_version:body.dataset.calibration},
   provenance:{reviewer:document.getElementById('reviewer').value||'',
    exported_at:new Date().toISOString().replace(/\\.\\d+Z$/,'Z'),
    exported_from:'PRIVATE_REVIEW_PAGE',package_status:body.dataset.status,
    reference_status:body.dataset.reference},
   completeness:{expected_fields:EXPECTED.length,decided_fields:rows.length,
    cases_expected:Object.keys(c.cases).length,cases_decided:Object.keys(c.cases).length,
    complete:true},
   decisions:rows};
  var blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});
  var a=document.createElement('a');a.href=URL.createObjectURL(blob);
  a.download='v6-calibration-decisions.json';document.body.appendChild(a);a.click();
  a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},2000);
 });
 count();
})();
"""


def _state_tag(field):
    state = field.get("summary")
    if field["path"].startswith("relevance.") and state in criteria.STATES:
        return '<span class="tag state-%s">%s</span>' % (state.lower(), html.escape(state))
    return ""


def _field_html(field, case_index, public_id):
    tags = '<span class="tag proposed">proposed AI</span>'
    if field.get("registry_definition") or field.get("registry_records"):
        tags += ' <span class="tag registry">registry</span>'
    if field.get("evidence"):
        tags += ' <span class="tag source">source excerpt</span>'
    if field.get("attention") == ATTENTION_HIGH:
        tags += ' <span class="tag attn-high">needs your judgment</span>'
    elif field.get("attention") == ATTENTION_MEDIUM:
        tags += ' <span class="tag attn-medium">check this</span>'
    tags += " " + _state_tag(field)

    classes = "field" + (" attn-%s" % field["attention"].lower() if field.get("attention") else "")
    parts = ['<div class="%s" id="f-%d-%s" data-path="%s" data-case="%s">' % (
                 classes, case_index, re.sub(r"[^a-z0-9]+", "-", field["path"].lower()),
                 html.escape(field["path"]), html.escape(public_id)),
             '<h3>%s %s</h3>' % (html.escape(field["label"]), tags),
             '<div class="value">%s</div>' % html.escape(field["summary"] or "")]
    if field.get("justification"):
        parts.append('<div class="justification"><strong>Basis (%s):</strong> %s</div>' % (
            html.escape(str(field.get("basis") or "PROPOSED")), html.escape(field["justification"])))
    for reason in field.get("attention_reasons") or []:
        parts.append('<div class="why">▲ %s</div>' % html.escape(reason))
    if field.get("registry_definition"):
        parts.append('<div class="def"><strong>Registry definition:</strong> %s</div>'
                     % html.escape(field["registry_definition"]))
    for record in field.get("registry_records") or []:
        parts.append('<div class="def"><strong>%s %s</strong> (registry status %s): %s '
                     '<em>Excluded when:</em> %s</div>' % (
                         html.escape(str(record.get("code"))), html.escape(str(record.get("label") or "")),
                         html.escape(str(record.get("status") or "")),
                         html.escape(str(record.get("definition") or "")),
                         html.escape(str(record.get("exclusion") or ""))))
    for excerpt in field.get("evidence") or []:
        parts.append('<div class="excerpt">%s</div>' % html.escape(excerpt))
    for line in field.get("corroboration") or []:
        parts.append('<div class="def">corroboration: %s</div>' % html.escape(line))
    if field.get("note"):
        parts.append('<div class="note">%s</div>' % html.escape(str(field["note"])))
    if field.get("confidence"):
        parts.append('<div class="def">proposal confidence: %s</div>' % html.escape(str(field["confidence"])))
    parts.append('<div class="controls">'
                 '<label><input type="radio" name="%s-%s" value="CONFIRM">Confirm</label>'
                 '<label><input type="radio" name="%s-%s" value="CORRECT">Correct</label>'
                 '<label><input type="radio" name="%s-%s" value="UNRESOLVED">Unresolved</label>'
                 '</div>' % ((html.escape(public_id), html.escape(field["path"])) * 3))
    parts.append('<textarea placeholder="Correction, or why this is unresolved"></textarea>'
                 '<input class="note" type="text" placeholder="Reviewer note" '
                 'style="width:100%;margin-top:6px;border:1px solid #d7dee7;border-radius:6px;'
                 'padding:6px 8px;font:13px/1.45 inherit">')
    parts.append('</div>')
    return "\n".join(parts)


def _provenance_html(provenance):
    rows = provenance.get("checks") or []
    items = "".join('<li>%s <strong>%s</strong> — %s</li>' % (
        "✓" if row.get("passed") else "✗", html.escape(row.get("check", "")),
        html.escape(row.get("detail", ""))) for row in rows)
    return ('<div class="field" style="border:1px solid #d7dee7;border-radius:8px;'
            'padding:10px 12px;margin-bottom:14px;background:#fbfcfd">'
            '<h3>Sampling provenance <span class="tag registry">registry + store</span></h3>'
            '<div class="def">%s</div><ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px">%s</ul></div>'
            % (html.escape(provenance.get("disclosure", "")), items))


def _summary_html(bundle):
    tallies = bundle["criteria_summary"]
    rows = []
    for index, case in enumerate(bundle["cases"], 1):
        tally = case["criteria_counts"]
        rows.append('<tr><td><a href="#case-%d">%d · %s</a></td><td class="num">%d</td>'
                    '<td class="num">%d</td><td class="num">%d</td><td class="num">%d</td>'
                    '<td class="num">%d</td></tr>' % (
                        index, index, html.escape(case["case_class"]),
                        tally["affirmative"], tally["verified_absence"],
                        tally["undetermined"], tally["supported"], len(case["flags"])))
    attention = bundle["attention"]
    high = sum(1 for row in attention if row["attention"] == ATTENTION_HIGH)
    items = "".join(
        '<li><span class="tag attn-%s">%s</span> <a href="#f-%d-%s">%s · %s</a>'
        '<div class="why">%s</div></li>' % (
            row["attention"].lower(), row["attention"].lower(), row["case"],
            re.sub(r"[^a-z0-9]+", "-", row["field"].lower()),
            html.escape(row["case_class"]), html.escape(row["label"]),
            html.escape("; ".join(row["reasons"]))) for row in attention)
    return ('<div class="summary"><h2>Criteria proposals and what needs you</h2>'
            '<p style="font-size:13px;margin:0 0 10px"><strong>%d of %d</strong> criteria have a '
            'supported proposed state (<strong>%d</strong> affirmative spans, <strong>%d</strong> '
            'verified absences); <strong>%d</strong> remain explicitly unresolved and need '
            'developer judgment.</p>'
            '<table><thead><tr><th>Case</th><th>YES</th><th>NO (absence)</th>'
            '<th>Undetermined</th><th>Supported</th><th>Case flags</th></tr></thead>'
            '<tbody>%s</tbody></table>'
            '<h2 style="margin-top:18px">Fields needing your judgment (%d, %d high)</h2>'
            '<ul class="attention-list">%s</ul></div>'
            % (tallies["supported"], tallies["total"], tallies["affirmative"],
               tallies["verified_absence"], tallies["undetermined"], "".join(rows),
               len(attention), high, items))


def render_html(bundle, bundle_sha256):
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
           '<meta name="robots" content="noindex,nofollow">',
           '<title>V6 calibration — private developer review</title>',
           '<style>%s</style></head>' % CSS,
           '<body data-review="%s" data-package="%s" data-bundle="%s" data-dataset="%s" '
           'data-calibration="%s" data-criteria="%s" data-registry="%s" data-status="%s" '
           'data-reference="%s">' % (
               html.escape(bundle["review_version"]), html.escape(bundle["package_sha256"]),
               html.escape(bundle_sha256), html.escape(bundle["dataset_id"]),
               html.escape(bundle["calibration_version"]), html.escape(bundle["criteria_version"]),
               html.escape(bundle["registry"]["version"]), html.escape(bundle["package_status"]),
               html.escape(bundle["reference_status"])),
           '<header><h1>V6 calibration — private developer review</h1>',
           '<p>%s · %s · revision %s · package %s · bundle %s</p></header>' % (
               html.escape(bundle["calibration_version"]), html.escape(bundle["dataset_id"]),
               html.escape(str(bundle.get("revision"))),
               html.escape(bundle["package_sha256"][:16]), html.escape(bundle_sha256[:16])),
           '<main>',
           '<div class="banner"><strong>Every proposed value below is an AI-assisted proposal, '
           'not a reference.</strong> Nothing is confirmed by opening this page. Confirming a '
           'field records your decision only; the package stays %s until you approve a freeze '
           'in a separate, explicit step. Decisions are exported once, for all five cases '
           'together, and are recorded as RECORDED_ONLY_NOT_CONFIRMED.</div>' % html.escape(bundle["package_status"])]
    if bundle.get("supersedes"):
        previous = bundle["supersedes"]
        digest = previous.get("companion_sha256") or (
            "%s (prefix only)" % previous.get("companion_sha256_prefix", "not preserved"))
        out.append('<div class="banner" style="border-color:#c9d4e2;background:#f4f7fb;'
                   'color:#334155">This review version <strong>supersedes %s</strong> '
                   '(companion digest %s). Decisions exported from the superseded page are '
                   'refused.</div>' % (
                       html.escape(str(previous.get("review_version", "")) + (
                           " revision %s" % previous["revision"]
                           if previous.get("revision") else "")),
                       html.escape(str(digest)[:24])))
    out.append('<div class="legend"><span class="tag source">direct source evidence</span>'
               '<span class="tag registry">registry-derived</span>'
               '<span class="tag proposed">proposed AI interpretation</span>'
               '<span class="tag attn-high">needs your judgment</span>'
               '<span class="tag attn-medium">check this</span></div>')
    out.append('<div class="bar"><strong>Review actions</strong>'
               '<input id="reviewer" placeholder="Your name" style="padding:8px 10px;'
               'border:1px solid #d7dee7;border-radius:6px;font:13px/1 inherit">'
               '<button id="export">Export all five reviews</button>'
               '<button class="secondary" onclick="window.print()">Print</button>'
               '<span class="count" id="count"></span>'
               '<div class="gate" id="gate"></div></div>')
    out.append(_summary_html(bundle))
    out.append('<nav><strong>Cases:</strong> ')
    for index, case in enumerate(bundle["cases"], 1):
        out.append('<a href="#case-%d">%d · %s · %s</a>' % (
            index, index, html.escape(case["case_class"]), html.escape(case["public_id"])))
    out.append('</nav>')
    for index, case in enumerate(bundle["cases"], 1):
        out.append('<section class="case" id="case-%d">' % index)
        out.append('<h2>Case %d — %s</h2>' % (index, html.escape(case["case_class"])))
        out.append('<div class="meta">public id %s · platform %s · published %s · language %s'
                   ' · criteria supported %d of 12</div>' % (
                       html.escape(case["public_id"]), html.escape(str(case["platform"])),
                       html.escape(str(case["published_at"])), html.escape(str(case["language"])),
                       case["criteria_counts"]["supported"]))
        for flag in case["flags"]:
            out.append('<div class="flag"><strong>%s</strong> — %s</div>' % (
                html.escape(flag["flag"]), html.escape(flag["detail"])))
        if case.get("sampling_provenance"):
            out.append(_provenance_html(case["sampling_provenance"]))
        out.append('<p class="meta"><span class="tag source">direct source evidence</span> '
                   'full original text, verbatim; highlighted spans are the excerpts this review '
                   'reads, including every criterion span.</p>')
        out.append('<pre class="source">%s</pre>' % _highlight(case["text"], case["excerpts"]))
        for field in case["fields"]:
            out.append(_field_html(field, index, case["public_id"]))
        out.append('</section>')
    expected = ["%s|%s" % (case["public_id"], field["path"])
                for case in bundle["cases"] for field in case["fields"]]
    out.append('<footer>Generated from the restricted private store. Post text, public ids and '
               'proposed references stay out of the repository and out of every application route. '
               'Registry definitions are %s. Criteria proposals are %s.</footer>' % (
                   html.escape(bundle["registry"]["status"]),
                   html.escape(bundle["criteria_version"])))
    out.append('</main><script type="application/json" id="expected">%s</script>'
               % json.dumps(expected))
    out.append('<script>%s</script></body></html>' % SCRIPT)
    return "\n".join(out)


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
           "HISTORY_NAME", "DECISIONS", "ATTENTION_HIGH", "ATTENTION_MEDIUM", "FIELD_LABELS",
           "registry_records", "case_fields", "build_bundle", "render_html", "build",
           "write_bundle", "review_history", "authoritative_review", "validate_decisions",
           "record_decisions", "audit_log"]
