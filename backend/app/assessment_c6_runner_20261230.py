"""The one executable C6 assessment runner: Phase 1, conditional Phase 2, final consolidation.

Every earlier milestone stopped one step short of a single callable path. C5 could produce a
validated Phase 1 record and a Phase 2 *plan*; it had no way to execute the plan and no final
record to read. This module is that path, and it is the only supported way to run the engine:

    source post + Phase 1 answer
        -> validated Phase 1 record          (assessment_unified_c5_20261229)
        -> conditional Phase 2 execution     (assessment_phase2_exec_20261230)
        -> final consolidation               (assessment_consolidation_20261230)

The three shapes the milestone requires are the three states of that same call:

* **Path A** - no material uncertainty, or none with additional evidence: Phase 2 reports
  ``NO_UNCERTAINTY``, makes no request and the final record equals Phase 1.
* **Path B** - an authorized, evidenced uncertainty: Phase 2 makes one targeted request (or a
  registry lookup), the deltas are validated and the final record carries them as changes.
* **Path C** - an authorized attempt whose correction is unsupported: the correction is rejected
  with a reason, no request is retried, and the final record keeps the Phase 1 value.

The runner never sends a request itself. It takes a ``send`` callable with the same shape the
C5 layer uses (``messages -> provider response``), so a mocked sender, an authored replay and a
deployment sender are interchangeable, and a caller that supplies none gets a Phase 1-only
record instead of an error. No paid provider call is made by this milestone.

``C6_ASSESSMENT_20261230_1``.
"""
from . import assessment_c6_contract_20261230 as contract
from . import assessment_consolidation_20261230 as consolidation
from . import assessment_phase2_exec_20261230 as phase2
from . import assessment_unified_c5_20261229 as unified


def assess(source, parsed, *, send=None, candidate_rows=(), cache=None, resolver=None,
           stream="SOCIAL_LISTENING", identity_context=None, channel=None, diagnostics=None,
           authorized_review=None, classification_mode=None, classification_authorization=None,
           phase2_authorization=None, budget=None):
    """One post through the complete engine. Offline, bounded and deterministic."""
    record = unified.assess(
        source, parsed, candidate_rows=candidate_rows, cache=cache, resolver=resolver,
        stream=stream, identity_context=identity_context, channel=channel,
        diagnostics=diagnostics, authorized_review=authorized_review,
        classification_mode=classification_mode,
        classification_authorization=classification_authorization,
        phase2_authorization=phase2_authorization)
    view = contract.phase1_view(record)
    execution = phase2.execute(
        record, send=send, authorization=phase2_authorization, candidate_rows=candidate_rows,
        budget=budget, view=view, diagnostics=diagnostics,
        classification_mode=classification_mode,
        classification_authorization=classification_authorization)
    return consolidation.consolidate(record, execution, authorized_review=authorized_review,
                                     view=view)


def assess_or_fail(source, parsed, **kwargs):
    """``assess`` with a technical-failure record instead of an exception.

    A validation failure is a technical status. It is never a negative assessment, never an
    officer-review case and never a reason to retry the provider.
    """
    try:
        return assess(source, parsed, **kwargs)
    except ValueError as exc:
        record = unified.failed_record(source, exc, stage="C6_VALIDATION",
                                       diagnostics=kwargs.get("diagnostics"))
        execution = {
            "version": contract.EXECUTION_VERSION,
            "interface": contract.INTERFACE_VERSION,
            "phase1_digest": None,
            "status": contract.SKIPPED,
            "mode": "CONDITIONAL_TARGETED_PHASE2",
            "authorization": phase2.authorization_block(None),
            "budget": phase2._budget(None),
            "uncertainties": [],
            "triggers": [],
            "deltas": {"accepted": [], "rejected": [], "unresolved": [],
                       "accepted_count": 0, "rejected_count": 0},
            "requests": [],
            "provider_calls_executed": 0,
            "real_provider": False,
            "technical_errors": [{"code": "C6_VALIDATION_ERROR",
                                  "detail": str(exc)[:300]}],
            "diagnostics": list(kwargs.get("diagnostics") or []),
            "registry": {"version": None, "status": None, "phase1_registry_version": None},
            "rule": contract.RULE,
            "phase1_repeated": False,
            "second_ai_verifier": False,
        }
        return {
            "contract": contract.CONTRACT,
            "version": contract.CONSOLIDATION_VERSION,
            "status": "FAILED",
            "phase1": record,
            "phase2_execution": execution,
            "final": None,
            "technical_status": {"status": "FAILED", "stage": "C6_VALIDATION",
                                 "error": type(exc).__name__, "detail": str(exc)[:500],
                                 "review_reason_raised": False},
            "versions": {"c6": contract.CONTRACT, "interface": contract.INTERFACE_VERSION,
                         "execution": contract.EXECUTION_VERSION,
                         "consolidation": contract.CONSOLIDATION_VERSION},
        }


def validate(result):
    """The runner's own contract check, for a caller that wants to assert a complete result."""
    if result.get("contract") != contract.CONTRACT:
        raise ValueError("Wrong C6 contract")
    if result.get("status") == "FAILED":
        if result.get("final") is not None:
            raise ValueError("A failed run has no final assessment")
        return True
    if result.get("phase1") is None or result.get("final") is None:
        raise ValueError("A completed run needs Phase 1 and a final assessment")
    consolidation.validate_consolidated(result)
    phase2.validate_execution(result["phase2_execution"])
    return True


__all__ = ["assess", "assess_or_fail", "validate"]
