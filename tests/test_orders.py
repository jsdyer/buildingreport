from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import toronto_orders as to

ONE={'address':'10 EXAMPLE RD','evaluations':[{'id':'400'}]}
def row(i=1,key='300',**more):return dict(_id=str(i),INVESTIGATION_ID=key,**more)
ADDRESS=row(ASSESSED_OR_MAILING_ADDRESS='10 Example   Rd')
CASE=row(INVESTIGATION_TYPE='Order Issued Property Standards',NOTICE_OR_ORDER_DATE='Dec 7, 2026',CURRENT_STATUS='Closed')
DETAIL=row(STATUS='Open',LOCATION='excluded',TEXT='private details')

class Orders(unittest.TestCase):
    def test_no_fuzzy_matches_and_no_private_fields(self):
        extra={'address':'100 EXAMPLE RD','evaluations':[{'id':'555'}]}
        result=to.attach([b:=ONE.copy(),extra],[ADDRESS],[CASE],[DETAIL,dict(DETAIL,_id='2',STATUS='Closed')])
        self.assertEqual(result,{'files':1,'addresses':1})
        self.assertEqual(extra['files'],[])
        self.assertEqual(b['files'],[dict(id='300',kind='Order',topic='Property standards',date='2026-12-07',state='Closed',deficiencies={'Open':1,'Closed':1})])
        self.assertNotIn('private',json.dumps(b))
    def test_ambiguous_or_undated_files_are_omitted(self):
        b=ONE.copy()
        multi={'address':'5 PUBLIC AVE','evaluations':[{'id':'502'},{'id':'504'}]}
        a=[ADDRESS,dict(ADDRESS,_id='2',INVESTIGATION_ID='500'),
           row(3,'500',ASSESSED_OR_MAILING_ADDRESS='12 EXAMPLE RD'),
           row(4,'550',ASSESSED_OR_MAILING_ADDRESS='5 PUBLIC AVE'),dict(ADDRESS,_id='5',INVESTIGATION_ID='600')]
        i=[CASE,dict(CASE,_id='2',INVESTIGATION_ID='500'),dict(CASE,_id='3',INVESTIGATION_ID='550'),
           dict(CASE,_id='4',INVESTIGATION_ID='600',NOTICE_OR_ORDER_DATE='N/A')]
        self.assertEqual(to.attach([b,multi],a,i,[DETAIL])['files'],1)
        self.assertTrue(multi['ambiguous'])
        self.assertEqual(b['excluded'],2)
    def test_partial_imports_and_status_drift_fail(self):
        for a,i,d in [
            ([ADDRESS],[CASE],[]),([ADDRESS],[CASE,CASE],[DETAIL]),
            ([ADDRESS],[CASE],[dict(DETAIL,STATUS='Unmapped')]),
            ([ADDRESS],[CASE],[dict(DETAIL,INVESTIGATION_ID='000')]),
            ([ADDRESS],[dict(CASE,CURRENT_STATUS='New category')],[DETAIL]),
            ([ADDRESS,dict(ADDRESS,_id='2',INVESTIGATION_ID='600')],[CASE],[DETAIL])]:
            with self.assertRaises(ValueError):to.attach([ONE.copy()],a,i,d)
    def test_changed_edition_prevents_publication(self):
        tables={'Addresses':[ADDRESS],'Investigations':[CASE],'Deficiencies':[DETAIL]}
        with patch.object(to,'files',side_effect=[tables,{}]):
            with self.assertRaisesRegex(ValueError,'changed'):
                to.collect({},[ONE.copy()],None,load=lambda table:table)
    def test_map_links_require_registration_and_address(self):
        cfg={'enforcement':{'mapLayer':'https://example.org/test'}}
        def query(url,**kwargs):
            if not url.endswith('/query'):
                return {'editingInfo':{'dataLastEditDate':0},'maxRecordCount':1000}
            if kwargs.get('returnCountOnly'):return dict(count=1)
            return {'features':[{'attributes':dict(OBJECTID=1,RSN=400,GEOID='809',SITE_ADDRESS='10 EXAMPLE RD')}]}
        good=ONE.copy()
        others=[dict(ONE,address='11 EXAMPLE RD'),dict(ONE,evaluations=[{'id':'6'}])]
        to.report_links(cfg,[good,*others],query)
        self.assertEqual(good['report'],'809')
        with self.assertRaisesRegex(ValueError,'No matching'):
            to.report_links(cfg,others,query)
        for b in others:self.assertNotIn('report',b)
    def test_saved_files_reconcile(self):
        data=json.loads((ROOT/'web/data/toronto.json').read_text())
        files=[f for b in data['records'] for f in b['files']]
        self.assertEqual(data['enforcement']['files'],len(files))
        self.assertEqual(len(files),len({f['id'] for f in files}))
        self.assertEqual(data['enforcement']['addresses'],sum(bool(b['files']) for b in data['records']))
        for file in files:
            self.assertEqual(set(file),{'id','kind','date','topic','state','deficiencies'})
