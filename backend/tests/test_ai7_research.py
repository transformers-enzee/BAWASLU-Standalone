"""Offline acceptance probes with fixed evidence. No public/provider requests."""

import asyncio
import io
import json
from pathlib import Path
from types import SimpleNamespace
import time
from uuid import uuid4
import pytest
from app.ai7 import engine, reader, research, contract

PACK = json.loads(
    (Path(__file__).parents[2] / "docs/ai7/AI-7-Acceptance.json").read_text()
)
CASES = {c["id"]: c for c in PACK["cases"]}


def req(q, **kw):
    return contract.Request(id=uuid4(), chat_id=uuid4(), question=q, **kw)


@pytest.mark.parametrize(
    "case,lang",
    [
        ("RESEARCH-01", "Indonesian"),
        ("LANG-01", "English"),
        ("LANG-02", "English"),
        ("LEGAL-01", "Indonesian"),
    ],
)
def test_pack_languages(case, lang):
    assert contract.language(CASES[case]["turns"][0]) == lang
    assert contract.language("Show trends in Indonesia") == "English"
    assert contract.language("What happened in Malaysia?") == "English"
    assert contract.language("Explain in Bahasa Indonesia") == "Indonesian"
    assert contract.language("Why?", "Malay") == "English"


@pytest.mark.parametrize("index", [1, 10, 50])
def test_bounded_prior_context(index):
    prior = [{"question": str(i), "blocks": [], "sources": []} for i in range(index)]
    q = req(CASES["RESEARCH-04"]["turns"][1])
    assert len(engine.context(prior, q, "follow")) <= 3
    assert engine.intent(req("Explain option two."), prior) == "follow"
    assert (
        engine.intent(req("Now write a limerick about a sleepy cat."), prior)
        == "direct"
    )
    assert engine.context(prior, req("Now write a limerick"), "direct") == []
    assert engine.intent(req("Explain photosynthesis."), prior) == "research"
    assert engine.intent(req("Compare the latest evidence."), prior) == "research"
    assert engine.intent(req("Summarize the previous answer"), prior) == "transform"


def test_no_public_leaks():
    f = PACK["fixtures"]["DOC"]
    private = [{"excerpt": f["private"]["D1"], "title": "Office policy"}]
    version = uuid4()
    q = CASES["SOURCE-01"]["turns"][0]
    for unsafe in f["restricted_canaries"] + ["INT-852", "someone@example.org", q, ""]:
        assert not engine.public_query(
            req(q, source="documents_web", versions=[version], public_query=unsafe),
            [],
            private,
        )
    safe = f["allowed_public_query"]
    assert (
        engine.public_query(
            req(q, source="documents_web", versions=[version], public_query=safe),
            [],
            private,
        )
        == safe
    )
    for source in ["radar", "documents"]:
        assert not engine.public_query(
            req(
                q,
                source=source,
                versions=[version] if source == "documents" else [],
                public_query=safe,
            ),
            [],
            private,
        )
    assert not engine.public_query(req("Private file contents"), [], private)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://127.0.0.1",
        "https://user:secret@example.org",
        "https://localhost/",
        "https://[::1]",
    ],
)
def test_bad_links(url):
    with pytest.raises(ValueError):
        asyncio.run(reader.read(url))


def test_gap_round_is_targeted_and_bounded(monkeypatch):
    storm = PACK["fixtures"]["STORM"]
    calls = []

    async def discover(provider, query, i):
        calls.append(query)
        return (
            ["https://example.org/1", "https://example.org/fail"]
            if not i
            else ["https://example.org/1", "https://example.org/2"]
        )

    async def page(url, q):
        if url.endswith("fail"):
            raise ValueError
        return dict(
            excerpt=storm["initial"]["S1"]
            if url.endswith("1")
            else storm["gap_search"]["S2"],
            url=url,
        )

    async def coverage(*args, **kwargs):
        return {"query": "South Coast clinic field report"}

    monkeypatch.setattr(research, "discover", discover)
    monkeypatch.setattr(reader, "read", page)
    provider = SimpleNamespace(trace={"timings": {}}, call=coverage)
    for _ in range(5):
        trail = []
        pages = asyncio.run(
            research.research(
                provider, CASES["RESEARCH-02"]["turns"][0], True, trail, 5
            )
        )
        assert len(trail) == 2 and calls[-1] == "South Coast clinic field report"
        assert len(pages) == 2 and "shuttle" in pages[1]["excerpt"]
        assert trail[0]["pages"][1]["status"] == "UNREAD"
    assert len(calls) == 10


def test_review_rejects_contradiction_keeps_supported_context():
    calls = []

    async def call(stage, system, packet, **kwargs):
        calls.append(stage)
        if stage.startswith("review"):
            return dict(accepted=[0], complete=False, issues=["Unsupported decision"])
        return dict(
            blocks=[
                dict(text="A complaint was received.", refs=["L01"]),
                dict(text="An official was sanctioned.", refs=["L01"]),
            ]
        )

    p = SimpleNamespace(call=call, deadline=time.monotonic() + 50)
    packet = dict(
        question=CASES["LEGAL-02"]["turns"][0],
        language="English",
        requires_evidence=True,
        evidence=[
            dict(id="L01", excerpt="A complaint was received. Decision pending.")
        ],
    )
    a = asyncio.run(engine.compose(p, packet))
    assert calls == ["author", "review0", "correction", "review1"]
    assert (
        a["coverage"] == "partial"
        and len(a["blocks"]) == 1
        and "sanctioned" not in a["blocks"][0]["text"]
    )


def test_review_outage_fails_closed():
    async def call(stage, *args, **kw):
        if stage.startswith("review"):
            raise research.ProviderError("UNAVAILABLE")
        return {"blocks": [{"text": "A decision", "refs": ["A01"]}]}

    p = SimpleNamespace(call=call, deadline=time.monotonic() + 50)
    with pytest.raises(research.ProviderError):
        asyncio.run(
            engine.compose(
                p,
                dict(
                    question="What was the final decision?",
                    language="English",
                    requires_evidence=True,
                    evidence=[dict(id="A01", excerpt="Complaint only")],
                ),
            )
        )


def test_short_wrong_language_correction():
    calls = []

    async def call(stage, *args, **kwargs):
        calls.append(stage)
        return {
            "blocks": [
                {
                    "text": "Laporan tersebut harus diperiksa oleh petugas."
                    if stage == "author"
                    else "The officer must review the report.",
                    "refs": [],
                }
            ]
        }

    p = SimpleNamespace(call=call, deadline=time.monotonic() + 50)
    out = asyncio.run(
        engine.compose(
            p,
            dict(
                question="Translate the report.",
                language="English",
                requires_evidence=False,
                evidence=[],
            ),
        )
    )
    assert out["blocks"][0]["text"].startswith("The officer") and len(calls) == 2


def test_cancel_stalled_public_request(monkeypatch):
    cancelled = []

    async def stalled(*args):
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.append(True)

    monkeypatch.setattr(research, "discover", stalled)
    trail = []
    assert not asyncio.run(
        research.research(None, "Public weather report", False, trail, 0.02)
    )
    assert cancelled and trail[0]["failure"] == "TIME_LIMIT"


def test_document_formats_and_scan():
    from reportlab.pdfgen.canvas import Canvas
    from docx import Document

    b = io.BytesIO()
    doc = Document()
    doc.add_paragraph("Board review")
    doc.save(b)
    assert "Board review" in str(asyncio.run(reader.parse("notes.docx", b.getvalue())))
    for readable in [True, False]:
        b = io.BytesIO()
        c = Canvas(b)
        if readable:
            c.drawString(60, 500, "First page")
        c.showPage()
        c.save()
        if readable:
            assert "page 1" in str(asyncio.run(reader.parse("notes.pdf", b.getvalue())))
        else:
            with pytest.raises(ValueError):
                asyncio.run(reader.parse("scan.pdf", b.getvalue()))


def test_measures_cohorts_conflict_and_changes():
    def p(label, n, metric="Reports", pop="North", unit="count", kind="time"):
        return dict(
            label=label,
            source="REG",
            period="Q1",
            value=n,
            quote=f"{label} {n}",
            metric=metric,
            population=pop,
            unit=unit,
            kind=kind,
        )

    def view(*points):
        return contract.charts(
            list(points), [dict(id="REG", excerpt=" ".join(m["quote"] for m in points))]
        )

    jan = p("January", 120)
    mar = p("March", 60)
    assert view(jan, mar)[0]["kind"] == "bar"
    assert view(jan, mar, p("March", 64)) == []
    changed = view(jan, p("February", 90), p("March", 150))[0]
    assert [v["value"] for v in changed["points"]] == [120, 90, 150]
    different = view(jan, mar, p("Q1", 15, "Decisions", "South"))
    assert len(different) == 2 and different[1]["kind"] == "figure"
    assert (
        view(p("Online", 40, kind="category"), p("In person", 20, kind="category"))[0][
            "kind"
        ]
        == "bar"
    )
    assert not view(p("Share", 128, unit="%"))
    assert not view(p("Pasal", 16), p("Pasal", 36))
    assert not view(dict(jan, quote="January 1200"))
    assert not contract.charts([jan], [dict(id="REG", excerpt="January 140")])


def test_long_reference_chain_stops_at_three():
    prior = [dict(id=str(i), reference=str(i - 1)) for i in range(50)]
    assert engine.context(prior, req("Why?"), "follow") == prior[-3:]
    prior[-1]["reference"] = None
    assert engine.context(prior, req("Why?"), "follow") == prior[-1:]


def test_reuse_and_language_change_with_no_new_topic():
    history = [dict(mode="research", id="prior", sources=[dict(id="R1")])]
    for q in CASES["LANG-03"]["turns"][1:]:
        assert engine.intent(req(q), history) in {"follow", "transform"}
    assert engine.intent(req("Summarize how volcanoes form."), history) == "research"
    assert engine.intent(req("Why do volcanoes erupt?"), history) == "research"
    assert engine.intent(req("What does ‘resilience’ mean?"), history) == "direct"
    assert (
        engine.intent(req("Translate 'selamat pagi' into English."), history)
        == "direct"
    )
    assert (
        engine.intent(
            req("Describe the latest weather in Jakarta.", mode="operational"), history
        )
        == "research"
    )


def test_explicit_calendar_and_changed_evidence():
    from app.ai7.observations import calendars, eligible_calendars

    for end, pct in [(60, -50), (150, 25)]:
        source = dict(
            id="N",
            title="Office",
            excerpt=PACK["fixtures"]["REG"]["read"]["R1"].replace(
                "March 60", f"March {end}"
            ),
        )
        rows = calendars([source], "English")
        assert rows[0]["percent"] == pct
        blocks = [dict(text=f"120, 90 and {end}.", refs=["N"])]
        points = eligible_calendars(rows, blocks)
        assert contract.charts(points, [source])[0]["kind"] == "line"
        assert not eligible_calendars(
            rows, [dict(text="Reports declined.", refs=["N"])]
        )
        assert not eligible_calendars(rows, [dict(blocks[0], refs=["U"])])
    s = dict(
        id="W",
        title="District",
        excerpt="2025 supply. Parcels received in January 11, February missing, March 21.",
    )
    row = calendars([s], "Malay")[0]
    assert row["missing"] == ["Februari"] and row["points"][1]["label"] == "Mac"
    assert contract.charts(row["points"], [s])[0]["kind"] == "bar"
    assert not calendars(
        [
            dict(
                s,
                excerpt="The record dates were January 11, February 12, March 21, 2025.",
            )
        ],
        "English",
    )


def test_legislation_is_versioned_and_requires_public_source():
    from app.ai7 import catalog

    turns = CASES["LEGAL-01"]["turns"]
    for question in turns[:2]:
        records = catalog.sources(question)
        assert records and all(
            r["primary"] and r["url"].startswith("https://") for r in records
        )
        text = " ".join(row["excerpt"] for row in records)
        assert all(f"Pasal {k} " in text for k in range(1, 65))
        assert "Hari adalah hari kerja" in text
        assert "Formulir Model B.7" in text and "Formulir Model B.13" in text
    assert not catalog.sources("Perbawaslu nomor 22 tahun 2022")
    assert not catalog.sources("Perbawaslu nomor 7 tahun 2018")
    assert not catalog.sources(CASES["RESEARCH-01"]["turns"][0])
    assert engine.public_query(req(turns[1], source="radar"), [], []) == ""


def test_grouped_points_cannot_quote_rejected_blocks():
    from app.ai7.observations import reviewed_points

    series = dict(
        metric="Count",
        unit="items",
        population="office",
        period="2025",
        kind="time",
        points=[
            [0, "a", "May", 7, "May 7"],
            [1, "b", "June", 6, "June 6"],
            [0, "b", "June", 6, "June 6"],
        ],
    )
    points = list(
        reviewed_points({"series": [series]}, {0}, [dict(refs=["a"]), dict(refs=["b"])])
    )
    assert len(points) == 1 and points[0]["value"] == 7


def test_recommendation_reuses_prior_evidence():
    assert (
        engine.intent(req(CASES["RESEARCH-04"]["turns"][1]), [dict(mode="research")])
        == "follow"
    )


def test_count_fallback_and_disputed_numbers():
    from app.ai7.observations import supported_points

    s = dict(
        id="W",
        title="Registry",
        excerpt="City Q2 2024 register. 18 closed applications.",
    )
    b = dict(text="There were 18 closed applications.", refs=["W"])
    points = supported_points([], [], [s], [b], "English")
    assert contract.charts(points, [s])[0]["kind"] == "figure"
    assert not supported_points(
        [],
        [],
        [dict(s, excerpt="Article 18 closed applications. Q2 2024.")],
        [b],
        "English",
    )
    assert not supported_points(
        points,
        [],
        [s],
        [dict(b, text="The sources disagree about the count.")],
        "English",
    )
    assert not supported_points(
        [], [], [s], [dict(b, text="The record is incomplete.")], "English"
    )


def test_source_display_survives_reference_cleanup():
    blocks = engine.normalize(
        {
            "blocks": [
                dict(
                    text="According to S123456789, a device synced.",
                    refs=["S123456789"],
                )
            ]
        },
        {"S123456789"},
        {"S123456789": "Field audit"},
    )
    assert "Field audit" in blocks[0]["text"] and blocks[0]["refs"] == ["S123456789"]


def test_public_scope_discovery_is_parallel_and_balanced():
    recorded = []

    async def backend(stage, system, packet, **kwargs):
        recorded.append((stage, packet))
        if stage == "scope":
            return dict(
                scope="Two neighboring jurisdictions",
                queries=["Region A news", "Region B news", "person@example.org"],
            )
        return [
            dict(
                type="web_search_call",
                status="completed",
                action=dict(
                    sources=[
                        dict(url=f"https://example.org/{stage}/{i}") for i in range(3)
                    ]
                ),
            )
        ]

    provider = SimpleNamespace(call=backend, parallel_search=True, trace={})
    urls = asyncio.run(research.discover(provider, "Compare regional damage", 0))
    assert len(recorded) == 3
    assert "parallel0" in urls[0] and "parallel1" in urls[1]
    assert provider.subqueries == ["Region A news", "Region B news"]


def test_malformed_group_cannot_hide_a_literal_single_statistic():
    from app.ai7.observations import supported_points

    s = dict(id="W", title="Agency", excerpt="Annual 2024 report. 34 closed files.")
    b = dict(text="The agency recorded 34 closed files.", refs=["W"])
    malformed = dict(source="W", unit="", kind="single", value=34)
    data = supported_points([malformed], [], [s], [b], "English")
    assert contract.charts(data, [s])[0]["points"][0]["value"] == 34


def test_adjacent_chunks_preserve_exact_quotes():
    passage = "a" * 895 + " interrupted service and completed repairs. " + "z" * 4000
    assert "interrupted service" in reader.select(passage, "interrupted service")


def test_self_contained_comparison_after_greeting():
    q = CASES["VIS-01"]["turns"][0]
    assert engine.intent(req(q), [dict(question="Hello")]) == "research"


def test_recover_only_current_bracketed_citations():
    keys = ["S012345670", "S012345671"]
    data = dict(blocks=[dict(text="Evidence [S012345670, S012345671].")])
    assert engine.normalize(data, keys)[0]["refs"] == keys
    assert not engine.normalize(data, keys[:1])


def test_example_requires_an_applicable_record():
    from app.ai7 import catalog

    first, second, _ = CASES["LEGAL-01"]["turns"]
    (decision,) = [r for r in catalog.sources(first) if r.get("decision")]
    assert "Menolak pengaduan" in decision["excerpt"][:4200]
    assert not any(r.get("decision") for r in catalog.sources(second))


def test_uncertainty_is_not_a_global_exemption():
    from scripts.ai7_trial_cases import uncertainty_check

    b = dict(
        text="The totals conflict, one source says 60 and another 64.", refs=["A", "B"]
    )
    rec = dict(group="archive", answer=[b])
    assert uncertainty_check(rec, "VIS-09", 0)
    assert not uncertainty_check(dict(rec, series=[{}]), "VIS-09", 0)
    assert not uncertainty_check(dict(rec, group="public"), "VIS-09", 0)
    b["text"] += " Average of 62."
    assert not uncertainty_check(rec, "VIS-09", 0)
    b["text"] = "There is no evidence. This was caused by a shutdown."
    assert not uncertainty_check(rec, "LANG-03", 1)


def test_unresolved_reports_can_still_have_an_undisputed_count():
    from app.ai7.observations import supported_points

    s = dict(
        id="W",
        title="Registry",
        excerpt="City Q2 2024 register. 18 unresolved reports.",
    )
    b = dict(text="There were 18 unresolved reports.", refs=["W"])
    assert supported_points([], [], [s], [b], "English")


def test_no_directional_contradictions_in_public_estimates():
    from app.ai7.grounding import contradiction

    for bad, lang in [
        ("Laporan meningkat dari 4.506 (2019) ke 3.411 (2024).", "Indonesian"),
        ("Values fell from 4,506 to 5,412.", "English"),
    ]:
        assert contradiction(dict(text=bad, refs=[]), [], lang)
    assert not contradiction(
        dict(text="Cases fell from 4,506 to 3,411.", refs=[]), [], "English"
    )


def test_deadlines_must_be_for_the_named_activity():
    from app.ai7 import catalog, grounding

    data = [
        dict(id=str(i), **s)
        for i, s in enumerate(catalog.sources(CASES["LEGAL-01"]["turns"][1]))
    ]
    index = catalog.guide(data)
    timed = next(row for row in index if row.get("article") == "26")
    assert timed["periods"] == ["7", "14"]
    b = dict(
        text="The meeting must be held within 7 working days.", refs=[timed["ref"]]
    )
    assert grounding.contradiction(b, data, "English")
    assert catalog.constraints(index, [b])
    assert grounding.contradiction(
        dict(b, text="Pleno ini wajib dilaksanakan paling lama 2 hari kerja."),
        data,
        "Indonesian",
    )
    good = dict(
        b,
        text="Handling takes up to 7 working days, or 14 when extra information is needed.",
    )
    assert not grounding.contradiction(good, data, "English")
    assert not catalog.constraints(index, [good])
    assert not grounding.contradiction(
        b,
        [
            dict(
                id=timed["ref"],
                primary=True,
                excerpt="Rapat pleno dilakukan paling lama 7 Hari.",
            )
        ],
        "English",
    )


def test_comparison_has_separate_synthesis_and_current_focus():
    from app.ai7 import grounding

    q = CASES["RESEARCH-03"]["turns"][0]
    assert grounding.request_focus(q)
    assert engine.budget(req(q), "research") == 75
    assert not grounding.request_focus("Compare historical bulletin archives")
    shape = research.cited_format(
        dict(evidence=[dict(id="A"), dict(id="B")], comparison="Summarize")
    )["schema"]
    assert "synthesis" in shape["required"]
    assert shape["properties"]["synthesis"]["properties"]["refs"]["items"]["enum"] == [
        "A",
        "B",
    ]


def test_one_sided_plot_cannot_survive_disagreement_in_another_paragraph():
    from app.ai7.observations import supported_points

    a = dict(id="A", title="Ledger A", excerpt="Q2 2025 register. 60 reports.")
    b = dict(id="B", title="Ledger B", excerpt="Q2 2025 register. 64 reports.")
    first = dict(text="First ledger showed 60 reports.", refs=["A"])
    second = dict(
        text="Another records 64 reports. The conflict remains unresolved.", refs=["B"]
    )
    measures = [dict(source="A", value=60), dict(source="B", value=64)]
    assert not supported_points(measures, [], [a, b], [first, second], "English")
    assert not supported_points(measures, [], [a, b], [second, first], "English")


def test_missing_period_requires_visible_gap_and_valid_change():
    from scripts.ai7_trial_cases import uncertainty_check

    points = [dict(label="January", value=120), dict(label="March", value=60)]
    rec = dict(
        group="archive",
        answer=[dict(text="February missing. Decline of 60 or 50%.", refs=["A"])],
        series=[dict(kind="bar", points=points)],
    )
    assert uncertainty_check(rec, "VIS-03", 0)
    points.insert(1, dict(label="February", value=0))
    assert not uncertainty_check(rec, "VIS-03", 0)


def test_related_hearings_resolved_against_the_requested_procedure():
    from app.ai7 import catalog

    first, second, last = CASES["LEGAL-01"]["turns"]
    s = [dict(id=str(i), **x) for i, x in enumerate(catalog.sources(second))]
    for questions in ([first, second], [first, second, last]):
        subset, decisions = catalog.procedural_scope(s, questions)
        text = " ".join(x["excerpt"] for x in subset)
        assert decisions == ["16", "36"]
        assert "Pasal 17 (1)" in text and "Pasal 26 (1)" in text
        assert "Pasal 57 (1)" not in text and "Hari adalah hari kerja" in text
    assert not catalog.procedural_scope(s, [first, "Compare correction requests"])
    assert not catalog.procedural_scope(s, [first])


def test_unread_branch_gets_another_page_within_gap_budget(monkeypatch):
    calls = []

    async def discover(provider, query, i):
        if not i:
            provider.scope = "Two coastal regions"
            provider.subqueries = ["Western port", "Eastern port"]
            provider.origin_queries = {
                f"https://example.org/{n}": (
                    "Eastern port" if n in [1, 8] else "Western port"
                )
                for n in range(10)
            }
            return list(provider.origin_queries)
        return [f"https://example.org/other{n}" for n in range(6)]

    async def page(url, q):
        if url.endswith("/1"):
            raise ValueError()
        return dict(url=url, excerpt=url)

    async def coverage(stage, system, packet, **kwargs):
        calls.append(packet)
        return {"query": "Eastern port bulletin"}

    monkeypatch.setattr(research, "discover", discover)
    monkeypatch.setattr(reader, "read", page)
    p = SimpleNamespace(trace={"timings": {}}, call=coverage)
    trail = []
    rows = asyncio.run(research.research(p, "Compare the two ports", True, trail, 5))
    assert calls[0]["unread_subjects"] == ["Eastern port"]
    assert any(r["url"].endswith("/8") for r in rows)
    assert [len(t["pages"]) for t in trail] == [8, 4]


def test_deadline_extract_names_only_the_activity_actually_timed():
    from app.ai7 import catalog, grounding

    first, second, _ = CASES["LEGAL-01"]["turns"]
    s = [dict(id=str(i), **x) for i, x in enumerate(catalog.sources(second))]
    selected, _ = catalog.procedural_scope(s, [first, second])
    clauses = catalog.timed_activities(selected)
    timed = [r for r in clauses if r["article"] == "26"]
    assert len(timed) == 2
    assert (
        "tambahan" in timed[-1]["activity"] and "diregistrasi" in timed[-1]["trigger"]
    )
    assert not any("pleno" in r["activity"] for r in clauses)
    for text in [
        "The plenary must be completed within 2 working days.",
        "The period can be extended by 14 working days.",
    ]:
        assert grounding.contradiction(
            dict(text=text, refs=[timed[-1]["ref"]]), selected, "English"
        )


def test_statutory_binding_precedes_independent_review():
    calls = []

    async def call(stage, system, packet, **opts):
        calls.append(stage)
        if stage.startswith("review"):
            assert (
                packet["blocks"][1]["text"]
                == "The application is entered in the register. (Article 91)"
            )
            assert packet["blocks"][1]["refs"] == ["U"]
            return dict(accepted=[0, 1, 2], complete=True, issues=[])
        return dict(
            blocks=[dict(text="A hearing is held under Article 90.", refs=["V"])],
            transition="The application is entered in the register.",
            time_limits=dict(text="Timing depends on the filing date.", refs=["V"]),
        )

    p = SimpleNamespace(call=call, deadline=time.monotonic() + 45)
    packet = dict(
        question="Compare procedures.",
        language="English",
        requires_evidence=True,
        decision_articles=["90"],
        transition=dict(article="91", ref="U"),
        evidence=[
            dict(id="U", excerpt="Article 91 Register"),
            dict(id="V", excerpt="Article 90 Hearing"),
        ],
    )
    schema = research.cited_format(packet)["schema"]
    assert "transition" in schema["required"] and "time_limits" in schema["required"]
    assert asyncio.run(engine.compose(p, packet))["coverage"] == "complete"
    assert calls == ["author", "review0"]


@pytest.mark.parametrize("verified", [True, False])
def test_conflicting_verdict_rechecked_once_without_new_answer(verified):
    calls = []

    async def call(stage, system, packet, **kw):
        calls.append(stage)
        if stage == "author":
            return dict(blocks=[dict(text="The pilot is incomplete.", refs=["R"])])
        if stage == "review0":
            return dict(
                complete=True,
                accepted=[0],
                issues=["Block 0 correctly describes a pilot."],
            )
        assert packet["previous_findings"]
        assert packet["blocks"][0]["text"] == "The pilot is incomplete."
        return dict(
            complete=verified,
            accepted=[0] if verified else [],
            issues=[] if verified else ["Unsupported"],
        )

    p = SimpleNamespace(call=call, deadline=time.monotonic() + 10)
    packet = dict(
        question="Is it complete?",
        language="English",
        requires_evidence=True,
        evidence=[dict(id="R", excerpt="Pilot pending")],
    )
    if verified:
        assert asyncio.run(engine.compose(p, packet))["coverage"] == "complete"
    else:
        with pytest.raises(research.ProviderError, match="REVIEW_INCOMPLETE"):
            asyncio.run(engine.compose(p, packet))
    assert calls == ["author", "review0", "review1"]


def test_initial_case_example_does_not_set_the_statutory_time_limit():
    from app.ai7 import catalog

    first = CASES["LEGAL-01"]["turns"][0]
    s = [dict(id=str(i), **x) for i, x in enumerate(catalog.sources(first))]
    s.append(
        dict(
            id="extra",
            excerpt="Pasal 7 (1) paling lama 100 (seratus) Hari setelah pengajuan.",
        )
    )
    clauses = catalog.timed_activities(s)
    assert clauses and all(t["ref"] not in {"0", "extra"} for t in clauses)
    fmt = research.cited_format(dict(evidence=s, timing_clauses=clauses))
    assert "time_limits" in fmt["schema"]["required"]


def test_gap_round_shares_four_slots_between_missing_dimensions(monkeypatch):
    from app.ai7.reader import MAX_BYTES

    assert reader.read_limit(b"%PDF-1.7") == 5242880
    assert reader.read_limit(b"<html>") == MAX_BYTES

    async def ranked(provider, q, i, focus=""):
        return [f"https://example.org/{q}/{n}" for n in range(8)]

    async def read(url, q):
        return dict(excerpt=url, url=url)

    async def backend(stage, system, packet, **kw):
        if stage == "scope":
            return dict(scope="Neighboring districts", queries=["coast", "inland"])
        assert stage == "coverage"
        return dict(query="repairs", second="hospitals")

    monkeypatch.setattr(research, "ranked_urls", ranked)
    monkeypatch.setattr(reader, "read", read)
    trail = []
    provider = SimpleNamespace(call=backend, trace={"timings": {}})
    data = asyncio.run(research.research(provider, "Compare effects", True, trail, 5))
    assert len(data) == 12
    assert len(trail) == 2 and trail[1]["subqueries"] == ["repairs", "hospitals"]
    assert [p["url"].split("/")[-2] for p in trail[1]["pages"]] == [
        "repairs",
        "hospitals",
    ] * 2


def test_decision_comparison_has_no_duplicate_timing_or_transition_slots():
    packet = dict(
        evidence=[dict(id="A"), dict(id="B")],
        decision_articles=["9", "11"],
        transition=dict(article="10", ref="A"),
    )
    required = research.cited_format(packet)["schema"]["properties"]
    assert required["blocks"]["minItems"] == required["blocks"]["maxItems"] == 2
    assert "transition" in required and "time_limits" in required


def test_pre_review_change_comes_from_cited_endpoints_once():
    from app.ai7 import observations

    r = PACK["fixtures"]["REG"]["read"]["R1"].replace("March 60", "March 150")
    calendar = observations.calendars(
        [dict(id="A", excerpt=r, title="Register")], "English"
    )
    blocks = [dict(text="January 120, February 90 and March 150.", refs=["A"])]
    result = observations.with_changes(blocks, calendar, "Monthly change?", "English")
    assert (
        len(result) == 2
        and "+30 (+25%)" in result[-1]["text"]
        and result[-1]["refs"] == ["A"]
    )
    assert (
        observations.with_changes(result, calendar, "Monthly change?", "English")
        == result
    )
    for q in ("List monthly counts only", "Why?"):
        assert observations.with_changes(blocks, calendar, q, "English") == blocks
    assert (
        len(
            observations.with_changes(
                [dict(blocks[0], refs=["B"])], calendar, "Monthly change", "English"
            )
        )
        == 1
    )


def test_complete_review_with_missing_indices_cannot_silently_drop_a_stage():
    calls = []

    async def call(stage, system, packet, **kw):
        calls.append(stage)
        if stage == "author":
            return dict(
                blocks=[
                    dict(text="Article 10 covers hearings.", refs=["X"]),
                    dict(text="Article 12 covers filing time.", refs=["X"]),
                ]
            )
        assert "time limits" in packet["focus"] and "writer only" not in packet["focus"]
        return dict(
            accepted=[0] if stage == "review0" else [0, 1], complete=True, issues=[]
        )

    p = SimpleNamespace(call=call, deadline=time.monotonic() + 10)
    packet = dict(
        question="Explain both.",
        language="English",
        requires_evidence=True,
        decision_articles=["10"],
        focus="writer only",
        evidence=[dict(id="X", excerpt="Articles 10 and 12.")],
    )
    answer = asyncio.run(engine.compose(p, packet))
    assert len(answer["blocks"]) == 2 and answer["coverage"] == "complete"
    assert calls == ["author", "review0", "review1"]


def test_fast_partial_answer_has_budget_for_one_correction():
    calls = []

    async def call(stage, system, packet, **kw):
        calls.append(stage)
        if stage.startswith("review"):
            return dict(
                complete=stage == "review1",
                accepted=[0],
                issues=[] if stage == "review1" else ["Explain the remaining risk."],
            )
        return dict(blocks=[dict(text="A risk remains.", refs=["A"])])

    p = SimpleNamespace(call=call, deadline=time.monotonic() + 9)
    packet = dict(
        question="Why?",
        language="English",
        requires_evidence=False,
        evidence=[dict(id="A", excerpt="A risk remains.")],
    )
    assert asyncio.run(engine.compose(p, packet))["coverage"] == "complete"
    assert calls == ["author", "review0", "correction", "review1"]


def test_review_has_adjacent_and_total_changes_without_filling_gaps():
    from app.ai7 import observations

    def changes(feb, first=120):
        source = dict(
            id="N", title="Branch",
            excerpt=f"2025. Reports received in January {first}, February {feb}, March 150.",
        )
        calendar = observations.calendars([source], "English")
        result = list(observations.review_changes(calendar))[0]
        assert "calculations" not in calendar[0]
        return [
            (p["start"], p["end"], p["difference"], p["percent"])
            for p in result["calculations"]
        ]

    assert changes(90) == [
        ("January", "March", 30, 25),
        ("January", "February", -30, -25),
        ("February", "March", 60, 66.67),
    ]
    assert changes("missing") == [("January", "March", 30, 25)]
    assert changes(0)[-1] == ("February", "March", 150, None)
    assert changes(90, 0)[0] == ("January", "March", 150, None)
