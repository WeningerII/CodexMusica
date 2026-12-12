#!/usr/bin/env python3
"""The two halves of one comparison align from OPPOSITE ends, ON PURPOSE.

    python3 quality/test_align.py

WHAT THIS FILE PINS
-------------------
`channel_agreement` was fixed on 2026-08-11 to align two anchors flush RIGHT
(doctrine 95), because rhyme is a suffix relation. `score` — fifty lines below
it, inside the same call — still reads `anc_a[i]` against `anc_b[i]`, flush
LEFT. So the band asks its question tail-aligned and the scalar computes the
magnitude head-aligned, on the same two anchors.

That is now a DECLARED coordinate (`Declaration.scalar_alignment`) rather than
an accident nobody had written down, and this file is the pin: which half uses
which alignment, WHY they are allowed to differ, and the held-out measurement
that left the default where it is.

WHY IT IS DECLARED RATHER THAN FIXED
------------------------------------
Doctrine 5 forbids shipping a change that does not beat the incumbent held out.
Priced the way `theta_coda` was — a random-pair FPR corpus AND a true-positive
corpus, each split in half, both halves reported:

    corpus                     head (shipped)        tail
    sonnet oracle, all 152     82 / 1014             82 / 1014
      calibration half         43 / 510              43 / 510
      HELD-OUT half            39 / 504              39 / 504
    random pairs, relation FPR
      calibration half         2.37%                 2.37%
      HELD-OUT half            2.17%                 2.17%
    random pairs, ADMITTED FPR (relation AND total >= theta_rhyme)
      calibration half         1.20%                 1.10%
      HELD-OUT half            0.90%                 0.93%
    scalar `total` moves       —                     59.0% of 6,000 pairs
    RELATION flips             —                     0 of 6,000
    ADMITTED flips             —                     4 of 6,000 (1 up, 3 down)

REPINNED 2026-08-11, after `Declaration.coda_agreement` defaulted to
`identity` (cell BA, `quality/RESULTS_CODA_SHAPE.md`): re-derived in full,
same methodology, both `DECL` and `TAIL` now carrying the identity coda —
`sample(6000)` at this file's own `SEED`, split `k % 2` exactly as
`redteam_band.py`'s `fit_half` convention does, calibration = even indices.
The random-pair FPR rows moved (3.53%->2.37%, 3.50%->2.17%; 1.57%->1.20%,
1.17%->0.90%) — this is the SAME reduction `RESULTS_CODA_SHAPE.md` reports
for the identity fix taken alone, so nothing here is a new finding, only the
consequence of an already-priced one arriving in this table too. The
sonnet-oracle and RELATION rows are UNCHANGED IN SHAPE: the relation still
never flips between alignments, and the oracle is still blind to the
alignment coordinate by the same structural argument (doctrine 95) — only
its own digit moved, because it is downstream of the SAME oracle
`battery.py` pins.

Two of those rows are the whole argument. The RELATION never flips, because the
relation is decided by `channel_agreement`, which tail-aligns whatever the
scalar does. And the sonnet oracle does not move by a single pair in either
half — the same structural blind spot doctrine 95 names, arriving from the
other side: a mandated pair's best alignment is already the equal-length one,
so the corpus that is supposed to catch everything is incapable of pricing
this. What is left is 0.00pp of held-out FPR difference on five flips in six
thousand. Nothing beats anything, so nothing changes, and BOTH readings stay
reachable so the difference stays measurable (doctrine 84).
"""

import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as L  # noqa: E402
from lyric_harness import (Declaration, Lexicon, admits,  # noqa: E402
                           anchor, channel_agreement, score,
                           syllabify, vowel_sim)
from quality import corpus_lines as CL  # noqa: E402

SEED = 20260811
N_PAIRS = 800          # small on purpose: this file runs inside the mutation
                       # runner's baseline, so it is priced in CPU seconds.

FAILURES = []
LEX = Lexicon()
DECL = Declaration()
TAIL = Declaration(scalar_alignment="tail")


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def anchor_of(word):
    phones, oov = LEX.transcribe_word(word)
    if oov or not phones:
        return None
    return anchor(syllabify(phones))


def sample(n):
    """Random CMUdict pairs, anchors resolved once."""
    rng = random.Random(SEED)
    words = [w for w in LEX.entries if w.isalpha() and 2 <= len(w) <= 12]
    out = []
    while len(out) < n:
        a, b = rng.choice(words), rng.choice(words)
        if a == b:
            continue
        aa, bb = anchor_of(a), anchor_of(b)
        if aa and bb:
            out.append((a, b, aa, bb))
    return out


def _raw_cmudict():
    """-> {word: set of readings} read straight from cmudict.dict with no
    loader in between, so §1's expected alignment rests on the file."""
    out = {}
    with open(os.path.join(HERE, "..", "cmudict.dict"), encoding="utf-8") as f:
        for line in f:
            parts = line.split("#")[0].split()
            if len(parts) < 2 or line.startswith(";;;"):
                continue
            w = parts[0].split("(")[0].lower()
            out.setdefault(w, set()).add(tuple(parts[1:]))
    return out


RAW = _raw_cmudict()


def raw_anchor(w):
    """-> [(bare vowel, stress digit), ...] of the word's anchor, read from
    its ONE raw cmudict.dict reading: every vowel from the last one marked
    1 or 2 to the end (the last vowel when none is marked). None when the
    file gives the word other than one reading, or the lexicon's first
    reading (the one `anchor_of` reads) is not that reading."""
    r = RAW.get(w)
    if not r or len(r) != 1 or not w.isalpha():
        return None
    ph = next(iter(r))
    v = LEX.pronunciation_variants(w)
    if not v or tuple(v[0]) != ph:
        return None
    vs = [(p[:-1], int(p[-1])) for p in ph if p[-1].isdigit()]
    marked = [k for k, (_, s) in enumerate(vs) if s in (1, 2)]
    return vs[marked[-1] if marked else len(vs) - 1:] if vs else None


def unequal_pairs(n):
    """-> n pairs (a, b, raw anchor of a, raw anchor of b) whose raw anchors
    differ in length. Words are drawn from the line-ending words of the song
    collection (`corpus_lines.draw_words`) and paired in drawn order; a pair
    is kept on its raw anchor lengths alone, never on what the code says."""
    words = [d["word"] for d in CL.draw_words(
        6 * n, "align/unequal", where=lambda w: raw_anchor(w) is not None)]
    out = []
    for a, b in zip(words[0::2], words[1::2]):
        ra, rb = raw_anchor(a), raw_anchor(b)
        if len(ra) != len(rb):
            out.append((a, b, ra, rb))
        if len(out) == n:
            return out
    raise AssertionError(f"PREMISE: {len(out)} unequal-length pairs among "
                         f"{len(words)} drawn words at seed {CL.seed()}, "
                         f"fewer than {n}")


# ---------------------------------------------------------------------------
# 1. WHICH HALF READS WHICH END — stated as a difference, not as two numbers
# ---------------------------------------------------------------------------

def test_the_two_halves_read_opposite_ends():
    print("\n1. the band aligns from the TAIL and the scalar from the HEAD, "
          "by declaration")
    # Drawn (2026-12-11, no typed words): N_PAIRS pairs of line-ending words
    # whose anchors, read from the raw dictionary file, differ in length. On
    # EQUAL lengths the two alignments are the same computation, which is
    # exactly why every test in this repo passed for the life of the project
    # (doctrine 95). The expected answer is worked out from the file's own
    # vowels and stress marks, aligned flush RIGHT, never from `score`.
    rows = unequal_pairs(N_PAIRS)
    print(f"          drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw "
          f"others): first pairs {[(a, b) for a, b, _, _ in rows[:4]]}")
    check("the fixture is unequal-length, or this file tests nothing",
          all(len(anchor_of(a)) == len(ra) and len(anchor_of(b)) == len(rb)
              and len(ra) != len(rb) for a, b, ra, rb in rows),
          f"{len(rows)} pairs, every one with anchors of different lengths "
          f"by the raw file, and the engine's anchors of those same lengths")

    def expected(ra, rb, tail):
        n = min(len(ra), len(rb))
        xa, xb = (ra[-n:], rb[-n:]) if tail else (ra[:n], rb[:n])
        return [(round(vowel_sim(p[0], q[0]), 3),
                 1.0 if (p[1] > 0) == (q[1] > 0) else 0.0)
                for p, q in zip(xa, xb)]

    wrong, separating = [], 0
    for a, b, ra, rb in rows:
        want = expected(ra, rb, tail=True)
        separating += ([x[0] for x in want]
                       != [x[0] for x in expected(ra, rb, tail=False)])
        st = score(anchor_of(a), anchor_of(b), TAIL, a, b)
        got = [(x["nucleus"], x["stress"]) for x in st["syllables"]]
        if got != want:
            wrong.append((a, b, got, want))
    check("...and `scalar_alignment='tail'` reports the TAILS instead",
          not wrong,
          f"first disagreements (pair, got, expected): {wrong[:4]}" if wrong
          else f"{len(rows)} pairs: every compared syllable's nucleus and "
          f"stress agree with the raw file's last vowels, aligned flush "
          f"RIGHT. Both readings are REACHABLE: doctrine 84 keeps a "
          f"demonstration alive rather than optimising it away, and an "
          f"unreachable alternative is a claim nobody can check.")
    check("the drawn pairs can tell the tail from the head at all",
          separating >= len(rows) // 2,
          f"{separating} of {len(rows)} pairs give different expected "
          f"nucleus similarities aligned from the head and from the tail "
          f"(counted from the raw file alone, stress left out); the floor "
          f"is half")
    # REMOVED 2026-12-11: `score()` reports the HEADS (remember/her) — covered
    # by test_mut_band `the two halves of one comparison read the same anchor
    # differently` (section 7), on a drawn unequal-length pair.
    # REMOVED 2026-12-11: the two readings give different totals — repeats
    # section 3 `the scalar total moves on most of them`.
    # REMOVED 2026-12-11: the BAND reads the tails on remember/her — cannot
    # fail for its stated reason: head-aligned it still returns (True, True),
    # as this file said; test_mut_band section 1 (a) catches a head band.
    # The verdict-equal-under-both-readings check moved into section 3's loop.
    # REMOVED 2026-12-11: `get to go` ~ `ceipt` — repeats test_mut_band
    # `band_is_tail_aligned` (a), the reference twin over every sampled pair,
    # and (c), a drawn phrase whose first word alone rhymes.


# ---------------------------------------------------------------------------
# 2. THE COORDINATE — declared, defaulted, and loud on anything else
# ---------------------------------------------------------------------------

def test_the_coordinate_is_declared():
    print("\n2. `scalar_alignment` is a coordinate of the Declaration "
          "(doctrine 1)")
    check("it exists and defaults to the present behaviour",
          Declaration().scalar_alignment == "head",
          f"got {Declaration().scalar_alignment!r}. The default is the "
          f"INCUMBENT, not the winner: nothing beat it held out, so nothing "
          f"changed. Changing this line is a decision with a test attached.")
    # Drawn (2026-12-11): one random dictionary pair. The premise is that
    # both anchors are read: `score` answers NO_ANCHOR before it ever looks
    # at the alignment, so an unread word would make the refusal unreachable.
    a, b, aa, bb = sample(1)[0]
    if not (aa and bb):
        raise AssertionError(f"PREMISE: {a}/{b} has an unread anchor, so "
                             f"score() never reaches scalar_alignment")
    raised = False
    try:
        score(aa, bb, Declaration(scalar_alignment="middle"))
    except ValueError:
        raised = True
    check("an undeclared value RAISES rather than silently picking one",
          raised,
          f"on {a}/{b}: a third value that quietly behaved like `head` "
          f"would be a coordinate that lies about its own range")
    check("it survives the declaration's own printer",
          '"scalar_alignment": "head"' in Declaration().show(),
          "every report prints the declaration; a coordinate that does not "
          "appear there is not declared, it is hidden")


# ---------------------------------------------------------------------------
# 3. THE MEASUREMENT, RE-RUN — not the recorded numbers, the live ones
# ---------------------------------------------------------------------------

def test_the_price_reproduces():
    print(f"\n3. the held-out price, re-measured on {N_PAIRS} random CMUdict "
          f"pairs")
    rows = sample(N_PAIRS)
    uneq = sum(1 for _, _, a, b in rows if len(a) != len(b))
    moved = relflip = admflip = 0
    entangled = []
    for a, b, aa, bb in rows:
        sh, st = score(aa, bb, DECL, a, b), score(aa, bb, TAIL, a, b)
        if channel_agreement(aa, bb, DECL) != channel_agreement(aa, bb, TAIL):
            entangled.append((a, b))
        if abs(sh["total"] - st["total"]) > 1e-9:
            moved += 1
        if sh["relations"] != st["relations"]:
            relflip += 1
        if admits(sh, DECL.theta_rhyme) != admits(st, TAIL.theta_rhyme):
            admflip += 1
    check("the sample is majority unequal-length, so it can see the "
          "difference at all",
          uneq / len(rows) > 0.5,
          f"{uneq} of {len(rows)} ({uneq/len(rows):.1%}). A sample of "
          f"equal-length pairs would pass every check in this file while "
          f"measuring nothing — that is doctrine 95's own blind spot, and it "
          f"is a property of the SAMPLE, not of the assertions.")
    check("the scalar total moves on most of them: the coordinate is not "
          "cosmetic",
          moved / len(rows) > 0.5,
          f"{moved} of {len(rows)} ({moved/len(rows):.1%}) totals differ "
          f"between the two readings")
    check("...and the RELATION never moves, because the band tail-aligns "
          "regardless",
          relflip == 0,
          f"{relflip} relation flips. This is why the change is a magnitude "
          f"question and not a taxonomy question, and it is the reason the "
          f"sonnet oracle cannot price it.")
    check("the band's verdict is the same under both scalar readings",
          not entangled,
          f"first pairs whose verdict moved: {entangled[:4]}" if entangled
          else f"channel_agreement equal under DECL and TAIL on all "
          f"{len(rows)} pairs. The coordinate moves the scalar only; if this "
          f"ever fails, the two halves have become entangled and the "
          f"measurement in this section is void")
    check("the ADMITTED verdict moves on a handful, and that handful is the "
          "entire measurable difference",
          admflip <= len(rows) // 100,
          f"{admflip} of {len(rows)} ({admflip/len(rows):.2%}) change whether "
          f"`admits()` says rhyme. Held out on 6,000 pairs this is 5 flips, 3 "
          f"one way and 2 the other, and the FPR difference is 0.00pp. "
          f"Doctrine 5: a change that does not beat the incumbent held out "
          f"does not ship because it is more principled.")


# ---------------------------------------------------------------------------
# 4. THE TRUE-POSITIVE ARM, ON A SLICE: DELETED 2026-12-08 by the owner's
# ruling that no check reads one work's text. It read 20 sonnets and showed
# the two alignments agree on every mandated pair there.
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    for fn in (test_the_two_halves_read_opposite_ends,
               test_the_coordinate_is_declared,
               test_the_price_reproduces):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all scalar/band alignment regressions pass")
