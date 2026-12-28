"""Fail-closed staging publication approval for the AI6 feature branch."""
import os
import re
import subprocess
import sys
from pathlib import Path

FEATURE = "refs/heads/feat/dev3-ai-knowledge"
DANIA = "refs/heads/feat/dania-unified-conversation-history"
TAG_PREFIX = "refs/tags/ai6-staging-qa-approved-"
SCOPE = "STAGING_QA_ONLY"
SHA_PATTERN = re.compile(r"^[a-f0-9]{40}$")


class ReleaseRefused(ValueError):
    pass


def _ancestor(sha):
    ref = "refs/remotes/origin/feat/dev3-ai-knowledge"
    fetch = subprocess.run(
        ["git", "fetch", "--quiet", "--no-tags", "origin",
         "+refs/heads/feat/dev3-ai-knowledge:" + ref],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if fetch.returncode:
        return False
    return subprocess.run(
        ["git", "merge-base", "--is-ancestor", sha, ref],
        check=False, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL).returncode == 0


def authorized(event, ref, sha, secret_sha, input_sha="", scope="",
               qa_only="true", ancestor=None):
    """Only explicitly approved tag and exact source SHA may publish AI6.

    Existing behavior of the independent DANIA branch is preserved.
    """
    if event == "push" and ref == FEATURE:
        return False
    tag = event == "push" and ref.startswith(TAG_PREFIX)
    manual = event == "workflow_dispatch" and ref == FEATURE
    if tag or manual:
        if not SHA_PATTERN.fullmatch(str(sha or "")):
            raise ReleaseRefused("Invalid source SHA")
        if not SHA_PATTERN.fullmatch(str(secret_sha or "")) or secret_sha != sha:
            raise ReleaseRefused("Exact staging release not approved")
        if tag:
            if ref[len(TAG_PREFIX):] != sha or ancestor is None or not ancestor(sha):
                raise ReleaseRefused("Tag SHA or AI6 branch ancestry mismatch")
        elif input_sha != sha or scope != SCOPE:
            raise ReleaseRefused("Manual SHA/scope mismatch")
        return True
    if event != "pull_request" and ref == DANIA and qa_only != "true":
        return True
    return False


def main():
    try:
        publish = authorized(
            os.environ.get("GITHUB_EVENT_NAME", ""),
            os.environ.get("GITHUB_REF", ""),
            os.environ.get("GITHUB_SHA", ""),
            os.environ.get("AI6_STAGING_QA_APPROVED_SHA", ""),
            input_sha=os.environ.get("APPROVED_SHA", ""),
            scope=os.environ.get("RELEASE_SCOPE", ""),
            qa_only=os.environ.get("QA_ONLY", "true"), ancestor=_ancestor)
    except ReleaseRefused as exc:
        print("AI6 release refused: " + str(exc), file=sys.stderr)
        return 1
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with Path(output).open("a", encoding="utf-8") as file:
            file.write("publish=" + str(publish).lower() + "\n")
    print("AI6 GHCR publication explicitly authorized: " + str(publish).lower())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
