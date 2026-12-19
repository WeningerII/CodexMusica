#!/usr/bin/env python3
"""The deterministic bias census (#671, plan v3): what the planner and the
revise loop choose when the caller chose nothing.

Three questions, each answered per entrypoint and never as one default for
every surface:

  1. LENGTH. With no declared `lines`, `make_plan` draws the total uniformly
     over `fillable_line_counts(form)`. The domain is DERIVED (it moves when
     calibration moves), so this file pins the derivation's arithmetic with
     its own hand-checked cases, independently of the production helper, and
     then tests the actual draws over a PRE-REGISTERED seed set against a
     PRE-REGISTERED tolerance, for heavy mass anywhere and at the round
     numbers 16, 24 and 32 in particular. At 600 draws this RULES OUT HEAVY
     MASS ONLY: a single total drawn about 10x as often as uniform (about
     92% detection), or a band of the domain about 40% above its share.
     Smaller preferences are not excluded (Jony's arithmetic, #693).
  2. FORM. Each surface's documented default: `open` for `make_plan`, the
     connector and, since #724 (Jony's #671 pass 2), the raw CLI `plan` and
     `finish`, which until then drew `verse-chorus`. The Python and CLI paths
     are executed here; the connector's argv is executed by `mcp/test.mjs`
     and only its source is read here. Changing the CLI default is John's
     policy call, and #724 carries it to him; these pins state the contract
     the tree declares, not an endorsement of it.
  3. FREQUENCY. D6 on #519: no system-chosen word reaches the draft. With
     the default stub proposer, `revise` changes nothing, offers no
     candidates in the brief, and never enters the multi-line backtrack.

A census, not a bias measurement of any model: it reads only this engine's
own defaults, with no model call and nothing outside the process.

    python3 quality/test_bias_census.py
"""

import collections
import math
import random
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import lyric_harness  # noqa: E402,F401
from quality import corpus_lines as CL  # noqa: E402
from quality import plan as P  # noqa: E402

#: PRE-REGISTERED (2026-11-03, before any assertion below was run): the seed
#: set, the round numbers, and the tolerances. Changing any of them after
#: seeing a failure is moving the goalposts; change them only with a reason
#: stated here.
SEEDS = range(1, 601)
ROUND_NUMBERS = (16, 24, 32)
#: Per value, uniform over ~460 values at 600 draws expects ~1.3. A count of
#: 9 or more at any one value has probability ~1e-5 per value under uniform,
#: ~0.005 over the whole domain: a hit is unlikely by chance, so treat it as a
#: finding to investigate, not a proof. POWER: a value drawn 5x as often as
#: uniform is caught ~24% of the time, 7x ~60%, 10x ~92%.
MAX_PER_VALUE = 8
#: Eight equal-width bins over the domain; each bin's observed share must lie
#: within 4 binomial standard deviations of its expected share. POWER: with
#: sd ~0.0135 a bin is flagged only above a share of ~0.179 against 0.125,
#: i.e. roughly 40% over its fair share.
BINS = 8
BIN_SIGMAS = 4.0
#: ADDED 2026-11-03 AFTER REVIEW (Don, #693), so NOT part of the original
#: pre-registration above. The three round numbers TOGETHER expect
#: 3 * 600 / |domain| ~ 3.9 draws (|domain| 462 open, 452 verse-chorus),
#: binomial sd ~ 2.0, so 4 sd above the mean is ~11.9. The earlier combined
#: check (sum <= 3 * MAX_PER_VALUE) could never fail once each value had
#: passed; this one catches a spread preference such as +5 at each of the
#: three.
MAX_ROUND_NUMBERS_TOGETHER = 12
#: RE-DERIVED 2026-11-19 (#902), WITH THE REASON STATED AS THE NOTE ABOVE
#: ASKS: the owner capped a new song at 150 lines, so the domain is no longer
#: ~460 values but 149 (open) and 139 (verse-chorus). At 600 draws a value
#: then expects ~4 draws, not ~1.3, and the fixed 8 above would fail by
#: chance (CI drew three values 9 times each). The two numbers above are
#: kept as the pre-registration's own record; the checks now use the same
#: rules computed for the live domain:
#:   per value: the smallest count k whose chance of being exceeded under
#:     uniform is at most WHOLE_DOMAIN_FALSE_ALARM / |domain| (the ~0.005
#:     over the whole domain stated above);
#:   together: 4 binomial standard deviations above the three values' mean,
#:     rounded up.
#: At the pre-registration's own domains (462 open, 452 verse-chorus) both
#: rules give exactly 8 and 12 (`test_the_rules_give_the_pre_registered_values`),
#: so no tolerance was moved; only the domain they are applied to did.
WHOLE_DOMAIN_FALSE_ALARM = 0.005


def _binomial_above(n, p, k):
    """P(X > k) for X ~ Binomial(n, p)."""
    return 1 - sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def max_per_value(domain_size, n=len(SEEDS)):
    k = 0
    while _binomial_above(n, 1 / domain_size, k) > WHOLE_DOMAIN_FALSE_ALARM / domain_size:
        k += 1
    return k


def max_round_numbers_together(domain_size, n=len(SEEDS), m=len(ROUND_NUMBERS)):
    p = m / domain_size
    return math.ceil(n * p + 4 * math.sqrt(n * p * (1 - p)))


def _draws(form):
    """-> ({seed: the line total the planner DREW}, {seed: that total} for the
    seeds the planner then refused).

    The total is drawn once, before the shape (D7), so the draw is what this
    census measures, refused or not. It is read off the one `rng.choice`
    over the form's fillable totals. SINCE 2026-12-07 a seed can be refused
    after its draw: with no stanza size (owner's ruling, "Remove the
    assumption") the shortest verse-chorus total is 4 lines, and at some
    seeds the shape draw finds no layout that small (owner: "Open it now",
    accepting it). `test_refusals_are_the_known_shortest_total` pins that."""
    fill = sorted(P.fillable_line_counts(form))
    real = random.Random.choice
    drawn, refused = {}, {}
    for s in SEEDS:
        got = []

        def rec(self, seq, _got=got):
            r = real(self, seq)
            if not _got and isinstance(seq, list) and seq == fill:
                _got.append(r)
            return r
        with mock.patch.object(random.Random, "choice", rec):
            try:
                total = P.make_plan(s, form=form)["total_lines"]
            except P.SeedRefused:
                total = None
        drawn[s] = got[0] if got else None
        if total is None:
            refused[s] = drawn[s]
        elif total != drawn[s]:
            raise AssertionError(f"{form} seed {s}: planned {total} lines but "
                                 f"the recorded draw was {drawn[s]}")
    return drawn, refused


class LengthDomain(unittest.TestCase):
    """The derivation's arithmetic, checked by hand rather than by calling
    `fillable_line_counts` and agreeing with it."""

    def test_form_minimum_sections_by_hand(self):
        # open requires no function and no return: zero sections needed.
        self.assertEqual(P.form_min_sections("open"), 0)
        # verse-chorus requires a verse once and a chorus that returns
        # (twice): 1 + 2 = 3.
        self.assertEqual(P.FORM_REQUIRES["verse-chorus"], ("chorus", "verse"))
        self.assertEqual(P.FORM_RECURS["verse-chorus"], ("chorus",))
        self.assertEqual(P.form_min_sections("verse-chorus"), 3)

    def test_domain_recomputed_independently(self):
        # A restatement over the LIVE calibration: it catches the helper and
        # its inputs drifting apart, but it shares the helper's predicate, so
        # it is not the independent oracle. That is the next test.
        song = P.song_line_counts()
        for form, need in (("open", 0), ("verse-chorus", 3)):
            mine = {t for t in song if t >= max(2, need + 1)}
            self.assertEqual(set(P.fillable_line_counts(form)), mine, form)

    def test_controlled_calibration_cases(self):
        # THE INDEPENDENT ORACLE (#693, 3PO): the calibration inputs are
        # replaced by small, explicit fixtures and every expected set below
        # is worked by hand, not computed. Real calibration stays free to
        # move; these pin the DERIVATION from inputs to fillable totals.
        #   line totals G, form minimum sections m (no stanza size since
        #   2026-12-07: a sung section holds one line or more, and one group
        #   of two lines sits inside one section):
        #   fillable = {t in G : t >= max(2, m + 1)}
        cases = [
            # G, open expected, verse-chorus expected (m = 3)
            # 3 one-line sections are 3 lines, but the group needs two lines
            # in one of them: 4 is the first verse-chorus total.
            ({1, 2, 3, 5, 8, 11, 12, 13, 20},
             {2, 3, 5, 8, 11, 12, 13, 20}, {5, 8, 11, 12, 13, 20}),
            ({1, 2, 3, 4, 8}, {2, 3, 4, 8}, {4, 8}),
            # A hole in G stays a hole: 4 is absent, so verse-chorus starts
            # at 11.
            ({2, 3, 11, 13, 14}, {2, 3, 11, 13, 14}, {11, 13, 14}),
            # 1 is never fillable (a group is two lines).
            ({1}, set(), set()),
        ]
        for song, want_open, want_vc in cases:
            with mock.patch.object(P, "song_line_counts",
                                   return_value=frozenset(song)):
                self.assertEqual(set(P.fillable_line_counts("open")),
                                 want_open, (sorted(song), "open"))
                self.assertEqual(set(P.fillable_line_counts("verse-chorus")),
                                 want_vc, (sorted(song), "vc"))

    def test_hand_checked_edges(self):
        song = P.song_line_counts()
        open_, vc = (P.fillable_line_counts(f) for f in ("open", "verse-chorus"))
        # A group is two lines: one line is never fillable, two is. Both
        # edge totals must be in today's gradeable set, or these checks
        # would pass vacuously; if calibration ever drops one, this fails
        # here and says so, rather than skipping silently (Don, #693).
        self.assertIn(2, song, "calibration no longer grades 2 lines")
        self.assertNotIn(1, open_)
        self.assertIn(2, open_)
        # verse-chorus needs three sung sections and one two-line group in
        # one of them: 3 + 1 lines is the first total, one line fewer is not.
        first = P.form_min_sections("verse-chorus") + 1
        self.assertIn(first, song, f"calibration no longer grades {first}")
        self.assertIn(first, vc)
        self.assertNotIn(first - 1, vc)
        # verse-chorus is the open domain with its short end removed, never
        # a different shape.
        self.assertEqual(set(vc), {t for t in open_ if t >= first})
        # The disclosed envelope is the open domain's span.
        self.assertEqual(P.ENVELOPE["total_lines"], (min(open_), max(open_)))

    def test_domain_has_no_favoured_gaps(self):
        # Contiguous today: a hole would make some totals impossible and so
        # others relatively favoured. If calibration ever opens one, this
        # says so instead of letting the uniform test below absorb it.
        for form in ("open", "verse-chorus"):
            d = sorted(P.fillable_line_counts(form))
            self.assertEqual(d, list(range(d[0], d[-1] + 1)), form)


class LengthDraws(unittest.TestCase):
    """The actual draws over the pre-registered seeds."""

    @classmethod
    def setUpClass(cls):
        both = {f: _draws(f) for f in ("open", "verse-chorus")}
        cls.draws = {f: list(d.values()) for f, (d, _r) in both.items()}
        cls.refused = {f: r for f, (_d, r) in both.items()}

    def test_refusals_are_the_known_shortest_total(self):
        # The one refusal accepted with the stanza size's removal: a 4-line
        # verse-chorus draw whose shape draw finds no layout. Anything else
        # refused is a new defect.
        self.assertEqual(self.refused["open"], {})
        shortest = min(P.fillable_line_counts("verse-chorus"))
        self.assertEqual(
            {s: t for s, t in self.refused["verse-chorus"].items()
             if t != shortest}, {})
        print(f"\n  verse-chorus seeds refused at its shortest total "
              f"({shortest} lines): {sorted(self.refused['verse-chorus'])}")

    def test_every_draw_is_in_its_domain(self):
        for form, ds in self.draws.items():
            dom = P.fillable_line_counts(form)
            self.assertFalse([d for d in ds if d not in dom], form)

    def test_the_rules_give_the_pre_registered_values(self):
        for size in (462, 452):
            self.assertEqual(max_per_value(size), MAX_PER_VALUE, size)
            self.assertEqual(max_round_numbers_together(size),
                             MAX_ROUND_NUMBERS_TOGETHER, size)

    def test_no_value_carries_unexplained_mass(self):
        for form, ds in self.draws.items():
            c = collections.Counter(ds)
            limit = max_per_value(len(P.fillable_line_counts(form)))
            heavy = {v: n for v, n in c.items() if n > limit}
            self.assertEqual(heavy, {}, (form, limit))

    def test_round_numbers_are_not_favoured(self):
        for form, ds in self.draws.items():
            c = collections.Counter(ds)
            size = len(P.fillable_line_counts(form))
            for r in ROUND_NUMBERS:
                if r in P.fillable_line_counts(form):
                    self.assertLessEqual(c[r], max_per_value(size), (form, r))
            # Together: see MAX_ROUND_NUMBERS_TOGETHER (added after review).
            self.assertLessEqual(sum(c[r] for r in ROUND_NUMBERS),
                                 max_round_numbers_together(size), form)

    def test_no_band_of_the_domain_is_favoured(self):
        for form, ds in self.draws.items():
            dom = sorted(P.fillable_line_counts(form))
            lo, hi, n = dom[0], dom[-1], len(ds)
            width = (hi - lo + 1) / BINS
            for b in range(BINS):
                a, z = lo + b * width, lo + (b + 1) * width
                p = sum(1 for v in dom if a <= v < z) / len(dom)
                got = sum(1 for v in ds if a <= v < z) / n
                sd = math.sqrt(p * (1 - p) / n)
                self.assertLessEqual(abs(got - p), BIN_SIGMAS * sd,
                                     f"{form} bin {b}: {got:.3f} vs {p:.3f}")


class FormDefaults(unittest.TestCase):
    """Each surface with no shape named, asserted per entrypoint.

    REWRITTEN 2026-12-07 (owner's ruling, "Yes if one is not named pick with
    a seed"): ~~each surface's default was the built-in `open`~~. A plan that
    names no shape draws a catalog shape by its own seed, the same one on
    every surface and every call."""

    def _drawn(self, seed):
        from quality import catalog_draw as CD
        plan = P.make_plan(seed)
        drawn = plan["choices"]["drawn_shape"]
        return plan, drawn, CD

    def test_make_plan_draws_a_catalog_shape_by_the_seed(self):
        for seed in (1, 2, 3):
            plan, drawn, CD = self._drawn(seed)
            first = CD.order(seed)[len(drawn["refused"])]
            self.assertEqual((drawn["id"], drawn["variant"]),
                             (first["id"], first.get("variant", 0)), seed)
            # The contract sits beside the draw and the request records
            # what was sent, no shape and no contract, so the request plans
            # the same song again, the draw included (2026-12-08).
            self.assertEqual(P.catalog_contract(plan)["id"], drawn["id"])
            self.assertNotIn("song_form", plan["request"])
            self.assertIsNone(plan["request"]["form"])
            self.assertEqual(P.make_plan(seed), plan, seed)
            self.assertEqual(P.make_plan(**plan["request"]), plan, seed)

    def test_a_requested_length_draws_among_the_settings_that_fit_it(self):
        # 3PO'S REVIEW OF #1063 (2026-12-08). With a line count and no shape,
        # the draw is among the settings that fit that many lines
        # (`catalog_order.table(lines)`). That table holds settings fitted to
        # the length which the null-length table does not, a ballad's three
        # seven-line verses at 21 lines among them. ~~Drawing from the
        # null-length table~~ left those unreachable at every seed.
        import json
        from quality import catalog_order as CO
        key = lambda c: json.dumps(c, sort_keys=True)
        null = {key(c) for c in CO.table()}
        fits = {key(c) for c in CO.table(21)}
        self.assertTrue(fits - null,
                        "PREMISE: some setting fits 21 lines only once fitted")
        fitted_only = []
        for seed in range(1, 41):
            plan = P.make_plan(seed, lines=21)
            contract = P.catalog_contract(plan)
            drawn = plan["choices"]["drawn_shape"]
            self.assertEqual(plan["total_lines"], 21, seed)
            listed = CO.order(seed, lines=21)[len(drawn["refused"])]
            self.assertEqual((listed["id"], listed.get("variant", 0)),
                             (contract["id"], contract.get("variant", 0)), seed)
            if "counts_draw" in drawn:
                # A setting with more than one count path is planned at the
                # counts this seed drew (`catalog_order.drawn_counts`), so
                # the table's entry names its form and variant only.
                self.assertIn(contract, CO.drawn_counts(listed, seed, 21)[0],
                              seed)
            else:
                self.assertIn(key(contract), fits, seed)
                self.assertEqual(key(listed), key(contract), seed)
            if key(contract) not in null:
                fitted_only.append(seed)
        self.assertTrue(fitted_only, "no seed in 1-40 planned 21 lines in a "
                        "setting fitted to that length")
        # Every form with a setting that fits is drawn, each once.
        self.assertEqual(sorted(c["id"] for c in CO.order(3, lines=21)),
                         sorted(CO.forms(21)))
        # With no length the draw is what it was.
        self.assertEqual(CO.order(5), CO.order(5, lines=None))

    def test_connector_source_sends_no_default_form(self):
        # SOURCE-ONLY, and labelled so. The argv builders send `--form` only
        # when the caller names one; ~~`--form=${a.form || DEFAULT_FORM}`~~
        # sent the built-in `open` for every call that named none.
        mcp = os.path.join(ROOT, "..", "mcp")
        with open(os.path.join(mcp, "lyric_tools.js"), encoding="utf-8") as fh:
            tools = fh.read()
        code = "\n".join(line for line in tools.splitlines()
                         if not line.lstrip().startswith("//"))
        self.assertNotIn("a.form || DEFAULT_FORM", code)
        self.assertEqual(
            tools.count("if (a.catalog_form === undefined && a.form) "
                        "args.push(`--form=${a.form}`);"), 2)

    def _cli(self, *args):
        r = subprocess.run([sys.executable, "-B",
                            os.path.join(ROOT, "lyric_harness.py"), *args],
                           cwd=ROOT, capture_output=True, text=True,
                           timeout=600)
        return r.stdout + r.stderr

    def test_raw_cli_plan_draws_the_same_shape(self):
        _plan, drawn, _CD = self._drawn(1)
        out = self._cli("plan", "--seed=1")
        self.assertIn(f"PLAN: form={drawn['id']} (variant {drawn['variant']}, "
                      f"drawn by the seed) seed=1 ", out)

    def test_raw_cli_finish_rederives_the_drawn_plan(self):
        # `finish` re-derives the plan from --seed; on a draft of the wrong
        # length it refuses and names the plan's total, the drawn shape's.
        plan, _drawn, _CD = self._drawn(1)
        total = plan["total_lines"]
        # Sung lines drawn by seed (the owner's rule), one fewer or one more
        # than the plan's total, so the draft is the wrong length.
        n = total - 1 if total > 1 else total + 1
        short = CL.lines(n, "test_bias_census/finish_short_draft",
                         CL.filter_from(words="3-8", letters=True))
        with tempfile.TemporaryDirectory() as tmp:
            draft = os.path.join(tmp, "short.txt")
            with open(draft, "w", encoding="utf-8") as fh:
                fh.write("\n".join(short) + "\n")
            out = self._cli("finish", draft, "--seed=1")
        self.assertIn(f"the plan declares {total} line(s)", out,
                      f"draw seed={CL.seed()}")


class FrequencyTrace(unittest.TestCase):
    """D6 on #519: no system-chosen word reaches the writer or the draft."""

    @classmethod
    def _draw_unrhymed_draft(cls):
        """4 sung lines, drawn by seed, that must NOT satisfy the AAAA
        all-rhyme mandate. The property is judged by the pronouncing
        dictionary, not by the engine under test: candidates are drawn from
        40 different files and taken in order, keeping a line only when its
        last word shares neither a rhyme key nor a stressed-vowel key with
        a line already kept, so no two of the four rhyme or assonate and
        the four cannot all rhyme under any judge. One tag for the class:
        the three tests below read the same draft."""
        cands = CL.lines(40, "test_bias_census/frequency_trace",
                         CL.filter_from(words="3-8", letters=True,
                                        is_readable=True))
        kept, rhymes, vowels = [], set(), set()
        for line in cands:
            r, a = CL.end_key(line, "rhyme"), CL.end_key(line, "assonance")
            if r is None or a is None or r in rhymes or a in vowels:
                continue
            kept.append(line)
            rhymes.add(r)
            vowels.add(a)
            if len(kept) == 4:
                return kept
        raise AssertionError(f"no 4 unrhymed lines among 40 draws, "
                             f"seed={CL.seed()}")

    @classmethod
    def setUpClass(cls):
        cls.LINES = cls._draw_unrhymed_draft()
        from quality.loop import revise_loop
        from quality.revise import Reviser
        from quality.schemes import mandate
        cls.reviser = Reviser()
        cls.mandate = mandate([[1, 2, 3, 4]], n_lines=4)
        cls.result = revise_loop(cls.reviser, list(cls.LINES), cls.mandate)

    def test_default_stub_changes_nothing(self):
        why = f"draw seed={CL.seed()}"
        self.assertEqual(self.result.lines, self.LINES, why)
        self.assertNotEqual(self.result.stop_reason, "success", why)

    def test_no_brief_offers_candidates(self):
        briefs = self.reviser.brief(list(self.LINES), self.mandate)
        # Non-vacuous (Jony, #693): there are briefs, and every one still
        # HAS the field, so a rename fails here instead of passing silently.
        why = f"draw seed={CL.seed()}"
        self.assertTrue(briefs, why)
        self.assertTrue(all(hasattr(b, "candidates") for b in briefs), why)
        offered = [b for b in briefs if b.candidates]
        self.assertEqual(offered, [], why)

    def test_raw_cli_revise_default_changes_nothing(self):
        # THE CLI PATH (Don, #693): `revise FILE MANDATE` with no --propose
        # runs the stub. This protects the corrected D6 trace on #671 (the
        # suspected leak there was withdrawn); it is not a reproduced defect.
        with tempfile.TemporaryDirectory() as tmp:
            draft = os.path.join(tmp, "d.txt")
            body = "\n".join(self.LINES) + "\n"
            with open(draft, "w", encoding="utf-8") as fh:
                fh.write(body)
            r = subprocess.run([sys.executable, "-B",
                                os.path.join(ROOT, "lyric_harness.py"),
                                "revise", draft, "AAAA"],
                               cwd=ROOT, capture_output=True, text=True,
                               timeout=600)
            out = r.stdout + r.stderr
            with open(draft, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), body)
        why = f"draw seed={CL.seed()}"
        self.assertIn("PROPOSER: stub (the default)", out, why)
        m = re.search(r"DRAFT: handed in 4 line\(s\), md5 (\w+) "
                      r"\u2014 emitted 4 line\(s\), md5 (\w+) \(UNCHANGED\)",
                      out)
        self.assertIsNotNone(m, f"{why}\n{out[-2000:]}")
        self.assertEqual(m.group(1), m.group(2), why)
        self.assertIn("tier 2 was NOT entered", out, why)

    def test_tier_two_is_not_entered_without_a_declared_writer(self):
        reasons = [a.reason for r in self.result.rounds for a in r.attempts]
        seed = f"draw seed={CL.seed()}"
        self.assertTrue(reasons, seed)
        for why in reasons:
            self.assertIn("the PROPOSER declined at attempt 0", why, seed)
            self.assertIn("tier 2 was NOT entered", why, seed)


if __name__ == "__main__":
    unittest.main()
