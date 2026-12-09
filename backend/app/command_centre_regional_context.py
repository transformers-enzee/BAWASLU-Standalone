"""Regional source-topic overview, not semantic synthesis or incident attribution."""
from collections import Counter
from .geography import province_code_for
from .command_centre_executive import PATTERNS

def _allowed(code,officer):
    return bool(code and (officer.get("geographic_scope")=="Nationwide" or
        (officer.get("geographic_scope") in ("Province","Regency/City") and
         code==province_code_for(officer.get("province"),officer.get("province_code")))))

def _bucket():
    return {"records":0,"matched_records":0,"themes":{},"officer_bases":Counter(),
            "saved_examples":[],"unmatched_records":0}

def _theme_matches(body):
    return {k:m for k,p in PATTERNS["operations"].items() if (m:=p.search(body))}

def add_regional(out,officer,record,text,context,case_key):
    # Same eligible campaign/source pairs and geographic associations as overview.
    # A mention is an association with a whole record, never an incident location.
    mention_codes={province_code_for(name) for name in record.get("mentions",[])}
    jurisdiction=province_code_for(record.get("province"))
    body=str(text or "")[:50000]
    matches=_theme_matches(body)
    for code in sorted(mention_codes|({jurisdiction} if jurisdiction else set())):
        if not _allowed(code,officer):continue
        entry=out.setdefault(code,{"mentions":_bucket(),"jurisdiction":_bucket()})
        if code in mention_codes:
            row=entry["mentions"]
            row["records"]+=1
            row["matched_records" if matches else "unmatched_records"]+=1
            for theme,m in matches.items():
                item=row["themes"].setdefault(theme,{"key":theme,"records":0,"example":None})
                item["records"]+=1
                if item["example"] is None:
                    start=max(0,m.start()-80)
                    end=min(len(body),max(m.end()+100,start+180))
                    item["example"]={"quote":body[start:end].strip(),"case_key":case_key,
                                     "publication_date":record.get("date") or None}
            if context and len(row["saved_examples"])<2:
                candidate=context[0]
                if not any(x["quote"]==candidate["quote"] for x in row["saved_examples"]):
                    row["saved_examples"].append({**candidate,"case_key":case_key,
                                                  "publication_date":record.get("date") or None})
        if code==jurisdiction and record.get("reviewed"):
            row=entry["jurisdiction"]
            row["records"]+=1
            basis=record.get("correction_basis")
            if basis:row["officer_bases"][basis]+=1

def finish_regional(out):
    for entry in out.values():
        row=entry["mentions"]
        row["themes"]=sorted(row["themes"].values(),key=lambda x:(-x["records"],x["key"]))
    return out
