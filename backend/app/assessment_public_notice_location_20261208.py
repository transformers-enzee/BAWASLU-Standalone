"""Normalize an agreed public institutional venue name against local draft metadata.

No source search, personal location inference, legal jurisdiction or routing.
Only an exact already-extracted, reconciled administrative name is considered.
"""
from .assessment_geographic_directory_20261207 import _load
from .geography import INDONESIAN_PROVINCE_ALIASES


def institutional_location_reference(location):
    out={"status":"UNRESOLVED","province":None,"kabupaten_kota":None,
         "source_digest":None,"approval_status":"SOURCE_APPROVAL_PENDING",
         "event_location_verified":False}
    if not isinstance(location,dict) or location.get("status")!="AGREEMENT_NOT_VERIFIED":
        return out
    value=location.get("value")
    quotes=location.get("quotes")
    if not isinstance(value,str) or not value.strip() or not isinstance(quotes,list) or not quotes or any(not isinstance(q,str) or value not in q for q in quotes):
        return out
    provinces,grouped,digest=_load()
    out["source_digest"]=digest
    name=" ".join(value.strip().split())
    if name.casefold().startswith("kab. "):
        name="Kabupaten "+name[5:]
    key=name.casefold()
    province_key=key.removeprefix("provinsi ")
    province_matches={code for code,n in provinces.items() if province_key in
        {alias.casefold() for alias in [n,*INDONESIAN_PROVINCE_ALIASES.get(code,[])]}}
    regency_matches=[(parent,code,n) for parent,children in grouped.items()
        for code,n in children if n.casefold()==key]
    if len(province_matches)+len(regency_matches)!=1:
        return {**out,"status":"AMBIGUOUS_DRAFT_MATCH" if province_matches or regency_matches else "NO_DRAFT_MATCH"}
    regency=None
    if regency_matches:
        parent,code,n=regency_matches[0]
        regency={"code":code,"name":n}
    else:
        parent=next(iter(province_matches))
    aliases=INDONESIAN_PROVINCE_ALIASES.get(parent,[])
    return {**out,"status":"UNIQUE_DRAFT_MATCH",
            "province":{"code":parent,"name_id":aliases[0] if aliases else provinces[parent],"name_en":provinces[parent]},
            "kabupaten_kota":regency}
