#!/usr/bin/env python3
"""The sentencehood layer, checked — `quality/sentencehood.py` (M-110).

    python3 quality/test_sentencehood.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from quality import corpus_lines as CL                # noqa: E402
from quality import sentencehood as SH                # noqa: E402
from quality.fixtures import seeded_lines as SL       # noqa: E402

# THE WITNESS DRAFTS ARE MECHANICAL SINCE 2026-10-27. This suite read the
# bank's `long_bridge` (four stacked lines at 8, 14, 23, 25) and five songs
# the panel passed; those were AI-written songs, deleted with the bank
# (owner-approved). `fixtures/seeded_lines.py` builds the same shapes from
# seeded dictionary words in fixed frames: a 25-line draft with noun stacks
# at 8, 14, 23 and 25, and five drafts with none. DRAWN BY THE RUN'S SEED
# since 2026-12-11 (they were the fixed seeds 100 and 1 to 5, and the lines
# below 7 to 10): a fixed seed is fixed words, and seed 100 passed by chance
# (measured: 788 of 1,000 single stack draws from the old pool read as a
# stack, so four of four at one fixed seed was a 39% chance). `SL.stack` now
# redraws until every word reads as a noun, so the shape holds at every seed.
_SEED = f"{CL.seed()}/sentencehood"
WITNESS = SL.draft(f"{_SEED}/witness", 25, (8, 14, 23, 25))
PLAIN = [SL.draft(f"{_SEED}/plain/{i}", 12) for i in range(1, 6)]

#: THE BOUNDARY LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed
#: lines). The verbless line is the first of 60 drawn plain lines of 5 to 9
#: words that the tagger reads with no finite verb and a function-tag share
#: of at least 0.38, the human verbless median the calibration measured; the
#: tagger and the tag set are the inputs `line_is_stacked` reads, never its
#: verdict. Each line passed over is printed. The fragment is the first of 20
#: drawn lines of fewer than MIN_TOKENS tokens, with at least
#: COMMAS_PER_TOKEN_MIN commas per token, that the tagger reads with no finite
#: verb and a function-tag share of at most FUNC_SHARE_MAX: every input of the
#: predicate but its length says stack, so only MIN_TOKENS keeps it out.
VERBLESS_SHARE = 0.38


def _finite(tt):
    """True when the tagged tokens hold a finite verb, by the tag set
    `line_is_stacked` reads: a FINITE tag, or VB outside `to`/modal scope."""
    prev = ""
    for _w, t in tt:
        if t in SH.FINITE or (t == "VB" and prev not in ("TO", "MD")):
            return True
        prev = t
    return False


def drawn_verbless_line():
    """-> (line, [(line, reason), ...]): the first drawn line that is
    verbless and function-word-rich, and the drawn lines passed over before
    it, each with the property of its words that passed it over."""
    from quality.features import FUNCTION_TAGS
    tag = SH.tagger()
    passed = []
    for row in CL.draw(60, "sentencehood/verbless", CL.filter_from("5-9", plain=True)):
        tt = tag(SH._tokens(row["line"]))
        share = sum(1 for _w, t in tt if t in FUNCTION_TAGS) / len(tt)
        if _finite(tt):
            passed.append((row["line"], "the tagger reads a finite verb"))
        elif share < VERBLESS_SHARE:
            passed.append((row["line"], f"function-tag share {share:.2f} < {VERBLESS_SHARE}"))
        else:
            return row["line"], passed
    raise CL.PoolTooSmall("sentencehood/verbless: no verbless, function-word-rich line in 60 drawn")


def _short_with_commas(line):
    """Fewer than MIN_TOKENS tokens, and at least COMMAS_PER_TOKEN_MIN commas
    per token."""
    n = len(SH._tokens(line))
    return (0 < n < SH.ADOPTED["MIN_TOKENS"]
            and line.count(",") / n >= SH.ADOPTED["COMMAS_PER_TOKEN_MIN"])


def drawn_fragment():
    """-> (line, [(line, reason), ...]): the first drawn short line with
    commas that the tagger reads with no finite verb and a function-tag share
    of at most FUNC_SHARE_MAX, and the lines passed over first."""
    from quality.features import FUNCTION_TAGS
    tag = SH.tagger()
    passed = []
    for row in CL.draw(20, "sentencehood/fragment", _short_with_commas):
        tt = tag(SH._tokens(row["line"]))
        share = sum(1 for _w, t in tt if t in FUNCTION_TAGS) / len(tt)
        if _finite(tt):
            passed.append((row["line"], "the tagger reads a finite verb"))
        elif share > SH.ADOPTED["FUNC_SHARE_MAX"]:
            passed.append((row["line"], f"function-tag share {share:.2f} > "
                           f"{SH.ADOPTED['FUNC_SHARE_MAX']}"))
        else:
            return row["line"], passed
    raise CL.PoolTooSmall("sentencehood/fragment: no fragment a stack but for its length in 20 drawn")


FAILURES = []


def check(msg, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {msg}")
    if detail:
        print(f"          {detail}")
    if not ok:
        FAILURES.append(msg)


def test_the_witness():
    print("\n1. the witness — a 25-line draft with four noun stacks")
    lb = WITNESS
    rep = SH.report(lb)
    check("the tagger is available in this environment (the sections below "
          "examine nothing without it)", rep["available"])
    if not rep["available"]:
        return
    flags = [f for f in rep["findings"] if f.severity == "flag"]
    check("the witness trips STACKED_DRAFT (4 of 25 is over the 0.125 "
          "ceiling)",
          [f.code for f in flags] == ["STACKED_DRAFT"],
          f"flags: {[f.code for f in flags]}")
    check("its four stacked lines are exactly the four stacks it was built "
          "with (8, 14, 23, 25)", rep["stacked"] == [8, 14, 23, 25],
          f"stacked: {rep['stacked']}")
    for i, d in enumerate(PLAIN, 1):
        r = SH.report(d)
        check(f"plain draft {i} (clauses and prepositional phrases) carries "
              "ZERO stacked lines",
              r["stacked"] == [] and not r["findings"],
              f"stacked: {r['stacked']}")


def test_the_boundary():
    print("\n2. the boundary — verbless is NOT stacked (doctrine 7)")
    # an ordinary human verbless line, function-word-rich. The calibration
    # measured human verbless lines at func-share median 0.38; the
    # predicate's ceiling is 0.15, so this shape must never trip.
    verbless, passed = drawn_verbless_line()
    for line, why in passed:
        print(f"     passed over (draw seed {CL.seed()}): {line!r}: {why}")
    check("a drawn verbless, function-word-rich line is not a stack",
          not SH.line_is_stacked(verbless), verbless)
    check("a comma-spliced noun inventory is",
          SH.line_is_stacked(SL.stack(f"{_SEED}/stack")),
          SL.stack(f"{_SEED}/stack"))
    fragment, passed = drawn_fragment()
    for line, why in passed:
        print(f"     passed over (draw seed {CL.seed()}): {line!r}: {why}")
    check("a short fragment is beneath the predicate's notice",
          not SH.line_is_stacked(fragment), fragment)
    check("an imperative is finite — a comma-spliced imperative is a "
          "sentence",
          not SH.line_is_stacked(SL.imperative(f"{_SEED}/imperative")),
          SL.imperative(f"{_SEED}/imperative"))


def test_the_gate_asks_nothing_of_small_drafts():
    print("\n3. the calibration population's own floor")
    rep = SH.report([SL.stack(f"{_SEED}/small/1"), SL.clause(f"{_SEED}/small/2"),
                     SL.clause(f"{_SEED}/small/3"), SL.phrase(f"{_SEED}/small/4")])
    check("a 4-line draft with one stacked line gets the NOTE and no flag — "
          "the ceiling was calibrated on songs of >= 8 lines and asks "
          "nothing below its own population",
          [f.code for f in rep["findings"]] == ["STACKED_LINE"],
          f"{[f.code for f in rep['findings']]}")


def test_the_mutation():
    print("\n4. MUTATION — the ceiling is load-bearing")
    lb = WITNESS
    kept = SH.ADOPTED["STACKED_FRACTION_MAX"]
    try:
        SH.ADOPTED["STACKED_FRACTION_MAX"] = 1.1
        rep = SH.report(lb)
        check("ceiling raised past 1.0 -> the flag disappears, so the "
              "constant is read and not decorative",
              not any(f.severity == "flag" for f in rep["findings"]))
    finally:
        SH.ADOPTED["STACKED_FRACTION_MAX"] = kept


def test_the_wiring():
    print("\n5. the wiring — inspect() carries the layer and says so")
    from quality.revise import Reviser
    rv = Reviser()
    lb = WITNESS
    out = rv.inspect(lb, [[1, 3]])
    check("inspect() discloses `sentencehood_checked` beside "
          "`blueprint_declared`", "sentencehood_checked" in out)
    whole = [f.code for f in out["whole"]]
    check("STACKED_DRAFT reaches inspect()'s whole-draft set — the same "
          "seam `song`'s exit 3 and verify()'s new_flags read",
          "STACKED_DRAFT" in whole, f"whole: {whole}")
    per = [f.code for fs in out["per_line"].values() for f in fs]
    check("the per-line notes name their lines through the same fold",
          per.count("STACKED_LINE") == 4)


if __name__ == "__main__":
    for fn in (test_the_witness, test_the_boundary,
               test_the_gate_asks_nothing_of_small_drafts,
               test_the_mutation, test_the_wiring):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {'; '.join(FAILURES)}")
        sys.exit(1)
    print("a line of stacked nouns is not a sung phrase, and now a gate "
          "says so")
