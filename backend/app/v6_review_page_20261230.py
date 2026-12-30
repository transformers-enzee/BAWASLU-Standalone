"""The private V6 review page: five case reviews instead of a 120-field spreadsheet.

:mod:`v6_review_20261230` builds the review bundle - one entry per case, 24 reviewable fields
per case, the original post text, the R03 definitions and the sampling provenance. This module
turns that bundle into the self-contained page a developer actually reads, and it changes only
presentation: no proposed value, no decision rule, no digest and no reference status is decided
here.

How the page is arranged, and why:

* **Five cases, not one long list.** Each case is its own section with the original post pinned
  beside its review items, so the reviewer reads a post and its assessment together.
* **Scrutiny first.** Within a case the fields are ordered *needs your judgment*, *check these*,
  then *reviewed and supported* (collapsed). The ordering comes from the bundle's own attention
  flags; the page never invents a severity.
* **One bulk action per case, with a hard limit on what it may touch.** "Confirm remaining
  reviewed fields" can never confirm a field flagged as needing the reviewer's judgment, an
  unresolved criterion, overall relevance over unresolved criteria or over a category no
  criterion supports, a violation-category proposal, a province read only from an election's
  location when the post's subject is outside the electoral mandate, or a proposal that cites
  textual evidence it does not carry. Each affected field
  still receives its own decision row, marked ``BULK_CONFIRM`` so the audit log shows how it was
  decided. The reviewer must open the panel, see the exact list of fields and their flags, and
  tick an acknowledgement before anything is written.
* **Progress everywhere.** A global bar counts all 120 fields, each case counts its own 24, and
  the overview shows how many cases are complete.
* **One export, still gated.** The consolidated decisions JSON is built exactly as before and is
  refused until every field of every case carries an explicit decision.

The page stays offline and self-contained: no network, no external asset, no application route.
"""
import html
import json
import re

from . import v6_criteria_20261230 as criteria

ATTENTION_HIGH = "HIGH"
ATTENTION_MEDIUM = "MEDIUM"

# Which fields the per-case bulk action may never confirm, whatever their flags say.
BULK_EXCLUDED_PATHS = ("r03_categories",)

GROUPS = (
    (ATTENTION_HIGH, "Needs your judgment",
     "The proposal itself says a developer must decide this."),
    (ATTENTION_MEDIUM, "Check these",
     "Lower-confidence, absence-based or otherwise thinner proposals."),
    (None, "Reviewed and supported",
     "No flag was raised. Confirming still records your own decision."),
)


def slug(path):
    return re.sub(r"[^a-z0-9]+", "-", path.lower())


def _highlight(text, excerpts):
    escaped = html.escape(text)
    for excerpt in excerpts:
        needle = html.escape(excerpt)
        if needle and needle in escaped:
            escaped = escaped.replace(needle, "<mark>" + needle + "</mark>", 1)
    return escaped


def bulk_confirmable(field, case):
    """Whether the case's bulk action may confirm this field, and the reason when it may not.

    The excluded set is exactly what must never be confirmed on the reviewer's behalf:

    * a field the bundle flagged as needing the reviewer's judgment (``HIGH``: unmatched
      identity, ambiguous geography, an allegation without its actor, a stated state that
      contradicts the corrected rule, a violation-category proposal, a relevance category no
      criterion supports, a province read only from an election's location for a post outside
      the electoral mandate, low confidence);
    * an unresolved criterion (``UNDETERMINED``) and overall relevance over unresolved criteria;
    * a violation-category proposal, which always needs its own decision;
    * a proposal that cites textual evidence but carries none.

    Everything else is a resolved, flagged-as-checkable proposal. It is listed individually in
    the case's panel, and the reviewer still has to acknowledge the list before it is recorded.
    """
    if field.get("attention") == ATTENTION_HIGH:
        reason = (field.get("attention_reasons") or ["flagged as needing your judgment"])[0]
        return False, reason
    if field.get("path") in BULK_EXCLUDED_PATHS:
        return False, "violation-category proposals always need an individual decision"
    if field.get("path").startswith("relevance.") and field.get("proposed") == criteria.UNDETERMINED:
        return False, "the criterion is unresolved (UNDETERMINED)"
    if field.get("path") == "relevance":
        unresolved = [item["path"].split(".", 1)[1] for item in case["fields"]
                      if item["path"].startswith("relevance.")
                      and item.get("proposed") == criteria.UNDETERMINED]
        if unresolved:
            return False, ("overall relevance depends on unresolved criteria: %s"
                           % ", ".join(unresolved))
    if field.get("basis") == criteria.TEXT and not field.get("evidence"):
        return False, "the proposal cites textual evidence but carries none"
    return True, ""


CSS = """
:root{--ink:#101828;--muted:#5c6b80;--line:#dfe5ec;--bg:#f4f6f9;--card:#fff;
--source:#0b6b4f;--registry:#1d4ed8;--proposed:#8a4b00;--warn:#8a1c1c;--amber:#8a5a00;
--ok:#0b6b4f}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
a{color:var(--registry)}
header.top{background:#101828;color:#fff;padding:18px 24px}
header.top h1{margin:0 0 4px;font-size:19px}
header.top p{margin:0;color:#c2cfe0;font-size:12.5px}
main{max-width:1360px;margin:0 auto;padding:20px 24px 60px}
.banner{border:1px solid #e3b7b7;background:#fdf3f3;color:var(--warn);border-radius:9px;
padding:11px 14px;margin-bottom:14px;font-size:12.5px}
.banner.info{border-color:#c9d4e2;background:#f2f6fb;color:#31425a}
.tag{display:inline-block;padding:1px 7px;border-radius:999px;font-weight:600;font-size:10.5px;
letter-spacing:.03em;text-transform:uppercase;vertical-align:1px}
.tag.source{background:#e4f4ee;color:var(--source)}
.tag.registry{background:#e7edfb;color:var(--registry)}
.tag.proposed{background:#fcefe1;color:var(--proposed)}
.tag.attn-high{background:#fbe9e9;color:var(--warn)}
.tag.attn-medium{background:#fdf3e0;color:var(--amber)}
.tag.ok{background:#e4f4ee;color:var(--ok)}
.tag.state-yes{background:#e4f4ee;color:var(--ok)}
.tag.state-no{background:#eceff4;color:#3c4a5d}
.tag.state-undetermined{background:#fdf3e0;color:var(--amber)}
.toolbar{position:sticky;top:0;z-index:20;background:#fff;border:1px solid var(--line);
border-radius:10px;padding:12px 14px;margin-bottom:16px;display:grid;gap:10px;
grid-template-columns:1fr auto;align-items:center;
box-shadow:0 2px 8px rgba(16,24,40,.07)}
.progress .pbar{height:9px;background:#e9edf3;border-radius:999px;overflow:hidden}
.progress .pbar span{display:block;height:100%;width:0;background:linear-gradient(90deg,#1d4ed8,#0b6b4f);
transition:width .18s ease}
.progress .ptext{font-size:12px;color:var(--muted);margin-top:5px}
.toolbar .actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:flex-end}
.storage-warning{margin-top:10px;padding:10px 12px;border:1px solid #f0b8b2;background:#fdeceb;
color:#8a1c13;border-radius:8px;font-size:12.5px;line-height:1.45}
button{font:600 13px/1 inherit;padding:9px 13px;border-radius:7px;border:1px solid #101828;
background:#101828;color:#fff;cursor:pointer}
button.secondary{background:#fff;color:#101828}
button:disabled{opacity:.45;cursor:not-allowed}
.gate{grid-column:1/-1;font-size:12.5px;color:var(--warn);display:none}
.gate.show{display:block}
.overview{background:var(--card);border:1px solid var(--line);border-radius:10px;
padding:16px 18px;margin-bottom:18px}
.overview h2{margin:0 0 10px;font-size:15px}
.cards{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(230px,1fr))}
.card{border:1px solid var(--line);border-radius:9px;padding:10px 12px;text-decoration:none;
color:inherit;display:block;background:#fcfdfe}
.card:hover{border-color:#b9c6d6;background:#fff}
.card .n{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.card strong{display:block;font-size:13.5px;margin:2px 0 6px}
.card .pbar{height:6px;background:#e9edf3;border-radius:999px;overflow:hidden}
.card .pbar span{display:block;height:100%;width:0;background:#1d4ed8}
.card .ptext{font-size:11.5px;color:var(--muted);margin-top:4px}
.card .chips{margin-top:6px;display:flex;gap:5px;flex-wrap:wrap}
table.tally{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:14px}
table.tally th,table.tally td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line)}
table.tally th{font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
table.tally td.num{font-variant-numeric:tabular-nums}
nav.cases{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 18px;font-size:12.5px}
nav.cases a{background:#fff;border:1px solid var(--line);border-radius:999px;padding:5px 11px;
text-decoration:none}
section.case{background:var(--card);border:1px solid var(--line);border-radius:12px;
padding:18px 20px 20px;margin-bottom:26px}
.case-head{display:flex;gap:16px;justify-content:space-between;align-items:flex-start;
flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:12px;margin-bottom:14px}
.case-head h2{margin:0 0 3px;font-size:17px}
.case-head .meta{color:var(--muted);font-size:11.5px}
.case-head .progress{min-width:220px}
.flag{border:1px solid #e3cda6;background:#fdf9f0;color:var(--amber);border-radius:8px;
padding:7px 10px;margin:0 0 8px;font-size:12px}
.case-body{display:grid;gap:20px;grid-template-columns:minmax(300px,0.85fr) minmax(360px,1.15fr)}
.col-source{position:relative}
.col-source .inner{position:sticky;top:96px}
.col-source h3,.col-review h3{font-size:13px;margin:0 0 6px;text-transform:uppercase;
letter-spacing:.04em;color:var(--muted)}
pre.source{white-space:pre-wrap;background:#fbfcfd;border:1px solid var(--line);border-radius:9px;
padding:13px;font:13.5px/1.65 ui-monospace,SFMono-Regular,Menlo,monospace;margin:0;
max-height:52vh;overflow:auto}
mark{background:#fff1a6;padding:0 2px;border-radius:2px}
details.prov{border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-top:10px;
background:#fbfcfd;font-size:12px}
details.prov summary{cursor:pointer;font-weight:600;color:var(--muted);font-size:11.5px;
text-transform:uppercase;letter-spacing:.04em}
details.prov ul{margin:7px 0 0;padding-left:17px}
.overall{border:1px solid var(--line);border-left:4px solid var(--registry);border-radius:9px;
padding:11px 13px;margin-bottom:14px;background:#f8fafd}
.overall .label{font-size:17px;font-weight:700;letter-spacing:.01em}
.overall .basis{font-size:12.5px;color:#31425a;margin-top:3px}
.overall .counts{font-size:11.5px;color:var(--muted);margin-top:5px}
.group{margin-bottom:14px}
.group>summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:8px;
font-size:12.5px;font-weight:700;padding:8px 10px;border-radius:8px;background:#f1f4f8;
border:1px solid var(--line)}
.group>summary::-webkit-details-marker{display:none}
.group>summary .hint{font-weight:400;color:var(--muted);font-size:11.5px}
.group.g-high>summary{background:#fdf0f0;border-color:#e8c4c4;color:var(--warn)}
.group.g-medium>summary{background:#fdf7ec;border-color:#e8d7b4;color:var(--amber)}
.group[open]>summary{margin-bottom:8px}
.field{border:1px solid var(--line);border-radius:9px;padding:11px 12px;margin-bottom:9px;
background:#fff}
.field.attn-high{border-left:4px solid var(--warn);background:#fffbfb}
.field.attn-medium{border-left:4px solid #d9a441;background:#fffdf7}
.field.decided-confirm{border-color:#b9d9cb}
.field.decided-correct{border-color:#b9c6d6}
.field.decided-unresolved{border-color:#e3cda6}
.field-head{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.field-head h4{margin:0;font-size:13.5px}
.field .value{font-size:13.5px;font-weight:600;margin:5px 0}
.field .why{font-size:12px;color:var(--amber);margin:3px 0}
.field .justification{font-size:12.5px;color:#344256;margin:3px 0}
.field .excerpt{font:12.5px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;background:#fbfcfd;
border-left:3px solid var(--line);padding:5px 9px;margin:5px 0;color:#344256}
.field .def{font-size:11.5px;color:var(--muted);margin:3px 0}
.field .note-line{font-size:11.5px;color:var(--warn)}
.field details.more{margin:5px 0}
.field details.more summary{cursor:pointer;font-size:11.5px;color:var(--registry)}
.controls{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:8px}
.controls label.seg{border:1px solid var(--line);border-radius:7px;padding:5px 10px;
cursor:pointer;font-size:12.5px;background:#fff}
.controls label.seg:hover{border-color:#b9c6d6}
.controls label.seg:has(input:checked){background:#101828;color:#fff;border-color:#101828}
.controls label.seg input{margin-right:5px;vertical-align:-1px}
.controls .clear{margin-left:auto;background:#fff;color:var(--muted);border-color:var(--line);
padding:5px 9px;font-weight:500;font-size:11.5px}
.decided-badge{font-size:11px;color:var(--muted);margin-left:auto}
.field textarea,.field input.note{width:100%;border:1px solid var(--line);border-radius:7px;
padding:6px 8px;font:12.5px/1.45 inherit;margin-top:6px}
.field textarea{min-height:52px}
.case-actions{margin-top:6px;border-top:1px solid var(--line);padding-top:12px}
.bulk-open{width:100%}
.bulk-body{border:1px solid #c9d4e2;background:#f7fafd;border-radius:9px;padding:12px;
margin-top:10px}
.bulk-body[hidden]{display:none}
.bulk-list{max-height:280px;overflow:auto;margin:8px 0;padding:0;list-style:none}
.bulk-list li{border-bottom:1px solid #e3e9f0;padding:5px 2px;font-size:12.5px}
.bulk-list label{display:flex;gap:8px;align-items:baseline;cursor:pointer}
.bulk-list .muted{color:var(--muted);font-size:11.5px}
.bulk-excluded{font-size:11.5px;color:var(--muted);margin:8px 0 0}
.bulk-excluded li{margin-bottom:3px}
.bulk-ack{display:flex;gap:8px;align-items:flex-start;font-size:12.5px;margin:10px 0 8px}
footer{color:var(--muted);font-size:11.5px;padding:6px 0 30px}
@media (max-width:1080px){
.case-body{grid-template-columns:1fr}
.col-source .inner{position:static}
pre.source{max-height:none}
.toolbar{grid-template-columns:1fr}
}
@media print{.toolbar,nav.cases,.controls,.bulk-body{display:none}body{background:#fff}
section.case{break-inside:avoid;border:none;padding:0}}
"""

SCRIPT = r"""
(function(){
 var body=document.body;
 var KEY='v6-review:'+body.dataset.bundle;
 var UNNAMED_REVIEWER='UNNAMED_REVIEWER';
 var EXPECTED=JSON.parse(document.getElementById('expected').textContent);
 var mem={};
 try{var saved=JSON.parse(localStorage.getItem(KEY)||'{}');for(var k in saved)mem[k]=saved[k];}catch(e){}
 // Some viewers (sandboxed frames, opaque origins) silently block storage. Say so loudly
 // instead of losing a session's decisions on the next reload.
 var STORAGE_OK=(function(){try{var probe='v6-review:probe';
  localStorage.setItem(probe,'1');localStorage.removeItem(probe);return true}catch(e){return false}})();
 if(!STORAGE_OK){var warning=document.getElementById('storage-warning');
  if(warning){warning.hidden=false;warning.innerHTML='<strong>This viewer cannot save your '+
   'decisions.</strong> Everything you decide stays in this tab and is lost when it reloads '+
   'or closes. Open this file in a normal browser tab, or use <em>Save progress</em> before '+
   'closing and <em>Load progress</em> to restore it.';}}
 function get(key){return mem[key]||{}}
 function put(key,patch){var v=get(key);for(var k in patch)v[k]=patch[k];mem[key]=v;
  try{localStorage.setItem(KEY,JSON.stringify(mem))}catch(e){}}
 var SYNC={};
 function counts(){
  var done=0,cases={};
  EXPECTED.forEach(function(key){
   var cid=key.split('|')[0];
   cases[cid]=cases[cid]||{total:0,done:0};
   cases[cid].total++;
   if(get(key).decision){done++;cases[cid].done++;}
  });
  return {done:done,total:EXPECTED.length,cases:cases};
 }
 function paint(){
  var c=counts();
  var el=document.getElementById('count');
  if(el)el.textContent=c.done+' of '+c.total+' fields decided';
  var bar=document.getElementById('bar');
  if(bar)bar.style.width=(c.total?100*c.done/c.total:0)+'%';
  var complete=0,ids=Object.keys(c.cases);
  ids.forEach(function(cid){
   var v=c.cases[cid];
   Array.prototype.forEach.call(document.querySelectorAll('[data-progress="'+cid+'"]'),function(node){
    var fill=node.querySelector('.pbar span');
    if(fill)fill.style.width=(v.total?100*v.done/v.total:0)+'%';
    var text=node.querySelector('.ptext');
    if(text)text.textContent=v.done+' of '+v.total+' fields decided';
   });
   if(v.done===v.total)complete++;
  });
  var cd=document.getElementById('cases-done');
  if(cd)cd.textContent=complete+' of '+ids.length+' cases complete';
  Array.prototype.forEach.call(document.querySelectorAll('.bulk'),function(panel){
   if(typeof panel.__refresh==='function')panel.__refresh();
  });
 }
 Array.prototype.forEach.call(document.querySelectorAll('.field'),function(f){
  var cid=f.dataset.case,path=f.dataset.path,key=cid+'|'+path;
  var boxes=f.querySelectorAll('input[type=radio]');
  function sync(){
   var v=get(key);
   Array.prototype.forEach.call(boxes,function(r){r.checked=(v.decision===r.value)});
   var t=f.querySelector('textarea');
   if(t)t.value=v.corrected_value||'';
   var n=f.querySelector('input.note');
   if(n)n.value=v.note||'';
   var box=f.querySelector('.correct-box');
   if(box)box.hidden=!(v.decision==='CORRECT'||v.decision==='UNRESOLVED');
   f.classList.remove('decided-confirm','decided-correct','decided-unresolved');
   if(v.decision)f.classList.add('decided-'+v.decision.toLowerCase());
   var badge=f.querySelector('.decided-badge');
   if(badge)badge.textContent=v.decision?('decided: '+v.decision):'not decided yet';
  }
  SYNC[key]=sync;
  Array.prototype.forEach.call(boxes,function(r){
   r.addEventListener('change',function(){
    put(key,{decision:r.value,source:'INDIVIDUAL'});
    if(r.value==='CONFIRM')put(key,{corrected_value:''});
    sync();paint();
   });
  });
  var t=f.querySelector('textarea');
  if(t)t.addEventListener('input',function(){put(key,{corrected_value:t.value})});
  var n=f.querySelector('input.note');
  if(n)n.addEventListener('input',function(){put(key,{note:n.value})});
  var clear=f.querySelector('.clear');
  if(clear)clear.addEventListener('click',function(){
   var v=get(key);delete v.decision;delete v.corrected_value;delete v.source;
   mem[key]=v;try{localStorage.setItem(KEY,JSON.stringify(mem))}catch(e){}
   sync();paint();
  });
  sync();
 });
 Array.prototype.forEach.call(document.querySelectorAll('.bulk'),function(panel){
  var cid=panel.dataset.case;
  var open=panel.querySelector('.bulk-open');
  var bodyEl=panel.querySelector('.bulk-body');
  var list=panel.querySelector('.bulk-list');
  var excludedEl=panel.querySelector('.bulk-excluded');
  var ack=panel.querySelector('.bulk-ack input');
  var record=panel.querySelector('.bulk-record');
  function all(){return document.querySelectorAll('.field[data-case="'+cid+'"]')}
  function pending(kind){
   return Array.prototype.filter.call(all(),function(f){
    return f.dataset.eligible===kind && !get(cid+'|'+f.dataset.path).decision;
   });
  }
  function refresh(){
   var left=pending('1');
   open.textContent=left.length?('Confirm '+left.length+' remaining reviewed fields'):
     'All supported fields in this case are decided';
   open.disabled=left.length===0;
   if(bodyEl.hidden)return;
   list.innerHTML='';
   left.forEach(function(f){
    var li=document.createElement('li');
    var label=document.createElement('label');
    var cb=document.createElement('input');
    cb.type='checkbox';cb.checked=true;cb.value=f.dataset.path;
    var strong=document.createElement('strong');
    strong.textContent=f.dataset.label||f.dataset.path;
    var muted=document.createElement('span');
    muted.className='muted';
    var value=f.querySelector('.value');
    var why=f.querySelector('.why');
    muted.textContent=(value?value.textContent:'')+
     (why?' · '+why.textContent.replace(/^▲\s*/,''):'');
    label.appendChild(cb);label.appendChild(strong);label.appendChild(muted);
    li.appendChild(label);list.appendChild(li);
   });
   var out=pending('0');
   excludedEl.innerHTML='';
   if(out.length){
    var head=document.createElement('div');
    head.textContent='Not included — these need your own decision:';
    excludedEl.appendChild(head);
    var ul=document.createElement('ul');
    out.forEach(function(f){
     var li=document.createElement('li');
     li.textContent=(f.dataset.label||f.dataset.path)+' — '+(f.dataset.reason||'needs an individual decision');
     ul.appendChild(li);
    });
    excludedEl.appendChild(ul);
   }
   ack.checked=false;record.disabled=true;
   record.textContent='Record '+left.length+' confirmations';
  }
  panel.__refresh=refresh;
  open.addEventListener('click',function(){
   bodyEl.hidden=!bodyEl.hidden;
   if(!bodyEl.hidden)refresh();
  });
  ack.addEventListener('change',function(){record.disabled=!ack.checked});
  record.addEventListener('click',function(){
   if(!ack.checked)return;
   var n=0;
   Array.prototype.forEach.call(list.querySelectorAll('input[type=checkbox]'),function(cb){
    if(!cb.checked)return;
    var key=cid+'|'+cb.value;
    put(key,{decision:'CONFIRM',corrected_value:'',source:'BULK_CONFIRM'});
    if(SYNC[key])SYNC[key]();
    n++;
   });
   bodyEl.hidden=true;
   paint();
   var note=panel.querySelector('.bulk-done');
   if(note){note.hidden=false;note.textContent=n+' field(s) confirmed individually just now; '+
    'each is recorded as its own decision.';}
  });
 });
 function progressPayload(){
  var rows=[];
  EXPECTED.forEach(function(key){
   var d=get(key);
   if(!d.decision)return;
   var parts=key.split('|');
   rows.push({case_public_id:parts[0],field:parts[1],decision:d.decision,
    corrected_value:d.corrected_value||'',note:d.note||'',source:d.source||'INDIVIDUAL'});
  });
  return {kind:'V6_REVIEW_PROGRESS',review_bundle_sha256:body.dataset.bundle,
   package_sha256:body.dataset.package,
   saved_at:new Date().toISOString().replace(/\.\d+Z$/,'Z'),
   decided:rows.length,expected:EXPECTED.length,decisions:rows};
 }
 document.getElementById('save-progress').addEventListener('click',function(){
  var gate=document.getElementById('gate');
  var payload=progressPayload();
  if(!payload.decided){
   gate.classList.add('show');
   gate.textContent='Nothing to save yet: no field carries a decision.';
   return;
  }
  var blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});
  var a=document.createElement('a');a.href=URL.createObjectURL(blob);
  a.download='v6-review-progress.json';document.body.appendChild(a);a.click();
  a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},2000);
  gate.classList.remove('show');
  gate.classList.add('show');
  gate.textContent='Saved '+payload.decided+' of '+payload.expected+' decided field(s) to '+
   'v6-review-progress.json. The consolidated export stays gated until all '+
   payload.expected+' are decided.';
 });
 document.getElementById('load-progress').addEventListener('click',function(){
  document.getElementById('progress-file').click();
 });
 document.getElementById('progress-file').addEventListener('change',function(){
  var input=this,file=input.files&&input.files[0];
  if(!file)return;
  var gate=document.getElementById('gate');
  var reader=new FileReader();
  reader.onload=function(){
   var data;
   try{data=JSON.parse(reader.result)}catch(e){
    gate.classList.add('show');gate.textContent='That file is not readable JSON.';return;
   }
   if(data.review_bundle_sha256&&data.review_bundle_sha256!==body.dataset.bundle){
    gate.classList.add('show');
    gate.textContent='That progress file belongs to review bundle '+
     data.review_bundle_sha256.slice(0,16)+'; this page is '+body.dataset.bundle.slice(0,16)+
     '. Decisions were not loaded.';
    return;
   }
   var applied=0;
   (data.decisions||[]).forEach(function(row){
    var key=row.case_public_id+'|'+row.field;
    if(EXPECTED.indexOf(key)<0)return;
    put(key,{decision:row.decision,corrected_value:row.corrected_value||'',
     note:row.note||'',source:row.source||'INDIVIDUAL'});
    applied++;
   });
   Object.keys(SYNC).forEach(function(key){SYNC[key]()});
   paint();
   var c=counts();
   gate.classList.add('show');
   gate.textContent='Loaded '+applied+' decision(s) from '+file.name+'; '+c.done+' of '+c.total+
    ' fields are now decided.';
  };
  reader.readAsText(file);
  input.value='';
 });
 document.getElementById('export').addEventListener('click',function(){
  var gate=document.getElementById('gate');
  var c=counts();
  var missing=[],perCase={};
  EXPECTED.forEach(function(key){
   if(!get(key).decision){
    var cid=key.split('|')[0];
    perCase[cid]=(perCase[cid]||0)+1;
    missing.push(key);
   }
  });
  if(missing.length){
   gate.classList.add('show');
   gate.textContent='Export refused: '+missing.length+' of '+c.total+' fields still need a '+
    'decision ('+Object.keys(perCase).map(function(k){return perCase[k]+' in '+k}).join(', ')+
    '). All five cases must be complete before one consolidated decision file is exported.';
   return;
  }
  gate.classList.remove('show');
  var rows=EXPECTED.map(function(key){
   var d=get(key),parts=key.split('|');
   return {case_public_id:parts[0],field:parts[1],decision:d.decision,
    corrected_value:d.corrected_value||'',note:d.note||'',
    source:d.source||'INDIVIDUAL'};
  });
  var payload={
   package_identity:{dataset_id:body.dataset.dataset,calibration_version:body.dataset.calibration,
    review_version:body.dataset.review,package_sha256:body.dataset.package,
    review_bundle_sha256:body.dataset.bundle},
   reference_versions:{registry_version:body.dataset.registry,
    criteria_version:body.dataset.criteria,calibration_version:body.dataset.calibration},
   provenance:{reviewer:UNNAMED_REVIEWER,
    exported_at:new Date().toISOString().replace(/\.\d+Z$/,'Z'),
    exported_from:'PRIVATE_REVIEW_PAGE',package_status:body.dataset.status,
    reference_status:body.dataset.reference},
   completeness:{expected_fields:EXPECTED.length,decided_fields:rows.length,
    cases_expected:Object.keys(c.cases).length,cases_decided:Object.keys(c.cases).length,
    complete:true},
   decisions:rows};
  var blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});
  var a=document.createElement('a');a.href=URL.createObjectURL(blob);
  a.download='v6-calibration-decisions.json';document.body.appendChild(a);a.click();
  a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},2000);
 });
 if(!STORAGE_OK){
  window.addEventListener('beforeunload',function(e){
   if(counts().done){e.preventDefault();e.returnValue='';}
  });
 }
 paint();
})();
"""


def _state_tag(field):
    state = field.get("summary")
    if field["path"].startswith("relevance.") and state in criteria.STATES:
        return '<span class="tag state-%s">%s</span>' % (state.lower(), html.escape(state))
    return ""


def _field_html(field, case, index):
    eligible, reason = bulk_confirmable(field, case)
    public_id = case["public_id"]
    tags = ['<span class="tag proposed">proposed AI</span>']
    if field.get("registry_definition") or field.get("registry_records"):
        tags.append('<span class="tag registry">registry</span>')
    if field.get("evidence"):
        tags.append('<span class="tag source">source excerpt</span>')
    if field.get("attention") == ATTENTION_HIGH:
        tags.append('<span class="tag attn-high">needs your judgment</span>')
    elif field.get("attention") == ATTENTION_MEDIUM:
        tags.append('<span class="tag attn-medium">check this</span>')
    elif eligible:
        tags.append('<span class="tag ok">supported</span>')
    state = _state_tag(field)
    if state:
        tags.append(state)

    classes = "field" + (" attn-%s" % field["attention"].lower() if field.get("attention") else "")
    anchor = "f-%d-%s" % (index, slug(field["path"]))
    parts = ['<article class="%s" id="%s" data-path="%s" data-case="%s" data-label="%s" '
             'data-attention="%s" data-eligible="%s" data-reason="%s">' % (
                 classes, anchor, html.escape(field["path"]), html.escape(public_id),
                 html.escape(field["label"]), html.escape(field.get("attention") or ""),
                 "1" if eligible else "0", html.escape(reason)),
             '<div class="field-head"><h4>%s</h4>%s<span class="decided-badge">not decided yet</span>'
             '</div>' % (html.escape(field["label"]), " ".join(tags)),
             '<div class="value">%s</div>' % html.escape(field["summary"] or "")]
    for why in field.get("attention_reasons") or []:
        parts.append('<div class="why">▲ %s</div>' % html.escape(why))
    if field.get("justification"):
        parts.append('<div class="justification"><strong>Basis (%s):</strong> %s</div>' % (
            html.escape(str(field.get("basis") or "PROPOSED")), html.escape(field["justification"])))
    if field.get("note"):
        parts.append('<div class="note-line">%s</div>' % html.escape(str(field["note"])))
    for excerpt in field.get("evidence") or []:
        parts.append('<div class="excerpt">%s</div>' % html.escape(excerpt))
    detail = []
    if field.get("registry_definition"):
        detail.append('<div class="def"><strong>Registry definition:</strong> %s</div>'
                      % html.escape(field["registry_definition"]))
    for record in field.get("registry_records") or []:
        detail.append('<div class="def"><strong>%s %s</strong> (registry status %s): %s '
                      '<em>Excluded when:</em> %s</div>' % (
                          html.escape(str(record.get("code"))),
                          html.escape(str(record.get("label") or "")),
                          html.escape(str(record.get("status") or "")),
                          html.escape(str(record.get("definition") or "")),
                          html.escape(str(record.get("exclusion") or ""))))
    for line in field.get("corroboration") or []:
        detail.append('<div class="def">corroboration: %s</div>' % html.escape(line))
    if field.get("confidence"):
        detail.append('<div class="def">proposal confidence: %s</div>'
                      % html.escape(str(field["confidence"])))
    if detail:
        parts.append('<details class="more"><summary>Registry definition and confidence</summary>'
                     '%s</details>' % "".join(detail))
    name = "%s-%s" % (public_id, field["path"])
    parts.append('<div class="controls">'
                 '<label class="seg"><input type="radio" name="%s" value="CONFIRM">Confirm</label>'
                 '<label class="seg"><input type="radio" name="%s" value="CORRECT">Correct</label>'
                 '<label class="seg"><input type="radio" name="%s" value="UNRESOLVED">Unresolved</label>'
                 '<button class="clear" type="button">Clear</button></div>'
                 % (html.escape(name), html.escape(name), html.escape(name)))
    parts.append('<div class="correct-box" hidden><textarea placeholder="Corrected value '
                 '(for a criterion: YES, NO or UNDETERMINED)"></textarea></div>')
    parts.append('<input class="note" type="text" placeholder="Reviewer note (required for '
                 'Correct and Unresolved)">')
    parts.append('</article>')
    return "\n".join(parts)


def _provenance_html(provenance):
    rows = provenance.get("checks") or []
    items = "".join('<li>%s <strong>%s</strong> — %s</li>' % (
        "✓" if row.get("passed") else "✗", html.escape(row.get("check", "")),
        html.escape(row.get("detail", ""))) for row in rows)
    return ('<details class="prov"><summary>Sampling provenance (%s)</summary>'
            '<div class="def">%s</div><ul>%s</ul></details>'
            % (html.escape(str(provenance.get("status", ""))),
               html.escape(provenance.get("disclosure", "")), items))


def _overall_html(case):
    derived = case.get("overall_relevance") or {}
    counts = derived.get("counts") or {}
    return ('<div class="overall"><h3>Overall relevance (derived from the twelve criteria)</h3>'
            '<div class="label">%s</div><div class="basis">%s</div>'
            '<div class="counts">%d YES · %d NO · %d UNDETERMINED · of %d · publication '
            'authorized: no</div></div>' % (
                html.escape(str(derived.get("label"))), html.escape(str(derived.get("basis"))),
                counts.get("yes", 0), counts.get("no", 0), counts.get("undetermined", 0),
                counts.get("total", 12)))


def _case_html(bundle, case, index):
    counts = case["criteria_counts"]
    attention = [field for field in case["fields"] if field.get("attention") == ATTENTION_HIGH]
    medium = [field for field in case["fields"] if field.get("attention") == ATTENTION_MEDIUM]
    out = ['<section class="case" id="case-%d" data-case="%s">' % (index, html.escape(case["public_id"])),
           '<div class="case-head"><div>',
           '<h2>Case %d — %s</h2>' % (index, html.escape(case["case_class"])),
           '<div class="meta">public id %s · platform %s · published %s · language %s · '
           '%d of 12 criteria supported · %d field(s) needing judgment</div>' % (
               html.escape(case["public_id"]), html.escape(str(case["platform"])),
               html.escape(str(case["published_at"])), html.escape(str(case["language"])),
               counts["supported"], len(attention)),
           '</div>',
           '<div class="progress" data-progress="%s"><div class="pbar"><span></span></div>'
           '<div class="ptext">0 of %d fields decided</div></div></div>' % (
               html.escape(case["public_id"]), len(case["fields"]))]
    for flag in case["flags"]:
        out.append('<div class="flag"><strong>%s</strong> — %s</div>' % (
            html.escape(flag["flag"]), html.escape(flag["detail"])))

    out.append('<div class="case-body"><div class="col-source"><div class="inner">')
    out.append('<h3>Original source post <span class="tag source">direct evidence</span></h3>')
    out.append('<pre class="source">%s</pre>' % _highlight(case["text"], case["excerpts"]))
    out.append('<div class="def" style="font-size:11.5px;color:#5c6b80;margin-top:6px">'
               'Verbatim text from restricted storage. Highlighted spans are the excerpts this '
               'review reads, including every criterion span.</div>')
    if case.get("sampling_provenance"):
        out.append(_provenance_html(case["sampling_provenance"]))
    out.append('</div></div><div class="col-review">')
    out.append(_overall_html(case))
    for level, title, hint in GROUPS:
        members = [field for field in case["fields"]
                   if (field.get("attention") or None) == level]
        if not members:
            continue
        css = {ATTENTION_HIGH: "g-high", ATTENTION_MEDIUM: "g-medium"}.get(level, "g-none")
        opened = " open" if level else ""
        out.append('<details class="group %s"%s><summary>%s <span class="n">(%d)</span> '
                   '<span class="hint">%s</span></summary>' % (
                       css, opened, html.escape(title), len(members), html.escape(hint)))
        for field in members:
            out.append(_field_html(field, case, index))
        out.append('</details>')

    excluded = sum(1 for field in case["fields"]
                   if not bulk_confirmable(field, case)[0])
    out.append('<div class="case-actions bulk" data-case="%s">' % html.escape(case["public_id"]))
    out.append('<button class="bulk-open" type="button">Confirm remaining reviewed fields</button>')
    out.append('<div class="bulk-body" hidden>')
    out.append('<div class="def">This action never covers a field flagged as needing your '
               'judgment, an unresolved criterion, overall relevance over unresolved criteria, a '
               'violation-category proposal, or a proposal citing evidence it does not carry. '
               'Every ticked field is recorded as its own decision, marked '
               '<strong>BULK_CONFIRM</strong> in the audit log. Untick anything you have not '
               'read.</div>')
    out.append('<ul class="bulk-list"></ul><div class="bulk-excluded"></div>')
    out.append('<label class="bulk-ack"><input type="checkbox"> '
               '<span>I have reviewed these fields and confirm each one individually.</span></label>')
    out.append('<button class="bulk-record" type="button" disabled>Record confirmations</button>')
    out.append('<div class="bulk-done" hidden style="font-size:12px;color:#0b6b4f;margin-top:8px">'
               '</div>')
    out.append('</div></div>')
    out.append('</div></section>')
    return "\n".join(out)


def _summary_html(bundle):
    tallies = bundle["criteria_summary"]
    cards = []
    for index, case in enumerate(bundle["cases"], 1):
        tally = case["criteria_counts"]
        high = sum(1 for field in case["fields"] if field.get("attention") == ATTENTION_HIGH)
        medium = sum(1 for field in case["fields"] if field.get("attention") == ATTENTION_MEDIUM)
        cards.append(
            '<a class="card" href="#case-%d"><span class="n">Case %d</span>'
            '<strong>%s</strong>'
            '<div class="progress" data-progress="%s"><div class="pbar"><span></span></div>'
            '<div class="ptext">0 of %d fields decided</div></div>'
            '<div class="chips"><span class="tag attn-high">%d need judgment</span>'
            '<span class="tag attn-medium">%d to check</span>'
            '<span class="tag ok">%d of 12 criteria supported</span></div></a>' % (
                index, index, html.escape(case["case_class"]), html.escape(case["public_id"]),
                len(case["fields"]), high, medium, tally["supported"]))
    rows = []
    for index, case in enumerate(bundle["cases"], 1):
        tally = case["criteria_counts"]
        rows.append('<tr><td><a href="#case-%d">%d · %s</a></td><td class="num">%d</td>'
                    '<td class="num">%d</td><td class="num">%d</td><td class="num">%d</td>'
                    '<td class="num">%d</td></tr>' % (
                        index, index, html.escape(case["case_class"]),
                        tally["affirmative"], tally["verified_absence"],
                        tally["undetermined"], tally["supported"], len(case["flags"])))
    return ('<div class="overview"><h2>Five cases, 120 fields</h2>'
            '<p style="font-size:13px;margin:0 0 12px"><strong>%d of %d</strong> criteria have a '
            'supported proposed state (<strong>%d</strong> affirmative spans, <strong>%d</strong> '
            'verified absences); <strong>%d</strong> remain explicitly unresolved and need '
            'developer judgment.</p><div class="cards">%s</div>'
            '<table class="tally"><thead><tr><th>Case</th><th>YES</th><th>NO (absence)</th>'
            '<th>Undetermined</th><th>Supported</th><th>Case flags</th></tr></thead>'
            '<tbody>%s</tbody></table></div>' % (
                tallies["supported"], tallies["total"], tallies["affirmative"],
                tallies["verified_absence"], tallies["undetermined"], "".join(cards),
                "".join(rows)))


def render_html(bundle, bundle_sha256):
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<meta name="robots" content="noindex,nofollow">',
           '<title>V6 calibration — private developer review</title>',
           '<style>%s</style></head>' % CSS,
           '<body data-review="%s" data-package="%s" data-bundle="%s" data-dataset="%s" '
           'data-calibration="%s" data-criteria="%s" data-registry="%s" data-status="%s" '
           'data-reference="%s">' % (
               html.escape(bundle["review_version"]), html.escape(bundle["package_sha256"]),
               html.escape(bundle_sha256), html.escape(bundle["dataset_id"]),
               html.escape(bundle["calibration_version"]), html.escape(bundle["criteria_version"]),
               html.escape(bundle["registry"]["version"]), html.escape(bundle["package_status"]),
               html.escape(bundle["reference_status"])),
           '<header class="top"><h1>V6 calibration — private developer review</h1>',
           '<p>%s · %s · revision %s · package %s · bundle %s</p></header>' % (
               html.escape(bundle["calibration_version"]), html.escape(bundle["dataset_id"]),
               html.escape(str(bundle.get("revision"))),
               html.escape(bundle["package_sha256"][:16]), html.escape(bundle_sha256[:16])),
           '<main>',
           '<div class="banner"><strong>Every proposed value below is an AI-assisted proposal, '
           'not a reference.</strong> Nothing is confirmed by opening this page. Confirming a '
           'field records your decision only; the package stays %s until you approve a freeze '
           'in a separate, explicit step. Decisions are exported once, for all five cases '
           'together, and are recorded as RECORDED_ONLY_NOT_CONFIRMED.</div>' % html.escape(bundle["package_status"])]
    if bundle.get("supersedes"):
        previous = bundle["supersedes"]
        digest = previous.get("companion_sha256") or (
            "%s (prefix only)" % previous.get("companion_sha256_prefix", "not preserved"))
        out.append('<div class="banner info">This review version <strong>supersedes %s</strong> '
                   '(companion digest %s). Decisions exported from the superseded page are '
                   'refused.</div>' % (
                       html.escape(str(previous.get("review_version", "")) + (
                           " revision %s" % previous["revision"]
                           if previous.get("revision") else "")),
                       html.escape(str(digest)[:24])))
    out.append('<div class="toolbar">'
               '<div class="progress"><div class="pbar"><span id="bar"></span></div>'
               '<div class="ptext"><span id="count">0 of 0 fields decided</span> · '
               '<span id="cases-done">0 of 5 cases complete</span></div></div>'
               '<div class="actions"><button id="export">Export all five reviews</button>'
               '<button class="secondary" id="save-progress" type="button">Save progress</button>'
               '<button class="secondary" id="load-progress" type="button">Load progress</button>'
               '<input type="file" id="progress-file" accept="application/json" hidden>'
               '<button class="secondary" type="button" onclick="window.print()">Print</button>'
               '</div><div class="storage-warning" id="storage-warning" hidden></div>'
               '<div class="gate" id="gate"></div></div>')
    out.append(_summary_html(bundle))
    out.append('<nav class="cases"><strong>Jump to:</strong> ')
    for index, case in enumerate(bundle["cases"], 1):
        out.append('<a href="#case-%d">%d · %s</a>' % (
            index, index, html.escape(case["case_class"])))
    out.append('</nav>')
    for index, case in enumerate(bundle["cases"], 1):
        out.append(_case_html(bundle, case, index))
    expected = ["%s|%s" % (case["public_id"], field["path"])
                for case in bundle["cases"] for field in case["fields"]]
    out.append('<footer>Generated from the restricted private store. Post text, public ids and '
               'proposed references stay out of the repository and out of every application route. '
               'Registry definitions are %s. Criteria proposals are %s. Bulk confirmations never '
               'cover fields flagged for judgment, unresolved criteria, violation-category '
               'proposals or proposals citing evidence they do not carry.</footer>' % (
                   html.escape(bundle["registry"]["status"]),
                   html.escape(bundle["criteria_version"])))
    out.append('</main><script type="application/json" id="expected">%s</script>'
               % json.dumps(expected))
    out.append('<script>%s</script></body></html>' % SCRIPT)
    return "\n".join(out)


__all__ = ["CSS", "SCRIPT", "GROUPS", "BULK_EXCLUDED_PATHS", "slug", "bulk_confirmable",
           "render_html"]
