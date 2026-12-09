#!/usr/bin/env python3
"""The family size is a MEASUREMENT, and it was being read off the wrong set.

WHY THIS FILE EXISTS

`b1d7f64` shipped two changes to the rhyme band -- tail alignment in
`channel_agreement`, and `theta_coda` 0.60 -> 0.80 -- both held out on the
band's own false-positive rate and on the sonnet violation rate. Neither was
ever run against the time layer, and together they broke every assertion in
`quality/test_fwer.py`. The diagnosis was that the comparison family had become
a FUNCTION of the band while the correction treated it as a constant. This file
is the measurement that settles it, and the runner that re-measures the two
constants after any future change to the band, so neither is ever again a
number somebody remembers (doctrine 58).

WHAT IT MEASURES

  --grid        the 2x2: {head, tail} alignment x theta_coda {0.60, 0.80},
                each at family={scored, candidate}. Alignment is monkeypatched
                in-process and theta_coda is a Declaration field, so this needs
                no shadow tree and no disk. Run at a DECLARED scalar nucleus
                and scalar coda (`GRID_NUCLEUS`, 2026-09-24).
  --calibrate   the distribution of the null band-pass rate and of the
                attainable-p / cut ratio over 30 real sonnets, which is where
                `max_null_band_pass` comes from. `--nucleus=scalar` measures
                it at the grid's declared nucleus (`SCALAR_NUCLEUS_GUARD`).

THE FINDING, in one line: `m` was measured, but from the pairs that SURVIVED
the band rather than from the comparisons that were MADE, so tightening the
band shrank m, which loosened `1-(1-alpha)^(1/m)`, which raised the corrected
false-event rate ~3x in BOTH alignments.

WHAT THIS FILE DOES NOT ANSWER, and where that answer lives.

This runner measures the family. It does not measure whether an event is
ATTAINABLE once the family is honest, and the `min_p / loosest_cut` ratio it
prints below is an UPPER BOUND on attainability rather than an estimate of it:
`loosest_cut` is the cut at the item's SMALLEST family, a position at the edge
of the item where the best pair almost never sits. Read alone it says the
instrument is 1.7-1.8x off. Against the family a typical position actually has
the gap is 9.4x, and 0.0% of positions are small enough to fire at all.
`quality/time_attainable.py` measures that, and the six levers, and finds none
of them is a route.
"""

import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

import lyric_harness as LH                                     # noqa: E402
from lyric_harness import (Declaration, Lexicon,               # noqa: E402
                           cluster_sim, vowel_sim)
from quality.cited_build import TOKEN, swap, word              # noqa: E402
from quality.corpus_lines import cite                          # noqa: E402
from quality.time_layer import (TimeDeclaration,               # noqa: E402
                                _candidate_pairs, _pvalue, _raw_score,
                                grid_index, null_scores, rhyme_events,
                                syllable_stream)

LEX = Lexicon()

#: THE TWO FIXTURES ARE READ FROM THE COLLECTION, NOT TYPED (2026-12-07).
#: Until that date both were four made-up lines. Each is now named by rows
#: and digests (`corpus_lines.cite`), so a corpus edit that moves or changes
#: a row fails by name instead of measuring other words. THE RULES BELOW ARE
#: STATED IN LETTERS, SYLLABLES AND RHYME KEYS -- never in the comparator
#: this file measures -- and `test_fwer.py` re-derives which rows they pick.

#: A content word, as both rules count one: four letters or more.
CONTENT = 4

#: REAL -- a staged quatrain with ONE internal rhyme. The rule: the first
#: four consecutive rows of the collection, files in name order, that are
#: each a sung line of 12 to 16 syllables with every word in the pronouncing
#: dictionary, and whose first row holds exactly one pair of content words
#: sharing a rhyme key. It is real verse, so its line ends may rhyme too;
#: what the tests below ask of it is what they asked of the typed item.
REAL_FILE = "song/eng_american_albert_pike.txt"
REAL_ROWS = (
    (71, "90199077dc"),
    (72, "9cc28fbd58"),
    (73, "e876b2506d"),
    (74, "2165b70747"))
REAL = [cite(REAL_FILE, row, digest) for row, digest in REAL_ROWS]

#: SATURATED -- doctrine 28's degenerate item: every content word of two
#: lines from one near-rhyme family, and of the next two from another. No
#: staged verse is like that, so it is BUILT (`quality/cited_build.py`): four
#: frame rows, each with every content word replaced by the next family
#: word, and each family word taken by place from a cited row. The frames
#: are the first rows of the collection, files in name order, of 9 to 11
#: words, every word in the dictionary, holding exactly 4, 4, 5 and 5
#: content words in that order; the words between are the rows' own.
#: MEASURED when built (null band-pass rate, licensed / scalar tail / scalar
#: head): 0.040 / 0.148 / 0.174 against guards 0.0252 / 0.079 / 0.079 -- the
#: typed item it replaces sat at 0.035 / 0.119 / 0.159, so the margin the
#: guard is tested at is the same order, on purpose: an item far above the
#: guard would stay refused under a guard that had gone stale.
FRAME_FILE = "song/eng_american_a_b_cunningham.txt"
FRAME_ROWS = ((43, "89c992be3c"), (60, "f9d0f085be"),
              (67, "4bf13ebd9f"), (72, "9f585a6675"))
FRAME_SHAPE = (4, 4, 5, 5)
_FAMILY = (
    ("song/eng_american_edmund_clarence_stedman.txt", 711, "1eb05e95d6", 4),
    ("song/eng_american_bret_harte.txt", 71, "1faf4e227d", 1),
    ("song/eng_american_a_pender.txt", 15, "b533a8cae6", 3),
    ("song/eng_american_henry_wadsworth_longfellow.txt", 1616,
     "37998c89f9", 6),
    ("song/eng_american_a_pender.txt", 26, "07a4467026", 3),
    ("song/eng_american_a_pender.txt", 26, "07a4467026", 3),
    ("song/eng_american_bret_harte.txt", 370, "19f0dd7033", 6),
    ("song/eng_american_bret_harte.txt", 368, "382d59241b", 6),
    ("song/eng_american_edmund_clarence_stedman.txt", 1385, "5a81bc0130", 2),
    ("song/eng_american_abram_joseph_ryan.txt", 102, "fbbebffc6a", 1),
    ("song/eng_american_edmund_clarence_stedman.txt", 1191, "0abd1c301b", 1),
    ("song/eng_american_bret_harte.txt", 386, "03218eb6bb", 2),
    ("song/eng_american_francis_miles_finch.txt", 31, "e2f0f88ad9", 2),
    ("song/eng_american_bayard_taylor.txt", 685, "b6f1d6f268", 2),
    ("song/eng_american_ann_taylor.txt", 22, "8ab9262304", 2),
    ("song/eng_american_bret_harte.txt", 23, "5d2d172517", 3),
    ("song/eng_american_henry_david_thoreau.txt", 126, "ad16c17c74", 4),
    ("song/eng_american_george_pope_morris.txt", 57, "88370573bf", 6))


def _saturated():
    words = [word(*at).lower() for at in _FAMILY]
    lines = []
    for row, digest in FRAME_ROWS:
        frame = cite(FRAME_FILE, row, digest)
        places = [k for k, tok in enumerate(TOKEN.findall(frame))
                  if len(tok) >= CONTENT]
        take, words = words[:len(places)], words[len(places):]
        if len(take) != len(places):
            raise RuntimeError(
                f"fwer_family: frame row {row} has {len(places)} content "
                f"words and {len(take)} family words are left for it")
        lines.append(swap(frame, *zip(places, take)))
    if words:
        raise RuntimeError(f"fwer_family: {len(words)} family words were "
                           f"not placed in the four frames")
    return lines


SATURATED = _saturated()

TAIL_ALIGNED = LH.channel_agreement

#: THE NUCLEUS SHAPE THE HEAD-VS-TAIL CONTRAST IS RUN AT, DECLARED
#: (2026-09-24). `head_agreement` below replicates the pre-b1d7f64 comparator,
#: whose nucleus predicate is the scalar `min(vowel_sim)`, and it refuses any
#: other shape. Since the N-relation model (#375) the shipped default is
#: `nucleus_agreement="licensed"`, so the 2x2 no longer runs at the default:
#: it runs at a DECLARED `scalar` nucleus and says so, the path the refusal
#: itself names. Porting the licensed shape into `head_agreement` was the
#: other option and was not taken -- the contrast exists to isolate ALIGNMENT,
#: and a port would be a second comparator to keep in step with the first.
GRID_NUCLEUS = "scalar"

#: Doctrine 28's guard AT THAT BAND. `TimeDeclaration.max_null_band_pass` is
#: a coordinate of the band (doctrine 58) and ships calibrated at the licensed
#: nucleus (0.0252); under a scalar nucleus the null passes far more pairs and
#: that guard refuses every item, which would read as a family-size result.
#: MEASURED 2026-09-24 on this tree by the unchanged rule --
#: `python3 quality/fwer_family.py --calibrate --nucleus=scalar`: 2 x max over
#: the first 30 sonnets = 2 x 0.0395 (min 0.0126), tail alignment, theta_coda
#: 0.80, theta 0.80, window 32. It reproduces the 2026-09-22 N-relation
#: scalar figure recorded in `time_layer.py` (0.0790) exactly.
SCALAR_NUCLEUS_GUARD = 0.0790


def head_agreement(anc_a, anc_b, decl):
    """The pre-`b1d7f64` flush-LEFT comparator, reachable ONLY from here.

    It is wrong -- rhyme aligns flush right (doctrine 95) -- and it is kept so
    the 2x2 can separate the alignment's contribution from `theta_coda`'s. The
    answer is that the alignment contributes nothing to the false-event blowup
    and everything to the degenerate-item guard falling silent.

    IT REPLICATES ONE COORDINATE AND ONLY ONE. `channel_agreement` grew a
    `nucleus_agreement` shape after this was written; under any value but
    "scalar" this function would differ from the shipped comparator in TWO
    coordinates at once and the 2x2 would attribute the wrong cause. It refuses
    rather than quietly comparing two different things.
    """
    if getattr(decl, "nucleus_agreement", "scalar") != "scalar":
        raise ValueError(
            f"head_agreement replicates the pre-b1d7f64 comparator, whose "
            f"nucleus predicate is the scalar min(vowel_sim). This "
            f"declaration says nucleus_agreement="
            f"{decl.nucleus_agreement!r}, so a head-vs-tail contrast run "
            f"through it would be confounded with the nucleus shape. Port the "
            f"shape here deliberately, or run the grid at nucleus_agreement="
            f"'scalar' and say so.")
    n = min(len(anc_a), len(anc_b))
    if not n:
        return False, False
    nuc = min(vowel_sim(anc_a[i]["nucleus"], anc_b[i]["nucleus"])
              for i in range(n))
    codas = []
    for i in range(n):
        ca, cb = anc_a[i]["coda"], anc_b[i]["coda"]
        codas.append(1.0 if (not ca and not cb) else cluster_sim(ca, cb))
    return nuc >= decl.theta_nucleus, min(codas) >= decl.theta_coda


def probe(lines, decl, tdecl):
    """Everything the correction uses and everything it should have used."""
    st = syllable_stream(LEX, lines)
    gi = grid_index(st, tdecl.grid_unit)
    slots = [i for i in range(len(st))
             if gi[i] is not None and not st[i]["line_final"]]
    pairs = _candidate_pairs(st, tdecl)
    null, n_valid = null_scores(st, pairs, decl, tdecl, None)

    fam_c, fam_s, ps = {}, {}, []
    uncorrected = set()
    best = 0.0
    for k, (sa, sb) in enumerate(pairs):
        span = list(range(*sa)) + list(range(*sb))
        for pos in span:
            fam_c.setdefault(pos, []).append(k)
        v = _raw_score(st, sa, sb, decl, None)
        if v is None:
            continue
        for pos in span:
            fam_s.setdefault(pos, []).append(k)
        ps.append(_pvalue(v, null, n_valid))
        best = max(best, v)
        if v >= tdecl.theta:
            uncorrected.update(span)

    def med(d):
        xs = sorted(len(v) for v in d.values())
        return xs[len(xs) // 2] if xs else 0

    m_cand, m_scored = med(fam_c), med(fam_s)
    # r: the per-pair false-positive rate at the declared theta, over ALL valid
    # chance draws. This is doctrine 22's currency -- a threshold stated as a
    # rate -- and it is the only quantity in the uncorrected saturation that
    # the band moves.
    r = sum(1 for v in null if v >= tdecl.theta) / n_valid if n_valid else 0.0
    det = {}
    ev = rhyme_events(LEX, st, decl, tdecl, None, det)
    return dict(
        n_slots=len(slots), n_pairs=len(pairs), n_scored=len(ps),
        band_pass=len(null) / n_valid if n_valid else 0.0,
        r=r, m_cand=m_cand, m_scored=m_scored,
        sat_none=len([i for i in slots if i in uncorrected]) / max(1, len(slots)),
        sat_corr=len([i for i in slots if i in ev]) / max(1, len(slots)),
        predicted_none=1 - (1 - r) ** m_cand if m_cand else 0.0,
        min_p=min(ps) if ps else 1.0,
        loosest_cut=det.get("loosest_cut", 1.0),
        refused=("refused" in det), cannot_tell=("cannot_tell" in det))


def scrambled_sonnets(n, seed=7):
    """Word-scramble: vocabulary and phonology preserved, structure destroyed.
    The registered H0 for the false-event rate."""
    from quality.corpus import load_sonnets
    son = [l for _, l in sorted(load_sonnets().items())]
    rng = random.Random(seed)
    out = []
    for i in range(n):
        words = [w for l in son[i] for w in l.split()]
        rng.shuffle(words)
        k = len(words) // 14
        out.append([" ".join(words[j * k:(j + 1) * k]) for j in range(14)])
    return out


def quantile(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def run_grid(n_scram=6):
    tdecl_base = dict(theta=0.80, window=32)
    scram = scrambled_sonnets(n_scram)
    print(f"\nTHE 2x2, plus the family coordinate. alpha=0.05, "
          f"{n_scram} word-scrambled sonnets as H0.")
    print(f"DECLARED: nucleus_agreement={GRID_NUCLEUS!r} (head_agreement "
          f"replicates only that shape; the shipped default is "
          f"{Declaration().nucleus_agreement!r}), coda_agreement='scalar', "
          f"guard max_null_band_pass={SCALAR_NUCLEUS_GUARD}.\n")
    print(f"{'family':10} {'align':5} {'th_coda':>7} | {'H0 rate':>8} "
          f"{'H0 mute':>7} | {'sat_none':>8} {'pred':>6} | {'m':>4} "
          f"{'cut':>9} | {'deg bp':>7} {'deg ref':>7} {'REAL':>6}")
    print("-" * 106)
    rows = []
    for fam in ("scored", "candidate"):
        for align, fn in (("head", head_agreement), ("tail", TAIL_ALIGNED)):
            LH.channel_agreement = fn
            for tc in (0.60, 0.80):
                # DECLARED, not defaulted (2026-09-24): the nucleus shape
                # `head_agreement` replicates, and the scalar coda under
                # which `theta_coda` moves the band at all (the default coda
                # shape is `identity`, which never reads it).
                decl = Declaration(theta_coda=tc, coda_agreement="scalar",
                                   nucleus_agreement=GRID_NUCLEUS)
                t = TimeDeclaration(family=fam,
                                    max_null_band_pass=SCALAR_NUCLEUS_GUARD,
                                    **tdecl_base)
                tno = TimeDeclaration(family=fam, max_null_band_pass=1.01,
                                      **tdecl_base)
                h0s = [probe(s, decl, t) for s in scram]
                h0 = sum(x["sat_corr"] for x in h0s) / len(h0s)
                # An H0 rate of 0 has two causes and they are not the same
                # result: alpha was met, or nothing could ever have fired.
                mute = sum(1 for x in h0s if x["cannot_tell"] or x["refused"])
                p = probe(REAL, decl, t)
                d = probe(SATURATED, decl, tno)
                dg = probe(SATURATED, decl, t)
                m = p["m_scored"] if fam == "scored" else p["m_cand"]
                cut = 1 - 0.95 ** (1.0 / m) if m else 1.0
                real = ("MUTE" if p["cannot_tell"] else f"{p['sat_corr']:.0%}")
                print(f"{fam:10} {align:5} {tc:7.2f} | {h0:8.1%} "
                      f"{mute:3d}/{len(h0s):<3d} | "
                      f"{p['sat_none']:8.1%} {p['predicted_none']:6.1%} | "
                      f"{m:4d} {cut:9.2e} | {d['band_pass']:7.3f} "
                      f"{str(dg['refused']):>7} {real:>6}")
                rows.append((fam, align, tc, h0, mute))
    LH.channel_agreement = TAIL_ALIGNED
    print("\nREAD IT DOWN THE `H0 rate` COLUMN.")
    print("  family=scored:    the rate ~3x's when theta_coda tightens, in "
          "BOTH alignments,")
    print("                    because m is counted over band SURVIVORS. "
          "A better band")
    print("                    shrinks the family, which LOOSENS "
          "1-(1-alpha)^(1/m).")
    print("  family=candidate: the rate is invariant to both coordinates, "
          "because m is")
    print("                    counted over the comparisons MADE. That is "
          "the fix -- and")
    print("                    `H0 mute` says what it costs: every item goes "
          "MUTE, so the")
    print("                    0.0% is a REFUSAL and not an alpha. At the "
          "honest family")
    print("                    size this event set has no power on any item "
          "in this repo,")
    print("                    which is doctrine 30 read in the other "
          "direction.")
    print("  `sat_none` vs `pred`: the uncorrected saturation against "
          "1-(1-r)^m, the")
    print("                    per-position error a per-pair threshold "
          "implies. Same")
    print("                    mechanism, same arithmetic, read forwards.")
    return rows


def run_calibrate(n=30, nucleus=None):
    """Where `max_null_band_pass` comes from -- a distribution, not a guess.

    `nucleus` declares `nucleus_agreement` (default: the shipped shape); it is
    how `SCALAR_NUCLEUS_GUARD` is re-measured."""
    decl = Declaration() if nucleus is None else Declaration(
        nucleus_agreement=nucleus)
    t = TimeDeclaration(theta=0.80, window=32, max_null_band_pass=1.01)
    from quality.corpus import load_sonnets
    son = [l for _, l in sorted(load_sonnets().items())]
    print(f"\nCALIBRATION. nucleus_agreement={decl.nucleus_agreement!r}, "
          f"alignment=tail, theta_coda={decl.theta_coda}, "
          f"theta={t.theta}, window={t.window}, null_samples={t.null_samples}")
    print(f"n = {n} Shakespeare sonnets.\n")
    bp, ratio = [], []
    for i in range(n):
        p = probe(son[i], decl, t)
        bp.append(p["band_pass"])
        ratio.append(p["min_p"] / p["loosest_cut"] if p["loosest_cut"] else 0)
    print(f"  null band-pass rate   min {min(bp):.3f}  p50 "
          f"{quantile(bp, .50):.3f}  p95 {quantile(bp, .95):.3f}  "
          f"max {max(bp):.3f}")
    print(f"  -> max_null_band_pass = 2 x max = {2 * max(bp):.3f}   "
          f"(TimeDeclaration ships "
          f"{TimeDeclaration().max_null_band_pass})")
    print(f"  min attainable p / loosest cut   min {min(ratio):.1f}x  "
          f"p50 {quantile(ratio, .50):.1f}x  max {max(ratio):.1f}x")
    print(f"     every value above 1.0 is an item in which NO event was "
          f"attainable at all,")
    print(f"     and this ratio is an UPPER BOUND on attainability, not an "
          f"estimate of it:")
    print(f"     `loosest_cut` is the cut at the SMALLEST family in the item. "
          f"Against the")
    print(f"     family a typical position has, the gap is 9.4x and 0.0% of "
          f"positions can")
    print(f"     fire. See `python3 quality/time_attainable.py --corpus`.")
    for label, lines in (("REAL (a staged quatrain)", REAL),
                         ("SATURATED (two families)", SATURATED)):
        p = probe(lines, decl, t)
        print(f"  {label:26} band-pass {p['band_pass']:.3f}   "
              f"min_p/cut {p['min_p'] / p['loosest_cut']:.1f}x")
    print("\n  The old 0.25 was this same quantity measured flush-LEFT at "
          "theta_coda 0.60,")
    print("  where real verse read ~0.10 and the degenerate fixture 0.43. "
          "Both halves of")
    print("  that sentence moved when the band moved, and nothing said so.")
    return bp, ratio


def run_arms(n_real=20, n_scram=20):
    """The comparison MISSING L-2 says has never separated: real sonnets
    against their own word-scramble, on event rate. Run at BOTH family sizes,
    because the answer differs and the difference is the whole finding."""
    decl = Declaration()
    from quality.corpus import load_sonnets
    son = [l for _, l in sorted(load_sonnets().items())]
    print(f"\nARMS. real sonnets vs their own word-scramble, n={n_real}/"
          f"{n_scram}, alpha=0.05\n")
    print(f"{'family':10} {'arm':10} | {'mute':>7} {'mean sat':>9} "
          f"{'items>0':>8} {'p50 min_p/cut':>14}")
    print("-" * 66)
    scram = scrambled_sonnets(n_scram)
    out = {}
    for fam in ("scored", "candidate"):
        t = TimeDeclaration(theta=0.80, window=32, family=fam)
        for arm, items in (("real", son[:n_real]), ("scramble", scram)):
            ps = [probe(it, decl, t) for it in items]
            mute = sum(1 for x in ps if x["cannot_tell"] or x["refused"])
            sat = sum(x["sat_corr"] for x in ps) / len(ps)
            pos = sum(1 for x in ps if x["sat_corr"] > 0)
            rat = quantile([x["min_p"] / x["loosest_cut"] for x in ps], .50)
            out[(fam, arm)] = sat
            print(f"{fam:10} {arm:10} | {mute:3d}/{len(ps):<3d} {sat:9.1%} "
                  f"{pos:8d} {rat:13.1f}x")
    print(f"\n  family=scored    real {out[('scored','real')]:.1%} vs "
          f"scramble {out[('scored','scramble')]:.1%}")
    print(f"  family=candidate real {out[('candidate','real')]:.1%} vs "
          f"scramble {out[('candidate','scramble')]:.1%}")
    print("  L-2 recorded 10.9% vs 9.6% and could not tell them apart. The "
          "mechanism is")
    print("  now visible: an item's smallest attainable p is set by how many "
          "CHANCE")
    print("  re-pairings of its OWN spans are perfect rhymes, and a word "
          "scramble")
    print("  preserves the span multiset exactly -- so it preserves that "
          "number too.")
    return out


if __name__ == "__main__":
    args = set(sys.argv[1:])
    nuc = next((a.split("=", 1)[1] for a in sys.argv[1:]
                if a.startswith("--nucleus=")), None)
    args = {a for a in args if not a.startswith("--nucleus=")}
    if not args or "--grid" in args:
        run_grid()
    if not args or "--calibrate" in args:
        run_calibrate(nucleus=nuc)
    if not args or "--arms" in args:
        run_arms()
