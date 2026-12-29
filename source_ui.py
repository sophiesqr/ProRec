"""Shared browser source inspector. All page content is rendered via textContent."""
SOURCE_UI_JS=r'''
function sourceHelper(names,fetchSource){
 const reverse=new Map();for(const [id,name] of Object.entries(names)){if(reverse.has(name))reverse.set(name,null);else reverse.set(name,id);}
 const trim=s=>String(s||"").trim().replace(/^[`*\[]+|[`*\]]+$/g,"").trim();
 const resolve=s=>Object.prototype.hasOwnProperty.call(names,trim(s))?trim(s):reverse.get(trim(s));
 const escapeRE=s=>String(s).replace(/[.*+?^$${}()|[\]\\]/g,"\\$&");
 const aliases=Object.keys(names).sort((a,b)=>b.length-a.length);
 const plain=s=>aliases.reduce((t,id)=>t.split(id).join(names[id]),String(s||""));
 const keys=[...new Set([...aliases,...reverse.keys()].filter(k=>resolve(k)))].sort((a,b)=>b.length-a.length);
 const kind="(?:lines?|pages?|paragraphs?|rows?)";
 const locationPattern="(?:`?"+kind+"\\s*:?\\s*\\d+(?:/part:\\d+)?`?(?:\\s*[-–—]\\s*`?(?:"+kind+"\\s*:?\\s*)?\\d+`?)?|table\\s*:?\\s*\\d+\\s*(?:/\\s*)?rows?\\s*:?\\s*\\d+(?:\\s*[-–—]\\s*\\d+)?|sheet:[^;|\\n]+?/row:\\d+)";
 const locationSequence=locationPattern+"(?:\\s*(?:[;,]|\\band\\b)\\s*(?:"+locationPattern+"|\\d+(?:\\s*[-–—]\\s*\\d+)?(?![\\d/–—-]|\\.\\d)))*";
 const natural=keys.length?new RegExp("(?<![A-Za-z0-9_.-])(?:\\*\\*|`|\\[)?("+keys.map(escapeRE).join("|")+")(?:\\*\\*|`|\\])?\\s*(?:[,·:]|\\()\\s*("+locationSequence+")","gi"):null;
 function locatorList(value){
  const raw=String(value).replace(/`/g,"").trim();if(/^sheet:.+\/row:\d+(?:\/part:\d+)?$/.test(raw))return [raw];
  const locs=[];let prior=null;
  for(const piece of raw.split(/\s*[;,]\s*|\s+and\s+/i)){
   const clean=piece.trim(),table=clean.match(/^table\s*:?\s*(\d+)\s*(?:\/\s*)?rows?\s*:?\s*(\d+)(?:\s*[-–—]\s*(\d+))?$/i),
    m=clean.match(/^(lines?|pages?|paragraphs?|rows?)\s*:?\s*(\d+)(\/part:\d+)?(?:\s*[-–—]\s*(?:(?:lines?|pages?|paragraphs?|rows?)\s*:?\s*)?(\d+))?$/i),
    inherited=prior&&clean.match(/^(\d+)(?:\s*[-–—]\s*(\d+))?$/);
   let type,start,last,part="";
   if(table){type="table:"+table[1]+"/row";start=Number(table[2]);last=Number(table[3]||table[2]);}
   else if(m){type=m[1].toLowerCase().replace(/s$/,"");start=Number(m[2]);last=Number(m[4]||m[2]);part=m[3]||"";}
   else if(inherited){type=prior;start=Number(inherited[1]);last=Number(inherited[2]||inherited[1]);}
   else{if(clean)locs.push(clean);prior=null;continue;}
   if(!Number.isSafeInteger(start)||!Number.isSafeInteger(last)||start<1||last<start||last-start>500||locs.length+last-start+1>1000)return [];
   for(let n=start;n<=last;n++)locs.push(type+":"+n+part);prior=type;
  }return [...new Set(locs)];
 }
 function adjacentQuote(s,index){
  // Only an explicitly marked, immediately adjacent short quotation is a candidate.
  const before=s.slice(Math.max(0,index-520),index),m=before.match(/(?:“([^”\n]{3,500})”|"([^"\n]{3,500})")\s*[.,;:]?\s*\(?\s*$/);
  return m?(m[1]||m[2]):"";
 }
 function viewer(){
  let dialog=document.getElementById("prorec-source-dialog");if(dialog)return dialog;
  const sty=document.createElement("style");sty.textContent=".source-link{border:0!important;background:transparent!important;color:#205d62!important;text-decoration:underline;padding:0!important;display:inline;font:inherit!important;cursor:pointer;text-align:left}.source-link:hover{color:#12354a!important}.source-dialog{border:1px solid #9db2be;border-radius:12px;width:min(880px,95vw);max-height:92vh;padding:18px;background:white;color:#20334c}.source-dialog::backdrop{background:#20334c88}.source-dialog .source-head{display:flex;justify-content:space-between;align-items:start;gap:10px}.source-dialog .source-tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}.source-dialog input{min-width:160px;width:min(100%,440px);padding:9px;border:1px solid #b8c9d4;border-radius:5px;font:inherit}.source-dialog .source-image{width:100%;height:auto;border:1px solid #d4e0e6}.source-dialog pre{font:14px/1.5 monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f6f8;padding:12px}.source-dialog mark{background:#ffe078;color:#20334c}.source-dialog button{background:#20334c;color:white;border:0;border-radius:5px;padding:8px 11px;cursor:pointer}.source-dialog button:disabled{opacity:.4;cursor:not-allowed}";document.head.append(sty);
  dialog=document.createElement("dialog");dialog.id="prorec-source-dialog";dialog.className="source-dialog";dialog.setAttribute("aria-label","Cited source inspector");
  const head=document.createElement("div");head.className="source-head";const title=document.createElement("h3");title.dataset.role="title";const close=document.createElement("button");close.textContent="Close source";close.onclick=()=>dialog.close();head.append(title,close);
  const tools=document.createElement("div");tools.className="source-tools";const prev=document.createElement("button"),next=document.createElement("button"),find=document.createElement("button"),term=document.createElement("input");prev.textContent="Previous citation";prev.dataset.role="prev";next.textContent="Next citation";next.dataset.role="next";find.textContent="Highlight exact text";find.dataset.role="find";term.dataset.role="term";term.type="search";term.placeholder="Type exact wording from the source";term.setAttribute("aria-label","Exact text to highlight");term.maxLength=500;tools.append(prev,next,term,find);
  const status=document.createElement("p");status.dataset.role="status";status.setAttribute("role","status");const body=document.createElement("div");body.dataset.role="body";dialog.append(head,tools,status,body);document.body.append(dialog);return dialog;
 }
 async function inspect(id,locators,q){
  if(!locators.length)return;
  const d=viewer(),get=r=>d.querySelector('[data-role="'+r+'"]');let index=0;
  // Each navigation or search gets a unique ticket; late responses cannot overwrite another source.
  const ticket=Symbol();d.sourceTicket=ticket;
  get("title").textContent=names[id]||id;get("term").value=q||"";if(!d.open)d.showModal();
  let seq=0;
  async function load(){
   const version=++seq;const loc=locators[index],requestedQuote=get("term").value;get("title").textContent=(names[id]||id)+" · "+loc;get("prev").disabled=index<=0;get("next").disabled=index>=locators.length-1;get("status").textContent="Opening cited source…";get("body").replaceChildren();
   try{
    const data=await fetchSource(id,loc,requestedQuote);
    if(d.sourceTicket!==ticket||seq!==version||!d.open)return;
    get("status").textContent=(data.highlight_status||"Cited source")+(locators.length>1?" · "+(index+1)+" of "+locators.length:"")+" "+(data.scope||"");
    if(data.kind==="pdf_page"&&data.image_base64){const img=document.createElement("img");img.className="source-image";img.alt="Original PDF page "+data.page;img.src="data:image/png;base64,"+data.image_base64;get("body").append(img);}
    else if(data.kind==="extracted_unit"){const text=String(data.text||""),pre=document.createElement("pre");const quote=String(requestedQuote||"").trim();
     if(data.word_list_marker_metadata){const label=document.createElement("p");label.textContent="Word list label (derived metadata, not quoted text): "+data.word_list_marker_metadata+(data.word_section_hint_metadata?" · Section: "+data.word_section_hint_metadata:"");get("body").append(label);}
     if(data.quote_matches_extracted_text&&quote){const words=quote.split(/\s+/).map(escapeRE),r=new RegExp(words.join("\\s+"),"g");let pos=0;for(const m of text.matchAll(r)){pre.append(document.createTextNode(text.slice(pos,m.index)));const mark=document.createElement("mark");mark.textContent=m[0];pre.append(mark);pos=m.index+m[0].length;}pre.append(document.createTextNode(text.slice(pos)));}else pre.textContent=text;
     get("body").append(pre);if(data.text_truncated){const note=document.createElement("p");note.textContent="This extracted unit is excerpted; inspect the original record for complete context.";get("body").append(note);}
    }else{const note=document.createElement("p");note.textContent="The original document view is unavailable.";get("body").append(note);}
   }catch(e){if(d.sourceTicket===ticket&&seq===version)get("status").textContent="Source unavailable: "+e.message;}
  }
  get("prev").onclick=()=>{if(index>0){index--;load();}};get("next").onclick=()=>{if(index<locators.length-1){index++;load();}};get("find").onclick=()=>load();get("term").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();load();}};await load();
 }
 function link(sid,locator,quote="",label=null){
  const id=resolve(sid),locs=locatorList(locator),v=label||((id?names[id]:sid)+" · "+locator);
  if(!id||!locs.length||typeof fetchSource!=="function"){const span=document.createElement("span");span.textContent=v;return span;}
  const b=document.createElement("button");b.type="button";b.className="source-link";b.textContent=v;b.title="Inspect cited source and exact text";b.onclick=()=>inspect(id,locs,quote);return b;
 }
 function appendPlain(parent,s){
  for(const token of plain(s).split(/(\*\*[^*]+\*\*|`[^`]+`)/g)){if(!token)continue;const strong=token.startsWith("**")&&token.endsWith("**");const e=document.createElement(strong?"strong":"span");e.textContent=strong?token.slice(2,-2):token.startsWith("`")&&token.endsWith("`")?token.slice(1,-1):token;parent.append(e);}
 }
 function append(parent,value,defaultSource=null){
  const s=String(value||"");const candidates=[];
  for(const m of s.matchAll(/\[Source:\s*([^\]|]+?)\s*\\?\|\s*Locator:\s*([^\]]+)\]/gi))if(resolve(m[1]))candidates.push({start:m.index,end:m.index+m[0].length,id:resolve(m[1]),loc:m[2],quote:adjacentQuote(s,m.index)});
  if(natural){natural.lastIndex=0;for(const m of s.matchAll(natural))if(resolve(m[1])&&!candidates.some(c=>m.index<c.end&&m.index+m[0].length>c.start))candidates.push({start:m.index,end:m.index+m[0].length,id:resolve(m[1]),loc:m[2],quote:adjacentQuote(s,m.index)});}
  // In an inventory row the first cell identifies the document; standalone locators refer to that same record.
  if(defaultSource&&resolve(defaultSource)){const r=new RegExp(locationSequence,"gi");for(const m of s.matchAll(r))if(!candidates.some(c=>m.index<c.end&&m.index+m[0].length>c.start))candidates.push({start:m.index,end:m.index+m[0].length,id:resolve(defaultSource),loc:m[0],quote:adjacentQuote(s,m.index)});}
  candidates.sort((a,b)=>a.start-b.start);let pos=0;
  for(const c of candidates){if(c.start<pos)continue;appendPlain(parent,s.slice(pos,c.start));parent.append(link(c.id,c.loc,c.quote));pos=c.end;}
  appendPlain(parent,s.slice(pos));
 }
 return {resolve,append,link};
}
'''
