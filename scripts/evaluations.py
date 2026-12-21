"""Keep Toronto evaluations and Montréal inspections on their own municipal scales."""
from datetime import date, datetime, timezone
import math
import re

FIELDS = {
    "toronto": "_id,RSN,SITE ADDRESS,WARDNAME,CONFIRMED UNITS,EVALUATION COMPLETED ON,CURRENT BUILDING EVAL SCORE,NO OF AREAS EVALUATED,PROACTIVE BUILDING SCORE,CURRENT REACTIVE SCORE",
    "montreal": "_id,no_dossier,date_inspection,fondation,structure,enveloppe,ouvertures,saillies,interieur,moy_composants_inspectes,constat_signifie,adresse,arrondissement,nombre_unite_logement,no_ident_uev",
}
PARTS = ("fondation","structure","enveloppe","ouvertures","saillies","interieur")


def number(raw, low=0, high=100, integer=False):
    if raw is None or raw == "":
        return None
    value = float(raw)
    if not math.isfinite(value) or not low <= value <= high or (integer and not value.is_integer()):
        raise ValueError("Invalid municipal measurement")
    return int(value) if value.is_integer() else value


def count(raw):
    return number(raw,0,100000,True)


def civic(address):
    if not re.match(r"^\d",address) or re.search(r"\b(APT|UNIT|SUITE|ROOM|APPARTEMENT)\b|#",address,re.I):
        raise ValueError("Review civic address before publication")
    return address


def group(groups,key,kind):
    address,area = key
    if not area or not address:
        raise ValueError("Missing area or address")
    return groups.setdefault(key,dict(address=civic(address),area=area,**{kind:[]}))[kind]


def toronto(rows):
    groups, identities, seen = {}, {}, set()
    for row in rows:
        # A few registrations share a street address but have lettered unit suffixes.
        address = re.sub(r" UNIT [A-Z0-9]+$","",row["SITE ADDRESS"].strip(),flags=re.I)
        key = (address,row["WARDNAME"].strip())
        code = str(row["RSN"])
        day = date.fromisoformat(row["EVALUATION COMPLETED ON"]).isoformat()
        if not code.isdigit() or identities.setdefault(code,key)!=key or (code,day) in seen:
            raise ValueError("Conflicting Toronto building or evaluation identity")
        seen.add((code,day))
        group(groups,key,"evaluations").append(dict(id=code,date=day,units=count(row["CONFIRMED UNITS"]),
            score=number(row["CURRENT BUILDING EVAL SCORE"]),areas=count(row["NO OF AREAS EVALUATED"]),
            visit=number(row["PROACTIVE BUILDING SCORE"]),adjustment=number(row["CURRENT REACTIVE SCORE"],-100,0)))
        if address != row["SITE ADDRESS"].strip():
            groups[key]["ambiguous"]=True
    for building in groups.values():
        building["evaluations"].sort(key=lambda r:r["date"],reverse=True)
    return [groups[k] for k in sorted(groups)]


def montreal(rows):
    groups, seen = {}, set()
    for row in rows:
        area,units = row["arrondissement"].strip(),row["nombre_unite_logement"]
        # Two address annotations spill into the borough column in the published file.
        shifted = area.startswith(("INCLUS ","(INCLUS "))
        if shifted:
            if not units or not re.search(r"[A-Za-z]",units) or not str(row["no_ident_uev"]).isdigit():
                raise ValueError("Review shifted Montréal address fields")
            area,units = units.strip(),row["no_ident_uev"]
        code = str(row["no_dossier"])
        if not code.isdigit() or code in seen:
            raise ValueError("Invalid or repeated Montréal file number")
        seen.add(code)
        entry = dict(id=code,date=date.fromisoformat(row["date_inspection"]).isoformat(),units=count(units),
                     mean=number(row["moy_composants_inspectes"],1,6),
                     parts=[number(row[p],1,6,True) for p in PARTS],
                     notice={"Oui":True,"Non":False,None:None,"":None}[row["constat_signifie"]])
        if shifted:
            entry["corrected"] = True
        group(groups,(row["adresse"].strip(),area),"inspections").append(entry)
    for building in groups.values():
        building["inspections"].sort(key=lambda r:r["date"],reverse=True)
    return [groups[k] for k in sorted(groups)]


def collect_evaluations(city,settings,fetch):
    def portal(method,**params):
        response=fetch(settings["api"]+method,**params)
        if response.get("success") is not True:
            raise ValueError("Municipal portal refused the request")
        return response["result"]

    def edition():
        package=portal("package_show",id=settings["package"])
        resources={r["id"]:r for r in package["resources"]}
        if not resources[settings["resource"]]["datastore_active"]:
            raise ValueError("Municipal table no longer active")
        raw=resources[settings["datedResource"]]["last_modified"]
        stamp=datetime.fromisoformat(raw)
        if stamp.tzinfo is None:
            stamp=stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")

    updated=edition()
    rows=[]
    total=None
    while total is None or len(rows)<total:
        params=dict(resource_id=settings["resource"],limit=10000,sort="_id asc",fields=FIELDS[city])
        if rows:
            params["offset"]=len(rows)
        page=portal("datastore_search",**params)
        if total is None:
            total=page["total"]
        if page.get("total_was_estimated") or total!=page["total"] or not page["records"]:
            raise ValueError("Incomplete or changing municipal table")
        rows.extend(page["records"])
    if len(rows)!=total or len({r["_id"] for r in rows})!=total or edition()!=updated:
        raise ValueError("Municipal rows or edition changed during collection")
    return updated,rows,{"toronto":toronto,"montreal":montreal}[city](rows)
