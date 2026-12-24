"""V5-079 review sheets, per-post ground truth and its grounding check.

The two reviewers must work from a sheet that shows them the post and the questions, and
nothing else: no agent proposal, no other reviewer's labels, no expectation. :func:`blind_sheet`
builds exactly that, one slot at a time, and never fills a slot itself.

Once both slots are recorded, :func:`freeze_post` turns one post's confirmed labels into
frozen ground truth - and only that post. The rest of the calibration subset stays pending and
the 120-post holdout is never read. Before anything is frozen, every scored expectation is
checked against the post itself (:func:`grounding_problems`): a province, a place, a date or an
anchor value that the post does not support is refused rather than frozen.

Nothing here calls a provider, and nothing here invents a reviewer.
"""
import copy
from datetime import datetime, timezone

from . import ai_test_set_v5_20261225 as v5
from .assessment_context_c3_20261225 import ROLE_ORDER
from .geography_resolution_20261225 import post_provinces, province_row, resolve_place

SHEET_VERSION = "AI_TEST_SET_V5_REVIEW_SHEET_20261225_1"
FREEZE_VERSION = v5.GROUND_TRUTH_VERSION
REQUIRED_FIELDS = tuple(v5.ALL_REVIEW_FIELDS)
ABSENT = ("UNKNOWN", "NONE", "NOT_ASSERTED", "UNDETERMINED", "NOT_APPLICABLE")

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
     "question": "Which fields must stay empty or UNKNOWN, and what does the post leave "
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
            "source": {"platform": snapshot.get("platform"),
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
    """Every reason this one post cannot be frozen yet. Review state only, no grounding."""
    review = test.get("human_review") or {}
    problems = []
    rows = {str(row.get("slot")): row for row in review.get("reviewers") or []
            if isinstance(row, dict)}
    for slot in v5.REVIEWER_SLOTS:
        row = rows.get(slot) or {}
        if not str(row.get("reviewer") or "").strip() or not row.get("labels"):
            problems.append("reviewer %s has not recorded labels" % slot)
        elif row.get("basis") not in v5.CONFIRMATION_BASES:
            problems.append("reviewer %s is not an attested independent human review" % slot)
    names = {str((rows.get(slot) or {}).get("reviewer") or "").strip().lower()
             for slot in v5.REVIEWER_SLOTS}
    if len(names) < len(v5.REVIEWER_SLOTS):
        problems.append("the two reviewers must be different people")
    settled = {str(row.get("field")) for row in review.get("adjudications") or []}
    for row in review.get("disagreements") or []:
        if str(row.get("field")) not in settled:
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
    test["ground_truth"] = {
        "status": "FROZEN", "version": FREEZE_VERSION,
        "frozen_at": frozen_at or datetime.now(timezone.utc).isoformat(),
        "source": "TWO_INDEPENDENT_HUMAN_REVIEWERS",
        "reviewer_basis": list(v5.CONFIRMATION_BASES),
        "post_key": str(key),
        "reviewers": [row.get("reviewer") for row in review.get("reviewers") or []],
        "fields": sorted(confirmed),
        "adjudications": len(review.get("adjudications") or []),
        "grounding": {"checked": sorted(checks_for_grounding(confirmed)), "problems": []},
        "note": ("Confirmed by two independent human reviewers and frozen before any paid "
                 "evaluation. A model proposal is never a confirmation."),
    }
    return out


def checks_for_grounding(confirmed):
    """The fields a grounding check actually reads, named for the frozen record."""
    return {field for field in ("explicit_geographic_mentions", "kabupaten_kota",
                                "incident_vs_affected_geography", "dates",
                                "event_anchor_value", "geographic_roles",
                                "registry_derived_province") if confirmed.get(field) is not None}
