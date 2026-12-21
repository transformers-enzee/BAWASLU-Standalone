"""Task-specific research and presentation guidance for DANIA.

This module neither asserts legal facts nor changes the imported AI-5 engine.
All claims are still constrained by separately read evidence.
"""
import re
from urllib.parse import urlsplit

_ELECTION=re.compile(r"\b(?:bawaslu|pemilu|pilkada|indonesian election|election.organiz)\b",re.I)
_LEGAL=re.compile(r"\b(?:laws?|legal|legislation|regulations?|statutes?|procedures?|procedural|jurisdiction|authority|authorities|investigation|referrals?|sanctions?|gakkumdu|dkpp|administrative election violations?|election crimes?|money politics|undang.undang|peraturan|perbawaslu|pasal|kewenangan|wewenang|tata cara|penanganan pelanggaran|sanksi|putusan|politik uang|pidana pemilu|kode etik|penyelesaian sengketa)\b",re.I)
_EMPIRICAL=re.compile(r"\b(?:statistics?|trends?|how many|counts?|number of cases|percentages?|latest news|recent news|berita terbaru|jumlah kasus|statistik|persentase|berapa banyak)\b",re.I)
_PRIORITY=re.compile(r"\b(?:prioriti[sz](?:e|ed|ing|ation|ations)|priorities|priority|prioritas|prioritaskan|diprioritaskan|paling mendesak|paling penting)\b",re.I)
_OFFICER=re.compile(r"\b(?:bawaslu|officers?|pengawas|petugas|berita|news|monitor(?:ing)?|pemantauan|diawasi|diamati|dipantau|tindak lanjut)\b",re.I)
_LEGAL_TEXT=re.compile(r"\b(?:pasal|ayat|bab|ketentuan|menetapkan|mengatur|undang.undang|peraturan|regulation|article|law|decree|putusan)\b",re.I)


def legal_primary_question(question):
    q=str(question or "")
    return bool(_ELECTION.search(q) and _LEGAL.search(q) and not _EMPIRICAL.search(q))


def legal_queries(question):
    """Search candidates, not citations. The existing HTTPS reader verifies them."""
    q=str(question or "").strip()[:175]
    rows=[
        ("Bawaslu primary procedural regulations",
         (q+" site:jdih.bawaslu.go.id peraturan Bawaslu tata cara penanganan pelanggaran administrasi kewenangan")[:480]),
        ("Indonesia primary election legislation",
         (q+" site:peraturan.bpk.go.id undang-undang pemilu ketentuan perubahan berlaku")[:480])]
    if re.search(r"\b(?:dkpp|ethic(?:s|al)?|etik|kode etik)\b",q,re.I):
        rows.append(("organizer ethics regulations",
                     (q+" DKPP peraturan kode etik tata beracara putusan site:dkpp.go.id")[:480]))
    elif re.search(r"\b(?:gakkumdu|pidana|criminal|prosecut|investigat)\b",q,re.I):
        rows.append(("election criminal procedure",
                     (q+" Gakkumdu peraturan bersama Bawaslu kepolisian kejaksaan penanganan tindak pidana")[:480]))
    return rows


def primary_legal_source(row):
    """Read substantive official JDIH text; does not certify current legal force."""
    if (not isinstance(row,dict) or row.get("read_status")!="READ"
            or row.get("duplicate_of") or row.get("type")!="PUBLIC_OFFICIAL"):
        return False
    host=(urlsplit(str(row.get("resolved_url") or row.get("url") or "")).hostname or "").lower()
    official_archive=(host in {"jdih.bawaslu.go.id","jdih.kpu.go.id",
                               "jdih.dkpp.go.id","jdih.setneg.go.id",
                               "peraturan.bpk.go.id"}
                      or host.startswith("jdih.") and host.endswith(".go.id"))
    excerpt=str(row.get("excerpt") or "")
    return bool(official_archive and len(excerpt)>=180 and _LEGAL_TEXT.search(excerpt))



# An answerable decision question needs source-backed names and relative
# reasons, not just a sound methodology for conducting future research.
_DECISION=re.compile(
    r"\b(?:prioriti[sz](?:e|ed|ing|ation|ations)?|priorities|"
    r"priority|prioritas|prioritaskan|peringkat|rank(?:ed|ing|ings)?|"
    r"recommend(?:ation|ations|ed|ing)?|rekomendasi|"
    r"which (?:countries|locations|places|regions|organisations|organizations)|"
    r"what (?:countries|locations|places|regions) (?:should|need)|"
    r"where (?:should|to) (?:we|i|officers?|they) (?:focus|monitor)|"
    r"paling (?:rawan|penting|mendesak))\b",re.I)
_ABROAD=re.compile(
    r"\b(?:overseas|abroad|outside indonesia|out of indonesia|"
    r"foreign countr(?:y|ies)|luar negeri|di luar indonesia|"
    r"pemilih luar negeri|panwaslu ln|ppln|diaspora)\b",re.I)
_COUNTRIES=re.compile(
    r"\b(?:countr(?:y|ies)|negara|locations?|lokasi|wilayah|"
    r"places?|regions?|destinations?|prioriti[sz]e|prioritas)\b",re.I)
_LOCATION_EVIDENCE=re.compile(
    r"\b(?:malaysia|singapore|singapura|hong kong|taiwan|saudi arabia|"
    r"arab saudi|united arab emirates|uni emir(?:at|ates) arab|uae|"
    r"qatar|oman|bahrain|kuwait|japan|jepang|australia|"
    r"united states|amerika serikat|usa|canada|kanada|"
    r"united kingdom|inggris|brunei|thailand|vietnam|"
    r"philippines|filipina|china|tiongkok|india|south korea|"
    r"korea selatan|netherlands|belanda|germany|jerman|"
    r"france|prancis|italy|italia|turkey|turki|"
    r"pakistan|bangladesh|new zealand|selandia baru|"
    r"egypt|mesir|jordan|yordania|lebanon|libanon|"
    r"myanmar|cambodia|kamboja|timor.leste|papua new guinea|"
    r"afrika selatan|south africa|brazil|brasil|"
    r"mexico|meksiko)\b",re.I)
# Discover further countries directly from independently read evidence.
# The fixed names above are spelling aliases, not a geographic allowlist:
# new country names need not be enumerated in code to become research leads.
_LOCATION_CONTEXT=re.compile(
    r"\b(?:in|di|negara|country|wilayah|lokasi)\s+"
    r"([A-Z][a-z]{2,}(?:[\s-]+[A-Z][a-z]{2,}){0,2})\b")
_NON_LOCATION={"the","this","that","these","those","pemilu","indonesia",
               "luar","negeri","tahun","local","national","regional",
               "some","other","several","multiple","public","australian",
               "indonesian","government","election","elections"}
_UNRELATED_LOCATION_CONTEXT=re.compile(
    r"\b(?:without|no|not about|unrelated to|does not discuss)\s+"
    r"(?:[a-z-]+\s+){0,8}(?:election|voting|voter|pemilu|"
    r"pemilih|risk|kerawanan)\b",re.I)


_OVERSEAS_ELECTION_EVIDENCE=re.compile(
    r"\b(?:pemilu|pemilih|ppln|panwaslu|pengawas|kerawanan|"
    r"election|electoral|voting|voter|overseas|"
    r"dpt|pelanggaran|pengawasan|polling)\b",re.I)
_PRIORITY_REASON=re.compile(
    r"\b(?:risks?|kerawanan|rawan|priority|prioritas|"
    r"vulnerabilit(?:y|ies)|pelanggaran|violations?|"
    r"pengawasan|monitoring|supervis(?:ion|e)|"
    r"pemilih|voters?|ppln|panwaslu|tps|dpt|"
    r"postal|logistics|akses|access|jadwal|"
    r"because|due to|based on|documented|historical|"
    r"because of|sebab|kerana|berdasarkan|karena)\b",re.I)


_GENERIC_REFUSAL=re.compile(
    r"\b(?:available evidence does not support (?:naming|ranking|"
    r"identifying|recommending)|"
    r"cannot (?:name|identify|rank|recommend) (?:specific|any|the)|"
    r"insufficient evidence to (?:name|rank|recommend|identify)|"
    r"not enough evidence to (?:name|rank|recommend|identify)|"
    r"tidak (?:dapat|bisa) (?:menyebutkan|menentukan|memeringkat)|"
    r"bukti (?:belum|tidak) (?:cukup|mendukung) untuk "
    r"(?:menentukan|menyebutkan|memeringkat)|"
    r"tidak cukup bukti untuk (?:menentukan|menamakan))\b",re.I)


def decision_question(question):
    return bool(_DECISION.search(str(question or "")))


def overseas_bawaslu_question(question):
    """BAWASLU operational oversight abroad, not foreign election law."""
    q=str(question or "")
    return bool(_ABROAD.search(q)
                and re.search(r"\b(?:bawaslu|indonesian|indonesia|"
                              r"warga negara indonesia|wni|pemilu|"
                              r"pengawas(?:an)?)\b",q,re.I))


def overseas_priority_question(question):
    q=str(question or "")
    return bool(decision_question(q) and _COUNTRIES.search(q)
                and overseas_bawaslu_question(q))


def decision_queries(question):
    """Target missing answer entities and evidence, never assert a ranking.

    Discovery is worldwide unless the user explicitly narrows publishers.
    BAWASLU remains the primary publisher for its own overseas operations.
    """
    if not decision_question(question):return []
    q=str(question or "").strip()[:260]
    if overseas_priority_question(q):
        return [
            ("BAWASLU overseas election risk evidence",
             "site:bawaslu.go.id (IKP OR kerawanan OR pengawasan) "
             "pemilu luar negeri negara wilayah negara tujuan "
             "Panwaslu LN laporan kerawanan temuan tahapan pemilihan"),
            ("Overseas voters and supervision capacity",
             "site:kpu.go.id OR site:bawaslu.go.id PPLN "
             "pemilih luar negeri DPT lokasi jumlah pemilih negara "
             "TPS pos 2024 laporan"),
            ("Overseas country-specific findings and handling",
             (q+" negara wilayah rawan pemilu luar negeri "
              "fakta temuan pengawasan negara dan laporan sumber resmi")[:500])
        ]
    return [
        ("documented candidates and comparisons",
         (q+" named options countries organizations ranked documented "
          "comparative evidence primary reports")[:500]),
        ("independent evidence and reasons",
         (q+" official research observed outcomes concrete examples "
          "comparability risks evidence limitations")[:500])
    ]


def decision_locations(question,rows):
    """Recognize names appearing in read election-specific evidence.

    This is only a relevance diagnostic, not a determination of risk or rank.
    """
    if not overseas_priority_question(question):return set()
    names=set()
    for row in rows:
        if not isinstance(row,dict) or row.get("read_status")!="READ" or row.get("duplicate_of"):continue
        if row.get("type") not in {"PUBLIC_OFFICIAL","PUBLIC_REPORT"}:continue
        excerpt=str(row.get("title") or "")+" "+str(row.get("excerpt") or "")
        if not _OVERSEAS_ELECTION_EVIDENCE.search(excerpt):continue
        for match in _LOCATION_EVIDENCE.finditer(excerpt):
            around=excerpt[max(0,match.start()-170):match.end()+220]
            if (_OVERSEAS_ELECTION_EVIDENCE.search(around)
                    and _PRIORITY_REASON.search(around)):
                names.add(match.group(0).casefold())
        for match in _LOCATION_CONTEXT.finditer(excerpt):
            candidate=match.group(1).strip()
            if candidate.split()[0].casefold() in _NON_LOCATION:continue
            around=excerpt[max(0,match.start()-170):match.end()+220]
            if (_UNRELATED_LOCATION_CONTEXT.search(around)
                    or not _OVERSEAS_ELECTION_EVIDENCE.search(around)):
                continue
            if _PRIORITY_REASON.search(around):
                names.add(candidate.casefold())
    return names


def decision_evidence_gap(question,rows):
    if not decision_question(question):return False
    readable=[r for r in rows if isinstance(r,dict)
              and r.get("read_status")=="READ" and r.get("excerpt")
              and not r.get("duplicate_of")
              and r.get("type") in {"PUBLIC_OFFICIAL","PUBLIC_REPORT"}]
    if not readable:return True
    if overseas_priority_question(question):
        locations=decision_locations(question,readable)
        plural=bool(re.search(r"\b(?:countries|locations|places|regions|negara.negara|"
                              r"beberapa negara|wilayah.wilayah)\b",str(question),re.I))
        # Search again for other independently supported options when the
        # user explicitly asks for multiple countries. The final answer
        # may still explain a genuine evidence gap without inventing them.
        return len(locations)<(2 if plural else 1)
    # A general judgment needs more than one publisher when possible.
    hosts={urlsplit(str(r.get("resolved_url") or r.get("url") or "")).hostname
           for r in readable}
    return len(hosts)<2


def decision_answer_issues(raw,cfg,sources):
    if (cfg.get("mode")!="GENERAL_RESEARCH"
            or cfg.get("source_mode")!="WEB_ONLY"
            or not decision_question(cfg.get("question"))):
        return []
    if not isinstance(raw,dict):return []
    question=cfg.get("question") or ""
    names=decision_locations(question,sources)
    table=raw.get("table") or {}
    prose=(str(raw.get("body") or "")+" "+
           " ".join(str(c) for row in (table.get("rows") or [])
                    if isinstance(row,list) for c in row)).casefold()
    eligible=[s for s in sources if isinstance(s,dict)
              and s.get("read_status")=="READ"
              and s.get("type") in {"PUBLIC_OFFICIAL","PUBLIC_REPORT"}
              and not s.get("duplicate_of")
              and len(str(s.get("excerpt") or ""))>=90]
    # An answer may need further synthesis even when its structure, length,
    # and citations look acceptable. This applies to ANY worldwide decision
    # question, not just the known countries in BAWASLU test cases. It
    # requests another source-grounded attempt, NEVER unsupported certainty.
    if _GENERIC_REFUSAL.search(prose[:550]) and (names or len(eligible)>=2):
        return ["The existing answer mainly declines the requested "
                "recommendation despite readable research. Compare the "
                "specific verified findings, explain their significance "
                "and any contradictions, and lead with the supported "
                "options. If the evidence truly does not establish an "
                "option, explain that precise gap without inventing facts."]
    if not names:return []
    present={name for name in names
             if re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",prose)}
    if not present:
        return ["Name specific countries that are ACTUALLY supported by the "
                "independently read overseas-election evidence. Explain their "
                "documented risks and distinguish historical risk findings from "
                "a current official ranking; do not give methodology instead."]
    # A named recommendation must cite a readable source actually discussing
    # that country, not merely cite the generic BAWASLU mandate page.
    cited=set(re.findall(r"\[\[([A-Z0-9:_-]{3,80})\]\]",
        str(raw.get("body") or "")+" "+
        " ".join(str(c) for row in (table.get("rows") or [])
                 if isinstance(row,list) for c in row)))
    supported_sources=set()
    for row in eligible:
        sid=row.get("id")
        if not isinstance(sid,str) or sid not in cited:continue
        text=(str(row.get("title") or "")+" "+str(row.get("excerpt") or "")).casefold()
        if any(re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",text)
               for name in present):
            supported_sources.add(sid)
    if not supported_sources:
        return ["Cite an independently READ public source that actually "
                "names and supports the recommended country. A general "
                "institutional-duties citation does not support a ranking."]
    if not _PRIORITY_REASON.search(prose):
        return ["Explain the country-specific comparative reasons from read "
                "evidence, such as documented risks, voter concentrations, "
                "access or operational constraints. Naming a country alone "
                "is not a meaningful recommendation."]
    return []


def decision_guidance(cfg,sources):
    if (cfg.get("mode")!="GENERAL_RESEARCH"
            or cfg.get("source_mode")!="WEB_ONLY"
            or not decision_question(cfg.get("question"))):
        return ""
    found=decision_locations(cfg.get("question"),sources)
    return (
        "\nDecision-oriented General Research: determine what the user "
        "actually wants to choose, prioritize or compare. Start with "
        "the specific named findings supported by independently READ "
        "sources and explain the comparative reasons for each. Integrate "
        "corroborating or contrasting sources, scope, dates, operational "
        "implications and a concrete conclusion. Never substitute the "
        "procedure for doing research for an answer that the sources "
        "already support. A prior-year risk classification is historical "
        "evidence, not an automatic current official ranking. A "
        "provisional recommendation can be made from qualified evidence "
        "without inventing scores, counts or authoritative endorsements. "
        "If evidence only supports some options, answer for those and "
        "state the specific remaining uncertainty. "
        f"Eligible overseas country names identified in read evidence: "
        f"{', '.join(sorted(found)) if found else 'not established'}; "
        "these names are research leads, not adjudicated findings. "
        "Follow the language of the question."
    )

def priority_question(question):
    q=str(question or "")
    return bool(_PRIORITY.search(q) and _OFFICER.search(q))


def presentation_guidance(cfg):
    if cfg.get("mode")!="GENERAL_RESEARCH":return ""
    return (
        "\nPreserve full analytical intelligence and evidence density while "
        "avoiding duplicated presentation. Answer directly, then retain all "
        "distinct reasons, sourced examples, material nuances, uncertainty, "
        "and operational implications requested. Use tables when comparing "
        "multiple dimensions materially helps; use prose to INTERPRET the "
        "table, not repeat its rows. If the body already contains a full "
        "comparison table, do not create a second table with the same rows. "
        "If the body gives detailed ranked points, the structured table must "
        "add a genuinely new comparison or remain empty. Omit a table when it merely duplicates "
        "the explanation. Never impose a fixed word count, truncate complex "
        "answers, drop citations, remove exceptions or simplify away material "
        "analysis. State a shared source limitation concisely rather than "
        "repeating it after every paragraph."
    )


def legal_guidance(cfg,sources):
    if (cfg.get("mode")!="GENERAL_RESEARCH" or cfg.get("source_mode")!="WEB_ONLY"
            or not legal_primary_question(cfg.get("question",""))):
        return ""
    n=sum(primary_legal_source(s) for s in sources)
    return (
        "\nThis asks about Indonesian election law or procedures. Distinguish "
        "an institutional summary of Bawaslu functions from an actual statute, "
        "Perbawaslu, DKPP rule or Gakkumdu procedure. Use independently read "
        "primary legal text to verify an exact article, competent institution, "
        "filing deadline, legal procedure, amendment and current applicability. "
        "Never invent a provision number, deadline, penalty, effective date, "
        "or outcome. A duties page alone cannot establish detailed legal rules. "
        "If primary documents are missing, answer what the available evidence "
        "supports and identify the specific legal details that remain unverified. "
        f"Substantive legal archive pages currently read: {n}; "
        "being published in an archive alone does not prove a provision is in force."
    )


def priority_guidance(cfg):
    if cfg.get("mode")!="GENERAL_RESEARCH" or not priority_question(cfg.get("question","")):
        return ""
    return (
        "\nFor monitoring priorities, make the comparative judgment explicit "
        "using: (1) urgency/time sensitivity; (2) potential operational impact "
        "if the issue is substantiated; (3) relevance to the officer's actual "
        "jurisdiction and duties; (4) evidence confidence. For each proposed "
        "priority, give a cited source, a concise reason for its relative "
        "placement, and a non-conclusive monitoring check. Distinguish allegation, "
        "finding, final decision, training exercise and legislative proposal. "
        "A reform proposal is strategic, not an existing legal authority. "
        "Do not fabricate numerical risk scores, automatically adjudicate "
        "or profile citizens; leave legal judgments to authorized human review. "
        "If the officer's location/level is unknown, label the ranking provisional."
    )


# An explicit "from these" question is about the answer already given.
# It must not accidentally launch fresh research or rank unseen headlines.
_ANCHORED_NEWS=re.compile(
    r"^\s*(?:dari\s+(?:ini|berita\s+(?:ini|tersebut|tadi)|daftar\s+(?:ini|tersebut))"
    r"|from\s+(?:these|those|the\s+(?:above|previous|listed))"
    r"|among\s+(?:these|those))\b",re.I)
_NEWS_NOUN=re.compile(r"\b(?:berita|news|developments?|laporan|reports?|temuan)\b",re.I)


_NEWS_EXPANSION=re.compile(
    r"\b(?:also|additionally|further)\s+(?:find|search|look\s+up|check|research)\b"
    r"|\b(?:find|search|look\s+up|check|research)\s+(?:for\s+)?(?:new|more|additional|latest|recent)\b"
    r"|\b(?:cari(?:kan)?|telusuri|temukan|periksa)\s+(?:juga\s+)?(?:berita\s+)?(?:baru|terbaru|tambahan|lain)\b"
    r"|\b(?:berita|laporan)\s+(?:tambahan|baru|terbaru|yang\s+lain)\b",re.I)


def news_expansion_requested(question):
    return bool(_NEWS_EXPANSION.search(str(question or "")))


def anchored_news_priority(question):
    q=str(question or "")
    return bool(_ANCHORED_NEWS.search(q) and _PRIORITY.search(q) and
                _NEWS_NOUN.search(q))


def restrict_prior_news(cfg,before,attached):
    """Return the immediate news answer scoped to its own cited public pages.

    Prior AI words are an index to previously presented news, NOT source proof.
    Reuse only independently read and cited evidence, never private records.
    """
    if (cfg.get("mode")!="GENERAL_RESEARCH"
            or cfg.get("source_mode")!="WEB_ONLY" or attached
            or cfg.get("reference_turn_id") or not before
            or not anchored_news_priority(cfg.get("question"))
            or news_expansion_requested(cfg.get("question"))):
        return None
    prior=before[-1]
    if (prior.get("source_mode")!="WEB_ONLY"
            or prior.get("used_saved") or prior.get("used_attachment")
            or prior.get("private_knowledge")):
        return None
    from . import recent_news
    previous_request={"question":prior.get("question",""),
                      "source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH"}
    if not ((prior.get("research_trace") or {}).get("recent_news")
            or recent_news.applies(previous_request,[],True)):
        return None
    answer=prior.get("answer") or {}
    # The user's scope is news actually SHOWN in the previous answer.
    # The model's source_ids list may include additional unused search hits;
    # those must not become new stories in a "from these" follow-up.
    visible="\n".join([str(answer.get("body") or ""),
                        str(answer.get("table") or "")])
    cited=set(re.findall(r"\[\[([A-Z0-9:_-]{3,80})\]\]",visible))
    public=[s for s in prior.get("sources",[])
            if isinstance(s,dict) and str(s.get("type") or "").startswith("PUBLIC_")
            and s.get("read_status") in ("READ","SAVED_SNAPSHOT")
            and not s.get("duplicate_of") and s.get("id") in cited
            and (s.get("excerpt") or s.get("sentiment_article_text"))]
    if not public:return None
    return {**prior,"sources":public,"_dania_anchored_news":True}


def anchored_news_guidance(cfg):
    if not cfg.get("_dania_anchored_news"):return ""
    return (
      "\nThis question explicitly asks you to prioritize FROM THE NEWS "
      "ALREADY PRESENTED IN THE IMMEDIATELY PREVIOUS ANSWER. Treat that answer "
      "only as the requested list of subjects, NEVER as independent evidence. "
      "Use the eligible cited public passages to support each ranking. "
      "Do not introduce additional articles, new events or new headlines, "
      "even if a source excerpt alludes to other issues. Reorder only the "
      "previously reported items, distinguish live observations from training "
      "hypotheticals and proposed legal reforms, and state how local "
      "jurisdiction could alter the order. If the requested prior list is "
      "unavailable, say so rather than inventing a list."
    )


def redundant_structured_table(answer,cfg):
    """Hide a second display table only when body already has the same table.

    This never deletes the structured data (used by exports), source citations,
    charts or explanatory prose. Ambiguity means retaining the table.
    """
    if cfg.get("chart_intent") or cfg.get("chart_first"):
        return False
    table=(answer or {}).get("table") or {}
    rows=table.get("rows") or []
    if len(rows)<3 or not isinstance(rows,list):return False
    body=str((answer or {}).get("body") or "")
    lines=[line for line in body.splitlines()
           if line.lstrip().startswith("|") and line.rstrip().endswith("|")]
    if len(lines)<5 or not any(re.match(r"^\s*\|[\s:|-]+\|\s*$",line)
                                for line in lines):
        return False
    def norm(s):return re.sub(r"\s+"," ",re.sub(r"[^\w\s-]"," ",str(s or "").lower())).strip()
    parts=[[norm(c) for c in line.strip().strip("|").split("|")] for line in lines]
    keys={p[0] for p in parts if len(p)>1 and p[0]}
    table_keys=[norm(row[0]) for row in rows
                if isinstance(row,list) and row and str(row[0]).strip()]
    if len(table_keys)<3:return False
    duplicates=sum(1 for key in table_keys if key in keys)
    if duplicates<3 or duplicates/len(table_keys)<0.75:return False
    # Hiding a table must not lose a unique source citation.
    cited_table=set(re.findall(r"\[\[([A-Z0-9:_-]{3,80})\]\]",
                               str(table)))
    cited_body=set(re.findall(r"\[\[([A-Z0-9:_-]{3,80})\]\]",body))
    return cited_table.issubset(cited_body)


_TABLE_EXPLICIT=re.compile(
    r"\b(?:table|tabular|matrix|spreadsheet|csv|tabel|matriks|"
    r"side.by.side|perbandingan dalam tabel)\b",re.I)
_NARRATIVE_STOP={
    "the","and","for","with","from","this","that","about","which","into",
    "atau","yang","dan","dari","untuk","pada","dalam","dengan","oleh","serta",
    "bawaslu","news","berita","reported","report","laporan","tahun","2026",
    "officer","official","officials","pemilu","pilkada",
}


def narrative_repeats_table(answer,cfg):
    """Flag near-duplicate prose + structured comparison, never delete data.

    The UI may collapse the table, retaining full detail on demand. Do not
    collapse user-requested tables, charts, sparse narratives or unmatched
    comparison dimensions. Unlike the exact Markdown duplicate detector,
    this handles the prose and numbered priorities shown by DANIA in QA.
    """
    if (cfg.get("chart_intent") or cfg.get("chart_first")
            or _TABLE_EXPLICIT.search(str(cfg.get("question") or ""))
            or (answer or {}).get("draft")):
        return False
    table=(answer or {}).get("table") or {}
    rows=table.get("rows") or []
    body=str((answer or {}).get("body") or "")
    if (not isinstance(rows,list) or len(rows)<3
            or len(body)<650 or not table.get("columns")):
        return False
    def words(text):
        text=re.sub(r"\[\[[A-Z0-9:_-]+\]\]"," ",str(text or ""))
        return {w for w in re.findall(r"[^\W_]+",text.casefold())
                if len(w)>=4 and w not in _NARRATIVE_STOP}
    body_words=words(body)
    recognized=0
    for row in rows:
        if not isinstance(row,(list,tuple)) or not row:continue
        label=next((str(c) for c in row
                    if len(str(c).strip())>=8 and not str(c).strip().isdigit()),"")
        if not label:continue
        label=re.split(r"[;\n]",label,1)[0][:140]
        key=words(label)
        if len(key)<2:continue
        overlap=len(key & body_words)
        if overlap>=2 and overlap/len(key)>=0.65:
            recognized+=1
    return recognized>=3 and recognized/len(rows)>=0.75
