#!/usr/bin/env python3
"""Fixture blueprints whose words are drawn, never written.

The owner's ruling of 1 Dec 2026 covers the written fixture songs under this
directory: no writing in a test or its sample data, whoever wrote it. A test
that needs a bar-grid blueprint gets one here. The STRUCTURE is carried as
numbers (sections, meters, bars, where each line sits, how many syllables it
holds); every WORD is a seeded draw from the song corpus through
`quality/corpus_lines.py`, so no line here was written by anyone for this
project and a new seed gives a new song of the same shape.

What a drawn line is held to, so the numbers a test pins do not move:
  - its syllables, by the dictionary, equal the count the structure names;
  - every word of it has exactly ONE dictionary reading, so the count and the
    stresses are the same whether a reader takes the first reading or all;
  - it is printed as its words alone, lower case, with no punctuation.

The blueprints run none of the code a test is testing: a line is chosen on
the staged dictionary alone. The drawn drafts at the end of the file are the
one exception, and say so where they stand: they are chosen by a control run
of the engine, and what that choice guarantees is a premise of their tests.

Run: python3 -m quality.fixtures.drawn_blueprints [song|moonlight] [--seed N]
"""
import functools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from quality import corpus_lines as CL  # noqa: E402

_SEVEN_EIGHT = {"beats": 7, "unit": 8, "groups": [3, 2, 2]}
_FOUR_FOUR = {"beats": 4, "unit": 4, "groups": [2, 2]}

#: The bar-grid song: seven sections over sixteen bars, one line to a bar.
#: Each section is (name, meter, syllables of each line). A tuple of counts
#: is ONE line made of that many drawn lines set end to end: no corpus pool
#: of 16-syllable lines spans enough files to draw from, and two lines of 8
#: do. `UNREAD` is a line of six one-syllable words with a string no
#: dictionary reads set before its last word; `RETURN` repeats the named
#: section word for word.
UNREAD = "unread"
SONG = (
    ("verse1", _SEVEN_EIGHT, (9, 8, 8, 8)),
    ("pre", _FOUR_FOUR, (7,)),
    ("chorus", _FOUR_FOUR, ((8, 8), (8, 8))),
    ("verse2", _SEVEN_EIGHT, (8, 8, 8, 8)),
    ("bridge", _FOUR_FOUR, (UNREAD, 8)),
    ("chorus2", _FOUR_FOUR, ("chorus",)),
    ("outro", _FOUR_FOUR, (8,)),
)

#: The function song: three verses, a chorus that returns twice word for
#: word and holds the declared hook as its first line, and a bridge, all in
#: 4/4. Each section is (name, meter, syllables of each line, function). No
#: corpus pool of 12-syllable lines spans enough files either, so that line
#: is two of 6.
MOONLIGHT = (
    ("verse1", _FOUR_FOUR, (10, 10, (6, 6), 10), "verse"),
    ("chorus1", _FOUR_FOUR, ((8, 8), (8, 8)), "chorus"),
    ("verse2", _FOUR_FOUR, (10, 10, 10, 10), "verse"),
    ("chorus2", _FOUR_FOUR, ("chorus1",), "chorus"),
    ("bridge", _FOUR_FOUR, (8, 8), "bridge"),
    ("verse3", _FOUR_FOUR, (11, 10, 10, 10), "verse"),
    ("chorus3", _FOUR_FOUR, ("chorus1",), "chorus"),
)

#: The fewest primary stresses in a drawn line of eight syllables or more.
#: Two halves of a chorus line then carry four, more than the two heads a
#: 4/4 bar grouped (2, 2) has.
MIN_PRIMARY = 2


@functools.lru_cache(maxsize=1)
def _many_readings():
    """-> the words `cmudict.dict` lists more than one reading for."""
    out = set()
    with open(os.path.join(ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) >= 2 and re.search(r"\(\d+\)$", parts[0]):
                out.add(re.sub(r"\(\d+\)$", "", parts[0]).lower())
    return frozenset(out)


def primary_stresses(line):
    """-> the primary-stressed syllables of a line the dictionary reads."""
    return sum(1 for w in CL.words_of(line)
               for p in CL.cmudict()[w] if p[-1] == "1")


def one_reading(line):
    """True when every word of the line has exactly one dictionary reading."""
    ws = CL.words_of(line)
    return bool(ws) and all(w in CL.cmudict() and w not in _many_readings()
                            for w in ws)


def meter_words(n, stress, tag):
    """Draw distinct words with a single, unambiguous lexical stress pattern."""
    import lyric_harness as lh
    weak = lh.WEAK_ALWAYS_V2 | lh.WEAK_NONFINAL_V2

    def eligible(word):
        return (word.isalpha() and word not in weak and one_reading(word)
                and "".join(p[-1] for p in CL.cmudict()[word]
                            if p[-1].isdigit()) == stress)

    return [row["word"] for row in CL.draw_words(n, tag, where=eligible)]


@functools.lru_cache(maxsize=None)
def _facts(line):
    """-> (syllables, words, primary stresses) of a plain line whose every
    word has one reading, or None for any other line."""
    if not CL.filter_from(plain=True)(line) or not one_reading(line):
        return None
    return (CL.syllables(line), len(CL.words_of(line)),
            primary_stresses(line))


def _where(syllables, words=None, primary=0):
    def keep(line):
        facts = _facts(line)
        return (facts is not None and facts[0] == syllables
                and (words is None or facts[1] == words)
                and facts[2] >= primary)
    return keep


def _bare(line):
    """A drawn line as its words alone: lower case, no punctuation."""
    return " ".join(CL.words_of(line))


def _counts(shape):
    """-> {syllables: how many drawn lines of that length the shape needs}."""
    need = {}
    for _name, _meter, lines, *_function in shape:
        for spec in lines:
            if isinstance(spec, int):
                need[spec] = need.get(spec, 0) + 1
            elif isinstance(spec, tuple):
                for k in spec:
                    need[k] = need.get(k, 0) + 1
    return need


def build(shape, tag, seed_value=None):
    """-> a blueprint dict of `shape`, its words drawn under `tag`.

    Lines of one length come from one draw, so no two of them share a
    source file while files last."""
    drawn = {}
    for k, n in sorted(_counts(shape).items()):
        drawn[k] = [_bare(l) for l in CL.lines(
            n, f"{tag}/{k}", where=_where(
                k, primary=MIN_PRIMARY if k >= 8 else 0),
            seed_value=seed_value)]
    sections, lines, texts, bar = [], [], {}, 1
    for name, meter, specs, *function in shape:
        sections.append({"name": name, "bars": len(specs),
                         "meter": dict(meter, groups=list(meter["groups"])),
                         "start_bar": bar})
        if function:
            sections[-1]["function"] = function[0]
        texts[name] = []
        for spec in specs:
            if spec == UNREAD:
                six = _bare(CL.lines(
                    1, f"{tag}/unread", where=_where(6, words=6),
                    seed_value=seed_value)[0]).split()
                text = " ".join(six[:-1] + [CL.nonword(
                    f"{tag}/unread", seed_value=seed_value, length=9)]
                    + six[-1:])
            elif isinstance(spec, int):
                text = drawn[spec].pop(0)
            elif isinstance(spec, tuple):
                text = " ".join(drawn[k].pop(0) for k in spec)
            else:
                text = None
            if text is None:
                # a section that returns another, word for word
                for back in texts[spec]:
                    texts[name].append(back)
                sections[-1]["bars"] = len(texts[spec])
                continue
            texts[name].append(text)
        for text in texts[name]:
            lines.append({"text": text, "bar": bar, "beat": 1,
                          "duration": meter["beats"], "section": name})
            bar += 1
    return {"_note": "Drawn fixture: the structure is declared in "
                     "quality/fixtures/drawn_blueprints.py and every word is "
                     "a seeded draw from the song corpus "
                     f"(LYRIC_DRAW_SEED={CL.seed() if seed_value is None else int(seed_value)}, "
                     f"tag {tag}). Not a song.",
            "sections": sections, "lines": lines}


def song(seed_value=None):
    """The bar-grid song: 4/4 bars that overflow at two slots a pulse, 7/8
    bars that do not, a chorus that returns word for word, and one string no
    dictionary reads in the bridge."""
    return build(SONG, "drawn-blueprint/song", seed_value)


def moonlight(seed_value=None):
    """The function song: declared verse, chorus and bridge sections, three
    chorus instances alike word for word, the chorus's first line declared
    as the hook and found nowhere else, and a title of two drawn words that
    the hook does not hold."""
    bp = build(MOONLIGHT, "drawn-blueprint/moonlight", seed_value)
    hook = next(l["text"] for l in bp["lines"] if l["section"] == "chorus1")
    need = hook.split()
    for line in bp["lines"]:
        have = line["text"].split()
        if not line["section"].startswith("chorus") and any(
                have[i:i + len(need)] == need
                for i in range(len(have) - len(need) + 1)):
            raise ValueError(
                f"the hook's words stand outside the chorus, in "
                f"{line['section']} (LYRIC_DRAW_SEED="
                f"{CL.seed() if seed_value is None else int(seed_value)})")
    used = {w for l in bp["lines"] for w in CL.words_of(l["text"])}
    title = [d["word"] for d in CL.draw_words(
        2, "drawn-blueprint/moonlight/title",
        where=lambda w: w not in used, seed_value=seed_value)]
    note = bp.pop("_note")
    return {"_note": note, "title": " ".join(title), "hooks": [hook], **bp}


#: The mandate song: 41 lines, two verses of twelve lines at two 4/4 bars a
#: line, two choruses of eight at one bar a line, and a one-bar outro. Its
#: END WORDS carry a web, read off the written fixture it replaces
#: (`mandate_song.txt`) by the dictionary alone and kept here as line
#: numbers, so a test can count from the web rather than from the engine.
#:
#: `MANDATE_FAMILIES`: lines whose end words rhyme, by family. Each member is
#: the lines that end on ONE word, drawn as different lines; two families
#: never share a rhyme.
MANDATE_FAMILIES = {
    "K1": ((1,), (3, 36), (34,)),
    "K2": ((2,), (4, 20), (18,), (40,)),
    "K3": ((6,), (8,)),
    "K4": ((9, 25), (27,)),
    "K5": ((10,), (12,)),
    "A": ((13,), (17,)),
    "B": ((14,), (16, 24), (22,)),
    "C": ((19,), (35,), (15,)),
    "K9": ((21,), (23,)),
    "K10": ((26,), (28,)),
    "K11": ((29,), (31,)),
    "K12": ((30,), (32,)),
}
#: The second chorus's word-for-word returns: line -> the line it repeats.
MANDATE_RETURNS = {33: 13, 37: 17, 38: 18, 39: 19}
#: Lines no other line rhymes with, and the vowel group each joins (None: a
#: vowel run of its own).
MANDATE_LONE = {5: "G3", 7: "G3", 11: "G2", 41: None}
#: Vowel groups: families and lone lines whose end words share their vowels
#: from the last stress on (`CL.end_key(..., "assonance")`) without rhyming.
#: A family named in no group has a vowel run of its own.
MANDATE_VOWELS = {"G1": ("K1", "A", "C", "K9"), "G2": ("K2",), "G3": (),
                  "G4": ("K3", "K10", "K12")}
#: The syllables of every line: past the eight slots a chorus bar holds at
#: two slots a pulse, inside the sixteen of a verse line's two bars.
MANDATE_SYLLABLES = (9, 12)
_MANDATE_SECTIONS = (("verse1", 1, 12, 2), ("chorus", 13, 20, 1),
                     ("verse2", 21, 32, 2), ("chorus2", 33, 40, 1),
                     ("outro", 41, 41, 1))


def _mandate_fits(line):
    facts = _facts(line)
    return (facts is not None
            and MANDATE_SYLLABLES[0] <= facts[0] <= MANDATE_SYLLABLES[1])


@functools.lru_cache(maxsize=1)
def _mandate_pools():
    """-> (end words by rhyme, rhymes by vowel run, source files by end word)
    over the lines a mandate-song line may be."""
    words, rhymes, files = ({}, {}, {})
    for name, lines in CL.collection():
        for line in lines:
            if not _mandate_fits(line):
                continue
            rhyme = CL.end_key(line, "rhyme")
            if rhyme is None:
                continue
            word = CL.words_of(line)[-1]
            words.setdefault(rhyme, set()).add(word)
            rhymes.setdefault(CL.end_key(line, "assonance"), set()).add(rhyme)
            files.setdefault(word, set()).add(name)
    return words, rhymes, files


def mandate_web(seed_value=None):
    """-> {line number: drawn line} for the mandate song's 41 lines, the
    web above held by the dictionary.

    Each family's rhyme is drawn as a line (a file first, then a line) among
    rhymes with words enough for the family, from the floor of files. A
    family that shares a vowel group with one drawn before it, a lone line
    in such a group, a family's lines once its rhyme is drawn, and a second
    line ending on a word already drawn are partner draws: each is drawn
    from the lines its drawn partner leaves, which can span fewer files than
    the floor, so they pass `min_files=1`. A rhyme is drawn only where every
    family of its vowel group still to come keeps a rhyme of its own."""
    words, rhymes, files = _mandate_pools()
    tag = "drawn-blueprint/mandate-song"
    used_rhymes, used_vowels, used_words = set(), set(), set()
    group_vowel, line_of = {}, {}

    def new(line):
        # no drawn line twice: two source lines alike once bare are one line
        return _bare(line) not in {_bare(l) for l in line_of.values()}

    def room(rhyme, members):
        free = words[rhyme] - used_words
        again = [len(m) for m in members if len(m) > 1]
        return len(free) >= len(members) and all(
            any(len(files[w]) >= times for w in free) for times in again)

    def matched(rest, free):
        if not rest:
            return True
        return any(room(r, rest[0]) and matched(rest[1:], free - {r})
                   for r in sorted(free))

    def draw_rhyme(tag_part, members, vowel, later):
        def keep(line):
            if not _mandate_fits(line) or not new(line):
                return False
            rhyme = CL.end_key(line, "rhyme")
            if (rhyme is None or rhyme in used_rhymes
                    or not room(rhyme, members)):
                return False
            run = CL.end_key(line, "assonance")
            if vowel is not None and run != vowel:
                return False
            if vowel is None and run in used_vowels:
                return False
            return matched(later, {r for r in rhymes[run]
                                   if r != rhyme and r not in used_rhymes})
        line = CL.lines(1, f"{tag}/{tag_part}", where=keep,
                        seed_value=seed_value,
                        min_files=1 if vowel is not None else CL.MIN_FILES)[0]
        used_rhymes.add(CL.end_key(line, "rhyme"))
        used_vowels.add(CL.end_key(line, "assonance"))
        return line

    def fill(name, rhyme):
        for member in sorted(MANDATE_FAMILIES[name], key=len, reverse=True):
            first = CL.lines(
                1, f"{tag}/{name}/{member[0]}", seed_value=seed_value,
                min_files=1,
                where=lambda l: (_mandate_fits(l) and new(l)
                                 and CL.end_key(l, "rhyme") == rhyme
                                 and CL.words_of(l)[-1] not in used_words
                                 and len(files[CL.words_of(l)[-1]])
                                 >= len(member)))[0]
            word = CL.words_of(first)[-1]
            used_words.add(word)
            line_of[member[0]] = first
            for again in member[1:]:
                line_of[again] = CL.lines(
                    1, f"{tag}/{name}/{again}", seed_value=seed_value,
                    min_files=1,
                    where=lambda l: (_mandate_fits(l) and new(l)
                                     and CL.words_of(l)[-1] == word))[0]

    lone_of = {}
    for n, group in MANDATE_LONE.items():
        lone_of.setdefault(group, []).append(n)
    for group, names in MANDATE_VOWELS.items():
        vowel = None
        for at, name in enumerate(names):
            later = ([MANDATE_FAMILIES[o] for o in names[at + 1:]]
                     + [((n,),) for n in lone_of.get(group, ())])
            line = draw_rhyme(f"{name}/rhyme", MANDATE_FAMILIES[name], vowel,
                              later)
            vowel = CL.end_key(line, "assonance")
            fill(name, CL.end_key(line, "rhyme"))
        group_vowel[group] = vowel
    grouped = {n for names in MANDATE_VOWELS.values() for n in names}
    for name in MANDATE_FAMILIES:
        if name not in grouped:
            line = draw_rhyme(f"{name}/rhyme", MANDATE_FAMILIES[name], None,
                              [])
            fill(name, CL.end_key(line, "rhyme"))
    for n in sorted(MANDATE_LONE):
        group = MANDATE_LONE[n]
        mates = [((m,),) for m in lone_of.get(group, ())
                 if m != n and m not in line_of] if group else []
        line = draw_rhyme(f"lone/{n}", ((n,),), group_vowel.get(group), mates)
        used_words.add(CL.words_of(line)[-1])
        if group is not None and group_vowel.get(group) is None:
            group_vowel[group] = CL.end_key(line, "assonance")
        line_of[n] = line
    for n, back in MANDATE_RETURNS.items():
        line_of[n] = line_of[back]
    return {n: _bare(line_of[n]) for n in sorted(line_of)}


def mandate_song(seed_value=None):
    """The mandate song: the web above, at the written fixture's places."""
    web = mandate_web(seed_value)
    sections, lines = [], []
    bar = 1
    for name, first, last, bars in _MANDATE_SECTIONS:
        count = last - first + 1
        sections.append({"name": name, "bars": count * bars,
                         "start_bar": bar, "meter": dict(
                             _FOUR_FOUR, groups=list(_FOUR_FOUR["groups"]))})
        for n in range(first, last + 1):
            lines.append({"text": web[n], "bar": bar, "beat": 1,
                          "duration": bars * _FOUR_FOUR["beats"],
                          "section": name})
            bar += bars
    seed = CL.seed() if seed_value is None else int(seed_value)
    return {"_note": "Drawn fixture: the web is declared in "
                     "quality/fixtures/drawn_blueprints.py and every line is "
                     f"a seeded draw from the song corpus (LYRIC_DRAW_SEED="
                     f"{seed}, tag drawn-blueprint/mandate-song). Not a song.",
            "sections": sections, "lines": lines}


# -- drawn drafts chosen by a control run -------------------------------
#
# THE ONE PLACE THIS MODULE RUNS THE ENGINE. Everything above chooses a line
# on the staged dictionary alone. A draft whose test needs the engine to open
# particular lines cannot be chosen that way: whether a drawn rhyme pair
# trips some other ban is the engine's answer, not the dictionary's. So the
# builders below draw candidates and keep the first one the engine's own
# `brief()` reads the way the test needs.
#
# What the choice guarantees is therefore a PREMISE of any test that uses the
# draft, never a result: a test must not assert it and count it as coverage.
# Each candidate passed over is recorded with the reason, and a caller that
# gets no draft must fail with those reasons printed, so a `brief()` that
# stops reporting the flag reds the test instead of emptying it.
#
# The engine is imported inside the functions, so importing this module for
# a blueprint stays as cheap as it was.


def _where_ending_on_a_letter(words="6-9"):
    base = CL.filter_from(words=words, letters=True, is_readable=True)
    return lambda line: base(line) and line[-1].isalpha()


def _reviser(cliches=None, **kw):
    from quality.floor import FloorDeclaration, SlopFloor
    from quality.revise import Reviser
    return Reviser(floor=SlopFloor(FloorDeclaration(
        cliche_pairs=frozenset(cliches or ()))), **kw)


class Draft:
    """A drawn draft and the declared stock-pair list its checks run under."""

    def __init__(self, lines, cliches=None):
        self.lines, self.cliches = list(lines), cliches

    def reviser(self, **kw):
        return _reviser(self.cliches, **kw)


def cliche_drafts(tag, why=None):
    """-> each four-line ABAB draft over two drawn rhyming pairs that the
    engine's own `brief()` flags on exactly L1 and L2 with `CLICHE_PAIR` and
    on nothing else.

    L1/L3 and L2/L4 end on the two pairs, and the declared stock-pair list
    names exactly those two pairs of end words, the way a user would declare
    them. A draft outside the floor's calibrated length is passed over by
    the same test, because there the pair is only a note and no line opens.
    `why` receives one string for each candidate passed over."""
    pairs = CL.draw_pairs(60, tag, "rhyme", _where_ending_on_a_letter("6-9"))
    if why is not None and len(pairs) < 2:
        why.append(f"only {len(pairs)} drawn rhyming pair(s)")
    for j in range(0, len(pairs) - 1, 2):
        (a1, a3), (b2, b4) = pairs[j], pairs[j + 1]
        lines = [a1, b2, a3, b4]
        ends = [CL.words_of(line)[-1] for line in lines]
        if len(set(ends)) < 4:
            if why is not None:
                why.append(f"candidate {j // 2}: end words repeat {ends}")
            continue
        fx = Draft(lines, frozenset((frozenset((ends[0], ends[2])),
                                     frozenset((ends[1], ends[3])))))
        flagged = {b.line_no: sorted(f.code for f in b.findings
                                     if f.severity == "flag")
                   for b in fx.reviser().brief(fx.lines, "ABAB",
                                               include_offers=False)}
        flagged = {n: codes for n, codes in flagged.items() if codes}
        if flagged != {1: ["CLICHE_PAIR"], 2: ["CLICHE_PAIR"]}:
            if why is not None:
                why.append(f"candidate {j // 2}: brief() flagged {flagged}")
            continue
        yield fx


def cliche_draft(tag, met=None, why=None):
    """-> the first `cliche_drafts` candidate `met` accepts (any, when `met`
    is None), else None. Pass a list as `why` to learn why each candidate
    was passed over; a caller given None must fail and print it."""
    why = [] if why is None else why
    for fx in cliche_drafts(tag, why):
        if met is None or met(fx):
            return fx
        why.append("candidate rejected by the caller's own premise")
    return None


def different_vowel(*lines):
    """True when every line's end word has a last stressed vowel the
    dictionary reads and no two of them share it: no pair can rhyme."""
    keys = [CL.end_key(line, "assonance") for line in lines]
    return all(keys) and len({k[:1] for k in keys}) == len(keys)


def _oracle_conflict(R, mandate, lines, ln):
    """The engine's own answer for line `ln` of `lines` under `mandate`:
    its place field reports a joint conflict and offers no word."""
    m = R.mandate(lines, mandate)
    groups = m.partners(ln)
    _, endwords, _, _ = R._matrix(lines)
    ks = [k for k, _ in groups]
    pf = R._place_field(lines, m, ln, None, ks, groups, endwords, [None], None)
    return bool(pf.joint_conflict) and not pf.offered


def conflict_drafts(tag, R, why=None):
    """-> each three-line draft whose line 3 sits in two groups, [1, 3] and
    [2, 3], that no single word can answer.

    By the dictionary alone: three drawn lines whose end words have three
    different last stressed vowels (`different_vowel`), so no two of them
    rhyme. By the engine's own answer: under the mandate [[1, 3], [2, 3]]
    with the default relation RHYME, reviser `R` reports a joint conflict at
    line 3 and offers nothing (`_oracle_conflict`). `why` receives one
    string for each candidate passed over."""
    from quality import schemes as SC
    mandate = SC.mandate([[1, 3], [2, 3]], n_lines=3, default_relation="RHYME")
    drawn = CL.lines(90, tag, _where_ending_on_a_letter("5-9"))
    for j in range(0, len(drawn) - 2, 3):
        d = drawn[j:j + 3]
        if not different_vowel(*d):
            if why is not None:
                why.append(f"candidate {j // 3}: end words share a vowel or "
                           f"one is unread")
        elif not _oracle_conflict(R, mandate, d, 3):
            if why is not None:
                why.append(f"candidate {j // 3}: engine reports no joint "
                           f"conflict, or offers a word")
        else:
            yield d


def text_of(blueprint):
    """-> the blueprint as a draft: a `[section]` header, its lines, and a
    blank line between sections."""
    out, last = [], None
    for line in blueprint["lines"]:
        if line["section"] != last:
            if out:
                out.append("")
            out.append(f"[{line['section']}]")
            last = line["section"]
        out.append(line["text"])
    return "\n".join(out) + "\n"


def write(blueprint, directory, stem):
    """Write `<stem>.blueprint.json` and `<stem>.txt` in `directory`.
    -> (blueprint path, draft path)."""
    bp = os.path.join(directory, f"{stem}.blueprint.json")
    txt = os.path.join(directory, f"{stem}.txt")
    with open(bp, "w", encoding="utf-8") as f:
        json.dump(blueprint, f, indent=2)
        f.write("\n")
    with open(txt, "w", encoding="utf-8") as f:
        f.write(text_of(blueprint))
    return bp, txt


BUILDERS = {"song": song, "moonlight": moonlight,
            "mandate_song": mandate_song}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    seed_value = None
    if "--seed" in argv:
        at = argv.index("--seed")
        seed_value = int(argv[at + 1])
        del argv[at:at + 2]
    name = argv[0] if argv else "song"
    if name not in BUILDERS:
        print(f"unknown blueprint {name!r}; one of {sorted(BUILDERS)}",
              file=sys.stderr)
        return 2
    json.dump(BUILDERS[name](seed_value), sys.stdout, indent=2)
    print()
    return 0


def _never_paired(a, b):
    """True when the song collection's rhyme-pair counts
    (`quality/frequency.py`, eng-song) never pair the two words either way,
    so neither can sit in the other's evidence-gated head."""
    from quality import frequency as FREQ

    def seen(x, y):
        return FREQ.LAYER.conditional("eng-song", x,
                                      scoring=FREQ.UNSEEN).get(y, 0)
    return not seen(a, b) and not seen(b, a)


@functools.lru_cache(maxsize=None)
def _ban_lines(declared=None):
    """-> (first, banned, clean): three drawn lines of eight syllables,
    drawn once a process. `first` and `banned` end on one-syllable rhymes
    spelled alike that begin differently (HOMEOTELEUTON, not RIME_RICHE).
    `clean` is `banned` with its last word replaced by a drawn rhyme of
    `first`'s last word with the same syllable count and one dictionary
    reading, among the 10,000 commonest spoken words (`lex.freq_rank`,
    which keeps out old spellings and surnames), not a lone letter, spelled
    differently, and `_never_paired` with it, so neither ban tier can hold
    the pair."""
    from lyric_harness import Lexicon
    rank = Lexicon().freq_rank
    fits = _where(8)
    if declared is None:
        pairs = CL.draw_pairs(8, "test_verbs/§42 same-spelled pair",
                              "rhyme", where=fits, like_spelling=True)
    else:
        left, right = sorted(declared)
        pairs = [tuple(CL.lines(1, "declared-return/" + end,
                                where=lambda l: fits(l) and CL.words_of(l)[-1] == end,
                                min_files=1)[0] for end in (left, right))]
    for l1, l2 in pairs:
        w1, w2 = CL.words_of(l1), CL.words_of(l2)
        a, b = w1[-1], w2[-1]
        if (CL.initial_onset(a) == CL.initial_onset(b)
                or CL.syllables(a) != 1 or CL.syllables(b) != 1):
            continue
        key = CL.end_key(a, "rhyme")

        def unbanned(w):
            return (len(w) > 1 and rank.get(w, 10_000) < 10_000
                    and one_reading(w)
                    and CL.syllables(w) == 1
                    and CL.spelled_end(w) != CL.spelled_end(a)
                    and CL.end_key(w, "rhyme") == key
                    and _never_paired(a, w))
        try:
            c = CL.draw_words(1, "test_verbs/§42 unbanned partner",
                              where=unbanned, min_files=1)[0]["word"]
        except CL.PoolTooSmall:
            continue
        return " ".join(w1), " ".join(w2), " ".join(w2[:-1] + [c])
    raise AssertionError("§42: no drawn same-spelled pair had an unbanned "
                         "rhyme to stand in for its second word")


#: ~~`DECLARED_CLICHES = frozenset({frozenset(("light", "night"))})`~~
#: REMOVED 2026-12-10: a typed pair. The pair is drawn by `declared_cliches`.
#: How many drawn same-spelled pairs `declared_cliches` tries before it fails
#: by name.
DECLARED_CLICHE_TRIES = 8


@functools.lru_cache(maxsize=1)
def declared_cliches():
    """-> {the drawn pair}: the stock pair a user declares, which the drafts
    built on `_ban_lines(pair)` close their banned lines on, drawn once a
    process. The pair is the end words of a drawn rhyme pair of eight
    syllable lines spelled alike (`like_spelling`), and it is kept only where
    `_ban_lines` can build on it: one syllable each, beginning differently,
    each the end of some eight-syllable line of the collection (`_where(8)`),
    with an unbanned partner for the first. Chosen on the dictionary and the
    collection alone, never on a grade. Fails by name when none of
    `DECLARED_CLICHE_TRIES` pairs fits."""
    passed = []
    for l1, l2 in CL.draw_pairs(DECLARED_CLICHE_TRIES, "declared-cliches",
                                "rhyme", where=_where(8), like_spelling=True):
        pair = frozenset((CL.words_of(l1)[-1], CL.words_of(l2)[-1]))
        try:
            _ban_lines(pair)
        except (AssertionError, CL.PoolTooSmall) as why:
            passed.append((sorted(pair), str(why)[:80]))
            continue
        return frozenset({pair})
    raise AssertionError(f"PREMISE: no drawn same-spelled pair suits "
                         f"_ban_lines: {passed}")


def declared_return():
    """A verbatim pair, a one-word drift, and the clean partner for L2."""
    tag = "declared-return"
    (pair,) = declared_cliches()
    first, banned, clean = _ban_lines(pair)
    line, = CL.lines(1, tag, _where_ending_on_a_letter())
    words = CL.words_of(line)
    line = " ".join(words)
    mid = len(words) // 2
    replacement, = CL.draw_words(1, tag, where=lambda w: w != words[mid])
    words[mid] = replacement["word"]
    return [line, banned, line, first], " ".join(words), clean


def finish_draft(plan):
    """Fill the plan from independent draws. Report every rejected grade."""
    from quality import fit, schemes
    from quality.plan import fill_plan
    from quality.revise import Reviser
    groups = [g.split(",") for g in plan["groups"].split(";") if g]
    repeats = [list(map(int, g.split(","))) for g in plan["returns"].split(";") if g]
    size = plan["total_lines"]
    mandate = schemes.mandate(groups, n_lines=size, returns=repeats,
                              relations=plan["relations"])
    sub = fit.Subdivision(plan["subdivision"], source="plan")
    reviser = Reviser(writing=True)
    rejected = []

    def grade(lines, title):
        bp = fill_plan(dict(plan, title=title), lines)
        found = reviser.inspect(lines, mandate, blueprint=bp, subdivision=sub)
        flags = {f.code for fs in [found["whole"], *found["per_line"].values()]
                 for f in fs if f.severity == "flag"}
        return sorted(flags), found["coverage"]["refused_obligations"]

    stands = _where(8)
    free = CL.lines(24 * size, "finish/free", stands)
    pairs = CL.draw_pairs(24 * len(groups), "finish/groups", where=stands,
                          unlike_spelling=True)
    for attempt in range(24):
        lines = [_bare(l) for l in free[attempt * size:(attempt + 1) * size]]
        for i, group in enumerate(groups):
            if len(group) != 2:
                raise AssertionError("PREMISE: this plan declares two-member groups")
            for place, line in zip(group, pairs[attempt * len(groups) + i]):
                lines[int(place.split(".")[0]) - 1] = _bare(line)
        for source, *copies in repeats:
            for copy in copies:
                lines[copy - 1] = lines[source - 1]
        title = " ".join(lines[plan["hook_slot"] - 1].split()[-3:])
        flags, refusals = grade(lines, title)
        if flags or refusals:
            rejected.append((attempt, flags, refusals))
            continue
        words = set(" ".join(lines).split())
        absent = CL.draw_words(2, "finish/absent", where=lambda w: w not in words)
        fixed = {plan["hook_slot"], *(n for group in repeats for n in group)}
        editable = [n for n in range(1, size + 1) if n not in fixed]
        ambiguous = lines.copy()
        edits = []
        drawn = CL.draw_words(256, "finish/readings",
                              where=lambda w: w in _many_readings())
        for row in drawn:
            word = row["word"]
            if word in words or word in (e[2] for e in edits):
                continue
            n = editable[len(edits)]
            tokens = lines[n - 1].split()
            pos = len(tokens) // 2
            tokens[pos] = word
            changed = " ".join(tokens)
            readings = reviser.lex.cmu_raw_entries.get(word, ())
            counts = [sum(p[-1].isdigit() for p in phones) for phones in readings]
            if len(counts) != 2 or counts[0] <= counts[1]:
                continue
            trial = ambiguous.copy()
            trial[n - 1] = changed
            flags, refusals = grade(trial, title)
            if flags or refusals:
                rejected.append((attempt, n, word, flags, refusals))
                continue
            ambiguous = trial
            edits.append((n, pos, word))
            if len(edits) == 2:
                absent_title = " ".join(w["word"] for w in absent)
                return lines, title, absent_title, ambiguous, edits, mandate
        rejected.append((attempt, "missing two shorter alternate readings", len(edits)))
    raise AssertionError(f"PREMISE: no clean plan fill: {rejected}")


if __name__ == "__main__":
    sys.exit(main())
