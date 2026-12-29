"""C4 independent-calibration preparation: the frozen baseline and the six-post selection.

Two things live here and nothing else:

* **The frozen C4 baseline.** Every identifier a future run has to record, read from the
  objects that own them, plus the two facts the last report got wrong or left open: where the
  C4 instruction blocks actually sit in the assembled request (the user message, not the
  system prompt), and whether a request can carry a reference label. Drift is detected by
  :func:`baseline_problems` instead of being described in prose.
* **The six-post selection.** Which calibration posts this round prepares, which coverage axis
  each one was chosen for, and why. A post key is the only post-level fact here.

No post text, no proposed answer and no ground truth are stored in this module: a proposed
reference stays outside the repository until a developer confirms it, and the 120-post holdout
is never read. The proposals themselves are validated by :func:`proposal_problems` from a file
that never enters the repository.
"""
import os

BASELINE_VERSION = "C4_CALIBRATION_BASELINE_20261228_1"
CALIBRATION_ID = "C4_INDEPENDENT_CALIBRATION_20261228_1"

# The identifiers a C4 run must record, pinned so a change is a failure rather than a note.
EXPECTED = {
    "contract": "LAYER1_20261225_COMPACT_5",
    "wire_contract": "PHASE1_CONTEXT_20261225_C4",
    "prompt_version": "LAYER1_PROMPT_20261225_10",
    "resolver": "BAWASLU_GEO_RESOLVER_20261225_1",
    "aliases": "BAWASLU_GEO_ALIASES_20261225_1",
    "anchor_vocabulary": "C4_EVENT_ANCHOR_20261225_1",
    "anchor_checks": "C4_ANCHOR_CHECKS_20261228_4",
    "date_checks": "C4_DATE_CHECKS_20261228_2",
    "geo_checks": "C4_GEO_CHECKS_20261228_3",
}

# The six coverage axes this round has to exercise, so the selection is checked against the
# brief rather than trusted.
COVERAGE_AXES = {
    "incident_geography": "explicit physical incident geography",
    "affected_geography": "affected geography without an established incident location",
    "multiple_roles": "multiple geographic references carrying different roles",
    "wrongdoing_vs_administration": "reported electoral wrongdoing versus ordinary formal "
                                    "administration",
    "dates": "multiple dates or incomplete temporal information",
    "insufficient_evidence": "short, ambiguous or insufficient-evidence content",
}

SELECTION = (
    {"key": "V5-103", "axes": ("incident_geography", "wrongdoing_vs_administration"),
     "reason": ("The only calibration post in the subset that states a physical incident "
                "place outright: a crowd storming the Bawaslu office in Kabupaten Bulukumba. "
                "It also carries reported wrongdoing as an unelaborated allegation, with no "
                "date and no province name, so it tests incident geography against a bare "
                "allegation.")},
    {"key": "V5-030", "axes": ("affected_geography",),
     "reason": ("A place reported as affected (victims of suspected food poisoning in "
                "Kabupaten Batang, Jawa Tengah) with no place for the event itself and no "
                "electoral content. It tests the affected-versus-incident split and the "
                "relevance decision on a post that is not about an election at all.")},
    {"key": "V5-096", "axes": ("multiple_roles", "dates"),
     "reason": ("Four places with four different jobs in one post - a birth province, a birth "
                "town, a city of education and a dateline capital - plus a birth date, a "
                "year-only conduct date and no date for the conviction. It is also truncated "
                "mid-sentence in the snapshot, so incomplete source content is exercised.")},
    {"key": "V5-140", "axes": ("wrongdoing_vs_administration", "insufficient_evidence"),
     "reason": ("Ordinary formal administration with no wrongdoing: a flyer announcing a "
                "published Bawaslu decision. Its only geographic signal is a hashtag naming "
                "the publishing office, and it states no date, so it tests whether geography "
                "and dates are invented from a flyer.")},
    {"key": "V5-043", "axes": ("insufficient_evidence",),
     "reason": ("A 90-character headline with no body: an internal Bawaslu training on money "
                "politics. The violation vocabulary appears as a training topic, not as a "
                "reported act, so it tests the topic-versus-act distinction and how little a "
                "headline can support.")},
    {"key": "V5-028", "axes": ("multiple_roles", "affected_geography"),
     "reason": ("A reported official statement made in a named court hearing: the only places "
                "are the hearing venue and its city, while the reported inaccessibility has no "
                "place at all. It tests a venue role against an institution's jurisdiction and "
                "a hearing date inside a dated case number.")},
)


def _layer():
    from . import assessment_layer1_c4_20261225 as layer
    return layer


def prompt_placement(probe="CALIBRATION PLACEMENT PROBE"):
    """Where each C4 instruction block actually appears in the assembled request.

    The previous report described ``GEO_NOTE`` as both a system-prompt addition and part of
    the user message. This reads the request the provider would receive and counts, so the
    placement is measured rather than remembered.
    """
    from .assessment_context_c4_20261225 import (
        ANCHOR_NOTE, DATE_NOTE, GEO_NOTE, PROVINCE_NOTE, ROLE_NOTE,
    )
    layer = _layer()
    messages = layer.build_messages(probe)
    system = messages[0]["content"]
    user = messages[1]["content"]
    notes = {}
    for name, note in (("anchor", ANCHOR_NOTE), ("role", ROLE_NOTE), ("geo", GEO_NOTE),
                       ("date", DATE_NOTE), ("province", PROVINCE_NOTE)):
        first = note.splitlines()[0]
        notes[name] = {"in_system": system.count(note), "in_user": user.count(note),
                       "first_line_in_system": system.count(first),
                       "first_line_in_user": user.count(first)}
    geo_at = user.find(GEO_NOTE)
    return {"roles": [message.get("role") for message in messages],
            "system_chars": len(system), "user_chars": len(user), "notes": notes,
            "geo_offset": geo_at,
            "geo_after_criteria": geo_at > user.find("RELEVANCE CRITERIA"),
            "geo_before_schema": 0 <= geo_at < user.find("RESPONSE SCHEMA"),
            "geo_before_post": 0 <= geo_at < user.rfind("\nPOST\n"),
            "geo_occurrences": system.count(GEO_NOTE) + user.count(GEO_NOTE),
            "system_prompt_is_c4": layer.C4_SYSTEM_MARKER in system}


def prompt_problems(placement):
    """Every way the assembled request differs from the frozen instruction layout."""
    problems = []
    if placement["roles"] != ["system", "user"]:
        problems.append("request roles %s" % placement["roles"])
    if placement["geo_occurrences"] != 1:
        problems.append("geo note appears %d times" % placement["geo_occurrences"])
    for name, row in sorted(placement["notes"].items()):
        if row["in_user"] != 1 or row["in_system"] != 0:
            problems.append("%s note system/user %d/%d"
                            % (name, row["in_system"], row["in_user"]))
    for fact in ("geo_after_criteria", "geo_before_schema", "geo_before_post",
                 "system_prompt_is_c4"):
        if not placement[fact]:
            problems.append(fact.replace("_", " ") + " is false")
    return problems


def leakage_problems(dataset, keys=None):
    """Reference-label leakage into the request a provider would receive.

    The request may carry criteria, the schema and the post - never the post's key, its
    fingerprint, its stratum or its label, and never the ground-truth blocks.
    """
    from . import ai_test_set_v5_20261225 as v5
    layer = _layer()
    by_key = {str(test.get("key")): test for test in dataset.get("tests") or []}
    problems = []
    for key in (keys or [row["key"] for row in SELECTION]):
        test = by_key.get(key)
        if test is None:
            problems.append("%s: not in the dataset" % key)
            continue
        snapshot = test.get("snapshot") or {}
        user = layer.build_messages(snapshot.get("text_content") or "probe")[1]["content"]
        for name, value in (("post key", key),
                            ("content fingerprint", snapshot.get("content_fingerprint")),
                            ("stratum", test.get("stratum")), ("label", test.get("label")),
                            ("ground truth", "ground_truth"),
                            ("scored expectations", "scored_expectations"),
                            ("proposed expectations", "proposed_expected")):
            if value and str(value) in user:
                problems.append("%s: %s appears in the request" % (key, name))
    return problems


def selection_problems(dataset):
    """The selection against the brief: calibration only, unfrozen, and covering every axis."""
    from . import ai_test_set_v5_20261225 as v5
    plan = v5.split(dataset)
    calibration = set(plan["calibration"])
    holdout = set(plan["holdout"])
    by_key = {str(test.get("key")): test for test in dataset.get("tests") or []}
    problems, seen, covered = [], set(), set()
    for row in SELECTION:
        key = row["key"]
        if key in seen:
            problems.append("%s: selected twice" % key)
        seen.add(key)
        if key in holdout:
            problems.append("%s: a holdout post" % key)
        elif key not in calibration:
            problems.append("%s: not a calibration post" % key)
        test = by_key.get(key)
        if test is None:
            problems.append("%s: not in the dataset" % key)
            continue
        if str((test.get("ground_truth") or {}).get("status") or "") == "FROZEN":
            problems.append("%s: already frozen" % key)
        if not str((test.get("snapshot") or {}).get("text_content") or "").strip():
            problems.append("%s: no post text" % key)
        covered.update(row["axes"])
    unknown = sorted(covered - set(COVERAGE_AXES))
    if unknown:
        problems.append("unknown coverage axes: " + ", ".join(unknown))
    missing = sorted(set(COVERAGE_AXES) - covered)
    if missing:
        problems.append("coverage axes not covered: " + ", ".join(missing))
    if len(SELECTION) != 6:
        problems.append("%d posts selected, 6 required" % len(SELECTION))
    return problems


def provider_record():
    """Provider configuration, recorded as configuration - never as a secret value.

    The model id and base URL are deployment secrets, so only their presence and whether the
    documented default was used are recorded; the durable canary row keeps the resolved model
    id at run time.
    """
    from . import ai_provider_config as config
    return {"model_env": "OPENAI_MODEL", "base_url_env": "OPENAI_BASE_URL",
            "model_env_present": bool(os.getenv("OPENAI_MODEL", "").strip()),
            "model_is_default": config.model() == config.DEFAULT_MODEL,
            "base_url_is_default": config.base_url() == config.DEFAULT_BASE_URL,
            "seed": config.seed(), "max_output_tokens": config.max_output_tokens(),
            "schema_mode_env": "BAWASLU_LAYER1_STRICT_SCHEMA",
            "schema_mode_env_present": bool(
                os.getenv("BAWASLU_LAYER1_STRICT_SCHEMA", "").strip())}


def baseline(commit=None, generated_at=None):
    """Everything a future evaluation has to be able to compare itself against."""
    from . import c4_comparison_20261228 as comparison
    layer = _layer()
    loaded = layer.identifiers()
    drift = {name: {"expected": want, "loaded": loaded.get(name)}
             for name, want in EXPECTED.items() if loaded.get(name) != want}
    placement = prompt_placement()
    preflight = layer.preflight()
    return {"baseline_version": BASELINE_VERSION, "calibration_id": CALIBRATION_ID,
            "generated_at": generated_at, "commit": commit,
            # The comparison definition is not a model-facing identifier: it decides how a
            # recorded answer is scored, so a run names it beside the identifiers instead.
            "comparison_version": comparison.COMPARISON_VERSION,
            "identifiers": loaded, "expected": dict(EXPECTED), "identifier_drift": drift,
            "prompt_placement": placement, "prompt_problems": prompt_problems(placement),
            "schema_mode": layer.schema_mode(),
            "preflight_problems": preflight["problems"],
            "schema": {key: preflight["loaded"][key] for key in (
                "schema_contract", "strict_schema_contract", "schema_anchor_classes",
                "schema_anchor_statuses", "schema_date_kinds", "strict_schema_problems")},
            "provider": provider_record(),
            "diagnostics": {"switch": "BAWASLU_ASSESSMENT_DIAGNOSTICS",
                            "enabled_by_default": False,
                            "store": "/data/uploads/history/ai_assessment_diagnostics.jsonl"},
            "selection": [dict(row, axes=list(row["axes"])) for row in SELECTION],
            "coverage_axes": dict(COVERAGE_AXES)}


# --- proposed-reference validation ---------------------------------------------------------

_LABEL_FIELDS = ("relevance", "violation_screening", "event_anchor_class", "event_anchor_value",
                 "registry_derived_province", "kabupaten_kota", "explicit_geographic_mentions",
                 "geographic_roles", "incident_vs_affected_geography", "dates",
                 "unknown_outcome", "unresolved_ambiguity")
_ABSENT = ("UNKNOWN", "NONE", "NOT_ASSERTED", "UNDETERMINED", "NOT_APPLICABLE", "")


def _present(value):
    """Whether a proposed label actually says something.

    An all-empty split (no incident, affected, named or institutional place) says nothing, so
    it needs no supporting excerpt; a mapping with any non-empty value does.
    """
    if isinstance(value, str):
        return value.strip().upper() not in _ABSENT
    if isinstance(value, dict):
        return any(_present(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return bool(value)
    return value is not None


def _norm(value):
    """Case- and whitespace-insensitive form, for a mention rather than an excerpt.

    A mention is matched the way the repository's own grounding check matches it, so a
    dateline's ``JAKARTA`` and the mention ``Jakarta`` are the same place. An evidence excerpt
    is matched exactly: it has to be the post's own characters.
    """
    return " ".join(str(value or "").casefold().split())


def _provinces_supported(post):
    from .geography_resolution_20261225 import post_provinces, resolve_place
    supported = {row["province_code"] for row in post_provinces(post)}
    return supported, resolve_place


def _post_problems(post, labels, evidence):
    """Every proposal field the post itself does not support."""
    from .assessment_context_c3_20261225 import ROLE_ORDER
    from .assessment_context_c4_20261225 import DATE_KINDS
    from . import ai_test_set_v5_20261225 as v5
    problems = []

    def bad(field, problem):
        problems.append({"field": field, "problem": problem})

    missing = [field for field in _LABEL_FIELDS if field not in labels]
    if missing:
        problems.append({"field": ", ".join(missing), "problem": "label field missing"})
    extra = sorted(set(labels) - set(_LABEL_FIELDS))
    if extra:
        problems.append({"field": ", ".join(extra), "problem": "unknown label field"})

    def quoted(field, value):
        for item in (value if isinstance(value, list) else [value]):
            if isinstance(item, str) and item.strip() and item.strip().upper() not in _ABSENT:
                if item not in post:
                    bad(field, "excerpt is not a verbatim part of the post: %r" % item)

    if labels.get("relevance") not in v5.RELEVANCE_VALUES:
        bad("relevance", "not one of %s" % (v5.RELEVANCE_VALUES,))
    if labels.get("violation_screening") not in v5.VIOLATION_SCREENING_VALUES:
        bad("violation_screening", "not one of %s" % (v5.VIOLATION_SCREENING_VALUES,))
    anchor_class = labels.get("event_anchor_class")
    if anchor_class not in v5.EVENT_ANCHOR_CLASSES:
        bad("event_anchor_class", "not one of %s" % (v5.EVENT_ANCHOR_CLASSES,))
    anchor_value = labels.get("event_anchor_value")
    if anchor_class == "NO_QUALIFYING_SUBSTANTIVE_EVENT":
        if _present(anchor_value):
            bad("event_anchor_value", "a post with no qualifying event carries no anchor value")
    elif not _present(anchor_value):
        bad("event_anchor_value", "an anchored class needs the post's own words")
    else:
        quoted("event_anchor_value", anchor_value)

    mentions = labels.get("explicit_geographic_mentions") or []
    for mention in mentions:
        if _norm(mention) not in _norm(post):
            bad("explicit_geographic_mentions",
                "mention is not part of the post: %r" % mention)
    roles = labels.get("geographic_roles") or {}
    if not isinstance(roles, dict):
        bad("geographic_roles", "roles must map a mention to a role")
    else:
        for mention, role in roles.items():
            if _norm(mention) not in _norm(post):
                bad("geographic_roles", "mention is not part of the post: %r" % mention)
            if str(role or "").upper() not in ROLE_ORDER:
                bad("geographic_roles", "unknown role %r" % role)
        if set(roles) != set(mentions):
            bad("geographic_roles", "every explicit mention needs exactly one role")

    dates = labels.get("dates") or []
    if not isinstance(dates, list):
        bad("dates", "dates must be a list of {value, kind}")
    else:
        for row in dates:
            if not isinstance(row, dict) or "value" not in row or "kind" not in row:
                bad("dates", "a date row needs value and kind")
                continue
            if row["value"] not in post:
                bad("dates", "date is not a verbatim part of the post: %r" % row["value"])
            if row["kind"] not in DATE_KINDS:
                bad("dates", "unknown date kind %r" % row["kind"])

    supported, resolve_place = _provinces_supported(post)
    claims = labels.get("registry_derived_province") or {}
    if not isinstance(claims, dict):
        bad("registry_derived_province", "provinces must map a mention to a claim")
    else:
        for mention, claim in claims.items():
            if _norm(mention) not in _norm(post):
                bad("registry_derived_province", "mention is not in the post: %r" % mention)
            code = (claim or {}).get("province_code") if isinstance(claim, dict) else None
            if not code:
                bad("registry_derived_province", "a claim needs a province_code")
                continue
            if code in supported:
                continue
            if resolve_place(mention, post, "")["province_code"] == code:
                continue
            bad("registry_derived_province",
                "the post establishes neither province %s nor a place inside it" % code)

    regencies = labels.get("kabupaten_kota") or {}
    if not isinstance(regencies, dict):
        bad("kabupaten_kota", "regencies must map a mention to a regency")
    else:
        for mention, regency in regencies.items():
            if _norm(mention) not in _norm(post):
                bad("kabupaten_kota", "mention is not in the post: %r" % mention)
            if isinstance(regency, str) and _present(regency) and regency not in post:
                bad("kabupaten_kota", "regency is not in the post: %r" % regency)

    split = labels.get("incident_vs_affected_geography") or {}
    if not isinstance(split, dict):
        bad("incident_vs_affected_geography", "must be an object")
    else:
        for bucket in ("incident", "affected", "named_only", "institutional"):
            if bucket not in split:
                bad("incident_vs_affected_geography", "bucket %r missing" % bucket)
        for bucket, values in split.items():
            if isinstance(values, list):
                for place in values:
                    if _norm(place) not in _norm(post):
                        bad("incident_vs_affected_geography." + bucket,
                            "place is not part of the post: %r" % place)
        if set(split.get("incident") or []) - set(roles):
            bad("incident_vs_affected_geography",
                "an incident place is not one of the role mentions")

    unknown = labels.get("unknown_outcome") or {}
    if not isinstance(unknown, dict) or "provinces" not in unknown or "fields" not in unknown:
        bad("unknown_outcome", "needs provinces and fields")
    if not str(labels.get("unresolved_ambiguity") or "").strip():
        bad("unresolved_ambiguity", "every proposal records what stays open")

    if not isinstance(evidence, dict):
        problems.append({"field": "evidence", "problem": "evidence must be an object"})
        return problems
    for field in _LABEL_FIELDS:
        if field in ("unknown_outcome", "unresolved_ambiguity"):
            continue
        value = labels.get(field)
        quotes = evidence.get(field) or []
        if _present(value) and not quotes:
            bad(field, "a proposed label needs at least one supporting excerpt")
        for quote in quotes:
            if not isinstance(quote, str) or quote not in post:
                bad("evidence." + field, "excerpt is not a verbatim part of the post: %r"
                    % (quote,))
    return problems


def proposal_problems(package, dataset):
    """Every reason the six proposed references may not be treated as a reference set."""
    from . import ai_test_set_v5_20261225 as v5
    problems = []
    if str(package.get("status") or "") != "PROPOSED":
        problems.append({"key": "*", "field": "status",
                         "problem": "a proposed package is marked PROPOSED"})
    if package.get("frozen") is not False or package.get("not_ground_truth") is not True:
        problems.append({"key": "*", "field": "provenance",
                         "problem": "a proposal is never frozen and never ground truth"})
    by_key = {str(test.get("key")): test for test in dataset.get("tests") or []}
    plan = v5.split(dataset)
    holdout = set(plan["holdout"])
    expected_keys = [row["key"] for row in SELECTION]
    posts = package.get("posts") or []
    if [str(row.get("key")) for row in posts] != expected_keys:
        problems.append({"key": "*", "field": "posts",
                         "problem": "the package must carry exactly the six selected posts, "
                                    "in selection order"})
    for row in posts:
        key = str(row.get("key"))
        if key in holdout:
            problems.append({"key": key, "field": "key", "problem": "a holdout post"})
            continue
        if str(row.get("reference_status") or "") != "PROPOSED":
            problems.append({"key": key, "field": "reference_status",
                             "problem": "every proposed reference is marked PROPOSED"})
        test = by_key.get(key)
        if test is None:
            problems.append({"key": key, "field": "key", "problem": "not in the dataset"})
            continue
        post = str((test.get("snapshot") or {}).get("text_content") or "")
        if row.get("text") != post:
            problems.append({"key": key, "field": "text",
                             "problem": "the package must quote the snapshot unchanged"})
        for item in _post_problems(post, row.get("labels") or {}, row.get("evidence") or {}):
            problems.append(dict(item, key=key))
    return problems
