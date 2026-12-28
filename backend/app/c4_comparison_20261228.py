"""C4 reference/answer comparison, versioned. Deterministic and offline; sends nothing.

One field needed a contract of its own: ``unknown_outcome``. The review spec allows a reference
to state it in two shapes, and the two shapes do not say the same thing.

* ``true`` / ``false`` - the whole outcome is undetermined / determined. The validated C4 answer
  carries exactly this proposition, as the canary's ``unknown`` flag, which is ``True`` when the
  answer identified no province. A boolean reference and the flag are therefore the same fact
  about the same thing, and comparing them is meaningful.
* ``{"provinces": [...], "fields": [...]}`` - a per-dimension statement: which province
  identities the post leaves unknown, and which label fields it cannot determine. The validated
  answer carries **no** per-province unknown list and **no** per-field unknown list, so nothing
  in the answer corresponds to either dimension.

The earlier comparison serialised the reference object and compared it to the boolean, so every
structured reference was a guaranteed ``MISMATCH`` - a measurement artefact, not a model error.
``C4_COMPARISON_20261228_2`` compares only what both sides actually state:

* a boolean reference is scored against the flag: one dimension, one scored field;
* a structured reference is reported ``NOT_COMPARABLE``, with one row per dimension and the
  reason, and contributes **zero** to the scored denominator. It is never a MATCH, because the
  reference's field list was never checked, and never a MISMATCH, because the answer never made
  the claim;
* an unavailable actual value, or a shape neither the reference nor the answer can carry, is
  ``NOT_COMPARABLE`` as well. No MATCH is ever awarded for missing information, and no
  field-level value is ever invented from the boolean.

A second field needed its own comparison. ``dates`` is a collection, and the earlier comparison
serialised the two lists, so the same entries in a different order were a guaranteed
``MISMATCH``. ``C4_COMPARISON_20261228_3`` compares the collection as a multiset of
``(value, kind)`` pairs:

* order never decides the verdict;
* multiplicity is preserved, so a date reported twice is not equal to the same date reported
  once;
* the kind is part of the key, so the same value classified differently is a mismatch;
* values are compared as written (case and spacing normalised only), so two different dates
  are never equal because their years match, and no partial or unknown date is turned into a
  known one.

The comparison's own version travels with every result it produces, so a row scored under the
earlier definition keeps its own numbers. The preserved V5-079 canary row - 4 match, 4 mismatch,
one ``unknown_outcome`` artefact - is historical and is not rescored by this module.
"""
from collections import Counter

COMPARISON_VERSION = "C4_COMPARISON_20261228_3"

MATCH = "MATCH"
MISMATCH = "MISMATCH"
NOT_COMPARABLE = "NOT_COMPARABLE"
NO_GROUND_TRUTH = "NO_GROUND_TRUTH"

# The dimensions a structured reference may state, in reporting order.
UNKNOWN_DIMENSIONS = ("provinces", "fields")

# Why a structured dimension has no counterpart in the validated answer. These are stated, not
# implied: a reader has to be able to see which half of the reference was never checked.
NO_COUNTERPART = {
    "provinces": "the validated answer carries no per-province unknown list; its boolean only "
                 "states whether any province was identified",
    "fields": "the validated answer carries no per-field unknown list",
}
NOT_STATED = "the reference does not state this dimension"


def _dimension(name, status, expected=None, reason=""):
    row = {"dimension": name, "status": status, "reason": reason}
    if expected is not None:
        row["expected"] = expected
    return row


def compare_unknown_outcome(expected, actual):
    """One comparison row for ``unknown_outcome``. Never a MATCH without an actual value.

    ``actual`` is the canary's province-identification flag: ``True`` when the validated answer
    resolved no province, ``False`` when it resolved at least one, ``None`` when the record
    carries no flag at all.
    """
    row = {"field": "unknown_outcome", "comparison_version": COMPARISON_VERSION,
           "expected": expected, "actual": actual, "dimensions": [],
           "scored_dimensions": 0, "reason": ""}
    if isinstance(expected, bool):
        if actual is None:
            reason = "the validated answer states no province-identification flag"
            row.update(status=NOT_COMPARABLE, reason=reason)
            row["dimensions"] = [_dimension("outcome_unknown", NOT_COMPARABLE, expected,
                                            reason)]
            return row
        same = bool(actual) == expected
        row["status"] = MATCH if same else MISMATCH
        row["scored_dimensions"] = 1
        row["dimensions"] = [_dimension("outcome_unknown", row["status"], expected)]
        return row
    if isinstance(expected, dict) and set(expected) & set(UNKNOWN_DIMENSIONS):
        for name in list(UNKNOWN_DIMENSIONS) + sorted(set(expected) - set(UNKNOWN_DIMENSIONS)):
            if name not in expected:
                row["dimensions"].append(_dimension(name, NOT_COMPARABLE, reason=NOT_STATED))
                continue
            reason = NO_COUNTERPART.get(name) or (
                "the reference states a dimension the validated answer does not carry")
            row["dimensions"].append(_dimension(name, NOT_COMPARABLE, expected[name], reason))
        row["status"] = NOT_COMPARABLE
        row["reason"] = ("a structured reference states dimensions the validated answer does "
                         "not carry; nothing is compared and the field is not scored")
        return row
    row["status"] = NOT_COMPARABLE
    row["reason"] = ("the reference's unknown_outcome is neither a boolean nor a "
                     "{provinces, fields} object")
    return row


def _date_key(row):
    """One date entry's comparison key: its written value and its kind, nothing derived."""
    value = " ".join(str((row or {}).get("value") or "").casefold().split())
    kind = str((row or {}).get("kind") or "").upper()
    return value, kind


def compare_dates(expected, actual):
    """One comparison row for ``dates``: an order-independent multiset of (value, kind).

    Entries are compared as written. A different kind for the same value is a mismatch, a
    duplicated entry is not equal to a single one, and nothing is normalised beyond case and
    spacing - a partial date is never read as a fuller one.
    """
    left = Counter(_date_key(row) for row in (expected or []))
    right = Counter(_date_key(row) for row in (actual or []))
    row = {"field": "dates", "comparison_version": COMPARISON_VERSION,
           "expected": expected, "actual": actual}
    if left == right:
        row.update(status=MATCH, reason="the same date values and kinds, in any order")
        return row
    row.update(status=MISMATCH,
               missing=[{"value": value, "kind": kind}
                        for value, kind in sorted((left - right).elements())],
               unexpected=[{"value": value, "kind": kind}
                           for value, kind in sorted((right - left).elements())],
               reason="date entries differ by value or kind, or by how often they occur")
    return row


def _scored_dimensions(row):
    """A comparable row's own count, or one dimension for an ordinary label comparison."""
    if row.get("status") not in (MATCH, MISMATCH):
        return 0
    declared = row.get("scored_dimensions")
    return 1 if declared is None else int(declared)


def score(checks):
    """The denominator a run reports: only the fields that could actually be compared.

    ``scored_fields`` is the number of comparison rows that carry a verdict, and
    ``scored_dimensions`` counts the comparable dimensions inside them. A row that is
    ``NOT_COMPARABLE`` or ``NO_GROUND_TRUTH`` is counted in neither, so a reference dimension
    the answer cannot express never dilutes or inflates an accuracy figure.
    """
    scored = [row for row in checks if row.get("status") in (MATCH, MISMATCH)]
    return {"comparison_version": COMPARISON_VERSION,
            "fields": len(checks),
            "scored_fields": len(scored),
            "scored_dimensions": sum(_scored_dimensions(row) for row in checks),
            "matched": sum(1 for row in checks if row.get("status") == MATCH),
            "mismatched": sum(1 for row in checks if row.get("status") == MISMATCH),
            "not_comparable": [row.get("field") for row in checks
                               if row.get("status") == NOT_COMPARABLE],
            "no_ground_truth": [row.get("field") for row in checks
                                if row.get("status") == NO_GROUND_TRUTH]}
