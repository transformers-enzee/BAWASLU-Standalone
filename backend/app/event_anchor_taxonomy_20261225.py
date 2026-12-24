"""Event-anchor taxonomy: the five classes a C3 ``context.event_anchor`` can belong to.

Diagnosis and offline regression only. **Nothing here is wired into a frozen contract**:
C3 keeps ``LAYER1_PROMPT_20261225_7`` / ``LAYER1_20261225_COMPACT_4`` exactly as recorded,
and this module never validates, rewrites or rejects a stored answer. It answers one
question for a reviewer - *what kind of thing did the model anchor?* - so an anchor that
names the reporting activity instead of the electoral matter is visible as such.

The classes follow the V4-01 review note:

``SUBSTANTIVE_ELECTORAL_MATTER``
    The electoral event or matter itself: a repeat-vote recommendation, a vote count, a
    voter-list determination, a candidate verification.
``REPORTING_OR_COMMUNICATION_ACTIVITY``
    The act of telling someone about it: a press conference, a press release, a statement
    to media, an interview. Reporting an event is never the event.
``INSTITUTIONAL_ADMINISTRATIVE_ACTIVITY``
    The institution's own housekeeping: a coordination meeting, a plenary, a briefing, an
    inauguration, a memorandum signing.
``ALLEGED_INCIDENT_OR_CONDUCT``
    A specific act the post reports or alleges: an alleged campaign violation, money
    politics, intimidation. Reported as alleged, never as established.
``GENERIC_ELECTORAL_REFERENCE``
    A general mention of elections or democracy with no event behind it: a future election
    year, a lament about standards, a slogan.

Classification is a deterministic cue lookup over the anchor's own value (and, only when
the value carries no cue at all, over its quote). It is a review aid, not a judgement of
model quality: a cue list cannot decide every sentence, and an ``UNCLASSIFIED`` result says
exactly that.
"""
import re
import unicodedata

VERSION = "EVENT_ANCHOR_TAXONOMY_20261225_1"

SUBSTANTIVE_EVENT = "SUBSTANTIVE_ELECTORAL_MATTER"
REPORTING_ACTIVITY = "REPORTING_OR_COMMUNICATION_ACTIVITY"
INSTITUTIONAL_ACTIVITY = "INSTITUTIONAL_ADMINISTRATIVE_ACTIVITY"
ALLEGED_CONDUCT = "ALLEGED_INCIDENT_OR_CONDUCT"
GENERIC_REFERENCE = "GENERIC_ELECTORAL_REFERENCE"
NO_ANCHOR = "NO_ANCHOR"
UNCLASSIFIED = "UNCLASSIFIED"

CLASSES = (SUBSTANTIVE_EVENT, REPORTING_ACTIVITY, INSTITUTIONAL_ACTIVITY,
           ALLEGED_CONDUCT, GENERIC_REFERENCE)

# Classes that name a real event or matter and may legitimately serve as the anchor. A
# meeting or a plenary is the event when it is all the post reports; the press conference
# that reports an event is not, and a generic electoral reference names no event at all.
ANCHORABLE_CLASSES = (SUBSTANTIVE_EVENT, ALLEGED_CONDUCT, INSTITUTIONAL_ACTIVITY)

# Ordered: a specific act outranks the meeting it was discussed at, and a reporting
# activity outranks the administrative housekeeping it belongs to.
CUES = (
    (ALLEGED_CONDUCT, ("dugaan", "diduga", "terduga", "dituduh", "dilaporkan",
                       "politik uang", "money politics", "serangan fajar", "intimidasi",
                       "kecurangan", "penggelembungan", "penyuapan", "gratifikasi",
                       "pelanggaran", "alleged", "bribery")),
    (REPORTING_ACTIVITY, ("jumpa pers", "konferensi pers", "siaran pers", "keterangan pers",
                          "rilis pers", "jumpa media", "pernyataan pers", "press release",
                          "press conference", "wawancara", "interview", "kepada media",
                          "keterangan kepada wartawan")),
    (INSTITUTIONAL_ACTIVITY, ("rapat", "pleno", "koordinasi", "sosialisasi", "bimtek",
                              "bimbingan teknis", "pelantikan", "penandatanganan", "mou",
                              "apel", "audiensi", "kunjungan kerja", "supervisi",
                              "monitoring dan evaluasi", "penguatan kapasitas",
                              "meeting", "briefing")),
    (SUBSTANTIVE_EVENT, ("pemungutan suara ulang", "psu", "penghitungan suara",
                         "perhitungan suara", "rekapitulasi", "penetapan", "dpt",
                         "daftar pemilih", "pencalonan", "verifikasi", "syarat calon",
                         "sengketa", "saran perbaikan", "rekomendasi", "putusan",
                         "hasil pemilu", "tempat pemungutan suara", "tps")),
    (GENERIC_REFERENCE, ("pemilu", "pemilihan umum", "eleksi", "demokrasi", "election",
                         "partisipasi", "hak pilih")),
)


def _plain(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC",
                                                                str(value or "")).casefold()))


def _first_cue(text, cues):
    for cue in cues:
        if cue in text:
            return cue
    return ""


def _classify_text(text):
    """(class, matched cue) for one normalised text, with no quote fallback."""
    for name, cues in CUES:
        cue = _first_cue(text, cues)
        if cue:
            return name, cue
    return UNCLASSIFIED, ""


def diagnose(value, quote=""):
    """Classify an anchor value, with the cue that decided it and the quote's own class.

    ``class`` comes from the anchor value first, because the value is what the anchor
    names; the quote is consulted only when the value itself carries no cue. ``quote_class``
    is always reported, so a value and its surrounding sentence can be compared.
    """
    text = _plain(value)
    quote_class, quote_cue = _classify_text(_plain(quote))
    if not text:
        return {"version": VERSION, "class": NO_ANCHOR, "matched_cue": "",
                "basis": "VALUE_EMPTY", "quote_class": quote_class,
                "anchorable": False}
    name, cue = _classify_text(text)
    if name != UNCLASSIFIED:
        return {"version": VERSION, "class": name, "matched_cue": cue,
                "basis": "VALUE", "quote_class": quote_class,
                "anchorable": name in ANCHORABLE_CLASSES}
    if quote_cue:
        return {"version": VERSION, "class": quote_class, "matched_cue": quote_cue,
                "basis": "QUOTE", "quote_class": quote_class,
                "anchorable": quote_class in ANCHORABLE_CLASSES}
    return {"version": VERSION, "class": UNCLASSIFIED, "matched_cue": "",
            "basis": "NO_CUE", "quote_class": quote_class, "anchorable": False}


def classify(value, quote=""):
    return diagnose(value, quote)["class"]


def is_reporting_activity(value, quote=""):
    """True when the anchor names the act of reporting rather than the event reported."""
    return classify(value, quote) == REPORTING_ACTIVITY


def describe():
    """The taxonomy itself, for a reviewer or a report."""
    return {"version": VERSION, "classes": list(CLASSES),
            "anchorable_classes": list(ANCHORABLE_CLASSES),
            "cues": {name: list(cues) for name, cues in CUES},
            "note": "A cue list is a review aid, not a model-accuracy measure."}
