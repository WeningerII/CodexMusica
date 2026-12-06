#!/usr/bin/env python3
"""Regressions for the ten-collection Gutenberg data import.

Run: python3 quality/test_gutenberg_third_import.py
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
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quality import corpus_lines as CL
BATCH = ROOT / 'imports' / 'gutenberg-third-ten'
SPEC = importlib.util.spec_from_file_location('gutenberg_third_ten_import', BATCH / 'integrate.py')
IMPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IMPORT)
BOOKS = set(IMPORT.IDS)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


PLAIN = CL.filter_from(letters=True)


def plain_lines(n, tag, punctuated=False):
    """n sung lines drawn by seed (quality/corpus_lines.py): plain letters,
    three or more words, different after the importer's own normalization.
    `punctuated` keeps only lines that carry punctuation to strip."""
    def where(line):
        return (len(line.split()) >= 3 and PLAIN(line)
                and (not punctuated or re.search(r'[,.;:!?]', line)))
    # Draw extra and keep the first n that stay distinct once normalized.
    out, seen = [], set()
    for line in CL.lines(n * 3, tag, where):
        if IMPORT.normalized(line) not in seen:
            seen.add(IMPORT.normalized(line))
            out.append(line)
    return out[:n]


def replay(tag):
    """The seed a failure message names, so the draw can be replayed."""
    return f'(LYRIC_DRAW_SEED={CL.seed()}, tag {tag})'


class DuplicateRegressionTests(unittest.TestCase):
    def setUp(self):
        self.index = IMPORT.Duplicates()

    def test_punctuation_case_and_spacing_do_not_import_same_words_twice(self):
        tag = 'test_gutenberg_third_import/duplicate_normalization'
        where = lambda line: (len(line.split()) >= 3 and re.search(r'[,.;:!?]', line)
                              and PLAIN(line))
        first, second = CL.lines(2, tag, where)
        self.index.add(first + '\n' + second, 'existing:1', 'title one')
        # Same words, other case, punctuation dropped or replaced, extra blank line.
        again = (re.sub(r'[,.;:!?"]', ' ', first).lower() + '\n\n'
                 + re.sub(r'[,.;:!?"]', ' ', second).upper() + '!')
        match = self.index.match(again)
        self.assertIsNotNone(match, replay(tag))
        self.assertEqual(match['reference'], 'existing:1', replay(tag))
        self.assertIn('identical words', match['basis'])
        # normalized(): case folded, dash and punctuation as spaces, accent dropped.
        w1, w2, w3 = [d['word'] for d in CL.draw_words(
            3, tag, lambda w: w.isascii() and w.isalpha() and 'e' in w)]
        accented = w3.replace('e', '\u00e9', 1)
        self.assertEqual(
            IMPORT.normalized(w1.capitalize() + '\u2014' + w2.upper() + '; ' + accented + '!'),
            ' '.join([w1, w2, w3]), replay(tag))

    def test_changed_opening_with_substantial_shared_verse_is_same_work(self):
        tag = 'test_gutenberg_third_import/changed_opening'
        old_open, new_open, *shared = plain_lines(7, tag)
        self.index.add('\n'.join([old_open, *shared]), 'old-hymnal:17', 'title one')
        match = self.index.match('\n'.join([new_open, *shared]))
        self.assertIsNotNone(match, replay(tag))
        self.assertEqual(match['reference'], 'old-hymnal:17', replay(tag))
        self.assertEqual(match['shared_distinct_lines'], 5, replay(tag))

    def test_generic_common_first_line_does_not_conflate_different_hymns(self):
        tag = 'test_gutenberg_third_import/common_first_line'
        common, *rest = plain_lines(7, tag)
        self.index.add('\n'.join([common, *rest[:3]]), 'existing:2', 'title two')
        other = '\n'.join([common, *rest[3:]])
        self.assertIsNone(self.index.match(other), replay(tag))

    def test_one_repeated_line_does_not_supply_false_corroboration(self):
        tag = 'test_gutenberg_third_import/repeated_line'
        repeated, other, new = plain_lines(3, tag)
        self.index.add('\n'.join([repeated, repeated, other]), 'existing:3', 'title three')
        self.assertIsNone(self.index.match('\n'.join([repeated, repeated, new])),
                          replay(tag))


class SectionRegressionTests(unittest.TestCase):
    def test_supplied_bracketed_words_are_not_mistaken_for_control_marks(self):
        tag = 'test_gutenberg_third_import/bracketed_words'
        first, second = plain_lines(2, tag)
        head, rest = first.split(None, 1)
        bracketed = '[' + head + '] ' + rest
        self.assertEqual(IMPORT.verse_lines(bracketed + '\n[CHORUS]\n' + second),
                         [bracketed, second], replay(tag))

    def test_stanza_labels_leave_words_and_stanza_boundaries_intact(self):
        tag = 'test_gutenberg_third_import/stanza_labels'
        a, b, c, d = plain_lines(4, tag)
        item = {'id': 'stanzas', 'text': f'{a}\n{b}\n\n{c}\n{d}'}
        self.assertEqual(IMPORT.marked_text(item),
                         f'[VERSE 1]\n{a}\n{b}\n\n[VERSE 2]\n{c}\n{d}', replay(tag))

    def test_printed_chorus_and_refrain_remain_in_order_without_new_words(self):
        tag = 'test_gutenberg_third_import/chorus_and_refrain'
        verse_one, chorus, verse_two, invented = plain_lines(4, tag)
        item = {'id': 'chorus',
                'text': f'{verse_one}\n\n{chorus}\n\n{verse_two}\n\n{chorus}',
                'sections': [
                    {'type': 'verse', 'lines': [verse_one]},
                    {'type': 'chorus', 'lines': [chorus]},
                    {'type': 'verse', 'lines': [verse_two]},
                    {'type': 'refrain', 'lines': [chorus]},
                ]}
        marked = IMPORT.marked_text(item)
        self.assertEqual(marked,
                         f'[VERSE 1]\n{verse_one}\n\n[CHORUS]\n{chorus}\n\n'
                         f'[VERSE 2]\n{verse_two}\n\n[REFRAIN]\n{chorus}', replay(tag))
        self.assertEqual(IMPORT.verse_lines(marked), IMPORT.verse_lines(item['text']),
                         replay(tag))
        item['sections'][1]['lines'] = [invented]
        with self.assertRaisesRegex(ValueError, 'changes verse words', msg=replay(tag)):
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
        self.assertEqual(len(BOOKS), 10)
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
    def test_supplied_editions_have_pre_1931_evidence(self):
        for book, metadata in self.metadata.items():
            with self.subTest(book=book):
                self.assertTrue(metadata['edition'])
                self.assertTrue(metadata.get('rights_evidence', metadata.get('rights')))
                if metadata.get('publication_year') is not None:
                    self.assertLess(metadata['publication_year'], 1931)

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

    def test_checked_import_reproduces_committed_outputs_without_writing(self):
        paths = [BATCH / 'audit.json', *sorted(IMPORT.DEST.rglob('*.txt'))]
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        result = subprocess.run([sys.executable, str(BATCH / 'integrate.py'), '--check'],
                                cwd=ROOT, capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in paths})
        self.assertEqual(set(IMPORT.DEST.rglob('*.txt')), set(paths[1:]))

    def test_source_manifest_pins_every_staged_import_file(self):
        manifest = {row['path']: row for row in read_json(BATCH / 'source_manifest.json')}
        for path in IMPORT.DEST.rglob('*.txt'):
            raw = path.read_bytes()
            record = manifest['lyric-harness/' + path.relative_to(ROOT).as_posix()]
            expected = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
            self.assertEqual(record['sha'], expected)
            self.assertEqual(record['size'], len(raw))

    def test_previous_batch_is_in_duplicate_comparison_population(self):
        audit = read_json(BATCH / 'audit.json')
        previous = set((ROOT / 'corpus/library/gutenberg-ten').rglob('*.txt')) | set((ROOT / 'corpus/library/gutenberg-next-ten').rglob('*.txt'))
        compared = {ROOT / row['path'] for row in audit['existing_sources']}
        self.assertTrue(previous)
        self.assertTrue(previous.issubset(compared))

if __name__ == '__main__':
    unittest.main(verbosity=2)
