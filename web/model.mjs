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
