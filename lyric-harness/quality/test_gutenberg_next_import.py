#!/usr/bin/env python3
"""Regressions for the ten-collection Gutenberg data import.

Run: python3 quality/test_gutenberg_next_import.py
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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from quality import corpus_lines as CL  # noqa: E402
BATCH = ROOT / 'imports' / 'gutenberg-next-ten'
SPEC = importlib.util.spec_from_file_location('gutenberg_next_ten_import', BATCH / 'integrate.py')
IMPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IMPORT)
BOOKS = {'69378', '27195', '58414', '51226', '934', '40048',
         '50878', '13646', '1568', '3138'}
#: Words this batch declares a reading for that the lexicon has since learned
#: to read itself. The approved asset's bytes stay as approved, so each such
#: word is named here and must be read exactly as the asset declares it.
#: REPINNED 2026-11-22 from "no declared word is one the lexicon can read":
#: the high fallback now folds a stem in `-le` into `-ly` (bug hunt finding
#: 15), so it reads the cited word itself, with the phones book 1568 declares.
#: THE OWNER'S RULE (1 Dec 2026): this file types no song text. The one word
#: the batch declares that the lexicon now reads is CITED by file, candidate
#: and row, read at test time, never quoted.
SINCE_READ_AT = ('1568', 'line-1019', 3)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


SINCE_READ = {read_json(BATCH / 'pronunciations' / (SINCE_READ_AT[0] + '.json'))
              [SINCE_READ_AT[1]]['pronunciations'][SINCE_READ_AT[2]]['word']}

#: A line that opens with one letter and a dash run joined to the next word.
#: The reader's v2 scheme reads that dash run as punctuation, so these rows
#: change token position; the shape is named here, the lines are the batch's.
DASH_OPENING = re.compile(r'[A-Za-z]--[A-Za-z]')

PLAIN = CL.filter_from(words='3-9', letters=True)


def plain_lines(n, tag):
    """n drawn lines, each of a different normalized text, none starting with
    a bracket or comment mark (letters-only). Drawn by seed, so a failing
    message prints CL.seed()."""
    got, seen = [], set()
    for i, line in enumerate(CL.lines(n * 3, tag, where=PLAIN)):
        key = IMPORT.normalized(line)
        if key and key not in seen:
            seen.add(key)
            got.append(line)
        if len(got) == n:
            return got
    raise AssertionError('%s: too few different lines (seed %s)' % (tag, CL.seed()))


class DuplicateRegressionTests(unittest.TestCase):
    def setUp(self):
        self.index = IMPORT.Duplicates()

    def test_punctuation_case_and_spacing_do_not_import_same_words_twice(self):
        first, second = plain_lines(2, 'test_gutenberg_next_import/same_words')
        self.index.add(first + '\n' + second, 'existing:1', 'title-a')
        bare = str.maketrans('', '', ',.;:!?"')
        variant = first.translate(bare).upper() + '\n\n' + second.translate(bare) + '!'
        self.assertNotEqual(variant, first + '\n' + second)
        match = self.index.match(variant)
        self.assertIsNotNone(match, 'seed %s' % CL.seed())
        self.assertEqual(match['reference'], 'existing:1')
        self.assertIn('identical words', match['basis'])

    def test_normalization_folds_case_marks_and_punctuation(self):
        # Drawn words, joined by a dash and a semicolon, one of them given an
        # accent: the normal form is the plain words, lower case, one space.
        tag = 'test_gutenberg_next_import/normalized'
        w1, w2, w3 = [d['word'] for d in CL.draw_words(
            3, tag, where=lambda w: w.isalpha() and 'e' in w)]
        typed = '%s\u2014%s; %s!' % (w1.capitalize(), w2.upper(),
                                      w3.replace('e', '\u00e9', 1))
        self.assertEqual(IMPORT.normalized(typed), ' '.join([w1, w2, w3]),
                         'seed %s' % CL.seed())

    def test_changed_opening_with_substantial_shared_verse_is_same_work(self):
        lines = plain_lines(7, 'test_gutenberg_next_import/changed_opening')
        self.index.add('\n'.join(lines[:6]), 'old-hymnal:17', 'title-b')
        # Same last five lines, a different first one: five of six distinct
        # lines shared.
        match = self.index.match('\n'.join([lines[6]] + lines[1:6]))
        self.assertIsNotNone(match, 'seed %s' % CL.seed())
        self.assertEqual(match['reference'], 'old-hymnal:17')
        self.assertEqual(match['shared_distinct_lines'], 5)

    def test_generic_common_first_line_does_not_conflate_different_hymns(self):
        lines = plain_lines(7, 'test_gutenberg_next_import/common_first_line')
        # Two different four-line works that share only their first line.
        self.index.add('\n'.join(lines[:4]), 'existing:2', 'title-c')
        other = '\n'.join([lines[0]] + lines[4:7])
        self.assertIsNone(self.index.match(other), 'seed %s' % CL.seed())

    def test_one_repeated_line_does_not_supply_false_corroboration(self):
        repeated, old, new = plain_lines(
            3, 'test_gutenberg_next_import/repeated_line')
        self.index.add('\n'.join([repeated, repeated, old]), 'existing:3', 'title-d')
        self.assertIsNone(self.index.match('\n'.join([repeated, repeated, new])),
                          'seed %s' % CL.seed())


class SectionRegressionTests(unittest.TestCase):
    def test_supplied_bracketed_words_are_not_mistaken_for_control_marks(self):
        first, second = plain_lines(2, 'test_gutenberg_next_import/bracketed')
        head, _, rest = first.partition(' ')
        bracketed = '[' + head + '] ' + rest
        self.assertEqual(IMPORT.verse_lines(bracketed + '\n[CHORUS]\n' + second),
                         [bracketed, second], 'seed %s' % CL.seed())

    def test_stanza_labels_leave_words_and_stanza_boundaries_intact(self):
        a, b, c, d = plain_lines(4, 'test_gutenberg_next_import/stanzas')
        item = {'id': 'stanzas', 'text': '\n'.join([a, b]) + '\n\n' + '\n'.join([c, d])}
        self.assertEqual(IMPORT.marked_text(item),
                         '[VERSE 1]\n%s\n%s\n\n[VERSE 2]\n%s\n%s' % (a, b, c, d),
                         'seed %s' % CL.seed())

    def test_printed_chorus_and_refrain_remain_in_order_without_new_words(self):
        verse1, chorus, verse2, invented = plain_lines(
            4, 'test_gutenberg_next_import/chorus_refrain')
        item = {'id': 'chorus',
                'text': '\n\n'.join([verse1, chorus, verse2, chorus]),
                'sections': [
                    {'type': 'verse', 'lines': [verse1]},
                    {'type': 'chorus', 'lines': [chorus]},
                    {'type': 'verse', 'lines': [verse2]},
                    {'type': 'refrain', 'lines': [chorus]},
                ]}
        marked = IMPORT.marked_text(item)
        self.assertEqual(marked,
                         '[VERSE 1]\n%s\n\n[CHORUS]\n%s\n\n[VERSE 2]\n%s\n\n'
                         '[REFRAIN]\n%s' % (verse1, chorus, verse2, chorus),
                         'seed %s' % CL.seed())
        self.assertEqual(IMPORT.verse_lines(marked), IMPORT.verse_lines(item['text']))
        # A chorus section whose words are not the printed ones is refused.
        item['sections'][1]['lines'] = [invented]
        with self.assertRaisesRegex(ValueError, 'changes verse words'):
            IMPORT.marked_text(item)


class BatchEvidenceTests(unittest.TestCase):
    def test_optional_pronunciations_bind_only_missing_imported_occurrences(self):
        # The approved asset was bound under reader scheme v1 (prepared
        # 2026-10-09, before the reader batch) and its bytes stay as approved:
        # every set validates verbatim under v1, and a v2 reader rebinds it by
        # raw span (`pronunciation.rebind_occurrences`) without losing a row.
        import lyric_harness as LH
        from quality.pronunciation import (rebind_occurrences, v1_bound_declarations,
                                           validate_choices)
        lex = LH.Lexicon(fallback='high', strip_parens=False, reader_scheme='v1')
        lex_v2 = lex.with_reader_scheme('v2')
        moved = []
        imported = {}
        for path in sorted(IMPORT.DEST.rglob('*.txt')):
            for title, _, rows in IMPORT.lyric_items(path):
                match = re.search(r'\[item: PG(\d+)-(.*?)\]$', title)
                imported[(match[1], match[2])] = {row.text for row in rows}
        words = set()
        since_read = set()
        work_count = declaration_count = 0
        for book in BOOKS:
            payloads = read_json(BATCH / 'pronunciations' / (book + '.json'))
            for candidate_id, payload in payloads.items():
                with self.subTest(book=book, candidate=candidate_id):
                    self.assertEqual(set(payload), {'pronunciations'})
                    lines = imported[(book, candidate_id)]
                    choices = validate_choices(payload['pronunciations'], lex)
                    self.assertTrue(choices)
                    self.assertTrue(v1_bound_declarations(payload['pronunciations']))
                    rebound = rebind_occurrences(choices, 'v1', 'v2', strip_parens=False)
                    self.assertEqual(validate_choices(rebound, lex_v2), rebound)
                    self.assertEqual(len(rebound), len(choices))
                    moved += [(a['line'], a['word'], a['token'], b['token'])
                              for a, b in zip(choices, rebound) if a['token'] != b['token']]
                    for choice in choices:
                        self.assertIn(choice['line'], lines)
                        self.assertEqual(choice['basis'], 'declared')
                        if choice['word'] not in words:
                            phones, unread = lex.transcribe_word(choice['word'])
                            if choice['word'] in SINCE_READ:
                                self.assertFalse(unread, choice['word'])
                                self.assertEqual(phones, choice['phones'],
                                                 choice['word'])
                                since_read.add(choice['word'])
                            else:
                                self.assertTrue(unread, choice['word'])
                            words.add(choice['word'])
                    work_count += 1
                    declaration_count += len(choices)
        self.assertEqual((work_count, declaration_count), (1030, 9638))
        # A named word the lexicon no longer reads is a stale entry.
        self.assertEqual(since_read, SINCE_READ)
        # Exactly ten rows change position, all on the six lines opening with
        # a letter and a dash run, which v2 reads as punctuation (an extra token).
        self.assertEqual(len(moved), 10, moved)
        self.assertEqual(len({line for line, *_ in moved}), 6, moved)
        self.assertTrue(all(DASH_OPENING.match(line) and new > old
                            for line, word, old, new in moved), moved)
        coverage = read_json(BATCH / 'pronunciations' / 'coverage.json')
        self.assertEqual(coverage['works_with_prepared_declarations'], work_count)
        self.assertEqual(coverage['prepared_declarations'], declaration_count)

    def test_a_v2_library_analysis_rebinds_the_injected_set(self):
        # The scheduler injects one candidate's set verbatim. A v2 analysis
        # moves each row to the token with the same raw span before it
        # validates; the same rows refuse as declared under v2 positions.
        import lyric_harness as LH
        from library.analysis import AnalysisSession
        from quality.pronunciation import validate_choices
        payloads = read_json(BATCH / 'pronunciations' / '69378.json')
        rows = next(p['pronunciations'] for p in payloads.values()
                    if any(DASH_OPENING.match(r['line']) for r in p['pronunciations']))
        lines = list(dict.fromkeys(r['line'] for r in rows))
        with self.assertRaises(ValueError):
            validate_choices(rows, LH.Lexicon(strip_parens=False, reader_scheme='v2'))
        reading = {'reading_unit_id': 'caller-owned-fixture:eng', 'reading_revision': 'fixture-v1',
                   'language': 'eng', 'text': '\n'.join(lines)}
        session = AnalysisSession(reading, {'pronunciations': rows},
                                  {'layers': ['sound'], 'schemas': []})
        bound = session.phon.lexicon.pronunciations
        self.assertEqual(len(bound), len(rows))
        self.assertTrue(any(b['token'] != r['token'] for b, r in zip(bound, rows)))
        for b in bound:
            self.assertEqual(LH.line_tokens(b['line'], strip_parens=False)[b['token'] - 1], b['word'])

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
    def test_supplied_edition_years_are_not_ebook_release_dates(self):
        expected = {'69378': 1926, '27195': 1922, '58414': 1851,
                    '51226': 1860, '40048': 1842, '50878': 1860,
                    '13646': 1894, '1568': 1907, '3138': 1911}
        for book, year in expected.items():
            self.assertEqual(self.metadata[book]['publication_year'], year, book)
        # Gilbert's supplied transcription credits two editions; do not
        # silently replace that evidence with a guessed single original date.
        self.assertIn('1884', self.metadata['934']['edition'])
        self.assertIn('1920', self.metadata['934']['edition'])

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
        previous = set((ROOT / 'corpus/library/gutenberg-ten').rglob('*.txt'))
        compared = {ROOT / row['path'] for row in audit['existing_sources']}
        self.assertTrue(previous)
        self.assertTrue(previous.issubset(compared))

    def test_workaday_deduplication_retains_the_complete_longer_witness(self):
        rows = {row['id']: row for row in self.candidates['69378']}
        short, long = rows['line01857'], rows['line03773']
        self.assertEqual(len(IMPORT.verse_lines(short['text'])), 8)
        self.assertEqual(len(IMPORT.verse_lines(long['text'])), 48)
        audit = {row['key']: row for row in read_json(BATCH / 'audit.json')['entries']}
        self.assertEqual(audit['69378:line01857']['outcome'], 'duplicate')
        self.assertEqual(audit['69378:line03773']['outcome'], 'imported')
        self.assertEqual(audit['69378:line01857']['duplicate_of']['reference'],
                         '69378:line03773')



if __name__ == '__main__':
    unittest.main(verbosity=2)
