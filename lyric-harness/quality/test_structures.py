#!/usr/bin/env python3
"""Regressions for the structure catalog (quality/structures.py) — Phase A/B
of the owner's widening: a mandate names a declared structure per group, and
adding one is transcribing a row, never writing code.

Sections:
  1  the catalog's shape — rows, kinds, the sentinel, world aliases
  2  the judges answer each tradition's OWN question — skothending on the
     coda alone, Kalevala on onsets, masculine rhyme refusing identity
  3  refusals — the sentinel routes to grade(), unknown names refuse,
     a refused pair is None and never False
  4  the mandate learns the coordinate — per-group declaration, aliases,
     refusals in the mandate layer's own type, the re-open path
  5  grade() routes a mandated pair through its row's judge — pass, fail
     and refusal, each distinguishable, each carried in the verdict
  6  the laziness instruments are end-rhyme's — skipped under a declared
     structure, and the uncalibrated declaration is said out loud ONCE
  7  the planner samples structures from CALIBRATED rows only

Run: python3 quality/test_structures.py
"""

import functools
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

import lyric_harness as LH  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality import structures as ST  # noqa: E402

# THE WORDS ARE DRAWN (the owner's ruling of 1 Dec 2026: no test types its own
# lines). Every word is the last word of a sung line of the collection
# (`corpus_lines.draw_words`), all plain letters, with ONE dictionary reading,
# so no check turns on which reading a judge picks; the two words drawn to be
# read two ways (section 2b) say so where they are drawn. Each draw names the
# property of its words that its checks read, taken from that reading, the
# words' spelling and the reader's own small-word lists, never from a judge.
# A word drawn on its own keeps the tool's floor of files
# (`corpus_lines.MIN_FILES`); a partner of a word drawn before it is drawn
# among that word's partners, which can be few at a seed, so it passes a floor
# of one file (`_partner`).
_LEX = LH.Lexicon()
_SMALL = set().union(*LH.weak_sets(_LEX))
_SONORANT = {"M", "N", "NG", "L"}
_VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY",
           "OW", "OY", "UH", "UW"}


@functools.lru_cache(maxsize=None)
def _one(word):
    """-> the word's one reading as a tuple, or None when it has none or
    several, or the word is not plain letters."""
    if not (word.isascii() and word.isalpha()):
        return None
    rs = _LEX.pronunciation_variants(word) or ()
    return tuple(rs[0]) if len(rs) == 1 else None


def _vowels(r):
    return [i for i, p in enumerate(r) if p[-1].isdigit()]


@functools.lru_cache(maxsize=None)
def _shape(word):
    """-> (onset before the first vowel, [(vowel, stress)], consonants
    between the first two vowels, sounds from the last stressed vowel on,
    the sound before that vowel) off the word's one reading, or None."""
    r = _one(word)
    if r is None:
        return None
    vs = _vowels(r)
    if not vs:
        return None
    stressed = [i for i in vs if r[i][-1] in "12"]
    if not stressed:
        return None
    at = stressed[-1]
    return {
        "onset": tuple(r[:vs[0]]),
        "vowels": [(r[i][:-1], r[i][-1]) for i in vs],
        "middle": tuple(r[vs[0] + 1:vs[1]]) if len(vs) > 1 else None,
        "rime": tuple(p.rstrip("012") for p in r[at:]),
        "before": r[at - 1] if at and not r[at - 1][-1].isdigit() else None,
        "final": at == vs[-1],
        "first_only": stressed == [vs[0]] and r[vs[0]][-1] == "1",
    }


def _draw(tag, test, min_files=CL.MIN_FILES, two_ways=False):
    """-> one word drawn among the collection's end words that pass `test`,
    each of one reading (of two, with `two_ways`)."""
    test = functools.lru_cache(maxsize=None)(test)
    read = _two_vowels if two_ways else _shape
    return CL.draw_words(1, tag, where=lambda w: read(w) is not None
                         and test(w), min_files=min_files)[0]["word"]


def _partner(tag, test):
    """-> `_draw` for a word whose test names a word drawn before it. Its
    pool is that word's partners, which can be few at a seed, so it passes
    a floor of one file; the word it partners keeps the tool's floor."""
    return _draw(tag, test, min_files=1)


# MASCULINE RHYME: two words alike from their last stressed vowel, which is
# their last vowel, and different in the sound before it. A third shares
# neither that vowel nor anything after it.
def _masc(w):
    s = _shape(w)
    return s["final"] and w not in _SMALL


@functools.lru_cache(maxsize=1)
def _by_rime():
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            s = _shape(w)
            if s is not None and _masc(w):
                out.setdefault(s["rime"], set()).add(w)
    return out


def _rhymes(w):
    s = _shape(w)
    return {x for x in _by_rime().get(s["rime"], ())
            if x != w and _shape(x)["before"] != s["before"]}


M1 = _draw("structures/masculine", lambda w: _masc(w) and bool(_rhymes(w)))
M2 = _partner("structures/masculine_2", lambda w: w in _rhymes(M1))
M3 = _partner("structures/masculine_apart", lambda w: (
    _masc(w) and _shape(w)["rime"][0] != _shape(M1)["rime"][0]
    and _shape(w)["rime"][1:] != _shape(M1)["rime"][1:]))


# WORD-INITIAL ONSETS: words stressed on their first vowel and nowhere else,
# so the word's first syllable is also its last stressed one. Two are words
# of one syllable closed by a consonant, on the same first consonants, and
# share no vowel and no consonant after it: their onsets agree and their
# vowels and codas both differ, so no rhyme, assonance, consonance or
# pararhyme joins them. (Two open syllables on one onset would agree on the
# empty coda too, which the default reads as a pararhyme.) A third begins on
# another first consonant.
def _initial(w):
    s = _shape(w)
    return s["first_only"] and bool(s["onset"]) and w not in _SMALL


def _closed_one(w):
    r = _one(w)
    return len(_vowels(r)) == 1 and not r[-1][-1].isdigit()


def _apart(w, x):
    """True when the two words share no vowel and no consonant after their
    first vowel: no rhyme, assonance or consonance joins them."""
    a, b = _one(w), _one(x)
    tail = lambda r: set(r[_vowels(r)[0] + 1:])
    va = {p[:-1] for p in a if p[-1].isdigit()}
    vb = {p[:-1] for p in b if p[-1].isdigit()}
    return not (va & vb) and not ({p for p in tail(a) if not p[-1].isdigit()}
                                  & {p for p in tail(b) if not p[-1].isdigit()})


@functools.lru_cache(maxsize=1)
def _by_onset():
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            if _shape(w) is not None and _initial(w) and _closed_one(w):
                out.setdefault(_shape(w)["onset"], set()).add(w)
    return out


def _alliterating(w):
    return {x for x in _by_onset().get(_shape(w)["onset"], ())
            if x != w and _apart(w, x)}


K1 = _draw("structures/onset", lambda w: (
    _initial(w) and _closed_one(w) and bool(_alliterating(w))))
K2 = _partner("structures/onset_same", lambda w: w in _alliterating(K1))
K3 = _draw("structures/onset_other", lambda w: (
    _initial(w) and _shape(w)["onset"][0] != _shape(K1)["onset"][0]
    and _apart(K1, w)))


# HENDING: words of two syllables stressed on the first and not the second,
# with two consonants between the vowels, a nasal or L and then an obstruent.
# No English onset begins on a sonorant before an obstruent, so the first
# syllable closes on that nasal or L however the cut falls. Two words close on
# the same two consonants after different vowels; a third closes on another
# nasal or L.
def _hending(w):
    s = _shape(w)
    m = s["middle"]
    return (len(s["vowels"]) == 2 and s["first_only"]
            and s["vowels"][1][1] == "0" and m is not None and len(m) == 2
            and m[0] in _SONORANT and m[1] not in _SONORANT
            and m[1] not in ("R", "W", "Y", "HH"))


def _closing(w, x):
    a, b = _shape(w), _shape(x)
    return (a["middle"] == b["middle"]
            and a["vowels"][0][0] != b["vowels"][0][0])


@functools.lru_cache(maxsize=1)
def _hending_words():
    return frozenset(w for ws in CL._end_words().values() for w in ws
                     if _shape(w) is not None and _hending(w))


H1 = _draw("structures/hending", lambda w: _hending(w) and any(
    _closing(w, x) for x in _hending_words()))
H2 = _partner("structures/hending_same", lambda w: (
    _hending(w) and _closing(H1, w)))
H3 = _draw("structures/hending_other", lambda w: (
    _hending(w) and _shape(w)["middle"][0] != _shape(H1)["middle"][0]))


# ONE SYLLABLE EACH: a fixed anchor on the second syllable from the end names
# nothing in either word.
def _one_syllable(w):
    return len(_shape(w)["vowels"]) == 1 and w not in _SMALL


O1 = _draw("structures/one_syllable", _one_syllable)
O2 = _draw("structures/one_syllable_2", lambda w: (
    _one_syllable(w) and w != O1 and _apart(O1, w)))


# LUSG: a word whose stressed vowel is followed straight by another vowel, so
# its stressed syllable is open, and a word of one syllable ending on that
# same vowel.
def _open_stress(w):
    r = _one(w)
    vs = _vowels(r)
    at = [i for i in vs if r[i][-1] == "1"]
    return (len(at) == 1 and at[0] + 1 < len(r) and r[at[0] + 1][-1].isdigit()
            and w not in _SMALL)


def _open_one(w):
    r = _one(w)
    return (len(_vowels(r)) == 1 and r[-1][-1].isdigit()
            and w not in _SMALL)


def _stressed_vowel(w):
    r = _one(w)
    return next(p[:-1] for p in r if p.endswith("1"))


@functools.lru_cache(maxsize=1)
def _open_ones():
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            if _shape(w) is not None and _open_one(w):
                out.setdefault(_stressed_vowel(w), set()).add(w)
    return out


L1 = _draw("structures/lusg", lambda w: _open_stress(w) and bool(
    _open_ones().get(_stressed_vowel(w))))
L2 = _partner("structures/lusg_2", lambda w: (
    _open_one(w) and _stressed_vowel(w) == _stressed_vowel(L1)))


# EYE RHYME: two words of one stressed syllable at the end, spelled alike
# from their last vowel letters on and heard otherwise there: the same
# sounds after the vowel, another vowel. A same-spelled perfect rhyme is
# spelled alike AND heard alike, which an eye rhyme is not.
@functools.lru_cache(maxsize=None)
def _ending_letters(w):
    """-> the word's letters from its last group of vowel letters on, a final
    silent e looked past, when its groups of vowel letters pair off one to one
    with its vowel sounds; else None."""
    s = _shape(w)
    if not s["final"]:
        return None
    x = w.lower()
    if len(x) > 1 and x[-1] == "e" and x[-2] not in "aeiouy":
        x = x[:-1]
    groups = re.findall(r"[aeiouy]+", x)
    if len(groups) != len(s["vowels"]) or x[:1] in "y":
        return None
    return CL.spelled_end(w)


def _eye(w, x):
    a, b = _shape(w), _shape(x)
    return (w != x and _ending_letters(w) is not None
            and _ending_letters(w) == _ending_letters(x)
            and a["rime"][0] != b["rime"][0] and a["rime"][1:] == b["rime"][1:]
            and len(a["rime"]) > 1)


@functools.lru_cache(maxsize=1)
def _by_ending():
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            if _shape(w) is not None and _ending_letters(w) is not None:
                out.setdefault(_ending_letters(w), set()).add(w)
    return out


def _eyes(w):
    return {x for x in _by_ending().get(_ending_letters(w), ()) if _eye(w, x)}


E1 = _draw("structures/eye", lambda w: _ending_letters(w) is not None
           and bool(_eyes(w)))
E2 = _partner("structures/eye_2", lambda w: w in _eyes(E1))
E3 = _draw("structures/eye_other", lambda w: (
    _ending_letters(w) is not None and w not in (E1, E2) and bool(
        _eyes(w) - {E1, E2})))
E4 = _partner("structures/eye_other_2", lambda w: w in _eyes(E3) - {E1, E2})
(SP1, SP2), (SP3, SP4) = CL.draw_word_pairs(
    2, "structures/spelled_rhyme", "rhyme", like_spelling=True,
    where=lambda w: _shape(w) is not None)


# MERGED READINGS (section 2b). A word read two ways, the two readings alike
# but for their stressed vowel, against a word of one reading: where the
# other word's vowel is one of the two, the vowel agrees under one reading
# and not the other, so the merged vowel channel is undecided.
@functools.lru_cache(maxsize=None)
def _two_vowels(w):
    """-> (the two stressed vowels, the shared reading with the stressed
    vowel blanked) when the word has exactly two readings, alike but for
    their primary-stressed vowel; else None. A word may be written with an
    elision mark at its end (`_elided`)."""
    if not (w.isascii() and w.rstrip("'").isalpha()):
        return None
    rs = [tuple(r) for r in _LEX.pronunciation_variants(w) or ()]
    if len(rs) != 2 or len(rs[0]) != len(rs[1]):
        return None
    diff = [i for i, (p, q) in enumerate(zip(*rs)) if p != q]
    if (len(diff) != 1 or not rs[0][diff[0]].endswith("1")
            or not rs[1][diff[0]].endswith("1")
            or w in _SMALL):
        return None
    i = diff[0]
    return ((rs[0][i][:-1], rs[1][i][:-1]),
            rs[0][:i] + ("*",) + rs[0][i + 1:])


@functools.lru_cache(maxsize=1)
def _two_vowel_words():
    return frozenset(w for ws in CL._end_words().values() for w in ws
                     if _two_vowels(w) is not None)


def _parts(r):
    """-> (onset, coda) around the one stressed vowel of a one-syllable
    reading, the vowel marked '*' or digit-bearing; None otherwise."""
    vs = [i for i, p in enumerate(r) if p == "*" or p[-1].isdigit()]
    if len(vs) != 1:
        return None
    return tuple(r[:vs[0]]), tuple(r[vs[0] + 1:])


def _two_way_one(w):
    """A one-syllable word read two ways, alike but for its vowel."""
    t = _two_vowels(w)
    return t is not None and _parts(t[1]) is not None


def _one_syllable_parts(w):
    r = _one(w)
    return None if r is None else _parts(r)


@functools.lru_cache(maxsize=1)
def _by_vowel_coda():
    """-> {(vowel, coda): {word: onset}} over the one-syllable end words of
    one reading."""
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            pc = _one_syllable_parts(w) if w not in _SMALL else None
            if pc is not None:
                v = _one(w)[len(pc[0])][:-1]
                out.setdefault((v, pc[1]), {})[w] = pc[0]
    return out


def _answers(w, same_coda):
    """-> the one-reading one-syllable words whose vowel is one of the two
    `w` is read with, and whose onset differs from its own: with
    `same_coda`, closed as `w` is; without, closed otherwise."""
    (va, vb), shared = _two_vowels(w)
    onset, coda = _parts(shared)
    out = set()
    for (v, c), words in _by_vowel_coda().items():
        if v in (va, vb) and (c == coda) == same_coda:
            out |= {x for x, o in words.items() if o != onset and x != w}
    return out


W1 = _draw("structures/read_two_ways", lambda w: (
    _two_way_one(w) and bool(_answers(w, True)) and bool(_answers(w, False))),
    two_ways=True)
X1 = _partner("structures/read_two_ways_rhyme",
              lambda w: w in _answers(W1, True))
X2 = _partner("structures/read_two_ways_vowel",
              lambda w: w in _answers(W1, False))


# AN END WORD WRITTEN WITH AN ELISION MARK (section 2b), GENERATED by a
# stated rule since 11 Dec 2026: a line-final word that ends on two
# consonant letters, written with its last letter dropped and an apostrophe
# in its place, as songs spell a dropped final consonant (`_elided`). It is
# kept when the reader reads that spelling exactly two ways, alike but for
# its one stressed vowel (`_two_vowels`, asked of the written form). Its
# partner is drawn as X2's is: a word of one reading on one of those two
# vowels, after another onset, closed otherwise.
def _elided(w):
    """-> `w` with its last letter dropped and an apostrophe in its place,
    for a word of plain letters ending on two consonant letters; else
    None."""
    if (not (w.isascii() and w.isalpha()) or len(w) < 3
            or w[-1] in "aeiouy" or w[-2] in "aeiouy"):
        return None
    return w[:-1] + "'"


EL1 = _elided(_draw("structures/elided", lambda w: (
    _elided(w) is not None and _two_way_one(_elided(w))
    and bool(_answers(_elided(w), False)))))
EL2 = _partner("structures/elided_vowel", lambda w: w in _answers(EL1, False))


def _plain_rhymes(w):
    pc = _one_syllable_parts(w)
    v = _one(w)[len(pc[0])][:-1]
    return {x for x, o in _by_vowel_coda().get((v, pc[1]), {}).items()
            if x != w and o != pc[0]}


Y1 = _draw("structures/one_reading_rhyme", lambda w: (
    w not in _SMALL and _one_syllable_parts(w) is not None
    and bool(_plain_rhymes(w))))
Y2 = _partner("structures/one_reading_rhyme_2", lambda w: w in _plain_rhymes(Y1))


# TWO SYLLABLES, MERGED: a word read two ways, alike but for its first and
# stressed vowel, with one consonant between its two vowels and its second
# vowel unstressed; and a word of one reading of the same shape whose first
# vowel is one of the two, and whose every other sound differs: its first
# consonants, the consonant between the vowels, its second vowel and its
# last sounds. A single consonant between two vowels opens the second
# syllable, so neither first syllable is closed.
def _vcv(r):
    """-> (onset, first vowel slot, middle consonant, second vowel, coda) of a
    two-syllable reading stressed on its first vowel only, with one
    consonant (not NG or ZH) between its vowels; else None."""
    vs = [i for i, p in enumerate(r) if p == "*" or p[-1].isdigit()]
    if len(vs) != 2 or vs[1] - vs[0] != 2:
        return None
    first, second = r[vs[0]], r[vs[1]]
    if (first != "*" and not first.endswith("1")) or not second.endswith("0"):
        return None
    mid = r[vs[0] + 1]
    if mid in ("NG", "ZH"):
        return None
    return (tuple(r[:vs[0]]), first, mid, second[:-1], tuple(r[vs[1] + 1:]))


def _two_way_two(w):
    t = _two_vowels(w)
    return t is not None and _vcv(t[1]) is not None and t[1][0] != "*" or (
        t is not None and _vcv(t[1]) is not None)


@functools.lru_cache(maxsize=1)
def _vcv_words():
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            r = _one(w)
            if r is not None and w not in _SMALL and _vcv(r) is not None:
                out[w] = _vcv(r)
    return out


def _vcv_answers(w):
    (va, vb), shared = _two_vowels(w)
    o, _, m, v2, c = _vcv(shared)
    return {x for x, (xo, xv, xm, xv2, xc) in _vcv_words().items()
            if xv[:-1] in (va, vb) and xo != o and xm != m and xv2 != v2
            and xc != c and x != w}


V1 = _draw("structures/two_syllables_two_ways", lambda w: (
    _vcv(_two_vowels(w)[1]) is not None and bool(_vcv_answers(w))),
    two_ways=True)
V2 = _partner("structures/two_syllables_two_ways_2",
              lambda w: w in _vcv_answers(V1))


# THE LINES: sung lines of the collection, plain letters and marks with no
# elision mark, every word read by the dictionary, each carrying a drawn
# word where a check reads one (its last word, or its first).
_FRAME = CL.filter_from("4-7", plain=True, is_readable=True)
FRAMES = [CL.words_of(l) for l in CL.lines(
    14, "structures/frame", lambda l: _FRAME(l) and "'" not in l and all(
        w.isascii() and w.isalpha() for w in CL.words_of(l)))]


def _ending_on(i, word):
    return " ".join(FRAMES[i][:-1] + [word])


def _within(i, a, b):
    """-> a frame line opening on `a`, with `b` the word before its last:
    two words that rhyme, both inside one line."""
    words = FRAMES[i]
    return " ".join([a] + words[1:-1] + [b, words[-1]])

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def test_the_catalog():
    print("\n1. the catalog — declared rows on one engine")
    kinds = {}
    for s in ST.STRUCTURES.values():
        kinds[s.kind] = kinds.get(s.kind, 0) + 1
    check("58 declared structures: 1 comparator sentinel, 9 presets, 48 "
          "named axis cells — the 49 named types plus the shipped presets, "
          "as DATA",
          len(ST.STRUCTURES) == 58 and kinds == {"comparator": 1,
                                                 "preset": 9, "cell": 48},
          kinds)
    check("the default is the sentinel and resolves to itself",
          ST.DEFAULT == "english-end-rhyme"
          and ST.resolve(ST.DEFAULT) == ST.DEFAULT
          and ST.get(ST.DEFAULT).kind == "comparator")
    # The resolves are caught so a mutant that drops the alias table fails
    # THIS check by name instead of crashing the suite on an unhandled
    # refusal — red by accident is not the standard (mutation M19's first
    # run taught the same lesson M7's did).
    try:
        aliases_ok = (ST.resolve("qafiya") == "masculine-rhyme"
                      and ST.resolve("antya-prasa") == "masculine-rhyme"
                      and ST.resolve("single-rhyme") == "masculine-rhyme")
    except ST.StructureRefused as e:
        aliases_ok, _detail = False, str(e)[:60]
    check("the world's own names resolve — masculine rhyme IS qafiya IS "
          "antya-prasa, one row, three traditions' vocabulary", aliases_ok)
    check("spaces in a declared name are the hyphens of its row",
          ST.resolve("masculine rhyme") == "masculine-rhyme")


def test_the_judges():
    print("\n2. each judge asks its OWN tradition's question")
    table = [
        # (structure, a, b, want, the pair, why)
        ("drottkvaett-hending", H1, H2, True,
         "two words closing their first syllable on one consonant after "
         "different vowels",
         "skothending: the coda agrees, the vowels differ — the tradition's "
         "half-rhyme, and the generic nucleus+coda predicate would REFUSE "
         "it, which is why the judge reads the preset's own select"),
        ("drottkvaett-hending", H1, H3, False,
         "two words closing their first syllable on different consonants",
         "no coda agreement at the hending anchors"),
        ("drottkvaett-hending", O1, O2, None, "two words of one syllable",
         "a fixed-index -2 anchor has no referent in one syllable: the "
         "question has no coordinates here — REFUSED, not failed"),
        ("kalevala-alliteration", K1, K2, True,
         "two words on the same first consonants",
         "the onset agrees at the head anchor"),
        ("kalevala-alliteration", K1, K3, False,
         "two words on different first consonants", ""),
        ("masculine-rhyme", M1, M2, True,
         "two words alike from a last stressed vowel that ends them", ""),
        ("masculine-rhyme", M1, M1, False, "one word twice",
         "the cell demands identity 'distinct': the identical word is not "
         "a masculine rhyme"),
        ("masculine-rhyme", M1, M3, False,
         "two words sharing no sound from their last stressed vowel on", ""),
        ("cynghanedd-lusg", L1, L2, True,
         "an open stressed syllable and a word of one syllable on its vowel",
         "the llusg reach: the penult rhymes an earlier syllable"),
    ]
    for name, a, b, want, pair, why in table:
        got = ST.judge(name, a, b)
        check(f"{name}: {pair} -> {want}" + (f" — {why}" if why else ""),
              got is want if want is None else got == want,
              f"{a}/{b}: got {got}")


def test_cell_uncertainty():
    print("\n2b. a known demanded mismatch beats an unknown channel")
    from itertools import product
    from quality import rhyme_types as RT
    from quality import phonology as PH
    for channels in product((True, False, None), repeat=3):
        want = False if False in channels else None if None in channels else True
        got = ST._cell_holds(((1, 1, 1),), (channels,))
        check(f"demanded channels {channels}: {want}", got is want)
    check("a later demanded syllable can disprove an earlier unknown",
          ST._cell_holds(((0, 1, 1), (0, 1, 1)),
                         ((True, None, True), (True, True, False))) is False)
    check("unconstrained channels and unrequested syllables stay irrelevant",
          ST._cell_holds(((0, 1, 1),),
                         ((None, True, True), (False, False, False))) is True)
    check("too few syllables cannot satisfy the demanded pattern",
          ST._cell_holds(((0, 1, 1), (0, 1, 1)),
                         ((True, None, True),)) is False)
    phon = PH.get("eng")
    for pair, a, b, agreement, want in (
        # ~~han'/frocks~~ GENERATED 2026-12-11: EL1 is a drawn word written
        # with an elision mark by the stated rule (`_elided`).
        ("an end word written with an elision mark, against one on one of "
         "its vowels, closed otherwise", EL1, EL2, ((False, None, False),),
         False),
        ("a word read two ways, against one on one of its vowels, closed "
         "otherwise", W1, X2, ((False, None, False),), False),
        # 2026-10-30, standing rule 5: the merged channels still read None,
        # and the judge now asks again under each whole reading. was None
        # for both; the reading that shares the other word's vowel settles
        # them True.
        ("two syllables, the first read two ways, against a word sharing "
         "only one of its vowels", V1, V2,
         ((False, None, True), (False, False, False)), True),
        ("a word read two ways, against a rhyme of one reading", W1, X1,
         ((False, None, True),), True),
        ("two words of one reading that rhyme", Y1, Y2,
         ((False, True, True),), True),
    ):
        got = RT.classify_pair(a, b, phon).agreement
        check(f"{pair}: actual merged readings are {agreement}",
              got == agreement, f"{a}/{b}: got {got}")
        got = ST.judge("masculine-rhyme", a, b, phon=phon)
        check(f"{pair}: masculine-rhyme is {want}", got is want,
              f"{a}/{b}: got {got}")


def test_refusals():
    print("\n3. refusals, never defaults")
    try:
        ST.judge("english-end-rhyme", Y1, Y2)
        check("the sentinel REFUSES to judge — the default is graded by "
              "the scalar comparator and the declared admit set inside "
              "grade(), and a second implementation would drift", False)
    except ST.StructureRefused as e:
        check("the sentinel REFUSES to judge — the default is graded by "
              "the scalar comparator and the declared admit set inside "
              "grade(), and a second implementation would drift",
              "grade()" in str(e), str(e)[:60])
    try:
        ST.resolve("vibes-rhyme")
        check("an unknown name refuses, naming the vocabulary", False)
    except ST.StructureRefused as e:
        check("an unknown name refuses, naming the vocabulary",
              "58 structures" in str(e), str(e)[:70])
    check("no row is unnamed — a coordinate without a name cannot be "
          "MANDATED by name, so it is not a row",
          all(s.name for s in ST.STRUCTURES.values()))


def test_mandate_coordinate():
    print("\n4. the mandate learns the coordinate")
    from quality import schemes as SC
    m = SC.mandate([[1, 2], [3, 4]], n_lines=4,
                   structures={"B": "kalevala-alliteration"})
    check("a dict by label lands index-aligned, '' meaning default",
          m.structures == ("", "kalevala-alliteration"), m.structures)
    check("structure_of resolves absence to the sentinel and presence to "
          "the row",
          m.structure_of(0) == ST.DEFAULT
          and m.structure_of(1) == "kalevala-alliteration")
    m_alias = SC.mandate([[1, 2]], n_lines=2, structures={"A": "qafiya"})
    check("an alias declaration is STORED canonical — qafiya is the row "
          "masculine-rhyme, so downstream never re-resolves",
          m_alias.structures == ("masculine-rhyme",), m_alias.structures)
    m_list = SC.mandate([[1, 2], [3, 4]], n_lines=4,
                        structures=["", "cynghanedd-lusg"])
    check("the list spelling works and short lists leave the tail default",
          m_list.structures == ("", "cynghanedd-lusg"))
    # Refusals arrive as the MANDATE layer's own type: every CLI surface
    # turns NoMandate into `REFUSED` at exit 2, and a StructureRefused
    # escaping mandate() would be the right refusal in the wrong layer's
    # words (the undecodable-file lesson, one layer over).
    for label, kwargs in [
            ("an unknown structure name", {"structures": {"A": "vibes"}}),
            ("a label naming no group", {"structures": {"Z": ST.DEFAULT}}),
            ("an overlong list", {"structures": [ST.DEFAULT] * 3}),
    ]:
        try:
            SC.mandate([[1, 2]], n_lines=2, **kwargs)
            check(f"{label} refuses as NoMandate", False)
        except SC.NoMandate:
            check(f"{label} refuses as NoMandate", True)
        except ST.StructureRefused as e:
            check(f"{label} refuses as NoMandate", False,
                  f"escaped as StructureRefused: {str(e)[:50]}")
    m0 = SC.mandate([[1, 2], [3, 4]], n_lines=4)
    m1 = SC.mandate(m0, structures={"B": "kalevala-alliteration"})
    check("the re-open path carries a late declaration — before it joined "
          "the re-open condition this was DROPPED at the idempotence "
          "branch, byte-identical to never declaring it",
          m1.structures == ("", "kalevala-alliteration")
          and m1.groups == m0.groups)
    check("...and the origin names what was re-declared, not '+ returns'",
          m1.origin.endswith("+ structures"), m1.origin)
    check("idempotence itself is untouched",
          SC.mandate(m0) is m0 and SC.mandate(m1) is m1)


def _reviser():
    from quality.revise import Reviser
    return Reviser()


def test_grade_routing():
    print("\n5. grade() routes a mandated pair through its row's judge")
    # HAND-PROVEN MUTATION (2026-08-18): forcing the routing gate off
    # (`_ST = None` unconditionally in grade()) reds the first two checks
    # here by name — the kalevala pair is then judged by the scalar
    # comparator, B lands in violations, and the verdict's structure key
    # goes None under a declared coordinate.
    # Current whole-vocabulary default: that B pair was unresolved from
    # 2026-09-08 and is a judged violation since the any-reading rule
    # (2026-10-01). The routing control still fails because a named answered
    # verdict is required below.
    from quality import schemes as SC
    R = _reviser()
    # Group B's lines hold their drawn word alone. The broad default reads a
    # span back past the end word (MOSAIC), so a frame line's other words
    # could join the two lines, and the control below asks about the two
    # words.
    lines = [_ending_on(0, M1), _ending_on(1, M2), K1, K2]
    m = SC.mandate([[1, 2], [3, 4]], n_lines=4,
                   structures={"B": "kalevala-alliteration"})
    rep = R.grade(lines, m)
    check("group B's pair on one first consonant SATISFIES the declared "
          "alliteration (the onset at the head anchor), while the broad "
          "default charges this pair (below)",
          len([v for v in rep["verdicts"] if v["label"] == "B"
               and v["why"] is None]) == 1
          and not any(v["label"] == "B" for v in rep["violations"])
          and not any(r["lines"] == (3, 4) for r in rep["refusals"]),
          f"{K1}/{K2}: {[v['label'] for v in rep['violations']]}")
    check("every verdict names the judge that answered — the row under a "
          "declared coordinate, the sentinel for its default groups",
          {v["label"]: v["structure"] for v in rep["verdicts"]}
          == {"A": ST.DEFAULT, "B": "kalevala-alliteration"})
    m0 = SC.mandate([[1, 2], [3, 4]], n_lines=4)
    rep0 = R.grade(lines, m0)
    # REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5):
    # the schemas that left the B pair unresolved are asked under each whole
    # reading and none holds, so the bare default now JUDGES the pair and
    # charges it. superseded: (3, 4) refused, "unresolved in schema(s)",
    # counts (2, 1, 1).
    check("CONTROL — the same B pair under the bare default is judged and "
          "VIOLATES; the named alliteration above answers a different "
          "declared question",
          not rep0['refusals']
          and {v['label'] for v in rep0['verdicts']} == {'A', 'B'}
          and [tuple(v['lines']) for v in rep0['violations']] == [(3, 4)]
          and (rep0["pairs_mandated"], rep0["pairs_judged"], rep0["pairs_refused"])
          == (2, 2, 0)
          and all(v["structure"] is None for v in rep0["verdicts"]))
    lines_f = lines[:2] + [_ending_on(4, K1), _ending_on(5, K3)]
    rep_f = R.grade(lines_f, m)
    bad = [v for v in rep_f["violations"] if v["label"] == "B"]
    check("a pair on different first consonants FAILS the declared "
          "alliteration, and the why names the "
          "structure and its own judge kind rather than the comparator",
          len(bad) == 1 and "kalevala-alliteration" in bad[0]["why"]
          and "preset judge" in bad[0]["why"],
          f"{K1}/{K3}: " + (bad[0]["why"][:80] if bad else "no violation"))
    # REFUSAL: both words read in CMUdict — an unreadable end word is the
    # OLDER refusal, taken before the structure judge runs — and the
    # structure's own judge declines (a fixed-index hending anchor with no
    # referent in a one-syllable member).
    m_r = SC.mandate([[1, 2], [3, 4]], n_lines=4,
                     structures={"B": "drottkvaett-hending"})
    lines_r = lines[:2] + [_ending_on(6, O1), _ending_on(7, O2)]
    rep_r = R.grade(lines_r, m_r)
    srefs = [r for r in rep_r["refusals"]
             if "drottkvaett-hending" in r["reason"]]
    check("two end words of one syllable are REFUSED, not failed — a refusal record naming the "
          "structure, doctrine 79 in its reason, group B in its groups",
          len(srefs) == 1 and "REFUSED, not failed" in srefs[0]["reason"]
          and srefs[0]["groups"] == ["B"]
          and srefs[0]["lines"] == (3, 4))
    check("...counted in pairs_refused and NEVER in violations",
          rep_r["pairs_refused"] >= 1
          and not any(v["label"] == "B" for v in rep_r["violations"]))
    f_r = _last_inspect(R, lines_r, m_r)
    check("...and it renders through inspect() as SCHEME_UNREADABLE "
          "without a KeyError — the record minted mid-loop carries its "
          "own 'groups'",
          any(x.code == "SCHEME_UNREADABLE"
              for fs in f_r["per_line"].values() for x in fs))


def _last_inspect(R, lines, m):
    return R.inspect(lines, m)


def test_laziness_scope_and_disclosure():
    print("\n6. end-rhyme laziness instruments: skipped under a declared "
          "structure, disclosed once")
    # HAND-PROVEN MUTATIONS (2026-08-18): (a) deleting the pair-check skip
    # reds the same-spelled pair's check — HOMEOTELEUTON charges a pair whose
    # declared structure is not end-rhyme; (b) stubbing the disclosure
    # block reds the STRUCTURE_UNCALIBRATED count.
    from quality import schemes as SC
    R = _reviser()
    # Group B is a perfect rhyme spelled alike from its vowel on, the shape
    # of the owner's own bug report, banned outright under the default
    # before 27 Oct (D6, below). Under an explicitly
    # declared perfect-rhyme PRESET row the pair satisfies the structure
    # and the two-tier ban does not speak — its instruments (spelled-rime
    # class, eng-song modal table) are end-rhyme calibrations, and the
    # structure's own laziness regime does not exist yet, which is
    # exactly what the whole-draft note says out loud.
    lines = [_ending_on(0, M1), _ending_on(1, M2),
             _ending_on(8, SP1), _ending_on(9, SP2)]
    m = SC.mandate([[1, 2], [3, 4]], n_lines=4,
                   structures={"B": "perfect-rhyme"})
    f = R.inspect(lines, m)
    per = {(ln, x.code) for ln, fs in f["per_line"].items() for x in fs}
    # 2026-10-27, D6 on #519: a pair that holds is charged no ban under
    # any declaration, the default included.
    check("the DEFAULT pair in the same draft is not charged either — "
          "group A's rhyme files no HOMEOTELEUTON",
          (2, "HOMEOTELEUTON") not in per, sorted(per))
    check("the pair spelled alike under the declared perfect-rhyme row is "
          "NOT charged "
          "HOMEOTELEUTON or MODAL_RHYME — those are end-rhyme "
          "calibrations and this pair's question is a different row",
          not any(c in ("HOMEOTELEUTON", "MODAL_RHYME")
                  for ln, c in per if ln in (3, 4)), sorted(per))
    whole = [x.code for x in f["whole"]]
    check("the uncalibrated declaration is disclosed ONCE for the whole "
          "draft — a fact about the DECLARATION, not one per pair",
          whole.count("STRUCTURE_UNCALIBRATED") == 1, whole)
    note = next(x for x in f["whole"]
                if x.code == "STRUCTURE_UNCALIBRATED")
    check("...as a NOTE naming the row and saying laziness is NOT graded",
          note.severity == "note" and "perfect-rhyme" in note.message
          and "laziness is NOT graded" in note.message)
    m0 = SC.mandate([[1, 2], [3, 4]], n_lines=4)
    f0 = R.inspect(lines, m0)
    check("CONTROL — no structures declared: no disclosure, and "
          "the pair spelled alike is not charged HOMEOTELEUTON",
          "STRUCTURE_UNCALIBRATED" not in [x.code for x in f0["whole"]]
          and not any(x.code == "HOMEOTELEUTON"
                      for x in f0["per_line"].get(4, [])))
    # DOCTRINE 8, MECHANICAL (2026-08-18): kalevala-alliteration IS
    # calibrated — for FINNISH — and this Reviser grades English, so the
    # disclosure still fires on an English draft declaring it. A regime
    # measured on one tradition is not silently applied to another; the
    # note now names the draft's language.
    lines_k = [_ending_on(0, M1), _ending_on(1, M2), K1, K2]
    m_k = SC.mandate([[1, 2], [3, 4]], n_lines=4,
                     structures={"B": "kalevala-alliteration"})
    f_k = R.inspect(lines_k, m_k)
    kw = [x for x in f_k["whole"] if x.code == "STRUCTURE_UNCALIBRATED"]
    check("a fin-calibrated row declared on an ENGLISH draft still gets "
          "the disclosure — calibration is a fact about a language "
          "(doctrine 8), and the note says whose",
          len(kw) == 1 and "eng" in kw[0].message,
          kw[0].message[:90] if kw else "no note")


def test_planner_samples_calibrated():
    print("\n7. the planner samples rows calibrated FOR ITS OWN LANGUAGE")
    # HAND-PROVEN MUTATION (2026-08-18): dropping the language filter
    # reds the pool checks — under the retyped marker an unfiltered pool
    # would sample a Finnish-measured row into English plans.
    #
    # REPINNED BY THE KALEVALA ADOPTION (2026-08-18), and the repin is
    # NOT the one the earlier comment predicted: the pool did not grow.
    # The adoption's own registration carried a conflict — "the planner
    # pool grows to two" against its binding-scope non-claim (a table
    # fitted on one tradition is not quietly applied to another,
    # doctrine 8) — and the non-claim won. `calibrated` is a LANGUAGE
    # TUPLE now; the ENGLISH pool stays the sentinel until an English
    # signal corpus is measured, and kalevala-alliteration is calibrated
    # ("fin",), declarable, disclosed, and never auto-sampled here.
    from quality import plan as PL
    pool = sorted(s.name for s in ST.STRUCTURES.values()
                  if "eng" in s.calibrated)
    p = PL.make_plan(2)
    meta = p["choices"]["structures"]
    check("every function kind gets a structure choice, disclosed with "
          "its pool", bool(meta) and
          all(set(v) == {"name", "chosen_from"} for v in meta.values()))
    check("the pool IS the eng-calibrated set — derived from the rows' "
          "own language marker, not a hand copy",
          all(v["chosen_from"] == pool for v in meta.values()),
          {k: v["chosen_from"][:3] for k, v in meta.items()})
    check("every sampled name is calibrated for eng",
          all("eng" in ST.get(v["name"]).calibrated
              for v in meta.values()))
    check("the eng pool is exactly the comparator sentinel — the Kalevala "
          "adoption left it UNCHANGED, which is doctrine 8 holding",
          pool == [ST.DEFAULT], pool)
    check("kalevala-alliteration IS calibrated — for fin, and only fin — "
          "and is therefore not in the eng pool",
          ST.get("kalevala-alliteration").calibrated == ("fin",)
          and "kalevala-alliteration" not in pool)
    check("the same seed reproduces the same plan byte for byte",
          PL.make_plan(2) == p)


def test_rows_judge_the_axes_they_name():
    print("\nbug-hunt finding 19 — a row's stress, placement and spelling "
          "axes are judged or refused, never dropped")
    # EYE RHYME is spelled alike and NOT heard alike.
    for pair, a, b, want in (
            ("a pair spelled alike and heard otherwise", E1, E2, True),
            ("a second pair spelled alike and heard otherwise", E3, E4, True),
            ("a perfect rhyme spelled alike", SP1, SP2, False),
            ("a second perfect rhyme spelled alike", SP3, SP4, False)):
        got = ST.judge("eye-rhyme", a, b)
        check(f"eye-rhyme: {pair} -> {want}", got is want,
              f"{a}/{b}: got {got}")
    # A row whose coordinate two end words do not carry is REFUSED.
    for row, axis in (("internal-rhyme", "position"),
                      ("holorhyme", "position"),
                      ("leonine-rhyme", "position"),
                      ("mosaic-rhyme", "boundary"),
                      ("historical-rhyme", "realisation"),
                      ("wrenched-rhyme", "stress")):
        un = ST.get(row).unjudged_axes()
        check(f"{row} is refused on {axis}, not judged as perfect rhyme",
              ST.judge(row, M1, M2) is None
              and [ax for ax, _ in un] == [axis], un)
    # The default frame stays unconstrained, so the plain rows still judge.
    check("masculine-rhyme still judges a masculine rhyme",
          ST.judge("masculine-rhyme", M1, M2) is True
          and ST.get("masculine-rhyme").unjudged_axes() == ())
    check("no anchored row is refused for an axis it leaves free",
          all(ST.get(n).unjudged_axes() == () for n, s in
              ST.STRUCTURES.items() if s.kind == "cell" and s.cell[3] is None))


def test_a_caller_that_places_the_words_supplies_the_position():
    print("\nBoris's review of #911 — the census's within-line population and "
          "a group bound at the row's own slot supply the placement")
    # The judge lifts ONLY the axes a caller names, and only those.
    check("internal-rhyme is refused on two bare words",
          ST.judge("internal-rhyme", M1, M2) is None)
    check("...and judged when the caller supplies the position",
          ST.judge("internal-rhyme", M1, M2,
                   supplies={"position"}) is True)
    check("a boundary row stays refused when only the position is supplied",
          ST.judge("mosaic-rhyme", M1, M2,
                   supplies={"position"}) is None
          and [ax for ax, _ in ST.get("mosaic-rhyme").unjudged_axes(
              {"position"})] == ["boundary"])
    check("initial-alliteration judges both ways once placed",
          ST.judge("initial-alliteration", K1, K2,
                   supplies={"position"}) is True
          and ST.judge("initial-alliteration", K1, K3,
                       supplies={"position"}) is False,
          f"{K1}/{K2} and {K1}/{K3}")
    # The grader supplies it only when the group's slots are the row's own.
    from quality import schemes as SC
    R = _reviser()
    lines = [" ".join([K1] + FRAMES[10][1:]),
             " ".join([K2] + FRAMES[11][1:])]
    for slots, want in ((["1.head", "2.head"], "judged"),
                        (["1.T1", "2.T1"], "judged"),
                        ([1, 2], "refused")):
        m = SC.mandate([slots], n_lines=2,
                       structures={"A": "initial-alliteration"})
        rep = R.grade(lines, m)
        judged = [v for v in rep["verdicts"] if v["label"] == "A"]
        refused = [r for r in rep["refusals"] if r.get("cause") == "structure"]
        got = ("judged" if judged and not refused
               else "refused" if refused and not judged else "both")
        check(f"initial-alliteration at {slots}: {want}", got == want,
              [(v["why"]) for v in judged] + [r["reason"][:60] for r in refused])
    # The census measures position rows within a line, and refuses them
    # across line ends, where nothing placed the words but the line end.
    from quality import structure_census as CEN
    from quality import phonology as PH
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "eng_test_census.txt")
        with open(path, "w") as f:
            f.write("--- TITLE: one\n" + _within(12, M1, M2) + "\n"
                    + _within(13, SP3, SP4) + "\n")
        out = CEN.census_file(path, CEN.Memo(PH.get("eng")), language="eng")
    ec = out[("internal-rhyme", "endword-cross")]
    wl = out[("internal-rhyme", "word-within-line")]
    check("census: internal-rhyme is measured within the line",
          wl[1] > 0 and wl[3] < wl[0], wl)
    check("census: ...and refused across line ends", ec[0] == ec[3], ec)


if __name__ == "__main__":
    for fn in (test_the_catalog, test_the_judges, test_cell_uncertainty, test_refusals,
               test_mandate_coordinate, test_grade_routing,
               test_laziness_scope_and_disclosure,
               test_planner_samples_calibrated,
               test_rows_judge_the_axes_they_name,
               test_a_caller_that_places_the_words_supplies_the_position):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("58 structures, one engine, every row a declared question — "
          "and the mandate, the grader and the planner now read the same "
          "catalog")
