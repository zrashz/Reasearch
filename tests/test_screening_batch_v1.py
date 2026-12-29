import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_screening_batch_v1 import build, norm_doi


class Batch(unittest.TestCase):
    def test_skips_used_and_duplicate_dois_and_is_repeatable(self):
        records = [{'DOI': '10.1/a'}, {'DOI': 'https://doi.org/10.1/B'}, {'DOI': '10.1/b'},
                   {'DOI': ''}, {'DOI': '10.1/c'}]
        args = ({'train:0'}, {'10.1/c'}, 10)
        rows = build(records, *args)
        self.assertEqual([r['doi'] for r in rows], ['10.1/b'])
        self.assertEqual(rows, build(records, *args))

    def test_doi_prefixes(self):
        self.assertEqual(norm_doi('DOI: 10.1/X'), '10.1/x')


if __name__ == '__main__':
    unittest.main()
