"""Deterministic guard against silently clearing an explicit cue.

The AI layers are not deterministic: the same post can come back flagged in one
run and cleared in the next. This guard never decides that a violation exists
and never promotes a type to POSSIBLE. It only refuses to let an explicit,
textual cue be cleared without review: when the source carries a cue pattern
for a violation the layer marked as having no indication, the state is raised
to NEEDS_CONTEXT, which routes the post to a human instead of auto-clearing it.
"""
import re

# (cue pattern, required accompanying election context)
CUES = {
    "V01": (r"hoaks?|hoax|disinformasi|berita bohong",
            r"beredar|viral|video|foto|surat|klaim"),
    "V08": (r"amplop|uang|uang tunai|serangan fajar|politik uang",
            r"syarat|memilih|pilih|ktp|nyoblos|suara|paslon|caket|tps"),
    "V09": (r"bansos|bantuan sosial|bantuan pemerintah", r"kampanye|paslon|pilih|dukung"),
    "V10": (r"fasilitas negara|kendaraan dinas|mobil dinas|anggaran negara", r"kampanye|paslon|dukung"),
    "V21": (r"ancaman|mengancam|intimidasi|diancam|kekerasan", r"pemilih|warga|memilih|pilih|suara|tps"),
}

CLEARED_STATES = ("NO_INDICATION", "NOT_APPLICABLE")


def _matches(text, patterns):
    return all(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def cue_matches(post):
    """Violation ids whose cue pattern is explicit in the source text."""
    text = str(post or "")
    return sorted(code for code, patterns in CUES.items()
                  if all(re.search(pattern, text, re.IGNORECASE) for pattern in patterns))


def escalate(screening, post):
    """Raise a cleared state to NEEDS_CONTEXT when the text carries its cue."""
    states = dict(screening or {})
    raised = []
    for code in cue_matches(post):
        if states.get(code) in ("NO_INDICATION", "NOT_APPLICABLE"):
            states[code] = "NEEDS_CONTEXT"
            raised.append(code)
    return states, raised
