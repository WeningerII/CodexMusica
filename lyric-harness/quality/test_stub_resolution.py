#!/usr/bin/env python3
"""MISSING.md A-1: full-block reference resolution on production paths.

NO LINE HERE IS CHOSEN. Every sung line is drawn by seed from the staged
English collection (`quality/corpus_lines.py`), and every printed pointer
(`&c.`) is BUILT from a drawn line by this file's own rule:
the line's first words, then the pointer. The run prints its seed. The
expected answers follow from how a pointer is built: its incipit is the
words it was built from, and it resolves to the block whose first line
those words open.

The checks of the Welsh, Finnish and Malay pointers were deleted on
7 Dec 2026 by the owner's ruling that the non-English tests go.

The engine reads printed chorus labels in one song file only, by its file
name (`grid._printed_chorus_labels`); the file and its name stand here
because that is the engine's gate. The owner ruled on 7 Dec 2026 that the
engine read printed chorus labels in every file; that engine change
rewrites the two checks on it, and until it lands they read the one file.
The labels check draws songs from every song of that file that prints a
chorus label at a marked block opening (this file's own reading of the
labels), and asks what holds of every such song: the label is never sung,
and each printed pointer is counted. It does not ask that every pointer resolves: that held
of four hand-picked songs, and of 46 of the 51 labelled songs with a
pointer when this was written, so asking it of a drawn song would be
choosing songs by the verdict.
"""
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path
from fractions import Fraction

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lyric_harness as LH
from quality import corpus_lines as CL
from quality import grid as G
from quality import mark_coverage

#: A word, as this file builds pointers from it: letters joined by
#: apostrophes.
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")
#: A line a pointer can be built from: ASCII letters, spaces and plain
#: punctuation, no hyphen or quote that would part words differently.
_PLAIN = re.compile(r"[A-Za-z][A-Za-z ,.;:!?']*")
#: This file's own statement of the English pointer, at a line's end.
_POINTER = re.compile(r"(?:&c\.?|\betc\.?)\W*$", re.I)


def _words(line):
    return _WORD.findall(line)


def _plain(line):
    return (bool(_PLAIN.fullmatch(line)) and not _POINTER.search(line)
            and 4 <= len(_words(line)) <= 12)


def _pointer(words, mark=", &c."):
    """-> a printed pointer: the words, then the mark."""
    return " ".join(words) + mark


SEED = CL.seed()
_RUN = CL.run(2, "test_stub_resolution/chorus", where=lambda r: (
    all(_plain(l) for l in r)
    and [w.lower() for w in _words(r[0])[:3]]
    != [w.lower() for w in _words(r[1])[:3]]))
CHORUS = list(_RUN["lines"])
#: The chorus's own pointer: its first line's first three words.
STUB = _pointer(_words(CHORUS[0])[:3])
#: Four other lines, none opening on the chorus's first word.
OTHER = CL.lines(4, "test_stub_resolution/other", where=lambda l: (
    _plain(l) and l not in CHORUS
    and _words(l)[0].lower() != _words(CHORUS[0])[0].lower()))
print(f"seed {SEED} ({CL.SEED_ENV} to draw others): chorus from "
      f"{_RUN['file']} row {_RUN['row']}")


class StubResolutionTest(unittest.TestCase):
    chorus = CHORUS
    stub = [STUB]

    def compare(self, first, again, blocks):
        return G.compare_returns(first, again, reference_blocks=blocks,
                                 rhyme_key=lambda w: w[-2:], language='eng')

    def test_before_after_and_both_sides(self):
        for blocks in ([self.chorus, self.stub], [self.stub, self.chorus]):
            for first, again in ((self.chorus, self.stub),
                                 (self.stub, self.chorus), (self.stub, self.stub)):
                r = self.compare(first, again, blocks)
                self.assertEqual(r.kind, 'VERBATIM')
                self.assertEqual(r.line_distance, 0)
                self.assertEqual(r.invariant_lines, (1, 2))
                self.assertTrue(r.stub_resolutions)
                self.assertEqual(r.stub_resolutions[0][3], tuple(self.chorus))
                self.assertIn('resolved before comparison', r.describe())
                self.assertIsNone(r.tune_slot_preserved)

    def test_repeated_printings_and_different_endings(self):
        self.assertEqual(self.compare(self.stub, self.chorus,
                                      [self.chorus, self.chorus]).kind, 'VERBATIM')
        changed = [self.chorus[0], OTHER[0]]
        self.assertNotEqual(changed, self.chorus)
        r = self.compare(self.stub, self.chorus, [self.chorus, changed])
        self.assertEqual(r.kind, 'STUB')
        self.assertIsNone(r.line_distance)

    def test_no_guessing_or_chaining(self):
        elsewhere = _pointer(_words(OTHER[1])[:3])
        for stub, blocks in ((['&c.'], [self.chorus]),
                             ([elsewhere], [self.chorus]),
                             (self.stub, [self.stub]),
                             (self.stub, [[self.chorus[0], '&c.']]),
                             (self.stub, [])):
            self.assertEqual(self.compare(stub, self.chorus, blocks).kind, 'STUB')
        # All printed words are evidence: never fall back to a shorter prefix.
        # The chorus's opening words, then a word that is not its next one.
        head = _words(self.chorus[0])[:3]
        nxt = _words(self.chorus[0])[3].lower()
        extra = next(w for l in OTHER for w in _words(l) if w.lower() != nxt)
        longer = _pointer(head + [extra])
        self.assertEqual(self.compare([longer], self.chorus,
                                      [self.chorus]).kind, 'STUB')

    def test_embedded_pointer_and_partial_failure(self):
        r = self.compare([OTHER[2]] + self.stub,
                         [OTHER[2]] + self.chorus, [self.chorus])
        self.assertEqual(r.kind, 'VERBATIM')
        elsewhere = _pointer(_words(OTHER[1])[:3])
        r = self.compare(self.stub + [elsewhere], self.chorus, [self.chorus])
        self.assertEqual(r.kind, 'STUB')
        self.assertEqual(len(r.stub_resolutions), 1)

    def test_shared_detector_and_language(self):
        # A drawn line's first two words, then the English pointer and an
        # editor's footnote mark; the incipit is the words it was built from.
        line = CL.lines(1, "test_stub_resolution/detector/eng",
                        where=lambda l: _plain(l))[0]
        words = _words(line)[:2]
        built = _pointer(words, ", &c. [41]")
        self.assertTrue(LH.is_chorus_stub(built, 'eng'), built)
        self.assertEqual(LH.chorus_stub_incipit(built, 'eng'),
                         " ".join(words) + ",")

    def test_production_corpus_later_chorus_and_song_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'eng_test.txt'
            p.write_text('--- TITLE: first\n[CHORUS]\n' + self.stub[0] +
                         '\n--- author attribution\n[CHORUS]\n' +
                         '\n'.join(self.chorus) +
                         '\n--- TITLE: second\n[CHORUS]\n' + self.stub[0] +
                         '\n[CHORUS]\n' + self.stub[0] + '\n')
            before = p.read_bytes()
            songs = G.read_marked_songs(p, language='eng')
            resolved = G.resolve_marked_references(songs[0])
            self.assertEqual(resolved['resolved'], {0: (1, 3)})
            self.assertEqual(resolved['expanded_lines'], self.chorus * 2)
            self.assertEqual(G.resolve_marked_references(songs[1])['found'], 0)
            report = mark_coverage.scan(tmp)
            self.assertEqual(report['marks']['CHORUS']['ladder'],
                             {'VERBATIM': 1, 'STUB': 1})
            self.assertEqual(p.read_bytes(), before)
            remaining = report['unresolved_references']
            self.assertEqual(len(remaining), 2)
            self.assertTrue(all(row['title'] == 'second' for row in remaining))
            self.assertTrue(all(row['printed'] == self.stub[0] for row in remaining))

    def test_italic_pointer_is_not_a_complete_target(self):
        words = _words(OTHER[3])[:3]
        head = " ".join(words)
        for text in (f"  {head}, _&c._", f"_{head}, &c._",
                     f"_{head}_, &c.", f"{head}, _&c._ [41]"):
            self.assertTrue(LH.is_chorus_stub(text, 'eng'), text)
            self.assertEqual(LH.chorus_stub_incipit(text, 'eng'), head + ',')
            self.assertEqual(LH.chorus_stub_languages(text), ('eng', 'cym'))
            self.assertFalse(LH.is_chorus_stub(text, 'fin'))
        full = [OTHER[2]]
        incomplete = full + [f"{head}, _&c._"]
        pointer = _pointer(_words(OTHER[2])[:3])
        self.assertEqual(self.compare([pointer], full,
                                      [incomplete, full]).kind, 'VERBATIM')
        self.assertEqual(self.compare([pointer], full,
                                      [incomplete]).kind, 'STUB')
        first, *rest = _words(OTHER[0])
        self.assertFalse(LH.is_chorus_stub(f"_{first}_ " + " ".join(rest), 'eng'))

    def test_printed_labels_resolve_without_singing_the_label(self):
        path = Path(__file__).resolve().parents[1] / 'corpus/song/eng_celtic_robert_burns.txt'
        original = path.read_bytes()
        songs = G.read_marked_songs(str(path))
        self.assertEqual(path.read_bytes(), original)
        # This file's own reading of a printed label: Choir.--, Chor.--,
        # Chorus.-- or Chorus-- opening a marked block, or a bare Chorus
        # under a [CHORUS] mark.
        raw = original.decode('utf-8').split('\n')
        labelled, title = set(), None
        for i, line in enumerate(raw):
            if line.startswith('--- TITLE:'):
                title = line[len('--- TITLE:'):].strip()
            elif i and ((re.fullmatch(r"(?:(?:Choir|Chor|Chorus)\.--|Chorus--).+", line)
                         and re.fullmatch(r"\[(?:VERSE \d+|CHORUS|REFRAIN)\]",
                                          raw[i - 1].strip()))
                        or (line in ('Chorus', '# APPARATUS: Chorus')
                            and raw[i - 1].strip() == '[CHORUS]')):
                labelled.add(title)
        pool = sorted(s.title for s in songs if s.title in labelled
                      and any(_POINTER.search(re.sub(r"_", "", l))
                              for b in s.blocks for l in b.lines))
        drawn = random.Random(f"{SEED}/test_stub_resolution/labelled").sample(pool, 4)
        print(f"          drawn 4 of {len(pool)} labelled songs "
              f"with a pointer")
        for title in drawn:
            song = next(s for s in songs if s.title == title)
            pointers = sum(bool(_POINTER.search(re.sub(r"_", "", l)))
                           for b in song.blocks for l in b.lines)
            report = G.resolve_marked_references(song)
            self.assertEqual(report['stubs'], pointers, title)
            self.assertLessEqual(report['found'], report['stubs'], title)
            self.assertFalse(any(line.startswith(('Chorus', 'Choir.', 'Chor.'))
                                 for line in report['expanded_lines']), title)

    def test_printed_label_scope_and_source_coordinates(self):
        opening = OTHER[0]
        raw = ['--- TITLE: example', '[VERSE 1]', 'Chor.--' + opening,
               OTHER[1], '[REFRAIN]', _pointer(_words(opening)[:1])]
        with tempfile.TemporaryDirectory() as tmp:
            for filename, found in [('eng_celtic_robert_burns.txt', 1),
                                    ('eng_other.txt', 0)]:
                path = Path(tmp) / filename
                path.write_text('\n'.join(raw) + '\n')
                before = path.read_bytes()
                song = G.read_marked_songs(str(path))[0]
                self.assertEqual(G.resolve_marked_references(song)['found'], found)
                self.assertEqual(song.blocks[0].source_line, 2)
                self.assertEqual(song.blocks[1].source_line, 5)
                self.assertEqual(path.read_bytes(), before)
            # A literal label inside a stanza is not a new section.
            raw.insert(2, OTHER[2])
            edits, drops = G._printed_chorus_labels(raw, 'eng_celtic_robert_burns.txt')
            self.assertEqual((edits, drops), ({}, set()))

    def test_production_grid_later_chorus(self):
        song = G.Song(sections=[G.Section('c1', 8, G.Meter(4, 4), function='chorus'),
                                G.Section('c2', 8, G.Meter(4, 4), function='chorus')]).layout()
        song.lines = [G.Line(self.stub[0], bar=1, duration=Fraction(4)),
                      G.Line(self.chorus[0], bar=9, duration=Fraction(4)),
                      G.Line(self.chorus[1], bar=11, duration=Fraction(4))]
        findings, refusals, returns = G.return_findings(song, 'chorus')
        self.assertNotIn('RETURN_SLOT_DRIFT', [f.code for f in findings])
        self.assertIn('RETURN_SLOTS_UNRESOLVED', [r.code for r in refusals])
        self.assertEqual(returns[0][2].kind, 'VERBATIM')
        self.assertEqual(returns[0][2].invariant_lines, (1, 2))


if __name__ == '__main__':
    unittest.main()
