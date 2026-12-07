"""Exercise the catalog grade with isolated lexical and numerical fixtures."""
import functools
import unittest
from unittest.mock import Mock, patch

import lyric_harness as lh
from quality import corpus_lines as CL
from quality.catalog_grading import inspect_catalog
from quality.catalog_word_roles import (
    measure_word_roles, _compact_phrase, _noun_pivot, _noun_relation, _pos_reading,
    _tagger, _wordnet)
from quality.schemes import Mandate

# WHAT IS SONG TEXT HERE. The words these catalog settings ask for (nouns,
# adjectives, -ing verbs, a determiner-adjective-noun phrase, a synonym or
# antonym pair) are song text, so every one is DRAWN from the song collection
# by seed (quality/corpus_lines.py) and none is typed. Where the test needs the
# reader's own dictionary to say a drawn word has the role the setting asks
# for, it draws many candidates and takes the first the reader accepts (that
# is the engine's judgement, not the corpus's); the defects are built from the
# drawn words by the structure they break, or are drawn non-words. Only the
# grammar categories below (determiners) and placeholder letters are typed.


def _plain_word(word):
    return word.isalpha() and word.islower() and len(word) >= 3


@functools.lru_cache(maxsize=None)
def _is_determiner(word):
    return _tagger()([word])[0][1] == "DT"


def _phrases(tag, count, size):
    """-> `count` different lines of `size` words from the song collection
    (trailing . , ? ! dropped), each one the reader accepts as one
    determiner-adjective-noun phrase: the first accepted among many drawn
    candidates that open on a determiner."""
    def words_of(line):
        return line.rstrip(".?!,").split()

    def where(line):
        words = words_of(line)
        return len(words) == size and all(w.isalpha() for w in words) and _is_determiner(words[0])

    found = []
    for line in CL.lines(3000, tag, where=where):
        words = words_of(line)
        if (words not in found
                and _compact_phrase({"sungWords": words, "text": line})["outcome"] == "pass"):
            found.append(words)
        if len(found) == count:
            return found
    raise AssertionError(f"only {len(found)} accepted phrases among the drawn lines; seed {CL.seed()}")


def _first_group(words, role, size):
    """-> the first `size` consecutive words of `words` that the reader reads
    as one line of `role` (words each accepted alone, then as a line)."""
    each = [w for w in words if _pos_reading([w], role)["outcome"] == "pass"]
    for i in range(len(each) - size + 1):
        group = each[i:i + size]
        if len(set(group)) == size and _pos_reading(group, role)["outcome"] == "pass":
            return group
    raise AssertionError(f"no {size} {role} among {len(words)} drawn words; seed {CL.seed()}")


class WordRoles(unittest.TestCase):
    def test_missing_reader_resources_and_tokens_stay_unknown(self):
        result = {"id": "diamante", "checks": [
            {"kind": "role", "expected": "noun", "lines": [1], "outcome": "unknown"},
            {"kind": "role", "expected": "ing-verbs", "lines": [2], "outcome": "unknown"},
            {"kind": "role", "expected": "synonym", "lines": [3], "outcome": "unknown"},
        ]}
        for row in list(result["checks"]):
            row["address"] = str(row["lines"][0])
            result["checks"].append({"kind": "word-count", "outcome": "pass", "address": row["address"]})
        with patch("quality.catalog_word_roles._tagger", side_effect=LookupError), \
             patch("quality.catalog_word_roles._wordnet", return_value=None):
            measure_word_roles(result, [{"sungWords": ["x"]}, {"sungWords": None}, {"sungWords": ["y"]}])
        self.assertEqual([r["outcome"] for r in result["checks"] if r["kind"] == "role"], ["unknown"] * 3)
        self.assertEqual(result["verdict"], "unknown")

    def test_phrase_needs_one_unbroken_grammatical_unit(self):
        tag = "test_catalog_word_roles/phrase_unit"
        lex = lh.Lexicon()
        lex.catalog_selection = {"id": "gogyohka", "variant": 0, "counts": {}}
        phrases = _phrases(tag, 5, 4)
        at = f"seed {CL.seed()}"
        lines = [" ".join(p) for p in phrases]

        def read():
            return inspect_catalog(lex, lines, None, Mandate(n_lines=5), {})

        self.assertEqual(read()["verdict"], "pass", at)
        words = phrases[2]
        # Each defect is built from the good phrase by the structure it breaks.
        defects = {
            "inner_stop": f"{words[0]} {words[1]}. {' '.join(words[2:])}",
            "unordered": " ".join(reversed(words)),
            "inner_slash": f"{words[0]} / {' '.join(words[1:])}",
        }
        for name, wrong in defects.items():
            with self.subTest(defect=name):
                lines[2] = wrong
                checked = read()
                self.assertEqual(checked["verdict"], "unknown", at)
                self.assertTrue(any(c.get("lines") == [3] and c["outcome"] == "unknown"
                                    and c["kind"] == "unit" for c in checked["checks"]), at)

    def test_alternative_tag_in_a_fragment_keeps_the_reading_open(self):
        with patch("quality.catalog_word_roles._tagger", return_value=lambda words: [(word, "NN") for word in words]):
            observed = _pos_reading(["x"], "adjectives")
        self.assertEqual(observed["outcome"], "unknown")
        self.assertEqual(observed["tags"], ["NN"])

    def test_tagger_guesses_require_a_lexical_witness_and_inflections_stay_eligible(self):
        tag = "test_catalog_word_roles/tagger_guess_and_inflections"
        at = f"seed {CL.seed()}"
        tagger = _tagger()
        # Drawn non-words: the tagger guesses a tag for them, the lexicon has
        # no reading (a non-word it tags otherwise is passed over).
        for role, suffix, wanted in (("noun", "", "NN"), ("ing-verbs", "ing", "VBG")):
            with self.subTest(role=role):
                token = next(w for w in (CL.nonword(tag, seed_value=CL.seed() + n) + suffix
                                         for n in range(300))
                             if tagger([w])[0][1] == wanted)
                reading = _pos_reading([token], role)
                self.assertEqual(reading["tags"], [wanted], at)
                self.assertEqual(reading["outcome"], "unknown", at)
        wn = _wordnet()
        # Inflected drawn words: the lexicon reaches them only through a base
        # form, so the words are those whose base differs from their spelling.
        for role, pos, wanted in (("noun", "n", "NNS"), ("adjectives", "a", "JJ"),
                                  ("ing-verbs", "v", "VBG")):
            def inflected(word, pos=pos, wanted=wanted):
                return (_plain_word(word)
                        and wn.morphy(word, pos) not in (None, word)
                        and tagger([word])[0][1].startswith(wanted))
            for drawn in CL.draw_words(5, tag, where=inflected):
                with self.subTest(role=role, file=drawn["file"]):
                    self.assertEqual(_pos_reading([drawn["word"]], role)["outcome"], "pass",
                                     f"{at}, role {role}, word {drawn['word']}")

    def test_homographs_keep_each_synset_and_antonym_sense_key(self):
        class Lemma(str):
            # The reader's lemma objects compare equal by spelling.
            def __new__(cls, spelling, synset_id, sense_key):
                item = super().__new__(cls, spelling)
                item.synset = lambda: synset_id
                item.key = lambda: sense_key
                item.antonyms = lambda: []
                return item

        first = Lemma("x", 1, "x1")
        unrelated = Lemma("y", 2, "y2")
        related = Lemma("y", 1, "y1")
        wn = Mock(NOUN="n")
        wn.lemmas.side_effect = lambda word, pos: {"x": [first], "y": [unrelated, related]}[word]
        with patch("quality.catalog_word_roles._wordnet", return_value=wn):
            self.assertEqual(_noun_relation("x", "y", "synonym")["outcome"], "pass")
            first.antonyms = lambda: [Lemma("y", 3, "y3")]
            self.assertEqual(_noun_relation("x", "y", "antonym")["outcome"], "unknown")
            first.antonyms = lambda: [Lemma("y", 1, "y1")]
            self.assertEqual(_noun_relation("x", "y", "antonym")["outcome"], "pass")

    def test_pos_and_lexical_observations_are_measured_for_each_selection(self):
        tag = "test_catalog_word_roles/pos_and_lexical"
        at = f"seed {CL.seed()}"
        wn = _wordnet()
        broad = [d["word"] for d in CL.draw_words(1500, tag, where=_plain_word)]
        adjectives = _first_group(broad, "adjectives", 2)
        verbs = _first_group([w for w in broad if w.endswith("ing")], "ing-verbs", 3)
        # Drawn non-words stand for a middle line that links to nothing.
        unlinked = [CL.nonword(tag, length=4 + i) for i in range(4)]
        not_ing = [w for w in broad if not w.endswith("ing")][:3]
        phrase = _phrases(tag, 1, 4)[0]
        nouns = [w for w in broad if _pos_reading([w], "noun")["outcome"] == "pass"]
        by_synset = {}
        for w in nouns:
            for lemma in wn.lemmas(w.casefold(), pos=wn.NOUN):
                by_synset.setdefault(lemma.synset().name(), []).append(w)

        def synonyms():
            # Two different drawn nouns that share a WordNet noun sense.
            for name in sorted(by_synset):
                group = sorted(set(by_synset[name]))
                for i, first in enumerate(group):
                    for last in group[i + 1:]:
                        if (_noun_relation(first, last, "synonym")["outcome"] == "pass"
                                and _noun_pivot([first, last, first, last], [first, last],
                                                "synonym")["outcome"] == "pass"):
                            return first, last, [first, last, first, last]
            raise AssertionError(f"no synonym pair among {len(nouns)} drawn nouns; {at}")

        def antonyms():
            # Drawn nouns that have a noun antonym, from which two are paired.
            with_antonym = [d["word"] for d in CL.draw_words(
                150, tag, where=lambda w: _plain_word(w) and _pos_reading([w], "noun")["outcome"] == "pass"
                and any(l.antonyms() for l in wn.lemmas(w.casefold(), pos=wn.NOUN)))]
            for first in with_antonym:
                for last in with_antonym:
                    if (first != last
                            and _noun_relation(first, last, "antonym")["outcome"] == "pass"
                            and _noun_pivot([first, first, last, last], [first, last],
                                            "antonym")["outcome"] == "pass"):
                        return first, last, [first, first, last, last]
            raise AssertionError(f"no antonym pair among {len(with_antonym)} drawn nouns; {at}")

        pairs = {"synonym": synonyms(), "antonym": antonyms()}
        cases = [
            ("didactic-cinquain", 0, "synonym"),
            ("diamante", 0, "synonym"),
            ("diamante", 1, "antonym"),
        ]
        lex = lh.Lexicon()
        for source, variant, relation in cases:
            first, last, pivot = pairs[relation]
            with self.subTest(source=source, variant=variant):
                lex.catalog_selection = {"id": source, "variant": variant, "counts": {}}
                units = [[first], adjectives, verbs, unlinked]
                if source == "diamante":
                    units.extend([verbs, adjectives])
                units.append([last])
                lines = [" ".join(unit) for unit in units]

                def read():
                    return inspect_catalog(lex, lines, None, Mandate(n_lines=len(lines)), {})

                checked = read()
                roles = [r for r in checked["checks"] if r["kind"] == "role"]
                for r in roles:
                    self.assertEqual(r["outcome"], "unknown" if "phrase" in r["expected"] else "pass", (r, at))
                selected = next(r for r in roles if r["expected"] == relation)
                self.assertEqual(selected["comparedLines"], [1, len(lines)], at)
                self.assertEqual(checked["verdict"], "unknown", at)
                if source == "didactic-cinquain":
                    lines[3] = " ".join(phrase)
                    verified = read()
                    self.assertEqual(verified["verdict"], "pass", (verified["checks"], at))
                    lines[3] = " ".join(unlinked)
                    self.assertEqual(read()["verdict"], "unknown", at)
                if source == "diamante":
                    lines[3] = " ".join(pivot)
                    verified = read()
                    self.assertEqual(verified["verdict"], "pass", (verified["checks"], at))
                    lines[3] = " ".join(unlinked)
                    self.assertEqual(read()["verdict"], "unknown", at)
                    if relation == "antonym":
                        # The two sides of the pivot swapped no longer link.
                        lines[3] = " ".join(reversed(pivot))
                        self.assertEqual(read()["verdict"], "unknown", at)
                lines[2] = " ".join(not_ing)
                lines[-1] = first
                broken = read()
                self.assertEqual(broken["verdict"], "fail", at)
                fails = {r.get("expected") for r in broken["checks"] if r["kind"] == "role" and r["outcome"] == "fail"}
                self.assertEqual(fails, {"ing-verbs", "synonym"} if relation == "synonym" else {"ing-verbs"}, at)
                if relation == "antonym":
                    endpoint = next(r for r in broken["checks"] if r.get("expected") == relation)
                    self.assertEqual(endpoint["outcome"], "unknown", at)
