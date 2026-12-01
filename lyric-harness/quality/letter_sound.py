#!/usr/bin/env python3
"""Which letters of a word spell which of its sounds.

WHY THIS EXISTS (bug hunt finding 17, 2026-11-21). The same-spelled-ending
ban compares the spelling of two words from the vowel their rhyme starts on.
Finding the letter that
vowel starts at was done by counting groups of vowel LETTERS from the end and
taking that count to be the number of vowel SOUNDS. The two disagree in three
ordinary cases, and each one moved the comparison to the wrong stretch:

  * a silent `e` inside the word: `nicely` has three letter groups and two
    vowel sounds, so its ending was read as `ely`, not `icely`;
  * one letter group spelling two sounds: `create` was read as `eate`;
  * a vowel letter spelling a consonant: `queen` was read as `ueen`.

This module lines the letters up with the sounds instead, and answers one
question: at which letter does each vowel sound of the word start.

HOW. Dynamic programming over (letters, sounds). A letter spells no sound,
one sound or two; each choice has a cost from the small tables below, and the
cheapest whole reading wins. Between two readings of equal cost the one that
puts each sound on the EARLIER letter wins, so a vowel sound starts at the
first letter of the group that spells it (`queen` is `een`, not `en`). A
dictionary reading is never second-guessed: the sounds are given, and only
their letters are found.

Every cost is a whole number, so two readings tie exactly or not at all.

A word whose cheapest reading is implausible (an abbreviation said as its
letters' names or read as its full word, a numeral spelled in sounds) returns
None, and the caller falls back: to the old form, or, for a word said as its
letters' names, to a key of the word's own (below).

WHERE THE TABLES COME FROM. Every table and every cost below was SET BY
JUDGEMENT, not derived from data: written by reading the dictionary's own
entries, then changed until the checks in `quality/test_letter_sound.py`
came out as they stand. Those checks need no judge (words that end alike and
sound alike are cut alike; a word inside a longer word keeps its vowels on
its own letters; a name in Mc keeps the inner word's cut), and each lists by
name the words that still break it, with the reason. They are the only
evidence for the tables. A table entry that no check reaches is a guess.

REVISED 2026-11-27. Before, any vowel letter could spell any vowel sound at
no cost, so a vowel sound sat on the first letter of a run of vowel letters
even when that letter could not spell it: `takeover` was cut at `eover`,
`buyout` at `yout`, `built` at `uilt`. The two vowel tables below say what a
vowel letter does spell. Measured on the dictionary's 117,493 words: those
that do not line up went from 835 to 354, and the words the first check
flags from 416 to 75, not counting the 177 that the owner's two decisions
below bring.

REVISED AGAIN 2026-11-27, after review. The revision above read the first
letter of a two-letter vowel as silent wherever that letter, alone, does not
spell the sound, and so cut seventeen words one letter late: `quay` at `y`,
`caesar` at `esar`, `lingerie` at `e`. Review read the moved words one by
one and found them. PAIR_SOUNDS and FINAL_PAIR_SOUNDS below name the pairs
that spell one vowel. Measured on the dictionary: 100 words start a vowel
one letter earlier (65 of them at the vowel the ending is cut at, 35 at an
unstressed one, as in `monday`), and no other word moves. The first check
flags one word more for it: `goette` against `joette`, each cut right. Three
of the seventeen stay wrong on purpose and are declared by name in section
10 of the test file: `yeoman`, `seoul`, `yeah`. That section is the one part
of the evidence that was judged word by word.

TWO DECISIONS OF THE OWNER, 2026-11-27. The rhyming pairs each choice would
stop or allow were put to him that day. Both are about the ending, so both
live in `spelled_from`; `align` and `vowel_starts` say what they said
without them.

  * A word said as its letters' names has no ending here (`tv`, `fbi`). No
    letter is lined up with its own name, so almost all of these words do
    not line up; `spelled_from` gives the rest no ending either (`aol`,
    `eu`, `iou`). 214 dictionary words, section 8 of the test file. The
    ban's key for each is `letters_key(word)`, a mark that holds a space
    and then the word's letters (`Reviser._spelled_rime`), which no other
    word shares: a pair with such a word is never refused. ~~The ban's key for each is the old form's~~
    was his first answer; shown that it left `fbi` and `alibi` one ending,
    he chose "Never refuse these pairs" the same evening.
  * A silent u belongs to the ending (`guide` and `side`, `buy` and `my`
    stay two endings). Where the letter before the ending's vowel is a u
    that spells no sound and follows a consonant letter, the ending starts
    at the u. 291 dictionary words, section 11 of the test file.

Run the checks:  python3 quality/test_letter_sound.py
"""

import unicodedata

VOWEL_LETTERS = frozenset("aeiouy")

#: Vowel letter -> the vowel sounds it spells, wherever it stands. Any other
#: vowel sound costs ODD_VOWEL on that letter, so the sound goes to a letter
#: beside it that does spell it (`built`: the i, not the u).
#: Set by judgement, not derived from data; checked by sections 6 and 7 of
#: the test file.
VOWEL_LETTER_SOUNDS = {
    "a": {"AH", "AE", "AA", "EY", "AO", "ER", "EH", "IH", "EA", "AY", "AW"},
    "e": {"EH", "ER", "AH", "IH", "IY", "EY", "UW", "EA", "IA", "AY", "OY",
          "AA", "UH", "UA"},
    "i": {"IH", "IY", "AY", "AH", "ER", "IA", "EH"},
    "o": {"OW", "AA", "AH", "AO", "ER", "AW", "UW", "UH", "OY", "IH", "UA"},
    "u": {"AH", "UW", "ER", "UH", "UA"},
    "y": {"IY", "AY", "IH", "AH", "ER", "IA"},
}
ODD_VOWEL = 4           # set by judgement, as every cost in this file is

#: Vowel letter -> the vowel sounds it spells when the next letter is a vowel
#: letter too (grEAt, bOAt, plAY). Narrower than the table above: any other
#: vowel sound costs ODD_FIRST there, so in `takeover` the e is silent and
#: the o has the sound. What the narrowing costs is declared in the test
#: file: an e before u no longer takes the sound of `up` (right for the
#: compounds in -up, wrong for a few French names in -eu-), and a y before a
#: vowel letter takes only the sound of `my` (right for `payee`).
#: Set by judgement, not derived from data; checked by sections 6 and 7.
FIRST_OF_GROUP_SOUNDS = {
    "a": {"AA", "AH", "AE", "EH", "EY", "EA", "AY", "IH", "AW", "AO", "ER"},
    "e": {"IY", "EH", "IA", "ER", "EY", "IH", "AA", "EA", "AY", "OY", "UW",
          "UH", "UA"},
    "i": {"IY", "AY", "IA", "IH", "AH", "EH", "ER"},
    "o": {"OW", "AO", "UW", "AH", "OY", "UH", "UA", "AW", "ER", "AA"},
    "u": {"UW", "UH", "UA"},
    "y": {"AY"},
}
ODD_FIRST = 4

#: Two vowel letters -> the vowel sounds the PAIR spells although its first
#: letter, read alone, does not (cAEsar, phOEbe, quAY). Where the pair starts
#: its run of vowel letters, the first letter takes the sound at no cost and
#: the second is silent at no cost, so the pair is cut at its first letter.
#: Without this the first letter was read as silent and the cut fell on the
#: second (`caesar` at `esar`, `quay` at `y`).
#: Set by judgement, not derived from data; checked by section 10 of the test
#: file. Not here, and declared there: `eo` and `ea`, which spell one vowel in
#: `yeoman`, `seoul`, `yeah`, `macleod` and `mcleod` but are far more often
#: two letters of two words, or a marked consonant and a vowel (`homeowner`,
#: `takeout`, `george`, `pineapple`); and `ia`, which spells the vowel of
#: `kardashian` but where the i marks the consonant before it (`giaimo`,
#: `maciag`) would be cut wrong; and `ie`, which spells the vowel of `lieu`,
#: `adieu` and `richelieu` but would cut `maciejewski` at the i of its `ci`.
PAIR_SOUNDS = {
    "ae": {"IY"},
    "oe": {"IY", "EH"},
    "ay": {"IY"},
    "ai": {"IY"},
    # sIOux: over every reading in the dictionary, `io` moves rioux and
    # sioux, each to the ending its sound starts at, and nothing else.
    "io": {"UW"},
}

#: The same, for a pair that is the word's last two letters only (lingerIE).
#: Earlier in a word the i of `ie` is more often a mark on the consonant
#: before it and the e the vowel (`sieja`).
FINAL_PAIR_SOUNDS = {
    "ie": {"EY"},
}

#: Letter -> the sounds of its name, said aloud. Used by `said_as_letters`
#: alone: no letter is ever lined up with its name.
#: Checked by section 8 of the test file, which holds its own copy.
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
#: What the second letter of `mc` costs when it spells the vowel no letter
#: of Mc spells, alone or with the k sound after it. Checked by section 9.
MC_VOWEL = 2

#: Consonant letter -> the consonant sounds it can spell on its own.
#: Set by judgement, not derived from data. No check reaches a single entry;
#: section 4's count of words that do not line up is what a wrong one moves.
CONSONANT_SOUNDS = {
    "b": {"B"},
    "c": {"K", "S", "CH", "SH"},
    "d": {"D", "T", "JH"},
    "f": {"F", "V"},
    "g": {"G", "JH", "ZH", "F"},
    "h": {"HH", "F"},
    "j": {"JH", "Y", "HH", "ZH"},
    "k": {"K"},
    "l": {"L"},
    "m": {"M"},
    "n": {"N", "NG"},
    "p": {"P", "F"},
    "q": {"K"},
    "r": {"R"},
    "s": {"S", "Z", "SH", "ZH"},
    "t": {"T", "CH", "SH", "TH", "DH", "D"},
    "v": {"V", "F"},
    "w": {"W", "V"},
    "x": {"Z", "K", "SH", "ZH"},
    "z": {"Z", "S", "ZH"},
}

#: Vowel letter -> the consonant sounds it can spell (`queen`, `onion`, `yes`),
#: with the cost. Set by judgement, not derived from data.
VOWEL_LETTER_GLIDES = {
    "u": {"W": 0},
    "y": {"Y": 0},
    "i": {"Y": 4},
    "o": {"W": 20},
    "e": {"Y": 20},
}

#: Letter -> the pairs of sounds it can spell at once, with the cost.
#: A vowel sound is written `V` here; a syllabic consonant is a weak vowel
#: followed by the consonant itself (`rhythm`, `bottle`, `didn't`).
#: Set by judgement, not derived from data.
TWO_SOUNDS = {
    "x": {("K", "S"): 0, ("G", "Z"): 0, ("K", "SH"): 5, ("G", "ZH"): 5},
    "u": {("Y", "V"): 3, ("V", "W"): 5},
    "e": {("Y", "V"): 3},
    "o": {("W", "V"): 10},
    "l": {("V", "L"): 8},
    "m": {("V", "M"): 8},
    "n": {("V", "N"): 8, ("N", "Y"): 5},
    "r": {("V", "R"): 8},
    "z": {("T", "S"): 0},
}

# The three numbers below, like every cost in `_silent_cost`, were set by
# judgement and not derived from data.
MISMATCH = 40           # a letter standing for a sound it cannot spell
NO_LETTER = 50          # a sound no letter stands for
#: Above this cost per letter the reading is not trusted.
MAX_COST_PER_LETTER = 7.5


def is_vowel_sound(phone):
    """A vowel sound carries its stress digit; a consonant carries none."""
    return phone[-1:].isdigit()


def letters_of(word):
    """The word's letters, lower case, with everything else dropped.

    A letter carrying a mark counts as its plain letter: the spelling is
    read under Unicode's canonical decomposition with the combining marks
    (General_Category Mn) removed, as the reader reads it
    (`lyric_harness.MARKED_LETTER_RULE`), so tr\u00e8s ends as tres does."""
    return "".join(c for c in unicodedata.normalize("NFD", str(word).lower())
                   if c.isalpha() and unicodedata.category(c) != "Mn")


def _pair_at(w, i):
    """The sounds the two letters at `i` spell together, if they are a listed
    pair that starts its run of vowel letters; else nothing.

    A u after q or g is taken as part of the consonant (quAY), and so is a
    y that begins the word (yAEger). A pair inside a longer run is left to
    the ordinary reading: in `gooey` the second o belongs to the first, and
    `oe` is not a pair there."""
    if i and w[i - 1] in VOWEL_LETTERS and not (
            (w[i - 1] == "u" and i >= 2 and w[i - 2] in ("g", "q"))
            or (w[i - 1] == "y" and i == 1)):
        return ()
    pair = w[i:i + 2]
    if i + 2 == len(w) and pair in FINAL_PAIR_SOUNDS:
        return FINAL_PAIR_SOUNDS[pair]
    return PAIR_SOUNDS.get(pair, ())


def _silent_cost(w, i, before=None, after=None):
    """What it costs for letter `i` of `w` to spell no sound.

    `before` is the sound placed last and `after` the sound to be placed
    next, None at either end. Every number here was set by judgement."""
    ch = w[i]
    prev = w[i - 1] if i else ""
    nxt = w[i + 1] if i + 1 < len(w) else ""
    if ch in VOWEL_LETTERS:
        if (i and before is not None and is_vowel_sound(before)
                and before.rstrip("012") in _pair_at(w, i - 1)):
            # The second letter of a pair that has just spelled its sound
            # (caEsar): it belongs to the pair, so it must not be the cheaper
            # home of the NEXT vowel (archaEology is cut at `ology`).
            return 0
        if prev in VOWEL_LETTERS:
            return 3              # a later letter of a group: grEAt
        if (ch == "u" and prev in ("g", "q") and nxt in VOWEL_LETTERS
                and after not in ("Y", "W")):
            # gUess, gUide. Not when the next sound is the one the u itself
            # spells: in arGUe the u is that sound and the e is the silent one.
            return 1
        if ch == "e":
            return 5              # nicEly, placE
        if nxt in VOWEL_LETTERS:
            return 6              # the first letter of a group
        return 10
    if ch == prev:
        return 1                  # a doubled consonant
    if ch == "h":
        return 3
    if (ch == "w" and prev in VOWEL_LETTERS and before is not None
            and is_vowel_sound(before)):
        # loW, floWer: the vowel before it holds the w. Not when no vowel has
        # been placed there yet (viEWed: the vowel is still to come, and it
        # belongs to the e before the w, not to the e of -ed).
        return 2
    if ch == "r" and prev in VOWEL_LETTERS:
        return 4                  # hER, where the vowel sound holds the r
    if ch == "g" and nxt in ("h", "n"):
        return 3                  # niGht, siGn
    if ch == "k" and nxt == "n":
        return 2
    if ch == "c" and (nxt == "k" or prev == "s"):
        return 2
    if ch == "d" and nxt == "g":
        return 2
    return 10


def _one_cost(ch, phone, first_of_group=False, pair=()):
    """What it costs for letter `ch` to spell the single sound `phone`.

    `first_of_group`: the letter after `ch` is a vowel letter. `pair`: the
    sounds `ch` and that next letter spell together (`_pair_at`)."""
    vowel = is_vowel_sound(phone)
    if ch in VOWEL_LETTERS:
        if vowel:
            bare = phone.rstrip("012")
            if bare in pair:
                return 0
            if bare not in VOWEL_LETTER_SOUNDS[ch]:
                return ODD_VOWEL
            if first_of_group and bare not in FIRST_OF_GROUP_SOUNDS[ch]:
                return ODD_FIRST
            return 0
        return VOWEL_LETTER_GLIDES.get(ch, {}).get(phone, MISMATCH)
    if vowel:
        # `r` alone can stand for the vowel of fiRe; no other consonant can.
        return 10 if ch == "r" and phone[:2] == "ER" else MISMATCH
    return 0 if phone in CONSONANT_SOUNDS.get(ch, ()) else MISMATCH


def _two_cost(ch, first, second):
    """What it costs for letter `ch` to spell two sounds at once, or None."""
    shape = ("V" if is_vowel_sound(first) else first,
             "V" if is_vowel_sound(second) else second)
    return TWO_SOUNDS.get(ch, {}).get(shape)


def align(word, phones):
    """-> [(letter index, first sound index, sounds spelled)] or None.

    One entry per letter of `letters_of(word)`, in order. `sounds spelled` is
    0, 1 or 2. None when the word has no letters or no sounds, or when the
    cheapest reading costs more than `MAX_COST_PER_LETTER` a letter.
    """
    w = letters_of(word)
    phones = list(phones or ())
    n, m = len(w), len(phones)
    if not n or not m:
        return None
    # A state's score is (cost, the letter index of every sound placed so
    # far, added up). Tuples compare cost first, so the second number only
    # ever breaks a tie, and it breaks it toward the earlier letter.
    best = [[None] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    best[0][0] = (0, 0)

    def offer(i, j, score, came_from):
        if best[i][j] is None or score < best[i][j]:
            best[i][j] = score
            back[i][j] = came_from

    for i in range(n + 1):
        for j in range(m + 1):
            here = best[i][j]
            if here is None:
                continue
            cost, where = here
            if j < m:
                # a sound with no letter of its own
                offer(i, j + 1, (cost + NO_LETTER, where + i), (i, j, None))
            if i == n:
                continue
            ch = w[i]
            offer(i + 1, j,
                  (cost + _silent_cost(w, i, phones[j - 1] if j else None,
                                       phones[j] if j < m else None), where),
                  (i, j, 0))
            if j < m:
                offer(i + 1, j + 1,
                      (cost + _one_cost(ch, phones[j], i + 1 < n
                                        and w[i + 1] in VOWEL_LETTERS,
                                        _pair_at(w, i)),
                       where + i), (i, j, 1))
            if j + 1 < m:
                two = _two_cost(ch, phones[j], phones[j + 1])
                if two is not None:
                    offer(i + 1, j + 2, (cost + two, where + 2 * i),
                          (i, j, 2))
            if (i == 1 and w[:2] == "mc" and j < m
                    and is_vowel_sound(phones[j])):
                # The vowel of Mc, which no letter spells: the c takes it,
                # alone (the next c or k has the k sound) or with that sound.
                offer(i + 1, j + 1, (cost + MC_VOWEL, where + i), (i, j, 1))
                if j + 1 < m and phones[j + 1] == "K":
                    offer(i + 1, j + 2, (cost + MC_VOWEL, where + 2 * i),
                          (i, j, 2))
    if best[n][m] is None or best[n][m][0] > MAX_COST_PER_LETTER * n:
        return None
    out, i, j = [], n, m
    while (i, j) != (0, 0):
        pi, pj, k = back[i][j]
        if k is not None:
            out.append((pi, pj, k))
        i, j = pi, pj
    out.reverse()
    return out


def vowel_starts(word, phones):
    """-> the letter index each vowel sound starts at, in order, or None.

    One entry per vowel sound of `phones`. None when the word does not line
    up, or when some vowel sound has no letter of its own.
    """
    return _starts(align(word, phones), phones)


def _starts(rows, phones):
    """`vowel_starts`, from a line-up already made."""
    if rows is None:
        return None
    start = {}
    for letter, first, count in rows:
        for j in range(first, first + count):
            start.setdefault(j, letter)
    out = []
    for j, phone in enumerate(phones):
        if not is_vowel_sound(phone):
            continue
        if j not in start:
            return None
        out.append(start[j])
    return out


#: What the same-spelled-ending key of a word said as its letters' names
#: starts with (`letters_key`). It holds a space. No spelling holds one, and
#: every other key is cut from a spelling, so no other word's key can equal
#: such a key, in any letter case.
LETTERS_KEY_MARK = "letters "


def letters_key(word):
    """The same-spelled-ending key of a word said as its letters' names:
    the mark and then its letters (`fbi` -> 'letters fbi'). A key of the
    word's own, so the ban never joins it to another word."""
    return LETTERS_KEY_MARK + letters_of(word)


def is_letters_key(key):
    """Whether a same-spelled-ending key is one `letters_key` made."""
    return isinstance(key, str) and key.startswith(LETTERS_KEY_MARK)


def said_as_letters(word, phones):
    """Whether the word is said as its letters' names in order (`tv`, `aol`),
    alone or before a plural s (`tvs`). A one-letter word is not."""
    w = letters_of(word)
    bare = tuple(p.rstrip("012") for p in phones or ())

    def names(letters):
        out = []
        for ch in letters:
            if ch not in LETTER_NAMES:
                return None
            out.extend(LETTER_NAMES[ch])
        return tuple(out)

    if len(w) < 2:
        return False
    if names(w) == bare:
        return True
    return (len(w) > 2 and w[-1] == "s" and bare[-1:] in (("Z",), ("S",))
            and names(w[:-1]) == bare[:-1])


def spelled_from(word, phones, vowel_from_end):
    """-> the letters of `word` from one of its vowel sounds to the end.

    `vowel_from_end` counts vowel SOUNDS from the end, 1 for the last. None
    when the word does not line up, so the caller can fall back.

    TWO DECISIONS OF THE OWNER, 2026-11-27, both about the ending and neither
    about the line-up (`align` and `vowel_starts` are not changed by them).

    A word said as its letters' names has no ending: None, as for a word
    that does not line up. The ban asks `said_as_letters` first and gives
    such a word a key of its own, so no pair with it is refused. Almost all
    of them do not line up anyway (`tv`); the few that happen to (`aol`,
    `eu`, `iou`, `url`) would otherwise end in their last letter and meet
    every word that ends in it.

    A silent u belongs to the ending. Where the letter before that vowel is
    a u that spells no sound, and the letter before the u is a consonant
    letter, the ending starts at the u: `guide` is `uide`, `buy` is `uy`,
    `built` is `uilt`, `bouquet` is `uet`. So `guide` and `side`, `buy` and
    `my` stay two spelled endings, as they were before finding 17 was fixed.
    A u that is said is no part of this (`queen` is `een`: its u is the w
    sound), and neither is a u after a vowel letter (`louise` is `ise`). The
    vowel of `guide` still starts at its i.
    """
    phones = list(phones or ())
    if said_as_letters(word, phones):
        return None
    rows = align(word, phones)
    starts = _starts(rows, phones)
    if not starts:
        return None
    k = max(1, int(vowel_from_end))
    if k > len(starts):
        k = len(starts)
    w = letters_of(word)
    at = starts[-k]
    if (at >= 2 and w[at - 1] == "u" and rows[at - 1][2] == 0
            and w[at - 2] not in VOWEL_LETTERS):
        at -= 1
    return w[at:]
