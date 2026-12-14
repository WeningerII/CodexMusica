"""Exact-count controls use isolated dictionary words and generated positions."""
import copy
import unittest

import lyric_harness as lh
from quality.catalog_grading import _count_readers, _reading
from quality.pronunciation import pin_readings


class CatalogCountReadings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lex = lh.Lexicon(reader_scheme="v2")

    def readers(self, text, n, lex=None, **extra):
        form = {"lineRequirements": [{"line": 1, "syllables": n, **extra}]}
        return list(_count_readers(lex or self.lex, [text], {"song_form": form}))

    def test_edge_key_and_marked_letter_rule_are_distinct(self):
        for word in ("’cause", "'em"):
            row, = lh._meter_words(self.lex, word)
            self.assertEqual(row["source"], "dictionary")
            self.assertEqual(row["detail"]["key"], lh.fold_apostrophes(word))
            self.assertEqual(_reading(self.lex, word)["syllables"], 1)
        for word, base in (("cafe\u0301", "cafe"), ("blessèd", "blessed")):
            row, = lh._meter_words(self.lex, word)
            self.assertEqual(row["detail"], {"rule": lh.MARKED_LETTER_RULE, "from": base})
            self.assertEqual(_reading(self.lex, word)["syllables"], 2)
            self.assertEqual(lh._reading_provenance(self.lex, word, ["AA1"], False),
                             ("unclassified", {}))

    def test_exact_count_can_select_either_length_without_changing_default(self):
        for n in (1, 2):
            readers = self.readers("fire", n)
            self.assertTrue(readers)
            for reader in readers:
                self.assertEqual(_reading(reader, "fire")["syllables"], n)
                self.assertEqual(len(lh._stress_digits(reader.transcribe("fire")[0])), n)
        self.assertNotIn("syllables", _reading(self.lex, "fire"))
        self.assertFalse(self.readers("fire", 3))

    def test_count_cannot_borrow_another_readings_rhyme_or_stress(self):
        short = self.readers("fire", 1)
        long = self.readers("fire", 2)
        def endings(readers):
            return {k for reader in readers for k in _reading(reader, "fire")["rhymeOptions"]}
        self.assertTrue(endings(short) and endings(long))
        self.assertFalse(endings(short) & endings(long))
        self.assertFalse(self.readers("fire", 2, stressEnding="/"))
        self.assertTrue(self.readers("fire", 2, stressEnding="."))

    def test_count_choices_cannot_combine_incompatible_accents(self):
        form = {"lineRequirements": [{"line": 1, "syllables": 2},
                                     {"line": 2, "syllables": 1}]}
        readers = list(_count_readers(self.lex, ["higher", "fire"], {"song_form": form}))
        self.assertTrue(readers)
        for reader in readers:
            self.assertTrue(lh.accents_agree((reader, r["word"], r["phones"])
                                            for r in reader.pronunciations))

    def test_pasted_nonet_has_positioned_lines_without_sections(self):
        lex = copy.copy(self.lex)
        lh._catalog_creation(["brief", "--catalog-form=nonet"], lex)
        lines = ["cat"] * 8 + ["fire"]
        readers = list(_count_readers(lex, lines, None))
        self.assertTrue(readers)
        for reader in readers:
            self.assertEqual(_reading(reader, lines[-1])["syllables"], 1)

    def test_no_guesses_or_override_of_the_writers_reading(self):
        word = "fire"
        phones = self.lex.pronunciation_variants(word)[0]
        fixed = pin_readings(self.lex, [(word, 1, word, phones)], "writer")
        self.assertFalse(self.readers(word, 1, fixed))
        guessing = copy.copy(self.lex)
        from quality.g2p import Fallback
        guessing.g2p_fallback = Fallback(self.lex, min_confidence="low")
        text = "qzaxor fire"
        self.assertEqual(lh._meter_words(guessing, text)[0]["source"], "guessed")
        self.assertFalse(self.readers(text, 1 + lh._meter_words(guessing, text)[0]["syllables"], guessing))
