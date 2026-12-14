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
      if (change==="opposite" || change==="flat") {
        if (a.visit==null || b.visit==null || a.adjustment==null || b.adjustment==null) return false;
        const inspection=a.visit-b.visit, published=a.score-b.score;
        return change==="opposite" ? inspection*published<0 : inspection===0 && published!==0;
      }
      return (a.score>b.score?"higher":a.score<b.score?"lower":"same")===change;
    });
  }
  return !only || (row.inspections?.some(e=>e.notice===true) ?? false);
}

const known = value => value ?? "Unreported";
const points = value => Math.abs(value) + (Math.abs(value)===1?" point":" points");

function movement(label, prior, current) {
  if (prior==null || current==null) return label+" change unknown.";
  const difference=+(current-prior).toFixed(2);
  return label+(difference===0 ? " stayed at "+current : (difference>0?" rose ":" fell ")+points(difference))+".";
}

// Keep the three city fields independent, including when the publisher’s numbers disagree.
function rentSafe(history, source) {
  const pair=history.slice(0,2).reverse();
  const [latest,prior]=history;
  const notes=[];
  if (prior) {
    notes.push(movement("Inspection score",prior.visit,latest.visit),
      movement("Final score",prior.score,latest.score));
    if (prior.adjustment!=null && latest.adjustment!=null && latest.adjustment!==prior.adjustment) {
      const deduction=value=>value===0?"no deduction":"a deduction of "+points(value);
      notes.push("The adjustment changed from "+deduction(prior.adjustment)+" to "+deduction(latest.adjustment)+".");
    }
    if (prior.areas!==latest.areas && prior.areas!=null && latest.areas!=null) {
      notes.push("The city evaluated a different number of areas on each visit.");
    }
  } else notes.push("Only one evaluation in this file.");
  const checks=pair.map(e=>{
    const url=new URL(source);
    url.searchParams.set("filters",JSON.stringify({RSN:e.id,"EVALUATION COMPLETED ON":e.date}));
    const missing=[e.visit,e.adjustment,e.score].some(v=>v==null);
    const mismatch=!missing && Math.abs(e.visit+e.adjustment-e.score)>1e-8;
    if (missing) notes.push("Some score fields are unreported on "+e.date+".");
    if (mismatch) notes.push("On "+e.date+" the inspection plus adjustment differs from the published final score. Check the city row.");
    let question="Which areas needed work, and can I see the dated repair records?";
    if (mismatch) question="Can you clarify why the published score differs from the inspection plus adjustment?";
    else if (e.adjustment<0) question="Which order or notice led to the deduction of "+points(e.adjustment)+", and what follow-up is documented?";
    else if (missing) question="Is there a full evaluation report for the missing score information?";
    else if (e===latest && prior && e.visit!==prior.visit && prior.visit!=null)
      question="What changed in the areas inspected since "+prior.date+", and what work is still pending?";
    return {date:e.date,url:url.href,question};
  }).reverse();
  return {
    columns:pair.map(e=>e.date),
    rows:[["Inspection","visit"],["Adjustment for orders or notices","adjustment"],["Final score","score"],["Areas checked","areas"]]
      .map(([label,key])=>[label,...pair.map(e=>known(e[key]))]),
    summary:notes.join(" "),
    checks
  };
}

export function visits(row,settings) {
  if (!row.evaluations && !row.inspections) {
    const question="issues" in row
      ? "Which outstanding issues still need work, and when will they be checked again?"
      : "Which orders are still open, and what records confirm work on any closed orders?";
    return [{fields:describe(row),url:row.url,question}];
  }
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
        comparison:rentSafe(history,url),
        detail:"What went into this score?",
        more:[["Inspection score",latest.visit??"Unreported"],["Adjustment for orders or notices",latest.adjustment??"Unreported"],
          ["Areas evaluated",latest.areas??"Unreported"],...history.slice(1).map(e=>["Earlier score · "+e.date,e.score??"Unreported"])],
        note:"A negative adjustment is a deduction for orders or notices. Even if the counts match, the areas inspected may differ.",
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
      question:e.notice ? "What follow-up did the offence notice receive?" :
        e.parts.includes(null) ? "Has anyone checked the unrated parts since this visit?" :
        "What repairs were recommended on this visit, and which are still pending?",
      detail:"See the six building parts",
      more:parts.map((label,i)=>[label,e.parts[i]??"No rating"]),
      note:"Only rated parts count toward the city’s average. A blank can mean the inspector could not see a part or it was under renovation. The notice field covers this visit only."+
        (e.corrected?" An address note shifted two fields in the city file. We realigned the borough and housing unit count.":""),
      url:url.href
    };
  });
}
