"""Presentation-only citations remain traceable in PDF and Word."""
import io
from zipfile import ZipFile
from lxml import etree
from pypdf import PdfReader
from app.dania import export


def turn():
    sources=[
        {"id":"RADAR-SUMMARY-1","type":"SAVED_RADAR_SUMMARY","title":"Monitoring summary","read_status":"SAVED_SNAPSHOT"},
        {"id":"SOCIAL-123","type":"SAVED_SOCIAL","title":"SmartRadar reviewed batch two","url":"https://example.invalid/post/123","read_status":"SAVED_SNAPSHOT","published_at":"2026-12-01"},
        {"id":"WEB-ONE","type":"PUBLIC_REPORT","title":"Official guidance","url":"https://example.invalid/law","read_status":"READ"},
        {"id":"DOC-1-P1","type":"SAVED_LEGAL","title":"Saved document","read_status":"SAVED_SNAPSHOT"},
        {"id":"SOCIAL-UNCITED","type":"SAVED_SOCIAL","title":"Uncited post","read_status":"SAVED_SNAPSHOT"},
        {"id":"WEB-UNREAD","type":"PUBLIC_REPORT","title":"Unread page","url":"https://example.invalid/unread","read_status":"SNIPPET_ONLY"},
    ]
    return {"turn_id":"f"*32,"question":"Synthetic citation test","sources":sources,"answer":{"title":"Evidence report","body":"**Important finding.** [[RADAR-SUMMARY-1]] [[SOCIAL-123]][[SOCIAL-123]] [[WEB-ONE]] [[DOC-1-P1]]","draft":"","table":{},"open_questions":[]}}


def test_pdf_compact_labels_and_destinations():
    reader=PdfReader(io.BytesIO(export.create_pdf(turn())))
    text="\n".join(p.extract_text() or "" for p in reader.pages)
    body,refs=text.split("Sources & References")
    assert all(x in body for x in ("[R1]","[R2]","[W1]","[D1]"))
    assert body.count("[R2]")==1
    assert "SmartRadar reviewed batch" not in body
    assert "SmartRadar reviewed batch two" in refs
    assert "Uncited post" not in refs and "Unread page" not in refs
    links=[a.get_object() for p in reader.pages for a in p.get("/Annots",[])]
    urls={str(a["/A"].get("/URI")) for a in links if a.get("/A")}
    assert {"https://example.invalid/post/123","https://example.invalid/law"}<=urls
    assert sum(bool(a.get("/Dest")) for a in links)>=2


def test_word_compact_labels_and_bookmarks():
    ns={"w":"http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with ZipFile(io.BytesIO(export.create_docx(turn()))) as z:
        root=etree.fromstring(z.read("word/document.xml"))
        rels=z.read("word/_rels/document.xml.rels").decode()
    text=" ".join(root.xpath("//w:t/text()",namespaces=ns))
    body,refs=text.split("Sources & References")
    assert all(x in body for x in ("[R1]","[R2]","[W1]","[D1]"))
    assert body.count("[R2]")==1
    assert "SmartRadar reviewed" not in body and "SmartRadar reviewed batch two" in refs
    anchors=set(root.xpath("//w:hyperlink/@w:anchor",namespaces=ns))
    bookmarks=set(root.xpath("//w:bookmarkStart/@w:name",namespaces=ns))
    assert {"dania_R1","dania_D1"}<=anchors<=bookmarks
    assert "https://example.invalid/post/123" in rels and "https://example.invalid/law" in rels
    assert "Uncited post" not in refs and "Unread page" not in refs


def test_reference_list_uses_exported_text_and_known_markdown_links():
    item=turn()
    item["answer"]["body"]="Prior answer [[SOCIAL-123]]"
    item["answer"]["draft"]="A different draft [official page](https://example.invalid/law). [[RADAR-SUMMARY-1]]"
    index=export._citation_index(item["sources"])
    assert [s["id"] for s in export._displayed_sources(item,"",index)]==["RADAR-SUMMARY-1","WEB-ONE"]
    assert [s["id"] for s in export._displayed_sources(item,"Revised draft [[DOC-1-P1]]",index)]==["DOC-1-P1"]
