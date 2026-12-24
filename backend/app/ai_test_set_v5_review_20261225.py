"""V5 review sheets, per-post ground truth and its grounding check.

A single authorised developer confirms a post's expected answer from a sheet that carries the
complete original post, its source and the nine review areas. :func:`developer_sheet` builds
that sheet with an empty editable answer and the agent proposal kept apart as a reference that
is never a confirmation. An optional independent review uses :func:`blind_sheet`, which shows
the post and the questions only: no agent proposal, no other reviewer's labels, no expectation.

Once the post is confirmed, :func:`freeze_post` turns its labels into frozen ground truth -
and only that post. The rest of the calibration subset stays pending and the 120-post holdout
is never read. Before anything is frozen, every scored expectation is checked against the post
itself (:func:`grounding_problems`): a province, a place, a date or an anchor value that the
post does not support is refused rather than frozen. A post explicitly flagged as materially
ambiguous still needs a second independent attested review before it can freeze.

Nothing here calls a provider, and nothing here invents a reviewer.
"""
import copy
import json
from datetime import datetime, timezone

from . import ai_test_set_v5_20261225 as v5
from .assessment_context_c3_20261225 import ROLE_ORDER
from .geography_resolution_20261225 import post_provinces, province_row, resolve_place

SHEET_VERSION = "AI_TEST_SET_V5_REVIEW_SHEET_20261225_1"
DEVELOPER_SHEET_VERSION = "AI_TEST_SET_V5_DEVELOPER_REVIEW_20261225_1"
FREEZE_VERSION = v5.GROUND_TRUTH_VERSION
REQUIRED_FIELDS = tuple(v5.ALL_REVIEW_FIELDS)
ABSENT = ("UNKNOWN", "NONE", "NOT_ASSERTED", "UNDETERMINED", "NOT_APPLICABLE")

# The editable answer template, in the order the nine review areas ask for it. Every field is
# empty, so a sheet can never be mistaken for a proposed answer: the developer fills it, and
# the module refuses an untouched template.
LABEL_ORDER = ("relevance", "violation_screening", "event_anchor_class", "event_anchor_value",
               "registry_derived_province", "kabupaten_kota",
               "explicit_geographic_mentions", "geographic_roles",
               "incident_vs_affected_geography", "dates", "unknown_outcome",
               "unresolved_ambiguity")
_STRING_FIELDS = ("relevance", "violation_screening", "event_anchor_class",
                  "event_anchor_value", "unresolved_ambiguity")
_LIST_FIELDS = ("explicit_geographic_mentions", "dates")
EMPTY_LABELS = {field: ("" if field in _STRING_FIELDS
                        else [] if field in _LIST_FIELDS else {})
                for field in LABEL_ORDER}

# The nine things a reviewer answers, each mapped to the fields it fills. The order is the
# order the sheet asks them in: the post's relevance first, the geography last.
REVIEW_QUESTIONS = (
    {"area": 1, "fields": ("relevance",),
     "question": "Is the post about an electoral matter at all? RELEVANT, IRRELEVANT or "
                 "UNDETERMINED, and quote the sentence that decides it."},
    {"area": 2, "fields": ("violation_screening",),
     "question": "Should a violation type be shortlisted for review (POSSIBLE), does it need "
                 "more context (NEEDS_CONTEXT), or is there none (NONE)? An allegation stays "
                 "an allegation."},
    {"area": 3, "fields": ("event_anchor_class", "event_anchor_value"),
     "question": "Which substantive electoral matter is the post about, and which C4 class is "
                 "it: PROPOSED_ELECTORAL_ACTION, FORMAL_ELECTORAL_ADMIN_EVENT, "
                 "NAMED_ELECTORAL_EVENT_REFERENCE, REPORTED_ALLEGED_CONDUCT or "
                 "NO_QUALIFYING_SUBSTANTIVE_EVENT? Copy the value from the post."},
    {"area": 4, "fields": ("registry_derived_province", "kabupaten_kota"),
     "question": "Which province and which Kabupaten/Kota does each place belong to? UNKNOWN "
                 "is a correct answer when the post and the registry do not support one."},
    {"area": 5, "fields": ("explicit_geographic_mentions", "geographic_roles"),
     "question": "Every place the post names, quoted from the post, with its role: "
                 "INCIDENT_LOCATION, AFFECTED_LOCATION, ACTIVITY_LOCATION, "
                 "INSTITUTIONAL_JURISDICTION, MENTION_ONLY or PUBLISHER."},
    {"area": 6, "fields": ("registry_derived_province",),
     "question": "For each province: is it EXPLICIT (the post names it) or REGISTRY_DERIVED "
                 "(a Kabupaten/Kota in the post supplies it)?"},
    {"area": 7, "fields": ("incident_vs_affected_geography",),
     "question": "Which places did the conduct happen at, and which are only affected, named "
                 "or institutional? A proposed action affects a place; it does not happen there."},
    {"area": 8, "fields": ("dates",),
     "question": "Every date the post states with its role: INCIDENT_DATE only for the date of "
                 "the conduct itself, otherwise STATEMENT_DATE, EVENT_DATE, HEARING_DATE, "
                 "PUBLICATION_DATE or OTHER_DATE."},
    {"area": 9, "fields": ("unknown_outcome", "unresolved_ambiguity"),
     "question": "Record the words from the post that support each answer in `evidence`. "
                 "Which fields must stay empty or UNKNOWN, and what does the post leave "
                 "genuinely open? An ambiguity is recorded, never guessed away."},
)

# The JSON shape each field takes, so a frozen label can be compared without guessing.
LABEL_SHAPES = {
    "relevance": 'one of "RELEVANT", "IRRELEVANT", "UNDETERMINED"',
    "violation_screening": 'one of "POSSIBLE", "NEEDS_CONTEXT", "NONE"',
    "event_anchor_class": 'one of the five C4 anchor classes',
    "event_anchor_value": "the anchor text copied from the post, or \"\" when there is none",
    "explicit_geographic_mentions": '["<place as the post writes it>", ...]',
    "registry_derived_province": '{"<place>": {"province_code": "<code>", "basis": '
                                 '"EXPLICIT" | "REGISTRY_DERIVED" | "UNKNOWN"}}',
    "kabupaten_kota": '{"<place>": "<regency or city>", ...}',
    "geographic_roles": '{"<place>": "<role>", ...}',
    "incident_vs_affected_geography": '{"incident": [...], "affected": [...], '
                                      '"named_only": [...], "institutional": [...]}',
    "dates": '[{"value": "<date as the post writes it>", "kind": "<date kind>"}, ...]',
    "unknown_outcome": '{"provinces": [...], "fields": [...]} or true/false',
    "unresolved_ambiguity": '"<what the post leaves open>", or ""',
}


def _normalise(value):
    return " ".join(str(value or "").casefold().split())


def _strings(value):
    """Every non-empty string in a nested label, so a shape difference never hides one."""
    if isinstance(value, str):
        if value.strip():
            yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def _sheet_row(test):
    snapshot = test.get("snapshot") or {}
    return {"post_key": test.get("key"), "stratum": test.get("stratum"),
            "source": {"platform": snapshot.get("platform") or test.get("platform"),
                       "canonical_url": snapshot.get("canonical_url"),
                       "published_at": snapshot.get("published_at"),
                       "author_name": snapshot.get("author_name"),
                       "content_fingerprint": snapshot.get("content_fingerprint")},
            "text": snapshot.get("text_content")}


def blind_sheet(test, slot):
    """One reviewer's sheet: the post and the questions, with no label from anywhere.

    The sheet carries no agent proposal, no expectation and no other reviewer's slot, so a
    reviewer cannot anchor on either. ``labels`` is empty for them to fill and record with
    their own attestation.
    """
    if str(slot) not in v5.REVIEWER_SLOTS:
        raise ValueError("reviewer slot must be one of %s" % ", ".join(v5.REVIEWER_SLOTS))
    return {"sheet_version": SHEET_VERSION, "reviewer_slot": str(slot),
            **_sheet_row(test),
            "questions": [{"area": row["area"], "fields": list(row["fields"]),
                           "question": row["question"]} for row in REVIEW_QUESTIONS],
            "label_shapes": dict(LABEL_SHAPES),
            "labels": {field: "" for field in REQUIRED_FIELDS},
            "attestation": ("Record with basis HUMAN_INDEPENDENT only if you read the post "
                            "yourself and did not see the other reviewer's labels or the "
                            "agent's proposal."),
            "agent_proposal_included": False, "other_reviewer_included": False}


def developer_sheet(test):
    """One authorised developer's editable confirmation sheet.

    The complete original post and its source travel with the nine questions. The expected
    answer is an empty template, so no label is filled or approved for the developer; the
    agent proposal sits apart under ``reference_proposal`` and is explicitly not a
    confirmation. ``material_ambiguity`` is the only place a second review can be demanded.
    """
    return {"sheet_version": DEVELOPER_SHEET_VERSION,
            "mode": "SINGLE_DEVELOPER_CONFIRMATION",
            "confirmation_workflow": v5.REVIEW_WORKFLOW_VERSION,
            **_sheet_row(test),
            "sheet_file": "",
            "reviewer": "",
            "questions": [{"area": row["area"], "fields": list(row["fields"]),
                           "question": row["question"]} for row in REVIEW_QUESTIONS],
            "label_shapes": dict(LABEL_SHAPES),
            "expected_labels": copy.deepcopy(EMPTY_LABELS),
            "evidence": {field: "" for field in REQUIRED_FIELDS},
            "material_ambiguity": {"flagged": False, "reason": ""},
            "reference_proposal": copy.deepcopy(test.get("proposed_expected") or {}),
            "reference_proposal_is_confirmation": False,
            "attestation": ("Confirm with basis HUMAN_DEVELOPER only if you are an authorised "
                            "developer, you read the whole post yourself, and these labels are "
                            "your own reading - not the agent's proposal."),
            "confirmed": False}


def developer_markdown(sheet):
    """The same developer sheet as a readable, fillable document."""
    source = sheet.get("source") or {}
    lines = ["# V5 developer confirmation: %s" % sheet.get("post_key"),
             "",
             "Workflow: `%s`" % sheet.get("confirmation_workflow"),
             "Sheet version: `%s`" % sheet.get("sheet_version"),
             "Reviewer: %s" % (sheet.get("reviewer") or "________________"),
             "",
             "## Original post (complete)",
             "",
             "> " + (sheet.get("text") or "").replace("\n", "\n> "),
             "",
             "Source: %s" % source.get("canonical_url"),
             "Platform: %s · Published: %s · Author: %s" % (
                 source.get("platform"), source.get("published_at"),
                 source.get("author_name")),
             "Content fingerprint: `%s`" % source.get("content_fingerprint"),
             "",
             "## The nine review areas",
             ""]
    for row in sheet.get("questions") or []:
        lines += ["### %d. %s" % (row["area"], ", ".join("`%s`" % field
                                                        for field in row["fields"])),
                  "",
                  row["question"],
                  ""]
    lines += ["## Editable expected answer",
              "",
              "Fill `expected_labels` in `%s`. Every field must be answered; an empty list, "
              "object or string is a considered answer, not a blank." % (
                  sheet.get("sheet_file") or "the JSON sheet"),
              "",
              "```json",
              json.dumps(sheet.get("expected_labels") or {}, ensure_ascii=False, indent=2),
              "```",
              ""]
    lines += ["## Evidence",
              "",
              "Record the words from the post that support each field in `evidence` (JSON).",
              ""]
    lines += ["## Material ambiguity",
              "",
              "Leave `flagged` false when the post is unambiguous. Set it true and give a "
              "reason when the expected answer depends on a reading the post does not settle; "
              "a flagged post needs a second independent review before it can freeze.",
              ""]
    lines += ["## Agent proposal (reference only - never a confirmation)",
              "",
              "```json",
              json.dumps(sheet.get("reference_proposal") or {}, ensure_ascii=False, indent=2),
              "```",
              ""]
    lines += ["## Attestation", "", sheet.get("attestation") or "", ""]
    lines += ["## Confirm and freeze",
              "",
              "```",
              "python scripts/prepare_v5_review.py --confirm \"<this JSON file>\" "
              "--confirmed-by \"<your name>\"",
              "```",
              ""]
    return "\n".join(lines)


def confirm_developer_review(test, sheet, reviewer=None, reviewed_at=None):
    """Record one developer's confirmation from a filled sheet, and flag ambiguity if asked.

    The sheet must be for this post, its answer must be filled and use the engine's
    vocabulary, and a material-ambiguity flag must carry a reason. The confirmation is
    recorded with the reviewer's name, their evidence and the append-only history; nothing is
    approved on their behalf.
    """
    if not isinstance(sheet, dict):
        raise ValueError("a developer review sheet is required")
    if sheet.get("mode") != "SINGLE_DEVELOPER_CONFIRMATION":
        raise ValueError("not a single-developer review sheet")
    if str(sheet.get("post_key")) != str(test.get("key")):
        raise ValueError("the sheet is for %s, not %s"
                         % (sheet.get("post_key"), test.get("key")))
    if sheet.get("reference_proposal_is_confirmation"):
        raise ValueError("an agent proposal can never be a confirmation")
    labels = sheet.get("expected_labels")
    if not isinstance(labels, dict):
        raise ValueError("the sheet has no expected_labels")
    if all(not value for value in labels.values()):
        raise ValueError("the expected answer is still empty; a developer must fill it")
    v5.validate_labels(labels)
    name = str(reviewer or sheet.get("reviewer") or "").strip()
    if not name:
        raise ValueError("a confirmation needs the developer's name")
    ambiguity = sheet.get("material_ambiguity") or {}
    flagged = bool(ambiguity.get("flagged"))
    reason = str(ambiguity.get("reason") or "").strip()
    if flagged and not reason:
        raise ValueError("a material-ambiguity flag needs a reason")
    updated = v5.record_developer_confirmation(
        test, name, labels, reviewed_at=reviewed_at, basis="HUMAN_DEVELOPER",
        evidence=sheet.get("evidence") or {},
        ambiguity=labels.get("unresolved_ambiguity") or "",
        agent_proposal_seen=bool(sheet.get("reference_proposal")))
    if flagged:
        updated = v5.flag_material_ambiguity(updated, name, reason, flagged_at=reviewed_at)
    return updated


def record_sheet_review(test, sheet, reviewer, slot, reviewed_at=None):
    """Record an optional independent review from a filled blind sheet."""
    if not isinstance(sheet, dict):
        raise ValueError("a reviewer sheet is required")
    if str(sheet.get("post_key")) != str(test.get("key")):
        raise ValueError("the sheet is for %s, not %s"
                         % (sheet.get("post_key"), test.get("key")))
    if str(sheet.get("reviewer_slot") or slot) != str(slot):
        raise ValueError("the sheet is for reviewer %s, not %s"
                         % (sheet.get("reviewer_slot"), slot))
    labels = sheet.get("labels")
    if not isinstance(labels, dict):
        raise ValueError("the sheet has no labels")
    if all(not value for value in labels.values()):
        raise ValueError("the reviewer's labels are still empty")
    v5.validate_labels(labels)
    name = str(reviewer or sheet.get("reviewer") or "").strip()
    if not name:
        raise ValueError("a review needs the reviewer's name")
    return v5.record_review(test, slot, name, labels, reviewed_at=reviewed_at,
                            basis="HUMAN_INDEPENDENT")


def _province_claims(label, post):
    """{province_code: basis} from a reviewer's province label, whatever shape it takes."""
    claims = {}

    def add(code, basis, place=""):
        code = str(code or "").strip()
        if not code:
            return
        entry = claims.setdefault(code, {"basis": "", "places": []})
        if basis in ("EXPLICIT", "REGISTRY_DERIVED"):
            entry["basis"] = basis if entry["basis"] != "EXPLICIT" else "EXPLICIT"
        if place:
            entry["places"].append(place)

    if isinstance(label, dict):
        for place, claim in label.items():
            if isinstance(claim, dict):
                basis = str(claim.get("basis") or "").upper()
                code = claim.get("province_code") or resolve_place(
                    str(place), post, str(claim.get("province") or ""))["province_code"]
                add(code, basis, str(place))
            elif isinstance(claim, str) and claim.strip().upper() not in ABSENT:
                code = claim.strip() if claim.strip().isdigit() else \
                    resolve_place(str(place), post, claim)["province_code"]
                add(code, "", str(place))
    elif isinstance(label, (list, tuple)):
        for item in label:
            text = str(item or "").strip()
            if not text or text.upper() in ABSENT:
                continue
            code = text if text.isdigit() else resolve_place(text, post, "")["province_code"]
            add(code, "", text)
    for code, entry in claims.items():
        if not entry["basis"]:
            names = {_normalise(province_row(code)["province"]),
                     _normalise(province_row(code)["province_name_id"])} - {""}
            entry["basis"] = ("EXPLICIT" if any(name in _normalise(post) for name in names)
                              else "REGISTRY_DERIVED")
    return {code: {"basis": entry["basis"], "places": entry["places"]}
            for code, entry in sorted(claims.items())}


def scored_view(test):
    """The frozen labels in the shape the canary compares against, derived not invented.

    Only fields the reviewers actually confirmed appear, so an unconfirmed field is reported
    as missing ground truth rather than scored against a guess.
    """
    labels = {field: v5.confirmed_value(test, field) for field in REQUIRED_FIELDS}
    post = (test.get("snapshot") or {}).get("text_content") or ""
    view = {}
    if labels["registry_derived_province"] is not None:
        claims = _province_claims(labels["registry_derived_province"], post)
        view["provinces"] = sorted(claims)
        view["provinces_basis"] = {code: entry["basis"] for code, entry in claims.items()}
    for field in ("event_anchor_class", "event_anchor_value", "relevance",
                  "violation_screening", "unknown_outcome", "dates",
                  "explicit_geographic_mentions", "kabupaten_kota", "geographic_roles",
                  "incident_vs_affected_geography"):
        if labels[field] is not None:
            view[field] = labels[field]
    return view


def _post_index(dataset, key):
    for index, test in enumerate(dataset.get("tests") or []):
        if str(test.get("key")) == str(key):
            return index
    return None


def post_confirmation_problems(test):
    """Every reason this one post cannot be frozen yet. Review state only, no grounding.

    One attested developer confirmation is enough. A post explicitly flagged as materially
    ambiguous still needs one independent attested reviewer in addition to the developer, and
    any open disagreement on it must be adjudicated. Every required field must resolve to a
    confirmed value.
    """
    review = test.get("human_review") or {}
    problems = []
    developer = v5.developer_confirmation(review)
    if developer is None and v5.latest_developer_confirmation(review) is not None:
        problems.append("the developer confirmation is not an attested human confirmation")
    if developer is not None:
        missing = [field for field in REQUIRED_FIELDS
                   if field not in (developer.get("labels") or {})]
        if missing:
            problems.append("developer confirmation is missing %s" % ", ".join(missing))
    flags = v5.open_material_ambiguity(review)
    if flags and not v5.second_review_satisfied(review):
        problems.append("material ambiguity flagged by %s requires a second independent review"
                        % (flags[0].get("flagged_by") or "a reviewer"))
    if developer is None:
        rows = {str(row.get("slot")): row for row in review.get("reviewers") or []
                if isinstance(row, dict)}
        for slot in v5.REVIEWER_SLOTS:
            row = rows.get(slot) or {}
            if not str(row.get("reviewer") or "").strip() or not row.get("labels"):
                problems.append("reviewer %s has not recorded labels" % slot)
            elif row.get("basis") not in v5.CONFIRMATION_BASES:
                problems.append("reviewer %s is not an attested independent human review"
                                % slot)
        names = {str((rows.get(slot) or {}).get("reviewer") or "").strip().lower()
                 for slot in v5.REVIEWER_SLOTS}
        if all(names) and len(names) < len(v5.REVIEWER_SLOTS):
            problems.append("the two reviewers must be different people")
    settled = {str(row.get("field")) for row in review.get("adjudications") or []}
    for row in review.get("disagreements") or []:
        if str(row.get("field")) not in settled:
            if developer is not None and not flags:
                continue
            problems.append("open disagreement on %s" % row.get("field"))
    for field in REQUIRED_FIELDS:
        if v5.confirmed_value(test, field) is None:
            problems.append("field %s is not confirmed" % field)
    return problems


def grounding_problems(test):
    """Every scored expectation the post itself does not support.

    A reviewer can be mistaken, so a frozen value is checked against the post's own words: a
    place, a date, an anchor value or a province that the post does not establish is refused
    instead of being frozen. Enum fields carry no quotation and are not checked here.
    """
    post = (test.get("snapshot") or {}).get("text_content") or ""
    plain = _normalise(post)
    problems = []

    def bad(field, value, problem):
        problems.append({"field": field, "value": value, "problem": problem})

    def quoted(field, value):
        for item in _strings(value):
            if item.strip().upper() in ABSENT:
                continue
            if _normalise(item) not in plain:
                bad(field, item, "not found in the post")

    def dates(value):
        for row in value if isinstance(value, list) else [value]:
            item = row.get("value") if isinstance(row, dict) else row
            if isinstance(item, str) and item.strip() and _normalise(item) not in plain:
                bad("dates", item, "not found in the post")

    def place_map(field, value):
        if not isinstance(value, dict):
            quoted(field, value)
            return
        for place, claim in value.items():
            if _normalise(place) not in plain:
                bad(field, place, "not found in the post")
            quoted(field, claim)

    def roles(value):
        if not isinstance(value, dict):
            bad("geographic_roles", value, "roles must map a place to a role")
            return
        for mention, role in value.items():
            if _normalise(mention) not in plain:
                bad("geographic_roles", mention, "not found in the post")
            if str(role or "").upper() not in ROLE_ORDER:
                bad("geographic_roles", role, "unknown geographic role")

    def provinces(value):
        claims = _province_claims(value, post)
        supported = {row["province_code"] for row in post_provinces(post)}
        for code, entry in claims.items():
            if code in supported:
                continue
            # A place only supports a province when the post itself names it.
            resolved = {resolve_place(place, post, "")["province_code"]
                        for place in entry["places"]
                        if place and _normalise(place) in plain}
            if code in resolved:
                continue
            bad("registry_derived_province", code,
                "the post establishes neither the province nor a place inside it")

    for field in ("explicit_geographic_mentions", "incident_vs_affected_geography",
                  "event_anchor_value"):
        value = v5.confirmed_value(test, field)
        if value is None:
            continue
        if field == "event_anchor_value" and str(value or "").strip().upper() in ABSENT:
            continue
        quoted(field, value)
    date_rows = v5.confirmed_value(test, "dates")
    if date_rows is not None:
        dates(date_rows)
    regency_rows = v5.confirmed_value(test, "kabupaten_kota")
    if regency_rows is not None:
        place_map("kabupaten_kota", regency_rows)
    role_rows = v5.confirmed_value(test, "geographic_roles")
    if role_rows is not None:
        roles(role_rows)
    province_rows = v5.confirmed_value(test, "registry_derived_province")
    if province_rows is not None:
        provinces(province_rows)
    return problems


def freeze_post(dataset, key, frozen_at=None):
    """Freeze one post's confirmed ground truth. Every other post stays pending.

    The gates are the review gates (two different attested reviewers, every required field
    confirmed, every disagreement adjudicated) plus the grounding check, so a label the post
    does not support cannot be frozen. The dataset-level ground-truth block is left alone: a
    single frozen post is not a frozen dataset, and the holdout is never touched.
    """
    index = _post_index(dataset, key)
    if index is None:
        raise ValueError("Unknown post key %s" % key)
    out = copy.deepcopy(dataset)
    test = out["tests"][index]
    problems = ["%s %s" % (row["path"], row["problem"])
                for row in v5.validate_dataset(dataset)
                if row["path"] == "tests[%d]" % index]
    problems += post_confirmation_problems(test)
    problems += ["%s: %s" % (row["field"], row["problem"])
                 for row in grounding_problems(test)]
    if problems:
        raise ValueError("Ground truth for %s cannot be frozen: %s"
                         % (key, "; ".join(problems[:8])))
    confirmed = {field: v5.confirmed_value(test, field) for field in REQUIRED_FIELDS}
    test["expected"] = {field: value for field, value in confirmed.items()
                        if value is not None}
    test["scored_expectations"] = scored_view(test)
    review = test.get("human_review") or {}
    developer = v5.developer_confirmation(review)
    second = v5.second_review_satisfied(review)
    bases, reviewers = [], []
    if developer is not None:
        bases.append(developer.get("basis"))
        reviewers.append(developer.get("reviewer"))
        if second:
            for slot in v5.REVIEWER_SLOTS:
                row = next((item for item in review.get("reviewers") or []
                            if str(item.get("slot")) == slot), {})
                bases.append(row.get("basis"))
                reviewers.append(row.get("reviewer"))
        source = ("SINGLE_DEVELOPER_WITH_SECOND_REVIEW" if second
                  else "SINGLE_DEVELOPER_CONFIRMATION")
    else:
        for slot in v5.REVIEWER_SLOTS:
            row = next((item for item in review.get("reviewers") or []
                        if str(item.get("slot")) == slot), {})
            bases.append(row.get("basis"))
            reviewers.append(row.get("reviewer"))
        source = "TWO_INDEPENDENT_HUMAN_REVIEWERS"
    flags = v5.material_ambiguity_flags(review)
    test["ground_truth"] = {
        "status": "FROZEN", "version": FREEZE_VERSION,
        "frozen_at": frozen_at or datetime.now(timezone.utc).isoformat(),
        "source": source,
        "confirmation_workflow": v5.REVIEW_WORKFLOW_VERSION,
        "reviewer_basis": sorted({base for base in bases if base}),
        "post_key": str(key),
        "reviewers": list(dict.fromkeys(name for name in reviewers
                                        if str(name or "").strip())),
        "fields": sorted(confirmed),
        "adjudications": len(review.get("adjudications") or []),
        "material_ambiguity": {"flagged": bool(flags), "second_review": second,
                               "reasons": [row.get("reason") for row in flags]},
        "evidence": copy.deepcopy((developer or {}).get("evidence") or {}),
        "grounding": {"checked": sorted(checks_for_grounding(confirmed)), "problems": []},
        "note": ("Confirmed by an authorised developer, or by two independent reviewers where "
                 "the post was flagged materially ambiguous, and frozen before any paid "
                 "evaluation. A model proposal is never a confirmation."),
    }
    return out


def checks_for_grounding(confirmed):
    """The fields a grounding check actually reads, named for the frozen record."""
    return {field for field in ("explicit_geographic_mentions", "kabupaten_kota",
                                "incident_vs_affected_geography", "dates",
                                "event_anchor_value", "geographic_roles",
                                "registry_derived_province") if confirmed.get(field) is not None}
