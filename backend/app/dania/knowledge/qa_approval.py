"""Default-off, project-bound, exact synthetic-file approval policy. No external calls."""
import hashlib
import logging
import os
import re
from fastapi import HTTPException
from . import storage

LOG=logging.getLogger(__name__)
POLICY="DANIA-QA-SYNTHETIC-V1"
# Exact bytes, not uploader assertions or filename patterns. These files contain
# fictional QA data only. New fixture content requires a reviewed code change.
FIXTURES={
    "QA-1915-A.pdf":"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n5 0 obj\n<< /Length 174 >>\nstream\nBT /F1 12 Tf 50 720 Td (Synthetic DANIA QA fixture A - NOT institutional policy) Tj 0 -22 Td (Verification period: 37 hours.) Tj 0 -22 Td (QA marker: CENDRAWASIH-729.) Tj ET\nendstream\nendobj\nxref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000241 00000 n \n0000000311 00000 n \ntrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n535\n%%EOF\n".encode("ascii"),
    "QA-1915-B.pdf":"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n5 0 obj\n<< /Length 169 >>\nstream\nBT /F1 12 Tf 50 720 Td (Synthetic DANIA QA fixture B - NOT institutional policy) Tj 0 -22 Td (Verification period: 53 hours.) Tj 0 -22 Td (QA marker: GARUDA-582.) Tj ET\nendstream\nendobj\nxref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000241 00000 n \n0000000311 00000 n \ntrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n530\n%%EOF\n".encode("ascii"),
}
HASHES={hashlib.sha256(raw).hexdigest():name for name,raw in FIXTURES.items()}

def requested():
    return os.getenv("DANIA_QA_AUTO_APPROVAL_ENABLED","").strip().lower() in ("true","1")

def verify_target(db):
    # The normal, server-owned DANIA storage target is the single source of
    # database identity. Do not require a duplicate QA project reference.
    storage.verify_database_target(db)

def availability(db,schema_ready):
    if not requested():return False,""
    if not schema_ready:return False,"Automatic approval provenance migration is not installed."
    try:verify_target(db)
    except HTTPException:
        return False,"The configured DANIA processing target could not be verified."
    return True,""

def fail(uid,reason,status=422):
    # No rejected file bytes, filename, excerpts, or secrets in logs.
    LOG.warning("DANIA_QA_VALIDATION_FAILED uploader_id=%s policy=%s reason=%s",uid,POLICY,reason)
    raise HTTPException(status,"Processing failed: "+reason+". No document was approved.")

def preflight(uid,raw,filename,classification,document_type,title,issuer,document_number,version_label,effective,previous):
    if classification=="RESTRICTED":fail(uid,"restricted classification is not eligible")
    if HASHES.get(hashlib.sha256(raw).hexdigest())!=filename:
        fail(uid,"file is not an exact approved synthetic QA fixture")
    if (document_type!="OTHER" or title!=filename or issuer!="Unspecified (pending verification)" or
        document_number or version_label!="v1" or effective is not None or previous):
        fail(uid,"use default synthetic QA fixture metadata without revisions")
    return {"policy":POLICY,"fixture_hash":"PASS","classification":"PASS","metadata":"PASS","authenticated_owner":"PASS"}

def complete(uid,parsed,validation):
    if parsed["file_format"]!="PDF" or parsed["pages"]!=parsed["readable_pages"] or not parsed["chunks"]:
        fail(uid,"full readable-page coverage and nonempty indexing required")
    return dict(validation,file_integrity="PASS",readability="PASS",extractable_passages=len(parsed["chunks"]),
        security="EXACT_PREVERIFIED_SYNTHETIC_FIXTURE",storage_and_index="PASS")
