"""Read-only Electoral Situation Analysis over the already-authorized eligible scan.

Uses saved AI interpretations and current officer decisions. Local subject
matching is NOT a new model inference, independent corroboration or incident
clustering. Repeated normalized text is counted once per subject; existing
campaign/source counts elsewhere are unchanged.
"""
from hashlib import sha256
from .command_centre_executive import PATTERNS, BASIS, source_theme_matches
from .command_centre_narrative import remember_document, build_narrative

METHOD = "ELECTORAL_SAVED_EVIDENCE_SYNTHESIS_V1"
MAX_OBSERVATIONS = 3
MAX_EXAMPLES = 2


def empty_situation():
    return {"eligible_records": 0, "matched_records": 0, "reviewed_records": 0, "texts": set(), "subjects": {}, "discussion_documents": {}}


def _excerpt(body, match=None):
    if not body.strip():
        return ""
    # Return an original contiguous passage, not generated wording.
    start = max(0, match.start() - 100) if match else 0
    return body[start:start + 300].strip()


def _subjects(body, record):
    if record.get("reviewed"):
        # The current officer decision is authoritative. Never reintroduce
        # a conflicting AI topic or infer a different violation from text.
        basis = record.get("correction_basis") or "UNSPECIFIED_OFFICER_BASIS"
        key = BASIS.get(basis)
        return [(key or "officer:" + basis, "SUBJECT" if key else "OFFICER_BASIS",
                 basis if not key else key)]
    keys = [key for key, _ in source_theme_matches("operations",body)]
    if keys:
        return [(key, "SUBJECT", key) for key in keys]
    # Labels are a fallback, not evidence of a particular reported practice.
    return [("topic:" + g["label"], "SAVED_TOPIC", g["label"])
            for g in record.get("groups", []) if g["basis"] == "SAVED_AI_TOPIC"]


def add_situation(state, text, record, context, case_key):
    state["eligible_records"] += 1
    state["reviewed_records"] += int(bool(record.get("reviewed")))
    body = str(text or "")
    # Hash full normalized text to suppress verbatim reposts and campaign
    # duplicates. Similar paraphrases are NOT asserted to be duplicates.
    normalized = " ".join(body.split()).casefold()
    fingerprint = sha256(normalized.encode()).hexdigest() if normalized else None
    if fingerprint:
        state["texts"].add(fingerprint)
    subjects = _subjects(body[:50000], record)
    if subjects:
        state["matched_records"] += 1
    remember_document(state, fingerprint, body, subjects, record, context, case_key)
    matches = dict(source_theme_matches("operations",body)) if subjects else {}
    for key, kind, label in subjects:
        row = state["subjects"].setdefault(key, {"key": key, "kind": kind, "label": label,
            "direct_records": 0, "reviewed_records": 0, "texts": {},
            "no_text": {}})
        reviewed = bool(record.get("reviewed"))
        row["reviewed_records" if reviewed else "direct_records"] += 1
        pattern = PATTERNS["operations"].get(key)
        match = matches.get(key)
        # A saved annotation can only represent a recognized subject if its
        # validated original quote contains that subject. Topic-only fallback
        # shows the source-linked annotation as a case example, not a finding.
        annotation = next((a for a in context if not reviewed and
                           (kind == "SAVED_TOPIC" or (pattern and pattern.search(a["quote"])))), None)
        officer = record.get("officer_review") or {}
        rationale = (officer.get("violation_rationale") or officer.get("relevance_rationale")
                     or officer.get("additional_information") or "") if reviewed else ""
        example = {"case_key": case_key,
                   "basis": "OFFICER_DECISION" if reviewed else "SAVED_AI_MONITORING",
                   "description": rationale if reviewed else annotation["description"] if annotation else "",
                   "quote": annotation["quote"] if annotation else _excerpt(body, match),
                   "quote_basis": "SAVED_ANNOTATION" if annotation else "SUBJECT_PASSAGE" if match else "SOURCE_EXCERPT",
                   "publication_date": record.get("date") or None,
                   "recorded_province": record.get("province") if reviewed else None,
                   "officer_correction_basis": record.get("correction_basis") if reviewed else None}
        # Retain one representative per identical body, favoring a current
        # officer decision and then a nonempty rationale/annotation.
        target = row["texts"] if fingerprint else row["no_text"]
        identity = fingerprint or case_key.split(":")[-1]
        previous = target.get(identity)
        def quality(item):
            return (item["basis"] == "OFFICER_DECISION", bool(item["description"]),
                    item["quote_basis"] != "SOURCE_EXCERPT")
        if previous is None or quality(example) > quality(previous):
            target[identity] = example


def finish_situation(state):
    observations = []
    for row in state["subjects"].values():
        texts = list(row["texts"].values())
        reviewed = [e for e in texts if e["basis"] == "OFFICER_DECISION"]
        monitored = [e for e in texts if e["basis"] == "SAVED_AI_MONITORING"]
        # When both routes contribute distinct text, show one example from
        # each. Never present two copies of the same text as separate support.
        def order(items):
            return sorted(items, key=lambda e: (not bool(e["description"]),
                e["quote_basis"] == "SOURCE_EXCERPT", e["case_key"]))
        examples = (order(reviewed)[:1] + order(monitored)[:1]
                    if reviewed and monitored else order(texts)[:MAX_EXAMPLES])
        if not examples:
            examples = order(list(row["no_text"].values()))[:1]
        observations.append({k: row[k] for k in ("key", "kind", "label", "direct_records", "reviewed_records")} |
             {"distinct_texts": len(texts), "distinct_reviewed_texts": len(reviewed),
              "distinct_monitoring_texts": len(monitored), "examples": examples})
    # Display order is a transparent coverage heuristic, not a severity,
    # likelihood, urgency or risk ranking. Officer evidence takes precedence.
    observations.sort(key=lambda o: (-int(o["reviewed_records"] > 0),
        -int(o["kind"] == "SUBJECT"), -int(bool(o["distinct_reviewed_texts"] and o["distinct_monitoring_texts"])),
        -o["distinct_texts"], o["key"]))
    return {"method": METHOD, "eligible_records": state["eligible_records"],
            "classified_records": state["matched_records"],
            "unclassified_records": state["eligible_records"] - state["matched_records"],
            "distinct_texts": len(state["texts"]), "subject_count": len(observations),
            "observations": observations[:MAX_OBSERVATIONS],
            "narrative": build_narrative(state, observations),
            "provider_called": False}
