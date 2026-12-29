"""Verify asset hashes, catalog links and schedule references using the standard library."""
import csv,hashlib,json
from schedule_cadence import next_slot
from history_hold import possible_asset_ids
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def load(name):return json.loads((ROOT/name).read_text())
entries=load('catalog/artworks.json')
assert len({e['id'] for e in entries})==len(entries),'duplicate catalog IDs'
catalog_files={e['file'] for e in entries}
actual_files={str(p.relative_to(ROOT)) for p in (ROOT/'assets').rglob('*') if p.is_file() and p.name!='.DS_Store'}
assert actual_files==catalog_files,('unregistered or missing assets',actual_files^catalog_files)
assert len({e['sha256'] for e in entries})==len(entries),'byte-identical assets must share one catalog file'
for e in entries:
    p=ROOT/e['file']
    assert p.is_file(),e['file']
    assert p.stat().st_size==e['bytes'],e['id']
    assert hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'],e['id']
    assert e['source_url'].startswith('https://'),e['id']
    assert e['rights'] and e['status'],e['id']
    if e['status']=='review_license':
        assert e.get('source_metadata',{}).get('license_url','').startswith('https://creativecommons.org/licenses/'),e['id']
        assert e['source_metadata'].get('creator') or e['source_metadata'].get('attribution'),e['id']
with (ROOT/'catalog/artworks.csv').open(encoding='utf-8-sig',newline='') as f:
    csv_rows={r['id']:r for r in csv.DictReader(f)}
    assert set(csv_rows)=={e['id'] for e in entries},'CSV/JSON catalog mismatch'
credit_doc=(ROOT/'docs/CC图像署名.md').read_text()
for e in entries:
    photo=e.get('source_metadata',{}).get('reviewed_photo_credit')
    if photo:
        assert photo['credit_required_for_project'] is True and photo['photographer'] and photo['photo_license'] and photo['rendition']
        assert photo['license_url'].startswith('https://creativecommons.org/licenses/') and photo['source_url'].startswith('https://')
        assert json.loads(csv_rows[e['id']]['source_metadata'])['reviewed_photo_credit']==photo,('photo credit must survive CSV rebuild',e['id'])
        credit_row=next((l for l in credit_doc.splitlines() if l.startswith(f"| [{e['id']}]")),None)
        assert credit_row and all(photo[k] in credit_row for k in ['photographer','license_url','source_url']),('reviewed photo attribution absent in credit table',e['id'])
schedule=load('posts/schedule.json')
posts=schedule['posts']
held=possible_asset_ids(schedule,entries)
assert len({p['group'] for p in posts})==len(posts),'duplicate groups'
assert len({datetime.fromisoformat(p['schedule_at']) for p in posts})==len(posts),'duplicate linked scheduled time'
used=set()
for p in posts:
    assert len(p['images'])==5,p['group']
    assert len(p['title'])<=20,p['group']
    for f in p['images']:
        assert f in catalog_files,(p['group'],f)
        assert f not in used,('reused image file',p['group'],f)
        used.add(f)
manifest=set()
for line in (ROOT/'catalog/files.sha256').read_text().splitlines():
    digest,path=line.split('  ',1)
    manifest.add(path)
    assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
assert catalog_files<=manifest,'catalog file missing from checksum manifest'
ledger_path=ROOT/'posts/publication_ledger.json'
if ledger_path.exists():
    from datetime import datetime,timedelta
    ledger=load('posts/publication_ledger.json')
    report=schedule.get('unlinked_schedule_report')
    assert ledger.get('unlinked_schedule_report')==report,'rebuild ledger after schedule report change'
    if report:
        from schedule_cadence import latest_scheduled_slot
        occupied={datetime.fromisoformat(p['schedule_at']) for p in posts}
        titles={p['title'] for p in posts}
        visual_matches=set()
        for item in report['posts']:
            when=datetime.fromisoformat(item['schedule_at'])
            assert when not in occupied and item['title'] not in titles,'duplicate reported post or time'
            assert item['status']=='scheduled_success' and item['title'].strip()
            assert when.utcoffset()==timedelta(hours=8),'reported schedule requires Beijing time'
            if item.get('publication_verified_at') or item.get('actual_published_at'):
                assert item.get('publication_evidence') and item.get('publication_verified_at') and item.get('actual_published_at'),item['title']
                actual=datetime.fromisoformat(item['actual_published_at']); verified=datetime.fromisoformat(item['publication_verified_at'])
                assert actual.utcoffset()==verified.utcoffset()==timedelta(hours=8) and actual<=verified,item['title']
            if item.get('image_visual_match_order'):
                v=item['image_visual_match_order'];assert len(v)==len(set(v))==5 and set(v)<=held and not set(v)&visual_matches and item.get('image_visual_match_evidence'),item['title']
                visual_matches.update(v)
            occupied.add(when)
            titles.add(item['title'])
        next_available=next_slot(latest_scheduled_slot(schedule),schedule.get('cadence',{}))
        assert ledger['summary']['next_available_at']==next_available.isoformat()
        assert ledger['summary']['submitted_posts_pending_asset_match']==len(report['posts'])
        assert ledger['summary']['publication_verified_unlinked_titles']==sum(bool(p.get('publication_verified_at') and p.get('actual_published_at')) for p in report['posts'])
        assert ledger['summary']['unlinked_visual_match_observed']==sum(bool(p.get('image_visual_match_order')) for p in report['posts'])
        assert all(datetime.fromisoformat(b['provisional_at'])>=next_available for b in ledger['provisional_batches'])
    byid={e['id']:e for e in entries}
    assert len(ledger['assets'])==len(entries)
    assert {a['id'] for a in ledger['assets']}==set(byid),'ledger does not cover whole library'
    for a in ledger['assets']:
        original=byid[a['id']]
        assert a['file']==original['file'] and a['sha256']==original['sha256'],a['id']
        assert a['review_status']==original['status'],a['id']
        if a['id'] in held:
            assert a['upload_state']=='平台历史配图待核验_禁止新备稿' and not a['recorded_groups'] and a['provisional_group'] is None,a['id']
    old={p['group']:p for p in posts}
    assert {p['group'] for p in ledger['recorded_posts']}==set(old)
    for p in ledger['recorded_posts']:
        assert p['record_status']==old[p['group']]['status'],('rebuild ledger after state change',p['group'])
        assert p['images']==old[p['group']]['images'] and p['schedule_at']==old[p['group']]['schedule_at']
    allocated=set(used);previous=None
    for batch in ledger['provisional_batches']:
        assert batch['status']=='blocked_review_not_uploaded'
        assert len(batch['images'])==5 and len(batch['asset_ids'])==5
        when=datetime.fromisoformat(batch['provisional_at'])
        assert when.hour==20 and when.minute==0 and when.utcoffset()==timedelta(hours=8)
        if ledger.get('cadence',{}).get('mode')=='weekdays_daily':assert when.weekday()<5
        if previous:assert when==next_slot(previous,ledger.get('cadence',{}))
        previous=when
        for ident,f in zip(batch['asset_ids'],batch['images']):
            assert ident not in held,('platform-history hold leaked into provisional batch',ident)
            assert byid[ident]['file']==f and f not in allocated,(batch['id'],ident)
            assert byid[ident]['status'] in ['approved','candidate_ready']
            allocated.add(f)
    for ident in ledger['partial_pool_ids']:
        assert ident not in held,('platform-history hold leaked into leftovers',ident)
        f=byid[ident]['file'];assert f not in allocated;allocated.add(f)
    assert ledger['summary']['asset_files']==len(entries)
    assert ledger['summary']['possible_history_hold_images']==len(held)
for p in ROOT.rglob('*'):
    if '.git' in p.parts or '.cache' in p.parts:continue
    assert p.name!='cookies.json' and not p.name.endswith('.pem') and '二维码' not in p.name,p
    if p.is_file() and p.suffix in ['.md','.json','.csv','.py']:
        assert ('/'+'Users/') not in p.read_text(encoding='utf-8-sig'),p
print(f'OK: {len(entries)} image records; {len(posts)} groups; {len(used)} unique scheduled/prepared images.')
