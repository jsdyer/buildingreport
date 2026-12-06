import test from "node:test";
import assert from "node:assert/strict";
import {tokens, filterRecords, describe} from "../web/model.mjs";

const records = [
  {address:"12 WEST EXAMPLE STREET",area:"Old Town",issues:0,units:null},
  {address:"120 WEST EXAMPLE STREET",area:"Old Town",issues:2,units:14},
  {address:"12 WEST EXAMPLE STREET",area:"New Town",issues:1,units:7},
  {address:"80 THIRD AVENUE",area:"Fourth area",issues:2,units:9}
];

test("civic numbers match whole tokens and street forms match abbreviations",()=>{
  assert.deepEqual(filterRecords(records,"12 W. Example St"),[records[0],records[2]]);
  assert.deepEqual(filterRecords(records,"120 W Example St","Old Town"),[records[1]]);
});
test("identical street addresses in distinct areas remain separate",()=>{
  assert.deepEqual(filterRecords(records,"12 West Example St","New Town"),[records[2]]);
  assert.deepEqual(filterRecords(records,"80 Third Ave","Fourth area"),[records[3]]);
});
test("empty criteria, unlisted addresses and sensible normalization",()=>{
  assert.deepEqual(filterRecords(records),records);
  assert.deepEqual(filterRecords(records,"99999 Missing"),[]);
  assert.deepEqual(tokens("Église d’Arc"),["eglise","darc"]);
});
test("missing fields and zero values have distinct labels",()=>{
  assert.deepEqual(describe(records[0]),[["Outstanding issues",0],["Rental units","Unreported"]]);
  const order={orders:2,statuses:{Closed:2},firstStart:null,latestStart:null,latestCompletion:null,datedStarts:0};
  assert.deepEqual(describe(order).slice(-4),[["Orders with a start date","0 of 2"],["Earliest reported start","Unreported"],["Latest reported start","Unreported"],["Latest reported completion","Unreported"]]);
});

import {visits,extraMatch} from "../web/model.mjs";
const settings={api:"https://example.org/",resource:"table"};
test("compare Toronto scores within one registration, including an exact tie",()=>{
  const row={evaluations:[{id:"1",score:75},{id:"2",score:96},{id:"1",score:80},{id:"2",score:96}]};
  assert.ok(extraMatch(row,false,"lower"));
  assert.ok(extraMatch(row,false,"same"));
  assert.ok(!extraMatch(row,false,"higher"));
  const parts=visits(row,settings);
  assert.equal(parts.length,2);
  assert.equal(parts[0].fields[2][1],"5 points lower");
  assert.equal(new URL(parts[1].url).searchParams.get("filters"),'{"RSN":"2"}');
  assert.ok(!extraMatch({evaluations:[{id:"1",score:null},{id:"1",score:80}]},false,"lower"));
});
test("Montréal missing components, leading zeros and notices survive display",()=>{
  const row={inspections:[{id:"00105",parts:[2,null,2,3,null,null],notice:true,mean:2.3}]};
  assert.ok(extraMatch(row,true));
  const [visit]=visits(row,settings);
  assert.equal(visit.more[1][1],"No rating");
  assert.equal(visit.fields[1][1],"3 of 6");
  assert.equal(new URL(visit.url).searchParams.get("q"),'{"no_dossier":"00105"}');
});
