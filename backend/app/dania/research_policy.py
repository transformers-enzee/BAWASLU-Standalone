"""DANIA-specific source policy. Weights express intent, never fabricated evidence."""
import re
from urllib.parse import urlsplit

DEFAULT_WEIGHTS = {"WWW": 80, "KD": 10, "SMARTRADAR": 10}
BAWASLU_LEGAL = re.compile(r"\b(?:bawaslu|perbawaslu|jdih|pemilu|pemilihan|election oversight|electoral oversight|election supervision|election administration)\b", re.I)
MONITORING_REQUEST = re.compile(r"\b(?:smart\s*radar|social listening|candidate listening|candidate tracking|watchlist|captured posts?|saved (?:posts?|records?|monitoring)|data pemantauan|postingan tersimpan)\b", re.I)
CONCEPTUAL = re.compile(r"^\s*(?:what is|define|meaning of|apa itu|apakah itu|maksud|pengertian)\b", re.I)

def legal_topic(question):
    return bool(BAWASLU_LEGAL.search(question or ""))

def official_legal_rank(url):
    try:
        host = (urlsplit(str(url)).hostname or "").lower().rstrip(".")
    except ValueError:
        return 5
    def domain(name):
        return host == name or host.endswith("." + name)
    if domain("jdih.bawaslu.go.id"): return 0
    if domain("bawaslu.go.id"): return 1
    if any(domain(d) for d in ("peraturan.bpk.go.id", "peraturan.go.id", "jdihn.go.id", "jdih.setneg.go.id")): return 2
    if domain("kpu.go.id") or host.endswith(".go.id"): return 3
    return 4

def default_monitoring(question):
    # Never inspect a private registry merely because the user asks about
    # elections, a public figure, or what social listening means.
    return bool(MONITORING_REQUEST.search(question or "") and not CONCEPTUAL.search(question or ""))

def source_weights(*, document=False, monitoring=False, explicit=None):
    if explicit == "PDF_ONLY": return {"WWW": 0, "KD": 100, "SMARTRADAR": 0}
    if explicit == "WWW_ONLY": return {"WWW": 100, "KD": 0, "SMARTRADAR": 0}
    if explicit == "WEB_SMARTRADAR": return {"WWW": 90, "KD": 0, "SMARTRADAR": 10}
    if explicit == "SMARTRADAR_ONLY": return {"WWW": 0, "KD": 0, "SMARTRADAR": 100}
    if document: return {"WWW": 20, "KD": 80, "SMARTRADAR": 0}
    if monitoring: return {"WWW": 90, "KD": 0, "SMARTRADAR": 10}
    return {"WWW": 100, "KD": 0, "SMARTRADAR": 0}
