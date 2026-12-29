"""AI-6 public-only topical focus for explicit follow-up research.

Only the latest user question and a fixed public Bawaslu focus are sent to
external WWW research. Past conversations, answer text, and private material
must never become search-query text.
"""
import re

from app.unified_ai.contract import safe_for_public

FOLLOWUP = re.compile(
    r"^\s*(?:(?:can|could|would)\s+you\s+|please\s+)?"
    r"(?:explain\s+(?:further|more)|elaborate\b|expand\s+on\b|"
    r"tell\s+me\s+more\b|why\b|what\s+about\b|"
    r"how\s+does\s+that\b|"
    r"(?:boleh\s+)?jelaskan\s+lebih\s+(?:lanjut|rinci)|"
    r"(?:boleh\s+)?terangkan\s+(?:lebih\s+lanjut|lagi)\b)", re.I)
OTHER_LOCATION = re.compile(
    r"\b(?:malaysia|hong\s+kong|singapore|australia|united\s+states|"
    r"united\s+kingdom|japan|india|moldova)\b", re.I)
STOPWORDS = frozenset(
    "can could would you please explain further more how does the of on in "
    "for to from with about that what why and are is a an be improve as it".split()
)
PUBLIC_FOCUS = " Focus this public research on Bawaslu election supervision in Indonesia."

# Precise Indonesian QA04B follow-up: do not infer other legal or private
# context from a generic "previously" phrase. The comparison must concern
# both plenary stages of the same public Pemilu reporting procedure.
PLENARY_FOLLOWUP = re.compile(
    r"\b(?:rapat\s+pleno|pleno)\b", re.I)
INITIAL_REVIEW = re.compile(r"\bkajian\s+awal\b", re.I)
EXAMINATION = re.compile(
    r"\b(?:hasil\s+pemeriksaan|hasil\s+kajian|pemeriksaan|klarifikasi)\b",
    re.I)
PRIOR_REFERENCE = re.compile(
    r"\b(?:berdasarkan\s+(?:penjelasan|jawaban|pembahasan)\s+sebelumnya|"
    r"seperti\s+(?:yang\s+)?dijelaskan\s+sebelumnya|"
    r"lanjutan\s+(?:dari|penjelasan)|sebelumnya)\b", re.I)


def is_plenary_followup(question):
    text = str(question or "")
    return bool(
        PLENARY_FOLLOWUP.search(text)
        and INITIAL_REVIEW.search(text)
        and EXAMINATION.search(text)
        and re.search(r"\b(?:pemilu|perbawaslu|pelanggaran)\b", text, re.I))


STABLE_LAW_REFERENCE = re.compile(
    r"\b(?:perbawaslu|peraturan\s+bawaslu)\s+"
    r"(?:nomor\s+|no\.?\s*)?7\s*(?:tahun\s+|/)\s*2022\b", re.I)
EXPLICIT_FRESH_REFERENCE = re.compile(
    r"\b(?:latest|current|today|recent|updated?|terbaru|terkini|"
    r"hari\s+ini|saat\s+ini|perubahan\s+terakhir|amendments?|"
    r"202[3-9]|203\d)\b", re.I)


def is_stable_plenary_law_followup(question):
    """A cited 2022 law edition is not a request for 2026 current news.

    Keep recent-context suppression for genuinely fresh or amended-law
    requests, while allowing owner-checked historical legal-source reuse.
    """
    text = str(question or "")
    return bool(
        is_plenary_followup(text)
        and STABLE_LAW_REFERENCE.search(text)
        and not EXPLICIT_FRESH_REFERENCE.search(text))


def _matching_plenary_antecedent(question, prior):
    """Only the immediate owner-authorized public Bawaslu reporting turn.

    Never copy the prior user's question, sources, or answer into a web query.
    Historical source reuse is handled separately and still checks READ/public.
    """
    if not is_plenary_followup(question) or not PRIOR_REFERENCE.search(question):
        return None
    if not isinstance(prior, (list, tuple)) or not prior:
        return None
    recent = prior[-1]
    previous_question = recent.get("question") if isinstance(recent, dict) else ""
    if (not isinstance(previous_question, str)
            or not re.search(r"\bbawaslu\b", previous_question, re.I)
            or not re.search(r"\b(?:pemilu|pelanggaran)\b", previous_question, re.I)
            or not re.search(r"\b(?:laporan|penanganan|menangani|tahap)\b",
                             previous_question, re.I)
            or not safe_for_public(previous_question)):
        return None
    return recent


# Explicit references to an earlier answer are a general conversational signal,
# not a citation or permission to search private conversation text.
ANSWER_REFERENCE = re.compile(
    r"\b(?:you\s+(?:mentioned|listed|cited|described|said)|"
    r"(?:same|previous|earlier|prior)\s+(?:sources?|answer|response|list|explanation)|"
    r"(?:sources?|answer|response)\s+(?:you\s+)?(?:mentioned|cited|gave)|"
    r"as\s+(?:you\s+)?(?:mentioned|discussed|explained)\s+(?:earlier|before)|"
    r"(?:yang\s+)?(?:anda|awak|kamu)\s+(?:sebut|nyatakan|jelaskan)\s+(?:tadi|sebelumnya)|"
    r"(?:sumber|jawapan|jawaban|penjelasan)\s+(?:yang\s+)?(?:sama|sebelumnya|terdahulu))\b", re.I)
# Historical evidence remains useful for past events in a question that also
# asks for CURRENT facts. It never proves continuing operation by itself.
HISTORICAL_CONTRAST = re.compile(
    r"\b(?:historical|historic|earlier|previous|formerly|initially|"
    r"planned|past|before|previously|dahulu|terdahulu|sebelumnya|"
    r"dirancang|sejarah|awal|lampau)\b", re.I)


def needs_historical_read_context(question, antecedent):
    return bool(isinstance(antecedent, dict)
                and isinstance(question, str)
                and (ANSWER_REFERENCE.search(question)
                     or GENERAL_REFERENCE.search(question))
                and HISTORICAL_CONTRAST.search(question))


# General public-domain anaphora, not a QA prompt or a free-form
# classification of private conversation history. These references need an
# immediately related, owner-authorized PUBLIC READ turn to inherit sources.
GENERAL_REFERENCE = re.compile(
    r"\b(?:these|those|this|that)\s+"
    r"(?:technolog(?:y|ies)|systems?|tools?|platforms?|methods?|"
    r"findings?|figures?|numbers?|statistics|data|examples?|"
    r"limitations?|risks?|recommendations?|improvements?|"
    r"approaches?|policies|procedures|reports?|sources?|issues?)\b"
    r"|\b(?:teknologi|sistem|aplikasi|platform|alat|kaedah|kaidah|"
    r"metode|temuan|dapatan|angka|data|contoh|kelemahan|"
    r"kekurangan|risiko|rekomendasi|cadangan|penambahbaikan|"
    r"perbaikan|pendekatan|prosedur|laporan|sumber|isu)\s+"
    r"(?:ini|itu|tersebut|tadi|berkenaan)\b"
    r"|\b(?:how\s+(?:can|could)\s+(?:we|bawaslu)\s+(?:improve|"
    r"address|evaluate|compare)\s+(?:them|those|it)|"
    r"bagaimana\s+(?:cara\s+)?(?:memperbaiki|menambahbaik)\s+"
    r"(?:semuanya|hal\s+ini))\b", re.I)
TOPIC_CHANGE = re.compile(
    r"\b(?:switch\s+(?:the\s+)?topic|new\s+topic|unrelated|"
    r"instead\s+(?:discuss|explain)|beralih\s+topik|topik\s+baru|"
    r"ganti\s+topik|topik\s+lain)\b", re.I)
_BAWASLU_TOPIC = re.compile(
    r"\b(?:bawaslu|pengawas\s+pemilu|election\s+supervision|"
    r"election\s+monitoring|pengawasan\s+pemilu)\b", re.I)
# Deterministic, non-user-derived retrieval labels. Do not transmit a previous
# user's words, assistant answer, saved source text, or other private data.
_PUBLIC_TOPICS = (
    (re.compile(
        r"\b(?:technology|technologies|digital|teknologi|sistem|"
        r"aplikasi|systems?|tools?|siwaslu|siwaslih|gowaslu|"
        r"sigaplapor|cyber|siber)\b", re.I),
     "digital election-monitoring tools, public-reporting systems and cyber supervision"),
    (re.compile(
        r"\b(?:social\s+media|media\s+sosial|online\s+content|"
        r"konten\s+daring|disinformation|disinformasi)\b", re.I),
     "online election content and evidence verification"),
    (re.compile(
        r"\b(?:reports?|complaints?|laporan|aduan|temuan|"
        r"violations?|pelanggaran|penanganan)\b", re.I),
     "election-violation reporting, verification and follow-up"),
    (re.compile(
        r"\b(?:law|regulation|perbawaslu|undang.undang|"
        r"pasal|ketentuan|legal)\b", re.I),
     "official election-supervision laws and procedures"),
    (re.compile(
        r"\b(?:risk|risiko|vulnerability|kerawanan|"
        r"prevention|pencegahan)\b", re.I),
     "election-supervision risk and prevention"),
)


def _has_read_public_evidence(turn):
    if not isinstance(turn, dict):
        return False
    return any(
        isinstance(s, dict)
        and str(s.get("type") or "").startswith("PUBLIC_")
        and s.get("read_status") == "READ"
        and isinstance(s.get("id"), str) and bool(s["id"])
        and isinstance(s.get("excerpt"), str) and bool(s["excerpt"].strip())
        for s in (turn.get("sources") or [])
    )


def _matching_general_antecedent(question, prior):
    """Recognize explicit referential follow-ups across EN/ID/MY, fail closed.

    Follow only the immediately previous turn's READ public evidence. To allow
    a short chain of referential questions, check at most three prior user
    questions for an established public Bawaslu topic; stop on an independent
    topic switch. The past question/answer never becomes source evidence or
    externally searched text.
    """
    if (not isinstance(question, str)
            or not (GENERAL_REFERENCE.search(question)
                    or ANSWER_REFERENCE.search(question))
            or TOPIC_CHANGE.search(question)
            or OTHER_LOCATION.search(question)
            or not safe_for_public(question)
            or not isinstance(prior, (list, tuple)) or not prior):
        return None
    latest = prior[-1]
    if not _has_read_public_evidence(latest):
        return None
    for t in reversed(prior[-4:]):
        if not isinstance(t, dict):
            return None
        previous = t.get("question")
        if (not isinstance(previous, str) or not safe_for_public(previous)
                or TOPIC_CHANGE.search(previous)
                or OTHER_LOCATION.search(previous)):
            return None
        if _BAWASLU_TOPIC.search(previous):
            return latest
        # An EXPLICIT "you mentioned" reference can safely inherit the
        # immediate owner's READ PUBLIC topic even when it is not Bawaslu.
        # Generic "these technologies" without the stronger reference still
        # requires the established Bawaslu scope, preventing topic bleed.
        if (t is latest and ANSWER_REFERENCE.search(question)
                and not PREVIOUS_LEGAL_TOPIC.search(question)
                and not _BAWASLU_TOPIC.search(question)
                and _has_read_public_evidence(latest)):
            return latest
        if not (GENERAL_REFERENCE.search(previous)
                or FOLLOWUP.search(previous)
                or ANSWER_REFERENCE.search(previous)
                or LEGAL_OBJECT_REFERENCE.search(previous)):
            return None
    return None


def _bounded_topic_hint(prior):
    """Fixed public focus inferred from prior user topic; no history leakage."""
    for turn in reversed(prior[-4:]):
        text = turn.get("question") if isinstance(turn, dict) else ""
        if isinstance(text, str) and _BAWASLU_TOPIC.search(text):
            labels = [label for pattern, label in _PUBLIC_TOPICS
                      if pattern.search(text)]
            return " Prior public topic: " + (
                "; ".join(labels[:2])
                if labels else "Bawaslu election supervision practices"
            ) + "."
    return " Prior public topic: Bawaslu election supervision practices."


# QA05: a later question may refer to an exact PUBLIC legal object from the
# immediately preceding turn without naming Bawaslu again. Require an
# explicit deictic reference and the same authorized public Pemilu topic.
# Do not infer context for independent legal research, jurisdictions, or news.
LEGAL_OBJECT_REFERENCE = re.compile(
    r"\b(?:laporan|kajian|pleno|pasal|ketentuan|aturan|"
    r"rekomendasi|penghentian|keputusan|pelanggaran)\s+"
    r"(?:tersebut|itu)\b", re.I)
PREVIOUS_LEGAL_TOPIC = re.compile(
    r"\b(?:bawaslu|perbawaslu|pemilu|rapat\s+pleno|"
    r"laporan\s+dugaan\s+pelanggaran)\b", re.I)
OTHER_LEGAL_JURISDICTION = re.compile(
    r"\b(?:pilkada|pemilihan\s+kepala\s+daerah|"
    r"pemilihan\s+bupati|pemilihan\s+gubernur)\b", re.I)


def _matching_explicit_legal_antecedent(question, prior):
    """Use only an immediate, owner-checked, READ-public legal context.

    This does not treat earlier assistant text as law. A new jurisdiction,
    unrelated domain, or current-law query must research new evidence.
    """
    if (not isinstance(question, str)
            or not LEGAL_OBJECT_REFERENCE.search(question)
            or EXPLICIT_FRESH_REFERENCE.search(question)
            or OTHER_LOCATION.search(question)
            or OTHER_LEGAL_JURISDICTION.search(question)
            or not safe_for_public(question)
            or not isinstance(prior, (list, tuple))
            or not prior):
        return None
    last = prior[-1]
    if not isinstance(last, dict):
        return None
    original = last.get("question")
    if not isinstance(original, str) or not safe_for_public(original):
        return None
    # A chain can continue from a previously grounded short question
    # ("laporan tersebut") that does not repeat "Pemilu". Permit that
    # only when the immediate turn contains one of our fixed verified
    # primary-law evidence IDs from its exact official URL.
    from .law_sources import SOURCE_ID, FOLLOWUP_SOURCE_ID, PRIMARY_PDF_URLS
    has_election_topic = bool(PREVIOUS_LEGAL_TOPIC.search(original))
    has_grounded_reference = bool(
        LEGAL_OBJECT_REFERENCE.search(original)
        and any(
            isinstance(row, dict)
            and row.get("id") in (SOURCE_ID, FOLLOWUP_SOURCE_ID)
            and (row.get("resolved_url") or row.get("url"))
                in PRIMARY_PDF_URLS
            and row.get("read_status") == "READ"
            and row.get("type") == "PUBLIC_OFFICIAL"
            and row.get("document_type") in (
                "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
                "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
            )
            and isinstance(row.get("excerpt"), str)
            and bool(row["excerpt"].strip())
            for row in (last.get("sources") or [])))
    if not (has_election_topic or has_grounded_reference):
        return None
    if not any(
            isinstance(s, dict)
            and str(s.get("type") or "").startswith("PUBLIC_")
            and s.get("read_status") == "READ"
            and isinstance(s.get("excerpt"), str)
            and bool(s["excerpt"].strip())
            for s in (last.get("sources") or [])):
        return None
    return last


def research_query(question, prior):
    """Return (safe_public_query, matching_owned_turn_or_None).

    A topical anchor is added only for a clear follow-up to a prior public
    Bawaslu question. A new geography or standalone request keeps its own
    scope. The older question text is never copied into a public request.
    """
    if not isinstance(question, str):
        return question, None
    # A substantive Indonesian follow-up can have a complete question and
    # still be explicitly deictic ("berdasarkan penjelasan sebelumnya").
    # Preserve only the immediately matching verified public topic.
    matched = _matching_plenary_antecedent(question, prior)
    if matched is not None and not OTHER_LOCATION.search(question):
        focused = question.strip() + PUBLIC_FOCUS
        if safe_for_public(focused):
            return focused, matched
    referenced = _matching_explicit_legal_antecedent(question, prior)
    if referenced is not None:
        focused = question.strip() + PUBLIC_FOCUS
        if safe_for_public(focused):
            return focused, referenced
    # Broad deictic follow-ups must resolve the same owner-scoped public
    # subject; otherwise "these technologies" retrieves generic new pages
    # and loses the prior citations, even though the chat stays the same.
    general = _matching_general_antecedent(question, prior)
    if general is not None:
        # Preserve explicit public references across general research topics;
        # do not force a Bawaslu search term into an unrelated topic.
        has_bawaslu_root = any(
            isinstance(t, dict) and _BAWASLU_TOPIC.search(
                str(t.get("question") or ""))
            for t in prior[-4:])
        if has_bawaslu_root:
            focused = question.strip() + PUBLIC_FOCUS + _bounded_topic_hint(prior)
        else:
            focused = question.strip()
        if safe_for_public(focused):
            return focused, general
    if not FOLLOWUP.search(question):
        return question, None
    if re.search(r"\bbawaslu\b", question, re.I) or OTHER_LOCATION.search(question):
        return question, None
    qwords = set(re.findall(r"[a-z]+", question.lower())) - STOPWORDS
    for position, turn in enumerate(reversed(prior[-7:])):
        old = turn.get("question") if isinstance(turn, dict) else None
        if not isinstance(old, str) or not re.search(r"\bbawaslu\b", old, re.I):
            continue
        if not safe_for_public(old):
            continue
        oldwords = set(re.findall(r"[a-z]+", old.lower())) - STOPWORDS
        # A substantive follow-up must share a topic with the earlier turn.
        # Only truly context-dependent short prompts ("Why?", "Tell me more")
        # may inherit the immediately preceding Bawaslu topic by proximity.
        if len(qwords) >= 2:
            if len(qwords & oldwords) < 2:
                continue
        elif position != 0:
            continue
        focused = question.strip() + PUBLIC_FOCUS
        if safe_for_public(focused):
            return focused, turn
    return question, None


def append_prior_public_sources(current, antecedent, max_total=34, max_old=6,
                                *, historical_only=False,
                                remap_collisions=False):
    """Reuse only independently read PUBLIC excerpts from the matching turn.

    Earlier assistant prose is never treated as evidence. Keep fresh sources
    first and avoid duplicate IDs/URLs. No stale sources for fresh-data queries:
    the caller must pass None when the new question requests current evidence.
    """
    result = list(current[:max_total])
    if not isinstance(antecedent, dict):
        return result
    ids = {s.get("id") for s in result if isinstance(s, dict)}
    urls = {s.get("resolved_url") or s.get("url") for s in result if isinstance(s, dict)}
    used = 0
    for source in (antecedent.get("sources") or []):
        if used >= max_old or len(result) >= max_total:
            break
        if not isinstance(source, dict):
            continue
        sid = source.get("id")
        url = source.get("resolved_url") or source.get("url")
        if (not isinstance(sid, str) or not sid
                or (sid in ids and not remap_collisions)
                or not str(source.get("type", "")).startswith("PUBLIC_")
                or source.get("read_status") != "READ"
                or not isinstance(source.get("excerpt"), str)
                or not source["excerpt"].strip()):
            continue
        if url and url in urls:
            # Two verified article groups can originate from one regulation
            # PDF yet support DIFFERENT claims. Do not collapse Pasal 15-17
            # into Pasal 36-49 merely because their source URL is identical.
            # General duplicate-URL deduplication remains unchanged.
            from .law_sources import (
                SOURCE_ID, FOLLOWUP_SOURCE_ID, PRIMARY_PDF_URLS,
            )
            distinct_primary_excerpt = (
                sid in (SOURCE_ID, FOLLOWUP_SOURCE_ID)
                and url in PRIMARY_PDF_URLS
                and any(
                    isinstance(cur, dict)
                    and cur.get("id") in (SOURCE_ID, FOLLOWUP_SOURCE_ID)
                    and cur.get("id") != sid
                    and (cur.get("resolved_url") or cur.get("url")) == url
                    for cur in result))
            if not distinct_primary_excerpt:
                continue
        copied = dict(source)
        if sid in ids:
            # Two independent WWW runs can restart their source numbering.
            # Never attach the second article under the first article's ID.
            sid = next(
                "WEB-AI6-READ-" + str(i)
                for i in range(1, max_total + max_old + 2)
                if "WEB-AI6-READ-" + str(i) not in ids)
            copied["id"] = sid
        if historical_only:
            copied["basis"] = "PRIOR_HISTORICAL_PUBLIC_READ_NOT_CURRENT_PROOF"
        result.append(copied)
        ids.add(sid)
        if url:
            urls.add(url)
        used += 1
    return result


def append_supplemental_public_sources(current, extra, max_total=34,
                                        max_added=8):
    """Merge a bounded second public READ pass without citation-ID collisions.

    Do not add private/unread material, duplicate URLs or unverified snippets.
    This is additional evidence for independent synthesis, not verification.
    """
    return append_prior_public_sources(
        current, {"sources": extra}, max_total=max_total,
        max_old=max_added, remap_collisions=True)
