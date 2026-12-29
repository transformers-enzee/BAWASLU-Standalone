"""Two C4 reference limitations, asserted rather than assumed. Offline; no provider.

**V5-028.** The source-supported substantive matter is a reported access limitation: Bawaslu
says KPU did not give it access to verify a candidate's education requirement. The anchor note
names "a candidate verification" as a FORMAL_ELECTORAL_ADMIN_EVENT, so the reference chose that
class - but the post reports that the verification was *prevented*, so nothing was completed.
These tests pin the current, correct refusal and the reason no existing class fits, so a later
"just add `memverifikasi` as a cue" change has to break a test that says why it must not.

**V5-140.** The post's only geographic signal is the concatenated hashtag
``#BawasluGunungkidul``. The resolver reads a bare ``Gunungkidul`` as Kabupaten Gunungkidul,
DI Yogyakarta, and reads the hashtag itself as no place at all. The reference keeps the split
name; these tests record what each form resolves to, which is what makes a miss on that field
readable as a hashtag-splitting difference instead of a geography error.
"""
import pytest

from app import assessment_context_c4_20261225 as c4
from app import benchmark_private_20261229 as benchmark
from app.geography_resolution_20261225 import post_provinces, resolve_place

# The tracked V5 file is a public manifest: keys, strata and fingerprints only. The post text
# this file reads lives in the restricted private benchmark store, and there is no public copy
# to fall back to, so a checkout without the store skips the module.
try:
    DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)
BY_KEY = {str(test["key"]): test for test in DATASET["tests"]}

SUMMARY = {"summary_en": "Fixture summary.", "summary_id": "Ringkasan fixture."}
V5_028_VALUE = ("pihaknya tidak diberi akses oleh Komisi Pemilihan Umum (KPU) untuk "
                "memverifikasi syarat pendidikan Gibran Rakabuming Raka sebagai calon wakil "
                "presiden (cawapres)")


def post(key):
    return BY_KEY[key]["snapshot"]["text_content"]


def validated(post_text, value, anchor_class, quote=None):
    row = {"value": value, "quote": quote or post_text, "anchor_class": anchor_class,
           "reported_via": ""}
    diagnostics = []
    context = c4.validate_context_c4(
        {"locations": [], "activities": [], "dates": [], "event_anchor": row,
         "anchor_status": "ANCHORED", "anchor_note": "limit probe", **SUMMARY},
        post_text, True, diagnostics)
    return context, diagnostics


def class_check(context):
    return next(row for row in context["anchor_checks"]
                if row["code"] == "CLASS_SUPPORTED_BY_EVIDENCE")


# --- V5-028: the reported access limitation ------------------------------------------------

def test_the_reported_access_limitation_is_verbatim_in_its_post():
    assert V5_028_VALUE in post("V5-028")


def test_the_reported_access_limitation_is_refused_as_a_formal_administration_event():
    """Correct refusal: the post says the verification did not happen, so it cannot be one."""
    context, diagnostics = validated(post("V5-028"), V5_028_VALUE,
                                     "FORMAL_ELECTORAL_ADMIN_EVENT")
    assert context["event_anchor"] is None
    assert context["anchor_status"] == "UNRESOLVED"
    assert class_check(context)["result"] == "FAIL"
    assert "C4_ANCHOR_REJECTED" in {row["code"] for row in diagnostics}


def test_the_verification_verb_is_deliberately_not_a_formal_cue():
    """The sentence says ``memverifikasi``; the formal vocabulary knows only ``verifikasi``.

    Adding the verb as a broad cue is exactly what must not happen: it would let a denied
    verification be accepted as a completed formal administration event.
    """
    assert c4._has(V5_028_VALUE, c4.CLASS_CUES["FORMAL_ELECTORAL_ADMIN_EVENT"]) == ""
    assert "memverifikasi" in V5_028_VALUE
    assert c4._has("verifikasi syarat pendidikan", c4.CLASS_CUES["FORMAL_ELECTORAL_ADMIN_EVENT"]) \
        == "verifikasi"
    assert "memverifikasi" not in c4.CLASS_CUES["FORMAL_ELECTORAL_ADMIN_EVENT"]


def test_the_anchor_note_already_promises_the_class_the_post_cannot_support():
    """The gap is the taxonomy, not the prompt's wording: a *completed* verification is formal."""
    assert "candidate verification" in c4.ANCHOR_NOTE
    assert "has not happened" in c4.ANCHOR_NOTE


def test_no_existing_class_accepts_the_matter_on_its_own_evidence():
    """Every class but one refuses it; the one that accepts it does so on an institution name."""
    accepted = {}
    for anchor_class in c4.ANCHORABLE_CLASSES:
        context, _ = validated(post("V5-028"), V5_028_VALUE, anchor_class)
        accepted[anchor_class] = context["event_anchor"] is not None
    assert accepted == {"PROPOSED_ELECTORAL_ACTION": False,
                        "FORMAL_ELECTORAL_ADMIN_EVENT": False,
                        "NAMED_ELECTORAL_EVENT_REFERENCE": True,
                        "REPORTED_ALLEGED_CONDUCT": False}


def test_the_one_accepted_class_rests_on_the_institutions_own_name():
    """``Komisi Pemilihan Umum`` is not an electoral event reference; the cue list cannot tell."""
    assert c4._has(V5_028_VALUE, c4.CLASS_CUES["NAMED_ELECTORAL_EVENT_REFERENCE"]) == "pemilihan"
    assert "Komisi Pemilihan Umum" in V5_028_VALUE
    assert c4.is_generic_reference("Pemilihan Umum") is True


def test_a_completed_verification_and_a_denied_one_are_not_the_same_sentence():
    """The distinction the proposal has to preserve, stated as two different posts."""
    performed = ("Bawaslu Kabupaten Sleman telah melakukan verifikasi syarat pendidikan seluruh "
                 "calon pada Selasa.")
    assert c4._has(performed, c4.CLASS_CUES["FORMAL_ELECTORAL_ADMIN_EVENT"]) == "verifikasi"
    denied = ("Bawaslu Kabupaten Sleman tidak diberi akses oleh KPU untuk melakukan verifikasi "
              "syarat pendidikan seluruh calon.")
    assert "tidak" in denied
    # The cue is present in both sentences: a cue list cannot tell a completed verification from
    # a denied one, which is why the class decision here is semantic and is not made by a cue.
    assert c4._has(denied, c4.CLASS_CUES["FORMAL_ELECTORAL_ADMIN_EVENT"]) == "verifikasi"


# --- V5-140: the concatenated hashtag ------------------------------------------------------

def test_the_hashtag_place_name_is_read_only_when_the_mention_is_the_place():
    text = post("V5-140")
    assert "#BawasluGunungkidul" in text
    split = resolve_place("Gunungkidul", text, "")
    assert (split["province_code"], split["regency_city_code"]) == ("34", "34.03")
    assert split["basis"] == "REGISTRY_DERIVED"


def test_the_hashtag_itself_resolves_to_no_place():
    text = post("V5-140")
    for mention in ("#BawasluGunungkidul", "BawasluGunungkidul"):
        resolved = resolve_place(mention, text, "")
        assert resolved["province_code"] == ""
        assert resolved["basis"] == "UNKNOWN"


def test_the_post_establishes_no_province_without_a_split_mention():
    """Nothing else in the post names a place, so a hashtag-only answer scores no province."""
    assert post_provinces(post("V5-140")) == []


def test_the_reference_keeps_the_split_name_and_no_role_is_invented():
    """The limitation is reported, not repaired: the reference is not rewritten to the engine."""
    assert "Gunungkidul" in post("V5-140")
    assert "BawasluGunungkidul" in post("V5-140")
    # MENTION_ONLY is the role the proposal records; the checks add nothing for it.
    assert "MENTION_ONLY" in c4.GEO_NOTE
    assert "MENTION_ONLY" not in c4.ROLE_EVIDENCE_CUES
