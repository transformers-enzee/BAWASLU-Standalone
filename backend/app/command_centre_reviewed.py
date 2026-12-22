"""Bounded read-only Command Centre: saved relevant assessments plus Officer Decisions.

Direct monitoring reuses the legacy Inbox assessment population, never bypasses
review-required signals, and never labels AI-only records as reviewed cases.
No QA simulations, writes, or paid provider calls.
A cap breach returns unavailable totals instead of misleading partial counts.
"""
from collections import Counter
from hashlib import sha256
from datetime import date, datetime, timezone, timedelta
from sqlalchemy import String, cast, func, literal, tuple_, and_, or_, case
from sqlalchemy.orm import load_only, aliased
from fastapi import HTTPException
from .access import allowed
from .models import AuditEvent, CampaignEvidence, MonitoringCampaign, SocialListeningResult, EvidenceAssessment, EvidenceReview
from .officer_sentiment import OfficerSentimentCorrection
from .socialcrawl import _result_in_scope
from .inbox_gate_integrity import GATE1_AUDIT_SUBJECT, INFORMATION_SOURCE_FIELDS, review_projection, audit_payload
from .geography import province_code_for
from .command_centre_executive import empty_briefing, add_briefing_record, finish_briefing, source_theme_matches
from . import command_centre_semantic as semantic
from . import electoral_ai_briefing as electoral_ai
from . import command_centre_bawaslu as bawaslu
from . import bawaslu_reputation_ai as reputation_ai
from . import bawaslu_ai_briefing as bawaslu_ai
from .command_centre_saved_briefing import inspect_saved, empty_saved, add_saved, source_quote
from .command_centre_regional_context import add_regional, finish_regional
from .command_centre_situation import empty_situation, add_situation, finish_situation
from .intelligence_assessment_v11 import project_assessment, PRELIMINARY_MODELS, OPERATIONS, OPERATIONS_TOPICS
from .inbox_gate1_attention_v1882 import attention_reasons
from .inbox_radar import _normalized_platform
from .inbox_provinces import matching_source_provinces
from .inbox_publication_gate import (
    OPERATIONAL_ACTION, is_routing_qa, latest_snapshot_eligibility,
    operational_fields_from_event, operational_completeness, additional_violation_missing_group, _structured, reputation_sentiment,
)

MAX_CAMPAIGNS = 1000
MAX_REVIEWED_PAIRS = 2000
BATCH = 100
AUDIT_PAGE = 100
DECISION_ACTION = "GATE1_UNIFIED_OFFICER_DECISION"


WIB = timezone(timedelta(hours=7))


def publication_day(value, *, wib=False):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(WIB if wib else timezone.utc).date()
    except (ValueError, TypeError):
        return None


def date_bounds(date_from, date_to):
    try:
        start = date.fromisoformat(date_from) if date_from else None
        end = date.fromisoformat(date_to) if date_to else None
    except ValueError:
        raise HTTPException(422, "Invalid publication date range")
    if start and end and start > end:
        raise HTTPException(422, "Invalid publication date range")
    return start, end


def classify_pair(campaign, source, decision, field_event=None):
    if is_routing_qa(campaign, source):
        return None
    route = latest_snapshot_eligibility(campaign, source, decision)
    fields = {}
    if route["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
        fields = operational_fields_from_event(field_event, source)["fields"]
        route = latest_snapshot_eligibility(
            campaign, source, decision,
            operational_complete=operational_completeness(fields)["complete"])
    if not route["operational_eligibility"]["reputation"]:
        return None
    jurisdiction = _structured(fields.get("incident_jurisdiction", {}).get("effective"), dict)
    return {"case_key": route["case_key"], "operations": route["operational_eligibility"]["electoral_operations"],
            "province": jurisdiction.get("province") if route["operational_eligibility"]["electoral_operations"] else None,
            "city": jurisdiction.get("city") if route["operational_eligibility"]["electoral_operations"] else None,
            "correction_basis": (audit_payload(decision).get("decision") or {}).get("correction_basis") or "",
            "violation_assessment": (audit_payload(decision).get("decision") or {}).get("violation_assessment") or ""}


def direct_intelligence(campaign, source, assessment, *, decision_exists=False,
                        review_state=None, legacy_flag=None, electoral_workspace=False):
    """Reuse saved relevance and topic routing; do not bypass human review.

    Any unified decision (including stale or pending) takes precedence over
    AI-only monitoring. Legacy flags requiring examination also block direct
    routing. Existing V1.1 screening remains the conservative compatibility gate
    until the coordinated two-layer assessment contract is activated.
    """
    if decision_exists or assessment is None or is_routing_qa(campaign, source):
        return None
    if legacy_flag in ("FLAG_CONFIRMED", "FURTHER_INVESTIGATION"):
        return None
    projection = project_assessment(assessment, source.text_content)
    if (projection["relevance"] not in ("RELEVANT", "HIGHLY_RELEVANT")
            or projection["requires_human_review"]
            or projection["violation_screening"] not in
               ("NO_POTENTIAL_VIOLATION_IDENTIFIED", "NOT_APPLICABLE")):
        return None
    state = review_state or {}
    if state.get("information_review_status") in ("HELD", "REVALIDATION_REQUIRED", "EXCLUDED"):
        return None
    if attention_reasons({"action": "CHECK_RELEVANT_EVIDENCE",
                          "relevance": projection["relevance"],
                          "relevance_confidence": assessment.relevance_confidence},
                         state, source, assessment, campaign.id):
        return None
    topics = _structured(assessment.topic_labels_json, list)
    concerns = _structured(assessment.public_concern_signals_json, list)
    # Same non-violation perspectives as the previous Smart Radar feed:
    # explicit institutional topics and public concerns inform Reputation;
    # electoral topics and ordinary election discussion inform Operations.
    reputation = "BAWASLU Reputation" in topics or bool(concerns)
    operations = ("Electoral Operations" in topics or
                  ("BAWASLU Reputation" not in topics and not concerns))
    # The dedicated electoral workspace uses every explicitly classified electoral
    # topic, including mixed electoral + reputation assessments, not just the
    # literal "Electoral Operations" tag. The established review gate still applies.
    if electoral_workspace:
        operations = OPERATIONS in projection["categories"]
    return {"operations": operations, "reputation": reputation}


def ai_priority_signals(assessment, source, *, state=None, legacy_flag=None):
    """Strong saved screening leads, NOT verified violations or publication.
    
    Production stores relevance confidence but no separate calibrated violation
    confidence. Require HIGH relevance plus an explicit, source-anchored
    concrete violation/incident signal. Never use mere keywords, urgency,
    generic discussion, low confidence, or override a human disposition.
    """
    if assessment is None or legacy_flag in ("FLAG_DISMISSED", "FLAG_CONFIRMED", "FURTHER_INVESTIGATION"):
        return []
    if (state or {}).get("information_review_status") in ("HELD", "REVALIDATION_REQUIRED", "EXCLUDED"):
        return []
    if str(getattr(assessment,"relevance_confidence","") or "").upper() != "HIGH":
        return []
    projection = project_assessment(assessment, source.text_content)
    if (projection["relevance"] not in ("RELEVANT","HIGHLY_RELEVANT")
            or projection["violation_screening"] != "POTENTIAL_VIOLATION"
            or any(reason != "POTENTIAL_VIOLATION_REVIEW_REQUIRED" for reason in projection["review_reasons"])):
        return []
    signals = []
    for raw in _structured(assessment.potential_issue_signals_json,list)[:8]:
        if not isinstance(raw,dict):
            continue
        kind = raw.get("signal_type")
        category_id = raw.get("category_id")
        quote = source_quote(raw.get("evidence_quote"),str(source.text_content or ""))
        if (type(category_id) is not int or category_id <= 0 or not quote or len(quote)<20
                or raw.get("signal_provenance") in ("KEYWORD_SCREENING","LEGACY_MISSING_TYPE")
                or raw.get("legal_violation_confirmed") is True):
            continue
        if kind == "POTENTIAL_VIOLATION":
            actor = str(raw.get("alleged_actor") or "").strip()
            activity = str(raw.get("alleged_activity") or "").strip()
            # The production worker already validated actor attribution;
            # require that explicit saved provenance and source grounding.
            if (raw.get("attribution_status") != "SOURCE_ALLEGATION_UNVERIFIED"
                    or len(actor)<3 or len(activity)<4 or actor.casefold() not in quote.casefold()):
                continue
            signals.append({"category_id":category_id,"signal_type":kind,"quote":quote,
                            "alleged_actor":actor[:160],"alleged_activity":activity[:160]})
        elif kind == "REPORTED_INCIDENT" and raw.get("signal_provenance") == "AI_REPORTED_INCIDENT":
            explanation = str(raw.get("explanation") or "").strip()
            if explanation and raw.get("time_context") in ("CURRENT","HISTORICAL","UNKNOWN"):
                signals.append({"category_id":category_id,"signal_type":kind,"quote":quote,
                                "description":explanation[:400],"time_context":raw["time_context"]})
    return signals


def latest_information_events(db, keys):
    if not keys:
        return {}
    latest = (db.query(func.max(AuditEvent.id).label("event_id"))
        .filter(AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                AuditEvent.action == "GATE1_INFORMATION_DECISION",
                AuditEvent.subject_id.in_(keys))
        .group_by(AuditEvent.subject_id).subquery())
    return {e.subject_id:e for e in db.query(AuditEvent).options(load_only(
        AuditEvent.id, AuditEvent.subject_id, AuditEvent.changes_json,
        AuditEvent.actor_id, AuditEvent.occurred_at
    )).join(latest, AuditEvent.id == latest.c.event_id).all()}


def latest_legacy_flags(db, pairs):
    """Same latest source-level flag precedence as campaignIntelligenceInbox."""
    if not pairs:
        return {}
    ranked = (db.query(EvidenceReview.id.label("review_id"),
        EvidenceAssessment.campaign_id.label("campaign_id"),
        EvidenceAssessment.result_id.label("result_id"),
        func.row_number().over(
            partition_by=(EvidenceAssessment.campaign_id, EvidenceAssessment.result_id),
            order_by=(EvidenceReview.created_at.desc(), EvidenceReview.id.desc())
        ).label("position"))
        .join(EvidenceAssessment, EvidenceReview.assessment_id == EvidenceAssessment.id)
        .filter(tuple_(EvidenceAssessment.campaign_id, EvidenceAssessment.result_id).in_(pairs),
                EvidenceReview.decision.in_(("FLAG_CONFIRMED", "FLAG_DISMISSED", "FURTHER_INVESTIGATION")))
        .subquery())
    rows = (db.query(ranked.c.campaign_id, ranked.c.result_id, EvidenceReview.decision)
        .join(EvidenceReview, EvidenceReview.id == ranked.c.review_id)
        .filter(ranked.c.position == 1).all())
    return {(r.campaign_id, r.result_id): r.decision for r in rows}


def unavailable_summary(reason):
    return {"complete": False, "reason": reason, "operations": None, "reputation": None,
            "counting_unit": "CAMPAIGN_SOURCE_PAIR", "paid_provider_called": False}


def latest_pair_rows(db, model, pairs, assessment=False):
    if not pairs:
        return {}
    ordering = (model.assessment_version.desc(), model.id.desc()) if assessment else (model.id.desc(),)
    ranked = (db.query(model.id.label("row_id"), func.row_number().over(
        partition_by=(model.campaign_id, model.result_id), order_by=ordering).label("position"))
        .filter(tuple_(model.campaign_id, model.result_id).in_(pairs)).subquery())
    columns = [model.id, model.campaign_id, model.result_id, model.sentiment]
    if assessment:
        columns += [model.assessment_version, model.model_version, model.relevance_label,
                    model.relevance_confidence, model.topic_labels_json,
                    model.potential_issue_signals_json, model.public_concern_signals_json,
                    model.geographic_signals_json, model.player_summaries_json,
                    model.attention_assessment_json, model.sentiment_explanation]
    rows = db.query(model).options(load_only(*columns)).join(
        ranked, model.id == ranked.c.row_id).filter(ranked.c.position == 1).all()
    return {(row.campaign_id, row.result_id): row for row in rows}


def saved_labels(assessment):
    """Only stored annotations; never invent a topic or concern from counts."""
    def clean(value):
        return " ".join(value.split())[:160] if isinstance(value, str) else ""
    topics = sorted({clean(v) for v in _structured(getattr(assessment, "topic_labels_json", None), list) if clean(v)})
    concerns = sorted({clean(v.get("concern")) for v in
                       _structured(getattr(assessment, "public_concern_signals_json", None), list)
                       if isinstance(v, dict) and clean(v.get("concern"))})
    return topics, concerns


def reputation_monitoring_stage(assessment, source, state, direct):
    """Institutional monitoring is not the operational publication gate.

    The older OpenAI *topic classifier* already saved a real topic label,
    although its output is preliminary for violation screening. Accept only
    a relevant, explicit reputation classification here; provider-only pending
    jobs, held/stale/excluded evidence and absent source text remain excluded.
    The caller still enforces authorized scope and current human decisions.
    """
    if assessment is None or not str(source.text_content or "").strip():
        return None
    if str(assessment.relevance_label or "").upper() not in ("RELEVANT", "HIGHLY_RELEVANT"):
        return None
    topics, _ = saved_labels(assessment)
    if "BAWASLU Reputation" not in topics:
        return None
    if state.get("information_review_status") in ("HELD", "REVALIDATION_REQUIRED", "EXCLUDED"):
        return None
    model = str(assessment.model_version or "").upper()
    if model == "PRISM_OPENAI_TOPIC_CLASSIFIER":
        return "AI_TOPIC_CLASSIFIED"
    if model in PRELIMINARY_MODELS:
        return None
    # Violation screening or review triage concerns do not erase an explicit
    # institutional discussion. Expose these as unverified, not officer results.
    return "SAVED_AI_MONITORING" if direct and direct["reputation"] else "AI_REVIEW_REQUIRED"


def direct_exclusion(assessment, source, state, legacy_flag):
    if assessment is None:
        return "NO_SAVED_ASSESSMENT"
    if str(assessment.model_version or "").upper() in PRELIMINARY_MODELS:
        return "PRELIMINARY_ASSESSMENT"
    projection = project_assessment(assessment, source.text_content)
    if projection["relevance"] not in ("RELEVANT", "HIGHLY_RELEVANT"):
        return "RELEVANCE_" + (projection["relevance"] if projection["relevance"] in
                               ("IRRELEVANT", "UNCERTAIN", "UNASSESSED") else "OTHER")
    if state.get("information_review_status") in ("HELD", "REVALIDATION_REQUIRED", "EXCLUDED"):
        return "HELD_STALE_OR_EXCLUDED"
    if legacy_flag in ("FLAG_CONFIRMED", "FURTHER_INVESTIGATION"):
        return "LEGACY_FLAG_REVIEW_REQUIRED"
    if projection["requires_human_review"]:
        return "ASSESSMENT_REVIEW_REQUIRED"
    if projection["violation_screening"] not in ("NO_POTENTIAL_VIOLATION_IDENTIFIED", "NOT_APPLICABLE"):
        return "SCREENING_UNDETERMINED"
    return "OTHER_REVIEW_REQUIRED"


def matches_record(record, region="", topic="", detail_kind="", detail_key="", region_basis="either"):
    def same_province(a, b):
        return bool(a and b and (a == b or (province_code_for(a) and province_code_for(a) == province_code_for(b))))
    if region and not (same_province(region, record["province"]) and region_basis != "mention"
                       or any(same_province(region, p) for p in record["mentions"]) and region_basis != "jurisdiction"):
        return False
    if topic and topic not in record.get("filter_topics", record["topics"]):
        return False
    if not detail_kind:
        return True
    if detail_kind == "all":
        return True
    if detail_kind == "group":
        return any(g["id"] == detail_key for g in record.get("groups", []))
    if detail_kind == "topic":
        return detail_key in record["topics"]
    if detail_kind == "concern":
        return detail_key in record["concerns"]
    if detail_kind == "mention":
        return detail_key in record["mentions"]
    if detail_kind in ("province", "platform", "date", "sentiment"):
        return record[detail_kind] == detail_key
    return False


def evidence_groups(record, view):
    """Stored labels, not new incident clusters or claims of risk.
    Operations uses the officer's effective correction basis for potential violations.
    Other records use saved topics/concerns; labels may overlap.
    """
    if view == "operations" and record.get("reviewed") and record.get("violation_assessment") == "POTENTIAL_VIOLATION":
        labels = [record.get("correction_basis") or "UNSPECIFIED_OFFICER_BASIS"]
        kind, basis = "verify", "OFFICER_CORRECTION_BASIS"
    else:
        concerns = record.get("concerns", []) if view == "reputation" else []
        labels = concerns or [t for t in record.get("topics", []) if t not in ("Electoral Operations", "BAWASLU Reputation")]
        kind, basis = "monitor", "SAVED_AI_CONCERN" if concerns else "SAVED_AI_TOPIC"
        if not labels and view == "operations" and record.get("electoral_workspace"):
            # A generic electoral label is still an actual saved monitoring topic.
            # Keep it navigable, rather than fabricating a more specific issue.
            labels = [t for t in record.get("topics",[]) if t == "Electoral Operations"]
        if not labels:
            labels, basis = ["UNCLASSIFIED"], "NO_SAVED_LABEL"
    return [{"id": sha256((view+"|"+kind+"|"+basis+"|"+label).encode()).hexdigest(),
             "type":kind, "basis":basis, "label":label} for label in sorted(set(labels))]


def add_group(groups, group, record, context=None, case_key=None, source_themes=None):
    entry = groups.setdefault(group["id"], {**group, "total":0, "direct":0, "reviewed":0,
                    "jurisdictions":Counter(), "mentions":Counter(), "sentiments":Counter(),
                    "platforms":Counter(), "publication_days":Counter(), "annotated_records":0,
                    "sample_annotation":None,"source_themes":Counter(),"source_theme_records":0})
    entry["total"] += 1
    if source_themes:
        entry["source_themes"].update(set(source_themes))
        entry["source_theme_records"] += 1
    entry["reviewed" if record["reviewed"] else "direct"] += 1
    if record["province"]:
        entry["jurisdictions"][record["province"]] += 1
    entry["mentions"].update(set(record["mentions"]))
    if record["sentiment"]:
        entry["sentiments"][record["sentiment"]] += 1
    if record.get("platform"):entry["platforms"][record["platform"]]+=1
    if record.get("date"):entry["publication_days"][record["date"]]+=1
    # One exact source-anchored example, not a synthesis or claim about the whole group.
    # Only annotations from the already-authorized eligible record scan are used.
    # A current saved officer rationale is a separate provenance type, never
    # presented as a model annotation or a legally established violation.
    if record.get("officer_review") and case_key and not entry.get("sample_officer_review"):
        entry["sample_officer_review"] = {**record["officer_review"], "case_key": case_key}
    if context and case_key and not record.get("reviewed"):
        entry["annotated_records"]+=1
        if entry["sample_annotation"] is None:
            entry["sample_annotation"]={**context[0],"case_key":case_key,"publication_date":record.get("date") or None}


def empty_perspective():
    return {"eligible_cases": 0, "reviewed_cases": 0, "direct_records": 0,
            **{key: Counter() for key in ("daily", "provinces", "mentions", "topics",
                                          "concerns", "platforms", "sentiments")}}


def add_potential_violation_record(summary, source):
    """Count one explicitly flagged saved case, never every AI-assessed post.

    Officer dispositions take precedence over unreviewed source-anchored AI
    review leads. These are potential cases, not adjudicated violations.
    Caller has already checked authorization, reporting period and filters.
    """
    if source not in ("officer_flagged", "ai_review_leads"):
        return False
    summary["potential_violation_records"] = summary.get("potential_violation_records", 0) + 1
    parts = summary.setdefault("potential_violation_breakdown", {"officer_flagged": 0, "ai_review_leads": 0})
    parts[source] += 1
    return True


def add_record(summary, record):
    summary["eligible_cases"] += 1
    summary["reviewed_cases" if record["reviewed"] else "direct_records"] += 1
    for key, field in (("daily", "date"), ("provinces", "province"),
                       ("platforms", "platform"), ("sentiments", "sentiment")):
        if record[field]:
            summary[key][record[field]] += 1
    for key in ("mentions", "topics", "concerns"):
        summary[key].update(set(record[key]))


def saved_officer_context(event):
    """Expose only the bounded current decision rationale, not audit internals."""
    decision = audit_payload(event).get("decision") or {}
    if not isinstance(decision, dict):
        return None
    def clean(value):
        return " ".join(value.split())[:600] if isinstance(value, str) else ""
    return {"decision_revision": event.id if event else None,
            "election_relevance": clean(decision.get("election_relevance")),
            "violation_assessment": clean(decision.get("violation_assessment")),
            "correction_basis": clean(decision.get("correction_basis")),
            "relevance_rationale": clean(decision.get("relevance_rationale")),
            "violation_rationale": clean(decision.get("violation_rationale")),
            "additional_information": clean(decision.get("additional_information"))}


def electoral_review_alert(campaign, source, assessment, *, event=None, field_event=None,
                           state=None, legacy_flag=None):
    """Read-only alert for otherwise non-routed electoral evidence.
    No alert becomes a published operational case. Ignore reserved QA and
    preliminary/missing AI. Current negative officer decisions resolve alerts.
    """
    if is_routing_qa(campaign, source):
        return None
    projection = project_assessment(assessment, source.text_content)
    saved_topics = _structured(getattr(assessment,"topic_labels_json",None),list)
    # A completed uncertain assessment with explicit electoral context is an
    # alert, never active intelligence. Preliminary/missing assessments remain out.
    ai_electoral = (projection["relevance"] in ("RELEVANT","HIGHLY_RELEVANT","UNCERTAIN")
        and (OPERATIONS in projection["categories"] or
             any(isinstance(t,str) and t in OPERATIONS_TOPICS for t in saved_topics)))
    if event is None:
        if not ai_electoral or direct_intelligence(campaign, source, assessment,
                review_state=state, legacy_flag=legacy_flag, electoral_workspace=True):
            return None
        if (state or {}).get("information_review_status") == "EXCLUDED":
            return None
        return {"status": "AI_REVIEW_REQUIRED", "reason": direct_exclusion(
            assessment, source, state or {}, legacy_flag), "province": "", "correction_basis": ""}
    route = latest_snapshot_eligibility(campaign, source, event)
    if route["qa_simulation"] or route["reason"] == "NOT_RELEVANT":
        return None
    decision = audit_payload(event).get("decision") or {}
    if not isinstance(decision, dict):
        return None
    if route["reason"] == "STALE_DECISION":
        if not ai_electoral and decision.get("election_relevance") != "RELEVANT":
            return None
        return {"status":"OFFICER_DECISION_STALE", "reason":route["reason"],
                "province":"", "correction_basis":""}
    # An undetermined officer decision stays exclusively in Human Review.
    # Do not fall back to AI-only alerts for an already-reviewed case.
    if route["reason"] in ("UNABLE_TO_DETERMINE", "PENDING_DECISION"):
        return None
    if route["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
        fields = operational_fields_from_event(field_event, source)["fields"]
        completeness = operational_completeness(fields)
        missing_group = additional_violation_missing_group(completeness)
        if missing_group is None:
            # Both complete => operational; both incomplete => Human Review only.
            return None
        jurisdiction = _structured(fields.get("incident_jurisdiction", {}).get("effective"), dict)
        return {"status":"OFFICER_FIELDS_INCOMPLETE", "reason":route["reason"],
                "missing_group":missing_group,
                "province":str(jurisdiction.get("province") or "").strip() if missing_group == "involved_parties" else "",
                "correction_basis":str(decision.get("correction_basis") or ""),
                "missing_fields":[name for name in ("country", "province", "involved_party") if not completeness[name]]}
    return None


def _release_read_connection(db):
    # Only the compact HTTP read path calls this, never a write or semantic job.
    # Detach the explicitly loaded rows before ending the read transaction so
    # Python text analysis cannot prolong checkout from the small shared pool.
    if db.new or db.dirty or db.deleted:
        raise RuntimeError("Electoral summary requires a read-only session")
    db.expunge_all()
    db.rollback()


def reviewed_summary(db, officer, date_from=None, date_to=None, *, region="", topic="",
                     detail_view="", detail_kind="", detail_key="", detail_offset=0, audit=False,
                     audit_cursor="", region_basis="either", semantic_input=None,
                     electoral_workspace=False, electoral_compact=False, bawaslu_workspace=False,
                     feedback_subtopic="", feedback_office="", feedback_status="", feedback_platform="",
                     feedback_sentiment="", feedback_search="", feedback_sort="new",
                     briefing_input=None, reputation_input=None, bawaslu_briefing_input=None):
    compact = electoral_compact or bawaslu_workspace
    bawaslu_briefing_scope = bawaslu_workspace and not detail_view and not audit and reputation_input is None and not any((feedback_subtopic,feedback_office,feedback_status,feedback_platform,feedback_sentiment,feedback_search))
    if bawaslu_briefing_input is not None and not bawaslu_briefing_scope:
        raise HTTPException(422, "Invalid BAWASLU briefing selection")
    if reputation_input is not None and not (bawaslu_workspace and not detail_view and not audit and not region and not topic):
        raise HTTPException(422, "Invalid reputation classification selection")
    if briefing_input is not None and not (electoral_workspace and electoral_compact and not detail_view and not audit):
        raise HTTPException(422, "Invalid briefing input selection")
    if ((bawaslu_workspace and (electoral_workspace or electoral_compact or audit or semantic_input is not None
                                or detail_view not in ("", "reputation") or detail_kind not in ("", "all", "case")
                                or (topic and topic not in bawaslu.TOPIC_KEYS)
                                or (region and not province_code_for(region))))
            or (not bawaslu_workspace and any((feedback_subtopic,feedback_office,feedback_status,feedback_platform,feedback_sentiment,feedback_search)))
            or feedback_status not in ("", "reviewed", "monitoring")
            or feedback_sentiment not in ("", *bawaslu.SENTIMENTS)
            or feedback_sort not in ("new","old","engagement")
            or (feedback_sort == "engagement" and not (bawaslu_workspace and detail_view == "reputation"))
            or any(len(v)>160 for v in (feedback_subtopic,feedback_office,feedback_platform,feedback_search))
            or (electoral_compact and (not electoral_workspace or detail_view not in ('', 'operations')))
            or len(region) > 160 or len(topic) > 160 or len(detail_key) > 160
            or detail_view not in ("", "operations", "reputation")
            or detail_kind not in ("", "all", "topic", "concern", "mention", "province", "platform", "date", "sentiment", "group", "review_alert", "additional_violation", "case")
            or (detail_kind in ("review_alert", "additional_violation") and (not electoral_workspace or detail_view != "operations"))
            or (detail_kind == "case" and not ((electoral_workspace and detail_view == "operations") or (bawaslu_workspace and detail_view == "reputation")))
            or (detail_kind == "additional_violation" and detail_key not in ("", "incident_jurisdiction", "involved_parties"))
            or (detail_kind == "case" and (len(detail_key.split(":")) != 2 or not all(v.isascii() and v.isdigit() and len(v) <= 20 for v in detail_key.split(":"))))
            or (electoral_workspace and (audit or semantic_input is not None))
            or bool(detail_view) != bool(detail_kind) or not 0 <= detail_offset <= 2000):
        raise HTTPException(422, "Invalid intelligence filter")
    if region_basis not in ("either", "jurisdiction", "mention") or (audit_cursor and not audit):
        raise HTTPException(422, "Invalid audit or region filter")
    cursor = None
    if audit_cursor:
        try:
            cursor = tuple(int(v) for v in audit_cursor.split(":"))
            if len(cursor) != 2 or min(cursor) <= 0:
                raise ValueError()
        except ValueError:
            raise HTTPException(422, "Invalid audit cursor")
    start, end = date_bounds(date_from, date_to)
    candidates = db.query(MonitoringCampaign).options(load_only(
        MonitoringCampaign.id, MonitoringCampaign.name, MonitoringCampaign.status,
        MonitoringCampaign.province, MonitoringCampaign.regency_city,
    )).filter(MonitoringCampaign.status != "DELETED").order_by(MonitoringCampaign.id).limit(MAX_CAMPAIGNS+1).all()
    if len(candidates) > MAX_CAMPAIGNS:
        return unavailable_summary("CAMPAIGN_SCAN_LIMIT")
    campaigns = {c.id:c for c in candidates if (audit or c.id != 9) and allowed(officer,c)}
    # The previous dashboard uses latest saved relevant assessments, not a
    # mandatory Officer Decision. Include BOTH populations at pair level.
    # LEFT JOIN preserves unreviewed saved assessments; any existing decision
    # takes precedence even when a later AI assessment becomes irrelevant.
    pairs = []
    next_cursor = None
    if campaigns:
        key = cast(CampaignEvidence.campaign_id, String) + literal(":") + cast(CampaignEvidence.result_id, String)
        latest = aliased(EvidenceAssessment)
        newest_id = (db.query(latest.id)
            .filter(latest.campaign_id == CampaignEvidence.campaign_id,
                    latest.result_id == CampaignEvidence.result_id)
            .order_by(latest.assessment_version.desc(), latest.id.desc())
            .limit(1).correlate(CampaignEvidence).scalar_subquery())
        query = (db.query(CampaignEvidence.campaign_id, CampaignEvidence.result_id,
                         func.max(AuditEvent.id).label("decision_id"),
                         func.max(case((CampaignEvidence.match_method != "WATCHLIST_ACCOUNT", 1), else_=0)).label("ordinary"))
                 .outerjoin(AuditEvent, and_(AuditEvent.subject_id == key,
                         AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                         AuditEvent.action == DECISION_ACTION))
                 .outerjoin(EvidenceAssessment, EvidenceAssessment.id == newest_id)
                 .filter(CampaignEvidence.campaign_id.in_(list(campaigns))))
        if not audit:
            relevant=func.upper(EvidenceAssessment.relevance_label).in_(("RELEVANT","HIGHLY_RELEVANT"))
            if electoral_workspace:
                # Prefilter explicit saved context for uncertain assessments before
                # the bounded scan. The Python projection still validates relevance
                # and source-supported signals, so this is not a routing decision.
                context=or_(*[EvidenceAssessment.topic_labels_json.contains('"'+t+'"')
                              for t in sorted(OPERATIONS_TOPICS)],
                            EvidenceAssessment.potential_issue_signals_json.contains("POTENTIAL_VIOLATION"),
                            EvidenceAssessment.potential_issue_signals_json.contains("REPORTED_INCIDENT"))
                relevant=or_(relevant,and_(func.upper(EvidenceAssessment.relevance_label)=="UNCERTAIN",context))
            model_allowed = or_(EvidenceAssessment.model_version.is_(None),
                                ~func.upper(EvidenceAssessment.model_version).in_(PRELIMINARY_MODELS))
            if bawaslu_workspace:
                # The topic classifier produced a persisted AI topic even
                # without a subsequent full legal/violation assessment.
                # Keep the same latest-pair selection and exact label check
                # below. This exception is ONLY for institutional monitoring.
                model_allowed = or_(model_allowed, and_(
                    func.upper(EvidenceAssessment.model_version) == "PRISM_OPENAI_TOPIC_CLASSIFIER",
                    EvidenceAssessment.topic_labels_json.contains('"BAWASLU Reputation"')))
            query = query.filter(CampaignEvidence.match_method != "WATCHLIST_ACCOUNT",
                         or_(AuditEvent.id.isnot(None), and_(relevant, model_allowed)))
        if (electoral_compact or bawaslu_workspace) and detail_kind == "case":
            # A source link carries the exact campaign/result identity. No
            # nationwide scan is required to authorize and route this one pair.
            # PostgreSQL integer columns cannot accept unbounded Python ints.
            case_campaign, case_result = (int(v) for v in detail_key.split(":"))
            if 0 < case_campaign <= 2147483647 and 0 < case_result <= 2147483647:
                query = query.filter(CampaignEvidence.campaign_id == case_campaign,
                                     CampaignEvidence.result_id == case_result)
            else:
                query = query.filter(literal(False))
        if cursor:
            query = query.filter(or_(CampaignEvidence.campaign_id > cursor[0],
                and_(CampaignEvidence.campaign_id == cursor[0], CampaignEvidence.result_id > cursor[1])))
        limit = AUDIT_PAGE if audit else MAX_REVIEWED_PAIRS
        pairs = (query.group_by(CampaignEvidence.campaign_id, CampaignEvidence.result_id)
                 .order_by(CampaignEvidence.campaign_id, CampaignEvidence.result_id)
                 .limit(limit+1).all())
        if len(pairs) > limit:
            if not audit:
                return unavailable_summary("INTELLIGENCE_PAIR_SCAN_LIMIT")
            pairs = pairs[:limit]
            next_cursor = f"{pairs[-1].campaign_id}:{pairs[-1].result_id}"
    if compact:
        _release_read_connection(db)
    detail_only = compact and bool(detail_view)
    summaries = {view: empty_perspective() for view in (("reputation",) if bawaslu_workspace else ("operations",) if electoral_compact else ("operations", "reputation"))}
    feedback_landscape = bawaslu.empty_landscape(start, end) if bawaslu_workspace else None
    feedback_details = []
    feedback_candidates = []
    bawaslu_snapshot = bawaslu_ai.Snapshot() if bawaslu_briefing_scope and (bawaslu_ai.enabled() or bawaslu_briefing_input is not None) else None
    bawaslu_selection = {"date_from":date_from or "", "date_to":date_to or "", "topic":topic, "region":region}
    if electoral_workspace:
        summaries["operations"]["ai_assessed_records"] = 0
        # Counts are tied to explicit saved potential-violation signals,
        # never derived from the number of AI assessments.
        summaries["operations"]["potential_violation_records"] = 0
        summaries["operations"]["potential_violation_breakdown"] = {"officer_flagged": 0, "ai_review_leads": 0}
    groups = {view: {} for view in summaries}
    briefings = {view: empty_briefing() for view in summaries}
    saved_briefings = {view: empty_saved() for view in summaries}
    semantic_scan = not compact and not audit and not detail_view and not region
    regional_context = {}
    situation = empty_situation() if electoral_workspace and not detail_view else None
    regional_scan = not audit and not detail_view and semantic_input is None
    regional_target = province_code_for(region) if region else None
    signatures = {view: semantic.fingerprint_start() for view in summaries}
    # Bounded dry-run preparation uses the same authorized scan, never another DB read.
    diagnostic_records = {view: [] for view in summaries} if semantic_scan and semantic.can_generate(officer) else None
    selection = {"date_from":date_from,"date_to":date_to,"topic":topic}
    options = {view: {"regions": set(), "topics": set(), "jurisdictions": set(), "mentions": set()} for view in summaries}
    counts = Counter()
    dispositions = Counter()
    per_campaign = {}
    details = []
    detail_total = 0
    review_alerts = {"total":0, "by_status":Counter()}
    additional_violation_insights = {"total":0, "by_missing_group":Counter()}
    # Only authorized compact overview reads participate; no external call on GET.
    ai_selection = {"date_from":date_from or "", "date_to":date_to or "", "topic":topic, "region":region, "region_basis":region_basis}
    snapshot = electoral_ai.Snapshot() if electoral_compact and not detail_view and (electoral_ai.enabled() or briefing_input is not None) else None

    def evidence_item(pair, source, day, record, assessment, event=None, alert=None):
        item = {"campaign_id":str(pair.campaign_id), "result_id":str(source.id),
                "campaign_name":campaigns[pair.campaign_id].name,
                "platform":record["platform"], "published_at":source.published_at,
                "source_url":source.canonical_url, "excerpt":str(source.text_content or "")[:360],
                "reviewed":record["reviewed"], "topics":record["topics"], "province":record["province"],
                "mentions":record["mentions"], "city":record.get("city",""), "sentiment":record["sentiment"],
                "violation_assessment":record.get("violation_assessment",""),
                "correction_basis":record.get("correction_basis","")}
        if electoral_workspace:
            item["source_stage"] = alert["status"] if alert else (
                "OFFICER_REVIEWED" if record["reviewed"] else "SAVED_AI_MONITORING")
            item["assessment_version"] = getattr(assessment,"assessment_version",None)
            item["assessment_model"] = getattr(assessment,"model_version",None)
            projection=project_assessment(assessment,source.text_content)
            item["ai_relevance"] = projection["relevance"]
            item["ai_screening"] = projection["violation_screening"]
            item["ai_signal_count"] = len(projection["potential_violation_signals"])
            item["officer_review"] = record.get("officer_review")
            if alert:
                item["review_alert_reason"] = alert["reason"]
                item["missing_fields"] = alert.get("missing_fields",[])
                if alert.get("missing_group"):
                    item["missing_group"] = alert["missing_group"]
        return item

    def briefing_parties(field_event, source):
        if not field_event:
            return []
        snapshot_fields = operational_fields_from_event(field_event,source)["fields"]
        parties = []
        for key in ("candidate_names","political_parties","organizations"):
            for row in _structured(snapshot_fields.get(key,{}).get("effective"),list)[:8]:
                if isinstance(row,dict):
                    name = str(row.get("name") or row.get("label") or "").strip()[:180]
                    role = str(row.get("role") or row.get("type") or "").strip()[:100]
                    if name and role:
                        parties.append({"name":name,"role":role})
        return parties[:12]

    def include_alert(pair, source, day, assessment, correction, event, alert, ai_priority=None):
        nonlocal detail_total
        if not electoral_workspace or not alert:
            return
        topics, _ = saved_labels(assessment)
        basis = alert.get("correction_basis") or ""
        record = {"reviewed":False, "topics":topics,
                  "filter_topics":sorted(set(topics + ([basis] if basis else []))),
                  "mentions":matching_source_provinces(source.text_content,
                          getattr(assessment,"geographic_signals_json",None)),
                  "province":alert.get("province") or "",
                  "platform":_normalized_platform(source.platform),
                  "sentiment":reputation_sentiment(assessment,correction)["label"],
                  "correction_basis":basis}
        if alert["status"] == "OFFICER_FIELDS_INCOMPLETE":
            record["officer_review"] = saved_officer_context(event)
            record["violation_assessment"] = (record["officer_review"] or {}).get("violation_assessment","")
        options["operations"]["topics"].update(record["filter_topics"])
        if not matches_record(record, region, topic, region_basis=region_basis):
            return
        missing_group = alert.get("missing_group")
        if missing_group:
            # Officer disposition is explicit even if required field data is
            # incomplete. It remains a review lead, not an operational finding.
            if not detail_only and record.get("violation_assessment") == "POTENTIAL_VIOLATION":
                add_potential_violation_record(summaries["operations"], "officer_flagged")
            # Separate pending insights from review alerts and operational totals.
            additional_violation_insights["total"] += 1
            additional_violation_insights["by_missing_group"][missing_group] += 1
            matched = detail_kind == "additional_violation" and (not detail_key or detail_key == missing_group)
            if snapshot is not None:
                field_event = fields.get(f"{pair.campaign_id}:{source.id}")
                if missing_group == "involved_parties":
                    jurisdiction = _structured(operational_fields_from_event(field_event,source)["fields"].get("incident_jurisdiction",{}).get("effective"),dict)
                    record["city"] = str(jurisdiction.get("city") or "").strip()
                snapshot.add(f"{pair.campaign_id}:{source.id}", source, assessment, correction, record,
                             evidence_item(pair,source,day,record,assessment,event,alert), getattr(event,"id",None), getattr(field_event,"id",None), briefing_parties(field_event,source))
        else:
            review_alerts["total"] += 1
            review_alerts["by_status"][alert["status"]] += 1
            # Only source-anchored, saved high-confidence potential signals
            # awaiting officer review count here. A generic AI_REVIEW_REQUIRED
            # alert or relevance-only assessment is NOT a violation flag.
            if (not detail_only and event is None and
                    alert["status"] == "AI_REVIEW_REQUIRED" and
                    any(signal.get("signal_type") == "POTENTIAL_VIOLATION"
                        for signal in (ai_priority or []))):
                add_potential_violation_record(summaries["operations"], "ai_review_leads")
            # Strong AI-only leads enter the generated briefing snapshot only.
            # They remain in Human Review and never alter totals or jurisdiction.
            if snapshot is not None and ai_priority and event is None and alert["status"] == "AI_REVIEW_REQUIRED":
                evidence = evidence_item(pair,source,day,record,assessment,None,alert)
                evidence.update(source_stage="AI_PRIORITY_REVIEW_REQUIRED",
                                ai_relevance_confidence="HIGH",ai_priority_signals=ai_priority)
                snapshot.add(f"{pair.campaign_id}:{source.id}",source,assessment,correction,record,evidence,None)
            matched = detail_kind == "review_alert" and (not detail_key or detail_key == alert["status"])
        if matched:
            detail_total += 1
            if detail_offset < detail_total <= detail_offset + 10:
                details.append(evidence_item(pair,source,day,record,assessment,event,alert))

    def disposition(pair, reason):
        dispositions[reason] += 1
        if audit:
            per_campaign.setdefault(pair.campaign_id, Counter())[reason] += 1

    run_scope = {}
    batch_size = 200 if compact else BATCH
    source_fields = (*INFORMATION_SOURCE_FIELDS, "engagement_json") if bawaslu_workspace else INFORMATION_SOURCE_FIELDS
    for offset in range(0,len(pairs),batch_size):
        batch = pairs[offset:offset+batch_size]
        sources = {s.id:s for s in db.query(SocialListeningResult).options(load_only(
            *[getattr(SocialListeningResult, name) for name in source_fields]
        )).filter(SocialListeningResult.id.in_({p.result_id for p in batch})).all()}
        scoped = []
        for pair in batch:
            source = sources.get(pair.result_id)
            if source is None:
                # No evidence to authorize; do not reveal its identity.
                continue
            if source.run_id not in run_scope:
                run_scope[source.run_id] = _result_in_scope(db,officer,source)
            if not run_scope[source.run_id]:
                continue
            day = publication_day(source.published_at, wib=compact)
            if (start or end) and (day is None or (start and day < start) or (end and day > end)):
                continue
            counts["authorized_period_pairs"] += 1
            if is_routing_qa(campaigns[pair.campaign_id],source):
                disposition(pair, "QA_RESERVED")
                continue
            if not pair.ordinary:
                disposition(pair, "WATCHLIST_ONLY")
                continue
            scoped.append((pair,source,day))
        if not scoped:
            if compact:
                _release_read_connection(db)
            continue
        decision_ids = [p.decision_id for p,_,_ in scoped if p.decision_id is not None]
        events = {e.id:e for e in db.query(AuditEvent).options(load_only(
            AuditEvent.id, AuditEvent.changes_json
        )).filter(AuditEvent.id.in_(decision_ids)).all()} if decision_ids else {}
        needs_fields = []
        eligible_pairs = []
        direct_pairs = [(p.campaign_id, s.id) for p,s,_ in scoped if p.decision_id is None]
        for pair,source,day in scoped:
            if pair.decision_id is None:
                continue
            route = latest_snapshot_eligibility(campaigns[pair.campaign_id],source,events.get(pair.decision_id))
            if route["operational_eligibility"]["reputation"] or route["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
                eligible_pairs.append((pair.campaign_id,source.id))
                if route["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
                    needs_fields.append(f"{pair.campaign_id}:{source.id}")
        assessment_pairs = ([(p.campaign_id, source.id) for p,source,_ in scoped]
                            if audit or electoral_workspace or bawaslu_workspace else eligible_pairs + direct_pairs)
        assessments = latest_pair_rows(db, EvidenceAssessment, assessment_pairs, assessment=True)
        corrections = latest_pair_rows(db, OfficerSentimentCorrection, assessment_pairs)
        info = latest_information_events(db, [f"{c}:{r}" for c,r in direct_pairs])
        legacy_flags = latest_legacy_flags(db, direct_pairs)
        fields = {}
        if needs_fields:
            latest = (db.query(func.max(AuditEvent.id).label("event_id"))
                .filter(AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                        AuditEvent.action == OPERATIONAL_ACTION,
                        AuditEvent.subject_id.in_(needs_fields))
                .group_by(AuditEvent.subject_id).subquery())
            fields = {e.subject_id:e for e in db.query(AuditEvent).options(load_only(
                AuditEvent.id, AuditEvent.subject_id, AuditEvent.changes_json
            )).join(latest,AuditEvent.id == latest.c.event_id).all()}
        if compact:
            _release_read_connection(db)
        for pair,source,day in scoped:
            key = (pair.campaign_id, source.id)
            assessment = assessments.get(key)
            correction = corrections.get(key)
            if audit:
                if assessment is not None:
                    counts["with_saved_assessment"] += 1
                    label = str(assessment.relevance_label or "UNASSESSED").upper()
                    if label not in ("RELEVANT", "HIGHLY_RELEVANT", "IRRELEVANT", "UNCERTAIN", "UNASSESSED"):
                        label = "OTHER"
                    counts["saved_relevance_" + label] += 1
                else:
                    counts["without_saved_assessment"] += 1
            reviewed = pair.decision_id is not None
            province = ""
            item = None
            reputation_stage = None
            event = events.get(pair.decision_id) if reviewed else None
            if not reviewed:
                state = review_projection(info.get(f"{key[0]}:{key[1]}"), assessment, correction, source)
                legacy_flag = legacy_flags.get(key)
                direct = direct_intelligence(campaigns[pair.campaign_id], source, assessment,
                                             review_state=state, legacy_flag=legacy_flag,
                                             electoral_workspace=electoral_workspace)
                if bawaslu_workspace:
                    reputation_stage = reputation_monitoring_stage(assessment, source, state, direct)
                    if reputation_stage:
                        direct = {"operations": False, "reputation": True}
                if direct is None:
                    disposition(pair, direct_exclusion(assessment, source, state, legacy_flag))
                    if electoral_workspace:
                        alert=electoral_review_alert(campaigns[pair.campaign_id],source,assessment,
                                                     state=state,legacy_flag=legacy_flag)
                        # Read only existing saved source-anchored signals even
                        # when AI briefing generation is disabled. This does not
                        # make an AI request or create a new classification.
                        priority_signals = ai_priority_signals(assessment,source,state=state,legacy_flag=legacy_flag) if electoral_workspace else None
                        include_alert(pair,source,day,assessment,correction,None,alert,ai_priority=priority_signals)
                    continue
                routes = direct
            else:
                item = classify_pair(campaigns[pair.campaign_id], source, event,
                                     fields.get(f"{pair.campaign_id}:{source.id}"))
                if item is None:
                    route = latest_snapshot_eligibility(campaigns[pair.campaign_id], source, event)
                    disposition(pair, "OFFICER_" + ("QA_RESERVED" if route["qa_simulation"] else route["reason"]))
                    if electoral_workspace:
                        alert=electoral_review_alert(campaigns[pair.campaign_id],source,assessment,event=event,
                                                     field_event=fields.get(f"{pair.campaign_id}:{source.id}"))
                        include_alert(pair,source,day,assessment,correction,event,alert)
                    continue
                routes = {"operations": item["operations"], "reputation": True}
                province = str(item["province"] or "").strip()
                canonical = matching_source_provinces(province)
                if len(canonical) == 1:
                    province = canonical[0]
            if not any(routes.values()):
                disposition(pair, "NO_PERSPECTIVE")
                continue
            route_name = "BOTH" if all(routes.values()) else "OPERATIONS_ONLY" if routes["operations"] else "REPUTATION_ONLY"
            disposition(pair, ("OFFICER_" if reviewed else "DIRECT_") + route_name)
            if (electoral_compact and not routes["operations"]) or (bawaslu_workspace and not routes["reputation"]):
                continue
            topics, concerns = saved_labels(assessment)
            # Saved AI annotations remain labelled as such, even for reviewed cases.
            # They do not replace the officer's violation classification.
            record = {"reviewed": reviewed, "topics": topics, "concerns": concerns,
                      "violation_assessment": (item or {}).get("violation_assessment", ""),
                      "correction_basis": (item or {}).get("correction_basis", ""),
                      "mentions": [] if bawaslu_workspace else matching_source_provinces(source.text_content,
                          getattr(assessment, "geographic_signals_json", None)),
                      "province": province, "city": str((item or {}).get("city") or "").strip(), "date": day.isoformat() if day else "",
                      "platform": _normalized_platform(source.platform),
                      "sentiment": reputation_sentiment(assessment, correction)["label"]}
            if bawaslu_workspace:
                feedback = bawaslu.feedback_record(record,source.text_content)
                if feedback is None:
                    continue
                feedback.update(engagement=bawaslu.reported_engagement(source.engagement_json),
                                publication_date=record["date"])
                # Legacy phrase matching above establishes the existing institutional
                # capture population only. Display topics are exclusive, AI-cached
                # and versioned; no model call is made inside this read.
                evidence = None
                officer_context = saved_officer_context(event) if reviewed else None
                if detail_only:
                    if (feedback_status and (feedback_status == "reviewed") != feedback["reviewed"]
                            or feedback_platform and feedback_platform.casefold() != record["platform"].casefold()
                            or feedback_sentiment and feedback_sentiment != feedback["sentiment"]):
                        continue
                    query_text=feedback_search.casefold().strip()
                    if query_text and query_text not in " ".join((str(source.text_content or ""), str(source.id),
                            str(pair.campaign_id), campaigns[pair.campaign_id].name or "", record["platform"],
                            " ".join(ref["label"] for ref in feedback["offices"]))).casefold():
                        continue
                if detail_only or bawaslu_snapshot is not None:
                    evidence=evidence_item(pair,source,day,record,assessment,event)
                    evidence.update({"office_references":feedback["offices"],
                                     "office_province_codes":feedback["province_codes"],"concerns":concerns,
                                     "sentiment":feedback["sentiment"],"source_stage":"OFFICER_REVIEWED" if reviewed else (reputation_stage or "SAVED_AI_MONITORING"),
                                     "assessment_model":getattr(assessment,"model_version",None),
                                     "assessment_version":getattr(assessment,"assessment_version",None),
                                     "sentiment_basis":reputation_sentiment(assessment,correction)["basis"],
                                     "officer_review":officer_context})
                candidate = reputation_ai.candidate(f"{key[0]}:{key[1]}",source,assessment,correction,record,officer_context)
                feedback_candidates.append((candidate,record,feedback,evidence))
                continue
            for view, enabled in routes.items():
                if not enabled or view not in summaries:
                    continue
                record.pop("filter_topics",None)
                record.pop("officer_review",None)
                record.pop("electoral_workspace",None)
                if electoral_workspace and view == "operations":
                    record["electoral_workspace"]=True
                    basis=record["correction_basis"] if reviewed else ""
                    record["filter_topics"]=sorted(set(topics+([basis] if basis else [])))
                    if reviewed:
                        record["officer_review"]=saved_officer_context(event)
                options[view]["topics"].update(record.get("filter_topics",topics))
                options[view]["regions"].update(record["mentions"])
                options[view]["mentions"].update(record["mentions"])
                if province:
                    options[view]["regions"].add(province)
                    options[view]["jurisdictions"].add(province)
                if not matches_record(record, region, topic, region_basis=region_basis):
                    continue
                if detail_only:
                    # The drawer consumes only the authorized evidence page.
                    # Do not generate briefing, regional context, or other totals.
                    if detail_kind == "group":
                        record["groups"] = evidence_groups(record, view)
                    case_key = f"{pair.campaign_id}:{source.id}"
                    if (case_key == detail_key if detail_kind == "case" else matches_record(record, region, topic, detail_kind, detail_key, region_basis)):
                        detail_total += 1
                        if detail_offset < detail_total <= detail_offset + 10:
                            details.append(evidence_item(pair,source,day,record,assessment,event))
                    continue
                if snapshot is not None and view == "operations":
                    field_event = fields.get(f"{pair.campaign_id}:{source.id}")
                    # Preserve the original instant-based briefing fingerprint for
                    # unchanged evidence; a WIB filter that changes membership still
                    # invalidates the exact snapshot. The display/grouping day is WIB.
                    instant_day = publication_day(source.published_at)
                    snapshot_record = {**record, "date":instant_day.isoformat() if instant_day else ""}
                    snapshot.add(f"{pair.campaign_id}:{source.id}", source, assessment, correction, snapshot_record,
                                 evidence_item(pair,source,day,record,assessment,event), pair.decision_id, getattr(field_event,"id",None), briefing_parties(field_event,source))
                add_record(summaries[view], record)
                if (electoral_workspace and view == "operations" and reviewed and
                        record.get("violation_assessment") == "POTENTIAL_VIOLATION"):
                    add_potential_violation_record(summaries[view], "officer_flagged")
                # AI-assessed is a provenance count, not the exclusive direct route.
                # Reuse the latest assessment already loaded in this authorized scan.
                if electoral_workspace and view == "operations" and assessment is not None:
                    if (str(assessment.model_version or "").upper() not in PRELIMINARY_MODELS
                            and str(assessment.relevance_label or "").upper() in
                            ("RELEVANT", "HIGHLY_RELEVANT", "IRRELEVANT", "UNCERTAIN")):
                        summaries[view]["ai_assessed_records"] += 1
                if not audit and not compact:
                    add_briefing_record(briefings[view], view, source.text_content, record,
                                        f"{pair.campaign_id}:{source.id}")
                context = []
                case_key = f"{pair.campaign_id}:{source.id}"
                if semantic_scan:
                    context, coverage = inspect_saved(assessment,source.text_content,record)
                    add_saved(saved_briefings[view],context,record,case_key,coverage)
                    semantic.fingerprint_record(signatures[view],case_key,source.text_content,
                                                {**record,"saved_context":context},
                                                pair.decision_id,getattr(assessment,"id",None),getattr(correction,"id",None))
                    if diagnostic_records is not None and len(diagnostic_records[view]) < semantic.MAX_RECORDS:
                        prepared = semantic.input_record(case_key,source.text_content,record,context)
                        diagnostic_records[view].append(prepared)
                        if semantic_input is not None and semantic_input["view"] == view:
                            semantic_input["records"].append(prepared)
                if regional_scan and view=="operations" and (not region or regional_target):
                    if not semantic_scan:
                        context, _ = inspect_saved(assessment,source.text_content,record)
                    add_regional(regional_context,officer,record,source.text_content,context,case_key,
                                 target_code=regional_target, region_basis=region_basis)
                record["groups"] = evidence_groups(record, view)
                # Scan original text once per eligible view, never infer a reported incident
                # from a phrase match or override the effective officer classification.
                source_themes = []
                if (semantic_scan or (electoral_workspace and view == "operations" and regional_scan)) and semantic_input is None:
                    body = str(source.text_content or "")[:50000]
                    source_themes = [key for key, _ in source_theme_matches(view, body)]
                for group in record["groups"]:
                    add_group(groups[view], group, record, context, case_key, source_themes)
                if situation is not None and view == "operations":
                    add_situation(situation,source.text_content,record,context,case_key)
                if view == detail_view and (case_key == detail_key if detail_kind == "case" else matches_record(record, region, topic, detail_kind, detail_key, region_basis)):
                    detail_total += 1
                    if detail_offset < detail_total <= detail_offset + 10:
                        details.append(evidence_item(pair,source,day,record,assessment,event))
    if bawaslu_workspace:
        candidates = [candidate for candidate,_,_,_ in feedback_candidates]
        cached, classification = reputation_ai.read(db,officer,candidates)
        _release_read_connection(db)
        if reputation_input is not None:
            reputation_input["candidates"] = candidates
        if not detail_only:
            # The classification worklist is period-wide, independent of a
            # topic or province filter. Only currently authorized pairs enter it.
            summaries["reputation"]["topic_classification"] = classification
        for candidate,record,feedback,evidence in feedback_candidates:
            label = cached.get(candidate["key"])
            primary = label["topic"] if label else "pending"
            subtopic = label["subtopic"] if label else "unspecified"
            feedback["subjects"] = {primary:[subtopic]}
            options["reputation"]["topics"].add(primary)
            options["reputation"]["regions"].update(feedback["province_codes"])
            if not bawaslu.matches_feedback(feedback,region,topic,feedback_subtopic,feedback_office):
                continue
            if detail_only or bawaslu_snapshot is not None:
                evidence.update(institutional_topics=feedback["subjects"],
                    classification_status="AI_CLASSIFIED" if label else "AWAITING_CLASSIFICATION",
                    classification_quote=label["quote"] if label else None)
            if detail_only:
                # Exact evidence navigation is checked after the same authorized
                # campaign, period, sentiment and cached topic filters as the list.
                if detail_kind == "case" and candidate["input"]["id"] != detail_key:
                    continue
                evidence["engagement"] = feedback.get("engagement")
                feedback_details.append(evidence)
            else:
                if bawaslu_snapshot is not None:
                    # Retain the canonical provider date of unchanged evidence, as in
                    # Electoral. Only changed membership/real evidence invalidates
                    # the previously saved exact-snapshot briefing.
                    instant_day = publication_day(evidence.get("published_at"))
                    snapshot_record = {**record, "date":instant_day.isoformat() if instant_day else ""}
                    bawaslu_snapshot.add(candidate,snapshot_record,feedback,evidence,label)
                add_record(summaries["reputation"],record)
                bawaslu.add_feedback(feedback_landscape,feedback)
        if bawaslu_snapshot is not None and topic and topic != "pending":
            bawaslu_snapshot.pending_records = max(bawaslu_snapshot.pending_records, classification.get("pending_records",0))
    for view in summaries:
        if not audit and not compact:
            summaries[view]["executive_briefing"] = finish_briefing(briefings[view])
        if semantic_scan:
            summaries[view]["saved_briefing"] = saved_briefings[view]
            signature = signatures[view].hexdigest()
            summaries[view]["semantic"] = semantic.semantic_state(officer,selection,view,signature,summaries[view]["eligible_cases"])
            if diagnostic_records is not None:
                diagnostic = semantic.input_diagnostics(selection,view,diagnostic_records[view],summaries[view]["eligible_cases"])
                summaries[view]["semantic"]["input_diagnostics"] = diagnostic
                # Do not automatically initiate a known-invalid request.
                summaries[view]["semantic"]["available"] = summaries[view]["semantic"]["available"] and diagnostic["ready"]
            if semantic_input is not None and semantic_input["view"] == view:
                semantic_input["signature"] = signature
        if regional_scan and view=="operations":
            summaries[view]["regional_context"] = finish_regional(regional_context)
        summaries[view]["groups"] = sorted(groups[view].values(),
            key=lambda g: (g["type"] != "verify", -g["total"], g["label"].casefold(), g["id"]))
    if electoral_workspace:
        if situation is not None:
            summaries["operations"]["situation_analysis"] = finish_situation(situation)
        summaries["operations"]["review_alerts"] = review_alerts
        summaries["operations"]["additional_violation_insights"] = additional_violation_insights
        summaries["operations"]["data_basis"] = "LATEST_SAVED_ASSESSMENT_AND_CURRENT_OFFICER_DECISION"
        if electoral_compact and not detail_view:
            if briefing_input is not None:
                briefing_input.update(snapshot=snapshot, selection=ai_selection)
            elif snapshot is not None:
                summaries["operations"]["ai_briefing"] = electoral_ai.state(db,officer,ai_selection,snapshot)
                _release_read_connection(db)
            else:
                summaries["operations"]["ai_briefing"] = {"enabled":False,"can_generate":electoral_ai.can_generate(officer),"status":"DISABLED","result":None}
    if bawaslu_workspace:
        summaries["reputation"]["feedback_landscape"] = feedback_landscape
        if bawaslu_briefing_scope:
            if bawaslu_briefing_input is not None:
                bawaslu_briefing_input.update(snapshot=bawaslu_snapshot, selection=bawaslu_selection)
            elif bawaslu_snapshot is not None:
                summaries["reputation"]["ai_briefing"] = bawaslu_ai.state(db,officer,bawaslu_selection,bawaslu_snapshot)
                _release_read_connection(db)
            else:
                summaries["reputation"]["ai_briefing"] = {"enabled":False,"can_generate":bawaslu_ai.can_generate(officer),"status":"DISABLED","result":None}
        if detail_only:
            # Filter before pagination; publication day, not campaign IDs.
            feedback_details.sort(key=lambda row:(int(row["campaign_id"]),int(row["result_id"])))
            def timestamp(row):
                try:
                    value = datetime.fromisoformat(str(row.get("published_at")).replace("Z","+00:00"))
                    return (value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc))
                except (ValueError, TypeError):
                    return None
            feedback_details.sort(key=lambda row:timestamp(row) or datetime.min.replace(tzinfo=timezone.utc),reverse=feedback_sort!="old")
            feedback_details.sort(key=lambda row:timestamp(row) is None)
            if feedback_sort == "engagement":
                # Known interactions (including zero) precede unavailable values;
                # ties retain the existing date and campaign/source ordering.
                feedback_details.sort(key=lambda row: (row["engagement"] is None,
                    -(row["engagement"] if row["engagement"] is not None else 0)))
            detail_total = len(feedback_details)
            details = feedback_details[detail_offset:detail_offset+10]
    result = {"complete": True, "counting_unit": "CAMPAIGN_SOURCE_PAIR",
            "publication_date_basis": "SOURCE_PUBLISHED_AT_WIB" if compact else "SOURCE_PUBLISHED_AT_UTC",
            **summaries,
            "filter_options": {view: {key: sorted(values, key=str.casefold) for key, values in filters.items()}
                               for view, filters in options.items()},
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "date_from": date_from, "date_to": date_to, "paid_provider_called": False}
    if electoral_compact:
        # An omitted perspective is not a zero count. The standard API remains unchanged.
        result["reputation"] = None
        if detail_only:
            result["operations"] = None
            result["filter_options"] = {}
    if bawaslu_workspace:
        result["operations"] = None
        if detail_only:
            result["reputation"] = None
            result["filter_options"] = {}
    if detail_view:
        result["evidence"] = {"total": detail_total, "offset": detail_offset, "items": details,
                              "has_more": detail_offset + len(details) < detail_total}
    if audit:
        # Page totals are never a completed dashboard summary. Client must
        # merge every page and explicitly distinguish a live scan from a snapshot.
        result["complete"] = next_cursor is None and cursor is None
        result["operations"] = None
        result["reputation"] = None
        result["audit"] = {"scope": "AUTHORIZED_ACTIVE_CAMPAIGN_SOURCE_PAIRS_IN_PERIOD",
                           "next_cursor": next_cursor, "page_pairs_scanned": len(pairs),
                           "counts": dict(counts), "dispositions": dict(dispositions),
                           "reconciled": sum(dispositions.values()) == counts["authorized_period_pairs"],
                           "campaigns": [{"id": str(cid), "name": campaigns[cid].name,
                                          "dispositions": dict(values)}
                                         for cid, values in sorted(per_campaign.items())]}
    return result
