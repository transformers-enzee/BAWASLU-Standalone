"""Read-only draft catalog v2 for development content review. Never active runtime input."""
import json
from pathlib import Path
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS

VERSION = "20261207-draft.2"
REQUIRED = ("name_id", "name_en", "definition_id", "definition_en", "exclusion_id",
            "exclusion_en", "classification_reason_guidance_en")

def load_review_catalog():
    data = json.loads(Path(__file__).with_name("assessment_reference_seed_20261207_draft2.json").read_text(encoding="utf-8"))
    if data.get("version") != VERSION or data.get("active") is not False or data.get("status") != "DRAFT_NOT_APPROVED":
        raise ValueError("Draft catalog only")
    registries = data["registries"]
    if set(registries) != {f"R{i:02}" for i in range(1, 7)}:
        raise ValueError("Unexpected registry set")
    if tuple(x["id"] for x in data["relevance"]) != ER + BR:
        raise ValueError("Unexpected relevance set")
    rows = registries["R03"]["records"]
    if tuple(x["id"] for x in rows) != VIOLATIONS:
        raise ValueError("Unexpected violation set")
    for r in rows:
        if any(not isinstance(r.get(k),str) or not r[k].strip() for k in REQUIRED):
            raise ValueError("Missing bilingual review content")
        if r.get("status") != "DRAFT_NOT_APPROVED" or r.get("legal_mappings") or r.get("decision_rule_status") != "NOT_APPROVED_NO_EXECUTABLE_LEGAL_RULE":
            raise ValueError("Unexpected active rule")
        expected = 2 if r["id"] == "V99" else 5
        criteria = r["detailed_criteria"]
        if len(criteria) != expected or [x["id"] for x in criteria] != [f"{r['id']}-C{i:02}" for i in range(1,expected+1)]:
            raise ValueError("Invalid criterion IDs")
        if any(not x.get("question_id") or not x.get("question_en") for x in criteria):
            raise ValueError("Missing bilingual question")
    return data
