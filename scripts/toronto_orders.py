"""Attach only uniquely addressed, dated Toronto notices and orders.

Never publish complaint text, unit locations, inspection notes or contact details.
The city-map layer supplies report hyperlinks only, never replacement case counts.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import csv
import io
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def stamp(raw):
    dt = datetime.fromisoformat(raw)
    return dt.replace(tzinfo=dt.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')


def files(settings, fetch):
    payload = fetch(settings['api']+'package_show', id=settings['enforcement']['package'])
    if not payload.get('success'):
        raise ValueError('Investigation portal unavailable')
    resources = {r['id']:r for r in payload['result']['resources']}
    out = {}
    for name, table in settings['enforcement']['tables'].items():
        r = resources[table['csv']]
        url = urlsplit(r['url'])
        if not (url.scheme == 'https' and url.netloc == urlsplit(settings['api']).netloc
                and '/resource/'+table['csv']+'/download/' in url.path and r['name']==name+'.csv'
                and resources[table['data']]['datastore_active'] and int(r['size'])>0):
            raise ValueError('Unexpected Toronto resource')
        out[name] = dict(url=r['url'], size=int(r['size']), updated=stamp(r['last_modified']))
    return out


def download(info):
    req=Request(info['url'], headers={'User-Agent':'CoolCode Building Report (https://coolcode.ca/buildingreport/)'})
    with urlopen(req,timeout=90) as response:
        data=response.read(info['size']+1)
    if len(data)!=info['size']:
        raise ValueError('Incomplete or changed Toronto CSV')
    return csv.DictReader(io.StringIO(data.decode('utf-8-sig'),newline=''), strict=True)


def checked(rows):
    seen=set()
    for row in rows:
        key=row['INVESTIGATION_ID']
        if not key.isdecimal() or not row['_id'].isdecimal() or row['_id'] in seen or None in row or None in row.values():
            raise ValueError('Invalid municipal CSV row')
        seen.add(row['_id'])
        yield key,row
    if not seen:
        raise ValueError('Empty investigation export')


def civic(value):
    return ' '.join(value.upper().split())


TOPICS={'Prop Standards':'Property standards','Property Standards':'Property standards',
        'Appliance':'Appliance','Adequate Heat':'Adequate heat','Election Signs':'Election signs',
        'Fence':'Fence','Graffiti':'Graffiti','Long Grass':'Long grass','Rooming House':'Rooming house',
        'Signs':'Signs','Snow and Ice':'Snow and ice','Waste':'Waste','Zoning':'Zoning','Pool Fence':'Pool fence'}
STATES={'Closed','Order Issued','Notice Issued','Rescheduled','Order to Comply Appealed',
        'Prosecution Initiated','Order Confirmed','Expiry Date Extended','Invoicing'}
DEF_STATES={'Open','Closed','Substantially Complete','Closed by PS Committee','Closed by SCJ Appeal'}


class UnmatchedTables(ValueError):
    """The three independently published tables don't cover the same cases."""

    def __init__(self, no_address, no_investigation, orphan_deficiencies):
        # Preserve counts for diagnosis without publishing excluded IDs or rows.
        self.counts = dict(investigations_without_address=no_address,
                           address_ids_without_investigation=no_investigation,
                           deficiency_case_ids_without_investigation=orphan_deficiencies)
        super().__init__(f"{no_address} investigations without addresses, "
                         f"{no_investigation} address IDs and {orphan_deficiencies} "
                         "deficiency case IDs without investigations")


def eligible_buildings(buildings):
    eligible={}
    counts=Counter(civic(b['address']) for b in buildings)
    for b in buildings:
        address=civic(b['address'])
        b['files']=[]
        b.pop('excluded',None)
        if not b.get('ambiguous') and len({e['id'] for e in b['evaluations']})==1 and counts[address]==1:
            eligible[address]=b
        else:
            b['ambiguous']=True
    return eligible


def attach(buildings, addresses, investigations, deficiencies):
    eligible=eligible_buildings(buildings)
    places=defaultdict(set)
    for key,row in checked(addresses):
        place=civic(row['ASSESSED_OR_MAILING_ADDRESS'])
        if not place:raise ValueError('Blank investigation address')
        places[key].add(place)
    details=defaultdict(Counter)
    for key,row in checked(deficiencies):
        if row['STATUS'] not in DEF_STATES:
            raise ValueError('Unexpected deficiency status')
        details[key][row['STATUS']]+=1
    seen=set()
    for key,row in checked(investigations):
        if key in seen:
            raise ValueError('Duplicate investigation ID')
        seen.add(key)
        kind=row['INVESTIGATION_TYPE'].strip()
        issued=re.fullmatch('(Order|Notice) Issued (.+)',kind)
        raw=row['NOTICE_OR_ORDER_DATE'].strip()
        dated=raw not in ('','N/A')
        if not issued:
            if dated:raise ValueError('Unexpected issued classification')
            continue
        if key not in places:continue
        addresses=places[key]
        matched=addresses & eligible.keys()
        if not matched:continue
        if len(addresses)!=1 or not dated:
            for address in matched:
                b=eligible[address]
                b['excluded']=b.get('excluded',0)+1
            continue
        day=datetime.strptime(raw,'%b %d, %Y').date().isoformat()
        status=row['CURRENT_STATUS'].strip()
        if status and status not in STATES:raise ValueError('Review new investigation status')
        item=dict(id=key,date=day,kind=issued[1],topic=TOPICS[issued[2]],state=status or None,
                  deficiencies=dict(sorted(details[key].items())))
        eligible[next(iter(matched))]['files'].append(item)
    if seen!=places.keys() or not details.keys()<=seen:
        raise UnmatchedTables(len(seen-places.keys()), len(places.keys()-seen), len(details.keys()-seen))
    for b in buildings:
        b['files'].sort(key=lambda f:(f['date'],f['id']),reverse=True)
    total=sum(len(b['files']) for b in buildings)
    if not total:raise ValueError('No confirmed Toronto matches')
    return dict(files=total,addresses=sum(bool(b['files']) for b in buildings))


def report_links(settings, buildings, fetch):
    # Link the city's own report only when BOTH the registration and exact
    # street address agree and the map gives only one destination.
    url=settings['enforcement']['mapLayer']
    meta=fetch(url,f='json')
    edited=meta['editingInfo']['dataLastEditDate']
    features={}
    size=min(2000, meta['maxRecordCount'])
    while True:
        page=fetch(url+'/query', where='1=1',outFields='OBJECTID,RSN,SITE_ADDRESS,GEOID',
                   orderByFields='OBJECTID ASC',returnGeometry='false',resultRecordCount=size,
                   resultOffset=len(features),f='json')
        before=len(features)
        for row in page['features']:
            fields=row['attributes']
            features[fields['OBJECTID']]=fields
        if len(features)-before!=len(page['features']) or len(features)==before:
            raise ValueError('Unexpected Toronto map page')
        if not page.get('exceededTransferLimit'):break
    if (fetch(url,f='json')['editingInfo']['dataLastEditDate']!=edited or
            fetch(url+'/query',where='1=1',returnCountOnly='true',f='json')['count']!=len(features)):
        raise ValueError('Incomplete Toronto map index')
    links=defaultdict(set)
    for fields in features.values():
        if fields['SITE_ADDRESS'] and fields['RSN']:
            links[str(fields['RSN']),civic(fields['SITE_ADDRESS'])].add(str(fields['GEOID']))
    for b in buildings:
        if b.get('ambiguous'):continue
        refs=links[b['evaluations'][0]['id'],civic(b['address'])]
        if len(refs)==1 and next(iter(refs)).isdecimal():
            b['report']=next(iter(refs))
    if not any('report' in b for b in buildings):
        raise ValueError('No matching Toronto report links')
    return datetime.fromtimestamp(edited/1000, timezone.utc).date().isoformat()


def retain_orders(buildings, previous, editions, now):
    """Reuse only a complete, recent join against the exact same building identities."""
    old=previous['enforcement']
    checked=old['checked_at'] if old.get('retained') else previous['checked_at']
    if not timedelta(0)<=now-datetime.fromisoformat(checked)<=timedelta(days=7):
        raise ValueError('Last reconciled Toronto orders are outside the seven-day retention window')

    def identity(b):
        return (b['address'],b['area'],frozenset(e['id'] for e in b['evaluations']),bool(b.get('ambiguous')))

    # Erase all tentative matches and exclusions before using the previous join.
    eligible_buildings(buildings)
    saved={identity(b):b for b in previous['records']}
    if (len(saved)!=previous['buildings'] or len(saved)!=len(buildings)
            or saved.keys()!={identity(b) for b in buildings}):
        raise ValueError('Cannot retain orders across changed Toronto building identities')
    ids=[f['id'] for b in saved.values() for f in b['files']]
    if (not ids or len(ids)!=len(set(ids)) or len(ids)!=old['files']
            or sum(bool(b['files']) for b in saved.values())!=old['addresses']):
        raise ValueError('Incomplete previous Toronto orders')
    for b in buildings:
        prior=saved[identity(b)]
        b['files']=prior['files']
        if 'excluded' in prior:b['excluded']=prior['excluded']
    return dict(files=old['files'], addresses=old['addresses'], editions=old['editions'],
                retained=True, checked_at=checked, observedEditions=editions)


def collect(settings, buildings, fetch, load=download, *, previous=None):
    info=files(settings,fetch)
    editions={name:entry['updated'] for name,entry in info.items()}
    if previous and previous.get('enforcement'):
        published=previous['enforcement']['editions']
        if editions.keys()!=published.keys() or any(editions[k]<published[k] for k in published):
            raise ValueError('Toronto investigation export moved backwards or changed scope')
    try:
        summary=attach(buildings, load(info['Addresses']), load(info['Investigations']), load(info['Deficiencies']))
    except UnmatchedTables as exc:
        if not previous or len({stamp[:10] for stamp in editions.values()})==1:
            raise
        summary=retain_orders(buildings, previous, editions, datetime.now(timezone.utc))
        summary['unmatchedCounts']=exc.counts
        print(f"::warning::Toronto's exports cover different dates ({exc}). "
              f"Keeping orders last reconciled {summary['checked_at']}.")
    else:
        summary['editions']=editions
    if files(settings,fetch)!=info:
        raise ValueError('Toronto investigation data changed during download')
    summary['mapDate']=report_links(settings,buildings,fetch)
    return summary
