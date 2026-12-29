import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from researchqa.hybrid_retrieval_v1 import make_hybrid_factory
from researchqa.news_coverage_v1 import retrieve_prose
from researchqa.numeric_sentence_v1 import check_numeric_text, compare, quantities

YES = lambda premise, claim: {'entailment': .99, 'neutral': .01, 'contradiction': 0}
NO = lambda premise, claim: {'entailment': .1, 'neutral': .9, 'contradiction': 0}


class Hybrid(unittest.TestCase):
    rows = [{'evidence_id': 'a', 'text': 'Sleep duration and memory'},
            {'evidence_id': 'b', 'text': 'Rest helps recall'},
            {'evidence_id': 'c', 'text': 'Unrelated soil chemistry'}]

    def test_combines_both_rankings(self):
        semantic = lambda rows: (lambda q, i: [.5, .9, 0][i])
        score = make_hybrid_factory(semantic)(self.rows)
        self.assertGreater(score('sleep memory', 1), score('sleep memory', 2))
        self.assertGreater(score('sleep memory', 0), score('sleep memory', 2))

    def test_works_with_the_retriever(self):
        factory = make_hybrid_factory(lambda rows: (lambda q, i: 0.0))
        chosen, _ = retrieve_prose(self.rows, 'sleep memory', 'Sleep improves memory.',
                                   max_records=1, scorer_factory=factory)
        self.assertEqual(chosen[0]['evidence_id'], 'a')


class Numbers(unittest.TestCase):
    def status(self, claim, source):
        return compare(claim, source)['status']

    def test_parsing(self):
        q = quantities('About 1.2 million people, 35% and IL-6 in COVID-19 over 10 years')
        self.assertEqual([(int(x['value']), x['unit']) for x in q], [(1200000, ''), (35, '%'), (10, 'year')])
        self.assertEqual([x['bound'] for x in q], ['approx', '', 'gt'])

    def test_match_and_rounding(self):
        self.assertEqual(self.status('Risk fell by 35%.', 'Risk was reduced by 35.4 percent.'), 'match')
        self.assertEqual(self.status('About 1.2 million cases.', 'There were 1,234,567 cases.'), 'match')

    def test_wrong_value_unit_direction_and_bound(self):
        source = 'Risk was reduced by 35% in adults.'
        self.assertEqual(self.status('Risk was reduced by 53% in adults.', source), 'mismatch')
        self.assertEqual(self.status('Risk was reduced by 35 days in adults.', source), 'unresolved')
        self.assertEqual(self.status('Risk was increased by 35% in adults.', source), 'unresolved')
        self.assertEqual(self.status('Risk was reduced by up to 35% in adults.', source), 'unresolved')
        self.assertEqual(self.status('Risk was reduced by 35% in adults.',
                                     'Risk was reduced by up to 35% in adults.'), 'unresolved')

    def test_swapped_groups_withheld(self):
        source = 'Risk was 30% in women and 20% in men.'
        self.assertEqual(self.status('Risk was 20% in women.', source), 'unresolved')
        self.assertEqual(self.status('Risk was 20% in women and 30% in men.', source), 'unresolved')
        self.assertEqual(self.status('Risk was 30% in women and 20% in men.', source), 'match')

    def test_copied_clause_with_other_numbers_in_sentence(self):
        source = 'We show that pH at 60°–55° S falls quickly, whereas it rises at 50°–45° S.'
        self.assertEqual(self.status('pH at 60°–55° S falls quickly.', source), 'match')
        self.assertEqual(self.status('pH at 50°–45° S falls quickly.', source), 'unresolved')
        self.assertEqual(self.status('Risk was 20% in women.', 'Risk was 30% in women and 20% in men.'), 'unresolved')
        self.assertEqual(self.status('Risk fell by 5%.', 'We did not find that risk fell by 5%, or 9%.'), 'unresolved')

    def test_nli_never_overrides_numbers_and_numbers_need_nli(self):
        cited = {'p': {'text': 'Treatment reduced symptom risk by 35% in adults.', 'modality': 'prose'}}
        good = 'Treatment reduced symptom risk by 35% in adults.'
        bad = 'Treatment reduced symptom risk by 53% in adults.'
        self.assertEqual(check_numeric_text(good, cited, YES)['label'], 'Supported')
        self.assertEqual(check_numeric_text(good, cited, NO)['label'], 'Insufficient Evidence')
        self.assertEqual(check_numeric_text(bad, cited, YES)['label'], 'Refuted')


if __name__ == '__main__':
    unittest.main()
