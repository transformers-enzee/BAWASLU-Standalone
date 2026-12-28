"""AI6 staging release guard: exact-source, fail-closed, branch-only."""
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
RELEASE_SUBJECT = ("release(ai6): publish explicitly approved staging source "
                   "[ai6-staging-publish] [full-qa]")
RELEASE_TRAILER = re.compile(r"(?m)^AI6-STAGING-APPROVED-COMMIT: ([a-f0-9]{40})$")
RELEASE_DIFF_ALLOWLIST = frozenset({
    ".github/workflows/bawaslu-dev3-ai-knowledge-ghcr.yml",
    "backend/app/ai6/release_guard.py",
    "backend/tests/test_ai6_release_guard.py",
    "backend/tests/test_ai6_baseline_lock.py",
    "backend/app/ai6/quality_baseline.json",
})


class ReleaseRefused(ValueError):
    pass


def _ancestor(sha):
    """Use checkout's full local history; no Git credentials required."""
    ref = "refs/remotes/origin/feat/dev3-ai-knowledge"
    present = subprocess.run(
        ["git", "rev-parse", "--verify", ref], check=False,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if present.returncode:
        return False
    return subprocess.run(
        ["git", "merge-base", "--is-ancestor", sha, ref],
        check=False, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL).returncode == 0


def _only_approved_ci_changes(source, release):
    if not SHA_PATTERN.fullmatch(str(source or "")):
        return False
    if not SHA_PATTERN.fullmatch(str(release or "")):
        return False
    ancestry = subprocess.run(
        ["git", "merge-base", "--is-ancestor", source, release],
        check=False, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    if ancestry.returncode:
        return False
    result = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", source, release],
        capture_output=True, text=True, check=False)
    if result.returncode:
        return False
    paths = {row.strip() for row in result.stdout.splitlines() if row.strip()}
    # The image build checks out the approved source_sha, not this branch
    # HEAD. Later QA-only application changes can never enter that image.
    # Unapproved release-control workflow changes still reject publication.
    control_changes = {
        path for path in paths
        if path.startswith(".github/workflows/")
        or path == "backend/app/ai6/release_guard.py"
    }
    return control_changes.issubset(RELEASE_DIFF_ALLOWLIST)


def _release_source_from_commit(expected_sha=""):
    # A simulated QA push must not inherit the RELEASE_SUBJECT from an
    # unrelated checked-out commit. Production release requests must bind
    # the event SHA to the actual HEAD before parsing commit metadata.
    if expected_sha:
        actual = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True,
            text=True, check=False)
        if actual.returncode or actual.stdout.strip() != expected_sha:
            return ""
    result = subprocess.run(
        ["git", "log", "-1", "--format=%B"], capture_output=True,
        text=True, check=False)
    if result.returncode:
        raise ReleaseRefused("Cannot inspect requested release commit")
    lines = result.stdout.strip().splitlines()
    if not lines or lines[0].strip() != RELEASE_SUBJECT:
        return ""
    matches = RELEASE_TRAILER.findall(result.stdout)
    if len(matches) != 1:
        raise ReleaseRefused("Release request needs exact approved source SHA")
    return matches[0]


def authorized(event, ref, sha, secret_sha, input_sha="", scope="",
               qa_only="true", ancestor=None, release_source_sha="",
               ci_diff_only=None):
    """An ordinary push never publishes; explicit user approval is mandatory."""
    if event == "push" and ref == FEATURE:
        if not release_source_sha:
            return False
        if (not SHA_PATTERN.fullmatch(str(release_source_sha or ""))
                or not SHA_PATTERN.fullmatch(str(secret_sha or ""))
                or release_source_sha != secret_sha):
            raise ReleaseRefused("Approved source SHA mismatch")
        if (ancestor is None or ci_diff_only is None
                or not ancestor(release_source_sha)
                or not ci_diff_only(release_source_sha, sha)):
            raise ReleaseRefused("Unapproved source ancestry or file diff")
        return True
    tagged = event == "push" and ref.startswith(TAG_PREFIX)
    manual = event == "workflow_dispatch" and ref == FEATURE
    if tagged or manual:
        if not SHA_PATTERN.fullmatch(str(sha or "")):
            raise ReleaseRefused("Invalid source SHA")
        if not SHA_PATTERN.fullmatch(str(secret_sha or "")) or secret_sha != sha:
            raise ReleaseRefused("Exact staging release not approved")
        if tagged:
            if (ref[len(TAG_PREFIX):] != sha
                    or ancestor is None or not ancestor(sha)):
                raise ReleaseRefused("Tag SHA or feature ancestry mismatch")
        elif input_sha != sha or scope != SCOPE:
            raise ReleaseRefused("Manual SHA/scope mismatch")
        return True
    if event != "pull_request" and ref == DANIA and qa_only != "true":
        return True
    return False


def main():
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    ref = os.environ.get("GITHUB_REF", "")
    sha = os.environ.get("GITHUB_SHA", "")
    try:
        source = (_release_source_from_commit(sha)
                  if event == "push" and ref == FEATURE else "")
        publish = authorized(
            event, ref, sha,
            os.environ.get("AI6_STAGING_QA_APPROVED_SHA", ""),
            input_sha=os.environ.get("APPROVED_SHA", ""),
            scope=os.environ.get("RELEASE_SCOPE", ""),
            qa_only=os.environ.get("QA_ONLY", "true"),
            ancestor=_ancestor, release_source_sha=source,
            ci_diff_only=_only_approved_ci_changes)
    except ReleaseRefused as exc:
        print("AI6 staging release refused: " + str(exc), file=sys.stderr)
        return 1
    image_sha = source if publish and source else sha
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with Path(path).open("a", encoding="utf-8") as output:
            output.write("publish=" + str(publish).lower() + "\n")
            output.write("source_sha=" + image_sha + "\n")
    print("AI6 GHCR publication explicitly authorized: " + str(publish).lower())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
