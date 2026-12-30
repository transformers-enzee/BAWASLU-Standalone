"""Render an authorized snapshot. Export never invokes the model."""

from io import BytesIO
import re
from xml.sax.saxutils import escape, quoteattr
from app.ai5.export import _font, _docx_cited
from .contract import message

TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def grid(rows, i):
    """Recognize rectangular pipe tables without dropping ambiguous content."""

    def cells(row):
        return [
            v.strip().replace(r"\|", "|") for v in re.split(r"(?<!\\)\|", row[1:-1])
        ]

    if i + 2 >= len(rows) or not all(
        r.startswith("|") and r.endswith("|") for r in rows[i : i + 3]
    ):
        return None
    head, rule = map(cells, rows[i : i + 2])
    if (
        not 2 <= len(head) <= 16
        or len(head) != len(rule)
        or not all(re.fullmatch(r":?-+:?", x) for x in rule)
    ):
        return None
    data = [head]
    for line in rows[i + 2 :]:
        if not line.startswith("|") or not line.endswith("|"):
            break
        values = cells(line)
        if len(values) != len(head):
            return None
        data.append(values)
    return data


def lines(t, trail):
    for b in t["blocks"]:
        rows = [s.strip() for s in b["text"].splitlines() if s.strip()]
        skip = 0
        heading = None
        for i, row in enumerate(rows):
            if i < skip:
                continue
            data = grid(rows, i)
            if data:
                skip = i + len(data) + 1
                heading = None
                yield 0, data, b["refs"] if skip == len(rows) else []
                continue
            heading = re.match(r"^(#{1,4})\s+(.+)", row)
            yield (
                (len(heading[1]), heading[2], [])
                if heading
                else (0, row, b["refs"] if i == len(rows) - 1 else [])
            )
        if rows and heading and b["refs"]:
            yield 0, "", b["refs"]
    if trail:
        yield (
            2,
            message(
                t["language"], "Research trail", "Jejak riset", "Jejak penyelidikan"
            ),
            [],
        )
        for item in t["trail"]:
            yield 0, item["query"], []
        for s in t["sources"]:
            yield 0, s["excerpt"][:600], [s["id"]]


def tables(t):
    for group in t["series"]:
        yield (
            " · ".join(group[k] for k in ("metric", "unit", "period", "population")),
            group["points"],
        )


def display_value(point):
    return (point.get("bound", "") + " " + str(point["value"])).strip()


def create(t, kind, trail):
    out = BytesIO()
    sources = {
        s["id"]: dict(
            s,
            title=" · ".join(
                filter(None, [s["title"], s.get("locator"), s.get("published_at")])
            ),
            read_status="READ",
            published_at="",
        )
        for s in t["sources"]
    }
    title = t["title"]
    rows = list(lines(t, trail))
    heads = message(
        t["language"],
        ["Label", "Value", "Source"],
        ["Label", "Nilai", "Sumber"],
        ["Label", "Nilai", "Sumber"],
    )
    if kind == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment

        wb = Workbook()
        sheet = wb.active
        sheet.title = "AI-7"

        def add(ws, row):
            ws.append(
                [
                    (
                        "'" + v
                        if isinstance(v, str)
                        and v.lstrip().startswith(("=", "+", "-", "@"))
                        else v
                    )
                    for v in row
                ]
            )

        add(sheet, [title, heads[2]])
        for _, line, refs in rows:
            names = " • ".join(sources[r]["title"] for r in refs)
            if isinstance(line, list):
                tab = wb.create_sheet("Table " + str(len(wb.worksheets)))
                add(sheet, [tab.title, names])
                for row in line:
                    add(tab, row)
            else:
                add(sheet, [line, names])
        for i, (label, points) in enumerate(tables(t), 1):
            tab = wb.create_sheet("Data " + str(i))
            add(tab, [label, heads[1], heads[2]])
            for point in points:
                src = sources[point["source"]]
                add(tab, [point["label"], point["value"], src["title"]])
                if point.get("bound"):
                    tab.cell(
                        tab.max_row, 2
                    ).number_format = f'"{point["bound"]} "General'
                if src.get("url"):
                    tab.cell(tab.max_row, 3).hyperlink = src["url"]
        refs = wb.create_sheet(heads[2])
        add(refs, [heads[2], "URL"])
        for s in sources.values():
            add(refs, [s["title"], s.get("url", "")])
            if s.get("url"):
                refs.cell(refs.max_row, 2).hyperlink = s["url"]
        for ws in wb:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = (
                    65 if col[0].column != 2 or ws == sheet else 32
                )
                col[0].font = Font(bold=True, color="FFFFFF")
                col[0].fill = PatternFill("solid", fgColor="164D54")
                for cell in col:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        wb.save(out)
    elif kind == "docx":
        from docx import Document

        doc = Document()
        doc.add_heading(title, 0)
        for level, line, refs in rows:
            if isinstance(line, list):
                tbl = doc.add_table(rows=0, cols=len(line[0]))
                tbl.style = "Table Grid"
                for row in line:
                    for cell, value in zip(tbl.add_row().cells, row):
                        cell.text = value.replace("**", "")
                if not refs:
                    continue
                line = ""
            p = doc.add_heading(level=level) if level else doc.add_paragraph()
            _docx_cited(p, line + "".join(f" [[{r}]]" for r in refs), sources)
        for label, points in tables(t):
            doc.add_heading(label, 2)
            table = doc.add_table(rows=1, cols=3)
            table.style = "Table Grid"
            for c, h in zip(table.rows[0].cells, heads):
                c.text = h
            for point in points:
                cells = table.add_row().cells
                cells[0].text = point["label"]
                cells[1].text = display_value(point)
                _docx_cited(
                    cells[2].paragraphs[0], "[[" + point["source"] + "]]", sources
                )
        doc.save(out)
    else:
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.pagesizes import A4

        font = _font()

        def para(line, refs=(), level=0):
            size = {0: 10, 1: 17, 2: 14}.get(level, 12)
            style = ParagraphStyle(
                "text",
                fontName=font,
                fontSize=size,
                leading=size * 1.4,
                spaceAfter=7,
                keepWithNext=int(bool(level)),
                textColor="#193D48",
            )
            text = escape(line.replace("**", ""))
            for key in refs:
                src = sources[key]
                name = escape(src["title"])
                if src.get("url"):
                    name = (
                        "<link href=" + quoteattr(src["url"]) + ">" + name + "</link>"
                    )
                text += ' <font color="#176B70" size="9">' + name + "</font>"
            return Paragraph(text, style)

        story = [para(title, level=1)]
        for level, line, refs in rows:
            if isinstance(line, list):
                # Split wide tables horizontally, retaining the row key on each panel.
                for start in range(1, len(line[0]), 4):
                    panel = [
                        [para(v) for v in [row[0], *row[start : start + 4]]]
                        for row in line
                    ]
                    story.append(
                        Table(
                            panel,
                            colWidths=[460 / len(panel[0])] * len(panel[0]),
                            repeatRows=1,
                            splitInRow=1,
                            style=TableStyle(
                                [
                                    ("BACKGROUND", (0, 0), (-1, 0), "#D5EFEC"),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ]
                            ),
                        )
                    )
                if not refs:
                    continue
                line = ""
            story.append(para(line, refs, level))
        for label, points in tables(t):
            story.append(para(label, level=2))
            cells = [[para(h) for h in heads]] + [
                [para(p["label"]), para(display_value(p)), para("", [p["source"]])]
                for p in points
            ]
            story.append(
                Table(
                    cells,
                    colWidths=[140, 75, 245],
                    repeatRows=1,
                    style=TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), "#D5EFEC"),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ]
                    ),
                )
            )
        SimpleDocTemplate(
            out, pagesize=A4, title=title, leftMargin=54, rightMargin=54
        ).build(story)
    return out.getvalue()
