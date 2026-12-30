import pytest
from app.ai7.contract import language, charts, Request
from uuid import uuid4


@pytest.mark.parametrize(
    "q,expect",
    [
        ("What does 'laporan dugaan pelanggaran pemilu' mean?", "English"),
        ("Translate the words 'dalam bahasa Indonesia' into English.", "English"),
        ("Why?", "English"),
        ("Jelaskan prosedur tersebut", "Indonesian"),
        ("Ringkaskan dalam Bahasa Melayu.", "Malay"),
        ("What happens after registration?", "English"),
        ("Apa bedanya?", "Indonesian"),
        ("Apa beza proses pilihan raya?", "Malay"),
    ],
)
def test_language(q, expect):
    assert language(q, "Indonesian") == expect


def test_source_boundary():
    with pytest.raises(ValueError):
        Request(
            question="read",
            chat_id=uuid4(),
            id=uuid4(),
            versions=[uuid4()],
            source="web",
        )


def test_visual():
    sources = [dict(id="W01", excerpt="January 120, February 90, March 60.")]
    points = [
        dict(
            label=k,
            value=v,
            source="W01",
            quote=f"{k} {v}",
            metric="Reports",
            unit="reports",
            population="North",
            period="Q1",
            kind="time",
        )
        for k, v in [("January", 120), ("February", 90), ("March", 60)]
    ]
    data = charts(points, sources)
    assert data[0]["kind"] == "line"
    assert [p["value"] for p in data[0]["points"]] == [120, 90, 60]
    assert charts([dict(points[0], value=12)], sources) == []
    assert charts(points + [dict(points[0], source="R02")], sources) == data
    assert (
        charts(
            [dict(points[0], label="January"), dict(points[1], label="January")],
            sources,
        )
        == []
    )


@pytest.mark.parametrize(
    "quote,expected",
    [
        ("More than 3,200 classrooms", ">"),
        ("from over 8,100 to nearly 3,200 students", "≈"),
        ("No more than 3,200 reports", "≤"),
        ("At least 3200 reports", "≥"),
        ("Kurang dari 3200 laporan", "<"),
        ("Sekitar 3200 laporan", "≈"),
        ("3200 reports", ""),
    ],
)
def test_bound_comes_from_the_matching_source_number(quote, expected):
    point = dict(
        source="S", quote=quote, value=3200, label="North", kind="single",
        unit="reports", population="Office", metric="Intake", period="2025",
        bound="untrusted",
    )
    group = charts([point], [dict(id="S", excerpt=quote)])[0]
    assert group["points"][0].get("bound", "") == expected


def test_bounds_survive_all_exports_and_excel_stays_numeric():
    from io import BytesIO
    from app.ai7.exports import create
    from openpyxl import load_workbook
    from docx import Document
    from pypdf import PdfReader

    src = dict(id="S", title="Pilot", excerpt="Over 3200 reports")
    point = dict(
        source="S", quote="3200 reports", value=3200, label="North", kind="single",
        unit="reports", population="Office", metric="Intake", period="2025",
    )
    t = dict(title="Pilot", language="English", blocks=[], sources=[src],
             series=charts([point], [src]))
    def stream(kind):
        return BytesIO(create(t, kind, False))
    cell = load_workbook(stream("xlsx"))["Data 1"]["B2"]
    assert cell.value == 3200 and cell.number_format == '"> "General'
    assert Document(stream("docx")).tables[0].cell(1, 1).text == "> 3200"
    assert "> 3200" in PdfReader(stream("pdf")).pages[0].extract_text()
