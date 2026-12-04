"""v186.8: full-field data governance, append-only provenance and missing-source QA."""
import os
import pytest
from fastapi import HTTPException
from sqlalchemy import func,select
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.db import engine
from app.models import (AccessGrant,AuditEvent,CampaignEvidence,EvidenceAssessment,
                        MonitoringCampaign,SocialListeningResult,SocialListeningRun,User)
from app.inbox_human_gate import review_source
from app.inbox_human_corrections import decide_information,DecisionIn,correct_field,FieldCorrectionIn,correction_history
from app.inbox_human_full_review_v1868 import (
    FieldPatch, FullReviewBatch, SecondReviewIn, ManualEvidenceIn,
    FIELD_GROUPS,full_review,save_full_review,secondary_review,
    manual_intake_create,manual_intake_list, report_source_error, SourceErrorIn, _safe_url, _value,
)
from app.inbox_human_handoff import gate2_handoff_preview,source_feedback
from scripts.seed_gate1_render_qa_v1866 import ADMIN_EMAIL,VIEWER_EMAIL,bootstrap


def _local_only(monkeypatch):
    if os.getenv("BAWASLU_ALLOW_ISOLATED_DB_TEST")!="YES":
        pytest.skip("Opt-in disposable localhost PostgreSQL CI only")
    for k,v in {
        "BAWASLU_INBOX_GATE1_READ_ENABLED":"true",
        "BAWASLU_INBOX_GATE1_WRITE_ENABLED":"true",
        "BAWASLU_INBOX_GATE1_PILOT_MODE":"staging",
        "BAWASLU_INBOX_GATE1_PILOT_CAMPAIGN_IDS":"9",
        "BAWASLU_INBOX_GATE1_REAL_QA_CAMPAIGN_ID":"9",
        "BAWASLU_INBOX_GATE1_REAL_QA_CONFIRM":"POLITIK_UANG_AUDIT_ONLY",
    }.items():monkeypatch.setenv(k,v)


def test_full_field_workbench_and_manual_intake(monkeypatch):
    _local_only(monkeypatch)
    bootstrap()
    with Session(engine) as db:
        admin=db.scalar(select(User).where(User.email==ADMIN_EMAIL))
        viewer=db.scalar(select(User).where(User.email==VIEWER_EMAIL))
        admin_grant=db.scalar(select(AccessGrant).where(AccessGrant.user_id==admin.id))
        run=db.scalar(select(SocialListeningRun))
        reviewer=User(email="second-gate1-reviewer@example.invalid",
                      full_name="Independent CI reviewer",password_hash=hash_password("Second-CI-only-reviewer-1868!"))
        db.add(reviewer);db.flush()
        db.add(AccessGrant(user_id=reviewer.id,access_role="National Administrator",
                           geographic_scope="Nationwide",permissions_json=admin_grant.permissions_json,
                           status="Active"))
        for i in range(2,9):
            db.add(MonitoringCampaign(name=f"Other QA {i}",status="DRAFT",created_by=str(admin.id)))
        db.flush()
        campaign=MonitoringCampaign(name="Politik Uang",status="DRAFT",created_by=str(admin.id))
        db.add(campaign);db.flush()
        assert campaign.id==9
        source=SocialListeningResult(run_id=run.id,provider="QA_CI_ONLY",
                                     provider_result_id="FAKE-1868",
                                     platform="youtube",canonical_url="https://example.invalid/source",
                                     author_name="Unverified API author",
                                     text_content="Fictional provider text: politics",
                                     content_fingerprint="full-qa-ci-1868")
        db.add(source);db.flush()
        db.add(CampaignEvidence(campaign_id=9,result_id=source.id,match_method="KEYWORD"))
        ai=EvidenceAssessment(campaign_id=9,result_id=source.id,assessment_version=2,
                              model_version="FICTIONAL_CI",relevance_label="RELEVANT",
                              sentiment="NEUTRAL",explanation="Fictional assessment")
        db.add(ai);db.commit()
        sid=source.id;aid=ai.id
        before_source=db.scalar(select(func.count()).select_from(SocialListeningResult))
        before_ai=db.scalar(select(func.count()).select_from(EvidenceAssessment))
        detail=review_source(9,sid,admin,db)
        snapshot=full_review(9,sid,admin,db)
        assert len(FIELD_GROUPS)==3
        assert snapshot["can_edit"] is True and snapshot["revision"]==0
        assert len(snapshot["review_areas"])==8
        assert snapshot["can_complete_missing"] is True
        assert snapshot["review_summary"]["framework_dimensions"]==8
        assert snapshot["fields"]["author_name"]["original"]=="Unverified API author"
        assert snapshot["fields"]["author_name"]["effective"]=="Unverified API author"
        reported=report_source_error(9,sid,SourceErrorIn(
            field="engagement_likes",expected_assessment_id=aid,
            expected_source_digest=detail["source_integrity_digest"]),admin,db)
        assert reported["saved"] and reported["status"]=="REPORTED_UNVERIFIED"
        assert reported["source_overridden"] is False
        reported_view=full_review(9,sid,admin,db)
        assert reported_view["source_error_reports"][0]["field"]=="engagement_likes"
        assert reported_view["revision"]==0
        assert reported_view["can_correct_source"] is True
        assert reported_view["can_report_data_error"] is True
        with pytest.raises(HTTPException) as viewer_report:
            report_source_error(9,sid,SourceErrorIn(
                field="transcript",expected_assessment_id=aid,
                expected_source_digest=detail["source_integrity_digest"]),viewer,db)
        assert viewer_report.value.status_code==403
        assert db.get(SocialListeningResult,sid).platform=="youtube"
        assert db.get(EvidenceAssessment,aid).sentiment=="NEUTRAL"
        # Invalid incident dates must not enter the audit ledger or change revisions.
        for invalid_date in ('2026-02-30','2026-13-01','2026-12-01T25:00'):
            with pytest.raises(HTTPException) as invalid:
                save_full_review(9,sid,FullReviewBatch(
                    fields=[FieldPatch(field='incident_date',value=invalid_date,
                        field_reason='Verify the reported incident date')],
                    expected_revision=0,expected_assessment_id=aid,
                    expected_source_digest=detail['source_integrity_digest'],
                    reason='Check invalid incident date rejection'),admin,db)
            assert invalid.value.status_code==422
            assert full_review(9,sid,admin,db)['revision']==0
        for bad_reason in (' '*12,'Automatic Gate 1 audit note: officer adjusted effective relevance'):
            with pytest.raises(HTTPException) as missing_reason:
                correct_field(9,sid,FieldCorrectionIn(field='relevance',value='UNCERTAIN',
                    expected_revision=detail['relevance_revision'],expected_assessment_id=aid,
                    expected_source_digest=detail['source_integrity_digest'],reason=bad_reason),admin,db)
            assert missing_reason.value.status_code==422
        assert review_source(9,sid,admin,db)['effective_relevance']=='RELEVANT'
        patches=[
            FieldPatch(field="author_name",value="Officer supplied author",
                       verification="SOURCE_CONFIRMED",evidence_url="https://example.invalid/author",
                       field_reason="Original author checked against public page"),
            FieldPatch(field="transcript",value="Fictional checked transcript missing in API",
                       mode="MISSING_PROVIDER",verification="OFFICER_SUPPLIED",
                       field_reason="The provider response was missing transcript"),
            FieldPatch(field="evidence_quality",value="PARTIAL",
                       field_reason="API response omits part of the content"),
        ]
        req=FullReviewBatch(fields=patches,expected_revision=0,expected_assessment_id=aid,
                             expected_source_digest=detail["source_integrity_digest"],
                             reason="Field-by-field correction for fictional QA data")
        result=save_full_review(9,sid,req,admin,db)
        assert result["saved"] and result["fields_saved"]==3
        assert result["secondary_review_required"]
        after=full_review(9,sid,admin,db)
        assert after["revision"]==result["revision"]
        assert after["fields"]["author_name"]["original"]=="Unverified API author"
        assert after["fields"]["author_name"]["effective"]=="Officer supplied author"
        assert after["fields"]["transcript"]["verification"]=="OFFICER_SUPPLIED"
        assert after["secondary_review"]["status"]=="PENDING"
        assert after["can_secondary_review"] is False
        assert full_review(9,sid,reviewer,db)["can_secondary_review"] is True
        assert db.get(SocialListeningResult,sid).author_name=="Unverified API author"
        assert db.get(EvidenceAssessment,aid).relevance_label=="RELEVANT"
        assert db.scalar(select(func.count()).select_from(SocialListeningResult))==before_source
        assert db.scalar(select(func.count()).select_from(EvidenceAssessment))==before_ai
        with pytest.raises(HTTPException) as stale:
            save_full_review(9,sid,req,admin,db)
        assert stale.value.status_code==409
        with pytest.raises(HTTPException) as self_review:
            secondary_review(9,sid,SecondReviewIn(
                expected_revision=result["revision"],expected_assessment_id=aid,
                expected_source_digest=detail["source_integrity_digest"],
                status="APPROVED",reason="Second reviewer cannot be the first"),admin,db)
        assert self_review.value.status_code==403
        decision=DecisionIn(status="OFFICER_VERIFIED",expected_revision=0,
                            expected_assessment_id=aid,expected_sentiment_revision=0,
                            expected_source_digest=detail["source_integrity_digest"],
                            expected_enrichment_revision=result["revision"],
                            reason="Information reviewed with supporting data")
        with pytest.raises(HTTPException) as needs_second:
            decide_information(9,sid,decision,admin,db)
        assert needs_second.value.status_code==422
        with pytest.raises(HTTPException) as viewer_error:
            save_full_review(9,sid,FullReviewBatch(
                fields=[FieldPatch(field="language",value="id",
                    field_reason="Viewer not authorized to correct sources")],
                expected_revision=result["revision"],expected_assessment_id=aid,
                expected_source_digest=detail["source_integrity_digest"],
                reason="Viewer should never write corrections"),viewer,db)
        assert viewer_error.value.status_code==403
        reviewed=secondary_review(9,sid,SecondReviewIn(
            expected_revision=result["revision"],expected_assessment_id=aid,
            expected_source_digest=detail["source_integrity_digest"],
            status="APPROVED",reason="Independently checked fictional author metadata"),reviewer,db)
        assert reviewed["saved"] and reviewed["status"]=="APPROVED"
        assert full_review(9,sid,admin,db)["secondary_review"]["status"]=="APPROVED"
        assert full_review(9,sid,admin,db)["can_secondary_review"] is False
        assert decide_information(9,sid,decision,admin,db)["saved"]
        assert review_source(9,sid,admin,db)["information_review_status"]=="OFFICER_VERIFIED"
        feedback=source_feedback(9,sid,admin,db)
        assert any(f["field"]=="enrichment" and f["correction_current"] for f in feedback["items"])
        packet=gate2_handoff_preview(9,sid,admin,db)
        assert packet["readiness"]=="BLOCKED"
        assert "QA_CAMPAIGN_NOT_ELIGIBLE_FOR_PUBLICATION" in packet["review_blockers"]
        assert packet["command_centre_published"] is False
        # A later routine edit by B must not let A approve A's earlier sensitive edit.
        third=User(email="third-gate1-reviewer@example.invalid",
                   full_name="Third CI reviewer",password_hash=hash_password("Third-CI-only-reviewer-1893!"))
        db.add(third);db.flush()
        db.add(AccessGrant(user_id=third.id,access_role="National Administrator",
                           geographic_scope="Nationwide",permissions_json=admin_grant.permissions_json,
                           status="Active"))
        db.commit()
        with pytest.raises(HTTPException) as padded_reason:
            save_full_review(9,sid,FullReviewBatch(
                fields=[FieldPatch(field="officer_notes",value="Fictional routine note",
                                   field_reason="Valid fictional note reason")],
                expected_revision=result["revision"],expected_assessment_id=aid,
                expected_source_digest=detail["source_integrity_digest"],
                reason="          "),reviewer,db)
        assert padded_reason.value.status_code==422
        routine=save_full_review(9,sid,FullReviewBatch(
            fields=[FieldPatch(field="officer_notes",value="Fictional routine note",
                               field_reason="Valid fictional note reason")],
            expected_revision=result["revision"],expected_assessment_id=aid,
            expected_source_digest=detail["source_integrity_digest"],
            reason="Routine QA note added independently"),reviewer,db)
        assert routine["secondary_review_required"] is True
        assert full_review(9,sid,admin,db)["can_secondary_review"] is False
        assert full_review(9,sid,reviewer,db)["can_secondary_review"] is False
        assert full_review(9,sid,third,db)["can_secondary_review"] is True
        assert review_source(9,sid,admin,db)["information_review_status"]=="REVALIDATION_REQUIRED"
        independent=SecondReviewIn(expected_revision=routine["revision"],
            expected_assessment_id=aid,expected_source_digest=detail["source_integrity_digest"],
            status="APPROVED",reason="Independent review of all current corrections")
        for maker in (admin,reviewer):
            with pytest.raises(HTTPException) as conflict:
                secondary_review(9,sid,independent,maker,db)
            assert conflict.value.status_code==403
        assert secondary_review(9,sid,independent,third,db)["saved"]
        assert full_review(9,sid,third,db)["secondary_review"]["status"]=="APPROVED"
        assert gate2_handoff_preview(9,sid,third,db)["readiness"]=="BLOCKED"
        manual=manual_intake_create(9,ManualEvidenceIn(
            platform="youtube",title="API missed a fictional post",
            text_content="Fictional manually sourced missing post for QA only.",
            source_url="https://example.invalid/manual-evidence",
            reason="Provider API did not return this fictional post"),admin,db)
        assert manual["saved"] and manual["status"]=="QA_UNVERIFIED"
        assert manual["created_in_social_listening"] is False
        records=manual_intake_list(9,admin,db)
        assert records["items"][0]["title"]=="API missed a fictional post"
        assert records["items"][0]["status"]=="QA_UNVERIFIED"
        assert db.scalar(select(func.count()).select_from(SocialListeningResult))==before_source
        assert db.scalar(select(func.count()).select_from(EvidenceAssessment))==before_ai
        with pytest.raises(HTTPException) as badurl:
            _safe_url("javascript:alert(1)",True)
        assert badurl.value.status_code==422
        db.add(CampaignEvidence(campaign_id=8,result_id=sid,match_method="KEYWORD"))
        db.commit()
        shared_view=full_review(9,sid,admin,db)
        assert shared_view["can_edit"] is True
        assert set(shared_view["assessment_fields"])=={"relevance","information_type","candidate_names","political_parties","organizations","incident_jurisdiction","geographic_context","topic_labels","narrative","public_concerns","evidence_quality","verification_gaps"}
        with pytest.raises(HTTPException) as shared:
            save_full_review(9,sid,FullReviewBatch(
                fields=[FieldPatch(field="language",value="id",
                     field_reason="Shared source must not be corrected")],
                expected_revision=result["revision"],expected_assessment_id=aid,
                expected_source_digest=detail["source_integrity_digest"],
                reason="Disallow source changes on cross-linked QA evidence"),admin,db)
        assert shared.value.status_code==403
        saved_type=save_full_review(9,sid,FullReviewBatch(
            fields=[FieldPatch(field="information_type",value="GENERAL_ELECTION_INTELLIGENCE",
                 field_reason="Source context supports general election intelligence",
                 correction_basis="CONTEXT_ERROR")],
            expected_revision=shared_view["revision"],expected_assessment_id=aid,
            expected_source_digest=detail["source_integrity_digest"],
            reason="Correct information type using the original source context"),admin,db)
        assert saved_type["saved"] is True
        effective=full_review(9,sid,admin,db)
        assert effective["fields"]["information_type"]["effective"]=="GENERAL_ELECTION_INTELLIGENCE"
        assert db.scalar(select(func.count()).select_from(SocialListeningResult))==before_source
        assert db.scalar(select(func.count()).select_from(EvidenceAssessment))==before_ai
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(
            AuditEvent.action=="GATE1_QA_FULL_RECORD_ENRICHED"))==3


def test_ui_and_server_safety_contract():
    from pathlib import Path
    root=Path(__file__).parents[2]
    ui=(root/"frontend/src/components/intel/Gate1FullWorkbench.jsx").read_text()
    api=(root/"frontend/src/api/base44Client.js").read_text()
    assert 'gate1-full-field-workbench' in ui
    assert 'gate1-manual-intake' in ui
    assert 'gate1-secondary-review' in ui
    assert 'saveFullReview:' in api
    assert 'manualIntake:' in api
    backend=(root/"backend/app/inbox_human_full_review_v1868.py").read_text()
    assert "official_intelligence_published" in backend
    assert "original_source_preserved" in backend


@pytest.mark.parametrize('value',['2024-02-29','2026-12-01','2026-12-01T12:30:00Z','2026-12-01T12:30+08:00'])
def test_dev2_valid_calendar_dates(value):
    assert _value('incident_date',value)==value


@pytest.mark.parametrize('value',['2026-02-29','2026-04-31','2026-00-01','2026-12-01T12:99','2026-12-01T12:30+99:00'])
def test_dev2_invalid_calendar_dates(value):
    with pytest.raises(HTTPException) as invalid:
        _value('incident_date',value)
    assert invalid.value.status_code==422

def test_full_review_batch_accepts_election_relevance_and_correction_basis():
    patch=FieldPatch(
        field="relevance",
        value="UNCERTAIN",
        correction_basis="SOURCE_MISMATCH",
        field_reason="The source context supports an uncertain relevance value",
    )
    batch=FullReviewBatch(
        fields=[patch],
        expected_revision=0,
        expected_relevance_revision=2,
        expected_assessment_id=1,
        expected_source_digest="a"*64,
        reason="Officer staged a relevance correction after reviewing the evidence",
    )
    assert batch.fields[0].field=="relevance"
    assert batch.fields[0].correction_basis=="SOURCE_MISMATCH"
    assert batch.expected_relevance_revision==2
    assert _value("relevance","UNCERTAIN")=="UNCERTAIN"
    with pytest.raises(HTTPException) as invalid:
        _value("relevance","NOT_RELEVANT")
    assert invalid.value.status_code==422
