#!/usr/bin/env python3
"""Regressions for hazards the SONG corpus exposed in the English path.

Both were found by staging real printed song texts, not by auditing code.
Neither could have been found on Shakespeare and Whitman, because neither of
those sources contains them.

Run: python3 quality/test_english_text.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import re  # noqa: E402

import lyric_harness as lh  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402

FAILURES = []

#: The printer's marks that stand for "and the rest of the chorus". They are
#: the pointer itself, not song text; a stub is a DRAWN sung line with one of
#: them appended.
STUB_MARKS = (", &c.", " &c", ", etc.")
#: A line that mentions a pointer anywhere is never drawn as a real line.
_POINTER = re.compile(r"&|\betc\b", re.I)


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def test_apostrophes_fold():
    print("\n1. doctrine 26, finally applied to the ENGLISH path")
    # 7,550 curly apostrophes across 30 song files against 41,925 straight
    # ones: the same word arrives in two typographies from two printers.
    # Three strip sites existed and only ONE listed the curly forms -- and
    # stripping edges never helped, because in `weep'd` the mark is INSIDE.
    # The words are drawn (the last words of sung lines); a contraction is a
    # drawn stem with one mark and `d` after it, folded to the straight mark.
    tag = "test_english_text/apostrophe_stems"
    stems = [d["word"] for d in CL.draw_words(
        len(lh.APOSTROPHES), tag, where=lambda w: w.isalpha())]
    for stem, mark in zip(stems, lh.APOSTROPHES):
        check(f"mark U+{ord(mark):04X} inside a drawn word folds to U+0027",
              lh.fold_apostrophes(stem + mark + "d") == stem + "'d",
              f"seed {CL.seed()}, stem {stem!r}")
    check("every typographic variant folds, not just U+2019",
          {lh.fold_apostrophes(c + "d") for c in lh.APOSTROPHES} == {"'d"},
          f"{len(lh.APOSTROPHES)} marks fold to one")
    # A whole drawn line that holds a straight apostrophe, set in each
    # typography, folds back to the line as printed.
    tag = "test_english_text/apostrophe_lines"
    drawn = CL.lines(3, tag, where=lambda l: "'" in l and not any(
        c in l for c in lh.APOSTROPHES))
    for line in drawn:
        for mark in lh.APOSTROPHES:
            check(f"a drawn line set with U+{ord(mark):04X} folds back",
                  lh.fold_apostrophes(line.replace("'", mark)) == line,
                  f"seed {CL.seed()}, line {line!r}")
        check("a straight apostrophe is untouched",
              lh.fold_apostrophes(line) == line,
              f"seed {CL.seed()}, line {line!r}")
    tag = "test_english_text/no_apostrophe"
    plain = CL.lines(3, tag, where=lambda l: not any(
        c in l for c in "'" + lh.APOSTROPHES))
    for line in plain:
        check("a line with no apostrophe is untouched",
              lh.fold_apostrophes(line) == line,
              f"seed {CL.seed()}, line {line!r}")


def test_chorus_stubs_are_not_lines():
    print("\n2. `&c.` is a POINTER, not sung text — 941 of them in the corpus")
    # `Oh, my poor Nelly Gray, &c.` is the printer's shorthand for "and the
    # rest of the chorus". Its last token strips to `&c`, which is not a word
    # and would enter the rhyme data as one. This is line identity BY
    # REFERENCE and the repo cannot represent it (MISSING.md A-1).
    # A stub is a drawn sung line, cut at its last word, with the printed
    # mark after it.
    tag = "test_english_text/stub_lines"
    plain = CL.filter_from(letters=True)
    bases = CL.lines(len(STUB_MARKS), tag,
                     where=lambda l: not _POINTER.search(l) and plain(l))
    for i, (base, mark) in enumerate(zip(bases, STUB_MARKS)):
        stub = base.rstrip(" ,.;:!?-") + mark
        check(f"recognised: a drawn line ending in stub mark {i + 1}",
              lh.is_chorus_stub(stub), f"seed {CL.seed()}, line {stub!r}")
    # And the real thing: every line of the staged English songs that the
    # printer ended with `&c` is recognised (read from the corpus, not typed).
    printed = [l for _, ls in CL.collection() for l in ls
               if re.search(r"&c\.?$", l)]
    missed = [l for l in printed if not lh.is_chorus_stub(l)]
    check("every staged English line ending `&c` is recognised",
          bool(printed) and not missed,
          f"{len(printed)} lines, {len(missed)} missed: {missed[:2]!r}")
    tag = "test_english_text/not_stub"
    for line in CL.lines(3, tag, where=lambda l: not _POINTER.search(l)):
        check("a real line is NOT a stub",
              not lh.is_chorus_stub(line), f"seed {CL.seed()}, line {line!r}")


if __name__ == "__main__":
    test_apostrophes_fold()
    test_chorus_stubs_are_not_lines()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all English-text regressions pass")
