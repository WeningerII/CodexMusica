"""Regression checks for source boundaries in the supplied nursery edition.

No song text is typed here. The extracted rows (candidates.json) are checked
against their own structure (the numbered source blocks) and against the
integrated Library file that integrate.py wrote from them, read by item key at
test time (corpus/library/gutenberg-ten/30418). A work that lost its last
stanza, or took a neighbour's, fails because the stanza count falls below
the number of source blocks it was built from, or because its lines no longer
equal the Library item's lines.
"""
import json
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROWS = json.loads((HERE / 'candidates.json').read_text())
LIBRARY = HERE.parents[2] / 'corpus/library/gutenberg-ten/30418/eng_anonymous_e7a8aa2d.txt'
ITEM = re.compile(r'\[item: PG30418-(\d+)\]')
SONGS = re.compile(r'^# songs: (\d+)$', re.M)


def library_items():
    """-> ({row id: [stanza, ...]}, declared song count): each stanza is the
    list of its sung lines, read from the Library file."""
    text = LIBRARY.read_text(encoding='utf-8')
    items = {}
    for chunk in re.split(r'\n(?=--- TITLE: )', text)[1:]:
        stanzas, cur = [], None
        for raw in chunk.splitlines():
            line = raw.strip()
            if line.startswith('--- TITLE:') or line.startswith('---') or line.startswith('#'):
                continue
            if re.fullmatch(r'\[.*\]', line):
                cur = []
                stanzas.append(cur)
            elif line:
                cur.append(line)
        items[ITEM.search(chunk).group(1)] = stanzas
    return items, int(SONGS.search(text).group(1))


def row_stanzas(row):
    return [[l for l in block.splitlines() if l.strip()]
            for block in row['text'].split('\n\n') if block.strip()]


class SourceBoundaryTests(unittest.TestCase):
    def test_continuations_are_complete_works(self):
        multi = [row for row in ROWS if len(row['source_blocks']) > 1]
        # The edition lays out three works over several printed blocks.
        self.assertEqual(sorted(tuple(row['source_blocks']) for row in multi),
                         [(20, 21), (49, 50, 51), (73, 74)])
        items, _ = library_items()
        for row in multi:
            blocks = row['source_blocks']
            self.assertEqual(blocks, list(range(blocks[0], blocks[-1] + 1)), row['id'])
            stanzas = row_stanzas(row)
            # At least one stanza per printed block (a block may hold more):
            # the continuation is not cut short to its first block.
            self.assertGreaterEqual(len(stanzas), len(blocks), row['id'])
            self.assertEqual(stanzas, items[row['id']], row['id'])
            last = stanzas[-1][-1]
            self.assertRegex(last, r'[.!?]$', row['id'])
            first_lines = {r['text'].splitlines()[0] for r in ROWS if r is not row}
            self.assertNotIn(last, first_lines, row['id'])

    def test_all_source_blocks_accounted_once(self):
        self.assertEqual(len(ROWS), 103)
        self.assertEqual(sorted(block for row in ROWS for block in row['source_blocks']), list(range(1, 108)))
        # Stage directions of the edition (the "Note." lines and the finger
        # numerals) are not sung words and are stripped from every row.
        for row in ROWS:
            for line in row['text'].splitlines():
                self.assertFalse(re.match(r'(Note\.|\d+[.,]? )', line), row['id'])
                self.assertFalse(re.fullmatch(r'[\d, ]+', line), row['id'])
        self.assertFalse(any('[Pg ' in row['text'] for row in ROWS))

    def test_rows_match_integrated_library_item_by_item(self):
        items, declared = library_items()
        self.assertEqual(len(items), declared)
        # Rows the integration dropped as duplicates are the only ones absent.
        for row in ROWS:
            if row['id'] in items:
                self.assertEqual(row_stanzas(row), items[row['id']], row['id'])


if __name__ == '__main__':
    unittest.main()
