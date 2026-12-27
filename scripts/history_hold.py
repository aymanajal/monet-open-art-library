"""Validate stable asset IDs held pending reconciliation with platform history."""

def possible_asset_ids(schedule, rows):
    report = schedule.get('unlinked_schedule_report') or {}
    if report.get('posts') and 'possible_asset_ids' not in report:
        raise ValueError('Unlinked platform history requires explicit possible_asset_ids')
    ids = report.get('possible_asset_ids', [])
    if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
        raise ValueError('possible_asset_ids must be a list of catalog IDs')
    held = set(ids)
    if len(ids) != len(held):
        raise ValueError('Duplicate possible_asset_ids')
    byid = {row['id']: row['file'] for row in rows}
    if held - byid.keys():
        raise ValueError(f'Unknown platform-history asset IDs: {sorted(held - byid.keys())}')
    held_files = {byid[i] for i in held}
    if held_files.intersection(f for p in schedule['posts'] for f in p['images']):
        raise ValueError('Possible-history hold overlaps a linked group; reconcile evidence and hold together')
    return held
