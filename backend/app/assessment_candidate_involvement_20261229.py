"""C4 candidate identification and involvement, derived from validated evidence. Offline only.

The C4 wire contract has no actor block: ``assessment_layer1_c4_20261225.normalise`` has
always written ``candidates: []``, and C3 reserved ``ACTOR_INVOLVEMENT`` "for the C4 actor
block ... deliberately absent from the C3 wire schema until candidate extraction is built"
(``assessment_context_c3_20261225.py``). This module builds that block without touching the
prompt, the wire schema or the cache identity, so every stored C4 answer - including the frozen
benchmarks - stays valid and no provider answer is reused under a new identity.

Two halves, both deterministic:

* **Identity** comes from the existing officer-approved registry through
  ``CandidateResolver``: canonical name, approved aliases and nicknames, verified contest
  ballot numbers, and registered accounts. It never creates or merges an identity, and an
  unresolved mention stays ``AMBIGUOUS``, ``INFERRED``, ``UNIDENTIFIED`` or ``NO_CANDIDATE``
  rather than being guessed.
* **Involvement** is read off the answer's own validated evidence - a reported activity row,
  the event anchor, the screening quote that made a type possible - plus the clause the
  candidate is named in. A name near an allegation is not enough: the allegation cue and the
  name must share a clause, and the clause must itself carry the assessment's evidence or a
  conduct word.

The result is a screening aid, never a finding. ``roles_are_model_asserted`` is false because
no model wrote them, ``involvement_legally_verified`` is false, and no role changes a
screening state, a relevance label or a candidate identity.

``C4_CANDIDATE_INVOLVEMENT_20261229_2`` adds the provenance a reviewer needs to audit one
match without re-running anything: each candidate carries the exact observed mention, the
matching method the resolver used (``REGISTRY_ALIAS``, ``VERIFIED_CONTEST_BALLOT``,
``NORMALIZED_ALIAS_CONTEXT_REQUIRED``, ``FUZZY_PROPOSAL_ONLY``, ``INSUFFICIENT_CONTEXT``,
``NO_REGISTRY_MATCH``, ``REGISTERED_ACCOUNT_EVIDENCE_LINK``), the source of that reference and
its quote, plus the block-level registry snapshot size and the reason for the status it
reached. An empty candidate block is therefore explained instead of silent.

Known limit: a person who is not in the registry and is not referred to indirectly is not
extracted at all. Deterministic matching can only find registered names, approved aliases and
verified ballot references; free-form person extraction needs the model actor block that the
current prompt does not request. That gap is recorded on every block as
``unregistered_person_extraction: NOT_IMPLEMENTED``, and a block built without a registry
snapshot records ``registry_row_count: 0`` with its own status basis.
"""
import json
import re

from .candidate_identity_v13 import CandidateResolver, normalize_name
from .assessment_context_c4_20261225 import CLAUSE_BREAKS, _plain
from .c4_screening_derivation_20261228 import POSSIBLE, derive

INVOLVEMENT_VERSION = "C4_CANDIDATE_INVOLVEMENT_20261229_2"
CONTRACT = "BAWASLU_CANDIDATE_INVOLVEMENT_C4_20261229_2"
PROVENANCE = "OFFICER_APPROVED_REGISTRY_SNAPSHOT"

# The registry's own role names are reused wherever they already exist, so a consumer reads
# one vocabulary. AFFECTED_INDIVIDUAL and SUBJECT_OF_DISCUSSION are added because the framework
# asks for an affected person and for a candidate who is merely discussed.
MENTIONED = "MENTIONED"
SUBJECT_OF_DISCUSSION = "SUBJECT_OF_DISCUSSION"
ACTIVITY_PARTICIPANT = "ACTIVITY_PARTICIPANT"
AFFECTED_INDIVIDUAL = "AFFECTED_INDIVIDUAL"
ALLEGED_ACTOR = "ALLEGED_ACTOR"
SUBJECT_OF_ALLEGATION = "SUBJECT_OF_ALLEGATION"
SUBJECT_OF_CRITICISM = "SUBJECT_OF_CRITICISM"

# Highest first: a candidate keeps every role its evidence supports and one primary role.
INVOLVEMENT_ORDER = (ALLEGED_ACTOR, SUBJECT_OF_ALLEGATION, AFFECTED_INDIVIDUAL,
                     ACTIVITY_PARTICIPANT, SUBJECT_OF_CRITICISM, SUBJECT_OF_DISCUSSION,
                     MENTIONED)

STREAMS = ("SOCIAL_LISTENING", "CANDIDATE_OFFICIAL_ACCOUNT", "CANDIDATE_ABOUT")

# Cue words, kept narrow on purpose. A cue only ever supports a role together with the
# assessment's own evidence, so an unfamiliar synonym loses a role instead of inventing one.
ALLEGATION_CUES = ("diduga", "dituduh", "dituding", "menuduh", "menuding", "dugaan",
                   "terduga", "terlapor", "dilaporkan", "dilaporkan telah")
CONDUCT_CUES = ("membagi", "membagikan", "memberikan", "memberi", "menerima", "melakukan",
                "menjanjikan", "mengarahkan", "meminta", "memaksa", "mengancam", "membayar",
                "menyerahkan", "menggunakan", "memanfaatkan", "memobilisasi", "mengumpulkan")
AFFECTED_CUES = ("korban", "terdampak", "dirugikan", "terkena dampak", "menderita",
                 "kehilangan hak", "tidak bisa memilih")
CRITICISM_CUES = ("dikritik", "dikecam", "disorot", "dinilai", "dianggap", "dipersoalkan")
DISCUSSION_CUES = ("membahas", "membicarakan", "menanggapi", "merespons", "menyoroti",
                   "terkait", "soal", "mengenai")


def _whole(value):
    return r"(?<!\w)" + r"\W+".join(re.escape(word) for word in _plain(value).split()) + r"(?!\w)"


def _has(text, cues):
    plain = _plain(text)
    for cue in cues:
        if re.search(_whole(cue), plain):
            return cue
    return ""


def _excerpts(*values):
    found = []
    for value in values:
        if isinstance(value, str) and value.strip() and value not in found:
            found.append(value)
    return found


def _status_basis(status, count):
    return {
        "MATCHED": "every mention resolved to one registry identity",
        "MIXED": "the mentions resolved to different identity states",
        "AMBIGUOUS": "a mention matched more than one registry identity",
        "INFERRED": "a normalized or fuzzy alias proposal only",
        "UNIDENTIFIED": "an indirect reference with no registry match",
        "NO_CANDIDATE": ("no registered candidate is named in the post"
                         if count else "no registry snapshot was supplied"),
        "NOT_APPLICABLE": "identity is not applicable to this post",
        "UNREGISTERED": "the mention is not in the registry",
    }.get(status, "identity status %s" % status)


def _clause_with(sentence, mention):
    """The clause of ``sentence`` that names ``mention``, case and punctuation tolerant."""
    pattern = _whole(mention)
    for part in re.split(CLAUSE_BREAKS, sentence or ""):
        if pattern and re.search(pattern, _plain(part)):
            return part
    return ""


def _sentences(source):
    return [part for part in re.split(r"(?<=[.!?])\s+|\n+", source or "") if part.strip()]


def _evidence_pool(result):
    """Quotes the validated answer already stands on, with what each one proves."""
    context = result.get("context") or {}
    assessment = result.get("assessment") or {}
    pool = {"activity": [], "anchor": [], "screening": []}
    for row in context.get("activities") or []:
        if isinstance(row, dict) and isinstance(row.get("quote"), str):
            pool["activity"].append(row)
    anchor = context.get("event_anchor")
    if isinstance(anchor, dict) and isinstance(anchor.get("quote"), str):
        pool["anchor"].append(anchor)
    possible = [code for code in assessment.get("possible_types") or [] if code]
    evidence = assessment.get("screening_evidence") or {}
    for code in possible:
        quote = evidence.get(code)
        if isinstance(quote, str):
            pool["screening"].append({"code": code, "quote": quote})
    return pool


def _role(role, quote, basis):
    return {"role": role, "quote": quote, "basis": basis, "derived_by": INVOLVEMENT_VERSION}


def involvement_roles(mention, source, result):
    """Every role the post's own evidence supports for one registry mention.

    ``MENTIONED`` is always present: the registry name appears in the text. Anything stronger
    needs a specific cue in the same clause as the name, and for an allegation also one of:
    the clause is the event anchor, the clause is the screening quote that made a type
    possible, or the clause carries a conduct word. A name in a neighbouring clause never
    qualifies - the clause break is what keeps "dituduh" in a headline from attaching to a
    person named in the body.
    """
    roles = []
    anchor_quotes = [row["quote"] for row in _evidence_pool(result)["anchor"]]
    screening_quotes = [row["quote"] for row in _evidence_pool(result)["screening"]]
    for sentence in _sentences(source):
        clause = _clause_with(sentence, mention)
        if not clause:
            continue
        plain_clause = _plain(clause)
        if not roles:
            quote = sentence.strip()
            roles.append(_role(MENTIONED, quote, "registry name appears in the post"))
        allegation = _has(clause, ALLEGATION_CUES)
        if allegation:
            tied = (any(plain_clause in _plain(quote)
                        for quote in anchor_quotes + screening_quotes)
                    or bool(_has(clause, CONDUCT_CUES)))
            at = plain_clause.find(_plain(mention))
            cue_at = plain_clause.find(_plain(allegation))
            before = at >= 0 and cue_at >= 0 and at < cue_at
            if tied and before:
                roles.append(_role(ALLEGED_ACTOR, clause.strip(),
                                   "the name precedes allegation cue %r in a clause the answer "
                                   "relies on" % allegation))
            else:
                # The clause alleges something about the candidate, but either the name is not
                # the subject of it or the answer relies on no evidence for the conduct: the
                # candidate is implicated, never recorded as the actor.
                roles.append(_role(SUBJECT_OF_ALLEGATION, clause.strip(),
                                   "the clause carries allegation cue %r about the candidate"
                                   % allegation))
        affected = _has(clause, AFFECTED_CUES)
        if affected:
            roles.append(_role(AFFECTED_INDIVIDUAL, clause.strip(),
                               "affected cue %r shares the clause" % affected))
        criticism = _has(clause, CRITICISM_CUES)
        if criticism:
            roles.append(_role(SUBJECT_OF_CRITICISM, clause.strip(),
                               "criticism cue %r shares the clause" % criticism))
        discussion = _has(clause, DISCUSSION_CUES)
        if discussion and not allegation:
            roles.append(_role(SUBJECT_OF_DISCUSSION, clause.strip(),
                               "discussion cue %r shares the clause" % discussion))
    for row in _evidence_pool(result)["activity"]:
        if re.search(_whole(mention), _plain(row["quote"])):
            roles.append(_role(ACTIVITY_PARTICIPANT, row["quote"],
                               "named inside a reported %s" % row.get("activity_type")))
    seen = set()
    unique = []
    for item in roles:
        key = (item["role"], item["quote"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    unique.sort(key=lambda item: (INVOLVEMENT_ORDER.index(item["role"]), item["quote"]))
    return unique


def _region(row):
    if not isinstance(row, dict):
        return {}
    region = {key: row.get(key) for key in ("province", "regency_city") if row.get(key)}
    return region


def candidate_block(source, result, *, candidate_rows=(), resolver=None,
                    identity_context=None, channel=None, stream="SOCIAL_LISTENING"):
    """Identify registered candidates in a post and derive their involvement.

    ``candidate_rows`` is an authorized snapshot of the existing candidate registry
    (``WatchlistItem`` rows of ``type == 'Candidate'``, each ``{id, name, aliases, province,
    regency_city, participations, channels}``). Nothing is written back: this never creates an
    identity, approves an alias or links an account.

    ``stream`` records which listening product supplied the post. A candidate official-account
    or about-candidate post is assessed exactly like a social-listening post; the stream is
    provenance, and only an evidence-linked ``channel`` can add ``REGISTERED_CHANNEL``.
    """
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bounded original text required")
    if stream not in STREAMS:
        raise ValueError("Unknown assessment input stream: %r" % (stream,))
    resolver = resolver or CandidateResolver(tuple(candidate_rows or ()))
    assessment = result.get("assessment") or {}
    folded = derive(assessment.get("screening"), assessment.get("possible_types"),
                    assessment.get("relevance"))
    # A post outside electoral scope has no candidate dimension at all, so an empty block says
    # NOT_APPLICABLE rather than NO_CANDIDATE.
    out_of_scope = (assessment.get("relevance") or {}).get("relevance") == "IRRELEVANT"
    identity = resolver.resolve(source, (), None, election_context=identity_context,
                                channel=channel, potential_violation=folded["status"] == POSSIBLE,
                                not_applicable=out_of_scope)
    rows = resolver.rows
    candidates = []
    for entry in identity["candidates"]:
        mention_roles = []
        for reference in entry.get("references") or []:
            mention = reference.get("mention")
            if not isinstance(mention, str) or not mention:
                continue
            mention_roles.extend(involvement_roles(mention, source, result))
        deduped = {}
        for item in mention_roles:
            deduped[(item["role"], item["quote"])] = item
        roles = sorted(deduped.values(), key=lambda item: (INVOLVEMENT_ORDER.index(item["role"]),
                                                           item["quote"]))
        if not roles:
            # A verified registered account with no textual mention: the link is the only
            # evidence, and it proves an account, never personal authorship.
            for reference in entry.get("references") or []:
                if reference.get("source") == "CHANNEL":
                    roles.append(_role(MENTIONED, reference.get("mention") or "",
                                       "verified registered account evidence link; the person "
                                       "is not named in the post text"))
                    break
        relationships = list(entry.get("relationships") or [])
        for item in roles:
            if item["role"] == MENTIONED:
                continue
            relationships.append({"type": item["role"], "status": "DERIVED_FROM_C4_EVIDENCE"})
        matches = [{"mention": ref.get("mention"), "method": ref.get("method"),
                    "source": ref.get("source"), "quote": ref.get("quote")}
                   for ref in entry.get("references") or []]
        candidates.append({
            "candidate_id": entry.get("candidate_id"),
            "canonical_name": entry.get("canonical_name"),
            "identity_status": entry.get("identity_status"),
            "possible_candidate_ids": entry.get("possible_candidate_ids") or [],
            "registry_region": _region(rows.get(entry.get("candidate_id"))),
            "provenance": PROVENANCE,
            "matches": matches,
            "matching_methods": sorted({row["method"] for row in matches if row["method"]}),
            "identity_evidence": _excerpts(*[row["quote"] for row in matches]),
            "mentions": [ref.get("mention") for ref in entry.get("references") or []
                         if ref.get("mention")],
            "roles": roles,
            "primary_role": roles[0]["role"] if roles else MENTIONED,
            "relationships": relationships,
        })
    candidates.sort(key=lambda row: (row["candidate_id"] or "", row["canonical_name"] or ""))
    return {
        "contract": CONTRACT,
        "version": INVOLVEMENT_VERSION,
        "input_stream": stream,
        "status": identity["status"],
        "status_basis": _status_basis(identity["status"], len(rows)),
        "registry_row_count": len(rows),
        "registry_provenance": PROVENANCE if rows else "NO_REGISTRY_SNAPSHOT",
        "candidates": candidates,
        "canonical_candidate_ids": identity["canonical_candidate_ids"],
        "candidate_count": len(candidates),
        "mentions": _excerpts(*[mention for row in candidates
                                for mention in row["mentions"]]),
        "ambiguous": identity["status"] in ("AMBIGUOUS", "MIXED"),
        "requires_identity_review": bool(identity["requires_identity_review"]),
        "rejected_reference_count": identity["rejected_reference_count"],
        "unregistered_person_extraction": "NOT_IMPLEMENTED",
        "roles_are_model_asserted": False,
        "involvement_legally_verified": False,
        "publication_authorized": False,
    }


def validate_candidate_block(block):
    """Reject a block that is not evidence-backed, so no empty placeholder can ship."""
    if block.get("contract") != CONTRACT or block.get("version") != INVOLVEMENT_VERSION:
        raise ValueError("Wrong candidate involvement contract")
    if block.get("input_stream") not in STREAMS:
        raise ValueError("Unknown assessment input stream")
    if not isinstance(block.get("candidates"), list):
        raise ValueError("Candidate list required")
    if block.get("candidate_count") != len(block["candidates"]):
        raise ValueError("Candidate count does not match the list")
    if not isinstance(block.get("registry_row_count"), int):
        raise ValueError("The registry snapshot size must be recorded")
    if not block.get("status_basis"):
        raise ValueError("A candidate status needs its basis")
    for row in block["candidates"]:
        if not row.get("roles"):
            raise ValueError("A candidate without involvement evidence cannot be recorded")
        if not row.get("matches"):
            raise ValueError("A candidate without a matching record cannot be recorded")
        for match in row["matches"]:
            if not match.get("mention"):
                raise ValueError("A match needs the observed mention")
            if not match.get("method") or not match.get("source"):
                raise ValueError("A match needs its method and provenance")
        if not any(role.get("role") == MENTIONED for role in row["roles"]):
            raise ValueError("Every identified candidate needs a MENTIONED role")
        for role in row["roles"]:
            if role.get("role") not in INVOLVEMENT_ORDER:
                raise ValueError("Unknown involvement role: %r" % (role.get("role"),))
            if not isinstance(role.get("quote"), str) or not role["quote"].strip():
                raise ValueError("An involvement role needs a source excerpt")
            if role.get("derived_by") != INVOLVEMENT_VERSION:
                raise ValueError("Involvement role carries a stale version")
        if row.get("identity_status") == "MATCHED" and not row.get("candidate_id"):
            raise ValueError("A matched candidate needs a registry id")
        if row.get("identity_status") in ("AMBIGUOUS", "INFERRED") and not row.get(
                "possible_candidate_ids"):
            raise ValueError("An unresolved identity needs its possible candidate ids")
    return True


def normalize(value):
    """The registry's own identity key, re-exported for callers that sort or dedupe."""
    return normalize_name(value)


def registry_snapshot(db):
    """Read-only snapshot of the officer-approved candidate registry for one C4 run.

    ``WatchlistItem`` rows of ``type == 'Candidate'`` are the registry the resolver already
    uses elsewhere; this only reads them, so a run records ``registry_row_count`` instead of
    ``NO_REGISTRY_SNAPSHOT``. Ids are strings because the resolver keys on canonical string
    ids, and aliases come from ``candidate_aliases_json``.

    ``participations`` and ``channels`` stay empty: a verified contest ballot or a linked
    account needs its own verified source record, and inventing one here would let the
    resolver claim a match the registry has not approved. Nothing is created or written.
    """
    from .models import WatchlistItem

    rows = []
    for item in (db.query(WatchlistItem)
                   .filter(WatchlistItem.type == "Candidate")
                   .order_by(WatchlistItem.id).all()):
        try:
            aliases = json.loads(item.candidate_aliases_json or "[]")
        except ValueError:
            aliases = []
        rows.append({"id": str(item.id), "name": item.name,
                     "aliases": [alias for alias in aliases if isinstance(alias, str)],
                     "province": item.province or "", "regency_city": item.regency_city or "",
                     "participations": [], "channels": []})
    return rows
