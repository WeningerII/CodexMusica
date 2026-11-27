#!/usr/bin/env python3
"""Regressions for `quality/letter_sound.py`: which letters spell which sounds.

Bug hunt finding 17 (2026-11-21): the same-spelled-ending ban took the wrong
stretch of a word because it counted groups of vowel letters where it needed
vowel sounds. Every worked word below is declared with the ending it must
give, so a new example is a row in a table and not a sentence in a comment.

Sections:
  1  the three ways the letter count went wrong, each with its control
  2  a vowel sound starts at the first letter of the group that spells it
  3  a word that does not line up says so, and the caller can fall back
  4  the whole dictionary: almost every word lines up, and every answer is
     a real ending of its own word
  5  the ban reads these endings
  6  words that end alike and sound alike are cut alike
  7  a word inside a longer word keeps its vowels on its own letters
  8  a word said as its letters' names
  9  a name in Mc
 10  two vowel letters that spell one vowel are cut at the first

Sections 6 to 9 need no judge. Each states a rule that holds whatever the
tables say, finds every dictionary word the rule covers, and takes the
expected answer from the rule, never from the tables' own output. The words
that break a rule are declared by name with the reason, so one row fixed and
another broken cannot pass as "the same count". The declared rows are not
examples picked by hand: they are each check's own output over every
dictionary word, pinned whole, with a reason beside each.

Section 10 was judged: review read the tables as improved on 2026-11-27
word by word and found seventeen words cut at the second letter of a pair
that spells one vowel (`quay` at `y`). Fourteen are repaired and declared
with their endings; three are left wrong on purpose and declared by name.
Its dictionary-wide rule takes its pairs from this file's own table.

Run: python3 quality/test_letter_sound.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import Lexicon  # noqa: E402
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


#: (word, the ending it must give, why the row is here)
ENDINGS = (
    # --- a silent e inside the word ----------------------------------------
    ("nicely", "icely", "three letter groups, two vowel sounds"),
    ("precisely", "isely", "the same, one syllable longer"),
    ("placement", "acement", "silent e before a consonant ending"),
    ("basement", "asement", "its partner in the handoff's example"),
    ("lately", "ately", "was `ely`, the same as `nicely`"),
    ("greatly", "eatly", "control: no silent e, already right"),
    ("completely", "etely", "silent e, stress one syllable in"),
    ("statement", "atement", "silent e, was `ement`"),
    ("lonely", "onely", "silent e, was `ely`"),
    # --- one letter group spelling two vowel sounds -------------------------
    ("create", "ate", "`ea` is two sounds here; was `eate`"),
    ("relate", "ate", "control: its rhyme partner, already right"),
    ("replying", "ying", "`yi` is two sounds; was `eplying`"),
    ("dying", "ying", "control: its rhyme partner"),
    ("idea", "ea", "`ea` is two sounds; was `idea`"),
    ("desire", "ire", "the last e is silent, so the count ran one over"),
    ("fire", "ire", "control: its rhyme partner"),
    # --- a vowel letter spelling a consonant sound ---------------------------
    ("queen", "een", "u is the w sound; was `ueen`"),
    ("green", "een", "control: its rhyme partner"),
    ("guide", "ide", "u is silent after g; was `uide`"),
    ("side", "ide", "control: its rhyme partner"),
    ("year", "ear", "y is a consonant here; was `year`"),
    ("near", "ear", "control: its rhyme partner"),
    ("yet", "et", "y is a consonant here; was `yet`"),
    ("yield", "ield", "y is a consonant here; was `yield`"),
    # --- a final e the old rule folded into the wrong group ------------------
    ("agree", "ee", "`ee` was taken for a silent e; was `agree`"),
    ("walked", "alked", "the e of -ed is silent; was `ed`"),
    ("tongue", "ongue", "the final `ue` is silent; was `ue`"),
    ("isles", "isles", "was `es`, the same as `smiles`"),
    ("smiles", "iles", "so this pair is no longer one spelled ending"),
    ("rhymes", "ymes", "was `es`"),
    ("times", "imes", "was `es`"),
    # --- the rhyme sits on a later, weaker stress ----------------------------
    ("sunlight", "ight", "the judge anchors on the latest stress"),
    ("tight", "ight", "control: its rhyme partner"),
    ("playground", "ound", "the same, with `ground`"),
    ("ground", "ound", "control"),
    ("evermore", "ore", "the same, with `shore`"),
    ("recall", "all", "the same, with `all`"),
    # --- plain words that were right and must stay right ---------------------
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

#: (word a, word b, same spelled ending?) -- read off the table above, so a
#: wrong row there fails here by name.
PAIRS = (
    ("nicely", "precisely", False),
    ("placement", "basement", False),
    ("lately", "greatly", False),
    ("isles", "smiles", False),
    ("rhymes", "times", False),
    ("silver", "deliver", False),
    ("bone", "sown", False),
    ("heart", "part", False),
    ("create", "relate", True),
    ("sunlight", "tight", True),
    ("playground", "ground", True),
    ("replying", "dying", True),
    ("desire", "fire", True),
    ("queen", "green", True),
    ("guide", "side", True),
    ("year", "near", True),
    ("hair", "chair", True),
    ("light", "night", True),
    ("away", "today", True),
    ("nation", "station", True),
    ("singing", "ringing", True),
)


#: How each letter is named aloud. This file's own copy: section 8 works out
#: where each vowel of a spelled-out word must start from these, without
#: asking the module.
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
NAME_VOWELS = frozenset(("AA", "AH", "AY", "EH", "EY", "IY", "OW", "UW"))

#: Why a row of the three tables below is allowed to stand.
BOTH = ("one word spells one vowel sound with these letters and the other "
        "spells two, so both are cut right")
NAMES = ("one of the two is said as its letters' names and the other is a "
         "word, so both are cut right")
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
ALIKE = {
    ("EH L OW", "ello", "iello"): (23, THREE),
    ("EY SH AH N Z", "ations", "uations"): (8, UNREAD),
    ("EH F S K IY", "ewski", "iewski"): (6, BOTH),
    ("EH N", "en", "ien"): (5, BOTH),
    ("EH T AH", "etta", "ietta"): (4, THREE),
    ("AE N", "an", "ahan"): (4, BOTH),
    ("EH R OW", "ero", "iero"): (3, BOTH),
    ("IY", "t", "it"): (2, NAMES),
    ("EH L AH", "ella", "iella"): (2, THREE),
    ("UW", "u", "eu"): (2, "one is said as two letter names; the other is "
                           "the y-as-glide case: " + GLIDE),
    ("IY CH IY", "ichi", "iichi"): (2, THREE),
    ("AA R M", "arm", "earm"): (2, JOIN),
    ("IH T S K IY", "ycki", "rzycki"): (2, UNREAD + "; the longer-keyed "
                                        "word lines up badly (`rz`)"),
    ("EY", "a", "ea"): (1, NAMES),
    ("UW S", "use", "euse"): (1, BOTH),
    ("IY", "i", "ii"): (1, BOTH),
    ("EH L AH", "ela", "aela"): (1, BOTH),
    ("UW", "u", "ou"): (1, NAMES),
    ("UW", "u", "uu"): (1, NAMES),
    ("AE M Z", "ams", "ahams"): (1, BOTH),
    ("EH S", "s", "es"): (1, NAMES),
    ("EY T ER", "ator", "eator"): (1, BOTH),
    ("EY T ER", "ater", "eater"): (1, BOTH),
    ("EH R AH", "ira", "eira"): (1, BOTH),
    ("AY", "i", "ei"): (1, BOTH),
    ("EH K S", "x", "rx"): (1, "one ends in the letter x said as its name; "
                               "the other lines up badly, its r given the "
                               "vowel of that name"),
    ("EH T IY", "etti", "ietti"): (1, THREE),
    ("AA R M Z", "arms", "earms"): (1, JOIN),
    ("UH R IY", "uri", "ouri"): (1, BOTH),
    ("EH T", "ette", "oette"): (1, BOTH),
}

#: Section 7. (the shorter word, the longer word that starts with it) -> why
#: a stressed vowel of the shorter word starts at another letter in the
#: longer. Before the tables were improved: 9 rows, 6 of them since fixed.
PREFIX = {
    ("diocese", "dioceses"): "the dictionary gives the plural the "
                             "singular's sounds, so two letters are silent "
                             "and the tables pick the wrong two",
    ("pirouette", "pirouettes"): "the dictionary's singular has no final t "
                                 "sound, so its last vowel lands on the "
                                 "last letter",
    ("vaugh", "vaughan"): "a silent a outside a group costs more than the "
                          "whole `augh`, so the vowel moves to the second a",
    ("dury", "duryea"): GLIDE,
    ("dury", "duryee"): GLIDE,
    ("ok", "okane"): NAMES, ("ok", "okasan"): NAMES, ("ok", "okay"): NAMES,
    ("ok", "okayed"): NAMES, ("ok", "okays"): NAMES, ("ok", "oken"): NAMES,
    ("uk", "ukase"): NAMES,
}

#: Section 7. (first word, second word) of a longer word that is the two in
#: a row, letters and sounds -> why a stressed vowel of the second starts at
#: another letter in the longer word. Before: 84 rows, 70 of them since fixed.
JOINED = {
    ("barbe", "au"): INSIDE, ("bute", "au"): INSIDE, ("come", "au"): INSIDE,
    ("come", "aux"): INSIDE, ("loise", "au"): INSIDE,
    ("mousse", "au"): INSIDE, ("rouge", "au"): INSIDE,
    ("trude", "au"): INSIDE, ("paye", "ur"): INSIDE,
    ("berne", "ice"): INSIDE,
    ("fore", "arm"): JOIN, ("fore", "arms"): JOIN,
    ("dai", "ichi"): THREE, ("mai", "etta"): THREE,
}

#: Section 9. The names in Mc that do not line up -> why.
MC_UNREAD = {
    "mclaughlin": "the dictionary reads its c as a g sound and its `gh` as "
                  "a k sound, and no table has either",
}

#: Section 10. Two vowel letters -> the vowel sounds the two spell together
#: although the first letter, read alone, does not. This file's own copy: the
#: dictionary-wide rule below is asked of these, not of the module's table.
ONE_VOWEL = {
    "ae": ("IY",), "oe": ("IY", "EH"), "ay": ("IY",), "ai": ("IY",),
    "ie": ("EY",),
}

#: Section 10. (word, the ending it must give, why the row is here)
PAIR_ENDINGS = (
    # --- the fourteen: the pair's first letter was read as silent ------------
    ("quay", "ay", "was `y`"),
    ("quai", "ai", "was `i`"),
    ("lingerie", "ie", "was `e`"),
    ("subpoena", "oena", "was `ena`, the same as `arena`"),
    ("subpoenas", "oenas", "was `enas`"),
    ("diarrhoea", "oea", "was `ea`, the same as `idea`"),
    ("amoeba", "oeba", "was `eba`"),
    ("gaeta", "aeta", "was `eta`"),
    ("encyclopaedia", "aedia", "was `edia`, the same as `media`"),
    ("phoebe", "oebe", "was `ebe`"),
    ("phoebus", "oebus", "was `ebus`"),
    ("goetz", "oetz", "was `etz`"),
    ("daemon", "aemon", "was `emon`, the same as `demon`"),
    ("caesar", "aesar", "was `esar`"),
    # --- the edges of "the pair starts its run of vowel letters" -------------
    ("yaeger", "aeger", "a y that begins the word is a consonant; was "
                        "`eger`"),
    ("aegis", "aegis", "the pair begins the word; was `egis`"),
    ("oedipus", "oedipus", "the same, with `oe` as the vowel of `bed`"),
    ("gooey", "ooey", "control: the o of `oe` is the second o of `oo`"),
    ("kraai", "aai", "control: the a of `ai` is the second a of `aa`"),
    ("daiei", "ei", "control: the i of `ie` is the i of `ai`"),
    ("sieja", "eja", "control: `ie` counts as a pair only where it ends "
                     "the word; here the i marks the s"),
    # --- controls: the same two letters, not one vowel ------------------------
    ("archaeology", "ology", "the e of `ae` must not take the next vowel"),
    ("george", "orge", "the e marks the g"),
    ("georgia", "orgia", ""), ("peugeot", "ot", ""),
    ("sean", "an", "the e marks the s"),
    ("homeowner", "owner", "the e is the silent e of the first word"),
    ("pineapple", "apple", ""), ("hereafter", "after", ""),
    ("whereas", "as", ""), ("thereof", "of", ""),
    ("roseanne", "anne", ""),
    # --- controls: pairs whose first letter already took the sound -----------
    ("height", "eight", ""), ("eye", "eye", ""), ("sleuth", "euth", ""),
    ("beau", "eau", ""), ("people", "eople", ""), ("great", "eat", ""),
)

EO_EA = ("`eo` or `ea` spells one vowel here and the first letter, read "
         "alone, does not spell it. Neither pair is in the table: in far "
         "more words the two letters are the end of one word and the start "
         "of the next (`homeowner`, `pineapple`) or a marked consonant and a "
         "vowel (`george`, `sean`), and a pair entry would cut those wrong")

#: Section 10. Words cut wrong ON PURPOSE -> (the ending they give, the
#: ending they should give, why it is left). A row repaired later fails here
#: by name and is then removed.
KEPT_WRONG = {
    "yeoman": ("oman", "eoman", EO_EA),
    "seoul": ("oul", "eoul", EO_EA),
    "yeah": ("ah", "eah", EO_EA),
}

RUN = ("the pair's first letter is the last letter of the vowel before it "
       "(`oo`, `aa`, `ai`, `e`), so the two are not one pair and the rule's "
       "premise does not hold")
Y_SOUND = ("the i is said as the y sound and the e is the vowel, so the two "
           "letters spell two sounds and the rule's premise does not hold")

#: Section 10. (word, pair) whose one vowel starts at the pair's SECOND
#: letter -> why. The check's own output over every dictionary word, pinned
#: whole.
SECOND_LETTER = {
    ("booee", "oe"): RUN, ("gooey", "oe"): RUN, ("hooey", "oe"): RUN,
    ("mccooey", "oe"): RUN, ("phooey", "oe"): RUN, ("zooey", "oe"): RUN,
    ("daiei", "ie"): RUN, ("keay", "ay"): RUN, ("kraai", "ai"): RUN,
    ("tapeie", "ie"): RUN,
    ("dossier", "ie"): Y_SOUND, ("dossiers", "ie"): Y_SOUND,
    ("fremiet", "ie"): Y_SOUND, ("gaultier", "ie"): Y_SOUND,
    ("pitiesalpetriere", "ie"): Y_SOUND,
    ("sieja", "ie"): "the i marks the s before it and the e is the vowel; "
                     "`ie` counts as a pair only where it ends the word",
}


def test_declared_endings(lex):
    print("\n1. the declared endings")
    for word, want, why in ENDINGS:
        got = ending(lex, word)
        check(f"{word} -> {want}" + (f"  ({why})" if why else ""),
              got == want, f"got {got!r}" if got != want else "")
    for a, b, same in PAIRS:
        ea, eb = ending(lex, a), ending(lex, b)
        check(f"{a}/{b}: {'one' if same else 'two different'} spelled "
              f"ending{'' if same else 's'}",
              ea is not None and eb is not None and (ea == eb) == same,
              f"{ea!r} against {eb!r}")


def test_earliest_letter():
    print("\n2. a vowel sound starts at the first letter of its group")
    rows = (
        ("queen", ["K", "W", "IY1", "N"], [2]),
        ("great", ["G", "R", "EY1", "T"], [2]),
        ("you", ["Y", "UW1"], [1]),
        ("beauty", ["B", "Y", "UW1", "T", "IY0"], [1, 5]),
        ("people", ["P", "IY1", "P", "AH0", "L"], [1, 4]),
        ("rhythm", ["R", "IH1", "DH", "AH0", "M"], [2, 5]),
        ("create", ["K", "R", "IY0", "EY1", "T"], [2, 3]),
        ("box", ["B", "AA1", "K", "S"], [1]),
        ("one", ["W", "AH1", "N"], [0]),
    )
    for word, phones, want in rows:
        got = LS.vowel_starts(word, phones)
        check(f"{word}: vowel sounds start at letters {want}", got == want,
              f"got {got}" if got != want else "")
    # REPINNED 2026-11-27 (review of this change): ~~"the same word and
    # sounds always give the same answer", `align(w, p) == align(w, p)`~~.
    # The module keeps nothing between calls, so that compared an answer
    # with itself. Section 4 now reads the line-up itself, on dictionary
    # words drawn by seed.


def test_refusals():
    print("\n3. a word that does not line up says so")
    # REPINNED 2026-11-27 (the tables now know how each letter is named
    # aloud): ~~"a spelled-out initialism returns None, not a guess",
    # `spelled_from("tv", ["T", "IY1", "V", "IY1"], 1) is None`~~. Its last
    # vowel is in the name of its last letter, so the ending is that letter.
    check("a spelled-out initialism ends at the letter whose name holds "
          "the vowel",
          LS.spelled_from("tv", ["T", "IY1", "V", "IY1"], 1) == "v")
    check("letters that cannot spell the sounds return None, not a guess",
          LS.spelled_from("tk", ["M", "AA1", "M"], 1) is None)
    check("a letter outside a to z is no error: the word does not line up",
          LS.vowel_starts("caf\u00e9", ["K", "AE0", "F", "EY1"]) is None)
    check("no letters returns None", LS.vowel_starts("'", ["AH0"]) is None)
    check("no sounds returns None", LS.vowel_starts("word", []) is None)
    check("a count past the first vowel sound gives the whole word from "
          "that vowel, never an error",
          LS.spelled_from("light", ["L", "AY1", "T"], 5) == "ight")
    check("marks around the word are ignored, as the ban ignores them",
          LS.spelled_from("light,", ["L", "AY1", "T"], 1) == "ight"
          and LS.letters_of("Don't!") == "dont")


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
    # 117,493). A count, so a change that loses twenty words is seen.
    check(f"at most 95 of the dictionary's words do not line up "
          f"({bad} of {total}, {bad / max(total, 1):.3%})",
          total > 50000 and bad <= 95)
    check("every answer has one start per vowel sound, in order, inside "
          "the word", wrong == 0, str(sample) if wrong else "")
    # The line-up behind those answers, on 5,000 words drawn by seed: one
    # entry for each letter in order, and the sounds taken in order with
    # none spelled twice.
    # REPINNED 2026-11-27: ~~each letter spelling 0, 1 or 2 sounds~~. A
    # letter may now spell the sounds of its own name, and the longest name
    # (w) has seven.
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
                or any(not 0 <= count <= 7 for _, _, count in rows)
                or any(count > 2 and tuple(
                    p.rstrip("012") for p in phones[first:first + count])
                    != LETTER_NAMES.get(word[i]) for i, first, count in rows)
                or any(first < 0 for _, first, _ in rows)
                or any(end > nxt for end, (_, nxt, _) in zip(ends, rows[1:]))
                or ends[-1] > len(phones)):
            broken.append((word, phones, rows))
    check(f"a drawn word's line-up has one entry a letter, in order, and "
          f"takes the sounds in order ({lined} of 5000 drawn words line up)",
          lined > 4500 and not broken, str(broken[:3]) if broken else "")


def test_the_ban_reads_these_endings(reviser):
    print("\n5. the same-spelled-ending ban reads these endings")
    # `latest_stress_from_end` above is this file's own copy of the anchor
    # rule. The ban's key is `Reviser._spelled_rime`; if the two ever parted,
    # sections 1 to 4 would go on passing about a function nothing calls.
    words = sorted({w for w, _want, _why in ENDINGS}
                   | {w for a, b, _same in PAIRS for w in (a, b)})
    apart = [(w, reviser._spelled_rime(w), ending(reviser.lex, w))
             for w in words
             if reviser._spelled_rime(w) != ending(reviser.lex, w)]
    check(f"`Reviser._spelled_rime` gives the declared ending for all "
          f"{len(words)} words of the two tables", not apart, str(apart[:5]))
    off = [(a, b) for a, b, same in PAIRS
           if (reviser._spelled_rime(a) == reviser._spelled_rime(b)) != same]
    check("...and the same one-ending / two-endings answer for every pair",
          not off, str(off))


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


def test_alike(walked, reviser):
    print("\n6. words that end alike and sound alike are cut alike")
    # THE RULE. Two words with the same sounds from the stressed vowel on,
    # ending in the same letters, start that vowel at the same letter. It is
    # broken honestly only when the letters spell one sound in one word and
    # two in the other; every such row is declared in ALIKE with its reason.
    groups = {}
    keyed = 0
    for word, (phones, bare, starts, _stress) in walked.items():
        vowels = [n for n, p in enumerate(phones) if LS.is_vowel_sound(p)]
        if not vowels:
            continue
        k = latest_stress_from_end(phones)
        # a word that does not line up has the ban's own fallback key
        key = (reviser._spelled_rime(word) if starts is None
               else word[starts[-k]:])
        groups.setdefault(bare[vowels[-k]:], {}).setdefault(
            key, []).append(word)
        keyed += 1
    found = {}
    for sound, keys in groups.items():
        for short in keys:
            for long_ in keys:
                if len(long_) > len(short) and long_.endswith(short):
                    hits = sorted(w for w in keys[short]
                                  if w.endswith(long_))
                    if hits:
                        found[(" ".join(sound), short, long_)] = (
                            len(hits), hits[:3], keys[long_][:1])
    check(f"the search covers the dictionary ({keyed} words in "
          f"{len(groups)} groups of one sound)",
          keyed > 100000 and len(groups) > 20000)
    same_set(f"the rows that break the rule are the {len(ALIKE)} declared "
             f"ones (found {len(found)}, covering "
             f"{sum(v[0] for v in found.values())} words)", found, ALIKE)
    off = sorted((k, found[k][0], ALIKE[k][0]) for k in found
                 if k in ALIKE and found[k][0] != ALIKE[k][0])
    check("...each with the declared number of words", not off, str(off))
    # The key above is this file's own. The ban's is `Reviser._spelled_rime`;
    # on 2,000 words drawn by seed the two must be one.
    import random
    drawn = random.Random(20261127).sample(sorted(walked), 2000)
    apart = []
    for word in drawn:
        phones, _bare, starts, _stress = walked[word]
        if starts is None or not any(LS.is_vowel_sound(p) for p in phones):
            continue
        mine = word[starts[-latest_stress_from_end(phones)]:]
        if reviser._spelled_rime(word) != mine:
            apart.append((word, reviser._spelled_rime(word), mine))
    check("the ban's key is this section's key on 2,000 drawn words",
          not apart, str(apart[:5]))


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
    # broken at a STRESSED vowel of the longer word is declared by name,
    # since that is the vowel the ban cuts at; a row broken only at
    # unstressed vowels is counted under a ceiling, which is weaker (one
    # fixed and one newly broken would pass) and is said to be.
    pre_n = join_n = pre_weak = join_weak = 0
    pre_bad, join_bad = {}, {}
    for longer, (_p, bare, starts, stress) in walked.items():
        if starts is None:
            continue
        for cut in range(2, len(longer)):
            first = walked.get(longer[:cut])
            if first is None:
                continue
            if first[2] and bare[:len(first[1])] == first[1]:
                pre_n += 1
                got = starts[:len(first[2])]
                if got != first[2]:
                    if any(g != x and s for g, x, s
                           in zip(got, first[2], stress)):
                        pre_bad[(longer[:cut], longer)] = (first[2], got)
                    else:
                        pre_weak += 1
            second = walked.get(longer[cut:])
            if (second is None or len(longer) - cut < 2 or not second[2]
                    or first[1] + second[1] != bare):
                continue
            join_n += 1
            want = [cut + at for at in second[2]]
            got = starts[-len(want):]
            if got != want:
                if any(g != x and s for g, x, s
                       in zip(got, want, stress[-len(want):])):
                    join_bad[(longer[:cut], longer[cut:])] = (want, got)
                else:
                    join_weak += 1
    check(f"the two rules cover the dictionary ({pre_n} words that start "
          f"with a shorter word, {join_n} that are two words in a row)",
          pre_n > 100000 and join_n > 20000)
    same_set(f"at the start: the rows broken at a stressed vowel are the "
             f"{len(PREFIX)} declared ones (found {len(pre_bad)})",
             pre_bad, PREFIX)
    same_set(f"at the end: the rows broken at a stressed vowel are the "
             f"{len(JOINED)} declared ones (found {len(join_bad)})",
             join_bad, JOINED)
    check(f"at the start: at most 40 more rows are broken only at an "
          f"unstressed vowel (found {pre_weak}; a ceiling, not a list)",
          pre_weak <= 40)
    check(f"at the end: at most 42 more rows are broken only at an "
          f"unstressed vowel (found {join_weak}; a ceiling, not a list)",
          join_weak <= 42)


def test_letter_names(walked):
    print("\n8. a word said as its letters' names")
    # Every dictionary word of two letters or more whose sounds are its
    # letters' names in order. Where each vowel must start is worked out
    # here from LETTER_NAMES alone: at the letter whose name holds it.
    rows = []
    for word, (_phones, bare, starts, _stress) in walked.items():
        if len(word) < 2 or any(ch not in LETTER_NAMES for ch in word):
            continue
        if tuple(p for ch in word for p in LETTER_NAMES[ch]) != bare:
            continue
        want = [at for at, ch in enumerate(word)
                for p in LETTER_NAMES[ch] if p in NAME_VOWELS]
        rows.append((word, starts, want))
    check(f"the dictionary has the 203 such words this was declared on "
          f"(found {len(rows)})", len(rows) == 203)
    off = [(w, got, want) for w, got, want in rows if got != want]
    check(f"each starts every vowel at the letter whose name holds it "
          f"({len(rows) - len(off)} of {len(rows)})", rows and not off,
          str(off[:6]))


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
    same_set(f"the names in Mc that do not line up are the "
             f"{len(MC_UNREAD)} declared (found {len(unread)})",
             unread, MC_UNREAD, show=6)


def test_two_letters_one_vowel(lex, walked):
    print("\n10. two vowel letters that spell one vowel are cut at the first")
    for word, want, why in PAIR_ENDINGS:
        got = ending(lex, word)
        check(f"{word} -> {want}" + (f"  ({why})" if why else ""),
              got == want, f"got {got!r}" if got != want else "")
    for word, (gives, should, _why) in KEPT_WRONG.items():
        got = ending(lex, word)
        check(f"{word} still gives {gives}; it should give {should}, and is "
              f"left on purpose", got == gives,
              f"got {got!r}" if got != gives else "")
    # THE RULE. Where two letters of ONE_VOWEL hold exactly one vowel sound
    # between them, and it is one of the pair's sounds, that sound starts at
    # the pair's first letter. Asked of every dictionary word and of every
    # vowel in it, stressed or not (`monday` as well as `quay`). The rows
    # that start it at the second letter are declared by name.
    covered = 0
    found = {}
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
            if starts[here[0]] != at:
                found[(word, word[at:at + 2])] = " ".join(phones)
    check(f"the dictionary has the 118 such pairs this was declared on "
          f"(found {covered})", covered == 118)
    same_set(f"the pairs that start their vowel at the second letter are "
             f"the {len(SECOND_LETTER)} declared ones (found {len(found)})",
             found, SECOND_LETTER)


def main():
    from quality.revise import Reviser
    lex = Lexicon()
    reviser = Reviser(lex=lex)
    walked = walk(lex)
    test_declared_endings(lex)
    test_earliest_letter()
    test_refusals()
    test_whole_dictionary(lex, walked)
    test_the_ban_reads_these_endings(reviser)
    test_alike(walked, reviser)
    test_inside_a_longer_word(walked)
    test_letter_names(walked)
    test_mc(walked)
    test_two_letters_one_vowel(lex, walked)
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
