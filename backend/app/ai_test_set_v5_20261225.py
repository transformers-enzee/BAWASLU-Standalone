"""V5 evaluation preparation: stratified sampling, human confirmation and reporting.

This module prepares the V5 unseen-post dataset and its confirmation workflow. It never
invents a post, never calls a provider and never runs the benchmark: it samples a
human-supplied pool, refuses a dataset that is not fully evidenced or not confirmed by a
human, and keeps every disagreement - between reviewers and against the agent proposal -
instead of resolving it silently.

One authorised developer confirms a post's expected answer. The confirmation keeps the
reviewer's identity, the evidence they quoted, a fingerprint of the label set and its place
in an append-only history, and it is only accepted with an explicit human attestation. An
independent second review stays optional, except for a post explicitly flagged as materially
ambiguous, which still needs two different attested people. A model proposal is never a
confirmation.

The older two-reviewer record is unchanged and still freezes: a post with two independent
attested reviewers agrees exactly as before. Where both a developer confirmation and reviewer
records exist, the developer's confirmation is the expected answer and the reviewer records
remain as audit history.

The metrics themselves live in :mod:`ai_test_set_geography_20261225` and are versioned apart
from the seven general assessment dimensions, so province performance is never folded into
them. A post with no identifiable geography is reported under UNKNOWN handling and is never
counted as a province-extraction failure.
"""
import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

DATASET_ID = "BAWASLU_AI_TEST_SET_V5"
SPEC_VERSION = "AI_TEST_SET_V5_SPEC_20261225_2"
# The confirmation rule is versioned apart from the dataset selection, so a workflow change
# never rewrites what the 150 posts were sampled under.
REVIEW_WORKFLOW_VERSION = "AI_TEST_SET_V5_DEVELOPER_CONFIRMATION_20261225_1"
TARGET_SIZE = 150
REVIEW_STATUSES = ("PENDING", "AGREED", "DISAGREEMENT", "CONFIRMED",
                   "SECOND_REVIEW_REQUIRED")
REVIEWER_SLOTS = ("A", "B")

# The 30/120 split: a calibration subset the reviewers work through, and an untouched
# evaluation holdout that is never discussed in the calibration round.
CALIBRATION_SIZE = 30
HOLDOUT_SIZE = 120

# The ground truth a paid evaluation may be scored against, and how it was produced. A
# model proposal is never one of these bases: only an attested human review is.
GROUND_TRUTH_VERSION = "AI_TEST_SET_V5_GROUND_TRUTH_20261225_1"
CONFIRMATION_BASES = ("HUMAN_INDEPENDENT",)
DEVELOPER_CONFIRMATION_BASES = ("HUMAN_DEVELOPER",)
CONFIRMATION_SOURCES = ("SINGLE_DEVELOPER_CONFIRMATION", "MIXED_HUMAN_CONFIRMATION",
                        "TWO_INDEPENDENT_HUMAN_REVIEWERS")

# The closed vocabularies a confirmed label must use. They mirror the C4 engine's own lists
# (asserted by test), so a confirmation cannot invent a class the engine can never return.
RELEVANCE_VALUES = ("RELEVANT", "IRRELEVANT", "UNDETERMINED")
VIOLATION_SCREENING_VALUES = ("POSSIBLE", "NEEDS_CONTEXT", "NONE")
EVENT_ANCHOR_CLASSES = ("PROPOSED_ELECTORAL_ACTION", "FORMAL_ELECTORAL_ADMIN_EVENT",
                        "NAMED_ELECTORAL_EVENT_REFERENCE", "REPORTED_ALLEGED_CONDUCT",
                        "NO_QUALIFYING_SUBSTANTIVE_EVENT")


def load_spec(path=None):
    path = Path(path) if path else Path(__file__).with_name(
        "ai_test_set_v5_spec_20261225.json")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def strata(spec=None):
    return [row["id"] for row in (spec or load_spec())["strata"]]


def targets(spec=None):
    """Stratum -> target post count, straight from the specification."""
    return {row["id"]: int(row["target_posts"]) for row in (spec or load_spec())["strata"]}


def _fingerprint(test):
    return str((test.get("snapshot") or {}).get("content_fingerprint") or "").strip()


def _hash(*parts):
    return hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()


def stratified_sample(pool, per_stratum, spec=None, seed=0, exclude_fingerprints=()):
    """Deterministic stratified sample of a human-supplied pool.

    ``per_stratum`` maps a stratum id to how many posts it needs. Each stratum is ordered
    by a stable hash of (seed, key), so the same pool and seed always produce the same
    sample without relying on dict order. Source evidence travels with the post: the
    returned rows are the pool's own snapshot objects, unchanged.
    """
    known = set(strata(spec))
    excluded = {str(item) for item in exclude_fingerprints if str(item).strip()}
    buckets = {name: [] for name in per_stratum if name in known}
    for test in pool or []:
        name = str(test.get("stratum") or "")
        if name not in buckets:
            continue
        fingerprint = _fingerprint(test)
        if not fingerprint or fingerprint in excluded:
            continue
        buckets[name].append(test)
    chosen, shortages = [], {}
    for name, want in per_stratum.items():
        if name not in buckets:
            shortages[name] = {"wanted": int(want), "available": 0}
            continue
        rows = sorted(buckets[name], key=lambda t: _hash(seed, name, t.get("key") or ""))
        take = rows[:max(0, int(want))]
        chosen.extend(take)
        if len(take) < want:
            shortages[name] = {"wanted": int(want), "available": len(take)}
    total = sum(int(want) for want in per_stratum.values())
    return {"dataset_id": DATASET_ID, "spec_version": SPEC_VERSION, "seed": seed,
            "strata": {name: int(want) for name, want in per_stratum.items()},
            "tests": chosen, "shortages": shortages,
            "complete": not shortages and len(chosen) == total}


REVIEW_SUBSET_SIZE = 30

# What a reviewer confirms for each post, in the order the review sheet asks for it.
REVIEW_FIELDS = ("explicit_geographic_mentions", "registry_derived_province",
                 "kabupaten_kota", "geographic_roles", "incident_vs_affected_geography",
                 "unknown_outcome")
# Confirmed after the geography, and only where the post supports it: relevance, what the
# substantive event anchor is, and whether a violation type is screened.
SECONDARY_REVIEW_FIELDS = ("relevance", "event_anchor_class", "event_anchor_value",
                           "violation_screening", "dates", "unresolved_ambiguity")
ALL_REVIEW_FIELDS = REVIEW_FIELDS + SECONDARY_REVIEW_FIELDS


def _allocate(sizes, size):
    """Largest-remainder allocation that never leaves a populated stratum out."""
    total = sum(sizes.values())
    if not total or size <= 0:
        return {name: 0 for name in sizes}
    size = min(int(size), total)
    quotas = {name: size * count / total for name, count in sizes.items()}
    share = {name: int(value) for name, value in quotas.items()}
    remaining = size - sum(share.values())
    for name in sorted(quotas, key=lambda n: (-(quotas[n] - share[n]), n))[:remaining]:
        share[name] += 1
    for name in sorted(sizes, key=lambda n: (-sizes[n], n)):
        if sizes[name] and not share[name]:
            donor = max(share, key=lambda n: (share[n], n))
            if share[donor] > 1:
                share[donor] -= 1
                share[name] = 1
    return share


def review_subset(dataset, size=REVIEW_SUBSET_SIZE, seed=0, spec=None):
    """The calibration subset for the two reviewers; everything else stays untouched.

    Deterministic: the same dataset and seed always return the same keys. Every stratum
    that holds posts contributes at least one, so a reviewer meets every case the dataset
    tests, and the remaining posts are held back for the independent final evaluation.
    Nothing is written and the dataset is not mutated.
    """
    known = set(strata(spec))
    tests = [test for test in dataset.get("tests") or []
             if str(test.get("stratum") or "") in known]
    unkeyed = [test for test in tests if not str(test.get("key") or "").strip()]
    if unkeyed:
        # A public manifest names posts by keyed identifier, not by key. Splitting one would
        # silently produce empty keys instead of a split, so it is refused: the caller has to
        # hydrate the dataset from the private store first.
        raise ValueError(
            "this document carries %d posts without a key: it is a public manifest, not a "
            "dataset - load it through benchmark_private.load_dataset()" % len(unkeyed))
    buckets = {}
    for test in tests:
        buckets.setdefault(str(test["stratum"]), []).append(test)
    share = _allocate({name: len(rows) for name, rows in buckets.items()}, size)
    chosen, per_stratum = [], {}
    for name in sorted(buckets):
        rows = sorted(buckets[name], key=lambda t: _hash(seed, name, t.get("key") or ""))
        take = rows[:share[name]]
        chosen.extend(take)
        per_stratum[name] = len(take)
    subset_keys = [str(test.get("key") or "") for test in chosen]
    holdout = [str(test.get("key") or "") for test in tests
               if str(test.get("key") or "") not in set(subset_keys)]
    return {"dataset_id": dataset.get("dataset_id"), "spec_version": SPEC_VERSION,
            "seed": seed, "size": len(subset_keys), "requested_size": int(size),
            "subset": subset_keys, "holdout": holdout,
            "per_stratum": per_stratum,
            "holdout_per_stratum": {name: len(buckets[name]) - per_stratum[name]
                                    for name in sorted(buckets)},
            "fields": list(REVIEW_FIELDS),
            "note": ("Calibration subset only. The holdout stays untouched for the "
                     "independent final evaluation.")}


def split(dataset, size=CALIBRATION_SIZE, seed=0, spec=None):
    """The calibration/holdout split: 30 posts to calibrate on, 120 kept untouched.

    Deterministic and non-destructive: the same dataset and seed always produce the same
    two lists, they never overlap, and together they are every post in the dataset. Nothing
    is written and the dataset is not mutated.
    """
    subset = review_subset(dataset, size, seed, spec)
    posts = len(dataset.get("tests") or [])
    calibration, holdout = list(subset["subset"]), list(subset["holdout"])
    return {"dataset_id": dataset.get("dataset_id"), "spec_version": SPEC_VERSION,
            "seed": seed, "calibration": calibration, "holdout": holdout,
            "calibration_size": len(calibration), "holdout_size": len(holdout),
            "expected_calibration": int(size), "expected_holdout": posts - int(size),
            "posts": posts,
            "preserved": len(calibration) + len(holdout) == posts,
            "disjoint": not (set(calibration) & set(holdout)),
            "fields": list(ALL_REVIEW_FIELDS),
            "note": ("The calibration subset is the only set a review round may discuss. "
                     "The holdout stays untouched for the independent final evaluation.")}


def _geography_proposal(test):
    proposed = (test.get("proposed_expected") or {}).get("geography")
    return isinstance(proposed, dict) and ("provinces" in proposed or "unknown" in proposed)


# --- review ------------------------------------------------------------------------------

def blank_review():
    """An unfilled record: two optional reviewer slots and an empty developer history."""
    return {"status": "PENDING",
            "reviewers": [{"slot": slot, "reviewer": "", "status": "PENDING",
                           "labels": {}, "reviewed_at": None} for slot in REVIEWER_SLOTS],
            "developer_confirmations": [], "material_ambiguity_flags": [],
            "disagreements": [], "adjudications": []}


def _slots(review):
    """The two reviewer slots of a record, created in place if a record predates them."""
    rows = review.get("reviewers")
    if not isinstance(rows, list):
        rows = []
    by_slot = {str(row.get("slot")): row for row in rows if isinstance(row, dict)}
    ordered = []
    for slot in REVIEWER_SLOTS:
        row = by_slot.get(slot) or {"slot": slot, "reviewer": "", "status": "PENDING",
                                    "labels": {}, "reviewed_at": None}
        ordered.append(row)
    review["reviewers"] = ordered
    return ordered


def developer_confirmations(review):
    """Every developer confirmation recorded on a post, oldest first. Append only."""
    rows = (review or {}).get("developer_confirmations")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def latest_developer_confirmation(review):
    """The confirmation that currently stands, or ``None`` when nobody confirmed."""
    rows = developer_confirmations(review)
    return rows[-1] if rows else None


def material_ambiguity_flags(review):
    """Every material-ambiguity flag recorded on a post, oldest first."""
    rows = (review or {}).get("material_ambiguity_flags")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def open_material_ambiguity(review):
    """Flags that have not been closed by an explicit resolution record."""
    return [row for row in material_ambiguity_flags(review) if not row.get("resolved")]


def _attested_reviewer(row):
    return (bool(str(row.get("reviewer") or "").strip()) and bool(row.get("labels"))
            and row.get("basis") in CONFIRMATION_BASES)


def second_review_satisfied(review):
    """An independent attested review exists, beyond the developer who confirmed the post.

    Without a developer confirmation this is the old rule: two different attested reviewers.
    With one, a single attested reviewer whose name differs from the developer's is enough,
    so a materially ambiguous post gets one genuinely independent second reading rather than
    a second signature from the same person.
    """
    rows = {str(row.get("slot")): row for row in (review or {}).get("reviewers") or []
            if isinstance(row, dict)}
    developer = developer_confirmation(review)
    if developer is not None:
        name = str(developer.get("reviewer") or "").strip().lower()
        return any(_attested_reviewer(row)
                   and str(row.get("reviewer") or "").strip().lower() != name
                   for row in rows.values())
    first, second = rows.get("A") or {}, rows.get("B") or {}
    if not (_attested_reviewer(first) and _attested_reviewer(second)):
        return False
    return (str(first.get("reviewer")).strip().lower()
            != str(second.get("reviewer")).strip().lower())


def second_review_required(review):
    """A material ambiguity still needs its second independent review."""
    return bool(open_material_ambiguity(review)) and not second_review_satisfied(review)


def validate_labels(labels):
    """A complete, closed-vocabulary label set. Returns it unchanged; raises otherwise.

    Every review field must be answered, even when the answer is empty (``[]``, ``{}`` or
    ``""``), so a missing field is never mistaken for a considered "nothing here". Enum fields
    must use the engine's own vocabulary.
    """
    if not isinstance(labels, dict) or not labels:
        raise ValueError("a confirmation needs a label for every review field")
    missing = [field for field in ALL_REVIEW_FIELDS if field not in labels]
    if missing:
        raise ValueError("the confirmation is incomplete: missing %s" % ", ".join(missing))
    unknown = sorted(set(labels) - set(ALL_REVIEW_FIELDS))
    if unknown:
        raise ValueError("unknown review fields: %s" % ", ".join(unknown))
    enums = {"relevance": RELEVANCE_VALUES,
             "violation_screening": VIOLATION_SCREENING_VALUES,
             "event_anchor_class": EVENT_ANCHOR_CLASSES}
    for field, allowed in enums.items():
        value = str(labels.get(field) or "").strip()
        if value not in allowed:
            raise ValueError("%s must be one of %s" % (field, ", ".join(allowed)))
    for field in ("explicit_geographic_mentions", "dates"):
        if not isinstance(labels.get(field), list):
            raise ValueError("%s must be a list" % field)
    for field in ("registry_derived_province", "kabupaten_kota", "geographic_roles",
                  "incident_vs_affected_geography", "unknown_outcome"):
        if not isinstance(labels.get(field), dict):
            raise ValueError("%s must be an object" % field)
    for field in ("event_anchor_value", "unresolved_ambiguity"):
        if not isinstance(labels.get(field), str):
            raise ValueError("%s must be a string" % field)
    return labels


def _normalised(value):
    """A label value in a comparable form: order-insensitive for lists, exact otherwise."""
    if isinstance(value, list):
        return sorted(json.dumps(_normalised(item), sort_keys=True, ensure_ascii=False)
                      for item in value)
    if isinstance(value, dict):
        return {str(key): _normalised(value[key]) for key in sorted(value)}
    return value


def _recorded(row):
    return bool(str(row.get("reviewer") or "").strip()) and row.get("labels") is not None


def _disagreement_key(field, left, right):
    """A hashable identity for one disagreement, so a re-record cannot duplicate it."""
    return (str(field), json.dumps(_normalised(left), sort_keys=True, ensure_ascii=False),
            json.dumps(_normalised(right), sort_keys=True, ensure_ascii=False))


def _proposal_geography(test):
    """The agent's geography proposal, when it has one. Never treated as a label."""
    proposed = (test.get("proposed_expected") or {}).get("geography")
    return proposed if isinstance(proposed, dict) else None


def _refresh_status(review, agent_labels=None):
    """Recompute the record's status from the confirmation and the two slots.

    A developer confirmation is the expected answer, so it sets ``CONFIRMED`` even while the
    optional reviewer slots stay empty. It drops to ``SECOND_REVIEW_REQUIRED`` only while a
    material ambiguity is open. The two-reviewer statuses are unchanged when no developer
    confirmation exists.
    """
    first, second = _slots(review)
    confirmed = developer_confirmation(review)
    if not (_recorded(first) and _recorded(second)):
        if confirmed:
            review["status"] = ("SECOND_REVIEW_REQUIRED" if second_review_required(review)
                                else "CONFIRMED")
        else:
            review["status"] = "PENDING"
        return review
    left, right = first.get("labels") or {}, second.get("labels") or {}
    differing = sorted({key for key in set(left) | set(right)
                        if _normalised(left.get(key)) != _normalised(right.get(key))})
    existing = {_disagreement_key(row.get("field"), row.get("reviewer_a_value"),
                                  row.get("reviewer_b_value"))
                for row in review.get("disagreements") or []}
    for field in differing:
        key = _disagreement_key(field, left.get(field), right.get(field))
        if key in existing:
            continue
        review.setdefault("disagreements", []).append(
            {"field": field,
             "reviewer": "%s/%s" % (first.get("reviewer"), second.get("reviewer")),
             "reviewer_a": first.get("reviewer"), "reviewer_a_value": left.get(field),
             "reviewer_b": second.get("reviewer"), "reviewer_b_value": right.get(field),
             "agent_value": (agent_labels or {}).get(field),
             "note": "Reviewers recorded different values for this field."})
    if confirmed:
        review["status"] = ("SECOND_REVIEW_REQUIRED" if second_review_required(review)
                            else "CONFIRMED")
    else:
        review["status"] = "DISAGREEMENT" if review.get("disagreements") else "AGREED"
    return review


def record_review(test, slot, reviewer, labels, reviewed_at=None, basis="UNATTESTED"):
    """Record one reviewer's labels in its own slot. Append only; the input is not mutated.

    The status is recomputed only once both slots hold a reviewer and a label set, so a
    second reviewer can never be shown the first reviewer's answer by this module.

    ``basis`` is the reviewer's own attestation that the labels are an independent human
    reading. Only ``HUMAN_INDEPENDENT`` can be frozen as ground truth, so a label set copied
    from the agent proposal - or produced by the pipeline - is never counted as a
    confirmation, however it was recorded.
    """
    if str(slot) not in REVIEWER_SLOTS:
        raise ValueError("reviewer slot must be one of %s" % ", ".join(REVIEWER_SLOTS))
    if not str(reviewer or "").strip():
        raise ValueError("a review needs a reviewer")
    if not isinstance(labels, dict) or not labels:
        raise ValueError("a review needs at least one labelled field")
    updated = copy.deepcopy(test)
    review = updated.setdefault("human_review", blank_review())
    rows = _slots(review)
    for row in rows:
        if str(row.get("slot")) == str(slot):
            row.update(reviewer=str(reviewer).strip(), status="RECORDED",
                       labels=copy.deepcopy(labels), reviewed_at=reviewed_at,
                       basis=str(basis))
    first, second = rows
    if (str(first.get("reviewer") or "").strip() and str(second.get("reviewer") or "").strip()
            and first["reviewer"].strip().lower() == second["reviewer"].strip().lower()):
        raise ValueError("the two reviewers must be different people")
    _refresh_status(review, _proposal_geography(updated))
    return updated


def record_developer_confirmation(test, reviewer, labels, reviewed_at=None,
                                  basis="HUMAN_DEVELOPER", evidence=None,
                                  ambiguity="", agent_proposal_seen=False):
    """Record one authorised developer's complete confirmation. Append only.

    The confirmation is the post's expected answer. It keeps the reviewer's identity, the
    evidence they recorded, a fingerprint of the label set and its sequence in an append-only
    history, so a later revision supersedes an earlier one without erasing it.

    Only an explicit human attestation (``HUMAN_DEVELOPER``) is accepted: the agent's
    proposal is never a confirmation, and the module never fills a label itself. ``evidence``
    is stored verbatim; ``ambiguity`` is the reviewer's own note about what the post leaves
    open, and is not the same as a material-ambiguity flag (:func:`flag_material_ambiguity`).
    """
    if not str(reviewer or "").strip():
        raise ValueError("a confirmation needs a reviewer")
    if str(basis) not in DEVELOPER_CONFIRMATION_BASES:
        raise ValueError("a developer confirmation must be attested as %s"
                         % ", ".join(DEVELOPER_CONFIRMATION_BASES))
    validate_labels(labels)
    updated = copy.deepcopy(test)
    review = updated.setdefault("human_review", blank_review())
    history = developer_confirmations(review)
    previous = history[-1] if history else None
    record = {
        "sequence": len(history) + 1,
        "reviewer": str(reviewer).strip(),
        "at": reviewed_at or datetime.now(timezone.utc).isoformat(),
        "basis": str(basis),
        "labels": copy.deepcopy(labels),
        "evidence": copy.deepcopy(evidence) if isinstance(evidence, dict) else {},
        "ambiguity": str(ambiguity or ""),
        "agent_proposal_seen": bool(agent_proposal_seen),
        "labels_fingerprint": _hash(json.dumps(labels, sort_keys=True, ensure_ascii=False)),
        "supersedes": (previous or {}).get("labels_fingerprint") if previous else None,
    }
    review.setdefault("developer_confirmations", []).append(record)
    review["developer_confirmation"] = copy.deepcopy(record)
    _slots(review)
    _refresh_status(review, _proposal_geography(updated))
    return updated


def flag_material_ambiguity(test, flagged_by, reason, flagged_at=None):
    """Flag a post whose expected answer is materially ambiguous. Append only.

    A flagged post still needs a second independent attested review before it can freeze; an
    ordinary post does not. The flag is never removed or rewritten by the pipeline, and a
    developer cannot close it by confirming the same post again.
    """
    if not str(flagged_by or "").strip():
        raise ValueError("a material-ambiguity flag needs the person who raised it")
    if not str(reason or "").strip():
        raise ValueError("a material-ambiguity flag needs a reason")
    updated = copy.deepcopy(test)
    review = updated.setdefault("human_review", blank_review())
    review.setdefault("material_ambiguity_flags", []).append(
        {"flagged_by": str(flagged_by).strip(), "reason": str(reason).strip(),
         "at": flagged_at or datetime.now(timezone.utc).isoformat(), "resolved": False})
    _slots(review)
    _refresh_status(review, _proposal_geography(updated))
    return updated


def record_disagreement(test, field, reviewer_a_value, reviewer_b_value,
                        agent_value=None, note=""):
    """Append a disagreement between the two reviewers. Append only.

    Both reviewers' values and the agent's proposal are kept, so a later reader sees the
    disagreement itself rather than one side of it. The review status becomes DISAGREEMENT.
    """
    if not str(field or "").strip():
        raise ValueError("A disagreement needs a field")
    updated = copy.deepcopy(test)
    review = updated.setdefault("human_review", blank_review())
    _slots(review)
    review["status"] = "DISAGREEMENT"
    review.setdefault("disagreements", []).append(
        {"field": field, "reviewer_a_value": reviewer_a_value,
         "reviewer_b_value": reviewer_b_value, "agent_value": agent_value, "note": note})
    return updated


def record_adjudication(test, field, resolved_value, adjudicator, note=""):
    """Record who settled an open disagreement and on what value. Append only.

    The disagreement row itself is never rewritten: the adjudication is a separate record
    naming its adjudicator, so the disagreement stays visible beside its resolution.
    """
    if not str(field or "").strip() or not str(adjudicator or "").strip():
        raise ValueError("An adjudication needs a field and an adjudicator")
    updated = copy.deepcopy(test)
    review = updated.setdefault("human_review", blank_review())
    _slots(review)
    review.setdefault("adjudications", []).append(
        {"field": field, "resolved_value": resolved_value, "adjudicator": adjudicator,
         "note": note})
    return updated


# --- gates -------------------------------------------------------------------------------

def validate_dataset(dataset, spec=None, exclude_fingerprints=()):
    """Every reason a V5 dataset is not structurally ready. No review judgement here.

    An empty list means the dataset is populated, every post carries source evidence and a
    geography proposal, expectations are proposals only, no post repeats a V1-V4 post, and
    every stratum is represented. It says nothing about model accuracy, and nothing about
    whether the human review is complete - :func:`review_problems` answers that.
    """
    spec = spec or load_spec()
    known = set(strata(spec))
    excluded = {str(item) for item in exclude_fingerprints if str(item).strip()}
    problems = []

    def bad(path, problem):
        problems.append({"path": path, "problem": problem})

    if dataset.get("dataset_id") != DATASET_ID:
        bad("dataset_id", "expected %s" % DATASET_ID)
    tests = dataset.get("tests")
    if not isinstance(tests, list) or not tests:
        bad("tests", "no posts: the dataset is a specification, not a populated set")
        tests = []
    seen = set()
    per_stratum = {name: 0 for name in known}
    for index, test in enumerate(tests):
        path = "tests[%d]" % index
        key = str(test.get("key") or "").strip()
        if not key:
            bad(path, "missing key")
        elif key in seen:
            bad(path, "duplicate key %s" % key)
        seen.add(key)
        stratum = str(test.get("stratum") or "")
        if stratum not in known:
            bad(path, "unknown stratum %r" % stratum)
        else:
            per_stratum[stratum] += 1
        snapshot = test.get("snapshot") or {}
        if not str(snapshot.get("text_content") or "").strip():
            bad(path, "missing source text")
        if not str(snapshot.get("canonical_url") or "").startswith("http"):
            bad(path, "missing canonical_url source evidence")
        fingerprint = _fingerprint(test)
        if not fingerprint:
            bad(path, "missing content_fingerprint source evidence")
        elif fingerprint in excluded:
            bad(path, "post repeats a V1-V4 fingerprint")
        frozen = (str((dataset.get("ground_truth") or {}).get("status") or "") == "FROZEN"
                  or str((test.get("ground_truth") or {}).get("status") or "") == "FROZEN")
        if test.get("expected") and not frozen:
            bad(path, "expected must stay empty until the post is confirmed")
        if frozen:
            for field, value in (test.get("expected") or {}).items():
                if _normalised(confirmed_value(test, field)) != _normalised(value):
                    bad(path, "expected.%s is not the confirmed reviewer value" % field)
        if not _geography_proposal(test):
            bad(path, "proposed_expected.geography is required")
        review = test.get("human_review") or {}
        if review.get("status") not in REVIEW_STATUSES:
            bad(path, "human_review.status must be one of %s" % ", ".join(REVIEW_STATUSES))
        slots = [str(row.get("slot")) for row in review.get("reviewers") or []
                 if isinstance(row, dict)]
        if slots != list(REVIEWER_SLOTS):
            bad(path, "human_review needs the two independent reviewer slots A and B")
        for row in review.get("disagreements") or []:
            for field in ("field", "reviewer_a_value", "reviewer_b_value"):
                if field not in row:
                    bad(path, "disagreement row missing %s" % field)
    for name, count in per_stratum.items():
        if tests and count == 0:
            bad("strata.%s" % name, "stratum has no posts")
    return problems


def developer_confirmation(review):
    """The developer confirmation that may be frozen, or ``None`` when none is attested."""
    latest = latest_developer_confirmation(review)
    if latest and latest.get("basis") in DEVELOPER_CONFIRMATION_BASES:
        return latest
    return None


def review_problems(dataset):
    """What still blocks a paid V5 run: the confirmation gate.

    One attested developer confirmation settles a post. Only a post explicitly flagged as
    materially ambiguous still needs two different attested reviewers, and every open
    disagreement on such a post must carry an adjudication. The pipeline never fills either
    on its own.
    """
    problems = []
    for index, test in enumerate(dataset.get("tests") or []):
        path = "tests[%d]" % index
        review = test.get("human_review") or {}
        developer = developer_confirmation(review)
        needs_second = bool(open_material_ambiguity(review))
        if developer is None:
            rows = [row for row in review.get("reviewers") or [] if isinstance(row, dict)]
            filled = [row for row in rows
                      if str(row.get("reviewer") or "").strip() and row.get("labels")]
            if len(filled) < len(REVIEWER_SLOTS):
                missing = [slot for slot in REVIEWER_SLOTS
                           if slot not in {str(row.get("slot")) for row in filled}]
                problems.append({"path": path,
                                 "problem": "awaiting reviewer %s" % ", ".join(missing)})
            names = {str(row.get("reviewer") or "").strip().lower() for row in filled}
            if len(filled) == len(REVIEWER_SLOTS) and len(names) < len(REVIEWER_SLOTS):
                problems.append({"path": path,
                                 "problem": "the two reviewers are the same person"})
        elif needs_second and not second_review_satisfied(review):
            flags = open_material_ambiguity(review)
            problems.append({"path": path,
                             "problem": "material ambiguity flagged by %s requires a second "
                                        "independent review"
                                        % (flags[0].get("flagged_by") or "a reviewer")})
        settled = {str(row.get("field")) for row in review.get("adjudications") or []}
        for row in review.get("disagreements") or []:
            if str(row.get("field")) not in settled:
                if developer is not None and not needs_second:
                    continue
                problems.append({"path": path,
                                 "problem": "open disagreement on %s" % row.get("field")})
    return problems


def confirmed_value(test, field):
    """The confirmed value for one field, or ``None`` when nothing confirms it.

    The latest developer confirmation wins. Without one, an adjudication settles the field,
    and otherwise both reviewers must have recorded the same value. A field only one reviewer
    labelled, or two reviewers labelled differently and nobody adjudicated, is not confirmed.
    """
    review = test.get("human_review") or {}
    developer = developer_confirmation(review)
    if developer and field in (developer.get("labels") or {}):
        return developer["labels"][field]
    for row in review.get("adjudications") or []:
        if str(row.get("field")) == str(field):
            return row.get("resolved_value")
    rows = {str(row.get("slot")): row for row in review.get("reviewers") or []
            if isinstance(row, dict)}
    left = (rows.get("A") or {}).get("labels") or {}
    right = (rows.get("B") or {}).get("labels") or {}
    if field in left and field in right:
        return left[field] if _normalised(left[field]) == _normalised(right[field]) else None
    return None


def unconfirmed_fields(test):
    """Every field a reviewer labelled that the record does not confirm."""
    review = test.get("human_review") or {}
    rows = {str(row.get("slot")): row for row in review.get("reviewers") or []
            if isinstance(row, dict)}
    left = (rows.get("A") or {}).get("labels") or {}
    right = (rows.get("B") or {}).get("labels") or {}
    settled = {str(row.get("field")) for row in review.get("adjudications") or []}
    return sorted(field for field in set(left) | set(right)
                  if field not in settled and confirmed_value(test, field) is None)


def confirmation_problems(dataset):
    """What still blocks a freeze: an unattested confirmation, or a field nobody confirmed.

    A confirmation recorded without a human attestation cannot be frozen as ground truth, and
    neither can a field only one optional reviewer filled in. A materially ambiguous post also
    needs its second independent review before it can freeze.
    """
    problems = list(review_problems(dataset))
    for index, test in enumerate(dataset.get("tests") or []):
        path = "tests[%d]" % index
        review = test.get("human_review") or {}
        developer = developer_confirmation(review)
        if developer is None and latest_developer_confirmation(review) is not None:
            problems.append({"path": path,
                             "problem": "the developer confirmation is not an attested human "
                                        "confirmation"})
        if developer is not None:
            missing = [field for field in ALL_REVIEW_FIELDS
                       if field not in (developer.get("labels") or {})]
            if missing:
                problems.append({"path": path,
                                 "problem": "the developer confirmation is missing %s"
                                            % ", ".join(missing)})
        needs_second = bool(open_material_ambiguity(review))
        if developer is None or needs_second:
            for row in review.get("reviewers") or []:
                if not (str(row.get("reviewer") or "").strip() and row.get("labels")):
                    continue
                if row.get("basis") not in CONFIRMATION_BASES:
                    problems.append({"path": path,
                                     "problem": "reviewer %s is not an attested independent "
                                                "human review" % row.get("slot")})
        for field in unconfirmed_fields(test):
            problems.append({"path": path, "problem": "field %s is not confirmed" % field})
    return problems


def _confirmation_source(dataset):
    """How the dataset's expected answers were confirmed, in one word."""
    developer = reviewers = 0
    for test in dataset.get("tests") or []:
        review = test.get("human_review") or {}
        if developer_confirmation(review):
            developer += 1
        else:
            reviewers += 1
    if developer and reviewers:
        return "MIXED_HUMAN_CONFIRMATION"
    if developer:
        return "SINGLE_DEVELOPER_CONFIRMATION"
    return "TWO_INDEPENDENT_HUMAN_REVIEWERS"


def _confirmation_bases(dataset):
    """The attestation bases that actually produced this dataset's expected answers."""
    bases = set()
    for test in dataset.get("tests") or []:
        review = test.get("human_review") or {}
        developer = developer_confirmation(review)
        if developer is not None:
            bases.add(developer.get("basis"))
            continue
        for row in review.get("reviewers") or []:
            if isinstance(row, dict) and str(row.get("reviewer") or "").strip() and row.get("labels"):
                bases.add(row.get("basis"))
    return sorted(base for base in bases if base)


def freeze_ground_truth(dataset, frozen_at=None, spec=None, exclude_fingerprints=()):
    """Freeze the confirmed human ground truth. Refuses anything less.

    Every post must be structurally sound and confirmed by an attested human. One authorised
    developer reviewer can confirm an unambiguous calibration post on their own; an additional
    independent reviewer is required only when the post is explicitly flagged as materially
    ambiguous, and then the two reviewers must be different attested people. Every
    disagreement must be adjudicated and no field may be left unconfirmed. The frozen copy
    carries its own version, how it was confirmed, the 30/120 split and a timestamp; the input
    dataset is not mutated.
    """
    problems = validate_dataset(dataset, spec, exclude_fingerprints)
    problems += confirmation_problems(dataset)
    if problems:
        raise ValueError("Ground truth cannot be frozen: " + "; ".join(
            "%s %s" % (row["path"], row["problem"]) for row in problems[:5]))
    out = copy.deepcopy(dataset)
    fields = set()
    for test in out["tests"]:
        expected = {}
        labelled = set()
        for row in (test.get("human_review") or {}).get("reviewers") or []:
            if isinstance(row, dict):
                labelled |= set((row.get("labels") or {}).keys())
        developer = developer_confirmation(test.get("human_review") or {})
        if developer is not None:
            labelled |= set((developer.get("labels") or {}).keys())
        for field in list(ALL_REVIEW_FIELDS) + sorted(labelled - set(ALL_REVIEW_FIELDS)):
            value = confirmed_value(test, field)
            if value is not None:
                expected[field] = value
                fields.add(field)
        test["expected"] = expected
    split_row = split(out, CALIBRATION_SIZE, 0, spec)
    source = _confirmation_source(out)
    out["ground_truth"] = {
        "status": "FROZEN", "version": GROUND_TRUTH_VERSION,
        "frozen_at": frozen_at or datetime.now(timezone.utc).isoformat(),
        "source": source,
        "confirmation_workflow": REVIEW_WORKFLOW_VERSION,
        "reviewer_basis": _confirmation_bases(out),
        "posts": len(out["tests"]),
        "calibration": split_row["calibration"],
        "holdout": split_row["holdout"],
        "fields": sorted(fields),
        "note": ("Confirmed by an authorised developer, or by two independent reviewers where "
                 "a post was flagged materially ambiguous, and frozen before any paid "
                 "evaluation. A model proposal is never a confirmation."),
    }
    return out


def ready_to_run(dataset, spec=None, exclude_fingerprints=()):
    """Every gate at once: structurally sound, fully reviewed and confirmed."""
    problems = validate_dataset(dataset, spec, exclude_fingerprints)
    problems += confirmation_problems(dataset)
    return {"ready": not problems, "problems": problems}


def summary(dataset):
    """Coverage of a V5 dataset: posts, strata, confirmation progress and disagreements."""
    tests = dataset.get("tests") or []
    per_stratum = {name: 0 for name in strata()}
    statuses = {name: 0 for name in REVIEW_STATUSES}
    slots = {slot: 0 for slot in REVIEWER_SLOTS}
    disagreements, adjudications, open_disagreements = 0, 0, 0
    developer_confirmed, ambiguity_flags, awaiting_second = 0, 0, 0
    sources = {"SINGLE_DEVELOPER": 0, "TWO_REVIEWERS": 0, "NONE": 0}
    for test in tests:
        name = str(test.get("stratum") or "")
        if name in per_stratum:
            per_stratum[name] += 1
        review = test.get("human_review") or {}
        status = str(review.get("status") or "")
        if status in statuses:
            statuses[status] += 1
        for row in review.get("reviewers") or []:
            slot = str(row.get("slot"))
            if slot in slots and str(row.get("reviewer") or "").strip() and row.get("labels"):
                slots[slot] += 1
        if developer_confirmation(review):
            developer_confirmed += 1
            sources["SINGLE_DEVELOPER"] += 1
        elif second_review_satisfied(review):
            sources["TWO_REVIEWERS"] += 1
        else:
            sources["NONE"] += 1
        if second_review_required(review):
            awaiting_second += 1
        ambiguity_flags += len(material_ambiguity_flags(review))
        rows = review.get("disagreements") or []
        disagreements += len(rows)
        adjudications += len(review.get("adjudications") or [])
        settled = {str(row.get("field")) for row in review.get("adjudications") or []}
        open_disagreements += sum(1 for row in rows if str(row.get("field")) not in settled)
    return {"dataset_id": dataset.get("dataset_id"), "spec_version": SPEC_VERSION,
            "confirmation_workflow": REVIEW_WORKFLOW_VERSION,
            "posts": len(tests), "target_size": TARGET_SIZE,
            "split": {"calibration": CALIBRATION_SIZE, "holdout": HOLDOUT_SIZE},
            "ground_truth": str((dataset.get("ground_truth") or {}).get("status")
                                or "NOT_FROZEN"),
            "per_stratum": per_stratum, "review_status": statuses,
            "reviewers_recorded": slots, "disagreements": disagreements,
            "open_disagreements": open_disagreements, "adjudications": adjudications,
            "developer_confirmed": developer_confirmed,
            "confirmation_source": sources,
            "second_review_required": awaiting_second,
            "material_ambiguity_flags": ambiguity_flags}
