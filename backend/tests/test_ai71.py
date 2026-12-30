import asyncio
from io import BytesIO
import time
from uuid import uuid4

import pytest
from app.ai7 import engine, exports, quantitative as quant
from app.ai7.contract import Request, language

EXAMPLE = "Use this hypothetical example of 100 Temuan, 80 Laporan, and a case completion rate of 70%. Recalculate in Bahasa Melayu."
CHALLENGE = "How did you determine that exactly 70 Temuan and 56 Laporan were completed? I only provided an overall case completion rate of 70%. Reassess your previous calculations."


def req(q, **kw):
    return Request(id=uuid4(), chat_id=uuid4(), question=q, **kw)


@pytest.mark.parametrize(
    "q,a,b,done",
    [
        (EXAMPLE, 100, 80, 126),
        (
            "Given 40 hardware and 60 software tickets with a 75% overall closure rate.",
            40,
            60,
            75,
        ),
        ("Suppose 3 cats and 7 dogs, with 0% completed.", 3, 7, 0),
        ("Andaikan 20 aduan dan 30 laporan, 100% selesai.", 20, 30, 50),
    ],
)
def test_bounded(q, a, b, done):
    f = quant.allocation(q)
    assert f["completed"] == done and f["remaining"] == a + b - done
    assert f["unique"] == (done in [0, a + b])
    assert len(f["possible_splits"]) == (1 if f["unique"] else 3)
    assert all(
        x + y == done and 0 <= x <= a and 0 <= y <= b for x, y in f["possible_splits"]
    )


@pytest.mark.parametrize(
    "q",
    [
        "100 cats and 80 dogs, 75% and 80% completed respectively.",
        "10 cars and 21 bicycles, overall completion 30%.",
        "100 cars and 80 vans, approximately 70% completed.",
        "100 cats and 80 dogs with 70% red collars.",
        "100 cats and 80 dogs, 110% completed.",
    ],
)
def test_no_guess(q):
    assert quant.allocation(q) is None


def test_routes():
    h = [dict(question=EXAMPLE)]
    assert language(EXAMPLE) == "Malay" and language(CHALLENGE, "Malay") == "English"
    assert engine.intent(req(EXAMPLE), []) == "calculate"
    assert engine.intent(req(CHALLENGE), h) == "calculate"
    assert (
        engine.intent(req("Give me the hypothetical example you mentioned."), h)
        == "calculate"
    )
    assert (
        engine.intent(req("Verify your previous calculation under the current law."), h)
        == "research"
    )
    assert (
        engine.intent(
            req("Please audit your previous answer using original sources."), h
        )
        == "research"
    )
    assert (
        engine.intent(req(EXAMPLE, source="documents", versions=[uuid4()]), [])
        == "research"
    )
    assert quant.premises(CHALLENGE, h)["total"] == 180
    assert quant.premises("Use 45% instead for the previous example.", h) is None


def test_reconciliation():
    a = "Data Pemilu 2024, 1.134 temuan dan 3.411 laporan. Dari laporan tersebut, 2.085 kasus diregister, sedangkan 1.740 kasus tidak diregister."
    b = "Pemilihan Serentak 2024, 1.254 temuan dan 5.727 laporan. Sebanyak 3.727 kasus diregistrasi, 3.187 tidak diregistrasi, dan 22 kasus masih dalam proses registrasi."
    x, y = quant.reconciliation([dict(id="A", excerpt=a), dict(id="B", excerpt=b)])
    assert (x["intake"], x["difference"]) == (4545, 720) and "pending" not in x[
        "statuses"
    ]
    assert (y["intake"], y["difference"], y["statuses"]["pending"]) == (6981, 45, 22)
    assert not quant.reconciliation(
        [
            dict(id="A", excerpt=a.split(". Dari")[0]),
            dict(id="B", excerpt=b.split(". Sebanyak")[1]),
        ]
    )


@pytest.mark.parametrize("inherited", [True, False])
def test_follow_up(monkeypatch, inherited):
    h = [
        dict(
            id=str(uuid4()),
            language="Malay",
            question=EXAMPLE,
            blocks=[dict(text="70 dan 56", refs=["S"] if inherited else [])],
            sources=[dict(id="S", excerpt="Customer service handbook", group="web")]
            if inherited
            else [],
        )
    ]
    calls = []

    async def call(self, stage, system, packet, **kw):
        assert not packet["evidence"] and packet["arithmetic"]["completed"] == 126
        calls.append(stage)
        return dict(
            blocks=[
                dict(text="The split is unknown. 126 completed and 54 open.", refs=[])
            ]
        )

    monkeypatch.setattr(engine.Provider, "call", call)
    out = asyncio.run(
        engine.run(req(CHALLENGE), h, [], {}, time.monotonic(), lambda x: None)
    )
    assert calls == ["author"] and out["coverage"] == "complete" and not out["trail"]
    assert [x["value"] for x in out["series"][0]["points"]] == [126, 54]
    assert all(x["group"] == "calculation" for x in out["sources"])


def test_unsupported_split_and_arithmetic(monkeypatch):
    async def bad(*args, **kw):
        return dict(
            blocks=[
                dict(
                    text="126 completed, 54 open. Exactly 70 and 56 completed.", refs=[]
                )
            ]
        )

    monkeypatch.setattr(engine.Provider, "call", bad)
    out = asyncio.run(
        engine.run(
            req(EXAMPLE, output="English"), [], [], {}, time.monotonic(), lambda x: None
        )
    )
    assert out["coverage"] == "partial" and "unknown" in out["blocks"][0]["text"]
    assert out["trace"]["rejections"] == ["arithmetic", "arithmetic"]
    assert quant.table_error(
        [
            dict(
                text="| Office | Cases |\n|---|---|\n| North | 70 |\n| South | 56 |\n| Total | 180 |"
            )
        ]
    )


def test_grid_exports():
    from docx import Document
    from openpyxl import load_workbook
    from pypdf import PdfReader

    t = dict(
        title="Intake",
        language="English",
        blocks=[
            dict(
                text="| Office | Cases |\n| --- | ---: |\n| North | 42 |\n| =2+3 | 18 |",
                refs=[],
            )
        ],
        series=[],
        sources=[],
    )

    def data(fmt):
        return BytesIO(exports.create(t, fmt, False))

    assert Document(data("docx")).tables[0].cell(1, 1).text == "42"
    ws = load_workbook(data("xlsx")).worksheets[1]
    assert ws["A2"].value == "North" and ws["A3"].data_type != "f"
    text = PdfReader(data("pdf")).pages[0].extract_text()
    assert "North" in text and "---" not in text


def test_audit_refreshes_originals(monkeypatch):
    s = dict(
        id="W",
        title="Original",
        group="web",
        url="https://example.org/report",
        excerpt="Old",
    )
    h = [
        dict(
            id=str(uuid4()),
            question="Report",
            language="English",
            blocks=[dict(text="Old", refs=["W"])],
            sources=[s],
        )
    ]

    async def read(url, question):
        assert url == s["url"]
        return {**s, "excerpt": "Current"}

    async def compose(provider, packet):
        assert (
            len(packet["evidence"]) == 1
            and packet["evidence"][0]["excerpt"] == "Current"
        )
        return dict(
            blocks=[dict(text="Current", refs=["W"])], series=[], coverage="complete"
        )

    monkeypatch.setattr(engine.reader, "read", read)
    monkeypatch.setattr(engine, "compose", compose)
    out = asyncio.run(
        engine.run(
            req("Reopen the original sources and audit your previous answer."),
            h,
            [],
            {},
            time.monotonic(),
            lambda x: None,
        )
    )
    assert out["trail"][0]["pages"][0]["status"] == "READ"


def test_calendar_identifiers_are_not_counts():
    question = "Plot North office monthly intake for Q1 2025 and calculate the January to March change."
    assert engine.intent(req(question), []) == "research"
    assert not quant.allocation("100 red and 80 blue, 70% of red completed.")


def test_review_subtotals_exclude_other_event_and_keep_matching_visual():
    records = [
        dict(
            id="A",
            excerpt="Pemilu 2024. 1.134 temuan dan 3.411 laporan. 2.085 kasus diregister, 1.740 kasus tidak diregister.",
        ),
        dict(
            id="B",
            excerpt="Pemilihan Serentak 2024. 1.254 temuan dan 5.727 laporan. 3.727 kasus diregistrasi, 3.187 tidak diregistrasi, 22 kasus masih dalam proses registrasi.",
        ),
    ]
    checks = quant.reconciliation(records)
    current = [
        dict(
            text="1,134 findings and 3,411 reports totaling 4,545 cases. 2,085 registered and 1,740 unregistered.",
            refs=["A"],
        )
    ]
    result = quant.with_subtotals(current, checks, "English")
    assert (
        len(result) == 2 and "3825" in result[1]["text"] and "720" in result[1]["text"]
    )
    assert (
        result[1]["refs"] == ["A"]
        and quant.with_subtotals(result, checks, "English") == result
    )
    assert quant.scope_error(
        dict(text="Cases increased from 4,545 to 6,981.", refs=["A", "B"]), checks
    )
    g = quant.intake_visual(checks, result, "English")
    assert [p["value"] for p in g["points"]] == [1134, 3411] and g[
        "population"
    ] == "Pemilu 2024"
    assert (
        quant.intake_visual(
            checks,
            result + [dict(text="The intake is disputed.", refs=["A"])],
            "English",
        )
        is None
    )


def test_prior_assistant_example_is_distinct_from_research():
    prior = [
        dict(
            question="Where is the example?",
            blocks=[
                dict(
                    text="Hypothetical example. 20 orders and 30 returns with a 60% overall completion rate.",
                    refs=[],
                )
            ],
        )
    ]
    q = "Calculate the totals from that example."
    assert engine.intent(req(q), prior) == "calculate"
    assert quant.premises(q, prior)["completed"] == 30
    assert (
        engine.intent(req("Verify the latest law applicable to that example."), prior)
        == "research"
    )


def test_pie_chart_uses_only_known_totals(monkeypatch):
    async def call(*args, **kwargs):
        return {
            "blocks": [
                {
                    "text": "126 completed and 54 open. The category split is unknown.",
                    "refs": [],
                }
            ]
        }

    monkeypatch.setattr(engine.Provider, "call", call)
    out = asyncio.run(
        engine.run(
            req(EXAMPLE + " Show a pie chart.", output="English"),
            [],
            [],
            {},
            time.monotonic(),
            lambda x: None,
        )
    )
    assert out["series"][0]["kind"] == "donut"
    assert sum(p["value"] for p in out["series"][0]["points"]) == 180


def test_incompatible_snapshots_cannot_explain_change():
    checks = quant.reconciliation(
        [
            dict(
                id="A",
                excerpt="Pemilu 2024. 11 temuan dan 22 laporan. 10 diregister, 21 tidak diregister.",
            ),
            dict(
                id="B",
                excerpt="Pemilihan Serentak Tahun 2024. 13 temuan dan 17 laporan. 10 diregister, 18 tidak diregister.",
            ),
        ]
    )
    assert [c["event"] for c in checks] == ["Pemilu 2024", "Pilkada 2024"]
    for text in (
        "Pemilu 2024 totals were 33 in December and 30 in January.",
        "The difference likely reflects ongoing case registration and reporting updates.",
        "Figures fell over time. The other election is not included.",
        "| Date | Intake |\n|---|---|\n| December | 33 |\n| January | 30 |",
    ):
        assert quant.scope_error(dict(text=text, refs=["A", "B"]), checks)
    assert not quant.scope_error(
        dict(
            text="Pemilu 33 and Pilkada 30 cannot be read as an increase.",
            refs=["A", "B"],
        ),
        checks,
    )


def test_aggregate_rate_is_not_used_for_independent_category_rates():
    assert not quant.premises(
        "Suppose 100 cases and 80 reports, with completion rates of 50% and 25% respectively.",
        [],
    )
    assert not quant.reconciliation(
        [
            dict(
                id="A",
                excerpt="12 temuan dan 14 laporan.\n…\n12 registered, 9 unregistered.",
            )
        ]
    )


def test_independent_math_survives_missing_external_record(monkeypatch):
    async def empty(*args):
        return []

    monkeypatch.setattr(engine, "research", empty)
    q = "Suppose 100 reports and 80 findings with 70 percent completion. Calculate totals and research the official resolution record."
    assert engine.intent(req(q), []) == "research"
    out = asyncio.run(engine.run(req(q), [], [], {}, time.monotonic(), lambda x: None))
    assert out["coverage"] == "partial"
    assert (
        "126" in out["blocks"][0]["text"] and "unverified" in out["blocks"][1]["text"]
    )
    assert [s["group"] for s in out["sources"]] == ["calculation"]
