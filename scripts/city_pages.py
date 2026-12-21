"""Render municipal editions and their geographical worked examples as static HTML."""
from collections import Counter
from html import escape
import json
from pathlib import Path
from urllib.parse import urlencode
from search_metadata import preview_tags
from xml.etree import ElementTree as ET

FIELD_NOTE = "/field-notes/reading-halifax-vancouver-rental-records/"


def page(tool, route, title, description, body, prefix):
    canonical = "https://coolcode.ca" + tool["url"] + route
    schema = {"@context":"https://schema.org","@type":"WebPage","name":title,"description":description,"url":canonical}
    encoded = json.dumps(schema,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    return f"""<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · Building Report</title><meta name="description" content="{escape(description)}"><link rel="canonical" href="{escape(canonical)}">
<meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(description)}"><meta property="og:url" content="{escape(canonical)}">
<meta property="og:type" content="website">{preview_tags(canonical)}
<script type="application/ld+json">{encoded}</script><link rel="stylesheet" href="{prefix}style.css">
<script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></head><body data-tool-id="{escape(tool['id'])}">
<a class="skip" href="#main">Skip to content</a><header><a href="{prefix}">← Building Report</a><a href="https://coolcode.ca/">CoolCode.ca</a></header>
<main id="main"><h1>{escape(title)}</h1><p class="intro">{escape(description)}</p>{body}</main>
<footer><a href="{FIELD_NOTE}">How to read Halifax and Vancouver rental records</a> · <a href="{escape(tool['source'])}">Source and methods</a></footer></body></html>"""


def table(items):
    return "<table><thead><tr><th scope=\"col\">Measure</th><th scope=\"col\">Count</th></tr></thead><tbody>" + "".join(
        f'<tr><th scope="row">{escape(label)}</th><td>{value:,}</td></tr>' for label,value in items) + "</tbody></table>"


def guide(city, settings, capture):
    records = capture["records"]
    example = settings["example"]
    selected = [row for row in records if row["area"] == example]
    name = settings["name"]
    summary = f"{capture['source_rows']:,} municipal source rows cover {len(records):,} civic addresses."
    if city == "vancouver":
        title = "Vancouver rental buildings with outstanding bylaw issues"
        summary += f" The city records {sum(row['issues'] for row in records):,} outstanding issues in this edition."
        items = [("Listed civic addresses",len(selected)),("Outstanding bylaw issues",sum(row["issues"] for row in selected))]
        explanation = "Each row represents a listed property. Add the outstanding issue counts across the selected addresses. Multiple issues can belong to the same building. The number of rental units describes the property as a whole."
        limits = "The rental standards database covers a subset of licensed properties. A missing address can reflect that scope, the timing of updates or an address variation. The city does not publish a condition grade here."
    elif city == "halifax":
        title = "Halifax residential standards orders by civic address"
        summary += f" Grouping rows by their municipal order number gives {sum(row['orders'] for row in records):,} distinct orders."
        statuses = Counter()
        for row in selected:
            statuses.update(row["statuses"])
        items = [("Civic addresses with published orders",len(selected)),("Distinct municipal orders",sum(row["orders"] for row in selected)), *sorted(statuses.items())]
        explanation = "An order can cite several bylaw sections. Count its municipal order number once, then group orders by civic address and community. The status breakdown uses the status the municipality recorded for each order."
        limits = "An address can have more than one closed or ongoing order. Some orders lack start or completion dates. The lookup shows the earliest and latest dates present and the number of orders with a start date. Complaints without a published order fall outside this extract."
    elif city == "toronto":
        title = "Toronto apartment evaluation scores by address"
        changes=Counter()
        for row in selected:
            by_id={}
            for e in row["evaluations"]:
                by_id.setdefault(e["id"],[]).append(e["score"])
            for scores in by_id.values():
                if len(scores)<2 or None in scores[:2]:
                    changes["unpaired"]+=1
                else:
                    a,b=scores[:2]
                    changes["higher" if a>b else "lower" if a<b else "same"]+=1
        items=[("Street addresses",len(selected)),("Building registrations",sum(changes.values())),
               ("Latest score higher",changes["higher"]),("Latest score lower",changes["lower"]),
               ("Same score",changes["same"]),("No pair of scores",changes["unpaired"])]
        explanation="Did the score go up or down between the last two evaluations? Follow each building registration separately. A street address can have several registrations. A single evaluation gives no direction of change."
        limits="An officer checks items such as hallway lighting, elevators and shared spaces. Orders or notices can reduce the score. Open a building to see the city’s figures and earlier scores. The areas checked can vary between visits. Earlier evaluations under the old method are outside this tool."
    elif city == "montreal":
        title = "Montréal preventive housing inspections by address"
        visits=[e for row in selected for e in row["inspections"]]
        items=[("Listed addresses",len(selected)),("Preventive inspections",len(visits)),
               ("Visits with an offence notice without prior warning",sum(e["notice"] is True for e in visits)),
               ("Visits with all six parts rated",sum(None not in e["parts"] for e in visits)),
               ("Visits without a reported average",sum(e["mean"] is None for e in visits))]
        explanation="How much did the inspector actually see? Open an address and count the parts with ratings. An average of 2 based on two visible parts tells you less than the same average across all six. A blank can mean a part was hidden or under renovation."
        limits="The notice field covers offences cited without prior warning after a preventive inspection. A No leaves open the possibility of other action. The programme began with a pilot in 2024. These records cover selected visits and cannot establish the condition of every rental home in a borough."
    else:
        raise ValueError("Add a municipal guide for "+city)
    query = escape(urlencode({"city":city,"area":example}),quote=True)
    extra=""
    if settings.get("sample"):
        sample=escape(urlencode({"city":city,"q":settings["sample"]}),quote=True)
        extra=f'<p><a href="../../?{sample}#lookup">Try {escape(settings["sample"])}</a></p>'
        if city=="toronto":
            extra+='<p><a href="../../toronto-rental-orders/">Check dated Toronto orders and notices alongside the score</a></p>'
            extra+=f'<a href="../../?{query}&amp;change=lower#lookup">See addresses where a score fell</a>'
        else:
            extra+=f'<a href="../../?{query}&amp;only=1#lookup">Show addresses with an offence notice without prior warning</a>'
        dates=[e["date"] for row in records for e in row.get("evaluations",row.get("inspections",[]))]
        summary+=f" Visits range from {min(dates)} to {max(dates)}."
    credit=escape(settings.get("credit",""))
    body = f"""<p><a href="../">All city guides</a> · <a href="../../?city={city}#lookup">Search {escape(name)} addresses</a></p>
<section class="example"><h2>Worked example in {escape(example)}</h2><p>{escape(explanation)}</p>{table(items)}
<a href="../../?{query}#lookup">Show the {escape(example)} addresses in the lookup</a>{extra}</section>
<section><h2>What the city publishes</h2><p>{escape(settings['scope'])}</p><p>{escape(summary)}</p><p>{escape(limits)}</p></section>
<section><h2>Dates and municipal sources</h2><p>Municipal source updated <time>{escape(capture['source_updated_at'])}</time>. Building Report last checked this extract <time>{escape(capture['checked_at'])}</time>.</p>
<p><a href="{escape(settings['source'])}">Municipal dataset and field definitions</a> · <a href="{escape(settings['licence'])}">Source licence</a> · <a href="../../data/{city}.json">Download these building summaries (JSON)</a></p>
<p>{credit}</p><p><a href="{escape(settings['help'])}">Municipal housing information and help</a></p></section>"""
    return title, f"Read {name}’s published records and explore a worked example in {example}, {settings['province']}.", body


def publish_city_pages(stage, tool, common):
    settings = json.loads((stage / "coverage.json").read_text())
    routes = ["cities/"]
    entries = []
    for city, details in settings.items():
        capture = json.loads((stage / "data" / f"{city}.json").read_text())
        title, desc, body = guide(city,details,capture)
        route = f"cities/{city}/"
        routes.append(route)
        out = stage / route
        out.mkdir(parents=True)
        (out / "index.html").write_text(page(tool,route,title,desc,body,"../../"),encoding="utf-8")
        entries.append(f'<article><h2><a href="./{city}/">{escape(details["name"])}</a></h2><p>{escape(details["record"])} · {escape(details["province"])}</p><p>{escape(details["scope"])}</p></article>')
    (stage / "cities/index.html").write_text(page(tool,"cities/","Rental building records by city","Explore the municipal sources, their coverage and a worked neighbourhood example in each city.","".join(entries),"../"),encoding="utf-8")
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for route in ["", *routes, *(entry["slug"] + "/" for entry in common)]:
        ET.SubElement(ET.SubElement(root,"url"),"loc").text = "https://coolcode.ca" + tool["url"] + route
    ET.ElementTree(root).write(stage / "sitemap.xml",encoding="utf-8",xml_declaration=True)
