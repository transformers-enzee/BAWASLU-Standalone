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
    assert output.read_text() == "publish=false\n"


def test_unapproved_tag_script_fails_closed(tmp_path):
    output = tmp_path / "gate.txt"
    env = {**os.environ, "GITHUB_EVENT_NAME": "push",
           "GITHUB_REF": TAG, "GITHUB_SHA": SHA,
           "AI6_STAGING_QA_APPROVED_SHA": "", "GITHUB_OUTPUT": str(output)}
    result = subprocess.run([sys.executable, gate.__file__],
                            env=env, text=True, capture_output=True)
    assert result.returncode != 0
    assert not output.exists()
