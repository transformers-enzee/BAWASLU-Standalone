"""DANIA-only bounded PDF, Word, Excel and CSV ingestion. No model, network, OCR or shared cache."""
import io
import csv
import zipfile
import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath
from fastapi import HTTPException

MAX_BYTES=5*1024*1024
MAX_PAGES=80
MAX_CHARS=160000

def extract_pdf(filename, raw):
    if not filename.lower().endswith(".pdf") or not raw.startswith(b"%PDF-") or len(raw)>MAX_BYTES:
        raise HTTPException(422,"Select a text-based PDF of at most 5 MB")
    from pypdf import PdfReader
    try:
        reader=PdfReader(io.BytesIO(raw),strict=False)
        if reader.is_encrypted:
            raise HTTPException(422,"Encrypted PDFs are not supported")
        pages=len(reader.pages)
        if not 1<=pages<=MAX_PAGES:
            raise HTTPException(422,"PDF must contain 1–80 pages")
        chunks=[];readable=0;total=0
        for number,page in enumerate(reader.pages,1):
            stream=page.get_contents()
            if stream is not None and len(stream.get_data())>8*1024*1024:
                raise HTTPException(422,"PDF page content is too large")
            value=" ".join((page.extract_text() or "").split())
            if not value:continue
            readable+=1;total+=len(value)
            if total>MAX_CHARS:
                raise HTTPException(422,"PDF text exceeds 160,000 characters; split the document")
            for seq,start in enumerate(range(0,len(value),1400),1):
                chunks.append({"page":number,"sequence":seq,"section_label":"","text_content":value[start:start+1600]})
        if not chunks:raise HTTPException(422,"No selectable text; OCR is required before upload")
        return {"pages":pages,"readable_pages":readable,"extracted_chars":total,"chunks":chunks}
    except HTTPException:raise
    except Exception as exc:
        raise HTTPException(422,"Invalid or unreadable PDF") from exc

# Non-paginated formats use page=1 as an internal compatibility sentinel,
# never a citation; locator_kind and section_label identify real coordinates.
MAX_ROWS=5000
MAX_CELLS=50000
MAX_COLUMNS=100

def _office_package(raw,required):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)>1500 or sum(x.file_size for x in infos)>24*1024*1024:
                raise ValueError()
            if len({x.filename for x in infos})!=len(infos):raise ValueError()
            names=set()
            for x in infos:
                name=x.filename
                if x.flag_bits&1 or name.startswith("/") or chr(92) in name or ".." in PurePosixPath(name).parts or x.file_size>12*1024*1024:
                    raise ValueError()
                if x.file_size>1024*1024 and x.file_size>200*max(x.compress_size,1):raise ValueError()
                if "vbaproject" in name.lower() or "/embeddings/" in name.lower():raise ValueError()
                if name.lower().endswith((".xml",".rels")):
                    data=z.read(x).lower()
                    if b"<!doctype" in data or b"<!entity" in data or b"\x00" in data:raise ValueError()
                    # Guard sparse worksheet dimensions and Word merged cells
                    # before libraries expand them into Python structures.
                    if name.lower().endswith(".xml"):
                        root=ET.fromstring(z.read(x))
                        if root.tag.endswith("}worksheet"):
                            from openpyxl.utils.cell import coordinate_from_string,column_index_from_string
                            for element in root.iter():
                                tag=element.tag.rsplit("}",1)[-1]
                                if tag=="row" and int(element.get("r","1"))>MAX_ROWS:raise ValueError()
                                if tag=="c" and element.get("r"):
                                    col,row=coordinate_from_string(element.get("r"))
                                    if row>MAX_ROWS or column_index_from_string(col)>MAX_COLUMNS:raise ValueError()
                        if required=="word/document.xml":
                            for element in root.iter():
                                if element.tag.rsplit("}",1)[-1] in ("gridSpan","gridBefore","gridAfter"):
                                    for value in element.attrib.values():
                                        if not value.isdigit() or int(value)>MAX_COLUMNS:raise ValueError()
                names.add(name)
            if required not in names or "[Content_Types].xml" not in names:raise ValueError()
    except (ValueError,RuntimeError,zipfile.BadZipFile,NotImplementedError,ET.ParseError):
        raise HTTPException(422,"Unsafe, unsupported or oversized Office package") from None

def _clean(value):
    value=str(value)
    if any(ord(c)<32 and c not in "\r\n\t" for c in value):raise HTTPException(422,"Unsupported control characters")
    return " ".join(value.split())

def _nonpdf(items,kind,fmt):
    chunks=[];total=0
    for locator,value in items:
        value=_clean(value)
        if not value:continue
        total+=len(value)
        if total>MAX_CHARS:raise HTTPException(422,"Extracted text exceeds 160,000 characters; split the document")
        for start in range(0,len(value),1400):
            if len(chunks)>=MAX_CELLS:raise HTTPException(422,"Too many indexed passages")
            chunks.append({"page":1,"sequence":len(chunks)+1,"section_label":locator[:240],
                           "text_content":value[start:start+1600],"locator_kind":kind})
    if not chunks:raise HTTPException(422,"No extractable text or data")
    return {"pages":1,"readable_pages":1,"extracted_chars":total,"chunks":chunks,"file_format":fmt}

def _word(raw):
    from docx import Document
    from docx.text.paragraph import Paragraph
    from docx.table import Table
    _office_package(raw,"word/document.xml")
    doc=Document(io.BytesIO(raw))
    heading="";pnum=0;tnum=0;rows=0
    for block in doc.iter_inner_content():
        if isinstance(block,Paragraph):
            pnum+=1
            if pnum>MAX_ROWS:raise HTTPException(422,"Too many Word paragraphs")
            if (block.style.name or "").lower().startswith("heading") and block.text.strip():
                heading=_clean(block.text)[:150]
            yield f"{heading+' | ' if heading else ''}Body paragraph {pnum}",block.text
        elif isinstance(block,Table):
            tnum+=1
            for n,row in enumerate(block.rows,1):
                rows+=1
                if rows>MAX_ROWS or len(row.cells)>MAX_COLUMNS or any(cell.tables for cell in row.cells):
                    raise HTTPException(422,"Oversized or nested Word tables are not supported")
                yield f"Table {tnum}, row {n}", " | ".join(cell.text for cell in row.cells)

def _excel(raw):
    from openpyxl import load_workbook
    _office_package(raw,"xl/workbook.xml")
    book=load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    count=0;rows=0
    try:
        if len(book.worksheets)>40:raise HTTPException(422,"Too many worksheets")
        for sheet in book.worksheets:
            if sheet.sheet_state!="visible":continue
            if (sheet.max_row or 0)>MAX_ROWS or (sheet.max_column or 0)>MAX_COLUMNS:
                raise HTTPException(422,"Worksheet exceeds row or column limit")
            # Recalculate dimensions instead of trusting inaccurate declared dimensions.
            sheet.reset_dimensions()
            for row in sheet.iter_rows():
                rows+=1;count+=len(row)
                if rows>MAX_ROWS or count>MAX_CELLS or len(row)>MAX_COLUMNS:
                    raise HTTPException(422,"Workbook exceeds indexing limits")
                values=[cell for cell in row if cell.value is not None]
                if not values:continue
                first,last=values[0],values[-1]
                loc=f"{sheet.title}!{first.coordinate}:{last.coordinate}"
                yield loc," | ".join(f"{cell.coordinate}: {('[formula, not evaluated] ' if cell.data_type=='f' else '')}{_clean(cell.value)}" for cell in values)
    finally:book.close()

def _csv(raw):
    count=0
    for n,row in enumerate(csv.reader(io.StringIO(raw.decode("utf-8-sig"),newline=""),strict=True),1):
        count+=len(row)
        if n>MAX_ROWS or len(row)>MAX_COLUMNS or count>MAX_CELLS:
            raise HTTPException(422,"CSV exceeds indexing limits")
        if any(x.strip() for x in row):
            yield f"CSV record {n}, columns 1–{len(row)}"," | ".join(f"Column {j}: {_clean(v)}" for j,v in enumerate(row,1))

def extract_document(filename,raw):
    fmt=filename.rsplit(".",1)[-1].upper()
    if not raw or len(raw)>MAX_BYTES or fmt not in ("PDF","DOCX","XLSX","CSV"):
        raise HTTPException(422,"Select a PDF, DOCX, XLSX or UTF-8 CSV of at most 5 MB")
    try:
        if fmt=="PDF":
            out=extract_pdf(filename,raw)
            out["file_format"]=fmt
            for c in out["chunks"]:c["locator_kind"]="PDF_PAGE"
            return out
        if fmt=="DOCX":return _nonpdf(_word(raw),"WORD_SECTION",fmt)
        if fmt=="XLSX":return _nonpdf(_excel(raw),"SHEET_RANGE",fmt)
        return _nonpdf(_csv(raw),"CSV_ROW",fmt)
    except HTTPException:raise
    except Exception:
        raise HTTPException(422,"Invalid or unsupported document content") from None
