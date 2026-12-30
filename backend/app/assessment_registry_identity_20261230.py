"""One authoritative R03 registry identity, and the labels that are compatible with it.

Three different version strings reached a C6 record, and nothing reconciled them:

* ``20261207-draft.1`` - ``assessment_reference_seed_20261207.json``. The executable R03
  vocabulary: the 24 named types plus ``V99``, with the id, label, definition, exclusion and
  ``DRAFT_NOT_APPROVED`` status. C6 Phase 2, final consolidation and the private V6 review read
  this bundle. It is the **authoritative** vocabulary: a category code is valid only if this
  bundle carries it.
* ``20261207-draft.2`` - ``assessment_reference_seed_20261207_draft2.json``. The bilingual review
  catalog. It carries the same 24 named types and ``V99`` with the same ids and adds Indonesian
  and English names, definitions, exclusions, category questions and evidence requirements. C5
  reads it for the label and definition it attaches to a proposal. It is a **presentation
  catalog**: it enriches a category, it never adds or removes one.
* ``20261207-draft.3`` - ``SNAPSHOT_VERSION``. The composed review snapshot the Phase 1 registry
  cache pins: the draft.2 catalog plus the historical election schedules and the geographic
  inventory. It is a **cache identity**, not a fourth vocabulary.

The defect this module closes: Phase 1 stamped the cache identity (``draft.3``) into the record
and Phase 2 compared it to the bundle version (``draft.1``), so every real Phase 1 record made
P203 defer as ``REGISTRY_VERSION_MISMATCH``. The earlier offline traces passed only because their
records carried no registry identity at all, which skipped the comparison.

What a caller gets, and what it may not do:

* :func:`resolve` names the authoritative version a declared label maps to, says whether the
  label is compatible, and carries a reason code a record can show an operator.
* An unknown label, an empty label and a label from a different vocabulary are all
  **incompatible**. Nothing is coerced to the authoritative version and no caller may treat an
  unversioned record as validated.
* :func:`verify_vocabulary` checks that the three seeds still describe the same code set and
  the same label, definition and exclusion for every code: a label that still looks like a
  version is not accepted when the vocabulary behind it changed. It is called by the regression
  tests, not on import, so a divergent edit fails loudly instead of silently re-pointing a
  category.

Draft status is preserved: every label in this module is ``DRAFT_NOT_APPROVED``, and nothing here
approves, activates or freezes a category.

``REGISTRY_IDENTITY_20261230_1``.
"""
import json
from pathlib import Path

IDENTITY_VERSION = "REGISTRY_IDENTITY_20261230_1"

AUTHORITATIVE = "20261207-draft.1"
CATALOG = "20261207-draft.2"
SNAPSHOT = "20261207-draft.3"
STATUS = "DRAFT_NOT_APPROVED"

BACKEND = Path(__file__).resolve().parent
AUTHORITATIVE_SEED = BACKEND / "assessment_reference_seed_20261207.json"
CATALOG_SEED = BACKEND / "assessment_reference_seed_20261207_draft2.json"

# Every declared label that describes the same R03 vocabulary, and what it is for. A label is
# compatible when it names this vocabulary unchanged; it is never compatible merely because it
# looks like a version.
LABELS = {
    AUTHORITATIVE: {
        "authoritative": AUTHORITATIVE,
        "role": "EXECUTABLE_VOCABULARY",
        "detail": "the 24 named R03 types plus V99, as the executable draft bundle",
    },
    CATALOG: {
        "authoritative": AUTHORITATIVE,
        "role": "PRESENTATION_CATALOG",
        "detail": "the same 24 named types plus V99 with bilingual names, definitions and "
                  "evidence requirements added",
    },
    SNAPSHOT: {
        "authoritative": AUTHORITATIVE,
        "role": "COMPOSED_SNAPSHOT",
        "detail": "the catalog plus the historical schedules and geographic inventory; a cache "
                  "identity for the same vocabulary",
    },
}

COMPATIBLE = "COMPATIBLE"
MISSING = "REGISTRY_IDENTITY_MISSING"
MISMATCH = "REGISTRY_VERSION_MISMATCH"


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def resolve(declared):
    """The authoritative version a declared label maps to, and whether it is compatible.

    An empty or unknown label is incompatible. A caller that needs a validated record must
    refuse it rather than fall back to the bundled vocabulary, because a record that cannot say
    which registry produced it cannot be validated against one.
    """
    label = _text(declared)
    if not label:
        return {"version": AUTHORITATIVE, "declared": None, "compatible": False,
                "reason_code": MISSING, "role": None,
                "reason": "the record carries no R03 registry identity, so a category decision "
                          "cannot be validated against a registry"}
    known = LABELS.get(label)
    if known is None:
        return {"version": AUTHORITATIVE, "declared": label, "compatible": False,
                "reason_code": MISMATCH, "role": None,
                "reason": "%s is not a compatible R03 registry label: it is not this vocabulary "
                          "and cannot be read as one" % label}
    return {"version": known["authoritative"], "declared": label, "compatible": True,
            "reason_code": COMPATIBLE, "role": known["role"],
            "reason": "%s is the %s of %s" % (label, known["role"].lower().replace("_", " "),
                                              known["authoritative"])}


def compatible(declared):
    """Whether a declared label names the authoritative vocabulary unchanged."""
    return resolve(declared)["compatible"]


def require(declared):
    """The authoritative version, or a refusal naming why the label is not usable."""
    identity = resolve(declared)
    if not identity["compatible"]:
        raise ValueError(identity["reason"])
    return identity["version"]


def identity():
    """The three labels and the authoritative one, for a record's own versions block."""
    return {"version": IDENTITY_VERSION, "authoritative": AUTHORITATIVE,
            "catalog": CATALOG, "snapshot": SNAPSHOT, "status": STATUS}


def _records(path):
    bundle = json.loads(path.read_text(encoding="utf-8"))
    if bundle.get("active") is not False:
        raise ValueError("a registry seed is not inactive: %s" % path.name)
    return bundle.get("version"), bundle["registries"]["R03"]["records"]


def verify_vocabulary():
    """Both seeds must declare their own version and describe the same R03 vocabulary.

    The code set alone is not enough: a rewritten label or definition would silently re-point an
    existing category, so the text that decides a category is compared across the two seeds.
    """
    from .assessment_methodology_20261207 import VIOLATIONS

    authoritative_version, authoritative = _records(AUTHORITATIVE_SEED)
    catalog_version, catalog = _records(CATALOG_SEED)
    if authoritative_version != AUTHORITATIVE:
        raise ValueError("the executable seed declares %r, not %r"
                         % (authoritative_version, AUTHORITATIVE))
    if catalog_version != CATALOG:
        raise ValueError("the review catalog declares %r, not %r"
                         % (catalog_version, CATALOG))
    authoritative_ids = [row["id"] for row in authoritative]
    catalog_ids = [row["id"] for row in catalog]
    if tuple(authoritative_ids) != VIOLATIONS or tuple(catalog_ids) != VIOLATIONS:
        raise ValueError("the two registry seeds no longer carry the same R03 vocabulary")
    catalog_by_id = {row["id"]: row for row in catalog}
    for row in authoritative:
        for field in ("label", "definition", "exclusion"):
            if row.get(field) != catalog_by_id[row["id"]].get(field):
                raise ValueError("R03 %s carries a different %s in the review catalog"
                                 % (row["id"], field))
    return {"authoritative": authoritative_version, "catalog": catalog_version,
            "codes": list(VIOLATIONS), "status": STATUS}


__all__ = ["IDENTITY_VERSION", "AUTHORITATIVE", "CATALOG", "SNAPSHOT", "STATUS", "LABELS",
           "COMPATIBLE", "MISSING", "MISMATCH", "resolve", "compatible", "require", "identity",
           "verify_vocabulary"]
