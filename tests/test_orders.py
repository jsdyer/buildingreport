from pathlib import Path
from datetime import datetime, timedelta, timezone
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
        info={name:dict(updated='2026-12-20',rows=rows) for name,rows in tables.items()}
        with patch.object(to,'files',side_effect=[info,{}]):
            with self.assertRaisesRegex(ValueError,'changed'):
                to.collect({},[ONE.copy()],None,load=lambda table:table['rows'])

    def test_split_exports_keep_only_last_verified_join_until_recovery(self):
        yesterday=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
        older='2026-12-20T20:00:00Z'
        newer='2026-12-23T20:00:00Z'
        old=dict(ONE,area='Ward',report='88')
        prior=to.attach([old],[ADDRESS],[CASE],[DETAIL])
        prior['editions']=dict.fromkeys(('Addresses','Investigations','Deficiencies'),older)
        saved=dict(checked_at=yesterday,buildings=1,records=[old],enforcement=prior)
        updated=dict(CASE,CURRENT_STATUS='Order Issued')
        orphan=dict(CASE,_id='2',INVESTIGATION_ID='600')
        info={'Addresses':dict(updated=older,rows=[ADDRESS]),
              'Investigations':dict(updated=newer,rows=[updated,orphan]),
              'Deficiencies':dict(updated=older,rows=[DETAIL])}
        def run(previous=saved, **changes):
            b=dict(ONE,area='Ward')
            b.update(changes)
            with patch.object(to,'files',return_value=info),patch.object(to,'report_links',return_value='2026-12-23'):
                result=to.collect({},[b],None,load=lambda entry:entry['rows'],previous=previous)
            return result,b
        with patch('builtins.print') as notice:
            result,b=run()
        self.assertIn('Keeping orders last reconciled',notice.call_args.args[0])
        self.assertTrue(result['retained'])
        self.assertEqual(result['editions'],prior['editions'])
        self.assertEqual(result['unmatchedCounts'],dict(investigations_without_address=1,
                         address_ids_without_investigation=0,deficiency_case_ids_without_investigation=0))
        self.assertEqual(result['observedEditions']['Investigations'],newer)
        self.assertEqual(result['checked_at'],yesterday)
        self.assertEqual(b['files'][0]['state'],'Closed')
        self.assertNotIn('report',b)
        # A new evaluation check must never reset the seven-day allowance.
        saved_again=dict(saved,enforcement=dict(result,checked_at=(datetime.now(timezone.utc)-timedelta(days=8)).isoformat()))
        with self.assertRaisesRegex(ValueError,'seven-day'):run(saved_again)
        for change in (dict(area='Other'),dict(evaluations=[{'id':'500'}]),dict(ambiguous=True)):
            with self.assertRaisesRegex(ValueError,'identities'):run(**change)
        with self.assertRaises(to.UnmatchedTables):run(None)
        with self.assertRaisesRegex(ValueError,'Incomplete previous'):run(dict(saved,enforcement=dict(prior,files=2)))
        info['Investigations']['rows'].append(dict(CASE,_id='3'))
        with self.assertRaisesRegex(ValueError,'Duplicate investigation ID'):run()
        info['Investigations']['rows'].pop()
        info['Addresses']['updated']=info['Deficiencies']['updated']=newer
        with self.assertRaises(to.UnmatchedTables):run()
        info['Investigations']['rows']=[updated]
        result,b=run(saved_again)
        self.assertNotIn('retained',result)
        self.assertEqual(b['files'][0]['state'],'Order Issued')
        self.assertNotIn('unmatchedCounts',result)

    def test_complete_but_regressing_exports_cannot_replace_a_verified_edition(self):
        prior='2026-12-20T13:00:00Z'
        published=dict.fromkeys(('Addresses','Investigations','Deficiencies'),prior)
        previous=dict(enforcement=dict(editions=published))
        for table in published:
            info={k:dict(updated=prior) for k in published}
            info[table]['updated']='2026-12-19T13:00:00Z'
            with self.subTest(table=table), patch.object(to,'files',return_value=info), \
                    patch.object(to,'attach') as join, self.assertRaisesRegex(ValueError,'backwards'):
                to.collect({},[ONE.copy()],None,load=lambda entry:[],previous=previous)
            join.assert_not_called()

    def test_only_counts_cross_the_unmatched_boundary(self):
        addresses=[ADDRESS,dict(ADDRESS,_id='2',INVESTIGATION_ID='750')]
        details=[dict(DETAIL,_id='2',INVESTIGATION_ID='888'),dict(DETAIL,_id='3',INVESTIGATION_ID='888')]
        with self.assertRaises(to.UnmatchedTables) as failure:
            to.attach([ONE.copy()],addresses,[CASE],details)
        self.assertEqual(failure.exception.counts,dict(investigations_without_address=0,
                         address_ids_without_investigation=1,deficiency_case_ids_without_investigation=1))
        self.assertNotIn('888',str(failure.exception))

    def test_retention_status_reports_attempt_and_clears_after_recovery(self):
        from tempfile import TemporaryDirectory
        import refresh
        editions={'Investigations':'2026-12-20T10:00:00Z'}
        observed={'Investigations':'2026-12-21T10:00:00Z'}
        counts=to.UnmatchedTables(5,2,1).counts
        cases=dict(retained=True,checked_at='2026-12-20T11:00:00Z',editions=editions,
                   observedEditions=observed,unmatchedCounts=counts)
        capture=dict(enforcement=cases,checked_at='2026-12-21T11:00:00Z',
                     source_updated_at='2026-12-21T10:05:00Z',source_rows=1,buildings=1)
        with TemporaryDirectory() as tmp, patch.object(refresh,'DATA',Path(tmp)), \
                patch.object(refresh,'collect',return_value=capture),patch('builtins.print'):
            def check():
                refresh.refresh('toronto')
                return json.loads((Path(tmp)/'status.json').read_text())['toronto']
            old=check()
            self.assertEqual(old['enforcement_unmatched'],counts)
            self.assertEqual(old['enforcement_observed'],observed)
            self.assertEqual(old['enforcement_checked_at'],cases['checked_at'])
            self.assertEqual(old['enforcement_updated_at'],editions['Investigations'])
            capture['enforcement']=dict(editions=observed)
            new=check()
            self.assertNotIn('enforcement_unmatched',new)
            self.assertNotIn('enforcement_observed',new)
            self.assertEqual(new['enforcement_checked_at'],capture['checked_at'])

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
