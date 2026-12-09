"""Production audit regressions; python3 quality/test_production_harness.py."""
import copy
import itertools
import os
import re
import sys
import unittest
import unicodedata
from fractions import Fraction
from unittest.mock import patch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lyric_harness import Lexicon
from quality import corpus_lines as CL
from quality import fit, grid, meter, phonology, plan, schemes

# THE ENGLISH LINES AND WORDS ARE DRAWN (the owner's ruling of 1 Dec 2026: no
# typed lines). Four hundred sung lines of 3 to 6 words are drawn and read in
# order; each line a test needs is the first of its kind.
#   SUNG      a line of letters and spaces only that the reader reads whole.
#             The tests that use it are about what an insertion changes
#             (a run in another script, a bracketed unreadable word), so the
#             plain line is their control.
#   COMPOUND  a line holding a hyphen-joined word, every part in the
#             dictionary, that the reader reads whole once each hyphen is a
#             space. It has its own draw: such lines are few.
# The two words are chosen by CMUdict's own entries (`cmu_raw_entries`, the
# dictionary before any respelling), never by the reader under test:
#   SPLIT     a line-ending word whose entries disagree on the syllable count.
#   SETTLED   a line-ending word with two or more entries, all of one count.
RAW = Lexicon().cmu_raw_entries
_HYPHEN_WORD = re.compile(r"[A-Za-z]+-[A-Za-z]+")


def _counts(word):
    return [sum(p[-1].isdigit() for p in entry) for entry in RAW.get(word, ())]


def _draw():
    got = {}
    for line in CL.lines(400, "production-harness/lines",
                         CL.filter_from("3-6", plain=True)):
        if "sung" not in got and re.fullmatch(r"[A-Za-z ]+", line) \
                and fit.read_line(line).certain:
            got["sung"] = line
    lettered = CL.filter_from("3-6", letters=True)
    for line in CL.lines(40, "production-harness/compound",
                         lambda l: lettered(l) and "--" not in l
                         and _HYPHEN_WORD.search(l) is not None):
        if CL.syllables(line) is not None \
                and fit.read_line(line.replace("-", " ")).certain:
            got["compound"] = line
            break
    for row in CL.draw_words(400, "production-harness/words"):
        counts = _counts(row["word"])
        if "split" not in got and len(set(counts)) > 1:
            got["split"] = row["word"]
        elif "settled" not in got and len(counts) > 1 and len(set(counts)) == 1:
            got["settled"] = row["word"]
    missing = sorted({"sung", "compound", "split", "settled"} - set(got))
    if missing:
        raise SystemExit(f"draw seed {CL.seed()}: the draw holds no {missing}")
    return got


DRAWN = _draw()
SUNG = DRAWN["sung"]
print(f"drawn at seed {CL.seed()} (set {CL.SEED_ENV} to draw others): {DRAWN}")


def blueprint():
    return {"sections": [{"name": "verse", "bars": 2, "meter":
                          {"beats": 4, "unit": 4, "groups": [2, 2]}}],
            "lines": [{"text": SUNG, "section": "verse", "bar": 1,
                       "beat": 1, "duration": 4}]}


class HarnessProduction(unittest.TestCase):
    def test_joint_gate_preserves_a_free_word(self):
        # M-79: five individually reachable, distinct positions consume all
        # five possible words. The final gate must not rely on the sampler.
        p = {"subdivision": 1, "line_slots": [
            {"line": 1, "duration": 5}, {"line": 2, "duration": 5}],
            "groups": "1.head,2.head;1.T2,2.T2;1.T3,2.T3;1.T4,2.T4;1,2"}
        findings = plan.joint_findings(p)
        self.assertEqual({(code, line) for code, line, _ in findings},
                         {("NO_FREE_WORD", 1), ("NO_FREE_WORD", 2)})
        self.assertIn("NO_FREE_WORD", plan.JOINT_CODES)
        # The duration, subdivision and density ceiling must meet here.
        for duration, subdivision in ((5.5, 1), (2.75, 2)):
            with self.subTest(duration=duration, subdivision=subdivision):
                q = copy.deepcopy(p)
                q["subdivision"] = subdivision
                for row in q["line_slots"]:
                    row["duration"] = duration
                self.assertEqual({c for c, _, _ in plan.joint_findings(q)},
                                 {"NO_FREE_WORD"})
        q = copy.deepcopy(p)
        for row in q["line_slots"]:
            row["duration"] = 6
        self.assertEqual(plan.joint_findings(q), [])
        # One fewer pin fits even though the numbered position still reaches
        # the last possible word; reach and participation are different.
        p["groups"] = "1.T5,2.T5"
        self.assertEqual(plan.joint_findings(p), [])
        p["groups"] = "1.head,2.head;1.T1,2.T1;1.T2,2.T2;1.T3,2.T3;1,2"
        self.assertEqual({c for c, _, _ in plan.joint_findings(p)},
                         {"TWO_GROUPS_ONE_WORD"})

    def test_joint_free_word_check_obeys_line_capacity(self):
        # The line's own grid is the capacity: twelve slots hold twelve
        # words, so twelve bindings leave no free word and eleven do.
        p = {"subdivision": 1, "line_slots": [
            {"line": 1, "duration": 12}, {"line": 2, "duration": 12}],
            "groups": ";".join(f"1.T{i},2.T{i}" for i in range(1, 13))}
        self.assertEqual({c for c, _, _ in plan.joint_findings(p)},
                         {"NO_FREE_WORD"})
        p["groups"] = ";".join(f"1.T{i},2.T{i}" for i in range(1, 12))
        self.assertEqual(plan.joint_findings(p), [])
        # No density ceiling caps a roomy line (deleted 2026-09-28): the
        # same twelve bindings on 396 slots leave hundreds of free words.
        p = {"subdivision": 4, "line_slots": [
            {"line": 1, "duration": 99}, {"line": 2, "duration": 99}],
            "groups": ";".join(f"1.T{i},2.T{i}" for i in range(1, 13))}
        self.assertEqual(plan.joint_findings(p), [])

    def test_joint_free_word_check_runs_before_writer_brief(self):
        original = plan.bound_placements

        def exhaust_final_plan(p):
            # Only a finished plan carries the drawn relation disclosure;
            # earlier additive passes still see the actual bindings.
            if "relations" in p:
                sub = p["subdivision"]
                return {s["line"]: [f"T{i}" for i in range(
                            1, int(float(s["duration"]) * sub) + 1)]
                        for s in p["line_slots"]}
            return original(p)

        with patch.object(plan, "bound_placements", side_effect=exhaust_final_plan), \
                patch.object(plan, "writer_brief") as brief:
            with self.assertRaisesRegex(plan.PlanRefused, "NO_FREE_WORD"):
                plan.make_plan(0, lines=24)
            brief.assert_not_called()

    def test_global_relation_feasibility(self):
        # 2026-10-27 (owner-approved plan, D3): the declared type places its
        # own members, so these three plan now — semirhyme's groups are cut
        # to pairs, internal rhyme binds a word inside a line, anaphora the
        # first words — where every group was once bound at its line ends
        # and all three refused.
        # REPINNED 2026-11-21 (bug hunt F21): ~~semirhyme's groups are cut
        # to pairs (`len(g) == 2`)~~ — each later member can run on further
        # past the rhyme, so a group holds two to five members.
        wants = {"schema:semirhyme": lambda g: 2 <= len(g) <= 5,
                 "schema:internal rhyme": lambda g: any("." in m for m in g),
                 "schema:anaphora": lambda g: all(m.endswith(".head") for m in g)}
        # 2026-12-07, the owner: "Remove the setting". ~~Each type declared
        # for the whole song, `make_plan(1, lines=24, relation=relation)`,
        # every group then of that type~~. A plan takes no one type for the
        # whole song; each group's type is drawn by the seed, and a drawn
        # type places its own members exactly as a declared one did. The
        # seeds are walked until each of the three types has been drawn for
        # some group, and every such group has its type's shape.
        seen = {}
        for seed in range(CL.seed(), CL.seed() + 200):
            try:
                p = plan.make_plan(seed)
            except plan.PlanRefused:
                continue
            groups = [g.split(",") for g in (p["groups"] or "").split(";") if g.strip()]
            for gi, g in enumerate(groups):
                r = p["relations"].get(schemes.label((gi,)))
                if r in wants:
                    seen.setdefault(r, []).append(g)
            if set(seen) == set(wants):
                break
        self.assertEqual(set(seen), set(wants),
                         "PREMISE: each type drawn for a group within 200 seeds")
        for relation, shaped in wants.items():
            with self.subTest(relation=relation):
                self.assertTrue(all(shaped(g) for g in seen[relation]),
                                seen[relation])
        # A type the grader can never pass is refused, naming why, when a
        # group is given it. ~~`relation="schema:homoioteleuton"`~~
        with self.assertRaisesRegex(plan.PlanRefused, "marks it forbidden"):
            plan.make_plan(1, lines=24, relations={"A": "schema:homoioteleuton"})
        # REPINNED 2026-11-21 (bug hunt F21): ~~groups="1,2,3" contradicts
        # itself~~. Three members can run on further line by line; past the
        # owner's five, two members must share a run-on and their pair fails.
        # ~~`relation="schema:semirhyme"` for the whole plan~~ (2026-12-07):
        # the group carries the type itself.
        p = plan.make_plan(0, lines=24)
        p.update(relations={"A": "schema:semirhyme"}, relation="", groups="1,2,3")
        self.assertNotIn("GROUP_CONTRADICTS_ITSELF", {r[0] for r in plan.joint_findings(p)})
        p.update(groups="1,2,3,4,5,6")
        self.assertIn("GROUP_CONTRADICTS_ITSELF", {r[0] for r in plan.joint_findings(p)})

    def test_singleton_rosters_terminate(self):
        for functions in (["bridge"], ["intro"], ["outro"], ["verse"]):
            try:
                p = plan.make_plan(1, lines=24, functions=functions)
            except plan.PlanRefused:
                pass
            else:
                self.assertLessEqual({s["function"] for s in p["sections"]}, set(functions))

    def test_mandate_reopen(self):
        original = schemes.mandate("ABAB")
        for kw in ({}, {"default_relation": "class:ASSONANCE"},
                   {"scope": [1, 2, 3]}, {"relations": {"A": "class:ASSONANCE"}}):
            with self.subTest(kw=kw), self.assertRaises(schemes.NoMandate):
                schemes.mandate(original, n_lines=3, **kw)
        updated = schemes.mandate(original, rule=schemes.ReturnRule(return_rhyme="positional"))
        self.assertEqual(updated.rule.return_rhyme, "positional")
        with self.assertRaises(schemes.NoMandate):
            schemes.Mandate(n_lines=3, groups=((1, 4),), labels=("A",))
        identity = schemes.mandate([], n_lines=3, returns=[(1, 3)])
        self.assertEqual(identity.groups, ())
        self.assertEqual(tuple(r.lines for r in identity.returns), ((1, 3),))
        self.assertEqual(identity.free, (2,))
        self.assertEqual(schemes.mandate(None, n_lines=3, returns=[(1, 3)]), identity)
        with self.assertRaises(schemes.NoMandate):
            schemes.mandate([], n_lines=3, returns=[(1, 4)])

    def test_blueprint_rejection_parity(self):
        cases = []
        for field, value in (("bars", 2.8), ("start_bar", 1.9), ("bars", True),
                             ("bars", 0), ("bars", "NaN")):
            b = blueprint(); b["sections"][0][field] = value; cases.append(b)
        for groups in ([-2, 6], [0, 4], [1, 1], "2+2"):
            b = blueprint(); b["sections"][0]["meter"]["groups"] = groups; cases.append(b)
        for field, value in (("bar", 1.9), ("section", "notthere"),
                             ("duration", float("inf")), ("duration", 0)):
            b = blueprint(); b["lines"][0][field] = value; cases.append(b)
        cases += [{"sections": [], "lines": blueprint()["lines"]},
                  {"sections": [None]}, {"sections": "verse"}, []]
        for b in cases:
            errors = []
            for reader in (fit.from_blueprint, grid.song_from_blueprint):
                with self.subTest(b=b, reader=reader.__name__), self.assertRaises(ValueError) as e:
                    reader(copy.deepcopy(b))
                errors.append(str(e.exception))
            self.assertEqual(errors[0], errors[1])

    def test_exact_fractional_coordinates(self):
        b = blueprint()
        b["sections"][0]["meter"] = {"beats": 4.5, "unit": 8, "groups": [2, 2.5]}
        b["lines"][0].update(beat=1.25, duration="7/2")
        _, placements = fit.from_blueprint(b)
        song, _ = grid.song_from_blueprint(b)
        self.assertEqual(placements[0].cycle.pulses, Fraction(9, 2))
        self.assertEqual(song.sections[0].meter.beats, Fraction(9, 2))
        self.assertEqual(placements[0].beat, song.lines[0].beat)
        self.assertEqual(placements[0].duration, Fraction(7, 2))

    def test_text_accountability(self):
        # The drawn line with a Han run set after its first word.
        words = SUNG.split()
        plain = fit.read_line(SUNG)
        self.assertEqual(plain.tokens, tuple(words))
        mixed = " ".join([words[0], "我我我我"] + words[1:])
        r = fit.read_line(mixed)
        self.assertFalse(r.certain)
        self.assertEqual(r.refused[0].token, "我我我我")
        # Reader scheme v2: `widx` indexes `line_tokens` (`tokens`), where the
        # Han run is no English token and is refused, not counted: the units
        # and the tokens are the plain line's.
        self.assertEqual([u.widx for u in r.units],
                         [u.widx for u in plain.units])
        self.assertEqual({u.widx for u in r.units}, set(range(len(words))))
        self.assertEqual(r.tokens, tuple(words))
        # v1 (legacy replay) indexed the whitespace chunks instead: every
        # word after the run sits one further on.
        legacy = fit.read_line(mixed, reader_scheme="v1")
        self.assertEqual([u.widx for u in legacy.units],
                         [w if w == 0 else w + 1
                          for w in (u.widx for u in plain.units)])
        self.assertEqual(legacy.refused[0].token, "我我我我")
        # A hyphen-joined word is read as its parts.
        spaced = fit.read_line(DRAWN["compound"].replace("-", " "))
        compound = fit.read_line(DRAWN["compound"])
        self.assertTrue(compound.certain)
        self.assertEqual(compound.count, spaced.count)
        self.assertEqual(compound.count, CL.syllables(DRAWN["compound"]))
        self.assertEqual(fit.read_line("maa maa,maa", phonology.get("fin")).count, 3)
        text = "rāmaḥ rāmaḥ"
        a, b = (fit.read_line(t, phonology.get("san")) for t in
                (text, unicodedata.normalize("NFD", text)))
        self.assertEqual((a.count, a.certain, a.tokens), (b.count, b.certain, b.tokens))
        self.assertGreater(a.count, 0)
        bracketed = f"{SUNG} ({CL.nonword('production-harness/bracketed')})"
        self.assertTrue(fit.read_line(bracketed).certain)
        self.assertFalse(fit.read_line(bracketed, strip_parens=False).certain)

    def test_ambiguous_reading_accountability(self):
        r = fit.read_line(DRAWN["split"])
        self.assertFalse(r.certain)
        self.assertEqual({f.cause for f in r.refused}, {"UNRESOLVED_READING"})
        settled = fit.read_line(DRAWN["settled"])
        self.assertEqual(settled.count, _counts(DRAWN["settled"])[0])
        self.assertTrue(settled.certain)

    def test_sanskrit_line_mora_mapping(self):
        r = fit.read_line("yam ayuṅkta", phonology.get("san"))
        self.assertEqual(r.count, 5)
        self.assertEqual(r.units[-1].prominence, None)
        self.assertEqual({u.widx for u in r.units}, {0, 1})

    def test_expansion_limits_precede_allocation(self):
        p = fit.Placement(meter.Cycle(groups=(2, 2)), bar=1, duration=10_000_000)
        with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT"):
            fit._slot_positions(p, fit.Subdivision(4, source="audit declaration"))
        with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT"):
            p.cycle.heads_between(0, 10_000_000)
        with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT"):
            fit._uncovered_bars([], 4, 10_000_000, 1)
        with self.assertRaisesRegex(ValueError, "positive"):
            meter.Marker("never", 0).positions(4)

    def test_rolling_dp_matches_exhaustive_assignments(self):
        for slots in range(1, 8):
            for units in range(1, slots + 1):
                prominent, heads = tuple(range(0, units, 2)), set(range(0, slots, 3))
                expected = max(sum(picked[i] in heads for i in prominent)
                               for picked in itertools.combinations(range(slots), units))
                self.assertEqual(fit._max_prominent_on_heads(units, prominent,
                                                            range(slots), heads.__contains__), expected)
        with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT"):
            fit._max_prominent_on_heads(1000, (), range(1001), lambda _: False)

    def test_a_long_plan_is_a_plan_not_an_inspection(self):
        # The 31-line writing cap, the 2,000,000-comparison admission bound
        # and the inspection-only mode that depended on them are deleted
        # (owner ruling 2026-09-28): a declared length is planned and filled
        # like any other, and no plan carries an execution-limit record.
        p = plan.make_plan(13, lines=144)
        self.assertEqual(p["total_lines"], 144)
        self.assertNotIn("execution_limits", p)
        self.assertNotIn("INSPECTION ONLY", p["writer_brief"])
        self.assertFalse(hasattr(plan, "execution_limits"))
        self.assertFalse(hasattr(plan, "draft_execution_bound"))
        filled = plan.fill_plan(p, [SUNG] * 144)
        self.assertEqual(len(filled["lines"]), 144)

    def test_explicit_briefs_are_reproducible_and_satisfied(self):
        wants = ["lines<=60", "sections<=6", "lines_per_section>=2", "group<=4",
                 "uses=verse,chorus", "before=verse,chorus", "pins_per_line<=5"]
        for seed in range(10):
            p = plan.make_plan(seed, wants=wants)
            self.assertTrue(all(plan.sweep_holds(p, plan.parse_sweep_want(w)) for w in wants))
            self.assertEqual(plan.joint_findings(p), [])
            selection = p["choices"]["brief_selection"]
            self.assertEqual(selection["attempts"][-1]["status"], "accepted")
            self.assertLessEqual(len(selection["attempts"]), 64)
            self.assertEqual(p, plan.make_plan(seed, wants=wants))
        with self.assertRaises(plan.PlanRefused):
            plan.parse_sweep_want("bound_words_per_line<=nan")


if __name__ == "__main__":
    unittest.main()
