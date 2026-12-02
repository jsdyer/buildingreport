import {filterRecords, describe} from "./model.mjs";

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

function render() {
  results.replaceChildren();
  const start = page * pageSize, visible = matches.slice(start, start + pageSize);
  status.textContent = matches.length ? `${matches.length} matching ${matches.length === 1 ? "address" : "addresses"}. Showing ${start + 1}–${start + visible.length}.` :
    "No matching address in this city’s extract. Check the street spelling and area. An absent record cannot establish the condition of a building.";
  for (const record of visible) {
    const card = document.createElement("article");
    card.append(node("h3",record.address), node("p",record.area || "Area unreported"));
    const fields = document.createElement("dl");
    for (const [label,value] of describe(record)) fields.append(node("dt",label),node("dd",String(value)));
    const link = node("a","View municipal source rows");
    link.href = record.url;
    card.append(fields,link);
    results.append(card);
  }
  el("paging").hidden = matches.length <= pageSize;
  el("prev").disabled = page === 0;
  el("next").disabled = start + visible.length >= matches.length;
}

function search() {
  if (!snapshot) return;
  page = 0;
  matches = filterRecords(snapshot.records,query.value,area.value);
  render();
}

async function data(path) {
  const response = await fetch(new URL(path,import.meta.url));
  if (!response.ok) throw Error("Download unavailable");
  return response.json();
}

async function selectCity(initial=false) {
  const request = ++loadSequence, slug = city.value, settings = config[slug];
  snapshot = null;
  query.value = initial ? (params.get("q") || "") : "";
  area.replaceChildren(new Option("All areas",""));
  el("area-label").textContent = settings.areaLabel;
  el("scope").textContent = settings.scope;
  el("dates").textContent = "";
  results.replaceChildren(); el("paging").hidden = true;
  status.textContent = "Loading city records…";
  try {
    const capture = await data("data/"+slug+".json");
    if (request !== loadSequence) return;
    snapshot = capture;
    for (const value of [...new Set(capture.records.map(row=>row.area).filter(Boolean))].sort()) area.add(new Option(value,value));
    if (initial && params.get("area")) {
      const requested = params.get("area").slice(0,160);
      if (![...area.options].some(option=>option.value === requested)) area.add(new Option(requested+" (no listed addresses)",requested));
      area.value = requested;
    }
    el("dates").textContent = `Source updated ${capture.source_updated_at.replace("T"," ").replace("Z"," UTC")}. Last checked ${capture.checked_at.replace("T"," ").replace("Z"," UTC")}.`;
    search();
  } catch {
    if (request === loadSequence) status.textContent = "The city extract could not be loaded. Reload this page or open the city guide below.";
  }
}

form.addEventListener("submit",event => {event.preventDefault();search()});
area.addEventListener("change",search);
city.addEventListener("change",()=>{ if (config) selectCity() });
el("clear").addEventListener("click",()=>{query.value="";area.value="";search();query.focus()});
for (const [id,delta] of [["prev",-1],["next",1]]) el(id).addEventListener("click",()=>{page+=delta;render();el("results-heading").scrollIntoView({block:"start"})});
try {
  config = await data("coverage.json");
  if (Object.hasOwn(config,params.get("city"))) city.value = params.get("city");
  await selectCity(true);
} catch {
  status.textContent = "The lookup could not be loaded. The city guides below include worked examples and source links.";
}
