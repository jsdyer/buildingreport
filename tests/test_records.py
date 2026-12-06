import json
from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs, urlparse
from xml.etree.ElementTree import parse
from tempfile import TemporaryDirectory
import shutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "scripts"))
from refresh import vancouver, halifax, local_date, VFIELDS
from city_pages import publish_city_pages


def violation(order="A", location="12 EXAMPLE ST, NORTH, NS", status="Closed", start=None):
    return {"LOCATION":location,"ENFORCEMENT_NUMBER":order,"ENFORCEMENT_STATUS":status,
            "ENFORCEMENT_START_DATE":start,"ENFORCEMENT_COMPLETED_DATE":None,"EXCLUDED":"private fixture"}


class RecordsTests(unittest.TestCase):
    def test_halifax_counts_orders_once_and_keeps_communities_separate(self):
        a = violation()
        rows = halifax([a,dict(a),violation("B",status="In Progress",start=1672531200000),
                        violation("C","12 EXAMPLE ST, SOUTH, NS B3A 1A1")])
        self.assertEqual(len(rows),2)
        first,second = rows
        self.assertEqual(first["orders"],2)
        self.assertEqual(first["statuses"],{"Closed":1,"In Progress":1})
        self.assertEqual(first["datedStarts"],1)
        self.assertEqual(first["firstStart"],"2022-12-31")
        self.assertIsNone(second["latestCompletion"])
        self.assertNotIn("private fixture",json.dumps(rows))
        self.assertNotIn("B3A",json.dumps(rows))
        source_fields=parse_qs(urlparse(first["url"]).query)["outFields"][0].split(",")
        self.assertIn("ENFORCEMENT_NUMBER",source_fields)
        self.assertNotIn("ENFORCEMENT_NUMBER",first)

    def test_conflicting_order_data_and_unit_address_stop_publication(self):
        for bad in [violation(status="Other"),violation(location="12 EXAMPLE ST, SOUTH, NS"),
                    violation(location="12 EXAMPLE ST APT 4, NORTH, NS")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                halifax([violation(),bad])
        self.assertIsNone(local_date(None))

    def test_vancouver_uses_only_aggregate_fields_and_preserves_missing_units(self):
        v={"streetnumber":"12","street":"O'NEILL STREET","totaloutstanding":0,"totalunits":None,"geo_local_area":None,"EXCLUDED":"private fixture"}
        row = vancouver([v])[0]
        self.assertIsNone(row["units"])
        self.assertEqual(row["issues"],0)
        self.assertNotIn("private fixture",json.dumps(row))
        params = parse_qs(urlparse(row["url"]).query)
        self.assertEqual(params["select"],[VFIELDS])
        self.assertIn("O''NEILL",params["where"][0])
        for bad in [dict(v,totaloutstanding=-1),dict(v,streetnumber=None)]:
            with self.assertRaises(ValueError):
                vancouver([bad])
        with self.assertRaises(ValueError):
            vancouver([v,v])

    def test_deployed_captures_reconcile_and_have_independent_freshness(self):
        status=json.loads((ROOT / "web/data/status.json").read_text())
        for city in json.loads((ROOT/"web/coverage.json").read_text()):
            data=json.loads((ROOT / f"web/data/{city}.json").read_text())
            for field in ("checked_at","source_updated_at","source_rows","buildings"):
                self.assertEqual(status[city][field],data[field])
            records=data["records"]
            self.assertEqual(len(records),data["buildings"])
            self.assertEqual(len({(r["address"],r["area"]) for r in records}),len(records))
            self.assertGreaterEqual(data["source_rows"],len(records))
            if city in ("toronto","montreal"):
                field="evaluations" if city=="toronto" else "inspections"
                self.assertEqual(sum(len(r[field]) for r in records),data["source_rows"])
                for row in records:
                    dates=[e["date"] for e in row[field]]
                    self.assertEqual(dates,sorted(dates,reverse=True))
            if city=="halifax":
                for row in records:
                    self.assertEqual(row["orders"],sum(row["statuses"].values()))
                    self.assertGreaterEqual(row["orders"],row["datedStarts"])

    def test_city_guides_have_canonicals_worked_results_and_field_note(self):
        with TemporaryDirectory() as folder:
            stage=Path(folder)
            shutil.copytree(ROOT/"web/data",stage/"data")
            shutil.copy(ROOT/"web/coverage.json",stage)
            tool=json.loads((ROOT/"tool.json").read_text())
            publish_city_pages(stage,tool,[])
            urls=[node.text for node in parse(stage/"sitemap.xml").findall(".//{*}loc")]
            for city,settings in json.loads((stage/"coverage.json").read_text()).items():
                area=settings["example"].replace(" ","+")
                page=(stage/f"cities/{city}/index.html").read_text()
                self.assertIn(f'<link rel="canonical" href="https://coolcode.ca/buildingreport/cities/{city}/">',page)
                self.assertIn("<table>",page)
                self.assertIn(f"area={area}",page)
                self.assertIn("reading-halifax-vancouver-rental-records",page)
                self.assertIn(f"https://coolcode.ca/buildingreport/cities/{city}/",urls)
