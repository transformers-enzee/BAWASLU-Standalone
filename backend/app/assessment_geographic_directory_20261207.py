"""Read-only administrative reference directory, backed by the pinned local file."""
import json
from functools import lru_cache
from pathlib import Path
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text
from .geography import INDONESIAN_PROVINCE_ALIASES

@lru_cache(maxsize=1)
def _load():
    raw=json.loads(Path(__file__).with_name("regions.json").read_text(encoding="utf-8"))
    provinces={str(p["code"]):p["name"] for p in raw["provinces"]}
    if len(provinces)!=len(raw["provinces"]):
        raise ValueError("Duplicate province code")
    grouped={key:[] for key in provinces}
    seen=set()
    for r in raw["regencies"]:
        code=str(r["code"]);parent=str(r["province_code"])
        if code in seen or parent not in grouped:
            raise ValueError("Invalid administrative hierarchy")
        seen.add(code)
        grouped[parent].append((code,r["name"]))
    return provinces,grouped,digest_text(canonical_json(raw))

def geographic_directory(inventory,province_code=None):
    provinces,grouped,digest=_load()
    if digest!=inventory["source_digest"]:
        raise ValueError("Geographic reference version mismatch")
    if province_code is not None and (not isinstance(province_code,str) or province_code not in provinces):
        raise ValueError("Unknown province code")
    def item(code):
        aliases=list(INDONESIAN_PROVINCE_ALIASES.get(code,[]))
        return {"code":code,"name_en":provinces[code],"name_id":aliases[0] if aliases else provinces[code],
                "aliases":aliases,"regency_city_count":len(grouped[code])}
    out={"source_digest":digest,"status":"SOURCE_APPROVAL_PENDING"}
    if province_code is None:
        out["provinces"]=[item(c) for c in sorted(provinces)]
    else:
        out["province"]=item(province_code)
        out["regencies_cities"]=[{"code":c,"name":n,"province_code":province_code} for c,n in sorted(grouped[province_code])]
    return out
