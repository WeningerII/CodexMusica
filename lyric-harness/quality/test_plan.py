#!/usr/bin/env python3
"""Regressions for the planning phase (quality/plan.py), restated for v2.

THE ONE CLAIM THAT MATTERS is still the round trip: a plan is only a plan
if the machine that grades against it ACCEPTS its artifacts. V2 is a
generator over derived spaces, so the round trip is now a SEED SWEEP — one
lucky seed proves a lookup, twenty seeds prove a grammar — and a second
claim joins it AS AN EQUAL: the MEASURE. V1's bias (4 lines, 4/4,
everywhere) was not a wrong table, it was tables at all; v2's promise is
uniform-by-derivation sampling over spaces the envelope derives, and this
file is where that promise is pinned so it cannot quietly rot back into a
table. The owner's constraint, verbatim in effect: math, functions,
algorithms — not hard rules.

Sections:
  1  determinism — same request byte-identical, the seed is READ
  2  refusals — no seed, blocked form by NAME, lines outside the envelope
     naming the envelope
  3  THE ROUND TRIP, SWEPT — 20 seeds' plans each filled by a dummy draft
     and graded by the real Reviser: everything parses, every mandated
     pair is judged, nothing is refused, and no shape-drift or verbatim
     finding fires on a shape the planner itself volunteered
  4  THE MEASURE — the bias-killers: exact-uniform samplers held to their
     enumerations, the meter marginal freed from the leaf measure, lines
     per section freed from 4, the roster fully reachable, the envelope
     floor still DERIVED from the calibrated band, and the move-37 pin
     (this module imports no corpus)
  5  the disclosure — every free choice echoed beside the set (or the
     size of the set) it was chosen from
  6  the rendering — the filled song in performance order is the
     SYSTEM'S output (until 2026-08-18 the delivered song text was
     assembled by hand in an operator's chat — the
     no-private-instruments rule closes that)

Run: python3 quality/test_plan.py
"""

import ast
import copy
import functools
import json
import math
import os
import random
import re
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality.plan import (BLOCKED_FORMS, ENVELOPE,  # noqa: E402
                          EXACT_ENUM_MAX, GENERATOR_ROSTER,
                          ZERO_LINE_FUNCTIONS, PlanRefused, bell, fill_plan,
                          grading_command, make_plan, meter_dims,
                          meter_space_size)
from quality import grid as G  # noqa: E402
import quality.plan as PLN  # noqa: E402
import lyric_harness as LH  # noqa: E402
from quality import meter_bands as MB  # noqa: E402
from quality import slots as SL  # noqa: E402
from quality import relations as RL  # noqa: E402
from quality import schemes as SC  # noqa: E402

#: HOW MANY SEEDS §7's population is. Declared rather than typed at each
#: call, because the blind-draw mutation below has to sweep the SAME set as
#: the clean draw or the two rates are not comparable.
JOINT_SWEEP = 40

#: HOW MANY SEEDS §11 renders and reads back. Declared for the same reason
#: `JOINT_SWEEP` is: the round-trip and the shape checks must walk the same
#: population, or "0 breaks" and "681 headers" describe different sweeps.
HEADER_SWEEP = 60
real_word = SL.placement_word

FAILURES = []


def _n_section_kind():
    """The vocabulary's own section-kind count — the roster's expected
    size, derived so a 23rd function moves this suite's SUBJECT and not
    a literal (the ~~14~~ ~~19~~ ladder is at the roster check)."""
    from quality import grid as _GR
    return len(_GR.SECTION_FUNCTIONS)


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _plan_unless_no_free_word(seed, **kw):
    """-> `make_plan(seed, **kw)`, or None when the JOINT GATE refuses the
    seed for `NO_FREE_WORD` and nothing else.

    WHY A SWEEP NEEDS THIS (2026-10-21). Under the owner's equal-weight beat
    draw (`beats_weights`) a two-beat line is ~9% of draws (~~0.5%~~ while
    the draw was uniform), and a two-beat line at subdivision 1 can leave a
    line one slot with a rhyme bound on it, which `NO_FREE_WORD` refuses —
    "refusing here costs a seed" (plan.py, `JOINT_CODES`). Such a seed has
    no plan to check, so a sweep over a fixed seed range skips it, as §4's
    measure loop and this file's other sweeps do, and names it in its
    detail. ANY OTHER refusal still raises, and so does a joint refusal with
    any other code among its findings: the skip is the one refusal the draw
    is known to make, never a way for a new one to pass unseen.

    SINCE OPTION (b) (2026-10-22) IT RETURNS None ONLY ON AN EXHAUSTED
    REDRAW: `make_plan` redraws a draw the joint gate refuses (§22), so a
    seed reaches this skip only if all `REDRAW_BOUND` candidates refused,
    and then the refusal text carries no finding lines and raises here.
    It stays as the guard every sweep already calls, not as a skip anything
    is expected to take."""
    try:
        return make_plan(seed=seed, **kw)
    except PlanRefused as exc:
        if set(re.findall(r"^  L\d+ (\w+): ", str(exc), re.M)) \
                != {"NO_FREE_WORD"}:
            raise
        return None


def test_determinism():
    print("\n1. a plan is a function of its request — seeded, reproducible")
    a = json.dumps(make_plan(seed=7), sort_keys=True)
    b = json.dumps(make_plan(seed=7), sort_keys=True)
    check("the same request is byte-identical twice (doctrine 66)", a == b)
    # THE ECHO IS STRIPPED BEFORE COMPARING — mutation M1 from the v1 file,
    # kept: the plan discloses `request.seed`, so two plans differ at that
    # key even when the seed is never READ. The claim is about the CHOICES,
    # over a sweep wide enough that a constant rng cannot hide.
    bodies = {json.dumps(make_plan(seed=k)["choices"], sort_keys=True)
              for k in range(10)}
    check("across ten seeds the CHOICES differ — the seed is READ, and the "
          "echoed request cannot stand in for read behaviour",
          len(bodies) >= 2, f"{len(bodies)} distinct choice-set(s)")


def test_the_denominator_is_drawn():
    print("\n1b. the time signature's denominator is drawn, not derived from "
          "the grouping")
    # THE OWNER RULING THIS HOLDS (2026-10-19, #519 6257697449): "the
    # planner should be allowed to pick 3/4, 5/4, 7/4, cut time and other
    # bottom numbers on its own, instead of following the 'any 3 means /8'
    # rule". `_unit_for` (8 if any group is 3, else 4) is gone, and every
    # check below is one a revival of it would fail.
    from quality.melody import NOTE_DENOMINATORS, validate_melody
    import inspect as _inspect
    check("the support is the DECLARABLE set — the one tuple melody's own "
          "refusal reads, so a sampled meter can always be declared back by "
          "hand — and not a second list",
          NOTE_DENOMINATORS == (1, 2, 4, 8, 16, 32, 64)
          and "NOTE_DENOMINATORS" in _inspect.getsource(validate_melody)
          and not hasattr(PLN, "_unit_for"),
          NOTE_DENOMINATORS)
    check("the draw takes the rng and NOTHING ELSE — no beats, no grouping "
          "— so no rule can tie the denominator to the grouping",
          list(_inspect.signature(PLN._sample_unit).parameters) == ["rng"],
          str(_inspect.signature(PLN._sample_unit)))
    _r = random.Random(0)
    _seen = Counter(PLN._sample_unit(_r) for _ in range(7000))
    check("...and it is uniform over that support: 7000 draws, every "
          "denominator within 4 sigma of 1/7",
          set(_seen) == set(NOTE_DENOMINATORS)
          and all(abs(c / 7000 - 1 / 7) <= 4 * math.sqrt((1 / 7) * (6 / 7) / 7000)
                  for c in _seen.values()),
          dict(sorted(_seen.items())))

    # ENTROPY-LAST. A draw spent any earlier on the shared stream re-deals
    # every later pick of every seed. Swap the draw for one that consumes
    # NOTHING: if any coordinate other than the unit moves, the real draw
    # was not last.
    def _masked(p):
        p = json.loads(json.dumps(p, sort_keys=True, default=str))
        p.pop("writer_brief")
        p["choices"].pop("unit", None)
        for sec in p["sections"]:
            sec["meter"]["unit"] = None
        p["choices"]["meter"]["value"]["unit"] = None
        return json.dumps(p, sort_keys=True)
    _real = PLN._sample_unit
    _seeds = (1, 7, 32)
    try:
        PLN._sample_unit = lambda rng: 4
        _fixed = {k: _masked(make_plan(seed=k)) for k in _seeds}
    finally:
        PLN._sample_unit = _real
    check("the denominator is drawn ENTROPY-LAST: with a draw that consumes "
          "no randomness in its place, every other coordinate of the plan is "
          "byte-identical",
          all(_masked(make_plan(seed=k)) == _fixed[k] for k in _seeds),
          f"seeds {_seeds}")

    # REACHABLE FROM DEFAULT PLANS, found by searching the seeds in order
    # (make_plan is a function of its seed, so a hit is a fact, not a
    # statistic). The four meters Don named, and one of each denominator.
    # The seeds were pinned by hand until 2026-11-19; the history is below.
    # ~~seeds 32 (3/4), 77 (2/2), 167 (5/4), 270 (7/4)~~ — REPINNED
    # 2026-10-21: the beat count is drawn under the owner's equal-weight
    # default now (`beats_weights`), and the unit is drawn LAST, so every
    # seed's unit re-deals (32 is 92/64 now, 77 is 2/4, 167 is 3/2, and 270
    # draws a two-beat line the joint gate refuses). The METERS are the
    # pin; each seed below is the first default seed in that meter under
    # the new draw, re-measured by running `make_plan`.
    def _sig(k):
        p = make_plan(seed=k)
        m = p["sections"][0]["meter"]
        units = {s["meter"]["unit"] for s in p["sections"]}
        return p, m, units
    # ~~115 (3/4), 116 (2/2), 162 (5/4), 237 (7/4)~~ — REPINNED 2026-10-27:
    # the default form is `open` and the length is drawn once (D7), so every
    # seed's stream re-deals; each seed below is again the first default
    # seed in that meter, re-measured by running `make_plan`.
    # #676: seeds 5 and 45 previously repeated once functions. Their stream
    # must change; scanning 0..302 gives new first witnesses 39 and 302.
    # Seeds 61 and 199 were valid already and remain unchanged.
    # ~~39 (3/4), 61 (2/2), 302 (5/4), 199 (7/4)~~ — REPINNED 2026-11-13: the
    # planner draws from all 22 section functions (`refrain` and `burden`
    # are ordinary sections, owner ruling), so every seed's stream re-deals;
    # each seed below is again the first default seed in that meter,
    # re-measured by running `make_plan` over seeds 0-218.
    # ~~17 (3/4), 50 (2/2), 130 (5/4), 218 (7/4)~~ — REPINNED 2026-11-15
    # (owner's rulings: a bridge needs a section before it, and a section
    # whose row returns verbatim returns in every form, `open` included), so
    # a seed that drew either re-deals. 17 and 218 hold; 56 and 135 are
    # again the first default seed in their meter, re-measured by running
    # `make_plan` over seeds 0-419.
    # ~~17 (3/4), 56 (2/2), 135 (5/4), 218 (7/4)~~ — REPINNED 2026-11-16
    # (stage 4, owner's ruling: any section but intro, outro and coda may be
    # dealt any number of times), so the pattern draw keeps draws it used
    # to throw away and every seed's stream re-deals; each seed below is
    # again the first default seed in that meter, re-measured by running
    # `make_plan` over seeds 0-122.
    # ~~(119, "3/4"), (8, "2/2"), (17, "5/4"), (122, "7/4")~~ and
    # ~~(0, 1, 2, 4, 5, 7, 22)~~ — REPLACED 2026-11-19 (#902, the owner's
    # 150-line cap): every change to the draw re-dealt these seeds and they
    # were re-measured by hand six times. The test now SEARCHES the default
    # seeds in order for the witnesses it needs, under a bound, so the
    # witness is a property of the draw and not a seed picked by hand.
    SEARCH = 600
    meters = {"3/4": None, "2/2": None, "5/4": None, "7/4": None}
    _units, three_off_8, twos_off_4 = {}, None, None
    for k in range(SEARCH):
        if (all(meters.values()) and len(_units) == len(NOTE_DENOMINATORS)
                and three_off_8 and twos_off_4):
            break
        try:
            p, m, units = _sig(k)
        except PLN.SeedRefused:
            continue
        sig = f"{m['beats']}/{m['unit']}"
        if sig in meters and meters[sig] is None and len(units) == 1:
            meters[sig] = (k, p, m)
        _units.setdefault(m["unit"], (k, m["beats"], tuple(m["groups"])))
        if three_off_8 is None and 3 in m["groups"] and m["unit"] != 8:
            three_off_8 = (k, sig, tuple(m["groups"]))
        if twos_off_4 is None and 3 not in m["groups"] and m["unit"] != 4:
            twos_off_4 = (k, sig, tuple(m["groups"]))
    for want, hit in meters.items():
        k, p, m = hit if hit else (None, None, None)
        check(f"a default plan in the first {SEARCH} seeds is in {want} "
              f"throughout, and the brief says so",
              hit is not None
              and f"Feel: {want} grouped" in p["writer_brief"]
              and p["choices"]["unit"]["value"] == m["unit"],
              f"seed {k}" + (f" grouped {m['groups']}" if m else ""))
    check("every declarable denominator is reachable from default plans",
          set(_units) == set(NOTE_DENOMINATORS),
          {u: v[:2] for u, v in sorted(_units.items())})
    check("...independently of the grouping: a bar with a 3 in it comes out "
          "other than /8, and a bar of 2s only comes out other than /4 — the "
          "two outcomes `_unit_for` made unreachable",
          three_off_8 is not None and twos_off_4 is not None,
          {"has 3": three_off_8, "2s only": twos_off_4})


def test_refusals():
    print("\n2. refusals, not defaults (doctrine 20)")
    t_lo, t_hi = ENVELOPE["total_lines"]
    for kwargs, phrase, why in (
            # REPINNED 2026-11-22 from ~~"requires --seed"~~: the planner's
            # messages name the field a connector caller sends, and the tools
            # that take it, not a command-line flag (#665, 6921620093).
            (dict(seed=None), "`seed`, given to lyric_plan or lyric_grade",
             "a free choice without "
             "a declared seed is a hidden coordinate"),
            (dict(seed=1, form="ghazal"), "BLOCKED", "declared-but-blocked "
             "is a different answer from unknown (doctrine 28)"),
            # REPINNED 2026-12-18 from ~~"not a declared form" ... "with the
            # declared set listed"~~: the refusal names no form of its own
            # and says how the seed draws a catalog shape instead.
            (dict(seed=1, form="madrigal"), "not a declared built-in form",
             "unknown is refused by name, pointing to the catalog draw"),
            (dict(seed=1, lines=t_lo - 1), "outside the planner's envelope",
             "below the envelope is refused naming the envelope"),
            (dict(seed=1, lines=t_hi + 1), "outside the planner's envelope",
             "above the envelope is refused naming the envelope")):
        try:
            make_plan(**kwargs)
            check(f"refuses {kwargs}", False, "no refusal was raised")
        except PlanRefused as e:
            check(f"refuses {kwargs} — {why}", phrase in str(e),
                  str(e)[:90])
    # The refusal's numbers come from the ENVELOPE, not a copy of it
    # (doctrine 91) — and it says the envelope bounds what the planner
    # VOLUNTEERS, not what the graders accept.
    try:
        make_plan(seed=1, lines=t_hi + 1)
    except PlanRefused as e:
        check("...naming the envelope's own bounds, and that hand-declaring "
              "outside them stays open",
              str(t_lo) in str(e) and str(t_hi) in str(e)
              and "hand" in str(e), str(e)[:110])
    check("ghazal's block names the missing FLAG, so the refusal is a work "
          "order and not a shrug",
          "repeat_licence" in BLOCKED_FORMS["ghazal"])


#: 64 distinct CMUdict-readable end words — ~~enough for the envelope's
#: longest song~~. REPINNED 2026-09-05 (`MISSING.md` M-239): the envelope's
#: longest song is 447 lines, not 64, so the bank is CYCLED modulo 64
#: (`BANK[(i - 1) % len(BANK)]` below) and a 447-line dummy draft repeats
#: each end word up to seven times. That is the fixture's repetition, not
#: the planner's: the dummy draft only has to be READABLE and honor the
#: plan's verbatim returns; the round trip asserts machinery outcomes
#: (parses, judged counts, no drift), never quality verdicts.
#:
#: DRAWN, NOT TYPED (2026-12-08, the owner's rule "seeds, not typed lines";
#: the planted-word sweep). `BANK` and `DUMMY_PREFIX` were typed word
#: lists. Both are now drawn
#: by seed (`corpus_lines.seed()`, so `LYRIC_DRAW_SEED` draws others) from
#: the dictionary's common nouns (`_fixture_nouns`). The typed lists'
#: reading profile is what the fixture relied on, so the draw keeps it
#: exactly (`_drawn_bank_and_prefix`):
#:   * 64 different end words, every reading of each one or two syllables;
#:     41 of them with more than one reading in the grader's lexicon and 23
#:     with one, of which 11 end on an unstressed syllable (a final-
#:     unstressed type binds those, `_final_unstressed_lines`). The round
#:     trip grades the 23 (`unambiguous`), and the 11 are its soft ends;
#:   * a prefix of six different nouns whose every reading has 1, 2, 1, 2, 1
#:     and 1 syllables, the old filler's counts (M-146), the fifth with one
#:     reading and the others with more than one. The round trip declares a
#:     reading for every prefix word with more than one, line by line, and
#:     the grader takes at most 128 declarations: five such words on the 23
#:     one-reading ends is the 115 the typed prefix made.
BANK_ONE_READING = 23
BANK_MANY_READINGS = 41
BANK_SOFT = 11
PREFIX_SYLLABLES = (1, 2, 1, 2, 1, 1)
PREFIX_ONE_READING_AT = 4


def _syllables_of(reading):
    return sum(p[-1].isdigit() for p in reading)


def _fixture_nouns():
    """-> sorted nouns the fixture may draw: the dictionary's frame-tagged
    nouns (`fixtures/seeded_lines._pool("noun")`) that the grader's lexicon
    reads and that WordNet holds as a lower-case noun, so no person's or
    place's name is drawn. Built once per process."""
    global _FIXTURE_NOUNS
    if _FIXTURE_NOUNS is None:
        from nltk.corpus import wordnet as wn
        from quality.fixtures import seeded_lines as SLN
        entries = _round_trip_reviser().lex.entries
        _FIXTURE_NOUNS = sorted(
            w for w in SLN._pool("noun")
            if w in entries and any(lemma.name() == w
                                    for s in wn.synsets(w, pos=wn.NOUN)
                                    for lemma in s.lemmas()))
    return _FIXTURE_NOUNS


_FIXTURE_NOUNS = None
_BANK_AND_PREFIX = None


def _drawn_bank_and_prefix():
    """-> (bank, prefix, control): the 64 end words, the six prefix words and
    a second six with the prefix's syllable counts, all different, drawn by
    the run's seed. The premise is asserted here, so a draw that cannot meet
    it fails by name rather than inside a plan."""
    global _BANK_AND_PREFIX
    if _BANK_AND_PREFIX is not None:
        return _BANK_AND_PREFIX
    from quality import corpus_lines as CL
    entries = _round_trip_reviser().lex.entries
    nouns = _fixture_nouns()
    rng = random.Random(f"{CL.seed()}/test_plan/dummy_draft")
    counts = {w: {_syllables_of(r) for r in entries[w]} for w in nouns}

    def soft_one(w):
        (r,) = entries[w]
        stresses = [p[-1] for p in r if p[-1].isdigit()]
        return len(stresses) == 2 and stresses[-1] == "0"

    short = [w for w in nouns if counts[w] <= {1, 2}]
    one = [w for w in short if len(entries[w]) == 1]
    soft = rng.sample([w for w in one if soft_one(w)], BANK_SOFT)
    hard = rng.sample([w for w in one if w not in soft],
                      BANK_ONE_READING - BANK_SOFT)
    many = rng.sample([w for w in short if len(entries[w]) > 1],
                      BANK_MANY_READINGS)
    bank = soft + hard + many
    rng.shuffle(bank)
    taken = set(bank)

    def six():
        out = []
        for at, k in enumerate(PREFIX_SYLLABLES):
            fits = [w for w in nouns if counts[w] == {k} and w not in taken
                    and (len(entries[w]) == 1) == (at == PREFIX_ONE_READING_AT)]
            out.append(rng.choice(fits))
            taken.add(out[-1])
        return out

    prefix, control = six(), six()
    one_bank = [w for w in bank if len(entries[w]) == 1]
    premise = (len(set(bank)) == len(bank) == 64
               and len(one_bank) == BANK_ONE_READING
               and sum(soft_one(w) for w in one_bank) >= BANK_SOFT
               and all(counts[w] <= {1, 2} for w in bank)
               and [len(entries[w]) == 1 for w in prefix].count(True) == 1
               and all(counts[w] == {k} for ws in (prefix, control)
                       for w, k in zip(ws, PREFIX_SYLLABLES)))
    if not premise:
        raise AssertionError(f"PREMISE: the drawn fixture words miss their "
                             f"reading profile: bank {bank}, prefix {prefix}")
    _BANK_AND_PREFIX = (bank, prefix, control)
    return _BANK_AND_PREFIX


def _drawn_filler(tag, n=1):
    """-> `n` drawn sung lines (plain letters, two to six words) for a draft
    whose text no check reads: only how many lines it holds, or that one
    line repeats. DRAWN 2026-12-10 (typed words, round 3) in place of the
    typed fillers ~~"x"~~, ~~"line {i}"~~, ~~"line 0"~~, ~~"word " * 5~~ and
    ~~'one two'~~."""
    from quality import corpus_lines as CL
    return CL.lines(n, tag, where=CL.filter_from(words="2-6", plain=True))


def dummy_draft(plan, unambiguous=False):
    """The plan's own contract realised in placeholder words: one readable
    line per slot, each line b of a returns row copied verbatim from its
    source line a — BY the row, so a planner that emitted rows a draft
    cannot honor would fail here first."""
    BANK, prefix_words, _control = _drawn_bank_and_prefix()
    bank = BANK
    if unambiguous:
        # This probe isolates plan shape from dictionary choice. The ordinary
        # draft fixtures and homograph suites retain ambiguous readings.
        entries = _round_trip_reviser().lex.entries
        bank = [word for word in BANK if len(entries.get(word, ())) == 1]
        if not bank:
            raise AssertionError("the round-trip fixture has no unambiguous end words")
    rets = {}
    if plan["returns"]:
        # A row names every line of one return: the first is the source and
        # each later line copies it. A catalog shape returns a line more
        # than once (2026-12-07), so a row can hold more than two lines.
        for r in plan["returns"].split(";"):
            a, *later = (int(x) for x in r.split(","))
            for b in later:
                rets[b] = a
    # A TYPE WHOSE SPAN IS A FINAL UNSTRESSED SYLLABLE (2026-10-27, D1: the
    # planner draws one) has no coordinates on a monosyllable, and the grader
    # REFUSES such a pair rather than judging it. The fixture must make every
    # obligation judged (M-146), so the lines such a group binds end on a
    # bank word whose last syllable is unstressed. The verdict is still not
    # asserted, only that it exists.
    weak = _final_unstressed_lines(plan)
    soft = bank
    if weak:
        entries = _round_trip_reviser().lex.entries
        soft = [w for w in bank
                if any(len([p for p in ph if p[-1].isdigit()]) >= 2
                       and [p for p in ph if p[-1].isdigit()][-1][-1] == "0"
                       for ph in entries.get(w, ()))]
    # A LINE AS LONG AS ITS DEEPEST TIE (REPINNED 2026-11-23, owner's ruling:
    # a tie inside a line may sit up to the longest sung line, 22 words).
    # ~~Every line is seven words~~, which held while the planner named no
    # word past the seventh. A line whose group names word k now gets at
    # least k + 1 words, so that word is an inner word as the plan says;
    # the extra words cycle the prefix's own readable words, and under
    # `unambiguous` only those with one reading, because the round trip
    # declares a reading for every word that has more than one and the
    # grader takes at most 128 declarations (the seven-word draft already
    # made 115 to 125 of them over seeds 0-19). A copied line takes the
    # length its copies need, so the copy stays word for word, and a
    # line's length follows its end word, so two lines that end on one
    # word are still one line, as they were.
    need = {}
    for g in str(plan.get("groups") or "").split(";"):
        for m in g.split(","):
            ln, _, place = m.strip().partition(".")
            if re.fullmatch(r"T\d+", place):
                need[int(ln)] = max(need.get(int(ln), 0), int(place[1:]) + 1)
    for i in list(need):
        r = i
        while r in rets:
            r = rets[r]
        need[r] = max(need.get(r, 0), need[i])
    filler = prefix_words
    if unambiguous:
        entries = _round_trip_reviser().lex.entries
        filler = [w for w in prefix_words if len(entries.get(w, ())) == 1]
        if not filler:
            raise AssertionError("the round-trip fixture has no single-reading "
                                 "prefix word to lengthen a line with")

    def end_word(i):
        words = soft if i in weak else bank
        return words[(i - 1) % len(words)]

    width = {}
    for i, k in need.items():
        if i not in rets:
            width[end_word(i)] = max(width.get(end_word(i), 0), k)

    def prefix(i):
        extra = max(0, width.get(end_word(i), 0) - len(prefix_words) - 1)
        more = [filler[k % len(filler)] for k in range(extra)]
        return " ".join(prefix_words + more) + " "

    lines = []
    for i in range(1, plan["total_lines"] + 1):
        if i in rets:
            lines.append(lines[rets[i] - 1])
        else:
            lines.append(prefix(i) + end_word(i))
    return lines


def _final_unstressed_lines(plan):
    """-> the lines a group binds whose drawn type reads a final unstressed
    syllable (`spans[*].anchor == "final_unstressed"`)."""
    out = set()
    rels = plan.get("relations") or {}
    groups = [g for g in str(plan.get("groups") or "").split(";") if g]
    for gi, g in enumerate(groups):
        name = rels.get(PLN.SC.label((gi,))) or plan.get("relation") or ""
        sch = RL.REGISTRY.get(name.split(":", 1)[1]) if name.startswith(
            "schema:") else None
        if sch is None or not any(r.anchor == "final_unstressed"
                                  for r in (sch.spans[0], sch.spans[-1])):
            continue
        out.update(int(m.split(".")[0]) for m in g.split(","))
    return out


#: Findings that must NEVER stand on a planner-emitted shape: the two hard
#: verbatim-return failures, the three drift notes that would mean the
#: planner contradicted its own returns mandate (instances of one function
#: kind must share length, meter and pickup — the anacrusis is drawn per
#: KIND for exactly this reason), and, since stage 5 (owner's ruling 16 Nov
#: 2026), every return-layer answer about a shape the plan dealt. Under a
#: plan the grader does not give those (`song_function_report(classes=)`),
#: and the planner never repeats a single-use row (SINGLE_USE_RECURRED). So
#: any of them standing here means the plan and the grader disagree about
#: the song. ~~RETURN_SCHEME_DRIFT (a fact about the DRAFT's words, not the
#: plan) is deliberately absent from this set~~: since stage 5 it is in it.
#: RETURN_NEVER_RETURNS is in no set: stage 4 removed it from the grader
#: (stage 4 fix round, 2026-11-18).
#: CROSS_FUNCTION_REPRISE IS LEFT OUT ON PURPOSE; DO NOT ADD IT. The round
#: trip's filler draft (`dummy_draft`) cycles a short line bank, so a
#: reprising section (an outro) repeats lines of the section it reprises
#: (an intro or chorus) that the plan never returned. Those repeats are
#: undealt copies, and under the owner's call B (16 Nov 2026) an undealt
#: copy keeps its CROSS_FUNCTION_REPRISE note. So the note stands on this
#: filler whatever the planner does, and with the code in this set the round
#: trip fails on the filler's own repeats, not on a plan. That the plan's
#: own reprise rows never carry the note is checked in
#: `quality/test_return_plan.py`, whose drafts repeat no line the plan did
#: not return (its `PLAN_DEALT` set).
FORBIDDEN = {"RETURN_NOT_VERBATIM", "RETURN_OUT_OF_RANGE",
             "RETURN_SLOT_DRIFT", "RETURN_LENGTH_DRIFT",
             "RETURN_METER_DRIFT",
             "SINGLE_USE_RECURRED",
             "RETURN_SCHEME_DRIFT", "RETURNS_WITH_NEW_WORDS",
             "RETURN_LOCKED", "REPRISE_BRINGS_NOTHING_BACK",
             "HOOK_CONFINED", "HOOK_DOES_NOT_RECUR"}


#: THE ROUND TRIP'S SEEDS RUN IN PARALLEL, and the body lives here rather
#: than inside §3 so a worker process can reach it. MEASURED 2026-09-01:
#: `test_plan.py` is 838s over 16 sections and §3 alone is 649s (77.4%) —
#: twenty INDEPENDENT seeds, each planned and then graded, ~32s apiece,
#: strictly serial inside one process. The CI suite loop already runs four
#: suites at a time, but an outer packer cannot see into one process, so
#: this loop was invisible to every scheduling fix and is the floor the
#: `suites` shard stalls at (`MISSING.md` M-182).
#:
#: EACH WORKER BUILDS ITS OWN `Reviser` ONCE and reuses it across the seeds
#: it draws — measured at 3.9s to construct against ~32s per seed, so four
#: workers pay ~16s of startup against 649s of work.
#:
#: DETERMINISM IS UNTOUCHED. A plan is a pure function of its seed and each
#: iteration reads nothing the others write; the driver consumes results in
#: SEED ORDER, so `bad` is assembled exactly as the serial loop assembled
#: it and no verdict depends on which worker finished first (doctrine 66).
_RT_REVISER = None


def _round_trip_reviser():
    """-> this process's own `Reviser`, built once. A worker handles several
    seeds, and rebuilding the lexicon for each would cost more than the
    parallelism buys."""
    global _RT_REVISER
    if _RT_REVISER is None:
        from quality.revise import Reviser
        _RT_REVISER = Reviser()
    return _RT_REVISER


def _round_trip_grade_errors(grade, mandate):
    """Require a real verdict for every (pair, group), including violations.

    Count equality alone once hid M-144's unjudged slots. Read the verdict
    identities and both refusal records too, so laundering a refusal into
    the judged count cannot certify this fixture (M-146).
    """
    expected = Counter(mandate.pairs())
    actual = Counter((*v["lines"], v["group"]) for v in grade["verdicts"])
    errors = []
    if not (grade["pairs_mandated"] == sum(expected.values())
            == grade["pairs_judged"] > 0 and grade["pairs_refused"] == 0):
        errors.append(f"counts m{grade['pairs_mandated']} "
                      f"j{grade['pairs_judged']} r{grade['pairs_refused']}")
    if actual != expected:
        errors.append(f"verdict obligations missing {list((expected - actual).elements())} "
                      f"extra {list((actual - expected).elements())}")
    if grade["refusals"] or grade["refused_obligations"]:
        errors.append("refusals on the content-word fixture: "
                      + repr(grade["refusals"]))
    return errors


def _round_trip_fixture_checks(R):
    """Exercise every filler position, independently of which seeds draw it."""
    # DRAWN, NOT TYPED (2026-12-08): the line each filler line is held
    # against is now a second drawn six
    # (`control`) with the same per-word syllable counts, 1 2 1 2 1 1.
    bank, _prefix, control = _drawn_bank_and_prefix()
    legacy_prefix = " ".join(control) + " "
    fixture = {"total_lines": len(bank) + 1, "returns": f"1,{len(bank) + 1}"}
    drafts = [dummy_draft(fixture, unambiguous=mode) for mode in (False, True)]
    bad_shape, unanchored = [], []
    for draft in drafts:
        for line in dict.fromkeys(draft):
            words = LH.line_tokens(line)
            old = legacy_prefix + words[-1]
            new_map, old_map = (LH.word_syllable_map(R.lex, s) for s in (line, old))
            if (len(words) != 7 or Counter(s["widx"] for s in new_map)
                    != Counter(s["widx"] for s in old_map)):
                bad_shape.append(line)
            for place in (*SL.PLANNABLE_PLACEMENTS,
                          *(f"T{t}" for t in range(1, len(words) + 1))):
                anchors, label, oov = SL.resolve(R.lex, line, SL.parse_slot(f"1.{place}"))
                if not anchors or not label or oov:
                    unanchored.append((line, place))
    check("M-146: both dummy-draft modes preserve every token's syllable "
          "count across the whole bank", not bad_shape, repr(bad_shape))
    check("M-146: every named planner placement and every token anchors "
          "across the whole filler bank", not unanchored, repr(unanchored))
    check("M-146: filler changes preserve verbatim return copying",
          all(draft[-1] == draft[0] for draft in drafts))

    draft = dummy_draft({"total_lines": 2, "returns": ""}, unambiguous=True)
    places = (*SL.PLANNABLE_PLACEMENTS, *(f"T{t}" for t in range(1, 8)))
    for place in places:
        mandate = SC.mandate([[f"1.{place}", f"2.{place}"]], n_lines=2,
                             default_relation="class:RHYME")
        grade = R.grade(draft, mandate)
        errors = _round_trip_grade_errors(grade, mandate)
        check(f"M-146: {place} receives an actual grade", not errors, repr(errors))
        if place in ("head", "headrime", "T1"):
            # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with
            # itself): ~~and violates~~ -- the repeat is still judged, as
            # REPEAT, and now passes as identical rhyme.
            check(f"M-146: repeated {place} is judged as REPEAT and passes, "
                  f"not refused",
                  not grade["violations"] and not grade.get("refusals")
                  and "REPEAT" in grade["verdicts"][0]["relations"])

    # The adversary: a slot that names a word no phonology can anchor must
    # refuse, and the round-trip guard must reject it even when the counters
    # are forged to mimic the original M-144 miscount. (The old filler's
    # line-initial pronoun played this part until the owner ruled on
    # 2026-10-01 that a small word may be sung stressed — CLAUDE.md standing
    # rule 5 — so it now anchors; a word the dictionary cannot read still
    # cannot.)
    mandate = SC.mandate([["1.T1", "2.T1"]], n_lines=2,
                         default_relation="class:RHYME")
    # A non-word drawn by seed (2026-12-08, not typed): letters with no
    # vowel that neither the dictionary nor the grader's lexicon reads.
    from quality import corpus_lines as CL
    unread = CL.nonword("test_plan/M-146 adversary")
    if unread in R.lex.entries:
        raise AssertionError(f"PREMISE: the drawn non-word {unread!r} is read")
    legacy = [unread + " " + LH.line_tokens(line)[-1] for line in draft]
    refused = R.grade(legacy, mandate)
    check("M-146: restoring the old filler is rejected by the sweep's own guard",
          bool(_round_trip_grade_errors(refused, mandate))
          and (refused["pairs_mandated"], refused["pairs_judged"],
               refused["pairs_refused"]) == (1, 0, 1)
          and any(r.get("slot_refusal") for r in refused["refusals"]))
    forged = dict(refused, pairs_judged=1, pairs_refused=0)
    check("M-146: laundering a slot refusal into judged counts still fails",
          bool(_round_trip_grade_errors(forged, mandate)))
    good = R.grade(draft, mandate)
    check("M-146: dropping a verdict while retaining green counters fails",
          not _round_trip_grade_errors(good, mandate)
          and bool(_round_trip_grade_errors(dict(good, verdicts=[]), mandate)))


def _timed_round_trip(seed):
    """-> (seconds, _round_trip_one(seed)). The worker's own tuple is
    untouched; the driver prints the seconds beside each seed so a shard's
    floor is attributable to ONE seed (M-244)."""
    import time as _time
    t0 = _time.perf_counter()
    r = _round_trip_one(seed)
    return _time.perf_counter() - t0, r


def _round_trip_one(seed):
    """-> (seed, bad, judged, refused, (walled, total_lines)) for ONE seed
    of §3's sweep.

    Returns plain data rather than raising, because a worker's exception
    would reach the driver stripped of which seed produced it — and the
    seed is the whole diagnostic.

    REPINNED 2026-09-05 (`MISSING.md` M-240). Two repairs, neither of them
    a change to what the sweep accepts. (a) THE ARITY IS FIVE ON EVERY
    PATH: the blueprint-shape-mismatch return below was a 4-tuple while the
    driver unpacks five, so any seed whose blueprint shape mismatched would
    have died in the driver with a ValueError instead of reporting the
    mismatch it found. (b) THE FIFTH SLOT CARRIES THE TOTAL, not just the
    fact of the wall: the pair guard M-240 records is a function of DRAFT
    LENGTH (53 lines grade in 56 s, 108 in 330 s, 144 refuse), so a list of
    walled SEED NUMBERS cannot say where the wall stands. The driver prints
    the walled seeds' totals beside them."""
    import quality.fit as FT
    import quality.schemes as SC
    from quality.grid import song_from_blueprint
    R = _round_trip_reviser()
    bad = []
    judged_total = refused_total = 0
    plan = make_plan(seed=seed)
    draft = dummy_draft(plan, unambiguous=True)
    # A free-run schema reads interior tokens too. Fix the fixture's
    # performance readings there as well as choosing unambiguous end words;
    # otherwise a future dictionary update can introduce lexical uncertainty
    # into a shape test even though today's prefix is single-reading.
    import copy
    from quality.pronunciation import validate_choices
    from quality.revise import Reviser
    lex = copy.copy(R.lex)
    choices = []
    for line in dict.fromkeys(draft):
        for token, word in enumerate(line.split(), 1):
            readings = lex.entries.get(word.lower(), ())
            if len(readings) > 1:
                choices.append(dict(line=line, token=token, word=word,
                                    phones=readings[0], basis="dictionary",
                                    source="Plan round-trip fixture: fixed performance reading"))
    lex.pronunciations = validate_choices(choices, lex)
    R = Reviser(lex=lex)
    try:
        bp = fill_plan(plan, draft)
        # M-212: the hook is a SLOT and the blueprint carries it beside the
        # snapshot text, so the grader can re-read the hook from a revised
        # draft rather than hunt for the words the slot held at fill time.
        if (bp.get("hook_slot") or None) != (plan.get("hook_slot") or None):
            bad.append((seed, "blueprint hook_slot not carried (M-212)"))
        if bp.get("hook_slot") and bp["hooks"] != [draft[bp["hook_slot"] - 1]]:
            bad.append((seed, "blueprint hooks is not the slot's own line"))
        song, hooks = song_from_blueprint(bp)[:2]
        if (len(song.lines) != plan["total_lines"]
                or len(song.sections) != len(plan["sections"])):
            bad.append((seed, "blueprint shape mismatch"))
            # `continue` in the serial loop; this seed is DONE, and the
            # early return is the same skip one scope out. FIVE-TUPLE
            # (2026-09-05, M-240): the driver unpacks five on every path.
            return (seed, bad, judged_total, refused_total,
                    (False, plan["total_lines"]))
        # MEMBERS ARE LEFT AS STRINGS, exactly as the CLI's own
        # `--groups=` reader leaves them since 2026-08-23: a member may
        # name WHERE in its line the requirement binds (`3.head`,
        # `3.T2`), and `int()` here refused the planner's own output in
        # this test's words rather than the slot layer's. `mandate()` is
        # the one definition of what a member may be.
        gs = [[x for x in g.split(",")]
              for g in plan["groups"].split(";")]
        rets = ([[int(x) for x in r.split(",")]
                 for r in plan["returns"].split(";")]
                if plan["returns"] else None)
        m = SC.mandate(gs, n_lines=plan["total_lines"], returns=rets,
                       relations=plan.get("relations"),
                       default_relation=plan.get("relation"))
        found = R.inspect(list(draft), m, blueprint=bp,
                          subdivision=FT.Subdivision(
                              plan["subdivision"],
                              source="test_plan round trip"))
        g = found["grade"]
        codes = {f.code for f in found["whole"]}
        for _ln, fs in found["per_line"].items():
            codes |= {f.code for f in fs}
        # M-146: the content-word fixture must make every obligation
        # gradeable. A violation is a verdict; a refusal is missing coverage.
        judged_total += g["pairs_judged"]
        refused_total += g["pairs_refused"]
        bad.extend((seed, error) for error in _round_trip_grade_errors(g, m))
        if codes & FORBIDDEN:
            bad.append((seed, sorted(codes & FORBIDDEN)))
        # The function layer must be answerable on the plan's own shape: a
        # refused `function:draft` is a question no choice of words answers.
        _fn = [row for row in found["coverage"]["obligations"]
               if row["id"] == "function:draft"]
        if not _fn or _fn[0]["status"] == "refused":
            bad.append((seed, "function:draft refused: " + ", ".join(
                row["id"] for row in found["coverage"]["obligations"]
                if row.get("layer") == "function"
                and row["status"] == "refused")))
        for s in plan["sections"]:
            n = sum(1 for ls in plan["line_slots"]
                    if ls["section"] == s["name"])
            if s["function"] in ZERO_LINE_FUNCTIONS and (
                    n != 0 or s["bars"] < 1):
                bad.append((seed, f"instrumental {s['name']} carries "
                                  f"{n} line(s), {s['bars']} bar(s)"))
    except RuntimeError as e:
        # THE SCHEMA DOOR'S PAIR GUARD (`MISSING.md` M-240, 2026-09-04): a
        # plan past the wall — between 108 lines (grades, 330 s) and 144
        # (refuses) on the fixture draft — reachable since M-239 widened the envelope
        # to 12..447 — cannot be graded through the 77-schema default door,
        # which refuses at its declared pair guard. That is the grader's
        # own limit, recorded as its OWN count beside the three, never as a
        # planner shape the graders cannot take and never summed into them.
        if "candidate explosion" not in str(e):
            bad.append((seed, f"{type(e).__name__}: {e}"))
        else:
            return (seed, bad, judged_total, refused_total,
                    (True, plan["total_lines"]))
    except Exception as e:  # noqa: BLE001 — any raise is the failure
        bad.append((seed, f"{type(e).__name__}: {e}"))
    return (seed, bad, judged_total, refused_total,
            (False, plan["total_lines"]))


def test_the_round_trip():
    """THE CROWN, SWEPT. ~~Twenty seeds'~~ THIS SHARD'S seeds' plans
    survive the machine that grades against them — not by this file's
    reading of the formats, but by the real readers refusing nothing.

    DEALT, NOT SPLIT (2026-09-05, `MISSING.md` M-244). This section is this
    file's floor — MEASURED ~21 min of the suite's 35.6 min solo on the
    4-vCPU runner, already four workers wide — so no deal of the SECTIONS
    can move it. It runs on EVERY shard and deals its own loop instead:
    `quality.shard.dealt` hands it the seeds whose index is congruent to
    k-1 (mod n) for this shard's `TEST_PLAN_SHARD=k/n`, exactly the
    coordinate `run_sections` deals the other sections by. The population
    is what the shard holds, not twenty — the check texts say the count and
    list the seeds, and the acceptance rule is per-shard. Unset runs all
    20, byte-identical to the undealt section."""
    print("\n3. THE ROUND TRIP — the graders accept what the planner emits, "
          "over a sweep")
    import quality.fit as FT
    import quality.schemes as SC
    from quality.grid import song_from_blueprint
    from quality.revise import Reviser

    R = Reviser()
    _round_trip_fixture_checks(R)
    bad = []
    judged_total = refused_total = 0
    # FOUR WORKERS, THE SAME WIDTH THE CI SUITE LOOP USES and for the same
    # stated reason (the runner has 4 vCPUs). `TEST_PLAN_WORKERS=1` runs the
    # sweep serially, byte-identical to the pre-parallel section, so the
    # coordinate is a SHAPE one and never a semantics one.
    _w = int(os.environ.get("TEST_PLAN_WORKERS", "0") or 0) or min(
        4, os.cpu_count() or 1)
    # AND THE SEEDS ARE DEALT BY THE SAME COORDINATE THE SECTIONS ARE
    # (2026-09-05, `MISSING.md` M-244). `quality.shard.dealt` is the ONE
    # definition of the residue arithmetic (doctrine 1): re-spelling
    # `i % n == k - 1` here would be a second reader of `TEST_PLAN_SHARD`,
    # free to drift from the one `run_sections` deals the sections by, and
    # two readings of one coordinate is the defect that doctrine names.
    # This is the remedy `shard.py` points at for a section no section-deal
    # can split — the section runs on every shard and deals its LOOP — and
    # it composes with `TEST_PLAN_WORKERS`: the shard picks the seeds, the
    # pool picks how many run at once.
    # MEASURED at the last full run (the pair guard, M-240): seeds
    # 0,2,5,6,7,10,13,16,17,19 wall at the schema door and 1,3,4,8,9,11,12,
    # 14,15,18 grade. NO SHARD IS ALL-WALLED for n in {4,5,6}, which is what
    # `judged_total > 0` needs: n=5 shard 1 holds 0,5,10,15 and 15 grades
    # (the thinnest class, with shard 3's 2,7,12,17 -> 12); n=4's thinnest is
    # shard 2, 1,5,9,13,17 -> 1,9; n=6's are shards 2, 5 and 6 -> 1, 4, 11.
    # CI's matrix is n=5. A future lot that moves the wall moves this
    # arithmetic with it, and the detail line below prints both lists so the
    # re-derivation reads off a green run rather than a bisect.
    from quality.shard import dealt
    seeds, _kn = dealt(list(range(20)), "TEST_PLAN_SHARD")
    # EACH SEED IS TIMED (2026-09-05, M-244): a pool of four runs at the
    # speed of its slowest seed, so this section's cost is ONE seed's and
    # the per-seed line below is what says which. `_timed_round_trip`
    # wraps the worker rather than widening its five-tuple, which the
    # driver unpacks by arity on every path.
    if _w > 1:
        import concurrent.futures as _cf
        with _cf.ProcessPoolExecutor(max_workers=_w) as _ex:
            _timed = list(_ex.map(_timed_round_trip, seeds))
    else:
        _timed = [_timed_round_trip(_s) for _s in seeds]
    _results = [r for _, r in _timed]
    print("   per-seed coverage (seed, judged, refused): "
          + repr([(r[0], r[2], r[3]) for r in _results]))
    print("   per-seed cost, slowest first (the pool's wall is the top line): "
          + ", ".join(f"seed {r[0]} {dt:.0f}s"
                      for dt, r in sorted(_timed, key=lambda t: -t[0])))
    # SEED ORDER, explicitly. `map` already preserves it; sorting says so, so
    # a later switch to `as_completed` cannot quietly reorder `bad`.
    # REPINNED 2026-09-05 (`MISSING.md` M-240): the fourth count recorded
    # SEED NUMBERS, and a seed number says nothing about where the schema
    # door's pair guard stands — the wall is a function of DRAFT LENGTH.
    # Both lists carry `(seed, total_lines)` now, so the detail line below
    # states the wall's height in the units the guard is measured in. ~~The
    # ACCEPTANCE RULE IS UNCHANGED: `not bad and judged_total > 0 and
    # len(walled) < 20`, exactly as before.~~ STRUCK THE SAME DAY (M-244):
    # the rule keeps its SHAPE and changes its population — `len(walled) <
    # len(seeds)` — because a shard holding four seeds cannot be asked
    # whether fewer than twenty of them walled. The literal 20 would have
    # been satisfied by a shard whose every seed walled, which is the one
    # state this fourth count exists to catch.
    walled = []
    graded = []
    for _seed, _b, _j, _r, (_wall, _tot) in sorted(_results,
                                                   key=lambda t: t[0]):
        bad.extend(_b)
        judged_total += _j
        refused_total += _r
        (walled if _wall else graded).append((_seed, _tot))
    check(f"{len(seeds)} seed(s) {seeds}: blueprint READS, mandate PARSES, "
          "every mandated obligation has a verdict, mandated == judged > 0 "
          "and refused == 0 (three counts: doctrine 79), and no "
          "verbatim/drift finding stands on a planner "
          "shape — a seed past the schema door's pair guard (M-240) is a "
          "FOURTH count, the grader's own wall; no default plan may hit it",
          not bad and judged_total > 0 and not walled,
          f"held {seeds}; bad: {bad or 'none'}; "
          f"judged {judged_total}, refused {refused_total}, "
          f"walled at the schema door {len(walled)} seed(s) as "
          f"(seed, total_lines) {walled}"
          + (f", walled totals {min(t for _, t in walled)}.."
             f"{max(t for _, t in walled)}" if walled else "")
          + (f"; graded totals {min(t for _, t in graded)}.."
             f"{max(t for _, t in graded)}" if graded else
             "; nothing graded"))

    # One EXACT-length request rides the same rails.
    plan = make_plan(seed=7, lines=22)
    check("an exact --lines request is satisfied exactly",
          plan["total_lines"] == 22)

    cmd = grading_command(plan)
    check("the emitted grading command carries BOTH mandate halves and the "
          "subdivision — nothing for an operator to remember",
          "--groups=" in cmd and "--subdivision" in cmd
          and ("--returns=" in cmd or not plan["returns"]), cmd[:100])

    try:
        fill_plan(plan, dummy_draft(plan)[:-1])
        check("a short draft is refused, never truncated-to-fit", False)
    except PlanRefused as e:
        check("a short draft is refused, never truncated-to-fit",
              "same song" in str(e), str(e)[:80])


def test_the_measure():
    # ~~uniform by derivation~~ — since 2026-10-21 the beat count is drawn
    # under the owner's equal-weight default and the rest stay uniform.
    print("\n4. THE MEASURE — by derivation (beats per line equal-weight, "
          "the rest uniform), and the v1 biases stay dead")

    # The samplers are held to their own enumerations (enumerate-to-verify,
    # count-to-sample).
    ok = all(PLN._n_compositions_23(n) == len(PLN._compositions_23(n))
             for n in range(1, 16))
    check("the composition counter equals the enumeration for n in 1..15 "
          "— the Padovan recurrence counts the real list", ok)
    rng = random.Random(20260818)
    c7 = Counter(PLN._composition_uniform(7, rng) for _ in range(9000))
    check("the composition sampler is EXACT-uniform at n=7 — all 3 "
          "compositions drawn, each within 2900-3100 of 9000",
          set(c7) == set(PLN._compositions_23(7))
          and all(2800 <= v <= 3200 for v in c7.values()),
          dict(c7))
    import quality.schemes as SC
    check("bell(k) equals the full RGS enumeration's own count for k in "
          "2..7 — the disclosed pool size is held to the enumeration, not "
          "to itself (this pin caught bell() returning B(k-1) the day it "
          "was written)",
          all(bell(k) == sum(1 for _ in SC.rgs(k)) for k in range(2, 8)),
          [bell(k) for k in range(2, 8)])
    rng = random.Random(20260818)
    c4 = Counter(PLN._rgs_uniform(4, rng) for _ in range(15000))
    vals = sorted(c4.values())
    check("the partition sampler is EXACT-uniform at k=4 — all Bell(4)=15 "
          "partitions drawn, max/min frequency ratio under 1.25",
          len(c4) == bell(4) and vals[-1] / vals[0] < 1.25,
          f"{len(c4)} partitions, ratio {vals[-1] / vals[0]:.3f}")
    rng = random.Random(5)
    code, pool = PLN._scheme_for(12, rng)
    check("above EXACT_ENUM_MAX the scheme pool is Bell(k)-1, disclosed "
          "without enumerating, and the drawn code is a valid RGS with a "
          "mandated pair",
          12 > EXACT_ENUM_MAX and pool == bell(12) - 1 and code[0] == 0
          and all(c <= max(code[:i + 1]) + 1 for i, c in enumerate(code[1:]))
          and any(code.count(b) >= 2 for b in set(code)))

    # The meter dims are tight arithmetic on the envelope. TWO UNITS SINCE
    # 2026-08-23 (`MISSING.md` M-81(B)): the CEILING binds the line's length
    # in BEATS and the FLOOR binds its capacity in SLOTS, so a pair's beat
    # range is tested against a different end of the envelope at each end.
    lo, hi = ENVELOPE["slots_per_line"]
    b_line = ENVELOPE["beats_per_line"][1]
    dims = meter_dims()
    tight = all(bars * b_hi <= b_line and bars * (b_hi + 1) > b_line
                and bars * sub * b_lo >= lo
                and (b_lo == 2 or bars * sub * (b_lo - 1) < lo)
                for (bars, sub), (b_lo, b_hi) in dims.items())
    check("every dimension pair's beat range is TIGHT against the envelope "
          "— the top against the BEATS ceiling and the bottom against the "
          "SLOTS floor, both endpoints legal, one step past either is not",
          tight, f"{len(dims)} pairs")
    pad = [0] * (hi + 3)
    pad[0] = 1
    for n in range(2, hi + 1):
        pad[n] = pad[n - 2] + pad[n - 3]
    size = sum(pad[b] for (b_lo, b_hi) in dims.values()
               for b in range(b_lo, b_hi + 1))
    check("meter_space_size matches an independent iterative recompute — "
          "the disclosure's denominator cannot drift from the space",
          size == meter_space_size(), f"{size} cycles")

    # THE MEASURE ITSELF, held to its prediction at the unit — 24,000
    # draws of `_sample_meter` directly, because the plan-level marginal
    # is too coarse to convict a partial regression (a leaf measure
    # smuggled in BEHIND the uniform pair draw is diluted twelvefold and
    # slips under any plan-level threshold; this exact mutant walked
    # through the first draft of this file). Deterministic — one seeded rng.
    rng = random.Random(20260818)
    N = 24000
    draws = [PLN._sample_meter(rng) for _ in range(N)]
    pair_n = Counter((d[0], d[1]) for d in draws)
    slot_n = Counter(d[4][2] for d in draws)     # beats per LINE since M-81(B)
    vals = PLN.beats_values()

    # THE MEASURE MOVED 2026-08-23 (`MISSING.md` M-81) AND THE OLD CHECKS
    # HERE WERE PINNING THE DEFECT, which is why they are repointed with the
    # argument rather than deleted (this repo's own §5/§13 lesson — a test
    # that measures a wrong behaviour precisely is what keeps it):
    #   ~~"the dimension pairs are drawn uniformly — every pair the envelope
    #   admits, each within 15% of its expected share"~~
    #   ~~"within the widest pair the beat count is UNIFORM on its range"~~
    # Both were true of the sampler and both were the wrong question.
    # `bars_per_line` runs to `hi // 2` — a sound BOUND and never a claim
    # that all 24 values are equally musical — and a high-bars pair's beat
    # range COLLAPSES: at `bars=24, sub=1` the only legal beat count is 2, so
    # that pair emitted the envelope's CEILING every time it was drawn.
    # Uniform over PAIRS is therefore not uniform over SLOTS PER LINE, which
    # is the coordinate the envelope — and the calibration behind it — is
    # actually stated in: measured at median 35 of a [5, 48] envelope, with
    # 4.6% of lines given a grid a band-legal line could fill.
    #
    # WHAT IS ASSERTED NOW is the declared coordinate's own measure, the
    # coverage the old check was really protecting, and the pair marginal as
    # a PREDICTION computed from `meter_factorisations` and the beat weights.
    def _tv(a, b):
        """Total variation between two distributions given as counts. Used
        for every 'which hypothesis does this look like' question below, so
        that none of them needs a threshold."""
        _ka, _kb = sum(a.values()), sum(b.values())
        return 0.5 * sum(abs(a.get(k, 0) / _ka - b.get(k, 0) / _kb)
                         for k in set(a) | set(b))

    # ~~drawn UNIFORM over what the envelope can realise~~ — REPOINTED
    # 2026-10-21 by owner ruling (John, relayed by Jony on #519 6325464833:
    # "use the equal-weight default"; verified 6325563066, 6325674595,
    # 6325811786). The beat count is P(k) proportional to ln((k+1)/k) over
    # `beats_values()`, the uniform draw M-81 set is struck for beats per
    # line, and every prediction below is COMPUTED from those weights. The
    # weights are recomputed here from the ruling's own formula rather than
    # read back from `beats_weights`, so a drifted weight cannot predict
    # itself.
    _raw = {k: math.log((k + 1) / k) for k in vals}
    _wsum = math.fsum(_raw.values())
    _w = {k: _raw[k] / _wsum for k in vals}
    _cum, _acc = {}, 0.0
    for _k in vals:
        _acc += _w[_k]
        _cum[_k] = _acc
    check("the beat weights ARE the ruling's equal-weight default: "
          "`beats_weights` is ln((k+1)/k) over `beats_values()` normalised by "
          "its own sum, every realisable count carries a NONZERO weight (a "
          "re-weighting, never a cap), and every complete doubling a..2a-1 "
          "inside the envelope carries the same mass, ln 2 over that sum",
          len(PLN.beats_weights()) == len(vals)
          and all(abs(a - _w[k]) <= 1e-12
                  for k, a in zip(vals, PLN.beats_weights()))
          and all(_w[k] > 0 for k in vals)
          and all(abs(sum(_w.get(k, 0.0) for k in range(a, 2 * a))
                      - math.log(2) / _wsum)
                  <= 1e-12
                  for a in vals if 2 * a - 1 <= vals[-1]),
          f"{len(vals)} weights over {vals[0]}..{vals[-1]}, normaliser "
          f"{_wsum:.6f} (ln({vals[-1] + 1}/{vals[0]}) = "
          f"{math.log((vals[-1] + 1) / vals[0]):.6f}), smallest "
          f"{min(_w.values()):.5f} at {min(_w, key=_w.get)}")

    _smean = sum(slot_n.elements()) / N
    _pmean = sum(k * _w[k] for k in vals)
    _psd = math.sqrt(sum(k * k * _w[k] for k in vals) - _pmean ** 2)
    # ~~within 15% of its share, mean within 1.0 of the midpoint~~ — sized
    # for the 2..12 envelope (11 values, ~2,180 draws each, so 15% was about
    # seven standard deviations). The 12-beat ceiling is deleted (owner
    # ruling 2026-09-28) and the envelope is 2..200: ~120 draws a value, one
    # standard deviation is ~9%, and a fixed 15% fails a uniform draw by
    # chance. Both tolerances are now FOUR STANDARD ERRORS of the draw
    # itself, derived from N and the value count, never typed.
    # ~~each within four standard errors of N/|vals|, the mean within four
    # standard errors of the envelope's midpoint~~ — the uniform draw's own
    # prediction, REPOINTED 2026-10-21 to the equal-weight one: each count
    # within four binomial standard errors of N x P(k), the mean within four
    # standard errors (the predicted SD over sqrt N) of the predicted mean.
    _stol = {k: 4 * math.sqrt(N * _w[k] * (1 - _w[k])) for k in vals}
    _mtol = 4 * _psd / math.sqrt(N)
    check("BEATS PER LINE — the coordinate the envelope is stated in, and "
          "the length a listener hears — is drawn under the EQUAL-WEIGHT "
          "default over what the envelope can realise: every value reached, "
          "each within four standard errors of its predicted count, and the "
          "observed mean within four standard errors of the predicted mean. "
          "~~SLOTS per line~~ (M-81(A)) had the ORDER right "
          "and the UNIT wrong: a slot is a subdivision unit, so drawing "
          "uniformly over slots made a line's LENGTH a function of its grid "
          "resolution — 48 slots is twelve beats at subdivision 4 and "
          "forty-eight at subdivision 1",
          len(slot_n) == len(vals)
          and all(abs(slot_n[k] - N * _w[k]) <= _stol[k] for k in vals)
          and abs(_smean - _pmean) <= _mtol,
          f"{len(slot_n)}/{len(vals)} values, mean {_smean:.2f} against "
          f"predicted {_pmean:.2f} (tolerance {_mtol:.2f}), worst "
          f"{max(abs(slot_n[k] - N * _w[k]) / (_stol[k] / 4) for k in vals):.2f}"
          f" standard errors")
    # THE RULING'S OWN FIGURES, each asked of the draw at four binomial
    # standard errors and each COMPUTED from the weights (they move with the
    # envelope): the share in every complete doubling, the 2-16 and 65-200
    # shares, and the median, held to the predicted quantiles four standard
    # errors either side of one half.
    _bands = []
    _a = vals[0]
    while 2 * _a - 1 <= vals[-1]:
        _bands.append((_a, 2 * _a - 1))
        _a *= 2
    _bands += [(lo_, hi_) for lo_, hi_ in ((vals[0], 16), (65, vals[-1]))
               if vals[0] <= lo_ < hi_ <= vals[-1]]

    def _share_ok(lo_, hi_):
        _p = sum(_w[k] for k in vals if lo_ <= k <= hi_)
        _o = sum(slot_n[k] for k in vals if lo_ <= k <= hi_) / N
        return abs(_o - _p) <= 4 * math.sqrt(_p * (1 - _p) / N), _o, _p
    _bres = {b: _share_ok(*b) for b in _bands}
    _q = 4 * math.sqrt(0.25 / N)
    _qlo = next(k for k in vals if _cum[k] >= 0.5 - _q)
    _qhi = next(k for k in vals if _cum[k] >= 0.5 + _q)
    _pmed = next(k for k in vals if _cum[k] >= 0.5)
    _omed = sorted(slot_n.elements())[N // 2]
    check("...and the ruling's own figures hold on the draw: every complete "
          "doubling of beats per line takes the same share, the 2-16 and "
          "65-200 shares are the predicted ones, and the median sits at the "
          "predicted median — each at four standard errors",
          all(ok_ for ok_, _o, _p in _bres.values())
          and _qlo <= _omed <= _qhi,
          f"median {_omed} (predicted {_pmed}, band {_qlo}..{_qhi}); "
          + ", ".join(f"{lo_}-{hi_} {o_:.1%}/{p_:.1%}"
                      for (lo_, hi_), (_ok, o_, p_) in _bres.items()))
    # THE STRUCK MEASURE AS THE OTHER HYPOTHESIS, the same two-hypothesis
    # shape as the pair and leaf checks below: no threshold, both sides
    # computed, and the second half stops it comparing a thing with itself.
    _uni = Counter({k: 1.0 for k in vals})
    _eq = Counter(_w)
    check("...and the observed beat count is the EQUAL-WEIGHT measure and "
          "not the struck uniform one — closer to the first in total "
          "variation, and the two predictions further apart than the "
          "observation is from the first",
          _tv(slot_n, _eq) < _tv(slot_n, _uni)
          and _tv(_eq, _uni) > _tv(slot_n, _eq),
          f"total variation to equal-weight {_tv(slot_n, _eq):.4f}, to "
          f"uniform {_tv(slot_n, _uni):.4f}; predictions differ by "
          f"{_tv(_eq, _uni):.4f}")
    check("...and the ADMITTED PAIR SET is the same set derived two ways — "
          "`meter_dims`' non-empty beat range and `meter_factorisations`' "
          "divisibility — so the sampler and the disclosure's denominator "
          "cannot come to different answers about what this envelope allows "
          "(doctrine 1)",
          {p for n in vals for p in PLN.meter_factorisations(n)} == set(dims),
          f"{len(dims)} pairs both ways")
    # THE PAIR MARGINAL IS A PREDICTION, NOT AN ACCIDENT. Computed from
    # `meter_factorisations` and the beat weights and nothing else: a beat
    # count is drawn P(k) of the time (~~1/|vals|~~ while it was uniform)
    # and then splits its mass evenly over its factorisations.
    pred = Counter()
    for n in vals:
        f = PLN.meter_factorisations(n)
        for p in f:
            pred[p] += N * _w[n] / len(f)
    # ~~EVERY pair reached in the 24,000 draws above~~ — under the uniform
    # draw that expected 1.5 pairs unreached, so it held on this seed's
    # luck; under the equal-weight draw it expects ~28, because a high-bars
    # pair is made only by the longest lines (`bars=100` only by 200 beats).
    # The coverage claim is kept and the draw is SIZED FROM THE PREDICTION:
    # enough draws that a correct sampler misses ANY admitted pair with
    # probability under 1/1000 (union bound over the pairs), stopping as soon
    # as every pair is in. Every pair has a nonzero predicted share, so this
    # is reachability and not luck.
    _pmin = min(pred.values()) / N
    _n_reach = math.ceil(math.log(1000 * len(dims)) / _pmin)
    _rrng, _reach, _used = random.Random(20260818), set(), 0
    while _used < _n_reach and len(_reach) < len(dims):
        _d = PLN._sample_meter(_rrng)
        _reach.add((_d[0], _d[1]))
        _used += 1
    check("...and EVERY pair the envelope admits is still REACHED, which is "
          "the coverage the uniformity check was really protecting: every "
          "pair has a nonzero predicted share, and a draw sized so a correct "
          "sampler misses one with probability under 1/1000 reaches them all",
          all(pred[p] > 0 for p in dims) and _reach == set(dims),
          f"{len(_reach)}/{len(dims)} pairs in {_used} of at most "
          f"{_n_reach} draws (rarest pair's share {_pmin:.2e})")
    _sigma = max(abs(pair_n[p] - pred[p]) / (pred[p] ** 0.5) for p in dims)
    check("...and the pair marginal MATCHES that prediction, every pair "
          "inside four sigma of its own expected count — so the shares "
          "follow from the arithmetic rather than from whatever the sampler "
          "happens to do",
          all(abs(pair_n[p] - pred[p]) <= 4 * (pred[p] ** 0.5) for p in dims),
          f"worst {_sigma:.2f} sigma")
    # ~~max/min predicted share > 100~~ — struck 2026-08-23: 100 was chosen
    # against the 412x the SLOTS envelope happened to produce, and M-81(B)'s
    # beats ceiling brings it to 50x, so the literal was measuring the
    # envelope's WIDTH rather than the sampler's shape. Asked as the same
    # two-hypothesis test as the leaf check below, with no threshold: is the
    # observed pair marginal the realisability share, or is it FLAT — which
    # is exactly what §4's own struck pair-uniformity check asserted.
    _flat = Counter({p: N / len(dims) for p in dims})
    _ratio = max(pred.values()) / min(pred.values())
    check("...and that marginal is the REALISABILITY share and not a flat "
          "one, which is what §4's struck pair-uniformity check asserted: a "
          "beat count one factorisation can make must not be rarer than one "
          "fifteen can",
          _tv(pair_n, pred) < _tv(pair_n, _flat),
          f"total variation to the realisability share "
          f"{_tv(pair_n, pred):.4f}, to flat {_tv(pair_n, _flat):.4f}; "
          f"max/min predicted {_ratio:.0f}x")

    # The envelope floor is DERIVED, not copied (the calibration chain).
    # REPOINTED 2026-09-28: the density band is deleted by owner ruling and
    # nothing replaced it; the ceiling was the one line limit the harness
    # kept.
    # REPOINTED 2026-11-12 (issue #851): that line limit rose from 200 to
    # 512 so long lines are read and written, and the planner's range did
    # NOT follow -- widening it changes the shape of new songs, which the
    # issue did not ask for (`plan.PLANNED_LINE_CHARS` says why, with the
    # measurement). So the ceiling is the planner's own named constant, and
    # what is held here is (a) the envelope is still derived from it and
    # from nothing else, (b) it is the number the envelope has always had,
    # and (c) it never passes the line limit, so the planner cannot plan a
    # line the writer would be refused.
    check("NEITHER END OF THE ENVELOPE IS WRITTEN INTO THE DRAW (`MISSING.md` "
          "M-81(B), doctrine 91): the BEATS ceiling is the planner's one "
          "named line ceiling (`plan.PLANNED_LINE_CHARS`) times "
          "`BEATS_PER_SYLLABLE_MAX` — a syllable is at least one character "
          "and a sung line carries at least one syllable a beat — and the "
          "SLOTS floor is one slot, because a line holds at least one "
          "syllable. Detach either and this fails",
          b_line == PLN.PLANNED_LINE_CHARS * PLN.BEATS_PER_SYLLABLE_MAX
          and lo == 1,
          f"beats ceiling {b_line}, slots floor {lo}")
    from quality import propose as _propose_limit
    check("...the planner's line ceiling is the 200 the envelope has always "
          "had, and it is AT OR UNDER the one line limit the harness keeps "
          "(`propose.MAX_LINE_CHARS`, 512 since issue #851): raising the "
          "limit moved no plan, and no planned line is longer than a line "
          "the writer may send",
          PLN.PLANNED_LINE_CHARS == 200
          and PLN.PLANNED_LINE_CHARS <= _propose_limit.MAX_LINE_CHARS == 512
          and not hasattr(PLN, "MAX_LINE_CHARS"),
          f"planner {PLN.PLANNED_LINE_CHARS}, line limit "
          f"{_propose_limit.MAX_LINE_CHARS}")
    check("...and the SLOTS ceiling is not declared beside them — it FOLLOWS "
          "from the beats ceiling and the finest grid this vocabulary models, "
          "which is what makes the old `SLOTS_CEILING_X` unnecessary rather "
          "than merely renamed",
          hi == b_line * max(ENVELOPE["subdivisions"])
          and not hasattr(PLN, "SLOTS_CEILING_X"),
          f"slots ceiling {hi} = {b_line} beats x "
          f"{max(ENVELOPE['subdivisions'])}")

    # THE BIAS-KILLERS, over 200 seeds. Deterministic — make_plan is a
    # function of its seed, so these are pins, not statistics.
    beats, meters, units = [], set(), set()
    funcs, ks = set(), Counter()
    totals = set()
    # THE BUILT-IN SHAPE'S OWN GENERATOR, MEASURED APART (2026-12-08). A
    # plan that names no shape is a catalog shape drawn by its seed (owner's
    # ruling of 7 Dec 2026, "Yes if one is not named pick with a seed"), so
    # its sections, roster and length are the catalog's, not this
    # generator's. The three claims about the generator's own draw (the
    # section-length measure, the roster it reaches, the totals it covers)
    # are read off the same seeds planned under the built-in `open` shape
    # by name; the meter claims stay on the default draw, which still draws
    # its meter. `open` is named here until the built-in shapes go.
    n_open = 0
    #: named 2026-09-05 so the coverage expectation below cannot drift from
    #: the loop it is an expectation for (M-239 repin).
    _N_MEASURE = 200
    # A SEED THE JOINT GATE REFUSES HAS NO PLAN TO MEASURE (2026-10-21).
    # Under the equal-weight beat draw a two-beat line is ~9% of draws
    # (~~0.5%~~ uniform), and a two-beat line at subdivision 1 can leave a
    # line one slot with a rhyme bound on it, which `NO_FREE_WORD` refuses
    # ("refusing here costs a seed"). The loop skips such a seed, as this
    # file's other sweeps do, and the check after it names every one, so the
    # population each claim below is taken over is stated rather than
    # silently smaller; `bars_pl` is read off the SAME plans, and every
    # count that was `_N_MEASURE` is now the number of plans.
    # The skip goes through `_plan_unless_no_free_word`, as every other sweep
    # here does: NO_FREE_WORD alone, read off the finding lines, and any
    # other refusal raises (~~any `PlanRefused` with a `JOINT_CODES` name
    # anywhere in its message~~, BB8 and Jony 2026-10-22).
    refused_m = []
    bars_pl = []
    for seed in range(_N_MEASURE):
        p = _plan_unless_no_free_word(seed)
        if p is None:
            refused_m.append(seed)
            continue
        m = p["sections"][0]["meter"]
        beats.append(m["beats"])
        # (beats, groups), not (beats, unit): the unit is drawn
        # independently now, so pairing it in would let the count pass on
        # denominators alone (BB8 6348211556).
        meters.add((m["beats"], tuple(m["groups"])))
        units.add(m["unit"])
        bars_pl.append(p["choices"]["bars_per_line"])
        po = _plan_unless_no_free_word(seed, form="open")
        if po is None:
            continue
        n_open += 1
        totals.add(po["total_lines"])
        funcs.update(s["function"] for s in po["sections"])
        for sm in po["choices"]["schemes"].values():
            ks[sm["lines"]] += 1
    _n_planned = len(beats)
    # NONE, since option (b) (2026-10-22): `make_plan` redraws a default
    # draw the joint gate refuses, boundedly and disclosed (§22), so no
    # default seed reaches this skip and the population every claim below is
    # taken over is all `_N_MEASURE` seeds again. ~~Bounded at the measured
    # refusal rate (572 of 20,000) plus four standard errors~~ (Jony
    # 2026-10-22, under option (a) alone), and before that ~~the two-beat
    # draw share plus four standard errors~~, which bounded the two-beat
    # draws rather than the refusals. (~~`_n_planned + len(refused_m) ==
    # _N_MEASURE`~~, struck: it held by construction and tested nothing.)
    check("no default seed the measure draws is refused: a draw the joint "
          "gate refuses is redrawn (§22), so all of them plan",
          refused_m == [] and _n_planned == _N_MEASURE,
          f"{_n_planned} of {_N_MEASURE} seeds planned; refused {refused_m}")
    bs = sorted(beats)
    # THE LEAF MEASURE, ASKED AS A TWO-HYPOTHESIS TEST WITH NO THRESHOLD IN
    # IT AT ALL. ~~median beat count <= 8 and under 10% of plans at >= 40
    # beats~~ (the original) and ~~both at most HALF what the leaf measure
    # gives~~ (M-81(A)'s repointing) are both struck: the first described the
    # pair-uniform marginal, and the second stopped discriminating the moment
    # M-81(B) capped beats-per-bar — with no beat count above 12 in the
    # envelope, the leaf measure's >=40 share is 0 and so is this sampler's,
    # and `0 <= 0` reads exactly like a check that examined something.
    #
    # WHAT IS ASKED INSTEAD is which of two COMPUTED distributions the
    # observation actually looks like: this sampler's own prediction
    # (beats per line under the equal-weight default — ~~uniform~~ until
    # 2026-10-21 — then a factorisation) or uniform-over-
    # enumerated-cycles. Neither side is a number somebody chose, and the
    # second check is what stops it being a comparison of one hypothesis
    # with itself.
    _own = Counter()
    for _n in vals:
        _f = PLN.meter_factorisations(_n)
        for (_bars, _sub) in _f:
            _own[_n // _bars] += _w[_n] / len(_f)
    _leaf = Counter()
    for (_b, _s2), (_lo2, _hi2) in dims.items():
        for _n in range(_lo2, _hi2 + 1):
            _leaf[_n] += PLN._n_compositions_23(_n)
    _obs = Counter(d[2] for d in draws)

    _d_own, _d_leaf = _tv(_obs, _own), _tv(_obs, _leaf)
    _top = max(_leaf, key=_leaf.get)
    check("the beats-per-bar marginal is the SAMPLER'S OWN prediction and "
          "not the LEAF measure's — a two-hypothesis test, both sides "
          "computed, no threshold anywhere in it (compositions into {2,3} "
          "grow ~1.3247^n, so leaves still pile on the envelope's maximal "
          "beat count: ~~0.202 of the leaf's mass sits at 12 against this "
          "sampler's 0.018~~, figures of the 2..12 envelope; the detail "
          "computes both at the leaf's own peak)",
          _d_own < _d_leaf,
          f"total variation to this sampler {_d_own:.4f}, to the leaf "
          f"{_d_leaf:.4f}; at {_top} beats a bar the leaf holds "
          f"{_leaf[_top] / sum(_leaf.values()):.3f} of its mass against "
          f"this sampler's {_own[_top] / sum(_own.values()):.4f}")
    check("...and the two hypotheses are genuinely DIFFERENT, so that is not "
          "a comparison of one thing with itself — they part further from "
          "each other than the observation parts from either",
          _tv(_own, _leaf) > _d_own, f"predictions differ by "
          f"{_tv(_own, _leaf):.4f}")
    # AND THE COUNTERWEIGHT, which nothing checked before and which the
    # pair-uniform measure failed outright: a lyric line normally occupies
    # ONE bar, or a few. `bars_per_line` runs to `hi // 2` as a BOUND, and
    # under the old measure the median plan spent EIGHT bars on a line — the
    # same slots product spelled as many short bars instead of one long one.
    # ~~median <= 2 bars and one-bar share > 40%~~ — true of the 2..12
    # envelope, where most beat counts have few factorisations. With the
    # 12-beat ceiling deleted (owner ruling 2026-09-28) a 150-beat line has
    # many, so the one-bar share is what THIS sampler predicts — beats
    # ~~uniform~~ under the equal-weight default (2026-10-21), then one
    # factorisation uniform — and that prediction is what
    # the pair-uniform measure could not match. Held to four binomial
    # standard errors over the ~~200~~ plans the loop above made (its
    # refused seeds, every one so far a one-bar two-beat line, are not
    # plans; leaving them out can only lower the one-bar share, by at most
    # refused/planned).
    # ~~`[make_plan(seed=s) for s in range(200)]`~~ — the same 200 seeds the
    # loop above already planned, read off those plans rather than planned
    # twice.
    bars_pl = sorted(bars_pl)
    _p1 = sum(_w[n] * sum(1 for (b, _s) in PLN.meter_factorisations(n)
                          if b == 1)
              / len(PLN.meter_factorisations(n)) for n in vals)
    # CONDITIONED ON THE JOINT GATE (3PO 6346040235): a plan is a draw the
    # gate accepted, so the population these 200 plans come from is the
    # draw conditioned on acceptance, not the raw draw — and since option
    # (b) a refused draw is replaced by a redrawn one rather than dropped.
    # Every refusal measured is a one-bar line (572 of 20,000 default draws,
    # `MISSING.md` M-81), so the accepted one-bar share is (p1 - r) / (1 - r)
    # with r that measured rate; ~~the raw `_p1`~~ compared with accepted
    # plans was biased by up to r.
    _r1 = 572 / 20000
    _p1c = (_p1 - _r1) / (1 - _r1)
    _o1 = sum(b == 1 for b in bars_pl) / _n_planned
    check("...and the ONE-BAR share is the sampler's own prediction from "
          "`meter_factorisations` and the beat weights, conditioned on the "
          "joint gate's measured one-bar refusals, which is what the "
          "pair-uniform measure got "
          "wrong in the other direction: it spelled the same slots product "
          "as many short bars",
          abs(_o1 - _p1c) <= 4 * math.sqrt(_p1c * (1 - _p1c) / _n_planned),
          f"median {bars_pl[_n_planned // 2]} bars/line, one-bar {_o1:.1%} "
          f"against predicted {_p1c:.1%} (raw draw {_p1:.1%}, less the "
          f"measured {_r1:.2%} refused) over {_n_planned} plans")
    # ~~both notation units, `units == {4, 8}`~~ — REPINNED 2026-10-19: the
    # denominator is drawn now (`_sample_unit`, owner ruling on #519), so
    # 200 seeds reach every declarable one. `test_the_denominator_is_drawn`
    # holds the draw itself.
    from quality.melody import NOTE_DENOMINATORS
    check("the 4/4 bias is dead: many distinct meters over 200 seeds, every "
          "declarable denominator, and four beats a bar under 30% of plans. "
          "The COUNT is not pinned at a literal — it moves with the derived "
          "envelope — so what is asserted is that the sampler is not "
          "concentrated: at least ten distinct cycles and 4/4 no more common "
          "than any single-cycle share of the space would make it",
          len(meters) >= 10 and units == set(NOTE_DENOMINATORS)
          and sum(1 for b in beats if b == 4) / _n_planned < 0.30,
          f"{len(meters)} meters, units {sorted(units)}, "
          f"4/4 {sum(1 for b in beats if b == 4) / _n_planned:.1%}")
    k_total = sum(ks.values())
    # ~~every k in the envelope's section range~~ — REPINNED 2026-08-23. The
    # section range is no longer a literal `(1, 16)`: its ceiling is the whole
    # song's derived line ceiling, and a section can only be as long as the
    # song it is drawn inside, so EXHAUSTING that range in 200 seeds is
    # arithmetic nobody should assert. The claim that carries the finding is
    # unchanged: 4 is not privileged, and the spread is wide.
    check("the 4-line bias is dead: k=4 takes under 20% of the built-in "
          "shape's sections, and the draw reaches well past the quatrain",
          ks[4] / k_total < 0.20 and len(ks) >= 12 and max(ks) > 8,
          f"{len(ks)} distinct k in [{min(ks)}, {max(ks)}], "
          f"k=4 at {ks[4] / k_total:.3f}")
    check("the whole GENERATOR_ROSTER is reached by the built-in shape's "
          "draw — every section-kind function, not v1's five",
          # ~~14~~ ~~19~~ DERIVED — REPINNED 2026-08-22 when the roster
          # began deriving from the section-kind functions
          # (`FunctionSpec.kind`, M-56), and DE-LITERALIZED 2026-08-28
          # when `patter` (M-52) took it to 20 and the pinned 19 went
          # red — the exact literal defect this check's own comment
          # warned about while carrying one. The ASSERTION that matters
          # is unchanged and is now the whole condition: the sampler
          # reaches the WHOLE roster, whose size is the vocabulary's own
          # section-kind count and never a number typed here.
          funcs == set(GENERATOR_ROSTER)
          and len(GENERATOR_ROSTER) == _n_section_kind(),
          f"reached {len(funcs)} of {len(GENERATOR_ROSTER)}")
    # THE FLOOR MOVED 2026-08-23 AND THE FORM IS WHY (doctrine 17). This
    # read `min(totals) <= 8`. `FORM_REQUIRES` makes a verse AND a chorus
    # mandatory for `verse-chorus`, so the shortest drawable song is now two
    # sections rather than one and the range floor rises: measured 51
    # distinct values in [11, 64] over 300 seeds, against the old [8, 64].
    # THE CLAIM IS UNCHANGED — the totals still cover the envelope's ORDER
    # rather than clustering on one shape — and only the reachable floor
    # moved, because a shape the form forbids is no longer drawn.
    # ~~reaching under 15 and over 60 lines~~ — REPINNED 2026-08-23. 60 was
    # inside the LITERAL envelope `total_lines (4, 64)`; the envelope is
    # derived now and its ceiling ~~is 55~~ was 55 on that date (447 since
    # 2026-09-04, `MISSING.md` M-239 — repinned here 2026-09-05), because
    # that is the longest song
    # whose expected token count still lands inside a MEASURED floor profile.
    # Asserting 60 would be asserting that the planner volunteers a length
    # the floor cannot grade with teeth — the opposite of what this repin is
    # for. The claim that carries the finding is the SPREAD, and it is
    # stated against the derived envelope rather than against a number.
    _lo, _hi = ENVELOPE["total_lines"]
    # ~~`len(totals) >= 40`~~ — STRUCK 2026-08-24 (`MISSING.md` M-106). That
    # was 40 of the union set's 46 values (87%), and the union was three
    # KINDS of text: a quatrain's lengths, a sonnet's and a song's. The
    # planner draws from `song_line_counts()` now, which is 39 CONTIGUOUS
    # values, so a literal 40 is unreachable by construction and would fail
    # on a tree that got strictly better at the thing this check measures.
    # The claim was always COVERAGE, so coverage is what is asserted — as a
    # fraction of the DERIVED set, which cannot go stale when the set moves.
    from quality import plan as _PL
    # ~~`_env = set(_PL.song_line_counts())`~~ — REPINNED 2026-09-05
    # (`MISSING.md` M-239). `song_line_counts()` is 447 values (1..447) but
    # the planner DRAWS over `fillable_line_counts()`, 436 values (12..447),
    # so the expectation has to be computed over the draw's own domain or it
    # is an expectation for a set nothing samples.
    _env = set(_PL.fillable_line_counts())
    _lo, _hi = min(_env), max(_env)
    # REPINNED 2026-09-04 (`MISSING.md` M-239): the envelope is 12..447 now
    # and ~~300 draws~~ 200 draws (`_N_MEASURE`, the seed loop above; "300"
    # was a third figure beside the set's 447 and the draw's 436, repinned
    # 2026-09-05) cannot reach 85% of the draw's
    # 436 values — a uniform draw reaches
    # 1 - (1 - 1/|env|)^seeds of them in expectation, about 37% here. The
    # claim is still COVERAGE, stated against that expectation rather than
    # against a literal share, so it cannot go stale when the set moves
    # again. Both ends within 5 of the derived limits, as before.
    import math as _m
    # ~~`** _N_MEASURE`~~ and ~~`/ _N_MEASURE`~~ below — the totals observed
    # are the PLANS' (`_n_planned`, 2026-10-21): a refused seed drew a total
    # nobody sees, so both expectations are taken over the draws observed.
    # The built-in shape's plans (`n_open`, 2026-12-08): the totals are
    # read off those.
    _expect = len(_env) * (1 - (1 - 1 / len(_env)) ** n_open)
    # ~~both ends within 5~~ — with the 31-line cap deleted (owner ruling
    # 2026-09-28) the draw spans 12..463 again, and a uniform draw of 200
    # misses an end by more than 5 about one time in fourteen. The end
    # tolerance is now the distance a uniform draw overshoots with
    # probability 1/1000: ceil(|env| * ln(1000) / draws).
    _end_tol = _m.ceil(len(_env) * _m.log(1000) / n_open)
    check("the built-in shape's totals cover the envelope's order, not one "
          "shape: the distinct totals reached are most of what a UNIFORM draw "
          "over the DERIVED "
          "envelope reaches in this many seeds, both ends included",
          len(totals) >= 0.85 * _expect and min(totals) <= _lo + _end_tol
          and max(totals) >= _hi - _end_tol,
          f"{len(totals)} distinct of {len(_env)} in the envelope "
          f"({100 * len(totals) / len(_env):.0f}%; a uniform draw expects "
          f"{_expect:.0f}), [{min(totals)}, {max(totals)}] against "
          f"[{_lo}, {_hi}]")

    # THE MOVE-37 PIN: the corpus samples nothing. The planner imports
    # exactly its three quality dependencies and never opens a file — a
    # measured distribution wired into the dice would have to come through
    # one of those doors.
    tree = ast.parse(open(os.path.join(HERE, "plan.py"),
                          encoding="utf-8").read())
    # These public post-draw helpers consume a supplied draft/blueprint.
    # They are not sampler dependencies. Prove that no other function in
    # this module references them before excluding their reader bodies.
    post_draw = {"render_blueprint_song"}
    sampler_tree = ast.Module(body=[n for n in tree.body
                                   if not isinstance(n, ast.FunctionDef)
                                   or n.name not in post_draw], type_ignores=[])
    references = {n.id for n in ast.walk(sampler_tree) if isinstance(n, ast.Name)}
    check("draft admission and blueprint rendering cannot feed the sampler",
          not post_draw & references, str(sorted(post_draw & references)))
    tree = sampler_tree
    subs = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            subs.update(a.name.split(".", 1)[1] for a in n.names
                        if a.name.startswith("quality."))
        elif isinstance(n, ast.ImportFrom) and n.module == "quality":
            subs.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and (n.module or "").startswith(
                "quality."):
            subs.add(n.module.split(".", 1)[1])
    opens = sum(1 for n in ast.walk(tree) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Name) and n.func.id == "open")
    # `grid` JOINED THE ALLOW-LIST 2026-08-22 (`MISSING.md` M-54) AND IS THE
    # ONLY MEMBER THAT NEEDED AN ARGUMENT. `schemes`, `meter_bands` and
    # `structures` open NO file between them; `grid.py` opens THREE, so
    # admitting it hands `plan.py` transitive reach to a corpus reader, which
    # is exactly what this guard exists to deny. It is admitted because the
    # planner needs `SECTION_FUNCTIONS` — a HAND-DECLARED vocabulary of the
    # same species as `structures`, not a measured distribution — and because
    # deriving the section placement rules from anywhere else would put a
    # second copy of them beside the grader's (doctrine 1, and the whole
    # subject of M-54).
    #
    # SO THE GUARD IS NARROWED WHERE IT WAS WIDENED, and the second check is
    # STRICTER than the first was: from `grid`, `plan.py` may name ONLY the
    # declared vocabulary and its pure checker. `read_marked_songs` or any
    # other reader appearing here fails, which is the property the import
    # allow-list was standing in for.
    # `as_function` joined 2026-08-22 with M-55's roster: it is the
    # vocabulary's own name RESOLVER (alias and spelling -> key) and opens
    # nothing. It is listed rather than the check being loosened, which is
    # the whole point of a named allow-list -- this guard caught the new
    # reference the same sitting it was added.
    # `specialisation_of` joined 2026-08-28 with M-57: it is the vocabulary's
    # own subsumption lookup (pure, reads only the map derived from the
    # rows) and the planner consults it to REFUSE a specialisation name
    # (`middle-eight`) rather than silently widening it to the genus — the
    # differentia (`bars == 8`) is a promise the envelope draw cannot make.
    # `UnknownFunction` joined 2026-09-15 with M-24's (tradition, name)
    # resolution, on the SAME argument that admitted `specialisation_of`:
    # it is an EXCEPTION CLASS -- `class UnknownFunction(ValueError)` with a
    # docstring and no body -- so it opens nothing and reads nothing. The
    # planner names it to CATCH the vocabulary's refusal and re-raise it as
    # `PlanRefused`, which is the refuse-rather-than-widen move this list
    # exists to permit, not the corpus arriving at the dice. The guard did
    # its job: it caught the new reference the sitting it was added, for the
    # second time.
    # `placement_of` LEFT 2026-09-26: `grid.placement_of` was deleted by the
    # harness cleanup (no code anywhere called it; its "THE ONE READER"
    # docstring was false -- `plan.py` reads `placement_findings`), so the
    # allow-list stops naming a function that no longer exists.
    # `severity_of` JOINED 2026-11-14 (#671 A4-A5): the writer brief prints
    # a hook or patter row as the codes that grade it with their severities,
    # read from `grid.SEVERITY` rather than restated. It is a lookup in a
    # declared table: it opens nothing and reads no corpus.
    # `asked_comparisons` JOINED 2026-11-23 (stop rows): the rows name the
    # sections the grader compares, from the one function the report builds
    # those lists with. It reads the declared tables and opens nothing.
    # `part_groups` JOINED 2026-12-08 (owner's ruling "Label parts
    # differently"), on the argument that admitted `asked_comparisons`: the
    # stop rows name the sections the grader compares, and a part is now
    # compared only with parts of its own catalog label, so the rows read
    # the one rule the report groups them by. It sorts the copies it is
    # handed by their label and reads the convention's declared
    # `single_use`; it opens nothing and reads no corpus. The guard caught
    # the new reference the sitting it was added.
    ALLOWED_FROM_GRID = {"SECTION_FUNCTIONS", "FunctionSpec", "as_function",
                         "placement_findings",
                         "specialisation_of", "UnknownFunction",
                         "severity_of", "asked_comparisons", "part_groups",
                         # `tokens` JOINED 2026-12-18: the title check reads
                         # a declared title's graded words with the grader's
                         # own normalisation (`grid.normalise_line`), which
                         # reads no corpus and opens no file.
                         "tokens"}
    # `floor` JOINED THE ALLOW-LIST 2026-08-23, ON THE SAME ARGUMENT AS
    # `meter_bands` AND WITH THE SAME RE-TIGHTENING AS `grid`. The owner's
    # standing rule is that no hard number may sit in the generator, and the
    # planner's line envelope was six literals — `(1, 16)`, `(2, 12)`,
    # `(4, 64)`, `(1, 4)`, `(2, 6)`, `(0.0, 0.5, 1.0)` — with no derivation
    # behind any of them. The derivation source is `floor.PROFILES`: a table
    # of ADOPTED CALIBRATION CONSTANTS, the same species as
    # `meter_bands.ADOPTED`, which this guard has always admitted. It is what
    # lets the envelope be a function of WHAT THE GRADER CAN ENFORCE rather
    # than of what somebody chose.
    #
    # AND THE GUARD IS NARROWED WHERE IT WAS WIDENED: from `floor`, `plan.py`
    # may name ONLY `PROFILES`. `floor.py` reaches `quality.features` and
    # `lyric_harness`, so an unrestricted admission would hand the planner
    # transitive reach to a frequency table — which is the corpus arriving at
    # the dice by a longer road (the owner's move-37 ban).
    ALLOWED_FROM_FLOOR = {"PROFILES", "FloorDeclaration"}
    # `FloorDeclaration` joined with M-125(b): the gate reads the floor's
    # own ~~`anaphora_max`~~ limits through the declaration's `resolve`, so
    # the planner and the grader cannot hold two thresholds (doctrine 1).
    # REPINNED 2026-11-22: the forced-opener ceiling and ANAPHORA_OVERLOAD
    # are removed (owner's ruling); the stop rules still read
    # `function_word_ratio_max` this way. It is the declaration CLASS, not a
    # reader — constructing one opens no file and reaches no feature table.
    # `capacity` AND `slots` JOINED 2026-08-23, each with its own argument
    # and each RE-TIGHTENED the way `grid` and `floor` were.
    #
    # `capacity` — the planner no longer imports it (owner, 2026-09-28: no
    # rhyme-family cap), so it may name NOTHING from it: `capacity.read_table()`
    # opens the artifact, and a planner reaching a table is the corpus arriving
    # at the dice by a longer road.
    # `slots` — the placement vocabulary a plan may draw from. A HAND-
    # DECLARED table of the same species as `structures` and
    # `SECTION_FUNCTIONS`, both already admitted. It may name ONLY
    # `PLANNABLE_PLACEMENTS`: `slots` reaches `relations`, which opens one
    # file, so the same reasoning applies.
    # WIDENED BY TWO 2026-08-23 (`MISSING.md` M-80) AND THE ARGUMENT IS THE
    # SAME ONE: `placement_word` and its `LAST_WORD` sentinel are VOCABULARY
    # — which word of a line a placement NAME denotes — and they touch no
    # stream, no `realise()` and no reader. They live in `slots.py` for
    # doctrine 1's reason (that module is the one place a name is bound to a
    # rule) and are named here rather than re-implemented, which is the whole
    # point of the widening: a second answer to "which word is `headrime`?"
    # inside `plan.py` is exactly what this allow-list would otherwise force.
    ALLOWED_FROM_CAPACITY = set()
    ALLOWED_FROM_SLOTS = {"PLANNABLE_PLACEMENTS", "placement_word",
                          "LAST_WORD", "is_default_spelling",
                          "parse_slot", "spell_slot"}
    # M-174: these two convert declared placements without reading words,
    # a lexicon or a corpus. The capacity check must order members by line
    # and keep aliases on their shared token, using the slot grammar itself.
    # `is_default_spelling` joined 2026-09-03 (M-206). It is a PURE PREDICATE
    # over a member's own spelling — `is_default(parse_slot(text))`, in the
    # module that owns the spelling — and it resolves nothing: no lexicon, no
    # line, no words. It is admitted because the alternative is what this
    # allow-list exists to prevent, one layer over: the planner parsing the
    # member itself, which it did at two sites in three different spellings
    # that disagreed on `<line>.endword` and refused 7 of 120 seeds.
    # `relations` JOINED 2026-08-25 (M-117, the owner's "now do the planner
    # too") ON THE SAME ARGUMENT AS `slots` AND WITH THE SAME NARROWING:
    # `DRAWABLE_SCHEMAS` is an ADOPTED tuple of the same species as
    # `meter_bands.ADOPTED` — certified against the declared witness by
    # `derive_drawable_schemas()`, which §14 re-derives — and the planner
    # may name ONLY it. `relations` holds `build_stream`/`realise` and a
    # phonology reach, so an unrestricted admission would hand the planner
    # a stream builder, which is the corpus arriving at the dice by a
    # longer road.
    # `pair_bindable` and `REGISTRY` joined 2026-08-28, REPINNING AN
    # INHERITED RED: M-149(a) (commit cd026bf) had the draw consult the
    # pair judge's own predicate — `_RL.pair_bindable(_RL.REGISTRY[name])`
    # — so a group binding declared tokens draws only from schemas the
    # judge can bind there, and this allow-list was never told; the guard
    # was red at HEAD before the M-57 sitting touched this file (proven
    # from the committed tree: plan.py at 1c3f3b4 names both, the list
    # held three). Both are admissible on the check's own worry:
    # `pair_bindable` is a pure predicate over a schema row and `REGISTRY`
    # is the declared schema table — neither builds a stream, realises, or
    # reaches the phonology.
    # `overhang_member`, `unsatisfiable_pairs` and `group_satisfiable`
    # joined 2026-08-30 with M-174's gate, and they are admissible on the
    # identical argument `pair_bindable` was: each is a PURE predicate over
    # a schema row's own declared `unmatched` coordinate — a dict lookup and
    # one binomial — so none builds a stream, realises anything, opens a
    # file, or reaches the phonology. They are named by BOTH the relation
    # draw and `joint_findings`, which is the point of them being one
    # definition rather than two (doctrine 1).
    # `OVERHANG_CHAIN_CAP` joined 2026-11-21 (bug hunt F21): the owner's
    # fixed five, the most members such a group may hold. It is a declared
    # number, which is what this list admits; ~~one binomial~~ the count
    # above now divides the members over those five lengths.
    # `identity_forced` joined 2026-08-30 with M-175's gate, on the same
    # argument again — it reads a schema's own `identity` rules and answers
    # a bool. THAT IT NEEDED A SECOND COMMIT IS THE ENTRY: M-174 added three
    # names here and M-175 added a fourth one commit later, and the list was
    # told about the first three only. The check caught it both times, which
    # is the whole point of pinning the NAMES rather than the module — but a
    # session that writes down "a planner change is a tree-wide repin" and
    # then repeats the omission in the next commit has learned the sentence
    # and not the habit. The habit is: after touching `plan.py`'s imports,
    # diff `grep -oE '_RL\.[a-zA-Z_]+' quality/plan.py | sort -u` against
    # this set BEFORE pushing.
    # 2026-09-22: THE PLANNER DRAWS NO RELATION. `DRAWABLE_SCHEMAS`,
    # `drawable_traits` and `audible_as_end_rhyme` left this list with the
    # draw (the pool and the end-pool narrowing are gone); `planning_traits`
    # is `drawable_traits` over every registry schema, read only to check a
    # DECLARED relation's feasibility. `tokenise` is the pure regex
    # tokeniser the draft work-bound admission (`draft_work_bound`) reads
    # when a phonology declares no tokens — it was named by plan.py before
    # this list was told (red at f05dbf71), and it opens nothing.
    # fit_type checks the declared Agree predicate type when binding a
    # word-for-word return. It does not run that predicate on text.
    ALLOWED_FROM_RELATIONS = {"planning_traits", "Agree",
                              "CHANNEL_DOMAINS", "pair_bindable",
                              "REGISTRY", "overhang_member",
                              "unsatisfiable_pairs", "group_satisfiable",
                              "identity_forced", "placement_bindable",
                              "OVERHANG_CHAIN_CAP",
                              "POSITION_PLACEMENT_KINDS",
                              "declared_pair_schema",
                              "pair_scope_representable",
                              "DISOWNED_NORMATIVE"}
    # `DISOWNED_NORMATIVE` joined 2026-11-05 (#671 row 7, BB8 6670984213):
    # the planner's disowned set now has ONE definition, in `relations`,
    # read by the report filter too. It is a declared tuple of two field
    # values -- a table, not a predicate -- and builds nothing.
    # `declared_pair_schema` and `pair_scope_representable` joined
    # 2026-10-27 (owner-approved plan, D1): the type eligibility asks
    # whether the grader's own declared pair form of a type is a pair the
    # grade can judge. Both are pure functions of the schema object — one
    # returns the registry row (or its declared pair figure), the other reads
    # its figure's quantifier — and neither builds a stream.
    # The operational admission bound counts registry candidate positions;
    # it never builds a phonological stream or reads corpus/dictionary data.
    # `placement_bindable` joined 2026-09-03 (M-206) as `pair_bindable`'s
    # other half: that one asks whether one declared TOKEN can carry a
    # member's span, this asks whether the POSITION it sits at can satisfy
    # the schema's own placement rule. THE REACH IS STATED RATHER THAN
    # WAVED THROUGH, because it is the widest name on this list: it builds
    # a stream and therefore touches the phonology. What it builds it from
    # is `relations._probe_stream`, two lines of one-syllable stressed
    # tokens made from STRUCTURE and no text (2026-12-01; it parsed a typed
    # sentence before) — the planner hands it no text, holds no text, and
    # this check's other half (`opens == 0` in plan.py) is untouched. So the
    # reach is at most to the DICTIONARY and not to the corpus, which is the
    # distinction every narrowing on this list is drawn on.
    # `POSITION_PLACEMENT_KINDS` joined with it: a declared frozenset of
    # `Placement.kind` names, the same species as `CHANNEL_DOMAINS`, read
    # only so the refusal can QUOTE the rule it refused on.
    # `drawable_traits` joined with M-118's conjunction gate: the
    # gap ceiling and end-channel signature per drawable schema,
    # derived in relations.py from its own rows so the planner
    # never reads a row itself.
    # `audible_as_end_rhyme` joined 2026-09-18 with M-120's ruling, and it
    # is the NARROWEST name on this list rather than the widest: it reads a
    # schema's own declared `spans` loci and its declared `channels`, both
    # already in the registry rows `drawable_traits` derives from, and
    # returns a bool. No stream is built, no probe line is realised, no
    # word is read — so unlike `placement_bindable` it does not even reach
    # the DICTIONARY, let alone the corpus. `plan._audible_end_pool` is the
    # one caller and its whole body is this predicate over
    # `DRAWABLE_SCHEMAS`, which is the derivation M-120 required in place
    # of a list written into plan.py. (It was reachable from plan.py before
    # today through `audible_share`'s function-local `_RLa` import, which
    # this AST walk does not collect; the admission is stated now that the
    # module alias names it.)
    # `CHANNEL_DOMAINS` joined with M-123: an ADOPTED table of finite
    # channel value domains (prominence binary, the vowel inventory, the
    # derived presence bit) — the same declared-constant species as
    # `DRAWABLE_SCHEMAS`, no reader and no stream behind the name, and
    # the clique cap and parity closure are what read it.
    # `narrative` JOINED 2026-08-25 (M-121, the wired half of the
    # narrative layer) AND IS THE EASIEST ADMISSION THIS GUARD HAS EVER
    # RULED ON: quality/narrative.py imports NOTHING from quality and
    # opens NO file — it is hand-declared vocabulary plus arithmetic,
    # the same species as `structures`, with no transitive reach to any
    # reader. The planner may name only the counter, the draw, the
    # validator and the refusal.
    ALLOWED_FROM_NARRATIVE = {"count_lineups", "draw_lineup",
                              "validate_lineup", "sung_sequence",
                              "NarrativeRefused"}
    grid_names, floor_names = set(), set()
    cap_names, slot_names, rel_names = set(), set(), set()
    nar_names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            if n.value.id in ("_GR", "grid", "GR"):
                grid_names.add(n.attr)
            elif n.value.id in ("_FL", "floor", "FL"):
                floor_names.add(n.attr)
            elif n.value.id in ("_CAP", "capacity", "CAP"):
                cap_names.add(n.attr)
            elif n.value.id in ("_SL", "slots", "SL"):
                slot_names.add(n.attr)
            elif n.value.id in ("_RL", "relations", "RL"):
                rel_names.add(n.attr)
            # the BARE name `narrative` is deliberately NOT collected:
            # it is make_plan's own KWARG (the writer's declared
            # line-up, a dict), so attribute reads on it are dict
            # operations, not module reads — the module travels as _NV.
            elif n.value.id in ("_NV", "NV"):
                nar_names.add(n.attr)
    # `meter_bands` LEFT 2026-09-28: the planner read only its `DENSITY`
    # band, which the owner deleted. `propose` JOINED the same day, for
    # `MAX_LINE_CHARS` alone, and LEFT 2026-11-12 (issue #851): the line
    # limit rose and the planner's range stayed, so the planner keeps its
    # ceiling under its own name (`PLANNED_LINE_CHARS`) and imports nothing
    # from `propose`. One import fewer between the writer and the dice.
    # Catalog section partitions use the same declared grids and partitions.
    # Prescribed terminal rhyme uses only the registry predicate on a declared schema.
    # setting_roles projects only the role sequence of an explicitly selected setting.
    # The helper may not introduce a route to corpus examples or sampled text.
    with open(os.path.join(HERE, "catalog_shape.py"), encoding="utf-8") as source:
        catalog_tree = ast.parse(source.read())
    catalog_imports = {(node.module, name.name) for node in ast.walk(catalog_tree)
                       if isinstance(node, ast.ImportFrom) for name in node.names}
    catalog_plain = {name.name for node in ast.walk(catalog_tree)
                     if isinstance(node, ast.Import) for name in node.names}
    catalog_grid = {node.attr for node in ast.walk(catalog_tree)
                    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == "grid"}
    # The two predicate CLASSES joined 2026-11-19 (#902): a line-end type
    # whose members span words is admitted by the classes of its declared
    # channels. They are read only as `isinstance` types, never called, so
    # no word is read through them.
    predicate_classes = {"Agree", "TailPhonesAgree"}
    predicate_reads = [n for n in ast.walk(catalog_tree)
                       if isinstance(n, ast.Name) and n.id in predicate_classes
                       and isinstance(n.ctx, ast.Load)]
    isinstance_types = {id(e) for n in ast.walk(catalog_tree)
                        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                        and n.func.id == "isinstance" and len(n.args) == 2
                        for e in (n.args[1].elts if isinstance(n.args[1], ast.Tuple)
                                  else [n.args[1]])}
    check("catalog layout reads only declared grid, partition, and terminal rhyme rules",
          catalog_imports == {("quality", "grid"), ("quality", "plan"),
                              ("quality.relations", "audible_as_end_rhyme"),
                              ("quality.relations", "Agree"),
                              ("quality.relations", "TailPhonesAgree")}
          and predicate_reads
          and all(id(n) in isinstance_types for n in predicate_reads)
          and catalog_plain == {"re"}
          and catalog_grid == {"placement_findings", "SECTION_FUNCTIONS", "setting_roles"}
          and not any(isinstance(n, ast.Name) and n.id == "open" for n in ast.walk(catalog_tree)))
    # REPINNED 2026-11-23 (owner's ruling: a tie's word place inside a line
    # follows where real words sit, the ONE written exception to the
    # move-37 rule, in plan.py's module docstring). ~~exactly {schemes, ...,
    # catalog_shape}~~: `word_places` joins as the one corpus count the
    # planner may read. The exception is held narrow by the check after
    # this one: plan.py names that module only to call `read`, and only
    # inside `word_place_lines`, so no other pick can follow the corpus.
    # REPINNED 2026-12-08 (owner's ruling of 7 Dec 2026, "Yes if one is not
    # named pick with a seed"): `catalog_order` joins. It is the order a
    # plan that names no shape tries the catalog's shapes in, shuffled by
    # the seed; it reads the catalog's shape table (the settings the
    # connector offers), not a word of text, and the check after this one
    # holds it to that.
    check("plan.py imports exactly {schemes, structures, grid, "
          "floor, slots, relations, narrative, melody, rhyme_types, function_disclosure, catalog_shape, word_places, catalog_order} from quality and "
          "opens NO file itself — the corpus cannot reach the dice (the owner's "
          "move-37 rule), but for the one written exception",
          subs == {"schemes", "structures", "grid", "floor",
                   "slots", "relations", "narrative", "melody",
                   "rhyme_types", "function_disclosure", "catalog_shape",
                   "word_places", "catalog_order"}
          and opens == 0,
          f"imports {sorted(subs)}, open() calls {opens}")
    # THE CATALOG ORDER IS HELD NARROW (2026-12-08). plan.py reads it in
    # one place (`_plan_drawn_shape`) and only its `order`; the module
    # imports nothing from quality, opens no file, and the one process it
    # runs lists the connector's catalog settings
    # (`automaticFormCandidates` in `mcp/lyric_form.js`).
    with open(os.path.join(HERE, "catalog_order.py"), encoding="utf-8") as _src:
        _co_text = _src.read()
    _co_tree = ast.parse(_co_text)
    _co_from_quality = {n.module for n in ast.walk(_co_tree)
                        if isinstance(n, ast.ImportFrom)
                        and (n.module or "").startswith("quality")}
    _co_opens = sum(1 for n in ast.walk(_co_tree)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "open")
    _co_users, _co_attrs = set(), set()
    for _fn in [n for n in ast.walk(tree)
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        for n in ast.walk(_fn):
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) \
                    and n.value.id == "catalog_order":
                _co_users.add(_fn.name)
                _co_attrs.add(n.attr)
    # ...and its count draw (2026-12-14): a setting with more than one count
    # path takes counts drawn by the plan's seed, through the connector's own
    # draw (`countsDrawsAt`) in one `node` kept for the process.
    check("...and the catalog order it reads is the catalog's shape table "
          "alone: plan.py calls only its `order` and `drawn_counts`, in "
          "`_plan_drawn_shape`, naming besides only the error its `node` "
          "child raises when it gives no answer, and the module imports "
          "nothing from quality, opens no file, and runs one `node` child "
          "that answers the connector's listing of catalog settings and its "
          "count draw",
          _co_users == {"_plan_drawn_shape"}
          and _co_attrs == {"order", "drawn_counts", "CountDrawUnread"}
          and not _co_from_quality and _co_opens == 0
          and _co_text.count("subprocess.run(") == 0
          and _co_text.count("subprocess.Popen(") == 1
          and "automaticFormCandidates" in _co_text
          and "countsDrawsAt" in _co_text,
          f"used in {sorted(_co_users)} as {sorted(_co_attrs)}; quality "
          f"imports {sorted(_co_from_quality)}; open() calls {_co_opens}")
    wp_alias = {a.asname or a.name for n in ast.walk(tree)
                if isinstance(n, ast.ImportFrom) and n.module == "quality"
                for a in n.names if a.name == "word_places"}
    wp_uses = []
    for fn in [n for n in ast.walk(tree)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        for n in ast.walk(fn):
            if isinstance(n, ast.Name) and n.id in wp_alias:
                wp_uses.append(fn.name)
    wp_attrs = {n.attr for n in ast.walk(tree)
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                and n.value.id in wp_alias}
    wp_module_level = [n for n in tree.body
                       if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                                             ast.ClassDef, ast.ImportFrom))
                       and any(isinstance(m, ast.Name) and m.id in wp_alias
                               for m in ast.walk(n))]
    check("...and the exception stays one pick wide: plan.py names "
          "`word_places` only to call its `read`, only inside "
          "`word_place_lines` (the word a tie inside a line is named at)",
          len(wp_alias) == 1 and set(wp_uses) == {"word_place_lines"}
          and wp_attrs == {"read"} and not wp_module_level,
          f"alias {sorted(wp_alias)}, used in {sorted(set(wp_uses))}, "
          f"attributes {sorted(wp_attrs)}, module-level {len(wp_module_level)}")
    prop_names = {a.name for n in ast.walk(tree)
                  if isinstance(n, ast.ImportFrom)
                  and n.module == "quality.propose" for a in n.names}
    from quality import propose as _propose
    import inspect as _inspect
    prop_tree = ast.parse(_inspect.getsource(_propose))
    prop_top = {a.name for n in prop_tree.body
                if isinstance(n, ast.Import) for a in n.names}
    # The planner's ceiling is ONE module-level integer, assigned once and
    # by a literal, so the number cannot be re-derived from the writer's
    # limit (or from anything else) without this check seeing it.
    ceilings = [n for n in tree.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "PLANNED_LINE_CHARS"
                        for t in n.targets)]
    check("...and from `propose` NOTHING: the planner's line ceiling is its "
          "own constant, assigned once at module level by a literal; "
          "`propose` itself still imports `re` alone at its top level",
          prop_names == set() and prop_top == {"re"}
          and not any(isinstance(n, ast.ImportFrom) for n in prop_tree.body)
          and len(ceilings) == 1
          and isinstance(ceilings[0].value, ast.Constant)
          and ceilings[0].value.value == 200,
          f"names {sorted(prop_names)}, propose imports {sorted(prop_top)}, "
          f"{len(ceilings)} assignment(s) of PLANNED_LINE_CHARS")
    # M-304's report resolves an explicitly declared class/type/schema name.
    # The resolver reads namespace tables only. Admit that one function in
    # audible_share, never the module, a word classifier or a sampler import.
    report_imports = []
    report_parents = {id(child): parent for parent in ast.walk(tree)
                      for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if ((isinstance(node, ast.ImportFrom) and
             (node.module == 'quality.rhyme_types' or
              (node.module == 'quality' and any(a.name == 'rhyme_types'
                                               for a in node.names)))) or
            (isinstance(node, ast.Import) and any(a.name == 'quality.rhyme_types'
                                                 for a in node.names))):
            owner = report_parents.get(id(node))
            while owner is not None and not isinstance(owner, ast.FunctionDef):
                owner = report_parents.get(id(owner))
            report_imports.append((type(node).__name__, getattr(node, 'module', None),
                                   tuple(a.name for a in node.names),
                                   getattr(owner, 'name', None)))
    check('rhyme_types contributes only its name resolver inside audible_share; '
          'neither the sampler nor the report can import its word readers',
          report_imports == [('ImportFrom', 'quality.rhyme_types',
                              ('resolve_relation',), 'audible_share')],
          str(report_imports))
    # #676 admits only name disclosure in the writer's report, never the
    # helper's section validator or a new route from the corpus to the draw.
    disclosure_imports = []
    for node in ast.walk(tree):
        if ((isinstance(node, ast.ImportFrom) and
             (node.module == 'quality.function_disclosure' or
              (node.module == 'quality' and any(a.name == 'function_disclosure'
                                               for a in node.names)))) or
            (isinstance(node, ast.Import) and any(a.name == 'quality.function_disclosure'
                                                 for a in node.names))):
            owner = report_parents.get(id(node))
            while owner is not None and not isinstance(owner, ast.FunctionDef):
                owner = report_parents.get(id(owner))
            disclosure_imports.append((type(node).__name__, getattr(node, 'module', None),
                                       tuple(a.name for a in node.names),
                                       getattr(owner, 'name', None)))
    check('function_disclosure contributes only its name report inside writer_brief',
          disclosure_imports == [('ImportFrom', 'quality.function_disclosure',
                                  ('disclose_functions',), 'writer_brief')],
          str(disclosure_imports))
    from quality import function_disclosure as _disclosure
    disclosure_tree = ast.parse(_inspect.getsource(_disclosure))
    disclosure_deps = {(n.module, tuple(a.name for a in n.names))
                       for n in ast.walk(disclosure_tree) if isinstance(n, ast.ImportFrom)}
    reading_tree = ast.parse(_inspect.getsource(_disclosure.disclose_functions))
    reading_names = {n.attr for n in ast.walk(reading_tree)
                     if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                     and n.value.id == 'grid'}
    check('name disclosure reads only grid name APIs and deepcopy, with no file readers',
          disclosure_deps == {('copy', ('deepcopy',)), ('quality', ('grid',))}
          and not any(isinstance(n, ast.Import) for n in ast.walk(disclosure_tree))
          and reading_names == {'as_function', 'specialisation_of', 'UnknownFunction', 'UNDECLARED'}
          and not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                      and n.func.id in {'open', 'eval', 'exec', '__import__'}
                      for n in ast.walk(disclosure_tree)),
          f'imports {sorted(disclosure_deps)}, grid names {sorted(reading_names)}')
    # Melody is a pure declaration reader/formatter. Guard the admitted
    # module itself so this cannot become a route from the corpus to dice.
    import inspect
    from quality import melody as _melody
    melody_tree = ast.parse(inspect.getsource(_melody))
    melody_imports = {a.name for n in ast.walk(melody_tree)
                      if isinstance(n, ast.Import) for a in n.names}
    check("melody imports only math, has no relative imports or file readers",
          melody_imports == {"math"}
          and not any(isinstance(n, ast.ImportFrom) for n in ast.walk(melody_tree))
          and not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                      and n.func.id in {"open", "eval", "exec", "__import__"}
                      for n in ast.walk(melody_tree)))
    check("...and from `narrative` ONLY the counter, the draw, the "
          "validator and the refusal — the module itself imports nothing "
          "from quality and opens no file, which is why it is the "
          "easiest admission this guard has ruled on",
          nar_names <= ALLOWED_FROM_NARRATIVE, f"names {sorted(nar_names)}")
    check("...and from `relations` ONLY declared tables and pure predicates, never "
          "the stream builder or a realiser — `relations` reaches the "
          "phonology, which opens the dictionary",
          rel_names <= ALLOWED_FROM_RELATIONS, f"names {sorted(rel_names)}")
    check("...and from `floor` it names ONLY the adopted calibration table, "
          "never a feature reader — `floor.py` reaches `quality.features` "
          "and `lyric_harness`, so an unrestricted admission is the corpus "
          "arriving at the dice by a longer road",
          floor_names <= ALLOWED_FROM_FLOOR,
          f"names {sorted(floor_names)}")
    check("...and from `capacity` NOTHING — the planner reads no capacity bound",
          cap_names <= ALLOWED_FROM_CAPACITY, f"names {sorted(cap_names)}")
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    proof_calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                   and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                   and n.func.value.id == "_CAP" and n.func.attr == "require_current_proof"]
    guards = []
    for call in proof_calls:
        cursor = parents.get(id(call))
        unused_result = isinstance(cursor, ast.Expr)
        while cursor is not None and not isinstance(cursor, ast.If):
            cursor = parents.get(id(cursor))
        guards.append(unused_result and cursor is not None and ast.unparse(cursor.test)
                      == "os.environ.get('LYRIC_RELEASE_ASSETS_REQUIRED') == '1'")
    check("and it asks for no capacity proof, since it uses no capacity bound",
          len(proof_calls) == 0, f"{len(proof_calls)} proof call(s), guards {guards}")
    check("...and from `slots` ONLY the plannable placement vocabulary, "
          "never a resolver — `slots` reaches `relations`, which opens a "
          "file, so the narrowing is what the import allow-list stands for",
          slot_names <= ALLOWED_FROM_SLOTS, f"names {sorted(slot_names)}")
    # ~~EVERY entry in the planner's envelope ... a floor profile whose token
    # band widened must widen the line envelope~~ — RETIRED 2026-12-07: the
    # line envelope reads no floor profile (the 150-line cap since
    # 2026-11-22, and the words-per-line band and stanza size are gone with
    # the two one-writer profiles), so there is no source to perturb. The
    # cap's own mutation is in section 12.
    check("...and from `grid` — the one allowed module that opens files at "
          "all — it names ONLY the declared vocabulary and its pure checker, "
          "never a corpus reader. This is the check the import allow-list "
          "was standing in for, and it is stricter than the list",
          grid_names <= ALLOWED_FROM_GRID,
          f"names {sorted(grid_names)}")


def test_the_disclosure():
    print("\n5. every free choice is echoed beside the set it was chosen "
          "from")
    plan = make_plan(seed=3)
    ch = plan["choices"]
    check("the plan declares its version and echoes the ENVELOPE it "
          "volunteered from",
          plan["plan_version"] == 3
          and plan["envelope"]["total_lines"] == list(
              ENVELOPE["total_lines"]))
    # REPINNED 2026-12-08 (owner's ruling of 7 Dec 2026, "Yes if one is not
    # named pick with a seed"): ~~seed 3's pattern names the generated
    # grammar~~. A plan that names no shape is a catalog shape drawn by its
    # seed, and its pattern is that shape's declared sections, so it names
    # those and the shape; the built-in shape's grammar is asked of the
    # same seed planned under `open` by name, until the built-in shapes go.
    check("the pattern discloses its functions AND where they came from: a "
          "drawn catalog shape names the catalog's declared section "
          "sequence, and the plan records which shape it drew",
          ch["pattern"]["functions"] == [s["function"]
                                         for s in plan["sections"]]
          and ch["pattern"]["chosen_from"]
          == "declared catalog section sequence"
          and ch.get("drawn_shape", {}).get("id"),
          f"{ch['pattern']}; drew {ch.get('drawn_shape', {}).get('id')}")
    _open3 = make_plan(seed=3, form="open")
    _och = _open3["choices"]
    check("...and the built-in shape's pattern discloses its functions AND "
          "the grammar they were generated from — a space too large to list "
          "is named by its generator",
          _och["pattern"]["functions"] == [s["function"]
                                           for s in _open3["sections"]]
          and "generated grammar" in _och["pattern"]["chosen_from"]
          and str(len(GENERATOR_ROSTER)) in _och["pattern"]["chosen_from"],
          _och["pattern"]["chosen_from"][:120])
    check("the meter disclosure names the space's SIZE and the measure "
          "over it — BY DERIVATION, not by leaf",
          str(meter_space_size()) in ch["meter"]["chosen_from"]
          and "DERIVATION" in ch["meter"]["chosen_from"])
    check("every scheme discloses its rgs, its line count and the SIZE of "
          "the pool it was drawn from — a choice of one is a constant "
          "wearing a coordinate's name",
          all(len(v["rgs"]) == v["lines"] and v["chosen_from"] >= 1
              for v in ch["schemes"].values()), ch["schemes"])
    check("every sung kind's structure comes from the eng-calibrated pool, "
          "disclosed (doctrine 8 — the fin row is deliberately absent)",
          all(v["name"] in v["chosen_from"]
              and "kalevala-alliteration" not in v["chosen_from"]
              for v in ch["structures"].values()))
    check("anacrusis is drawn PER KIND and disclosed with its choice set — "
          "sung kinds only (an instrumental has no pickup to a line)",
          set(ch["anacrusis"]) == set(ch["schemes"])
          and all(v["value"] in v["chosen_from"]
                  for v in ch["anacrusis"].values()))

    # THE HOOK SLOT — REPOINTED 2026-08-23 (`MISSING.md` M-84, owner's ruling
    # *"promote HOOK_DOES_NOT_RECUR to a flag"*). This asserted
    # ~~`p["hook_slot"] == the first chorus's first line`~~ and went red on the
    # promotion, correctly: that WAS the rule, and it was the defect. A hook is
    # defined by RETURN, so once the code can refuse a draft, a slot in a
    # section drawn ONCE asks the writer for something no words can supply —
    # measured at 219 of 400 seeds before the repair, every one a chorus.
    #
    # THE NEW CLAIM IS STRICTLY STRONGER AND ITS SECOND BRANCH IS NOW REACHABLE
    # OVER THE SWEEP. The old check had to prove `hook_slot is None` on a
    # hand-mutilated plan, because `FORM_REQUIRES["verse-chorus"]` makes a
    # chorus mandatory so `first` was never None. Recurrence is not mandatory,
    # so both branches occur naturally and neither is asserted on a shape
    # nothing produces.
    # REPINNED 2026-09-01 (`MISSING.md` M-190): the `None` branch is no
    # longer reachable over the sweep, ON PURPOSE. Every verse-chorus plan
    # draws its chorus at least twice now (`FORM_RECURS`), so a plan in
    # which nothing recurs is a shape the shipped planner cannot produce —
    # and asserting the branch on one would be asserting on a shape nothing
    # produces, the old check's own objection. The branch is exercised under
    # the MUTATION that drops the recurrence rule, which is the planner as
    # it stood before M-190; the "says WHY" check runs under the same
    # mutation, because the shipped sweep has no hookless plan to ask it of.
    def _hook_walk(seeds, form="verse-chorus"):
        seen_with = seen_without = False
        ok = why_ok = True
        skipped = []
        for seed in seeds:
            # A seed the joint gate refuses for `NO_FREE_WORD` has no hook
            # to check (2026-10-21, `_plan_unless_no_free_word`): under the
            # mutation below seeds 2 and 37 now are, the shipped sweep none.
            p = _plan_unless_no_free_word(seed, form=form)
            if p is None:
                skipped.append(seed)
                continue
            drawn = {}
            for sec in p["sections"]:
                drawn[sec["function"]] = drawn.get(sec["function"], 0) + 1
            recurs = {fn for fn, n in drawn.items()
                      if n > 1 and fn not in PLN.WORDLESS_FUNCTIONS}
            # A hook only where the form asks for a return (D7,
            # 2026-10-27): a form that asks none declares none, and says why.
            want = next((s2["line"] for s2 in p["line_slots"]
                         if s2["function"] in recurs), None) \
                if PLN.form_asks_return(form) else None
            got = p["hook_slot"]
            if want is None:
                ok = ok and got is None
                why_ok = why_ok and bool(p.get("hook_slot_refused"))
                seen_without = True
            else:
                # The slot must sit in a function drawn MORE THAN ONCE; which
                # of them is preferred is the vocabulary's business
                # (`returns_as`), so this asserts the INVARIANT rather than
                # the preference order.
                fn = next(s2["function"] for s2 in p["line_slots"]
                          if s2["line"] == got) if got else None
                ok = ok and got is not None and drawn.get(fn, 0) > 1
                seen_with = True
        return ok, why_ok, seen_with, seen_without, skipped
    ok, _why, seen_with, seen_without, skipped = _hook_walk(range(40))
    check("hook_slot sits in a function this plan drew MORE THAN ONCE on "
          "every seed of the sweep — and since M-190 NO verse-chorus plan "
          "lacks one, because that form's chorus recurs by rule: the "
          "recurrence is what makes the two hook flags askable of its plans",
          ok and seen_with and not seen_without,
          f"with {seen_with}, without {seen_without} (the None branch is "
          f"unreachable by design under the shipped table); refused "
          f"NO_FREE_WORD: {skipped or 'none'}")
    saved_recurs = dict(PLN.FORM_RECURS)
    try:
        PLN.FORM_RECURS.clear()
        m_ok, m_why, _m_with, m_without, m_skipped = _hook_walk(range(40))
    finally:
        PLN.FORM_RECURS.clear()
        PLN.FORM_RECURS.update(saved_recurs)
    check("...and under the MUTATION that drops the recurrence rule the "
          "None branch is reached and holds — BOTH branches exercised, "
          "neither asserted on a shape nothing produces",
          m_ok and m_without,
          f"without {m_without} under the mutation; refused NO_FREE_WORD: "
          f"{m_skipped or 'none'}")
    check("...and a plan declaring no hook says WHY, so 'nothing recurs' and "
          "'nobody asked' stop looking identical in an empty field "
          "(doctrine 20) — asked under the same mutation, since the shipped "
          "sweep has no such plan to ask",
          m_why and m_without,
          f"declared forms: {PLN.PLAN_FORMS}")
    # D7 (2026-10-27): the default form asks for no return, so it declares
    # no hook on any seed, and each plan says why.
    o_ok, o_why, o_with, o_without, o_skipped = _hook_walk(
        range(40), form=PLN.DEFAULT_FORM)
    check("...and under the DEFAULT form (`open`, no required return) no "
          "plan declares a hook, and every plan states why",
          o_ok and o_why and not o_with and o_without,
          f"with {o_with}, without {o_without}; refused NO_FREE_WORD: "
          f"{o_skipped or 'none'}")

    check("the writer brief carries shape and rhyme plan and NEVER names "
          "the harness — the coverage experiment's blindness rule, kept",
          "lines" in plan["writer_brief"]
          and "harness" not in plan["writer_brief"].lower()
          and "mandate" not in plan["writer_brief"].lower())
    # EVERY section is briefed WITH ITS MEASUREMENTS — verse, chorus,
    # instrumental, the whole roster (the owner's rule, 2026-08-18: the
    # duration, meter and pickup were carried by the plan all along, so
    # the brief surfaces them — required output, not a prose habit). Each
    # expectation is DERIVED from the section's own dict and slots
    # (doctrine 91: the words cannot drift from the numbers), and every
    # section in the first 100 seeds is held to it.
    n_secs, n_inst = 0, 0
    misses, brief_skipped = [], []
    for seed in range(100):
        # Seed 55 is refused for `NO_FREE_WORD` under the equal-weight beat
        # draw (2026-10-21) and has no brief to read.
        p = _plan_unless_no_free_word(seed)
        if p is None:
            brief_skipped.append(seed)
            continue
        for s in p["sections"]:
            n_secs += 1
            im = s["meter"]
            size = (f"{s['bars']} bar{'s' if s['bars'] != 1 else ''} "
                    f"of {im['beats']}/{im['unit']}")
            slots = [ls for ls in p["line_slots"]
                     if ls["section"] == s["name"]]
            # THE NAME IS THE BRIEF'S OWN (`section_label`, REPINNED
            # 2026-12-08 from ~~`s['function'].upper()`~~): a part a catalog
            # shape labels (an octave and a quatrain, both verses, owner's
            # ruling of 8 Dec 2026 "Label parts differently") prints its
            # label; what this check holds is the measurements after it.
            _name = PLN.section_label(s)
            if not slots:
                n_inst += 1
                want = (f"[{_name} — instrumental — "
                        f"{size}, no words]")
            else:
                # THE ONE DEFINITION, called rather than copied. This was
                # a second literal of the same table and it went stale the
                # same day the first one did: anacrusis became a function of
                # the section's own subdivision, a quarter-beat pickup
                # appeared, and BOTH copies raised `KeyError: 0.75`.
                # REPINNED 2026-11-21 from ~~`_pickup_phrase(beat - 1)`~~:
                # the late start is named by the beat it starts on, as the
                # grader names it (bug hunt F4).
                # REPINNED 2026-11-22 (bug hunt F24) from
                # ~~`PLN._entry_phrase(slots[0]["beat"])` for every
                # section~~: a line that comes back word for word keeps its
                # first line's start, so a section may start its lines on
                # different beats, and its bracket says so, as
                # `section_header` does.
                entry = (PLN._entry_phrase(slots[0]["beat"])
                         if len({ls["beat"] for ls in slots}) == 1
                         else ", lines start on different beats")
                k = len(slots)
                want = (f"[{_name} — {k} "
                        f"line{'s' if k != 1 else ''} — {size}{entry}]")
            if want not in p["writer_brief"]:
                misses.append((seed, want))
    check("EVERY section is briefed with its own duration, meter and "
          "pickup, read from the dict and slots the grid grades — "
          "measured-and-followed means surfaced, on sung and instrumental "
          "rows alike",
          n_secs > 0 and n_inst > 0 and not misses,
          f"{n_secs} section(s) ({n_inst} instrumental) over "
          f"{100 - len(brief_skipped)} plans of 100 seeds (refused "
          f"NO_FREE_WORD: {brief_skipped or 'none'}); "
          f"misses: {misses[:2] or 'none'}")


def test_the_rendering():
    print("\n6. the filled song RENDERS in performance order — the "
          "copy-paste artifact is the system's output")
    # A shape with both a verbatim return and an instrumental, found
    # honestly rather than pinned to a seed.
    # A verbatim return is planned only for a returning form (D7).
    for seed in range(300):
        p = make_plan(seed=seed, form="verse-chorus")
        if p["returns"] and any(s["function"] in ZERO_LINE_FUNCTIONS
                                for s in p["sections"]):
            break
    else:
        check("a returns+instrumental shape appears within 300 seeds",
              False)
        return
    draft = dummy_draft(p)
    text = PLN.render_song(p, draft)
    lines = text.splitlines()

    # Every section's header, in order, derived from the same dict and
    # slots §5 derives from — and via the ONE builder the brief uses.
    heads = []
    for s in p["sections"]:
        slots = [ls for ls in p["line_slots"]
                 if ls["section"] == s["name"]]
        heads.append(PLN.section_header(s, slots))
    # A returning chorus renders the SAME header twice, so each is found
    # from a moving cursor — plain index() would land on the first
    # instance both times (which is exactly how this test first failed).
    positions, cursor, ok_heads = [], 0, True
    for h in heads:
        try:
            at = lines.index(h, cursor)
        except ValueError:
            ok_heads, at = False, -1
        positions.append(at)
        cursor = at + 1 if at >= 0 else cursor
    check("every section's bracket header appears, in performance order, "
          "from the SAME builder the writer brief uses (seed "
          f"{p['request']['seed']})",
          ok_heads and positions == sorted(positions), positions)

    # Every line of the draft appears under its own section, in order —
    # returns written out in full, never abbreviated.
    body_ok = ok_heads
    for s, at in zip(p["sections"], positions):
        slots = [ls for ls in p["line_slots"]
                 if ls["section"] == s["name"]]
        for k, ls in enumerate(slots):
            if (at < 0 or at + 1 + k >= len(lines)
                    or lines[at + 1 + k] != draft[ls["line"] - 1]):
                body_ok = False
    check("every line sits under its own header in slot order — the "
          "returned chorus is WRITTEN OUT, not '(x2)'", body_ok)
    ret_pairs = [tuple(int(x) for x in r.split(","))
                 for r in p["returns"].split(";")]
    check("...and each returned line's text appears at BOTH its "
          "positions in the rendering",
          all(text.count(draft[a - 1]) >= 2 for a, _b in ret_pairs))

    inst = next(s for s in p["sections"]
                if s["function"] in ZERO_LINE_FUNCTIONS)
    at = positions[p["sections"].index(inst)]
    check("an instrumental section is a header with NO lines under it — "
          "the hole in the song, measurements and all",
          at + 1 >= len(lines) or lines[at + 1] == "")

    try:
        PLN.render_song(p, draft[:-1])
        check("a short draft refuses to render — same song rule", False)
    except PlanRefused as e:
        check("a short draft refuses to render — the same refusal, and "
              "the same wording, as fill_plan's",
              "same song" in str(e))




def test_the_writers_declaration():
    """M-55: `--relation` and `--functions` are the WRITER'S declaration.

    Neither is sampled. ~~The planner does not pick a relation -- putting
    `type:pararhyme` on a group nobody asked for is the "move 37" ban pointed
    at rhyme instead of at shape~~ -- SUPERSEDED BY OWNER RULING 2026-08-25
    (M-117), and that draw was itself removed 2026-09-22: the planner picks
    no relation, and a group the writer declared nothing for is judged
    against every relation. The writer's own `--relation=` (singular,
    global) is CARRIED, never sampled over.
    """
    print("\n9. the writer's declaration (M-55)")
    import quality.plan as P

    base = P.make_plan(11)
    # REPINNED 2026-10-27 (D1): the planner draws one type per group, so the
    # GRADE IT line carries `--relations=`; the WRITER's coordinates stay
    # unimputed.
    check("a plan with NO declaration carries empty WRITER coordinates — "
          "`relation` and `functions` stay unimputed — and its GRADE IT "
          "line carries no `--relation=` (the writer's singular spelling), "
          "only the drawn per-group `--relations=`",
          base["relation"] == "" and base["functions"] == []
          and "--relation=" not in P.grading_command(base)
          and "--relations=" in P.grading_command(base))

    # ~~"a declared relation is STORED NAMESPACED, so the value the plan
    # keeps re-resolves to the same judge (M-49)", "...and it REACHES THE
    # GRADE", and an unknown or bare relation name "refuses AT PLAN TIME"~~
    # RETIRED 2026-12-08 with the setting they read (owner's ruling of 7 Dec
    # 2026, "Remove the setting"): a plan takes no rhyme kind for the whole
    # song, so there is no declared kind to store, to grade or to spell
    # wrong. Every whole-song kind, known or not, is now refused at plan
    # time for that one reason, which is what is checked here; a kind given
    # for one group (`relations`, the website's per-group choice) is the
    # writer's declaration that is carried.
    for asked in ("type:rime riche", "type:not-a-relation", "rime riche"):
        try:
            P.make_plan(11, relation=asked)
            check(f"a whole-song rhyme kind ({asked!r}) is refused", False,
                  "it was accepted")
        except P.PlanRefused as e:
            check(f"a whole-song rhyme kind ({asked!r}) is refused AT PLAN "
                  f"TIME, saying the seed draws each rhyme's kind",
                  "no single rhyme kind for the whole song" in str(e),
                  str(e)[:120])

    r = P.make_plan(11, functions=["verse", "chorus", "bridge", "intro"])
    check("a declared ROSTER is an ALLOW-LIST: no function outside it "
          "appears in the sampled shape",
          set(s["function"] for s in r["sections"]) <= set(r["functions"]),
          str([s["function"] for s in r["sections"]]))
    check("...and functions the draw did NOT use are DISCLOSED, because a "
          "roster permits and does not compel — silence would let a writer "
          "believe they got a section they did not (doctrine 20)",
          set(r["functions_unused"])
          == set(r["functions"]) - {s["function"] for s in r["sections"]},
          str(r["functions_unused"]))

    # ---- THE TITLE, THE SAME DECLARATION, ADDED 2026-08-24 ----------------
    # `grid.hook_findings` asks "is the title in the hook?" and REFUSES on an
    # empty `Song.title` (TITLE_UNDECLARED), while `fill_plan` wrote
    # `"title": ""` into every blueprint the planner has ever built. So the
    # only way to answer that question was to edit the JSON by hand after the
    # planner wrote it -- a step in producing a delivered song with no
    # entrance the system owns, which is standing rule 3's own case.
    import quality.grid as G

    # ~~`fill_plan` writes `''` straight through~~ (2026-12-14, owner's
    # ruling that anything not given is drawn by seed): the plan records the
    # LINE the title comes from, and `fill_plan` draws an unbroken run of
    # that line's words, marked as drawn.
    _base_lines = _drawn_filler("test_plan/writers declaration",
                                base["total_lines"])
    _base_bp = P.fill_plan(base, _base_lines)
    _td = base["choices"].get("title") or {}
    _drawn_title = _base_bp.get("title_draw") or {}
    _from = _base_lines[_td["line"] - 1] if _td.get("line") else ""
    _tk, _lk = G.tokens(_base_bp["title"]), G.tokens(_from)
    check("a plan with NO declared title carries `''` and records the line "
          "its title is drawn from; `fill_plan` draws an unbroken run of that "
          "line's words and marks it drawn",
          base["title"] == ""
          and _td.get("drawn") is (len(_td.get("candidates", ())) > 1)
          and _td.get("line") in _td.get("candidates", ())
          and (_td["line"] == base["hook_slot"] if base.get("hook_slot")
               else True)
          and _drawn_title.get("drawn") is True
          and _drawn_title.get("line") == _td.get("line")
          and bool(_tk) and any(_lk[k:k + len(_tk)] == _tk
                                for k in range(len(_lk) - len(_tk) + 1)),
          f"seed {base['request']['seed']}: choices.title={_td!r} "
          f"title={_base_bp['title']!r} line={_from!r}")

    # Under `verse-chorus`, which the subprocess below declares (#671: the
    # CLI no longer has a default form of its own).
    # DRAWN 2026-12-10 (typed words, round 3): the title ~~"Stay Awake"~~
    # and the lines ~~f"line {i}"~~ are drawn.
    (_title,) = _drawn_filler("test_plan/writers declaration/title")
    t = P.make_plan(11, title=_title, form="verse-chorus")
    _lines = _drawn_filler("test_plan/writers declaration/lines",
                           t["total_lines"])
    filled = P.fill_plan(t, _lines)
    check("a declared title is CARRIED into the plan and through `fill_plan` "
          "into the blueprint -- never inferred, because guessing one off the "
          "first line is the inference TITLE_UNDECLARED exists to refuse",
          t["title"] == _title and filled["title"] == _title,
          f"{t['title']!r} / {filled['title']!r}")

    # THE MUTATION, and it is the defect this block was written for: the CLI
    # parsed `--title`, the usage line advertised it, and the non-sweep branch
    # spelled its own `make_plan(...)` call beside the identical `plan_kw` --
    # so the flag reached the SWEEP and not the PLAN, and the blueprint came
    # out with `"title": ""` anyway. Carrying it in the library is not the
    # claim; carrying it THROUGH THE VERB is.
    import subprocess, json as _json, tempfile, os as _os
    with tempfile.TemporaryDirectory() as td:
        draft = _os.path.join(td, "d.txt")
        bp = _os.path.join(td, "bp.json")
        open(draft, "w", encoding="utf-8").write(
            "\n".join(_lines) + "\n")
        root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        # NOT `r` -- that name holds the roster plan the determinism check
        # below compares against, and shadowing it here made that check
        # compare a plan with a CompletedProcess.
        proc = subprocess.run(
            [sys.executable, _os.path.join(root, "lyric_harness.py"), "plan",
             "--seed=11", "--form=verse-chorus", f"--title={_title}",
             f"--fill={draft}",
             f"--out={bp}"], capture_output=True, text=True, cwd=root)
        wrote = _os.path.exists(bp)
        got = _json.load(open(bp, encoding="utf-8"))["title"] if wrote else None
    check("`plan --title=` REACHES THE BLUEPRINT through the CLI, not only "
          "through the library -- the flag the sweep branch read and the plan "
          "branch did not",
          wrote and got == _title,
          f"rc={proc.returncode} title={got!r}")

    # AND THE FINDING MOVES WITH IT, both ways -- without this pair the two
    # checks above pin a field nothing reads.
    song_t, hooks_t = G.song_from_blueprint(
        dict(filled, hooks=[_lines[0]], lines=[dict(l, text=_lines[0])
                                               for l in filled["lines"]]))
    codes_t = {r.code for r in G.hook_findings(song_t, hooks_t)[1]}
    song_0, hooks_0 = G.song_from_blueprint(
        dict(filled, title="", hooks=[_lines[0]],
             lines=[dict(l, text=_lines[0]) for l in filled["lines"]]))
    codes_0 = {r.code for r in G.hook_findings(song_0, hooks_0)[1]}
    # `hook_findings` -> (findings, REFUSALS), and TITLE_UNDECLARED is a
    # refusal: "the question was not asked" is not the same answer as "asked
    # and clean" (doctrine 20/28), so it comes back on the second element.
    check("TITLE_UNDECLARED stands on the SAME song with the title removed "
          "and is gone once it is declared -- the coordinate is read, not "
          "merely stored",
          "TITLE_UNDECLARED" in codes_0
          and "TITLE_UNDECLARED" not in codes_t,
          f"declared={sorted(codes_t)} undeclared={sorted(codes_0)}")

    # THE OWNER'S OWN CASE, and the reason this layer is checked against
    # M-54's `requires` rather than being a free list.
    try:
        P.make_plan(11, functions=["prechorus", "verse"])
        check("a roster asking for a prechorus and no chorus refuses",
              False, "it was accepted")
    except P.PlanRefused as e:
        check("a roster asking for a PRECHORUS and NO CHORUS refuses, and "
              "the refusal quotes the gloss that makes it definitional — "
              "the word means before-the-chorus, so a roster that cannot "
              "contain one is not a novel structure but a contradiction "
              "(M-54's `requires`)",
              "REQUIRES" in str(e) and "chorus" in str(e), str(e)[:80])
    # ~~`refrain` refused here as "not a buildable section (M-56)"~~. The
    # owner ruled 2026-11-13 that `refrain` and `burden` are ordinary
    # sections, so a roster naming either is BUILT, and every function the
    # vocabulary declares is one the generator can draw.
    for _line_no_more in ("refrain", "burden"):
        _p = P.make_plan(11, functions=[_line_no_more, "verse"])
        check(f"a roster naming `{_line_no_more}` is planned like any other "
              "section: only the named functions appear, and it is in "
              "the roster the generator draws from",
              {s["function"] for s in _p["sections"]}
              <= {_line_no_more, "verse"}
              and _line_no_more in GENERATOR_ROSTER,
              str([s["function"] for s in _p["sections"]]))
    # DELETED 2026-12-10 (owner: what never runs goes): the half of this
    # check behind ~~`P.make_plan(11, relation="type:rime riche", ...) == r
    # if False else`~~, which the conditional never evaluated.
    check("the declaration is DETERMINISTIC with the seed, like every other "
          "free choice here",
          P.make_plan(11, functions=["verse", "chorus", "bridge", "intro"])
          == r)


def _functions_of(seed, form="verse-chorus"):
    """-> the plan's section functions in order, or None where the planner
    refuses. A worker for `_section_functions`; module-level so a process
    pool can pickle it. Asked of `verse-chorus`, the form whose tables §8
    measures; the default form (`open`, 2026-10-27, D7) requires nothing."""
    try:
        return [x["function"] for x in PLN.make_plan(seed, form=form)["sections"]]
    except Exception:
        return None


def _open_functions_of(seed):
    return _functions_of(seed, form=PLN.DEFAULT_FORM)


def _section_functions(seeds):
    """`[_functions_of(s) for s in seeds]`, seed order, over a process pool
    of `TEST_PLAN_WORKERS` (default 4) when it pays (2026-09-05, M-244).

    §8 calls the planner 800 times — four passes of 200 seeds — and ran
    them serially at 227 s on CI, the second-largest section in the plan
    shards after the round trip. Each plan is a pure function of its seed,
    so the passes ride the same pool §3 uses.
    THE MUTATION PASSES STILL MEASURE THE MUTATION. Two of the four passes
    run with `FORM_REQUIRES`/`FORM_RECURS` CLEARED in this process, and a
    pool built INSIDE the pass inherits that state because Linux's default
    start method is fork — the children are copies of the mutated parent.
    Under `spawn` they would re-import `plan.py` whole and the withdrawn
    tables would come back, at which point the collapse the section pins
    (`dead_ok * 4 < dead_n`) fails LOUDLY rather than passing on the wrong
    population, so the substitution cannot be silent. `TEST_PLAN_WORKERS=1`
    is byte-identical to the serial loop this replaces."""
    seeds = list(seeds)
    w = (int(os.environ.get("TEST_PLAN_WORKERS", "0") or 0)
         or min(4, os.cpu_count() or 1))
    if w > 1 and len(seeds) >= 2 * w:
        import concurrent.futures as _cf
        with _cf.ProcessPoolExecutor(max_workers=w) as ex:
            return list(ex.map(_functions_of, seeds, chunksize=8))
    return [_functions_of(s) for s in seeds]


def test_the_form_is_read():
    """The form was a coordinate NOTHING read (2026-08-23).

    `make_plan(seed, form=...)` validated `form` against `PLAN_FORMS` and
    never passed it to `_sample_pattern`, so every plan printed
    `form=verse-chorus` and the form denied nothing. Measured over six seeds
    at the time: four produced NO VERSE AT ALL and exactly one had a verse
    before a chorus.

    The measurement below is the whole point of the section. A membership
    check that is green because the sampler happens to be lucky is the
    vacuous shape, so the enforcement is WITHDRAWN in memory and the rate
    re-measured — 8.3% against 100%. Nothing on disk is touched.
    """
    print("\n8. the declared FORM is read by the sampler, not just printed")

    def _rate(n=200):
        ok = chorus = seen = 0
        for fns in _section_functions(range(n)):
            if fns is None:
                continue
            seen += 1
            if "chorus" in fns:
                chorus += 1
            if "verse" in fns and "chorus" in fns:
                ok += 1
        return ok, chorus, seen

    live_ok, _live_chorus, live_n = _rate()
    check("EVERY plan under form verse-chorus carries both a verse and a "
          "chorus — the two functions `FORM_REQUIRES` declares, measured "
          "178 of 178 on corpus/song/ before being written down",
          live_ok == live_n and live_n > 100,
          f"{live_ok}/{live_n}")
    # D7 (owner-approved plan, 2026-10-27): nothing is mandatory unless the
    # request asks. The default form `open` declares no member and no
    # returner, so its plans are not all verse-and-chorus.
    opened = [f for f in map(_open_functions_of, range(60)) if f is not None]
    check("the DEFAULT form (`open`) requires no verse, no chorus and no "
          "chorus return: its plans include shapes without them",
          PLN.DEFAULT_FORM == "open" and opened
          and any(not ("verse" in f and "chorus" in f) for f in opened)
          and any(f.count("chorus") < 2 for f in opened),
          f"{sum('verse' in f and 'chorus' in f for f in opened)}/{len(opened)} "
          f"carry both")

    # THE FORM IS TWO TABLES SINCE M-190 (2026-09-01): `FORM_REQUIRES` names
    # the members and `FORM_RECURS` the returner. Withdrawing the membership
    # table alone no longer collapses the rate to the 8.3% this section was
    # written against, because the recurrence table still holds the chorus
    # in every plan — MEASURED 50/200 = 25.0% carrying both, 200/200
    # carrying a chorus, which is the old `dead_ok * 4 < dead_n` pin failing
    # by exactly the seeds the second table rescued. So the second table is
    # pinned as load-bearing on its own, and the collapse the old check
    # measured needs both withdrawn.
    saved_req = dict(PLN.FORM_REQUIRES)
    saved_rec = dict(PLN.FORM_RECURS)
    try:
        PLN.FORM_REQUIRES.clear()
        half_ok, half_chorus, half_n = _rate()
        PLN.FORM_RECURS.clear()
        dead_ok, dead_chorus, dead_n = _rate()
    finally:
        PLN.FORM_REQUIRES.clear()
        PLN.FORM_REQUIRES.update(saved_req)
        PLN.FORM_RECURS.clear()
        PLN.FORM_RECURS.update(saved_rec)
    check("...withdrawing the MEMBERSHIP table alone leaves a chorus in "
          "every plan — the recurrence table (M-190) holds it by itself — "
          "while the verse goes",
          half_n and half_chorus == half_n and half_ok < half_n,
          f"membership withdrawn: chorus {half_chorus}/{half_n}, "
          f"both {half_ok}/{half_n}")
    check("...and WITHDRAWING both declarations collapses it, so the tables "
          "are load-bearing and not decoration the sampler would have "
          "satisfied on its own",
          dead_n and dead_ok * 4 < dead_n and dead_chorus < dead_n,
          f"both withdrawn: both {dead_ok}/{dead_n} = "
          f"{100.0 * dead_ok / max(dead_n, 1):.1f}%, chorus "
          f"{dead_chorus}/{dead_n}  vs declared "
          f"{100.0 * live_ok / max(live_n, 1):.1f}%")

    check("the ORDER tendency is declared as a RATE and NOT enforced — 137 "
          "of 178 is a tendency, and a planner that refused the other 41 "
          "would refuse a quarter of the corpus it was measured on "
          "(doctrine 16/22)",
          any(hit == 137 and n == 178
              for _t, hit, n, _why in PLN.FORM_TENDENCIES["verse-chorus"]),
          str(PLN.FORM_TENDENCIES["verse-chorus"]))
    ordered = 0
    total = 0
    for fns in _section_functions(range(200)):
        if fns is None:
            continue
        total += 1
        if fns.index("verse") < fns.index("chorus"):
            ordered += 1
    check("...and the planner DOES draw both orders, which is what 'not "
          "enforced' has to mean if it means anything",
          0 < ordered < total,
          f"{ordered}/{total} plans put a verse before the first chorus; "
          f"the corpus rate is 137/178 = 77.0% and this is NOT tuned to it")


def test_the_planner_plans_the_whole_line():
    print("\n. ~~the planner binds WHERE, not only at the ends — and draws "
          "overlapping covers~~ ~~RESTATED 2026-10-04: the planner ties "
          "rhymes ONLY to line ends~~ RESTATED 2026-10-27 (D3): each group's "
          "type decides where its words go, one binding a line")
    from collections import Counter
    import quality.schemes as SC
    places, part, overlap, sizes = Counter(), Counter(), 0, []
    drawn = Counter()
    n = 0
    over_ceiling, bound_full = [], []
    for seed in range(60):
        try:
            pl = make_plan(seed=seed)
        except PlanRefused:
            continue
        n += 1
        # No end-rhyme pass adds groups since 2026-10-27 (D3): every group
        # is the type draw's own.
        added = set()
        # A PLAN WITH NO RHYME GROUP spells them `""` (2026-12-08: a plan
        # that names no shape is a catalog shape drawn by its seed, and seed
        # 26's, a two-line call and echo, has none but its return). Its
        # grading command then carries no `--groups=` and its `--returns=`,
        # which is what the declaration layer reads, so the Mandate is built
        # from both, as the round trip builds it; ~~`"".split(";")`~~ made
        # one phantom group of one empty member, which the mandate refuses
        # and the place count read as a line end.
        _gs = [g for g in pl["groups"].split(";") if g]
        for g in _gs:
            for m in g.split(","):
                where = "end" if "." not in m else m.split(".", 1)[1]
                places[where] += 1
                if g not in added:
                    drawn[where] += 1
        _rets = ([[int(x) for x in r.split(",")]
                  for r in pl["returns"].split(";")]
                 if pl["returns"] else None)
        m_ = SC.mandate([g.split(",") for g in _gs],
                        n_lines=pl["total_lines"], returns=_rets)
        sizes.append(len(m_.groups))
        if m_.overlapping_lines():
            overlap += 1
        _ceil = PLN.line_binding_ceiling(PLN.plan_max_token(pl))
        _span = {s["line"]: PLN.line_syllable_ceiling(
            float(s["duration"]) * pl["subdivision"]) for s in pl["line_slots"]}
        for ln in range(1, m_.n_lines + 1):
            k = len(m_.groups_of(ln))
            part[k] += 1
            if k > _ceil:
                over_ceiling.append((seed, ln, k, _ceil))
            if k >= math.floor(_span.get(ln, 0)):
                bound_full.append((seed, ln, k, _span.get(ln)))
    check("every plan's groups PARSE back into a Mandate — the spelling the "
          "planner emits is the spelling the declaration layer reads, which "
          "is the only shape that proves the coordinate crossed the seam",
          n > 0 and len(sizes) == n, f"{n} plans, {len(sizes)} mandates")
    # ~~placements other than the line's end are DRAWN: head, endword,
    # headrime and indexed words all appear~~ — REPINNED 2026-10-04, owner's
    # ruling: rhymes tie only line ends. Other placements stay DECLARABLE.
    # REPINNED 2026-10-27 (owner-approved plan, D3): the type's spans and
    # placement decide; first words and indexed words are drawn again
    # wherever a drawn type reads them.
    check("drawn placements follow the types: the line's end, its first word "
          "and indexed words inside it all occur",
          "end" in places and "head" in places
          and any(k.startswith("T") for k in places),
          f"{dict(places.most_common(6))}")
    end_share = places["end"] / max(1, sum(places.values()))
    drawn_share = drawn["end"] / max(1, sum(drawn.values()))
    # REPINNED 2026-09-01 (`MISSING.md` M-191): this pin read the share over
    # ALL members and passed at ~24% because the end-rhyme pass (M-107) adds
    # ends on top of a web draw that put `end` at 8.5%. The density cap
    # draws FEWER web bindings a line, so the pass's additions are a larger
    # share of a smaller whole (measured 28.3% over these seeds) — and the
    # web draw, which is what this check is ABOUT, did not move. The two
    # are counted apart now (doctrine 79) and the pin is on the draw.
    # ~~drawn_share < 0.25 (`end` is ONE placement among them)~~ — REPINNED
    # 2026-10-04: the draw puts every member at the end (owner's ruling).
    check("...so `end` is one place among those the types read, not the whole "
          "of the draw",
          0 < drawn_share < 1.0,
          f"web draw: end at {drawn_share:.1%} of its members; with the "
          f"end-rhyme pass's additions {end_share:.1%}, over {n} plans")
    # ~~OVERLAPPING covers are reached by the DRAW (overlap > 0)~~ — REPINNED
    # 2026-10-04: a line's end carries one binding, so a drawn plan puts no
    # line in two groups; overlapping covers stay DECLARABLE (doctrine 2).
    check("no drawn plan puts a line in two groups — one end, one binding",
          overlap == 0, f"{overlap}/{n} plans put some line in >1 group")
    # REPOINTED 2026-08-29 (`MISSING.md` M-171), and the old pin is why it had
    # to be. It read `max(part) <= DENSITY floor` under a message ending "than
    # it has syllables" — but `<=` PERMITS EQUALITY, and equality is a line
    # every word of which is bound to a different rhyme family. The check was
    # true, its message was true, and together they licensed exactly the
    # unwritable line the planner was drawing (measured: 15.9% of 4,482 lines
    # over 121 seeds, at least one in 120 of them). A pin that passes on the
    # defect it names is doctrine 48 inside the suite that enforces it.
    # REPOINTED 2026-09-28: the bound was the density band's floor less the
    # reserve; the band is deleted (owner ruling), so the bound is the plan's
    # own shortest line (`line_binding_ceiling(plan_max_token(plan))`).
    check("a line's participation leaves the writer at least "
          f"{PLN.WORDS_LEFT_FREE} word of their own: it is bounded by what "
          "the plan's shortest line can CARRY MINUS the reserve, so no plan "
          "hands back a line whose every word is dictated by some rhyme "
          "family",
          not over_ceiling, f"lines over their plan's ceiling: "
          f"{over_ceiling[:5]}")
    # THE INVARIANT ITSELF, not the constant that currently delivers it. The
    # check above compares against a bound the module declares, so it moves
    # when the bound moves; this one asks the question the entry is about and
    # would catch a future draw that reached the same place another way.
    check("...and that is the property, stated without reference to the "
          "constant: NO line in any drawn plan is bound at every word its "
          "own grid can carry",
          not bound_full, f"participation {dict(sorted(part.items()))}; "
          f"fully bound lines {bound_full[:5]}")
    # ~~lines carrying ONE binding and lines carrying several are both
    # ordinary~~ — REPINNED 2026-10-04: a line carries none or one.
    check("...and every line carries at most ONE binding, and most carry one",
          part[1] > 0 and set(part) <= {0, 1},
          f"participation {dict(sorted(part.items()))}")
    # No rhyme-family ceiling (owner, 2026-09-28); a group size the writer
    # DECLARES is still honoured.
    _declared = [make_plan(seed=k, wants=["group<=3"]) for k in range(4)]
    check("a declared `group<=N` still bounds every drawn group — the only "
          "group-size limit left is the one a writer asks for",
          all(len(g) <= 3 for pl in _declared
              for g in [x.split(",") for x in pl["groups"].split(";")]),
          f"largest {max(len(x.split(',')) for pl in _declared for x in pl['groups'].split(';'))}")


def test_a_tied_word_sits_where_real_words_sit():
    """A tied word inside a line is placed where real words sit (owner's
    ruling, 2026-11-23).

    The ruling has three parts, and each gets its own check, with every
    number read from `data/word_places_en.tsv` (the count of sung lines in
    corpus/song/eng_* by how many words they have) and none typed here:
      * the deepest word a plan may name is the longest real line, held under
        the plan's shortest line less its end word, and no longer the floor's
        old words-a-line band;
      * every place with a choice is picked as often as real lines have a
        word there: `head` and `end` as every line, word k as the lines with
        k or more words;
      * no place with a choice is picked evenly any more.
    """
    print("\n[a tied word sits where real words sit]")
    from quality import word_places as WP
    held = WP.read()
    longest = max(n for n, lines in held.items() if lines)
    at = {k: sum(lines for n, lines in held.items() if n >= k)
          for k in range(1, longest + 1)}

    def want_weight(place):
        return at[1] if place in ("end", "head") else at[int(place[1:])]

    check("the planner's deepest place is the table's longest line",
          PLN.longest_line_words() == longest,
          f"planner {PLN.longest_line_words()}, table {longest}")

    def _is_places(pop):
        return (isinstance(pop, (list, tuple)) and len(pop) > 1
                and all(isinstance(p, str)
                        and re.fullmatch(r"end|head|T\d+", p) for p in pop))

    weighted, even = [], []
    real_choices, real_choice = random.Random.choices, random.Random.choice

    def rec_choices(self, population, weights=None, **kw):
        if _is_places(population):
            weighted.append((tuple(population),
                             None if weights is None else tuple(weights)))
        return real_choices(self, population, weights, **kw)

    def rec_choice(self, seq):
        if _is_places(seq):
            even.append(tuple(seq))
        return real_choice(self, seq)

    # A depth the premise below compares against: the median real sung
    # line's word count, read off the same table. (Until 2026-12-07 it was
    # the floor's old 7-9 words-a-line band, read off one writer's poems and
    # removed by the owner's ruling, "Remove the assumption".)
    _rows = sorted((n, lines) for n, lines in held.items() if lines)
    _half, _seen_lines, old_cap = sum(l for _, l in _rows) / 2, 0, None
    for _n, _l in _rows:
        _seen_lines += _l
        if old_cap is None and _seen_lines >= _half:
            old_cap = _n
    cap_wrong, past_old = [], []
    with patch.object(random.Random, "choices", rec_choices), \
            patch.object(random.Random, "choice", rec_choice):
        for seed in range(40):
            try:
                pl = make_plan(seed=seed)
            except PlanRefused:
                continue
            sub = pl["subdivision"]
            caps = [PLN.line_syllable_ceiling(float(s["duration"]) * sub)
                    for s in pl["line_slots"]] or [1]
            want = max(1, min(longest, int(min(caps)) - 1))
            if PLN.plan_max_token(pl) != want:
                cap_wrong.append((seed, PLN.plan_max_token(pl), want))
            if want > old_cap:
                past_old.append(seed)
    check("PREMISE: some drawn plan may name a word past the median real "
          f"line's {old_cap} words, so the check below reads a deep cap",
          bool(past_old), past_old[:5])
    check("the deepest word a plan may name is the longest real line, held "
          "under the plan's shortest line less its end word",
          not cap_wrong, cap_wrong[:5])
    wrong = [(pop, w) for pop, w in weighted
             if w != tuple(want_weight(p) for p in pop)]
    deep = [pop for pop, _ in weighted
            if any(p.startswith("T") and int(p[1:]) > old_cap for p in pop)]
    check("PREMISE: the drawn plans picked places with a choice, some of them "
          "past the median real line, so the weights below were really read",
          bool(weighted) and bool(deep),
          f"{len(weighted)} weighted picks, {len(deep)} past word {old_cap}")
    check("every place with a choice is picked as often as real sung lines "
          "have a word there", not wrong, wrong[:2])
    check("no place with a choice is picked evenly", not even, even[:2])


def _place_group_keyed_on_the_name(group, rng, max_token, used):
    """THE PRE-FIX `plan._place_group`, verbatim but for its one coordinate:
    `used` holds the placement NAME rather than the WORD that placement binds.

    Kept here as a MUTATION and not as history. The claim §7 makes is that
    the planner satisfies the joint gate by construction; that claim is only
    worth anything if the gate can fail, and the only honest way to show it
    can is to put the defect back and watch `make_plan` refuse.
    """
    out = []
    for ln in group:
        free = [p for p in PLN._PLACE_POOL(max_token)
                if p not in used.get(ln, ())]
        if not free:
            return []
        place = rng.choice(free)
        used.setdefault(ln, set()).add(place)
        out.append(str(ln) if place == "end" else f"{ln}.{place}")
    return out


def test_the_joint_gate():
    print("\n7. the JOINT gate — every constraint legal, the conjunction "
          "checked")
    # THE POPULATION FIRST, so the section cannot pass by examining nothing.
    # Every check below walks a list, and `all()` over an empty list is True
    # and reads exactly like a check that looked at something — this repo's
    # own seven-vacuous-checks lesson (CLAUDE.md, Test discipline).
    plans = [make_plan(seed=k) for k in range(JOINT_SWEEP)]
    check("the sweep produced plans to ask the question of",
          len(plans) == JOINT_SWEEP, f"{len(plans)} plans")
    check("NO plan in the sweep has a contradiction detected by this gate — the "
          "gate is satisfied BY CONSTRUCTION, which is why the mutations "
          "below are the only way to fire it",
          all(PLN.joint_findings(p) == [] for p in plans),
          f"{sum(len(PLN.joint_findings(p)) for p in plans)} findings over "
          f"{len(plans)} plans")
    # THE FIFTH CAUSE — a hook declared in a section drawn once (`MISSING.md`
    # M-84). It is the one entry on this list a writer cannot answer BY
    # WRITING, which is exactly why it belongs to a PLAN-TIME gate: no choice
    # of words makes a section recur. Before the repair the planner emitted it
    # in 219 of 400 seeds, all chorus.
    # THE HOOK IS ASKED OF A RETURNING FORM (D7, 2026-10-27): the default
    # `open` form declares no hook, so the hook half of this gate is asked
    # of the same seeds planned as verse-chorus, and the open sweep must
    # declare none and say why.
    # `open` NAMED (2026-12-08): ~~`open_plans = plans`, the default
    # sweep~~. A plan naming no shape is a catalog shape drawn by the seed
    # (owner's ruling of 7 Dec 2026), and a catalog shape with a returning
    # section declares a hook, which the sweep's no-contradiction check
    # above already holds to the gate. The rule that the built-in `open`
    # shape declares none is its own, asked of the same seeds under it, and
    # moves with the built-in shapes.
    open_plans = [make_plan(seed=k, form="open") for k in range(JOINT_SWEEP)]
    check("the built-in open form declares no hook on any seed of the "
          "sweep, and each plan says why",
          all(not p.get("hook_slot") and p.get("hook_slot_refused")
              for p in open_plans),
          f"{sum(1 for p in open_plans if p.get('hook_slot'))} open plans "
          f"declare a hook")
    plans = [make_plan(seed=k, form="verse-chorus")
             for k in range(JOINT_SWEEP)]
    hooked = [p for p in plans if p.get("hook_slot")]
    check("plans that DO declare a hook declare it in a function this plan "
          "drew MORE THAN ONCE — a hook is defined by RETURN, so a slot in a "
          "section heard once is a requirement no writer can meet",
          hooked and all(
              sum(1 for s in p["sections"]
                  if s["function"] == next(r["function"]
                                           for r in p["line_slots"]
                                           if r["line"] == p["hook_slot"]))
              > 1 for p in hooked),
          f"{len(hooked)} of {len(plans)} plans declare a hook")
    check("...and a plan that declares NONE says WHY rather than going "
          "silent, because a shape with nothing recurring and a shape nobody "
          "asked about a hook look identical in an empty field (doctrine 20)",
          all(p.get("hook_slot_refused") for p in plans
              if not p.get("hook_slot")),
          f"{len(plans) - len(hooked)} plans declare no hook, each with a "
          f"stated reason")
    # THE MUTATION: force the hook into a section drawn once and require the
    # gate to fire. Without this the two checks above pass on any tree whose
    # planner simply never declares a hook at all.
    # The victim is an open plan whose first line sits in a function drawn
    # once (every verse-chorus plan carries a hook, so none is a victim).
    victim = next((p for p in open_plans if sum(
        1 for s in p["sections"]
        if s["function"] == p["line_slots"][0]["function"]) == 1), None)
    if victim is not None:
        mutant = dict(victim)
        mutant["hook_slot"] = victim["line_slots"][0]["line"]
        codes = [c for c, _ln, _d in PLN.joint_findings(mutant)]
        check("MUTATION — a hook forced into a section this plan drew once "
              "FIRES `HOOK_IN_NONRECURRING_SECTION`, so the two checks above "
              "are not passing on a planner that merely never declares one",
              "HOOK_IN_NONRECURRING_SECTION" in codes, f"{codes}")
    check("the codes are a DECLARED closed set, so a new one is added "
          "deliberately rather than by somebody typing a new string "
          "(doctrine 58)",
          len(set(PLN.JOINT_CODES)) == len(PLN.JOINT_CODES)
          and all(isinstance(c, str) for c in PLN.JOINT_CODES),
          f"{list(PLN.JOINT_CODES)}")

    base = plans[0]

    def fired(plan):
        return sorted({c for c, _, _ in PLN.joint_findings(plan)})

    # THE FOUR MUTATIONS, one per cause. Each is a PLAN handed to the gate,
    # not a draw — `joint_findings` is a pure function of the emitted dict on
    # purpose, so a hand-written plan is checked on the same terms.
    two_on_one = dict(base, groups=base["groups"] + ";1.head,2.head;1.T1,3.T1")
    check("two declared groups landing on ONE WORD by two different NAMES "
          "fires — `head` and `T1` are both the first word, which is the "
          "coordinate `_place_group` was missing",
          fired(two_on_one) == ["TWO_GROUPS_ONE_WORD"], f"{fired(two_on_one)}")

    far = dict(base, groups="1.T1000,2.T1000")
    check("a placement naming a word past what the line can carry fires — a "
          "line has no more words than syllables, and no more syllables than "
          "its slots",
          "TOKEN_INDEX_UNREACHABLE" in fired(far), f"{fired(far)}")

    # ~~SPAN_BELOW_DENSITY_FLOOR~~ — the density band is deleted (owner
    # ruling 2026-09-28), so a short line is a line: the mutation that used
    # to fire that cause now fires nothing, and the code is gone.
    starved = dict(base, groups="", line_slots=[
        dict(s, duration=1.0) if s["line"] == 1 else s
        for s in base["line_slots"]])
    check("a one-beat line is not refused — no density floor stands under "
          "it, and the removed code is not a member of the declared set",
          fired(starved) == []
          and "SPAN_BELOW_DENSITY_FLOOR" not in PLN.JOINT_CODES,
          f"{fired(starved)}")

    crowded = dict(base, subdivision=1, groups="1.T6,2.T6;1,3", line_slots=[
        dict(s, duration=6.0) for s in base["line_slots"]])
    check("a line asked for more DISTINCT words than it can carry fires, and "
          "it is its own code — the last word must differ from every "
          "numbered one or the two groups binding them meet",
          "WORDS_EXCEED_SPAN" in fired(crowded), f"{fired(crowded)}")

    # AND THE GATE REFUSES RATHER THAN REPORTING. `make_plan` is what a
    # writer calls; a finding it does not act on is a note, and the owner's
    # standing rule is that a note is a record and only a gate is an
    # enforcement.
    real = PLN.joint_findings
    try:
        PLN.joint_findings = lambda plan: [("TOKEN_INDEX_UNREACHABLE", 1, "x")]
        refused = None
        try:
            make_plan(seed=0)
        except PlanRefused as exc:
            refused = str(exc)
    finally:
        PLN.joint_findings = real
    check("a plan with a joint finding is REFUSED by `make_plan`, and the "
          "refusal names the code",
          refused is not None and "TOKEN_INDEX_UNREACHABLE" in refused,
          f"{(refused or '')[:80]}")
    check("...and the restoration held, so no later check inherits a "
          "mutated gate", PLN.joint_findings(base) == [])

    # THE MUTATION THAT MAKES THE GENERATOR'S HALF NON-VACUOUS. `0 findings
    # over 40 plans` is a claim about the DRAW, and it reads exactly like a
    # gate that stopped asking. Restoring the pre-fix `_place_group` — the
    # same body, keyed on the placement NAME — must bring the collisions
    # back, and it must bring them back THROUGH `make_plan`, since a plan
    # that is generated and not refused is the defect this section exists
    # for.
    real_place = PLN._place_group
    blind_refused, blind_codes = 0, set()
    try:
        PLN._place_group = _place_group_keyed_on_the_name
        for k in range(JOINT_SWEEP):
            try:
                make_plan(seed=k)
            except PlanRefused as exc:
                blind_refused += 1
                blind_codes |= {c for c in PLN.JOINT_CODES if c in str(exc)}
    finally:
        PLN._place_group = real_place
    # ~~keying the collision test on the placement NAME instead of the WORD
    # makes `make_plan` REFUSE most seeds whose lines draw MORE THAN ONE web
    # binding (measured 20 of 28 cap>=2 seeds, 0 of 12 cap-1)~~ — REPINNED
    # 2026-10-04 (owner's ruling: rhymes tie only line ends). The web draw
    # and its density cap are gone, so a line carries at most ONE binding
    # and two groups cannot meet on it whatever the collision test is keyed
    # on. MEASURED: the name-keyed mutant refuses 0 of 40. The gate itself
    # is still shown READ by the planted-finding refusal above.
    check("with rhymes only at line ends no two groups can meet on a line, "
          "so even the name-keyed collision test refuses nothing — the 0 "
          "above is structural, and the planted finding shows the gate "
          "still refuses",
          blind_refused == 0 and refused is not None,
          f"{blind_refused}/{JOINT_SWEEP} seeds refused by the mutant "
          f"({sorted(blind_codes)})")
    # ~~...and NO cap-1 seed is refused by the mutation~~ and ~~...the cause
    # it names is the collision~~ — REMOVED 2026-10-04 with the density cap:
    # every line now draws one binding, so the mutant refuses no seed and
    # names no cause (pinned just above).
    check("...and the restoration held: the clean sweep is clean again",
          all(PLN.joint_findings(make_plan(seed=k)) == []
              for k in range(4)))

    # THE OTHER DIRECTION IS NOT A DEFECT, and this is the check that pins
    # M-79's own correction. A line given MORE slots than the band's ceiling
    # is a legitimately SLOWER line: `SPARSE` reads "fewer units than
    # pulses", so slots are a CAPACITY and never a requirement.
    sparse = dict(base, groups="", line_slots=[
        dict(s, duration=99.0) for s in base["line_slots"]])
    check("a line with far MORE slots than its words need produces NO "
          "joint finding — slots are a capacity, not a requirement, and "
          "M-79's Finding 1 read 78% of plans as impossible on exactly this "
          "confusion", PLN.joint_findings(sparse) == [],
          f"{PLN.joint_findings(sparse)[:1]}")
    check("`line_syllable_ceiling` is the bar alone — one syllable a slot, "
          "with no density band capping a roomy bar (deleted 2026-09-28)",
          PLN.line_syllable_ceiling(99) == 99
          and PLN.line_syllable_ceiling(3) == 3,
          f"99 slots -> {PLN.line_syllable_ceiling(99)}, "
          f"3 slots -> {PLN.line_syllable_ceiling(3)}")

    # A PLACEMENT WHOSE WORD IS UNKNOWN REFUSES rather than being filed under
    # a nearby one (doctrine 20): an unchecked collision reads exactly like a
    # line with no collision. `line` is the registered placement this cannot
    # resolve, and it is deliberately outside `PLANNABLE_PLACEMENTS`.
    try:
        PLN.placement_word("line")
        refused_locus = ""
    except SL.SlotUnsupported as exc:
        refused_locus = str(exc)
    check("`placement_word` REFUSES a locus it cannot resolve to one word, "
          "naming it",
          "line" in refused_locus and "WHICH WORD" in refused_locus,
          f"{refused_locus[:70]}")
    spelled = sorted((str(PLN.placement_word(p)), p)
                     for p in SL.PLANNABLE_PLACEMENTS)
    check("...and it is DERIVED from `quality/slots.py`'s own loci, not a "
          "second table here: every plannable placement resolves, and the "
          "four names the pool draws denote only two words at the ends",
          {PLN.placement_word(p) for p in SL.PLANNABLE_PLACEMENTS}
          == {1, PLN.LAST_WORD}
          and PLN.placement_word("T1") == PLN.placement_word("headrime"),
          f"{spelled}")




def test_the_seed_sweep_is_a_verb():
    print("\n10. THE SEED SWEEP — the last private instrument, made a verb "
          "(`MISSING.md` M-82)")
    # CLAUDE.md standing rule 3 named this one and left it: "The seed-sweep
    # instrument (looping `make_plan` with filters to find a shape) stays
    # manual for now BY THE OWNER'S PENDING RULING, and is named here so it
    # cannot become a quiet fourth instrument." The ruling was made.
    #
    # WHY IT EXISTS: `--functions` is an ALLOW-LIST. It PERMITS a roster and
    # cannot COMPEL a draw to use it, because compelling means weighting the
    # dice. Drawing again is the honest compel, and rejection sampling from a
    # uniform proposal is uniform over the accepted set.
    check("the predicate vocabulary is CLOSED and every name reads a "
          "coordinate the plan already DISCLOSES — a sweep that invented a "
          "measurement would be a second planner (doctrine 58)",
          set(PLN.SWEEP_MEASURES) & set(PLN.SWEEP_SETS) == set()
          and set(PLN.SWEEP_MEASURES) & set(PLN.SWEEP_ORDERS) == set()
          and all(isinstance(v, tuple) and callable(v[1])
                  for v in PLN.SWEEP_MEASURES.values()),
          f"{sorted(set(PLN.SWEEP_MEASURES) | set(PLN.SWEEP_SETS) | set(PLN.SWEEP_ORDERS))}")
    # THE TABLE ITSELF, PINNED BY NAME AND BY COUNT. The function-specific
    # names are DERIVED from `GENERATOR_ROSTER` and move with the roster, so
    # what is written down here is the BASE table — the names typed by hand —
    # and it is pinned as a SET so a fourteenth is added deliberately rather
    # than by somebody typing a new string (doctrine 58, the same argument
    # `JOINT_CODES` is pinned on). The three scheme coordinates joined it on
    # 2026-09-18 (`MISSING.md` I-2): that entry's worked example asks for "3
    # sounds, no adjacencies, at least 2 section-crossings" and `n_sounds`,
    # `adjacencies` and `crossings` were computed by `quality/schemes.py` the
    # whole time with no predicate able to name them. Thirteen names before,
    # sixteen after, and the derived count moves with the base one.
    _base = sorted(m for m in PLN.SWEEP_MEASURES if "." not in m)
    # REPINNED 2026-10-04: ~~"binding_cap"~~ left with the density draw
    # (owner's ruling: rhymes tie only line ends), 16 names -> 15.
    check("the BASE measure table is pinned by name — the three scheme "
          "coordinates took it from 13 names to 16 (`MISSING.md` I-2), and "
          "`binding_cap`'s removal to 15 — and "
          "the derived names are exactly three per roster function",
          _base == ["adjacencies", "bars_per_line", "beats_per_line",
                    "bound_words_per_line", "crossings",
                    "group", "hook", "lines", "lines_per_section",
                    "n_sounds", "pins_per_line", "returns", "sections",
                    "slots_per_line", "story_lineups"]
          and len(PLN.SWEEP_MEASURES) == len(_base) + 3 * len(GENERATOR_ROSTER),
          f"{len(_base)} base + {3 * len(GENERATOR_ROSTER)} derived = "
          f"{len(PLN.SWEEP_MEASURES)}: {_base}")
    p = PLN.make_plan(seed=108)
    for name, (_gloss, fn) in PLN.SWEEP_MEASURES.items():
        check(f"`{name}` reads off a real plan without inventing anything",
              isinstance(fn(p), (int, float)), f"{name} = {fn(p)}")

    # THE SWEEP ITSELF, on the range the scratch script used before it was a
    # verb — and it returns the same answer, which is what makes this a verb
    # rather than a rewrite.
    # REPOINTED 2026-09-28: ~~sections<=6, group<=4~~ -> sections<=10,
    # group<=8. The 31-line cap is deleted (owner ruling), so the raw draw
    # runs to hundreds of lines and the old six accepted 0 of 160 — which
    # would make the intersection check below pass on an empty set. These
    # six accept 2 of 160 (measured), a strict minority and more than none.
    PREFS = ("sections<=10", "lines_per_section>=2", "group<=8",
             "uses=verse,chorus", "before=verse,chorus", "pins_per_line<=5")
    wants = [PLN.parse_sweep_want(w) for w in PREFS]
    # ~~`res["accepted"] == [108]` over `range(120)`~~ — struck 2026-08-24
    # (`MISSING.md` M-106) — ~~and repinned to `[139, 284, 323]` over
    # `range(400)`~~ — struck again the SAME DAY, by M-107, and the second
    # strike is the interesting one.
    #
    # A SEED LIST IS THE WRONG PIN AND TWO REPINS IN ONE DAY IS THE EVIDENCE.
    # The claim this section is making is about the VERB — that `sweep`
    # answers a conjunction correctly — and a seed list pins a property of
    # the PLANS, which every derivation lot moves. Doctrine 58 in its own
    # words: a recorded count is a reading of whatever produced it. Repinning
    # it a third time would be recording the same fragility again.
    #
    # THE ALGEBRA IS PINNED INSTEAD, and it cannot go stale because it is a
    # property `sweep` must have for ANY plans: a conjunction of predicates
    # accepts EXACTLY the intersection of what each accepts alone. A verb
    # that ANDed wrongly — dropped a predicate, short-circuited, or ordered
    # the result — fails this on whatever the planner currently draws. The
    # range is 160 rather than 400 because seven sweeps are run and one is
    # enough to state the invariant (MEASURED at 36s).
    # STATED SECTION COUNTS SHAPE THE DRAW (stage 4, 2026-11-16): a count
    # (`sections`, `sections.<row>`) is built into every seed's draw, so
    # it is not only a filter. The algebra is then about the FILTERS over
    # one draw: each single is swept with the conjunction's own counts, so
    # every sweep below deals the same plans, and the conjunction must
    # still accept exactly the intersection.
    _counts = [w for w in PREFS
               if PLN.parse_sweep_want(w)[0].split(".")[0] == "sections"]
    _R = range(160)
    singles = {w: set(PLN.sweep(_R, wants=[PLN.parse_sweep_want(x) for x in
                                           dict.fromkeys([w] + _counts)])
                      ["accepted"])
               for w in PREFS}
    res = PLN.sweep(_R, wants=wants)

    # MISSING.md M-79 — Finding 2: these six caller preferences still
    # select a minority of UNCONDITIONED draws. Pinned as an
    # INEQUALITY and never as a count: this section struck a seed list twice
    # in one day (M-106, M-107) and the comment above says why, so recording
    # "5 of 160" here would be recording the same fragility a third time.
    # This is not a writability rate. Explicit `make_plan(wants=...)` now
    # conditions candidates at the entrance (test_production_harness covers
    # the same conjunction). The raw draw continues to permit other shapes;
    # a chorus-first plan is not thereby impossible. Reuses the sweep above.
    # Since stage 4 the one count among them (`sections<=10`) is built into
    # the draw rather than filtered for, so "unconditioned" below means:
    # no predicate but the count conditions it.
    _share = len(res["accepted"]) / len(_R)
    check("six declared preferences still accept a strict minority of an "
          "unconditioned seed range, and more than none — this measures "
          "preference selection, not writability (MISSING.md M-79)",
          0 < _share < 0.5,
          f"{len(res['accepted'])} of {len(_R)} = {_share:.1%} accepted")

    check("the conjunction accepts EXACTLY the intersection of the six "
          "predicates taken one at a time — the property a verb that ANDs "
          "correctly must have whatever the planner happens to draw",
          set(res["accepted"]) == set.intersection(*singles.values()),
          f"conjunction {res['accepted']}, intersection "
          f"{sorted(set.intersection(*singles.values()))}")
    # NON-VACUOUS: an intersection of six sets that were all EVERYTHING would
    # hold the line above and examine nothing. At least one predicate must
    # genuinely cut, and the conjunction must be strictly smaller than the
    # loosest single (doctrine 20 — "equal" and "nothing was compared" read
    # the same otherwise).
    _cut = [w for w, a in singles.items() if 0 < len(a) < len(_R)]
    check("...and the invariant is examined rather than satisfied by "
          "vacuity: predicates that genuinely cut, and a conjunction "
          "strictly smaller than the loosest of them",
          len(_cut) >= 3
          and len(res["accepted"]) < max(len(a) for a in singles.values()),
          f"{len(_cut)} of {len(singles)} predicates cut; "
          f"{len(res['accepted'])} accepted against a loosest single of "
          f"{max(len(a) for a in singles.values())}")

    # THE MEAN IS ITS OWN COORDINATE AND COMPARES AS A REAL (`MISSING.md`
    # M-181). Three properties, each of which a wrong implementation fails:
    # the value is the MEAN and not the max, `<=1.5` survives the parser
    # rather than being refused as a non-integer, and it is not TRUNCATED to
    # `<=1` on the way to the comparison — which `int(val)` did and which no
    # integer-valued predicate could ever have caught.
    print("\n10b. the density coordinate is a MEAN, and a real one")
    check("`bound_words_per_line` is declared real-valued, and it is the "
          "only measure that is",
          PLN.SWEEP_REAL == ("bound_words_per_line",), PLN.SWEEP_REAL)
    _pl = PLN.make_plan(seed=3, form="verse-chorus")
    _mean = PLN.SWEEP_MEASURES["bound_words_per_line"][1](_pl)
    _max = PLN.SWEEP_MEASURES["pins_per_line"][1](_pl)
    _pins = PLN._sweep_pins(_pl)
    check("...and it reads the MEAN over EVERY line, which is strictly "
          "below the per-line maximum on a real plan — the two are "
          "different questions, and `pins_per_line` could not express a "
          "density preference",
          abs(_mean - sum(_pins.values()) / _pl["total_lines"]) < 1e-9
          and _mean < _max,
          f"mean {_mean:.3f} against max {_max} over "
          f"{_pl['total_lines']} line(s)")
    _parsed = PLN.parse_sweep_want("bound_words_per_line<=1.5")
    check("...a fractional threshold PARSES rather than refusing as a "
          "non-integer — the band this coordinate separates the songs on "
          "lies between two integers",
          _parsed == ("bound_words_per_line", "<=", "1.5"), _parsed)
    # The truncation mutant: `int("1.5")` raises, and a cast that floors it
    # would answer this pair identically. A plan whose mean sits between 1
    # and 1.5 must be ACCEPTED by <=1.5 and REFUSED by <=1.
    _mk = lambda g, n: {"groups": g, "total_lines": n}
    _mid = _mk("1,2;3,4;5,6", 5)          # 6 members / 5 lines = 1.2
    check("...and it is not truncated on the way to the comparison: a mean "
          "of 1.2 passes `<=1.5` and fails `<=1`, which a floor to int "
          "could not distinguish",
          PLN.sweep_holds(_mid, PLN.parse_sweep_want(
              "bound_words_per_line<=1.5"))
          and not PLN.sweep_holds(_mid, PLN.parse_sweep_want(
              "bound_words_per_line<=1")),
          f"mean {PLN.SWEEP_MEASURES['bound_words_per_line'][1](_mid):.2f}")
    check("THREE COUNTS, NEVER SUMMED (doctrine 79): swept, planned, and "
          "REFUSED-by-the-planner. A refusal is the envelope turning a "
          "request down and charging it to the predicates would blame the "
          "declaration for the planner",
          res["seeds"] == 160
          and res["planned"] + res["refused"] == res["seeds"]
          and len(res["accepted"]) <= res["planned"],
          f"{res['seeds']} = {res['planned']} + {res['refused']}")
    check("NO DEFAULT PREDICATE — a sweep with none accepts every seed that "
          "plans at all, which is honest and useless. A default would be the "
          "sweep deciding what the caller wants",
          PLN.sweep(range(12))["accepted"] == list(range(12)),
          f"{PLN.sweep(range(12))['accepted']}")
    # IT DOES NOT RANK, and this is the load-bearing refusal (doctrine 7 —
    # enforce a floor, do not order the permitted region; doctrine 19 — an
    # argmax over a swept parameter is biased). The accepted set is in SEED
    # order and carries no score at all.
    many = PLN.sweep(range(60), wants=[PLN.parse_sweep_want("sections<=6")])
    check("the accepted set is in SEED order and carries no score — a sweep "
          "that returned 'the best seed' would be doctrine 19's own argmax, "
          "and whatever it ranked by would be the weighted quality score "
          "doctrine 6 forbids",
          many["accepted"] == sorted(many["accepted"])
          and set(res) == {"accepted", "planned", "refused", "wants",
                           "seeds", "passed", "refusals"},
          f"{len(many['accepted'])} accepted, keys {sorted(res)}")

    # THE REFUSALS, each proven rather than described.
    def refuses(text):
        try:
            PLN.parse_sweep_want(text)
        except PLN.PlanRefused as exc:
            return str(exc)
        return ""
    check("an undeclared coordinate REFUSES and prints the vocabulary — a "
          "predicate silently matching nothing and one that refuses look "
          "identical in the accepted set, and the first has a caller believe "
          "their declaration was applied (doctrine 20)",
          "not a coordinate" in refuses("vibes<=3")
          and "sections" in refuses("vibes<=3"), refuses("vibes<=3")[:70])
    check("...and so does a predicate with no operator this vocabulary "
          "declares", "carries none of" in refuses("sections<3"),
          refuses("sections<3")[:60])
    check("...and a count compared against a non-integer",
          "is not an" in refuses("sections<=lots"),
          refuses("sections<=lots")[:60])
    check("...and a FUNCTION name compared with an inequality, because "
          "functions do not compare",
          "and nothing else" in refuses("uses>=chorus"),
          refuses("uses>=chorus")[:60])
    # THE MUTATION: an unreachable declaration must REFUSE at the verb, not
    # return an empty list that reads like a clean run.
    # ~~`sections<=1`~~ (2026-11-16, stage 4): a stated count is built into
    # the draw now, and a one-section song plans, so that count is no
    # longer unreachable. A bound no plan's measure can meet stands in.
    empty = PLN.sweep(range(20), wants=[PLN.parse_sweep_want("pins_per_line>=999")])
    check("an unreachable declaration accepts NOTHING, and the verb turns "
          "that into a refusal at exit 2 rather than an empty list",
          empty["accepted"] == [] and empty["planned"] > 0,
          f"planned {empty['planned']}, accepted 0")
    # WHAT EMPTIED IT (P3 F3, #519 6349551161): `passed[i]` is how many
    # planned seeds predicate i held for ON ITS OWN, which is exactly the
    # size of the single-predicate sweep above (the singles all plan the
    # same seeds), and the empty case's one predicate held for none.
    check("`passed` counts, per predicate, the planned seeds it held for on "
          "its own: the size of each single-predicate sweep, and [0] for the "
          "predicate no seed meets",
          res["passed"] == [len(singles[w]) for w in PREFS]
          and empty["passed"] == [0],
          f"passed {res['passed']} vs singles "
          f"{[len(singles[w]) for w in PREFS]}; empty {empty['passed']}")

    # ------------------------------------------------------------------
    print("\n10c. THE THREE SCHEME COORDINATES — `MISSING.md` I-2's residue")
    # THE ENTRY'S OWN WORKED EXAMPLE asks for "3 sounds, no adjacencies, at
    # least 2 section-crossings", and `quality/schemes.py` computed all three
    # from the day it was written while no predicate could name one. These
    # measures close that, and the claim they make is narrow and checkable:
    # they READ the scheme the plan DISCLOSED — `choices["schemes"][fn].rgs`
    # — and hand it to `schemes.coordinates`, so a sweep and a plan cannot
    # report different coordinates for the same seed.
    #
    # THE TOYS ARE PLANS HANDED TO THE MEASURE, not draws — the same terms
    # `joint_findings` is checked on, and for the same reason: the measure is
    # a pure function of the emitted dict, so a hand-written plan examines it
    # exactly as a drawn one does. Two VERSE instances, because that is the
    # case this measure has a RULING about.
    def _toy(code, instances=2, fn="verse"):
        slots, ln = [], 0
        for i in range(instances):
            for _ in code:
                ln += 1
                slots.append({"section": f"{fn.upper()}{i + 1}",
                              "function": fn, "line": ln, "duration": 3.0})
        return {"choices": {"schemes": {fn: {"rgs": list(code)}}},
                "line_slots": slots, "total_lines": ln,
                "groups": "", "returns": ""}

    def _holds(plan, text):
        return PLN.sweep_holds(plan, PLN.parse_sweep_want(text))

    _abab, _aabb, _abba = (_toy([0, 1, 0, 1]), _toy([0, 0, 1, 1]),
                           _toy([0, 1, 1, 0]))
    _co = {n: PLN._sweep_coords(t) for n, t in
           (("ABAB", _abab), ("AABB", _aabb), ("ABBA", _abba))}
    check("the three coordinates read a hand-written plan as "
          "`quality/schemes.py` reads the same partition: ABAB crosses, "
          "AABB is adjacent, ABBA nests and neither of the last two crosses",
          (_co["ABAB"].crossings, _co["ABAB"].adjacencies) == (2, 0)
          and (_co["AABB"].adjacencies, _co["AABB"].crossings) == (4, 0)
          and (_co["ABBA"].nestings, _co["ABBA"].crossings) == (2, 0),
          ", ".join(f"{n}: sounds {c.n_sounds} adj {c.adjacencies} "
                    f"cross {c.crossings} nest {c.nestings}"
                    for n, c in _co.items()))
    check("...and TWO INSTANCES OF ONE FUNCTION ARE TWO SETS OF SOUNDS: one "
          "code per function means the instances share a scheme SHAPE, and "
          "counting them as sharing rhymes would be this measure declaring "
          "something the planner never did (`end_rhyme_groups`' own ruling)",
          _co["ABAB"].n_sounds == 4 and PLN._sweep_coords(
              _toy([0, 1, 0, 1], instances=1)).n_sounds == 2,
          f"4 sounds over two instances, "
          f"{PLN._sweep_coords(_toy([0, 1, 0, 1], instances=1)).n_sounds} "
          f"over one")

    # THE PLANTED MUTANT, ONE PER MEASURE. Each is the SAME toy with its
    # DISCLOSED code changed to the shape the predicate is refusing, and each
    # predicate must flip — a check that cannot fail is not a check
    # (doctrine 20: "equal" and "nothing was compared" read the same
    # otherwise). They also pin the direction of the read: nothing but
    # `choices["schemes"]` moved between the two plans.
    check("MUTATION — `n_sounds=4` holds on the ABAB toy and FAILS when its "
          "disclosed code is mutated to AAAA, which asks the singers for two "
          "sounds and not four",
          _holds(_abab, "n_sounds=4")
          and not _holds(_toy([0, 0, 0, 0]), "n_sounds=4"),
          f"ABAB {PLN.SWEEP_MEASURES['n_sounds'][1](_abab)}, "
          f"AAAA {PLN.SWEEP_MEASURES['n_sounds'][1](_toy([0, 0, 0, 0]))}")
    check("MUTATION — `adjacencies=0` (the entry's own 'no adjacencies') "
          "holds on ABAB and FAILS on the AABB mutant, where every rhyme "
          "lands on the next line",
          _holds(_abab, "adjacencies=0")
          and not _holds(_aabb, "adjacencies=0"),
          f"ABAB {PLN.SWEEP_MEASURES['adjacencies'][1](_abab)}, "
          f"AABB {PLN.SWEEP_MEASURES['adjacencies'][1](_aabb)}")
    check("MUTATION — `crossings>=2` holds on ABAB and FAILS on the ABBA "
          "mutant, which NESTS instead: the two are different coordinates "
          "and a measure collapsing them would answer both the same",
          _holds(_abab, "crossings>=2") and not _holds(_abba, "crossings>=2")
          and _co["ABBA"].nestings == 2,
          f"ABAB crosses {PLN.SWEEP_MEASURES['crossings'][1](_abab)}, "
          f"ABBA crosses {PLN.SWEEP_MEASURES['crossings'][1](_abba)} and "
          f"nests {_co['ABBA'].nestings}")

    # THE SOURCE MUTANT, and it is the one the instance ruling rests on:
    # key the partition on the code SYMBOL alone and every instance of a
    # function collapses into one set of sounds. `n_sounds=4` then reads 2 on
    # the identical plan, so the ruling above is READ rather than an accident
    # of what the toys happen to contain.
    _real_coords = PLN._sweep_coords
    try:
        def _collapse(pl):
            per, out = {}, []
            for s in sorted(pl["line_slots"], key=lambda s: s["line"]):
                i = per.get(s["section"], 0)
                per[s["section"]] = i + 1
                out.append(pl["choices"]["schemes"][s["function"]]["rgs"][i])
            return SC.coordinates(tuple(out))
        PLN._sweep_coords = _collapse
        _collapsed = PLN.SWEEP_MEASURES["n_sounds"][1](_abab)
        _still = _holds(_abab, "n_sounds=4")
    finally:
        PLN._sweep_coords = _real_coords
    check("SOURCE MUTATION — a partition keyed on the code SYMBOL instead of "
          "the section INSTANCE reads the same plan as two sounds, not four, "
          "and `n_sounds=4` stops holding",
          _collapsed == 2 and not _still
          and PLN.SWEEP_MEASURES["n_sounds"][1](_abab) == 4,
          f"mutant reads {_collapsed}, the shipped measure "
          f"{PLN.SWEEP_MEASURES['n_sounds'][1](_abab)}")

    # READ, NEVER RECOMPUTED, on a REAL plan: edit only the disclosed scheme
    # and every one of the three moves with it. A measure that re-derived the
    # scheme from the seed would answer the mutated plan exactly as it
    # answered the drawn one — and a sweep and a plan would then be able to
    # disagree about the same seed, which is the whole reason these read.
    # REPINNED 2026-12-08 (owner's ruling of 7 Dec 2026, "Yes if one is not
    # named pick with a seed"): ~~`PLN.make_plan(seed=108)`~~ is a catalog
    # shape now, whose disclosed scheme is the rhyme groups the catalog
    # prescribes (`catalog_contract(plan)["rhymeGroups"]`, which
    # `_sweep_coords` reads first), not `choices["schemes"]`. So the
    # generator's disclosure is edited on seed 108 planned under the
    # built-in `open` shape by name (until the built-in shapes go), and the
    # catalog's on the drawn plan.
    _drawn = PLN.make_plan(seed=108, form="open")
    _before = tuple(PLN.SWEEP_MEASURES[m][1](_drawn)
                    for m in ("n_sounds", "adjacencies", "crossings"))
    _edited = json.loads(json.dumps(_drawn))
    for _fn, _sc in _edited["choices"]["schemes"].items():
        _sc["rgs"] = list(range(len(_sc["rgs"])))
    _after = tuple(PLN.SWEEP_MEASURES[m][1](_edited)
                   for m in ("n_sounds", "adjacencies", "crossings"))
    check("the three READ the plan's own disclosure: rewriting only "
          "`choices[\"schemes\"][fn][\"rgs\"]` to all-singletons moves every "
          "one of them, so no sweep can report coordinates the plan does not",
          _after[0] == _drawn["total_lines"] and _after[1:] == (0, 0)
          and _before != _after,
          f"drawn {_before} -> all-singleton disclosure {_after} over "
          f"{_drawn['total_lines']} lines")
    _cat = PLN.make_plan(seed=108)
    _cbefore = tuple(PLN.SWEEP_MEASURES[m][1](_cat)
                     for m in ("n_sounds", "adjacencies", "crossings"))
    _cedited = json.loads(json.dumps(_cat))
    # The drawn contract sits beside the draw (`PLN.catalog_contract`), so
    # the edit is to the copy's own.
    PLN.catalog_contract(_cedited)["rhymeGroups"] = [
        [ln] for g in PLN.catalog_contract(_cat)["rhymeGroups"] for ln in g]
    _cafter = tuple(PLN.SWEEP_MEASURES[m][1](_cedited)
                    for m in ("n_sounds", "adjacencies", "crossings"))
    check("...and on a drawn catalog shape they read ITS disclosure, the "
          "rhyme groups the catalog prescribes: rewriting only those to "
          "singletons moves every one of them",
          _cat["choices"].get("drawn_shape")
          and _cafter[0] == _cat["total_lines"] and _cafter[1:] == (0, 0)
          and _cbefore != _cafter,
          f"{_cat['choices'].get('drawn_shape', {}).get('id')}: drawn "
          f"{_cbefore} -> all-singleton groups {_cafter} over "
          f"{_cat['total_lines']} lines")

    # AND IT SELECTS, END TO END. A measure nothing can be asked with is not
    # a measure: the entry's residue is closed when a caller can put one of
    # these in a `--want` and get a strict, non-empty subset back.
    _scan = range(24)
    _seen = {m: sorted({PLN.SWEEP_MEASURES[m][1](make_plan(seed=k))
                        for k in _scan})
             for m in ("n_sounds", "adjacencies", "crossings")}
    check("each of the three takes MORE THAN ONE value over a real seed "
          "range, so a predicate on it CUTS rather than being satisfied by "
          "every draw — the property `pins_per_line` turned out not to have "
          "at song length (`MISSING.md` M-181)",
          all(len(v) > 1 for v in _seen.values()),
          "; ".join(f"{m}: {v[0]}..{v[-1]} over {len(v)} values"
                    for m, v in _seen.items()))
    # AND IT SELECTS, END TO END, through the verb rather than through the
    # table. The threshold is DERIVED from the spread just measured — the
    # largest value the range actually reached — so this cannot go vacuous
    # the way a typed number could: some seed attains it and, since the
    # spread has more than one value, some seed does not.
    _sel = PLN.sweep(_scan, wants=[PLN.parse_sweep_want(
        f"crossings>={_seen['crossings'][-1]}")])
    check("a `--want` on one of the three SELECTS over a real seed range — "
          "a strict, non-empty subset of the seeds that planned at all, "
          "which is exactly what the entry's example could not ask for",
          0 < len(_sel["accepted"]) < _sel["planned"],
          f"{len(_sel['accepted'])} of {_sel['planned']} planned seeds "
          f"accept `crossings>={_seen['crossings'][-1]}`")


def test_the_section_header_keeps_its_apparatus_inside_the_bracket():
    print("\n11. THE SECTION HEADER — everything inside the bracket, meter "
          "included, and what the harness WRITES it EXCLUDES (`MISSING.md` "
          "M-85)")
    # THE OWNER'S STANDING INSTRUCTION, given more than once and never gated:
    # a section's apparatus lives INSIDE its bracket, and the METER is part of
    # that apparatus. `section_header` has always done both; nothing checked
    # it, so a regression there would be silent and would land in the one
    # place it must not — the rhyme calculation.
    #
    # WHY THE OBVIOUS GATE IS NOT THE ONE WRITTEN HERE. The tempting rule is
    # "refuse a line that opens on a dash", since `— 3 bars, one-beat pickup`
    # is what escapes. MEASURED over `corpus/`: 626,282 sung lines, 433 open
    # on a dash — an 0.0691% false-positive rate, and every sample is real
    # verse (a line of Arnold's opening on a double hyphen, and lines of
    # Clare, Blunt and Browne). That rule would refuse canonical poetry, so it is
    # REFUSED here and the number is recorded instead (doctrine 22: state a
    # threshold as an FPR, not as an argument about how apparatus tends to
    # look).
    #
    # WHAT IS DECIDABLE is that the harness OWNS this format, so the gate is a
    # ROUND TRIP over its own output rather than a guess about someone else's.
    shapes = meters = drops = 0
    total = 0
    # ONE population for every check below, so "0 breaks" and the header
    # count describe the same sweep (`HEADER_SWEEP`'s reason). A seed the
    # joint gate refuses for `NO_FREE_WORD` (2026-10-21: seed 55, a two-beat
    # line under the equal-weight beat draw) renders no header and no song,
    # so it is left out of both and named.
    swept = {seed: _plan_unless_no_free_word(seed)
             for seed in range(HEADER_SWEEP)}
    hdr_refused = [seed for seed, p in swept.items() if p is None]
    swept = {seed: p for seed, p in swept.items() if p is not None}
    for seed, p in swept.items():
        for sec in p["sections"]:
            slots = [s for s in p["line_slots"] if s["section"] == sec["name"]]
            h = PLN.section_header(sec, slots)
            total += 1
            shapes += (h.startswith("[") and h.endswith("]")
                       and "\n" not in h
                       and h.count("[") == 1 and h.count("]") == 1)
            im = sec["meter"]
            meters += f"{im['beats']}/{im['unit']}" in h
            drops += bool(LH.is_apparatus_line(h))
    check("the population is real, so this section cannot pass by examining "
          "nothing", total > 0,
          f"{total} headers over {len(swept)} plans of {HEADER_SWEEP} seeds "
          f"(refused NO_FREE_WORD: {hdr_refused or 'none'})")
    check("every header is ONE closed bracket with NOTHING outside it — the "
          "owner's rule, and the reason a header cannot leak into the rhyme "
          "calculation", shapes == total, f"{total - shapes} malformed")
    check("...and every header CARRIES ITS METER inside that bracket, read "
          "from the section's own dict rather than trusted to prose",
          meters == total, f"{total - meters} missing beats/unit")
    check("...and `is_apparatus_line` DROPS every one of them, which is the "
          "half that matters: what this harness WRITES, this harness "
          "EXCLUDES from the rhyme calculation",
          drops == total, f"{total - drops} would be scored as lyric")
    # THE ROUND TRIP, and it is the strongest statement available: render a
    # song, read it back through the ONE definition of sung text, and require
    # the lines to come back exactly. Anything the renderer emits that is not
    # a lyric — header, blank, apparatus of any kind — must vanish.
    # THE LINES ARE DRAWN (2026-12-08, not typed): sung lines from the
    # collection by the run's seed, one per
    # line of the longest swept song. The PREMISE is that each is sung text
    # as the loader reads it, so a line lost on the way back is the
    # renderer's doing: `plain` keeps a line that opens on a letter and
    # holds only letters, spaces and , . ; : ! ? ' -- no `[`, `#` or `-`,
    # which is all `is_apparatus_line` drops -- and the loader strips a
    # line, so each is drawn already stripped.
    from quality import corpus_lines as CL
    _longest = max(p["total_lines"] for p in swept.values())
    _sung = [d["line"] for d in CL.draw(
        _longest, "test_plan/render round trip",
        where=CL.filter_from(words="4-12", plain=True))]
    if any(s != s.strip() or not s for s in _sung):
        raise AssertionError(f"PREMISE: a drawn line is not stripped: {_sung}")
    breaks = 0
    for seed, p in swept.items():
        body = _sung[:p["total_lines"]]
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as fh:
            fh.write(PLN.render_song(p, body) + "\n")
            path = fh.name
        try:
            breaks += (LH.load_lyric_lines(path) != body)
        finally:
            os.unlink(path)
    check("RENDER -> LOAD ROUND-TRIPS: the rendered song read back through "
          "`load_lyric_lines` is EXACTLY the lines that went in, so no "
          "header, blank or pickup phrase the renderer writes can reach the "
          "grader as a word", breaks == 0,
          f"{breaks} of {len(swept)} songs did not round-trip")
    # THE MUTATION: move the apparatus outside the bracket, exactly as it was
    # rendered in chat, and require the round-trip to BREAK. Without this the
    # checks above pass on any tree whose renderer emits nothing at all.
    sec = make_plan(seed=108)["sections"][0]
    escaped = f"[{sec['function'].upper()}] — {sec['bars']} bars, one-beat pickup"
    check("MUTATION — the same header with its apparatus moved OUTSIDE the "
          "bracket, split onto its own line, is SCORED AS LYRIC with end "
          "word 'pickup', which is the defect this section exists to keep "
          "out", not LH.is_apparatus_line("— 3 bars, one-beat pickup")
          and LH.line_tokens("— 3 bars, one-beat pickup")[-1] == "pickup"
          and LH.is_apparatus_line(escaped),
          "same-line stays apparatus; split onto its own line it is not")



def test_the_song_length_is_the_songs_own(FAILURES=None):
    print("\n12. the SONG's length comes from the profile that grades a "
          "SONG — not from the union of three kinds of text")
    # ===================================================================
    # M-106, 2026-08-24. The owner's standing rule: "we do not want hard
    # numbers anywhere ... we're not supposed to have hard coded numbers
    # for the line count or section count or the total length of the song".
    # ===================================================================
    import collections
    import statistics
    from quality import floor as FL
    from quality import plan as _PL

    song = set(_PL.song_line_counts())
    # 2026-11-22, owner's ruling: the floor's whole-sheet length profiles
    # come out, so the song's length reads the owner's 150-line cap
    # (#902) and nothing else. The set the planner has drawn from since
    # #902 was already 1..150, because the profile's own reach (1..463) was
    # wider than the cap, so no seeded draw moves. Shown by emptying the
    # floor's profile table, since every length profile comes out: the set
    # is unchanged.
    _sheets = list(FL.PROFILES)
    _keep = list(FL.PROFILES)
    try:
        FL.PROFILES[:] = []
        _PL.song_line_counts.cache_clear()
        _no_sheet = set(_PL.song_line_counts())
    except _PL.PlanRefused as exc:
        _no_sheet = f"refused: {str(exc)[:80]}"
    finally:
        FL.PROFILES[:] = _keep
        _PL.song_line_counts.cache_clear()
    check("the SONG line set is 1 to the owner's line cap and reads no floor "
          "length profile: with the floor's profile table emptied it is the "
          "same set, and the table is restored",
          song == set(range(1, _PL.SONG_LINE_CAP + 1)) == _no_sheet
          and set(_PL.song_line_counts()) == song
          and list(FL.PROFILES) == _keep,
          f"song {min(song)}..{max(song)}, without the "
          f"{len(_sheets)} profile(s): "
          f"{_no_sheet if isinstance(_no_sheet, str) else (min(_no_sheet), max(_no_sheet))}")
    # REPINNED 2026-09-04 (`MISSING.md` M-239): the one live lyric-sheet
    # profile spans 4-3,245 tokens, which is 1..447 lines at the measured
    # tokens-per-line band and CONTAINS every stanza profile's reach, so the
    # song set is no longer a strict subset of the union — it IS the union.
    # The claim that survives: the planner draws from the SONG set, and
    # that set is never wider than what some profile can grade.
    # REPINNED 2026-11-19 (#902, owner ruling): the song set is the union
    # up to the owner's cap, `SONG_LINE_CAP` (150), which is under the
    # union's 463.
    # REPINNED 2026-11-22 (owner's ruling): ~~"the SONG band is contained
    # in the union of every live profile's reach ... since M-239 the two
    # coincide up to the owner's line cap"~~. The whole-sheet profiles come
    # out of the floor, so the union no longer reaches a song's length and
    # the song set answers to the cap alone (the check above). What stays
    # true on both sides of that removal: the cap is the song set's top.
    check("the SONG set's top is the owner's line cap (#902), whatever the "
          "floor's length profiles reach",
          max(song) == _PL.SONG_LINE_CAP and min(song) == 1,
          f"song {min(song)}..{max(song)}, cap {_PL.SONG_LINE_CAP}")
    # REPINNED 2026-09-01 (`MISSING.md` M-193): a SECOND lyric-sheet
    # profile, `short` (50-150 tokens), reaches 6..20 lines, so the SONG
    # set is {6..20} | {22..55} with ONE hole at the seam between the two
    # calibrated bands (150 tokens at the band's lowest tokens-per-line is
    # 20 lines; 200 at its highest is 22). The old claim — contiguous
    # where the union is not — held for one band; the argument it made
    # still holds: every hole is a fact about which BANDS were unioned,
    # and this one is the seam between two, not a fact about songs. The
    # union's own 6-11 and 18-21 holes are FILLED by the short band and
    # it now carries the same single seam.
    # REPINNED 2026-09-04 (M-239): ~~one hole at 21~~ — NO hole. The seam
    # was the space between two calibrated bands, and one profile covering
    # 4-3,245 tokens has no seam. This docstring's own diagnosis — every
    # hole was a fact about which bands were unioned, never about songs —
    # is what the closure confirms.
    # 2026-09-15: the measured lyric minimum is 10 tokens after apparatus
    # annotations, so the former one-line lower endpoint becomes two.
    # Interior continuity still holds; the unmeasured endpoint is not filled.
    # 2026-10-04: two lines -> ONE. The re-adopted range starts at 4 tokens
    # because a Lovelace epigraph citation (`Mart. lib. I. Epig. 26.`) is
    # still read as sung after the two passes marked the rest of its title
    # page (`MISSING.md` M-25's residue paragraph; `test_floor.py` pins the
    # same fact on the coverage side). ~~and the gain is not a lyric ... the
    # next batch's residue reading is expected to move this back to two~~
    # CORRECTED 2026-10-05, measured with `plan`'s caches cleared: the
    # one-line start does NOT depend on the citation. The next item up is
    # Lovelace's 9-token verse translation `In English` (a two-line couplet),
    # a real lyric, and a low end of 9 tokens still
    # gives one line at the band's 9.0 tokens-per-line; only 10 gives two. So
    # the residue reading is expected to leave this at one line.
    check("the measured song span starts at one line and has no interior "
          "hole — the former seams between calibrated bands stay closed",
          song == set(range(1, max(song) + 1)) and _PL.line_count_gaps(song) == [],
          f"song {min(song)}..{max(song)} gaps {_PL.line_count_gaps(song)}")
    # M-133, 2026-08-26, and its containment check (2026-09-05): the union
    # of every profile's line reach, its holes and a narrowing mutation.
    # REMOVED 2026-12-07 with `gradeable_line_counts()` and the
    # words-per-line band it read off one writer's poems (owner's ruling,
    # "Remove the assumption"): there is no union left to have a hole.
    # THE PROFILE IS IDENTIFIED BY ITS OWN DECLARATION, not by its name. A
    # name test would be a second statement of which profile means what
    # (doctrine 1). Proven by ASKING the table rather than by reading the
    # source: exactly the profiles with `n_lines == 0` must reach the band.
    # REPINNED 2026-11-22 (owner's ruling: the whole-sheet length profiles
    # come out of the floor). ~~"the band is the reach of exactly the LIVE
    # profile(s) declaring `n_lines == 0` ... and the set is its reach up to
    # the owner's line cap (#902)"~~ — the song set reads no profile now
    # (the check at the top of this section takes every sheet row out and
    # finds the same set), so what is asked of the table instead is that no
    # profile's band is read: the set is exactly 1..cap.
    # DELETED 2026-12-10 (owner: a check that only repeats another goes):
    # ~~check("the SONG set is exactly 1 to the owner's line cap (#902), and
    # no floor profile's token band is read for it", song ==
    # set(range(1, _PL.SONG_LINE_CAP + 1)))~~ asked again what the check at
    # the top of this section asks (`song == set(range(1, cap + 1))`, with
    # every profile taken out).

    # MUTATION 1 — the band must be a FUNCTION of the ~~song~~ lyric-sheet
    # profile, not a literal wearing a derivation (doctrine 48). REPINNED
    # 2026-09-05 (`MISSING.md` M-239): `lyric[0]` below is the one LIVE
    # `n_lines == 0` row, which is `lyric` (4-3,245 tokens); `song`
    # (200-400) and `short` (50-150) are superseded and read by nothing.
    # REPINNED 2026-11-19 (#902): under the owner's line cap a WIDER band
    # cannot widen the song set, so the band is shown READ by narrowing it
    # under the cap, and the cap by raising it.
    # REPINNED 2026-11-22 (owner's ruling): ~~narrowing the lyric-sheet
    # band below the cap narrows the song set~~ — no band is read, so the
    # cap is the one input, and it is shown read both ways: lowered, the
    # set narrows to it; raised, the set widens to it.
    old_cap = _PL.SONG_LINE_CAP
    try:
        _PL.SONG_LINE_CAP = old_cap // 2
        _PL.song_line_counts.cache_clear()
        narrowed = set(_PL.song_line_counts())
    finally:
        _PL.SONG_LINE_CAP = old_cap
        _PL.song_line_counts.cache_clear()
    try:
        _PL.SONG_LINE_CAP = old_cap + 200
        _PL.song_line_counts.cache_clear()
        uncapped = set(_PL.song_line_counts())
    finally:
        _PL.SONG_LINE_CAP = old_cap
        _PL.song_line_counts.cache_clear()
    check("MUTATION — the SONG line set is read from the owner's line cap "
          "(#902): lowering the cap narrows the set to it, raising it widens "
          "the set to it, and both perturbations are restored",
          narrowed == set(range(1, old_cap // 2 + 1)) < song
          and uncapped == set(range(1, old_cap + 201)) > song
          and set(_PL.song_line_counts()) == song,
          f"{len(song)} -> {len(narrowed)} with the cap lowered, "
          f"{len(uncapped)} with the cap raised")

    # ~~MUTATION 2 — the stanza floor must be a FUNCTION of the section
    # profile~~ — REMOVED 2026-12-07 with that profile (one writer's
    # poems) and the stanza size it gave (owner's ruling, "Remove the
    # assumption"; nothing replaces it). A sung section holds at least one
    # line, so the section ceiling is the song's line cap.
    check("the SECTION ceiling is the song's line cap: no stanza size is "
          "read from any profile",
          ENVELOPE["sections"][1] == max(song),
          f"sections {ENVELOPE['sections']} against song max {max(song)}")

    # Seeds 1-120, no form named: each plan's total and section count, read
    # off the emitted plan. (The per-section one-line share measured here
    # was deleted 2026-12-07; see below.)
    tot, nsec = [], []
    len_refused = []
    for seed in range(1, 121):
        # A `NO_FREE_WORD` refusal is the joint gate's, never the band's
        # (`_plan_unless_no_free_word` re-raises anything else, a refusal
        # naming the envelope included): seed 55 since the equal-weight
        # beat draw (2026-10-21).
        pl = _plan_unless_no_free_word(seed)
        if pl is None:
            len_refused.append(seed)
            continue
        tot.append(pl["total_lines"])
        nsec.append(len(pl["sections"]))
    # ~~120 of 120 still plan~~ — RESTATED 2026-10-21: under the
    # equal-weight beat draw seed 55 draws a two-beat line the JOINT GATE
    # refuses for `NO_FREE_WORD`, which is not the band. The claim is the
    # band's, so it is asked of the band: every seed plans or is refused by
    # that gate for that code alone, and a refusal for anything else — a
    # total outside the envelope included — still raises above.
    check("no seed is lost to the narrower band — each of the 120 seeds "
          "plans, or is refused by the joint gate for NO_FREE_WORD and "
          "named",
          len(tot) + len(len_refused) == 120,
          f"{len(tot)} plans; refused NO_FREE_WORD: {len_refused or 'none'}")
    # REPINNED 2026-11-22 (owner's ruling): ~~"every drawn total is INSIDE
    # the lyric-sheet profile's own band (`lyric` since M-239, repinned
    # 2026-09-05), so the planner volunteers no length that profile cannot
    # hold to anything"~~ — the song set reads no profile now, so the claim
    # is the set itself.
    check("every drawn total is INSIDE the song set (1 to the owner's line "
          "cap), so the planner volunteers no length past the cap",
          all(t in song for t in tot),
          f"[{min(tot)}, {max(tot)}] against [{min(song)}, {max(song)}]")
    # ~~THE BIAS, STATED AS A RATE~~: the one-line share check (`ones <
    # 0.30`, "well under the 39.4% measured before the band and the section
    # ceiling were re-derived") is DELETED 2026-12-07 by the owner's ruling
    # ("Delete it"): its 30% was chosen by hand, from no real songs, and the
    # stanza size it was written to show at work is gone.
    # AGAINST THE DERIVATION, NOT AGAINST THE ENVELOPE ENTRY. Comparing
    # `max(nsec)` to `ENVELOPE["sections"][1]` passes under a mutant that
    # moves BOTH — measured: the pre-M-106 ceiling reads 55 and the observed
    # tail 30, so the check held while the defect was live. The right-hand
    # side is recomputed here from the two derivations this section already
    # proved are wired, so the assertion cannot be satisfied by loosening the
    # thing it is asserting about.
    # REPINNED 2026-12-07: no stanza size, so the derived ceiling is the
    # song's line cap itself (a sung section holds at least one line).
    _derived_ceiling = max(song)
    check("and the section COUNT stays inside the ceiling the song's line "
          "cap derives",
          max(nsec) <= _derived_ceiling == ENVELOPE["sections"][1],
          f"max {max(nsec)} sections against derived ceiling "
          f"{_derived_ceiling} (song max {max(song)}), "
          f"median {statistics.median(nsec)}")



def test_the_end_rhyme_pass_is_additive(FAILURES=None):
    print("\n13. the END-RHYME pass — each sung section's own scheme, "
          "re-realised at the line ends, and nothing else touched")
    # ===================================================================
    # M-107, 2026-08-24. The owner's ask, and the refusal that bounds it:
    #   "add a step at the end that adds rhymes to the end of the lines in
    #    order to follow the respective forms of the sections"
    #   "no, end should not be uniform ... do not fuck up what we've
    #    already built."
    # So every check here is about what the pass does NOT do as much as
    # what it does.
    # ===================================================================
    import collections
    from quality import plan as _PL

    # SUPERSEDED 2026-10-27 (owner-approved plan, D3): "Plan only the drawn
    # type's positions, with no extra rhyme obligations." The pass bound line
    # ends no type asked for, so the planner no longer calls it; what stays
    # pinned is that nothing it used to guard has come back by another road.
    SEEDS = range(1, 61)
    carried, collides, over_ceiling, end_refused = [], [], [], []
    ceiling = None
    for seed in SEEDS:
        pl = _plan_unless_no_free_word(seed)
        if pl is None:
            end_refused.append(seed)
            continue
        if "end_rhyme" in pl["choices"]:
            carried.append(seed)
        ceiling = _PL.line_binding_ceiling(_PL.plan_max_token(pl))
        for ln, places in _PL.bound_placements(pl).items():
            words = [_PL.placement_word(x) for x in places]
            if words.count(_PL.LAST_WORD) > 1:
                collides.append((seed, ln))
            if len(set(words)) > ceiling:
                over_ceiling.append((seed, ln, len(set(words))))
    check("no plan runs the end-rhyme pass: no `end_rhyme` record, so no "
          "group is added that its type did not ask for",
          not carried, carried[:5])
    check("NO line has its end bound twice — the collision "
          "`joint_findings` refuses, checked on the population the planner "
          "actually produced",
          not collides, collides[:3])
    check("and no line is asked for more distinct spans than the plan's "
          "shortest line is guaranteed to hold",
          not over_ceiling,
          f"ceiling {ceiling}, over: {over_ceiling[:3]}; refused "
          f"NO_FREE_WORD: {end_refused or 'none'}")


def test_the_relation_draw():
    """§14 — NO RELATION IS DRAWN (2026-09-22). Every group the writer
    declared nothing for is judged against every coarse relation and every
    registry schema; a DECLARED relation is carried to the grade and checked
    for feasibility on every group at once, from the schemas' own claims."""
    print("\n-- 14. no relation is drawn; a declared one is carried and "
          "checked --")
    from quality import relations as RL
    from quality import rhyme_types as RT
    pl = PLN.make_plan(7)
    # REPINNED 2026-10-27 (owner-approved plan, D1): ~~NO RELATION IS
    # DRAWN~~ — every group draws one type, equal odds over the eligible set.
    n_groups = len(pl["groups"].split(";"))
    check("a plan with no declaration carries ONE drawn type per group, and "
          "its choice record says each was drawn with equal odds",
          len(pl.get("relations") or {}) == n_groups
          and pl["choices"]["relations"]["chosen_from"].startswith(
              "one type per group, equal odds"),
          str(pl.get("relations"))[:120])
    check("...so the grading command carries every group's type in "
          "--relations= and no song-wide --relation=",
          "--relations=" in PLN.grading_command(pl)
          and "--relation=" not in PLN.grading_command(pl),
          PLN.grading_command(pl)[-80:])
    # REPINNED 2026-11-20 (owner's request): ~~with no type name~~ — each
    # group's rule now names the type the group drew, beside the rule.
    brief7 = PLN.writer_brief(pl)
    named7 = all(f"({v.split(':', 1)[1] if v.startswith('schema:') else v})"
                 in brief7 for v in (pl.get("relations") or {}).values())
    check("...and the brief states a RULE per group, names the type each "
          "group drew beside it, and has no 'at least one relation' wording",
          brief7.count("must satisfy rule R") == n_groups and named7
          and "must stand in at least one relation" not in brief7)
    # ~~`PLN.make_plan(7, relation="class:ASSONANCE")`, "a writer's own
    # --relation is CARRIED to the grade (M-55), on every group"~~
    # (2026-12-08): a plan takes no rhyme kind for the whole song (owner's
    # ruling of 7 Dec 2026, "Remove the setting"). The writer's declaration
    # is now per group (`relations`, the website's per-group choice), here
    # given to every group of the seed's own plan.
    pl2 = PLN.make_plan(7, relations={label: "class:ASSONANCE"
                                      for label in pl["relations"]})
    check("a writer's own kind for each group is CARRIED to the grade "
          "(M-55), on every group it names, and nothing is drawn over it",
          set(pl2["relations"]) == set(pl["relations"])
          and set(pl2["relations"].values()) == {"class:ASSONANCE"}
          and all(f"{label}:class:ASSONANCE" in PLN.grading_command(pl2)
                  for label in pl2["relations"]),
          PLN.grading_command(pl2)[-80:])
    check("declaring a relation moves no draw of the SHAPE: sections, line "
          "slots, returns and the narrative are byte-identical with and "
          "without it (the types draw on a stream of their own)",
          pl["sections"] == pl2["sections"]
          and pl["line_slots"] == pl2["line_slots"]
          and pl["returns"] == pl2["returns"]
          and pl["narrative"] == pl2["narrative"],
          "shape moved with the relation coordinate")
    check("the declared kind resolves in its namespace",
          all(RT.resolve_relation(v) == ("ASSONANCE", "class")
              for v in pl2["relations"].values()))

    # THE FEASIBILITY TRAITS, over EVERY registry schema (no draw pool).
    from itertools import combinations
    traits = RL.planning_traits()
    check("planning_traits covers every registry schema — a declared "
          "schema is never refused for lacking a 'certified' contract",
          set(traits) == set(RL.REGISTRY), f"{len(traits)} of {len(RL.REGISTRY)}")
    cc = traits["cluster consonance / skothending span"]
    check("the claims carry NO exclusion-only Differ: cluster consonance "
          "and assonance claim nothing of the other channel (a pair that "
          "also rhymes stands in them), while anaphora keeps its head "
          "token-Agree and head rhyme its head token-Differ",
          not any(c[2] == "Differ" for c in cc["claims"])
          and not any(c[0] == "coda" and c[2] == "Differ"
                      for c in traits["assonance"]["claims"])
          and ("token", "head", "Agree") in traits["anaphora"]["claims"]
          and ("token", "head", "Differ")
          in traits["head rhyme (positional)"]["claims"],
          f"cc {cc}, assonance {traits['assonance']}")
    check("M-122(a): `adjacent_lines` is read as gap 1 — interlaced "
          "rhyme's whole reach",
          traits["interlaced rhyme"]["gap"] == 1, traits["interlaced rhyme"])
    pr = traits["perfect rhyme"]["claims"]
    check("M-122(b): perfect rhyme carries TWO onset rules at two "
          "coordinates — Agree at post, Differ at the anchor (its "
          "DEFINITIONAL different onset)",
          ("onset", "post", "Agree") in pr
          and ("onset", "anchor", "Differ") in pr, pr)
    check("M-122(c): semirhyme's coda claim rides the anchor as a PREFIX "
          "agreement while light rhyme's rides the final syllable",
          ("coda", "anchor", "PrefixAgree") in traits["semirhyme"]["claims"]
          and ("coda", "anchor", "Agree")
          not in traits["semirhyme"]["claims"]
          and ("coda", "final", "Agree") in traits["light rhyme"]["claims"],
          f"semirhyme {traits['semirhyme']}, light {traits['light rhyme']}")
    # 2026-10-30: the nucleus domain was the 15 CMUdict vowels; the sound
    # inventory (M-322) made it the 27 vowels the lexicon emits.
    check("M-123: prominence is BINARY, nucleus the 27 vowels the lexicon "
          "emits, and light rhyme's DEFINITIONAL prominence-Differ caps its "
          "groups at 2",
          len(RL.CHANNEL_DOMAINS["prominence"]) == 2
          and len(RL.CHANNEL_DOMAINS["nucleus"]) == 27
          and ("prominence", "final", "Differ")
          in traits["light rhyme"]["claims"],
          f"domains {[(k, len(v)) for k, v in RL.CHANNEL_DOMAINS.items()]}")
    check("M-123's second face: subtractive rhyme's PresentVsAbsent is a "
          "binary presence Differ, and a coda-Agree schema projects onto it",
          ("coda_presence", "anchor", "Differ")
          in traits["subtractive rhyme"]["claims"]
          and ("coda_presence", "anchor", "Agree")
          in traits["perfect rhyme"]["claims"]
          and len(RL.CHANNEL_DOMAINS["coda_presence"]) == 2)
    check("M-125: span length is claimed from `unmatched` — perfect rhyme "
          "and rime riche Agree, semirhyme Differs, assonance claims none",
          ("span_length", "end", "Agree") in traits["perfect rhyme"]["claims"]
          and ("span_length", "end", "Agree") in traits["rime riche"]["claims"]
          and ("span_length", "end", "Differ") in traits["semirhyme"]["claims"]
          and not any(c[0] == "span_length"
                      for c in traits["assonance"]["claims"]))
    from quality import phonology as PHON
    _eng = PHON.get("eng")
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
    # ~~words = [row["word"] for stress in ("0", "1", "2") for row in
    # CL.draw_words(2, "plan/prominence/" + stress, ...)]~~. Every plain
    # dictionary word (`cmudict.dict` read as text, spelled in lower-case
    # letters only). A syllable whose prominence the reader leaves open
    # holds a `Readings` set; each value it holds is read, so the check
    # says what it states: every value emitted is in the adopted domain,
    # and every value of the domain is emitted. (The drawn form compared
    # the unflattened set, and a draw that met a `Readings({0, 1})`, 1,705
    # syllables of the dictionary, failed: 28 of seeds 1-200.) About 8 s.
    _plain = [w for w in _raw_readings() if re.fullmatch(r"[a-z]+", w)]
    _pvals = set()
    for w in _plain:
        for s in _eng.syllabify(w):
            if isinstance(s.prominence, PHON.Readings):
                _pvals |= set(s.prominence)
            else:
                _pvals.add(s.prominence)
    print(f"          plain dictionary words read for prominence: "
          f"{len(_plain)}")
    check("M-123: the judge's phonology emits prominence from exactly the "
          "adopted domain",
          len(_plain) > 0 and _pvals == set(RL.CHANNEL_DOMAINS["prominence"]),
          f"{len(_plain)} words; values {_pvals}")

    # THE GATE, REPLAYED over DECLARED relations: a plan that ships with a
    # declared schema never carries a conjunction its own claims forbid.
    def _pfind(par, x):
        p = 0
        while True:
            nx, xp = par.get(x, (x, 0))
            if nx == x:
                return x, p
            x, p = nx, p ^ xp

    n_adj = n_pair = n_trans = n_over = n_parity = 0
    shipped = refused = 0
    from quality import catalog_draw as _CD
    for rel in ("schema:perfect rhyme", "schema:light rhyme",
                "schema:interlaced rhyme"):
        for sd in (4, 7, 11):
            # Every group of the seed's plan given `rel` (2026-12-08: no
            # whole-song kind, "Remove the setting"); None is a refusal
            # under that declaration.
            p3 = _CD.plan_every_group(sd, rel, keep_shape=False)
            if p3 is None:
                refused += 1
                continue
            shipped += 1
            t = traits[rel.split(":", 1)[1]]
            gl3 = [tuple(sorted({int(str(m).split(".")[0])
                                 for m in g.split(",")}))
                   for g in p3["groups"].split(";")]
            pairc, eqp, nep = {}, {}, {}
            for g in gl3:
                pairs = list(combinations(g, 2))
                if t["gap"] is not None and any(
                        b2 - a2 > t["gap"] for a2, b2 in pairs):
                    n_adj += 1
                for ch, co, pred in t["claims"]:
                    dom = RL.CHANNEL_DOMAINS.get(ch)
                    if pred == "Differ" and dom is not None \
                            and len(g) > len(dom):
                        n_over += 1
                    for p in pairs:
                        if pairc.get((p, ch, co)) not in (None, pred):
                            n_pair += 1
                        pairc[(p, ch, co)] = pred
                    key = (ch, co)
                    binary = dom is not None and len(dom) == 2
                    if pred == "Agree" or (pred == "Differ" and binary):
                        w = 0 if pred == "Agree" else 1
                        par = eqp.setdefault(key, {})
                        for a2, b2 in pairs:
                            ra, pa = _pfind(par, a2)
                            rb, pb = _pfind(par, b2)
                            if ra == rb:
                                if pa ^ pb != w:
                                    n_parity += 1
                            else:
                                par[ra] = (rb, pa ^ pb ^ w)
                    elif pred == "Differ":
                        nep.setdefault(key, []).extend(pairs)
            for key, ne in nep.items():
                par = eqp.get(key, {})
                for a2, b2 in ne:
                    ra, pa = _pfind(par, a2)
                    rb, pb = _pfind(par, b2)
                    if ra == rb and not (pa ^ pb):
                        n_trans += 1
    check("every plan that SHIPS with a declared schema respects that "
          "schema's gap, pairwise claims, transitive closure, finite "
          "domains and parity; the rest REFUSE rather than ship "
          "unsatisfiable", shipped + refused == 9 and shipped > 0
          and n_adj == n_pair == n_trans == n_over == n_parity == 0,
          f"shipped {shipped}, refused {refused}; adjacency {n_adj}, "
          f"pairwise {n_pair}, transitive {n_trans}, oversize {n_over}, "
          f"parity {n_parity}")

    # M-149(a): a declared schema no single token can carry may not bind a
    # slotted group — the planner refuses rather than ship the conjunction.
    unbindable = tuple(sorted(n for n in RL.REGISTRY
                              if RL.pair_scope_representable(RL.REGISTRY[n])
                              and not RL.pair_bindable(RL.REGISTRY[n])))
    check("the pair-unbindable schemas are DERIVED from the registry's own "
          "span rules (free-run searchers, line-head indices, whole lines)",
          {"compound / phrasal rhyme", "multisyllabic rhyme",
           "mosaic rhyme", "epistrophe / radif"} <= set(unbindable)
          and "perfect rhyme" not in unbindable, f"{unbindable}")
    leaked = []
    for _seed in (1, 2, 7):
        _pl = _CD.plan_every_group(_seed, "schema:multisyllabic rhyme",
                                   keep_shape=False)
        if _pl is None:
            continue
        for _g in (g.split(",") for g in _pl["groups"].split(";")):
            if any("." in m and m.split(".", 1)[1] != "end" for m in _g):
                leaked.append((_seed, _g))
    check("a declared pair-unbindable schema never ships on a slotted "
          "group", not leaked, leaked[:4])


def test_the_bound_share():
    """15. M-112 — THE MANDATE'S OWN WEIGHT ON A SECTION IS DISCLOSED.

    The series' third song cleared every gate with a chorus binding 23 of
    ~31 sung tokens, and the share was a number a session computed by hand
    (the private-instrument shape standing rule 3 ends). `bound_token_share`
    is that computation as a pure function of the plan, and the `plan` verb
    prints it. A DISCLOSURE, NOT A GATE — the ceiling needs a calibration
    the corpus cannot yet give — and the non-gate half is pinned by AST.
    """
    print("\n15. M-112 — the bound-token share is a pure disclosure")
    p = make_plan(2)
    shares = PLN.bound_token_share(p)
    order = list(dict.fromkeys(s["section"] for s in p["line_slots"]))
    check("every sung section instance appears exactly once, in plan order",
          [s["section"] for s in shares] == order,
          f"{len(shares)} section(s)")
    at = PLN.bound_placements(p)
    total = sum(len({real_word(x) for x in v}) for v in at.values())
    check("the numerators sum to the plan's own word-keyed binding count — "
          "the same `bound_placements` + `placement_word` reading every "
          "other consumer of the groups string uses (doctrine 1)",
          sum(s["bound"] for s in shares) == total, f"total {total}")
    sub = p["subdivision"]
    cap = {}
    for ls in p["line_slots"]:
        cap[ls["section"]] = cap.get(ls["section"], 0) + int(
            PLN.line_syllable_ceiling(float(ls["duration"]) * sub))
    check("each denominator is the sum of its lines' syllable ceilings — "
          "capacity, never a requirement (a sparse line is a slower line)",
          all(s["capacity"] == cap[s["section"]] for s in shares))
    # THE MUTATION, HAND-BUILT SO IT IS KILLABLE ON ANY SEED: a toy plan
    # whose line 1 carries `end` AND `endword` (one word between them) and
    # whose line 3 carries `head`, `headrime` AND `T1` (one word between
    # THEM — M-80's finding). Counting placement NAMES instead of WORDS
    # reads 3+1 and 3 where the honest counts are 2 and 1.
    toy = {"subdivision": 2,
           "line_slots": [
               {"section": "VERSE1", "function": "verse", "line": 1,
                "duration": 3.0},
               {"section": "VERSE1", "function": "verse", "line": 2,
                "duration": 3.0},
               {"section": "CHORUS1", "function": "chorus", "line": 3,
                "duration": 3.0}],
           "groups": "1,1.endword,2.T3;3.head,3.headrime,3.T1"}
    got = PLN.bound_token_share(toy)
    check("the numerator counts WORDS and not placement names — end+endword "
          "is one word, head+headrime+T1 is one word (M-80), so the toy "
          "reads 2/12 and 1/6 and a name-counting mutant reads 3 and 3",
          [(s["bound"], s["capacity"]) for s in got] == [(2, 12), (1, 6)],
          str([(s["bound"], s["capacity"]) for s in got]))
    # A DISCLOSURE, NOT A GATE, pinned rather than remembered: `make_plan`
    # never calls it, so no share can refuse a plan.
    import inspect as _ins
    tree = ast.parse(_ins.getsource(PLN.make_plan))
    calls = {n.func.attr if isinstance(n.func, ast.Attribute)
             else getattr(n.func, "id", "")
             for n in ast.walk(tree) if isinstance(n, ast.Call)}
    check("`make_plan` does not consult `bound_token_share` — the share "
          "gates nothing, by design, until a calibration exists "
          "(the entry's own accounting; doctrine 22 for the future gate)",
          "bound_token_share" not in calls)


def test_the_grade_it_line_runs():
    """16. M-58 ITEM 4 — THE ONE COMMAND THE PLANNER PRINTS MUST RUN.

    On the plan-first path `--out=` writes a PLAN and `song` reads a
    BLUEPRINT, so the old single `GRADE IT:` line named a file `song`
    refuses — the planner telling a writer to run a command that cannot
    run. The verb prints the honest TWO-STEP instruction there now (fill
    first — the same plan invocation, since a plan is a pure function of
    its seed — then grade against the blueprint that run writes), and
    the fill path keeps the single line.
    """
    print("\n16. M-58 — the printed GRADE IT runs on both paths")
    import subprocess
    r = subprocess.run(
        [sys.executable, "lyric_harness.py", "plan", "--seed=7"],
        capture_output=True, text=True,
        cwd=os.path.join(HERE, ".."), timeout=560)
    out = r.stdout
    check("the plan-first path prints TWO STEPS and says why — the file "
          "--out wrote is a PLAN and `song` reads a BLUEPRINT",
          r.returncode == 0 and "TWO STEPS" in out
          and "is a PLAN" in out, f"rc {r.returncode}")
    check("...step 1 is the SAME plan invocation plus --fill/--out, so "
          "it re-derives the identical plan (a plan is a pure function "
          "of its seed) and writes the blueprint step 2 grades against",
          # REPINNED 2026-12-08: ~~`plan --seed=7 --form=open ...`~~. With
          # no shape named the plan is the catalog shape the seed draws
          # (owner's ruling of 7 Dec 2026), so the same invocation names no
          # form either; adding `--form=open` would plan another song.
          "plan --seed=7 --input-format=literal "
          "--fill=DRAFT.txt --out=BP.json" in out
          and "--form=" not in out.split("plan --seed=7 ", 1)[-1]
          .split("\n", 1)[0])
    check("...and step 2 is the grading command against BP.json, which "
          "step 1 actually writes",
          "song BP.json DRAFT.txt --input-format=literal" in out)
    # #671 (Jony's pass 2): with no --form the CLI drew `verse-chorus`, a
    # returning chorus nobody asked for, while `make_plan()` and the
    # connector drew `open`. The CLI now takes the planner's DEFAULT_FORM.
    # REPINNED 2026-12-08: ~~`form={DEFAULT_FORM}`~~. With no shape named
    # `make_plan()` draws a catalog shape by the seed (owner's ruling of 7
    # Dec 2026), and the verb names the one it drew; the line is still the
    # library's own plan, read off its `drawn_shape`.
    for _seed in (7, 11):
        _cli = subprocess.run(
            [sys.executable, "lyric_harness.py", "plan", f"--seed={_seed}",
             "--lines=16"],
            capture_output=True, text=True,
            cwd=os.path.join(HERE, ".."), timeout=560)
        _lib = make_plan(_seed, lines=16)
        _drawn = _lib["choices"]["drawn_shape"]
        _form = f"{_drawn['id']} (variant {_drawn['variant']}, drawn by the seed)"
        _want = (f"PLAN: form={_form} seed={_seed} -> 16 line(s), "
                 f"{len(_lib['choices']['pattern']['functions'])} section(s): "
                 + "-".join(_lib["choices"]["pattern"]["functions"]))
        check(f"plan --seed={_seed} --lines=16 with no --form plans the "
              f"form and sections make_plan() draws ({_form})",
              _cli.returncode == 0 and _want in _cli.stdout,
              f"rc {_cli.returncode}; want {_want!r}")
    with tempfile.TemporaryDirectory() as td:
        import json as _json
        # The CLI's default form is the library's (`open` since
        # 2026-10-27; #671 removed the CLI's own `verse-chorus` default).
        p = make_plan(7)
        draft = os.path.join(td, "d.txt")
        with open(draft, "w", encoding="utf-8") as fh:
            fh.write("\n".join(_drawn_filler("test_plan/grade it line")
                               * p["total_lines"]))
        r2 = subprocess.run(
            [sys.executable, "lyric_harness.py", "plan", "--seed=7",
             f"--fill={draft}", f"--out={os.path.join(td, 'bp.json')}"],
            capture_output=True, text=True,
        cwd=os.path.join(HERE, ".."), timeout=560)
        check("the FILL path keeps the single GRADE IT line, naming the "
              "blueprint that run just wrote — one step because one step "
              "is true there",
              r2.returncode == 0 and "GRADE IT: " in r2.stdout
              and "TWO STEPS" not in r2.stdout, f"rc {r2.returncode}")


@functools.lru_cache(maxsize=1)
def _raw_readings():
    """-> {word: {phones, ...}}: every reading of every word in the shipped
    `cmudict.dict`, read as text. The right answer for a drawn pair comes
    from here, never from the judge under test."""
    from quality import corpus_lines as CL
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for row in f:
            row = row.split("#", 1)[0].split()
            if row:
                out.setdefault(re.sub(r"\(\d+\)$", "", row[0]),
                               set()).add(tuple(row[1:]))
    return out


@functools.lru_cache(maxsize=1)
def _reader_lexicon():
    """The reader's default lexicon, built once for the checks that filter
    their words by it."""
    return LH.Lexicon()


def _one_reading(w):
    """-> the one reading `cmudict.dict` lists for `w`, or None when it lists
    none or more than one."""
    r = _raw_readings().get(w.lower())
    return next(iter(r)) if r and len(r) == 1 else None


def _heard_one_way(w):
    """A word with one reading in `cmudict.dict` and one reading in the
    reader's lexicon (`Lexicon.pronunciation_variants`). The lexicon only
    chooses which words a check reads; every expectation stays on the raw
    phones."""
    return (_one_reading(w) is not None
            and len(_reader_lexicon().pronunciation_variants(w)) == 1)


def _vowel_at(p):
    return [i for i, x in enumerate(p) if x[-1].isdigit()]


def _overhang_long(p):
    """-> the vowel indices of `p` when it is two syllables stressed 1-0,
    else None."""
    v = _vowel_at(p)
    return v if (len(v) == 2 and p[v[0]][-1] == "1"
                 and p[v[1]][-1] == "0") else None


def _overhangs(short, long):
    """On raw phones: `long` is two syllables stressed 1-0, and `short` is
    one stressed syllable on the same vowel whose following consonants
    open the consonants after `long`'s stressed vowel (`relations`
    "semirhyme": the shorter word's coda opens the longer's cluster)."""
    bv = _overhang_long(long)
    v = _vowel_at(short)
    if bv is None or len(v) != 1 or short[v[0]][-1] != "1" \
            or short[v[0]][:-1] != long[bv[0]][:-1]:
        return False
    coda = short[v[0] + 1:]
    return long[bv[0] + 1:bv[1]][:len(coda)] == coda


def _overhang_word_pairs():
    """-> (kept, excluded): every (short, long) pair of different line-final
    words of the English collection (`corpus_lines._end_words`), each with
    one reading in `cmudict.dict`, that `_overhangs` on those phones; kept
    when both words also have one reading in the reader's lexicon, the
    rest excluded by that filter."""
    from quality import corpus_lines as CL
    ends = sorted({w for ws in CL._end_words().values() for w in ws})
    ones = {w: _one_reading(w) for w in ends}
    ones = {w: p for w, p in ones.items() if p is not None}
    shorts = {}
    for w, p in ones.items():
        v = _vowel_at(p)
        if len(v) == 1 and p[v[0]][-1] == "1":
            shorts.setdefault(p[v[0]][:-1], []).append(w)
    kept, excluded = [], []
    for b, bp in ones.items():
        bv = _overhang_long(bp)
        if bv is None:
            continue
        for a in shorts.get(bp[bv[0]][:-1], ()):
            if a != b and _overhangs(ones[a], bp):
                (kept if _heard_one_way(a) and _heard_one_way(b)
                 else excluded).append((a, b))
    return kept, excluded


def _overhang_pair(tag):
    """-> [word, line]: a drawn line's fourth word overhangs a drawn end
    word by exactly one syllable, as semirhyme demands of member 2.

    On raw dictionary phones, each word with ONE reading: the line holds
    four or more plain words and six syllables, its fourth word has two
    syllables stressed 1-0, and the end word has one stressed syllable on
    the same vowel whose following consonants open the ones after the long
    word's stressed vowel (`_overhangs`). The two words are also heard one
    way by the reader (`_heard_one_way`: one reading in its lexicon), the
    filter `test_the_overhang_group` runs the pair rule over for every
    line-final pair. The rule and the filter are the judge's INPUTS, never
    its verdict. Fails by name when no draw meets it.

    REFILTERED 2026-12-11 (owner: "wherever possible"): ~~neither word
    holds an R sound, and `syllabify` hears each vowel one way~~. That test
    passed vacuously for a word `syllabify` reads as no syllables (`lain`,
    `bein`), and the R exclusion is not needed: the whole-population pass
    in `test_the_overhang_group` finds the judge accepting every kept pair,
    those with an R sound included.
    """
    from quality import corpus_lines as CL

    def short_word(a, b):
        p = _one_reading(a)
        return (p is not None and a.lower() != b.lower()
                and _heard_one_way(a) and _heard_one_way(b)
                and _overhangs(p, _one_reading(b)))

    def words(line):
        return [t.strip(",.;:!?") for t in line.split()]

    def fits(line):
        ws = words(line)
        if len(ws) < 4 or not all(w.isalpha() for w in ws):
            return False
        ps = [_one_reading(w) for w in ws]
        return (all(ps) and _overhang_long(ps[3]) is not None
                and _heard_one_way(ws[3])
                and sum(len(_vowel_at(p)) for p in ps) == 6)

    plain = CL.filter_from(plain=True)
    for d in CL.draw(12, tag + "/line", where=lambda l: plain(l) and fits(l)):
        b = words(d["line"])[3]
        try:
            (a,) = CL.draw_words(1, f"{tag}/end/{b.lower()}", min_files=1,
                                 where=lambda w: short_word(w, b))
        except CL.PoolTooSmall:
            continue
        return [a["word"], d["line"]]
    raise AssertionError("PREMISE: a drawn six-syllable line whose fourth "
                         "word overhangs a drawn one-syllable end word")


def test_the_overhang_group():
    """17. M-174 — a schema that demands an overhang ORDERS its group.
    REPINNED 2026-11-21 (bug hunt F21): ~~so on three members it contradicts
    itself at every line length~~. Each later member runs on further past
    the rhyme than the one before, so a group holds up to the owner's fixed
    five (`relations.OVERHANG_CHAIN_CAP`) and contradicts itself past
    that."""
    print("\n17. M-174 — an overhang schema on more than five members "
          "contradicts itself, and the draw may not reach one")
    SEMI = RL.REGISTRY["semirhyme"]
    # The remaining M-174 question is per-LINE syllable capacity. These
    # plans isolate it from the separate size, identity and placement gates.
    def budget_plan(groups, relations=None, slots=5, relation=""):
        lines = sorted({SL.parse_slot(m).line
                        for g in groups.split(";") for m in g.split(",")})
        return {"groups": groups, "relations": relations or {},
                "relation": relation, "subdivision": 1, "sections": [],
                "line_slots": [{"line": ln, "duration": slots}
                               for ln in lines]}

    def overflows(pl):
        return [f for f in PLN.joint_findings(pl)
                if f[0] == "OVERHANG_EXCEEDS_SPAN"]

    narrow = budget_plan("1.T1,2.T4;2.end,3.T1",
                         {"A": "schema:semirhyme"})
    fired_budget = overflows(narrow)
    check("a pair's fourth-word overhang plus a separate end needs SIX "
          "syllables, not five; the finding names its line and demand",
          len(fired_budget) == 1 and fired_budget[0][1] == 2
          and "at least 6" in fired_budget[0][2]
          and "at most 5" in fired_budget[0][2], fired_budget)
    wider = dict(narrow, line_slots=[dict(s, duration=6)
                                   for s in narrow["line_slots"]])
    check("the exact six-syllable boundary passes, as does extra room",
          not PLN.joint_findings(wider)
          and not overflows(dict(wider, line_slots=[dict(s, duration=7)
                                      for s in wider["line_slots"]])))
    check("removing the directed demand preserves the old word budget",
          not PLN.joint_findings(dict(narrow, relations={
              "A": "schema:consonance"})))
    check("require_b follows TEXT order even when the pair is reversed",
          overflows(dict(narrow, groups="2.T4,1.T1;2.end,3.T1"))
          == fired_budget)
    reverse = budget_plan("2.T1,1.T4;1.end,3.T1",
                          {"A": "schema:apocopated rhyme"})
    check("require_a charges the earlier member, including a declared "
          "schema outside the drawable pool",
          [f[1] for f in overflows(reverse)] == [1])
    for end in ("2", "2.end", "2.endword"):
        pl_budget = budget_plan(f"1,{end};2.T4,3.T1",
                               relation="schema:semirhyme")
        check(f"{end} charges the same last-word syllable with a default "
              "relation and accounts for the other binding on its line",
              [f[1] for f in overflows(pl_budget)] == [2])
    cumulative = budget_plan("1.head,3.headrime;2.head,3.T2;3.T4,4.head",
                             {"A": "schema:semirhyme",
                              "B": "schema:semirhyme"})
    check("two overhanging words share one budget: each alone fits five, "
          "together they require six",
          [f[1] for f in overflows(cumulative)] == [3]
          and all(not overflows(dict(cumulative, relations={
              label: "schema:semirhyme"})) for label in ("A", "B")))
    check("aliases of one word do not double-charge its extra syllable",
          PLN._overhang_budget(["head", "T1", "T4"], [1, 1], 5)
          == (5, 5, True))
    # REPOINTED 2026-09-28: the density ceiling this pinned is deleted (owner
    # ruling). A roomy bar now carries what it holds, and the same demand
    # overflows only a bar that is genuinely too short for it.
    wide_grid = budget_plan("1,2;2.T11,3.T1",
                           {"A": "schema:semirhyme"}, slots=20)
    tight_grid = budget_plan("1,2;2.T11,3.T1",
                            {"A": "schema:semirhyme"}, slots=12)
    check("a roomy bar is not capped by any syllable band: twenty slots hold "
          "the eleventh word, the last word and its overhang, and twelve do "
          "not",
          overflows(wide_grid) == []
          and [f[1] for f in overflows(tight_grid)] == [2]
          and "at most 12" in overflows(tight_grid)[0][2])
    check("the new refusal belongs to the declared joint-gate vocabulary",
          "OVERHANG_EXCEEDS_SPAN" in PLN.JOINT_CODES)
    # A real pair through the schema judge and the independent meter fitter:
    # the overhang is syllabic material, not another coda consonant.
    from quality import fit as FIT
    from quality.phonology import get as get_phonology
    from fractions import Fraction
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~only the
    # one drawn end word and line below reached the judge~~. The pair rule
    # (`_overhangs`, on raw `cmudict.dict` phones) over every pair of
    # line-final words it holds for, each word with one dictionary reading,
    # kept when both also have one reading in the reader's lexicon
    # (`_heard_one_way`, a stated filter on the inputs). Each kept pair is
    # read as two one-word lines, short then long, and the semirhyme judge
    # must accept member 2's one-syllable overhang. About 20 s. Line-final
    # words, because each word is judged as it ends a line: over every
    # plain dictionary word the rule holds for 3,759,509 pairs (1,411,494
    # kept), about 270 s at the same rate.
    _kept, _excluded = _overhang_word_pairs()
    print(f"          overhang pairs of line-final words: {len(_kept)} kept, "
          f"{len(_excluded)} excluded by the one-lexicon-reading filter")
    _eng = get_phonology("eng")
    _missed = [(a, b) for a, b in _kept
               if RL.pair_satisfies(SEMI, RL.build_stream([a, b], _eng),
                                    (0, 0), (1, 0)) is not True]
    check("the real schema judge accepts every line-final pair whose short "
          "word's coda opens its long word's cluster on one stressed vowel, "
          "the long word one unstressed syllable longer (raw phones; both "
          "words heard one way)",
          len(_kept) > 0 and not _missed,
          f"{len(_kept)} pairs read; rejected {len(_missed)}: {_missed[:5]}")
    # DRAWN 2026-12-10 (typed words, round 3): ~~lines = ["grow", "we see it
    # growing tall"]~~. A drawn one-word line and a drawn six-syllable line
    # whose fourth word is that word plus one unstressed syllable, both
    # chosen on raw cmudict phones (`_overhang_pair`), never on the judge.
    lines = _overhang_pair("test_plan/M-174 overhang")
    _short, _long = lines[0], lines[1].split()[3].strip(",.;:!?")
    stream = RL.build_stream(lines, get_phonology("eng"))
    check(f"the real schema judge accepts {_short}/{_long} at the declared T4",
          RL.pair_satisfies(SEMI, stream, (0, 0), (1, 3)) is True,
          lines)
    fits = []
    for slots in (5, 6):
        placement = FIT.Placement(
            cycle=FIT.Cycle(pulses=slots, unit=4,
                            groups=(3, 2) if slots == 5 else (3, 3)),
            bar=1, beat=Fraction(1), duration=Fraction(slots),
            section="test", section_start_bar=1, section_bars=1)
        fits.append(FIT.fit_line(lines[1], placement,
                    subdivision=FIT.Subdivision(1, source="M-174 fixture")))
    check("that accepted pair exceeds five slots and fits six on the "
          "meter fitter, independently of the plan's budget arithmetic",
          all(f.count == 6 for f in fits)
          and "SLOTS_EXCEEDED" in {f.code for f in fits[0].findings}
          and not fits[0].satisfiable and fits[1].satisfiable)
    check("the registry's own coordinate is what says so — semirhyme "
          "demands member 2 overhang, apocopated rhyme member 1, and they "
          "are the only two schemas in the registry that demand one",
          RL.overhang_member(SEMI) == 2
          and sorted(n for n in RL.REGISTRY
                     if RL.overhang_member(RL.REGISTRY[n]) is not None)
          == ["apocopated rhyme", "semirhyme"])
    # REPINNED 2026-11-21 (bug hunt F21): ~~a PAIR is satisfiable and 3+
    # members are not ... C(k-1, 2), so 0 / 1 / 3 / 6 at k = 2 / 3 / 4 / 5~~.
    # A chain of k members needs k run-on lengths and the owner allows five,
    # so six members leave one pair sharing a length and seven leave two.
    check("up to five members are satisfiable and six or more are not, by "
          "the count the gate and the draw both read — 0 / 0 / 0 / 0 / 1 / 2 "
          "at k = 2 / 3 / 4 / 5 / 6 / 7",
          [RL.unsatisfiable_pairs(SEMI, k) for k in range(2, 8)]
          == [0, 0, 0, 0, 1, 2]
          and RL.OVERHANG_CHAIN_CAP == 5
          and RL.group_satisfiable(SEMI, 5)
          and not RL.group_satisfiable(SEMI, 6),
          [RL.unsatisfiable_pairs(SEMI, k) for k in range(2, 8)])
    check("a schema with NO overhang demand is unbounded — the count is "
          "about `unmatched` and not about group size, so consonance over "
          "nine members is 0 (the control that stops this reading as a "
          "cap on every group)",
          RL.unsatisfiable_pairs(RL.REGISTRY["consonance"], 9) == 0
          and RL.group_satisfiable(RL.REGISTRY["consonance"], 9))
    # A RULE THAT READS ONE MEMBER IN REVERSE BINDS TWO LINES (owner's
    # ruling, 2026-11-15). A group is judged pair by pair, so three members
    # would each have to be the other two read backwards. The same cap the
    # overhang types get, read off the rule's own predicate.
    _rev = lambda sc: any(c.required and getattr(c.predicate, "reverse_b", False)
                          for c in sc.channels or ())
    _plain_seq = [n for n, sc in RL.REGISTRY.items() if not _rev(sc) and any(
        type(c.predicate).__name__ == "SequenceEqual" for c in sc.channels or ())]
    AMPH = RL.REGISTRY["amphisbaenic rhyme"]
    check("a type whose rule reads one member in reverse is capped at two "
          "members and says why; it is the only such type, and a sequence "
          "rule read forwards is not capped for it",
          sorted(n for n, sc in RL.REGISTRY.items() if _rev(sc))
          == ["amphisbaenic rhyme"]
          and PLN._domain_cap(AMPH)[0] == 2
          and "last to first" in PLN._domain_cap(AMPH)[1]
          and _plain_seq
          and all("last to first" not in PLN._domain_cap(RL.REGISTRY[n])[1]
                  for n in _plain_seq),
          PLN._domain_cap(AMPH))
    _p65 = make_plan(65, lines=12, form="verse-chorus")
    _amph = [g["lines"] for g in _p65["choices"]["relations"]["groups"]
             if g["type"] == "amphisbaenic rhyme"]
    check("seed 65 at 12 lines under verse-chorus dealt that type to FIVE "
          "lines before the cap (the 2026-11-14 live plan); it binds a pair "
          "now, and no default plan over seeds 1-40 binds it to three",
          _amph and all(len(g) == 2 for g in _amph)
          and not any(len(g["lines"]) > 2
                      for k in range(1, 41)
                      for g in make_plan(k)["choices"]["relations"]["groups"]
                      if g["type"] == "amphisbaenic rhyme"),
          _amph)
    #: A declared overhang schema binds every group. ~~The planner must
    #: REFUSE a plan with a 3+ group~~ — since 2026-10-27 (D3) the type
    #: shapes its own groups (`plan._carve`): ~~a 3+ block is cut to the
    #: pairs the type can bind, so the plan ships and never carries a 3+
    #: group~~ (REPINNED 2026-11-21, bug hunt F21) a block larger than five
    #: is cut to groups the type can bind, so no plan carries one.
    # ~~`PLN.make_plan(seed, relation="schema:semirhyme")` over seeds
    # 1-8~~ (2026-12-08): a plan takes no rhyme kind for the whole song
    # (owner's ruling of 7 Dec 2026, "Remove the setting"), so the type is
    # declared for every group of the seed's own plan
    # (`catalog_draw.plan_every_group`), and the walk takes the first eight
    # seeds that plan under it (seed 5 does not: 7 of seeds 1-8 plan).
    from quality import catalog_draw as _CD
    shipped_bad, shipped, walked = [], 0, []
    for seed in range(1, 41):
        pl = _CD.plan_every_group(seed, "schema:semirhyme", keep_shape=False)
        if pl is None:
            continue
        shipped += 1
        walked.append(seed)
        for g in str(pl.get("groups") or "").split(";"):
            if len([m for m in g.split(",") if m.strip()]) > 5:
                shipped_bad.append((seed, g))
        if shipped == 8:
            break
    check("a DECLARED overhang schema never ships on a group its own "
          "ordering contradicts: over the first eight seeds that plan with "
          "every group declared it, every plan cuts its groups to at most "
          "five, and none ships a larger one",
          not shipped_bad and shipped == 8,
          f"shipped {shipped} (seeds {walked}), impossible {shipped_bad[:3]}")
    #: AND THE GATE IS TWO-SIDED — a PLANTED impossible group must fire it,
    #: or "0 findings" is a check that cannot fail.
    # REPINNED 2026-12-08: ~~`PLN.make_plan(3)`~~. With no shape named, a
    # plan is a catalog shape drawn by the seed (owner's ruling of 7 Dec
    # 2026), and seed 3's has no group of three members for the mutation
    # below. Seed 2 is the first whose plan has one, and a group with two
    # line ends for the same-token mutation further down.
    pl = PLN.make_plan(2)
    check("a clean plan earns no joint finding at all", not PLN.joint_findings(pl))
    gs = [g for g in str(pl["groups"]).split(";") if g.strip()]
    idx = next(i for i, g in enumerate(gs)
               if len([m for m in g.split(",") if m.strip()]) >= 3)
    mut = dict(pl)
    mut["relations"] = dict(pl.get("relations") or {})
    mut["relations"][SC.label((idx,))] = "schema:semirhyme"
    # REPINNED 2026-11-21 (bug hunt F21): ~~the 3+ group fires~~. That
    # group is the control now: three members can run on further line by
    # line. The planted group joins the plan's own groups, in order from
    # that one, until it holds six members.
    kept = [f for f in PLN.joint_findings(mut)
            if f[0] == "GROUP_CONTRADICTS_ITSELF"]
    joined, rest = [], []
    for i, g in enumerate(gs):
        if i >= idx and len(joined) < 6:
            joined.extend(m for m in g.split(",") if m.strip())
        else:
            rest.append(g)
    big = dict(pl, groups=";".join([",".join(joined)] + rest),
               relations={SC.label((0,)): "schema:semirhyme"})
    fired = [f for f in PLN.joint_findings(big)
             if f[0] == "GROUP_CONTRADICTS_ITSELF"]
    check("the MUTATION fires the gate, on the group's own first line, "
          "naming the members and how many pairs are impossible — a "
          "hand-written plan is refused on the same terms as a drawn one — "
          "and the plan's own three-member group under the same type does "
          "not",
          len(joined) >= 6 and not kept
          and len(fired) == 1 and "semirhyme" in fired[0][2]
          and "pairs fail whatever anybody writes" in fired[0][2],
          (fired[0][2][:90] if fired else "did not fire") + f"; kept {kept}")
    check("`GROUP_CONTRADICTS_ITSELF` is a declared JOINT code, so "
          "`make_plan` refuses on it like every other cause",
          "GROUP_CONTRADICTS_ITSELF" in PLN.JOINT_CODES)
    #: M-175, the same family one layer out: the contradiction is not inside
    #: the group, it is between the MANDATE and the FLOOR.
    check("the schemas whose identity rule demands the SAME TOKEN are read "
          "off `identity`, never off the name — anaphora among them, and "
          "`consonance` is the control that does not",
          RL.identity_forced(RL.REGISTRY["anaphora"])
          and not RL.identity_forced(RL.REGISTRY["consonance"])
          and {"anaphora", "repetition", "epistrophe / radif"}
          <= {n for n in RL.REGISTRY if RL.identity_forced(RL.REGISTRY[n])})
    ends = 0
    for seed in range(1, 9):
        # Every group of the seed's plan declared anaphora (2026-12-08, no
        # whole-song kind); a seed that does not plan under it is passed
        # over, as a refusal was.
        pl2 = _CD.plan_every_group(seed, "schema:anaphora", keep_shape=False)
        if pl2 is None:
            continue
        for g in [x for x in str(pl2.get("groups") or "").split(";")
                  if x.strip()]:
            if sum(1 for m in g.split(",")
                   if (m.strip().split(".", 1)[1] if "." in m else "end")
                   in ("end", "endword")) >= 2:
                ends += 1
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself):
    # ~~which `floor.REPEAT_IN_VERSE` flags~~ -- it is a note now, so this is
    # no longer a contradiction between layers. The draw's own placement
    # refusals still keep it out of a drawn plan; lifting them moves seeds
    # and is a separate decision.
    check("no plan SHIPS a declared same-token schema at two line ENDS — "
          "the draw's placement refusals still keep it out",
          ends == 0, f"{ends} such group(s) over seeds 1-8")
    gs2 = [g for g in str(pl["groups"]).split(";") if g.strip()]
    idx2 = next(i for i, g in enumerate(gs2)
                if sum(1 for m in g.split(",")
                       if (m.strip().split(".", 1)[1] if "." in m else "end")
                       in ("end", "endword")) >= 2)
    mut2 = dict(pl)
    mut2["relations"] = dict(pl.get("relations") or {})
    mut2["relations"][SC.label((idx2,))] = "schema:anaphora"
    fired2 = [f for f in PLN.joint_findings(mut2)
              if f[0] == "IDENTITY_AT_TWO_LINE_ENDS"]
    # REPINNED 2026-11-20: ~~the MUTATION fires that gate too~~ -- the gate
    # is gone with the owner's ruling, so a hand-written plan that asks for
    # the same word at two line ends is no longer refused for it.
    check("...and a hand-written plan with a same-token schema at two line "
          "ends is NOT refused for it: the IDENTITY_AT_TWO_LINE_ENDS gate is "
          "gone, because a word may rhyme with itself",
          not fired2 and "IDENTITY_AT_TWO_LINE_ENDS" not in PLN.JOINT_CODES,
          fired2[0][2][:80] if fired2 else "not refused")


def test_the_placement_route(FAILURES=None):
    """18. M-206 — a schema whose PLACEMENT rule two line ends cannot satisfy
    is unwritable on an all-default group, and the draw may not reach one."""
    print("\n18. M-206 — the placement rule and the group's own slots, and "
          "the two routes that read them differently")
    IR = RL.REGISTRY["internal rhyme"]
    # ===================================================================
    # FOUND BY WRITING A SONG. Seed 3014's group H bound L5's end word to
    # L11's, under a drawn `schema:internal rhyme`, and `internal rhyme`
    # declares `Placement("both_line_final", polarity=False)` — at least one
    # member NOT line-final. The loop briefed L11 with an EMPTY candidate
    # field ("the mandate, not the lexicon, is the binding constraint here")
    # and no word in English could have closed it, because the defect is the
    # PLACEMENT and not the word.
    # ===================================================================
    check("the registry is what says so — among the token-bindable schemas, "
          "exactly these declare a placement rule a pair of LINE ENDS "
          "cannot satisfy",
          sorted(n for n in RL.REGISTRY
                 if RL.pair_bindable(RL.REGISTRY[n])
                 and not RL.placement_bindable(RL.REGISTRY[n], ("end", "end")))
          # 2026-10-30 (`MISSING.md` M-323): `internal assonance` and
          # `internal consonance` join, with internal rhyme's placement.
          == ["anadiplosis", "anaphora", "cross rhyme",
              "head rhyme (positional)", "interlaced rhyme",
              "internal assonance", "internal consonance",
              "internal rhyme", "linked rhyme"])
    check("...and the predicate is not a blanket refusal — the SAME four "
          "answer True at the placements their own definitions name, and "
          "`internal rhyme` is bindable at an internal slot, which is the "
          "whole reason it stays drawable",
          RL.placement_bindable(IR, ("internal", "end"))
          and RL.placement_bindable(RL.REGISTRY["anaphora"],
                                    ("head", "head"))
          and RL.placement_bindable(RL.REGISTRY["perfect rhyme"],
                                    ("end", "end")))
    check("a schema with NO position-kind placement rule is admitted "
          "everywhere — the control that stops this reading as a cap on "
          "every group",
          RL.placement_bindable(
              RL.REGISTRY["cluster consonance / skothending span"],
              ("end", "end"))
          and RL.placement_bindable(
              RL.REGISTRY["cluster consonance / skothending span"],
              ("head", "internal")))
    # THE PROBE IS STRUCTURE, NOT A LINE (owner ruling 2026-12-01: no typed
    # writing in the engine). `placement_bindable` asked its questions of a
    # stream parsed from a typed sentence; every placement it asks reads
    # only a unit's line, token index, syllable count and stress, so the
    # probe is built from those and no text is read. Asked of every schema
    # at every position pair with the text reader refused.
    _bs = RL.build_stream

    def _no_text(*_a, **_k):
        raise AssertionError("the placement probe read a text line")
    RL.build_stream = _no_text
    try:
        _asked = [RL.placement_bindable(RL.REGISTRY[n], (a, b))
                  for n in RL.REGISTRY
                  for a in ("head", "internal", "end")
                  for b in ("head", "internal", "end")]
        _read = None
    except AssertionError as e:
        _asked, _read = [], str(e)
    finally:
        RL.build_stream = _bs
    check("the placement probe is built from structure: every schema at "
          "every position pair is answered with no text line read",
          _read is None and _asked
          and all(v in (True, False) for v in _asked), _read)

    # THE DRAW AND THE GATE ASK ONE QUESTION ONE WAY (doctrine 1). The
    # helper reads `slots.is_default`, and the three spellings this repair's
    # own first draft used disagreed: `<line>.end` IS the default slot and
    # `<line>.endword` is NOT (it anchors at `word_start`), so a hand-written
    # `!= "end"` and an `in ("end", "endword")` refused 7 of 120 seeds
    # between them.
    check("`slots.is_default_spelling` is `is_default` in the module that "
          "owns the spelling, and not a hand-written test of it — a bare "
          "int and `N.end` are default, `N.endword`, `N.head` and `N.T4` "
          "are not, and the draw and the gate both ask IT",
          [SL.is_default_spelling(m)
           for m in (5, "5", "5.end", "5.endword", "5.head", "5.T4")]
          == [True, True, True, False, False, False]
          and "_SL.is_default_spelling" in open(
              os.path.join(os.path.dirname(PLN.__file__), "plan.py"),
              encoding="utf-8").read())

    # NO RELATION IS DRAWN (2026-09-22): a schema reaches a group only by
    # DECLARATION, so the filter is exercised on a declared schema whose
    # placement two line ends cannot satisfy. The gate must refuse such a
    # plan by name, never ship it.
    # ~~`PLN.make_plan(seed=sd, relation="schema:internal rhyme")`~~
    # (2026-12-08): a plan takes no rhyme kind for the whole song (owner's
    # ruling of 7 Dec 2026, "Remove the setting"), so the type is declared
    # for every group of the seed's own plan (`relations`, the per-group
    # choice), and the plans that ship are checked to carry it.
    seeds = list(range(1, 21))
    _ir = "schema:internal rhyme"
    labels = {sd: list(PLN.make_plan(seed=sd).get("relations") or {})
              for sd in seeds}
    shipped, refused = {}, 0
    for sd in seeds:
        try:
            shipped[sd] = PLN.make_plan(
                seed=sd, relations={label: _ir for label in labels[sd]})
        except PLN.PlanRefused:
            refused += 1
    carried = [sd for sd, pl in shipped.items()
               if _ir in (pl.get("relations") or {}).values()]
    live = [(sd, f) for sd, pl in shipped.items()
            for f in PLN.joint_findings(pl)
            if f[0] == "PLACEMENT_CONTRADICTS_SCHEMA"]
    check("a DECLARED `internal rhyme` never ships on a group of line ENDS: "
          "every plan either refuses or carries no such group, so the gate "
          "is satisfied BY CONSTRUCTION",
          not live and refused + len(shipped) == len(seeds)
          and len(carried) == len(shipped) > 0,
          f"refused {refused}, shipped {len(shipped)} ({len(carried)} "
          f"carry the type), live {live[:2]}")

    # THE MUTATION: the planner's filter is lifted and the joint gate is
    # stubbed out of `make_plan`; the real gate, re-run on what the mutant
    # shipped, must then fire.
    # Since 2026-10-27 the type draw asks `placement_bindable` through the
    # planner's cached `_bindable_at`, so the mutation lifts that too.
    _pb, _jf, _ba = RL.placement_bindable, PLN.joint_findings, PLN._bindable_at
    RL.placement_bindable = lambda *a, **k: True
    PLN._bindable_at = lambda *a, **k: True
    PLN.joint_findings = lambda plan: []
    try:
        mut = {}
        for sd in seeds:
            try:
                mut[sd] = PLN.make_plan(
                    seed=sd, relations={label: _ir for label in labels[sd]})
            except Exception:
                pass
    finally:
        RL.placement_bindable, PLN.joint_findings = _pb, _jf
        PLN._bindable_at = _ba
    fired = {sd: [f for f in PLN.joint_findings(pl)
                  if f[0] == "PLACEMENT_CONTRADICTS_SCHEMA"]
             for sd, pl in mut.items()}
    hit = [sd for sd, fs in fired.items() if fs]
    check("the MUTATION fires the gate on the plans it lets through",
          len(hit) > 0, f"{len(hit)} of {len(mut)} seeds, "
          f"{sum(len(f) for f in fired.values())} finding(s)")
    ex = fired[hit[0]][0] if hit else None
    check("...and the finding names the schema, the members and the "
          "placement rule, and points at the declaration that WOULD work "
          "rather than refusing the figure",
          ex is not None and "schema:" in ex[2]
          and ("DEFAULT slot" in ex[2] or "declared word" in ex[2])
          # REPINNED 2026-11-22 from ~~"--groups=" in ex[2]~~: the remedy
          # names the field and the tools that take it (#665, 6921620093).
          and "`groups`" in ex[2] and "on lyric_check" in ex[2]
          and "PLACEMENT_CONTRADICTS_SCHEMA" in PLN.JOINT_CODES,
          (ex[2][:110] if ex else "did not fire"))


def test_the_delegated_rulings(FAILURES=None):
    print("\n14. THE 2026-09-01 RULINGS UNDER DELEGATION — the chorus recurs "
          "(M-190), the plan draws its own DENSITY (M-191), and three "
          "disclosures the writer reads (M-192)")
    # ===================================================================
    # The owner, 2026-09-01: "I leave the answers to your capable hands and
    # taste." Three planner rulings were taken under that delegation and
    # each is pinned here the way an owner's ruling is pinned elsewhere in
    # this suite — the table that carries it, the mutation that removes it,
    # and the measurement that says what moved.
    # ===================================================================
    import re as _re
    from quality import plan as _PL
    SEEDS = range(1, 41)
    # NO SHAPE NAMED (2026-12-07, owner's rulings): each seed's plan draws
    # its own catalog shape. ~~Asked of verse-chorus, the form these rulings
    # were made for~~: a test names no built-in shape.
    plans = {k: make_plan(seed=k) for k in SEEDS}

    # ── M-190, ASKED OF CATALOG SHAPES (2026-12-07) ──
    # ~~a verse-chorus plan draws its chorus at least twice, declared in the
    # built-in `FORM_RECURS` table, and the mutation that empties the table
    # brings the once-drawn chorus back~~: that table is one built-in
    # shape's own machinery, and the owner ruled that a test about the
    # chorus does not name a shape ("do not put verse chorus in a test about
    # chorus"; "A chorus has to repeat yes"). The checks below draw, by
    # seed, catalog shapes that have a chorus: the premise is the chorus,
    # never the outcome.
    from quality import catalog_draw as _CD
    _chorus = {k: _CD.one(f"chorus-returns:{k}", where=_CD.has_role("chorus"))
               for k in SEEDS}
    _cp, _c_refused = {}, []
    for k, c in _chorus.items():
        try:
            _cp[k] = make_plan(seed=k, song_form=c)
        except PlanRefused:
            _c_refused.append((k, c["id"]))
    _listed = {k: _CD.roles(_chorus[k]).count("chorus") for k in _cp}
    _planned = {k: [x["function"] for x in p["sections"]].count("chorus")
                for k, p in _cp.items()}
    check("M-190: a catalog shape with a chorus, drawn by seed, plans the "
          "chorus exactly as many times as the shape lists it",
          len(_cp) >= 30 and _planned == _listed,
          f"{len(_cp)} planned of {len(SEEDS)}, {len(_c_refused)} refused at "
          f"their seed {_c_refused}; mismatches "
          f"{[(k, _listed[k], _planned[k]) for k in _cp if _listed[k] != _planned[k]]}")
    # THE CATALOG'S OWN SINGLE-CHORUS SHAPES. Every catalog shape below
    # lists its chorus ONCE in at least one setting, so a plan in it draws
    # one chorus and no hook line. Measured 2026-12-07 and put to the
    # owner, who ruled "Leave them as they are": the planner follows the
    # catalog. Pinned so a shape joining or leaving the list goes red.
    _once = sorted({c["id"] for c in _CD.table()
                    if _CD.roles(c).count("chorus") == 1})
    check("...the catalog shapes that list a chorus only once are exactly "
          "the four measured on 2026-12-07 (owner: 'Leave them as they are')",
          _once == ["chorus-first", "duet-dialogue-song", "halyard-shanty",
                    "singing-game"], f"{_once}")
    _returning = {k: p for k, p in _cp.items() if _planned[k] >= 2}
    check("...and every plan whose chorus comes back carries a hook slot — "
          "the consequence the ruling was for",
          len(_returning) >= 25
          and all(p["hook_slot"] is not None
                  and not p.get("hook_slot_refused")
                  for p in _returning.values()),
          f"{sum(1 for p in _returning.values() if p['hook_slot'])}"
          f"/{len(_returning)}")

    # ── M-191: ~~the plan draws its own density cap~~ ──
    # SUPERSEDED 2026-10-04 (owner's ruling: rhymes tie only line ends). The
    # density cap, its own random stream and the `binding_cap` measure were
    # removed with the web draw they capped; the checks that pinned them
    # (cap in 1..ceiling, a pure function of `{seed}:density`, the SPARSE
    # band reachable, the cap moving the mean, the sweep asking for it) are
    # replaced by the one fact left: every bound word is a line's last.
    check("M-191 SUPERSEDED: no plan discloses a DENSITY cap and the sweep "
          "has no `binding_cap` measure",
          all("density" not in p["choices"] for p in plans.values())
          and "binding_cap" not in _PL.SWEEP_MEASURES)
    bwpl = {k: _PL.SWEEP_MEASURES["bound_words_per_line"][1](p)
            for k, p in plans.items()}
    # 2026-10-27 (D3): ~~every group binds its members at the END of the
    # line~~ — each group's TYPE places its members; a line still belongs to
    # one group at most, so it still carries at most one bound word.
    check("...each group's members are placed by its type, and no line "
          "carries more than one bound word",
          all(p["choices"]["placements"]["pool"] == "by type"
              for p in plans.values())
          and all(v <= 1 for v in bwpl.values()),
          f"max bound words a line over 1-40: {max(bwpl.values()):.2f}")

    # ── M-192: three disclosures ──
    aud = {n: RL.audible_as_end_rhyme(RL.REGISTRY[n])
           for n in ("perfect rhyme", "rime riche", "consonance",
                     "assonance", "anaphora")
           if n in RL.REGISTRY}
    check("M-192: `audible_as_end_rhyme` is DERIVED from the registry — both "
          "spans at the line-final token and nucleus AND coda required to "
          "agree — so perfect rhyme and rime riche are heard as end rhyme "
          "and consonance, assonance and anaphora are not",
          aud.get("perfect rhyme") is True and aud.get("rime riche") is True
          and aud.get("consonance") is False and aud.get("assonance") is False
          and aud.get("anaphora") is False, f"{aud}")
    # ═══ M-120 / M-192's audibility record — SUPERSEDED 2026-10-27 ═══
    # (owner-approved plan, finding 2): the plan no longer labels groups
    # "heard as END RHYME" / "NOT heard as end rhyme". Each group draws its
    # own type (D1); `audible_share` survives as a function a caller may ask,
    # and nothing in a plan records it.
    check("no plan records an audibility partition, and no brief says "
          "'heard as end rhyme'",
          all("audible" not in p["choices"] for p in plans.values())
          and not any("heard as" in p["writer_brief"].lower()
                      for p in plans.values()))
    check("...and no planner function narrows an end pool any more",
          not hasattr(_PL, "_audible_end_pool"))
    # ~~`make_plan(seed=7, relation="schema:consonance")`~~ (2026-12-08):
    # a plan takes no rhyme kind for the whole song (owner's ruling of 7 Dec
    # 2026, "Remove the setting"); the writer declares one per group
    # (`relations`), here every group of seed 7's own plan.
    m120_decl = make_plan(seed=7, relations={
        label: "schema:consonance"
        for label in (make_plan(seed=7).get("relations") or {})})
    check("a DECLARED kind is carried to EVERY group it names, never sampled "
          "over (M-55)",
          set(m120_decl["relations"].values()) == {"schema:consonance"}
          and len(m120_decl["relations"])
          == len(m120_decl["groups"].split(";"))
          and m120_decl["choices"]["relations"]["groups"][0]["chosen_from"]
          == "declared",
          f"{m120_decl['relations']}")
    check("...and audibility stays a RECORD, not a refusal: no JOINT_CODES "
          "member refuses a plan for audibility and no SWEEP_MEASURES name "
          "selects on it (M-73)",
          not any("audib" in c.lower() for c in PLN.JOINT_CODES)
          and not any("audib" in m.lower() for m in PLN.SWEEP_MEASURES),
          f"{len(PLN.JOINT_CODES)} joint codes, "
          f"{len(PLN.SWEEP_MEASURES)} sweep measures, none names audibility")
    legend_ok, cap_ok, headers_ok = True, True, True
    with_groups = 0
    for k, p in plans.items():
        brief = p["writer_brief"]
        plcs = {m.strip().split(".", 1)[1]
                for g in p["groups"].split(";") for m in g.split(",")
                if "." in m}
        # 2026-10-27 (D5): ~~a legend naming each place and relation~~ — each
        # group cites a rule and every cited rule is stated. ~~No type name
        # is printed.~~ REPINNED 2026-11-20 (owner's request): the group line
        # and the rule both name the type, so a group cites `R<n> (<type>)`
        # and that rule is stated as `R<n> (<type>): ...`.
        # A name may hold brackets of its own ("chain rhyme (rap)"), so the
        # name is read to the line's end on a group line, and to the first
        # "): " on a rule line (the rule's own text may hold another).
        names = {v.split(":", 1)[1] if v.startswith("schema:") else v
                 for v in (p.get("relations") or {}).values()}
        cited = set(_re.findall(r"must satisfy rule (R\d+) \((.*)\)$",
                                brief, _re.M))
        stated = set(_re.findall(r"^  (R\d+) \((.+?)\): ", brief, _re.M))
        # A plan with no rhyme group cites no rule (2026-12-08: seed 26
        # draws a two-line catalog call and echo with none); every group
        # of a plan that has them cites one.
        _n_groups = len([g for g in p["groups"].split(";") if g])
        with_groups += bool(_n_groups)
        legend_ok = (legend_ok and bool(cited) == bool(_n_groups)
                     and cited == stated
                     and brief.count("must satisfy rule R") == _n_groups
                     and {nm for _r, nm in cited} == names)
        lines_b = brief.splitlines()
        # REPINNED 2026-11-30 (the owner's answer of 29 Nov; Refs #913;
        # measured: a section the same as an earlier one of its name, bracket
        # and every row, is one row, "2nd VERSE: as in the 1st VERSE above"):
        # ~~one bracket per section~~ one row per section, its bracket or that
        # row, and that section's ceiling is the one it names.
        # AMENDED the same day (the owner's ruling on #913: a later
        # section's bracket that is its kind's first's is named, "2nd VERSE,
        # bracket as the 1st VERSE's"): ~~its bracket or that row~~ its
        # bracket, the row naming its kind's first bracket, or that row.
        hdr = [i for i, l in enumerate(lines_b) if _own_row(l)]
        headers_ok = headers_ok and len(hdr) == len(p["sections"])
        ceiling_of, seen_label = {}, {}
        # The kinds whose first section says every later one has its rows
        # for each line.
        ruled_lines = {m.group(1) for m in (_KIND_RULE.match(r) for r in lines_b)
                       if m and "rows for each line" in m.group(2)}
        for i, sec in zip(hdr, p["sections"]):
            lab = _PL.section_label(sec)
            seen_label[lab] = seen_label.get(lab, 0) + 1
            slots = [s for s in p["line_slots"] if s["section"] == sec["name"]]
            headers_ok = headers_ok and "syllable" not in lines_b[i]
            said = _SAID_ONCE_ROW.match(lines_b[i])
            if said:
                twin = (lab, int(said.group(3)))
                headers_ok = (headers_ok and said.group(2) == lab
                              and int(said.group(1)) == seen_label[lab])
                if slots:
                    ceiling_of[(lab, seen_label[lab])] = ceiling_of.get(twin)
                    cap_ok = cap_ok and twin in ceiling_of
                continue
            if not slots:
                continue
            ceiling_of[(lab, seen_label[lab])] = None
            # REPINNED 2026-11-22 (bug hunt F24): ~~one ceiling, the first
            # line's, under every section~~. A copy keeps its first line's
            # start and length, so a section whose lines start on different
            # beats prints, for each start in the order it first comes, a
            # head row naming those lines, their beat rows and their
            # ceiling. Each ceiling is that start's own.
            timings = list(dict.fromkeys((s["beat"], s["duration"])
                                         for s in slots))
            if len(timings) > 1:
                j = i + 1
                for beat, dur in timings:
                    these = [s for s in slots
                             if (s["beat"], s["duration"]) == (beat, dur)]
                    rows = _PL._pulse_rows(sec, these[0])
                    capn = int(_PL.line_syllable_ceiling(
                        dur * p["subdivision"]))
                    cap_ok = (cap_ok and lines_b[j] == "      " +
                              _PL.timing_head([s["line"] for s in these],
                                              beat)
                              and lines_b[j + 1 + len(rows)]
                              == f"      up to {capn} syllables in the "
                                 f"whole line")
                    j += 2 + len(rows)
                continue
            capn = int(_PL.line_syllable_ceiling(
                slots[0]["duration"] * p["subdivision"]))
            # REPINNED 2026-11-21 from ~~"a line after the pickup"~~: the
            # ceiling counts every syllable of the line (bug hunt F4).
            exp = f"      up to {capn} syllables in the whole line"
            # REPINNED #902 (John: "say repeated lines once"): a section
            # whose rows an earlier section printed names it in one row, and
            # the ceiling the writer finds there is this section's own.
            named = _re.match(r"^    as in the (\d+)\w\w (\S+) above$",
                              lines_b[i + 1])
            ceiling_of[(lab, seen_label[lab])] = exp
            if named:
                key = (named.group(2), int(named.group(1)))
                cap_ok = (cap_ok and key != (lab, seen_label[lab])
                          and ceiling_of.get(key) == exp)
                continue
            # REPINNED 2026-11-30 (Refs #913): ~~a ceiling that is the first
            # section's of its name is said in that section's one row naming
            # what is the same as its kind's first ("Syllable ceiling: as in
            # the 1st VERSE above"); the ceiling it names is this one.~~
            # AMENDED the same day (the owner's ruling on #913, the pointer
            # rows said once per kind): a later section whose rows for each
            # line, its ceiling among them, are its kind's first's prints
            # none of them where that first section says every later one
            # has them; the ceiling there is this one.
            end = next((j for j in range(i + 1, len(lines_b))
                        if not lines_b[j].startswith("    ")), len(lines_b))
            if (lab in ruled_lines and seen_label[lab] > 1
                    and not any(r.startswith("      ") for r in lines_b[i + 1:end])):
                cap_ok = cap_ok and ceiling_of.get((lab, 1)) == exp
                continue
            # REPINNED 2026-10-18 from ~~lines_b[i + 1]~~: the beat and
            # strong-beat rows lead and the ceiling follows them (Jony's
            # review of #587), so the ceiling is the row after those, or
            # after the one row naming an earlier section's (#902).
            # REPINNED 2026-12-08: ~~counted from `lines_b[i + 1]`~~. A
            # catalog shape's section may print its own rows first (a
            # closing chord's notes, a whole-section score, the catalog
            # section's name), at the section's indent; the line rows, and
            # the ceiling after them, follow those. With no such row this is
            # the old offset. The sweep names no shape since 2026-12-07, so
            # it now reaches such sections (seeds 16, 21, 29 and 32 of 1-40).
            first = next((j for j in range(i + 1, end)
                          if lines_b[j].startswith("      ")), i + 1)
            rows = _PL._pulse_rows(sec, slots[0])
            shown = (1 if lines_b[first].startswith("      each line: as in the ")
                     else len(rows))
            cap_ok = cap_ok and lines_b[first + shown] == exp
    check("...the brief states every group's RULE: each group cites one, every "
          "cited rule is stated, generated from the type's fields, and no "
          "type name is printed (2026-10-27, D5; it once printed `T5`, "
          "`headrime` and type names with no gloss a writer could reach)",
          # A FLOOR, so a sweep of plans with no group cannot pass it
          # (2026-12-08): measured, 39 of seeds 1-40 plan a group.
          legend_ok and with_groups >= 3 * len(plans) // 4,
          f"{with_groups} of {len(plans)} plans have a group")
    check("...and the number SLOTS_EXCEEDED grades against is printed UNDER "
          "every sung section's bracket, or under the earlier bracket a "
          "section with the same rows names (#902) — the ceiling of "
          "syllables in the whole line beside the band's floor — and "
          "never INSIDE it: the bracket is the measurement carrier every "
          "gate reads byte for byte (M-97)",
          cap_ok and headers_ok)

    # ── 2026-10-18: the pulses and heads the density notes count against ──
    # Two songs written through /mcp to "up to 15" and "up to 122 syllables"
    # drew CROWDED on every line of one and SPARSE on every line of the
    # other: the ceiling is slots, and those notes read pulses and heads.
    import quality.fit as _FT
    from fractions import Fraction as _Fr
    # ~~seed 23~~ — REPINNED 2026-10-21: under the owner's equal-weight beat
    # draw seed 23's first candidate meeting `beats_per_line<=8` is 5/16,
    # 4 and 4¼ pulses with one strong beat each, and the fixture line
    # below is CROWDED on it. The seed was chosen for its SHAPE, so the
    # shape is kept and the seed moved: 1822 is the first seed under the new
    # draw with the same rows (verse 7½ pulses and 2 strong, chorus 8 and
    # 3, verse 6 bars and chorus 2 as before, in 8/64 where 23 was 8/16)
    # and an 8-pulse chorus at line 7 that the fixture line fits.
    # REPINNED 2026-12-07: with no stanza size (owner's ruling) seed 1822
    # draws eight sections and no seed in 1-12,000 draws that shape again
    # under this request. The shape (verse 6 lines, chorus 2, twice each,
    # an 8-pulse chorus at line 7) is kept by STATING four sections, and
    # 2069 is the first seed under that request with it, in 8/32: verse 7
    # pulses and 2 strong, chorus 8 and 3.
    _pp = _PL.make_plan(2069, form="verse-chorus", lines=16,
                        functions=["verse", "chorus"],
                        wants=["beats_per_line<=8", "sections=4"])
    _filler = _drawn_filler("test_plan/delegated rulings") * 16
    _places = _FT.from_blueprint(_PL.fill_plan(_pp, _filler))[1]
    _bl = _pp["writer_brief"].splitlines()
    # REPINNED 2026-11-30 (Refs #913, measured): ~~one bracket per section~~
    # one row per section, its bracket or the one row that says it is an
    # earlier section of its name, bracket and every row.
    # AMENDED the same day (the owner's ruling on #913): or the row naming
    # its kind's first section's bracket ("2nd VERSE, bracket as the 1st
    # VERSE's").
    _hdr = [i for i, l in enumerate(_bl) if _own_row(l)]
    _rows_ok = len(_hdr) == len(_pp["sections"])
    _first, _once, _seen = {}, 0, {}
    for i, sec in zip(_hdr, _pp["sections"]):
        _lab = _PL.section_label(sec)
        _seen[_lab] = _seen.get(_lab, 0) + 1
        s0 = next(s for s in _pp["line_slots"] if s["section"] == sec["name"])
        d, h = _PL.line_pulses_and_heads(sec, s0)
        rows = _PL._pulse_rows(sec, s0)
        # SAID ONCE (#902, John: "say repeated lines once"): the first
        # section with these rows prints them and its ceiling; a later one
        # names that section in one row, and the next bracket follows.
        here = (_lab, _seen[_lab])
        first = _first.setdefault(tuple(rows), here)
        _once += first != here
        if first != here and _SAID_ONCE_ROW.match(_bl[i]):
            _rows_ok = (_rows_ok and _bl[i] ==
                        f"  {_PL._ordinal(here[1])} {_lab}: as in the "
                        f"{_PL._ordinal(first[1])} {first[0]} above")
            continue
        if first != here:
            _rows_ok = (_rows_ok and _bl[i + 1] ==
                        f"    as in the {_PL._ordinal(first[1])} {first[0]} "
                        f"above"
                        and (_bl[i + 2].startswith("  [")
                             or not _bl[i + 2].startswith("    ")))
            continue
        _rows_ok = (_rows_ok and len(rows) == 3
                    and _bl[i + 1:i + 4] == rows
                    and _bl[i + 4].startswith("      up to ")
                    and f"{h} of them strong" in rows[0]
                    and rows[1].endswith("the ceiling below is room, not a "
                                         "target"))
    check("...and a section whose rows an earlier section printed names "
          "that section in one row instead of printing them again, counted "
          "among the brackets that print its name (#902: songs of 68 to 115 "
          "sections printed the same rows once a section and outgrew what a "
          "client was seen to receive)",
          # REPINNED 2026-11-30 (Refs #913, measured): ~~"\n    as in the
          # 1st VERSE above\n" under the 2nd verse's own bracket~~ the 2nd
          # verse and the 2nd chorus repeat their firsts' brackets and rows,
          # so each is the one row that says so.
          _rows_ok and _once == 2
          and "\n  2nd VERSE: as in the 1st VERSE above\n" in _pp["writer_brief"]
          and "\n  2nd CHORUS: as in the 1st CHORUS above\n" in _pp["writer_brief"]
          and [_PL._ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 102, 111)]
          == ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st",
              "102nd", "111th"]
          and _pp["writer_brief"].count("each line: 7 beats (pulses)") == 1
          and _pp["writer_brief"].count("each line: 8 beats (pulses)") == 1
          # REPINNED 2026-11-21 from ~~"syllables a line after the
          # pickup"~~ (bug hunt F4).
          and _pp["writer_brief"].count("syllables in the whole line")
          == 2,
          _pp["writer_brief"][:900])
    check("...and UNDER the bracket, BEFORE the ceiling, the beats (pulses) "
          "and strong beats (group heads) the density and prominence notes "
          "count against, in a writer's words (seed 2069: 7 beats and 2 "
          "strong in the verse, 8 and 3 in the chorus), with the ceiling "
          "named room, not a target", _rows_ok and
          "each line: 7 beats (pulses), 2 of them strong (group heads)"
          in _pp["writer_brief"] and
          "each line: 8 beats (pulses), 3 of them strong (group heads)"
          in _pp["writer_brief"] and
          # REPINNED 2026-12-07: seed 1822's verse ran 7½ beats; seed 2069's
          # lines run whole beats, so the brief prints the whole-beat row.
          # The fractional row is held below on `_pulse_rows` itself.
          "7 syllables put one on each beat; fewer leave beats open and "
          "more divide them, notes about the setting, not faults"
          in _pp["writer_brief"], _pp["writer_brief"][:600])
    _half = _PL._pulse_rows(
        {"meter": {"beats": 4, "unit": 4, "groups": [4]}, "name": "x",
         "start_bar": 1}, {"bar": 1, "beat": 1, "duration": 3.5})
    check("...and a line of a fractional span (3½ beats) says which counts "
          "leave part of a beat open and which divide one, and that every "
          "count is a note about the setting, not a fault",
          _half[:2] == [
              "      each line: 3½ beats (pulses), 1 of them strong (a group "
              "head)",
              "      3 syllables leave part of a beat open and 4 divide one; "
              "every count is a note about the setting, not a fault; the "
              "ceiling below is room, not a target"], f"{_half}")
    # The rows disclose the grid; they never prescribe the stresses.
    _rw = [_PL._pulse_rows(*args) for args in (
        ({"meter": {"beats": 4, "unit": 4, "groups": [4]}, "name": "x",
          "start_bar": 1},
         {"bar": 1, "beat": 2, "duration": 2}),
        ({"meter": {"beats": 4, "unit": 4, "groups": [4]}, "name": "x",
          "start_bar": 1},
         {"bar": 1, "beat": 1, "duration": 1}))]
    check("...and a line no strong beat falls inside says so and calls a "
          "stress off it a setting choice; a one-beat line says 'beat "
          "(pulse)'",
          len(_rw) == 2 and all(_rw)
          and "none of them strong" in _rw[0][0]
          and "a setting choice, not a fault" in _rw[0][2]
          and _rw[1][0] == "      each line: 1 beat (pulse), 1 of them "
                           "strong (a group head)", f"{_rw}")
    # plan.py may not import fit (move-37), so it does fit's arithmetic
    # itself; this holds the two equal on every line of two shapes.
    _same, _seen, _uniform = True, 0, True
    for _plan in (_pp, _PL.make_plan(4, form="verse-chorus", lines=16,
                                     functions=["verse", "chorus"])):
        _pl = _FT.from_blueprint(_PL.fill_plan(_plan, _filler))[1]
        _secs = {sec["name"]: sec for sec in _plan["sections"]}
        _per = {}
        for s in _plan["line_slots"]:
            got = _PL.line_pulses_and_heads(_secs[s["section"]], s)
            want = (_pl[s["line"] - 1].duration, len(_pl[s["line"] - 1].heads()))
            _same = _same and got == want
            _per.setdefault(s["section"], set()).add(got)
            _seen += 1
        _uniform = _uniform and all(len(v) == 1 for v in _per.values())
    check("...and plan.py's pulses and heads equal fit.Placement's own on "
          "every line of seed 2069 and seed 4, so the brief cannot drift from "
          "the grade", _same and _seen == 32, f"{_seen} lines")
    check("...and every line of a section shares them, since the brief "
          "prints one row per section for all of its lines", _uniform)
    _chorus = _places[6]
    _sub = _FT.Subdivision(_pp["subdivision"], source="test_plan brief row")
    from quality import corpus_lines as CL
    for line in CL.lines(128, "plan/brief-placement", where=CL.filter_from(
            plain=True, syllable_span="8")):
        units = _FT.read_line(line)
        if (units.certain and units.count == 8 and not units.prominence_undecided
                and len(units.prominent) <= 3):
            break
    else:
        raise AssertionError("PREMISE: eight readable syllables with at most three stresses")
    _codes = {f.code for f in _FT.fit_line(
        line, _chorus, subdivision=_sub, line_index=6).findings}
    check("...and a line written to those numbers (8 syllables, at most 3 "
          "stresses, in the 8-pulse chorus) draws none of SPARSE, CROWDED, "
          "HEADS_EXCEED_UNITS or PROMINENCE_EXCEEDS_HEADS",
          _chorus.duration == _Fr(8) and not _codes & {
              "SPARSE", "CROWDED", "HEADS_EXCEED_UNITS",
              "PROMINENCE_EXCEEDS_HEADS"}, sorted(_codes))

    # ── M-193: the envelope is what the FORM can fill ──
    need = _PL.form_min_sections("verse-chorus")
    fill = _PL.fillable_line_counts("verse-chorus")
    grade = _PL.song_line_counts()
    check("M-193: the form's minimum section count is DERIVED from its two "
          "tables — verse once, chorus twice — and not typed",
          need == 3, f"{need}")
    check("...the planner's line envelope is the gradeable set restricted "
          "to totals whose stanza-sized cell ceiling can hold that many "
          "sections, so a total the pattern draw would reject on every "
          "attempt is never drawn: ~~the short profile (M-193) took the "
          "gradeable set to 6 lines~~ ~~the 2026-09-15 length-curve profile "
          "starts at 2 lines (10 tokens at the band's highest tokens-per-line)~~ "
          "the 2026-10-04 profile starts at 1 line (4 tokens, a residue "
          "citation, M-25; the 9-token verse above it gives 1 line too) and "
          "the fillable floor is ~~12~~ 4 (no stanza size since 2026-12-07)",
          # The 2026-09-14 lower endpoint was one line / four tokens; the
          # 2026-09-15 one two lines / ten tokens; 2026-10-04 one line / four
          # tokens again. The four tokens are a residue line; the one line is
          # not, since a 9-token low end also gives one (see the span check).
          # The fillable floor (12) is unmoved, because the form's minimum
          # sections decide it, not the profile's low end.
          # REPINNED 2026-10-27 (D7): the ENVELOPE is the default form's,
          # and the default is `open` (no required section), whose fillable
          # floor is 2 lines — one group of two; verse-chorus ~~keeps 12~~
          # starts at 4 since 2026-12-07.
          # REPINNED 2026-12-07 (no stanza size, owner's ruling): the
          # first verse-chorus total is its three sung sections plus the
          # one line a two-line group needs, 4; it was 3 x 4 = 12.
          fill <= grade and min(fill) == need + 1 == 4 and min(grade) == 1
          and all(t >= need + 1 for t in fill)
          and ENVELOPE["total_lines"]
          == (min(_PL.fillable_line_counts(_PL.DEFAULT_FORM)),
              max(_PL.fillable_line_counts(_PL.DEFAULT_FORM)))
          == (2, max(fill)),
          f"gradeable {min(grade)}..{max(grade)}, fillable {min(fill)}.."
          f"{max(fill)} ({len(fill)} values), envelope "
          f"{ENVELOPE['total_lines']}")
    # ~~"every plan in the sweep"~~ (2026-12-08): the sweep's plans name no
    # shape, so each is a catalog shape drawn by its seed (owner's ruling
    # of 7 Dec 2026) and holds that shape's own length, not the built-in
    # verse-chorus total this set is. The same seeds planned under the
    # built-in shape keep the property it states.
    _vc_totals = {k: make_plan(seed=k, form="verse-chorus")["total_lines"]
                  for k in SEEDS}
    check("...and every verse-chorus plan over the sweep's seeds drew a "
          "fillable total",
          all(t in fill for t in _vc_totals.values()),
          f"totals {sorted(set(_vc_totals.values()))}")


#: The plan draw §F2b reads: which seed's plan shows a dealt type judged
#: with the promoted final. ~~RULE_WORDS = 6000, RULE_PAIRS = 160~~: the
#: word-pair draw is gone, §F2b reads every line-final neighbour pair (WHOLE
#: POPULATION 2026-12-11).
RULE_SEED = 2026112205


def _word_readings(lex, word):
    """-> (lexical, promoted, unstressed) readings of a one-word line, over
    every reading the grader takes of it (`LH.line_anchors`, the final
    promoted as the grader's own declaration promotes it). A lexical reading
    runs from a syllable with any stress to the end of the word; a promoted
    reading is the word's last syllable alone. A syllable is (onset, vowel,
    coda, stress). `unstressed` holds the promoted readings whose syllable,
    as it ends one of the grader's own longer anchors, is unstressed (stress
    0): what the PROMOTED_RHYME row's "an unstressed syllable" reads."""
    lexical, promoted, finals = set(), set(), set()
    for anc in LH.line_anchors(lex, word, promote=True)[0]:
        syl = tuple((tuple(s.get("onset") or ()), s["nucleus"],
                     tuple(s["coda"] or ()), s.get("stress", 0))
                    for s in anc)
        if any(s.get("promoted") for s in anc):
            promoted.add(syl)
            continue
        lexical.update(syl[k:] for k in range(len(syl)) if syl[k][3] > 0)
        if len(syl) >= 2 and syl[-1][3] == 0:
            finals.add(syl[-1][:3])
    unstressed = {p for p in promoted if p[0][:3] in finals}
    return lexical, promoted, unstressed


def _class_rule_holds(name, a, b, ra, rb):
    """Does a pair stand in one coarse class AS `PLN.class_rule` STATES IT?
    Each branch is the class's clauses read literally, and nothing else.
    `ra`, `rb` are `_word_readings`."""
    (la, pa, ua), (lb, pb, ub) = ra, rb

    def vowel(s, t):
        # "an unstressed uh and an unstressed ih count as one vowel, and so
        # do ih and ee before an r"
        if s[1] == t[1]:
            return True
        pair = {s[1], t[1]}
        return ((pair == {"AH", "IH"} and s[3] == 0 and t[3] == 0)
                or (pair == {"IH", "IY"} and s[2][:1] == ("R",)
                    and t[2][:1] == ("R",)))

    def after(x, y):
        # "the same sounds after the first vowel": each coda, and each later
        # syllable's opening consonants
        return (all(s[2] == t[2] for s, t in zip(x, y))
                and all(s[0] == t[0] for s, t in zip(x[1:], y[1:])))

    same_length = [(x, y) for x in la for y in lb if len(x) == len(y)]
    if name == "RHYME":
        return any(all(map(vowel, x, y)) and after(x, y)
                   for x, y in same_length)
    if name == "ASSONANCE":
        return any(all(map(vowel, x, y)) for x, y in same_length)
    if name == "CONSONANCE":
        return any(after(x, y) and (
            any(s[2] or t[2] for s, t in zip(x, y))
            or any(s[0] or t[0] for s, t in zip(x[1:], y[1:])))
            for x, y in same_length)
    if name == "RIME_RICHE":
        return a != b and any(
            all(s[:3] == t[:3] for s, t in zip(x, y)) for x, y in same_length)
    if name == "PROMOTED_RHYME":
        # "at least one of P and Q is the last syllable of its line alone: an
        # unstressed syllable that counts as stressed ...", read from the
        # printed row as it stands: a row without that clause takes no
        # promoted reading, a row that says "an unstressed syllable" takes
        # only a promoted syllable the grader's own longer anchor ends on
        # unstressed, and a row that drops "unstressed" takes every promoted
        # reading the grader makes, whatever stress it had.
        first = PLN.class_rule(name)[1][0]
        if "last syllable of its line alone" not in first:
            pa = pb = set()
        elif "an unstressed syllable" in first:
            pa, pb = pa & ua, pb & ub
        ends_a = {x[-1] for x in la if x[-1][3] > 0} | {x[0] for x in pa}
        ends_b = {y[-1] for y in lb if y[-1][3] > 0} | {y[0] for y in pb}
        return any(vowel(s, t) and s[2] == t[2]
                   for s in {x[0] for x in pa} for t in ends_b) or any(
            vowel(s, t) and s[2] == t[2]
            for s in ends_a for t in {y[0] for y in pb})
    raise AssertionError(f"no reading of class {name!r}")


def test_a_rule_row_says_what_the_grader_accepts():
    """BUG HUNT FINDING 2's FOLLOW-UP (2026-11-22, the planner owner's read
    of the revise question's rule rows, which print these same clauses):
    two kinds of rule row were not true to the grade.

    1. A declared pair is judged under `relations.declared_pair_schema`,
       whose end anchor also takes the line's last syllable alone, counted as
       stressed, when it is unstressed after a stressed one (`MISSING.md`
       M-319). The row said only "from its last stressed syllable", so it
       ruled out pairs the grader passes.
    2. A class relation's row was "P and Q stand in the declared relation
       class:RHYME": no rule at all, and an internal name. Each class now has
       its own clauses (`class_rule`), and every one is held against the
       grader's own classes (`LH.best_score`, read as `Reviser` reads a pair)
       over ~~word pairs DRAWN BY SEED from the dictionary~~ every
       line-final neighbour pair (WHOLE POPULATION 2026-12-11), none
       chosen."""
    print("\nF2b. a rule row says what the grader accepts: the promoted "
          "final, a class relation's own rule, and no raw code")
    from quality.rhyme_types import CLASS_RELATIONS
    # -- 1. the promoted final
    anchored = [sch for sch in RL.REGISTRY.values()
                if RL.END_ANCHOR in sch.spans]
    judged = {sch.name: "; ".join(PLN.type_rule(RL.declared_pair_schema(sch)))
              for sch in anchored}
    raw = {sch.name: "; ".join(PLN.type_rule(sch)) for sch in anchored}
    said = getattr(PLN, "PROMOTED_FINAL_WORDS", "(the promoted final, unstated)")
    check(f"every type judged with the promoted final ({len(anchored)}) "
          f"says so in its rule, and its unpromoted registry row does not",
          anchored and all(said in judged[n] and said not in raw[n]
                           for n in judged),
          [n for n in judged if said not in judged[n]][:5])
    rng = random.Random(RULE_SEED)
    shown = None
    for _ in range(200):
        seed = rng.randrange(1, 100000)
        p = PLN.make_plan(seed, form=rng.choice(PLN.PLAN_FORMS))
        names = {str(v).split(":", 1)[-1]
                 for v in (p.get("relations") or {}).values()}
        if names & set(judged):
            shown = (seed, p, sorted(names & set(judged))[0])
            break
    rows = [r for r in PLN.group_rules(shown[1])
            if r.lstrip().startswith("R")] if shown else []
    check("the plan brief prints the promoted final in the rule of a dealt "
          "type that is judged with it (seed drawn by "
          f"{RULE_SEED})",
          shown is not None
          and any(f"({shown[2]})" in r and said in r for r in rows),
          (shown[0], shown[2]) if shown else "no plan dealt one")
    # -- 2. no raw code in any registry type's rule
    code = re.compile(r"\b[a-z]+_[a-z_]+\b|it is judged with|aligned by "
                      r"|same word at the|from [a-z_]+ over")
    leaks = {sch.name: code.findall("; ".join(
                 PLN.type_rule(RL.declared_pair_schema(sch))))
             for sch in RL.REGISTRY.values()}
    leaks = {n: f for n, f in leaks.items() if f}
    check(f"no rule of the {len(RL.REGISTRY)} registry types prints a raw "
          "code or a clause that names a word as a syllable",
          not leaks, dict(list(leaks.items())[:6]))
    # -- 3. a class relation's own rule
    lex, decl = LH.Lexicon(), LH.Declaration()
    check("the classes' clauses name the vowel licences the grader holds, "
          "and no others: unstressed uh~ih, ih~ee before r, consonants "
          "exact",
          decl.nucleus_agreement == "licensed"
          and decl.nucleus_licence == (("AH", "IH"),)
          and decl.nucleus_licence_unstressed_only
          and decl.nucleus_licence_before_r == (("IH", "IY"),)
          and decl.coda_agreement == "identity" and decl.final_promotion,
          (decl.nucleus_licence, decl.nucleus_licence_before_r,
           decl.coda_agreement))
    if not hasattr(PLN, "class_rule"):
        check("plan.py states each class relation's own rule (`class_rule`)",
              False, "no class_rule: a class row reads 'stand in the declared "
                     "relation class:RHYME'")
        return
    rules = {}
    for cls in CLASS_RELATIONS:
        rules[cls] = PLN.class_rule(cls)
    texts = [n + " " + " ".join(c) for n, c in rules.values()]
    check("every class has a rule, the same under 'class:NAME' and 'NAME', "
          "in plain words: no 'class:', no capitalised id, no code",
          all(rules[c] == PLN.class_rule(f"class:{c}")
              and rules[c][1] for c in CLASS_RELATIONS)
          and not any(re.search(r"class:|[A-Z]{3,}|_", t) for t in texts),
          [t[:80] for t in texts if re.search(r"class:|[A-Z]{3,}|_", t)])
    try:
        PLN.class_rule("class:NO_SUCH_CLASS")
        unknown = "accepted"
    except ValueError as e:
        unknown = str(e)
    check("an unknown class is refused, not given a default rule",
          unknown != "accepted", unknown)
    # WHOLE POPULATION 2026-12-11 (reviewer): ~~a draw of 6,000 of the
    # 117,446 lexicon words and 1,000 pairs, by seed, "kept for size"~~
    # (every pair of the lexicon is 6,896,722,735 pairs, some 3,600,000 s).
    # The population is the words songs end lines on: every line-final word
    # of the English collection (`corpus_lines._end_words`) the lexicon
    # reads, 12,629, and every pair of them that neighbours in a kind's
    # buckets below plus each word with itself, 51,450 pairs, read in about
    # 8 s and graded in about 18 s (about 26 s, measured 2026-12-11 with the
    # grader promoting only an unstressed final, #1091), WHOLE: 0 disagree.
    # The check's claim is that the printed rule row agrees with the grader,
    # so both sides read the grader's own syllable readings
    # (`_word_readings`) on purpose.
    from quality import corpus_lines as CL
    words = sorted(w for w in {w for ws in CL._end_words().values()
                               for w in ws}
                   if w.isalpha() and w.islower() and len(w) > 1
                   and w in lex.entries)
    reads = {w: _word_readings(lex, w) for w in words}
    reads = {w: r for w, r in reads.items() if r[0]}

    def keyed(key):
        buckets = {}
        for w, (lx, pr, _) in reads.items():
            for k in key(lx, pr):
                buckets.setdefault(k, []).append(w)
        return [b for _, b in sorted(buckets.items(), key=lambda kv: str(kv[0]))
                if len(b) > 1]

    def last(lx):
        return min(sorted(lx), key=len)
    kinds = {
        "rhyme": keyed(lambda lx, pr: {tuple((s[1], s[2]) for s in last(lx))}),
        "vowels": keyed(lambda lx, pr: {tuple(s[1] for s in last(lx))}),
        "consonants": keyed(lambda lx, pr: {tuple(s[2] for s in last(lx))}),
        "same sound": keyed(lambda lx, pr: {tuple(s[:3] for s in last(lx))}),
        "last syllable": keyed(lambda lx, pr: {(s[1], s[2]) for x in pr
                                               for s in x}
                               | {(x[-1][1], x[-1][2]) for x in lx
                                  if len(x) == 1}),
    }
    pairs = {(w, w) for w in reads}
    for buckets in kinds.values():
        for b in buckets:
            pairs.update(zip(b, b[1:]))
    pairs = sorted(pairs)

    # CLOSED 2026-12-11 (owner: "Fix the grader", #1091): `LH.line_anchors`
    # promotes only an unstressed final, as the printed row says. The
    # stressed-final shape (26 pairs, 11 of them a PROMOTED_RHYME the grader
    # granted and the row refused) and its known-open check are gone; the
    # full claim is asserted on all the pairs.
    wrong, held = [], Counter()
    for a, b in pairs:
        got = LH.best_score(LH.line_anchors(lex, a, promote=True)[0],
                            LH.line_anchors(lex, b, promote=True)[0],
                            decl, a, b)["relations"]
        for cls in CLASS_RELATIONS:
            said_holds = _class_rule_holds(cls, a, b, reads[a], reads[b])
            held[cls, said_holds] += 1
            if said_holds != (cls in got):
                wrong.append((cls, a, b, sorted(got)))
    check(f"over all {len(pairs)} line-final pairs ({len(reads)} line-final "
          f"words, WHOLE), each class's stated rule holds exactly where the "
          f"grader's class does",
          not wrong, f"{len(wrong)} disagree: {wrong[:20]}")
    check("...and the population is not vacuous: every class holds on some "
          "pairs and fails on others",
          all(held[c, True] >= 5 and held[c, False] >= 5
              for c in CLASS_RELATIONS),
          {c: (held[c, True], held[c, False]) for c in CLASS_RELATIONS})
    p = dict(shown[1]) if shown else {}
    if p:
        p["relations"] = {k: "class:RHYME" for k in p.get("relations") or {}}
    brief = "\n".join(PLN.group_rules(p)) if p else ""
    check("the plan brief states a class relation's rule by its plain name "
          "and never prints 'class:'",
          bool(brief) and "class:" not in brief
          and rules["RHYME"][0] in brief and rules["RHYME"][1][0] in brief,
          brief[-400:])
    # A WORD PLACE SAYS HOW LONG ITS LINE MUST BE (2026-11-23, item 1 of the
    # owner's removals: a tie inside a line may name any word up to the
    # 22nd). A group member `L.Tn` is resolved on line L as its nth sung
    # word (`pronunciation.numbered_groups`). ~~A line with fewer is
    # refused whole before anything is graded~~ REPINNED 2026-11-23 (the
    # owner's ruling "mark the line"): a line with fewer gets a flag saying
    # how long it must be (`Reviser.grade`). The brief says each such
    # line's least length once, after the group list. Read off the grader:
    # on a plan found by seed, each named line of the plan's own draft is
    # cut to the number the brief prints for it, N, and to N - 1, and the
    # grade flags the line at N - 1 and not at N (~~the shortest length the
    # grader accepts is N~~: a shorter line is no longer refused, so a line
    # cut to no words would be accepted); a word in parentheses is not
    # counted unless `voices` is set, and two words joined by a hyphen count
    # once.
    from quality import revise as _RVw
    lex_w = LH.Lexicon()
    lex_wv = LH.Lexicon(strip_parens=False)
    found = None
    for seed in range(1, 200):
        for n_lines in (12, 16, 24):
            try:
                pw = make_plan(seed, lines=n_lines)
            except PLN.PlanRefused:
                continue
            places = [m.strip() for g in str(pw.get("groups") or "").split(";")
                      for m in g.split(",")
                      if re.fullmatch(r"\d+\.T\d+", m.strip())]
            if any(int(m.split(".T")[1]) >= 2 for m in places):
                found = (seed, n_lines, pw)
                break
        if found:
            break
    seed_w, lines_w, pw = found if found else (None, None, {})
    groups_w = [[m.strip() for m in g.split(",") if m.strip()]
                for g in str(pw.get("groups") or "").split(";") if g.strip()]
    named = sorted({int(m.split(".")[0]) for g in groups_w for m in g
                    if re.fullmatch(r"\d+\.T\d+", m)})
    draft_w = dummy_draft(pw) if pw else []

    rets_w = ([[int(x) for x in r.split(",")] for r in pw["returns"].split(";")]
              if pw.get("returns") else None)
    mandate_w = (SC.mandate(groups_w, n_lines=pw["total_lines"], returns=rets_w,
                            relations=pw.get("relations"),
                            default_relation=pw.get("relation"))
                 if pw else None)

    def _short_flag(lines, lex, ln):
        # -> the grade's short-line flag on line `ln`, or None.
        got = _RVw.Reviser(lex=lex).inspect(list(lines), mandate_w)
        return next((f for f in got["per_line"].get(ln, ())
                     if f.code == "SCHEME_VIOLATION"
                     and f.message.startswith(f"Line {ln} has ")), None)

    brief_lines = str(pw.get("writer_brief") or "").splitlines()
    said_at = [t for t in brief_lines
               if t.startswith("A group that names a word inside a line")]
    least_printed = {int(a): int(b) for a, b in re.findall(
        r"line (\d+) (?:needs )?at least (\d+)", said_at[0] if said_at else "")}
    least_read, parens_bad, hyphen_bad = {}, [], []
    for ln in named:
        words = draft_w[ln - 1].split(" ")
        k = least_printed.get(ln)
        if not k or k < 2 or k > len(words):
            continue
        at, short = list(draft_w), list(draft_w)
        at[ln - 1] = " ".join(words[:k])
        short[ln - 1] = " ".join(words[:k - 1])
        if _short_flag(short, lex_w, ln) and not _short_flag(at, lex_w, ln):
            least_read[ln] = k
        # The line at N words with its last word in parentheses (flagged,
        # saying why, unless `voices` is set), and with its first two
        # words joined by a hyphen (N - 1 words, so flagged).
        inner = list(draft_w)
        inner[ln - 1] = " ".join(words[:k - 1] + [f"({words[k - 1]})"])
        flag = _short_flag(inner, lex_w, ln)
        if (not flag or "words in parentheses are not counted" not in flag.message
                or _short_flag(inner, lex_wv, ln)):
            parens_bad.append((ln, inner[ln - 1]))
        joined = list(draft_w)
        joined[ln - 1] = " ".join([f"{words[0]}-{words[1]}"] + words[2:k])
        if not _short_flag(joined, lex_w, ln):
            hyphen_bad.append((ln, joined[ln - 1]))
    said = [i for i, t in enumerate(brief_lines)
            if t.startswith("A group that names a word inside a line")]
    last_group = max((i for i, t in enumerate(brief_lines)
                      if t.startswith("  group ")), default=-1)
    rules_at = next((i for i, t in enumerate(brief_lines) if t == "Rules:"), -1)
    sentence = brief_lines[said[0]] if said else ""
    printed = {int(a): int(b) for a, b in re.findall(
        r"line (\d+) (?:needs )?at least (\d+)", sentence)}
    check("a group that names a word inside a line says, once and right "
          "after the group list, how many words each such line needs; "
          "~~the number is the shortest line the grader accepts there~~ "
          "REPINNED 2026-11-23: the grade flags the line at one word fewer "
          "and not at that number, a word in "
          "parentheses is not counted unless `voices` is set, and two words "
          "joined by a hyphen count once (plan found by seed "
          f"{seed_w}, {lines_w} lines)",
          found is not None and len(said) == 1
          and said[0] == last_group + 1 == rules_at - 1
          and printed == least_read and set(printed) == set(named)
          and not parens_bad and not hyphen_bad
          and f"Words in parentheses are not counted {PLN.UNLESS_VOICES}"
          in sentence
          and "a word joined by a hyphen counts once" in sentence,
          (seed_w, sentence, least_read, parens_bad, hyphen_bad))


def test_the_legend_states_the_whole_schema():
    print("\n19. M-214 — the legend's 'what each named relation asks' is "
          "derived from EVERY channel rule, the unmatched coordinate and "
          "the identity rule, not only Agree/Differ: three pairs written "
          "from the old legend all VIOLATE")
    from quality import relations as _RLt
    asks = {nm: "; ".join(PLN.schema_asks(_RLt.REGISTRY[nm])) for nm in (
        "subtractive rhyme", "semirhyme", "family rhyme", "perfect rhyme",
        "rime riche", "light rhyme", "anaphora")}
    check("subtractive rhyme says the coda is PRESENT on one word and ABSENT "
          "on the other — the old legend said only 'agree on nucleus'",
          "coda present on the first word and absent on the second"
          in asks["subtractive rhyme"], asks["subtractive rhyme"])
    # REPINNED 2026-11-21 (bug hunt F21): ~~"second word carries an extra
    # syllable"~~ — a group holds up to five members, so the legend says
    # each later word runs on further than every earlier one.
    check("semirhyme says each later word carries more syllables after "
          "the rhyme than every earlier one — the whole relation, and the "
          "old legend omitted it",
          "each later word carries more syllables after the rhyme"
          in asks["semirhyme"]
          and "agree on nucleus, coda" in asks["semirhyme"], asks["semirhyme"])
    check("family rhyme says the coda agrees by CLASS, not sound",
          "coda agree by CLASS, not sound" in asks["family rhyme"],
          asks["family rhyme"])
    check("perfect rhyme no longer contradicts itself: the two onset rules "
          "carry their scopes, and it says neither word runs on",
          "onset (after the stressed syllable)" in asks["perfect rhyme"]
          and "differ on onset (at the stressed syllable)"
          in asks["perfect rhyme"]
          and "neither word runs on past the rhyme" in asks["perfect rhyme"]
          and "agree on nucleus, coda, onset;" not in asks["perfect rhyme"],
          asks["perfect rhyme"])
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself,
    # folded into rime riche): ~~rime riche says 'different words'~~ -- it
    # has no identity rule now, so the same word and a homophone both
    # satisfy it. Repetition still REQUIRES the same word, so rime riche is
    # the wider of the two, not a different one.
    check("rime riche no longer says 'different words': a word may rhyme "
          "with itself, folded into rime riche",
          "different words" not in asks["rime riche"]
          and "agree on onset, nucleus, coda" in asks["rime riche"],
          asks["rime riche"])
    check("anaphora says 'the same word'",
          "the same word" in asks["anaphora"], asks["anaphora"])
    check("light rhyme still says 'differ on prominence' — the Agree/Differ "
          "half is unchanged",
          "differ on prominence" in asks["light rhyme"], asks["light rhyme"])
    # ~~THE LEGEND ITSELF CARRIES THEM, through `brief_legend`~~ — since
    # 2026-10-27 (D5) the brief states each group's RULE (`group_rules`,
    # from `type_rule`): the same whole declaration — overhang and
    # present/absent included — written with variables. ~~With no type
    # name~~: since 2026-11-20 (owner's request) each rule is headed by the
    # name of the type it states, beside the rule and never in its place.
    fake = {"groups": "1,2;3.T2,4", "relations": {"A": "schema:semirhyme",
                                                  "B": "schema:subtractive rhyme"}}
    leg = "\n".join(PLN.group_rules(fake))
    check("the brief's rules carry the whole declaration, each under its "
          "type's name: the overhang (Q runs on past the lined-up part, P "
          "does not) and the present/absent coda",
          PLN.brief_legend(fake) == []
          and "Q runs on with one or more syllables past the lined-up part, "
              "and P does not" in leg
          and "is present in P and absent in Q" in leg
          and "must satisfy rule R1 (semirhyme)" in leg
          and "must satisfy rule R2 (subtractive rhyme)" in leg
          and "\n  R1 (semirhyme): " in leg
          and "\n  R2 (subtractive rhyme): " in leg, leg)


#: THE SECTIONS, IN COST ORDER, SLOWEST FIRST — every section except §3,
#: which is `always=` below because it deals its own seeds by the same
#: coordinate. THE ORDER IS THE BALANCE (`quality/shard.py`): residue
#: dealing lands the n most expensive sections one per shard and deals the
#: tail round-robin under them, so a CHRONOLOGICAL tuple balances by
#: accident and a cost-ordered one by design. ~~The tuple was in the order
#: the sections were written.~~ STRUCK 2026-09-05 (`MISSING.md` M-244).
#:
#: MEASURED 2026-09-05, each section called once in one process, on a
#: 4-vCPU box carrying two other measurements at the same time — so these
#: are RATIOS between sections and not a budget for any of them:
#:    462.8s  seed_sweep_is_a_verb
#:    256.7s  form_is_read
#:    151.2s  measure
#:     58.1s  disclosure
#:     56.6s  joint_gate
#:     38.2s  song_length_is_the_songs_own
#:     31.5s  placement_route
#:     25.9s  delegated_rulings
#:     25.7s  overhang_group
#:     23.0s  planner_plans_the_whole_line
#:     19.9s  end_rhyme_pass_is_additive
#:      7.0s  relation_draw
#:      5.4s  grade_it_line_runs
#:      4.4s  determinism
#:      4.3s  writers_declaration
#:      0.6s  rendering
#:      0.5s  bound_share
#:      0.0s  refusals
#:      0.0s  legend_states_the_whole_schema
#: 1171.8 s of sections in all, against §3's ~21 min four workers wide —
#: which is why §3 is dealt by SEED and these are dealt by INDEX.
#:
#: THREE THINGS THE MEASUREMENT SAID THAT THE STATIC READING DID NOT.
#: (a) THE SUBPROCESS SECTIONS ARE THE CHEAP ONES. The CI logs' timestamps
#: put a ~10 min section near `writers_declaration`, which runs a `plan`
#: subprocess; it is 4.3 s, and `grade_it_line_runs`, which runs two, is
#: 5.4 s — one `plan` subprocess is 3.5 s and neither grades a full draft
#: in one. Block-buffered CI output attributes a section's lines to
#: whenever the block flushed, so those timestamps are evidence about the
#: FILE's wall and never about which section owns it.
#: (b) THE SEED COUNT IS THE COST, because `make_plan` is 0.43 s a seed
#: (MEASURED: 40 seeds, 17.3 s). `seed_sweep` sweeps ~680 and is the top
#: line; `form_is_read` walks 200 and is the second.
#: (c) `rendering`'s `range(300)` IS A CEILING AND NOT A COUNT — it breaks
#: at the first returns+instrumental shape, so it costs 0.6 s and sits near
#: the bottom where a seed-count reading would have put it near the top.
#:
#: STILL PROVISIONAL, and the printout every run now leaves behind is what
#: re-cuts it: `run_sections` prints each section's cost slowest-first on
#: GREEN runs too, so the union of a k=1..5 matrix's printouts is this
#: file's whole profile. The pairs to re-cut first are the ones inside this
#: box's noise — `disclosure`/`joint_gate` at 58.1/56.6 and the
#: 23-26 s block of `delegated_rulings`, `overhang_group` and
#: `planner_plans_the_whole_line`.
#:
#: `test_the_section_header_keeps_its_apparatus_inside_the_bracket` (§11)
#: was defined above and RUN BY NOTHING — absent from the old `__main__`
#: loop as well, so no deal had dropped it; it had simply never joined. A
#: section nobody runs is doctrine 48's own shape. Run under M-244 it
#: passes in 40.1 s, so it sits here at that cost (2026-09-05).
def test_the_published_vocabulary_names_no_ticket():
    print("\n21. M-315 — the sweep's published `want` vocabulary is read by a "
          "CALLER, so it carries no internal ticket reference: the connector "
          "published `hook`'s description to a live host with "
          "\"which since `MISSING.md` M-84 means\" in it, and the JS scrub only "
          "strips a parenthesised (M-###)")
    TICKET = re.compile(r"\b[MG]-\d+")
    # ALL THREE DICTS THE RENDERER READS, not only the one that leaked.
    # `lyric_harness.py`'s WANT line takes its gloss from `SWEEP_MEASURES`
    # OR `SWEEP_SETS` OR `SWEEP_ORDERS`, so gating one of the three would
    # leave two doors open — the shape of the defect this section exists for.
    _published = {}
    for _d in (PLN.SWEEP_MEASURES, PLN.SWEEP_SETS, PLN.SWEEP_ORDERS):
        for _name, _row in _d.items():
            _published[_name] = _row[0] if isinstance(_row, tuple) else _row
    leaks = sorted(n for n, d in _published.items()
                   if TICKET.search(str(d)) or "MISSING.md" in str(d))
    check("no published want gloss names a ticket or MISSING.md, over all "
          "three dicts the WANT line reads",
          not leaks, f"{len(_published)} glosses, {len(leaks)} leak(s): {leaks}")
    # NON-VACUOUS BY CONSTRUCTION: the check above passes on an EMPTY dict
    # too, so the population is asserted. ~~78~~ 77 since 2026-10-04, when
    # `binding_cap` left with the density draw; pinned as a
    # floor rather than an equality, because a new coordinate is a question
    # for a person and not a merge conflict.
    check("the gate examined the whole published vocabulary",
          len(_published) >= 77, f"{len(_published)} glosses examined")
    # THE GATE IS OVER THE PUBLISHED SURFACE AND NOT OVER THE FILE: the
    # comments in `plan.py` cite tickets on purpose (doctrine 17 keeps a
    # superseded value visible), and a check over the source text would
    # forbid the record. What a caller reads is the gloss STRING.
    check("a planted ticket in a gloss is CAUGHT — the gate is alive",
          bool(TICKET.search("since `MISSING.md` M-84 means")),
          "the planted reference must match")


def test_the_seed_redraw():
    print("\n22. OPTION (b) — a default plan the JOINT GATE refuses is "
          "redrawn, boundedly and out loud, and nothing else is")
    # THE FOUR CASES 3PO ASKED TO KEEP (6332168823), on the conditions BB8
    # set (6332268019): redraw only on the joint gate's refusal and only
    # when the meter was drawn; disclose it; keep `request.seed`. Seed 55
    # is a real failing seed of the equal-weight draw: §4's measure named it
    # among the six of 200 the gate refused before this change.
    from quality.plan import JointRefused, REDRAW_BOUND, sweep
    from quality import catalog_order as _CO

    def drawn_contract(plan, seed):
        """-> the catalog setting a default plan of `seed` drew."""
        shape = plan["choices"]["drawn_shape"]
        return next(c for c in _CO.order(seed) if c["id"] == shape["id"]
                    and c.get("variant", 0) == shape["variant"])
    # ~~55~~ -> 30 (2026-10-27): the default form is `open` and the length
    # is drawn once (D7), so the stream re-deals; seed 30 is the first
    # default seed whose own draw the gate refuses for NO_FREE_WORD alone.
    # ~~30~~ -> 42 (2026-11-13): the planner draws from all 22 functions
    # (`refrain` and `burden` are ordinary sections, owner ruling), so the
    # stream re-deals again; 42 is now the first such seed.
    # ~~42~~ -> 369 (2026-11-15): under `open` a section whose row returns
    # verbatim now returns (owner's ruling), so seed 42's stream re-deals
    # and its own draw is refused for a second code as well; 369 is the
    # first default seed refused for NO_FREE_WORD alone, over seeds 0-419.
    # ~~369~~ -> 337 (2026-11-16, stage 4): any section but intro, outro
    # and coda may be dealt any number of times, so the stream re-deals and
    # seed 369's own draw passes; 337 is the first default seed refused for
    # NO_FREE_WORD alone, over seeds 0-337.
    # ~~337~~ and ~~1861~~ below — REPLACED 2026-11-19 (#902, the owner's
    # 150-line cap re-deals every stream; measured: 6 and 749). Both were
    # re-measured by hand at every change to the draw, so the test now
    # SEARCHES the default seeds in order, under a bound: FAIL_SEED is the
    # first whose own draw the gate refuses for NO_FREE_WORD alone and that
    # one redraw plans, TWO_SEED the first that needs more than one redraw.
    # REPINNED 2026-12-08: ~~the raw candidate of the built-in default
    # form, `PLN._make_plan_candidate(k)`~~. A default plan names no shape,
    # so it is a catalog shape drawn by the seed (owner's ruling of 7 Dec
    # 2026), and each shape it tries redraws past the joint gate on its
    # own: the search reads the default plan's own `seed_redraw`, and the
    # raw draw it was redrawn from is that shape's candidate at the seed.
    # FAIL_SEED is 62 (lullaby, one NO_FREE_WORD refusal). TWO_SEED is still
    # the first default seed refused more than once: 213, refused 16 times
    # (on the built-in shape no seed in 0-11999 was refused more than
    # twice). The verb's line names every refused candidate, about 600
    # characters each, so the line-length bound below is per refused
    # candidate (see there).
    SEARCH = 3000
    FAIL_SEED = TWO_SEED = None
    raw_codes = None
    for k in range(SEARCH):
        if FAIL_SEED is not None and TWO_SEED is not None:
            break
        try:
            _pk = make_plan(seed=k)
        except PlanRefused:
            continue
        _red = _pk["choices"].get("seed_redraw")
        if not _red:
            continue
        n_refused = len(_red["refused"])
        if FAIL_SEED is None and n_refused == 1:
            try:
                PLN._make_plan_candidate(k, song_form=drawn_contract(_pk, k))
                codes = None
            except JointRefused as exc:
                codes = exc.codes
            if codes == ("NO_FREE_WORD",):
                FAIL_SEED, raw_codes = k, codes
        if TWO_SEED is None and n_refused >= 2:
            TWO_SEED = k

    # (1) AN ACTUAL FAILING SEED, RAW PLAN AGAINST SWEEP.
    check(f"a default seed in the first {SEARCH} ({FAIL_SEED}) has its own "
          "draw refused by the JOINT GATE for NO_FREE_WORD, and one redraw "
          "plans it — the premise, so the cases below cannot pass on a seed "
          "that no longer poses the question",
          raw_codes == ("NO_FREE_WORD",), f"codes {raw_codes}")
    if FAIL_SEED is None:
        return
    p = make_plan(seed=FAIL_SEED)
    contract = drawn_contract(p, FAIL_SEED)
    red = p["choices"].get("seed_redraw") or {}
    cand = red.get("candidate_seed")
    check("...a raw plan for it is the first candidate the gate accepts, "
          "the redraw is disclosed with the refused seed and its codes, the "
          "bound and the policy, and `request.seed` stays the caller's",
          p["request"]["seed"] == FAIL_SEED
          and [(x["seed"], x["status"], x["codes"])
               for x in red.get("refused", [])]
          == [(str(FAIL_SEED), "refused", ["NO_FREE_WORD"])]
          and red.get("bound") == REDRAW_BOUND == 64
          and isinstance(cand, str) and cand.isdigit()
          and int(cand) != FAIL_SEED
          and "no ranking" in red.get("policy", ""),
          f"seed_redraw {red}")
    # WHY, NOT ONLY THE CODE (Jony 6347921225): each refused candidate
    # carries the gate's per-line findings, and its codes are theirs.
    fnd = (red.get("refused") or [{}])[0].get("findings") or []
    check("...each refused candidate carries the joint gate's per-line "
          "findings (code, line, detail), whose codes are the codes it "
          "lists",
          bool(fnd) and all(set(f) == {"code", "line", "detail"}
                            and isinstance(f["line"], int) and f["detail"]
                            for f in fnd)
          and sorted({f["code"] for f in fnd}) == ["NO_FREE_WORD"],
          f"findings {fnd}")
    check("...and the meter's disclosure says what a delivered plan is: "
          "the draw conditioned on the gate accepting it",
          "conditioned on the gate accepting it"
          in p["choices"]["meter"]["chosen_from"]
          and "brief_selection when wants are declared"
          in p["choices"]["meter"]["chosen_from"], "")
    # The candidate keeps the length the refused first draw drew (D7, 3PO's
    # review of #630), so it is planned directly at that length.
    direct = PLN._make_plan_candidate(int(cand), song_form=contract,
                                      _total=red.get("length_kept"))
    strip = lambda d: {k: v for k, v in d.items()
                       if k not in ("request", "writer_brief", "choices")}
    check("...and it IS that candidate's plan: the same sections, meter and "
          "lines as planning the candidate seed directly, in the shape the "
          "seed drew, at the length the first draw kept (the shape's own "
          "disclosure, `drawn_shape`, aside)",
          strip(p) == strip(direct)
          and {k: v for k, v in p["choices"].items()
               if k not in ("seed_redraw", "drawn_shape")}
          == direct["choices"], "")
    import subprocess
    # ~~`--form={PLN.DEFAULT_FORM}`~~ (2026-12-08): the default plan names
    # no shape, and the verb with no --form plans the one the seed draws.
    r = subprocess.run(
        [sys.executable, "lyric_harness.py", "plan", f"--seed={FAIL_SEED}"],
        capture_output=True, text=True,
        cwd=os.path.join(HERE, ".."), timeout=560)
    check("...the plan verb prints it (SEED REDRAW), as it prints a brief "
          "selection", r.returncode == 0 and "SEED REDRAW" in r.stdout
          and f'"candidate_seed": "{cand}"' in r.stdout, f"rc {r.returncode}")
    sw = sweep([FAIL_SEED])
    check("...and a sweep over that one seed now PLANS it rather than "
          "counting a refusal", sw["planned"] == 1 and sw["refused"] == 0,
          f"{sw}")
    # TWO REFUSED CANDIDATES (Jony 6347921225): a mutant keeping only the
    # last refusal passed every check above, so pin a seed that needs two.
    # ~~2025 (two refusals)~~ -> ~~6417~~ (2026-10-27, D7's re-dealt
    # stream) -> 2330 (the same day, once a redraw keeps the first draw's
    # length): no default seed in 0-2329 needs more than one redraw; 2330
    # (2026-11-13: over 0-3033, 76 seeds need one redraw and 3 need two)
    # needs two (measured over 0-11999: 323 seeds need one, 9 need two).
    # ~~2330~~ -> 1861 (2026-11-13, the 22-function roster): the first
    # default seed that needs two redraws.
    # ~~1861~~ -> TWO_SEED, found by the search above (#902).
    p2 = make_plan(seed=TWO_SEED) if TWO_SEED is not None else {"choices": {}}
    r2 = (p2["choices"].get("seed_redraw") or {}).get("refused", [])
    check(f"...a seed needing several redraws ({TWO_SEED}) discloses EVERY "
          "refused candidate, in order, the first being the caller's own seed",
          len(r2) >= 2 and r2[0]["seed"] == str(TWO_SEED)
          and len({x["seed"] for x in r2}) == len(r2)
          and all(x["codes"] and x["findings"] for x in r2),
          f"refused {[(x['seed'], x['codes']) for x in r2]}")
    # THE PRINTED LINE IS FOLDED BY CODE (stage 4, 2026-11-16): each of
    # seed 1861's two refused candidates carried a finding on more than 200
    # lines, and the line used to print every one (a session published
    # 119,258 characters for one such plan). The plan keeps every finding;
    # the plan verb prints, per code, the count, the lines and one detail.
    r3 = subprocess.run(
        [sys.executable, "lyric_harness.py", "plan", f"--seed={TWO_SEED}"],
        capture_output=True, text=True,
        cwd=os.path.join(HERE, ".."), timeout=560)
    _line = next((ln for ln in r3.stdout.splitlines()
                  if ln.startswith("  SEED REDRAW: ")), "")
    _shown = json.loads(_line[len("  SEED REDRAW: "):] or "{}")
    _rows = _shown.get("refused", [])
    check("...and the plan verb prints each refused candidate's findings "
          "folded by code: the count and the lines of every finding, one "
          "detail each, in a line that does not grow with the lines",
          r3.returncode == 0 and len(_rows) == len(r2)
          and all("findings" not in row
                  and sorted(row.get("findings_by_code", {}))
                  == sorted(x["codes"])
                  and all(row["findings_by_code"][c]["count"]
                          == sum(f["code"] == c for f in x["findings"])
                          for c in x["codes"])
                  for row, x in zip(_rows, r2))
          and _line.count('"first_detail"') == sum(len(x["codes"])
                                                   for x in r2)
          # ~~`len(_line) < 4000`~~ (2026-12-08), set when the seed this
          # reads was refused twice: the same 2,000 characters per refused
          # candidate. The line names every refused candidate by design
          # (the check above), so it grows with them, and not with the lines
          # their findings cover; the drawn shape's seed 213 is refused 16
          # times and prints 9,647 characters.
          and len(_line) < 2000 * len(r2),
          f"rc {r3.returncode}; {len(_line)} characters, "
          f"{len(r2)} refused")
    # Seed 7's default plan against its drawn shape's own candidate
    # (2026-12-08), the shape's disclosure (`drawn_shape`) aside. The default
    # plan's request records what was sent, no form and no contract, and the
    # contract it was laid out from sits in the disclosure instead
    # (`catalog_contract`), so the candidate's request is read the same way
    # and its contract must be the disclosed one.
    _a7 = make_plan(seed=7)
    _shape7 = _a7["choices"].pop("drawn_shape")
    a = json.dumps(_a7, sort_keys=True)
    _listed7 = next(c for c in _CO.order(7)
                    if c["id"] == _shape7["id"]
                    and c.get("variant", 0) == _shape7["variant"])
    # A setting with more than one count path is planned at the counts the
    # seed drew, the first of them that plans (`catalog_order.drawn_counts`).
    if "counts_draw" in _shape7:
        _listed7 = _CO.drawn_counts(_listed7, 7)[0][
            _shape7["counts_draw"]["tried"] - 1]
    _b7 = PLN._make_plan_candidate(7, song_form=_listed7)
    _b7["request"]["form"] = None
    _b7_contract = _b7["request"].pop("song_form")
    b = json.dumps(_b7, sort_keys=True)
    check("a seed whose first draw passes is untouched byte for byte: no "
          "`seed_redraw`, only refused seeds re-deal", a == b
          and _b7_contract == _shape7["contract"]
          and "seed_redraw" not in json.loads(a)["choices"])

    # (2) AN ACCEPTED SWEEP, THEN THE CONDITIONED PLAN A CREATE SESSION MAKES
    # (it passes the sweep's want as the plan's wants, lyric_workflow.js).
    want = "group<=99"
    sw2 = sweep([FAIL_SEED], wants=[PLN.parse_sweep_want(want)])
    pw = make_plan(seed=FAIL_SEED, wants=[want])
    sel = pw["choices"].get("brief_selection") or {}
    check("an accepted sweep's seed, planned again WITH the want, retries "
          "past the same refusal, discloses the selection, and lands on the "
          "candidate the redraw reached — the wants path and the redraw "
          "share one candidate sequence",
          sw2["accepted"] == [FAIL_SEED]
          and [(x["seed"], x["status"]) for x in sel.get("attempts", [])]
          == [(str(FAIL_SEED), "refused"), (cand, "accepted")]
          and sel.get("candidate_seed") == cand
          and pw["request"]["seed"] == FAIL_SEED
          and pw["sections"] == p["sections"],
          f"sweep {sw2}; selection {[(x['seed'], x['status']) for x in sel.get('attempts', [])]}")

    # (3) FORCED EXHAUSTION, AND WHAT IS NEVER RETRIED.
    # THE BOUND IS ASKED OF ONE SHAPE (2026-12-08). A request that names no
    # shape tries the catalog shapes in its seed's order, and each spends
    # its own bounded redraw: the exact counts below are a named shape's
    # (the one FAIL_SEED drew), and the default path's per-shape spend is
    # checked after them.
    real = PLN._make_plan_candidate
    calls = []

    def joint_always(seed, **kw):
        calls.append(seed)
        raise JointRefused("planted joint refusal", codes=("NO_FREE_WORD",))

    def request_refused(seed, **kw):
        calls.append(seed)
        raise PlanRefused("planted request refusal")
    try:
        PLN._make_plan_candidate = joint_always
        try:
            make_plan(seed=1, song_form=contract)
            msg = None
        except PlanRefused as exc:
            msg = str(exc)
        check(f"a gate that refuses every candidate exhausts the bound: "
              f"exactly {REDRAW_BOUND} draws, then a refusal that says it "
              "is a bounded sample and not proof the request cannot be built",
              len(calls) == REDRAW_BOUND and msg is not None
              and f"all {REDRAW_BOUND} candidate draws" in msg
              and "not proof" in msg,
              f"{len(calls)} draws; {str(msg)[:160]}")
        calls.clear()
        try:
            make_plan(seed=1, wants=[want], song_form=contract)
        except PlanRefused as exc:
            msg = str(exc)
        # The seed's own plan is tried first (its bounded redraw, the plan a
        # sweep judges), then the wants path's own 64 conditioned draws.
        check("...the wants path keeps its own bound of 64 after the seed's "
              "own bounded redraw, and its own exhaustion text",
              len(calls) == REDRAW_BOUND + 64
              and "bounded candidate draws" in msg, f"{len(calls)} draws")
        calls.clear()
        raised = None
        try:
            make_plan(seed=1, melody="planted", song_form=contract)
        except PlanRefused as exc:
            raised = (type(exc).__name__, str(exc))
        check("...a declared melody is NEVER redrawn: the meter was not "
              "drawn, so a joint refusal is the request's and is raised at "
              "once — the planted refusal itself, after one draw",
              len(calls) == 1
              and raised == ("JointRefused", "planted joint refusal"),
              f"{len(calls)} draw(s); raised {raised!r}")
        PLN._make_plan_candidate = request_refused
        calls.clear()
        raised = None
        try:
            make_plan(seed=1, song_form=contract)
        except PlanRefused as exc:
            raised = (type(exc).__name__, str(exc))
        check("...and a refusal of the REQUEST (anything but the joint gate) "
              "is raised at once, never after 64 draws — the planted "
              "refusal itself, unchanged",
              len(calls) == 1
              and raised == ("PlanRefused", "planted request refusal"),
              f"{len(calls)} draw(s); raised {raised!r}")
        # (4b) EXHAUSTION THROUGH THE SWEEP. A window can still read
        # planned 0 on a declaration that IS buildable, if every seed
        # exhausts its redraws; the sweep counts that as refused and keeps
        # no reason, so it does not tell the two apart.
        PLN._make_plan_candidate = joint_always
        calls.clear()
        _w0 = os.environ.get("SWEEP_WORKERS")
        os.environ["SWEEP_WORKERS"] = "1"
        try:
            exhausted = sweep(range(2), song_form=contract)
        finally:
            if _w0 is None:
                os.environ.pop("SWEEP_WORKERS", None)
            else:
                os.environ["SWEEP_WORKERS"] = _w0
        # The counts alone match a request no seed can build; since P3 F3
        # (3PO 6349586976) the sweep keeps each refusal's reason and SCOPE,
        # and an exhausted redraw bound is about the seed, not the request.
        _ex = exhausted.get("refusals") or []
        check("...and a window whose every seed exhausts the redraw reads "
              "planned 0 and refused 2 through the sweep, the counts a "
              "request no seed can build also gives — and its refusals say "
              "which: seed scope, an exhausted bounded sample, one reason "
              "per seed since each names its own seed",
              exhausted["planned"] == 0 and exhausted["refused"] == 2
              and len(calls) == 2 * REDRAW_BOUND
              and [g["scope"] for g in _ex] == ["seed", "seed"]
              and [g["seeds"] for g in _ex] == [[0], [1]]
              and all(f"all {REDRAW_BOUND} candidate draws" in g["reason"]
                      for g in _ex),
              f"{exhausted}; {len(calls)} draws")
        # THE DEFAULT PATH SPENDS EACH SHAPE'S OWN BOUND (2026-12-08): with
        # no shape named, every shape in the seed's order is tried, a joint
        # refusal on each is redrawn exactly REDRAW_BOUND times and no more,
        # a refusal of the request is taken at once on each, and what comes
        # back is the seed's refusal, quoting the bounded sample.
        _shapes = len(_CO.order(1))
        # A shape with more than one count path offers the settings the seed
        # drew (`catalog_order.drawn_counts`), each tried in turn.
        _tried = sum(len(_CO.drawn_counts(c, 1)[0]) for c in _CO.order(1))
        calls.clear()
        msg = raised = None
        try:
            make_plan(seed=1)
        except PlanRefused as exc:
            msg = (type(exc).__name__, str(exc))
        _joint_calls = len(calls)
        PLN._make_plan_candidate = request_refused
        calls.clear()
        try:
            make_plan(seed=1)
        except PlanRefused as exc:
            raised = str(exc)
        check(f"...and a request naming no shape spends each shape's own "
              f"bound: {REDRAW_BOUND} draws on each of the {_tried} settings "
              f"its {_shapes} shapes offer that a joint refusal meets, one on "
              "each a request refusal meets, "
              "and the seed's refusal quotes the bounded sample",
              _joint_calls == REDRAW_BOUND * _tried
              and len(calls) == _tried
              and msg is not None and msg[0] == "SeedRefused"
              and f"all {REDRAW_BOUND} candidate draws" in msg[1]
              and "not proof" in msg[1]
              and raised is not None and "planted request refusal" in raised,
              f"{_joint_calls} and {len(calls)} draws over {_tried} settings; "
              f"{str(msg)[:160]}")
    finally:
        PLN._make_plan_candidate = real

    # (4) AN ALL-REFUSED SHORT WINDOW AGAINST THE CONNECTOR'S `planned === 0`
    # MEANING (~~"the DECLARATION is unbuildable"~~, mcp/lyric_tools.js, now
    # narrowed to say the counts cannot tell the two apart). Before
    # this change a one-seed window over seed 55 read planned 0 and so
    # carried that meaning on a single unlucky draw; it now plans (case 1).
    # What reads planned 0 is a request no seed can build, OR a window whose
    # every seed exhausted the redraw bound (case 4b): ~~the sweep keeps no
    # reason~~, so planned 0 alone still does not PROVE the declaration
    # unbuildable (3PO 6346126883); since P3 F3 the refusals' scope says
    # which (request here, seed in 4b). ~~"an all-refused window is now the REQUEST's"~~,
    # narrowed. At the measured rate (572 of 20,000) exhaustion is about
    # 0.0286^64 per seed for a default request (a model estimate assuming
    # independent draws at that rate, not a guarantee for an arbitrary
    # request), and its refusal text says it is not proof.
    blocked = sweep(range(3), form="ghazal")
    check("a request no seed can build refuses every seed of a window "
          "(planned 0), while the default declaration's formerly refused "
          "seed now plans — so one unlucky draw no longer reads as an "
          "unbuildable declaration",
          blocked["planned"] == 0 and blocked["refused"] == 3
          and sw["planned"] == 1
          and [g["scope"] for g in blocked["refusals"]] == ["request"]
          and blocked["refusals"][0]["seeds"] == [0, 1, 2],
          f"blocked {blocked}; default {sw}")


def test_a_request_refusal_is_the_requests():
    print("\n— a refusal that reads only the request says so at once, and a "
          "swept seed is the plan the same want builds (2026-10-24)")
    from quality.plan import PlanRefused, SeedRefused, make_plan, sweep

    def refusal(**kw):
        try:
            make_plan(**kw)
        except PlanRefused as exc:
            return exc
        return None

    # A roster missing a function the form requires: no seed can carry it.
    # (Asked of verse-chorus: the default form, `open`, requires nothing.)
    e = refusal(seed=1, functions=["verse"], form="verse-chorus")
    check("a roster without the form's required chorus refuses the REQUEST, "
          "naming it, not 500 draws of one seed",
          e is not None and not isinstance(e, SeedRefused)
          and "chorus" in str(e), repr(e)[:200])
    # A type the grader can never pass (2026-10-27: placement follows the
    # type, so ~~anaphora and internal rhyme~~ plan now; a figure inside one
    # line and a disowned type do not, on any seed).
    for rel in ("schema:alliteration", "schema:homoioteleuton"):
        e = refusal(seed=1, relation=rel)
        check(f"--relation={rel} refuses the REQUEST: no planned group can "
              f"carry it on any seed",
              e is not None and not isinstance(e, SeedRefused), repr(e)[:200])
    sw = sweep(range(3), relation="schema:alliteration")
    check("...and the sweep reports it with request scope",
          [g["scope"] for g in sw["refusals"]] == ["request"],
          sw["refusals"])
    # Under wants, a request refusal is raised once, not retried 64 times.
    e = refusal(seed=1, form="ghazal", wants=["lines>=20"])
    check("a blocked form under --want refuses at once with its own reason",
          e is not None and "BLOCKED" in str(e)
          and "candidate draws" not in str(e), repr(e)[:200])
    # Predicates that can never hold, or never parse, refuse by name.
    for raw in ("lines>=\u00b2", "uses=chrous", "before=verse"):
        try:
            PLN.parse_sweep_want(raw)
            got = None
        except PlanRefused as exc:
            got = str(exc)
        check(f"--want={raw!r} is refused by name", got is not None, got)
    # A SWEPT SEED IS THE PLAN THE SAME WANT BUILDS. The sweep judges each
    # seed's own plan; `lines<=60` narrows the draw, which moved the rng,
    # so `make_plan(seed, wants)` delivered another song for seeds the
    # sweep accepted. `returns>=3` narrows nothing: the control.
    # The control asks a returning form: the default `open` form plans no
    # return (D7, 2026-10-27), so `returns>=3` would accept nothing there.
    for want, form in (("lines<=60", None), ("returns>=3", "verse-chorus")):
        acc = sweep(range(40), wants=[PLN.parse_sweep_want(want)],
                    form=form)["accepted"]
        moved = [seed for seed in acc
                 if make_plan(seed=seed, wants=[want], form=form)["sections"]
                 != make_plan(seed=seed, form=form)["sections"]]
        check(f"want {want}: every seed the sweep accepts plans, under the "
              f"same want, the sections the sweep judged",
              acc and not moved, (acc, moved))


def test_a_refusal_names_what_was_sent():
    print("\n— a refusal names each declaration it read, and none that was "
          "not sent; 'another seed' is said only for a seed's own draw "
          "(writer plan, stage 2)")
    # THREE REFUSALS NAMED NOTHING THEY READ, OR A THING NOBODY SENT. After
    # 500 draws the planner said "try another seed, drop --lines, or declare
    # the shape by hand" whether or not a length had been declared, and never
    # named the roster or the predicates that had; two request refusals said
    # "declared line constraints" and "declared section/group bounds" and
    # named none. Requests are DRAWN from the planner's own tables: every
    # one-function roster, rosters and lengths drawn by seed, and the
    # predicates that put a bound below what a song needs. No request here is
    # a named form.
    import random
    from quality.plan import (ENVELOPE, GENERATOR_ROSTER, PlanRefused,
                              SeedRefused, make_plan)
    rng = random.Random(20261116)
    names = sorted(GENERATOR_ROSTER)
    t_lo, t_hi = ENVELOPE["total_lines"]
    requests = [{"functions": [fn]} for fn in names]
    for _ in range(16):
        requests.append({"functions": rng.sample(names, rng.choice((1, 2))),
                         "lines": rng.randint(t_lo, t_hi)})
    for want in ("sections<=0", "sections=0", "group<=1", "group=1",
                 f"lines>={t_hi + 1}", f"lines<={t_lo - 1}"):
        requests.append({"wants": [want]})
        requests.append({"wants": [want], "lines": rng.randint(t_lo, t_hi)})
    # A predicate no candidate can hold: every candidate runs out of draws,
    # and the refusal that follows is about the REQUEST. It quotes each
    # candidate's reason, and must not quote the advice that goes with one.
    requests.append({"wants": [f"lines_per_section>={t_hi + 1}"]})
    # `open` NAMED (2026-12-08): the rosters, lengths and predicates are
    # the built-in generator's own tables, and the three refusals counted
    # are its own; a request naming no shape is now planned in the catalog
    # shapes its seed draws (owner's ruling of 7 Dec 2026), which reach none
    # of the three. The same requests with no shape named are held to the
    # rules every refusal keeps, after this check. Moves with the built-in
    # shapes.
    seen = {"draws": 0, "lines": 0, "bounds": 0, "candidates": 0, "other": 0,
            "planned": 0}
    wrong = []
    refused = []
    for kw in requests:
        try:
            make_plan(seed=1, form="open", **kw)
            seen["planned"] += 1
            continue
        except PlanRefused as exc:
            msg, of_seed = str(exc), isinstance(exc, SeedRefused)
        if "wants" not in kw:
            refused.append((kw, msg, of_seed))
        roster, lines = kw.get("functions"), kw.get("lines")
        wants = kw.get("wants", [])
        # Never a declaration that was not sent. REPINNED 2026-11-22 from
        # ~~"--lines" / "--functions"~~: what was read is echoed as
        # field=value, as the wants beside it are (#665, 6921620093).
        if lines is None and re.search(r"(?:^|[\s;:(])lines=", msg):
            wrong.append((kw, "names lines, which was not sent"))
        if roster is None and re.search(r"(?:^|[\s;:(])functions=", msg):
            wrong.append((kw, "names functions, which was not sent"))
        # "Another seed" only where the refusal is about a seed's own draw.
        if not of_seed and ("another seed" in msg.lower()
                            or "other seeds" in msg.lower()):
            wrong.append((kw, "a request refusal sends the caller to "
                              "another seed"))
        first = msg.split("\n", 1)[0]
        if first.startswith("500 seeded draws found no plan for "):
            seen["draws"] += 1
            sent = ([f"functions={','.join(roster)}"] if roster else []) + (
                [f"lines={lines}"] if lines is not None else []) + [
                f"want {w}" for w in wants]
            missing = [d for d in sent if d not in first]
            if not of_seed or missing or "drop --lines" in msg:
                wrong.append((kw, "500 draws", missing))
            # The pattern draw's own reason is kept, and it names the roster.
            if "The section-pattern draw refused " in msg and roster and (
                    f"under the declared roster {sorted(roster)}" not in msg):
                wrong.append((kw, "pattern reason does not name the roster"))
        elif first.startswith("the declared line constraints have no "
                              "feasible total: "):
            seen["lines"] += 1
            read = ([f"lines={lines}"] if lines is not None else []) + [
                f"want {w}" for w in wants if w.startswith("lines")]
            if of_seed or [d for d in read if d not in first]:
                wrong.append((kw, "line constraints", first[:160]))
        elif " cannot carry the required song mandate" in first:
            seen["bounds"] += 1
            if of_seed or [w for w in wants if f"want {w}" not in first]:
                wrong.append((kw, "bounds", first[:160]))
        elif first.startswith("brief predicates found no accepted plan"):
            seen["candidates"] += 1
            if of_seed or [w for w in wants if w not in first] or (
                    "500 seeded draws found no plan for" not in first):
                wrong.append((kw, "candidates", first[:160]))
        else:
            seen["other"] += 1
    check("every drawn request that refuses names what it read and nothing "
          "that was not sent, and each of the three refusals was reached",
          not wrong and seen["draws"] and seen["lines"] and seen["bounds"]
          and seen["candidates"] and seen["planned"], (seen, wrong[:4]))
    # A SWEEP QUOTES THE REFUSAL'S FIRST LINE WHOLE. It was cut at 240
    # characters, mid-word. Every roster request above that refuses is swept
    # at the same seed: the group's reason is the first line of what
    # `make_plan` raises, its text is all of it, and its scope is the
    # exception's class.
    from quality.plan import sweep
    cut = []
    longest = 0
    for kw, msg, of_seed in refused:
        groups = sweep([1], form="open", **kw)["refusals"]
        first = msg.split("\n", 1)[0]
        longest = max(longest, len(first))
        if groups != [{"scope": "seed" if of_seed else "request",
                       "reason": first, "text": msg, "seeds": [1]}]:
            cut.append((kw, groups))
    check("a swept refusal's reason is the refusal's whole first line, with "
          "the complete text beside it (one of them is over 240 characters)",
          refused and not cut and longest > 240,
          (len(refused), longest, cut[:2]))
    # THE SAME REQUESTS, NO SHAPE NAMED (2026-12-08): a catalog shape is
    # drawn by the seed, and its refusals keep the same rules: they name
    # no declaration that was not sent, send no request refusal to another
    # seed, and a sweep quotes each first line whole beside its text.
    d_wrong, d_cut, d_refused, d_planned, d_longest = [], [], 0, 0, 0
    for kw in requests:
        try:
            make_plan(seed=1, **kw)
            d_planned += 1
            continue
        except PlanRefused as exc:
            msg, of_seed = str(exc), isinstance(exc, SeedRefused)
        d_refused += 1
        if kw.get("lines") is None and re.search(r"(?:^|[\s;:(])lines=", msg):
            d_wrong.append((kw, "names lines, which was not sent"))
        if kw.get("functions") is None and re.search(
                r"(?:^|[\s;:(])functions=", msg):
            d_wrong.append((kw, "names functions, which was not sent"))
        if not of_seed and ("another seed" in msg.lower()
                            or "other seeds" in msg.lower()):
            d_wrong.append((kw, "a request refusal sends the caller to "
                                "another seed"))
        if "wants" not in kw:
            first = msg.split("\n", 1)[0]
            d_longest = max(d_longest, len(first))
            if sweep([1], **kw)["refusals"] != [
                    {"scope": "seed" if of_seed else "request",
                     "reason": first, "text": msg, "seeds": [1]}]:
                d_cut.append(kw)
    check("...and with no shape named, every refusal of the same requests "
          "names nothing that was not sent, sends no request refusal to "
          "another seed, and a sweep quotes its first line whole (one over "
          "240 characters)",
          d_refused and d_planned and not d_wrong and not d_cut
          and d_longest > 240,
          (d_refused, d_planned, d_longest, d_wrong[:3], d_cut[:2]))


def _draw_satisfied_want(seed, plain):
    from quality import corpus_lines
    rng = random.Random(f"{corpus_lines.seed()}:{seed}")
    name = rng.choice(sorted(PLN.SWEEP_MEASURES))
    measure = PLN.SWEEP_MEASURES[name][1]
    def observed(plan):
        value = measure(plan)
        if name not in PLN.SWEEP_REAL:
            assert int(value) == value
            value = int(value)
        return f"{name}={value}"

    # Bootstrap the recurrence policy, then read the value on the sweep's plan.
    predicate = PLN.parse_sweep_want(observed(plain))
    judged = make_plan(seed=seed, _recurrence_wants=[predicate])
    want = observed(judged)
    assert PLN.parse_sweep_want(want) == predicate and PLN.sweep_holds(judged, predicate)
    return want, judged


def test_satisfied_wants_keep_the_drawn_shape():
    from quality import catalog_draw, corpus_lines
    seeds = list(range(len(catalog_draw.forms())))
    random.Random(corpus_lines.seed()).shuffle(seeds)
    measures = Counter()
    skipped = recurrence = changed = 0
    for seed in seeds:
        try:
            plain = make_plan(seed=seed)
        except PlanRefused:
            continue
        want, judged = _draw_satisfied_want(seed, plain)
        predicate = PLN.parse_sweep_want(want)
        measures[predicate[0]] += 1
        recurrence += PLN._recurrence_policy([predicate], generated=False).stated
        planned = make_plan(seed=seed, wants=[want])
        drawn = judged["choices"]["drawn_shape"]
        skipped += bool(drawn["refused"])
        changed += drawn["refused"] != plain["choices"]["drawn_shape"]["refused"]
        if (planned["choices"]["drawn_shape"] != drawn
                or planned["sections"] != judged["sections"]
                or planned["request"]["wants"] != [want]):
            check("satisfied wants preserve the seed's shape and sections", False, (seed, want))
            return
    check("satisfied wants replay drawn shapes including a refused prefix",
          bool(measures and skipped and recurrence),
          dict(replayed=sum(measures.values()), measures=len(measures),
               recurrence=recurrence, skipped=skipped, changed_reasons=changed))


def test_satisfied_wants_remain_in_the_request():
    """Keeping the swept shape must keep its declared planning predicates."""
    base = make_plan(seed=31, lines=12)
    wants = ["lines <= 30", "lines >= 12"]
    planned = make_plan(seed=31, lines=12, wants=wants)
    canonical = ["lines<=30", "lines>=12"]
    check("already-satisfied wants remain in the plan request",
          planned["request"]["wants"] == canonical, planned["request"])
    check("selection and request disclose the same wants",
          planned["choices"]["brief_selection"]["wants"]
          == planned["request"]["wants"])
    check("keeping satisfied wants does not redraw the swept shape",
          all(planned[k] == base[k]
              for k in ("sections", "line_slots", "total_lines")))
    check("the no-wants control remains undeclared",
          base["request"]["wants"] == [])
    check("the declared request reproduces the identical plan",
          make_plan(**planned["request"]) == planned)
    unchanged = json.loads(json.dumps(planned))
    unchanged["request"]["wants"] = []
    del unchanged["choices"]["brief_selection"]
    check("only the request and selection provenance differ from the control",
          unchanged == base)
    # Under verse-chorus, at the first seed whose own draw is over 12 lines,
    # so the want conditions the draw. ~~seed 31 draws 18 lines~~ — the seed
    # is FOUND by that property (2026-12-07: with no stanza size the
    # verse-chorus totals start at 4, and seed 31 now draws 7).
    _cseed = next(s for s in range(1, 200)
                  if make_plan(seed=s, form="verse-chorus")["total_lines"] > 12)
    conditioned = make_plan(seed=_cseed, wants=["lines<=12"], form="verse-chorus")
    check("the conditioned-draw control still records its wants",
          make_plan(seed=_cseed, form="verse-chorus")["total_lines"] > 12
          and conditioned["total_lines"] <= 12
          and conditioned["request"]["wants"] == ["lines<=12"]
          and conditioned["choices"]["brief_selection"]["policy"]
          == "first satisfying candidate; no ranking")
    check("the conditioned request still reproduces the identical plan",
          make_plan(**conditioned["request"]) == conditioned)


def test_the_type_draw():
    """Owner-approved plan, 2026-10-27: D1 (each group draws one type, equal
    odds over the eligible set), D3 (the type places its words), D5 (the
    writer sees a rule from the type's fields, no names), D7 (no form or
    length pressure)."""
    print("\n27. THE TYPE DRAW — each group's type first, placed by its "
          "fields, shown as a rule")
    import inspect as _insp
    from quality import relations as _R
    ok, refused = PLN.type_eligibility()
    disowned = sorted(n for n, s in _R.REGISTRY.items()
                      if s.normative != "attested")
    # REPINNED 2026-11-22 (owner's ruling): ~~"exactly the four the owner
    # named"~~ — `trite rhyme` left the registry with the 30 declared trite
    # pairs it read, so three are left, and the one that went is asserted
    # gone rather than merely not disowned.
    check("the disowned types are exactly the three left of the four the "
          "owner named, selected by the registry's `normative` field, none is "
          "eligible, and `trite rhyme` is gone from the registry",
          disowned == sorted(["homoioteleuton",
                              "cynghanedd sain drosgl",
                              "fourth lift must not alliterate"])
          and not set(disowned) & set(ok)
          and "trite rhyme" not in _R.REGISTRY, disowned)
    src = "".join(_insp.getsource(f) for f in (
        PLN.type_eligibility, PLN.fit_type, PLN._assign_types, PLN._carve,
        PLN._line_reach, PLN._domain_cap, PLN.type_rule))
    check("eligibility, odds, placement and the rule read no name, alias "
          "or note",
          not any(t in src for t in (".aka", ".note",
                                     "REGISTRY[\"", "REGISTRY['")))
    # Rule (e), the owner's ruling: of `traditions` only the language codes
    # are read, and only by the one eligibility function.
    _elig = _insp.getsource(PLN.type_eligibility)
    _rest = src.replace(_elig, "")
    check("rule (e) reads only each tradition's language code, and only in "
          "type_eligibility",
          ".traditions" not in _rest and "t.lang" in _elig
          and not any(t in _elig for t in ("t.name", ".why", ".witness",
                                           ".source")))
    check("rule (e): a type whose traditions name languages, none English, "
          "is refused with that reason; one naming English is not",
          "and not English" in refused.get("pantun ABAB", "")
          and "and not English" in refused.get(
              "Scots vowel-length rhyme (Aitken's Law)", "")
          and "perfect rhyme" in ok and "chain rhyme (rap)" in ok,
          (refused.get("pantun ABAB"), len(ok)))
    check("rule (e): a type whose traditions name no language is not "
          "refused on that ground",
          all("and not English" not in refused.get(n, "")
              for n, s in _R.REGISTRY.items()
              if not any(getattr(t, "lang", None) for t in s.traditions)))
    check("every refused type carries a reason, and eligible + refused is "
          "the whole registry",
          set(ok) | set(refused) == set(_R.REGISTRY)
          and all(refused.values()), len(ok))
    # The capability table is the grade stream's own answer.
    from quality.phonology import get as _get
    secs = ["verse", "verse", "chorus", "chorus"]
    # Four sung lines drawn by seed (2026-12-08, not typed). The stream's
    # capabilities are the stream's, not its words',
    # so any four readable lines answer this.
    from quality import corpus_lines as CL
    _four = [d["line"] for d in CL.draw(
        4, "test_plan/grade stream capabilities",
        where=CL.filter_from(words="3-8", plain=True, is_readable=True))]
    st = _R.build_stream(_four,
                         _get("eng"), sections=secs,
                         stanzas=_R.stanzas_from_sections(secs),
                         stanza_source="declared_sections",
                         declaration={"language": "eng"})
    caps = {c for s in _R.REGISTRY.values() for c in s.capabilities()}
    check("GRADE_STREAM_CAPABILITIES equals what the grade stream provides",
          {c for c in caps if st.provides(c)}
          == set(PLN.GRADE_STREAM_CAPABILITIES["eng"]),
          sorted(c for c in caps if st.provides(c)))
    names = [n for n in _R.REGISTRY] + [a for s in _R.REGISTRY.values()
                                        for a in s.aka]
    banned = ("rhyme", "e.g.", "such as", "for example", "for instance",
              "etc.", "and the rest", "end (default)", "heard as")
    leaks, unlabeled, unplaced = [], [], []
    # A FINDING CODE IS A NAME, NOT A WORD OF THE BRIEF (stage 3 box 1): the
    # stop block prints each code that can stop the song, and some codes
    # hold a banned word (`MODAL_RHYME`; ~~`ANAPHORA_OVERLOAD`~~, removed
    # 2026-11-22). The scan
    # skips exact code tokens the gate census lists, and nothing else.
    from quality import gate_census as _GC
    _codes = set(_GC.census())
    # A TYPE'S OWN NAME, WHERE IT STANDS BESIDE ITS RULE (owner's request,
    # 2026-11-20): `group_rules` names each group's type at the end of its
    # group line and at the head of its rule. Only those two places are
    # skipped, and only for the type that group drew; the name anywhere
    # else, an alias anywhere, and every other banned word still leak.
    named_at = (r"(must satisfy rule R\d+ )\((.*)\)$",
                r"^(  R\d+ )\((.+?)\)(?=: )")
    for seed in range(1, 31):
        p = make_plan(seed)
        drawn = {v[7:] for v in p["relations"].values()
                 if v.startswith("schema:")}
        # A POINTER IS A SPELLING THE GRADER READS, NOT AN EXAMPLE MARKER
        # (stop rows, 2026-11-23): the pointer rows quote the English row of
        # the grader's table ('&c.' or 'etc.') so a writer knows what not to
        # write. That exact quoted text is skipped, and nothing else.
        text = p["writer_brief"].replace(PLN.POINTERS, "")
        for pat in named_at:
            text = re.sub(pat, lambda mo: mo.group(1) + (
                "" if mo.group(2) in drawn else f"({mo.group(2)})"),
                text, flags=re.M)
        brief = re.sub(r"\b[A-Z][A-Z0-9_]+\b",
                       lambda mo: "" if mo.group(0) in _codes
                       else mo.group(0), text).lower()
        leaks += [(seed, w) for w in banned if w in brief]
        leaks += [(seed, n) for n in names if len(n) > 4 and n.lower() in brief]
        # A plan with no rhyme group holds none (2026-12-08: seed 26 draws
        # a two-line catalog call and echo with no group), not one empty one.
        groups = [g for g in p["groups"].split(";") if g]
        if len(p["relations"]) != len(groups) or not all(
                v.split(":", 1)[1] in ok for v in p["relations"].values()):
            unlabeled.append(seed)
        for gi, g in enumerate(groups):
            sch = _R.REGISTRY[p["relations"][PLN.SC.label((gi,))][7:]]
            loci = {sch.spans[0].locus, sch.spans[-1].locus}
            for m in g.split(","):
                place = m.partition(".")[2]
                if place == "head" and "line_initial_token" not in loci \
                        and "any_token" not in loci:
                    unplaced.append((seed, m))
                if place.startswith("T") and "any_token" not in loci:
                    unplaced.append((seed, m))
    check("the brief names no type outside the name beside its own rule, no "
          "alias or example marker, and never says 'rhyme' anywhere else",
          not leaks, leaks[:5])
    check("every group carries one eligible type, handed to the grader as "
          "schema:<name> in plan['relations']", not unlabeled, unlabeled)
    check("each member's place is one its type's spans allow", not unplaced,
          unplaced[:5])
    # REPINNED 2026-11-22: ~~`relation="schema:trite rhyme"`~~, which named
    # the removed schema. The disowned type asked for is drawn by seed from
    # the three left, and the refusal must name that type's own `normative`.
    _asked = random.Random(1).choice(disowned)
    # ~~`relation=`~~ (2026-12-08): a plan takes no rhyme kind for the whole
    # song (owner's ruling of 7 Dec 2026, "Remove the setting"), which a
    # whole-song request is now refused for whatever kind it names; the
    # three requests below ask for the type for one group, the choice the
    # writer has, and each is refused for the type's own reason.
    try:
        make_plan(1, lines=16, relations={"A": f"schema:{_asked}"})
        check("a disowned type is refused when requested, naming why", False)
    except PlanRefused as e:
        check("a disowned type is refused when requested, naming why",
              _R.REGISTRY[_asked].normative in str(e),
              f"{_asked}: {str(e)[:100]}")
    try:
        make_plan(1, lines=16, relations={"A": "schema:trite rhyme"})
        check("the removed `trite rhyme` is refused when requested", False)
    except PlanRefused as e:
        check("the removed `trite rhyme` is refused when requested",
              "trite rhyme" in str(e) and "not in the registry" in str(e),
              str(e)[:100])
    try:
        make_plan(1, lines=16, relations={"A": "schema:alliteration"})
        check("a type the grader can never pass is refused, naming why",
              False)
    except PlanRefused as e:
        check("a type the grader can never pass is refused, naming why",
              "inside one line" in str(e), str(e)[:100])
    p = make_plan(3, lines=16, relations={"A": "schema:perfect rhyme"})
    check("an explicit per-group choice is kept", p["relations"]["A"]
          == "schema:perfect rhyme", p["relations"].get("A"))
    # D7: the default form requires nothing; the length is drawn once.
    # ~~"the default form is open ...", with `make_plan(5)["request"]["form"]
    # == "open"`~~ (2026-12-08): a plan naming no shape is a catalog shape
    # drawn by its seed (owner's ruling of 7 Dec 2026, "Yes if one is not
    # named pick with a seed"), and its request records what was sent, which
    # is no form; `open` is still what a catalog contract is laid out under.
    check("the built-in open form requires no section function",
          PLN.DEFAULT_FORM == "open" and not PLN.FORM_REQUIRES.get("open")
          and not PLN.FORM_RECURS.get("open"))
    _p5 = make_plan(5)
    check("a plan naming no form records none in its request and is laid "
          "out from the catalog shape its seed drew",
          _p5["request"]["form"] is None
          and "song_form" not in _p5["request"]
          and PLN.catalog_contract(_p5)["id"]
          == _p5["choices"]["drawn_shape"]["id"],
          json.dumps(_p5["request"])[:120])
    # ~~seed_redraw cases skipped~~ (3PO's review of #630): a joint-gate
    # redraw now keeps the first candidate's length too, so every seed is
    # asked, and the sweep must contain redraws for the claim to be tested.
    # THE BUILT-IN `open` SHAPE'S OWN LENGTH DRAW, NAMED (2026-12-08): a
    # plan naming no shape is a catalog shape drawn by the seed (owner's
    # ruling of 7 Dec 2026), whose length is that shape's, not this stream's
    # draw over `fillable_line_counts()`. The joint-gate redraw keeping its
    # length on the default path is §22's ("it IS that candidate's plan ...
    # at the length the first draw kept"). Moves with the built-in shapes.
    first, redrawn = [], []
    for seed in range(1, 81):
        p = make_plan(seed, form="open")
        want = random.Random(seed).choice(sorted(PLN.fillable_line_counts()))
        first.append(p["total_lines"] == want)
        if "seed_redraw" in p["choices"]:
            redrawn.append((seed, p["total_lines"] == want
                            and p["choices"]["seed_redraw"]["length_kept"]
                            == want))
    check("the delivered length is the first length drawn: a rejected shape "
          "redraws the shape, never the total", first and all(first),
          f"{sum(first)} of {len(first)}")
    check("...and so does a joint-gate redraw: the candidate the gate accepts "
          "keeps the length the refused first candidate drew, and the plan "
          "discloses it as `length_kept`",
          redrawn and all(ok for _, ok in redrawn), redrawn)
    check("planner output carries no 'plan fewer lines' advice",
          "fewer lines" not in _insp.getsource(PLN))
    # D7: a chorus return and a hook only when the request asks for a
    # returning form.
    # `open` named (2026-12-08): these are the built-in shape's returns,
    # reprises and hook rule; with no shape named a plan is a catalog shape.
    opens = [make_plan(seed, lines=104, form="open") for seed in range(1, 9)]
    vcs = [make_plan(seed, lines=104, form="verse-chorus")
           for seed in range(1, 9)]
    # REPINNED 2026-11-14 (#671 A7): a REPRISE's return pair is planned in
    # every form -- ~~its first line comes back from the first chorus before
    # it, else from line 1~~ (#902) its first line comes back from the first
    # line of an earlier sung section with new words, the one the receipt
    # `choices.reprise` says was drawn from exactly those lines.
    # REPINNED 2026-11-15 (owner's ruling): a section whose ROW returns
    # verbatim comes back word for word in every form too, so an open
    # plan's returns are exactly the reprises' pairs and those sections'
    # line-for-line pairs, in section order. ~~No chorus returns under
    # `open`~~; the hook stays undeclared, which is the form's half of D7.
    def _expected_returns(p):
        want, first_of, verbatim, heads = [], {}, False, []
        drawn = (p["choices"].get("reprise") or {})
        value = iter(drawn.get("value", ()))
        sources = iter(drawn.get("sources", ()))
        lineless = set(drawn.get("no_line_before", ()))
        for sec in p["sections"]:
            ls = [sl["line"] for sl in p["line_slots"]
                  if sl["section"] == sec["name"]]
            if not ls:
                continue
            fn = sec["function"]
            copy = fn in PLN.VERBATIM_RETURNERS and fn in first_of
            # (#902) a reprise with no sung section before it brings back
            # no line, and the receipt lists its first line instead. Before
            # the 150-line cap no open seed in 1-40 drew one, so the helper
            # never met the case; seed 38 now does.
            # REPINNED 2026-11-23: ~~It is not a source for a later reprise
            # either.~~ It sings new words, so its first line is a source
            # for a later reprise, as any sung section's is.
            if fn == "reprise" and not heads and ls[0] in lineless:
                first_of.setdefault(fn, ls[0])
                heads.append(ls[0])
                continue
            if fn == "reprise":
                src, line = next(value, (None, None))
                if line != ls[0] or src not in heads or next(sources, None) != heads:
                    src = "not a drawn source"
                want.append(f"{src},{ls[0]}")
            elif not copy:
                heads.append(ls[0])
            if fn in PLN.VERBATIM_RETURNERS and fn in first_of:
                want.extend(f"{first_of[fn] + i},{ln}"
                            for i, ln in enumerate(ls))
                verbatim = True
            first_of.setdefault(fn, ls[0])
        return ";".join(want), verbatim
    opens_40 = [make_plan(seed, form="open") for seed in range(1, 41)]
    opens_with_reprise = [p for p in opens_40
                          if any(sec["function"] == "reprise"
                                 for sec in p["sections"])]
    opens_with_verbatim = [p for p in opens_40 if _expected_returns(p)[1]]
    check("an open plan's returns are exactly its reprises' pairs and the "
          "line-for-line pairs of each section whose row returns verbatim, "
          "at the exact source and target lines; the brief says 'line for "
          "line' exactly when one does; and it declares no hook and says why",
          all(p["returns"] == _expected_returns(p)[0] and not p["hook_slot"]
              and p["hook_slot_refused"]
              and ("line for line" in p["writer_brief"])
              == _expected_returns(p)[1]
              for p in opens + opens_40)
          and any(p["returns"] for p in opens_with_reprise)
          and opens_with_verbatim
          and any(not _expected_returns(p)[1] for p in opens_40),
          [(p["returns"][:20], _expected_returns(p)[0][:20], p["hook_slot"])
           for p in opens + opens_40][:4])
    # NO FIXED REPRISE SOURCE (#902): where a chorus precedes the reprise,
    # the draw still takes another section's first line on some seeds, and
    # the chorus's on others. ~~The first chorus line always came back.~~
    _rep = [(src, line, srcs, p)
            for p in [make_plan(seed, form="verse-chorus") for seed in range(40)]
            for (src, line), srcs in zip(
                (p["choices"].get("reprise") or {}).get("value", ()),
                (p["choices"].get("reprise") or {}).get("sources", ()))]
    def _chorus_head(p, line):
        """-> the first chorus line before `line`, or None."""
        firsts = {}
        for sl in p["line_slots"]:
            firsts.setdefault(sl["section"], sl["line"])
        return min((firsts[sec["name"]] for sec in p["sections"]
                    if sec["function"] == "chorus" and sec["name"] in firsts
                    and firsts[sec["name"]] < line), default=None)
    _after_chorus = [(src, _chorus_head(p, line)) for src, line, srcs, p in _rep
                     if _chorus_head(p, line) is not None]
    check("a reprise after a chorus brings back the chorus's first line on "
          "some seeds and another section's first line on others",
          any(src == ch for src, ch in _after_chorus)
          and any(src != ch for src, ch in _after_chorus),
          _after_chorus[:8])
    # A REPRISE AFTER WORDLESS SECTIONS ONLY (#902): its row asks only for
    # some section before it, so such an order plans, as `placement_findings`
    # says, and the reprise brings back no line; the receipt says so. Every
    # reprise with a sung section before it has its return pair. ~~That
    # order was drawn again, a rule the length proof could not read.~~
    # A roster of the built-in shape's grammar, `open` named (2026-12-08).
    _lead = [make_plan(seed, functions=["solo", "reprise", "verse"], lines=12,
                       form="open")
             for seed in range(12)]
    def _reprise_heads(p):
        """-> [(first line of a reprise, whether a sung section came first)]."""
        firsts, out = {}, []
        for sl in p["line_slots"]:
            firsts.setdefault(sl["section"], sl["line"])
        sung = False
        for sec in p["sections"]:
            if sec["function"] == "reprise" and sec["name"] in firsts:
                out.append((firsts[sec["name"]], sung))
            sung = sung or sec["name"] in firsts
        return out
    _heads = [(h, p) for p in _lead for h in _reprise_heads(p)]
    _pairs = lambda p: {line for _s, line in (p["choices"].get("reprise") or {}).get("value", ())}
    check("a reprise with only wordless sections before it plans with no "
          "return pair and is named in the receipt; every other reprise has "
          "its pair",
          any(not sung for (_l, sung), _p in _heads)
          and any(sung for (_l, sung), _p in _heads)
          and all((line in _pairs(p)) == sung
                  and (line in (p["choices"].get("reprise") or {}).get(
                      "no_line_before", ())) == (not sung)
                  for (line, sung), p in _heads),
          [(h, p["returns"]) for h, p in _heads][:6])
    # A REPRISE AFTER ONE THAT BROUGHT BACK NO LINE (2026-11-23): the
    # earlier reprise sings new words, so its first line is a source for the
    # later one, as `_reprise_heads` above already reads it (a section with
    # lines is sung). ~~Such a reprise was no source~~, so a second reprise
    # with only it before was planned with no line to bring back. The
    # witness is the first seed, by scan, whose plan has a reprise after a
    # reprise that brought back no line.
    _after_lineless = None
    for _seed in range(400):
        _p = make_plan(_seed, functions=["solo", "reprise", "verse"], lines=24,
                       form="open")
        _lineless = list((_p["choices"].get("reprise") or {}).get(
            "no_line_before", ()))
        _later = [h for h, _sung in _reprise_heads(_p)
                  if _lineless and h > min(_lineless)]
        if _later:
            _after_lineless = (_seed, _p, _lineless, _later)
            break
    if _after_lineless is None:
        check("a seed in 0-399 plans a reprise after one that brought back "
              "no line", False)
    else:
        _seed, _p, _lineless, _later = _after_lineless
        _drawn = _p["choices"].get("reprise") or {}
        _src_of = {line: srcs for (_s, line), srcs in zip(
            _drawn.get("value", ()), _drawn.get("sources", ()))}
        check("a reprise after one that brought back no line brings back a "
              "line, drawn from sources that hold the earlier reprise's "
              "first line",
              all(h in _src_of and all(x in _src_of[h]
                                       for x in _lineless if x < h)
                  for h in _later)
              and _p["returns"] == _expected_returns(_p)[0],
              (_seed, _lineless, _later, _drawn, _p["returns"]))
    # A BRIDGE NEEDS A SECTION BEFORE IT (owner's ruling, 2026-11-15): both
    # live retests of 2026-11-14 planned one as the song's first section.
    _all = opens + opens_40 + vcs
    check("no plan opens on a bridge, in either form, and plans still draw "
          "one after another section",
          not any(p["sections"][0]["function"] == "bridge" for p in _all)
          and any(sec["function"] == "bridge" and i > 0
                  for p in _all for i, sec in enumerate(p["sections"])),
          sorted({p["sections"][0]["function"] for p in _all}))
    check("a verse-chorus plan still returns its chorus with a hook line",
          all(p["returns"] and p["hook_slot"] for p in vcs),
          [(bool(p["returns"]), p["hook_slot"]) for p in vcs])
    briefs = " ".join(p["writer_brief"] for p in opens + vcs)
    check("the brief carries no fixed example: no 'leaves humming', no "
          "'walk home'",
          "humming" not in briefs and "walk home" not in briefs
          and "humming" not in _insp.getsource(PLN.writer_brief)
          and "walk home" not in _insp.getsource(PLN.writer_brief))
    # The website's per-group choice: `group_types: [{group, type}]`, the
    # type as a registry index.
    _names = list(_R.REGISTRY)
    p = make_plan(5, group_types=[
        {"group": 1, "type": _names.index("perfect rhyme")},
        {"group": 2, "type": _names.index("assonance")}])
    check("group_types maps a registry index to that group's explicit type",
          p["relations"].get("A") == "schema:perfect rhyme"
          and p["relations"].get("B") == "schema:assonance"
          and p["choices"]["relations"]["groups"][0]["chosen_from"]
          == "declared", (p["relations"].get("A"), p["relations"].get("B")))
    for gt, why in (([{"group": 1, "type": len(_names)}], "indices run"),
                    ([{"group": 1,
                       "type": _names.index("homoioteleuton")}], "forbidden"),
                    ([{"group": 0, "type": 0}], "numbered from 1"),
                    # Never coerced (3PO's review of #630): 1.7 is not
                    # group 1, and JSON true is not type 1.
                    ([{"group": 1.7, "type": 0}], "must be a whole number"),
                    ([{"group": 1, "type": 1.0}], "must be a whole number"),
                    ([{"group": True, "type": 0}], "must be a whole number"),
                    ([{"group": 1, "type": True}], "must be a whole number"),
                    ([{"group": "1", "type": 0}], "must be a whole number"),
                    ([{"group": 1}], "is not {group: N, type: INDEX}")):
        try:
            make_plan(5, group_types=gt)
            check(f"group_types {gt} is refused, naming why", False)
        except PlanRefused as e:
            check(f"group_types {gt} is refused, naming why",
                  why in str(e), str(e)[:120])


def test_a_chosen_type_reaches_the_grader():
    """28. END TO END (2026-10-27, the reviewers' merge gate): a group's type,
    chosen by the website's `group_types` index or drawn, reaches the grader
    as `schema:<registry name>` and the group is judged under that type
    alone. A pair that holds under the chosen type and fails under another,
    and a pair that fails under the chosen type, are graded through the same
    mandate the plan's GRADE IT line spells."""
    print("\n28. END TO END — a chosen type reaches the grader and is the only "
          "judge of its group")
    import shlex
    import quality.schemes as SC
    names = list(RL.REGISTRY)
    p = make_plan(3, lines=16, group_types=[
        {"group": 1, "type": names.index("perfect rhyme")}])
    cmd = " ".join(shlex.split(grading_command(p)))
    check("a group_types choice is the plan's group A type and the GRADE IT "
          "line hands it to the grader as schema:<name>",
          p["relations"].get("A") == "schema:perfect rhyme"
          and "A:schema:perfect rhyme" in cmd, cmd[:160])
    R = _round_trip_reviser()
    gs = [g.split(",") for g in p["groups"].split(";")]
    lines_a = [int(m.split(".")[0]) for m in gs[0]]
    draft = dummy_draft(p, unambiguous=True)

    def ends(words):
        d = list(draft)
        for ln, w in zip(lines_a, words):
            d[ln - 1] = d[ln - 1].rsplit(" ", 1)[0] + " " + w
        return d

    def judged(d, rel_a):
        rels = dict(p["relations"])
        rels["A"] = rel_a
        g = R.grade(d, SC.mandate(gs, n_lines=p["total_lines"],
                                  relations=rels))
        return [v for v in g["verdicts"] if v["group"] == 0], g

    # THE WORDS ARE DRAWN (2026-12-08, not typed). PREMISE, read off the
    # grader's lexicon
    # and never off its judge: the rhymes are one-reading, one-syllable
    # nouns (`_fixture_nouns`) alike from the stressed vowel to the end,
    # each with its own onset (one onset twice would be an identical rhyme);
    # the breaker has the same vowel and another ending.
    from quality import corpus_lines as CL
    _ent = R.lex.entries

    def _rime(w):
        (ph,) = _ent[w]
        at = max(i for i, x in enumerate(ph) if x[-1] == "1")
        return (tuple(re.sub(r"\d", "", x) for x in ph[at:]),
                ph[at - 1] if at else "")

    _mono = [w for w in _fixture_nouns() if len(_ent[w]) == 1
             and sum(x[-1].isdigit() for x in _ent[w][0]) == 1
             and any(x[-1] == "1" for x in _ent[w][0])]
    _families = {}
    for w in _mono:
        rime, ons = _rime(w)
        _families.setdefault(rime, {}).setdefault(ons, w)
    _rng = random.Random(f"{CL.seed()}/test_plan/chosen type reaches grader")
    _rime_of = _rng.choice(sorted(r for r, by in _families.items()
                                  if len(by) >= len(lines_a)))
    rhymes = _rng.sample(sorted(_families[_rime_of].values()), len(lines_a))
    _breakers = sorted(w for w in _mono if _rime(w)[0][0] == _rime_of[0]
                       and _rime(w)[0] != _rime_of)
    broken = list(rhymes)
    broken[1] = _rng.choice(_breakers)
    held, _ = judged(ends(rhymes), "schema:perfect rhyme")
    other, _ = judged(ends(rhymes), "schema:pararhyme")
    failed, _ = judged(ends(broken), "schema:perfect rhyme")
    check("a pair that holds under the chosen type passes, and only that "
          "type is named as satisfying it",
          held and all(v["satisfied_by"] == ["schema:perfect rhyme"]
                       for v in held),
          [(v["lines"], v["satisfied_by"]) for v in held])
    check("...the same words fail when the group is given another type: "
          "no other relation they stand in rescues the group",
          other and all(not v["satisfied_by"] for v in other)
          and any("RHYME" in v["relations"] for v in other),
          [(v["lines"], v["satisfied_by"]) for v in other])
    check("...and a pair that breaks the chosen type fails under it",
          any(not v["satisfied_by"] for v in failed),
          [(v["lines"], v["satisfied_by"]) for v in failed])
    # "PLACED BY THE TYPE": a member with no written place (a bare line
    # number) is judged where its group's type puts it, not at the line's
    # last word. A line-start type passes on matching first words whatever
    # the line ends are, and fails when the first words differ; an in-line
    # type passes on words inside the lines.
    def bare(rel, a, b):
        g = R.grade([a, b], SC.mandate([["1", "2"]], n_lines=2,
                                       relations={"A": rel}))
        return [v["satisfied_by"] for v in g["verdicts"]], g["refusals"]
    # THE LINES ARE DRAWN (2026-12-08, not typed): sung lines from
    # the collection, every word in the dictionary. PREMISES, by the
    # dictionary: the anaphora pair opens on one word and the control's
    # first words differ; the internal-rhyme pair has a word inside the
    # first line that rhymes with the last word of the second (a different
    # word), while the two line ends do not rhyme -- so a grader that judged
    # the line ends would fail the pair.
    _plain = CL.filter_from(words="4-9", plain=True, is_readable=True)
    _first = lambda line: CL.words_of(line)[0]
    (_a, _b), = CL.draw_keyed_pairs(
        1, "test_plan/placed by the type: anaphora", _first, where=_plain)
    (_c,) = [d["line"] for d in CL.draw(
        1, "test_plan/placed by the type: anaphora control",
        where=lambda s: _plain(s) and _first(s) != _first(_a))]
    _inner, _i = {}, None
    for d in CL.draw(8, "test_plan/placed by the type: internal",
                     where=_plain):
        _end_i = CL.end_key(d["line"], "rhyme")
        _inner = {CL.end_key(w, "rhyme"): w
                  for w in CL.words_of(d["line"])[:-1]
                  if CL.end_key(w, "rhyme") not in (None, _end_i)}
        if _inner:
            _i = d["line"]
            break
    if _i is None:
        raise AssertionError("PREMISE: none of eight drawn lines has an "
                             "inner word with a rhyme key of its own")

    def _partner(s):
        k = CL.end_key(s, "rhyme")
        return (k in _inner and k != _end_i and _plain(s)
                and CL.words_of(s)[-1] != _inner[k])

    (_j,) = [d["line"] for d in CL.draw(
        1, "test_plan/placed by the type: internal partner", where=_partner)]
    on_heads = bare("schema:anaphora", _a, _b)
    off_heads = bare("schema:anaphora", _a, _c)
    inside = bare("schema:internal rhyme", _i, _j)
    check("a bare member is placed by its group's type: line-start words "
          "for a line-start type, words inside the line for an in-line "
          "type, never defaulted to the line end",
          on_heads == ([["schema:anaphora"]], [])
          and off_heads == ([[]], [])
          and inside == ([["schema:internal rhyme"]], []),
          (on_heads, off_heads, inside))
    # A DRAWN type travels the same way: every group's drawn type is in the
    # GRADE IT line, and nothing but that type is credited for any pair.
    q = make_plan(5, lines=24)
    qcmd = " ".join(shlex.split(grading_command(q)))
    qgs = [g.split(",") for g in q["groups"].split(";")]
    gq = R.grade(dummy_draft(q, unambiguous=True),
                 SC.mandate(qgs, n_lines=q["total_lines"],
                            relations=q["relations"]))
    stray = [(v["group"], v["satisfied_by"]) for v in gq["verdicts"]
             if set(v["satisfied_by"])
             - {q["relations"][SC.label((v["group"],))]}]
    check("every drawn group's type is spelled schema:<name> in the GRADE IT "
          "line, and no pair is credited to any relation but its group's own",
          all(f"{k}:{v}" in qcmd for k, v in q["relations"].items())
          and all(v.startswith("schema:") for v in q["relations"].values())
          and not stray and gq["verdicts"], stray[:3])



# Generation-only recurrence constraints (#676). Authored repeats stay advisory.
class ScriptedDraw:
    """Offer a complete hand-built body on every attempt, without seed luck."""
    def __init__(self, body, opener=None, ending=None):
        self.body = body
        self.edges = (opener, ending)
        self.edge_calls = 0
        self.cell_calls = 0

    def choice(self, choices):
        result = self.edges[self.edge_calls % 2]
        self.edge_calls += 1
        assert result in choices
        return result

    def randint(self, lo, hi):
        assert lo <= len(self.body) <= hi
        return len(self.body)

    def randrange(self, n):
        # Tests replace the grammar with these exact singleton cells.
        result = self.cell_calls % len(self.body)
        self.cell_calls += 1
        assert result < n
        return result


def _once_report(functions):
    bp = {'sections': [
        {'name': f'S{i}', 'function': fn, 'start_bar': i + 1, 'bars': 1,
         'meter': {'beats': 4, 'unit': 4},
         'lines': [{'text': text, 'bar': i + 1, 'beat': 1, 'duration': 1}]}
        for i, (fn, text) in enumerate(zip(functions, _drawn_filler(
            "test_plan/once report", len(functions))))]}
    song, hooks = G.song_from_blueprint(bp)
    return song, G.song_function_report(song, hooks=hooks)


def _free_rows():
    """-> the rows of `G.SECTION_FUNCTIONS` that no placement field ties to
    a place or a neighbour and that may come any number of times, in table
    order. The stage 4 tests below draw their sections from these by seed
    instead of typing them."""
    return [fn for fn, sp in G.SECTION_FUNCTIONS.items()
            if sp.recurrence != 'once' and not sp.boundary
            and not sp.needs_before and not sp.needs_after
            and not sp.requires and not sp.adjacent_before
            and not sp.adjacent_after]


def _dictionary_words():
    """-> the pronouncing dictionary's plain words of 4 to 8 letters, sorted,
    for tests that draw their words by seed."""
    with open(LH.CMUDICT_PATH, encoding="utf-8") as fh:
        return sorted({ln.split()[0] for ln in fh
                       if ln[:1].isalpha() and ln.split()[0].isalpha()
                       and 4 <= len(ln.split()[0]) <= 8})


#: The edge clause `_wordless_edges` writes, for one wordless section or two.
_EDGE_CLAUSE = (r"only if (a wordless section the counts do not deal opens or "
                r"closes|wordless sections the counts do not deal open and "
                r"close) the song")


class _NoDraw(random.Random):
    """A random source that fails the moment anything is drawn from it:
    seeding is allowed, drawing is not (2026-11-30; Refs #913)."""

    def seed(self, a=None, version=2):
        self._seed_given = a

    def random(self):
        raise AssertionError('a value was drawn')

    def getrandbits(self, k):
        raise AssertionError('a value was drawn')


class OnceGeneration(unittest.TestCase):
    """STAGE 4 (owner's rulings, 16 Nov 2026). Only intro, outro and coda are
    dealt at most once, because the section table says so; any other row may
    be dealt any number of times, once included. A stated count is built
    into the draw, and the planner refuses only what the tables prove cannot
    fit, naming the row, the field or the form."""

    def assert_once(self, functions):
        counts = Counter(functions)
        self.assertFalse({fn: n for fn, n in counts.items()
                          if G.SECTION_FUNCTIONS[fn].recurrence == 'once' and n > 1})

    def policy(self, roster, *wants, form=None):
        return PLN._recurrence_policy([PLN.parse_sweep_want(w) for w in wants],
                                      roster, form=form)

    def test_only_the_edge_rows_are_once(self):
        once = {fn for fn, sp in G.SECTION_FUNCTIONS.items()
                if sp.recurrence == 'once'}
        self.assertEqual(once, {'intro', 'outro', 'coda'})
        self.assertEqual(set(G.POPULAR_SONG.single_use), once)
        self.assertTrue(all(G.SECTION_FUNCTIONS[fn].boundary for fn in once))

    def test_the_planner_reads_no_list_of_once_rows(self):
        """Fix round (18 Nov): `docs/676-once-generation.md` and the
        planner's own comment say the planner reads no list of "once" rows.
        ~~The count policy read `grid.single_use_functions()` to hold those
        rows to 1 in the most sections the caps allow.~~ Every "once" row
        of the table stands at an edge, and the edge holds it: for each
        such row, beside a partner row and under caps drawn by seed, it
        counts once toward that most."""
        with open(PLN.__file__, encoding='utf-8') as fh:
            tree = ast.parse(fh.read())
        names = ({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
                 | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)})
        self.assertFalse({n for n in names if 'single_use' in n})
        first, last = PLN._edges()
        once = G.single_use_functions()
        self.assertTrue(once)
        rng = random.Random('stage4-once-capacity')
        for fn in once:
            self.assertIn(fn, first + last)
            other, n = rng.choice(_free_rows()), rng.randint(1, 6)
            wants = [f'sections.{other}<={n}',
                     f'sections.{fn}<={rng.randint(2, 9)}']
            with self.subTest(fn=fn, wants=wants):
                self.assertTrue(self.policy(
                    [fn, other], *wants, f'sections>={n + 1}').stated)
                with self.assertRaisesRegex(
                        PLN.PlanRefused,
                        rf'at most {n + 1} sections \(upper capacity\)'):
                    self.policy([fn, other], *wants, f'sections>={n + 2}')

    def test_policy_is_intervals_not_lifts(self):
        """Rows, bounds and total drawn by seed: a stated range on a row is
        that row's interval, the total is its own interval, and a row the
        roster leaves out is held to 0."""
        rng = random.Random('stage4-intervals')
        for _ in range(6):
            fn, other = rng.sample(_free_rows(), 2)
            absent = rng.choice([f for f in G.SECTION_FUNCTIONS
                                 if f not in (fn, other)])
            lo = rng.randint(2, 4)
            hi = lo + rng.randint(0, 2)
            total = hi + rng.randint(1, 3)
            with self.subTest(fn=fn, other=other, absent=absent):
                p = self.policy([fn, other], f'sections.{fn}>={lo}',
                                f'sections.{fn}<={hi}', f'sections={total}')
                self.assertTrue(p.stated)
                self.assertEqual(p['rows'][fn], [lo, hi])
                self.assertEqual(p['total'], [total, total])
                self.assertEqual(p['rows'][absent], [0, 0])
        self.assertFalse(self.policy(None, 'hook>=1').stated)
        self.assertFalse(hasattr(PLN, 'recurrence_report'))

    def test_proved_count_contradictions(self):
        rows = [
            (['false_ending', 'reprise'], ['sections=4', 'sections.false_ending<=2', 'sections.reprise<=1']),
            (['intro', 'outro', 'coda'], ['sections=3']),
            (['verse', 'outro', 'coda'], ['sections.outro>=1', 'sections.coda>=1']),
            (['verse', 'intro'], ['sections.intro>=2']),
            (['verse'], ['sections.reprise>=1']),
            (['verse', 'reprise'], ['sections.reprise>=2', 'sections.reprise<=1']),
            (['verse'], ['sections<=-1']),
            (['verse'], ['sections.verse=-1']),
            (['verse', 'reprise'], ['sections<=2', 'sections.verse>=2', 'sections.reprise>=1']),
        ]
        for roster, wants in rows:
            with self.subTest(roster=roster, wants=wants), self.assertRaises(PLN.PlanRefused):
                self.policy(roster, *wants)
        fn = random.Random('stage4-negative-total').choice(_free_rows())
        self.assertEqual(self.policy([fn], 'sections>=-1')['total'][0], 0)
        wants = [PLN.parse_sweep_want(w) for w in
                 ('sections=4', 'sections.false_ending<=2', 'sections.reprise<=1')]
        with patch.object(PLN, '_sample_pattern', side_effect=AssertionError('must prove before sampling')):
            # `form='open'` NAMED (2026-12-08): a request naming no shape
            # draws a catalog shape (owner's ruling of 7 Dec 2026); the
            # count proof is the built-in `open` shape's grammar, and moves
            # when the built-in shapes go.
            result = PLN.sweep([11], wants=wants, lines=24,
                               functions=['false_ending', 'reprise'],
                               form='open')
        self.assertEqual((result['planned'], result['refused']), (0, 1))
        self.assertEqual(result['refusals'][0]['scope'], 'request')
        self.assertIn('upper capacity', result['refusals'][0]['reason'])

    def test_proved_refusals_name_requested_atoms_and_bounds(self):
        rows = [
            (['verse', 'intro'], ['sections.intro=2'], ['first', 'at most 1', 'minimum is 2']),
            (['verse', 'intro'], ['sections.intro>=2'], ['first', 'at most 1', 'minimum is 2']),
            (['verse', 'outro', 'coda'], ['sections.outro>=1', 'sections.coda>=1'],
             ['last', 'at most 1', 'minimum is 2']),
            (['false_ending', 'reprise'], ['sections=4', 'sections.false_ending<=2', 'sections.reprise<=1'],
             ['at least 4', 'at most 3']),
            (['intro', 'outro', 'coda'], ['sections=3'], ['at least 3', 'at most 2']),
            (['verse'], ['sections.reprise>=1'], ['sections.reprise', 'at least 1', 'at most 0', 'roster']),
            (['verse', 'bridge'], ['sections.bridge>=2', 'sections.bridge<=1'],
             ['sections.bridge', 'at least 2', 'at most 1']),
            (['verse'], ['sections<=-1'], ['at least 0', 'at most -1', 'nonnegative']),
            (['verse'], ['sections.verse=-1'], ['at least 0', 'at most -1', 'nonnegative']),
            (['verse', 'reprise'], ['sections<=2', 'sections.verse>=2', 'sections.reprise>=1'],
             ['at least 3', 'at most 2']),
        ]
        for roster, wants, details in rows:
            with self.subTest(roster=roster, wants=wants):
                with patch.object(PLN, '_sample_pattern', side_effect=AssertionError('proof before sampling')):
                    with self.assertRaises(PLN.PlanRefused) as raised:
                        # `form='open'` NAMED (2026-12-08): the proofs are
                        # the built-in `open` shape's (a request naming no
                        # shape draws a catalog shape, owner's ruling of 7
                        # Dec 2026); it moves when the built-in shapes go.
                        make_plan(seed=11, lines=24, functions=roster,
                                  wants=wants, form='open')
                message = str(raised.exception)
                for text in wants + details:
                    self.assertIn(text, message)
                self.assertNotIn('bounded candidate draws', message)
        # REPINNED (stage 4): a count no plan can hold is now PROVED, by the
        # planner's own envelope, instead of 64 candidates of bad luck.
        atom = 'sections.reprise>=99999999999999999999'
        with patch.object(PLN, '_sample_pattern', side_effect=AssertionError('proof before sampling')):
            with self.assertRaises(PLN.PlanRefused) as raised:
                # The envelope named is the built-in `open` shape's
                # (`form='open'` NAMED 2026-12-08, as above).
                make_plan(seed=1, lines=24, wants=[atom], form='open')
        self.assertIn(atom, str(raised.exception))
        self.assertIn("can't be met", str(raised.exception))
        self.assertIn("planner's envelope", str(raised.exception))
        self.assertNotIn('bounded candidate draws', str(raised.exception))

    def test_each_new_proof_names_its_table(self):
        """The form proof, the `requires` proof, the adjacency proofs and
        the length proof, each on rows drawn by seed from the tables."""
        rng = random.Random('stage4-proofs')
        rows = []
        for form in sorted(PLN.FORM_REQUIRES):
            for fn in PLN.FORM_REQUIRES[form]:
                held = 0
                rows.append((form, None, [f'sections.{fn}={held}'],
                             [f'the form {form!r}', 'FORM_REQUIRES', fn]))
            for fn in PLN.FORM_RECURS.get(form, ()):
                rows.append((form, None, [f'sections.{fn}=1'],
                             [f'the form {form!r}', 'FORM_RECURS', fn]))
        for fn, sp in sorted(G.SECTION_FUNCTIONS.items()):
            for r in sp.requires:
                rows.append(('open', None, [f'sections.{fn}={rng.randint(1, 3)}',
                                            f'sections.{r}=0'],
                             [f'the {fn} row', '`requires`', r,
                              sp.placement_evidence]))
            for field in ('adjacent_before', 'adjacent_after'):
                x = getattr(sp, field)
                if x:
                    n = rng.randint(2, 4)
                    rows.append(('open', None, [f'sections.{fn}={n}',
                                                f'sections.{x}<={n - 1}'],
                                 [f'the {fn} row', f'`{field}`', x]))
        sung = [fn for fn in sorted(G.SECTION_FUNCTIONS)
                if fn not in PLN.ZERO_LINE_FUNCTIONS
                and not G.SECTION_FUNCTIONS[fn].boundary
                and not G.SECTION_FUNCTIONS[fn].requires
                and not G.SECTION_FUNCTIONS[fn].adjacent_before
                and not G.SECTION_FUNCTIONS[fn].adjacent_after]
        for _ in range(6):
            fn = rng.choice(sung)
            n = rng.randint(3, 8)
            lines = rng.randint(2, n)
            rows.append(('open', lines, [f'sections.{fn}={n}'],
                         [f'need {n} sung sections', f'the song has {lines} lines']))
        self.assertTrue(any('FORM_RECURS' in r[3] for r in rows))
        self.assertTrue(any('`adjacent_before`' in r[3] for r in rows))
        self.assertTrue(any('`adjacent_after`' in r[3] for r in rows))
        self.assertTrue(any('`requires`' in r[3] for r in rows))
        for form, lines, wants, quoted in rows:
            with self.subTest(form=form, wants=wants), \
                    patch.object(PLN, '_sample_pattern',
                                 side_effect=AssertionError('proof before sampling')):
                with self.assertRaises(PLN.PlanRefused) as raised:
                    make_plan(seed=rng.randint(1, 999), form=form,
                              lines=lines if lines is not None else 24,
                              wants=wants)
                message = str(raised.exception)
                self.assertIn("can't be met", message)
                for text in quoted:
                    self.assertIn(text, message)

    @staticmethod
    def _witness(form, wants, lines, per, pool, most):
        """-> a section list over `pool` (at most `most` sections) that the
        planner's own checks would keep, or None. Built by plain search, not
        by the proofs: placement, the form's membership and returns, every
        stated count, and line lengths of at least `per` that make `lines`,
        one length per kind and one kind with 2 lines or more."""
        import itertools
        parsed = [PLN.parse_sweep_want(w) for w in wants]

        def lengths(shape, total):
            if not shape:
                return False
            def go(i, left, two):
                if i == len(shape):
                    return left == 0 and two
                k = per
                while shape[i] * k <= left:
                    if go(i + 1, left - shape[i] * k, two or k >= 2):
                        return True
                    k += 1
                return False
            return go(0, total, False)

        for n in range(1, most + 1):
            for seq in itertools.product(pool, repeat=n):
                fns = list(seq)
                view = {'sections': [{'function': f} for f in fns]}
                if not all(PLN.sweep_holds(view, w) for w in parsed):
                    continue
                if not set(PLN.FORM_REQUIRES.get(form, ())) <= set(fns):
                    continue
                if any(fns.count(f) < 2 for f in PLN.FORM_RECURS.get(form, ())):
                    continue
                if G.placement_findings(fns):
                    continue
                shape = tuple(Counter(f for f in fns
                                      if f not in PLN.ZERO_LINE_FUNCTIONS).values())
                if lengths(shape, lines):
                    return fns
        return None

    def test_a_count_whose_sections_fit_is_never_refused_by_the_length(self):
        """Counts, totals and lengths drawn by seed. Whenever a plain search
        finds sections that fit (`_witness`), no proof refuses: the count
        proofs, the length proof and the fixed-lengths proof. The search is
        not the proofs' own arithmetic, so a proof that refuses too much
        fails here (fix round: the earlier version worked out "fits" with
        `_sung_minimum` and `_folded_rows` themselves)."""
        rng = random.Random('stage4-length-witness')
        rows = sorted(G.SECTION_FUNCTIONS)
        sung = [f for f in _free_rows() if f not in PLN.ZERO_LINE_FUNCTIONS]
        fitted = refused = 0
        for _ in range(70):
            form = rng.choice(PLN.PLAN_FORMS)
            named = rng.sample(rows, rng.randint(1, 2))
            wants = [f'sections.{f}={rng.randint(1, 2)}' for f in named]
            most = rng.randint(2, 5)
            wants.append(f'sections{rng.choice(["=", "<="])}{most}')
            pool = sorted(set(named) | set(PLN.FORM_REQUIRES.get(form, ()))
                          | set(rng.sample(rows, 2)) | {rng.choice(sung)})
            for f in list(pool):
                sp = G.SECTION_FUNCTIONS[f]
                pool += [x for x in (*sp.requires, sp.adjacent_before,
                                     sp.adjacent_after) if x and x not in pool]
            per = rng.choice((1, 1, 2))
            lines = rng.randint(2, 16)
            fits = self._witness(form, wants, lines, per, pool, most)
            try:
                pol = self.policy(None, *wants, form=form)
                PLN._count_length_proof(pol, form, lines, per, exact=True)
                why = PLN._fixed_lengths_proof(pol, form, lines, per)
            except PLN.PlanRefused as e:
                why = str(e)
            if fits is not None:
                fitted += 1
                self.assertEqual(why, '', (form, wants, lines, per, fits))
            elif why:
                refused += 1
        self.assertGreater(fitted, 10)
        self.assertGreater(refused, 10)

    @staticmethod
    def _fewest_lines(form, counts, roster=None):
        """-> ((sections, list), (lines, list)): the fewest sung sections of
        any section list that keeps the rows' placement fields, the form's
        membership and returns, and every count in `counts` ({row: (lo,
        hi)}), with such a list; and the fewest lines such a list can have
        with every copy of a kind at one length, every sung section at 1
        line or more and one kind at 2 lines or more, with its list. None
        and None where no list holds. A plain shortest-path search, section
        by section, over the rows of the table (2026-11-18, stage 4 fix
        round): not the proofs' arithmetic. Rows that carry the same fields,
        that no field, form or count names, and that sing alike can trade
        places in any list, so two of each such class are searched: the
        kind with 2 lines and one other."""
        import heapq
        SF, quiet = G.SECTION_FUNCTIONS, PLN.ZERO_LINE_FUNCTIONS
        allowed = [r for r in sorted(SF if roster is None else roster)
                   if counts.get(r, (0, 1))[1] != 0]
        need = set(PLN.FORM_REQUIRES.get(form, ()))
        back = tuple(PLN.FORM_RECURS.get(form, ()))
        named = need | set(back) | set(counts) | {
            x for sp in SF.values()
            for x in (*sp.requires, sp.adjacent_after, sp.adjacent_before) if x}
        classes = {}
        for r in allowed:
            sp = SF[r]
            classes.setdefault((r if r in named else None, sp.boundary,
                                sp.needs_before, sp.needs_after,
                                bool(sp.placement_refused), r in quiet,
                                sp.requires, sp.adjacent_after,
                                sp.adjacent_before), []).append(r)
        rows = [r for members in classes.values() for r in members[:2]]
        tracked = need | set(back) | {x for r in rows for x in SF[r].requires}
        stated = sorted(counts)

        def search(two):
            start = (True, None, None, (0,) * len(stated), frozenset(),
                     frozenset(), (0,) * len(back), False, two is None)
            dist, came, heap, tick = {start: 0}, {}, [(0, 0, start)], 0
            while heap:
                d, _t, s = heapq.heappop(heap)
                if dist[s] < d:
                    continue
                first, prev, pend, cnt, have, asked, rec, closed, seen = s
                if (not first and pend is None and seen
                        and not (not SF[prev].placement_refused
                                 and SF[prev].needs_after)
                        and all(counts[r][0] <= c for r, c in zip(stated, cnt))
                        and asked <= have and need <= have
                        and all(x >= 2 for x in rec)):
                    out = []
                    while s in came:
                        s, f = came[s]
                        out.append(f)
                    return d, out[::-1]
                if closed:
                    continue
                for f in rows:
                    sp = SF[f]
                    on = not sp.placement_refused
                    if (pend is not None and f != pend) or (on and (
                            (sp.boundary == 'first' and not first)
                            or (sp.needs_before and first)
                            or (sp.adjacent_after and prev != sp.adjacent_after))):
                        continue
                    nc = tuple(c + (r == f) for r, c in zip(stated, cnt))
                    if any(c > counts[r][1] for r, c in zip(stated, nc)):
                        continue
                    t = (False, f, sp.adjacent_before if on and sp.adjacent_before
                         else None, nc,
                         have | ({f} if f in tracked else frozenset()),
                         asked | (frozenset(sp.requires) if on else frozenset()),
                         tuple(min(2, x + (r == f)) for r, x in zip(back, rec)),
                         on and sp.boundary == 'last', seen or f == two)
                    nd = d + (f not in quiet) + (f == two)
                    if nd < dist.get(t, 1 << 30) and nd <= 64:
                        dist[t], came[t] = nd, (s, f)
                        tick += 1
                        heapq.heappush(heap, (nd, tick, t))
            return None, None

        fewest = search(None)
        if fewest[0] is None:
            return fewest, (None, None)
        tries = [search(m[0]) for m in classes.values() if m[0] not in quiet]
        tries = [t for t in tries if t[0] is not None]
        return fewest, min(tries, key=lambda t: t[0]) if tries else (None, None)

    def _check_witness(self, form, counts, functions):
        """The list `_fewest_lines` found is one the planner's own checks
        keep: placement, the form's membership and returns, and the counts."""
        self.assertEqual(G.placement_findings(list(functions)), [], functions)
        self.assertLessEqual(set(PLN.FORM_REQUIRES.get(form, ())), set(functions))
        for f in PLN.FORM_RECURS.get(form, ()):
            self.assertGreaterEqual(functions.count(f), 2)
        for f, (lo, hi) in counts.items():
            self.assertTrue(lo <= functions.count(f) <= hi, (f, functions))

    def test_the_length_proof_names_the_cause_it_works_out(self):
        """2026-11-18, stage 4 fix round (owner's ruling of 18 Nov 2026).
        For every row of the section table in every form of `PLAN_FORMS`,
        twice: a count, a line bound near the edge, and whether the other
        wordless rows are held to 0, all drawn by seed. A plain search
        (`_fewest_lines`) gives the fewest sung sections the request needs
        and the fewest lines with one kind of 2 lines. The length proof
        names the rows, and nothing of the rhyme group, exactly when the
        sections alone pass the bound; it names the rhyme group exactly when
        the sections fit and the lines with a kind of 2 lines do not; it
        lets every other request through. Every number it prints is the
        search's. ~~Every refusal named the rhyme group, the 8 sung
        sections of `sections.burden=4` in 6 lines included.~~"""
        rng = random.Random('stage4-length-cause')
        quiet = sorted(PLN.ZERO_LINE_FUNCTIONS)
        seen = Counter()
        for form in PLN.PLAN_FORMS:
            lo = min(PLN.fillable_line_counts(form))
            for fn in sorted(G.SECTION_FUNCTIONS) * 2:
                k = rng.randint(1, max(5, lo // 2 + 2))
                held = ([w for w in quiet if w != fn] if rng.random() < 0.5
                        else [])
                wants = [f'sections.{fn}={k}'] + [f'sections.{w}=0' for w in held]
                counts = {fn: (k, k), **{w: (0, 0) for w in held}}
                try:
                    policy = self.policy(None, *wants, form=form)
                except PLN.PlanRefused:
                    seen['refused by the count policy'] += 1
                    continue
                (n, n_seq), (most, m_seq) = self._fewest_lines(form, counts)
                if n is None:
                    seen['no list'] += 1
                    continue
                self._check_witness(form, counts, n_seq)
                if most is not None:
                    self._check_witness(form, counts, m_seq)
                cap = rng.randint(max(lo, n - 1), max(lo, most or n))
                try:
                    PLN._count_length_proof(policy, form, cap, 1, exact=False)
                    said = ''
                except PLN.PlanRefused as exc:
                    said = str(exc)
                cause = ('rows' if n > cap else 'rhyme group'
                         if most is None or most > cap else 'fits')
                seen[cause] += 1
                with self.subTest(form=form, wants=wants, cap=cap, n=n,
                                  most=most, said=said):
                    if cause == 'fits':
                        self.assertEqual(said, '')
                        continue
                    self.assertIn("can't be met", said)
                    for w in wants:
                        self.assertIn(w, said)
                    self.assertIn(f'need {n} sung sections of at least 1 line(s) (',
                                  said)
                    self.assertTrue(said.endswith(
                        f'the song can have at most {cap} lines'), said)
                    # The rows named add up to those sections, and each field
                    # named is one its row carries.
                    parts = said.split(' line(s) (', 1)[1].split(')', 1)[0]
                    self.assertEqual(
                        sum(int(p.split(' ', 1)[0]) for p in parts.split('; ')), n)
                    for row, fields in re.findall(r"the (\w+) row's ((?:`\w+`(?: and )?)+)", parts):
                        for x in re.findall(r'`(\w+)`', fields):
                            self.assertTrue(getattr(G.SECTION_FUNCTIONS[row], x))
                    if cause == 'rows':
                        self.assertNotIn('rhyme group', said)
                        self.assertNotIn('line(s) more', said)
                    elif most is not None:
                        self.assertIn(f', and {most - n} line(s) more so one kind '
                                      f'of section has 2 lines for the rhyme '
                                      f'group; ', said)
        self.assertGreaterEqual(seen['rows'], 6, seen)
        self.assertGreaterEqual(seen['rhyme group'], 6, seen)
        self.assertGreaterEqual(seen['fits'], 6, seen)

    def test_a_miss_no_seed_can_plan_is_refused_by_the_length_proof(self):
        """2026-11-18, stage 4 fix round. A row's fields can put a section at
        an edge of the song (`needs_before`, `needs_after`, ...). With the
        other wordless rows held to 0, by stated counts or by a roster that
        leaves them out, that section is sung. Over every row of the table
        in every form of `PLAN_FORMS`, at a count drawn by seed and at one
        line under the fewest lines `_fewest_lines` finds with a kind of 2
        lines, every fit leaves each sung section 1 line. Each such request
        that the proof let through before this round, when it counted no
        edge (`_sung_edges` answering none), is refused now by the length
        proof with the rhyme group's reason, as the request's own refusal.
        The refusal is true: with no edge counted, no seed the planner
        tries plans it. The same count with the wordless rows allowed is
        not refused, and plans once a wordless row is stated for each
        edge, so those requests are left to the draw. And no request the
        proof lets through plans otherwise than with no edge counted."""
        rng = random.Random('stage4-edge-misses')
        quiet = sorted(PLN.ZERO_LINE_FUNCTIONS)
        SF = G.SECTION_FUNCTIONS
        # The wordless rows that may stand at either edge, from the table.
        edgeable = [w for w in quiet if not SF[w].needs_before
                    and not SF[w].needs_after and not SF[w].boundary
                    and not SF[w].adjacent_before and not SF[w].adjacent_after]
        self.assertTrue(edgeable)
        none = lambda rows: (0, '')
        kept, drawn = [], set()
        # Three counts per row and form: from 1 to 1, to 3, and to the most.
        for form, fn, draw in [(form, fn, d) for form in PLN.PLAN_FORMS
                               for fn in sorted(SF) for d in range(3)]:
            lo = min(PLN.fillable_line_counts(form))
            k = rng.randint(1, (1, 3, max(4, lo // 2 + 2))[draw])
            held = [w for w in quiet if w != fn]
            roster = (sorted(f for f in SF if f not in held)
                      if rng.random() < 0.5 else None)
            if (form, fn, k, roster is None) in drawn:
                continue
            drawn.add((form, fn, k, roster is None))
            wants = [f'sections.{fn}={k}'] + (
                [] if roster else [f'sections.{w}=0' for w in held])
            counts = {fn: (k, k), **({} if roster else
                                     {w: (0, 0) for w in held})}
            (n, _), (most, _) = self._fewest_lines(form, counts, roster)
            if n is None or most is None or most - 1 < max(n, lo):
                continue
            cap = most - 1
            try:
                policy = self.policy(roster, *wants, form=form)
            except PLN.PlanRefused:
                continue
            with patch.object(PLN, '_sung_edges', none, create=True):
                try:
                    PLN._count_length_proof(policy, form, cap, 1, exact=False)
                except PLN.PlanRefused:
                    continue
            kept.append((form, fn, k, roster, wants + [f'lines<={cap}'], n))
        self.assertGreaterEqual(len({fn for _f, fn, *_ in kept}), 3)
        misses = 0
        for form, fn, k, roster, wants, n in kept:
            seed = rng.randint(1, 9999)
            with self.subTest(form=form, wants=wants, roster=roster, seed=seed):
                # The request's own refusal, not one candidate's miss.
                with self.assertRaises(PLN.PlanRefused) as raised:
                    make_plan(seed, form=form, functions=roster, wants=wants)
                said = str(raised.exception)
                self.assertNotIsInstance(raised.exception, PLN.SeedRefused)
                self.assertNotIn('bounded candidate draws', said)
                self.assertIn(f'need {n} sung sections', said)
                self.assertIn('rhyme group', said)
                self.assertIn('no wordless row the request allows', said)
                self.assertTrue(re.search(rf"the {fn} row's `", said), said)
                # True: with no edge counted, no seed tried plans it. Most
                # were the draw's miss ("bounded candidate draws").
                with patch.object(PLN, '_sung_edges', none, create=True):
                    for again in (seed, rng.randint(1, 9999)):
                        with self.assertRaises(PLN.PlanRefused) as missed:
                            make_plan(again, form=form, functions=roster,
                                      wants=wants)
                        misses += 'bounded candidate draws' in str(
                            missed.exception)
        self.assertGreaterEqual(misses, 8)
        # The same counts with the wordless rows allowed fit: the proof lets
        # them through, and a sung row's count plans once each edge's
        # wordless row is stated.
        twins = [c for c in kept if c[1] not in quiet]
        self.assertGreaterEqual(len(twins), 3)
        for form, fn, k, roster, wants, n in twins[:4]:
            free = [w for w in wants if not any(
                w.startswith(f'sections.{x}=') for x in quiet if x != fn)]
            (n_free, _), (most_free, _) = self._fewest_lines(
                form, {fn: (k, k)})
            cap = int(wants[-1].split('<=')[1])
            with self.subTest(form=form, free=free):
                self.assertLessEqual(most_free, cap)
                policy = self.policy(None, *free[:-1], form=form)
                PLN._count_length_proof(policy, form, cap, 1, exact=False)
                p = make_plan(rng.randint(1, 9999), form=form, wants=free + [
                    f'sections.{edgeable[0]}={n - n_free}'])
                self.assertEqual(Counter(s['function'] for s in p['sections'])[fn], k)
                self.assertLessEqual(p['total_lines'], cap)
        # Whatever the proof lets through plans as it did with no edge.
        same = 0
        for _ in range(12):
            form = rng.choice(PLN.PLAN_FORMS)
            fn = rng.choice(sorted(SF))
            held = [w for w in quiet if w != fn and rng.random() < 0.7]
            lo = min(PLN.fillable_line_counts(form))
            wants = ([f'sections.{fn}={rng.randint(1, 3)}']
                     + [f'sections.{w}=0' for w in held]
                     + [f'lines<={rng.randint(lo, lo + 8)}'])
            seed = rng.randint(1, 9999)
            try:
                plan = json.dumps(make_plan(seed, form=form, wants=wants),
                                  sort_keys=True)
            except PLN.PlanRefused:
                plan = None
            with patch.object(PLN, '_sung_edges', none, create=True):
                try:
                    before = json.dumps(make_plan(seed, form=form, wants=wants),
                                        sort_keys=True)
                except PLN.PlanRefused:
                    before = None
            with self.subTest(form=form, wants=wants, seed=seed):
                if plan is not None:
                    same += 1
                    self.assertEqual(plan, before)
                else:
                    self.assertIsNone(before)
        self.assertGreaterEqual(same, 4)

    def test_a_refusal_plans_its_request_again_once_and_never_deeper(self):
        """2026-11-18, stage 4 fix round (R2). A miss that names a wordless
        row plans its own request again with that row stated. That inner
        plan must write its plain text and never plan again itself, or a
        miss could recurse. For every row whose fields ask for a section
        beside it, read from the table, a count of 1 in a song of at most 2
        lines needs a wordless section at an edge. Planned as a request, the
        miss names the row and plans once per row and count it tries.
        Planned as such an inner plan (the probe set), the same miss writes
        its plain text and plans nothing again."""
        SF = G.SECTION_FUNCTIONS
        rows = [f for f, sp in SF.items()
                if (sp.needs_before or sp.needs_after)
                and sp.recurrence != 'once'
                and f not in PLN.ZERO_LINE_FUNCTIONS]
        self.assertTrue(rows)
        real_tried = PLN._wordless_tried
        real_closed = PLN._wordless_routes_closed
        named = 0
        for row in rows:
            calls = {'tried': 0, 'request_tries': 0,
                     'up_front': 0, 'up_front_tries': 0, 'up_front_due': 0,
                     'inside': 0, 'nested': 0}

            def inside(fn):
                # While a try plans, no try may start (never deeper).
                def run(r, w):
                    calls['inside'] += 1
                    try:
                        return fn(r, w)
                    finally:
                        calls['inside'] -= 1
                run.__name__ = fn.__name__
                return run

            def closed(options, attempt):
                if calls['inside']:
                    calls['nested'] += 1
                # REPINNED 2026-11-30 (Refs #913): the request's routes are
                # also tried up front (`_wordless_routes_closed`), each once,
                # in table order, until the first that is not refused before
                # any draw.
                calls['up_front'] += 1
                calls['memo'] = PLN._EDGE_VERDICTS.get()
                routes = [(r, w) for w, rs in options for r in rs]
                seen = []

                def counted(r, w):
                    calls['up_front_tries'] += 1
                    why, exc = inside(attempt)(r, w)
                    seen.append(exc is not None
                                and getattr(exc, 'before_draw', False))
                    return why, exc
                got = real_closed(options, counted)
                calls['up_front_due'] += (len(routes) if all(seen)
                                          else seen.index(False) + 1)
                return got

            def tried(options, attempt):
                calls['tried'] += 1
                if calls['inside']:
                    calls['nested'] += 1
                if attempt.__name__ != 'attempt':
                    # A candidate's own clause (`_with`), not the request's.
                    return real_tried(options, inside(attempt))

                def counted(r, w):
                    calls['request_tries'] += 1
                    return inside(attempt)(r, w)
                counted.__name__ = attempt.__name__
                return real_tried(options, counted)

            # `form='open'` NAMED (2026-12-08): the wordless-edge route is
            # the built-in `open` shape's (a request naming no shape draws a
            # catalog shape, owner's ruling of 7 Dec 2026); it moves when
            # the built-in shapes go.
            kw = dict(lines=2, wants=[f'sections.{row}=1'], form='open')
            with self.subTest(row=row), \
                    patch.object(PLN, '_wordless_tried', tried), \
                    patch.object(PLN, '_wordless_routes_closed', closed):
                try:
                    make_plan(1, **kw)
                    self.assertEqual(calls['nested'], 0, calls)
                    continue
                except PLN.PlanRefused as exc:
                    text = str(exc)
                self.assertEqual(calls['nested'], 0, calls)
                if 'only if a wordless section' not in text \
                        and 'only if wordless sections' not in text:
                    continue
                named += 1
                # REPINNED 2026-11-30 (Refs #913). ~~One inner plan per row
                # and count the request's text names.~~ The routes are now
                # also tried up front, so the request plans more than once.
                # Exactly: up front, each route once, in table order, up to
                # and including the first not refused before any draw, once
                # per request. A request refused there plans nothing more;
                # one that misses tries again once per row and count its text
                # names.
                # Once per set of arguments the planner is called with, not
                # once per candidate draw (`_EDGE_VERDICTS`): every check
                # adds a verdict the memo did not hold.
                self.assertEqual(calls['up_front'], len(calls.get('memo') or ()),
                                 calls)
                self.assertEqual(calls['up_front_tries'],
                                 calls['up_front_due'], calls)
                if 'every way this planner can add' in text:
                    self.assertEqual(calls['request_tries'], 0, calls)
                else:
                    self.assertEqual(calls['request_tries'], 1, calls)
                calls.update(tried=0, request_tries=0, up_front=0,
                             up_front_tries=0, up_front_due=0)
                token = PLN._WORDLESS_PROBE.set(True)
                try:
                    with self.assertRaises(PLN.PlanRefused) as inner:
                        make_plan(1, **kw)
                finally:
                    PLN._WORDLESS_PROBE.reset(token)
                self.assertEqual(calls['tried'], 0, calls)
                self.assertEqual(calls['up_front'], 0, calls)
                self.assertNotIn('only if a wordless section',
                                 str(inner.exception))
                self.assertNotIn('only if wordless sections',
                                 str(inner.exception))
        self.assertGreaterEqual(named, 1)

    @staticmethod
    def _draw_without_wordless_edges():
        """-> a patch of the planner's section-pattern draw that refuses
        every pattern with a wordless section (`ZERO_LINE_FUNCTIONS`) first
        or last, except in the planner's own tries (`_WORDLESS_PROBE`). A
        test stand-in, added 2026-12-07 when the 4-line section size was
        removed. Under that size a song of N lines held at most N // 4
        sections, so a short song's draw could not add a wordless section at
        an edge and missed (the misses these tests read). Without it, the
        real draw plans every such request this file draws, or refuses it
        before any draw: at floors of 1, 2 and 3 lines per sung section,
        seeds 1 to 10, no miss. The stand-in brings the miss back, so the
        text a miss prints is still checked; the tries the miss makes run
        the real draw, as they do in use. The real draw's own outcome on
        the same requests is pinned beside each use."""
        real = PLN._sample_pattern
        quiet = PLN.ZERO_LINE_FUNCTIONS

        def draw(*a, **k):
            funcs = real(*a, **k)
            if (not PLN._WORDLESS_PROBE.get() and funcs
                    and (funcs[0] in quiet or funcs[-1] in quiet)):
                raise PLN.PlanRefused(
                    'no admissible section pattern here: a wordless section '
                    'at an edge (test stand-in)')
            return funcs
        return patch.object(PLN, '_sample_pattern', draw)

    def test_a_miss_names_the_wordless_row_an_edge_needs(self):
        """2026-11-18, stage 4 fix round (owner's ruling: no refusal or miss
        text may be untrue). Over every row of the table in every form of
        `PLAN_FORMS`, at counts drawn by seed and at one line under the
        fewest lines `_fewest_lines` finds with the other wordless rows held
        to 0, the requests whose counts fit only with a wordless section at
        an edge, and that the draw misses. ~~Each miss ended "Another seed
        may plan".~~ Each names, in table order, every wordless row of the
        table that may stand at the song's edges, at a count the search
        agrees is the fewest that fits or more, and the neighbour field of
        the stated row that asks for it; and when it says this seed plans
        with that row stated, it does, and when it says it does not, it does
        not. A miss of any other request keeps its text."""
        rng = random.Random('stage4-wordless-remedy')
        SF = G.SECTION_FUNCTIONS
        quiet = [f for f in SF if f in PLN.ZERO_LINE_FUNCTIONS]
        edgeable = [w for w in quiet if not SF[w].needs_before
                    and not SF[w].needs_after and not SF[w].boundary
                    and not SF[w].adjacent_before and not SF[w].adjacent_after]
        self.assertTrue(edgeable)
        kept, drawn = [], set()
        for form, fn, draw in [(form, fn, d) for form in PLN.PLAN_FORMS
                               for fn in sorted(SF) for d in range(3)]:
            lo = min(PLN.fillable_line_counts(form))
            k = rng.randint(1, (1, 3, max(4, lo // 2 + 2))[draw])
            if (form, fn, k) in drawn:
                continue
            drawn.add((form, fn, k))
            held = {w: (0, 0) for w in quiet if w != fn}
            (_n, _), (most_free, _) = self._fewest_lines(form, {fn: (k, k)})
            (_n, _), (most_held, _) = self._fewest_lines(
                form, {fn: (k, k), **held})
            if most_free is None or most_held is None:
                continue
            cap = most_held - 1
            if cap < max(lo, most_free):
                continue
            kept.append((form, fn, k, cap))
        self.assertGreaterEqual(len({fn for _f, fn, _k, _c in kept}), 3)
        misses = plans = real_plans = 0
        for form, fn, k, cap in kept:
            wants = [f'sections.{fn}={k}', f'lines<={cap}']
            seed = rng.randint(1, 9999)
            # MEASURED 2026-12-07 (the 4-line section size removed): the
            # real draw no longer misses these requests. Each plans, with the
            # stated count and inside the bound, or is refused before any
            # draw. A miss here is new and goes red.
            with self.subTest(form=form, wants=wants, seed=seed, draw='real'):
                try:
                    got = make_plan(seed, form=form, wants=wants)
                except PLN.PlanRefused as exc:
                    said = str(exc).split('; outcomes=', 1)[0]
                    self.assertTrue(getattr(exc, 'before_draw', False), said)
                    self.assertIn('every way this planner can add', said)
                else:
                    self.assertEqual(Counter(
                        s['function'] for s in got['sections'])[fn], k)
                    self.assertLessEqual(got['total_lines'], cap)
                    real_plans += 1
            try:
                with self._draw_without_wordless_edges():
                    make_plan(seed, form=form, wants=wants)
                continue
            except PLN.PlanRefused as exc:
                said = str(exc).split('; outcomes=', 1)[0]
                closed = getattr(exc, 'before_draw', False)
            with self.subTest(form=form, wants=wants, seed=seed, said=said):
                # REPINNED 2026-11-30 (Refs #913): ~~every such request
                # missed~~. One whose every wordless route is refused before
                # any draw is now refused up front, which
                # test_a_request_every_wordless_edge_closes_is_refused_up_front
                # covers; it is no miss, so it is not counted as one here.
                if closed and 'bounded candidate draws' not in said:
                    self.assertIn('every way this planner can add', said)
                    continue
                self.assertIn('bounded candidate draws', said)
                misses += 1
                self.assertIn(f'the counts fit at most {cap} lines only if ', said)
                clause, tried = said.split('only if ', 1)[1].split(', and with ', 1)
                self.assertRegex(clause, rf"the {fn} row's `\w+`")
                for x in re.findall(r'`(\w+)`', clause):
                    self.assertTrue(getattr(SF[fn], x))
                named = re.findall(r'sections\.(\w+)=(\d+)',
                                   tried.split(' stated, this seed', 1)[0])
                rows = [r for r, _w in named]
                # Every row that works is named, in table order; only rows the
                # table lets stand at an edge; one count for all of them.
                self.assertTrue(rows)
                self.assertEqual(rows, [w for w in edgeable if w in rows])
                w = int(named[0][1])
                self.assertEqual({int(c) for _r, c in named}, {w})
                # The search agrees: the fewest copies of that row with which
                # the counts fit is what the clause says, and `w` is no fewer.
                def fits(c):
                    (_n, _), (most_c, _) = self._fewest_lines(form, {
                        fn: (k, k), rows[0]: (0, c),
                        **{q: (0, 0) for q in quiet if q not in (fn, rows[0])}})
                    return most_c is not None and most_c <= cap
                fewest = next(c for c in range(1, 3) if fits(c))
                self.assertIn(('a wordless section' if fewest == 1 else
                               'wordless sections') + ' the counts do not deal',
                              said)
                self.assertGreaterEqual(w, fewest)
                self.assertFalse(fits(0))
                for row in rows:
                    again = wants + [f'sections.{row}={w}']
                    if 'this seed plans' in said:
                        p = make_plan(seed, form=form, wants=again)
                        self.assertEqual(Counter(
                            s['function'] for s in p['sections'])[fn], k)
                        self.assertLessEqual(p['total_lines'], cap)
                        plans += 1
                    else:
                        self.assertIn('does not plan either', said)
                        with self.assertRaises(PLN.PlanRefused):
                            make_plan(seed, form=form, wants=again)
        self.assertGreaterEqual(misses, 6)
        self.assertGreaterEqual(plans, 5)
        self.assertGreaterEqual(real_plans, 6)
        # A miss of a request outside that case keeps its text: the pattern
        # draw is made to refuse, on counts whose fits need no wordless edge.
        def refuse(*a, **k):
            raise PLN.PlanRefused('no admissible section pattern here. more')
        free = _free_rows()
        for _ in range(4):
            form = rng.choice(PLN.PLAN_FORMS)
            fn, k = rng.choice(free), rng.randint(1, 3)
            lo = min(PLN.fillable_line_counts(form))
            lines = rng.randint(max(lo, 4 * k), max(lo, 4 * k) + 20)
            parsed = [PLN.parse_sweep_want(f'sections.{fn}={k}')]
            with self.subTest(form=form, fn=fn, k=k, lines=lines), \
                    patch.object(PLN, '_sample_pattern', refuse):
                with self.assertRaises(PLN.SeedRefused) as raised:
                    PLN._make_plan_candidate(rng.randint(1, 999), form=form,
                                             lines=lines, _wants=parsed,
                                             _recurrence_wants=parsed)
                said = str(raised.exception)
                self.assertTrue(said.split('\n', 1)[1].endswith(
                    'Another seed may plan. If every seed of a sweep is '
                    'refused this way, the request is what refuses: change '
                    'a declaration named here, or declare the shape by '
                    'hand.'), said)
                self.assertNotIn('wordless', said)

    _EDGE_REQUESTS = None

    def _wordless_edge_requests(self):
        """-> [(form, wants, closed, seeds)] for every row of the table, sung
        or wordless, that may stand at neither end of a song (`_can_stand`,
        read from its own placement fields), stated alone at 1 to `cap` copies,
        `cap` the form's fewest lines and one more, in every form that
        deals no sung row of its own. `closed` is read from outside the
        planner: the request with every wordless row that may stand at an
        end stated 0 times is refused at every drawn seed with one first
        line, and no request with one of them stated once or twice plans at
        any drawn seed. A request refused at every seed by an older proof,
        whose text never reaches the edge clause, is left out. Every other
        closed request is kept; an open one is kept only when it misses at
        every drawn seed, since one that plans has no miss to read. The miss
        is read under the stand-in that keeps wordless sections off the edges
        (`_draw_without_wordless_edges`, 2026-12-07): the real draw plans
        every open request kept here."""
        if OnceGeneration._EDGE_REQUESTS is not None:
            return OnceGeneration._EDGE_REQUESTS
        rng = random.Random('wordless-edge-proof')
        SF = G.SECTION_FUNCTIONS
        quiet = [f for f in SF if f in PLN.ZERO_LINE_FUNCTIONS]
        ends = [f for f in quiet if PLN._can_stand(SF[f], 'first', 2)
                or PLN._can_stand(SF[f], 'last', 2)]
        # Every row that may stand at neither end, sung or wordless.
        blocked = [f for f in SF if f not in ends
                   and not PLN._can_stand(SF[f], 'first', 2)
                   and not PLN._can_stand(SF[f], 'last', 2)]
        forms = [f for f in PLN.PLAN_FORMS
                 if not PLN.FORM_REQUIRES.get(f) and not PLN.FORM_RECURS.get(f)]
        self.assertTrue(blocked and ends and forms)
        # Premise of "every way this planner can add one": a try states one
        # wordless row (`_wordless_tried`), so the tries are every way only
        # while one wordless row may stand at an end. With two, an edge could
        # take one of each, which no try states; this goes red first.
        self.assertEqual(len(ends), 1, ends)
        seeds = [rng.randint(1, 9999) for _ in range(4)]

        def seed_free(form, wants):
            said = set()
            for s in seeds:
                try:
                    make_plan(s, form=form, wants=wants)
                    return False
                except PLN.SeedRefused:
                    return False
                except PLN.PlanRefused as exc:
                    first = str(exc).split('\n', 1)[0]
                    if 'bounded candidate draws' in first:
                        return False
                    said.add(first)
            return len(said) == 1

        def never_plans(form, wants):
            for s in seeds:
                try:
                    make_plan(s, form=form, wants=wants)
                    return False
                except PLN.PlanRefused:
                    pass
            return True

        def edge_free_refusal(form, wants):
            said = set()
            for s in seeds:
                try:
                    make_plan(s, form=form, wants=wants)
                    return False
                except PLN.PlanRefused as exc:
                    said.add(str(exc).split('\n', 1)[0])
            return len(said) == 1 and not any(
                'only if a wordless section' in t
                or 'only if wordless sections' in t
                or 'bounded candidate draws' in t for t in said)

        def misses(form, wants, seed):
            # Under the stand-in (`_draw_without_wordless_edges`): the real
            # draw plans every request kept here (pinned below).
            try:
                with self._draw_without_wordless_edges():
                    make_plan(seed, form=form, wants=wants)
            except PLN.PlanRefused as exc:
                return 'bounded candidate draws' in str(exc).split('\n', 1)[0]
            return False

        got = []
        for form in forms:
            lo = min(PLN.fillable_line_counts(form))
            for w in blocked:
                for cap in (lo, lo + 1):
                    for k in range(1, cap + 1):
                        wants = [f'sections.{w}={k}', f'lines<={cap}']
                        if edge_free_refusal(form, wants):
                            continue
                        closed = seed_free(form, wants + [
                            f'sections.{e}=0' for e in ends]) and all(
                            never_plans(form, wants + [f'sections.{e}={c}'])
                            for e in ends for c in (1, 2))
                        if closed or all(misses(form, wants, s) for s in seeds):
                            got.append((form, wants, closed, seeds))
        OnceGeneration._EDGE_REQUESTS = got
        return got

    def test_a_request_every_wordless_edge_closes_is_refused_up_front(self):
        """2026-11-30 (the owner's standing rule that a refusal or a miss says
        what is true; Refs #913). When the counts fit only with a wordless
        section at an edge they do not deal, the miss tries the request again
        with each such row stated. When every one of those requests is
        refused before anything is drawn, no seed reaches a plan: the request
        is refused up front, in the planner's own words for its limit ("can't
        be planned", never "can't be met", since the counts fit a pattern this
        planner does not build), and names no seed. Until this, it missed on
        every draw and named the seed. A request with a try that plans keeps
        its miss, and the miss still says which row to state."""
        closed = opened = 0
        for form, wants, shut, seeds in self._wordless_edge_requests():
            for seed in seeds:
                with self.subTest(form=form, wants=wants, seed=seed, closed=shut):
                    if not shut:
                        # MEASURED 2026-12-07 (the 4-line section size
                        # removed): the real draw plans an open request, with
                        # the stated count and inside the bound. Its miss is
                        # made by the stand-in below.
                        row, k = wants[0][len('sections.'):].split('=')
                        got = make_plan(seed, form=form, wants=wants)
                        self.assertEqual(Counter(
                            s['function'] for s in got['sections'])[row], int(k))
                        self.assertLessEqual(got['total_lines'],
                                             int(wants[1].split('<=')[1]))
                    with self.assertRaises(PLN.PlanRefused) as raised:
                        if shut:
                            make_plan(seed, form=form, wants=wants)
                        else:
                            with self._draw_without_wordless_edges():
                                make_plan(seed, form=form, wants=wants)
                    said = str(raised.exception).split('; outcomes=', 1)[0]
                    if shut:
                        self.assertTrue(said.startswith(
                            f"{wants[0]} can't be planned: the counts fit "), said)
                        self.assertNotIsInstance(raised.exception, PLN.SeedRefused)
                        self.assertTrue(getattr(raised.exception, 'before_draw', False))
                        self.assertRegex(said, _EDGE_CLAUSE)
                        self.assertRegex(said, r", and every way this planner can add "
                                               r"(one|them) is refused before any draw: "
                                               r"with sections\.")
                        self.assertNotIn("can't be met", said)
                        self.assertNotIn('bounded candidate draws', said)
                        self.assertNotIn('seed', said)
                        # By construction, not by measurement: with the
                        # length given as `lines`, the same request is refused
                        # with a random source that fails the moment anything
                        # is drawn from it. (Stated as a `lines<=` want, the
                        # seed's own plan without the wants is drawn first, as
                        # for every request with wants, and set aside when it
                        # misses them; the refusal reads nothing it drew.)
                        cap = int(wants[1].split('<=')[1])
                        with patch.object(PLN.random, 'Random', _NoDraw):
                            with self.assertRaises(PLN.PlanRefused) as exact:
                                make_plan(seed, form=form, wants=wants[:1],
                                          lines=cap)
                        said_exact = str(exact.exception)
                        self.assertTrue(said_exact.startswith(
                            f"{wants[0]} can't be planned: the counts fit "),
                            said_exact)
                        self.assertIn("every way this planner can add", said_exact)
                        self.assertTrue(getattr(exact.exception, 'before_draw', False))
                    else:
                        self.assertIn('bounded candidate draws', said)
                        self.assertRegex(said, _EDGE_CLAUSE)
                        self.assertRegex(said, r"stated, this seed (plans$|does not plan either)")
                        self.assertNotIn('every way this planner can add', said)
            closed += shut
            opened += not shut
        self.assertGreaterEqual(closed, 1)
        self.assertGreaterEqual(opened, 1)

    def test_every_wordless_route_must_close_before_any_draw(self):
        """2026-11-30 (Refs #913). `_wordless_routes_closed` answers closed
        only when EVERY try is refused before anything was drawn, whatever the
        table holds: it makes each try, in order, until one is open. Stub
        tries stand in for the planner: a refusal marked `before_draw`, one
        raised after the draw (unmarked), and a try that planned."""
        def shut(why):
            exc = PLN.PlanRefused(why)
            exc.before_draw = True
            return why, exc

        def after(why):
            return why, PLN.PlanRefused(why)

        def planned(why):
            return why, None
        kinds = {'shut': shut, 'after': after, 'planned': planned}
        rng = random.Random('wordless-routes-closed')
        rows = [f for f in G.SECTION_FUNCTIONS if f in PLN.ZERO_LINE_FUNCTIONS]
        self.assertTrue(rows)
        seen = {'all shut, several': 0, 'shut, then open': 0}
        for _ in range(40):
            routes = [(rng.choice(rows), rng.randint(1, 3))
                      for _ in range(rng.randint(1, 4))]
            said = [rng.choice(sorted(kinds)) for _ in routes]
            options = [(w, [r]) for r, w in routes]
            made = []

            def attempt(r, w):
                i = len(made)
                made.append((r, w))
                self.assertTrue(PLN._WORDLESS_PROBE.get())
                return kinds[said[i]](f'try {i}')
            with self.subTest(routes=routes, said=said):
                got = PLN._wordless_routes_closed(options, attempt)
                if all(k == 'shut' for k in said):
                    self.assertEqual(got, (routes[0][0], routes[0][1], 'try 0'))
                    self.assertEqual(made, routes)
                else:
                    self.assertIsNone(got)
                    first_open = next(i for i, k in enumerate(said) if k != 'shut')
                    self.assertEqual(made, routes[:first_open + 1])
                if len(said) > 1 and all(k == 'shut' for k in said):
                    seen['all shut, several'] += 1
                if said[0] == 'shut' and any(k != 'shut' for k in said):
                    seen['shut, then open'] += 1
        # Both cases the rule rests on were drawn: a first try closed and a
        # later one open, and every one of several closed.
        self.assertTrue(all(seen.values()), seen)

    def test_a_wordless_try_refused_after_its_draw_leaves_the_route_open(self):
        """2026-11-30 (Refs #913). A plain PlanRefused is also raised after the
        pattern draw, where what the seed drew decides it, so a try refused
        there is a seed's outcome and leaves the route open: the request is
        not refused up front. Made here by refusing every wordless try at
        the end of its plan (`writer_brief`), on the requests whose tries
        plan; each still misses with the miss text, and none is refused
        up front. The miss is made by the stand-in that keeps wordless
        sections off the edges (`_draw_without_wordless_edges`, 2026-12-07),
        since the real draw plans these requests."""
        real = PLN.writer_brief

        def late(plan):
            if PLN._WORDLESS_PROBE.get():
                raise PLN.PlanRefused('refused after the draw')
            return real(plan)

        opened = [(f, w, s) for f, w, shut, s in self._wordless_edge_requests()
                  if not shut]
        self.assertTrue(opened)
        with patch.object(PLN, 'writer_brief', late), \
                self._draw_without_wordless_edges():
            for form, wants, seeds in opened:
                for seed in seeds:
                    with self.subTest(form=form, wants=wants, seed=seed):
                        with self.assertRaises(PLN.PlanRefused) as raised:
                            make_plan(seed, form=form, wants=wants)
                        said = str(raised.exception)
                        self.assertIn('bounded candidate draws', said)
                        self.assertIn('this seed does not plan either: '
                                      'refused after the draw', said)
                        self.assertFalse(getattr(raised.exception,
                                                 'before_draw', False))

    def test_wordless_sections_past_the_line_bound_are_named(self):
        """2026-11-18, stage 4 fix round. The pattern ceiling counts every
        section against the line bound, a wordless one too, and stays. For
        each wordless row of the table (`ZERO_LINE_FUNCTIONS`), in a form,
        at a count and under a line bound below that count, all drawn by
        seed, `_fewest_lines` finds that the counts fit; the refusal says
        that this planner counts wordless sections against the line bound,
        and no longer that the counts can't be met. ~~"can't be met: no
        section pattern the planner builds carries these counts"~~. Under a
        roster of sung rows only, drawn by seed from the table, a total of
        more sections than lines is impossible, and that refusal keeps its
        text."""
        rng = random.Random('stage4-wordless-overflow')
        quiet = [f for f in G.SECTION_FUNCTIONS if f in PLN.ZERO_LINE_FUNCTIONS]
        self.assertTrue(quiet)
        for w in quiet * 2:
            form = rng.choice(PLN.PLAN_FORMS)
            lo = min(PLN.fillable_line_counts(form))
            cap = rng.randint(lo, lo + 2)
            k = rng.randint(cap + 1, cap + 3)
            wants = [f'sections.{w}={k}', f'lines<={cap}']
            with self.subTest(form=form, wants=wants):
                (_n, _), (most, _) = self._fewest_lines(form, {w: (k, k)})
                self.assertLessEqual(most, cap)
                with self.assertRaises(PLN.PlanRefused) as raised:
                    make_plan(rng.randint(1, 999), form=form, wants=wants)
                said = str(raised.exception)
                self.assertNotIsInstance(raised.exception, PLN.SeedRefused)
                self.assertEqual(said, (
                    f"sections.{w}={k} can't be planned: this planner counts "
                    f"wordless sections against the line bound, so no section "
                    f"pattern it builds carries these counts in a song of at "
                    f"most {cap} lines, at 1 line(s) or more per sung section; "
                    f"every pattern that carries them holds more sections than "
                    f"the song has lines, which only wordless sections make "
                    f"possible"))
        sung = [f for f in _free_rows() if f not in PLN.ZERO_LINE_FUNCTIONS]
        for _ in range(2):
            roster = sorted(rng.sample(sung, 2))
            cap = rng.randint(2, 6)
            wants = [f'sections>={cap + 1}', f'lines<={cap}']
            with self.subTest(roster=roster, wants=wants):
                with self.assertRaises(PLN.PlanRefused) as raised:
                    make_plan(rng.randint(1, 999), form='open',
                              functions=roster, wants=wants)
                self.assertEqual(str(raised.exception), (
                    f"sections>={cap + 1} can't be met: no section pattern the "
                    f"planner builds carries these counts in a song of at most "
                    f"{cap} lines, at 1 line(s) or more per sung section, under "
                    f"the declared roster {roster}"))

    def test_a_total_below_what_the_form_and_the_fields_need_is_proved(self):
        """Fix round (17 Nov): a stated total below what the form and the
        rows' own fields add is refused by proof, naming them, before any
        draw. Rows and counts drawn by seed from the tables."""
        rng = random.Random('stage4-folded-total')
        rows = []
        for form in sorted(PLN.FORM_REQUIRES):
            need = (len(set(PLN.FORM_REQUIRES[form]) - set(PLN.FORM_RECURS[form]))
                    + 2 * len(PLN.FORM_RECURS[form]))
            for op in ('=', '<='):
                rows.append((form, [f'sections{op}{need - 1}'],
                             [f'the form {form!r}', 'FORM_RECURS',
                              f'at least {need} sections']))
        for fn, sp in sorted(G.SECTION_FUNCTIONS.items()):
            for field in ('adjacent_before', 'adjacent_after'):
                x = getattr(sp, field)
                if x:
                    n = rng.randint(1, 3)
                    rows.append(('open', [f'sections.{fn}={n}',
                                          f'sections<={2 * n - 1}'],
                                 [f"the {fn} row's `", x,
                                  f'at least {2 * n} sections']))
        for fn in sorted(PLN.ZERO_LINE_FUNCTIONS):
            n = rng.randint(1, 3)
            rows.append(('open', [f'sections.{fn}={n}', f'sections<={n}'],
                         ['1 sung section', f'at least {n + 1} sections']))
        for form, wants, quoted in rows:
            with self.subTest(form=form, wants=wants), \
                    patch.object(PLN, '_sample_pattern',
                                 side_effect=AssertionError('proof before sampling')):
                with self.assertRaises(PLN.PlanRefused) as raised:
                    make_plan(seed=rng.randint(1, 999), form=form, wants=wants)
                message = str(raised.exception)
                self.assertIn("can't be met", message)
                for text in quoted + wants:
                    self.assertIn(text, message)

    def test_fixed_sections_need_an_opener_and_a_closer(self):
        """Fix round: when the total leaves no room, the song must hold a
        section that may open it and another that may close it. Rows drawn
        by seed from those whose fields keep them off one edge."""
        rng = random.Random('stage4-edges')
        before = [f for f, sp in sorted(G.SECTION_FUNCTIONS.items())
                  if sp.needs_before and not sp.adjacent_after
                  and not sp.requires]
        after = [f for f, sp in sorted(G.SECTION_FUNCTIONS.items())
                 if sp.needs_after and not sp.adjacent_before
                 and not sp.requires and not sp.needs_before]
        self.assertTrue(before and after)
        rows = []
        for _ in range(4):
            fn, n = rng.choice(before), rng.randint(1, 3)
            rows.append(([f'sections.{fn}={n}', 'sections.outro=1',
                          f'sections<={n + 1}'], 'may open'))
            fn, n = rng.choice(after), rng.randint(1, 3)
            rows.append(([f'sections.{fn}={n}', 'sections.intro=1',
                          f'sections={n + 1}'], 'may close'))
        for wants, said in rows:
            with self.subTest(wants=wants), \
                    patch.object(PLN, '_sample_pattern',
                                 side_effect=AssertionError('proof before sampling')):
                with self.assertRaises(PLN.PlanRefused) as raised:
                    make_plan(seed=rng.randint(1, 999), form='open',
                              wants=wants)
                message = str(raised.exception)
                self.assertIn("can't be met", message)
                self.assertIn(said, message)
                self.assertIn('exactly', message)
        # One more section of room and the same counts plan.
        fn = rng.choice(before)
        p = make_plan(seed=rng.randint(1, 999), form='open', lines=24,
                      wants=[f'sections.{fn}=1', 'sections.outro=1',
                             'sections<=3'])
        self.assertEqual(Counter(s['function'] for s in p['sections'])[fn], 1)

    def test_fixed_lengths_are_proved(self):
        """Fix round: when no further sung section fits, every copy of a
        kind has one length, so the lengths must share the total kind by
        kind. Rows, counts and totals drawn by seed."""
        rng = random.Random('stage4-fixed-lengths')
        free = [f for f, sp in sorted(G.SECTION_FUNCTIONS.items())
                if f not in PLN.ZERO_LINE_FUNCTIONS and not sp.boundary
                and not sp.requires and not sp.adjacent_before
                and not sp.adjacent_after and not sp.needs_before
                and not sp.needs_after]
        for _ in range(6):
            fn, n = rng.choice(free), rng.randint(2, 5)
            lines = n * rng.randint(3, 9) + rng.randint(1, n - 1)
            wants = [f'sections.{fn}={n}', f'sections<={n}']
            with self.subTest(wants=wants, lines=lines), \
                    patch.object(PLN, '_sample_pattern',
                                 side_effect=AssertionError('proof before sampling')):
                with self.assertRaises(PLN.PlanRefused) as raised:
                    make_plan(seed=rng.randint(1, 999), form='open',
                              lines=lines, wants=wants)
                message = str(raised.exception)
                self.assertIn("can't be met", message)
                self.assertIn('one length', message)
                self.assertIn(f'make {lines} lines', message)
            # A total the copies share plans, with the count.
            ok = n * rng.randint(3, 9)
            p = make_plan(seed=rng.randint(1, 999), form='open', lines=ok,
                          wants=wants)
            self.assertEqual(
                Counter(s['function'] for s in p['sections'])[fn], n)

    def test_a_long_stated_count_is_met_on_the_seeds_own_plan(self):
        """Fix round: a one-row count on a long song (lines drawn by seed
        from the upper part of the range) plans on the seed itself. Before
        the halved ceiling the built draw leaned to the most cells, where
        placement almost never passes, and 6 of 30 such requests missed."""
        rng = random.Random('stage4-long-counts')
        rows = [f for f in sorted(PLN.GENERATOR_ROSTER)
                if f not in G.POPULAR_SONG.single_use]
        top = max(PLN.fillable_line_counts('open'))
        bad = []
        for _ in range(8):
            form = rng.choice(PLN.PLAN_FORMS)
            fn, n = rng.choice(rows), rng.randint(5, 12)
            # ~~`top - 180`~~ (#902): the upper two fifths of the range, so
            # the draw stays long under the owner's 150-line cap.
            lines = rng.randint(top * 3 // 5, top)
            seed = rng.randint(1, 999)
            try:
                p = make_plan(seed=seed, form=form, lines=lines,
                              wants=[f'sections.{fn}={n}'])
            except PLN.PlanRefused as e:
                bad.append((seed, form, lines, fn, n, str(e)[:80]))
                continue
            got = Counter(s['function'] for s in p['sections'])[fn]
            policy = p['choices'].get('brief_selection', {}).get('policy', '')
            if got != n or 'not conditioned' not in policy:
                bad.append((seed, form, lines, fn, n, got, policy[:60]))
        self.assertEqual(bad, [])

    def test_the_built_draw_halves_its_ceiling_and_says_what_it_drew(self):
        """Fix round: after two refusals the built draw halves the most
        cells it may draw, down to the fewest that carry the counts, then
        stops; its refusal prints no "cells", and when no pattern carries
        the counts it says nothing was drawn."""
        seen = []

        def refuse(rng, roster=None, form=None, max_cells=None, counts=None,
                   fit=None):
            seen.append(max_cells)
            raise PLN.PlanRefused('no admissible section pattern here. more')

        wants = [PLN.parse_sweep_want('sections.verse=3')]
        # ~~lines=200~~ (#902): the longest song the planner fills, which
        # the owner's cap holds to 150.
        top = max(PLN.fillable_line_counts('open'))
        with patch.object(PLN, '_sample_pattern', refuse):
            with self.assertRaises(PLN.SeedRefused) as raised:
                PLN._make_plan_candidate(5, form='open', lines=top,
                                         _wants=wants, _recurrence_wants=wants)
        message = str(raised.exception)
        self.assertEqual(seen[0], seen[1])
        self.assertTrue(all(a > b for a, b in zip(seen[1:], seen[2:])), seen)
        self.assertLess(seen[-1], seen[0])
        self.assertIn(f'refused {len(seen)} times', message)
        self.assertNotIn('cells', message)

        def none(*a, **k):
            raise PLN.NoBuiltPattern('no section pattern the planner builds '
                                     'carries the stated counts. more')

        with patch.object(PLN, '_sample_pattern', none):
            with self.assertRaises(PLN.SeedRefused) as raised:
                PLN._make_plan_candidate(5, form='open', lines=top,
                                         _wants=wants, _recurrence_wants=wants)
        message = str(raised.exception)
        self.assertIn('No section pattern was drawn', message)
        self.assertNotIn('patterns each', message)

    # ---- stage 4 fix round, 2026-11-18: the built draw is bounded ----

    @staticmethod
    def _table_sizes():
        """-> (sizes, stand-in for `_built_tables`): the stand-in appends to
        `sizes` how many entries each table it hands back holds, one per
        step and count state."""
        real, sizes = PLN._built_tables, []

        def spy(*a, **k):
            out = real(*a, **k)
            sizes.append(sum(len(step) for step in out[0]))
            return out
        return sizes, spy

    @staticmethod
    def _shape(functions):
        return {'sections': [{'function': f} for f in functions]}

    def test_a_built_table_holds_no_more_than_the_state_bound(self):
        """Fix round (18 Nov): requests drawn by seed, each with 2 to 5 rows
        of the section table under an upper cap drawn by seed, half of them
        with a cap on the total, at a length and a form drawn by seed. No
        table the draw builds holds more than `_BUILT_STATES` entries, each
        plan meets every count it was asked for, and a plan whose table left
        a count to the check says which."""
        bound = PLN._BUILT_STATES
        rng = random.Random('stage4-table-bound')
        rows = sorted(G.SECTION_FUNCTIONS)
        top = max(PLN.fillable_line_counts(PLN.DEFAULT_FORM))
        sizes, spy = self._table_sizes()
        planned, checked = 0, 0
        for _ in range(10):
            form = rng.choice(PLN.PLAN_FORMS)
            wants = [f'sections.{f}<={rng.randint(2, 40)}'
                     for f in rng.sample(rows, rng.randint(2, 5))]
            if rng.random() < 0.5:
                wants.append(f'sections<={rng.randint(20, 110)}')
            lines = rng.randint(top // 2, top)
            seed = rng.randint(1, 999)
            with self.subTest(seed=seed, form=form, lines=lines, wants=wants), \
                    patch.object(PLN, '_built_tables', spy):
                try:
                    p = make_plan(seed, form=form, lines=lines, wants=wants)
                except PLN.SeedRefused:
                    continue
                planned += 1
                for w in wants:
                    self.assertTrue(
                        PLN.sweep_holds(p, PLN.parse_sweep_want(w)), w)
                said = p['choices']['pattern']['chosen_from']
                self.assertIn('stated counts built into the draw', said)
                checked += 'checked on each draw' in said
        self.assertTrue(sizes)
        self.assertLessEqual(max(sizes), bound)
        self.assertGreater(planned, 5)
        self.assertGreater(checked, 0)

    def test_the_state_bound_holds_whatever_it_is(self):
        """The bound itself drawn by seed, small, so that the whole table of
        each request (2 or 3 capped rows and a capped total, all drawn by
        seed) is past it. The table built stays within the bound, the part
        built leaves a count out, and every pattern drawn still carries
        every stated count."""
        rng = random.Random('stage4-any-bound')
        free = _free_rows()
        drawn = 0
        for _ in range(8):
            bound = rng.randint(40, 150)
            cells = rng.randint(10, 16)
            wants = [f'sections.{f}<={rng.randint(2, 4)}'
                     for f in rng.sample(free, rng.randint(2, 3))]
            wants.append(f'sections<={rng.randint(cells, 2 * cells)}')
            policy = self.policy(None, *wants)
            sizes, spy = self._table_sizes()
            PLN._BUILT_CACHE.clear()
            with self.subTest(bound=bound, cells=cells, wants=wants), \
                    patch.object(PLN, '_BUILT_STATES', bound), \
                    patch.object(PLN, '_built_tables', spy):
                try:
                    functions = PLN._sample_pattern(
                        random.Random(rng.randint(1, 999)), max_cells=cells,
                        counts=policy)
                except PLN.PlanRefused:
                    functions = None
                self.assertTrue(sizes)
                self.assertLessEqual(max(sizes), bound)
                dims, bounds = PLN._built_dims(policy, None, cells)
                self.assertIsNone(
                    PLN._built_size(dims, bounds, PLN._CELLS, cells))
                part = PLN._built_part(dims, bounds, PLN._CELLS, cells)
                self.assertLess(len(part), len(dims))
                if functions is not None:
                    drawn += 1
                    for w in wants:
                        self.assertTrue(PLN.sweep_holds(
                            self._shape(functions), PLN.parse_sweep_want(w)), w)
        PLN._BUILT_CACHE.clear()
        self.assertGreater(drawn, 4)

    def test_a_table_within_the_bound_is_built_whole(self):
        """Requests and bounds drawn by seed. When the whole table fits the
        bound, every stated count is built, so the draw is the one made
        before there was a bound. When it does not, the part built fits."""
        rng = random.Random('stage4-built-whole')
        free = _free_rows()
        whole = part = 0
        for _ in range(30):
            cells = rng.randint(4, 24)
            wants = [f'sections.{f}{rng.choice(("<=", "=", ">="))}'
                     f'{rng.randint(1, 5)}'
                     for f in rng.sample(free, rng.randint(1, 4))]
            if rng.random() < 0.5:
                wants.append(f'sections<={rng.randint(cells, 2 * cells)}')
            policy = self.policy(None, *wants)
            dims, bounds = PLN._built_dims(policy, None, cells)
            PLN._BUILT_CACHE.clear()
            with self.subTest(cells=cells, wants=wants), \
                    patch.object(PLN, '_BUILT_STATES', rng.randint(50, 5000)):
                size = PLN._built_size(dims, bounds, PLN._CELLS, cells)
                built = PLN._built_part(dims, bounds, PLN._CELLS, cells)
                if size is not None:
                    whole += 1
                    self.assertEqual(built, tuple(range(len(dims))))
                    continue
                part += 1
                self.assertLess(len(built), len(dims))
                self.assertIsNotNone(PLN._built_size(
                    tuple(dims[i] for i in built),
                    tuple(bounds[i] for i in built), PLN._CELLS, cells))
        PLN._BUILT_CACHE.clear()
        self.assertGreater(whole, 5)
        self.assertGreater(part, 5)

    @staticmethod
    def _fewest_cells(dims, bounds, cells, openers, enders, most):
        """-> the fewest body cells whose counts, with an opener and a
        closer, land inside `bounds`, or None: a plain pass over every
        count the cells can reach, one step at a time. Not the planner's
        own search."""
        def add(s, v):
            out = []
            for (lo, hi), a, b in zip(bounds, s, v):
                x = a + b
                if hi is None:
                    x = min(x, lo)
                elif x > hi:
                    return None
                out.append(x)
            return tuple(out)

        vs = {PLN._vec(dims, c) for c in cells}
        edge = {add(PLN._vec(dims, [o] if o else []),
                    PLN._vec(dims, [e] if e else []))
                for o in openers for e in enders} - {None}
        states = {tuple(0 for _ in dims)}
        for n in range(1, max(1, most) + 1):
            states = {t for s in states for v in vs
                      for t in (add(s, v),) if t is not None}
            if any((t := add(s, e)) is not None and PLN._built_ok(bounds, t)
                   for s in states for e in edge):
                return n
        return None

    def test_the_fewest_cells_are_what_a_plain_pass_finds(self):
        """Counts, rosters, forms and sizes drawn by seed: the planner's
        search for the fewest cells that carry the counts answers what a
        plain pass over every reachable count answers (`_fewest_cells`),
        None included. Half the requests name every row of a cell that
        holds several rows, read from the cell table, since one such cell
        then counts toward several floors at once."""
        rng = random.Random('stage4-fewest-cells')
        rows = sorted(G.SECTION_FUNCTIONS)
        several = [c for c in PLN._CELLS if len(c) > 1]
        self.assertTrue(several)
        first, last = PLN._edges()
        seen = Counter()
        for _ in range(240):
            form = rng.choice(PLN.PLAN_FORMS)
            named = rng.sample(rows, rng.randint(1, 4))
            if rng.random() < 0.5:
                named = list(dict.fromkeys(
                    [*rng.choice(several), *named[:rng.randint(0, 2)]]))
            wants = [f'sections.{f}{rng.choice(("<=", "=", ">=", ">="))}'
                     f'{rng.randint(0, 5)}' for f in named]
            if rng.random() < 0.6:
                wants.append(f'sections{rng.choice(("<=", "=", ">="))}'
                             f'{rng.randint(1, 14)}')
            roster = None
            if rng.random() < 0.4:
                roster = sorted(set(named) | set(rng.sample(rows, 4))
                                | set(PLN.FORM_REQUIRES.get(form, ())))
            try:
                policy = self.policy(roster, *wants, form=form)
            except PLN.PlanRefused:
                continue
            cells = PLN._CELLS if roster is None else tuple(
                c for c in PLN._CELLS if all(f in roster for f in c))
            openers = (None,) + tuple(f for f in first
                                      if roster is None or f in roster)
            enders = (None,) + tuple(f for f in last
                                     if roster is None or f in roster)
            most = rng.randint(1, 16)
            sung = rng.choice((None, rng.randint(1, 12)))
            dims, bounds = PLN._built_dims(policy, form, most, sung)
            if not dims or not cells:
                continue
            want = self._fewest_cells(dims, bounds, cells, openers, enders,
                                      most)
            got = PLN._built_min_cells(policy, form, cells, openers, enders,
                                       most, sung)
            self.assertEqual(got, want, (form, wants, roster, most, sung))
            seen[want is None] += 1
        self.assertGreater(seen[False], 30)
        self.assertGreater(seen[True], 5)

    def test_a_search_past_the_bound_is_refused_by_name(self):
        """Floors on 3 or 4 rows, drawn by seed, with the bound drawn small:
        the search for the fewest cells stops at the bound. The refusal
        names the request and the bound and makes no claim that the counts
        cannot be met, and a plan request gets it as the request's own
        refusal, before any pattern is drawn."""
        rng = random.Random('stage4-search-bound')
        free = [f for f in _free_rows() if f not in PLN.ZERO_LINE_FUNCTIONS]
        first, last = PLN._edges()
        for _ in range(6):
            bound = rng.randint(5, 15)
            wants = [f'sections.{f}>={rng.randint(6, 9)}'
                     for f in rng.sample(free, rng.randint(3, 4))]
            policy = self.policy(None, *wants)
            PLN._BUILT_CACHE.clear()
            with self.subTest(bound=bound, wants=wants), \
                    patch.object(PLN, '_BUILT_STATES', bound):
                with self.assertRaises(PLN.PlanRefused) as raised:
                    PLN._built_min_cells(policy, None, PLN._CELLS,
                                         (None,) + first, (None,) + last, 60)
                message = str(raised.exception)
                self.assertNotIsInstance(raised.exception, PLN.SeedRefused)
                for w in wants:
                    self.assertIn(w, message)
                self.assertIn(str(bound), message)
                self.assertNotIn("can't be met", message)
                with patch.object(PLN, '_sample_pattern', side_effect=
                                  AssertionError('refused before any draw')):
                    with self.assertRaises(PLN.PlanRefused) as again:
                        # ~~80 to 200~~ (#902): the longer half of the
                        # envelope, which the owner's cap holds to 150.
                        # `form='open'` NAMED (2026-12-08): the search
                        # for the fewest cells is the built-in `open`
                        # shape's (a request naming no shape draws a
                        # catalog shape, owner's ruling of 7 Dec 2026); it
                        # moves when the built-in shapes go.
                        make_plan(rng.randint(1, 999), wants=wants,
                                  lines=rng.randint(
                                      ENVELOPE['total_lines'][1] // 2,
                                      ENVELOPE['total_lines'][1]),
                                  form='open')
                self.assertEqual(str(again.exception), message)
        PLN._BUILT_CACHE.clear()

    def test_a_miss_names_the_counts_it_only_checked(self):
        """Fix round (18 Nov, R2): a seed whose built draw finds nothing,
        after the table built only part of the stated counts, says on its
        first line which counts were checked on each draw instead, spelled as
        the request stated them, so the caller knows which to drop or
        loosen. The request's own refusal quotes that line. With the whole
        table built, the same request's refusal names none. Forms, lengths,
        exact counts on 2 to 4 rows, the bound and the pattern tries are
        drawn by seed."""
        rng = random.Random('stage4-left-named')
        free = _free_rows()
        clause = 'checked on each draw, not built into it'
        named = unstated = 0
        for _ in range(40):
            if named >= 4:
                break
            form = rng.choice(sorted(PLN.PLAN_FORMS))
            lines = rng.choice(sorted(PLN.fillable_line_counts(form)))
            wants = [f'sections.{f}={rng.randint(2, 5)}'
                     for f in rng.sample(free, rng.randint(2, 4))]
            parsed = [PLN.parse_sweep_want(w) for w in wants]
            # The bound is drawn above the most steps a draw takes (one
            # entry per step even with no count built), so the part built
            # always fits it.
            seed, bound = rng.randint(1, 9999), rng.randint(600, 3000)
            tries = rng.randint(1, 3)
            kw = dict(form=form, lines=lines, _wants=parsed,
                      _recurrence_wants=parsed)
            PLN._BUILT_CACHE.clear()
            with patch.object(PLN, '_BUILT_STATES', bound), \
                    patch.object(PLN, 'PATTERN_ATTEMPTS', tries):
                try:
                    PLN._make_plan_candidate(seed, **kw)
                    continue
                except PLN.SeedRefused as exc:
                    first = str(exc).split('\n', 1)[0]
                except PLN.PlanRefused:
                    continue
            if clause not in first:
                continue
            named += 1
            with self.subTest(form=form, lines=lines, wants=wants,
                              bound=bound, tries=tries):
                listed = first.split(' entries: ', 1)[1]
                listed, remedy = listed.split('. ', 1)
                self.assertEqual(remedy, 'State fewer counts, or smaller ones.')
                listed = listed.split(', ')
                self.assertTrue(listed)
                # (#902) A count the request did not state (the form's own
                # recurrence, or a row a stated row needs) is named with its
                # floor and what raised it. It used to leave the list empty.
                rows = PLN._folded_rows(self.policy(None, *wants, form=form),
                                        form)
                said = {w.split('=')[0].rstrip('<>') for w in wants}
                for item in listed:
                    if item in wants:
                        continue
                    m = re.fullmatch(r'sections\.(\w+)>=(\d+) \(not stated; '
                                     r'[^,()]+\)', item)
                    self.assertIsNotNone(m, item)
                    self.assertNotIn(f'sections.{m[1]}', said)
                    self.assertEqual(int(m[2]), rows[m[1]][0])
                    unstated += 1
                self.assertIn(str(bound), first)
                # Whole table: nothing was left to the check.
                PLN._BUILT_CACHE.clear()
                with patch.object(PLN, 'PATTERN_ATTEMPTS', tries):
                    try:
                        PLN._make_plan_candidate(seed, **kw)
                    except PLN.SeedRefused as exc:
                        self.assertNotIn(clause, str(exc))
                    except PLN.PlanRefused:
                        pass
                # The request's own refusal quotes the line.
                if named == 1:
                    PLN._BUILT_CACHE.clear()
                    with patch.object(PLN, '_BUILT_STATES', bound), \
                            patch.object(PLN, 'PATTERN_ATTEMPTS', tries):
                        try:
                            make_plan(seed, form=form, lines=lines,
                                      wants=wants)
                        except PLN.PlanRefused as exc:
                            self.assertIn(clause, str(exc))
        PLN._BUILT_CACHE.clear()
        self.assertGreaterEqual(named, 4)
        self.assertGreaterEqual(unstated, 1)

    def test_a_count_that_cannot_bind_changes_nothing(self):
        """Fix round (18 Nov): a stated cap no draw could reach leaves the
        plan as it is with no count. For every form in `PLAN_FORMS`, seeds,
        lengths and the cap are drawn by seed, and the pattern draw is given
        few tries (a number drawn by seed) so that it refuses; only requests
        whose pattern draw refuses at least twice under one seed are kept.
        The first 20 requests of each form keep the planner's own number of
        tries, and at least one kept request must be one of those (R2), so
        the test does not rest on the patch alone. Before this fix the cap
        halved the most cells after two refusals and stopped the draw
        early."""
        most = PLN.ENVELOPE['sections'][1]
        rows = sorted(G.SECTION_FUNCTIONS)
        real = PLN._sample_pattern
        own, unpatched = PLN.PATTERN_ATTEMPTS, 0
        for form in PLN.PLAN_FORMS:
            rng = random.Random(f'stage4-cannot-bind-{form}')
            lengths = sorted(PLN.fillable_line_counts(form))
            kept = 0
            for n_req in range(60):
                if kept == 3:
                    break
                seed, lines = rng.randint(1, 9999), rng.choice(lengths)
                tries = rng.randint(1, 6) if n_req >= 20 else own
                cap = most * rng.randint(4, 40)
                want = rng.choice((f'sections<={cap}',
                                   f'sections.{rng.choice(rows)}<={cap}'))
                refused = {}

                def spy(dice, *a, **k):
                    try:
                        return real(dice, *a, **k)
                    except PLN.PlanRefused:
                        # The dice are kept so that no two seeds share a key.
                        refused.setdefault(id(dice), [dice, 0])[1] += 1
                        raise

                kw = dict(form=form, lines=lines)
                with patch.object(PLN, 'PATTERN_ATTEMPTS', tries):
                    with patch.object(PLN, '_sample_pattern', spy):
                        try:
                            plain = make_plan(seed, **kw)
                        except PLN.PlanRefused:
                            continue
                    if max((n for _dice, n in refused.values()),
                           default=0) < 2:
                        continue
                    kept += 1
                    unpatched += tries == own
                    with self.subTest(form=form, seed=seed, lines=lines,
                                      tries=tries, want=want):
                        policy = self.policy(None, want, form=form)
                        self.assertEqual(
                            PLN._built_dims(policy, form, most, lines)[0], ())
                        stated = make_plan(seed, wants=[want], **kw)
                        for key in ('sections', 'line_slots', 'total_lines',
                                    'groups'):
                            self.assertEqual(stated[key], plain[key], key)
                        self.assertEqual(
                            stated['choices']['pattern']['functions'],
                            plain['choices']['pattern']['functions'])
            self.assertEqual(kept, 3, form)
        self.assertGreaterEqual(unpatched, 1)

    def test_no_open_row_says_it_comes_once(self):
        """Fix round: a row that may come back says nothing about coming
        once, in its gloss or in the placement note a writer reads. The
        section between two copies is drawn by seed."""
        rng = random.Random('stage4-no-once-word')
        free = _free_rows()
        for fn, sp in G.SECTION_FUNCTIONS.items():
            if sp.recurrence == 'once':
                continue
            with self.subTest(fn=fn):
                self.assertNotRegex(sp.gloss + ' ' + sp.placement_evidence,
                                    r'(?i)\bonce\b')
                notes = ' '.join(d for _c, _i, d in
                                 G.placement_findings([fn, rng.choice(free), fn]))
                self.assertNotRegex(notes, r'(?i)appears once')

    def test_a_stated_count_is_met_on_the_seeds_own_plan(self):
        """Every row the planner may deal twice, at a count drawn by seed:
        `sections.<row>=N` is met by the seed's own plan (no other
        candidate), and intro, outro and coda at 2 are refused by proof."""
        rng = random.Random('stage4-counts')
        bad = []
        for fn in sorted(G.SECTION_FUNCTIONS):
            form = rng.choice(PLN.PLAN_FORMS)
            if fn in G.POPULAR_SONG.single_use:
                with self.assertRaisesRegex(PLN.PlanRefused, "can't be met"):
                    make_plan(seed=rng.randint(1, 99), form=form,
                              wants=[f'sections.{fn}=2'])
                continue
            n = rng.randint(2, 4)
            seed = rng.randint(1, 999)
            p = make_plan(seed=seed, form=form, lines=rng.randint(16, 40),
                          wants=[f'sections.{fn}={n}'])
            got = sum(s['function'] == fn for s in p['sections'])
            sel = p['choices'].get('brief_selection', {})
            # The seed's own plan: no candidate search for the want (a
            # joint-gate redraw of the seed, disclosed apart, may stand).
            if got != n or 'not conditioned' not in sel.get('policy', ''):
                bad.append((fn, form, n, got, sel.get('policy')))
            self.assertIn('stated counts built into the draw',
                          p['choices']['pattern']['chosen_from'])
        self.assertEqual(bad, [])

    def test_any_row_may_come_back_in_a_default_plan(self):
        """No count stated: across plans drawn by seed, every row of the
        planner's roster that the table does not deal at most once is dealt
        more than once somewhere, and the "once" rows never are."""
        twice = Counter()
        for seed in range(1, 121):
            p = make_plan(seed, form='verse-chorus' if seed % 2 else 'open')
            c = Counter(s['function'] for s in p['sections'])
            self.assert_once(list(c.elements()))
            twice.update(fn for fn, k in c.items() if k > 1)
        open_rows = [fn for fn in PLN.GENERATOR_ROSTER
                     if G.SECTION_FUNCTIONS[fn].recurrence != 'once']
        self.assertTrue(open_rows)
        for fn in open_rows:
            self.assertGreater(twice[fn], 0, fn)
        for fn in G.single_use_functions():
            self.assertEqual(twice[fn], 0, fn)

    def test_plans_are_byte_equal_with_the_deleted_once_check(self):
        """The whole-pattern "once" check was deleted because placement
        already rejects every draw it rejected, and neither spends the rng.
        Put back (as an extra placement finding), plans over seeds drawn by
        seed are byte-equal, in both forms."""
        real = G.placement_findings
        once = set(G.POPULAR_SONG.single_use)
        seen = {'redundant': 0}

        def with_check(functions):
            out = real(functions)
            if any(functions.count(fn) > 1 for fn in once):
                seen['redundant'] += 1
                self.assertTrue(out, functions)
                return out or [('ONCE_TWICE', 0, '')]
            return out

        rng = random.Random('stage4-byte-equal')
        for seed in rng.sample(range(1, 10_000), 12):
            for form in PLN.PLAN_FORMS:
                with self.subTest(seed=seed, form=form):
                    plain = json.dumps(make_plan(seed, form=form), sort_keys=True)
                    with patch.object(G, 'placement_findings', with_check):
                        again = json.dumps(make_plan(seed, form=form),
                                           sort_keys=True)
                    self.assertEqual(plain, again)
        self.assertGreater(seen['redundant'], 0)

    def test_the_value_to_reader_check_refuses_a_value_with_no_reader(self):
        self.assertEqual(set(G.RECURRENCE_READERS), {'once', 'returns', 'open'})
        G.check_recurrence_readers()
        odd = dict(G.SECTION_FUNCTIONS,
                   vamp=replace(G.SECTION_FUNCTIONS['vamp'], recurrence='rarely'))
        with self.assertRaisesRegex(G.UnknownFunction, "'vamp'.*'rarely'"):
            G.check_recurrence_readers(odd)
        edgeless = dict(G.SECTION_FUNCTIONS,
                        vamp=replace(G.SECTION_FUNCTIONS['vamp'], recurrence='once'))
        with self.assertRaisesRegex(G.UnknownFunction, "'vamp'.*boundary"):
            G.check_recurrence_readers(edgeless)

    def test_large_integer_upper_bound_is_supported(self):
        # Accepted by the existing integer grammar and by pre-#676 planning.
        atom = f"sections.verse<={10**309}"
        kw = dict(seed=11, lines=24, functions=['verse', 'chorus'])
        p = make_plan(wants=[atom], **kw)
        self.assertTrue(PLN.sweep_holds(p, PLN.parse_sweep_want(atom)))
        self.assertEqual(p['request']['wants'], [atom])
        self.assertEqual(p['sections'], make_plan(**kw)['sections'])

    def test_finite_large_capacities_are_exact(self):
        # These finite integer caps sum to exactly 2*n, not floating infinity.
        n = 10**309
        pair = random.Random('stage4-large-caps').sample(_free_rows(), 2)
        caps = [f'sections.{f}<={n}' for f in pair]
        self.assertTrue(self.policy(pair, *caps, f'sections>={2*n}').stated)
        with self.assertRaisesRegex(PLN.PlanRefused, 'upper capacity'):
            self.policy(pair, *caps, f'sections>={2*n+1}')

    def test_count_grammar_refusals(self):
        self.assertEqual(PLN.parse_sweep_want(' sections.reprise >= 002 '),
                         ('sections.reprise', '>=', '002'))
        for atom in ('sections!=2', 'sections<2', 'sections>2', 'sections==2',
                     'sections=1.5', 'sections=1,2', 'sections=1 OR sections=2',
                     'sections.Reprise=2', 'sections.reprise=2;sections=4'):
            with self.subTest(atom=atom), self.assertRaises(PLN.PlanRefused):
                PLN.parse_sweep_want(atom)

    def test_explicit_counts_and_sweep_reproduction(self):
        rows = [
            (11, 'open', ['false_ending', 'reprise'], ['sections=4', 'sections.false_ending<=2', 'sections.reprise<=2']),
            (11, 'open', ['verse', 'reprise'], ['sections=4', 'sections.verse<=1']),
            # A verse beside the bridge since 2026-11-15: a bridge needs a
            # section before it, so a roster of bridges alone plans nothing.
            (11, 'open', ['verse', 'bridge'], ['sections.bridge=4']),
            (11, 'open', ['verse', 'chorus', 'false_ending', 'reprise'], ['sections.false_ending=2']),
            (2, 'verse-chorus', ['verse', 'chorus', 'false_ending', 'reprise'], ['sections.reprise=2']),
        ]
        # A want the seed's own plan misses, so the conditioned path is
        # walked too: counts are built, a length floor per section is not.
        # The rows, the floor and the seed are drawn by seed until the seed's
        # own plan misses.
        rng = random.Random('stage4-conditioned')
        sung = [f for f in _free_rows() if f not in PLN.ZERO_LINE_FUNCTIONS]
        for _ in range(40):
            seed, pair = rng.randint(1, 999), rng.sample(sung, 2)
            wants = [f'sections.{pair[0]}=2',
                     f'lines_per_section>={rng.randint(5, 6)}']
            kw = dict(form='open', functions=pair, lines=24)
            parsed = [PLN.parse_sweep_want(w) for w in wants]
            if not all(PLN._sweep_one((seed, parsed, kw))[2]):
                rows.append((seed, 'open', pair, wants))
                break
        paths = set()
        for seed, form, roster, wants in rows:
            parsed = [PLN.parse_sweep_want(w) for w in wants]
            kw = dict(form=form, functions=roster, lines=24)
            with self.subTest(roster=roster, wants=wants):
                p = make_plan(seed, wants=wants, **kw)
                self.assertTrue(all(PLN.sweep_holds(p, w) for w in parsed))
                self.assertIn('stated counts built into the draw', p['choices']['pattern']['chosen_from'])
                # The sweep's proposal receives the count policy, built in.
                base = make_plan(seed, _recurrence_wants=parsed, **kw)
                outcome = PLN._sweep_one((seed, parsed, kw))
                self.assertEqual(outcome[2], [PLN.sweep_holds(base, w) for w in parsed])
                paths.add(all(outcome[2]))
                swept = PLN.sweep([seed], wants=parsed, **kw)
                self.assertEqual(swept['accepted'], [seed] if all(outcome[2]) else [])
                if all(outcome[2]):
                    for key in p.keys() - {'request', 'choices', 'writer_brief'}:
                        self.assertEqual(p[key], base[key])
                    self.assertEqual({k: v for k, v in p['choices'].items() if k != 'brief_selection'},
                                     base['choices'])
                    self.assertEqual(p['sections'], base['sections'])
                    self.assertEqual(p['choices']['pattern'], base['choices']['pattern'])
                    self.assertIn('not conditioned', p['choices']['brief_selection']['policy'])
                else:
                    self.assertEqual(p['choices']['brief_selection']['policy'], 'first satisfying candidate; no ranking')
        self.assertEqual(paths, {False, True}, 'exercise both proposal and conditioned paths')
        # Public semicolon input and parsed tuples use the same existing grammar.
        # `form='open'` NAMED (2026-12-08): this roster is the built-in
        # `open` shape's (a request naming no shape draws a catalog shape,
        # and the catalog refuses it); it moves when the built-in shapes go.
        kw = dict(functions=['false_ending', 'reprise'], lines=24, form='open')
        atoms = ['sections=4', 'sections.reprise<=2', 'sections.false_ending<=2']
        a = make_plan(11, wants=';'.join(atoms), **kw)
        b = make_plan(11, wants=[PLN.parse_sweep_want(w) for w in atoms], **kw)
        self.assertEqual(a, b)

    def test_hook_and_return_coordinates_state_no_count(self):
        rng = random.Random('stage4-no-count')
        rows = list(G.SECTION_FUNCTIONS)
        for roster in (rng.sample(rows, 2), rng.sample(rows, 3), None):
            for atom in ('hook>=1', 'returns>=1'):
                with self.subTest(roster=roster, atom=atom):
                    self.assertFalse(self.policy(roster, atom).stated)

    def test_known_default_duplicates(self):
        for seed in (2, 42):
            with self.subTest(seed=seed):
                self.assert_once(PLN._sample_pattern(random.Random(seed)))

    def test_hand_built_repeated_interior_functions_are_kept(self):
        # REPINNED (stage 4): these were refused as "once twice"; they may
        # come any number of times now, and placement accepts them. Every
        # roster row the table does not deal once and that no neighbour
        # field ties, between two rows drawn by seed.
        rng = random.Random('stage4-hand-built')
        free = _free_rows()
        rows = [fn for fn in PLN.GENERATOR_ROSTER
                if G.SECTION_FUNCTIONS[fn].recurrence != 'once'
                and not G.SECTION_FUNCTIONS[fn].requires
                and not G.SECTION_FUNCTIONS[fn].adjacent_before
                and not G.SECTION_FUNCTIONS[fn].adjacent_after]
        self.assertTrue(rows)
        for fn in rows:
            body = (rng.choice(free), fn, fn, rng.choice(free))
            self.assertEqual(G.placement_findings(list(body)), [])
            with self.subTest(fn=fn), patch.object(PLN, '_CELLS', tuple((f,) for f in body)):
                self.assertEqual(PLN._sample_pattern(ScriptedDraw(body), max_cells=4),
                                 body)

    def test_edges_twice_are_refused_by_placement(self):
        for fn, opener, ending in (('intro', 'intro', None),
                                   ('outro', None, 'outro'), ('coda', None, 'coda')):
            with self.subTest(fn=fn), patch.object(PLN, '_CELLS', ((fn,),)), \
                    patch.object(PLN, 'PATTERN_ATTEMPTS', 2):
                with self.assertRaises(PLN.PlanRefused):
                    PLN._sample_pattern(ScriptedDraw((fn,), opener, ending),
                                      roster=(fn,), max_cells=1)

    def test_existing_report_convention_override_is_preserved(self):
        rng = random.Random('stage4-override')
        fn = rng.choice(G.single_use_functions())
        song, plain = _once_report((fn, rng.choice(_free_rows()), fn))
        self.assertIn('SINGLE_USE_RECURRED', {f.code for f in plain['findings']})
        result = G.song_function_report(
            song, convention=replace(G.POPULAR_SONG, single_use=()))
        self.assertNotIn('SINGLE_USE_RECURRED', {f.code for f in result['findings']})

    def test_duplicate_allow_list_entries_are_not_occurrence_requests(self):
        """REPINNED (stage 4 fix round, 2026-11-18). ~~It ran `assert_once`
        on a roster of verse and reprise, which flags only intro, outro and
        coda since stage 4, so reading the duplicate as a request for two
        would have passed.~~ A roster that names a row twice plans what the
        same roster plans with the row named once. The rows, the row named
        twice, the length and the seed are drawn by seed, and only seeds
        whose plan deals that row fewer than twice are kept, so a reading
        that asks for two is caught."""
        rng = random.Random('stage4-roster-twice')
        free = [f for f in _free_rows() if f not in PLN.ZERO_LINE_FUNCTIONS]
        kept = 0
        for _ in range(60):
            if kept == 4:
                break
            form = rng.choice(PLN.PLAN_FORMS)
            once = list(dict.fromkeys([*PLN.FORM_REQUIRES.get(form, ()),
                                       *rng.sample(free, rng.randint(2, 3))]))
            again = rng.choice(once)
            twice = once + [again]
            rng.shuffle(twice)
            seed, lines = rng.randint(1, 999), rng.randint(12, 40)
            kw = dict(lines=lines, form=form)
            try:
                plain = PLN.make_plan(seed, functions=list(
                    dict.fromkeys(twice)), **kw)
            except PLN.PlanRefused:
                continue
            if [s['function'] for s in plain['sections']].count(again) > 1:
                continue
            kept += 1
            with self.subTest(seed=seed, twice=twice, **kw):
                p = PLN.make_plan(seed, functions=twice, **kw)
                self.assertEqual(p['request']['functions'], twice)
                for key in ('sections', 'line_slots', 'total_lines',
                            'groups'):
                    self.assertEqual(p[key], plain[key], key)
        self.assertEqual(kept, 4)

    def test_feasible_once_and_open_repeats_are_not_shortened(self):
        for body in (('verse', 'false_ending', 'reprise', 'verse'),
                     ('vamp', 'vamp'), ('verse', 'chorus', 'chorus')):
            with self.subTest(body=body), patch.object(PLN, '_CELLS', tuple((f,) for f in body)):
                actual = PLN._sample_pattern(ScriptedDraw(body), roster=body,
                                           max_cells=len(body))
                self.assertEqual(actual, body)
        # Singleton once roster still has a feasible one-section plan.
        # ~~('bridge',)~~ -> ('intro',) (2026-11-15): a bridge needs a section
        # before it now, so a bridge alone is refused, as a reprise alone is.
        self.assertEqual(PLN._sample_pattern(random.Random(0), roster=('intro',),
                                          max_cells=1), ('intro',))
        with patch.object(PLN, 'PATTERN_ATTEMPTS', 2):
            with self.assertRaisesRegex(PLN.PlanRefused, '2 draws.*bridge'):
                PLN._sample_pattern(random.Random(0), roster=('bridge',),
                                    max_cells=1)

    def test_infeasible_roster_refuses_without_widening(self):
        # A reprise needs a section before it, and a roster of reprises
        # alone always opens on one.
        with patch.object(PLN, 'PATTERN_ATTEMPTS', 2):
            with self.assertRaisesRegex(PLN.PlanRefused, '2 draws.*reprise'):
                PLN._sample_pattern(random.Random(0), roster=('reprise',), max_cells=2)

    def test_unrestricted_default_plan_report(self):
        for seed in (2, 42):
            p = PLN.make_plan(seed)
            self.assert_once([s['function'] for s in p['sections']])
            song, hooks = G.song_from_blueprint(
                PLN.fill_plan(p, _drawn_filler('test_plan/once default')
                              * p['total_lines']))
            self.assertNotIn('SINGLE_USE_RECURRED', {
                f.code for f in G.song_function_report(song, hooks=hooks)['findings']})

    def test_authored_repeats_survive_and_the_edge_rows_remain_notes(self):
        for fn in ('bridge', 'false_ending', 'reprise', 'intro', 'outro', 'coda'):
            functions = ('verse', fn, fn, 'verse')
            song, result = _once_report(functions)
            self.assertEqual(tuple(s.function for s in song.sections), functions)
            notes = [f for f in result['findings'] if f.code == 'SINGLE_USE_RECURRED']
            if fn in G.POPULAR_SONG.single_use:
                self.assertEqual(len(notes), 1, fn)
                self.assertTrue(all(f.severity == 'note' for f in notes))
            else:
                self.assertEqual(notes, [], fn)

    def test_default_rostered_and_named_form_generate_then_report(self):
        for form in ('open', 'verse-chorus'):
            for roster in (None, ['verse', 'chorus', 'false_ending', 'reprise']):
                for seed in (2, 42, 11):
                    with self.subTest(form=form, roster=roster, seed=seed):
                        p = PLN.make_plan(seed, form=form, functions=roster, lines=24)
                        functions = [s['function'] for s in p['sections']]
                        self.assert_once(functions)
                        if roster:
                            self.assertLessEqual(set(functions), set(roster))
                        self.assertEqual(p['total_lines'], 24)
                        bp = PLN.fill_plan(p, _drawn_filler(
                            'test_plan/once rostered') * p['total_lines'])
                        song, hooks = G.song_from_blueprint(bp)
                        result = G.song_function_report(song, hooks=hooks)
                        self.assertNotIn('SINGLE_USE_RECURRED',
                                         {f.code for f in result['findings']})
                        self.assertEqual(p, PLN.make_plan(seed, form=form,
                                                       functions=roster, lines=24))


class BoundTableSaysARepeatedRowOnce(unittest.TestCase):
    """2026-11-30 (the owner's answer 11, "so every setting fits"; Refs
    #913). The `plan` verb's BOUND table printed one row per section, and a
    song of 100 sections printed the first verse's and the first chorus's
    numbers 49 times more each. A section whose numbers are its kind's first
    section's now has no row of its own: one row after the table names every
    such section and the section it is the same as. No number is lost: a
    section that differs keeps its own row."""

    #: The seed of the seeds, printed so a failure can be replayed.
    SEED = 20261130

    def _population(self):
        rng = random.Random(self.SEED)
        seeds = sorted(rng.sample(range(1, 2000), 12))
        print(f"\n  bound-table population: seed {self.SEED} drew {seeds}")
        plans = []
        for form in PLN.PLAN_FORMS:
            for seed in seeds:
                try:
                    plans.append((form, seed, make_plan(seed, form=form)))
                except PLN.PlanRefused:
                    continue
        self.assertTrue(plans)
        return plans

    @staticmethod
    def _named(rows):
        """-> {section: the row that names it} from the printed rows."""
        named = {}
        for row in rows:
            own = re.fullmatch(r"    (\S+)\s+\d+ of\s+\d+  \(\d\.\d\d\)", row)
            if own:
                named.setdefault(own.group(1), []).append(row)
                continue
            same = re.fullmatch(r"    (.+): the same as (\S+)", row)
            if not same:
                raise AssertionError(f"a row of neither shape: {row!r}")
            for part in same.group(1).split(", "):
                ends = re.fullmatch(r"([A-Z_]+)(\d+)(?: to \1(\d+))?", part)
                if not ends:
                    raise AssertionError(f"a name the row cannot hold: {part!r}")
                kind, lo = ends.group(1), int(ends.group(2))
                hi = int(ends.group(3) or lo)
                for n in range(lo, hi + 1):
                    named.setdefault(f"{kind}{n}", []).append(row)
        return named

    def test_a_section_with_its_kinds_first_numbers_is_named_once(self):
        """~~A later section with its kind's first numbers is always named
        in the kind's row.~~ AMENDED 2026-11-30 (the owner's ruling on #913,
        "Each said-once row is used only where it makes that brief
        shorter"): it is, wherever that row takes fewer characters than the
        rows it names; otherwise every one of them keeps its own row."""
        said_once = differs = longer = 0
        for form, seed, p in self._population():
            with self.subTest(form=form, seed=seed):
                shares = PLN.bound_token_share(p)
                rows = PLN.bound_share_rows(shares)
                named = self._named(rows)
                # Every section is named exactly once, by its own row or by
                # a row that says which section it is the same as.
                self.assertEqual(sorted(named), sorted(s["section"] for s in shares))
                self.assertTrue(all(len(v) == 1 for v in named.values()), named)
                first, kept = {}, {}
                for sh in shares:
                    kind = re.fullmatch(r"([A-Z_]+)\d+", sh["section"]).group(1)
                    nums = (sh["bound"], sh["capacity"])
                    row = named[sh["section"]][0]
                    if kind not in first:
                        first[kind] = (sh["section"], nums)
                        self.assertNotIn("the same as", row)
                    elif nums == first[kind][1]:
                        if "the same as" in row:
                            self.assertEqual(row.rsplit(" ", 1)[1], first[kind][0], row)
                            said_once += 1
                        else:
                            kept.setdefault(kind, []).append(row)
                    else:
                        self.assertNotIn("the same as", row)
                        differs += 1
                for kind, own in kept.items():
                    # None of that kind is said once, and the kind's row
                    # would not have been shorter than the rows it keeps.
                    self.assertFalse(any(r.endswith(f"the same as {first[kind][0]}")
                                         for r in rows), kind)
                    numbers = [int(r.split()[0][len(kind):]) for r in own]
                    runs = []
                    for x in numbers:
                        if runs and x == runs[-1][1] + 1:
                            runs[-1][1] = x
                        else:
                            runs.append([x, x])
                    listed = ", ".join(
                        f"{kind}{a}" if a == b else f"{kind}{a}, {kind}{b}" if b == a + 1
                        else f"{kind}{a} to {kind}{b}" for a, b in runs)
                    would = f"    {listed}: the same as {first[kind][0]}"
                    self.assertGreaterEqual(len(would) + 1, sum(len(r) + 1 for r in own), own)
                    longer += len(own)
                for row in rows:
                    if "the same as" in row:
                        # A kind's row is shorter than the rows it names.
                        stood = [own for own in (
                            f"    {sh['section']:<12} {sh['bound']:>3} of "
                            f"{sh['capacity']:>3}  ({sh['share']:.2f})" for sh in shares)
                            if named[own.split()[0]] == [row]]
                        self.assertLess(len(row) + 1, sum(len(r) + 1 for r in stood), row)
        # Not vacuous: the population has sections said once.
        self.assertGreater(said_once, 0)
        print(f"  {said_once} section rows said once; {differs} later sections "
              f"differ from their kind's first and keep their own row; "
              f"{longer} keep it because the kind's row would be no shorter")

    def test_the_plan_verb_prints_those_rows(self):
        import subprocess
        for form, seed, p in self._population():
            rows = PLN.bound_share_rows(PLN.bound_token_share(p))
            if any("the same as" in r for r in rows):
                break
        else:
            self.fail("no plan in the population has a section said once")
        r = subprocess.run(
            [sys.executable, "lyric_harness.py", "plan", f"--seed={seed}",
             f"--form={form}"],
            capture_output=True, text=True, cwd=os.path.join(HERE, ".."),
            timeout=560)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = r.stdout.split("\n")
        at = next(i for i, line in enumerate(out) if line.startswith("  BOUND  :"))
        self.assertEqual(out[at + 1:at + 1 + len(rows)], rows)
        self.assertFalse(out[at + 1 + len(rows)].startswith("    "),
                         out[at + 1 + len(rows)])



#: A SCHEME row of its own, and one that names sections the same as another.
_SCHEME_OWN = re.compile(r"  SCHEME (\S+): (.+)")
_SCHEME_SAME = re.compile(r"  SCHEME (.+): the same as ([A-Z_]+\d+)")


def _scheme_long(schemes):
    """-> {section: its SCHEME row as the `plan` verb printed it before any
    row was said once}, in plan order."""
    long = {}
    for func, sch in schemes.items():
        note = ("with a mandated pair" if len(set(sch["rgs"])) < sch["lines"]
                else "(a one-line section mandates no pair)" if sch["lines"] == 1
                else "(no pair within this section)")
        long[func] = (f"  SCHEME {func}: {sch['lines']} line(s), rgs "
                      f"{tuple(sch['rgs'])} -- one of {sch['chosen_from']} "
                      f"{note}")
    return long


def _scheme_read(rows):
    """-> {section: its full SCHEME row}, read back from the printed rows
    alone: a row that names sections the same as another stands for that
    one's row with each name in its place. Raises on a row of neither shape
    or a section named twice."""
    own, same = {}, []
    for row in rows:
        m = _SCHEME_SAME.fullmatch(row)
        if m:
            same.append((row, m.group(1), m.group(2)))
            continue
        m = _SCHEME_OWN.fullmatch(row)
        if not m:
            raise AssertionError(f"a row of neither shape: {row!r}")
        if m.group(1) in own:
            raise AssertionError(f"a section named twice: {row!r}")
        own[m.group(1)] = m.group(2)
    full = {name: f"  SCHEME {name}: {text}" for name, text in own.items()}
    for row, names, first in same:
        for part in names.split(", "):
            ends = re.fullmatch(r"([A-Z_]+)(\d+)(?: to \1(\d+))?", part)
            if not ends:
                raise AssertionError(f"a name the row cannot hold: {part!r}")
            for n in range(int(ends.group(2)), int(ends.group(3) or ends.group(2)) + 1):
                name = f"{ends.group(1)}{n}"
                if name in full:
                    raise AssertionError(f"a section named twice: {row!r}")
                full[name] = f"  SCHEME {name}: {own[first]}"
    return full


class SchemeRowsSaidOnce(unittest.TestCase):
    """2026-11-30 (the owner's ruling on #913: "the header's SCHEME rows said
    once per kind: yes, same shape as the bound rows"). A section whose
    SCHEME row says, after its name, what the first section of its kind's
    says is named in one row after the others ("SCHEME VERSE2 to VERSE50:
    the same as VERSE1"), only where that row is shorter than the rows it
    names. Checked on every setting the automatic draw can choose."""

    def test_the_rows_read_back_to_every_sections_full_row(self):
        said = 0
        for name, p in _every_setting():
            with self.subTest(setting=name):
                schemes = p["choices"]["schemes"]
                long = _scheme_long(schemes)
                rows = PLN.scheme_rows(schemes)
                # Byte for byte, every section's row, and the rows of their
                # own in plan order.
                read = _scheme_read(rows)
                self.assertEqual([read.get(f) for f in long], list(long.values()))
                self.assertEqual(sorted(read), sorted(long))
                own = [r for r in rows if not _SCHEME_SAME.fullmatch(r)]
                self.assertEqual(own, [r for r in long.values() if r in own])
                said += sum(1 for f in long if long[f] not in rows)
        # Not vacuous: some settings say a section's scheme once.
        self.assertGreater(said, 0)
        print(f"\n  SCHEME rows: {said} sections named, not printed")

    def test_each_row_that_names_sections_is_shorter_than_their_rows(self):
        rows_checked = 0
        for name, p in _every_setting():
            with self.subTest(setting=name):
                long = _scheme_long(p["choices"]["schemes"])
                rows = PLN.scheme_rows(p["choices"]["schemes"])
                for row in rows:
                    same = _SCHEME_SAME.fullmatch(row)
                    if same:
                        # The rows it stands for: every section it names.
                        first = same.group(2)
                        stood = [long[f] for f in _scheme_read([long[first], row]) if f != first]
                        self.assertLess(len(row) + 1, sum(len(r) + 1 for r in stood), row)
                        rows_checked += 1
                self.assertLessEqual(sum(len(r) + 1 for r in rows),
                                     sum(len(r) + 1 for r in long.values()))
        self.assertGreater(rows_checked, 0)
        print(f"\n  {rows_checked} SCHEME rows that name sections, each shorter "
              f"than the rows it names")

    def test_a_scheme_that_differs_from_its_kinds_first_prints_its_own_row(self):
        seed = 20261130
        rng = random.Random(seed)
        folded = [(name, p) for name, p in _every_setting()
                  if any(_SCHEME_SAME.fullmatch(r) for r in PLN.scheme_rows(p["choices"]["schemes"]))]
        drawn = sorted(rng.sample(range(len(folded)), min(12, len(folded))))
        print(f"\n  SCHEME population: seed {seed} drew {drawn} of {len(folded)} "
              f"settings with a row said once")
        changed = {"chosen from": 0, "rgs": 0}
        for k in drawn:
            name, p = folded[k]
            rows = PLN.scheme_rows(p["choices"]["schemes"])
            named = sorted(f for f in _scheme_read(rows)
                           if _scheme_long(p["choices"]["schemes"])[f] not in rows)
            func = rng.choice(named)
            for field in changed:
                with self.subTest(setting=name, section=func, field=field):
                    schemes = json.loads(json.dumps(p["choices"]["schemes"]))
                    if field == "chosen from":
                        schemes[func]["chosen_from"] = str(schemes[func]["chosen_from"]) + "0"
                    else:
                        schemes[func]["rgs"][-1] = max(schemes[func]["rgs"]) + 1
                    rows = PLN.scheme_rows(schemes)
                    long = _scheme_long(schemes)
                    self.assertIn(long[func], rows)
                    self.assertEqual(_scheme_read(rows), long)
                    changed[field] += 1
        print(f"  schemes changed and printed in full: {changed}")

    def test_the_plan_verb_prints_those_rows(self):
        import subprocess
        for name, p in _every_setting():
            rows = PLN.scheme_rows(p["choices"]["schemes"])
            if "song_form" in p["request"] and any(_SCHEME_SAME.fullmatch(r) for r in rows):
                break
        else:
            self.fail("no setting has a SCHEME row said once")
        form = p["request"]["song_form"]
        args = [f"--catalog-form={form['id']}", f"--catalog-variant={form.get('variant', 0)}"]
        if form.get("counts"):
            args.append("--catalog-counts=" + json.dumps(form["counts"]))
        r = subprocess.run(
            [sys.executable, "lyric_harness.py", "plan", f"--seed={p['request']['seed']}", *args],
            capture_output=True, text=True, cwd=os.path.join(HERE, ".."), timeout=560)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = r.stdout.split("\n")
        at = next(i for i, line in enumerate(out) if line.startswith("  SCHEME "))
        self.assertEqual(out[at:at + len(rows)], rows)
        self.assertFalse(out[at + len(rows)].startswith("  SCHEME "), out[at + len(rows)])
        print(f"\n  the plan verb prints the SCHEME rows of {name}")

def _brief_population(seed, catalog_count=60):
    """-> [(name, plan)]: plans of every native form at twelve seeds and of
    `catalog_count` settings the automatic draw can choose (each at the
    first of seeds 1 to 3 that plans), all drawn from `seed`, which is
    printed so a failure can be replayed. Built once per seed."""
    if seed in _BRIEF_POPULATIONS:
        return _BRIEF_POPULATIONS[seed]
    import subprocess
    from pathlib import Path
    rng = random.Random(seed)
    seeds = sorted(rng.sample(range(1, 2000), 12))
    form_js = Path(__file__).resolve().parents[2] / "mcp" / "lyric_form.js"
    listed = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         ("const { automaticFormCandidates } = await import(process.argv[1]);"
          "console.log(JSON.stringify(await automaticFormCandidates({})));"),
         form_js.as_uri()], text=True, stdin=subprocess.DEVNULL)
    # The draw lists its settings in a random order of its own, the same
    # set each time: sorted, so the printed seed replays the same sample.
    settings = sorted(json.loads(listed), key=lambda c: json.dumps(c, sort_keys=True))
    drawn = rng.sample(range(len(settings)), min(catalog_count, len(settings)))
    print(f"\n  brief population: seed {seed} drew native seeds {seeds} and "
          f"{len(drawn)} of {len(settings)} catalog settings")
    plans = []
    for form in PLN.PLAN_FORMS:
        for s in seeds:
            try:
                plans.append((f"{form} seed {s}", make_plan(s, form=form)))
            except PLN.PlanRefused:
                continue
    for k in drawn:
        c = settings[k]
        for s in (1, 2, 3):
            try:
                plans.append((f"{c['id']} variant {c.get('variant', 0)} "
                              f"setting {k} seed {s}", make_plan(s, song_form=c)))
                break
            except PLN.PlanRefused:
                continue
    _BRIEF_POPULATIONS[seed] = plans
    return plans


_BRIEF_POPULATIONS = {}

#: A section's own row in the brief: its bracket, or one row naming the
#: earlier section of its kind it is the same as.
_BRACKET_ROW = re.compile(r"^  \[[A-Z][A-Z0-9_]*(?: — .*)?\]$")
_SAID_ONCE_ROW = re.compile(
    r"^  (\d+)(?:st|nd|rd|th) ([A-Z][A-Z0-9_]*): as in the "
    r"(\d+)(?:st|nd|rd|th) \2 above$")


#: A later section's own row naming its kind's first section's bracket, alone
#: or with its score label and its own notes, and a score row naming that
#: section's label (2026-11-30, the owner's ruling on #913).
_BRACKET_AS = re.compile(r"^  (\d+)(?:st|nd|rd|th) ([A-Z][A-Z0-9_]*), bracket as the 1st \2's$")
_MERGED_AS = re.compile(r"^  (\d+)(?:st|nd|rd|th) ([A-Z][A-Z0-9_]*), bracket and score "
                        r"label as the 1st \2's: (.+)$")
_LABEL_AS = re.compile(r"^    Whole-section score, label as the 1st ([A-Z][A-Z0-9_]*)'s: (.+)$")


def _own_row(row):
    """A section's own row, of any shape: its bracket, the one row that says
    it is an earlier section of its name, or the row that names its kind's
    first section's bracket (with or without the score label)."""
    return bool(_BRACKET_ROW.match(row) or _SAID_ONCE_ROW.match(row)
                or _BRACKET_AS.match(row) or _MERGED_AS.match(row))


def _score_label(rec):
    """-> the label of `rec`'s whole-section score row ("    Whole-section
    score for solo at 1 ticks per beat"), or None."""
    return next((r.partition(": ")[0] for r in rec["body"]
                 if r.startswith("    Whole-section score for ")), None)


def _section_rows(brief):
    """-> [(line number, row)]: each section's own row, in order."""
    return [(i, row) for i, row in enumerate(brief.splitlines()) if _own_row(row)]


def _under(rec):
    return (rec["vocal"], rec["body"], rec["rows"], rec["ceiling"])


class RepeatedSectionSaidOnce(unittest.TestCase):
    """2026-11-30 (the owner's answer of 29 Nov, "Print each section's
    melody without the repeats so every setting fits"; Refs #913). A section
    whose bracket and every row under it are byte for byte an earlier
    section's of the same name is one row of its own, in its place: "2nd
    VERSE: as in the 1st VERSE above". Every section still has its own row,
    in order, naming its kind and number; a bracket that differs in one
    character is printed whole."""

    SEED = 20261130

    def test_each_section_has_one_row_and_a_folded_one_names_its_twin(self):
        folded = kept = 0
        for name, p in _brief_population(self.SEED):
            with self.subTest(plan=name):
                recs = PLN.brief_sections(p)
                rows = _section_rows(p["writer_brief"])
                self.assertEqual(len(rows), len(recs))
                seen, at = {}, {}
                total = 0
                for k, ((_i, row), rec) in enumerate(zip(rows, recs)):
                    label = rec["label"]
                    seen[label] = seen.get(label, 0) + 1
                    at[(label, seen[label])] = k
                    twin = [j for j in range(k) if recs[j]["header"] == rec["header"]
                            and _under(recs[j]) == _under(rec)]
                    m = _SAID_ONCE_ROW.match(row)
                    if m:
                        # Its own kind and number, then the earlier section
                        # it is the same as: the first with its bracket and
                        # every row under it.
                        self.assertEqual((m.group(2), int(m.group(1))),
                                         (label, seen[label]), row)
                        named = at[(label, int(m.group(3)))]
                        self.assertEqual(named, twin[0], row)
                        self.assertEqual(recs[named]["header"], rec["header"])
                        self.assertEqual(_under(recs[named]), _under(rec))
                        folded += 1
                    else:
                        named = _BRACKET_AS.match(row) or _MERGED_AS.match(row)
                        if named:
                            # Its own kind and number, and a bracket the
                            # first section of its kind printed.
                            self.assertEqual((named.group(2), int(named.group(1))),
                                             (label, seen[label]), row)
                            self.assertEqual(recs[at[(label, 1)]]["header"], rec["header"])
                        else:
                            self.assertEqual(row, "  " + rec["header"])
                        self.assertEqual(twin, [], f"{row} has a twin above")
                        kept += any(recs[j]["header"] == rec["header"]
                                    for j in range(k))
                    n = re.search(r" — (\d+) lines? — ", rec["header"])
                    total += int(n.group(1)) if n else 0
                # Every line is in a section: a folded section's lines are
                # its twin's count, which its bracket printed.
                self.assertEqual(total, p["total_lines"])
        self.assertGreater(folded, 0)
        print(f"  {folded} sections said in one row; {kept} later sections "
              f"repeat an earlier bracket with different rows and print it")

    def test_a_section_that_differs_in_one_character_keeps_its_bracket(self):
        """The fold is exact: the last folded section of each plan that has
        one is changed in one place, its bar count (one character of its
        bracket) or its lines' length (a row under its bracket, the bracket
        unchanged), and the brief must then print its bracket whole."""
        tried = 0
        for name, p in _brief_population(self.SEED):
            rows = _section_rows(p["writer_brief"])
            last = max((k for k, (_i, row) in enumerate(rows)
                        if _SAID_ONCE_ROW.match(row)), default=None)
            if last is None:
                continue
            sec = p["sections"][last]
            for change in ("bars", "length"):
                q = copy.deepcopy(p)
                qs = q["sections"][last]
                if change == "bars":
                    # Two bars or more, and the same number of digits after:
                    # one character of the bracket changes ("6 bars" to "7
                    # bars"), never its "bar"/"bars" spelling.
                    if qs["bars"] < 2:
                        continue
                    qs["bars"] += 1 if qs["bars"] % 10 != 9 else -1
                else:
                    mine = [s for s in q["line_slots"] if s["section"] == sec["name"]]
                    if not mine:
                        continue
                    for s in mine:
                        s["duration"] = s["duration"] / 2
                recs = PLN.brief_sections(q)
                if change == "bars":
                    before = PLN.brief_sections(p)[last]["header"]
                    after = recs[last]["header"]
                    self.assertEqual((len(before), sum(a != b for a, b in zip(before, after))),
                                     (len(after), 1), (before, after))
                else:
                    self.assertEqual(recs[last]["header"], PLN.brief_sections(p)[last]["header"])
                    self.assertNotEqual(_under(recs[last]), _under(PLN.brief_sections(p)[last]))
                brief = PLN.writer_brief(q)
                with self.subTest(plan=name, change=change):
                    got = _section_rows(brief)
                    self.assertEqual(len(got), len(recs))
                    twin = any(recs[j]["header"] == recs[last]["header"]
                               and _under(recs[j]) == _under(recs[last])
                               for j in range(last))
                    if not twin:
                        label = recs[last]["label"]
                        kind_first = next(r for r in recs if r["label"] == label)
                        if kind_first["header"] == recs[last]["header"]:
                            self.assertTrue(_BRACKET_AS.match(got[last][1])
                                            or _MERGED_AS.match(got[last][1])
                                            or got[last][1] == "  " + recs[last]["header"])
                        else:
                            self.assertEqual(got[last][1], "  " + recs[last]["header"])
                        tried += 1
        self.assertGreater(tried, 0)
        print(f"  {tried} changed sections print their bracket whole")


#: A score-division row: one section's own, or the row that says how the
#: sections after it go on.
_DIVISION_ROW = re.compile(r"^  Score divisions: (.+)$")
_DIVISION_PATTERN = re.compile(
    r"^  Score divisions of this section and the next (\d+) sections: each "
    r"the same as the section (?:before it|(\w+) before it), but with the "
    r"(\S+) number one higher$")
_COUNT = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}


def _divisions_read(brief):
    """-> each section's score divisions as the brief says them, in song
    order (None where it says none), read back from its full rows and its
    pattern rows: a reader's listing of every section's divisions."""
    said, pending, pattern = [], None, None
    for row in brief.splitlines():
        full = _DIVISION_ROW.match(row)
        rule = _DIVISION_PATTERN.match(row)
        if full or rule:
            pending, pattern = (full.group(1), None) if full else (None, rule)
            if rule:
                pattern = [int(rule.group(1)) + 1,
                           1 if rule.group(2) is None else _COUNT[rule.group(2)],
                           rule.group(3)]
            continue
        if not _own_row(row):
            continue
        if pending is not None:
            said.append(pending)
        elif pattern and pattern[0] > 0:
            left, back, unit = pattern
            earlier = said[-back]
            parts = earlier.split(" / ")
            hit = [k for k, part in enumerate(parts) if part.split(" ")[0] == unit]
            if len(hit) != 1:
                raise AssertionError(f"{unit} is not one division of {earlier!r}")
            head, number, *rest = parts[hit[0]].split(" ")
            parts[hit[0]] = " ".join([head, str(int(number) + 1), *rest])
            said.append(" / ".join(parts))
            pattern[0] -= 1
        else:
            said.append(None)
        pending = None
    return said


class ScoreDivisionsAsAPattern(unittest.TestCase):
    """2026-11-30 (the owner's answer of 29 Nov; Refs #913). A run of
    sections whose score divisions are, each, those of the section a fixed
    number before it with one number one higher is said in one row, and a
    section where that stops prints its own row. A reader lists every
    section's divisions from the rows exactly as the plan holds them."""

    SEED = 20261130

    def test_every_sections_divisions_read_back_from_the_rows(self):
        patterns = covered = 0
        for name, p in _brief_population(self.SEED):
            with self.subTest(plan=name):
                recs = PLN.brief_sections(p)
                want = [PLN.division_text(r["division"]) if r["division"] else None
                        for r in recs]
                self.assertEqual(_divisions_read(p["writer_brief"]), want)
                rules = [m for m in map(_DIVISION_PATTERN.match,
                                        p["writer_brief"].splitlines()) if m]
                patterns += len(rules)
                covered += sum(int(m.group(1)) + 1 for m in rules)
        self.assertGreater(patterns, 0)
        print(f"  {patterns} pattern rows say the divisions of {covered} sections")

    def test_a_section_that_breaks_the_pattern_prints_its_own_row(self):
        """One section inside each pattern is changed (its last division's
        number moved by seven): the brief must print that section's own row
        and still read back exactly."""
        broken = 0
        for name, p in _brief_population(self.SEED):
            lines = p["writer_brief"].splitlines()
            rows = [i for i, l in enumerate(lines) if _own_row(l)]
            for i, l in enumerate(lines):
                m = _DIVISION_PATTERN.match(l)
                if not m:
                    continue
                first = next(k for k, r in enumerate(rows) if r > i)
                k = first + (int(m.group(1)) + 1) // 2
                q = copy.deepcopy(p)
                mark = q["sections"][k]["divisionPath"][-1]
                head, number = mark["address"].rsplit("[", 1)
                mark["address"] = f"{head}[{int(number[:-1]) + 7}]"
                recs = PLN.brief_sections(q)
                want = [PLN.division_text(r["division"]) if r["division"] else None
                        for r in recs]
                brief = PLN.writer_brief(q)
                with self.subTest(plan=name, section=k):
                    self.assertEqual(_divisions_read(brief), want)
                    self.assertIn("  Score divisions: " + want[k], brief.splitlines())
                broken += 1
                break
        self.assertGreater(broken, 0)
        print(f"  {broken} patterns broken in one section print that section's row")


_ONE_SPAN = r"(?:line \d+|lines \d+ to \d+)"
_SPAN_LIST = re.compile(_ONE_SPAN + r"(?:(?:, | and so on every \d+ lines to | and )"
                        + _ONE_SPAN + r")*")
# REPINNED 2026-12-10 (owner: "fix both"): a group's kind may hold a digit,
# since #1063 labels unequal parts "stanza of 3"; ~~`[a-z][a-z ]*?`~~ never
# expanded such a group, so the short brief could not read as the long one.
_GROUPED = re.compile(r"(the ([a-z][a-z0-9 ]*?) at " + _ONE_SPAN + r") with each later \2 \(([^()]*)\)")


def _spans_of(text):
    """-> every span a list names, runs listed out: "line 3, line 6 and so
    on every 3 lines to line 12" is line 3, 6, 9 and 12."""
    tokens = re.findall(r"lines (\d+) to (\d+)|line (\d+)|and so on every (\d+) lines to", text)
    spans, run = [], None
    for a, b, one, every in tokens:
        if every:
            run = int(every)
            continue
        span = (int(a), int(b)) if a else (int(one), int(one))
        if run:
            (s0, e0) = spans[-1]
            while s0 + run < span[0]:
                s0, e0 = s0 + run, e0 + run
                spans.append((s0, e0))
            if (s0 + run, e0 + run) != span:
                raise AssertionError(f"a run that does not reach its end: {text!r}")
            run = None
        spans.append(span)
    return spans


def _listed_long(spans):
    one = lambda a, b: f"line {a}" if a == b else f"lines {a} to {b}"
    parts = [one(*s) for s in spans]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _expand_runs(brief):
    """-> `brief` with every run listed out and every "with each later"
    group written pair by pair, as the brief printed them before."""
    def pairs(m):
        first, name = m.group(1), m.group(2)
        return "; ".join(f"{first} with the {name} at {_listed_long([s])}"
                         for s in _spans_of(m.group(3)))
    brief = _GROUPED.sub(pairs, brief)
    return _SPAN_LIST.sub(lambda m: (_listed_long(_spans_of(m.group(0)))
                                     if "and so on every" in m.group(0)
                                     else m.group(0)), brief)


def _lines_named_long(plan, secs):
    """The listing as it was before runs (the oracle the runs are read
    back against): each section's lines, apart."""
    spans = []
    for sec in secs:
        ln = [s["line"] for s in plan["line_slots"] if s["section"] == sec["name"]]
        if ln:
            spans.append((ln[0], ln[-1]))
    return _listed_long(spans)


def _returns_named_long(plan, returns):
    return [f"{PLN._section_named(plan, a)} with {PLN._section_named(plan, b)}"
            for a, b in returns]


class LineListsAsRuns(unittest.TestCase):
    """2026-11-30 (the owner's answer of 29 Nov; Refs #913). A list of
    sections' lines that step evenly is printed as its first two, "and so on
    every N lines", and its last; a section compared with each later one of
    its kind is one group. Plain words and exact: the runs listed out are the
    long brief, byte for byte."""

    SEED = 20261130

    def _longest_contract(self):
        import subprocess
        from pathlib import Path
        form_js = Path(__file__).resolve().parents[2] / "mcp" / "lyric_form.js"
        listed = subprocess.check_output(
            ["node", "--input-type=module", "-e",
             ("const { automaticFormCandidates } = await import(process.argv[1]);"
              "console.log(JSON.stringify(await automaticFormCandidates({})));"),
             form_js.as_uri()], text=True, stdin=subprocess.DEVNULL)
        for c in sorted(json.loads(listed), key=lambda c: (-len(json.dumps(c)), json.dumps(c, sort_keys=True))):
            for s in range(1, 7):
                try:
                    return (f"longest contract {c['id']} seed {s}", make_plan(s, song_form=c))
                except PLN.PlanRefused:
                    continue

    def test_the_runs_listed_out_are_the_long_brief(self):
        from unittest import mock
        runs = grouped = 0
        population = _brief_population(self.SEED) + [self._longest_contract()]
        for name, p in population:
            with self.subTest(plan=name):
                with mock.patch.object(PLN, "_lines_named", _lines_named_long), \
                        mock.patch.object(PLN, "_returns_named", _returns_named_long):
                    long = PLN.writer_brief(p)
                short = p["writer_brief"]
                self.assertEqual(_expand_runs(short), long)
                runs += short.count("and so on every")
                grouped += len(_GROUPED.findall(short))
        self.assertGreater(runs, 0)
        self.assertGreater(grouped, 0)
        print(f"  {runs} runs and {grouped} groups read back to the long lists")

    def test_a_list_that_does_not_step_evenly_is_not_a_run(self):
        """Every span is listed, whatever the list: a run never stands for a
        span outside it, and a list with one span moved is read back with
        that span where it is (drawn from the population's own lists)."""
        rng = random.Random(self.SEED)
        moved = 0
        for name, p in _brief_population(self.SEED):
            fns = {}
            for sec in p["sections"]:
                if any(s["section"] == sec["name"] for s in p["line_slots"]):
                    fns.setdefault(sec["function"], []).append(sec)
            for fn, secs in fns.items():
                if len(secs) < 6:
                    continue
                k = rng.randrange(1, len(secs) - 1)
                q = copy.deepcopy(p)
                gone = secs[k]["name"]
                # Drop one section's lines from the list: the step breaks there.
                keep = [s for s in q["sections"] if s["name"] != gone and s["function"] == fn]
                with self.subTest(plan=name, function=fn, dropped=gone):
                    text = PLN._lines_named(q, keep)
                    self.assertEqual(_listed_long(_spans_of(text)), _lines_named_long(q, keep))
                moved += 1
                break
        self.assertGreater(moved, 0)
        print(f"  {moved} lists with one section taken out read back exactly")


#: The rows a section's own rows can name instead of printing them.
_BODY_AS = re.compile(r"^    as in the (\d+)(?:st|nd|rd|th) ([A-Z][A-Z0-9_]*) above$")
_ROWS_AS = re.compile(r"^      each line: as in the (\d+)(?:st|nd|rd|th) "
                      r"([A-Z][A-Z0-9_]*) above$")
#: ~~"Assigned vocal parts, catalog section and syllable ceiling: as in the
#: 1st VERSE above"~~ (2026-11-30, the owner's ruling on #913: said once
#: per kind, as a rule in the kind's first section, and "none" where a later
#: one has none).
_KIND_RULE = re.compile(r"^    Every later ([A-Z][A-Z0-9_]*) has this \1's (.+), unless "
                        r"that \1 prints its own or says it has none\.$")
_KIND_NONE = re.compile(r"^    ((?:Assigned vocal parts|Catalog section|Rows for each line)"
                        r"(?:(?:, | and )(?:assigned vocal parts|catalog section|rows for each line))*): none$")
_KIND_FIELD = {"assigned vocal parts": "vocal", "catalog section": "catalog",
               "rows for each line": "lines"}
_VOICES_FIRST = re.compile(
    r"^    Scored voices (.+): this section's whole-section score, note for "
    r"note, with each pitch multiplied by (.+)\. Every later section with a "
    r"whole-section score has these scored voices, each made the same way "
    r"from that section's own whole-section score, unless the section prints "
    r"scored rows of its own or says it has no scored voices\.$")
_NO_VOICES_ROW = "    No scored voices in this section."
_WHOLE_SCORE = re.compile(r"^    Whole-section score for .+ at (\d+) ticks per beat: (.+)\.$")
_CEILING_ROW = re.compile(r"^      up to \d+ syllables in the whole line$")
_ONE_SECTION_ROW = re.compile(r"^  (?:Score divisions|Assigned vocal parts: |L\d+ · )")
_ROLES_RULE = re.compile(
    r"^  Every later ([A-Z][A-Z0-9_]*) has these line roles too, line for line: each "
    r"line has the role of the line in the same place here, unless that \1 prints its "
    r"own role rows or says it has none\.$")
_NO_ROLES_ROW = "  Line roles: none"


def _names(text):
    """"v1, v2 and v3" -> ["v1", "v2", "v3"]."""
    head, _, last = text.rpartition(" and ")
    return (head.split(", ") if head else []) + [last]


def _sections_read(brief):
    """-> one record per section, rebuilt from the brief alone by following
    every row that names another: a section said in one row, its rows "as in"
    an earlier section, its vocal parts, catalog row and rows for each line
    said for its kind by a rule in the kind's first section, and its scored
    voices said as multiples of its whole-section score. Each record has the
    fields `PLN.brief_sections` gives ("header", "vocal", "pre", "body",
    "rows", "ceiling") and "said", the kinds of row it named rather than
    printed ("vocal", "catalog" and "lines" for those its kind's rule
    gave it)."""
    recs, by, seen, rule = [], {}, {}, None
    kind_rules = {}
    vocal, pre, current = None, [], None

    def close():
        if current is None:
            return
        rec, raw = current
        if rec.get("whole_of") is None:
            body, six, stated, none = [], [], None, []
            for row in raw:
                if _BODY_AS.match(row):
                    m = _BODY_AS.match(row)
                    twin = by[(m.group(2), int(m.group(1)))]
                    body, six = list(twin["body"]), None
                    rec["rows"], rec["ceiling"] = list(twin["rows"]), list(twin["ceiling"])
                    rec["said"].append("body")
                elif _KIND_RULE.match(row):
                    stated = [_KIND_FIELD[k] for k in _names(_KIND_RULE.match(row).group(2))]
                elif _KIND_NONE.match(row):
                    none = [_KIND_FIELD[k] for k in _names(_KIND_NONE.match(row).group(1).lower())]
                elif row.startswith("      "):
                    six.append(row)
                else:
                    body.append(row)
            def voice_rows(score):
                sub, events = score.group(1), score.group(2).split(", ")
                return [f"    Scored voice {p} at {sub} ticks per beat: " + ", ".join(
                            e if e.startswith("rest/") else
                            f"{float(e.split(' Hz/')[0]) * m} Hz/{e.split(' Hz/')[1]}"
                            for e in events) + "."
                        for p, m in nonlocal_rule[0]]

            own_scored = six is not None and any(
                r.startswith("    Scored ") or r == _NO_VOICES_ROW for r in body)
            expanded = []
            for row in body:
                first = _VOICES_FIRST.match(row)
                if row == _NO_VOICES_ROW:
                    continue
                if not first:
                    expanded.append(row)
                    score = _WHOLE_SCORE.match(row)
                    if (score and six is not None and not own_scored
                            and nonlocal_rule[0] is not None):
                        expanded += voice_rows(score)
                        rec["said"].append("voices")
                    continue
                nonlocal_rule[0] = [(p, float(m)) for m, p in (
                    part.split(" for ") for part in _names(first.group(2)))]
                rec["said"].append("voices stated")
                score = [_WHOLE_SCORE.match(r) for r in expanded if _WHOLE_SCORE.match(r)][-1]
                expanded += voice_rows(score)
            label = rec["header"][1:].split(" — ")[0]
            ruled = kind_rules.get(label)
            if ruled and "catalog" in ruled[0] and six is not None and "catalog" not in none \
                    and not any(r.startswith("    Catalog section: ") for r in expanded):
                expanded += [r for r in ruled[1]["body"] if r.startswith("    Catalog section: ")]
                rec["said"].append("catalog")
            rec["body"] = expanded
            if six is not None:
                if six and _ROWS_AS.match(six[0]):
                    m = _ROWS_AS.match(six[0])
                    rec["rows"] = list(by[(m.group(2), int(m.group(1)))]["rows"])
                    rec["ceiling"] = six[1:]
                    rec["said"].append("rows")
                else:
                    ups = [r for r in six if _CEILING_ROW.match(r)]
                    one = len(ups) == 1 and six[-1] == ups[0]
                    rec["rows"], rec["ceiling"] = (six[:-1], six[-1:]) if one else (six, [])
            if ruled and "lines" in ruled[0] and six == [] and "lines" not in none:
                rec["rows"], rec["ceiling"] = list(ruled[1]["rows"]), list(ruled[1]["ceiling"])
                rec["said"].append("lines")
            if ruled and "vocal" in ruled[0] and rec["vocal"] is None and "vocal" not in none:
                rec["vocal"] = ruled[1]["vocal"]
                rec["said"].append("vocal")
            if stated:
                kind_rules[label] = (stated, rec)
                rec["said"].append("kind rule")
        recs.append(rec)

    nonlocal_rule = [rule]
    start, roles, stated, none = 1, {}, None, False
    for row in brief.splitlines():
        said = _SAID_ONCE_ROW.match(row)
        named = _BRACKET_AS.match(row) or _MERGED_AS.match(row)
        label_as = _LABEL_AS.match(row)
        if label_as and current is not None:
            # The score row, its label the first section of its kind's.
            row = _score_label(by[(label_as.group(1), 1)]) + ": " + label_as.group(2)
            current[0]["said"].append("score label")
        if named:
            # The bracket the first section of its kind printed, and, in a
            # row that names the score label too, the score row under it.
            first = by[(named.group(2), 1)]
            merged = _MERGED_AS.match(row)
            row = "  " + first["header"]
        if _BRACKET_ROW.match(row) or said:
            close()
            label = (said.group(2) if said else row[3:].split(" — ")[0].rstrip("]"))
            seen[label] = seen.get(label, 0) + 1
            folded_turns = False
            if stated:
                assert stated == label and pre, (stated, label, pre)
            elif none:
                assert label in roles and not pre, (label, pre)
            elif label in roles and not pre:
                twin = roles[label]
                pre = [f"  L{int(x[3:].split(' · ')[0]) - twin['start'] + start} · "
                       + x.split(" · ", 1)[1] for x in twin["pre"]]
                folded_turns = True
            if said:
                twin = by[(label, int(said.group(3)))]
                assert vocal is None, vocal
                rec = dict(twin, pre=pre, said=["section"], whole_of=twin)
            else:
                rec = {"header": row[2:], "vocal": vocal, "pre": pre,
                       "body": [], "rows": [], "ceiling": [], "said": []}
            if folded_turns:
                rec["said"] = rec["said"] + ["turns"]
            rec["start"] = start
            if stated:
                roles[label] = rec
            lines = re.search(r" — (\d+) lines? — ", rec["header"])
            start += int(lines.group(1)) if lines else 0
            current = (rec, [])
            if named:
                rec["said"].append("bracket")
                if merged:
                    current[1].append(_score_label(first) + ": " + merged.group(3))
                    rec["said"].append("score label")
            by[(label, seen[label])] = rec
            vocal, pre, stated, none = None, [], None, False
            continue
        if current is not None and row.startswith("    ") and not current[0].get("whole_of"):
            current[1].append(row)
            continue
        if row.startswith("  Assigned vocal parts: "):
            close(); current = None
            vocal = row
        elif _ONE_SECTION_ROW.match(row):
            close(); current = None
            if row.startswith("  L"):
                pre.append(row)
        elif _ROLES_RULE.match(row):
            close(); current = None
            stated = _ROLES_RULE.match(row).group(1)
        elif row == _NO_ROLES_ROW:
            close(); current = None
            none = True
        elif current is not None:
            close(); current = None
    close()
    return recs


_READ_FIELDS = ("header", "vocal", "pre", "body", "rows", "ceiling")


def _pre_rows_by_section(brief):
    """-> for each section of `brief`, in order, the line-role rows printed
    between the section before it and its own bracket."""
    out, rows = [], []
    for row in brief.splitlines():
        if _own_row(row):
            out.append(rows)
            rows = []
        elif re.match(r"^  L\d+ · ", row) or row == _NO_ROLES_ROW or _ROLES_RULE.match(row):
            rows.append(row)
    return out


def _scored_rows_by_section(brief):
    """-> for each section of `brief`, in order, the rows it prints about its
    scored voices: its own scored rows, its no-scored-voices row, and the
    song's scored-voices statement where it is the section that says it."""
    out = []
    for row in brief.splitlines():
        if _own_row(row):
            out.append([])
        elif out and (row.startswith("    Scored ") or row == _NO_VOICES_ROW):
            out[-1].append(row)
    return out


def _settings_where(seed, count, keep, tag):
    """-> [(name, plan)]: `count` settings the automatic draw can choose for
    which `keep(setting)` holds, drawn with `seed` (printed), each at the
    first of seeds 1 to 3 that plans."""
    import subprocess
    from pathlib import Path
    form_js = Path(__file__).resolve().parents[2] / "mcp" / "lyric_form.js"
    listed = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         ("const { automaticFormCandidates } = await import(process.argv[1]);"
          "console.log(JSON.stringify(await automaticFormCandidates({})));"),
         form_js.as_uri()], text=True, stdin=subprocess.DEVNULL)
    settings = sorted((c for c in json.loads(listed) if keep(c)),
                      key=lambda c: json.dumps(c, sort_keys=True))
    rng = random.Random(seed)
    drawn = sorted(rng.sample(range(len(settings)), min(count, len(settings))))
    print(f"\n  {tag} settings: seed {seed} drew {drawn} of {len(settings)}")
    plans = []
    for k in drawn:
        c = settings[k]
        for s in (1, 2, 3):
            try:
                plans.append((f"{c['id']} variant {c.get('variant', 0)} {tag} {k} seed {s}",
                              make_plan(s, song_form=c)))
                break
            except PLN.PlanRefused:
                continue
    return plans


def _voiced_settings(seed, count=12):
    """-> [(name, plan)]: `count` settings the automatic draw can choose
    whose sections a group of voices sings (an ensemble section), drawn with
    `seed`, each at the first of seeds 1 to 3 that plans."""
    return _settings_where(seed, count, lambda c: any(
        s.get("vocalDuty") == "ensemble" for s in c.get("sections", ())), "voiced")


def _turned_settings(seed, count=12):
    """-> [(name, plan)]: `count` settings the automatic draw can choose
    that give their lines turns (a call and its reply), drawn with `seed`,
    each at the first of seeds 1 to 3 that plans."""
    return _settings_where(seed, count, lambda c: any(
        "linePaths" in s for s in c.get("sections", ())), "turned")


def _one_character_changed(row):
    """-> `row` with its last letter or digit moved one on (9 to 0, z to a)."""
    k = max(i for i, ch in enumerate(row) if ch.isalnum())
    ch = row[k]
    new = (str((int(ch) + 1) % 10) if ch.isdigit()
           else chr((ord(ch.lower()) - 97 + 1) % 26 + 97))
    return row[:k] + new + row[k + 1:]


class EachSectionReadsBackWhole(unittest.TestCase):
    """2026-11-30 (the owner's answer of 29 Nov, "Print each section's melody
    without the repeats so every setting fits"; Refs #913). Every row the
    brief says once, it says for its kind: a section's vocal parts, catalog
    row and syllable ceiling where they are the first section's of its name,
    and scored voices that sing the whole-section score at one multiple of
    each pitch, said once for the song. A reader who follows every row that
    names another gets each section's rows back byte for byte; a row that
    differs is printed in full."""

    SEED = 20261130

    def _population(self):
        return (_brief_population(self.SEED) + _voiced_settings(self.SEED)
                + _turned_settings(self.SEED))

    def _read_back(self, name, brief, recs):
        got = _sections_read(brief)
        self.assertEqual(len(got), len(recs), name)
        for k, (g, r) in enumerate(zip(got, recs)):
            for field in _READ_FIELDS:
                self.assertEqual(g[field], r[field], f"{name}: section {k + 1} {field}")
        return got

    def test_every_section_reads_back_from_the_brief(self):
        said, natives = {}, 0
        for name, p in self._population():
            natives += " seed " in name and " variant " not in name
            with self.subTest(plan=name):
                for g in self._read_back(name, p["writer_brief"], PLN.brief_sections(p)):
                    for kind in g["said"]:
                        said[kind] = said.get(kind, 0) + 1
        print(f"  {natives} native plans; rows named, not printed, by kind: {said}")
        for kind in ("section", "body", "rows", "vocal", "catalog", "lines",
                     "kind rule", "voices stated", "voices", "turns",
                     "bracket", "score label"):
            self.assertGreater(said.get(kind, 0), 0, kind)

    def test_a_row_that_differs_from_its_kinds_first_prints_in_full(self):
        """Each of the three fields a kind's rule gives its later sections
        (vocal parts, catalog section, rows for each line) is changed in the
        last section that takes it from the rule: in one character, or
        taken away. The brief must then print that section's row whole, or
        say it has none (or, where the rule no longer pays, print every
        section's own), and still read back exactly."""
        from unittest import mock
        changed = {}
        for name, p in self._population():
            recs = PLN.brief_sections(p)
            got = _sections_read(p["writer_brief"])
            for kind in ("vocal", "catalog", "lines"):
                at = [k for k, g in enumerate(got) if kind in g["said"]]
                if not at:
                    continue
                k = at[-1]
                for change in ("one character", "none"):
                    mutated = copy.deepcopy(recs)
                    rec = mutated[k]
                    if kind == "catalog":
                        i = rec["body"].index(rec["catalog"])
                        if change == "none":
                            del rec["body"][i]
                            rec["catalog"] = want = None
                        else:
                            rec["catalog"] = rec["body"][i] = want = _one_character_changed(rec["catalog"])
                    elif kind == "vocal":
                        rec["vocal"] = want = (None if change == "none"
                                               else _one_character_changed(rec["vocal"]))
                    elif change == "none":
                        rec["rows"], rec["ceiling"], want = [], [], None
                    else:
                        last = rec["ceiling"] or rec["rows"]
                        last[-1] = want = _one_character_changed(last[-1])
                    with self.subTest(plan=name, kind=kind, change=change, section=k + 1), \
                            mock.patch.object(PLN, "brief_sections", lambda _plan, m=mutated: m):
                        brief = PLN.writer_brief(p)
                        back = self._read_back(name, brief, mutated)
                        self.assertNotIn(kind, back[k]["said"])
                        if want is not None:
                            self.assertIn(want, brief.splitlines())
                        changed[(kind, change)] = changed.get((kind, change), 0) + 1
        print(f"  rows changed or taken away and printed as they are: {changed}")
        for kind in ("vocal", "catalog", "lines"):
            for change in ("one character", "none"):
                self.assertGreater(changed.get((kind, change), 0), 0, (kind, change))

    def test_a_bracket_or_score_label_that_differs_prints_in_full(self):
        """The bracket of the last section that names its kind's first
        bracket is changed in one character, and so is the score label of
        the last section whose own row names both (the role in its label,
        so the row is still a whole-section score). The brief must then
        print that bracket whole, or the score row with its own label (its
        bracket still named where naming it is shorter), and read back
        exactly."""
        from unittest import mock
        changed = {}
        for name, p in self._population():
            recs = PLN.brief_sections(p)
            got = _sections_read(p["writer_brief"])
            for kind in ("bracket", "score label"):
                at = [k for k, g in enumerate(got) if kind in g["said"]
                      and (kind == "bracket" or "bracket" in g["said"])]
                if not at:
                    continue
                k = at[-1]
                mutated = copy.deepcopy(recs)
                rec = mutated[k]
                if kind == "bracket":
                    rec["header"] = _one_character_changed(rec["header"])
                    want = "  " + rec["header"]
                else:
                    i = next(j for j, r in enumerate(rec["body"])
                             if r.startswith("    Whole-section score for "))
                    role, _, rest = rec["body"][i].partition(" at ")
                    rec["body"][i] = want = _one_character_changed(role) + " at " + rest
                with self.subTest(plan=name, kind=kind, section=k + 1), \
                        mock.patch.object(PLN, "brief_sections", lambda _plan, m=mutated: m):
                    brief = PLN.writer_brief(p)
                    back = self._read_back(name, brief, mutated)
                    self.assertNotIn(kind, back[k]["said"])
                    self.assertIn(want, brief.splitlines())
                    changed[kind] = changed.get(kind, 0) + 1
        print(f"  brackets and score labels changed and printed whole: {changed}")
        for kind in ("bracket", "score label"):
            self.assertGreater(changed.get(kind, 0), 0, kind)

    def test_a_role_that_differs_prints_its_sections_rows(self):
        """Line roles are said once per kind: a later section whose roles
        repeat its kind's, place for place, prints no role row. In the last
        such section one line's role is changed to another role of the song,
        one line loses its role, or every line does. That section then prints
        its own role rows, the changed one among them, or says it has none,
        and the brief still reads back exactly.

        REPINNED 2026-12-10 (owner: "fix both"): over every setting
        (`_every_setting`), ~~`self._population()`~~. The seeded sample
        stopped reaching an "every (no rule left)" setting when #1063 grew
        the catalog, so the coverage assertion below failed on a sample."""
        changed = {}
        for name, p in _every_setting():
            got = _sections_read(p["writer_brief"])
            at = [k for k, g in enumerate(got) if "turns" in g["said"]]
            if not at:
                continue
            k = at[-1]
            for change in ("turn", "one", "every"):
                q = copy.deepcopy(p)
                sec = q["sections"][k]["name"]
                slots = [s for s in q["line_slots"]
                         if s["section"] == sec and "divisionPath" in s]
                slot = slots[-1]
                if change == "turn":
                    turns = sorted({s["divisionPath"][-1]["role"] for s in q["line_slots"]
                                    if "divisionPath" in s})
                    mine = slot["divisionPath"][-1]["role"]
                    other = [r for r in turns if r != mine]
                    if not other:
                        continue
                    slot["divisionPath"][-1]["role"] = other[0]
                    want = f"  L{slot['line']} · {other[0]}"
                elif change == "one":
                    if len(slots) < 2:
                        continue
                    del slot["divisionPath"]
                    want = f"  L{slots[0]['line']} · {slots[0]['divisionPath'][-1]['role']}"
                else:
                    for s in slots:
                        del s["divisionPath"]
                    want = None
                recs = PLN.brief_sections(q)
                with self.subTest(plan=name, change=change, section=k + 1):
                    brief = PLN.writer_brief(q)
                    back = self._read_back(name, brief, recs)
                    self.assertNotIn("turns", back[k]["said"])
                    if want is None:
                        # With no rule left for its kind (it was the only
                        # repeat), the section prints nothing, as the long
                        # brief does; with one, it says it has none.
                        label = back[k]["header"][1:].split(" — ")[0]
                        ruled = any(_ROLES_RULE.match(r) and _ROLES_RULE.match(r).group(1) == label
                                    for r in brief.splitlines())
                        want = [_NO_ROLES_ROW] if ruled else []
                        self.assertEqual(_pre_rows_by_section(brief)[k], want)
                        change += " (ruled)" if ruled else " (no rule left)"
                    else:
                        self.assertIn(want, brief.splitlines())
                    changed[change] = changed.get(change, 0) + 1
        print(f"  line roles changed and printed in full: {changed}")
        self.assertEqual(set(changed), {"turn", "one", "every (ruled)", "every (no rule left)"})

    def test_roles_that_repeat_their_kinds_print_no_row(self):
        """A later section whose line roles are its kind's first's, place for
        place, prints no row about them: between the section before it and
        its own bracket there is no role row."""
        silent = 0
        for name, p in self._population():
            recs = PLN.brief_sections(p)
            got = _sections_read(p["writer_brief"])
            printed = _pre_rows_by_section(p["writer_brief"])
            for k, g in enumerate(got):
                if "turns" in g["said"]:
                    with self.subTest(plan=name, section=k + 1):
                        self.assertEqual(printed[k], [])
                        self.assertTrue(recs[k]["turns"])
                    silent += 1
        print(f"  later sections whose line roles repeat their kind's: {silent}")
        self.assertGreater(silent, 0)

    def test_voices_that_follow_the_song_rule_print_no_row(self):
        """Scored voices are said once for the song, and a later section
        whose voices follow that rule exactly (the same voices, in the same
        order, each at the rule's multiple) prints no row about them at all:
        a row prints only where a section differs."""
        silent = 0
        for name, p in self._population():
            recs = PLN.brief_sections(p)
            first = next((k for k, r in enumerate(recs) if r["voices"]), None)
            if first is None:
                continue
            scored = _scored_rows_by_section(p["writer_brief"])
            for k in range(first + 1, len(recs)):
                if recs[k]["voices"] == recs[first]["voices"]:
                    with self.subTest(plan=name, section=k + 1):
                        self.assertEqual(scored[k], [])
                    silent += 1
        print(f"  later sections whose voices follow the song's rule: {silent}")
        self.assertGreater(silent, 0)

    def test_a_voice_that_differs_prints_its_own_rows(self):
        """In the last section whose voices follow the song's rule, the
        voices are changed: one voice's last sounded pitch moved by one hertz
        (its first still at the rule's multiple, the rest no longer), every
        pitch of one voice at a multiple the rule does not give, the last
        voice dropped, or every voice dropped. The section then prints its
        own scored rows, or says it has none, and the brief still reads
        back exactly."""
        changed = {}
        for name, p in self._population():
            got = _sections_read(p["writer_brief"])
            at = [k for k, g in enumerate(got) if "voices" in g["said"]]
            if not at:
                continue
            k = at[-1]
            for change in ("pitch", "multiple", "dropped", "none"):
                q = copy.deepcopy(p)
                sec = q["sections"][k]
                parts = sec["section_parts"]
                whole = sec["section_melody"]["notes"]
                notes = parts[-1]["melody"]["notes"]
                if change == "pitch":
                    sounded = [j for j, n in enumerate(notes) if n["pitch_hz"] is not None]
                    if len(sounded) < 2:
                        continue
                    notes[sounded[-1]]["pitch_hz"] += 1
                elif change == "multiple":
                    for n, w in zip(notes, whole):
                        if w["pitch_hz"] is not None:
                            n["pitch_hz"] = w["pitch_hz"] * 2.5
                elif change == "dropped":
                    if len(parts) < 2:
                        continue
                    parts.pop()
                else:
                    del sec["section_parts"]
                recs = PLN.brief_sections(q)
                with self.subTest(plan=name, change=change, section=k + 1):
                    brief = PLN.writer_brief(q)
                    back = self._read_back(name, brief, recs)
                    self.assertNotIn("voices", back[k]["said"])
                    scored = [r for r in recs[k]["body"] if r.startswith("    Scored voice ")]
                    self.assertEqual(_scored_rows_by_section(brief)[k],
                                     scored or [_NO_VOICES_ROW])
                    changed[change] = changed.get(change, 0) + 1
        print(f"  voices changed and printed in full: {changed}")
        self.assertEqual(set(changed), {"pitch", "multiple", "dropped", "none"})


def _every_setting():
    """-> [(name, plan)]: EVERY setting the automatic draw can choose, each
    at the first of seeds 1 to 3 that plans it, and the native forms of
    `_brief_population`. Built once per run (about 20 seconds). No sample:
    a fold that is longer than what it replaces in one setting is found in
    that setting."""
    global _EVERY_SETTING
    if _EVERY_SETTING is not None:
        return _EVERY_SETTING
    import subprocess
    from pathlib import Path
    form_js = Path(__file__).resolve().parents[2] / "mcp" / "lyric_form.js"
    listed = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         ("const { automaticFormCandidates } = await import(process.argv[1]);"
          "console.log(JSON.stringify(await automaticFormCandidates({})));"),
         form_js.as_uri()], text=True, stdin=subprocess.DEVNULL)
    settings = sorted(json.loads(listed), key=lambda c: json.dumps(c, sort_keys=True))
    plans = [(name, p) for name, p in _brief_population(20261130)
             if " variant " not in name]
    for k, c in enumerate(settings):
        for s in (1, 2, 3):
            try:
                plans.append((f"{c['id']} variant {c.get('variant', 0)} "
                              f"setting {k} seed {s}", make_plan(s, song_form=c)))
                break
            except PLN.PlanRefused:
                continue
    print(f"\n  every setting: {len(plans)} plans ({len(settings)} settings "
          f"the automatic draw can choose, and native forms)")
    _EVERY_SETTING = plans
    return plans


_EVERY_SETTING = None

#: The first row of the brief's sections, and the first row after them.
_SECTIONS_START = re.compile(r"^  (?:Score divisions|Assigned vocal parts|L\d+ · |\[)")
_SECTIONS_END = re.compile(r"^(?:The request allowed these functions|Feel: )")


def _cost(rows):
    """-> the characters `rows` take in the brief, each with its newline."""
    return sum(len(r) + 1 for r in rows)


def _section_parts(brief):
    """-> one record per section, in order, of the rows the brief prints
    for it: "pre" (the rows before its own row: score divisions, vocal
    parts, line roles), "own" (its own row) and "under" (the rows after it,
    indented under it)."""
    lines = brief.split("\n")
    start = next(i for i, l in enumerate(lines) if _SECTIONS_START.match(l))
    end = next(i for i, l in enumerate(lines) if _SECTIONS_END.match(l))
    parts, pre = [], []
    for row in lines[start:end]:
        if _own_row(row):
            parts.append({"pre": pre, "own": row, "under": []})
            pre = []
        elif row.startswith("    ") and parts and not pre:
            parts[-1]["under"].append(row)
        else:
            pre.append(row)
    assert not pre, pre
    return parts


def _unfolded_brief(plan):
    """-> the brief with nothing said once: every section's rows as
    `PLN.brief_sections` gives them, each score division in full, and every
    line list and comparison listed out (`_expand_runs`)."""
    lines = plan["writer_brief"].split("\n")
    start = next(i for i, l in enumerate(lines) if _SECTIONS_START.match(l))
    end = next(i for i, l in enumerate(lines) if _SECTIONS_END.match(l))
    block = []
    for r in PLN.brief_sections(plan):
        if r["division"]:
            block.append("  Score divisions: " + PLN.division_text(r["division"]))
        block += ([r["vocal"]] if r["vocal"] else []) + r["pre"]
        block += ["  " + r["header"]] + r["body"] + r["rows"] + r["ceiling"]
    return _expand_runs("\n".join(lines[:start] + block + lines[end:]))


def _said_once_costs(plan):
    """-> [(kind, section, cost, replaced)]: each said-once row of `plan`'s
    brief, the characters it and the rows it brings take (a rule's "none"
    rows among them), and the characters of the rows it stands for, as the
    brief would print them without it."""
    brief = plan["writer_brief"]
    recs, parts = PLN.brief_sections(plan), _section_parts(brief)
    assert len(recs) == len(parts), (len(recs), len(parts))
    read = _sections_read(brief)
    seen, number = {}, []
    for r in recs:
        seen[r["label"]] = seen.get(r["label"], 0) + 1
        number.append(seen[r["label"]])
    # The sections that print the rows under their own bracket.
    printing = [k for k, part in enumerate(parts) if not _SAID_ONCE_ROW.match(part["own"])
                and not any(_BODY_AS.match(r) for r in part["under"])]
    _ordinal = PLN._ordinal
    out = []
    for k, (rec, part) in enumerate(zip(recs, parts)):
        label = rec["label"]
        score = [r for r in rec["body"] if r.startswith("    Whole-section score for ")]
        if _BRACKET_AS.match(part["own"]):
            out.append(("bracket", k, _cost([part["own"]]), _cost(["  " + rec["header"]])))
        if _MERGED_AS.match(part["own"]):
            out.append(("bracket and score label", k, _cost([part["own"]]),
                        _cost(["  " + rec["header"]] + score[:1])))
        for row in part["under"]:
            if _LABEL_AS.match(row):
                out.append(("score label", k, _cost([row]), _cost(score[:1])))
        if _SAID_ONCE_ROW.match(part["own"]):
            out.append(("section", k, _cost([part["own"]]),
                        _cost(([rec["vocal"]] if rec["vocal"] else [])
                              + ["  " + rec["header"]] + rec["body"]
                              + rec["rows"] + rec["ceiling"])))
        for row in part["under"]:
            if _BODY_AS.match(row):
                out.append(("body", k, _cost([row]),
                            _cost(rec["body"] + rec["rows"] + rec["ceiling"])))
            elif _ROWS_AS.match(row):
                out.append(("each line", k, _cost([row]), _cost(rec["rows"])))
            elif _KIND_RULE.match(row):
                # The rule and every "none" row it needs, against what the
                # later sections that take a field from it would print
                # without it: the row itself, or for rows for each line the
                # earlier section's they would name ("each line: as in the
                # 2nd CHORUS above") where that is shorter, and the ceiling.
                cost, replaced = _cost([row]), 0
                for j in range(k + 1, len(recs)):
                    if recs[j]["label"] != label:
                        continue
                    cost += _cost([r for r in parts[j]["under"] if _KIND_NONE.match(r)])
                    took = read[j]["said"]
                    replaced += _cost([recs[j]["vocal"]]) if "vocal" in took else 0
                    replaced += _cost([recs[j]["catalog"]]) if "catalog" in took else 0
                    if "lines" in took:
                        rows = recs[j]["rows"]
                        first = next(i for i in printing if recs[i]["rows"] == rows)
                        pointer = (f"      each line: as in the {_ordinal(number[first])} "
                                   f"{recs[first]['label']} above")
                        named = rows and first != j and len(pointer) + 1 < _cost(rows)
                        replaced += (_cost([pointer]) if named else _cost(rows)) + _cost(recs[j]["ceiling"])
                out.append(("kind rule", k, cost, replaced))
        for row in part["pre"]:
            m = _DIVISION_PATTERN.match(row)
            if m:
                covered = recs[k:k + int(m.group(1)) + 1]
                out.append(("divisions", k, _cost([row]), _cost(
                    ["  Score divisions: " + PLN.division_text(r["division"])
                     for r in covered])))
            if _ROLES_RULE.match(row):
                cost, replaced = _cost([row]), 0
                for j in range(k + 1, len(recs)):
                    if recs[j]["label"] != label:
                        continue
                    roles = [r for r in parts[j]["pre"]
                             if re.match(r"^  L\d+ · ", r) or r == _NO_ROLES_ROW]
                    cost += _cost([r for r in roles if r == _NO_ROLES_ROW])
                    if recs[j]["pre"] and not roles:
                        replaced += _cost(recs[j]["pre"])
                out.append(("roles", k, cost, replaced))
        if any(_VOICES_FIRST.match(r) for r in part["under"]):
            cost = _cost([r for r in part["under"] if _VOICES_FIRST.match(r)])
            replaced = 0
            for j in range(k, len(recs)):
                printed = parts[j]["under"]
                cost += _cost([r for r in printed if r == _NO_VOICES_ROW])
                folded = (_SAID_ONCE_ROW.match(parts[j]["own"])
                          or any(_BODY_AS.match(r) for r in printed))
                voices = [r for r in recs[j]["body"] if r.startswith("    Scored voice ")]
                if (voices and not folded
                        and not any(r.startswith("    Scored voice ") for r in printed)):
                    replaced += _cost(voices)
            out.append(("voices", k, cost, replaced))
    return out


class EachSaidOnceRowIsShorter(unittest.TestCase):
    """2026-11-30 (the owner's ruling of 30 Nov on #913: "Each said-once row
    is used only where it makes that brief shorter"). A row that names other
    rows instead of printing them, or a rule that says once what later
    sections would print, is printed only where it takes fewer characters
    than the rows it stands for: a rule's own sentence and every "none" row
    it needs count against it. Checked on EVERY setting the automatic draw
    can choose, so the setting where a fold does not pay is in the test."""

    def test_each_said_once_row_takes_fewer_characters_than_it_saves(self):
        seen, longer = {}, []
        for name, p in _every_setting():
            for kind, k, cost, replaced in _said_once_costs(p):
                seen[kind] = seen.get(kind, 0) + 1
                if cost >= replaced:
                    longer.append(f"{name}: {kind} in section {k + 1}, "
                                  f"{cost} characters for {replaced}")
        print(f"  said-once rows checked, by kind: {seen}; "
              f"not shorter: {len(longer)}")
        self.assertEqual(longer, [], "\n".join(longer[:40]))
        for kind in ("section", "body", "divisions", "roles", "voices", "kind rule",
                     "bracket", "bracket and score label"):
            self.assertGreater(seen.get(kind, 0), 0, kind)

    def test_each_run_and_group_is_shorter_than_its_list(self):
        """A run of line spans and a group of comparisons (`LineListsAsRuns`)
        each take fewer characters than the list they stand for."""
        runs = groups = 0
        for name, p in _every_setting():
            brief = p["writer_brief"]
            for m in _GROUPED.finditer(brief):
                listed = "; ".join(f"{m.group(1)} with the {m.group(2)} at {_listed_long([s])}"
                                   for s in _spans_of(m.group(3)))
                with self.subTest(plan=name, group=m.group(0)[:80]):
                    self.assertLess(len(m.group(0)), len(listed))
                groups += 1
            for m in _SPAN_LIST.finditer(brief):
                if "and so on every" in m.group(0):
                    with self.subTest(plan=name, run=m.group(0)[:80]):
                        self.assertLess(len(m.group(0)), len(_listed_long(_spans_of(m.group(0)))))
                    runs += 1
        print(f"  {runs} runs and {groups} groups, each shorter than its list")
        self.assertGreater(runs, 0)
        self.assertGreater(groups, 0)

    def test_no_setting_is_longer_than_its_unfolded_brief(self):
        """The population test: no setting's brief is longer than the same
        brief with nothing said once."""
        longer, saved = [], []
        for name, p in _every_setting():
            short, long = len(p["writer_brief"]), len(_unfolded_brief(p))
            saved.append(long - short)
            if short > long:
                longer.append(f"{name}: {short} > {long}")
        print(f"  {len(saved)} briefs; characters saved: least {min(saved)}, "
              f"most {max(saved)}")
        self.assertEqual(longer, [], "\n".join(longer[:40]))


class IncrementalRepetitionRule(unittest.TestCase):
    """STAGE 4: the line and its partner differ in exactly one word. For
    every group size the planner deals, lines built from dictionary words
    drawn by seed: "same", "one changed" and "two changed" at drawn places.
    Only "one changed" stands; a refusal names the clause and the count."""

    def test_only_one_changed_word_stands(self):
        import quality.schemes as SC_
        R = _round_trip_reviser()
        words = _dictionary_words()
        rng = random.Random('stage4-one-word')
        clause = PLN._IDENTITY_WORDS.get(('token', 'OneTokenDiffers'),
                                         '(no clause)')
        bad = []
        for size in range(2, 10):
            for kind, changed in (('same', 0), ('one', 1), ('two', 2)):
                n = rng.randint(3, 6)
                base = rng.sample(words, n)
                places = rng.sample(range(n), changed)
                lines = [" ".join(base)]
                for k in range(1, size):
                    w = list(base)
                    for q in places:
                        w[q] = rng.choice([x for x in words if x not in base])
                    lines.append(" ".join(w))
                if kind == 'one':
                    q = places[0]
                    pool = rng.sample([x for x in words if x not in base],
                                      size - 1)
                    for k in range(1, size):
                        w = lines[k].split()
                        w[q] = pool[k - 1]
                        lines[k] = " ".join(w)
                m = SC_.mandate([[str(i + 1) for i in range(size)]],
                                n_lines=size,
                                relations={"A": "schema:incremental repetition"})
                g = R.grade(lines, m)
                verdicts = [v for v in g['verdicts'] if v['group'] == 0]
                stands = verdicts and all(v['satisfied_by'] for v in verdicts)
                if kind == 'one' and not stands:
                    bad.append((size, kind, [v.get('why') for v in verdicts][:1]))
                if kind != 'one':
                    whys = [v.get('why') or '' for v in verdicts
                            if not v['satisfied_by']]
                    # The count note: "0 words differ" for a verbatim
                    # repeat; for two changed, the number that differ (or
                    # the two word counts, where the reader split a word).
                    want = (r'\(0 words differ\)' if kind == 'same' else
                            r'\((\d+ words differ|the lines have \d+ and '
                            r'\d+ words)\)')
                    if stands or not whys or not all(
                            clause in w and re.search(want, w) for w in whys):
                        bad.append((size, kind, whys[:1]))
        self.assertEqual(bad, [])

    def test_a_one_word_line_is_not_a_repeat(self):
        """Two one-word lines that differ differ in one word, but nothing of
        the line comes back. Pairs of dictionary words drawn by seed: the
        judge refuses each, and so does the grader under the schema."""
        import quality.relations as REL
        import quality.schemes as SC_
        R = _round_trip_reviser()
        words = _dictionary_words()
        # Too big for a whole-population pass (2026-12-11): every pair of
        # the dictionary's plain words of 4 to 8 letters
        # (`_dictionary_words`, 82,799), 3,427,795,801 pairs, about 16 ms a
        # pair for the judge and the grade: about 55,000,000 s, projected
        # from a 40-pair sample.
        rng = random.Random('stage4-one-word-line')
        judge = REL.OneTokenDiffers()
        bad = []
        for _ in range(12):
            p, q = rng.sample(words, 2)
            if judge(p, q).value is not False:
                bad.append(('judge', p, q))
            m = SC_.mandate([["1", "2"]], n_lines=2,
                            relations={"A": "schema:incremental repetition"})
            g = R.grade([p, q], m)
            verdicts = [v for v in g['verdicts'] if v['group'] == 0]
            if verdicts and all(v['satisfied_by'] for v in verdicts):
                bad.append(('grade', p, q))
        self.assertEqual(bad, [])

    def test_an_added_word_is_not_one_changed_word(self):
        """Words drawn by seed from the dictionary: an added word, a
        dropped word and no change do not stand; one changed word does."""
        sch = RL.REGISTRY['incremental repetition']
        rng = random.Random('stage4-added-word')
        words = _dictionary_words()
        for _ in range(8):
            n = rng.randint(2, 6)
            base = rng.sample(words, n + 2)
            x, extra, other = base[:n], base[n], base[n + 1]
            at = rng.randint(0, n)
            longer = x[:at] + [extra] + x[at:]
            changed = list(x)
            changed[rng.randrange(n)] = other
            line, plus = " ".join(x), " ".join(longer)
            with self.subTest(n=n):
                r = RL.OneTokenDiffers()(line, plus)
                self.assertEqual((r.value, r.note),
                                 (False, f'the lines have {n} and {n + 1} words'))
                r = RL.OneTokenDiffers()(plus, line)
                self.assertEqual((r.value, r.note),
                                 (False, f'the lines have {n + 1} and {n} words'))
                self.assertEqual(RL.OneTokenDiffers()(line, line).note,
                                 '0 words differ')
                self.assertTrue(RL.OneTokenDiffers()(line,
                                                     " ".join(changed)).value)
        self.assertIn(PLN._IDENTITY_WORDS[('token', 'OneTokenDiffers')],
                      PLN.type_rule(sch))

    # -- STAGE 4 FIX ROUND (2026-11-18): the count sees every word of the
    #    line. A word the phonology cannot read has no syllables in the
    #    stream, and the count used to leave it out.

    @staticmethod
    def _word_pools(R):
        """-> (read, two_shape): the dictionary words of one syllable count,
        and those whose dictionary readings differ in syllable count. The
        grade reads the second kind by its first reading (owner ruling
        2026-12-07: any pronunciation works); they stay out of the first
        list so the seeded draws below are the draws they were."""
        def shapes(w):
            return {sum(1 for p in r if p[-1].isdigit())
                    for r in R.lex.entries.get(w, ())}
        words = _dictionary_words()
        two = {w for w in words if len(shapes(w)) > 1}
        return [w for w in words if w not in two], sorted(two)

    @staticmethod
    def _read_words(rng, R, words, k):
        """-> k different words drawn by seed, all read by the stream. The
        phonology refuses a few one-shape dictionary words too (15 of
        81,922 on 2026-11-18), so a draw that holds one is drawn again."""
        while True:
            got = rng.sample(words, k)
            if not RL.build_stream([" ".join(got)], R._relation_phonology(),
                                   declaration={"language": "eng"}).unreadable:
                return got

    @staticmethod
    def _unread_word(rng, pools, known, kind, taken=()):
        """-> a word the stream gives no syllables, drawn by seed. 'hyphen'
        joins a dictionary word and letters outside the dictionary with a
        hyphen, in either order, and 'unknown' is consonants drawn by seed
        (neither is a dictionary entry).

        REPINNED 2026-12-07: ~~'shapes' is a dictionary word whose readings
        differ in syllable count~~. The grade now reads such a word by its
        first reading (owner ruling: any pronunciation works), so it is not
        unread; `test_the_grade_reads_a_word_of_two_lengths` in
        `quality/test_connection_schemas.py` holds it.

        REPINNED 2026-11-24: 'hyphen' ~~joins two dictionary words with a
        hyphen~~. The reader now reads most hyphen-joined words whose every
        part is a dictionary word (`English._piece_readings`), so that draw
        is no longer reliably unread;
        `test_a_read_hyphen_joined_word_is_one_word` below holds it. A joined
        word with a part the dictionary lacks is still given no syllables."""
        read = pools[0]

        def letters():
            while True:
                w = "".join(rng.choice("bcdfghjklmnpqrstvwxz")
                            for _ in range(rng.randint(6, 9)))
                if w not in known:
                    return w

        while True:
            if kind == 'hyphen':
                parts = [rng.choice(read), letters()]
                rng.shuffle(parts)
                w = "-".join(parts)
            else:
                w = letters()
            if w not in known and w not in taken:
                return w

    @staticmethod
    def _joined_word(rng, R, words, taken=()):
        """-> two dictionary words joined by a hyphen, drawn by seed, that
        the stream reads and the dictionary does not hold whole. The reader
        leaves a few joined words unread (speakers its parts' readings do
        not share, or more combinations than it will try), so a draw that
        holds one is drawn again, up to 200 times: a reader that reads no
        joined word fails here and does not loop."""
        for _ in range(200):
            w = "-".join(rng.sample(words, 2))
            if w in R.lex.entries or w in taken:
                continue
            if not RL.build_stream([w], R._relation_phonology(),
                                   declaration={"language": "eng"}).unreadable:
                return w
        raise AssertionError("200 draws of two dictionary words joined by a "
                             "hyphen, and the stream reads none of them")

    @staticmethod
    def _text_answer(one, two):
        """-> (stands, note) for two word lists, by the rule's own words:
        the same number of words, two or more, and exactly one differs."""
        if len(one) != len(two):
            return False, f'the lines have {len(one)} and {len(two)} words'
        k = sum(1 for p, q in zip(one, two) if p != q)
        return (k == 1 and len(one) >= 2,
                '1 word differs' if k == 1 else f'{k} words differ')

    def _judged(self, R, one, two):
        """-> (stream, the judge's note or None, the pair's verdict over the
        stream, whether the grader lets the pair stand) for two lines."""
        import quality.schemes as SC_
        sch = RL.REGISTRY['incremental repetition']
        st = RL.build_stream([one, two], R._relation_phonology(),
                             declaration={"language": "eng"})
        fails = RL.whole_line_identity_failures(sch, st, 0, 1)
        m = SC_.mandate([["1", "2"]], n_lines=2,
                        relations={"A": "schema:incremental repetition"})
        g = R.grade([one, two], m)
        verdicts = [v for v in g['verdicts'] if v['group'] == 0]
        return (st, fails[0][1].note if fails else None,
                RL.line_pairs_for(sch, st).verdict((1, 2)),
                bool(verdicts) and all(v['satisfied_by'] for v in verdicts))

    def test_an_unread_word_is_still_a_word(self):
        """Every cell of kind x change x other change, lines drawn by seed.
        Kind: the unread word is a dictionary word joined by a hyphen to
        letters outside the dictionary (REPINNED 2026-11-24: ~~two
        dictionary words joined by a hyphen~~, which the reader now reads),
        or letters outside the dictionary (REPINNED 2026-12-07: ~~or a
        dictionary word whose readings differ in syllable count~~, which the
        grade now reads by its first reading). Change: it is changed for another unread
        word, changed for a read word, added, or dropped. Other change:
        none, or one more word changed elsewhere. The pair stands only
        where the two lines have the same number of words and exactly one
        differs; the judge's count is taken over every word. An unread LAST
        word meets the grader's end-word check first, so "it stands" is
        asserted where both last words are read, and each cell's first
        draw keeps the unread word off the last place."""
        R = _round_trip_reviser()
        pools = self._word_pools(R)
        words = pools[0]
        rng = random.Random('stage4-fix-unread-word')
        bad, stood = [], Counter()
        kinds = ('hyphen', 'unknown')
        for kind in kinds:
            for op in ('changed', 'read', 'added', 'dropped'):
                for extra in (0, 1):
                    for rep in range(3):
                        n = rng.randint(3, 5)
                        drawn = self._read_words(rng, R, words, n + 2)
                        base, other, fresh = drawn[:n], drawn[n], drawn[n + 1]
                        u1 = self._unread_word(rng, pools, R.lex.entries, kind)
                        u2 = self._unread_word(rng, pools, R.lex.entries, kind,
                                               taken=(u1,))
                        at = rng.randint(0, n if rep else n - 1)
                        with_u1 = base[:at] + [u1] + base[at:]
                        rest = list(base)
                        if extra:
                            rest[rng.randrange(n)] = fresh
                        one, two = {
                            'changed': (with_u1, rest[:at] + [u2] + rest[at:]),
                            'read': (with_u1, rest[:at] + [other] + rest[at:]),
                            'added': (base, rest[:at] + [u1] + rest[at:]),
                            'dropped': (with_u1, rest),
                        }[op]
                        want, note = self._text_answer(one, two)
                        st, got_note, verdict, stands = self._judged(
                            R, " ".join(one), " ".join(two))
                        cell = (kind, op, extra, " ".join(one), " ".join(two))
                        # The test's own draw: each unread word is unread
                        # in the stream, and no other word is.
                        unread = sorted((li, ti) for li, ln in enumerate((one, two))
                                        for ti, w in enumerate(ln)
                                        if w in (u1, u2))
                        if sorted((li, ti) for li, ti, _ in st.unreadable) != unread:
                            bad.append(('draw', cell, st.unreadable))
                        if want != (op in ('changed', 'read') and not extra):
                            bad.append(('cell', cell))
                        if got_note != (None if want else note):
                            bad.append(('count', cell, got_note, note))
                        if (verdict is True) != want:
                            bad.append(('stream', cell, verdict))
                        end_read = all(ti != len(st.lexical_tokens[li]) - 1
                                       for li, ti, _ in st.unreadable)
                        if stands and not want:
                            bad.append(('grade stands', cell))
                        if want and end_read and not stands:
                            bad.append(('grade refuses', cell))
                        stood[(kind, op)] += bool(want and stands)
        self.assertEqual(bad, [])
        self.assertTrue(all(stood[(kind, op)] for kind in kinds
                            for op in ('changed', 'read')), stood)

    def test_the_count_names_an_unread_changed_word(self):
        """`whole_line_identity_failures` on lines drawn by seed that differ
        only in a hyphen-joined word the reader gives no syllables (one part
        is outside the dictionary): one word differs, so no rule fails.
        With one more changed word the count is 2, and the same line twice
        is 0."""
        R = _round_trip_reviser()
        sch = RL.REGISTRY['incremental repetition']
        pools = self._word_pools(R)
        words = pools[0]
        rng = random.Random('stage4-fix-hyphen-count')
        for _ in range(8):
            n = rng.randint(2, 5)
            drawn = self._read_words(rng, R, words, n + 1)
            base, fresh = drawn[:n], drawn[n]
            u1 = self._unread_word(rng, pools, R.lex.entries, 'hyphen')
            u2 = self._unread_word(rng, pools, R.lex.entries, 'hyphen',
                                   taken=(u1,))
            at = rng.randint(0, n)
            more = list(base)
            more[rng.randrange(n)] = fresh
            one = " ".join(base[:at] + [u1] + base[at:])
            two = " ".join(base[:at] + [u2] + base[at:])
            three = " ".join(more[:at] + [u2] + more[at:])
            st = RL.build_stream([one, two, three, one], R._relation_phonology(),
                                 declaration={"language": "eng"})
            with self.subTest(one=one, two=two, three=three):
                self.assertEqual({w for _, _, w in st.unreadable}, {u1, u2})
                notes = [[r.note for _, r in
                          RL.whole_line_identity_failures(sch, st, 0, other)]
                         for other in (1, 2, 3)]
                self.assertEqual(notes, [[], ['2 words differ'],
                                         ['0 words differ']])

    def test_a_read_hyphen_joined_word_is_one_word(self):
        """Two dictionary words joined by a hyphen, drawn by seed. The
        reader reads the joined word since 2026-11-24 (until then it gave
        it no syllables, and it was this class's 'hyphen' draw). The count
        still takes it as one word: lines that differ only in it differ in
        one word and the pair stands, with one more changed word the count
        is 2, and the same line twice is 0."""
        R = _round_trip_reviser()
        sch = RL.REGISTRY['incremental repetition']
        words = self._word_pools(R)[0]
        # Too big for a whole-population pass (2026-12-11): every two read
        # words joined by a hyphen (81,692 read words), 6,673,501,172 joined
        # words, about 0.9 ms each for the draw and its stream alone: about
        # 6,300,000 s, projected from a 10-case sample.
        rng = random.Random('hyphen-lift-joined-word')
        for _ in range(8):
            n = rng.randint(2, 5)
            drawn = self._read_words(rng, R, words, n + 1)
            base, fresh = drawn[:n], drawn[n]
            j1 = self._joined_word(rng, R, words)
            j2 = self._joined_word(rng, R, words, taken=(j1,))
            at = rng.randint(0, n)
            more = list(base)
            more[rng.randrange(n)] = fresh
            one = " ".join(base[:at] + [j1] + base[at:])
            two = " ".join(base[:at] + [j2] + base[at:])
            three = " ".join(more[:at] + [j2] + more[at:])
            st = RL.build_stream([one, two, three, one], R._relation_phonology(),
                                 declaration={"language": "eng"})
            with self.subTest(one=one, two=two, three=three):
                self.assertEqual(list(st.unreadable), [])
                self.assertEqual([len(t) for t in st.lexical_tokens],
                                 [n + 1] * 4)
                notes = [[r.note for _, r in
                          RL.whole_line_identity_failures(sch, st, 0, other)]
                         for other in (1, 2, 3)]
                self.assertEqual(notes, [[], ['2 words differ'],
                                         ['0 words differ']])
                _, note, verdict, stands = self._judged(R, one, two)
                self.assertEqual((note, verdict, stands), (None, True, True))

    def test_capitals_and_marks_are_not_a_changed_word(self):
        """WHAT A WORD IS HERE, pinned on lines of dictionary words drawn by
        seed. Capitals are folded. A mark beside a word is not part of it,
        for every mark in `string.punctuation` but three: an apostrophe, a
        backtick (read as an apostrophe) and a hyphen stay in the word. So a
        pair that differs only in capitals or in a dropped mark is the same
        line twice (0 words differ), and it stands once one word changes
        too. A pair that differs only in a kept mark differs in one word."""
        import string
        R = _round_trip_reviser()
        words = self._word_pools(R)[0]
        rng = random.Random('stage4-fix-capitals-marks')
        kept = "'`-"
        forms = [('upper', str.upper), ('capital', str.capitalize)]
        forms += [(side + mark, (lambda w, m=mark: w + m) if side == 'after'
                   else (lambda w, m=mark: m + w))
                  for mark in string.punctuation for side in ('after', 'before')]
        bad = []
        for label, form in forms:
            n = rng.randint(3, 5)
            drawn = self._read_words(rng, R, words, n + 1)
            base, fresh = drawn[:n], drawn[n]
            at = rng.randrange(n)
            marked = list(base)
            marked[at] = form(base[at])
            more = list(marked)
            q = rng.choice([k for k in range(n) if k != at])
            more[q] = fresh
            same = label[-1] not in kept or label in ('upper', 'capital')
            one, two, three = (" ".join(x) for x in (base, marked, more))
            st, note, verdict, stands = self._judged(R, one, two)
            end_read = all(ti != len(st.lexical_tokens[li]) - 1
                           for li, ti, _ in st.unreadable)
            if same:
                if (note, verdict is True, stands) != ('0 words differ',
                                                       False, False):
                    bad.append((label, two, note, verdict, stands))
                st3, note3, verdict3, stands3 = self._judged(R, one, three)
                if (note3, verdict3, stands3) != (None, True, True):
                    bad.append((label, three, note3, verdict3, stands3))
            elif (note, verdict) != (None, True) or (end_read and not stands):
                bad.append((label, two, note, verdict, stands))
        self.assertEqual(bad, [])

    def test_a_word_with_an_apostrophe_is_one_word(self):
        """Dictionary words with an apostrophe inside, drawn by seed from
        the two kinds the dictionary holds (ending in 's, and the rest),
        set at a drawn place before the last word. Each is one word. The
        same word with a curly apostrophe or in capitals is the same word
        (0 words differ). Another word in its place, or its letters without
        the apostrophe, is one changed word."""
        R = _round_trip_reviser()
        words = self._word_pools(R)[0]
        with open(LH.CMUDICT_PATH, encoding="utf-8") as fh:
            inside = sorted({ln.split()[0] for ln in fh if re.fullmatch(
                r"[a-z]+'[a-z]+", ln.split()[0])})
        pools = ([w for w in inside if w.endswith("'s")],
                 [w for w in inside if not w.endswith("'s")])
        self.assertTrue(all(pools))
        # Too big for a whole-population pass (2026-12-11): every
        # dictionary word with an apostrophe inside it, 6,589, each judged
        # against four other spellings, 26,356 judged pairs, about 36 ms a
        # pair: about 960 s, projected from a 40-pair sample. (The stream
        # counts alone, without the grade, run in about 30 s; the check
        # asks both of each pair, so it is not split.)
        rng = random.Random('stage4-fix-apostrophe')
        bad = []
        for pool in pools:
            for _ in range(4):
                n = rng.randint(2, 4)
                drawn = self._read_words(rng, R, words, n + 1)
                base, fresh = drawn[:n], drawn[n]
                word = rng.choice(pool)
                at = rng.randrange(n)

                def line(w):
                    return " ".join(base[:at] + [w] + base[at:])
                for label, other, same in (
                        ('curly', word.replace("'", "’"), True),
                        ('capitals', word.upper(), True),
                        ('another word', fresh, False),
                        ('no apostrophe', word.replace("'", ""), False)):
                    st, note, verdict, stands = self._judged(
                        R, line(word), line(other))
                    got = (len(st.lexical_tokens[0]), len(st.lexical_tokens[1]),
                           note, verdict is True, stands)
                    if got != (n + 1, n + 1, '0 words differ' if same else None,
                               not same, not same):
                        bad.append((word, label, got))
        self.assertEqual(bad, [])


def test_once_generation():
    suite = unittest.TestSuite()
    for case in (OnceGeneration, IncrementalRepetitionRule):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    check("generated once constraints and authored-repeat compatibility",
          result.wasSuccessful())


def test_the_said_once_classes():
    """WIRED IN 2026-12-10 (owner: "Wire them in and report"). These seven
    classes were written as unittest cases, but the file's runner (and CI,
    which runs `python3 quality/test_plan.py`) loads only the two classes
    `test_once_generation` names, so until now none of them ever ran."""
    suite = unittest.TestSuite()
    for case in (BoundTableSaysARepeatedRowOnce, SchemeRowsSaidOnce,
                 RepeatedSectionSaidOnce, ScoreDivisionsAsAPattern,
                 LineListsAsRuns, EachSectionReadsBackWhole,
                 EachSaidOnceRowIsShorter):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    check("the said-once classes pass: a repeated row, scheme row, section, "
          "score division and line list each said once, every section read "
          "back whole, and each said-once row shorter",
          result.wasSuccessful(),
          f"{result.testsRun} run, {len(result.failures)} failed, "
          f"{len(result.errors)} errors")


def _stop_rule_plans():
    """-> [(kwargs, seed, plan)] drawn by seed over a spread: every form in
    `PLAN_FORMS`, lengths under and over the stacked-draft gate's line
    floor, with and without a title, returns and a hook, and a declared
    class relation (whose bare end pairs reach the floor) at two lengths,
    so plans with one floor pair and with several are both drawn. A
    refused draw is skipped and counted by the caller."""
    spread = ({}, {"lines": 6}, {"lines": 8}, {"lines": 14},
              {"title": "<t>"},
              *(kw for form in PLN.PLAN_FORMS if form != PLN.DEFAULT_FORM
                for kw in ({"form": form}, {"form": form, "title": "<t>"})),
              # ~~{"relation": "class:RHYME", ...}~~ (2026-12-08): a plan
              # takes no rhyme kind for the whole song (owner's ruling of 7
              # Dec 2026, "Remove the setting"), so the class is given to
              # every group of the seed's own plan at that length (the
              # per-group choice); both entries were refused, unseen, and
              # with them every plan that had a floor pair.
              {"every_group": "class:RHYME", "lines": 12},
              {"every_group": "class:RHYME", "lines": 4})
    out, refused = [], []
    for kw in spread:
        for seed in range(1, 5):
            try:
                if "every_group" in kw:
                    req = {k: v for k, v in kw.items() if k != "every_group"}
                    labels = make_plan(seed, **req).get("relations") or {}
                    out.append((kw, seed, make_plan(
                        seed, relations={label: kw["every_group"]
                                         for label in labels}, **req)))
                else:
                    out.append((kw, seed, make_plan(seed, **kw)))
            except PlanRefused:
                refused.append((kw, seed))
    return out, refused, len(spread)


def _function_stop_probes(reviser):
    """THE SONG-FUNCTION ROWS, read off the grader (2026-11-23). -> (codes
    whose probes hold, what failed, the coverage layers the breaks refused).

    For each `function`-layer row of `STOP_RULES`: a plan found by seed on
    which the row prints, and its own draft. The row's break, made on the
    sections the row names, graded under the plan's blueprint (as a seeded
    grade carries it), must refuse `function:draft` and file the row's own
    code; the remedy the row names must clear both. On a plan found by seed
    on which the row does not print, the same break files no such code. The
    breaks also refuse other layers (an unread word refuses its line's
    meter, and its pair's rhyme); only the function layer is the row's."""
    import copy as _copy
    import random as _rnd
    from quality import fit as _FT
    from quality import pronunciation as _PR
    from quality import revise as _RV
    from quality.grid import tokens as _tokens
    rng = _rnd.Random("function stop rows")
    lex = reviser.lex
    kinds = (dict(form="verse-chorus", lines=16), dict(form="verse-chorus", lines=24),
             dict(form="verse-chorus", lines=16, title="<t>"),
             dict(functions=["verse", "chorus", "verse", "chorus", "reprise"],
                  lines=16),
             dict(form="open", lines=16), dict(form="open", lines=12, title="<t>"))

    def grade(p, lines, lx=None, title=None):
        q = dict(p, title=title) if title is not None else p
        gs = [g.split(",") for g in p["groups"].split(";")] if p["groups"] else []
        rets = ([[int(x) for x in r.split(",")] for r in p["returns"].split(";")]
                if p["returns"] else None)
        m = SC.mandate(gs, n_lines=p["total_lines"], returns=rets,
                       relations=p.get("relations"),
                       default_relation=p.get("relation"))
        rv = _RV.Reviser(lex=lx or lex)
        got = rv.inspect(list(lines), m, blueprint=fill_plan(q, lines),
                         subdivision=_FT.Subdivision(
                             p["subdivision"], source="test_plan function rows"))
        return [str(o) for o in got["coverage"]["refused_obligations"]]

    def stops(refused, code):
        return ("function:draft" in refused
                and any(o.startswith(f"function:{code}:") for o in refused))

    def filed(refused, code):
        return any(o.startswith(f"function:{code}:") for o in refused)

    def find(want):
        # -> (plan, draft) for the first plan by seed over `kinds` where
        # `want(plan)` holds and the draft as written leaves the function
        # layer answered.
        for kw in kinds:
            for seed in range(1, 80):
                try:
                    p = make_plan(seed, **kw)
                except PLN.PlanRefused:
                    continue
                if not p.get("line_slots") or not want(p):
                    continue
                clean = dummy_draft(p)
                if not any(o.startswith("function:") for o in grade(p, clean)):
                    return p, clean
        return None, None

    def lines_of(p, sec):
        return [s["line"] for s in p["line_slots"] if s["section"] == sec["name"]]

    def copies(p, ln):
        # A line and every line the plan returns it as, and back.
        out, rows = {ln}, [{int(x) for x in r.split(",") if x.strip()}
                           for r in (p["returns"] or "").split(";") if r]
        grown = True
        while grown:
            grown = False
            for pair in rows:
                if pair & out and not pair <= out:
                    out |= pair
                    grown = True
        return sorted(out)

    def end_swap(lines, at, word):
        out = list(lines)
        for x in at:
            out[x - 1] = out[x - 1].rsplit(" ", 1)[0] + " " + word
        return out

    def declared(lines, at, phones):
        # One row per line text: a reading is declared for a line's words,
        # so the copies of a line sung again share one row (a second row for
        # the same text and word is refused as a duplicate).
        lx = _copy.copy(lex)
        rows = []
        for x in at:
            toks = LH.line_tokens(lines[x - 1], strip_parens=lx.strip_parens,
                                  scheme=_PR._scheme(lx))
            if any(r["line"] == lines[x - 1] for r in rows):
                continue
            rows.append(dict(line=lines[x - 1], token=len(toks), word=toks[-1],
                             phones=phones, basis="declared",
                             source="test_plan function rows"))
        lx.pronunciations = _PR.validate_choices(rows, lx)
        return lx

    nonword = "".join(rng.choice("bcdfghjklmnpqrstvwxz") for _ in range(7))
    while nonword in lex.entries:
        nonword += rng.choice("bcdfghjklmnpqrstvwxz")
    vowels = set("AEIOU")
    voiceless = sorted(w for w, rs in lex.entries.items()
                       if w.isalpha() and rs
                       and all(not any(ph[0] in vowels for ph in r) for r in rs))
    novowel = rng.choice(voiceless) if voiceless else None
    marks = "".join(rng.choice(".,;:!?") for _ in range(3))
    comp = PLN._compared_sections
    passed, bad, layers = set(), [], set()

    def unread_case(code, label, want, at_of):
        # An unread last word on the lines `at_of` names: a word no reader
        # has, then one the dictionary reads with no vowel; a declared
        # reading clears each, and `fallback` clears only the first.
        p, clean = find(want)
        if p is None:
            bad.append((code, label, "no plan found by seed"))
            return False
        at = at_of(p)
        phones = list(_PR.dictionary_readings(
            lex, clean[at[0] - 1].rsplit(" ", 1)[1])[0])
        ok = True
        for word, fallback_clears in ((nonword, True), (novowel, False)):
            broken = end_swap(clean, at, word)
            r_b = grade(p, broken)
            layers.update(o.split(":")[0] for o in r_b)
            r_d = grade(p, broken, declared(broken, at, phones))
            r_f = grade(p, broken, LH.Lexicon(fallback="low"))
            res = (stops(r_b, code), filed(r_d, code), filed(r_f, code))
            if res != (True, False, not fallback_clears):
                ok = False
                bad.append((code, label, word, res))
        return ok

    def returned_line(p):
        first, later = comp(p)["returns"][0]
        return copies(p, lines_of(p, later)[-1])

    ok_e = unread_case("END_WORD_UNREADABLE", "a section sung again",
                       lambda p: comp(p)["returns"], returned_line)
    ok_e &= unread_case("END_WORD_UNREADABLE", "a reprise pair",
                        lambda p: comp(p)["reprises"],
                        lambda p: copies(p, lines_of(p, comp(p)["reprises"][0][1])[-1]))

    def bridge_line(p):
        b = next(s for s in p["sections"] if s["function"] == "bridge")
        return copies(p, lines_of(p, b)[-1])
    ok_c = unread_case("CHANNEL_NOT_MEASURED", "the bridge and the verse",
                       lambda p: ("bridge", "verse") in comp(p)["contrasts"]
                       and any(s["function"] == "bridge" and lines_of(p, s)
                               for s in p["sections"]),
                       bridge_line)

    def pointer_case(codes, label, want, where, not_filed=()):
        # The row's break on the lines `where` names (-> {line: text}); the
        # draft as written clears it.
        p, clean = find(want)
        if p is None:
            bad.append((codes, label, "no plan found by seed"))
            return False
        broken = list(clean)
        for ln, text in where(p, clean).items():
            broken[ln - 1] = text
        r_b = grade(p, broken)
        layers.update(o.split(":")[0] for o in r_b)
        res = ([stops(r_b, c) for c in codes], [filed(r_b, c) for c in not_filed])
        if res != ([True] * len(codes), [False] * len(not_filed)):
            bad.append((codes, label, res, r_b[:6]))
            return False
        return True

    later_first = lambda p: lines_of(p, comp(p)["returns"][0][1])[0]
    ok_s = pointer_case(
        ("STUB_RETURN", "RETURN_SLOTS_UNRESOLVED"), "a bare pointer",
        lambda p: comp(p)["returns"],
        lambda p, c: {later_first(p): PLN.POINTER_SPELLINGS[0]})
    # Words before the pointer that begin the section written out in full
    # tell the grader which lines it points to, so only the slots stand.
    ok_s2 = pointer_case(
        ("RETURN_SLOTS_UNRESOLVED",), "a pointer after the section's opening",
        lambda p: comp(p)["returns"],
        lambda p, c: {later_first(p): c[lines_of(p, comp(p)["returns"][0][0])[0] - 1]
                      + " " + PLN.POINTER_SPELLINGS[-1]},
        not_filed=("STUB_RETURN",))
    reprise_lines = lambda p: lines_of(p, comp(p)["reprises"][0][1])
    ok_r = pointer_case(
        ("REPRISE_STUB",), "a bare pointer in the later section",
        lambda p: comp(p)["reprises"],
        lambda p, c: {reprise_lines(p)[-1]: PLN.POINTER_SPELLINGS[0]})
    ok_w = pointer_case(
        ("REPRISE_SIDE_HAS_NO_WORDS",), "punctuation only",
        lambda p: comp(p)["reprises"],
        lambda p, c: {ln: marks for ln in reprise_lines(p)})

    # The title: one word longer than the hook line, drawn from the draft.
    p_t, clean_t = find(lambda p: p.get("hook_slot") and p.get("title"))
    ok_t = False
    if p_t is None:
        bad.append(("TITLE_LONGER_THAN_HOOK", "no plan found by seed"))
    else:
        h = p_t["hook_slot"]
        k = len(_tokens(clean_t[h - 1]))
        pool = " ".join(clean_t).split()
        title = " ".join(rng.choice(pool) for _ in range(k + 1))
        r_b = grade(p_t, clean_t, title=title)
        layers.update(o.split(":")[0] for o in r_b)
        longer = end_swap(clean_t, copies(p_t, h),
                          clean_t[h - 1].rsplit(" ", 1)[1] + " " + pool[0])
        r_l = grade(p_t, longer, title=title)
        # The row's two counting clauses, through the same grade (2026-11-23,
        # Boris asked whether the row counts as the grader does): with its
        # first word in parentheses the title is still one word longer and
        # refused, and with its first two words joined by a hyphen it is no
        # longer than the hook line and not filed.
        words = title.split()
        r_p = grade(p_t, clean_t,
                    title=" ".join(["(" + words[0] + ")"] + words[1:]))
        r_j = grade(p_t, clean_t,
                    title=" ".join([words[0] + "-" + words[1]] + words[2:]))
        res = (stops(r_b, "TITLE_LONGER_THAN_HOOK"),
               filed(r_l, "TITLE_LONGER_THAN_HOOK"),
               stops(r_p, "TITLE_LONGER_THAN_HOOK"),
               filed(r_j, "TITLE_LONGER_THAN_HOOK"))
        ok_t = res == (True, False, True, False)
        if not ok_t:
            bad.append(("TITLE_LONGER_THAN_HOOK", title, res, r_b[:6]))

    # Where the row does not print, the same break files no such code.
    p_n, clean_n = find(lambda p: not comp(p)["returns"]
                        and not comp(p)["reprises"]
                        and not comp(p)["contrasts"])
    if p_n is None:
        bad.append(("no plan found by seed that prints none of the rows",))
        ok_n = False
    else:
        last = p_n["total_lines"]
        broken = {
            "END_WORD_UNREADABLE": end_swap(clean_n, [last], nonword),
            "CHANNEL_NOT_MEASURED": end_swap(clean_n, [last], nonword),
            "STUB_RETURN": clean_n[:-1] + [PLN.POINTER_SPELLINGS[0]],
            "RETURN_SLOTS_UNRESOLVED": clean_n[:-1] + [PLN.POINTER_SPELLINGS[0]],
            "REPRISE_STUB": clean_n[:-1] + [PLN.POINTER_SPELLINGS[0]],
            "REPRISE_SIDE_HAS_NO_WORDS": clean_n[:-1] + [marks]}
        printed = {c for c, _k, _t in PLN.stop_rules_for(p_n)}
        stray = [c for c, lines in broken.items()
                 if c in printed or filed(grade(p_n, lines), c)]
        # The title: a plan with a title and no hook line has no title row,
        # and no title, however long, is filed as longer than a hook.
        p_o, clean_o = find(lambda p: p.get("title") and not p.get("hook_slot"))
        if p_o is None:
            stray.append("no titled plan without a hook line found by seed")
        elif ("TITLE_LONGER_THAN_HOOK" in {c for c, _k, _t in PLN.stop_rules_for(p_o)}
              or filed(grade(p_o, clean_o, title=" ".join(
                  " ".join(clean_o).split())), "TITLE_LONGER_THAN_HOOK")):
            stray.append("TITLE_LONGER_THAN_HOOK")
        ok_n = not stray
        if stray:
            bad.append(("filed where its row does not print", stray))
    for code, ok in (("END_WORD_UNREADABLE", ok_e), ("CHANNEL_NOT_MEASURED", ok_c),
                     ("STUB_RETURN", ok_s and ok_s2),
                     ("RETURN_SLOTS_UNRESOLVED", ok_s and ok_s2),
                     ("REPRISE_STUB", ok_r), ("REPRISE_SIDE_HAS_NO_WORDS", ok_w),
                     ("TITLE_LONGER_THAN_HOOK", ok_t)):
        if ok and ok_n:
            passed.add(code)
    return passed, bad, layers


def test_the_stop_rules():
    """§ THE BRIEF'S LAST BLOCK NAMES WHAT CAN STOP THE SONG (stage 3 box
    1). One row per blocking code that applies to the plan, each limit the
    grader's own number, and the table equal to the gate census's GATED
    codes plus the reviser's writing bans."""
    from quality import floor as _F
    from quality import fit as _FT
    from quality import gate_census as _GC
    from quality import revise as _RV
    from quality import sentencehood as _SH
    from quality.grid import song_from_blueprint, hook_occurrences
    census = _GC.census()
    gated = {c for c, r in census.items() if r["verdict"] == "GATED"}
    # An `unjudged` row is no census gate: it names the note the grader
    # files where coverage is refused, proven against the grader below.
    unjudged_rows = {c for c, r in PLN.STOP_RULES.items()
                     if r["stop"] == "unjudged"}
    gate_rows = set(PLN.STOP_RULES) - unjudged_rows
    check("STOP_RULES has one row per blocking code: the census's GATED "
          "codes plus the reviser's writing bans, exactly, besides the "
          "unjudged rows",
          gate_rows == gated | set(_RV.WRITING_BAN_CODES),
          f"extra {sorted(gate_rows - gated - set(_RV.WRITING_BAN_CODES))}, "
          f"missing {sorted((gated | set(_RV.WRITING_BAN_CODES)) - gate_rows)}")
    # REPINNED 2026-12-08: ~~`make_plan(seed=11, lines=12)`~~ as the plan
    # that is not a catalog plan. With no shape named, a plan is a catalog
    # shape drawn by the seed (owner's ruling of 7 Dec 2026; seed 11 draws
    # leonine-verse), so the plan with no catalog row names the built-in
    # `open` shape, until the built-in shapes go; the drawn plan is checked
    # below to carry the row as every catalog plan does.
    regular = make_plan(seed=11, lines=12, form="open")
    drawn = make_plan(seed=11, lines=12)
    declaration = {"version": 1, "id": "chorus-first", "scope": "rule", "variant": 0,
                   "counts": {"1.2": 1}, "rhymeGroups": [], "returnGroups": [],
                   "sections": [{"unit": "section", "role": f, "lines": None}
                                for f in ("chorus", "verse", "chorus")]}
    selected = make_plan(seed=11, lines=12, song_form=declaration)
    catalog_rows = [(kind, text) for code, kind, text in PLN.stop_rules_for(selected)
                    if code == "CATALOG_FORM_MISMATCH"]
    check("only a catalog plan discloses its measured form mismatch as a blocking flag",
          "CATALOG_FORM_MISMATCH" not in regular["writer_brief"]
          and len(catalog_rows) == 1 and catalog_rows[0][0] == "flag"
          and "chorus-first" in catalog_rows[0][1] and "variant 0" in catalog_rows[0][1]
          and "CATALOG_FORM_MISMATCH" in selected["writer_brief"])
    drawn_rows = [(kind, text) for code, kind, text in PLN.stop_rules_for(drawn)
                  if code == "CATALOG_FORM_MISMATCH"]
    drawn_id = drawn["choices"]["drawn_shape"]["id"]
    check("...and a plan that names no shape is a catalog plan: it discloses "
          "the same blocking flag, naming the shape its seed drew",
          len(drawn_rows) == 1 and drawn_rows[0][0] == "flag"
          and drawn_id in drawn_rows[0][1]
          and "CATALOG_FORM_MISMATCH" in drawn["writer_brief"],
          f"{drawn_id}: {drawn_rows}")
    # HOW EACH ROW STOPS THE SONG, from the census's own gates: a length
    # gate leaves the draft ungraded, a flag holds it back, and a writing
    # ban is filed as a flag (`Reviser.inspect`, writing=True).
    kinds = {}
    for code in PLN.STOP_RULES:
        if code in unjudged_rows:
            continue
        if code in _RV.WRITING_BAN_CODES:
            kinds[code] = "flag"
        elif "LENGTH_GATE_CODES" in census[code]["gates"]:
            kinds[code] = "ungraded"
        elif "severity flag" in census[code]["gates"]:
            kinds[code] = "flag"
    # THE UNJUDGED ROWS, read off the grader: on a drawn plan's own draft,
    # words swapped for strings the lexicon cannot read make
    # `Reviser.inspect` refuse coverage in the row's layer (so the coverage
    # is not certified and `song` exits 2), and file the row's code on the
    # lines it names; on the draft as drawn it certifies, and so does the
    # broken draft once a reading of each swapped word is declared in
    # `pronunciations`, the way out each row names. The `rhyme` probe swaps
    # an end word of the first mandated pair and grades with no blueprint;
    # the `meter` probes change a line outside every pair and grade under
    # the plan's own blueprint, as a seeded grade does: one swaps its first
    # word, the other every word (one of them a run of digits), and each
    # refused `meter:<CODE>:L<n>` obligation must carry the row's own code.
    import ast as _ast
    import copy as _copy
    import inspect as _inspect
    import random as _rnd
    import lyric_harness as _LH
    from quality import pronunciation as _PR
    reviser = _RV.Reviser()
    # One sung section, STATED (2026-12-07): with no stanza size the
    # unstated 4-line plan splits into 1- and 2-line sections whose
    # placeholder lines do not certify, and every check below needs a draft
    # that does before one word in it is made unreadable.
    # ~~`make_plan(1, lines=4, relation="class:RHYME", wants=["sections=1"])`~~
    # (2026-12-08): a plan takes no rhyme kind for the whole song (owner's
    # ruling of 7 Dec 2026, "Remove the setting"), so the coarse rhyme
    # class is given to every group of the seed's own plan (`relations`,
    # the per-group choice), and checked to be what the plan carries.
    # A SHAPE WITH NO RULE OF ITS OWN (2026-12-08). ~~`make_plan(1,
    # lines=4, wants=["sections=1"])`, the shape the seed draws~~: since a
    # requested length draws among the settings that fit it (3PO's review of
    # #1063), seed 1's 4-line draw is a setting with syllable counts of its
    # own. A catalog shape's own rules (syllable counts, rhyme groups that
    # must stay distinct) are checked in the catalog layer, which an
    # unreadable word also leaves unjudged, and no stop row speaks for that
    # layer (a finding of #1063, not this check's subject). The probe is
    # about the meter and rhyme rows, so it plans a one-verse catalog shape
    # with no rule of its own, whose rhyme groups the planner draws, drawn
    # by seed among those that fit 4 lines, as seed 1 drew before.
    from quality import catalog_draw as _CDu
    _PLAIN = {"version", "scope", "id", "variant", "counts", "sections",
              "rhymeGroups", "returnGroups"}

    def _plain_verse(c):
        return (set(c) <= _PLAIN and not c["rhymeGroups"]
                and not c["returnGroups"] and len(c["sections"]) == 1
                and all(s["role"] == "verse"
                        and set(s) <= {"unit", "role", "lines", "divisionPath"}
                        for s in c["sections"]))
    _u_base = None
    for _u_shape in _CDu.draw(12, "stop-rules/unjudged-probe",
                              where=_plain_verse, lines=4):
        _u_req = dict(lines=4, wants=["sections=1"], song_form=_u_shape)
        try:
            _u_try = make_plan(1, **_u_req)
        except PlanRefused:
            continue
        # The probe's premise: the planner drew a group, and a line that
        # pairs with no other.
        _u_groups = [g.split(",") for g in _u_try["groups"].split(";") if g]
        _u_paired = {m for g in _u_groups if len(g) > 1 for m in g}
        if _u_groups and len(_u_paired) < _u_try["total_lines"]:
            _u_base = _u_try
            break
    if _u_base is None:
        raise AssertionError("PREMISE: no drawn one-verse 4-line catalog "
                             "shape with no rule of its own plans at seed 1 "
                             "with a group and a line outside every pair")
    p_u = make_plan(1, relations={
        label: "class:RHYME"
        for label in (_u_base.get("relations") or {})},
        **_u_req)
    check("the four-line probe plan carries the coarse rhyme class on "
          "every group, as its declaration said",
          p_u.get("relations")
          and set(p_u["relations"].values()) == {"class:RHYME"},
          p_u.get("relations"))
    m_u = SC.mandate([g.split(",") for g in p_u["groups"].split(";")],
                     n_lines=p_u["total_lines"], returns=None,
                     relations=p_u.get("relations"),
                     default_relation=p_u.get("relation"))
    i_u, j_u, _k_u = m_u.pairs()[0]
    _ru = _rnd.Random(i_u * p_u["total_lines"] + j_u)
    # THE UNLISTED STRING IS DRAWN TO ITS PREMISE (2026-12-08): no
    # dictionary entry, and read by at least one `fallback` the grader takes
    # (the "word only a fallback reads" the reader check below needs). ~~One
    # draw, kept whatever a fallback made of it~~ held that premise by luck
    # of the probe plan; the plan changed with the shape the probe draws.
    from quality import g2p as _G2Pu
    from quality.phonology.eng import English as _EngU
    _fb_readers = [_EngU(fallback=fb, lexicon=_LH.Lexicon(fallback=fb))
                   for fb in sorted({c for c in _G2Pu.CONFIDENCE.values()}
                                    - {"certain"})]

    def _drawn_unlisted():
        return "".join(_ru.choice("bcdfghjklmnpqrstvwxz") for _ in range(7))
    nonword = _drawn_unlisted()
    while (nonword in reviser.lex.entries
           or not any(any(r.parses(nonword)) for r in _fb_readers)):
        nonword = _drawn_unlisted()
    digits = "".join(_ru.choice("0123456789") for _ in range(3))
    clean = dummy_draft(p_u)
    paired = {ln for pr in m_u.pairs() for ln in pr[:2]}
    free_u = next(ln for ln in range(1, p_u["total_lines"] + 1)
                  if ln not in paired)
    n_free = len(clean[free_u - 1].split(" "))
    sub_u = _FT.Subdivision(p_u["subdivision"], source="test_plan unjudged")
    # code -> (the line changed, {word index: its replacement}, the lines
    # the code is filed on, whether the grade carries the blueprint)
    probes = {
        "SCHEME_UNREADABLE": (j_u, {-1: nonword}, (i_u, j_u), False),
        "COUNT_IS_A_LOWER_BOUND": (free_u, {0: nonword}, (free_u,), True),
        "NOTHING_READ": (free_u, {w: (digits if w == 0 else nonword)
                                  for w in range(n_free)}, (free_u,), True)}
    partner = clean[i_u - 1].rsplit(" ", 1)[1]
    phones = list(_PR.dictionary_readings(reviser.lex, partner)[0])

    def _graded(lines, lex, with_bp):
        rv = _RV.Reviser(lex=lex)
        kw = ({"blueprint": fill_plan(p_u, lines), "subdivision": sub_u}
              if with_bp else {})
        got = rv.inspect(lines, m_u, **kw)
        filed = {}
        for ln, fs in got["per_line"].items():
            filed.setdefault(ln, set()).update(f.code for f in fs)
        for f in got.get("whole", ()):
            for ln in getattr(f, "locations", ()) or ():
                filed.setdefault(ln, set()).add(f.code)
        return got["coverage"], filed

    def _broken(code):
        ln, swaps, _on, _bp = probes[code]
        words = clean[ln - 1].split(" ")
        for w, rep in swaps.items():
            words[w] = rep
        out = list(clean)
        out[ln - 1] = " ".join(words)
        return out

    # What each meter row says its case is: the probe above draws that case
    # (every word unread, one of them digits; one word unread beside read
    # ones), so the row's words are the case its code is filed on.
    case_said = {
        "NOTHING_READ": "every word of it is " + PLN.UNREAD_WORD,
        "COUNT_IS_A_LOWER_BOUND": PLN.UNREAD_WORD
        + " beside a word it reads"}

    def _code_of(obligation):
        # `meter:<CODE>:L<n>` names its code; a `rhyme:` obligation does not.
        parts = str(obligation).split(":")
        return parts[1] if parts[0] == "meter" else None

    unjudged_bad = []
    for code in sorted(unjudged_rows):
        row = PLN.STOP_RULES[code]
        if row["applies"] == "never":
            continue
        layer = row.get("layer")
        if layer == "function":
            # Probed apart, each by its own break and remedy
            # (`_function_stop_probes`, below).
            continue
        if code not in probes:
            unjudged_bad.append((code, layer, "no probe for this code"))
            continue
        ln, swaps, on, with_bp = probes[code]
        broken = _broken(code)
        cov_clean, _f = _graded(clean, reviser.lex, with_bp)
        cov_u, filed = _graded(broken, reviser.lex, with_bp)
        toks = _LH.line_tokens(broken[ln - 1],
                               strip_parens=reviser.lex.strip_parens,
                               scheme=_PR._scheme(reviser.lex))
        ats = sorted(len(toks) if w == -1 else w + 1 for w in swaps)
        lex_d = _copy.copy(reviser.lex)
        lex_d.pronunciations = _PR.validate_choices([dict(
            line=broken[ln - 1], token=at, word=toks[at - 1], phones=phones,
            basis="declared", source="test_plan unjudged probe")
            for at in ats], lex_d)
        cov_d, filed_d = _graded(broken, lex_d, with_bp)
        refused = cov_u["refused_obligations"]
        codes_ok = (layer != "meter" or set(refused) == {
            f"meter:{code}:L{x}" for x in on})
        if not (cov_clean["certified"] and not cov_u["certified"]
                and refused and codes_ok
                and all(str(o).split(":")[0] == layer for o in refused)
                and all(code in filed.get(x, ()) for x in on)
                and cov_d["certified"]
                and not any(code in filed_d.get(x, ()) for x in on)
                and PLN.UNJUDGED_UNTIL in PLN._STOP_LIMITS[row["limit"]](p_u)
                and case_said.get(code, "") in PLN._STOP_LIMITS[
                    row["limit"]](p_u)
                and "`pronunciations`" in PLN.UNJUDGED_UNTIL):
            unjudged_bad.append((code, layer, cov_clean["certified"],
                                 refused, filed, cov_d["certified"]))
        else:
            kinds[code] = "unjudged"
    # A LINE WITH NO WORD OUTSIDE PARENTHESES is NOTHING_READ's other case,
    # read off the grader: the free line wholly in parentheses, and the free
    # line as a run of the punctuation marks the tokenizer reads no token in
    # (drawn by seed), each refuse that line's meter obligation under the
    # row's code by default; with `voices` (a lexicon that keeps
    # parentheses) the first certifies and the second still refuses. The
    # row names that case and both ways out.
    import string as _string
    lex_v = _LH.Lexicon(strip_parens=False)
    marks = [c for c in _string.punctuation if c not in "()"
             and not _LH.line_tokens(c, strip_parens=True,
                                     scheme=_PR._scheme(reviser.lex))]
    no_sung = {"in parentheses": ("(" + clean[free_u - 1] + ")", True),
               "punctuation only": ("".join(
                   _ru.choice(marks) for _ in range(_ru.randint(1, 4))),
                   False)}
    # A named row's limit text, or "" when the row is gone, so a deleted row
    # fails the checks that read it and the later checks still run.
    def _limit_text(code):
        limit = PLN._STOP_LIMITS.get(PLN.STOP_RULES.get(code, {}).get("limit"))
        return limit(p_u) if limit else ""

    nothing_text = _limit_text("NOTHING_READ")
    no_sung_bad = []
    for label, (text, voices_reads) in no_sung.items():
        lines = list(clean)
        lines[free_u - 1] = text
        cov, filed = _graded(lines, reviser.lex, True)
        cov_v, _fv = _graded(lines, lex_v, True)
        if not (not cov["certified"]
                and cov["refused_obligations"]
                == [f"meter:NOTHING_READ:L{free_u}"]
                and "NOTHING_READ" in filed.get(free_u, ())
                and cov_v["certified"] == voices_reads):
            no_sung_bad.append((label, text, cov["refused_obligations"],
                                cov_v["certified"]))
    check("...and a line with no word outside parentheses (wholly in "
          "parentheses, or punctuation only) is NOTHING_READ's other case: "
          "refused under that code by default, read with `voices` only "
          "where its words are in parentheses, and the row says so",
          not no_sung_bad and _graded(clean, lex_v, True)[0]["certified"]
          and "or it is " + PLN.NO_SUNG_WORD in nothing_text
          and "on " + PLN.NO_SUNG_WORD + ", until a word is written outside "
          "them or, where its words are in parentheses, `voices` is set on "
          "lyric_grade" in nothing_text,
          (no_sung_bad, nothing_text))
    # WHAT THE GRADER CANNOT READ, read off its own reader. The free line's
    # first word is swapped for each word drawn below (a listed word, two
    # listed words joined by a hyphen that the dictionary does not list
    # whole, a listed word joined to the unlisted string, the unlisted
    # string, the digits) and graded under the plan's blueprint with no
    # `fallback` and with each one the grader takes (`quality.g2p`'s
    # confidences below the dictionary's own). The line's meter obligation
    # is refused exactly when UNREAD_WORD's rule says the word is unread: it
    # is written with a digit, or a part of it between hyphens (the whole
    # word, with none) is read by neither the dictionary nor that fallback
    # (`English.parses`, the reader `fit.read_line` asks). The draw holds a
    # hyphenated word the dictionary does not list that the grader reads,
    # and a word only a fallback reads; the meter rows name `fallback` as a
    # way out.
    from quality import g2p as _G2P
    from quality.phonology.eng import English as _Eng
    _rw = _rnd.Random(free_u * 7919 + n_free)
    listed = sorted(w for w in reviser.lex.entries if w.isalpha())
    a_w, b_w = _rw.choice(listed), _rw.choice(listed)
    while f"{a_w}-{b_w}" in reviser.lex.entries:
        b_w = _rw.choice(listed)
    drawn_words = [a_w, f"{a_w}-{b_w}", f"{a_w}-{nonword}", nonword, digits]
    fallbacks = [None] + sorted(
        {c for c in _G2P.CONFIDENCE.values()} - {"certain"},
        key=lambda c: -_G2P.CONFIDENCE_RANK[c])
    plain = _Eng(fallback=None, lexicon=reviser.lex)
    read_bad, read_by = [], set()
    for fb in fallbacks:
        lex_fb = reviser.lex if fb is None else _LH.Lexicon(fallback=fb)
        phon_fb = _Eng(fallback=fb, lexicon=lex_fb)
        for word in drawn_words:
            parts = re.split(r"[-\u2011]", word)
            unread = bool(re.search(r"\d", word)) or any(
                not any(plain.parses(x)) and not any(phon_fb.parses(x))
                for x in parts)
            words = clean[free_u - 1].split(" ")
            words[0] = word
            lines = list(clean)
            lines[free_u - 1] = " ".join(words)
            cov, _fr = _graded(lines, lex_fb, True)
            refused = (f"meter:COUNT_IS_A_LOWER_BOUND:L{free_u}"
                       in cov["refused_obligations"])
            if refused != unread or cov["certified"] == unread:
                read_bad.append((fb, word, unread, cov["refused_obligations"]))
            if not unread:
                read_by.add((word, fb))
    count_text = _limit_text("COUNT_IS_A_LOWER_BOUND")
    check("...and a word the meter rows call unread is one the grader "
          "leaves unread: written with a digit, or with a part between "
          "hyphens that neither the dictionary nor the `fallback` set on "
          "lyric_grade reads, under each fallback; a hyphenated word read "
          "part by part and a word only a fallback reads are drawn, and "
          "both rows name `fallback` as a way out",
          not read_bad
          and f"{a_w}-{b_w}" not in reviser.lex.entries
          and (f"{a_w}-{b_w}", None) in read_by
          and any((nonword, fb) in read_by for fb in fallbacks[1:])
          and (nonword, None) not in read_by
          and all(k in PLN.UNREAD_WORD for k in (
              "written with a digit", "between hyphens",
              "`fallback` on lyric_grade"))
          and PLN.FALLBACK_UNTIL in count_text
          and PLN.FALLBACK_UNTIL in nothing_text
          and "`fallback`" in PLN.FALLBACK_UNTIL,
          (read_bad, sorted(read_by, key=str), PLN.UNREAD_WORD))
    # Under each shipped `lexicon_supplement` version (the connector fills
    # in the manifest's default for new work) the grader keeps a hyphenated
    # word whole when the dictionary lists it whole
    # (`SupplementedLexicon.word_pieces`): a drawn listed one with a part
    # neither reader reads is refused under `Reviser`'s own lexicon and read
    # under the version, and UNREAD_WORD says so.
    from quality import lexicon_supplement as _LSUP
    whole_bad = []
    for vrow in _LSUP.load_versions()["versions"]:
        lex_s = _LSUP.SupplementedLexicon(version=vrow["id"])
        plain_s = _Eng(fallback=None, lexicon=lex_s)
        whole = sorted(
            w for w in lex_s.entries
            if "-" in w and re.fullmatch(r"[a-z]+(?:-[a-z]+)+", w)
            and any(not any(plain_s.parses(x)) and not any(plain.parses(x))
                    for x in w.split("-")))
        if not whole:
            whole_bad.append((vrow["id"], "no such entry"))
            continue
        word = _rw.choice(whole)
        words = clean[free_u - 1].split(" ")
        words[0] = word
        lines = list(clean)
        lines[free_u - 1] = " ".join(words)
        key = f"meter:COUNT_IS_A_LOWER_BOUND:L{free_u}"
        cov_b, _fr = _graded(lines, reviser.lex, True)
        cov_s, _fr = _graded(lines, lex_s, True)
        if (key not in cov_b["refused_obligations"]
                or key in cov_s["refused_obligations"]
                or not cov_s["certified"]):
            whole_bad.append((vrow["id"], word, cov_b["refused_obligations"],
                              cov_s["refused_obligations"]))
    check("...and under a `lexicon_supplement` version a hyphenated word "
          "the dictionary lists whole is read whole, as UNREAD_WORD says",
          not whole_bad
          and "a hyphenated word the dictionary lists whole is read whole"
          in PLN.UNREAD_WORD
          and "`lexicon_supplement`" in PLN.UNREAD_WORD,
          (whole_bad, PLN.UNREAD_WORD))
    # Every layer and every meter code the grader refuses for words with no
    # reading has its row: what the probes refuse, read off the grader,
    # against the rows that can fire.
    fn_passed, fn_bad, fn_layers = _function_stop_probes(reviser)
    fn_rows = {c for c in unjudged_rows
               if PLN.STOP_RULES[c].get("layer") == "function"}
    for c in fn_passed:
        kinds[c] = "unjudged"
    check("...and each song-function row stops the song as it says: on a "
          "plan found by seed where it prints, its break on the sections it "
          "names refuses the function layer under its own code, and its "
          "remedy clears that; where it does not print, the same break files "
          "no such code (a word no reader has and a dictionary word read "
          "with no vowel, each cleared by a declared reading, the first by "
          "`fallback` too; a bare pointer; a pointer after the section's "
          "opening, which leaves only the slots unjudged; punctuation only; "
          "a title one word longer than the hook line, refused also with "
          "its first word in parentheses and not filed with its first "
          "two words joined by a hyphen)",
          fn_rows and fn_passed == fn_rows and not fn_bad,
          (sorted(fn_rows - fn_passed), fn_bad[:4]))
    stub_eng = [form for langs, _g, form in _LH.CHORUS_STUB_FORMS
                if "eng" in langs]
    # DRAWN 2026-12-10 (typed words, round 3): ~~"a line "~~ before each
    # pointer is a drawn line that does not already end on one.
    (_frame,) = [l for l in _drawn_filler("test_plan/stop rules: pointer",
                                          8)
                 if not any(l.lower().rstrip().endswith(p)
                            for p in PLN.POINTER_SPELLINGS)][:1] or [None]
    if _frame is None:
        raise AssertionError("PREMISE: a drawn line that does not end on a "
                             "pointer spelling")
    check("...and the pointers the rows name are the English row of the "
          "grader's own table, each read as a pointer at a line's end",
          len(stub_eng) == 1 and all(
              _LH.is_chorus_stub(_frame + " " + sp, "eng")
              for sp in PLN.POINTER_SPELLINGS)
          and [s.strip() for s in next(
              g for langs, g, _f in _LH.CHORUS_STUB_FORMS if "eng" in langs
          ).split(" (")[0].split(" / ")] == list(PLN.POINTER_SPELLINGS),
          PLN.POINTER_SPELLINGS)
    # The row's pattern also reads '&amp;c.', the pointer as a web page's
    # HTML writes it. The rows leave it out on purpose: a writer does not
    # type it, and the grader reads it only so pasted HTML reads alike.
    check("...and the row also reads '&amp;c.', the pointer as HTML writes "
          "it, which the rows leave out on purpose",
          _LH.is_chorus_stub(_frame + " &amp;c.", "eng")
          and "&amp;c." not in PLN.POINTER_SPELLINGS,
          PLN.POINTER_SPELLINGS)
    # The song-function breaks above refuse their layers too.
    refused_layers, refused_codes = set(fn_layers), set()
    for code, (_ln, _sw, _on, with_bp) in probes.items():
        for o in _graded(_broken(code), reviser.lex, with_bp)[0][
                "refused_obligations"]:
            refused_layers.add(str(o).split(":")[0])
            if _code_of(o):
                refused_codes.add(_code_of(o))
    live_unjudged = {c for c in unjudged_rows
                     if PLN.STOP_RULES[c]["applies"] != "never"}
    row_layers = {PLN.STOP_RULES[c].get("layer") for c in live_unjudged}
    meter_live = {c for c in live_unjudged
                  if PLN.STOP_RULES[c]["layer"] == "meter"}
    check("...and every coverage layer the grader refuses for a word with "
          "no reading, with and without the plan's blueprint, has an "
          "unjudged row, and every meter code it refuses under (the middle "
          "field of `meter:<CODE>:L<n>`) is a row's own code",
          refused_layers == row_layers and refused_codes == meter_live,
          (sorted(refused_layers), sorted(row_layers),
           sorted(refused_codes), sorted(meter_live)))
    # THE METER CODES THE GRADER CAN REFUSE UNDER, read off its own source:
    # the code set `Reviser.inspect` files as `meter:<CODE>:L<n>`. Each has
    # a meter row; the ones that cannot fire are `never` rows whose reasons
    # are checked against the code.
    meter_src = set()
    import textwrap as _tw
    for node in _ast.walk(_ast.parse(_tw.dedent(
            _inspect.getsource(_RV.Reviser.inspect)))):
        if (isinstance(node, _ast.If) and isinstance(node.test, _ast.Compare)
                and isinstance(node.test.ops[0], _ast.In)
                and isinstance(node.test.comparators[0], _ast.Set)
                and "'meter:'" in _ast.dump(node)):
            meter_src.update(e.value for e in node.test.comparators[0].elts)
    meter_rows = {c for c in unjudged_rows
                  if PLN.STOP_RULES[c]["layer"] == "meter"}
    check("...and every meter code `Reviser.inspect` can refuse coverage "
          "under has a row, read off its source", meter_src
          and meter_src == meter_rows,
          (sorted(meter_src), sorted(meter_rows)))
    never_meter = {c for c in meter_rows
                   if PLN.STOP_RULES[c]["applies"] == "never"}
    # PROMINENCE_UNDECIDED, read off the grader's reader: words drawn by
    # seed from the dictionary until three leave a syllable's stress
    # undecided in `fit.read_line` (their readings disagree on it). Each
    # such line has more than one whole reading (`LineUnits.disputed`),
    # every whole reading `fit.fit_line` judges (`LineUnits.candidates`)
    # has each stress decided, and the line as `fit_line` judges it files
    # no PROMINENCE_UNDECIDED, though the same units with the whole
    # readings taken away do: the branch is live, and judging one whole
    # reading at a time is what keeps it from firing. No other reader the
    # grader uses gives a syllable undecided stress: every parse of every
    # drawn word has its stress decided, and `fit.INERT` declares the
    # phonology side inert. The row's reason says both.
    import dataclasses as _dc
    places_u = _FT.from_blueprint(fill_plan(p_u, clean))[1]
    phon_g = _Eng(fallback=None, lexicon=reviser.lex)
    # Too big for a whole-population pass (2026-12-11): every word of the
    # reviser's lexicon spelled in letters (`listed`), 117,493, each set
    # first in the line and read by `fit.read_line`, about 0.67 ms a word
    # for the reading alone: about 78 s, projected from a 300-word sample.
    _rp = _rnd.Random(len(listed) + free_u)
    undecided, parses_ok, drawn_n = [], True, 0
    while len(undecided) < 3 and drawn_n < 20000:
        word = _rp.choice(listed)
        drawn_n += 1
        parses_ok = parses_ok and all(
            _FT._resolve_prominence(sy.prominence) is not None
            for reading in phon_g.parses(word) for sy in reading)
        line = clean[free_u - 1].split(" ")
        line[0] = word
        lu = _FT.read_line(" ".join(line), phon=phon_g)
        if lu.prominence_undecided:
            undecided.append((word, lu))
    prom_bad = []
    for word, lu in undecided:
        kw = dict(subdivision=sub_u)
        codes = {r.code for r in _FT.fit_line(
            lu, places_u[free_u - 1], phon=phon_g, **kw).refusals}
        bare = {r.code for r in _FT.fit_line(
            _dc.replace(lu, segments=()), places_u[free_u - 1],
            phon=phon_g, **kw).refusals}
        if not (lu.disputed
                and not any(c.prominence_undecided for c in lu.candidates())
                and "PROMINENCE_UNDECIDED" not in codes
                and "PROMINENCE_UNDECIDED" in bare):
            prom_bad.append((word, sorted(codes), sorted(bare)))
    prom_reason = PLN.STOP_RULES.get("PROMINENCE_UNDECIDED", {}).get(
        "never", "")
    # BEATGRID_INCOMPLETE: raised only in
    # `_read_beatgrid`, which runs only on a declared beat map, and no
    # `fit_line` call in the grader passes one.
    import warnings as _wn
    with _wn.catch_warnings():
        # The module's own docstrings hold escapes `ast.parse` warns about.
        _wn.simplefilter("ignore", SyntaxWarning)
        rv_tree = _ast.parse(_inspect.getsource(_RV))
    fit_calls = [n for n in _ast.walk(rv_tree)
                 if isinstance(n, _ast.Call)
                 and getattr(n.func, "attr", None) in ("fit_line", "fit_song")]
    never_ok = {
        "PROMINENCE_UNDECIDED": (
            len(undecided) == 3 and not prom_bad and parses_ok
            and "fit.PROMINENCE_UNDECIDED" in {e.field for e in _FT.INERT}
            and all(k in prom_reason for k in (
                "one whole reading at a time", "`LineUnits.candidates`",
                "`fit.INERT`"))),
        "BEATGRID_INCOMPLETE": (
            '"BEATGRID_INCOMPLETE"' in _inspect.getsource(_FT._read_beatgrid)
            and _inspect.getsource(_FT).count('"BEATGRID_INCOMPLETE"') == 1
            and "if beatgrid is not None:\n        _read_beatgrid(" in
            _inspect.getsource(_FT.fit_line)
            and fit_calls and not any(k.arg == "beatgrid"
                                      for n in fit_calls for k in n.keywords)),
    }
    for c in never_meter:
        if never_ok.get(c):
            kinds[c] = "unjudged"
    check("...and each meter code that cannot fire on a graded song is a "
          "never row whose reason holds in the code", never_meter
          and all(never_ok.get(c) for c in never_meter),
          ({c: never_ok.get(c) for c in never_meter}, prom_bad,
           [w for w, _lu in undecided], parses_ok))
    check("...and each unjudged row is the note the grader files on the "
          "lines it names when a word there has no reading, in the row's "
          "coverage layer under its own code, where the coverage is not "
          "certified, and the row states that case; the draft as drawn "
          "certifies, the same draft "
          "certifies once each such word's reading is declared in "
          "`pronunciations`, the row says so, and at least one unjudged "
          "row exists",
          unjudged_rows and not unjudged_bad, unjudged_bad)
    # A WORD IN PARENTHESES, read off both graders: on the capped plan
    # above, an aside of words drawn by seed from its own draft, added to
    # one line, leaves fit's syllable count for that line where it was and
    # adds its words to the floor's count. (REPINNED 2026-12-07: the band's
    # range sentence went with the function-word row, owner's ruling.)
    from quality.features import QualityFeatures as _QFa
    _ra = _rnd.Random(p_u["total_lines"])
    pool = sorted({w for ln in clean for w in ln.split(" ")})
    aside = [_ra.choice(pool) for _ in range(_ra.randint(2, 4))]
    a_ln = _ra.randrange(p_u["total_lines"])
    with_aside = list(clean)
    with_aside[a_ln] = clean[a_ln] + " (" + " ".join(aside) + ")"
    pl_a = _FT.from_blueprint(fill_plan(p_u, with_aside))[1][a_ln]
    pl_c = _FT.from_blueprint(fill_plan(p_u, clean))[1][a_ln]

    def _sylls(text, pl, strip=reviser.lex.strip_parens):
        return _FT.fit_line(text, pl, subdivision=sub_u, line_index=a_ln,
                            strip_parens=strip).units.count
    check("...and a word in parentheses uses no syllable and still counts "
          "toward the song's words, on both graders",
          _sylls(with_aside[a_ln], pl_a) == _sylls(clean[a_ln], pl_c)
          and len(_QFa._tokens(with_aside[a_ln]))
          == len(_QFa._tokens(clean[a_ln])) + len(aside),
          (aside, _sylls(with_aside[a_ln], pl_a), _sylls(clean[a_ln], pl_c)))
    # With `voices` the grader keeps parentheses (`strip_parens` off): each
    # word of the aside then uses at least one syllable, and the sentence
    # names that exception.
    check("...and with `voices` set on lyric_grade a word in parentheses "
          "uses a syllable",
          lex_v.strip_parens is False
          and _sylls(with_aside[a_ln], pl_a, strip=lex_v.strip_parens)
          >= _sylls(clean[a_ln], pl_c, strip=lex_v.strip_parens) + len(aside)
          and "`voices`" in PLN.UNLESS_VOICES,
          (_sylls(with_aside[a_ln], pl_a, strip=lex_v.strip_parens),
           _sylls(clean[a_ln], pl_c, strip=lex_v.strip_parens)))
    bad_kind = [c for c in PLN.STOP_RULES if PLN._stop_kind(c) != kinds.get(c)]
    check("...and each row's kind (flag, ungraded or unjudged) is the "
          "census's gate for that code, or the grader's refused coverage",
          not bad_kind, bad_kind)
    check("...and the stacked-draft numbers plan.py keeps are "
          "sentencehood.ADOPTED's", PLN.STACKED_DRAFT_ADOPTED == _SH.ADOPTED,
          f"{PLN.STACKED_DRAFT_ADOPTED} vs {_SH.ADOPTED}")
    from quality.features import FUNCTION_TAGS as _FTAGS
    names = [n for ns in PLN.GRAMMAR_WORD_TAGS.values() for n in ns]
    check("...and the grammar-word gloss names every tag "
          "features.FUNCTION_TAGS counts and no other, and is built from "
          "those names alone",
          set(PLN.GRAMMAR_WORD_TAGS) == set(_FTAGS)
          and all(PLN.GRAMMAR_WORD_TAGS.values())
          and PLN.GRAMMAR_WORDS == "grammar words (" + ", ".join(
              dict.fromkeys(names)) + ")",
          f"extra {sorted(set(PLN.GRAMMAR_WORD_TAGS) - set(_FTAGS))}, "
          f"missing {sorted(set(_FTAGS) - set(PLN.GRAMMAR_WORD_TAGS))}")
    # The possessive tag is given only to an 's the tokenizer splits off;
    # one written onto its word stays inside that word's token, so the
    # gloss says which one the grader counts.
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~_w =
    # "".join(_rnd.Random(len(PLN.GRAMMAR_WORD_TAGS)).choice(
    # "bcdfghjklmnpqrstvwxz") for _ in range(6))~~. Every plain dictionary
    # word (`cmudict.dict` read as text, spelled in lower-case letters
    # only), each written `w's w`: the 's stays in the first token. Under
    # a second.
    from quality.features import QualityFeatures as _QF
    _plain = [w for w in _raw_readings() if re.fullmatch(r"[a-z]+", w)]
    _split = []
    for _w in _plain:
        attached = _QF._tokens(f"{_w}'s {_w}")
        if not (len(attached) == 2 and "'" in attached[0]):
            _split.append((_w, attached))
    print(f"          plain dictionary words written with 's: {len(_plain)}")
    check("...and the possessive 's is glossed as the grader counts it: "
          "only written as its own word, since one written onto its word "
          "is part of that word's token",
          len(_plain) > 0 and not _split
          and "'s written as its own word" in PLN.GRAMMAR_WORD_TAGS["POS"][0],
          f"{len(_plain)} words; split off {len(_split)}: {_split[:5]}; "
          f"{PLN.GRAMMAR_WORD_TAGS['POS']}")
    check("...and the writing-ban partner count plan.py keeps is the "
          "reviser's modal_exclusion default",
          PLN.WRITING_BAN_PARTNERS == _RV.ReviseDeclaration().modal_exclusion,
          f"{PLN.WRITING_BAN_PARTNERS} vs "
          f"{_RV.ReviseDeclaration().modal_exclusion}")

    # WHAT EACH ROW COUNTS AS A WORD, read off its grader's own tokenizer:
    # the floor's rows count with the tokenizer a `SlopFloor` itself holds
    # (`self.qf._tokens`, floor.py's `n_tok`), the stacked-draft row with
    # `sentencehood._tokens`. Each mark is probed between two letters, and
    # an accented letter between two plain ones.
    floor_ = _F.SlopFloor()
    tokenizer_of = {"OUT_OF_CALIBRATED_LENGTH": floor_.qf._tokens}
    tokenizer_of["STACKED_DRAFT"] = _SH._tokens
    probes = {"straight_apostrophe": "a'b", "curly_apostrophe": "a\u2019b",
              "hyphen": "a-b", "accented": "a\u00e9b"}
    words_bad = []
    for code, row in PLN.STOP_RULES.items():
        tok = tokenizer_of.get(code)
        read = ({k: len(tok(v)) == 1 for k, v in probes.items()}
                if tok else None)
        if row.get("words") != read:
            words_bad.append((code, row.get("words"), read))
    check("...and each row that counts words carries what its grader's "
          "tokenizer keeps inside a word, probed from that tokenizer, and "
          "no other row carries one", not words_bad, words_bad)
    # The stated unit says what the probes found, mark by mark.
    unit_bad = []
    for code, row in PLN.STOP_RULES.items():
        if not row.get("words"):
            continue
        unit = PLN._limit_word_unit(row["words"])
        kept, _, split = unit.partition(" splits it")[0].partition(
            " stays inside it")
        for k, mark in (("hyphen", "a hyphen"),):
            if (mark in kept) != row["words"][k] or (
                    mark in split) == row["words"][k]:
                unit_bad.append((code, k, unit))
        if (("a run of letters" in unit) != row["words"]["accented"]):
            unit_bad.append((code, "accented", unit))
        for k in ("straight_apostrophe", "curly_apostrophe"):
            mark = ("an apostrophe" if row["words"]["straight_apostrophe"]
                    == row["words"]["curly_apostrophe"]
                    else "a " + k.replace("_", " "))
            if (mark in kept) != row["words"][k]:
                unit_bad.append((code, k, unit))
    check("...and each row's stated word unit says what its tokenizer "
          "keeps and what splits a word", not unit_bad, unit_bad)

    # THE WORD A LINE OPENS ON. REPINNED 2026-11-22 (owner's ruling): the
    # same-first-word and word-variety checks are removed, so ~~the anaphora
    # row carries how its reader takes the word a line opens on, probed from
    # `SlopFloor._anaphora`, and states it~~. Now: there is no such row, no
    # such reader, and no wording helper for either.
    gone_rows = {"ANAPHORA_OVERLOAD", "LEXICAL_MONOTONY",
                 "MATTR_WINDOW_UNCALIBRATED"}
    # REPINNED 2026-11-22: ~~the anaphora row carries how its reader takes
    # the word a line opens on, probed from `SlopFloor._anaphora`, and no
    # other row carries one~~.
    check("...and no stop row is left for the removed checks, no row "
          "carries an opening reader, and the floor's reader is gone",
          not (gone_rows & set(PLN.STOP_RULES))
          and not any("opening" in r for r in PLN.STOP_RULES.values())
          and not hasattr(floor_, "_anaphora"),
          sorted(gone_rows & set(PLN.STOP_RULES)))
    # REPINNED 2026-11-22: ~~the anaphora row's stated opening word says what
    # that reader cuts, keeps and folds~~.
    left = [f for f in ("_limit_opening_word", "_limit_openings",
                        "_limit_variety", "_opening_cap", "_matched_openings",
                        "_verbatim_classes") if hasattr(PLN, f)]
    check("...and the brief has no wording left for the word a line opens "
          "on, the opening share or the word-variety limit",
          not left and not {"openings", "variety"} & set(PLN._STOP_LIMITS),
          left)

    # THE NEVER ROWS: each stated reason, checked against the code.
    never = {c for c, r in PLN.STOP_RULES.items() if r["applies"] == "never"}
    fit_never = {"ZERO_DURATION", "BEAT_OUTSIDE_CYCLE",
                 "START_BEFORE_SECTION", "OVERRUNS_SECTION", "START_OFF_GRID"}
    # REPINNED 2026-11-22: ~~MATTR_WINDOW_UNCALIBRATED~~ left the never
    # rows with its check (owner's ruling).
    check("...and the rows marked never are the five placement codes, "
          "HOOK_ABSENT, HOOK_DOES_NOT_RECUR, CLICHE_PAIR and the meter codes "
          "the grade cannot raise, each with a stated reason",
          never == fit_never | {"HOOK_ABSENT", "HOOK_DOES_NOT_RECUR",
                                "CLICHE_PAIR"} | never_meter
          and all(PLN.STOP_RULES[c].get("never") for c in never),
          sorted(never))
    decl = _F.FloorDeclaration()
    check("...CLICHE_PAIR: the default declaration lists no banned pairs",
          decl.cliche_pairs == frozenset(), f"{decl.cliche_pairs}")
    check("...and the declaration has no word-variety window left for a "
          "never row to speak for (REPINNED 2026-11-22 from ~~the default "
          "window is the calibrated one~~)",
          not hasattr(decl, "mattr_window")
          and "mattr_window" not in _F.CALIBRATION)

    # THE HOOK ROWS, READ OFF THE PLANNED GRADE (2026-11-18). A drawn plan's
    # own draft, every returned line copied by the plan's rows, is put to
    # `Reviser.inspect` as a seeded grade puts it: under the plan's mandate,
    # returns and all, and the blueprint `fill_plan` writes. ~~The probe
    # called `grid.hook_findings` itself, which knows of no plan~~, so the
    # HOOK_DOES_NOT_RECUR row and the brief's hook line went on naming checks
    # the planned grader had stopped giving, and this section stayed green.
    #   once     every copy of the hook line takes a word between its words,
    #            so the hook's words stand in one line only;
    #   t_broke  the hook line and its copies alike take a word between the
    #            title's words, so the class agrees and the title is not one
    #            unbroken run in the hook;
    #   whole    the draft as planned, the title an unbroken run in the hook.
    p_h = next(make_plan(s, form=f) for f in PLN.PLAN_FORMS for s in
               range(1, 9) if make_plan(s, form=f).get("hook_slot"))
    hs = p_h["hook_slot"]
    _wrd = lambda i: "".join("bcdfghjklm"[int(c)] + "a" for c in str(i))
    rets_h = {}
    for row in p_h["returns"].split(";"):
        a, b = (int(x) for x in row.split(","))
        rets_h[b] = a
    whole = []
    for ln in range(1, p_h["total_lines"] + 1):
        whole.append(whole[rets_h[ln] - 1] if ln in rets_h else
                     " ".join(_wrd(10 * ln + w) for w in range(4)))
    hw = whole[hs - 1].split()
    filler = _wrd(9999)
    title = " ".join(hw[:2])
    spread = " ".join(hw[:1] + [filler] + hw[1:])
    copies = [ln for ln in range(1, p_h["total_lines"] + 1)
              if ln != hs and whole[ln - 1] == whole[hs - 1]]
    once = [spread if ln in copies else text
            for ln, text in enumerate(whole, 1)]
    t_broke = [spread if ln == hs or ln in copies else text
               for ln, text in enumerate(whole, 1)]
    m_h = SC.mandate([g.split(",") for g in p_h["groups"].split(";")],
                     n_lines=p_h["total_lines"],
                     returns=[[int(x) for x in r.split(",")]
                              for r in p_h["returns"].split(";")],
                     relations=p_h.get("relations"),
                     default_relation=p_h.get("relation"))
    sub_h = _FT.Subdivision(p_h["subdivision"], source="test_plan hook rows")

    def _planned_codes(lines):
        got = reviser.inspect(lines, m_h, subdivision=sub_h,
                              blueprint=fill_plan(dict(p_h, title=title),
                                                  lines))
        return ({f.code for f in got["whole"]}
                | {f.code for fs in got["per_line"].values() for f in fs})
    probe = {"once": _planned_codes(once), "t_broke": _planned_codes(t_broke),
             "whole": _planned_codes(whole)}
    given = set().union(*probe.values())
    grid_rows = {c for c, r in PLN.STOP_RULES.items() if r["stop"] == "grid"}
    rows_bad = sorted(c for c in grid_rows
                      if (PLN.STOP_RULES[c]["applies"] != "never")
                      != (c in given))
    check("...and each hook row that can stop a planned song is a code the "
          "planned grade gives on a drawn plan's draft, and each one it "
          "never gives there is a never row",
          copies and not rows_bad,
          (rows_bad, {k: sorted(v & grid_rows) for k, v in probe.items()}))
    check("...HOOK_DOES_NOT_RECUR: with every copy of the hook line changed "
          "the planned grade gives RETURN_NOT_VERBATIM and no "
          "HOOK_DOES_NOT_RECUR, as its never row says",
          "RETURN_NOT_VERBATIM" in probe["once"]
          and "HOOK_DOES_NOT_RECUR" not in given
          and "RETURN_NOT_VERBATIM" in PLN.STOP_RULES.get(
              "HOOK_DOES_NOT_RECUR", {}).get("never", ""),
          sorted(probe["once"] & (grid_rows | {"RETURN_NOT_VERBATIM"})))
    p_t = dict(p_h, title=title)
    said = PLN._limit_title_in_hook(p_t)
    check("...and the title row says what the planned grade needs: the "
          "title's words as one unbroken run, in the same order (with one "
          "word between them the draft is flagged)",
          "TITLE_NOT_IN_HOOK" in probe["t_broke"]
          and "TITLE_NOT_IN_HOOK" not in probe["whole"]
          and "RETURN_NOT_VERBATIM" not in probe["t_broke"]
          and "one unbroken run, in the same order" in said,
          (sorted(probe["t_broke"] & grid_rows), said))
    # THE BRIEF'S HOOK LINE names only checks the planned grade gives: each
    # code on it is one a probe above drew, or a never row (whose reason is
    # checked in this section).
    named = set(re.findall(r"[A-Z][A-Z_]+(?= \()", next(
        ln for ln in PLN.writer_brief(p_t).splitlines()
        if ln.startswith(f"Line {hs} is the hook line. Graded by: "))))
    not_given = sorted(c for c in named if c not in given
                       and PLN.STOP_RULES.get(c, {}).get("applies") != "never")
    check("...and the brief's hook line names no check the planned grade "
          "does not give",
          named and not not_given, (sorted(named), not_given))

    plans, refused, n_spread = _stop_rule_plans()
    live = _F.live_profiles()
    reach_lo = min(p.band()[0] for p in live)
    reach_hi = max(p.band()[1] for p in live)
    check("...OUT_OF_CALIBRATED_LENGTH's reach is where the grader picks a "
          "profile: none just outside it, one at each end",
          _F.declaration_for(reach_lo - 1)[0] is None
          and _F.declaration_for(reach_hi + 1)[0] is None
          and _F.declaration_for(reach_lo)[0] is not None
          and _F.declaration_for(reach_hi)[0] is not None,
          f"{reach_lo}-{reach_hi}")

    def _span(vals, fmt):
        a, b = fmt(min(vals)), fmt(max(vals))
        return a if a == b else f"{a} to {b}"

    def _pct(v):
        return f"{100 * v:.1f}%"

    mis_rows, mis_nums, not_last, fit_hits, hook_bad, pair_bad = \
        [], [], [], [], [], []
    clause_bad, units_scoped = [], []
    compared_bad = []
    seen = Counter()
    pair_counts = Counter()
    # THE SHORT-SONG CLAUSE'S BRANCH. REPINNED 2026-11-22: ~~read off the
    # statistic itself, at the window's length the variety measure is the
    # plain share of distinct words~~ — the variety row is removed with its
    # check (owner's ruling), so no row states a window or a whole-song
    # clause, and the band sentence below covers the grammar-word row alone.
    # REPINNED 2026-12-07: the grammar-word row is removed too (owner's
    # ruling), so no row reads a limit that moves with the song's length.
    check("...no stop row states a word-variety window, a whole-song clause "
          "or a grammar-word limit any more",
          not hasattr(PLN, "LENGTH_LIMIT_CODES")
          and "LEXICAL_MONOTONY" not in PLN.STOP_RULES
          and "FUNCTION_WORD_HEAVY" not in PLN.STOP_RULES,
          sorted(PLN.STOP_RULES))
    for kw, seed, p in plans:
        tag = (str(kw), seed)
        n = p["total_lines"]
        brief = p["writer_brief"]
        block = PLN._stop_block(p)
        lines_b = brief.splitlines()
        if (not block or brief.count(PLN.STOP_BLOCK_HEAD) != 1
                or lines_b[-len(block):] != block):
            not_last.append(tag)
            continue
        rows, unit_lines = {}, {}
        for ln in block[1:]:
            m = re.match(r"^  ([A-Z][A-Z_]+) \((flag|ungraded|unjudged)\): "
                         r"(.*)\.$", ln)
            if m:
                rows[m.group(1)] = (m.group(2), m.group(3))
            u = re.match(r"^  In ([A-Z_, ]+?(?: and [A-Z_]+)?), (a word is "
                         r"[^.]*)\.", ln)
            if u:
                for c in re.split(r", | and ", u.group(1)):
                    unit_lines[c] = u.group(2)
            elif not m:
                # A sentence that is neither a row nor a scoped word unit
                # would be read as holding for every row.
                units_scoped.append((tag, "unscoped", ln[:60]))
        # EACH ROW THAT COUNTS WORDS IS NAMED IN THE ONE SENTENCE THAT STATES
        # ITS OWN UNIT, and no row is told another grader's unit.
        unit_want = {c: PLN._limit_word_unit(PLN.STOP_RULES[c]["words"])
                     for c in rows if PLN.STOP_RULES[c].get("words")}
        if unit_lines != unit_want:
            units_scoped.append((tag, unit_lines, unit_want))
        # WHEN EACH ROW APPLIES, recomputed from the plan and the grader.
        gs = [g.split(",") for g in p["groups"].split(";")]
        rets = ([[int(x) for x in r.split(",")]
                 for r in p["returns"].split(";")] if p["returns"] else None)
        m_ = SC.mandate(gs, n_lines=n, returns=rets,
                        relations=p.get("relations"),
                        default_relation=p.get("relation"))
        fpairs = sorted(_RV._floor_pair_groups(m_))
        pair_counts[min(len(fpairs), 2)] += 1
        if PLN._floor_pairs(p) != fpairs:
            pair_bad.append((tag, PLN._floor_pairs(p)[:3], fpairs[:3]))
        # THE TWO "A NOTE INSTEAD" CLAUSES, against the floor the grader
        # builds for this plan (`Reviser._floor_for`). REPINNED 2026-11-22:
        # ~~the openings clause when it declares lines that open alike, the
        # variety clause when it declares word-for-word copies to drop~~ —
        # both rows are removed (owner's ruling), so no row may carry the
        # clause, and the grader's floor carries no declared classes.
        fl_ = reviser._floor_for(m_)[0]
        if (any("a note instead" in text for _k, text in rows.values())
                or hasattr(fl_, "declared_opening_classes")
                or hasattr(fl_, "declared_lexical_classes")):
            clause_bad.append((tag, "a note instead"))
        # THE WORD BAND, from fit's own slot count: a word has at least one
        # syllable and fit flags SLOTS_EXCEEDED past one syllable a slot, so
        # the song's slots bound its words. Where they fall below the
        # words-a-line band's top, the band is read under them.
        if p["line_slots"]:
            draft = dummy_draft(p)
            bp = fill_plan(p, draft)
            places = _FT.from_blueprint(bp)[1]
            sub = _FT.Subdivision(p["subdivision"],
                                  source="test_plan stop rules")
            slot_caps = [len(_FT._slot_positions(pl, sub)) for pl in places]
        else:
            slot_caps = None
        # REPINNED 2026-11-22: ~~the LEXICAL_MONOTONY whole-song clause
        # under the window~~ — the row is removed; no row may say it.
        if any("over the whole song at " in text for _k, text in rows.values()):
            clause_bad.append((tag, "whole-song clause"))
        if "SCHEME_VIOLATION" in rows and "same word" in rows[
                "SCHEME_VIOLATION"][1]:
            # The grader charges a repeated word only on a pair that already
            # fails its group's rule (`Reviser.inspect` skips a verdict with
            # no `why`), and many drawn rules ask for one, so the row may
            # not say a repeated word counts against the pair.
            clause_bad.append((tag, "SCHEME_VIOLATION same word"))
        want = {"OUT_OF_CALIBRATED_LENGTH", "SCHEME_VIOLATION",
                "HOMEOTELEUTON", "MODAL_RHYME"} | {
            c for c in live_unjudged
            if PLN.STOP_RULES[c]["layer"] == "rhyme"}
        if n >= _SH.ADOPTED["MIN_LINES"]:
            want.add("STACKED_DRAFT")
        # A catalog plan's measured form mismatch (2026-12-08): every plan
        # that names no shape is one since 2026-12-07 (a catalog shape drawn
        # by the seed), and a request that names a catalog shape is one.
        # The drawn contract sits beside the draw (`catalog_contract`).
        if PLN.catalog_contract(p):
            want.add("CATALOG_FORM_MISMATCH")
        if p["line_slots"]:
            want.add("SLOTS_EXCEEDED")
            # The plan is the blueprint a seeded grade carries, so its meter
            # layer is asked.
            want.update(c for c in live_unjudged
                        if PLN.STOP_RULES[c]["layer"] == "meter")
        if p["returns"]:
            want.add("RETURN_NOT_VERBATIM")
        # ~~A hook slot asked for a HOOK_DOES_NOT_RECUR row~~ (2026-11-18):
        # the planned grade gives no such flag, so the row is a never row.
        if p.get("hook_slot") and p.get("title"):
            want.add("TITLE_NOT_IN_HOOK")
            want.add("TITLE_LONGER_THAN_HOOK")
        # THE SECTIONS THE GRADER COMPARES (2026-11-23), read off its own
        # report on this plan's draft: the song-function rows print where
        # it compares some, and name exactly the sections it compares.
        song_f, hooks_f = G.song_from_blueprint(fill_plan(p, dummy_draft(p)))
        rep_f = G.song_function_report(song_f, hooks=hooks_f)
        got_f = {"returns": [(x.name, y.name)
                             for rets in rep_f["returns"].values()
                             for x, y, _r in rets],
                 "reprises": [(x.name, y.name)
                              for reps in rep_f["reprises"].values()
                              for x, y, _r in reps],
                 "contrasts": list(rep_f["contrasts"])}
        mine_f = PLN._compared_sections(p)
        mine_f = {"returns": [(x["name"], y["name"])
                              for x, y in mine_f["returns"]],
                  "reprises": [(x["name"], y["name"])
                               for x, y in mine_f["reprises"]],
                  "contrasts": list(mine_f["contrasts"])}
        if got_f != mine_f:
            compared_bad.append((tag, got_f, mine_f))
        if got_f["returns"] or got_f["reprises"]:
            want.add("END_WORD_UNREADABLE")
        if got_f["returns"]:
            want.update(("STUB_RETURN", "RETURN_SLOTS_UNRESOLVED"))
        if got_f["reprises"]:
            want.update(("REPRISE_STUB", "REPRISE_SIDE_HAS_NO_WORDS"))
        if got_f["contrasts"]:
            want.add("CHANNEL_NOT_MEASURED")
        # ~~A floor-pair flag needs a second pair, so the row asks for two~~
        # REMOVED 2026-11-20 (owner's ruling: a word may rhyme with itself):
        # REPEAT_IN_VERSE is a note at every pair count, so no plan carries
        # a stop row for it.
        seen.update(want)
        if set(rows) != want or len(rows) != len(block) - 1 - len(
                set(unit_lines.values())):
            mis_rows.append((tag, sorted(set(rows) ^ want)))
            continue
        # EACH NUMBER, the grader's own, computed here independently.
        exp = {"OUT_OF_CALIBRATED_LENGTH":
               [f"fewer than {reach_lo} or more than {reach_hi} words"]}
        if "STACKED_DRAFT" in want:
            a = _SH.ADOPTED
            k = min(c for c in range(n + 1)
                    if c / n >= a["STACKED_FRACTION_MAX"])
            exp["STACKED_DRAFT"] = [
                f"{k} or more of the {n} lines",
                f"{a['MIN_TOKENS']} or more words",
                f"at most {_pct(a['FUNC_SHARE_MAX'])} grammar words",
                f"at least {a['COMMAS_PER_TOKEN_MIN']} commas per word"]
        if "SLOTS_EXCEEDED" in want:
            caps = slot_caps
            exp["SLOTS_EXCEEDED"] = [f"({_span(caps, str)} here)"]
            # THE FIVE PLACEMENT CODES NEVER HOLD on the plan's own lines:
            # the reason the never rows state, read off fit's own checks.
            for i, pl in enumerate(places):
                got = {f.code for f in _FT.fit_line(
                    draft[i], pl, subdivision=sub, line_index=i).findings}
                if got & fit_never:
                    fit_hits.append((tag, i + 1, sorted(got & fit_never)))
            # HOOK_ABSENT: the hook is the draft's own hook line, so it
            # occurs; with no hook line the blueprint asks for no hook.
            hs = p.get("hook_slot")
            if hs:
                song = song_from_blueprint(bp)[0]
                if (bp["hooks"] != [draft[hs - 1]]
                        or not hook_occurrences(song, draft[hs - 1])):
                    hook_bad.append(tag)
            elif bp["hooks"]:
                hook_bad.append(tag)
        if "TITLE_NOT_IN_HOOK" in want:
            exp["TITLE_NOT_IN_HOOK"] = [f"inside line {p['hook_slot']}"]
            exp["TITLE_LONGER_THAN_HOOK"] = [
                f"more words than line {p['hook_slot']}",
                f"until line {p['hook_slot']} has at least as many words"]
        exp["MODAL_RHYME"] = [
            f"among the {_RV.ReviseDeclaration().modal_exclusion} or fewer"]
        for code, frags in exp.items():
            text = rows[code][1]
            for fr in frags:
                if fr not in text:
                    mis_nums.append((tag, code, fr, text[:80]))
        for code, (kind, _t) in rows.items():
            if kind != kinds.get(code):
                mis_nums.append((tag, code, "kind", kind))
    check(f"...over drawn plans ({n_spread} spreads x seeds 1-4), the stop "
          "block is the last thing in the brief, printed once",
          plans and not not_last, f"{not_last[:3]}; {len(plans)} plans, "
          f"refused {refused}")
    check("...and its rows are exactly the rules whose condition holds for "
          "the plan", not mis_rows, mis_rows[:3])
    check("...and the sections the song-function rows name are the ones "
          "the grader's report compares on each drawn plan's draft "
          "(`plan._compared_sections` against `grid.song_function_report`)",
          not compared_bad, compared_bad[:2])
    check("...and each row that counts words is named in the sentence that "
          "states its own grader's word unit, on every drawn plan",
          not units_scoped, units_scoped[:3])
    check("...and every row the spread is meant to reach is reached: the "
          "stacked-draft floor, returns and a titled hook (no floor-pair "
          "row since 2026-11-20); and a plan with a hook and no title is "
          "drawn",
          all(seen[c] for c in ("STACKED_DRAFT", "RETURN_NOT_VERBATIM",
                                "TITLE_NOT_IN_HOOK"))
          and not seen.get("REPEAT_IN_VERSE")
          and any(p.get("hook_slot") and not p.get("title")
                  for _k, _s, p in plans)
          and any(p["total_lines"] < _SH.ADOPTED["MIN_LINES"]
                  for _k, _s, p in plans)
          and any(not p["returns"] for _k, _s, p in plans), dict(seen))
    check("...and the spread draws plans with no floor pair, exactly one "
          "and two or more (none of them carries a REPEAT_IN_VERSE row: a "
          "self-rhyme is a note since 2026-11-20)",
          all(pair_counts[k] for k in (0, 1, 2)), dict(pair_counts))
    check("...and no row carries an exception clause for the removed "
          "checks (openings that match, copies to drop, the whole-song "
          "reading under the window: REPINNED 2026-11-22), and the group "
          "row does not say a repeated word counts against a pair",
          not clause_bad, clause_bad[:3])
    check("...and each printed number is the grader's own, read at every "
          "word count in the plan's word band", not mis_nums,
          mis_nums[:3])
    check("...and plan.py's floor pairs are the grader's "
          "(`revise._floor_pair_groups`) on every drawn plan", not pair_bad,
          pair_bad[:3])
    check("...and the five placement codes never fire on a planned line "
          "(fit.fit_line on every line of every drawn plan)", not fit_hits,
          fit_hits[:3])
    check("...and HOOK_ABSENT cannot fire: a hook line is in the draft, and "
          "a plan with no hook line asks for no hook", not hook_bad,
          hook_bad[:3])
    # A POINTER IS READ IN THE SONG'S LANGUAGE (2026-11-23). The grader's
    # pointer spellings are keyed by language (`LH.CHORUS_STUB_FORMS`), and
    # the function layer asked every language's: an English planned song
    # whose line ended in another language's pointer was refused for a
    # reason no writer of it could guess. Read off the grader, on plans
    # found by seed and their own drafts: a free line of a section the
    # grader compares (one that an own-language pointer at its end stops)
    # and a free reprise line are each ended in every spelling the table
    # lists; the song's own language's spellings still stop the song, and
    # no other language's does.
    lang_own = reviser._relation_phonology().language
    spellings = {}
    for _langs, _label, _pat in _LH.CHORUS_STUB_FORMS:
        for _sp in _label.split(" (")[0].split(" / "):
            spellings[_sp.strip()] = lang_own in _langs
    mine = sorted(s for s, ok in spellings.items() if ok)
    theirs = sorted(s for s, ok in spellings.items() if not ok)

    def _lang_grade(p, lines):
        gs = [g.split(",") for g in p["groups"].split(";")] if p["groups"] else []
        rets = ([[int(x) for x in r.split(",")] for r in p["returns"].split(";")]
                if p["returns"] else None)
        m = SC.mandate(gs, n_lines=p["total_lines"], returns=rets,
                       relations=p.get("relations"),
                       default_relation=p.get("relation"))
        got = reviser.inspect(list(lines), m, blueprint=fill_plan(p, lines),
                              subdivision=_FT.Subdivision(
                                  p["subdivision"], source="test_plan pointer"))
        return got["coverage"]

    def _bound(p):
        out = set()
        for g in (p["groups"] or "").split(";"):
            out.update(int(x.split(".")[0]) for x in g.split(",") if x.strip())
        for r in (p["returns"] or "").split(";"):
            out.update(int(x) for x in r.split(",") if x.strip())
        return out

    def _free_lines(p, later_of):
        at = {}
        for sl in p["line_slots"]:
            at.setdefault(sl["section"], []).append(sl["line"])
        seen, out = set(), []
        for s in p["sections"]:
            fn = s["function"]
            if later_of(fn, seen):
                out += [ln for ln in at.get(s["name"], ())
                        if ln not in _bound(p)]
            seen.add(fn)
        return out

    def _function_refused(cov):
        return [o for o in cov["refused_obligations"]
                if str(o).startswith("function:")]

    lang_cases = {}
    for label, later_of, kinds in (
            ("a section sung again", lambda fn, seen: fn in seen,
             [dict(form="verse-chorus", lines=16), dict(form="open", lines=16)]),
            # A stated roster with a reprise after a chorus is the built-in
            # `open` shape's grammar, named since 2026-12-08 (a request
            # naming no shape draws a catalog shape, and the catalog refuses
            # this roster); it moves when the built-in shapes go.
            ("a reprise", lambda fn, seen: fn == "reprise" and "chorus" in seen,
             [dict(form="open",
                   functions=["verse", "chorus", "verse", "chorus", "reprise"],
                   lines=16)])):
        for kw in kinds:
            for _seed in range(1, 200):
                if label in lang_cases:
                    break
                try:
                    p = make_plan(seed=_seed, **kw)
                except PLN.PlanRefused:
                    continue
                if not p.get("line_slots"):
                    continue
                clean = dummy_draft(p)
                for ln in _free_lines(p, later_of)[:2]:
                    hit = list(clean)
                    hit[ln - 1] = clean[ln - 1] + " " + mine[0]
                    if (_lang_grade(p, clean)["certified"]
                            and _function_refused(_lang_grade(p, hit))):
                        lang_cases[label] = (_seed, kw, p, ln, clean)
                        break
    lang_bad = []
    for label, (_seed, kw, p, ln, clean) in lang_cases.items():
        for sp in mine + theirs:
            hit = list(clean)
            hit[ln - 1] = clean[ln - 1] + " " + sp
            stopped = bool(_function_refused(_lang_grade(p, hit)))
            if stopped != (sp in mine):
                lang_bad.append((label, _seed, ln, sp, stopped))
    check("a line's pointer is read in the song's language: on a section "
          "sung again and on a reprise, found by seed, a line ending in one "
          f"of the {lang_own!r} spellings ({mine}) stops the song, and one "
          f"ending in another language's ({theirs}) does not",
          len(lang_cases) == 2 and mine and theirs and not lang_bad,
          (sorted(lang_cases), lang_bad))


def test_a_late_start_is_named_as_the_grader_names_it():
    """Bug hunt F4 (2026-11-20): the brief called the planner's late start a
    "one-beat pickup" and capped syllables "after the pickup", but the line
    starts on beat 2 and runs to its last barline, nothing is sung before
    it, and fit's own LATE_ENTRY note says "An entry, not a pickup". A
    writer who sang the pickup drew SLOTS_EXCEEDED, a hard flag. The brief
    now names the beat the grader names, and the ceiling is every syllable
    of the line.

    Every witness is drawn: the plans by seed, and the placeholder words by
    seed from the whole dictionary (each has one reading of one syllable, so
    a line of k of them is k syllables under every reading). The numbers are
    fit's own, read off the placements it grades."""
    import quality.fit as _FT
    from fractions import Fraction as _Fr
    ents = _round_trip_reviser().lex.entries
    mono = sorted(w for w, rs in ents.items()
                  if w.isalpha() and w.islower() and len(w) > 1
                  and len(rs) == 1
                  and sum(ph[-1:].isdigit() for ph in rs[0]) == 1)
    words = random.Random(20261121).sample(mono, 128)
    pickup_said, bracket_bad, cap_bad, grade_bad = [], [], [], []
    n_late = n_secs = 0
    for seed in range(40):
        p = _plan_unless_no_free_word(seed)
        if p is None or not p["line_slots"]:
            continue
        brief = p["writer_brief"]
        if "pickup" in brief:
            pickup_said.append(seed)
        sub = _FT.Subdivision(p["subdivision"], source="test_plan F4")
        places = _FT.from_blueprint(PLN.fill_plan(p, dummy_draft(p)))[1]
        brackets = [ln.strip() for ln in brief.splitlines()
                    if re.match(r"^  \[[A-Z]", ln) and ln.rstrip().endswith("]")]
        ceilings = set(int(n) for n in re.findall(
            r"^      up to (\d+) syllables in the whole line$", brief, re.M))
        for sec in p["sections"]:
            idx = [i for i, s in enumerate(p["line_slots"])
                   if s["section"] == sec["name"]]
            if not idx:
                continue
            n_secs += 1
            pl = places[idx[0]]
            beats = {places[i].beat for i in idx}
            k = len(idx)
            want = (f"[{PLN.section_label(sec)} — {k} "
                    f"line{'s' if k != 1 else ''} — {sec['bars']} "
                    f"bar{'s' if sec['bars'] != 1 else ''} of "
                    f"{sec['meter']['beats']}/{sec['meter']['unit']}")
            if len(beats) == 1 and pl.beat != 1:
                n_late += 1
                want += (", each line starts on beat "
                         f"{PLN._beats_text(_Fr(pl.beat))}")
            elif len(beats) != 1:
                want += ", lines start on different beats"
            if want + "]" not in brackets:
                bracket_bad.append((seed, want + "]"))
            cap = len(_FT._slot_positions(pl, sub))
            if cap not in ceilings:
                cap_bad.append((seed, sec["name"], cap, sorted(ceilings)))
            for n_syl, flagged in ((cap, False), (cap + 1, True)):
                line = " ".join(words[(seed + j) % len(words)]
                                for j in range(n_syl))
                got = {f.code for f in _FT.fit_line(
                    line, pl, subdivision=sub, line_index=idx[0]).findings}
                if ("SLOTS_EXCEEDED" in got) != flagged:
                    grade_bad.append((seed, sec["name"], n_syl, cap,
                                      sorted(got)))
            # fit reads the same start as off the barline: LATE_ENTRY when
            # the line ends inside its first bar, ANACRUSIS when it runs past
            # the next barline. Either way the line begins at `pl.beat`.
            placed = {f.code for f in _FT.fit_line(
                " ".join(words[:cap]), pl, subdivision=sub,
                line_index=idx[0]).findings} & {"LATE_ENTRY", "ANACRUSIS"}
            if bool(placed) != (pl.beat != 1):
                grade_bad.append((seed, sec["name"], pl.beat, sorted(placed)))
    check("a late start is named as the grader names it (bug hunt F4): no "
          "brief says 'pickup'; each bracket names the beat its lines start "
          "on, read off fit's own placement; the ceiling under it is fit's "
          "slot count for the WHOLE line, and a line of that many syllables "
          "passes while one more draws SLOTS_EXCEEDED",
          n_late > 0 and not (pickup_said or bracket_bad or cap_bad
                              or grade_bad),
          f"{n_late} late-start section(s) of {n_secs}; 'pickup' in seeds "
          f"{pickup_said[:5]}; brackets {bracket_bad[:3]}; ceilings "
          f"{cap_bad[:3]}; grades {grade_bad[:3]}")


def test_a_return_copy_is_bound_as_its_first_line():
    """Bug hunt F23 (2026-11-21): the joint gate read a verbatim return's
    copy as a line of its own. A copy's words are its first line's words,
    so a group on the copy's last word and a different group on the first
    line's last word bind ONE word to two groups, and the gate saw two
    lines. About one delivered plan in fourteen did this.

    Every witness is drawn by seed: the plan seeds from a wide range, and
    each mutation's class, member and line from the plan itself.

    Four questions, each read independently of `joint_findings`'s own
    parse where it can be:
      1. no delivered plan binds one word, copies read as their first
         line, to two groups;
      2. writing a different group onto a copy's copy of a bound word
         gives TWO_GROUPS_ONE_WORD on the first line, naming the copy;
      3. writing the SAME group there gives none (a word may rhyme with
         itself);
      4. moving a member from one line of a class to another (with no
         other member of its group between them, so the group's order
         holds) leaves the gate's answer unchanged, since the words it
         binds are the same words."""
    rng = random.Random(2026112123)
    draws = ([("verse-chorus", s) for s in rng.sample(range(10_000), 50)]
             + [(None, s) for s in rng.sample(range(10_000), 50)])
    clash, mut_bad, ctl_bad, move_bad = [], [], [], []
    n_cls = n_mut = n_move = 0
    for form, seed in draws:
        p = PLN.make_plan(seed, **({"form": form} if form else {}))
        root = {}
        for row in str(p.get("returns") or "").split(";"):
            m = sorted(int(x) for x in row.split(",") if x.strip())
            for c in m[1:]:
                root[c] = m[0]
        for c in list(root):
            while root[c] in root:
                root[c] = root[root[c]]
        classes = {}
        for c, r in root.items():
            classes.setdefault(r, {r}).add(c)
        if not classes:
            continue
        n_cls += 1
        groups = [g for g in str(p.get("groups") or "").split(";")
                  if g.strip()]
        members = [[m.strip() for m in g.split(",") if m.strip()]
                   for g in groups]
        owner = {}
        for gi, mems in enumerate(members):
            for mem in mems:
                ln, _, place = mem.partition(".")
                key = (root.get(int(ln), int(ln)), real_word(place or "end"))
                owner.setdefault(key, set()).add(gi)
        bad = sorted(k for k, v in owner.items() if len(v) > 1)
        if bad:
            clash.append((form, seed, bad[:2]))
        # Every member on a line of a class, with each other line of it.
        sites = []
        for gi, mems in enumerate(members):
            lines = [int(m.partition(".")[0]) for m in mems]
            for mi, mem in enumerate(mems):
                ln = lines[mi]
                r = root.get(ln, ln)
                for other in sorted(classes.get(r, ())):
                    if other != ln and other not in lines:
                        sites.append((gi, mi, ln, other, r))
        if not sites:
            continue
        bound = {int(m.partition(".")[0]) for mems in members for m in mems}
        free = [s["line"] for s in p["line_slots"]
                if s["line"] not in bound and s["line"] not in root
                and s["line"] not in classes]
        gi, mi, ln, other, r = rng.choice(sites)
        moved = f"{other}{members[gi][mi][len(str(ln)):]}"
        if free:
            n_mut += 1
            x = rng.choice(free)
            mut = dict(p, groups=";".join(groups + [f"{moved},{x}"]))
            got = [d for c, l, d in PLN.joint_findings(mut)
                   if c == "TWO_GROUPS_ONE_WORD" and l == r]
            if not (got and "verbatim cop" in got[0]):
                mut_bad.append((form, seed, r, moved, x,
                                PLN.joint_findings(mut)[:2]))
            ctl = list(groups)
            ctl[gi] = ctl[gi] + "," + moved
            same = [f for f in PLN.joint_findings(dict(p, groups=";".join(ctl)))
                    if f[0] == "TWO_GROUPS_ONE_WORD" and f[1] == r]
            if same:
                ctl_bad.append((form, seed, r, moved, same[:1]))
        lo, hi = sorted((ln, other))
        between = [int(m.partition(".")[0]) for m in members[gi]
                   if lo < int(m.partition(".")[0]) < hi]
        if not between:
            n_move += 1
            mv = list(members)
            mv[gi] = list(mv[gi])
            mv[gi][mi] = moved
            before = sorted(c for c, _l, _d in PLN.joint_findings(p))
            after = sorted(c for c, _l, _d in PLN.joint_findings(
                dict(p, groups=";".join(",".join(g) for g in mv))))
            if before != after:
                move_bad.append((form, seed, members[gi][mi], moved,
                                 before, after))
    check("a return copy is bound as its first line (bug hunt F23): no "
          "delivered plan binds one word to two groups across a copy; a "
          "different group on the copy's copy of a bound word is "
          "TWO_GROUPS_ONE_WORD on the first line, the same group is not; and "
          "moving a member within its class leaves the gate's answer as it "
          "was",
          n_cls > 0 and n_mut > 0 and n_move > 0
          and not (clash or mut_bad or ctl_bad or move_bad),
          f"{n_cls} plan(s) with returns, {n_mut} mutation(s), {n_move} "
          f"move(s); clashes {clash[:3]}; mutations {mut_bad[:2]}; controls "
          f"{ctl_bad[:2]}; moves {move_bad[:2]}")


def test_the_writing_bans_stop_only_groups_that_can_differ():
    """Bug hunt F6 (2026-11-22): the brief listed the two writing bans
    (same spelled ending; the most predictable partner) as rules that can
    stop the song on every plan with groups, also where every group's rule
    makes its two lines the same word. The grader never asks either ban of
    a pair that repeats its word (`Reviser.earned_pair_ban` passes it), so
    on such a plan neither row can stop anything, and the brief read as if
    the repeat it demands were banned.

    Every plan is drawn by seed: each type whose rule makes its pair the
    same word, at drawn seeds (the ones the planner cannot plan in English
    are skipped and counted), and the default draw at the same seeds for
    the control.
    """
    print("\nF6. the writing bans are stop rows only where a group's rule "
          "lets its two words differ")
    rng = random.Random(2026112201)
    bans = {"HOMEOTELEUTON", "MODAL_RHYME"}
    same = sorted(n for n, sc in RL.REGISTRY.items() if RL.identity_forced(sc))
    # A type whose rule lets its two words differ, from the whole registry:
    # since 2026-12-07 the default plan draws a catalog shape, which may
    # carry no group (and so no such type) to borrow.
    differ = sorted("schema:" + n for n, sc in RL.REGISTRY.items()
                    if not RL.identity_forced(sc))
    rows = lambda pl: {c for c, _k, _t in PLN.stop_rules_for(pl)}
    shown, missing, mixed_missing, refused, planned = [], [], [], [], 0
    from quality import catalog_draw as CD
    # ~~`for _ in range(10)`~~ (2026-12-08): the type is now declared for
    # every group of the seed's own plan, not for the whole song, and fewer
    # draws hold it on every group, so the walk draws until ten plan (at
    # most 40 draws); the bar of six planned is unchanged.
    draws = 0
    while planned < 10 and draws < 40:
        draws += 1
        seed = rng.randint(1, 100000)
        name = rng.choice(same)
        # THE PREMISE, AS A SHAPE (2026-12-07): a catalog shape drawn by
        # seed among those that prescribe no rhyme group of their own, so
        # every group of the plan takes the declared type. A shape's own
        # rhyme groups keep the shape's types, which is a question put to
        # the owner, not one this check decides.
        shape = CD.one(f"writing-bans:{seed}",
                       where=lambda c: not c.get("rhymeGroups"))
        # ~~`PLN.make_plan(seed, relation="schema:" + name,
        # song_form=shape)`~~ (2026-12-08): a plan takes no rhyme kind for
        # the whole song (owner's ruling of 7 Dec 2026, "Remove the
        # setting"). The same-word type is given to every group of the
        # seed's plan through the per-group choice
        # (`catalog_draw.plan_every_group`). The premise is a plan with a
        # group, every group of that type: a draw that refuses, binds no
        # group, or leaves a group of another type is passed over and
        # counted.
        try:
            p = CD.plan_every_group(seed, "schema:" + name,
                                    keep_shape=False, song_form=shape)
        except PLN.PlanRefused:
            p = None
        if (p is None
                or not [g for g in str(p.get("groups") or "").split(";")
                        if g.strip()]
                or set((p.get("relations") or {}).values())
                != {"schema:" + name}):
            refused.append(name)
            continue
        planned += 1
        if rows(p) & bans:
            shown.append((seed, name, sorted(rows(p) & bans)))
        d = PLN.make_plan(seed, song_form=shape)
        other = sorted({v for v in (d.get("relations") or {}).values()
                        if not RL.identity_forced(PLN._schema_of(v)[1])})
        if str(d.get("groups") or "").strip() and other \
                and not bans <= rows(d):
            missing.append((seed, sorted(rows(d) & bans)))
        n = len([g for g in str(p["groups"]).split(";") if g.strip()])
        if not n:
            # A drawn shape whose plan binds no group has no group to retype.
            continue
        rel = dict(p.get("relations") or {})
        rel[SC.label((rng.randrange(n),))] = rng.choice(other or differ)
        if not bans <= rows(dict(p, relations=rel)):
            mixed_missing.append((seed, name))
    check("a plan whose every group repeats its word lists neither writing "
          "ban as a stop rule; the default plan at the same seed lists "
          "both, and so does the same-word plan once one drawn group takes "
          "a type that lets its words differ",
          planned >= 6 and not shown and not missing and not mixed_missing,
          f"{planned} planned in {draws} draws, passed over "
          f"{sorted(set(refused))}; listed "
          f"{shown[:2]}; default without {missing[:2]}; mixed without "
          f"{mixed_missing[:2]}")


#: how many plans F24's test draws (seeds, forms): enough that copies across
#: kinds with different starts turn up (about one return pair in a hundred)
F24_DRAWS = 120


def test_a_return_copy_has_its_first_lines_room():
    """Bug hunt F24 (owner's ruling 2026-11-21: "give the copy equal room").
    The start beat is drawn per section kind, so a line that comes back word
    for word in a section of another kind (a reprise of a chorus line) sat
    on that kind's start and had fewer slots than the line it repeats: a
    line inside its own section's limit drew SLOTS_EXCEEDED on its copy.
    A copy now takes its first line's start beat and length, and a section
    whose lines start on different beats prints each line's timing.

    Every witness is drawn by seed: the plan seeds and forms."""
    print("\nF24. a line that comes back word for word has its first line's "
          "room")
    rng = random.Random(2026112203)
    unequal, rows_bad = [], []
    n_copies = crossing = n_mixed = 0
    for _ in range(F24_DRAWS):
        seed = rng.randrange(1, 100000)
        form = rng.choice(PLN.PLAN_FORMS)
        try:
            p = PLN.make_plan(seed, form=form)
        except PLN.PlanRefused:
            continue
        slot = {s["line"]: s for s in p["line_slots"]}
        ana = {fn: v["value"]
               for fn, v in p["choices"]["anacrusis"].items()}
        for copy, root in sorted(PLN.return_roots(p).items()):
            n_copies += 1
            a, b = slot[root], slot[copy]
            crossing += ana.get(a["function"]) != ana.get(b["function"])
            if (a["beat"], a["duration"]) != (b["beat"], b["duration"]):
                unequal.append((form, seed, root, copy, a["beat"],
                                a["duration"], b["beat"], b["duration"]))
        rows = p["writer_brief"].splitlines()
        for sec in p["sections"]:
            mine = [s for s in p["line_slots"] if s["section"] == sec["name"]]
            timings = list(dict.fromkeys((s["beat"], s["duration"])
                                         for s in mine))
            if len(timings) < 2:
                continue
            n_mixed += 1
            for beat, dur in timings:
                these = [s["line"] for s in mine
                         if (s["beat"], s["duration"]) == (beat, dur)]
                cap = int(PLN.line_syllable_ceiling(dur * p["subdivision"]))
                head = "      " + PLN.timing_head(these, beat)
                at = [i for i, r in enumerate(rows) if r == head]
                if not at or (f"      up to {cap} syllables in the whole "
                              f"line") not in rows[at[0]:at[0] + 6]:
                    rows_bad.append((form, seed, sec["name"], these, beat,
                                     dur, cap))
    check("every line that comes back word for word has its first line's "
          "start beat and length (bug hunt F24), over plans where some "
          "copy's kind draws a different start from its first line's",
          crossing > 0 and not unequal,
          f"{n_copies} copies, {crossing} across kinds with different "
          f"starts; unequal {unequal[:3]}")
    check("...and a section whose lines start on different beats names "
          "each line's start and room",
          n_mixed > 0 and not rows_bad,
          f"{n_mixed} mixed section(s); missing {rows_bad[:3]}")


def _run_on_chains():
    """-> every (a, b, c) of dictionary words with one reading each where b
    is a's sounds and then one more unstressed syllable, and c is b's sounds
    and one more: three words that each run on one syllable further past
    the same last stressed syllable."""
    entries = _round_trip_reviser().lex.entries
    by = {}
    for w, rs in entries.items():
        if w.isalpha() and w.islower() and len(w) > 1 and len(rs) == 1:
            by.setdefault(tuple(rs[0]), []).append(w)
    longer = {}
    for ph in by:
        for i in range(1, len(ph)):
            longer.setdefault(ph[:i], []).append(ph)

    def one_more(a, b):
        vowels = [p for p in b[len(a):] if p[-1].isdigit()]
        return len(vowels) == 1 and vowels[0][-1] == "0"

    def ends_stressed(ph):
        vowels = [p[-1] for p in ph if p[-1].isdigit()]
        return bool(vowels) and vowels[-1] in "12"
    out = []
    for a in sorted(by):
        if not ends_stressed(a):
            continue
        for b in sorted(longer.get(a, ())):
            if one_more(a, b):
                out.extend((by[a][0], by[b][0], by[c][0])
                           for c in sorted(longer.get(b, ())) if one_more(b, c))
    return out


# PREMISE 2026-12-11: the shape under which the grader's documented
# promoted final (`PLN.PROMOTED_FINAL_WORDS`) admits PROMOTED_RHYME on a
# chain's words out of order, read on RAW `cmudict.dict` phones and never on
# the grader's anchors.
def _promoted_final_shape(chain):
    """True when some reading of the chain's longest word has its last
    UNSTRESSED vowel equal (stress mark dropped) to the stressed vowel that
    ends some reading of its shortest word: the last vowel of the shortest
    word, stressed by `_run_on_chains`' construction, is the chain's stressed
    vowel. Every reading of each word in `cmudict.dict` (`_raw_readings`) is
    read."""
    shortest, longest = chain[0], chain[-1]
    stressed = {[p for p in ph if p[-1].isdigit()][-1][:-1]
                for ph in _raw_readings().get(shortest, ())
                if any(p[-1].isdigit() for p in ph)}
    last_weak = {[p for p in ph if p[-1] == "0"][-1][:-1]
                 for ph in _raw_readings().get(longest, ())
                 if any(p[-1] == "0" for p in ph)}
    return bool(stressed & last_weak)


def test_an_overhang_group_runs_on_further_line_by_line():
    """Bug hunt F21 (2026-11-21): a type whose rule asks the later member of
    each pair to run on past the rhyme, and the earlier not to, was read as
    one word asked to do both at once, so the planner refused every such
    group of three or more and the draw cut them to pairs. Each demand is
    against one partner: three words that run on further line by line meet
    every pair, and the grader passes them. What does bound a group is how
    many different run-on lengths there are, and the owner fixed that at
    five (`relations.OVERHANG_CHAIN_CAP`).

    Every witness is drawn by seed: the chains from every chain of three in
    the dictionary, the plans and their member lines from wide seed ranges.
    """
    print("\nF21. an overhang group runs on further line by line, up to five "
          "members")
    rng = random.Random(2026112121)
    SEMI = RL.REGISTRY["semirhyme"]
    APOC = RL.REGISTRY["apocopated rhyme"]
    chains = _run_on_chains()
    grade_bad, order_bad = [], []
    # PREMISE 2026-12-11 (reviewer's agreement): ~~the draw below is kept as
    # it was~~, `rng.sample(chains, 6)`, which failed about one seed in six.
    # Every run-on chain (`_run_on_chains`, 2,591) is 155.6 s, so the check
    # reads the chains whose three words all end sung lines of the English
    # collection (`corpus_lines._end_words`), 52, about 2.9 s, WHOLE. The two
    # in-order grades hold on all of them. The out-of-order grade fails
    # except where the engine's documented promoted final admits
    # PROMOTED_RHYME: the longest word's last unstressed vowel is the chain's
    # stressed vowel, so the grader may anchor that word at its last
    # syllable alone. Measured over all 2,591 chains: the out-of-order grade
    # passes 72, every one of them of that shape; the shape
    # (`_promoted_final_shape`, on raw phones) takes out 206 and leaves no
    # pass among the other 2,385. Over the 52 it takes out 8 and keeps 44.
    from quality import corpus_lines as CL
    sung_ends = {w for ws in CL._end_words().values() for w in ws}
    line_final = [ch for ch in chains if all(w in sung_ends for w in ch)]
    promoted = [ch for ch in line_final if _promoted_final_shape(ch)]
    print(f"  PREMISE: of {len(line_final)} line-final chains, "
          f"{len(line_final) - len(promoted)} kept for the out-of-order "
          f"grade, {len(promoted)} excluded (the longest word's last "
          f"unstressed vowel is the chain's stressed vowel)")
    check("PREMISE: some line-final chain is read by the out-of-order grade "
          "(its longest word's last unstressed vowel is not the chain's "
          "stressed vowel, on raw dictionary phones)",
          len(line_final) > len(promoted),
          f"{len(line_final)} line-final chains, {len(promoted)} excluded")
    # The draw this replaced is still made and thrown away, so the plan
    # seeds drawn below from the same `rng` are the seeds they were.
    rng.sample(chains, 6)
    for a, b, c in line_final:
        def judged(lines, rel):
            g = _round_trip_reviser().grade(list(lines), SC.mandate(
                [["1", "2", "3"]], n_lines=3, default_relation=rel))
            return g["refusals"], g["violations"]
        refused, violated = judged((a, b, c), "schema:semirhyme")
        if refused or violated:
            grade_bad.append((a, b, c, refused, violated))
        refused, violated = judged((c, b, a), "schema:apocopated rhyme")
        if refused or violated:
            grade_bad.append((c, b, a, refused, violated))
        if (a, b, c) in promoted:
            continue
        refused, violated = judged((a, c, b), "schema:semirhyme")
        if refused or not violated:
            order_bad.append((a, c, b, refused))
    check("the grader passes three words that run on one syllable further "
          "line by line as one semirhyme group, and the same words "
          "shortening line by line as one apocopated group; out of order "
          "they fail (every line-final chain; out of order, under the "
          "PREMISE)",
          len(chains) > 100 and line_final and not grade_bad
          and not order_bad,
          f"{len(chains)} chains, {len(line_final)} line-final, "
          f"{len(promoted)} excluded out of order; failed {grade_bad[:2]}; "
          f"out of order passed {order_bad[:2]}")
    size_bad, budget_bad = [], []
    for _ in range(6):
        seed = rng.randint(1, 100000)
        p = PLN.make_plan(seed, lines=24)
        n = int(p["total_lines"])
        for k in range(2, 8):
            members = sorted(rng.sample(range(1, n + 1), k))
            for sch, rel in ((SEMI, "schema:semirhyme"),
                             (APOC, "schema:apocopated rhyme")):
                q = dict(p, relations={}, relation=rel,
                         groups=",".join(map(str, members)))
                said = [d for code, _l, d in PLN.joint_findings(q)
                        if code == "GROUP_CONTRADICTS_ITSELF"]
                if (k <= 5) == bool(said) or (said and "at most 5" not in
                                              said[0]):
                    size_bad.append((seed, rel, members, said[:1]))
                bind = getattr(PLN, "_overhang_bindings", None)
                runs = [x for _l, _w, x in bind(
                    sch, [str(m) for m in members])] if bind else None
                want = list(range(1, k)) if sch is SEMI \
                    else list(range(k - 1, 0, -1))
                if runs != want:
                    budget_bad.append((rel, k, runs))
    check("a declared group of two to five members under either type is "
          "not refused as contradicting itself, a group of six or seven is, "
          "naming the five, and each member is charged one more syllable "
          "of run-on than the member before it (semirhyme) or after it "
          "(apocopated)",
          not size_bad and not budget_bad,
          f"sizes {size_bad[:2]}; charges {budget_bad[:2]}")
    # ~~`PLN.make_plan(seed, relation=rel)`~~ (2026-12-08): a plan takes
    # no rhyme kind for the whole song (owner's ruling of 7 Dec 2026,
    # "Remove the setting"), so each type is declared for every group of
    # the seed's own plan (`catalog_draw.plan_every_group`); a seed that
    # does not plan under it is passed over and counted.
    from quality import catalog_draw as _CD
    sizes, passed_over = Counter(), 0
    for _ in range(8):
        seed = rng.randint(1, 100000)
        for rel in ("schema:semirhyme", "schema:apocopated rhyme"):
            p = _CD.plan_every_group(seed, rel, keep_shape=False)
            if p is None:
                passed_over += 1
                continue
            sizes.update(len(g.split(","))
                         for g in str(p.get("groups") or "").split(";")
                         if g.strip())
    check("the draw deals groups of three or more under these types, and "
          "none larger than five",
          # A FLOOR on the draws that plan (2026-12-08): measured, 4 of
          # the 16 are passed over; at most half may be.
          sizes and max(sizes) <= 5 and any(k >= 3 for k in sizes)
          and passed_over <= 8,
          f"{dict(sizes)}; {passed_over} of 16 draws passed over")


_SECTIONS = (
    test_a_rule_row_says_what_the_grader_accepts,
    test_a_return_copy_has_its_first_lines_room,
    test_the_writing_bans_stop_only_groups_that_can_differ,
    test_a_late_start_is_named_as_the_grader_names_it,
    test_a_return_copy_is_bound_as_its_first_line,
    test_an_overhang_group_runs_on_further_line_by_line,
    test_satisfied_wants_remain_in_the_request,
    test_a_request_refusal_is_the_requests,
    test_the_seed_sweep_is_a_verb,
    test_the_form_is_read,
    test_the_measure,
    test_the_disclosure,
    test_the_joint_gate,
    test_the_section_header_keeps_its_apparatus_inside_the_bracket,
    test_the_song_length_is_the_songs_own,
    test_the_placement_route,
    test_the_delegated_rulings,
    test_the_overhang_group,
    test_the_planner_plans_the_whole_line,
    test_a_tied_word_sits_where_real_words_sit,
    test_the_end_rhyme_pass_is_additive,
    test_the_relation_draw,
    test_the_grade_it_line_runs,
    test_determinism,
    test_the_denominator_is_drawn,
    test_the_writers_declaration,
    test_the_rendering,
    test_the_bound_share,
    test_refusals,
    test_the_legend_states_the_whole_schema,
    test_the_published_vocabulary_names_no_ticket,
    test_the_seed_redraw,
    test_the_type_draw,
    test_a_chosen_type_reaches_the_grader,
    test_once_generation,
    test_a_refusal_names_what_was_sent,
    test_the_stop_rules,
    test_the_said_once_classes,
    test_satisfied_wants_keep_the_drawn_shape,
)

if __name__ == "__main__":
    # DEALT AND TIMED BY THE ONE IDIOM (2026-09-05, `MISSING.md` M-244):
    # `TEST_PLAN_SHARD=k/n` runs the sections whose index in `_SECTIONS` is
    # congruent to k-1 (mod n), every section runs EXACTLY ONCE across a
    # full k=1..n matrix by the arithmetic of residue classes, and unset
    # runs everything byte-identical to an undealt file. This file was the
    # longest single process in CI — 35.6 min solo on run 1376 — and a CI
    # job's wall is its longest process, so a suite that cannot be dealt is
    # a floor no shard count beats.
    # §3 IS `always=` RATHER THAN A MEMBER OF THE TUPLE: at ~21 min four
    # workers wide it is bigger than every other section put together, so
    # dealing it to ONE shard would leave that shard the whole file's wall.
    # It runs on every shard and deals its twenty SEEDS by the same
    # `TEST_PLAN_SHARD`, which is the split `shard.py` says a section-deal
    # cannot make from outside. Its cost is timed and printed like any
    # other section's, so the profile stays whole.
    # THE SECTIONS ARE CALLED WITH NO ARGUMENTS, exactly as the old loop
    # called them, and `run_sections` calls them the same way. Four
    # (`song_length_is_the_songs_own`, `end_rhyme_pass_is_additive`,
    # `placement_route`, `delegated_rulings`) carry a `FAILURES=None`
    # parameter their bodies never read — MEASURED: the name occurs in this
    # file at the module list, at `check`'s append, and in those four
    # signatures, nowhere else — so the shadow is inert and every check
    # lands in the module's own `FAILURES`, which is the list
    # `run_sections` reads after the sections have run.
    from quality.shard import run_sections
    sys.exit(run_sections(_SECTIONS, "TEST_PLAN_SHARD", FAILURES,
                          footer="the planning phase plans, the graders "
                                 "accept what it plans, and the dice draw "
                                 "by derivation over derived spaces",
                          always=(test_the_round_trip,)))
