import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from researchqa.embedding_retrieval_v1 import make_embedding_factory, split_to_fit
from researchqa.news_coverage_v1 import retrieve_prose
from researchqa.sentence_nli_v1 import check_text

CLAIM = 'Glacier retreat accelerated across the survey region.'
MATCH = {'text': CLAIM, 'modality': 'prose'}
OTHER = {'text': 'Volunteers reported better sleep quality.', 'modality': 'prose'}


def yes(premise, claim):
    return {'entailment': .97, 'neutral': .02, 'contradiction': .01}


class AnchorPolicy(unittest.TestCase):
    def test_original_rule_is_default(self):
        result = check_text(CLAIM, {'A': MATCH, 'B': OTHER}, yes)
        self.assertEqual(result['label'], 'Insufficient Evidence')

    def test_any_rule_keeps_supported_claim_and_names_weak_anchor(self):
        result = check_text(CLAIM, {'B': OTHER, 'A': MATCH}, yes, 'any')
        self.assertEqual(result['label'], 'Supported')
        self.assertEqual((result['supporting_ids'], result['unsupporting_ids']), (['A'], ['B']))

    def test_any_rule_still_needs_support(self):
        self.assertEqual(check_text(CLAIM, {'B': OTHER}, yes, 'any')['label'], 'Insufficient Evidence')

    def test_any_rule_blocks_contradiction(self):
        def score(premise, claim):
            if 'not' in premise:
                return {'entailment': .01, 'neutral': .01, 'contradiction': .98}
            return yes(premise, claim)
        against = {'text': 'Glacier retreat had not accelerated across the survey region.'}
        self.assertEqual(check_text(CLAIM, {'A': MATCH, 'C': against}, score, 'any')['label'], 'Insufficient Evidence')

    def test_unknown_policy(self):
        with self.assertRaises(ValueError):
            check_text(CLAIM, {'A': MATCH}, yes, 'most')


class EmbeddingScorer(unittest.TestCase):
    def test_uses_late_window_of_long_passage(self):
        encode = lambda texts: [[1.0, 0.0] if 'enzyme' in t else [0.0, 1.0] for t in texts]
        rows = [{'evidence_id': 'P1', 'text': 'filler ' * 300 + 'enzyme'},
                {'evidence_id': 'P2', 'text': 'filler'}]
        chosen, audit = retrieve_prose(rows, 'enzyme', 'enzyme activity changed.', max_records=1,
                                       scorer_factory=make_embedding_factory(encode), scorer_name='fake')
        self.assertEqual(chosen[0]['evidence_id'], 'P1')
        self.assertEqual(audit['scorer'], 'fake')

    def test_token_heavy_window_is_split_without_losing_words(self):
        text = ' '.join(map(str, range(100)))
        pieces = split_to_fit(text, lambda t: len(t.split()) <= 30)
        self.assertTrue(all(len(p.split()) <= 30 for p in pieces))
        self.assertEqual(' '.join(pieces), text)


if __name__ == '__main__':
    unittest.main()
