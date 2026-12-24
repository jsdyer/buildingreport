import {filterRecords, visits, extraMatch} from "./model.mjs?v=3";

import {matchesFile,retentionNotice} from "./order-model.mjs";
import {filingPanel,toolsPanel} from "./order-view.mjs";

const focused=document.body.classList.contains("toronto-files");
const el = id => document.getElementById(id);
const city = el("city"), area = el("area"), query = el("q");
const form = el("search"), status = el("status"), results = el("results");
const params = new URLSearchParams(location.search);
const pageSize = 8;
let config, snapshot, matches = [], page = 0, loadSequence = 0;

function node(tag, text) {
  const item = document.createElement(tag);
  item.textContent = text;
  return item;
}

function comparisonView(comparison) {
  const wrap=node("div","");
  wrap.className="comparison";
  const table=node("table","");
  table.createCaption().textContent="RentSafeTO · Higher scores are better";
  const head=table.createTHead().insertRow();
  for (const title of ["Evaluation",...comparison.columns]) {
    const th=node("th",title);
    th.scope="col";
    head.append(th);
  }
  const body=table.createTBody();
  for (const [label,...values] of comparison.rows) {
    const row=body.insertRow(), th=node("th",label);
    th.scope="row";
    row.append(th,...values.map(value=>node("td",value)));
  }
  const checklist=node("details","");
  checklist.className="checklist";
  checklist.append(node("summary","Questions for a viewing"));
  for (const item of comparison.checks) {
    const line=node("p",""), link=node("a","City record · "+item.date);
    link.href=item.url;
    line.append(link,node("br",""),item.question);
    checklist.append(line);
  }
  checklist.append(node("small","These building records cannot confirm repairs or the condition of a suite today."));
  wrap.append(table,node("p",comparison.summary),checklist);
  return wrap;
}

function render() {
  results.replaceChildren();
  const start = page * pageSize, visible = matches.slice(start, start + pageSize);
  status.textContent = matches.length ? `${matches.length} matching ${matches.length === 1 ? "address" : "addresses"}. Showing ${start + 1}–${start + visible.length}.` :
    "No matching address in this city’s extract. Check the street spelling and area. An absent record cannot establish the condition of a building.";
  for (const record of visible) {
    const card = document.createElement("article");
    card.append(node("h3",record.address), node("p",record.area || "Area unreported"));
    const list = pairs => {
      const fields=node("dl","");
      for (const [label,value] of pairs) fields.append(node("dt",label),node("dd",String(value)));
      return fields;
    };
    const settings=config[city.value];
    const history=visits(record,settings);
    const enforcement=record.files&&snapshot.enforcement;
    if (enforcement && record.files.length)
      card.append(filingPanel(record,settings,snapshot,matches.length===1));
    for (const visit of history) {
      if (visit.title) card.append(node("h4",visit.title));
      card.append(list(visit.fields));
      if (visit.comparison) card.append(comparisonView(visit.comparison));
      if (visit.question) {
        const question=node("p","");
        question.append(node("strong","Ask at a viewing"),node("br",""),visit.question);
        card.append(question);
      }
      if (visit.more) {
        const details=node("details","");
        details.append(node("summary",visit.detail),list(visit.more),node("p",visit.note));
        card.append(details);
      }
      const link = node("a","View municipal source rows");
      link.href = visit.url;
      card.append(link);
    }
    if (enforcement && !record.files.length) card.append(filingPanel(record,settings,snapshot,false));
    card.append(toolsPanel(record,history,settings,snapshot));
    results.append(card);
  }
  el("paging").hidden = matches.length <= pageSize;
  el("prev").disabled = page === 0;
  el("next").disabled = start + visible.length >= matches.length;
}

// Keep the partial address in memory only. Use the same data and filters
// as the full lookup so suggestions never lead to a hidden result.
function matchingAddresses() {
  return filterRecords(snapshot.records,query.value,area.value)
    .filter(row=>extraMatch(row,el("only").checked,el("change").value) && matchesFile(row,el("filing").value));
}

const choices = el("suggestions");
let active = -1, pendingSuggestions = false;
function dismiss(){
  pendingSuggestions = false;
  active = -1;
  choices.hidden = true;
  choices.replaceChildren();
  query.removeAttribute("aria-activedescendant");
  query.setAttribute("aria-expanded","false");
}

function suggest(){
  dismiss();
  if (query.value.trim().length < 2) return;
  if (!snapshot) {
    pendingSuggestions = true;
    return;
  }
  const candidates = matchingAddresses();
  for (const [index, row] of candidates.slice(0,4).entries()){
    const option = node("li",row.address);
    option.id = "address-"+index;
    option.setAttribute("role","option");
    option.setAttribute("aria-selected","false");
    if (row.area) option.append(node("span",row.area));
    option.addEventListener("mousedown",event=>event.preventDefault());
    option.addEventListener("click",()=>{
      query.value = row.address;
      // Narrow the area only when it distinguishes identical addresses.
      if (row.area && candidates.some(r => r.address===row.address && r.area!==row.area)) {
        area.value = row.area;
      }
      form.requestSubmit();
    });
    choices.append(option);
  }
  if(candidates.length>1){
    const all=node("li","Show all "+candidates.length+" matching addresses");
    all.id="address-all";
    all.setAttribute("role","option");
    all.setAttribute("aria-selected","false");
    all.addEventListener("mousedown",event=>event.preventDefault());
    all.addEventListener("click",()=>form.requestSubmit());
    choices.append(all);
  }
  choices.hidden = !choices.childElementCount;
  query.setAttribute("aria-expanded",String(!choices.hidden));
}
query.addEventListener("input",event=>{ if(!event.isComposing) suggest() });
query.addEventListener("blur",dismiss);
query.addEventListener("keydown",event=>{
  if(event.isComposing)return;
  if(event.key==="ArrowUp" || event.key==="ArrowDown"){
    if(choices.hidden)suggest();
    const count = choices.childElementCount;
    if(!count)return;
    event.preventDefault();
    if(active>=0) choices.children[active].setAttribute("aria-selected","false");
    if(event.key==="ArrowDown") active = (active+1)%count;
    else active = active<=0 ? count-1 : active-1;
    const item = choices.children[active];
    item.setAttribute("aria-selected","true");
    query.setAttribute("aria-activedescendant",item.id);
    item.scrollIntoView({block:"nearest"});
  }else if(event.key==="Enter" && active>=0){
    event.preventDefault();
    choices.children[active].click();
  }else if(event.key==="Escape" && (!choices.hidden || pendingSuggestions)){
    event.preventDefault();
    dismiss();
  }
});

function showResults(){
  const heading=el("results-heading");
  heading.focus({preventScroll:true});
  heading.scrollIntoView({block:"start"});
}

function search() {
  dismiss();
  if (!snapshot) return;
  page = 0;
  matches = matchingAddresses();
  render();
}

async function data(path) {
  const response = await fetch(new URL(path,import.meta.url));
  if (!response.ok) throw Error("Download unavailable");
  return response.json();
}

async function selectCity(initial=false) {
  const request = ++loadSequence, slug = city.value, settings = config[slug];
  const typedEarly = initial && query.value.length > 0;
  const keepSuggestions = typedEarly && pendingSuggestions;
  dismiss();
  pendingSuggestions = keepSuggestions;
  snapshot = null;
  el("method").textContent = settings.short+" records";
  if (!typedEarly) query.value = initial ? (params.get("q") || "") : "";
  area.replaceChildren(new Option("All areas",""));
  el("area-label").textContent = settings.areaLabel;
  el("scope").textContent = settings.scope;
  el("score-filter").hidden=slug!=="toronto";
  el("change").value=initial && slug==="toronto" ? params.get("change")||"" : "";
  if (!el("change").value) el("change").value="";
  el("filing-filter").hidden=slug!=="toronto";
  el("filing").value=initial && slug==="toronto" ? params.get("filing")||"" : "";
  if (!el("filing").value) el("filing").value="";
  const extra = {montreal:"Only addresses with an offence notice issued without prior warning"};
  el("extra").hidden=!extra[slug];
  el("extra-label").textContent=extra[slug]||"";
  el("only").checked=Boolean(initial && extra[slug] && params.get("only")==="1");
  el("guide").href=new URL("./cities/"+slug+"/",import.meta.url).href;
  el("guide").textContent="How to read "+settings.short+" records";
  const sample=el("sample");
  sample.hidden=false;
  sample.textContent="Try "+(settings.sample||settings.example);
  const comparison=el("comparison-sample");
  comparison.hidden=!settings.comparisonSample;
  comparison.textContent=settings.comparisonSample?"Compare scores at "+settings.comparisonSample:"";
  const tryAddress=address=>{
    if (!snapshot) return;
    query.value=address||"";
    area.value=address?"":settings.example;
    el("only").checked=false;el("change").value="";el("filing").value="";
    search();
    showResults();
  };
  sample.onclick=()=>tryAddress(settings.sample);
  comparison.onclick=()=>tryAddress(settings.comparisonSample);
  el("credit").replaceChildren();
  const source=node("a",settings.short+" data"),licence=node("a","Licence");
  source.href=settings.source; licence.href=settings.licence;
  el("credit").append(source," · ",licence,settings.credit?" · "+settings.credit:"");
  el("dates").textContent = "";
  el("method-files").replaceChildren();
  results.replaceChildren(); el("paging").hidden = true;
  status.textContent = "Loading city records…";
  try {
    const capture = await data("data/"+slug+".json");
    if (request !== loadSequence) return;
    if (capture.enforcement) {
      const info=capture.enforcement,dates=info.editions;
      const method=el("method-files");
      const source=node("a","Toronto investigation data");
      source.href=settings.enforcement.source;
      const compact=node("details","");
      compact.append(node("summary","How the address match works"),
        node("p","We match an exact civic address to a single registration. Files with multiple addresses or no issue date are excluded. The city includes active investigations and those closed in the last two years. We show only dated orders and notices."),
        node("p","The city’s separate map can also show fire, health and building code records. Report links require the same address and registration in its "+info.mapDate+" map index."),
        node("p","City editions (UTC) · "+Object.entries(dates).map(([name,stamp])=>name+" "+stamp.slice(0,16).replace("T"," ")).join(" · ")),source);
      if (info.retained) {
        const warning=node("p",retentionNotice(info));
        warning.className="conflict";
        method.append(warning);
        compact.append(node("p","Last successful order check (UTC) · "+info.checked_at.slice(0,16).replace("T"," ")));
      }
      method.append(node("p",info.files.toLocaleString("en-CA")+" dated files matched "+info.addresses.toLocaleString("en-CA")+" addresses. Investigation data updated "+dates.Investigations.slice(0,10)+"."),compact);
    } else if (slug==="toronto") {
      el("filing-filter").hidden=true;el("filing").value="";
      el("method-files").textContent="Orders and notices are unavailable in this edition.";
    }
    snapshot = capture;
    for (const value of [...new Set(capture.records.map(row=>row.area).filter(Boolean))].sort()) area.add(new Option(value,value));
    if (initial && params.get("area")) {
      const requested = params.get("area").slice(0,160);
      if (![...area.options].some(option=>option.value === requested)) area.add(new Option(requested+" (no listed addresses)",requested));
      area.value = requested;
    }
    el("dates").textContent = `Source updated ${capture.source_updated_at.replace("T"," ").replace("Z"," UTC")}. Last checked ${capture.checked_at.replace("T"," ").replace("Z"," UTC")}.`;
    const dates=capture.records.flatMap(row=>(row.evaluations||row.inspections||[]).map(e=>e.date)).sort();
    if (dates.length) el("dates").prepend("Visits in this file run from "+dates[0]+" to "+dates.at(-1)+". ");
    // Typing while the city file loads should behave like typing after it arrives.
    const showChoices = pendingSuggestions && document.activeElement === query;
    search();
    if (showChoices) suggest();
  } catch {
    if (request === loadSequence) status.textContent = "The city extract could not be loaded. Reload this page or open the city guide below.";
  }
}

form.addEventListener("submit",event => {event.preventDefault();search();showResults()});
el("edit").addEventListener("click",event=>{
  event.preventDefault();
  el("lookup").scrollIntoView({block:"start"});
  query.focus({preventScroll:true});
  query.select();
});
area.addEventListener("change",search);
el("only").addEventListener("change",search);
el("filing").addEventListener("change",search);
el("change").addEventListener("change",search);
city.addEventListener("change",()=>{ if (config) selectCity() });
el("clear").addEventListener("click",()=>{query.value="";area.value="";el("only").checked=false;el("change").value="";el("filing").value="";search();query.focus()});
for (const [id,delta] of [["prev",-1],["next",1]]) el(id).addEventListener("click",()=>{page+=delta;render();showResults()});
try {
  config = await data("coverage.json");
  if (focused) {
    city.value="toronto";
    if (!params.has("q")&&!params.has("area")&&!params.has("filing")&&!params.has("change")&&!query.value) {
      params.set("q",config.toronto.comparisonSample);
      query.addEventListener("focus",()=>{
        if(query.value===config.toronto.comparisonSample) query.select();
      },{once:true});
    }
  } else if (Object.hasOwn(config,params.get("city"))) city.value = params.get("city");
  await selectCity(true);
} catch {
  status.textContent = "The lookup could not be loaded. The city guides below include worked examples and source links.";
}
