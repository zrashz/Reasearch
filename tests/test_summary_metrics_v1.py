import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from researchqa.summary_metrics_v1 import outcome_metrics, summarise


def row(**changes):
    base = {'record_id': 'train:1', 'configuration': 'V0-E1', 'news_words': 700, 'status': 'ok',
            'claims_correct': [True, False], 'inventory_ids': ['F1', 'F2'], 'covered_ids': ['F1']}
    base.update(changes)
    return base


class Metrics(unittest.TestCase):
    def test_formulae(self):
        m = outcome_metrics(row())
        self.assertEqual((m['correctness'], m['coverage']), (50, 50))

    def test_abstention_zero_coverage_undefined_correctness(self):
        m = outcome_metrics(row(status='abstained', claims_correct=[], covered_ids=[]))
        self.assertEqual((m['correctness'], m['coverage']), (None, 0))

    def test_empty_inventory_and_failure_excluded(self):
        self.assertIsNone(outcome_metrics(row(inventory_ids=[], covered_ids=[]))['coverage'])
        self.assertIsNone(outcome_metrics(row(status='technical_failure', claims_correct=[], covered_ids=[]))['coverage'])

    def test_grouped_by_article_length(self):
        result = summarise([row(), row(record_id='train:2', news_words=100)])
        self.assertEqual(set(result['V0-E1']), {'all', 'long', 'short'})

    def test_invalid_inputs(self):
        for bad in [row(covered_ids=['F9']), row(claims_correct=['yes']), row(status='done')]:
            with self.assertRaises(ValueError):
                outcome_metrics(bad)
        with self.assertRaises(ValueError):
            summarise([row(), row()])


if __name__ == '__main__':
    unittest.main()
