"""Source-specific boundary/faithfulness checks; no shared-engine changes."""
import gzip
import hashlib
import html
import importlib.util
import json
from pathlib import Path
import re
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('adapter_' + HERE.name, HERE/'adapter.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
ROWS = json.loads((HERE/'candidates.json').read_text())
BY = {r['id']:r for r in ROWS}

# Boundary and refrain lines are CITED, not typed: each is read at test time from
# the pinned source page (source.html.gz) by its line number there. The numbers
# are the printed lines of that page: the first sung line of song 1, the last
# sung line of song 68, the margin refrain of song 21, and the four printed
# repeats of song 23's margin refrain.
SOURCE_LINES = gzip.decompress((HERE/'source.html.gz').read_bytes()).decode('utf-8-sig').split('\n')
FIRST_SONG_LINE = 395
LAST_SONG_LINE = 3458
SONG_21_MARGIN_LINE = 1252
SONG_23_MARGIN_LINES = (1387, 1395, 1403, 1411)


def source_line(number):
    """The sung text printed on line `number` (1-based) of the source page."""
    raw = SOURCE_LINES[number - 1]
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', raw))).strip()


def within(row, number):
    """True when source line `number` falls inside the row's own song unit."""
    later = [r['source_html_line'] for r in ROWS if r['source_html_line'] > row['source_html_line']]
    return row['source_html_line'] < number < (min(later) if later else len(SOURCE_LINES) + 1)


class SourceBoundaryTests(unittest.TestCase):
    def test_offline_replay(self):
        self.assertEqual(adapter.extract(), ROWS)
        meta = json.loads((HERE/'collection.json').read_text())
        self.assertEqual(hashlib.sha256(gzip.decompress((HERE/'source.html.gz').read_bytes())).hexdigest(),meta['retrieval']['sha256'])

    def test_contents_reconciled(self):
        contents = json.loads((HERE/'contents.json').read_text())
        self.assertEqual(len(ROWS), 68)
        mapped = [r['candidate_id'] for r in contents if 'candidate_id' in r]
        self.assertEqual(sorted(mapped,key=int),sorted(BY,key=int))
        self.assertEqual(len(mapped),len(set(mapped)))

    def test_source_apparatus_is_not_sung(self):
        for row in ROWS:
            self.assertNotRegex(row['text'],r'\[Pg? ?\d+\]|\[\d+\]|\[A\]')
            self.assertNotIn('Copied by permission',row['text'])
            self.assertNotIn('Project Gutenberg',row['text'])
            self.assertNotIn('Public domain',row['text'])
            self.assertNotRegex(row['text'],r'(?m)^(CHORUS|Chorus|Air|Tune)[.—:]')
            if 'sections' in row:
                self.assertEqual(row['text'],'\n\n'.join('\n'.join(s['lines']) for s in row['sections']))
            self.assertEqual(row['verse_line_count'],sum(bool(l) for l in row['text'].splitlines()))

    def test_reviewed_exclusions(self):
        self.assertEqual({r['id'] for r in ROWS if r['disposition']=='excluded'}, {'52'})

    def test_first_last_boundaries(self):
        first, last = source_line(FIRST_SONG_LINE), source_line(LAST_SONG_LINE)
        self.assertTrue(first and last)
        self.assertTrue(within(BY['1'], FIRST_SONG_LINE))
        self.assertTrue(within(BY['68'], LAST_SONG_LINE))
        self.assertEqual(BY['1']['text'].splitlines()[0], first)
        self.assertEqual(BY['68']['text'].splitlines()[-1], last)
        self.assertTrue(all(row['verse_line_count'] >= 8 for row in ROWS))

    def test_margin_refrain_retained(self):
        margin = source_line(SONG_21_MARGIN_LINE)
        self.assertTrue(margin)
        self.assertTrue(within(BY['21'], SONG_21_MARGIN_LINE))
        self.assertIn(margin, BY['21']['text'])
        repeats = {source_line(n) for n in SONG_23_MARGIN_LINES}
        self.assertEqual(len(repeats), 1)
        self.assertTrue(all(within(BY['23'], n) for n in SONG_23_MARGIN_LINES))
        self.assertEqual(BY['23']['text'].splitlines().count(repeats.pop()), len(SONG_23_MARGIN_LINES))

if __name__ == '__main__':
    unittest.main()
