"""Pure, explicitly draft-only compact/detailed registry review projections.

These are review inputs for future authorized UI integration, NOT live AI prompts.
No candidate identity data, evidence, officer data or legal decision generation.
"""
from .assessment_registry_snapshot_20261207 import SNAPSHOT_VERSION, STATUS

def _catalog(snapshot):
    if snapshot.get("version")!=SNAPSHOT_VERSION or snapshot.get("status")!=STATUS or snapshot.get("active") is not False:
        raise ValueError("Draft review snapshot required")
    catalog=snapshot["catalog"]
    if catalog.get("active") is not False or catalog.get("status")!=STATUS:
        raise ValueError("Draft review catalog required")
    return catalog

def compact_review(snapshot):
    c=_catalog(snapshot)
    fields=("id","name_id","name_en","definition_id","definition_en","exclusion_id","exclusion_en")
    return {"version":snapshot["version"],"status":STATUS,"active":False,
            "relevance":[{k:r[k] for k in ("id","name_id","name_en","definition")} for r in c["relevance"]],
            "violations":[{k:r[k] for k in fields} for r in c["registries"]["R03"]["records"]]}

def detailed_review(snapshot, ids):
    c=_catalog(snapshot)
    if not isinstance(ids,(tuple,list)) or not ids or len(ids)>25 or any(not isinstance(x,str) for x in ids):
        raise ValueError("One to 25 explicit IDs required")
    if len(set(ids))!=len(ids):
        raise ValueError("Duplicate reference ID")
    lookup={r["id"]:r for r in c["registries"]["R03"]["records"]}
    if any(x not in lookup for x in ids):
        raise ValueError("Unknown reference ID")
    import copy
    return {"version":snapshot["version"],"status":STATUS,"active":False,
            "records":[copy.deepcopy(lookup[x]) for x in ids]}
