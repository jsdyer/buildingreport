"""Collect privacy-minimized civic-address summaries from municipal open data."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from evaluations import collect_evaluations
import toronto_orders

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web/data"
CITIES = json.loads((ROOT / "web/coverage.json").read_text())
VAN = "https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets/rental-standards-current-issues"
HRM = "https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services/PPLC_Residential_Standards_Violations/FeatureServer/0"
VFIELDS = "streetnumber,street,totaloutstanding,totalunits,geo_local_area"
HFIELDS = "OBJECTID,LOCATION,ENFORCEMENT_NUMBER,ENFORCEMENT_STATUS,ENFORCEMENT_START_DATE,ENFORCEMENT_COMPLETED_DATE"


def fetch(url, **params):
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers={"User-Agent":"CoolCode Building Report (https://coolcode.ca/buildingreport/)"})
    with urlopen(req, timeout=60) as response:
        value = json.load(response)
    if isinstance(value, dict) and "error" in value:
        raise ValueError("Source returned an error")
    return value


def timestamp(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def local_date(ms):
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, ZoneInfo("America/Halifax")).date().isoformat()


def required_count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Missing or invalid count")
    return value


def sql_string(value):
    return "'" + value.replace("'", "''") + "'"


def vancouver(rows):
    result = {}
    for row in rows:
        number, street = str(row["streetnumber"]).strip(), row["street"].strip()
        if not re.fullmatch(r"\d+[A-Z]?(?:-\d+[A-Z]?)?", number, re.I) or not street:
            raise ValueError("Unrecognized Vancouver civic address")
        address = f"{number} {street}"
        if address in result:
            raise ValueError("Duplicate Vancouver address needs reconciliation")
        units = row["totalunits"]
        result[address] = {"address":address, "area":row["geo_local_area"], "issues":required_count(row["totaloutstanding"]),
                           "units": None if units is None else required_count(units),
                           "url":VAN + "/records?" + urlencode({"select":VFIELDS,"where":"streetnumber = " + sql_string(number) + " AND street = " + sql_string(street)})}
    return sorted(result.values(), key=lambda b:b["address"])


def halifax(rows):
    groups = defaultdict(dict)
    order_address = {}
    for row in rows:
        location = [part.strip() for part in row["LOCATION"].split(",")]
        if len(location) != 3 or not re.fullmatch(r"NS(?:\s+[A-Z]\d[A-Z]\s?\d[A-Z]\d)?", location[2], re.I):
            raise ValueError("Review Halifax address format")
        address, community = location[:2]
        if not re.match(r"^\d+[A-Z]?\s", address) or re.search(r"\b(?:APT|UNIT|SUITE|ROOM)\b|#", address,re.I) or not community:
            raise ValueError("Review civic address before publishing")
        key = (address, community)
        order = row["ENFORCEMENT_NUMBER"]
        status = (row["ENFORCEMENT_STATUS"] or "").strip()
        if not order or not status or order_address.setdefault(order,key) != key:
            raise ValueError("Missing or conflicting order identity")
        fields = (status, local_date(row["ENFORCEMENT_START_DATE"]), local_date(row["ENFORCEMENT_COMPLETED_DATE"]))
        if groups[key].setdefault(order,fields) != fields:
            raise ValueError("Conflicting status or dates within one order")
    result = []
    for (address, community), orders in sorted(groups.items()):
        statuses = dict(sorted(Counter(v[0] for v in orders.values()).items()))
        starts = [v[1] for v in orders.values() if v[1]]
        ends = [v[2] for v in orders.values() if v[2]]
        where = "LOCATION LIKE '" + (address + ", " + community + ",").replace("'","''") + "%'"
        result.append({"address":address, "area":community.title(), "orders":len(orders), "statuses":statuses,
                       "firstStart":min(starts,default=None), "latestStart":max(starts,default=None),
                       "latestCompletion":max(ends,default=None), "datedStarts":len(starts),
                       "url":HRM + "/query?" + urlencode({"where":where,"outFields":"ENFORCEMENT_NUMBER,ENFORCEMENT_STATUS,ENFORCEMENT_START_DATE,ENFORCEMENT_COMPLETED_DATE,VIOLATION_BYLAW_SECTION","returnGeometry":"false","f":"pjson"})})
    return result


def collect(city):
    if city == "vancouver":
        info = fetch(VAN)["metas"]["default"]
        rows = fetch(VAN + "/exports/json", select=VFIELDS)
        if len(rows) != info["records_count"]:
            raise ValueError("The Vancouver extract and published row count differ")
        updated = datetime.fromisoformat(info["data_processed"]).astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
        buildings = vancouver(rows)
    elif city == "halifax":
        info = fetch(HRM, f="json")
        ids = fetch(HRM + "/query", where="1=1",returnIdsOnly="true",f="json")["objectIds"]
        rows = []
        size = min(info["maxRecordCount"],250)
        for i in range(0,len(ids),size):
            page = fetch(HRM + "/query",objectIds=",".join(map(str,ids[i:i+size])),outFields=HFIELDS,returnGeometry="false",f="json")
            rows.extend(row["attributes"] for row in page["features"])
        if len(rows) != len(set(ids)) or {r["OBJECTID"] for r in rows} != set(ids):
            raise ValueError("Incomplete Halifax export")
        updated = timestamp(info["editingInfo"]["lastEditDate"])
        buildings = halifax(rows)
    else:
        updated,rows,buildings=collect_evaluations(city,CITIES[city],fetch)
    if not rows or not buildings:
        raise ValueError("Review the empty source before replacing the last successful capture")
    extra={}
    if city=="toronto":
        path=DATA/"toronto.json"
        previous=json.loads(path.read_text()) if path.exists() else None
        extra["enforcement"]=toronto_orders.collect(CITIES[city],buildings,fetch,previous=previous)
    return {**extra,"city":city,"checked_at":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
            "source_updated_at":updated,"source_rows":len(rows),"buildings":len(buildings),"records":buildings}


def write(path, value):
    with NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf-8",delete=False) as tmp:
        json.dump(value,tmp,ensure_ascii=False,separators=(",",":"),allow_nan=False)
        tmp.write("\n")
    Path(tmp.name).replace(path)


def refresh(city):
    capture = collect(city)
    write(DATA / (city + ".json"), capture)
    status = {}
    for name in CITIES:
        path = DATA / (name + ".json")
        if path.exists():
            record = json.loads(path.read_text())
            status[name] = {k:record[k] for k in ("checked_at","source_updated_at","source_rows","buildings")}
            if name=="toronto" and "enforcement" in record:
                orders=record["enforcement"]
                status[name].update(enforcement_retained=orders.get("retained",False),
                                    enforcement_checked_at=orders.get("checked_at",record["checked_at"]),
                                    enforcement_updated_at=orders["editions"]["Investigations"])
                if orders.get("retained") and "unmatchedCounts" in orders:
                    status[name].update(enforcement_unmatched=orders["unmatchedCounts"],
                                        enforcement_observed=orders["observedEditions"])
    write(DATA / "status.json",status)
    print(f"{city}: {capture['buildings']} published building addresses from {capture['source_rows']} source rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("city",choices=CITIES)
    refresh(parser.parse_args().city)
