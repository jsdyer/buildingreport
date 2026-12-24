"""Exercise the offline build under a project subpath at desktop and phone widths."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass


def main():
    screens=ROOT/"browser-checks"
    screens.mkdir(exist_ok=True)
    data=json.loads((ROOT/"web/data/vancouver.json").read_text())
    chosen=data["records"][0]
    config=json.loads((ROOT/"web/coverage.json").read_text())
    hrm=json.loads((ROOT/"web/data/halifax.json").read_text())
    example=config["halifax"]["example"]
    area_count=sum(row["area"]==example for row in hrm["records"])
    with tempfile.TemporaryDirectory() as temp:
        shutil.copytree(ROOT/"dist",Path(temp)/"buildingreport")
        server=ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=temp))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            base=f"http://127.0.0.1:{server.server_port}/buildingreport/"
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
                page=browser.new_page(viewport={"width":1200,"height":900})
                errors=[]
                page.on("pageerror",lambda err:errors.append(str(err)))
                page.goto(base)
                expect(page.locator("#status")).to_contain_text(f"{data['buildings']} matching")
                box=page.locator("#q")
                choices=page.locator("#suggestions")
                box.fill(chosen["address"])
                expect(box).to_have_attribute("aria-expanded","true")
                expect(choices.locator("li").first).to_contain_text(chosen["address"])
                box.press("Escape")
                expect(choices).to_be_hidden()
                expect(box).to_have_value(chosen["address"])
                box.press("ArrowDown")
                expect(box).to_have_attribute("aria-activedescendant","address-0")
                box.press("Enter")
                expect(choices).to_be_hidden()
                expect(page.locator("#results-heading")).to_be_focused()
                expect(page.locator("article h3").first).to_have_text(chosen["address"])
                assert page.url == base
                page.locator("#edit").click()
                expect(box).to_be_focused()
                page.locator("#q").fill(chosen["address"])
                page.locator("#q").press("Enter")
                expect(page.locator("article h3").first).to_have_text(chosen["address"])
                expect(page.locator("article a").first).to_have_attribute("href",chosen["url"])
                page.screenshot(path=str(screens/"desktop.png"))
                page.locator("#q").fill("999999999 Completely Absent")
                page.locator("#q").press("Enter")
                expect(page.locator("#status")).to_contain_text("No matching address")
                expect(page.locator("article")).to_have_count(0)
                page.locator("#clear").click()
                expect(page.locator("#status")).to_contain_text(f"{data['buildings']} matching")
                if data["buildings"]>8:
                    page.locator("#next").click()
                    expect(page.locator("#status")).to_contain_text("Showing 9")
                    page.locator("#prev").click()
                page.goto(base+"?city=halifax&area=UnlistedExampleCommunity")
                expect(page.locator("#status")).to_contain_text("No matching address")
                page.set_viewport_size({"width":390,"height":844})
                page.goto(base+"cities/halifax/")
                expect(page.get_by_role("heading",name=f"Worked example in {example}")).to_be_visible()
                page.get_by_role("link",name=f"Show the {example} addresses in the lookup").click()
                if area_count:
                    expect(page.locator("#status")).to_contain_text(f"{area_count} matching")
                    expect(page.locator("article").first).to_contain_text("Distinct orders")
                else:
                    expect(page.locator("#status")).to_contain_text("No matching address")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                page.screenshot(path=str(screens/"mobile.png"))
                page.locator("#city").select_option("vancouver")
                expect(page.locator("#area")).to_have_value("")
                expect(page.locator("#status")).to_contain_text(f"{data['buildings']} matching")
                box.fill(chosen["address"])
                choices.locator("li").first.click()
                expect(page.locator("article h3").first).to_have_text(chosen["address"])
                expect(choices).to_be_hidden()
                # Hold the new city's response until the reader has typed.
                pending=[]
                page.route("**/data/toronto.json",lambda route:pending.append(route),times=1)
                address=json.loads((ROOT/"web/data/toronto.json").read_text())["records"][0]["address"]
                with page.expect_request("**/data/toronto.json"):
                    page.select_option("#city","toronto")
                box.fill(address)
                expect(choices).to_be_hidden()
                pending.pop().continue_()
                expect(choices.locator("li").first).to_contain_text(address)
                box.press("ArrowDown")
                box.press("Enter")
                expect(page.locator("article h3").first).to_have_text(address)
                expect(choices).to_be_hidden()
                page.set_viewport_size({"width":320,"height":820})
                for slug,detail in [("toronto","What went into this score?"),("montreal","See the six building parts")]:
                    city_data=json.loads((ROOT/f"web/data/{slug}.json").read_text())
                    page.goto(base+"?city="+slug)
                    expect(page.locator("#status")).to_contain_text(f"{city_data['buildings']} matching")
                    if city_data.get("enforcement",{}).get("retained"):
                        expect(page.locator("#method-files .conflict")).to_contain_text("Changes since then may be missing")
                    else:
                        expect(page.locator("#method-files .conflict")).to_have_count(0)
                    page.locator("#sample").click()
                    expect(page.locator("#q")).to_have_value(config[slug]["sample"])
                    if not page.locator("#results article").count():
                        page.locator("#clear").click()
                    page.get_by_text(detail,exact=True).first.click()
                    expect(page.locator("#results details dl").first).to_be_visible()
                    assert "datastore_search?" in page.locator("#results article a").first.get_attribute("href")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    page.screenshot(path=str(screens/f"{slug}.png"))
                    page.locator("#clear").click()
                    if slug=="toronto":
                        page.select_option("#change","lower")
                        if page.locator("#results article").count():
                            expect(page.locator("#results article").first).to_contain_text("lower")
                    else:
                        page.check("#only")
                        if page.locator("#results article").count():
                            expect(page.locator("#results article").first).to_contain_text("Yes")
                    page.locator("#guide").click()
                    expect(page.locator("h1")).to_contain_text(config[slug]["name"])
                records=json.loads((ROOT/"web/data/toronto.json").read_text())["records"]
                for width in (1200,320):
                    page.set_viewport_size({"width":width,"height":950})
                    page.goto(base+"?city=toronto")
                    expect(page.locator("#status")).to_contain_text(" matching")
                    page.locator("#comparison-sample").click()
                    expect(page.locator("#q")).to_have_value(config["toronto"]["comparisonSample"])
                    # Keep checking real city rows after the example gets a new evaluation.
                    if not page.locator(".comparison").count():
                        page.locator("#clear").click()
                    card=page.locator("#results article").first
                    name=card.locator("h3").inner_text()
                    history=next(r for r in records if r["address"]==name)["evaluations"]
                    pair=[e for e in history if e["id"]==history[0]["id"]][:2]
                    comparison=card.locator(".comparison").first
                    for index,key in enumerate(("visit","adjustment","score","areas")):
                        values=[str(e[key]) if e[key] is not None else "Unreported" for e in reversed(pair)]
                        expect(comparison.locator("tbody tr").nth(index).locator("td")).to_have_text(values)
                    comparison.locator("summary").click()
                    expect(comparison.locator("a")).to_have_count(len(pair))
                    for i,e in enumerate(pair):
                        link=comparison.locator("a").nth(i)
                        expect(link).to_contain_text(e["date"])
                        assert e["date"] in link.get_attribute("href")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    comparison.screenshot(path=str(screens/f"toronto-comparison-{width}.png"))
                    page.locator("#clear").click()
                    for mode in ("opposite","flat"):
                        page.select_option("#change",mode)
                        if page.locator("#results article").count():
                            expect(page.locator(".comparison").first).to_be_visible()
                toronto=json.loads((ROOT/"web/data/toronto.json").read_text())
                example=next((b for b in toronto["records"] if b["address"].lower()==config["toronto"]["comparisonSample"].lower()),None)
                target=example if example and example["files"] else next(b for b in toronto["records"] if b["files"])
                for width in (1280,390,320):
                    page.set_viewport_size({"width":width,"height":920})
                    page.goto(base+"toronto-rental-orders/")
                    expect(page.locator("#city")).to_have_value("toronto")
                    expect(page.locator("#q")).to_have_value(config["toronto"]["comparisonSample"])
                    if target is not example:
                        page.locator("#q").fill(target["address"])
                        page.locator("#q").press("Enter")
                    expect(page.locator(".counts strong").first).to_have_text(str(len(target["files"])))
                    page.screenshot(path=str(screens/f"files-{width}.png"))
                    if page.locator(".jump").count():
                        page.locator(".jump button").first.click()
                        assert page.evaluate("document.activeElement.tagName==='H4'")
                        page.locator(".jump button").last.click()
                        assert page.locator(".viewing details").first.evaluate("d=>d.open")
                        page.locator(".viewing summary").first.click()
                    details=page.locator(".timeline").first
                    if not details.get_attribute("open") and not details.evaluate("d=>d.open"):
                        details.locator("summary").click()
                    expect(details.locator("ol li")).to_have_count(len(target["files"]))
                    if details.locator("button[value=closed]").count():
                        details.locator("button[value=closed]").click()
                        expect(details.locator("ol li")).to_have_count(sum(f["state"]=="Closed" for f in target["files"]))
                    details.locator("button[value=all]").click()
                    expect(details.locator("ol li").first).to_contain_text(target["files"][0]["date"])
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    first=page.locator(".viewing").first
                    first.locator("summary").click()
                    page.evaluate("""() => {
                      Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:s=>{window.testCopy=s}}});
                      window.print=()=>{window.testPrint=document.querySelector('.one-address').textContent}
                    }""")
                    first.get_by_text("Copy notes",exact=True).click()
                    first.get_by_text("Print one address",exact=True).click()
                    assert page.evaluate("window.testCopy===window.testPrint && window.testCopy.includes('Questions for the viewing')")
                    assert not page.locator(".one-address").count()
                    assert page.locator(".viewing a").first.get_attribute("href").startswith("/elevatordiary/#q=")
                    page.locator("#clear").click()
                    page.select_option("#filing","after")
                    expected=sum(any(f["date"]>b["evaluations"][0]["date"] for f in b["files"]) for b in toronto["records"])
                    if expected:expect(page.locator("#status")).to_contain_text(f"{expected} matching")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    page.locator("#clear").click()
                    expect(page.locator("#filing")).to_have_value("")
                page.goto(base)
                page.locator(".filing-start").click()
                expect(page.locator("link[rel=canonical]")).to_have_attribute("href","https://coolcode.ca/buildingreport/toronto-rental-orders/")
                expect(page.locator('meta[property="og:image"]')).to_have_attribute("content","https://coolcode.ca/buildingreport/preview-toronto.png")
                assert page.locator('script[type="application/ld+json"]').evaluate("el=>JSON.parse(el.textContent)['@graph'][0].url")=="https://coolcode.ca/buildingreport/toronto-rental-orders/"
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown()
    print("Browser checks passed for address, missing record, reset, pagination, city switching and mobile worked example")


if __name__=="__main__":
    main()
