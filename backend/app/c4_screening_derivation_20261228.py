"""Derived potential-violation status from one validated C4 assessment, versioned.

The C4 contract answers every screening question with its own state - YES, NO,
UNDETERMINED, and NOT_APPLICABLE for a type the post does not engage - and lists the types it
screened as possible. A calibration comparison needs one label per post, so those states are
folded into three: ``POSSIBLE``, ``NEEDS_CONTEXT`` and ``NONE``.

``C4_SCREENING_DERIVATION_20261228_1`` states the fold instead of leaving it implicit:

* ``POSSIBLE`` - the answer named at least one violation type it screened as possible. A
  positive indication is never inferred from an undecided question.
* ``NEEDS_CONTEXT`` - nothing was screened as possible, the post is electorally relevant, and
  at least one screening question is UNDETERMINED. That is the "insufficient information to
  decide" case: the post concerns an electoral matter, the model could not clear a criterion,
  and a human has to look. An UNDETERMINED on an irrelevant post is not a potential
  violation, and a NOT_APPLICABLE criterion never is one either.
* ``NONE`` - every applicable criterion was answered negatively. Only this fold returns
  ``NONE``, so "no evidence of a violation" and "not enough evidence to characterise an
  allegation" stay different outcomes.

V5-103 under this rule: the post is RELEVANT, no type was screened as possible, and V21
(threats or intimidation against voters) is UNDETERMINED, so the derived label is
``NEEDS_CONTEXT`` - not the earlier ``NONE``, which a fold that only looked for a literal
``NEEDS_CONTEXT`` state could never produce. V5-043 stays ``NONE``: its answer has no
possible type and no UNDETERMINED question, so a training headline is cleared on its own
states and never becomes a false positive.

The fold reads only the assessment block. It never reads the event anchor, so accepting an
anchor cannot change a screening outcome, and it never names a violation type of its own.
"""

DERIVATION_VERSION = "C4_SCREENING_DERIVATION_20261228_1"

POSSIBLE = "POSSIBLE"
NEEDS_CONTEXT = "NEEDS_CONTEXT"
NONE = "NONE"

# The contract's undecided states. ``UNRESOLVED`` is accepted as a synonym so a contract that
# renames the state does not silently read as a negative answer.
UNDECIDED = frozenset(("UNDETERMINED", "UNRESOLVED"))
RELEVANT = "RELEVANT"


def derive(screening, possible_types, relevance=None):
    """The derived status, its reason and the states it read. Never a legal conclusion.

    ``screening`` is the validated answer's ``assessment.screening`` map, ``possible_types``
    its ``possible_types`` list, and ``relevance`` the assessment's relevance block (only its
    ``relevance`` label is read).
    """
    screening = screening if isinstance(screening, dict) else {}
    possible = [str(code) for code in (possible_types or []) if code]
    undetermined = sorted(str(code) for code, state in screening.items()
                          if str(state or "").upper() in UNDECIDED)
    label = str((relevance or {}).get("relevance") or "").upper()
    result = {"derivation_version": DERIVATION_VERSION, "possible_types": possible,
              "undetermined": undetermined, "relevance": label}
    if possible:
        result.update(status=POSSIBLE,
                      reason="the answer screened %s as possible" % ", ".join(possible))
        return result
    if label == RELEVANT and undetermined:
        result.update(status=NEEDS_CONTEXT,
                      reason="the post is electorally relevant and %s could not be decided"
                             % ", ".join(undetermined))
        return result
    if undetermined:
        reason = ("the post is %s, so an undecided criterion is not an electoral allegation"
                  % (label or "of unknown relevance"))
    else:
        reason = "every applicable criterion was answered negatively"
    result.update(status=NONE, reason=reason)
    return result
