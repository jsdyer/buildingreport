# Building Report

[Search municipal rental building records](https://coolcode.ca/buildingreport/) in Vancouver, British Columbia and Halifax Regional Municipality, Nova Scotia. [City guides and worked examples](https://coolcode.ca/buildingreport/cities/) are readable with JavaScript disabled.

<!-- coolcode:guide -->
Select Vancouver or Halifax and search a civic number and street. Vancouver lists licensed rental properties with at least five units that currently have outstanding bylaw issues. Halifax groups M-200 violation-section records by municipal order number, civic address and community. Closed orders remain visible. Filter by local area or community, check the dates for the selected municipality and open the matching municipal rows. The Kitsilano and Dartmouth guides illustrate the two counting methods.
<!-- /coolcode:guide -->

## Municipal sources

- The [City of Vancouver Rental Standards dataset](https://opendata.vancouver.ca/explore/assets/rental-standards-current-issues/) provides civic street number, street, outstanding issues, rental units and local area. Its published lag is generally 48 hours. Source time is the portal’s data-processing timestamp. [Open Government Licence – Vancouver](https://opendata.vancouver.ca/pages/licence/)
- The [Halifax Regional Municipality residential standards violations layer](https://www.arcgis.com/home/item.html?id=37f516111f4d4ebd81f5dbcbe6270dc6) publishes PPL&C records associated with issued M-200 orders. A separate legacy series falls outside this tool. We enumerate object IDs, verify that every requested feature came back, deduplicate by order number and group by street address plus community. Multiple bylaw sections attached to the same order count once. Dates use Atlantic local time. Missing start or completion dates remain unreported. Source time is the layer’s last edit. [Halifax Open Data Licence](https://data-hrm.hub.arcgis.com/pages/open-data-licence)
- Each result links to the municipal rows for that civic address. Searches run within the browser. The files published by Building Report omit names, unit-level addresses, postal codes, geometry, case narratives and individual order identifiers. The source’s published status and a building's total issue count serve different purposes. No comparison score is produced. Absence from an extract does not establish a building’s condition.

## Expand or customize

City names, scope, source/terms/contact links and worked-example areas are in `web/coverage.json`. To change the local example, set `example` to the exact area name in that city’s normalized JSON, then rebuild. The lookup derives its area menu from every recorded area and accepts arbitrary civic-address queries. A new municipal source requires a collector, a documented record definition, tests for its units and grouping, city controls, an independent freshness probe and a workflow step.

Run the two collectors independently with `python scripts/refresh.py vancouver` and `python scripts/refresh.py halifax`. Both use public municipal endpoints without API credentials. The individual city files under `web/data/` contain the source update, successful check timestamp, municipal row count and building aggregates. The status index repeats those times and counts for the hub. A malformed, empty or incomplete extract fails before the city snapshot is replaced. The daily collector checks both cities independently at 11:13 UTC and deploys successful captures through the Pages workflow. The repository guard is a weekly check on disabled collectors. The hub watchdog monitors each city's last successful check separately.

Run `node --test tests/*.test.mjs`, `python -m unittest discover -s tests -v` and `python scripts/build.py`. Install the pinned test dependency in `tests/browser-requirements.txt`, install Playwright Chromium and run `python tests/browser_smoke.py`. Set `CHROMIUM_PATH` for an existing Chromium executable. Serve `dist/` over HTTP to preview. Validated pushes on main publish through GitHub Pages. Website routes and both worked examples are listed in [the sitemap](https://coolcode.ca/buildingreport/sitemap.xml).

For source interpretation see [Reading Halifax and Vancouver rental records](https://coolcode.ca/field-notes/reading-halifax-vancouver-rental-records/).
