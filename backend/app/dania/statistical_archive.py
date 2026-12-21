"""Historical official publication evidence for DANIA's Web-only statistics.

A bounded, versioned public source archive, not an answer cache. It is consulted
only after a real public research attempt, to fill unsupported historical
periods. Live evidence wins; conflicting live evidence is never overwritten.
The archived basis and original publication locator remain visible to users.
"""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from . import charts, statistics, statistical_leads, statistical_series

BASIS = "VERIFIED_PUBLIC_ARCHIVE"
CURRENT = re.compile(r"\b(?:latest|current|today|live[- ]only|real[- ]time|terbaru|terkini|hari ini|semasa|hanya (?:sumber )?langsung|langsung saja|tanpa (?:arsip|cache)|without (?:an )?archive)\b", re.I)
COMPLEX = re.compile(r"\b(?:legislatif|legislative|pileg|DPR|DPD|pilkada|local elections?|election results?|hasil suara|turnout|partisipasi|forecast|projection for|prediksi|proyeksikan|ramalan|sensus saja|census only|hypothetical|fictional|simulasi|andaikan|hipotetis|rekaan)\b", re.I)

def eligible_question(question):
    metric = statistics.metric(question)
    if metric not in ("population", "dpt") or not statistical_leads.national_request(question, metric):
        return None
    if CURRENT.search(question) or COMPLEX.search(question) or statistical_series._COMPLEX.search(question):
        return None
    if metric=="population" and not re.search(r"\bIndonesia\b",question,re.I):
        return None
    if not re.search(r"\b" + ("BPS" if metric == "population" else "KPU") + r"\b", question, re.I):
        return None
    return metric

def _load():
    with Path(__file__).with_name("statistical_archive.json").open(encoding="utf-8") as stream:
        doc = json.load(stream)
    if doc.get("schema") != 1 or not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", doc.get("verified_on", "")):
        return None
    return doc

def _row(publication, years, verified_on):
    metric = publication["metric"]
    url = publication["url"]
    domain = (urlsplit(url).hostname or "").lower()
    authority = "bps.go.id" if metric == "population" else "kpu.go.id"
    if urlsplit(url).scheme != "https" or not (domain == authority or domain.endswith("." + authority)):
        return None
    values = publication["values"]
    if metric == "population":
        if publication["unit"] != "thousand_people" or any(statistical_series._count(values[y], True) is None for y in years):
            return None
        # Only requested missing periods appear in the normalized evidence.
        # Original publication and unit are preserved; no interpolated values.
        header = "Metric | " + " | ".join(years)
        label = "Jumlah penduduk pertengahan tahun Indonesia (ribu jiwa)"
        excerpt = header + " :: " + label + " | " + " | ".join(values[y] for y in years)
    else:
        if publication["unit"] != "people" or len(years) != 1:
            return None
        year = years[0]
        total, domestic, overseas = [charts.number(x) for x in (values[year], publication["domestic"], publication["overseas"])]
        if any(n is None or n != int(n) or n <= 0 for n in (total, domestic, overseas)) or total != domestic + overseas:
            return None
        excerpt = "Tahun | DPT nasional | Dalam negeri | Luar negeri :: " + " | ".join((year, values[year], publication["domestic"], publication["overseas"]))
    return {
        "id": "WEB-ARCHIVE-" + publication["key"].upper(), "type": "PUBLIC_OFFICIAL",
        "title": publication["title"], "url": url, "resolved_url": url,
        "excerpt": excerpt, "read_status": "SAVED_SNAPSHOT", "basis": BASIS,
        "published_at": publication["published_at"], "consulted_at": verified_on,
        "section": publication["section"] + "; public archive checked " + verified_on,
        "reason": "Previously inspected official publication; live data unavailable for the selected periods.",
        "reliability": "OFFICIAL_PUBLICATION_ARCHIVE", "document_type": "OFFICIAL_STATISTICAL_ARCHIVE",
        "duplicate_of": "", "archive_periods": years,
        "search_dimensions": ["Official comparable statistical observation: " + y for y in years],
    }

def augment(public, question, today):
    """Add only missing, historical observations; never substitute for disabled search."""
    metric = eligible_question(question)
    if not metric or public.get("status") in ("NOT_SELECTED", "NOT_NEEDED", "SEARCH_DISABLED", "SEARCH_NOT_CONFIGURED", "PUBLIC_QUERY_BLOCKED"):
        return public
    targets = statistics.requested_years(question)
    if not targets or any(y >= str(today)[:4] for y in targets):
        return public
    rows = public.get("sources") or []
    if metric == "population":
        present = set()
        for row in rows:
            present.update(statistical_series.observation_values(row, targets))
    else:
        present = set(charts.dpt_observations(rows, targets, question))
    missing = set(targets) - present
    if not missing:
        return public
    try:
        doc = _load()
        if not doc or doc["verified_on"] > str(today)[:10]:
            return public
        added = []
        for publication in doc["publications"]:
            if publication["metric"] != metric:
                continue
            years = sorted(missing.intersection(publication["values"]))
            if not years:
                continue
            row = _row(publication, years, doc["verified_on"])
            if row:
                added.append(row)
                missing.difference_update(years)
    except (OSError, ValueError, KeyError, TypeError):
        return public
    if not added:
        return public
    # Keep the actually verified archive sources in the same bounded evidence
    # packet as live sources. Non-read leads remain traceable but not citable.
    return {
        **public, "sources": [*rows, *added], "statistical_archive_used": True,
        "status": "READ_SOURCES_AVAILABLE" if any(r.get("read_status") == "READ" for r in rows) else "PRIOR_READ_SNAPSHOT",
        "attempts": [*(public.get("attempts") or []), {
            "phase": "official historical publication archive", "status": "ARCHIVE_USED",
            "dimension": "Missing historical statistical observations", "discovered": len(added),
            "leads": [{"url": s["url"], "title": s["title"], "selected": True,
                       "read_status": "SAVED_SNAPSHOT", "reason": s["reason"]} for s in added],
        }],
    }

def note(answer, rows, language):
    """Only disclose archive use if the delivered answer cites an archive row."""
    text = str(answer.get("body", "")) + str(answer.get("table", {}))
    ids = set(charts.CITE.findall(text))
    used = [s for s in rows if s.get("id") in ids and s.get("basis") == BASIS]
    if not used:
        return
    if "Catatan sumber: sebagian" in text or "Nota sumber: sebahagian" in text or "Source note: some or all historical" in text:
        return
    wording = {
        "Indonesian": "Catatan sumber: sebagian atau seluruh angka historis berasal dari arsip publikasi resmi yang telah diperiksa sebelumnya, karena data langsung untuk periode tersebut tidak tersedia. Angka tersebut bukan hasil penelusuran langsung hari ini.",
        "Malay": "Nota sumber: sebahagian atau semua angka sejarah menggunakan arkib penerbitan rasmi yang telah disemak, kerana data langsung bagi tempoh tersebut tidak tersedia. Angka ini bukan hasil semakan langsung hari ini.",
        "English": "Source note: some or all historical figures come from previously checked official publication archives because live data for those periods was unavailable. They are not presented as a live retrieval today.",
    }
    answer["body"] = answer.get("body", "") + "\n\n" + wording.get(language, wording["English"]) + " " + " ".join("[["+s["id"]+"]]" for s in used)
