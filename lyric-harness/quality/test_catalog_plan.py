"""Seeded catalog authoring: exercise the native planner, fill and sweep without specimen lyrics."""
import unittest
from unittest.mock import patch

from quality import plan


def catalog(form_id, sections, rhymes=(), returns=()):
    return {"version": 1, "id": form_id, "scope": "rule", "variant": 0, "counts": {},
            "sections": sections, "rhymeGroups": list(rhymes), "returnGroups": list(returns)}


def terminal_types():
    """-> the relations a prescribed group with no stated type can draw (#902)."""
    from quality.catalog_shape import terminal_rhyme_relation
    return {f"schema:{name}" for name in plan.eligible_types() if terminal_rhyme_relation(name)}


def ends(*lines, relation=None):
    """-> a line-end group as the planner spells it: each line's last word
    for a type the grader judges at a named word (`pair_bindable`), else the
    bare lines, as for a type whose members may span words (#902)."""
    if relation is not None:
        from quality import relations
        schema = plan._schema_of(relation)[1]
        if schema is not None and not relations.pair_bindable(schema):
            return ",".join(map(str, lines))
    return ",".join(f"{line}.endword" for line in lines)


class CatalogPlannerTests(unittest.TestCase):
    def test_catalog_check_keeps_unresolved_and_exceptional_settings_live(self):
        from itertools import cycle
        from quality import catalog_order, catalog_shape, corpus_lines
        settings = catalog_order.order(corpus_lines.seed())
        cases = (plan.SeedRefused, plan.CountSearchPastBound, plan.NoBuiltPattern, plan.PlanRefused)
        self.assertGreaterEqual(len(settings), len(cases))
        faults = [kind(kind.__name__) for _, kind in zip(settings, cycle(cases))]
        with patch.object(catalog_shape, "resolve_catalog_shape", side_effect=faults) as resolve:
            excluded = plan.catalog_exclusions([None, *settings])
        self.assertEqual(resolve.call_count, len(settings))
        self.assertEqual(excluded, {i: str(fault) for i, fault in enumerate(faults, 1)
                                    if type(fault) is plan.PlanRefused})
        for call in resolve.call_args_list:
            self.assertIsNone(call.args[1])
            self.assertTrue(call.kwargs["check_only"])

    def test_catalog_check_validates_the_actual_legacy_form(self):
        for form in plan.PLAN_FORMS:
            with patch.object(plan, "_plan_declarations", wraps=plan._plan_declarations) as actual:
                plan.catalog_exclusions([], form=form)
            self.assertEqual(actual.call_args.args[0], form)
            self.assertTrue(actual.call_args.kwargs["generated"])
        for form in plan.BLOCKED_FORMS:
            with self.assertRaises(plan.PlanRefused):
                plan.catalog_exclusions([], form=form)

    def test_brief_and_report_share_the_catalog_inspection(self):
        from quality import corpus_lines

        # Match the number of comparisons in the native parity run.
        for offset in range(4):
            seed = corpus_lines.seed() + offset
            with self.subTest(seed=seed):
                self._check_catalog_inspection(seed)

    def _check_catalog_inspection(self, seed):
        import lyric_harness as lh
        from quality import corpus_lines, fit, revise, schemes

        built = plan.make_plan(seed)
        lines = corpus_lines.lines(built["total_lines"], self.id(), seed_value=seed)
        mandate = schemes.mandate(
            [g.split(",") for g in built["groups"].split(";") if g],
            len(lines), returns=built["returns"] or None,
            relations=built["relations"], default_relation=built["relation"])
        rv = revise.Reviser(lex=lh.Lexicon(), writing=True)
        options = dict(profile=None, blueprint=plan.fill_plan(built, lines),
                       subdivision=fit.Subdivision(built["subdivision"], source=plan.__name__),
                       assume=None)
        with (patch.object(rv, "inspect", wraps=rv.inspect) as inspect,
              patch.object(rv, "grade", wraps=rv.grade) as grade,
              patch.object(rv, "_group_merges", wraps=rv._group_merges) as merges):
            briefs, found = rv._brief_with_inspection(
                lines, mandate, include_offers=False, **options)
        inspect.assert_called_once_with(lines, mandate, **options)
        grade.assert_called_once()
        merges.assert_called_once()
        self.assertIs(merges.call_args.kwargs["rep"], found["grade"])
        self.assertIs(merges.call_args.args[-1], grade.call_args.kwargs["sections"])
        self.assertEqual(found["merges"], rv.group_merges(
            lines, mandate, profile=options["profile"],
            sections=grade.call_args.kwargs["sections"]))
        self.assertEqual([b.line_no for b in briefs], sorted(found["per_line"]))
        for brief in briefs:
            self.assertIs(brief.findings, found["per_line"][brief.line_no])

    def test_repeated_riff_and_break_are_measured_in_the_filled_score(self):
        import json
        import subprocess
        from copy import deepcopy
        from pathlib import Path
        from quality.catalog_grading import _sections
        script = Path(__file__).resolve().parents[2] / "scripts" / "song_forms.mjs"

        def call(command, **kwargs):
            return json.loads(subprocess.check_output(
                ["node", str(script), command, "vamp-riff-form"],
                input=json.dumps(kwargs), text=True))

        built = plan.make_plan(43, song_form=call("create")["contract"])
        words = ["a b"] * len(built["line_slots"])
        rows = _sections(plan.fill_plan(built, words), [{} for _ in words])
        verdict = lambda parts: call("grade-observations", sections=parts)["verdict"]
        self.assertEqual(verdict(rows), "pass")
        self.assertEqual(rows[1]["lineSpan"][0], rows[1]["lineSpan"][1])
        missing = deepcopy(rows)
        del missing[0]["sectionMelody"]
        self.assertEqual(verdict(missing), "unknown")
        damaged = deepcopy(rows)
        damaged[0]["sectionMelody"]["notes"][0]["pitch_hz"] += 1
        self.assertEqual(verdict(damaged), "fail")
        continued = deepcopy(rows)
        cycle = continued[0]["sectionMelody"]["notes"][:2]
        continued[1]["sectionMelody"]["notes"] = cycle * continued[1]["bars"]
        self.assertEqual(verdict(continued), "fail")
        unmeasured_break = deepcopy(rows)
        beat = unmeasured_break[1]["sectionMelody"]["notes"][0]
        beat["ticks"] -= 1
        unmeasured_break[1]["sectionMelody"]["notes"].append({"ticks": 1, "pitch_hz": 333})
        self.assertEqual(verdict(unmeasured_break), "unknown")

    def test_a_section_with_rows_printed_above_names_the_section_that_printed_them(self):
        """#902 (John: "say repeated lines once"; R2's case): a section whose
        rows under its bracket an earlier section printed names that section,
        by its bracket's name and its count among those brackets, and the one
        it names is the right one when an earlier section of the same name
        has other rows. Only the beats and strong beats repeating names the
        section for those rows alone. Over every catalog form at seed 1, the
        rows each section should get are read from the plan's own fields."""
        import json
        import re
        import subprocess
        from pathlib import Path
        script = Path(__file__).resolve().parents[2] / "scripts" / "song_forms.mjs"
        forms = json.loads(subprocess.check_output(["node", str(script), "list"],
                                                   stdin=subprocess.DEVNULL, text=True))
        fields = ("accompaniment", "closing_chord", "voice_score", "section_melody",
                  "section_parts", "source_role")
        def create(form_id, counts):
            return json.loads(subprocess.run(
                ["node", str(script), "create", form_id], input=json.dumps({"counts": counts}),
                capture_output=True, text=True).stdout)

        named_later = pulses_named = whole_named = taken_by_rule = 0
        for form in forms:
            # A form that needs repeat counts gets each at its least.
            made = create(form["id"], {})
            if made["status"] == "needs-input" and all(n["kind"] == "count" for n in made["needs"]):
                made = create(form["id"], {n["path"]: n["min"] for n in made["needs"]})
            if made["contract"] is None:
                continue
            try:
                built = plan.make_plan(1, song_form=made["contract"])
            except plan.SeedRefused:
                continue
            lines = built["writer_brief"].splitlines()
            # REPINNED 2026-11-30 (the owner's answer of 29 Nov; Refs #913;
            # measured: a section the same as an earlier one of its name, bracket
            # and every row, is one row of its own, "2nd VERSE: as in the 1st
            # VERSE above"): ~~one bracket per section~~ one row per section, its
            # bracket or that row.
            said_once = re.compile(r"^  (\d+)(?:st|nd|rd|th) ([A-Z][A-Z0-9_]*): "
                                   r"as in the (\d+)(?:st|nd|rd|th) \2 above$")
            # AMENDED the same day (the owner's ruling on #913): or the row
            # naming its kind's first section's bracket, with or without its
            # score label ("2nd VERSE, bracket as the 1st VERSE's").
            named_bracket = re.compile(r"^  (\d+)(?:st|nd|rd|th) ([A-Z][A-Z0-9_]*), bracket "
                                       r"(?:and score label )?as the 1st \2's(?:: .+)?$")
            rows = [i for i, line in enumerate(lines)
                    if (re.match(r"^  \[[A-Z]", line) and line.endswith("]"))
                    or said_once.match(line) or named_bracket.match(line)]
            self.assertEqual(len(rows), len(built["sections"]), form["id"])
            brackets = [i for i in rows if not said_once.match(lines[i])]
            seen, rows_of, beats_of, key_of, first_lines = {}, {}, {}, {}, {}
            # The kinds whose first section says every later one has its
            # rows for each line.
            ruled = {m.group(1) for m in (
                re.match(r"^    Every later (\S+) has this \1's (.+), unless that \1 "
                         r"prints its own or says it has none\.$", line) for line in lines)
                if m and "rows for each line" in m.group(2)}
            for i, sec in zip(rows, built["sections"]):
                label = plan.section_label(sec)
                seen[label] = seen.get(label, 0) + 1
                here = (label, seen[label])
                slots = [s for s in built["line_slots"] if s["section"] == sec["name"]]
                own = {k: sec.get(k) for k in fields}
                if "accompaniment" in sec:
                    own["speech"] = slots[-1]["speech_event"]
                if "source_role" in sec or "section_melody" in sec:
                    own["function"] = sec["function"]
                beats = (plan.line_pulses_and_heads(sec, slots[0]) if slots else None)
                ceiling = (int(plan.line_syllable_ceiling(slots[0]["duration"] * built["subdivision"]))
                           if slots else None)
                key = (json.dumps(own, sort_keys=True), repr(beats), ceiling)
                # Its rows for each line: every line's beats and syllable ceiling.
                each = (tuple(repr(plan.line_pulses_and_heads(sec, s)) for s in slots),
                        tuple(int(plan.line_syllable_ceiling(s["duration"] * built["subdivision"]))
                              for s in slots))
                if here[1] == 1:
                    first_lines[label] = each
                key_of[here] = key
                if not slots and not any(own.values()):
                    continue
                first = rows_of.setdefault(key, here)
                under = lines[i + 1:i + 2]
                with self.subTest(form=form["id"], section=sec["name"]):
                    m = said_once.match(lines[i])
                    if m:
                        # Its own name and number, and an earlier section of its
                        # name with the same rows.
                        self.assertEqual((m.group(2), int(m.group(1))), here)
                        named = (label, int(m.group(3)))
                        self.assertLess(named[1], here[1])
                        self.assertEqual(key_of[named], key)
                        whole_named += 1
                        named_later += named[1] > 1
                        continue
                    if first != here:
                        self.assertEqual(under, [f"    as in the {plan._ordinal(first[1])} {first[0]} above"])
                        whole_named += 1
                        named_later += first[0] == label and first[1] > 1
                        continue
                    self.assertFalse(under[0].startswith("    as in the "), under)
                    if beats is None:
                        continue
                    seen_beats = beats_of.setdefault(repr(beats), here)
                    expect = (f"      each line: as in the {plan._ordinal(seen_beats[1])} "
                              f"{seen_beats[0]} above")
                    shown = lines[i + 1:brackets[brackets.index(i) + 1]
                                  if i != brackets[-1] else len(lines)]
                    # REPINNED 2026-11-30 (the owner's ruling on #913, "the two
                    # pointer rows said once per kind"; measured): a later
                    # section whose rows for each line, every line's beats and
                    # syllable ceiling, are its kind's first section's prints
                    # none of them where that first section prints the rule
                    # that every later one of its name has them; ~~it always
                    # named the section it repeats~~ otherwise it still names
                    # the section whose beats it repeats.
                    if label in ruled and here[1] > 1 and each == first_lines[label]:
                        self.assertFalse([r for r in shown if r.startswith("      ")], shown[:6])
                        taken_by_rule += 1
                        continue
                    self.assertEqual(expect in shown, seen_beats != here, shown[:6])
                    pulses_named += seen_beats != here
        # The two cases this test is for are present: a section names a later
        # one of its own name over the first, and a section with other rows
        # names an earlier one for its beats and strong beats alone.
        self.assertGreater(named_later, 0)
        self.assertGreater(pulses_named, 0)
        self.assertGreater(whole_named, named_later)
        print(f"\n  sections that name another: {whole_named}; name a section for its "
              f"beats: {pulses_named}; take their rows for each line by their kind's "
              f"rule: {taken_by_rule}")

    def test_multi_voice_scores_use_actual_written_parts(self):
        import json
        import subprocess
        from copy import deepcopy
        from pathlib import Path
        from quality.catalog_grading import _sections
        script = Path(__file__).resolve().parents[2] / "scripts" / "song_forms.mjs"
        for form, counts in [("canzonet", {"1.1": 2, "1.1.1": 2}), ("glee", {"1.1": 3})]:
            with self.subTest(form=form):
                def run(command, **args):
                    raw = subprocess.check_output(["node", str(script), command, form],
                              input=json.dumps({"counts": counts, **args}), text=True)
                    return json.loads(raw)
                built = plan.make_plan(11, song_form=run("create")["contract"])
                words = ["a b" for _ in built["line_slots"]]
                rows = _sections(plan.fill_plan(built, words), [{} for _ in words])
                score = lambda parts: run("grade-observations", sections=parts)["verdict"]
                self.assertEqual(score(rows), "pass")
                # REPINNED 2026-11-30 (Refs #913; measured: voices that sing the
                # whole-section score at one multiple of each pitch are said for
                # the song, "Scored voices v1, v2 and v3: ... multiplied by 1 for
                # v1, 1.25 for v2 ..."): ~~"Scored voice v2" row~~ v2 is named
                # with its written part, in its own row or in that statement.
                self.assertRegex(built["writer_brief"],
                                 r"Scored voice v2 at |Scored voices [^:\n]*\bv2\b[^\n]* for v2\b")
                missing = deepcopy(rows)
                del missing[0]["sectionParts"]
                self.assertEqual(score(missing), "unknown")
                damaged = deepcopy(rows)
                if form == "glee":
                    damaged[1]["sectionParts"] = deepcopy(damaged[0]["sectionParts"])
                    damaged[1]["sectionMelody"] = deepcopy(damaged[0]["sectionMelody"])
                    self.assertEqual(score(damaged), "fail")
                    player = dict(deepcopy(rows[0]["sectionParts"][0]), performer="p1", kind="instrument")
                    rows[0]["sectionParts"].append(player)
                    self.assertEqual(score(rows), "fail")
                else:
                    voice = damaged[-1]["sectionParts"][1]["melody"]
                    voice["notes"][0]["pitch_hz"] += 7
                    self.assertEqual(score(damaged), "fail")
                    rows[-1]["sectionParts"].pop()
                    self.assertEqual(score(rows), "fail")

    def test_open_catalog_span_and_selected_writer_part_bars_remain_distinct(self):
        import json
        import subprocess
        from pathlib import Path
        import lyric_harness as lh
        from quality.catalog_grading import inspect_catalog
        from quality import revise, schemes
        script = Path(__file__).resolve().parents[2] / "scripts" / "song_forms.mjs"
        select = {"variant": 2, "counts": {"1.1": 0}}
        key = "verse-refrain-with-introductory-verse"
        contract = json.loads(subprocess.check_output(["node", str(script), "create", key],
                              input=json.dumps(select), text=True))["contract"]
        built = plan.make_plan(11, song_form=contract)
        draft = ["one two", "three four", "five six", "seven eight"]
        bp = plan.fill_plan(built, ["one two"] * len(built["line_slots"]))
        bp["lines"] = []
        start = 1
        for sec, bars, text in zip(bp["sections"], (7, 7, 11, 7), draft):
            beats = sec["meter"]["beats"]
            sec["start_bar"], sec["bars"] = start, bars
            pitch = 220 if sec["source_role"] == "part-a" else 285
            ticks = bars * beats
            sec["section_melody"] = {"bars":bars,"meter":sec["meter"],"subdivision":1,
                "notes":[{"pitch_hz":200,"ticks":1},{"pitch_hz":pitch,"ticks":ticks-1}]}
            bp["lines"].append({"section":sec["name"], "text":text, "bar":start, "beat":1, "duration":1})
            start += bars
        lex = lh.Lexicon()
        lex.catalog_selection = {"id":key, **select}
        mandate = schemes.Mandate(n_lines=len(draft))
        lookup = dict(bp)
        del lookup["song_form"]
        self.assertEqual(inspect_catalog(lex, draft, lookup, mandate, {})["verdict"], "pass")
        selected = inspect_catalog(lex, draft, bp, mandate, {})
        self.assertEqual(selected["verdict"], "fail")
        self.assertEqual([r["actual"] for r in selected["checks"] if r["kind"] == "selected-part-bars"], [7,7,11,7])
        self.assertIn("8, 8, 8, 8",built["writer_brief"])
        inspected = revise.Reviser(lex=lex, writing=True).inspect(draft, mandate, blueprint=bp)
        self.assertEqual(
            {finding.subject[0] for finding in inspected["whole"] if finding.code == "CATALOG_FORM_MISMATCH"},
            {f"catalog:{key}:selected-part-bars:section[{i}]" for i in range(1, 5)})

    def test_nested_refrain_spans_and_pitch_survive_seeded_fill_and_grade(self):
        import json
        import subprocess
        from pathlib import Path
        from quality.catalog_grading import _sections
        script = Path(__file__).resolve().parents[2] / "scripts" / "song_forms.mjs"
        for variant in range(4):
            for intro in (0, 1):
                opts = {"variant": variant, "counts": {"1.1": intro}}
                def call(command, **extra):
                    proc = subprocess.run(["node", str(script), command, "verse-refrain-with-introductory-verse"],
                                          input=json.dumps({**opts, **extra}), text=True,
                                          capture_output=True, check=True)
                    return json.loads(proc.stdout)
                with self.subTest(variant=variant, intro=intro):
                    contract = call("create")["contract"]
                    built = plan.make_plan(11, song_form=contract)
                    lines = [str(i + 1) for i in range(len(built["line_slots"]))]
                    bp = plan.fill_plan(built, lines)
                    rows = _sections(bp, [{} for _ in lines])
                    self.assertEqual(sum(r["bars"] for r in rows[intro:]), 16 if variant < 2 else 32)
                    self.assertEqual(call("grade-observations", sections=rows)["verdict"], "pass")
                    del rows[-1]["sectionMelody"]
                    self.assertEqual(call("grade-observations", sections=rows)["verdict"], "unknown")
                    rows[-1]["divisionPath"] = rows[-1]["divisionPath"][:-1]
                    self.assertEqual(call("grade-observations", sections=rows)["verdict"], "fail")

    def test_whole_section_scores_survive_fill_and_observe_actual_events(self):
        from quality.catalog_grading import _sections
        from quality.melody import validate_melody
        parts = [{"unit": "section", "role": "verse", "lines": None, "bars": 8,
                  "sourceRole": group, "melodyGroup": group}
                 for group in ("part-a", "part-b", "part-a")]
        contract = catalog("ternary", parts)
        built = plan.make_plan(11, song_form=contract, lines=6)
        bp = plan.fill_plan(built, [str(n) for n in range(6)])
        phrases = [s["section_melody"] for s in bp["sections"]]
        self.assertEqual(phrases[0], phrases[2])
        self.assertIsNot(phrases[0]["notes"][0], phrases[2]["notes"][0])
        self.assertEqual(phrases[0]["notes"][0]["pitch_hz"], phrases[1]["notes"][0]["pitch_hz"])
        self.assertNotEqual(phrases[0]["notes"][1]["pitch_hz"], phrases[1]["notes"][1]["pitch_hz"])
        for phrase, sec in zip(phrases, bp["sections"]):
            self.assertEqual(phrase, validate_melody(phrase))
            self.assertEqual((phrase["meter"], phrase["bars"]), (sec["meter"], sec["bars"]))
            self.assertIn(f"{phrase['notes'][0]['pitch_hz']} Hz", built["writer_brief"])
        def read_score():
            return _sections(bp, [{} for _ in range(6)])
        self.assertEqual([row["sectionMelody"] for row in read_score()], phrases)
        starts = [section["start_bar"] for section in bp["sections"]]
        self.assertEqual([row["startBar"] for row in read_score()], starts)
        self.assertTrue(all(row["slotsWithinSection"] for row in read_score()))
        for positions in ([1, 1, 1], starts[::-1]):
            for section, start in zip(bp["sections"], positions):
                section["start_bar"] = start
            rows = read_score()
            self.assertEqual([row["startBar"] for row in rows], positions)
            self.assertTrue(any(not row["slotsWithinSection"] for row in rows))
        for section, start in zip(bp["sections"], starts):
            section["start_bar"] = start
        slot = bp["lines"][-1]
        slot["duration"] += 1
        self.assertFalse(read_score()[-1]["slotsWithinSection"])
        slot["duration"] -= 1
        phrases[-1]["notes"][0]["pitch_hz"] += 1
        observed = read_score()
        self.assertNotEqual(observed[0]["sectionMelody"], observed[2]["sectionMelody"])
        self.assertEqual(built["sections"][0]["section_melody"], built["sections"][2]["section_melody"])
        phrases[-1]["notes"][0]["ticks"] = 0
        self.assertIsNone(read_score()[-1]["sectionMelody"])
        del bp["sections"][-1]["section_melody"]
        self.assertNotIn("sectionMelody", read_score()[-1])
        with self.assertRaisesRegex(plan.PlanRefused, "line melody conflicts"):
            plan.make_plan(11, song_form=contract, lines=6, melody=phrases[0])

    def test_verified_catalog_burden_can_open_only_its_complete_alternating_setting(self):
        from quality import grid
        from types import SimpleNamespace
        from lyric_harness import _bind_blueprint_catalog, _catalog_creation
        order = ["burden", "verse", "burden", "verse", "burden"]
        contract = {**catalog("lullay-carol", [{"unit": "section", "role": role, "lines": None}
                                                for role in order]), "scope": "setting", "counts": {"1.2": 2}}
        built = plan.make_plan(11, song_form=contract, lines=10)
        parts = [s["function"] for s in built["sections"]]
        self.assertEqual(parts, order)
        bp = plan.fill_plan(built, ["one"] * 10)
        lex = SimpleNamespace()
        _bind_blueprint_catalog(lex, bp)
        self.assertEqual(grid.placement_findings(parts, selected_roles=lex.catalog_placement_roles), [])
        self.assertIn(("SECTION_NOT_ADJACENT", 0), [(c, i) for c, i, _ in grid.placement_findings(parts)])
        drift = order[:2] + ["chorus"] + order[3:]
        self.assertIn(("SECTION_NOT_ADJACENT", 0), [(c, i) for c, i, _ in grid.placement_findings(
            drift, selected_roles=lex.catalog_placement_roles)])
        # An independently supplied score carries no private plan contract.
        for command in ("song", "brief", "revise", "verify"):
            with self.subTest(command=command):
                pasted = SimpleNamespace()
                _, seeded_contract = _catalog_creation(
                    [command, "--catalog-form=lullay-carol", '--catalog-counts={"1.2":2}'], pasted)
                self.assertIsNone(seeded_contract)
                self.assertEqual(pasted.catalog_placement_roles, tuple(order))
                self.assertEqual(grid.placement_findings(parts, selected_roles=pasted.catalog_placement_roles), [])
                self.assertIn(("SECTION_NOT_ADJACENT", 0), [(c, i) for c, i, _ in grid.placement_findings(
                    drift, selected_roles=pasted.catalog_placement_roles)])
        with self.assertRaises(plan.PlanRefused):
            plan.make_plan(11, song_form={**contract, "scope": "rule"}, lines=10)

    def test_unequal_verse_instances_keep_the_draft_spans_and_disclosed_schemes(self):
        contract = catalog("cherita", [{"unit": "section", "role": "verse", "lines": n}
                                      for n in (1, 2, 3)])
        for seed in (0, 11):
            built = plan.make_plan(seed, song_form=contract, lines=6)
            self.assertEqual([s["lines"] for s in built["choices"]["schemes"].values()], [1, 2, 3])
            self.assertEqual([sum(l["section"] == s["name"] for l in built["line_slots"])
                              for s in built["sections"]], [1, 2, 3])
            self.assertEqual(plan.sweep([seed], song_form=contract, lines=6)["accepted"], [seed])
        for options in ({"lines": 7}, {"wants": ["lines_per_section>=2"]}):
            with self.assertRaises(plan.PlanRefused):
                plan.make_plan(0, song_form=contract, **options)

    def test_wordless_catalog_counts_do_not_use_the_generator_line_bound(self):
        roles = ["verse", "solo", "solo", "solo"]
        contract = catalog("wordless-sections", [
            {"unit": "section", "role": role, "lines": 2 if role == "verse" else None}
            for role in roles])
        for seed in (0, 11):
            baseline = plan.make_plan(seed, song_form=contract, lines=2)
            for wants in (["sections.solo=3"],
                          ["sections=4", "sections.solo>=3", "sections.solo<=3",
                           "sections.verse=1", "sections.chorus=0"]):
                with self.subTest(seed=seed, wants=wants):
                    native = plan.make_plan(seed, song_form=contract, lines=2, wants=wants)
                    for field in ("sections", "line_slots", "groups", "returns"):
                        self.assertEqual(native[field], baseline[field])
                    self.assertEqual(plan.sweep([seed], song_form=contract, lines=2,
                                     wants=[plan.parse_sweep_want(w) for w in wants])
                                     ["accepted"], [seed])
        for atom in ("sections.solo=2", "sections.solo>=4", "sections.solo<=2",
                     "sections=3", "sections>=5", "sections.chorus=1"):
            with self.subTest(atom=atom), self.assertRaises(plan.PlanRefused) as caught:
                plan.make_plan(0, song_form=contract, lines=2, wants=[atom])
            self.assertNotIsInstance(caught.exception, plan.SeedRefused)
            self.assertIn(atom, str(caught.exception))
            self.assertIn("catalog", str(caught.exception))

    def test_catalog_count_path_keeps_structural_and_length_checks(self):
        contract = catalog("wordless-sections", [
            {"unit": "section", "role": role, "lines": 2 if role == "verse" else None}
            for role in ("verse", "solo", "solo", "solo")])
        base = dict(song_form=contract, lines=2, wants=["sections.solo=3"])
        invalid = [
            {"functions": ["verse"]},
            {"form": "verse-chorus"},
            {"lines": 3},
            {"wants": ["sections.solo=3", "lines_per_section>=3"]},
            {"wants": ["sections.solo>=3", "sections.solo<=2"]},
            {"song_form": catalog("bad-placement", [
                {"unit": "section", "role": "verse", "lines": 2},
                {"unit": "section", "role": "intro", "lines": 2}]),
             "lines": 4, "wants": ["sections=2"]},
        ]
        for override in invalid:
            with self.subTest(override=override), self.assertRaises(plan.PlanRefused):
                plan.make_plan(0, **{**base, **override})

    def test_stated_counts_preserve_the_catalog_sequence(self):
        roles = ("chorus", "verse", "chorus")
        contract = catalog("chorus-first", [
            {"unit": "section", "role": role, "lines": 4} for role in roles])
        wants = ["sections=3", "sections.chorus=2", "sections.verse=1"]
        with patch.object(plan, "_sample_pattern", side_effect=AssertionError("drew undeclared shape")):
            for seed in (11, 12):
                native = plan.make_plan(seed, song_form=contract, lines=12, wants=wants)
                self.assertEqual([s["function"] for s in native["sections"]], list(roles))
                self.assertEqual(native["request"]["song_form"], contract)
                self.assertEqual(native["total_lines"], 12)
                self.assertEqual(plan.sweep([seed], song_form=contract, lines=12,
                                            wants=[plan.parse_sweep_want(w) for w in wants])
                                 ["accepted"], [seed])
        with self.assertRaises(plan.PlanRefused):
            plan.make_plan(11, song_form=contract, lines=12, wants=["sections.chorus=1"])

    def test_plan_sweep_and_blueprint_replay_declared_named_shape(self):
        contract = catalog("chorus-first", [
            {"unit": "section", "role": role, "lines": None}
            for role in ("chorus", "verse", "chorus")])
        with patch.object(plan, "_sample_pattern", side_effect=AssertionError("drew undeclared shape")):
            for seed in (11, 12):
                native = plan.make_plan(seed, song_form=contract, lines=12)
                self.assertEqual(plan.sweep([seed], song_form=contract, lines=12)["accepted"], [seed])
                self.assertEqual(native, plan.make_plan(seed, song_form=contract, lines=12))
                self.assertEqual(native["total_lines"], 12)
                self.assertTrue(native["groups"])
                self.assertTrue(native["returns"])
                self.assertEqual(native["request"]["song_form"], contract)
                draft = [str(i) for i in range(12)]
                self.assertEqual(plan.fill_plan(native, draft)["song_form"], contract)

    def test_role_order_and_repeated_lengths_are_constructed_directly(self):
        parts = [
            {"unit": "section", "role": role, "lines": (2 if role == "prechorus" else None)}
            for role in ("verse", "prechorus", "chorus") * 2
        ]
        contract = catalog("verse-prechorus-chorus", parts)
        with patch.object(plan, "_sample_pattern", side_effect=AssertionError("sampled declared order")):
            native = plan.make_plan(11, lines=16, song_form=contract)
        self.assertEqual([s["function"] for s in native["sections"]], [p["role"] for p in parts])
        self.assertEqual(native["total_lines"], 16)
        for section in native["sections"]:
            if section["function"] == "prechorus":
                self.assertEqual(sum(sl["section"] == section["name"] for sl in native["line_slots"]), 2)
        self.assertTrue(native["returns"])

    def test_exact_section_bars_reach_the_plan_grid_and_blueprint(self):
        data = {**catalog("16-bar-blues", [{"unit": "section", "role": "verse", "lines": 4, "bars": 16}]),
                "variant": 1}
        for seed in (11, 12):
            native = plan.make_plan(seed, lines=4, song_form=data)
            self.assertEqual(plan.sweep([seed], lines=4, song_form=data)["accepted"], [seed])
            self.assertEqual(plan.make_plan(seed, lines=4, song_form=data), native)
            self.assertEqual(native["choices"]["bars_per_line"], 4)
            self.assertEqual([slot["bar"] for slot in native["line_slots"]], [1, 5, 9, 13])
            self.assertEqual(native["sections"][0]["bars"], 16)
            blueprint = plan.fill_plan(native, ["1", "2", "3", "4"])
            self.assertEqual(blueprint["sections"][0]["bars"], 16)
            self.assertEqual(blueprint["song_form"], data)
        melody = {"meter": {"beats": 4, "unit": 4, "groups": [2, 2]}, "bars": 4,
                  "subdivision": 1, "notes": [{"pitch_hz": 220, "ticks": 16}]}
        native = plan.make_plan(11, lines=4, song_form=data, melody=melody)
        self.assertEqual(native["melody"], melody)
        self.assertEqual(native["sections"][0]["bars"], 16)
        shorter = {**melody, "bars": 3, "notes": [{"pitch_hz": 220, "ticks": 12}]}
        with self.assertRaisesRegex(plan.PlanRefused, "catalog section bars"):
            plan.make_plan(11, lines=4, song_form=data, melody=shorter)

    def test_bars_in_instrumental_section_do_not_create_lyric_lines(self):
        data = catalog("fixture", [
            {"unit": "section", "role": "verse", "lines": 4, "bars": 8},
            {"unit": "section", "role": "solo", "lines": None, "bars": 6},
            {"unit": "section", "role": "verse", "lines": None}])
        native = plan.make_plan(11, lines=8, song_form=data)
        self.assertEqual([(s["bars"], s["start_bar"]) for s in native["sections"]],
                         [(8, 1), (6, 9), (8, 15)])
        self.assertEqual([s["bar"] for s in native["line_slots"]], [1, 3, 5, 7, 15, 17, 19, 21])
        self.assertEqual(native["total_lines"], 8)

    def test_prescribed_pair_uses_the_native_terminal_binder_and_retains_requested_relation(self):
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 2}], rhymes=[[1, 2]])
        drawn = set()
        for seed in range(5):
            native = plan.make_plan(seed, song_form=data)
            self.assertEqual(native["groups"], ends(1, 2, relation=native["relations"]["A"]))
            self.assertEqual(set(native["relations"]), {"A"})
            self.assertIn(native["relations"]["A"], terminal_types())
            drawn.add(native["relations"]["A"])
            record, = native["choices"]["relations"]["groups"]
            self.assertEqual(record["chosen_from"], f"equal odds over {len(terminal_types())} "
                             "eligible types that rhyme at both line endings")
            self.assertIn(f"the {len(terminal_types())} eligible types that rhyme",
                          native["choices"]["relations"]["chosen_from"])
            self.assertEqual(native["request"]["relations"], {})
            self.assertEqual(plan.fill_plan(native, ["1", "2"])["song_form"], data)
        self.assertGreater(len(drawn), 1)
        # 2026-12-07 (owner: "Remove the setting"): ~~`relation="class:RHYME"`
        # for the whole song~~; the group is given the coarse class itself.
        coarse = plan.make_plan(11, song_form=data, relations={"A": "class:RHYME"})
        self.assertEqual((coarse["groups"], coarse["relations"]), ("1,2", {"A": "class:RHYME"}))
        chosen = plan.make_plan(11, song_form=data, relations={"A": "schema:perfect rhyme"})
        self.assertEqual(chosen["groups"], "1.endword,2.endword")
        self.assertEqual(chosen["relations"], {"A": "schema:perfect rhyme"})
        with self.assertRaisesRegex(plan.PlanRefused, "every selected line ending"):
            plan.make_plan(11, song_form=data, relations={"A": "class:ASSONANCE"})

    def test_each_catalog_rhyme_group_is_judged_by_its_own_type(self):
        # A form with two rhyme groups (#902). The catalog reader also compares
        # each group's last words from the last stressed vowel; that stands in
        # for the coarse class only. A group given a rhyme type is judged by
        # that type, so a pair the type accepts passes even where those
        # sounds differ, and the coarse class still needs them to agree. The
        # mandate is the planner's own, for every type a group can draw.
        from quality import schemes
        from quality.catalog_grading import _native_rhyme
        groups = [[1, 3], [2, 4]]
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 4}],
                       rhymes=groups)
        report = {"verdicts": [{"lines": g, "group": k, "satisfied_by": ["judged"]}
                               for k, g in enumerate(groups)]}

        def judged(**chosen):
            for seed in range(20):
                try:
                    native = plan.make_plan(seed, song_form=data, **chosen)
                    break
                except plan.SeedRefused:
                    continue
            mandate = schemes.mandate([g.split(",") for g in native["groups"].split(";")], 4,
                                      relations=native["relations"],
                                      default_relation=native["relation"])
            result = {"verdict": "fail", "checks": [
                {"kind": "rhyme", "label": "A", "lines": [1, 3], "outcome": "fail"},
                {"kind": "rhyme", "label": "B", "lines": [2, 4], "outcome": "pass"},
                {"kind": "rhyme-distinct", "labels": ["A", "B"], "outcome": "pass"}]}
            return _native_rhyme(result, ["a"] * 4, mandate, report, terminal_groups=groups)

        for relation in sorted(terminal_types()):
            with self.subTest(relation=relation):
                graded = judged(relations={"A": relation, "B": relation})
                self.assertEqual(graded["verdict"], "pass")
                self.assertEqual([c["outcome"] for c in graded["checks"]], ["pass"] * 3)
        # ~~`relation="class:RHYME"` for the whole song~~ (2026-12-07): each
        # group is given the coarse class itself.
        coarse = judged(relations={"A": "class:RHYME", "B": "class:RHYME"})
        self.assertEqual(coarse["verdict"], "fail")
        self.assertEqual([(c["nativeOutcome"], c["identityOutcome"], c["outcome"])
                          for c in coarse["checks"] if c["kind"] == "rhyme"],
                         [("pass", "fail", "fail"), ("pass", "pass", "pass")])

    def test_line_end_groups_draw_types_that_span_words_only_if_they_end_both_lines(self):
        # Read from the registry (#902): a type a catalog group may draw is
        # read at each line's last word, or its members may span words but
        # must each end their line. A type that may sit inside a line, or run
        # across its end, is not drawn.
        from quality import relations
        from quality.catalog_shape import terminal_rhyme_relation
        spanning = [n for n in plan.eligible_types()
                    if any(s.cross_word for s in plan._schema_of(n)[1].spans)]
        self.assertTrue(spanning)
        for name in spanning:
            schema = plan._schema_of(name)[1]
            ends = any(p.kind == "both_line_final" for p in schema.placement)
            with self.subTest(name=name):
                self.assertEqual(terminal_rhyme_relation(name), ends)
        drawn = {f"schema:{n}" for n in spanning if terminal_rhyme_relation(n)}
        self.assertTrue(drawn and drawn <= terminal_types())
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 4}],
                       rhymes=[[1, 3], [2, 4]])
        seen = set()
        for seed in range(60):
            try:
                seen |= set(plan.make_plan(seed, song_form=data)["relations"].values())
            except plan.SeedRefused:
                continue
        self.assertTrue(drawn <= seen, (drawn, seen))
        self.assertFalse(relations.audible_as_end_rhyme(plan._schema_of(sorted(drawn)[0][7:])[1]))

    def test_additional_relation_preserves_the_other_catalog_group(self):
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 4}],
                       rhymes=[[1, 3], [2, 4]])
        for seed in (0, 11):
            native = plan.make_plan(seed, song_form=data, relations={"B": "schema:internal rhyme"})
            self.assertEqual(set(native["relations"]), {"A", "B", "C"})
            self.assertLessEqual({native["relations"]["A"], native["relations"]["B"]}, terminal_types())
            self.assertEqual(native["relations"]["C"], "schema:internal rhyme")
            a, b, extra = native["groups"].split(";")
            rel = native["relations"]
            self.assertEqual((a, b), (ends(1, 3, relation=rel["A"]), ends(2, 4, relation=rel["B"])))
            self.assertRegex(extra, r"^2\.(?:T[0-9]+|head),4\.(?:T[0-9]+|head)$")
            self.assertEqual(plan.fill_plan(native, ["1", "2", "3", "4"])["song_form"], data)
        # ~~`relation="schema:homoioteleuton"` for the whole song~~
        # (2026-12-07): a group given a type the grader can never pass is
        # refused, and the refusal names why.
        with self.assertRaisesRegex(plan.PlanRefused, "marks it forbidden"):
            plan.make_plan(11, song_form=data, relations={"B": "schema:homoioteleuton"})

    def test_extra_relation_binds_every_verbatim_copy_or_refuses_its_actual_placement(self):
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 8}],
                       rhymes=[[1, 2, 7, 8], [3, 4, 5, 6]], returns=[[1, 7, 8]])
        with self.assertRaisesRegex(plan.PlanRefused, "two lines, the second directly after the first"):
            plan.make_plan(11, song_form=data, relations={"A": "schema:interlaced rhyme"})
        native = plan.make_plan(11, song_form=data, relations={"B": "schema:internal rhyme"})
        self.assertEqual(native["relations"]["C"], "schema:internal rhyme")
        layered = plan.make_plan(11, song_form=data, relations={"A": "schema:internal rhyme"})
        members = layered["groups"].split(";")[-1].split(",")
        self.assertEqual([m.split(".")[0] for m in members], ["1", "2", "7", "8"])
        self.assertEqual(layered["returns"], "1,7,8")

    def test_copies_can_bind_the_same_word_for_a_required_identity(self):
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 12}],
                       rhymes=[[1, 2, 3], list(range(4, 13))], returns=[[1, 3]])
        native = plan.make_plan(11, song_form=data, relations={"A": "schema:anaphora"})
        self.assertEqual(native["groups"].split(";")[-1], "1.head,2.head,3.head")
        self.assertEqual(native["returns"], "1,3")

    def test_prescribed_group_remains_whole(self):
        for count in (3, 4):
            lines = list(range(1, count + 1))
            data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": count}], rhymes=[lines])
            for seed in range(5):
                native = plan.make_plan(seed, song_form=data)
                self.assertEqual(native["groups"], ends(*lines, relation=native["relations"]["A"]))
                self.assertIn(native["relations"]["A"], terminal_types())
            chosen = plan.make_plan(11, song_form=data, relations={"A": "schema:perfect rhyme"})
            self.assertEqual(chosen["groups"], ",".join(f"{line}.endword" for line in lines))
            # REPINNED 2026-11-22 (bug hunt F21; the owner's ruling: these
            # groups may run to five): ~~a semirhyme over three or four
            # lines is refused~~. Each member runs on one syllable further
            # than the one before it, so the whole group binds.
            run_on = plan.make_plan(11, song_form=data, relations={"A": "schema:semirhyme"})
            self.assertEqual(run_on["groups"], ",".join(f"{line}.endword" for line in lines))
            with self.assertRaisesRegex(plan.PlanRefused, "group size"):
                plan.make_plan(11, song_form=data, wants=["group<=2"])
        # ...and one line past that limit the whole group cannot bind.
        from quality.relations import OVERHANG_CHAIN_CAP
        lines = list(range(1, OVERHANG_CHAIN_CAP + 2))
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": len(lines)}],
                       rhymes=[lines])
        with self.assertRaisesRegex(plan.PlanRefused, "whole prescribed terminal group"):
            plan.make_plan(11, song_form=data, relations={"A": "schema:semirhyme"})

    def test_prescribed_partition_keeps_each_group_and_its_relation(self):
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 8}],
                       rhymes=[[1, 3], [2, 5, 7], [4, 6, 8]])
        native = plan.make_plan(11, song_form=data, relations={"B": "schema:perfect rhyme"})
        rel = native["relations"]
        self.assertEqual(native["groups"], f"{ends(1, 3, relation=rel['A'])};"
                         f"{ends(2, 5, 7, relation=rel['B'])};{ends(4, 6, 8, relation=rel['C'])}")
        self.assertEqual(native["relations"]["B"], "schema:perfect rhyme")
        self.assertLessEqual({native["relations"]["A"], native["relations"]["C"]}, terminal_types())
        for invalid in ([[1, 3], [2, 3, 5], [4, 6, 8]], [[2, 5, 7], [1, 3], [4, 6, 8]], [[i] for i in range(1, 9)]):
            with self.subTest(groups=invalid), self.assertRaises(plan.PlanRefused):
                plan.make_plan(11, song_form={**data, "rhymeGroups": invalid})

    def test_prescribed_classes_keep_one_member_unpaired_and_cross_real_section_boundaries(self):
        # ABCB | CDAE. D and E have no pair, but they must remain distinct.
        sections = [{"unit": "section", "role": "verse", "lines": 4}] * 2
        classes = [[1, 7], [2, 4], [3, 5], [6], [8]]
        data = catalog("fixture", sections, rhymes=classes)
        native = plan.make_plan(11, song_form=data, relations={"C": "schema:perfect rhyme"})
        rel = native["relations"]
        self.assertEqual(native["groups"], f"{ends(1, 7, relation=rel['A'])};"
                         f"{ends(2, 4, relation=rel['B'])};{ends(3, 5, relation=rel['C'])}")
        self.assertEqual(plan._sweep_coords(native).n_sounds, 5)
        self.assertEqual([s["section"] for s in native["line_slots"]], ["VERSE1"] * 4 + ["VERSE2"] * 4)
        self.assertEqual([s["rgs"] for s in native["choices"]["schemes"].values()],
                         [[0, 1, 2, 1], [0, 1, 2, 3]])
        self.assertEqual(plan.fill_plan(native, ["1"] * 8)["song_form"]["rhymeGroups"], classes)

    def test_fixed_return_has_one_source_and_preserves_all_copy_positions(self):
        data = catalog("fixture", [{"unit": "section", "role": "verse", "lines": 6}],
                       rhymes=[[1, 2, 3, 4], [5, 6]], returns=[[1, 2, 4]])
        native = plan.make_plan(11, song_form=data)
        rel = native["relations"]
        self.assertEqual(native["groups"], f"{ends(1, 3, relation=rel['A'])};{ends(5, 6, relation=rel['B'])}")
        self.assertEqual(native["returns"], "1,2,4")
        for classes in ([[1, 5]], [[1, 2], [2, 3]], [[1, 2, 3, 4]], [[True, 2]]):
            with self.subTest(classes=classes), self.assertRaises(plan.PlanRefused):
                plan.make_plan(11, song_form={**data, "returnGroups": classes})
        with self.assertRaisesRegex(plan.PlanRefused, "differing line requirements"):
            plan.make_plan(11, song_form={**data, "lineRequirements": [{"line": 2, "syllables": 3}]})

    def test_ending_word_rotations_through_fill_and_actual_graded_word_readings(self):
        import json
        from pathlib import Path
        import subprocess
        import lyric_harness as lh
        from quality import schemes
        from quality.catalog_grading import inspect_catalog
        root = Path(__file__).resolve().parents[2]
        lex = lh.Lexicon()
        from quality import revise
        reviser = revise.Reviser(lex=lex, writing=True)
        words = ["one", "two", "three", "four", "five", "six"]
        for form_id, variant in [("tritina", 0), ("sestina", 0), ("canzone", 1), ("canzone", 2)]:
            with self.subTest(form_id=form_id, variant=variant):
                output = subprocess.check_output(["node", str(root / "scripts/song_forms.mjs"), "create", form_id],
                                                 input=json.dumps({"variant": variant}), text=True)
                contract = json.loads(output)["contract"]
                native = plan.make_plan(1, song_form=contract)
                self.assertEqual(plan.sweep([1], song_form=contract)["accepted"], [1])
                self.assertEqual(native["returns"], "")
                classes = contract["endingWords"]["groups"]
                ends = {n: words[i] for i, group in enumerate(classes) for n in group}
                text = ["zero " + ends.get(i, "seven") for i in range(1, native["total_lines"] + 1)]
                gathered = contract["endingWords"].get("gathered", [])
                if gathered:
                    text[gathered[-1] - 1] = " ".join(words[:len(classes)])
                bp = plan.fill_plan(native, text)
                m = schemes.mandate([a.split(",") for a in native["groups"].split(";")],
                                    len(text), relations=native["relations"], default_relation=native["relation"])
                def grade(draft):
                    return inspect_catalog(lex, draft, bp, m, {"verdicts":[]})
                self.assertEqual(grade(text)["verdict"], "pass")
                replaced = text.copy()
                replaced[classes[0][1] - 1] = "zero eight"
                bad = grade(replaced)
                self.assertTrue(any(r["kind"] == "positioned-ending-identity" and r["outcome"] == "fail"
                                    for r in bad["checks"]))
                review = reviser.verify(
                    text, replaced, m, targeted={classes[0][1]}, blueprint=bp)
                self.assertFalse(review["accepted"])
                self.assertEqual(review["coverage_before"]["catalog_form"]["verdict"], "pass")
                self.assertEqual(review["coverage_after"]["catalog_form"]["verdict"], "fail")
                self.assertTrue(any(f["code"] == "CATALOG_FORM_MISMATCH"
                                    for f in review["new_findings"]))
                collapsed = [row.replace("two", "one") for row in text]
                self.assertTrue(any(r["kind"] == "endWord-distinct" and r["outcome"] == "fail"
                                    for r in grade(collapsed)["checks"]))
                if gathered:
                    omitted = text.copy()
                    omitted[gathered[-1] - 1] = "zero nine"
                    self.assertTrue(any(r["kind"] == "gathered-end-words" and r["outcome"] == "fail"
                                        for r in grade(omitted)["checks"]))

    def test_one_returning_end_word_never_exempts_whole_lines_or_their_openings(self):
        import lyric_harness as lh
        from quality import revise, schemes
        r = revise.Reviser(lex=lh.Lexicon(), writing=True)
        m = schemes.mandate([[1, 2]], 4, returns=[["1.endword", "3.endword"]])
        floor, _ = r._floor_for(m)
        # REPINNED 2026-11-22: ~~the floor's declared lexical and opening
        # classes are empty~~ — the checks that read them were removed by the
        # owner's ruling, so the reviser hands the floor no such classes.
        self.assertFalse(hasattr(floor, "declared_lexical_classes"))
        self.assertFalse(hasattr(floor, "declared_opening_classes"))
        self.assertIn((0, 1), floor._pairs(["one"] * 4, "????"))

    def test_relative_lengths_reject_impossible_or_malformed_pairs(self):
        data = catalog("f", [{"unit": "section", "role": "verse", "lines": 4}])
        for key in (0, 2, 3, True):
            with self.subTest(key=key), self.assertRaises(plan.PlanRefused):
                plan.make_plan(11, song_form={**data, "lineRequirements": [{"line": 2, "shorterThan": key}]})
        rows = [{"line": 1, "syllables": 4}, {"line": 2, "syllables": 4, "shorterThan": 1}]
        with self.assertRaisesRegex(plan.PlanRefused, "fewer sung syllables"):
            plan.make_plan(11, song_form={**data, "lineRequirements": rows})

    def test_printed_pause_selects_the_immediately_preceding_word_and_the_line_ending(self):
        from quality.catalog_grading import _reading, inspect_catalog
        from quality import schemes
        import lyric_harness as lh
        lex = lh.Lexicon()
        contract = catalog("leonine-verse", [{"unit": "section", "role": "verse", "lines": None}])
        contract["lineProfile"] = "caesural-rhyme"
        native = plan.make_plan(11, lines=2, song_form=contract)
        self.assertIn("mid-line pause", native["writer_brief"])
        m = schemes.mandate([[1, 2]], 2)
        lines = ["zero one / none", "two | blue"]
        bp = plan.fill_plan(native, lines)
        for line, expected in [(lines[0], "pass"), ("one ten / none", "fail"),
                               ("two / two", "fail"), ("one, none", "unknown"),
                               ("one / none / one", "unknown"), ("red / read", "unknown"),
                               ("one / qzzxv", "unknown"), ("one (two / three) none", "unknown")]:
            with self.subTest(line=line):
                score = inspect_catalog(lex, [line, lines[1]], bp, m, {"verdicts": []})
                self.assertEqual(score["verdict"], expected, score)
                self.assertEqual([c["outcome"] for c in score["checks"]], [expected, "pass"])
        self.assertNotIn("caesuralRhyme", _reading(lex, lines[0]))

    def test_hook_follows_the_form_own_returning_section(self):
        """Every setting the automatic draw can choose: the plan names a hook
        line exactly when the form places a sung section whose row returns
        word for word more than once, and that line is in such a section."""
        import json
        import subprocess
        from collections import Counter
        from pathlib import Path
        from quality import grid
        root = Path(__file__).resolve().parents[2]
        source = ("import { automaticFormCandidates } from './mcp/lyric_form.js';"
                  "process.stdout.write(JSON.stringify("
                  "await automaticFormCandidates({ lines: null })));")
        drawn = json.loads(subprocess.check_output(
            ["node", "--input-type=module", "-e", source], cwd=root, text=True))
        rows = sorted({json.dumps([c["id"], c["variant"], c["counts"]], sort_keys=True): c
                       for c in drawn}.items())
        seen = Counter()
        for index, (key, contract) in enumerate(rows):
            built = None
            for seed in range(10 * index + 1, 10 * index + 11):
                try:
                    built = plan.make_plan(seed, song_form=contract)
                    break
                except plan.PlanRefused:
                    pass
            if built is None:
                seen["unplanned"] += 1
                continue
            count = Counter(s["function"] for s in built["sections"])
            returning = {fn for fn, n in count.items() if n > 1 and getattr(
                grid.SECTION_FUNCTIONS.get(fn), "returns_as", "") == "verbatim"}
            with self.subTest(setting=key):
                if returning:
                    seen["hook"] += 1
                    slot = [s for s in built["line_slots"] if s["line"] == built["hook_slot"]]
                    self.assertEqual(len(slot), 1, built["hook_slot_refused"])
                    self.assertIn(slot[0]["function"], returning)
                    self.assertEqual(built["choices"]["hook"]["value"], built["hook_slot"])
                else:
                    seen["none"] += 1
                    self.assertFalse(built["hook_slot"])
                    self.assertIn(repr(contract["id"]), built["hook_slot_refused"])
                    self.assertNotIn("hook", built["choices"])
        self.assertTrue(seen["hook"] and seen["none"], seen)
        self.assertLess(seen["unplanned"], len(rows) / 10, seen)

    def test_reprise_source_is_drawn_kept_as_declared_or_absent(self):
        """A reprise's first line comes back from the first line of an
        earlier sung section, drawn with equal odds; a copy the form declares
        there is kept; a reprise with nothing sung before it brings back no
        line, and the receipt says so (#902). It used to copy line 1 whatever
        came before."""
        section = lambda role, lines=None: {"unit": "section", "role": role, "lines": lines}
        three = catalog("probe", [section("verse"), section("bridge"), section("reprise")])
        drawn = set()
        for seed in range(1, 9):
            built = plan.make_plan(seed, lines=12, song_form=three)
            firsts = {}
            for slot in built["line_slots"]:
                firsts.setdefault(slot["section"], slot["line"])
            heads = [firsts[s["name"]] for s in built["sections"] if s["function"] != "reprise"]
            target = next(firsts[s["name"]] for s in built["sections"] if s["function"] == "reprise")
            (source, line), = built["choices"]["reprise"]["value"]
            self.assertEqual((line, built["choices"]["reprise"]["sources"]), (target, [heads]))
            self.assertIn(source, heads)
            self.assertIn(f"{source},{target}", built["returns"].split(";"))
            self.assertIn(f"Line {target} opens the reprise by repeating line {source} word for word.",
                          built["writer_brief"])
            self.assertEqual(plan.make_plan(seed, lines=12, song_form=three)["returns"], built["returns"])
            drawn.add(heads.index(source))
        self.assertEqual(drawn, {0, 1})
        declared = catalog("probe", [section("verse", 4), section("reprise", 4)], returns=[[2, 5]])
        built = plan.make_plan(1, lines=8, song_form=declared)
        self.assertEqual(built["returns"], "2,5")
        self.assertNotIn("reprise", built["choices"])
        wordless_first = catalog("probe", [section("solo"), section("reprise"), section("verse")])
        built = plan.make_plan(1, lines=8, song_form=wordless_first)
        self.assertEqual(built["returns"], "")
        self.assertEqual(built["choices"]["reprise"]["value"], [])
        self.assertEqual(built["choices"]["reprise"]["no_line_before"], [1])

    def test_a_drawn_word_place_fits_the_catalog_line_it_is_on(self):
        """A catalog line with an exact syllable or word count holds a tied
        word inside it no deeper than that count, and one word less when the
        line's last word is tied too: the depth `line_fit_conflicts` charges
        before it refuses the seed. Every draw the planner makes is read where
        the line counts are checked, refused or not, for every setting of the
        automatic draw whose lines carry such a count, at seeds 1 to 6. A
        whole-line copy shares the count and the tied words of each line it
        copies. The draw itself keeps a tied word within the line's count; a
        tied last word on top of a word at the count is left to the gate and
        does not occur in this window, so a failure that reads "last word
        tied" True is the gate's case, not a broken room check."""
        import json
        import subprocess
        from pathlib import Path

        from quality import catalog_shape
        form_js = Path(__file__).resolve().parents[2] / "mcp" / "lyric_form.js"
        listed = subprocess.check_output(
            ["node", "--input-type=module", "-e",
             ("const { automaticFormCandidates } = await import(process.argv[1]);"
              "const all = await automaticFormCandidates({});"
              "console.log(JSON.stringify(all.filter((c) => (c.lineRequirements || []).some("
              "(r) => 'syllables' in r || 'words' in r || 'stress' in r))));"),
             form_js.as_uri()], text=True, stdin=subprocess.DEVNULL)
        settings = json.loads(listed)

        def count(row):
            counts = [row[key] for key in ("syllables", "words") if key in row]
            if "stress" in row:
                counts.append(len(row["stress"]))
            return min(counts) if counts else None

        read, deep = [], []
        real = catalog_shape.line_fit_conflicts

        def gate(native, requirements, bound_copy_lines=()):
            rows = {row["line"]: row for row in requirements}
            classes = {}
            if native["returns"]:
                groups = [m.split(",") for m in native["returns"].split(";") if m]
                rule = plan.SC.ReturnRule()
                for item in plan.SC._normalise_returns(groups, native["total_lines"], rule):
                    if item.verbatim is True and not item.placed:
                        classes.update((i, item.lines) for i in item.lines)
            places = plan.bound_placements(native)
            for members in sorted({classes.get(i, (i,)) for i in places}):
                counts = [count(rows[i]) for i in members if i in rows]
                counts = [c for c in counts if c is not None]
                if not counts:
                    continue
                words = {plan.placement_word(p) for i in members for p in places.get(i, ())}
                last_tied = int(plan.LAST_WORD in words)
                for line in members:
                    for place in places.get(line, ()):
                        word = plan.placement_word(place)
                        if not str(place).startswith("T") or word == plan.LAST_WORD:
                            continue
                        read.append(word)
                        if word + last_tied > min(counts):
                            deep.append((current[0], current[1], line, place, min(counts), bool(last_tied)))
            return real(native, requirements, bound_copy_lines)

        current = [None, None]
        lengths = []
        with patch.object(catalog_shape, "line_fit_conflicts", gate):
            for setting in settings:
                key = f"{setting['id']} {setting['variant']} {json.dumps(setting['counts'])}"
                lengths.append(sum(s.get("lines", 0) for s in setting["sections"]))
                for seed in range(1, 7):
                    current[:] = [key, seed]
                    try:
                        plan.make_plan(seed, song_form=setting)
                    except plan.PlanRefused:
                        pass
        # The window holds long settings and real draws on counted lines, so
        # it cannot pass on nothing.
        self.assertGreaterEqual(max(lengths), 140)
        self.assertGreaterEqual(len(read), 200, f"{len(read)} places read")
        self.assertEqual(deep[:8], [], f"{len(deep)} of {len(read)} places sit past what the line holds "
                                       "(setting, seed, line, place, the line's count, last word tied)")

    def test_the_room_check_moves_no_plan_the_gate_accepts(self):
        """The room `fit_type` keeps a tied word in (`catalog_line_rooms`)
        only redraws what `line_fit_conflicts` would refuse. Every setting of
        the automatic draw whose lines carry a syllable, word or stress count
        is planned at seeds 1 to 6 twice in one process, with the room check
        taken out and as shipped: a seed that plans without it plans the same
        bytes with it, and a seed refused without it either plans with it or
        is refused with the same codes."""
        import hashlib
        import json
        import re
        import subprocess
        from pathlib import Path
        form_js = Path(__file__).resolve().parents[2] / "mcp" / "lyric_form.js"
        listed = subprocess.check_output(
            ["node", "--input-type=module", "-e",
             ("const { automaticFormCandidates } = await import(process.argv[1]);"
              "const all = await automaticFormCandidates({});"
              "console.log(JSON.stringify(all.filter((c) => (c.lineRequirements || []).some("
              "(r) => 'syllables' in r || 'words' in r || 'stress' in r))));"),
             form_js.as_uri()], text=True, stdin=subprocess.DEVNULL)
        settings = json.loads(listed)
        real = plan.fit_type

        def without_rooms(*args, rooms=None, **kwargs):
            return real(*args, **kwargs)

        def outcome(setting, seed):
            try:
                built = plan.make_plan(seed, song_form=setting)
            except plan.PlanRefused as exc:
                return "refused", sorted(set(re.findall(r"\b[A-Z]+(?:_[A-Z]+)+\b", str(exc))))
            return "planned", hashlib.sha256(json.dumps(built, sort_keys=True, default=str).encode()).hexdigest()

        kept, rescued, moved, changed = 0, 0, [], []
        for setting in settings:
            key = f"{setting['id']} {setting['variant']} {json.dumps(setting['counts'])}"
            for seed in range(1, 7):
                with patch.object(plan, "fit_type", without_rooms):
                    before = outcome(setting, seed)
                after = outcome(setting, seed)
                if before[0] == "planned":
                    kept += 1
                    if after != before:
                        moved.append((key, seed, after[0]))
                elif after[0] == "planned":
                    rescued += 1
                elif after != before:
                    changed.append((key, seed, before[1], after[1]))
        # The check acts in this window (refused seeds plan with it), and the
        # window holds enough working plans that keeping them means something.
        self.assertGreaterEqual(kept, 500, f"{kept} working plans")
        self.assertGreater(rescued, 0)
        self.assertEqual(moved[:8], [], f"{len(moved)} of {kept} working plans moved")
        self.assertEqual(changed[:8], [], f"{len(changed)} refused seeds changed their codes")

    def test_an_ensemble_reprise_is_drawn_no_longer_than_the_solo_verse_before_it(self):
        """2026-11-30 (the owner's list of 30 Nov, item 5: consort song
        setting 0044 is offered but never plans). A setting that closes on an
        ensemble reprise holds the reprise to no more lines than the solo verse
        before it (`make_plan`). The resolver drew the two lengths without that
        rule, and the planner then refused the seed: the automatic draw's
        setting of 36 verses planned at 3 of seeds 1 to 300 on main
        b70453ca8c, and every one of its 8 settings lost most seeds the same
        way. A split that breaks the rule is now drawn again, so every such
        setting plans at every seed of a printed population, with its reprise
        no longer than the verse before it. A length no split can fill is
        refused as the request it is, not as a seed."""
        import json
        import random
        import subprocess
        from collections import Counter
        from pathlib import Path
        form_js = Path(__file__).resolve().parents[2] / "mcp" / "lyric_form.js"
        listed = subprocess.check_output(
            ["node", "--input-type=module", "-e",
             ("const { automaticFormCandidates } = await import(process.argv[1]);"
              "const all = await automaticFormCandidates({});"
              "console.log(JSON.stringify(all.filter("
              "(c) => c.sections.at(-1).vocalDuty === 'reprise')));"),
             form_js.as_uri()], text=True, stdin=subprocess.DEVNULL)
        settings = json.loads(listed)
        self.assertGreaterEqual(len(settings), 2)
        seed_of_seeds = 20261130
        seeds = sorted(random.Random(seed_of_seeds).sample(range(1, 2000), 12))
        print(f"\n  ensemble-reprise population: seed {seed_of_seeds} drew {seeds}")
        refused = []
        for setting in settings:
            for seed in seeds:
                try:
                    built = plan.make_plan(seed, song_form=setting)
                except plan.SeedRefused as exc:
                    refused.append((setting["counts"], seed, str(exc)))
                    continue
                sizes = Counter(slot["section"] for slot in built["line_slots"])
                last, before = built["sections"][-1]["name"], built["sections"][-2]["name"]
                self.assertLessEqual(sizes[last], sizes[before], (setting["counts"], seed))
        self.assertEqual(refused[:4], [], f"{len(refused)} of {len(settings) * len(seeds)} refused")
        # The setting with the most verses, v of them before its reprise, at
        # 2v lines: two lines a verse leave none for the reprise, and one line
        # a verse leaves v for it, longer than its verse (and leaves no
        # section of two lines for a rhyme pair). No seed can fill it.
        # REPINNED 2026-12-07: ~~36 verses at 150 lines, 4 lines a verse~~.
        # The 37-section cap and the four-line section were read off one
        # writer's poems and are gone (owner's rulings, "Nothing" and "Remove
        # the assumption"), so the widest setting and its impossible length
        # are found, not typed.
        widest = max(settings, key=lambda s: sum(s["counts"].values()))
        verses = widest["sections"][:-1]
        self.assertEqual({s["role"] for s in verses}, {"verse"}, "PREMISE")
        with self.assertRaises(plan.PlanRefused) as cm:
            plan.make_plan(1, song_form=widest, lines=2 * len(verses))
        self.assertNotIsInstance(cm.exception, plan.SeedRefused)
        self.assertIn("closing ensemble reprise", str(cm.exception))

    def test_conflicting_declaration_and_unknown_fields_refuse(self):
        base = catalog("hookless-rap-track", [{"unit": "section", "role": "verse", "lines": 2}])
        with self.assertRaises(plan.PlanRefused):
            plan.make_plan(11, lines=3, song_form=base)
        with self.assertRaises(plan.PlanRefused):
            plan.make_plan(11, song_form={**base, "unknown_coordinate": 1})
        with self.assertRaises(plan.PlanRefused):
            plan.make_plan(11, song_form={**base, "returnGroups": [[1, 3]]})


class MelodyScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from quality import catalog_order, corpus_lines, melody
        start = corpus_lines.seed()
        settings = catalog_order.order(start)
        scored = [c for c in settings if any("melodyGroup" in s for s in c["sections"])]
        cls.cases = []
        for seed in range(start, start + len(settings)):
            for contract in scored:
                with patch.object(melody, "validate_melody", wraps=melody.validate_melody) as check:
                    try:
                        plan.make_plan(seed, song_form=contract)
                    except plan.PlanRefused as exc:
                        if isinstance(exc.__cause__, melody.MelodyValidationError):
                            phrase, = check.call_args.args
                            cls.cases.append((contract, seed, phrase, str(exc.__cause__)))

    def test_drawn_section_melody_refuses_only_its_seed(self):
        self.assertTrue(self.cases)
        successors = []
        for contract, seed, _, reason in self.cases:
            with self.subTest(form=contract["id"], seed=seed):
                result = plan.sweep([seed, seed + 1], song_form=contract)
                refusal, = [r for r in result["refusals"] if seed in r["seeds"]]
                self.assertEqual((refusal["scope"], refusal["reason"]), ("seed", reason))
                if seed + 1 in result["accepted"]:
                    successors.append(seed + 1)
        self.assertTrue(successors)

    def test_stated_melody_note_limit_refuses_the_request(self):
        import random
        from quality import catalog_order
        self.assertTrue(self.cases)
        for _, seed, phrase, reason in self.cases:
            with self.subTest(seed=seed):
                # Replay the generator's rejected phrase unchanged as a declaration.
                eligible = [c for c in catalog_order.order(seed)
                            if not c["counts"] and not any("melodyGroup" in s or "bars" in s
                                                          for s in c["sections"])]
                contract = random.Random(seed).choice(eligible)
                result = plan.sweep([seed, seed + 1], song_form=contract, melody=phrase)
                refusal, = result["refusals"]
                self.assertEqual((refusal["scope"], refusal["seeds"], refusal["reason"]),
                                 ("request", [seed, seed + 1], reason))


class CountDrawChildTests(unittest.TestCase):
    """The planner's count draw asks a `node` child (`catalog_order._ask`).
    A child that never answers, dies mid-draw, or cannot start ends the plan
    in a refusal that names its next step, never a traceback (owner's ruling,
    2026-12-14: every stop ends in a call, at exit 0)."""

    def _deferred_setting(self):
        from quality import catalog_order, corpus_lines
        seed = corpus_lines.seed()
        catalog_order.table(None)
        deferred = catalog_order._DEFERRED[None]
        listed = [c for c in catalog_order.order(seed)
                  if (c["id"], c.get("variant", 0)) in deferred]
        self.assertTrue(listed, "PREMISE: the catalog has a setting whose "
                                "counts each plan draws")
        return listed[0], seed

    def _refused(self, **patches):
        from quality import catalog_order
        contract, seed = self._deferred_setting()
        catalog_order._drop()
        try:
            with patch.dict(catalog_order._DRAWS, clear=True), \
                    patch.multiple(catalog_order, **patches):
                with self.assertRaises(catalog_order.CountDrawUnread) as caught:
                    catalog_order.drawn_counts(contract, seed)
            self.assertIn("nothing was decided", str(caught.exception))
            return str(caught.exception)
        finally:
            catalog_order._drop()

    def test_a_child_that_never_answers_is_refused_inside_the_bound(self):
        said = self._refused(
            _SERVE="process.stdin.on('data', () => {});",
            _ANSWER_SECONDS=1)
        self.assertIn("did not answer within 2 seconds", said)

    def test_both_tries_end_inside_the_calls_own_deadline(self):
        # A call through the connector carries its deadline; a child that
        # never answers is refused a reserve before it, however long
        # `_ANSWER_SECONDS` is. The reserve is worked out once per ask (the
        # connector's own: 5% of the time left, at most one second), so both
        # tries together keep all of it. Twenty seconds left gives a real
        # call's reserve, one second; the test asks for half of it still to
        # be there when the refusal is raised, the other half being room to
        # start and stop the child.
        import os
        import time
        self._deferred_setting()  # the catalog table, read before the clock
        left = 20.0
        reserve = min(1.0, left * 0.05)
        with patch.dict(os.environ, {"LYRIC_REQUEST_DEADLINE_MS":
                                     str((time.time() + left) * 1000)}):
            began = time.monotonic()
            self._refused(_SERVE="process.stdin.on('data', () => {});",
                          _ANSWER_SECONDS=300)
            took = time.monotonic() - began
        self.assertLess(took, left - reserve / 2,
                        f"refused after {took:.3f}s, less than half of the "
                        f"{reserve}s reserve before the {left}s deadline")

    def test_a_child_killed_mid_draw_is_refused(self):
        said = self._refused(
            _SERVE="process.stdin.once('data', () => process.exit(0));")
        self.assertIn("stopped without answering", said)

    def test_a_missing_node_is_refused(self):
        from quality import catalog_order

        def missing(*_args, **_kw):
            raise FileNotFoundError("node")
        with patch.object(catalog_order.subprocess, "Popen", missing):
            said = self._refused(_ANSWER_SECONDS=catalog_order._ANSWER_SECONDS)
        self.assertIn("could not be started", said)

    def test_the_next_draw_after_a_refusal_answers(self):
        from quality import catalog_order
        self._refused(_SERVE="process.stdin.once('data', () => process.exit(0));")
        contract, seed = self._deferred_setting()
        with patch.dict(catalog_order._DRAWS, clear=True):
            settings, record = catalog_order.drawn_counts(contract, seed)
        self.assertIsInstance(settings, list)
        self.assertIn("rule", record)


    def test_the_planner_refuses_with_the_next_call_when_the_child_gives_none(self):
        from quality import catalog_order, corpus_lines

        def unread(*_args, **_kw):
            raise catalog_order.CountDrawUnread(
                "the count draw in mcp/lyric_form.js could not be read: it "
                "stopped without answering. Nothing was planned, and nothing "
                "was decided about the seed or the request.")
        seed = corpus_lines.seed()
        for name in ("order", "drawn_counts"):
            with self.subTest(call=name), \
                    patch.object(catalog_order, name, unread), \
                    self.assertRaises(plan.PlanRefused) as caught:
                plan._plan_drawn_shape(seed)
            self.assertIsInstance(caught.exception, plan.ToolUnanswered)
            self.assertNotIsInstance(caught.exception, plan.SeedRefused)
            self.assertIn("nothing was decided", str(caught.exception))
        # ...and a sweep records it as neither the seed's nor the request's
        # refusal, so the server names the same call again.
        with patch.object(catalog_order, "order", unread):
            _seed, kind, _held, why = plan._sweep_one((seed, [], {}))
        self.assertEqual((kind, why[0]), ("refused", "repeat"))


class RefusedWindowTests(unittest.TestCase):
    """A sweep window in which no seed planned (review of #1126): seeds that
    met a tool with no answer were never judged, so they count toward no
    bound, and a window of only those names the next sweep. Every window,
    count and split comes from the seed and the program."""

    @classmethod
    def setUpClass(cls):
        import os
        import random
        import re
        from quality import corpus_lines
        root = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        with open(os.path.join(root, "mcp", "lyric_tools.js"),
                  encoding="utf-8") as f:
            widest = int(re.search(r"^const MAX_SWEEP_SEEDS = (\d+);$",
                                   f.read(), re.M).group(1))
        cls.start = corpus_lines.seed()
        stream = random.Random(f"refused-window:{cls.start}")
        # The connector's own widest window bounds the draw; a window needs
        # a judged and an unjudged seed for the mixed case.
        cls.count = stream.randint(2, widest)
        cls.unjudged = stream.randint(1, cls.count - 1)
        cls.said = (f"seed {cls.start}, window {cls.count}, "
                    f"{cls.unjudged} unjudged in the mixed window")

    def seeds(self, offset, size):
        return list(range(self.start + offset, self.start + offset + size))

    def test_a_window_of_unjudged_seeds_names_the_next_sweep_and_no_bound(self):
        import lyric_harness as LH
        way_on, bound, unjudged = LH._refused_window(
            [{"scope": "repeat", "seeds": self.seeds(0, self.count)}],
            self.count)
        self.assertEqual((bound, unjudged), (None, self.count), self.said)
        self.assertIn("sweep the next window", way_on)
        self.assertNotIn("request-scope", way_on)

    def test_a_mixed_window_bounds_only_its_judged_seeds(self):
        import lyric_harness as LH
        judged = self.count - self.unjudged
        way_on, bound, unjudged = LH._refused_window(
            [{"scope": "seed", "seeds": self.seeds(0, judged)},
             {"scope": "repeat", "seeds": self.seeds(judged, self.unjudged)}],
            self.count)
        self.assertEqual(unjudged, self.unjudged, self.said)
        self.assertAlmostEqual(bound, 1.0 - 0.05 ** (1.0 / judged))
        self.assertIn(f"none of the {judged} seed(s) judged planned", way_on)
        # ...and with no unjudged seed, the line is as before.
        way_on, bound, unjudged = LH._refused_window(
            [{"scope": "seed", "seeds": self.seeds(0, judged)}], judged)
        self.assertEqual(unjudged, 0, self.said)
        self.assertIn(f"none of the {judged} seed(s) planned", way_on)

    def test_a_sweep_with_no_node_records_its_seeds_as_unjudged(self):
        # The command line, with no `node` on the path: every seed meets
        # the catalog tool with no answer.
        import json
        import os
        import subprocess
        import sys
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.pathsep.join(
            d for d in os.environ.get("PATH", "").split(os.pathsep)
            if not os.path.exists(os.path.join(d, "node")))
        window = f"--sweep={self.start}-{self.start + self.count}"
        out = subprocess.run(
            [sys.executable, "lyric_harness.py", "plan", window],
            cwd=root, capture_output=True, text=True, timeout=600,
            env={**os.environ, "PATH": path}).stdout
        line = [ln for ln in out.splitlines() if "lyric result:" in ln]
        self.assertTrue(line, f"{self.said}: {out[-2000:]}")
        sweep = json.loads(line[-1].split("lyric result:", 1)[1])["sweep"]
        self.assertEqual(sweep["outcome"], "planner refused every seed")
        self.assertEqual(sweep["unjudged"], self.count, self.said)
        self.assertNotIn("plan_share_bound", sweep)
        self.assertIn("sweep the next window", out)


class StatedLengthDrawTests(unittest.TestCase):
    """A stated length a setting served before counts were drawn by seed is
    still served (review of #1126): for every setting the length filter
    keeps at that length, the seed's count draw offers a ready setting."""

    def test_every_kept_length_draws_a_ready_setting(self):
        import random
        from quality import catalog_order, corpus_lines
        seed = corpus_lines.seed()

        def known(contract):
            return sum(s.get("lines") or 0 for s in contract["sections"])
        # The lengths drawn from those the catalog's own settings carry.
        lengths = sorted({known(c) for c in catalog_order.table(None)} - {0})
        drawn = random.Random(f"stated-length:{seed}").sample(
            lengths, min(4, len(lengths)))
        checked = 0
        for lines in drawn:
            catalog_order.table(lines)
            deferred = catalog_order._DEFERRED[lines]
            for contract in catalog_order.table(lines):
                if (contract["id"], contract.get("variant", 0)) not in deferred:
                    continue
                settings, record = catalog_order.drawn_counts(
                    contract, seed, lines)
                checked += 1
                self.assertTrue(settings, f"{lines} lines, seed {seed}: "
                                          f"{contract['id']} drew nothing "
                                          f"({record})")
        print(f"stated lengths {drawn}: {checked} kept settings each drew "
              "a ready one")
        self.assertGreater(checked, 0, "PREMISE: a drawn length keeps a "
                                       "setting whose counts are drawn")


class ReplayUnderWantsTests(unittest.TestCase):
    """A sweep accepts a seed's plan drawn with no wants, then plans it again
    conditioned on them. The second plan lands on the same drawn shape AND
    the same drawn count setting (review of #1126, finding 16)."""

    def test_conditioned_plan_keeps_the_accepted_count_setting(self):
        import random
        from quality import corpus_lines
        stream = random.Random(f"replay-under-wants:{corpus_lines.seed()}")
        found = 0
        for _ in range(40):
            seed = stream.randrange(2 ** 31)
            try:
                base = plan.make_plan(seed)
            except plan.PlanRefused:
                continue
            shape = base["choices"].get("drawn_shape") or {}
            if not shape.get("counts_draw"):
                continue
            # Wants the base already meets, read off the base itself.
            wants = [f"lines={base['total_lines']}",
                     f"sections={len(base['sections'])}"]
            again = plan.make_plan(seed, wants=wants)
            shape2 = again["choices"]["drawn_shape"]
            self.assertEqual((shape2["id"], shape2["variant"]),
                             (shape["id"], shape["variant"]), f"seed {seed}")
            self.assertEqual(shape2["contract"]["counts"],
                             shape["contract"]["counts"], f"seed {seed}")
            self.assertEqual(shape2["counts_draw"]["tried"],
                             shape["counts_draw"]["tried"], f"seed {seed}")
            found += 1
            if found >= 3:
                break
        self.assertGreater(found, 0, "PREMISE: a drawn seed lands on a shape "
                                     "whose counts are drawn")


if __name__ == "__main__":
    unittest.main()
