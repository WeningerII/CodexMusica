#!/usr/bin/env python3
"""Regressions for `quality/letter_sound.py`: which letters spell which sounds.

Bug hunt finding 17 (2026-11-21): the same-spelled-ending ban took the wrong
stretch of a word because it counted groups of vowel letters where it needed
vowel sounds. Every worked word below is declared with the ending it must
give, so a new example is a row in a table and not a sentence in a comment.
Since 2026-12-10 section 1's cases are drawn: each is a rule over the last
words of sung lines, and its words are drawn by seed (`CASES`); the rows a
plain rule could not yet reach are still typed, each marked STUCK. Since
2026-12-11 three more cases are drawn, and the declared rows of sections 7,
9 and 10 are rules (below).

Sections:
  1  the three ways the letter count went wrong, each with its control
  2  a vowel sound starts at the first letter of the group that spells it
  3  a word that does not line up says so, and the caller can fall back
  4  the whole dictionary: almost every word lines up, and every answer is
     a real ending of its own word
  5  the ban reads these endings
  6  words that end alike and sound alike are cut alike
  7  a word inside a longer word keeps its vowels on its own letters
  8  a word said as its letters' names shares its ending with no word
  9  a name in Mc
 10  two vowel letters that spell one vowel are cut at the first
 11  a silent u belongs to the ending

Sections 6 to 9 need no judge. Each states a rule that holds whatever the
tables say, finds every dictionary word the rule covers, and takes the
expected answer from the rule, never from the tables' own output. The words
that break a rule are declared by name with the reason, so one row fixed and
another broken cannot pass as "the same count". The declared rows are not
examples picked by hand: they are each check's own output over every
dictionary word, pinned whole, with a reason beside each. ~~Sections 7 and
9 too~~ DERIVED 2026-12-11: there the reasons are rules, so no name is
typed. Section 7 asks its rule where the reasons say its premise holds and
counts the breaks outside it, by clause (a count, said to be weaker);
section 9 takes the names in Mc that do not line up from the raw dictionary.

Section 10 was judged: review read the tables as improved on 2026-11-27
word by word and found seventeen words cut at the second letter of a pair
that spells one vowel (`quay` at `y`). Fourteen are repaired and declared
with their endings; three are left wrong on purpose and declared by name.
Its dictionary-wide rule takes its pairs from this file's own table.
~~Declared~~ REMOVED, FIXED and DERIVED 2026-12-11: the pairs are the
program's own tables, the repaired words are rows of that rule, the pairs
whose vowel starts at the second letter are those outside the tables'
premise, and the controls and the words left wrong on purpose are runs of a
second rule over every run of vowel letters the tables do not hold
(`run_rule`), with the counts it places each way.

Sections 8 and 11 hold two decisions the owner made on 2026-11-27, when the
pairs each choice would stop or allow were put to him. A pair with a word
said as its letters' names (`tv`, `fbi`) is never refused by this ban: the
word's key is a mark no spelling holds and then its own letters (`letters
fbi`), which no other word's key can equal. ~~is left alone: its key is the old form's, so `tv` and `mtv` are two
endings, as before finding 17 was fixed~~ REPLACED the same evening: that
was his first answer; shown that it left `fbi` and `alibi` one ending, he
chose "Never refuse these pairs". A silent u belongs to the ending: `guide`
is `uide` and `buy` is `uy`, so `guide` and `side`, `buy` and `my` are two
endings, as before. Each section states its decision as a rule over every
dictionary word, with the count the rule covers.

Run: python3 quality/test_letter_sound.py
"""

import functools
import os
import random
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import Lexicon  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality import letter_sound as LS  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def latest_stress_from_end(phones):
    """The rhyme judge's own anchor (`lyric_harness.anchor`): the latest
    vowel sound carrying primary or secondary stress, counted from the end;
    the last vowel sound when none is stressed."""
    vowels = [p for p in phones if LS.is_vowel_sound(p)]
    for idx in range(len(vowels) - 1, -1, -1):
        if vowels[idx][-1] in "12":
            return len(vowels) - idx
    return 1


def ending(lex, word):
    """The word's letters from its rhyming vowel on, or None."""
    phones, unread = lex.transcribe_word(word)
    if unread or not phones:
        return None
    return LS.spelled_from(word, phones, latest_stress_from_end(phones))


# THE DECLARED CASES, DRAWN (2026-12-10, the owner's ruling of 1 Dec 2026
# that no test types its own words). Section 1 held 55 typed words in 14
# cases. Each case is now a rule over the last words of sung lines
# (`corpus_lines.draw_words`), and the words are drawn by seed. A case's
# pool is chosen on the word's SPELLING and its RAW dictionary reading
# (`cmudict.dict` read as plain text, one reading per word), never on what
# `letter_sound` or the ban answers. The ending it must give comes from
# `corpus_lines.spelled_end` (the letters from the last group of vowel
# letters on, a final silent e looked past), under the premise of
# `test_writing_rhyme_bans._ending_letters` (the groups pair one to one with
# the vowel sounds, the rhyme on the last of them), with the case's own
# statement applied: a silent e before a suffix leaves the stem's ending and
# then the suffix; a u after q that the reading says as W, and a first y the
# reading says as Y, are the consonants they are. Measured 2026-12-10 over
# every word the collection ends a line on, each case's rule and the module
# gave the same ending for every word of the pool: -ly 23 words, -ment 8,
# two sounds in one group 13, u after q 39, a first y 36, a silent u 20, a
# final ee 13 (of 43 before the pool was cut to the shape the count got
# wrong, `agree`; the other 30 agree too), a final ue 9.
# DRAWN 2026-12-11: three more cases, from rows that were STUCK below: -s
# after a silent e, -ed adding no vowel, and -ire. Each reads a vowel letter
# the reading says as W or Y as that consonant (`glide_read`), as the u-after-q
# and first-y cases above already do. Measured 2026-12-11 the same way, every
# word of each pool agreeing: -s 258 words in 448 files, -ed 468 in 450,
# -ire 8 in 138.


@functools.lru_cache(maxsize=1)
def _dictionary():
    """-> {word: [reading, ...]}: every reading of every entry of the staged
    `cmudict.dict`, read as plain text, never through the reader."""
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                           []).append(tuple(parts[1:]))
    return out


def one_reading(word):
    """-> the word's one raw dictionary reading, or None when it has none or
    several, or is not plain letters."""
    rs = _dictionary().get(word)
    if not (word.isascii() and word.isalpha() and rs and len(rs) == 1):
        return None
    return rs[0]


def _body(x):
    """The letters with a final silent e (after a consonant letter) dropped."""
    return x[:-1] if len(x) > 1 and x[-1] == "e" and x[-2] not in "aeiouy" \
        else x


def _groups(x):
    return re.findall(r"[aeiouy]+", x)


def ending_letters(word, phones):
    """`test_writing_rhyme_bans._ending_letters` on a raw reading: the
    word's `spelled_end` when its rhyme is on its last vowel sound, its
    groups of vowel letters (a final silent e looked past) pair off one to
    one with its vowel sounds, and it does not begin on a y; else None."""
    if phones is None or latest_stress_from_end(phones) != 1 or not any(
            p[-1] in "12" for p in phones if LS.is_vowel_sound(p)):
        return None
    if (len(_groups(_body(word)))
            != sum(LS.is_vowel_sound(p) for p in phones) or word[:1] == "y"):
        return None
    return CL.spelled_end(word)


def _stem_and(word, suffix, sounds):
    """A word that is a stem in consonant-e and then `suffix`: the stem has
    one reading with an ending of its own (`ending_letters`), and the
    word's one reading is the stem's and then `sounds`. -> the stem's
    ending and then the suffix: the stem's e is silent, so the suffix moves
    no cut."""
    stem = word[:-len(suffix)]
    if (not word.endswith(suffix) or len(stem) < 3 or stem[-1] != "e"
            or stem[-2] in "aeiouy"):
        return None
    phones, own = one_reading(word), one_reading(stem)
    if (phones is None or own is None or ending_letters(stem, own) is None
            or tuple(phones) != tuple(own) + sounds):
        return None
    return CL.spelled_end(stem) + suffix


def case_ly(word):
    return _stem_and(word, "ly", ("L", "IY0"))


def case_ment(word):
    return _stem_and(word, "ment", ("M", "AH0", "N", "T"))


def case_two_sounds(word):
    """One group of two vowel letters spells the word's last two vowel
    sounds, side by side in the reading, and every other group one sound;
    the rhyme is on the last sound, so the ending starts at the group's
    second letter."""
    phones = one_reading(word)
    if phones is None or word[:1] == "y":
        return None
    at = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)]
    groups = _groups(_body(word))
    if (len(at) < 2 or len(groups) != len(at) - 1 or len(groups[-1]) != 2
            or at[-1] != at[-2] + 1 or latest_stress_from_end(phones) != 1):
        return None
    return CL.spelled_end(word)[1:]


def case_u_after_q(word):
    """A u after q that the reading says as W, right before the vowel the
    rhyme is on: read as the consonant it is."""
    phones = one_reading(word)
    at = word.rfind("qu")
    if phones is None or at < 0 or word[at + 2:at + 3] not in tuple("aeiouy"):
        return None
    vowel = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)][-1]
    if phones[vowel - 2:vowel] != ("K", "W"):
        return None
    return ending_letters(word[:at + 1] + "w" + word[at + 2:], phones)


def case_first_y(word):
    """A y that begins the word before a vowel letter, which the reading
    says as Y: read as the consonant it is."""
    phones = one_reading(word)
    if (phones is None or len(word) < 2 or word[0] != "y"
            or word[1] not in "aeiouy" or phones[0] != "Y"):
        return None
    return ending_letters("j" + word[1:], phones)


def case_silent_u(word):
    """The group the ending starts at begins with a u after a consonant
    letter, and the reading has no W or Y before that vowel, which is not
    one of u's own sounds: the u spells nothing. The owner's ruling of
    2026-11-27: it belongs to the ending."""
    phones = one_reading(word)
    end = ending_letters(word, phones)
    if end is None or len(end) < 2 or end[0] != "u" or end[1] not in "aeiouy":
        return None
    at = len(word) - len(end)
    vowel = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)][-1]
    if (at < 1 or word[at - 1] in "aeiouy" or vowel < 1
            or phones[vowel - 1] in ("W", "Y") or phones[vowel][:2] in (
                "UW", "UH")):
        return None
    return end


def case_final_ee(word):
    """A word that ends in a consonant letter and `ee`, after another group
    of vowel letters: the shape the count read as a silent e (`agree`). In
    a word of one group the count was right (`free`), so such a word could
    not show the case."""
    if (len(word) < 3 or not word.endswith("ee") or word[-3] in "aeiouy"
            or len(_groups(word)) < 2):
        return None
    return ending_letters(word, one_reading(word))


def case_final_ue(word):
    """A final ue after g or q that spells nothing: the reading ends on G
    or K. The letters before it have an ending of their own, and the ue
    follows it."""
    phones = one_reading(word)
    if phones is None or not re.search(r"[gq]ue$", word) or phones[-1] not in (
            "G", "K"):
        return None
    stem = word[:-2]
    end = ending_letters(stem, phones)
    return None if end is None else end + "ue"


def glide_read(end, word, phones):
    """`end`, the ending a case gives `word`, with its first letter read as
    the consonant it is where the reading says it as W or Y: the letter can
    spell that sound (the program's VOWEL_LETTER_GLIDES), it starts a group
    of two or more vowel letters, the reading has the sound right before the
    vowel the rhyme is on, and no w or y before the group spells it. The
    u-after-q and first-y cases above state the same for their letters."""
    if end is None or len(end) < 2 or end[1] not in "aeiouy":
        return end
    at = len(word) - len(end)
    vowel = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)][
        -latest_stress_from_end(phones)]
    glide = phones[vowel - 1] if vowel else ""
    if (glide in LS.VOWEL_LETTER_GLIDES.get(end[0], {})
            and word[at - 1:at] != glide.lower()):
        return end[1:]
    return end


def case_s_after_e(word):
    """A stem in consonant-e and then -s, the word's one reading the stem's
    and then S or Z: the stem's e is silent and the s adds no vowel, so the
    ending is the stem's (`ending_letters`, glides read) and then the s."""
    stem = word[:-1]
    if (not word.endswith("s") or len(stem) < 3 or stem[-1] != "e"
            or stem[-2] in "aeiouy"):
        return None
    phones, own = one_reading(word), one_reading(stem)
    if (phones is None or own is None
            or tuple(phones) not in (tuple(own) + ("S",),
                                     tuple(own) + ("Z",))):
        return None
    end = glide_read(ending_letters(stem, own), stem, own)
    return None if end is None else end + "s"


def case_ed(word):
    """A stem and then -ed, or a stem in consonant-e and then -d, the word's
    one reading the stem's and then T or D: the e of the suffix is silent,
    so the ending is the stem's (`ending_letters`, glides read) and then the
    letters added."""
    phones = one_reading(word)
    if phones is None or not word.endswith("d"):
        return None
    stems = []
    if len(word) > 3 and word[-2] == "e" and word[-3] not in "aeiouy":
        stems.append(word[:-1])
    if word.endswith("ed") and len(word) > 3:
        stems.append(word[:-2])
    for stem in stems:
        own = one_reading(stem)
        if own is None or tuple(phones) not in (tuple(own) + ("T",),
                                                tuple(own) + ("D",)):
            continue
        end = glide_read(ending_letters(stem, own), stem, own)
        if end is not None:
            return end + word[len(stem):]
    return None


def case_ire(word):
    """A word in `ire` whose i spells two vowel sounds side by side, the
    rhyme on the first (`desire`: AY1 ER0): every other group of vowel
    letters spells one sound and the final e is silent, so the count of
    groups ran one over. The ending starts at the i (glides read)."""
    phones = one_reading(word)
    if phones is None or not word.endswith("ire") or word[:1] == "y":
        return None
    at = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)]
    if (len(at) < 2 or len(_groups(_body(word))) != len(at) - 1
            or at[-1] != at[-2] + 1 or latest_stress_from_end(phones) != 2
            or phones[at[-2]][-1] not in "12"):
        return None
    return glide_read(CL.spelled_end(word), word, phones)


#: (tag, what the case is and what the letter count gave, its rule: word ->
#: the ending it must give or None, the fewest files its pool may span).
#: A floor under `corpus_lines.MIN_FILES` is the pool's measured span: the
#: case is a narrow spelling, and it is not widened to reach the floor.
CASES = (
    ("silent-e-ly", "a silent e before -ly: the ending starts at the stem's "
     "vowel; the count gave `ely`", case_ly, CL.MIN_FILES),
    ("silent-e-ment", "a silent e before -ment: the same; the count gave "
     "`ement`", case_ment, 9),         # measured: 8 words in 9 files
    ("one-group-two-sounds", "a group of two vowel letters is two sounds, "
     "the rhyme on the second: the ending starts at its second letter; the "
     "count gave `eate` for that kind", case_two_sounds,
     18),                              # measured: 4 words in 18 files
    ("u-after-q", "a u after q is the w sound: the ending starts after it; "
     "the count gave `ueen` for that kind", case_u_after_q, CL.MIN_FILES),
    ("first-y", "a y that begins the word is a consonant: the ending starts "
     "after it; the count kept the y, so gave the whole word", case_first_y,
     CL.MIN_FILES),
    ("silent-u", "a silent u belongs to the ending (the owner's ruling, "
     "2026-11-27)", case_silent_u, CL.MIN_FILES),
    ("final-ee", "a final `ee` is the vowel, not a silent e; the count read "
     "it as one and cut a group early", case_final_ee, CL.MIN_FILES),
    ("final-ue", "a final `ue` after g or q is silent; the count gave `ue`",
     case_final_ue, 10),               # measured: 9 words in 10 files
    ("s-after-silent-e", "-s after a silent e: the e of -es is silent, so the "
     "ending is the stem's and then the s; the count gave `es`",
     case_s_after_e, CL.MIN_FILES),
    ("ed-no-vowel", "-ed that adds no vowel: its e is silent, so the ending "
     "is the stem's and then the letters added; the count gave `ed`",
     case_ed, CL.MIN_FILES),
    ("ire", "-ire: the i spells two sounds and the last e is silent, so the "
     "count ran one over", case_ire, CL.MIN_FILES),
)


@functools.lru_cache(maxsize=None)
def case_ending(word):
    """-> the ending the drawn case that covers `word` says it must give,
    or None when no case of CASES covers it."""
    for _tag, _what, rule, _floor in CASES:
        got = rule(word)
        if got is not None:
            return got
    return None


@functools.lru_cache(maxsize=None)
def case_words(tag, n=2):
    """-> n words of the case `tag`, drawn by seed (`LYRIC_DRAW_SEED`), each
    the last word of a sung line. Raises `corpus_lines.PoolTooSmall` when the
    case's pool is narrower than its floor."""
    _tag, _what, rule, floor = next(c for c in CASES if c[0] == tag)
    return tuple(d["word"] for d in CL.draw_words(
        n, f"letter_sound/{tag}", where=lambda w: rule(w) is not None,
        min_files=floor))


def raw_rime(word):
    """-> (the sounds from the rhyming vowel on, stress marks dropped; the
    consonant just before that vowel, "" when none) off the word's one raw
    reading, or None. The rhyming vowel is the latest stressed one."""
    ph = one_reading(word)
    if ph is None or not any(p[-1:] in ("1", "2") for p in ph):
        return None
    at = [n for n, p in enumerate(ph) if LS.is_vowel_sound(p)][
        -latest_stress_from_end(ph)]
    before = ph[at - 1] if at and not LS.is_vowel_sound(ph[at - 1]) else ""
    return tuple(p.rstrip("012") for p in ph[at:]), before


@functools.lru_cache(maxsize=1)
def _cased_by_rime():
    """-> {sounds from the rhyming vowel on: {line-final word a drawn case
    covers}}."""
    out = {}
    for ws in CL._end_words().values():
        for w in ws:
            if case_ending(w) is not None:
                out.setdefault(raw_rime(w)[0], set()).add(w)
    return out


def case_pair(tag, draw_tag, same=True, partner_end=None):
    """-> two line-final words that rhyme on another consonant before the
    vowel (so neither is the other's last syllable, nor are they alike from
    that syllable's start), drawn by seed: the first of the case `tag`, the
    second of any drawn case, their case endings equal (`same`) or not; or,
    given `partner_end`, the second's case ending is `partner_end` of the
    first's. Raises `corpus_lines.PoolTooSmall` when the collection holds
    none."""
    rule = next(c[2] for c in CASES if c[0] == tag)

    def fits(x, w):
        if partner_end is not None:
            return case_ending(x) == partner_end(rule(w))
        return (case_ending(x) == rule(w)) == same

    def mates(w):
        sounds, before = raw_rime(w)
        return {x for x in _cased_by_rime().get(sounds, ())
                if x != w and fits(x, w) and raw_rime(x)[1] != before}

    first = CL.draw_words(1, draw_tag, where=lambda w: (
        rule(w) is not None and bool(mates(w))), min_files=1)[0]["word"]
    second = CL.draw_words(1, draw_tag + "/match",
                           where=mates(first).__contains__,
                           min_files=1)[0]["word"]
    return first, second


#: (word, the ending it must give, why the row is here)
#: STUCK 2026-12-10: the rows below are still typed. Each belongs to a case
#: whose rule, put as plainly as the drawn cases above, gives some word of
#: the collection's line-final words another ending than the module does,
#: so a drawn check would fail at some seed unless the rule were narrowed to
#: agree, which the conversion does not do (measured over every line-final
#: word, one dictionary reading each):
#:   ~~-s after a silent e     3 of 275 (quakes, squares, quotes)~~
#:   ~~-ed adding no vowel     2 of 278 (quelled, viewed)~~
#:   two sounds, rhyme on the first   1 of 93 (enquire)
#:   ~~-ire                    1 of 8 (enquire); 0 of 7 only with the clause
#:                           "no vowel letter before the i"~~
#:   a later, lighter stress 8 of 547 (churchyard, farmyard, everyone,
#:                           interview, interviews, esquire, realized,
#:                           richelieu)
#:   plain words (`ending_letters` alone)  64 of 5490 (the u of queen and
#:                           square, the i of view, george, adieu, ...)
#: Each miss is a vowel letter said as W or Y, or a silent letter the count
#: of groups cannot see. ~~The 16 rows of the drawn cases (nicely, precisely,
#: placement, basement, lately, completely, statement, lonely, create,
#: queen, guide, year, yet, yield, agree, tongue)~~ DRAWN 2026-12-10 above.
#: DRAWN 2026-12-11: ~~the -s, -ed and -ire rows (walked, isles, smiles,
#: rhymes, times, desire, fire)~~, now the cases s-after-silent-e,
#: ed-no-vowel and ire above. Every miss listed for those three was a
#: vowel letter said as W or Y; read as that consonant (`glide_read`), no
#: word of their pools misses. STILL STUCK 2026-12-11, measured with the
#: same reading:
#:   two sounds, rhyme on the first   2 of 143 (a word whose o the reading
#:                           says as W, which the program reads as the o
#:                           spelling W and the vowel at once; a name in Mc,
#:                           whose vowel has no letter, so the groups pair off
#:                           wrong)
#:   a later, lighter stress  not re-measured: 6 of its 8 listed misses are
#:                           glides, the other 2 silent letters
#:   plain words             56 of 4,943 one-reading line-final words miss
#:                           without that reading, 47 of them glides; the
#:                           other 9 are a silent letter (an e that marks a
#:                           consonant, the silent e of a compound, a silent
#:                           i), a group that spells two sounds, or a wrong
#:                           dictionary entry
ENDINGS = (
    # --- one letter group spelling two vowel sounds, the rhyme on the first --
    ("replying", "ying", "`yi` is two sounds; was `eplying`"),
    ("dying", "ying", "control: its rhyme partner"),
    ("idea", "ea", "`ea` is two sounds; was `idea`"),
    # --- the rhyme sits on a later, weaker stress ----------------------------
    ("sunlight", "ight", "the judge anchors on the latest stress"),
    ("tight", "ight", "control: its rhyme partner"),
    ("playground", "ound", "the same, with `ground`"),
    ("ground", "ound", "control"),
    ("evermore", "ore", "the same, with `shore`"),
    ("recall", "all", "the same, with `all`"),
    # --- plain words that were right and must stay right ---------------------
    ("greatly", "eatly", "control: no silent e, already right"),
    ("relate", "ate", "control: already right"),
    ("green", "een", ""), ("side", "ide", ""), ("near", "ear", ""),
    ("hair", "air", ""), ("chair", "air", ""),
    ("light", "ight", ""), ("night", "ight", ""),
    ("away", "ay", ""), ("today", "ay", ""),
    ("silver", "ilver", "these two must stay apart"),
    ("deliver", "iver", ""),
    ("bone", "one", ""), ("sown", "own", ""),
    ("nation", "ation", ""), ("station", "ation", ""),
    ("singing", "inging", ""), ("ringing", "inging", ""),
    ("heart", "eart", ""), ("part", "art", ""),
    ("know", "ow", ""), ("go", "o", ""),
)

#: ~~PAIRS, 21 typed (word a, word b, same spelled ending?) rows~~ DELETED
#: 2026-12-10, a complete repeat: every answer was read off ENDINGS (a pair
#: is one ending exactly when its two rows' endings are equal), so it could
#: fail only where a row of ENDINGS failed. Its one use of its own, the
#: writer's flag in `test_writing_rhyme_bans`, is drawn there now.


#: How each letter is named aloud. This file's own copy: section 8 finds the
#: words said as their letters' names from these, without asking the module.
LETTER_NAMES = {
    "a": ("EY",), "b": ("B", "IY"), "c": ("S", "IY"), "d": ("D", "IY"),
    "e": ("IY",), "f": ("EH", "F"), "g": ("JH", "IY"), "h": ("EY", "CH"),
    "i": ("AY",), "j": ("JH", "EY"), "k": ("K", "EY"), "l": ("EH", "L"),
    "m": ("EH", "M"), "n": ("EH", "N"), "o": ("OW",), "p": ("P", "IY"),
    "q": ("K", "Y", "UW"), "r": ("AA", "R"), "s": ("EH", "S"),
    "t": ("T", "IY"), "u": ("Y", "UW"), "v": ("V", "IY"),
    "w": ("D", "AH", "B", "AH", "L", "Y", "UW"), "x": ("EH", "K", "S"),
    "y": ("W", "AY"), "z": ("Z", "IY"),
}

#: Why a row of the three tables below is allowed to stand. ~~three tables~~
#: Since 2026-12-11 only ALIKE's rows; INSIDE and GLIDE are also the stated
#: reasons section 7's premise is built from (`prefix_premise`).
BOTH = ("one word spells one vowel sound with these letters and the other "
        "spells two, so both are cut right")
THREE = ("three vowel letters, two sounds: the middle letter could go with "
         "either, and the earlier letter wins. The longer key is the "
         "doubtful one; left, because the same tie cuts `friend` at `iend`")
JOIN = ("a compound whose join falls inside two letters that spell one "
        "sound elsewhere (`heart`). The longer key is the wrong one; left, "
        "because the tables cannot see the join")
UNREAD = ("a word that does not line up, so its key is the old form's")
GLIDE = ("y before a vowel letter is read as a glide and the next letter "
         "takes the vowel: the cost of cutting `payee` at `ee`")
INSIDE = ("the join falls inside letters that spell one sound together, so "
          "the rule's premise does not hold and the cut at their first "
          "letter stands")

#: Section 6. (sounds from the stressed vowel on, shorter key, longer key)
#: -> (how many words keyed the shorter way end in the longer key's letters,
#: why). Declared 2026-11-27 from the run itself; before the tables were
#: improved the same search found 111 such rows covering 416 words. One row
#: was added the same day with section 10's pairs (`ette` / `oette`): `goette`
#: spells one vowel with its `oe` and `joette` two, so each is cut right.
#: ~~The rows with the reason NAMED came with the owner's decision of that day
#: on words said as their letters' names~~ REMOVED 2026-11-27 with his second
#: answer (section 8): four rows, `o`/`eo` 12 words, `o`/`io` 54, `ou`/`iou`
#: 1 and `u`/`yu` 5. A word said as its letters' names now has a key no other
#: word's letters end in, so it is in no row. The rows that came with his
#: decision on the silent u are in ALIKE_U below.
ALIKE = {
    ("EH L OW", "ello", "iello"): (23, THREE),
    ("EY SH AH N Z", "ations", "uations"): (8, UNREAD),
    ("EH F S K IY", "ewski", "iewski"): (6, BOTH),
    ("EH N", "en", "ien"): (5, BOTH),
    ("EH T AH", "etta", "ietta"): (4, THREE),
    ("AE N", "an", "ahan"): (4, BOTH),
    ("EH R OW", "ero", "iero"): (3, BOTH),
    ("EH L AH", "ella", "iella"): (2, THREE),
    ("UW", "u", "eu"): (1, GLIDE),
    ("IY CH IY", "ichi", "iichi"): (2, THREE),
    ("AA R M", "arm", "earm"): (2, JOIN),
    ("IH T S K IY", "ycki", "rzycki"): (2, UNREAD + "; the longer-keyed "
                                        "word lines up badly (`rz`)"),
    ("UW S", "use", "euse"): (1, BOTH),
    ("IY", "i", "ii"): (1, BOTH),
    ("EH L AH", "ela", "aela"): (1, BOTH),
    ("AE M Z", "ams", "ahams"): (1, BOTH),
    ("EY T ER", "ator", "eator"): (1, BOTH),
    ("EY T ER", "ater", "eater"): (1, BOTH),
    ("EH R AH", "ira", "eira"): (1, BOTH),
    ("AY", "i", "ei"): (1, BOTH),
    ("EH T IY", "etti", "ietti"): (1, THREE),
    ("AA R M Z", "arms", "earms"): (1, JOIN),
    ("UH R IY", "uri", "ouri"): (1, BOTH),
    ("EH T", "ette", "oette"): (1, BOTH),
    ("OW M Z", "es", "omes"): (1, UNREAD + " (the shorter-keyed word, which "
                                  "starts with two letters named aloud)"),
}

#: Section 6, the rows the owner's decision on the silent u brings (section
#: 11): (sounds, shorter key, the same with a u before it) -> how many words
#: keyed the shorter way end in the longer key's letters. One reason for all,
#: and the section checks it holds in every word of every row: the u is
#: silent after a consonant letter in the longer-keyed words, where it
#: belongs to the ending, and in the shorter-keyed words it is said (`quest`
#: against `guest`) or follows a vowel letter (`inoue`). Declared 2026-11-27
#: from the run itself.
ALIKE_U = {
    ("AA R D", "ard", "uard"): 2,
    ("AE NG", "ang", "uang"): 2,
    ("AO NG", "ong", "uong"): 4,
    ("AO R IY", "ori", "uori"): 1,
    ("AY D", "ide", "uide"): 1,
    ("AY ER", "ier", "uier"): 1,
    ("AY R", "ire", "uire"): 8,
    ("EH L", "el", "uel"): 2,
    ("EH L OW", "ello", "uello"): 2,
    ("EH R AH", "eira", "ueira"): 1,
    ("EH R AH", "era", "uera"): 3,
    ("EH R AH", "erra", "uerra"): 1,
    ("EH R IY", "erry", "uerry"): 2,
    ("EH R OW", "ero", "uero"): 1,
    ("EH S T", "est", "uest"): 10,
    ("EH S T IH D", "ested", "uested"): 1,
    ("EH S T S", "ests", "uests"): 4,
    ("EH T", "et", "uet"): 3,
    ("EH T", "ette", "uette"): 4,
    ("EH T AH", "etta", "uetta"): 1,
    ("EH Z", "ez", "uez"): 6,
    ("ER K", "irk", "uirk"): 2,
    ("ER T", "irt", "uirt"): 1,
    ("EY", "ay", "uay"): 3,
    ("EY", "e", "ue"): 3,
    ("EY T AH", "eta", "ueta"): 1,
    ("IH L", "ill", "uill"): 1,
    ("IH L AH N", "illen", "uillen"): 2,
    ("IH L OW", "illo", "uillo"): 1,
    ("IH L T", "ilt", "uilt"): 1,
    ("IH L T IY", "ilty", "uilty"): 1,
    ("IH N", "in", "uin"): 2,
    ("IH N", "inn", "uinn"): 3,
    ("IY", "i", "ui"): 2,
    ("IY", "is", "uis"): 1,
    ("IY D IY", "idi", "uidi"): 1,
    ("IY L AH", "ila", "uila"): 4,
    ("IY N", "in", "uin"): 10,
    ("IY N OW", "ino", "uino"): 1,
    ("IY T", "ite", "uite"): 1,
    ("IY T AH", "ita", "uita"): 3,
    ("IY T OW", "ito", "uito"): 1,
}

#: Section 7. ~~PREFIX, five typed (shorter word, longer word) rows whose
#: stressed vowel starts at another letter in the longer (diocese, pirouette,
#: vaugh, dury twice), each with its reason~~ DERIVED 2026-12-11: the rule
#: is asked where its premise holds, and the premise is those five reasons
#: put as rules (`prefix_premise`). Measured 2026-12-11: inside it none of
#: 108,794 rows breaks at a stressed vowel; the 14,702 outside it hold the
#: five, one per clause, and each clause holds thousands of rows the module
#: cuts right. (the clause a row fails first) -> how many rows outside the
#: premise break at a stressed vowel. A count, not names: one row fixed and
#: another broken under the same clause would pass, and is said to.
PREFIX_OUTSIDE = {"inside-run": 2, "no-sound": 1, "more-sounds": 1,
                  "silent-vowel-letter": 1}


def prefix_premise(longer, cut, phones, short_phones):
    """-> None where section 7's start rule has its premise, the added
    letters spelling the added sounds; else the first clause that fails:
      inside-run: the cut falls between two vowel letters (GLIDE, INSIDE);
      no-sound: the letters added add no sound (the dictionary gives the
        plural the singular's sounds);
      more-sounds: they add more sounds than letters (the singular's reading
        drops a sound its letters spell in the longer word);
      silent-vowel-letter: they add a vowel letter and no vowel sound (a
        silent vowel letter outside a group).
    Read off the spelling and the two readings, never the line-up."""
    added, sounds = longer[cut:], phones[len(short_phones):]
    if longer[cut - 1] in "aeiouy" and longer[cut] in "aeiouy":
        return "inside-run"
    if not sounds:
        return "no-sound"
    if len(sounds) > len(added):
        return "more-sounds"
    if (any(c in "aeiouy" for c in added)
            and not any(LS.is_vowel_sound(p) for p in sounds)):
        return "silent-vowel-letter"
    return None


#: Section 7. ~~JOINED, fourteen typed (first word, second word) rows (barbe
#: and au, fore and arm, dai and ichi, ...), each INSIDE, JOIN or THREE~~
#: DERIVED 2026-12-11: each of the three reasons is a join that falls
#: between two vowel letters, where the rule's premise does not hold
#: (INSIDE). Measured 2026-12-11: none of the 25,709 joins outside a run of
#: vowel letters breaks, at any vowel; the 736 inside one hold all fourteen
#: and every break at an unstressed vowel. How many of those break at a
#: stressed vowel; a count, not names, and said to be.
JOINED_INSIDE = 14


#: Section 9. ~~MC_UNREAD, one typed name (mclaughlin) that does not line up,
#: with its reason~~ DERIVED 2026-12-11 from the first half of that reason:
#: the names in Mc that do not line up are those the raw dictionary reads
#: with the c of Mc as a g sound and no g after it (`mc_c_said_g`). Measured
#: 2026-12-11: one name of 969, the one declared.
def mc_c_said_g(word):
    """A name in Mc whose first raw reading is M, a vowel and then G, with
    no g after the Mc to spell it."""
    rs = _dictionary().get(word)
    return bool(word.startswith("mc") and word[2:3] != "g" and rs
                and len(rs[0]) > 2 and rs[0][0] == "M"
                and LS.is_vowel_sound(rs[0][1]) and rs[0][2] == "G")

#: Section 10. Two vowel letters -> the vowel sounds the two spell together
#: although the first letter, read alone, does not. ~~This file's own copy:
#: the dictionary-wide rule below is asked of these, not of the module's
#: table~~ READ FROM PROGRAM 2026-12-11: the program's own PAIR_SOUNDS and
#: FINAL_PAIR_SOUNDS. The copy had drifted: it lacked `io` and took `ie`
#: anywhere, so the `io` words were outside the rule.
ONE_VOWEL = {pair: tuple(sorted(sounds)) for table in (
    LS.PAIR_SOUNDS, LS.FINAL_PAIR_SOUNDS) for pair, sounds in table.items()}


def pair_premise(word, at):
    """Whether the program's tables read the two letters at `at` as a pair:
    they start their run of vowel letters (a u after g or q, and a y that
    begins the word, count as consonants), and a pair of FINAL_PAIR_SOUNDS
    is the word's last two letters. `letter_sound._pair_at`'s statement,
    from its docstring and the two tables' comments."""
    if at and word[at - 1] in "aeiouy" and not (
            (word[at - 1] == "u" and at >= 2 and word[at - 2] in "gq")
            or (word[at - 1] == "y" and at == 1)):
        return False
    return word[at:at + 2] in LS.PAIR_SOUNDS or at + 2 == len(word)


#: Section 10. The dictionary-wide pair rule's counts, measured 2026-12-11
#: with the program's tables: the pairs that hold one of their sounds, and
#: how many of them are outside `pair_premise`.
PAIRS_COVERED, PAIRS_OUTSIDE = 120, 16

#: Section 10. ~~PAIR_ENDINGS, 39 typed (word, the ending it must give, why)
#: rows in four blocks~~, taken apart 2026-12-11:
#:   REMOVED 2026-12-11: ~~the fourteen repaired words (quay ... sioux) and
#:   the edges of "the pair starts its run" (yaeger ... sieja)~~, repeated
#:   test_letter_sound.py:test_two_letters_one_vowel (its dictionary-wide
#:   pair rule: each word's pair is one of the 120 it asks, `sioux` among
#:   them now that the pairs are the program's, and starts at the letter the
#:   rule says, at the second where `pair_premise` fails) with
#:   test_letter_sound.py:test_silent_u (every ending starts at its vowel's
#:   first letter, or at the silent u before it); the vowel before a pair
#:   inside a longer run is held by test_letter_sound.py:
#:   test_inside_a_longer_word (its start rule, the shorter word being a
#:   dictionary word) or by the 120 count, which loses a row whose vowel
#:   moves into the pair.
#:   FIXED 2026-12-11: ~~the controls of the same two letters not one vowel
#:   (archaeology ... roseanne) and of pairs whose first letter already took
#:   the sound (height ... great)~~, now `run_rule` over every run of vowel
#:   letters in the dictionary (section 10); `archaeology` stays with the 120
#:   count and the compounds also with section 7's join rule.
#:   ~~KEPT_WRONG, ten typed words cut one letter late on purpose (yeoman,
#:   seoul, yeah, macleod, mcleod, kardashian, kardashians, lieu, adieu,
#:   richelieu), each with the ending it gave and the one it should give~~
#:   FIXED 2026-12-11, now the `later` runs of `run_rule`: the program leaves
#:   `eo`, `ea`, `ia` and `ie` out of its pair tables (the PAIR_SOUNDS
#:   comment names these words), so where the first letter of such a run
#:   cannot spell the sound the vowel starts at a later letter, a letter late
#:   where the run spells one vowel and right where the first letter is
#:   silent. Nine of the ten are in it; the tenth is a plural the reader
#:   makes, whose singular is. The judged "should give" endings are not
#:   kept. A repair still fails here: a pair added to the program's tables
#:   takes its runs out of the rule and the pinned count moves.
#:   ~~SECOND_LETTER, sixteen typed (word, pair) rows whose vowel starts at
#:   the pair's second letter, each RUN, Y_SOUND or the i marking the s~~
#:   DERIVED 2026-12-11: those three reasons are the pairs outside
#:   `pair_premise` (a pair inside a longer run; an `ie` that does not end
#:   the word), and the rule now says such a pair's vowel starts at its
#:   second letter. Measured 2026-12-11: exactly the sixteen.

#: Section 10. How `run_rule` places the vowel of a run -> how many runs of
#: the dictionary it places so. Measured 2026-12-11.
RUN_COUNTS = {"first": 20878, "none": 375, "later": 515}

#: Sounds right before a vowel that show a letter marking the consonant.
MARKED = ("SH", "ZH", "JH", "CH")


def run_rule(word, phones, starts):
    """-> [(how, run start, run end, where the line-up starts its vowel,
    where the rule says it starts)] for each run of two or more vowel letters
    in `word` that the program's pair tables do not hold and that holds one
    vowel start of the line-up `starts` (section 10's own way of finding the
    vowel a run spells). Where the rule says it starts comes from the
    program's declared tables, never from the line-up:
      first: the run's first letter spells the sound as the first of a
        group (FIRST_OF_GROUP_SOUNDS): there;
      later: else the first later letter of the run that spells it
        (FIRST_OF_GROUP_SOUNDS before a vowel letter, VOWEL_LETTER_SOUNDS
        at the run's end): there;
      none: no letter of the run spells it: the first, as a tie goes to the
        earlier letter (the program's docstring).
    Left out, each by a rule the program states: a run that starts with a
    pair of its tables (`pair_premise`, the pair rule's); a u after g or q,
    and a y that begins the word, which are consonants (`_pair_at`); a vowel
    after a W or Y that a vowel letter may spell (VOWEL_LETTER_GLIDES) and
    no w or y before the run spells; and, where the first letter could
    spell the sound, an e or i after c, g, s, t or x with one of MARKED
    right before the vowel: the letter marks the consonant (the PAIR_SOUNDS
    and FINAL_PAIR_SOUNDS comments)."""
    vowels = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)]
    out = []
    for m in re.finditer(r"[aeiouy]{2,}", word):
        a, b = m.start(), m.end()
        if a == 0 and word[0] == "y":
            a = 1
        if (b - a < 2 or word[a:a + 2] in LS.PAIR_SOUNDS
                or (a + 2 == len(word) and word[a:a + 2]
                    in LS.FINAL_PAIR_SOUNDS)
                or (a and word[a] == "u" and word[a - 1] in "gq")):
            continue
        here = [n for n, s in enumerate(starts) if a <= s < b]
        if len(here) != 1:
            continue
        at = vowels[here[0]]
        sound, before = phones[at].rstrip("012"), phones[at - 1] if at else ""
        if before in ("W", "Y") and word[a - 1:a] != before.lower():
            continue
        if sound in LS.FIRST_OF_GROUP_SOUNDS[word[a]]:
            if word[a] in "ei" and a and word[a - 1] in "cgstx" and (
                    before in MARKED):
                continue
            out.append(("first", a, b, starts[here[0]], a))
            continue
        later = [j for j in range(a + 1, b) if sound in (
            LS.FIRST_OF_GROUP_SOUNDS if j + 1 < len(word)
            and word[j + 1] in "aeiouy" else LS.VOWEL_LETTER_SOUNDS)[word[j]]]
        out.append(("later", a, b, starts[here[0]], later[0]) if later
                   else ("none", a, b, starts[here[0]], a))
    return out


#: Section 11. ~~SILENT_U, fourteen typed (word, ending) rows (buy ... quay),
#: each asked of the module and the ban~~ DELETED 2026-12-10, a repeat:
#: section 1 asks the module, and section 5 the ban, the ending of drawn
#: words of its silent-u case, and this section's rule is asked of every
#: dictionary word below. ~~SILENT_U_PAIRS, eleven typed pairs~~ DRAWN
#: 2026-12-10 (`case_pair`, in the section).
#: (word, the ending it must give, why the rule leaves it alone)
#: ~~The SAID rows (queen, quilt, quit, quest) and the NOT_BEFORE rows
#: (league, tongue, plaque)~~ DELETED 2026-12-10, repeats: section 1 draws
#: words of its u-after-q and final-ue cases. ~~STUCK 2026-12-10, still
#: typed: the AFTER_VOWEL rows, names whose u follows a vowel letter, for
#: which no plain rule says where the vowel starts (louise, louie, louisa,
#: louella, kauai, inoue)~~ REMOVED 2026-12-11: repeated
#: test_letter_sound.py:test_silent_u, whose rule asks every dictionary word
#: that its ending start at its vowel's first letter and moves it onto a u
#: only after a consonant letter, so a u after a vowel letter is left alone
#: there in every word. The rows' other content, where the vowel of such a
#: run starts, had no rule behind it.
#: The letter before the silent u -> how many dictionary words the rule
#: moves the ending of. Declared from the run, 2026-11-27.
SILENT_U_AFTER = {"b": 44, "c": 1, "d": 2, "g": 159, "h": 10, "j": 2, "k": 2,
                  "l": 2, "n": 1, "q": 58, "r": 6, "s": 1, "t": 2, "w": 1}


@functools.lru_cache(maxsize=1)
def drawn_cases():
    """-> ((tag, what, word, the ending it must give), ...) for every case of
    CASES, two drawn words each. A case whose pool is too narrow to draw
    from fails by name and gives no row."""
    out = []
    for tag, what, rule, _floor in CASES:
        try:
            words = case_words(tag)
        except CL.PoolTooSmall as e:
            check(f"PREMISE: the case {tag} draws two words", False, str(e))
            continue
        out.extend((tag, what, word, rule(word)) for word in words)
    return tuple(out)


def test_declared_endings(lex):
    print(f"\n1. the declared endings (drawn at seed {CL.seed()})")
    # The drawn word is in the detail, never in the check's name.
    for tag, what, word, want in drawn_cases():
        got = ending(lex, word)
        check(f"{tag}: {what}", got == want,
              f"{word} -> {want!r}" + ("" if got == want else f", got {got!r}"))
    for word, want, why in ENDINGS:
        got = ending(lex, word)
        check(f"{word} -> {want}" + (f"  ({why})" if why else ""),
              got == want, f"got {got!r}" if got != want else "")
    # ~~for a, b, same in PAIRS: one ending exactly when ending(a) ==
    # ending(b)~~ DELETED 2026-12-10 with PAIRS, a repeat of the rows above.


def syllabic_end(word, phones):
    """-> the letter a word's last vowel sound must start at when that vowel
    is a weak vowel the word's final l or m spells with itself (the
    program's TWO_SOUNDS: "a syllabic consonant is a weak vowel followed by
    the consonant itself"), else None: the word ends in a consonant letter
    and `le` or `m`, its reading ends in AH0 and that L or M, and its groups
    of vowel letters (a final silent e dropped) are one fewer than its vowel
    sounds, an Mc counting as one, since its vowel has no letter of its own
    (section 9)."""
    if sum(LS.is_vowel_sound(p) for p in phones) != (
            len(_groups(_body(word))) + word.startswith("mc") + 1):
        return None
    if re.search(r"[^aeiouy]le$", word) and list(phones[-2:]) == ["AH0", "L"]:
        return len(word) - 2
    if re.search(r"[^aeiouy]m$", word) and list(phones[-2:]) == ["AH0", "M"]:
        return len(word) - 1
    return None


def o_said_w(word, phones):
    """Whether a word starts with an o alone in its group and its reading
    with W and a vowel: the o spells both (the program's TWO_SOUNDS), so its
    first vowel starts at the o."""
    return (len(word) > 1 and word[0] == "o" and word[1] not in "aeiouy"
            and len(phones) > 1 and phones[0] == "W"
            and LS.is_vowel_sound(phones[1]))


#: Section 2. How many dictionary words (one raw reading each) each rule
#: covers, and how many of the l and m words hold a y between two consonant
#: letters. Measured 2026-12-11.
SYLLABIC_L, SYLLABIC_M, O_SAID_W, SYLLABIC_Y = 1273, 212, 8, 33


def test_earliest_letter():
    print("\n2. a vowel sound starts at the first letter of its group")
    # ~~queen (K W IY1 N) [2] and you (Y UW1) [1]~~ DELETED 2026-12-10,
    # repeats: a word of one vowel sound has that vowel start where its
    # ending starts, which section 1 asks of drawn words of the same cases
    # (u-after-q, first-y). ~~create (K R IY0 EY1 T) [2, 3]~~ DRAWN below.
    # STUCK 2026-12-10, still typed: `great` and `box` are plain words,
    # whose case stays typed in section 1 (see ENDINGS); `beauty` (eau as Y
    # UW)~~, `people` (eo as one sound, an l with a vowel), `rhythm` (y as
    # the vowel, an m with a vowel) and `one` (o as W AH) have~~ has no
    # plain rule (measured 2026-12-11: of the 9 words whose reading says an
    # eau as Y UW, 2 names give another start). DERIVED 2026-12-11: ~~the
    # people, rhythm and one rows~~, now the l, m and o rules below, over
    # every dictionary word; the one sound of `eo` in `people` is section
    # 10's `run_rule`.
    rows = (
        ("great", ["G", "R", "EY1", "T"], [2]),
        ("beauty", ["B", "Y", "UW1", "T", "IY0"], [1, 5]),
        ("box", ["B", "AA1", "K", "S"], [1]),
    )
    for word, phones, want in rows:
        got = LS.vowel_starts(word, phones)
        check(f"{word}: vowel sounds start at letters {want}", got == want,
              f"got {got}" if got != want else "")
    # Of the l and m words, those with a y between two consonant letters
    # (`rhythm`) also have that y start a vowel: the y is the vowel there
    # (the program's VOWEL_LETTER_SOUNDS).
    found = {"l": [], "m": [], "o": [], "y": []}
    off = []
    for word in sorted(_dictionary()):
        phones = one_reading(word)
        if phones is None:
            continue
        last = syllabic_end(word, phones)
        if last is not None:
            found["l" if word[last] == "l" else "m"].append(word)
            ys = [at for at in range(1, len(word) - 1) if word[at] == "y"
                  and word[at - 1] not in "aeiouy"
                  and word[at + 1] not in "aeiouy"]
            found["y"] += [word] if ys else []
            got = LS.vowel_starts(word, list(phones))
            if got is None or got[-1] != last or any(
                    at not in got for at in ys):
                off.append((word, " ".join(phones), got, [*ys, last]))
        if o_said_w(word, phones):
            found["o"].append(word)
            got = LS.vowel_starts(word, list(phones))
            if got is None or got[0] != 0:
                off.append((word, " ".join(phones), got, 0))
    check(f"a weak vowel a final l or m spells with itself starts at that "
          f"letter, a y between consonant letters there starts a vowel, and "
          f"an o said as W and a vowel starts its vowel at the o "
          f"({len(found['l'])} words in l, {len(found['m'])} in m, "
          f"{len(found['y'])} of them with such a y, {len(found['o'])} in o)",
          (len(found["l"]), len(found["m"]), len(found["o"]), len(found["y"]))
          == (SYLLABIC_L, SYLLABIC_M, O_SAID_W, SYLLABIC_Y) and not off,
          str(off[:5]))
    # A group of two vowel letters that spells two sounds starts one at
    # each letter: the second where section 1's case ending starts, the
    # first one letter before it. On section 1's drawn words of that case.
    for tag, _what, word, want in drawn_cases():
        if tag != "one-group-two-sounds":
            continue
        phones = list(one_reading(word))
        at = len(word) - len(want)
        got = LS.vowel_starts(word, phones)
        check("a group of two vowel letters spelling two sounds starts one "
              "at each of its letters", got is not None
              and got[-2:] == [at - 1, at],
              f"{word} ({' '.join(phones)}): {got}, the last two must be "
              f"{[at - 1, at]}")
    # REPINNED 2026-11-27 (review of this change): ~~"the same word and
    # sounds always give the same answer", `align(w, p) == align(w, p)`~~.
    # The module keeps nothing between calls, so that compared an answer
    # with itself. Section 4 now reads the line-up itself, on dictionary
    # words drawn by seed.


def test_refusals():
    print("\n3. a word that does not line up says so")
    # ~~"a spelled-out initialism returns None, not a guess", `tv` with T IY1
    # V IY1~~ DELETED 2026-12-10, a repeat: section 8's "the module gives none
    # of them an ending" asks it of all 214 such words, `tv` among them, on
    # the same reading.
    # ~~STUCK 2026-12-10, still typed: draw a non-word (`CL.nonword`) and a
    # drawn word's reading was asked, and does not hold as a rule. Of 3,000
    # such pairs, 5 lined up: the module gives a consonant letter a stressed
    # vowel and itself (`kl` with K OW1 L puts OW1 on the l; `zm` with S AE1
    # M, `smbnh` with M UW1 N), within its cost ceiling. Whether letters
    # "cannot spell" the sounds is the ceiling's answer for those letters,
    # as for `caf\u00f8` below, and no narrowing is added to agree.~~
    # GENERATED 2026-12-11: ~~`tk` with M AA1 M~~, now letters built by rule
    # against a drawn word's reading, below.
    # THE CONTRACTS, ON DRAWN WORDS (2026-12-10): ~~caf\u00e9, caf\u00f8,
    # light and Don't, with typed sounds~~. Each word is a line-final word a
    # drawn case covers, so the ending it must give is the case's (section
    # 1), not the module's; the drawn word is in the detail.
    try:
        word = CL.draw_words(1, "letter_sound/refusals",
                             where=lambda w: case_ending(w) is not None)[0][
                                 "word"]
        one = CL.draw_words(1, "letter_sound/refusals/one-vowel", where=lambda w: (
            case_ending(w) is not None and sum(
                LS.is_vowel_sound(p) for p in one_reading(w)) == 1))[0]["word"]
    except CL.PoolTooSmall as e:
        check("PREMISE: section 3 draws its words", False, str(e))
        return
    phones, want = list(one_reading(word)), case_ending(word)
    k = latest_stress_from_end(phones)
    shown = f"{word} ({' '.join(phones)}) -> {want!r}"
    # Letters that cannot spell the sounds, by the program's own tables: no
    # letter is a vowel letter or one TWO_SOUNDS gives a vowel, and none
    # spells any sound of the reading (CONSONANT_SOUNDS). As many letters as
    # sounds, so each letter carries at least one MISMATCH or NO_LETTER, far
    # over MAX_COST_PER_LETTER. The kinds the drawn non-words that did line
    # up had (a letter with a vowel of its own, a letter for the reading's
    # consonant) are the ones this leaves out.
    bare = {p.rstrip("012") for p in phones}
    usable = sorted(ch for ch, can in LS.CONSONANT_SOUNDS.items()
                    if ch not in LS.TWO_SOUNDS and not can & bare)
    if usable:
        pick = random.Random(f"{CL.seed()}/letter_sound/cannot-spell")
        built = "".join(pick.choice(usable) for _ in phones)
        check("letters that cannot spell the sounds return None, not a guess",
              LS.spelled_from(built, phones, k) is None,
              f"{built} against the sounds of {shown}: "
              f"{LS.spelled_from(built, phones, k)!r}")
    else:
        check("PREMISE: some letter spells none of a drawn word's sounds",
              False, shown)
    # REPINNED 2026-11-30 (marked letters read as their plain letters, as
    # the reader's fold reads them): ~~"a letter outside a to z is no error:
    # the word does not line up", `vowel_starts("caf\u00e9", ...) is None`~~.
    # That pinned the refusal the fold removes; a letter NFD gives no mark
    # to remove (a stroke) still does not line up.
    at = len(word) - len(want)
    marked = unicodedata.normalize(
        "NFC", word[:at] + word[at] + "\u0301" + word[at + 1:])
    check("a marked letter is its plain letter: a drawn word with a mark on "
          "the letter its ending starts at lines up as without it",
          marked != word
          and LS.vowel_starts(marked, phones) == LS.vowel_starts(word, phones)
          and LS.spelled_from(marked, phones, k) == want,
          f"{marked} against {shown}: {LS.vowel_starts(marked, phones)}, "
          f"{LS.spelled_from(marked, phones, k)!r}")
    # ~~"...: the word does not line up", `caf\u00f8` is None~~ DROPPED
    # 2026-12-10: whether such a word lines up is the cost ceiling's answer,
    # not a rule (reviewer A's measure, 2026-12-10: 8 of the 12 corpus words
    # with \u00e6 or \u0153 that have a plain twin do line up). The half that
    # is a rule stays, drawn.
    whole = word[:at] + "\u00f8" + word[at + 1:]
    try:
        LS.vowel_starts(whole, phones)
        LS.spelled_from(whole, phones, k)
        raised = None
    except Exception as e:  # noqa: BLE001 -- any error is the failure
        raised = repr(e)
    check("a letter NFD leaves whole is no error", raised is None,
          f"{whole}: {raised}" if raised else whole)
    check("no letters returns None", LS.vowel_starts("'", phones) is None,
          f"' with the sounds of {shown}")
    check("no sounds returns None", LS.vowel_starts(word, []) is None, word)
    one_phones = list(one_reading(one))
    check("a count past the first vowel sound gives the whole word from "
          "that vowel, never an error",
          LS.spelled_from(one, one_phones, 5) == case_ending(one),
          f"{one} ({' '.join(one_phones)}) at 5 -> "
          f"{LS.spelled_from(one, one_phones, 5)!r}, must give "
          f"{case_ending(one)!r}")
    spoken = word[0].upper() + word[1:-1] + "'" + word[-1] + "!"
    check("marks around the word are ignored, as the ban ignores them",
          LS.spelled_from(word + ",", phones, k) == want
          and LS.letters_of(spoken) == word,
          f"{word}, -> {LS.spelled_from(word + ',', phones, k)!r}; "
          f"{spoken} -> {LS.letters_of(spoken)!r}")


def walk(lex):
    """Every dictionary word once, its first reading lined up.

    -> {word: (sounds, sounds without stress marks, the letter each vowel
               starts at or None, whether each vowel is stressed)}
    """
    out = {}
    for word, prons in lex.entries.items():
        if not word.isalpha():
            continue
        phones = list(prons[0])
        out[word] = (phones, tuple(p.rstrip("012") for p in phones),
                     LS.vowel_starts(word, phones),
                     [p[-1] != "0" for p in phones if LS.is_vowel_sound(p)])
    return out


def cut_all(walked):
    """-> {word: the module's ending for the word's first reading, or None}.

    `walk` holds where each vowel STARTS. The ending is not always the
    letters from there: a silent u before the vowel belongs to it (section
    11), and a word said as its letters' names has none (section 8)."""
    out = {}
    for word, (phones, _bare, _starts, _stress) in walked.items():
        out[word] = (LS.spelled_from(word, phones,
                                     latest_stress_from_end(phones))
                     if any(LS.is_vowel_sound(p) for p in phones) else None)
    return out


def test_whole_dictionary(lex, walked):
    print("\n4. the whole dictionary")
    total = bad = wrong = 0
    sample = []
    for word, (phones, _bare, starts, _stress) in walked.items():
        total += 1
        if starts is None:
            bad += 1
            continue
        vowels = [p for p in phones if LS.is_vowel_sound(p)]
        if (len(starts) != len(vowels) or starts != sorted(starts)
                or any(not 0 <= s < len(word) for s in starts)):
            wrong += 1
            if len(sample) < 5:
                sample.append((word, phones, starts))
    # REPINNED 2026-11-27 (the tables were improved): ~~"at most 1% of the
    # dictionary's words do not line up", `share <= 0.01`~~ (it was 835 of
    # 117,493). A count, so a change that loses twenty words is seen. Most
    # of the 354 are words said as their letters' names, which no table here
    # reads: the owner's decision is that they keep the old form (section 8).
    check(f"at most 354 of the dictionary's words do not line up "
          f"({bad} of {total}, {bad / max(total, 1):.3%})",
          total > 50000 and bad <= 354)
    check("every answer has one start per vowel sound, in order, inside "
          "the word", wrong == 0, str(sample) if wrong else "")
    # The line-up behind those answers, on 5,000 words drawn by seed: one
    # entry for each letter in order, each letter spelling 0, 1 or 2 sounds,
    # and the sounds taken in order with none spelled twice.
    import random
    words = sorted(w for w in lex.entries if w.isalpha())
    drawn = random.Random(20261127).sample(words, 5000)
    lined = 0
    broken = []
    for word in drawn:
        phones = list(lex.entries[word][0])
        rows = LS.align(word, phones)
        if rows is None:
            continue
        lined += 1
        ends = [first + count for _, first, count in rows]
        if ([i for i, _, _ in rows] != list(range(len(word)))
                or any(count not in (0, 1, 2) for _, _, count in rows)
                or any(first < 0 for _, first, _ in rows)
                or any(end > nxt for end, (_, nxt, _) in zip(ends, rows[1:]))
                or ends[-1] > len(phones)):
            broken.append((word, phones, rows))
    check(f"a drawn word's line-up has one entry a letter, in order, of 0, "
          f"1 or 2 sounds, and takes the sounds in order ({lined} of 5000 "
          f"drawn words line up)",
          lined > 4500 and not broken, str(broken[:3]) if broken else "")


def test_the_ban_reads_these_endings(reviser):
    print("\n5. the same-spelled-ending ban reads these endings")
    # `latest_stress_from_end` above is this file's own copy of the anchor
    # rule. The ban's key is `Reviser._spelled_rime`; if the two ever parted,
    # sections 1 to 4 would go on passing about a function nothing calls.
    # REPINNED 2026-12-10: ~~the ban's key against `ending`, for the words of
    # ENDINGS and PAIRS~~; the ban's key against the ending each word must
    # give, for section 1's drawn words and its rows still typed.
    words = [(word, want) for _tag, _what, word, want in drawn_cases()]
    words += [(word, want) for word, want, _why in ENDINGS]
    apart = [(w, reviser._spelled_rime(w), want) for w, want in words
             if reviser._spelled_rime(w) != want]
    check(f"`Reviser._spelled_rime` gives the declared ending for all "
          f"{len(words)} words of section 1, drawn and typed", not apart,
          str(apart[:5]))
    # ~~"...and the same one-ending / two-endings answer for every pair" of
    # PAIRS~~ DELETED 2026-12-10 with PAIRS: equal keys for each word make
    # it.


def same_set(name, found, declared, show=12):
    """`found` and `declared` hold the same rows; print the ones that differ."""
    new = sorted(set(found) - set(declared))
    gone = sorted(set(declared) - set(found))
    detail = ""
    if new:
        detail += (f"{len(new)} not declared: "
                   + "; ".join(f"{k} {found[k]}" for k in new[:show])
                   + (" ..." if len(new) > show else ""))
    if gone:
        detail += (" | " if detail else "") + (
            f"{len(gone)} declared and no longer found: "
            + "; ".join(str(k) for k in gone[:show]))
    check(name, not new and not gone, detail)


def test_alike(walked, cuts, reviser):
    print("\n6. words that end alike and sound alike are cut alike")
    # THE RULE. Two words with the same sounds from the stressed vowel on,
    # ending in the same letters, are cut at the same letter. It is broken
    # honestly only when the letters spell one sound in one word and two in
    # the other, or hold a u that is silent in one and said in the other;
    # every such row is declared in ALIKE with its reason.
    groups = {}
    keyed = 0
    for word, (phones, bare, starts, _stress) in walked.items():
        vowels = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)]
        if not vowels:
            continue
        k = latest_stress_from_end(phones)
        # a word the module gives no ending has the ban's own fallback key
        key = (reviser._spelled_rime(word) if cuts[word] is None
               else cuts[word])
        groups.setdefault(bare[vowels[-k]:], {}).setdefault(
            key, []).append(word)
        keyed += 1
    found = {}
    members = {}
    for sound, keys in groups.items():
        for short in keys:
            for long_ in keys:
                if len(long_) > len(short) and long_.endswith(short):
                    hits = sorted(w for w in keys[short]
                                  if w.endswith(long_))
                    if hits:
                        row = (" ".join(sound), short, long_)
                        found[row] = (len(hits), hits[:3], keys[long_][:1])
                        members[row] = (hits, keys[long_])
    check(f"the search covers the dictionary ({keyed} words in "
          f"{len(groups)} groups of one sound)",
          keyed > 100000 and len(groups) > 20000)
    declared = dict(ALIKE)
    declared.update({row: (n, "a silent u") for row, n in ALIKE_U.items()})
    same_set(f"the rows that break the rule are the {len(ALIKE)} declared "
             f"ones and the {len(ALIKE_U)} of the silent u (found "
             f"{len(found)}, covering {sum(v[0] for v in found.values())} "
             f"words)", found, declared)
    off = sorted((k, found[k][0], declared[k][0]) for k in found
                 if k in declared and found[k][0] != declared[k][0])
    check("...each with the declared number of words", not off, str(off))
    # ALIKE_U's one reason, asked of every word of every row it declares.
    not_so = []
    for row in ALIKE_U:
        _sound, _short, long_ = row
        hits, longer = members.get(row, ((), ()))
        for word in hits:
            at = len(word) - len(long_)
            phones = walked[word][0]
            rows = LS.align(word, phones)
            said = (word[at] == "u" and rows is not None
                    and (rows[at][2] > 0
                         or (at and word[at - 1] in "aeiouy")))
            if not said:
                not_so.append((row, word, "its u is not said"))
        for word in longer:
            phones, _bare, starts, _stress = walked[word]
            at = len(word) - len(long_)
            silent = (cuts[word] == long_ and starts is not None
                      and word[at] == "u" and at
                      and word[at - 1] not in "aeiouy"
                      and LS.align(word, phones)[at][2] == 0)
            if not silent:
                not_so.append((row, word, "its u is not a silent one"))
    check(f"in the {len(ALIKE_U)} rows of the silent u, the u is silent "
          f"after a consonant letter in every longer-keyed word, and said "
          f"or after a vowel letter in every shorter-keyed one",
          not not_so, str(not_so[:5]))
    # The key above is the module's ending. The ban's is
    # `Reviser._spelled_rime`; on 2,000 words drawn by seed the two must be
    # one.
    import random
    drawn = random.Random(20261127).sample(sorted(walked), 2000)
    apart = []
    asked = 0
    for word in drawn:
        if cuts[word] is None:
            continue
        asked += 1
        if reviser._spelled_rime(word) != cuts[word]:
            apart.append((word, reviser._spelled_rime(word), cuts[word]))
    check(f"the ban's key is this section's key on 2,000 drawn words "
          f"({asked} of them have an ending here)",
          asked > 1900 and not apart, str(apart[:5]))


def test_inside_a_longer_word(walked):
    print("\n7. a word inside a longer word keeps its vowels on its own "
          "letters")
    # TWO RULES, both about a dictionary word found whole inside a longer
    # one, letters and sounds (stress marks ignored).
    #   AT THE START: every vowel of the shorter word starts, in the longer
    #   word, at the letter it starts at in the shorter (view, viewed).
    #   AT THE END, the longer word being two dictionary words in a row:
    #   every vowel of the second starts where it starts in the second,
    #   moved along by the length of the first (take + over).
    # The expected letter comes from the shorter word's own line-up. A row
    # broken at a STRESSED vowel of the longer word ~~is declared by name~~
    # (DERIVED 2026-12-11) must not exist where the rule's premise holds
    # (`prefix_premise`; a join between two vowel letters, INSIDE), since
    # that is the vowel the ban cuts at; outside the premise such rows are
    # counted (PREFIX_OUTSIDE, JOINED_INSIDE). A row broken only at
    # unstressed vowels is counted under a ceiling, which is weaker (one
    # fixed and one newly broken would pass) and is said to be.
    pre_n = join_n = pre_weak = join_weak = pre_in = join_in = 0
    pre_bad, join_bad = {}, {}
    pre_out, join_out = {}, {}
    for longer, (_p, bare, starts, stress) in walked.items():
        if starts is None:
            continue
        for cut in range(2, len(longer)):
            first = walked.get(longer[:cut])
            if first is None:
                continue
            if first[2] and bare[:len(first[1])] == first[1]:
                pre_n += 1
                clause = prefix_premise(longer, cut, _p, first[0])
                pre_in += clause is None
                got = starts[:len(first[2])]
                if got != first[2]:
                    if any(g != x and s for g, x, s
                           in zip(got, first[2], stress)):
                        if clause is None:
                            pre_bad[(longer[:cut], longer)] = (first[2], got)
                        else:
                            pre_out[clause] = pre_out.get(clause, 0) + 1
                    else:
                        pre_weak += 1
            second = walked.get(longer[cut:])
            if (second is None or len(longer) - cut < 2 or not second[2]
                    or first[1] + second[1] != bare):
                continue
            join_n += 1
            inside = longer[cut - 1] in "aeiouy" and longer[cut] in "aeiouy"
            join_in += not inside
            want = [cut + at for at in second[2]]
            got = starts[-len(want):]
            if got != want:
                stressed = any(g != x and s for g, x, s
                               in zip(got, want, stress[-len(want):]))
                if not inside:
                    join_bad[(longer[:cut], longer[cut:])] = (want, got)
                elif stressed:
                    join_out["stressed"] = join_out.get("stressed", 0) + 1
                else:
                    join_weak += 1
    check(f"the two rules cover the dictionary ({pre_n} words that start "
          f"with a shorter word, {join_n} that are two words in a row)",
          pre_n > 100000 and join_n > 20000)
    # ~~same_set(... pre_bad, PREFIX) and (... join_bad, JOINED), the typed
    # rows~~ DERIVED 2026-12-11: none where the premise holds; outside it, a
    # count by the clause that fails.
    same_set(f"at the start: no row where the premise holds is broken at a "
             f"stressed vowel ({pre_in} such rows, found {len(pre_bad)})",
             pre_bad, {})
    check(f"at the start: outside the premise, the rows broken at a stressed "
          f"vowel are {sum(PREFIX_OUTSIDE.values())}, by the clause each "
          f"fails first (found {pre_out}; a count, not a list)",
          pre_out == PREFIX_OUTSIDE)
    same_set(f"at the end: no join outside a run of vowel letters is broken, "
             f"at any vowel ({join_in} such joins, found {len(join_bad)})",
             join_bad, {})
    check(f"at the end: of the joins inside a run of vowel letters, where "
          f"the premise does not hold, {JOINED_INSIDE} are broken "
          f"at a stressed vowel (found {join_out.get('stressed', 0)}; a "
          f"count, not a list)", join_out.get("stressed", 0) == JOINED_INSIDE)
    check(f"at the start: at most 27 more rows are broken only at an "
          f"unstressed vowel (found {pre_weak}; a ceiling, not a list)",
          pre_weak <= 27)
    check(f"at the end: at most 42 more rows are broken only at an "
          f"unstressed vowel (found {join_weak}; a ceiling, not a list)",
          join_weak <= 42)


def named_aloud(word, bare):
    """Whether `bare`, a word's sounds without stress marks, are the names
    of its letters in order, alone or before a plural s. Two letters or
    more. From this file's LETTER_NAMES alone."""
    def names(letters):
        if any(ch not in LETTER_NAMES for ch in letters):
            return None
        return tuple(p for ch in letters for p in LETTER_NAMES[ch])
    if len(word) < 2:
        return False
    if names(word) == bare:
        return True
    return (len(word) > 2 and word[-1] == "s" and bare[-1:] in (("Z",), ("S",))
            and names(word[:-1]) == bare[:-1])


#: Section 8. What the key of a word said as its letters' names starts with.
#: It holds a space. A spelling holds none and an ending is cut from a
#: spelling, so no ending can equal such a key, in any letter case.
#: ~~LETTERS_MARK = "letters ", typed~~ READ FROM PROGRAM 2026-12-11: the
#: program's own LETTERS_KEY_MARK.
LETTERS_MARK = LS.LETTERS_KEY_MARK

#: Section 8. Of the words said as their letters' names, measured 2026-12-11:
#: how many plurals of them the reader makes by rule that are no dictionary
#: entry, and how many of them have more than one dictionary reading.
PLURALS_BY_RULE, SEVERAL_READINGS = 158, 41
#: ~~NAMED_KEYS, twelve typed (word, "letters " + word) rows~~ DELETED
#: 2026-12-10, a complete repeat: eleven of the twelve are among the 214
#: words the section's own sweep gives the marked key ("the ban's key for
#: each is the mark and its own letters"), and `ious` is a plural the reader
#: makes by rule, whose every reading carries its marked key ("no reading of
#: one sets a cut of its own"). Its history: REPINNED 2026-11-27 from the
#: old form's keys, then from the letters in capitals, which did not outlast
#: review (only letter case kept `EU` from the `eu` of `bleu`); the sweeps
#: and "typed in capitals, each has the same key" hold both.
#: Inputs no dictionary holds, and words given in capitals. None may come
#: out with a key that starts with the mark unless it is said as its letters.
#: ~~MADE_UP = ("XYZZY", "BLORFT", "Qwfp", "zzzt", "letters fbi", "LETTERS
#: FBI", "letters", "a b")~~ DRAWN 2026-12-10 (`made_up`).


def made_up(said):
    """-> the inputs MADE_UP held, drawn by seed: non-words (`CL.nonword`)
    in small letters, in capitals and with a capital first; the mark and
    then a word said as its letters (one of `said`, the dictionary's own,
    chosen by seed), in small letters and in capitals; the mark's word
    alone; and two drawn line-final words with a space between."""
    tag = "letter_sound/made-up"
    odd = [CL.nonword(f"{tag}/{n}", length=n) for n in (4, 5, 6)]
    pick = random.Random(f"{CL.seed()}/{tag}").choice(sorted(said))
    two = [d["word"] for d in CL.draw_words(2, tag)]
    return (odd[0], odd[1].upper(), odd[2].capitalize(), LETTERS_MARK + pick,
            (LETTERS_MARK + pick).upper(), LETTERS_MARK.strip(), " ".join(two))
#: (word a, word b, the ending the ban says they share, or None)
#: ~~22 typed pairs with a word said as its letters' names (tv/mtv, cd/dvd,
#: ceo/go, ceo/no, eu/flu, iou/flu, fbi/hi, fbi/alibi, cpu/flu, cpu/guru,
#: ufo/no, ufo/radio, dna/usa, fbi/csi, vip/ip, eu/bleu, io/ohio, ip/tip,
#: tip/ip, ips/lips, abs/tabs, labs/abs), each None~~ DELETED 2026-12-10, a
#: proven repeat: every one is a pair this section's two sweeps ask ("none of
#: them shares a spelled ending with ANY dictionary word, whatever either is
#: read as" and "nor in the other order"), the plural `ips` among the
#: reader's plurals they ask. ~~The three controls, go/no 'o', hi/alibi 'i'
#: and flu/guru 'u'~~ DRAWN 2026-12-10 (`case_pair`, in the section), and the
#: table with them.


def _later_letters(word):
    """True when the word has several raw readings, the first not its
    letters' names and a later one its letters' names (`us`, `am`)."""
    rs = _dictionary().get(word, ())
    bare = [tuple(p.rstrip("012") for p in r) for r in rs]
    return (word.isalpha() and len(rs) > 1 and not named_aloud(word, bare[0])
            and any(named_aloud(word, b) for b in bare[1:]))


def _sounds_like_a_letter(word):
    """True when the word has one raw reading, two letters or more, and
    sounds like the name of one letter without being said as its own
    letters (`be`, `you`)."""
    ph = one_reading(word)
    if ph is None or len(word) < 2:
        return False
    bare = tuple(p.rstrip("012") for p in ph)
    return bare in LETTER_NAMES.values() and not named_aloud(word, bare)


def test_letter_names(walked, cuts, reviser):
    print("\n8. a word said as its letters' names shares its ending with no "
          "word")
    # THE OWNER'S DECISION, 2026-11-27 ("Never refuse these pairs"; asked
    # whether that holds for two abbreviations together, "Yes, all 1,269").
    # A pair with a word said letter by letter in it is never refused by the
    # same-spelled-ending ban. So such a word's key is a mark that holds a
    # space and then its own letters: no spelling holds a space, so no word
    # shares it. ~~its own letters in capitals~~ (see the note where
    # NAMED_KEYS stood).
    # ~~An abbreviation said letter by letter is left alone: its key is the
    # old form's (the letters counted from the end)~~ REPLACED the same
    # evening: that was his first answer, and it left `fbi` ending `i`, so
    # `fbi` and `alibi` were one ending. Asked of every dictionary word of
    # two letters or more whose sounds are its letters' names in order, alone
    # or before a plural s; which words those are is worked out here.
    # THE FIRST READING DECIDES, as `walk` reads it: a word read as an
    # ordinary word first (`us`, `am`, `id`) is an ordinary word here,
    # whatever its later readings.
    from lyric_harness import spelled_rime
    rows = [word for word, (_p, bare, _s, _st) in walked.items()
            if named_aloud(word, bare)]
    check(f"the dictionary has the 214 such words this was declared on "
          f"(found {len(rows)})", len(rows) == 214)
    given = [(w, cuts[w]) for w in rows if cuts[w] is not None]
    check(f"the module gives none of them an ending, so the ban falls back "
          f"({len(rows) - len(given)} of {len(rows)})", rows and not given,
          str(given[:8]))
    # REPINNED 2026-11-27: ~~the ban's key for each is the old form's~~.
    off = [(word, reviser._spelled_rime(word)) for word in rows
           if reviser._spelled_rime(word) != LETTERS_MARK + word]
    check(f"the ban's key for each is the mark and its own letters "
          f"({len(rows) - len(off)} of {len(rows)})", rows and not off,
          str(off[:8]))
    # REPINNED 2026-12-10: ~~letters_of("a b c d. e-f g's")~~, typed; the
    # same marks (spaces, a full stop, a hyphen, an apostrophe and s) set
    # between drawn line-final words.
    w = [d["word"] for d in CL.draw_words(5, "letter_sound/letters-of")]
    spaced = f"{w[0]} {w[1]}. {w[2]}-{w[3]} {w[4]}'s"
    check("the mark holds a space, which `letters_of` never returns",
          " " in LETTERS_MARK and " " not in LS.letters_of(spaced),
          f"{spaced} -> {LS.letters_of(spaced)!r}")
    # ...and for no other word. Every other word the module gives no ending
    # keeps the old form's key, which holds no space; a word it gives an
    # ending has that ending for its key (section 6, on 2,000 drawn words).
    named = set(rows)
    others = [word for word in walked
              if cuts[word] is None and word not in named]
    off = []
    for word in others:
        old = spelled_rime(word, stress_from_end=latest_stress_from_end(
            walked[word][0]))
        got = reviser._spelled_rime(word)
        if got != old or " " in got:
            off.append((word, got, old))
    check(f"every other word that does not line up keeps the old form's key, "
          f"with no space in it ({len(others) - len(off)} of {len(others)})",
          others and not off, str(off[:8]))
    # NO OTHER KEY CAN EQUAL ONE OF THESE (a reviewer's point, 2026-11-27):
    # asked of every dictionary entry, the ones with a mark in them too
    # (`fbi's`, `vs.`), not only the all-letter words this file walks.
    # Which entries are said as their letters is worked out here, on the
    # sounds the READER gives the entry typed as a word. That is not always
    # the entry's own first line: `u.s.` is looked up as the entry `u.s`.
    entries = reviser.lex.entries
    key_of = {}
    said = set()
    for entry in entries:
        key_of[entry] = reviser._spelled_rime_compute(entry)
        phones, oov = reviser.lex.transcribe_word(entry)
        if phones and not oov and named_aloud(
                LS.letters_of(entry), tuple(p.rstrip("012") for p in phones)):
            said.add(entry)
    theirs = {key_of[entry].casefold() for entry in said}
    off = [(entry, key_of[entry]) for entry in said
           if key_of[entry] != LETTERS_MARK + LS.letters_of(entry)]
    check(f"every dictionary entry said as its letters has the marked key "
          f"({len(said) - len(off)} of {len(said)}, {len(said) - len(rows)} "
          f"of them with a mark in the entry)",
          len(said) > len(rows) and not off, str(off[:8]))
    forged = [(entry, key) for entry, key in key_of.items()
              if entry not in said
              and (key is None or " " in key or key.casefold() in theirs
                   or LS.letters_of(key).casefold() in theirs)]
    check(f"no other dictionary entry's key holds a space or equals one of "
          f"theirs, letter case and marks aside ({len(key_of) - len(said)} "
          f"entries)", len(key_of) > 120000 and not forged, str(forged[:8]))
    raws = made_up(rows)
    forged = [(raw, reviser._spelled_rime_compute(raw)) for raw in raws
              if (reviser._spelled_rime_compute(raw) or "").startswith(
                  LETTERS_MARK)]
    check("a made-up word, or the mark itself typed as a word, gets no "
          "marked key", not forged, str(forged) if forged else str(raws))
    off = [(word, reviser._spelled_rime_compute(word.upper()))
           for word in rows
           if reviser._spelled_rime_compute(word.upper())
           != LETTERS_MARK + word]
    check("typed in capitals, each has the same key", not off, str(off[:8]))
    # NEVER, asked of every pair and not of a list: each of these words
    # against every dictionary word that sounds the same from its last
    # stressed vowel on.
    by_sound = {}
    for word, (phones, bare, _s, _st) in walked.items():
        vowels = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)]
        if vowels:
            by_sound.setdefault(
                bare[vowels[-latest_stress_from_end(phones)]:], []).append(
                    word)

    def old_key(word):
        """The key the word had on the owner's first answer."""
        if word in named:
            return spelled_rime(word, stress_from_end=latest_stress_from_end(
                walked[word][0]))
        return reviser._spelled_rime(word)

    asked = was_one = 0
    still = []
    for word in rows:
        phones, bare = walked[word][0], walked[word][1]
        vowels = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)]
        same = reviser._same_ending_as(word)
        for other in by_sound[bare[vowels[-latest_stress_from_end(phones)]:]]:
            if other == word or (other in named and other < word):
                continue
            asked += 1
            was_one += old_key(word) == old_key(other)
            shared = same(other)
            if shared:
                still.append((word, other, shared))
    check(f"none of them shares a spelled ending with any word that sounds "
          f"the same from the last stressed vowel on ({asked} pairs asked)",
          asked > 10000 and not still, str(still[:8]))
    check(f"the rule is needed: on the old form's key {was_one} of those "
          f"pairs were one ending", was_one > 0)
    # EVERY WORD, WHATEVER EITHER IS READ AS (a reviewer's point, 2026-11-27).
    # The pairs above rhyme on FIRST readings. `ip` is said I-P first and as
    # a word second, and rhymes with `tip` on the second; `abs` with `tabs`.
    # The ban also compares further readings, each cut from the first
    # reading's line-up (`Reviser._spelled_rime_readings`), and for these
    # words there must be no such cut: the module gives a word said as its
    # letters no ending at any vowel. So each is asked against every
    # dictionary word, and so is each plural the reader makes of one by rule
    # that is no dictionary entry (`ips`).
    plurals = []
    for word in rows:
        phones, oov = reviser.lex.transcribe_word(word + "s")
        if (word + "s" not in walked and phones and not oov and named_aloud(
                word + "s", tuple(p.rstrip("012") for p in phones))):
            plurals.append(word + "s")
    # REPINNED 2026-12-11: ~~`ips` among them, typed~~; the plurals the
    # sweep builds, counted.
    check(f"the reader makes plurals of them by rule that are no dictionary "
          f"entry ({len(plurals)} of {PLURALS_BY_RULE})",
          len(plurals) == PLURALS_BY_RULE, str(plurals[:5]))
    several = [word for word in rows if len(entries[word]) > 1]
    off = [(word, reviser._spelled_rime_readings(word))
           for word in rows + plurals
           if any(letters != LETTERS_MARK + word
                  for _sound, letters in reviser._spelled_rime_readings(word))]
    # REPINNED 2026-12-11: ~~`ip` and `abs` among them, typed~~; the words
    # of several readings the sweep builds, counted.
    check(f"no reading of one sets a cut of its own: every entry of its "
          f"readings carries the word's key ({len(several)} of them have "
          f"more than one dictionary reading, of {SEVERAL_READINGS})",
          len(several) == SEVERAL_READINGS and not off,
          str(off[:8]) if off else str(several[:5]))
    asked = 0
    still = []
    for word in rows + plurals:
        same = reviser._same_ending_as(word)
        for other in walked:
            if other != word:
                asked += 1
                if same(other, key_of[other]):
                    still.append((word, other))
    check(f"none of them shares a spelled ending with ANY dictionary word, "
          f"whatever either is read as ({asked} pairs asked)",
          asked > 40000000 and not still, str(still[:8]))
    # THE OTHER ORDER, the ordinary word asked about first. An ordinary
    # reading of one of these words could only be spelled like the end of a
    # word that ends in its letters from one of its vowel letters on (`tip`
    # ends in the `ip` of `ip`), so every such word is asked; and 1,500 more
    # are drawn by seed in case that reasoning is wrong.
    import random
    ends_in = {}
    for word in rows + plurals:
        for at, letter in enumerate(word):
            if letter in LS.VOWEL_LETTERS:
                ends_in.setdefault(word[at:], []).append(word)
    turned = {}
    for other in walked:
        for at in range(len(other)):
            for word in ends_in.get(other[at:], ()):
                if word != other:
                    turned.setdefault(other, set()).add(word)
    for other in random.Random(20261127).sample(sorted(walked), 1500):
        turned.setdefault(other, set()).update(
            word for word in rows if word != other)
    asked = 0
    still = []
    for other, words in turned.items():
        same = reviser._same_ending_as(other)
        for word in words:
            asked += 1
            if same(word):
                still.append((other, word))
    check(f"nor in the other order ({asked} pairs asked, each ordinary word "
          f"first)", asked > 300000 and not still, str(still[:8]))
    lined = sum(1 for w in rows if walked[w][2] is not None)
    check(f"the rule is needed: some of them do line up as ordinary words "
          f"({lined} of {len(rows)})", lined > 0)
    # ~~for word, want in NAMED_KEYS~~ DELETED 2026-12-10 with the table: a
    # repeat of the sweeps above.
    # THE CONTROL, DRAWN. ~~NAMED_PAIRS: go/no 'o', hi/alibi 'i', flu/guru
    # 'u'~~ REPLACED 2026-12-10: two ordinary line-final words that rhyme on
    # another consonant before the vowel, both of section 1's case of a final
    # `ee`, are still one spelled ending, the case's own.
    try:
        a, b = case_pair("final-ee", "letter_sound/one-ending-control")
        got = reviser._same_spelled_ending(a, b)
        check("control: two ordinary words on one final spelled ending are "
              "one spelled ending", got == case_ending(a) == case_ending(b),
              f"{a}/{b}: {got!r}, the case says {case_ending(a)!r}")
    except CL.PoolTooSmall as e:
        check("PREMISE: a pair of the case of a final `ee`", False, str(e))
    # A word that only happens to hold a letter's name is not refused.
    # REPINNED 2026-12-10: ~~`us` (AH1 S) and `be` (B IY1), typed~~; two
    # drawn line-final words, each with its own raw reading.
    for kind, tag, where in (
            ("read as an ordinary word first and as its letters later",
             "first-reading", _later_letters),
            ("that sounds like one letter's name", "a-letter-name",
             _sounds_like_a_letter)):
        try:
            word = CL.draw_words(1, f"letter_sound/ordinary/{tag}",
                                 where=where)[0]["word"]
        except CL.PoolTooSmall as e:
            check(f"PREMISE: a drawn word {kind}", False, str(e))
            continue
        first = list(_dictionary()[word][0])
        got = LS.spelled_from(word, first, latest_stress_from_end(first))
        key = reviser._spelled_rime(word)
        want = ending_letters(word, first) if tag == "first-reading" else got
        check(f"an ordinary word is not taken for one: a word {kind}",
              got is not None and got == want
              and not key.startswith(LETTERS_MARK),
              f"{word} ({' '.join(first)}) -> {got!r}, the ban's key "
              f"{key!r}" + ("" if got == want else f", must give {want!r}"))
    # ~~STUCK 2026-12-10, still typed: `a` said EY1. Drawn from the
    # line-final one-letter words said as their names (19 words, 224
    # files), 16 get no ending (`c` as S IY1: no letter spells the name's
    # vowel); only when the pool is cut to vowel letters does a drawn word
    # pass, and `y` (W AY1) gets none either, so that cut would be a clause
    # added to agree.~~ DRAWN 2026-12-11: the pool is cut on the raw
    # reading, not the letter: a line-final one-letter word whose one
    # reading is a single vowel sound. A name that holds a consonant sound
    # (`c`, `y`) leaves it for that reason; its one letter is then the only
    # ending the word can have.
    try:
        lone = CL.draw_words(
            1, "letter_sound/ordinary/a-lone-vowel", where=lambda w: (
                len(w) == 1 and one_reading(w) is not None
                and len(one_reading(w)) == 1
                and LS.is_vowel_sound(one_reading(w)[0])))[0]["word"]
    except CL.PoolTooSmall as e:
        check("PREMISE: a drawn one-letter word said as one vowel sound",
              False, str(e))
        return
    sound = list(one_reading(lone))
    check("an ordinary word is not taken for one: a one-letter word said as "
          "one vowel sound ends on its letter",
          LS.spelled_from(lone, sound, 1) == lone,
          f"{lone} ({sound[0]}) -> {LS.spelled_from(lone, sound, 1)!r}")


def test_mc(walked):
    print("\n9. a name in Mc")
    # `Mc` is said with a vowel no letter spells. Every dictionary word
    # that is `mc` and then a dictionary word, with that word's sounds at
    # its end: the vowels of that word start where they start in it, two
    # letters along.
    rows = []
    unread = {}
    for word, (_phones, bare, starts, _stress) in walked.items():
        if not word.startswith("mc"):
            continue
        if starts is None:
            unread[word] = " ".join(bare)
        rest = walked.get(word[2:])
        if (len(word) < 4 or rest is None or not rest[2]
                or len(bare) <= len(rest[1])
                or bare[-len(rest[1]):] != rest[1]):
            continue
        want = [2 + at for at in rest[2]]
        rows.append((word, starts and starts[-len(want):], want))
    check(f"the dictionary has the 377 such words this was declared on "
          f"(found {len(rows)})", len(rows) == 377)
    off = [(w, got, want) for w, got, want in rows if got != want]
    check(f"each keeps the inner word's vowels on its letters "
          f"({len(rows) - len(off)} of {len(rows)})", rows and not off,
          str(off[:6]))
    # DERIVED 2026-12-11: ~~MC_UNREAD, typed~~; the names in Mc the raw
    # dictionary reads with the c of Mc as a g sound (`mc_c_said_g`).
    said_g = {word: "the c of Mc said as G" for word in walked
              if mc_c_said_g(word)}
    same_set(f"the names in Mc that do not line up are the {len(said_g)} "
             f"the dictionary reads with the c of Mc as a g sound and no g "
             f"after it (found {len(unread)})", unread, said_g, show=6)


def test_two_letters_one_vowel(walked):
    print("\n10. two vowel letters that spell one vowel are cut at the first")
    # ~~for word, want, why in PAIR_ENDINGS~~ and ~~for word in KEPT_WRONG~~,
    # typed rows: REMOVED and FIXED 2026-12-11 (see where the tables stood).
    # THE RULE. Where two letters of ONE_VOWEL hold exactly one vowel sound
    # between them, and it is one of the pair's sounds, that sound starts at
    # the pair's first letter. Asked of every dictionary word and of every
    # vowel in it, stressed or not (`monday` as well as `quay`). ~~The rows
    # that start it at the second letter are declared by name.~~ DERIVED
    # 2026-12-11: where `pair_premise` fails (a pair inside a longer run, an
    # `ie` that does not end the word) the pair's first letter belongs to
    # the vowel before it or marks the consonant, so the sound starts at the
    # second letter.
    covered = 0
    found, outside = {}, {}
    for word, (phones, _bare, starts, _stress) in walked.items():
        if starts is None:
            continue
        vowels = [p.rstrip("012") for p in phones if LS.is_vowel_sound(p)]
        for at in range(len(word) - 1):
            sounds = ONE_VOWEL.get(word[at:at + 2])
            if not sounds:
                continue
            here = [n for n, s in enumerate(starts) if s in (at, at + 1)]
            if len(here) != 1 or vowels[here[0]] not in sounds:
                continue
            covered += 1
            if not pair_premise(word, at):
                outside[(word, word[at:at + 2])] = " ".join(phones)
            if starts[here[0]] != at:
                found[(word, word[at:at + 2])] = " ".join(phones)
    check(f"the dictionary has the {PAIRS_COVERED} such pairs, "
          f"{PAIRS_OUTSIDE} of them outside the premise (found {covered}, "
          f"{len(outside)})",
          (covered, len(outside)) == (PAIRS_COVERED, PAIRS_OUTSIDE))
    same_set(f"the pairs that start their vowel at the second letter are "
             f"the {len(outside)} outside the premise (found {len(found)})",
             found, outside)
    # THE RUNS THE PAIR TABLES DO NOT HOLD (FIXED 2026-12-11, from the
    # typed controls and KEPT_WRONG): every run of two or more vowel letters
    # in the dictionary, its vowel placed by `run_rule` from the program's
    # tables alone.
    counts = {how: 0 for how in RUN_COUNTS}
    off = {how: [] for how in RUN_COUNTS}
    for word, (phones, _bare, starts, _stress) in walked.items():
        if starts is None:
            continue
        for how, a, b, got, want in run_rule(word, phones, starts):
            counts[how] += 1
            if got != want:
                off[how].append((word, word[a:b], " ".join(phones), got, want))
    check(f"a run the pair tables do not hold starts its vowel at its first "
          f"letter where that letter spells it, or where no letter of the "
          f"run does ({counts['first']} and {counts['none']} runs)",
          (counts["first"], counts["none"]) == (RUN_COUNTS["first"],
                                                 RUN_COUNTS["none"])
          and not off["first"] and not off["none"],
          str((off["first"] + off["none"])[:5]))
    check(f"a run the pair tables do not hold, whose first letter cannot "
          f"spell its vowel, starts it at the first later letter that can: "
          f"right where the first letter is silent, one letter late where "
          f"the run spells one vowel, which is left so on purpose "
          f"({counts['later']} runs)",
          counts["later"] == RUN_COUNTS["later"] and not off["later"],
          str(off["later"][:5]))


def test_silent_u(lex, walked, cuts, reviser):
    print("\n11. a silent u belongs to the ending")
    # THE OWNER'S DECISION, 2026-11-27. The tables read the u of `guide`,
    # `buy` and `built` as silent, which it is, and so cut each word after
    # it: `ide`, `y`, `ilt`. Put the pairs that would stop (`guide` with
    # `side`, `buy` with `my`), the owner decided a silent u belongs to the
    # ending, as it did before finding 17 was fixed.
    # ~~for word, want in SILENT_U~~ DELETED 2026-12-10 with the table.
    # THE PAIRS, DRAWN (2026-12-10; ~~SILENT_U_PAIRS~~): a line-final word
    # of section 1's silent-u case with a rhyme of another drawn case that
    # ends in the same letters without the u (`guide` and `side`: two
    # endings), and with one on the same ending (`built` and `guilt`: one);
    # and the control, a word whose u is said (u-after-q) with a rhyme on its
    # ending (`queen` and `green`: one).
    for tag, same, what in (
            ("silent-u", False, "a silent u keeps two words apart"),
            ("silent-u", True, "two words with a silent u share it"),
            ("u-after-q", True, "control: a u that is said does not")):
        try:
            a, b = case_pair(tag, f"letter_sound/silent-u-pairs/{tag}/{same}",
                             same=same, partner_end=None if same else (
                                 lambda end: end[1:]))
        except CL.PoolTooSmall as e:
            check(f"PREMISE: a drawn pair: {what}", False, str(e))
            continue
        want = case_ending(a) if same else None
        got = reviser._same_spelled_ending(a, b)
        check(f"{what}: " + ("one spelled ending" if same
                             else "two different spelled endings"),
              got == want, f"{a}/{b} ({case_ending(a)!r}, {case_ending(b)!r})"
              f": got {got!r}")
    # ~~for word, want, why in U_CONTROLS~~ REMOVED 2026-12-11: repeated
    # test_letter_sound.py:test_silent_u, the rule below (see where the
    # table stood).
    # THE RULE, asked of every dictionary word the module gives an ending.
    # The ending starts at the first letter of its vowel, or one letter
    # earlier where that letter is a u that spells no sound and the letter
    # before the u is a consonant letter. Nowhere else. Which letter the
    # vowel starts at and whether the u spells a sound are read off the
    # line-up (`vowel_starts`, `align`), which the decision does not change.
    after = {}
    wrong = []
    asked = 0
    for word, (phones, _bare, starts, _stress) in walked.items():
        cut = cuts[word]
        if cut is None:
            continue
        asked += 1
        at = starts[-min(latest_stress_from_end(phones), len(starts))]
        silent = (at >= 2 and word[at - 1] == "u"
                  and word[at - 2] not in "aeiouy"
                  and LS.align(word, phones)[at - 1][2] == 0)
        if silent:
            after[word[at - 2]] = after.get(word[at - 2], 0) + 1
        if cut != word[at - 1 if silent else at:]:
            wrong.append((word, cut, at, silent))
    check(f"every ending starts at its vowel's first letter, or at a silent "
          f"u before it that follows a consonant letter ({asked} words)",
          asked > 100000 and not wrong, str(wrong[:6]))
    check(f"the rule moves the ending of {sum(SILENT_U_AFTER.values())} "
          f"dictionary words, by the letter before the u "
          f"(found {sum(after.values())})",
          after == SILENT_U_AFTER,
          str(sorted(after.items())) if after != SILENT_U_AFTER else "")


def main():
    from quality.revise import Reviser
    lex = Lexicon()
    reviser = Reviser(lex=lex)
    walked = walk(lex)
    cuts = cut_all(walked)
    test_declared_endings(lex)
    test_earliest_letter()
    test_refusals()
    test_whole_dictionary(lex, walked)
    test_the_ban_reads_these_endings(reviser)
    test_alike(walked, cuts, reviser)
    test_inside_a_longer_word(walked)
    test_letter_names(walked, cuts, reviser)
    test_mc(walked)
    test_two_letters_one_vowel(walked)
    test_silent_u(lex, walked, cuts, reviser)
    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED:")
        for name in FAILURES:
            print(f"  - {name}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
