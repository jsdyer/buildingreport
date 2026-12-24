"""Build the Toronto entry point from the same records the address lookup uses."""
from html import escape
from urllib.parse import urlencode
import json

SLUG='toronto-rental-orders'


def publish(stage, tool, page, render):
    data=json.loads((stage/'data/toronto.json').read_text())
    cfg=json.loads((stage/'coverage.json').read_text())['toronto']
    extra=data.get('enforcement')
    example=cfg['comparisonSample']
    record=next((row for row in data['records'] if row['address'].casefold()==example.casefold()),None)
    note=''
    if extra and record and not record.get('ambiguous'):
        files=record['files']
        visit=record['evaluations'][0]
        later=[row for row in files if row['date']>visit['date']]
        closed=sum(row['state']=='Closed' for row in files)
        held=sum(bool(row['state'] and row['state']!='Closed') for row in files)
        # Numbers are from the edition. Never assume one address keeps a given history.
        facts=[('Latest city score',str(visit['score'])+'/100' if visit['score'] is not None else 'Unreported'),
               ('Closed files',closed),('Not marked closed',held),('Issued after visit',len(later))]
        figures=''.join(f'<div><dt>{label}</dt><dd>{count}</dd></div>' for label,count in facts)
        note=f"""<section class="case-study" aria-labelledby="study-title">
            <p class="eyebrow">One address · Worked example</p>
            <h2 id="study-title">{escape(example)}</h2><dl>{figures}</dl>
            <p>RentSafeTO evaluated the building on {visit['date']}. The {extra['editions']['Investigations'][:10]} investigation file lists {len(files)} dated notices or orders at this address. An order issued after a visit cannot explain a deduction made on that visit.</p>
            <p><a href="../?city=toronto&amp;{escape(urlencode(dict(q=example)),quote=True)}#results-heading">Compare this building’s records →</a></p></section>"""
    info=''
    if extra:
        info=f"""<p>In this edition, {extra['files']:,} dated files matched {extra['addresses']:,} of {data['buildings']:,} RentSafeTO addresses. We exclude cases with multiple addresses and withhold matches for shared registrations. A missing match cannot rule out a violation.</p>
        <p>Investigation data updated {extra['editions']['Investigations'][:10]}. Evaluations updated {data['source_updated_at'][:10]}. Checked {data['checked_at'][:10]}.</p>"""
        if extra.get('retained'):
            info+=f"""<p class="conflict">Toronto’s newer files disagree on investigation IDs. Orders and notices were last matched on {extra['checked_at'][:10]}. More recent changes may be missing.</p>"""
    note+=f"""<section class="reading-guide"><h2>What does Closed mean here?</h2>
        <p>Toronto publishes the status of the whole investigation and separate statuses for the individual issues, called deficiencies. One file can have many issues. A closed file can still contain an issue marked Open. Ask to see a recent inspection or confirmation of the work.</p>
        <p>Municipal Licensing &amp; Standards includes active investigations and those closed in the last two years. This lookup includes only dated orders and notices. The city’s separate violations map can also show fire, health and building code records.</p>
        {info}<p><a href="{escape(cfg['enforcement']['source'])}">Investigation data</a> · <a href="{escape(cfg['source'])}">RentSafeTO evaluations</a> · <a href="{escape(cfg['enforcement']['map'])}">City violations map</a> · <a href="{escape(cfg['licence'])}">Toronto licence</a></p></section>"""
    purpose=dict(tool,title='Toronto rental orders and notices',url=tool['url']+SLUG+'/',
                 description='Search a Toronto address for dated orders and notices. Compare RentSafeTO visits with the latest file statuses and take questions to a viewing.')
    page=page.replace('href="./','href="../').replace('src="./','src="../')
    start=page.index('<title>')
    end=page.index('</title>',start)
    page=page[:start]+'<title>Toronto apartment orders, notices and RentSafeTO scores · Building Report'+page[end:]
    page=page.replace('<body data-tool-id=', '<body class="toronto-files" data-tool-id=')
    page=page.replace('<h1>{{TITLE}}','<p class="eyebrow">Building Report · Toronto</p><h1>{{TITLE}}')
    page=page.replace('<a href="https://coolcode.ca/">← CoolCode.ca</a>', '<a href="../">← All municipalities</a>')
    page=page.replace('<select id="city">','<select id="city" disabled>').replace('<option value="toronto">','<option value="toronto" selected>')
    page=page.replace('<!-- case-study -->',note)
    out=stage/SLUG
    out.mkdir()
    (out/'index.html').write_text(render(page,purpose,'../'))
