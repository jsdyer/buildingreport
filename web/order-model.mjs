// A city investigation has one status. Its deficiency rows have their own statuses.
export function fileState(file) {
  if (file.state === "Closed") return "closed";
  if (file.state) return "other";
  return "unknown";
}

export function fileStats(row) {
  const files=row.files||[];
  const out={total:files.length,closed:0,other:0,unknown:0,mixed:0,after:0};
  for (const file of files) {
    const state=fileState(file);
    out[state]++;
    if (state==="closed" && file.deficiencies.Open) out.mixed++;
    if (file.date>row.evaluations[0].date) out.after++;
  }
  return out;
}

export function matchesFile(row, mode) {
  if (!mode || !row.evaluations) return true;
  const stats=fileStats(row);
  if (mode==="issued") return stats.total>0;
  if (mode==="closed") return stats.total>0 && stats.closed===stats.total;
  if (mode==="heat") return row.files?.some(file=>file.topic==="Adequate heat")===true;
  return stats[mode]>0;
}

export function cityRow(config, file, table) {
  const fields={
    Investigations:"INVESTIGATION_ID,INVESTIGATION_TYPE,NOTICE_OR_ORDER_DATE,CURRENT_STATUS",
    Addresses:"INVESTIGATION_ID,ASSESSED_OR_MAILING_ADDRESS",
    Deficiencies:"INVESTIGATION_ID,STATUS"
  };
  const url=new URL(config.api+"datastore_search");
  url.searchParams.set("resource_id",config.enforcement.tables[table].data);
  url.searchParams.set("filters",JSON.stringify({INVESTIGATION_ID:file.id}));
  url.searchParams.set("fields",fields[table]);
  return url.href;
}

export function reportURL(config, row) {
  return /^\d+$/.test(row.report||"") ? config.enforcement.report+"?id="+row.report : config.enforcement.map;
}

export function noteQuestions(row,visits) {
  const lines=[];
  if (row.files?.length) {
    const latest=row.files.find(f=>fileState(f)==="other")||row.files[0];
    lines.push(`What follow-up is documented for the ${latest.topic.toLowerCase()} ${latest.kind.toLowerCase()} dated ${latest.date}? May I see the most recent city correspondence?`);
    if (fileStats(row).mixed) lines.push("A closed file still has a deficiency marked Open. Is there a dated inspection or confirmation of the work?");
    if (fileStats(row).after) lines.push("What has changed since the latest RentSafeTO visit? Please show the work completed since then.");
  }
  for (const visit of visits) {
    if (visit.question) lines.push(visit.question);
    else if (visit.comparison?.checks?.length) lines.push(visit.comparison.checks[0].question);
  }
  if(row.evaluations&&!row.files?.length) lines.push("Are there any recent orders or notices I should check directly with the city?");
  return [...new Set(lines)];
}

export function retentionNotice(orders) {
  if (!orders?.retained) return "";
  return "Orders and notices are from "+orders.editions.Investigations.slice(0,10)+
    ". Toronto’s newer files don’t match by investigation ID. Changes since then may be missing.";
}

export function viewingNote(row,visits,settings,snapshot) {
  const date=snapshot.enforcement?.editions?.Investigations?.slice(0,10);
  const files=row.files||[];
  const label=files.length?["", "Dated municipal files · "+date,...files.map(f=>
    [f.date,f.topic,f.kind,f.state||"Status unreported",...Object.entries(f.deficiencies).map(([k,v])=>v+" "+k+" (deficiency)")].join(" · "))]:[];
  return [row.address+" · "+settings.name, "Building Report · checked "+snapshot.checked_at.slice(0,10),
    ...[retentionNotice(snapshot.enforcement)].filter(Boolean),
    ...visits.map(v=>[v.title||"",...v.fields.map(([name,value])=>name+" · "+value)].filter(Boolean).join("\n")),
    ...label, "", "Questions for the viewing", ...noteQuestions(row,visits).map(t=>"□ "+t),
    "", "Check the dated municipal records. This summary cannot confirm a repair or current conditions inside a suite.",settings.source,
    ...(settings.enforcement?[settings.enforcement.source,reportURL(settings,row)]:[])].join("\n");
}
