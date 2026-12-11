#!/usr/bin/env python3
"""THE SEAM — a knowledge set must survive the layer that CONSUMES it.

    python3 quality/test_readings_seam.py            # ~10s
    python3 quality/test_readings_seam.py --quick    # skip the corpus counts
    python3 quality/test_readings_seam.py --eng      # + §8b, the eng_* song corpus
                                                     #   (~1.5 min; nightly runs it)

WHAT WAS BROKEN, AND WHY IT WAS THE WORST SHAPE OF BROKEN

Defect P11 was closed in two halves by two different cells. `quality/
relations.py` closed the COMPARISON half: a channel may hold a `frozenset` of
readings and `Agree`/`Differ` answer True where every reading agrees, False
where none can, and **None where some do and some do not**. `quality/phonology/
__init__.py` closed the PRODUCTION half: `Syllable` may hold a `Readings` on
any channel and `Phonology.parses()` is the hook that declares more than one.

Between them sat nine functions that READ a channel off a unit, and four of
them spent the uncertainty on the way past:

    _rd_onset(u)       tuple(u.syl.onset)
    _rd_coda(u)        tuple(u.syl.coda)
    _rd_consonants(u)  tuple(u.syl.onset) + tuple(u.syl.coda)
    _rd_phones(u)      tuple(onset) + (nucleus,) + tuple(coda)

`tuple()` over a set of readings does not fail. It produces ONE cluster whose
members are the readings — `Readings({('S',), ('Z',)})`, the coda of `close`,
arrives as `(('S',), ('Z',))` — and `_set_agree` then compares that for
equality and answers a definite **False**. A representation built to say "we
cannot tell" was converted into a wrong certainty by its own consumer, three
lines below `_rd_nucleus`, which returns its channel raw and is the only
reason the `wind`/`find` case worked at all.

    BEFORE   Agree(coda('close'), coda('rose')).value  ->  False
    AFTER    Agree(coda('close'), coda('rose')).value  ->  None

A NOTE ON THE EXAMPLE, because the patch note that sent this cell got it
wrong and the error is instructive. That note gives

    phones(wind) = ('W', Readings({'AY','IH'}), 'N', 'D')
    Agree(that, ('F','AY','N','D')).value  ->  False        # should be None

and the comment is mistaken: `phones` carries the ONSET, W and F disagree
under every reading of `wind`, and False is the correct answer both before
and after. The defect is real and section 3 pins it on `wind`/`wined`, where
the sequences genuinely overlap without settling. A fix aimed at making the
`find` case None would have been a fix that OVER-refuses, and it is exactly
the fix a flat `return None` on any uncertain channel produces.

TWO SHAPES OF FIX, AND THE SECOND IS NOT THE OBVIOUS ONE

`onset` and `coda` are scalar channels whose value happens to be an ordered
cluster, so the set passes THROUGH exactly as the nucleus does.

`consonants` and `phones` DERIVE a sequence by concatenation and have no
pass-through: a tuple with a frozenset spliced into it is one value to
`_set_agree`. The cheap patch is to refuse — return None — and it is wrong in
a second way: `phones(wind)` against `phones(sand)` is a perfectly good False
under EVERY reading, and a flat refusal throws that decision away. So they
return the PRODUCT: the set of sequences the readings permit. The tri-state
stays whole in both directions, which is the entire point of the tri-state.

WHAT THE PRODUCT INHERITS, STATED BECAUSE IT IS A REAL LOSS (section 5)

`merge_readings` folds PER CHANNEL, so the correlation between channels is
already gone by the time a reader sees the syllable. `or` is /AO R/ and /ER/;
merged, it is nucleus {AO, ER} and coda {('R',), ()}, and the product of those
is FOUR sequences, two of which no pronunciation declares (SIX since the
2026-10-30 accent readings add AO and AH: nucleus {AO, ER, AH}, still two
undeclared). That is
`Syllable.readings()`'s own behaviour and not something a reader can undo —
the information is not on the unit. It is conservative in the safe direction:
a superset of readings can only turn a verdict into a refusal, never a refusal
into a verdict, so it costs decisions and cannot manufacture one.

THE COUNTS ARE IN SECTION 8 AND THEY ARE THREE (doctrine 79).
"""
import glob
import itertools
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import lyric_harness as lh                                       # noqa: E402
import quality.relations as R                                    # noqa: E402
from quality.phonology import (Readings, Syllable,               # noqa: E402
                               merge_readings)
from quality.phonology import eng, ltc                           # noqa: E402

FAILURES = []
LEX = lh.Lexicon()
CORPUS = os.path.join(ROOT, "corpus")

# THE WORDS AND LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no test
# types its own lines). Every word is the last word of a sung line of the
# collection (`corpus_lines.draw_words`), plain letters, and each draw names
# the property of its words that its checks read, taken from the dictionary's
# own entries for the word (`LEX.entries`, the readings `EnglishAllReadings`
# keeps), never from a reader or a judge. A word drawn on its own keeps the
# tool's floor of files (`corpus_lines.MIN_FILES`); a partner of a word drawn
# before it passes a floor of one file (`_partner`). §8b's corpus pin is not
# a drawn fixture and is untouched.
import functools
import re

from quality import corpus_lines as CL


def _entries(word):
    """-> the dictionary's readings of the word, plain letters only."""
    if not (word.isascii() and word.isalpha()):
        return []
    return [tuple(p) for p in LEX.entries.get(word.lower()) or ()]


def _vowel_at(r):
    vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
    return vs[0] if len(vs) == 1 else None


@functools.lru_cache(maxsize=None)
def _one_syllable(word):
    """-> (onset, vowel, coda) of the word's one reading of one syllable,
    stress marks dropped, or None."""
    rs = _entries(word)
    if len(rs) != 1:
        return None
    at = _vowel_at(rs[0])
    if at is None:
        return None
    r = rs[0]
    return tuple(r[:at]), r[at][:-1], tuple(r[at + 1:])


@functools.lru_cache(maxsize=None)
def _two_ways(word):
    """-> the word's two readings of one syllable when it has exactly two and
    they differ in one place, else None."""
    rs = _entries(word)
    if len(rs) != 2 or len(rs[0]) != len(rs[1]):
        return None
    if _vowel_at(rs[0]) is None or _vowel_at(rs[1]) is None:
        return None
    if sum(p != q for p, q in zip(*rs)) != 1:
        return None
    return rs


def _split(r):
    at = _vowel_at(r)
    return tuple(r[:at]), r[at][:-1], tuple(r[at + 1:])


@functools.lru_cache(maxsize=1)
def _by_rime():
    """-> {(vowel, coda): {word: onset}} over the end words of one reading
    and one syllable."""
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            s = _one_syllable(w)
            if s is not None:
                out.setdefault((s[1], s[2]), {})[w] = s[0]
    return out


def _rhymes_with(reading, onset_not):
    """-> the one-reading words alike from the vowel of `reading` on, whose
    onset is not `onset_not`."""
    _, v, c = _split(reading)
    return {w for w, o in _by_rime().get((v, c), {}).items() if o != onset_not}


def _draw(tag, test, min_files=CL.MIN_FILES):
    test = functools.lru_cache(maxsize=None)(test)
    return CL.draw_words(1, tag, where=test, min_files=min_files)[0]["word"]


def _partner(tag, test):
    """-> `_draw` for a word whose test names a word drawn before it. Its pool
    is that word's partners, which can be few at a seed, so it passes a floor
    of one file; the word it partners keeps the tool's floor."""
    return _draw(tag, test, min_files=1)


# OPEN RHYME (§1): two words of one reading and one syllable, open (no
# consonant after the vowel), on the same vowel, after different onsets.
def _open_rhymes(w):
    s = _one_syllable(w)
    if s is None or s[2] or not s[0]:
        return set()
    return {x for x, o in _by_rime().get((s[1], ()), {}).items()
            if o and o != s[0]}


OPEN_A = _draw("seam/open", lambda w: bool(_open_rhymes(w)))
OPEN_B = _partner("seam/open_2", lambda w: w in _open_rhymes(OPEN_A))


# READ TWO WAYS ON THE VOWEL (§3c, §6, §7): a word of one syllable whose two
# readings differ in their vowel only, both vowels of the dictionary's own
# set and both stressed, so either reading can be judged as a rhyme.
# RHYME_FIRST rhymes with its FIRST reading (the one `eng`'s first-reading
# policy keeps) and not its second; RHYME_SECOND rhymes with its SECOND
# reading and not its first, so a judge that tries only the first reading
# cannot find the rhyme (§3c).
_SMALL = set().union(*lh.weak_sets(LEX))
_ARPABET_VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH",
                   "IY", "OW", "OY", "UH", "UW"}


def _vowel_two_ways(w):
    """Two readings of one syllable alike but for the vowel, both vowels of
    the dictionary's own set (no accent symbol) and stressed, the word off
    the reader's small-word lists. A reading whose vowel is unstressed has
    no stressed vowel to anchor a rhyme, so a declared rhyme on it is
    refused, not judged."""
    rs = _two_ways(w)
    if rs is None or w in _SMALL:
        return False
    if any(r[_vowel_at(r)][-1] not in "12" for r in rs):
        return False
    va, vb = _split(rs[0])[1], _split(rs[1])[1]
    return va != vb and va in _ARPABET_VOWELS and vb in _ARPABET_VOWELS


def _by_reading(w):
    """-> (the words that rhyme with the first reading, those that rhyme
    with the second)."""
    rs = _two_ways(w)
    return (_rhymes_with(rs[0], _split(rs[0])[0]),
            _rhymes_with(rs[1], _split(rs[1])[0]))


def _first_only(w):
    first, second = _by_reading(w)
    return first - second


def _second_only(w):
    first, second = _by_reading(w)
    return second - first


TWO_VOWELS = _draw("seam/two_vowels", lambda w: (
    _vowel_two_ways(w) and bool(_first_only(w)) and bool(_second_only(w))))
RHYME_FIRST = _partner("seam/two_vowels_rhyme",
                       lambda w: w in _first_only(TWO_VOWELS))
RHYME_SECOND = _partner("seam/two_vowels_rhyme_second",
                        lambda w: w in _second_only(TWO_VOWELS))


# READ TWO WAYS ON THE LAST CONSONANT (§6, §7): a word whose two readings
# differ in their last sound only, a consonant, so its last syllable's coda
# is uncertain; and a word of one reading that rhymes with one of them from
# the last stressed vowel on, after another sound.
def _rime(r):
    """-> (sounds from the last stressed vowel on, stress marks dropped; the
    sound before that vowel) for one reading, or None."""
    st = [i for i, p in enumerate(r) if p[-1] in "12"]
    if not st:
        return None
    at = st[-1]
    return (tuple(p.rstrip("012") for p in r[at:]),
            r[at - 1] if at and not r[at - 1][-1].isdigit() else None)


def _coda_two_ways(w):
    rs = _entries(w)
    if len(rs) != 2 or len(rs[0]) != len(rs[1]):
        return False
    diff = [i for i, (p, q) in enumerate(zip(*rs)) if p != q]
    return (diff == [len(rs[0]) - 1] and not rs[0][-1][-1].isdigit()
            and not rs[1][-1][-1].isdigit())


@functools.lru_cache(maxsize=1)
def _by_full_rime():
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            rs = _entries(w)
            if len(rs) == 1 and _rime(rs[0]) is not None:
                out.setdefault(_rime(rs[0])[0], {})[w] = _rime(rs[0])[1]
    return out


def _coda_rhymes(w):
    out = set()
    for r in _entries(w):
        rime, before = _rime(r) or (None, None)
        out |= {x for x, b in _by_full_rime().get(rime, {}).items()
                if b != before and x != w}
    return out


TWO_CODAS = _draw("seam/two_codas", lambda w: (
    _coda_two_ways(w) and bool(_coda_rhymes(w))))
CODA_RHYME = _partner("seam/two_codas_rhyme",
                      lambda w: w in _coda_rhymes(TWO_CODAS))


# THE LINES: sung lines of the collection, plain letters and marks with no
# elision mark, every word read by the dictionary, and every reading of each
# word on the same count of syllables; each carries a drawn word at its end
# where a check reads one. A word whose readings differ in their count of
# syllables is refused by `merge_readings` and read as no syllables at all,
# so a span over its line is unreadable before any reader runs (§6).
def _one_count(w):
    """True when every dictionary reading of the word has one count of
    syllables."""
    return len({sum(p[-1].isdigit() for p in r) for r in _entries(w)}) == 1


_FRAME = CL.filter_from("4-7", plain=True, is_readable=True)
FRAMES = [CL.words_of(l) for l in CL.lines(
    12, "seam/frame", lambda l: _FRAME(l) and "'" not in l and all(
        w.isascii() and w.isalpha() and _one_count(w)
        for w in CL.words_of(l)))]


def _line(i, last=None):
    """-> frame line `i`, ending on `last` when given."""
    words = FRAMES[i] if last is None else FRAMES[i][:-1] + [last]
    return " ".join(words)


_OPEN_A, _OPEN_B = _one_syllable(OPEN_A), _one_syllable(OPEN_B)
print(f"drawn at seed {CL.seed()}: open {OPEN_A}/{OPEN_B}, read two ways "
      f"{TWO_VOWELS}/{RHYME_FIRST} and /{RHYME_SECOND}, coda read two ways "
      f"{TWO_CODAS}/{CODA_RHYME}")


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------------------
# THE READERS EXACTLY AS THEY WERE, so "before" is a measurement and not a
# memory.  A regression here is not a broken test — it means somebody changed
# the fix, and the number in section 8 no longer describes anything.
# ---------------------------------------------------------------------------

def _old_onset(u):
    return tuple(u.syl.onset)


def _old_coda(u):
    return tuple(u.syl.coda)


def _old_consonants(u):
    return tuple(u.syl.onset) + tuple(u.syl.coda)


def _old_phones(u):
    n = u.syl.nucleus
    return tuple(u.syl.onset) + ((n,) if n else ()) + tuple(u.syl.coda)


NEW_READERS = dict(R.PHONEMIC)
OLD_READERS = dict(R.PHONEMIC, onset=_old_onset, coda=_old_coda,
                   consonants=_old_consonants, phones=_old_phones)


def use(which):
    """`DEFAULT_CHANNELS` holds the PHONEMIC dict itself, so swapping its
    contents swaps what the whole producer reads.  Always restored to "new"."""
    R.PHONEMIC.clear()
    R.PHONEMIC.update(OLD_READERS if which == "old" else NEW_READERS)


# ---------------------------------------------------------------------------
# THE TWO OPT-IN PHONOLOGIES.  Subclasses, because `quality/phonology/eng.py`
# and `ltc.py` still declare ONE reading and that default is deliberate — the
# capability is REACHABLE before it is the default (doctrine 84).  These are
# the same six-line overrides `quality/test_homograph.py` uses; kept local so
# this file does not depend on another test file's fixtures.
# ---------------------------------------------------------------------------

class EnglishAllReadings(eng.English):
    """`eng` with every CMUdict pronunciation kept instead of the first."""
    language = "eng"

    def parses(self, word):
        w = lh.fold_apostrophes(word).lower()
        prons = LEX.entries.get(w)
        if not prons:
            # eng.English.syllabify explicitly, NOT self.syllabify: the
            # subclass below routes syllabify back through parses, and the
            # bound call recurses to the stack limit on the first OOV word.
            return [eng.English._syllabify_single(self, word)]
        return [[Syllable(text=word, onset=tuple(s["onset"]),
                          nucleus=s["nucleus"], coda=tuple(s["coda"]),
                          prominence=1 if s["stress"] in (1, 2) else 0,
                          moras=1)
                 for s in lh.syllabify(p)] for p in prons]


class EnglishUncertain(EnglishAllReadings):
    """...and the merged reading out of `syllabify`, so the sets reach
    `build_stream` and the producer rather than only a predicate."""

    def syllabify(self, word):
        return merge_readings(self.parses(word))[0]


class LtcAllReadings(ltc.MiddleChinese):
    """`ltc` with every 多音字 reading kept.  `readings(ch)` already returns
    them all and `syllabify` already took `rs[0]`; only the fold is new."""

    def parses(self, word):
        cols = []
        for ch in word:
            rs = self.readings(ch)
            if not rs:
                cols.append([Syllable(ch, (), "", (), None, 1)])
                continue
            cols.append([Syllable(ch, (r["initial"],), r["rhyme"], (),
                                  1 if r["tone"] == ltc.LEVEL else 0, 1)
                         for r in rs])
        return [list(c) for c in itertools.product(*cols)]


class LtcUncertain(LtcAllReadings):
    def syllabify(self, word):
        return merge_readings(self.parses(word))[0]


E_FIRST = eng.English(readings="first")
E_UNC = EnglishUncertain()
L_UNC = LtcUncertain()
A, D = R.Agree(), R.Differ()


def _unit(syl):
    """One Unit carrying `syl` — the readers take a Unit, not a Syllable."""
    return R.Unit(i=0, syl=syl, line=0, token=0, tok_syl=0, tok_len=1,
                  token_text=syl.text, line_tokens=1)


def _read(syl, channel, which="new"):
    use(which)
    try:
        return R.DEFAULT_CHANNELS.read(_unit(syl), channel)
    finally:
        use("new")


# ---------------------------------------------------------------------------
# 1. DOCTRINE 25's TRIPWIRE — FIRST, before anything the change was FOR.
#
# Two ABSENT codas carry no evidence AND they AGREE, and those are different
# predicates.  A quarter of the sonnets' mandated pairs have two empty codas,
# so a seam fix that conflated "carries no evidence" with "does not agree"
# would delete every one of them while `wind`/`find` still looked fixed.
# ---------------------------------------------------------------------------

def test_doctrine_25_tripwire():
    print("\n1. DOCTRINE 25 FIRST — an open rhyme stays ONE perfect rhyme, "
          "verdict True, and two absent codas AGREE")
    check("Agree((), ()) is (True, uninformative) — unchanged by the seam fix",
          A((), ()) == R.Read(True, False, ""), repr(A((), ())))
    check("Differ((), ()) is False — two identical absences cannot differ",
          D((), ()).value is False, repr(D((), ())))

    for phon, label in ((E_FIRST, "single reading"),
                        (E_UNC, "knowledge sets")):
        # Each line holds its drawn word alone: a frame line's other words
        # could add perfect-rhyme findings of their own to the one counted.
        st = R.build_stream([OPEN_A, OPEN_B], phon,
                            declaration={"language": "eng"})
        got = R.realise(R.REGISTRY["perfect rhyme"], st)
        check(f"the open rhyme is ONE perfect-rhyme finding, verdict True "
              f"[{label}]",
              len(got) == 1 and [i.verdict for i in got] == [True],
              f"{len(got)} finding(s), verdicts {[i.verdict for i in got]}")
        u = {x.token_text: x for x in st.units}
        reads = {c: (R.DEFAULT_CHANNELS.read(u[OPEN_A], c, st),
                     R.DEFAULT_CHANNELS.read(u[OPEN_B], c, st))
                 for c in ("onset", "coda", "consonants", "phones")}
        check(f"...and the FOUR patched readers are byte-identical on a "
              f"CERTAIN syllable [{label}]",
              reads["coda"] == ((), ())
              and reads["onset"] == (_OPEN_A[0], _OPEN_B[0])
              and reads["consonants"] == (_OPEN_A[0], _OPEN_B[0])
              and reads["phones"] == (_OPEN_A[0] + (_OPEN_A[1],),
                                      _OPEN_B[0] + (_OPEN_B[1],)),
              f"{OPEN_A}/{OPEN_B}: {reads}")
        check(f"...and Agree on the two ABSENT codas is (True, uninformative) "
              f"through the reader [{label}]",
              A(*reads["coda"]) == R.Read(True, False, ""),
              "the tripwire at the layer the fix actually touched, not only "
              "at the predicate.")


@functools.lru_cache(maxsize=1)
def _raw_cmudict():
    """-> {word: set of readings} read straight from the staged cmudict.dict
    with no loader in between, so §3b's expected cells rest on the file."""
    out = {}
    with open(os.path.join(ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for line in f:
            parts = line.split("#")[0].split()
            if len(parts) < 2 or line.startswith(";;;"):
                continue
            w = parts[0].split("(")[0].lower()
            out.setdefault(w, set()).add(tuple(parts[1:]))
    return out


def _raw_one_syllable(w):
    """-> [(onset, vowel, coda)] for each raw cmudict.dict reading of `w`,
    stress marks dropped, when every reading has one syllable; else None."""
    if not (w.isascii() and w.isalpha()):
        return None
    out = []
    for r in sorted(_raw_cmudict().get(w, ())):
        vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
        if len(vs) != 1:
            return None
        at = vs[0]
        out.append((tuple(r[:at]), r[at][:-1], tuple(r[at + 1:])))
    return out or None


def _raw_two(w, differ):
    """-> the word's two raw one-syllable readings when it has exactly two,
    alike in every part but `differ` (0 onset, 1 vowel, 2 coda), else None."""
    rs = _raw_one_syllable(w)
    if rs is None or len(rs) != 2:
        return None
    same = [k for k in range(3) if rs[0][k] == rs[1][k]]
    return rs if same == [k for k in range(3) if k != differ] else None


def _raw_one(w):
    rs = _raw_one_syllable(w)
    return rs[0] if rs is not None and len(rs) == 1 else None


@functools.lru_cache(maxsize=1)
def _raw_singles():
    """-> {sung end word: (onset, vowel, coda)} over the end words of one
    raw reading of one syllable."""
    return {w: s for ws in CL._end_words().values() for w in ws
            if (s := _raw_one(w)) is not None}


# THE HAND-BUILT SYLLABLES (§2, §3, §4) are built from drawn words' raw
# cmudict.dict phones (Boris's ruling of 10 Dec 2026: a fixture that carries
# an English word carries a drawn one). Each role names the shape it needs:
#   NUC   two readings alike but for the vowel, an onset and a coda (was wind)
#         - its first reading alone stands for the word read one way (wined)
#   NUC_RHYME  one reading, another onset, one of NUC's vowels, NUC's coda
#         (was find): no reading of either shares the onset, so `phones`
#         is a definite False
#   NUC_FAR    one reading, another onset, a vowel NUC never has, NUC's coda
#         (was sand)
#   CODA  two readings alike but for the coda (was close); CODA_RHYME one
#         reading on CODA's second coda (was rose) and CODA_RHYME_2 another
#         word on that same coda (was doze)
#   ONSET two readings alike but for the onset (was new)
#   ONE   one reading with an onset and a coda (was sit)
def _nuc_partners(w, near):
    rs = _raw_two(w, 1)
    if rs is None or not rs[0][0] or not rs[0][2]:
        return set()
    o, c, vs = rs[0][0], rs[0][2], {rs[0][1], rs[1][1]}
    return {x for x, (xo, xv, xc) in _raw_singles().items()
            if xo and xo != o and xc == c and ((xv in vs) == near)}


NUC = _draw("seam/fixture_nucleus", lambda w: (
    bool(_nuc_partners(w, True)) and bool(_nuc_partners(w, False))))
NUC_RHYME = _partner("seam/fixture_nucleus_rhyme",
                     lambda w: w in _nuc_partners(NUC, True))
NUC_FAR = _partner("seam/fixture_nucleus_far",
                   lambda w: w in _nuc_partners(NUC, False))


def _coda_partners(w):
    rs = _raw_two(w, 2)
    if rs is None:
        return set()
    return {x for x, (_, _, xc) in _raw_singles().items()
            if xc == rs[1][2] and x != w}


CODA = _draw("seam/fixture_coda", lambda w: len(_coda_partners(w)) >= 2)
CODA_RHYME = _partner("seam/fixture_coda_rhyme",
                      lambda w: w in _coda_partners(CODA))
CODA_RHYME_2 = _partner("seam/fixture_coda_rhyme_2",
                        lambda w: w in _coda_partners(CODA) and w != CODA_RHYME)
ONSET = _draw("seam/fixture_onset", lambda w: _raw_two(w, 0) is not None)
ONE = _draw("seam/fixture_one", lambda w: (
    (s := _raw_one(w)) is not None and bool(s[0]) and bool(s[2])))


def _syl(word, which=None):
    """-> the drawn word as a Syllable on its raw phones: a part its readings
    disagree on is a `Readings` set; `which` keeps one reading only."""
    rs = _raw_one_syllable(word)
    if which is not None:
        rs = [rs[which]]
    parts = []
    for k in range(3):
        vals = {r[k] for r in rs}
        parts.append(next(iter(vals)) if len(vals) == 1 else Readings(vals))
    return Syllable(word, parts[0], parts[1], parts[2])


print(f"fixtures drawn at seed {CL.seed()}: nucleus {NUC} (rhyme {NUC_RHYME}, "
      f"far {NUC_FAR}), coda {CODA} ({CODA_RHYME}/{CODA_RHYME_2}), onset "
      f"{ONSET}, one reading {ONE}")


# ---------------------------------------------------------------------------
# 2. THE FOUR READERS — before and after, on the same syllable
# ---------------------------------------------------------------------------

def test_the_four_readers():
    print("\n2. the four readers that coerced — an uncertain channel now "
          "produces an uncertain read")
    # A CODA homograph (drawn CODA), which is the case a nucleus-only fix
    # leaves broken; a NUCLEUS homograph (NUC), the live case; an ONSET
    # homograph (ONSET). Each is built from the drawn word's raw phones.
    close, wind, new = _syl(CODA), _syl(NUC), _syl(ONSET)

    for syl, chan, why in ((close, "coda", "coda set"),
                           (new, "onset", "onset set"),
                           (wind, "nucleus", "nucleus set (already worked)")):
        old, now = _read(syl, chan, "old"), _read(syl, chan, "new")
        check(f"_rd_{chan}: the {why} arrives UNCERTAIN, where it used to "
              f"arrive as one value",
              R.uncertain(now) and not R.uncertain(old) if chan != "nucleus"
              else (R.uncertain(now) and R.uncertain(old)),
              f"before {old!r}\n          after  {now!r}")

    o1, v1, c1 = _raw_one(ONE)
    one = Syllable(ONE, Readings({o1}), v1, Readings({c1}))
    check(f"a SINGLETON set is certainty and comes back as a scalar cluster, "
          f"not as a set ({ONE})",
          _read(one, "onset") == o1 and _read(one, "coda") == c1
          and _read(one, "phones") == o1 + (v1,) + c1,
          f"onset {_read(one, 'onset')!r}, coda {_read(one, 'coda')!r}, "
          f"phones {_read(one, 'phones')!r}. `merge_readings` never emits a "
          f"one-member set, but a hand-written `parses()` can, and `_seq` "
          f"extends with `v if isinstance(v, tuple) else [v]` — so a "
          f"singleton frozenset would enter a consonant skeleton as ONE "
          f"element. That is the same splice this fix removes, arriving "
          f"through the door the fix would otherwise have left open. One "
          f"schema reads `onset` at sequence scope, so the path is live.")

    # ALL NINE READERS, not the four that were reported. `_rd_moras` and
    # `_rd_prominence` pass a set through, `_rd_grapheme` reads `text` which
    # `quality/phonology.CHANNELS` deliberately excludes from merging, and
    # `_rd_token` reads the printed token — so five were already sound. This
    # is the audit rather than the assertion: nothing may come back with a
    # frozenset HIDDEN inside a value that looks certain.
    every = Syllable("x", Readings({("P",), ("B",)}), Readings({"AA", "AE"}),
                     Readings({("T",), ("D",)}), Readings({0, 1}),
                     Readings({1, 2}))

    def _hides_a_set(v):
        return isinstance(v, tuple) and any(isinstance(e, frozenset)
                                            for e in v)

    phonemic = [c for c in R.PHONEMIC if c not in ("grapheme", "token")]
    now = {c: _read(every, c) for c in R.PHONEMIC}
    was = {c: _read(every, c, "old") for c in R.PHONEMIC}
    lost = sorted(c for c in R.PHONEMIC
                  if R.uncertain(now[c]) and not R.uncertain(was[c]))
    check(f"all {len(phonemic)} phonemic readers now report the syllable as "
          f"uncertain; `grapheme` and `token` correctly do not",
          all(R.uncertain(now[c]) for c in phonemic)
          and not R.uncertain(now["grapheme"])
          and not R.uncertain(now["token"]),
          f"{ {c: type(v).__name__ for c, v in now.items()} }. `text` is "
          f"excluded from `quality.phonology.CHANNELS` on purpose — a set of "
          f"SPELLINGS is not a sound — and `token` is the printed token.")
    check("...and exactly FOUR readers used to LOSE the uncertainty: "
          "onset, coda, consonants, phones",
          lost == ["coda", "consonants", "onset", "phones"],
          f"{lost}. The brief for this fix named three; `_rd_consonants` has "
          f"the same shape as `_rd_phones`, feeds the five cynghanedd "
          f"schemas at SEQUENCE scope, and fixing three of four would have "
          f"left the Welsh consonant skeleton answering a confident False "
          f"about a homograph. `moras` and `prominence` passed their set "
          f"through and needed nothing.")
    check("...and the loss took TWO forms, which is why one predicate cannot "
          "detect it: three readers FLATTENED the set into a cluster, "
          "`phones` HID it inside one",
          not _hides_a_set(was["coda"]) and _hides_a_set(was["phones"])
          and not any(_hides_a_set(v) for v in now.values()),
          f"before: coda {was['coda']!r} — the readings became the members of "
          f"a cluster and no frozenset survives, so nothing downstream could "
          f"even notice. phones {was['phones']!r} — a frozenset survives but "
          f"inside a tuple, where `uncertain()` cannot see it and "
          f"`_set_agree` compares it unequal to everything. Both answer a "
          f"confident False; only the second leaves a trace.")

    for syl, chan in ((close, "consonants"), (close, "phones"),
                      (wind, "phones")):
        old, now = _read(syl, chan, "old"), _read(syl, chan, "new")
        check(f"_rd_{chan} on {syl.text}: the set is no longer SPLICED into "
              f"the sequence",
              R.uncertain(now) and not R.uncertain(old)
              and all(isinstance(v, tuple) and
                      all(isinstance(e, str) for e in v) for v in now),
              f"before {old!r}\n          after  {now!r}")


# ---------------------------------------------------------------------------
# 3. THE TRI-STATE IS THE POINT — all agree True, none can False, some None
# ---------------------------------------------------------------------------

def test_the_tri_state():
    print("\n3. the tri-state, on every patched channel: all readings agree "
          "-> True, none can -> False, some do and some do not -> None")
    # Built from drawn words' raw phones (see THE HAND-BUILT SYLLABLES):
    # `wined` is NUC read its first way only.
    wind, wined = _syl(NUC), _syl(NUC, 0)
    find, sand = _syl(NUC_RHYME), _syl(NUC_FAR)
    close, rose, doze = _syl(CODA), _syl(CODA_RHYME), _syl(CODA_RHYME_2)
    names = (f"seed {CL.seed()}: wind={NUC} wined={NUC}(first reading) "
             f"find={NUC_RHYME} sand={NUC_FAR} close={CODA} rose={CODA_RHYME} "
             f"doze={CODA_RHYME_2}")
    print(f"          {names}")

    check("wind/wined on `phones`: UNDECIDED, where it was a confident False",
          A(_read(wind, "phones", "old"), _read(wined, "phones", "old")).value
          is False
          and A(_read(wind, "phones"), _read(wined, "phones")).value is None,
          "one reading of `wind` IS /W AY N D/ and the other is not, so the "
          "phone sequences overlap and do not settle. Before the fix the "
          "frozenset was spliced in as a single element and the whole "
          "sequence compared unequal: a definite False about a word the "
          "declaration cannot resolve.")
    check("wind/find on `phones` is a definite FALSE both before and after, "
          "and that is CORRECT",
          A(_read(wind, "phones", "old"), _read(find, "phones", "old")).value
          is False
          and A(_read(wind, "phones"), _read(find, "phones")).value is False,
          "recorded because the patch note that motivated this cell gives "
          "`Agree(phones(wind), ('F','AY','N','D')) -> False  # should be "
          "None` as its worked example, and that example is wrong: `phones` "
          "carries the ONSET, W and F disagree under every reading, and no "
          "reading of either member agrees. The defect is real; this pair is "
          "not an instance of it, and a fix aimed at making THIS None would "
          "have been a fix that over-refuses.")
    check("wind/sand on `phones`: still a definite FALSE — the fix does not "
          "over-refuse",
          A(_read(wind, "phones"), _read(sand, "phones")).value is False,
          "no reading of either agrees, so the answer is decidable and it is "
          "given. A flat `return None` on any uncertain channel would have "
          "thrown this away and looked like a fix.")
    check("close/rose on `coda`: UNDECIDED (readings overlap, do not settle)",
          A(_read(close, "coda", "old"), _read(rose, "coda", "old")).value
          is False
          and A(_read(close, "coda"), _read(rose, "coda")).value is None,
          "before: `(('S',),('Z',))` != `('Z',)`, definite False. The whole "
          "defect in one line.")
    check("close/close on `coda`: UNDECIDED, not True — two homographs "
          "holding the SAME readings still need not sound alike",
          A(_read(close, "coda"), _read(close, "coda")).value is None,
          "`Syllable.key`'s documented trap, honoured here: this is the key "
          "of the KNOWLEDGE, not of a sound. The old reader answered a "
          "confident True by comparing two identical spliced tuples.")
    check("rose/doze on `coda`: True, and no set is involved at all",
          A(_read(rose, "coda"), _read(doze, "coda")).value is True,
          "the certain path is unchanged, which is what section 8's "
          "`untouched` column counts.")
    check("Differ inverts the same three answers rather than collapsing them",
          D(_read(wind, "phones"), _read(wined, "phones")).value is None
          and D(_read(wind, "phones"), _read(sand, "phones")).value is True,
          "None must not become True on inversion; that is how a refusal "
          "turns into a finding.")


# ---------------------------------------------------------------------------
# 4. DOCTRINE 66 — the derived set's ITERATION ORDER is fixed and stated
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 3b. THE CLASSIFIER'S HALF — rhyme_types._cmp is the same tri-state
# ---------------------------------------------------------------------------
# `classify_pair` builds every agreement cell, and so every NAME `lyric_types`
# reports, from `rhyme_types._cmp`. It was `x == y`, which made a channel
# holding several readings a definite False against one value: `read`/`seed`
# (read: R IY1 D / R EH1 D) lost every rhyme name while the same answer's
# coarse layer said RHYME. Now True only when every pairing of readings
# agrees, False only when none does, None otherwise — `Agree`'s rule above.

def _on_the_file(*words):
    """PREMISE: each drawn word reads in `_entries` exactly as the raw file
    has it, or the expected cells would rest on the loader."""
    for w in words:
        if set(_entries(w)) != _raw_cmudict().get(w, set()):
            raise AssertionError(
                f"PREMISE: {w!r} (seed {CL.seed()}) reads otherwise in the "
                f"loader than in cmudict.dict")


@functools.lru_cache(maxsize=1)
def _rich_or_distinct_pairs():
    """-> every pair of one-syllable cmudict.dict headwords whose readings
    share one onset and one coda, a vowel set on at least one side, the two
    vowel sets overlapping (§3b)."""
    groups = {}
    for w, rs in _raw_cmudict().items():
        if not (w.isascii() and w.isalpha()):
            continue
        frames, vowels = set(), set()
        for r in rs:
            vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
            if len(vs) != 1 or r[vs[0]][-1] not in "12":
                break
            frames.add((r[:vs[0]], r[vs[0] + 1:]))
            vowels.add(r[vs[0]][:-1])
        else:
            if len(frames) == 1:
                groups.setdefault(frames.pop(), {})[w] = frozenset(vowels)
    return [(a, b) for ws in groups.values()
            for a, b in itertools.combinations(sorted(ws), 2)
            if (len(ws[a]) > 1 or len(ws[b]) > 1) and ws[a] & ws[b]]


def _toe_spelled(w):
    """True when `w` is one raw reading of one syllable on OW, spelled with
    one vowel letter group (a silent final e, or e before a final s or d,
    set aside) that is o, oa or oe and not followed by w; no r, so no
    non-rhotic reading joins it."""
    s = _raw_one(w)
    if s is None or s[1] != "OW" or "r" in w:
        return False
    groups = [(m.start(), m.group()) for m in re.finditer(r"[aeiouy]+", w)]
    if (len(groups) == 2 and groups[-1][1] == "e"
            and w[groups[-1][0] + 1:] in ("", "s", "d")):
        groups = groups[:-1]
    if len(groups) != 1:
        return False
    at, g = groups[0]
    return g in ("o", "oa", "oe") and not w[at + len(g):].startswith("w")


def _toe_rhymes(w):
    if not _toe_spelled(w):
        return set()
    o, _, c = _raw_one(w)
    return {x for x, (xo, xv, xc) in _raw_singles().items()
            if xv == "OW" and xc == c and xo != o and _toe_spelled(x)}


def _closed_rhymes(w):
    """-> the one-reading words of one syllable on `w`'s vowel and coda, a
    coda of at least one consonant, after another onset."""
    s = _one_syllable(w)
    if s is None or not s[2] or not s[0]:
        return set()
    return {x for x, o in _by_rime().get((s[1], s[2]), {}).items()
            if o and o != s[0]}


def _penult_vowel_two_ways(w):
    """Two readings alike but for one vowel, of the dictionary's own set and
    stressed in both, standing second from last of two or more syllables:
    the syllable both of `skothending`'s anchors land on."""
    rs = _entries(w)
    if len(rs) != 2 or len(rs[0]) != len(rs[1]) or w in _SMALL:
        return False
    vs = [i for i, p in enumerate(rs[0]) if p[-1].isdigit()]
    diff = [i for i, (p, q) in enumerate(zip(*rs)) if p != q]
    return (len(vs) >= 2 and diff == [vs[-2]] and vs[-2] == vs[0]
            and rs[0][vs[-2]][-1] == "1" and rs[1][vs[-2]][-1] == "1"
            and rs[0][vs[-2]][:-1] in _ARPABET_VOWELS
            and rs[1][vs[-2]][:-1] in _ARPABET_VOWELS)


def test_the_classifier_seam():
    from quality import rhyme_types as RT
    two = Readings({"IY", "EH"})
    check("_cmp: a set of readings against a value it contains is UNDECIDED",
          RT._cmp(two, "IY") is None and RT._cmp("IY", two) is None)
    check("_cmp: ...against a value none of its readings is, a definite False",
          RT._cmp(two, "AA") is False)
    check("_cmp: a SINGLETON set is certainty: True against its own value",
          RT._cmp(Readings({"IY"}), "IY") is True)
    check("_cmp: two EQUAL multi-reading sets are UNDECIDED, not True "
          "(as close/close on `coda` above)",
          RT._cmp(two, Readings({"IY", "EH"})) is None)
    check("_cmp: the phonology declining is still None",
          RT._cmp(None, "IY") is None)
    phon = eng.English()
    # The pairs are drawn (§1's OPEN pair, §3c's TWO_VOWELS and RHYME_FIRST,
    # and a closed pair drawn here), and each expected cell is read off the
    # dictionary's entries for them, never off the classifier. TWO_VOWELS has
    # two readings alike but for the vowel; RHYME_FIRST has one reading, with
    # the first one's vowel and coda after another onset. So the onset is a
    # definite False, the vowel a set on one side (None), the coda True. The
    # controls are one reading a side, one vowel, one coda, onsets apart.
    closed_a = _draw("seam/closed", lambda w: bool(_closed_rhymes(w)))
    closed_b = _partner("seam/closed_2", lambda w: w in _closed_rhymes(closed_a))
    _on_the_file(TWO_VOWELS, RHYME_FIRST, OPEN_A, OPEN_B, closed_a, closed_b)
    pins = {
        (TWO_VOWELS, RHYME_FIRST): ((False, None, True),),  # vowel a set
        (OPEN_A, OPEN_B): ((False, True, True),),     # control: no set, open
        (closed_a, closed_b): ((False, True, True),),  # control: no set, closed
    }
    for (a, b), want in pins.items():
        got = RT.classify_pair(a, b, phon).agreement
        check(f"classify_pair {a}/{b}: agreement {want}", got == want,
              f"seed {CL.seed()}: got {got}")
    # THE TOE RULE'S SET ON BOTH SIDES (was don't/won't). The phonology keeps
    # GOAT spelled o, oa or oe (toe, nose, boat) apart from GOAT spelled ow or
    # ou (tow, soul): a word whose OW is spelled so gets a second reading on
    # that vowel. The rule is restated here from its stated letters, not
    # imported: two drawn words of one raw reading and one syllable, vowel OW
    # spelled o/oa/oe, rhyming after different onsets. Each then holds the
    # vowel as a set, so the vowel cell is None.
    # STRUCK 2026-12-10 (Boris's ruling): don't/won't's coda half,
    # {N T}|{N} against N T, rested on a reading the program adds by no
    # stated rule; it is dropped, not drawn.
    toe_a = _draw("seam/toe", lambda w: bool(_toe_rhymes(w)))
    toe_b = _partner("seam/toe_2", lambda w: w in _toe_rhymes(toe_a))
    got = RT.classify_pair(toe_a, toe_b, phon).agreement
    check(f"classify_pair {toe_a}/{toe_b} (toe rule both sides): the vowel "
          "cell is None",
          len(got) == 1 and got[0][1] is None,
          f"seed {CL.seed()}: got {got}")
    old = RT._cmp
    RT._cmp = lambda x, y: None if x is None or y is None else x == y
    try:
        was = RT.classify_pair(TWO_VOWELS, RHYME_FIRST, phon).agreement
    finally:
        RT._cmp = old
    check(f"...and the old `x == y` read {TWO_VOWELS}/{RHYME_FIRST}'s vowel "
          "as a definite False — the pin above fails without the fix",
          was == ((False, False, True),), f"old gave {was}")
    for a, b in ((OPEN_A, OPEN_B), (closed_a, closed_b)):
        names = RT.names_at(a, b, phon, "end")[0]
        check(f"the control {a}/{b} still names a perfect rhyme at `end`",
              any("perfect rhyme" in n for n in names), f"{names}")
    # THE JUDGES' HALF. A cell demanding a DISTINCT (or a RICH) pair read
    # `identity`, which is "rich" only when every channel is True and
    # "distinct" otherwise -- so an undecided vowel made an identical-sound
    # pair "distinct" and the judge answered a definite True or False it could
    # not know. `identity_undecided` carries that, and the judge answers None.
    from quality import structures as ST
    # EVERY SUCH PAIR, not two typed surnames (were bronstein/hornstein;
    # Boris's ruling of 2026-12-11). Every pair of cmudict.dict headwords of
    # one syllable, read straight from the file, whose readings all share
    # one onset and one coda, with the vowel a set of readings on at least
    # one side and the two vowel sets overlapping: some reading of the pair
    # is identical (rich) and some is not (distinct), so which it is cannot
    # be known. Sets that do not overlap are a definite distinct pair, and
    # are not asked here.
    pairs = _rich_or_distinct_pairs()
    undecided = [f"{a}/{b}" for a, b in pairs
                 if RT.classify_pair(a, b, phon).identity_undecided is not True]
    check(f"rich-or-distinct is UNDECIDED on every one of the {len(pairs)} "
          "pairs alike in onset and coda with overlapping vowel sets",
          len(pairs) > 0 and not undecided,
          f"{len(undecided)} not undecided: {undecided[:10]}")
    decided = [f"{a}/{b}" for a, b in pairs
               if ST.STRUCTURES["consonance"].judge(a, b, phon) is not None]
    check("...so `consonance` (a DISTINCT pair) is None on every one, where "
          "the default 'distinct' made it a definite True",
          len(pairs) > 0 and not decided,
          f"{len(decided)} decided: {decided[:10]}")
    # `skothending` anchors its first prominent syllable and its second
    # from last; a word read two ways on that one vowel, judged against
    # itself, has both anchors on a set, so neither answer can be known.
    twice = _draw("seam/anchor_two_ways", _penult_vowel_two_ways)
    _on_the_file(twice)
    check(f"{twice}/{twice} under `skothending`'s own anchors: None, not a "
          "definite True", ST.STRUCTURES["skothending"].judge(
              twice, twice, phon) is None, f"seed {CL.seed()}")
    check(f"{TWO_VOWELS}/{RHYME_FIRST} under `perfect-rhyme`: None "
          "(UNJUDGED), not the definite failure that flagged a "
          "SCHEME_VIOLATION",
          ST.STRUCTURES["perfect-rhyme"].judge(TWO_VOWELS, RHYME_FIRST, phon)
          is None)
    check(f"controls: {closed_a}/{closed_b} is still a perfect rhyme and a "
          "consonance, and not undecided",
          ST.STRUCTURES["perfect-rhyme"].judge(closed_a, closed_b, phon) is True
          and ST.STRUCTURES["consonance"].judge(closed_a, closed_b, phon) is True
          and RT.classify_pair(closed_a, closed_b, phon).identity_undecided
          is False)
    # WHY a structure judge said None decides the instruction: readings that
    # disagree are settled by declaring one (pronunciation_options); an
    # unreadable member or a refused anchor is not.
    check(f"undecided_by_readings: {TWO_VOWELS}/{RHYME_FIRST} under "
          "perfect-rhyme is the readings, not an unreadable member",
          ST.undecided_by_readings("perfect-rhyme", TWO_VOWELS, RHYME_FIRST,
                                   phon) is True)
    # The unreadable member is drawn letters, not a typed string; it must be
    # one this phonology cannot read, or the check would not be about an
    # unreadable member at all.
    unread = CL.nonword("readings_seam/unreadable")
    if phon.readable(unread):
        raise AssertionError(f"PREMISE: drawn nonword {unread!r} "
                             f"(seed {CL.seed()}) is readable")
    check(f"...{closed_a}/{closed_b} (decided) and an unreadable member are not",
          ST.undecided_by_readings("perfect-rhyme", closed_a, closed_b, phon)
          is False
          and ST.undecided_by_readings("perfect-rhyme", unread, closed_b,
                                       phon) is False,
          f"seed {CL.seed()}, unreadable member {unread!r}")


def test_declared_reading_settles_a_structure():
    """BB8's review of the SCHEME_UNREADABLE wording: the note tells the
    writer to declare a reading, so declaring one must settle the structure.
    The structure judge now receives the declared readings (member_phons), as
    the relation path always did. Driven through the real `brief` verb."""
    import json as _json
    import subprocess as _sp
    import tempfile as _tf
    print("\n3c. a declared reading settles a declared structure")
    lines = [_line(2, TWO_VOWELS), _line(3, RHYME_SECOND), _line(4), _line(5)]
    with _tf.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(lines) + "\n")
        draft = f.name

    def scheme_findings(phones):
        argv = [sys.executable, os.path.join(ROOT, "lyric_harness.py"), "brief", draft,
                "AABB", "--structures=A:perfect-rhyme"]
        if phones:
            argv.append("--pronunciations=" + _json.dumps([{
                "line": lines[0], "token": len(CL.words_of(lines[0])),
                "word": TWO_VOWELS, "phones": phones,
                "basis": "dictionary", "source": "cmudict"}]))
        out = _sp.run(argv, cwd=ROOT, capture_output=True, text=True).stdout
        tail = [l for l in out.splitlines() if l.strip().startswith("lyric result:")]
        res = _json.loads(tail[-1].split("lyric result:", 1)[1]) if tail else {}
        return {(x["code"], tuple(x.get("locations") or ()))
                for x in res.get("findings", []) if x["code"].startswith("SCHEME")}
    try:
        none = scheme_findings(None)
        # 2026-10-30, standing rule 5: was "is UNDECIDED" (SCHEME_UNREADABLE
        # at (1, 2)). The structure judge now asks again under each whole
        # reading, and the word's SECOND reading holds, so nothing stands at
        # (1, 2): the judge has to go past the first reading to find it.
        other, rhyming = (list(r) for r in _entries(TWO_VOWELS))
        check("nothing declared: a word read two ways under perfect-rhyme "
              "holds under one whole reading (its second)",
              not any(loc == (1, 2) for _, loc in none),
              f"{TWO_VOWELS}/{RHYME_SECOND}: {sorted(none)}")
        ee = scheme_findings(rhyming)
        check("the rhyming reading declared: the pair is judged, and holds",
              not any(loc == (1, 2) for _, loc in ee), f"{sorted(ee)}")
        eh = scheme_findings(other)
        check("the other reading declared: the pair is judged, and fails",
              ("SCHEME_VIOLATION", (1, 2)) in eh
              and ("SCHEME_UNREADABLE", (1, 2)) not in eh, f"{sorted(eh)}")
    finally:
        os.unlink(draft)


def test_doctrine_66():
    print("\n4. doctrine 66 — the derived sets iterate in a FIXED order, so "
          "any consumer that iterates one cannot differ between runs")
    wind = _syl(NUC)
    seqs = _read(wind, "phones")
    check("`Alternatives.__iter__` is sorted by repr, like `Readings`'",
          isinstance(seqs, R.Alternatives)
          and len({tuple(_read(wind, "phones")) for _ in range(50)}) == 1
          and list(seqs) == sorted(seqs, key=repr),
          f"{list(seqs)!r}")
    check("...and the SET is what the algebra uses, so the order changes no "
          "verdict",
          A(R.Alternatives({("A",), ("B",)}), ("B",)).value
          is A(R.Alternatives({("B",), ("A",)}), ("B",)).value,
          "the order guarantee is for consumers that ITERATE, not for "
          "`_set_agree`. Doctrine 66 asks a tie-break to be arbitrary, FIXED "
          "and stated; this is all three and it is load-bearing for nothing.")
    check("a production `Readings` needs no conversion at the seam",
          R.uncertain(_read(wind, "nucleus"))
          and isinstance(_read(wind, "nucleus"), Readings)
          and isinstance(_read(wind, "coda"), tuple),
          "`_alts` keys on `isinstance(x, frozenset)`, so the two sides of "
          "the seam share a contract and not an import.")


# ---------------------------------------------------------------------------
# 5. WHAT THE PRODUCT INHERITS, AND WHICH DIRECTION IT ERRS IN
# ---------------------------------------------------------------------------

def _respelled(seq):
    """NEAR, SQUARE and CURE before a coda R (an R after a vowel and before
    no vowel), by the lexicon's own table `lh._RESPELL_BEFORE_CODA_R`: the
    lexicon respells every reading so, and the product is built on those."""
    out = list(seq)
    for i in range(1, len(out)):
        if (out[i] == "R" and out[i - 1] in lh.VOWELS
                and (i + 1 == len(out) or out[i + 1] not in lh.VOWELS)):
            out[i - 1] = lh._RESPELL_BEFORE_CODA_R.get(out[i - 1], out[i - 1])
    return tuple(out)


@functools.lru_cache(maxsize=1)
def _vowel_and_coda_vary():
    """-> {word: [(onset, vowel, coda)] of its raw readings, respelled} for
    every cmudict.dict word all of whose readings have one syllable and
    whose readings differ in BOTH the vowel and the coda (was `or`, typed)."""
    out = {}
    for w in sorted(_raw_cmudict()):
        rs = _raw_one_syllable(w)
        if (rs is None or len({v for _, v, _ in rs}) < 2
                or len({c for _, _, c in rs}) < 2):
            continue
        parts = []
        for o, v, c in rs:
            r = _respelled(o + (v,) + c)
            parts.append((r[:len(o)], r[len(o)], r[len(o) + 1:]))
        out[w] = parts
    return out


def test_the_product_over_generates_conservatively():
    print("\n5. the derived product inherits per-channel merging, so it can "
          "hold sequences no reading declares — conservatively")
    # DERIVED 2026-12-11 (was `or` and six typed sequences): every
    # one-syllable cmudict.dict word whose readings differ in both vowel and
    # coda. merge_readings folds each channel separately, so the product
    # must hold every onset x vowel x coda of the word's own readings
    # (raw, respelled as the lexicon respells them), and at least one of
    # those crossings is no reading of the word.
    words = _vowel_and_coda_vary()
    if not words:
        raise AssertionError("PREMISE: no one-syllable cmudict.dict word "
                             "whose readings differ in both vowel and coda")
    respelled = sum(1 for w, ps in words.items()
                    if ps != _raw_one_syllable(w))
    print(f"          {len(words)} word(s) ({respelled} respelled before a "
          f"coda R): {', '.join(words)}")
    missing, settled, wrong_none, wrong_false = {}, [], {}, {}
    for w, parts in words.items():
        merged = E_UNC.syllabify(w)
        seqs = _read(merged[0], "phones") if len(merged) == 1 else ()
        got = set(seqs)
        declared = {o + (v,) + c for o, v, c in parts}
        crossed = {o + (v,) + c for o in {p[0] for p in parts}
                   for v in {p[1] for p in parts}
                   for c in {p[2] for p in parts}}
        if not crossed - declared:
            raise AssertionError(f"PREMISE: `{w}`'s readings cross to no "
                                 f"sequence they do not declare")
        if not crossed <= got:
            missing[w] = sorted(crossed - got)
        if not got > declared:
            settled.append(w)
        one = min(declared)
        if A(seqs, one).value is not None:
            wrong_none[w] = (one, A(seqs, one).value)
        far = ("Z", "Z")
        if far in got:
            raise AssertionError(f"PREMISE: {far} is in `{w}`'s product")
        if A(seqs, far).value is not False:
            wrong_false[w] = A(seqs, far).value
    check("on every such word the product holds each vowel x coda crossing "
          "of the readings, so it is strictly more than the readings "
          "declare",
          not missing and not settled,
          f"{len(words)} words; crossings missing: {missing}; product not "
          f"larger than the readings: {settled}. `Syllable.readings()` "
          f"does exactly the same product for the same reason: once "
          f"merge_readings has run, the correlation between channels is not "
          f"on the unit any more.")
    check("...and a SUPERSET of readings can only cost a verdict, never "
          "manufacture one",
          not wrong_none and not wrong_false,
          f"a declared reading against the product: {wrong_none or 'None'}"
          f" on every word; a disjoint sequence: {wrong_false or 'False'}. "
          f"Overlap without settlement is None; disjoint is still False. "
          f"The loss is decisions, and it is in the direction a refusal "
          f"is in.")


# ---------------------------------------------------------------------------
# 6. THE TWO GUARDS THAT NEVER FIRED, BECAUSE THE READER HID THE SET
# ---------------------------------------------------------------------------

def test_the_guards_now_fire():
    print("\n6. `_seq` and `_bucket_key` both already guarded on "
          "`uncertain()` — and never saw one, because the reader coerced it")
    st = R.build_stream([_line(6, TWO_VOWELS), _line(7, RHYME_FIRST)], E_UNC,
                        declaration={"language": "eng"})
    span = R.Span(idx=tuple(range(len(st.units))))
    use("old")
    old_seq = R._seq(span, st, "phones", R.DEFAULT_CHANNELS, "phonemic")
    use("new")
    new_seq = R._seq(span, st, "phones", R.DEFAULT_CHANNELS, "phonemic")
    check("_seq REFUSES a sequence containing an uncertain element, as its "
          "own comment has always said it does",
          old_seq is not None and new_seq is None,
          f"before: {old_seq!r}\n          after:  {new_seq!r} — the guard "
          f"at `if uncertain(v)` was unreachable through onset/coda/phones/"
          f"consonants, because those four handed it a tuple.")

    # `consonance` keys on the CODA, which is the case that was pruned. A
    # NUCLEUS-keyed schema was already wildcarded before the fix, because
    # `_rd_nucleus` never coerced -- so keying this check on `perfect rhyme`
    # would have passed vacuously, old value None and new value None.
    st2 = R.build_stream([_line(8, TWO_CODAS)], E_UNC,
                         declaration={"language": "eng"})
    csp = R.Span(idx=(st2.lines[0][-1],))
    use("old")
    old_key = R._bucket_key(R.REGISTRY["consonance"], csp, st2,
                            R.DEFAULT_CHANNELS)
    use("new")
    new_key = R._bucket_key(R.REGISTRY["consonance"], csp, st2,
                            R.DEFAULT_CHANNELS)
    check("_bucket_key treats an uncertain read as a WILDCARD, so a "
          "homograph is no longer bucketed onto one of its readings",
          old_key is not None and new_key is None,
          f"before: {old_key!r}\n          after:  {new_key!r}. `consonance` "
          f"buckets on the coda, and a word read two ways on it was filed under one "
          f"cluster made of BOTH its readings -- a bucket nothing else can "
          f"ever land in, so every candidate pair for it was deleted before "
          f"any predicate ran. This is why section 7 and section 8 have an "
          f"ADDED column: the fix RECOVERS pairs as well as refusing them, "
          f"and deleting the pairs P11 is about is the worse of the two "
          f"failure modes because nothing downstream can see it happen.")


# ---------------------------------------------------------------------------
# 7. END TO END, through realise() — a coordinate reachable only from a unit
#    test is the fourth inert coordinate wearing a fix
# ---------------------------------------------------------------------------

#: the ~~64~~ ~~63~~ ~~64~~ ~~63~~ 62 of ~~78~~ ~~80~~ 79 schemas whose channel map touches a patched reader
#: (63 since 2026-09-24: #375 dropped assonance's `coda DIFFER`).  Measured
#: rather than listed, so a new schema is covered the day it lands.
AFFECTED = sorted(n for n, s in R.REGISTRY.items()
                  if {cr.channel for cr in s.channels} &
                  {"onset", "coda", "consonants", "phones"})


def _instances(st, schemas=None):
    out = {}
    for n in (schemas or AFFECTED):
        r = R.realise(R.REGISTRY[n], st, keep="all")
        if isinstance(r, R.Refusal):
            continue
        for i in r:
            out[(n, i.a.idx, i.b.idx)] = i.verdict
    return out


def _instance_moves(lines, phon):
    st = R.build_stream(lines, phon, declaration={"language": phon.language})
    use("old")
    old = _instances(st)
    use("new")
    new = _instances(st)
    moved = {k: (old[k], new[k]) for k in set(old) & set(new)
             if old[k] is not new[k]}
    return old, new, moved


def test_end_to_end():
    print("\n7. end to end through realise(), over all "
          f"{len(AFFECTED)} schemas that read a patched channel")
    # MOVED 63 -> 64 when `chain rhyme (interlocking scheme)` was declared
    # for M-40, taking the registry 77 -> 78. AFFECTED is MEASURED from the
    # channel maps, so the new schema joined the end-to-end sweep by itself;
    # this number is the CENSUS beside it, and it is pinned for the same
    # reason the cheap-suite label is: a count that moves silently cannot
    # tell a schema that joined from a schema that stopped reading a patched
    # channel. The chain schema reads `coda`, so the seam covers it.
    # MOVED ~~64~~ -> 63, 2026-09-24, measured on this tree: the N-relation
    # model (#375, M-309) removed the "other channel must DIFFER" rule from
    # the assonance schema (a pair whose codas also agree is assonance AND
    # rhyme at once), and `ChannelRule("coda", DIFFER, "anchor")` was
    # assonance's ONLY read of a patched channel -- it now reads `nucleus`
    # alone and left the seam. Consonance, the skothending span, reverse
    # rhyme and multisyllabic rhyme lost their DIFFER rules too but still
    # read coda / consonants / onset through their AGREE rules, so they stay.
    # MOVED ~~63~~ -> 64, 2026-10-30 (`MISSING.md` M-323): `internal
    # consonance` reads coda and joins; `internal assonance` reads nucleus
    # alone and does not.
    # MOVED ~~64~~ -> 63, 2026-10-31 (`MISSING.md` M-311 F1, #657): `mosaic
    # rhyme` read `coda` syllable by syllable and now reads `rime_phones`, one
    # phone string from the first vowel, so it leaves the seam.
    # MOVED ~~63~~ -> 62, 2026-11-22 (owner's ruling: the declared trite
    # pairs come out, and `trite rhyme` with them): it read `coda` AGREE.
    check(f"{len(AFFECTED)} of {len(R.REGISTRY)} schemas read onset / coda / "
          f"consonants / phones", len(AFFECTED) == 62
          and "assonance" not in AFFECTED
          and "internal assonance" not in AFFECTED
          and "internal consonance" in AFFECTED,
          "the seam is not a corner of the module: it is two thirds of the "
          "declared inventory.")
    for label, lines in (
            ("a word read two ways on its vowel",
             [_line(9, TWO_VOWELS), _line(10, RHYME_FIRST)]),
            ("a word read two ways on its last consonant",
             [_line(8, TWO_CODAS), _line(11, CODA_RHYME)])):
        old, new, moved = _instance_moves(lines, E_UNC)
        vals = Counter(moved.values())
        # WIDENED 2026-08-23, AND THE INVARIANT GOT STRONGER (doctrine 17).
        # This read `all(nv is None for _, nv in moved.values())` — every
        # move lands on None, i.e. the seam only ever WITHDRAWS a verdict.
        # It went red on `('family rhyme', (3,), (7,)) None -> True`, and
        # that move is correct: `eng.English` began declaring a manner
        # partition on 2026-08-22, so a schema that refused for want of
        # `quotient:manner` now answers, and the new readers reach the span
        # that lets it. A seam that can supply an answer as well as
        # withdraw one is a wider claim than the old sentence allowed.
        #
        # THE PROPERTY WORTH HAVING WAS NEVER THE DIRECTION, IT IS
        # NON-CONTRADICTION: no True becomes False and no False becomes
        # True. Answerability may move either way — that is what a reader
        # change IS — but a verdict the old readers reached must not be
        # reversed by the new ones, because that would be two readers
        # disagreeing about one pair rather than one reader seeing further.
        # MEASURED 0 contradictions on both fixtures.
        contra = {k: v for k, v in moved.items()
                  if v[0] is not None and v[1] is not None}
        check(f"{label}: instances move, and NO verdict "
              f"is contradicted — every move is to or from None",
              moved and not contra,
              f"{lines[0]!r} / {lines[1]!r}: {len(moved)} of {len(set(old) & set(new))} shared instances "
              f"move: {dict(vals)}; contradictions {contra or 'none'}; "
              f"{len(set(new) - set(old))} instance(s) "
              f"exist only under the NEW readers (bucket_key no longer prunes "
              f"a homograph), {len(set(old) - set(new))} only under the old.")
        check("...and no instance is LOST, which a refusal must not do",
              not (set(old) - set(new)),
              "an instance that disappears is a pair the producer stopped "
              "looking at, which is a different and worse change than a "
              "verdict withdrawn.")

    hom = R.realise(R.REGISTRY["perfect rhyme"],
                    R.build_stream([TWO_VOWELS, RHYME_FIRST], E_UNC,
                                   declaration={"language": "eng"}),
                    keep="all")
    cert = R.realise(R.REGISTRY["perfect rhyme"],
                     R.build_stream([TWO_VOWELS, RHYME_FIRST], E_FIRST,
                                    declaration={"language": "eng"}),
                     keep="all")
    check("a word read two ways, against a rhyme of its first reading, is "
          "UNDECIDED under a two-reading phonology and a VERDICT "
          "under the shipped one-reading `eng` — unchanged by this fix",
          len(hom) == 1 and hom[0].verdict is None
          and len(cert) == 1 and cert[0].verdict is True,
          f"{[i.verdict for i in hom]} vs {[i.verdict for i in cert]}. The "
          f"seam fix must not disturb this: it was already right, through "
          f"`_rd_nucleus`, and it is the reference the other channels are "
          f"being made to match.")


# ---------------------------------------------------------------------------
# 8. THE COUNTS — THREE OF THEM, ON BOTH CORPORA (doctrine 79)
#
# Adjacent LINE-FINAL pairs, every one in the corpus, `Agree` on each channel
# under the old readers and the new.  A fix that moved nothing would be a
# finding too; this one moves 1,053 English reads out of 189,414 pairs and 22
# Middle Chinese ones out of 3,732, and every single move is off a confident
# verdict onto a refusal.  Nothing moves the other way, in either corpus, on
# any channel — which is the check that this is a REFUSAL and not a rewrite.
#
# RECORDED, from the same code (`--quick` skips the re-derivation):
# (THE ENGLISH TABLE WAS REPINNED 2026-09-26 by the owner's ruling. The first
# table below is the RECORD of the 143-file corpus it was measured on, kept as
# the history it is -- its "1,053 reads out of 189,414 pairs" above with it;
# the second is the corpus as it stands, re-derived by `--eng` on that date,
# and it is what §8b now pins, file and pair counts beside the moves.)
#
#   ~~corpus/song/eng_*  143 files, 189,414 adjacent line-final pairs~~
#   SUPERSEDED 2026-09-26 -- the original record:
#     channel      exposed  True->None  False->None  untouched
#     onset           3776          49          198     189167
#     coda            3843          36          874     188504
#     consonants      7340          56           91     189267
#     phones         26404         290          140     188984
#     nucleus        21248           0            0     189414  (was right)
#     prominence     19808           0            0     189414  (was right)
#
#   corpus/song/eng_*  1,297 files, 343,892 adjacent line-final pairs
#   REPINNED 2026-09-26, `python3 quality/test_readings_seam.py --eng`:
#     channel      exposed  True->None  False->None  untouched
#     onset          6708         104          387     343401
#     coda           6695          72         1536     342284
#     consonants    12917         112          169     343611
#     phones        45813         499          274     343119
#     nucleus       36521           0            0     343892  (was right)
#     prominence    33795           0            0     343892  (was right)
#   Still every move a confident verdict onto a refusal, none the other way.
#   REPINNED AGAIN 2026-10-08 for PR #497's corpus pass (47 Otterbein refrain
#   hymn files, M-25(a) and the label/apparatus pass): 1,344 files, 341,454
#   pairs (`--eng` on ceab2d61, the nightly of that day):
#     channel      exposed  True->None  False->None  untouched
#     onset          6711         106          390     340958
#     coda           6642          73         1536     339845
#     consonants    12872         115          167     341172
#     phones        45474         500          275     340679
#     nucleus       36200           0            0     341454  (was right)
#     prominence    33556           0            0     341454  (was right)
#   Still every move a confident verdict onto a refusal, none the other way.
#   SUPERSEDED 2026-10-16 by the table below.
#   REPINNED 2026-10-16, two movers named separately: (a) #559's reader
#   scheme v2 cut (382c36438) took 341,454 -> 340,910 pairs (-544: 545 lines
#   now yield no readable unit -- 509 of them whole-line `( ... )` asides, 8
#   `Bob-o'-link` -- and 1 line gains one), with the corpus unchanged; bisected
#   against its parent fce4bf0f1, which reproduces the 2026-10-08 table.
#   (b) #572's corpus pass (Lovelace, Browning, Herrick apparatus) took
#   340,910 -> 340,871 (-39), verdict-count tuples unchanged.
#   1,344 files, 340,871 pairs (`--eng` on 34dd4c1f, nightly 38871949578):
#     channel      exposed  True->None  False->None  untouched
#     onset          6719         105          390     340376
#     coda           6643          72         1536     339263
#     consonants    12881         113          168     340590
#     phones        44321         446          277     340148
#     nucleus       35024           0            0     340871  (was right)
#     prominence    32435           0            0     340871  (was right)
#   Still every move a confident verdict onto a refusal, none the other way.
#   SUPERSEDED 2026-10-16 (later the same day) by the table below.
#   REPINNED AGAIN 2026-10-16, a reader change: #577's opening-quote rule (v2
#   no longer keeps an opening quotation mark on a word) took 340,871 ->
#   340,870 pairs (-1), with the verdict-count tuples unchanged; the exposed
#   counts rise because quoted words now read. Corpus unchanged.
#   1,344 files, 340,870 pairs (`--eng` on aca29aa6e3, dispatch 38953456008):
#     channel      exposed  True->None  False->None  untouched
#     onset          6721         105          390     340375
#     coda           6643          72         1536     339262
#     consonants    12883         113          168     340589
#     phones        44327         446          277     340147
#     nucleus       35028           0            0     340870  (was right)
#     prominence    32441           0            0     340870  (was right)
#   Still every move a confident verdict onto a refusal, none the other way.
#
#   corpus/song/ltc_huajianji.txt  花間集, 3,732 adjacent line-final pairs
#     onset            517           1           14       3717
#     coda               0           0            0       3732   (ltc has none)
#     consonants       517           1           14       3717
#     phones           622           1            6       3725
#     nucleus          432           0            0       3732  (was right)
#     prominence       838           0            0       3732  (was right)
#
# AND THE SAME THING AT THE INSTANCE LEVEL, through realise(), over the
# schemas whose channel map touches onset/coda/consonants/phones -- 63 of the
# 77 declared WHEN THIS RUN WAS TAKEN, 64 of 78 since M-40 declared the
# interlocking chain schema. The figures below are that recorded run and are
# NOT re-derived here, so they are quoted with the inventory they were
# measured over rather than the inventory of the day. Keyed on
# (schema, a.idx, b.idx) per ITEM — a sonnet, a 花間集 song — so the columns
# are per-instance and not per-corpus:
#
#                              shared  True->None  False->None  untouched
#   152 sonnets              6,884,113        246         6,715  6,877,152
#   500 花間集 songs            944,518          6         1,792    942,720
#
#                                        added   removed   other moves
#   152 sonnets                         45,505         0             0
#   500 花間集 songs                      1,680         0             0
#
# `added` is instances that exist only under the NEW readers, and it is not
# noise: `_bucket_key` used to file a homograph under a bucket key built from
# ALL its readings at once — a bucket nothing else can ever land in — so every
# candidate pair for that span was deleted before a predicate ran. The fix
# RECOVERS those pairs and then refuses on them, which is the honest order.
# `removed` is 0 in both corpora and `other moves` is 0 in both: the fix
# withdraws verdicts and recovers pairs, and does neither of the two things
# that would make it a rewrite rather than a refusal.
#
# THE SCHEMAS THAT MOVE MOST, on the sonnets: amphisbaenic rhyme (1428),
# parechesis / general consonance (1322), internal rhyme (1078), cluster
# consonance / skothending span (701), multisyllabic rhyme (569). Four of the
# five are CONSONANCE relations reading `coda` or `consonants`, which is where
# English homography actually lives once the nucleus channel is already right.
# ---------------------------------------------------------------------------

CHANNELS = ("onset", "coda", "consonants", "phones", "nucleus", "prominence")


def _corpus_moves(paths, phon):
    """-> {channel: Counter[(old, new)]}, exposure, and the pair count."""
    tally = {c: Counter() for c in CHANNELS}
    exposed = Counter()
    pairs = 0
    for p in sorted(paths):
        ls = [s for s in (l.strip() for l in open(p, encoding="utf-8"))
              if s and not s.startswith("#")]
        if not ls:
            continue
        st = R.build_stream(ls, phon, declaration={"language": phon.language})
        fin = [ix[-1] for ix in st.lines if ix]
        got = {}
        for which in ("old", "new"):
            use(which)
            got[which] = {i: {c: R.DEFAULT_CHANNELS.read(st.units[i], c, st)
                              for c in CHANNELS} for i in fin}
        use("new")
        for a, b in zip(fin, fin[1:]):
            pairs += 1
            for c in CHANNELS:
                ra, rb = got["new"][a][c], got["new"][b][c]
                if R.uncertain(ra) or R.uncertain(rb):
                    exposed[c] += 1
                tally[c][(A(got["old"][a][c], got["old"][b][c]).value,
                          A(ra, rb).value)] += 1
    return tally, exposed, pairs


def _report(label, tally, exposed, pairs, expect):
    print(f"    {label}: {pairs} adjacent line-final pairs")
    print(f"    {'channel':<12}{'exposed':>8}{'T->None':>9}{'F->None':>9}"
          f"{'untouched':>11}{'  other (must be 0)'}")
    got = {}
    for c in CHANNELS:
        t = tally[c]
        tn, fn = t[(True, None)], t[(False, None)]
        same = sum(v for k, v in t.items() if k[0] == k[1])
        other = sum(v for k, v in t.items()
                    if k[0] != k[1] and k not in ((True, None), (False, None)))
        got[c] = (tn, fn)
        print(f"    {c:<12}{exposed[c]:>8}{tn:>9}{fn:>9}{same:>11}{other:>20}")
        if other:
            print(f"        OTHER MOVES: "
                  f"{ {k: v for k, v in t.items() if k[0] != k[1]} }")
    check(f"{label}: every move is a confident verdict -> a refusal, and "
          f"nothing moves the other way",
          all(sum(v for k, v in tally[c].items()
                  if k[0] != k[1]
                  and k not in ((True, None), (False, None))) == 0
              for c in CHANNELS),
          "a True->False or a None->True here would mean the fix invented an "
          "answer rather than withdrawing one.")
    check(f"{label}: the two channels that were ALREADY right do not move",
          got["nucleus"] == (0, 0) and got["prominence"] == (0, 0),
          "`_rd_nucleus` and `_rd_prominence` returned their channel raw "
          "before the fix and return it raw after; a move here would mean "
          "the patch changed something it was not supposed to touch.")
    check(f"{label}: the recorded counts reproduce", got == expect,
          f"got {got}\n          expected {expect}")


def test_corpus_counts():
    print("\n8. THE COUNTS — three of them, on both corpora (doctrine 79)")
    t, e, n = _corpus_moves([os.path.join(CORPUS, "sonnets.txt")], E_UNC)
    # REPINNED 2026-10-30, a lexicon change (M-322): the accent readings
    # give most words a second reading, so more confident channel verdicts
    # become refusals. ~~coda (2, 18), consonants (2, 1), phones (2, 1)~~;
    # onset, nucleus and prominence unchanged, and nothing moves the other way.
    # REPINNED 2026-11-21, a lexicon change (bug-hunt finding 10, smoothing:
    # fire, hour, desire... gain a one-syllable AY1 R / AW1 R reading):
    # ~~coda (16, 78), phones (7, 1)~~ -> coda (16, 80), phones (8, 1). Two
    # more coda verdicts and one more phones verdict become refusals, because
    # those words now hold readings that disagree; nothing moves the other
    # way (the direction check above still holds).
    # REPINNED 2026-11-24, the hyphen lift (fd1d20d75a: a hyphenated word whose
    # parts are dictionary words reads as its parts): ~~coda (16, 80)~~ ->
    # coda (16, 78). Sonnet 32 L3 ends "once more re-survey"; `re-survey` read
    # nothing, so the line's last readable word was `more`. It now reads from
    # its parts and the line ends on `survey`, so the two refusals L2-3
    # cover/more and L3-4 more/lover go. The pair count is unchanged and
    # nothing moves the other way.
    _report("ENGLISH corpus/sonnets.txt", t, e, n,
            {"onset": (0, 5), "coda": (16, 78), "consonants": (3, 4),
             "phones": (8, 1), "nucleus": (0, 0), "prominence": (0, 0)})
    t, e, n = _corpus_moves(
        [os.path.join(CORPUS, "song", "ltc_huajianji.txt")], L_UNC)
    _report("MIDDLE CHINESE 花間集", t, e, n,
            {"onset": (1, 14), "coda": (0, 0), "consonants": (1, 14),
             "phones": (1, 6), "nucleus": (0, 0), "prominence": (0, 0)})
    print("      corpus/song/eng_* (%d files, %s pairs) is §8b, not run here: "
          "it is a ~1.5 min pass and the sonnets above exercise the same code "
          "on the same phonology. The nightly job runs it."
          % (ENG_CORPUS_FILES, f"{ENG_CORPUS_PAIRS:,}"))
    print("      re-run it with: python3 quality/test_readings_seam.py --eng")


#: §8b's PIN, REPINNED 2026-09-26 by the owner's ruling to the corpus as it
#: stands, re-derived by this section (`--eng`). ~~143 files, 189,414 pairs:
#: onset (49, 198), coda (36, 874), consonants (56, 91), phones (290, 140)~~
#: is the original record, kept in §8's table. It had stopped reproducing
#: when the corpus grew to 1,297 files, and no runner passed `--eng`, so the
#: pin sat red and unasked; the nightly job runs it now. THE FILE AND PAIR
#: COUNTS ARE PINNED BESIDE THE MOVES (doctrine 58): every move count is a
#: coordinate of the corpus it was taken over, so a changed corpus now fails
#: as a CORPUS change, named as one, rather than as a mystery in the channels.
#: REPINNED AGAIN 2026-10-08, a corpus change and named as one: PR #497
#: (04d53f113) added 47 Otterbein files and its M-25(a)/label passes edited
#: existing ones. ~~1297 files, 343892 pairs: onset (104, 387), coda (72,
#: 1536), consonants (112, 169), phones (499, 274)~~. Every move is still a
#: confident verdict onto a refusal (§8b's own two invariants hold).
#: REPINNED 2026-10-16, a reader change and a corpus change, named apart (§8's
#: table): #559's reader scheme v2 cut (382c36438) stopped the relation
#: stream reading whole-line parenthetical asides, -544 pairs; #572's corpus
#: pass, -39 more. ~~1344 files, 341454 pairs: onset (106, 390), coda (73,
#: 1536), consonants (115, 167), phones (500, 275)~~. That the aside drop is
#: the v2 cut's intended behaviour is INFERRED from its commit message, not
#: established; the bisect establishes only that it is the cause. #559 merged
#: without `--eng` being run, so this sat red from the 2026-10-15 nightly.
#: REPINNED AGAIN 2026-10-16, a reader change (§8's table): #577's
#: opening-quote rule, ~~340871 pairs~~, -1; the moves are unchanged.
ENG_CORPUS_FILES = 1344
ENG_CORPUS_PAIRS = 340870
#: REPINNED 2026-10-30, a lexicon change, corpus unchanged (M-322): the
#: accent readings give most words a second reading, so more confident
#: channel verdicts become refusals. ~~coda (72, 1536), consonants (113,
#: 168), phones (446, 277)~~; onset, nucleus and prominence unchanged, and
#: nothing moves the other way.
ENG_CORPUS_MOVES = {"onset": (105, 390), "coda": (5353, 12231),
                    "consonants": (294, 545), "phones": (2032, 383),
                    "nucleus": (0, 0), "prominence": (0, 0)}


def test_eng_song_corpus():
    print("\n8b. the eng_* song corpus (%d files), re-derived" % ENG_CORPUS_FILES)
    paths = glob.glob(os.path.join(CORPUS, "song", "eng_*.txt"))
    t, e, n = _corpus_moves(paths, E_UNC)
    check("ENGLISH corpus/song/eng_*: the corpus is the one the pin was taken "
          "over -- %d files, %s pairs" % (ENG_CORPUS_FILES, f"{ENG_CORPUS_PAIRS:,}"),
          len(paths) == ENG_CORPUS_FILES and n == ENG_CORPUS_PAIRS,
          f"measured {len(paths)} files, {n:,} pairs: a different corpus, so "
          f"every count below is a different measurement -- repin with the "
          f"date, not the moves alone")
    _report("ENGLISH corpus/song/eng_*", t, e, n, ENG_CORPUS_MOVES)


# ---------------------------------------------------------------------------
# 9. THE ORACLE DID NOT MOVE, and it cannot: the explicit first-reading policy is retained
# ---------------------------------------------------------------------------

def test_the_default_is_untouched():
    print("\n9. the explicit legacy first-reading policy preserves singleton channels")
    st = R.build_stream([_line(10), _line(11)],
                        E_FIRST, declaration={"language": "eng"})
    same = True
    for u in st.units:
        for c in CHANNELS + ("consonants",):
            use("old")
            a = R.DEFAULT_CHANNELS.read(u, c, st)
            use("new")
            if R.DEFAULT_CHANNELS.read(u, c, st) != a:
                same = False
    check("every channel of every unit reads identically old vs new under the "
          "shipped `eng`", same,
          "the fix is inert wherever no channel holds a set, which is every "
          "shipped phonology today.")
    # The detail used to quote the sonnet battery's counts, read from
    # `quality/battery_pin.py`; both were deleted 2026-12-08 by the owner's
    # ruling that no check reads one work's text.
    check("...and `Alternatives` is only ever constructed from an uncertain "
          "channel",
          not any(isinstance(R.DEFAULT_CHANNELS.read(u, c, st),
                             frozenset)
                  for u in st.units for c in CHANNELS + ("consonants",)),
          "a certain syllable never acquires a set on the way through.")


if __name__ == "__main__":
    quick = "--quick" in sys.argv
    for fn in (test_doctrine_25_tripwire,
               test_the_four_readers,
               test_the_tri_state,
               test_the_classifier_seam,
               test_declared_reading_settles_a_structure,
               test_doctrine_66,
               test_the_product_over_generates_conservatively,
               test_the_guards_now_fire,
               test_end_to_end,
               test_the_default_is_untouched):
        fn()
    if not quick:
        test_corpus_counts()
    if "--eng" in sys.argv:
        test_eng_song_corpus()
    use("new")
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all readings-seam regressions pass")
