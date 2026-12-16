"""Bounded full-review pipeline for SmartRadar-only saved evidence.

Every successful batch must return one evidence row for each input source.
The final synthesis uses those derived notes, not a truncated first page.
No new web research or collection; batch failures are explicit coverage gaps.
"""
from concurrent.futures import ThreadPoolExecutor
import re
from . import engine
from app.unified_ai.saved import make

BATCH_SIZE = 20
MAX_WORKERS = 6


def _batch(cfg, rows, scope, key, model, base):
    ids = [r["id"] for r in rows]
    prompt = dict(cfg)
    prompt["question"] = cfg["question"] + (
        "\nInternal evidence-review batch. Examine EVERY supplied source separately. "
        "Return table columns Source ID, Relevant finding. Include exactly one row "
        "per supplied saved social source, with its exact bare ID in column 1 "
        "and a concise factual note (max 90 characters) or 'not relevant' in column 2. "
        "Do not omit sources or assume allegations are true. Preserve dates and "
        "source attribution where material. Do not combine records. "
        "This is partial evidence for a later overall synthesis.")
    try:
        raw, status = engine.generate(prompt, [], rows, "NOT_SELECTED", scope, key, model, base)
    except Exception:
        return None, [], "BATCH_REVIEW_ERROR"
    if status != "COMPLETE" or not isinstance(raw, dict):
        return None, [], status
    table = raw.get("table") or {}
    expected = set(ids)
    notes = {}
    for row in table.get("rows") or []:
        if not isinstance(row, list) or len(row) < 2:
            continue
        ident = str(row[0]).strip().strip("[]")
        note = str(row[1] or "").strip()
        if ident in expected and note and ident not in notes:
            notes[ident] = note[:140]
    if set(notes) != expected:
        return None, [], "BATCH_COVERAGE_INCOMPLETE"
    return notes, ids, "COMPLETE"


def analyze(cfg, history, sources, scope, key, model, base):
    """Return final answer, status, synthesis sources and actual review metadata."""
    records = [r for r in sources if r.get("type") == "SAVED_SOCIAL"
               and r.get("read_status") == "SAVED_SNAPSHOT" and not r.get("duplicate_of")]
    descriptors = [r for r in sources if r.get("type") == "SAVED_MONITORING_SCOPE"]
    explicit_all = bool(re.search(r"\b(?:all|every|each|entire|complete|full|semua|seluruh|setiap|keseluruhan|lengkap)\b", cfg["question"], re.I))
    if len(sources) <= engine.MODEL_SOURCE_LIMIT and not explicit_all:
        return None
    if not records or not key:
        return None
    chunks = [records[i:i+BATCH_SIZE] for i in range(0, len(records), BATCH_SIZE)]
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(lambda rows: _batch(cfg, rows, scope, key, model, base), chunks))
    derived, reviewed, failures, reviewed_notes = [], [], [], {}
    for i, (notes, ids, status) in enumerate(results, 1):
        if status != "COMPLETE":
            failures.append({"batch": i, "status": status, "records": len(chunks[i-1])})
            continue
        reviewed.extend(ids)
        reviewed_notes.update(notes)
        by_id = {r["id"]: r for r in chunks[i-1]}
        # Preserve exact source IDs and dates; the note is derived analysis,
        # not an independently observed source. Stay inside make()'s excerpt cap.
        lines = [ident + " " + str(by_id[ident].get("published_at") or "unknown")[:10] +
                 ": " + notes[ident][:110] for ident in ids]
        row = make("SR-BATCH-" + str(i), "SAVED_MONITORING_BATCH", "SmartRadar reviewed batch " + str(i),
                   "\n".join(lines), review="DERIVED_REVIEW_NOT_INDEPENDENT_EVIDENCE")
        row["excerpt"] = "\n".join(lines)  # Preserve every compact item note for final synthesis.
        row["reason"] = "Derived per-record notes; use only the original source IDs listed in this batch. Not independent corroboration."
        row["original_source_ids"] = ids
        derived.append(row)
    # Keep compact scope descriptors in the final synthesis packet, and never
    # silently omit a successful batch. 600 records / 20 = 30 batches.
    scope_text = "\n".join(str(r.get("title") or "") + ": " + str(r.get("excerpt") or "") for r in descriptors)
    scope_row = make("SR-REVIEW-SCOPE", "SAVED_MONITORING_SCOPE", "SmartRadar review coverage",
                     ("Returned records: " + str(len(records)) + "; reviewed in successful batches: " +
                      str(len(reviewed)) + "; failed batches: " + str(len(failures)) + ".\n" + scope_text)[:2200])
    scope_row["excerpt"] = ("Returned records: " + str(len(records)) + "; reviewed in successful batches: " +
                            str(len(reviewed)) + "; failed batches: " + str(len(failures)) + ".\n" + scope_text)[:12000]
    synthesis = [scope_row] + derived
    if not derived:
        return None, "MONITORING_BATCH_REVIEW_FAILED", synthesis, {"reviewed_ids": [], "failures": failures, "retrieved": len(records)}
    final_cfg = dict(cfg)
    final_cfg["monitoring_batch_synthesis"] = True
    final_cfg["monitoring_coverage"] = {**cfg.get("monitoring_coverage", {}), "reviewed": len(reviewed), "failed_batches": len(failures)}
    final_cfg["answer_quality_requirements"] = list(cfg.get("answer_quality_requirements") or []) + [
        "Synthesize all successful SmartRadar review batches. They are derived notes from original saved sources, not independent evidence.",
        "Cite batch IDs and the exact original source IDs listed in their notes. Never cite an invented source or claim unreviewed posts were examined.",
        "Report actual reviewed coverage and limitations. Do not turn counts of overlapping categories into unique post counts.",
        "If the user requests an exhaustive timeline, include all relevant dated records in the reviewed batches, grouped by date if necessary."
    ]
    try:
        raw, status = engine.generate(final_cfg, history, synthesis, "NOT_SELECTED", scope, key, model, base)
    except Exception:
        raw, status = None, "MONITORING_SYNTHESIS_ERROR"
    # For a small explicit exhaustive review, guarantee that every successful
    # per-record note is visible with its original citation and date. Synthesis
    # is still model-generated; the table is derived from validated batch rows.
    if status == "COMPLETE" and isinstance(raw, dict) and explicit_all and len(reviewed) <= 30:
        language = engine.general_response_language(cfg)
        labels = {"English": ("Reviewed records", ["Date", "Evidence note", "Original source"]),
                  "Indonesian": ("Catatan yang ditinjau", ["Tanggal", "Catatan bukti", "Sumber asli"]),
                  "Malay": ("Rekod yang disemak", ["Tarikh", "Catatan bukti", "Sumber asal"])}
        title, columns = labels.get(language, labels["English"])
        selected = sorted((r for r in records if r["id"] in reviewed_notes), key=lambda r: (r.get("published_at") or "",r["id"]))
        raw["table"] = {"title": title, "columns": columns, "rows": [[str(r.get("published_at") or "—")[:10], reviewed_notes[r["id"]], "[["+r["id"]+"]]"] for r in selected]}
        raw["source_ids"] = list(dict.fromkeys(list(raw.get("source_ids") or []) + reviewed))
    return raw, status, synthesis, {"reviewed_ids": reviewed, "failures": failures, "retrieved": len(records)}
