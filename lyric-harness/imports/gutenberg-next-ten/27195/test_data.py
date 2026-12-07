"""Offline boundary, dialect-preservation and scope tests for PG27195.

Owner's rule (1 Dec 2026): this file holds no song text. Every title, line,
dialect word, spoken line and footnote the checks need is CITED: read at test
time from the pinned source (source.html.gz, beside this file) by poem ordinal
and line, so the importer is checked against its own source and nothing is typed.
"""
import gzip
import hashlib
import json
from pathlib import Path
import re
import runpy
import unicodedata
import unittest

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
MACRON, BREVE = '\u0304', '\u0306'
MARKS = {MACRON: '=', BREVE: ')'}
ROLE_LINE = re.compile(r'^(\([^)]*\))\s*(.+)$')
SPOKEN_LINE = re.compile(r'^\((?:Fiddler|Banjo Picker)\)')


def _clean(node):
    copy = BeautifulSoup(str(node), 'html.parser')
    for junk in copy.select('.pagenum, .fnanchor'):
        junk.decompose()
    return re.sub(r'\s+', ' ', copy.get_text()).strip()


def source_poems():
    """The Part I poems of the pinned source, in printed order, read directly
    from the HTML: {title, lines, footnotes}."""
    soup = BeautifulSoup(gzip.decompress((HERE / 'source.html.gz').read_bytes()), 'html.parser')
    part1, part2 = soup.find_all('h2')[1:3]
    poems = []
    for div in soup.select('div.poem'):
        if not part1.sourceline < div.sourceline < part2.sourceline:
            continue
        lines = []
        for stanza in div.select('div.stanza'):
            for span in stanza.find_all('span', class_=lambda c: c and re.fullmatch(r'i\d+', c), recursive=False):
                if _clean(span):
                    lines.append(_clean(span))
        notes = []
        for ref in div.select('a.fnanchor[href]'):
            target = soup.find(id=ref['href'][1:])
            note = _clean(target.find_parent('div', class_='footnote')) if target else ''
            if note and note not in notes:
                notes.append(note)
        heads = div.find_all('h5')
        poems.append({'title': _clean(heads[0]) if heads else None, 'lines': lines, 'footnotes': notes})
    return poems


def ascii_marks(word):
    """The witness's ASCII notation for a decoded word: ō -> [=o], ĕ -> [)e]."""
    out = []
    for ch in word:
        d = unicodedata.normalize('NFD', ch)
        out.append('[%s%s]' % (MARKS[d[1]], d[0]) if len(d) == 2 and d[1] in MARKS and d[0].isascii() else ch)
    return ''.join(out)


class TalleyWitnessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adapter = runpy.run_path(str(HERE / 'adapter.py'))
        cls.rows = json.loads((HERE / 'candidates.json').read_text())
        cls.poems = source_poems()

    def test_offline_replay_and_complete_source_partition(self):
        self.assertEqual(self.adapter['extract'](), self.rows)
        self.assertEqual(len(self.rows), 349)
        self.assertEqual(len(self.poems), 349)
        self.assertEqual(sum(r['disposition'] == 'eligible' for r in self.rows), 333)
        self.assertEqual(sum(r['source_section'] == 'Foreign Section' for r in self.rows), 13)
        self.assertTrue(all(r['disposition'] == 'excluded' for r in self.rows[336:]))
        # Titles are read from the source's own headings, by ordinal.
        self.assertEqual(self.rows[335]['title'], self.poems[335]['title'])
        self.assertEqual(self.rows[300]['title'], self.poems[300]['title'])
        self.assertEqual(self.rows[300]['verse_line_count'], 75)
        for r in self.rows:
            self.assertEqual(r['text_sha256'], hashlib.sha256(r['text'].encode()).hexdigest())

    def test_pronunciation_aids_and_spelling_are_not_standardized(self):
        decode = self.adapter['decode_ascii_marks']
        # Every pronunciation-marked word the source prints, written back in the
        # witness's ASCII notation, must decode to exactly the printed word.
        marked = sorted({w for p in self.poems for l in p['lines'] for w in l.split()
                         if any(c in (MACRON, BREVE) for c in unicodedata.normalize('NFD', w))})
        encoded = [ascii_marks(w) for w in marked]
        self.assertTrue(all('[' in e for e in encoded), 'a marked word did not encode')
        for kind in ('[=', '[)'):
            self.assertTrue(any(kind in e for e in encoded), 'source prints no %s mark' % kind)
        self.assertEqual(decode(' '.join(encoded)), unicodedata.normalize('NFC', ' '.join(marked)))
        # Dialect spelling and the printed marks survive into the row text: every
        # printed verse line of the source is a line of its row, unaltered.
        marks_source = marks_rows = 0
        for i, (row, poem) in enumerate(zip(self.rows, self.poems)):
            have = row['text'].splitlines()
            for line in poem['lines']:
                if line in ('Interlocution:', 'Translation') or SPOKEN_LINE.match(line):
                    continue
                m = ROLE_LINE.match(line)
                expect = m[2] if m and '# APPARATUS: speaker ' + m[1] in row['text'] else line
                self.assertIn(expect, have, 'poem %d: a source line was altered' % (i + 1))
                marks_source += sum(c in (MACRON, BREVE) for c in unicodedata.normalize('NFD', expect))
            marks_rows += sum(c in (MACRON, BREVE) for c in unicodedata.normalize('NFD', row['text']))
        self.assertGreater(marks_rows, 0)
        self.assertEqual(marks_rows, marks_source)
        for r in self.rows:
            self.assertNotIn('[=', r['text'])
            self.assertNotIn('[Pg', r['text'])
            self.assertNotRegex(r['text'], r'\[\d+\]')

    def test_spoken_prose_and_speaker_roles_are_apparatus(self):
        text = self.rows[58]['text']
        spoken = [l for l in self.poems[58]['lines'] if SPOKEN_LINE.match(l)]
        self.assertTrue(spoken)
        for line in spoken:
            self.assertIn('# APPARATUS: spoken interlocution: ' + line, text)
            self.assertNotIn(line, text.splitlines())
        self.assertEqual(self.rows[58]['verse_line_count'], 14)
        # The verse printed after the spoken passage stays verse.
        last = self.poems[58]['lines'][-1]
        self.assertIn(last, text.splitlines())
        roles = [m for m in map(ROLE_LINE.match, self.poems[93]['lines']) if m]
        self.assertTrue(roles)
        for m in roles:
            self.assertIn('# APPARATUS: speaker ' + m[1] + '\n' + m[2], self.rows[93]['text'])
        footnote = re.sub(r'^\[\d+\]\s*', '', self.poems[0]['footnotes'][0])
        sentence = footnote.split('. ')[0] + '.'
        self.assertNotIn(sentence, self.rows[0]['text'])
        self.assertTrue(any(sentence in n for n in self.rows[0]['editorial_notes_excluded']))

    def test_explicit_mixed_language_and_incomplete_witness_exclusions(self):
        for i in [249, 251]:
            self.assertEqual(self.rows[i]['disposition'], 'excluded')
            self.assertIn('original_language_unresolved:', self.rows[i]['reason'])
        self.assertEqual(self.rows[327]['disposition'], 'excluded')
        self.assertIn('incomplete_source_work:', self.rows[327]['reason'])
        self.assertEqual(json.loads((HERE / 'collection.json').read_text())['publication_year'], 1922)


if __name__ == '__main__':
    unittest.main()
