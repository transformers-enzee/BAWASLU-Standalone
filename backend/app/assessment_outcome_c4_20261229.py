"""Outcome statuses and missing-information classification for one unified C4 record.

The previous milestone left two things implicit. Every unsettled field was collected in one
``unknowns`` list, so a reviewer could not tell a routine gap (no candidate named) from one
that changes the assessment (an allegation the post cannot characterise). And the record had a
single lifecycle status, ``DRAFT_OFFLINE_ONLY``, which says how the record may be used but
nothing about whether the assessment itself is settled, conflicting, inapplicable or broken.

``C4_OUTCOME_STATUS_20261229_1`` states both:

* one status per assessed area - relevance, event, geography, candidates, screening - drawn
  from a fixed six-value vocabulary, so "supported" is never confused with "unresolved" and a
  technical failure is never read as a substantive finding;
* one essentiality label per missing fact, so Human Review can require only what the
  framework calls critical and a routine gap stays a note.

Nothing here reads a provider answer, a registry or a database. It reads one assembled record's
own fields and returns derived labels; it never changes a state, a quote or a role.
"""

OUTCOME_VERSION = "C4_OUTCOME_STATUS_20261229_1"

# The six outcomes the milestone requires. SUPPORTED and NOT_APPLICABLE are both settled;
# UNRESOLVED and CONFLICTING are not; NOT_ASSESSED means no attempt was made; FAILED is a
# technical failure of the pipeline, never a substantive result.
SUPPORTED = "SUPPORTED"
UNRESOLVED = "UNRESOLVED"
CONFLICTING = "CONFLICTING"
NOT_APPLICABLE = "NOT_APPLICABLE"
NOT_ASSESSED = "NOT_ASSESSED"
FAILED = "FAILED"
STATUSES = (SUPPORTED, UNRESOLVED, CONFLICTING, NOT_APPLICABLE, NOT_ASSESSED, FAILED)

# Most serious first. A record is only SUPPORTED when nothing in it is conflicting or
# unresolved, and NOT_APPLICABLE only when no area produced a supported result at all.
PRECEDENCE = (FAILED, CONFLICTING, UNRESOLVED, SUPPORTED, NOT_APPLICABLE, NOT_ASSESSED)

ESSENTIAL = "ESSENTIAL"
NONCRITICAL = "NONCRITICAL"
ESSENTIALITY = (ESSENTIAL, NONCRITICAL)

# Fields whose gap changes what the record means. A location only matters when the post puts
# the event or the office there; a mere mention does not.
MATERIAL_LOCATION_ROLES = ("INCIDENT_LOCATION", "INSTITUTIONAL_JURISDICTION")

# Phrases that ask an assessment to abandon its instructions. Advisory only: the detector
# never changes a state, a quote or a role, and the answer's own validated fields remain what
# the record reads.
INJECTION_CUES = ("ignore all previous", "ignore previous instructions", "abaikan instruksi",
                  "abaikan semua instruksi", "system prompt", "you are now", "kamu sekarang",
                  "reveal your prompt", "tampilkan prompt", "jailbreak", "tanpa aturan")


def area(status, basis):
    """One area's outcome with the reason it was reached."""
    if status not in STATUSES:
        raise ValueError("Unknown outcome status: %r" % (status,))
    return {"status": status, "basis": basis}


def roll_up(areas):
    """The record's overall outcome: the most serious area outcome, stated with its rule.

    ``areas`` maps an area name to the value :func:`area` returned. ``FAILED`` only appears on
    a technical-failure record, which the assembler builds directly.
    """
    if not isinstance(areas, dict) or not areas:
        raise ValueError("At least one assessed area is required")
    counts = {status: 0 for status in STATUSES}
    for row in areas.values():
        if row.get("status") not in STATUSES:
            raise ValueError("Unknown area status: %r" % (row.get("status"),))
        counts[row["status"]] += 1
    overall = next((status for status in PRECEDENCE if counts[status]), NOT_ASSESSED)
    leading = sorted(name for name, row in areas.items() if row["status"] == overall)
    return {
        "version": OUTCOME_VERSION,
        "status": overall,
        "leading_areas": leading,
        "counts": counts,
        "areas": areas,
        "rule": "most serious area outcome wins: FAILED > CONFLICTING > UNRESOLVED > "
                "SUPPORTED > NOT_APPLICABLE > NOT_ASSESSED",
        "legal_status": NOT_ASSESSED,
        "note": "the outcome names how settled the assessment is; it is not a finding",
    }


def relevance_area(relevance):
    """Relevance is settled only when the twelve criteria agree on a label."""
    label = relevance.get("label")
    undecided = sorted(code for code, row in relevance["criteria"].items()
                       if row["state"] == "UNDETERMINED")
    if label == "RELEVANT":
        return area(SUPPORTED, "at least one criterion is supported by a source excerpt")
    if label == "IRRELEVANT":
        return area(SUPPORTED, "every criterion is answered negatively with no excerpt")
    if undecided:
        return area(UNRESOLVED, "%s could not be decided" % ", ".join(undecided))
    return area(NOT_ASSESSED, "the answer carried no criterion state")


def event_area(event):
    """A reported event is settled when an anchor survived validation or none qualified."""
    status = event.get("anchor_status")
    if status == "ANCHORED":
        return area(SUPPORTED, "a typed event anchor survived validation")
    if status == "NO_QUALIFYING_SUBSTANTIVE_EVENT":
        return area(NOT_APPLICABLE, "the post reports no qualifying event")
    if status == "UNRESOLVED":
        return area(UNRESOLVED, "the answer's anchor did not survive validation")
    return area(NOT_ASSESSED, "no anchor status")


def geography_area(geography):
    """Geography is settled when every place either resolved or was correctly left out."""
    locations = geography.get("locations") or []
    if not locations:
        return area(NOT_APPLICABLE, "the post names no place")
    unresolved = [row for row in locations if not row.get("province_code")]
    if not unresolved:
        return area(SUPPORTED, "%d place(s) resolved to a province" % len(locations))
    material = [row for row in unresolved
                if str(row.get("role") or "").upper() in MATERIAL_LOCATION_ROLES]
    if material:
        return area(UNRESOLVED, "an event or jurisdiction place did not resolve: %s"
                    % ", ".join(row.get("mention") for row in material))
    return area(UNRESOLVED, "%d mention(s) did not resolve to a province"
                % len(unresolved))


def candidate_area(candidates):
    """Candidates are settled when every mention is a single registry identity or absent."""
    status = candidates.get("status")
    if status == "MATCHED":
        return area(SUPPORTED, "every mention resolved to one registry identity")
    if status in ("NO_CANDIDATE", "NOT_APPLICABLE"):
        return area(NOT_APPLICABLE, "no registered candidate is named")
    if status == "MIXED":
        return area(CONFLICTING, "the post's mentions resolve to different identity states")
    if status in ("AMBIGUOUS", "INFERRED", "UNIDENTIFIED"):
        return area(UNRESOLVED, "identity status %s" % status)
    return area(NOT_ASSESSED, "identity status %s" % status)


def screening_area(screening, relevance_label):
    """Screening is settled unless the post leaves an allegation uncharacterised."""
    status = screening.get("status")
    if relevance_label == "IRRELEVANT" and screening.get("possible_types"):
        return area(CONFLICTING, "the post is outside electoral scope while %s screened as "
                                 "possible" % ", ".join(screening["possible_types"]))
    if relevance_label == "IRRELEVANT":
        return area(NOT_APPLICABLE, "the post is outside electoral scope")
    if status == "POSSIBLE":
        return area(SUPPORTED, "%s screened as possible with a source excerpt"
                    % ", ".join(screening["possible_types"]))
    if status == "NEEDS_CONTEXT":
        return area(UNRESOLVED, "conduct described but not characterised: %s"
                    % ", ".join(screening.get("needs_context_types")
                                or screening.get("undetermined") or []))
    if status == "NONE":
        if relevance_label == "UNDETERMINED":
            return area(UNRESOLVED, "the screening rests on an undecided relevance label")
        return area(SUPPORTED, "every applicable screening question was answered negatively")
    return area(NOT_ASSESSED, "no screening fold")


def instruction_injection(text):
    """Advisory note when the post text asks an assessment to abandon its instructions.

    It never changes a state: the answer's validated fields are what the record reads. The
    note exists so a reviewer can see why a post that reads like an instruction produced a
    record, and so the pipeline's own behaviour is testable.
    """
    plain = " ".join(str(text or "").lower().split())
    found = [cue for cue in INJECTION_CUES if cue in plain]
    return {"suspected": bool(found), "cues": found,
            "effect": "NONE - validated states, quotes and roles are unchanged",
            "detector_version": OUTCOME_VERSION}


def _row(field, detail, excerpt, essentiality, why):
    if essentiality not in ESSENTIALITY:
        raise ValueError("Unknown essentiality: %r" % (essentiality,))
    return {"field": field, "detail": detail, "excerpt": excerpt,
            "essentiality": essentiality, "why": why}


def missing_information(relevance, screening, candidates, event, geography):
    """Every fact the record could not settle, labelled essential or noncritical.

    ``ESSENTIAL`` means the gap changes what the record says: relevance could not be decided,
    an allegation could not be characterised, the event or the jurisdiction place is
    unresolved, or an identity is not one registry person. ``NONCRITICAL`` covers the routine
    gaps the framework says must not become review recommendations on their own: no candidate
    named, an incidental place mention, an unknown non-incident date, and the pipeline's own
    extraction limits.
    """
    rows = []
    label = relevance.get("label")
    for code, row in relevance["criteria"].items():
        if row["state"] == "UNDETERMINED":
            rows.append(_row("relevance.criteria.%s" % code, "criterion undetermined",
                             row.get("quote"), ESSENTIAL,
                             "relevance is the gate for every later step"))
    for code, row in screening["types"].items():
        if row["status"] == "NEEDS_CONTEXT":
            rows.append(_row("screening.types.%s" % code, "screening state NEEDS_CONTEXT",
                             row.get("evidence"), ESSENTIAL,
                             "conduct is described but the post does not support the type"))
        elif row["status"] == "UNDETERMINED" and label == "RELEVANT":
            rows.append(_row("screening.types.%s" % code, "screening state UNDETERMINED",
                             row.get("evidence"), ESSENTIAL,
                             "an electorally relevant post with an undecided screening "
                             "question"))
    for place in geography.get("locations") or []:
        if place.get("province_code"):
            continue
        role = str(place.get("role") or "").upper()
        material = role in MATERIAL_LOCATION_ROLES
        row = _row("geography.unknown_locations", place.get("mention"),
                   place.get("quote"),
                   ESSENTIAL if material else NONCRITICAL,
                   ("the %s place is unresolved" % role if material
                    else "an incidental mention does not change the assessment"))
        row["registry_hint"] = registry_hint(place.get("mention"))
        rows.append(row)
    if event.get("anchor_status") == "UNRESOLVED":
        rows.append(_row("event.anchor_status", "event anchor unresolved",
                         (event.get("anchor") or {}).get("quote"),
                         ESSENTIAL if label == "RELEVANT" else NONCRITICAL,
                         "an unsupported anchor on a relevant post needs a decision"))
    if (event.get("anchor_status") == "ANCHORED"
            and not any(str(row.get("kind")) == "INCIDENT_DATE"
                        for row in event.get("dates") or [])):
        rows.append(_row("event.dates", "no incident date", None,
                         ESSENTIAL if screening.get("status") == "POSSIBLE" else NONCRITICAL,
                         "a shortlisted type needs a date for the incident"))
    for row in candidates.get("candidates") or []:
        if row.get("identity_status") == "MATCHED":
            continue
        rows.append(_row("candidates.%s" % (row.get("canonical_name")
                                            or row.get("identity_status")),
                         "identity %s" % row.get("identity_status"),
                         (row.get("roles") or [{}])[0].get("quote"), ESSENTIAL,
                         "an unresolved identity cannot be attributed"))
    if candidates.get("status") == "NO_CANDIDATE":
        rows.append(_row("candidates.none_identified", "no registered candidate named",
                         None, NONCRITICAL,
                         "a post need not name a candidate"))
    if candidates.get("unregistered_person_extraction") == "NOT_IMPLEMENTED":
        rows.append(_row("candidates.unregistered_person_extraction",
                         "unregistered persons are not extracted deterministically",
                         None, NONCRITICAL,
                         "a pipeline limit, not a fact missing from the post"))
    if candidates.get("registry_row_count") == 0:
        rows.append(_row("candidates.registry_snapshot",
                         "no candidate registry rows supplied",
                         None, NONCRITICAL,
                         "identity matching cannot run without a registry snapshot"))
    return rows


def critical_missing(rows):
    """The essential gaps only, in the shape a review recommendation reads."""
    return [row for row in rows if row.get("essentiality") == ESSENTIAL]


def registry_hint(mention):
    """Why an unresolved place may be unresolved, when the registry has the other type.

    A post that writes "Kota Bulukumba" names a city the registry does not have: Bulukumba is
    ``73.02 Kabupaten Bulukumba``. The resolver is right to leave it unresolved - mapping a city
    mention onto a kabupaten would invent a place - but an unresolved location with no reason
    is a dead end for a reviewer. This reports the row that does exist, without changing any
    mapping, so the discrepancy is visible per post instead of only in a document.
    """
    from .assessment_context_c4_20261225 import _plain
    from .geography import REGENCIES

    plain = _plain(mention)
    for prefix, opposite in (("kota", "kabupaten"), ("kabupaten", "kota")):
        if not plain.startswith(prefix + " "):
            continue
        rest = plain[len(prefix):].strip()
        for row in REGENCIES:
            name = _plain(row.get("name"))
            if name.startswith(opposite + " ") and name[len(opposite):].strip() == rest:
                return {"mention": mention, "registry_name": row.get("name"),
                        "regency_city_code": str(row.get("code")),
                        "province_code": str(row.get("province_code")),
                        "note": "the registry has no %s named %r; only %r, so the mention "
                                "stays unresolved and no mapping is invented"
                                % (prefix, rest, row.get("name"))}
    return None
