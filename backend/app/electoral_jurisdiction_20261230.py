"""Which election a post is about, and whether BAWASLU's mandate reaches it.

Generic electoral vocabulary is not jurisdiction. A village election (Pilkades), a constitutional
succession in the MPR, a general political discussion and a criminal allegation against a public
figure all use words that look electoral, and treating any of them as a BAWASLU matter would
expand the institution's jurisdiction by vocabulary alone.

This module classifies the post into one of six jurisdictions from explicit markers, records the
markers it read, and states the mandate that follows:

* ``PEMILU`` and ``PILKADA`` - supervisory mandate, so electoral criteria and R03 categories can
  apply;
* ``PILKADES`` - a village election with its own procedures and its own oversight; BAWASLU has no
  operational jurisdiction over the event, and an R03 electoral-violation category is not applied
  to it. A post about BAWASLU's *institutional* position on Pilkades is still institutional
  relevance, which the BR criteria capture on their own evidence;
* ``CONSTITUTIONAL_SUCCESSION`` - an appointment or succession through a constitutional body, not
  an election BAWASLU supervises;
* ``GENERAL_POLITICS`` - political discussion with no election at its centre;
* ``NON_ELECTORAL_CRIME`` - a criminal allegation involving public figures but not an electoral
  act;
* ``UNKNOWN`` - the post does not say enough to classify, so no jurisdiction is asserted.

``BAWASLU_JURISDICTION_20261230_1``.
"""
import re

JURISDICTION_VERSION = "BAWASLU_JURISDICTION_20261230_1"

PEMILU = "PEMILU"
PILKADA = "PILKADA"
PILKADES = "PILKADES"
CONSTITUTIONAL_SUCCESSION = "CONSTITUTIONAL_SUCCESSION"
GENERAL_POLITICS = "GENERAL_POLITICS"
NON_ELECTORAL_CRIME = "NON_ELECTORAL_CRIME"
UNKNOWN = "UNKNOWN"

JURISDICTIONS = (PEMILU, PILKADA, PILKADES, CONSTITUTIONAL_SUCCESSION, GENERAL_POLITICS,
                 NON_ELECTORAL_CRIME, UNKNOWN)

SUPERVISORY = "SUPERVISORY"
COORDINATION_ONLY = "COORDINATION_ONLY"
NONE = "NONE"
UNDETERMINED_MANDATE = "UNDETERMINED"

MANDATE = {PEMILU: SUPERVISORY, PILKADA: SUPERVISORY, PILKADES: COORDINATION_ONLY,
           CONSTITUTIONAL_SUCCESSION: NONE, GENERAL_POLITICS: NONE, NON_ELECTORAL_CRIME: NONE,
           UNKNOWN: UNDETERMINED_MANDATE}

# Markers are explicit, multi-word where a single word would be ambiguous. Each one names the
# institution or the event, not a generic political word.
MARKERS = {
    PILKADES: (r"pilkades", r"pemilihan kepala desa", r"pemilihan desa", r"pemilihan kades",
               r"pemilihan lurah", r"badan permusyawaratan desa", r"\bbpd\b"),
    PEMILU: (r"\bpemilu\b", r"pemilihan umum", r"pilpres", r"pileg", r"pemilihan presiden",
             r"pemilihan legislatif", r"\bpkpu\b", r"\bkpu\b", r"\bdpt\b", r"\btps\b",
             r"pemungutan suara", r"surat suara", r"penghitungan suara", r"rekapitulasi suara"),
    PILKADA: (r"pilkada", r"pemilihan gubernur", r"pemilihan bupati", r"pemilihan walikota",
              r"pemilihan wali kota", r"pemilihan kepala daerah", r"\bkpud\b"),
    CONSTITUTIONAL_SUCCESSION: (r"\bmpr\b", r"majelis permusyawaratan rakyat", r"sidang paripurna",
                                r"kekosongan (kursi|jabatan)", r"wakil presiden pengganti",
                                r"calon wakil presiden pengganti", r"suksesi",
                                r"pelantikan presiden", r"pelantikan wakil presiden",
                                r"pengisian jabatan"),
    NON_ELECTORAL_CRIME: (r"\bkpk\b", r"korupsi", r"penyadapan", r"makar", r"tersangka",
                          r"penyidikan", r"kejaksaan", r"pidana", r"kasus dugaan korupsi",
                          r"diperiksa sebagai saksi"),
    GENERAL_POLITICS: (r"karier politik", r"elektabilitas", r"survei politik", r"koalisi partai",
                       r"partai politik", r"politik nasional"),
}

# When two jurisdictions score the same, the narrower event wins: a post that names Pilkades is
# about Pilkades even if it also mentions a party or a president.
PRECEDENCE = (PILKADES, CONSTITUTIONAL_SUCCESSION, PEMILU, PILKADA, NON_ELECTORAL_CRIME,
              GENERAL_POLITICS)

_COMPILED = {name: [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
             for name, patterns in MARKERS.items()}

# A sentence-level anchor, used by the criterion rules to require that an electoral statement is
# actually about an election rather than merely containing an electoral word.
ANCHOR = [re.compile(pattern, re.IGNORECASE)
          for pattern in (r"\bpemilu\b", r"\bpilkada\b", r"pemilihan umum", r"pemilihan kepala daerah",
                          r"pemungutan suara", r"\btps\b", r"\bkpu\b", r"\bkpud\b", r"\bpkpu\b",
                          r"surat suara", r"penghitungan suara", r"rekapitulasi")]

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def sentences(text):
    return [part.strip() for part in SENTENCE_SPLIT.split(text or "") if part.strip()]


def markers(text):
    """Every jurisdiction's own markers that the post actually carries, with one quote each."""
    found = {}
    for name, patterns in _COMPILED.items():
        hits = []
        for pattern in patterns:
            match = pattern.search(text or "")
            if match:
                hits.append({"marker": match.group(0).lower(),
                             "quote": _clause(text, match)})
        if hits:
            found[name] = hits
    return found


def _clause(text, match):
    start = max(0, match.start() - 70)
    end = min(len(text or ""), match.end() + 110)
    excerpt = " ".join((text or "")[start:end].split())
    if start > 0:
        excerpt = "…" + excerpt
    if end < len(text or ""):
        excerpt = excerpt + "…"
    return excerpt


def classify(text):
    """The post's jurisdiction, the markers that decided it, and the mandate that follows."""
    found = markers(text)
    scores = {name: len(hits) for name, hits in found.items()}
    ranked = sorted(scores.items(), key=lambda item: (-item[1], PRECEDENCE.index(item[0])))
    if not ranked or ranked[0][1] == 0:
        return {"version": JURISDICTION_VERSION, "primary": UNKNOWN, "mandate": UNDETERMINED_MANDATE,
                "in_bawaslu_scope": None, "r03_applicable": None, "markers": {},
                "evidence": [], "identified": False,
                "note": "the post carries no jurisdiction marker this rule recognises"}
    primary = ranked[0][0]
    competing = [name for name, score in ranked[1:] if score == ranked[0][1]]
    mandate = MANDATE[primary]
    return {
        "version": JURISDICTION_VERSION, "primary": primary, "mandate": mandate,
        "in_bawaslu_scope": mandate == SUPERVISORY,
        "r03_applicable": mandate == SUPERVISORY,
        "markers": {name: [hit["marker"] for hit in hits] for name, hits in found.items()},
        "evidence": [hit["quote"] for hit in found[primary][:2]],
        "identified": True,
        "competing": competing,
        "tie_broken_by_precedence": bool(competing),
        "note": _NOTE[primary],
    }


_NOTE = {
    PEMILU: "an election BAWASLU supervises, so electoral criteria and R03 categories can apply",
    PILKADA: "a regional election BAWASLU supervises, so electoral criteria and R03 categories "
             "can apply",
    PILKADES: "a village election with its own procedures and oversight; BAWASLU has no "
              "operational jurisdiction over the event, so no R03 category is applied to it",
    CONSTITUTIONAL_SUCCESSION: "an appointment or succession through a constitutional body, not "
                               "an election BAWASLU supervises",
    GENERAL_POLITICS: "political discussion with no election at its centre",
    NON_ELECTORAL_CRIME: "a criminal matter involving public figures, not an electoral act",
    UNKNOWN: "the post does not say enough to classify",
}


def electoral_scope(text):
    """True, False or None (undetermined) for the post's electoral mandate."""
    result = classify(text)
    return result["in_bawaslu_scope"]


__all__ = ["JURISDICTION_VERSION", "PEMILU", "PILKADA", "PILKADES", "CONSTITUTIONAL_SUCCESSION",
           "GENERAL_POLITICS", "NON_ELECTORAL_CRIME", "UNKNOWN", "JURISDICTIONS", "SUPERVISORY",
           "COORDINATION_ONLY", "NONE", "UNDETERMINED_MANDATE", "MANDATE", "MARKERS", "PRECEDENCE",
           "ANCHOR", "sentences", "markers", "classify", "electoral_scope"]
