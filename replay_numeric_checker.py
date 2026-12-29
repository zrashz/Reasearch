"""Try the sentence numerical checker on saved numerical prose claims. CPU only.

These claims were all withheld before. Newly Supported or Refuted claims are
printed with source sentences so that a person can judge them. Not gold.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from replay_selection_policy import nli_scorer, saved_claims
from researchqa.gpu_backend_v1 import numerical
from researchqa.numeric_sentence_v1 import check_numeric_text


def compare_all(claims, score, anchor_policy='any', selection_policy='strict'):
    rows = []
    for name, text, cited in claims:
        r = check_numeric_text(text, cited, score, anchor_policy, selection_policy)
        rows.append({'claim_id': name, 'claim': text, 'label': r['label'],
                     'sources': [{'sentence': x['source_span']['text'], **x['numeric']}
                                 for x in r['scores'] if 'numeric' in x]})
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', required=True, nargs='+')
    p.add_argument('--output', required=True)
    p.add_argument('--selection-policy', choices=['strict', 'two-sentence'], default='strict')
    a = p.parse_args()
    claims = [(f'{Path(r).name}/{n}', t, c) for r in a.run
              for n, t, c in saved_claims(r, numeric=True)]
    if not claims:
        raise ValueError('No saved numerical prose claims found')
    rows = compare_all(claims, nli_scorer(), selection_policy=a.selection_policy)
    with Path(a.output).open('x', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print(json.dumps({'claims_checked': len(rows), 'counts': dict(Counter(r['label'] for r in rows)),
                      'reasons': dict(Counter(s['reason'] for r in rows for s in r['sources'])),
                      'decided': [r for r in rows if r['label'] != 'Insufficient Evidence']},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
