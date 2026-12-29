"""The C4 conduct-class correction: what the anchor checks now accept, and what they refuse.

Synthetic fixtures and the frozen V5-079 anchor. Every case here exercises the deterministic
validator only - no provider is called, so nothing in this file is evidence about model
accuracy. The validator accepts or rejects the class a model chose; it never chooses one.
"""
import pytest

from app import assessment_context_c4_20261225 as c4
from app import benchmark_private_20261229 as benchmark

# The tracked V5 file is a public manifest: keys, strata and fingerprints only. The frozen
# V5-079 post and its reference answer live in the restricted private benchmark store, and
# there is no public copy to fall back to, so a checkout without the store skips the module.
try:
    DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
    FROZEN_V5_079 = benchmark.artifact_json(
        "review/ground_truth/V5-079_durable_ground_truth.json")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)

SUMMARY = {"summary_en": "Synthetic fixture summary.",
           "summary_id": "Ringkasan fixture sintetis."}


def anchor(value, quote, anchor_class="REPORTED_ALLEGED_CONDUCT"):
    return {"value": value, "quote": quote, "anchor_class": anchor_class, "reported_via": ""}


def validated(post, row):
    diagnostics = []
    context = c4.validate_context_c4(
        {"locations": [], "activities": [], "dates": [], "event_anchor": row,
         "anchor_status": "ANCHORED", "anchor_note": "fixture", **SUMMARY},
        post, True, diagnostics)
    return context, diagnostics


def class_check(context):
    return next(row for row in context["anchor_checks"]
                if row["code"] == "CLASS_SUPPORTED_BY_EVIDENCE")


# --- the frozen V5-079 anchor -------------------------------------------------------------

def frozen():
    """The frozen V5-079 reference answer and the post it describes, both from the store."""
    expected = FROZEN_V5_079["frozen_record"]["expected"]
    post = next(t for t in DATASET["tests"]
                if t["key"] == "V5-079")["snapshot"]["text_content"]
    return expected, post


def test_the_frozen_v5_079_conduct_anchor_is_now_representable():
    """The reference anchor, quoted from its own adjudication paragraph, is accepted.

    This is the validator defect the offline calibration found: the class was right, the
    quote was verbatim, and the cue list could not see the verb "melanggar".
    """
    expected, post = frozen()
    value = expected["event_anchor_value"]
    quote = next(part for part in post.split("\n\n") if value in part)
    context, diagnostics = validated(post, anchor(value, quote))
    assert context["event_anchor"] is not None
    assert context["event_anchor"]["anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    assert context["anchor_status"] == "ANCHORED"
    assert class_check(context)["result"] == "PASS"
    assert "C4_ANCHOR_REJECTED" not in {item["code"] for item in diagnostics}


def test_the_frozen_anchor_is_still_refused_as_a_formal_administration_event():
    """The reference sentence is conduct, so the formal class cannot be supported by it."""
    expected, post = frozen()
    value = expected["event_anchor_value"]
    quote = next(part for part in post.split("\n\n") if value in part)
    context, _ = validated(post, anchor(value, quote, "FORMAL_ELECTORAL_ADMIN_EVENT"))
    assert context["event_anchor"] is None
    assert context["anchor_status"] == "UNRESOLVED"
    assert class_check(context)["result"] == "FAIL"
    assert "adjudication of electoral conduct" in class_check(context)["detail"]


def test_the_mislabelled_formal_model_output_remains_rejected():
    """V5-079's actual answer ("KPU terbukti melakukan pelanggaran", FORMAL) is still refused.

    The correction makes the right label viable; it does not rescue the wrong one, so the
    canary score does not move.
    """
    _, post = frozen()
    quote = post.split("\n\n")[0]
    context, _ = validated(post, anchor("KPU terbukti melakukan pelanggaran", quote,
                                        "FORMAL_ELECTORAL_ADMIN_EVENT"))
    assert context["event_anchor"] is None
    assert context["anchor_status"] == "UNRESOLVED"
    assert context["rejected_unsupported"][0]["value"] == "KPU terbukti melakukan pelanggaran"


# --- adjudicated wrongdoing is representable ----------------------------------------------

def test_a_formally_reported_administrative_violation_is_conduct():
    post = ("Majelis Sidang Bawaslu Kota Bandung memutuskan terlapor terbukti melanggar tata "
            "cara prosedur pelaksanaan rekapitulasi suara.")
    context, _ = validated(post, anchor(
        "terlapor terbukti melanggar tata cara prosedur pelaksanaan rekapitulasi suara", post))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"
    # A value that carries the conduct verb but no electoral scope of its own is kept, and
    # the check says the class rests on the quote rather than on the anchor value.
    narrow, _ = validated(post, anchor("terlapor terbukti melanggar tata cara prosedur", post))
    assert narrow["event_anchor"] is not None
    assert class_check(narrow)["result"] == "WARN"


def test_conduct_named_in_the_adjudicative_sentence_counts():
    """The conduct verb is the one the adjudication itself uses, not a nearby allegation."""
    post = ("Majelis Sidang Bawaslu memutuskan bahwa perbuatan terlapor yang "
            "menggelembungkan suara Partai Golkar terbukti.")
    value = "perbuatan terlapor yang menggelembungkan suara Partai Golkar"
    context, _ = validated(post, anchor(value, post))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"


def test_an_emphatic_affirmative_is_not_a_denial():
    """'tidak hanya melanggar' asserts the violation; it does not deny it."""
    post = ("Majelis menilai terlapor tidak hanya melanggar prosedur rekapitulasi suara, "
            "tetapi juga mengabaikan keberatan saksi.")
    value = "tidak hanya melanggar prosedur rekapitulasi suara"
    context, _ = validated(post, anchor(value, post))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"


def test_a_mixed_paragraph_keeps_the_affirmative_assertion():
    """One clause denies a violation, the next reports one: the reported one is the evidence."""
    post = ("Majelis menyatakan terlapor tidak terbukti melakukan pelanggaran. Namun, laporan "
            "masyarakat menyebut adanya penggelembungan suara di dapil Jawa Timur VI.")
    value = "penggelembungan suara di dapil Jawa Timur VI"
    context, _ = validated(post, anchor(value, post))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"


def test_a_press_conference_reporting_alleged_misconduct_is_conduct():
    post = ("Dalam jumpa pers, Bawaslu Kota Bandung menyampaikan dugaan politik uang di "
            "Kecamatan Coblong.")
    context, _ = validated(post, anchor(
        "dugaan politik uang", "Bawaslu Kota Bandung menyampaikan dugaan politik uang di "
                               "Kecamatan Coblong"))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"


# --- what must still be refused ------------------------------------------------------------

def test_a_negated_finding_is_not_conduct():
    post = "Majelis menyatakan terlapor tidak terbukti melakukan pelanggaran."
    value = "terlapor tidak terbukti melakukan pelanggaran"
    context, _ = validated(post, anchor(value, post))
    assert context["event_anchor"] is None
    assert context["anchor_status"] == "UNRESOLVED"
    assert class_check(context)["result"] == "FAIL"


def test_a_negated_finding_does_not_count_even_with_the_noun_cue():
    """'tidak terbukti melakukan pelanggaran' carries the noun cue; negation still refuses it."""
    assert c4._conduct_cue("terlapor tidak terbukti melakukan pelanggaran") == ""
    assert c4._conduct_cue("terlapor terbukti melakukan pelanggaran") == "pelanggaran"


def test_unrelated_misconduct_is_not_electoral_conduct_on_the_verb_alone():
    post = "Pengendara melanggar lalu lintas di Jalan Sudirman pada Selasa."
    context, _ = validated(post, anchor("melanggar lalu lintas", post))
    assert context["event_anchor"] is None
    assert class_check(context)["result"] == "FAIL"


def test_a_decision_that_finds_nothing_about_conduct_is_not_conduct():
    post = ("Bawaslu Kota Bogor memutuskan laporan tidak dapat ditindaklanjuti karena tidak "
            "memenuhi syarat formil.")
    value = "memutuskan laporan tidak dapat ditindaklanjuti"
    context, _ = validated(post, anchor(value, post))
    assert context["event_anchor"] is None
    assert class_check(context)["result"] == "FAIL"


def test_an_unsupported_allegation_is_refused():
    post = "Bawaslu Kota Bogor menerima laporan masyarakat pada Selasa."
    context, _ = validated(post, anchor("laporan masyarakat",
                                       "Bawaslu Kota Bogor menerima laporan masyarakat"))
    assert context["event_anchor"] is None
    assert class_check(context)["result"] == "FAIL"


def test_an_anchor_with_no_source_evidence_is_refused_and_recorded():
    post = "Bawaslu Kota Bogor menerima laporan dugaan pelanggaran."
    context, diagnostics = validated(post, anchor("dugaan pelanggaran di Kota Bogor",
                                                  "Bawaslu Kota Bogor menerima laporan "
                                                  "dugaan pelanggaran"))
    assert context["event_anchor"] is None
    assert context["anchor_status"] == "UNRESOLVED"
    assert "C4_ANCHOR_REJECTED" in {item["code"] for item in diagnostics}


# --- the bribery and corruption nouns ------------------------------------------------------

def test_a_base_form_bribery_noun_is_conduct_inside_electoral_scope():
    """``suap`` is what ``penyuapan`` is built from; the cue list knew only the long form."""
    post = ("Ia ditangkap KPK dalam kasus suap sengketa Pilkada dan akhirnya dijatuhi hukuman "
            "penjara seumur hidup.")
    value = "kasus suap sengketa Pilkada"
    context, _ = validated(post, anchor(value, post))
    assert context["event_anchor"] is not None
    assert context["anchor_status"] == "ANCHORED"
    assert class_check(context)["result"] == "PASS"
    assert c4._conduct_cue(value) == "suap"


def test_corruption_named_as_a_case_is_conduct_inside_electoral_scope():
    post = ("Akil Mochtar menjadi salah satu contoh pejabat yang berakhir tragis akibat "
            "perkara korupsi terkait sengketa Pilkada.")
    value = "perkara korupsi terkait sengketa Pilkada"
    context, _ = validated(post, anchor(value, post))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"
    assert c4._conduct_cue(value) == "korupsi"


def test_the_bribery_noun_without_electoral_scope_is_not_electoral_conduct():
    """The electoral-context requirement is unchanged: a harbour bribe is not a C4 anchor."""
    post = "Polisi menangkap pelaku suap di pelabuhan pada Selasa."
    context, _ = validated(post, anchor("pelaku suap di pelabuhan", post))
    assert context["event_anchor"] is None
    assert class_check(context)["result"] == "FAIL"
    assert c4._conduct_cue("pelaku suap di pelabuhan") == ""


def test_a_seminar_about_corruption_is_not_a_report_of_conduct():
    """A topic clause names conduct without reporting it, even beside an election word."""
    post = ("Bawaslu Kabupaten Semarang menggelar seminar korupsi dan integritas pemilu pada "
            "Selasa.")
    context, _ = validated(post, anchor("seminar korupsi dan integritas pemilu", post))
    assert context["event_anchor"] is None
    assert class_check(context)["result"] == "FAIL"
    assert c4._conduct_cue("seminar korupsi dan integritas pemilu") == ""


def test_a_negated_bribery_noun_is_not_conduct():
    assert c4._conduct_cue("tidak ada suap dalam Pilkada") == ""
    # "tidak hanya suap" asserts the bribe; it does not deny it.
    assert c4._conduct_cue("tidak hanya suap, tetapi juga intimidasi dalam Pilkada") == "suap"


def test_a_judicial_finding_of_bribery_is_conduct_and_not_formal_administration():
    """A reported finding is conduct; it is never a completed administration event."""
    post = "Majelis menyatakan terdakwa terbukti melakukan suap dalam sengketa Pilkada."
    value = "terbukti melakukan suap dalam sengketa Pilkada"
    conduct, _ = validated(post, anchor(value, post))
    assert conduct["event_anchor"] is not None
    assert class_check(conduct)["result"] == "PASS"
    formal, _ = validated(post, anchor(value, post, "FORMAL_ELECTORAL_ADMIN_EVENT"))
    assert formal["event_anchor"] is None
    assert class_check(formal)["result"] == "FAIL"
    assert "adjudication of electoral conduct" in class_check(formal)["detail"]


# --- the formal class ---------------------------------------------------------------------

def test_a_genuine_formal_event_survives_a_nearby_allegation():
    """The exclusion reads the anchor and its own sentence, not the whole paragraph."""
    post = ("KPU menetapkan hasil rekapitulasi penghitungan suara tingkat nasional dalam "
            "rapat pleno terbuka. Sementara itu, Bawaslu menerima laporan dugaan pelanggaran "
            "di Kota Bogor.")
    value = "menetapkan hasil rekapitulasi penghitungan suara"
    context, _ = validated(post, anchor(value, post, "FORMAL_ELECTORAL_ADMIN_EVENT"))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"


def test_a_formal_event_without_wrongdoing_is_untouched():
    post = ("KPU menetapkan hasil rekapitulasi penghitungan suara tingkat nasional dalam "
            "rapat pleno terbuka.")
    value = "menetapkan hasil rekapitulasi penghitungan suara"
    context, _ = validated(post, anchor(value, post, "FORMAL_ELECTORAL_ADMIN_EVENT"))
    assert context["event_anchor"] is not None
    assert class_check(context)["result"] == "PASS"
    assert not c4._adjudicated_conduct(value)


# --- the checks are versioned -------------------------------------------------------------

def test_the_checks_version_is_recorded_with_every_result():
    assert c4.identifiers()["anchor_checks"] == c4.ANCHOR_CHECKS_VERSION
    post = "Bawaslu Kota Bogor menerima laporan dugaan pelanggaran."
    context, _ = validated(post, anchor("dugaan pelanggaran", post))
    assert context["anchor_checks_version"] == c4.ANCHOR_CHECKS_VERSION


def test_the_prompt_schema_and_reference_identifiers_are_unchanged():
    assert c4.identifiers()["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert c4.identifiers()["anchor_vocabulary"] == "C4_EVENT_ANCHOR_20261225_1"
    assert c4.identifiers()["contract"] == "LAYER1_20261225_COMPACT_5"
    assert sorted(c4.ANCHORABLE_CLASSES) == sorted(
        c4.wire_schema()["properties"]["context"]["properties"]["event_anchor"]
        ["anyOf"][0]["properties"]["anchor_class"]["enum"])
