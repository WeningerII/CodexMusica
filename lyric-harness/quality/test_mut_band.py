#!/usr/bin/env python3
"""Regressions written to KILL surviving mutations — signal, anchor, band.

    python3 quality/test_mut_band.py

Every check here exists because `quality/mutate.py` planted a defect and no
existing test noticed. The file is named after the instrument that found the
holes rather than after a feature, because that is what it is: the record of
what a positive control on the test suite turned up.

TWO KINDS OF CHECK, AND THE FIRST KIND IS THE POINT
---------------------------------------------------
Most of this repo's comparator tests are POSITIVE CASES: someone writes
`nation`/`station` and checks that it passes. Doctrine 94 is the finding that a
positive-case suite cannot detect a rule that is too GENEROUS, because a
generous rule passes every positive case by construction — and doctrine 95 is
the finding that an EQUAL-LENGTH positive case cannot detect an ALIGNMENT
defect, because the two alignments compute the same thing on equal lengths.
Both of those are properties of the example, not of the assertion, so no amount
of care in writing `check(...)` lines fixes them.

So the load-bearing checks below are not examples at all. They are:

  * a REFERENCE IMPLEMENTATION of the band predicate, stated independently in
    this file and asserted to agree with the shipped one over ~1,500 real
    CMUdict anchor pairs, together with a NON-VACUITY count proving that a
    head-aligned reading would disagree on hundreds of them; and
  * a FALSE-POSITIVE RATE against a reference line that needs no judgement,
    with a declared ceiling, and a TRUE-POSITIVE floor beside it so that the
    ceiling cannot be met by making the rule useless.

The examples that follow are there to name the failure in words a reader can
check, not to do the detecting.
"""

import collections
import functools
import os
import random
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

import lyric_harness as L  # noqa: E402
from lyric_harness import (Declaration, Lexicon, RHYME_RELATIONS,  # noqa: E402
                           admits,
                           anchor, best_score, channel_agreement, cluster_sim,
                           line_anchors, score, syllabify, vowel_sim)

#: Doctrine 66. The pair sample below is drawn with this and nothing else.
SEED = 20260811

#: How many random CMUdict pairs the rate checks are measured on. Fixed, so
#: that the rates below are reproducible numbers rather than a mood.
N_PAIRS = 1200

#: Doctrine 22: a threshold is stated as a RATE. Measured at the shipped
#: settings on the sample below: 3.33% of random dictionary pairs are TYPED as
#: rhyme where strict identity says otherwise, and 0.67% are actually ADMITTED
#: (scalar and relation both). The nearest mutant reading is theta_coda
#: reverted to 0.60, which gives 10.50% and 2.58%. The ceilings sit between,
#: nearer the observation than the mutant, and they are pre-registered here so
#: that a change which moves them has to argue rather than merely pass.
#: RE-MEASURED 2026-09-22 on relation SETS (RHYME membership) with
#: nucleus_agreement="licensed": shipped 0.00% typed and 0.00% admitted;
#: theta_coda at a 0.60 scalar 0.50% / 0.50%. The ceilings are UNCHANGED and
#: NEITHER separates that mutant any more — the nucleus identity already
#: refuses what the looser coda would admit. Not tuned to make it.
TYPED_FPR_CEILING = 0.060
ADMITTED_FPR_CEILING = 0.012

FAILURES = []
LEX = Lexicon()
DECL = Declaration()

# ---------------------------------------------------------------------------
# THE WORDS ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed lines)
# ---------------------------------------------------------------------------
# Six thousand words that end sung lines of the song collection are drawn
# (`corpus_lines.draw_words`) and read in order; each word a check needs is
# the first drawn word of its kind. A kind is what CMUdict's own entry says
# of the word (`cmu_raw_entries`, the dictionary before any respelling). The
# PRICED pair alone is chosen with two of the comparator's own measures
# (`cluster_sim`, `vowel_sim`), which are its premise: the band's cut on
# them is the subject. The drawn words are printed once with the seed.
RAW = LEX.cmu_raw_entries


def _bare(p):
    return p.rstrip("012")


def _vs(ph):
    return [k for k, x in enumerate(ph) if x[-1].isdigit()]


@functools.lru_cache(maxsize=None)
def _entry(w):
    """-> the word's one dictionary entry when the lexicon also gives it one
    reading and it is three or more plain letters; else None."""
    e = RAW.get(w, ())
    if len(e) != 1 or not (w.isalpha() and len(w) > 2):
        return None
    return tuple(e[0]) if len(LEX.pronunciation_variants(w)) == 1 else None


@functools.lru_cache(maxsize=None)
def _mono(w):
    """-> (sounds before the vowel, the vowel, sounds after it) of an
    `_entry` word of one stressed syllable with a consonant either side of
    its vowel, the closing one not R; else None."""
    ph = _entry(w)
    if ph is None or len(_vs(ph)) != 1:
        return None
    i = _vs(ph)[0]
    if ph[i][-1] != "1" or i == 0 or i == len(ph) - 1 or ph[i + 1] == "R":
        return None
    return ph[:i], _bare(ph[i]), ph[i + 1:]


def _stress(w):
    """-> the stress marks of an `_entry` word's vowels, in order."""
    ph = _entry(w)
    return None if ph is None else "".join(ph[k][-1] for k in _vs(ph))


def _draw():
    D = types.SimpleNamespace()
    pool = [d["word"] for d in CL.draw_words(6000, "mut-band/words")]
    monos = [w for w in pool if _mono(w)]

    def first(test, what):
        for w in pool:
            if test(w):
                return w
        raise SystemExit(f"draw seed {CL.seed()}: the 6,000 drawn words "
                         f"hold no {what}")

    # RHYMES: twenty pairs of line-ending words that the dictionary rhymes
    # (`corpus_lines.draw_word_pairs`), each word with one reading.
    D.rhymes = CL.draw_word_pairs(20, "mut-band/rhymes", "rhyme",
                                  where=lambda w: _entry(w) is not None)
    # PAIR: two one-syllable words alike from the vowel on, begun otherwise.
    by_rime = collections.defaultdict(list)
    for w in monos:
        by_rime[_mono(w)[1:]].append(w)
    # Neither is a word the engine demotes: the first also opens EXPOSE's
    # phrase, where a demoted word would carry no stress to anchor on.
    demoted = L.WEAK_ALWAYS | L.WEAK_NONFINAL
    a = first(lambda w: _mono(w) is not None and w not in demoted and any(
        _mono(x)[0] != _mono(w)[0] for x in by_rime[_mono(w)[1:]]),
        "one-syllable rhyme")
    D.pair = (a, next(x for x in by_rime[_mono(a)[1:]]
                      if _mono(x)[0] != _mono(a)[0]))
    # EXPOSE: a phrase of three words. Its first is PAIR's first word, its
    # second a drawn word the engine demotes (`WEAK_ALWAYS`,
    # `WEAK_NONFINAL`), its third a one-syllable word that shares no sound
    # with PAIR's second word, which is the word the phrase is set against.
    # The reader must offer an anchor of the phrase that reaches back past
    # its last word (`line_anchors`): the first weak word and last word, in
    # drawn order, that give one are used.
    weak = [w for w in pool if w.isalpha()
            and w in (L.WEAK_ALWAYS | L.WEAK_NONFINAL)]
    far = [w for w in monos if not (
        set(map(_bare, _entry(w))) & set(map(_bare, _entry(D.pair[1]))))]
    D.expose = next(
        ((f"{D.pair[0]} {k} {f}", D.pair[1]) for k in weak for f in far[:5]
         if max(len(x) for x in line_anchors(
             LEX, f"{D.pair[0]} {k} {f}", promote=False)[0]) >= 2), None)
    if D.expose is None:
        raise SystemExit(f"draw seed {CL.seed()}: no phrase whose anchor "
                         f"reaches back past its last word")
    # PRICED: two one-syllable words on one vowel whose closings differ and
    # score 0.60 or more, and under 0.80, on `cluster_sim`.
    D.priced = None
    for w in monos:
        for x in monos:
            if (x != w and _mono(x)[1] == _mono(w)[1]
                    and _mono(x)[2] != _mono(w)[2]
                    and 0.60 <= cluster_sim(list(_mono(w)[2]),
                                            list(_mono(x)[2])) < 0.80):
                D.priced = (w, x)
                break
        if D.priced:
            break
    if not D.priced:
        raise SystemExit(f"draw seed {CL.seed()}: no priced pair")
    # SEMI: a one-syllable word, and a two-syllable word stressed on its
    # first whose LAST syllable has that word's vowel and closing.
    def last_syllable(w):
        ph = _entry(w)
        if _stress(w) != "10":
            return None
        k = _vs(ph)[1]
        return _bare(ph[k]), ph[k + 1:]
    tails = collections.defaultdict(list)
    for w in pool:
        if last_syllable(w):
            tails[last_syllable(w)].append(w)
    short = first(lambda w: _mono(w) is not None and bool(tails[_mono(w)[1:]]),
                  "word with a longer word ending as it does")
    D.semi = (tails[_mono(short)[1:]][0], short)
    # LATE: a word whose last vowel is a secondary stress after its primary.
    # It is the last word of a drawn line: the word draw keeps only words
    # with an end key, and these have none.
    late = functools.lru_cache(maxsize=None)(lambda w: (
        _stress(w) is not None and len(_stress(w)) >= 2
        and _stress(w)[-1] == "2" and "1" in _stress(w)[:-1]))
    D.late = CL.draw(1, "mut-band/late", lambda l: bool(CL.words_of(l))
                     and late(CL.words_of(l)[-1]))[0]["last_word"]
    # ANCHORS: a two-syllable word stressed on its last; one stressed on its
    # first; a one-syllable word; a word of four or more syllables with a
    # secondary stress, then its primary on the last but one.
    D.anchors = [
        first(lambda w: _stress(w) == "01", "word stressed on its last"),
        first(lambda w: _stress(w) == "10", "word stressed on its first"),
        D.pair[0],
        first(lambda w: _stress(w) is not None and len(_stress(w)) >= 4
              and _stress(w)[-2:] == "10" and "2" in _stress(w)[:-2],
              "long word with an early secondary stress"),
    ]
    # ONE CONSONANT: a two-syllable word stressed on its first with exactly
    # one consonant between its vowels.
    def single(w):
        ph = _entry(w)
        return (_stress(w) == "10"
                and _vs(ph)[1] - _vs(ph)[0] == 2)
    D.single = first(single, "word with one consonant between two vowels")
    return D


from quality import corpus_lines as CL  # noqa: E402
D = _draw()
print(f"drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): "
      f"{vars(D)}")
#: The other side of the same coin. A ceiling alone can always be met by making
#: the rule refuse everything, so the drawn rhymes have to stay at 20/20.
CANONICAL_RHYMES = list(D.rhymes)


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def anchor_of(word):
    """The rhyme anchor of one word, or None where CMUdict refuses it."""
    phones, oov = LEX.transcribe_word(word)
    if oov or not phones:
        return None
    return anchor(syllabify(phones))


def rel(a, b, decl=None, profile=None):
    d = decl or DECL
    aa, _, _ = line_anchors(LEX, a, promote=d.final_promotion)
    bb, _, _ = line_anchors(LEX, b, promote=d.final_promotion)
    s = best_score(aa, bb, d, a, b, profile=profile)
    return s["relations"], s["total"]


def is_rhyme(rels):
    """RHYME is IN the pair's relation set (any of `RHYME_RELATIONS`)."""
    return bool(set(rels) & RHYME_RELATIONS)


# ---------------------------------------------------------------------------
# The reference implementations. These are the whole point of the file.
# ---------------------------------------------------------------------------

def band_reference(anc_a, anc_b, decl, align="tail"):
    """An INDEPENDENT statement of the conjunctive band. -> (nucleus, coda).

    Written out here rather than imported so that a mutation of the shipped
    function has something to disagree WITH. It is a twin, and a twin is the
    price of an oracle; the alternative — asserting on examples — is what let
    the head-alignment defect ship from the first commit.

    Three properties are stated separately because each one was a separate
    finding:
      tail alignment      rhyme aligns flush RIGHT (doctrine 95).
      minimum, not mean   the weakest ALIGNED SYLLABLE decides, so a strong
                          first syllable cannot buy a weak second (doctrine 21
                          one layer up).
      absent == absent    two ABSENT codas carry no EVIDENCE and plainly AGREE;
                          `see`/`free` is a perfect rhyme and a quarter of the
                          sonnets' mandated pairs are open-syllable
                          (doctrine 25).

    `align='head'` reproduces the SHIPPED-UNTIL-2026-08-11 reading and exists
    only so the non-vacuity check below can count how often it differs. Keeping
    the wrong reading reachable is doctrine 84's rule: a doctrine whose
    demonstration has been optimised away is a sentence nobody can check.

    UPDATED 2026-08-11: `Declaration.coda_agreement` defaults to `"identity"`
    as of cell BA's fix (RESULTS_CODA_SHAPE.md), so a twin that only ever
    computes the SCALAR reading is no longer a twin of the shipped default —
    it was comparing a live function against a frozen one and calling the
    1,200-pair disagreement a defect. The identity branch below is written
    independently (exact tuple comparison, per aligned syllable) rather than
    by calling `coda_agrees`, for the same reason the scalar branch was
    written out rather than imported: a twin built from the code under test
    has nothing to disagree with.
    """
    n = min(len(anc_a), len(anc_b))
    if not n:
        return False, False
    if align == "tail":
        ta = anc_a[len(anc_a) - n:]
        tb = anc_b[len(anc_b) - n:]
    else:
        ta, tb = anc_a[0:n], anc_b[0:n]
    if decl.nucleus_agreement == "scalar":
        nucs = [vowel_sim(ta[i]["nucleus"], tb[i]["nucleus"]) for i in range(n)]
        nuc_ok = min(nucs) >= decl.theta_nucleus
    else:
        # identity per aligned syllable; "licensed" also admits a declared
        # licence pair (AH~IH), unstressed on both sides when so declared.
        # Written out, not imported from `nucleus_agrees` (a twin).
        # The before-R licence (IY~IH, PR #527) admits its pair at any
        # stress when both codas begin with R.
        lic = {frozenset(p) for p in decl.nucleus_licence}
        lic_r = {frozenset(p) for p in decl.nucleus_licence_before_r}
        def _ok(x, y):
            if x["nucleus"] == y["nucleus"]:
                return True
            if decl.nucleus_agreement != "licensed":
                return False
            pair = frozenset((x["nucleus"], y["nucleus"]))
            if pair in lic_r and list(x["coda"])[:1] == ["R"] \
                    and list(y["coda"])[:1] == ["R"]:
                return True
            if pair not in lic:
                return False
            return not decl.nucleus_licence_unstressed_only or (
                x["stress"] == 0 and y["stress"] == 0)
        nuc_ok = all(_ok(ta[i], tb[i]) for i in range(n))
    # The consonant channel is every consonant after the first compared
    # nucleus: each aligned coda AND the onset of every aligned syllable after
    # the first (ki-tchen/li-sten differ there, not in a coda). 2026-09-22.
    cons = [(ta[i]["coda"], tb[i]["coda"]) for i in range(n)]
    cons += [(ta[i].get("onset") or [], tb[i].get("onset") or [])
             for i in range(1, n)]
    if decl.coda_agreement == "scalar":
        cods = [1.0 if (not ca and not cb) else cluster_sim(list(ca), list(cb))
                for ca, cb in cons]
        return nuc_ok, min(cods) >= decl.theta_coda
    if decl.coda_agreement == "identity":
        # Every aligned consonant cluster must be the EXACT same phone tuple.
        # An absent one is the empty tuple on both sides, which compares
        # equal by the same `() == ()` doctrine 25 already relies on.
        cod_ok = all(tuple(ca) == tuple(cb) for ca, cb in cons)
        return nuc_ok, cod_ok
    raise ValueError(f"band_reference has no independent statement for "
                      f"coda_agreement={decl.coda_agreement!r}")


def identity_relations(a, b):
    """EVERY relation STRICT IDENTITY supports, tail-aligned — a SET (a
    perfect rhyme is also assonance and consonance). No judgement.

    NOT ground truth for rhyme — the graded band exists on purpose and a rule
    tuned to agree with identity would delete slant rhyme, which is the point
    of having a band (doctrine 3/24). It is a REFERENCE LINE that needs no
    human, so the rate below is computable forever and by anyone.
    """
    n = min(len(a), len(b))
    if not n:
        return None
    ta, tb = a[len(a) - n:], b[len(b) - n:]
    nuc = all(ta[i]["nucleus"] == tb[i]["nucleus"] for i in range(n))
    cod = (all(tuple(ta[i]["coda"]) == tuple(tb[i]["coda"]) for i in range(n))
           and all(tuple(ta[i].get("onset") or ()) == tuple(tb[i].get("onset")
                                                            or ())
                   for i in range(1, n)))
    has_consonant = (any(ta[i]["coda"] or tb[i]["coda"] for i in range(n))
                     or any(ta[i].get("onset") or tb[i].get("onset")
                            for i in range(1, n)))
    return frozenset(r for r, ok in (("RHYME", nuc and cod),
                                     ("ASSONANCE", nuc),
                                     ("CONSONANCE", cod and has_consonant))
                     if ok)


def sample_anchor_pairs(n, rng):
    """Random CMUdict pairs with both anchors readable. The marginals are the
    dictionary's own; there is no label here to leak (doctrine 13)."""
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


PAIRS = sample_anchor_pairs(N_PAIRS, random.Random(SEED))


# ---------------------------------------------------------------------------
# 1. ALIGNMENT — the mutation the whole suite missed
# ---------------------------------------------------------------------------

def test_band_is_tail_aligned():
    print("\n1. THE BAND ALIGNS FLUSH RIGHT (mutation M1 — survived the whole "
          "suite on 2026-08-11)")
    # (a) the shipped function agrees with the reference on every sampled pair.
    disagree = [(a, b) for a, b, aa, bb in PAIRS
                if channel_agreement(aa, bb, DECL)
                != band_reference(aa, bb, DECL)]
    check("channel_agreement matches the tail-aligned reference on every "
          f"one of {len(PAIRS)} random CMUdict anchor pairs",
          not disagree,
          "first disagreements: " + str(disagree[:4]) if disagree
          else "the reference states tail alignment, a minimum over aligned "
               "syllables, and absent==absent, independently of the shipped "
               "code")

    # (b) NON-VACUITY. Without this the check above passes for a suite made of
    #     equal-length pairs, which is exactly how the defect survived.
    unequal = [(aa, bb) for _, _, aa, bb in PAIRS if len(aa) != len(bb)]
    # Counted under the SCALAR nucleus since 2026-09-22: alignment is a
    # property of which syllables are compared, not of the nucleus shape, and
    # under the shipped licensed identity most random pairs fail BOTH
    # alignments (135 witnesses measured), which hides the difference this
    # guard counts. The shipped declaration must still show some.
    scalar = Declaration(nucleus_agreement="scalar")
    witnesses = [1 for aa, bb in unequal
                 if band_reference(aa, bb, scalar)
                 != band_reference(aa, bb, scalar, align="head")]
    shipped_w = sum(1 for aa, bb in unequal
                    if band_reference(aa, bb, DECL)
                    != band_reference(aa, bb, DECL, align="head"))
    check("the sample is NOT degenerate: hundreds of pairs distinguish head "
          "from tail alignment",
          len(witnesses) >= 200 and shipped_w > 0,
          f"{len(unequal)} of {len(PAIRS)} pairs are unequal-length "
          f"({len(unequal)/len(PAIRS):.1%}); head and tail alignment disagree "
          f"on {len(witnesses)} of them ({shipped_w} under the shipped "
          f"licensed nucleus). On the 152 sonnets the same two "
          f"figures are 67.8% and 79.9%. If this number ever reaches 0 the "
          f"check above has gone vacuous and proves nothing.")

    # (c) the exposing case, in words, so a reader can check the machine.
    # Drawn (EXPOSE): a three-word phrase whose FIRST word rhymes with the
    # word it is set against and whose last word shares no sound with it.
    r, t = rel(*D.expose)
    check("a phrase whose first word alone rhymes with the other word is "
          "NOT a rhyme",
          not is_rhyme(r),
          f"{D.expose}: {r} at {t:.3f}. Head-aligned this compares the "
          f"phrase's first syllable with the word's, finds them alike and "
          f"types the pair as RHYME. Tail-aligned it compares the last "
          f"syllables, which share nothing. A pair of that shape is the "
          f"report line the whole red-team round started from.")


# ---------------------------------------------------------------------------
# 2. THE REDUCTION IS A MINIMUM, AND ABSENCE AGREES
# ---------------------------------------------------------------------------

def test_reduction_and_absence():
    print("\n2. the conjunctive reduction (mutations M2, M3, M4)")
    # ~~min -> max anywhere in the reduction shows up as a disagreement with
    # the reference on multisyllabic anchors~~ -- at the SHIPPED declaration
    # that is now true of the CONSONANT half only (M3). Struck 2026-09-26:
    # since fa80a8f7 (#375's N-relation model, on main via #380)
    # `nucleus_agreement` defaults to "licensed", and under any non-scalar
    # shape `channel_agreement` overwrites the `min(vowel_sim(...))` with the
    # predicate's +/-inf, so min -> max on that line (M2) cannot move this
    # check at DECL. The nucleus half is asked again below at a DECLARED
    # scalar nucleus. Build the witness explicitly.
    multi = [(a, b, aa, bb) for a, b, aa, bb in PAIRS
             if min(len(aa), len(bb)) >= 2]
    check("the sample contains multisyllabic anchors, so a max-instead-of-min "
          "reduction has somewhere to show",
          len(multi) >= 50, f"{len(multi)} pairs with >=2 aligned syllables")
    maxlike = sum(1 for _, _, aa, bb in multi
                  if channel_agreement(aa, bb, DECL) != band_reference(
                      aa, bb, DECL))
    check("no pair reads as a maximum over syllables", maxlike == 0,
          "a mean or a max lets a strong first syllable BUY a weak second, "
          "which is the compensation defect the band exists to close. At the "
          "shipped (licensed) nucleus this sees the consonant half (M3) and "
          "NOT the nucleus half (M2); that one is the next check.")

    # THE NUCLEUS HALF, AT A DECLARED SCALAR NUCLEUS (M2, 2026-09-26). With
    # the check above blind to it, M2 survived test_band, test_mut_band and
    # test_coda, escalated to the full unmutated baseline, and ran
    # `qualification-mutation-2` past its 7,200 s budget on production
    # qualification run 36223006454 (main be562b45). The line is NOT dead:
    # "scalar" is a declared, validated value of `nucleus_agreement`;
    # `quality/fwer_family.py` runs its 2x2 through `channel_agreement` at
    # GRID_NUCLEUS = "scalar" (and `--calibrate --nucleus=scalar` measured
    # SCALAR_NUCLEUS_GUARD there); and `score`/`best_score` reach it under
    # any scalar declaration. So the same twin comparison is asked with the
    # shape declared, where the reduction is the verdict.
    scalar = Declaration(nucleus_agreement="scalar")
    smax = [(a, b) for a, b, aa, bb in multi
            if channel_agreement(aa, bb, scalar)
            != band_reference(aa, bb, scalar)]
    check("...and at a DECLARED scalar nucleus no pair reads as a maximum "
          "over syllables either", not smax,
          f"first disagreements: {smax[:4]}" if smax else
          f"{len(multi)} multisyllabic pairs, channel_agreement == the "
          f"independent twin under nucleus_agreement='scalar'")
    # NON-VACUITY, counted without the code under test: the pairs whose
    # tail-aligned nucleus similarities STRADDLE the cut, i.e. where a
    # minimum refuses and a maximum admits. Doctrine 58, the setting beside
    # the count: measured 262 of 549 multisyllabic pairs (of N_PAIRS 1200 at
    # SEED 20260811), theta_nucleus 0.60, tail alignment, 2026-09-26. The
    # floor is the section-1 guard's 200, not the observation.
    straddle = 0
    for _, _, aa, bb in multi:
        n = min(len(aa), len(bb))
        ta, tb = aa[len(aa) - n:], bb[len(bb) - n:]
        sims = [vowel_sim(ta[i]["nucleus"], tb[i]["nucleus"])
                for i in range(n)]
        if min(sims) < scalar.theta_nucleus <= max(sims):
            straddle += 1
    check("the scalar-nucleus sample is NOT degenerate: hundreds of pairs "
          "separate a minimum from a maximum", straddle >= 200,
          f"{straddle} of {len(multi)} multisyllabic pairs straddle "
          f"theta_nucleus {scalar.theta_nucleus}. If this reaches 0 the check "
          f"above is vacuous.")
    # ...and in words: a strong stressed syllable cannot buy a weak one.
    ya, be = anchor_of("yellow"), anchor_of("belly")
    got = channel_agreement(ya, be, scalar)
    check("yellow/belly at a scalar nucleus: the identical stressed EH does "
          "NOT buy the unstressed OW~IY", got == (False, True),
          f"got {got}, anchors of {len(ya)} and {len(be)} syllables. "
          f"vowel_sim(EH, EH) = {vowel_sim('EH', 'EH'):.3f}, "
          f"vowel_sim(OW, IY) = {vowel_sim('OW', 'IY'):.3f} against "
          f"theta_nucleus {scalar.theta_nucleus}; every consonant agrees. A "
          f"maximum reads (True, True): both channels agree, i.e. RHYME.")

    # doctrine 25's tripwire, at corpus scale rather than on one pair. The
    # filter is "EVERY aligned syllable has both codas absent", because the
    # predicate is a minimum: one syllable with a real coda disagreement would
    # decide the pair and the check would be testing something else.
    def all_open(aa, bb):
        n = min(len(aa), len(bb))
        ta, tb = aa[len(aa) - n:], bb[len(bb) - n:]
        # ...and every interior onset identical, since those are part of
        # the consonant channel too: what is left to decide is the codas.
        return (all(not ta[i]["coda"] and not tb[i]["coda"] for i in range(n))
                and all(list(ta[i].get("onset") or [])
                        == list(tb[i].get("onset") or []) for i in range(1, n)))

    openpairs = [(a, b, aa, bb) for a, b, aa, bb in PAIRS if all_open(aa, bb)]
    check("open-syllable pairs exist in the sample", len(openpairs) >= 20,
          f"{len(openpairs)} pairs whose final codas are BOTH absent")
    agreed = sum(1 for _, _, aa, bb in openpairs
                 if channel_agreement(aa, bb, DECL)[1])
    check("every both-absent coda AGREES", agreed == len(openpairs),
          f"{agreed}/{len(openpairs)}. Two ABSENT codas carry 0.000 bits of "
          f"EVIDENCE and the fitted matrix was right to score them so — but "
          f"the band asks whether they AGREE, and see/free is a perfect "
          f"rhyme. Reading them as disagreement deletes every open-syllable "
          f"rhyme in English while sun/much still looks fixed.")

    # WHERE THE TRIPWIRE ACTUALLY LIVES. Mutation M4 deletes the
    # `1.0 if (not ca and not cb)` clause from `channel_agreement` and NOTHING
    # in this repo can tell the difference -- because `cluster_sim` opens with
    # its own `if not a and not b: return 1.0`, so the band's clause RESTATES
    # a guarantee the comparator already gives. Measured: 0 differences in
    # `channel_agreement` and 0 in the resulting relation over 4,000 random
    # pairs, 1,206 of which have a both-absent aligned coda.
    #
    # CLAUDE.md doctrine 25 says the both-empty case was "registered as the
    # tripwire and checked first", which reads as though the BAND implements
    # it. The line that implements it is one layer down. That line is pinned
    # below, and mutating it (M11) IS caught -- so the property has exactly
    # one detector and it is in the right place.
    check("the clause the band duplicates is the one that carries the rule",
          cluster_sim([], []) == 1.0,
          "if this ever stops being 1.0, `channel_agreement`'s own "
          "both-absent clause becomes load-bearing rather than documentary, "
          "and the ALLOWLIST entry for M4 in test_mutation.py stops being "
          "true. The two are linked on purpose.")


# ---------------------------------------------------------------------------
# 3. RATES — doctrine 22 and doctrine 94, both directions
# ---------------------------------------------------------------------------

def _rates(decl, admits_fn=admits):
    typed = adm = 0
    for a, b, aa, bb in PAIRS:
        s = score(aa, bb, decl, a, b)
        if "RHYME" in (identity_relations(aa, bb) or ()):
            continue                    # identity agrees; not a false positive
        if is_rhyme(s["relations"]):
            typed += 1
        # ADMITTED AS RHYME: a RHYME-family relation at the cut. M6 (the
        # relation clause dropped) admits every relation the pair holds.
        if admits_fn(s, decl.theta_rhyme, RHYME_RELATIONS):
            adm += 1
    return typed / len(PAIRS), adm / len(PAIRS)


def test_false_positive_rate_has_a_ceiling():
    print("\n3. THE BAND'S FALSE-POSITIVE RATE, against a reference line that "
          "needs no judgement (mutations M5-M10)")
    typed, adm = _rates(DECL)
    check(f"typed-as-rhyme rate on random pairs stays under "
          f"{TYPED_FPR_CEILING:.1%}",
          typed <= TYPED_FPR_CEILING,
          f"{typed:.2%} of {len(PAIRS)} random CMUdict pairs are TYPED as "
          f"rhyme where strict tail-aligned identity says otherwise. "
          f"theta_coda reverted to a 0.60 scalar reads 0.50% here; the band "
          f"switched off reads 38.25% (re-measured 2026-09-22 on relation "
          f"SETS, licensed nucleus). Identity is a REFERENCE, not truth — a rule "
          f"tuned to agree with it would delete slant rhyme.")
    check(f"ADMITTED rate (scalar AND relation) stays under "
          f"{ADMITTED_FPR_CEILING:.1%}",
          adm <= ADMITTED_FPR_CEILING,
          f"{adm:.2%}. theta_coda at a 0.60 scalar reads 0.50% here, the band "
          f"off 5.58%, and `admits` without its relation clause reads 1.50% "
          f"— the sun/much leak in its original form. theta_rhyme at 0.50 "
          f"reads 0.00%: RHYME membership needs both channels to agree, so "
          f"the scalar floor no longer moves this rate (2026-09-22).")

    # The ceiling is meetable by refusing everything, so pin the other side.
    missed = [(a, b) for a, b in CANONICAL_RHYMES
              if not is_rhyme(
                  score(anchor_of(a), anchor_of(b), DECL, a, b)["relations"])]
    check("the TRUE-POSITIVE floor holds: 20 canonical rhymes all still type "
          "as rhyme", not missed,
          f"missed {missed}" if missed else
          "a false-positive ceiling with no true-positive floor is met "
          "perfectly by a rule that admits nothing")


# ---------------------------------------------------------------------------
# 4. DECLARED COORDINATES — doctrine 1, with the price attached
# ---------------------------------------------------------------------------

def test_declaration_defaults_are_pinned():
    print("\n4. every threshold is a DECLARED coordinate and moves only on "
          "purpose (mutations M7-M10, M13)")
    d = Declaration()
    for field, want, why in [
        ("theta_rhyme", 0.75,
         "the match band's lower edge; 0.50 reads 0.00% admitted-FPR here, "
         "unmoved (2026-09-22)"),
        ("theta_coda", 0.80,
         "CALIBRATED, was 0.60. Held out: FPR 11.93% -> 4.67% for 0.6pp of "
         "true-positive cost, same direction in both halves (doctrine 5). "
         "The priced cost is that a voicing-only coda contrast (same "
         "vowel, codas one stop each, differing only in voicing) is "
         "ASSONANCE."),
        ("theta_nucleus", 0.60,
         "NOT calibrated and known to be a coin flip: five/of passes at "
         "0.603. BACKLOG 1.3 is open on it. Undecided is not unpinned."),
        ("trailing_syllable_penalty", 0.15, "the semirhyme discount"),
        ("conjunctive_band", True, "doctrine 3: the band is TYPED"),
        ("final_promotion", True, "verse promotes unstressed finals"),
        ("fitted", False,
         "doctrine 5 / known gap 2: the fitted matrix is built and not "
         "shipped, on a held-out gain of +0.003"),
        # Three coordinates shipped 2026-08-11. A default that nothing pins is
        # a place for a drift with no test attached, which is what this whole
        # section exists to stop.
        ("scalar_alignment", "head",
         "DECLARED 2026-08-11, not changed. Held out the tail reading moves "
         "the scalar total on 59% of random pairs, the RELATION on 0, and the "
         "sonnet oracle on nothing at all (81/1014 either way, in both "
         "halves, as measured then; the oracle has since moved to 82/1014 for "
         "an unrelated reason -- cell BA's coda-identity fix -- and the "
         "EITHER-WAY invariant, which is the claim here, is untouched by "
         "that). quality/test_align.py; mutation M31."),
        ("nucleus_agreement", "licensed",
         "the SHAPE of the nucleus question, declared 2026-08-11 as "
         "'scalar' and moved to 'licensed' 2026-09-22 (identity + the "
         "unstressed AH~IH licence; near rhymes are judged by the registry "
         "schemas). quality/test_nucleus.py; mutation M32."),
        ("nucleus_licence_unstressed_only", True,
         "what keeps the AH0~IH0 licence an INGESTION fact rather than a "
         "claim about vowels. Mutation M33."),
        ("nucleus_licence_before_r", (("IH", "IY"),),
         "CMUdict's two spellings of the General American NEAR vowel before "
         "a coda R (here HH IY1 R, fear F IH1 R), added 2026-10-11 on the "
         "owner's ruling (PR #527). quality/test_nucleus.py section 6."),
    ]:
        got = getattr(d, field)
        check(f"Declaration.{field} == {want!r}", got == want,
              f"got {got!r}. {why}")

    # Behavioural, not just a value: the priced consequences of theta_coda.
    # Drawn (PRICED): two words on one vowel whose different closings score
    # between 0.60 and 0.80 on `cluster_sim`.
    r, t = rel(*D.priced)
    _cs = cluster_sim(list(_mono(D.priced[0])[2]), list(_mono(D.priced[1])[2]))
    check("a pair whose closings score between the old cut and the shipped "
          "one is NOT typed as rhyme at the shipped theta_coda",
          not is_rhyme(r),
          f"{D.priced}: {r} at {t:.3f}. Their closings score {_cs:.3f}, so "
          f"the pair passes at theta_coda 0.60; a pair of that kind priced "
          f"the change.")
    # UPDATED 2026-08-11: `coda_agreement` defaults to `identity` (cell BA),
    # which does not consult `theta_coda` at all -- it is an exact-tuple
    # predicate, not a magnitude cut. Lowering theta_coda alone now changes
    # NOTHING, which would make this check pass for the wrong reason (a
    # threshold that cannot move the verdict is not "reachable"). Declaring
    # `coda_agreement="scalar"` explicitly is what makes theta_coda the
    # active coordinate again, and IS what the pre-2026-08-11 default was.
    # ...and the nucleus declared SCALAR too since 2026-09-22: the shipped
    # licensed nucleus refuses this pair's vowels whatever the coda cut says,
    # so the coda threshold is only demonstrable under the scalar nucleus.
    r60, _ = rel(*D.priced,
                 decl=Declaration(theta_coda=0.60, coda_agreement="scalar",
                                  nucleus_agreement="scalar"))
    check("...and it IS admitted again at 0.60 under the scalar coordinate, "
          "so the threshold is reachable and the defect is demonstrable "
          "(doctrine 84)",
          is_rhyme(r60), f"at theta_coda 0.60 it is {sorted(r60)}")

    # The semirhyme discount, stated as a difference rather than as a number
    # buried in a total, so it cannot be silently zeroed.
    # Drawn (SEMI): a two-syllable word and a one-syllable word that sounds
    # as its last syllable does.
    aa, bb = anchor_of(D.semi[0]), anchor_of(D.semi[1])
    on = score(aa, bb, Declaration(), *D.semi)
    off = score(aa, bb, Declaration(trailing_syllable_penalty=0.0),
                *D.semi)
    extra = abs(len(aa) - len(bb))
    # The two totals are each rounded to three places, so their difference
    # is the penalty to within 0.001. (Main's typed pair happened to round
    # exactly and was held to 1e-6; a drawn pair cannot be.)
    check("the extra unmatched syllable costs 0.15 per syllable, to the "
          "three places the totals are rounded to",
          extra >= 1
          and abs((off["total"] - on["total"]) - 0.15 * extra) <= 0.001 + 1e-9,
          f"{off['total']} without the penalty, {on['total']} with it, "
          f"{extra} extra syllable(s)")
    check("and it is flagged, not merely subtracted",
          "semirhyme" in on["flags"], str(on["flags"]))


# ---------------------------------------------------------------------------
# 5. THE ANCHOR RULE — a declared coordinate that lives in code
# ---------------------------------------------------------------------------

def test_anchor_rule():
    print("\n5. the anchor is the LAST stressed syllable to the end "
          "(mutations M14, M15, M16)")
    # Drawn (LATE): a word whose last vowel is a secondary stress after its
    # primary. The expected vowel is read from its dictionary entry.
    a = anchor_of(D.late)
    last = _bare(_entry(D.late)[_vs(_entry(D.late))[-1]])
    check("a word with a late secondary stress anchors on that final "
          "SECONDARY stress, one syllable",
          len(a) == 1 and a[0]["nucleus"] == last,
          f"{D.late}: got {[s['nucleus'] for s in a]}, entry ends on {last}. "
          f"The declaration says 'last "
          f"primary stress to end of unit' and the docstring says rap anchors "
          f"on late secondaries. An off-by-one in the reverse scan, or a scan "
          f"that only accepts primary stress, both anchor this on its "
          f"primary and silently redefine the declared coordinate.")
    # Drawn (ANCHORS): four words; the count each must anchor is the number
    # of vowels from its last stressed vowel on, by its dictionary entry.
    for what, w in zip(("a word stressed on its last syllable",
                        "a two-syllable word stressed on its first",
                        "a one-syllable word",
                        "a long word stressed on its last syllable but one"),
                       D.anchors):
        marks = _stress(w)
        n = len(marks) - max(marks.rfind("1"), marks.rfind("2"))
        got = len(anchor_of(w))
        check(f"{what} anchors from its last stressed vowel on",
              got == n, f"{w}: got {got}, the entry says {n}")

    # The mosaic reach: line_anchors offers the SECOND-to-last stress too, and
    # it is the generator of exactly the unequal-length spans M1 mis-aligned.
    ancs, _, _ = line_anchors(LEX, D.anchors[3], promote=DECL.final_promotion)
    lens = sorted(len(x) for x in ancs)
    check("line_anchors offers a span reaching back past the last stress",
          max(lens) >= 3, f"span lengths {lens}. Dropping the second-to-last "
          f"stress removes the multisyllabic and mosaic reach that "
          f"line_anchors exists to produce — and removes the material that "
          f"makes alignment matter at all.")


# ---------------------------------------------------------------------------
# 6. COMPARATOR AND PROJECTION
# ---------------------------------------------------------------------------

def test_comparator_and_projection():
    print("\n6. comparator and projection (mutations M11, M12, M25)")
    check("cluster_sim on two EMPTY clusters is 1.0",
          cluster_sim([], []) == 1.0,
          "the fitted matrix scored empty/empty at 0.000 BITS, correctly — "
          "that is evidence. This is similarity, and two absent codas are "
          "identical. Conflating the two deletes open-syllable rhyme "
          "(doctrine 25, one layer below the band).")
    check("cluster_sim empty against non-empty is 0.0",
          cluster_sim([], ["T"]) == 0.0)

    t = score(anchor_of(D.pair[0]), anchor_of(D.pair[1]), DECL,
              *D.pair)["total"]
    check("two words differing ONLY in their first onset score exactly 1.0",
          t == 1.0,
          f"got {t}. The first onset is the rhyme-defining EXCLUSION: it is "
          f"shown and not scored. Scoring it penalises a pair for differing "
          f"exactly where rhyme requires it to.")

    # Drawn (ONE CONSONANT): a two-syllable word with one consonant between
    # its vowels; that consonant is read from its dictionary entry.
    sy = syllabify(LEX.transcribe_word(D.single)[0])
    between = _entry(D.single)[_vs(_entry(D.single))[0] + 1]
    check("syllabify maximises the legal ONSET: one consonant between two "
          "vowels begins the second syllable",
          len(sy) == 2 and sy[0]["coda"] == [] and sy[1]["onset"] == [between],
          f"got {[(s['onset'], s['nucleus'], s['coda']) for s in sy]}. "
          f"Interior onset and interior coda are separate channels with "
          f"separate weights, so a cut in the wrong place moves material "
          f"between channels while the phoneme string stays identical.")


# ---------------------------------------------------------------------------
# 7. THE SCALAR'S ALIGNMENT IS NOT THE BAND'S — an OPEN finding, pinned
# ---------------------------------------------------------------------------

def test_scalar_and_band_alignments_currently_differ():
    print("\n7. [DECLARED 2026-08-11, deliberately NOT unified] score() aligns "
          "from the HEAD while channel_agreement aligns from the TAIL")
    aa, _, _ = line_anchors(LEX, D.expose[0], promote=False)
    bb, _, _ = line_anchors(LEX, D.expose[1], promote=False)
    A = max(aa, key=len)
    B = min(bb, key=len)
    s = score(A, B, DECL, *D.expose)
    head_nuc = vowel_sim(A[0]["nucleus"], B[0]["nucleus"])
    tail_nuc = vowel_sim(A[-1]["nucleus"], B[-1]["nucleus"])
    check("the two halves of one comparison read the same anchor differently",
          len(A) != len(B) and abs(head_nuc - tail_nuc) > 1e-9
          and abs(s["syllables"][0]["nucleus"] - round(head_nuc, 3)) < 1e-9,
          f"anchors of length {len(A)} and {len(B)}. score() reports its "
          f"first compared syllable at nucleus {s['syllables'][0]['nucleus']} "
          f"= vowel_sim({A[0]['nucleus']}, {B[0]['nucleus']}) — the HEADS. "
          f"channel_agreement reads the TAILS, "
          f"vowel_sim({A[-1]['nucleus']}, {B[-1]['nucleus']}) = "
          f"{tail_nuc:.3f}. "
          f"`score` reads `anc_a[i]` against `anc_b[i]` — flush LEFT — 50 "
          f"lines below the function that was fixed to align flush RIGHT. "
          f"Doctrine 95 says to grep the other layers for the same shape "
          f"before closing a defect; this is the shape. "
          f"THIS CHECK ASSERTS THE PRESENT BEHAVIOUR so that changing it is a "
          f"decision with a test attached, not a drift. It is no longer the "
          f"only thing asserting it: `Declaration.scalar_alignment` is the "
          f"declared coordinate as of 2026-08-11, both readings are "
          f"reachable, and `quality/test_align.py` carries the held-out price "
          f"that left the default at `head`.")


if __name__ == "__main__":
    for fn in (test_band_is_tail_aligned,
               test_reduction_and_absence,
               test_false_positive_rate_has_a_ceiling,
               test_declaration_defaults_are_pinned,
               test_anchor_rule,
               test_comparator_and_projection,
               test_scalar_and_band_alignments_currently_differ):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all mutation-derived signal/anchor/band regressions pass")
