"""DANIA-only bounded text PDF ingestion. No model, network, OCR or shared cache."""
import io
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
