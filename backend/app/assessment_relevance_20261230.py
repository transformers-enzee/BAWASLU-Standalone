"""The overall relevance outcome, derived from the twelve ER/BR criterion states.

The C4 answer carries both an overall ``relevance`` label and the twelve criteria, and the two
could disagree: a post labelled ``RELEVANT`` while every criterion was ``NO``, or ``IRRELEVANT``
while a criterion was ``YES``. This module removes the disagreement by deriving the outcome from
the criteria instead of trusting a separate judgement, and it is the one place the rule lives -
the unified assessment record and the V6 review surface both call it.

The rule, exactly:

* any ER criterion ``YES`` means **electoral** relevance;
* any BR criterion ``YES`` means **BAWASLU** relevance;
* both groups carrying a ``YES`` means **BOTH**;
* all twelve ``NO`` means **IRRELEVANT**;
* no ``YES`` and at least one ``UNDETERMINED`` means **UNDETERMINED**.

A criterion that is missing, or carries a state outside the three, cannot support a conclusion, so
the outcome is ``UNDETERMINED`` and the missing codes are named. Nothing here is a legal
conclusion and nothing here authorizes publication.

``C4_OVERALL_RELEVANCE_20261230_1``.
"""
from collections.abc import Mapping

OVERALL_VERSION = "C4_OVERALL_RELEVANCE_20261230_1"

YES, NO, UNDETERMINED_STATE = "YES", "NO", "UNDETERMINED"
STATES = (YES, NO, UNDETERMINED_STATE)

ELECTORAL = "ELECTORAL"
BAWASLU = "BAWASLU"
BOTH = "BOTH"
IRRELEVANT = "IRRELEVANT"
UNDETERMINED = "UNDETERMINED"
LABELS = (ELECTORAL, BAWASLU, BOTH, IRRELEVANT, UNDETERMINED)

ER = tuple("ER%02d" % index for index in range(1, 7))
BR = tuple("BR%02d" % index for index in range(1, 7))
CODES = ER + BR

# The legacy three-way vocabulary the stored records and the C4 schema already use.
LEGACY = {ELECTORAL: "RELEVANT", BAWASLU: "RELEVANT", BOTH: "RELEVANT",
          IRRELEVANT: "IRRELEVANT", UNDETERMINED: "UNDETERMINED"}

RULE = ("any ER YES is ELECTORAL, any BR YES is BAWASLU, both are BOTH, all twelve NO is "
        "IRRELEVANT, and no YES with any UNDETERMINED is UNDETERMINED")


def _state(states, code):
    value = states.get(code) if isinstance(states, Mapping) else None
    return value if value in STATES else None


def derive(states):
    """The outcome the twelve criterion states require, with the counts that produced it."""
    values = {code: _state(states, code) for code in CODES}
    missing = [code for code, value in values.items() if value is None]
    er_yes = [code for code in ER if values[code] == YES]
    br_yes = [code for code in BR if values[code] == YES]
    undetermined = [code for code in CODES if values[code] == UNDETERMINED_STATE]
    no_count = sum(1 for value in values.values() if value == NO)

    if missing:
        label = UNDETERMINED
        basis = "a criterion state is missing or unreadable: %s" % ", ".join(missing)
    elif er_yes and br_yes:
        label, basis = BOTH, "ER %s and BR %s are YES" % (", ".join(er_yes), ", ".join(br_yes))
    elif er_yes:
        label, basis = ELECTORAL, "ER %s is YES and no BR criterion is" % ", ".join(er_yes)
    elif br_yes:
        label, basis = BAWASLU, "BR %s is YES and no ER criterion is" % ", ".join(br_yes)
    elif no_count == len(CODES):
        label, basis = IRRELEVANT, "all twelve criteria are NO"
    else:
        label = UNDETERMINED
        basis = "no criterion is YES and %d remain UNDETERMINED (%s)" % (
            len(undetermined), ", ".join(undetermined))

    return {"version": OVERALL_VERSION, "label": label, "legacy_label": LEGACY[label],
            "basis": basis, "rule": RULE,
            "er_yes": er_yes, "br_yes": br_yes, "undetermined": undetermined,
            "missing": missing,
            "counts": {"yes": len(er_yes) + len(br_yes), "no": no_count,
                       "undetermined": len(undetermined), "total": len(CODES)},
            "derived": True, "publication_authorized": False}


def check(label, states):
    """Whether a stated outcome agrees with the criteria, and what the criteria require."""
    derived = derive(states)
    if label not in LABELS:
        accepted = label in (None, "", "RELEVANT", "IRRELEVANT")
        legacy = derived["legacy_label"]
        if accepted and label in (None, "") and derived["label"] == UNDETERMINED:
            return {"consistent": True, "expected": derived, "stated": label,
                    "reason": "no outcome was stated; the derived outcome stands"}
        if label in ("RELEVANT", "IRRELEVANT") and label == legacy:
            return {"consistent": True, "expected": derived, "stated": label,
                    "reason": "the stated legacy outcome matches the derived outcome"}
        return {"consistent": False, "expected": derived, "stated": label,
                "reason": "%r is not an outcome this rule produces" % (label,)}
    if label == derived["label"]:
        return {"consistent": True, "expected": derived, "stated": label,
                "reason": "the stated outcome matches the derived outcome"}
    if LEGACY.get(label) == derived["legacy_label"] and label in (ELECTORAL, BAWASLU, BOTH):
        return {"consistent": True, "expected": derived, "stated": label,
                "reason": "the stated outcome collapses to the same legacy label"}
    return {"consistent": False, "expected": derived, "stated": label,
            "reason": "the stated outcome is %s but the criteria require %s (%s)"
                      % (label, derived["label"], derived["basis"])}


def apply(block):
    """A relevance block with the derived outcome beside the stated one, never replacing it."""
    block = dict(block or {})
    states = block.get("criteria") or {}
    derived = derive(states)
    stated = block.get("label") or block.get("relevance")
    verdict = check(stated, states)
    block["derived"] = derived
    block["stated_label"] = stated
    block["consistent"] = verdict["consistent"]
    block["consistency_note"] = verdict["reason"]
    return block


__all__ = ["OVERALL_VERSION", "YES", "NO", "UNDETERMINED_STATE", "STATES", "ELECTORAL",
           "BAWASLU", "BOTH", "IRRELEVANT", "UNDETERMINED", "LABELS", "LEGACY", "RULE", "ER",
           "BR", "CODES", "derive", "check", "apply"]
