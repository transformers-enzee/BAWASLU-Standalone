"""C5 per-type potential-violation interpretation, validated against the R03 registry.

C4 asked four screening questions per violation type and kept one quote per shortlisted type,
so the pipeline could only *infer* from cue words whether that quote alleges conduct, reports an
official finding, discusses misconduct or teaches about it. C5 asks the model for the claim
itself - the type, the nature of the statement, the reported act and the people it concerns -
and this module decides whether the source supports it.

What the backend validates, and why each check exists:

* **Registry identity.** A proposed code must be one of the 24 named types or ``V99`` in the
  authoritative R03 registry. Anything else is rejected and recorded, never coerced to a
  neighbouring type. The registry's own status (``DRAFT_NOT_APPROVED``) travels with every
  proposal, so no reader can mistake a draft category for an approved legal test.
* **Exact supporting evidence.** The quote must be a verbatim slice of the post (the contract
  already refuses anything else) and it must actually carry the claim: the reported act has to
  be readable in the quote or in the answer's own wording of the act.
* **The reported act.** ``reported_act`` must say what was done. A vague statement such as
  "dugaan pelanggaran" with no act is not a category proposal: it stays NEEDS_CONTEXT with
  ``GENERIC_ALLEGATION_NO_ACT`` recorded, which is exactly the false positive this check
  exists to prevent.
* **Applicable actors.** A claim may name people only from the C5 actor block; the names are
  matched to the resolved identities there, and an unknown mention is dropped with a
  diagnostic rather than invented.
* **Whether several categories are independent.** Two proposals resting on the same excerpt and
  the same reported act are not independent support: the first stands and the later ones are
  marked ``INDEPENDENT: false`` with the duplicate named.
* **POSSIBLE, NEEDS_CONTEXT or NONE.** The nature of the statement decides it together with the
  support: an alleged act or an official finding with adequate support is POSSIBLE; a general
  discussion, an unclear claim, or an allegation the excerpt cannot carry is NEEDS_CONTEXT;
  training material and a hypothetical example are NONE, because a topic is not a reported act.

``C5_CLAIM_INTERPRETATION_20261229_2`` finalizes three R03 classification rules that version 1
left to a reviewer:

* **One accepted category per canonical code.** ``possible_types`` is built from an explicit
  deduplication pass, so a category appears once however many claims carry it. A later claim on
  an already-accepted code keeps its own row, excerpt and reported act as *supporting evidence*
  when it rests on different wording, and is recorded as a rejected duplicate
  (``C5_DUPLICATE_CLAIM_REJECTED``) when it repeats the accepted claim's excerpt and act. A
  merged claim is recorded as ``C5_DUPLICATE_CATEGORY_MERGED``. ``independent: false`` is
  therefore never counted as a second, independent violation.
* **V99 Others needs a stated taxonomy gap.** ``V99`` is accepted only when the claim carries a
  ``taxonomy_gap`` (contract version 3) that names the reported conduct *and* says why it falls
  outside the named types. A version-2 answer has nowhere to state one, so a V99 claim from it
  can never be accepted - the compatibility protection the versioned extension needs. V99 is
  also refused when it merely restates uncertainty, and when a named category already rests on
  the same excerpt and act.
* **A generic allegation stays NEEDS_CONTEXT.** The vague-allegation guard no longer depends on
  a phrase list: a statement whose content words are only allegation abstractions ("dugaan",
  "pelanggaran", "alleged violation") carries no conduct, so it fails with
  ``GENERIC_ALLEGATION_NO_ACT`` however it is worded. Conduct is detected structurally -
  Indonesian verb morphology (``meN-``, ``di-``, ``ber-``, ``ter-``) plus a small documented
  supplement - and the excerpt's own framing is checked: an illustrative example, a hypothesis
  or a training frame is not a reported act (``NONE``), commentary is not a report
  (``NEEDS_CONTEXT``), and a claim whose stated nature contradicts its frame is recorded as
  ``C5_CLAIM_NATURE_CONTRADICTED``. Nothing is upgraded by a frame; the checks only downgrade.

Restricted electoral classification: every R03 type is ``DRAFT_NOT_APPROVED``, so a category
proposal is a restricted classification. In ``EVALUATION`` mode - offline development and
evaluation, which is all this pipeline does - it is produced. In ``PRODUCTION`` mode it is
``NOT_ASSESSED_PENDING_AUTHORIZATION`` unless the caller supplies the classification
authorization record, and then nothing becomes a shortlist. No mode produces a legal finding:
``legal_status`` is NOT_ASSESSED, ``violation_established`` is false and ``confirmed_finding``
is false on every proposal.

``C5_CLAIM_INTERPRETATION_20261229_2``.
"""
import re

from .assessment_c5_contract_20261229 import (
    ALLEGATION, GENERAL_DISCUSSION, HYPOTHETICAL, OFFICIAL_FINDING, TRAINING_OR_EDUCATION,
    UNCLEAR,
)
from .assessment_context_c4_20261225 import WIRE_CONTRACT as C4_WIRE_CONTRACT
from .assessment_context_c4_20261225 import _has, _plain
from .assessment_unified_c4_20261229 import violation_labels
from .assessment_methodology_20261207 import VIOLATIONS

CLAIM_VERSION = "C5_CLAIM_INTERPRETATION_20261229_2"
CONTRACT = "BAWASLU_C5_CLAIM_INTERPRETATION_20261229_2"
# A block built by version 1 is still readable; it simply has no deduplication section.
SUPPORTED_VERSIONS = (CLAIM_VERSION, "C5_CLAIM_INTERPRETATION_20261229_1")
SUPPORTED_CONTRACTS = (CONTRACT, "BAWASLU_C5_CLAIM_INTERPRETATION_20261229_1")

POSSIBLE = "POSSIBLE"
NEEDS_CONTEXT = "NEEDS_CONTEXT"
NONE = "NONE"
PENDING_AUTHORIZATION = "NOT_ASSESSED_PENDING_AUTHORIZATION"
# A C4 answer carries no per-type claim, so its claim section was never asked for.
NOT_ASSESSED = "NOT_ASSESSED"
STATUSES = (POSSIBLE, NEEDS_CONTEXT, NONE, PENDING_AUTHORIZATION, NOT_ASSESSED)

EVALUATION = "EVALUATION"
PRODUCTION = "PRODUCTION"
MODES = (EVALUATION, PRODUCTION)

RESTRICTED_APPROVAL = "BAWASLU_AIA_RESTRICTED_ELECTORAL_CLASSIFICATION_AUTHORIZATION"
AUTHORIZATION_KEYS = ("matter_id", "approved_by")

CATCH_ALL = "V99"

# A conduct word in the reported act is what separates "what was done" from "there was a
# violation". The list is a *supplement*: the structural tests below (Indonesian verb
# morphology, the abstraction-only test, the frame tests) are what the guard rests on, so an
# unfamiliar verb is still read as conduct when it is inflected like one.
ACT_CUES = ("membagi", "membagikan", "memberikan", "memberi", "menerima", "melakukan",
            "menjanjikan", "mengarahkan", "meminta", "memaksa", "mengancam", "membayar",
            "menyerahkan", "menggunakan", "memanfaatkan", "memobilisasi", "mengumpulkan",
            "menyebarkan", "membuat", "mengunggah", "memasang", "merusak", "menghalangi",
            "menetapkan", "memutuskan", "menyatakan", "melanggar", "mendistribusikan",
            "membawa", "memakai", "mencoblos", "memalsukan", "mengubah", "menghapus",
            "menolak", "mendatangi", "menyuruh", "melarang",
            "distributed", "gave", "received", "promised", "threatened", "paid", "bribed",
            "intimidated", "spread", "published", "removed", "blocked", "ruled", "decided")

# The bare-allegation forms the pipeline must not turn into a category on their own. Kept for
# the recorded check and for readers of the block; the decision is made by the structural tests.
GENERIC_FORMS = ("dugaan pelanggaran", "dugaan", "alleged violation", "suspected violation",
                 "diduga melanggar", "dugaan tindak pidana", "suspected electoral violation")

# Function words only. They are here so the content-word test can ignore them, not to name
# conduct.
STOPWORDS = frozenset((
    "yang", "di", "ke", "dari", "untuk", "pada", "dengan", "dan", "atau", "ini", "itu",
    "tersebut", "para", "oleh", "sebagai", "dalam", "akan", "juga", "telah", "sudah", "adalah",
    "saat", "ketika", "bagi", "kepada", "tentang", "secara", "agar", "karena", "sehingga",
    "masih", "bisa", "dapat", "tidak", "bukan", "belum", "ada", "hal", "mereka", "kami", "kita",
    "dia", "ia", "saya", "anda", "nya", "pun", "lagi", "hanya", "saja", "lebih", "paling",
    "sangat", "banyak", "beberapa", "semua", "setiap", "warga", "orang", "pihak", "lain",
    "the", "a", "an", "of", "to", "in", "on", "for", "with", "and", "or", "that", "this",
    "these", "those", "by", "as", "was", "were", "is", "are", "has", "have", "had", "at",
    "from", "about", "over", "into", "his", "her", "their", "its", "it", "he", "she", "they",
    "we", "you", "i", "be", "been", "being", "not", "no", "but", "if", "then", "than", "there",
    "here", "who", "whom", "which", "when", "where", "how", "some", "any", "all", "more",
    "most", "such", "also", "very", "just", "only", "per",
))

# Names of allegations and offences, not of conduct. A statement made only of these says that
# something was wrong without saying what was done.
ALLEGATION_ABSTRACTIONS = frozenset((
    "dugaan", "tuduhan", "tuduh", "menuduh", "menuding", "diduga", "dituduh", "dituding",
    "terduga", "pelanggaran", "melanggar", "kecurangan", "penyimpangan", "kejahatan", "pidana",
    "kriminal", "penipuan", "suap", "pelanggaran", "allegation", "allegations", "allege",
    "alleged", "suspected", "suspicion", "suspicions", "violation", "violations", "fraud",
    "misconduct", "offence", "offense", "crime", "criminal", "wrongdoing", "irregularity",
    "irregularities", "maladministration", "corruption",
))

# Indonesian verb morphology. A token carrying one of these prefixes (and not being a known
# function word) is inflected like a verb, which is what "what was done" looks like in the
# language the corpus is mostly written in.
VERB_PREFIXES = ("memper", "meng", "meny", "menge", "mem", "men", "me", "diper", "di", "ber",
                 "ter")
# Reporting verbs. "Warga menyebut dugaan pelanggaran" is inflected like a verb, but it says
# that someone spoke, not what was done, so it is not a conduct signal when the excerpt is read.
SPEECH_VERBS = frozenset((
    "menyebut", "menyebutkan", "menyatakan", "mengatakan", "menulis", "melaporkan",
    "mengabarkan", "menuturkan", "mengungkapkan", "menjelaskan", "menambahkan", "mengklaim",
    "membenarkan", "membantah", "menjawab", "said", "says", "stated", "states", "reported",
    "reports", "wrote", "writes", "claimed", "claims", "added", "explained", "told", "asked",
    "noted", "according",
))
# Words that carry those prefixes without being verbs.
NON_VERB_PREFIXED = frozenset((
    "dalam", "dengan", "demikian", "dinding", "diri", "dunia", "menurut", "mengenai",
    "terhadap", "tertentu", "terlalu", "berbagai", "beberapa", "tersebut", "terus", "tetapi",
    "berita", "bentuk", "bersama", "melalui", "dimana", "manakala", "termasuk", "terdapat",
    "terkait", "terakhir", "terbaru", "terbuka", "tertinggi", "terdekat", "tersangka",
    "terlapor", "merupakan", "memang", "terjadi",
))
# English irregular verbs a suffix test cannot see; a supplement, not the basis of the guard.
ENGLISH_IRREGULAR = frozenset(("gave", "gave", "took", "paid", "spread", "brought", "held",
                               "kept", "sent", "told", "sold", "bought", "withheld", "undertook"))

# What the excerpt is doing, read from the excerpt itself. A frame only ever downgrades.
FRAME_MARKERS = {
    "ILLUSTRATIVE_EXAMPLE": ("misalnya", "misalkan", "contoh", "contohnya", "sebagai contoh",
                             "contoh kasus", "ilustrasi", "for example", "for instance",
                             "as an example", "illustration"),
    "HYPOTHETICAL": ("seandainya", "andaikan", "andaikanlah", "andai", "seumpama",
                     "seumpamanya", "hypothetically", "suppose", "supposing", "would have",
                     "if i were"),
    "CONDITIONAL": ("jika", "apabila", "bila", "kalau", "unless"),
    "TRAINING": ("sosialisasi", "edukasi", "bimtek", "bimbingan teknis", "pelatihan", "materi",
                 "narasumber", "pemateri", "webinar", "workshop", "training", "tutorial",
                 "panduan", "modul"),
    "COMMENTARY": ("menurut saya", "seharusnya", "sebaiknya", "semestinya", "opini",
                   "pendapat saya", "in my view", "i think", "arguably", "commentary"),
    "QUOTED_SPEECH": ("kata", "ujar", "tutur", "ungkap", "menurut", "demikian", "said",
                      "according to"),
}

# A V99 taxonomy gap must say the conduct falls outside the named types; these are the ways a
# post or an answer says it. Kept short because the gap's own conduct is read structurally.
OUTSIDE_CUES = ("di luar", "tidak termasuk", "belum tercakup", "tidak tercakup", "belum diatur",
                "tidak diatur", "bukan salah satu", "tidak masuk", "belum masuk",
                "outside", "not covered", "does not fit", "no named type", "none of the")
UNCERTAINTY_CUES = ("tidak yakin", "tidak jelas", "kurang jelas", "belum jelas", "belum pasti",
                    "tidak pasti", "ragu", "mungkin", "bisa jadi", "entah", "uncertain",
                    "not sure", "unclear", "possibly", "perhaps", "maybe", "unsure")
# A conditional clause with one of these is a report with a condition attached; without one it
# states a rule ("if a candidate hands out money, that is a violation"), not what was done.
ALLEGATION_CUES = ("diduga", "dituduh", "dituding", "menuduh", "menuding", "terduga",
                   "dilaporkan", "alleged", "allegedly", "suspected", "reported that")


def validate_authorization(authorization):
    """Accept only an explicit, complete classification authorization; never invent one."""
    if authorization is None:
        return None
    if not isinstance(authorization, dict):
        raise ValueError("classification authorization must be an object")
    missing = [key for key in AUTHORIZATION_KEYS
               if not isinstance(authorization.get(key), str)
               or not authorization[key].strip()]
    if missing:
        raise ValueError("classification authorization is missing %s" % ", ".join(missing))
    return {key: authorization[key] for key in AUTHORIZATION_KEYS}


def _content_tokens(text):
    """The content words of a text: no function words, no bare numbers."""
    return [word for word in _plain(text).split()
            if word not in STOPWORDS and not word.isdigit() and len(word) > 1]


def _conduct_token(word, exclude_speech=False):
    """Whether one word is inflected like a conduct verb, structurally where possible."""
    if exclude_speech and word in SPEECH_VERBS:
        return False
    if word in ACT_CUES or word in ENGLISH_IRREGULAR:
        return True
    if word in ALLEGATION_ABSTRACTIONS or word in NON_VERB_PREFIXED or word in STOPWORDS:
        return False
    if len(word) >= 12 and word.endswith("nya"):
        return False
    for prefix in VERB_PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            return True
    if len(word) >= 5 and word.endswith("ed") and not word.endswith("eed"):
        return True
    return False


def _conduct_signal(text, exclude_speech=False):
    """The first content word inflected like a conduct verb, or "" when there is none."""
    for word in _content_tokens(text):
        if _conduct_token(word, exclude_speech):
            return word
    return ""


def _abstraction_only(text):
    """True when the content words name an allegation and nothing that was done."""
    tokens = _content_tokens(text)
    return bool(tokens) and all(word in ALLEGATION_ABSTRACTIONS for word in tokens)


def _frame(quote):
    """What the excerpt itself is doing: an example, a hypothesis, training, commentary, speech."""
    found = {}
    for name, cues in FRAME_MARKERS.items():
        cue = _has(quote, cues)
        if cue:
            found[name] = cue
    if '"' in (quote or "") or "\u201c" in (quote or ""):
        found.setdefault("QUOTED_SPEECH", '"')
    return found


def _support(claim):
    """What the excerpt and the reported act actually support, check by check."""
    quote = claim["quote"]
    act = claim["reported_act"]
    plain_quote = _plain(quote)
    plain_act = _plain(act)
    act_in_quote = bool(plain_act) and plain_act in plain_quote
    # The act is read as written; the excerpt is read without its reporting verbs, because
    # "warga menyebut ..." says that someone spoke, not what was done.
    conduct = _conduct_signal(act) or _conduct_signal(quote, exclude_speech=True)
    abstraction = any(word in ALLEGATION_ABSTRACTIONS for word in _content_tokens(quote)) \
        or any(word in ALLEGATION_ABSTRACTIONS for word in _content_tokens(act))
    # The guard the milestone asks for: a bare "dugaan pelanggaran" is not a category, and the
    # decision does not depend on the phrase appearing in GENERIC_FORMS. A statement that names
    # an allegation and no conduct is generic however it is worded.
    generic = abstraction and not conduct
    vague_act = len(plain_act.split()) < 3
    thin_excerpt = len(plain_quote.split()) < 5
    abstraction_act = _abstraction_only(act)
    checks = {
        "excerpt_verbatim": True,
        "act_readable_in_excerpt": act_in_quote,
        "act_names_conduct": bool(conduct),
        "conduct_signal": conduct,
        "act_has_detail": not vague_act,
        "excerpt_has_substance": not thin_excerpt,
        "act_is_allegation_abstraction": abstraction_act,
        "generic_allegation": generic,
    }
    failures = []
    if generic:
        failures.append("GENERIC_ALLEGATION_NO_ACT")
    if vague_act:
        failures.append("REPORTED_ACT_TOO_GENERIC")
    if thin_excerpt:
        failures.append("EXCERPT_TOO_GENERIC")
    if abstraction_act and "GENERIC_ALLEGATION_NO_ACT" not in failures:
        failures.append("ACT_IS_ALLEGATION_ABSTRACTION")
    return {"checks": checks, "failures": failures, "adequate": not failures}


def _status(nature, support, frame, quote):
    """The type's status from the nature of the statement, its frame and its support."""
    if nature in (TRAINING_OR_EDUCATION, HYPOTHETICAL):
        return NONE, ("the type appears as %s, not as a reported act"
                      % nature.lower().replace("_", " "))
    if "ILLUSTRATIVE_EXAMPLE" in frame or "HYPOTHETICAL" in frame:
        return NONE, ("the excerpt frames the type as an example or a hypothesis, not as a "
                      "reported act")
    if "TRAINING" in frame and not support["checks"]["act_names_conduct"]:
        return NONE, "the excerpt is training or education material, not a reported act"
    if "CONDITIONAL" in frame and not _has(quote, ALLEGATION_CUES):
        return NEEDS_CONTEXT, ("the excerpt states a condition or a rule, not a report of what "
                               "was done")
    if nature == GENERAL_DISCUSSION:
        return NEEDS_CONTEXT, "misconduct is discussed without a reported act"
    if nature == UNCLEAR:
        return NEEDS_CONTEXT, "the claim cannot be characterised from the post"
    if "COMMENTARY" in frame and nature != OFFICIAL_FINDING:
        return NEEDS_CONTEXT, "the excerpt is commentary, not a report of what was done"
    if support["adequate"]:
        if nature == OFFICIAL_FINDING:
            return POSSIBLE, ("the post reports an institutional finding; the pipeline does "
                              "not verify it")
        return POSSIBLE, "the excerpt carries an alleged act the post reports"
    return NEEDS_CONTEXT, ("the type is named but the excerpt does not carry a specific act: %s"
                           % ", ".join(support["failures"]))


def _taxonomy_gap(claim):
    """Whether a V99 claim states a usable taxonomy gap, and what is missing when it does not."""
    gap = claim.get("taxonomy_gap") or ""
    plain = _plain(gap)
    result = {"stated": bool(plain), "text": gap, "adequate": False, "failure": None,
              "conduct_signal": "", "outside_stated": False}
    if not plain:
        result["failure"] = "V99_TAXONOMY_GAP_MISSING"
        return result
    result["conduct_signal"] = _conduct_signal(gap)
    result["outside_stated"] = bool(_has(gap, OUTSIDE_CUES))
    if len(_content_tokens(gap)) < 4:
        result["failure"] = "V99_TAXONOMY_GAP_INSUFFICIENT"
    elif _has(gap, UNCERTAINTY_CUES) and not result["conduct_signal"]:
        result["failure"] = "V99_USED_AS_UNCERTAINTY"
    elif not result["conduct_signal"]:
        result["failure"] = "V99_TAXONOMY_GAP_NAMES_NO_CONDUCT"
    elif not result["outside_stated"]:
        result["failure"] = "V99_TAXONOMY_GAP_NOT_EXPLAINED"
    result["adequate"] = result["failure"] is None
    return result


def _actor_refs(names, actors):
    """Match claimed mentions to the resolved actor block; drop an unknown name explicitly."""
    by_mention = {row["mention"]: row for row in actors}
    found, dropped = [], []
    for name in names or ():
        row = by_mention.get(name)
        if row is None:
            dropped.append(name)
            continue
        found.append({"mention": row["mention"], "canonical_name": row["canonical_name"],
                      "candidate_id": row["candidate_id"],
                      "identity_status": row["identity_status"],
                      "primary_role": row["primary_role"]})
    return found, dropped


def _shadowed_v99(proposals, diagnostics, rejections):
    """Refuse a V99 whose excerpt and act a named category already carries.

    Deterministic and narrow: it compares the same excerpt/act key the independence check uses,
    so it catches a catch-all standing in for a named type on the same words and claims nothing
    about conduct it cannot see.
    """
    named = {(_plain(row["quote"]), _plain(row["reported_act"])): row["code"]
             for row in proposals
             if row["code"] != CATCH_ALL and row["status"] == POSSIBLE}
    for row in proposals:
        if row["code"] != CATCH_ALL or row["status"] != POSSIBLE:
            continue
        code = named.get((_plain(row["quote"]), _plain(row["reported_act"])))
        if code is None:
            continue
        row["status"] = NEEDS_CONTEXT
        row["reason"] = ("a named R03 category (%s) already carries this excerpt and act, so "
                         "V99 is not used as a catch-all for it" % code)
        row["uncertainty"] = [row["reason"]]
        row["support"]["failures"].append("V99_DUPLICATES_NAMED_CATEGORY")
        row["support"]["adequate"] = False
        rejections.append({"code": CATCH_ALL, "reason": "V99_DUPLICATES_NAMED_CATEGORY"})
        diagnostics.append({"code": "V99_DUPLICATES_NAMED_CATEGORY", "path": "type_claims.V99",
                            "detail": "the conduct is already carried by %s" % code,
                            "value": CATCH_ALL})


def _finalise(proposals, diagnostics):
    """One accepted category per canonical code, with every supported claim kept as evidence."""
    accepted, order, support = {}, [], {}
    merged = rejected = 0
    duplicate_codes = set()
    for row in proposals:
        row["accepted"] = False
        if row["status"] != POSSIBLE:
            continue
        code = row["code"]
        evidence = {"quote": row["quote"], "reported_act": row["reported_act"],
                    "claim_nature": row["claim_nature"], "independent": row["independent"]}
        if code not in accepted:
            row["accepted"] = True
            accepted[code] = row
            order.append(code)
            support[code] = {"claims": 1, "independent_claims": int(row["independent"]),
                             "evidence": [evidence], "claim_natures": [row["claim_nature"]]}
            continue
        row["deduplicated_into"] = code
        duplicate_codes.add(code)
        support[code]["claims"] += 1
        support[code]["independent_claims"] += int(row["independent"])
        support[code]["evidence"].append(evidence)
        support[code]["claim_natures"].append(row["claim_nature"])
        if row["independent"]:
            merged += 1
            diagnostics.append({"code": "C5_DUPLICATE_CATEGORY_MERGED",
                                "path": "type_claims.%s" % code,
                                "detail": "a second claim on %s rests on different wording; its "
                                          "evidence is kept and the category is accepted once"
                                          % code, "value": code})
        else:
            rejected += 1
            diagnostics.append({"code": "C5_DUPLICATE_CLAIM_REJECTED",
                                "path": "type_claims.%s" % code,
                                "detail": "the claim repeats the accepted %s excerpt and act and "
                                          "is not counted again" % code, "value": code})
    return {
        "accepted": accepted,
        "order": order,
        "support": support,
        "deduplication": {
            "duplicate_codes": sorted(duplicate_codes),
            "merged_claims": merged,
            "rejected_claims": rejected,
            "rule": ("a canonical code is accepted once; a later claim on it keeps its excerpt "
                     "as supporting evidence or is rejected as a duplicate, and is never counted "
                     "as a second independent violation"),
        },
    }


def claim_block(source, claims, actors_block, *, relevance_label=None, classification_mode=None,
                classification_authorization=None, c4_possible=(), diagnostics=None):
    """Interpret the C5 type claims into a validated, versioned claim block.

    ``claims`` is the validated C5 claim list, ``actors_block`` the resolved actor block (so a
    claim's people are the resolved identities, not fresh strings), ``c4_possible`` the types
    the frozen screening already shortlisted so the two reads can be compared. Nothing here
    makes a provider call, writes a record or changes a C4 field.
    """
    diagnostics = diagnostics if diagnostics is not None else []
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bounded original text required")
    mode = (classification_mode or EVALUATION).upper()
    if mode not in MODES:
        raise ValueError("Unknown classification mode: %r" % (classification_mode,))
    authorization = validate_authorization(classification_authorization)
    applied = mode == EVALUATION or authorization is not None
    labels = violation_labels()
    actors = (actors_block or {}).get("actors") or []

    proposals, rejected, v99_rejections = [], [], []
    seen = {}
    for claim in claims:
        code = claim["code"]
        if code not in VIOLATIONS:
            rejected.append({"code": code, "reason": "NOT_A_REGISTRY_IDENTITY"})
            diagnostics.append({"code": "C5_TYPE_NOT_IN_REGISTRY", "path": "type_claims",
                                "detail": "proposed code %r is not in R03 and was rejected"
                                          % (code,), "value": code})
            continue
        if claim["quote"] not in source:
            rejected.append({"code": code, "reason": "EXCERPT_NOT_IN_SOURCE"})
            diagnostics.append({"code": "C5_CLAIM_EXCERPT_REJECTED", "path": "type_claims",
                                "detail": "the claim excerpt is not a source slice",
                                "value": code})
            continue
        support = _support(claim)
        frame = _frame(claim["quote"])
        status, reason = _status(claim["claim_nature"], support, frame, claim["quote"])
        if (status == NONE and claim["claim_nature"] in (ALLEGATION, OFFICIAL_FINDING)
                and ("ILLUSTRATIVE_EXAMPLE" in frame or "HYPOTHETICAL" in frame
                     or "TRAINING" in frame)):
            diagnostics.append({"code": "C5_CLAIM_NATURE_CONTRADICTED",
                                "path": "type_claims.%s" % code,
                                "detail": "the answer called it %s but the excerpt is framed as "
                                          "%s" % (claim["claim_nature"],
                                                  ", ".join(sorted(set(frame) &
                                                                   {"ILLUSTRATIVE_EXAMPLE",
                                                                    "HYPOTHETICAL",
                                                                    "TRAINING"}))),
                                "value": code})
        named, dropped = _actor_refs(claim["actors"], actors)
        if dropped:
            diagnostics.append({"code": "C5_CLAIM_ACTOR_UNKNOWN", "path": "type_claims.%s"
                                % code, "detail": "mention(s) not in the actor block: %s"
                                % ", ".join(dropped)})
        gap = _taxonomy_gap(claim) if code == CATCH_ALL else None
        if gap is not None and status == POSSIBLE and not gap["adequate"]:
            status = NEEDS_CONTEXT
            reason = ("V99 Others needs a stated taxonomy gap: %s" % gap["failure"])
            support["failures"].append(gap["failure"])
            v99_rejections.append({"code": CATCH_ALL, "reason": gap["failure"]})
            diagnostics.append({"code": gap["failure"], "path": "type_claims.V99",
                                "detail": "the V99 proposal does not state a usable taxonomy "
                                          "gap and was not accepted", "value": CATCH_ALL})
        key = (_plain(claim["quote"]), _plain(claim["reported_act"]))
        independent = key not in seen
        row = {
            "code": code,
            "label": labels[code]["name_en"],
            "definition": labels[code]["definition"],
            "exclusion": labels[code]["exclusion"],
            "registry_status": labels[code]["status"],
            "registry_version": labels[code].get("registry_version"),
            "r03_registry_version": labels[code].get("r03_registry_version"),
            "evidence_requirements": list(labels[code].get("evidence_requirements") or ()),
            "claim_nature": claim["claim_nature"],
            "status": status,
            "reason": reason,
            "quote": claim["quote"],
            "reported_act": claim["reported_act"],
            "actors": named,
            "event_ref": claim["event_ref"],
            "support": support,
            "frame": frame,
            "taxonomy_gap": gap,
            "independent": independent,
            "duplicate_of": seen.get(key),
            "accepted": False,
            "uncertainty": ([] if status == POSSIBLE else [reason]),
            "confirmed_finding": False,
            "legal_status": "NOT_ASSESSED",
        }
        if not independent:
            diagnostics.append({"code": "C5_CLAIM_NOT_INDEPENDENT",
                                "path": "type_claims.%s" % code,
                                "detail": "the same excerpt and reported act support %s"
                                          % seen[key], "value": code})
        else:
            seen[key] = code
        if not applied:
            row["provisional_status"] = status
            row["status"] = PENDING_AUTHORIZATION
            row["reason"] = ("restricted electoral classification is disabled in %s without "
                             "the classification authorization" % mode)
        proposals.append(row)

    if applied:
        _shadowed_v99(proposals, diagnostics, v99_rejections)
    finalised = _finalise(proposals, diagnostics)
    possible = sorted(finalised["order"])
    needs = sorted({row["code"] for row in proposals if row["status"] == NEEDS_CONTEXT})
    none = sorted({row["code"] for row in proposals if row["status"] == NONE})
    if possible:
        status = POSSIBLE
    elif needs:
        status = NEEDS_CONTEXT
    elif none:
        status = NONE
    elif not applied:
        status = PENDING_AUTHORIZATION
    else:
        status = NONE
    scope_conflict = relevance_label == "IRRELEVANT" and bool(possible)
    counts = {state: sum(1 for row in proposals if row["status"] == state)
              for state in STATUSES}
    accepted_types = []
    for code in finalised["order"]:
        row = finalised["accepted"][code]
        accepted_types.append({
            "code": code,
            "label": row["label"],
            "registry_status": row["registry_status"],
            "registry_version": row["registry_version"],
            "r03_registry_version": row["r03_registry_version"],
            "evidence_requirements": list(row["evidence_requirements"]),
            "claims": finalised["support"][code]["claims"],
            "independent_claims": finalised["support"][code]["independent_claims"],
            "claim_natures": finalised["support"][code]["claim_natures"],
            "evidence": finalised["support"][code]["evidence"],
        })
    return {
        "contract": CONTRACT,
        "version": CLAIM_VERSION,
        "status": status,
        "possible_types": possible,
        "accepted_types": accepted_types,
        "category_support": finalised["support"],
        "deduplication": finalised["deduplication"],
        "needs_context_types": needs,
        "none_types": none,
        "proposals": proposals,
        "rejected": rejected,
        "v99": {
            "proposed": sum(1 for row in proposals if row["code"] == CATCH_ALL),
            "accepted": CATCH_ALL in possible,
            "rejections": v99_rejections,
            "rule": ("V99 Others is accepted only with a stated taxonomy gap naming the "
                     "conduct and why it falls outside the named types"),
        },
        "counts": counts,
        "independent_categories": [code for code in finalised["order"]
                                   if finalised["support"][code]["independent_claims"]],
        "natures": {nature: sum(1 for row in proposals if row["claim_nature"] == nature)
                    for nature in (ALLEGATION, OFFICIAL_FINDING, GENERAL_DISCUSSION,
                                   TRAINING_OR_EDUCATION, HYPOTHETICAL, UNCLEAR)},
        "scope_conflict": scope_conflict,
        "agreement_with_c4": _agreement(sorted(set(c4_possible or ())), possible),
        "restricted_classification": {
            "mode": mode,
            "authorization_required": RESTRICTED_APPROVAL,
            "authorization_established": authorization is not None,
            "applied": applied,
            "registry_status": labels["V01"]["status"],
            "note": ("every R03 type is DRAFT_NOT_APPROVED; a proposal is a screening aid, "
                     "never a legal classification"),
        },
        "taxonomy": {"named_types": len(VIOLATIONS) - 1, "catch_all": CATCH_ALL},
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "autonomous_enforcement": False,
    }


def _agreement(c4_possible, c5_possible):
    """Whether the two reads of the same post shortlist the same types."""
    only_c4 = sorted(set(c4_possible) - set(c5_possible))
    only_c5 = sorted(set(c5_possible) - set(c4_possible))
    if not only_c4 and not only_c5:
        verdict = "FULL" if c4_possible else "NONE_PROPOSED"
    elif set(c4_possible) & set(c5_possible):
        verdict = "PARTIAL"
    else:
        verdict = "DISAGREEMENT"
    return {"c4_possible": list(c4_possible), "c5_possible": list(c5_possible),
            "only_c4": only_c4, "only_c5": only_c5, "verdict": verdict,
            "rule": "a disagreement is recorded, never reconciled by deleting either read"}


def screening_view(claims, c4_screening):
    """The merged screening view the review and Phase 2 planners read.

    It keeps the C4 fold's own shape - status, possible types, needs-context types and a
    per-type row with its evidence - so the existing HR01-HR03 and P201-P204 logic works
    unchanged on a C5 record. A type the C5 claims shortlisted but C4 did not is added with its
    own excerpt and claim status; nothing from C4 is removed. The C5 side is already
    deduplicated by canonical code, so P203 plans from one row per category.
    """
    merged = {key: (value if key != "types" else dict(value))
              for key, value in (c4_screening or {}).items()}
    types = merged.setdefault("types", {})
    possible = sorted(set(merged.get("possible_types") or []) | set(claims["possible_types"]))
    needs = sorted(set(merged.get("needs_context_types") or [])
                   | set(claims.get("needs_context_types") or []))
    for row in claims["proposals"]:
        if row["status"] not in (POSSIBLE, NEEDS_CONTEXT):
            continue
        current = types.get(row["code"]) or {}
        if not current.get("evidence"):
            types[row["code"]] = dict(
                current, status=row["status"], label=row["label"],
                definition=row["definition"], exclusion=row["exclusion"],
                evidence=row["quote"], claim_status=_claim_status(row["claim_nature"]),
                source="C5_CLAIM_BLOCK",
                uncertainty=([] if row["status"] == POSSIBLE else [row["reason"]]))
    if possible:
        status = POSSIBLE
    elif needs:
        status = NEEDS_CONTEXT
    else:
        status = merged.get("status") or NONE
    merged.update(status=status, possible_types=possible, needs_context_types=needs,
                  merged_from=["C4_SCREENING_FOLD", "C5_CLAIM_BLOCK"])
    return merged


def _claim_status(nature):
    return {ALLEGATION: "REPORTED_ALLEGATION", OFFICIAL_FINDING: "REPORTED_FINDING",
            GENERAL_DISCUSSION: "REPORTED_EVENT", TRAINING_OR_EDUCATION: "UNSPECIFIED",
            HYPOTHETICAL: "UNSPECIFIED", UNCLEAR: "UNSPECIFIED"}[nature]


def unassessed_block(reason):
    """The claim section of a record built from a C4 answer: not asked, not empty."""
    return {
        "contract": CONTRACT, "version": CLAIM_VERSION, "status": NOT_ASSESSED,
        "status_basis": reason or ("a %s answer carries no per-type claim, so no category was "
                                   "asked for" % C4_WIRE_CONTRACT),
        "possible_types": [], "accepted_types": [], "category_support": {},
        "deduplication": {"duplicate_codes": [], "merged_claims": 0, "rejected_claims": 0,
                          "rule": "no claim was interpreted"},
        "needs_context_types": [], "none_types": [], "proposals": [],
        "rejected": [],
        "v99": {"proposed": 0, "accepted": False, "rejections": [],
                "rule": "no claim was interpreted"},
        "counts": {state: 0 for state in STATUSES},
        "independent_categories": [],
        "natures": {nature: 0 for nature in (ALLEGATION, OFFICIAL_FINDING, GENERAL_DISCUSSION,
                                             TRAINING_OR_EDUCATION, HYPOTHETICAL, UNCLEAR)},
        "scope_conflict": False,
        "agreement_with_c4": {"c4_possible": [], "c5_possible": [], "only_c4": [],
                              "only_c5": [], "verdict": "NOT_ASSESSED",
                              "rule": "a C4 answer was not asked for a per-type claim"},
        "restricted_classification": {"mode": None, "applied": False,
                                      "authorization_established": False,
                                      "registry_status": "DRAFT_NOT_APPROVED",
                                      "note": "no classification was produced"},
        "taxonomy": {"named_types": len(VIOLATIONS) - 1, "catch_all": CATCH_ALL},
        "legal_status": "NOT_ASSESSED", "violation_established": False,
        "autonomous_enforcement": False,
    }


def validate_claim_block(block):
    """Reject a claim block that overstates its evidence or its authority."""
    if block.get("contract") not in SUPPORTED_CONTRACTS:
        raise ValueError("Wrong C5 claim contract")
    if block.get("version") not in SUPPORTED_VERSIONS:
        raise ValueError("Wrong C5 claim version")
    if block.get("status") not in STATUSES:
        raise ValueError("Invalid claim status")
    if block.get("status") == NOT_ASSESSED:
        if block.get("proposals"):
            raise ValueError("A NOT_ASSESSED claim block cannot carry proposals")
        return True
    if block.get("violation_established") or block.get("autonomous_enforcement"):
        raise ValueError("A claim block never establishes a violation")
    for row in block.get("proposals") or []:
        if row["code"] not in VIOLATIONS:
            raise ValueError("A proposal must be a registry identity")
        if row["status"] not in STATUSES:
            raise ValueError("Invalid proposal status at %s" % row["code"])
        if row["status"] == POSSIBLE and not row.get("quote"):
            raise ValueError("A possible type needs its excerpt: %s" % row["code"])
        if row.get("confirmed_finding"):
            raise ValueError("A proposal is never a confirmed finding")
        if not row.get("support", {}).get("checks"):
            raise ValueError("A proposal must record its support checks: %s" % row["code"])
    for code in block.get("possible_types") or []:
        row = next((item for item in block["proposals"] if item["code"] == code), None)
        if row is None or row["status"] != POSSIBLE:
            raise ValueError("possible_types must be the POSSIBLE proposals")
    if block.get("version") == CLAIM_VERSION:
        accepted = block.get("accepted_types")
        if not isinstance(accepted, list):
            raise ValueError("A version-2 claim block states its accepted categories")
        codes = [row["code"] for row in accepted]
        if len(codes) != len(set(codes)):
            raise ValueError("An accepted category may appear only once")
        if sorted(codes) != sorted(block.get("possible_types") or []):
            raise ValueError("accepted_types must be exactly the accepted possible_types")
        for row in accepted:
            if row["code"] not in VIOLATIONS:
                raise ValueError("An accepted category must be a registry identity")
            if row["code"] == CATCH_ALL and not (block["v99"] or {}).get("accepted"):
                raise ValueError("V99 cannot be accepted without its taxonomy gap")
        for row in block["proposals"]:
            if row.get("accepted") and row["status"] != POSSIBLE:
                raise ValueError("Only a POSSIBLE proposal can be the accepted one")
    return True


__all__ = ["CLAIM_VERSION", "CONTRACT", "SUPPORTED_VERSIONS", "SUPPORTED_CONTRACTS",
           "POSSIBLE", "NEEDS_CONTEXT", "NONE", "PENDING_AUTHORIZATION", "NOT_ASSESSED",
           "STATUSES", "EVALUATION", "PRODUCTION", "MODES", "RESTRICTED_APPROVAL", "CATCH_ALL",
           "ACT_CUES", "GENERIC_FORMS", "FRAME_MARKERS", "validate_authorization", "claim_block",
           "screening_view", "unassessed_block", "validate_claim_block"]
