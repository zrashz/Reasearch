"""Prepare a larger SciNews TRAIN screening queue for screen_remaining_v1.py.

No eligibility decision and no model use. Already queued records and DOIs are
skipped. Order is a fixed hash of the record ID, so the choice is reproducible.
"""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

KNOWN_EXPOSED = {'train:0', 'train:2', 'train:3', 'train:4', 'train:5'}
SEED = 'scinews-screening-batch-v1'


def norm_doi(value):
    value = str(value or '').strip().lower()
    return re.sub(r'^(?:doi:\s*|(?:https?://)?(?:dx\.)?doi\.org/)', '', value)


def previous(paths):
    ids, dois = set(KNOWN_EXPOSED), set()
    for path in paths:
        with Path(path).open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                ids.add(row['record_id'])
                dois.add(norm_doi(row.get('doi')))
    return ids, dois - {''}


def build(records, exclude_ids, exclude_dois, limit):
    best = {}
    for number, record in enumerate(records):
        rid = f'train:{number}'
        doi = norm_doi(record.get('DOI'))
        if rid in exclude_ids or not doi or doi in exclude_dois:
            continue
        key = hashlib.sha256(f'{SEED}:{rid}'.encode()).hexdigest()
        if doi not in best or key < best[doi][0]:
            best[doi] = (key, {'record_id': rid, 'doi': doi, 'news_title': record.get('News_Title', '')})
    return [row for _, row in sorted(best.values(), key=lambda x: x[0])[:limit]]


def main():
    import ijson
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scinews', required=True)
    p.add_argument('--previous', nargs='+', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--limit', type=int, default=2000)
    a = p.parse_args()
    ids, dois = previous(a.previous)
    with Path(a.scinews).open('rb') as f:
        rows = build(ijson.items(f, 'item'), ids, dois, a.limit)
    if not rows:
        raise ValueError('No records selected; check the DOI field name')
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    table = out / 'screening_metadata.csv'
    with table.open('x', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['record_id', 'doi', 'news_title'])
        writer.writeheader()
        writer.writerows(rows)
    manifest = {'metadata_sha256': hashlib.sha256(table.read_bytes()).hexdigest(), 'seed': SEED,
                'records': len(rows), 'source_split': 'train', 'confirmed_eligible_studies': 0}
    (out / 'screening_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
