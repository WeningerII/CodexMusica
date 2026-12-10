#!/usr/bin/env python3
"""The CODA channel's shape: why no `theta_coda` could ever have fixed it.

    python3 quality/test_coda.py

WHAT THIS PINS
--------------
A pair with an identical stressed vowel and a lateral coda against a rhotic
one scored 0.996 RHYME with coda 0.988 in the declared General American
dialect. Two cells found it on the same day from different directions: one
from the revision loop, one from a song written to a mandate. The
revision-loop cell's conclusion was that NO VALUE of `theta_coda` reaches it.
That is correct, and this file makes it mechanical rather than remembered
(doctrine 48).

Every word a check reads is DRAWN by seed from the song collection
(`quality/corpus_lines.py`, `LYRIC_DRAW_SEED`). The expected answer comes from
the dictionary (`final_coda`, `end_key`, `syllables`), never from the
comparator under test.

THE REASON IS THE CONSTRUCTION, NOT THE CUT
-------------------------------------------
    cons_sim = 1 - [0.30*(voicing differs) + 0.25*|place difference|
                    + 0.45*MANNER_DIST]

Manner IDENTITY is worth 0.45 of a 1.0 budget while the entire place axis can
only take away 0.25. So every same-manner same-voicing pair scores >= 0.75 no
matter how far apart its places are, and `R`~`L` — same manner (liquid), same
voicing, 0.05 apart on the place axis — comes out at 0.9875, the ARGMAX of the
whole consonant matrix (276 pairs then, 378 since M-322). A cut that refuses it
refuses every non-identical consonant pair in English, so the leak was never
reachable from the threshold.

IT WAS NEVER ONE DEFECT. At `theta_coda` 0.80 the scalar admits 36 of 276
unordered pairs (50 of 378 since M-322) as agreeing codas: `S`~`TH`, `P`~`T`,
`M`~`N`, `B`~`D`, `K`~`T`. The generosity is not specific to liquids and not
specific to sonorants — it is general to the construction, and the manner class
is the axis that buys it.

AND THE ADMITTED SET IS NOT THE ATTESTED SET
--------------------------------------------
Over the 1003 readable mandated sonnet pairs, 4 distinct non-identical coda
pairs clear 0.80 while the ones the corpus actually attests — S~Z x8, D~RD x4,
RT~T x3, RTH~TH x3 — are all REFUSED by it. Spearman(cluster_sim, lift) is
+0.156 and +0.122 across the two halves: the same "carries no ordering
information" verdict `vowel_sim` got at +0.02/-0.03, and read the same way
(doctrine 57) — what reproduces is that it is small, not the digit.

WHAT SHIPPED
------------
`Declaration.coda_agreement`, the coda's version of the coordinate the nucleus
channel already had, defaulting to `identity`. Priced held-out first
(`quality/redteam_band.py` section 9):

    shape                FIT FPR   FIT refused   HELD FPR   HELD refused
    scalar 0.80            3.55%        12.28%      3.65%          9.44%
    scalar 0.90            2.55%        12.28%      2.60%          9.44%
    scalar 0.95            2.25%        12.48%      2.30%          9.44%
    identity (SHIPPED)     2.05%        12.48%      2.15%          9.44%

Note the row that decides it is `scalar 0.95`: it pays the FULL true-positive
cost and still admits the identical-vowel L/R pairs. There is no cut that buys
the fix.

`licensed` and `coda_licence` are reachable and the licence is EMPTY, which is
a measured result rather than an oversight — see `Declaration.coda_licence`.
Doctrine 24 governs the consequence: an identical-vowel L/R pair is ASSONANCE,
a named member of the taxonomy, not a rejected non-relation.

STUCK ITEMS (Don Norman, #1085 conversion, 2026-12-10)
-------------------------------------------------------
Three checks still read typed words, because the expected answer they state
comes from the comparator's own verdict (the scalar cut's admission, or a
near-vowel class no dictionary gives). A drawn word would have to be judged by
the code under test, which is not a conversion. They are marked STUCK where
they stand, and nothing in them was loosened or deleted.
"""

import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as L  # noqa: E402
from lyric_harness import (Declaration, Lexicon, anchor,  # noqa: E402
                           channel_agreement, cluster_sim, cons_sim,
                           plural_s_tail, score, syllabify)
from quality import corpus_lines as CL  # noqa: E402

FAILURES = []
LEX = Lexicon()
DECL = Declaration()

# The codas a voiceless plural takes "S" for, and a voiced one "Z" for, by the
# English rule. Written here, not read from the code under test.
VOICELESS = {"T", "P", "K", "F", "TH"}
VOICED = {"D", "B", "G", "V", "DH"}


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _raw(word):
    """The first raw reading of `word` in cmudict.dict, as phones, or None.
    Read straight from the dictionary, never through the loader or the
    comparator under test."""
    return CL.cmudict().get(word)


def _base(phone):
    return phone.rstrip("012")


def _vowels(phones):
    return [p for p in phones if p[-1].isdigit()]


def _final(phones):
    """The consonant bases after the word's last vowel (`()` for an open
    end), or None for a word with no vowel."""
    vs = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    if not vs:
        return None
    return tuple(_base(p) for p in phones[vs[-1] + 1:])


def _r_free(phones):
    """No R in the word, and no vowel the engine would R-colour (ER, AXR)."""
    return (all(_base(p) != "R" for p in phones)
            and all(_base(v) not in ("ER", "AXR") for v in _vowels(phones)))


def _mono(phones):
    return len(_vowels(phones)) == 1


def _stress(phones):
    return [v[-1] for v in _vowels(phones)]


def _between(phones):
    """How many non-vowel phones lie between the first two vowels: 1 means
    one intervocalic consonant, which the syllabifier gives to the second
    syllable's onset, so the first syllable is open."""
    vs = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    return vs[1] - vs[0] - 1 if len(vs) >= 2 else None


def _stressed_vowel(phones):
    """The stressed vowel's base; the only vowel of a one-syllable word."""
    vs = _vowels(phones)
    if not vs:
        return None
    stressed = [v for v in vs if v[-1] == "1"]
    return _base((stressed or vs)[-1])


def drawn_pairs(k, tag, premise, keep, pred, key=_stressed_vowel, n=400):
    """The first `k` drawn word pairs (by seed) that meet the premise.

    `keep(phones)` is the PREMISE on each word, read from raw cmudict;
    `pred(a, b)` is the premise on the pair; `key(phones)` is the caller's
    own key for the pair (the stressed vowel unless a check says otherwise).
    `premise` is the sentence the premise states, printed by the check that
    re-tests every drawn pair against it from raw cmudict. A draw that falls
    short raises `PREMISE` by name: no silent skip, no hand-picked fallback.
    """
    def line_key(line):
        ws = CL.words_of(line)
        if not ws:
            return None
        ph = _raw(ws[-1])
        if ph is None or not keep(ph):
            return None
        return key(ph)

    found = []
    for la, lb in CL.draw_keyed_pairs(n, tag, line_key):
        a, b = CL.words_of(la)[-1], CL.words_of(lb)[-1]
        if a != b and pred(a, b):
            found.append((a, b))
    if len(found) < k:
        raise AssertionError(
            f"PREMISE: {tag}: {len(found)} of {n} drawn pairs meet the premise "
            f"({premise}); {k} needed")
    picked = found[:k]
    check(f"PREMISE {tag}: each of the {k} drawn pairs meets: {premise}",
          all(keep(_raw(a)) and keep(_raw(b)) and pred(a, b)
              for a, b in picked),
          ", ".join(f"{a}/{b}" for a, b in picked))
    return picked


def coda(word):
    return CL.final_coda(word)


def anchor_of(word):
    phones, oov = LEX.transcribe_word(word)
    if oov or not phones:
        return None
    return anchor(syllabify(phones))


def rel(a, b, decl=None):
    d = decl or DECL
    # EVERY coarse relation the pair stands in: a set, never one label.
    return score(anchor_of(a), anchor_of(b), d, a, b)["relations"]


def total(a, b, decl=None):
    d = decl or DECL
    return score(anchor_of(a), anchor_of(b), d, a, b)["total"]


# ---------------------------------------------------------------------------
# 1. THE PAIRS THAT STARTED IT
# ---------------------------------------------------------------------------

def test_the_reported_rhymes_that_were_not_rhymes():
    print("\n1. the identical-vowel pairs two cells found on 2026-08-11, and "
          "what they are now")
    lateral_rhotic = {("L",), ("R",)}
    pairs = drawn_pairs(
        3, "coda/s1/lr",
        "one syllable each, one vowel, codas L and R",
        keep=lambda ph: _mono(ph) and _final(ph) in (("L",), ("R",)),
        pred=lambda a, b: {_final(_raw(a)), _final(_raw(b))}
        == {("L",), ("R",)})
    for a, b in pairs:
        r = rel(a, b)
        check(f"{a}/{b} is not RHYME", "RHYME" not in r,
              f"{total(a, b):.3f} {set(r)} — identical nucleus, coda L "
              f"against R")
    # UPDATED 2026-09-24 for the N-relation model (#375), which moved
    # `Declaration.nucleus_agreement` "scalar" -> "licensed" deliberately:
    # RHYME and ASSONANCE now mean the vowel AGREES (identity plus the
    # unstressed AH~IH licence), and a near vowel is judged by the registry
    # schemas that name it instead of being rounded up to a coarse relation.
    # An identical-nucleus pair still stands in exactly ASSONANCE. The
    # expected answer is the dictionary's: same vowel (the draw's key), codas
    # that differ (so no rhyme), hence ASSONANCE and nothing else.
    # STUCK (Don Norman, #1085): "stands in exactly ASSONANCE" does not hold
    # for the drawn identical-vowel L/R pairs. mair/hell, hill/near and
    # feel/here stand in NO coarse relation (the R colours the vowel for the
    # engine), so the drawn claim is false as worded. The two pairs this was
    # pinned on are kept as they were, typed, until the owner rules on which
    # class the claim means. Not loosened, not deleted.
    check("each identical-nucleus pair stands in ASSONANCE (and nothing "
          "else), not rejected (doctrine 24)",
          all(rel(a, b) == frozenset({"ASSONANCE"}) for a, b in
              (("wall", "floor"), ("call", "more"))),
          "ASSONANCE is a named member of the taxonomy: the graph keeps the "
          "edge and the name. A rule that deleted the category would be a "
          "worse defect than the leak.")
    # STUCK (Don Norman, #1085): the near-vowel half. A pair whose stressed
    # vowels are NEAR (IY against IH, IH against AH) is ASSONANCE under the
    # declared `scalar` shape and in no coarse relation under the shipped
    # `licensed` one. Drawing it needs a near-vowel class the dictionary does
    # not give, and whether the scalar cut admits it is the comparator's own
    # verdict. Left as it was, typed words and all, until the owner names
    # the near-vowel set. Not loosened, not deleted.
    scalar = Declaration(nucleus_agreement="scalar")
    for a, b in (("ear", "will"), ("will", "gun")):
        check(f"`{a}`/`{b}` (a NEAR vowel) is ASSONANCE under the declared "
              f"`scalar` shape and stands in no coarse relation under the "
              f"shipped `licensed` one (was ~~ASSONANCE~~ by default, #375)",
              rel(a, b, scalar) == frozenset({"ASSONANCE"})
              and rel(a, b) == frozenset(),
              f"scalar={set(rel(a, b, scalar))}, licensed={set(rel(a, b))}. "
              f"For will/gun: cons_sim(L,N) is 0.730, BELOW theta_coda 0.80, "
              f"so the band never admitted it as RHYME; what made it look "
              f"admitted is `check_scheme`'s collision list, which prints "
              f"pairs on `total >= 0.9` and never consults the relation -- a "
              f"REPORT-layer defect, not a comparator one.")


# ---------------------------------------------------------------------------
# 2. NO theta_coda REACHES IT — the claim, made mechanical
# ---------------------------------------------------------------------------

def test_no_threshold_could_have_fixed_this():
    print("\n2. no value of `theta_coda` separates R~L from identity")
    rows = sorted(((cons_sim(a, b), a, b)
                   for a, b in itertools.combinations(sorted(L.CONSONANTS), 2)),
                  reverse=True)
    # 2026-10-30: 24 symbols / 276 pairs before the sound inventory added
    # KH, CX, LH and Q (M-322); the argmax and the sweep's shape are unchanged.
    check("the consonant space is 28 symbols and 378 unordered non-identical "
          "pairs", len(L.CONSONANTS) == 28 and len(rows) == 378,
          f"{len(L.CONSONANTS)} consonants, {len(rows)} pairs")
    check("R~L is the ARGMAX of the entire matrix",
          rows[0][1:] == ("L", "R"),
          f"{rows[0][1]}~{rows[0][2]} at {rows[0][0]:.4f}; runner-up "
          f"{rows[1][1]}~{rows[1][2]} at {rows[1][0]:.4f}")
    rl = cons_sim("R", "L")
    sweep = [(t, sum(1 for s, _, _ in rows if s >= t))
             for t in (0.80, 0.90, 0.95, 0.98, 0.99)]
    admits_rl = [t for t, _ in sweep if rl >= t]
    check("every cut that admits any non-identical pair also admits R~L",
          all(rl >= t for t, k in sweep if k >= 1)
          and max(admits_rl) == 0.98,
          f"R~L = {rl:.4f}; theta_coda "
          + ", ".join(f"{t}->{k}" for t, k in sweep)
          + ". The first cut that refuses R~L is 0.99, which admits 0 of "
            "378 — i.e. identity, reached by the back door and stated as a "
            "point on a scale rather than a rate (doctrine 22).")
    # The shape check: a drawn identical-vowel pair whose codas are L and R.
    lateral_rhotic = {("L",), ("R",)}
    # STUCK (Don Norman, #1085): whether `scalar 0.95` admits a pair is the
    # comparator's own verdict, so a drawn pair cannot state its expected
    # answer. The typed pair is kept until the owner names its source.
    d95 = Declaration(coda_agreement="scalar", theta_coda=0.95)
    check("`scalar 0.95` pays the full true-positive cost and STILL admits "
          "wall/floor",
          "RHYME" in rel("wall", "floor", d95),
          "which is why this was a SHAPE change and not a calibration")


# ---------------------------------------------------------------------------
# 3. IT IS A CLASS, NOT A PAIR — and the manner axis is why
# ---------------------------------------------------------------------------

def test_the_generosity_is_general_to_the_construction():
    print("\n3. is the generosity specific to liquids, to sonorants, or "
          "general?")
    d80 = Declaration(coda_agreement="scalar")
    rows = [(cons_sim(a, b), a, b)
            for a, b in itertools.combinations(sorted(L.CONSONANTS), 2)]
    adm = [r for r in rows if r[0] >= d80.theta_coda]
    # 2026-10-30: 36 of 276 before KH, CX, LH and Q joined (M-322).
    check("50 of 378 pairs (13%) agree as a singleton coda at 0.80",
          len(adm) == 50, f"{len(adm)} pairs")
    manners = {}
    for s, a, b in adm:
        ma, mb = L.CONSONANTS[a][2], L.CONSONANTS[b][2]
        manners[tuple(sorted((ma, mb)))] = manners.get(
            tuple(sorted((ma, mb))), 0) + 1
    check("the admitted set spans SIX manner classes, not just the liquids",
          len(manners) >= 6,
          ", ".join(f"{k[0]}/{k[1]}:{v}" for k, v in sorted(manners.items())))
    same = [(s, a, b) for s, a, b in rows
            if L.CONSONANTS[a][2] == L.CONSONANTS[b][2]
            and L.CONSONANTS[a][0] == L.CONSONANTS[b][0]]
    check("EVERY same-manner same-voicing pair scores >= 0.75, whatever its "
          "place distance",
          min(s for s, _, _ in same) >= 0.75,
          f"floor {min(same)[0]:.4f} ({min(same)[1]}~{min(same)[2]}) over "
          f"{len(same)} pairs — manner identity is worth 0.45 of the budget "
          f"and the whole place axis can only take away 0.25, so the answer "
          f"is GENERAL TO THE CONSTRUCTION, not a liquid quirk")
    # STUCK (Don Norman, #1085): the four pairs below were admitted by the
    # scalar cut and are not admitted by identity. "Admitted by the scalar"
    # is the comparator's own verdict at theta_coda, so a drawn pair cannot
    # state its expected answer without the code under test. Left as they
    # were, typed words and all, until the owner names the source of the
    # expected admission. Not loosened, not deleted.
    for a, b in (("miss", "myth"), ("cap", "cat"), ("rob", "rod"),
                 ("back", "bat")):
        check(f"{a}/{b} was admitted by the scalar and is not now",
              "RHYME" in rel(a, b, d80) and "RHYME" not in rel(a, b),
              f"scalar {total(a, b, d80):.3f} {rel(a, b, d80)} -> "
              f"identity {rel(a, b)}")


# ---------------------------------------------------------------------------
# 4. THE SHAPE IS A DECLARED COORDINATE, and all three are reachable
# ---------------------------------------------------------------------------

def test_the_shape_is_declared():
    print("\n4. `coda_agreement` is a coordinate, and an undeclared value is "
          "loud")
    (a, b), = drawn_pairs(
        1, "coda/s4/any", "any two drawn words", keep=lambda ph: True,
        pred=lambda a, b: True)
    check("the default is `identity`", DECL.coda_agreement == "identity")
    check("the licence is EMPTY, and that is the measured result",
          DECL.coda_licence == (),
          "the one candidate, a word-final S~Z licence, was tried and every "
          "one of its 8 mandated observations is another layer's defect: "
          "the plural fallback, a homograph, and Early Modern English forms")
    for shape in ("scalar", "identity", "licensed"):
        d = Declaration(coda_agreement=shape)
        try:
            channel_agreement(anchor_of(a), anchor_of(b), d)
            ok = True
        except Exception:
            ok = False
        check(f"`{shape}` is reachable", ok)
    bad = Declaration(coda_agreement="nearly")
    try:
        channel_agreement(anchor_of(a), anchor_of(b), bad)
        loud = False
    except ValueError:
        loud = True
    check("an undeclared shape RAISES rather than falling through to one",
          loud, "a coordinate that silently picks a value is doctrine 1 "
                "broken inside the tuple")
    # A drawn word-final S-coda against a Z-coda, in one vowel: the licence's
    # own case. The expected answer is the licence's declared rule.
    sz = {("S",), ("Z",)}
    (s_word, z_word), = drawn_pairs(
        1, "coda/s4/licence",
        "one syllable each, one vowel, no R, codas S and Z",
        keep=lambda ph: _mono(ph) and _r_free(ph)
        and _final(ph) in (("S",), ("Z",)),
        pred=lambda a, b: {_final(_raw(a)), _final(_raw(b))}
        == {("S",), ("Z",)})
    lic = Declaration(coda_agreement="licensed", coda_licence=(("S", "Z"),))
    check("a declared licence works, and is word-final only by default",
          "RHYME" in rel(s_word, z_word, lic)
          and "RHYME" not in rel(s_word, z_word),
          f"{s_word}/{z_word}: reachable so a later cell with real evidence "
          f"can fill it (doctrine 84); not shipped, for the same reason the "
          f"fitted matrix is not (known gap 2) — nothing showed it helped")


# ---------------------------------------------------------------------------
# 5. WHAT MUST STILL PASS — a fix that refuses everything is not a fix
# ---------------------------------------------------------------------------

def test_the_true_positives_that_must_survive():
    print("\n5. doctrine 94: a fix that lowers the FPR by refusing everything "
          "is not a fix")
    keys = (("EY", "SH", "AH", "N"), ("IY",), ("EY",),
            ("AY", "T"), ("AY", "T", "S"), ("EY", "S", "IH", "Z"))
    for key in keys:
        a, b = CL.draw_word_pairs(1, "coda/rhyme/" + "-".join(key),
            where=lambda w: CL.end_key(w, "rhyme") == key, min_files=2)[0]
        check(f"{a}/{b} is still RHYME", "RHYME" in rel(a, b),
              f"{total(a, b):.3f}")
    # Two drawn ABSENT codas: an open-syllable pair in one vowel.
    (a, b), = drawn_pairs(
        1, "coda/s5/open",
        "both words end on a vowel (no consonant after it, and not ER)",
        keep=lambda ph: _final(ph) == () and _base(ph[-1]) not in ("ER", "AXR"),
        pred=lambda a, b: _final(_raw(a)) == () and _final(_raw(b)) == ())
    check("two ABSENT codas still agree (doctrine 25)",
          channel_agreement(anchor_of(a), anchor_of(b), DECL)[1],
          f"{a}/{b}: reading empty-vs-empty as disagreement would delete "
          f"every open-syllable rhyme in English")
    # A drawn assonance pair whose codas differ: the case the band was built
    # for. The expected answer is the dictionary's: same vowel, no rhyme.
    (a, b), = drawn_pairs(
        1, "coda/s5/assonance",
        "one syllable each, one vowel, no R, codas differ",
        keep=lambda ph: _mono(ph) and _r_free(ph),
        pred=lambda a, b: _final(_raw(a)) != _final(_raw(b)))
    check(f"{a}/{b} (one vowel, different codas) is still ASSONANCE — the "
          f"case the band was built for",
          rel(a, b) == frozenset({"ASSONANCE"}))
    # A drawn D-coda against a T-coda, one vowel: a voicing pair. The licence
    # for it is refused, so the pair stays ASSONANCE.
    dt = {("D",), ("T",)}
    (a, b), = drawn_pairs(
        1, "coda/s5/dt",
        "one syllable each, one vowel, no R, codas D and T",
        keep=lambda ph: _mono(ph) and _r_free(ph)
        and _final(ph) in (("D",), ("T",)),
        pred=lambda a, b: {_final(_raw(a)), _final(_raw(b))}
        == {("D",), ("T",)})
    check(f"{a}/{b} (voiced D against voiceless T, one vowel) is still "
          f"ASSONANCE, not promoted back to RHYME",
          rel(a, b) == frozenset({"ASSONANCE"}),
          "doctrine 94 priced this cost out loud when theta_coda moved "
          "0.60 -> 0.80; a T~D licence would have undone it and is refused")
    # quality/mutate.py M3 (`min(codas)` -> `max(codas)`) reported SURVIVED on
    # 2026-08-11 having run 34 checks with none failing, and it is a hole in
    # the suite rather than an equivalent mutant: it lets ONE agreeing
    # syllable carry a whole multi-syllable anchor, which is doctrine 21's
    # compensation defect moved from the comparator into the band. It needs an
    # anchor whose syllables DISAGREE about the coda: a drawn two-syllable
    # word ending on N, against one ending on L, in one vowel.
    two_syllable = lambda w: CL.syllables(w) == 2 and coda(w) in (("N",), ("L",))
    (a, b), = drawn_pairs(
        1, "coda/s5/m3",
        "two syllables each: stress on the first vowel and not the second; "
        "the same two vowels; one consonant between them, so the first "
        "syllable is open in both; codas N and L; no R",
        keep=lambda ph: len(_vowels(ph)) == 2 and _stress(ph) == ["1", "0"]
        and _between(ph) == 1 and _r_free(ph)
        and _final(ph) in (("N",), ("L",)),
        key=lambda ph: tuple(_base(v) for v in _vowels(ph)),
        pred=lambda a, b: {_final(_raw(a)), _final(_raw(b))}
        == {("N",), ("L",)})
    check("a two-syllable anchor may not have one agreeing coda carry the "
          "other (mutate.py M3)",
          rel(a, b) == frozenset({"ASSONANCE"}),
          f"{a} against {b}: the first aligned syllable has two ABSENT codas "
          f"and agrees, the second is N against L and does not. Under "
          f"`max(codas)` this reads RHYME. The band is conjunctive ACROSS "
          f"SYLLABLES as well as across channels, and this is the check that "
          f"says so.")


# ---------------------------------------------------------------------------
# 6. THE INGESTION HALF — the defect that made the licence look earned
# ---------------------------------------------------------------------------

def test_the_plural_s_is_an_ingestion_fact():
    print("\n6. the OOV -s fallback, and doctrine 79's triage arriving from "
          "the comparator end")
    # A drawn base word with a voiceless final coda, whose plural the
    # dictionary does not read: the plural reaches the comparator through the
    # fallback. Drawn by seed, so no plural is typed.
    bases = CL.draw_words(400, "coda/s6/plural-base",
                          where=lambda w: coda(w) != () and
                          coda(w)[-1] in VOICELESS)
    base = next((d for d in bases if d["word"] + "s" not in LEX.entries),
                None)
    if base is None:
        raise AssertionError("PREMISE: coda/s6: no drawn voiceless-coda word "
                             "whose -s plural the dictionary lacks")
    base = base["word"]
    plural = base + "s"
    check(f"`{plural}` is NOT in CMUdict — it reaches the comparator through "
          f"the fallback",
          plural not in LEX.entries and base in LEX.entries,
          f"base {base}")
    # The expected tail, by the English rule, from the base's own final phone.
    base_last = LEX.entries[base][0][-1]
    expect_tail = ["S"] if base_last in VOICELESS else ["Z"]
    got = LEX.transcribe_word(plural)[0]
    check("the fallback no longer produces the impossible /tz/ coda",
          got[-1] == expect_tail[0],
          f"{plural} -> {' '.join(got)}; a voiceless base takes S, a voiced "
          f"base takes Z")
    # A drawn pair of dictionary plurals that share their coda: identical
    # codas must agree by IDENTITY, not by comparator generosity.
    plural_key = lambda line: (
        coda(CL.words_of(line)[-1]) or None
        if CL.words_of(line) and CL.words_of(line)[-1].endswith("s")
        and coda(CL.words_of(line)[-1]) else None)
    lines = CL.draw_keyed_pairs(1, "coda/s6/identity", plural_key)
    (la, lb), = lines
    wa, wb = CL.words_of(la)[-1], CL.words_of(lb)[-1]
    check(f"{wa}/{wb} (identical codas) agrees by IDENTITY rather than by "
          f"comparator generosity",
          tuple(anchor_of(wa)[-1]["coda"]) == tuple(anchor_of(wb)[-1]["coda"]),
          "identical dictionary codas must make identical anchor codas. It "
          "was never a coda fact that a licence could earn.")
    check("the rule is voicing-aware in all three classes",
          plural_s_tail(["T"]) == ["S"] and plural_s_tail(["D"]) == ["Z"]
          and plural_s_tail(["S"]) == ["IH0", "Z"],
          "voiceless -> S, voiced -> Z, sibilant -> a syllable IH0 Z")
    # Doctrine 37: test a phonology against its tradition, not its own rules.
    sib = {"S", "Z", "SH", "ZH", "CH", "JH"}
    n = ok = old = 0
    for w, prons in LEX.entries.items():
        if not w.endswith("s") or len(w) < 3:
            continue
        base_w = w[:-1]
        if base_w not in LEX.entries:
            continue
        got_p, b = list(prons[0]), list(LEX.entries[base_w][0])
        if got_p[:len(b)] != b:
            continue
        n += 1
        tail = got_p[len(b):]
        if tail == plural_s_tail(b):
            ok += 1
        if tail == ["Z"]:
            old += 1
    check("and it is validated against CMUdict itself, not against its own "
          "rules (doctrine 37)",
          n > 10000 and ok / n > 0.95 and ok / n > old / n,
          f"n={n} dictionary -s words whose base is a true phonetic prefix: "
          f"voicing-aware rule {ok/n:.2%}, the old append-Z fallback "
          f"{old/n:.2%}. By class the voiceless arm goes 0.2% -> 99.8%.")
    # AND IT MOVES THE SONNET ORACLE BY EXACTLY NOTHING, so the two changes
    # price separately: battery A(ingestion OLD, coda scalar) = 81 violations,
    # B(ingestion NEW, coda scalar) = 81, C(ingestion NEW, coda identity) = 82.
    # Its effect is on the 515 distinct corpus words that had an impossible
    # coda, and on making C cost one pair instead of two.
    #
    # THIS WAS A `check(..., True)` UNTIL 2026-08-23 (doctrine 17). Nothing in
    # this file recomputes 81/81/82 -- they are a measurement from the sitting
    # that made the change, and a PASS line asserting a number no run produces
    # is a record dressed as a result. The record is worth keeping; the PASS
    # was not. Re-running it means re-running the three batteries, not reading
    # this comment.


if __name__ == "__main__":
    for fn in (test_the_reported_rhymes_that_were_not_rhymes,
               test_no_threshold_could_have_fixed_this,
               test_the_generosity_is_general_to_the_construction,
               test_the_shape_is_declared,
               test_the_true_positives_that_must_survive,
               test_the_plural_s_is_an_ingestion_fact):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all coda-channel shape and threshold regressions pass")
