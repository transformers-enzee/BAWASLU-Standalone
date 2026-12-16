"""DANIA-only bounded PDF, Word, Excel and CSV ingestion. Local OCR; no model or network."""
import io
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
import csv
import zipfile
import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath
from fastapi import HTTPException

MAX_BYTES=5*1024*1024
MAX_PAGES=80
MAX_CHARS=160000

def extract_pdf(filename, raw, *, allow_empty=False):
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
            try:value=" ".join((page.extract_text() or "").split())
            except Exception:value="" # a damaged text layer is not a reason to discard every other page
            if not value:continue
            readable+=1;total+=len(value)
            if total>MAX_CHARS:
                raise HTTPException(422,"PDF text exceeds 160,000 characters; split the document")
            for seq,start in enumerate(range(0,len(value),1400),1):
                chunks.append({"page":number,"sequence":seq,"section_label":"","text_content":value[start:start+1600]})
        # Scan graphics even when selectable text is already present.
        from . import visual
        deadline=time.monotonic()+45
        with tempfile.TemporaryDirectory(prefix="dania-visual-ocr-") as tmp:
            folder=Path(tmp);path=folder/"original.pdf";path.write_bytes(raw)
            # Prioritize missing text pages over optional enrichment of
            # already-readable pages. Late scanned appendices must get OCR time.
            indexed={c["page"] for c in chunks}
            ordered=sorted(enumerate(reader.pages,1),key=lambda item:(item[0] in indexed,item[0]))
            for number,page in ordered:
                if time.monotonic()>=deadline or total>=MAX_CHARS:break
                if number in indexed and not visual.visual_page(page):continue
                value=visual.ocr_page(path,number,folder,deadline)
                if not value and number not in indexed and recovery_tools_ready() and time.monotonic()<deadline:
                    try:value,_=_recover_page(path,number,deadline,folder)
                    except HTTPException:pass
                if not value or not any(c.isalnum() for c in value):continue
                existing=[c for c in chunks if c["page"]==number]
                # Separate evidence provenance; never replace native passages.
                if value in " ".join(c["text_content"] for c in existing):continue
                value=value[:MAX_CHARS-total]
                if not value:continue
                if not existing:readable+=1
                total+=len(value)
                seq=max((c["sequence"] for c in existing),default=0)
                for offset,start in enumerate(range(0,len(value),1400),1):
                    chunks.append({"page":number,"sequence":seq+offset,"section_label":visual.OCR_LABEL,
                                   "text_content":value[start:start+1600]})
        chunks.sort(key=lambda c:(c["page"],c["sequence"]))
        if not chunks and not allow_empty:raise HTTPException(422,"No selectable text; OCR is required before upload")
        return {"pages":pages,"readable_pages":readable,"extracted_chars":total,"chunks":chunks}
    except HTTPException:raise
    except Exception as exc:
        raise HTTPException(422,"Invalid or unreadable PDF") from exc

# Recovery is deliberately separate from the upload path. It runs locally,
# never sends the original to an external model or web service.
def recovery_tools_ready():
    return all(shutil.which(x) for x in ("pdftotext","pdftoppm","tesseract"))

def _structurally_blank(page):
    # Only confidently non-painting operators, no interactive annotations.
    # Unknown operations, images, paths, text-showing operators and forms
    # are not classified as blank.
    if page.get("/Annots"):return False
    stream=page.get_contents()
    if stream is None:return True
    allowed={b"q",b"Q",b"cm",b"BT",b"ET",b"Tf",b"TL",b"Tc",b"Tw",b"Tz",b"Ts",b"Tr",b"Td",b"TD",b"Tm",b"T*"}
    return all(op in allowed for _,op in stream.operations)

def _recover_page(path,number,deadline,folder):
    def run(command):
        remaining=deadline-time.monotonic()
        if remaining<=0:raise HTTPException(422,"PDF recovery time limit reached; split or OCR the PDF locally")
        try:
            result=subprocess.run(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                timeout=min(10,remaining),check=True)
            if len(result.stdout)>MAX_CHARS*4:raise HTTPException(422,"Recovered page exceeds text limit")
            return " ".join(result.stdout.decode("utf-8",errors="replace").split())
        except (subprocess.SubprocessError,OSError):
            return ""
    value=run(["pdftotext","-f",str(number),"-l",str(number),"-enc","UTF-8",str(path),"-"])
    if value and any(c.isalnum() for c in value):return value,"PDF text recovery"
    prefix=str(folder/"page")
    run(["pdftoppm","-f",str(number),"-l",str(number),"-scale-to", "1800","-gray","-singlefile",str(path),prefix])
    raster=Path(prefix+".pgm")
    if not raster.is_file():return "",""
    try:
        value=run(["tesseract",str(raster),"stdout","-l","ind+eng","--psm","3"])
        if not value and time.monotonic()<deadline:
            value=run(["tesseract",str(raster),"stdout","-l","ind+eng","--psm","11"])
        if not value and time.monotonic()<deadline:
            value=run(["tesseract",str(raster),"stdout","-l","eng","--psm","6"])
        return value,"OCR text - verify original"
    finally:
        raster.unlink(missing_ok=True)

def recover_pdf(filename,raw,existing_pages,expected_pages,existing_chars,*,allow_partial=False):
    # Add only missing pages; preserve all existing passage IDs and evidence.
    # The explicit reviewer recovery endpoint remains atomic. The durable
    # worker can retain successfully recovered pages across attempts.
    from pypdf import PdfReader
    if not filename.lower().endswith(".pdf") or not raw.startswith(b"%PDF-") or len(raw)>MAX_BYTES:
        raise HTTPException(422,"Invalid stored PDF")
    deadline=time.monotonic()+(90 if allow_partial else 45)
    try:
        reader=PdfReader(io.BytesIO(raw),strict=False)
        if reader.is_encrypted or len(reader.pages)!=expected_pages or not 1<=expected_pages<=MAX_PAGES:
            raise HTTPException(422,"Stored PDF page count or encryption prevents recovery")
        chunks=[];blank=[];ocr=[];failed=[];total=existing_chars
        with tempfile.TemporaryDirectory(prefix="dania-pdf-") as tmp:
            folder=Path(tmp);path=folder/"original.pdf";path.write_bytes(raw)
            for number,page in enumerate(reader.pages,1):
                if number in existing_pages:continue
                if time.monotonic()>deadline:
                    if allow_partial:failed.append(number);continue
                    raise HTTPException(422,"PDF recovery time limit reached; split or OCR the PDF locally")
                stream=page.get_contents()
                if stream is not None and len(stream.get_data())>8*1024*1024:
                    if allow_partial:failed.append(number);continue
                    raise HTTPException(422,"PDF page content is too large")
                try:value=" ".join((page.extract_text() or "").split())
                except Exception:value=""
                label=""
                if not value and _structurally_blank(page):
                    blank.append(number);continue
                if not value and recovery_tools_ready():
                    try:value,label=_recover_page(path,number,deadline,folder)
                    except HTTPException:
                        if not allow_partial:raise
                        value=""
                if not value or not any(c.isalnum() for c in value):
                    failed.append(number);continue
                if label.startswith("OCR"):ocr.append(number)
                if total+len(value)>MAX_CHARS:
                    if allow_partial:failed.append(number);continue
                    raise HTTPException(422,"Recovered PDF exceeds 160,000 characters; split the document")
                total+=len(value)
                for seq,start in enumerate(range(0,len(value),1400),1):
                    chunks.append({"page":number,"sequence":seq,"section_label":label,"text_content":value[start:start+1600],"locator_kind":"PDF_PAGE"})
        if failed and not allow_partial:
            raise HTTPException(422,"Could not recover pages "+", ".join(map(str,failed))+". Original and existing index unchanged. OCR the PDF locally and contact support if retry still fails.")
        return {"chunks":chunks,"extracted_chars":total,"blank_pages":blank,"ocr_pages":ocr,"pages":expected_pages,"failed_pages":failed}
    except HTTPException:raise
    except Exception:
        raise HTTPException(422,"Stored PDF could not be reprocessed; original and existing index unchanged") from None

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

def extract_document(filename,raw,*,allow_empty_pdf=False):
    fmt=filename.rsplit(".",1)[-1].upper()
    if not raw or len(raw)>MAX_BYTES or fmt not in ("PDF","DOCX","XLSX","CSV"):
        raise HTTPException(422,"Select a PDF, DOCX, XLSX or UTF-8 CSV of at most 5 MB")
    try:
        if fmt=="PDF":
            out=extract_pdf(filename,raw,allow_empty=allow_empty_pdf)
            out["file_format"]=fmt
            for c in out["chunks"]:c["locator_kind"]="PDF_PAGE"
            return out
        if fmt=="DOCX":return _nonpdf(_word(raw),"WORD_SECTION",fmt)
        if fmt=="XLSX":return _nonpdf(_excel(raw),"SHEET_RANGE",fmt)
        return _nonpdf(_csv(raw),"CSV_ROW",fmt)
    except HTTPException:raise
    except Exception:
        raise HTTPException(422,"Invalid or unsupported document content") from None
