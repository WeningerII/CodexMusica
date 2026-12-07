#!/usr/bin/env python3
"""Regressions for the Persian phonology (quality/phonology/fas.py).

Standalone, in the style of quality/test_phonology.py. Imports the module
directly rather than through the registry, because the orchestrator has not
wired `fas` into quality/phonology/__init__.py yet.

The load-bearing tests here are the REFUSALS and the NORMALISATION, not the
positive answers:

  * Persian is written in a script with several near-identical codepoints, so
    a fold that is missing makes a word compare unequal to itself. Every fold
    is asserted on a word that actually occurs in Hafez.
  * The short vowels are not written, so a module that answers True or False
    about them is lying. The test that proves this module is not lying is the
    one where two words of Hafez with identical rhyme skeletons and
    different short vowels come back None.

TEXT SOURCE. Nothing sung is typed in this file (since 2026-12-07). Every
line is CITED from `corpus/fas_hafez.json`, the staged poem-only projection
of kavehbc/hafez (MIT compilation; Hafez d. 1390, so the text layer is six
centuries out of any term; declared in data/sources.tsv). That is the file
this module was written and measured against, and it prints one hemistich on
each row. A citation is a row number and the digest of the row
(`corpus_lines.cite`), so a corpus edit that moves or changes a row fails by
name; a word is taken from a cited row by its position. One word Hafez does
not use is cited from another staged Persian file, and the Latin-script
lines of section 13 are four cited rows of an English file.

A form the file does not hold — a word in its Arabic spelling, with a
zero-width non-joiner, with vowel marks, in presentation forms — is BUILT
here from a cited word by code point, never by the module under test. An
expected answer is a cited word, a position in one, a count, or the
module's own notation, never the word spelled again. Every check is cited,
so none takes a seed.

NOT HERMETIC ANY MORE. Main's copy embedded its lines so that nothing was
read from disk. This one reads three staged files when it is imported, so a
corpus edit that moves or changes ONE cited row stops the whole file with
`CitationMoved`, naming the file and the row, before any check runs. That
is the price of typing nothing, and it is loud rather than silent.

Run: python3 quality/test_phon_fas.py
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality import corpus_lines as CL  # noqa: E402
from quality.phonology import Unsupported  # noqa: E402
from quality.phonology import fas  # noqa: E402

P = fas.PERSIAN
FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# -- citations --------------------------------------------------------------
#: The staged Hafez file. Each hemistich is one row: a JSON string, indented,
#: with a comma after it on every row but a poem's last.
HAFEZ = "fas_hafez.json"
#: row -> the first ten hex digits of the sha256 of the row as the file
#: holds it.
ROWS = {
    # ghazal 1, the rows it rhymes on
    5: "446f607079", 6: "0a59646a22", 8: "c6222d64e9", 10: "000bf7ac68",
    12: "22d5eed7cb", 14: "8ce83f2a24", 16: "8069856934", 18: "389653084a",
    # ghazal 2
    24: "5a6793b594", 25: "6fdb48ea15", 27: "6a17030b18", 29: "4fca9c1cf8",
    31: "a4a5d16ee2", 33: "ef5f51a97a", 35: "e71a992df3", 37: "2f8aba3630",
    39: "0d7d646dcc",
    # ghazal 422
    9170: "384e0193f9", 9171: "8fe7cb90eb", 9173: "f8a539d234",
    9175: "5709a0c85d", 9177: "c5829b371e", 9179: "a3085fd581",
    9181: "e4ae06c6c2", 9183: "0608d2086b",
    # rows a single word is taken from
    7: "36f8b0546f", 47: "fa3e062e2a", 51: "3938a7548f", 72: "cc83767914",
    77: "1eafeb3a85", 108: "8c09d35cf3", 283: "84d044ebd3",
    483: "3644f972e6", 1405: "5b929bd684", 1729: "f580ec951f",
    2859: "fc51d01008", 9564: "ec13292739", 10095: "40986a88f4",
    # section 12: the opening hemistichs of ghazals 3, 10 and 12, and two
    # more rows that end on the last word of row 72
    45: "bbac41721c", 208: "686f1c0f84", 252: "af8cda280a",
    815: "5c8d124f9c", 2927: "ad2fae13c4",
}


def _row(n):
    """-> the hemistich on row n of the staged Hafez file, cited: a row that
    has moved or changed raises `corpus_lines.CitationMoved`."""
    return json.loads(CL.cite(HAFEZ, n, ROWS[n]).rstrip(","))


def _w(n, k):
    """-> word k of row n, counted from 1 as rows are, the row split at
    spaces."""
    return _row(n).split()[k - 1]


def _after(word, marks):
    """-> `word` with code points written in after some of its letters:
    `marks` is {letter position, from 0: the code points to put after that
    letter}."""
    return "".join(c + "".join(chr(m) for m in marks.get(i, ()))
                   for i, c in enumerate(word))


# Code points this file writes into a cited word. None is typed as a letter.
FARSI_YEH, ARABIC_YEH, ALEF_MAKSURA = chr(0x06CC), chr(0x064A), chr(0x0649)
KEHEH, ARABIC_KAF = chr(0x06A9), chr(0x0643)
ALEF, DAGGER_ALEF, TATWEEL = chr(0x0627), 0x0670, 0x0640
DAMMA, FATHA, KASRA, SHADDA = 0x064F, 0x064E, 0x0650, 0x0651
ZWNJ, NBSP, ARABIC_COMMA = chr(0x200C), chr(0x00A0), chr(0x060C)
#: ARABIC KAF in its final form and REH in its final form.
KAF_REH_FORMS = chr(0xFEDA) + chr(0xFEAE)
#: The four Arabic-only letters of section 4: theh, thal, dad, zah.
ARABIC_ONLY = "".join(chr(c) for c in (0x062B, 0x0630, 0x0636, 0x0638))
#: A year in Extended Arabic-Indic digits, and three Cyrillic letters (be,
#: u, er): written by code point so no word is typed.
PERSIAN_DIGITS = "".join(chr(0x06F0 + d) for d in (1, 3, 9, 0))
CYRILLIC = "".join(chr(c) for c in (0x0431, 0x0443, 0x0440))

# The rhyming hemistichs of three real ghazals — both halves of the maṭlaʿ,
# then the second half of every bayt. Known answers, not demonstrations: each
# of these ghazals has a radif that Persian criticism names.
#: radif: the last word of every row but the two that write it joined;
#: qāfiya -el.
GHAZAL_1 = [_row(n) for n in (5, 6, 8, 10, 12, 14, 16, 18)]
#: radif: the last word of every row; qāfiya -āb.
GHAZAL_2 = [_row(n) for n in (24, 25, 27, 29, 31, 33, 35, 37, 39)]
#: radif: the last TWO words of row 9170; qāfiya -āz.
GHAZAL_422 = [_row(n) for n in (9170, 9171, 9173, 9175, 9177, 9179, 9181,
                                9183)]

# Words, each by its row and position, named for the property a check
# needs of it; no word is spelled here in any alphabet.
YEH_WORD = _w(47, 2)          # ends on FARSI YEH
RADIF_2 = _w(14, 1)           # the radif of ghazal 2: KEHEH, a consonant, ALEF
YEH_WORD_2 = _w(2859, 1)      # ends on FARSI YEH
FOUR_CONSONANTS = _w(6, 8)    # four consonant letters and no vowel letter
ENDING = _w(6, 9)             # the plural ending, written apart on row 6
KEHEH_REH = _w(10095, 4)      # two letters: KEHEH, REH
UNMARKED_LONG = _w(483, 2)    # a long vowel no letter of it records
ZAH_WORD = _w(29, 2)          # carries zah
SHORT_L = _w(8, 9)            # two consonants, the second LAM
SHORT_L_2 = _w(72, 7)         # another first consonant, the same LAM
SHORT_R = _w(8, 8)            # two consonants, the second REH
FINAL_HEH = _w(1729, 3)       # ends on the one short vowel Persian writes
LONG_R = _w(24, 2)            # a consonant, ALEF, REH
LONG_R_2 = _w(51, 6)          # another consonant, ALEF, REH
LONG_R_3 = _w(1405, 9)        # two syllables, the last ALEF, REH
BARE_LONG = _w(7, 6)          # ends on a bare ALEF
AR_WORD = _w(108, 1)          # ends on an unwritten vowel and REH
WAW_WORD = _w(9564, 4)        # ends consonant, WAW, REH: the WAW is /v/
HEH_WORD = _w(283, 5)         # final HEH after a consonant
HEH_WORD_2 = _w(77, 3)        # final HEH after a YEH
ALEF_INITIAL = _w(5, 1)       # begins on ALEF
MADDA_INITIAL = _w(6, 3)      # begins on ALEF WITH MADDA
AIN_INITIAL = _w(6, 2)        # begins on AIN
#: A word Hafez does not use, with a doubled consonant when it is said, from
#: another staged Persian file.
GEMINATE_WORD = CL.cite("song/fas_hilali_chaghatai.txt", 136,
                        "e3993d2a9d").split()[7 - 1]      # word 7

#: Section 13's Latin-script lines: the first four neighbouring rows of the
#: English collection, files in name order, that are each four to eight
#: words of letters and spaces alone and end on four different words.
LATIN = [CL.cite("song/eng_british_jean_ingelow.txt", n, d)
         for n, d in ((2312, "25984593bc"), (2313, "79fc1316bd"),
                      (2314, "c480245519"), (2315, "18515b2391"))]
LATIN_WORD, LATIN_OTHER = LATIN[0].split()[-1], LATIN[1].split()[-1]


def test_yeh_and_kaf_fold():
    print("\n1. normalise — the codepoints that break equality while looking "
          "identical")
    # The word of row 47 occurs 108 times in the cited file, always with
    # FARSI YEH U+06CC. The same word typed with ARABIC YEH U+064A is a
    # different string and renders the same. This is the U+2019 defect
    # (doctrine 26) in another script.
    farsi_yeh = YEH_WORD
    arabic_yeh = YEH_WORD[:-1] + ARABIC_YEH
    check("the two spellings really are different strings",
          farsi_yeh != arabic_yeh and YEH_WORD[-1] == FARSI_YEH,
          f"U+{ord(farsi_yeh[-1]):04X} vs U+{ord(arabic_yeh[-1]):04X}")
    check("ARABIC YEH U+064A folds onto FARSI YEH U+06CC",
          fas.normalise(farsi_yeh) == fas.normalise(arabic_yeh)
          and ord(fas.normalise(arabic_yeh)[-1]) == 0x06CC)
    # The radif of ghazal 2: 58 tokens, always with KEHEH U+06A9.
    keheh, arabic_kaf = RADIF_2, ARABIC_KAF + RADIF_2[1:]
    check("the two spellings really are different strings",
          keheh != arabic_kaf and RADIF_2[0] == KEHEH,
          f"U+{ord(keheh[0]):04X} vs U+{ord(arabic_kaf[0]):04X}")
    check("ARABIC KAF U+0643 folds onto KEHEH U+06A9",
          fas.normalise(keheh) == fas.normalise(arabic_kaf)
          and ord(fas.normalise(arabic_kaf)[0]) == 0x06A9)
    check("ALEF MAKSURA U+0649 folds onto FARSI YEH too",
          YEH_WORD_2[-1] == FARSI_YEH
          and fas.normalise(YEH_WORD_2)
          == fas.normalise(YEH_WORD_2[:-1] + ALEF_MAKSURA))
    check("and the fold reaches the radif: a ghazal typed with ARABIC YEH "
          "still yields the same radif",
          fas.radif([l.replace(FARSI_YEH, ARABIC_YEH) for l in GHAZAL_422])
          == fas.radif(GHAZAL_422) == " ".join(GHAZAL_422[0].split()[-2:]),
          "without the fold the two spellings share no trailing token at all")


def test_zwnj_and_the_joined_twin():
    print("\n2. normalise — ZWNJ U+200C, and the twin it does NOT merge with")
    # The last two words of row 6, three ways: with a ZWNJ between them (the
    # standard modern spelling), with a space (how the Hafez corpus actually
    # writes them), and joined (how the same corpus writes such a word
    # elsewhere).
    zwnj = FOUR_CONSONANTS + ZWNJ + ENDING
    spaced = FOUR_CONSONANTS + " " + ENDING
    joined = FOUR_CONSONANTS + ENDING
    check("the ZWNJ form and its space-written twin normalise together",
          fas.normalise(zwnj) == fas.normalise(spaced) == spaced
          and _row(6).endswith(spaced),
          f"{fas.normalise(zwnj)!r}")
    check("ZWNJ survives nowhere in the output",
          ZWNJ not in fas.normalise(zwnj))
    # This is the cost of the choice, asserted rather than hidden: mapping ZWNJ
    # to a space aligns it with the corpus (which writes such junctures with
    # real spaces, as on rows 6 and 10, and never uses ZWNJ) but cannot also
    # merge the JOINED spelling, which the same corpus uses in the same
    # ghazal.
    check("the JOINED spelling stays a different token, and that is the "
          "declared cost of the choice",
          fas.normalise(joined) != fas.normalise(spaced),
          "ghazal 1 writes the last word of rows 5 and 18 joined and row 6's "
          "spaced — 2 of its 8 rhyming lines are therefore invisible to a "
          "token-level radif")
    check("NBSP and the other Unicode spaces fold to U+0020 as well",
          fas.normalise(FOUR_CONSONANTS + NBSP + ENDING) == spaced)


def test_diacritics_and_presentation_forms():
    print("\n3. normalise — ḥarakāt, tatwīl, presentation forms, dagger alef")
    check("a vocalised word equals its unvocalised self",
          fas.normalise(_after(FOUR_CONSONANTS, {0: (DAMMA,), 2: (KASRA,)}))
          == fas.normalise(FOUR_CONSONANTS) == FOUR_CONSONANTS)
    check("shadda is removed too — declared, and it costs gemination",
          fas.normalise(_after(GEMINATE_WORD, {0: (DAMMA,), 1: (FATHA,),
                                         2: (KASRA, SHADDA)}))
          == fas.normalise(GEMINATE_WORD),
          "gemination is phonemic in Persian and changes syllable weight; "
          "this corpus carries zero ḥarakāt so nothing is lost HERE")
    check("tatwīl / kashida is not a letter",
          fas.normalise(_after(RADIF_2, {0: (TATWEEL, TATWEEL),
                                      1: (TATWEEL, TATWEEL)})) == RADIF_2)
    # U+FEDA KAF FINAL FORM + U+FEAE REH FINAL FORM. NFKC gives ARABIC KAF
    # U+0643, which the letter fold then carries on to KEHEH U+06A9 — two
    # stages, and only the pair of them reaches the Persian spelling.
    check("NFKC folds the Arabic Presentation Forms back to base letters",
          fas.normalise(KAF_REH_FORMS) == fas.normalise(KEHEH_REH)
          == KEHEH_REH,
          "isolated/final shapes leak out of PDF and OCR")
    # The dagger alef is a LONG ā carried by no base letter. Deleting it with
    # the ḥarakāt would destroy a long vowel, which is the one thing this
    # module is normally certain about, so it is FOLDED instead.
    check("dagger alef U+0670 folds to ALEF rather than being deleted",
          fas.normalise(_after(UNMARKED_LONG, {2: (DAGGER_ALEF,)}))
          == _after(UNMARKED_LONG, {2: (ord(ALEF),)}),
          f"{fas.normalise(chr(0x0670))!r}")
    last_two = _row(39).split()[-2:]
    check("punctuation cannot split a radif",
          fas.tokens(" ".join(last_two) + ARABIC_COMMA) == last_two)


def test_inventory_covers_hafez():
    print("\n4. the declared inventory, and the Arabic letters that stay in it")
    used = set()
    for ln in GHAZAL_1 + GHAZAL_2 + GHAZAL_422:
        used.update(c for c in fas.normalise(ln) if c != " ")
    check("every letter of three real ghazals is in the declared inventory",
          used <= fas.INVENTORY, f"{len(used)} letters used, "
          f"outside: {sorted(used - fas.INVENTORY)}")
    # Theh, thal, dad and zah are Arabic-only in origin and are attested
    # 153 / 306 / 272 / 757 times in the cited file. Refusing them would
    # refuse Hafez, so they are IN, and the consequence is declared: this
    # module refuses on SCRIPT, not on language.
    for c in ARABIC_ONLY:
        check(f"{c} is in the inventory (Arabic loan grapheme, native "
              f"pronunciation)", c in fas.INVENTORY)
    check("a real Hafez word carrying zah (row 29, word 2) reads",
          chr(0x0638) in ZAH_WORD and fas.tails(ZAH_WORD) is not None,
          str(fas.tails(ZAH_WORD)))


def test_syllables_mark_the_unknown():
    print("\n5. syllables — unwritten nuclei are marked, weight is not faked")
    s = P.syllabify(RADIF_2)
    check("the radif of ghazal 2 has one unique parse, two syllables",
          [x.text for x in s] == [RADIF_2[0] + "?", RADIF_2[1] + "ā"],
          str([x.text for x in s]))
    check("the first nucleus is marked UNKNOWN, not guessed",
          s[0].nucleus is None and s[1].nucleus == "ā",
          "the short vowel after the first letter is not on the page")
    # The asymmetry that makes moras usable where nucleus identity is not: the
    # ABSENCE of a māter is itself evidence the vowel is short.
    check("weight is still recoverable: light CV=1, heavy CVV=2",
          [x.moras for x in s] == [1, 2])
    d = P.syllabify(SHORT_L)
    check("a two-consonant word (row 8, word 9) is CVC, heavy, nucleus "
          "unknown",
          len(d) == 1 and d[0].nucleus is None and d[0].moras == 2
          and d[0].coda == (SHORT_L[1],))
    check("a word in final heh (row 1729, word 3) ends on the one short "
          "vowel Persian writes",
          "e" in {x.nucleus for p in fas.parses(FINAL_HEH) for x in p[-1:]},
          str(fas.tails(FINAL_HEH)))


def test_indeterminate_splits_are_refused_not_invented():
    print("\n6. syllables — an indeterminate split says so instead of "
          "inventing one")
    check("a four-consonant word (row 6, word 8) has more than one legal "
          "parse",
          len(fas.parses(FOUR_CONSONANTS)) > 1,
          fas.indeterminacy(FOUR_CONSONANTS))
    check("so syllabify() returns nothing rather than picking one",
          P.syllabify(FOUR_CONSONANTS) == [])
    check("and the return SAYS which kind of refusal it is",
          "syllable count is not recoverable"
          in fas.indeterminacy(FOUR_CONSONANTS),
          fas.indeterminacy(FOUR_CONSONANTS))
    check("a unique parse is still delivered",
          fas.indeterminacy(RADIF_2) == "unique parse"
          and len(P.syllabify(RADIF_2)) == 2)
    check("out of inventory is a DIFFERENT refusal and says so",
          "out of inventory" in fas.indeterminacy(LATIN_WORD),
          fas.indeterminacy(LATIN_WORD))


def test_stress_grid_is_refused():
    print("\n7. prominence — refused, because ʿarūż is quantitative")
    check("grid_unit is the mora, declared", P.grid_unit == "mora")
    check("prominence is left None rather than faked",
          all(x.prominence is None for x in P.syllabify(RADIF_2)))
    try:
        P.prominences(RADIF_2)
        check("asking for stress raises", False, "it returned a pattern")
    except Unsupported as e:
        check("asking for stress raises", True, str(e)[:78])
    check("the refusal names BOTH reasons",
          "quantitative" in P.prominence_rule.lower()
          and "syllable count" in P.prominence_rule.lower(),
          "word-final stress is real but is not the grid the form uses, AND "
          "the grid has no known length to index")


def test_rhyme_is_tri_state():
    print("\n8. rhymes — True / False / None, and None is the frequent answer")
    check("two words in long ā before the same rawī: a confident True",
          P.rhymes(LONG_R, LONG_R_2) is True)
    check("a third word in the same rhyme likewise",
          P.rhymes(LONG_R, LONG_R_3) is True)
    check("two words on a bare long ā", P.rhymes(RADIF_2, BARE_LONG) is True)
    check("{ā} against {a,e,o}, disjoint: a confident False",
          P.rhymes(LONG_R, SHORT_R) is False)
    check("the same, the other way round",
          P.rhymes(SHORT_L, LONG_R) is False)


def test_the_unrecoverable_short_vowel():
    print("\n9. rhymes — THE test: matching skeletons, differing short vowels")
    # The last words of rows 8 and 72. Both are common in the corpus (562
    # and 200 tokens), and they are said with different short vowels.
    # Their rhyme skeletons are IDENTICAL — an unwritten vowel and the same
    # rawī — and they do not rhyme. Nothing on the page says so.
    ta, tb = fas.tails(SHORT_L), fas.tails(SHORT_L_2)
    check("their rhyme tails are literally identical",
          ta == tb == {(None, (SHORT_L[1],))} and SHORT_L[1] == SHORT_L_2[1],
          f"{ta} / {tb}")
    check("and rhymes() returns None — not True",
          P.rhymes(SHORT_L, SHORT_L_2) is None,
          "two different short vowels: a module that answered True here "
          "would report a corpus-wide qāfiya agreement that is an artefact "
          "of its own guess")
    # The trap named in the module docstring, asserted so it cannot rot.
    a, b = P.syllabify(SHORT_L)[-1], P.syllabify(SHORT_L_2)[-1]
    check("Syllable.key() WOULD call them equal — which is why rhymes() does "
          "not use it", a.key() == b.key(), f"key() = {a.key()}")
    check("an indeterminate split also propagates as None",
          P.rhymes(FOUR_CONSONANTS, SHORT_L) is None)
    check("a waw between two consonants is /v/ in the word of row 9564 and "
          "not a vowel, so its rhyme with the first word of row 108 is None "
          "and not False", P.rhymes(AR_WORD, WAW_WORD) is None,
          "reading C-waw-C as a vowel was a guess, and the guess returned "
          "False on one of Hafez's own rhymes")
    check("two words in final heh likewise — final heh is /e/ or /h/ and the "
          "page does not say", P.rhymes(HEH_WORD, HEH_WORD_2) is None)


def test_alliteration_is_consonantal():
    print("\n10. alliterates — tri-state, and decidable because onsets are "
          "written")
    check("two words on one written onset share it",
          P.alliterates(RADIF_2, LONG_R) is True)
    check("two words on different onsets do not",
          P.alliterates(SHORT_L, LONG_R) is False)
    check("word-initial alef, alef-madda and ain are one glottal class, "
          "declared",
          P.alliterates(ALEF_INITIAL, MADDA_INITIAL) is True
          and P.alliterates(AIN_INITIAL, MADDA_INITIAL) is True)
    check("out of inventory returns None, never a guess",
          P.alliterates(LATIN_WORD, LONG_R) is None)


def test_radif_on_real_ghazals():
    print("\n11. radif — the TRADITION test, on ghazals with known radifs")
    d2 = fas.radif_detail(GHAZAL_2)
    check("ghazal 2: its last word is the radif on every rhyming line",
          d2["radif"] == GHAZAL_2[0].split()[-1] == RADIF_2
          and d2["fraction"] == 1.0,
          f"{d2['count']}/{d2['lines']}")
    d422 = fas.radif_detail(GHAZAL_422)
    check("ghazal 422: a TWO-token radif",
          d422["radif"] == " ".join(GHAZAL_422[0].split()[-2:]), f"{d422!r}")
    check("its two missing lines are the ones that write the radif joined "
          "to the word before it",
          d422["count"] == 6 and d422["lines"] == 8,
          "the radif is present in the sound and joined in the spelling")
    d1 = fas.radif_detail(GHAZAL_1)
    check("ghazal 1: a one-word radif on 6 of 8, the other 2 written joined",
          d1["radif"] == ENDING and d1["count"] == 6, f"{d1!r}")
    rad, qs = P.qafiya(GHAZAL_2)
    check("the qāfiya is the token before the radif",
          [q for q in qs if q][:3] == [ln.split()[-2] for ln in GHAZAL_2[:3]],
          str(qs))
    check("a line that does not carry the radif gets None, not a token from "
          "the wrong position",
          None not in P.qafiya(GHAZAL_2)[1] and None in P.qafiya(GHAZAL_1)[1])


def test_radif_needs_recurrence_not_a_shared_tail():
    print("\n12. radif — a shared tail ONCE is not a refrain (doctrine 18)")
    # Eight real hemistichs of eight ghazals. Five are the opening
    # hemistichs of the first five ghazals that open on five different last
    # words (ghazals 1, 2, 3, 10 and 12); three are the first three rows of
    # the file that end on row 72's last word with three different words
    # before it. So three of the eight share a trailing token and no two
    # share two: the count gate (3) is met and the fraction gate (60%) is
    # what refuses.
    once = [_row(n) for n in (5, 24, 45, 208, 252, 72, 815, 2927)]
    check("three of eight lines share a trailing token, under the declared "
          "fraction -> None",
          [ln.split()[-1] for ln in once].count(SHORT_L_2) == 3
          and fas.radif(once) is None, fas.radif_detail(once)["reason"])
    check("and it is a recurrence failure, not a script failure",
          "recurs on at least" in fas.radif_detail(once)["reason"])
    # Doctrine 18 again: one pair gives no evidence either way, so the gate
    # says so rather than deciding.
    pair = [_row(72), _row(815)]
    check("two lines with an identical tail still return None",
          fas.radif(pair) is None, fas.radif_detail(pair)["reason"])
    check("and the reason names it as a refusal, not a negative",
          "no evidence either way" in fas.radif_detail(pair)["reason"])
    check("the thresholds are named parameters, not literals",
          fas.radif(once, min_count=2, min_fraction=0.25) == SHORT_L_2,
          "lowering the declared gate does find it — which is exactly why the "
          "gate has to be declared")
    check("a candidate that would consume a whole line is rejected",
          fas.radif([RADIF_2] * 6) is None,
          fas.radif_detail([RADIF_2] * 6)["reason"])


def test_non_persian_is_refused_on_script():
    print("\n13. refusal — on SCRIPT, and the declared limit of that")
    latin = LATIN
    check("Latin script: radif returns None", fas.radif(latin) is None,
          fas.radif_detail(latin)["reason"])
    check("Latin script: rhymes returns None",
          P.rhymes(LATIN_WORD, LATIN_OTHER) is None)
    check("Latin script: syllabify returns nothing",
          P.syllabify(LATIN_WORD) == [] and fas.parses(LATIN_WORD) is None)
    check("Cyrillic likewise", fas.tails(CYRILLIC) is None)
    check("a digit is not a phoneme this module can state",
          fas.tails(PERSIAN_DIGITS) is None,
          str(fas.normalise(PERSIAN_DIGITS)))
    # The declared limit, asserted so nobody mistakes it for an oversight:
    # Persian uses every Arabic letter, so the two languages are NOT separable
    # on the inventory. Ghazal 1 ends on a hemistich Hafez wrote in Arabic.
    arabic_line = GHAZAL_1[-1]
    check("Arabic in Arabic script is NOT refused, by declared design",
          all(fas.in_inventory(t) for t in fas.tokens(arabic_line)),
          "row 18 — a line of Hafez. A module that refused Arabic would "
          "refuse this ghazal.")
    check("the refusal itself says which axis it refuses on",
          "script, never on language"
          in fas.radif_detail(latin)["reason"]
          and "script, never on language" in fas.indeterminacy(LATIN_WORD),
          fas.indeterminacy(LATIN_WORD))


def test_module_declares_itself():
    print("\n14. the module declares what it reads and what it refuses")
    d = P.declaration()
    for k in ("language", "name", "notation", "grid_unit", "prominence_rule",
              "relation", "source"):
        check(f"declares {k}", bool(d.get(k)) and d[k] != "unset")
    check("notation states the script AND that it is unvocalised",
          "UNVOCALISED" in d["notation"] and "Perso-Arabic" in d["notation"])
    check("notation names the folds codepoint by codepoint",
          "U+06CC" in d["notation"] and "U+06A9" in d["notation"]
          and "U+200C" in d["notation"])
    check("notation says the short vowels are not supplied",
          "not supplied" in d["notation"].lower())
    check("relation names both radif and qāfiya",
          "RADIF" in d["relation"] and "QĀFIYA" in d["relation"])
    check("relation says the rhyme half is frequently not decidable",
          "not decidable" in d["relation"])
    check("language code is fas", d["language"] == "fas")


def test_no_english_resource():
    print("\n15. nothing here falls back to English")
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(fas))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    check("fas imports no English resource",
          "lyric_harness" not in mods and "cmudict" not in mods,
          f"imports: {sorted(mods)}")
    check("and no external data file of any kind",
          mods <= {"re", "unicodedata", "quality"}, f"imports: {sorted(mods)}")


if __name__ == "__main__":
    for fn in (test_yeh_and_kaf_fold,
               test_zwnj_and_the_joined_twin,
               test_diacritics_and_presentation_forms,
               test_inventory_covers_hafez,
               test_syllables_mark_the_unknown,
               test_indeterminate_splits_are_refused_not_invented,
               test_stress_grid_is_refused,
               test_rhyme_is_tri_state,
               test_the_unrecoverable_short_vowel,
               test_alliteration_is_consonantal,
               test_radif_on_real_ghazals,
               test_radif_needs_recurrence_not_a_shared_tail,
               test_non_persian_is_refused_on_script,
               test_module_declares_itself,
               test_no_english_resource):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all Persian phonology regressions pass")
