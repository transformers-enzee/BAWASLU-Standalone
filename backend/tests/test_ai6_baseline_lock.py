"""Detect silent AI6 brain changes before any QA, Docker build or staging release.

This is a candidate manifest until a user approves live answer quality. Git
blob hashes are pinned as a regression tripwire, not a substitute for external
code review, human approval or behavioral assessment.
"""
import hashlib
import json
from pathlib import Path

from app.ai6 import ai5_replica


REPO = Path(__file__).resolve().parents[2]
MANIFEST = REPO / "backend/app/ai6/quality_baseline.json"


def _git_blob(path):
    data = (REPO / path).read_bytes()
    return hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    ).hexdigest()


def test_protected_ai6_answer_modules_have_intended_exact_bytes():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["brain_profile"] == ai5_replica.PROFILE
    assert manifest["status"] in (
        "CANDIDATE_AWAITING_EXPLICIT_USER_APPROVAL",
        "APPROVED_BY_USER",
    )
    pinned = manifest["protected_git_blobs"]
    assert len(pinned) >= 15
    assert "backend/app/ai6/ai5_brain_snapshot.py" in pinned
    assert "backend/app/ai6/reasoning.py" in pinned
    assert "backend/app/ai5/engine.py" in pinned
    for filename, expected in pinned.items():
        actual = _git_blob(filename)
        assert actual == expected, (
            f"Protected AI answer contract was changed without baseline "
            f"review: {filename}. Expected git blob {expected}, got {actual}. "
            f"Requires explicit user approval, impact review and updated QA."
        )


def test_candidate_is_not_misrepresented_as_an_approved_live_release():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if manifest["status"] != "APPROVED_BY_USER":
        assert manifest["approval_reference"] is None
        assert manifest["allow_publish"] is False
        assert manifest["allow_render_deploy"] is False
    assert manifest["source_ai5_engine_git_blob"] == (
        manifest["protected_git_blobs"]["backend/app/ai5/engine.py"]
    )
    assert manifest["configuration_contract"]["source_mode"] == "WEB_ONLY"
    assert manifest["pre_replication_checkpoint"] == (
        "9d5a1c1989367f8dbb4429418bd5fd01d71c09f6"
    )


def test_no_fake_kd_pdf_first_qa_pass_while_ai6_kd_not_connected():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    known = " ".join(manifest["known_limits"])
    assert "PDF-first" in known
    assert "NOT yet wired" in known
    assert "staging" in " ".join(manifest["acceptance_required"]).lower()


def test_ai6_ghcr_release_requires_manual_exact_sha_and_staging_scope():
    workflow = (REPO / ".github/workflows/bawaslu-dev3-ai-knowledge-ghcr.yml"
                ).read_text(encoding="utf-8")
    assert "approved_commit_sha:" in workflow
    assert "staging_release_scope:" in workflow
    assert '"$GITHUB_EVENT_NAME" == "workflow_dispatch"' in workflow
    assert '"$APPROVED_SHA" == "$GITHUB_SHA"' in workflow
    assert '"$RELEASE_SCOPE" == "STAGING_QA_ONLY"' in workflow
    assert "All AI6 pushes are QA only" in workflow
    assert "if: steps.release_authorization.outputs.publish == 'true'" in workflow
    assert "push: ${{ steps.release_authorization.outputs.publish == 'true' }}" in workflow
