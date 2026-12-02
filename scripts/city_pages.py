"""Render both municipal editions and their geographical worked examples as static HTML."""
from collections import Counter
from html import escape
import json
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

FIELD_NOTE = "/field-notes/reading-halifax-vancouver-rental-records/"


def page(tool, route, title, description, body, prefix):
    canonical = "https://coolcode.ca" + tool["url"] + route
    schema = {"@context":"https://schema.org","@type":"WebPage","name":title,"description":description,"url":canonical}
    encoded = json.dumps(schema,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    return f"""<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · Building Report</title><meta name="description" content="{escape(description)}"><link rel="canonical" href="{escape(canonical)}">
<meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(description)}"><meta property="og:url" content="{escape(canonical)}">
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
    else:
        title = "Halifax residential standards orders by civic address"
        summary += f" Grouping rows by their municipal order number gives {sum(row['orders'] for row in records):,} distinct orders."
        statuses = Counter()
        for row in selected:
            statuses.update(row["statuses"])
        items = [("Civic addresses with published orders",len(selected)),("Distinct municipal orders",sum(row["orders"] for row in selected)), *sorted(statuses.items())]
        explanation = "An order can cite several bylaw sections. Count its municipal order number once, then group orders by civic address and community. The status breakdown uses the status the municipality recorded for each order."
        limits = "An address can have more than one closed or ongoing order. Some orders lack start or completion dates. The lookup shows the earliest and latest dates present and the number of orders with a start date. Complaints without a published order fall outside this extract."
    query = escape(urlencode({"city":city,"area":example}),quote=True)
    body = f"""<p><a href="../">All city guides</a> · <a href="../../?city={city}#lookup">Search {escape(name)} addresses</a></p>
<section class="example"><h2>Worked example in {escape(example)}</h2><p>{escape(explanation)}</p>{table(items)}
<a href="../../?{query}#lookup">Show the {escape(example)} addresses in the lookup</a></section>
<section><h2>What the city publishes</h2><p>{escape(settings['scope'])}</p><p>{escape(summary)}</p><p>{escape(limits)}</p></section>
<section><h2>Dates and municipal sources</h2><p>Municipal source updated <time>{escape(capture['source_updated_at'])}</time>. Building Report last checked this extract <time>{escape(capture['checked_at'])}</time>.</p>
<p><a href="{escape(settings['source'])}">Municipal dataset and field definitions</a> · <a href="{escape(settings['licence'])}">Source licence</a> · <a href="../../data/{city}.json">Download these building summaries (JSON)</a></p>
<p><a href="{escape(settings['help'])}">Contact the municipality about a rental building</a></p></section>"""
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
    (stage / "cities/index.html").write_text(page(tool,"cities/","Rental building records by city","Explore the two municipal sources, their coverage and a worked neighbourhood example in each city.","".join(entries),"../"),encoding="utf-8")
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for route in ["", *routes, *(entry["slug"] + "/" for entry in common)]:
        ET.SubElement(ET.SubElement(root,"url"),"loc").text = "https://coolcode.ca" + tool["url"] + route
    ET.ElementTree(root).write(stage / "sitemap.xml",encoding="utf-8",xml_declaration=True)
