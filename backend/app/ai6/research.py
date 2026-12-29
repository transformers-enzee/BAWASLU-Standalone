"""AI6 public research boundary, reusing the AI5 read-only WWW engine."""
from typing import Callable, Optional
from .quality import country_coverage, gaps_to_research, is_legal_request, primary_legal_evidence
from . import evidence_guidance


def collect_public(
    public_query: Optional[str], *, as_of: str, key: str, model: str, base: str,
    enabled: bool = True, private_context: bool = False,
    provider: Optional[Callable] = None, public_guard: Optional[Callable] = None,
    gap_filler: Optional[Callable] = None,
) -> dict:
    """Accept only a separately selected public query, never conversation history.

    The caller must classify the query and set private_context before invoking
    this boundary. The legacy lexical guard is an extra check, not a DLP system.
    Source discovery leads are not eligible evidence unless actually read.
    """
    def unavailable(status):
        return {"status": status, "sources": [], "read_count": 0,
                "as_of": None, "attempts": [], "dimensions": [], "coverage": []}

    if not enabled:
        return unavailable("NOT_SELECTED")
    if private_context:
        return unavailable("PUBLIC_QUERY_BLOCKED")
    if public_query is None:
        return unavailable("PUBLIC_QUERY_NOT_PROVIDED")
    if not isinstance(public_query, str) or not public_query.strip() or len(public_query) > 3200:
        return unavailable("INVALID_PUBLIC_QUERY")
    query = public_query.strip()
    if public_guard is None:
        from app.unified_ai.contract import safe_for_public
        public_guard = safe_for_public
    if not public_guard(query):
        return unavailable("PUBLIC_QUERY_BLOCKED")
    if not key:
        return unavailable("SEARCH_NOT_CONFIGURED")
    use_builtin_provider = provider is None
    if provider is None:
        from app.ai5.web import research
        provider = research
    try:
        result = provider(query, key, model, base, as_of)
    except Exception:
        # Never expose exceptions that could contain credentials or query text.
        return unavailable("SEARCH_FAILED")
    if not isinstance(result, dict) or not isinstance(result.get("sources"), list):
        return unavailable("INVALID_PROVIDER_RESPONSE")
    eligible = []
    seen = set()
    for row in result["sources"]:
        if not isinstance(row, dict):
            continue
        sid = row.get("id")
        if (not isinstance(sid, str) or not sid or sid in seen
                or not str(row.get("type", "")).startswith("PUBLIC_")
                or row.get("read_status") != "READ"
                or not isinstance(row.get("excerpt"), str)
                or not row["excerpt"].strip()):
            continue
        eligible.append(dict(row))
        seen.add(sid)
    # AI-6 only: if a requested country or primary legal text has no READ
    # evidence, make one bounded public-only recovery attempt. We never count
    # discovered snippets or inaccessible URLs as verified research.
    gaps = gaps_to_research(query, eligible)
    # Multi-part nonlegal research needs source evidence for EACH requested
    # answer component. The old rescue only handled geography/statutes.
    # Keep a single bounded public-source gap call and the existing READ
    # eligibility/SSRF boundary; never change shared AI5 WWW research.
    if eligible and len(gaps) < 4 and not is_legal_request(query):
        gaps = (gaps + evidence_guidance.unresolved_public_facets(
            query, eligible, max_gaps=4 - len(gaps)))[:4]
    recovery_status = "NOT_NEEDED" if not gaps else "NOT_CONFIGURED"
    # Offline/injected providers must never implicitly invoke real web tools.
    # Production uses the default provider and can do a bounded gap rescue.
    if gaps and (gap_filler is not None or use_builtin_provider):
        if gap_filler is None:
            from app.ai5.web import fill_answer_gaps
            gap_filler = fill_answer_gaps
        known_urls = {str(s.get("resolved_url") or s.get("url") or "").split("#")[0]
                      for s in eligible if s.get("url")}
        try:
            recovered = gap_filler(query, gaps, key, model, base, as_of, known_urls)
            if not isinstance(recovered, dict):
                recovered = {}
            recovery_status = "ATTEMPTED"
            for row in recovered.get("sources") or []:
                if not isinstance(row, dict):
                    continue
                sid = row.get("id")
                url = str(row.get("resolved_url") or row.get("url") or "").split("#")[0]
                if (not isinstance(sid, str) or not sid or sid in seen
                        or (url and url in known_urls)
                        or not str(row.get("type", "")).startswith("PUBLIC_")
                        or row.get("read_status") != "READ"
                        or not isinstance(row.get("excerpt"), str)
                        or not row["excerpt"].strip()):
                    continue
                eligible.append(dict(row))
                seen.add(sid)
                if url:
                    known_urls.add(url)
            eligible = eligible[:34]
            result["attempts"] = (list(result.get("attempts") or [])
                                  + list(recovered.get("attempts") or [])[:4])[:40]
        except Exception:
            # A search provider failure is not evidence that the country or
            # law has no information. Keep the original independently read pages.
            recovery_status = "UNAVAILABLE"
    # Legal QA02: the official Bawaslu duty profile is known and has a
    # stable public URL. When discovery fails to produce substantive duties,
    # read that URL through the EXISTING SSRF-hardened HTTPS page reader.
    # Its title/URL alone never counts: only a successful READ passage enters
    # the evidence packet. This never runs with injected test providers.
    official_duties_read = "NOT_NEEDED"
    if use_builtin_provider and is_legal_request(query):
        from .legal import is_duties_question, has_official_duties
        if is_duties_question(query) and not has_official_duties(eligible):
            url = "https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban"
            known = {str(row.get("resolved_url") or row.get("url") or "").split("#")[0]
                     for row in eligible}
            if url not in known and len(eligible) < 34:
                official_duties_read = "UNAVAILABLE"
                try:
                    from app.unified_ai.web import read_page
                    page = read_page({
                        "url": url,
                        "title": "Tugas, Wewenang, dan Kewajiban Bawaslu",
                        "snippet": "",
                    })
                    if (isinstance(page, dict)
                            and page.get("read_status") == "READ"
                            and page.get("type") == "PUBLIC_OFFICIAL"
                            and str(page.get("excerpt") or "").strip()):
                        # Check actual content, not merely domain status.
                        page["id"] = next(
                            "WEB-AI6-DUTIES-" + str(index)
                            for index in range(1, 100)
                            if "WEB-AI6-DUTIES-" + str(index) not in seen)
                        page["basis"] = "LIVE_PUBLIC_LOOKUP"
                        page["consulted_at"] = as_of
                        if has_official_duties([page]):
                            eligible.append(page)
                            seen.add(page["id"])
                            official_duties_read = "READ"
                except Exception:
                    # A failed public read cannot become fabricated evidence.
                    official_duties_read = "UNAVAILABLE"
    result["ai6_direct_official_duties_read"] = official_duties_read
    # QA04: general news retrieval can miss the actual procedural account.
    # Attempt at most two known official URLs through the existing guarded
    # HTTPS reader, and admit only independently READ text with real stages.
    # An inaccessible URL, metadata or discovery snippet never counts.
    # Injected test providers never trigger live network requests.
    official_process_read = "NOT_NEEDED"
    if use_builtin_provider:
        from .procedure import is_process_question, has_official_process
        if is_process_question(query) and not has_official_process(eligible):
            procedure_urls = (
                ("https://bandarlampung.bawaslu.go.id/berita/"
                 "bawaslupedia-bawaslu-jelaskan-enam-tahapan-"
                 "penanganan-pelanggaran-pemilu",
                 "BawasluPedia: Enam Tahapan Penanganan Pelanggaran Pemilu"),
                ("https://bojonegoro.bawaslu.go.id/berita/"
                 "diskusi-ngopeni-bawaslu-bojonegoro-perdalam-kajian-awal-"
                 "dan-alur-penanganan-pelanggaran",
                 "Bawaslu Bojonegoro: Kajian Awal dan Alur Penanganan Pelanggaran"),
            )
            known = {str(row.get("resolved_url") or row.get("url") or "").split("#")[0]
                     for row in eligible}
            for url, title in procedure_urls:
                if has_official_process(eligible) or len(eligible) >= 34:
                    break
                if url in known:
                    continue
                known.add(url)
                official_process_read = "UNAVAILABLE"
                try:
                    from app.unified_ai.web import read_page
                    page = read_page({
                        "url": url, "title": title, "snippet": "",
                    })
                    if (isinstance(page, dict)
                            and page.get("read_status") == "READ"
                            and page.get("type") == "PUBLIC_OFFICIAL"
                            and str(page.get("excerpt") or "").strip()):
                        page["id"] = next(
                            "WEB-AI6-PROCEDURE-" + str(i)
                            for i in range(1, 100)
                            if "WEB-AI6-PROCEDURE-" + str(i) not in seen)
                        page["basis"] = "LIVE_PUBLIC_LOOKUP"
                        page["consulted_at"] = as_of
                        if has_official_process([page]):
                            eligible.append(page)
                            seen.add(page["id"])
                            official_process_read = "READ"
                except Exception:
                    # An inaccessible official page must not become evidence.
                    continue
    result["ai6_direct_official_process_read"] = official_process_read
    # The shared reader extracts only the first eight PDF pages. For a
    # specific national Pemilu report-procedure question, read the actual
    # Pasal 15-17 pages of ONE exact official regulation via an independent
    # bounded, public-IP-pinned AI6-only PDF reader. Never treat a general
    # JDIH listing or law TITLE as the text of those provisions.
    primary_pdf_read = "NOT_NEEDED"
    primary_direct_read = False
    from .context import is_plenary_followup
    qa04_plenary_followup = bool(
        use_builtin_provider and is_plenary_followup(query))
    if use_builtin_provider:
        from .procedure import is_process_question, has_primary_report_sequence
        import re
        national_process = bool(
            (qa04_plenary_followup
             or (is_process_question(query)
                 and re.search(r"\bpemilu\b", query, re.I)))
            and not re.search(r"\b(?:pilkada|pemilihan\s+kepala\s+daerah)\b",
                              query, re.I))
        from . import plenary_recovery
        existing_early = (
            plenary_recovery.verified_early_source(eligible)
            if qa04_plenary_followup else None)
        # The generic "has primary process" check accepts an unrelated
        # official HTML excerpt naming Pasal 15/16/17. That is not enough
        # for the TWO-stage comparison; require the complete verified
        # legal PDF excerpt with its original provenance and exact ID.
        from .qa04_full_process import wants_full_report_process
        qa04_complete_requested = bool(
            not qa04_plenary_followup and wants_full_report_process(query))
        # QA04 full-process questions must fetch actual enacted law even if
        # an HTML excerpt already mentions early articles by number.
        early_needed = bool(national_process and (
            existing_early is None if qa04_plenary_followup
            else (qa04_complete_requested
                  or not has_primary_report_sequence(eligible))))
        if existing_early is not None:
            eligible.remove(existing_early)
            eligible.insert(0, existing_early)
            primary_pdf_read = "EXISTING_VERIFIED_READ"
        elif early_needed:
            primary_pdf_read = "UNAVAILABLE"
            try:
                from .law_sources import read_primary_process_provisions, SOURCE_ID
                page = read_primary_process_provisions()
                valid = (
                    plenary_recovery.verified_early_source([page])
                    if qa04_plenary_followup
                    else bool(page and has_primary_report_sequence([page])))
                if valid and page.get("id") == SOURCE_ID:
                    primary_direct_read = (
                        page.pop("_ai6_verified_direct_reader", False) is True)
                    # A discovery source may have accidentally used this ID
                    # without primary-PDF provenance. Replace that untrusted
                    # candidate with the independently validated actual PDF.
                    eligible = [row for row in eligible
                                if row.get("id") != SOURCE_ID]
                    seen.discard(SOURCE_ID)
                    page["consulted_at"] = as_of
                    eligible.insert(0, page)
                    seen.add(SOURCE_ID)
                    primary_pdf_read = "READ"
            except Exception:
                primary_pdf_read = "UNAVAILABLE"
    result["ai6_direct_primary_pdf_read"] = primary_pdf_read

    # A comparison of the two plenaries needs enacted later provisions,
    # not solely the early (Pasal 15-17) intake/review text. Restrict this
    # extra read to the precise public legal follow-up, and never make
    # unrequested network calls when an offline provider was injected.
    later_plenary_read = "NOT_NEEDED"
    if qa04_plenary_followup:
        from .law_sources import FOLLOWUP_SOURCE_ID, read_primary_plenary_provisions

        existing = plenary_recovery.verified_later_source(eligible)
        if existing is not None:
            eligible.remove(existing)
            eligible.insert(0, existing)
            later_plenary_read = "EXISTING_VERIFIED_READ"
        else:
            later_plenary_read = "UNAVAILABLE"
            try:
                page = read_primary_plenary_provisions()
                if plenary_recovery.verified_later_source([page]):
                    eligible = [row for row in eligible
                                if row.get("id") != FOLLOWUP_SOURCE_ID]
                    seen.discard(FOLLOWUP_SOURCE_ID)
                    page["consulted_at"] = as_of
                    eligible.insert(0, page)
                    seen.add(FOLLOWUP_SOURCE_ID)
                    later_plenary_read = "READ"
            except Exception:
                later_plenary_read = "UNAVAILABLE"
    result["ai6_direct_later_plenary_pdf_read"] = later_plenary_read

    # QA04 requested the COMPLETE public-report procedure, not only its
    # registration phase. The standard reader captures only Pasal 15-17;
    # independently extract 26-30, 36-37, 43-49 when this SAME request
    # actually validated the early primary PDF. The extra read never runs
    # in injected/offline test providers or in the QA04B-only path.
    full_procedure_read = "NOT_NEEDED"
    if (use_builtin_provider and national_process
            and not qa04_plenary_followup and qa04_complete_requested):
        full_procedure_read = "UNAVAILABLE"
        if primary_direct_read:
            try:
                from .qa04_full_process import (
                    read_extended_report_law, verified_full_sources)
                added = read_extended_report_law()
                if len(added) == 3:
                    candidate = [s for s in eligible
                                 if s.get("id") not in {v["id"] for v in added}]
                    candidate = candidate[:1] + added + candidate[1:]
                    if verified_full_sources(candidate):
                        eligible = candidate[:34]
                        seen.update(s["id"] for s in added)
                        full_procedure_read = "READ"
            except Exception:
                full_procedure_read = "UNAVAILABLE"
    result["ai6_direct_full_procedure_read"] = full_procedure_read
    if qa04_plenary_followup:
        # A non-empty search result is not proof the TWO articles needed
        # for this legal comparison were actually read. Expose both checks
        # independently to the AI6 endpoint and to regression tests.
        result["ai6_primary_evidence_groups"] = {
            "early": "VERIFIED_READ" if (
                plenary_recovery.verified_early_source(eligible)) else "UNAVAILABLE",
            "later": "VERIFIED_READ" if (
                plenary_recovery.verified_later_source(eligible)) else "UNAVAILABLE",
        }

    # Prefer a proven national Pemilu case whenever one is actually READ.
    # Two fixed Bawaslu URLs give resilience to regionally unavailable pages;
    # no search snippets, metadata, Pilkada articles or undocumented cases
    # are promoted to evidence. Record safe probe outcomes for QA diagnostics.
    pemilu_case_read = "NOT_NEEDED"
    pemilu_case_probes = []
    national_case_source_id = ""
    if use_builtin_provider and national_process and re.search(
            r"\b(?:contoh\s+kasus|contoh\s+nyata|case\s+example|"
            r"real[- ]?case|case\s+study|practical\s+example)\b",
            query, re.I):
        from .legal import _read_official

        def is_national_case(row):
            text = (str(row.get("title") or "") + " "
                    + str(row.get("excerpt") or ""))
            return bool(
                _read_official(row)
                and re.search(r"\btindak\s+pidana\s+pemilu\b", text, re.I)
                and re.search(r"\b(?:laporan|temuan|nomor\s+regist)", text, re.I)
                and re.search(r"\b(?:gakkumdu|penyidik|klarifikasi)\b",
                              text, re.I)
                and not re.search(
                    r"\b(?:pilkada|pemilihan\s+(?:bupati|gubernur|wali\s+kota))\b",
                    text, re.I))

        existing_case = next((row for row in eligible
                              if is_national_case(row)), None)
        if existing_case is not None:
            existing_case["ai6_verified_pemilu_case"] = True
            eligible.remove(existing_case)
            eligible.insert(1 if primary_pdf_read == "READ" else 0,
                            existing_case)
            national_case_source_id = existing_case["id"]
            pemilu_case_read = "EXISTING_READ"
        else:
            pemilu_case_read = "UNAVAILABLE"
            case_urls = (
                (
                    "https://sumenep.bawaslu.go.id/index.php/berita/"
                    "bawaslu-sumenep-teruskan-laporan-dugaaan-tindak-pidana-"
                    "pemilu-ke-tingkat-penyidik-di",
                    "Bawaslu Sumenep: penerusan dugaan pidana Pemilu 2024",
                    "SUMENEP",
                ),
                (
                    "https://sumsel.bawaslu.go.id/berita/"
                    "gakkumdu-sumsel-keputusan-perkara-kades-di-oi-"
                    "hasil-pembahasan-bersama",
                    "Bawaslu Sumsel: pembahasan perkara pidana Pemilu 2024",
                    "SUMSEL",
                ),
            )
            known_case_urls = {
                str(s.get("resolved_url") or s.get("url") or "").split("#")[0]
                for s in eligible
            }
            for url, title, key in case_urls:
                if url in known_case_urls:
                    pemilu_case_probes.append({"case": key,
                                              "result": "ALREADY_DISCOVERED"})
                    continue
                try:
                    from app.unified_ai.web import read_page
                    read = read_page({
                        "url": url, "title": title, "snippet": "",
                    })
                    if is_national_case(read):
                        case = dict(read)
                        case["id"] = next(
                            "WEB-AI6-PEMILU-CASE-" + str(i)
                            for i in range(1, 100)
                            if "WEB-AI6-PEMILU-CASE-" + str(i) not in seen)
                        case["consulted_at"] = as_of
                        case["ai6_verified_pemilu_case"] = True
                        case["basis"] = "LIVE_READ_OFFICIAL_PEMILU_CASE"
                        eligible.insert(1 if primary_pdf_read == "READ" else 0,
                                        case)
                        seen.add(case["id"])
                        national_case_source_id = case["id"]
                        pemilu_case_read = "READ"
                        pemilu_case_probes.append({"case": key,
                                                  "result": "READ_ELIGIBLE"})
                        # The Research Trail and model packet have a bounded
                        # source cap; keep verified priority sources at front.
                        eligible = eligible[:34]
                        break
                    status = (str(read.get("read_status") or "UNAVAILABLE")
                              if isinstance(read, dict) else "UNAVAILABLE")
                    pemilu_case_probes.append({
                        "case": key, "result": "REJECTED_" + status[:24]})
                except Exception:
                    pemilu_case_probes.append({"case": key,
                                              "result": "READER_FAILED"})
    result["ai6_direct_pemilu_case_read"] = pemilu_case_read
    result["ai6_pemilu_case_probes"] = pemilu_case_probes
    result["ai6_priority_pemilu_case_id"] = national_case_source_id
    result["country_coverage"] = country_coverage(query, eligible)
    result["legal_evidence"] = {
        "requested": is_legal_request(query),
        "primary_statute_read": primary_legal_evidence(eligible)}
    result["ai6_gap_research"] = recovery_status
    status = result.get("status")
    if eligible:
        status = "READ_SOURCES_AVAILABLE"
    elif not isinstance(status, str) or status == "READ_SOURCES_AVAILABLE":
        status = "NO_READABLE_PAGES"
    return {**result, "status": status, "sources": eligible,
            "read_count": len(eligible)}
