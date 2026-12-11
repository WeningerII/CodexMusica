"""M-40: cross-stanza rhyme links and mandatory stanza grounding."""
import dataclasses
import functools
import unittest
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality import relations as R
from quality import relations_null as N
from quality import corpus_lines as CL
from quality.phonology import get
from lyric_harness import Lexicon
import lyric_harness as LH
from quality import grid as G

NAME = "chain rhyme (interlocking scheme)"


def _same_key_words(pairs, size):
    """-> {end key: sorted words} for the keys that at least `size` words of
    the drawn pairs share (the rhyme key is the dictionary's, `end_key`)."""
    groups = {}
    for a, b in pairs:
        for w in (a, b):
            k = CL.end_key(w, "rhyme")
            if k is not None:
                groups.setdefault(k, set()).add(w)
    return {k: sorted(ws) for k, ws in groups.items() if len(ws) >= size}


@functools.lru_cache(maxsize=None)
def _lexicon():
    return Lexicon()


@functools.lru_cache(maxsize=None)
def _one_reading(word):
    """PREMISE: a drawn word has exactly one reading in the reader. A word
    with two readings (`get`: EH or IH; `bone`: OW or OE) is one the reader
    answers "undecided" on by design, so the scheme is not built on it."""
    return len(_lexicon().pronunciation_variants(word)) == 1


@functools.lru_cache(maxsize=None)
def _scheme():
    """The words of the interlocking scheme, DRAWN by seed from the collection.

    A rhymes with A, B with B, C with C; D rhymes with nothing near it. The
    expected links below are a function of that shape, not of the words. The
    PREMISES (named) fail the test when a draw does not meet them: four
    distinct rhyme keys, and every word one reading in the reader."""
    import random
    rng = random.Random(f"{CL.seed()}/chain-scheme")
    # Words of three letters or more, alphabetic, not stress-disputed, and
    # one reading each: premises on the drawn inputs, never on an answer.
    disputed = CL.stress_disputed()
    long_word = lambda w: (w.isalpha() and len(w) >= 3  # noqa: E731
                           and w not in disputed and _one_reading(w))
    rhymes = CL.draw_word_pairs(3000, "chain-scheme/rhyme", relation="rhyme",
                                where=long_word)
    groups = _same_key_words(rhymes, 3)
    keys = sorted(groups)
    if len(keys) < 3:
        raise AssertionError("PREMISE: chain-scheme: fewer than three rhyme "
                             "keys with three drawn words each")
    rng.shuffle(keys)

    chosen = []
    for n in (2, 3, 3):
        key = next((k for k in keys if k not in [c[0] for c in chosen]
                    and len(groups[k]) >= n), None)
        if key is None:
            raise AssertionError(f"PREMISE: chain-scheme: no further rhyme "
                                 f"key has {n} drawn words")
        chosen.append((key, rng.sample(groups[key], n)))
    (ka, (a0, a1)), (kb, (b0, b1, b2)), (kc, (c0, c1, c2)) = chosen
    unrelated = CL.draw_word_pairs(400, "chain-scheme/none", relation="none",
                                   where=long_word)
    d = next((w for pr in unrelated for w in pr
              if CL.end_key(w, "rhyme") not in (ka, kb, kc)
              and CL.end_key(w, "rhyme") is not None), None)
    if d is None:
        raise AssertionError("PREMISE: chain-scheme: no drawn word rhymes with "
                             "none of the three groups")
    words = dict(a0=a0, a1=a1, b0=b0, b1=b1, b2=b2, c0=c0, c1=c1, c2=c2, d=d)
    for name, w in words.items():
        if not _one_reading(w):
            raise AssertionError(f"PREMISE: chain-scheme: drawn word {name} "
                                 f"does not have exactly one reading")
    return words


class InterlockingChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.phon = get("eng")
        cls.schema = R.REGISTRY[NAME]

    def stream(self, lines, **kw):
        return R.build_stream(lines, self.phon, **kw)

    def pairs(self, lines, **kw):
        st = self.stream(lines, **kw)
        result = R.realise(self.schema, st)
        self.assertNotIsInstance(result, R.Refusal)
        return {(st.units[x.a.head()].line, st.units[x.b.head()].line)
                for x in result if x.verdict is True}

    def test_aba_bcb_cdc_links(self):
        w = _scheme()
        # ABA / BCB / CDC: the B words link across stanzas 1-2, the C words
        # across stanzas 2-3; A and D link nothing across a stanza break.
        lines = [w["a0"], w["b0"], w["a1"], "",
                 w["b1"], w["c0"], w["b2"], "",
                 w["c1"], w["d"], w["c2"]]
        self.assertEqual(self.pairs(lines), {(1, 4), (1, 6), (5, 8), (5, 10)})

    def test_same_skipped_and_nonrhyming_stanzas(self):
        w = _scheme()
        self.assertEqual(self.pairs([w["a0"], w["a1"]], stanzas=[0, 0]), set())
        self.assertEqual(self.pairs([w["a0"], w["a1"]], stanzas=[0, 2]), set())
        self.assertEqual(self.pairs([w["a0"], w["d"]], stanzas=[0, 1]), set())
        self.assertEqual(self.pairs([w["a0"], w["a0"]], stanzas=[0, 1]), set())

    def test_only_line_ends_and_forward_order(self):
        w = _scheme()
        # A0 sits mid-line in stanza 1 and A1 ends stanza 2's line: the same
        # sound, but only a line END is linked, so no pair.
        self.assertEqual(self.pairs([f"{w['a0']} {w['d']}", w["a1"]],
                                    stanzas=[0, 1]), set())
        self.assertEqual(self.pairs([w["a0"], w["a1"]], stanzas=[1, 0]), set())

    def test_missing_ground_refuses_even_without_explicit_requires(self):
        schema = dataclasses.replace(self.schema, requires=())
        self.assertIn("stanza", schema.capabilities())
        w = _scheme()
        for kw in ({}, {"stanzas": [0, 0], "stanza_source": "none"}):
            st = self.stream([w["a0"], w["a1"]], **kw)
            self.assertIsInstance(R.realise(schema, st), R.Refusal)
        # The placement itself refuses too, including when negated.
        st = self.stream([w["a0"], w["a1"]], stanzas=[0, 1])
        inst = next(x for x in R.realise(schema, st) if x.verdict is True)
        st.frames.stanza_source = "none"
        for polarity in (True, False):
            self.assertIsNone(R.Placement("adjacent_stanzas", polarity=polarity)
                              .holds(inst.a, inst.b, st))

    def test_senses_and_null_coordinate(self):
        self.assertIn("chain rhyme (rap)", R.REGISTRY)
        self.assertIn("linked rhyme", R.REGISTRY)
        self.assertEqual(N._PLACEMENT_READS["adjacent_stanzas"], "stanza")
        self.assertTrue(self.schema.traditions)


def _cell_words(tag, n):
    """-> n different line-end words DRAWN by seed from the collection,
    alphabetic, so no word carries the reader's own bracket, footnote or
    title syntax. The checks below are about which ROWS the reader keeps and
    how it groups them; the words are content only. PREMISE named when the
    draw gives fewer than n."""
    got = [d["word"] for d in CL.draw_words(n, f"chain-cells/{tag}",
                                           where=lambda w: w.isalpha())]
    if len(set(got)) != n or not all(w.isalpha() for w in got):
        raise AssertionError(f"PREMISE: chain-cells/{tag}: no {n} different "
                             f"alphabetic drawn words (got {got})")
    return got


def _wrapped_note_file():
    """-> a collection file name READ from the program and drawn by seed: one
    in BOTH `BRACKET_ANCHOR_FILES` and `WRAPPED_APPARATUS_FOLLOW`. The reader
    keys its footnote handling on the file name, and only a file in both sets
    has its bracketed `[Footnote ...]` note, wrapped onto a following line,
    dropped as apparatus. PREMISE named when no file is in both."""
    import random
    both = sorted(LH.BRACKET_ANCHOR_FILES & LH.WRAPPED_APPARATUS_FOLLOW)
    if not both:
        raise AssertionError("PREMISE: chain-cells/file: no file name is in "
                             "both BRACKET_ANCHOR_FILES and "
                             "WRAPPED_APPARATUS_FOLLOW")
    return random.Random(f"{CL.seed()}/chain-cells/file").choice(both)


def _unknown_mark():
    """-> a GENERATED section mark (a letter string no dictionary reads,
    upper-cased). PREMISE: it is no section name the grid declares
    (`grid.MARK_OPENS_GROUP`), as written or as `grid.ingest_mark` reads it."""
    mark = CL.nonword("chain-cells/mark", length=7).upper()
    base = G.ingest_mark(mark, "eng")[0]
    if mark in G.MARK_OPENS_GROUP or base in G.MARK_OPENS_GROUP:
        raise AssertionError(f"PREMISE: chain-cells/mark: generated mark "
                             f"{mark!r} is a section name the grid declares")
    return mark


class NormalizedCellTests(unittest.TestCase):
    def test_apparatus_repair_boundaries_and_first_song(self):
        # Three lyric words (two in the first song, one in the second), the
        # footnote's body and the two titles are all DRAWN: the claim is that
        # the footnote body is dropped, the [VERSE] marks ground the stanzas,
        # and the second title ends the first song, whatever the words.
        w1, w2, w3 = _cell_words("lyric", 3)
        n1, n2, n3, n4, t1, t2 = _cell_words("apparatus", 6)
        with tempfile.TemporaryDirectory() as directory:
            # The file name is one whose wrapped notes the reader drops
            # (it is in both BRACKET_ANCHOR_FILES and
            # WRAPPED_APPARATUS_FOLLOW), so the footnote body is apparatus.
            path = Path(directory) / _wrapped_note_file()
            path.write_text(f"--- TITLE: {t1}\n[VERSE 1]\n{w1}[a]\n"
                            f"[Footnote a: {n1} {n2}\n"
                            f"{n3} {n4}]\n\n[VERSE 2]\n{w2}\n"
                            f"--- TITLE: {t2}\n{w3}\n")
            lines, groups, source, refused = N._read_normalized_one_song_grounded(
                str(path), 40, "eng")
            self.assertEqual(lines, [w1, w2])
            self.assertEqual(groups, [0, 1])
            self.assertTrue(source)
            self.assertFalse(refused)

    def test_unframed_text_stays_unframed_and_unknown_mark_refuses(self):
        w1, w2 = _cell_words("unframed", 2)
        # The unknown mark is GENERATED, and premised not to be a section
        # name the grid declares.
        mark = _unknown_mark()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "draft.txt"
            path.write_text(f"{w1}\n{w2}\n")
            lines, groups, source, refused = N._read_normalized_one_song_grounded(str(path), 40, "eng")
            self.assertEqual(source, "none")
            path.write_text(f"[{mark}]\n{w1}\n\n{w2}\n")
            lines, groups, source, refused = N._read_normalized_one_song_grounded(str(path), 40, "eng")
            self.assertEqual(source, "none")
            self.assertTrue(refused)


if __name__ == "__main__":
    unittest.main()
