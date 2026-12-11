"""M-40: cross-stanza rhyme links and mandatory stanza grounding."""
import dataclasses
import functools
import os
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

HERE_DIR = os.path.dirname(os.path.abspath(__file__))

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
def _common_words(top=20000):
    """The most frequent words of the frequency list the repo ships
    (`data/opensubtitles_en_50k.tsv`): a word a reader meets, not a rare one
    whose readings a reader may not share."""
    path = os.path.join(HERE_DIR, "..", "data", "opensubtitles_en_50k.tsv")
    out = set()
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            word, _count, rank = line.rstrip("\n").split("\t")
            if rank.isdigit() and int(rank) < top and word != "word":
                out.add(word.lower())
    return frozenset(out)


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
    # Words of three letters or more: a one-letter word is not a line-end word
    # a scheme can be built on, and the engine does not read one as a rhyme.
    common = _common_words()
    disputed = CL.stress_disputed()
    long_word = lambda w: (w.isalpha() and len(w) >= 3  # noqa: E731
                           and w in common and w not in disputed
                           and _one_reading(w))
    rhymes = CL.draw_word_pairs(3000, "chain-scheme/rhyme", relation="rhyme",
                                where=long_word)
    groups = _same_key_words(rhymes, 3)
    keys = sorted(groups)
    if len(keys) < 3:
        raise AssertionError("PREMISE: chain-scheme: fewer than three rhyme "
                             "keys with three drawn words each")
    rng.shuffle(keys)

    def pick(key, n):
        # A rhyme is a perfect rhyme only when its words differ in their
        # spelled ending and in their first consonant (the engine refuses a
        # same-spelled ending and an identical rhyme), so the scheme's words
        # must differ in both. A key with no such set of n words is passed
        # over, never relaxed.
        words = groups[key]
        for _ in range(200):
            got = rng.sample(words, n)
            if (len({CL.spelled_end(x) for x in got}) == n
                    and len({CL.onset(x) for x in got}) == n):
                return got
        return None

    chosen = []
    for n in (2, 3, 3):
        for key in keys:
            if key in [c[0] for c in chosen]:
                continue
            got = pick(key, n)
            if got is not None:
                chosen.append((key, got))
                break
        else:
            raise AssertionError(f"PREMISE: chain-scheme: no rhyme key has "
                                 f"{n} drawn words that differ in spelling and "
                                 f"onset")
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


class NormalizedCellTests(unittest.TestCase):
    def test_apparatus_repair_boundaries_and_first_song(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "eng_british_lord_byron.txt"
            path.write_text("--- TITLE: First\n[VERSE 1]\ncat[a]\n"
                            "[Footnote a: an editorial note\n"
                            "continued here]\n\n[VERSE 2]\nhat\n"
                            "--- TITLE: Second\nmoon\n")
            lines, groups, source, refused = N._read_normalized_one_song_grounded(
                str(path), 40, "eng")
            self.assertEqual(lines, ["cat", "hat"])
            self.assertEqual(groups, [0, 1])
            self.assertTrue(source)
            self.assertFalse(refused)

    def test_unframed_text_stays_unframed_and_unknown_mark_refuses(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "draft.txt"
            path.write_text("cat\nhat\n")
            lines, groups, source, refused = N._read_normalized_one_song_grounded(str(path), 40, "eng")
            self.assertEqual(source, "none")
            path.write_text("[NOT_A_SECTION]\ncat\n\nhat\n")
            lines, groups, source, refused = N._read_normalized_one_song_grounded(str(path), 40, "eng")
            self.assertEqual(source, "none")
            self.assertTrue(refused)


if __name__ == "__main__":
    unittest.main()
