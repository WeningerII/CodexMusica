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
from quality.catalog_grading import _count_readers, _reading
from quality.pronunciation import pin_readings
from quality.test_meter_rules import digits, mask


def _size(phones):
    return len(digits(phones))


class CatalogCountReadings(unittest.TestCase):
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
