
import os
import time
import secrets
import shutil
import tempfile
import threading
import subprocess
import sqlite3
import sys
import re

from pathlib import Path
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

os.environ["OMP_THREAD_LIMIT"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ.setdefault("PROREC_OCR_MODE", "screening")

import prorec_app_v393 as prorec

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "10000"))
HOST = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
ORIGIN = "https://" + HOST

SESSION_TTL = max(900,min(7200,int(os.environ.get("PROREC_SESSION_TTL_SECONDS","3600"))))
MAX_UPLOAD = 350 * 1024 * 1024
MAX_TOTAL = 350 * 1024 * 1024
MAX_ACTIVE_WORKSPACES = 4
MAX_SESSIONS = 32
MAX_REQUEST_SECONDS_IDLE = 60

sessions = {}
lock = threading.RLock()
analysis_slot = threading.BoundedSemaphore(1)
from execution_guard import ExecutionGuard,AllowanceExhausted
ai_guard = ExecutionGuard(int(os.environ.get("PROREC_AI_RUN_ALLOWANCE","0")))
ai_slot = threading.BoundedSemaphore(1)
source_view_slot=threading.BoundedSemaphore(1)

UPLOAD_FORMAT_ERRORS=frozenset({
    "File does not have a PDF header","Invalid Office archive",
    "Office file does not match its extension","Office archive exceeds expansion limit",
    "Email headers not recognized","Unsupported mixed-format file"
})

def release_info():
    sha=os.environ.get("RENDER_GIT_COMMIT","")
    return {"commit":sha.lower() if re.fullmatch(r"[a-fA-F0-9]{7,40}",sha) else None,
            "session_idle_seconds":SESSION_TTL,"service":"ProRec experimental alpha"}

def release_caption():
    info=release_info()
    return ("Build "+info["commit"][:12] if info["commit"] else "Build identifier unavailable")+f" · Temporary session idle limit {info['session_idle_seconds']//60} min"

WORKFLOW = """
<section aria-label="ProRec investigative workflow" style="max-width:980px;margin:20px auto;padding:20px;border:1px solid #94a3b8;border-radius:12px"><h2>Public records investigation workflow</h2><p>From requests and productions to source-cited investigative findings.</p><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 01</small><h3 style="margin:6px 0">Upload requests, productions & correspondence</h3><p style="margin:0">Original and supplemental requests, produced records, agency responses and related correspondence.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 02</small><h3 style="margin:6px 0">Validate, extract & OCR</h3><p style="margin:0">Validate files; extract native text and structured data; OCR scanned PDFs; flag extraction failures.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 03</small><h3 style="margin:6px 0">Classify records & label contents</h3><p style="margin:0">Identify document type, headings, key contents, parties, dates and reference identifiers; index source evidence.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 04</small><h3 style="margin:6px 0">Analyze request scope & production coverage</h3><p style="margin:0">Identify request items, requested date ranges and record categories; inventory potentially responsive records and agency statements.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 05</small><h3 style="margin:6px 0">Cross-reference requests against productions</h3><p style="margin:0">Screen each request for related records, apparent partial coverage, no responsive record identified, and unresolved dispositions.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 06</small><h3 style="margin:6px 0">Identify gaps, inconsistencies & potential missing records</h3><p style="margin:0">Flag missing pages or execution details, earlier versions, conflicting dates or amounts, and references suggesting additional records may exist.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 07</small><h3 style="margin:6px 0">Louisiana Public Records Law compliance</h3><p style="margin:0">Analyze whether the custodian complied with Louisiana public records statutes.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 08</small><h3 style="margin:6px 0">Recommend supplemental requests</h3><p style="margin:0">Group investigative leads, prioritize follow-ups and draft proposed request language with supporting citations.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 09</small><h3 style="margin:6px 0">Verify evidence & draft investigative report</h3><p style="margin:0">Compile executive summary, inventory, request-by-request assessment, discrepancies, follow-ups, source citations and limitations for human review.</p></div><div aria-hidden="true" style="text-align:center;font-size:24px;line-height:1.4">↓</div><div style="border:1px solid #94a3b8;border-radius:8px;padding:14px"><small>STEP 10</small><h3 style="margin:6px 0">Reassess supplemental productions</h3><p style="margin:0">Compare cumulative snapshots where available; identify new evidence and unresolved requests without automatically closing them.</p></div><p>↺ Repeat with supplemental records. Screening results require human verification; a missing match does not establish withholding. Cumulative comparison requires categorized case snapshots.</p><p><a href="https://github.com/sophiesqr/ProRec" target="_blank" rel="noopener noreferrer">Explore the architecture on GitHub</a></p></section>
"""

AI_PREPARATION = '<section id="ai-preparation" style="max-width:980px;margin:20px auto;padding:20px;border:1px solid #94a3b8;border-radius:12px"><h2>AI investigation preparation</h2><p>Prepare a completed investigation for AI analysis. This preview makes no external AI calls.</p><label>Finished extraction attempt <select id="ai-job"><option value="">Select investigation</option></select></label> <button id="ai-refresh" type="button">Refresh investigations</button> <button id="ai-load" type="button">Load document inventory</button><div id="ai-docs"></div><button id="ai-plan" type="button" disabled>Prepare analysis</button><div><label>Operator credential <input id="ai-secret" type="password" autocomplete="off"></label><label><input id="ai-consent" type="checkbox"> I authorize sending selected public, non-sensitive evidence to Dify and possible charges.</label><button id="ai-run" type="button" disabled>Run authorized AI analysis</button> <button id="ai-download" type="button">Download AI evidence ledger</button></div><button id="ai-view" type="button">View AI report</button> <button id="session-delete" type="button">Delete all local session files</button> <button id="ai-report-download" type="button" disabled>Download draft report (.md)</button> <button id="ai-word" type="button" disabled>Download Word draft</button> <button id="ai-pdf" type="button" disabled>Download PDF draft</button> <button id="ai-xlsx" type="button" disabled>Download evidence workbook</button> <button id="ai-html" type="button" disabled>Download clickable verification report</button><div id="ai-progress" role="status"></div><progress id="ai-bar" max="1" value="0" hidden></progress><article id="ai-report" style="overflow-wrap:anywhere"></article><pre id="ai-result" style="white-space:pre-wrap"></pre><details style="margin-top:20px"><summary>Louisiana statutory timing calculator</summary><p>Conditional arithmetic only. Verify applicable law, trigger date and complete holiday calendar.</p><label>Provision <select id="la-rule"><option>44:32(D)</option><option>44:33(B)(1)</option><option>44:35(A)</option></select></label><label>Trigger date <input id="la-date" type="date"></label><label>Legal holidays (YYYY-MM-DD, one per line)<textarea id="la-holidays"></textarea></label><label><input id="la-verified" type="checkbox"> I verified the trigger and applicable holiday calendar.</label><button id="la-calc" type="button">Calculate conditional date</button><pre id="la-result" style="white-space:pre-wrap"></pre></details></section>\n<script>\n(function(){\nconst token=__AI_TOKEN__;\nconst el=id=>document.getElementById(id);\nlet docs=[], approved=null, draft=null, generation=0;\nconst current=(job,version)=>el("ai-job").value===job&&generation===version;\nel("la-calc").onclick=async()=>{\n try{const verified=el("la-verified").checked;const result=await call("/ai/deadline",{authority:el("la-rule").value,trigger_date:el("la-date").value,holidays:el("la-holidays").value.split(/\\s+/).filter(Boolean),calendar_verified:verified,trigger_verified:verified});el("la-result").textContent=JSON.stringify(result,null,2);}catch(e){el("la-result").textContent=e.message;}\n};\nfunction clearReport(){draft=null;el("ai-report").replaceChildren();el("ai-report-download").disabled=true;el("ai-word").disabled=true;el("ai-pdf").disabled=true;el("ai-xlsx").disabled=true;el("ai-html").disabled=true;el("ai-bar").hidden=true;el("ai-progress").textContent="";}\nfunction download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}\nfunction renderLegal(ledger,article){\n const screen=ledger.louisiana_statutory_screen;if(!screen)return;\n const h=document.createElement("h2");h.textContent="Louisiana statutory review — issue spotting only";article.append(h);\n const intro=document.createElement("p");intro.textContent=screen.scope+" "+screen.limitations;article.append(intro);\n for(const check of screen.checks){\n const details=document.createElement("details"),summary=document.createElement("summary");\n summary.textContent=check.authority+" — "+check.title+" ("+check.candidate_count+" candidates)";details.append(summary);\n const p=document.createElement("p");p.textContent=check.review_question+" | "+check.status;details.append(p);\n const a=document.createElement("a");if(/^https:\\/\\/www\\.legis\\.la\\.gov\\/legis\\/LawPrint\\.aspx\\?d=\\d+$/.test(check.url)){a.href=check.url;a.target="_blank";a.rel="noopener noreferrer";a.textContent="Official statute";details.append(a);}\n const list=document.createElement("ul");for(const loc of check.candidate_locations){const li=document.createElement("li");li.textContent=loc.source_id+" | "+loc.locator;list.append(li);}details.append(list);article.append(details);\n }\n}\n__SOURCE_UI_JS__\nfunction reportSourceSupport(ledger){const id=el("ai-job").value;const names=Object.fromEntries((ledger.manifest&&ledger.manifest.documents||[]).map(d=>[d.id,d.path]));return sourceHelper(names,(source_id,locator,quote)=>call("/ai/source",{job_id:id,source_id,locator,quote}));}\nfunction renderLayout(ledger,article){\n const visual=ledger.pdf_layout_review;if(!visual||!visual.observations.length)return;\n const support=reportSourceSupport(ledger),panel=document.createElement("details"),title=document.createElement("summary");panel.open=true;title.textContent="Visual-page review candidates ("+visual.observations.length+")";panel.append(title);\n const note=document.createElement("p");note.textContent=visual.scope;panel.append(note);\n for(const row of visual.observations.slice(0,100)){const p=document.createElement("p");p.append(document.createTextNode(row.kind+" — "+row.observation+" "),support.link(row.source_id,row.layout_locator,"","Inspect marked original "+row.locator),document.createTextNode(" "+row.qualification));panel.append(p);}\n article.append(panel);\n}\nfunction renderDiscovery(ledger,article){\n const inventory=ledger.discovery_inventory;if(!inventory)return;const support=reportSourceSupport(ledger);\n const names=Object.fromEntries((ledger.manifest&&ledger.manifest.documents||[]).map(d=>[d.id,d.path]));\n for(const [rows,title] of [[inventory.people_candidates||[],"People and roles to verify"],[inventory.signals||[],"Other evidence discovery leads"]]){\n if(!rows.length)continue;const details=document.createElement("details"),summary=document.createElement("summary");summary.textContent=title+" ("+rows.length+")";details.append(summary);\n const note=document.createElement("p");note.textContent=inventory.scope;details.append(note);\n const ul=document.createElement("ul");for(const row of rows.slice(0,200)){const li=document.createElement("li");li.append(document.createTextNode((row.name_candidate||row.kind)+" — "+row.quote+" "),support.link(row.source_id,row.locator,row.quote),document.createTextNode(" "+row.qualification));ul.append(li);}details.append(ul);\n if(rows.length>200){const p=document.createElement("p");p.textContent=(rows.length-200)+" further entries retained in the evidence ledger.";details.append(p);}article.append(details);\n }\n}\nfunction renderDraft(ledger,article,content){\n const names=Object.fromEntries((ledger.manifest&&ledger.manifest.documents||[]).map(d=>[d.id,d.path]));\n const support=reportSourceSupport(ledger);\n const display=text=>text.replace(/\\*\\*fully produced([.!])?\\*\\*/gi,"**Record identified; completeness unverified$1**").replace(/\\bFully produced based on (?:the )?supplied record identification\\./gi,"Record identified in supplied production; completeness unverified.");\n const appendText=(parent,text,source)=>support.append(parent,display(text),source);\n const splitRow=line=>{line=line.trim();if(!line.startsWith("|")||!line.endsWith("|"))return null;const cells=[];let buf="",depth=0,escaped=false;for(const ch of line.slice(1,-1)){if(escaped){buf+=ch;escaped=false;continue;}if(ch==="\\\\"){escaped=true;continue;}if(ch==="[")depth++;if(ch==="]"&&depth)depth--;if(ch==="|"&&!depth){cells.push(buf.trim());buf="";}else buf+=ch;}cells.push(buf.trim());return cells;};\n const separator=row=>row&&row.every(x=>/^:?-{3,}:?$/.test(x.replace(/\\s/g,"")));\n for(const issue of ledger.status_consistency_review||[]){const cells=splitRow(issue.row);if(cells){cells[issue.status_column]="**"+issue.display_status+"**";content=content.replace(issue.row,"| "+cells.join(" | ")+" |");}}\n const lines=content.split(/\\r?\\n/);\n for(let i=0;i<lines.length;i++){const line=lines[i].trim();if(!line||line==="END OF LEXAUDIT REPORT")continue;const header=splitRow(line);\n if(header&&i+1<lines.length&&separator(splitRow(lines[i+1]))){\n i++;const wrap=document.createElement("div");wrap.style.overflowX="auto";const table=document.createElement("table");table.style.borderCollapse="collapse";table.style.width="100%";\n const add=(cells,head)=>{const tr=document.createElement("tr"),source=!head&&header[0].toLowerCase().includes("source")?support.resolve(cells[0].replace(/[*`]/g,"")):null;for(let value of cells){const td=document.createElement(head?"th":"td");td.style.border="1px solid #cbd5e1";td.style.padding="8px";td.style.verticalAlign="top";if(head){td.style.background="#20334c";td.style.color="white";td.style.textAlign="left";if(value==="Source ID")value="Source file";}appendText(td,value,source);tr.append(td);}table.append(tr);};\n add(header,true);while(i+1<lines.length){const row=splitRow(lines[i+1]);if(!row||row.length!==header.length)break;i++;add(row,false);}wrap.append(table);article.append(wrap);continue;}\n const heading=/^#{1,6}\\s+/.test(line);const node=document.createElement(heading?"h3":"p");appendText(node,line.replace(/^#{1,6}\\s+/,""));article.append(node);\n }\n}\nfunction renderTimelines(ledger,article){\n const timelines=ledger.event_timelines;if(!timelines)return;const support=reportSourceSupport(ledger);\n const names=Object.fromEntries((ledger.manifest&&ledger.manifest.documents||[]).map(d=>[d.id,d.path]));\n for(const [key,title] of [["underlying_events","Timeline: underlying events"],["records_investigation","Timeline: public records investigation"],["dates_for_review","Other dates requiring review"]]){\n const rows=timelines[key]||[];if(!rows.length)continue;\n const details=document.createElement("details"),summary=document.createElement("summary");summary.textContent=title+" ("+rows.length+")";details.append(summary);\n const note=document.createElement("p");note.textContent=timelines.scope;details.append(note);\n const table=document.createElement("table");table.style.width="100%";table.style.borderCollapse="collapse";const header=document.createElement("tr");\n for(const label of ["Date","Event or significance","Source context","Source"]){const th=document.createElement("th");th.textContent=label;th.style.textAlign="left";header.append(th);}table.append(header);\n for(const row of rows.slice(0,250)){const tr=document.createElement("tr");for(const [idx,val] of [row.date||row.date_text,row.event,row.context,(names[row.source_id]||row.source_id)+" · "+row.locator].entries()){const td=document.createElement("td");if(idx===3)td.append(support.link(row.source_id,row.locator,row.context||""));else td.textContent=val;td.style.verticalAlign="top";td.style.padding="6px";td.style.borderBottom="1px solid #cbd5e1";tr.append(td);}table.append(tr);}details.append(table);\n if(rows.length>250){const p=document.createElement("p");p.textContent=(rows.length-250)+" further dated entries are retained in the complete JSON ledger.";details.append(p);}article.append(details);\n }\n}\nfunction renderTemporal(ledger,article){\n const screen=ledger.temporal_obligations_screen;if(!screen||!screen.findings.length)return;const support=reportSourceSupport(ledger);\n const h=document.createElement("h2");h.textContent="Contract term and renewal follow-up";article.append(h);\n const note=document.createElement("p");note.textContent=screen.scope+" Assessment date: "+screen.as_of;article.append(note);\n for(const item of screen.findings){const title=document.createElement("h3");title.textContent=item.contract_identifier+" | "+item.kind+" "+item.date;article.append(title);\n const p=document.createElement("p");p.textContent=item.status+" — "+item.qualification;article.append(p);\n const q=document.createElement("p");q.append(document.createTextNode("Source clause: “"+item.clause.quote+"” "),support.link(item.clause.source_id,item.clause.locator,item.clause.quote));article.append(q);\n for(const candidate of item.renewal_candidates){const e=document.createElement("p");e.append(document.createTextNode("Related renewal candidate: "+candidate.heading.quote+" "),support.link(candidate.heading.source_id,candidate.heading.locator,candidate.heading.quote));article.append(e);}\n const f=document.createElement("p");f.textContent="Follow-up: "+item.followup;article.append(f);}\n}\nfunction renderCoverage(ledger,article){\n const cov=ledger.report_coverage;if(!cov)return;\n const details=document.createElement("details");details.open=cov.not_considered_files>0||cov.partial_or_flagged_files>0;\n const title=document.createElement("summary");title.textContent="Evidence coverage: "+cov.not_considered_files+" files not considered; "+cov.partial_or_flagged_files+" partially extracted or flagged";details.append(title);\n const p=document.createElement("p");p.textContent=cov.scope_note;details.append(p);\n for(const d of cov.documents){\n if(d.status==="EXTRACTED TEXT INCLUDED IN COMPLETED AI BATCHES"&&!d.not_in_final_selected_original_evidence.length)continue;\n const h=document.createElement("h4");h.textContent=d.file+" — "+d.status;details.append(h);\n const t=document.createElement("p");t.style.whiteSpace="pre-wrap";t.textContent=[d.reason_if_not_considered,d.excluded_or_unprocessed_locators.length?"Excluded or unprocessed: "+d.excluded_or_unprocessed_locators.join(", "):"",...(d.batch_issues||[]).map(x=>x.locator+" — "+x.reason),...d.review_flags.map(x=>x.locator+" — "+x.reason+"; extracted text included: "+x.text_in_completed_batch),d.not_in_final_selected_original_evidence.length?"Not in final selected original evidence: "+d.not_in_final_selected_original_evidence.join(", "):""].filter(Boolean).join("\\n");details.append(t);\n }\n article.append(details);\n}\nfunction renderGroupDraftCoverage(ledger,article){\n const limited=ledger.limited_cross_group_draft;\n const rows=limited&&limited.group_draft_coverage||[];\n if(!rows.some(x=>x.mode==="EXCERPTS ONLY"))return;\n const details=document.createElement("details"),summary=document.createElement("summary");\n details.open=true;summary.textContent="Group draft context coverage (excerpted)";details.append(summary);\n const note=document.createElement("p");note.textContent="Full group drafts are retained in the JSON ledger. Excerpts are unverified leads, not original evidence.";details.append(note);\n const list=document.createElement("ul");for(const row of rows){const li=document.createElement("li");li.textContent="Group "+row.group+" | "+row.included_lines+" of "+row.total_lines+" lines included; "+row.omitted_lines+" omitted";list.append(li);}details.append(list);article.append(details);\n}\nfunction renderRequestedIdentifiers(ledger,article){\n const limited=ledger.limited_cross_group_draft;\n const rows=limited&&limited.request_identifier_coverage||[];\n if(!rows.length)return;\n const details=document.createElement("details"),summary=document.createElement("summary");\n const gaps=rows.filter(x=>x.status!=="CANDIDATES INCLUDED").length;\n details.open=gaps>0;summary.textContent="Requested identifier coverage ("+gaps+" require review of "+rows.length+")";details.append(summary);\n const note=document.createElement("p");note.textContent="Exact matches are candidates, not proof of responsiveness or absence.";details.append(note);\n const list=document.createElement("ul");for(const row of rows){const li=document.createElement("li");li.textContent=row.identifier+" | "+row.status+" | "+row.selected_units+" of "+row.candidate_units+" exact candidate units selected";list.append(li);}details.append(list);article.append(details);\n}\nfunction renderCandidateLinks(ledger,article){\n const support=reportSourceSupport(ledger);const limited=ledger.limited_cross_group_draft;\n const links=(limited&&limited.selection_provenance||[]).filter(x=>x.linked_from);\n if(!links.length)return;\n const details=document.createElement("details"),summary=document.createElement("summary");\n summary.textContent="Candidate relationships in targeted synthesis ("+links.length+")";details.append(summary);\n const note=document.createElement("p");note.textContent="Shared identifiers are retrieval leads, not verified factual relationships.";details.append(note);\n const list=document.createElement("ul");for(const link of links){const li=document.createElement("li");li.append(support.link(link.linked_from.source_id,link.linked_from.locator),document.createTextNode(" → "),support.link(link.source.source_id,link.source.locator),document.createTextNode(" | "+link.shared_identifier+" | hop "+link.hops));list.append(li);}details.append(list);article.append(details);\n}\nfunction renderCitationReview(ledger,article){\n const support=reportSourceSupport(ledger);const limited=ledger.limited_cross_group_draft;\n const review=ledger.global_report_candidate?ledger.citation_review:limited&&limited.report?limited.citation_review:ledger.fallback_citation_review;\n if(!review)return;\n const details=document.createElement("details");details.open=review.status==="REVIEW REQUIRED";\n const header=document.createElement("summary");header.textContent="Citation locator review: "+review.status+" ("+review.unresolved+" unresolved of "+review.count+")";details.append(header);\n const p=document.createElement("p");p.textContent=review.limitation||"Locator checks do not establish factual accuracy.";details.append(p);\n const list=document.createElement("ul");for(const ref of review.references){const li=document.createElement("li");li.append(document.createTextNode(ref.batch?"Batch "+ref.batch+" | ":""),support.link(ref.source_id,ref.locator),document.createTextNode(" | "+ref.status));list.append(li);}details.append(list);\n article.append(details);\n}\nfunction renderReport(ledger){\n clearReport();const article=el("ai-report");\n const heading=document.createElement("h2");heading.textContent="AI investigative draft — independent verification required";article.append(heading);\n const notice=document.createElement("p");notice.textContent=ledger.global_status+" | Citation locator checks do not establish factual or legal correctness."+(ledger.focused_report_review?" Focused report: download the evidence workbook for complete detailed summaries and reconciliation.":"");article.append(notice);renderLayout(ledger,article);renderDiscovery(ledger,article);renderTimelines(ledger,article);renderTemporal(ledger,article);renderCoverage(ledger,article);renderGroupDraftCoverage(ledger,article);renderRequestedIdentifiers(ledger,article);renderCandidateLinks(ledger,article);renderCitationReview(ledger,article);renderLegal(ledger,article);\n const limited=ledger.limited_cross_group_draft;\n if(typeof ledger.global_report_candidate!=="string"&&limited&&typeof limited.report==="string"){\n const p=document.createElement("p");p.textContent="LIMITED CROSS-GROUP DRAFT: "+limited.coverage.selected_units+" of "+limited.coverage.total_units+" production evidence units selected. Not global findings. Do not rely on absence or fulfillment conclusions.";article.append(p);\n renderDraft(ledger,article,ledger.focused_display_draft||limited.report);enableExports();return;}\n if(typeof ledger.global_report_candidate!=="string"){renderDraft(ledger,article,ledger.focused_display_draft||ledger.fallback_report||"No consolidated draft available. Download the evidence ledger for batch findings and limitations.");if(ledger.fallback_report)enableExports();return;}\n draft=(ledger.focused_display_draft||ledger.global_report_candidate).replace(/\\*\\*fully produced([.!])?\\*\\*/gi,"**Record identified; completeness unverified$1**").replace(/\\bFully produced based on (?:the )?supplied record identification\\./gi,"Record identified in the supplied production; completeness unverified.");\n renderDraft(ledger,article,draft);\n enableExports();\n}\nel("session-delete").onclick=async()=>{\n if(!confirm("Permanently delete all uploaded records, reports and temporary files in this browser session? Download anything you want to keep first. This does not delete records held by external AI providers."))return;\n el("session-delete").disabled=true;\n try{const result=await call("/session/delete",{confirm_delete:true});if(result.deleted)window.location.reload();else throw Error("Deletion not confirmed.");}\n catch(e){el("ai-result").textContent=e.message;el("session-delete").disabled=false;}\n};\nel("ai-view").onclick=async()=>{const job=el("ai-job").value,version=generation;try{const ledger=await call("/ai/result",{job_id:job});if(current(job,version))renderReport(ledger);}catch(e){if(current(job,version))el("ai-result").textContent=e.message;}};\nfunction enableExports(){for(const id of ["ai-report-download","ai-word","ai-pdf","ai-xlsx","ai-html"])el(id).disabled=false;}\nasync function exportDraft(kind){\n try{\n const r=await fetch("/ai/export",{method:"POST",headers:{"Content-Type":"application/json","X-LexAudit-Token":token},body:JSON.stringify({job_id:el("ai-job").value,format:kind})});\n if(!r.ok){const error=await r.json();throw Error(error.error||"Export failed");}\n const url=URL.createObjectURL(await r.blob());const a=document.createElement("a");a.href=url;a.download=kind==="html"?"ProRec-clickable-verification.html":"prorec-ai-draft."+kind;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);\n }catch(e){el("ai-result").textContent=e.message;}\n}\nel("ai-report-download").onclick=()=>exportDraft("md");\nel("ai-word").onclick=()=>exportDraft("docx");\nel("ai-pdf").onclick=()=>exportDraft("pdf");\nel("ai-xlsx").onclick=()=>exportDraft("xlsx");\nel("ai-html").onclick=()=>exportDraft("html");\nasync function call(path,payload){\n const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-LexAudit-Token":token},body:JSON.stringify(payload)});\n const data=await r.json(); if(!r.ok){const e=Error(data.error||"Preparation failed");e.status=r.status;e.code=data.code;e.remaining_calls=data.remaining_calls;e.requested_calls=data.requested_calls;e.external_calls_made=data.external_calls_made;throw e;}return data;\n}\nel("ai-refresh").onclick=async()=>{\n try{\n const jobs=await call("/ai/jobs",{});\n el("ai-job").replaceChildren(new Option("Select investigation",""));\n for(const j of jobs)el("ai-job").append(new Option(j.id+" ("+j.files+" files)",j.id));\n el("ai-job").oninput();\n el("ai-result").textContent=jobs.length?"Select a completed investigation.":"Complete extraction first, then refresh.";\n }catch(e){el("ai-result").textContent=e.message;}\n};\nel("ai-load").onclick=async()=>{\n const job=el("ai-job").value,version=++generation;approved=null;docs=[];el("ai-run").disabled=true;el("ai-plan").disabled=true;el("ai-docs").replaceChildren();el("ai-result").textContent="Loading...";\n try{\n const loaded=await call("/ai/inventory",{job_id:job});if(!current(job,version))return;docs=loaded;\n for(const d of docs){\n const row=document.createElement("div"),label=document.createElement("label"),select=document.createElement("select");\n label.textContent=d.path+" ("+d.status+", "+d.eligible_units+" evidence units) ";\n for(const [value,name] of [["","Select role"],["request","Records request"],["production","Production or correspondence"]]){\n const option=document.createElement("option");option.value=value;option.textContent=name;select.append(option);\n }\n if(d.suggested_role==="request"||d.suggested_role==="production")select.value=d.suggested_role;\n label.append(select);row.append(label);el("ai-docs").append(row);\n }\n el("ai-plan").disabled=!docs.length;el("ai-result").textContent="Verify the suggested role for each document, or choose a role if none is available.";\n }catch(e){if(current(job,version))el("ai-result").textContent=e.message;}\n};\nel("ai-plan").onclick=async()=>{\n const roles=Array.from(el("ai-docs").querySelectorAll("select")).map(s=>s.value);\n if(roles.some(r=>!r)){el("ai-result").textContent="Assign every document a role first.";return;}\n const job=el("ai-job").value,version=++generation;\n const selection={job_id:job,request_ids:docs.filter((d,i)=>roles[i]==="request").map(d=>d.id),production_ids:docs.filter((d,i)=>roles[i]==="production").map(d=>d.id)};\n approved=null;el("ai-run").disabled=true;el("ai-plan").disabled=true;\n try{\n const result=await call("/ai/preflight",selection);if(!current(job,version))return;\n approved={...selection,approved_calls:result.maximum_planned_workflow_calls};\n el("ai-run").disabled=!((result.usable_evidence_preflight??result.strict_extraction_preflight)&&result.within_batch_call_limit&&approved.approved_calls);\n el("ai-result").textContent=JSON.stringify(result,null,2);\n }catch(e){if(current(job,version))el("ai-result").textContent=e.message;}finally{if(current(job,version))el("ai-plan").disabled=false;}\n};\nel("ai-docs").onchange=()=>{generation++;approved=null;el("ai-run").disabled=true;el("ai-plan").disabled=!docs.length;};\nel("ai-run").onclick=async()=>{\n if(!approved||approved.job_id!==el("ai-job").value||!el("ai-consent").checked)return;\n if(!confirm("Authorize up to "+approved.approved_calls+" Dify workflow executions?"))return;\n const payload={...approved,operator_secret:el("ai-secret").value,consent:true};el("ai-secret").value="";el("ai-run").disabled=true;approved=null;\n el("ai-result").textContent="AI request submitted. Processing continues on the server while the service remains running; do not retry automatically.";\n try{await call("/ai/execute",payload);const poll=async()=>{try{const result=await call("/ai/status",{job_id:payload.job_id});if(el("ai-job").value!==payload.job_id)return;el("ai-result").textContent=JSON.stringify(result,null,2);el("ai-progress").textContent=result.stage||result.state;if(result.total_batches){el("ai-bar").hidden=false;el("ai-bar").max=result.total_batches;el("ai-bar").value=result.completed_batches||0;}if(result.state==="running")setTimeout(poll,3000);else if(result.state==="complete"){const ledger=await call("/ai/result",{job_id:payload.job_id});if(el("ai-job").value===payload.job_id)renderReport(ledger);}}catch(e){el("ai-result").textContent="Status unavailable. Check investigation status before retrying.";}};poll();}catch(e){if(e.status===403&&e.code==="allowance_exhausted"&&e.external_calls_made===0&&e.requested_calls===payload.approved_calls){el("ai-result").textContent=e.message+" Your indexed records remain available. "+(e.remaining_calls>0?"Open Guided ProRec and choose a limited review only if it fits the remaining calls. ":"No AI calls remain. Use the local review instead. ")+"Download prior reports before resetting or redeploying the service; temporary uploads may be lost.";}else el("ai-result").textContent=e.message+" Check result before retrying.";} \n};\nel("ai-download").onclick=async()=>{\n try{const result=await call("/ai/result",{job_id:el("ai-job").value.trim()});const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="prorec-ai-ledger.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){el("ai-result").textContent=e.message;}\n};\nel("ai-job").oninput=()=>{generation++;clearReport();approved=null;el("ai-consent").checked=false;el("ai-secret").value="";el("ai-result").textContent="";el("ai-run").disabled=true;el("ai-plan").disabled=true;el("ai-docs").replaceChildren();docs=[];};\n})();\n</script>'

from source_ui import SOURCE_UI_JS
AI_PREPARATION=AI_PREPARATION.replace("__SOURCE_UI_JS__",SOURCE_UI_JS)

NOTICE = """
<div style="background:#fff8eb;border:1px solid #d6b477;
padding:16px;margin:16px;border-radius:8px;color:#40331e">
<strong>ProRec Cloud | Experimental Public Alpha</strong>
<p>This application may produce incomplete or inaccurate results.
All findings must be independently verified against original records.
ProRec does not provide legal advice or establish legal violations.</p>
<p>Upload only public, non-sensitive records. Do not upload confidential,
privileged, sealed, or sensitive personal information.</p>
<p>Cloud defaults to searchable-first screening: use any usable embedded text layer directly; OCR only pages without usable text. Searchable image-bearing pages are flagged because image-only content may be missed. Set PROREC_OCR_MODE=comprehensive in the service environment for full image-page OCR. Cloud OCR uses reduced raster resolution; small print may require manual verification. Workspaces expire after approximately one hour of inactivity when no analysis is running. Download your reports before leaving. You can also delete all temporary session files; this does not delete any data retained by external AI providers.</p>
</div>
"""


# Cloud-only interface wording. Do not rewrite extracted evidence.
ACK = ("I understand that ProRec is experimental, results may be incomplete "
       "or inaccurate, and I must independently verify findings. "
       "I will upload only public, non-sensitive records without answer keys.")

def cloud_ui(page):
    replacements = {
        "I confirm these are entirely synthetic test records, not actual client or public records, and contain no answer keys.": ACK,
        "use only synthetic records.": "Use only public, non-sensitive records. Independent verification is required.",
        "Select input and confirm synthetic records only.": "Select input and acknowledge the experimental software notice.",
        "Select synthetic PDF files": "Select PDF files",
        "Select synthetic mixed-format files": "Select mixed-format records",
        "Upload synthetic PDF copies": "Upload public PDF copies",
        "Synthetic records investigation": "Public records investigation",
        "Synthetic development only": "Experimental software - independent verification required",
        "Synthetic testing only": "Experimental software - independent verification required",
        "synthetic testing only": "experimental software - independent verification required",
        "V3.7.6 alpha · synthetic records": "V3.9.3 Public Alpha",
        "check the launcher Terminal": "check Render service logs; a restart may require reuploading records",
        "Local • No model calls": "Cloud • Optional authorized AI",
        "LEXAUDIT · LOCAL DEVELOPMENT": "PROREC · PUBLIC ALPHA",
    }
    for old, new in replacements.items():
        page = page.replace(old, new)
    if "let jid=null,timer=null,busy=false,reportText='';" in page:
        page=cloud_retry_ui(page)
    return page


def cloud_retry_ui(page):
    """Preserve staged uploads when the shared analysis slot is occupied."""
    init="let jid=null,timer=null,busy=false,reportText='';"
    if init not in page:return page
    page=page.replace(init,init+"""let stagedStart=false;const originalStartLabel=$('start').textContent;
function waitingForSlot(message){
 busy=false;$('start').disabled=false;$('start').textContent='Retry analysis';$('reset').hidden=false;$('bar').hidden=true;
 $('state').textContent='Uploads staged';$('message').textContent='Your uploaded files are retained. Closing this tab does not stop an active investigation.';
 $('error').textContent=message;
}
async function afterStart(){
 stagedStart=false;$('start').textContent=originalStartLabel;$('reset').hidden=true;
 await poll();if(!$('bar').hidden)timer=setInterval(poll,1600);
}
async function recoverStagedStart(e){
 if(e.message.includes('Another cloud analysis is running')){waitingForSlot('Server busy. Wait and click Retry analysis; no re-upload is needed.');return;}
 // A lost response may mean the job started. Check status before allowing retry.
 try{const state=await api('/status/'+jid);
 if(state.state==='uploading'){waitingForSlot('Start did not complete. Retry analysis when ready. '+e.message);return;}
 if(['queued','ingesting','reporting','complete','failed'].includes(state.state)){await afterStart();return;}
 }catch(_){}
 $('bar').hidden=true;$('reset').hidden=false;$('error').textContent='Unable to confirm whether analysis started. Refresh the homepage before trying again. '+e.message;
}
async function retryStagedStart(){
 lock(true);$('bar').hidden=false;try{await post('/start/'+jid,{});await afterStart();}catch(e){await recoverStagedStart(e);}
}
""",1)
    marker="$('start').onclick=async()=>{if(busy)return;"
    start="await post('/start/'+jid,{});await poll();if(!$('bar').hidden)timer=setInterval(poll,1600);"
    error="catch(e){$('error').textContent=e.message;$('bar').hidden=true;if(jid)"
    reset="$('reset').onclick=()=>{"
    # Fail rather than silently render an incompatible generated workflow.
    if not all(x in page for x in (marker,start,error,reset)):raise ValueError("Cloud retry UI integration needs review")
    lock_inputs="for(const x of document.querySelectorAll('input'))x.disabled=yes;"
    if lock_inputs not in page:raise ValueError("Cloud upload control scope needs review")
    page=page.replace(lock_inputs,"for(const x of document.querySelectorAll('input'))if(!x.closest('#ai-preparation'))x.disabled=yes;",1)
    page=page.replace(marker,marker+"if(stagedStart){await retryStagedStart();return;}",1)
    page=page.replace("reportText=await r.text();","reportText=await r.text();try{sessionStorage.setItem('prorec-guided-job',jid)}catch(_){};",1)
    page=page.replace(start,"stagedStart=true;await post('/start/'+jid,{});await afterStart();",1)
    page=page.replace(error,"catch(e){if(stagedStart){await recoverStagedStart(e);return;}$('error').textContent=e.message;$('bar').hidden=true;if(jid)",1)
    page=page.replace(reset,"$('reset').onclick=async()=>{if(stagedStart){if(!confirm('Discard these staged uploads and start over?'))return;try{await post('/discard/'+jid,{});}catch(e){$('error').textContent='Could not discard staged uploads. Refresh the homepage. '+e.message;return;}stagedStart=false;$('start').textContent=originalStartLabel;}",1)
    return page

# Update generated report scope, not source quotations or evidence markers.
for module in (prorec, prorec.prev, prorec.base):
    module.SCOPE = cloud_ui(module.SCOPE)

def append_cloud_main(page,html):
    """Keep cloud controls in the generated workbench main column, not sidebar grid slots."""
    if "</main>" in page:return page.replace("</main>",html+"</main>",1)
    fallback='<div style="grid-column:2;min-width:0">'+html+"</div>"
    return page.replace("</body>",fallback+"</body>",1) if "</body>" in page else page+fallback

def prepend_cloud_main(page,html):
    import re
    marker=re.search(r"<main(?:\s[^>]*)?>",page,re.I)
    if marker:return page[:marker.end()]+html+page[marker.end():]
    return append_cloud_main(page,html)

class CloudWorkspace(prorec.base.Workspace):

    def __init__(self, root):
        super().__init__(root)

        for source in ROOT.glob("*.py"):
            target = self.root / source.name
            if not target.exists():
                shutil.copy2(source, target)

        # Cloud-only raster budget; preserve OCR coverage rules.
        engine = self.root / "ingest.py"
        code = engine.read_text(encoding="utf-8")
        old = "scale=min(2.5,3500/max(page.rect.width,page.rect.height))"
        new = "scale=min(2.5,2200/max(page.rect.width,page.rect.height),(3000000/(page.rect.width*page.rect.height))**0.5)"
        if old not in code:
            raise RuntimeError("Cloud OCR raster configuration needs review.")
        code = code.replace(old, new)
        code = code.replace("yield loc,'error','error',str(e)[:1000]", "print(f'OCR/extraction failure {loc}: {type(e).__name__}: {str(e)[:500]}', file=sys.stderr, flush=True); yield loc,'error','error',str(e)[:1000]")
        compile(code, str(engine), "exec")
        engine.write_text(code, encoding="utf-8")

    def new(self, mode, confirmed, hypothetical=False, database=None):
        if mode == "database":
            raise ValueError("Database mode is unavailable online.")
        with lock:
            with self.lock:
                for jid,job in list(self.jobs.items()):
                    if job["state"]=="discarded" and remove_workspace_files(job["folder"]):
                        del self.jobs[jid]
            active = sum(bool(s["workspace"].jobs) for s in sessions.values())
            if not self.jobs and active >= MAX_ACTIVE_WORKSPACES:
                raise ValueError("Analysis workspaces are busy. You can still explore ProRec; retry creating an investigation later.")
            if len(self.jobs) >= 5:
                raise ValueError("Cloud investigation limit reached.")
            return super().new(mode, confirmed, hypothetical, database)

    def discard(self,jid):
        # Only the base class's explicitly abandoned, unfinished uploads are eligible.
        # Recover their temporary disk quota and investigation slot immediately.
        with self.lock:
            super().discard(jid)
            job=self.jobs[jid]
            if remove_workspace_files(job["folder"]):
                del self.jobs[jid]
            else:
                job["message"]="Input abandoned; temporary cleanup will retry when creating another investigation."

    def start(self, jid):
        if not analysis_slot.acquire(blocking=False):
            raise ValueError("Another cloud analysis is running. Please retry shortly.")
        try:
            return super().start(jid)
        except Exception:
            analysis_slot.release()
            raise

    def run(self, jid):
        try:
            return super().run(jid)
        finally:
            analysis_slot.release()

    def guided_resume_summary(self, job):
        """Session-local metadata for explicit resume; no source text or secret."""
        state=job["state"]
        categories=job["folder"]/"input_categories.json"
        ready=(state=="uploading" and not job.get("uploading_file") and
               bool(job["files"]) and categories.is_file() and not categories.is_symlink())
        return {"id":job["id"],"files":len(job["files"]),"state":state,
                "ai_state":job.get("ai_status",{}).get("state","idle"),
                "parent_revision":job.get("parent_revision"),
                "staged_ready":bool(ready),"upload_in_progress":bool(job.get("uploading_file"))}

    def status(self, jid):
        result = super().status(jid)
        with self.lock:
            current=self.get(jid)
            result["resume"]=dict(self.guided_resume_summary(current),rejected_uploads=dict(current.get("rejected_uploads",{})))
        if result.get("state") == "failed":
            job = self.get(jid)
            if job["db"].is_file():
                try:
                    with sqlite3.connect(job["db"].resolve().as_uri()+"?mode=ro", uri=True, timeout=1) as db:
                        rows = db.execute("SELECT path,status,error FROM documents WHERE present=1 AND status NOT IN ('complete','review') ORDER BY path LIMIT 20").fetchall()
                    log = job["folder"] / "ingestion.log"
                    if log.is_file():
                        with log.open("rb") as f:
                            f.seek(max(0, log.stat().st_size - 16000))
                            details = [line for line in f.read().decode("utf-8", errors="replace").splitlines() if line.startswith("OCR/extraction failure ")]
                        if details:
                            result["message"] += " | Page diagnostics: " + "; ".join(details[-10:])
                    if rows:
                        result["message"] += " | Extraction failures: " + "; ".join(
                            f"{name} ({state}): {error or 'No error detail recorded'}" for name,state,error in rows
                        )
                except sqlite3.Error:
                    pass
        return result

    def stored_source_bytes(self):
        """Count unique physical source files inside this same session only."""
        seen=set();total=0
        for j in self.jobs.values():
            for name in j["files"]:
                p=j["folder"]/"records"/name
                if not p.is_file() or p.is_symlink():
                    # Missing source files are not physically stored.
                    continue
                st=p.stat();key=(st.st_dev,st.st_ino)
                if key not in seen:seen.add(key);total+=st.st_size
        return total

    def extend_revision(self,parent_id,confirmed):
        """Clone a finished, explicitly categorized run as a new staged revision.
        No prior report is changed, no uploads are re-sent, no AI calls are initiated.
        """
        import json
        import ingest
        from contextlib import closing
        if confirmed is not True:raise ValueError("Confirm public, non-sensitive records only")
        with self.lock:
            parent=self.get(parent_id)
            if parent["state"] not in ("complete","failed") or not parent["db"].is_file() or parent["mode"]!="mixed":
                raise ValueError("A finished categorized investigation with an extraction index is required")
            if parent.get("ai_status",{}).get("state")=="running":raise ValueError("Wait for active AI analysis to finish before adding records")
            category_file=parent["folder"]/"input_categories.json"
            if not category_file.is_file() or category_file.is_symlink():raise ValueError("Previous source categories unavailable")
            manifest=json.loads(category_file.read_text(encoding="utf-8"))
            roles={k:v["category"] for k,v in manifest["files"].items()}
            if manifest!=prorec.base.role_manifest(parent["folder"],roles):
                raise ValueError("Previous source inventory changed; create a fresh investigation")
            if set(roles)!=set(parent["files"]):raise ValueError("Previous file list mismatch")
            if len(roles)>=500:raise ValueError("This investigation already has the maximum number of files")
            if parent["bytes"]>=MAX_TOTAL:raise ValueError("This investigation already reaches the total file size limit")
        jid=self.new("mixed",True)
        j=self.get(jid)
        try:
            # Hard links are only within one isolated session; files remain immutable
            # because new uploads are exclusive-create and never overwrite existing files.
            for name,role in roles.items():
                src=parent["folder"]/"records"/name;dst=j["folder"]/"records"/name
                if src.is_symlink() or not src.is_file():raise ValueError("Previous source unavailable")
                try:os.link(src,dst,follow_symlinks=False)
                except OSError:
                    if self.stored_source_bytes()+src.stat().st_size>MAX_TOTAL:
                        raise ValueError("Insufficient session storage to carry forward prior sources")
                    shutil.copy2(src,dst)
                j["files"].append(name);j["bytes"]+=src.stat().st_size
                if ingest.digest(dst)!=manifest["files"][name]["sha256"]:raise ValueError("A prior source changed during revision staging")
            if j["bytes"]>MAX_TOTAL:raise ValueError("Combined sources exceed the investigation limit")
            # Copy the prior SQLite extraction, not the prior AI report. The ingestion
            # profile and content hashes decide reuse; failed/changed units are re-extracted.
            with closing(sqlite3.connect(parent["db"].resolve().as_uri()+"?mode=ro",uri=True)) as orig,closing(sqlite3.connect(j["db"])) as dup:
                orig.backup(dup)
                dup.execute("UPDATE meta SET value=? WHERE key='root'",(str((j["folder"]/"records").resolve()),))
                dup.commit()
            j["reuse_extraction"]=True;j["parent_revision"]=parent_id
            j["matter_context"]=dict(parent.get("matter_context",{}));j["share_context"]=False
            j["matter_key"]=parent.get("matter_key") or "MATTER-"+parent["id"];j["matter_version"]=parent.get("matter_version",1)+1
            # Current parent snapshot becomes the portable predecessor too.
            from matter_index import build_index
            parent_output=parent["folder"]/"ai-ledger.json"
            parent_ledger=json.loads(parent_output.read_text(encoding="utf-8")) if parent.get("ai_status",{}).get("state")=="complete" and parent_output.is_file() else None
            try:j["portable_baseline"]=build_index(parent,parent_ledger)
            except (ValueError,OSError,sqlite3.Error):
                # A bounded export can fail without preventing same-session revision.
                if parent.get("portable_baseline"):j["portable_baseline"]=parent["portable_baseline"]
                j["portable_history_warning"]="Previous version could not be included in the bounded portable index. Preserve the prior report and ledger separately; same-session revision comparison remains available."
            j["rejected_uploads"]=dict(parent.get("rejected_uploads",{}))
            (j["folder"]/"revision.json").write_text(json.dumps({"parent_id":parent_id,"inherited_files":roles,"source_sha256":{name:manifest["files"][name]["sha256"] for name in roles}},ensure_ascii=False,indent=2),encoding="utf-8")
            return {"id":jid,"parent_id":parent_id,"inherited_roles":roles,"carried_files":len(roles),"carried_bytes":j["bytes"],"ai_calls_made":0,"scope":"Combined revision retains previous sources and results. A new AI analysis requires a new authorization and may analyze earlier records again."}
        except Exception:
            self.discard(jid)
            raise

    def upload(self, jid, name, length, stream):
        with self.lock:
            total = self.stored_source_bytes()
            if length > MAX_UPLOAD or total + length > MAX_TOTAL or self.get(jid)["bytes"]+length>MAX_TOTAL:
                raise ValueError("Cloud upload limit exceeded.")
            job=self.get(jid)
            try:
                result=super().upload(jid, name, length, stream)
            except ValueError as e:
                # The base uploader has already rejected and removed the staged bytes.
                # Do not retain invalid paths, credentials, unknown results or raw file content.
                if str(e) in UPLOAD_FORMAT_ERRORS and job["state"]=="uploading":
                    if len(job.get("rejected_uploads",{}))>=500 and name not in job["rejected_uploads"]:raise ValueError("Rejected upload inventory limit reached; review selected files.") from e
                    from lexaudit_app_v320 import name_ok
                    safe=name_ok(name,Path(name).suffix.lower())
                    job.setdefault("rejected_uploads",{})[safe]=str(e)
                raise
            # A corrected file with the same name resolves the previous failed attempt.
            rejected=job.get("rejected_uploads",{})
            for old in list(rejected):
                if old.casefold()==name.casefold():rejected.pop(old)
            return result


def remove_workspace_files(root):
    """Only report deletion after the server-owned workspace is absent."""
    try:
        if root.exists():shutil.rmtree(root)
        return not root.exists()
    except OSError:
        return False


def cleanup():
    while True:
        time.sleep(60)

        with lock:
            for sid, session in list(sessions.items()):
                workspace = session["workspace"]

                with workspace.lock:
                    busy = any(
                        j["state"] in ("queued", "ingesting", "reporting")
                        or j["uploading_file"]
                        for j in workspace.jobs.values()
                    )

                expired = time.monotonic() - session["last"] > SESSION_TTL

                if expired and not busy and session["active"] == 0:
                    # Retry on a later cleanup cycle if local removal cannot be confirmed.
                    if remove_workspace_files(workspace.root):
                        del sessions[sid]


class Gateway(BaseHTTPRequestHandler):

    def setup(self):
        super().setup()
        self.connection.settimeout(MAX_REQUEST_SECONDS_IDLE)

    def log_message(self, *args):
        pass

    def reject(self, status, message):
        body = message.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def route(self, method):
        path = urlsplit(self.path).path

        if path == "/health":
            return self.reject(200, "OK")

        if not HOST or self.headers.get("Host") != HOST:
            return self.reject(403, "Invalid host.")

        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            if method != "GET" or path not in ("/","/guided","/demo/export/docx","/demo/export/pdf","/demo/export/xlsx","/demo/export/html"):
                return self.reject(403, "Cross-site requests prohibited.")
            self.headers.replace_header("Sec-Fetch-Site", "none")
    

        if self.headers.get("Origin", ORIGIN) != ORIGIN:
            return self.reject(403, "Invalid origin.")

        if method == "POST" and self.headers.get("Origin") != ORIGIN:
            return self.reject(403, "Same-origin request required.")

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.reject(400, "Invalid request length.")

        if length < 0 or length > MAX_UPLOAD:
            return self.reject(413, "Request exceeds cloud limits.")

        if self.headers.get("Transfer-Encoding"):
            return self.reject(400, "Chunked requests are unsupported.")

        # Public, immutable illustrative report only. No visitor workspace or model call.
        if method=="GET" and path in ("/demo/export/docx","/demo/export/pdf","/demo/export/xlsx","/demo/export/html"):
            from fictional_demo import demo_export
            kind=path.rsplit("/",1)[1]
            data=demo_export(kind)
            ctype={"pdf":"application/pdf","docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document","xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","html":"text/html; charset=utf-8"}[kind]
            self.send_response(200)
            self.send_header("Content-Type",ctype)
            self.send_header("Content-Disposition",'attachment; filename="ProRec_Illustrative_Verification.html"' if kind=="html" else f'attachment; filename="ProRec_Illustrative_Investigation.{kind}"')
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","public, max-age=300")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers();self.wfile.write(data);return
        if method=="GET" and path=="/version":
            import json
            body=json.dumps(release_info(),ensure_ascii=False).encode("utf-8")
            self.send_response(200);self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","no-store")
            self.end_headers();self.wfile.write(body);return
        cookies = SimpleCookie()

        try:
            cookies.load(self.headers.get("Cookie", ""))
        except Exception:
            return self.reject(400, "Invalid session cookie.")

        sid = cookies["prorec_session"].value if "prorec_session" in cookies else ""
        fresh = False

        with lock:
            session = sessions.get(sid)

            if session is None:
                if method != "GET" or path not in ("/","/guided"):
                    return self.reject(403, "Open the ProRec homepage first.")

                if len(sessions) >= MAX_SESSIONS:
                    # Reclaim only inactive empty visitor workspaces; never evict investigations.
                    empty = [(key,s) for key,s in sessions.items() if not s["active"] and not s["workspace"].jobs]
                    if not empty:
                        return self.reject(503,"Cloud capacity reached; retry later.")
                    key,victim=min(empty,key=lambda pair:pair[1]["last"])
                    if not remove_workspace_files(victim["workspace"].root):
                        return self.reject(503,"Cloud workspace cleanup pending; retry later.")
                    del sessions[key]
                sid = secrets.token_urlsafe(32)
                root = Path(tempfile.mkdtemp(prefix="prorec-cloud-"))
                try:
                    workspace = CloudWorkspace(root)
                except Exception:
                    shutil.rmtree(root,ignore_errors=True)
                    return self.reject(503,"Workspace initialization failed.")

                session = {
                    "workspace": workspace,
                    "last": time.monotonic(),
                    "active": 0,
                    "request_lock": threading.RLock()
                }

                sessions[sid] = session
                fresh = True

            session["last"] = time.monotonic()
            session["active"] += 1

        workspace = session["workspace"]
        Parent = prorec.handler(workspace)

        class CloudHandler(Parent):

            def dispatch(inner, method):
                if path=="/guided" and method=="GET":
                    from guided_ui import guided_html
                    return inner.send_data(200,guided_html(workspace.token,release_caption()).encode("utf-8"),"text/html; charset=utf-8")
                if path.startswith("/discard/") and any(j.get("ai_status",{}).get("state")=="running" for j in workspace.jobs.values()):
                    return inner.js(409,{"error":"Wait for AI analysis before discarding investigations"})
                if path not in ("/guided/jobs", "/guided/matter-context", "/guided/matter-import", "/guided/matter-index", "/guided/delivery-register", "/guided/local-review", "/guided/local-review-export", "/ai/jobs", "/ai/inventory", "/ai/preflight", "/ai/allowance", "/ai/execute", "/ai/result", "/ai/status", "/ai/deadline", "/ai/export", "/ai/source", "/ai/extend", "/session/delete"):
                    return super().dispatch(method)
                import json
                from browser_preflight import inventory, preflight
                if method != "POST" or not secrets.compare_digest(inner.headers.get("X-LexAudit-Token",""), workspace.token):
                    return inner.js(403, {"error":"Session authorization required"})
                from matter_index import MAX_INDEX_BYTES
                if not 0 < length <= (MAX_INDEX_BYTES+65536 if path=="/guided/matter-import" else 65536):
                    return inner.js(400, {"error":"Invalid request size"})
                try:
                    payload=json.loads(inner.rfile.read(length))
                    if not isinstance(payload,dict):return inner.js(400,{"error":"JSON object required"})
                    if path=="/session/delete":
                        if payload.get("confirm_delete") is not True:
                            return inner.js(400,{"error":"Explicit confirmation required to delete this session"})
                        with lock:
                            with workspace.lock:
                                busy=any(j["state"] in ("queued","ingesting","reporting") or j["uploading_file"] or j.get("ai_status",{}).get("state")=="running" for j in workspace.jobs.values())
                            if session["active"]!=1 or busy:
                                return inner.js(409,{"error":"Wait until current uploads, analysis and requests finish before deleting the session"})
                            # Session ID and token have both been authenticated. No caller-supplied path.
                            if not remove_workspace_files(workspace.root):
                                return inner.js(503,{"error":"Local session cleanup not confirmed; try again"})
                            del sessions[sid]
                            inner.clear_session_cookie=True
                        return inner.js(200,{"deleted":True,"scope":"Local temporary session files only; external provider records are not deleted"})
                    if path=="/ai/deadline":
                        from louisiana_deadlines import calculate_from_payload
                        return inner.js(200,calculate_from_payload(payload))
                    if path=="/guided/jobs":
                        with workspace.lock:
                            return inner.js(200,[workspace.guided_resume_summary(j) for j in reversed(list(workspace.jobs.values())) if j["state"]!="discarded"])
                    if path=="/ai/jobs":
                        with workspace.lock:
                            return inner.js(200,[{"id":j["id"],"files":len(j["files"]),"parent_revision":j.get("parent_revision")} for j in workspace.jobs.values() if j["state"] in ("complete","failed") and j["db"].is_file()])
                    if path=="/ai/extend":
                        return inner.js(200,workspace.extend_revision(payload.get("job_id"),payload.get("confirmed")))
                    job=workspace.get(payload["job_id"])
                    if path=="/guided/matter-import":
                        from matter_index import import_index
                        if job["mode"]!="mixed" or job["state"]!="uploading" or job["files"] or job.get("parent_revision") or job.get("context_set") or job.get("portable_baseline"):
                            raise ValueError("A fresh staged investigation is required")
                        if payload.get("public_only") is not True:raise ValueError("Confirm public, non-sensitive files")
                        baseline=import_index(payload.get("index"),payload.get("matter_key"),payload.get("same_matter"))
                        job["portable_baseline"]=baseline;job["matter_key"]=baseline["matter_key"];job["matter_version"]=baseline["version"]+1
                        job["matter_context"]=dict(baseline["context"]);job["share_context"]=False
                        return inner.js(200,{"matter_key":job["matter_key"],"prior_version":baseline["version"],"source_count":len(baseline["sources"]),"external_calls_made":0})
                    if path=="/guided/matter-context":
                        from matter_context import merge
                        if job["state"]!="uploading" or payload.get("confirmed") is not True or type(payload.get("share_context")) is not bool:
                            raise ValueError("Staged public matter context and explicit choice required")
                        # Update once, before extraction. Repeated calls cannot append notes twice.
                        if job.get("context_set"):raise ValueError("Matter context already saved")
                        job["matter_context"]=merge(job.get("matter_context"),payload.get("fields"))
                        job["share_context"]=payload["share_context"];job["context_set"]=True
                        return inner.js(200,{"saved":True,"external_calls_made":0})
                    if path=="/guided/delivery-register":
                        from delivery_register import seal
                        if job["state"]!="uploading" or job["mode"]!="mixed" or not (job["folder"]/"input_categories.json").is_file() or job.get("delivery_register_set") or payload.get("confirmed") is not True:
                            raise ValueError("Delivery notes require staged categorized public records")
                        manifest=json.loads((job["folder"]/"input_categories.json").read_text(encoding="utf-8"))["files"]
                        job["delivery_register"]=seal(payload.get("groups"),manifest);job["delivery_register_set"]=True
                        return inner.js(200,{"saved":True,"external_calls_made":0})
                    if job["state"] not in ("complete","failed") or not job["db"].is_file():
                        raise ValueError("Finished extraction attempt with an evidence database required")
                    if path=="/guided/matter-index":
                        from matter_index import build_index
                        output=job["folder"]/"ai-ledger.json"
                        if job.get("ai_status",{}).get("state")=="running":return inner.js(409,{"error":"Wait for active analysis before saving the index"})
                        prior=json.loads(output.read_text(encoding="utf-8")) if job.get("ai_status",{}).get("state")=="complete" and output.is_file() else None
                        return inner.js(200,build_index(job,prior))
                    if path in ("/guided/local-review","/guided/local-review-export"):
                        # Local screening uses no model credentials, allowance or external calls.
                        if not analysis_slot.acquire(blocking=False):
                            return inner.js(409,{"error":"Another extraction, analysis or export is running. Try the local review after it finishes."})
                        try:
                            from local_evidence_review import build
                            review=build(job["db"],payload["request_ids"],payload["production_ids"],
                                uploaded_names=job["files"],rejected_uploads=job.get("rejected_uploads",{}))
                            if job.get("matter_context"):review["matter_context"]={"fields":job["matter_context"],"scope":"User-provided context; not independently verified documentary evidence.","included_in_authorized_ai_context":False}
                            if job.get("portable_baseline"):
                                from matter_index import compare,inventory as source_inventory
                                review["portable_continuation"]=compare(job["portable_baseline"],source_inventory(job),review)
                            from delivery_register import review as review_delivery
                            delivery=review_delivery(job.get("delivery_register",[]),job.get("portable_baseline"),job.get("matter_version",1))
                            if delivery["rows"]:review["delivery_register"]=delivery
                            if path=="/guided/local-review-export":
                                from evidence_workbook import evidence_workbook
                                data=evidence_workbook(review)
                                return inner.send_data(200,data,"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                            from local_evidence_review import preview_view
                            return inner.js(200,preview_view(review))
                        finally:analysis_slot.release()
                    if path=="/ai/source":
                        from source_view import inspect_source
                        if not source_view_slot.acquire(blocking=False):
                            return inner.js(409,{"error":"Source inspector is busy; reopen the citation shortly."})
                        try:
                            try:
                                data=inspect_source(job["db"],job["folder"]/"records",payload.get("source_id"),payload.get("locator"),payload.get("quote",""))
                            except (ValueError,OSError,RuntimeError,sqlite3.Error):
                                return inner.js(400,{"error":"Cited source or locator unavailable; check the original source register and extraction coverage."})
                            return inner.js(200,data)
                        finally:source_view_slot.release()
                    if path in ("/ai/result","/ai/export"):
                        if job.get("ai_status",{}).get("state")!="complete":
                            return inner.js(409,{"error":"Completed AI analysis required"})
                        output=job["folder"]/"ai-ledger.json"
                        if not output.is_file():
                            return inner.js(404,{"error":"AI result unavailable"})
                        if path=="/ai/result":
                            return inner.send_data(200,output.read_bytes(),"application/json; charset=utf-8")
                        kind=payload.get("format")
                        types={"docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document","pdf":"application/pdf","md":"text/plain; charset=utf-8","xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","html":"text/html; charset=utf-8"}
                        if kind not in types:
                            raise ValueError("Unsupported export format")
                        if not analysis_slot.acquire(blocking=False):
                            return inner.js(409,{"error":"Extraction busy; try export after processing"})
                        try:
                            if not ai_slot.acquire(blocking=False):
                                return inner.js(409,{"error":"AI analysis busy; try export after processing"})
                            try:
                                from ai_report_export import export
                                ledger=json.loads(output.read_text(encoding="utf-8"))
                                if kind=="html":
                                    from portable_report import create_html
                                    data=create_html(ledger,job["db"],job["folder"]/"records")
                                else:data=export(ledger,kind)
                                return inner.send_data(200,data,types[kind])
                            except (ValueError,RuntimeError):
                                return inner.js(400,{"error":"Export unavailable or exceeds format limits; try Word or download the JSON ledger"})
                            finally:
                                ai_slot.release()
                        finally:
                            analysis_slot.release()
                    if path=="/ai/status":
                        return inner.js(200,job.get("ai_status",{"state":"idle"}))
                    if path=="/ai/allowance":
                        try:
                            return inner.js(200,ai_guard.availability(payload.get("operator_secret"),payload.get("approved_calls"),payload.get("consent")))
                        except ValueError as e:
                            # Invalid authority/consent never exposes process allowance.
                            return inner.js(403,{"error":str(e)})
                        finally:
                            payload.pop("operator_secret",None)
                    if path=="/ai/execute":
                        if job.get("ai_status",{}).get("state") in ("running","complete"):
                            return inner.js(409,{"error":"AI investigation already started"})
                        try:
                            ai_guard.check(payload.get("operator_secret"),payload.get("approved_calls"),payload.get("consent"))
                        except AllowanceExhausted as e:
                            return inner.js(403,e.response())
                        except ValueError as e:
                            # Guard checks the secret first; cost availability is only
                            # disclosed to a correctly authorized operator.
                            return inner.js(403,{"error":str(e)})
                        if not os.environ.get("DIFY_API_KEY") or os.environ.get("DIFY_API_URL","").rstrip("/")!="https://api.dify.ai/v1":
                            return inner.js(400,{"error":"Live AI is not configured on this service; no workflow call was made."})
                        if payload.get("mode","full")=="full" and payload.get("approved_calls",1)>1 and not os.environ.get("DIFY_SYNTHESIS_API_KEY"):
                            return inner.js(400,{"error":"Multi-batch synthesis is not configured. Choose the explicitly limited focused initial review; no workflow call was made."})
                        from guarded_investigation import execute
                        if not analysis_slot.acquire(blocking=False):
                            return inner.js(409,{"error":"Another analysis or export is running"})
                        if not ai_slot.acquire(blocking=False):
                            analysis_slot.release()
                            return inner.js(409,{"error":"AI analysis busy"})
                        # Recheck after acquiring both global slots. A competing
                        # authorized investigation may have reserved calls since
                        # the first snapshot. This known rejection starts no worker.
                        try:
                            ai_guard.check(payload.get("operator_secret"),payload.get("approved_calls"),payload.get("consent"))
                        except AllowanceExhausted as e:
                            ai_slot.release();analysis_slot.release()
                            return inner.js(403,e.response())
                        except ValueError as e:
                            ai_slot.release();analysis_slot.release()
                            return inner.js(403,{"error":str(e)})
                        output=job["folder"]/"ai-ledger.json"
                        job["ai_status"]={"state":"running","message":"Preparing and executing authorized analysis"}
                        with lock:
                            session["active"]+=1
                        def worker():
                            try:
                                revision_context=None;prior_ledger=None
                                if job.get("parent_revision"):
                                    revision_context=json.loads((job["folder"]/"revision.json").read_text(encoding="utf-8"))
                                    parent_job=workspace.get(job["parent_revision"])
                                    prior_path=parent_job["folder"]/"ai-ledger.json"
                                    if parent_job.get("ai_status",{}).get("state")=="complete" and prior_path.is_file():
                                        prior_ledger=json.loads(prior_path.read_text(encoding="utf-8"))
                                from matter_index import inventory as source_inventory
                                baseline=job.get("portable_baseline")
                                ledger=execute(job["db"],payload["request_ids"],payload["production_ids"],output,
                                    guard=ai_guard,secret=payload.get("operator_secret"),consent=payload.get("consent"),
                                    approved_calls=payload.get("approved_calls"),uploaded_names=list(job["files"]),rejected_uploads=job.get("rejected_uploads",{}),revision_context=revision_context,prior_ledger=prior_ledger,mode=payload.get("mode","full"),matter_context=job.get("matter_context"),share_context=job.get("share_context",False),continuation_index=baseline,current_sources=source_inventory(job) if baseline else None,portable_history_warning=job.get("portable_history_warning"),delivery_groups=job.get("delivery_register",[]),matter_version=job.get("matter_version",1),
                                    progress=lambda detail: job.update(ai_status={"state":"running",**detail}))
                                job["ai_status"]={"state":"complete","global_status":ledger["global_status"]}
                            except Exception:
                                job["ai_status"]={"state":"failed","message":"Analysis blocked or failed; remote outcome may be unknown. No automatic retry."}
                            finally:
                                payload.pop("operator_secret",None)
                                with lock:
                                    session["active"]-=1
                                    session["last"]=time.monotonic()
                                ai_slot.release()
                                analysis_slot.release()
                        try:
                            threading.Thread(target=worker,daemon=True).start()
                        except Exception:
                            with lock:
                                session["active"]-=1
                            ai_slot.release()
                            analysis_slot.release()
                            job["ai_status"]={"state":"failed"}
                            raise
                        return inner.js(202,{"state":"running"})
                    if path=="/ai/inventory":
                        result=inventory(job["db"])
                        category_path=job["folder"]/"input_categories.json"
                        if category_path.is_file() and not category_path.is_symlink():
                            # Suggestions come from explicit upload categories, not guessed filenames.
                            categories=json.loads(category_path.read_text(encoding="utf-8")).get("files",{})
                            for doc in result:
                                role=categories.get(doc["path"],{}).get("category")
                                if role in ("request","production","correspondence"):
                                    doc["suggested_role"]="request" if role=="request" else "production"
                        return inner.js(200,result)
                    result=preflight(job["db"],payload["request_ids"],payload["production_ids"],uploaded_names=job["files"],rejected_uploads=job.get("rejected_uploads",{}),matter_context=job.get("matter_context") if job.get("share_context") else None)
                    result["matter_context_included_in_ai_plan"]=bool(job.get("share_context") and job.get("matter_context"))
                    result["matter_context"]=dict(job.get("matter_context",{}))
                    from delivery_register import review as review_delivery
                    delivery=review_delivery(job.get("delivery_register",[]),job.get("portable_baseline"),job.get("matter_version",1))
                    if delivery["rows"]:result["delivery_register"]=delivery

                    if job.get("portable_history_warning"):result["portable_history_warning"]=job["portable_history_warning"]
                    if job.get("portable_baseline"):
                        from matter_index import compare_sources,inventory as source_inventory
                        from collections import Counter
                        prior=job["portable_baseline"];files,_=compare_sources(prior,source_inventory(job))
                        result["portable_baseline_review"]={"matter_key":prior["matter_key"],"prior_version":prior["version"],"counts":dict(Counter(r["status"] for r in files)),"files":files}

                    # Configuration availability only; never return credential values or allowance before operator authentication.
                    result["workflow_configured"]=bool(os.environ.get("DIFY_API_KEY") and os.environ.get("DIFY_API_URL","").rstrip("/")=="https://api.dify.ai/v1")
                    result["synthesis_configured"]=bool(os.environ.get("DIFY_SYNTHESIS_API_KEY"))
                    return inner.js(200,result)
                except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
                    return inner.js(400,{"error":"Unable to prepare investigation; verify document roles and extraction status"})

            def send_response(inner, code, message=None):
                super().send_response(code, message)

                if getattr(inner,"clear_session_cookie",False):
                    inner.send_header("Set-Cookie","prorec_session=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0")
                elif fresh:
                    inner.send_header(
                        "Set-Cookie",
                        "prorec_session=" + sid +
                        "; Path=/; Secure; HttpOnly; SameSite=Strict"
                    )

            def send_data(inner, status, body, ctype):
                if path in ("/", "/cases", "/review", "/reports", "/reconciliation") and ctype.startswith("text/html") and not urlsplit(self.path).query:
                    page = cloud_ui(body.decode("utf-8"))
                    if path == "/":
                        import json
                        from source_ui import SOURCE_UI_JS
                        preparation = AI_PREPARATION.replace("__AI_TOKEN__", json.dumps(workspace.token)).replace("__SOURCE_UI_JS__",SOURCE_UI_JS)
                        entry='<section style="max-width:980px;margin:16px auto;padding:16px;background:#eaf4f3;border-radius:12px"><h2>Continue to AI investigation</h2><p>Use the guided workflow to automatically prepare and resume your extracted records.</p><a href="/guided">Open guided ProRec</a> &nbsp; | &nbsp; <a href="#ai-preparation">Go to advanced AI controls</a></section>'
                        page=prepend_cloud_main(page,entry)
                        page=append_cloud_main(page,preparation+WORKFLOW)
                    from html import escape
                    page=append_cloud_main(page,NOTICE+'<p style="font-size:12px;color:#627083">'+escape(release_caption())+'</p>')
                    body = page.encode("utf-8")

                super().send_data(status, body, ctype)

        try:
            with session["request_lock"]:
                local_origin = (
                    "http://127.0.0.1:" +
                    str(self.server.server_port)
                )

                self.headers.replace_header("Host", local_origin[7:])

                if "Origin" in self.headers:
                    self.headers.replace_header("Origin", local_origin)

                original_class = self.__class__

                try:
                    self.__class__ = CloudHandler
                    self.dispatch(method)
                finally:
                    self.__class__ = original_class

        finally:
            with lock:
                session["active"] -= 1
                session["last"] = time.monotonic()


if __name__ == "__main__":
    if not HOST:
        raise RuntimeError("RENDER_EXTERNAL_HOSTNAME is required.")

    threading.Thread(target=cleanup, daemon=True).start()

    server = ThreadingHTTPServer(("0.0.0.0", PORT), Gateway)

    print("Tesseract executable:", shutil.which("tesseract") or "NOT INSTALLED", flush=True)
    print(
        f"ProRec Cloud Public Alpha running on port {PORT}",
        flush=True
    )

    server.serve_forever()
