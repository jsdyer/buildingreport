import {cityRow,fileState,fileStats,reportURL,viewingNote,noteQuestions} from "./order-model.mjs";

function node(tag,text,style) {
  const n=document.createElement(tag);
  if (text) n.textContent=text;
  if (style) n.className=style;
  return n;
}
function link(text,href) {
  const el=node("a",text);el.href=href;el.referrerPolicy="no-referrer";return el;
}
function button(text,action) {
  const el=node("button",text,"secondary");el.type="button";el.onclick=action;return el;
}
function fileView(config,row,file) {
  const li=node("li");
  const cap=node("div",null,"date-row");
  const date=node("time",file.date);date.dateTime=file.date;
  cap.append(date,node("span",file.state||"Status unreported","state "+fileState(file)));
  li.append(cap,node("strong",file.topic+" · "+file.kind));
  const visit=row.evaluations[0].date;
  li.append(node("p",file.date>visit?"Issued after the latest evaluation":file.date===visit?"Same day as the latest evaluation":"Issued before the latest evaluation","timing"));
  const d=Object.entries(file.deficiencies);
  const text=d.length?"Deficiencies · "+d.map(([k,v])=>v+" "+k).join(" · "):"No deficiency rows matched.";
  li.append(node("p",text,"defect"));
  if (file.deficiencies.Open && file.state==="Closed")
    li.append(node("p","The file says Closed while a deficiency still says Open. Check the latest status with the city.","conflict"));
  const nav=node("div",null,"source-links");
  nav.append(link("City file "+file.id,cityRow(config,file,"Investigations")),
    link("Address match",cityRow(config,file,"Addresses")),
    link("Deficiency rows",cityRow(config,file,"Deficiencies")));
  li.append(nav);
  return li;
}

export function filingPanel(row,config,capture,expand) {
  const wrap=node("div",null,"filing");
  const stats=fileStats(row);
  wrap.append(node("h4","Orders and notices"),node("p","Municipal Licensing & Standards · "+capture.enforcement.editions.Investigations.slice(0,10),"filing-date"));
  if (stats.total){
    const measures=node("div",null,"counts");
    for (const [value,text] of [[stats.total,"Dated files"],[stats.other,"Not marked closed"],[stats.closed,"Closed"]]) {
      const item=node("div");
      item.append(node("strong",String(value)),node("span",text));
      measures.append(item);
    }
    wrap.append(measures);
    if (stats.unknown) wrap.append(node("p","Status unavailable on "+stats.unknown+" dated files."));
    const visit=row.evaluations[0];
    const score=visit.score==null?"score unreported":visit.score+"/100";
    const when=stats.after===0?"No matched files were issued after this visit.":
      stats.after+" "+(stats.after===1?"file was":"files were")+" issued later.";
    const comparison=node("p",null,"visit-line");
    comparison.append(node("strong","RentSafeTO · "+score+" · "+visit.date),node("br"),when);
    wrap.append(comparison);
    const detail=node("details",null,"timeline");
    detail.open=expand;
    const summary=node("summary","Review dates and city statuses");
    const nav=node("div",null,"case-filter");
    const ul=node("ol");
    let mode="all";
    function draw(){
      const list=row.files.filter(file=>mode==="all"||fileState(file)===mode);
      ul.replaceChildren(...list.map(f=>fileView(config,row,f)));
      for (const control of nav.children) control.setAttribute("aria-pressed",String(control.value===mode));
    }
    for (const [key,label] of [["all","All"],["other","Not marked closed"],["closed","Closed"],["unknown","Unknown"]]) {
      if (key!=="all"&&!stats[key])continue;
      const control=button(label,()=>{ mode=key;draw(); });control.value=key;nav.append(control);
    }
    detail.append(summary,node("p","A file can have several deficiencies. Each has a separate status. A file listed as Closed does not confirm a repair. Other statuses include appeals and rescheduling."),nav,ul);
    detail.ontoggle=()=>{if(detail.open&&!ul.children.length)draw()};
    if (expand) {
      draw();
      const jump=node("div",null,"jump");
      const reach=(selector,open)=>{
        const target=wrap.closest("article").querySelector(selector);
        if(open) target.parentElement.open=true;
        target.tabIndex=-1;
        target.focus({preventScroll:true});
        target.scrollIntoView({block:"start"});
      };
      jump.append(button("Evaluation ↓",()=>reach(":scope > h4",false)),
                  button("Viewing checklist ↓",()=>reach(".viewing summary",true)));
      wrap.append(jump);
    }
    wrap.append(detail,node("p","A date alone cannot explain an evaluation deduction. The city’s map has separate rules for active violations.","short"));
  } else {
    const message=row.ambiguous?"We could not confirm a unique registration, ward and civic address without a unit suffix. We have withheld file matches.":
      "No dated order or notice matched one unique address in this extract. This cannot establish a clean history.";
    wrap.append(node("p",message));
  }
  if(row.excluded) wrap.append(node("p",row.excluded+" additional "+(row.excluded===1?"entry was":"entries were")+" left out because the city listed several addresses or no issue date.","short"));
  wrap.append(link(row.report?"Open the city’s rental violations report ↗":"Search the city’s rental violations map ↗",reportURL(config,row)));
  return wrap;
}

export function toolsPanel(row,visits,settings,snapshot) {
  const wrap=node("div",null,"viewing");
  const details=node("details");
  details.append(node("summary","Take a viewing checklist"));
  const prompts=node("ul");
  for (const text of noteQuestions(row,visits)) prompts.append(node("li",text));
  const live=node("p","","note-status");live.setAttribute("role","status");
  const note=viewingNote(row,visits,settings,snapshot);
  const copy=button("Copy notes",async()=>{
    try{
      await navigator.clipboard.writeText(note);
      live.textContent="Copied the address, records, questions and sources.";
    }catch{
      const box=node("textarea");box.readOnly=true;box.value=note;box.rows=7;
      box.setAttribute("aria-label","Viewing notes");live.replaceChildren("Select and copy this text.",box);box.focus();box.select();
    }
  });
  const print=button("Print one address",()=>{
    const sheet=node("pre",note,"one-address");
    document.body.classList.add("printing");
    document.body.append(sheet);
    try{window.print()}finally{sheet.remove();document.body.classList.remove("printing")}
  });
  details.append(prompts,copy," ",print,live);
  wrap.append(details);
  if (row.evaluations){
    const q=new URLSearchParams({q:row.address});
    wrap.append(link("Check past elevator outages →","/elevatordiary/#"+q),
      node("p","Elevator Diary receives this civic address only when opened. Confirm the street number and municipality before using a match.","short"));
  }
  return wrap;
}
