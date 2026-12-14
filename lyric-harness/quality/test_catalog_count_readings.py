"""Exercise count witnesses from the dictionary, song collection and catalog."""
import copy
from itertools import combinations, count, product
import json
from pathlib import Path
import random
import subprocess
import unittest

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

    def setUp(self):
        self.rng = random.Random(f"{corpus.seed()}/{self.id()}")

    def readers(self, word, n, lex=None, **extra):
        form = {"lineRequirements": [{"line": 1, "syllables": n, **extra}]}
        return list(_count_readers(lex or self.lex, [word], {"song_form": form}))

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
        word = self.rng.choice([w for w in sorted(marked) if w not in self.lex.entries and w.islower()
                                and len(self.lex.marked_letter_readings(w)) == 1
                                and lh._mark_split(w)[0] in self.lex.entries
                                and _size(self.lex.transcribe_word(w)[0])])
        row, = lh._meter_words(self.lex, word)
        self.assertEqual(row["detail"], {"rule": lh.MARKED_LETTER_RULE, "from": lh._mark_split(word)[0]})
        phones, _ = self.lex.transcribe_word(word)
        self.assertEqual(_reading(self.lex, word)["syllables"], _size(phones))
        self.assertEqual(lh._reading_provenance(self.lex, word, phones + phones, False),
                         ("unclassified", {}))

    def test_exact_count_selects_each_length_without_changing_default(self):
        word = self.rng.choice(sorted(self.variable))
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
        word = self.rng.choice([w for w, rows in self.variable.items()
                               if all(len(lh.anchor(lh.syllabify(p))) == _size(p) for p in rows)
                               and len({mask(digits(p))[-1] for p in rows}) > 1])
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
        root = Path(__file__).resolve().parents[2]
        settings = json.loads(subprocess.check_output([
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
        form = self.rng.choice(settings)
        lex = copy.copy(self.lex)
        lh._catalog_creation(["brief", "--catalog-selection=" + json.dumps(lh._contract_selector(form))], lex)
        requirements = lex.catalog_line_requirements
        self.assertTrue(requirements)
        row = self.rng.choice(requirements)
        n = row["syllables"]
        sizes = {s for rows in self.variable.values() for s in map(_size, rows) if s <= n}
        size = self.rng.choice(sorted(sizes))
        word = self.rng.choice([w for w, rows in self.variable.items() if size in map(_size, rows)])
        unit = min(_size(p) for rows in self.variable.values() for p in rows)
        fillers = [w for w, rows in self.lex.entries.items() if w.isascii() and w.isalpha()
                   and len(rows) == 1 and all(_size(p) == unit for p in rows)
                   and len(self.lex.pronunciation_variants(w)) == 1]
        lines = self.rng.sample(fillers, max(r["line"] for r in requirements))
        for requirement in requirements:
            lines[requirement["line"] - 1] = " ".join(self.rng.sample(fillers, requirement["syllables"]))
        text = " ".join([*self.rng.sample(fillers, n - size), word])
        lines[row["line"] - 1] = text
        readers = list(_count_readers(lex, lines, None))
        self.assertTrue(readers)
        for reader in readers:
            self.assertEqual(_reading(reader, text)["syllables"], n)

    def test_no_guesses_or_override_of_the_writers_reading(self):
        word = self.rng.choice(sorted(self.variable))
        phones = self.rng.choice(self.variable[word])
        fixed = pin_readings(self.lex, [(word, 1, word, phones)], self.id())
        self.assertIsNotNone(fixed)
        for other in set(map(_size, self.variable[word])) - {_size(phones)}:
            self.assertFalse(self.readers(word, other, fixed))
        guessing = copy.copy(self.lex)
        guessing.g2p_fallback = g2p.Fallback(self.lex, min_confidence="low")
        guess = next(w for i in count() if (w := corpus.nonword(f"{self.id()}/{i}"))
                     and (r := guessing.g2p_fallback.read(w)) and not r.dictionary_derived and _size(r.phones))
        text = " ".join((guess, word))
        row, _ = lh._meter_words(guessing, text)
        self.assertEqual(row["source"], "guessed")
        self.assertFalse(self.readers(text, row["syllables"] + _size(phones), guessing))
