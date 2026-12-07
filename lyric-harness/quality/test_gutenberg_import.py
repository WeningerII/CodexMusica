#!/usr/bin/env python3
"""Regressions for the ten-collection Gutenberg data import.

Run: python3 quality/test_gutenberg_import.py
The suite_sweep quality/test_*.py discovery includes this executable suite.
"""
from collections import Counter
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
import unicodedata
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'imports' / 'gutenberg-ten'
SPEC = importlib.util.spec_from_file_location('gutenberg_ten_import', BATCH / 'integrate.py')
IMPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IMPORT)
sys.path.insert(0, str(ROOT))
from quality import corpus_lines as CL  # noqa: E402
BOOKS = {'46041', '20476', '76498', '22223', '76941', '21300',
         '65524', '30418', '56625', '59263'}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


class Drawn(unittest.TestCase):
    """Song text for these tests is drawn by seed from the real song
    collection (quality/corpus_lines.py), one tag per test; a failure message
    carries the seed so the draw can be replayed."""

    def setUp(self):
        self.tag = 'test_gutenberg_import/' + self._testMethodName
        self.seed = 'LYRIC_DRAW_SEED=%d' % CL.seed()

    def lines(self, n):
        """n sung lines of four to nine plain words, distinct after the
        importer's own normalization (so no two are the same work-line)."""
        got = CL.lines(n + 8, self.tag,
                       where=CL.filter_from(words='4-9', max_chars=60, letters=True))
        out, seen = [], set()
        for line in got:
            key = IMPORT.normalized(line)
            if key and key not in seen:
                seen.add(key)
                out.append(line)
        self.assertGreaterEqual(len(out), n, self.seed)
        return out[:n]


class DuplicateRegressionTests(Drawn):
    def setUp(self):
        super().setUp()
        self.index = IMPORT.Duplicates()

    def test_punctuation_case_and_spacing_do_not_import_same_words_twice(self):
        lines = self.lines(4)
        self.index.add('\n'.join(lines), 'existing:1', 'a')
        punct = ',.;:!?'
        # Same words: alternate lines upper/lower case, drop or change their
        # closing punctuation, widen the spacing, and put blank lines between.
        again = '\n\n'.join(
            '  '.join((l.upper() if i % 2 == 0 else l.lower()).rstrip(punct).split())
            + ('' if i % 2 == 0 else ' ;')
            for i, l in enumerate(lines))
        self.assertNotEqual(again, '\n'.join(lines), self.seed)
        match = self.index.match(again)
        self.assertIsNotNone(match, self.seed)
        self.assertEqual(match['reference'], 'existing:1', self.seed)
        self.assertIn('identical words', match['basis'], self.seed)

    def test_normalization_drops_case_punctuation_and_accents(self):
        words = [d['word'] for d in CL.draw_words(
            3, self.tag, where=lambda w: w.isalpha() and any(c in w for c in 'aeiou'))]

        def accented(word):
            vowel = next(c for c in word if c in 'aeiou')
            return unicodedata.normalize(
                'NFC', word.replace(vowel, vowel + '\u0301', 1))

        messy = '\u2014'.join(accented(w).capitalize() + sep
                              for w, sep in zip(words, ('; ', ' ', '')))
        self.assertEqual(IMPORT.normalized(messy + '!'), ' '.join(words), self.seed)

    def test_changed_opening_with_substantial_shared_verse_is_same_work(self):
        old = self.lines(7)
        opening, verse = old[6], old[:6]
        self.index.add('\n'.join(verse), 'old-hymnal:17', 'a')
        match = self.index.match('\n'.join([opening, *verse[1:]]))
        self.assertIsNotNone(match, self.seed)
        self.assertEqual(match['reference'], 'old-hymnal:17', self.seed)
        self.assertEqual(match['shared_distinct_lines'], 5, self.seed)

    def test_generic_common_first_line_does_not_conflate_different_hymns(self):
        lines = self.lines(7)
        first, one, other = lines[0], lines[1:4], lines[4:7]
        self.index.add('\n'.join([first, *one]), 'existing:2', 'a')
        self.assertIsNone(self.index.match('\n'.join([first, *other])), self.seed)

    def test_one_repeated_line_does_not_supply_false_corroboration(self):
        repeated, own, new = self.lines(3)
        self.index.add('\n'.join([repeated, repeated, own]), 'existing:3', 'a')
        self.assertIsNone(self.index.match('\n'.join([repeated, repeated, new])),
                          self.seed)


class SectionRegressionTests(Drawn):
    def test_supplied_bracketed_words_are_not_mistaken_for_control_marks(self):
        first, last = self.lines(2)
        head, _, rest = first.partition(' ')
        bracketed = '[' + head + '] ' + rest
        self.assertEqual(
            IMPORT.verse_lines(bracketed + '\n[CHORUS]\n' + last),
            [bracketed, last], self.seed)

    def test_stanza_labels_leave_words_and_stanza_boundaries_intact(self):
        a, b, c, d = self.lines(4)
        item = {'id': 'stanzas', 'text': a + '\n' + b + '\n\n' + c + '\n' + d}
        self.assertEqual(IMPORT.marked_text(item),
                         '[VERSE 1]\n' + a + '\n' + b + '\n\n'
                         '[VERSE 2]\n' + c + '\n' + d, self.seed)

    def test_printed_chorus_and_refrain_remain_in_order_without_new_words(self):
        verse1, chorus, verse2, invented = self.lines(4)
        item = {'id': 'chorus',
                'text': verse1 + '\n\n' + chorus + '\n\n' + verse2 + '\n\n' + chorus,
                'sections': [
                    {'type': 'verse', 'lines': [verse1]},
                    {'type': 'chorus', 'lines': [chorus]},
                    {'type': 'verse', 'lines': [verse2]},
                    {'type': 'refrain', 'lines': [chorus]},
                ]}
        marked = IMPORT.marked_text(item)
        self.assertEqual(marked,
                         '[VERSE 1]\n' + verse1 + '\n\n'
                         '[CHORUS]\n' + chorus + '\n\n'
                         '[VERSE 2]\n' + verse2 + '\n\n'
                         '[REFRAIN]\n' + chorus, self.seed)
        self.assertEqual(IMPORT.verse_lines(marked), IMPORT.verse_lines(item['text']),
                         self.seed)
        # A chorus printed with words the verse text never had is refused.
        item['sections'][1]['lines'] = [invented]
        with self.assertRaisesRegex(ValueError, 'changes verse words', msg=self.seed):
            IMPORT.marked_text(item)


class BatchEvidenceTests(unittest.TestCase):
    def test_every_imported_lyric_line_survives_the_actual_library_reader(self):
        candidates = {book + ':' + str(item['id']): item
                      for book in BOOKS
                      for item in read_json(BATCH / book / 'candidates.json')}
        audit = read_json(BATCH / 'audit.json')
        imported = {item['key'] for item in audit['entries'] if item['outcome'] == 'imported'}
        seen = set()
        for path in sorted(IMPORT.DEST.rglob('*.txt')):
            for title, _, rows in IMPORT.lyric_items(path):
                match = re.search(r'\[item: PG(\d+)-(.*?)\]$', title)
                self.assertIsNotNone(match, title)
                key = match[1] + ':' + match[2]
                self.assertNotIn(key, seen)
                seen.add(key)
                with self.subTest(key=key):
                    self.assertEqual([row.text for row in rows],
                                     IMPORT.verse_lines(candidates[key]['text']))
        self.assertEqual(seen, imported)

    @classmethod
    def setUpClass(cls):
        cls.candidates = {book: read_json(BATCH / book / 'candidates.json')
                          for book in BOOKS}
        cls.metadata = {book: read_json(BATCH / book / 'collection.json')
                        for book in BOOKS}

    def test_all_ten_sources_have_unique_accounted_candidate_identifiers(self):
        self.assertEqual(set(IMPORT.IDS), BOOKS)
        for book, rows in self.candidates.items():
            with self.subTest(collection=book):
                self.assertTrue(rows)
                identifiers = [str(row['id']) for row in rows]
                self.assertEqual(len(identifiers), len(set(identifiers)))
                for row in rows:
                    self.assertIn(row['disposition'], {'eligible', 'excluded'})
                    self.assertTrue(row.get('source_locator'))
                    if row['disposition'] == 'excluded':
                        self.assertTrue(row.get('reason'))
                    else:
                        self.assertTrue(IMPORT.verse_lines(row['text']))
        # These editions number the works themselves; anthology contents totals
        # are not targets and are deliberately not substituted for their units.
        for book, last in {'46041': 1324, '20476': 1008, '76498': 594,
                           '56625': 121, '59263': 88}.items():
            with self.subTest(numbered_collection=book):
                self.assertEqual({int(r['id']) for r in self.candidates[book]},
                                 set(range(1, last + 1)))

    def test_supplied_edition_years_are_not_original_or_ebook_release_dates(self):
        self.assertEqual(self.metadata['21300']['publication_year'], 1929)
        self.assertEqual(self.metadata['76498']['publication_year'], 1927)
        self.assertIn('publication_year', self.metadata['59263'])
        self.assertIsNone(self.metadata['59263']['publication_year'])

    def test_audit_is_complete_disjoint_and_traces_each_candidate_text(self):
        audit = read_json(BATCH / 'audit.json')
        entries = audit['entries']
        expected = {book + ':' + str(row['id']): (book, row)
                    for book, rows in self.candidates.items() for row in rows}
        actual = {row['key']: row for row in entries}
        self.assertEqual(len(actual), len(entries), 'audit has repeated candidate keys')
        self.assertEqual(set(actual), set(expected), 'audit omits or invents candidates')
        outcomes = Counter()
        for key, (book, candidate) in expected.items():
            row = actual[key]
            self.assertEqual(row['collection'], book)
            self.assertIn(row['outcome'], {'imported', 'duplicate', 'excluded'})
            outcomes[(book, row['outcome'])] += 1
            self.assertEqual(row['text_sha256'],
                             hashlib.sha256(candidate['text'].encode()).hexdigest())
            if candidate['disposition'] == 'excluded':
                self.assertEqual(row['outcome'], 'excluded')
                self.assertEqual(row['reason'], candidate['reason'])
            else:
                self.assertIn(row['outcome'], {'imported', 'duplicate'})
            if row['outcome'] == 'duplicate':
                self.assertTrue(row['duplicate_of']['reference'])
                self.assertTrue(row['duplicate_of']['basis'])
                self.assertNotEqual(row['duplicate_of']['reference'], key)
        summary = {row['collection']: row for row in audit['summary']}
        self.assertEqual(set(summary), BOOKS)
        for book, rows in self.candidates.items():
            with self.subTest(collection=book):
                counts = summary[book]
                self.assertEqual(counts['candidates'], len(rows))
                self.assertEqual(sum(counts[k] for k in ('imported', 'duplicate', 'excluded')),
                                 len(rows))
                for kind in ('imported', 'duplicate', 'excluded'):
                    self.assertEqual(counts[kind], outcomes[(book, kind)])

    def test_audit_description_is_not_runtime_docstring_data(self):
        # Docstrings are metadata: compilers can clean their whitespace or
        # omit them under -OO. Neither may change the serialized import audit.
        with patch.object(IMPORT.Duplicates, '__doc__', None):
            files, _ = IMPORT.build()
        self.assertEqual(json.loads(files[BATCH / 'audit.json']),
                         read_json(BATCH / 'audit.json'))

    def test_checked_import_reproduces_committed_outputs_without_writing(self):
        paths = [BATCH / 'audit.json', *sorted(IMPORT.DEST.rglob('*.txt'))]
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        result = subprocess.run([sys.executable, str(BATCH / 'integrate.py'), '--check'],
                                cwd=ROOT, capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in paths})
        self.assertEqual(set(IMPORT.DEST.rglob('*.txt')), set(paths[1:]))

    def test_production_admission_and_derived_censuses_include_the_import(self):
        approved = read_json(ROOT / 'library/catalog_sources.json')
        # Later admitted batches may extend production without displacing any
        # byte-pinned member of this batch's historical comparison population.
        approved_by_path = {row['path']: row for row in approved['tree']}
        for row in read_json(BATCH / 'source_manifest.json'):
            self.assertEqual(approved_by_path.get(row['path']), row, row['path'])
        current = []
        for path in sorted((ROOT / 'corpus').rglob('*')):
            if path.is_file():
                raw = path.read_bytes()
                current.append({'path': 'lyric-harness/' + path.relative_to(ROOT).as_posix(),
                                'sha': hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest(),
                                'size': len(raw)})
        self.assertEqual(approved['tree'], current)
        docker = (ROOT.parent / 'mcp/Dockerfile').read_text()
        self.assertEqual(re.search(r'--repo-sha\s+([a-f0-9]{40})', docker)[1],
                         approved['repository_commit'])
        assets = read_json(ROOT / 'data/runtime_assets.json')
        pinned = {row['path']: row for asset in assets['assets']
                  for row in asset['files']}
        for name in ('data/sources.tsv', 'data/section_marks.tsv'):
            raw = (ROOT / name).read_bytes()
            self.assertEqual(pinned[name]['bytes'], len(raw), name)
            self.assertEqual(pinned[name]['sha256'], hashlib.sha256(raw).hexdigest(), name)
        from quality import section_marks
        self.assertEqual(section_marks.check(), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
