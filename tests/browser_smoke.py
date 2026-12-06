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
                page.set_viewport_size({"width":320,"height":820})
                for slug,detail in [("toronto","What went into this score?"),("montreal","See the six building parts")]:
                    city_data=json.loads((ROOT/f"web/data/{slug}.json").read_text())
                    page.goto(base+"?city="+slug)
                    expect(page.locator("#status")).to_contain_text(f"{city_data['buildings']} matching")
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
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown()
    print("Browser checks passed for address, missing record, reset, pagination, city switching and mobile worked example")


if __name__=="__main__":
    main()
