"""Select the requested comparison from literal cited observations."""

import re
from . import quantitative as q
from .contract import charts, message

WANT_ORIGINS = re.compile(
    r"\b(?:temuan|findings?)\b.*\b(?:laporan|reports?)\b|\b(?:laporan|reports?)\b.*\b(?:temuan|findings?)\b",
    re.I | re.S,
)
VISUAL = re.compile(
    r"\b(?:charts?|graphs?|plot|compare|comparing|comparison|grafik|diagram|carta|banding\w*)\b",
    re.I,
)


def intake_candidates(sources):
    results = []
    for source in sources:
        for pair in q.INTAKE.finditer(source["excerpt"]):
            # Retain record-local provenance, never a cutoff from another paragraph.
            values = [int(v.replace(",", "").replace(".", "")) for v in pair.groups()]
            results.append(dict(source=source["id"], pair=values, quote=pair[0]))
    return results


def select(question, groups, sources, blocks, lang):
    if not (VISUAL.search(question) and WANT_ORIGINS.search(question)):
        return groups, ""
    options = []
    for c in intake_candidates(sources):
        text = " ".join(b["text"] for b in blocks if c["source"] in b["refs"])
        if not set(c["pair"]) <= q.totals_in(text) or not WANT_ORIGINS.search(text):
            continue
        if re.search(
            r"conflicting intake|disputed intake|conflicting totals|bertentangan|bercanggah",
            text,
            re.I,
        ):
            continue
        if c["pair"] not in [x["pair"] for x in options]:
            options.append(c)
    if len(options) != 1:
        # Never substitute an unrelated figure for the requested comparison.
        relevant = [
            g
            for g in groups
            if len(g["points"]) >= 2
            and WANT_ORIGINS.search(" ".join(p["label"] for p in g["points"]))
        ]
        return relevant, "" if relevant else "requested_comparison_unavailable"
    c = options[0]
    common = dict(
        metric=message(lang, "Intake by origin", "Asal kasus", "Asal kes"),
        unit=message(lang, "cases", "kasus", "kes"),
        population=message(
            lang,
            "Same cited intake",
            "Intake dari sumber yang sama",
            "Penerimaan daripada sumber yang sama",
        ),
        period=message(lang, "Cited source snapshot", "Data sumber", "Data sumber"),
        kind="category",
    )
    points = [
        dict(common, source=c["source"], quote=c["quote"], label=label, value=value)
        for label, value in zip(("Temuan", "Laporan"), c["pair"])
    ]
    verified = charts(points, sources)
    if verified and len(verified[0]["points"]) == 2:
        verified[0]["partition"] = True
        return verified, "requested_comparison"
    return [], "requested_comparison_unavailable"


def inference_error(block, sources):
    """Reject the reported count-only inference even if model review accepts it."""
    cited = [s for s in sources if s["id"] in block["refs"]]
    if not intake_candidates(cited):
        return ""
    for sentence in re.split(r"(?<=[.!?])\s+|\n", block["text"]):
        reason_claim = re.search(
            r"(?:unregistered|not registered|non.registration|excluded|tidak diregistrasi).{0,120}(?:due to|because|owing to|lack|insufficient|karena)",
            sentence,
            re.I,
        )
        if reason_claim and not re.search(
            r"cannot|unknown|not (?:known|established|provided)|does not (?:explain|establish)|tidak diketahui",
            sentence,
            re.I,
        ):
            if re.search(
                r"formal|material|evidence|bukti|syarat", sentence, re.I
            ) and not any(
                re.search(
                    r"formal|formil|materi[ai]l|evidence|bukti|syarat|tidak memenuhi",
                    source["excerpt"],
                    re.I,
                )
                for source in cited
            ):
                return "The cited record gives registration counts, not reasons. Remove the unsupported explanation for non-registration, including hedges such as often or may. Say that the reasons require a case-level breakdown."
        if re.search(
            r"cannot|can.t|does not|do not|not establish|no evidence|unsupported|unjustified|unfounded|not (?:fully |directly |necessarily )?supported|not (?:fully )?established|tidak|belum|bukan|insufficient|unproven",
            sentence,
            re.I,
        ):
            continue
        if re.search(
            r"robust (?:supervision|oversight|but selective|process)|(?:supervision|oversight|process).{0,35}robust\b|effective filtering|relies? (?:heavily )?on|reliance on|dependence on|strong public participation|pengawasan efektif|pengawasan.*kuat",
            sentence,
            re.I,
        ):
            if not re.search(
                r"robust|effective filtering|pengawasan efektif",
                " ".join(s["excerpt"] for s in cited),
                re.I,
            ):
                return "Counts alone do not establish effective supervision, institutional reliance or strong public participation. Report only the composition. Verify causes and operational need before recommending deployment or reporting-channel changes."
        if re.search(
            r"(?:many|most|banyak|sebagian besar)\s+(?:of the\s+)?(?:laporan|public reports|reports)\b.{0,80}(?:filtered out|unregistered|not registered|lack|tidak diregistrasi)",
            sentence,
            re.I,
        ) or re.search(r"laporan.{0,45}filtered out", sentence, re.I):
            if not any(
                re.search(
                    q.COUNT
                    + r"\s+(?:laporan|public reports)\s+(?:were |are |yang )?(?:not registered|unregistered|tidak diregistrasi)",
                    s["excerpt"],
                    re.I,
                )
                for s in cited
            ):
                return "Combined registration statuses do not establish the number or reason for excluded laporan. Require an origin-by-status breakdown."
    return ""
