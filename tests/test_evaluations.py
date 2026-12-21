import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from evaluations import collect_evaluations, toronto, montreal, PARTS

TO={"_id":1,"SITE ADDRESS":"10 KING ST UNIT A","WARDNAME":"Centre","RSN":"11",
    "EVALUATION COMPLETED ON":"2024-01-01","CURRENT BUILDING EVAL SCORE":"81.1",
    "PROACTIVE BUILDING SCORE":"83","CURRENT REACTIVE SCORE":"-2","NO OF AREAS EVALUATED":35,"CONFIRMED UNITS":"100"}
MT=dict.fromkeys(PARTS)|dict(adresse="10 Rue Exemple",arrondissement="INCLUS 10-14",nombre_unite_logement="Borough",
    no_ident_uev="45",no_dossier="00123",date_inspection="2025-01-01",moy_composants_inspectes="2.5",
    fondation="2",structure="3",constat_signifie="Non")

class Evaluations(unittest.TestCase):
    def test_keep_registrations_and_dates_without_unit_suffix(self):
        later=TO|{"EVALUATION COMPLETED ON":"2026-01-01","CURRENT BUILDING EVAL SCORE":"90"}
        other=TO|{"SITE ADDRESS":"10 KING ST UNIT B","RSN":"12"}
        self.assertTrue(toronto([TO])[0]["ambiguous"])
        rows=toronto([TO,later,other])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["address"],"10 KING ST")
        self.assertEqual([e["score"] for e in rows[0]["evaluations"]],[90,81.1,81.1])
        with self.assertRaises(ValueError):toronto([TO,TO])
    def test_shifted_borough_and_missing_parts(self):
        row=montreal([MT])[0]
        self.assertEqual(row["area"],"Borough")
        visit=row["inspections"][0]
        self.assertEqual(visit["units"],45)
        self.assertEqual(visit["parts"],[2,3,None,None,None,None])
        self.assertTrue(visit["corrected"])
        self.assertFalse(visit["notice"])
        with self.assertRaises(ValueError):montreal([MT|dict(fondation="0")])
        with self.assertRaises(ValueError):montreal([MT,MT])
    def test_publication_requires_complete_pagination_and_stable_edition(self):
        settings=dict(api="",package="p",resource="r",datedResource="r")
        def run(duplicate=False,changed=False):
            dates=iter(["2026-01-01","2026-01-02" if changed else "2026-01-01"])
            def fetch(method,**params):
                if method=="package_show":
                    result=dict(resources=[dict(id="r",datastore_active=True,last_modified=next(dates))])
                else:
                    second=TO|{"_id":1 if duplicate else 2,"EVALUATION COMPLETED ON":"2025-01-01"}
                    result=dict(total=2,records=[second if params.get("offset")==1 else TO])
                return dict(success=True,result=result)
            return collect_evaluations("toronto",settings,fetch)
        self.assertEqual(len(run()[1]),2)
        with self.assertRaises(ValueError):run(duplicate=True)
        with self.assertRaises(ValueError):run(changed=True)
