"""Offline boundary checks for Modern Street Ballads' distinct printed units.

No song text is typed here. Every expected line, title and note is read from
`candidates.json` (the importer's own output, in the repository) by key, and
the editorial rubric the adapter rewrites is read from `adapter.py` by
pattern. The only literals left are the structural labels the adapter itself
emits (`[CHORUS]`, `# APPARATUS: `, `(Spoken)`, the `* * * * * *` rule),
which are format markers, not sung words.
"""
import json
from pathlib import Path
import re
import unittest

HERE = Path(__file__).resolve().parent


def sung_lines(text):
    """The sung lines of one unit, by the register's rule: non-blank, and not
    a `#` apparatus line or a `[` label."""
    return [l for l in text.splitlines() if l.strip() and not l.startswith(('#', '['))]


class StreetWitnessTest(unittest.TestCase):
    def setUp(self):
        self.rows = {x['id']: x for x in json.loads((HERE / 'candidates.json').read_text())}
        self.adapter = (HERE / 'adapter.py').read_text()

    def test_indexed_and_supplemental_units(self):
        self.assertEqual(sum(x['indexed'] for x in self.rows.values()), 138)
        self.assertEqual(len(self.rows), 139)
        supplemental = [x for x in self.rows.values() if not x['indexed']]
        self.assertEqual(len(supplemental), 1)
        extra = supplemental[0]
        self.assertEqual(extra['id'], 'page_4-john-hobbs')
        # The separately titled unit opens on a verse line that carries its
        # own printed title (read from the row), not on an apparatus line.
        first = sung_lines(extra['text'])[0]
        self.assertEqual(extra['text'].splitlines()[0], first)
        self.assertIn(extra['title'], first)
        # ... and it is not folded into the unit printed before it.
        self.assertNotIn(extra['title'], self.rows['page_1']['text'])
        self.assertTrue(self.rows['page_1']['text'].endswith('# APPARATUS: * * * * * *'))

    def test_structural_labels_are_not_sung_words(self):
        self.assertEqual(self.rows['page_1']['verse_line_count'], len(sung_lines(self.rows['page_1']['text'])))
        self.assertIn('[CHORUS]', self.rows['page_1']['text'])
        # The editorial rubric is read from the adapter's own rule, by file.
        rubric = re.search(r"if line == '(\([^']*\))':", self.adapter).group(1)
        self.assertIn('# APPARATUS: ' + rubric, self.rows['page_52']['text'])
        self.assertNotIn(rubric, sung_lines(self.rows['page_52']['text']))
        self.assertEqual(self.rows['page_173']['text'].count('# APPARATUS: (Spoken)'), 10)
        for row in self.rows.values():
            sung = sung_lines(row['text'])
            self.assertFalse(any(line.startswith('(Spoken)') for line in sung))
            self.assertNotIn('( Chorus. )', sung)
            self.assertNotIn('* * * * * *', sung)

    def test_prose_and_trailing_footnote_not_lyrics(self):
        prose = self.rows['page_313']
        self.assertEqual(prose['disposition'], 'excluded')
        self.assertEqual(prose['verse_line_count'], 0)
        # The prose unit is numbered paragraphs, none of them verse.
        self.assertTrue(all(re.match(r'\d+ ', l) for l in sung_lines(prose['text'])))
        # A trailing footnote would add a sung line past the unit's own verse
        # count, so every eligible unit's sung lines must equal that count.
        for row in self.rows.values():
            if row['disposition'] == 'eligible':
                self.assertEqual(len(sung_lines(row['text'])), row['verse_line_count'], row['id'])
        butchers = self.rows['page_403']
        self.assertEqual(len(sung_lines(butchers['text'])), butchers['verse_line_count'])
        # Editorial notes the importer set aside never appear in any unit's text.
        notes = [n for row in self.rows.values() for n in row['editorial_notes_excluded']]
        self.assertTrue(notes)
        for note in notes:
            for row in self.rows.values():
                self.assertNotIn(note, row['text'], row['id'])
        for row in self.rows.values():
            self.assertNotIn('Footnote_', row['text'])
            self.assertNotRegex(row['text'], r'\{\d+\}|\[\d+\]')


if __name__ == '__main__':
    unittest.main()
