"""Diagnose saved verification decisions. No models, no GPU.

For each first check of a text claim: does each cited paragraph contain a source
sentence that passes the lexical prerequisite? Shows how many claims are blocked
only because SOME (not all) citations fail.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from researchqa.sentence_nli_v1 import select_span


def classify(claim, evidence):
    matches = []
    for eid in claim['evidence_ids']:
        row = evidence[eid]
        if row.get('modality') == 'prose':
            matches.append(select_span(claim['text'], row['text']) is not None)
    if not matches:
        return 'no_prose_citation'
    if all(matches):
        return 'all_citations_match'
    return 'some_citations_match' if any(matches) else 'no_citation_matches'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', required=True)
    a = p.parse_args()
    counts = Counter()
    for condition in sorted(Path(a.run).glob('*/E*')):
        evidence = json.loads((condition / 'retrieved_evidence.json').read_text(encoding='utf-8'))
        events = {f.stem: json.loads(f.read_text(encoding='utf-8')) for f in (condition / 'events').glob('*.json')}
        for stage, source in (('pre', 'extract'), ('post_raw', 'draft_raw'), ('post_pre', 'draft_pre')):
            if source not in events or events[source]['status'] != 'completed':
                continue
            for i, claim in enumerate(events[source]['value']):
                check = events.get(f'{stage}_{i}_check0')
                if not check or check['status'] != 'completed':
                    continue
                reason = check['value'].get('reason', '')
                if 'numerical' in reason:
                    counts['numerical_claim'] += 1
                else:
                    counts[classify(claim, evidence)] += 1
    print(json.dumps(dict(counts), indent=2))


if __name__ == '__main__':
    main()
