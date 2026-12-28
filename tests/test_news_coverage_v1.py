import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from researchqa.news_coverage_v1 import chunk, head_tail_text, position_coverage, retrieve_prose, segments

FILLER = 'Experts welcomed the announcement during a public event this week. '
NEWS = ('Glacier retreat accelerated in the survey region. ' + FILLER * 60 +
        'Mitochondrial enzyme activity dropped sharply in treated mice. ' + FILLER * 60 +
        'Volunteers reported better sleep quality afterwards.')
ROWS = [{'evidence_id': i, 'modality': 'prose', 'text': t, 'section_path': ['Results']} for i, t in [
    ('P1', 'Glacier retreat accelerated across the survey region.'),
    ('P2', 'Mitochondrial enzyme activity dropped in treated mice.'),
    ('P3', 'Sleep quality reported by volunteers improved.'),
    ('P4', 'The announcement event was public this week.'),
    ('P5', 'Experts welcomed the public announcement.'),
]]


class NewsCoverage(unittest.TestCase):
    def test_every_word_kept_in_order(self):
        self.assertEqual(' '.join(chunk(NEWS, 40)).split(), NEWS.split())

    def test_oversized_sentence_is_split_not_dropped(self):
        text = ' '.join(map(str, range(500)))
        self.assertEqual(' '.join(chunk(text, 150)).split(), text.split())

    def test_segments_are_contiguous_and_complete(self):
        items = list(range(23))
        self.assertEqual(sum(segments(items, 6), []), items)

    def test_head_tail_loses_middle_but_full_keeps_it(self):
        self.assertNotIn('Mitochondrial', head_tail_text(NEWS))
        full, audit = retrieve_prose(ROWS, 'Survey', NEWS, 'full_news', max_records=3)
        self.assertIn('P2', [r['evidence_id'] for r in full])
        self.assertEqual(audit['news_fraction_used'], 1.0)

    def test_record_and_character_budgets(self):
        chosen, _ = retrieve_prose(ROWS, 'Survey', NEWS, max_records=2, max_characters=200)
        self.assertLessEqual(len(chosen), 2)
        self.assertLessEqual(sum(len(r['text']) for r in chosen), 200)

    def test_title_only_needs_no_body_but_others_do(self):
        self.assertTrue(retrieve_prose(ROWS, 'Glacier retreat', policy='title_only')[0])
        with self.assertRaises(ValueError):
            retrieve_prose(ROWS, 'Glacier retreat', '  ')

    def test_deterministic_regardless_of_row_order(self):
        a = retrieve_prose(ROWS, 'Survey', NEWS)[1]['selected_ids']
        b = retrieve_prose(list(reversed(ROWS)), 'Survey', NEWS)[1]['selected_ids']
        self.assertEqual(a, b)

    def test_position_coverage_reports_three_parts(self):
        result = position_coverage(ROWS, NEWS, [r['evidence_id'] for r in ROWS], 40)
        self.assertEqual(set(result), {'start', 'middle', 'end'})
        self.assertEqual(result['middle']['rate'], 1.0)


if __name__ == '__main__':
    unittest.main()
