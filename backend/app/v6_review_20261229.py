"""Private developer review bundle for the V6 calibration package.

The five proposed calibration references have to be read by a developer before anything is
frozen, and the reading has to happen without the post text leaving restricted storage. This
module builds that reading surface: one self-contained HTML page (no network, no external
assets, no application route) plus a machine-readable companion, written owner-only into the
private benchmark store.

What the page shows, and how it separates the three authorities:

* **Direct source evidence** - the post's own text, platform, publication date and every
  verbatim basis excerpt, marked in the text itself.
* **Registry-derived information** - the R03 violation definitions and the ER/BR criterion
  definitions exactly as the draft registry holds them, each carrying ``DRAFT_NOT_APPROVED``.
* **Proposed AI interpretation** - every value the model proposed, with its confidence, its
  basis excerpt and its note. Nothing proposed is presented as a reference.

Every field carries three reviewer actions - confirm, correct, unresolved - that the page
records locally and exports as JSON. :func:`record_decisions` appends those decisions to an
append-only audit log in the private store; it never edits the package, never sets
``HUMAN_CONFIRMED`` and never promotes a proposal to a reference. Freezing is a later,
explicitly authorized step that this module deliberately cannot perform.

``BAWASLU_V6_REVIEW_20261229_1``.
"""
import hashlib
import html
import json
import os
import time
from pathlib import Path

from . import benchmark_private_20261229 as store
from . import benchmark_v6_calibration_20261229 as calibration

REVIEW_VERSION = "BAWASLU_V6_REVIEW_20261229_1"
STORE_DIR = "review/v6-review"
PAGE_NAME = "v6-calibration-review.html"
COMPANION_NAME = "v6-calibration-review.json"
AUDIT_NAME = "decisions.jsonl"

DECISIONS = ("CONFIRM", "CORRECT", "UNRESOLVED")

# Registry-backed fields the reviewer confirms, in the order the page presents them.
FIELD_LABELS = {
    "relevance": "Overall relevance",
    "geography": "Geographic locations and roles",
    "province_regency": "Province / regency attribution",
    "candidate_identity": "Candidate identities and involvement",
    "screening": "Potential-violation screening",
    "r03_categories": "R03 violation proposals",
    "claim_attribution": "Allegation versus reported finding",
    "dates": "Dates",
    "unknowns": "Unknown and insufficient information",
    "phase2": "Conditional Phase 2 decision",
    "human_review": "HR01–HR03 recommendation",
}

BACKEND = Path(__file__).resolve().parent
SEED = BACKEND / "assessment_reference_seed_20261207.json"


def _repository_root():
    return Path(__file__).resolve().parents[2]


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def registry_records():
    """The draft registry's own definitions - never an invented label."""
    bundle = json.loads(SEED.read_text(encoding="utf-8"))
    if bundle.get("active") is not False:
        raise ValueError("unexpected registry state")
    criteria = {row["id"]: {"label": row["label"], "definition": row["definition"]}
                for row in bundle["relevance"]}
    violations = {row["id"]: {"label": row["label"], "definition": row["definition"],
                              "exclusion": row.get("exclusion", ""), "status": row["status"]}
                  for row in bundle["registries"]["R03"]["records"]}
    return {"version": bundle["version"], "status": "DRAFT_NOT_APPROVED",
            "criteria": criteria, "violations": violations}


def _excerpts(case):
    found = []
    for block in (case.get("proposed_reference") or {}).values():
        if isinstance(block, dict):
            excerpt = block.get("basis_excerpt")
            if isinstance(excerpt, str) and excerpt.strip():
                found.append(excerpt.strip())
    for item in (case.get("proposed_reference") or {}).get("r03_categories", {}).get("proposed", {}).get("proposed", []) or []:
        evidence = item.get("evidence")
        if isinstance(evidence, str) and evidence.strip():
            found.append(evidence.strip())
    seen, ordered = set(), []
    for excerpt in found:
        if excerpt not in seen:
            seen.add(excerpt)
            ordered.append(excerpt)
    return ordered


def _highlight(text, excerpts):
    escaped = html.escape(text)
    for excerpt in excerpts:
        needle = html.escape(excerpt)
        if needle and needle in escaped:
            escaped = escaped.replace(needle, "<mark>" + needle + "</mark>", 1)
    return escaped


def _summary(path, block, registry):
    """A readable line for one proposed field, never a reinterpretation of it."""
    proposed = block.get("proposed")
    if path == "relevance":
        proposed = proposed or {}
        criteria = proposed.get("criteria") or {}
        named = ", ".join(f"{k}={v}" for k, v in sorted(criteria.items())) or "no criterion stated"
        categories = ", ".join(proposed.get("categories") or []) or "none"
        return "%s · categories: %s · criteria: %s · %s" % (
            proposed.get("label", "UNKNOWN"), categories, named, proposed.get("reason", ""))
    if path.startswith("relevance."):
        return str(proposed)
    if path == "geography":
        return " · ".join("%s — %s — %s" % (row.get("mention"), row.get("role"), row.get("reason", ""))
                          for row in (proposed or [])) or "no location proposed"
    if path == "province_regency":
        proposed = proposed or {}
        return "province: %s (%s) · regency/city: %s" % (
            proposed.get("province") or "none", proposed.get("attribution") or "none",
            proposed.get("regency_city") or "none")
    if path == "candidate_identity":
        return " · ".join("%s — %s — %s — %s" % (row.get("mention"), row.get("canonical_name"),
                                                row.get("identity_status"), row.get("involvement"))
                          for row in (proposed or [])) or "no candidate proposed"
    if path == "screening":
        proposed = proposed or {}
        possible = ", ".join(proposed.get("possible_types") or []) or "none"
        context = ", ".join(proposed.get("needs_context_types") or []) or "none"
        return "%s · possible: %s · needs context: %s · %s" % (
            proposed.get("status", "UNKNOWN"), possible, context, proposed.get("reason", ""))
    if path == "r03_categories":
        rows = (proposed or {}).get("proposed") or []
        if not rows:
            return "no category proposed · %s" % (proposed or {}).get("rule", "")
        parts = []
        for row in rows:
            record = registry["violations"].get(row.get("code"), {})
            parts.append("%s %s — %s — %s (registry %s)" % (
                row.get("code"), record.get("label", row.get("label", "")), row.get("status"),
                row.get("reported_act", ""), row.get("registry_status", record.get("status", ""))))
        return " · ".join(parts)
    if path == "claim_attribution":
        proposed = proposed or {}
        return "speaker: %s · nature: %s · attributed to: %s" % (
            proposed.get("speaker") or "not stated", proposed.get("nature") or "not stated",
            proposed.get("attributed_to") or proposed.get("alleged_actor") or "not stated")
    if path == "dates":
        proposed = proposed or {}
        rows = proposed.get("dates") or []
        return ("%s (precision %s)" % (", ".join("%s [%s]" % (r.get("value"), r.get("kind")) for r in rows) or "no date",
                                       proposed.get("temporal_precision", "NONE")))
    if path == "unknowns":
        return " · ".join(proposed or []) or "no unknown recorded"
    if path == "phase2":
        proposed = proposed or {}
        gates = ", ".join("%s=%s" % (k, proposed.get(k)) for k in ("P201", "P202", "P203", "P204"))
        return "%s · execution allowed: %s" % (gates, proposed.get("execution_allowed"))
    if path == "human_review":
        proposed = proposed or {}
        return "%s · reasons: %s · automatic referral: %s" % (
            proposed.get("recommendation"), ", ".join(proposed.get("reasons") or []) or "none",
            proposed.get("automatic_referral"))
    return json.dumps(proposed, ensure_ascii=False)[:400]


def _field(path, label, block, registry, group, evidence_kind):
    return {
        "path": path, "label": label, "group": group, "evidence_kind": evidence_kind,
        "status": block.get("status", "PROPOSED_AI_ASSISTED") if isinstance(block, dict) else "PROPOSED_AI_ASSISTED",
        "summary": _summary(path, block if isinstance(block, dict) else {"proposed": block}, registry),
        "basis_excerpt": block.get("basis_excerpt") if isinstance(block, dict) else None,
        "confidence": block.get("confidence") if isinstance(block, dict) else None,
        "note": block.get("note") if isinstance(block, dict) else None,
        "proposed": block.get("proposed") if isinstance(block, dict) else block,
    }


def case_fields(case, registry):
    reference = case["proposed_reference"]
    fields = [_field("relevance", FIELD_LABELS["relevance"], reference.get("relevance", {}), registry,
                     "Relevance", "PROPOSED_AI")]
    criteria = ((reference.get("relevance") or {}).get("proposed") or {}).get("criteria") or {}
    for code in list(registry["criteria"]):
        record = registry["criteria"][code]
        state = criteria.get(code, "NOT_STATED")
        fields.append({
            "path": "relevance." + code, "label": "%s — %s" % (code, record["label"]),
            "group": "12 ER/BR criteria", "evidence_kind": "REGISTRY + PROPOSED_AI",
            "status": "PROPOSED_AI_ASSISTED", "summary": state,
            "registry_definition": record["definition"],
            "basis_excerpt": (reference.get("relevance") or {}).get("basis_excerpt") if state != "NOT_STATED" else None,
            "confidence": (reference.get("relevance") or {}).get("confidence"),
            "note": None if state != "NOT_STATED" else "the proposal does not address this criterion",
            "proposed": state,
        })
    for key in ("geography", "province_regency", "candidate_identity", "screening", "r03_categories",
                "claim_attribution", "dates", "unknowns", "phase2", "human_review"):
        fields.append(_field(key, FIELD_LABELS[key], reference.get(key, {}), registry,
                             "Assessment", "PROPOSED_AI"))
    for field in fields:
        if field["path"] == "r03_categories":
            rows = ((reference.get("r03_categories") or {}).get("proposed") or {}).get("proposed") or []
            field["registry_records"] = [
                dict(code=row.get("code"), **(registry["violations"].get(row.get("code")) or {}))
                for row in rows]
    return fields


def build_bundle(package, package_sha256, registry=None, provenance=None):
    registry = registry or registry_records()
    cases = []
    for case in package["cases"]:
        reference = case["proposed_reference"]
        cases.append({
            "public_id": case["public_id"],
            "case_class": case["case_class"],
            "platform": case.get("platform"),
            "published_at": case.get("published_at"),
            "language": case.get("language"),
            "text": case["text"],
            "excerpts": _excerpts(case),
            "screening": case.get("screening"),
            "fields": case_fields(case, registry),
            "reference_provenance": reference.get("provenance"),
            "sampling_provenance": (provenance or {}).get(case["public_id"]),
        })
    return {
        "review_version": REVIEW_VERSION,
        "calibration_version": package["calibration_version"],
        "dataset_id": package["dataset_id"],
        "package_sha256": package_sha256,
        "package_status": package["status"],
        "reference_status": package["reference_status"],
        "reviewer": package.get("reviewer"),
        "registry": {"version": registry["version"], "status": registry["status"]},
        "cases": cases,
    }


CSS = """
:root{--ink:#0f172a;--muted:#5b6b7f;--line:#d7dee7;--bg:#f6f8fa;--card:#fff;
--source:#0b6b4f;--registry:#1d4ed8;--proposed:#8a4b00;--warn:#8a1c1c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
header{background:#0f172a;color:#fff;padding:20px 24px}
header h1{margin:0 0 6px;font-size:20px}
header p{margin:0;color:#c9d4e2;font-size:13px}
main{max-width:1080px;margin:0 auto;padding:24px}
.banner{border:1px solid #e0b4b4;background:#fdf2f2;color:var(--warn);
border-radius:8px;padding:12px 14px;margin-bottom:18px;font-size:13px}
.legend{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:20px;font-size:12px}
.tag{display:inline-block;padding:2px 8px;border-radius:999px;font-weight:600;font-size:11px;
letter-spacing:.02em;text-transform:uppercase}
.tag.source{background:#e6f5ef;color:var(--source)}
.tag.registry{background:#e8eefc;color:var(--registry)}
.tag.proposed{background:#fdf0e3;color:var(--proposed)}
nav{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:20px}
nav a{display:inline-block;margin:2px 12px 2px 0;color:var(--registry);text-decoration:none;font-size:13px}
section.case{background:var(--card);border:1px solid var(--line);border-radius:10px;
padding:20px;margin-bottom:26px}
section.case h2{margin:0 0 4px;font-size:17px}
.meta{color:var(--muted);font-size:12px;margin-bottom:14px}
pre.source{white-space:pre-wrap;background:#fbfcfd;border:1px solid var(--line);border-radius:8px;
padding:14px;font:14px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;margin:0 0 16px}
mark{background:#fff2a8;padding:0 2px}
.field{border-top:1px solid var(--line);padding:14px 0}
.field:first-of-type{border-top:none}
.field h3{margin:0 0 4px;font-size:14px}
.field .value{font-size:14px;margin:6px 0}
.field .excerpt{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;
background:#fbfcfd;border-left:3px solid var(--line);padding:6px 10px;margin:6px 0;color:#334155}
.field .def{font-size:12.5px;color:var(--muted);margin:4px 0}
.field .note{font-size:12.5px;color:var(--warn)}
.controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:8px}
.controls label{font-size:12.5px;border:1px solid var(--line);border-radius:6px;padding:4px 9px;
cursor:pointer;background:#fff}
.controls input{vertical-align:-2px;margin-right:5px}
.controls textarea{width:100%;min-height:44px;font:13px/1.45 inherit;border:1px solid var(--line);
border-radius:6px;padding:6px 8px;margin-top:6px}
.bar{position:sticky;top:0;background:#fff;border:1px solid var(--line);border-radius:8px;
padding:12px 14px;margin-bottom:18px;display:flex;gap:12px;align-items:center;flex-wrap:wrap;
box-shadow:0 1px 3px rgba(15,23,42,.06);z-index:5}
.bar button{font:600 13px/1 inherit;padding:9px 14px;border-radius:7px;border:1px solid #0f172a;
background:#0f172a;color:#fff;cursor:pointer}
.bar button.secondary{background:#fff;color:#0f172a}
.bar .count{font-size:12.5px;color:var(--muted)}
footer{color:var(--muted);font-size:12px;padding:8px 0 40px}
@media print{.bar,nav{display:none}body{background:#fff}section.case{break-inside:avoid}}
"""

SCRIPT = """
(function(){
 var KEY='v6-review:'+document.body.dataset.package;
 var mem={};
 try{var saved=JSON.parse(localStorage.getItem(KEY)||'{}');for(var k in saved)mem[k]=saved[k];}catch(e){}
 function store(){return mem}
 function save(v){mem=v;try{localStorage.setItem(KEY,JSON.stringify(v))}catch(e){}}
 function count(){var v=store();var n=Object.keys(v).length;var el=document.getElementById('count');
  if(el)el.textContent=n+' field'+(n===1?'':'s')+' recorded in this browser';}
 document.querySelectorAll('.field').forEach(function(f){
  var path=f.dataset.path;
  function sync(){var v=store()[path]||{};
   f.querySelectorAll('input[type=radio]').forEach(function(r){r.checked=(v.decision===r.value)});
   var t=f.querySelector('textarea');if(t)t.value=v.corrected_value||'';
   var n=f.querySelector('input.note');if(n)n.value=v.note||'';
  }
  function write(patch){var v=store();var cur=v[path]||{};for(var k in patch)cur[k]=patch[k];
   v[path]=cur;save(v);count();}
  f.querySelectorAll('input[type=radio]').forEach(function(r){
   r.addEventListener('change',function(){write({decision:r.value})})});
  var t=f.querySelector('textarea');
  if(t)t.addEventListener('input',function(){write({corrected_value:t.value})});
  var n=f.querySelector('input.note');
  if(n)n.addEventListener('input',function(){write({note:n.value})});
  sync();
 });
 document.getElementById('export').addEventListener('click',function(){
  var v=store();var rows=[];
  Object.keys(v).forEach(function(path){
   var d=v[path]||{};if(!d.decision)return;
   rows.push({field:path,decision:d.decision,corrected_value:d.corrected_value||'',note:d.note||''});
  });
  var payload={review_version:document.body.dataset.review,
   package_sha256:document.body.dataset.package,
   exported_at:new Date().toISOString(),
   reviewer:document.getElementById('reviewer').value||'',
   decisions:rows};
  var blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});
  var a=document.createElement('a');a.href=URL.createObjectURL(blob);
  a.download='v6-calibration-decisions.json';document.body.appendChild(a);a.click();
  a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},2000);
 });
 count();
})();
"""


def _field_html(field):
    tags = '<span class="tag proposed">proposed AI</span>'
    if field.get("registry_definition") or field.get("registry_records"):
        tags += ' <span class="tag registry">registry</span>'
    if field.get("basis_excerpt"):
        tags += ' <span class="tag source">source excerpt</span>'
    parts = ['<div class="field" data-path="%s">' % html.escape(field["path"]),
             '<h3>%s %s</h3>' % (html.escape(field["label"]), tags),
             '<div class="value">%s</div>' % html.escape(field["summary"] or "")]
    if field.get("registry_definition"):
        parts.append('<div class="def"><strong>Registry definition:</strong> %s</div>'
                     % html.escape(field["registry_definition"]))
    for record in field.get("registry_records") or []:
        parts.append('<div class="def"><strong>%s %s</strong> (registry status %s): %s '
                     '<em>Excluded when:</em> %s</div>' % (
                         html.escape(str(record.get("code"))), html.escape(str(record.get("label") or "")),
                         html.escape(str(record.get("status") or "")),
                         html.escape(str(record.get("definition") or "")),
                         html.escape(str(record.get("exclusion") or ""))))
    if field.get("basis_excerpt"):
        parts.append('<div class="excerpt">%s</div>' % html.escape(field["basis_excerpt"]))
    if field.get("note"):
        parts.append('<div class="note">%s</div>' % html.escape(str(field["note"])))
    if field.get("confidence"):
        parts.append('<div class="def">proposal confidence: %s</div>' % html.escape(str(field["confidence"])))
    parts.append('<div class="controls">'
                 '<label><input type="radio" name="%s" value="CONFIRM">Confirm</label>'
                 '<label><input type="radio" name="%s" value="CORRECT">Correct</label>'
                 '<label><input type="radio" name="%s" value="UNRESOLVED">Unresolved</label>'
                 '</div>' % (html.escape(field["path"]), html.escape(field["path"]), html.escape(field["path"])))
    parts.append('<textarea placeholder="Correction, or why this is unresolved"></textarea>'
                 '<input class="note" type="text" placeholder="Reviewer note" '
                 'style="width:100%;margin-top:6px;border:1px solid #d7dee7;border-radius:6px;'
                 'padding:6px 8px;font:13px/1.45 inherit">')
    parts.append('</div>')
    return "\n".join(parts)


def _provenance_html(provenance):
    rows = provenance.get("checks") or []
    items = "".join('<li>%s <strong>%s</strong> — %s</li>' % (
        "✓" if row.get("passed") else "✗", html.escape(row.get("check", "")),
        html.escape(row.get("detail", ""))) for row in rows)
    return ('<div class="field" style="border:1px solid #d7dee7;border-radius:8px;'
            'padding:10px 12px;margin-bottom:14px;background:#fbfcfd">'
            '<h3>Sampling provenance <span class="tag registry">registry + store</span></h3>'
            '<div class="def">%s</div><ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px">%s</ul></div>'
            % (html.escape(provenance.get("disclosure", "")), items))


def render_html(bundle):
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
           '<meta name="robots" content="noindex,nofollow">',
           '<title>V6 calibration — private developer review</title>',
           '<style>%s</style></head>' % CSS,
           '<body data-review="%s" data-package="%s">' % (
               html.escape(bundle["review_version"]), html.escape(bundle["package_sha256"])),
           '<header><h1>V6 calibration — private developer review</h1>',
           '<p>%s · %s · package %s</p></header>' % (
               html.escape(bundle["calibration_version"]), html.escape(bundle["dataset_id"]),
               html.escape(bundle["package_sha256"][:16])),
           '<main>',
           '<div class="banner"><strong>Every proposed value below is an AI-assisted proposal, '
           'not a reference.</strong> Nothing is confirmed by opening this page. Confirming a '
           'field records your decision only; the package stays %s until you approve a freeze '
           'in a separate, explicit step.</div>' % html.escape(bundle["package_status"]),
           '<div class="legend"><span class="tag source">direct source evidence</span>'
           '<span class="tag registry">registry-derived</span>'
           '<span class="tag proposed">proposed AI interpretation</span></div>',
           '<div class="bar"><strong>Review actions</strong>',
           '<input id="reviewer" placeholder="Your name" style="padding:8px 10px;border:1px solid #d7dee7;'
           'border-radius:6px;font:13px/1 inherit">',
           '<button id="export">Export decisions</button>',
           '<button class="secondary" onclick="window.print()">Print</button>',
           '<span class="count" id="count"></span></div>',
           '<nav><strong>Cases:</strong> ']
    for index, case in enumerate(bundle["cases"], 1):
        out.append('<a href="#case-%d">%d · %s · %s</a>' % (
            index, index, html.escape(case["case_class"]), html.escape(case["public_id"])))
    out.append('</nav>')
    for index, case in enumerate(bundle["cases"], 1):
        out.append('<section class="case" id="case-%d">' % index)
        out.append('<h2>Case %d — %s</h2>' % (index, html.escape(case["case_class"])))
        out.append('<div class="meta">public id %s · platform %s · published %s · language %s</div>' % (
            html.escape(case["public_id"]), html.escape(str(case["platform"])),
            html.escape(str(case["published_at"])), html.escape(str(case["language"]))))
        if case.get("sampling_provenance"):
            out.append(_provenance_html(case["sampling_provenance"]))
        out.append('<p class="meta"><span class="tag source">direct source evidence</span> '
                   'full original text, verbatim; highlighted spans are the proposal\'s own basis excerpts.</p>')
        out.append('<pre class="source">%s</pre>' % _highlight(case["text"], case["excerpts"]))
        for field in case["fields"]:
            out.append(_field_html(field))
        out.append('</section>')
    out.append('<footer>Generated from the restricted private store. Post text, public ids and '
               'proposed references stay out of the repository and out of every application route. '
               'Registry definitions are %s.</footer>' % html.escape(bundle["registry"]["status"]))
    out.append('</main><script>%s</script></body></html>' % SCRIPT)
    return "\n".join(out)


def build(package, package_sha256, registry=None, provenance=None):
    bundle = build_bundle(package, package_sha256, registry, provenance)
    return {"bundle": bundle, "html": render_html(bundle),
            "companion": json.dumps(bundle, indent=2, ensure_ascii=False)}


def write_bundle(package, package_sha256, directory=None, provenance=None):
    """Write the review surface into the private store, never into the repository."""
    calibration.validate_package(package)
    target = store.directory(directory)
    root = _repository_root()
    resolved = target.resolve()
    if resolved == root or root in resolved.parents:
        raise SystemExit("Refusing to write calibration review into the repository: %s" % resolved)
    built = build(package, package_sha256, registry=None, provenance=provenance)
    folder = resolved / STORE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    written = {}
    for name, text in ((PAGE_NAME, built["html"]), (COMPANION_NAME, built["companion"])):
        path = folder / name
        path.write_text(text, encoding="utf-8")
        os.chmod(path, 0o600)
        written[name] = {"path": str(path), "bytes": path.stat().st_size,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return written


def record_decisions(payload, package_sha256, directory=None, reviewer=None):
    """Append reviewer decisions to the audit log. Never changes the package or its provenance."""
    if payload.get("package_sha256") != package_sha256:
        raise ValueError("decisions were exported against a different package digest")
    rows = payload.get("decisions") or []
    if not rows:
        raise ValueError("no decisions to record")
    known = set(FIELD_LABELS) | {"relevance." + code for code in registry_records()["criteria"]}
    audit = store.directory(directory) / STORE_DIR / AUDIT_NAME
    audit.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(audit.parent, 0o700)
    recorded_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    name = reviewer or payload.get("reviewer") or "unrecorded"
    with audit.open("a", encoding="utf-8") as handle:
        for row in rows:
            field = row.get("field")
            decision = row.get("decision")
            if field not in known:
                raise ValueError("unknown review field: %s" % field)
            if decision not in DECISIONS:
                raise ValueError("unknown decision: %s" % decision)
            handle.write(json.dumps({"recorded_at": recorded_at, "reviewer": name,
                                     "package_sha256": package_sha256, "field": field,
                                     "decision": decision,
                                     "corrected_value": row.get("corrected_value") or "",
                                     "note": row.get("note") or "",
                                     "reference_effect": "RECORDED_ONLY_NOT_CONFIRMED"},
                                    ensure_ascii=False) + "\n")
    os.chmod(audit, 0o600)
    return {"audit": str(audit), "recorded": len(rows), "reviewer": name,
            "package_unchanged": True}


def audit_log(directory=None):
    path = store.directory(directory) / STORE_DIR / AUDIT_NAME
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


__all__ = ["REVIEW_VERSION", "STORE_DIR", "PAGE_NAME", "COMPANION_NAME", "AUDIT_NAME", "DECISIONS",
           "FIELD_LABELS", "registry_records", "case_fields", "build_bundle", "render_html",
           "build", "write_bundle", "record_decisions", "audit_log"]
