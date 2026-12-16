"""Read-only internal routing eligibility; never publishes or dispatches evidence.

Identity is campaign + result. Consumers must use the latest decision snapshot
and recompute completeness from current effective, authorized case data.
"""
from .inbox_gate_integrity import audit_payload, officer_decision_is_current


UNDETERMINED_OFFICER_VALUES = frozenset(("UNABLE_TO_DETERMINE", "UNCERTAIN", "INSUFFICIENT_INFORMATION"))


def officer_undetermined(relevance, violation):
    return (isinstance(relevance, str) and relevance in UNDETERMINED_OFFICER_VALUES) or (
        relevance == "RELEVANT" and isinstance(violation, str) and violation in UNDETERMINED_OFFICER_VALUES)


def additional_violation_missing_group(completeness):
    """Exactly one mandatory field group must be complete for additional insights."""
    jurisdiction = bool(completeness.get("country") and completeness.get("province"))
    parties = bool(completeness.get("involved_party"))
    if jurisdiction == parties:
        return None
    return "involved_parties" if jurisdiction else "incident_jurisdiction"


def evaluate_eligibility(campaign_id, result_id, decision, *, current=False,
                         operational_complete=False, qa_only=False):
    decision = decision if isinstance(decision, dict) else {}
    relevance = decision.get("election_relevance")
    violation = decision.get("violation_assessment")
    relevant_decision = bool(current and relevance == "RELEVANT"
                             and violation in ("NON_VIOLATION", "POTENTIAL_VIOLATION"))
    operations = bool(relevant_decision and violation == "POTENTIAL_VIOLATION"
                      and operational_complete)
    reputation = bool(relevant_decision and (violation == "NON_VIOLATION" or operations))
    if not decision:
        reason = "NOT_REVIEWED"
    elif not current:
        reason = "STALE_DECISION"
    elif relevance == "NOT_RELEVANT":
        reason = "NOT_RELEVANT"
    elif officer_undetermined(relevance, violation):
        reason = "UNABLE_TO_DETERMINE"
    elif not relevant_decision:
        reason = "PENDING_DECISION"
    elif violation == "POTENTIAL_VIOLATION" and not operations:
        reason = "OPERATIONAL_INFORMATION_INCOMPLETE"
    else:
        reason = "ELIGIBLE"
    # Campaign 9 is reserved for controlled QA. Never rely solely on a caller
    # supplying the QA flag.
    simulation = bool(qa_only or str(campaign_id) == "9")
    return {
        "case_key": f"{campaign_id}:{result_id}",
        "campaign_id": str(campaign_id), "result_id": str(result_id),
        "reason": reason, "qa_simulation": simulation,
        "eligibility": {"electoral_operations": operations, "reputation": reputation},
        "operational_eligibility": {
            "electoral_operations": operations and not simulation,
            "reputation": reputation and not simulation,
        },
        "automatic_publication": False,
        "dispatch_performed": False,
    }


def is_routing_qa(campaign, source):
    """Recognize reserved campaign identities and synthetic evidence even if relinked."""
    from .inbox_human_corrections import PILOT_QA_CAMPAIGN_NAME, PILOT_QA_PROVIDER, PILOT_QA_SOURCE_PREFIX
    return bool(str(campaign.id) == "9"
                or getattr(campaign, "name", "") == PILOT_QA_CAMPAIGN_NAME
                or getattr(source, "provider", None) == PILOT_QA_PROVIDER
                or str(getattr(source, "provider_result_id", "") or "").startswith(PILOT_QA_SOURCE_PREFIX))


def latest_snapshot_eligibility(campaign, source, event, *, operational_complete=False):
    payload = audit_payload(event)
    result = evaluate_eligibility(
        campaign.id, source.id, payload.get("decision"),
        current=bool(event and officer_decision_is_current(payload, source)),
        operational_complete=operational_complete,
        qa_only=bool(payload.get("qa_audit_only") or is_routing_qa(campaign, source)),
    )
    result["decision_revision"] = event.id if event else 0
    return result



def _structured(value, expected_type):
    import json
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return expected_type()
    return value if isinstance(value, expected_type) else expected_type()


def _present(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip().lower() not in (
        "unknown", "unavailable", "not available", "n/a", "none", "null", "-", "—",
    )


def operational_completeness(fields):
    """Require explicit effective country, province and a named party with role/type."""
    fields = fields if isinstance(fields, dict) else {}

    def effective(key):
        field = fields.get(key)
        if not isinstance(field, dict) or field.get("mode") == "UNAVAILABLE":
            return None
        return field.get("effective")

    jurisdiction = _structured(effective("incident_jurisdiction"), dict)
    country = _present(jurisdiction.get("country"))
    province = _present(jurisdiction.get("province"))
    party = False
    for key in ("candidate_names", "political_parties", "organizations"):
        for row in _structured(effective(key), list):
            if isinstance(row, dict) and _present(row.get("name") or row.get("label")) and _present(row.get("role") or row.get("type")):
                party = True
    return {
        "country": country, "province": province, "involved_party": party,
        "complete": country and province and party,
    }


def resolve_operational_completeness(db, campaign, source):
    """Use persisted case-specific fields, never unsaved frontend state or AI guesses."""
    from .inbox_gate_real_qa_v1867 import is_qa_campaign
    if not is_qa_campaign(campaign):
        if is_routing_qa(campaign, source):
            return {"resolved": False, "basis": "QA_RESERVED", **operational_completeness({})}
        snapshot = operational_fields(db, campaign, source)
        return {"resolved": True, "basis": "OPERATIONAL_OFFICER_FIELDS",
                **operational_completeness(snapshot["fields"])}
    from .inbox_human_corrections import _latest_assessment
    from .inbox_human_full_review_v1868 import full_projection
    assessment = _latest_assessment(db, campaign.id, source.id)
    if assessment is None:
        return {"resolved": False, "basis": "ASSESSMENT_NOT_AVAILABLE",
                **operational_completeness({})}
    projection = full_projection(db, campaign.id, source.id, assessment, source)
    if projection.get("history_truncated"):
        return {"resolved": False, "basis": "FIELD_HISTORY_TRUNCATED",
                **operational_completeness({})}
    return {"resolved": True, "basis": "QA_EFFECTIVE_FIELDS",
            **operational_completeness(projection.get("fields"))}


OPERATIONAL_FIELDS = ("incident_jurisdiction", "candidate_names", "political_parties", "organizations")
OPERATIONAL_ACTION = "GATE1_OPERATIONAL_ROUTING_FIELDS"


def operational_fields(db, campaign, source):
    """One latest full snapshot per case; never read QA events."""
    from .models import AuditEvent
    from .inbox_gate_integrity import GATE1_AUDIT_SUBJECT, source_integrity_digest
    if campaign.id == 9:
        raise ValueError("QA campaign is reserved")
    event = (db.query(AuditEvent).filter_by(subject_type=GATE1_AUDIT_SUBJECT,
             subject_id=f"{campaign.id}:{source.id}", action=OPERATIONAL_ACTION)
             .order_by(AuditEvent.id.desc()).first())
    return operational_fields_from_event(event, source)


def operational_fields_from_event(event, source):
    """Shared snapshot validation for single-case and batched consumers."""
    from .inbox_gate_integrity import source_integrity_digest
    payload = audit_payload(event)
    valid = bool(event and payload.get("source_integrity_digest") == source_integrity_digest(source)
                 and payload.get("qa_audit_only") is False)
    snapshot = payload.get("snapshot") if valid else {}
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    return {"revision": event.id if event else 0, "stale": bool(event and not valid),
            "fields": {key: {"effective": snapshot.get(key, ""), "mode": "CORRECTED" if key in snapshot else "ORIGINAL"} for key in OPERATIONAL_FIELDS}}


def save_operational_fields(db, officer, campaign, source, body, user):
    import json
    from datetime import datetime, timezone
    from fastapi import HTTPException
    from .models import AuditEvent
    from .inbox_gate_integrity import GATE1_AUDIT_SUBJECT, source_integrity_digest
    from .inbox_human_corrections import _lock_current_source, _latest_assessment
    if is_routing_qa(campaign, source):
        raise HTTPException(403, "QA campaign or synthetic source is reserved")
    source = _lock_current_source(db, officer, source)
    assessment = _latest_assessment(db, campaign.id, source.id)
    digest = source_integrity_digest(source)
    if assessment is None or assessment.id != body.expected_assessment_id or digest != body.expected_source_digest:
        raise HTTPException(409, "Review snapshot changed; refresh")
    old = operational_fields(db, campaign, source)
    if old["revision"] != body.expected_revision:
        raise HTTPException(409, "Field changes conflict; refresh")
    if len(body.reason.strip()) < 10:
        raise HTTPException(422, "Review reason required")
    snapshot = {key: value["effective"] for key, value in old["fields"].items()}
    changes = []
    seen = set()
    for entry in body.fields:
        key = entry.field
        if key not in OPERATIONAL_FIELDS or key in seen:
            raise HTTPException(422, "Unsupported or duplicate operational field")
        seen.add(key)
        if entry.mode not in ("CORRECTED", "SUPPLEMENTED", "UNAVAILABLE") or len(entry.field_reason.strip()) < 10:
            raise HTTPException(422, "Valid correction mode and reason required")
        if entry.mode == "UNAVAILABLE":
            value = {} if key == "incident_jurisdiction" else []
        else:
            try:
                value = json.loads(entry.value)
            except (TypeError, ValueError):
                raise HTTPException(422, "Invalid structured field")
        if key == "incident_jurisdiction":
            if not isinstance(value, dict) or any(k not in ("country","province","city","district","specific_location") or not isinstance(v,str) or len(v)>500 for k,v in value.items()):
                raise HTTPException(422, "Invalid jurisdiction")
        elif not isinstance(value,list) or any(not isinstance(row,dict) or not _present(row.get("name")) or not _present(row.get("role") or row.get("type")) or any(k not in ("name","role","type","notes") or not isinstance(v,str) or len(v)>500 for k,v in row.items()) for row in value):
            raise HTTPException(422, "Invalid involved parties")
        normalized = json.dumps(value, ensure_ascii=False, sort_keys=True)
        if normalized != snapshot[key]:
            changes.append({"field":key,"previous":snapshot[key],"value":normalized,
                            "field_reason":entry.field_reason.strip(),"correction_basis":entry.correction_basis,
                            "verification":"UNVERIFIED"})
            snapshot[key] = normalized
    if not changes:
        raise HTTPException(422, "No field changes")
    event = AuditEvent(subject_type=GATE1_AUDIT_SUBJECT,subject_id=f"{campaign.id}:{source.id}",
        action=OPERATIONAL_ACTION,actor_id=str(user.id),actor_name=str(officer.get("name") or "")[:255],
        changes_json=json.dumps({"campaign_id":campaign.id,"result_id":source.id,"snapshot":snapshot,
            "fields":changes,"reason":body.reason.strip(),"source_integrity_digest":digest,
            "assessment_id":assessment.id,"previous_revision":old["revision"],"qa_audit_only":False,
            "original_source_preserved":True,"automatic_publication":False},ensure_ascii=False),
        occurred_at=datetime.now(timezone.utc).isoformat())
    db.add(event)
    db.commit()
    return {"saved":True,"revision":event.id,"fields_saved":len(changes),"qa_audit_only":False,"automatic_publication":False}


VALID_SENTIMENTS = frozenset(("POSITIVE", "NEUTRAL", "NEGATIVE"))


def reputation_sentiment(assessment, correction, qa_projection=None):
    """Preserve unknown sentiment rather than silently counting it as neutral."""
    def label(value):
        value = str(value or "").strip().upper()
        return value if value in VALID_SENTIMENTS else None
    qa = qa_projection or {}
    if qa.get("sentiment_basis") == "QA_OFFICER_OVERRIDE" and label(qa.get("effective_sentiment")):
        return {"label": label(qa["effective_sentiment"]), "basis": "QA_OFFICER_OVERRIDE",
                "correction_revision": qa.get("qa_sentiment_event")}
    if correction is not None and label(correction.sentiment):
        return {"label": label(correction.sentiment), "basis": "OFFICER_CORRECTION",
                "correction_revision": correction.id}
    ai = label(getattr(assessment, "sentiment", None))
    return {"label": ai or "UNCLASSIFIED", "basis": "SAVED_ASSESSMENT" if ai else "UNCLASSIFIED",
            "assessment_id": getattr(assessment, "id", None)}


def resolve_reputation_sentiment(db, campaign, source):
    """Bounded latest-row reads for a single authorized campaign/source pair."""
    from .models import EvidenceAssessment
    from .inbox_human_corrections import _latest_sentiment
    from .inbox_gate_real_qa_v1867 import projection
    assessment = (db.query(EvidenceAssessment)
                  .filter_by(campaign_id=campaign.id, result_id=source.id)
                  .order_by(EvidenceAssessment.assessment_version.desc(), EvidenceAssessment.id.desc()).first())
    correction = _latest_sentiment(db, campaign.id, source.id)
    qa = projection(db, campaign.id, source.id, assessment, correction, source) if campaign.id == 9 else None
    return reputation_sentiment(assessment, correction, qa)
