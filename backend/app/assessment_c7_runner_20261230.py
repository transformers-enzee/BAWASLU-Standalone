"""The one callable C7 path: C6 first, then a conditional enrichment that sits beside it.

    source post + Phase 1 answer
        -> C6: Phase 1, conditional P201-P204, consolidation   (assessment_c6_runner_20261230)
        -> C7 plan: which contextual gaps are worth researching  (assessment_c7_eligibility)
        -> C7 retrieval: authorized, bounded, allowlisted        (assessment_c7_retrieval)
        -> C7 enrichment: validated findings or recorded refusal (assessment_c7_enrichment)

The C6 record is produced first and is not touched afterwards. Enrichment is a separate key on the
returned record, so three readers can each get what they need from one call: the source-only
assessment, the Phase 2 corrections, and the external findings with their provenance.

Enrichment is optional in the strongest sense. No authorization, no discovery channel, no usable
reference, a conflicting reference, an unreadable page or a technical failure all leave the C6
record exactly as it was and record why. Nothing here triggers Human Review or Case Management, and
no paid provider request is ever authorized.

``C7_ASSESSMENT_20261230_1``.
"""
from . import assessment_c6_contract_20261230 as c6_contract
from . import assessment_c6_runner_20261230 as c6
from . import assessment_c7_contract_20261230 as c7
from . import assessment_c7_eligibility_20261230 as eligibility
from . import assessment_c7_enrichment_20261230 as enrichment
from . import assessment_c7_retrieval_20261230 as retrieval

VERSION = "C7_ASSESSMENT_20261230_1"

ENRICHMENT_KEYS = ("enrichment_authorization", "discovery", "fetch", "enrichment_cache",
                   "reference_date", "now")


def enrich(consolidated, *, enrichment_authorization=None, discovery=None, fetch=None,
           enrichment_cache=None, reference_date="", diagnostics=None, now=None):
    """Plan, retrieve and validate. Always returns a block, never raises for a missing source."""
    plan_block = eligibility.plan(consolidated)
    eligibility.validate(plan_block)
    authorization = retrieval.authorization_block(enrichment_authorization)
    result = retrieval.retrieve(plan_block, authorization=authorization, discovery=discovery,
                                fetch=fetch, cache=enrichment_cache,
                                reference_date=reference_date, diagnostics=diagnostics, now=now)
    block = enrichment.enrich(consolidated, plan_block, result, reference_date=reference_date,
                              diagnostics=diagnostics)
    block["summary"] = c7.summary(block)
    block["versions"] = {"c7": c7.CONTRACT, "plan": eligibility.VERSION,
                         "retrieval": retrieval.VERSION, "enrichment": enrichment.VERSION}
    return block


def _combined(consolidated, block):
    out = dict(consolidated)
    versions = dict(consolidated.get("versions") or {})
    versions.update({"c7": c7.CONTRACT, "c7_interface": c7.INTERFACE_VERSION,
                     "c7_reference": c7.REFERENCE_VERSION, "c7_plan": eligibility.VERSION,
                     "c7_retrieval": retrieval.VERSION, "c7_enrichment": enrichment.VERSION})
    out["versions"] = versions
    out["enrichment"] = block
    return out


def assess(source, parsed, *, enrichment_authorization=None, discovery=None, fetch=None,
           enrichment_cache=None, reference_date="", diagnostics=None, now=None, **kwargs):
    """One post through the complete engine, with optional authorized enrichment."""
    consolidated = c6.assess(source, parsed, diagnostics=diagnostics, **kwargs)
    block = enrich(consolidated, enrichment_authorization=enrichment_authorization,
                   discovery=discovery, fetch=fetch, enrichment_cache=enrichment_cache,
                   reference_date=reference_date, diagnostics=diagnostics, now=now)
    return _combined(consolidated, block)


def assess_or_fail(source, parsed, **kwargs):
    """``assess`` with a technical-failure record instead of an exception.

    A validation failure is a technical status. It is never a negative finding, never an officer
    review and never a reason to retry a provider.
    """
    c6_kwargs = {key: value for key, value in kwargs.items() if key not in ENRICHMENT_KEYS}
    try:
        return assess(source, parsed, **kwargs)
    except ValueError as exc:
        out = c6.assess_or_fail(source, parsed, **c6_kwargs)
        block = c7.empty_block(c7.TECHNICAL_ERROR,
                               reason="%s: %s" % (type(exc).__name__, str(exc)[:200]))
        block["final_unchanged"] = True
        block["source_only"] = {"final_digest": None, "rule": "no enrichment was attempted"}
        block["summary"] = "contextual enrichment did not run because the assessment failed"
        return _combined(out, block)


def validate(out):
    """Every C7 guarantee, checked against one completed record. Raises ValueError."""
    c6.validate(out)
    block = out.get("enrichment")
    if not isinstance(block, dict):
        raise ValueError("A C7 record carries an enrichment block")
    c7.validate(block)
    eligibility.validate(block.get("plan") or {})
    if not block.get("final_unchanged"):
        raise ValueError("C7 must never change the consolidated assessment")
    digest = (block.get("source_only") or {}).get("final_digest")
    if digest and digest != c7.digest(out.get("final") or {}):
        raise ValueError("the source-only digest no longer matches the consolidated record")
    if block.get("status") in (c7.ENRICHED, c7.PARTIAL):
        if (out.get("final") or {}).get("phase2") is None:
            raise ValueError("enrichment requires the consolidated Phase 2 record")
        for row in block.get("findings") or []:
            if (row.get("place") or {}).get("role") == "INCIDENT_LOCATION" and \
                    row.get("field") == "location.event_venue":
                raise ValueError("a venue may never be recorded as an incident location")
    return out
