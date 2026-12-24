import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {cityRow,fileStats,matchesFile,reportURL,viewingNote,noteQuestions} from '../web/order-model.mjs';
import {visits} from '../web/model.mjs';
const config=JSON.parse(readFileSync(new URL('../web/coverage.json',import.meta.url))).toronto;
const file={id:'10003',date:'2025-06-02',kind:'Order',topic:'Property standards',state:'Closed',deficiencies:{Open:2,Closed:4}};
const caseB={...file,id:'10004',date:'2026-08-03',kind:'Notice',topic:'Adequate heat',state:'Rescheduled',deficiencies:{}};
const row={evaluations:[{date:'2026-08-01',id:'27',score:87,visit:90,adjustment:-3,areas:19,units:7}],
  address:'1 EXAMPLE ST',area:'Example',files:[caseB,file],report:'8001'};
const capture={checked_at:'2026-10-01',enforcement:{editions:{Investigations:'2026-09-30'}}};

test('one file can have many deficiency rows and conflicting labels',()=>{
  assert.deepEqual(fileStats(row),{total:2,closed:1,other:1,mixed:1,unknown:0,after:1});
  for(const mode of ['issued','mixed','other','after','heat'])assert.equal(matchesFile(row,mode),true);
  assert.equal(matchesFile(row,'closed'),false);
  assert.equal(matchesFile({...row,files:[file]},'closed'),true);
  assert.equal(matchesFile({...row,files:[{...file,date:row.evaluations[0].date}]},'after'),false);
  assert.equal(matchesFile({...row,files:[{...caseB,state:null}]},'other'),false);
  assert.equal(matchesFile({...row,files:[]},'closed'),false);
  assert.equal(matchesFile({...row,files:undefined},'issued'),false);
});
test('city links use only published keys and selected fields',()=>{
  for(const table of ['Investigations','Addresses','Deficiencies']) {
    const url=new URL(cityRow(config,file,table));
    assert.equal(url.searchParams.get('resource_id'),config.enforcement.tables[table].data);
    assert.deepEqual(JSON.parse(url.searchParams.get('filters')),{INVESTIGATION_ID:'10003'});
    assert.doesNotMatch(url.searchParams.get('fields'),/TEXT|LOCATION|NEXT_INSPECTION/);
  }
  assert.ok(reportURL(config,row).endsWith('?id=8001'));
  assert.equal(reportURL(config,{...row,report:'08&bad'}),config.enforcement.map);
});
test('printed viewing note separates statuses and includes sources and latest evaluation',()=>{
  const detail=visits(row,config);
  const text=viewingNote(row,detail,config,capture);
  assert.match(text,/2026-08-01/);assert.match(text,/2 Open \(deficiency\)/);
  assert.ok(text.includes(config.enforcement.source));
  assert.match(text,/dated inspection/);assert.match(text,/2026-08-03/);
  assert.match(noteQuestions({...row,files:[]},detail).join(' '),/recent orders/);
  assert.doesNotMatch(text,/Changes since then/);
  const held={...capture,enforcement:{...capture.enforcement,retained:true}};
  assert.match(viewingNote(row,detail,config,held),/Orders and notices are from 2026-09-30.*Changes since then/);
});
