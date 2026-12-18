"""Exercise count witnesses from the dictionary, song collection and catalog."""
import copy
from itertools import combinations, count, product
import json
from pathlib import Path
import random
import subprocess
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

import lyric_harness as lh
from quality import corpus_lines as corpus, g2p
from quality.catalog_grading import _count_choices, _count_readers, _reading
from quality.pronunciation import pin_readings
from quality.test_meter_rules import digits, mask


def _size(phones):
    return len(digits(phones))


def _reference_count_readers(lex, lines, blueprint):
    """The exhaustive main walk, retained only to check ordered parity."""
    from quality.pronunciation import pin_readings

    form = blueprint.get("song_form", {}) if isinstance(blueprint, dict) else {}
    requirements = form.get("lineRequirements", getattr(lex, "catalog_line_requirements", ()))
    choices = {}
    for row in requirements:
        n = row["line"]
        if "syllables" in row and 1 <= n <= len(lines):
            text = lines[n - 1]
            if text not in choices:
                if next(_count_choices(lex, text, row), None) is not None:
                    choices[text] = row
    if not choices:
        return
    # Traverse the product lazily. Restart a line only when an earlier
    # line changes, without materializing every witness for any line.
    rows = list(choices.items())
    combination = [None] * len(rows)
    stack = [_count_choices(lex, *rows[0])]
    while stack:
        pins = next(stack[-1], None)
        if pins is None:
            stack.pop()
            continue
        combination[len(stack) - 1] = pins
        if len(stack) < len(rows):
            stack.append(_count_choices(lex, *rows[len(stack)]))
            continue
        pinned = pin_readings(lex, (p for line in combination for p in line),
                              "catalog exact count")
        if pinned is not None and lh.accents_agree(
                (lex, r["word"], r["phones"]) for r in pinned.pronunciations if r["line"] in lines):
            yield pinned


class CatalogCountReadings(unittest.TestCase):
    def test_prefix_walk_preserves_order_in_drawn_catalog_drafts(self):
        from quality import catalog_draw
        from quality.catalog_order import forms

        seed = corpus.seed()
        frame = catalog_draw.draw(len(forms()), self.id(), seed_value=seed)
        self.assertEqual(len(frame), len(forms()))
        # Account for named-only and refused projections through the same
        # public selectors used by the planner, not by inventing contracts.
        root = Path(__file__).resolve().parents[2]
        raw = json.loads((root / "data/song-forms.json").read_text())
        auto = {f["id"] for f in frame}
        named_seed = self.rng.randrange(2 ** 31)
        named, refused = json.loads(subprocess.check_output([
            "node", "--input-type=module", "-e",
            """import {namedFormCandidates} from './mcp/lyric_form.js';
            import {readFileSync} from 'node:fs';
            const raw = JSON.parse(readFileSync('data/song-forms.json', 'utf8'));
            const auto = new Set(JSON.parse(process.argv[1]));
            const seed_from = Number(process.argv[2]);
            const named = [], refused = [];
            for (const {id} of raw) {
              if (auto.has(id)) continue;
              try {
                const choices = await namedFormCandidates({catalog_form:id, seed_from}, {});
                if (choices.length) named.push(choices[0]);
                else throw new Error('Named selection did not return a contract or refusal.');
              } catch (error) {
                if (!(error instanceof RangeError) || !error.message) throw error;
                refused.push([id, error.message]);
              }
            }
            console.log(JSON.stringify([named, refused]));""",
            json.dumps(sorted(auto)), str(named_seed),
        ], cwd=root, timeout=90))
        frame.extend(named)
        self.assertCountEqual([row["id"] for row in frame] + [name for name, _ in refused],
                              [row["id"] for row in raw])
        self.rng.shuffle(frame)
        attempts = max(r["syllables"] for c in self.settings for r in c["lineRequirements"]
                       if "syllables" in r)
        bases_to_cover = {"clean", "declared"}
        stable = sorted(w for w, rows in self.lex.entries.items()
                        if w.isascii() and w.isalpha() and len(rows) == 1
                        and _size(rows[0]) == 1)
        variable = sorted(self.variable)
        nonempty = set()
        for form in frame:
            rows = form.get("lineRequirements", ())
            total = max(sum(s.get("lines") or 0 for s in form["sections"]),
                        max((r["line"] for r in rows), default=1))
            lines = self.rng.sample(stable, total)
            # Make a seeded subset hit real alternative readings. Use native
            # row acceptance; a nonempty product is not assumed from a count.
            eligible_rows = [r for r in rows if "syllables" in r]
            chosen_rows = self.rng.sample(eligible_rows, min(len(eligible_rows), len(bases_to_cover)))
            usable = self.rng.sample(variable, min(len(variable), attempts))
            declarations = []
            for row in chosen_rows:
                n = row["syllables"]
                for word in usable:
                    lengths = sorted({_size(p) for p in self.variable[word] if _size(p) <= n})
                    if not lengths:
                        continue
                    size = self.rng.choice(lengths)
                    text = " ".join([*self.rng.sample(stable, n - size), word])
                    options = list(_count_choices(self.lex, text, row))
                    if options:
                        lines[row["line"] - 1] = text
                        declarations.append(self.rng.choice(options))
                        break
                if len(declarations) == len(bases_to_cover):
                    break
            # Draw the declaration basis and position, including a native
            # pinned occurrence on the searched line when one is available.
            marked = None
            self.rng.shuffle(declarations)
            for occurrence in declarations:
                marked = pin_readings(self.lex, occurrence, self.id())
                if marked is not None:
                    break
            if marked is None:
                for line in self.rng.sample(lines, len(lines)):
                    words = lh._meter_words(self.lex, line) or ()
                    for word in self.rng.sample(list(words), len(words)):
                        phones = self.lex.pronunciation_variants(word["word"])
                        if phones:
                            marked = pin_readings(self.lex, [(line, word["token"], word["word"],
                                                              self.rng.choice(phones))], self.id())
                        if marked is not None:
                            break
                    if marked is not None:
                        break
            self.assertIsNotNone(marked, (seed, form["id"]))
            bases = [("clean", self.lex), ("declared", marked)]
            self.rng.shuffle(bases)
            for basis, lex in bases:
                with self.subTest(seed=seed, form=form["id"], basis=basis):
                    blueprint = {"song_form": form}
                    expected = [r.pronunciations
                                for r in _reference_count_readers(lex, lines, blueprint)]
                    got = [r.pronunciations for r in _count_readers(lex, lines, blueprint)]
                    self.assertEqual(got, expected)
                    if got:
                        nonempty.add(basis)
        self.assertEqual(nonempty, bases_to_cover)

    def test_prefix_conflict_prunes_the_seeded_suffix_product(self):
        from math import prod
        from quality import pronunciation

        # A size out of every admitted bound is a deterministic negative; the
        # word, reading endpoints, and large suffix all come from the draw.
        eligible = sorted(w for w, phones in self.variable.items()
                          if len(phones) == 2 and len(set(map(_size, phones))) == 2
                          and not lh._rules_bearing(self.lex, w))
        width = max(r["syllables"] for c in self.settings for r in c["lineRequirements"]
                    if "syllables" in r)
        suffix_lines, suffix_rows = [], []
        for word in self.rng.sample(eligible, len(eligible)):
            readings = self.variable[word]
            line = " ".join([word] * len(readings))
            row = {"syllables": sum(map(_size, readings))}
            if len(list(_count_choices(self.lex, line, row))) > 1:
                suffix_lines.append(line)
                suffix_rows.append(row)
            if len(suffix_lines) == width:
                break
        self.assertEqual(len(suffix_lines), width)
        # A single valid-prefix occurrence past the admission cap must cut off
        # all subsequent choices. Observe the underlying pin validation calls.
        word = self.rng.choice(suffix_lines).split()[0]
        n = pronunciation.MAX_CHOICES + 1
        first = " ".join([word] * n)
        first_row = {"syllables": n * max(map(_size, self.variable[word]))}
        first_choice, = list(_count_choices(self.lex, first, first_row))
        self.assertGreater(len(first_choice), pronunciation.MAX_CHOICES)
        lines = [first, *suffix_lines]
        rows = [first_row, *suffix_rows]
        form = {"lineRequirements": [{**r, "line": i} for i, r in enumerate(rows, 1)]}
        counts = [sum(1 for _ in _count_choices(self.lex, line, r))
                  for line, r in zip(lines, rows)]
        self.assertGreater(prod(counts), len(lines) ** 2)
        with patch.object(pronunciation, "pin_readings", wraps=pin_readings) as native:
            self.assertEqual(list(_count_readers(self.lex, lines, {"song_form": form})), [])
            clean_prefix_prunes = native.call_count
            self.assertEqual(clean_prefix_prunes, counts[0])

        # Draw genuine declaration rows with incompatible accents without
        # assuming that the two accents differ in their syllable counts.
        records = sorted((w, phones) for w in self.lex.entries
                         if w.isascii() and w.isalpha() and lh._rules_bearing(self.lex, w)
                         for phones in self.lex.pronunciation_variants(w))
        self.rng.shuffle(records)
        conflict = None
        for (a, ap), (b, bp) in combinations(records, 2):
            if a != b and not lh.accents_agree(((self.lex, a, ap), (self.lex, b, bp))):
                marked = pin_readings(self.lex, [(a, 1, a, ap), (b, 1, b, bp)], self.id())
                if marked is not None:
                    conflict = (a, b, marked)
                    break
        self.assertIsNotNone(conflict, corpus.seed())
        a, b, marked = conflict
        suffix_form = {"lineRequirements": [{**r, "line": i + len((a, b))}
                                             for i, r in enumerate(suffix_rows, 1)]}
        with patch.object(pronunciation, "pin_readings", wraps=pin_readings) as native:
            self.assertEqual(list(_count_readers(marked, [a, b, *suffix_lines],
                                                 {"song_form": suffix_form})), [])
            declared_prefix_prunes = native.call_count
            self.assertEqual(declared_prefix_prunes,
                             sum(1 for _ in _count_choices(marked, suffix_lines[0], suffix_rows[0])))
        self.assertGreater(clean_prefix_prunes, 0)
        self.assertGreater(declared_prefix_prunes, 0)
        print(f"prefix pruning: clean={clean_prefix_prunes}, declared={declared_prefix_prunes}",
              flush=True)
        small = {"song_form": {"lineRequirements": [{**suffix_rows[0], "line": 2}]}}
        lines = [b, suffix_lines[0]]
        expected = list(_reference_count_readers(marked, lines, small))
        self.assertTrue(expected)
        self.assertEqual([r.pronunciations for r in _count_readers(marked, lines, small)],
                         [r.pronunciations for r in expected])

        # Inject only the option position to exercise native "already taken"
        # even if the normal reader would not propose it again. Pronunciations
        # and the conflicting decisions still come from the seeded native pool.
        same_word = {}
        skipped = None
        for word, phones in records:
            for prior in same_word.setdefault(word, []):
                if not lh.accents_agree(((self.lex, word, prior), (self.lex, word, phones))):
                    kept = pin_readings(self.lex, [(word, 1, word, prior)], self.id())
                    if kept is not None:
                        skipped = (word, phones, kept)
                        break
            if skipped is not None:
                break
            same_word[word].append(phones)
        self.assertIsNotNone(skipped, corpus.seed())
        word, other, kept = skipped
        from quality import catalog_grading
        row = {"song_form": {"lineRequirements": [{"line": 1, "syllables": _size(other)}]}}
        alternative = ((word, 1, word, other),)
        with patch.object(catalog_grading, "_count_choices", side_effect=lambda *_: iter([alternative])):
            got = list(_count_readers(kept, [word], row))
        self.assertEqual([r.pronunciations for r in got], [kept.pronunciations])

    @classmethod
    def setUpClass(cls):
        cls.lex = lh.Lexicon()
        cls.variable = {w: cls.lex.pronunciation_variants(w)
                        for w, rows in cls.lex.entries.items()
                        if w.isascii() and w.isalpha() and not lh.weak_token(cls.lex, w)
                        and all(map(_size, rows)) and len(set(map(_size, rows))) > 1}

        root = Path(__file__).resolve().parents[2]
        cls.settings = json.loads(subprocess.check_output([
            "node", "--input-type=module", "-e",
            """import {readFileSync} from 'node:fs';
            import {automaticFormCandidates} from './mcp/lyric_form.js';
            import {realizeForm} from './src/song-forms.mjs';
            const catalog = JSON.parse(readFileSync('./data/song-forms.json'));
            console.log(JSON.stringify((await automaticFormCandidates({})).filter(c => {
              if (!c.lineRequirements?.some(r => r.syllables)) return false;
              const plan = realizeForm(catalog, c.id, {variant:c.variant, counts:c.counts});
              return plan.coverage.sections !== 'complete' && plan.lines.some(r => r.positionKnown && r.syllables);
            })));"""], cwd=root))

    def setUp(self):
        self.rng = random.Random(f"{corpus.seed()}/{self.id()}")

    def readers(self, word, n, lex=None, **extra):
        lines = [word]
        form = {"lineRequirements": [{"line": len(lines), "syllables": n, **extra}]}
        return list(_count_readers(lex or self.lex, lines, {"song_form": form}))

    def test_edge_key_and_marked_letter_rule_are_distinct(self):
        edges = [w for w in self.lex.entries if w.startswith("'") and w[1:].isalpha()]
        self.assertTrue(edges)
        for word in edges:
            row, = lh._meter_words(self.lex, word)
            self.assertEqual(row["source"], "dictionary")
            self.assertEqual(row["detail"]["key"], word)
            self.assertEqual(_reading(self.lex, word)["syllables"],
                             _size(self.lex.transcribe_word(word)[0]))
        marked = {w for _, lines in corpus.collection() for line in lines if not line.isascii()
                  for w in corpus.words_of(line) if w.isalpha() and not w.isascii()}
        eligible = [w for w in sorted(marked) if w not in self.lex.entries and w.islower()
                    and len(self.lex.marked_letter_readings(w)) == 1
                    and lh._mark_split(w)[0] in self.lex.entries
                    and _size(self.lex.transcribe_word(w)[0])]
        self.assertTrue(eligible)
        for word in eligible:
            row, = lh._meter_words(self.lex, word)
            phones, _ = self.lex.transcribe_word(word)
            plain, marks = lh._mark_split(word)
            if plain.endswith("s") and any(i == len(plain) - 2 for i, _ in marks):
                plain = plain[:-1]
                self.assertIn(phones, [p + lh.plural_s_tail(p) for p in self.lex.entries[plain]])
            self.assertEqual(row["detail"], {"rule": lh.MARKED_LETTER_RULE, "from": plain})
            self.assertEqual(_reading(self.lex, word)["syllables"], _size(phones))
            self.assertEqual(lh._reading_provenance(self.lex, word, phones + phones, False),
                             ("unclassified", {}))

    def test_exact_count_selects_each_length_without_changing_default(self):
        for word in self.rng.sample(sorted(self.variable), len(self.settings)):
            lengths = set(map(_size, self.variable[word]))
            for n in lengths:
                readers = self.readers(word, n)
                self.assertTrue(readers)
                for reader in readers:
                    self.assertEqual(_reading(reader, word)["syllables"], n)
                    self.assertEqual(_size(reader.transcribe(word)[0]), n)
            self.assertNotIn("syllables", _reading(self.lex, word))
            self.assertFalse(self.readers(word, sum(lengths)))

    def test_count_cannot_borrow_another_readings_rhyme_or_stress(self):
        # Different lengths with the same anchor position have different
        # rhyme tails. Require different stress endings as a separate control.
        eligible = [w for w, rows in self.variable.items()
                    if all(len(lh.anchor(lh.syllabify(p))) == _size(p) for p in rows)
                    and len({mask(digits(p))[-1] for p in rows}) > 1]
        self.assertTrue(eligible)
        for word in eligible:
            rows = self.variable[word]
            endings = {mask(digits(p))[-1] for p in rows}
            seen = set()
            for n in set(map(_size, rows)):
                keys = {key for reader in self.readers(word, n)
                        for key in _reading(reader, word)["rhymeOptions"]}
                self.assertTrue(keys)
                self.assertFalse(keys & seen)
                seen.update(keys)
                for ending in endings:
                    self.assertEqual(bool(self.readers(word, n, stressEnding=ending)),
                                     any(_size(p) == n and mask(digits(p)).endswith(ending) for p in rows))

    def test_count_choices_cannot_combine_incompatible_accents(self):
        words = [w for w in self.variable if lh._rules_bearing(self.lex, w)]
        self.assertTrue(self.settings)
        for _ in self.settings:
            self.rng.shuffle(words)
            for pair in combinations(words, 2):
                cases = {}
                for readings in product(*(self.variable[w] for w in pair)):
                    agree = lh.accents_agree((self.lex, w, p) for w, p in zip(pair, readings))
                    cases.setdefault(tuple(map(_size, readings)), set()).add(agree)
                mixed = [sizes for sizes, outcomes in cases.items() if outcomes == {True, False}]
                if mixed:
                    break
            self.assertTrue(mixed)
            form = {"lineRequirements": [{"line": i, "syllables": n}
                                         for i, n in enumerate(self.rng.choice(mixed), 1)]}
            readers = list(_count_readers(self.lex, pair, {"song_form": form}))
            self.assertTrue(readers)
            for reader in readers:
                self.assertTrue(lh.accents_agree((reader, r["word"], r["phones"])
                                                for r in reader.pronunciations))

    def test_pasted_positioned_counts_without_section_placement(self):
        unit = min(_size(p) for rows in self.variable.values() for p in rows)
        fillers = [w for w, rows in self.lex.entries.items() if w.isascii() and w.isalpha()
                   and len(rows) == 1 and all(_size(p) == unit for p in rows)
                   and len(self.lex.pronunciation_variants(w)) == 1]
        for form in self.rng.sample(self.settings, len(self.settings)):
            lex = copy.copy(self.lex)
            lh._catalog_creation(["brief", "--catalog-selection=" + json.dumps(lh._contract_selector(form))], lex)
            requirements = lex.catalog_line_requirements
            self.assertTrue(requirements)
            row = self.rng.choice(requirements)
            n = row["syllables"]
            sizes = {s for rows in self.variable.values() for s in map(_size, rows) if s <= n}
            size = self.rng.choice(sorted(sizes))
            word = self.rng.choice([w for w, rows in self.variable.items() if size in map(_size, rows)])
            lines = self.rng.sample(fillers, max(r["line"] for r in requirements))
            for requirement in requirements:
                lines[requirement["line"] - 1] = " ".join(self.rng.sample(fillers, requirement["syllables"]))
            text = " ".join([*self.rng.sample(fillers, n - size), word])
            lines[row["line"] - 1] = text
            # Enumerate the final word independently of the search. Every
            # filler has a unique reading, so these exhaust the whole line.
            fits = set()
            for phones in self.variable[word]:
                pinned = pin_readings(lex, [(text, len(text.split()), word, phones)], self.id())
                self.assertIsNotNone(pinned)
                stream = _reading(pinned, text)["stress"]
                if (len(stream) == n and stream == row.get("stress", stream)
                        and stream.count("/") == row.get("stresses", stream.count("/"))
                        and stream.endswith(row.get("stressEnding", ""))):
                    fits.add(stream)
            with self.subTest(seed=corpus.seed(), selection=lh._contract_selector(form), line=row["line"]):
                self.assertTrue(self.readers(text, n, lex))
                readers = list(_count_readers(lex, lines, None))
                self.assertEqual({_reading(reader, text)["stress"] for reader in readers}, fits)

    def test_count_search_exhausts_occurrences_and_draft_combinations(self):
        # Each word has a short and a long reading. Repeating it allows
        # either order at their combined length, with no cross-word accent rule.
        pairs = [w for w, rows in self.variable.items()
                 if len(rows) == len({min(map(_size, rows)), max(map(_size, rows))})
                 and not lh._rules_bearing(self.lex, w)]
        sizes = {min(map(_size, self.variable[w])) for w in pairs}
        width = max(r["syllables"] for c in self.settings for r in c["lineRequirements"]
                    if "syllables" in r)
        words = self.rng.sample(sorted(pairs), len(sizes))
        lines, requirements, expected = [], [], []
        for word in words:
            lengths = sorted(map(_size, self.variable[word]))
            text = " ".join([word] * width)
            reader, = self.readers(text, width * max(lengths))
            self.assertEqual([_size(r["phones"]) for r in reader.pronunciations],
                             [max(lengths)] * width)
            lines.append(" ".join([word] * len(lengths)))
            requirements.append({"line": len(lines), "syllables": sum(lengths)})
            expected.append((tuple(lengths), tuple(reversed(lengths))))
        form = {"lineRequirements": requirements}
        readers = _count_readers(self.lex, lines, {"song_form": form})
        actual = {tuple(tuple(_size(r["phones"]) for r in reader.pronunciations
                              if r["line"] == line) for line in lines) for reader in readers}
        self.assertEqual(actual, set(product(*expected)))

    def test_inspection_work_is_local_and_verdict_neutral(self):
        from quality.revise import Reviser
        from quality.schemes import Mandate

        # Reversing the readings of a repeated word preserves the count.
        pairs = {w: sum(map(_size, rows)) for w, rows in self.variable.items()
                 if len(rows) == len({min(map(_size, rows)), max(map(_size, rows))})
                 and not lh._rules_bearing(self.lex, w)}
        # A partial draft leaves unfilled positions standing. Include fixed
        # lines so both changed and unchanged pairs are measured.
        sizes = {_size(p) for rows in self.variable.values() for p in rows}
        choices = [(form, r) for form in self.settings for r in form["lineRequirements"]
                   if r["line"] <= len(sizes) and r.get("syllables") in pairs.values()
                   and any(other["line"] != r["line"] and other["line"] <= len(sizes)
                           and other["syllables"] != min(sizes) for other in form["lineRequirements"])
                   and not {"stress", "stresses", "stressEnding"}.intersection(r)]
        form, row = self.rng.choice(choices)
        requirements = form["lineRequirements"]
        word = self.rng.choice([w for w, n in pairs.items() if n == row["syllables"]])
        fixed = [w for w, rows in self.lex.entries.items() if w.isascii() and w.isalpha()
                 and len(rows) == 1 and _size(rows[0]) == min(sizes)
                 and len(self.lex.pronunciation_variants(w)) == 1]
        lines = self.rng.sample(fixed, len(sizes))
        lines[row["line"] - 1] = " ".join([word] * len(self.variable[word]))
        lex = copy.copy(self.lex)
        lex.catalog_selection = lh._contract_selector(form)
        lex.catalog_line_requirements = requirements
        rv = Reviser(lex=lex, writing=True)
        mandate = Mandate(n_lines=len(lines))
        original = Reviser.inspect

        def run(enabled):
            stores, trials = [], []

            def inspect(reader, *args, **kwargs):
                if reader is rv:
                    self.assertIsNone(reader._count_work)
                    return original(reader, *args, **kwargs)
                stores.append(reader._count_work)
                if not enabled:
                    reader._count_work = None
                result = original(reader, *args, **kwargs)
                trials.append((reader.lex.pronunciations, result))
                return result

            with patch.object(Reviser, "inspect", inspect):
                result = rv.inspect(lines, mandate)
            self.assertGreater(len(trials), 1)
            self.assertTrue(all(store is stores[0] for store in stores))
            self.assertIsNone(rv._count_work)
            return stores[0], (trials, result)

        first, expected = run(True)
        second, actual = run(True)
        self.assertTrue(first and second)
        self.assertIsNot(first, second)
        self.assertEqual(expected, actual)
        self.assertEqual(expected, run(False)[1])

    def test_report_handoff_is_single_use_and_checks_every_input(self):
        from quality.revise import Reviser
        from quality.schemes import Mandate

        word = self.rng.choice(sorted(self.variable))
        lines = self.rng.sample(sorted(self.variable), len(self.variable[word]))
        rv = Reviser(lex=copy.copy(self.lex))
        mandate = Mandate(n_lines=len(lines))
        args = dict(draft=lines, mandate=mandate, profile=None, blueprint=None,
                    subdivision=None, assume=None)
        handoff = lh._report_inspector(rv)
        with patch.object(rv, "inspect", wraps=rv.inspect) as inspect:
            first = handoff(**args)
            self.assertIs(first, handoff(**args))
            inspect.assert_called_once()
            fresh = handoff(**args)
            self.assertIsNot(first, fresh)
            self.assertEqual(first, fresh)
            self.assertEqual(inspect.call_count, 2)

        # Probe the comparison independently of validation of the changed input.
        def check(change, **options):
            inputs = {**args, **options}
            handoff = lh._report_inspector(rv)
            with patch.object(rv, "inspect", side_effect=[first, fresh]) as inspect:
                self.assertIs(first, handoff(**inputs))
                change(inputs)
                self.assertIs(fresh, handoff(**inputs))
                self.assertEqual(inspect.call_count, 2)
                inspect.assert_called_with(inputs["draft"], inputs["mandate"], inputs["profile"],
                                           inputs["blueprint"], inputs["subdivision"], inputs["assume"])

        for key in args:
            with self.subTest(argument=key):
                check(lambda inputs: inputs.update({key: object()}))
        for owner, fields in ((rv, ("decl", "rdecl", "writing", "_pronunciation_origin")),
                              (rv.lex, ("pronunciations", "strip_parens"))):
            for key in fields:
                with self.subTest(attribute=key), patch.object(owner, key, getattr(owner, key)):
                    check(lambda _: setattr(owner, key, object()))
        check(lambda inputs: inputs["draft"].append(word), draft=lines.copy())
        with TemporaryDirectory() as directory:
            path = Path(directory) / "blueprint"
            path.write_text(json.dumps(self.rng.choice(self.settings)))
            check(lambda _: path.write_text(path.read_text() + " "), blueprint=path)
            check(lambda _: path.unlink(), blueprint=path)

    def test_no_guesses_or_override_of_the_writers_reading(self):
        for word in self.rng.sample(sorted(self.variable), len(self.settings)):
            phones = self.rng.choice(self.variable[word])
            tokens = lh._form_word_tokens(self.lex, word)
            fixed = pin_readings(self.lex, [(word, len(tokens), word, phones)], self.id())
            self.assertIsNotNone(fixed)
            for other in set(map(_size, self.variable[word])) - {_size(phones)}:
                self.assertFalse(self.readers(word, other, fixed))
            guessing = copy.copy(self.lex)
            guessing.g2p_fallback = g2p.Fallback(self.lex, min_confidence="low")
            guess = next(w for i in count() if (w := corpus.nonword(f"{self.id()}/{word}/{i}"))
                         and (r := guessing.g2p_fallback.read(w)) and not r.dictionary_derived and _size(r.phones))
            text = " ".join((guess, word))
            row, _ = lh._meter_words(guessing, text)
            self.assertEqual(row["source"], "guessed")
            self.assertFalse(self.readers(text, row["syllables"] + _size(phones), guessing))
