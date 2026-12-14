"""v186.7: Politk Uang remains READ-ONLY under the synthetic-only QA policy.

The positive append-only correction path is exercised in the dedicated
synthetic localhost pilot. Ordinary / Politk Uang evidence must fail closed.
"""
import os
import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import engine
from app.models import (
    AuditEvent, CampaignEvidence, EvidenceAssessment, MonitoringCampaign,
    SocialListeningRun, SocialListeningResult, User,
)
from app.officer_sentiment import OfficerSentimentCorrection
from app.inbox_human_gate import review_source
from app.inbox_human_corrections import (
    correct_field, decide_information, restore_field,
    FieldCorrectionIn, DecisionIn, RestoreIn,
)
from app.inbox_human_handoff import gate2_handoff_preview
from app.inbox_gate_real_qa_v1867 import QA_ID, QA_NAME, qa_write_opt_in
from scripts.seed_gate1_render_qa_v1866 import ADMIN_EMAIL, VIEWER_EMAIL, bootstrap


def test_politik_uang_is_read_only_even_with_legacy_write_opt_in(monkeypatch):
    if os.getenv("BAWASLU_ALLOW_ISOLATED_DB_TEST") != "YES":
        pytest.skip("Disposable localhost PostgreSQL only")
    for key, value in {
        "BAWASLU_INBOX_GATE1_READ_ENABLED": "true",
        "BAWASLU_INBOX_GATE1_WRITE_ENABLED": "true",
        "BAWASLU_INBOX_GATE1_PILOT_MODE": "staging",
        "BAWASLU_INBOX_GATE1_PILOT_CAMPAIGN_IDS": "9",
        "BAWASLU_INBOX_GATE1_REAL_QA_CAMPAIGN_ID": "9",
        "BAWASLU_INBOX_GATE1_REAL_QA_CONFIRM": "POLITIK_UANG_AUDIT_ONLY",
    }.items():
        monkeypatch.setenv(key, value)
    bootstrap()  # May only target isolated localhost CI; never shared Supabase.
    with Session(engine) as db:
        admin = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
        viewer = db.scalar(select(User).where(User.email == VIEWER_EMAIL))
        run = db.scalar(select(SocialListeningRun))
        assert admin is not None and viewer is not None and run is not None
        for i in range(2, 9):
            db.add(MonitoringCampaign(
                name=f"Other test campaign {i}", status="DRAFT",
                created_by=str(admin.id)))
        db.flush()
        campaign = MonitoringCampaign(
            name=QA_NAME, status="DRAFT", created_by=str(admin.id),
            description="Fictional CI replica of campaign 9.")
        db.add(campaign)
        db.flush()
        assert campaign.id == QA_ID and qa_write_opt_in(campaign)
        source = SocialListeningResult(
            run_id=run.id, provider="SC_DISPOSABLE_QA_ONLY",
            provider_result_id="QA-1867-FAKE", platform="youtube",
            canonical_url="https://example.invalid/qa1867",
            text_content="Fictional money politics post test",
            review_state="DISCOVERED", content_fingerprint="fictional-qa-1867")
        db.add(source)
        db.flush()
        db.add(CampaignEvidence(
            campaign_id=QA_ID, result_id=source.id, match_method="KEYWORD"))
        assessment = EvidenceAssessment(
            campaign_id=QA_ID, result_id=source.id,
            assessment_version=2, model_version="DISPOSABLE_TEST",
            relevance_label="UNCERTAIN", sentiment="NEGATIVE")
        db.add(assessment)
        db.commit()

        counts_before = (
            db.scalar(select(func.count()).select_from(SocialListeningResult)),
            db.scalar(select(func.count()).select_from(EvidenceAssessment)),
            db.scalar(select(func.count()).select_from(OfficerSentimentCorrection)),
            db.scalar(select(func.count()).select_from(AuditEvent)),
        )
        detail = review_source(QA_ID, source.id, admin, db)
        assert detail["qa_audit_only"] is True
        assert detail["read_only"] is True
        assert detail["can_review_information"] is False
        assert detail["can_correct_relevance"] is False
        assert detail["original_ai_relevance"] == "UNCERTAIN"
        digest = detail["source_integrity_digest"]

        # Legacy campaign-specific opt-ins cannot override the new exact-source
        # synthetic provider and disposable-database authorization boundary.
        correction = FieldCorrectionIn(
            field="relevance", value="RELEVANT",
            expected_revision=detail["relevance_revision"],
            expected_assessment_id=assessment.id,
            expected_source_digest=digest,
            reason="A fictional source must stay read only")
        for officer in (admin, viewer):
            with pytest.raises(HTTPException) as denied:
                correct_field(QA_ID, source.id, correction, officer, db)
            assert denied.value.status_code == 403

        with pytest.raises(HTTPException) as denied:
            decide_information(
                QA_ID, source.id,
                DecisionIn(
                    status="OFFICER_VERIFIED", expected_revision=0,
                    expected_assessment_id=assessment.id,
                    expected_sentiment_revision=0,
                    expected_source_digest=digest,
                    reason="This ordinary fixture must remain read only"),
                admin, db)
        assert denied.value.status_code == 403

        with pytest.raises(HTTPException) as denied:
            restore_field(
                QA_ID, source.id,
                RestoreIn(
                    field="relevance", target_revision=2,
                    expected_revision=detail["relevance_revision"],
                    expected_assessment_id=assessment.id,
                    expected_source_digest=digest,
                    reason="An old QA opt in cannot restore revisions"),
                admin, db)
        assert denied.value.status_code == 403

        packet = gate2_handoff_preview(QA_ID, source.id, admin, db)
        assert packet["readiness"] == "BLOCKED"
        assert "QA_CAMPAIGN_NOT_ELIGIBLE_FOR_PUBLICATION" in packet["review_blockers"]
        assert packet["command_centre_published"] is False

        after = review_source(QA_ID, source.id, admin, db)
        assert after["effective_relevance"] == detail["effective_relevance"]
        assert after["source_integrity_digest"] == digest
        assert db.get(SocialListeningResult, source.id).text_content == "Fictional money politics post test"
        assert db.get(EvidenceAssessment, assessment.id).relevance_label == "UNCERTAIN"
        assert counts_before == (
            db.scalar(select(func.count()).select_from(SocialListeningResult)),
            db.scalar(select(func.count()).select_from(EvidenceAssessment)),
            db.scalar(select(func.count()).select_from(OfficerSentimentCorrection)),
            db.scalar(select(func.count()).select_from(AuditEvent)),
        )


def test_ui_qa_overrides_are_disclosed():
    from pathlib import Path
    ui=(Path(__file__).parents[2]/"frontend/src/components/intel/InboxHumanReview.jsx").read_text()
    assert 'gate1-real-qa-safety' in ui
    assert "realQaSelected" in ui
