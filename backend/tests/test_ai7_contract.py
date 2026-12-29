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
