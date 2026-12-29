"""Numerical rules for claims checked against prose sentences. Development only.

Conservative: a number is matched only with the same unit, the same bound words
and unambiguous position. An NLI score never overrides a numerical mismatch
(proposal section 8). Tables and charts are not handled here.
"""
import re
from decimal import Decimal, ROUND_HALF_UP

from researchqa.sentence_nli_v1 import check_text

WORDS = {w: str(i) for i, w in enumerate(
    'zero one two three four five six seven eight nine ten eleven twelve'.split()) if i >= 2}
WORDS['half'] = '0.5'
WORDS['twice'] = '2'
SCALE = {'thousand': 10**3, 'million': 10**6, 'billion': 10**9}
UNITS = {'%': '%', 'percent': '%', 'per cent': '%', 'percentage point': 'pp',
         'year': 'year', 'month': 'month', 'week': 'week', 'day': 'day', 'hour': 'hour',
         'minute': 'minute', 'second': 'second', 'fold': 'fold', 'times': 'fold',
         'mg': 'mg', 'g': 'g', 'kg': 'kg', 'ml': 'ml', 'l': 'l', 'mm': 'mm', 'cm': 'cm',
         'm': 'm', 'km': 'km', '°c': '°c'}
BOUNDS = (
    ('gte', r'at least|no fewer than|no less than|≥'),
    ('lte', r'up to|at most|no more than|≤'),
    ('gt', r'more than|greater than|over|above|exceeding|>'),
    ('lt', r'less than|fewer than|under|below|<'),
    ('approx', r'about|approximately|around|nearly|almost|roughly|~'),
)
UNIT_PATTERN = '|'.join(sorted(map(re.escape, UNITS), key=len, reverse=True))
NUMBER = re.compile(
    r'(?<![\w.])(?<![A-Za-z]-)'
    r'(?P<number>[+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|(?:' + '|'.join(WORDS) + r')\b)'
    r'(?:[\s-]*(?P<scale>thousand|million|billion)\b)?'
    r'(?:[\s-]*(?P<unit>(?:' + UNIT_PATTERN + r')(?:s\b|(?![a-z]))))?', re.I)
UP = re.compile(r'\b(increas\w*|rise[sn]?|rose|higher|gain\w*|great(er)?(?! than)|elevat\w*)\b', re.I)
DOWN = re.compile(r'\b(decreas\w*|reduc\w*|lower\w*|declin\w*|drop\w*|fell|fall\w*|fewer(?! than))\b', re.I)
NEGATION = re.compile(r'\b(no|not|never|without|neither|nor)\b(?! (more|less|fewer) than)', re.I)


def quantities(text):
    found = []
    for m in NUMBER.finditer(text):
        raw = m['number'].lower()
        digits = WORDS.get(raw, raw).replace(',', '').replace('−', '-')
        scale = SCALE.get((m['scale'] or '').lower(), 1)
        unit = (m['unit'] or '').lower()
        unit = UNITS.get(unit) or UNITS.get(unit[:-1], unit)
        before = text[max(0, m.start() - 24):m.start()].lower().rstrip()
        bound = next((name for name, pattern in BOUNDS
                      if re.search(r'(?:(?<![a-z])(?:' + pattern + r'))$', before)), '')
        value = Decimal(digits)
        found.append({'text': m.group(0).strip(), 'value': value * scale, 'unit': unit, 'bound': bound,
                      'step': Decimal(1).scaleb(value.as_tuple().exponent) * scale})
    return found


def rounds_to(source, claim):
    """True when the source value, rounded to the claim's precision, is the claim value."""
    if source == claim['value']:
        return True
    step = claim['step']
    return (source / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step == claim['value']


def direction(text):
    return bool(UP.search(text)), bool(DOWN.search(text))


def copied_clause(claim, sentence):
    """True when the claim is a whole clause of the sentence, word for word."""
    words = ' '.join(claim.split()).rstrip('.').lower()
    text = ' '.join(sentence.split()).lower()
    return bool(re.search(r'(?:^|, |; |: |\bthat )' + re.escape(words) + r'(?=[.,;]?$|[,;]\s|\.\s)', text))


def compare(claim, sentence):
    """status: match, mismatch (clear single-value contradiction) or unresolved."""
    def result(status, reason):
        return {'status': status, 'reason': reason}
    stated, source = quantities(claim), quantities(sentence)
    if not stated:
        return result('unresolved', 'Numerical wording could not be parsed')
    up, down = direction(claim)
    source_up, source_down = direction(sentence)
    if (up and not down and source_down and not source_up) or (down and not up and source_up and not source_down):
        return result('unresolved', 'Comparison direction differs')
    if (up or down) and not (source_up or source_down):
        return result('unresolved', 'Comparison direction not stated in source sentence')
    if bool(NEGATION.search(claim)) != bool(NEGATION.search(sentence)):
        return result('unresolved', 'Negation differs')
    if copied_clause(claim, sentence):
        return result('match', 'Claim is a clause copied from the source sentence')
    position = -1
    for q in stated:
        same_unit = [s for s in source if s['unit'] == q['unit']]
        if not same_unit:
            return result('unresolved', 'No source value with the same unit')
        hits = [i for i, s in enumerate(same_unit) if rounds_to(s['value'], q)]
        # Several values of one unit: the claim must list all of them in source order.
        units_in_claim = sum(x['unit'] == q['unit'] for x in stated)
        if len(same_unit) > 1 and units_in_claim != len(same_unit):
            return result('unresolved', 'Several same-unit values in source; association unverified')
        if not hits:
            if len(same_unit) == 1 and len(stated) == 1:
                return result('mismatch', 'Value differs from the only same-unit source value')
            return result('unresolved', 'Claim value not found')
        if len(same_unit) > 1:
            index = [x for x in stated if x['unit'] == q['unit']].index(q)
            if index not in hits:
                return result('unresolved', 'Values appear in a different order')
            position = index
        matched = same_unit[position if len(same_unit) > 1 else hits[0]]
        if q['bound'] != matched['bound'] and not (q['bound'] == 'approx' and not matched['bound']):
            return result('unresolved', 'Bound or approximation wording differs')
    return result('match', 'All claim values match with the same unit')


def check_numeric_text(claim, cited, score, anchor_policy='all', selection_policy='strict'):
    checked = check_text(claim, cited, score, anchor_policy, selection_policy)
    records = [r for r in checked['scores'] if 'source_span' in r]
    for r in records:
        r['numeric'] = compare(claim, r['source_span']['text'])
    statuses = [r['numeric']['status'] for r in records]
    label, reason = 'Insufficient Evidence', 'Numerical or textual support unresolved'
    if statuses and all(s == 'mismatch' for s in statuses) and all(r['source_span']['lexical_coverage'] >= .8 for r in records):
        label, reason = 'Refuted', 'Source sentence states a different value'
    elif checked['label'] == 'Supported':
        supporting = [r for r in records if r.get('supported')]
        ok = [r['numeric']['status'] == 'match' for r in supporting]
        if supporting and (any(ok) if anchor_policy == 'any' else all(ok)) and 'mismatch' not in statuses:
            label, reason = 'Supported', 'Values match and sentence entails the claim; uncalibrated'
    return {**checked, 'label': label, 'reason': reason, 'numeric_policy': 'sentence',
            'scientific_approval': False, 'scope_verified': False}
