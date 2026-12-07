#!/usr/bin/env python3
"""Regressions for the SLOT coordinate — WHERE in a line a mandate binds.

Every enforcement layer here was built on one projection, the line's last
word, while doctrine 2's own first sentence says the pairwise matrix is the
primary object and letter schemes are lossy views of it. `quality/slots.py`
is the coordinate that makes the declaration layer able to say `L3.head` and
`L1.T4`, and `grade()` is the first consumer.

Sections:
  1  the DEFAULT slot IS `line_anchors` — byte-identical, structurally
  2  the spelling round-trips, over the WHOLE named table
  3  an anchor that names nothing is a SKIP, never a guess
  4  what REFUSES, and that each refusal names its remedy
  5  the mandate carries placement, and does not collapse two placements
  6  a WITHIN-LINE binding refuses and names the route that answers it
  7  `grade()` judges a declared slot with the SAME comparator
  8  the untouched path: an end-rhyme mandate is byte-identical
  9  `span_provenance` guards every key it reads (the crash this found)
"""

import functools
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".."))

import lyric_harness as LH                                      # noqa: E402
from quality import relations as REL                            # noqa: E402
from quality import schemes as SC                               # noqa: E402
from quality import slots as SL                                 # noqa: E402
from quality import corpus_lines as CL                          # noqa: E402
from quality.revise import Reviser                              # noqa: E402

FAILURES = []
LEX = LH.Lexicon()

# THE LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed lines).
# Every line is a plain sung line the dictionary reads, with no elision mark
# and no token that is only punctuation, so the engine's tokens are its words
# as written. Each draw keeps only lines whose words have the property its
# checks read, named at the draw.
_PLAIN = CL.filter_from(plain=True, is_readable=True)
#: Every such line, read once: each draw below filters this set.
_USABLE = frozenset(
    line for lines in CL.pool(
        lambda line: (_PLAIN(line) and "'" not in line
                      and len(CL.words_of(line)) == len(line.split()))
    ).values() for line in lines)


#: Each such line's words, read once.
_WORDS = {line: tuple(CL.words_of(line)) for line in _USABLE}


def _usable(line):
    return line in _USABLE


def _written(line):
    """-> the line's words as written, without their punctuation."""
    return [t.strip(".,;:!?") for t in line.split()]


@functools.lru_cache(maxsize=None)
def _readings(word):
    return LEX.entries.get(word.lower()) or []


def _stressable(word):
    return any(p[-1] == "1" for r in _readings(word) for p in r)


def _first_stressed(word):
    """Two syllables or more in every reading, the first stressed and none
    after it: the rime span from the last stress is the whole word."""
    rs = _readings(word)
    vs = [[p for p in r if p[-1].isdigit()] for r in rs]
    return bool(rs) and all(len(v) >= 2 and v[0][-1] == "1"
                            and all(p[-1] == "0" for p in v[1:]) for v in vs)


@functools.lru_cache(maxsize=None)
def _stressed_throughout(word):
    """True when every reading of the word stresses a syllable and it is not
    a small word the lexicon may sing weak at a line's end: an end word a
    judge can hold to its stressed syllable under any reading."""
    rs = _readings(word)
    return (bool(rs) and all(any(p[-1] in "12" for p in r) for r in rs)
            and not LH.weak_token(LEX, word, phrase_final=True))


@functools.lru_cache(maxsize=None)
def _stressed_vowels(word):
    """-> the vowel of the last stressed syllable, in every reading."""
    out = set()
    for r in _readings(word):
        st = [p[:-1] for p in r if p[-1] in "12"]
        if st:
            out.add(st[-1])
    return out


@functools.lru_cache(maxsize=None)
def _sounds(word):
    """-> (vowels, consonants) over every reading: the vowels of the last
    syllable and of the last stressed one, and every consonant."""
    vowels, consonants = set(), set()
    for r in _readings(word):
        vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
        if not vs:
            continue
        stressed = [i for i in vs if r[i][-1] in "12"] or vs
        vowels |= {r[vs[-1]][:-1], r[stressed[-1]][:-1]}
        consonants |= {p for p in r if not p[-1].isdigit()}
    return vowels, consonants


@functools.lru_cache(maxsize=None)
def _syllables(word):
    """-> the word's syllable counts, one per reading."""
    return frozenset(sum(p[-1].isdigit() for p in r) for r in _readings(word))


def _closed(word):
    """True when every reading of the word ends on a consonant."""
    rs = _readings(word)
    return bool(rs) and all(not r[-1][-1].isdigit() for r in rs)


def _apart(a, b):
    """True when two words, each stressed in every reading
    (`_stressed_throughout`), have one syllable count in every reading, the
    same for both, so neither is matched by a span that reaches back past
    it. Each ends on a consonant in every reading, so the two never meet on
    two open last syllables. They share no consonant, no vowel at their end
    or their stress in any reading, and not their spelled ending."""
    va, ca = _sounds(a)
    vb, cb = _sounds(b)
    return (a != b and _stressed_throughout(a) and _stressed_throughout(b)
            and len(_syllables(a)) == 1 and _syllables(a) == _syllables(b)
            and _closed(a) and _closed(b) and not va & vb and not ca & cb
            and CL.spelled_end(a) != CL.spelled_end(b))


def _index():
    rhymes, ending = {}, {}
    for line in _USABLE:
        word = _WORDS[line][-1]
        ending.setdefault(word, set()).add(line)
        key = CL.end_key(line, "rhyme")
        if key is not None:
            rhymes.setdefault(key, set()).add(word)
    return rhymes, ending


#: {rhyme key: end words} and {end word: lines}, over the usable lines.
_RHYMES, _ENDING = _index()


def _partners(a, b):
    """True when b rhymes a by the dictionary and is a plain rhyme of it:
    another word, on another consonant before the stressed vowel
    (`corpus_lines.onset`), since the same one is an identical rhyme."""
    return (a != b and CL.end_key(a, "rhyme") == CL.end_key(b, "rhyme")
            and CL.onset(a) != CL.onset(b))


@functools.lru_cache(maxsize=None)
def _echoes(line):
    """-> the words of a line before its last that another usable line ends
    on, and that share nothing with its last word (`_apart`). A line ending
    on one relates to this line there, and not at the two end words."""
    ws = _WORDS[line]
    return frozenset(w for w in ws[:-1] if _apart(w, ws[-1])
                     and _ENDING.get(w, set()) - {line})


@functools.lru_cache(maxsize=None)
def _echoing_partners(word):
    """-> the usable lines that end on a plain rhyme of `word` and have an
    echo (`_echoes`)."""
    key = CL.end_key(word, "rhyme")
    return frozenset(line for w in _RHYMES.get(key, ()) if _partners(word, w)
                     for line in _ENDING[w] if _echoes(line))


def _line_shape(line):
    """L1: five to nine words. The first is one the lexicon does not sing
    weak and can stress, so the head loci have a referent. The 4th is
    stressed on its first syllable alone, in two syllables or more, so its
    rime span is the whole word, and it does not end the line. The line has
    an echo (`_echoes`), and another line with an echo ends on a plain rhyme
    of its 4th word (`_partners`)."""
    if not _usable(line):
        return False
    ws = _WORDS[line]
    if not 5 <= len(ws) <= 9 or ws[-1] == ws[3]:
        return False
    if LH.weak_token(LEX, ws[0]) or not _stressable(ws[0]):
        return False
    if not _first_stressed(ws[3]) or CL.end_key(ws[3], "rhyme") is None:
        return False
    return bool(_echoes(line)) and any(
        _WORDS[other][-1] != ws[-1] for other in _echoing_partners(ws[3]))


#: L1, with a content word at the head, a polysyllable mid-line and a
#: readable end, so every locus this path resolves has a referent in it. A
#: fixture that could not exercise a locus would let that locus's check pass
#: by examining nothing.
LINE = CL.lines(1, "slots/line", _line_shape)[0]
_L1 = _WORDS[LINE]
#: L2 ends on a plain rhyme of L1's 4th word (`_partners`), not on L1's end
#: word, and has an echo of its own.
#: L3 ends on one of L1's echoes and L4 on one of L2's. So each letter pair
#: relates through a word one line has before its end, while the two end
#: words share nothing (`_apart`): a plain ABAB mandate binds the end words
#: and violates both pairs, where a judge reading the other words would hold
#: them. Lines ending on one given word span few files by nature, so these
#: three draws ask for one file, not fifty.
_PARTNER = CL.lines(
    1, "slots/partner",
    lambda line: (line in _echoing_partners(_L1[3])
                  and _WORDS[line][-1] != _L1[-1]),
    min_files=1)[0]
_L3 = CL.lines(
    1, "slots/echo_of_1",
    lambda line: (_usable(line) and _WORDS[line][-1] in _echoes(LINE)
                  and line not in (LINE, _PARTNER)),
    min_files=1)[0]
DRAFT = [LINE, _PARTNER, _L3,
         CL.lines(1, "slots/echo_of_2",
                  lambda line: (_usable(line)
                                and _WORDS[line][-1] in _echoes(_PARTNER)
                                and line not in (LINE, _PARTNER, _L3)),
                  min_files=1)[0]]
#: A line whose end word is stressed in every reading, on a vowel never that
#: of L1's 4th word in any reading of either, so a named perfect rhyme fails
#: on it outright rather than finding no coordinates.
OTHER_VOWEL = CL.lines(
    1, "slots/other_vowel",
    lambda line: (_usable(line)
                  and _stressed_throughout(_WORDS[line][-1])
                  and not (_stressed_vowels(_WORDS[line][-1])
                           & _stressed_vowels(_L1[3]))))[0]
#: A line opening on a small word the lexicon may sing weak and can stress.
SMALL_HEAD = CL.lines(
    1, "slots/small_head",
    lambda line: (_usable(line)
                  and LH.weak_token(LEX, _WORDS[line][0])
                  and _stressable(_WORDS[line][0])))[0]
#: The same line with its first word replaced by a drawn non-word.
NONWORD_HEAD = " ".join([CL.nonword("slots/head")] + SMALL_HEAD.split()[1:])
UNREAD = CL.nonword("slots/unread")
#: Two drawn rhyme pairs set ABAB: plain-letter pairs that rhyme, each end
#: word one a grade can hold to a rhyme without refusing it (`keyed`).
_KEYED = CL.filter_from(keyed=True)
_CLEAN = CL.draw_pairs(2, "slots/clean", "rhyme",
                       where=lambda line: _usable(line) and _KEYED(line))
CLEAN = (_CLEAN[0][0], _CLEAN[1][0], _CLEAN[0][1], _CLEAN[1][1])
#: Two plain lines, for a disclosure about the declaration, not the draft.
MIXED = tuple(CL.lines(2, "slots/mixed", _usable))


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def test_default_is_line_anchors():
    print("\n1. the DEFAULT slot IS `line_anchors`, called and not copied")
    for text in DRAFT + [LINE, "", UNREAD]:
        want = LH.line_anchors(LEX, text)
        got = SL.resolve(LEX, text, 1)
        if want != got:
            check(f"default slot reproduces line_anchors on {text!r}", False,
                  f"{want!r} != {got!r}")
            return
    check("the default slot returns EXACTLY what `line_anchors` returns, on "
          "every fixture line plus an empty line and an unreadable one — the "
          "byte-identity that lets every stored mandate keep its reading",
          True, f"{len(DRAFT) + 2} lines, all identical")
    check("and with promote= carried through, since the promoted bare-final "
          "variant is part of what the default path means",
          LH.line_anchors(LEX, LINE, promote=True)
          == SL.resolve(LEX, LINE, 1, promote=True))
    check("`is_default` is true of a bare int, which is what makes an "
          "untouched mandate take the untouched path",
          SL.is_default(3) and SL.is_default(SL.Slot(3))
          and not SL.is_default(SL.parse_slot("3.head")))


def test_spelling_round_trips():
    print("\n2. the spelling round-trips over the WHOLE named table")
    bad = []
    for nm in SL.NAMED_SLOTS:
        spelled = SL.spell_slot(SL.parse_slot(f"7.{nm}"))
        want = "7" if nm == "end" else f"7.{nm}"
        if spelled != want:
            bad.append((nm, spelled, want))
    check("every name in NAMED_SLOTS parses and spells back to itself, so a "
          "name added without a spelling is a FAILING TEST rather than a "
          "slot that renders as `<locus/anchor>`",
          not bad, f"{len(SL.NAMED_SLOTS)} names; mismatches {bad}")
    check("a bare line number spells back bare — the default is invisible in "
          "the notation, as it is in the object",
          SL.spell_slot(SL.parse_slot("7")) == "7")
    check("a token index round-trips 1-BASED, and the 0-based `relations` "
          "index is converted in exactly one place",
          SL.spell_slot(SL.parse_slot("7.T3")) == "7.T3"
          and SL._declared_token(SL.parse_slot("7.T3").rule) == 2)
    check("the vocabulary is IMPORTED, not respelled: the default rule is "
          "`relations.END_ANCHOR` itself, so a change there moves this layer",
          SL.DEFAULT_RULE is REL.END_ANCHOR)


def test_anchor_with_no_referent():
    print("\n3. an anchor that names nothing is a SKIP, never a guess")
    # 2026-10-01, CLAUDE.md standing rule 5: a small word may be sung
    # stressed, so `The` anchors on its own stressed reading DH AH1 -- and
    # still never on the next word. superseded: `The` returned NO anchor.
    anc, lab, _ = SL.resolve(LEX, SMALL_HEAD, SL.parse_slot("1.headrime"))
    small = _written(SMALL_HEAD)[0]
    check("a last-stressed anchor inside a small word anchors on that word, "
          "sung stressed, and never falls back to the next word",
          lab == small and anc and anc[0][0]["stress"] == 1
          and anc[0][0]["word"] == small, f"label {lab!r}")
    anc, lab, _ = SL.resolve(LEX, NONWORD_HEAD, SL.parse_slot("1.T1"))
    check("a declared token the dictionary cannot read returns NO anchor "
          "rather than falling back to the next word — the same answer "
          "`relations._anchor_pos` gives by raising NoReferent",
          anc == [] and lab == "", "the line-initial non-word has no reading")
    anc2, lab2, _ = SL.resolve(LEX, LINE, SL.parse_slot("1.headrime"))
    check("and it DOES resolve when the head word carries a stress, so the "
          "check above is about the referent and not about the locus",
          anc2 and lab2 == _written(LINE)[0], f"label {lab2!r}")
    anc3, _, _ = SL.resolve(LEX, LINE, SL.parse_slot("1.T40"))
    check("a token index past the end of the line returns no anchor rather "
          "than the nearest word", anc3 == [])


def test_refusals():
    print("\n4. what REFUSES, and each refusal names its remedy")
    for spelling in ("1.nope", "1.T0", "x.head", "1."):
        try:
            SL.parse_slot(spelling)
            check(f"{spelling!r} refuses", False, "parsed instead")
        except SL.SlotUnsupported:
            pass
    check("four unspellable slots all refuse at PARSE time, so a writer is "
          "told while they still hold the sentence they got wrong", True)
    frame = []
    for locus, need in SL.FRAME_LOCI.items():
        rule = REL.SpanRule(locus, "word_start")
        try:
            SL.check(SL.Slot(1, rule))
            frame.append(locus)
        except SL.SlotUnsupported as e:
            if need.split()[0].strip("(") not in str(e) and need not in str(e):
                frame.append(f"{locus}:message-does-not-name-the-frame")
    check("every frame-blocked locus refuses AND names the frame it would "
          "need — a refusal that names a remedy is what stops the set being "
          "a list of things that mysteriously do not work",
          not frame, f"{len(SL.FRAME_LOCI)} frame loci; offenders {frame}")
    try:
        SL.check(SL.Slot(1, REL.SpanRule("line_final_token", "searched",
                                         1, (2, 5))))
        searched_refused = False
    except SL.SlotUnsupported as e:
        searched_refused = "multiplicity" in str(e) or "doctrine 56" in str(e)
    check("a SEARCHED anchor refuses, citing the multiplicity correction a "
          "mandated pair has nowhere to carry (doctrine 56) — the reason is "
          "the check, since refusing it for being unimplemented would be a "
          "different and weaker claim", searched_refused)
    try:
        SL.check(SL.Slot(1, REL.SpanRule("any_token", "word_start")))
        unindexed = False
    except SL.SlotUnsupported:
        unindexed = True
    check("an `any_token` locus with no declared index refuses: unindexed, "
          "it is a search over the line", unindexed)
    check("and the two vocabularies do not overlap, so no locus is both "
          "gradeable and frame-blocked",
          not (set(SL.GRADEABLE_LOCI) & set(SL.FRAME_LOCI)))


def test_mandate_carries_placement():
    print("\n5. the mandate carries placement, and keeps two placements apart")
    m = SC.mandate([[1, "2.head"], [3, 4]], n_lines=4)
    check("a group member spelling a place is accepted and the LINES are "
          "unchanged, so every site that does arithmetic on a group is "
          "untouched", m.groups == ((1, 2), (3, 4)))
    check("`slots_declared` is the one question a caller asks to decide "
          "whether to take the slot path at all",
          m.slots_declared() and not SC.mandate("ABAB", n_lines=4)
          .slots_declared())
    check("`slot_of` resolves a declared member and an undeclared one, so no "
          "caller repeats the absence rule (doctrine 1)",
          str(m.slot_of(0, 2)) == "2.head" and str(m.slot_of(0, 1)) == "1"
          and str(m.slot_of(1, 3)) == "3")
    try:
        m.slot_of(0, 4)
        member_guard = False
    except SC.NoMandate:
        member_guard = True
    check("asking for a NON-member's slot raises instead of answering with "
          "the default — 'binds at the end' and 'is not in this group' are "
          "different facts (doctrine 20)", member_guard)
    two = SC.mandate([[1, 2], ["1.head", "2.head"]], n_lines=4)
    check("END and HEAD over the SAME pair of lines are TWO groups: a song "
          "can ask for both, and a dedup key of line numbers alone would "
          "have collapsed the second into the first",
          len(two.groups) == 2 and two.groups[0] == two.groups[1]
          and str(two.slot_of(1, 1)) == "1.head")
    plain = SC.mandate("ABAB", n_lines=4)
    check("a mandate that declares no placement carries `loci` entries that "
          "are all empty — absence keeps ONE meaning",
          plain.loci == ("", "") and not plain.slots_declared())


def test_within_line_refusal():
    print("\n6. a WITHIN-LINE binding refuses and names the route")
    try:
        SC.mandate([["1.head", "1.end"]], n_lines=4)
        msg = ""
    except SC.NoMandate as e:
        msg = str(e)
    check("a group naming one line twice REFUSES rather than silently "
          "deduplicating to a singleton, which is what the set semantics "
          "would otherwise do", bool(msg))
    check("and the refusal names the route that DOES answer it — "
          "`relations.realise` reports same-line instances and "
          "`quality/figures.py` reads them — so the boundary is a pointer "
          "rather than a wall (doctrine 20)",
          "figures" in msg and "schema" in msg, msg[:120])


def test_grade_reads_the_slot():
    print("\n7. `grade()` judges a declared slot with the SAME comparator")
    rv = Reviser()
    m = SC.mandate([["1.T4", 2], [3, 4]], n_lines=4)
    g = rv.grade(DRAFT, m)
    fourth, partner = _written(LINE)[3], _written(DRAFT[1])[-1]
    v = [x for x in g["verdicts"] if x["lines"] == (1, 2)]
    check("the mid-line binding is GRADED: L1's 4th word against L2's end",
          len(v) == 1, f"{len(v)} verdict(s) for (1, 2)")
    if v:
        check("and it names the words the resolved span covers, not the "
              "line's end word — L1's 4th word, against L2's end word",
              v[0]["endwords"] == (fourth, partner),
              f"{v[0]['endwords']}")
        check("scored by `best_score`, the comparator every threshold here "
              "was calibrated on — the placement moves, the judge does not",
              "RHYME" in v[0]["relations"] and v[0]["score"] >= 0.99
              and not v[0]["why"], f"{v[0]['score']:.3f} {v[0]['relations']}")
    # the same pair WITHOUT the slot is a different verdict, which is the
    # only shape that proves the coordinate was read rather than tolerated
    g2 = rv.grade(DRAFT, SC.mandate([[1, 2], [3, 4]], n_lines=4))
    v2 = [x for x in g2["verdicts"] if x["lines"] == (1, 2)]
    check("the IDENTICAL pair with no slot declared reaches a DIFFERENT "
          "verdict — byte-identical output would mean the flag was dropped, "
          "which is the check every declared coordinate in this repo needs",
          v and v2 and v2[0]["endwords"] != v[0]["endwords"],
          f"no slot: {v2[0]['endwords'] if v2 else None}")
    check("and the position handed to the named judge comes from the "
          "DECLARATION now: a head slot asks 'head', a default asks 'end'",
          SL.position_of(SL.parse_slot("3.head")) == "head"
          and SL.position_of(3) == "end")
    named = SC.mandate([["1.T4", 2]], n_lines=2,
                       relations=["type:perfect rhyme (last stressed syllable)"])
    passed = rv.grade(DRAFT[:2], named)
    failed = rv.grade([DRAFT[0], OTHER_VOWEL], named)
    check("the same explicit token slot has a determinate named pass and "
          "failure: the 4th word rhymes with L2's end word, and not with the "
          "end of a line whose stressed vowel is another",
          len(passed["verdicts"]) == 1 and not passed["violations"]
          and not passed["refusals"]
          and len(failed["violations"]) == 1 and not failed["refusals"]
          and failed["violations"][0]["lines"] == (1, 2)
          and failed["violations"][0]["endwords"]
          == (fourth, _written(OTHER_VOWEL)[-1]),
          f"{failed['violations']} {failed['refusals']}")


def test_untouched_path():
    print("\n8. the untouched path: an end-rhyme mandate is byte-identical")
    rv = Reviser()
    g = rv.grade(DRAFT, SC.mandate("ABAB", n_lines=4))
    # C-1/P9: absent slang evidence no longer makes light/silver undecidable.
    # The other pair still refuses for its genuinely unresolved schemas.
    # REPINNED under the N-relation grade (every pair judged against every
    # schema): light/silver has no admitted coarse relation, and the
    # registry's own judge answers `multisyllabic rhyme` for the two lines,
    # so the pair is satisfied by that schema rather than violated.
    # MEASURED: verdict (1, 3) why=None, satisfied_by ['multisyllabic rhyme'].
    # REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5):
    # warning/clever's schemas, left unresolved by the lines' several
    # readings, are asked under each whole reading and hold under one, so
    # the pair is judged and names the readings. superseded: (2, 4) refused,
    # "unresolved in schema(s)", counts (2, 1, 1).
    # REPINNED 2026-10-02, THE BOUND WORDS (`MISSING.md` M-317, owner
    # ruling): a letter scheme binds each line's LAST word, and both of
    # these pairs held only through other words -- light/silver through
    # `Silver` opening L1, warning/clever through a whole-line schema under
    # one reading. The end words share no relation, so both are judged and
    # both VIOLATED. superseded: both held, (2, 4) naming its readings
    # (`test_production_revision.py` and `test_propose.py` still pin the
    # readings witness).
    _v13 = [v for v in g['verdicts'] if tuple(v['lines']) == (1, 3)]
    _v24 = [v for v in g['verdicts'] if tuple(v['lines']) == (2, 4)]
    check("a plain letter mandate judges both pairs at their END WORDS, and "
          "two lines relating elsewhere satisfies neither",
          {tuple(v['lines']) for v in g['verdicts']} == {(1, 3), (2, 4)}
          and sorted(tuple(v['lines']) for v in g['violations'])
          == [(1, 3), (2, 4)]
          and _v13 and not _v13[0]['satisfied_by']
          and _v24 and not _v24[0]['satisfied_by']
          and not g['refusals']
          and (g["pairs_mandated"], g["pairs_judged"], g["pairs_refused"])
          == (2, 2, 0),
          str([(v['lines'], v['satisfied_by']) for v in g['verdicts']]))
    clean_lines = list(CLEAN)
    clean = rv.grade(clean_lines, SC.mandate('ABAB', n_lines=4))
    matrix = rv._matrix(clean_lines)[3]
    check("determinate plain-letter pairs still return both ordinary matrix verdicts",
          {tuple(v['lines']) for v in clean['verdicts']} == {(1, 3), (2, 4)}
          and not clean['refusals'] and not clean['violations']
          and all(v["score"] == matrix[v["lines"][0] - 1][v["lines"][1] - 1]["total"]
                  and not v["why"] for v in clean["verdicts"]))
    check("and its slot cache is never touched, so the ordinary run pays "
          "nothing for the coordinate existing",
          rv._slot_cache == {}, f"{len(rv._slot_cache)} entries")


def test_provenance_guard():
    print("\n9. `span_provenance` guards every key it reads")
    smap = LH.word_syllable_map(LEX, LINE)
    missing = [k for k in LH._PROVENANCE_KEYS if k not in smap[0]]
    check("`word_syllable_map` now emits the whole provenance tag set, so a "
          "span built from it can be attributed — it emitted `word`/`widx` "
          "only, and `span_provenance` GUARDED on `widx` while READING six",
          not missing, f"missing {missing}")
    anc, _, _ = SL.resolve(LEX, LINE, SL.parse_slot("1.T4"))
    prov = LH.span_provenance(anc[0])
    check("and a slot span actually answers: the crash this found was "
          "`KeyError: 'syl_in_word'` three frames down inside `best_score`",
          prov is not None and prov["words"] == [_written(LINE)[3]],
          f"{prov}")
    check("a span from a reader that tags NEITHER gets the documented None "
          "— 'cannot say' is this function's answer and a traceback is not "
          "a way of saying it",
          LH.span_provenance([{"nucleus": "AE", "coda": [], "onset": [],
                               "stress": 1}]) is None)
    check("`syl_in_word` is 1-BASED, matching `_tag_span_words`' own counter "
          "— 0-based here would make `partial_word` true of every span",
          smap[0]["syl_in_word"] == 1 and not prov["partial_word"])


def test_which_word_a_placement_binds():
    print("\n10. `placement_word` — the coordinate that says whether two "
          "bindings MEET")
    # THE POPULATION FIRST: this section walks tables, and `all()` over an
    # empty one is True and reads exactly like a check that examined
    # something.
    names = [n for n in SL.NAMED_SLOTS if n != "line"]
    tokens = [f"T{n}" for n in range(1, 9)]
    check("there is a vocabulary to ask the question of",
          len(names) >= 4 and len(tokens) == 8,
          f"{sorted(names)} + {tokens[0]}..{tokens[-1]}")
    check("FOUR NAMES DENOTE TWO WORDS, which is the whole finding "
          "(`MISSING.md` M-80): `end` and `endword` are both the last word — "
          "its rhyme span and the whole of it — and `head`, `headrime` and "
          "`T1` are all the first. A caller asking 'is this a different "
          "PLACEMENT?' is not asking 'is this a different WORD?'",
          SL.placement_word("end") == SL.placement_word("endword")
          == SL.LAST_WORD
          and SL.placement_word("head") == SL.placement_word("headrime")
          == SL.placement_word("T1") == 1,
          f"{[(n, SL.placement_word(n)) for n in sorted(names)]}")
    check("`T<n>` is 1-BASED here, the same base a declaration's line numbers "
          "and its `T<n>` spelling already use — an off-by-one would put "
          "every numbered binding on its neighbour's word",
          [SL.placement_word(t) for t in tokens] == list(range(1, 9)),
          f"{[SL.placement_word(t) for t in tokens]}")
    check("the LAST word is a SENTINEL and not an index, so no caller can "
          "assert a line length nobody measured",
          not isinstance(SL.LAST_WORD, int)
          and SL.LAST_WORD not in range(1, 99), f"{SL.LAST_WORD!r}")
    check("EVERY name the table declares resolves except the one that names "
          "no word — so this is DERIVED from the loci and a placement added "
          "to `NAMED_SLOTS` is answered on the day it is added, not by a "
          "second table that goes stale (doctrine 1)",
          all(SL.placement_word(n) in (1, SL.LAST_WORD) or
              isinstance(SL.placement_word(n), int) for n in names))
    refused = ""
    try:
        SL.placement_word("line")
    except SL.SlotUnsupported as exc:
        refused = str(exc)
    check("`line` REFUSES, naming the locus — a whole-line span is not a "
          "word, and filing it under a nearby one would make an unchecked "
          "collision read exactly like a line with none (doctrine 20)",
          "line" in refused and "WHICH WORD" in refused, f"{refused[:70]}")
    # THE MUTATION: the refusal must come from the LOCUS and not from the
    # name, or a placement added later with an unresolvable locus is filed
    # under a word it does not bind.
    unknown = ""
    try:
        SL.placement_word("zzznotaplace")
    except SL.SlotUnsupported as exc:
        unknown = str(exc)
    check("...and a name the table does not hold refuses through "
          "`parse_slot`'s own vocabulary message rather than through this "
          "function's, so the two refusals stay distinguishable",
          "names no place" in unknown, f"{unknown[:70]}")



def test_the_writer_facing_spelling():
    print("\n11. `word_phrase` — the same span in the PROMPT's words, and it "
          "is one function because it had been two false sentences "
          "(`MISSING.md` M-91)")
    # THE POPULATION FIRST, so this cannot pass by examining nothing.
    names = [n for n in SL.NAMED_SLOTS if n != "line"]
    check("there is a vocabulary to ask the question of", len(names) >= 4,
          f"{sorted(names)}")
    check("a BARE INT — every mandate written before placement existed — "
          "reads 'end word', so this repair moves no prompt this repository "
          "has ever produced",
          SL.word_phrase(3) == "end word", f"{SL.word_phrase(3)!r}")
    check("...and so does an explicitly declared `end`/`endword`, because "
          "they are the same word (M-80) and a writer must not be told two "
          "things about one span",
          SL.word_phrase(SL.parse_slot("3.end"))
          == SL.word_phrase(SL.parse_slot("3.endword")) == "end word",
          f"{SL.word_phrase(SL.parse_slot('3.endword'))!r}")
    check("the three names for the FIRST word all say 'first word' — same "
          "coordinate, same sentence",
          {SL.word_phrase(SL.parse_slot(f"1.{n}"))
           for n in ("head", "headrime", "T1")} == {"first word"},
          f"{sorted({SL.word_phrase(SL.parse_slot(f'1.{n}')) for n in ('head', 'headrime', 'T1')})}")
    check("a numbered token says WHICH, 1-based, so `T4` is the fourth word "
          "and not the end of the line",
          [SL.word_phrase(SL.parse_slot(f"1.T{n}")) for n in (2, 4, 7)]
          == ["word 2", "word 4", "word 7"],
          f"{[SL.word_phrase(SL.parse_slot(f'1.T{n}')) for n in (2, 4, 7)]}")
    check("a locus that binds NO single word is NAMED rather than defaulted "
          "to 'end word' — defaulting is the defect M-91 records, so the "
          "refusal must not be renderable as the sentence it refuses",
          SL.word_phrase(SL.parse_slot("1.line")).startswith("declared span")
          and "end word" not in SL.word_phrase(SL.parse_slot("1.line")),
          f"{SL.word_phrase(SL.parse_slot('1.line'))!r}")
    check("EVERY declared name answers — DERIVED from the loci, so a "
          "placement added to `NAMED_SLOTS` is spelled on the day it is "
          "added and not by a second table (doctrine 1)",
          all(SL.word_phrase(SL.parse_slot(f"1.{n}")) for n in names),
          f"{len(names)} name(s)")
    # THE READERS. A one-definition claim is worth nothing if a renderer
    # kept its own copy, which is exactly what M-91 was.
    from quality.propose import slot_phrase                     # noqa: PLC0415
    from quality.revise import Brief                            # noqa: PLC0415
    b_end = Brief(line_no=1, text="x", findings=[],
                  forbidden_incumbent="stair")
    b_t4 = Brief(line_no=1, text="x", findings=[],
                 forbidden_incumbent="stair", slot=SL.parse_slot("1.T4"))
    check("`propose.slot_phrase` DELEGATES here rather than carrying a "
          "second table", slot_phrase(b_t4) == SL.word_phrase(b_t4.slot)
          == "word 4", f"{slot_phrase(b_t4)!r}")
    # 2026-10-27, D6 on #519: `Brief.__str__` no longer renders the word
    # already there, so it carries no slot phrase to check; it must name no
    # word list at all, even from a brief that still holds an incumbent.
    check("`Brief.__str__` prints no word list: no ALREADY THERE line and "
          "no incumbent, at either placement",
          all("ALREADY THERE" not in str(b) and "stair" not in str(b)
              for b in (b_end, b_t4)), str(b_t4))


def test_the_span_kind_is_disclosed():
    """12. M-114 — A GROUP MIXING FRONT SPANS WITH RIME SPANS IS SAID.

    `21.endword` in a family of rime slots is unsatisfiable by
    construction for any non-initial-stress polysyllable, and the
    declaration was accepted in silence — measured at 22 scheme
    violations of which the locus respelling alone removed 19 with zero
    word changes. A DISCLOSURE and never a refusal: a monosyllable at
    `head` is byte-identical to `T1`, so a gate here has a false
    positive by construction (the entry's own open half).
    """
    print("\n12. M-114 — the span-kind coordinate, and the mixed-group "
          "disclosure")
    kinds = {p: SL.span_kind(SL.parse_slot(f"1.{p}"))
             for p in ("end", "endword", "head", "headrime", "T3", "line")}
    check("the kind is derived from each slot's own RULE anchor — endword "
          "and head read the FRONT, end/headrime/T<n> read the RIME, line "
          "is its own kind — never from the placement's name",
          kinds == {"end": "rime", "endword": "front", "head": "front",
                    "headrime": "rime", "T3": "rime", "line": "line"},
          str(kinds))
    check("...and a bare line number is the default slot, a rime",
          SL.span_kind(1) == "rime")
    m = SC.mandate([["1.endword", 2], [1, 2]], n_lines=2)
    mixed = m.mixed_span_groups()
    check("a scalar group mixing endword with a default slot is NAMED, "
          "with the kinds spelled per member; the uniform sibling is not",
          [lab for lab, _ in mixed] == ["A"]
          and mixed[0][1] == {"front": ["1.endword"], "rime": ["2"]},
          str(mixed))
    m2 = SC.mandate([["1.endword", 2]], n_lines=2,
                    relations={"A": "type:rime riche"})
    check("a group DECLARING a relation is not named — the pair judge "
          "binds each member at its own slot there, so crossing kinds is "
          "the schema's own vocabulary, not the scalar comparator's",
          m2.mixed_span_groups() == [])
    rv = Reviser()
    found = rv.inspect(list(MIXED),
                       SC.mandate([["1.endword", 2]], n_lines=2))
    check("`inspect()` carries the disclosure as CALL metadata — a key, "
          "never a Finding (the `blueprint_declared` precedent): the "
          "mixing is a fact about the declaration, not the draft",
          found.get("mixed_span_groups")
          and found["mixed_span_groups"][0][0] == "A",
          str(found.get("mixed_span_groups")))
    # THE MUTATION, hand-proven: flatten the kind coordinate and the
    # disclosure must go silent — so the check above is the coordinate
    # doing the work, not the fixture.
    keep = SL.span_kind
    try:
        SL.span_kind = lambda member: "rime"
        check("MUTATION: with the kind flattened to one value, the mixed "
              "group is not named — the disclosure reads the coordinate",
              m.mixed_span_groups() == [])
    finally:
        SL.span_kind = keep
    check("...and the mutation is reverted",
          [lab for lab, _ in m.mixed_span_groups()] == ["A"])



def test_import_boundary():
    """M-74: inspect a fresh interpreter, not this suite's loaded registry."""
    print("\n13. mandate placement does not import the relation registry")
    probe = r"""
import sys
from quality import schemes as SC
assert 'quality.relations' not in sys.modules
from quality import slots as SL, span_rules as SR
assert SC.SlotRefused is SL.SlotUnsupported
for spec in ('ABAB', [[1, 2]], [['1.head', '2.T2']]):
    SC.mandate(spec, n_lines=4)
assert 'quality.relations' not in sys.modules
try:
    SC.mandate([['1.not_a_slot', 2]], n_lines=2)
except SL.SlotUnsupported:
    pass
else:
    raise AssertionError('placement refusal was lost or wrapped')
assert 'quality.relations' not in sys.modules
from quality import relations as REL
assert REL.SpanRule is SR.SpanRule
for name in ('END_ANCHOR', 'END_WORD', 'END_LAST', 'END_PENULT',
             'END_UNSTRESSED', 'HEAD_ANY', 'HEAD_LINE', 'WHOLE_LINE',
             'HALF_A', 'HALF_B', 'FREE_MULTI'):
    assert getattr(REL, name) is getattr(SR, name), name
assert SL.DEFAULT_RULE is REL.END_ANCHOR
assert isinstance(SL.parse_slot('1.head').rule, REL.SpanRule)
assert REL.HALF_A.caps() == ('caesura',)
assert REL.END_ANCHOR.caps() == ('prominence',)
SC.mandate([[1, 2]], n_lines=2, relations={'A': 'schema:perfect rhyme'})
print('plain and placed mandates stay lazy; schema declaration still resolves')
"""
    result = subprocess.run([sys.executable, '-c', probe],
                            cwd=os.path.join(os.path.dirname(__file__), '..'),
                            capture_output=True, text=True, timeout=30)
    check("fresh-process import boundary, refusal identity and schema route",
          result.returncode == 0, result.stdout + result.stderr)


def test_an_unread_edge_word_is_no_anchor():
    """Fix pass, 2026-12-07 (R2's r08): a placement at a line's first or
    last word reads THAT word or nothing. A word the dictionary cannot read
    gives no syllables, and the placement used to move to the nearest word
    that does, without saying so. Drawn: a line of five to eight plain,
    readable words, and a drawn non-word put in place of its first word,
    then of its last."""
    print("\n14. an unread first or last word is no anchor")
    line = CL.lines(1, "slots/unread-edge",
                    CL.filter_from("5-8", plain=True, is_readable=True))[0]
    words = CL.words_of(line)
    odd = CL.nonword("slots/unread-edge/nonword")
    head, final = SL.parse_slot("1.head"), SL.parse_slot("1.endword")
    _, h, _ = SL.resolve(LEX, " ".join(words), head)
    check("the control: a readable first word is the head",
          h.split()[0].lower() == words[0], (line, h))
    _, h, _ = SL.resolve(LEX, " ".join([odd] + words[1:]), head)
    check("a line opening on an unread word has no head, not its second "
          "word", h == "", (odd, h))
    _, e, _ = SL.resolve(LEX, " ".join(words), final)
    check("the control: a readable last word is the end word",
          e.split()[-1].lower() == words[-1], (line, e))
    _, e, _ = SL.resolve(LEX, " ".join(words[:-1] + [odd]), final)
    check("a line ending on an unread word has no end word, not the word "
          "before it", e == "", (odd, e))


def main():
    for fn in (test_default_is_line_anchors, test_spelling_round_trips,
               test_anchor_with_no_referent, test_refusals,
               test_mandate_carries_placement, test_within_line_refusal,
               test_grade_reads_the_slot, test_untouched_path,
               test_provenance_guard, test_which_word_a_placement_binds,
               test_the_writer_facing_spelling,
               test_the_span_kind_is_disclosed, test_import_boundary,
               test_an_unread_edge_word_is_no_anchor):
        fn()
    print(f"\n{'ALL PASS' if not FAILURES else 'FAILURES: ' + str(FAILURES)}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
