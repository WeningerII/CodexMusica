#!/usr/bin/env python3
"""The capacity matrix's drawn draft (scripts/draw_capacity_filler.py) and the
measurement that reads it (scripts/measure_verb_memory.py --filler-dir).

Needs the staged `lyric-harness/cmudict.dict`, which the draw's readability
filter reads. No line here is typed: every line is the draw's own, or a copy
of one."""

import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import draw_capacity_filler as F  # noqa: E402
import measure_verb_memory as M  # noqa: E402
from check_lyrics_capacity import SIZES  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lyric-harness"))
from quality import corpus_lines as CL  # noqa: E402


def draw(out, *args):
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = F.main([f"--out={out}", *args])
    return code, printed.getvalue()


def read(out):
    with open(os.path.join(out, "filler.txt"), encoding="utf-8") as f:
        text = f.read()
    with open(os.path.join(out, "filler.json"), encoding="utf-8") as f:
        return text, json.load(f)


class Draw(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_same_seed_writes_the_same_files(self):
        a, b = os.path.join(self.tmp.name, "a"), os.path.join(self.tmp.name, "b")
        self.assertEqual(draw(a)[0], 0)
        self.assertEqual(draw(b)[0], 0)
        self.assertEqual(read(a), read(b))

    def test_the_lines_and_the_receipt(self):
        out = os.path.join(self.tmp.name, "out")
        code, printed = draw(out)
        self.assertEqual(code, 0, printed)
        text, receipt = read(out)
        lines = text.splitlines()
        self.assertEqual(len(lines), max(SIZES))
        self.assertEqual(receipt["lines"], max(SIZES))
        self.assertEqual(receipt["seed"], CL.seed())
        self.assertEqual(receipt["tag"], F.TAG)
        self.assertEqual(receipt["lines_sha256"], hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertEqual(receipt["cmudict_sha256"],
                         F.sha256_file(os.path.join(CL.ROOT, "cmudict.dict")))
        where = CL.filter_from(F.WORDS, F.MAX_CHARS, is_readable=True, plain=True)
        for line in lines:
            self.assertTrue(where(line), f"drawn line {lines.index(line) + 1} fails the filter")
        ends = [CL.words_of(line)[-1] for line in lines]
        self.assertEqual(len(set(ends)), len(ends), "two kept lines end on one word")
        self.assertEqual(len(receipt["files"]), len(lines))

    def test_every_pass_over_is_printed_and_recorded(self):
        out = os.path.join(self.tmp.name, "out")
        code, printed = draw(out)
        self.assertEqual(code, 0)
        _, receipt = read(out)
        said = [l for l in printed.splitlines() if l.startswith("filler: passed over")]
        self.assertEqual(len(said), len(receipt["passed_over"]))
        for p, line in zip(receipt["passed_over"], said):
            self.assertIn(p["line"], line)
            self.assertIn(p["reason"], line)

    def test_a_repeated_last_word_is_passed_over(self):
        first = CL.draw(1, F.TAG, CL.filter_from(F.WORDS, F.MAX_CHARS, is_readable=True, plain=True))[0]
        kept, passed = F.keep_distinct_ends([first, dict(first)], CL.words_of)
        self.assertEqual(kept, [first])
        self.assertEqual(len(passed), 1)
        self.assertEqual(passed[0]["line"], first["line"])
        self.assertIn(CL.words_of(first["line"])[-1], passed[0]["reason"])

    def test_a_missing_collection_is_refused(self):
        with mock.patch.object(CL, "SONG_DIR", os.path.join(self.tmp.name, "absent")):
            code, printed = draw(os.path.join(self.tmp.name, "out"))
        self.assertEqual(code, 2)
        self.assertIn("song collection is missing", printed)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "out")))

    def test_a_missing_dictionary_is_refused(self):
        with mock.patch.object(CL, "ROOT", self.tmp.name):
            code, printed = draw(os.path.join(self.tmp.name, "out"))
        self.assertEqual(code, 2)
        self.assertIn("pronunciation dictionary is missing", printed)

    def test_too_few_lines_is_refused(self):
        with mock.patch.object(F, "DRAWN", max(SIZES) - 1):
            code, printed = draw(os.path.join(self.tmp.name, "out"))
        self.assertEqual(code, 2)
        self.assertIn("fewer than the largest workload", printed)


class Measure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = os.path.join(self.tmp.name, "filler")
        code, printed = draw(self.out)
        self.assertEqual(code, 0, printed)

    def test_the_draft_is_the_drawn_lines_first(self):
        text, receipt = read(self.out)
        for n in SIZES:
            lines, filler = M._filler(self.out, n)
            self.assertEqual(lines, text.splitlines()[:n])
            self.assertEqual(filler["seed"], receipt["seed"])
            self.assertEqual(filler["cmudict_sha256"], receipt["cmudict_sha256"])

    def test_a_plan_longer_than_the_filler_is_refused(self):
        lines, reason = M._filler(self.out, max(SIZES) + 1)
        self.assertIsNone(lines)
        self.assertIn("plan declares", reason)

    def test_lines_that_differ_from_the_receipt_are_refused(self):
        path = os.path.join(self.out, "filler.txt")
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines[1:] + lines[:1]) + "\n")
        lines, reason = M._filler(self.out, max(SIZES))
        self.assertIsNone(lines)
        self.assertIn("lines_sha256", reason)

    def test_no_filler_directory_is_refused_before_any_plan(self):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), mock.patch.object(M, "_run_plain") as run:
            code = M.main(["--seed=1"])
        self.assertEqual(code, 2)
        self.assertIn("--filler-dir=DIR is required", printed.getvalue())
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
