"""Regressions from the Moonshots connector run, using real readers/renderers."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lyric_harness import Lexicon
from quality.revise import Reviser
from quality.fit import Subdivision
from quality.plan import render_blueprint_song
from quality import corpus_lines as CL
from quality import fit as FT
from quality import meter_bands as MB


# THE LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed lines).
# Each draw is keyed by seed and tag; a drawn line is passed over only for a
# property of its own words, and each pass-over is printed.
def _plain(n, tag, words="3-7"):
    return CL.lines(n, tag, CL.filter_from(words, plain=True))


def _unread_nonword(tag, tries=20):
    """-> (word, [(word, reason), ...]): the first drawn string no
    dictionary reads that the fallback's `high` layers refuse and its `low`
    letter layer reads, and the strings passed over first. A string of
    consonants gives the letter layer a vowel only for some letters."""
    high = Lexicon(fallback="high").g2p_fallback
    low = Lexicon(fallback="low").g2p_fallback
    passed = []
    for k in range(tries):
        word = CL.nonword(f"{tag}-{k}")
        if high.read(word) is not None:
            passed.append((word, "the high fallback reads it"))
        elif low.read(word) is None:
            passed.append((word, "the letter layer gives its letters no vowel"))
        else:
            return word, passed
    raise CL.PoolTooSmall(f"{tag}: no string in {tries} that only the low fallback reads")


def _dactyl(word):
    """True when the dictionary's first reading has three syllables
    stressed first and unstressed after (1, 0, 0)."""
    ph = CL.cmudict().get(word)
    return bool(ph) and [p[-1] for p in ph if p[-1].isdigit()] == ["1", "0", "0"]


class SessionRepairs(unittest.TestCase):
    def blueprint(self):
        return {"sections": [
            {"name": "chorus", "function": "chorus", "bars": 1, "start_bar": 1,
             "meter": {"beats": 7, "unit": 8, "groups": [3, 2, 2]}},
            {"name": "chorus", "function": "chorus", "bars": 1, "start_bar": 2,
             "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
            "lines": [
                {"text": "", "section": "chorus", "bar": 1, "beat": 1, "duration": 7},
                {"text": "", "section": "chorus", "bar": 2, "beat": 1, "duration": 4}]}

    def test_repeated_names_keep_instance_meters_and_revised_words(self):
        drawn = _plain(4, "session_repairs/render")
        first, second = drawn[0], next(
            (line for line in drawn[1:] if line not in drawn[0] and drawn[0] not in line), None)
        for line in drawn[1:drawn.index(second) if second in drawn else None]:
            print(f"passed over (draw seed {CL.seed()}): {line!r}: it holds the first "
                  "drawn line or sits inside it, so a count of one could not be read")
        self.assertIsNotNone(second, "four drawn lines, none apart from the first")
        text = render_blueprint_song(self.blueprint(), [first, second])
        self.assertEqual(text.count(first), 1)
        self.assertEqual(text.count(second), 1)
        self.assertIn("1 bar of 7/8", text)
        self.assertIn("1 bar of 4/4", text)
        self.assertLess(text.index(first), text.index("1 bar of 4/4"))
        with self.assertRaises(ValueError):
            render_blueprint_song(self.blueprint(), [first])

    def test_function_counts_do_not_change_or_rank_the_plan(self):
        from quality.plan import parse_sweep_want, sweep_holds
        plan = {"sections": [{"name": "v1", "function": "verse"},
                             {"name": "v2", "function": "verse"},
                             {"name": "c1", "function": "chorus"}],
                "line_slots": [{"section": name} for name in ["v1"] * 4 + ["v2"] * 3 + ["c1"] * 2]}
        for value in ["sections.verse=2", "min_lines.verse=3", "max_lines.verse=4", "sections.bridge=0"]:
            self.assertTrue(sweep_holds(plan, parse_sweep_want(value)))
        self.assertFalse(sweep_holds(plan, parse_sweep_want("min_lines.verse=4")))
        with self.assertRaises(ValueError):
            parse_sweep_want("sections.made_up=5")

    def test_line_reader_counts_parenthesized_sung_words_when_voices_declared(self):
        # Both bands are deleted (owner rulings 2026-09-28 and 2026-10-01),
        # so the reader they shared is checked through what it still feeds:
        # the stress-run disclosure. Declared voices make the parenthesized
        # words sung, and their two weak syllables then show up.
        # A drawn line, then a drawn word stressed first and weak twice,
        # repeated six times in parentheses: sung only when voices are
        # declared. Each count is the reader's own on the text it should
        # read: the line alone, or the line with the brackets dropped. The
        # dictionary alone gives the repeated word a longest weak run of 2,
        # and the line is held under 2, so declared voices read exactly 2.
        # The disclosure reads with the meter bands' adopted reader, so the
        # expected counts are that reader's too.
        phon = MB.reader(MB.ADOPTED_READER)

        def weak(text):
            return FT.read_line(text, phon=phon, strip_parens=False).prominence_runs[1]
        main = None
        for line in _plain(12, "session_repairs/parens-line"):
            if weak(line) >= 2:
                print(f"passed over (draw seed {CL.seed()}): {line!r}: a weak run of "
                      f"{weak(line)} already, so the parenthesis could change nothing")
                continue
            main = line
            break
        self.assertIsNotNone(main, "no drawn line with a weak run under two")
        word = CL.draw_words(1, "session_repairs/parens-word", where=_dactyl)[0]["word"]
        sung = " ".join([word] * 6)
        text = f"{main} ({sung})"
        default, voices = {}, {}
        self.assertEqual(Reviser(lex=Lexicon())._band_findings(
            [text], runs_out=default), {})
        self.assertEqual(Reviser(lex=Lexicon(strip_parens=False))._band_findings(
            [text], runs_out=voices), {})
        self.assertEqual(default[1][1], weak(main))
        self.assertEqual(voices[1][1], weak(f"{main} {sung}"))
        self.assertEqual(voices[1][1], 2)
        self.assertGreater(voices[1][1], default[1][1])

    def test_mixed_pickups_are_not_mislabelled_as_uniform(self):
        from quality.plan import section_header
        header = section_header(self.blueprint()["sections"][0], [{"beat": 1}, {"beat": 2}])
        # REPINNED 2026-11-21 from ~~"mixed line pickups"~~: a late start is
        # named by its beat, not called a pickup (bug hunt F4).
        self.assertIn("lines start on different beats", header)

    def test_meter_uses_declared_fallback_without_claiming_unknown_as_known(self):
        # Two drawn lines the dictionary reads in full, each led by a drawn
        # string no dictionary reads: with no fallback, or the high one, its
        # syllables are unknown and the count is a lower bound; the low
        # fallback's letter layer reads it. A string the letter layer cannot
        # read, or the high layers can, is passed over and printed.
        drawn = CL.lines(2, "session_repairs/meter",
                         CL.filter_from("3-5", plain=True, is_readable=True))
        lines = []
        for i, line in enumerate(drawn):
            word, passed = _unread_nonword(f"session_repairs/meter-{i}")
            for w, why in passed:
                print(f"passed over (draw seed {CL.seed()}): {w!r}: {why}")
            lines.append(f"{word} {line}")
        readings = {}
        for mode in [None, "high", "low"]:
            r = Reviser(lex=Lexicon(fallback=mode))
            per, whole = r._meter_findings(lines, self.blueprint(), Subdivision(4, source="test arrangement"))
            readings[mode] = {f.code for fs in per.values() for f in fs} | {f.code for f in whole}
        self.assertIn("COUNT_IS_A_LOWER_BOUND", readings[None])
        self.assertIn("COUNT_IS_A_LOWER_BOUND", readings["high"])
        self.assertNotIn("COUNT_IS_A_LOWER_BOUND", readings["low"])

if __name__ == "__main__":
    unittest.main()
