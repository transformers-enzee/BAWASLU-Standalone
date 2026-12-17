"""Bounded full-review pipeline for SmartRadar-only saved evidence.

Every successful batch must return one evidence row for each input source.
The final synthesis uses those derived notes, not a truncated first page.
No new web research or collection; batch failures are explicit coverage gaps.
"""
from concurrent.futures import ThreadPoolExecutor
import re
from threading import Lock
from time import sleep
from . import engine
from app.unified_ai.saved import make

BATCH_SIZE = 20
MAX_WORKERS = 6
MAX_RECOVERY_CALLS = 80  # shared per request, beyond initial review calls
MAX_RECOVERY_PER_BATCH = 15
NON_RETRYABLE = {"MODEL_NOT_CONFIGURED", "MODEL_HTTP_400", "MODEL_HTTP_401", "MODEL_HTTP_403", "MODEL_HTTP_404"}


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
        "For Candidate Listening third-party matches, use an additional third column: "
        "DIRECT_CONTEXT, AMBIGUOUS_CONTEXT or NO_RELEVANT_CONTEXT. DIRECT_CONTEXT means the text provides relevant context about the named profile, not confirmed identity. "
        "Do not infer identity from a shared name or attribute generic personal finance or investment material to the monitored person. "
        "Use AMBIGUOUS_CONTEXT if identity or topical relevance cannot be determined. "
        "This is partial evidence for a later overall synthesis.")
    try:
        raw, status = engine.generate(prompt, [], rows, "NOT_SELECTED", scope, key, model, base)
    except Exception:
        return None, [], "BATCH_REVIEW_ERROR"
    if status != "COMPLETE" or not isinstance(raw, dict):
        return None, [], status
    table = raw.get("table") or {}
    if not isinstance(table,dict) or not isinstance(table.get("rows"),list):
        return None, [], "BATCH_COVERAGE_INCOMPLETE"
    expected = set(ids)
    notes = {}
    by_id = {r["id"]:r for r in rows}
    for row in table.get("rows") or []:
        if not isinstance(row, list) or len(row) < 2:
            continue
        ident = str(row[0]).strip().strip("[]")
        note = row[1].strip() if isinstance(row[1],str) else ""
        if ident in expected and note and ident not in notes:
            note = " ".join(note.split())
            if by_id[ident].get("monitoring_relation") == "THIRD_PARTY_MENTION":
                relevance = str(row[2]).strip().upper() if len(row)>2 else "AMBIGUOUS_CONTEXT"
                if relevance not in {"DIRECT_CONTEXT","AMBIGUOUS_CONTEXT","NO_RELEVANT_CONTEXT"}:
                    relevance = "AMBIGUOUS_CONTEXT"
                note = relevance + ": " + note
            notes[ident] = note[:140]
    if set(notes) != expected:
        return notes, [ident for ident in ids if ident in notes], "BATCH_COVERAGE_INCOMPLETE"
    return notes, ids, "COMPLETE"


class RecoveryBudget:
    """Bound provider calls across parallel workers; initial batches are free."""
    def __init__(self):
        self.remaining = MAX_RECOVERY_CALLS
        self.lock = Lock()

    def take(self):
        with self.lock:
            if self.remaining <= 0:
                return False
            self.remaining -= 1
            return True


def _recover(cfg, rows, scope, key, model, base, budget):
    """Retry only missing IDs; retain validated rows even on partial failure.
    Retry once at the same size, then split adaptively down to singleton.
    Reassemble the original batch for synthesis, so retry calls do not expand
    the final model source budget. No missing record is counted as reviewed.
    """
    notes, attempts, last_status = {}, 0, "BATCH_COVERAGE_INCOMPLETE"
    pending = [(rows, False, True)]
    while pending:
        group, retried, initial = pending.pop(0)
        group = [r for r in group if r["id"] not in notes]
        if not group:
            continue
        if not initial and (attempts >= MAX_RECOVERY_PER_BATCH + 1 or not budget.take()):
            last_status = "BATCH_RECOVERY_BUDGET_EXHAUSTED"
            break
        attempts += 1
        part, ids, status = _batch(cfg, group, scope, key, model, base)
        notes.update({ident:part[ident] for ident in ids if part and ident in part})
        missing = [r for r in group if r["id"] not in notes]
        if not missing:
            continue
        last_status = status
        if status in NON_RETRYABLE:
            break
        if not retried:
            # Brief bounded backoff only for transport/rate-limit failures.
            if status in ("MODEL_TIMEOUT","MODEL_NETWORK_ERROR","MODEL_HTTP_429") or str(status).startswith("MODEL_HTTP_5"):
                sleep(0.5)
            pending.insert(0,(missing, True, False))
        elif len(missing) > 1:
            mid = len(missing)//2
            pending[0:0] = [(missing[:mid],False,False),(missing[mid:],False,False)]
    ordered = [r["id"] for r in rows if r["id"] in notes]
    missing = [r["id"] for r in rows if r["id"] not in notes]
    return notes, ordered, ("COMPLETE" if not missing else last_status), {
        "attempts": attempts, "missing_ids": missing}


def analyze(cfg, history, sources, scope, key, model, base):
    """Return final answer, status, synthesis sources and actual review metadata."""
    records = [r for r in sources if r.get("type") == "SAVED_SOCIAL"
               and r.get("read_status") == "SAVED_SNAPSHOT" and not r.get("duplicate_of")]
    descriptors = [r for r in sources if r.get("type") == "SAVED_MONITORING_SCOPE"]
    explicit_all = bool(re.search(r"\b(?:all|every|each|entire|complete|full|semua|seluruh|setiap|keseluruhan|lengkap)\b", cfg["question"], re.I))
    # Broad summaries also require per-record review, even for small corpora.
    # The caller only invokes this function for full-review requests.
    if not records or not key:
        return None
    chunks = [records[i:i+BATCH_SIZE] for i in range(0, len(records), BATCH_SIZE)]
    budget = RecoveryBudget()
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(lambda rows: _recover(cfg, rows, scope, key, model, base,budget), chunks))
    derived, reviewed, failures, reviewed_notes = [], [], [], {}
    recovered_batches = sum(status=="COMPLETE" and stats["attempts"]>1 for _,_,status,stats in results)
    retry_calls = sum(max(0,stats["attempts"]-1) for _,_,_,stats in results)
    for i, (notes, ids, status, stats) in enumerate(results, 1):
        if stats["missing_ids"]:
            failures.append({"batch": i, "status": status, "records": len(stats["missing_ids"]), "missing_ids":stats["missing_ids"]})
        if not ids:
            continue
        reviewed.extend(ids)
        reviewed_notes.update(notes)
        by_id = {r["id"]: r for r in chunks[i-1]}
        # Preserve exact source IDs and dates; the note is derived analysis,
        # not an independently observed source. Stay inside make()'s excerpt cap.
        lines = [ident + " [" + str(by_id[ident].get("monitoring_scope_id") or "scope not specified") + "] " + str(by_id[ident].get("published_at") or "unknown")[:10] +
                 ": " + notes[ident][:140] for ident in ids if cfg.get("source_mode")!="WEB_SMARTRADAR" or not re.match(r"^(?:NO_RELEVANT_CONTEXT|not relevant\b|tidak relevan\b)",notes[ident],re.I)]
        if not lines:continue
        row = make("SR-BATCH-" + str(i), "SAVED_MONITORING_BATCH", "SmartRadar reviewed batch " + str(i),
                   "\n".join(lines), review="DERIVED_REVIEW_NOT_INDEPENDENT_EVIDENCE")
        row["excerpt"] = "\n".join(lines)  # Preserve every compact item note for final synthesis.
        row["reason"] = "Derived per-record notes; use only the original source IDs listed in this batch. Not independent corroboration."
        row["original_source_ids"] = ids
        derived.append(row)
    # Preserve all validated notes, including successful records in a partial batch.
    successful_batches = len(chunks)-len(failures)
    review_meta = {"reviewed_ids":reviewed,"failures":failures,"retrieved":len(records),
                   "successful_batches":successful_batches,"total_batches":len(chunks),
                   "recovered_batches":recovered_batches,"retry_calls":retry_calls,
                   "unresolved_records":len(records)-len(reviewed)}
    # Keep compact scope descriptors in the final synthesis packet.
    scope_text = "\n".join(str(r["id"]) + " " + str(r.get("title") or "") + ": " + str(r.get("excerpt") or "") for r in descriptors)
    scope_row = make("SR-REVIEW-SCOPE", "SAVED_MONITORING_SCOPE", "SmartRadar review coverage",
                     ("Returned records: " + str(len(records)) + "; reviewed in successful batches: " +
                      str(len(reviewed)) + "; failed batches: " + str(len(failures)) + ".\n" + scope_text)[:2200])
    scope_row["excerpt"] = ("Returned records: " + str(len(records)) + "; reviewed in successful batches: " +
                            str(len(reviewed)) + "; failed batches: " + str(len(failures)) + ".\n" + scope_text)[:12000]
    public = [r for r in sources if str(r.get("type","")).startswith("PUBLIC_") and r.get("read_status")=="READ"] if cfg.get("source_mode")=="WEB_SMARTRADAR" else []
    synthesis = [scope_row] + derived + public
    if not derived and not public:
        return None, "MONITORING_BATCH_REVIEW_FAILED", synthesis, review_meta
    final_cfg = dict(cfg)
    final_cfg["monitoring_batch_synthesis"] = True
    actual = dict(cfg.get("monitoring_coverage") or {})
    actual.pop("supplied_directly",None)  # preview packet is not the actual batch review
    reviewed_set = set(reviewed)
    actual["scopes"] = [{**section,
        "retrieved_for_answer":sum(r.get("monitoring_scope_id")==section["source_id"] for r in records),
        "reviewed":sum(r.get("monitoring_scope_id")==section["source_id"] and r["id"] in reviewed_set for r in records)}
        for section in actual.get("scopes",[])]
    actual.update({"retrieved":len(records),"reviewed":len(reviewed),"failed_batches":len(failures),
                   "successful_batches":successful_batches,"recovered_batches":recovered_batches,
                   "unresolved_records":len(records)-len(reviewed)})
    final_cfg["monitoring_coverage"] = actual
    final_cfg["comparative_evidence_summaries"] = []
    final_cfg["answer_quality_requirements"] = list(cfg.get("answer_quality_requirements") or []) + [
        "Synthesize all successful SmartRadar review batches. They are derived notes from original saved sources, not independent evidence. Filter notes marked not relevant or NO_RELEVANT_CONTEXT out of substantive findings. Group recurring issues; distinguish allegations, verified information, and unverified claims. Integrate relevant public legal context in the same paragraphs with its own citations when provided.",
        "Cite batch IDs and the exact original source IDs listed in their notes. Never cite an invented source or claim unreviewed posts were examined.",
        "The application appends authoritative coverage numbers and tables. Do not repeat or estimate processing counts, coverage percentages or batch statistics in prose or tables. Describe the substantive findings and any limitations qualitatively. Do not treat overlapping categories as unique posts.",
        "Address each requested project and candidate relation separately before combining findings. Never use a different scope to support a scope-specific finding.",
        "For related candidate matches, distinguish contextual relevance from identity confirmation. Do not attribute ambiguous or irrelevant name matches to the person.",
        "Use stored sentiment labels only where provided and identify unclassified records. Do not invent topic rankings or percentages without validated counts; describe observed recurring themes instead.",
        "If the user requests an exhaustive timeline, include all relevant dated records in the reviewed batches, grouped by date if necessary."
    ]
    from . import monitoring_quality
    validated = monitoring_quality.synthesize(final_cfg,history,synthesis,scope,key,model,base,reviewed) if not public else None
    if validated is not None:
        raw,status,quality=validated
        review_meta["answer_quality"]=quality
    else:
        try:
            raw, status = engine.generate(final_cfg, history, synthesis, "READ_SOURCES_AVAILABLE" if public else "NOT_SELECTED", scope, key, model, base)
        except Exception:
            raw, status = None, "MONITORING_SYNTHESIS_ERROR"
    # For a small explicit exhaustive review, guarantee that every successful
    # per-record note is visible with its original citation and date. Synthesis
    # is still model-generated; the table is derived from validated batch rows.
    if status == "COMPLETE" and isinstance(raw, dict) and validated is None and explicit_all and len(reviewed) <= 30 and not public:
        language = engine.general_response_language(cfg)
        labels = {"English": ("Reviewed records", ["Date", "Evidence note", "Original source"]),
                  "Indonesian": ("Catatan yang ditinjau", ["Tanggal", "Catatan bukti", "Sumber asli"]),
                  "Malay": ("Rekod yang disemak", ["Tarikh", "Catatan bukti", "Sumber asal"])}
        title, columns = labels.get(language, labels["English"])
        selected = sorted((r for r in records if r["id"] in reviewed_notes), key=lambda r: (r.get("published_at") or "",r["id"]))
        raw["table"] = {"title": title, "columns": columns, "rows": [[str(r.get("published_at") or "—")[:10], reviewed_notes[r["id"]], "[["+r["id"]+"]]"] for r in selected]}
        raw["source_ids"] = list(dict.fromkeys(list(raw.get("source_ids") or []) + reviewed))
    return raw, status, synthesis, review_meta
