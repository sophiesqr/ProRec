"""Cloud-only guided investigation experience. Existing workbench remains available."""
import json

PAGE=r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ProRec | Guided investigation</title><style>
:root{color-scheme:light;--navy:#20334c;--teal:#205d62;--ink:#243341;--muted:#627083;--line:#dce5eb;--bg:#f5f7f9}
*{box-sizing:border-box}body{margin:0;background:var(--bg);font:16px/1.55 system-ui,sans-serif;color:var(--ink)}
header{background:var(--navy);color:white;padding:18px max(20px,calc((100% - 980px)/2));display:flex;justify-content:space-between;align-items:center;gap:18px}
header strong{font:700 28px Georgia,serif}header a{color:white;font-size:13px;text-decoration:underline}main{max-width:980px;margin:0 auto;padding:28px 20px 60px}
h1,h2,h3{color:var(--navy);line-height:1.25}h1{font:700 clamp(31px,5vw,43px)/1.13 Georgia,serif;margin:0 0 12px}h2{font-size:24px;margin:0 0 10px}h3{font-size:17px}
p{margin:8px 0 14px}.muted{color:var(--muted)}.eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:.12em;color:var(--teal);font-weight:750}
.card{background:white;border:1px solid var(--line);border-radius:12px;padding:24px;margin:18px 0;box-shadow:0 3px 12px #20334c08}.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:20px 0}.step{border-top:4px solid var(--line);padding-top:9px;color:var(--muted);font-size:14px}.step.current{border-color:var(--teal);color:var(--teal);font-weight:700}.step.done{border-color:#83b7b1;color:var(--navy)}
.choice{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}.files{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.file-box{border:1px solid var(--line);border-radius:9px;padding:14px;background:#fbfcfd}.file-box strong{display:block;color:var(--navy)}input[type=file]{max-width:100%;margin:12px 0}input[type=password],select{border:1px solid #bcc9d4;border-radius:6px;padding:10px;font:inherit;width:min(390px,100%)}label{display:block;margin:12px 0}button{border:0;background:var(--navy);color:white;border-radius:7px;padding:11px 16px;font:600 15px system-ui;cursor:pointer}button.secondary{background:#e9eef3;color:var(--navy)}button:disabled{opacity:.45;cursor:not-allowed}button:hover:not(:disabled){filter:brightness(1.12)}
.notice{background:#edf6f6;border-left:4px solid var(--teal);padding:13px;border-radius:5px}.error{color:#9b332b;border-left:3px solid #9b332b;padding-left:8px;white-space:pre-wrap}
progress{width:100%;accent-color:var(--teal)}table{border-collapse:collapse;width:100%;font-size:14px}td,th{border:1px solid var(--line);padding:9px;vertical-align:top;text-align:left;overflow-wrap:anywhere}th{background:var(--navy);color:white}tr:nth-child(even){background:#f7fafb}.table-scroll{overflow-x:auto;margin-bottom:16px}details{margin:16px 0}summary{cursor:pointer;font-weight:650;color:var(--navy)}
.gap-group{border-left:4px solid #9b332b;padding:4px 14px;margin:14px 0;background:#fff8f4}.gap-group.partial,.gap-group.partial_answer,.gap-group.incomplete{border-color:#a56b19;background:#fffaf0}.gap-group.review{border-color:var(--muted);background:#f5f7f9}.gap-group h4{margin:6px 0;color:var(--navy)}.relationship{display:grid;grid-template-columns:minmax(110px,1fr) 3fr;gap:16px;align-items:center;margin:12px 0}.relationship .identifier{border:2px solid var(--teal);color:var(--teal);background:#e6f2f0;border-radius:8px;padding:12px;text-align:center;font-weight:700}.record-node{border-left:3px solid var(--teal);padding:8px 12px;background:#f2f6f8;margin:6px 0;overflow-wrap:anywhere}.chronology{border-left:3px solid var(--teal);margin-left:9px;padding-left:18px}.event{position:relative;padding:5px 0 16px}.event:before{content:"";position:absolute;left:-25px;top:12px;background:var(--teal);width:11px;height:11px;border:2px solid white;border-radius:50%}.event strong{color:var(--teal)}.event p{margin:4px 0}.event small{display:block;color:var(--muted)}.demo-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:9px;margin:14px 0}.demo-stats div{background:#edf6f6;border:1px solid #d1e2e1;padding:12px;border-radius:8px;font-size:13px}.demo-stats strong{display:block;color:var(--teal);font-size:23px}.action-link{display:inline-block;background:var(--navy);color:white;text-decoration:none;border-radius:7px;padding:11px 16px;font:600 14px system-ui}.secondary-link{background:#e9eef3;color:var(--navy)}.demo-nav a{color:var(--teal);font-weight:650}.insight-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:16px 0}.insight{background:#fff;border:1px solid var(--line);border-top:4px solid var(--teal);padding:14px;border-radius:9px}.insight.warning{border-top-color:#a56b19}.insight h3{margin:0 0 7px}.metric-step{display:flex;justify-content:space-between;align-items:baseline;gap:8px;padding:7px 0;border-bottom:1px solid var(--line);font-size:14px}.metric-step strong{font-variant-numeric:tabular-nums;color:var(--navy)}.metric-step.warning strong{color:#a05a14}.metric-step.offset strong{color:var(--teal)}.insight .source-link{font-size:12px!important}.insight p{font-size:14px}.insight strong{color:var(--navy)}.demo-stats small{display:block}.status-label{font-weight:750;color:#805418;background:#fff5d9}.status-label.not-produced{color:#9b332b;background:#fce9e5}.status-label.reference-only{color:#465b70;background:#edf1f5}.original-record{white-space:pre-wrap;overflow-wrap:anywhere;background:#f8fafb;padding:12px;font:13px/1.5 monospace}.gap-meter{display:grid;grid-template-columns:1fr minmax(120px,1fr);gap:6px;align-items:center;font-size:13px;margin:6px 0}.gap-meter .bar{background:#f0d6d2;border:1px solid #9b332b;border-radius:5px;height:21px;min-width:22px;color:#7d2b25;text-align:center;font-weight:bold}.gap-meter.partial .bar,.gap-meter.incomplete .bar,.gap-meter.partial_answer .bar{background:#fce9bf;border-color:#a56b19;color:#805418}.gap-meter.review .bar{background:#e8eef2;border-color:#627083;color:#536479}[hidden]{display:none!important}.small{font-size:13px}.pill{display:inline-block;padding:4px 10px;background:#e5f1f0;color:var(--teal);border-radius:20px;font-size:13px;font-weight:600}
@media(max-width:720px){.files{grid-template-columns:1fr}.card{padding:16px}.steps{gap:5px}.step{font-size:12px}header{padding:14px 16px}td,th{min-width:100px}}
</style></head><body>
<header><strong>ProRec</strong><a href="/">Advanced workbench</a></header><main>
<p class="eyebrow">Public records intelligence • Guided preview</p>
<h1>Investigate your records.</h1><p class="muted">Compare what was requested with what was produced. Discover gaps, relationships, discrepancies and source-cited follow-up questions.</p>
<div class="choice"><button id="demo-open" class="secondary">Explore a fictional example</button><button id="resume-load" class="secondary">Resume a previous investigation</button></div>
<div id="resume" class="card" hidden><h3>Investigations in this browser session</h3><label>Choose a run <select id="resume-jobs"></select></label><button id="resume-use">Continue</button><p id="resume-status" role="status"></p></div>
<div id="demo" class="card" hidden><span class="pill">Illustrative fictional case • no AI call</span><h2>Alder Bay waterfront maintenance investigation</h2>
<p>Follow two records requests through original and supplemental productions. Compare a signed price increase to vendor invoices, trace payments and a reversal, and distinguish late recorded approval from earlier authorization. Inspect the exact source behind every cited finding.</p>
<div class="demo-stats" id="demo-metrics"></div><section id="demo-insights" aria-label="Key investigative findings"></section>
<p class="notice">Curated example analysis, not output from a new AI call. A discrepancy or missing record in the supplied set does not prove wrongdoing.</p>
<div class="choice"><a class="action-link" href="/demo/export/docx" download="ProRec_Illustrative_Investigation.docx">Download sample Word report</a><a class="action-link secondary-link" href="/demo/export/pdf" download="ProRec_Illustrative_Investigation.pdf">Download sample PDF</a><a class="action-link secondary-link" href="/demo/export/xlsx" download="ProRec_Illustrative_Investigation.xlsx">Download evidence workbook</a><a class="action-link secondary-link" href="/demo/export/html" download="ProRec_Illustrative_Verification.html">Save clickable report</a><button id="demo-close" class="secondary">Close example</button></div>
<nav class="choice demo-nav"><a href="#demo-report">Narrative and tables</a><a href="#demo-gaps">Production gaps</a><a href="#demo-details">Timelines and relationships</a><a href="#demo-sources">Original records</a></nav>
<article id="demo-report"></article><section id="demo-gaps"></section><div id="demo-details"></div><section id="demo-sources"></section></div>
<div class="steps"><div id="step1" class="step current">1 · Upload records</div><div id="step2" class="step">2 · Review and analyze</div><div id="step3" class="step">3 · Read your report</div></div>
<section id="upload-card" class="card"><h2 id="upload-heading">1. Add your records</h2><p id="supplement-note" class="notice" hidden></p><p>Put the documents into the appropriate group once. We use these choices throughout the investigation.</p>
<details id="continuation-input"><summary>Continue a saved investigation (optional)</summary>
<p class="small muted">Load a previously downloaded ProRec matter index. This restores historical notes and reference metadata, not original files or verified findings. Upload the original requests and records again with any supplements; keep the prior report/index separately. Use only public, non-sensitive files.</p>
<label>Saved matter index JSON <input type="file" id="matter-index-file" accept=".json,application/json"></label>
<p id="matter-index-summary" class="notice small" hidden></p>
<label>Confirm same matter by entering its exact key <input id="matter-index-key" autocomplete="off" maxlength="31"></label>
</details>
<div class="files">
<label class="file-box"><strong>Records requests</strong><small>Original and supplemental requests</small><input id="request-files" type="file" multiple accept=".pdf,.txt,.docx,.xlsx,.csv,.eml"></label>
<label class="file-box"><strong>Records produced</strong><small>Contracts, invoices, records, attachments</small><input id="production-files" type="file" multiple accept=".pdf,.txt,.docx,.xlsx,.csv,.eml"></label>
<label class="file-box"><strong>Correspondence</strong><small>Custodian responses, emails, letters</small><input id="correspondence-files" type="file" multiple accept=".pdf,.txt,.docx,.xlsx,.csv,.eml"></label></div>
<p id="file-total" class="muted small">Choose your files above.</p>
<details id="delivery-input"><summary>Optional: record actual delivery history by custodian</summary>
<p class="small muted">Group the selected supplied files or correspondence by reported delivery event. A previous copy, duplicate or clearer scan is not a new delivery. Dates and basis are your statements, not verified findings. These structured notes stay in local records and downloads; they are never sent to AI.</p>
<div id="delivery-groups"></div><button id="delivery-add" type="button" class="secondary">Add delivery group</button>
</details>

<details id="matter-details"><summary>Optional matter details (initial or supplemental)</summary>
<p class="small muted">Leave blanks unknown, or unchanged on a supplement. Public, non-sensitive details only; these are your notes, not verified record evidence. Previous reports stay intact.</p>
<label>Matter name or ID <input id="matter-matter_id" maxlength="3000"></label>
<label>Prepared for <input id="matter-audience" maxlength="3000"></label>
<label>Jurisdiction / governing law, if known <input id="matter-jurisdiction" maxlength="3000"></label>
<label>Report cutoff and time zone <input id="matter-cutoff" maxlength="3000"></label>
<label>Known parties, custodians, requestor and roles <textarea id="matter-parties" maxlength="3000" rows="3"></textarea></label>
<label>Subject, questions and priorities <textarea id="matter-objectives" maxlength="3000" rows="3"></textarea></label>
<label>Request scope and actual delivery history (not upload dates) <textarea id="matter-deliveries" maxlength="3000" rows="3" placeholder="Source filename/group, custodian, recipient, actual delivery date if known, new delivery / older copy / duplicate / clearer scan / independent source; source or basis"></textarea></label>
<label>Limitations and urgent dates <textarea id="matter-limitations" maxlength="3000" rows="2"></textarea></label>
<label>Corrections or new information <textarea id="matter-corrections" maxlength="3000" rows="2"></textarea></label>
<label><input type="checkbox" id="matter-share"> Include all saved public matter notes (including inherited notes) in the AI packet only if I later authorize AI processing; otherwise retain them in local records and downloads only.</label>
</details>

<label><input type="checkbox" id="public-only"> I will upload only public, non-sensitive records and independently verify the results.</label>
<button id="start">Review and extract records</button> <button id="cancel-supplement" class="secondary" hidden>Return to previous investigation</button> <button id="discard" class="secondary" hidden>Discard staged upload</button>
<p id="upload-status" role="status"></p></section>
<section id="review-card" class="card" hidden><h2>2. Review and analyze</h2><p id="review-summary" role="status"></p><progress id="progress" hidden></progress>
<div id="role-review"></div><button id="prepare" class="secondary" hidden>Confirm document roles</button> <button id="local-review-open" class="secondary" hidden>Review local evidence (no AI)</button> <button id="add-more-review" class="secondary" hidden>Add supplemental records</button> <button id="save-index-review" class="secondary" hidden>Save matter index (no AI)</button>
<div id="plan" hidden><p id="plan-summary" class="notice"></p><p id="delivery-plan-summary" class="small muted" hidden></p><details id="continuation-plan" hidden><summary>Compare prior source inventory</summary><p id="continuation-plan-summary"></p><div id="continuation-plan-files"></div></details><details id="matter-plan-preview" hidden><summary>Review saved matter notes and AI sharing choice</summary><p id="matter-plan-scope" class="small"></p><div id="matter-plan-fields"></div></details><button id="focus-option" class="secondary" hidden>Use focused initial review (1 AI call)</button> <button id="batch-option" class="secondary" hidden>Read every batch (no final AI synthesis)</button><p id="focus-summary" class="muted small" hidden></p>
<details id="access-details"><summary>Authorized AI analysis</summary><p>Enter your private ProRec access code to run live AI. The code is not a provider API key.</p>
<label>AI access code <input id="secret" type="password" autocomplete="off"></label>
<label><input id="consent" type="checkbox"> I authorize sending the selected public, non-sensitive evidence and any matter notes I opted to include to the AI service and understand possible charges.</label>
<button id="allowance-check" class="secondary" disabled>Check available AI calls</button> <button id="run" disabled>Run AI investigation</button><p id="allowance-status" class="notice small" role="status" hidden></p><p id="run-help" class="small muted" role="status"></p></details>
<p class="small"><a id="preliminary" target="_blank" rel="noopener noreferrer">Optional: preliminary rule-based review (not the AI report)</a></p></div>
<p id="analysis-status" role="status"></p><button id="check-status" class="secondary" hidden>Check analysis status</button></section>
<section id="local-card" class="card" hidden><span class="pill">Local evidence inventory • no AI</span><h2>Local evidence review</h2><p class="notice">Candidate leads across usable extracted text only. The browser preview is bounded; the workbook retains available detailed candidate rows. No AI calls, final responsiveness conclusions or legal findings.</p><div class="choice"><button id="local-xlsx" class="secondary">Download local evidence workbook</button><button id="local-close" class="secondary">Close local review</button></div><section id="local-gaps"></section><article id="local-report"></article><div id="local-details"></div></section>
<section id="report-card" class="card" hidden><span class="pill">AI investigative draft • verify findings</span><h2>3. Your investigative report</h2><p id="report-summary" class="notice"></p><div class="choice"><button id="word">Download Word report</button><button id="pdf" class="secondary">Download PDF</button><button id="xlsx" class="secondary">Download evidence workbook</button><button id="html" class="secondary">Download clickable verification report</button><button id="ledger" class="secondary">Download JSON ledger</button><button id="save-index" class="secondary">Save matter index for later</button><button id="add-more" class="secondary">Add supplemental records</button></div><article id="report"></article><section id="gaps"></section><div id="details"></div></section>
<p id="error" class="error" role="alert" hidden></p><div class="choice"><button id="delete" class="secondary">Delete local session files</button></div><p class="muted small">Local files expire after inactivity (typically one hour in this alpha); download your reports before leaving. Local deletion does not erase external AI-provider data.</p><p class="muted small">__BUILD_CAPTION__</p></main>
<script>
"use strict";const token=__TOKEN__,$=id=>document.getElementById(id);let job=null,staged=false,busy=false,prepared=null,focusPrepared=null,batchPrepared=null,localSelection=null,inventory=[],pollGeneration=0,revisionParent=null,checkingAllowance=false,allowanceSnapshot=null;
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function fail(message){$("error").hidden=false;$("error").textContent=message}
function clearError(){$("error").hidden=true;$("error").textContent=""}
function step(n){for(let i=1;i<=3;i++){$("step"+i).className="step"+(i<n?" done":i===n?" current":"")}}
const matterKeys=["matter_id","audience","jurisdiction","cutoff","parties","objectives","deliveries","limitations","corrections"];
function matterFields(){return Object.fromEntries(matterKeys.map(k=>[k,$("matter-"+k).value]).filter(([,v])=>v.trim()));}
function clearMatter(){for(const k of matterKeys)$("matter-"+k).value="";$("matter-share").checked=false;}
let priorIndex=null;
$("matter-index-file").onchange=async()=>{priorIndex=null;$("matter-index-key").value="";$("matter-index-summary").hidden=true;clearError();const f=$("matter-index-file").files[0];if(!f)return;try{if(f.size>2*1024*1024)throw Error("Matter index exceeds 2 MiB.");const v=JSON.parse(await f.text());if(v.schema!=="prorec-matter-index-v1"||typeof v.matter_key!=="string"||!Array.isArray(v.sources))throw Error("Select a saved ProRec matter index, not an evidence ledger.");if($("matter-index-file").files[0]!==f)return;priorIndex=v;$("matter-index-summary").textContent="Matter "+v.matter_key+" · previous version "+v.version+" · "+v.sources.length+" original filenames. Enter the exact key to confirm the same matter."; $("matter-index-summary").hidden=false;}catch(e){fail(e.message);}};
const deliveryKinds=["new custodian delivery","previously delivered copy","requester or independent copy","duplicate copy","clearer scan or replacement","unknown"];
function refreshDeliveryFiles(){const names=files().filter(x=>x.category!=="request").map(x=>x.file.name);for(const select of $("delivery-groups").querySelectorAll("select[data-field=paths]")){const old=new Set(Array.from(select.selectedOptions,o=>o.value));select.replaceChildren();for(const name of names){const opt=new Option(name,name);opt.selected=old.has(name);select.append(opt);}}}
$("delivery-add").onclick=()=>{if(busy||$("delivery-groups").children.length>=100)return;const group=document.createElement("fieldset");group.append(element("legend","Reported delivery group"));const controls=[["paths","Choose supplied files (select multiple with Cmd/Ctrl)","multiple"],["kind","Origin / delivery kind","kind"],["custodian","Custodian / source","text"],["request_ref","Exact request reference","text"],["date","Reported delivery date (if known)","date"],["timezone","Time zone or date qualification","text"],["basis","Basis / pinpoint delivery record citation","textarea"]];for(const [key,label,type] of controls){const wrap=element("label",label+" ");let c;if(type==="multiple"){c=element("select");c.multiple=true;c.size=5;}else if(type==="kind"){c=element("select");for(const kind of deliveryKinds)c.append(new Option(kind,kind));c.value="unknown";}else if(type==="textarea"){c=element("textarea");c.maxLength=1000;c.rows=2;}else{c=element("input");c.type=type;c.maxLength=200;}c.dataset.field=key;wrap.append(c);group.append(wrap);}const remove=element("button","Remove group");remove.type="button";remove.className="secondary";remove.onclick=()=>group.remove();group.append(remove);$("delivery-groups").append(group);refreshDeliveryFiles();};
function deliveryGroups(){return Array.from($("delivery-groups").children,group=>Object.fromEntries(Array.from(group.querySelectorAll("[data-field]"),c=>[c.dataset.field,c.dataset.field==="paths"?Array.from(c.selectedOptions,o=>o.value):c.value.trim()])));}
function lockUpload(yes){busy=yes;$("delivery-add").disabled=yes;for(const c of $("delivery-groups").querySelectorAll("input,select,textarea,button"))c.disabled=yes;$("matter-index-file").disabled=yes;$("matter-index-key").disabled=yes;for(const k of matterKeys)$("matter-"+k).disabled=yes;$("matter-share").disabled=yes;for(const id of ["request-files","production-files","correspondence-files","public-only","start"])$(id).disabled=yes;}
async function api(path,payload,raw=null,name=null){
 const options={method:payload===undefined&&raw===null?"GET":"POST",headers:{"X-LexAudit-Token":token},cache:"no-store"};
 if(raw!==null){options.body=raw;options.headers["Content-Type"]="application/octet-stream";options.headers["X-File-Name"]=encodeURIComponent(name);}
 else if(payload!==undefined){options.body=JSON.stringify(payload);options.headers["Content-Type"]="application/json";}
 const r=await fetch(path,options);let d;try{d=await r.json()}catch(_){throw Error("The server response could not be read. Check investigation status before retrying.");}
 if(!r.ok){const e=Error(d.error||"Request failed");e.status=r.status;e.code=d.code;e.requested_calls=d.requested_calls;e.remaining_calls=d.remaining_calls;e.external_calls_made=d.external_calls_made;throw e;}return d;
}
const inputs=[["request-files","request"],["production-files","production"],["correspondence-files","correspondence"]];
function files(){return inputs.flatMap(([id,category])=>Array.from($(id).files,file=>({file,category})));}
for(const [id] of inputs)$(id).onchange=()=>{$("file-total").textContent=files().length+" files selected · "+(files().reduce((n,x)=>n+x.file.size,0)/1e6).toFixed(2)+" MB";refreshDeliveryFiles();};
$("demo-open").onclick=()=>{$("demo").hidden=false;openDemo();$("demo").scrollIntoView({behavior:"smooth"})};
$("demo-close").onclick=()=>{$("demo").hidden=true};
function beginSupplement(){
 if(!job||busy)return;clearMatter();$("delivery-groups").replaceChildren();priorIndex=null;$("matter-index-file").value="";$("matter-index-key").value="";$("matter-index-summary").hidden=true;$("continuation-input").hidden=true;revisionParent=job;pollGeneration++;prepared=null;staged=false;clearError();
 for(const [id] of inputs)$(id).value="";
 $("public-only").checked=false;$("secret").value="";$("consent").checked=false;
 $("upload-heading").textContent="1. Add supplemental records";$("supplement-note").hidden=false;$("supplement-note").textContent="Your previous categorized records and report stay intact. Add ONLY new or revised records. The new combined investigation reuses unchanged extraction where possible. Any new live AI work has a separate estimate and requires authorization.";
 $("upload-card").hidden=false;$("review-card").hidden=true;$("report-card").hidden=true;$("local-card").hidden=true;localSelection=null;$("plan").hidden=true;$("start").hidden=false;$("start").textContent="Review combined records";$("cancel-supplement").hidden=false;$("discard").hidden=true;$("file-total").textContent="Choose only additional files.";$("upload-status").textContent="";step(1);lockUpload(false);$("upload-card").scrollIntoView({behavior:"smooth"});
}
async function returnToParent(){
 if(busy||!revisionParent)return;const old=revisionParent;revisionParent=null;job=old;sessionStorage.setItem("prorec-guided-job",job);$("supplement-note").hidden=true;$("cancel-supplement").hidden=true;$("upload-heading").textContent="1. Add your records";$("start").textContent="Review and extract records";$("upload-card").hidden=true;await resumeJob();
}
$("add-more").onclick=beginSupplement;$("add-more-review").onclick=beginSupplement;$("cancel-supplement").onclick=returnToParent;
async function startStaged(){
 lockUpload(true);$("upload-status").textContent="Starting extraction…";$("discard").hidden=true;
 try{await api("/start/"+job,{});staged=false;revisionParent=null;$("start").hidden=true;$("cancel-supplement").hidden=true;await monitorExtraction();}
 catch(e){
  if(e.message.includes("Another cloud analysis is running")){busy=false;$("start").disabled=false;$("start").textContent="Retry analysis";$("discard").hidden=false;$("upload-status").textContent="The server is busy. Your uploads are retained; wait and click Retry analysis.";return;}
  // Start may have been accepted even if its response was lost.
  try{const status=await api("/status/"+job);if(["queued","ingesting","reporting","complete","failed"].includes(status.state)){staged=false;$("start").hidden=true;await monitorExtraction();return;}}catch(_){}
  fail("Unable to confirm the extraction start. Resume this investigation before retrying. "+e.message);busy=false;$("start").disabled=false;$("discard").hidden=false;
 }
}
$("start").onclick=async()=>{
 if(busy)return;clearError();if(staged){await startStaged();return;}
 const list=files();if(!$("public-only").checked||!list.length||(!revisionParent&&(!list.some(x=>x.category==="request")||!list.some(x=>x.category!=="request")))){fail(revisionParent?"Choose at least one supplemental record and confirm the public-record notice.":"Select at least one request and one supplied record or correspondence, and confirm the public-record notice.");return;}
 if(new Set(list.map(x=>x.file.name.toLowerCase())).size!==list.length){fail("Use distinct filenames for each new document.");return;}
 if($("matter-index-file").files.length&&(!priorIndex||$("matter-index-key").value.trim()!==priorIndex.matter_key)){fail("Wait for the index to load and enter the exact matter key.");return;}
 const groups=deliveryGroups();if(groups.some(g=>!g.paths.length)){fail("Choose at least one supplied file for every delivery group, or remove the empty group.");return;}if(new TextEncoder().encode(JSON.stringify(groups)).length>42000){fail("Delivery notes exceed the current size limit. Shorten the groups or use a separate matter note.");return;}
 const prior=revisionParent;let created=null;lockUpload(true);
 try{
 const d=prior?await api("/ai/extend",{job_id:prior,confirmed:true}):await api("/new",{mode:"mixed",confirmed:true});
 job=d.id;created=job;sessionStorage.setItem("prorec-guided-job",job);
 if(priorIndex&&!prior)await api("/guided/matter-import",{job_id:job,index:priorIndex,matter_key:$("matter-index-key").value.trim(),same_matter:true,public_only:true});
 if(Object.keys(matterFields()).length||$("matter-share").checked)await api("/guided/matter-context",{job_id:job,confirmed:true,fields:matterFields(),share_context:$("matter-share").checked});
 const inherited=d.inherited_roles||{},used=new Set(Object.keys(inherited).map(x=>x.toLowerCase())),newRoles={},rejected=[],acceptedNames=new Map();
 const formatErrors=new Set(["File does not have a PDF header","Invalid Office archive","Office file does not match its extension","Office archive exceeds expansion limit","Email headers not recognized","Unsupported mixed-format file"]);
 if(prior)$("upload-status").textContent="Carried forward "+d.carried_files+" prior files. Uploading supplemental records…";
 for(let i=0;i<list.length;i++){let name=list[i].file.name,attempt=1;const original=name;const dot=name.lastIndexOf("."),suffix=dot>=0?name.slice(dot):"",stem=dot>=0?name.slice(0,dot):name;
 while(used.has(name.toLowerCase())){const prefix="Supplement-"+attempt+++"-";name=prefix+stem.slice(0,200-prefix.length-suffix.length)+suffix;}
 used.add(name.toLowerCase());$("upload-status").textContent="Uploading new file "+(i+1)+" of "+list.length+"…"+(original!==name?" Same-name revision preserved as "+name: "");
 try{await api("/upload/"+job,undefined,list[i].file,name);newRoles[name]=list[i].category;acceptedNames.set(original,name);}
 catch(e){if(e.status===400&&formatErrors.has(e.message)){rejected.push({name,reason:e.message});continue;}throw e;}}
 const roles={...inherited,...newRoles};
 if(prior&&!Object.keys(newRoles).length)throw Error("No new supplemental files were accepted. Your previous investigation remains intact. "+rejected.map(x=>x.name+": "+x.reason).join("; "));
 if(!Object.values(roles).includes("request")||!Object.values(roles).some(x=>x!=="request"))throw Error("No usable upload set remains: add at least one request and one production or correspondence file. "+rejected.map(x=>x.name+": "+x.reason).join("; "));
 await api("/categories/"+job,roles);
 const acceptedGroups=groups.map(g=>({...g,paths:g.paths.filter(p=>acceptedNames.has(p)).map(p=>acceptedNames.get(p))})).filter(g=>g.paths.length);
 if(acceptedGroups.length)await api("/guided/delivery-register",{job_id:job,groups:acceptedGroups,confirmed:true});
 staged=true;
 if(rejected.length){
   busy=false;$("start").disabled=false;$("start").textContent="Continue without "+rejected.length+" rejected file"+(rejected.length===1?"":"s");$("discard").hidden=false;
   $("upload-status").textContent=Object.keys(newRoles).length+" new files received. The following files were not accepted: "+rejected.map(x=>x.name+": "+x.reason).join("; ")+". Continue with the accepted files, or discard to select corrected originals. Exclusions will appear in the AI coverage report.";return;
 }
 await startStaged();

 }catch(e){if(created&&!staged){try{await api("/discard/"+created,{});job=prior||null;if(prior)sessionStorage.setItem("prorec-guided-job",prior);else sessionStorage.removeItem("prorec-guided-job");}catch(_){}}lockUpload(false);fail(e.message)}
};
$("discard").onclick=async()=>{if(!staged||!confirm("Discard these staged copies? Your previous investigation and originals remain unchanged."))return;try{await api("/discard/"+job,{});staged=false;$("discard").hidden=true;lockUpload(false);if(revisionParent){await returnToParent();return;}job=null;sessionStorage.removeItem("prorec-guided-job");$("upload-heading").textContent="1. Add your records";$("start").textContent="Review and extract records";$("start").hidden=false;$("upload-status").textContent="";}catch(e){fail(e.message)}};
async function monitorExtraction(){
 const selected=job,generation=++pollGeneration;step(2);$("review-card").hidden=false;$("progress").hidden=false;$("progress").removeAttribute("value");
 while(generation===pollGeneration&&job===selected){let s;try{s=await api("/status/"+selected)}catch(e){if(job===selected&&generation===pollGeneration){busy=false;fail("Status unavailable. Resume this investigation to check before restarting. "+e.message);}return;}
 if(generation!==pollGeneration||job!==selected)return;
 $("review-summary").textContent=s.message||"Extracting and indexing your records…";$("upload-status").textContent=s.state==="queued"?"Extraction queued. AI has not started.":s.state==="ingesting"?"Extracting and indexing files. AI has not started.":s.state==="reporting"?"Building preliminary extraction review. AI has not started.":s.message||"Reviewing extraction…";
 if(s.state==="ingesting"&&s.progress&&Array.isArray(s.files)&&s.files.length){
  const q=s.progress,total=s.files.length,done=Math.min(total,q.files_finished||0);
  $("progress").max=total;$("progress").value=done;
  $("review-summary").textContent=done+" of "+total+" files processed · "+(q.stored_units||0)+" extracted source units · "+(q.reused_image_text_units||0)+" image-page text units reused. "+(q.current_file?"Currently processing: "+q.current_file+". ":"")+"AI has not started.";
 }
 else $("progress").removeAttribute("value");
 if(s.state==="complete"||s.state==="failed"){$("progress").hidden=true;busy=false;$("upload-status").textContent=s.state==="complete"?"Extraction complete. Continue to Review and analyze; AI has not yet started.":"Extraction finished with review flags. Review usable files and AI readiness below.";await loadInventory();$("review-card").scrollIntoView({behavior:"smooth"});return;}
 if(s.state==="discarded"){fail("This investigation was discarded.");return;}await sleep(1600);}
}
async function loadInventory(){
 const selected=job;step(2);$("review-card").hidden=false;$("progress").hidden=true;
 try{const loaded=await api("/ai/inventory",{job_id:selected});if(job!==selected)return;inventory=loaded;}catch(e){if(job===selected)fail("No usable extraction inventory is available. "+e.message);return;}
 $("review-summary").textContent=inventory.length+" files indexed. Extraction has finished; AI analysis has not started. Confirmed upload categories are carried forward.";$("add-more-review").hidden=false;$("save-index-review").hidden=false;
 $("role-review").replaceChildren();let unknown=false;for(const d of inventory){
 const row=document.createElement("label");row.textContent=d.path+" ("+d.status+") ";const select=document.createElement("select");select.dataset.id=d.id;
 for(const [value,label] of [["","Choose role"],["request","Records request"],["production","Production or correspondence"]]){const option=document.createElement("option");option.value=value;option.textContent=label;select.append(option);}
 if(["request","production"].includes(d.suggested_role))select.value=d.suggested_role;else unknown=true;
 row.append(select);$("role-review").append(row);select.onchange=()=>{prepared=null;focusPrepared=null;batchPrepared=null;clearAllowance();localSelection=null;$("local-card").hidden=true;$("plan").hidden=true;$("prepare").hidden=false;};
 }
 $("prepare").hidden=!unknown;$("local-review-open").hidden=false;
 if(!unknown)await prepare();
}
async function prepare(){
 clearError();clearAllowance();prepared=null;focusPrepared=null;batchPrepared=null;let sels=Array.from($("role-review").querySelectorAll("select"));if(sels.some(s=>!s.value)){fail("Confirm the role of every indexed file.");return;}
 const selection={job_id:job,request_ids:sels.filter(x=>x.value==="request").map(x=>x.dataset.id),production_ids:sels.filter(x=>x.value==="production").map(x=>x.dataset.id)};
 try{const p=await api("/ai/preflight",selection);if(job!==selection.job_id)return;$("plan").hidden=false;
 const deliveries=p.delivery_register||{};$("delivery-plan-summary").hidden=!deliveries.rows?.length;$("delivery-plan-summary").textContent=(deliveries.receipt_lead_count||0)+" unverified reported receipt leads; review local evidence for the full delivery register.";
 const hist=p.portable_baseline_review||null;$("continuation-plan").hidden=!hist;$("continuation-plan-files").replaceChildren();if(hist){$("continuation-plan").open=true;$("continuation-plan-summary").textContent="Saved version "+hist.prior_version+"; "+Object.entries(hist.counts).map(([k,v])=>k+": "+v).join("; ")+". Matching bytes are not proof of delivery or responsiveness.";for(const f of hist.files.slice(0,100))$("continuation-plan-files").append(element("p",f.path+" — "+f.status));if(hist.files.length>100)$("continuation-plan-files").append(element("p","Full inventory in the downloadable report and ledger."));}
 const notes=p.matter_context||{};$("matter-plan-fields").replaceChildren();$("matter-plan-preview").hidden=!Object.keys(notes).length;$("matter-plan-scope").textContent=p.matter_context_included_in_ai_plan?"These user-provided notes (including inherited notes) will be sent only with authorized AI processing.":"These notes remain in local records and downloads. They will not be sent to AI.";for(const [k,v] of Object.entries(notes))$("matter-plan-fields").append(element("h4",k.replaceAll("_"," ")),element("p",v));$("matter-plan-preview").open=!!p.matter_context_included_in_ai_plan;
 const n=p.maximum_planned_workflow_calls,batches=p.batch_workflow_calls,focus=p.focused_review;
 prepared=p.usable_evidence_preflight&&p.within_batch_call_limit&&n&&p.workflow_configured!==false&&(n===1||p.synthesis_configured!==false)?{...selection,mode:"full",approved_calls:n}:null;
 focusPrepared=focus&&p.usable_evidence_preflight&&p.workflow_configured!==false?{...selection,mode:"focused",approved_calls:1,focus}:null;
 const batchCalls=p.batch_only_workflow_calls;
 batchPrepared=batchCalls&&p.usable_evidence_preflight&&p.workflow_configured!==false?{...selection,mode:"batch_only",approved_calls:batchCalls}:null;
 if(!prepared&&batchPrepared)prepared={...batchPrepared};
 const rejected=p.manifest?.rejected_uploads||{};const omitted=Object.entries(rejected).map(([name,reason])=>name+": "+reason);
 const issue=(p.portable_history_warning?p.portable_history_warning+" ":"")+(p.matter_context_included_in_ai_plan?"Public matter notes are included in this AI plan. ":"")+(omitted.length?"Excluded before extraction: "+omitted.join("; ")+". ":"")+(p.strict_extraction_preflight?"All planned extraction units are accounted for. ":"Some extraction units require review; usable portions can still be analyzed. ");
 if(prepared?.mode==="batch_only")$("plan-summary").textContent=issue+"Ready for all-batch AI reading: "+batchCalls+" workflow calls. Every eligible extracted production batch will be sent once; separate drafts, no final AI synthesis. No AI calls made.";
 else if(prepared)$("plan-summary").textContent=issue+"Ready for AI: up to "+n+" workflow call"+(n===1?"":"s")+(p.large_full_review?" (all "+batches+" production batches, then a limited final synthesis).":".")+" No AI calls have been made. Enter your access code and authorize the review below.";
 else if(p.workflow_configured===false)$("plan-summary").textContent="Live AI is not configured on this service. Your extracted records remain available; no AI calls made.";
 else if(n>1&&p.synthesis_configured===false&&focusPrepared)$("plan-summary").textContent="The full review needs multi-batch synthesis configuration. A one-call focused initial review is available; your uploads remain intact.";
 else if(!p.within_batch_call_limit&&batches>29)$("plan-summary").textContent=issue+"Full review requires "+batches+" production batches, above the current 29-batch limit. Choose a limited focused review of selected evidence below; your uploads are retained.";
 else $("plan-summary").textContent=issue+"AI analysis is not ready: confirm the request and production roles and usable extracted text. Planned batches: "+(batches??"unknown")+". No AI calls made.";
 $("batch-option").hidden=!batchPrepared;$("focus-option").hidden=!focusPrepared;$("focus-summary").hidden=!focusPrepared;
 if(focusPrepared)$("focus-summary").textContent="Focused initial review will analyze "+focus.selected_units+" of "+focus.total_units+" evidence units across "+focus.selected_files+" of "+focus.total_production_files+" production files. Omitted evidence remains indexed; this pass cannot establish global absence or completeness.";
 $("preliminary").href="/reports?run="+encodeURIComponent(job);$("prepare").hidden=true;
 $("access-details").open=!!prepared;updateRun();
 }catch(e){if(job===selection.job_id){$("plan-summary").textContent="Preparation could not finish. Your records are not deleted.";fail(e.message);updateRun();}}
}
function confirmedSelection(){
 const sels=Array.from($("role-review").querySelectorAll("select"));
 if(!sels.length||sels.some(s=>!s.value))throw Error("Confirm the role of every indexed file.");
 return {job_id:job,request_ids:sels.filter(s=>s.value==="request").map(s=>s.dataset.id),production_ids:sels.filter(s=>s.value==="production").map(s=>s.dataset.id)};
}
$("local-review-open").onclick=async()=>{
 clearError();const button=$("local-review-open");button.disabled=true;
 try{const selection=confirmedSelection();button.textContent="Building local review…";
 const view=await api("/guided/local-review",selection);if(job!==selection.job_id||JSON.stringify(confirmedSelection())!==JSON.stringify(selection))return;
 localSelection=selection;$("local-card").hidden=false;renderLedger(view,"local-");$("local-card").scrollIntoView({behavior:"smooth"});
 }catch(e){fail(e.message)}finally{button.disabled=false;button.textContent="Review local evidence (no AI)";}
};
$("local-close").onclick=()=>{$("local-card").hidden=true;};
$("local-xlsx").onclick=async()=>{
 if(!localSelection)return;const button=$("local-xlsx");button.disabled=true;
 try{const r=await fetch("/guided/local-review-export",{method:"POST",headers:{"Content-Type":"application/json","X-LexAudit-Token":token},body:JSON.stringify(localSelection)});
 if(!r.ok)throw Error("Local workbook unavailable; check the investigation and try again.");const url=URL.createObjectURL(await r.blob()),a=element("a");a.href=url;a.download="ProRec-local-evidence-workbook.xlsx";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }catch(e){fail(e.message)}finally{button.disabled=false;}
};
$("prepare").onclick=prepare;
$("focus-option").onclick=()=>{if(!focusPrepared||busy||checkingAllowance)return;clearError();clearAllowance();const f=focusPrepared.focus;prepared={...focusPrepared};delete prepared.focus;$("plan-summary").textContent="Ready for limited focused AI review: 1 workflow call, "+f.selected_units+" of "+f.total_units+" original evidence units. This is not a complete investigation; excluded evidence may be responsive."; $("access-details").open=true;updateRun();};
$("batch-option").onclick=()=>{if(!batchPrepared||busy||checkingAllowance)return;clearError();clearAllowance();prepared={...batchPrepared};$("plan-summary").textContent="Ready for all-batch AI reading: "+prepared.approved_calls+" workflow calls. Every eligible batch is read once; no final AI synthesis or global absence conclusion. No AI calls have been made.";$("access-details").open=true;updateRun();};
function clearAllowance(){allowanceSnapshot=null;$("allowance-status").hidden=true;$("allowance-status").textContent="";}
function showAllowance(value){
 const remaining=value.remaining_calls,requested=value.requested_calls;
 if(!Number.isInteger(remaining)||remaining<0||remaining>30||!Number.isInteger(requested)||requested<1||requested>30)return false;
 allowanceSnapshot={remaining,requested,job};
 const fits=requested<=remaining;
 let next=fits?"This plan fits the current process allowance. The balance may change before execution; a separate confirmation is still required.":
 remaining===0?"No live AI calls remain. Use Review local evidence (no AI). To reset the process allowance, save any reports and keep your original files, then have the service operator adjust the Render allowance or restart the service. Restarting may clear temporary uploads.":
 "This plan cannot start. "+(focusPrepared&&requested>1?"Choose the explicitly limited one-call focused initial review, or another plan that fits. Focused review omits evidence and cannot establish overall completeness. ":"Choose another plan that fits. ")+(batchPrepared&&batchPrepared.approved_calls<=remaining&&batchPrepared.approved_calls!==requested?"The all-batch reading option fits the last checked allowance. ":"")+"Otherwise save your reports and ask the operator to reset the service allowance; temporary uploads may be lost.";
 $("allowance-status").textContent=requested+" planned AI workflow call"+(requested===1?"":"s")+" · "+remaining+" remaining in this server process. No new AI calls made by this check/rejected attempt. "+next+" This is not your AI provider credit balance.";
 $("allowance-status").hidden=false;return true;
}
function updateRun(){
 const hasCode=$("secret").value.length>0,consent=$("consent").checked,ready=!!(prepared&&hasCode&&consent&&!busy&&!checkingAllowance);
 const blocked=!!(allowanceSnapshot&&allowanceSnapshot.job===job&&prepared&&prepared.approved_calls>allowanceSnapshot.remaining);
 $("allowance-check").disabled=!ready;
 $("run").disabled=!ready||blocked;
 $("run-help").textContent=busy?"Submitting authorized investigation…":checkingAllowance?"Checking the process allowance without running AI…":!prepared?"Choose a ready analysis plan first.":!hasCode?"Enter your private ProRec access code.":!consent?"Check the consent box to authorize external AI processing.":blocked?"This plan exceeds the last checked allowance. Choose a smaller plan or check again.":"Ready: check available calls or click Run AI investigation.";
}
$("secret").oninput=()=>{clearAllowance();updateRun();};
$("consent").onchange=()=>{clearAllowance();updateRun();};
$("allowance-check").onclick=async()=>{
 if(!prepared||!$("secret").value||!$("consent").checked||checkingAllowance||busy)return;
 clearError();clearAllowance();const selected=prepared,secret=$("secret").value;
 checkingAllowance=true;updateRun();
 try{
  const snapshot=await api("/ai/allowance",{job_id:selected.job_id,approved_calls:selected.approved_calls,operator_secret:secret,consent:true});
  if(prepared===selected&&job===selected.job_id&&$("secret").value===secret&&$("consent").checked){
   if(snapshot.requested_calls!==selected.approved_calls||snapshot.external_calls_made!==0||!showAllowance(snapshot))throw Error("Allowance response could not be verified.");
  }
 }catch(e){if(prepared===selected&&job===selected.job_id)fail("Could not check the allowance. No analysis was requested. "+e.message);}
 finally{checkingAllowance=false;updateRun();}
};
$("run").onclick=async()=>{
 if(!prepared||!$("secret").value||!$("consent").checked||busy||checkingAllowance||$("run").disabled)return;
 clearError();if(!confirm("Authorize up to "+prepared.approved_calls+" AI workflow calls and possible charges?"))return;
 const payload={...prepared,operator_secret:$("secret").value,consent:true};busy=true;updateRun();$("analysis-status").textContent="Submitting authorized investigation…";
 try{await api("/ai/execute",payload);busy=false;$("secret").value="";prepared=null;clearAllowance();updateRun();if(job===payload.job_id)await monitorAI();}
 catch(e){busy=false;if(job===payload.job_id){
  $("secret").value="";
  if(e.status===403&&e.code==="allowance_exhausted"&&e.external_calls_made===0&&e.requested_calls===payload.approved_calls&&showAllowance(e)){
   // Known rejection, no worker or external calls. Preserve the plan and
   // files; the user can choose a smaller plan and authorize separately.
   $("analysis-status").textContent="AI investigation did not start; your indexed records are still available.";
   $("check-status").hidden=true;updateRun();$("allowance-status").scrollIntoView({behavior:"smooth",block:"nearest"});
  }else{
   prepared=null;clearAllowance();updateRun();fail(e.message+" Check the analysis status before retrying.");$("check-status").hidden=false;
  }
 }}
};
async function monitorAI(){
 $("add-more-review").hidden=true;const selected=job,generation=++pollGeneration;step(2);$("progress").hidden=false;
 while(generation===pollGeneration&&job===selected){let s;try{s=await api("/ai/status",{job_id:selected})}catch(e){if(job===selected&&generation===pollGeneration){fail("Status unavailable. Check before retrying. "+e.message);$("check-status").hidden=false;}return;}
 if(generation!==pollGeneration||job!==selected)return;
 $("analysis-status").textContent=({"batch analysis":"Reviewing the provided records…","reconciliation":"Reconciling the evidence…","source verification":"Checking source references…","limited cross-group synthesis":"Connecting related records across groups…"})[s.stage]||s.message||s.state;
 if(s.total_batches){$("progress").max=s.total_batches;$("progress").value=s.completed_batches||0;}else $("progress").removeAttribute("value");
 if(s.state==="complete"){$("progress").hidden=true;await showReport();return;}
 if(s.state==="failed"||s.state==="idle"){$("progress").hidden=true;$("check-status").hidden=false;if(s.state==="idle"){$("prepare").hidden=false;fail("No AI run is active. Prepare again before entering the access code.");}else fail("The AI analysis did not complete. No automatic retry.");return;}await sleep(2200);}
}
$("check-status").onclick=monitorAI;
__SOURCE_UI_JS__
function element(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e}
function renderMarkdown(target,text,names,support){
 const inline=(parent,s,source)=>support.append(parent,s,source);
 const split=s=>{s=s.trim();return s.startsWith("|")&&s.endsWith("|")?s.slice(1,-1).split(/\|(?![^\[]*\])/).map(x=>x.trim()):null;};
 const lines=text.split(/\r?\n/);for(let i=0;i<lines.length;i++){const line=lines[i].trim();if(!line||line==="END OF LEXAUDIT REPORT")continue;const header=split(line),sep=i+1<lines.length?split(lines[i+1]):null;if(header&&sep&&sep.every(x=>/^:?-{3,}:?$/.test(x.replace(/\s/g,"")))){i++;const wrapper=element("div");wrapper.className="table-scroll";const table=element("table");const add=(cells,head)=>{const tr=element("tr"),source=!head&&header[0].toLowerCase().includes("source")?support.resolve(cells[0].replace(/[*`]/g,"")):null;for(const [index,cell] of cells.entries()){const td=element(head?"th":"td");const reviewStatus=!head&&header[index]?.toLowerCase().includes("status")&&/^fully produced$/i.test(cell.replace(/\*/g,"").trim());inline(td,reviewStatus?"Record identified; completeness unverified":cell,source);if(!head&&/^(?:not produced|reference only|incomplete record|partially produced|partial answer)$/i.test(cell.replace(/\*/g,"").trim()))td.className="status-label "+cell.replace(/\*/g,"").trim().toLowerCase().replace(/ /g,"-");tr.append(td)}table.append(tr)};add(header,true);while(i+1<lines.length){const row=split(lines[i+1]);if(!row||row.length!==header.length)break;i++;add(row,false)}wrapper.append(table);target.append(wrapper);continue;}
 const head=/^#{1,6}\s+/.test(line),p=element(head?"h3":"p");inline(p,line.replace(/^#{1,6}\s+/,"").replace(/^[-*]\s+/,"• "));target.append(p);}
}
function renderLedger(ledger,prefix="",offlineFetch=null){
 const $=id=>document.getElementById(prefix+id);const draft=ledger.structured_display_draft||ledger.focused_display_draft||ledger.qualified_display_draft||ledger.global_report_candidate||(ledger.limited_cross_group_draft||{}).report||ledger.fallback_report||"No consolidated draft is available.";
 $("report").replaceChildren();$("details").replaceChildren();$("gaps").replaceChildren();
 const names=Object.fromEntries((ledger.manifest&&ledger.manifest.documents||[]).map(d=>[d.id,d.path]));const alias=text=>Object.entries(names).reduce((s,[id,name])=>s.split(id).join(name),String(text||""));
 const sourceJob=prefix==="demo-"||offlineFetch?null:job;
 const support=sourceHelper(names,offlineFetch||(async(id,locator,quote)=>{
  if(prefix!=="demo-")return api("/ai/source",{job_id:sourceJob,source_id:id,locator,quote});
  const record=(ledger.fictional_source_records||[]).find(r=>r.id===id);const index=record?.locators?.indexOf(locator)??-1;
  if(!record||index<0||!record.lines[index])throw Error("Fictional locator not found");
  const text=record.lines[index],matches=!!quote&&text.includes(quote);
  return {kind:"extracted_unit",text,quote_matches_extracted_text:matches,highlight_status:matches?"Exact wording found in fictional source.":quote?"Exact wording not found; showing the cited unit.":"Original fictional unit; enter exact text if desired.",scope:"Illustrative records only."};
 }));
 if(prefix==="demo-"&&ledger.demo_metrics){
  const m=ledger.demo_metrics,money=v=>new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",maximumFractionDigits:0}).format(v);
  const stats=document.getElementById("demo-metrics");stats.replaceChildren();for(const [n,label] of [[m.records,"supplied fictional records"],[m.request_items,"request items across two requests"],[money(m.remaining_variance),"remaining IV-781 ceiling difference"],[m.citation_locators,"checked citation locators"]]){const tile=element("div");tile.append(element("strong",String(n)),element("small",label));stats.append(tile);}
  const host=document.getElementById("demo-insights");if(host){host.replaceChildren();host.append(element("h2","Three findings worth investigating"));const grid=element("div");grid.className="insight-grid";
  function card(title,kind){const c=element("section");c.className="insight "+kind;c.append(element("h3",title));grid.append(c);return c}
  function row(c,label,value,kind,sid,loc,quote=""){const r=element("div");r.className="metric-step "+kind;const l=element("span",label);if(sid)l.append(element("br"),support.link(sid,loc,quote,"Inspect "+(names[sid]||sid)+" · "+loc));r.append(l,element("strong",value));c.append(r);}
  const a=card("01 · Contract ceiling","warning");row(a,"Original ceiling",money(m.original_ceiling),"","SYN-CONTRACT","line:3","Maximum compensation: $18,000.");row(a,"Amended ceiling",money(m.revised_ceiling),"offset","SYN-AMEND","line:2","revised maximum compensation: $19,500");row(a,"Invoice IV-781",money(m.invoice),"","SYN-INVOICE","line:4","Invoice total: $19,800");row(a,"Unexplained difference",money(m.remaining_variance),"warning","SYN-MAIL2","line:2","$300 excess");a.append(element("p","The signed amendment reduces the apparent $1,800 difference. The referenced CO-107 adjustment is not supplied; no overpayment conclusion."));
  const b=card("02 · Trace the transactions","");row(b,"Two recorded payments",money(m.positive_entries),"","SYN-REGISTER","row:3");row(b,"Recorded reversal",money(m.reversal),"offset","SYN-REGISTER","row:4","Reversal of PV-411");row(b,"Net recognized entries",money(m.net_register),"","SYN-BANK","line:4");row(b,"Separate IV-782 difference",money(m.second_difference),"warning","SYN-REGISTER","row:5");b.append(element("p","The duplicate is offset; confirmation covers that pair only. The remaining voucher is not proof of bank settlement."));
  const c=card("03 · Approval chronology","warning");row(c,"Preliminary approval","Nov 17","","SYN-EARLY","line:3","Approved on November 17, 2026.");row(c,"Purchase order","Nov 18","","SYN-PO","line:2","Purchase order entered on November 18, 2026.");row(c,"Final approval","Nov 26","warning","SYN-LATE","line:3","Approved on November 26, 2026.");c.append(element("p","Recorded final approval is eight days later, but preliminary approval predates the order. Review the approval types instead of inferring wrongdoing."));
  host.append(grid,element("p","Curated analysis from invented records; all source locations can be inspected. Locator existence is not a guarantee of factual or legal accuracy."));}
 }
 const itemReview=ledger.request_item_review||{};if(itemReview.candidate_count&&!ledger.local_only_review){const note=element("div");note.className="notice";note.append(element("strong","Item-level reconciliation check"),element("p",itemReview.candidate_count+" numbered candidates detected ("+(itemReview.request_item_candidate_count??itemReview.candidate_count)+" possible request items; "+(itemReview.context_item_candidate_count||0)+" context/heading candidates). "+itemReview.model_reconciliation_rows+(ledger.illustrative_preview?" curated reconciliation rows. ":" consolidated model rows. ")+(itemReview.observed_batch_rows!==undefined?itemReview.observed_batch_rows+" batch-local rows, "+itemReview.comparison_item_groups+" comparison groups. ":"")+itemReview.status),element("p",itemReview.scope),element("p",itemReview.mapped_item_candidates!==undefined?itemReview.mapped_item_candidates+(ledger.illustrative_preview?" candidate items linked to a curated row; ":" candidate items linked to a model row; ")+itemReview.unmapped_item_candidates+" require item-level review.":""),element("p","Open the Numbered request candidates sheet for the detailed checklist."));$("gaps").append(note);}
 if(itemReview.candidate_count&&!ledger.local_only_review&&itemReview.items?.length){
  const panel=element("details"),title=element("summary","Inspect request-item source checklist");
  panel.className="request-source-checklist";panel.open=!!itemReview.unmapped_item_candidates;
  panel.append(title,element("p","Independent request inventory. An unmapped item is a citation or reconciliation review need, not proof of a missing record. Possible production locators are retrieval leads only."));
  if(itemReview.rows_without_numbered_anchor)panel.append(element("p",itemReview.rows_without_numbered_anchor+" model reconciliation rows lack a recognized numbered-item anchor; these may include unnumbered requests."));
  const rank=r=>r.item_role_hint==="request item candidate"?(r.model_row_candidates?.length?1:0):2;
  const rows=[...itemReview.items].sort((a,b)=>rank(a)-rank(b)),limit=40;
  for(const item of rows.slice(0,limit)){
   const block=element("section");block.className="record-node";
   const sourceLabel=names[item.source_id]||item.source_id;
   block.append(element("strong",(item.item_role_hint==="request item candidate"?"Item ":"Context marker ")+item.marker+" · "+sourceLabel),
    element("p",item.text||""),element("small",(item.marker_origin||"")+" · "+(item.section_hint||"No section heading identified")),element("br"),
    support.link(item.source_id,item.locator,String(item.text||"").slice(0,500),"Inspect original request · "+item.locator),
    element("p",item.model_mapping_status||"Review required"));
   for(const reason of item.mapping_review_reasons||[])block.append(element("p",reason));
   if(item.candidate_locations?.length){const leads=element("p","Possible production leads (not confirmed responsive): ");for(const ref of item.candidate_locations.slice(0,3))leads.append(support.link(ref.source_id,ref.locator,""),document.createTextNode(" · "));block.append(leads)}
   panel.append(block);
  }
  if(itemReview.candidate_count>Math.min(limit,rows.length))panel.append(element("p","Showing "+Math.min(limit,rows.length)+" of "+itemReview.candidate_count+" candidates. Complete source-linked inventory in the evidence workbook and ledger."));
  $("gaps").append(panel);
 }
 const gaps=ledger.production_gap_review;if(gaps&&!gaps.unparsed){$("gaps").append(element("h3","Production gaps and follow-up checklist"),element("p",gaps.scope));const chart=element("div");const max=Math.max(1,...gaps.groups.map(g=>g.items.length));for(const g of gaps.groups){const bar=element("div");bar.className="gap-meter "+g.level;const count=element("div",String(g.items.length));count.className="bar";count.style.width=(100*g.items.length/max)+"%";bar.append(element("span",g.title),count);chart.append(bar);} $("gaps").append(chart);for(const group of gaps.groups){const block=element("section");block.className="gap-group "+group.level;block.append(element("h4",group.title));for(const item of group.items.slice(0,ledger.focused_report_review?12:group.items.length)){const row=element("div");const citations=element("small");support.append(citations,item.citations);row.append(element("strong","Request "+item.item+": "+alias(item.requested)),element("p",alias(item.gap)),element("p",alias(item.question)),citations);if(item.qualification)row.append(element("p",item.qualification));block.append(row);} if(ledger.focused_report_review&&group.items.length>12)block.append(element("p",(group.items.length-12)+" further entries are in the evidence workbook."));$("gaps").append(block);}}
 let display=draft;for(const issue of ledger.status_consistency_review||[]){const cells=issue.row.trim().slice(1,-1).split(/\|(?![^\[]*\])/).map(x=>x.trim());cells[issue.status_column]="**"+issue.display_status+"**";display=display.replace(issue.row,"| "+cells.join(" | ")+" |");const item=String(issue.request_item).replace(/[^0-9A-Za-z._-]/g,"");if(item){const esc=item.replace(/[.*+?^$${}()|[\]\\]/g,"\\$&");const pat=new RegExp("(^[ \\t]*[-*]?[ \\t]*(?:\\*\\*)?Request[ \\t]+"+esc+"\\b[^:\\n]*:[ \\t]*(?:\\*\\*)?[ \\t]*)(?:\\*\\*)?PARTIALLY PRODUCED([.!])?(?:\\*\\*)?","gim");display=display.replace(pat,(_,prefix,punct)=>prefix+"**"+issue.display_status+"**"+(punct||""));}}
 if(ledger.structured_display_warning)$("report").append(element("p",ledger.structured_display_warning));
 renderMarkdown($("report"),display.replace(/\*\*fully produced([.!])?\*\*/gi,"**Record identified; completeness unverified$1**"),names,support);
 if(ledger.local_screening_scope)$("details").append(element("p",ledger.local_screening_scope));
 const finance=ledger.financial_review||{};if(finance.findings&&finance.findings.length){const panel=element("details");panel.open=true;panel.append(element("summary","Financial and transaction review leads ("+finance.findings.length+")"),element("p",finance.scope));const labels={positive_entries:"Positive entries",negative_entries:"Negative entries",signed_register_total:"Net recognized signed entries",labeled_invoice_amount:"Labeled invoice",delta_register_total_minus_invoice:"Difference from invoice"};for(const row of finance.findings.slice(0,25)){const block=element("section");block.append(element("h4",row.kind+" · "+row.invoice_id),element("p",row.summary),element("p",Object.entries(row.amounts||{}).map(([k,v])=>(labels[k]||k)+": "+v).join("; ")));for(const ref of row.references.slice(0,12))block.append(support.link(ref.source_id,ref.locator,String(ref.quote||"").slice(0,500)),document.createTextNode(" "));panel.append(block);}if(finance.findings.length>25)panel.append(element("p","More financial leads are in the evidence workbook and JSON ledger."));$("details").append(panel);}
 const procurement=ledger.procurement_review||{};if(procurement.findings&&procurement.findings.length){const panel=element("details");panel.open=true;panel.append(element("summary","Procurement chronology review leads ("+procurement.findings.length+")"),element("p",procurement.scope));for(const row of procurement.findings.slice(0,25)){const block=element("section");block.append(element("h4",row.kind+" · "+row.order_id),element("p","Stated order date "+row.order_date+" → related approval date "+row.approval_date+" ("+row.calendar_days+" calendar days). "+row.link_basis));if(row.earlier_or_same_day_approvals.length)block.append(element("p","Counterevidence: "+row.earlier_or_same_day_approvals.map(a=>a.record_id+" "+a.date).join("; ")));block.append(element("p",row.qualification));for(const ref of row.references.slice(0,12))block.append(support.link(ref.source_id,ref.locator,ref.quote),document.createTextNode(" "));panel.append(block);}if(procurement.findings.length>25)panel.append(element("p","Additional chronology leads are in the evidence workbook and JSON ledger."));$("details").append(panel);}
 const repeated=ledger.repeated_evidence_review||{};if(repeated.file_group_count||repeated.text_group_count){const panel=element("details");panel.append(element("summary","Repeated record-content leads ("+(repeated.file_group_count||0)+" file groups; "+(repeated.text_group_count||0)+" text groups)"),element("p",repeated.scope));for(const row of (repeated.identical_file_groups||[]).slice(0,10))panel.append(element("p","Identical file bytes: "+row.source_ids.slice(0,12).map(alias).join("; ")));for(const row of (repeated.repeated_text_groups||[]).slice(0,10)){const block=element("section");block.append(element("strong","Repeated extracted text · "+row.unit_count+" locators"));for(const r of row.records.slice(0,8))block.append(document.createTextNode(" "),support.link(r.source_id,r.locator,r.quote));panel.append(block);}if(repeated.file_group_count>10||repeated.text_group_count>10)panel.append(element("p","All repeated-content locations are in the evidence workbook and ledger."));$("details").append(panel);}
 const t=ledger.event_timelines||{};for(const [key,title] of [["underlying_events","Underlying events"],["records_investigation","Records investigation timeline"],["dates_for_review","Other dates requiring review"]]){const rows=t[key]||[];if(!rows.length)continue;const details=element("details"),summary=element("summary",title+" ("+rows.length+")");details.open=prefix==="demo-"&&key!=="dates_for_review";details.append(summary);const timeline=element("div");timeline.className="chronology";for(const row of rows.slice(0,250)){const event=element("div");event.className="event";event.append(element("strong",row.date||row.date_text),element("p",row.event),element("p",row.context),support.link(row.source_id,row.locator,row.context||""));timeline.append(event);}details.append(element("p",t.scope),timeline);if(rows.length>250)details.append(element("p",(rows.length-250)+" more entries are retained in the evidence ledger."));$("details").append(details);}
 const relations=ledger.evidence_relationships||{};if(relations.groups&&relations.groups.length){const panel=element("details");panel.open=prefix==="demo-";panel.append(element("summary","Evidence relationship map ("+relations.groups.length+" shared identifiers)"),element("p",relations.scope));for(const group of relations.groups.slice(0,25)){const row=element("div"),id=element("div",group.identifier.toUpperCase()),nodes=element("div");row.className="relationship";id.className="identifier";for(const n of group.records.slice(0,6)){const node=element("div");node.className="record-node";node.append(element("strong",alias(n.source_id)),element("br"));for(const loc of n.locators.slice(0,4)){node.append(support.link(n.source_id,loc,"",loc),document.createTextNode("  "));}nodes.append(node);}if(group.records.length>6)nodes.append(element("small",(group.records.length-6)+" additional records in ledger"));row.append(id,nodes);panel.append(row);}if(relations.groups.length>25)panel.append(element("p","Additional shared identifiers are retained in the complete ledger."));$("details").append(panel);}
 const visual=ledger.pdf_layout_review||{};if(visual.observations&&visual.observations.length){const panel=element("details");panel.open=true;panel.append(element("summary","Visual-page review candidates ("+visual.observations.length+")"),element("p",visual.scope));for(const row of visual.observations.slice(0,100)){const p=element("p");p.append(element("strong",row.kind+" — "),document.createTextNode(row.observation+" "),support.link(row.source_id,row.layout_locator,"",alias(row.source_id)+" · "+row.locator+" (view marked regions)"),document.createTextNode(" "+row.qualification));panel.append(p);}if(visual.observations.length>100||visual.additional_candidates)panel.append(element("p","Additional observations or shape candidates are retained where available in the ledger; inspect original pages."));$("details").append(panel);}
 const discovery=ledger.discovery_inventory||{};for(const [key,title] of [["people_candidates","People and roles to verify"],["signals","Additional evidence and missing information"]]){const rows=discovery[key]||[];if(!rows.length)continue;const panel=element("details");panel.append(element("summary",title+" ("+rows.length+")"),element("p",discovery.scope));for(const row of rows.slice(0,200)){const p=element("p",(row.name_candidate||row.kind)+" — "+row.quote+" ");p.append(support.link(row.source_id,row.locator,row.quote),document.createTextNode(" "+row.qualification));panel.append(p);}$("details").append(panel);}
 const temporal=ledger.temporal_obligations_screen||{};if(temporal.findings&&temporal.findings.length){const panel=element("details");panel.append(element("summary","Contract term and renewal follow-up"),element("p",temporal.scope));for(const row of temporal.findings){panel.append(element("h4",row.contract_identifier+" — "+row.kind+" "+row.date),element("p",row.status+" — "+row.qualification),element("p",row.clause.quote),support.link(row.clause.source_id,row.clause.locator,row.clause.quote),element("p",row.followup));}$("details").append(panel);}
 if(ledger.portable_history_warning)$("details").append(element("p",ledger.portable_history_warning));
 const delivery=ledger.delivery_register||{};if(delivery.rows?.length){const panel=element("details");panel.open=true;panel.append(element("summary","Custodian-specific reported delivery register"),element("p",delivery.scope),element("p",delivery.receipt_lead_count+" exact reported receipt lead groups; not confirmed deliveries."));for(const row of delivery.rows.slice(0,60)){const block=element("div");block.append(element("p","Version "+row.version+" · "+row.kind+" · "+(row.custodian||"custodian unknown")+" · "+(row.request_ref||"request unknown")+" · "+(row.date||"date unknown")+" "+row.timezone),element("p",row.qualification+" · Basis: "+(row.basis||"not supplied")),element("p",row.files.map(x=>x.path).join(", ")));panel.append(block);}panel.append(element("p","Full historical and current register in workbook and ledger."));$("details").append(panel);}
 const history=ledger.portable_continuation||{};if(history.files){const panel=element("details");panel.open=true;panel.append(element("summary","Saved matter continuation — historical comparison"),element("p","Prior version "+history.prior_version+"; saved "+history.prior_saved_at+(history.prior_cutoff?" · cutoff "+history.prior_cutoff:"")),element("p",history.scope));for(const row of history.files.slice(0,80))panel.append(element("p",row.path+" — "+row.status));panel.append(element("h4","Prior request-anchor observations"));for(const row of history.anchors.slice(0,40)){const block=element("div");block.append(element("p",row.source_id+" · "+row.locator+" · item "+row.marker+" — "+row.status),element("p","Prior labels: "+row.prior_labels.join("; ")+" · Current labels: "+row.current_labels.join("; ")));panel.append(block);}if(history.older_versions?.length)panel.append(element("p",history.older_versions.length+" earlier version comparisons retained in workbook and ledger."));panel.append(element("p","Full comparison in evidence workbook and ledger; historical references are not current citations."));$("details").append(panel);}
 const matter=ledger.matter_context||{};if(matter.fields){const panel=element("details");panel.append(element("summary","Matter details (user supplied)"),element("p",matter.scope||"Unverified context, not documentary evidence."));for(const [label,value] of Object.entries(matter.fields))panel.append(element("h4",label.replaceAll("_"," ")),element("p",value));$("details").append(panel);}
 const revision=ledger.revision_review||{};if(revision.parent_id){const panel=element("details");panel.open=true;panel.append(element("summary","Supplemental production comparison"),element("p",revision.inherited_file_count+" prior files carried forward; "+revision.added_files.length+" new indexed files. "+revision.scope));for(const row of revision.changes.slice(0,30)){const note=element("p");note.append(element("strong",row.requested),document.createTextNode(" — "+row.old_status+" → "+row.new_status+" "));support.append(note,row.new_citations);panel.append(note);}if(!revision.changes.length)panel.append(element("p","No changed labels extracted from uniquely matching request wording; verify original records."));const anchored=revision.anchor_comparison||{};if(anchored.items){panel.append(element("h4","Original request anchor change log"),element("p",anchored.scope),element("p",Object.entries(anchored.counts||{}).map(([k,v])=>k+": "+v).join("; ")||"No comparable numbered anchors."));if(!anchored.prior_inventory_available)panel.append(element("p","Prior request inventory unavailable; comparison is limited."));for(const row of anchored.items.slice(0,40)){const note=element("p");note.append(element("strong",row.comparison+" · Item "+row.marker),document.createTextNode(" — "+row.requested+" "),support.link(row.source_id,row.locator,""),element("br"),document.createTextNode("Prior mapped labels: "+((row.prior||{}).labels||[]).join("; ")+" · Current mapped labels: "+((row.current||{}).labels||[]).join("; ")));for(const ref of (row.current||{}).checked_candidates||[])note.append(document.createTextNode(" "),support.link(ref.source_id,ref.locator,""));panel.append(note);}if(anchored.items.length>40)panel.append(element("p","Full change log in workbook and ledger."));} $("details").append(panel);}
 const cov=ledger.report_coverage||{};const details=element("details"),summary=element("summary","Evidence coverage and verification");details.open=!!(cov.not_considered_files||cov.partial_or_flagged_files);details.append(summary,element("p",(cov.not_considered_files||0)+" files not considered; "+(cov.partial_or_flagged_files||0)+" flagged or partial. "+(cov.scope_note||"Download the complete evidence ledger for detailed citations and coverage.")));
 const exceptions=(cov.documents||[]).filter(d=>d.included_unit_count===0||d.status==="PARTIAL OR FLAGGED EXTRACTION"||(d.not_in_final_selected_original_evidence||[]).length);
 for(const row of exceptions.slice(0,100)){const block=element("div");block.append(element("strong",row.file+" — "+(row.included_unit_count===0?"not considered":row.extraction_status||"review required")));
  if(row.reason_if_not_considered)block.append(element("p",row.reason_if_not_considered));
  for(const loc of (row.excluded_or_unprocessed_locators||[]).slice(0,30))block.append(element("p",loc+" — excluded or unprocessed"));
  for(const flag of (row.review_flags||[]).slice(0,30))block.append(element("p",flag.locator+" — "+flag.reason+"; text included: "+(ledger.local_only_review?flag.text_in_local_review:flag.text_in_completed_batch)));
  if((row.not_in_final_selected_original_evidence||[]).length)block.append(element("p",row.not_in_final_selected_original_evidence.length+" extracted units not included in final selected original evidence."));
  details.append(block);
 }
 if(exceptions.length>100)details.append(element("p",(exceptions.length-100)+" additional file entries in the evidence ledger."));
 $("details").append(details);
}
function openDemo(){
 if(document.getElementById("demo-report").childElementCount)return;
 const ledger=__DEMO_JSON__;renderLedger(ledger,"demo-");
 const target=document.getElementById("demo-sources");target.append(element("h3","Inspect the fictional source records"));
 for(const record of ledger.fictional_source_records||[]){const panel=element("details"),source=element("pre",record.lines.map((line,i)=>(record.locators?.[i]||i+1)+"  "+line).join("\n"));source.className="original-record";panel.append(element("summary",record.file),source);target.append(panel);}
}
async function showReport(){
 const selected=job;try{const ledger=await api("/ai/result",{job_id:selected});if(job!==selected)return;$("report-card").hidden=false;
 const scope=ledger.global_report_candidate?(ledger.strict_extraction_coverage_gate===false?"Report generated from available evidence; some files or portions were excluded or flagged. Do not treat it as exhaustive.":"Report generated from supplied records. Completeness has not been independently verified."):(ledger.limited_cross_group_draft||{}).report?"This is a limited review of "+((ledger.limited_cross_group_draft||{}).coverage||{}).selected_units+" of "+((ledger.limited_cross_group_draft||{}).coverage||{}).total_units+" evidence units. Any missing or not-produced language refers only to the selected evidence, not the entire production." :ledger.batch_only_review?"All-batch reading: "+ledger.batch_only_review.reported_batches+" of "+ledger.batch_only_review.planned_batches+" batches reported; "+ledger.batch_only_review.reported_units+" of "+ledger.batch_only_review.production_units+" extracted units in successfully reported batches. No final synthesis or global absence conclusion.":"Only batch-local findings are available; no consolidated conclusion.";
 $("report-summary").textContent=scope+" Review original sources before relying on findings."+(ledger.focused_report_review?" This is a focused display. Full summaries and reconciliation are in the evidence workbook.":"");step(3);renderLedger(ledger);$("report-card").scrollIntoView({behavior:"smooth"});
 }catch(e){fail(e.message)}
}
async function download(kind){
 try{const r=await fetch("/ai/export",{method:"POST",headers:{"Content-Type":"application/json","X-LexAudit-Token":token},body:JSON.stringify({job_id:job,format:kind})});if(!r.ok)throw Error("Export unavailable. Try the evidence ledger.");const url=URL.createObjectURL(await r.blob()),a=element("a");a.href=url;a.download=kind==="xlsx"?"ProRec-evidence-workbook.xlsx":kind==="html"?"ProRec-clickable-verification.html":"ProRec-investigative-draft."+kind;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){fail(e.message)}
}
$("word").onclick=()=>download("docx");$("pdf").onclick=()=>download("pdf");$("xlsx").onclick=()=>download("xlsx");$("html").onclick=()=>download("html");
$("ledger").onclick=async()=>{try{const value=await api("/ai/result",{job_id:job});const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"})),a=element("a");a.href=url;a.download="ProRec-evidence-ledger.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){fail(e.message)}};
async function saveMatterIndex(){try{const value=await api("/guided/matter-index",{job_id:job});const url=URL.createObjectURL(new Blob([JSON.stringify(value)],{type:"application/json"})),a=element("a");a.href=url;a.download="ProRec-matter-index-v"+value.version+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){fail(e.message)}}
$("save-index").onclick=saveMatterIndex;$("save-index-review").onclick=saveMatterIndex;
function resumeLabel(j){
 const state=j.ai_state==="running"?"AI analysis running":j.ai_state==="complete"?"Report ready":j.ai_state==="failed"?"AI analysis did not complete":
  j.state==="uploading"?(j.upload_in_progress?"Upload in progress":j.staged_ready?"Uploads ready for extraction":"Unfinished upload"):
  j.state==="queued"?"Extraction queued":j.state==="ingesting"?"Extracting records":j.state==="reporting"?"Building extraction review":j.state==="complete"?"Ready for AI":j.state==="failed"?"Extraction needs review":j.state;
 return (j.parent_revision?"Supplemental · ":"Original · ")+state+" · "+j.files+" files · "+j.id;
}
$("resume-load").onclick=async()=>{
 clearError();$("resume").hidden=false;
 try{const jobs=await api("/guided/jobs",{});$("resume-jobs").replaceChildren();
 for(const j of jobs)$("resume-jobs").append(new Option(resumeLabel(j),j.id));
 $("resume-use").disabled=!jobs.length;$("resume-status").textContent=jobs.length?"Select any investigation in this session; continuing an active run does not start another AI call.":"No investigations remain in this browser session.";
 }catch(e){fail("Unable to list investigations: "+e.message);}
};
$("resume-use").onclick=async()=>{
 if(busy){fail("Wait for the current upload or extraction before switching investigations.");return;}
 const chosen=$("resume-jobs").value;if(!chosen)return;job=chosen;sessionStorage.setItem("prorec-guided-job",job);await resumeJob();
};
async function resumeJob(){
 const selected=job;pollGeneration++;prepared=null;focusPrepared=null;batchPrepared=null;staged=false;revisionParent=null;clearError();
 $("report-card").hidden=true;$("local-card").hidden=true;localSelection=null;$("local-review-open").hidden=true;$("plan").hidden=true;$("review-card").hidden=true;$("role-review").replaceChildren();$("analysis-status").textContent="";$("check-status").hidden=true;$("add-more-review").hidden=true;$("secret").value="";$("consent").checked=false;updateRun();
 try{
  const s=await api("/status/"+selected);if(job!==selected)return;
  if(["queued","ingesting","reporting"].includes(s.state)){
   busy=true;$("upload-card").hidden=true;$("resume").hidden=true;await monitorExtraction();return;
  }
  if(s.state==="uploading"){
   const meta=s.resume||{};revisionParent=meta.parent_revision||null;
   $("upload-card").hidden=false;$("upload-heading").textContent="1. Resume staged upload";
   $("start").hidden=false;$("cancel-supplement").hidden=true;lockUpload(true);busy=false;
   $("discard").hidden=!!meta.upload_in_progress;$("start").disabled=!meta.staged_ready||!!meta.upload_in_progress;
   staged=!meta.upload_in_progress;
   if(meta.upload_in_progress){$("upload-status").textContent="An upload is still in progress. Wait or return to the original tab; then select this investigation again. No files were discarded.";return;}
   const rejects=Object.entries(meta.rejected_uploads||{}).map(([name,reason])=>name+": "+reason);
   $("file-total").textContent=(s.files||[]).length+" accepted files retained in this session.";
   if(meta.staged_ready){$("start").textContent=rejects.length?"Continue without "+rejects.length+" rejected file"+(rejects.length===1?"":"s"):"Start extraction using retained uploads";$("upload-status").textContent=(rejects.length?"Excluded uploads: "+rejects.join("; ")+". ":"")+"Your categorized uploads are retained. Click to start extraction; no files will be uploaded again.";}
   else{$("start").textContent="Unfinished upload";$("upload-status").textContent="The upload stopped before categories were confirmed. Accepted files are retained, but extraction cannot start safely. Discard this unfinished attempt only if you choose to start again.";}
   step(1);return;
  }
  if(s.state!=="complete"&&s.state!=="failed")throw Error("This investigation is no longer resumable.");
  busy=false;$("upload-card").hidden=true;$("review-card").hidden=false;$("resume").hidden=true;
  let ai;try{ai=await api("/ai/status",{job_id:selected})}catch(e){if(s.state==="failed"){await loadInventory();return;}throw e;}
  if(job!==selected)return;
  if(ai.state==="complete"){await showReport();return;}
  if(ai.state==="running"){await monitorAI();return;}
  if(ai.state==="failed"){step(2);$("review-summary").textContent="Extraction retained. The AI analysis did not complete; no automatic retry. Check provider usage and result status before authorizing another run.";$("check-status").hidden=false;return;}
  await loadInventory();
 }catch(e){
  if(job!==selected)return;busy=false;
  if(e.status===403||e.status===404||/Unknown investigation in this session|no longer resumable/i.test(e.message)){sessionStorage.removeItem("prorec-guided-job");job=null;lockUpload(false);$("upload-card").hidden=false;}
  fail("Unable to resume: "+e.message+". Check the investigations list before starting or uploading again.");
 }
}
$("delete").onclick=async()=>{if(!confirm("Delete all local temporary records and reports for this session? Download reports first."))return;try{await api("/session/delete",{confirm_delete:true});sessionStorage.removeItem("prorec-guided-job");window.location.reload();}catch(e){fail(e.message);}};
const prior=sessionStorage.getItem("prorec-guided-job");if(prior){job=prior;resumeJob();}
</script></body></html>'''

def demo_json():
    from fictional_demo import demo_ledger
    return json.dumps(demo_ledger(),ensure_ascii=True).replace("<","\\u003c").replace("&","\\u0026")

def guided_html(token,build_caption="Experimental alpha"):
    from source_ui import SOURCE_UI_JS
    from html import escape
    return PAGE.replace("__TOKEN__",json.dumps(token)).replace("__DEMO_JSON__",demo_json()).replace("__SOURCE_UI_JS__",SOURCE_UI_JS).replace("__BUILD_CAPTION__",escape(build_caption))

def static_demo_html():
    """GitHub Pages portfolio demo; same curated data and renderer, no backend."""
    css=PAGE.split("<style>",1)[1].split("</style>",1)[0]
    markup=PAGE.split('<div id="demo"',1)[1].split('<div class="steps">',1)[0]
    markup=('<div id="demo"'+markup).replace(' class="card" hidden',' class="card"',1)
    markup=markup.replace('href="/demo/export/docx"', 'href="demo/ProRec_Illustrative_Investigation.docx"').replace('href="/demo/export/pdf"', 'href="demo/ProRec_Illustrative_Investigation.pdf"').replace('href="/demo/export/xlsx"', 'href="demo/ProRec_Illustrative_Investigation.xlsx"').replace('href="/demo/export/html"', 'href="demo/ProRec_Illustrative_Verification.html"').replace('<button id="demo-close" class="secondary">Close example</button>','<a class="action-link secondary-link" href="https://prorec.onrender.com/guided">Open guided application</a>')
    benchmark='<details class="card"><summary><strong>Try the separate fictional benchmark (optional)</strong></summary><p>Download 24 mixed-format fictional records and a separate manual review rubric. These are independent of the 26-record curated example. Unzip and upload each labeled group; live AI requires explicit consent and may incur costs.</p><div class="choice"><a class="action-link secondary-link" href="demo/ProRec_Fictional_24_Records.zip" download>Download fictional evidence ZIP</a><a class="action-link secondary-link" href="demo/ProRec_Fictional_24_Reviewer.xlsx" download>Download separate reviewer workbook</a></div><p class="muted">Never upload the reviewer workbook to AI. It is for independent scoring only.</p></details>'
    markup=markup.replace('<nav class="choice demo-nav">',benchmark+'<nav class="choice demo-nav">',1)
    js=PAGE.split("function element(tag,text)",1)[1].split("async function showReport()",1)[0]
    from source_ui import SOURCE_UI_JS
    js=(SOURCE_UI_JS+"\nfunction element(tag,text)"+js).replace("__DEMO_JSON__",demo_json())
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ProRec | Interactive portfolio demonstration</title><style>"""+css+"""</style></head><body><header><strong>ProRec</strong><a href="https://github.com/sophiesqr/ProRec">View GitHub repository</a></header><main><p class="eyebrow">Legal AI engineering portfolio • interactive demo</p><h1>Follow the evidence.</h1><p>Explore a public records investigation from request to source-cited follow-up. All records and analyses are fictional.</p><div class="steps"><div class="step done">1 · Upload categorized records</div><div class="step done">2 · Extract, reconcile and investigate</div><div class="step done">3 · Review and export</div></div>"""+markup+"""<p class="muted">Experimental alpha. Independent source and legal review required.</p></main><script>"""+js+"""openDemo();</script></body></html>"""
