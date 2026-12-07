#!/usr/bin/env python3
"""Regressions for the DECLARED RELATION coordinate on a mandate.

Added 2026-08-22 on the owner's ruling that a door admitting two relations
out of a 601-entry world survey is not a palette. A PER-GROUP declared
relation is richer AND stricter, and §4 is the section that proves the
stricter half — a group declaring ASSONANCE is not satisfied by a full rhyme.

~~"The fix is NOT a wider global set: `admits()` answers 'what satisfies ANY
mandate anywhere', so widening it makes every requirement in every song
looser."~~ SUPERSEDED THE SAME DAY, by the owner, and the superseded text
stays visible (doctrine 17). Both halves of that sentence are true and the
conclusion drawn from them was still wrong: looser was the RIGHT direction
for that particular door, because doctrines 3/24 make ASSONANCE and
CONSONANCE real named sonic events and the mandate layer was then saying
those names satisfy nothing — one repository giving two opposite answers
about one pair. MEASURED across the sonnet battery: of 726 flagged mandated
pairs, 355 (48.9%) were typed ASSONANCE or CONSONANCE by this harness's own
band. The default now admits all four; narrowing is the declared move.

Sections:
  1  the vocabulary — derived from NAMED, two granularities, no collisions
  2  the judge — both directions, tradition synonyms, refusal vs no
  3  the mandate learns the coordinate — index alignment, refusals,
     and the both-judges rule
  4  grade() routes a declared group through the named-type engine, the
     default path is byte-identical, and the declaration is STRICTER
  5  POSITION is declared, never assumed (M-34)
  6  the MANDATE-LEVEL relation is the default route — the round trip
     through the store, idempotence under replace(), resolution order,
     and the gate in grade() that has to ask for it
  7  the re-open path carries every coordinate it is not re-declaring —
     the dropped ReturnRule (M-53) and the dropped relations (M-50)
  8  the `schema:` namespace is judged — over the stream, per pair
  9  identity is the schema's own ruling (M-124)
  10 the M-148 gate — every drawable name accepts its canonical answer
     through the grade route, at default AND at declared slots
  16 M-319 — a DECLARED perfect rhyme admits the promoted final (owner
     ruling 2026-10-11, option (b)) at the line end, where the declaration
     promotes, and nowhere else
"""

import functools
import sys
import os
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".."))

from quality import corpus_lines as CL                      # noqa: E402
from quality import rhyme_types as RT                       # noqa: E402
from quality import schema_witnesses as SW                  # noqa: E402
from quality.schemes import mandate, Mandate, NoMandate      # noqa: E402
from quality.revise import Reviser                           # noqa: E402
import lyric_harness as LH                                   # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


_R = Reviser(LH.Lexicon())
_PHON = None

# ---------------------------------------------------------------------------
# THE WORDS AND LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed
# lines)
# ---------------------------------------------------------------------------
# Every word a check judges is the last word of a sung line drawn from the
# song collection, and it arrives with that line: the line is what the grade
# reads. A word is chosen by what CMUdict's own entries say of it
# (`cmu_raw_entries`, the dictionary before any respelling) and, where a
# check needs one reading, by the lexicon giving it one
# (`pronunciation_variants`). It is never chosen by the judge under test.
# A partner is drawn among the lines ending on the words the first word's
# sounds name, so its pool can be a few files (`_partner`).
#
# Each kind below says which sounds make it. The drawn words and lines are
# printed once, with the seed; set LYRIC_DRAW_SEED to draw others. No check
# name holds a drawn word.

RAW = _R.lex.cmu_raw_entries
_LINE = CL.filter_from("4-8", plain=True, is_readable=True)


def _bare(p):
    return p.rstrip("012")


def _is_v(p):
    return p[-1].isdigit()


def _nvow(ph):
    return sum(_is_v(p) for p in ph)


def _vs(ph):
    return [k for k, p in enumerate(ph) if _is_v(p)]


@functools.lru_cache(maxsize=None)
def _one(w):
    """-> the word's one dictionary entry, or None when it has none or
    several."""
    e = RAW.get(w, ())
    return tuple(e[0]) if len(e) == 1 else None


@functools.lru_cache(maxsize=None)
def _settled(w):
    """-> `_one(w)` when the lexicon also gives the word ONE reading (it
    adds readings of its own before R and for a final -er), else None."""
    if _one(w) is None:
        return None
    return _one(w) if len(_R.lex.pronunciation_variants(w)) == 1 else None


@functools.lru_cache(maxsize=None)
def _mono(w):
    """-> (sounds before the vowel, the vowel, sounds after it) of a settled
    one-syllable stressed word, else None."""
    ph = _settled(w)
    if ph is None or _nvow(ph) != 1:
        return None
    i = _vs(ph)[0]
    if ph[i][-1] != "1":
        return None
    return tuple(ph[:i]), _bare(ph[i]), tuple(ph[i + 1:])


def _closed(w):
    """A settled one-syllable word with a consonant before its vowel and
    one after it that is not R."""
    m = _mono(w)
    return m is not None and bool(m[0]) and bool(m[2]) and m[2][0] != "R"


@functools.lru_cache(maxsize=None)
def _last(line):
    ws = CL.words_of(line)
    w = ws[-1] if ws else ""
    return w if (w.isascii() and w.isalpha() and w.islower()
                 and len(w) > 1) else None


@functools.lru_cache(maxsize=None)
def _carrying(line):
    """A line of 4 to 8 words, letters and ordinary punctuation, every word
    in the dictionary, ending on a plain lower-case word."""
    return bool(_LINE(line)) and _last(line) is not None


def _ending(test):
    test = functools.lru_cache(maxsize=None)(test)
    return lambda l: _carrying(l) and test(_last(l))


def _drawn(tag, test, min_files=CL.MIN_FILES):
    """-> (line, its last word): a line drawn among the carrying lines whose
    last word passes `test`."""
    d = CL.draw(1, "mandate-relation/" + tag, _ending(test),
                min_files=min_files)[0]
    return d["line"], d["last_word"]


def _partner(tag, test):
    """-> `_drawn` for a word whose test names a word drawn before it. Its
    pool is that word's partners, which can be few, so it passes a floor of
    one file; the word it partners keeps the floor its own draw states."""
    return _drawn(tag, test, min_files=1)


@functools.lru_cache(maxsize=1)
def _end_words():
    return frozenset(_last(l) for kept in CL.pool(_carrying).values()
                     for l in kept)


def _index(key):
    out = {}
    for w in _end_words():
        k = key(w)
        if k is not None:
            out.setdefault(k, set()).add(w)
    return out


@functools.lru_cache(maxsize=1)
def _by_rime():
    return _index(lambda w: _mono(w)[1:] if _mono(w) else None)


@functools.lru_cache(maxsize=1)
def _by_sound():
    return _index(_settled)


@functools.lru_cache(maxsize=1)
def _by_entry():
    return _index(_one)


def _rhymes(w):
    """-> the settled one-syllable words that sound as `w` does from the
    vowel on, with other sounds before it."""
    m = _mono(w)
    return () if not m else tuple(sorted(
        x for x in _by_rime().get(m[1:], ()) if _mono(x)[0] != m[0]))


def _homophones(w):
    """-> the other settled words with the very sounds of `w`."""
    return () if not _settled(w) else tuple(sorted(
        x for x in _by_sound().get(_settled(w), ()) if x != w))


@functools.lru_cache(maxsize=None)
def _fem(w):
    """-> (sounds before the first vowel, the sounds from it on) of a
    settled two-syllable word stressed on its first, else None."""
    ph = _settled(w)
    if ph is None or _nvow(ph) != 2:
        return None
    v = _vs(ph)
    if ph[v[0]][-1] != "1" or ph[v[1]][-1] != "0":
        return None
    return tuple(ph[:v[0]]), tuple(_bare(p) for p in ph[v[0]:])


@functools.lru_cache(maxsize=1)
def _by_fem():
    return _index(lambda w: _fem(w)[1] if _fem(w) else None)


def _fem_rhymes(w):
    f = _fem(w)
    return () if not f else tuple(sorted(
        x for x in _by_fem().get(f[1], ()) if _fem(x)[0] != f[0]))


def _count_split(w):
    """-> the one-entry words that sound as one of `w`'s entries, when
    `w`'s entries disagree on the syllable count."""
    es = RAW.get(w, ())
    if len(es) < 2 or len({_nvow(e) for e in es}) < 2:
        return ()
    return tuple(sorted(x for e in es
                        for x in _by_entry().get(tuple(e), ()) if x != w))


@functools.lru_cache(maxsize=1)
def _by_coda():
    """{closing consonants: {vowel: words}} over settled one-syllable
    words that close on a consonant."""
    out = {}
    for w in _end_words():
        m = _mono(w)
        if m and m[2]:
            out.setdefault(m[2], {}).setdefault(m[1], set()).add(w)
    return out


def _same_closing(w):
    """-> settled one-syllable words closing on `w`'s consonants after
    another vowel."""
    m = _mono(w)
    if not m or not m[2]:
        return ()
    return tuple(sorted(x for v, ws in _by_coda().get(m[2], {}).items()
                        if v != m[1] for x in ws))


@functools.lru_cache(maxsize=None)
def _near_closing(w):
    """-> settled one-syllable words that close on `w`'s LAST consonant
    after another vowel, but not on the same consonants."""
    m = _mono(w)
    if not m or not m[2]:
        return ()
    return tuple(sorted(
        x for c, by_v in _by_coda().items()
        if c != m[2] and c[-1] == m[2][-1]
        for v, ws in by_v.items() if v != m[1] for x in ws))


def _closings(w):
    """-> the closing consonants of each entry of a word whose entries are
    all one syllable, else None."""
    es = RAW.get(w, ())
    if not es or any(_nvow(e) != 1 for e in es):
        return None
    return {tuple(e[_vs(e)[0] + 1:]) for e in es}


def _vowels(w):
    return {_bare(p) for e in RAW.get(w, ()) for p in e if _is_v(p)}


@functools.lru_cache(maxsize=None)
def _sounds(w):
    return frozenset(_bare(p) for e in RAW.get(w, ()) for p in e)


def _nothing(a, b):
    """True when two different words share no sound at all in any entry,
    do not end on the same two letters, and `b` is a settled one-syllable
    word closed by a consonant (two open syllables agree on an empty
    closing, which `consonance` counts)."""
    return (a != b and bool(_sounds(a)) and bool(_sounds(b))
            and not (_sounds(a) & _sounds(b)) and a[-2:] != b[-2:]
            and _mono(b) is not None and bool(_mono(b)[2]))


@functools.lru_cache(maxsize=None)
def _toks(line):
    """-> the line's words in lower case when it is a carrying line whose
    every chunk is letters with ordinary punctuation after it, so the
    reader's token k is chunk k; else None."""
    if not _carrying(line):
        return None
    out = []
    for c in line.split():
        w = c.rstrip(",.;:!?")
        if not (w.isascii() and w.isalpha()):
            return None
        out.append(w.lower())
    return tuple(out)


def _held_line(tag, at, min_files=CL.MIN_FILES):
    """-> (line, k): a drawn line and the 0-based word `at(words)` names in
    it. The slot of that word is `T{k + 1}`."""
    at = functools.lru_cache(maxsize=None)(at)
    d = CL.draw(1, "mandate-relation/" + tag,
                lambda l: _toks(l) is not None and at(_toks(l)) is not None,
                min_files=min_files)[0]
    return d["line"], at(_toks(d["line"]))


def _inside(test):
    """-> at(words): the first word, neither first nor last, that passes."""
    return lambda t: next((k for k in range(1, len(t) - 1) if test(t[k])),
                          None)


def _toks_n(line):
    """-> the reader's own tokens of a line (its last slot is their count)."""
    return LH.line_tokens(line)


def _line_vowels(t):
    return frozenset(p for w in t for p in _sounds(w) if p[0] in "AEIOU")


_DECL = LH.Declaration()


@functools.lru_cache(maxsize=None)
def _coarse_admits(a, b):
    """True when the scalar scorer admits the two words in a coarse relation
    under any of their readings (`lyric_harness.score`, `admits_decl`). It
    is the PREMISE of section 14, whose subject is the registry route."""
    return any(LH.admits_decl(LH.score(x, y, _DECL, a, b), _DECL)
               for x in LH.line_anchors(_R.lex, a)[0]
               for y in LH.line_anchors(_R.lex, b)[0])


@functools.lru_cache(maxsize=1)
def _by_frame():
    out = {}
    for w in _end_words():
        m = _mono(w)
        if m and m[0] and m[2]:
            out.setdefault((m[0], m[2]), {}).setdefault(m[1], set()).add(w)
    return out


@functools.lru_cache(maxsize=None)
def _frame_partners(w):
    """-> settled one-syllable words with `w`'s consonants round another
    vowel, that the scalar scorer admits in no coarse relation with `w`."""
    m = _mono(w)
    if not m or not m[0] or not m[2]:
        return ()
    return tuple(sorted(
        x for v, ws in _by_frame().get((m[0], m[2]), {}).items()
        if v != m[1] for x in ws if not _coarse_admits(w, x)))


@functools.lru_cache(maxsize=1)
def _heads_and_tails():
    heads, tails = {}, {}
    for kept in CL.pool(lambda l: _toks(l) is not None).values():
        for l in kept:
            t = _toks(l)
            heads.setdefault(t[0], set()).add(l)
            tails.setdefault(t[-1], set()).add(l)
    return heads, tails


@functools.lru_cache(maxsize=None)
def _rimes(w):
    """-> for every entry of `w`, its sounds from the last vowel on and
    from the last stressed vowel on (stress marks dropped): every ending a
    rhyme of the word could be heard on. Empty when it has no entry."""
    out = set()
    for e in RAW.get(w, ()):
        v = _vs(e)
        if not v:
            continue
        out.add(tuple(_bare(p) for p in e[v[-1]:]))
        st = [k for k in v if e[k][-1] in "12"]
        if st:
            out.add(tuple(_bare(p) for p in e[st[-1]:]))
    return frozenset(out)


@functools.lru_cache(maxsize=None)
def _iy_final(w, stress):
    """-> the consonant before the final IY of a one-entry word of three or
    more syllables, when that IY carries `stress` ("0" or "2") and a vowel
    other than ER stands before the consonant: the word's last syllable is
    that consonant and IY, however the word is divided."""
    ph = _one(w)
    if not ph or _nvow(ph) < 3 or ph[-1] != "IY" + stress:
        return None
    if _is_v(ph[-2]) or not _is_v(ph[-3]) or _bare(ph[-3]) == "ER":
        return None
    return ph[-2]


@functools.lru_cache(maxsize=None)
def _held(w):
    """True when a settled `_iy_final(w, "0")` word has one primary stress,
    not on IY, closed by a nasal or L with another consonant after it: its
    stressed syllable keeps a closing consonant however it is divided."""
    ph = _settled(w)
    if not ph or _iy_final(w, "0") is None:
        return False
    p = [k for k in _vs(ph) if ph[k][-1] == "1"]
    if len(p) != 1 or _bare(ph[p[0]]) == "IY" or p[0] + 2 >= len(ph):
        return False
    return ph[p[0] + 1] in ("M", "N", "NG", "L") and not _is_v(ph[p[0] + 2])


@functools.lru_cache(maxsize=1)
def _iy_index():
    out = {"0": {}, "2": {}, "held": {}}
    for w in _end_words():
        for s in "02":
            c = _iy_final(w, s)
            if c:
                out[s].setdefault(c, set()).add(w)
        if _held(w):
            out["held"].setdefault(_iy_final(w, "0"), set()).add(w)
    return out


def _last_cons(w):
    ph = _one(w)
    return None if not ph or len(ph) < 2 or _is_v(ph[-2]) else ph[-2]


def _before_stress(w):
    """-> the consonant just before the primary-stressed vowel of a
    one-entry word, or None when a vowel or nothing stands there."""
    ph = _one(w)
    k = next((i for i in _vs(ph) if ph[i][-1] == "1"), None) if ph else None
    return ph[k - 1] if k and not _is_v(ph[k - 1]) else None


def _open_iy(w):
    """A one-entry, one-syllable word of three letters or more ending on a
    stressed IY, with a consonant before it."""
    ph = _one(w)
    return (bool(ph) and _nvow(ph) == 1 and ph[-1] == "IY1" and len(ph) >= 2
            and len(w) > 2)


@functools.lru_cache(maxsize=None)
def _cluster(ph):
    """-> (stressed vowel, the consonants after it up to the next vowel or
    the end) of an entry stressed once, on its first vowel; else None."""
    v = _vs(ph)
    if not v or ph[v[0]][-1] != "1" or any(ph[k][-1] != "0" for k in v[1:]):
        return None
    return _bare(ph[v[0]]), tuple(ph[v[0] + 1:v[1] if len(v) > 1 else len(ph)])


@functools.lru_cache(maxsize=1)
def _longer():
    out = {}
    for w in _end_words():
        ph = _settled(w)
        if ph and _nvow(ph) == 2 and _cluster(ph) and _cluster(ph)[1]:
            out.setdefault(_cluster(ph)[0], []).append(w)
    return out


def _runs_on(w):
    """-> settled two-syllable words, stressed on the first, whose stressed
    vowel is `w`'s and whose consonants after it begin with `w`'s closing
    ones and go on."""
    m = _mono(w)
    if not m or not m[2]:
        return ()
    n = len(m[2])
    return tuple(sorted(
        x for x in _longer().get(m[1], ())
        if _cluster(_settled(x))[1][:n] == m[2]
        and len(_cluster(_settled(x))[1]) > n))


def _split_cluster(w):
    """-> (vowel, first consonant after it) when `w` has two or more
    entries of two or more syllables, each stressed once on its first
    vowel, that share that vowel and the first consonant after it and
    disagree on the consonants that follow."""
    es = [tuple(e) for e in RAW.get(w, ())]
    if len(es) < 2 or any(_nvow(e) < 2 for e in es):
        return None
    cs = [_cluster(e) for e in es]
    if any(c is None or not c[1] for c in cs):
        return None
    if (len({c[0] for c in cs}) != 1 or len({c[1][0] for c in cs}) != 1
            or len({c[1] for c in cs}) < 2):
        return None
    return cs[0][0], cs[0][1][0]


#: The floor for the kinds of word the collection holds in fewer than
#: `CL.MIN_FILES` files (the count beside each is what was measured on
#: 6 Dec 2026). The pool is then every file that has one.
_FEW = 1


def _draw():
    D = types.SimpleNamespace()
    heads, tails = _heads_and_tails()

    # MASC, MASC2: two one-syllable perfect rhymes on different rimes. Each
    # word is `_closed`; the two of a pair differ before the vowel, so the
    # pair is a masculine rhyme and not a rime riche.
    la, a = _drawn("masculine", lambda w: _closed(w) and any(
        _closed(x) for x in _rhymes(w)))
    lb, b = _partner("masculine_2",
                     lambda w: _closed(w) and w in _rhymes(a))
    D.masc = (la, lb, a, b)
    lc, c = _drawn("masculine_b", lambda w: (
        _closed(w) and _mono(w)[1:] != _mono(a)[1:]
        and any(_closed(x) for x in _rhymes(w))))
    ld, d = _partner("masculine_b2",
                     lambda w: _closed(w) and w in _rhymes(c))
    D.masc2 = (lc, ld, c, d)

    # FEM: a two-syllable rhyme stressed on the first syllable.
    lf, f = _drawn("feminine",
                   lambda w: _fem(w) is not None and bool(_fem_rhymes(w)))
    lf2, f2 = _partner("feminine_2", lambda w: w in _fem_rhymes(f))
    D.fem = (f, f2)

    # HOM, HOMS: one-syllable words with the very same sounds, spelled
    # otherwise. Five pairs, no word twice.
    used, homs = set(), []
    for i in range(5):
        lx, x = _drawn(f"homophone_{i}", lambda w: (
            _mono(w) is not None and bool(_homophones(w)) and w not in used
            and not (set(_homophones(w)) & used)))
        ly, y = _partner(f"homophone_{i}_2", lambda w: w in _homophones(x))
        used |= {x, y}
        homs.append((lx, ly, x, y))
    D.hom, D.homs = homs[0], [h[2:] for h in homs[1:]]

    # HOM2: two two-syllable homophones and a rhyme of theirs that begins
    # otherwise.
    _, h1 = _drawn("homophone_two", lambda w: (
        _fem(w) is not None and bool(_homophones(w))
        and bool(_fem_rhymes(w))))
    _, h2 = _partner("homophone_two_2", lambda w: w in _homophones(h1))
    _, h3 = _partner("homophone_two_3", lambda w: w in _fem_rhymes(h1))
    D.hom2 = (h1, h2, h3)

    # SPLIT: a word whose entries disagree on the syllable count, and a
    # one-entry word that sounds as one of them (21 files).
    _, x = _drawn("count_split", lambda w: bool(_count_split(w)),
                  min_files=_FEW)
    _, y = _partner("count_split_2", lambda w: w in _count_split(x))
    D.split = (x, y)

    # SK: four pairs of one-syllable words closing on the same consonants
    # after different vowels, each pair on other consonants.
    D.sk, seen = [], set()
    for i in range(4):
        l1, x = _drawn(f"closing_{i}", lambda w: (
            bool(_same_closing(w)) and _mono(w)[2] not in seen))
        l2, y = _partner(f"closing_{i}_2", lambda w: w in _same_closing(x))
        seen.add(_mono(x)[2])
        D.sk.append((l1, l2, x, y))

    # SK_READINGS: a word with several one-syllable entries that close on
    # different consonants, against a settled word closing on one of them
    # after a vowel none of its entries has.
    def several(w):
        cs = _closings(w)
        return cs is not None and len(cs) > 1 and any(
            _mono(x)[1] not in _vowels(w)
            for c in cs if c for ws in _by_coda().get(c, {}).values()
            for x in ws)
    l2, y = _drawn("closing_readings", several)
    l1, x = _partner("closing_readings_2", lambda w: (
        _mono(w) is not None and bool(_mono(w)[2])
        and _mono(w)[2] in _closings(y) and _mono(w)[1] not in _vowels(y)))
    D.sk_readings = (l1, l2, x, y)

    # SK_OTHER: two closed one-syllable words on different vowels whose
    # closings end alike and are not the same.
    l1, x = _drawn("closing_other", lambda w: bool(_near_closing(w)))
    l2, y = _partner("closing_other_2", lambda w: w in _near_closing(x))
    D.sk_other = (l1, l2, x, y)

    # SK_OPEN: two open one-syllable words on different vowels.
    l1, x = _drawn("open", lambda w: _mono(w) is not None and not _mono(w)[2])
    l2, y = _partner("open_2", lambda w: (
        _mono(w) is not None and not _mono(w)[2]
        and _mono(w)[1] != _mono(x)[1]))
    D.sk_open = (l1, l2, x, y)

    # SK_TOKEN: a line holding, inside it, a word that has `_same_closing`
    # partners, with a closed one-syllable word of another closing just
    # before it; and a line ending on one of those partners.
    def closing_at(t):
        for k in range(1, len(t) - 1):
            n = _mono(t[k - 1])
            if (_same_closing(t[k]) and n and n[2]
                    and n[2] != _mono(t[k])[2]):
                return k
        return None
    l1, k = _held_line("closing_token", closing_at)
    x, n = _toks(l1)[k], _toks(l1)[k - 1]
    l2, y = _partner("closing_token_2",
                     lambda w: w in _same_closing(x) and w != n)
    D.sk_token = (l1, l2, k)

    # RHYME_TOKEN: a line holding a `_closed` word inside it, and a line
    # ending on a rhyme of that word.
    rhymed = _inside(lambda w: _closed(w) and any(
        _closed(x) for x in _rhymes(w)))
    l1, k = _held_line("rhyme_token", rhymed)
    x = _toks(l1)[k]
    l2, _ = _partner("rhyme_token_2",
                     lambda w: _closed(w) and w in _rhymes(x))
    D.rhyme_token = (l1, l2, k)

    # RHYME_INSIDE: two lines that rhyme INSIDE (a `_closed` word in each,
    # neither first nor last) and whose last words are `_nothing` to each
    # other. Thirty first lines are drawn; the first with a second line in
    # the collection is used, and the ones passed over are counted.
    D.rhyme_inside, passed = None, 0
    for cand in CL.lines(30, "mandate-relation/rhyme_inside",
                         lambda l: _toks(l) is not None
                         and rhymed(_toks(l)) is not None):
        t1 = _toks(cand)
        x, e1 = t1[rhymed(t1)], t1[-1]

        def second(t):
            if not _nothing(e1, t[-1]):
                return None
            return next((j for j in range(1, len(t) - 1)
                         if _closed(t[j]) and t[j] in _rhymes(x)), None)
        try:
            l3, j = _held_line("rhyme_inside_2", second, min_files=1)
        except CL.PoolTooSmall:
            passed += 1
            continue
        D.rhyme_inside = (cand, l3)
        break
    D.rhyme_inside_passed = passed
    if D.rhyme_inside is None:
        raise SystemExit(f"draw seed {CL.seed()}: none of 30 drawn lines "
                         f"has a line that rhymes inside it and ends apart")

    # REFRAIN: three different lines ending on one word, whose words before
    # it share no ending sound: not the sounds from the last stressed vowel
    # on, nor those from the last vowel on, in any entry (`_rimes`; the
    # relation read before a refrain also hears an unstressed last
    # syllable). The first line is said twice. Thirty first lines are
    # drawn; the first with two more lines in the collection is used.
    D.refrain, passed = None, 0
    for l1 in CL.lines(30, "mandate-relation/refrain", lambda l: (
            _toks(l) is not None and bool(_rimes(_toks(l)[-2]))
            and len(tails.get(_toks(l)[-1], ())) >= 3)):
        rad, heard = [l1], set(_rimes(_toks(l1)[-2]))
        try:
            for i in (2, 3):
                nxt = CL.lines(
                    1, f"mandate-relation/refrain_{i}", lambda l: (
                        _toks(l) is not None
                        and _toks(l)[-1] == _toks(l1)[-1]
                        and bool(_rimes(_toks(l)[-2]))
                        and not (_rimes(_toks(l)[-2]) & heard)),
                    min_files=1)[0]
                rad.append(nxt)
                heard |= _rimes(_toks(nxt)[-2])
        except CL.PoolTooSmall:
            passed += 1
            continue
        D.refrain = [rad[0], rad[1], rad[0], rad[2]]
        break
    D.refrain_passed = passed
    if D.refrain is None:
        raise SystemExit(f"draw seed {CL.seed()}: none of 30 drawn lines "
                         f"has two more lines ending on its last word")

    # OPENING: three lines that open on one word and end on three.
    l1 = CL.lines(1, "mandate-relation/opening", lambda l: (
        _toks(l) is not None and len(heads.get(_toks(l)[0], ())) >= 3))[0]
    D.opening = [l1]
    for i in (2, 3):
        D.opening.append(CL.lines(
            1, f"mandate-relation/opening_{i}", lambda l: (
                _toks(l) is not None and _toks(l)[0] == _toks(l1)[0]
                and _toks(l)[-1] not in {_toks(x)[-1] for x in D.opening}),
            min_files=1)[0])

    # FRAME: two one-syllable words with the same consonants round
    # different vowels, that the scalar scorer admits in no coarse relation.
    l1, x = _drawn("frame", lambda w: bool(_frame_partners(w)))
    l2, y = _partner("frame_2", lambda w: w in _frame_partners(x))
    D.frame = (l1, l2)

    # SAME_TOKEN: a short first line (five words at most, four vowels at
    # most) holding a `_closed` word inside it, on a vowel its opening word
    # does not have; a second, different line holding that word inside it;
    # and a control line that OPENS on the first line's opening word,
    # shares no vowel with the first line after that, and holds, inside it,
    # a word `_nothing` to the first word. The shared opening is a relation
    # between the two lines that does not touch the bound words, so a grade
    # that stopped reading the bound words would pass the control. Nothing
    # else is shared, because a relation read over a run of words can cover
    # two bound words that share nothing. Thirty first lines are drawn; the
    # first with both other lines in the collection is used.
    def first_line(t):
        if (len(t) > 5 or not all(_sounds(w) for w in t)
                or len(_line_vowels(t)) > 4):
            return None
        k = _inside(_closed)(t)
        return None if k is None or _vowels(t[k]) & _vowels(t[0]) else k
    D.same_token, passed = None, 0
    for cand in CL.lines(30, "mandate-relation/same_token",
                         lambda l: _toks(l) is not None
                         and first_line(_toks(l)) is not None):
        t1 = _toks(cand)
        k = first_line(t1)
        x, v1 = t1[k], _line_vowels(t1)

        def control(t):
            if (t[0] != t1[0] or not all(_sounds(w) for w in t)
                    or _line_vowels(t[1:]) & v1):
                return None
            return _inside(lambda w: _nothing(x, w))(t)
        try:
            l2, j = _held_line("same_token_2", lambda t: (
                None if t == t1 else next(
                    (n for n in range(1, len(t) - 1) if t[n] == x), None)),
                min_files=1)
            l3, i = _held_line("other_token", control, min_files=1)
        except CL.PoolTooSmall:
            passed += 1
            continue
        D.same_token = (cand, l2, l3, k, j, i)
        break
    D.same_token_passed = passed
    if D.same_token is None:
        raise SystemExit(f"draw seed {CL.seed()}: none of 30 drawn lines "
                         f"has its second line and its control line")

    # THE PROMOTED FINAL (section 16). `_iy_final` words: P2 and Q2 end on
    # a SECONDARY-stressed IY after different consonants (32 files); A0, B0
    # and C0 end on an UNSTRESSED IY. A0 and C0 follow P2's consonant, so
    # those three end alike; B0 follows a third consonant. C0 is `_held`;
    # A0's main stress is not on IY. SEA is `_open_iy`; DEG ends on a
    # stressed IY after two or more syllables (16 files); neither ends on a
    # consonant any other of the seven has before its IY, and SEA does not
    # begin its vowel on the consonant A0's stressed vowel follows (the two
    # would then agree where pararhyme asks them to).
    ix = _iy_index()

    def leads(w):
        c = _iy_final(w, "2")
        return (bool(c) and bool(ix["held"].get(c))
                and len(ix["0"].get(c, ())) >= 3)
    lp, p2 = _drawn("final_secondary", leads, min_files=_FEW)
    cx = _iy_final(p2, "2")
    lc0, c0 = _partner("final_unstressed_held",
                       lambda w: _held(w) and _iy_final(w, "0") == cx)
    la0, a0 = _partner("final_unstressed", lambda w: (
        _iy_final(w, "0") == cx and w != c0
        and all(_bare(_one(w)[k]) != "IY" for k in _vs(_one(w))
                if _one(w)[k][-1] == "1")))
    lq, q2 = _partner("final_secondary_2",
                      lambda w: _iy_final(w, "2") not in (None, cx))
    cy = _iy_final(q2, "2")
    lb0, b0 = _drawn("final_unstressed_3",
                     lambda w: _iy_final(w, "0") not in (None, cx, cy))
    cz = _iy_final(b0, "0")
    ls, sea = _drawn("open_final", lambda w: (
        _open_iy(w) and _last_cons(w) not in (cx, cy, cz, _before_stress(a0))))
    ldg, deg = _drawn("stressed_final", lambda w: (
        bool(_one(w)) and _nvow(_one(w)) >= 2 and _one(w)[-1] == "IY1"
        and _last_cons(w) not in (None, cx, cy, cz, _last_cons(sea))),
        min_files=_FEW)
    D.iy = dict(SEA=(ls, sea), P2=(lp, p2), Q2=(lq, q2), A0=(la0, a0),
                B0=(lb0, b0), C0=(lc0, c0), DEG=(ldg, deg))
    # HIT: a closed one-syllable word on another vowel than IY. LATE: a word
    # of three or more syllables whose last vowel is a secondary stress,
    # after its primary, and is not IY.
    D.hit = _drawn("closed_other", lambda w: (
        _mono(w) is not None and bool(_mono(w)[2]) and _mono(w)[1] != "IY"))

    def late(w):
        ph = _one(w)
        if not ph or _nvow(ph) < 3:
            return False
        v = _vs(ph)
        return (ph[v[-1]][-1] == "2" and _bare(ph[v[-1]]) != "IY"
                and any(ph[k][-1] == "1" for k in v[:-1]))
    D.late = _drawn("late_secondary", late)
    # INSIDE0: a line holding, inside it, an unstressed-IY word that also
    # ends a line (that line is drawn too). INSIDE2: a line holding a
    # secondary-IY word inside it (17 files).
    sc = _last_cons(sea)
    l0, k0 = _held_line("final_unstressed_inside", _inside(lambda w: (
        _iy_final(w, "0") not in (None, sc) and w in _end_words())))
    le0, _ = _partner("final_unstressed_inside_end",
                      lambda w: w == _toks(l0)[k0])
    l2, k2 = _held_line("final_secondary_inside", _inside(
        lambda w: _iy_final(w, "2") not in (None, sc)), min_files=_FEW)
    D.iy_inside = (l0, k0, le0, l2, k2)

    # THE ASSIGNED-TYPE SECTION. TREE: another `_open_iy` word beginning
    # otherwise than SEA. SEA_AGAIN: another line ending on SEA. ASH: a
    # word `_nothing` to SEA.
    lt, _ = _partner("open_final_2", lambda w: (
        _open_iy(w) and w != sea and _one(w)[:-1] != _one(sea)[:-1]))
    again = CL.lines(1, "mandate-relation/open_final_again", lambda l: (
        _carrying(l) and _last(l) == sea and l != ls), min_files=1)[0]
    lash, _ = _drawn("nothing", lambda w: _nothing(sea, w))
    D.assigned = (lt, again, lash)

    # SEMIRHYME'S OTHER EXAMPLES (section 13). GROW: an open one-syllable
    # word and the same word with -ing, a line ending on each. HUM: a word
    # closing on one consonant and a `_runs_on` word. ENTER: a
    # `_split_cluster` word and a closed one-syllable word on its vowel
    # whose closing begins on its first consonant.
    def grows(w):
        m = _mono(w)
        return (bool(m) and not m[2] and w + "ing" in _end_words()
                and _settled(w + "ing") == _settled(w) + ("IH0", "NG"))
    l1, g = _drawn("open_ing", grows)
    l2, _ = _partner("open_ing_2", lambda w: w == g + "ing")
    D.grow = (l1, l2)
    l1, h = _drawn("runs_on", lambda w: (
        bool(_runs_on(w)) and len(_mono(w)[2]) == 1))
    l2, _ = _partner("runs_on_2", lambda w: w in _runs_on(h))
    D.hum = (l1, l2)

    def answers(w, sc_):
        m = _mono(w)
        return (m is not None and m[1] == sc_[0] and bool(m[2])
                and m[2][0] == sc_[1])
    l2, e = _drawn("split_cluster", lambda w: (
        _split_cluster(w) is not None
        and any(answers(x, _split_cluster(w)) for x in _end_words())))
    l1, _ = _partner("split_cluster_2",
                     lambda w: answers(w, _split_cluster(e)))
    D.enter = (l1, l2)

    # Two strings of letters no dictionary reads.
    D.unread = (CL.nonword("mandate-relation/unread"),
                CL.nonword("mandate-relation/unread_2"))
    return D


D = _draw()
print(f"drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others):")
for _k, _v in vars(D).items():
    print(f"  {_k}: {_v}")

# One pair a declaration can be right or wrong about: a masculine rhyme
# and NOT a feminine one (MASC above).
LINES = [D.masc[0], D.masc[1]]
MA, MB = D.masc[2], D.masc[3]


def _phon():
    global _PHON
    if _PHON is None:
        from quality import phonology as PH
        _PHON = PH.get("eng")
    return _PHON


def _why(**kw):
    """-> grade()'s `why` for the single pair, or None when satisfied."""
    g = _R.grade(LINES, mandate("AA", **kw))
    if g.get("refusals"):
        return "REFUSED: " + g["refusals"][0]["reason"]
    v = g["verdicts"][0] if g.get("verdicts") else None
    return (v or {}).get("why")


def test_vocabulary():
    print("\n1. the declarable vocabulary")
    v = RT.relation_vocabulary()
    check("the coarse classes are declarable",
          all(v.get(n) == "class" for n in RT.CLASS_RELATIONS),
          list(RT.CLASS_RELATIONS))
    named = {k for k, kind in v.items() if kind == "named"}
    check("the named types are DERIVED from NAMED, not re-typed — every "
          "synonym in every cell is declarable",
          named == {n for names in RT.NAMED.values() for n in names},
          "%d named" % len(named))
    check("a tradition's own word resolves to the same cell as the "
          "English one — `qafiya` and `masculine rhyme` are one question",
          "qafiya" in named and "masculine rhyme" in named)
    check("no name is both a coarse class and a named cell — one "
          "declaration cannot mean two things",
          RT.relation_collisions() == (), RT.relation_collisions())
    check("resolution is case-insensitive across the tables, which spell "
          "themselves differently",
          RT.resolve_relation("rhyme")[0] == "RHYME"
          and RT.resolve_relation("QAFIYA")[0] == "qafiya")

    # THE NAMESPACES — owner's ruling 2026-08-22 on M-37.
    check("three namespaces are declared", RT.NAMESPACES ==
          ("class", "type", "schema"), RT.NAMESPACES)
    amb = RT.relation_ambiguities()
    check("26 names are in more than one namespace, and every one of them is "
          "(schema, type) — the classes escape only because they are spelled "
          "in capitals, which is a finding and not a reassurance",
          len(amb) == 26 and set(amb.values()) == {("schema", "type")},
          (len(amb), sorted(set(amb.values()))))
    for bare in ("assonance", "syllabic rhyme", "consonance"):
        try:
            RT.resolve_relation(bare)
            check("bare %r refuses" % bare, False, "it resolved")
        except RT.RelationRefused as e:
            check("a bare name in two namespaces REFUSES and prints both "
                  "prefixed forms — picking one would make a mandate mean "
                  "whichever table was consulted first (%r)" % bare,
                  "namespaces" in str(e) and "type:" in str(e)
                  and "schema:" in str(e))
    check("an explicit prefix is unambiguous in every namespace",
          RT.resolve_relation("type:assonance") == ("assonance", "named")
          and RT.resolve_relation("schema:assonance") == ("assonance", "schema")
          and RT.resolve_relation("class:ASSONANCE") == ("ASSONANCE", "class"))
    check("...and the 51 schema-only and 54 type-only names still resolve "
          "BARE, so namespacing costs nothing where nothing is ambiguous",
          RT.resolve_relation("perfect rhyme")[1] == "schema"
          and RT.resolve_relation("qafiya")[1] == "named")
    check("EXACT match is tried across all three before any case-insensitive "
          "pass, so `ASSONANCE` stays the class while `assonance` refuses — "
          "the two are one shift key apart and must not silently swap",
          RT.resolve_relation("ASSONANCE") == ("ASSONANCE", "class"))
    try:
        RT.resolve_relation("nosuchns:qafiya")
        check("an undeclared namespace refuses", False, "it resolved")
    except RT.RelationRefused as e:
        check("an undeclared namespace refuses against the declared list",
              "declared namespaces" in str(e))
    try:
        RT.satisfies_relation("schema:perfect rhyme", "RHYME", MA, MB,
                              _phon(), position="end")
        check("the schema namespace refuses at the JUDGE", False, "it answered")
    except RT.RelationRefused as e:
        check("a `schema:` name is declarable but NOT judgeable yet — a "
              "RelationSchema is evaluated over a whole stream, and routing "
              "it is gated on the null sweep, so it refuses rather than "
              "grading as something else", "schema" in str(e))
    try:
        RT.resolve_relation("no such relation")
        check("an unknown name REFUSES", False, "it resolved")
    except RT.RelationRefused as e:
        check("an unknown name REFUSES rather than falling back to the "
              "default — a relation that does not exist, graded as the "
              "default, is a silently different question (doctrine 20)",
              "not a declarable relation" in str(e))


def test_judge():
    print("\n2. the judge, in both directions")
    p = _phon()
    check("a coarse class is answered from the score alone — no "
          "classify_pair, no phonology needed",
          RT.satisfies_relation("RHYME", "RHYME") is True
          and RT.satisfies_relation("ASSONANCE", "RHYME") is False)
    check("a named type SATISFIES when the pair stands in it",
          RT.satisfies_relation("masculine rhyme", "RHYME", MA, MB,
                                p, position="end") is True, (MA, MB))
    check("...and its tradition synonym gives the same answer, because "
          "they name one cell",
          RT.satisfies_relation("qafiya", "RHYME", MA, MB,
                                p, position="end") is True)
    check("a named type REFUSES the pair when it does not stand in it — "
          "the classifier can say no, so it is not an instrument that "
          "only ever says yes (doctrine 94)",
          RT.satisfies_relation("feminine rhyme", "RHYME", MA, MB,
                                p, position="end") is False)
    check("...and says yes to a pair that DOES stand in it",
          RT.satisfies_relation("feminine rhyme", "RHYME", D.fem[0],
                                D.fem[1], p, position="end") is True, D.fem)
    unread = RT.satisfies_relation("masculine rhyme", "RHYME", D.unread[0],
                                   MB, p, position="end")
    check("an unreadable member is None — a REFUSAL, never a no. Reading "
          "it as False charges the writer for a word the engine cannot "
          "pronounce (doctrine 79)", unread is None, repr(unread))


def test_mandate_coordinate():
    print("\n3. the mandate learns the coordinate")
    check("absence means DEFAULT, and the default is \"\" rather than an "
          "invented name — the default is the coarse admit SET, which is "
          "not a row in this vocabulary",
          mandate("ABAB").relation_of(0) == "")
    m = mandate("ABAB", relations={"A": "qafiya"})
    check("a declaration lands on the group its LABEL names, STORED "
          "NAMESPACED so it re-resolves to the same judge (M-49)",
          (m.relation_of(0), m.relation_of(1)) == ("type:qafiya", ""))
    check("a short tuple reads as default for the tail, so widening a "
          "mandate by one group shifts nothing (doctrine 66)",
          Mandate(n_lines=4, groups=((1, 3), (2, 4)), labels=("A", "B"),
                  relations=("type:qafiya",)).relation_of(1) == "")
    for bad, why in (({"A": "not a relation"}, "an unknown name"),
                     ({"Z": "qafiya"}, "a label naming no group"),
                     ({7: "qafiya"}, "an index outside the mandate")):
        try:
            mandate("ABAB", relations=bad)
            check("%s refuses" % why, False, "it was accepted")
        except NoMandate:
            check("%s refuses IN THE MANDATE LAYER'S OWN TYPE, so every "
                  "CLI surface turns it into REFUSED at exit 2" % why, True)
    both = mandate("ABAB", relations={"A": "qafiya"},
                   structures={"A": "perfect-rhyme"})
    check("a group may declare BOTH a structure and a relation — a pair "
          "stands in many relations at once, so both demands are carried "
          "and `grade()` requires each",
          both.relations[0] == "type:qafiya"
          and both.structures[0] == "perfect-rhyme",
          (both.relations, both.structures))
    many = mandate("ABAB", relations={"A": ["ASSONANCE", "schema:pararhyme"]})
    check("...and one group may require SEVERAL relations of a pair "
          "(`relations_of` lists every one)",
          many.relations_of(0) == ("class:ASSONANCE", "schema:pararhyme")
          and many.relations_of(1) == (), many.relations)
    ok = mandate("ABAB", relations={"A": "qafiya"},
                 structures={"B": "perfect-rhyme"})
    check("...but the two coordinates coexist on DIFFERENT groups, which "
          "is the whole point of them being per-group",
          ok.relations[0] == "type:qafiya"
          and ok.structures[1] == "perfect-rhyme")


def test_grade_routing():
    print("\n4. grade() routes a declared group, and the declaration BINDS")
    check("a mandate that never learned the coordinate takes the old path",
          _why() is None)
    check("a declared coarse class the pair satisfies is satisfied",
          _why(relations={"A": "RHYME"}) is None)
    check("a declared NAMED type the pair satisfies is satisfied",
          _why(relations={"A": "masculine rhyme"}) is None)
    check("...and so is its tradition synonym",
          _why(relations={"A": "qafiya"}) is None)
    w = _why(relations={"A": "feminine rhyme"})
    check("a declared named type the pair does NOT satisfy FLAGS, and the "
          "finding names the relation", w and "feminine rhyme" in w, w)
    # THE STRICTER HALF, and the reason this is not a wider global set.
    check("A FULL RHYME ALSO STANDS IN ASSONANCE, so a group declaring "
          "ASSONANCE is satisfied by it (membership, not one label)",
          _why(relations={"A": "ASSONANCE"}) is None,
          _why(relations={"A": "ASSONANCE"}))
    a = _why(relations={"A": "RIME_RICHE"})
    check("...and a declared relation the pair does NOT stand in still "
          "binds: the pair is not rime riche. Asked per group, a name "
          "is STRICTER than the default",
          a and "RIME_RICHE" in a, a)
    b = _why(relations={"A": ["ASSONANCE", "RIME_RICHE"]})
    check("a group requiring SEVERAL relations fails when any one is "
          "missing", b and "RIME_RICHE" in b, b)
    check("...and passes when the pair stands in all of them",
          _why(relations={"A": ["ASSONANCE", "RHYME"]}) is None)
    check("an unreadable member REFUSES the pair rather than failing it",
          str(_R.grade([" ".join(D.unread), LINES[1]],
                       mandate("AA", relations={"A": "masculine rhyme"}))
              .get("refusals", []))[:1] != "")


def test_position_is_declared():
    print("\n5. position is DECLARED, never assumed (M-34)")
    need = sum(1 for k in RT.NAMED if k[3] is not None)
    check("31 of the 49 named types require a non-None position — the "
          "measurement M-34 rests on",
          (need, len(RT.NAMED)) == (31, 49), "%d of %d" % (need, len(RT.NAMED)))
    t = RT.classify_pair(MA, MB, _phon())
    check("`classify_pair` takes two bare words and leaves position None, "
          "so those 31 can never match on that path — which is why the "
          "`types` verb reports UNNAMED for a masculine rhyme",
          t.position is None and t.names() == (), (t.position, t.names()))
    try:
        RT.satisfies_relation("masculine rhyme", "RHYME", MA, MB,
                              _phon())
        check("a named relation with no declared position REFUSES", False,
              "it answered")
    except RT.RelationRefused as e:
        check("a named relation with no declared position REFUSES rather "
              "than silently answering 'no name here' for two thirds of "
              "the vocabulary (doctrine 45)", "POSITION" in str(e))
    try:
        RT.satisfies_relation("masculine rhyme", "RHYME", MA, MB,
                              _phon(), position="nowhere")
        check("an undeclared position value REFUSES", False, "it answered")
    except RT.RelationRefused as e:
        check("an undeclared position value REFUSES against the declared "
              "vocabulary", "not in the declared vocabulary" in str(e))
    # FOUND 2026-08-22 by comparing this judge against `relations.py`'s
    # schema of the same name: the schema REFUSED on all 12 test pairs while
    # this answered a flat False on all 12.
    check("the realisation axis is exactly ('phonetic','eye','historical') "
          "and only TWO of the 49 keys sit off 'phonetic'",
          RT.REALISATION == ("phonetic", "eye", "historical")
          and sum(1 for k in RT.NAMED if k[6] != "phonetic") == 2,
          RT.REALISATION)
    # PREFIXED, because `eye rhyme` and `historical rhyme` are ALSO schema
    # names and a bare form now refuses for AMBIGUITY first (the namespace
    # ruling). Naming the namespace is what isolates the realisation rule —
    # which is the ruling working, not a workaround.
    for nm in ("type:eye rhyme", "type:sight rhyme", "type:historical rhyme"):
        try:
            RT.satisfies_relation(nm, "RHYME", MA, MB, _phon(),
                                  position="end")
            check("%s REFUSES rather than answering False" % nm, False,
                  "it answered")
        except RT.RelationRefused as e:
            check("%s is only reachable at a non-phonetic realisation, so it "
                  "REFUSES rather than answering False — `classify_pair` "
                  "reads a phonemic stream and cannot see the channel the "
                  "relation is defined on (doctrine 20/79)" % nm,
                  "NON-PHONETIC" in str(e))
    check("...and the rule does NOT swallow the 47 phonetic keys: a "
          "masculine rhyme still answers, and answers True",
          RT.satisfies_relation("masculine rhyme", "RHYME", MA, MB,
                                _phon(), position="end") is True)




def test_mandate_level_default():
    print("\n6. the MANDATE-LEVEL relation is the default route")
    import dataclasses
    base = mandate("ABAB")

    # 6a. THE ROUND TRIP. `_resolve_relation` used to store the BARE
    #     canonical name and drop the namespace beside it, and `grade()`
    #     re-resolves that value through `satisfies_relation`. 26 of the 131
    #     distinct declarable names live in BOTH the `type` and `schema`
    #     namespaces — the whole reason M-37 made the namespace mandatory —
    #     so those declarations were ACCEPTED AT THE DOOR AND REFUSED AT THE
    #     JUDGE, which reads as taken. Measured over the whole vocabulary
    #     before the fix: 105 survived, 52 refused.
    v = RT.namespaced_vocabulary()
    survive = refused = 0
    for ns, names in v.items():
        for n in names:
            m = Mandate(n_lines=4, groups=base.groups, labels=base.labels,
                        default_relation=f"{ns}:{n}")
            try:
                RT.resolve_relation(m.default_relation)
                survive += 1
            except RT.RelationRefused:
                refused += 1
    check("EVERY declarable relation survives the store — the value a "
          "mandate keeps re-resolves to the SAME judge, which a bare "
          "canonical name does not for the 26 two-namespace names "
          "(`MISSING.md` M-49; 105 survived / 52 refused before)",
          refused == 0 and survive == sum(len(x) for x in v.values()),
          f"{survive} survive, {refused} refused")

    # 6b. IDEMPOTENCE. `Mandate` validates in `__post_init__`, so every
    #     `dataclasses.replace` — the re-open path's own move — re-runs it.
    #     A store that does not re-resolve makes `replace` refuse a mandate
    #     that was already accepted.
    m = Mandate(n_lines=4, groups=base.groups, labels=base.labels,
                default_relation="type:rime riche")
    ok = True
    try:
        again = dataclasses.replace(m, origin="re-opened")
        ok = again.default_relation == m.default_relation
    except NoMandate:
        ok = False
    check("re-opening a mandate does not refuse the relation it already "
          "accepted — validation at __post_init__ means every replace() "
          "re-validates, so the stored form has to be idempotent", ok)

    # 6c. RESOLUTION ORDER.
    check("a group that declares nothing takes the mandate's relation",
          m.relation_of(0) == "type:rime riche"
          and m.relation_of(1) == "type:rime riche")
    ov = Mandate(n_lines=4, groups=base.groups, labels=base.labels,
                 relations=("type:mosaic rhyme", ""),
                 default_relation="type:rime riche")
    check("a group's OWN declaration wins, and the default fills the rest — "
          "the only order that lets a song be mostly one relation with "
          "exceptions",
          (ov.relation_of(0), ov.relation_of(1))
          == ("type:mosaic rhyme", "type:rime riche"))
    check("a mandate declaring NEITHER still answers \"\", which is the "
          "coarse `Declaration.admit` path — so every caller that never "
          "learned this field is byte-for-byte unchanged",
          base.relation_of(0) == "")

    # 6d. A TYPO REFUSES AT DECLARATION TIME, not at grade time.
    try:
        Mandate(n_lines=4, groups=base.groups, labels=base.labels,
                default_relation="type:rime richee")
        check("an unknown mandate-level relation refuses", False,
              "it was accepted")
    except NoMandate:
        check("an unknown mandate-level relation refuses WHEN THE MANDATE "
              "IS WRITTEN — the writer is still holding the sentence they "
              "got wrong, and a name graded as the coarse default is a "
              "silently different question (doctrine 20)", True)

    # 6e. THE GATE. This is the half that makes the field a coordinate
    #     rather than a knob: `grade()` gated its named-type import on
    #     `m.relations` alone, so a mandate declaring ONLY the default was
    #     graded by the coarse admit set in silence.
    # Drawn: lines 1 and 2 end on two one-syllable words with the very same
    # sounds, spelled otherwise (HOM); lines 3 and 4 on a one-syllable
    # perfect rhyme that begins on different sounds (MASC2).
    lines = [D.hom[0], D.hom[1], D.masc2[0], D.masc2[1]]
    aabb = mandate("AABB", n_lines=4)

    def _viol(m_):
        g = _R.inspect(lines, m_)["grade"]
        return tuple(sorted(v["lines"] for v in g["verdicts"] if v.get("why")))

    coarse = _viol(aabb)
    defaulted = _viol(dataclasses.replace(
        aabb, default_relation="type:rime riche"))
    pergroup = _viol(mandate("AABB", n_lines=4,
                             relations={"A": "type:rime riche",
                                        "B": "type:rime riche"}))
    check("declaring the relation ONCE at the mandate level is the SAME "
          "declaration as repeating it on every group — same verdicts, so "
          "the shorthand is not a second meaning (doctrine 1)",
          defaulted == pergroup, f"{defaulted} == {pergroup}")
    check("...and it is READ: the coarse admit set passes both pairs and "
          "the declared relation does not, so a gate that ignored this "
          "field would report a clean draft on a question nobody asked",
          defaulted != coarse, f"coarse {coarse} vs declared {defaulted}")
    check("the declaration is not a blanket no — the two words that sound "
          "the same ARE a rime riche and stand, the perfect rhyme that "
          "begins on different sounds does not",
          defaulted == ((3, 4),), f"{defaulted}: {D.hom[2:]}, {D.masc2[2:]}")




def test_reopen_carries_what_it_is_not_declaring():
    print("\n7. the re-open path carries every coordinate it is not "
          "re-declaring")
    import dataclasses
    from quality.schemes import ReturnRule

    # M-53. `mandate()` opens with `rule = rule or ReturnRule()`, so the
    # parameter is non-None for the rest of the function and a later
    # `if rule is None` cannot fire. The re-open branch passed that value to
    # `_normalise_returns` AND to the stored field, so SILENCE WAS READ AS A
    # DECLARATION OF THE DEFAULT and every re-open replaced the writer's rule.
    r = ReturnRule(return_verbatim="verbatim", return_rhyme="positional")
    base = mandate([[1, 3], [2, 4]], n_lines=4, returns=[[2, 4]], rule=r)
    check("the premise: a non-default rule is stored as declared",
          base.rule.return_rhyme == "positional", base.rule.return_rhyme)
    for kw, tag in ((dict(default_relation="type:rime riche"),
                     "default_relation"),
                    (dict(relations={"A": "type:qafiya"}), "relations"),
                    (dict(structures={"A": "perfect-rhyme"}), "structures"),
                    (dict(returns=[[1, 3]]), "returns"),
                    (dict(scope=[1, 2, 3, 4]), "scope")):
        again = mandate(base, **kw)
        check(f"re-opening to add {tag} carries the declared ReturnRule — "
              f"`return_rhyme` decides whether a return class's rhyme "
              f"obligations are read as a UNION with its group's or "
              f"POSITIONALLY, so re-defaulting it re-judges the song "
              f"(`MISSING.md` M-53)",
              again.rule == base.rule, again.rule.return_rhyme)
    r2 = ReturnRule(return_verbatim="verbatim", return_rhyme="union")
    check("...and an EXPLICIT rule on the re-open still wins — the fix "
          "distinguishes silence from a declaration, it does not make the "
          "field unwritable",
          mandate(base, default_relation="type:rime riche",
                  rule=r2).rule == r2)
    check("...and a FRESH build with no rule still gets the default, so the "
          "`rule or ReturnRule()` contract is untouched for every caller "
          "that never declared one",
          mandate("ABAB").rule == ReturnRule())

    # THE RELATIONS HALF OF THE SAME BRANCH — M-50. `relations` was in
    # neither the re-open guard nor the `added` list that builds `origin`.
    plain = mandate("ABAB")
    reop = mandate(plain, relations={"A": "type:qafiya"})
    check("a re-declared relation is CARRIED, not dropped — before M-50 this "
          "compared EQUAL to the mandate it re-opened, which is a declared "
          "coordinate consumed and ignored",
          reop.relations and reop.relations[0] == "type:qafiya"
          and reop != plain, str(reop.relations))
    check("...and `origin` NAMES it, so the provenance string is not a "
          "trailing conjunction with nothing after it",
          "relations" in reop.origin, reop.origin)

    # THE PLACEMENTS HALF OF THE SAME BRANCH — M-198 (2026-09-02). `loci`
    # joined `Mandate` on 2026-08-23 (M-67) and the rebuild above was never
    # told: re-opening a placed mandate to add a relation returned every
    # group bound at its END, with `groups` byte-identical, so the drop was
    # invisible to every consumer that reads line numbers. Found by
    # test_loop §19's slot probes returning the end word on a mandate whose
    # third group declared `1.T2`.
    placed = mandate([[1, 3], [2, 4], ["1.T2", 5]], n_lines=6)
    reop_p = mandate(placed, default_relation="class:RHYME")
    check("a re-opened mandate CARRIES its placements — the third group's "
          "`1.T2` survives adding a relation",
          reop_p.loci == placed.loci and placed.loci
          and str(reop_p.slot_of(2, 1)) == "1.T2",
          (placed.loci and str(placed.loci[2]), reop_p.loci and str(reop_p.loci[2])))
    check("...and every other re-open spelling carries them too (structures, "
          "returns, scope)",
          mandate(placed, structures={}).loci == placed.loci
          and mandate(placed, returns=[[3, 6]]).loci == placed.loci
          and mandate(placed, scope=[1, 2, 3, 4, 5, 6]).loci == placed.loci)


def test_the_schema_namespace_is_judged():
    """§8 — the ~~77~~ ~~78~~ ~~80~~ 79 `schema:` names, live since 2026-08-22.

    These resolved 77/77 through the vocabulary and refused 77/77 at the
    judge, for two stated reasons. One was real — a `RelationSchema` is
    evaluated by `relations.realise()` over a whole STREAM and
    `satisfies_relation` holds two words — and is fixed by doing the stream
    work in `grade()`, where the lines are, and handing the judge the line
    pairs. The other, ~~"gated on the null sweep: a schema that does not beat
    its own null must not become enforceable"~~, is struck by owner ruling:
    the null sweep governs what the harness may ASSERT unprompted, not what
    a writer may ASK FOR by name.

    The three answers this section pins are three DIFFERENT answers, which
    is the whole point (doctrine 20): satisfied, violated, and two distinct
    refusals — one for a figure no pair can stand in, one for evidence this
    draft does not carry.
    """
    print("\n8. the `schema:` namespace is judged — over the stream, "
          "answered per pair")
    from quality.revise import Reviser
    rv = Reviser()
    # Drawn: L2/L4 end on the closed one-syllable perfect rhyme (MASC);
    # L1/L3 on two closed words of other vowels and other closings
    # (SK_OTHER).
    draft = [D.sk_other[0], LINES[0], D.sk_other[1], LINES[1]]

    def _grade(rel, grp=None):
        m = mandate([grp or [2, 4]], n_lines=4, default_relation=rel)
        return rv.grade(draft, m)

    g = _grade("schema:perfect rhyme")
    check("a declared SCHEMA is SATISFIED where it holds — the drawn rhyme "
          "under `schema:perfect rhyme`, the namespace that refused every "
          "one of its 77 names until 2026-08-22",
          not g["violations"] and not g["refusals"],
          (g["violations"], g["refusals"]))

    g = _grade("schema:consonance")
    check("a full rhyme ALSO stands in consonance, so `schema:consonance` "
          "is satisfied by the same pair (a pair holds every relation its "
          "sound supports)",
          not g["violations"] and not g["refusals"],
          (g["violations"], g["refusals"]))
    g = _grade("schema:pararhyme")
    check("...and VIOLATED where it does not hold — the two words share "
          "their vowel, so `schema:pararhyme` (vowel differs) fails: the schema "
          "route is STRICTER than the default and not merely another way "
          "to pass",
          len(g["violations"]) == 1 and not g["refusals"],
          (g["violations"], g["refusals"]))

    g = _grade("schema:alliteration")
    from quality.figures import intra_line_schemas
    from quality.relations import REGISTRY
    check("an INTRA-LINE figure REFUSES and names its placement — %d of "
          "the %d are properties of ONE line, and answering `False` would "
          "charge the writer for asking a question the schema does not "
          "answer (doctrine 20)"
          % (len(intra_line_schemas()), len(REGISTRY)),
          len(g["refusals"]) == 1 and not g["violations"]
          and "INTRA-LINE" in g["refusals"][0]["reason"]
          and "same_line" in g["refusals"][0]["reason"],
          g["refusals"][0]["reason"][:160] if g["refusals"] else g)

    # REPOINTED FROM ~~`schema:holorhyme`~~ TO `schema:antanaclasis`, 2026-08-22
    # — and the repoint is the good news, not a workaround. `holorhyme` needed
    # `lexicon`, and the SAME LOT that wrote this check went on to supply it
    # (`quality/morphology.py`, lexeme = root), so the schema now JUDGES and
    # correctly says a one-word rhyme is not a holorhyme. A check that asserts
    # "this refuses" is invalidated by the thing it names being built, which
    # is the healthiest possible reason for a test to move. `antanaclasis`
    # needs `sense` — one word in two SENSES — and nothing in this repo
    # supplies a sense inventory, so it is the live example of the third
    # answer.
    g = _grade("schema:antanaclasis")
    check("a schema whose CAPABILITY this draft cannot supply refuses with "
          "the capability named — a REFUSAL, never a failure (doctrine 79), "
          "and distinct from the placement refusal above",
          len(g["refusals"]) == 1 and not g["violations"]
          and "sense" in g["refusals"][0]["reason"],
          g["refusals"][0]["reason"][:160] if g["refusals"] else g)

    check("the two refusals are DIFFERENT TEXT — 'cannot be asked of a "
          "pair' and 'this draft has no evidence' are two answers and "
          "spelling them the same is the collapse doctrine 20 forbids",
          _grade("schema:alliteration")["refusals"][0]["reason"]
          != _grade("schema:antanaclasis")["refusals"][0]["reason"])

    # THE PER-PAIR JUDGE ALONE STILL REFUSES, and must: it is handed two
    # words and no stream, so a caller that skipped the realisation step
    # gets a refusal naming the step rather than a wrong answer.
    import quality.rhyme_types as _RT
    try:
        _RT.satisfies_relation("schema:perfect rhyme", "RHYME",
                               MA, MB, None, position="end")
        ok = False
    except _RT.RelationRefused as e:
        ok = "instances=" in str(e)
    check("`satisfies_relation` called WITHOUT `instances=` still refuses, "
          "naming the realisation step — the judge never guesses a "
          "whole-stream answer from two words",
          ok)

    # THE REFRAIN-TAIL FRAME, SUPPLIED FROM THE DECLARATION.
    # Drawn (REFRAIN): three different lines that end on one word, the
    # words before it sharing no ending sound; the first is lines 1 and 3.
    radif = list(D.refrain)
    m = mandate([[1, 3], [2, 4]], n_lines=4,
                default_relation="schema:epistrophe / radif")
    g = rv.grade(radif, m)
    # THE POSITIVE, NOT THE ABSENCE (2026-08-23, doctrine 17). This asserted
    # `not any("refrain_tail" in r["reason"] for r in g["refusals"])` over a
    # refusals list that is EMPTY on this fixture -- so it held equally if the
    # schema had never been asked, if `default_relation` had been dropped on
    # the floor, or if `grade()` had returned nothing at all. Proving a thing
    # was JUDGED by pointing at an absence of refusals is the shape: the
    # counts say it directly, and `pairs_judged` cannot be 2 on a run that
    # did not run.
    check("`epistrophe / radif` is JUDGED, not refused — `grade()` calls "
          "`mark_refrain_tail` when a declared schema needs the frame, so "
          "the capability the schema demands is supplied by the run that "
          "demands it",
          g["pairs_judged"] == 2 and g["pairs_refused"] == 0
          and not any("refrain_tail" in r["reason"] for r in g["refusals"]),
          f"{g['pairs_judged']} judged / {g['pairs_refused']} refused of "
          f"{g['pairs_mandated']} mandated; refusals "
          f"{[r['reason'][:80] for r in g['refusals']]}")
    # AND THE ARM THAT MAKES THE ONE ABOVE MEAN SOMETHING. A radif's end
    # WORD is the repeated tail, so on the fixture above every route -- this
    # schema, `perfect rhyme`, `cynghanedd groes`, no declaration at all --
    # collapses to the same REPEAT verdict and the same counts. Measured
    # 2026-08-23: all four give judged 2 / refused 0 / 2 violations, and
    # stubbing `mark_refrain_tail` moves none of them. So the fixture ALONE
    # cannot tell a judged schema from an unread coordinate, whatever the
    # condition. The same mandate on a draft with NO refrain tail is what
    # separates them: there the frame cannot be computed and the schema
    # refuses BY NAME, which is only possible if the declaration was read.
    # Drawn: the two one-syllable rhymes (MASC, MASC2), alternating.
    plain = [LINES[0], D.masc2[0], LINES[1], D.masc2[1]]
    gp = rv.grade(plain, mandate([[1, 3], [2, 4]], n_lines=4,
                                 default_relation="schema:epistrophe / radif"))
    check("...and the SAME declaration on a draft with no refrain tail "
          "REFUSES BY NAME — which is what proves the coordinate was read, "
          "since the radif fixture answers identically under every schema "
          "and under none",
          gp["pairs_judged"] == 0 and gp["pairs_refused"] == 2
          and all("epistrophe / radif" in r["reason"] for r in gp["refusals"]),
          f"{gp['pairs_judged']} judged / {gp['pairs_refused']} refused; "
          f"{[r['reason'][:88] for r in gp['refusals']][:1]}")

    # AND THE ARGUMENT MATTERS. `mark_refrain_tail(stream, lines=None)`
    # answers ZERO on 495 of 495 Hafez ghazals, by its own docstring, because
    # the fraction is taken over lines that never carried the rhyme. The
    # mandate IS the declared rhyme-bearing subset, so it is what gets passed.
    import quality.relations as _R
    from quality.phonology import get as _get
    st = _R.build_stream(radif, _get("eng"), declaration={"language": "eng"})
    before = st.supply("refrain_tail").state
    _R.mark_refrain_tail(st, lines=[0, 1, 2, 3])
    check("the frame is genuinely ABSENT before the mark and PRESENT after "
          "— so the wiring supplies something the stream did not carry, "
          "rather than dressing up a capability it already had",
          before == "absent" and st.supply("refrain_tail").state == "present",
          (before, st.supply("refrain_tail").state))
    check("...and the schema then finds real line pairs on a radif draft",
          len(_R.line_pairs_for(_R.REGISTRY["epistrophe / radif"], st)) == 6,
          _R.line_pairs_for(_R.REGISTRY["epistrophe / radif"], st))
    check("`qafiya (before the radif)` on the same draft returns the EMPTY "
          "set, not a refusal — looked-and-none is a third answer and the "
          "route keeps it apart from both (doctrine 20)",
          _R.line_pairs_for(_R.REGISTRY["qafiya (before the radif)"],
                            st) == frozenset())

    # AND THE COST IS ONLY PAID BY A MANDATE THAT DECLARES ONE.
    m = mandate([[2, 4]], n_lines=4, default_relation="type:rime riche")
    g2 = rv.grade(draft, m)
    check("a mandate declaring a NAMED type never builds a stream — the "
          "schema route is lazy, like the structure route beside it",
          isinstance(g2, dict) and "violations" in g2)



def test_identity_is_the_schemas_own_ruling():
    """§9 — M-124 (2026-08-25): a declared schema's IdentityRule outranks
    the bare REPEAT pre-emption.

    `grade()` charged "REPEAT not rhyme (identical word)" on any pair whose
    bound words were identical, BEFORE the schema route was consulted — so
    a group declaring `schema:anaphora`, whose IdentityRule is token-AGREE
    and whose whole definition is identical line-openers, was refused for
    satisfying its own mandate (one repository, two answers about one pair
    — the M-59 shape at the identity coordinate). Found on the first
    paired-experiment draft: the drawn anaphora unions forced "Here" onto
    nine heads and the grader flagged the two pairs whose SLOTS both bound
    it. A schema group now routes to the schema judge, whose own
    IdentityRule adjudicates on the schema's own spans; a BARE group keeps
    the REPEAT charge byte-identically (doctrine 3 stands)."""
    print("\n9. identity is the schema's own ruling (M-124)")
    rv = Reviser()
    # Drawn (OPENING): three lines that open on one word and end on three.
    lines = list(D.opening)
    m = mandate([[1, 2, 3]], n_lines=3, relations={"A": "schema:anaphora"})
    g = rv.grade(lines, m)
    check("an anaphora group whose bound words are IDENTICAL is "
          "SATISFIED — the schema's token-Agree identity rule is the "
          "declared ruling, and identity here is the requirement",
          not g["violations"], g["violations"])
    m2 = mandate([[1, 2]], n_lines=2)
    g2 = rv.grade([LINES[0], LINES[0]], m2)
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660): ~~a BARE
    # group with identical end words still charges REPEAT~~ — identical
    # words that satisfy a type (`repetition`) are not charged.
    check("a BARE group with identical end words that satisfy a type is "
          "not charged REPEAT (repointed 2026-10-27)",
          not any("REPEAT" in str(v) for v in g2["violations"]),
          g2["violations"])
    m3 = mandate([[1, 2]], n_lines=2,
                 relations={"A": "schema:internal rhyme"})
    # Drawn (RHYME_INSIDE): two lines that rhyme inside, on a word neither
    # first nor last in each, and end on words that share no sound.
    g3 = rv.grade(list(D.rhyme_inside), m3)
    check("a Differ-identity schema judged on SEARCHED spans reads "
          "nothing off the bound end words — internal rhyme on two lines "
          "whose end words share nothing is satisfied by the rhyme inside "
          "them, because the schema's identity rule binds the spans it "
          "matches, not the slots the mandate drew",
          not g3["violations"], (D.rhyme_inside, g3["violations"]))


def test_the_drawable_pool_holds_through_the_grade_route():
    """§10 — THE M-148 GATE. The certified draw pool and the mandate judge
    must agree: every name in `schema_witnesses.DRAWABLE_EXHIBITS` accepts an answer
    THROUGH THE GRADE ROUTE — `Reviser.grade` on a mandate declaring the
    schema — never only through the `realise()` stream the certificate was
    issued on. M-148's finding is that the two routes disagreed and nothing
    checked them against each other: the skothending schema certified into
    the pool (the two words of its witness exhibit begin alike, so the
    `_seq` onset-inclusion defect could not show there) while refusing 0/6
    of its canonical monosyllable pairs on the route a mandated pair takes.

    Three halves, three different mutations, each named at its check:
      * the WITNESS half — all drawable names grade satisfied on the witness
        (kills a plumbing regression: schema resolution, instances
        threading, a refusal drifting into the route);
      * the CANONICAL-ANSWER half — the skothending battery at default
        slots, which is the check that would have gone red the day M-117
        shipped (kills restoring the whole-syllable `_seq` flatten), and
        two open syllables VIOLATED (kills dropping the empty-cluster rule, without
        which the ~~77~~ ~~78~~ ~~80~~ 79-schema default door goes vacuous-true on every pair
        of open syllables);
      * the DECLARED-TOKEN half (P2) — the schema judge reads the slot the
        writer bound, proven by CONTRAST: the same schema on the same
        draft satisfied at one declared token and violated at another
        (kills unwiring `pair_satisfies` — under the instances route both
        slots would be judged at the schema's own loci and answer alike).
    """
    print("\n10. the M-148 gate — the drawable pool answers through the "
          "grade route")
    from quality import relations as RL
    rv = Reviser()
    # The planner draws no schema now; the exhibit table
    # (`schema_witnesses.DRAWABLE_EXHIBITS`) is the certified set, each exhibit
    # judged through `Reviser.grade` on a mandate declaring the schema.
    bad = []
    for name in sorted(SW.DRAWABLE_EXHIBITS):
        a, b, sa, sb = SW.DRAWABLE_EXHIBITS[name][0]
        g = rv.grade([a, b], mandate([[sa, sb]], n_lines=2,
                     default_relation=f"schema:{name}"))
        if g["violations"] or g["refusals"]:
            bad.append((name, g["violations"]
                        or [r["reason"][:90] for r in g["refusals"]]))
    check("every drawable name is SATISFIED on its own witness exhibit "
          "through `Reviser.grade` — the route a planned mandate takes, "
          "not the route the certificate was issued on",
          not bad, bad)

    # THE CANONICAL-ANSWER HALF. Five monosyllable pairs with the
    # post-vocalic cluster agreeing in the DECLARED dialect and the nucleus
    # differing — the relation's own definition, and 0/5 before the P1
    # repair. A pair M-148's field battery listed is skothending in
    # SPELLING and not in the declared phonology, where one of its words
    # has a silent letter (doctrine 1 — the disagreement is located in the
    # dialect coordinate); the VIOLATED arm here is two words whose
    # closings only end alike, chosen by their sounds.
    SK = "schema:cluster consonance / skothending span"

    def _sk(row):
        g = rv.grade([row[0], row[1]],
                     mandate("AA", n_lines=2, default_relation=SK))
        if g["refusals"]:
            return "REFUSED: " + g["refusals"][0]["reason"][:80]
        return "violated" if g["violations"] else "satisfied"

    # Drawn (SK): four pairs of one-syllable words, one reading each, that
    # close on the same consonants after different vowels.
    wrong = [(row[2:], _sk(row)) for row in D.sk if _sk(row) != "satisfied"]
    check("four pairs of one-syllable words closing on the same consonants "
          "after different vowels are SATISFIED at default slots — this "
          "arm is the check that reds on the whole-syllable `_seq` flatten "
          "(M-148 P1: the sounds before the vowel are not the cluster's)",
          not wrong, wrong)
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): one
    # reading holding is enough. superseded: "the pair refuses when
    # permitted pronunciations differ on the final consonant".
    # Drawn (SK_READINGS): a word whose entries close on different
    # consonants, against a word closing on one of those.
    check("a word with several readings is SATISFIED: one of its own "
          "readings closes on the other word's consonants, and the "
          "obligation needs only one",
          _sk(D.sk_readings) == "satisfied",
          (D.sk_readings[2:], _sk(D.sk_readings)))
    # Drawn (SK_OTHER): closings that end alike and are not the same.
    check("two words whose closings only END alike are VIOLATED — the "
          "relation is the whole run of consonants after the vowel, in "
          "the phonology the mandate grades through",
          _sk(D.sk_other) == "violated",
          (D.sk_other[2:], _sk(D.sk_other)))
    # Drawn (SK_OPEN): two open syllables on different vowels.
    check("two OPEN syllables are VIOLATED, not vacuously satisfied — they "
          "share an EMPTY post-vocalic cluster, and a cluster "
          "relation over zero consonants must answer False with the reason, "
          "or the ~~77~~ ~~78~~ ~~80~~ 79-schema default door satisfies every such pair silently",
          _sk(D.sk_open) == "violated", (D.sk_open[2:], _sk(D.sk_open)))

    # THE DECLARED-TOKEN HALF (P2), BY CONTRAST. One draft, one schema,
    # two slots (SK_TOKEN): a word inside line 1 answers line 2's last
    # word, and the word just before it, closing on other consonants, does
    # not. Under the instances route both mandates would be judged at the
    # schema's own line-final loci and answer identically — the contrast
    # is what proves the declared token is READ.
    draft, _k = list(D.sk_token[:2]), D.sk_token[2]
    _at, _before = f"1.T{_k + 1}", f"1.T{_k}"
    g_hit = rv.grade(draft, mandate([[_at, 2]], n_lines=2,
                                    default_relation=SK))
    g_miss = rv.grade(draft, mandate([[_before, 2]], n_lines=2,
                                     default_relation=SK))
    check("a schema at a DECLARED token is judged AT that token — the "
          "word inside line 1 ~ the last word of line 2 SATISFIED",
          not g_hit["violations"] and not g_hit["refusals"],
          (draft, _at, g_hit["violations"], g_hit["refusals"]))
    check("...and the NEIGHBOURING token under the same schema is "
          "VIOLATED, which is the contrast that proves the "
          "slot is read — both answer alike through the instances route",
          len(g_miss["violations"]) == 1 and not g_miss["refusals"],
          (draft, _before, g_miss["violations"], g_miss["refusals"]))

    # A SPAN SHAPE ONE TOKEN CANNOT BIND REFUSES BY NAME (doctrine 20/79):
    # `free_run` searches windows, and reinterpreting it as "this one word"
    # would judge a different schema under the declared one's name.
    g_fr = rv.grade(draft, mandate([[_at, 2]], n_lines=2,
                                   default_relation="schema:multisyllabic "
                                                    "rhyme"))
    check("a free_run schema at a declared slot REFUSES with the locus "
          "named — a refusal, never a wrong answer",
          len(g_fr["refusals"]) == 1 and not g_fr["violations"]
          and "free_run" in g_fr["refusals"][0]["reason"],
          g_fr["refusals"][0]["reason"][:120] if g_fr["refusals"] else g_fr)

    # THE CLASS-ROUTE CONTROL (M-148 E2): the route that already read
    # declared slots correctly still does.
    # Drawn (RHYME_TOKEN): a word inside line 1 and a line ending on a
    # rhyme of it.
    d3 = list(D.rhyme_token[:2])
    g_cls = rv.grade(d3, mandate([[f"1.T{D.rhyme_token[2] + 1}", 2]],
                                 n_lines=2, default_relation="class:RHYME"))
    check("the CLASS route at a declared slot is unmoved — a word inside "
          "line 1 ~ its rhyme at the end of line 2 still satisfies "
          "`class:RHYME` (the measured E2 control)",
          not g_cls["violations"] and not g_cls["refusals"],
          (d3, g_cls["violations"], g_cls["refusals"]))


def test_the_type_judge_past_one_syllable():
    """§11. M-58 — THE NAMED-TYPE JUDGE PAST THE MONOSYLLABLE KEY.

    The registry keys most names at one-syllable cells — an enumeration
    accident, not a claim — so two two-syllable words of identical sound
    under `type:rime riche` were graded a VIOLATION while `types` called
    them rime riche on every
    channel of every syllable. Three dispositions now, each pinned:
    EXTENSIBLE names take the anchored-tail rule (the registry's own
    polysyllabic spelling — feminine is (0,1,1)+(1,1,1)); a
    COUNT-DEFINITIONAL name at the wrong length is a REAL no; everything
    else REFUSES naming the registry's gap (doctrine 79 — the writer is
    never charged for a key nobody wrote).
    """
    print("\n§11. M-58 — the type judge past one syllable")
    from quality.revise import _relation_phonology
    phon = _relation_phonology()

    def ask(name, a, b):
        try:
            return RT.satisfies_relation(name, None, a, b, phon,
                                         position="end")
        except RT.RelationRefused:
            return "REFUSED"

    # Drawn (HOM2): W1 and W2 are two-syllable words, stressed on the
    # first, with the very same sounds and other spellings; W3 rhymes with
    # them and begins otherwise.
    W1, W2, W3 = D.hom2
    check("the entry's own measured defect: two-syllable words of "
          "identical sound satisfy `type:rime riche` — identical sound, "
          "different word, and length is nowhere in the definition",
          ask("type:rime riche", W1, W2) is True, (W1, W2))
    # 2026-10-01, THE ANY-READING RULE: one reading of the first word is
    # the identical sound of the second, a different word. superseded:
    # "the pair is unresolved when permitted syllable counts differ" (None).
    # Drawn (SPLIT): a word whose entries disagree on the syllable count,
    # and a one-entry word that sounds as one of them.
    check("a word whose entries disagree on the count satisfies "
          "`type:rime riche` with the word that sounds as one of them — "
          "identical sound, different word",
          ask("type:rime riche", *D.split) is True, D.split)
    check("...while four one-syllable pairs of identical sound hold "
          "exactly as before",
          all(ask("type:rime riche", a, b) is True for a, b in D.homs),
          D.homs)
    check("a failed extension is a REAL no, never a refusal — the rhyme "
          "that begins otherwise is a perfect rhyme (onset differs at the "
          "anchor) and not rime riche",
          ask("type:rime riche", W1, W3) is False, (W1, W3))
    check("a COUNT-DEFINITIONAL name at the wrong length is a real no: "
          "masculine rhyme MEANS the final stressed monosyllable, and "
          "the rhyming pair IS feminine rhyme — the vocabulary answers, so "
          "refusing would be false modesty",
          ask("type:masculine rhyme", W1, W2) is False
          and ask("type:feminine rhyme", W1, W3) is True)
    check("a name that is NEITHER refuses naming the registry's gap — "
          "alliteration has no 2-syllable key and no ruled extension, and "
          "the pair may well stand in it (doctrine 79)",
          ask("type:alliteration", W1, W2) == "REFUSED")
    check("a partial relation CONTINUES across the span, so it answers at "
          "any length: the two words' vowels agree, so pararhyme (the "
          "vowel must differ) is a real no",
          ask("type:pararhyme", W1, W2) is False)
    check("the identity family extends too: a repeated word is "
          "`type:identical rhyme` at any length",
          ask("type:identical rhyme", W1, W1) is True)
    # MUTATION 1, hand-proven: empty the EXTENSIBLE set and the entry's
    # headline defect returns as a REFUSAL (not the old False — item 1's
    # honesty holds even under the mutation, which is itself the proof
    # the two repairs are separate).
    keep = RT.EXTENSIBLE
    try:
        RT.EXTENSIBLE = frozenset()
        check("MUTATION: with EXTENSIBLE emptied, the two-syllable pair "
              "stops satisfying and REFUSES — the extension is what answers, "
              "and item 1's refusal is what catches the gap",
              ask("type:rime riche", W1, W2) == "REFUSED")
    finally:
        RT.EXTENSIBLE = keep
    # MUTATION 2, hand-proven: put pararhyme in COUNT_DEFINITIONAL and
    # its refusal collapses to the old flat False — so the refusal path
    # is the disposition set doing the work, not the fixture.
    keep2 = RT.COUNT_DEFINITIONAL
    try:
        RT.COUNT_DEFINITIONAL = keep2 | {"alliteration"}
        check("MUTATION: with alliteration marked count-definitional, the "
              "refusal collapses to a flat False — the three-way "
              "disposition is what keeps the registry's gap honest",
              ask("type:alliteration", W1, W2) is False)
    finally:
        RT.COUNT_DEFINITIONAL = keep2
    check("...and both mutations are reverted",
          ask("type:rime riche", W1, W2) is True
          and ask("type:alliteration", W1, W2) == "REFUSED")


def test_the_default_door_reads_normative():
    print("\n12. the whole-vocabulary DEFAULT declines a FORBIDDEN or "
          "DEPRECATED schema; asked by name, the judge still answers "
          "(`MISSING.md` M-140, ruled 2026-09-01)")
    import dataclasses
    from quality import relations as RL
    from quality import phonology as PH
    phon = PH.get("eng")
    lines = list(LINES)
    stream = RL.build_stream(list(lines), phon)
    sch = RL.REGISTRY["perfect rhyme"]
    check("the premise: perfect rhyme answers the drawn rhyme on this "
          "stream by name", (1, 2) in RL.line_pairs_for(sch, stream),
          (MA, MB))
    RL._WVP_MEMO.clear()
    before = RL.whole_vocabulary_pairs(lines, phon)
    check("...and the default door names it on that pair",
          "perfect rhyme" in before.get((1, 2), []),
          f"{before.get((1, 2), [])[:6]}")
    # THE MUTATION: mark the schema forbidden in the registry for the
    # duration of two calls, then restore. A frozen row is replaced, not
    # edited, and the memo is cleared either side so a cached answer cannot
    # stand in for the judge.
    mutant = dataclasses.replace(sch, normative="forbidden")
    RL.REGISTRY["perfect rhyme"] = mutant
    try:
        RL._WVP_MEMO.clear()
        after = RL.whole_vocabulary_pairs(lines, phon)
        by_name = RL.line_pairs_for(RL.REGISTRY["perfect rhyme"], stream)
        gv = Reviser().grade(list(lines), mandate("AA"))["verdicts"][0]
    finally:
        RL.REGISTRY["perfect rhyme"] = sch
        RL._WVP_MEMO.clear()
    # A pair stands in every relation its sound supports, so the judge
    # still REPORTS the forbidden schema; what the registry's `normative`
    # decides is whether that schema can SATISFY a default group.
    check("marked FORBIDDEN, the schema is still reported but no longer "
          "SATISFIES the default group — the registry cannot ban a pair on "
          "one page and admit it on the next",
          "perfect rhyme" in gv.get("schemas", [])
          and "perfect rhyme" not in gv.get("satisfied_by", []),
          (gv.get("schemas", [])[:6], gv.get("satisfied_by", [])[:6],
           "perfect rhyme" in after.get((1, 2), [])))
    check("...while the judge asked BY NAME still answers: a writer who "
          "declares `schema:` a forbidden name gets the answer and the "
          "name's own status to read",
          (1, 2) in by_name)
    check("...and the restoration held",
          "perfect rhyme" in RL.whole_vocabulary_pairs(lines, phon)
          .get((1, 2), []))
    bad = [n for n in RL.REGISTRY
           if RL.REGISTRY[n].normative in ("forbidden", "deprecated")]
    check("the registry DOES carry forbidden and deprecated rows — "
          "`homoioteleuton`, the tier-1 ban, among them — so the filter "
          "is live and not vacuous",
          "homoioteleuton" in bad and len(bad) >= 3, f"{sorted(bad)}")
    check("...and none of them has a certified exhibit row",
          not (set(bad) & set(SW.DRAWABLE_EXHIBITS)))


def test_every_drawable_schema_answers_its_own_example():
    """§13 — the M-245 gate: every drawable name SATISFIES the pair its
    definition names and VIOLATES a pair its definition excludes, through
    the grade route (`schema_witnesses.DRAWABLE_EXHIBITS`).

    THE DEFECT THIS PINS, 2026-09-05. A connector user's seed-33 song drew
    `semirhyme` on lines 8 and 10 and the grade flagged the pair it wrote;
    so it did three more pairs of that shape — and the schema's OWN example
    (the exhibit row), which had VIOLATED its own judge from the day the
    schema was drawable. The coda channel was read at the anchor SYLLABLE,
    and English resyllabifies: the shorter word closes on two consonants,
    and the longer word's stressed syllable keeps only the first. The
    M-148 gate (§10) could not see it, because the witness's exhibit was
    an open syllable and the same word in -ing, which agree on an empty
    coda.  A witness
    proves SOME pair answers; this section asks whether the pair the
    definition NAMES answers, for all twenty-two, and whether a near miss
    does not — the second half is what keeps the first from being vacuous.
    """
    print("\n13. the M-245 gate — every drawable schema answers its own "
          "example and refuses its own near miss, through the grade route")
    print(f"     (contrast words drawn at seed {SW.SEED}; set LYRIC_DRAW_SEED "
          "to replay another)")
    from quality import relations as RL
    rv = Reviser()

    def _grade(name, a, b, sa, sb):
        g = rv.grade([a, b], mandate([[sa, sb]], n_lines=2,
                                     default_relation=f"schema:{name}"),
                     sections=["a", "a"])
        if g["refusals"]:
            return "REFUSED: " + g["refusals"][0]["reason"][:80]
        return "violated" if g["violations"] else "satisfied"

    wrong = []
    for name in sorted(SW.DRAWABLE_EXHIBITS):
        ex, con = SW.DRAWABLE_EXHIBITS[name]
        got_ex, got_con = _grade(name, *ex), _grade(name, *con)
        if got_ex != "satisfied":
            wrong.append((name, "exhibit", ex[:2], got_ex))
        if got_con != "violated":
            wrong.append((name, "contrast", con[:2], got_con))
    check("all drawable exhibits SATISFY and all contrasts VIOLATE — none "
          "refused — on the route a planned mandate takes",
          not wrong, wrong)
    # The exhibit is READ from the witness table, and the registry row is
    # asked whether the source it cites names the exhibit's two last words.
    # Drawn (GROW): an open one-syllable word and the same word in -ing,
    # the shape of the M-148 witness exhibit.
    sem_ex = SW.DRAWABLE_EXHIBITS["semirhyme"][0]
    cited = " ".join(t.why for t in RL.REGISTRY["semirhyme"].traditions)
    check("semirhyme's exhibit IS the example the registry's cited source "
          "gives, and an open one-syllable word with the same word in -ing "
          "(the M-148 witness shape) still satisfies beside it",
          all(CL.words_of(x)[-1] in cited for x in sem_ex[:2])
          and _grade("semirhyme", D.grow[0], D.grow[1], "1", "2")
          == "satisfied", (sem_ex[:2], D.grow))
    # THE MUTATION, IN PLACE: semirhyme's coda rule read at the anchor
    # SYLLABLE with plain Agree — the pre-M-245 declaration — refuses the
    # registry's own example on the same route, and the cluster scope with
    # plain (non-prefix) Agree refuses a word closing on one consonant
    # against a longer word that goes on from it.  Both halves of the
    # repair are load-bearing, and the check above can fail.
    import dataclasses as _dc
    sem = RL.REGISTRY["semirhyme"]
    old = _dc.replace(sem, channels=(RL.ChannelRule("nucleus", RL.AGREE,
                                                    "anchor"),
                                     RL.ChannelRule("coda", RL.AGREE,
                                                    "anchor")))
    half = _dc.replace(sem, channels=(RL.ChannelRule("nucleus", RL.AGREE,
                                                     "anchor"),
                                      RL.ChannelRule("coda", RL.AGREE,
                                                     "cluster")))
    from quality import phonology as PH

    def _pair(schema, a, b):
        st = RL.build_stream([a, b], PH.get("eng"),
                             declaration={"language": "eng"})
        return RL.pair_satisfies(schema, st, (0, -1), (1, -1))

    check("MUTATION — the anchor-syllable coda read (the declaration "
          "before M-245) answers False on the exhibit: the example the "
          "schema names refused its own judge",
          _pair(old, *sem_ex[:2]) is False
          and _pair(sem, *sem_ex[:2]) is True,
          f"old {_pair(old, *sem_ex[:2])}, now {_pair(sem, *sem_ex[:2])}")
    # Drawn (HUM): a word closing on one consonant and a two-syllable word
    # that goes on from that consonant. Drawn (ENTER): a word whose entries
    # disagree on the consonants after its stressed vowel, against a closed
    # one-syllable word on that vowel; main answers it UNDECIDED, and that
    # is kept as main has it.
    check("MUTATION — the cluster scope with plain Agree still refuses "
          "one closing consonant against that consonant and another; the "
          "PREFIX predicate is the other half of the repair",
          _pair(half, *D.hum) is False
          and _pair(sem, *D.hum) is True
          and _pair(sem, *D.enter) is None,
          f"{D.hum}: half {_pair(half, *D.hum)}, now {_pair(sem, *D.hum)}; "
          f"{D.enter}: {_pair(sem, *D.enter)}")



def test_e2_default_grade_reaches_the_registry():
    """E-2: a scalar failure can satisfy an actual registry relation.

    Existing sections cover declared types, schemas and their counterexamples.
    This witness guards the remaining closure claim at the default grade door,
    where the end words share no admitted coarse relation but stand in a
    registry schema (pararhyme). ~~where the end words disagree but a pair
    inside the lines rhymes~~ -- struck 2026-10-02 (M-317): a group
    is judged at the words it binds.
    """
    from unittest.mock import patch
    from quality import relations as RL

    print("\n14. E-2 — the default grader consults the registry")
    rv = Reviser()
    # REPINNED 2026-10-02 (`MISSING.md` M-317, the bound words, owner
    # ruling): ~~two lines satisfied by the rhyme inside them~~. A group
    # binds its END words now, and an internal rhyme elsewhere in the two
    # lines no longer satisfies it -- that old witness is the rule's own
    # counterexample, pinned below. The registry is still consulted at the
    # bound words: the pair shares no admitted coarse relation and stands
    # in pararhyme.
    # Drawn (FRAME): two one-syllable words with the same consonants round
    # different vowels, chosen with the scalar scorer admitting them in no
    # coarse relation (that is the premise; the registry route is the
    # subject).
    lines = list(D.frame)
    m = mandate("AA")
    graded = rv.grade(lines, m)
    v = graded["verdicts"][0]
    check("a pair admitted in NO coarse relation is satisfied by a registry "
          "schema at its end words (pararhyme)",
          not v["admitted"] and v["why"] is None
          and "pararhyme" in v.get("satisfied_by", ())
          and not graded["violations"] and not graded["refusals"],
          v.get("satisfied_by"))
    # Drawn (RHYME_INSIDE): two lines that rhyme inside and end on words
    # that share no sound.
    old = rv.grade(list(D.rhyme_inside), m)
    check("...and an internal rhyme elsewhere in the lines does not satisfy "
          "the end words: the rhyme inside no longer rescues them",
          len(old["violations"]) == 1 and not old["refusals"],
          [x.get("satisfied_by") for x in old["verdicts"]])

    narrowed = rv.grade(lines, mandate("AA", default_relation="class:RHYME"))
    check("an explicit class requirement still rejects those end words",
          len(narrowed["violations"]) == 1 and not narrowed["refusals"])

    with patch.object(RL, "whole_vocabulary_pairs", return_value={}) as route:
        disconnected = rv.grade(lines, m)
    check("disconnecting the registry changes the default verdict to a violation",
          route.call_count == 1 and len(disconnected["violations"]) == 1
          and not disconnected["refusals"])


def test_the_edge_label_carries_two_relations_over_one_pair():
    print("\n15. the edge label — two relations over one pair (M-35)")
    # THE PREMISE, AND IT IS A CONTROL RATHER THAN A PREAMBLE: the side map
    # cannot express this, and still cannot. It is keyed by the index or label
    # of a group AFTER normalisation, and the labels are generated from that
    # index after the dedup has already run — so the key that would keep the
    # two edges apart is computed from the thing that collapsed them.
    try:
        mandate([[1, 2], [1, 2]], n_lines=2,
                relations={0: "type:masculine rhyme", 1: "class:ASSONANCE"})
        check("the `relations=` side map still cannot say this", False,
              "it was accepted, so this section's premise is gone")
    except NoMandate as exc:
        check("the `relations=` side map still REFUSES by arity, so the old "
              "route is not quietly deleted (doctrine 17)",
              "1 group" in str(exc), str(exc)[:70])

    both = mandate([[1, 2]], n_lines=2,
                   relations={0: ["type:masculine rhyme", "class:ASSONANCE"]})
    check("ONE group may require SEVERAL relations of its pair (a list in "
          "the side map): the pair must stand in each",
          both.relations_of(0) == ("type:masculine rhyme", "class:ASSONANCE")
          and _R.grade(LINES, both)["verdicts"][0]["why"] is None,
          both.relations)
    m = mandate([{"members": [1, 2], "relation": "type:masculine rhyme"},
                 {"members": [1, 2], "relation": "class:RIME_RICHE"}],
                n_lines=2)
    check("a MAPPING group carries the relation that labels THAT edge, so "
          "two edges over one pair at one placement survive the dedup",
          (m.groups, m.labels) == (((1, 2), (1, 2)), ("A", "B")),
          f"groups {m.groups} labels {m.labels}")
    check("each edge resolves to its OWN declared relation through the same "
          "path the side map takes — not re-namespaced by a second reader",
          (m.relation_of(0), m.relation_of(1))
          == ("type:masculine rhyme", "class:RIME_RICHE"),
          f"{m.relation_of(0)!r} / {m.relation_of(1)!r}")

    # THE LOAD-BEARING HALF. Storage no judge reads would be M-35's own defect
    # one layer in, so the two edges are driven through `grade()` and required
    # to DISAGREE: the drawn pair is a masculine rhyme (and assonance, and
    # consonance) and is not rime riche.
    g = _R.grade(LINES, m)
    verdicts = {v["label"]: v for v in g["verdicts"]}
    check("ONE PAIR, TWO EDGES, TWO OPPOSITE VERDICTS — the thing M-35's "
          "heading says a mandate cannot hold",
          (len(g["verdicts"]) == 2
           and all(v["lines"] == (1, 2) for v in g["verdicts"])
           and not verdicts["A"]["why"] and bool(verdicts["B"]["why"])),
          f"A why={verdicts['A']['why']!r}  B why={verdicts['B']['why']!r}")
    check("the violation names the DECLARED relation it was judged at, so a "
          "reader can tell which edge failed",
          "class:RIME_RICHE" in (verdicts["B"]["why"] or ""),
          (verdicts["B"]["why"] or "")[:80])
    check("the doctrine-79 triple counts BOTH edges and refuses neither",
          (g["pairs_mandated"], g["pairs_judged"], g["pairs_refused"],
           len(g["violations"])) == (2, 2, 0, 1),
          f"{g['pairs_mandated']}/{g['pairs_judged']}/{g['pairs_refused']}, "
          f"{len(g['violations'])} violation(s)")

    # ADDITIVE, MEASURED. A mandate that declares no group relation must be
    # byte-identical to what it always was.
    bare = _R.grade(LINES, mandate([[1, 2]], n_lines=2))
    check("a group declaring no relation is unmoved — one pair, no relation, "
          "no violation",
          (bare["pairs_mandated"], len(bare["violations"])) == (1, 0)
          and bare["verdicts"][0]["why"] is None)
    check("a list group still yields the empty relation, so the letter-scheme "
          "and RGS branches pass nothing new",
          mandate([[1, 2], [1, 3]], n_lines=4).relations == ("", ""))

    # THE MUTATION. The third element of the dedup key is what keeps the two
    # edges apart; without it they share a key and the second is dropped. The
    # pre-fix key is rebuilt here rather than monkeypatched, so the section is
    # proven capable of failing against the build that shipped before it.
    pre_fix = {(tuple(gr), loc) for gr, loc in zip(m.groups, m.loci)}
    shipped = {(tuple(gr), loc, rel)
               for gr, loc, rel in zip(m.groups, m.loci, m.relations)}
    check("under the PRE-FIX key the two edges COLLIDE (1 key for 2 groups) "
          "and under the shipped key they do not — so the declared relation "
          "is load-bearing and this section fails against the old build",
          len(pre_fix) == 1 and len(shipped) == 2,
          f"pre-fix {len(pre_fix)} key(s), shipped {len(shipped)}")

    # WHAT REFUSES. A misspelling graded as the default is a silently
    # different question (doctrine 20), so it is refused rather than ignored.
    for bad, why in (
            ({"members": [1, 2], "relaton": "type:qafiya"},
             "an unknown key"),
            ({"relation": "type:qafiya"}, "a mapping naming no members"),
            ({"members": [1, 2], "relation": 7}, "a non-string relation"),
            ({"members": [1, 2], "relation": "not a relation"},
             "an undeclared relation name")):
        try:
            mandate([bad], n_lines=2)
            check("%s refuses" % why, False, "it was accepted")
        except NoMandate:
            check("%s REFUSES rather than being ignored" % why, True)

    # AND DECLARING ONE COORDINATE TWICE REFUSES rather than resolving by
    # precedence — a mandate whose meaning depends on which reader ran first
    # is doctrine 1's own defect.
    try:
        mandate([{"members": [1, 2], "relation": "type:qafiya"}], n_lines=2,
                relations={"A": "class:ASSONANCE"})
        check("declaring a relation by BOTH routes refuses", False,
              "it was accepted, so one route silently wins")
    except NoMandate:
        check("declaring a relation by BOTH routes REFUSES rather than "
              "resolving by precedence (doctrine 1)", True)


def test_m319_declared_perfect_rhyme_admits_the_promoted_final():
    """`MISSING.md` M-319, owner ruling 2026-10-11, option (b) "Looser".

    `cmudict.dict` writes the unstressed final -y of some words as IY2 and
    of others as IY0; `eng.py` reads stress 2 as prominence 1. Before the
    ruling a declared `schema:perfect rhyme` passed an open stressed IY
    word with an IY2 final and failed it with an IY0 final — one sung
    shape, two verdicts. The ruling: a DECLARED perfect rhyme also anchors a
    line-final word on its unstressed final syllable, read at prominence 1,
    the syllable `Declaration.final_promotion` promotes. The pair stands if
    either anchoring works.

    THE DESIGN THIS PINS, stated because it is narrower than "every IY
    final passes": the promoted final behaves EXACTLY as an IY2 final
    already did, so every other perfect-rhyme channel still binds. Above
    all the onset at the anchor must still DIFFER, so two finals with one
    consonant before the IY violate — as two IY2 finals that begin alike
    always have — while two IY0 finals after different consonants satisfy
    on the promoted finals alone.

    THE VERDICTS ARE MAIN'S. Each word is drawn by what the dictionary
    writes (the stress on its final IY, the consonant before it); what the
    grade answers on them is what it answered on the words typed here
    before 6 Dec 2026. Nothing is re-pinned by the draw.
    """
    print("\n16. M-319 — a DECLARED perfect rhyme admits the promoted final")
    from quality import relations as RL
    from quality.revise import ReviseDeclaration
    rel = "schema:perfect rhyme"
    # Drawn (THE PROMOTED FINAL): seven words and the line each ends.
    L = {k: v[0] for k, v in D.iy.items()}
    W = {k: v[1] for k, v in D.iy.items()}
    words = [W[k] for k in ("SEA", "P2", "Q2", "A0", "B0", "C0", "DEG")]
    rows = LH.screen_pairs(words, relation=rel)
    got = {(r["a"], r["b"]): r["named"] for r in rows}

    def _fin(w):
        return _iy_final(w, "0") or _iy_final(w, "2")
    # The three that VIOLATE because their last syllables begin alike (P2,
    # A0 and C0 have one consonant before their final IY), and, since the
    # owner's ruling of 2026-12-07 ("Not perfect rhyme": a match on the last
    # unstressed syllable alone), the two pairs of unstressed-IY finals
    # whose consonants differ (A0~B0, B0~C0): neither word's stressed vowel
    # takes part there.
    want = {k: not (_fin(k[0]) and _fin(k[0]) == _fin(k[1]))
            and not (_iy_final(k[0], "0") and _iy_final(k[1], "0"))
            for k in got}
    check("the screen, measured: the unstressed-IY finals satisfy with the "
          "open stressed word as the secondary-IY finals always did, and "
          "two unstressed-IY finals no longer satisfy each other; 16 "
          "satisfies, 5 violates, 0 refused (was 18 / 3 / 0 before the "
          "ruling of 2026-12-07, and 6 / 15 / 0 before M-319)",
          got == want and (len(want), sum(want.values())) == (21, 16),
          (words, sorted(k for k in got if got[k] != want[k])))
    check("the open stressed word with each unstressed-IY final SATISFIES "
          "(M-319's defect)",
          all(got[(W["SEA"], W[k])] is True for k in ("A0", "B0", "C0")))
    check("the open stressed word with each secondary-IY final and with "
          "the stressed-IY word are UNCHANGED (satisfy): option (a), the "
          "stricter repair, was rejected",
          all(got[(W["SEA"], W[k])] is True for k in ("P2", "Q2", "DEG")))
    check("the dictionary reading stands and the REGISTRY row is unchanged: "
          "the screen's own relation list (the undeclared default's reading) "
          "still does not list perfect rhyme for an unstressed-IY final",
          RL.REGISTRY["perfect rhyme"].spans == (RL.END_ANCHOR, RL.END_ANCHOR)
          and all("perfect rhyme" not in r["schema_relations"]
                  for r in rows if (r["a"], r["b"]) == (W["SEA"], W["A0"]))
          and all("perfect rhyme" in r["schema_relations"]
                  for r in rows if (r["a"], r["b"]) == (W["SEA"], W["P2"])))

    rv = Reviser()
    rv_off = Reviser(rdecl=ReviseDeclaration(promote=False))

    def g(r, lines, grp=(1, 2)):
        x = r.grade(lines, mandate([list(grp)], n_lines=2,
                                   default_relation=rel))
        return len(x["violations"]), len(x["refusals"])

    def pair(a, b):
        return [L[a], L[b]]

    def ends(a, b):
        """-> the two lines' LAST slots, named as tokens."""
        return (f"1.T{len(_toks_n(L[a]))}", f"2.T{len(_toks_n(L[b]))}")

    check("grade, default end slots: the open stressed word holds with two "
          "unstressed-IY finals",
          g(rv, pair("SEA", "A0")) == (0, 0)
          and g(rv, pair("SEA", "B0")) == (0, 0))
    check("grade, declared end TOKENS (the slotted route): it holds there "
          "too — same judge, same coordinate",
          g(rv, pair("SEA", "A0"), ends("SEA", "A0")) == (0, 0))
    # ~~"grade: two unstressed-IY finals hold on the promoted finals alone
    # (the consonants before the IY differ)" == (0, 0)~~ -- reversed by the
    # owner's ruling of 2026-12-07: a match on the last unstressed syllable
    # alone is not a perfect rhyme. The promoted final stays an allowance
    # for ONE side (the checks above).
    check("grade: two unstressed-IY finals of longer words no longer hold on "
          "the promoted finals alone, though the consonants before the IY "
          "differ (owner ruling 2026-12-07)",
          g(rv, pair("A0", "B0")) == (1, 0))
    check("final_promotion OFF: no promoted anchor — the unstressed-IY "
          "final violates again, at the default slots and at the declared "
          "tokens, while the secondary-IY final (a lexical stress) still "
          "holds",
          g(rv_off, pair("SEA", "A0")) == (1, 0)
          and g(rv_off, pair("SEA", "A0"), ends("SEA", "A0")) == (1, 0)
          and g(rv_off, pair("SEA", "P2")) == (0, 0))
    # Drawn (INSIDE0, INSIDE2): a line holding an unstressed-IY word
    # inside it, and one holding a secondary-IY word inside it.
    l0, k0, le0, l2, k2 = D.iy_inside
    sea_end = f"1.T{len(_toks_n(L['SEA']))}"
    check("NOT LINE-FINAL: a declared token mid-line is not promoted — an "
          "unstressed-IY word bound inside its line violates against the "
          "open stressed word, while a secondary-IY word there holds on "
          "its lexical stress",
          g(rv, [L["SEA"], l0], (sea_end, f"2.T{k0 + 1}")) == (1, 0)
          and g(rv, [L["SEA"], l2], (sea_end, f"2.T{k2 + 1}")) == (0, 0),
          (l0, l2))
    # Drawn (HIT, LATE): a closed word on another vowel; a word whose last
    # vowel is a lexical secondary stress that is not IY.
    check("STILL FAILS: a closed word on another vowel; a word whose last "
          "vowel is lexically stressed and is not IY (nothing is "
          "promoted); two unstressed-IY finals, and a secondary-IY with an "
          "unstressed-IY final, whose last syllables begin alike",
          g(rv, [L["SEA"], D.hit[0]]) == (1, 0)
          and g(rv, [L["SEA"], D.late[0]]) == (1, 0)
          and g(rv, pair("A0", "C0")) == (1, 0)
          and g(rv, pair("P2", "A0")) == (1, 0))

    # THE MECHANISM, at the span builder: a promoted span is offered only
    # by the declared row, only on a line-final token, and only when the
    # declaration promotes. The unstressed-IY word is inside the first
    # line (INSIDE0) and ends the second.
    phon = rv._relation_phonology()
    st = RL.build_stream([l0, le0], phon)
    decl_row = RL.declared_token_schema(RL.REGISTRY["perfect rhyme"])
    off_row = RL.declared_token_schema(RL.REGISTRY["perfect rhyme"],
                                       promote=False)
    rule = decl_row.spans[0]
    n_end = len(_toks_n(le0)) - 1
    mid = list(RL._spans_at(rule, st, st.tokens[(0, k0)], f"L0.T{k0}"))
    end = list(RL._spans_at(rule, st, st.tokens[(1, n_end)],
                            f"L1.T{n_end}"))
    check("the span builder: the word mid-line gets ONE (lexical) span, "
          "the same word line-final gets the lexical span AND the promoted "
          "final",
          [s.promoted for s in mid] == [False]
          and [s.promoted for s in end] == [False, True]
          and len(end[1].idx) == 1, ([s.idx for s in mid],
                                     [s.idx for s in end]))
    # WIDENED 2026-10-27 (end-of-day plan, #519): ~~only `perfect rhyme`
    # takes the promoted rule~~ — every schema with an END_ANCHOR member
    # does, and a schema without one keeps its REGISTRY row.
    _end = {n for n, s in RL.REGISTRY.items() if RL.END_ANCHOR in s.spans}
    check("promote=False keeps the REGISTRY row; a schema WITHOUT an "
          "END_ANCHOR member keeps it too; every schema WITH one is promoted",
          off_row is RL.REGISTRY["perfect rhyme"]
          and all(RL.declared_token_schema(s) is s
                  for n, s in RL.REGISTRY.items() if n not in _end)
          and all(RL.END_ANCHOR_PROMOTED in RL.declared_token_schema(s).spans
                  for n, s in RL.REGISTRY.items() if n in _end)
          # ~~28~~ -> 27, 2026-10-31 (M-311 F1, R2's mosaic ruling): mosaic
          # rhyme's members are both `free_run` spans read from the line end,
          # so it has no END_ANCHOR member and takes no promoted final. Its
          # anchor reads the phonology's prominence; whether a sung (promoted)
          # final should move that anchor is open for R2, not decided here.
          # REPINNED 2026-11-22: ~~27~~ -> 26, `trite rhyme` left the
          # registry (owner's ruling: the declared trite pairs come out).
          and len(_end) == 26 and "mosaic rhyme" not in _end, sorted(_end))

    def gr(r, rel2, lines):
        x = r.grade(lines, mandate([[1, 2]], n_lines=2,
                                   default_relation=rel2))
        return len(x["violations"]), len(x["refusals"])

    # BEFORE -> AFTER: these failed while the allowance was perfect rhyme's
    # alone (measured on 3e4d7e3f7: (1, 0) each) and hold now.
    check("other END_ANCHOR types take the promoted final: assonance, "
          "family rhyme and consonance hold the open stressed word with "
          "two unstressed-IY finals",
          all(gr(rv, r2, pair("SEA", w)) == (0, 0)
              for w in ("A0", "C0")
              for r2 in ("schema:assonance", "schema:family rhyme",
                         "schema:consonance")))
    # THE CONTROL IS THE `_held` WORD (C0) SINCE 2026-10-30 (M-322): a word
    # whose stressed vowel stands before R has a non-rhotic reading that
    # leaves its stressed syllable without a closing consonant, and two
    # empty closings agree (E-5 keeps empty/empty agreement), so unpromoted
    # consonance holds it under that one whole reading. C0's stressed
    # syllable keeps a closing consonant in its one reading, so the
    # promoted final is the only thing that can hold it.
    check("...and with final_promotion OFF they fail again (the word whose "
          "stressed syllable keeps its closing consonant)",
          all(gr(rv_off, r2, pair("SEA", "C0")) == (1, 0)
              for r2 in ("schema:assonance", "schema:family rhyme",
                         "schema:consonance")))
    # NEGATIVE: nothing else is weakened.
    hit = [L["SEA"], D.hit[0]]
    check("NOT WEAKENED: the closed word on another vowel still fails "
          "under every END_ANCHOR type asked; rime riche, semirhyme and "
          "pararhyme still fail the unstressed-IY final (their other "
          "channels decide); alliteration (no END_ANCHOR member) answers "
          "exactly as before",
          all(gr(rv, r2, hit) == (1, 0)
              for r2 in ("schema:perfect rhyme", "schema:assonance",
                         "schema:family rhyme", "schema:consonance"))
          and all(gr(rv, r2, pair("SEA", "A0")) == (1, 0)
                  for r2 in ("schema:rime riche", "schema:semirhyme",
                             "schema:pararhyme"))
          and gr(rv, "schema:alliteration", pair("SEA", "A0"))
          == gr(rv_off, "schema:alliteration", pair("SEA", "A0")))

def _weak_final(w):
    """-> (the last vowel without its stress, the consonants after it, the
    consonant before it) for a word with ONE reading (`_settled`) whose last
    vowel is unstressed and whose primary stress falls on an earlier vowel
    with no stress after it; None for any other word. Two such words that
    share the first two parts agree on their last, unstressed syllable."""
    ph = _settled(w)
    if not ph or _nvow(ph) < 2:
        return None
    vs = _vs(ph)
    last = vs[-1]
    if ph[last][-1] != "0" or _is_v(ph[last - 1]):
        return None
    primary = [k for k in vs if ph[k][-1] == "1"]
    if len(primary) != 1 or any(ph[k][-1] in "12" for k in vs
                                if k > primary[0]):
        return None
    return (_bare(ph[last]), ph[last + 1:], ph[last - 1])


def _stressed_vowel(w):
    ph = _settled(w)
    return next(_bare(ph[k]) for k in _vs(ph) if ph[k][-1] == "1")


def _end_word(line):
    ws = CL.words_of(line)
    return ws[-1] if ws else None


def test_a_match_on_the_last_unstressed_syllable_alone_is_not_a_rhyme():
    """The owner's ruling of 2026-12-07, chosen in answer to a question: two
    words that agree only on their last, unstressed syllable ("Not perfect
    rhyme"). Before it the screen named such a pair a perfect rhyme on the
    promoted finals of BOTH words (`relations._both_promoted_finals`), and
    `qafiya (before the radif)` heard the word before a shared last word on
    that syllable alone (`stressed_tail`).

    EVERY WORD IS DRAWN: pairs of collection lines from two files whose last
    words have one reading each and share a last unstressed syllable
    (`corpus_lines.draw_keyed_pairs`, keyed by the test's own reading of the
    dictionary, never by the engine), kept when their stressed vowels differ
    and the consonants before the shared syllable differ, so the pair is not
    refused for beginning alike. The controls are drawn the same way: two
    words alike from the stressed vowel to the end. The refrain is a drawn
    word, and each four-line draft is built from the drawn words alone.
    """
    print("\n17. a match on the last unstressed syllable alone is not a "
          "rhyme (owner ruling 2026-12-07)")
    from quality import relations as RL
    from quality import phonology as PH
    rel = "schema:perfect rhyme"

    def weak_key(line):
        got = _weak_final(_end_word(line))
        return got[:2] if got else None

    def rhyme_key(line):
        w = _end_word(line)
        ph = _settled(w)
        if not _weak_final(w):
            return None
        k = next(i for i in _vs(ph) if ph[i][-1] == "1")
        return tuple(_bare(p) for p in ph[k:])

    def kept(pairs, want, n=6):
        out, passed = [], 0
        for la, lb in pairs:
            a, b = _end_word(la), _end_word(lb)
            if a == b or (a, b) in out or (b, a) in out:
                passed += 1
                continue
            if want(a, b):
                out.append((a, b))
            else:
                passed += 1
            if len(out) == n:
                break
        return out, passed

    weak, p1 = kept(CL.draw_keyed_pairs(80, "mandate/weak_final", weak_key),
                    lambda a, b: _stressed_vowel(a) != _stressed_vowel(b)
                    and _weak_final(a)[2] != _weak_final(b)[2])
    true, p2 = kept(CL.draw_keyed_pairs(80, "mandate/weak_control",
                                        rhyme_key),
                    lambda a, b: _before_stress(a) != _before_stress(b)
                    and _before_stress(a) is not None
                    and _before_stress(b) is not None)
    print(f"          {CL.said()}; kept {len(weak)} pairs agreeing on the "
          f"last unstressed syllable alone ({p1} drawn pairs passed over) "
          f"and {len(true)} control rhymes ({p2} passed over)")
    check("the draw found six pairs of each kind",
          len(weak) == 6 and len(true) == 6, (weak, true))

    def named(pairs):
        out = {}
        for a, b in pairs:
            out[(a, b)] = LH.screen_pairs([a, b], relation=rel)[0]["named"]
        return out

    nw, nt = named(weak), named(true)
    check("the screen does not name a pair that agrees on the last "
          "unstressed syllable alone a perfect rhyme",
          bool(nw) and not any(nw.values()),
          sorted(k for k, v in nw.items() if v))
    check("...and still names two words alike from the stressed vowel on "
          "(the control)", bool(nt) and all(v is True for v in nt.values()),
          sorted(k for k, v in nt.items() if v is not True))

    refrain = CL.draw_words(1, "mandate/weak_refrain")[0]["word"]
    S = RL.REGISTRY["qafiya (before the radif)"]

    def before_refrain(a, b):
        lines = [f"{a} {refrain}", f"{b} {refrain}",
                 f"{a} {refrain}", f"{b} {refrain}"]

        def mk(ph):
            st = RL.build_stream(lines, ph, declaration={"language": "eng"})
            RL.mark_refrain_tail(st, lines=[0, 1, 2, 3])
            return st
        return RL.resolve_line_pair(S, mk(PH.get("eng")), (1, 2),
                                    RL.cached_builder(mk))[0]

    qw = {k: before_refrain(*k) for k in weak}
    qt = {k: before_refrain(*k) for k in true}
    check("`qafiya (before the radif)` does not hear the words before a "
          "shared last word rhyme on their last unstressed syllable alone",
          bool(qw) and all(v is False for v in qw.values()),
          {k: v for k, v in qw.items() if v is not False})
    check("...and still hears two words alike from the stressed vowel on "
          "(the control)", bool(qt) and all(v is True for v in qt.values()),
          {k: v for k, v in qt.items() if v is not True})


def test_eod_assigned_type_and_identical_words():
    """End-of-day plan (#519 6448819660), grader workstream: a group is held
    to its assigned type alone, an extra relation neither rescues nor
    charges it, and identical words that satisfy a type are not charged
    as REPEAT on the default route."""
    print("\nEOD. a group is held to its assigned type; identical words that "
          "satisfy a type are not charged")
    from quality.revise import Reviser
    from lyric_harness import check_scheme, Declaration
    rv = Reviser()

    def g(rel, lines):
        x = rv.grade(lines, mandate([[1, 2]], n_lines=2,
                                    **({"default_relation": rel} if rel
                                       else {})))
        return [v["why"] for v in x["violations"]], len(x["refusals"])

    # Drawn (THE ASSIGNED-TYPE SECTION): SEA's line; a line ending on
    # another open stressed-IY word that begins otherwise; another line
    # ending on SEA; a line ending on a word that shares no sound with it.
    sea = D.iy["SEA"][0]
    tree, again, ash = D.assigned
    check("an assigned type that does not hold FAILS though the pair is a "
          "basic rhyme: pararhyme on two open words of one vowel (vowels "
          "agree, so it is not pararhyme) — no basic relation rescues it",
          len(g("schema:pararhyme", [tree, sea])[0]) == 1)
    check("an assigned type that holds PASSES and the extra relations the "
          "pair also stands in are not charged: assonance on that pair",
          g("schema:assonance", [tree, sea]) == ([], 0))
    same = [sea, again]
    check("identical end words, no assigned type: they satisfy a type "
          "(repetition), so grade() charges no REPEAT (it did on 3e4d7e3f7)",
          g(None, same) == ([], 0), g(None, same))
    check("...the trial grade agrees",
          rv.grade(same, mandate([[1, 2]], n_lines=2),
                   _verdicts_only=True)["violations"] == [])
    check("...and check_scheme agrees",
          check_scheme(rv.lex, same, "AA", Declaration())["violations"]
          == [])
    check("NOT WEAKENED: a pair that stands in no type still fails",
          len(g(None, [sea, ash])[0]) == 1)
    # #519 finding b (2026-10-27): the same at words bound off the line end.
    # Drawn (SAME_TOKEN): two lines holding one word inside them, and a
    # control line that opens as the first does, shares nothing else with
    # it, and holds an unrelated word inside it.
    l1, l2, l3, k, j, i = D.same_token
    mid = [l1, l2]
    at, other = [f"1.T{k + 1}", f"2.T{j + 1}"], [f"1.T{k + 1}", f"2.T{i + 1}"]

    def gm(rel, lines, slots):
        x = rv.grade(lines, mandate([slots], n_lines=2,
                                    **({"default_relation": rel} if rel
                                       else {})))
        return [v["why"] for v in x["violations"]], len(x["refusals"])
    check("identical words bound inside both lines, no assigned type: they "
          "satisfy repetition there, so no REPEAT is charged",
          gm(None, mid, at) == ([], 0), (mid, at, gm(None, mid, at)))
    check("...as assigning schema:repetition already answered",
          gm("schema:repetition", mid, at) == ([], 0))
    check("...and the trial grade agrees",
          rv.grade(mid, mandate([at], n_lines=2),
                   _verdicts_only=True)["violations"] == [])
    check("NOT WEAKENED: different words bound there still fail",
          len(gm(None, [l1, l3], other)[0]) == 1,
          ([l1, l3], other, gm(None, [l1, l3], other)))


def test_holorhyme_reads_every_syllable_of_both_lines():
    """§17 — bug hunt F20 (2026-11-21): the brief says each line of a
    holorhyme is the whole line, every syllable in order, matched from the
    last syllables, and made of different words. The judge left out the
    longer line's syllables that had no partner, so a line and the same
    line less its first word passed: a near-repeat certified as holorhyme.

    Every witness is drawn by seed from the whole dictionary: words that
    share their one reading with a differently spelled word. A line of
    them and the same sounds spelled the other way is a holorhyme; the
    line against itself less its first word, or with one more word in
    front, is not, in either order; the line against itself is not."""
    print("\n17. holorhyme reads every syllable of both lines (bug hunt F20)")
    import random
    by_sound = {}
    for w, rs in _R.lex.entries.items():
        if w.isalpha() and w.islower() and len(w) > 1 and len(rs) == 1:
            by_sound.setdefault(tuple(rs[0]), []).append(w)
    homs = sorted(sorted(ws) for ws in by_sound.values() if len(ws) > 1)
    rng = random.Random(2026112120)

    def judged(a, b):
        g = _R.grade([a, b], mandate([["1", "2"]], n_lines=2,
                                     default_relation="schema:holorhyme"))
        return g["refusals"], g["violations"]

    passed_bad, control_bad, same_bad = [], [], []
    for _ in range(6):
        picks = rng.sample(homs, rng.randint(3, 5) + 1)
        line = " ".join(p[0] for p in picks[1:])
        other = " ".join(p[1] for p in picks[1:])
        trimmed = line.split(" ", 1)[1]
        longer = picks[0][0] + " " + line
        for a, b in ((line, trimmed), (trimmed, line),
                     (longer, line), (line, longer)):
            refused, violated = judged(a, b)
            if refused or not violated:
                passed_bad.append((a, b, refused))
        refused, violated = judged(line, other)
        if refused or violated:
            control_bad.append((line, other, refused, violated))
        refused, violated = judged(line, line)
        if refused or not violated:
            same_bad.append((line, refused))
    check("holorhyme reads every syllable of both lines (bug hunt F20): a "
          "line against itself less its first word, or with one more word "
          "in front, is not a holorhyme in either order",
          not passed_bad, str(passed_bad[:2]))
    check("the same sounds spelled as different words are a holorhyme, and "
          "a line against itself is not",
          not control_bad and not same_bad,
          f"controls {control_bad[:2]}; identical {same_bad[:2]}")


if __name__ == "__main__":
    for fn in (test_vocabulary, test_judge, test_mandate_coordinate,
               test_grade_routing, test_position_is_declared,
               test_mandate_level_default,
               test_reopen_carries_what_it_is_not_declaring,
               test_the_schema_namespace_is_judged,
               test_identity_is_the_schemas_own_ruling,
               test_the_drawable_pool_holds_through_the_grade_route,
               test_the_type_judge_past_one_syllable,
               test_the_default_door_reads_normative,
               test_every_drawable_schema_answers_its_own_example,
               test_e2_default_grade_reaches_the_registry,
               test_the_edge_label_carries_two_relations_over_one_pair,
               test_m319_declared_perfect_rhyme_admits_the_promoted_final,
               test_a_match_on_the_last_unstressed_syllable_alone_is_not_a_rhyme,
               test_eod_assigned_type_and_identical_words,
               test_holorhyme_reads_every_syllable_of_both_lines):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("a mandate names the relation it wants — richer than a wider "
          "global set, and stricter than the door it replaces")
