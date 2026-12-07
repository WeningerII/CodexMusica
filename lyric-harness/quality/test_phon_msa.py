#!/usr/bin/env python3
"""Regressions for Malay (quality/phonology/msa.py) — the pantun's ABAB.

The load-bearing tests here are the REFUSALS and the ORTHOGRAPHY, because
those are where this module can be silently wrong:

  * `ng ny sy` are ONE consonant. A per-character loop corrupts every coda in
    the language, and /ŋ/ is the commonest rhyme coda in this corpus.
  * a 1900 spelling and its modern twin must behave AS DECLARED — a vowel
    written two ways inside the rime is a refusal, a consonant written two
    ways is one word, and a prefix vowel written two ways rhymes while
    syllabifying differently.
  * out-of-inventory returns None, never False.
  * a shared final LETTER is not a rhyme.

NOTHING SUNG IS TYPED HERE OUTSIDE ONE MARKED BLOCK (the owner's rule of
1 Dec 2026). Every other line and every word is read from the staged file
`corpus/song/msa_skeat_pantun.txt`:
Skeat, *Malay Magic* (Macmillan, 1900), public domain, declared in
data/sources.tsv as `GITenberg/Malay-Magic_47873#pantun-abab`.

  * A WORD is named by its row in that file and its place in the row (`_w`).
    The row is cited with the first ten hex digits of its sha256
    (`corpus_lines.cite`), so a corpus edit that moves or changes the row
    fails by name instead of grading other text.
  * ITS ANSWER WAS CHECKED BY HAND, and is written as the places where the
    word is cut into syllables (`_cut`) once the spelling folds the module
    declares are applied (`_plain`). The word is not typed a second time.
  * A FORM THE BOOK DOES NOT PRINT (a modern spelling, a joined form, a word
    in another script) is built from a cited word by the spelling rule the
    check is about.
  * THE QUATRAINS are the 79 blocks of the staged file listed in
    `FIRST_ROWS`, read whole and pinned by one digest.

THE UNSTAGED BLOCK, typed, and kept pending the owner's word. This file used
to type 82 quatrains. 79 of them stand word for word in the staged file and
are read from it. Three stand nowhere under `corpus/` (places 6, 36 and 77 of
the 82): the staged file kept only quatrains that pass under
editorial_parentheses='drop' (its own header), and two of the three are the
only quatrains whose end word is an editor's parenthesis. Those two give the
recorded 80 of 82 under 'drop' (82 of 82 under 'keep'; data/sources.tsv row
`NOTE:pantun-abab-vs-null`), a known answer the collection cannot recompute.
So the three stay typed in `UNSTAGED`, exactly as they were before the
conversion, and §10 checks the recorded answer over the 82 again. Every other
figure is measured over the 79 staged quatrains, and §9 shows the setting
changing an end word on the one staged row that ends in an editor's
parenthesis. The owner rules whether the three are staged or dropped.

A test built only from invented words proves self-consistency, not correctness
(doctrine 37).

Run: python3 quality/test_phon_msa.py
"""

import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality.corpus_lines import cite  # noqa: E402
from quality.phonology import Unsupported  # noqa: E402
from quality.phonology import msa  # noqa: E402

M = msa.Malay()

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _raises(fn):
    """-> True if fn() raises. Used where the contract is a REFUSAL."""
    try:
        fn()
    except Exception:
        return True
    return False


# ---------------------------------------------------------------------------
# The staged file, and how a check names a word of it.
# ---------------------------------------------------------------------------
PANTUN = "song/msa_skeat_pantun.txt"

#: Every row of the staged file a check below cites, by its number, with the
#: first ten hex digits of the sha256 of the row as the file holds it.
ROWS = {
    74: "a7d4f34077", 76: "413c715d90", 94: "74e5adac13", 95: "c1323a2fac",
    96: "0ad0209ae9", 97: "d0f4d3519b", 104: "3ea9d344fe", 106: "7d46a65581",
    115: "dc9d60f42c", 137: "a22e048388", 145: "dfb260ebd3",
    147: "6628e595ba", 164: "5dc36441a1", 165: "10e9ce0a3d",
    166: "0ecf19ebb8", 175: "0f0a7e87b8", 186: "925d96d243",
    227: "95a6268a9f", 234: "355c256446", 235: "1181110263",
    236: "524186200f", 305: "51386554e0", 324: "766e4adf3a",
    326: "bd693e0921", 327: "91e65c460c", 334: "fddf5a2548",
    347: "fd46b155a3", 377: "79a41e15b2", 385: "b61be81858",
    386: "84e8fa36b9", 396: "b7f06046a1", 397: "c04056ef44",
    465: "53019c8669", 467: "636cb03269", 475: "7dbeb48b64",
    477: "2018ea3288", 484: "c61d993d01", 485: "9a796b38de",
    486: "a2c9b0602c", 515: "a5df801812", 584: "e0600d1dd3",
    586: "4d0ebbc0a7", 596: "733155b6c7", 615: "b112266701",
    694: "40981ec80a", 695: "642d364dfd", 696: "c9f1bb2f24",
    754: "70f7d8eb50", 756: "e3d8455439", 775: "9f3b22944d",
    776: "6cc17e9a47", 777: "5bbfe9a2e4", 797: "ff337efa78",
    807: "fde64fee58", 817: "f6a18d6967", 836: "f92e172feb",
    857: "4ac52f11da", 974: "443d03af3a", 985: "bfa8d2bbd0",
    987: "ba8a3e48e7", 1174: "589ca57a38", 1176: "58f7f3775d",
}

#: The punctuation dropped from a word's two edges. The apostrophe, the
#: backtick and the hyphen are letters of this spelling and stay.
_EDGE = ",.;:!?\"()[]"

#: The curly apostrophe, and three Cyrillic letters (be, u, er): characters
#: the book does not print, written by code point so no word is typed.
_CURLY = chr(0x2019)
_CYRILLIC = "".join(chr(c) for c in (0x431, 0x443, 0x440))


def _row(n):
    """-> row n of the staged file, cited: a row that has moved or changed
    raises `corpus_lines.CitationMoved`."""
    return cite(PANTUN, n, ROWS[n])


def _w(n, k=-1):
    """-> word k of row n, the last word when k is left out: the row split
    at spaces, each piece without the punctuation at its edges. A footnote
    marker and a bracketed word each count as a word."""
    return [w for w in (t.strip(_EDGE) for t in _row(n).split()) if w][k]


def _plain(word, *swaps, drop=""):
    """-> `word` in lower case, each (old, new) of `swaps` applied in order,
    then every character of `drop` removed: the letters its syllables are
    printed in once the folds a check names are applied by hand."""
    text = word.lower()
    for old, new in swaps:
        text = text.replace(old, new)
    return "".join(c for c in text if c not in drop)


def _last(word, old, new):
    """-> `word` in lower case with its LAST `old` written `new`."""
    text = word.lower()
    at = text.rindex(old)
    return text[:at] + new + text[at + len(old):]


def _first(word, old, new):
    """-> `word` in lower case with its FIRST `old` written `new`."""
    return word.lower().replace(old, new, 1)


def _cut(text, *at):
    """-> `text` cut before each letter position of `at`, the pieces joined
    by dots: the notation `_syl` prints. The positions were checked by hand
    for each cited word."""
    edges = (0,) + at + (len(text),)
    return ".".join(text[a:b] for a, b in zip(edges, edges[1:]))


def _syl(w):
    return ".".join(s.text for s in M.syllabify(w))


# ---------------------------------------------------------------------------
# The quatrains: 79 blocks of the staged file, each four rows running, named
# by the number of its first row. They are the quatrains this file used to
# type, less the three the collection does not hold (see the module text).
# Footnote markers, editorial brackets and parentheses are part of the rows
# as printed -- the printing is part of the test.
# ---------------------------------------------------------------------------
FIRST_ROWS = (
    94, 104, 164, 174, 184, 234, 244, 254, 264, 274, 284, 294, 314, 324, 334,
    364, 374, 384, 394, 404, 414, 464, 474, 484, 494, 514, 524, 544, 554, 574,
    584, 594, 604, 634, 664, 694, 704, 724, 734, 744, 754, 764, 774, 794, 804,
    814, 824, 844, 854, 864, 874, 914, 934, 974, 994, 1004, 1014, 1024, 1054,
    1064, 1094, 1104, 1114, 1124, 1134, 1144, 1154, 1164, 1174, 1184, 1194,
    1204, 1214, 1224, 1264, 1304, 1334, 1344, 1354)

#: The first sixteen hex digits of the sha256 of those 316 rows as the file
#: holds them, joined by newlines. `corpus_lines` has no call that returns a
#: block by its row, so the rows are read here and pinned whole, which does
#: for the population what `cite` does for one row.
QUATRAINS_SHA = "0899597413a4a128"


def _quatrains():
    path = os.path.join(HERE, "..", "corpus", *PANTUN.split("/"))
    with open(path, encoding="utf-8") as f:
        rows = f.read().split("\n")
    held = [rows[r - 1:r + 3] for r in FIRST_ROWS]
    got = hashlib.sha256("\n".join(
        row for q in held for row in q).encode("utf-8")).hexdigest()[:16]
    if got != QUATRAINS_SHA:
        raise ValueError(
            f"corpus/{PANTUN}: the {len(FIRST_ROWS)} quatrains this test "
            f"reads have moved or changed (sha256 {got}; pinned "
            f"{QUATRAINS_SHA})")
    return [[row.strip() for row in q] for q in held]


QUATRAINS = _quatrains()


def _quatrain(first_row):
    """-> the quatrain whose first row is `first_row`."""
    return QUATRAINS[FIRST_ROWS.index(first_row)]


def bracket_quatrain():
    """-> a quatrain built as the book prints an editor's reading: the first
    staged quatrain, its second line replaced by its first line followed by
    the second line's own end word in round brackets. Under
    editorial_parentheses='drop' its B pair no longer rhymes; under 'keep'
    it does. The recorded 80 of 82 rests on two printed quatrains of this
    kind, which the collection does not hold (`UNSTAGED`); this one shows
    the same effect from staged rows alone."""
    q = _quatrain(94)
    return [q[0], f"{q[0]} ({_w(95)})", q[2], q[3]]


# -- THE UNSTAGED BLOCK: STILL TYPED, and it waits on the owner's word -------
#: The three quatrains of the recorded 82 that are still typed, because the
#: collection does not hold them. They are typed exactly as before the
#: conversion, each under the place (from 1) it had among the 82. Places 36
#: and 77 end a line on an editor's parenthesis. The owner rules whether
#: they are staged or dropped; no new check may lean on them.
UNSTAGED = {
    6: [
        "Do' Ding, [859] punei Do'ding",
        'Katiga punei Madukara; [860]',
        'Patah ranting, tindeh ranting,',
        'Pulang `adat sedia kala.',
    ],
    36: [
        'Lada kechil, lada hitam [966]',
        'Sampei ka tunggul muda Peri [967]',
        'Adek yang kechil, adek yang hitam [968]',
        'Si Anu terkena sambar (ini).',
    ],
    77: [
        'Tatang puan, tatang cherana',
        'Tatang dengan tunjang nyiris (nyirih)',
        'Datang-lah tuan datang-lah nyawa',
        'Datang-lah dudok makan sirih.',
    ],
}
# -- end of the unstaged block's fixtures ------------------------------------


def recorded_82():
    """-> the 82 quatrains in their recorded order: the 79 staged ones in the
    order of `FIRST_ROWS`, with the three typed ones at their old places."""
    held = list(QUATRAINS)
    for place in sorted(UNSTAGED):
        held.insert(place - 1, UNSTAGED[place])
    return held


# ---------------------------------------------------------------------------


def test_digraphs_are_single_consonants():
    print("\n1. ng / ny / sy are ONE consonant — on real corpus words")
    # Row 97 closes the first quatrain on its A-rhyme, a word with `ngg`
    # between vowels. Split ng into n+g and its coda becomes ('n','g'), which
    # corrupts the commonest rhyme coda in the language while still looking
    # like a plausible syllabification.
    w = _w(97)
    s = M.syllabify(w)
    check("ngg between vowels: cut after the first vowel and after ng "
          "(row 97)", _syl(w) == _cut(_plain(w), 2, 6), _syl(w))
    check("its ng coda is ONE unit, not ('n','g')", s[1].coda == ("ng",),
          str(s[1].coda))
    w = _w(776)
    check("ngg reads ng + g, so the cut falls between them (row 776)",
          _syl(w) == _cut(_plain(w), 4), _syl(w))
    # Row 836 ends on a word that ny opens.
    w = _w(836)
    s = M.syllabify(w)
    check("word-initial ny: one cut, after the first vowel (row 836)",
          _syl(w) == _cut(_plain(w), 3), _syl(w))
    check("its ny onset is ONE unit", s[0].onset == ("ny",), str(s[0].onset))
    # Row 397 ends on a word with ny between vowels.
    w = _w(397)
    s = M.syllabify(w)
    check("ny between vowels: the cut falls before ny (row 397)",
          _syl(w) == _cut(_plain(w), 2), _syl(w))
    check("that ny is an onset, not a coda+onset",
          s[1].onset == ("ny",) and s[0].coda == (),
          str((s[0].coda, s[1].onset)))
    # Row 175 ends on a word Straits spells with sh and modern spelling with
    # sy: ONE /ʃ/ either way.
    w = _w(175)
    modern = _plain(w, ("sh", "sy"))
    check("Straits sh is one consonant, printed sy (row 175)",
          _syl(w) == _cut(modern, 4), _syl(w))
    check("sh and modern sy give the SAME units",
          msa.units(_plain(w)) == msa.units(modern),
          f"{msa.units(_plain(w))} vs {msa.units(modern)}")
    # The counter-case: nj is NOT a digraph in this orthography.
    w = _w(137)
    check("nj is n + j, so a cut falls between them (row 137; not a /ɲ/ "
          "onset)", _syl(w) == _cut(_plain(w), 3, 5), _syl(w))


def test_ng_is_the_rhyme_coda_that_matters():
    print("\n2. the ng coda decides real pantun rhymes")
    # The first quatrain (rows 94-97): its A pair rhymes on -ing, its B pair
    # on -il.
    check("the first quatrain's A pair rhymes (rows 94, 96)",
          M.rhymes(_w(94), _w(96)) is True, str(M.rhymes(_w(94), _w(96))))
    check("the first quatrain's B pair rhymes (rows 95, 97)",
          M.rhymes(_w(95), _w(97)) is True)
    # Rows 754 and 756: two DIFFERENT words sharing the -ong rime.
    check("two different words on -ong rhyme (rows 754, 756)",
          M.rhymes(_w(754), _w(756)) is True)
    check("-ing does not rhyme -ang (row 96, its last and first words)",
          M.rhymes(_w(96), _w(96, 0)) is False)


def test_out_of_inventory_is_none_not_false():
    print("\n3. unknown never produces an answer (commitment 2)")
    # Skeat's footnote markers are printed inside the verse lines: row 104
    # ends on one.
    marker = _row(104).split()[-1]
    digits = marker.strip("[]")
    plain = _w(74, 1)
    check("row 104 ends on a footnote marker",
          marker.startswith("[") and marker.endswith("]")
          and digits.isdigit(), marker)
    check("a footnote marker syllabifies to []", M.syllabify(marker) == [])
    check("digits syllabify to []", M.syllabify(digits) == [])
    check("rhymes() on an unreadable word is None, not False",
          M.rhymes(digits, plain) is None, str(M.rhymes(digits, plain)))
    check("alliterates() on an unreadable word is None, not False",
          M.alliterates(digits, plain) is None)
    # The same word with its first three letters in Cyrillic.
    mixed = _CYRILLIC + plain[3:]
    check("a word with Cyrillic letters is out of inventory",
          M.syllabify(mixed) == [])
    check("rhymes() against it is None", M.rhymes(mixed, plain) is None)
    # One unreadable part refuses the WHOLE word: the readable word, a
    # hyphen, and its Cyrillic-lettered copy.
    seamed = plain + "-" + mixed
    check("a hyphenated word with one unreadable half refuses whole",
          M.syllabify(plain) != [] and M.syllabify(seamed) == [],
          str(M.syllabify(seamed)))
    # A complex CODA is out of the (C)V(C) shape and refuses. The first word
    # of row 974 is the one word in all the quatrains that does: a Dutch loan
    # whose medial cluster needs a complex ONSET, and native Malay has none,
    # so the module will not invent a split. It opens five quatrains and is
    # never a rhyme word, so the cost is 5 syllable COUNTS and zero rhyme
    # verdicts. Refusing beats special-casing one loanword.
    check("a complex medial cluster refuses rather than guessing (row 974)",
          M.syllabify(_w(974, 0)) == [])
    a, b = _w(817, 2), _w(586)
    check("but a word-initial cluster is ACCEPTED — the onset is not a rime "
          "(rows 817, 586)",
          _syl(a) == _cut(_plain(a)) and _syl(b) == _cut(_plain(b), 3, 5, 7),
          f"{_syl(a)} / {_syl(b)}")


def test_straits_and_modern_behave_as_declared():
    print("\n4. a 1900 spelling against its modern twin — AS DECLARED")
    # DECLARED: the module reads Straits natively and does NOT modernise the
    # rime, because the Straits -o- IS the surface allophone of /u/ in a final
    # closed syllable. Where the two orthographies differ INSIDE the rime it
    # refuses; where they differ outside it, it decides normally.
    ong = _w(74, 1)                      # a Straits word on -ong
    ung = _last(ong, "o", "u")           # its modern twin on -ung
    check("-ong against its modern -ung twin -> None (o~u inside the rime; "
          "row 74)", M.rhymes(ong, ung) is None, str(M.rhymes(ong, ung)))
    ek = _w(235, 2)                      # a Straits word on -ek
    ik = _last(ek, "e", "i")             # its modern twin on -ik
    check("-ek against its modern -ik twin -> None (e~i inside the rime; "
          "row 235)", M.rhymes(ek, ik) is None, str(M.rhymes(ek, ik)))
    hamzah, k = _w(115, 2), _w(386, 0)
    check("final -o' against final -ok -> None (Straits writes final /ʔ/ "
          "both ways; rows 115, 386)", M.rhymes(hamzah, k) is None,
          str(M.rhymes(hamzah, k)))
    # ...and the refusal is NOT a blanket one. Two Straits -ong words are a
    # confident True; a genuinely different rime is a confident False.
    check("two Straits -ong words -> True (same spelling, same rime; rows "
          "74, 754)", M.rhymes(ong, _w(754)) is True)
    check("-ong against -ok -> False (different coda, decided; rows 74, "
          "615)", M.rhymes(ong, _w(615, 1)) is False)
    # ch and modern c differ only in a NOTATIONAL consonant fold, so the two
    # spellings are one word here (row 327 ends on the Straits one).
    ch = _w(327)
    c = _plain(ch, ("ch", "c"))
    check("the ch spelling and the c spelling give identical syllables "
          "(row 327)", _syl(ch) == _syl(c) == _cut(c, 2), _syl(ch))
    check("ch against c is REPEAT, not two words that sound alike",
          "REPEAT" in M.relation_type(ch, c), str(M.relation_type(ch, c)))
    # ka- / ke- is the pepet, and it is NOT folded: it cannot reach a rime.
    ka = _w(165, 0)
    ke = _first(ka, "a", "e")
    check("ka- against ke- rhyme (the swap is outside the rime; row 165)",
          M.rhymes(ka, ke) is True)
    check("...while syllabify shows the difference it did not fold",
          _syl(ka) == _cut(_plain(ka), 2, 4) and _syl(ke) == _cut(ke, 2, 4)
          and _syl(ka) != _syl(ke), f"{_syl(ka)} / {_syl(ke)}")
    # Row 326 holds the Straits pronoun that modern spelling opens with e.
    old = _w(326, 2)
    check("the Straits pronoun and its modern twin rhyme (the swap is in "
          "the penult; row 326)",
          M.rhymes(old, _first(old, "a", "e")) is True)
    # ei is /ai/ word-finally: rows 1174 and 1176 end on it.
    a, b = _w(1174), _w(1176)
    check("two words rhyme on the Straits -ei = /ai/ (rows 1174, 1176)",
          M.rhymes(a, b) is True)
    check("final -ei is ONE final syllable, printed -ai, not two",
          _syl(a) == _cut(_last(a, "ei", "ai"), 4), _syl(a))
    medial = _w(584, 1)
    check("...but medial ei is NOT rewritten (it keeps its hiatus; row 584)",
          _syl(medial) == _cut(_plain(medial, drop="`"), 1, 3, 4),
          _syl(medial))


def test_a_shared_final_letter_is_not_a_rhyme():
    print("\n5. sharing a final LETTER is not sharing a rime")
    # All real words from the quatrains. Same final letter, different rime.
    for name, a, b in (
            ("both end -h (rows 324, 385)", _w(324, 0), _w(385, 1)),
            ("both end -h (rows 327, 385)", _w(327), _w(385, 1)),
            ("both end -t (rows 234, 695)", _w(234), _w(695)),
            ("both end -n (rows 235, 974)", _w(235), _w(974)),
            ("both end -g (rows 74, 96)", _w(74, 1), _w(96)),
            ("vowel against vowel (rows 76, 836)", _w(76), _w(836))):
        check(f"{name}: do NOT rhyme", M.rhymes(a, b) is False,
              str(M.rhymes(a, b)))
    # ...and the real pairs from the same quatrains DO.
    for name, a, b in (
            ("-ah (rows 515, 324)", _w(515), _w(324, 0)),
            ("-ut (rows 234, 236)", _w(234), _w(236)),
            ("-un (rows 235, 147)", _w(235), _w(147, 3)),
            ("-ah (rows 334, 327)", _w(334), _w(327)),
            ("-ong (rows 475, 477)", _w(475, 3), _w(477))):
        check(f"real pair on {name} rhymes", M.rhymes(a, b) is True)


def test_the_apostrophe_is_two_marks():
    print("\n6. the apostrophe — hamzah, apheresis, syncope")
    # HAMZAH, word-final: a real coda (row 347 opens with such a word).
    w = _w(347, 0)
    s = M.syllabify(w)
    check("a final hamzah is a GLOTTAL CODA of its one syllable (row 347)",
          len(s) == 1 and s[0].coda == ("'",), str(s))
    w = _w(166, 1)
    check("a final hamzah stays in the last syllable (row 166)",
          _syl(w) == _cut(_plain(w), 3), _syl(w))
    check("the final hamzah is in the rime, so the word does not rhyme "
          "itself without it", M.rhymes(w, w[:-1]) is False)
    # HAMZAH between vowels: forces a break (row 377).
    w = _w(377, 1)
    check("a hamzah between vowels blocks the merge: TWO syllables (row "
          "377)", _syl(w) == _cut(_plain(w), 2), _syl(w))
    w = _w(695, 1)
    check("the hamzah opens the third of four syllables (row 695)",
          _syl(w) == _cut(_plain(w), 2, 4, 6), _syl(w))
    w = _w(396, 0)
    check("a hamzah before a consonant is a coda (row 396)",
          _syl(w) == _cut(_plain(w), 3, 5), _syl(w))
    # APHERESIS, word-initial: nothing is pronounced (rows 186 and 397).
    w = _w(186, 1)
    check("an initial apostrophe is not read (row 186)",
          _syl(w) == _cut(_plain(w, drop="'")), _syl(w))
    w = _w(397, 1)
    check("an initial apostrophe is not read (row 397)",
          _syl(w) == _cut(_plain(w, drop="'")), _syl(w))
    w = _w(797, 3)
    check("after a hyphen the clitic's apostrophe is not read, and the rime "
          "is the clitic's (row 797)",
          _syl(w) == _cut(_plain(w, drop="-'"), 2, 4), _syl(w))
    check("two words rhyme on that clitic (rows 694, 696)",
          M.rhymes(_w(694), _w(696)) is True)
    # SYNCOPE, medial after a consonant: the word splits there.
    w = _w(987)
    check("a medial apostrophe after a consonant splits the word there "
          "(row 987)", _syl(w) == _cut(_plain(w, drop="'"), 1, 4), _syl(w))
    check("and the word rhymes on its last vowel (rows 987, 985)",
          M.rhymes(w, _w(985)) is True)
    # `ayn folds to the same glyph and, being word-initial, drops.
    w = _w(104, 2)
    check("an initial `ayn is not read (row 104)",
          _syl(w) == _cut(_plain(w, drop="`"), 2, 4), _syl(w))
    w = _w(857, 2)
    check("an initial `ayn is not read (row 857)",
          _syl(w) == _cut(_plain(w, drop="`"), 1), _syl(w))
    # Doctrine 26: a curly apostrophe must not change any of the above.
    final, initial = _w(166, 1), _w(186, 1)
    check("U+2019 behaves exactly as ASCII ' (doctrine 26)",
          _syl(final.replace("'", _CURLY)) == _syl(final)
          and _syl(initial.replace("'", _CURLY)) == _syl(initial)
          and _CURLY in final.replace("'", _CURLY),
          f"{_syl(initial.replace(chr(39), _CURLY))} vs {_syl(initial)}")


def test_the_hyphen_blocks_resyllabification():
    print("\n6b. the hyphen is a SEAM here, not a joiner (doctrine 65)")
    # Welsh deletes the hyphen and lets the letters resyllabify; Finnish keeps
    # it as a compound seam that blocks resyllabification. Malay is Finnish's
    # case and the corpus proves it: the first word of row 94 is a
    # reduplication of two whole words, and deleting the seam moves the last
    # consonant of the first across it. Both readings are defensible in the
    # abstract; only one is right for this language, and it is derived, not
    # ported.
    w = _w(94, 0)
    joined = _plain(w, drop="-")
    check("a reduplication keeps its seam: the first half's last consonant "
          "stays its coda (row 94)", _syl(w) == _cut(joined, 1, 4, 5),
          _syl(w))
    check("...and the Welsh rule would move that consonant across",
          _syl(joined) == _cut(joined, 1, 3, 5), _syl(joined))
    # The Straits clitic hyphen is the other use, and there the seam happens
    # to be invisible -- which is why it had to be checked rather than assumed.
    w = _w(236)
    joined = _plain(w, drop="-")
    check("a clitic's hyphen changes nothing: with and without it the "
          "syllables agree (row 236)",
          _syl(w) == _syl(joined) == _cut(joined, 2, 4),
          f"{_syl(w)} / {_syl(joined)}")
    check("the last hyphenated element carries the rime (rows 94, 96; "
          "rows 227, 807)",
          M.rhymes(_w(94), _w(96)) is True
          and M.rhymes(_w(227), _w(807)) is True)


def test_diphthongs_are_word_final_only():
    print("\n7. ai / au / oi are diphthongs word-finally and hiatus elsewhere")
    for name, w, at in (
            ("final ai is one syllable (row 485)", _w(485), (2,)),
            ("ai before a consonant is two (row 145)", _w(145, 3), (2,)),
            ("au before a consonant is two (row 486)", _w(486, 1), (2,)),
            ("au before a consonant is two (row 164)", _w(164, 0), (2,))):
        check(name, _syl(w) == _cut(_plain(w), *at), _syl(w))
    w = _w(386, 1)
    check("final au is one syllable (row 386)",
          _syl(w) == _cut(_plain(w, drop="'")), _syl(w))
    a, b = _w(465), _w(467)
    check("two words rhyme on -ar, ua never a diphthong (rows 465, 467)",
          M.rhymes(a, b) is True and _syl(a) == _cut(_plain(a), 2), _syl(a))
    a, b = _w(775), _w(777)
    check("two words rhyme on -a, ia never a diphthong (rows 775, 777)",
          M.rhymes(a, b) is True and _syl(a) == _cut(_plain(a), 3, 5),
          _syl(a))


def test_prominence_is_refused():
    print("\n8. Malay supplies no stress binary, and says so")
    w = _w(74, 1)
    check("prominences() raises Unsupported",
          _raises(lambda: M.prominences(w)))
    try:
        M.prominences(w)
    except Unsupported as e:
        check("...and the refusal names the syllable grid instead",
              "syllable" in str(e).lower(), str(e)[:80])
    check("every syllable carries prominence None, not 0",
          all(s.prominence is None for s in M.syllabify(_w(97))))
    check("grid_unit is the syllable", M.grid_unit == "syllable")
    check("prominence_rule says NONE out loud",
          M.prominence_rule.startswith("NONE"), M.prominence_rule[:40])


def test_end_word_reads_skeat_not_the_printer():
    print("\n9. the printed line has three editorial layers")
    # Rows 104 and 106 are one line printed twice, each copy ending on its
    # own footnote marker.
    name = _plain(_w(104, 2), ("`", "'"))
    check("a footnote marker is not the end word (row 104)",
          M.end_word(_row(104)) == name, str(M.end_word(_row(104))))
    check("...and the two footnoted copies still rhyme (rows 104, 106)",
          _row(104) != _row(106)
          and M.rhymes(M.end_word(_row(104)), M.end_word(_row(106))) is True)
    # Row 486 ends on a rhyme word the editor put in brackets.
    check("an editorial BRACKET around the rhyme word keeps it (row 486)",
          "[" in _row(486).split()[-1]
          and M.end_word(_row(486)) == _plain(_w(486)),
          str(M.end_word(_row(486))))
    check("...so that quatrain's A-rhyme resolves (rows 484, 486)",
          M.rhymes(_w(484), _w(486)) is True)
    # Row 596 is a gloss, bracketed whole.
    check("a bracketed gloss line still yields a word (row 596)",
          _row(596).startswith("[") and _row(596).endswith("]")
          and M.end_word(_row(596)) == _plain(_w(596)))
    # The declared parameter. It changes the answer, so it is named. Row 305
    # is the one staged row that ends in an editor's parenthesis: the poet's
    # word, then the editor's reading of it in round brackets.
    ln = _row(305)
    poets, editors = _plain(_w(305, -3)), _plain(_w(305))
    check("row 305 ends in a parenthesis that holds another word",
          ln.endswith(")") and poets != editors, ln[-14:])
    check("editorial_parentheses='drop' takes the poet's word",
          M.end_word(ln, "drop") == poets, str(M.end_word(ln, "drop")))
    check("editorial_parentheses='keep' takes the editor's",
          M.end_word(ln, "keep") == editors, str(M.end_word(ln, "keep")))
    check("the default is the conservative reading",
          msa.EDITORIAL_PARENTHESES == "drop", msa.EDITORIAL_PARENTHESES)


def test_abab_over_the_staged_79():
    print("\n10. the ABAB pattern over the 79 staged Skeat quatrains")
    check("79 quatrains of four lines are read",
          len(QUATRAINS) == 79 and all(len(q) == 4 for q in QUATRAINS),
          str(len(QUATRAINS)))
    rates = {}
    for mode in ("drop", "keep"):
        conf = [M.abab(q, editorial_parentheses=mode)["confirmed"]
                for q in QUATRAINS]
        rates[mode] = (conf.count(True), conf.count(False), conf.count(None))
        n = conf.count(True)
        print(f"          {mode:5s}: {n}/{len(QUATRAINS)} confirmed "
              f"({n / len(QUATRAINS):.1%}), {conf.count(False)} refuted, "
              f"{conf.count(None)} undecidable")
    check("under 'keep' every one of the 79 confirms",
          rates["keep"] == (79, 0, 0), str(rates["keep"]))
    # The recorded 80 of 82 under 'drop' rests on two quatrains whose end
    # word is an editorial parenthesis. The collection holds neither, so none
    # of the 79 is refuted under 'drop' either; the recorded answer is
    # checked on the 82 below.
    check("under the default 'drop' every one of the 79 confirms too",
          rates["drop"] == (79, 0, 0), str(rates["drop"]))
    check("no quatrain is UNDECIDABLE — the merger refusal never fires here",
          rates["drop"][2] == 0 and rates["keep"][2] == 0)
    # UNSTAGED BLOCK: the next three checks read the three typed quatrains,
    # kept pending the owner's word. They are the recorded answer over the
    # 82, in the recorded order.
    all82 = recorded_82()
    rates82 = {}
    for mode in ("drop", "keep"):
        conf = [M.abab(q, editorial_parentheses=mode)["confirmed"]
                for q in all82]
        rates82[mode] = (conf.count(True), conf.count(False),
                         conf.count(None))
    check("under 'keep' every one of the 82 confirms",
          rates82["keep"] == (82, 0, 0), str(rates82["keep"]))
    check("under the default 'drop' 80 of 82 confirm — the 2 that do not are "
          "the two whose end word IS an editorial parenthesis",
          rates82["drop"] == (80, 2, 0), str(rates82["drop"]))
    # Name them, so the disagreement with the recorded 82 is legible and
    # nobody is tempted to tune it away (doctrine 25, doctrine 58).
    off = [i for i, q in enumerate(all82)
           if M.abab(q)["confirmed"] is not True]
    check("the two are quatrains 36 and 77 (1-indexed)", off == [35, 76],
          str([i + 1 for i in off]))
    # End of the unstaged block's checks.
    # A quatrain whose two rhyme classes are swapped across the halves is
    # REFUTED: the 79 confirmations above are not a function that says yes.
    q = _quatrain(94)
    swapped = [q[0], q[1], q[3], q[2]]
    check("the first quatrain with its last two lines swapped is refuted",
          M.abab(swapped)["confirmed"] is False,
          str(M.abab(swapped)["confirmed"]))
    # The setting decides a QUATRAIN, not only a word, and that must not
    # rest on the typed block alone. One quatrain is built from staged rows
    # as the book prints an editor's reading (`bracket_quatrain`).
    built = bracket_quatrain()
    verdicts = {mode: M.abab(built, editorial_parentheses=mode)["confirmed"]
                for mode in ("drop", "keep")}
    check("a quatrain whose B-rhyme word stands in an editor's parenthesis "
          "is refuted under 'drop'", verdicts["drop"] is False, str(verdicts))
    check("...and confirmed under 'keep'", verdicts["keep"] is True,
          str(verdicts))
    # The tri-state reaches the quatrain. No staged quatrain is undecidable,
    # so one is built: the first quatrain, its fourth line replaced by its
    # second line with the last i of the end word written e -- a vowel the
    # two spellings write two ways, inside the rime.
    twin = q[1][::-1].replace("i", "e", 1)[::-1]
    undecided = M.abab([q[0], q[1], q[2], twin])["confirmed"]
    check("a quatrain whose B pair differs only by e~i inside the rime is "
          "UNDECIDABLE (None), neither confirmed nor refuted",
          twin != q[1] and undecided is None, str(undecided))


def test_a_matched_null_for_the_abab_claim():
    print("\n11. a matched null: the same words, the non-mandated pairings")
    # Doctrine 56. 79/79 means nothing until the same instrument is run over
    # pairs the form does NOT mandate. Doctrine 63 says to state what the null
    # PRESERVES and what it DESTROYS, and to check it is not the identity map:
    #   PRESERVES  the four end words of each quatrain, their rime inventory,
    #              the comparator, and the number of pairs per quatrain
    #   DESTROYS   the form's assignment of WHICH lines are paired
    # The mandated set {(1,3),(2,4)} and the null set {(1,2),(1,4),(2,3),(3,4)}
    # are disjoint, so this is not the identity map. Preserving the quatrain's
    # own rime inventory is the strong version: doctrine 28's failure mode is
    # an item whose whole inventory is one rime class, and this null would
    # expose it.
    hits = tot = 0
    for q in QUATRAINS:
        e = [M.end_word(ln) for ln in q]
        for i, j in ((0, 1), (0, 3), (1, 2), (2, 3)):
            v = M.rhymes(e[i], e[j]) if e[i] and e[j] else None
            tot += 1
            hits += 1 if v is True else 0
    print(f"          non-mandated pairs rhyming: {hits}/{tot} "
          f"({hits / tot:.1%})")
    check("316 non-mandated pairs are asked", tot == 316, str(tot))
    check("the null is at or near zero, so 79/79 is not an inventory artefact",
          hits == 0, f"{hits}/{tot}")


def test_relation_type_separates_echo_from_rhyme():
    print("\n12. identity is not rhyme (doctrine 3), and here it matters")
    # Pantun lines 1 and 3 are frequently the SAME line. A caller measuring
    # "does the ABAB hold" and one measuring "is there rhyme here" need
    # different answers, so the type is reported beside the verdict.
    counts = {}
    for q in QUATRAINS:
        for p in M.abab(q)["pairs"]:
            rels = p["relations"]
            for r in (("UNDECIDED",) if rels is None else
                      sorted(rels) or ("NONE",)):
                counts[r] = counts.get(r, 0) + 1
    print(f"          over the 158 mandated pairs: {counts}")
    check("every one of the 158 mandated pairs is a RHYME; 101 are rime "
          "riche as well and 17 a repeat",
          counts == {"RHYME": 158, "RIME_RICHE": 101, "REPEAT": 17},
          str(counts))
    check("REPEAT is reported beside RHYME rather than counted as one",
          counts.get("REPEAT", 0) > 0 and counts.get("RHYME", 0)
          > counts.get("REPEAT", 0),
          str(counts))
    name = _w(104, 2)
    check("a word against itself is REPEAT (and, on the rime, rime riche "
          "and rhyme too; row 104)",
          M.relation_type(name, name)
          == frozenset({"REPEAT", "RIME_RICHE", "RHYME"}))
    check("the first quatrain's A pair is RIME_RICHE and rhyme, not REPEAT "
          "(rows 96, 94)",
          M.relation_type(_w(96), _w(94))
          == frozenset({"RIME_RICHE", "RHYME"}),
          str(M.relation_type(_w(96), _w(94))))
    check("two different words on -ong are a plain RHYME (rows 754, 756)",
          M.relation_type(_w(754), _w(756)) == frozenset({"RHYME"}),
          str(M.relation_type(_w(754), _w(756))))
    # echo_depth reports the whole-word echo as a COUNT, not a threshold.
    check("echo depth 1 — the rime syllable only (rows 235, 147)",
          M.echo_depth(_w(235), _w(147, 3)) == 1,
          str(M.echo_depth(_w(235), _w(147, 3))))
    check("echo depth 2 — a near-whole-word echo (rows 324, 326, an A-rhyme)",
          M.echo_depth(_w(324), _w(326)) == 2,
          str(M.echo_depth(_w(324), _w(326))))
    check("echo depth 1 for the first quatrain's A pair — its shared ending "
          "is one syllable deep, because the onsets diverge above it",
          M.echo_depth(_w(94), _w(96)) == 1,
          str(M.echo_depth(_w(94), _w(96))))


def test_the_pembayang_maksud_split_is_exposed_not_measured():
    print("\n13. the pembayang/maksud split is handed over, never scored")
    # Skeat fn.[431]: 'there is little connection discernible between the
    # first and the second half of the quatrain; the latter always contains
    # the actual point, the former at most something analogous or remotely
    # parallel.' That discontinuity is why this corpus is worth having, and
    # measuring it is OUT OF SCOPE for a phonology module.
    q = _quatrain(544)
    r = M.abab(q)
    check("pembayang is lines 1-2", r["pembayang"] == q[:2])
    check("maksud is lines 3-4", r["maksud"] == q[2:])
    check("the A pair is lines 1&3", r["pairs"][0]["lines"] == (0, 2))
    check("the B pair is lines 2&4", r["pairs"][1]["lines"] == (1, 3))
    check("no semantic field is offered",
          not any(k in r for k in ("meaning", "semantic", "similarity",
                                   "topic")), str(sorted(r)))


def test_syllable_counts_are_the_grid():
    print("\n14. the pantun's grid is the syllable count per line")
    counts = [M.line_syllables(ln) for q in QUATRAINS for ln in q]
    ok = [c for c in counts if c is not None]
    lo, hi = msa.PANTUN_SYLLABLES
    inband = sum(1 for c in ok if lo <= c <= hi)
    print(f"          {len(ok)}/{len(counts)} lines countable; "
          f"{inband} ({inband / len(counts):.1%}) inside the declared "
          f"{lo}-{hi}; range {min(ok)}-{max(ok)}")
    check("the declared band is stated, not inferred from the corpus",
          msa.PANTUN_SYLLABLES == (8, 12), str(msa.PANTUN_SYLLABLES))
    check("311 of the 316 lines are countable, 269 of them inside the band, "
          "from 4 to 13 syllables",
          (len(ok), len(counts), inband, min(ok), max(ok))
          == (311, 316, 269, 4, 13),
          str((len(ok), len(counts), inband, min(ok), max(ok))))
    check("most lines fall inside it", inband / len(counts) > 0.75,
          f"{inband}/{len(counts)}")
    check("an uncountable line returns None rather than a partial count "
          "(row 974)", M.line_syllables(_row(974)) is None)
    # The bracket setting reaches the count too. The built bracket quatrain's
    # second line is row 94 followed by a four-syllable word in round
    # brackets: 8 syllables with the editor's reading dropped, 12 with it
    # kept (counted by hand).
    bracketed = bracket_quatrain()[1]
    got = (M.line_syllables(bracketed, "drop"),
           M.line_syllables(bracketed, "keep"))
    check("the bracket setting decides a line's count: 8 syllables under "
          "'drop', 12 under 'keep'", got == (8, 12), str(got))


def test_orthography_is_reported_not_sniffed():
    print("\n15. notation is declared; detection is a report for the caller")
    corpus = " ".join(ln for q in QUATRAINS for ln in q)
    seen = msa.detect_orthography(corpus)
    print(f"          markers in the 79 quatrains: {sorted(seen)}")
    check("the corpus reads as Straits", "straits" in seen, str(sorted(seen)))
    check("and shows NO van Ophuijsen marker — this is the Wilkinson line",
          "van_ophuijsen" not in seen, str(sorted(seen)))
    # Dutch-orthography Malay writes u as oe and j as dj: two cited words
    # respelled that way.
    oe = _plain(_w(74, 1), ("u", "oe"))
    dj = _plain(_w(137), ("j", "dj"))
    check("Dutch-orthography Malay IS flagged when present (u written oe; "
          "row 74)", "van_ophuijsen" in msa.detect_orthography(oe), oe)
    check("Dutch-orthography Malay IS flagged when present (j written dj; "
          "row 137)", "van_ophuijsen" in msa.detect_orthography(dj), dj)
    check("the two cited words as printed carry no Dutch marker",
          "van_ophuijsen" not in msa.detect_orthography(
              _plain(_w(74, 1)) + " " + _plain(_w(137))))
    # Modern Ejaan Rumi Baharu writes Straits ch as c and sh as sy, and opens
    # the pronoun of row 326 with e.
    for name, text in (
            ("ch written c (row 74)", _plain(_w(74, 0), ("ch", "c"))),
            ("sh written sy (row 175)", _plain(_w(175), ("sh", "sy"))),
            ("the pronoun's modern spelling (row 326)",
             _first(_w(326, 2), "a", "e"))):
        check(f"modern Ejaan Rumi Baharu is flagged as modern: {name}",
              "modern" in msa.detect_orthography(text), text)
    # ...and detection changes nothing inside syllabify. Doctrine 1: notation
    # is declared, never sniffed. A van Ophuijsen text is read WRONG here --
    # `nj` stays two units where that orthography means /ɲ/ -- and that is the
    # declared behaviour, which is why the detector exists for the caller.
    tail = _plain(_w(137))[2:]           # the word of row 137 from its nj on
    check("syllabify does not switch on the detector: nj stays TWO units",
          tail.startswith("nj") and msa.units(tail) == list(tail),
          str(msa.units(tail)))


def test_the_cost_of_reading_two_orthographies():
    print("\n16. what the merger refusal costs, measured")
    mandated, null = [], []
    for q in QUATRAINS:
        e = [M.end_word(ln) for ln in q]
        mandated += [(e[0], e[2]), (e[1], e[3])]
        null += [(e[0], e[1]), (e[0], e[3]), (e[1], e[2]), (e[2], e[3])]
    rm, nm = M.merger_refusal_rate(mandated)
    rn, nn = M.merger_refusal_rate(null)
    print(f"          mandated pairs refused on a merger: {rm}/{nm}")
    print(f"          null pairs refused on a merger:     {rn}/{nn}")
    check("158 mandated and 316 null pairs are asked",
          (nm, nn) == (158, 316), f"{nm}, {nn}")
    check("the refusal costs this corpus nothing — it is uniformly Straits",
          rm == 0 and rn == 0, f"{rm}/{nm}, {rn}/{nn}")
    # ...but it is not dead code: it fires the moment two systems meet. Three
    # cross-orthography pairs (the twins of §4) and one pair of two Straits
    # words.
    ong, ek = _w(74, 1), _w(235, 2)
    ref, tot = M.merger_refusal_rate([
        (ong, _last(ong, "o", "u")), (ek, _last(ek, "e", "i")),
        (_w(115, 2), _w(386, 0)), (_w(754), _w(756))])
    check("and it does fire on a cross-orthography set: 3 of 4",
          (ref, tot) == (3, 4), f"{ref}/{tot}")


def test_declaration_and_registration():
    print("\n17. the module declares itself and registers under its own name")
    from quality.phonology import declared, get
    check("msa is registered", "msa" in declared(), str(declared()))
    check("registered under the name it declares",
          get("msa").language == "msa")
    d = M.declaration()
    for k in ("language", "name", "notation", "grid_unit", "prominence_rule",
              "relation", "source"):
        check(f"declares {k}", bool(d.get(k)) and d[k] != "unset")
    check("notation names the orthography it reads",
          "Straits" in d["notation"] and "Skeat" in d["notation"])
    check("notation states what it refuses", "None" in d["notation"])
    check("relation names the form", "pantun" in d["relation"].lower())
    check("source claims no external resource", "no external" in d["source"])


def test_no_english_resource():
    print("\n18. nothing here consults English (commitment 3)")
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(msa))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    check("msa imports no English resource",
          "lyric_harness" not in mods and "cmudict" not in mods,
          f"imports: {sorted(mods)}")
    check("and imports nothing but the standard library and the interface",
          mods <= {"re", "unicodedata", "quality"}, f"imports: {sorted(mods)}")


if __name__ == "__main__":
    for fn in (test_digraphs_are_single_consonants,
               test_ng_is_the_rhyme_coda_that_matters,
               test_out_of_inventory_is_none_not_false,
               test_straits_and_modern_behave_as_declared,
               test_a_shared_final_letter_is_not_a_rhyme,
               test_the_apostrophe_is_two_marks,
               test_the_hyphen_blocks_resyllabification,
               test_diphthongs_are_word_final_only,
               test_prominence_is_refused,
               test_end_word_reads_skeat_not_the_printer,
               test_abab_over_the_staged_79,
               test_a_matched_null_for_the_abab_claim,
               test_relation_type_separates_echo_from_rhyme,
               test_the_pembayang_maksud_split_is_exposed_not_measured,
               test_syllable_counts_are_the_grid,
               test_orthography_is_reported_not_sniffed,
               test_the_cost_of_reading_two_orthographies,
               test_declaration_and_registration,
               test_no_english_resource):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all Malay phonology regressions pass")
