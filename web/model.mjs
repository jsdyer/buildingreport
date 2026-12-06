const aliases = new Map(Object.entries({st:"street",rd:"road",ave:"avenue",av:"avenue",dr:"drive",blvd:"boulevard",pl:"place",crt:"court",ct:"court",ln:"lane",hwy:"highway",cres:"crescent",e:"east",w:"west",n:"north",s:"south"}));

export function tokens(value) {
  return String(value ?? "").normalize("NFKD").replace(/\p{M}/gu,"").toLowerCase()
    .replace(/['’]/g,"").match(/[a-z0-9]+/g)?.map(word => aliases.get(word) ?? word) ?? [];
}

export function filterRecords(records, query="", area="") {
  const words = tokens(query);
  return records.filter(row => {
    if (area && row.area !== area) return false;
    const parts = tokens(row.address);
    return words.every(word => parts.some(part => /\d/.test(word) ? part === word : part.startsWith(word)));
  });
}

export function describe(row) {
  if ("issues" in row) {
    return [["Outstanding issues", row.issues], ["Rental units", row.units ?? "Unreported"]];
  }
  return [["Distinct orders",row.orders], ...Object.entries(row.statuses),
    ["Orders with a start date",row.datedStarts+" of "+row.orders],
    ["Earliest reported start",row.firstStart ?? "Unreported"],
    ["Latest reported start",row.latestStart ?? "Unreported"],
    ["Latest reported completion",row.latestCompletion ?? "Unreported"]];
}

const parts = ["Foundation","Structure","Building envelope","Doors and windows","Projections such as balconies","Shared interior"];
function histories(row) {
  const grouped=new Map();
  for (const e of row.evaluations) {
    if (!grouped.has(e.id)) grouped.set(e.id,[]);
    grouped.get(e.id).push(e);
  }
  return grouped;
}

export function extraMatch(row,only,change="") {
  if (row.evaluations && change) {
    return [...histories(row).values()].some(([a,b])=>{
      if (a.score==null || b?.score==null) return false;
      return (a.score>b.score?"higher":a.score<b.score?"lower":"same")===change;
    });
  }
  return !only || (row.inspections?.some(e=>e.notice===true) ?? false);
}

export function visits(row,settings) {
  if (!row.evaluations && !row.inspections) return [{fields:describe(row),url:row.url}];
  const url = new URL("datastore_search",settings.api);
  url.searchParams.set("resource_id",settings.resource);
  if (row.evaluations) {
    const grouped=histories(row);
    return [...grouped].map(([id,history])=>{
      url.searchParams.set("filters",JSON.stringify({RSN:id}));
      const latest=history[0], prior=history[1];
      const change=prior && latest.score!=null && prior.score!=null ? +(latest.score-prior.score).toFixed(2) : null;
      return {
        title: "RentSafeTO building "+id,
        fields:[["Latest evaluation",latest.date],["City score · higher is better",latest.score==null?"Unreported":latest.score+" / 100"],
          ...(change==null?[]:[["Since previous evaluation",change===0?"Same published score":Math.abs(change)+(Math.abs(change)===1?" point ":" points ")+(change>0?"higher":"lower")]]),
          ["Rental units",latest.units??"Unreported"]],
        detail:"What went into this score?",
        more:[["Inspection score",latest.visit??"Unreported"],["Adjustment for orders or notices",latest.adjustment??"Unreported"],
          ["Areas evaluated",latest.areas??"Unreported"],...history.slice(1).map(e=>["Earlier score · "+e.date,e.score??"Unreported"])],
        note:"Toronto publishes a score for each evaluation. Orders and notices can affect it. Different visits may cover different areas.",
        url:url.href
      };
    });
  }
  return row.inspections.map(e=>{
    url.searchParams.set("q",JSON.stringify({no_dossier:e.id}));
    return {
      title:"Preventive inspection · "+e.date,
      fields:[["Average · lower is better",e.mean==null?"Unreported":e.mean+" on the 1–6 scale"],
        ["Parts rated",e.parts.filter(v=>v!=null).length+" of 6"],["Housing units",e.units??"Unreported"],
        ["Offence notice without prior warning",e.notice==null?"Unreported":e.notice?"Yes":"No"]],
      detail:"See the six building parts",
      more:parts.map((label,i)=>[label,e.parts[i]??"No rating"]),
      note:"Only rated parts count toward the city’s average. A blank can mean the inspector could not see a part or it was under renovation. The notice field covers this visit only."+
        (e.corrected?" An address note shifted two fields in the city file. We realigned the borough and housing unit count.":""),
      url:url.href
    };
  });
}
