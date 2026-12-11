#!/usr/bin/env python3
"""Regressions for the catalog grader's honest reading (#677 b1), and the
`check_meter` contract pin.

The rules the `meter` verb's output keeps are checked over every case,
with nothing drawn or typed: every dictionary word in
`quality/test_meter_rules.py`, every collection line in
`quality/test_meter_lines.py`. What stays here grades a catalog form, so
each case launches node and cannot be run over every word. Where the lyric
text cannot change the rule a check reads, the check sends the least text
the grader takes; where it can, the words are chosen by a rule stated with
them.

Run: python3 -m unittest quality.test_meter_honesty
"""

import copy
import inspect
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lyric_harness as lh                                # noqa: E402
from quality import corpus_lines as CL                    # noqa: E402


def rime(phones):
    """The rime of a one-syllable reading: its vowel without the stress
    digit, and every sound after it."""
    k = next(i for i, p in enumerate(phones) if p[-1] in "012")
    return " ".join([phones[k][:-1], *phones[k + 1:]])


def syllable_words(lex, n):
    """The first `n` dictionary words, in the file's order, spelled in plain
    lower-case letters, of one syllable and one listed reading, whose rimes
    all differ."""
    out, rimes = [], set()
    for w, phones in CL.cmudict().items():
        listed = lex.entries.get(w, ())
        if (re.fullmatch(r"[a-z]+", w) and len(listed) == 1
                and sum(p[-1] in "012" for p in phones) == 1
                and rime(phones) not in rimes):
            out.append(w)
            rimes.add(rime(phones))
            if len(out) == n:
                return out
    raise AssertionError(f"PREMISE: fewer than {n} such words")


def first_unread_word(lex):
    """The first word of the collection, in file and line order, spelled in
    plain lower-case letters, that the reader cannot read. A word is a run
    of letters, joined by apostrophes, with no letter on either side."""
    for _, lines in CL.collection():
        for line in lines:
            for w in re.findall(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)*", line):
                if re.fullmatch(r"[a-z]+", w) and lex.transcribe_word(w)[1]:
                    return w
    raise AssertionError("PREMISE: the collection holds no unread word")


class MeterHonesty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lex = lh.Lexicon()

    def test_catalog_reading_of_an_empty_line_counts_nothing(self):
        from quality.catalog_grading import _reading
        silent = lh.Lexicon(strip_parens=True, reader_scheme="v2")
        record = _reading(silent, "")
        self.assertEqual((record["text"], record["sungWords"], record["syllables"],
                          record["stresses"]), ("", [], 0, 0))

    def test_catalog_uses_native_section_instances_numeric_forms_and_implicit_owners(self):
        from quality.catalog_grading import _sections
        from quality.grid import song_from_blueprint
        parts = [{"name": name, "function": role, "bars": bars,
                  "meter": {"beats": "4", "unit": 4}}
                 for name, role, bars in (("A", "verse", 8), ("B", "chorus", "8"),
                                          ("A", "verse", 8.0), ("B", "chorus", 8))]
        slots = [{"bar": n, "duration": "8", **({"section": name} if name else {})}
                 for n, name in ((1, "A"), (5, None), (9, "B"), (13, None),
                                 (17, "A"), (21, None), (25, "B"), (29, None))]
        blueprint = {"sections": parts, "lines": slots}
        native, _ = song_from_blueprint(blueprint)
        self.assertEqual([len(native.lines_in(sec)) for sec in native.sections], [2] * 4)
        observed = [{} for _ in slots]
        spans = _sections(blueprint, observed)
        self.assertEqual([row["lineSpan"] for row in spans], [[0, 2], [2, 4], [4, 6], [6, 8]])
        self.assertEqual([row["bars"] for row in spans], [sec.bars for sec in native.sections])
        self.assertEqual([row["role"] for row in spans], ["verse", "chorus"] * 2)
        self.assertEqual(observed, [{"bars": 2}] * 8)
        # Overlapping repeated instances have no determinate owner. Neither
        # section spans nor derived line bars can enter the grader.
        ambiguous = copy.deepcopy(blueprint)
        ambiguous["sections"][2]["start_bar"] = 1
        untouched = [{} for _ in slots]
        self.assertIsNone(_sections(ambiguous, untouched))
        self.assertEqual(untouched, [{} for _ in slots])

    def test_catalog_grade_measures_bar_counts_on_submitted_blueprints(self):
        from types import SimpleNamespace
        from quality.catalog_grading import inspect_catalog
        data = {"song_form": {"id": "16-bar-blues", "variant": 1},
                "sections": [{"name": "A", "function": "verse",
                              "meter": {"beats": 4, "unit": 4}}],
                "lines": [{"bar": n, "duration": 4} for n in (1, 3, 5, 7)]}
        for bars, expected in ((16.0, "pass"), ("16", "pass"), ("8", "fail")):
            with self.subTest(bars=bars):
                data["sections"][0]["bars"] = bars
                # The bar count reads no lyric text. Each line is an empty
                # aside, the least the grader takes (it refuses an empty line).
                verdict = inspect_catalog(self.lex, ["()"] * 4, data,
                                          SimpleNamespace(default_relation="type:perfect"), {})
                check = next(c for c in verdict["checks"] if c["kind"] == "bars")
                self.assertEqual((check["expected"], check["outcome"], verdict["verdict"]),
                                 (16, expected, expected))

    def test_catalog_grades_syllable_rimes_without_terminal_pair_evidence(self):
        from types import SimpleNamespace
        from quality.catalog_grading import inspect_catalog, _reading
        # Each shape letter stands for one word of one syllable; the words
        # are chosen by `syllable_words`' rule, so their rimes all differ.
        x, y, z = syllable_words(self.lex, 3)
        unread = first_unread_word(self.lex)
        words = {"x": x, "y": y, "z": z}
        cases = (
            ("than-bauk", ["xxxx", "xxxy", "yxzz"], (1, 2)),
            ("luc-bat", ["xxxxxx", "xxxxxxxy", "xxxxxy", "xxxxxyxz"], (1, 5)),
        )
        mandate = SimpleNamespace(default_relation="class:perfect")
        for form, shapes, (row, column) in cases:
            blueprint = {"song_form": {"id": form}, "lines": [{"bar": i + 1} for i in range(len(shapes))],
                         "sections": [{"name": str(i), "function": "verse", "bars": width,
                                       "meter": {"beats": 4, "unit": 4}}
                                      for i, width in enumerate([2, 2] if form == "luc-bat" else [3])]}

            def grade(text):
                return inspect_catalog(self.lex, [" ".join(words.get(c, c) for c in line)
                                                  for line in text], blueprint,
                                       mandate, {"verdicts": []})
            with self.subTest(form=form):
                passed = grade(shapes)
                self.assertEqual(passed["verdict"], "pass", passed)
                altered = [list(s) for s in shapes]
                altered[row][column] = "z"
                self.assertEqual(grade(altered)["verdict"], "fail")
                altered[row][column] = unread
                self.assertEqual(grade(altered)["verdict"], "unknown")
                if form == "luc-bat":
                    collided = [s.replace("y", "x") for s in shapes]
                    checks = grade(collided)["checks"]
                    self.assertTrue(any(c["kind"] == "syllable-rhyme-distinct" and c["outcome"] == "fail"
                                        for c in checks))
        aside = f"{x} ({y}) {z}"
        self.assertNotIn("syllableRimes", _reading(self.lex, aside))
        self.assertEqual(_reading(self.lex, aside, syllable_rimes=True)["syllableRimes"],
                         [rime(CL.cmudict()[x]), rime(CL.cmudict()[z])])

    def test_stored_contract_skips_subline_reading_but_selectors_and_unknown_shapes_keep_it(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from quality import catalog_grading as cg
        contract = {"version": 1, "id": "couplet", "scope": "rule", "variant": 0, "counts": {},
                    "sections": [{"unit": "section", "role": "verse", "lines": 2}],
                    "returnGroups": [], "rhymeGroups": []}
        for selected, expected in ((contract, False), ({"id": "couplet"}, True),
                                   ({**contract, "extension": []}, True)):
            with patch.object(cg, "_reading", wraps=cg._reading) as reader:
                # Which reading is asked for reads no lyric text: each line
                # is an empty aside, as above.
                cg.inspect_catalog(self.lex, ["()", "()"], {"song_form": selected},
                                   SimpleNamespace(default_relation="type:perfect"), {})
            self.assertEqual([call.kwargs["syllable_rimes"] for call in reader.call_args_list],
                             [expected, expected])

    # -- contract pin --------------------------------------------------------

    def test_check_meter_signature_and_what_it_does_not_read(self):
        self.assertEqual(str(inspect.signature(lh.check_meter)),
                         "(lex, lines, template=None)")
        src = inspect.getsource(lh.check_meter)
        self.assertNotIn("monosyllables count as flexible", src)
        for token in ("quality.grid", "quality.fit", "blueprint", "cycle",
                      "subdivision"):
            self.assertNotIn(token, src)


if __name__ == "__main__":
    unittest.main()
