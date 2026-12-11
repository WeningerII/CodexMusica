#!/usr/bin/env python3
"""Regression tests for the slop floor.

Each test pins a property the gate must keep. Several encode defects that were
found by running earlier code against material it was not designed for, which
is the only way anything in this project has ever been found.

Run: python3 quality/test_floor.py

NO TYPED SONG TEXT (the owner's rule, 1 Dec 2026). Every line, word and rhyme
pair a test here feeds the floor is DRAWN by seed from the public-domain song
collection (`quality/corpus_lines.py`), one tag per test, and a failing check
prints the seed that drew it: replay with `LYRIC_DRAW_SEED=<seed>`. Where a
test needs the engine's own verdict rather than the dictionary's ("this pair
carries its rhyme in its ending"), it draws many candidates and takes the first
the engine accepts, and says so beside the draw. The anaphoric example sheet
§13, §14, §15 and §17 are about is built in memory at the run's seed by
`fixtures/draw_anaphoric.py`, which fixes its shape and draws its words; no
committed sheet is read.
"""

import functools
import io
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

import lyric_harness as _lh  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality import floor as FL  # noqa: E402
from quality.floor import (CALIBRATION, Finding, FloorDeclaration,  # noqa: E402
                           PROFILES, SlopFloor, declaration_for)

FAILURES = []
FLOOR = SlopFloor()


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        print(f"          replay: LYRIC_DRAW_SEED={CL.seed()}")
        FAILURES.append(name)


# `_discriminate_pin` (parsed test_discriminate.PINNED with ast) is deleted
# 2026-10-27: its one caller read `abs_exp2`, the Experiment 2 arm deleted with
# the human-versus-model comparison; that check now holds a frozen figure.


def codes(lines, scheme=None):
    return {f.code for f in FLOOR.check(lines, scheme)}


def find(lines, code, scheme=None):
    for f in FLOOR.check(lines, scheme):
        if f.code == code:
            return f
    return None


# ---------------------------------------------------------------------------
# Drawn text. Every helper takes the calling test's ONE tag and draws from it
# only; a test that needs several kinds of line draws them from one call and
# slices, so two kinds never share a draw.

def _where(*extra, **kw):
    """-> the line filter these tests draw under: readable by the dictionary,
    plain letters, no hyphen (the floor reads `heart-break` as one token and
    the corpus tool as two, so a hyphen would make the two disagree about a
    line's last word), and every `extra` predicate; `kw` goes to
    `corpus_lines.filter_from` (`words=`, `syllable_span=`, `max_chars=`)."""
    base = CL.filter_from(is_readable=True, letters=True, **kw)

    def where(line):
        return base(line) and "-" not in line and all(f(line) for f in extra)
    return where


def _ending(*suffixes):
    """-> a line predicate: the line's last word ends with one of `suffixes`."""
    return lambda line: CL.words_of(line)[-1].endswith(suffixes)


def _pairs(n, tag, relation="rhyme", **kw):
    """-> n (line, line) pairs from two files whose last words rhyme by the
    dictionary and differ."""
    extra = kw.pop("extra", ())
    return CL.draw_pairs(n, tag, relation, where=_where(*extra, **kw))


def _bare(line):
    """-> the line without the punctuation after its last word, so a word
    drawn for a repetend can follow it."""
    return re.sub(r"[^A-Za-z']+$", "", line)


def _common(where, end=True):
    """-> the words that end (`end`) or open lines in at least
    `CL.MIN_FILES` files under `where`: the words a draw of lines closing on
    them is not refused for."""
    at = -1 if end else 0
    held = {}
    for name, ls in CL.pool(where).items():
        for w in {CL.words_of(l)[at] for l in ls}:
            held.setdefault(w, set()).add(name)
    return {w for w, fs in held.items() if len(fs) >= CL.MIN_FILES}


def _on(word, n, tag, where, end=True):
    """-> n lines from n different files that end (`end`) or open on `word`."""
    at = -1 if end else 0
    return CL.lines(n, tag, where=lambda l: where(l)
                    and CL.words_of(l)[at] == word)


def _alike(n, tag, where, end=True):
    """-> (word, [line, ...]): n lines from n different files that all end
    (`end`) or all open on ONE word, the word drawn by seed among those at
    least `CL.MIN_FILES` files share under `where`."""
    w = random.Random(f"{CL.seed()}/{tag}/alike").choice(
        sorted(_common(where, end)))
    return w, _on(w, n, tag, where, end)


def _first(cands, accept, what, tag):
    """-> the first of `cands` the ENGINE accepts. Where a test needs the
    engine's own judgement and not the dictionary's, it draws many candidates
    and takes the first the engine accepts; none accepted is a failure that
    names the seed."""
    for c in cands:
        if accept(c):
            return c
    raise AssertionError(f"{tag}: no drawn candidate is {what} "
                         f"(LYRIC_DRAW_SEED={CL.seed()})")


def _heavy(line, at_least=0.6):
    """True when the share of grammar words in `line`, by the floor's own
    tagger (the extractor's `function_word_ratio`: the feature, not any
    finding), is at least `at_least`."""
    r = _GRAMMAR_SHARE().extract([line], features=["function_word_ratio"])
    return r["function_word_ratio"] >= at_least


@functools.lru_cache(maxsize=None)
def _GRAMMAR_SHARE():
    """The extractor that measures a line's share of grammar words. The floor
    no longer extracts it (its function-word check was removed, 7 Dec 2026),
    so the drawing helpers above build their own."""
    return FL.QualityFeatures(features=("function_word_ratio",),
                              lex=FLOOR.qf.lex)


def _function_heavy(n, tag, at_least=0.6, **kw):
    """-> n lines, each at least `at_least` grammar words: the first n of a
    large draw the tagger passes (a tagger run over the whole collection to
    build a pool would take minutes, so it is run over the draw)."""
    got = [l for l in CL.lines(60 * n + 200, tag, where=_where(**kw))
           if _heavy(l, at_least)]
    assert len(got) >= n, (f"{tag}: {len(got)} grammar-heavy lines in the "
                           f"draw (LYRIC_DRAW_SEED={CL.seed()})")
    return got[:n]


def _declared_pair_lines(n, tag, where):
    """-> ((a, b), [line closing on a, ...], [line closing on b, ...]): a
    rhyme pair drawn by seed (`CL.draw_word_pairs`) whose two words each end
    lines in at least `CL.MIN_FILES` files under `where`, and n lines
    closing on each word. The pair is the one a test then DECLARES as a
    person's own cliche list: the shipped stock list is removed (2026-12-10,
    owner's ruling, "Remove it")."""
    for a, b in CL.draw_word_pairs(40, tag + "/declared-pair", "rhyme"):
        try:
            ends = []
            for w in (a, b):
                ends.append(CL.lines(
                    n, tag, where=lambda l, w=w: where(l)
                    and CL.words_of(l)[-1] == w))
            return (a, b), ends[0], ends[1]
        except CL.PoolTooSmall:
            continue
    raise AssertionError(f"{tag}: no drawn rhyme pair has {CL.MIN_FILES} "
                         f"files for both words (LYRIC_DRAW_SEED={CL.seed()})")


@functools.lru_cache(maxsize=None)
def _predictable(pair):
    """True when the floor's own predictability feature reads the pair above
    its 0.90 axis (the feature, not the PREDICTABLE_RHYME finding). The
    feature scores the pair against the whole vocabulary (about a second a
    pair, several under QF3), so callers ask it only of the pairs they need
    and each answer is kept."""
    got = FLOOR.qf._predictability(list(pair), [(0, 1)])
    return bool(got) and got[0][2] > 0.90


@functools.lru_cache(maxsize=None)
def _trip_pairs(tag, n=9):
    """-> n (line, line) rhyme pairs of twelve words each, every line at least
    56% grammar words by the floor's tagger and every pair above the 0.90
    predictability axis by the floor's feature: lines of one word count (a
    line-length CV of zero), mostly closed-class words, all pairs
    predictable, so each length-sensitive check has what it reads. Picked
    on the three features, never on the findings they feed."""
    # The first n usable pairs in draw order, found lazily: the same pairs a
    # full scan would keep first, without scoring the rest of the draw.
    good = []
    for pr in _pairs(1500, tag, words="12-12"):
        if all(_heavy(l, 0.56) for l in pr) and _predictable(tuple(pr)):
            good.append(pr)
            if len(good) == n:
                break
    assert len(good) >= n, (f"{tag}: {len(good)} usable pairs in the draw "
                            f"(LYRIC_DRAW_SEED={CL.seed()})")
    return tuple(good[:n])


def _predictable_quatrain(tag):
    """-> four lines, two rhyming pairs, each pair one the floor's own
    predictability feature reads above its 0.90 axis, and the four landing in
    the `lyric` profile exactly. ~~the `section` profile exactly~~ — REPINNED
    2026-12-07: that profile (one writer's poems) is removed by the owner's
    ruling, and a four-line draft is graded on `lyric` like any other. The
    pairs are picked on the FEATURE, not on the finding the callers then ask
    about."""
    drawn = [tuple(p) for p in _pairs(120, tag, words="5-9")]

    def fits(two):
        n = sum(len(FLOOR.qf._tokens(x)) for x in two[0] + two[1])
        prof, exact = declaration_for(n, 4)
        return prof is not None and prof.name == "lyric" and exact
    # Every ordered pair of distinct predictable pairs, in draw order: the
    # cheap token test runs first, so the costly feature is asked only of
    # the pairs a fitting quatrain would use. The first quatrain accepted is
    # the one a scan of every predictable pair would accept first.
    combos = ((a, b) for i, a in enumerate(drawn)
              for j, b in enumerate(drawn) if i != j)
    a, b = _first(combos, lambda two: fits(two) and _predictable(two[0])
                  and _predictable(two[1]),
                  "a predictable quatrain in the lyric profile", tag)
    return list(a) + list(b)


# ---------------------------------------------------------------------------

def test_never_returns_a_score():
    print("\n1. the gate returns findings, never a number")
    out = FLOOR.check(list(_pairs(1, "test_floor/never_returns_a_score")[0]),
                      "AA")
    check("check() returns a list of Finding",
          isinstance(out, list) and all(isinstance(f, Finding) for f in out),
          f"{len(out)} finding(s)")
    check("SlopFloor exposes no score/rank/rate method",
          not any(hasattr(FLOOR, n) for n in ("score", "rank", "rate",
                                              "quality", "overall")),
          "doctrine 6: no weighted quality score, ever")
    check("every finding carries its own evidence",
          all(f.evidence.strip() for f in out) if out else True,
          "a caller can audit any flag without reading this module")
    check("severity is only 'flag' or 'note'",
          all(f.severity in ("flag", "note") for f in out))


def test_too_short_is_silent():
    print("\n2. below two lines the gate declines rather than guesses")
    check("empty input yields no findings", FLOOR.check([]) == [])
    one, two = CL.lines(2, "test_floor/too_short_is_silent",
                        where=_where())
    check("one line yields no findings", FLOOR.check([one]) == [])
    check("blank lines are not counted as lines",
          FLOOR.check(["", "   ", two]) == [],
          "a stanza break must not become a datapoint")


def test_repeat_in_verse():
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself):
    # ~~a non-recurring self-rhyme is a violation~~ -- it is disclosed as a
    # note and never charged.
    print("\n3. a non-recurring self-rhyme is disclosed, not charged")
    tag = "test_floor/repeat_in_verse"
    # Two lines that close on ONE word, from different files, with different
    # penultimate words (so the repeated tail is that word alone), and a rhyme
    # pair whose words are not it.
    word, same = _alike(8, tag, _where(words="4-9"))
    end = same[0]
    two = _first(same[1:], lambda l: CL.words_of(l)[-2] != CL.words_of(end)[-2],
                 "a second line closing on the word with another penultimate",
                 tag)
    other = _first(_pairs(40, tag, words="4-9"),
                   lambda pr: word not in map(lambda l: CL.words_of(l)[-1], pr),
                   "a rhyme pair not on the repeated word", tag)
    lines = [end, two, *other]
    f = find(lines, "REPEAT_IN_VERSE", "AABB")
    check("REPEAT_IN_VERSE fires", f is not None)
    check("it is a NOTE, not a flag, even when another pair rules a radif "
          "out -- a word may rhyme with itself",
          f is not None and f.severity == "note", f.evidence if f else "")
    check("it names the repeated word and the line",
          f is not None and word in f.evidence and f.locations == [1],
          f"{f.locations if f else ''}; word {word!r}, seed {CL.seed()}")


def test_single_pair_repeat_is_undecidable():
    print("\n3b. on one pair the gate declines to decide")
    tag = "test_floor/single_pair_repeat_is_undecidable"
    _word, same = _alike(2, tag, _where(words="4-9"))
    lines = list(same)
    f = find(lines, "REPEAT_IN_VERSE", "AA")
    check("it still reports the repetition", f is not None)
    check("but only as a note, not a rejection",
          f is not None and f.severity == "note")
    check("and it says why it will not decide",
          f is not None and "radif" in f.evidence,
          f.evidence if f else "")


def test_radif_is_not_a_repeat():
    print("\n4. a RECURRING refrain is licensed, not flagged (doctrine 3)")
    # Persian/Urdu ghazal shape: fixed repetend closes every line, the rhyme
    # is what precedes it. Flagging this as self-rhyme would be a category
    # error about a whole tradition. The licence is earned by recurrence.
    # Built from drawn parts: two rhyme pairs, each line closed by the same
    # two drawn words, so the rhyme is what precedes the repetend.
    tag = "test_floor/radif_is_not_a_repeat"
    (p1, p2), tail = _pairs(2, tag, words="4-8"), CL.draw_words(
        2, tag, where=lambda w: "'" not in w)
    tail = [d["word"] for d in tail]
    ghazal = [f"{_bare(l)} {' '.join(tail)}" for l in (*p1, *p2)]
    c = codes(ghazal, "AABB")
    check("REPEAT_IN_VERSE does not fire on a recurring repetend",
          "REPEAT_IN_VERSE" not in c, f"codes: {sorted(c) or 'none'}")
    f = find(ghazal, "RADIF_LICENSED", "AABB")
    check("the suppression is announced rather than silent",
          f is not None and " ".join(tail) in f.evidence,
          f.evidence if f else "no RADIF_LICENSED finding")
    # and the qafiya underneath really is being compared
    a, b, radif = FLOOR.qf._strip_radif(ghazal[0], ghazal[1])
    want = tuple(CL.words_of(l)[-1] for l in p1)
    check("the radif is stripped and the qafiya exposed",
          (a, b) == want and radif == len(tail),
          f"call={a!r} answer={b!r} radif_len={radif}; drawn {want!r} and "
          f"{tail!r}, seed {CL.seed()}")


def test_the_licence_needs_the_fraction_not_the_bare_count():
    print("\n4b. a run of two in an item of five is NOT a radif — the "
          "FRACTION is the licence's second condition (QF2's detector, "
          "`MISSING.md` M-179)")
    # THE MUTATION SWEPT AND NOTHING WENT RED (run #1171, 2026-08-30): QF2
    # drops `len(ps) / npairs >= need` from the licence and keeps the bare
    # count of two, and 80 checks — this file's own QF2 block included (the
    # `radif_min_pair_fraction is declared and non-trivial` checks far below,
    # which assert the CONSTANT exists and never run a draft through it) —
    # stayed green. The mutant is GENEROUS: it only ever REMOVES findings, so
    # a suite of clean-stays-clean and licensed-stays-licensed cases cannot
    # see it (doctrine 94). What can is the exact draft `_relation_findings`'
    # own docstring was written about: a repetend closing SOME pairs of MANY.
    #
    # ONE RUN, TWO DENOMINATORS, OPPOSITE VERDICTS — the fraction isolated as
    # the only moving part. Pairs A and B both close on one drawn word (2
    # pairs); with three more pairs beside them 2/5 = 40% sits UNDER the
    # declared 50% and the licence must refuse; the SAME four lines alone are
    # 2/2 = 100% and it must grant. Under QF2 the first case is licensed too, which reds
    # both halves of the refusal below while the control holds on either
    # tree — a check that cannot fail is the defect, so the kill was proven
    # by applying the mutation by hand before this shipped.
    # Drawn: five rhyme pairs, the first two closed by the same drawn word.
    tag = "test_floor/the_licence_needs_the_fraction"
    prs = _pairs(5, tag, words="4-8")
    (radif,) = [d["word"] for d in CL.draw_words(
        1, tag, where=lambda w: "'" not in w)]
    verse = [f"{_bare(l)} {radif}" for pr in prs[:2] for l in pr] \
        + [l for pr in prs[2:] for l in pr]
    check("a run closing 2 of 5 pairs earns NO licence — the count cleared "
          "and the fraction did not",
          find(verse, "RADIF_LICENSED", "AABBCCDDEE") is None,
          "40% against the declared 50%")
    f = find(verse, "REPEAT_IN_VERSE", "AABBCCDDEE")
    check("...and REPEAT_IN_VERSE still speaks about those pairs — the "
          "licence did not swallow real self-rhyme",
          f is not None and "under the declared" in f.evidence
          and f.severity == "note",
          f.evidence[:120] if f else "no REPEAT_IN_VERSE finding")
    check("...naming the run's own lines",
          f is not None and 1 in f.locations and 3 in f.locations,
          f.locations if f else "")
    # THE CONTROL, which must pass on BOTH trees: the identical four
    # radif lines with nothing beside them are 2/2 = 100%, so the licence GRANTS —
    # proving the refusal above tests the DENOMINATOR and not the licence's
    # existence.
    lic = find(verse[:4], "RADIF_LICENSED", "AABB")
    check("CONTROL: the same run at 2 of 2 pairs IS licensed — same words, "
          "different denominator, opposite verdict",
          lic is not None and "100%" in lic.evidence,
          lic.evidence[:90] if lic else "no RADIF_LICENSED finding")
    check("CONTROL: ...and REPEAT_IN_VERSE is silent there",
          find(verse[:4], "REPEAT_IN_VERSE", "AABB") is None)


def test_shared_suffix_needs_a_real_stem():
    print("\n5. the ending must be the WHOLE of the rhyme — every worked pair "
          "DECLARED, none chosen by eye")
    # THE OWNER'S RULING, 2026-08-24 (`MISSING.md` M-90): the finding fires
    # *"only when the ending is the whole of the rhyme"*.
    #
    # AND THIS SECTION IS THE GATE THE OWNER ASKED FOR, in their words:
    # *"you keep screwing this up you need to be gating this stuff instead of
    # shooting from the hip"*. Three example pairs were picked by eye in one
    # sitting and all three were wrong — a pair offered as a clean rhyme
    # whose spelled rime was the same on both sides, and two more built into
    # a fixture as clean on an ending that was the whole of the rhyme. So no
    # pair is written here at all: `lyric_harness.SHARED_ENDING_CASES` is the
    # declared table of worked pairs AND their verdicts, this drives the whole
    # of it, and adding an example means declaring what it must do.
    cases = _lh.SHARED_ENDING_CASES
    check("the case table is non-empty and carries BOTH verdicts, so this "
          "section cannot pass by examining one side of the rule",
          len(cases) >= 6
          and {v for _a, _b, v, _w in cases} == {
              _lh.ENDING_IS_THE_RHYME, _lh.ENDING_IS_NOT_THE_RHYME},
          f"{len(cases)} declared case(s)")
    wrong = []
    for a, b, want, why in cases:
        got, _suf, _detail = _lh.ending_carries_the_rhyme(a, b)
        if got != want:
            wrong.append(f"{a}/{b}: want {want}, got {got} — {why}")
    check("EVERY declared case answers as ruled — this is the whole gate, and "
          "a pair that disagrees names itself rather than hiding in a fixture",
          not wrong, "; ".join(wrong) if wrong else f"{len(cases)}/{len(cases)}")

    # AND THE VERDICTS REACH THE FINDING, which the table alone cannot say:
    # a predicate that answers correctly and is wired to nothing is this
    # repository's most-repeated defect.
    # The pairs are DRAWN, and the verdict that picks them is the engine's own
    # (`ending_carries_the_rhyme`): of many drawn rhyme pairs on a grammatical
    # ending, the first the engine rules CARRIES and the first it rules
    # SURVIVES are taken. The checks are what the table cannot say: that each
    # verdict reaches the finding.
    tag = "test_floor/shared_suffix_needs_a_real_stem"

    def verdict(pr):
        a, b = (CL.words_of(l)[-1] for l in pr)
        return _lh.ending_carries_the_rhyme(a, b)[0]
    fires = list(_first(
        _pairs(300, tag, extra=(_ending("ing", "ed", "ly"),),
               words="4-9"),
        lambda pr: verdict(pr) == _lh.ENDING_IS_THE_RHYME,
        "a rhyme pair whose ending is the whole of its rhyme", tag))
    f = find(fires, "SHARED_SUFFIX", "AA")
    check("a CARRIES pair reaches the finding, evidence and all",
          f is not None and "spelled rime" in f.evidence,
          f.evidence[:96] if f else "no SHARED_SUFFIX finding")
    silent = list(_first(
        _pairs(300, tag, extra=(_ending("s"),), words="4-9"),
        lambda pr: verdict(pr) == _lh.ENDING_IS_NOT_THE_RHYME
        and _lh.shared_ending(*(CL.words_of(l)[-1] for l in pr)),
        "a rhyme pair on a plural whose rhyme survives the ending", tag))
    check("a SURVIVES pair produces NO finding — the plural is incidental "
          "and the rhyme is in the stem",
          "SHARED_SUFFIX" not in codes(silent, "AA"),
          f"{[CL.words_of(l)[-1] for l in silent]}, seed {CL.seed()}")
    # THE MUTATION: without the spelled-rime condition the rule collapses back
    # to a shared ending alone, which is the defect M-90 opened on.
    survives_now = [(a, b) for a, b, v, _w in cases
                    if v == _lh.ENDING_IS_NOT_THE_RHYME
                    and _lh.shared_ending(a, b)]
    check("...and that is NOT vacuous: those pairs DO share a grammatical "
          "ending, so only the spelled-rime condition is holding them back",
          bool(survives_now), f"{survives_now}")


def test_cliche_pair():
    print("\n6. no cliche list unless one is declared; a user's own is enforced")
    tag = "test_floor/cliche_pair"
    (wa, wb), la, lb = _declared_pair_lines(1, tag, _where(words="4-9"))
    lines = [la[0], lb[0]]
    f = find(lines, "CLICHE_PAIR", "AA")
    # 2026-10-27, D6 on #519: the shipped list was a system lexical ban; it
    # is removed (2026-12-10), so with nothing declared no pair is charged.
    check("with no list declared, a rhyme pair files nothing",
          f is None, f"{f.evidence if f else ''} pair {wa}/{wb}, "
                     f"seed {CL.seed()}")
    # The list is a DECLARED COORDINATE (doctrine 1), not a module constant
    # the caller has to argue with. Until 2026-08-14 it was the only floor
    # threshold with no field to disagree in.
    d = FloorDeclaration()
    check("the cliche list is a declared coordinate, ABSENT by default",
          isinstance(d.cliche_pairs, frozenset) and len(d.cliche_pairs) == 0,
          f"FloorDeclaration.cliche_pairs, {len(d.cliche_pairs)} pairs "
          "(2026-10-27: was the shipped 30, which made an explicit equal "
          "list indistinguishable from no list)")
    # 3PO's finding on #627: the check compared CONTENTS against the shipped
    # list, so a user who declared exactly those 30 pairs was ignored. Absent
    # and explicit are told apart by the default, not by the contents; the
    # shipped list itself is removed (2026-12-10).
    equal = SlopFloor(decl=FloorDeclaration(
        cliche_pairs=frozenset([frozenset((wa, wb))])), qf=FLOOR.qf)
    e = [x for x in equal.check(lines, "AA") if x.code == "CLICHE_PAIR"]
    pair = "/".join(CL.words_of(l)[-1] for l in lines)
    check("a declared list holding this pair is enforced",
          bool(e) and pair in e[0].evidence,
          e[0].evidence[:120] if e else "the explicit list was ignored")
    check("...and it is DEFINITIONAL, not a measured threshold",
          "cliche_pairs" in CALIBRATION.get("definitional", []),
          "there is no percentile to move: the only disagreement available "
          "is which pairs are on the list")
    empty = SlopFloor(decl=FloorDeclaration(cliche_pairs=frozenset()),
                      qf=FLOOR.qf)
    check("declaring an empty list silences the check",
          not any(x.code == "CLICHE_PAIR" for x in empty.check(lines, "AA")),
          "the declaration is READ, not decorative")
    # the user's own list: the pair on these lines and one more, drawn
    (more,) = CL.draw_word_pairs(1, tag, "rhyme")
    swapped = SlopFloor(
        decl=FloorDeclaration(cliche_pairs=frozenset(
            [frozenset(CL.words_of(l)[-1] for l in lines),
             frozenset(more)])),
        qf=FLOOR.qf)
    g = [x for x in swapped.check(lines, "AA") if x.code == "CLICHE_PAIR"]
    check("a list the USER declares still fires, and does not borrow the "
          "removed stock list's FPR",
          bool(g) and "does not describe it" in g[0].evidence
          and "no measured rate behind it at all" in g[0].evidence,
          "the measured rate is a property of THIS set on THIS corpus "
          "(doctrine 22), so the finding disowns it the moment the set is "
          "replaced. Repinned 2026-09-05 (M-239): this line named ~~the "
          "6.35%~~, the 2026-08-14 150-400 point estimate; the shipped "
          "`song` row carried ~~7.64% over 200-400 since 2026-08-26~~ "
          "6.78% over 150-400 since 2026-09-24, and "
          "the finding now reads both band rows' rates off the rows rather "
          "than quoting a typed number")
    # WHAT THE FLAG IS NOT. The rate licenses it to fire; it does not make
    # the list a cliche detector, and the finding a writer reads has to say
    # so where they will see it.
    f = g[0] if g else None
    check("the finding states what it is NOT, not only what fired",
          f is not None and "WHAT IT IS NOT" in f.evidence
          and "does not say the rhyme is tired" in f.evidence,
          "a declared list names the pairs the person chose; it is not a "
          "cliche detector. (~~13.3% sensitivity, #254 of 15,409~~: the "
          "removed stock list's figures, 2026-12-10)")
    check("...and it names the missing rhyme test",
          f is not None and "no rhyme test" in f.evidence
          and "raw string-set membership" in f.evidence,
          "raw string-set membership: a listed pair fires whichever "
          "reading of its words is on the page")


def test_disowned_types_are_not_written_on_the_writers_pair():
    """#671 row 7 (BB8 6670984213, under #627 D6). The shipped 30 reached the
    grade report by a second road: the `trite` quotient, through the
    disowned `trite rhyme` schema, printed beside a FAILS on the writer's own
    two words -- with `homoioteleuton`, the old same-spelled-ending ban,
    beside it. R2's draft (6670845696 §2) through the real `song` verb."""
    import json
    import subprocess
    import tempfile
    from quality import relations as RL
    print("\n6a. no disowned type is written onto the writer's pair")
    # Read off the FIELD here, not through `RL.disowned`, so this check
    # stands on its own against a tree without that helper.
    disowned = sorted(n for n, s in RL.REGISTRY.items()
                      if s.normative in ("forbidden", "deprecated"))
    harness = os.path.join(HERE, "..", "lyric_harness.py")

    def grade(draft_lines):
        with tempfile.TemporaryDirectory() as tmp:
            draft = os.path.join(tmp, "c.txt")
            bp = os.path.join(tmp, "bp.json")
            with open(draft, "w") as fh:
                fh.write("\n".join(draft_lines) + "\n")
            subprocess.run([sys.executable, harness, "plan", "--seed=7",
                            "--form=open", "--lines=4",
                            "--input-format=literal", f"--fill={draft}",
                            f"--out={bp}"], check=True, capture_output=True)
            r = subprocess.run(
                [sys.executable, harness, "song", bp, draft,
                 "--input-format=literal", "--groups=2.endword,3.endword",
                 "--relations=A:schema:cluster consonance / skothending span",
                 "--subdivision", "4"], capture_output=True, text=True)
        rows = r.stdout.splitlines()
        result = [ln for ln in rows if ln.lstrip().startswith("lyric result:")]
        text = "\n".join(ln for ln in rows if ln not in result)
        return (r.returncode, text,
                json.loads(result[-1].split("lyric result:", 1)[1]) if result else {})

    # DRAWN 2026-12-02 (the owner's rule: no typed song text). The pair under
    # test is a perfect rhyme on an OPEN syllable: the dictionary says the two
    # words rhyme and end on a vowel, so the engine's cluster consonance (an
    # open syllable has no cluster to agree on) must fail it while the
    # disowned `trite` and same-ending schemas would both claim it. The
    # failure is the engine's verdict, not the dictionary's, so up to three
    # drawn candidates are tried and the first the engine fails is graded
    # (rule 4 of the draw protocol). A typed pair had to be re-pinned when the
    # dictionary's smoothed reading of one of its words moved (bug-hunt
    # finding 10); a drawn open-syllable pair has no cluster whatever a
    # reading says. The two outer lines are a drawn rhyme pair, the writer's
    # own first and last.
    tag = "test_floor/disowned_types_are_not_written_on_the_writers_pair"
    where = _where(words="5-9")
    common = _common(where)
    ph = CL.cmudict()

    def open_syllable(w):
        last = ph[w][-1]
        return last[-1].isdigit() and not last.startswith("ER")
    outer = _pairs(1, tag, words="5-9")[0]
    rhymes = CL.draw_word_pairs(
        3, tag, "rhyme", where=lambda w: w in common and open_syllable(w))
    for a, b in rhymes:
        mid = [_on(w, 1, tag, where)[0] for w in (a, b)]
        code, text, result = grade([outer[0], *mid, outer[1]])
        # The engine prints the end words as the lines spell them (a
        # capital "I"), the draw lower-cases them: compare lower-cased.
        fails = [ln for ln in text.splitlines()
                 if f"fails l2-l3 ({a}/{b})" in ln.lower()]
        if code == 3 and len(fails) == 2:
            break
    check("an open-syllable rhyme still FAILS the declared relation (no "
          "verdict moves)",
          code == 3 and len(fails) == 2,
          f"exit {code}, {len(fails)} FAILS lines, pair {a}/{b}, "
          f"seed {CL.seed()}")
    check("...and its relation list names no disowned type",
          fails and not any(n in ln for ln in fails for n in disowned),
          fails[0][:200] if fails else "")
    check("...while a type it does stand in is still listed",
          fails and all("perfect rhyme" in ln for ln in fails))
    ev = result.get("schema_instance_evidence") or {}
    check("the published evidence carries no record of a disowned type",
          not any(rec.get("schema_name") in disowned
                  for rec in ev.get("records", ())),
          "a disowned schema is not censused onto the writer's pair")
    check("...and names them as not requested, by the field",
          sorted(ev.get("population", {}).get("not_requested_schemas", ()))
          == disowned, str(ev.get("population", {}).get(
              "not_requested_schemas")))
    # The control: a pair the dictionary says shares neither rhyme nor
    # stressed vowel, nor its last sound (two words ending on the same
    # consonant are a slant rhyme the declared relation may accept). The
    # declared relation fails it too, and no disowned type nor `perfect
    # rhyme` may be written on it.
    a, b = next((x, y) for x, y in CL.draw_word_pairs(
        8, tag, "none", where=lambda w: w in common)
        if ph[x][-1].rstrip("012") != ph[y][-1].rstrip("012"))
    mid = [_on(w, 1, tag, where)[0] for w in (a, b)]
    code, text, _ = grade([outer[0], *mid, outer[1]])
    fails = [ln for ln in text.splitlines()
             if f"fails l2-l3 ({a}/{b})" in ln.lower()]
    check("the control, a pair with no rhyme and no shared vowel: exit 3, "
          "FAILS, and neither `perfect rhyme` nor a disowned type on it",
          code == 3 and fails and "perfect rhyme" not in fails[0]
          and not any(n in fails[0] for n in disowned),
          f"exit {code}; {fails[0][:160] if fails else 'no FAILS line'}; "
          f"pair {a}/{b}, seed {CL.seed()}")


def test_cliche_pair_may_only_reject_where_it_was_measured():
    print("\n6b. a declared CLICHE_PAIR list runs and rejects at every length")
    # The shipped list is silent since 2026-10-27 (D6 on #519) and removed
    # since 2026-12-10, so the length rules are read off a list the user
    # declared: a drawn rhyme pair plus one more.
    tag = "test_floor/cliche_pair_may_only_reject_where_it_was_measured"
    (wa, wb), la, lb = _declared_pair_lines(8, tag, _where(words="6-9"))
    # DRAWN 2026-12-10 (typed words, round 3): the list's second pair
    # ~~("x1", "x2")~~ is two drawn made-up words, which no drawn line holds.
    other = frozenset((CL.nonword(tag + "/other pair 1"),
                       CL.nonword(tag + "/other pair 2")))
    user = SlopFloor(decl=FloorDeclaration(
        cliche_pairs=frozenset([frozenset((wa, wb)), other])),
        qf=FLOOR.qf)

    def find(lines, code, scheme=None):
        return next((x for x in user.check(lines, scheme) if x.code == code),
                    None)
    # INSIDE A MEASURED CLICHE RATE: two lines closing on a declared pair's two
    # words, then a drawn rhyme pair, then drawn lines until the draft lands
    # in a range a `cliche_rate_rows()` row covers. ~~The `section` profile
    # EXACTLY~~ — that profile (one writer's poems) is removed (2026-12-07,
    # owner's ruling), and with it the stanza carry-over that let a quatrain
    # flag; the flag now needs a rate measured at this length.
    from quality.floor import cliche_rate_rows
    rows = cliche_rate_rows()
    tails = _pairs(8, tag, words="6-9")
    pad = list(CL.lines(40, tag + "/pad", where=_where(words="6-9")))[:20]

    def _rated(c):
        m = sum(len(FLOOR.qf._tokens(x)) for x in c)
        d = declaration_for(m)
        return d[0] is not None and d[1] and any(r.covers(m) for r in rows)
    inband = list(_first(
        ((x, y, *t, *pad[:k]) for x in la for y in lb for t in tails[:2]
         for k in range(len(pad) + 1)),
        _rated, "a draft inside a measured cliche rate's range", tag))
    n = sum(len(FLOOR.qf._tokens(x)) for x in inband)
    prof, exact = declaration_for(n)
    f = find(inband, "CLICHE_PAIR",
             "AABB" + "".join(chr(ord("C") + i) for i in range(len(inband) - 4)))
    check("inside a measured range it is a FLAG",
          exact and f is not None and f.severity == "flag",
          f"{n} tokens, profile {prof.name if prof else None}, exact={exact}, "
          f"severity={f.severity if f else None}")
    # Past every profile's reach: the branch where `check()` returns early and
    # CLICHE_PAIR used to be the ONLY flag the gate could still emit.
    # REPINNED 2026-09-04 (M-239): 1,634 tokens is COVERED now; "past every
    # profile's reach" is past 3,245, the lyric profile's upper limit.
    huge = inband + ["x " * 40] * 90
    m = sum(len(FLOOR.qf._tokens(x)) for x in huge)
    pr, ex = declaration_for(m)
    fs = user.check(huge, None)
    g = [x for x in fs if x.code == "CLICHE_PAIR"]
    check("past every profile's reach it still RUNS",
          pr is None and g,
          f"{m} tokens, profile None; the membership test is length-blind "
          f"and nothing about it changed")
    # REPINNED 2026-12-07 (owner's ruling, "Always block"): ~~...but it may
    # not reject there~~. The list is the person's own rule, not a
    # measurement, so the song's length does not decide it.
    check("...and it rejects there too: a pair on the person's own list "
          "blocks at any length",
          g and g[0].severity == "flag",
          "~~MEASURED 2026-08-14: 14.74% of the 285 corpus items in this "
          "bucket fire it, against 6.35% in band.~~ Repinned 2026-09-05 "
          "(M-239): that 285-item bucket was the corpus outside the "
          "2026-08-14 BAND table; under the live table no corpus item sits "
          "outside 4-3,245 tokens, so the rate out here is not merely "
          "different — it is UNMEASURED, which is the stronger form of the "
          "same reason. ~~An unmeasured rate may not carry a rejection "
          "(doctrine 22)~~: the person's list rests on no rate")
    check("...and it is the ONLY flag the gate emits there",
          {x.code for x in fs if x.severity == "flag"} == {"CLICHE_PAIR"},
          "OUT_OF_CALIBRATED_LENGTH returns before every length-sensitive "
          "check; REPEAT_IN_VERSE stays a flag on purpose, since a word "
          "rhymed with itself needs no calibration")
    # And the announcement has to be TRUE. It said "every finding below is
    # downgraded to a note" while `_relation_findings` hardcoded a flag.
    # REPINNED 2026-09-01 (MISSING.md M-193): `inband` plus a 40-word line
    # is ~69 tokens, which the `short` profile now COVERS exactly, so the
    # stretch that used to land between the section and song bands lands
    # inside a measured range. Ten words puts it at ~42 tokens — reached by
    # the section profile's tolerance band and by the short profile's, and
    # covered by neither — which is the extrapolated case this check is
    # about, with the cliche pair the next two checks read still in it.
    # REPINNED 2026-09-04 (M-239): ~~42 tokens, between profiles~~ — every
    # sheet length is covered exactly now, so the extrapolated branch is
    # reached by narrowing the lyric profile in process (200-400 at 1.25x)
    # and stretching the fixture to ~450 tokens, inside the band and outside
    # the measured range.
    stretched = inband + ["x " * 40] * 10
    s_tok = sum(len(FLOOR.qf._tokens(x)) for x in stretched)
    with _narrowed_lyric(200, 400, 1.25):
        sp, sx = declaration_for(s_tok)
        ext = find(stretched, "EXTRAPOLATED_LENGTH")
        sf = find(stretched, "CLICHE_PAIR")
    check("a length between profiles is announced as extrapolated (reached "
          "under `_narrowed_lyric`; the shipped table has no such length)",
          sp is not None and not sx and ext is not None,
          f"{s_tok} tokens, profile {sp.name if sp else None}, exact={sx}")
    check("the extrapolation banner names which checks still ran",
          ext is not None and "REPEAT_IN_VERSE" in ext.evidence
          and "CLICHE_PAIR" in ext.evidence
          and "may not reject" in ext.evidence,
          "it claimed 'every finding below is downgraded to a note' and that "
          "was false — `_relation_findings` is appended AFTER `sev()` and "
          "hardcoded a flag — and false in the direction that makes a "
          "surviving flag look impossible")
    # REPINNED 2026-12-07 (owner's ruling, "Always block"): ~~the banner
    # says CLICHE_PAIR is downgraded and it is a note~~.
    check("...and the banner's claim now matches the severity emitted",
          sf is not None and sf.severity == "flag"
          and "CLICHE_PAIR is not downgraded" in ext.evidence,
          f"severity={sf.severity if sf else None}")
    oob = find(huge, "OUT_OF_CALIBRATED_LENGTH")
    check("the out-of-range banner does too",
          oob is not None and "REPEAT_IN_VERSE" in oob.evidence
          and "CLICHE_PAIR" in oob.evidence,
          "a reader of the finding can tell which of the relation checks "
          "can still fail them")


#: The five codes the two removed checks emitted (owner's ruling, 22 Nov 2026).
REMOVED_CODES = {"LEXICAL_MONOTONY", "LEXICAL_REPETITION_DECLARED",
                 "MATTR_WINDOW_UNCALIBRATED", "ANAPHORA_OVERLOAD",
                 "ANAPHORA_DECLARED"}


def test_anaphora():
    print("\n7. repeated line openings are not a finding")
    # REPINNED 2026-11-22 (owner's ruling): ~~a 100% shared opening fires
    # ANAPHORA_OVERLOAD, and it lists every offending line~~. The
    # same-first-word check is removed: its only evidence was one comparison
    # of 152 sonnets with 40 machine-written ones, never made for songs. A
    # writer may open every line on one word and the floor says nothing.
    tag = "test_floor/anaphora"
    where = _where(words="6-9")
    word, same = _alike(4, tag, where, end=False)
    got = codes(same)
    check("four lines opening on one word raise no opening finding",
          not (got & REMOVED_CODES),
          f"codes: {sorted(got)}; opening word {word!r}, seed {CL.seed()}")
    firsts, varied = set(), []
    for l in CL.lines(40, tag, where=where):
        if CL.words_of(l)[0] not in firsts and len(varied) < 4:
            firsts.add(CL.words_of(l)[0])
            varied.append(l)
    check("varied openings raise none either",
          len(varied) == 4 and not (codes(varied) & REMOVED_CODES),
          f"seed {CL.seed()}")


def test_anaphora_is_a_note_about_a_figure():
    print("\n8. a repeated opening is the writer's figure, and the floor "
          "reads none")
    # REPINNED 2026-11-22: ~~the evidence says deliberate anaphora is a
    # figure~~. The judgement is handed back entirely: the floor has no
    # opening reader, and the lines a plan requires to open alike, which the
    # reviser used to hand it, change nothing.
    _word, same = _alike(2, "test_floor/anaphora_is_a_note_about_a_figure",
                         _where(words="6-9"), end=False)
    check("the floor has no reader of line openings left",
          not hasattr(SlopFloor, "_anaphora"))
    told = SlopFloor(qf=FLOOR.qf)
    told.declared_opening_classes = ((0, 1),)
    told.declared_lexical_classes = ((0, 1),)
    check("declared repeats are read by nothing: the findings are the same "
          "with and without them",
          [vars(f) for f in told.check(same)]
          == [vars(f) for f in FLOOR.check(same)])


def test_thresholds_are_declared_not_hidden():
    print("\n9. every threshold lives in the declaration")
    d = FloorDeclaration()
    defn = set(CALIBRATION["definitional"]) | set(
        CALIBRATION.get("policy", ()))
    valued = {k for k, v in d.__dict__.items() if v is not None}
    check("every threshold with a default value is a declared definition",
          valued == defn,
          f"valued: {sorted(valued)}; definitional-or-policy: "
          f"{sorted(defn)} — every "
          f"other field is None and takes the profile's measurement, so the "
          f"defaults assert nothing")
    # REPINNED 2026-11-22: ~~ANAPHORA_OVERLOAD and `anaphora_max`, on four
    # lines that all open with "And"~~ — the same-first-word check is removed, so the grammar-word
    # check carries this claim, on four lines that are 60% grammar words
    # (the lyric row's cut at 40 words is about 51%).
    # Drawn: four lines, 60% or more grammar words each by the floor's own
    # tagger (the extractor's `function_word_ratio`, the feature and not the
    # finding), whose length the profile reaches.
    # REPINNED 2026-12-07: ~~the grammar-word check carries this claim~~ —
    # FUNCTION_WORD_HEAVY is removed (owner's ruling, 7 Dec 2026). A draft of
    # grammar-heavy lines raises nothing for it now.
    tag = "test_floor/thresholds_are_declared_not_hidden"
    heavy = _function_heavy(4, tag, words="6-9")
    check("a grammar-heavy draft raises no function-word finding: the check "
          "is removed",
          "FUNCTION_WORD_HEAVY" not in codes(heavy), f"seed {CL.seed()}")

    # A DECLARED COORDINATE NOTHING READS IS DECORATION, which is this repo's
    # own recurring failure mode ("BUILT AND NEVER WIRED", CLAUDE.md).
    # REPINNED 2026-11-22: ~~the declared MATTR window reaches the statistic,
    # and the finding names which statistic it computed (TTR at window 50,
    # MATTR at 20)~~. The word-variety check is removed, and its window and
    # cut with it, so there is no coordinate left to decorate: the fields are
    # gone rather than kept unread.
    import dataclasses
    names = {f.name for f in dataclasses.fields(FloorDeclaration)}
    gone = {"mattr_window", "mattr_min", "anaphora_max",
            "function_word_ratio_max"}
    check("the declaration keeps no field for a removed check",
          not (names & gone), f"still declared: {sorted(names & gone)}")
    check("...and CALIBRATION keeps no record of the removed window",
          "mattr_window" not in CALIBRATION
          and not (gone & set(CALIBRATION["definitional"])),
          f"definitional: {CALIBRATION['definitional']}")


def test_length_is_a_coordinate():
    print("\n9b. a threshold measured at one length is not used at another")
    from quality.floor import PROFILES, declaration_for
    # REPINNED 2026-12-07 (owner's ruling): ~~the 4-line and 14-line
    # profiles disagree about what is normal~~ — both were measured on one
    # writer's poems and are removed. The point survives inside the one live
    # profile: `lyric`'s cuts are curves in ln N, so the cut applied at 33
    # tokens is not the cut applied at 118. (REPINNED 2026-11-22:
    # ~~anaphora_max~~ is removed with its check, and 2026-12-07 the
    # grammar-word cut with its; the line-length cut makes the same point.)
    lyr = [p for p in PROFILES if p.name == "lyric"][0]
    at33 = lyr.threshold("line_length_cv_min", 33)
    at118 = lyr.threshold("line_length_cv_min", 118)
    check("one profile disagrees with itself about what is normal at two "
          "lengths: its line-length cut is a function of length",
          at33 != at118,
          f"line_length_cv_min: {at33:.4f} at 33 tokens vs {at118:.4f} at "
          f"118")
    # ~~a 33-token text picks the 4-line profile; a 118-token text picks
    # the 14-line profile~~ — REPINNED 2026-12-07: no stanza profile is
    # left, so a four-line draft of 33 tokens and a fourteen-line draft of
    # 118 are graded on `lyric`, exactly, with or without the line count.
    for tok, n_lines in ((33, 4), (118, 14)):
        got = [declaration_for(tok), declaration_for(tok, n_lines)]
        check(f"a {n_lines}-line draft of {tok} tokens is graded on `lyric`, "
              f"exactly — no profile of one writer's poems is left to claim "
              f"it by its line count",
              all(p is not None and p.name == "lyric" and e for p, e in got),
              ", ".join(f"{p.name if p else None}/{e}" for p, e in got))
    # 3000 -> 3300 tokens, 2026-09-04 (MISSING.md M-239): the lyric profile
    # covers up to 3,245, the corpus's longest item; past it nothing reaches.
    p, exact = declaration_for(3300)
    check("a length no profile reaches is refused, not extrapolated",
          p is None and not exact)
    # ~~40 tokens, between profiles~~ -> covered EXACTLY by the lyric profile
    # since M-239; the inexact branch is reached by narrowing it in process.
    p, exact = declaration_for(40)
    check("40 tokens, once between two bands, is served EXACTLY now",
          p is not None and exact and p.name == "lyric",
          f"profile={p.name if p else None}, exact={exact}")
    with _narrowed_lyric(200, 400, 1.25):
        p, exact = declaration_for(450)
    check("a length between profiles is served but marked inexact (under "
          "`_narrowed_lyric`, since the shipped table has no such length)",
          p is not None and not exact, f"profile={p.name}, exact={exact}")

    # the load-bearing behaviour: an extrapolated finding may not reject
    #
    # REPINNED 2026-09-05 (M-239). This block sat behind a bare
    # `if pr is not None and not ex:` and, since the length-curve adoption
    # covered 4-3,245 tokens EXACTLY, that guard was False every run: the
    # three checks below had not executed since 2026-09-04 and the section
    # printed as green without them (doctrine 94 — a silently skipped check
    # is worse than a red one, because nothing says it went). The fixture is
    # unchanged, so what it proved is unchanged; what moved is HOW the branch
    # is reached — the same `_narrowed_lyric(200, 400, 1.25)` the rest of
    # this file uses to reach the tolerance-band branches. ~~At 75 tokens with
    # the sheet row narrowed away, `gap()` hands the text to `sonnet` inside
    # its 2.0x band (54-252) and outside its measured 108-126~~ — REPINNED
    # 2026-12-07: that row is removed (owner's ruling), and under the old
    # 200-400 narrowing nothing reaches ~75 tokens at all. The lyric row is
    # narrowed to 100-400 at 2.0x instead (reach 50-800), so the text sits
    # inside its tolerance band and below its measured range: extrapolated,
    # which is the state these three checks are about. The premise is now a
    # CHECK of its own, so if the branch stops being reachable this section
    # goes red instead of quietly shrinking.
    # Drawn: two twelve-word lines, mostly grammar words, each three times
    # over (the shape of the typed fixture this replaces: repeated lines, one
    # line length).
    x, y = _function_heavy(2, "test_floor/length_is_a_coordinate",
                           words="12-12")
    long_bad = [x] * 3 + [y] * 3
    tok = sum(len(FLOOR.qf._tokens(x)) for x in long_bad)
    with _narrowed_lyric(100, 400, 2.0):
        pr, ex = declaration_for(tok)
        fs = FLOOR.check(long_bad)
    check("the extrapolated branch is REACHED, so the three checks below "
          "are not silently skipped (under `_narrowed_lyric(100, 400, 2.0)`; "
          "the shipped table covers this length exactly)",
          pr is not None and not ex,
          f"{tok} tokens, profile {pr.name if pr else None}, exact={ex}")
    # The five LENGTH-CALIBRATED checks are downgraded because their
    # thresholds were extrapolated. CLICHE_PAIR is downgraded too, and
    # for a different reason (see test 6b): it borrows no percentile, but
    # the false-positive rate that lets it reject was only ever measured
    # in the band rows. Self-rhyme, radif and shared suffix keep their
    # severity. (REPINNED 2026-11-20: a self-rhyme is now a note at every
    # length, so SHARED_SUFFIX is what is left to carry a flag here.)
    # REPINNED 2026-11-22: ~~LEXICAL_MONOTONY, ANAPHORA_OVERLOAD~~ are
    # removed (owner's ruling); three length-calibrated checks remain.
    sized = {"UNIFORM_LINE_LENGTH", "PREDICTABLE_RHYME", "CLICHE_PAIR"}
    bad = [f.code for f in fs
           if f.code in sized and f.severity == "flag"]
    check("no length-calibrated flag survives extrapolation", not bad,
          f"{tok} tokens, profile {pr.name if pr else None}, "
          f"{len(fs)} finding(s); "
          f"{'flags left: ' + str(bad) if bad else 'none left'}")
    check("...and the downgrade was not vacuous: at least one "
          "length-calibrated finding IS present, as a note",
          any(f.code in sized and f.severity == "note" for f in fs),
          f"{sorted((f.code, f.severity) for f in fs)}")
    check("length-independent findings keep their severity: a self-rhyme "
          "is a note at any length, never a flag",
          all(f.severity == "note" for f in fs
              if f.code == "REPEAT_IN_VERSE")
          and any(f.code == "REPEAT_IN_VERSE" for f in fs),
          f"{sorted((f.code, f.severity) for f in fs)}")
    check("the extrapolation is announced",
          "EXTRAPOLATED_LENGTH" in {f.code for f in fs})

    # and no length-sensitive check may run outside a profile. REPINNED
    # 2026-11-22: ~~MATTR, the check that silently changes statistic~~ is
    # removed; the two that remain and would fire on this text are asked.
    huge = ["x " * 40] * 90
    c = {f.code for f in FLOOR.check(huge)}
    check("outside every profile the length-sensitive checks do not run",
          not ({"UNIFORM_LINE_LENGTH"} & c)
          and "OUT_OF_CALIBRATED_LENGTH" in c,
          f"codes: {sorted(c)}")


def test_calibration_block_is_honest():
    print("\n10. the calibration block cannot silently overclaim")
    for key in ("calibrated", "positive_class", "negative_class", "form",
                "language", "rule", "known_limits"):
        check(f"CALIBRATION declares {key!r}", key in CALIBRATION)
    if CALIBRATION.get("calibrated"):
        profs = CALIBRATION.get("profiles", {})
        defn = set(CALIBRATION.get("definitional", ()))
        d = FloorDeclaration()
        check("every profile records its own thresholds — percentiles or "
              "length curves (`Profile.keys()`, M-239)",
              profs and all(p.keys() for p in profs.values()),
              ", ".join(f"{n}:{len(p.keys())}" for n, p in profs.items()))
        # the load-bearing direction: a threshold cannot be added to the
        # declaration without being either measured or explicitly definitional
        #
        # THREE LISTS SINCE 2026-08-23, and the third was earned by this very
        # check failing. The length gate added `uncalibrated_length` and
        # `require_exact_length`, and they are NEITHER measured NOR
        # definitional: they are not thresholds at all — they compare against
        # nothing, no measurement could move them, and they select BEHAVIOUR
        # where the measurements do not reach. Widening `definitional` to
        # swallow them would have been exactly the category error this check
        # exists to catch, and would have left a reader looking for the
        # calibration run that set a policy.
        policy = set(CALIBRATION.get("policy", ()))
        measured = {k for p in profs.values() for k in p.keys()}
        untraceable = [k for k in d.__dict__
                       if k not in measured and k not in defn
                       and k not in policy]
        check("no threshold can hide outside the THREE lists",
              not untraceable,
              f"untraceable: {untraceable}" if untraceable else
              f"{len(measured)} measured, {len(defn)} definitional, "
              f"{len(policy)} policy, 0 unaccounted")
        check("and every POLICY entry says what it selects and why it is not "
              "a number a corpus could answer — an unexplained policy field "
              "reads exactly like a threshold nobody calibrated",
              policy and all(
                  isinstance(v, str) and len(v) > 80
                  for v in CALIBRATION.get("policy", {}).values()),
              f"{len(policy)} policy field(s): {sorted(policy)}")
        # AMENDED 2026-08-11. This read `all(p.measured_auc for p in ...)` --
        # every profile must record an AUC -- which was true while every
        # profile came from the same human-vs-generated pair. The `song`
        # profile does not: this repo has no generated song class, so it has no
        # AUC and CANNOT have one, and the old assertion would have been
        # satisfied by borrowing the sonnet's. What has to hold is weaker and
        # more useful: every profile records EVIDENCE, and says which KIND.
        missing = [n for n, p in profs.items()
                   if not p.measured_auc and not p.held_out_fpr]
        check("each profile records evidence of one kind or the other",
              not missing,
              "; ".join(
                  f"{n}: " + (", ".join(f"{k}={v}" for k, v in
                                        p.measured_auc.items())
                              if p.measured_auc else
                              "no generated class; held-out FPR " +
                              ", ".join(f"{k}={v[0]:.2f}%" for k, v in
                                        p.held_out_fpr.items()))
                  for n, p in profs.items()))
        liars = [n for n, p in profs.items()
                 if p.n_generated == 0 and p.measured_auc]
        check("a profile with no generated class claims no separation",
              not liars,
              f"claiming an AUC without a negative class: {liars}" if liars
              else "n_generated=0 implies measured_auc={} — an AUC is a "
                   "statement about two classes and there is only one")
        unsourced = [n for n, p in profs.items()
                     if p.n_generated == 0 and not p.source]
        check("a profile whose only evidence is a false-positive rate names "
              "the text that rate was measured on",
              not unsourced, f"unsourced: {unsourced}" if unsourced else
              "doctrine 22: an FPR is a coordinate of the population it was "
              "measured on")
        # REPINNED 2026-12-07: ~~`section` stays silent rather than
        # reusing the 14-line profile's cut~~ — both rows are removed
        # (owner's ruling). `short` is the row that measured none: M-193's
        # stage B refused the cut (its 95th percentile was the statistic's
        # own ceiling), and the row may not fill the gap with `song`'s.
        check("a profile cannot borrow a threshold it never measured",
              "predictable_pair_fraction_max" not in profs["short"].keys()
              and "predictable_pair_fraction_max" in profs["song"].keys(),
              "the short profile stays silent on PREDICTABLE_RHYME rather "
              "than reusing the song cut beside it")
        check("checks that failed their expectation are recorded too",
              "BACKWARDS" in CALIBRATION.get("failed_expectations", ""),
              "a gate that only shows its working results is advertising")
    # THE PROVISIONAL PATH, EXERCISED RATHER THAN ASSERTED. This sat in an
    # `else:` on `CALIBRATION["calibrated"]` and read `check("an uncalibrated
    # block is marked provisional", True, ...)` until 2026-08-23 (doctrine
    # 17). The shipped tree IS calibrated, so the branch was dead -- and had
    # it ever run it could only have passed, because nothing in it read the
    # banner it was making a claim about. It is now hoisted out of the branch
    # and run every time, against a CALIBRATION whose flag is flipped for the
    # length of the call.
    def _banner():
        buf = io.StringIO()
        SlopFloor(FloorDeclaration()).banner(buf)
        return buf.getvalue()

    was = CALIBRATION.get("calibrated")
    try:
        CALIBRATION["calibrated"] = False
        said = _banner()
    finally:
        CALIBRATION["calibrated"] = was
    check("an uncalibrated block is marked provisional — the banner says so "
          "in the run's own output, not in a comment",
          "PROVISIONAL" in said and "outside a guessed range" in said,
          [ln.strip() for ln in said.splitlines() if ln.strip()][:1])
    check("...and a CALIBRATED block does not print it, so the warning means "
          "something when it appears",
          "PROVISIONAL" not in _banner(),
          "CALIBRATION['calibrated'] is %r in the shipped tree" % (was,))


def test_predictability_is_demoted():
    print("\n11. the note stays a note after the number moved in its favour")
    # Drawn: two rhyming pairs, each one the floor's predictability feature
    # reads above its 0.90 axis, the four inside the `lyric` profile
    # (~~the `section` profile~~, removed 2026-12-07).

    # ~~THIS FIXTURE FIRES NOTHING~~ under the default, and until 2026-08-14
    # that made every pin in this section VACUOUS: `fs` was empty, `all()`
    # over it was True, and "its evidence states the failed replication"
    # asserted nothing about any string. Doctrine 76 one layer in: a pin is
    # only as good as the demonstration that it could have failed. The
    # declared threshold below is what makes the finding fire, and the
    # `len(fs) == 1` premise is what proves it did.
    # REMOVED 2026-12-07 with the section/sonnet profiles (owner's ruling):
    # "the section profile emits no PREDICTABLE_RHYME to pin" — it pinned
    # that the quatrain profile measured no `predictable_pair_fraction_max`
    # and so did not run the check. That profile is gone; at a quatrain's
    # length `lyric`'s cut is the statistic's ceiling, which §15 derives
    # from the row.
    lines = _predictable_quatrain("test_floor/predictability_is_demoted")

    # The same lines under a DECLARED threshold -- both pairs sit above the
    # shipped 0.90 axis, so the finding fires and its real evidence string
    # can be read.
    decl = FloorDeclaration(predictable_pair_fraction_max=0.8333)
    fs = [f for f in SlopFloor(decl).check(lines, "AABB")
          if f.code == "PREDICTABLE_RHYME"]
    check("a declared threshold makes the finding fire, so these pins bite",
          len(fs) == 1, f"{len(fs)} finding(s)")
    check("PREDICTABLE_RHYME is a note, never a flag",
          all(f.severity == "note" for f in fs) and bool(fs),
          "doctrine 7 -- a floor may not order the region it already passed. "
          "This is the reason it may not reject, and it does not depend on "
          "the AUC: the severity is unchanged by the 2026-08-14 repin below")
    # REPINNED 2026-09-14: 0.648 -> 0.638 with the tokenizer normalization
    # (`test_discriminate.PINNED["abs_exp2"]["joint_solo"]` moved with every
    # other pin that day); the string and this check move together.
    # ~~"0.638"~~ READ FROM THE PIN 2026-09-26: the literal here followed that
    # pin BY HAND, and when it moved twice more (M-293, 2026-09-17; M-314,
    # 2026-09-25 -> 0.645) neither this check nor floor.py's string was told,
    # so both went on agreeing with each other about a figure no instrument
    # produced. The rendered pin is now parsed out of test_discriminate.py
    # (ast, no import), so the next move of the pin turns THIS check red.
    # FROZEN 2026-10-27: Experiment 2 (human against model-generated sonnets)
    # is deleted with the generated arm of `discriminate.py` (owner-approved
    # deletion of the human-versus-model comparison), so `abs_exp2` is no
    # longer in test_discriminate.PINNED and no instrument reproduces this
    # figure. floor.py's evidence keeps quoting it as the record of the last
    # measurement (M-314, 2026-09-25), and this check holds the string to
    # that record so it cannot drift silently either.
    # REPINNED 2026-12-07: ~~the evidence carries the last cold
    # predictability-only AUC (0.645) and the ten-feature joint (0.967)~~ —
    # both were figures of the one-writer comparison, and the owner ruled
    # that no engine output rests on one writer. The note quotes neither now.
    check("its evidence quotes no figure of the one-writer comparison",
          all("0.645" not in f.evidence and "0.967" not in f.evidence
              for f in fs) and bool(fs),
          "removed 2026-12-07 with the comparison's other figures")
    check("and does not still carry the superseded warm figure",
          all("0.560" not in f.evidence for f in fs) and bool(fs),
          "REPINNED 2026-08-14: 0.560 was a warm reading and 'which is "
          "chance' was arithmetic on it")


def test_out_of_domain_is_announced():
    print("\n12. running outside the calibration domain is stated, not hidden")
    import io
    buf = io.StringIO()
    FLOOR.report(list(_pairs(1, "test_floor/out_of_domain_is_announced")[0]),
                 "AA", stream=buf)
    text = buf.getvalue()
    check("the report names the calibration corpora",
          CALIBRATION["positive_class"] in text)
    check("the report names the validity limit",
          "NOT validated" in text, "one form, one language, one generator")
    # DELETED 2026-12-10 (owner: a check that never runs goes): ~~if not
    # CALIBRATION.get("calibrated"): check("an uncalibrated run prints the
    # provisional banner", "PROVISIONAL" in text)~~. `floor.CALIBRATION`
    # declares "calibrated": True, so the branch was never taken.


FIXTURES = os.path.join(HERE, "fixtures")


@functools.lru_cache(maxsize=None)
def _anaphoric_sheet():
    """The anaphoric example sheet's 26 body lines, drawn at the run's seed by
    `fixtures/draw_anaphoric.py` and checked for the shape §13–§17 rely on
    (and that no line is a whole line of the collection)."""
    sys.path.insert(0, FIXTURES)
    try:
        import draw_anaphoric as DA
    finally:
        sys.path.remove(FIXTURES)
    lines, _header = DA._build()
    DA._check(lines)
    return tuple(lines)


def _sheet(name):
    """A lyric sheet's body lines — the unit the song profile was calibrated
    on. The one sheet is the drawn anaphoric sheet."""
    assert name == ANAPHORIC, name
    return list(_anaphoric_sheet())


ANAPHORIC = "the drawn anaphoric sheet"


def test_the_floor_runs_on_a_song():
    print("\n13. the length-sensitive half runs on a song-length lyric")
    from quality.floor import declaration_for
    for name, n_lines in ((ANAPHORIC, 26),):
        ls = _sheet(name)
        tok = sum(len(FLOOR.qf._tokens(x)) for x in ls)
        prof, exact = declaration_for(tok)
        check(f"{name} lands in the lyric-sheet profile, exactly (M-239; "
              f"it landed in `song` from 2026-08-11 to 2026-09-04)",
              prof is not None and prof.name == "lyric" and exact,
              f"{len(ls)} lines, {tok} tokens -> "
              f"{prof.name if prof else None}, exact={exact}")
        check(f"{name} gets a length-sensitive verdict",
              "OUT_OF_CALIBRATED_LENGTH" not in codes(ls),
              "before 2026-08-11 the example songs got OUT_OF_CALIBRATED_"
              "LENGTH and the entire length-sensitive half of the floor sat "
              "out on the only song-length fixture this project had")
        check(f"{name} really has {n_lines} lines", len(ls) == n_lines)


def test_the_song_profile_was_not_tuned_to_the_examples():
    print("\n14. the thresholds were not chosen to make the examples pass")
    # THE POINT OF THIS TEST. A profile whose cuts were picked so that the
    # repo's own showcase lyrics come out clean would be worthless and would
    # look identical to a good one from the outside. So the guard is pinned to
    # the outcome that a tuned profile could not have produced: the harness's
    # flagship example song FAILS its own gate, on a check whose threshold is
    # the corpus's 95th percentile and nothing else.
    #
    # REPINNED 2026-11-22 (owner's ruling): the check that made this control
    # is removed. ~~The fixture trips ANAPHORA_OVERLOAD (13 of its 26 lines
    # open with 'I', 50% against the lyric curve's 0.3050 at 221 tokens), and
    # it is a flag, not a note.~~ The example now passes for the reason the
    # owner gave: opening many lines on one word was never shown to mark a
    # machine. What stands is that the fixture is still GRADED (its length
    # checks run), and the row pin below.
    ls = _sheet(ANAPHORIC)
    fs14 = FLOOR.check(ls)
    check("the fixture no longer trips the removed same-first-word check",
          not ({f.code for f in fs14} & REMOVED_CODES),
          f"codes: {sorted({f.code for f in fs14})}")
    check("...and it is still graded at its length, not skipped",
          "OUT_OF_CALIBRATED_LENGTH" not in {f.code for f in fs14},
          "the lyric profile covers 221 tokens exactly")
    from quality.floor import PROFILES
    song = [p for p in PROFILES if p.name == "song"][0]
    # `mattr_min` PINS A WINDOW AS WELL AS A PERCENTILE, and until 2026-08-14
    # nothing here said so. 0.7226 is the 5th percentile of MATTR computed at
    # `quality.features.MATTR_WINDOW` = 50 tokens (REPINNED 2026-11-22:
    # ~~`FloorDeclaration.mattr_window`~~, removed with the grader's
    # word-variety check, owner's ruling); at another window it is the
    # 5th percentile of a different statistic and this equality would fail for
    # a reason that has nothing to do with the corpus. The band is a
    # coordinate of the window too -- at window 20 the band rule returns
    # 100-350 (2,953 items, 132 authors) rather than the 150-400 / 1,859 /
    # 108 quoted below, so the OTHER four thresholds move with it as well.
    # The sweep, the admissible set [1,22] u [40,93] and the reason 50 is
    # kept rather than retuned are in `QualityFeatures._mattr`'s docstring
    # (~~`quality.floor.CALIBRATION["mattr_window"]`~~, removed 2026-11-22).
    # REPINNED 2026-08-22, `mattr_min` ONLY: 0.7128 -> 0.7118, and it is a
    # READER FIX and not a load. `features.py._tokens` matched `[A-Za-z'\-]+`
    # until 2026-08-21, so a hyphenated dialect word was two tokens and an accented one was a
    # letter short; MATTR is a TYPE-token ratio and was being computed over a
    # text nobody printed. The eng token total falls -0.420% as fragments
    # merge back into words, and the band's 5th percentile follows.
    #
    # THE OTHER FOUR RE-DERIVE EXACTLY, which is what makes this one
    # coordinate moving rather than the set being re-adopted: MATTR is the
    # only one of the five that counts TYPES, so it is the only one a
    # tokenisation change can touch.
    #
    # THIS CHECK DID NOT FIND IT AND COULD NOT: it pins the CONSTANT against
    # itself, so it moves only when someone edits `floor.py`. The drift was
    # found by `quality/pin_sweep.py` (`MISSING.md` M-21) through
    # `expected_drift.py`, which re-DERIVED (deleted 2026-11-29 with the
    # comparator fingerprint). A pin and a re-derivation are
    # different instruments and this file holds the first kind.
    # REPINNED 2026-09-24 WITH THE BAND: the N-relation comparator (M-309,
    # #375; PR #380) moved the five-check band rule's answer back to 150-400
    # (the 150-200 predictability sub-bin now clears), so the set was
    # re-adopted: ~~(200, 400, 2231)~~, mattr ~~0.717809720727355~~, fwr
    # ~~0.47871873227323464~~, cv ~~0.11080070804250827~~; anaphora and
    # predictability unmoved (the run's saved files were deleted with
    # quality/results/ on 2026-12-09).
    # RE-RECORDED 2026-10-04 (the Otterbein / M-25 closing sitting): the
    # superseded `song` profile's ~~is never applied~~ five percentiles are
    # never applied (M-239), but its BAND still sets CLICHE_PAIR's flag range
    # through `floor.cliche_rate_rows()` -- this re-recording made CLICHE_PAIR
    # a NOTE on lyric sheets of 351-400 tokens (corrected 2026-10-05;
    # `MISSING.md` M-318 parks its re-measure and records the correction).
    # Its constants are re-derived at each closing sitting, and this pins
    # what that sitting wrote: ~~(150, 400,
    # 3533)~~ -> (150, 350, 3251), mattr ~~0.7127694818441452~~, fwr
    # ~~0.4776852961798566~~, anaphora ~~0.3000~~, cv ~~0.10939281388850974~~,
    # predictability ~~0.9285714285714286~~. (The sitting's saved files were
    # deleted with quality/results/ on 2026-12-09.)
    check("the five song thresholds are the recorded corpus percentiles",
          song.percentiles == {"mattr_min": 0.7058043299534118,
                               "function_word_ratio_max": 0.4806227538486295,
                               "anaphora_max": 0.3086080586080586,
                               "line_length_cv_min": 0.10734042428432794,
                               "predictable_pair_fraction_max": 0.9333333333333333}
          and (song.lo, song.hi, song.n_human) == (150, 350, 3251),
          "RE-RECORDED 2026-10-04 at the Otterbein / M-25 closing sitting: "
          "150-350 tokens, 3,251 items; the profile's percentiles are "
          "superseded and never applied, and its band still sets "
          "CLICHE_PAIR's flag range. ~~RE-ADOPTED 2026-09-24 under the "
          "N-relation comparator: "
          "full 200-seed derivation, 150-400 tokens, 3,533 items~~, "
          "MATTR window50, from the committed provenance-verified rows. "
          "~~2026-09-15: 200-400 tokens, 2,231 items~~. "
          "The preceding August history describes the prior "
          "population. This pins the independently recorded current tuple; "
          "the flagship-example flag above is the control against tuning it "
          "to make the repository's examples pass.")


#: A sheet that trips EVERY length-sensitive check under the live lyric-sheet
#: profile at once, so §15's population is the whole of `LENGTH_SENSITIVE`
#: rather than whichever codes one fixture happened to fire. Both arms land in
#: `lyric` (4-3,245 tokens), whose thresholds are curves in ln N, so "under the
#: profile" means "at this arm's own length".
#:
#: WHY IT IS BUILT HERE RATHER THAN READ FROM `fixtures/`: the section's claim
#: is about the SET of findings, so the text has to be answerable to the set.
#: the drawn anaphoric sheet fires exactly ONE of the five checks the section was first
#: written over, so every `all(...)` below it quantified over a single
#: finding while reading as though it covered the profile.
#:
#: HOW THE PAIRS ARE CHOSEN, DECLARED because a fixture picked to make a check
#: fire is a tuning decision unless it says so. The sheet is DRAWN
#: (`_trip_pairs`): rhyme pairs of twelve-word lines (a line-length CV of zero),
#: every line mostly grammar words by the floor's tagger, every pair above the
#: 0.90 predictability axis by the floor's feature. PREDICTABLE_RHYME needs the
#: fraction of pairs above that axis to exceed the profile's threshold at the
#: arm's own N (0.9370 at 234 tokens; 1.0000, the statistic's ceiling, below
#: 164 tokens, which is why the short arm's PREDICTABLE_RHYME is pinned SILENT
#: below rather than expected to fire). With n pairs the check needs ALL of
#: them: 11/12 is 0.9167 and does not clear. Nothing about a CHECK was moved to
#: make it fire: the pairs are picked on the three features the checks read,
#: and the section's own `got == want` check says whether each fired.


class _narrowed_lyric:
    """Narrow the lyric-sheet profile IN PROCESS so the tolerance-band and
    no-profile branches are reachable again (M-239 covers 4-3,245 tokens
    exactly, so under the shipped table nothing is extrapolated and nothing
    under 3,246 tokens is refused). The branches are code that still ships
    and still has to be right; the perturbation is how the suite reaches
    them, the way `test_plan.py` reaches the planner's envelope."""

    def __init__(self, lo=200, hi=400, tolerance=1.25):
        self.lo, self.hi, self.tol = lo, hi, tolerance

    def __enter__(self):
        self.p = [x for x in FL.PROFILES if x.name == "lyric"][0]
        # `reach_lo` too (2026-10-16): the shipped declared reach would hold
        # the narrowed band's lower end at 4 and hide the branches below it.
        self.keep = (self.p.lo, self.p.hi, self.p.tolerance, self.p.reach_lo)
        self.p.lo, self.p.hi, self.p.tolerance = self.lo, self.hi, self.tol
        self.p.reach_lo = 0
        return self.p

    def __exit__(self, *a):
        (self.p.lo, self.p.hi, self.p.tolerance,
         self.p.reach_lo) = self.keep


class _live_again:
    """Make a SUPERSEDED row live IN PROCESS for the length of a block.

    WHY (2026-12-07). With the two profiles of one writer's poems removed
    (owner's ruling), `lyric` is the ONLY live row, so `declaration_for`'s
    `covering` and `reach` never hold two rows under the shipped table: the
    nearest-measured-edge choice, and a fixed-percentile row's evidence
    strings, are code that still ships and no shipped length reaches. The
    superseded `short` row is the honest second row — measured on the song
    collection, fixed percentiles, no curves, and no
    `predictable_pair_fraction_max` (M-193 stage B refused it) — so the
    suite reaches those branches by clearing its `superseded_by`, the way
    `_narrowed_lyric` reaches the tolerance band. Restored on exit."""

    def __init__(self, name="short"):
        self.name = name

    def __enter__(self):
        self.p = [x for x in FL.PROFILES if x.name == self.name][0]
        self.keep = self.p.superseded_by
        assert self.keep, f"{self.name} is not a superseded row"
        self.p.superseded_by = ""
        return self.p

    def __exit__(self, *a):
        self.p.superseded_by = self.keep


def _sheet_that_trips_every_length_check(n_pairs=9):
    """All nine pairs: 18 lines. The first three: 6 lines — the SAME text
    shortened, so the two arms differ in length and in nothing else.

    Both arms land in the ONE live sheet profile, `lyric`. What the two arms
    separate is the THRESHOLD: `lyric`'s cuts are functions of ln N, so the
    arms are graded against different numbers at their two lengths, and the
    difference below is attributable to the CURVE rather than to the fixture.
    The section's tail asserts exactly that (`seen_profiles == ["lyric",
    "lyric"]` with every curve differing between the two lengths).
    """
    tag = "test_floor/the_song_profile_makes_no_separation_claim"
    return [l for pr in _trip_pairs(tag)[:n_pairs] for l in pr]


def test_the_song_profile_makes_no_separation_claim():
    print("\n15. a profile with no negative class may not sound like one")
    import re as _re
    from quality.floor import LENGTH_SENSITIVE

    # THE POPULATION IS DERIVED, NOT LISTED. Until 2026-09-02 this section
    # selected its findings with a literal four-code tuple, and the fifth —
    # PREDICTABLE_RHYME — was the one that broke the promise the section is
    # named after: it printed the SONNET arm's "AUC 0.648 on
    # human-vs-generated" under a profile with no generated class, and said
    # nothing about having no separation. The guard's list was short and a
    # short list looks exactly like a complete one, so the guard is now a
    # function of `floor.LENGTH_SENSITIVE` and of what the running profile
    # actually declares a threshold for.
    # THE MAP MAY NOT GO STALE EITHER. A sixth threshold added to any profile
    # without joining `LENGTH_SENSITIVE` would be a length-sensitive finding
    # nothing here reads — the same defect one layer up.
    # REPINNED 2026-11-22: the word-variety and same-first-word checks are
    # removed (owner's ruling). Their two percentiles stay on the superseded
    # `song` and `short` rows ONLY, because those rows' nightly drift check
    # (song_profile_calibration --check) still measures them until the #913
    # batch drops it; nothing grades with them. So the declared-not-mapped
    # set is exactly those two, and only on superseded rows.
    declared = {k for p in PROFILES for k in p.keys()}
    mapped = {pk for pk, _ in LENGTH_SENSITIVE.values()}
    # REPINNED 2026-12-07: the function-word percentile joins them, by the
    # same rule (its check removed by the owner's ruling, 7 Dec 2026).
    held = {"anaphora_max", "mattr_min", "function_word_ratio_max"}
    check("`LENGTH_SENSITIVE` names every percentile any profile declares, "
          "but the removed checks' percentiles on superseded rows",
          declared - mapped == held and not (mapped - declared),
          f"declared-not-mapped {sorted(declared - mapped)}; "
          f"mapped-not-declared {sorted(mapped - declared)}")
    check("...and those are held by superseded rows only",
          all(p.superseded_by for p in PROFILES if held & set(p.keys())),
          f"{[p.name for p in PROFILES if held & set(p.keys())]}")

    # ~~BOTH LYRIC-SHEET PROFILES ARE UNDER TEST, and the second is not a
    # duplicate: `short` declares FOUR thresholds, not five — M-193's stage B
    # REFUSED `predictable_pair_fraction_max` there, because its 95th
    # percentile over that band is 1.0000, the statistic's own ceiling.~~
    # REPINNED 2026-09-05 (M-239): ONE profile at two lengths. Both arms land
    # in `lyric`, which declares all five thresholds as curves in ln N; the
    # check at the tail of this section pins that (`seen_profiles ==
    # ["lyric", "lyric"]`, every curve differing between 78 and 234 tokens).
    # The shorter arm is still not a duplicate, and for a related reason
    # measured rather than declared: at 78 tokens the predictability knot
    # table IS the statistic's ceiling (1.0000), so PREDICTABLE_RHYME cannot
    # fire there — the same fact M-193's stage B refused a fixed threshold
    # for, now carried as a disclosed under-resolved region. So the
    # expected finding set SHRINKS BY ARITHMETIC on the shorter sheet, and if
    # it did not, the derivation below would be a constant wearing a
    # comprehension. The `silent` set below is what computes that, from the
    # row, so it cannot go stale the way this paragraph did.
    seen_profiles, seen_tokens = [], []
    for n_pairs in (9, 3):
        ls = _sheet_that_trips_every_length_check(n_pairs)
        n_tok = sum(len(FLOOR.qf._tokens(l)) for l in ls)
        prof, exact = declaration_for(n_tok, len(ls))
        check("the sheet lands EXACTLY in a profile with no generated class",
              prof is not None and exact and prof.n_generated == 0,
              f"{n_tok} tokens, {len(ls)} lines -> "
              f"{prof.name if prof else None}, exact={exact}, "
              f"n_generated={prof.n_generated if prof else '-'}")
        if prof is None:
            continue
        seen_profiles.append(prof.name)
        seen_tokens.append(n_tok)

        # Which codes MUST appear: every length-sensitive finding this
        # profile declares a threshold for.
        # A threshold AT THIS LENGTH that sits at the statistic's own
        # ceiling (a `hi` fraction at 1.0) cannot fire on anything — the
        # predictability knot table is 1.0000 through ~~~156~~ 163 tokens by
        # resolution and first drops under 1.0 at N = 164, to 0.9957
        # (M-239, RESULTS_LENGTH_CURVE.md §9; repinned 2026-09-05) — so it
        # is not in
        # `want`, and its SILENCE is pinned below rather than left implicit.
        silent = {c for c, (pk, _) in LENGTH_SENSITIVE.items()
                  if pk in prof.keys()
                  and pk.endswith("_max")
                  and (prof.threshold(pk, n_tok) or 0) >= 1.0}
        want = {c for c, (pk, _) in LENGTH_SENSITIVE.items()
                if pk in prof.keys()} - silent
        got = {f.code for f in FLOOR.check(ls)} & set(LENGTH_SENSITIVE)
        check(f"[{prof.name}] every length-sensitive finding the profile "
              f"declares actually FIRES on this sheet, so no check below is "
              f"vacuous — minus the checks whose threshold at {n_tok} tokens "
              f"is the statistic's ceiling ({sorted(silent) or 'none'})",
              got == want, f"want {sorted(want)}; got {sorted(got)}")
        if n_pairs == 9:
            check(f"[{prof.name}] the long arm silences no check, so all "
                  f"{len(LENGTH_SENSITIVE)} findings are under test there",
                  not silent, f"silent at {n_tok} tokens: {sorted(silent)}")
        if silent:
            check(f"[{prof.name}] ...and a check whose threshold is the "
                  f"ceiling at this length is SILENT here, by resolution and "
                  f"not by omission: {sorted(silent)}",
                  not (got & silent), f"fired anyway: {sorted(got & silent)}")

        fs = [f for f in FLOOR.check(ls) if f.code in LENGTH_SENSITIVE]
        check(f"[{prof.name}] at least one finding is under test", bool(fs))

        # THE DISCLOSURE IS THE PROFILE'S OWN SENTENCE, CHARACTER FOR
        # CHARACTER. This is what makes it mechanical rather than a promise:
        # the expected text is computed by calling `Profile.evidence_for`
        # here, so deleting the call from a finding — or retyping its content
        # beside the call — turns this red (doctrine 1, doctrine 48).
        for f in fs:
            key = LENGTH_SENSITIVE[f.code][1]
            check(f"[{prof.name}] {f.code} carries the profile's OWN evidence "
                  f"phrase, derived and not retyped",
                  prof.evidence_for(key) in f.evidence,
                  f"expected: {prof.evidence_for(key)[:70]}...")

        # `AUC \d` and not the bare word: the finding is REQUIRED to contain
        # the string "no AUC and no separation claim", so a substring test on
        # "AUC" would pass on the disclaimer and fail on the honest text. What
        # must not appear is a NUMBER after it — UNLESS the number is
        # attributed to the arm that produced it. PREDICTABLE_RHYME
        # legitimately cites the sonnet arm's ~~0.638/0.737~~ 0.645/0.732
        # (re-derived 2026-09-26, M-314) and 0.967; what it may
        # not do is print them bare, where a reader takes them for this
        # profile's separation (doctrine 58).
        for f in fs:
            if not _re.search(r"AUC\s*[0-9]", f.evidence):
                continue
            check(f"[{prof.name}] {f.code} quotes a numeric AUC, so it names "
                  f"the arm that measured it and refuses the carry",
                  "ON THE SONNET ARM" in f.evidence
                  and "may not be read as this profile's separation"
                  in f.evidence,
                  "an unattributed AUC under a profile with no generated "
                  "class is the exact carry `Profile.evidence_for` exists to "
                  "prevent")
        check(f"[{prof.name}] and each says so in as many words",
              all("no AUC and no separation claim" in f.evidence for f in fs))
        check(f"[{prof.name}] every finding states its held-out "
              f"false-positive rate",
              all("HELD-OUT human song" in f.evidence for f in fs),
              "doctrine 22: a threshold is a false-positive rate, not a point "
              "on a scale")
        check(f"[{prof.name}] and states that this does not mean it catches a "
              f"machine",
              all("not whether it catches a machine" in f.evidence
                  for f in fs))

    # REPINNED 2026-09-04 (M-239): both arms land in the ONE lyric-sheet
    # profile now, and the derivation is still not one profile read twice,
    # because that profile's thresholds are FUNCTIONS OF LENGTH — the two
    # arms are graded against different numbers. That is what is pinned.
    _lp = [p for p in PROFILES if p.name == "lyric"][0]
    check("the two arms land in ONE profile whose thresholds DIFFER between "
          "them (a curve, not a constant), so the derivation above is not "
          "one number read twice",
          seen_profiles == ["lyric", "lyric"]
          and len(seen_tokens) == 2
          and all(_lp.threshold(k, seen_tokens[0])
                  != _lp.threshold(k, seen_tokens[1]) for k in _lp.curves),
          f"{seen_profiles}; line_length_cv_min at "
          f"{seen_tokens[-1]} tokens "
          f"{_lp.threshold('line_length_cv_min', seen_tokens[-1]):.4f} "
          f"vs at {seen_tokens[0]} "
          f"{_lp.threshold('line_length_cv_min', seen_tokens[0]):.4f} "
          f"(REPINNED 2026-11-22 from ~~mattr_min~~ and 2026-12-07 from "
          f"~~function_word_ratio_max~~, both removed)")

    # The period half below read the ANAPHORA_OVERLOAD finding on the
    # original fixture, which is where the withdrawal was pinned.
    # REPINNED 2026-11-22: that finding is removed with its check (owner's
    # ruling), so the withdrawal is carried by no finding now. What these
    # checks hold instead: no finding states the struck slope as live, and
    # the withdrawal stays legible in the floor's own record (doctrine 17).
    ls = _sheet(ANAPHORIC)
    fs = [f for f in FLOOR.check(ls)
          if f.code in ("ANAPHORA_OVERLOAD", "LEXICAL_MONOTONY",
                        "FUNCTION_WORD_HEAVY", "UNIFORM_LINE_LENGTH")]
    # (FUNCTION_WORD_HEAVY is removed too, 2026-12-07; kept in this set so
    # the check still holds if any removed code came back.)
    record = FL.__doc__ or ""
    # WHAT THIS PINS CHANGED ON 2026-08-20, AND THE OLD PIN WAS THE DEFECT.
    # Until then these three lines asserted that the finding carries a LIVE
    # period slope -- doctrine 11, author-level Spearman +0.275 against birth
    # year, p_perm 0.0042 over 10,000 label permutations at seed 20260811,
    # measured on the 108 dated authors the song profile was calibrated over.
    # Re-derived over 407 dated authors it does not reproduce: rho -0.008,
    # p_perm 0.8695. So the shipped finding now carries a WITHDRAWAL and this
    # section moves with it. Doctrine 17 sets the shape: the struck figure
    # stays legible and may never stand as a live claim.
    #
    # AND THE OLD CHECK COULD NOT HAVE FAILED ON AN EMPTY LIST. It was
    # `all(... for f in fs if f.code == "ANAPHORA_OVERLOAD")`, which is True
    # over no findings at all, so a build that stopped emitting the code
    # entirely would have printed PASS. The population is named first now.
    an = [f for f in fs if f.code == "ANAPHORA_OVERLOAD"]
    check("no ANAPHORA_OVERLOAD is under inspection: the check is removed "
          "(REPINNED 2026-11-22 from ~~exactly one~~)", len(an) == 0,
          f"got {len(an)}")
    check("no finding on the fixture states the struck period slope",
          not any("+0.275" in f.evidence for f in FLOOR.check(ls)),
          "doctrine 17: a figure whose premise is falsified may never be "
          "quoted as if it were not, and with its finding gone nothing may "
          "quote it at all")
    check("and what the floor records is a WITHDRAWAL, not a live slope",
          "WITHDRAWN 2026-08-20" in record and "-0.008" in record
          and "0.8695" in record,
          "re-derived over 407 dated authors against the original 108: "
          "rho -0.008, p_perm 0.8695 -- ABSENT and sign-flipped, not weaker, "
          "so the caution is withdrawn rather than softened")
    check("the struck figure is still legible, and marked as struck",
          "~~ANAPHORA carries a" in record and "+0.275" in record,
          "doctrine 17: +0.275 stays visible in the record and may not "
          "stand unqualified")
    check("and the withdrawal does not read as a clean bill",
          "472 of the 879" in record and "not missing at random" in record
          and "RELOCATED rather than left" in record,
          "doctrine 20: 472 of 879 authors are undated and not missing at "
          "random, and `mattr`/`fwr` carried the slopes then -- a failure to "
          "reproduce, not an acquittal, and the confound relocated")


def test_the_song_profile_did_not_swallow_everything():
    print("\n16. adding a profile must not delete the refusal")
    from quality.floor import declaration_for
    # REPINNED 2026-09-04 (MISSING.md M-239): ~~501, 700, 3000~~ are INSIDE
    # the lyric profile's 4-3,245 now, and that is a CALIBRATION, not a
    # widening — every one of those lengths sits in a bin the curves passed
    # a held-out 5% rate in. What the refusal still guards is the corpus's
    # own edge: 3,246 tokens and up reach nothing.
    for tok in (3246, 5000, 20000):
        p, _ = declaration_for(tok)
        check(f"{tok} tokens is still outside every profile", p is None,
              "doctrine 15: length is a coordinate of the declaration. A "
              "profile widened until nothing refuses is not a calibration — "
              "and 3,245 is the corpus's longest item, not a number chosen")
    huge = ["x " * 40] * 90
    c = codes(huge)
    # REPINNED 2026-11-22: ~~and LEXICAL_MONOTONY does not~~ (removed); the
    # length-sensitive checks that remain are the ones that must not run.
    check("OUT_OF_CALIBRATED_LENGTH still fires above the calibrated range",
          "OUT_OF_CALIBRATED_LENGTH" in c
          and not (c & set(FL.LENGTH_SENSITIVE)),
          f"codes: {sorted(c)}")
    p, exact = declaration_for(450)
    check("450 tokens is served by the lyric profile EXACTLY — the 1.25x "
          "tolerance band that used to serve it inexactly (`song`, 160-500) "
          "has no job inside the calibrated range",
          p is not None and p.name == "lyric" and exact,
          f"got {p.name if p else None!r}, exact={exact}")


def test_the_examples_are_not_in_the_calibration_set():
    print("\n17. the scored text is independent of the text that set the cut")
    import glob
    import re
    import unicodedata

    def norm(s):
        s = unicodedata.normalize("NFC", s).replace("’", "'")
        return " ".join(re.sub(r"[^a-z0-9 ']+", " ", s.lower()).split())

    corpus = set()
    for p in glob.glob(os.path.join(HERE, "..", "corpus", "song",
                                    "eng_*.txt")):
        with open(p, encoding="utf-8", errors="replace") as fh:
            for l in fh:
                n = norm(l)
                if len(n) >= 12:
                    corpus.add(n)
    check("the calibration set is the one the profile names",
          len(corpus) > 100000, f"{len(corpus)} distinct normalised lines "
                                f">= 12 chars in corpus/song/eng_*.txt")
    for name in (ANAPHORIC,):
        lines = {norm(l) for l in _sheet(name) if len(norm(l)) >= 12}
        shared = lines & corpus
        check(f"{name} shares no line with the calibration set", not shared,
              f"{len(lines)} long lines, {len(shared)} shared. Doctrine 13: a "
              f"resource used to score a cell must be independent of that "
              f"cell's label, and a calibration set containing the item it "
              f"scores has measured nothing"
              + (f" — {sorted(shared)[:3]}" if shared else ""))


def test_anaphora_tie_break_reproduces():
    print("\n18. a tie is broken by the text, not by the hash seed")
    # doctrine 66. This read `max(set(firsts), key=firsts.count)` until
    # 2026-08-11, and a set of strings iterates in an order Python randomises
    # per process. On the fixture below the RATE was a stable 0.5 and the
    # reported word alternated between two openings across
    # PYTHONHASHSEED 0-5, taking the finding's line numbers with it — so the
    # evidence and the locations, which are the part a writer acts on, did not
    # reproduce. Only a cross-process run could have found it, so that is what
    # this test does.
    #
    # REPINNED 2026-11-22: the same-first-word reader is removed with its
    # check (owner's ruling), so ~~the tie goes to the word that appears
    # first~~ has nothing left to ask. What doctrine 66 asks of the floor
    # stands: the WHOLE report on this fixture reproduces across processes.
    import subprocess
    # Drawn: four lines of two words each, so their lengths do not vary.
    tie = CL.lines(4, "test_floor/anaphora_tie_break_reproduces",
                   where=_where(words="2-2"))
    # DELETED 2026-12-10 (owner: a check that only repeats another goes):
    # ~~check("the opening reader that broke ties is gone", not
    # hasattr(SlopFloor, "_anaphora"))~~ asked exactly what §8's "the floor
    # has no reader of line openings left" asks.
    prog = (
        "import sys; sys.path.insert(0, %r); sys.path.insert(0, %r)\n"
        "from quality.floor import SlopFloor\n"
        "print([(f.code, f.severity, f.locations, f.evidence)\n"
        "       for f in SlopFloor().check(%r)])\n"
        % (os.path.join(HERE, ".."), os.path.join(HERE, "..", ".."), tie))
    seen = set()
    for seed in range(6):
        env = dict(os.environ, PYTHONHASHSEED=str(seed))
        r = subprocess.run([sys.executable, "-c", prog], capture_output=True,
                           text=True, env=env,
                           cwd=os.path.join(HERE, ".."))
        seen.add(r.stdout.strip() or r.stderr.strip()[-120:])
    # REPINNED 2026-11-22: ~~"one answer" alone~~ -- the old check passed
    # when all six runs raised the same error; this one requires the value
    # itself, the tie-break's.
    # REPINNED 2026-11-26 (main 300c21c536 merged into the Rule 1 branch):
    # ~~seen == one typed (rate, word) pair~~, the value of the tie-break reader this
    # branch removes. Git joined main's assertion to this branch's report
    # without a conflict. Main's reason stands: one answer alone passed when
    # all six runs raised the same error, so the one answer has to be the
    # value itself, and here that value is the whole report as this process
    # reads it. A report wrong the same way in every process (an empty one)
    # would still match, so the report must also hold what only a real check
    # of these four lines finds: they are all two words long, so their
    # lengths do not vary (UNIFORM_LINE_LENGTH), and no opening finding is
    # left to break a tie.
    report = SlopFloor().check(tie)
    want = str([(f.code, f.severity, f.locations, f.evidence)
                for f in report])
    check("six PYTHONHASHSEEDs give one answer, and it is the report itself",
          seen == {want}, f"{sorted(seen)}; seed {CL.seed()}")
    got = {f.code for f in report}
    check("the report is the check's: four two-word lines read as uniform "
          "length, and no opening finding",
          "UNIFORM_LINE_LENGTH" in got and not (got & REMOVED_CODES),
          f"codes: {sorted(got)}")



def test_the_two_mutants_this_suite_could_not_see():
    """Both survived `quality/mutate.py`'s sweep on 2026-08-13.

    Neither is hypothetical. Each is a one-line edit to `quality/floor.py` that
    the whole ten-file inventory ran against and did not notice, and both are
    in the GENEROUS direction -- they only ever REMOVE findings. That is
    doctrine 94 as a measurement rather than a worry: a positive-case suite
    cannot find a rule that is too generous, because every case it carries is
    one the rule is supposed to pass.
    """
    print("\n19. the two mutants this suite could not see (doctrine 94)")

    # QF4 -- `declaration_for` returned `min(reach, key=gap)`; the mutant
    # returned `reach[0]`. PROFILES is ordered section, sonnet, song, so at a
    # song length the mutant grades a real song on the SECTION profile's 29-37
    # token percentiles: an extrapolation of a hundred-odd tokens past a
    # measured edge, at a length the song profile actually MEASURED. This
    # suite asserted which profile is chosen only at lengths where every rule
    # agrees, so the difference was invisible to it.
    # THE LENGTH MATTERS, and getting this wrong once is why it is spelled
    # out. At a COVERED length `declaration_for` returns from its `covers`
    # loop and never reaches the mutated line at all, so a test there passes
    # under the mutant too. The discriminating lengths are the ones where NO
    # profile covers and two REACH -- there the rule picks the smallest
    # extrapolation and `reach[0]` picks whichever comes first in PROFILES.
    # REPOINTED 2026-08-26 FROM ~~149, 140~~ WITH THE BAND (MISSING.md M-131).
    # The song profile's measured range is 200-400 now, so its tolerance band
    # opens at 160 and 140/149 no longer reach it at all -- at those lengths
    # only the sonnet reaches and the discriminating condition is simply
    # false. 199 and 180 are the same question at the band that ships.
    # REPINNED 2026-09-01 (MISSING.md M-193): a FOURTH profile, `short`
    # (50-150 tokens, reach 40-187), sits after `song`; the mutant's
    # `reach[0]` is still the sonnet at every length below, so the
    # mutation stays live.
    # REPINNED 2026-09-04 (MISSING.md M-239): a fifth row, `lyric`, sits
    # last; `song` and `short` are SUPERSEDED (still listed, never picked).
    # REPINNED 2026-12-07 (owner's ruling): the first two rows, measured on
    # one writer's poems, are removed; `lyric` is the only live row.
    order = [p.name for p in PROFILES]
    check("PROFILES is ordered song, short, lyric — and the live set is "
          "`lyric` alone",
          order == ["song", "short", "lyric"]
          and [p.name for p in FL.live_profiles()] == ["lyric"],
          " -> ".join(order))
    # THE MUTANT IS UNREACHABLE UNDER THE SHIPPED TABLE — every sheet length
    # 4-3,245 is COVERED, so `reach` is never consulted, and since 2026-12-07
    # there is one live row, so `reach` could never hold two anyway. It is
    # reached here by narrowing the lyric profile in process to the old song
    # band (200-400 at 1.25x, reach 160-500) and making the superseded
    # `short` row (50-150 at 1.25x, reach 40-187) live again for the block
    # (`_live_again`). ~~the 14-line row was the first reacher~~ (removed
    # 2026-12-07); `short` comes before `lyric` in PROFILES, so `reach[0]`
    # is `short` and the nearest measured edge is the narrowed `lyric`'s.
    with _narrowed_lyric(200, 400, 1.25), _live_again("short") as short:
        lyric_lo = 200
        for n, want_reach in ((180, ["short", "lyric"]),
                              (187, ["short", "lyric"])):
            reach = [p.name for p in FL.live_profiles() if p.reaches(n)]
            got, exact = declaration_for(n)
            check(f"at {n} tokens {len(want_reach)} live profiles REACH and "
                  f"none COVERS (under `_narrowed_lyric` and `_live_again`) "
                  f"-- the mutated line is live here",
                  reach == want_reach and not exact, f"reaches {reach}")
            check(f"...and the choice is `lyric`, the smallest extrapolation",
                  got is not None and got.name == "lyric",
                  f"got {got.name if got else None!r}. `reach[0]` would give "
                  f"{reach[0] if reach else None!r} -- {n - short.hi} tokens "
                  f"past short's measured {short.hi}, against "
                  f"{lyric_lo - n} short of the narrowed lyric's {lyric_lo}. "
                  f"This is the class of case `declaration_for`'s own "
                  f"comment records")

    # AND THE COST OF THE 2026-08-26 REPIN IS PINNED HERE RATHER THAN LEFT TO
    # BE REDISCOVERED (MISSING.md M-132). Narrowing the song band to 200-400
    # handed 150-163 to the SONNET profile: `gap()` minimises the
    # extrapolation in TOKENS and knows nothing about FORM, so a whole lyric
    # sheet is judged against a 14-line profile's percentiles there. It is
    # NOT silent -- `EXTRAPOLATED_LENGTH` fires and nothing can reject -- and
    # it is not new, only wider: the same handoff ran 127-149 before. This
    # check is the record that it is known, and it goes red if the selector
    # or either band moves again.
    # ~~for n in (150, 163): falls to `sonnet`~~ -- THE COST OF THE
    # 2026-08-26 REPIN IS PAID BACK 2026-09-01 (MISSING.md M-193): the
    # `short` profile COVERS 50-150 exactly -- 127-150 included, the
    # lengths that used to fall to the sonnet -- and its reach (40-187)
    # takes 163 at a 13-token extrapolation where the sonnet's was 37. So
    # the sonnet handoff for a lyric sheet is CLOSED: the only lengths
    # a lyric sheet meets the sonnet profile at are the sonnet's own
    # 108-126, which both cover, and there `declaration_for`'s line-count
    # tie-break (preregistration §4) decides -- fourteen lines is a
    # sonnet, anything else a sheet.
    # REPINNED 2026-09-04 (MISSING.md M-239): the whole geography of
    # handoffs this block pinned — `short` to 150, the sonnet at 163, the
    # seam at 175/176 — is GONE, because one profile covers every sheet
    # length exactly. What replaces it is one claim: every length from 4 to
    # 3,245 is exact under `lyric` for a text that is not a quatrain or a
    # sonnet by line count. The old seams are named so the record shows
    # what closed them.
    # REPINNED 2026-12-07 (owner's ruling): ~~for a text that is not a
    # quatrain or a 14-line poem by line count~~ — those two profiles are
    # removed, so the claim holds at every line count, and four and fourteen
    # lines are asked beside twenty.
    lyric_profile = next(p for p in PROFILES if p.name == "lyric")
    seams = (127, 138, 150, 163, 175, 176, 199, 21, lyric_profile.lo, lyric_profile.hi)
    got_seams = {(n, k): declaration_for(n, k) for n in seams
                 for k in (4, 14, 20)}
    check("every former seam — 127, 138, 150, 163, 175, 176, 199, and the "
          f"measured limits {lyric_profile.lo} and {lyric_profile.hi} — is EXACT under `lyric` for a four-, "
          "fourteen- and twenty-line text; the handoffs between the band "
          "rows that M-132/M-193 pinned are closed by one profile, not by "
          "three abutting bands",
          all(p is not None and p.name == "lyric" and e
              for p, e in got_seams.values()),
          ", ".join(f"{n}/{k} -> {p.name if p else None}/{e}"
                    for (n, k), (p, e) in got_seams.items()
                    if not (p is not None and p.name == "lyric" and e))
          or f"{len(got_seams)} (length, line count) pairs, all lyric/exact")

    # REMOVED 2026-12-07 with the section/sonnet profiles (owner's ruling):
    # the two stanza rows' measured upper edges each picked that row,
    # exact. The lengths they covered are `lyric`'s now, pinned in §9b.
    for n, want in ((200, "lyric"), (400, "lyric")):
        got, exact = declaration_for(n)
        check(f"...and at {n} tokens it is `{want}`, EXACT",
              got.name == want and exact, f"got {got.name!r}, exact={exact}")
    far, exact_far = declaration_for(3300)
    check("past every profile's REACH the answer is None, not a nearest guess",
          far is None and not exact_far,
          "doctrine 15 -- text outside every calibrated length gets no "
          "length-sensitive finding at all, rather than one extrapolated "
          "past a measured edge (3,300 tokens is past the corpus's longest "
          "item, 3,245, since M-239)")

    # QF2 -- the radif licence needs BOTH a count of >= 2 pairs AND a fraction
    # >= radif_min_pair_fraction. The mutant kept only the count. floor.py's
    # own docstring records the case it was written for: in a 31-pair rap
    # verse, two pairs that happen to end on one short word cleared a bare count of two
    # and were licensed as a refrain. Nothing here distinguished "2 of 2" from
    # "2 of many", so this constant -- declared, and marked DEFINITIONAL -- had
    # never been asserted at all.
    check("radif_min_pair_fraction is declared and non-trivial",
          0.0 < FLOOR.decl.radif_min_pair_fraction <= 1.0,
          f"{FLOOR.decl.radif_min_pair_fraction} -- a fraction of ALL pairs, "
          f"not a count, which is the half the mutant dropped")
    check("...and it is DEFINITIONAL, so it is not a tunable threshold",
          "radif_min_pair_fraction" in CALIBRATION.get("definitional", []),
          "a definitional constant states what the word MEANS; moving it "
          "changes the claim rather than the sensitivity")



#: The 10-line shape of the ghazal a blind writer returned to the form seed
#: (`quality/COVERAGE_PREREGISTRATION.md` §F): one repetend closing six lines,
#: the matla on both lines of the first couplet and one line in each later
#: couplet, and four lines the repetend does not touch. The lines are DRAWN
#: (`_ghazal`), the six from different files on one closing word.
GHAZAL_GROUPS = [[1, 2, 4, 6, 8, 10]]


def _ghazal(tag):
    """-> ten lines: lines 1, 2, 4, 6, 8 and 10 close on one drawn word and no
    two of them share their penultimate word (so each pair's repeated tail is
    that one word), and the other four are drawn lines that do not."""
    where = _where(words="6-9")
    word, closing = _alike(24, tag, where)
    seen, six = set(), []
    for l in closing:
        pen = CL.words_of(l)[-2]
        if pen not in seen and len(six) < 6:
            seen.add(pen)
            six.append(l)
    assert len(six) == 6, (f"{tag}: {len(six)} lines closing on {word!r} "
                           f"with different penultimate words "
                           f"(LYRIC_DRAW_SEED={CL.seed()})")
    rest = [l for l in CL.lines(12, tag, where=where)
            if CL.words_of(l)[-1] != word][:4]
    out = list(rest)
    for at in (0, 1, 3, 5, 7, 9):          # the six closing lines' places
        out.insert(at, six.pop(0))
    return out


def test_the_radif_licence_says_which_layer_it_speaks_for():
    """`RADIF_LICENSED` said "self-rhyme checking is suppressed for it" and
    suppressed exactly ONE module's check.

    Found by the form seed of §F, whose whole purpose was to reach this code
    with a real draft. It fired, as pre-registered — and the same run reported
    **15 `SCHEME_VIOLATION`s on the very pairs the note says are licensed**.
    Both are correct: the FLOOR suppresses its own `REPEAT_IN_VERSE`, and the
    MANDATE layer judges an identical end word on a different, separately
    declared coordinate (`ReviseDeclaration.repeat_licence`, default
    `'unlicensed'`). The note was the only thing that overclaimed — one
    sentence a reader can only take as settling the question for the run
    (doctrine 1), printed beside fifteen findings that say otherwise.

    THE VERDICTS ARE UNCHANGED. This is a message repair; check 4 is the
    control that says so.
    """
    print("\n  RADIF_LICENSED names the layer it speaks for")
    import quality.schemes as _SC
    from quality.revise import Reviser as _R, ReviseDeclaration as _RD

    ghazal = _ghazal("test_floor/the_radif_licence_says_which_layer")

    def _run(rev):
        f = rev.inspect(list(ghazal),
                        _SC.mandate(GHAZAL_GROUPS, n_lines=10))
        codes, viol, rad = set(), 0, None
        for x in f["whole"]:
            codes.add(x.code)
        for _ln, fs in f["per_line"].items():
            for x in fs:
                codes.add(x.code)
                if x.code == "SCHEME_VIOLATION":
                    viol += 1
                if x.code == "RADIF_LICENSED":
                    rad = x
        return codes, viol, rad

    codes, viol, rad = _run(_R())
    check("the radif is recognised on a ghazal-shaped draft — one drawn word "
          "closes 15 of 15 mandated pairs, at or above the declared 50%",
          "RADIF_LICENSED" in codes and rad is not None
          and "15 of 15" in rad.message,
          f"{rad.message if rad else 'not emitted'}; seed {CL.seed()}")
    # REPOINTED 2026-10-27 (end-of-day plan, #519 6448819660): ~~the MANDATE
    # layer flags every one of those pairs anyway~~ — the repeated radif
    # satisfies a registry type (`epistrophe / radif`), and identical words
    # that satisfy a type are not charged, so it flags none.
    check("...and the MANDATE layer charges none of those pairs: the "
          "repeated radif satisfies a type, so it is not charged as REPEAT",
          viol == 0, f"{viol} SCHEME_VIOLATION(s) at the default "
                     f"repeat_licence='allowed'")
    check("the note now says WHICH check it suppressed, and its evidence "
          "names the coordinate that governs the other one",
          "THIS FLOOR's self-rhyme check" in rad.message
          and "repeat_licence" in rad.evidence
          and "MANDATE layer" in rad.evidence
          and "'allowed'" in rad.evidence,
          rad.message)

    lic_codes, lic_viol, lic_rad = _run(_R(rdecl=_RD(repeat_licence="refrain")))
    check("CONTROL: declaring the licence clears all 15 and leaves the "
          "finding standing — so the two layers are two questions, not one "
          "broken one, and the caller's declaration is what settles it",
          lic_viol == 0 and "RADIF_LICENSED" in lic_codes,
          f"{lic_viol} violation(s) at repeat_licence='refrain'; "
          f"RADIF_LICENSED {'present' if 'RADIF_LICENSED' in lic_codes else 'GONE'}")

def test_the_length_gate_is_a_gate():
    print("\n. an uncalibrated length REFUSES to certify — it is not a note")
    # REPINNED 2026-09-04 (MISSING.md M-239): ~~a four-token couplet~~, 4
    # tokens, is COVERED now — the lyric-sheet profile's curves run from 4
    # to 3,245 tokens — so the fixture that reaches no profile is a 3,600-
    # token one, past the corpus's longest item.
    short = ["x " * 40] * 90
    n = sum(len(FL.QualityFeatures._tokens(l)) for l in short)
    prof, exact = FL.declaration_for(n)
    check("the premise: this fixture reaches NO profile, so every "
          "length-sensitive check is skipped on it",
          prof is None, f"{n} tokens -> profile {prof}")
    found = [f.code for f in FL.SlopFloor().check(short)]
    check("the default still REPORTS rather than raising, because the floor "
          "is ONE layer and the rhyme, meter and structure layers grade a "
          "two-line draft perfectly well — raising here would charge a "
          "refusal to the wrong layer (doctrine 79)",
          "OUT_OF_CALIBRATED_LENGTH" in found, f"{found}")
    check("and the code is NAMED in `LENGTH_GATE_CODES`, beside the finding "
          "that emits it, so the gate and the emitter cannot drift about "
          "which lengths are ungraded (doctrine 1)",
          "OUT_OF_CALIBRATED_LENGTH" in FL.LENGTH_GATE_CODES)
    check("`EXTRAPOLATED_LENGTH` is deliberately NOT a gate code: inside a "
          "tolerance band every check still runs and reports, downgraded on "
          "a false-positive rate `Profile.tolerance` carries. That is a "
          "graded draft under a measured allowance, not an ungraded one",
          "EXTRAPOLATED_LENGTH" not in FL.LENGTH_GATE_CODES)
    raised = False
    try:
        FL.SlopFloor(FL.FloorDeclaration(
            uncalibrated_length="refuse")).check(short)
    except FL.UncalibratedLength:
        raised = True
    check("the declared hard stop RAISES for an API caller who wants the "
          "floor's silence to be fatal at the call site", raised)
    old = [f.code for f in FL.SlopFloor(FL.FloorDeclaration(
        uncalibrated_length="note")).check(short)]
    check("and the pre-2026-08-23 behaviour is still reachable WITH ITS NAME "
          "ON IT — the shape `modal_exclusion=0` uses, so the defect stays "
          "demonstrable rather than becoming a sentence nobody can check",
          old == found, f"{old}")
    # REPINNED 2026-09-04 (M-239): no shipped length sits in a tolerance
    # band any more (the lyric profile's tolerance is 1.0 and it covers
    # every sheet length), so the band branch is reached by narrowing the
    # profile in process — `_narrowed_lyric` — and asking at 450 tokens.
    mid = ["x " * 9] * 50
    nm = sum(len(FL.QualityFeatures._tokens(l)) for l in mid)
    strict = False
    with _narrowed_lyric(200, 400, 1.25):
        pm, em = FL.declaration_for(nm)
        try:
            FL.SlopFloor(FL.FloorDeclaration(
                require_exact_length=True,
                uncalibrated_length="refuse")).check(mid)
        except FL.UncalibratedLength:
            strict = True
    check("`require_exact_length` refuses inside a TOLERANCE BAND too, where "
          "nothing can reject — off by default because the band is a "
          "measured allowance rather than an absence",
          pm is not None and not em and strict,
          f"{nm} tokens -> {pm.name if pm else None}, exact={em}")
    exact_n = sum(1 for k in range(1, 700)
                  if all(FL.declaration_for(k)))
    none_n = sum(1 for k in range(1, 700)
                 if FL.declaration_for(k)[0] is None)
    # REPINNED 2026-08-26 with the song band (MISSING.md M-131). The
    # flaggable share falls ~~39.9%~~ -> 32.8% because the song profile's
    # MEASURED range narrowed 150-400 -> 200-400, and only a measured range
    # can flag. The no-profile share is UNMOVED at 30.3%, and that is the
    # check on the direction: the profile's tolerance BAND (160-500 against
    # 120-500) still reaches almost everything it used to, so nothing fell
    # out of coverage entirely -- 50 tokens' worth of lengths moved from
    # "can reject" to "can only note", which is exactly the cost the
    # re-adoption priced and nothing more.
    # REPINNED AGAIN 2026-09-01 (MISSING.md M-193): the `short` profile
    # (50-150 tokens, four checks) joined, so the flaggable share RISES
    # ~~32.8%~~ -> 44.5% -- 82 of the 101 lengths 50-150 were tolerance
    # band or between profiles and can reject now -- and the no-profile
    # share is UNMOVED at 30.3% a second time, for the same reason: the
    # new band's reach (40-187) sits inside what the section and song
    # bands already reached, so it moved lengths from "note" to "flag" and
    # none from "nothing" to anything.
    # REPINNED 2026-09-04 (MISSING.md M-239): the length-curve profile
    # covers 4-3,245 tokens EXACTLY, so over 1-699 the flaggable share goes
    # ~~44.5%~~ -> 99.6% (696 of 699) and the no-profile share ~~30.3%~~ ->
    # 0.4% — the three lengths 1-3, under the profile's own lower limit,
    # which is the corpus's shortest item. The hole this check was written
    # to measure is closed, and the check now measures that it stays closed.
    # 2026-09-15: the shortest actual lyric is 10 tokens after preserving
    # apparatus-only material. The former 696/3 partition becomes 690/9;
    # no extrapolation is introduced to conceal that measured loss of reach.
    # REPINNED 2026-10-04, AND THE GAIN IS NOT A LYRIC: 690/9 -> 696/3,
    # because the re-adopted `lyric` range starts at 4 tokens. The 4-token
    # item is `Mart. lib. I. Epig. 26.`, an epigraph citation on a Lovelace
    # title page that the two passes left as sung after marking the rest of
    # that page (M-25(a) the one-line byline block, the label pass the rest;
    # `MISSING.md` M-25, the residue paragraph). Every calibration item under
    # 9 tokens is one of that paragraph's residue items. ~~the shortest
    # outside them is Gay's 10-token `Air LVII`~~ CORRECTED 2026-10-05: the
    # 9-token item is Lovelace's `In English` (a two-line couplet), a real verse translation and not residue. This pins
    # what the adopted constants do; the residue reading in the next batch is
    # expected to move it to 691/8 (lo 9), ~~back~~ not back to 690/9.
    # REPINNED 2026-10-15 (#564/#572), as expected: ~~696/3~~ -> 691/8. The
    # residue is read and the `lyric` range now starts at the 9-token verse
    # translation, so lengths 1-8 reach no profile.
    # REPINNED 2026-10-16 (#572, the owner's call to keep 4-8 token lyrics
    # graded): 691/8 -> 691 flaggable, 5 extrapolated, 3 none. The measured
    # range is UNMOVED at 9 -- no human item under 9 tokens is left, so 4-8
    # is a declared reach (`reach_lo=4`) where every length-sensitive check
    # runs and reports as a note, and none can reject. Only 1-3 reach nothing.
    ext_n = 699 - exact_n - none_n
    check("AND THE SIZE OF THE HOLE IS MEASURED, not asserted: over 1-699 "
          "tokens the floor can FLAG at 98.9% of lengths, NOTES ONLY at 0.7% "
          "(4-8, a declared reach below the 9-token verse translation that "
          "starts the measured lyric range, M-25) and reaches no profile at "
          "all at 0.4% (1-3)",
          exact_n == 691 and ext_n == 5 and none_n == 3,
          f"flaggable {exact_n / 699:.1%}, notes {ext_n / 699:.1%}, "
          f"no profile {none_n / 699:.1%}")


def test_the_profile_pick_reads_the_line_count():
    print("\n26. two profiles covering one token count: the LINE COUNT "
          "breaks the tie (`quality/SHORT_SONG_FLOOR_PREREGISTRATION.md` §4)")
    # RULED 2026-09-01 BEFORE THE ROW THAT NEEDS IT EXISTED. `sonnet` covers
    # 108-126 tokens; a lyric-sheet profile reaching under 126 covers them
    # too, and `declaration_for` returned the FIRST in `PROFILES` — so a
    # twenty-line song of 115 tokens would be graded on fourteen-line
    # sonnets. The pick now prefers a profile whose calibrated line count IS
    # the text's, then a profile whose unit fixes none, then list order; a
    # caller passing no line count gets list order byte for byte.
    import dataclasses
    from quality import floor as FL
    # THE TIE IS REAL SINCE THE `short` ROW SHIPPED (M-193, the same
    # sitting): `sonnet` covers 108-126 and `short` covers 50-150, so 118
    # tokens is covered by both. The section was first written against a
    # stand-in row appended for its duration; the shipped row makes the
    # stand-in a THIRD coverer and is used directly instead.
    # REPINNED 2026-09-04 (M-239): the LIVE coverers of 118 tokens are
    # ~~`sonnet` and `lyric`~~; `short` still covers it in `PROFILES` and is
    # superseded, which is why the premise reads `live_profiles()`.
    # REPINNED 2026-12-07 (owner's ruling): the two rows that fixed a line
    # count — 4 and 14 lines, measured on one writer's poems — are removed,
    # so under the shipped table ONE live row covers 118 tokens and it fixes
    # no line count: the tie never arises, and every line count is `lyric`.
    names = [p.name for p in FL.live_profiles() if p.covers(118)]
    check("the premise under the shipped table: ONE live profile covers 118 "
          "tokens, `lyric`, and no live row fixes a line count",
          names == ["lyric"]
          and not any(p.n_lines for p in FL.live_profiles()),
          f"{names}; n_lines {[p.n_lines for p in FL.live_profiles()]}")
    shipped = {(t, k): FL.declaration_for(t, k)
               for t, k in ((118, 14), (118, 20), (33, 4), (33, 20))}
    check("so a fourteen- or twenty-line text of 118 tokens, and a four- or "
          "twenty-line text of 33, are all graded on `lyric`, exactly",
          all(p is not None and p.name == "lyric" and e
              for p, e in shipped.values()),
          ", ".join(f"{t}/{k} -> {p.name if p else None}/{e}"
                    for (t, k), (p, e) in shipped.items()))
    # THE TIE-BREAK STILL SHIPS, so it is reached the way the section was
    # first written: a STAND-IN row, inserted for the block and removed
    # after, that fixes a line count (14) over 100-130 tokens and sits FIRST
    # in `PROFILES`, so list order alone would pick it. It is a copy of
    # `lyric` with those three fields changed; no grade outside this block
    # can see it. ~~the 14-line profile was the live second coverer~~.
    lyr = next(p for p in FL.PROFILES if p.name == "lyric")
    stand_in = dataclasses.replace(
        lyr, name="fixed-count stand-in", n_lines=14, lo=100, hi=130,
        tolerance=1.0, reach_lo=0)
    FL.PROFILES.insert(0, stand_in)
    try:
        names = [p.name for p in FL.live_profiles() if p.covers(118)]
        p0, e0 = FL.declaration_for(118)
        p1, e1 = FL.declaration_for(118, 14)
        p2, e2 = FL.declaration_for(118, 20)
    finally:
        FL.PROFILES.remove(stand_in)
    check("the premise under the stand-in: two live profiles cover 118 "
          "tokens, the stand-in first and `lyric`",
          names == [stand_in.name, "lyric"], f"{names}")
    check("with NO line count the pick is list order — the pre-2026-09-01 "
          "answer, byte for byte", p0.name == stand_in.name and e0,
          f"{p0.name}")
    check("a fourteen-line text of 118 tokens is graded on the row whose "
          "calibrated unit IS this text's shape",
          p1.name == stand_in.name and e1, f"{p1.name}")
    check("a twenty-line text of 118 tokens is graded as a LYRIC SHEET — "
          "the profile whose unit fixes no line count — and not on the "
          "first row in list order, whose shape it does not have",
          p2.name == "lyric" and e2, f"{p2.name}")
    check("...and the stand-in is gone again, so no later check grades on it",
          [p.name for p in FL.PROFILES] == ["song", "short", "lyric"],
          f"{[p.name for p in FL.PROFILES]}")
    # REMOVED 2026-12-07 with the section/sonnet profiles (owner's ruling):
    # "a four-line text of 33 tokens is the quatrain" — it pinned the
    # quatrain row winning the tie at its own line count. No such row is
    # left; a four-line text of 33 tokens is `lyric` (asked above), and the
    # exact-line-count arm is pinned against the stand-in.
    with _narrowed_lyric(200, 400, 1.25):
        p4, e4 = FL.declaration_for(450, 20)
    check("...and a count NO profile covers still takes the "
          "nearest-measured-edge rule, inexact (under `_narrowed_lyric`)",
          p4 is not None and not e4)
    # THE GATE PASSES THE COUNT. Recorded rather than inferred: the picker
    # is swapped for a recorder for one call, so the check reads what the
    # gate actually handed it.
    seen = []
    real = FL.declaration_for

    def _rec(n_tok, n_lines=None):
        seen.append((n_tok, n_lines))
        return real(n_tok, n_lines)
    FL.declaration_for = _rec
    try:
        lines = CL.lines(1, "test_floor/profile_pick_reads_the_line_count",
                         where=_where(words="6-9")) * 6
        FLOOR.check(lines)
    finally:
        FL.declaration_for = real
    check("`Floor.check` hands the picker the text's line count beside its "
          "token count", seen and seen[0][1] == 6, f"{seen[:1]}")


def test_a_declared_threshold_is_not_a_corpus_percentile():
    print("\n27. an OVERRIDDEN threshold may not be reported as the "
          "corpus's percentile (M-238, M-241)")
    # WHAT THIS PINS, AND WHY THE OBVIOUS HALF OF IT WAS ALREADY RIGHT.
    # `check()`'s local `at_len` helper has returned "" for an overridden key
    # since the length curves landed, so the ", evaluated at N=... from
    # <formula>" clause never appeared beside a caller's number. That is the
    # half a reader checks first and it holds. What it did NOT cover is the
    # rest of the same parenthetical: `(human 5th percentile, lyric profile)`
    # stood beside the CALLER'S cut, and `Profile.evidence_for`'s AUC or
    # held-out false-positive rate — both measured AT THE PROFILE'S OWN
    # THRESHOLD — were printed as the evidence for it. Suppressing the curve
    # clause made the override read MORE like a fixed-percentile profile's
    # number, not less; and on the two stanza profiles, which carry no
    # curves, `at_len` suppressed nothing at all and the overridden string
    # was byte-identical to the measured one apart from the digits.
    # REPINNED 2026-11-22: ~~mattr_min 0.9111, anaphora_max 0.0333~~ are
    # removed with their checks (owner's ruling), and 2026-12-07
    # ~~function_word_ratio_max 0.1222~~ with its; two keys remain.
    SIDE = {"line_length_cv_min": "5th",
            "predictable_pair_fraction_max": "95th"}
    OVR = {"line_length_cv_min": 0.4444,
           "predictable_pair_fraction_max": 0.0555}
    by_key = {pk: code for code, (pk, _) in FL.LENGTH_SENSITIVE.items()}
    ev_key = {pk: ek for _, (pk, ek) in FL.LENGTH_SENSITIVE.items()}

    # Drawn: one rhyme pair of twelve-word lines, mostly grammar words, above
    # the predictability axis (`_trip_pairs`), repeated 24 times.
    tag = "test_floor/a_declared_threshold_is_not_a_corpus_percentile"
    sheet = list(_trip_pairs(tag, 1)[0]) * 24
    n_tok = sum(len(FLOOR.qf._tokens(l)) for l in sheet)
    prof, exact = declaration_for(n_tok, len(sheet))
    check("the fixture lands in the lyric profile, exactly — the profile "
          "whose thresholds are CURVES, so the struck helper's own "
          "branch is the one under test",
          prof is not None and prof.name == "lyric" and exact,
          f"{len(sheet)} lines, {n_tok} tokens -> "
          f"{prof.name if prof else None}, exact={exact}")

    base = {f.code: f.evidence for f in FLOOR.check(sheet, "AABB")}
    check("PREMISE: every length-sensitive finding FIRES on it under the "
          "default declaration, so neither arm below asserts over an empty "
          "list (doctrine 48)",
          set(base) >= set(FL.LENGTH_SENSITIVE),
          f"missing {sorted(set(FL.LENGTH_SENSITIVE) - set(base))}")

    for key in sorted(OVR):
        code, side = by_key[key], SIDE[key]
        claim = f"(human {side} percentile, {prof.name} profile"
        rests = prof.evidence_for(ev_key[key])
        ov = [f for f in SlopFloor(FloorDeclaration(**{key: OVR[key]}))
              .check(sheet, "AABB") if f.code == code]
        check(f"[{code}] PREMISE: it fires under the override too, so the "
              f"three checks below read a real string",
              len(ov) == 1, f"{len(ov)} finding(s)")
        if not ov:
            continue
        got = ov[0].evidence
        # THE CONTROL AND THE CLAIM ARE ONE PAIR. Without the default arm a
        # renderer that stopped naming the percentile ANYWHERE would pass.
        check(f"[{code}] CONTROL: with no override the finding still names "
              f"the corpus percentile and the profile it came from",
              claim in base[code], f"expected {claim!r}")
        check(f"[{code}] ...and with `FloorDeclaration.{key}` set it does "
              f"NOT — the caller's cut is not a percentile of any corpus",
              claim not in got,
              f"{OVR[key]} reported as the {prof.name} corpus's {side} "
              f"percentile")
        check(f"[{code}] ...and it NAMES the declaration the number came "
              f"from, rather than going silent about its provenance "
              f"(doctrine 20)",
              f"FloorDeclaration.{key}" in got)
        # `evidence_for` prices the PROFILE'S threshold. It is not a
        # property of the membership test and it moves with the cut, so it
        # may not stand beside a number the caller chose (doctrine 22).
        check(f"[{code}] CONTROL: the profile's own AUC/held-out sentence "
              f"IS quoted when the profile's own threshold was applied",
              rests in base[code], f"expected: {rests[:60]}...")
        check(f"[{code}] ...and is WITHDRAWN under the override, because it "
              f"was measured at the threshold the declaration replaced",
              rests not in got, f"still quoting: {rests[:60]}...")

    # THE HALF THE CURVE-SUPPRESSING HELPER NEVER REACHED. ~~`section`
    # carries fixed percentiles and no curves~~ — REPINNED 2026-12-07: that
    # row (one writer's poems) is removed by the owner's ruling, and the
    # only live row, `lyric`, is all curves. A FIXED-percentile row still
    # exists, superseded: `short`, measured on the song collection. It is
    # made live for the block (`_live_again`), where `at_length` is "" and
    # an override would be indistinguishable from a measurement.
    # Drawn: the first six lines of the sheet above (its one pair, three
    # times — every line one length), inside `short`'s measured 50-150.
    stanza = sheet[:6]
    s_tok = sum(len(FLOOR.qf._tokens(l)) for l in stanza)
    with _live_again("short"):
        sp, s_exact = declaration_for(s_tok, len(stanza))
        s_all = FLOOR.check(stanza, "AABBCC")
        s_ov = [f for f in SlopFloor(
            FloorDeclaration(line_length_cv_min=0.0222))
            .check(stanza, "AABBCC") if f.code == "UNIFORM_LINE_LENGTH"]
        f11 = [f for f in SlopFloor(
            FloorDeclaration(predictable_pair_fraction_max=0.8333))
            .check(stanza, "AABBCC") if f.code == "PREDICTABLE_RHYME"]
    s_base = [f for f in s_all if f.code == "UNIFORM_LINE_LENGTH"]
    check("the stanza fixture lands in `short`, exactly (made live for the "
          "block) — a profile with NO curves, where the struck helper "
          "contributed nothing",
          sp is not None and sp.name == "short" and s_exact
          and not sp.curves,
          f"{s_tok} tokens -> {sp.name if sp else None}, exact={s_exact}, "
          f"curves {sorted(sp.curves) if sp else None}")
    # REPINNED 2026-11-22: ~~LEXICAL_MONOTONY under `mattr_min` 0.9111~~,
    # and 2026-12-07 ~~FUNCTION_WORD_HEAVY~~ — both checks are removed
    # (owner's rulings), so the line-length note carries the
    # fixed-percentile half: every line of this stanza is one length.
    check("PREMISE: UNIFORM_LINE_LENGTH fires on it under both declarations",
          len(s_base) == 1 and len(s_ov) == 1,
          f"{len(s_base)} / {len(s_ov)}")
    if s_base and s_ov and sp is not None:
        check("CONTROL: the short profile's own cut is still reported as "
              "its 5th percentile",
              "(human 5th percentile, short profile" in s_base[0].evidence)
        check("...and an override under a FIXED-percentile profile is not — "
              "the defect `at_len` could not reach",
              "(human 5th percentile, short profile"
              not in s_ov[0].evidence)
        check("CONTROL: the short profile's own evidence sentence IS quoted "
              "under its own cut",
              sp.evidence_for("line_length_cv") in s_base[0].evidence)
        check("...and is withdrawn under the override: it was measured at the "
              "profile's cut and prices nothing at 0.0222",
              sp.evidence_for("line_length_cv") not in s_ov[0].evidence)

    # THE SHARPEST CASE. A row that declares NO `predictable_pair_fraction_max`
    # runs the check ONLY because a declaration supplied the cut — and the
    # finding printed `> 0.8333 (human 95th percentile, <row> profile)` for
    # a percentile that row never took. ~~It is this suite's own §11
    # fixture, under `section`~~ — REPINNED 2026-12-07: that row is removed
    # (owner's ruling), and §11's quatrain is graded on `lyric`, which
    # declares the cut. `short` is the row that measured none (§10 pins
    # that), so the same six lines under it carry the case.
    check("PREMISE: `short` declares no `predictable_pair_fraction_max`, so "
          "the fixture can only run this check there on a declaration — and "
          "under the default it does not run",
          sp is not None
          and "predictable_pair_fraction_max" not in sp.keys()
          and not any(f.code == "PREDICTABLE_RHYME" for f in s_all),
          f"{sp.name if sp else None} declares "
          f"{sorted(sp.keys()) if sp else None}")
    check("PREMISE: it fires under the declaration", len(f11) == 1,
          f"{len(f11)} finding(s)")
    if f11:
        check("a cut the profile never measured is not reported as that "
              "profile's 95th percentile",
              "(human 95th percentile, short profile"
              not in f11[0].evidence)
        check("...and the finding says the profile measured NONE, rather "
              "than implying a threshold was overridden that never existed",
              "measured no predictable_pair_fraction_max" in f11[0].evidence,
              f11[0].evidence[:120])

if __name__ == "__main__":
    for fn in (test_the_length_gate_is_a_gate,
               test_never_returns_a_score, test_too_short_is_silent,
               test_repeat_in_verse, test_single_pair_repeat_is_undecidable,
               test_radif_is_not_a_repeat,
               test_the_licence_needs_the_fraction_not_the_bare_count,
               test_shared_suffix_needs_a_real_stem, test_cliche_pair,
               test_disowned_types_are_not_written_on_the_writers_pair,
               test_cliche_pair_may_only_reject_where_it_was_measured,
               test_anaphora, test_anaphora_is_a_note_about_a_figure,
               test_thresholds_are_declared_not_hidden,
               test_length_is_a_coordinate,
               test_calibration_block_is_honest,
               test_predictability_is_demoted,
               test_out_of_domain_is_announced,
               test_the_floor_runs_on_a_song,
               test_the_song_profile_was_not_tuned_to_the_examples,
               test_the_song_profile_makes_no_separation_claim,
               test_the_song_profile_did_not_swallow_everything,
               test_the_examples_are_not_in_the_calibration_set,
               test_anaphora_tie_break_reproduces,
               test_the_two_mutants_this_suite_could_not_see,
               test_the_radif_licence_says_which_layer_it_speaks_for,
               test_the_profile_pick_reads_the_line_count,
               test_a_declared_threshold_is_not_a_corpus_percentile):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all slop-floor regressions pass")
