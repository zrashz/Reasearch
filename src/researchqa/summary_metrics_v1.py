"""Proposal section 10 measures from MANUAL judgments. No automatic judging.

Input JSONL, one row per (record_id, configuration):
{"record_id":"train:1","configuration":"V0-E1","news_words":420,"status":"ok",
 "claims_correct":[true,false],"inventory_ids":["F1","F2"],"covered_ids":["F1"]}
status: ok | abstained | technical_failure
"""
import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path


def outcome_metrics(row):
    status = row['status']
    if status not in {'ok', 'abstained', 'technical_failure'}:
        raise ValueError('Unknown status: ' + str(status))
    claims = row['claims_correct']
    inventory = set(row['inventory_ids'])
    covered = set(row['covered_ids'])
    if any(not isinstance(v, bool) for v in claims):
        raise ValueError('claims_correct must hold true/false manual judgments')
    if covered - inventory:
        raise ValueError('covered_ids not present in the fixed inventory')
    if status != 'ok' and (claims or covered):
        raise ValueError('Abstained or failed outputs cannot carry claims or coverage')
    failed = status == 'technical_failure'
    return {
        'correctness': 100 * sum(claims) / len(claims) if claims else None,
        'coverage': None if failed or not inventory else 100 * len(covered) / len(inventory),
        'abstained': status == 'abstained',
        'technical_failure': failed,
    }


def summarise(rows, long_words=600):
    seen = set()
    groups = defaultdict(list)
    for row in rows:
        key = (row['record_id'], row['configuration'])
        if key in seen:
            raise ValueError('Duplicate outcome: ' + str(key))
        seen.add(key)
        length = 'long' if row['news_words'] > long_words else 'short'
        metrics = outcome_metrics(row)
        for name in ('all', length):
            groups[(row['configuration'], name)].append(metrics)

    def mean(values):
        values = [v for v in values if v is not None]
        return {'mean': round(statistics.mean(values), 2) if values else None, 'n': len(values)}

    result = {}
    for (configuration, length), items in sorted(groups.items()):
        result.setdefault(configuration, {})[length] = {
            'outputs': len(items),
            'numerical_correctness': mean([m['correctness'] for m in items]),
            'finding_coverage': mean([m['coverage'] for m in items]),
            'abstentions': sum(m['abstained'] for m in items),
            'technical_failures': sum(m['technical_failure'] for m in items),
        }
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--judgments', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--long-words', type=int, default=600)
    a = p.parse_args()
    rows = [json.loads(line) for line in Path(a.judgments).read_text(encoding='utf-8').splitlines() if line.strip()]
    with Path(a.output).open('x', encoding='utf-8') as f:
        json.dump(summarise(rows, a.long_words), f, indent=2)
    print('Saved', a.output)


if __name__ == '__main__':
    main()
