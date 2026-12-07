#!/usr/bin/env python3
"""Regressions for the Sanskrit phonology (known gap 6, Indic cell).

Standalone, in the style of quality/test_phonology.py. It imports the module
directly rather than through the registry, because the orchestrator has not
wired the import line yet.

The load-bearing tests are of two kinds.

THE REFUSALS. Harvard-Kyoto marks a retroflex or a long vowel with a CAPITAL,
and case-folded, a Harvard-Kyoto word can be a legal IAST string, so a module
that helpfully lowercased its input would read a word with a retroflex cluster
as one syllable with a four-consonant onset and never say so. Every
transliteration this module does not read must come back None, not a guess.

THE TRADITION. A syllabifier that satisfies only its author is untested
(doctrine 37). These fixtures are real verse whose guru/laghu pattern is fixed
by a named metre, so the metre is the known answer and the module is what is on
trial: Bhāravi's Kirātārjunīya in vaṃśastha, puṣpitāgrā, mālinī and pathyā
anuṣṭubh, and Jayadeva's Gītagovinda in śārdūlavikrīḍita. Bhāravi is 6th
century and Jayadeva 12th; both clear the 1931 cutoff by most of a millennium.

TEXT SOURCE. Nothing sung is typed in this file (since 2026-12-07). Every
verse, pāda and word is CITED from the Digital Corpus of Sanskrit (Oliver
Hellwig: Digital Corpus of Sanskrit (DCS). 2010-2021), CC BY 4.0, as staged
in two files: `corpus/san_dcs_verse.txt`, one row per DCS `# text =`
half-verse with its pāda boundary recovered, and
`corpus/song/san_jayadeva_gitagovinda.txt`. A citation is a line number and
the digest of the line (`corpus_lines.cite`), so a corpus edit that moves or
changes a row fails by name; a word is taken from a cited row by its position.
The slice's metre column is NOT read as an answer: `quality/prasa_rate.py`
filled it with a syllabifier, and the tradition's metre is the known answer
here.

A form the collection does not hold -- a word in another notation, the
transmitted reading of a pāda the DCS gives de-sandhied -- is BUILT in this
file from a cited word by this file's own statement of the rule, never by the
module under test. An expected answer is written as cut positions in the cited
word, a count, or the module's own notation, never as the word spelled again.
Every check here is cited, so none takes a seed.

Run: python3 quality/test_phon_san.py
"""

import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality import corpus_lines as CL  # noqa: E402
from quality.phonology import Unsupported, get  # noqa: E402
from quality.phonology import san  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


S = san.Sanskrit()

# -- metrical templates, from the gaṇa decompositions ---------------------
# ja=lgl  ta=ggl  ma=ggg  na=lll  ra=glg  ya=lgg  sa=llg  bha=gll
#: vaṃśastha, ja-ta-ja-ra, 12 syllables per pāda.
VAMSASTHA = "lgl" "ggl" "lgl" "glg"
#: śārdūlavikrīḍita, ma-sa-ja-sa-ta-ta-ga, 19.
SARDULA = "ggg" "llg" "lgl" "llg" "ggl" "ggl" "g"
#: mālinī, na-na-ma-ya-ya, 15.
MALINI = "lll" "lll" "ggg" "lgg" "lgg"
#: puṣpitāgrā, an ardhasamavṛtta: odd pādas na-na-ra-ya (12), even pādas
#: na-ja-ja-ra-ga (13). The half-verse is therefore 25 syllables.
PUSPITAGRA_ODD = "lll" "lll" "glg" "lgg"
PUSPITAGRA_EVEN = "lll" "lgl" "lgl" "glg" "g"
#: pathyā anuṣṭubh. Positions 1-4 of each pāda are free; 5-7 are fixed
#: ⏑ — — in odd pādas and ⏑ — ⏑ in even; position 8 is anceps.
ANUSTUBH = "xxxx" "lgg" "x" + "xxxx" "lgl" "x"


def pada_template(t, n=2):
    """A half-verse of n pādas, each ending in an anceps position."""
    return (t[:-1] + "x") * n


# -- citations --------------------------------------------------------------
#: The DCS slice: tab-separated rows, the last column the two pādas joined at
#: the slice's recovered boundary by " | " (the slice's mark, not the DCS's).
SLICE = "san_dcs_verse.txt"
#: Jayadeva's Gītagovinda, one couplet or verse per line.
GITA = "song/san_jayadeva_gitagovinda.txt"


def _padas(line, digest):
    """-> the two pādas of a cited row of the slice."""
    return tuple(CL.cite(SLICE, line, digest).split("\t")[-1].split(" | "))


def _half(line, digest):
    """-> a cited row of the slice as one half-verse, its pādas joined."""
    return " ".join(_padas(line, digest))


def _word(path, line, digest, index):
    """-> word `index` (from 0) of a cited row of `path`: of a slice row's
    verse text with the pāda mark dropped, or of a song line."""
    text = CL.cite(path, line, digest).split("\t")[-1]
    return text.replace(" | ", " ").split()[index]


def _cut(word, *cuts):
    """-> `word` split at the given code-point positions."""
    bounds = (0, *cuts, len(word))
    return [word[a:b] for a, b in zip(bounds, bounds[1:])]


# Bhāravi, Kirātārjunīya, sarga 1 (DCS: Kirātārjunīya-0000, 'Kir, 1'), each
# row a HALF-VERSE of two pādas: (label, line, digest).
#: verses 1-2, vaṃśastha.
KIR_VAMSASTHA_ROWS = (("1.1, half 1", 97, "1fa310199b"),
                      ("1.1, half 2", 98, "5e2223fadd"),
                      ("1.2, half 1", 99, "33256134f0"),
                      ("1.2, half 2", 100, "5051475733"))
#: verses 1.45 and 1.46 -- the sarga-closing metre change, which is the
#: control that stops this being a one-metre test. A module that had merely
#: been fitted to vaṃśastha would call these broken lines.
KIR_PUSPITAGRA_ROWS = (("1.45, half 1", 185, "2abfc4e77a"),
                       ("1.45, half 2", 186, "dbe055b59f"))
KIR_MALINI_ROWS = (("1.46, half 1", 187, "975cfe05a3"),
                   ("1.46, half 2", 188, "16129df7f9"))
#: Kirātārjunīya sarga 11, verses 1-3 (DCS: Kirātārjunīya-0010, 'Kir, 11'),
#: which is in anuṣṭubh -- the śloka.
KIR_ANUSTUBH_ROWS = (("11.1, half 1", 1147, "c8c5f189cf"),
                     ("11.1, half 2", 1148, "2fbafcab23"),
                     ("11.2, half 1", 1149, "7855b427db"),
                     ("11.2, half 2", 1150, "fac3397a8d"),
                     ("11.3, half 1", 1151, "e06a170f1f"),
                     ("11.3, half 2", 1152, "d812d93692"))
KIR_VAMSASTHA = [_half(n, d) for _l, n, d in KIR_VAMSASTHA_ROWS]
KIR_PUSPITAGRA = [_half(n, d) for _l, n, d in KIR_PUSPITAGRA_ROWS]
KIR_MALINI = [_half(n, d) for _l, n, d in KIR_MALINI_ROWS]
KIR_ANUSTUBH = [_half(n, d) for _l, n, d in KIR_ANUSTUBH_ROWS]

# Jayadeva, Gītagovinda 1.1 (DCS: Gītagovinda-0000, 'GītGov, 1'), the maṅgala
# verse, in śārdūlavikrīḍita: one line of the song file, split into its two
# pādas of 19 after its sixth word.
_GG_1_1 = CL.cite(GITA, 52, "8c4c36eeb9").split()
GG_PADA1_DCS = " ".join(_GG_1_1[:6])
GG_PADA2_DCS = " ".join(_GG_1_1[6:])

#: IAST vowel letters; `ai` and `au` open on `a`, so a word-initial test
#: covers them.
VOWELS = "aāiīuūṛṝḷḹeo"


def _transmitted(pada):
    """-> the transmitted (sandhied) reading of a pāda the DCS gives
    de-sandhied, by this file's own statement of the three external-sandhi
    rules that pāda needs, applied at each word's end before the next word:
    a final `m` before a consonant is written anusvāra `ṃ`; a final `uḥ`
    before a vowel is `ur`; a final `t` before a vowel is `d`."""
    words = pada.split()
    out = []
    for w, nxt in zip(words, words[1:] + [None]):
        if nxt is not None:
            if w.endswith("m") and nxt[0] not in VOWELS:
                w = w[:-1] + "ṃ"
            elif w.endswith("uḥ") and nxt[0] in VOWELS:
                w = w[:-1] + "r"
            elif w.endswith("t") and nxt[0] in VOWELS:
                w = w[:-1] + "d"
        out.append(w)
    return " ".join(out)


#: The same pāda as it is recited, with sandhi intact. None of its changes
#: alters the syllable count.
GG_PADA2_TRANSMITTED = _transmitted(GG_PADA2_DCS)

#: Gītagovinda, aṣṭapadī 1, whose couplets carry textbook antya-prāsa: for
#: each, (verse, line, digest, word ending the first half-line). The second
#: half-line ends on the line's last word.
GG_ANTYA_ROWS = (("1.5", 69, "8db585a2eb", 3), ("1.6", 73, "7e94a7c320", 4),
                 ("1.7", 77, "43d7900066", 4), ("1.8", 81, "fa9afbc296", 3),
                 ("1.11", 89, "2096c68c79", 2))
GG_ANTYA_PRASA = [(_word(GITA, n, d, i), _word(GITA, n, d, -1))
                  for _v, n, d, i in GG_ANTYA_ROWS]

# Single words, each taken from a cited row by its position.
#: Kir 1.1, half 1: four words of the first half-verse.
CLUSTER_WORD = _word(SLICE, 97, "1fa310199b", 2)
ANUSVARA_WORD = _word(SLICE, 97, "1fa310199b", 5)
M_FINAL_WORD = _word(SLICE, 97, "1fa310199b", 6)
NEXT_VOWEL_WORD = _word(SLICE, 97, "1fa310199b", 7)
#: Kir 1.1, half 2: a name with two aspirates and a retroflex cluster, a
#: word closing on visarga, and a word ending on the diphthong au.
TWO_ASPIRATE_NAME = _word(SLICE, 98, "5e2223fadd", 4)
VISARGA_WORD = _word(SLICE, 98, "5e2223fadd", 6)
AU_FINAL_WORD = _word(SLICE, 98, "5e2223fadd", 3)
#: Kir 1.2, half 2: a word with the diphthong ai.
AI_WORD = _word(SLICE, 100, "5051475733", 10)
#: Kir 1.41, half 2: a half-verse holding a vowelless sandhi remnant.
VOWELLESS_ROW = (178, "dfd807a4e7")
VOWELLESS_TOKEN = _word(SLICE, *VOWELLESS_ROW, 3)
#: Kir 1.45, half 2: a word ending on a short vowel.
SHORT_FINAL_WORD = _word(SLICE, 186, "dbe055b59f", 6)
#: Gītagovinda: a syllabic ṛ between consonants, and a long vowel before an
#: aspirate.
R_RETROFLEX_WORD = _word(GITA, 879, "e24fc00a75", 3)
LONG_ASPIRATE_WORD = _word(GITA, 52, "8c4c36eeb9", 13)
#: An h after a vowel, which is not aspiration.
H_AFTER_VOWEL_WORD = _word(SLICE, 553, "ade2380626", 6)
#: A word opening on an aspirate and its vowel; the first three letters are
#: that syllable.
ASPIRATE_INITIAL_WORD = _word(SLICE, 109, "5a228de630", 1)
#: A word opening on a consonant and ṛ before a two-consonant cluster.
R_BEFORE_CLUSTER_WORD = _word(SLICE, 554, "cf51d3a4c5", 3)
#: A word whose last vowel is the long ṝ.
LONG_R_WORD = _word(SLICE, 1413, "33fea26909", 2)
#: Three short syllables, the last closed by a stop.
STOP_CLOSED_WORD = _word(SLICE, 672, "07ea891370", 3)
#: A word with ś and ā, for the Harvard-Kyoto refusal.
PALATAL_S_WORD = _word(SLICE, 179, "a4f778f6d7", 1)
#: Two vowel-initial words.
VOWEL_INITIAL_A = _word(SLICE, 52, "941cf3a4bf", 5)
VOWEL_INITIAL_B = _word(SLICE, 57, "80a2774d38", 4)
#: A one-akṣara word.
ONE_AKSARA_WORD = _word(SLICE, 68, "68fefc7a74", 8)
#: A two-syllable vowel-initial word.
VOWEL_INITIAL_TWO = _word(SLICE, 66, "413f3ade08", 0)
#: Gītagovinda 1.5: the aṣṭapadī's first word; Gītagovinda 1.11: a word that
#: opens on the same consonant; and a word ending on an aspirate.
ASTAPADI_FIRST_WORD = _word(GITA, 69, "8db585a2eb", 0)
SAME_ONSET_WORD = _word(GITA, 89, "2096c68c79", 4)
ASPIRATE_FINAL_WORD = _word(GITA, 58, "7af909afd6", -1)
FIRST_END_WORD = GG_ANTYA_PRASA[0][0]
#: First pādas whose second akṣara opens on one consonant, HAND-CHECKED:
#: Gītagovinda (slice row 46) and Kir 1.1 half 2 and 1.2 half 2. And two
#: whose second akṣara opens on two other consonants, hand-checked the same
#: way, for the denominator check.
PRASA_SAME = (_padas(46, "d148a95529")[0], _padas(98, "5e2223fadd")[0],
              _padas(100, "5051475733")[0])
PRASA_OTHER = (_padas(56, "f24d09b5cc")[0], _padas(61, "aabbb5d1a0")[0])

# -- other notations, BUILT by this file's own tables ------------------------
#: The letters Harvard-Kyoto, SLP1 and ITRANS write for the IAST letters the
#: cited words below use. A table of letters, not of words.
HARVARD_KYOTO = {"ṛ": "R", "ṣ": "S", "ṇ": "N", "ś": "z", "ā": "A", "ṃ": "M"}
SLP1 = {"ṛ": "f", "ṣ": "z", "ṇ": "R"}
ITRANS = {"ṛ": "Ri", "ṣ": "Sh", "ṇ": "N", "ā": "aa"}


def _respell(word, table):
    """-> `word` with each IAST letter in `table` replaced by its spelling."""
    return "".join(table.get(c, c) for c in word)


#: Devanāgarī for the consonants and the one vowel sign the cited word uses
#: (KA, SSA, NNA, the sign of ṛ, the virāma).
_DEVA_C = {"k": "क", "ṣ": "ष", "ṇ": "ण"}
_DEVA_SIGN = {"ṛ": "ृ"}
_VIRAMA = "्"


def _devanagari(word):
    """-> `word` written in Devanāgarī, for words of the letters above only:
    a consonant takes the following vowel's sign, carries the inherent `a`
    unwritten, or takes a virāma before another consonant."""
    out, i = [], 0
    while i < len(word):
        c = word[i]
        out.append(_DEVA_C[c])
        nxt = word[i + 1] if i + 1 < len(word) else None
        if nxt == "a":
            i += 2
        elif nxt in _DEVA_SIGN:
            out.append(_DEVA_SIGN[nxt])
            i += 2
        else:
            out.append(_VIRAMA)
            i += 1
    return "".join(out)


HK_FORM = _respell(R_RETROFLEX_WORD, HARVARD_KYOTO)


def test_iast_units_and_the_aspirates():
    print("\n1. Sanskrit — the aspirates are SINGLE consonants")
    cases = (("an aspirate and its vowel", ASPIRATE_INITIAL_WORD[:3], (2,)),
             ("a name with two aspirates and a retroflex cluster",
              TWO_ASPIRATE_NAME, (1, 2, 4, 5, 6, 8, 9, 10, 11)),
             ("a syllabic ṛ and a retroflex pair", R_RETROFLEX_WORD, (1, 2, 3, 4)),
             ("a long vowel before an aspirate", LONG_ASPIRATE_WORD, (1, 2, 4)),
             ("the diphthong ai inside a word", AI_WORD,
              (1, 2, 3, 5, 6, 7, 8, 9)),
             ("an h after a VOWEL, which is not aspiration", H_AFTER_VOWEL_WORD,
              (1, 2, 3, 4)))
    for label, w, cuts in cases:
        got, want = san.units(w), _cut(w, *cuts)
        check(f"units: {label}", got == want,
              "" if got == want else f"got {got}, wanted {want}")
    check("an aspirate never splits into stop + h",
          "h" not in san.units(TWO_ASPIRATE_NAME),
          "count the cluster in characters and the name's first syllable "
          "becomes guru; it is laghu, and the whole line then misses its own "
          "metre while looking sound")
    ai_cut, au_cut = AI_WORD[2:5], AU_FINAL_WORD[-3:]
    check("ai and au are single long nuclei",
          san.units(ai_cut) == _cut(ai_cut, 1) and san.units(au_cut) == _cut(au_cut, 1),
          f"{san.units(ai_cut)} / {san.units(au_cut)}")


def test_syllabic_r_is_a_nucleus():
    print("\n2. Sanskrit — ṛ ṝ ḷ ḹ are NUCLEI, not consonants")
    got = [(x.text, x.nucleus) for x in S.syllabify(R_RETROFLEX_WORD)]
    check("a consonant and ṛ before a cluster are one syllable with nucleus ṛ",
          got == list(zip(_cut(R_RETROFLEX_WORD, 2), (R_RETROFLEX_WORD[1], R_RETROFLEX_WORD[4]))), str(got))
    check("a ṛ-word before a two-consonant cluster is two syllables, not one",
          [x.text for x in S.syllabify(R_BEFORE_CLUSTER_WORD)] == _cut(R_BEFORE_CLUSTER_WORD, 2),
          "read ṛ as a consonant and the word's first syllable becomes a "
          "three-consonant onset with no vowel at all")
    check("ṝ is a long nucleus",
          S.syllabify(LONG_R_WORD)[-1].nucleus == LONG_R_WORD[3]
          and S.syllabify(LONG_R_WORD)[-1].prominence == 1)


def test_guru_and_laghu():
    print("\n3. Sanskrit — the four ways to be guru, and the one to be laghu")
    check("an aspirate and its vowel are LAGHU: the aspirate is one "
          "consonant, so nothing follows the vowel",
          [x.prominence for x in S.syllabify(ASPIRATE_INITIAL_WORD[:3])] == [0],
          "a per-character loop sees a stop and an h, calls it a cluster, and "
          "returns guru")
    check("a short vowel before a GENUINE cluster is guru (by position)",
          [x.prominence for x in S.syllabify(CLUSTER_WORD)] == [0, 0, 1, 0],
          "the third syllable is heavy because a two-consonant cluster "
          "follows it, and this is the rule most easily got wrong")
    check("a long nucleus is guru",
          [x.prominence for x in S.syllabify(LONG_ASPIRATE_WORD)] == [1, 1])
    check("anusvāra makes a syllable guru",
          S.syllabify(ANUSVARA_WORD)[-1].prominence == 1
          and "ṃ" in S.syllabify(ANUSVARA_WORD)[-1].coda)
    check("visarga makes a syllable guru",
          S.syllabify(VISARGA_WORD)[-1].prominence == 1
          and [x.prominence for x in S.syllabify(VISARGA_WORD)] == [0, 1, 0, 1])
    check("a consonant-closed final syllable is guru before a pause",
          [x.prominence for x in S.syllabify(STOP_CLOSED_WORD)] == [0, 0, 1])
    check("moras are 2 for guru and 1 for laghu",
          [x.moras for x in S.syllabify(STOP_CLOSED_WORD)] == [1, 1, 2]
          and all((x.moras == 2) == (x.prominence == 1)
                  for x in S.syllabify(TWO_ASPIRATE_NAME)))
    check("the name in Kir 1.1 scans ⏑ — ⏑ —, which needs BOTH aspirates and "
          "the retroflex cluster counted right",
          [x.prominence for x in S.syllabify(TWO_ASPIRATE_NAME)] == [0, 1, 0, 1],
          "the first syllable is laghu (its aspirate is one consonant), the "
          "second guru (a retroflex and an aspirate are two)")


def test_position_reaches_across_the_word_boundary():
    print("\n4. Sanskrit — a pāda is not the sum of its words' scansions")
    phrase = f"{M_FINAL_WORD} {NEXT_VOWEL_WORD}"
    check("a word closed by m is guru alone",
          [x.prominence for x in S.syllabify(M_FINAL_WORD)] == [1])
    check("before a vowel-initial word its m opens the next syllable, and "
          "the syllable it closed alone is LAGHU",
          [x.text for x in S.scan_pada(phrase, anceps=False)]
          == _cut(M_FINAL_WORD + NEXT_VOWEL_WORD, 2, 4, 6)
          and S.pattern(phrase, anceps=False) == "llgl",
          "the m is the onset of the following vowel; scanning word by word "
          "and joining the lists gives a metrically wrong line that still "
          "looks like a line")
    check("syllabify REFUSES whitespace rather than scanning a phrase",
          S.syllabify(phrase) == [],
          "it points the caller at scan_pada instead of quietly getting the "
          "position rule wrong")
    check("maximal onset puts the whole cluster on the following akṣara",
          [x.text for x in S.syllabify(ANUSVARA_WORD)] == _cut(ANUSVARA_WORD, 2),
          "which is what Devanāgarī does: a conjunct is written attached to "
          "the vowel that follows it")
    # Found by running the module over the whole corpus rather than over its
    # author's examples: a few DCS tokens have NO VOWEL at all -- a short
    # particle whose vowel sandhi took, written with the consonants alone.
    # A vowelless token has no syllable of its own, and its consonants are
    # the onset of the next word's first vowel -- which is what sandhi means.
    vowelless = _half(*VOWELLESS_ROW)
    t = VOWELLESS_TOKEN
    check("a vowelless sandhi remnant has no syllable of its own",
          san.units(t) == [t[1], t[2]] and S.syllabify(t) == [],
          "[] is the right answer for a token with no nucleus, and it is not "
          "a refusal: units() reads it fine")
    check("and the pāda containing it still scans exactly",
          S.scans_as(vowelless, pada_template(VAMSASTHA)) is True,
          f"Kir 1.41 {S.pattern(vowelless)} — the remnant's two consonants "
          f"attach to the next word's vowel. A module that scanned word by "
          f"word would have dropped this token and shifted every position "
          f"after it")


def test_unicode_normalisation_is_explicit():
    print("\n5. Sanskrit — NFD input must not silently change every retroflex")
    line = _padas(98, "5e2223fadd")[1]
    nfd = unicodedata.normalize("NFD", line)
    check("the NFC and NFD forms of one line are different strings",
          nfd != line, f"NFC {len(line)} chars, NFD {len(nfd)} chars")
    check("and they scan identically, because normalisation is done not hoped",
          S.pattern(nfd) == S.pattern(line) == VAMSASTHA,
          f"NFC {S.pattern(line)} / NFD {S.pattern(nfd)}")
    check("a composed ṣ and a decomposed ṣ are the same phoneme",
          san.units(unicodedata.normalize("NFD", R_RETROFLEX_WORD))
          == _cut(R_RETROFLEX_WORD, 1, 2, 3, 4),
          "in NFD ṣ is s + U+0323; a membership test on the raw string sees a "
          "bare s and an unknown mark, and every retroflex changes class")


def test_other_transliterations_are_refused():
    print("\n6. Sanskrit — every other notation is refused, never converted")
    cases = ((HK_FORM, "Harvard-Kyoto (case is phonemic: R=ṛ, S=ṣ)"),
             (_respell(PALATAL_S_WORD, HARVARD_KYOTO), "Harvard-Kyoto (z=ś, A=ā)"),
             (_respell(R_RETROFLEX_WORD, SLP1), "SLP1 (f=ṛ, z=ṣ, R=ṇ)"),
             (_respell(LONG_ASPIRATE_WORD, ITRANS), "ITRANS (aa=ā)"),
             (_respell(R_RETROFLEX_WORD, ITRANS), "ITRANS (Ri=ṛ, Sh=ṣ)"),
             (_devanagari(R_RETROFLEX_WORD), "Devanāgarī"),
             (ANUSVARA_WORD.replace("ṃ", "ṁ"), "ISO 15919 anusvāra"),
             (LONG_ASPIRATE_WORD[0].upper() + LONG_ASPIRATE_WORD[1:], "IAST but CAPITALISED"))
    check("CONTROL: each built form differs from the cited IAST word it was "
          "built from, so a refusal below is a refusal of the notation",
          len({bad for bad, _w in cases}) == len(cases)
          and not any(bad in (R_RETROFLEX_WORD, PALATAL_S_WORD, LONG_ASPIRATE_WORD, ANUSVARA_WORD)
                      for bad, _w in cases))
    for bad, why in cases:
        got = (san.units(bad), S.syllabify(bad),
               S.rhymes(bad, FIRST_END_WORD), S.alliterates(bad, FIRST_END_WORD))
        ok = got == (None, [], None, None)
        check(f"refused — {why}", ok, "" if ok else f"got {got}")
    check("Harvard-Kyoto is the DANGEROUS one and it is closed",
          S.syllabify(HK_FORM) == [] and S.syllabify(HK_FORM.lower()) != [],
          "case-folded, the Harvard-Kyoto spelling is a legal IAST string — "
          "so a module that lowercased its input would read the word as one "
          "syllable with a four-consonant onset and never say so")
    capital = LONG_ASPIRATE_WORD[0].upper() + LONG_ASPIRATE_WORD[1:]
    check("a caller holding capitalised IAST must lowercase it themselves",
          S.syllabify(capital) == [] and S.syllabify(LONG_ASPIRATE_WORD) != [],
          "which makes the notation THEIR declaration, not this module's guess")


def test_vamsastha():
    print("\n7. TRADITION — Kirātārjunīya 1.1-1.2 is exact vaṃśastha")
    tmpl = pada_template(VAMSASTHA)
    for (label, _n, _d), ln in zip(KIR_VAMSASTHA_ROWS, KIR_VAMSASTHA):
        got = S.pattern(ln)
        ok = S.scans_as(ln, tmpl)
        check(f"Kir {label} scans as vaṃśastha", ok is True,
              f"{got}" if ok else f"{got}, wanted {tmpl}")
    check("the template is ja-ta-ja-ra twice with anceps at 12 and 24",
          tmpl == "lglggllglglx" * 2, tmpl)


def test_the_sarga_closing_metre_change():
    print("\n8. TRADITION — the sarga-closing metres, which stop this being a "
          "one-metre test")
    for (label, _n, _d), ln in zip(KIR_PUSPITAGRA_ROWS, KIR_PUSPITAGRA):
        ok = S.scans_as(ln, PUSPITAGRA_ODD + PUSPITAGRA_EVEN[:-1] + "x")
        check(f"Kir {label} scans as puṣpitāgrā", ok is True, S.pattern(ln))
    for (label, _n, _d), ln in zip(KIR_MALINI_ROWS, KIR_MALINI):
        ok = S.scans_as(ln, pada_template(MALINI))
        check(f"Kir {label} scans as mālinī", ok is True, S.pattern(ln))
    check("puṣpitāgrā is an ardhasamavṛtta: 12 + 13, not 12 + 12",
          len(PUSPITAGRA_ODD) == 12 and len(PUSPITAGRA_EVEN) == 13)
    check("a vaṃśastha line does NOT scan as mālinī, and vice versa",
          S.scans_as(KIR_VAMSASTHA[0], pada_template(MALINI)) is False
          and S.scans_as(KIR_MALINI[0], pada_template(VAMSASTHA)) is False,
          "a readable pāda of the wrong shape is False, which is an answer; "
          "None is reserved for a pāda that could not be read at all")


def test_pathya_anustubh():
    print("\n9. TRADITION — Kirātārjunīya sarga 11 is pathyā anuṣṭubh")
    for (label, _n, _d), ln in zip(KIR_ANUSTUBH_ROWS, KIR_ANUSTUBH):
        got = S.pattern(ln)
        ok = S.scans_as(ln, ANUSTUBH)
        check(f"Kir {label} scans as pathyā anuṣṭubh", ok is True,
              f"{got}" if ok else f"{got}, wanted {ANUSTUBH}")
    check("the śloka's signature is positions 5-7: ⏑ — — then ⏑ — ⏑",
          ANUSTUBH == "xxxxlggxxxxxlglx", ANUSTUBH)
    p = S.pattern(KIR_ANUSTUBH[2])
    check("an avagraha is silent and contributes no mora",
          p is not None and len(p) == 16,
          "Kir 11.2 half 1 — its ' marks an `a` elided by sandhi, so it is "
          f"dropped rather than parsed; pattern {p}")


def test_sardulavikridita_and_the_orthographic_layer():
    print("\n10. TRADITION — Gītagovinda 1.1, and what de-sandhi does to it")
    tmpl = SARDULA[:-1] + "x"
    dcs, sung = GG_PADA2_DCS.split(), GG_PADA2_TRANSMITTED.split()
    changed = [(a, b) for a, b in zip(dcs, sung) if a != b]
    check("CONTROL: the built transmitted reading changes the last letter of "
          "six words of the DCS pāda and nothing else",
          len(dcs) == len(sung) and len(changed) == 6
          and all(len(a) == len(b) and a[:-1] == b[:-1] for a, b in changed),
          f"{len(changed)} word(s) changed")
    check("pāda 1 (DCS) scans as śārdūlavikrīḍita",
          S.scans_as(GG_PADA1_DCS, tmpl) is True, S.pattern(GG_PADA1_DCS))
    check("pāda 2 (transmitted) scans as śārdūlavikrīḍita",
          S.scans_as(GG_PADA2_TRANSMITTED, tmpl) is True,
          S.pattern(GG_PADA2_TRANSMITTED))
    got = S.pattern(GG_PADA2_DCS)
    diff = [i for i, (a, b) in enumerate(zip(got, tmpl), 1)
            if b != "x" and a != b]
    check("pāda 2 (DCS de-sandhied) FAILS, at syllable 4 alone",
          S.scans_as(GG_PADA2_DCS, tmpl) is False and diff == [4],
          f"{got}: misses at position(s) {diff} — syllable 4 is where the DCS "
          f"restores a visarga the transmitted text writes as r. The module "
          f"is right and the ORTHOGRAPHIC LAYER is what broke; scanning DCS "
          f"segmented text is not scanning the recited verse")
    check("the two readings have the same syllable COUNT, so nothing looks wrong",
          len(S.pattern(GG_PADA2_DCS)) == len(S.pattern(GG_PADA2_TRANSMITTED))
          == 19,
          "which is why this is a silent failure and not a loud one")


def test_the_pada_final_syllable_is_anceps():
    print("\n11. Sanskrit — the declared anceps decision")
    ln = KIR_PUSPITAGRA[1]
    strict = S.pattern(ln, anceps=False)
    reported = S.pattern(ln)
    check("a pāda-final laghu is reported as ?, not silently promoted",
          strict.endswith("l") and reported.endswith("?"),
          f"strict {strict[-6:]} / reported {reported[-6:]} — the "
          f"indeterminacy is a fact about the METRE, not the phonology, so it "
          f"is reported rather than resolved")
    check("prominence is None there and moras stays at the strict 1",
          S.scan_pada(ln)[-1].prominence is None
          and S.scan_pada(ln)[-1].moras == 1)
    check("and a template asking for guru accepts it",
          S.scans_as(ln, PUSPITAGRA_ODD + PUSPITAGRA_EVEN) is True,
          "anceps promotes light to heavy and never the reverse")
    check("a pāda-final GURU is not touched",
          S.pattern(KIR_VAMSASTHA[0]).endswith("g")
          and S.scan_pada(KIR_VAMSASTHA[0])[-1].prominence == 1)
    check("syllabify() never applies anceps — a word is not a pāda",
          S.syllabify(SHORT_FINAL_WORD)[-1].prominence == 0)


def test_antya_prasa():
    print("\n12. TRADITION — antya-prāsa in the Gītagovinda's first aṣṭapadī")
    for (verse, _n, _d, _i), (a, b) in zip(GG_ANTYA_ROWS, GG_ANTYA_PRASA):
        r = S.rhymes(a, b)
        check(f"aṣṭapadī 1, verse {verse}: the half-line ends rhyme", r is True,
              "" if r else f"got {r}")
    a, b = GG_ANTYA_PRASA[1]
    check("verse 1.6's pair is why the whole akṣara is compared",
          S.rhymes(a, b) is True
          and S.syllabify(a)[-2].nucleus != S.syllabify(b)[-2].nucleus,
          "the shared run is the last akṣara; the vowels before it do not "
          "agree, so a nucleus-and-coda key would call the textbook case a "
          "non-rhyme")
    check("an aspirate is not its plain stop: a word ending on the aspirate "
          "does not rhyme with verse 1.5's first end word",
          S.rhymes(FIRST_END_WORD, ASPIRATE_FINAL_WORD) is False)
    check("depth is declared, not assumed — and both answers are right",
          S.rhymes(a, b, depth=1) is True
          and S.rhymes(a, b, depth=2) is False,
          "the shared run is more than one akṣara's rime and less than two")
    check("a word shorter than the declared depth returns None, not False",
          S.rhymes(ONE_AKSARA_WORD, FIRST_END_WORD, depth=2) is None,
          "'cannot be compared at this depth' is not 'does not rhyme'")
    depths = [S.prasa_depth(a, b) for a, b in GG_ANTYA_PRASA]
    check("prasa_depth counts the shared run in phonemes",
          depths == [4, 3, 4, 5, 4], str(depths))
    check("and counts an aspirate as ONE",
          S.prasa_depth(FIRST_END_WORD, ASPIRATE_FINAL_WORD) == 2,
          "the final vowel and m only: the aspirate against the plain stop "
          "ends the run, where a character count would have read stop + h "
          "and agreed on the stop")
    key, share, _k = S.antya_prasa([a for a, _b in GG_ANTYA_PRASA])
    check("five different couplet-finals share no single end-rhyme",
          share <= 0.4, f"most common key on {share:.0%} of the pādas")


def test_anuprasa_and_the_prasa_anchor():
    print("\n13. Sanskrit — anuprāsa, and dvitīyākṣara-prāsa's anchor")
    check("the aṣṭapadī's first word and a word opening on its consonant "
          "alliterate",
          S.alliterates(ASTAPADI_FIRST_WORD, SAME_ONSET_WORD) is True)
    check("strict=True wants the whole onset, so a cluster does not answer "
          "its first consonant",
          S.alliterates(ASTAPADI_FIRST_WORD, SAME_ONSET_WORD, strict=True) is False)
    check("two vowel-initial words do NOT alliterate",
          S.alliterates(VOWEL_INITIAL_A, VOWEL_INITIAL_B) is False,
          "Finnish and Somali treat vowel-initial words as one class; that is "
          "a fact about those traditions. anuprāsa is a repeated CONSONANT, "
          "and there is none here to repeat")
    check("an unreadable word gives None, distinct from False",
          S.alliterates(HK_FORM, SAME_ONSET_WORD) is None)
    pada = _padas(97, "1fa310199b")[0]
    a = S.prasa_anchor(pada)
    check("the anchor is the SECOND akṣara of the pāda",
          a is not None and a.text == pada[3:6] and a.onset == (pada[3],),
          None if a is None else f"{a.text!r} onset {a.onset}")
    check("a one-akṣara pāda returns None, not the first syllable",
          S.prasa_anchor(ONE_AKSARA_WORD) is None and S.prasa_anchor(VOWEL_INITIAL_B[0]) is None,
          "a pāda with one akṣara has no second one, and saying so is the "
          "answer; returning the first would be a quiet wrong number")
    check("an unreadable pāda returns None rather than crashing",
          S.prasa_anchor(f"{HK_FORM} {VOWEL_INITIAL_TWO}") is None)
    # The hand-check, written down: each cited pāda's second akṣara, as the
    # cut that holds it, and its onset as that cut's first letter.
    cuts = ((3, 5), (3, 5), (3, 5), (1, 4), (3, 5))
    got = [S.prasa_anchor(p) for p in PRASA_SAME + PRASA_OTHER]
    check("CONTROL: every cited prāsa pāda's anchor is the akṣara its "
          "hand-check names",
          all(a is not None and a.text == p[i:j] and a.onset == (p[i],)
              for a, p, (i, j) in zip(got, PRASA_SAME + PRASA_OTHER, cuts)),
          str([None if a is None else a.text for a in got]))
    cons, share, anchors = S.prasa(list(PRASA_SAME))
    check("prāsa is a per-stanza measure, reported as a share",
          cons == "v" and share == 1.0,
          f"anchor consonant {cons!r} on {share:.0%} of pādas — three cited "
          f"first pādas, their anchors hand-checked; whether a whole DCS "
          f"stanza satisfies dvitīyākṣara-prāsa is a claim about that text, "
          f"not about this module, and it is not asserted here")
    # EXACT SINCE 2026-12-07. The bound was `<= 0.34`, and with three
    # readable pādas of three different anchors a dropped fourth gives 1/3,
    # which passed it: the check could not see the defect it names. Four
    # pādas, three readable with three different anchor consonants (hand-
    # checked), and one with a single akṣara: the share is 1 of 4.
    _c, share2, _a = S.prasa([PRASA_SAME[1], *PRASA_OTHER, ONE_AKSARA_WORD])
    check("a short or unreadable pāda stays in the DENOMINATOR",
          share2 == 1 / 4, f"{share2:.0%} — doctrine 27: a draw that fails "
          f"the filter is a denominator, not a dropped row")


def test_the_grid_is_the_mora_and_stress_is_refused():
    print("\n14. Sanskrit — prominence is quantity, and stress is refused")
    check("grid_unit is the mora, declared", S.grid_unit == "mora")
    check("prominence carries guru/laghu, not stress",
          set(x.prominence for x in S.syllabify(TWO_ASPIRATE_NAME)) <= {0, 1}
          and [x.moras for x in S.syllabify(TWO_ASPIRATE_NAME)] == [1, 2, 1, 2])
    check("prominences() returns the quantitative binary",
          S.prominences(CLUSTER_WORD) == [0, 0, 1, 0])
    try:
        S.stresses(CLUSTER_WORD)
        check("asking for STRESS raises", False, "it returned a pattern")
    except Unsupported as e:
        check("asking for STRESS raises", True, str(e)[:74])
    check("moras() totals a pāda",
          S.moras(f"{M_FINAL_WORD} {NEXT_VOWEL_WORD}") == 5,
          "1 + 1 + 2 + 1 — the final syllable is anceps and is counted at its "
          "strict 1; applying the metre's licence is the caller's job")
    check("an unreadable pāda gives None from every measure",
          S.moras(HK_FORM) is None and S.pattern(HK_FORM) is None
          and S.scans_as(HK_FORM, "gg") is None,
          "None means 'could not read'; False means 'read it, and it does not "
          "scan'")


def test_it_declares_itself_and_registers():
    print("\n15. Sanskrit — it declares what it reads and what it is")
    d = S.declaration()
    for k in ("language", "name", "notation", "grid_unit", "prominence_rule",
              "relation", "source"):
        check(f"declares {k}", bool(d.get(k)) and d[k] != "unset",
              f"{k}: {str(d.get(k))[:72]}")
    check("language code is san", d["language"] == "san")
    check("the notation names IAST and names what it refuses",
          "IAST" in d["notation"] and "NFC" in d["notation"]
          and "REFUSED" in d["notation"])
    check("the prominence rule says guru/laghu and says it is not stress",
          "guru" in d["prominence_rule"] and "laghu" in d["prominence_rule"]
          and "NOT stress" in d["prominence_rule"])
    check("the relation names prāsa", "prāsa" in d["relation"])
    check("it registered itself", get("san") is not None
          and get("san").language == "san")


def test_no_english_resource():
    print("\n16. nothing here falls back to English")
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(san))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    check("quality.phonology.san imports no English resource",
          "lyric_harness" not in mods and "cmudict" not in mods,
          f"imports: {sorted(mods)}")
    check("and loads no corpus at runtime — it is rules only",
          "open(" not in inspect.getsource(san),
          "the DCS validated it; it is not a dependency")


if __name__ == "__main__":
    for fn in (test_iast_units_and_the_aspirates,
               test_syllabic_r_is_a_nucleus,
               test_guru_and_laghu,
               test_position_reaches_across_the_word_boundary,
               test_unicode_normalisation_is_explicit,
               test_other_transliterations_are_refused,
               test_vamsastha,
               test_the_sarga_closing_metre_change,
               test_pathya_anustubh,
               test_sardulavikridita_and_the_orthographic_layer,
               test_the_pada_final_syllable_is_anceps,
               test_antya_prasa,
               test_anuprasa_and_the_prasa_anchor,
               test_the_grid_is_the_mora_and_stress_is_refused,
               test_it_declares_itself_and_registers,
               test_no_english_resource):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all Sanskrit phonology regressions pass")
