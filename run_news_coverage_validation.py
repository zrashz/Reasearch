"""Compare title-only, head+tail and full-article retrieval. No model calls.

Step 1 (once):  extract  -> private/news_bodies.jsonl for the chosen records
Step 2:         compare  -> per-record results and a summary
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from researchqa.news_coverage_v1 import POLICIES, position_coverage, retrieve_prose


def case_dirs(root):
    found = sorted(p for p in Path(root).iterdir() if (p / 'E1_evidence.jsonl').is_file())
    if not found:
        raise ValueError('No cases with E1_evidence.jsonl under ' + str(root))
    return found


def jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def extract(args):
    import ijson
    wanted = {}
    for case in case_dirs(args.cases_root):
        rid = json.loads((case / 'manifest.json').read_text(encoding='utf-8'))['record_id']
        split, row = rid.split(':')
        if split != 'train':
            raise ValueError('Development cases must come from train: ' + rid)
        wanted[int(row)] = rid
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    found = 0
    with Path(args.scinews).open('rb') as source, out.open('x', encoding='utf-8') as target:
        for i, record in enumerate(ijson.items(source, 'item')):
            if i not in wanted:
                continue
            body = record.get(args.body_field)
            if isinstance(body, list):
                body = '\n'.join(map(str, body))
            if not isinstance(body, str) or not body.strip():
                raise ValueError(f'No text in field {args.body_field!r}. Available fields: {sorted(record)}')
            target.write(json.dumps({'record_id': wanted[i], 'news_title': record.get(args.title_field, ''),
                                     'news_body': body}, ensure_ascii=False) + '\n')
            found += 1
            if found == len(wanted):
                break
    print(f'Saved {found}/{len(wanted)} news articles to {out}. Keep this file private.')


def compare(args):
    news = {r['record_id']: r for r in jsonl(args.news)}
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for case in case_dirs(args.cases_root):
        rid = json.loads((case / 'manifest.json').read_text(encoding='utf-8'))['record_id']
        if rid not in news:
            raise ValueError('No news text for ' + rid)
        item = news[rid]
        rows = [r for r in jsonl(case / 'E1_evidence.jsonl') if r.get('modality') == 'prose']
        entry = {'record_id': rid, 'news_words': len(item['news_body'].split()),
                 'prose_records': len(rows), 'policies': {}}
        for policy in POLICIES:
            _, audit = retrieve_prose(rows, item['news_title'], item['news_body'], policy)
            audit['position_coverage'] = position_coverage(rows, item['news_body'], audit['selected_ids'])
            entry['policies'][policy] = audit
        results.append(entry)

    def mean(group, policy, part):
        values = [r['policies'][policy]['position_coverage'][part]['rate'] for r in group]
        values = [v for v in values if v is not None]
        return round(statistics.mean(values), 4) if values else None

    groups = {'all': results,
              'short': [r for r in results if r['news_words'] <= args.long_words],
              'long': [r for r in results if r['news_words'] > args.long_words]}
    summary = {'long_article_definition_words_above': args.long_words,
               'records': {k: len(v) for k, v in groups.items()},
               'mean_position_coverage': {g: {p: {part: mean(v, p, part) for part in ('start', 'middle', 'end')}
                                              for p in POLICIES} for g, v in groups.items()},
               'model_calls': 0,
               'limitation': 'Diagnostic uses the same lexical scorer as retrieval and favours full_news by '
                             'construction. It is not accuracy or important-finding coverage.'}
    (out / 'per_record.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    e = sub.add_parser('extract')
    e.add_argument('--scinews', required=True)
    e.add_argument('--cases-root', required=True)
    e.add_argument('--output', required=True)
    e.add_argument('--body-field', default='News_Body')
    e.add_argument('--title-field', default='News_Title')
    c = sub.add_parser('compare')
    c.add_argument('--news', required=True)
    c.add_argument('--cases-root', required=True)
    c.add_argument('--output', required=True)
    c.add_argument('--long-words', type=int, default=600)
    a = p.parse_args()
    extract(a) if a.command == 'extract' else compare(a)


if __name__ == '__main__':
    main()
