"""Position-independent use of long news articles for paper-evidence retrieval.

The whole article is segmented; nothing is cut from the start, middle or end.
News text guides retrieval only. It is never treated as evidence.
Lexical development scorer: not the final embedding retriever.
"""
import math
import re
from collections import Counter

STOPWORDS = set("""a about after all also an and any are as at be because been but by can could did do
does for from had has have how if in into is it its may more most new not of on one or other our
said says say show shows study such than that the their them then there these they this those to
using was we were what when where which while who will with would research researchers""".split())
RESULT_LABELS = ('results', 'findings', 'conclusions', 'discussion')
POLICIES = ('title_only', 'head_tail', 'full_news')


def tokens(text):
    return [t for t in re.findall(r'[a-z0-9]+(?:\.\d+)?', text.lower())
            if t not in STOPWORDS and (len(t) > 2 or t.isdigit())]


def sentences(text):
    parts = re.split(r'(?<=[.!?])["”\')\]]?\s+|\n+', text or '')
    return [p.strip() for p in parts if p and p.strip()]


def chunk(text, max_words=150):
    """Split into ordered chunks that together contain every word exactly once."""
    if max_words < 1:
        raise ValueError('max_words must be positive')
    units = []
    for sentence in sentences(text):
        words = sentence.split()
        units.extend(words[i:i + max_words] for i in range(0, len(words), max_words))
    chunks, current = [], []
    for words in units:
        if current and len(current) + len(words) > max_words:
            chunks.append(' '.join(current))
            current = []
        current.extend(words)
    if current:
        chunks.append(' '.join(current))
    return chunks


def segments(chunks, count):
    """Group chunks into at most `count` contiguous, near-equal segments."""
    if not chunks:
        return []
    count = min(count, len(chunks))
    bounds = [round(i * len(chunks) / count) for i in range(count + 1)]
    return [chunks[bounds[i]:bounds[i + 1]] for i in range(count)]


def make_scorer(rows):
    documents = [Counter(tokens(r['text'])) for r in rows]
    df = Counter(t for d in documents for t in d)
    n = len(documents)
    average = sum(sum(d.values()) for d in documents) / n if n else 1

    def score(query, index):
        d = documents[index]
        length = sum(d.values())
        total = 0.0
        for term in sorted(set(tokens(query))):
            f = d.get(term, 0)
            if not f:
                continue
            idf = math.log(1 + (n - df[term] + .5) / (df[term] + .5))
            total += idf * f * 2.2 / (f + 1.2 * (.25 + .75 * length / (average or 1)))
        return total
    return score


def is_result_row(row):
    labels = ' '.join(map(str, row.get('section_path', []))).lower()
    return any(t in labels for t in RESULT_LABELS)


def head_tail_text(text, words_each=150):
    """Baseline that reproduces the reported limitation: first and last words only."""
    words = (text or '').split()
    if len(words) <= 2 * words_each:
        return ' '.join(words)
    return ' '.join(words[:words_each]) + '\n' + ' '.join(words[-words_each:])


def retrieve_prose(rows, title, news_body='', policy='full_news',
                   max_records=6, max_characters=12000, chunk_words=150,
                   scorer_factory=None, scorer_name=None):
    """Return (selected rows, audit). Whole evidence records only."""
    if policy not in POLICIES:
        raise ValueError('Unknown retrieval policy: ' + policy)
    if policy != 'title_only' and not (news_body or '').strip():
        raise ValueError('News body required for policy ' + policy)
    rows = sorted(rows, key=lambda r: r['evidence_id'])
    if not rows:
        return [], {'policy': policy, 'selected_ids': [], 'segments': []}
    score = (scorer_factory or make_scorer)(rows)
    if policy == 'title_only':
        chunks = []
    elif policy == 'head_tail':
        chunks = chunk(head_tail_text(news_body), chunk_words)
    else:
        chunks = chunk(news_body, chunk_words)
    groups = segments(chunks, max_records)

    def rank(queries):
        scored = []
        for i, row in enumerate(rows):
            value = max((score(q, i) for q in queries), default=0.0)
            value += .3 * score(title, i)
            scored.append((-value, not is_result_row(row), row['evidence_id'], i))
        return [(i, -v) for v, _, _, i in sorted(scored)]

    rankings = [rank(g) for g in groups] or [rank([title])]
    chosen, used, size = [], set(), 0

    def take(index):
        nonlocal size
        if index in used or len(chosen) >= max_records:
            return False
        if size + len(rows[index]['text']) > max_characters:
            return False
        used.add(index)
        chosen.append(rows[index])
        size += len(rows[index]['text'])
        return True

    assignment = [[] for _ in rankings]
    # Round-robin: each article segment gets a turn before any gets a second.
    progress = True
    while progress and len(chosen) < max_records:
        progress = False
        for number, ranking in enumerate(rankings):
            for index, value in ranking:
                if value <= 0:
                    break
                if index in used:
                    continue
                if take(index):
                    assignment[number].append(rows[index]['evidence_id'])
                    progress = True
                    break
    for index, _ in rank([title] + chunks):  # fill any free slots
        take(index)
    words = len((news_body or '').split())
    seen_words = sum(len(c.split()) for c in chunks)
    return chosen, {
        'policy': policy,
        'scorer': scorer_name or 'lexical BM25-style development scorer; not final embeddings',
        'news_words': words,
        'news_words_used_for_retrieval': seen_words,
        'news_fraction_used': round(seen_words / words, 4) if words else 0.0,
        'chunks': len(chunks),
        'segments': [{'segment': i + 1, 'chunks': len(g), 'evidence_ids': assignment[i]}
                     for i, g in enumerate(groups)],
        'selected_ids': [r['evidence_id'] for r in chosen],
        'news_is_evidence': False,
    }


def position_coverage(rows, news_body, selected_ids, chunk_words=150):
    """Diagnostic: for each third of the article, the share of chunks whose
    best-matching paper passage was retrieved. Chunks with no match are excluded.
    This uses the retrieval scorer, so it is NOT an independent quality measure."""
    rows = sorted(rows, key=lambda r: r['evidence_id'])
    score = make_scorer(rows)
    chunks = chunk(news_body, chunk_words)
    hits = {name: [0, 0] for name in ('start', 'middle', 'end')}
    for i, text in enumerate(chunks):
        values = [score(text, j) for j in range(len(rows))]
        if not values or max(values) <= 0:
            continue
        best = rows[max(range(len(rows)), key=values.__getitem__)]['evidence_id']
        part = ('start', 'middle', 'end')[min(2, int(3 * (i + .5) / len(chunks)))]
        hits[part][1] += 1
        hits[part][0] += best in selected_ids
    return {k: {'matched': a, 'chunks': b, 'rate': round(a / b, 4) if b else None}
            for k, (a, b) in hits.items()}
