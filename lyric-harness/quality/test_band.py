#!/usr/bin/env python3
"""Regressions for the conjunctive coda band.

Test 1 is the pre-registered tripwire and is checked first on purpose: if
both-empty codas are read as disagreement, the rule deletes every open-syllable
rhyme in English while appearing to work on the case that motivated it.

Run: python3 quality/test_band.py
"""

import collections
import functools
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import (NEAR_RELATIONS, RHYME_RELATIONS,  # noqa: E402
                           Declaration, Lexicon, admits, admitted_relations,
                           best_score,
                           channel_agreement, line_anchors, theta_for)
from quality import corpus_lines as CL  # noqa: E402

FAILURES = []
LEX = Lexicon()
DECL = Declaration()

#: Drawn populations (2026-12-11, no typed words): how many pairs each draw
#: takes from a population too big to run whole. Sizes measured that day.
N_ASSONANCE = 2000     # of 4,597,664 same-vowel, different-coda pairs
N_CONSONANCE = 2000    # of 2,287,573 same-coda, different-vowel pairs


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


@functools.lru_cache(maxsize=None)
def _anchors(text, promote):
    return line_anchors(LEX, text, promote=promote)[0]


def rel(a, b, decl=None, profile=None):
    d = decl or DECL
    aa = _anchors(a, d.final_promotion)
    bb = _anchors(b, d.final_promotion)
    s = best_score(aa, bb, d, a, b, profile=profile)
    # EVERY coarse relation the pair stands in (a set), and the total.
    return s["relations"], s["total"]


# ---------------------------------------------------------------------------
# THE WORDS ARE DERIVED OR DRAWN from cmudict.dict, read straight from the
# file (the owner's ruling: no typed words). Every pair below is chosen on its
# raw readings alone, never on what the band says of it.
# ---------------------------------------------------------------------------

def _raw_cmudict():
    """-> {word: set of readings} read straight from cmudict.dict with no
    loader in between."""
    out = {}
    with open(os.path.join(HERE, "..", "cmudict.dict"), encoding="utf-8") as f:
        for line in f:
            parts = line.split("#")[0].split()
            if len(parts) < 2 or line.startswith(";;;"):
                continue
            w = parts[0].split("(")[0].lower()
            out.setdefault(w, set()).add(tuple(parts[1:]))
    return out


#: {word: its ONE raw reading}: plain-letter headwords the file reads one way.
ONE = {w: next(iter(r)) for w, r in _raw_cmudict().items()
       if len(r) == 1 and w.isascii() and w.isalpha()}


@functools.lru_cache(maxsize=None)
def _lexicon_adds_nothing(w):
    """The lexicon reads the word exactly as the file's one reading: it adds
    no reading of its own (rule 5 lets ANY reading satisfy, so a pair said
    NOT to rhyme must be one whose words have no other reading to rhyme on)."""
    return [tuple(v) for v in LEX.pronunciation_variants(w)] == [ONE[w]]


def _vowels(ph):
    return [k for k, p in enumerate(ph) if p[-1].isdigit()]


def _mono(w):
    """-> (onset, vowel, coda) of a word whose one raw reading is one
    syllable with primary stress; else None. Vowel without its mark."""
    ph = ONE[w]
    vs = _vowels(ph)
    if len(vs) != 1 or ph[vs[0]][-1] != "1":
        return None
    i = vs[0]
    return ph[:i], ph[i][:-1], ph[i + 1:]


def _rng(tag):
    return random.Random(f"{CL.seed()}/band/{tag}")


def _draw_from_groups(groups, n, tag, keep):
    """-> n pairs drawn (seeded) from {key: [word, ...]}: a key with weight
    by its number of pairs, then two of its words, kept when `keep(a, b)`
    (a premise on the raw readings). PREMISE fails by name."""
    keys = sorted(k for k, ws in groups.items() if len(ws) > 1)
    weights = [len(groups[k]) * (len(groups[k]) - 1) for k in keys]
    rng = _rng(tag)
    out, tries = [], 0
    while len(out) < n:
        tries += 1
        if tries > 100 * n:
            raise AssertionError(f"PREMISE: only {len(out)} {tag} pairs in "
                                 f"{tries} tries at seed {CL.seed()}")
        k = rng.choices(keys, weights)[0]
        a, b = rng.sample(groups[k], 2)
        if keep(a, b):
            out.append((a, b))
    return out


def _assonance_pairs():
    """Two one-syllable words on the same stressed vowel whose codas differ,
    neither with a reading the lexicon adds."""
    m = {w: _mono(w) for w in ONE if _mono(w) and _lexicon_adds_nothing(w)}
    by_vowel = collections.defaultdict(list)
    for w in sorted(m):
        by_vowel[m[w][1]].append(w)
    return _draw_from_groups(by_vowel, N_ASSONANCE, "assonance",
                             lambda a, b: m[a][2] != m[b][2])


#: Drawn once, read by sections 2 and 5.
ASSONANCE_PAIRS = _assonance_pairs()
print(f"drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): "
      f"assonance pairs {ASSONANCE_PAIRS[:4]} ...")


def _rhymes_per_key(vowel_final):
    """-> (drawn pairs, failures): one seeded pair for EVERY rhyme key of the
    raw file that ends on a vowel (`vowel_final`) or on a consonant (not).
    A key is the word's last primary-stressed vowel onward, stress marks
    kept, no secondary stress after it. The pair's two words have different
    onsets before that vowel (else it is rime riche, not the rhyme asked).
    A failure is a pair not standing in RHYME."""
    by_key = collections.defaultdict(list)
    for w in sorted(ONE):
        ph = ONE[w]
        vs = _vowels(ph)
        prim = [k for k in vs if ph[k][-1] == "1"]
        if not prim or any(ph[k][-1] == "2" for k in vs if k > prim[-1]) \
                or ph[-1][-1].isdigit() != vowel_final:
            continue
        i = j = prim[-1]
        while j > 0 and not ph[j - 1][-1].isdigit():
            j -= 1
        by_key[ph[i:]].append((w, ph[j:i]))
    rng = _rng("vowel-final" if vowel_final else "consonant-final")
    drawn, failed = [], []
    for key in sorted(by_key):
        ws = by_key[key]
        onsets = {o for _, o in ws}
        if len(onsets) < 2:
            continue
        # a seeded pick of two different onsets, then a word on each
        oa, ob = rng.sample(sorted(onsets), 2)
        a = rng.choice([w for w, o in ws if o == oa])
        b = rng.choice([w for w, o in ws if o == ob])
        drawn.append((a, b))
        r, t = rel(a, b)
        if "RHYME" not in r:
            failed.append((a, b, sorted(r), round(t, 3)))
    return drawn, failed


def test_tripwire_open_syllables_stay_rhyme():
    print("\n1. TRIPWIRE — agreement is not evidence")
    # Two ABSENT codas carry no EVIDENCE: the fitted matrix scored empty/empty
    # at 0.000 bits, correctly. But they plainly AGREE, and a quarter of the
    # sonnets' mandated pairs are open-syllable. Conflating the two predicates
    # would delete them all while the assonance test still passed.
    # DRAWN 2026-12-11: one pair for EVERY vowel-final rhyme key of the raw
    # file (`_rhymes_per_key`).
    drawn, failed = _rhymes_per_key(vowel_final=True)
    if not drawn:
        raise AssertionError("PREMISE: no vowel-final rhyme key has two "
                             "onsets")
    check("every vowel-final rhyme key stays RHYME (one drawn pair per key)",
          not failed,
          f"first failures: {failed[:6]}" if failed else
          f"{len(drawn)} keys, one pair each, e.g. {drawn[:4]}")
    # REMOVED 2026-12-11: both-empty codas AGREE (see/free) — covered by
    # test_mut_band `every both-absent coda AGREES` (section 2, every
    # open-syllable pair of its sample) and E-5 below.


def test_empty_coda_evidence_scalar():
    """E-5: remove absent evidence, retain agreement and explicit replay."""
    print("\nE-5. Missing coda evidence is omitted from the scalar")
    from dataclasses import replace
    from lyric_harness import score
    legacy = replace(DECL, coda_empty_evidence="gift")
    check("cannot_tell is the default", DECL.coda_empty_evidence == "cannot_tell")
    # Exhaust the vowel inventory rather than only the motivating pair.
    from lyric_harness import VOWELS
    count = 0
    for a in sorted(VOWELS):
        for b in sorted(VOWELS):
            def syllable(v, coda):
                return {"nucleus": v, "onset": [], "coda": coda, "stress": 1}
            left, right = [syllable(a, [])], [syllable(b, [])]
            old = score(left, right, legacy)
            new = score(left, right, DECL)
            assert new["relations"] == old["relations"], (a, b, old, new)
            assert new["total"] <= old["total"], (a, b, old, new)
            assert new["syllables"][0]["coda"] == 0.0
            # A sounded coda must not move under any vowel combination.
            left[0]["coda"] = right[0]["coda"] = ["T"]
            assert score(left, right, DECL) == score(left, right, legacy)
            count += 1
    check("all vowel pairs retain typing, lose no sounded-coda evidence",
          count > 0, f"{count} vowel pairs")


def test_the_leak_closes_by_naming():
    print("\n2. P1 — same vowel, different coda is assonance, not a "
          "non-relation")
    # DRAWN 2026-12-11 (was sun/much): ASSONANCE_PAIRS, two one-syllable
    # words on one stressed vowel with different codas, from the raw file.
    wrong_set, not_near, admitted = [], [], []
    for a, b in ASSONANCE_PAIRS:
        r, t = rel(a, b)
        if "ASSONANCE" not in r or "RHYME" in r:
            wrong_set.append((a, b, sorted(r)))
        if not (r and r <= NEAR_RELATIONS):
            not_near.append((a, b, sorted(r)))
        if admits({"total": t, "relations": r}, DECL.theta_rhyme,
                  relations=RHYME_RELATIONS):
            admitted.append((a, b, sorted(r), round(t, 3)))
    n = len(ASSONANCE_PAIRS)
    check("same vowel, different coda stands in ASSONANCE and not RHYME",
          not wrong_set,
          f"first failures: {wrong_set[:6]}" if wrong_set else
          f"all {n} drawn pairs")
    check("it is still a named member of the taxonomy",
          not not_near,
          f"first failures: {not_near[:6]}" if not_near else
          f"all {n} drawn pairs stand only in near relations; rejecting them "
          f"outright would delete assonance from a harness built to "
          f"represent it")
    check("but it is not admitted as RHYME",
          not admitted,
          f"first failures: {admitted[:6]}" if admitted else
          f"none of {n}: whatever the scalar, no rhyme relation holds")


def test_consonance_is_named_too():
    print("\n3. the other half of the taxonomy")
    # DRAWN 2026-12-11 (was love/prove, dawn/again): two words whose one raw
    # reading ends on a primary-stressed vowel and a coda, the same coda,
    # on different vowels — and not a vowel pair the Declaration licenses
    # for these stressed vowels (read from DECL): `nucleus_licence` unless it
    # is declared unstressed-only, and `nucleus_licence_before_r` when both
    # codas begin with R. A licensed pair agrees on its vowel by
    # declaration (on 2026-12-11 that excludes no pair of this population).
    # Neither word has a reading the lexicon adds.
    lic = set() if DECL.nucleus_licence_unstressed_only else {
        frozenset(p) for p in DECL.nucleus_licence}
    lic_r = {frozenset(p) for p in DECL.nucleus_licence_before_r}

    def licensed(a, b):
        pair = frozenset((last[a][0], last[b][0]))
        return pair in lic or (pair in lic_r and last[a][1][:1] == ("R",))
    last = {}
    for w in sorted(ONE):
        ph = ONE[w]
        vs = _vowels(ph)
        if vs and ph[vs[-1]][-1] == "1" and vs[-1] < len(ph) - 1 \
                and _lexicon_adds_nothing(w):
            last[w] = (ph[vs[-1]][:-1], ph[vs[-1] + 1:])
    by_coda = collections.defaultdict(list)
    for w in sorted(last):
        by_coda[last[w][1]].append(w)
    pairs = _draw_from_groups(
        by_coda, N_CONSONANCE, "consonance",
        lambda a, b: last[a][0] != last[b][0] and not licensed(a, b))
    wrong, admitted = [], []
    for a, b in pairs:
        r, t = rel(a, b)
        if "CONSONANCE" not in r or "RHYME" in r:
            wrong.append((a, b, sorted(r)))
        if admits({"total": t, "relations": r}, DECL.theta_rhyme,
                  relations=RHYME_RELATIONS):
            admitted.append((a, b, sorted(r), round(t, 3)))
    check("same coda, different vowel stands in CONSONANCE and not RHYME",
          not wrong,
          f"first failures: {wrong[:6]}" if wrong else
          f"all {len(pairs)} drawn pairs, e.g. {pairs[:4]}")
    check("...and is NOT admitted as a rhyme in the declared dialect",
          not admitted,
          f"first failures: {admitted[:6]}" if admitted else
          f"none of {len(pairs)}. The declaration says CMUdict General "
          f"American; an Early Modern rhyme on two vowels is a dialect "
          f"mismatch, which typing says out loud")


def test_real_rhymes_survive():
    print("\n4. the rule must not eat genuine rhyme")
    # DRAWN 2026-12-11 (was four typed keys, AY-T, AY-ER, AE-N-D, EY-T): one
    # pair for EVERY consonant-final rhyme key of the raw file
    # (`_rhymes_per_key`); section 1 runs every vowel-final key, so between
    # them every key the file holds a pair on is asked.
    drawn, failed = _rhymes_per_key(vowel_final=False)
    if not drawn:
        raise AssertionError("PREMISE: no consonant-final rhyme key has two "
                             "onsets")
    check("every consonant-final rhyme key stays RHYME (one drawn pair per "
          "key)",
          not failed,
          f"{len(failed)} of {len(drawn)} keys fail, first {failed[:6]}"
          if failed else f"{len(drawn)} keys, one pair each, e.g. "
          f"{drawn[:4]}")
    # Voicing-only coda contrast is the honest cost of calibrating theta_coda
    # 0.60 -> 0.80 rather than a regression to paper over: D~T agreement
    # (0.667) sits below the threshold and such a pair types as ASSONANCE.
    # Most ears would accept it as a slant rhyme, and that is exactly the
    # 0.6pp of true-positive cost the held-out sweep priced against a 2.6x cut
    # in false positives (quality/RESULTS_REDTEAM.md). Doctrine 24 applies:
    # the rule RELABELS, so the pair is still in the taxonomy.
    # DERIVED 2026-12-11 (was bad/bat): EVERY pair of one-syllable words the
    # raw file reads one way, on the same stressed vowel, different onsets,
    # whose codas are each exactly one stop and differ only in voicing
    # (B/P, D/T, G/K). The whole population runs: 44,453 pairs, measured
    # that day.
    voicing = {("B", "P"), ("D", "T"), ("G", "K")}
    stop = {}
    for w in sorted(ONE):
        m = _mono(w)
        if m and len(m[2]) == 1 and m[2][0] in "BPDTGK":
            stop[w] = m
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for w in sorted(stop):
        by[stop[w][1]][stop[w][2][0]].append(w)
    pairs = [(a, b) for v in sorted(by) for x, y in sorted(voicing)
             for a in by[v][x] for b in by[v][y]
             if stop[a][0] != stop[b][0]]
    if not pairs:
        raise AssertionError("PREMISE: no voicing-only one-syllable pair")
    wrong = []
    for a, b in pairs:
        r, t = rel(a, b)
        if "RHYME" in r or "ASSONANCE" not in r:
            wrong.append((a, b, sorted(r), round(t, 3)))
    check("a voicing-only coda contrast is ASSONANCE, not RHYME — the "
          "priced cost",
          not wrong,
          f"{len(wrong)} of {len(pairs)} pairs fail, first {wrong[:6]}"
          if wrong else
          f"all {len(pairs)} pairs. If these must be RHYME again, that is a "
          f"theta_coda decision with a measured false-positive price, not a "
          f"bug fix.")


def test_no_flattening():
    print("\n5. P2 — the rule must not flatten the taxonomy")
    # DRAWN 2026-12-11 (was sun/much): the same ASSONANCE_PAIRS as section 2.
    prof, off_fail = [], []
    off = Declaration(conjunctive_band=False)
    for a, b in ASSONANCE_PAIRS:
        r, t = rel(a, b, profile="assonance")
        if not ("RHYME" in r and "ASSONANCE" in r):
            prof.append((a, b, sorted(r)))
        r2, _ = rel(a, b, decl=off)
        if "RHYME" not in r2:
            off_fail.append((a, b, sorted(r2)))
    n = len(ASSONANCE_PAIRS)
    check("the assonance profile still admits same-vowel, different-coda "
          "pairs",
          not prof,
          f"first failures: {prof[:6]}" if prof else
          f"all {n} drawn pairs stand in RHYME and ASSONANCE — that profile "
          f"exists to score nucleus-only agreement, so a coda requirement "
          f"there would be incoherent")
    check("the rule is a declared coordinate that can be turned off",
          not off_fail,
          f"first failures: {off_fail[:6]}" if off_fail else
          f"all {n} drawn pairs are RHYME with conjunctive_band=False: a "
          f"disagreement about the band lands in Declaration."
          f"conjunctive_band (doctrine 1)")
    check("the relation vocabulary grew rather than shrank",
          len(RHYME_RELATIONS | NEAR_RELATIONS) >= 4,
          f"rhyme: {sorted(RHYME_RELATIONS)}; near: {sorted(NEAR_RELATIONS)}")


def test_conjunctive_across_syllables():
    print("\n6. a strong first syllable cannot buy a weak second")
    # REMOVED 2026-12-11: identical multisyllable anchors (nation/nation)
    # agree on both channels — cannot fail for its stated reason: identical
    # words agree under a minimum, a mean and a maximum alike. The minimum
    # is tested by test_mut_band `no pair reads as a maximum over syllables`.
    # the predicate is a MINIMUM over aligned syllables, not a mean
    import inspect
    src = inspect.getsource(channel_agreement)
    check("agreement is computed as a minimum over syllables",
          "min(" in src and "codas" in src,
          "a mean would let a strong first syllable compensate, which is the "
          "defect being fixed one level up")


def test_admits_requires_both():
    print("\n7. admission needs the scalar AND an allowed relation")
    check("a high scalar with ONLY a near relation is refused as RHYME",
          not admits({"total": 0.99, "relations": {"ASSONANCE"}}, 0.75,
                     relations=RHYME_RELATIONS))
    check("...and admitted by the default, which allows every admittable "
          "relation",
          admits({"total": 0.99, "relations": {"ASSONANCE"}}, 0.75))
    check("a low scalar with a rhyme relation is refused",
          not admits({"total": 0.50, "relations": {"RHYME"}}, 0.75))
    check("both together are admitted",
          admits({"total": 0.80, "relations": {"RHYME"}}, 0.75))
    check("rime riche counts as rhyme",
          admits({"total": 0.99, "relations": {"RIME_RICHE"}}, 0.75,
                 relations=RHYME_RELATIONS))
    check("each relation is judged at ITS OWN cut: a pair in RHYME and "
          "ASSONANCE at 0.80 is admitted in RHYME and not in ASSONANCE "
          "(cut 0.82)",
          admitted_relations({"total": 0.80,
                              "relations": {"RHYME", "ASSONANCE"}}, 0.75,
                             cuts={"ASSONANCE": 0.82})
          == frozenset({"RHYME"}))
    check("an empty relation set is refused whatever the scalar",
          not admits({"total": 1.0, "relations": frozenset()}, 0.75))
    check("None is handled", not admits(None, 0.75))


def test_theta_for_and_its_readers():
    """8. THE PRICED PER-RELATION CUT, AND — THE HALF THAT MATTERS — WHICH
    SITES READ IT.

    `MISSING.md` M-139 is this repository's entry for a door that moved and
    left 17 of 19 sites behind, so a coordinate only SOME callers read is a
    defect shape already paid for once. `theta_for`'s docstring names its
    readers and its non-readers; this section is what makes that list a
    check instead of a promise, so adding a reader is a test change and not
    a silent one.
    """
    print("\n8. the priced per-relation cut, and which sites read it")
    import inspect
    import lyric_harness as _LH
    from quality import recover as _RC
    from quality import revise as _RV

    # REPINNED 2026-09-24: ASSONANCE ~~0.82~~ -> 0.75. The N-relation model
    # (#375) RE-ADOPTED it under the licensed nucleus: a pair now stands in
    # ASSONANCE only when its stressed vowels are identical, and
    # `quality/near_relation_pricing.py --check` re-derives the smallest cut
    # under 2x the canon arm in all four cells as 0.75 (its ADOPTED_CUTS).
    # The value is pinned here and derived there; the two must agree.
    from quality.near_relation_pricing import ADOPTED_CUTS as _ADOPTED
    check("the shipped cut is declared per relation, not as one scalar",
          DECL.theta_by_relation == {"ASSONANCE": 0.75, "CONSONANCE": 0.75}
          and dict(DECL.theta_by_relation) == _ADOPTED,
          f"{DECL.theta_by_relation} (adopted by the pricing: {_ADOPTED})")
    check("CONSONANCE is written down at 0.75 rather than omitted — a "
          "measured-equal entry and an absent one are different claims "
          "(doctrine 20)",
          "CONSONANCE" in DECL.theta_by_relation)
    check("ASSONANCE is cut at its priced value (by name and on a pair "
          "standing only in it) -- ~~0.82~~ 0.75 since 2026-09-23",
          theta_for("ASSONANCE", DECL) == 0.75
          and theta_for({"total": 0.8, "relations": {"ASSONANCE"}},
                        DECL) == 0.75)
    # The re-adopted value happens to equal `theta_rhyme`, so the checks
    # above can no longer tell "read the per-relation entry" from "fell
    # back to theta_rhyme". This one can: a DECLARED non-default entry must
    # be the value answered, by name and on a pair standing only in it.
    _d82 = Declaration(theta_by_relation={"ASSONANCE": 0.82})
    check("a declared per-relation entry is the cut actually read (not a "
          "fallback that merely coincides with it)",
          theta_for("ASSONANCE", _d82) == 0.82
          and theta_for({"total": 0.8, "relations": {"ASSONANCE"}},
                        _d82) == 0.82)
    check("RHYME falls back to theta_rhyme — 0.75 was calibrated ON it, and "
          "re-cutting it is a different sitting",
          theta_for("RHYME", DECL) == DECL.theta_rhyme)
    check("RIME_RICHE falls back too",
          theta_for("RIME_RICHE", DECL) == DECL.theta_rhyme)
    check("a pair standing in several relations is judged at the LOWEST of "
          "their cuts",
          theta_for({"total": 0.8, "relations": {"ASSONANCE", "RHYME"}},
                    DECL) == DECL.theta_rhyme)
    check("a None score does not raise — it answers theta_rhyme",
          theta_for(None, DECL) == DECL.theta_rhyme)
    check("an empty declaration restores the pre-pricing scalar exactly, so "
          "the cut is a DECLARED coordinate and the narrowing direction "
          "stays available",
          theta_for({"total": 0.8, "relations": {"ASSONANCE"}},
                    Declaration(theta_by_relation={})) == DECL.theta_rhyme)

    # THE READER ROSTER. Named, because M-139's whole content is that a
    # door can move and its sites not move with it.
    reads = {
        "check_scheme": inspect.getsource(_LH.check_scheme),
        "Reviser.grade": inspect.getsource(_RV.Reviser.grade),
        # `_field_one`, NOT `_field` — the first draft of this check named
        # the wrong one and PASSED nothing, which is the section's own
        # subject arriving in the section. `_field` dispatches on
        # `field_band`; `_field_one` is where the "grader" arm actually
        # scores, and it is the site M-139 already repaired once for the
        # same class of miss.
        # REPOINTED 2026-09-22: `_field_one` delegates the coarse scoring
        # to `_field_split`, which is where the cut is now applied
        # (`admits_decl`); `_field_one` itself only joins the two halves.
        "Reviser._field_split": inspect.getsource(_RV.Reviser._field_split),
        # The FOURTH, joined 2026-09-02 with the pricing. `recover` does
        # not GRADE, but every edge it lays down is a band-passing pair by
        # construction and the cover goes straight to `--groups=`, so a
        # flat cut here builds covers the grader then charges — the
        # mandate verdict's own question, asked one step earlier.
        "recover.recover": inspect.getsource(_RC.recover),
    }
    # A site READS the per-relation cut when it calls `theta_for`, or
    # `admits_decl` (which applies `decl.theta_by_relation`), or reads
    # `theta_by_relation` itself.
    def _reads_cut(src):
        return ("theta_for(" in src or "admits_decl(" in src
                or "theta_by_relation" in src)
    for name, src in sorted(reads.items()):
        check(f"MANDATE VERDICT site reads the per-relation cut: {name}",
              _reads_cut(src),
              "a mandate site judging at a flat theta_rhyme is M-139 again")
    # `negative_control` JOINED THE READERS 2026-09-22 (N-relation model):
    # its edges are the coarse relation set at the declaration's own cuts
    # (`admits_decl`), so the control grades what the comparator admits.
    from quality import negative_control as _NC
    check("negative_control reads the declaration's cuts (`admits_decl`), "
          "not a flat theta",
          "admits_decl(" in inspect.getsource(_NC))
    # And the site that deliberately does NOT, asking a different question.
    from quality import redteam_band as _RB
    check("NON-reader stays a non-reader: redteam_band — adversary 3's "
          "subject is the band itself, and folding a mandate cut in would "
          "change what it measures (doctrine 14)",
          not _reads_cut(inspect.getsource(_RB)))
    # The chance-rate instrument is the OPPOSITE case and must read it: its
    # subject is the SHIPPED door.
    from quality import chance_rate as _CR
    check("chance_rate.measure DOES read it — its subject is the shipped "
          "door, and a flat 0.75 there would measure a door that no longer "
          "exists",
          _reads_cut(inspect.getsource(_CR.measure)))


def test_the_negative_control_carries_the_property():
    """MISSING.md K-3 — the text used as the negative control is not eligible.

    PINS THE RETAINED FINDING, the clause no build can discharge: K-3's
    finding is a fact about `corpus/whitman.txt` itself, not about a
    separation that better calibration could fix. A negative control has to
    be a text WITHOUT the property under test; this one carries it, as
    epistrophe on an identical token.

    Deliberately null-free, so it costs ~2s rather than a replicate draw: the
    eligibility clause needs no threshold sweep. It goes red the day the
    detected links stop being majority REPEAT, requiring the finding to be
    re-examined, and red the other way if the link population empties out,
    since a majority over nothing is the empty-population pass doctrine 20
    exists to refuse. K-3's replacement task is CLOSED; this guard preserves
    the eligibility finding independently of that task's status.
    """
    print("\n9. MISSING.md K-3 — the negative control carries the property")
    import negative_control as _NC
    from lyric_harness import infer_chains
    wl = _NC.whitman_lines()
    rel, same, tot = _NC.whitman_link_relations(LEX, DECL, wl)
    check("the link population is non-empty, so this cannot pass by "
          "examining nothing (doctrine 20)",
          tot >= 5, f"{tot} detected links")
    # A LINK STANDS IN EVERY RELATION ITS SOUND SUPPORTS, so chains now
    # link on assonance too and the population is wider than the rhyme
    # links (REPINNED 2026-09-22, measured: 22 links, 7 REPEAT; 9 stand in
    # a rhyme relation, 7 of them REPEAT). The property this control must
    # LACK is rhyme, so the finding is read over the links that stand in a
    # RHYME relation: they are majority REPEAT on an identical token.
    anc = {i: line_anchors(LEX, ln, promote=DECL.final_promotion)[:2]
           for i, ln in enumerate(wl)}
    rhyming = repeat = 0
    for c in infer_chains(LEX, wl, DECL, theta_chain=0.82):
        for k in range(len(c["lines"]) - 1):
            i, j = c["lines"][k] - 1, c["lines"][k + 1] - 1
            sc = best_score(anc[i][0], anc[j][0], DECL, anc[i][1], anc[j][1])
            if sc["relations"] & RHYME_RELATIONS:
                rhyming += 1
                repeat += "REPEAT" in sc["relations"]
    check("...and the links standing in a RHYME relation are MAJORITY "
          "REPEAT on an identical token, which is what makes "
          "corpus/whitman.txt ineligible as a control (MISSING.md K-3)",
          rhyming >= 3 and repeat * 2 > rhyming and same > 0,
          f"{repeat} of {rhyming} rhyme-relation links are REPEAT; all "
          f"links {dict(rel)}, {same} of {tot} on the same token")


if __name__ == "__main__":
    for fn in (test_tripwire_open_syllables_stay_rhyme,
               test_empty_coda_evidence_scalar,
               test_the_leak_closes_by_naming,
               test_consonance_is_named_too,
               test_real_rhymes_survive,
               test_no_flattening,
               test_conjunctive_across_syllables,
               test_admits_requires_both,
               test_theta_for_and_its_readers,
               test_the_negative_control_carries_the_property):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all conjunctive-band regressions pass")
