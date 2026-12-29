"""C4 development baseline: a typed event anchor over C3's geography and dates.

A separate baseline, not a patch. C1, C2 and C3 stay exactly as they are, and nothing here
is wired into a frozen contract: a run has to select this pair explicitly.

    wire contract   PHASE1_CONTEXT_20261225_C4
    contract        LAYER1_20261225_COMPACT_5
    prompt          LAYER1_PROMPT_20261225_10
    resolver        BAWASLU_GEO_RESOLVER_20261225_1   (unchanged from C3)

What C4 changes, and only this:

* **A typed event anchor.** ``context.event_anchor`` becomes
  ``{value, quote, anchor_class, reported_via}`` with ``anchor_class`` one of
  PROPOSED_ELECTORAL_ACTION, FORMAL_ELECTORAL_ADMIN_EVENT, NAMED_ELECTORAL_EVENT_REFERENCE,
  REPORTED_ALLEGED_CONDUCT or NO_QUALIFYING_SUBSTANTIVE_EVENT. The class is what C3 lacked:
  the V4-01 canary anchored a press conference, and a bare ``{value, quote}`` pair could not
  show the difference between the event and the reporting of it.
* **An explicit anchor status.** ``context.anchor_status`` is ANCHORED,
  NO_QUALIFYING_SUBSTANTIVE_EVENT or UNRESOLVED, and ``context.anchor_note`` says why. An
  ambiguous anchor is reported as UNRESOLVED, never invented into certainty.
* **Deterministic anchor checks** instead of the arbitrary 12-character floor: exact source
  support, a valid class, a class the evidence supports, no communication activity used as
  the anchor, no generic election reference, and a ``reported_via`` that names a recorded
  activity. A failing check rejects the anchor and records the codes; it never silently
  keeps or drops one. **These checks cannot judge semantic correctness** - a cue list is a
  guard against the failures already seen, not an understanding of the sentence.
* **A statement date kind.** ``STATEMENT_DATE`` separates a press conference or public
  statement from an electoral event, a hearing and a publication. A date quoted from a
  statement, a hearing or a bare election reference is never an INCIDENT_DATE: the row is
  kept and its kind is demoted with a diagnostic.
* **A weekday is a date reference.** A source that writes ``Rabu, 20 Maret 2024`` states a
  weekday and a calendar date; a source that writes ``Selasa`` states a weekday alone; a
  source that writes ``Rabu (23/9/2026)`` states the same two parts with the date in
  brackets. C4's own parser keeps the stated weekday beside the calendar date, and a weekday
  alone gets precision ``WEEKDAY`` with no date invented for it. A weekday that contradicts its own
  date is reported (``C4_DATE_WEEKDAY_MISMATCH``), never repaired. C3's
  ``parse_source_date`` is untouched and is what reads the calendar portion. No date kind is
  ever rewritten so a form fits the canonical shape: an unsupported row keeps the kind the
  answer gave it and is reported, and only a supported calendar date reaches
  ``incident_dates``.
* **A proposed action is not an incident.** With a PROPOSED_ELECTORAL_ACTION anchor, an
  INCIDENT_LOCATION row is demoted to AFFECTED_LOCATION and an INCIDENT_DATE to OTHER_DATE,
  both with diagnostics. The place and the date are preserved; neither claims the action
  happened.

* **A geographic-role clarification.** ``GEO_NOTE`` states what C3's own ``ROLE_NOTE`` leaves
  open: ``AFFECTED_LOCATION`` also covers a place or an electoral constituency affected by
  reported, alleged or anticipated conduct; a ``daerah pemilihan`` is a constituency and not a
  physical place; a hearing venue and an institution's jurisdiction never establish where the
  underlying conduct happened. A constituency stays eligible for ``INCIDENT_LOCATION`` when the
  source does establish the conduct there, so no role is fixed by the name of a place. C3's
  ``ROLE_NOTE`` is not edited; C4 adds its own block.
* **Warning-only geographic evidence checks.** ``geo_role_checks`` reports, per location row,
  where the role is not supported by the row's own evidence: a constituency given as the
  incident place with no named place inside it, a judicial venue given as the place of the
  conduct, an institution given as an incident place, a role with none of its own evidence
  cues, and two nested mentions carrying different roles. **No check changes a role.** The
  answer's role is kept as ``role_raw`` beside the validated ``role``, every finding is a WARN,
  and nothing is invented, demoted or suppressed on a keyword.
* **Publisher evidence is a relation, not a word.** ``PUBLISHER`` is guarded by
  ``publisher_tie`` instead of a vocabulary list: an office or base statement has to connect the
  place to the publisher or the account, read inside the mention's own clause. A publication
  dateline (``JAKARTA - ...``, anywhere in the post, not only the first line) with no such tie
  is reported as ``DATELINE_AS_PUBLISHER`` - a WARN, never a demotion. The dateline the model
  called ``PUBLISHER`` therefore keeps its role and its comparison result.

The six roles, the registry-derived provinces, the Kabupaten/Kota resolution, multi-province
preservation, affected-versus-incident buckets, explicit versus registry-derived attribution
and the UNKNOWN handling are all still C3's own code and resolver, unchanged.

Phase 2 stays disabled: the result carries no plan and no permission.
"""
import copy
import re
import unicodedata
from datetime import date

from .assessment_context_c3_20261225 import (
    MAX_ACTIVITIES, MAX_DATES, MAX_LOCATIONS, PROVINCE_NOTE, ROLE_NOTE, ROLE_ORDER,
    parse_source_date,
)
from .assessment_contextual_phase1_20261207 import CLUE_TYPES, MAX_CLUES
from .assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT as WIRE_CONTRACT_C1, expand, wire_schema as wire_schema_c1,
)
from .assessment_phase1_contract_20261207 import _diag, _object, validate_phase1
# ``_matches`` is the resolver's own administrative-name matcher, read here so the geographic
# checks can tell a named regency inside a constituency from an unnamed one. The resolver is
# not modified and its results are unchanged: the checks only read what it already returns.
from .geography_resolution_20261225 import (
    ALIAS_VERSION, RESOLVER_VERSION, _matches as _geo_matches, attribute_geography,
)
from .incident_context_v13 import ACTIVITY_TYPES

WIRE_CONTRACT = "PHASE1_CONTEXT_20261225_C4"
COMPACT_CONTRACT = "LAYER1_20261225_COMPACT_5"
PROMPT_VERSION = "LAYER1_PROMPT_20261225_10"
CONTEXT_CONTRACT = WIRE_CONTRACT
ANCHOR_VOCABULARY = "C4_EVENT_ANCHOR_20261225_1"
# The deterministic anchor checks are versioned apart from the vocabulary: a cue or negation
# change alters what validation accepts without touching the prompt, the schema or the
# classes, so every run has to record which checks produced its result.
ANCHOR_CHECKS_VERSION = "C4_ANCHOR_CHECKS_20261228_4"
# The deterministic date checks are versioned the same way, and for the same reason: what a
# date row can represent is a validation decision, not a schema or prompt one, so a run made
# before the weekday correction keeps its own version and its own recorded result.
DATE_CHECKS_VERSION = "C4_DATE_CHECKS_20261228_2"
# The geographic evidence checks are versioned the same way and for the same reason: they
# change what a run reports about a role, never the role itself, so a run made before them
# keeps its own version and its own recorded findings.
GEO_CHECKS_VERSION = "C4_GEO_CHECKS_20261228_3"

# --- the anchor vocabulary ------------------------------------------------------------

PROPOSED_ACTION = "PROPOSED_ELECTORAL_ACTION"
FORMAL_ADMIN_EVENT = "FORMAL_ELECTORAL_ADMIN_EVENT"
NAMED_EVENT_REFERENCE = "NAMED_ELECTORAL_EVENT_REFERENCE"
ALLEGED_CONDUCT = "REPORTED_ALLEGED_CONDUCT"
NO_QUALIFYING = "NO_QUALIFYING_SUBSTANTIVE_EVENT"

ANCHOR_CLASSES = (PROPOSED_ACTION, FORMAL_ADMIN_EVENT, NAMED_EVENT_REFERENCE,
                  ALLEGED_CONDUCT, NO_QUALIFYING)
# A typed anchor object may carry only these four: NO_QUALIFYING means there is no anchor.
ANCHORABLE_CLASSES = (PROPOSED_ACTION, FORMAL_ADMIN_EVENT, NAMED_EVENT_REFERENCE,
                      ALLEGED_CONDUCT)
ANCHORED = "ANCHORED"
UNRESOLVED = "UNRESOLVED"
ANCHOR_STATUSES = (ANCHORED, NO_QUALIFYING, UNRESOLVED)

# --- the date vocabulary ---------------------------------------------------------------

# C3's five kinds plus STATEMENT_DATE, so a press conference is never an electoral event.
DATE_KINDS = ("INCIDENT_DATE", "EVENT_DATE", "STATEMENT_DATE", "HEARING_DATE",
              "PUBLICATION_DATE", "OTHER_DATE")

# --- the date vocabulary ---------------------------------------------------------------

# How precisely a source-verbatim date is resolved. WEEKDAY is a weekday the source states
# without its calendar date: it is a date reference, and it is never expanded into a day.
DATE_PRECISIONS = ("DAY", "MONTH", "YEAR", "WEEKDAY")
WEEKDAYS = {"senin": "MONDAY", "selasa": "TUESDAY", "rabu": "WEDNESDAY",
            "kamis": "THURSDAY", "jumat": "FRIDAY", "jum'at": "FRIDAY",
            "sabtu": "SATURDAY", "minggu": "SUNDAY", "ahad": "SUNDAY",
            "monday": "MONDAY", "tuesday": "TUESDAY", "wednesday": "WEDNESDAY",
            "thursday": "THURSDAY", "friday": "FRIDAY", "saturday": "SATURDAY",
            "sunday": "SUNDAY"}
# ``minggu`` alone is the ordinary word for "week", so it is accepted only as a prefix; a
# weekday-only reference that reads as a common noun would be a false date.
WEEKDAY_ONLY_EXCLUDED = frozenset(("minggu",))
WEEKDAY_ORDER = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY",
                 "SUNDAY")

# --- deterministic cue lists ------------------------------------------------------------

COMMUNICATION_CUES = ("jumpa pers", "konferensi pers", "siaran pers", "keterangan pers",
                      "rilis pers", "jumpa media", "pernyataan pers", "press release",
                      "press conference", "wawancara", "interview", "kepada media",
                      "keterangan kepada wartawan", "publikasi laporan", "merilis laporan",
                      "rilis laporan")
STATEMENT_DATE_CUES = COMMUNICATION_CUES + ("pernyataan", "dalam jumpa", "saat jumpa",
                                            "kepada awak media")
HEARING_CUES = ("sidang", "persidangan", "majelis hakim", "putusan pengadilan",
                "sidang lanjutan", "sidang perdana", "vonis")
ELECTION_WORDS = frozenset(("pemilu", "pemilihan", "pilkada", "eleksi", "election",
                            "elections"))
GENERIC_FILLERS = frozenset(("umum", "serentak", "tahun", "kepala", "daerah", "presiden",
                             "legislatif", "dan", "di", "pada", "menjelang"))

CLASS_CUES = {
    PROPOSED_ACTION: ("berpotensi", "potensi", "potensial", "akan dilakukan", "diusulkan",
                      "usulan", "saran perbaikan", "rekomendasi", "rencana", "direncanakan",
                      "dapat dilakukan", "proposed", "potential"),
    FORMAL_ADMIN_EVENT: ("penetapan", "ditetapkan", "rapat pleno", "pleno", "rekapitulasi",
                         "penghitungan suara", "perhitungan suara", "pemungutan suara",
                         "verifikasi", "pencalonan", "daftar pemilih", "dpt",
                         "rapat koordinasi", "rapat", "koordinasi", "sosialisasi", "bimtek",
                         "apel", "pelantikan", "audiensi", "kunjungan kerja"),
    NAMED_EVENT_REFERENCE: ("pemilu", "pemilihan", "pilkada", "election", "tahapan",
                            "putaran", "debat publik", "kampanye"),
    ALLEGED_CONDUCT: ("dugaan", "diduga", "terduga", "dituduh", "dilaporkan", "politik uang",
                      "money politics", "serangan fajar", "intimidasi", "kecurangan",
                      "penggelembungan", "penyuapan", "gratifikasi", "suap", "korupsi",
                      "pelanggaran", "melanggar", "menggelembungkan", "mengintimidasi",
                      "menyuap", "alleged", "bribery"),
}
COMMUNICATION_ACTIVITY_TYPES = frozenset(("PUBLIC_STATEMENT",))

# The verbal forms of conduct nouns already in the list above. They are the same conduct
# written the way an Indonesian sentence writes it ("melanggar" for "pelanggaran"), so they
# are gated on electoral scope: "melanggar lalu lintas" is misconduct, not electoral conduct.
CONDUCT_VERBS = ("melanggar", "menggelembungkan", "mengintimidasi", "menyuap")
# Two nouns name conduct in their own right - "suap" is the base form of "penyuapan", and
# "korupsi" is the ordinary word for what "kasus suap" is a case of - but both also name an
# ordinary topic ("seminar korupsi", "indeks korupsi"). They are gated on electoral scope
# exactly like the verbal forms, so a discussion of corruption is never read as a report of it.
SCOPE_GATED_CUES = CONDUCT_VERBS + ("suap", "korupsi")
# A clause that frames its subject as a topic talks about conduct without reporting it. This is
# the same distinction the anchor note draws between the reporting act and the matter reported,
# applied to the two nouns above; the existing nouns keep their own behaviour unchanged.
TOPIC_CUES = ("seminar", "pelatihan", "bimtek", "sosialisasi", "pendalaman materi", "diskusi",
              "workshop", "lokakarya", "kuliah", "indeks")
TOPIC_GATED_CUES = ("suap", "korupsi")
# Physical conduct reported as an event. The nouns and verbs above name conduct in the
# abstract; these name something that happened to a place, so they are accepted only when the
# same clause names a physical venue - "menyerang kebijakan pemilu" is criticism, "menyerbu
# kantor Bawaslu" is conduct. Electoral or BAWASLU scope is still required, a clause that
# frames the act as a topic does not report it, and a clause that frames it as hypothetical
# ("akan menyerbu", "jika massa menyerbu") does not report it either.
PHYSICAL_CONDUCT_VERBS = ("menyerbu", "menyerang", "menggempur")
PHYSICAL_VENUE_CUES = ("kantor", "gedung", "markas", "posko", "sekretariat", "tps",
                       "tempat pemungutan suara", "arena", "panggung", "lokasi")
HYPOTHETICAL_CUES = frozenset(("akan", "berpotensi", "potensi", "potensial", "direncanakan",
                               "rencana", "diusulkan", "usulan", "jika", "apabila", "bila",
                               "kalau", "seandainya", "andaikan", "misalnya", "seolah"))
ELECTORAL_SCOPE_CUES = tuple(sorted(ELECTION_WORDS)) + (
    "pemilu", "pemilihan", "pilkada", "pilpres", "pileg", "tahapan", "kampanye",
    "pemungutan suara", "penghitungan suara", "perhitungan suara", "rekapitulasi",
    "dpt", "daftar pemilih", "pencalonan", "kpu", "bawaslu", "partai", "calon",
    "pemilih", "suara", "penyelenggara")
# Negation is judged inside one clause, never by a fixed character distance: a denial in
# another clause is another statement's.
CLAUSE_BREAKS = r"[.;!?]|\b(?:tetapi|namun|sedangkan|sementara itu|padahal|melainkan|" \
                r"kendati|meskipun|walaupun|sebaliknya)\b"
NEGATORS = frozenset(("tidak", "bukan", "belum", "tanpa"))
# "tidak hanya melanggar" is an emphatic affirmative, not a denial.
AFFIRMATIVE_NEGATIONS = ("tidak hanya", "bukan hanya", "tidak sekadar", "bukan sekadar",
                         "tidak semata")
# Wording that reports a finding, as opposed to a proposal, a plan or a bare mention.
FINDING_MARKERS = ("terbukti", "memutuskan", "menyatakan", "dinyatakan", "putusan",
                   "majelis", "vonis")

# --- geographic evidence cues ------------------------------------------------------------

# What makes a mention a constituency, a judicial venue or an institution. These are evidence
# cues for the checks below, never a rule that decides a role: no check changes one.
CONSTITUENCY_CUES = ("daerah pemilihan", "dapil", "electoral district", "constituency")
JUDICIAL_VENUE_CUES = ("ruang sidang", "pengadilan", "mahkamah")
INSTITUTION_CUES = ("bawaslu", "kpu", "mahkamah")

# A role's own vocabulary. A row whose mention and own sentence carry none of its role's cues
# is reported as unsupported by the cited evidence. MENTION_ONLY has no cue by design: it is
# the role for a mention the post gives no evidence about.
ROLE_EVIDENCE_CUES = {
    "INCIDENT_LOCATION": ("terjadi", "dilakukan", "berlangsung", "dilaksanakan", "di"),
    "AFFECTED_LOCATION": ("terdampak", "dampak", "berpotensi", "potensi", "dapil",
                          "daerah pemilihan", "perolehan suara", "mempengaruhi", "suara"),
    "ACTIVITY_LOCATION": ("menggelar", "digelar", "berlangsung", "bertempat", "sidang",
                          "rapat", "jumpa", "kegiatan", "acara", "dihadiri", "menyampaikan",
                          "laporan", "melaporkan", "dilaporkan", "pelaporan",
                          "menindaklanjuti", "kunjungan", "sosialisasi", "siaran pers",
                          "menerima", "diterima", "diskusi", "pertemuan", "konferensi",
                          "kampanye"),
    "INSTITUTIONAL_JURISDICTION": ("bawaslu", "kpu", "kantor", "mahkamah", "pengadilan",
                                   "provinsi", "kabupaten", "kota"),
}

# Publisher evidence is a relation, not a vocabulary. The cue list above deliberately has no
# PUBLISHER entry: "media", "redaksi" or "kantor" beside a place name is not a publisher tie,
# and a word list cannot tell a newsroom address from an institution's own office. What counts
# is a statement that connects the place to the publisher, the reporting organisation or the
# account itself.
PUBLISHER_OFFICE_PHRASES = ("kantor redaksi", "kantor pusat", "kantor perwakilan", "kantor kami",
                            "redaksi kami", "sekretariat redaksi")
# A bare "redaksi", "newsroom" or "headquarters" counts only when a locative verb follows, so an
# outlet name that merely contains the word is not read as a stated location.
PUBLISHER_QUALIFIED_OFFICES = ("redaksi", "newsroom", "editorial office", "head office",
                               "headquarters")
PUBLISHER_BASE_VERBS = ("berbasis", "berkedudukan", "bermarkas", "beralamat", "berkantor",
                        "berpusat")
PUBLISHER_LOCATIVE_VERBS = ("berada", "beralamat", "berkantor", "berpusat", "terletak",
                            "bermarkas")
# How many words may sit between the tie and the place it is tied to: an address needs a few
# ("berada di Jalan Wahid Hasyim, Jakarta Pusat"). A clause break is never crossed, because the
# tie is read inside the mention's own clause.
PUBLISHER_TIE_WINDOW = 6

# A publication dateline: a bare place name that opens a paragraph or a sentence and is
# immediately followed by a separator. The separator, not capitalisation alone, is what makes
# it a dateline; "JAKARTA, KOMPAS.com -" and "JAKARTA." are the same statement as "JAKARTA -".
DATELINE_SEPARATORS = (("\u2013", "EN_DASH"), ("\u2014", "EM_DASH"), ("-", "HYPHEN"),
                       (".", "DOT"), (",", "COMMA"))
# Wording that shows a dateline belongs to a cited outlet rather than to this publisher.
SYNDICATION_CUES = ("dikutip dari", "mengutip", "melansir", "dilansir dari", "disadur dari",
                    "republikasi", "sumber", "via")

# --- check vocabulary --------------------------------------------------------------------

PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"
REJECTED = "REJECTED"

# --- prompt notes ------------------------------------------------------------------------

GEO_NOTE = (
    "GEOGRAPHIC ROLE EVIDENCE (context.locations[].role)\n"
    "- INCIDENT_LOCATION is where the post establishes the underlying conduct or the incident "
    "itself happened. It does not establish that the conduct occurred or that anyone is "
    "guilty.\n"
    "- AFFECTED_LOCATION is a place or an electoral constituency the post reports as affected "
    "by conduct or by an action - past, ongoing, alleged, proposed or anticipated. An affected "
    "place is not, by itself, where the conduct happened.\n"
    "- ACTIVITY_LOCATION is where a reported activity happened: a hearing, a meeting, a press "
    "conference, an announcement.\n"
    "- INSTITUTIONAL_JURISDICTION is an institution's jurisdiction. It never establishes an "
    "incident location on its own.\n"
    "- MENTION_ONLY is a place named with no evidence for another role. Use it when the post "
    "gives no reason to choose one.\n"
    "- PUBLISHER is the publisher's or the account's own geography, and only when the post "
    "itself connects a place to the publisher, the reporting organisation or the account: a "
    "named office, a stated address, a headquarters, or an explicitly stated account base. It "
    "is never event geography.\n"
    "- A publication dateline alone does not establish the publisher's location. A bare place "
    "name that opens a news section, usually capitalised and followed by a dash or a full stop "
    "(\"JAKARTA - \"), is where the text was filed: report it as MENTION_ONLY unless separate "
    "evidence gives that place another role.\n"
    "- A reporting location is not publisher geography either. A dateline still takes its own "
    "role - an incident, a hearing, an activity or a jurisdiction - when the post separately "
    "supports that role for that place.\n"
    "- Do not infer PUBLISHER from a general word such as \"media\", \"redaksi\" or \"kantor\" "
    "on its own: the wording has to connect the place to the publisher or the account.\n"
    "- Do not assign INCIDENT_LOCATION only because an electoral constituency (daerah "
    "pemilihan, dapil) is named in an allegation. A constituency whose result is affected is "
    "AFFECTED_LOCATION.\n"
    "- A constituency is still INCIDENT_LOCATION when the post does establish that the "
    "conduct happened there. No place takes a role from its name alone.\n"
    "- A court or hearing venue is where the proceeding happened, never where the underlying "
    "conduct happened.\n"
    "- When the post gives no place for the conduct, report no INCIDENT_LOCATION. An empty "
    "incident geography is a correct answer, not a missing one."
)

ANCHOR_NOTE = (
    "EVENT ANCHOR (context.event_anchor, context.anchor_status, context.anchor_note)\n"
    "- event_anchor is the substantive electoral matter the post is about, as "
    "{value, quote, anchor_class, reported_via}, or null when the post reports no "
    "qualifying substantive event.\n"
    "- anchor_class is one of:\n"
    "  * PROPOSED_ELECTORAL_ACTION: an electoral action that is proposed, planned, "
    "recommended or potential and has not happened. A recommendation of a repeat vote is "
    "this class; it is not an established incident.\n"
    "  * FORMAL_ELECTORAL_ADMIN_EVENT: a formal electoral administration event that "
    "happened or was decided - a determination, a plenary, a count, a recapitulation, a "
    "candidate verification, a voter-list decision.\n"
    "  * NAMED_ELECTORAL_EVENT_REFERENCE: an electoral event named by name that the post is "
    "about - a named election, stage, round or debate.\n"
    "  * REPORTED_ALLEGED_CONDUCT: conduct the post reports or alleges, including conduct a "
    "court has ruled on. Reported, never proven by this answer.\n"
    "  * NO_QUALIFYING_SUBSTANTIVE_EVENT: nothing in the post is a substantive electoral "
    "event. Then event_anchor is null.\n"
    "- A press conference, a press release, an interview or a publication announcement is "
    "the act of reporting, never the substantive anchor. Record it in context.activities "
    "and name the matter it reports in event_anchor, with reported_via set to that "
    "activity's mention. Reporting an electoral issue is not itself the event.\n"
    "- anchor_status is ANCHORED when an anchor is given, NO_QUALIFYING_SUBSTANTIVE_EVENT "
    "when the post has no qualifying event, and UNRESOLVED when the post is genuinely "
    "ambiguous. anchor_note is a short reason, or \"\".\n"
    "- Never anchor a general election mention, a future election year, a slogan, or a "
    "grievance about standards and morality.\n"
    "- value and quote are copied from the post, and value is a verbatim part of quote."
)

DATE_NOTE = (
    "DATES (context.dates[])\n"
    "- One entry per date the post states, as {value, quote, kind}. value is copied from the "
    "post and is part of quote; quote is copied from the post.\n"
    "- kind is INCIDENT_DATE only when the post dates the incident itself. A press "
    "conference or public statement is STATEMENT_DATE, an electoral event is EVENT_DATE, a "
    "court proceeding is HEARING_DATE, a publication is PUBLICATION_DATE, and any other "
    "contextual date is OTHER_DATE. None of them is ever reported as the incident date.\n"
    "- A date attached to a proposed, planned or potential action dates the proposal, not an "
    "incident. For a court post, the date of the alleged conduct is INCIDENT_DATE and the "
    "date of the proceeding is HEARING_DATE.\n"
    "- Numeric dates are read day first: 29/9/2026 is 29 September 2026. Keep the post's own "
    "form in value. Do not add a day, a month or a year the post does not state.\n"
    "- An approximate date (a month with a year, or a year alone) is reported as the post "
    "states it and never claims to fix the day."
)


def identifiers():
    return {"contract": COMPACT_CONTRACT, "wire_contract": WIRE_CONTRACT,
            "prompt_version": PROMPT_VERSION, "resolver": RESOLVER_VERSION,
            "aliases": ALIAS_VERSION, "anchor_vocabulary": ANCHOR_VOCABULARY,
            "anchor_checks": ANCHOR_CHECKS_VERSION, "date_checks": DATE_CHECKS_VERSION,
            "geo_checks": GEO_CHECKS_VERSION}


def system_prompt(base=""):
    """The C4 instruction blocks. ``base`` keeps a caller's own system prompt first."""
    blocks = "\n\n".join((ANCHOR_NOTE, ROLE_NOTE, GEO_NOTE, DATE_NOTE, PROVINCE_NOTE))
    return (base + "\n\n" + blocks).strip() if base else blocks


# --- schema -------------------------------------------------------------------------------

def wire_schema(strict=False):
    """The C4 wire schema: C1's answer shape with a typed anchor and typed dates."""
    schema = copy.deepcopy(wire_schema_c1(strict))
    schema["properties"]["contract"]["enum"] = [WIRE_CONTRACT]
    context = schema["properties"]["context"]
    properties = context["properties"]
    properties.pop("incident_date", None)
    properties["locations"]["items"]["properties"]["role"]["enum"] = sorted(ROLE_ORDER)
    text = {"type": "string"}
    anchor = _object({"value": text, "quote": text,
                      "anchor_class": {"type": "string", "enum": sorted(ANCHORABLE_CLASSES)},
                      "reported_via": text})
    properties["event_anchor"] = {"anyOf": [anchor, {"type": "null"}]}
    properties["anchor_status"] = {"type": "string", "enum": sorted(ANCHOR_STATUSES)}
    properties["anchor_note"] = text
    properties["dates"] = {"type": "array", "items": _object(
        {"value": text, "quote": text,
         "kind": {"type": "string", "enum": sorted(DATE_KINDS)}})}
    context["required"] = list(properties)
    return schema


def strict_wire_schema():
    return wire_schema(strict=True)


def expand_c4(parsed, diagnostics=None):
    """C4 wire answer -> canonical object, reusing the compact expansion for the answers."""
    if not isinstance(parsed, dict) or parsed.get("contract") != WIRE_CONTRACT:
        raise ValueError("Wrong C4 contract")
    body = dict(parsed)
    body["contract"] = WIRE_CONTRACT_C1
    canonical = expand(body, diagnostics)
    canonical["contract"] = WIRE_CONTRACT
    canonical["context"] = parsed.get("context")
    return canonical


# --- text helpers -------------------------------------------------------------------------

def _text(value, max_length=1200):
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ValueError("Missing or excessive text")
    return value


def _quoted(value, source):
    if _text(value) not in source:
        raise ValueError("Exact original source excerpt required")
    return value


def _plain(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC",
                                                                str(value or "")).casefold()))


def _has(text, cues):
    """The first cue that appears as whole words in a normalised text, or ""."""
    plain = _plain(text)
    for cue in cues:
        pattern = r"(?<!\w)" + r"\W+".join(re.escape(word) for word in _plain(cue).split()) \
                  + r"(?!\w)"
        if re.search(pattern, plain):
            return cue
    return ""


def _clauses(text):
    """The clauses of a text, so negation is scoped to a statement and not a distance."""
    normal = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return [part for part in re.split(CLAUSE_BREAKS, normal) if part.strip()]


def _find_words(tokens, words):
    """Index of the first whole-word run of ``words`` in ``tokens``, or -1."""
    for start in range(len(tokens) - len(words) + 1):
        if tokens[start:start + len(words)] == words:
            return start
    return -1


def _negated(prefix):
    """True when the tokens immediately before a conduct cue deny it.

    Clause-scoped and bounded: an emphatic affirmative ("tidak hanya") is not a denial, and
    a negator more than six tokens back belongs to another statement, not this cue. A text
    that cannot be read clearly is left unsupported rather than accepted.
    """
    window = prefix[-6:]
    text = " ".join(window)
    if any(phrase in text for phrase in AFFIRMATIVE_NEGATIONS):
        return False
    return any(token in NEGATORS for token in window)


def _conduct_cue(text):
    """The first unnegated conduct cue in a text, or "".

    A verb cue counts only where the same text also carries electoral scope, so unrelated
    misconduct is never electoral conduct on the verb alone. The two nouns that also name an
    ordinary topic (``suap``, ``korupsi``) carry the same scope gate and one more: a clause
    that frames its subject as a topic - a seminar, a training, an index - talks about conduct
    without reporting it.
    """
    cues = CLASS_CUES[ALLEGED_CONDUCT]
    scope = bool(_has(text, ELECTORAL_SCOPE_CUES))
    for clause in _clauses(text):
        tokens = re.findall(r"[^\W_]+", clause)
        topic = bool(_has(clause, TOPIC_CUES))
        for cue in cues:
            index = _find_words(tokens, _plain(cue).split())
            if index < 0:
                continue
            if cue in SCOPE_GATED_CUES and not scope:
                continue
            if cue in TOPIC_GATED_CUES and topic:
                continue
            if _negated(tokens[:index]):
                continue
            return cue
    return ""


def _physical_conduct_cue(text):
    """The first reported physical-conduct verb in a text, or "".

    Reported, not proposed and not merely discussed: the clause must carry electoral or
    BAWASLU scope and name a physical venue, the verb must appear whole, and neither a negator
    nor a hypothetical marker may stand immediately before it. The window is the same six
    tokens the negation rule uses, so a "jika" or an "akan" in another statement never reaches
    this verb.
    """
    if not _has(text, ELECTORAL_SCOPE_CUES):
        return ""
    for clause in _clauses(text):
        if not _has(clause, PHYSICAL_VENUE_CUES) or _has(clause, TOPIC_CUES):
            continue
        tokens = re.findall(r"[^\W_]+", clause)
        for cue in PHYSICAL_CONDUCT_VERBS:
            index = _find_words(tokens, _plain(cue).split())
            if index < 0:
                continue
            window = tokens[max(0, index - 6):index]
            if _negated(window):
                continue
            if any(token in HYPOTHETICAL_CUES for token in window):
                continue
            return cue
    return ""


def _sentence_containing(quote, value):
    """The sentence of a quote that carries the value, so a long quote is not judged whole."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", quote):
        if value and value in sentence:
            return sentence
    return quote


def _adjudicated_conduct(text):
    """True when one clause both reports a finding and names electoral conduct in it."""
    if not _conduct_cue(text):
        return False
    for clause in _clauses(text):
        if _has(clause, FINDING_MARKERS) and _conduct_cue(clause):
            return True
    return False


def is_generic_reference(value):
    """True when a value names an election only: an election word, a year and filler."""
    tokens = _plain(value).split()
    if not tokens or not any(token in ELECTION_WORDS for token in tokens):
        return False
    return all(token in ELECTION_WORDS or token in GENERIC_FILLERS or token.isdigit()
               for token in tokens)


# --- row validators -----------------------------------------------------------------------

def _location_row(row, source, diagnostics=None):
    if not isinstance(row, dict):
        raise ValueError("location row must be an object")
    unexpected = sorted(set(row) - {"mention", "quote", "role", "province"})
    if unexpected:
        raise ValueError("unexpected location fields: " + ", ".join(unexpected))
    mention = _text(row.get("mention"))
    quote = _quoted(row.get("quote"), source)
    if mention not in quote:
        raise ValueError("mention must be a verbatim part of its quote")
    role = row.get("role")
    if role not in ROLE_ORDER:
        raise ValueError("unknown geographic role: %r" % (role,))
    province = row.get("province") or ""
    if not isinstance(province, str):
        raise ValueError("province must be a string")
    if province and province not in quote:
        # The mention and its role stand on their own evidence; only the province claim does
        # not. Dropping the claim keeps a supported place - and lets the resolver attribute
        # the province with its own provenance - instead of discarding the whole row.
        _diag(diagnostics, "C4_PROVINCE_UNSUPPORTED", "locations",
              "province %r is not a verbatim part of its quote; the claim is dropped and "
              "the mention and role are kept" % province,
              mention=mention, province=province)
        province = ""
    return {"mention": mention, "quote": quote, "role": role, "province": province}


def _activity_row(row, source):
    if not isinstance(row, dict):
        raise ValueError("activity row must be an object")
    unexpected = sorted(set(row) - {"mention", "quote", "activity_type", "activity_quote"})
    if unexpected:
        raise ValueError("unexpected activity fields: " + ", ".join(unexpected))
    mention = _text(row.get("mention"))
    quote = _quoted(row.get("quote"), source)
    if mention not in quote:
        raise ValueError("activity mention must be a verbatim part of its quote")
    activity_type = row.get("activity_type")
    if activity_type not in ACTIVITY_TYPES:
        raise ValueError("unknown activity type: %r" % (activity_type,))
    detail = row.get("activity_quote")
    if not isinstance(detail, str) or detail not in quote or len(detail.strip()) < 8:
        raise ValueError("activity_quote must be a verbatim part of its quote")
    return {"mention": mention, "quote": quote, "activity_type": activity_type,
            "activity_quote": detail}


def _split_weekday(text):
    """(weekday, remainder) for a weekday-prefixed value, (weekday, None) for a weekday alone.

    ``Rabu, 20 Maret 2024`` is a weekday and a date; ``Selasa`` is a weekday and nothing
    else. An unrecognised first word is not a weekday, so the whole text is the remainder.
    """
    match = re.fullmatch(r"([A-Za-z']+)[,]?\s+(.+)", text)
    if match and match[1].casefold() in WEEKDAYS:
        return WEEKDAYS[match[1].casefold()], match[2]
    key = text.casefold()
    if key in WEEKDAYS and key not in WEEKDAY_ONLY_EXCLUDED:
        return WEEKDAYS[key], None
    return "", text


def _unbracketed(text):
    """The content of a remainder wrapped entirely in brackets, or "" when it is not one.

    ``Rabu (23/9/2026)`` states its date inside brackets. C3's parser reads the bare numeric
    form, so the brackets are removed here - C4-local, and only when they wrap the whole
    remainder, so no character of the date itself is ever dropped or reordered.
    """
    match = re.fullmatch(r"\((.+)\)", str(text or "").strip())
    return match[1].strip() if match else ""


def parse_c4_date(value, quote):
    """A source-verbatim date -> canonical fields, or None. Never invents a day.

    The calendar portion is C3's own parser, unchanged, so a form C3 reads is read here
    identically. This wrapper adds what C3 has no field for: an explicitly stated weekday,
    kept beside the calendar date, and a weekday-only reference, which has no calendar date
    at all. A weekday that contradicts its own date is recorded as inconsistent rather than
    repaired, because the source is what disagrees. A date written inside brackets
    (``Rabu (23/9/2026)``) is the same statement as its bare form: the brackets are removed
    and nothing else about the reading changes.
    """
    text = str(value or "").strip()
    if not text or not isinstance(quote, str) or text not in quote:
        return None
    weekday, rest = _split_weekday(text)
    if rest is None:
        return {"iso": "", "precision": "WEEKDAY", "weekday": weekday}
    parsed = parse_source_date(_unbracketed(rest) or rest, quote)
    if parsed is None:
        return None
    out = dict(parsed)
    if weekday:
        out["weekday"] = weekday
        if out["precision"] == "DAY":
            out["weekday_consistent"] = (
                WEEKDAY_ORDER[date.fromisoformat(out["iso"]).weekday()] == weekday)
    return out


def _date_row(row, source, diagnostics=None):
    if not isinstance(row, dict):
        raise ValueError("date row must be an object")
    unexpected = sorted(set(row) - {"value", "quote", "kind"})
    if unexpected:
        raise ValueError("unexpected date fields: " + ", ".join(unexpected))
    quote = _quoted(row.get("quote"), source)
    value = _text(row.get("value"))
    if value not in quote:
        raise ValueError("date value must be a verbatim part of its quote")
    kind = row.get("kind")
    if kind not in DATE_KINDS:
        raise ValueError("unknown date kind: %r" % (kind,))
    parsed = parse_c4_date(value, quote)
    if parsed is None:
        raise ValueError("date value is not a stated weekday, a day, a month with a year, "
                         "or a year: %r" % (value,))
    kept = {"value": value, "quote": quote, "kind": kind, **parsed}
    if kept.get("weekday_consistent") is False:
        _diag(diagnostics, "C4_DATE_WEEKDAY_MISMATCH", "dates",
              "the weekday the post states is not the weekday of the date it states; both "
              "are kept as written and the expression is not validated as consistent",
              value=value, iso=kept["iso"], weekday=kept["weekday"])
    return kept


def _anchor_row(row, source):
    """A typed anchor row. No length floor: the checks below judge it, not its character count."""
    if row is None:
        return None
    if not isinstance(row, dict):
        raise ValueError("event_anchor must be an object or null")
    unexpected = sorted(set(row) - {"value", "quote", "anchor_class", "reported_via"})
    if unexpected:
        raise ValueError("unexpected event_anchor fields: " + ", ".join(unexpected))
    quote = _quoted(row.get("quote"), source)
    value = _text(row.get("value"))
    if value not in quote:
        raise ValueError("event anchor value must be a verbatim part of its quote")
    anchor_class = row.get("anchor_class")
    if anchor_class not in ANCHORABLE_CLASSES:
        raise ValueError("unknown anchor class: %r" % (anchor_class,))
    reported_via = row.get("reported_via") or ""
    if not isinstance(reported_via, str):
        raise ValueError("reported_via must be a string")
    return {"value": value, "quote": quote, "anchor_class": anchor_class,
            "reported_via": reported_via}


# --- deterministic anchor checks -----------------------------------------------------------

def anchor_checks(anchor, activities):
    """Deterministic checks on one accepted anchor row, each with its own verdict.

    A FAIL rejects the anchor; a WARN keeps it and records what a reviewer should read.
    These checks are guards, not an understanding of the sentence.
    """
    checks = []

    def add(code, result, detail=""):
        checks.append({"code": code, "result": result, "detail": detail})

    value, quote = anchor["value"], anchor["quote"]
    anchor_class = anchor["anchor_class"]
    add("EXACT_SOURCE_SUPPORT", PASS,
        "the value is a verbatim part of its quote, and the quote is in the post")
    add("VALID_ANCHOR_CLASS",
        PASS if anchor_class in ANCHORABLE_CLASSES else FAIL, anchor_class)
    cue = _has(value, COMMUNICATION_CUES)
    add("NOT_A_COMMUNICATION_ACTIVITY", FAIL if cue else PASS,
        ("the anchor value names the reporting act: %r" % cue) if cue else "")
    if anchor_class == ALLEGED_CONDUCT:
        declared = _conduct_cue(value) or _physical_conduct_cue(value)
        if declared:
            add("CLASS_SUPPORTED_BY_EVIDENCE", PASS, "cue %r in the anchor value" % declared)
        else:
            quote_cue = _conduct_cue(quote) or _physical_conduct_cue(quote)
            add("CLASS_SUPPORTED_BY_EVIDENCE", WARN if quote_cue else FAIL,
                ("class cue %r appears only in the quote" % quote_cue) if quote_cue
                else "no %s cue in the anchor value or its quote" % anchor_class)
    elif anchor_class == FORMAL_ADMIN_EVENT and (
            _adjudicated_conduct(value)
            or _adjudicated_conduct(_sentence_containing(quote, value))):
        add("CLASS_SUPPORTED_BY_EVIDENCE", FAIL,
            "the anchor reports an adjudication of electoral conduct, not an "
            "administration event")
    else:
        declared = _has(value, CLASS_CUES[anchor_class])
        if declared:
            add("CLASS_SUPPORTED_BY_EVIDENCE", PASS, "cue %r in the anchor value" % declared)
        else:
            quote_cue = _has(quote, CLASS_CUES[anchor_class])
            add("CLASS_SUPPORTED_BY_EVIDENCE", WARN if quote_cue else FAIL,
                ("class cue %r appears only in the quote" % quote_cue) if quote_cue
                else "no %s cue in the anchor value or its quote" % anchor_class)
    generic = is_generic_reference(value)
    add("NOT_A_GENERIC_REFERENCE", FAIL if generic else PASS,
        "the anchor names an election only, with no event behind it" if generic else "")
    reported = anchor.get("reported_via") or ""
    mentions = {str(row.get("mention") or "") for row in activities or []}
    if reported:
        add("REPORTED_VIA_MATCHES_ACTIVITY", PASS if reported in mentions else FAIL,
            reported if reported in mentions
            else "reported_via %r is not a recorded activity mention" % reported)
    else:
        communication = [row for row in activities or []
                         if str(row.get("activity_type") or "") in COMMUNICATION_ACTIVITY_TYPES]
        add("REPORTED_VIA_MATCHES_ACTIVITY", WARN if communication else PASS,
            "a reporting activity is recorded but the anchor does not name it"
            if communication else "")
    return checks


def resolve_anchor(raw_anchor, raw_status, raw_note, activities, diagnostics=None):
    """(anchor, status, note, checks, rejected_row) for one answer's anchor block.

    An anchor that fails a deterministic check is never kept and never silently dropped:
    it comes back as ``rejected_row`` for ``rejected_unsupported``, the status becomes
    UNRESOLVED and every failing code is recorded.
    """
    note = (raw_note or "").strip()[:200] if isinstance(raw_note, str) else ""
    if raw_status not in ANCHOR_STATUSES:
        _diag(diagnostics, "C4_ANCHOR_STATUS_UNKNOWN", "anchor_status", repr(raw_status))
        raw_status = UNRESOLVED
    if raw_anchor is None:
        if raw_status == ANCHORED:
            _diag(diagnostics, "C4_ANCHOR_STATUS_CONTRADICTION", "anchor_status",
                  "ANCHORED with a null event_anchor")
            raw_status = NO_QUALIFYING
        return None, raw_status, note, [], None
    if raw_status == NO_QUALIFYING:
        _diag(diagnostics, "C4_ANCHOR_STATUS_CONTRADICTION", "anchor_status",
              "an anchor was given with NO_QUALIFYING_SUBSTANTIVE_EVENT")
    checks = anchor_checks(raw_anchor, activities)
    failed = [row["code"] for row in checks if row["result"] == FAIL]
    if failed:
        _diag(diagnostics, "C4_ANCHOR_REJECTED", "event_anchor",
              "deterministic anchor checks failed: " + ", ".join(failed),
              checks=failed, value=raw_anchor.get("value"),
              anchor_class=raw_anchor.get("anchor_class"))
        rejected = {"field": "event_anchor", "value": raw_anchor.get("value"),
                    "quote": raw_anchor.get("quote"),
                    "anchor_class": raw_anchor.get("anchor_class"),
                    "reason": "ANCHOR_CHECK_FAILED", "checks": failed}
        return None, UNRESOLVED, note or ("anchor rejected: " + ", ".join(failed)), \
            checks, rejected
    return raw_anchor, ANCHORED, note, checks, None


# --- date and role demotion ---------------------------------------------------------------

def demote_incident_dates(dates, anchor, diagnostics=None):
    """A date that is not the incident's date stops claiming to be one; the row is kept.

    The demotion is by evidence in the date's own quote (a statement, a court proceeding, a
    bare election reference) or by the anchor's class (a proposed action). It never invents
    a date and never deletes one.
    """
    out = []
    for row in dates:
        if row["kind"] != "INCIDENT_DATE":
            out.append(row)
            continue
        quote = row["quote"]
        cue = _has(quote, STATEMENT_DATE_CUES)
        if cue:
            out.append(dict(row, kind="STATEMENT_DATE", demoted_from="INCIDENT_DATE"))
            _diag(diagnostics, "C4_STATEMENT_DATE_AS_INCIDENT", "dates",
                  "a date quoted from a statement (%r) is not an incident date" % cue,
                  value=row["value"], kind="STATEMENT_DATE")
            continue
        cue = _has(quote, HEARING_CUES)
        if cue:
            out.append(dict(row, kind="HEARING_DATE", demoted_from="INCIDENT_DATE"))
            _diag(diagnostics, "C4_HEARING_DATE_AS_INCIDENT", "dates",
                  "a date quoted from a court proceeding (%r) is not an incident date" % cue,
                  value=row["value"], kind="HEARING_DATE")
            continue
        if is_generic_reference(row["value"]):
            out.append(dict(row, kind="OTHER_DATE", demoted_from="INCIDENT_DATE"))
            _diag(diagnostics, "C4_GENERIC_REFERENCE_DATE", "dates",
                  "a bare election reference is not an incident date",
                  value=row["value"], kind="OTHER_DATE")
            continue
        if anchor and anchor["anchor_class"] == PROPOSED_ACTION:
            out.append(dict(row, kind="OTHER_DATE", demoted_from="INCIDENT_DATE"))
            _diag(diagnostics, "C4_PROPOSED_ACTION_INCIDENT_DATE", "dates",
                  "a date attached to a proposed action dates the proposal, not an incident",
                  value=row["value"], kind="OTHER_DATE")
            continue
        out.append(row)
    return out


def supported_incident_dates(dates, diagnostics=None):
    """The incident dates that are sufficiently supported to be read as calendar dates.

    The model's own kind is never rewritten: a weekday-only INCIDENT_DATE, or one whose
    stated weekday contradicts its date, keeps its prediction in ``dates`` and is reported
    here as a warning. What it cannot do is reach ``incident_dates``, which is the derived
    field downstream code reads as the incident's calendar date.
    """
    out = []
    for row in dates:
        if row["kind"] != "INCIDENT_DATE":
            continue
        if row.get("precision") == "WEEKDAY":
            _diag(diagnostics, "C4_INCIDENT_DATE_UNSUPPORTED", "dates",
                  "a weekday alone is not a calendar incident date; the row is kept and its "
                  "kind is left as the answer gave it", value=row["value"],
                  reason="WEEKDAY_ONLY")
            continue
        if row.get("weekday_consistent") is False:
            _diag(diagnostics, "C4_INCIDENT_DATE_UNSUPPORTED", "dates",
                  "the stated weekday contradicts the parsed date, so the expression is not "
                  "validated as a consistent incident date", value=row["value"],
                  reason="WEEKDAY_MISMATCH")
            continue
        if not row.get("iso"):
            _diag(diagnostics, "C4_INCIDENT_DATE_UNSUPPORTED", "dates",
                  "the row carries no calendar date", value=row["value"], reason="NO_ISO")
            continue
        out.append(row)
    return out


def demote_incident_locations(locations, anchor, diagnostics=None):
    """A place a proposed action would affect is never an incident location."""
    if not anchor or anchor["anchor_class"] != PROPOSED_ACTION:
        return locations
    out = []
    for row in locations:
        if str(row.get("role") or "").upper() == "INCIDENT_LOCATION":
            out.append(dict(row, role="AFFECTED_LOCATION",
                            role_demoted_from="INCIDENT_LOCATION"))
            _diag(diagnostics, "C4_PROPOSED_ACTION_INCIDENT_LOCATION", "locations",
                  "a proposed action affects a place; it does not happen there",
                  mention=row.get("mention"))
        else:
            out.append(row)
    return out


# --- geographic evidence consistency ------------------------------------------------------

def _mention_sentence(source, mention):
    """The post sentence that carries a mention, so a minimal quote cannot hide its context."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", source or ""):
        if mention and mention in sentence:
            return sentence
    return ""


def _clause(sentence, mention):
    """The clause of a sentence that carries the mention. A tie is never read across one."""
    for part in re.split(CLAUSE_BREAKS, sentence or ""):
        if mention and mention in part:
            return part
    return ""


def _phrase_pattern(phrase):
    """A phrase as a whole-word pattern tolerant of punctuation and spacing."""
    return r"(?<!\w)" + r"\W+".join(re.escape(word) for word in phrase.split()) + r"(?!\w)"


def _tie_pattern(anchor, mention, locative_required):
    """One publisher-tie shape: the anchor, an optional locative verb, then the place."""
    middle = r"(?:\s+kami)?"
    if locative_required:
        middle += r"\s+(?:%s)" % "|".join(PUBLISHER_LOCATIVE_VERBS)
    middle += r"(?:\s+di)?"
    gap = r"(?:\s+[^\s]+){0,%d}\s*" % PUBLISHER_TIE_WINDOW
    return _phrase_pattern(anchor) + middle + gap + re.escape(mention)


def publisher_tie(source, mention):
    """True when the mention's own clause states that the publisher or the account is there.

    Two relations count, and both are statements about the publisher rather than publishing
    vocabulary near a place:

    * an office of the publisher, optionally followed by a locative verb, then the place -
      ``kantor redaksi kami berada di Jalan Wahid Hasyim, Jakarta Pusat``;
    * an explicit base relation - ``berbasis di Jakarta``, ``berkedudukan di Bandung``.

    Neither a bare ``kantor``, ``media`` or ``redaksi`` nor an institution's own office
    (``kantor Bawaslu Kota Bandung``) matches: the office phrase has to name the publisher's own
    office, and the place has to be what the statement locates.
    """
    if not source or not mention:
        return False
    patterns = [_tie_pattern(phrase, mention, False) for phrase in PUBLISHER_OFFICE_PHRASES]
    patterns += [_tie_pattern(phrase, mention, True) for phrase in PUBLISHER_QUALIFIED_OFFICES]
    patterns += [_tie_pattern(verb, mention, False) for verb in PUBLISHER_BASE_VERBS]
    # Every clause that names the place is read, not only the first: a post may name a city as
    # an institution's office early and state the account's base later, and the later statement
    # is still a tie. Each clause has to carry the tie on its own, so a clause break never
    # lends evidence to another clause.
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", source):
        clause = _clause(sentence, mention)
        if clause and any(re.search(pattern, clause, re.IGNORECASE) for pattern in patterns):
            return True
    return False


def _paragraph_prefix(source, position):
    """The text of the paragraph before ``position``, so a citation phrase can be found."""
    cut = max(source.rfind("\n", 0, position), source.rfind(". ", 0, position))
    return source[cut + 1:position]


def dateline_form(source, mention):
    """(form, scope) when the mention is a publication dateline, else ``("", "")``.

    A dateline is a bare place name that opens a paragraph or a sentence and is immediately
    followed by a separator: ``JAKARTA - ...``, ``JAKARTA. ...``, ``JAKARTA, KOMPAS.com - ...``.
    The position is read anywhere in the post, because a dateline often opens a later news
    section rather than the text itself. The comma form is accepted only when the mention is
    fully uppercase and opens a paragraph, since ``Jakarta, Bandung, dan Surabaya`` is a list.
    ``scope`` says whether a citation phrase marks the dateline as another outlet's.
    """
    if not source or not mention:
        return "", ""
    for separator, name in DATELINE_SEPARATORS:
        pattern = (r"(?:^|\n|[.!?]\s+|:\s+)\s*" + re.escape(mention) + r"\s*"
                   + re.escape(separator))
        for match in re.finditer(pattern, source):
            position = source.find(mention, match.start(), match.end())
            line_start = source.rfind("\n", 0, position) + 1
            if separator == "," and not (mention.isupper()
                                         and not source[line_start:position].strip()):
                continue
            prefix = _paragraph_prefix(source, position)
            scope = "SYNDICATED" if _has(prefix, SYNDICATION_CUES) else "POST"
            return name, scope
    return "", ""


def _named_subunit(sentence):
    """True when the sentence names a registry regency or city: a place inside a district."""
    return any(item["kind"] == "REGENCY" for item in _geo_matches(sentence))


def _nested_mentions(first, second):
    """True when one mention is the other with something added, e.g. a place and its office."""
    left, right = _plain(first), _plain(second)
    return bool(left and right and left != right and (left in right or right in left))


def geo_role_checks(locations, source):
    """Evidence-consistency findings for the reported geographic roles. Warning only.

    Every finding is a WARN and no role is changed: a check reports where the row's own
    evidence does not support the role the answer gave it, and leaves the decision to review.
    The checks are guards against the failures already seen, not an understanding of the
    sentence, so they neither demote a role nor promote a mention into an incident location.
    """
    checks = []

    def add(row, code, detail, **extra):
        finding = {"mention": row.get("mention"), "code": code, "result": WARN,
                   "detail": detail, "role_raw": row.get("role_raw") or row.get("role"),
                   "role": row.get("role")}
        finding.update(extra)
        checks.append(finding)

    for row in locations:
        role = str(row.get("role") or "").upper()
        mention = str(row.get("mention") or "")
        sentence = _mention_sentence(source, mention) or str(row.get("quote") or "")
        if role == "INCIDENT_LOCATION":
            cue = _has(mention, CONSTITUENCY_CUES) or _has(sentence, CONSTITUENCY_CUES)
            if cue and not _named_subunit(sentence):
                add(row, "CONSTITUENCY_AS_INCIDENT",
                    "an electoral constituency (%r) is given as the incident place, and the "
                    "sentence names no regency or city inside it" % cue)
            cue = _has(mention, JUDICIAL_VENUE_CUES)
            if cue:
                add(row, "VENUE_AS_INCIDENT",
                    "a judicial venue (%r) is given as the place of the underlying conduct"
                    % cue)
            cue = _has(mention, INSTITUTION_CUES)
            if cue:
                add(row, "INSTITUTION_AS_INCIDENT",
                    "an institution (%r) is given as the incident place" % cue)
        if role == "PUBLISHER":
            # Publisher evidence is a relation, so the vocabulary branch below never applies.
            # A place the post ties to the publisher or the account needs no finding; a dateline
            # with no tie is reported as a dateline, and any other unsupported publisher row
            # keeps the generic code. No role is changed either way.
            if not publisher_tie(source, mention):
                form, scope = dateline_form(source, mention)
                if form:
                    add(row, "DATELINE_AS_PUBLISHER",
                        "the mention is a publication dateline (%s) and its own clause states "
                        "no tie to the publisher or the account" % form,
                        dateline_form=form, dateline_scope=scope)
                else:
                    add(row, "ROLE_UNSUPPORTED",
                        "no publisher tie in the mention or in its own sentence")
            continue
        cues = ROLE_EVIDENCE_CUES.get(role) or ()
        if cues and not (_has(mention, cues) or _has(sentence, cues)):
            add(row, "ROLE_UNSUPPORTED",
                "no %s cue in the mention or in its own sentence" % role)
    for index, first in enumerate(locations):
        for second in locations[index + 1:]:
            roles = {str(first.get("role") or "").upper(),
                     str(second.get("role") or "").upper()}
            if "INCIDENT_LOCATION" not in roles or len(roles) < 2:
                continue
            if _nested_mentions(first.get("mention"), second.get("mention")):
                add(second, "ROLES_CONFLATED",
                    "the mentions %r and %r are nested and carry different roles"
                    % (first.get("mention"), second.get("mention")))
    return checks


def record_geo_checks(checks, diagnostics=None):
    """Record every finding as its own WARN, keeping the answer's role and the validated one.

    A finding may carry its own structured facts - the dateline form and scope, for instance -
    and they travel with the diagnostic so a review can weigh the evidence without the post.
    """
    for row in checks:
        extra = {key: value for key, value in row.items()
                 if key not in ("mention", "code", "result", "detail", "role_raw", "role")}
        _diag(diagnostics, "C4_GEO_" + row["code"], "locations", row["detail"],
              mention=row["mention"], check=row["code"], role_raw=row["role_raw"],
              role=row["role"], **extra)
    return checks


# --- context ------------------------------------------------------------------------------

def validate_context_c4(raw_context, source, tolerant=True, diagnostics=None):
    """Validate the C4 context block, check its anchor and derive its geography. Offline."""
    if not isinstance(raw_context, dict):
        raise ValueError("context must be an object")
    unexpected = sorted(set(raw_context) - {"locations", "activities", "dates", "event_anchor",
                                           "anchor_status", "anchor_note", "summary_en",
                                           "summary_id", "clues"})
    if unexpected:
        raise ValueError("unexpected context fields: " + ", ".join(unexpected))

    def keep(name, rows, limit, validator, code):
        if rows is None:
            rows = []
        if not isinstance(rows, list):
            raise ValueError("%s must be a list" % name)
        kept = []
        for row in rows[:limit]:
            try:
                kept.append(validator(row, source))
            except ValueError as exc:
                if not tolerant:
                    raise
                _diag(diagnostics, code, name, exc)
        if len(rows) > limit:
            _diag(diagnostics, code, name, "bounded at %d entries" % limit)
        return kept

    locations = keep("locations", raw_context.get("locations"), MAX_LOCATIONS,
                     lambda row, source: _location_row(row, source, diagnostics),
                     "C4_LOCATION_REJECTED")
    activities = keep("activities", raw_context.get("activities"), MAX_ACTIVITIES,
                      _activity_row, "C4_ACTIVITY_REJECTED")
    dates = keep("dates", raw_context.get("dates"), MAX_DATES,
                 lambda row, source: _date_row(row, source, diagnostics), "C4_DATE_REJECTED")

    status = raw_context.get("anchor_status")
    if status is None:
        if not tolerant:
            raise ValueError("anchor_status is required")
        _diag(diagnostics, "C4_ANCHOR_STATUS_MISSING", "anchor_status",
              "no anchor_status; derived from the anchor the answer gave")
        status = ANCHORED if raw_context.get("event_anchor") else NO_QUALIFYING
    try:
        raw_anchor = _anchor_row(raw_context.get("event_anchor"), source)
    except ValueError as exc:
        if not tolerant:
            raise
        _diag(diagnostics, "C4_ANCHOR_REJECTED", "event_anchor", exc)
        raw_anchor = None
        status = UNRESOLVED
    anchor, status, note, checks, rejected_anchor = resolve_anchor(
        raw_anchor, status, raw_context.get("anchor_note"), activities, diagnostics)

    # The answer's own role is kept beside the validated one, so a rule that later changes a
    # role can never hide what the model actually said.
    locations = [dict(row, role_raw=row["role"]) for row in locations]
    locations = demote_incident_locations(locations, anchor, diagnostics)
    dates = demote_incident_dates(dates, anchor, diagnostics)
    geo_checks = record_geo_checks(geo_role_checks(locations, source), diagnostics)

    clues = raw_context.get("clues") or []
    if not isinstance(clues, list) or len(clues) > MAX_CLUES:
        raise ValueError("Too many retrieval clues")
    kept_clues = []
    for clue in clues:
        try:
            if not isinstance(clue, dict) or set(clue) != {"kind", "quote", "question"}:
                raise ValueError("clue needs exactly kind, quote and question")
            if clue["kind"] not in CLUE_TYPES:
                raise ValueError("Unknown retrieval clue kind")
            _quoted(clue["quote"], source)
            _text(clue["question"], 400)
        except ValueError as exc:
            if not tolerant:
                raise
            _diag(diagnostics, "C4_CLUE_REJECTED", "clues", exc)
            continue
        if clue not in kept_clues:
            kept_clues.append(clue)
    context = {"locations": locations, "activities": activities, "dates": dates,
               "incident_dates": supported_incident_dates(dates, diagnostics),
               "event_anchor": anchor, "anchor_status": status, "anchor_note": note,
               "anchor_checks": checks,
               "anchor_checks_version": ANCHOR_CHECKS_VERSION,
               "date_checks_version": DATE_CHECKS_VERSION,
               "geo_checks": geo_checks,
               "geo_checks_version": GEO_CHECKS_VERSION,
               "summary_en": _text(raw_context.get("summary_en"), 800),
               "summary_id": _text(raw_context.get("summary_id"), 800),
               "clues": kept_clues,
               "geography": attribute_geography(locations, source)}
    if rejected_anchor:
        context["rejected_unsupported"] = [rejected_anchor]
    return context


def reject_out_of_scope_context(context, relevance, source, diagnostics=None):
    """An electorally irrelevant post cannot report an electoral event (C3 parity).

    The places, dates and anchor are moved, not deleted: each keeps its value and quote
    under ``rejected_unsupported``, and the anchor status becomes
    NO_QUALIFYING_SUBSTANTIVE_EVENT with the reason recorded.
    """
    if relevance != "IRRELEVANT":
        return context
    rejected = list(context.get("rejected_unsupported") or [])
    for row in context.get("locations") or []:
        rejected.append({"field": "locations", "value": row.get("mention"),
                         "quote": row.get("quote"), "role": row.get("role"),
                         "reason": "POST_OUT_OF_ELECTORAL_SCOPE"})
    for row in context.get("dates") or []:
        rejected.append({"field": "dates", "value": row.get("value"),
                         "quote": row.get("quote"), "kind": row.get("kind"),
                         "reason": "POST_OUT_OF_ELECTORAL_SCOPE"})
    if context.get("event_anchor"):
        anchor = context["event_anchor"]
        rejected.append({"field": "event_anchor", "value": anchor.get("value"),
                         "quote": anchor.get("quote"),
                         "anchor_class": anchor.get("anchor_class"),
                         "reason": "POST_OUT_OF_ELECTORAL_SCOPE"})
    if not rejected:
        return context
    context = dict(context, locations=[], dates=[], incident_dates=[], event_anchor=None,
                   anchor_status=NO_QUALIFYING,
                   anchor_note="post is outside electoral scope",
                   anchor_checks=[{"code": "OUT_OF_ELECTORAL_SCOPE", "result": REJECTED,
                                   "detail": "no anchor survives an irrelevant post"}],
                   geo_checks=[], geography=attribute_geography([], source),
                   rejected_unsupported=rejected)
    _diag(diagnostics, "C4_CONTEXT_REJECTED_OUT_OF_SCOPE", "context",
          "; ".join(sorted({str(item["field"]) for item in rejected})))
    return context


def validate_phase1_c4(parsed, source, cache=None, diagnostics=None, answers=None):
    """Expand a C4 wire answer, validate it and derive its geography. Offline only.

    ``answers`` is an optional out-parameter: when a dict is supplied it is filled with the
    twelve validated criterion answers (state, both reasons and the exact source quote), which
    the assessment block itself keeps only as states. Nothing about the returned record changes,
    so every stored answer keeps its shape.
    """
    diagnostics = diagnostics if diagnostics is not None else []
    canonical = expand_c4(parsed, diagnostics)
    assessment = validate_phase1(canonical["assessment"], source, True, diagnostics)
    if answers is not None:
        answers.update({code: dict(value) for code, value in
                        canonical["assessment"]["relevance"].items()})
    context = validate_context_c4(canonical["context"], source, True, diagnostics)
    context = reject_out_of_scope_context(
        context, (assessment.get("relevance") or {}).get("relevance"), source, diagnostics)
    identity = getattr(cache, "identity", ("", ""))
    return {"status": "DRAFT_OFFLINE_ONLY", "active": False, "contract": WIRE_CONTRACT,
            "assessment": assessment, "context": context,
            "registry_version": identity[0], "registry_digest": identity[1],
            "publication_allowed": False, "phase2_plan": None, "phase2_enabled": False}
