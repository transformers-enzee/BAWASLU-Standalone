"""Citation-only attribution for DANIA general WWW and attachment answers.

No model calls, new instructions, generated claims, or source-URL inference.
Model-selected source_ids are candidates, never themselves evidence of a claim.
The unchanged Build 199.9 answer generator owns all substantive wording.
"""
import re

_TAG=re.compile(r"\[\[([A-Z0-9:_-]{3,80})\]\]")
_NUM=re.compile(r"(?<!\w)\d[\d.,]*\d(?!\w)|(?<!\w)\d(?!\w)")
_WORD=re.compile(r"[^\W_]+",re.UNICODE)
_SPLIT=re.compile(r"(?<=[.!?])(\s+)(?=[A-Z])")
_REFERENCES=re.compile(r"^\s*(?:#{1,6}\s*|\*\*|__)?(?:sources|references|sumber|rujukan)(?::|\s*)(?:\*\*|__)?\s*$",re.I)
_HEADER=re.compile(r"^\s*(?:\*\*|#{1,6}\s*)(.+?)(?:\*\*)?:?\s*$")
_ATTACHMENT_LABEL=re.compile(r"\b(?:attached|uploaded|synthetic|test document|test guidance|training note|internal test)\b",re.I)
_STOP=set("""the a an and are as at be by for from has have if in into is it its
law must not of on or our per should such that the their these this those to
under upon using via was were which will with would you your
official public source sources report reports evidence document guidance
bawaslu election elections officers officer""".split())


def _words(text):
    return [s.casefold() for s in _WORD.findall(_TAG.sub("",str(text or "")))]


def _ngrams(words,n):
    return {tuple(words[i:i+n]) for i in range(len(words)-n+1)} if len(words)>=n else set()


def _literal_match(claim,excerpt):
    """Strict local text overlap; paraphrase similarity alone is not proof."""
    words=_words(claim)
    reference=_words(excerpt)
    if len(words)<8 or len(reference)<10:return False
    important={w for w in words if len(w)>=3 and w not in _STOP}
    shared={w for w in reference if w in important}
    if len(important)<5 or len(shared)<5 or len(shared)/len(important)<0.62:
        return False
    if not (_ngrams(words,5)&_ngrams(reference,5)):return False
    numbers=_NUM.findall(claim)
    return all(n in set(_NUM.findall(excerpt)) for n in numbers)


def _numbered_law_match(claim,source):
    """Only an explicitly named numbered instrument also present in a READ excerpt."""
    if not re.search(r"\b(?:law|act|regulation|peraturan|perbawaslu|undang)\b",claim,re.I):
        return False
    numbers=set(_NUM.findall(claim))
    if len(numbers)<2 or not numbers.issubset(set(_NUM.findall(source.get("excerpt") or ""))):
        return False
    return bool(re.search(r"\bbawaslu\b",claim,re.I)
                and re.search(r"\bbawaslu\b",str(source.get("title") or "")+" "+str(source.get("excerpt") or ""),re.I))


def _candidate_source(claim,eligible):
    if _TAG.search(claim):return None
    matches=[sid for sid,row in eligible.items()
             if _literal_match(claim,row["excerpt"]) or _numbered_law_match(claim,row)]
    return matches[0] if matches else None


def refine(answer,sources):
    """Only annotate supported sentences or an explicitly labelled PDF section.

    Generated wording and source_ids are untouched. An unsupported attribution
    stays uncited and appears as QA metadata, not as a manufactured citation.
    """
    result=dict(answer or {})
    body=str(result.get("body") or "")
    requested=list(dict.fromkeys(
        x for x in (result.get("source_ids") or []) if isinstance(x,str)))
    requested.extend(s for s in _TAG.findall(body) if s not in requested)
    eligible={s["id"]:s for s in sources if isinstance(s,dict)
              and s.get("id") in requested
              and s.get("read_status")=="READ" and not s.get("duplicate_of")
              and str(s.get("type") or "").startswith(("PUBLIC_","ATTACHMENT_"))
              and str(s.get("excerpt") or "").strip()}
    attachments=[sid for sid,row in eligible.items()
                 if str(row.get("type") or "").startswith("ATTACHMENT_")]
    reference_section=False
    inserted=[];checked=0;unmatched=0;inlined=0
    blocks=[]
    for raw in body.splitlines(keepends=True):
        line=raw.rstrip("\r\n");eol=raw[len(line):]
        if _REFERENCES.fullmatch(line):reference_section=True
        if reference_section or not line.strip() or line.lstrip().startswith(("~~~","|",">",chr(96)*3)):
            blocks.append(raw);continue
        if _TAG.search(line):
            inlined+=1;blocks.append(raw);continue
        heading=_HEADER.match(line)
        if heading:
            if len(attachments)==1 and _ATTACHMENT_LABEL.search(heading.group(1)):
                sid=attachments[0]
                blocks.append(line+f" [[{sid}]]"+eol)
                inserted.append(sid)
            else:blocks.append(raw)
            continue
        if line.lstrip().startswith("#") or re.search(r"https?://",line):
            blocks.append(raw);continue
        pieces=_SPLIT.split(line)
        for i in range(0,len(pieces),2):
            claim=pieces[i]
            if len(_words(claim))<8:continue
            checked+=1
            sid=_candidate_source(claim,eligible)
            if sid:
                pieces[i]=claim.rstrip()+f" [[{sid}]]"
                inserted.append(sid)
            else:unmatched+=1
        blocks.append("".join(pieces)+eol)
    result["body"]="".join(blocks)
    return result,{
        "result":"ATTRIBUTED" if inserted else ("NO_INLINE_EVIDENCE" if checked else "NO_CLAIMS_CHECKED"),
        "eligible_model_selected_sources":len(eligible),
        "markers_added":len(inserted),
        "sentences_checked":checked,
        "sentences_unmatched":unmatched,
        "prior_inline_lines":inlined,
        "source_ids_alone_are_not_proof":True,
        "method":"literal_excerpt_or_matching_numbered_law_only"
    }
