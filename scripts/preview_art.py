"""Regenerate the checked-in social previews with the existing browser test tools."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

WEB=Path(__file__).resolve().parents[1]/'web'
ARTWORK=[
    ('preview','rowhouses','Building Report','Find rental records before the viewing.'),
    ('preview-toronto','toronto','Toronto rental orders','Compare notices, orders and RentSafeTO visits.')
]


def render():
    with sync_playwright() as driver:
        browser=driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
        page=browser.new_page(viewport={"width":1200,"height":630})
        for name,art,title,text in ARTWORK:
            svg=(WEB/(art+'.svg')).read_text()
            page.set_content(f"""<!doctype html><meta charset="utf-8">
            <style>
            body{{margin:0;text-align:center;background:#fff8ed;color:#263f36;font:500 35px system-ui}}
            header{{padding:29px 0 8px;font:700 25px monospace;letter-spacing:.11em;text-transform:uppercase;color:#a23920}}
            h1{{margin:0 0 8px;color:#742f1c;font:700 95px/1.03 Georgia,serif;letter-spacing:-.052em}}
            svg{{display:block;position:absolute;left:50%;transform:translateX(-50%);bottom:39px;height:342px}}
            </style>
            <header>CoolCode.ca · {'Building Report' if art=='toronto' else 'Municipal records'}</header>
            <h1>{title}</h1>{text}{svg}""")
            page.screenshot(path=str(WEB/(name+'.png')))
        browser.close()


if __name__=='__main__':
    render()
