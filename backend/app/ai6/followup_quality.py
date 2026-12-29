"""AI6-only follow-up decision/coverage guidance; no new model or memory.

Uses owner-authorized PUBLIC READ conversational evidence solely for relevance.
Prior assistant prose is a discourse reference, never independent source proof,
and is never sent to WWW research. New factual claims still require the
existing independent claim-to-READ-source verification pass.
"""
import re

_CITE = re.compile(r"\[\[([A-Za-z0-9_-]{2,100})\]\]")
_BOLD = re.compile(
    r"(?m)^\s*(?:[-*]\s+|\d+[.)]\s+)?\*\*([^*\n]{2,85})\*\*")
_DECIDE = re.compile(
    r"\b(?:which\s+(?:one|option|tool|technology|system|approach|method|"
    r"platform|solution)\b|which\s+of\s+(?:these|those)\b|"
    r"what\s+(?:is|would\s+be)\s+the\s+(?:best|most\s+effective)\b|"
    r"most\s+(?:effective|suitable|appropriate|reliable|useful)\b|"
    r"best\s+(?:suited|option|choice|approach|technology|tool)\b|"
    r"should\s+(?:we|they|bawaslu)\s+(?:choose|prioriti[sz]e|prefer)\b|"
    r"recommend\s+(?:one|the\s+best)\b|"
    r"(?:yang\s+mana|mana\s+satu|manakah|teknologi\s+mana|sistem\s+mana)"
    r".{0,70}(?:paling|lebih|sesuai|berkesan|efektif|baik|utama)?\b|"
    r"(?:paling\s+(?:berkesan|efektif|sesuai|baik|tepat)|"
    r"pilihan\s+terbaik|perlu\s+diutamakan|patut\s+dipilih|"
    r"harus\s+diprioritaskan))\b", re.I)
_STRENGTH = re.compile(
    r"\b(?:strengths?|advantages?|benefits?|pros|"
    r"kelebihan|keunggulan|manfaat|faedah|kekuatan)\b", re.I)
_WEAKNESS = re.compile(
    r"\b(?:weaknesses?|limitations?|risks?|challenges?|drawbacks?|cons|"
    r"kelemahan|kekurangan|keterbatasan|kendala|risiko|cabaran|"
    r"tantangan|kekangan)\b", re.I)
_APPLICATION = re.compile(
    r"\b(?:practical\s+(?:applications?|uses?|examples?)|"
    r"real[- ]world\s+(?:applications?|uses?)|use\s+cases?|"
    r"in\s+practice|how\s+(?:to|would|could)\s+(?:apply|implement|use)|"
    r"aplikasi\s+praktikal|penerapan\s+praktis|contoh\s+penerapan|"
    r"kegunaan\s+praktikal|cara\s+(?:penggunaan|pelaksanaan)|"
    r"pelaksanaan\s+sebenar)\b", re.I)
_REASON = re.compile(
    r"\b(?:why|reasoning?|reasons?|justify|justification|"
    r"mengapa|kenapa|sebab|mengapakah|alasan|justifikasi)\b", re.I)
_CHOICE = re.compile(
    r"\b(?:recommend(?:ed|ation)?|prefer(?:red)?|choose|select(?:ed|ion)?|"
    r"best|most\s+effective|most\s+suitable|"
    r"paling\s+(?:berkesan|efektif|sesuai)|pilih(?:an)?|"
    r"syorkan|disyorkan|cadangkan|disarankan|sebaiknya)\b", re.I)
_NONRANK = re.compile(
    r"\b(?:no\s+(?:single|clear|verified|defensible)\s+(?:best|choice|option)|"
    r"not\s+(?:enough|sufficient)\s+evidence\s+to\s+(?:rank|choose|decide)|"
    r"cannot\s+(?:determine|rank|select|conclude)|"
    r"none\s+of\s+(?:these|those)|"
    r"tiada\s+(?:satu|bukti|pilihan)\b|"
    r"tidak\s+(?:dapat|boleh)\s+(?:menentukan|memilih|dipastikan)|"
    r"belum\s+(?:cukup|ada)\s+bukti)\b", re.I)
_EXPLAIN = re.compile(
    r"\b(?:because|due\s+to|since\s+it|the\s+reason|"
    r"therefore|this\s+(?:means|allows|enables)|"
    r"compared\s+(?:with|to)|whereas|"
    r"kerana|karena|sebab|disebabkan|berbanding|"
    r"oleh\s+itu|hal\s+ini\s+(?:bermakna|membolehkan))\b", re.I)
_APPLIED_IN_ANSWER = re.compile(
    r"\b(?:practical\s+applications?|use\s+cases?|"
    r"operational\s+workflow|in\s+practice|"
    r"applied\s+(?:to|in)|implemented\s+(?:by|for)|"
    r"can\s+be\s+used\s+to|could\s+be\s+used\s+to|"
    r"for\s+monitoring\s+teams|"
    r"contoh\s+(?:penggunaan|penerapan|pelaksanaan)|"
    r"aplikasi\s+praktikal|kegunaan\s+praktikal|"
    r"proses\s+pelaksanaan|langkah\s+pelaksanaan|"
    r"boleh\s+digunakan\s+untuk|dapat\s+digunakan\s+untuk)\b", re.I)
_REMOVABLE = re.compile(r"\s+[—–-]\s+.*$|[.:;]\s*$")


def decision_request(question):
    """Explicit selection/ranking request, not a generic topic keyword."""
    return bool(_DECIDE.search(str(question or "")))


def requested_obligations(question):
    """Requirements for genuine selection follow-ups across broad domains."""
    q = str(question or "")
    if not decision_request(q):
        return []
    asks = ["select_or_explicitly_disclose_why_no_choice_is_supportable",
            "explain_the_basis_for_the_selection"]
    if _STRENGTH.search(q):
        asks.append("explain_strengths")
    if _WEAKNESS.search(q):
        asks.append("explain_weaknesses")
    if _APPLICATION.search(q):
        asks.append("explain_practical_application")
    return asks


def referent_names(antecedent, max_names=12):
    """Extract bounded list labels for discourse only, never as facts."""
    if not isinstance(antecedent, dict):
        return []
    answer = antecedent.get("answer")
    body = (answer.get("body") if isinstance(answer, dict) else "") or ""
    if not isinstance(body, str):
        return []
    result, seen = [], set()
    for match in _BOLD.finditer(body):
        name = _REMOVABLE.sub("", match.group(1)).strip(" *:;.,()")
        if len(name) < 3 or len(name) > 65 or len(name.split()) > 7:
            continue
        key = name.lower()
        if key not in seen:
            result.append(name)
            seen.add(key)
        if len(result) >= max_names:
            break
    return result


def reference_context(antecedent, *, max_chars=6500):
    """In-model owner-scoped conversation cue; never sent to public search."""
    if not isinstance(antecedent, dict):
        return None
    answer = antecedent.get("answer")
    if not isinstance(answer, dict):
        return None
    body = answer.get("body")
    if not isinstance(body, str) or not body.strip():
        return None
    return {
        "status": "PREVIOUS_ASSISTANT_WORDS_FOR_REFERENCE_NOT_EVIDENCE",
        "previous_user_request_for_context_only": str(
            antecedent.get("question") or "")[:700],
        "previous_answer_excerpt_not_verified_as_source": body[:max_chars],
        "previously_listed_candidate_labels_for_comparison_not_proof":
            referent_names(antecedent),
        "rules": [
            "Resolve 'which one', 'these', 'you mentioned' and related "
            "references against the preceding discussion before answering.",
            "Choose among previously discussed candidates only if public "
            "READ sources justify that choice; otherwise explain the "
            "specific limits of a ranking and propose a supported approach.",
            "Never cite an earlier assistant answer as independent evidence. "
            "Only actual eligible READ source passages support factual claims.",
        ],
    }


def prioritized_prior_sources(antecedent):
    """Reorder only owner-checked READ PUBLIC sources cited previously.

    The text of the earlier answer determines source priority but never
    source eligibility, and nothing from this list is sent to WWW search.
    """
    if not isinstance(antecedent, dict):
        return antecedent
    sources = antecedent.get("sources")
    if not isinstance(sources, list):
        return antecedent
    answer = antecedent.get("answer")
    body = answer.get("body") if isinstance(answer, dict) else ""
    cited = list(dict.fromkeys(_CITE.findall(body or "")))
    order = {sid: n for n, sid in enumerate(cited)}
    eligible = [s for s in sources if isinstance(s, dict)
                and str(s.get("type") or "").startswith("PUBLIC_")
                and s.get("read_status") == "READ"
                and isinstance(s.get("excerpt"), str)
                and s.get("excerpt", "").strip()
                and isinstance(s.get("id"), str)]
    # Stable ordering retains original order for uncited evidence; also
    # avoids promoting inaccessible snippets or duplicate source records.
    prioritized = sorted(
        enumerate(eligible),
        key=lambda pair: (0, order[pair[1]["id"]], pair[0])
        if pair[1]["id"] in order else (1, pair[0], pair[0]))
    return {**antecedent, "sources": [source for _, source in prioritized]}


def missing_obligations(question, answer, *, referents=()):
    """Conservative, non-factual check for obvious unanswered selection asks.

    Independent claim verification still decides factual correctness. This
    only detects missing conversational obligations to request a rewrite.
    """
    obligations = requested_obligations(question)
    if not obligations:
        return []
    body = answer.get("body") if isinstance(answer, dict) else ""
    if not isinstance(body, str):
        body = ""
    prose = _CITE.sub("", body)
    low = prose.lower()
    missing = []
    known = [name for name in referents if isinstance(name, str)
             and 3 <= len(name) <= 65]
    named = any(re.search(r"(?<!\w)" + re.escape(n.lower()) + r"(?!\w)",
                          low, re.I) for n in known)
    if not (_NONRANK.search(prose) or (
            _CHOICE.search(prose) and (named or not known))):
        missing.append(obligations[0])
    if not _EXPLAIN.search(prose):
        missing.append(obligations[1])
    if "explain_strengths" in obligations and not _STRENGTH.search(prose):
        missing.append("explain_strengths")
    if "explain_weaknesses" in obligations and not _WEAKNESS.search(prose):
        missing.append("explain_weaknesses")
    if ("explain_practical_application" in obligations
            and not _APPLIED_IN_ANSWER.search(prose)):
        missing.append("explain_practical_application")
    return missing
