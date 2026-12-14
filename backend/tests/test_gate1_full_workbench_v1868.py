"""v186.8: full-field governance under current synthetic-only write containment.

The former campaign-9 positive-edit scenario is no longer authorized.
Positive synthetic-only write and row-lock tests run in the separate localhost
Gate 1 pilot; this test proves the retired campaign-9 path fails closed.
"""
import os
import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import engine
from app.models import (
    AuditEvent, CampaignEvidence, EvidenceAssessment, MonitoringCampaign,
    SocialListeningResult, SocialListeningRun, User,
)
from app.inbox_human_gate import review_source
from app.inbox_human_corrections import correct_field, FieldCorrectionIn
from app.inbox_human_full_review_v1868 import (
    FieldPatch, FullReviewBatch, SecondReviewIn, ManualEvidenceIn,
    FIELD_GROUPS, full_review, save_full_review, secondary_review,
    manual_intake_create, report_source_error, SourceErrorIn, _safe_url, _value,
)
from scripts.seed_gate1_render_qa_v1866 import ADMIN_EMAIL, bootstrap


def test_full_field_workbench_and_manual_intake_fail_closed_on_ordinary_evidence(monkeypatch):
    if os.getenv("BAWASLU_ALLOW_ISOLATED_DB_TEST") != "YES":
        pytest.skip("Disposable localhost PostgreSQL CI only")
    for key, value in {
        "BAWASLU_INBOX_GATE1_READ_ENABLED": "true",
        "BAWASLU_INBOX_GATE1_WRITE_ENABLED": "true",
        "BAWASLU_INBOX_GATE1_PILOT_MODE": "staging",
        "BAWASLU_INBOX_GATE1_PILOT_CAMPAIGN_IDS": "9",
        "BAWASLU_INBOX_GATE1_REAL_QA_CAMPAIGN_ID": "9",
        "BAWASLU_INBOX_GATE1_REAL_QA_CONFIRM": "POLITIK_UANG_AUDIT_ONLY",
    }.items():
        monkeypatch.setenv(key, value)
    bootstrap()
    with Session(engine) as db:
        admin = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
        run = db.scalar(select(SocialListeningRun))
        assert admin is not None and run is not None
        for i in range(2, 9):
            db.add(MonitoringCampaign(
                name=f"Other QA {i}", status="DRAFT",
                created_by=str(admin.id)))
        db.flush()
        campaign = MonitoringCampaign(name="Politik Uang", status="DRAFT", created_by=str(admin.id))
        db.add(campaign)
        db.flush()
        assert campaign.id == 9
        source = SocialListeningResult(
            run_id=run.id, provider="QA_CI_ONLY",
            provider_result_id="FAKE-1868", platform="youtube",
            canonical_url="https://example.invalid/source",
            author_name="Unverified API author",
            text_content="Fictional provider text: politics",
            content_fingerprint="full-qa-ci-1868")
        db.add(source)
        db.flush()
        db.add(CampaignEvidence(
            campaign_id=9, result_id=source.id, match_method="KEYWORD"))
        assessment = EvidenceAssessment(
            campaign_id=9, result_id=source.id, assessment_version=2,
            model_version="FICTIONAL_CI", relevance_label="RELEVANT",
            sentiment="NEUTRAL", explanation="Fictional assessment")
        db.add(assessment)
        db.commit()

        assert len(FIELD_GROUPS) == 3
        detail = review_source(9, source.id, admin, db)
        view = full_review(9, source.id, admin, db)
        assert view["qa_audit_only"] is True
        assert view["can_edit"] is False
        assert view["can_correct_source"] is False
        assert view["can_secondary_review"] is False
        assert view["revision"] == 0
        assert detail["can_review_information"] is False
        assert view["fields"]["author_name"]["original"] == "Unverified API author"
        assert view["fields"]["author_name"]["effective"] == "Unverified API author"

        counts_before = (
            db.scalar(select(func.count()).select_from(SocialListeningResult)),
            db.scalar(select(func.count()).select_from(EvidenceAssessment)),
            db.scalar(select(func.count()).select_from(AuditEvent)),
        )
        digest = detail["source_integrity_digest"]
        with pytest.raises(HTTPException) as denied:
            correct_field(
                9, source.id,
                FieldCorrectionIn(
                    field="relevance", value="UNCERTAIN",
                    expected_revision=detail["relevance_revision"],
                    expected_assessment_id=assessment.id,
                    expected_source_digest=digest,
                    reason="Ordinary campaign evidence cannot be changed"),
                admin, db)
        assert denied.value.status_code == 403

        batch = FullReviewBatch(
            fields=[FieldPatch(
                field="evidence_quality", value="PARTIAL",
                field_reason="Provider response is incomplete")],
            expected_revision=0, expected_assessment_id=assessment.id,
            expected_source_digest=digest,
            reason="Full field changes are restricted to synthetic QA")
        with pytest.raises(HTTPException) as denied:
            save_full_review(9, source.id, batch, admin, db)
        assert denied.value.status_code == 403

        with pytest.raises(HTTPException) as denied:
            report_source_error(
                9, source.id,
                SourceErrorIn(
                    field="engagement_likes",
                    expected_assessment_id=assessment.id,
                    expected_source_digest=digest),
                admin, db)
        assert denied.value.status_code == 403

        with pytest.raises(HTTPException) as denied:
            secondary_review(
                9, source.id,
                SecondReviewIn(
                    expected_revision=0,
                    expected_assessment_id=assessment.id,
                    expected_source_digest=digest, status="APPROVED",
                    reason="Secondary review must remain unavailable"),
                admin, db)
        assert denied.value.status_code == 403

        with pytest.raises(HTTPException) as denied:
            manual_intake_create(
                9, ManualEvidenceIn(
                    platform="youtube", title="Fictional missing post",
                    text_content="A fictional manual source that cannot be inserted.",
                    source_url="https://example.invalid/manual",
                    reason="Manual intake is not enabled for this QA campaign"),
                admin, db)
        assert denied.value.status_code == 403

        after = full_review(9, source.id, admin, db)
        assert after["revision"] == 0
        assert after["fields"]["author_name"]["original"] == "Unverified API author"
        assert db.get(SocialListeningResult, source.id).author_name == "Unverified API author"
        assert db.get(EvidenceAssessment, assessment.id).sentiment == "NEUTRAL"
        assert counts_before == (
            db.scalar(select(func.count()).select_from(SocialListeningResult)),
            db.scalar(select(func.count()).select_from(EvidenceAssessment)),
            db.scalar(select(func.count()).select_from(AuditEvent)),
        )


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
