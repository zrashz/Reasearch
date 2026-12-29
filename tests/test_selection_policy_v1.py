import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from researchqa.sentence_nli_v1 import check_text, select_span, stem

CLAIM = 'Vaccination reduced infection and lowered hospital admissions.'
TWO = 'Vaccinations reduce infections. Weather was mild. Hospital admissions were lower as well.'


class SelectionPolicy(unittest.TestCase):
    def test_strict_stays_the_default(self):
        self.assertIsNone(select_span(CLAIM, TWO))

    def test_word_forms(self):
        self.assertEqual(stem('increases'), stem('increased'))

    def test_two_sentences_with_exact_offsets(self):
        span = select_span(CLAIM, TWO, 'two-sentence')
        self.assertEqual(len(span['parts']), 2)
        for part in span['parts']:
            self.assertEqual(TWO[part['start']:part['end']], part['text'])
        self.assertNotIn('Weather', span['text'])

    def test_unrelated_source_is_still_rejected(self):
        self.assertIsNone(select_span(CLAIM, 'Rain affects rivers. Fish live there.', 'two-sentence'))

    def test_nli_still_decides(self):
        no = lambda p, c: {'entailment': .1, 'neutral': .8, 'contradiction': .1}
        result = check_text(CLAIM, {'a': {'text': TWO}}, no, 'any', 'two-sentence')
        self.assertEqual(result['label'], 'Insufficient Evidence')

    def test_unknown_policy(self):
        with self.assertRaises(ValueError):
            select_span(CLAIM, TWO, 'loose')


if __name__ == '__main__':
    unittest.main()
