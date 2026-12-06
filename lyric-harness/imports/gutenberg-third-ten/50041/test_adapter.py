"""Source-specific boundary/faithfulness checks; no shared-engine changes."""
import gzip
import hashlib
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
# Song text this file checks is CITED, not quoted: it is read from the byte-pinned
# source witness by html line number at test time (1-based, source.html.gz).
SOURCE_LINES = gzip.decompress((HERE/'source.html.gz').read_bytes()).decode('utf-8-sig').split('\n')


def src_line(number):
    """The cleaned text of one source html line, as the adapter reads it."""
    out = adapter.clean(SOURCE_LINES[number - 1])
    assert out, f'source line {number} is empty'
    return out


class SourceBoundaryTests(unittest.TestCase):
    def test_offline_replay(self):
        self.assertEqual(adapter.extract(), ROWS)
        meta = json.loads((HERE/'collection.json').read_text())
        self.assertEqual(hashlib.sha256(gzip.decompress((HERE/'source.html.gz').read_bytes())).hexdigest(),meta['retrieval']['sha256'])

    def test_contents_reconciled(self):
        contents = json.loads((HERE/'contents.json').read_text())
        self.assertEqual(len(ROWS), 71)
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
        self.assertEqual({r['id'] for r in ROWS if r['disposition']=='excluded'}, {'58', '67'})

    def test_first_last_boundaries(self):
        self.assertEqual(BY['1']['text'].splitlines()[0], src_line(550))
        self.assertEqual(BY['71']['text'].splitlines()[-1], src_line(3905))
        self.assertTrue(all(row['verse_line_count'] >= 8 for row in ROWS))

    def test_whole_final_stanzas(self):
        self.assertIn(src_line(2408), BY['38']['text'].splitlines())
        self.assertIn(src_line(2435), BY['38']['text'].splitlines())

class StageDirectionTests(unittest.TestCase):
    def test_wilderness_stage_directions_excluded(self):
        text = BY['17']['text']
        lines = text.splitlines()
        # Source lines 1390 (Music), 1398.. (Solo), 1412 (Symphony) and 1422.. (Dance & Chorus)
        # are staging, printed in the witness but not sung.
        self.assertNotIn(src_line(1390), text)
        for n in (1398, 1415, 1425, 1435, 1445, 1455):
            self.assertNotIn(src_line(n), text)
        self.assertNotIn(src_line(1412).strip('[].'), text)
        for n in (1422, 1432, 1442, 1452):
            label, sung = src_line(n).split('—', 1)
            self.assertNotIn(label + '—', text)
            self.assertIn(sung, lines)
        self.assertIn(src_line(1395), lines)

if __name__ == '__main__':
    unittest.main()
