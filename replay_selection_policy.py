"""Compare sentence-selection policies on saved text claims. CPU only.

Re-checks every saved first-check of a non-numerical prose claim with the pinned
NLI model under both policies. Newly supported claims are printed with their
source sentences so that a person can judge them. Decisions are not gold.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from researchqa.gpu_backend_v1 import NLI, NLI_REV, numerical
from researchqa.sentence_nli_v1 import check_text

POLICIES = ('strict', 'two-sentence')


def saved_claims(run, numeric=False):
    for condition in sorted(Path(run).glob('*/E*')):
        evidence = json.loads((condition / 'retrieved_evidence.json').read_text(encoding='utf-8'))
        events = {f.stem: json.loads(f.read_text(encoding='utf-8')) for f in (condition / 'events').glob('*.json')}
        for stage, source in (('pre', 'extract'), ('post_raw', 'draft_raw'), ('post_pre', 'draft_pre')):
            if source not in events or events[source]['status'] != 'completed':
                continue
            for i, claim in enumerate(events[source]['value']):
                if f'{stage}_{i}_check0' not in events or numerical(claim['text']) != numeric:
                    continue
                cited = {e: evidence[e] for e in claim['evidence_ids'] if e in evidence}
                if cited and all(r.get('modality') == 'prose' for r in cited.values()):
                    yield f'{condition.parent.name}/{condition.name}/{stage}_{i}', claim['text'], cited


def compare(claims, score, anchor_policy='any'):
    rows = []
    for name, text, cited in claims:
        results = {p: check_text(text, cited, score, anchor_policy, p) for p in POLICIES}
        rows.append({'claim_id': name, 'claim': text,
                     **{p: results[p]['label'] for p in POLICIES},
                     'sources': [r['source_span']['text'] for r in results['two-sentence']['scores']
                                 if r.get('supported')]})
    return rows


def nli_scorer():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(NLI, revision=NLI_REV, use_fast=False)
    model = AutoModelForSequenceClassification.from_pretrained(NLI, revision=NLI_REV, dtype=torch.float32).eval()

    def score(premise, claim):
        inputs = tokenizer(premise, claim, return_tensors='pt', truncation=False)
        if inputs['input_ids'].shape[-1] > 512:
            return None
        with torch.inference_mode():
            prob = model(**inputs).logits.softmax(-1)[0].tolist()
        return {str(model.config.id2label[i]).lower(): v for i, v in enumerate(prob)}

    return score


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', required=True, nargs='+')
    p.add_argument('--output', required=True)
    a = p.parse_args()
    claims = [(f'{Path(r).name}/{n}', t, c) for r in a.run for n, t, c in saved_claims(r)]
    if not claims:
        raise ValueError('No saved non-numerical prose claims found')
    rows = compare(claims, nli_scorer())
    with Path(a.output).open('x', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    counts = {policy: dict(Counter(r[policy] for r in rows)) for policy in POLICIES}
    changed = [r for r in rows if r['strict'] != r['two-sentence']]
    print(json.dumps({'claims_checked': len(rows), 'counts': counts, 'changed': changed},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
