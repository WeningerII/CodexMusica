"""Regression checks for multi-part songs and repeated musical settings."""
import json
import re
import unittest
from pathlib import Path

ROWS = json.loads(Path(__file__).with_name('candidates.json').read_text())

# The sung words below are cited, not typed: each is read at test time from the
# imported library copy of this book, by file and line number, so this file holds
# no song text. The library copy is the repository's own second record of the
# same songs (corpus/library/gutenberg-ten/56625), written from candidates.json.
LIBRARY = (Path(__file__).resolve().parents[3] / 'corpus' / 'library' / 'gutenberg-ten'
           / '56625' / 'eng_traditional_s_baring_gould_editorial_adaptations_050c6a4b.txt')
LIBRARY_LINES = LIBRARY.read_text(encoding='utf-8').splitlines()
ITEM = re.compile(r'^--- TITLE: .* \[item: PG56625-(\d+)\]$')


def library_line(number, song):
    """Line `number` (1-based) of the library file, which must be a sung line
    of song `song` (the item header above it names that song)."""
    text = LIBRARY_LINES[number - 1].strip()
    assert text and not text.startswith(('#', '---', '[')), (number, 'is not a sung line')
    for earlier in reversed(LIBRARY_LINES[:number - 1]):
        item = ITEM.match(earlier)
        if item:
            assert item[1] == str(song), (number, 'is in song', item[1], 'not', song)
            return text
    raise AssertionError((number, 'has no item header above it'))


def editorial_quotation(row):
    """The verse an editorial note quotes, read from the note itself: the
    block of the note that opens with a quotation mark."""
    blocks = [b for b in row['source_note'].split('\n\n') if b.strip().startswith('"')]
    assert blocks, 'the note quotes no verse'
    return [line.strip() for line in blocks[0].splitlines() if line.strip()]


class SourceBoundaryTests(unittest.TestCase):
    def test_numbered_works_complete(self):
        self.assertEqual([int(row['id']) for row in ROWS], list(range(1, 122)))
        self.assertEqual(len(ROWS[49]['source_sections']), 2)
        self.assertIn('without division', ROWS[49]['source_note'])
        last_sung = [l.strip() for l in LIBRARY_LINES if l.strip() and not l.startswith(('#', '---', '['))][-1]
        self.assertEqual(library_line(len(LIBRARY_LINES), 121), last_sung)
        self.assertEqual(ROWS[-1]['text'].splitlines()[-1], last_sung)

    def test_repeated_setting_is_not_appended(self):
        flora = ROWS[57]
        self.assertEqual(len(flora['text'].split('\n\n')), 4)
        self.assertEqual(len(flora['alternate_musical_setting']['text'].split('\n\n')), 4)
        self.assertNotEqual(flora['text'], flora['alternate_musical_setting']['text'])

    def test_printed_section_labels_are_not_sung(self):
        self.assertEqual(sum(len(row.get('source_section_labels', [])) for row in ROWS), 27)
        self.assertEqual(ROWS[81]['sections'][1]['type'], 'refrain')
        self.assertIn(library_line(4412, 85), ROWS[84]['text'].splitlines())
        for row in ROWS:
            self.assertFalse(any(line.startswith(('CHORUS:', 'CHORUS.')) or line == 'Refrain'
                                 for line in row['text'].splitlines()))
            if 'sections' in row:
                self.assertEqual(row['text'], '\n\n'.join('\n'.join(s['lines']) for s in row['sections']))

    def test_optional_stanzas_keep_all_sung_words(self):
        paul_jones = ROWS[107]['text']
        self.assertEqual(len(paul_jones.split('\n\n')), 7)
        self.assertIn(library_line(5346, 108), paul_jones.splitlines())
        self.assertIn(library_line(5358, 108), paul_jones.splitlines())
        self.assertNotIn('[', paul_jones)
        self.assertNotIn(']', paul_jones)

    def test_editorial_verse_quote_not_song(self):
        # No. 25's note quotes a verse from Percy's Reliques; it is read from
        # that note and must not have been taken for song text.
        quoted = editorial_quotation(ROWS[24])
        self.assertGreater(len(quoted), 1)
        for line in quoted:
            self.assertNotIn(line.strip('"'), ROWS[24]['text'].splitlines())
        self.assertFalse(any('Project Gutenberg' in row['text'] for row in ROWS))
        self.assertFalse(any('[Listen]' in row['text'] for row in ROWS))


if __name__ == '__main__':
    unittest.main()
