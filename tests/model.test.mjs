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
