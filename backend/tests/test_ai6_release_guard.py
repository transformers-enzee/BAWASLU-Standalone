"""Offline CI-only staging release authorization tests."""
import os
import subprocess
import sys
import pytest
from app.ai6 import release_guard as gate

SHA = "a" * 40
OTHER = "b" * 40
TAG = gate.TAG_PREFIX + SHA


def test_normal_feature_push_never_publishes():
    assert gate.authorized("push", gate.FEATURE, SHA, SHA,
                           qa_only="false", ancestor=lambda _: True) is False


def test_authorized_exact_sha_tag_requires_branch_ancestry():
    assert gate.authorized("push", TAG, SHA, SHA,
                           ancestor=lambda _: True) is True


@pytest.mark.parametrize("ref,sha,secret,ancestry", [
    (TAG, SHA, "", True),
    (TAG, SHA, OTHER, True),
    (gate.TAG_PREFIX + OTHER, SHA, SHA, True),
    (gate.TAG_PREFIX + "invalid", SHA, SHA, True),
    (TAG, SHA, SHA, False),
    (TAG, "invalid", SHA, True),
])
def test_bad_tag_missing_secret_or_wrong_sha_is_rejected(ref, sha, secret, ancestry):
    with pytest.raises(gate.ReleaseRefused):
        gate.authorized("push", ref, sha, secret,
                        ancestor=lambda _: ancestry)


def test_unrelated_tag_and_pr_never_publish():
    assert gate.authorized("push", "refs/tags/other", SHA, SHA) is False
    assert gate.authorized("pull_request", gate.FEATURE, SHA, SHA) is False


def test_dispatch_compatibility_requires_approval_and_staging_scope():
    assert gate.authorized("workflow_dispatch", gate.FEATURE, SHA, SHA,
                           input_sha=SHA, scope=gate.SCOPE) is True
    with pytest.raises(gate.ReleaseRefused):
        gate.authorized("workflow_dispatch", gate.FEATURE, SHA, SHA,
                        input_sha=SHA, scope="PRODUCTION")


def test_unrelated_dania_branch_behavior_stays_unchanged():
    assert gate.authorized("push", gate.DANIA, SHA, "",
                           qa_only="false") is True
    assert gate.authorized("push", gate.DANIA, SHA, "",
                           qa_only="true") is False


def test_normal_push_script_reports_false(tmp_path):
    output = tmp_path / "gate.txt"
    env = {**os.environ, "GITHUB_EVENT_NAME": "push",
           "GITHUB_REF": gate.FEATURE, "GITHUB_SHA": SHA,
           "AI6_STAGING_QA_APPROVED_SHA": "", "GITHUB_OUTPUT": str(output)}
    result = subprocess.run([sys.executable, gate.__file__],
                            env=env, text=True, capture_output=True)
    assert result.returncode == 0
    # A QA-only push must never publish, but the release guard now emits
    # the exact source SHA as diagnostic metadata even for non-releases.
    assert output.read_text().splitlines() == [
        "publish=false", "source_sha=" + SHA,
    ]


def test_unapproved_tag_script_fails_closed(tmp_path):
    output = tmp_path / "gate.txt"
    env = {**os.environ, "GITHUB_EVENT_NAME": "push",
           "GITHUB_REF": TAG, "GITHUB_SHA": SHA,
           "AI6_STAGING_QA_APPROVED_SHA": "", "GITHUB_OUTPUT": str(output)}
    result = subprocess.run([sys.executable, gate.__file__],
                            env=env, text=True, capture_output=True)
    assert result.returncode != 0
    assert not output.exists()



def test_gpt_approved_release_commit_uses_exact_source_sha():
    release = "c" * 40
    assert gate.authorized(
        "push", gate.FEATURE, release, SHA,
        release_source_sha=SHA, ancestor=lambda source: source == SHA,
        ci_diff_only=lambda source, commit: source == SHA and commit == release,
    ) is True


@pytest.mark.parametrize("secret,requested", [
    ("", SHA), (OTHER, SHA), (SHA, OTHER),
])
def test_release_request_must_match_secret(secret, requested):
    with pytest.raises(gate.ReleaseRefused):
        gate.authorized("push", gate.FEATURE, "c" * 40, secret,
                        release_source_sha=requested,
                        ancestor=lambda _: True, ci_diff_only=lambda *_: True)


def test_unapproved_application_change_cannot_publish():
    assert "backend/app/ai5/engine.py" not in gate.RELEASE_DIFF_ALLOWLIST
    assert "backend/app/ai6/verification.py" not in gate.RELEASE_DIFF_ALLOWLIST
    with pytest.raises(gate.ReleaseRefused):
        gate.authorized("push", gate.FEATURE, "c" * 40, SHA,
                        release_source_sha=SHA,
                        ancestor=lambda _: True, ci_diff_only=lambda *_: False)


def test_release_request_parser_is_exact_and_ordinary_pushes_remain_qa(monkeypatch):
    class Result:
        returncode = 0
        def __init__(self, text):
            self.stdout = text
    monkeypatch.setattr(gate.subprocess, "run",
                        lambda *a, **k: Result("ordinary QA commit"))
    assert gate._release_source_from_commit() == ""
    valid = gate.RELEASE_SUBJECT + "\n\nAI6-STAGING-APPROVED-COMMIT: " + SHA
    monkeypatch.setattr(gate.subprocess, "run",
                        lambda *a, **k: Result(valid))
    assert gate._release_source_from_commit() == SHA
    monkeypatch.setattr(gate.subprocess, "run",
                        lambda *a, **k: Result(gate.RELEASE_SUBJECT))
    with pytest.raises(gate.ReleaseRefused):
        gate._release_source_from_commit()


def test_release_ci_allowlist_cannot_include_application_files():
    assert gate.RELEASE_DIFF_ALLOWLIST == frozenset({
        ".github/workflows/bawaslu-dev3-ai-knowledge-ghcr.yml",
        "backend/app/ai6/release_guard.py",
        "backend/tests/test_ai6_release_guard.py",
        "backend/tests/test_ai6_baseline_lock.py",
        "backend/app/ai6/quality_baseline.json",
    })



def test_pinned_source_release_rejects_unapproved_workflow_not_newer_app(monkeypatch):
    class Checked:
        returncode = 0
        def __init__(self, stdout=""):
            self.stdout = stdout

    def app_only(args, **kwargs):
        if args[:3] == ["git", "diff", "--name-only"]:
            return Checked("backend/app/ai6/recovery.py\n")
        return Checked()

    monkeypatch.setattr(gate.subprocess, "run", app_only)
    assert gate._only_approved_ci_changes(SHA, "c" * 40)

    def malicious_workflow(args, **kwargs):
        if args[:3] == ["git", "diff", "--name-only"]:
            return Checked(".github/workflows/unapproved-release.yml\n")
        return Checked()

    monkeypatch.setattr(gate.subprocess, "run", malicious_workflow)
    assert not gate._only_approved_ci_changes(SHA, "c" * 40)



def test_release_request_cannot_inherit_another_checked_out_commit(monkeypatch):
    class Response:
        returncode = 0
        def __init__(self, message):
            self.stdout = message

    def fake_git(args, **kwargs):
        if args[:3] == ["git", "rev-parse", "HEAD"]:
            return Response("c" * 40 + "\n")
        return Response(
            gate.RELEASE_SUBJECT + "\n\nAI6-STAGING-APPROVED-COMMIT: " + SHA)

    monkeypatch.setattr(gate.subprocess, "run", fake_git)
    assert gate._release_source_from_commit(SHA) == ""
    assert gate._release_source_from_commit("c" * 40) == SHA
