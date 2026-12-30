import asyncio
import time

import pytest
from app.ai7 import engine, decision_support as support, visual_selection as visual
from app.ai7.contract import charts

SOURCE = dict(
    id="W",
    title="Regional election bulletin",
    group="web",
    excerpt="Pilkada 2024, as of 31 January 2025. 1.254 temuan dan 5.727 laporan. 3.727 kasus diregistrasi, 3.187 tidak diregistrasi, 22 kasus masih dalam proses registrasi.",
)
QUESTION = "How many alleged violations did Bawaslu record for the 2024 simultaneous regional elections, and how were they divided between temuan and laporan? Show the figures in a table and chart, explain their registration status, and discuss what the data tells us about the effectiveness of Bawaslu’s supervision. Please use official sources and state the reporting cutoff."
BLOCK = dict(
    text="There were 1,254 temuan and 5,727 laporan. The listed statuses leave an unexplained difference of 45. These counts cannot establish effective supervision.",
    refs=["W"],
)
PENDING = dict(
    metric="Registration",
    unit="cases",
    population="Pilkada",
    period="January 2025",
    kind="figure",
    points=[
        dict(
            label="Pending",
            value=22,
            source="W",
            quote="22 kasus masih dalam proses registrasi",
        )
    ],
)


def packet(question=QUESTION):
    return dict(
        question=question,
        language="English",
        evidence=[SOURCE],
        requires_evidence=True,
        context=[],
    )


@pytest.mark.parametrize(
    "question",
    [
        QUESTION,
        "Can you show a chart comparing temuan and laporan, and explain what we can reasonably conclude from the difference between them?",
    ],
)
def test_requested_categories_override_an_irrelevant_pending_card(question):
    out, reason = visual.select(question, [PENDING], [SOURCE], [BLOCK], "English")
    assert reason == "requested_comparison"
    assert out[0]["kind"] == "bar"
    assert [(p["label"], p["value"]) for p in out[0]["points"]] == [
        ("Temuan", 1254),
        ("Laporan", 5727),
    ]
    assert all(p["quote"] in SOURCE["excerpt"] for p in out[0]["points"])


def test_incomplete_or_conflicting_comparison_never_uses_pending():
    assert visual.select(
        QUESTION, [PENDING], [SOURCE], [dict(text="22 pending", refs=["W"])], "English"
    ) == ([], "requested_comparison_unavailable")
    other = dict(SOURCE, id="X", excerpt=SOURCE["excerpt"].replace("1.254", "1.255"))
    assert (
        visual.select(
            QUESTION,
            [PENDING],
            [SOURCE, other],
            [
                BLOCK,
                dict(BLOCK, refs=["X"], text=BLOCK["text"].replace("1,254", "1,255")),
            ],
            "English",
        )[0]
        == []
    )
    assert visual.select(
        "Show the pending registrations", [PENDING], [SOURCE], [BLOCK], "English"
    )[0] == [PENDING]


def test_qualified_numbers_still_checked_and_decimal_not_integer():
    p = dict(
        source="W",
        quote="1.254 temuan dan 5.727 laporan",
        label="Temuan",
        value=1254,
        metric="intake",
        unit="cases",
        period="snapshot",
        population="same",
        kind="category",
    )
    assert charts([p], [SOURCE])[0]["points"][0]["value"] == 1254
    assert charts([dict(p, value=1255)], [SOURCE]) == []
    assert (
        charts(
            [dict(p, value=1254, quote="1.254 meters")],
            [dict(id="W", excerpt="1.254 meters")],
        )
        == []
    )


@pytest.mark.parametrize(
    "text",
    [
        "Bawaslu’s supervision appears robust in intake and transparency.",
        "Many laporan are filtered out, showing a robust but selective supervision process.",
        "Many reports may lack sufficient evidence or formal requirements.",
    ],
)
def test_bad_inferences_are_rejected_even_with_hedges(text):
    assert visual.inference_error(dict(text=text, refs=["W"]), [SOURCE])


@pytest.mark.parametrize(
    "text",
    [
        "There is no evidence that supervision is robust.",
        "We cannot determine how many laporan were filtered out.",
        "The combined count does not establish the reasons for non-registration.",
    ],
)
def test_supported_limits_are_preserved(text):
    assert not visual.inference_error(dict(text=text, refs=["W"]), [SOURCE])


def action():
    return dict(
        finding="The source leaves a 45-record difference.",
        action="Prepare a reconciliation worksheet for review.",
        rationale="Check whether the counts share the same scope.",
        owner="Suggested reporting officer.",
        prerequisite="Verify the cutoff, scope and counting rules.",
        completion="Each difference is linked to records or explicitly unresolved.",
        authority="Verify applicable procedures and deadlines before any official step.",
        refs=["W"],
    )


def test_structured_actions_cannot_escape_review_or_cite_unknown_records():
    raw = dict(blocks=[BLOCK], actions=[action()])
    result, errors = support.materialize(raw, "English", {"W"})
    assert not errors and len(result["blocks"]) == 2
    text = result["blocks"][1]["text"]
    assert all(
        label in text
        for label in [
            "Finding",
            "Verify first",
            "Suggested role",
            "Completion evidence",
            "Authority and deadlines",
        ]
    )
    assert raw["blocks"] == [BLOCK]
    bad = dict(action(), refs=["PRIVATE-NOT-SELECTED"])
    result, errors = support.materialize(dict(raw, actions=[bad]), "English", {"W"})
    assert errors and result["blocks"] == [BLOCK]
    bad.pop("completion")
    assert support.materialize(dict(raw, actions=[bad]), "English", {"W"})[1]


def test_compose_reviews_the_whole_proposal_and_corrects_bad_interpretations():
    class Provider:
        deadline = time.monotonic() + 60
        trace = {}

        async def call(self, stage, prompt, data, **kwargs):
            if stage == "author":
                return dict(
                    title="Results",
                    blocks=[
                        BLOCK,
                        dict(text="Many laporan are filtered out.", refs=["W"]),
                    ],
                )
            if stage == "correction":
                return dict(title="Results", blocks=[BLOCK], actions=[action()])
            assert all("index" in b for b in data["blocks"])
            return dict(
                accepted=list(range(len(data["blocks"]))),
                issues=[],
                complete=True,
                series=[],
            )

    p = packet("What should we do next? Recommend practical actions.")
    p["decision_policy"] = support.POLICY
    result = asyncio.run(engine.compose(Provider(), p))
    assert result["coverage"] == "complete"
    assert "Completion evidence" in result["blocks"][-1]["text"]
    assert not any("filtered out" in b["text"] for b in result["blocks"])


def test_compose_recovers_chart_when_reviewer_only_extracts_pending():
    class Provider:
        deadline = time.monotonic() + 60
        trace = {}

        async def call(self, stage, prompt, data, **kwargs):
            if stage == "author":
                return dict(title="Results", blocks=[BLOCK])
            return dict(
                accepted=[0],
                issues=[],
                complete=True,
                series=[
                    dict(
                        metric="Registration",
                        unit="cases",
                        population="Pilkada",
                        period="Jan 2025",
                        kind="single",
                        points=[
                            [
                                0,
                                "W",
                                "Pending",
                                22,
                                "22 kasus masih dalam proses registrasi",
                            ]
                        ],
                    )
                ],
            )

    out = asyncio.run(engine.compose(Provider(), packet()))
    assert out["coverage"] == "complete"
    assert [p["value"] for p in out["series"][0]["points"]] == [1254, 5727]


@pytest.mark.parametrize(
    "question",
    [
        "Based on these findings, what should Bawaslu officers do next?",
        "Draft a practical checklist for officer review based on these findings.",
        "What next steps do you recommend?",
        "Berdasarkan temuan ini, apa tindak lanjut yang disarankan?",
        "Apakah cadangan tindakan seterusnya?",
    ],
)
def test_natural_guidance_requests_activate_support(question):
    assert support.requested(question)


def test_provider_schema_allows_and_requires_the_proposed_action_fields(monkeypatch):
    import json
    import httpx
    from app.ai7.research import Provider

    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_AI7_MODEL", "gpt-4.1-mini")

    def handle(request):
        body = json.loads(request.content)
        schema = body["text"]["format"]["schema"]
        assert "actions" in schema["required"]
        item = schema["properties"]["actions"]["items"]
        assert set(item["required"]) == set(action())
        assert item["properties"]["refs"]["items"]["enum"] == ["W"]
        return httpx.Response(
            200,
            json=dict(
                status="completed",
                usage={},
                output=[
                    dict(
                        type="message",
                        content=[
                            dict(
                                type="output_text",
                                text=json.dumps(
                                    dict(title="Action", blocks=[], actions=[action()])
                                ),
                            )
                        ],
                    )
                ],
            ),
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            provider = Provider(client, {"timings": {}})
            return await provider.call(
                "author", "Return JSON", dict(packet(), decision_policy=support.POLICY)
            )

    result = asyncio.run(run())
    rendered, errors = support.materialize(result, "English", {"W"})
    assert not errors and len(rendered["blocks"]) == 1


@pytest.mark.parametrize(
    "claim",
    [
        "The difference implies Bawaslu relies heavily on public reports.",
        "Public reports dominate the intake, suggesting reliance on external inputs.",
        "Most reports indicate strong public participation.",
    ],
)
def test_count_composition_cannot_prove_organisational_reliance(claim):
    assert visual.inference_error(dict(text=claim, refs=["W"]), [SOURCE])


def test_proposed_authority_requires_verification_without_operative_source():
    block = dict(
        text="**Authority and deadlines**\nBawaslu Internal Governance Regulations",
        refs=["W"],
    )
    assert support.authority_error(block, [SOURCE])
    assert not support.authority_error(
        dict(
            block,
            text="**Authority and deadlines**\nApplicable authority and deadlines need verification.",
        ),
        [SOURCE],
    )


def test_actual_origin_by_registration_evidence_is_not_suppressed():
    source = dict(
        SOURCE,
        excerpt=SOURCE["excerpt"]
        + " In the same population, 500 laporan were not registered. This subgroup is explicitly recorded.",
    )
    assert not visual.inference_error(
        dict(text="Many laporan were not registered.", refs=["W"]), [source]
    )


def test_challenge_routes_to_prior_error_review_without_trusting_old_claim(monkeypatch):
    from app.ai7.contract import Request
    from uuid import uuid4

    q = "How do you know that many of the unregistered cases were laporan, and what evidence supports calling the supervision process robust?"
    old = dict(
        id=str(uuid4()),
        question=QUESTION,
        mode="research",
        source="web",
        language="English",
        blocks=[
            dict(
                text="Many laporan are filtered out, showing a robust but selective supervision process.",
                refs=["W"],
            )
        ],
        sources=[SOURCE],
        trail=[],
        versions=[],
        reference=None,
    )

    async def compose(provider, data):
        assert provider.advanced
        assert data["prior_errors"]
        assert "Correct the earlier unsupported assertion" in data["focus"]
        assert data["arithmetic_checks"][0]["difference"] == 45
        assert "requires_separate_evidence" in data["record_limits"]
        return dict(
            title="Correction",
            blocks=[dict(text="The prior inference is unsupported.", refs=["W"])],
            series=[],
            coverage="complete",
            verification="reviewed",
            suggestions=[],
        )

    monkeypatch.setattr(engine, "compose", compose)
    request = Request(id=uuid4(), chat_id=uuid4(), question=q)
    result = asyncio.run(
        engine.run(request, [old], [], {}, time.monotonic(), lambda _: None)
    )
    assert result["trace"]["task"] == "follow"
    assert result["trace"]["ceiling"] == 25


def test_requested_checklist_has_checkable_markdown_in_reviewed_text():
    rendered, errors = support.materialize(
        dict(blocks=[], actions=[action()]), "English", {"W"}, checklist=True
    )
    assert (
        not errors
        and "- [ ] Prepare a reconciliation worksheet" in rendered["blocks"][0]["text"]
    )


def test_request_for_better_evidence_is_not_an_efficacy_claim():
    assert not visual.inference_error(
        dict(
            text="More detail on outcomes and reasons for exclusion is needed for a robust assessment.",
            refs=["W"],
        ),
        [SOURCE],
    )


def test_unverified_authority_is_a_trusted_disclosure_not_a_model_invention():
    from app.ai7.research import cited_format

    note = "Applicable authority and deadlines are not established by the cited evidence. Verify them before any consequential step."
    raw = dict(
        blocks=[], actions=[dict(action(), authority="Invented Internal Regulation")]
    )
    rendered, errors = support.materialize(
        raw, "English", {"W"}, unverified_authority=note
    )
    assert not errors and note in rendered["blocks"][0]["text"]
    assert "Invented Internal Regulation" not in rendered["blocks"][0]["text"]
    spec = cited_format(
        dict(packet(), decision_policy=support.POLICY, unverified_authority=note)
    )
    assert spec["schema"]["properties"]["actions"]["items"]["properties"]["authority"][
        "enum"
    ] == [note]


def test_asking_for_evidence_to_assess_robustness_is_not_a_claim_of_robustness():
    text = "To determine the composition of unregistered cases and assess supervision robustness, a breakdown by intake type (laporan/temuan) and reasons for exclusion is required. This information is not present in the cited evidence."
    assert not visual.inference_error(dict(text=text, refs=["W"]), [SOURCE])


def test_aggregate_counts_do_not_support_an_often_due_to_explanation():
    block = dict(
        text="More than half of the alleged violations were registered for further handling, but a substantial portion was not registered, often due to not meeting formal or material requirements.",
        refs=["W"],
    )
    assert visual.inference_error(block, [SOURCE])
    assert not visual.inference_error(
        dict(block, text="The source does not explain why cases were not registered."),
        [SOURCE],
    )
    explained = dict(
        SOURCE,
        excerpt=SOURCE["excerpt"]
        + " The excluded cases did not meet formal requirements.",
    )
    assert not visual.inference_error(block, [explained])


@pytest.mark.parametrize(
    "q",
    [
        "Berdasarkan dapatan ini, apakah cadangan tindakan seterusnya bagi pegawai Bawaslu? Jelaskan bukti, peranan, prasyarat dan bukti penyelesaian. Sila jawab dalam Bahasa Melayu.",
        "Sediakan draf senarai semak untuk semakan pegawai berdasarkan dapatan ini. Sertakan peranan, prasyarat, bukti penyelesaian serta kuasa atau tempoh yang perlu disahkan. Sila jawab dalam Bahasa Melayu.",
    ],
)
def test_malay_guidance_drafts_preserve_the_requested_language(q):
    from app.ai7.contract import language

    assert language(q, "Malay") == "Malay"
    assert support.requested(q)


def test_procedure_description_does_not_request_an_officer_action_plan():
    assert not support.requested(
        "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran Pemilu dari tahap penerimaan hingga tindak lanjut. Sertakan dasar hukum dan contoh kasus."
    )
    assert support.requested(
        "Berdasarkan temuan ini, apa tindak lanjut yang disarankan bagi petugas Bawaslu?"
    )


def test_statutory_notice_and_completion_deadlines_have_separate_required_fields():
    from app.ai7 import catalog, research

    query = "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran Pemilu dari tahap penerimaan hingga tindak lanjut. Sertakan dasar hukum dan contoh kasus."
    sources = catalog.sources(query)
    for i, s in enumerate(sources):
        s["id"] = str(i)
    clauses = catalog.timed_activities(sources)
    article24 = [(i, t) for i, t in enumerate(clauses) if t["article"] == "24"]
    assert len(article24) == 2
    schema = research.cited_format(dict(evidence=sources, timing_clauses=clauses))[
        "schema"
    ]
    limits = schema["properties"]["time_limits"]
    for i, t in article24:
        key = f"clause_{i}"
        assert key in limits["required"]
        part = limits["properties"][key]
        description = part["properties"]["text"]["description"]
        assert t["limit"] in description and t["trigger"] in description
        assert part["properties"]["refs"]["items"]["enum"] == [t["ref"]]


def test_all_structured_deadline_blocks_are_reviewed_instead_of_omitted():
    class Provider:
        deadline = time.monotonic() + 60
        trace = {}

        async def call(self, stage, prompt, data, **kwargs):
            if stage == "author":
                return dict(
                    title="Timing",
                    blocks=[
                        dict(text="The report may require completion.", refs=["W"])
                    ],
                    time_limits=dict(
                        clause_0=dict(
                            text="Notify within 1 working day after the initial review is complete (Article 24).",
                            refs=["W"],
                        ),
                        clause_1=dict(
                            text="The reporter has 2 working days after notification to complete the report (Article 24).",
                            refs=["W"],
                        ),
                    ),
                )
            assert len(data["blocks"]) == 3
            assert "1 working day" in data["blocks"][1]["text"]
            assert "2 working days" in data["blocks"][2]["text"]
            return dict(accepted=[0, 1, 2], issues=[], complete=True, series=[])

    p = dict(packet("Explain the timing."), timing_clauses=[{}, {}])
    result = asyncio.run(engine.compose(Provider(), p))
    assert result["coverage"] == "complete" and len(result["blocks"]) == 3
