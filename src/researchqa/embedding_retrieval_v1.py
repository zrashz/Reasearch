"""Sentence-embedding scorer (proposal method 5, Sentence-T5). Runs on CPU.

Long passages are scored in word windows (maximum similarity), so the encoder
never silently truncates them.
"""
import json
from pathlib import Path

from researchqa.news_coverage_v1 import chunk

MODEL = 'sentence-transformers/sentence-t5-base'
WINDOW_WORDS = 120


def split_to_fit(text, fits):
    """Halve a window until the encoder accepts every piece. No word is dropped."""
    if fits(text):
        return [text]
    words = text.split()
    if len(words) < 2:
        raise ValueError('A single word exceeds the encoder limit')
    middle = len(words) // 2
    return split_to_fit(' '.join(words[:middle]), fits) + split_to_fit(' '.join(words[middle:]), fits)


def make_embedding_factory(encode, window_words=WINDOW_WORDS, fits=lambda text: True):
    """encode(list of str) -> list of unit-length vectors."""
    def windows_of(text):
        return [piece for w in chunk(text, window_words) for piece in split_to_fit(w, fits)] or ['']

    def factory(rows):
        windows = [windows_of(r['text']) for r in rows]
        vectors = [encode(w) for w in windows]
        cache = {}

        def score(query, index):
            if query not in cache:
                cache[query] = encode(windows_of(query))
            return max(float(sum(a * b for a, b in zip(q, d)))
                       for q in cache[query] for d in vectors[index])
        return score
    return factory


def load_sentence_t5(project):
    import sentence_transformers
    from huggingface_hub import model_info
    pin = Path(project) / 'private/model_pins/sentence_t5_candidate_v1.json'
    if pin.exists():
        revision = json.loads(pin.read_text())['revision']
    else:
        revision = model_info(MODEL).sha
        pin.parent.mkdir(parents=True, exist_ok=True)
        pin.write_text(json.dumps({'model_id': MODEL, 'revision': revision,
                                   'purpose': 'Development candidate, not final selection'}))
    model = sentence_transformers.SentenceTransformer(MODEL, revision=revision, device='cpu')

    def fits(text):
        return len(model.tokenizer(text, truncation=False, verbose=False)['input_ids']) <= model.max_seq_length

    def encode(texts):
        if not all(map(fits, texts)):
            raise ValueError('Embedding window exceeds encoder limit; no silent truncation')
        return model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()

    name = 'Sentence-T5 development candidate; not frozen'
    config = {'model_id': MODEL, 'model_revision': revision, 'device': 'cpu',
              'window_words': WINDOW_WORDS, 'max_seq_length': model.max_seq_length,
              'sentence_transformers_version': sentence_transformers.__version__}
    return make_embedding_factory(encode, fits=fits), name, config
