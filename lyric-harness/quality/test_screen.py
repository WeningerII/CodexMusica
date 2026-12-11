#!/usr/bin/env python3
"""Regressions for the `screen` verb (lyric_harness.screen_pairs).

WHY THIS FILE EXISTS, dated. On 2026-08-18 the owner asked what "my
private workflow" meant and the honest answer was this check: before
either zero-flag song was drafted, every candidate rhyme pair was run
through the grader via an operator's scratch script — two dummy lines,
a minimal mandate, read the codes — and that script lived in one
session's memory, below prose, reachable by nobody else. A step that
decides which words even get tried had no entrance. `screen` is the
entrance, and THE ONE CLAIM THAT MATTERS here is NO DRIFT: screen's
answer for a pair must be the SAME grader saying the SAME thing it says
about that pair inside a real draft — a screen that could disagree with
the grade it predicts would be worse than the scratch script.

Sections:
  1  the controls — the pairs that taught us the bans answer the same
     through the front door
  2  honesty about non-rhymes, and the doctrine-28 split (banned is an
     ANSWER; refusal is the grader's own)
  3  NO DRIFT — screen's verdict equals the full-draft grade's, pair for
     pair, and screen_pairs visibly goes THROUGH Reviser.inspect
  4  the carrier lines are scaffolding — readable, never the finding
  5  the CLI verb — dispatch, refusals, exit codes

Run: python3 quality/test_screen.py
"""

import functools
import inspect as _inspect
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

import lyric_harness as LH  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality import frequency as _FREQ  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def rows_for(*words):
    return LH.screen_pairs(list(words))


# THE WORDS ARE DRAWN (the owner's ruling of 1 Dec 2026: no test types its
# own lines). Sections 1 to 6 draw every word they screen from the last words
# of the collection's sung lines, by a property of the words' own dictionary
# readings or spelling that each draw names. No draw asks the screen, the
# grade or a ban for its answer. Two read the table the frequency ban reads
# (`_partners`, through `_unseen` and `_modal_partner`): the ban's evidence,
# never its verdict. A seed where the screen and the words' own reading
# disagree fails its check and prints the words. A word drawn on its own
# keeps the tool's floor of files (`corpus_lines.MIN_FILES`); a partner of a
# word drawn before it may pass a lower one (`_partner`). Sections 7 to 12 draw
# theirs the same way, below the first half's draws. Sections 4, 6 and 8
# typed theirs until 10 Dec 2026, and section 10 one pair until 11 Dec.
_LEX = LH.Lexicon()
_VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY",
           "OW", "OY", "UH", "UW"}


@functools.lru_cache(maxsize=None)
def _readings(word):
    """-> the readings the rhyme judge tries for the word at a line's end."""
    return [tuple(r) for r in _LEX.pronunciation_variants(word) or ()]


def _one(word):
    """-> the word's one reading, or None when it has none or several (a
    word read two ways can be refused when the readings disagree, and these
    checks need the screen to answer)."""
    rs = _readings(word)
    return rs[0] if len(rs) == 1 else None


@functools.lru_cache(maxsize=None)
def _rime(word):
    """-> (the sounds from the last stressed vowel to the end, stress marks
    dropped; the sound just before that vowel, None at the word's start or
    after a vowel; that vowel's stress mark; True when it is the word's last
    vowel; True when the word's primary stress comes before it), read off
    the word's one reading. None for a word with no reading, several, or no
    stressed vowel."""
    r = _one(word)
    if r is None:
        return None
    vowels = [i for i, p in enumerate(r) if p[-1].isdigit()]
    stressed = [i for i in vowels if r[i][-1] in "12"]
    if not stressed:
        return None
    at = stressed[-1]
    before = r[at - 1] if at and not r[at - 1][-1].isdigit() else None
    return (tuple(p.rstrip("012") for p in r[at:]), before, r[at][-1],
            at == vowels[-1], any(r[i][-1] == "1" for i in vowels if i < at))


def _rhyme(a, b):
    """True when two different words sound the same from their last stressed
    vowel on and differ in the sound before it. Read off the readings, not
    `corpus_lines.end_key`, which cuts at the last PRIMARY stress: the
    same-spelled pair below turns on a secondary one."""
    ra, rb = _rime(a), _rime(b)
    return (a != b and ra is not None and rb is not None and ra[0] == rb[0]
            and ra[1] != rb[1])


def _final(word):
    """True when the word's last stressed vowel is its last vowel."""
    r = _rime(word)
    return r is not None and r[3]


@functools.lru_cache(maxsize=None)
def _ending_letters(word):
    """-> the word's spelling from its last stressed vowel on, or None when
    its letters do not say where that is. The vowel must be the word's last
    (`_final`). Its spelling is then the last group of vowel letters to the
    end (`corpus_lines.spelled_end`), but only when the word's groups of
    vowel letters, a final silent e looked past, pair off one to one with its
    vowel sounds (not in a word that ends on a silent -ed, -es or -ue), and
    the group does not begin on a y or u that sounds as a consonant (a Y or
    W just before the vowel)."""
    r = _rime(word)
    if r is None or not r[3]:
        return None
    w = word.lower()
    if len(w) > 1 and w[-1] == "e" and w[-2] not in "aeiouy":
        w = w[:-1]
    groups = re.findall(r"[aeiouy]+", w)
    ending = CL.spelled_end(word)
    if len(groups) != sum(p[-1].isdigit() for p in _one(word)):
        return None
    if r[1] in ("Y", "W") and ending[:1] in ("y", "u"):
        return None
    return ending


def _late(word):
    """True when the word's last stressed vowel is a SECONDARY stress after
    its primary, is its last vowel, and is closed by consonants that do not
    begin on R (bug hunt finding 17's shape)."""
    r = _rime(word)
    return (r is not None and r[2] == "2" and r[3] and r[4]
            and r[0][-1] not in _VOWELS and r[0][1] != "R")


def _partners(word):
    """-> the words the song corpus has seen answer `word` in a rhyme."""
    return _FREQ.LAYER.conditional("eng-song", word, scoring=_FREQ.UNSEEN)


def _unseen(a, b):
    """True when the song corpus has never seen either word answer the
    other, so no frequency ban can speak on the pair."""
    return not _partners(a).get(b) and not _partners(b).get(a)


@functools.lru_cache(maxsize=None)
def _last(line):
    """-> the line's last word when it is all plain letters, more than one,
    with a vowel letter among them (not a letter's name), else None."""
    ws = CL.words_of(line)
    w = ws[-1] if ws else ""
    return (w if w.isascii() and w.isalpha() and len(w) > 1
            and any(c in "aeiouy" for c in w) else None)


def _ending(test):
    """-> a `corpus_lines.draw` filter keeping the lines whose last word
    passes `test`, asking `test` once per word."""
    test = functools.lru_cache(maxsize=None)(test)
    return lambda line: _last(line) is not None and test(_last(line))


def _drawn(tag, test, min_files=CL.MIN_FILES):
    """-> the last word of a line drawn among those whose last word passes
    `test`. Drawn from lines, not from `corpus_lines.draw_words`, whose pool
    keeps only words with an `end_key` and so none whose last stress is a
    secondary one."""
    return CL.draw(1, tag, _ending(test), min_files=min_files)[0]["last_word"]


def _partner(tag, test):
    """-> `_drawn` for a word whose test names a word drawn before it. Its
    pool is that word's partners, which can be few at a seed, so it passes
    a floor of one file; the word it partners keeps the tool's floor."""
    return _drawn(tag, test, min_files=1)


@functools.lru_cache(maxsize=1)
def _by_rime():
    """-> {sounds from the last stressed vowel: [word, ...]} over the words
    the collection's sung lines end on."""
    out = {}
    for kept in CL.pool().values():
        for line in kept:
            w = _last(line)
            if w is not None and _rime(w) is not None:
                out.setdefault(_rime(w)[0], set()).add(w)
    return {k: sorted(v) for k, v in out.items()}


@functools.lru_cache(maxsize=None)
def _rhymes_of(word):
    r = _rime(word)
    return () if r is None else tuple(
        x for x in _by_rime().get(r[0], ()) if _rhyme(word, x))


def _clean(a, b):
    """True when two words rhyme (`_rhyme`), spell their endings otherwise
    (`_ending_letters`), and the song corpus has never seen one answer the
    other: a rhyme no writing ban can speak on."""
    ea, eb = _ending_letters(a), _ending_letters(b)
    return (_rhyme(a, b) and ea is not None and eb is not None and ea != eb
            and _unseen(a, b))


@functools.lru_cache(maxsize=None)
def _same_spelled(w):
    e = _ending_letters(w)
    return () if e is None else tuple(
        x for x in _rhymes_of(w) if _ending_letters(x) == e)


@functools.lru_cache(maxsize=None)
def _clean_partners(w):
    return tuple(x for x in _rhymes_of(w) if _clean(w, x))


@functools.lru_cache(maxsize=None)
def _coda(word):
    """-> (vowel, consonants after it) of a one-syllable word with one
    reading, stress marks dropped, or None."""
    r = _one(word)
    if r is None or sum(p[-1].isdigit() for p in r) != 1:
        return None
    at = next(i for i, p in enumerate(r) if p[-1].isdigit())
    return (r[at].rstrip("012"),) + tuple(r[at + 1:])


@functools.lru_cache(maxsize=1)
def _by_coda():
    """-> {consonants after the vowel: {vowel: [word, ...]}} over the
    one-syllable words the collection's sung lines end on."""
    out = {}
    for kept in CL.pool().values():
        for line in kept:
            w = _last(line)
            c = None if w is None else _coda(w)
            if c is not None and len(c) > 1:
                out.setdefault(c[1:], {}).setdefault(c[0], set()).add(w)
    return out


def _consonant_words(coda, vowel):
    """True when two one-syllable words end on `coda` after two vowels unlike
    each other and unlike `vowel`."""
    return len(set(_by_coda().get(coda, {})) - {vowel}) >= 2


# A PLAIN SAME-SPELLED RHYME: two one-syllable words, one reading each, that
# rhyme with another sound before the vowel and share their spelled ending,
# each word one whose letters say where that ending starts (`_ending_letters`).
S1, S2 = CL.draw_word_pairs(1, "screen/same_spelled", "rhyme", where=lambda w: (
    w.isascii() and w.isalpha() and len(w) > 1
    and _ending_letters(w) is not None),
    like_spelling=True)[0]

# THE SAME-SPELLED PAIR OF BUG HUNT FINDING 17. W1's last stressed vowel is a
# secondary stress after its primary (`_late`); W2 sounds the same from that
# vowel on, with another sound before it, and spells the same from it. The
# clean control is W1 against W3: the same rhyme, spelled otherwise, never
# seen as a pair in the song corpus. W1 also ends on consonants two other
# words end on after other vowels (the consonance pair below).
W1 = _drawn("screen/late", lambda w: (
    _late(w) and _ending_letters(w) is not None and _consonant_words(_rime(w)[0][1:], _rime(w)[0][0])
    and bool(_same_spelled(w)) and bool(_clean_partners(w))))
W2 = _partner("screen/late_same", lambda w: w in _same_spelled(W1))
W3 = _partner("screen/late_clean", lambda w: w in _clean_partners(W1))


@functools.lru_cache(maxsize=None)
def _modal_partner(word):
    """-> the one word the song corpus has seen answer `word` most often,
    when no other word ties it and the two rhyme (`_rhyme`) on endings
    spelled otherwise, so only the frequency ban can speak; else None."""
    counts = sorted(_partners(word).items(), key=lambda kv: -kv[1])
    if not counts or (len(counts) > 1 and counts[0][1] == counts[1][1]):
        return None
    p = counts[0][0]
    ew, ep = _ending_letters(word), _ending_letters(p)
    return (p if _rhyme(word, p) and ew is not None and ep is not None
            and ew != ep else None)


# THE FREQUENT PAIR: M2 is the word the song corpus has seen answer M1 most
# often, a rhyme spelled otherwise.
M1 = _drawn("screen/frequent", lambda w: _modal_partner(w) is not None)
M2 = _modal_partner(M1)


@functools.lru_cache(maxsize=None)
def _triple_with(w):
    """-> the clean partners of `w` (`_clean`) that another clean partner of
    `w` is clean with, so the three are pairwise clean."""
    ps = _clean_partners(w)
    return tuple(x for x in ps if any(y != x and _clean(x, y) for y in ps))


# THE CLEAN TRIPLE: three words, one reading each, pairwise clean.
T1 = _drawn("screen/triple", lambda w: bool(_triple_with(w)))
T2 = _partner("screen/triple_2", lambda w: w in _triple_with(T1))
T3 = _partner("screen/triple_3", lambda w: (
    w in _clean_partners(T1) and _clean(w, T2)))


@functools.lru_cache(maxsize=None)
def _sounds(word):
    """-> (vowels at the end and the stress, consonants) over every reading
    the lexicon gives the word."""
    vowels, consonants = set(), set()
    for r in _LEX.entries.get(word) or []:
        vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
        if not vs:
            continue
        stressed = [i for i in vs if r[i][-1] in "12"] or vs
        vowels |= {r[vs[-1]][:-1], r[stressed[-1]][:-1]}
        consonants |= {p for p in r if not p[-1].isdigit()}
    return vowels, consonants


def _apart(a, b):
    """True when two end words share nothing a sound relation reads: each
    is stressed and ends on a consonant in every reading, both have one
    syllable count, the same, and they share no consonant, no vowel at
    their end or their stress, and not their spelled ending."""
    rs = [_LEX.entries.get(w) or [] for w in (a, b)]
    if a == b or not all(rs):
        return False
    counts = {sum(p[-1].isdigit() for p in r) for r in rs[0] + rs[1]}
    stressed = all(any(p[-1] in "12" for p in r) for r in rs[0] + rs[1])
    closed = all(not r[-1][-1].isdigit() for r in rs[0] + rs[1])
    (va, ca), (vb, cb) = _sounds(a), _sounds(b)
    return (len(counts) == 1 and stressed and closed and not va & vb
            and not ca & cb and CL.spelled_end(a) != CL.spelled_end(b))


@functools.lru_cache(maxsize=1)
def _closed_monosyllables():
    """-> the one-syllable words with one reading, closed by a consonant,
    that the collection's sung lines end on."""
    return tuple(sorted(w for by in _by_coda().values()
                        for ws in by.values() for w in ws))


# TWO PAIRS THAT SHARE NOTHING (`_apart`), one-syllable words. The first has
# one reading (`_coda`) and is drawn among those that have such a partner;
# the second is drawn on `_apart` alone, which reads every reading it has.
def _apart_pair(tag):
    a = _drawn(tag, lambda w: _coda(w) is not None and len(_coda(w)) > 1
               and any(_apart(w, x) for x in _closed_monosyllables()))
    return a, _partner(tag + "_2", lambda w: _apart(w, a))


A1, A2 = _apart_pair("screen/apart")
A3, A4 = _apart_pair("screen/apart_more")

# TWO WORDS FOR THE IDENTITY PAIRS, one reading each with a stressed vowel,
# and a drawn non-word no dictionary reads.
R1 = _drawn("screen/repeat", lambda w: _rime(w) is not None)
R2 = _drawn("screen/repeat_2", lambda w: w != R1 and _rime(w) is not None)
NW = CL.nonword("screen/unread")

# THE CONSONANCE PAIR: two one-syllable words, one reading each, ending on
# W1's consonants after two vowels unlike each other and unlike W1's, so
# each stands in consonance with the other and with W1 and W2.
_W1_CODA, _W1_VOWEL = _rime(W1)[0][1:], _rime(W1)[0][0]
C1 = _partner("screen/consonance", lambda w: (
    _coda(w) is not None and _coda(w)[1:] == _W1_CODA
    and _coda(w)[0] != _W1_VOWEL))
C2 = _partner("screen/consonance_2", lambda w: (
    _coda(w) is not None and _coda(w)[1:] == _W1_CODA
    and _coda(w)[0] not in (_W1_VOWEL, _coda(C1)[0])))

# SECTIONS 7 TO 12.


@functools.lru_cache(maxsize=1)
def _files():
    """-> {word: how many files of the collection have a sung line ending on
    it}."""
    out = {}
    for kept in CL.pool().values():
        for w in {_last(line) for line in kept} - {None}:
            out[w] = out.get(w, 0) + 1
    return out


@functools.lru_cache(maxsize=1)
def _by_reading():
    """-> {a dictionary reading: the end words whose one reading it is}."""
    out = {}
    for w in _files():
        r = _one(w)
        if r is not None:
            out.setdefault(r, set()).add(w)
    return out


@functools.lru_cache(maxsize=None)
def _homophones(word):
    """-> the other end words read exactly as `word`'s one reading, stress
    marks and all, each the last word of sung lines in two files or more."""
    r = _one(word)
    return () if r is None else tuple(sorted(
        x for x in _by_reading().get(r, ()) if x != word and _files()[x] >= 2))


def _syllables(word):
    """-> the number of vowels in the word's one reading."""
    return sum(p[-1].isdigit() for p in _one(word))


def _homophone_word(w):
    """True when the word has one reading, ends sung lines in two files or
    more, and another end word is read exactly as it is."""
    return _one(w) is not None and _files()[w] >= 2 and bool(_homophones(w))


# A HOMOPHONE PAIR OF TWO OR MORE SYLLABLES, and a rhyme of it with another
# sound before the rhyming vowel (sections 7 and 8). The two words read alike
# stand in rime riche; the third rhymes with them and does not.
H1 = _drawn("screen/homophone", lambda w: (
    _homophone_word(w) and _syllables(w) >= 2 and bool(_rhymes_of(w))))
H2 = _partner("screen/homophone_2", lambda w: w in _homophones(H1))
H3 = _partner("screen/homophone_rhyme", lambda w: w in _rhymes_of(H1))


@functools.lru_cache(maxsize=None)
def _spelled_otherwise(w):
    """-> the rhymes of `w` (`_rhyme`) whose ending is spelled otherwise
    (`_ending_letters`)."""
    e = _ending_letters(w)
    return () if e is None else tuple(
        x for x in _rhymes_of(w) if _ending_letters(x) not in (None, e))


# A PERFECT RHYME TRIPLE (sections 7 and 8). P2 spells its ending as P1 does,
# so that pair carries the same-spelled-ending ban; P3 spells it otherwise.
P1 = _drawn("screen/perfect", lambda w: (
    bool(_same_spelled(w)) and bool(_spelled_otherwise(w))))
P2 = _partner("screen/perfect_same", lambda w: w in _same_spelled(P1))
P3 = _partner("screen/perfect_other", lambda w: w in _spelled_otherwise(P1))


def _read_both_ways(w):
    """True when the dictionary reads the word once with no stressed vowel
    and once with one."""
    rs = _readings(w)
    return (any(not any(p[-1] in "12" for p in r) for r in rs)
            and any(any(p[-1] in "12" for p in r) for r in rs))


# AN ASSONANCE PAIR (section 8): two one-syllable words, one reading each,
# closed, on one stressed vowel with different consonants after it.
def _assonant_with(w, x):
    cw, cx = _coda(w), _coda(x)
    return (w != x and cw is not None and cx is not None and len(cw) > 1
            and len(cx) > 1 and cw[0] == cx[0] and cw[1:] != cx[1:])


V1 = _drawn("screen/assonance", lambda w: any(
    _assonant_with(w, x) for x in _closed_monosyllables()))
V2 = _partner("screen/assonance_2", lambda w: _assonant_with(V1, w))


# TWO NEAR VOWELS (section 10): two closed one-syllable words on two
# different vowels that the declared vowel table holds near
# (`LH.vowel_sim` at or over the scalar nucleus cut, `theta_nucleus`), a
# pair the shipped nucleus licence does not license, with different
# consonants after them. Drawn in section 10, which also reads the scorer's
# total for each drawn pair.
_SCALAR = LH.Declaration(nucleus_agreement="scalar")
_LICENSED = {tuple(sorted(p)) for p in (
    LH.Declaration().nucleus_licence
    + LH.Declaration().nucleus_licence_before_r)}


def _near_vowels(w, x):
    cw, cx = _coda(w), _coda(x)
    return (w != x and cw is not None and cx is not None and len(cw) > 1
            and len(cx) > 1 and cw[0] != cx[0] and cw[1:] != cx[1:]
            and LH.vowel_sim(cw[0], cx[0]) >= _SCALAR.theta_nucleus
            and tuple(sorted((cw[0], cx[0]))) not in _LICENSED)


# SMALL WORDS (section 9), as the reader's own lists name them
# (`weak_sets`). SW is one that another end word (SH) is read exactly as;
# SI is another the dictionary reads both unstressed and stressed; CW is a
# word of two syllables or more off the lists.
_SMALL = set().union(*LH.weak_sets(_LEX))
SW = _drawn("screen/small_homophone", lambda w: (
    w in _SMALL and _homophone_word(w)))
SH = _partner("screen/small_homophone_2", lambda w: w in _homophones(SW))
SI = _drawn("screen/small_both_ways", lambda w: (
    w in _SMALL and w not in (SW, SH) and _read_both_ways(w)))
CW = _drawn("screen/not_small", lambda w: (
    w not in _SMALL and _one(w) is not None and _syllables(w) >= 2
    and _rime(w) is not None))


def _rime_of(reading):
    """-> (the sounds from the reading's last stressed vowel on, stress
    marks dropped; the sound before that vowel), or None with no stressed
    vowel."""
    stressed = [i for i, p in enumerate(reading) if p[-1] in "12"]
    if not stressed:
        return None
    at = stressed[-1]
    before = reading[at - 1] if at and not reading[at - 1][-1].isdigit() else None
    return tuple(p.rstrip("012") for p in reading[at:]), before


@functools.lru_cache(maxsize=None)
def _rhyming_readings(w, x):
    """-> the readings of `w` that rhyme with `x`'s one reading: the same
    sounds from the last stressed vowel on, another sound before it."""
    rx = _one(x)
    kx = None if rx is None else _rime_of(rx)
    return () if kx is None else tuple(
        r for r in _readings(w)
        if _rime_of(r) is not None and _rime_of(r)[0] == kx[0]
        and _rime_of(r)[1] != kx[1])


def _two_rimes(w):
    """True when the word has two readings that rhyme on different sounds."""
    rs = _readings(w)
    rimes = {None if _rime_of(r) is None else _rime_of(r)[0] for r in rs}
    return len(rs) == 2 and len(rimes) == 2 and None not in rimes


def _rhymes_of_reading(w):
    return [x for r in _readings(w) if _rime_of(r) is not None
            for x in _by_rime().get(_rime_of(r)[0], ()) if x != w]


# A WORD READ TWO WAYS (section 10): WR has two readings that rhyme on
# different sounds, and WF, one reading, rhymes with exactly one of them.
WR = _drawn("screen/two_readings", lambda w: _two_rimes(w) and any(
    len(_rhyming_readings(w, x)) == 1 for x in _rhymes_of_reading(w)))
WF = _partner("screen/two_readings_2", lambda w: (
    w != WR and len(_rhyming_readings(WR, w)) == 1))
_WR_READING = " ".join(_rhyming_readings(WR, WF)[0])


def _open_tail(w):
    """True when the word has one reading of two syllables, its primary
    stress first, and ends on its unstressed second vowel."""
    r = _one(w)
    return (r is not None and _syllables(w) == 2 and r[-1][-1] == "0"
            and any(p[-1] == "1" for p in r))


def _shares_no_sound(a, b):
    """True when the two words' one readings share no vowel and no
    consonant."""
    ra, rb = _one(a), _one(b)
    va = {p.rstrip("012") for p in ra if p[-1].isdigit()}
    vb = {p.rstrip("012") for p in rb if p[-1].isdigit()}
    ca = {p for p in ra if not p[-1].isdigit()}
    cb = {p for p in rb if not p[-1].isdigit()}
    return not va & vb and not ca & cb


# A NON-RHYME WITH AN OPEN UNSTRESSED END (section 10): OT ends on its
# unstressed second vowel; OA is one closed syllable sharing no sound with it.
OT = _drawn("screen/open_tail", _open_tail)
OA = _partner("screen/open_tail_apart", lambda w: (
    _coda(w) is not None and len(_coda(w)) > 1 and _shares_no_sound(OT, w)))


@functools.lru_cache(maxsize=None)
def _after_stress(word):
    """-> (the stressed vowel, the sounds after it) of a word of two
    syllables with one reading, its primary stress on the first and its
    second vowel unstressed; else None."""
    r = _one(word)
    if r is None or _syllables(word) != 2:
        return None
    vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
    if r[vs[0]][-1] != "1" or r[vs[1]][-1] != "0":
        return None
    return r[vs[0]].rstrip("012"), tuple(r[vs[0] + 1:])


@functools.lru_cache(maxsize=1)
def _by_after_stress():
    out = {}
    for w in _files():
        a = _after_stress(w)
        if a is not None:
            out.setdefault(a[1], {}).setdefault(a[0], set()).add(w)
    return out


def _partial(w):
    """True when the word is two syllables stressed on the first, and
    another end word sounds the same after a different stressed vowel. The
    sounds after it do not begin on R, where the engine licenses two near
    vowels as one."""
    a = _after_stress(w)
    return (a is not None and a[1][0] != "R"
            and len(set(_by_after_stress()[a[1]]) - {a[0]}) >= 1)


# A PARTIAL RHYME ON AN UNSTRESSED LAST SYLLABLE (section 11): F1 and F2
# sound the same after their first, stressed vowels, which differ.
F1 = _drawn("screen/partial", _partial)
F2 = _partner("screen/partial_2", lambda w: (
    _after_stress(w) is not None and _after_stress(w)[1] == _after_stress(F1)[1]
    and _after_stress(w)[0] != _after_stress(F1)[0]))


def _r_initial(w):
    """True when the word's one reading starts on R and it ends sung lines
    in two files or more."""
    return _one(w) is not None and _one(w)[0] == "R" and _files()[w] >= 2


def _spelled_apart(a, b):
    ea, eb = _ending_letters(a), _ending_letters(b)
    return ea is not None and eb is not None and ea != eb


def _spelled_alike(a, b):
    ea = _ending_letters(a)
    return ea is not None and ea == _ending_letters(b)


# R-INITIAL HOMOPHONES (section 12). Q1 and Q2 are read alike and spell
# their endings otherwise; Q3 and Q4 are read alike and spell them alike,
# and the song corpus has never seen one answer the other; Q5 rhymes with
# Q1 on another first sound.
Q1 = _drawn("screen/rich_r", lambda w: _r_initial(w) and any(
    _spelled_apart(w, x) for x in _homophones(w)))
Q2 = _partner("screen/rich_r_2", lambda w: (
    w in _homophones(Q1) and _spelled_apart(Q1, w)))
Q3 = _drawn("screen/rich_r_alike", lambda w: (
    _r_initial(w) and w not in (Q1, Q2) and any(
        x not in (Q1, Q2) and _spelled_alike(w, x) and _unseen(w, x)
        for x in _homophones(w))))
Q4 = _partner("screen/rich_r_alike_2", lambda w: (
    w in _homophones(Q3) and w not in (Q1, Q2) and _spelled_alike(Q3, w)
    and _unseen(Q3, w)))
Q5 = _partner("screen/rich_r_control", lambda w: w in _rhymes_of(Q1))

#: a line's words before its last, for the draft of section 3
_PLAIN = CL.filter_from("6-9", plain=True, is_readable=True)


def test_the_controls():
    print("\n1. the pairs that taught us the bans answer the same through "
          "the front door")
    # Screening is authoring, not corpus reading: both writing-policy
    # bans are enforced while the pair's rhyme relation stays readable.
    r = rows_for(S1, S2)[0]
    check("a rhyme on one spelled ending is banned as HOMEOTELEUTON, "
          "answered rather than refused",
          r["codes"] == ["HOMEOTELEUTON"] and not r["refused"], r)
    r = rows_for(M1, M2)[0]
    check("a word and the rhyme the song corpus answers it with most often "
          "are banned as MODAL_RHYME, answered rather than refused",
          r["codes"] == ["MODAL_RHYME"] and not r["refused"], r)
    # REPINNED 2026-11-22 (bug hunt finding 17): a pair of this shape was
    # ~~unbanned~~. Both words rhyme from the first word's last stressed
    # vowel, a secondary stress after its primary, and both spell the ending
    # from there alike, so the pair is one spelled ending. It read as clean
    # because the first word's spelling was cut at its PRIMARY stress while
    # the rhyme was heard from the last stressed vowel.
    # DRAWN SINCE 4 DEC 2026, replacing the review note of 27 Nov, which kept
    # the clean control typed because a drawn word would be a clean control
    # only after the ban's own functions had passed it. These words are drawn
    # by their dictionary reading and their spelling (`_rime`,
    # `corpus_lines.spelled_end`), and the control by the frequency ban's
    # table (`_unseen`) as well, never by the ban's functions or its answer,
    # so the two checks below hold the screen to the words' own reading: a
    # seed where the two disagree fails here and prints the pair. The control
    # is the same first word against a rhyme spelled otherwise.
    r = rows_for(W1, W2)[0]
    check("a rhyme from a secondary stress after the primary stands in RHYME "
          "and is banned as HOMEOTELEUTON when both words spell the ending "
          "from that vowel alike (bug hunt finding 17)",
          r["codes"] == ["HOMEOTELEUTON"] and r["why"] is None
          and not r["refused"]
          and {"RHYME", "ASSONANCE", "CONSONANCE"} <= set(r["coarse_relations"])
          and "perfect rhyme" in r["schema_relations"], r)
    r = rows_for(W1, W3)[0]
    check("the same word against a rhyme spelled otherwise is unbanned and "
          "stands in RHYME (with ASSONANCE and CONSONANCE beside it — a "
          "perfect rhyme is all three)",
          r["codes"] == [] and r["why"] is None and not r["refused"]
          and {"RHYME", "ASSONANCE", "CONSONANCE"} <= set(r["coarse_relations"])
          and "perfect rhyme" in r["schema_relations"], r)
    rows = rows_for(T1, T2, T3)
    check("a triple screens as its three pairs, in declared order, all "
          "clean",
          [(x["a"], x["b"]) for x in rows] == [(T1, T2), (T1, T3), (T2, T3)]
          and all(x["codes"] == [] and x["why"] is None and not x["refused"]
                  and "RHYME" in x["coarse_relations"] for x in rows),
          [(x["a"], x["b"], x["codes"], x["why"], x["refused"],
            x["coarse_relations"]) for x in rows])


def test_honesty_and_the_split():
    print("\n2. non-rhymes are answered honestly, and banned is not "
          "refused (doctrine 28)")
    # 2026-09-08: a definite-negative fixture cannot establish absence
    # across the whole default vocabulary. Keep that unknown as a negative
    # control, then explicitly ask the narrower rhyme-only question whose
    # determinate rejection this check needs. The pair shares no sound
    # (`_apart`).
    r = rows_for(A1, A2)[0]
    # N-RELATION MODEL (2026-09-22): the pair is ANSWERED — it stands in no
    # coarse relation and no decided schema — and the schemas that could not
    # decide at the pair are NAMED as undecided, with the grader's own
    # unresolved sentence beside them. Never a definite "does not rhyme".
    # 2026-10-01, CLAUDE.md standing rule 5: the grade's schemas that the
    # scaffold's several readings left open are asked under each whole
    # reading and none holds, so the grade no longer refuses the pair; the
    # schemas that need evidence a pair cannot carry stay NAMED undecided.
    # superseded: "default relation remains unresolved" in the reason.
    check("the broad default names the undecided schemas, claims no "
          "relation it could not decide, and no longer carries an "
          "unresolved-default refusal",
          not r["refused"] and r["relations"] == [] and r["undecided"]
          and "unresolved" not in (r["reason"] or "")
          and not r["codes"], r)
    r = LH.screen_pairs([A1, A2],
                        decl=LH.Declaration(admit=("RHYME", "RIME_RICHE")))[0]
    check("the explicitly narrowed rhyme-only declaration reports a "
          "determinate non-rhyme with the grader's own why",
          not r["refused"] and r["codes"] == [] and r["why"] is not None
          and not set(r["coarse_relations"]) & {"RHYME", "RIME_RICHE"},
          f"{r['relations']} {r['score']}: {r['why']}")
    r = rows_for(R1, R1)[0]
    check("an identical word stands in REPEAT beside the sound relations "
          "it also stands in — identity is recorded, never a single label",
          "REPEAT" in r["relations"] and "RHYME" in r["relations"],
          r["relations"])
    r = rows_for(R2, R2)[0]
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660): ~~the
    # identity machinery answers it with the grader's REPEAT why~~ —
    # identical words that satisfy a type (repetition) are not charged.
    check("...and identical words that satisfy a type are not charged: "
          "REPEAT is recorded, the grader's why is empty",
          "REPEAT" in r["relations"] and r["why"] is None, r["why"])
    r = rows_for(A1, NW)[0]
    check("an unreadable word is the grader's OWN refusal, naming the "
          "word and the reason — UNKNOWN is not absent",
          r["refused"] and NW in r["reason"]
          and "no pronunciation" in r["reason"], r["reason"][:80])
    check("...and a pair the screen answers is not a refusal — the split "
          "the summary line states",
          rows_for(S1, S2)[0]["refused"] is False)


def test_no_drift():
    print("\n3. NO DRIFT — the screen IS the grader, not a lookalike")
    # The same two pairs, embedded as mandated groups in a real draft and
    # graded the way `song` grades: the codes must agree with screen's,
    # pair for pair.
    from quality.revise import Reviser
    import quality.schemes as SC
    # REPINNED 2026-11-22 (bug hunt finding 17): the clean pair was ~~a pair
    # rhyming from a secondary stress~~, which is one spelled ending
    # (section 1). DRAWN SINCE 4 DEC 2026: four drawn lines, each ending on a
    # word of the two pairs in place of its own last word.
    heads = [" ".join(line.split()[:-1]) for line in CL.lines(
        4, "screen/draft", lambda line: _PLAIN(line) and "'" not in line)]
    draft = [f"{h} {w}" for h, w in zip(heads, (W1, W2, T1, T2))]
    found = Reviser(writing=True).inspect(draft, SC.mandate([[1, 2], [3, 4]],
                                                n_lines=4))
    codes = {f.code for fs in found["per_line"].values() for f in fs}
    s_bad = rows_for(W1, W2)[0]
    s_ok = rows_for(T1, T2)[0]
    check("the screen and writing grade agree on the ban and the clean pair",
          s_bad["codes"] == ["HOMEOTELEUTON"] and s_ok["codes"] == []
          and {c for c in codes if c in LH.SCREEN_PAIR_CODES}
          == {"HOMEOTELEUTON"}, sorted(codes))
    src = _inspect.getsource(LH.screen_pairs)
    check("screen_pairs visibly goes THROUGH Reviser.inspect — no "
          "re-implementation to drift (doctrine 91 at the code level)",
          "Reviser" in src and ".inspect(" in src)


def test_the_scaffold():
    print("\n4. the carrier lines are scaffolding — readable, and never "
          "the finding")
    # THE CONTROL NEEDS A TRIO WHOSE READINGS ARE UNAMBIGUOUS (2026-09-16,
    # `MISSING.md` E-5), so that a refusal here can only ever be the
    # carriers' fault — that is the whole claim. A word read two ways that
    # disagree is refused rather than guessed (doctrine 20), so the trio, the
    # clean triple of section 1, is drawn with one reading for each word
    # (`_one`), and no pair of it is one the song corpus has seen: a control
    # that carries a ban code is not a clean scaffold control.
    rows = rows_for(T1, T2, T3)
    check("the determinate rhyme controls screen with zero refusals — "
          "the carriers never fail to read",
          all(not r["refused"] for r in rows),
          [(r["a"], r["b"], r["refused"]) for r in rows])
    carriers = LH._SCREEN_CARRIERS
    check("the two carrier lines DIFFER — identical carriers let the "
          "mosaic scorer find the shared span and inflate a non-rhyme's "
          "score (measured 0.762 on a typed non-rhyme before the split)",
          len(carriers) == 2 and carriers[0] != carriers[1]
          and all("{w}" in c for c in carriers))
    # REBUILT 2026-12-10 on the drawn pair A1/A2. ~~stone/window's
    # reported score under 0.7~~: 0.7 was the scorer's own cut, and drawn
    # pairs sharing no sound scored either side of it. What the split is for
    # is that the scaffold adds nothing a shared carrier would add, so the
    # pair is scored again with the first carrier on both lines, and the
    # split must score it lower. (Measured untuned on 15 drawn pairs at
    # three seeds: lower every time. That the score equals the two words'
    # score with no carrier at all held on 14 of 15, so it is not asserted.)
    split = rows_for(A1, A2)[0]["score"]
    try:
        LH._SCREEN_CARRIERS = (carriers[0], carriers[0])
        shared = rows_for(A1, A2)[0]["score"]
    finally:
        LH._SCREEN_CARRIERS = carriers
    check("...and with split carriers a pair sharing no sound scores LOWER "
          "than under one carrier set on both lines: the shared scaffold is "
          "what inflated a non-rhyme's score, and the split carries none of "
          "it",
          split is not None and shared is not None and split < shared,
          f"{A1}/{A2}: {split} split, {shared} under one shared carrier")


def run(*argv):
    p = subprocess.run([sys.executable, "lyric_harness.py", *argv],
                       capture_output=True, text=True, cwd=ROOT, timeout=600)
    return p.returncode, p.stdout, p.stderr


def test_the_cli():
    print("\n5. the CLI verb — dispatch, refusals, exit codes")
    rc, out, _ = run("screen", S1, S2)
    check("`screen` on a same-spelled rhyme answers at exit 0 and names the "
          "writing ban",
          rc == 0 and "BANNED: HOMEOTELEUTON" in out, f"rc {rc}")
    # REPINNED 2026-11-22 (bug hunt finding 17): ~~a pair rhyming from a
    # secondary stress~~, a banned pair now (section 1); an unbanned pair is
    # asked instead.
    rc, out, _ = run("screen", T1, T2)
    check("an unbanned pair lists EVERY relation it stands in at exit 0, "
          "with no CLEAN verdict standing in for them",
          rc == 0 and "relation(s): " in out and "RHYME" in out
          and "perfect rhyme" in out and "CLEAN" not in out)
    rc, out, err = run("screen", R1)
    check("one word refuses at exit 2 — the question is about a PAIR",
          rc == 2, f"rc {rc}")
    rc, out, err = run("screen", S1, S2, "--nope")
    check("an unknown flag refuses at exit 2 rather than being ignored "
          "(doctrine 20)", rc == 2, f"rc {rc}")
    rc, out, err = run("screen", f"{T1} {T2}", T3)
    check("a multi-word 'word' refuses at exit 2, pointing at "
          "brief/song for phrase rhymes", rc == 2, f"rc {rc}")


def test_clean_answers_one_question():
    """6. M-113, RESOLVED BY THE N-RELATION MODEL (2026-09-22).

    CLEAN answered two questions — a clean rhyme and a clean non-rhyme — and
    a family got built on the conflation. There is no CLEAN verdict now: each
    pair is listed with EVERY relation it stands in, the registry schemas
    judged AT THE TWO END TOKENS (never on the carrier scaffold), and a pair
    standing in none says so. Both sides are asserted, so the section cannot
    pass by listing everything one way.
    """
    print("\n6. M-113 — no CLEAN verdict: every pair lists the relations it "
          "stands in, judged at the end words, not the scaffold")
    rc, out, _ = run("screen", W1, W2)
    check("a perfect rhyme lists RHYME and the schemas it stands in — the "
          "affirmative half",
          rc == 0 and "RHYME" in out and "perfect rhyme" in out
          and "CLEAN —" not in out)
    r = LH.screen_pairs([A3, A4])[0]
    check("a pair sharing no sound stands in no relation it could decide, "
          "names its undecided schemas, and invents no schema evidence",
          not r["refused"] and r["relations"] == [] and r["undecided"]
          and "unresolved" not in (r["reason"] or ""), r)
    # ~~stone/rain stands in the consonance schemas at the two end words and
    # in no coarse relation~~ DELETED 2026-12-10. Its "no coarse relation"
    # half turned on the scorer's own 0.75 CONSONANCE cut (stone/rain scored
    # 0.686; 16 of 20 drawn pairs of its kind scored over the cut), so only
    # the scorer could answer it. Its schema half and its union half
    # (relations = coarse + schema) are the drawn C1/C2 check below, which
    # now asserts the union too.
    # DRAWN SINCE 4 DEC 2026: two one-syllable words ending on the same
    # consonants after different vowels stand in both consonance schemas
    # and in neither coarse relation the vowels rule out, and the CLI line
    # lists what the library lists for the pair (it was a typed list).
    r = LH.screen_pairs([C1, C2])[0]
    rc, out, _ = run("screen", C1, C2)
    _cc = next((l for l in out.splitlines() if f"{C1} ~ {C2}" in l), "")
    check("...and the CLI prints the pair's relation list: a drawn pair "
          "ending on the same consonants after different vowels stands in "
          "both consonance schemas",
          rc == 0 and not r["refused"]
          and {"cluster consonance / skothending span", "consonance"}
          <= set(r["schema_relations"])
          and not {"RHYME", "ASSONANCE"} & set(r["coarse_relations"])
          and r["relations"] == sorted(set(r["coarse_relations"])
                                       | set(r["schema_relations"]))
          and f"relation(s): {', '.join(r['relations'])}" in _cc
          and "CLEAN" not in out, f"{r['relations']} | {_cc}")
    rc, out, _ = run("screen", A3, A4)
    check("a pair sharing no sound discloses its uncertainty through the "
          "CLI and claims no relation", rc == 0
          and "0 relation(s): none" in out
          and "default relation remains unresolved" not in out
          and "undecided at the pair" in out)
    rc, out, _ = run("screen", R2, R2)
    check("an identity pair lists REPEAT among its relations and is not "
          "charged for it (repointed 2026-10-27)", rc == 0 and "REPEAT" in out
          and "grade: REPEAT not rhyme (identical word)" not in out)
    rc, out, _ = run("screen", W1, W2, C1, C2)
    m = re.search(r"(\d+) banned, (\d+) refused, (\d+) standing in at "
                  r"least one relation, (\d+) standing in none", out)
    # THE COUNTS THE DRAWN WORDS GIVE (2026-12-10, where the typed
    # home/alone/stone tail of section 8 held the ban apart): W1/W2 is the
    # one same-spelled rhyme, so the one banned pair; the other five pairs
    # end on W1's consonants after different vowels, so each stands in
    # consonance; none refuses and none stands in nothing.
    check("the tail line counts pairs standing in a relation and pairs "
          "standing in none APART, and the kinds sum to the pairs "
          "(doctrine 79): the one same-spelled rhyme is banned and counted "
          "there alone, the five consonance pairs stand in a relation",
          m is not None
          and tuple(int(x) for x in m.groups()) == (1, 0, 5, 0),
          m.group(0) if m else out[-300:])


def test_the_screen_asks_the_grades_question():
    """7. M-58 ITEM 3 — THE SCREEN CAN ASK THE NAMED QUESTION.

    A writer screening before writing (mandatory, standing rule 3) was
    answered from the COARSE class while the grade asks the NAMED cell —
    both directions live on one draft (one homophone pair screened RHYME and
    satisfied `type:rime riche`; another, of two syllables, screened
    RIME_RICHE and, before the judge repair, violated it). `--relation=NAME`
    asks the grade's own question through the same `satisfies_relation`, and
    without it the header says out loud which question is being answered.
    """
    print("\n7. M-58 — the screen asks the question the grade will ask")
    rc, out, _ = run("screen", H1, H2, H3, "--relation=type:rime riche")
    check("the declared relation is judged per pair, and two words read "
          "alike answer SATISFIES",
          rc == 0 and "SATISFIES type:rime riche" in out
          and f"{H1} ~ {H2}" in out, f"{H1}, {H2}, {H3}: rc {rc}")
    check("...and a pair that RHYMES but is not the declared relation "
          "says VIOLATES with the consequence named — the screen and the "
          "grade cannot disagree, which is the whole ask",
          "VIOLATES type:rime riche" in out)
    check("...and the header names the question being asked",
          "NAMED" in out and "the question a mandate declaring it will "
          "ask" in out)
    rc, out, _ = run("screen", P1, P2)
    check("WITHOUT a relation the header says each pair is listed with "
          "EVERY relation it stands in, and names the schemas no pair of "
          "end words can instantiate",
          rc == 0 and "EVERY relation it stands in" in out
          and "NOT APPLICABLE" in out and "NAMED  :" not in out)
    # REPOINTED 2026-09-01 (`MISSING.md` M-189): ~~a schema-namespace
    # relation REFUSES~~ — a PAIR-BINDABLE schema is judged at the two end
    # tokens now (§8 below), so the refusal is kept only for the shapes one
    # token cannot bind. `anaphora` binds line HEADS at token loci and IS
    # bindable, so it is judged rather than refused; a searched-anchor
    # shape is the one that still refuses, by the judge's own reason.
    # CONTRACT CORRECTED 2026-10-24 (bug hunt, #607): the pair route drops
    # a schema's placement on purpose, so `anaphora` read SATISFIES at two
    # end words while a line-end mandate declaring it is graded through the
    # instances route, which enforces placement, and is charged
    # SCHEME_VIOLATION for the same words. The screen still answers PER PAIR
    # at exit 0 (M-189 stands), but a schema whose placement two line ends
    # cannot meet answers REFUSED with that reason; one they can place is
    # judged exactly as before.
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660: the screen
    # tests the positions each type uses, not last words only): ~~a schema
    # whose placement two line ends cannot meet answers REFUSED~~ — it is
    # judged at the first positions its own placement rules can meet, and
    # the answer names them, so it is never read as a line-end verdict.
    rc, out, err = run("screen", H1, H2, "--relation=schema:anaphora")
    check("a schema whose placement two line ends cannot meet is judged at "
          "the positions it uses (line heads for anaphora), named, at exit "
          "0 — never an unqualified line-end SATISFIES",
          rc == 0 and "schema:anaphora at head/head" in out
          and "SATISFIES schema:anaphora |" not in out
          and "SATISFIES schema:anaphora\n" not in out, out[-600:])
    rc, out, err = run("screen", H1, H1, "--relation=schema:anaphora")
    check("...and identical heads SATISFY it there",
          rc == 0 and "SATISFIES schema:anaphora at head/head" in out,
          out[-400:])
    rc, out, err = run("screen", P1, P2, "--relation=schema:perfect rhyme")
    check("...while a schema two line ends CAN place is still judged at the "
          "pair (positive control)",
          rc == 0 and "SATISFIES schema:perfect rhyme" in out, f"rc {rc}")
    rc, out, err = run("screen", H1, H2, "--relation=type:zzznotarelation")
    check("an unknown relation name refuses at exit 2 by name",
          rc == 2, f"rc {rc}")


def test_the_screen_judges_a_drawn_schema_and_names_a_near_relation():
    """8. M-189 — the pre-write screen can ask the DRAWN question, and an
    admitted near relation is not printed as a rhyme.

    THE TWO DEFECTS. (a) `plan` draws one schema per group (M-117) and the
    grade judges it at the two end words through `relations.pair_satisfies`
    (M-148 P2) — but the screen REFUSED every `schema:` name, so the one
    step the working order puts BEFORE writing could not ask the question
    the grade asks. `perfect rhyme` and `rime riche` are in the 22 drawn
    schemas; a perfect rhyme VIOLATES a DIFFER schema, and the writer could
    not learn that until the grade. (b) `home`/`alone` is typed ASSONANCE,
    admitted at a bare group under the widened door (M-59), and the screen
    printed it `CLEAN — RHYMES` on the same row that says it VIOLATES
    class:RHYME. EMPIRICALLY VERIFIED before pinning, on the pairs below.
    """
    print("\n8. M-189 — the screen judges a drawn schema at the two end "
          "words, and says ADMITTED where the door let a near relation in")
    rc, out, _ = run("screen", P1, P2, P3, "--relation=schema:perfect rhyme")
    check("a drawn end-rhyme schema is judged per pair at the two end "
          "words: the rhyme SATISFIES and its writing ban is reported",
          rc == 0 and "SATISFIES schema:perfect rhyme" in out
          and "BANNED: HOMEOTELEUTON" in out, f"rc {rc}")
    rc, out, _ = run("screen", H1, H2, "--relation=schema:rime riche")
    check("a rime riche pair SATISFIES the rime riche schema", rc == 0
          and "SATISFIES schema:rime riche" in out, f"{H1}, {H2}: rc {rc}")
    rc, out, _ = run("screen", P1, P3, "--relation=schema:pararhyme")
    check("a perfect rhyme VIOLATES a DIFFER schema — the answer the grade "
          "would give, learned BEFORE writing",
          rc == 0 and "VIOLATES schema:pararhyme" in out, f"rc {rc}")
    # DRAWN 2026-12-10 (was home/alone/stone). V1/V2 are one-syllable words
    # on one stressed vowel with different consonants after it: by the
    # dictionary they stand in assonance and do not rhyme. ~~"lists
    # ASSONANCE"~~ (the coarse relation) is dropped: it is admitted on the
    # scorer's own score at 0.75, and drawn pairs of this kind scored either
    # side of the cut. ~~"the tail counts one ban and two other related
    # pairs separately"~~ moved onto section 6's tail check, which now
    # asserts the exact counts its drawn words give.
    rc, out, _ = run("screen", V1, V2)
    _va = next((l for l in out.splitlines() if f"{V1} ~ {V2}" in l), "")
    check("a pair on one stressed vowel that does not rhyme lists the "
          "assonance schema and NOT RHYME — a near relation is never "
          "printed as a rhyme",
          rc == 0 and bool(re.search(r"\bassonance\b", _va))
          and not re.search(r"\bRHYME\b", _va), _va)


def test_the_screen_says_which_words_cannot_be_bound_at_a_token():
    print("\n9. M-213 — the screen says which words have NO ANCHOR as a "
          "declared token (T1..Tn), the question its end-word verdict "
          "cannot ask: a small word's homophones SATISFY rime riche at the end and "
          "one of them at L6's first word was REFUSED unjudged on seed 7009")
    lex = LH.Lexicon()
    # 2026-10-01, CLAUDE.md standing rule 5: a small word may be sung
    # stressed, so `by` and `in` anchor at every position through a whole
    # stressed dictionary reading (B AY1, IH1 N). superseded: `by` anchors
    # only as the last word, `in` at neither.
    check(f"the small word `{SW}` anchors before the line end AND at it — "
          "sung stressed, as the owner ruled a small word may be",
          LH.token_anchorability(lex, SW) == (True, True))
    check(f"the small word `{SI}` anchors at both positions through its "
          "stressed reading, though the dictionary also reads it unstressed",
          LH.token_anchorability(lex, SI) == (True, True))
    check(f"`{SH}` and `{CW}` anchor at both",
          all(LH.token_anchorability(lex, w) == (True, True)
              for w in (SH, CW)))
    # The lists of the scheme this reader uses (`weak_sets`): the two module
    # lists are scheme v1's, and v2 adds the pronoun contractions.
    check("every listed small word anchors at both positions",
          all(LH.token_anchorability(lex, w) == (True, True)
              for w in sorted(set().union(*LH.weak_sets(lex)))))
    lines = LH.anchor_disclosure_lines(lex, [SW, SH, SI, NW])
    check("the disclosure names only the word the dictionary cannot read, "
          "its position, and that a mandate binding it there is REFUSED "
          f"unjudged — and says nothing about `{SW}`, `{SH}` or `{SI}`",
          len(lines) == 1 and lines[0].startswith(f"  ANCHOR : '{NW}'")
          and "ANY position" in lines[0]
          and "REFUSED unjudged" in lines[0]
          and not any(f"'{w}'" in l for l in lines
                      for w in (SW, SH, SI)), "\n".join(lines))
    check("when every word anchors the block is ONE line saying so — "
          "silence would be indistinguishable from not having asked",
          LH.anchor_disclosure_lines(lex, [SH, CW])
          == ["  ANCHOR : every word anchors as a declared token (T1..Tn) "
              "before the line end and at it — a plan may bind any of them "
              "at any word"])
    rc, out, _ = run("screen", SW, SH, "--relation=schema:rime riche")
    check("through the CLI: the pair rows still SATISFY the schema at the "
          "end, and the ANCHOR block under the counts says every word "
          "anchors",
          rc == 0 and "SATISFIES schema:rime riche" in out
          and "ANCHOR : every word anchors" in out
          and out.index("ANCHOR : every word") > out.index("banned,"),
          out[-600:])


def test_named_judgment_survives_broad_uncertainty():
    print("\n10. the requested relation is independent of broad default uncertainty")
    from quality.revise import Reviser
    from quality import schemes as SC
    # ~~four/own~~ DRAWN 2026-12-11: two closed one-syllable words on two
    # near vowels (`_near_vowels`). Its two-sided check stands on a DECLARED
    # scalar nucleus, where the pair must clear the ASSONANCE cut on the
    # scorer's own total, so pairs are drawn in turn until one does: which
    # side of the cut a drawn pair falls on is the scorer's answer, read here
    # as a premise and printed.
    cut = _SCALAR.theta_by_relation.get("ASSONANCE", _SCALAR.theta_rhyme)
    tried = []
    for k in range(1, 31):
        n1 = _drawn(f"screen/near_vowel/{k}", lambda w: any(
            _near_vowels(w, x) for x in _closed_monosyllables()))
        n2 = _partner(f"screen/near_vowel/{k}_2",
                      lambda w, n1=n1: _near_vowels(n1, w))
        total = LH.screen_pairs([n1, n2], relation="class:ASSONANCE",
                                decl=_SCALAR)[0]["score"]
        tried.append((n1, n2, total))
        if total is not None and total >= cut:
            break
    check(f"PREMISE: a drawn pair on two near vowels, {n1}/{n2} "
          f"({' '.join(_one(n1))} / {' '.join(_one(n2))}; the table's "
          f"nearness {LH.vowel_sim(_coda(n1)[0], _coda(n2)[0])} against the "
          f"cut {_SCALAR.theta_nucleus}), clears the ASSONANCE cut {cut} on "
          "the scorer's total under the scalar nucleus",
          total is not None and total >= cut, tried)
    lines = [c.format(w=w) for c, w in zip(LH._SCREEN_CARRIERS, (n1, n2))]
    # UPDATED 2026-09-24 for the N-relation model (#375), which moved
    # `nucleus_agreement` to "licensed" deliberately. Such a pair has a
    # NEAR vowel: under the shipped licensed nucleus it no longer stands in
    # ASSONANCE (was ~~class:ASSONANCE True~~), so on the default both named
    # answers are False and the check could no longer tell "answers the
    # named question independently" from "always says no when the broad
    # default is unresolved". The two-sided contrast is therefore asserted
    # at a DECLARED scalar nucleus, where the pair still stands in
    # ASSONANCE, AND the shipped default is asserted beside it. The CLI has
    # no nucleus coordinate, so it is checked against the shipped answer.
    _scalar = LH.Declaration(nucleus_agreement="scalar")
    _shipped = LH.Declaration()
    for dname, decl, relation, expected in (
            ("scalar", _scalar, "class:ASSONANCE", True),
            ("scalar", _scalar, "class:RHYME", False),
            ("licensed", _shipped, "class:ASSONANCE", False),
            ("licensed", _shipped, "class:RHYME", False)):
        row = LH.screen_pairs([n1, n2], relation=relation,
                              decl=decl)[0]
        grade = Reviser(decl=decl).grade(
            lines, SC.mandate([[1, 2]], n_lines=2,
                              default_relation=relation))
        check(f"{n1}/{n2} keeps its undecided schemas and independently answers {relation} ({dname} nucleus)",
              not row["refused"] and "unresolved" not in (row["reason"] or "")
              and row["undecided"]
              and row["named"] is expected and row["named_reason"] is None, row)
        check(f"the requested {relation} agrees with the actual declared grade ({dname} nucleus)",
              not grade["refusals"] and len(grade["verdicts"]) == 1
              and (grade["verdicts"][0]["why"] is None) is expected,
              grade["verdicts"])
        if decl is not _shipped:
            continue
        rc, out, _ = run("screen", n1, n2, f"--relation={relation}")
        counts = ("1 satisfies, 0 violates, 0 refused" if expected else
                  "0 satisfies, 1 violates, 0 refused")
        verdict = "SATISFIES" if expected else "VIOLATES"
        check(f"CLI prints {relation}'s own verdict beside the unchanged broad default",
              rc == 0 and "default relation remains unresolved" not in out
              and f"{verdict} {relation}" in out and f"NAMED COUNTS: {counts}" in out
              and "0 banned, 0 refused, 0 standing in at least one relation, "
                  "1 standing in none" in out and "CLEAN" not in out, out)
    # 2026-10-01, CLAUDE.md standing rule 5: a word read two ways rhymes
    # where one of its readings does, and one reading holding is enough; the
    # schema route names the reading. A word the dictionary cannot read is
    # still a refusal. superseded: such a pair "keeps exact uncertainty"
    # (named None).
    row = LH.screen_pairs([WR, WF], relation="class:RHYME")[0]
    check(f"{WR}/{WF} SATISFIES class:RHYME under one of {WR}'s two readings",
          row["named"] is True and not row["named_reason"], row)
    row = LH.screen_pairs([WR, WF], relation="schema:perfect rhyme")[0]
    check(f"{WR}/{WF} SATISFIES schema:perfect rhyme and names the reading "
          "that rhymes",
          row["named"] is True
          and row.get("named_readings") == [f"{WR} = {_WR_READING}"], row)
    row = LH.screen_pairs([R1, NW], relation="schema:perfect rhyme")[0]
    check(f"{R1}/{NW} keeps exact schema:perfect rhyme uncertainty instead "
          "of a false violation — an unreadable word is never guessed",
          row["named"] is None and bool(row["named_reason"])
          and row["refused"], row)
    # A pair whose broad default the grade once left unresolved (a word
    # ending on an unstressed vowel against one closed syllable, sharing no
    # sound): every pair now has schemas undecided at the pair, and the named
    # type still answers no.
    row = LH.screen_pairs([OT, OA], relation="type:perfect rhyme (last stressed syllable)")[0]
    check("a determinate named type answers no, beside a broad default the "
          "grade now decides",
          "unresolved" not in (row["reason"] or "") and row["named"] is False
          and not row["named_reason"] and bool(row["undecided"]), row)
    rc, out, _ = run("screen", WR, WF, "--relation=class:RHYME")
    check("CLI counts the satisfaction and invents no refusal",
          rc == 0 and "SATISFIES class:RHYME" in out
          and "NAMED COUNTS: 1 satisfies, 0 violates, 0 refused" in out
          and "class:RHYME REFUSED:" not in out, out)


def test_screen_retains_partial_anchor_evidence():
    from quality.revise import Reviser
    from quality import schemes as SC
    words = (F1, F2)
    lines = [c.format(w=w) for c, w in zip(LH._SCREEN_CARRIERS, words)]
    verdict = Reviser().inspect(lines, SC.mandate([[1, 2]], n_lines=2))["grade"]["verdicts"][0]
    row = LH.screen_pairs(words, relation="class:CONSONANCE")[0]
    # N-RELATION MODEL: the matching span is the unstressed last syllable,
    # so the pair stands in PROMOTED_RHYME (a promoted final) and not
    # RIME_RICHE, which needs a lexically stressed syllable; the screen's
    # coarse relations are the grade verdict's admitted ones.
    check("screen retains the actual partial-anchor score and its evidence",
          "PROMOTED_RHYME" in row["coarse_relations"]
          and "RIME_RICHE" not in row["relations"]
          and set(row["coarse_relations"]) == set(verdict["admitted"])
          and row["score"] == verdict["score"] == 1.0
          and bool(verdict["attribution"])
          and row.get("attribution") == verdict["attribution"]
          and row.get("spans") == verdict["spans"])
    rc, out, _ = run("screen", *words, "--relation=class:CONSONANCE")
    check("the public screen names the actual syllables without changing the named verdict",
          rc == 0 and verdict["attribution"] in out
          and f"last 1 of 2 syllables of '{F1}'" in out
          and f"last 1 of 2 syllables of '{F2}'" in out
          and "SATISFIES class:CONSONANCE" in out, out)


def test_rime_riche_reads_the_words_own_onset():
    """M-306 (2026-09-21). `syllabify` maximises the onset of the next
    syllable ACROSS the word boundary, so on the screen's second carrier
    (`... about {w}`) every r-initial word borrows the /t/ of `about`. The
    identity test behind RIME_RICHE compared that borrowed onset, so
    r-initial homophones screened plain RHYME while a pair of homophones
    starting on V (no legal /tv/ onset) screened RIME_RICHE — one carrier,
    two answers to the same question, and the named judge (`schema:rime
    riche`) said SATISFIES for all of them. The anchor now carries the
    WORD'S OWN onset beside the resyllabified one and identity reads
    that."""
    print("\n8. rime riche reads the word's own onset, not the one its neighbour lent")
    from quality.revise import Reviser
    from quality import schemes as SC
    lines = [c.format(w=w) for c, w in zip(LH._SCREEN_CARRIERS, (Q1, Q2))]
    verdict = Reviser().inspect(lines, SC.mandate([[1, 2]], n_lines=2))["grade"]["verdicts"][0]
    anc_b = verdict["spans"]["anchor_b"][0]
    check(f"the resyllabified onset on `about {Q2}` is still [T, R] — the rhyme channels keep it",
          anc_b["onset"] == ["T", "R"], anc_b["onset"])
    check("...and the anchor now also carries the word's OWN onset, [R]",
          list(anc_b.get("onset_own", ())) == ["R"], anc_b.get("onset_own"))
    rows = {(r["a"], r["b"]): r for r in LH.screen_pairs([Q1, Q2, Q5, Q3, Q4])}
    _rr = set(rows[(Q1, Q2)]["coarse_relations"])
    check(f"{Q1} ~ {Q2} stands in RIME_RICHE AND RHYME — rime riche is also "
          "rhyme",
          {"RIME_RICHE", "RHYME"} <= _rr, sorted(_rr))
    # REPINNED 2026-11-20 (owner's ruling): ~~and carries HOMEOTELEUTON~~ --
    # two words that sound exactly alike are exempt from the same-spelled-
    # ending ban, the same as the same word; the ban stays for dark/bark.
    check(f"{Q3} ~ {Q4}, spelled alike, stands in RIME_RICHE too and is NOT "
          "banned as HOMEOTELEUTON -- a homophone may rhyme with itself",
          "RIME_RICHE" in rows[(Q3, Q4)]["coarse_relations"]
          and rows[(Q3, Q4)]["codes"] == [],
          rows[(Q3, Q4)])
    check(f"CONTROL: {Q1} ~ {Q5} stands in RHYME and NOT RIME_RICHE — the words' own onsets differ",
          "RHYME" in rows[(Q1, Q5)]["coarse_relations"]
          and "RIME_RICHE" not in rows[(Q1, Q5)]["relations"],
          rows[(Q1, Q5)]["relations"])
    check("the coarse relations now agree with the named judge on the same pair",
          LH.screen_pairs([Q1, Q2], relation="schema:rime riche")[0]["named"] is True
          and "RIME_RICHE" in _rr and "rime riche" in rows[(Q1, Q2)]["schema_relations"])
    check("an anchor without the tag reads as it always did (a wordless call is unchanged)",
          LH._own_onset({"onset": ["T", "R"]}) == ["T", "R"]
          and LH._own_onset({"onset": ["T", "R"], "onset_own": ("R",)}) == ["R"])


# The complete original runner order remains the default local command.
_SECTIONS = (
    test_the_controls,
    test_honesty_and_the_split,
    test_no_drift,
    test_the_scaffold,
    test_the_cli,
    test_clean_answers_one_question,
    test_the_screen_asks_the_grades_question,
    test_the_screen_judges_a_drawn_schema_and_names_a_near_relation,
    test_the_screen_says_which_words_cannot_be_bound_at_a_token,
    test_named_judgment_survives_broad_uncertainty,
    test_screen_retains_partial_anchor_evidence,
    test_rime_riche_reads_the_words_own_onset,
)

# CI changes only the deal; section bodies and their aggregate checks stay whole.
# Measured section costs keep the four longest sections solo. The other
# eight are paired longest with shortest across the four two-section slots.
_SHARDED_SECTIONS = (
    test_the_cli,
    test_the_controls,
    test_honesty_and_the_split,
    test_no_drift,
    test_clean_answers_one_question,
    test_named_judgment_survives_broad_uncertainty,
    test_the_screen_asks_the_grades_question,
    test_the_screen_judges_a_drawn_schema_and_names_a_near_relation,
    test_rime_riche_reads_the_words_own_onset,
    test_the_screen_says_which_words_cannot_be_bound_at_a_token,
    test_the_scaffold,
    test_screen_retains_partial_anchor_evidence,
)


if __name__ == "__main__":
    from quality.shard import run_sections, dealt
    coordinate = dealt(_SECTIONS, "TEST_SCREEN_SHARD")[1]
    sections = (_SHARDED_SECTIONS if coordinate and coordinate[1] > 1
                else _SECTIONS)
    sys.exit(run_sections(sections, "TEST_SCREEN_SHARD", FAILURES,
                          footer='the screen is the grader at the front door — no private instruments'))
