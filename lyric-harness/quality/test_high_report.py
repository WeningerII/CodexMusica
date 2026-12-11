"""Public regressions for the report's remaining high-severity defects."""
import collections
import json
import os
import random
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quality import corpus_lines as CL  # noqa: E402

# No song text is typed here (the owner's rule of 2026-12-01): every line,
# word and rhyme pair is drawn by seed from the song collection, and each
# check that reads drawn text prints the seed and tag so a failure replays
# with LYRIC_DRAW_SEED=<seed>. A line or word that a test needs as real
# source text is cited by file and line number and read at test time.
TAG = "test_high_report"


def replay(name):
    return f"[LYRIC_DRAW_SEED={CL.seed()} tag={TAG}/{name}]"


def plain_where(**kw):
    """A readable plain-letters line filter that also keeps `"` out, so a
    drawn line survives a JSON round trip byte for byte."""
    base = CL.filter_from(is_readable=True, letters=True, **kw)
    return lambda line: base(line) and '"' not in line


def cited(name, lineno, index):
    """The `index`-th word of line `lineno` (1-based) of corpus/song/`name`,
    read at test time: a known-answer control that is source text is cited,
    not quoted."""
    path = ROOT / "corpus" / "song" / name
    line = path.read_text(encoding="utf-8").splitlines()[lineno - 1]
    return re.findall(r"[^\W\d_]+", line)[index]


def run_cli(*args):
    result = subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"), *map(str, args)],
                            cwd=ROOT, capture_output=True, text=True, timeout=90)
    records = [json.loads(line.split("lyric result: ", 1)[1])
               for line in result.stdout.splitlines() if "lyric result: " in line]
    return result, records


class HighReportTests(unittest.TestCase):
    def test_connector_line_admission_matches_current_planner(self):
        # Since 2026-11-19 (#902) the connector has two line limits. The
        # `lines` a new song is planned with is MAX_WRITE_LINES, which is the
        # planner's own top. MAX_LINES is the reading limit, and every song
        # the planner can plan must be readable, so it is at least that top.
        from quality.plan import ENVELOPE
        source = (ROOT.parent / "mcp/lyric_tools.js").read_text()
        top = ENVELOPE["total_lines"][1]
        self.assertEqual(int(re.search(r"const MAX_WRITE_LINES = (\d+)", source)[1]), top)
        self.assertGreaterEqual(int(re.search(r"const MAX_LINES = (\d+)", source)[1]), top)

    def test_space_form_declarations_have_the_same_public_result(self):
        # DRAWN (the owner's rule of 1 Dec 2026: no written lines in tests or
        # their sample files). The last two cases name a draft file; it is
        # the drawn bar-grid song (`quality/fixtures/drawn_blueprints.py`),
        # written to a scratch directory for the length of the test.
        from quality.fixtures import drawn_blueprints as DB
        tag = f"{TAG}/space_form"
        pair = CL.draw_word_pairs(1, tag, "rhyme")[0]
        phrase = CL.lines(1, tag, CL.filter_from(words="3-6", letters=True,
                                                  is_readable=True))[0]
        with tempfile.TemporaryDirectory() as tmp:
            _blueprint, draft = DB.write(DB.song(), tmp, "song")
            cases = [
                ("types", pair[0], "--", pair[1], "--lang", "eng"),
                ("cynghanedd", phrase, "--lang", "eng"),
                ("brief", draft, "--groups=1,2", "--blueprint", "/missing-blueprint.json"),
                ("finish", draft, "--seed=21", "--relation", "not-a-relation"),
            ]
            for args in cases:
                with self.subTest(args=args):
                    spaced, _ = run_cli(*args)
                    joined, _ = run_cli(*args[:-2], args[-2] + "=" + args[-1])
                    self.assertEqual((spaced.returncode, spaced.stdout, spaced.stderr),
                                     (joined.returncode, joined.stdout, joined.stderr),
                                     replay("space_form"))
        result, _ = run_cli("types", pair[0], "--", pair[1], "--lang")
        self.assertEqual(result.returncode, 2)
        self.assertIn("requires a value", result.stdout)

    def test_types_honors_fallback(self):
        # Words the pronouncing dictionary does not read: the last words of
        # sung lines it lacks. Which of them the fallback can derive is the
        # engine's judgement, so draw many and pair words that share their
        # last three letters (a derived agreement needs a shared ending),
        # then take the first pair the engine answers with a derived reading.
        tag = f"{TAG}/types_fallback"
        ends = [d["last_word"] for d in CL.draw(
            200, tag, lambda l: CL.words_of(l) and len(CL.words_of(l)[-1]) >= 5
            and CL.words_of(l)[-1].isalpha()
            and CL.words_of(l)[-1] not in CL.cmudict())]
        by_end = {}
        for w in dict.fromkeys(ends):
            by_end.setdefault(w[-3:], []).append(w)
        pairs = [(g[0], g[1]) for g in by_end.values() if len(g) >= 2][:20]
        outcomes = []
        for w1, w2 in pairs:
            plain, _ = run_cli("types", w1, "--", w2)
            derived, _ = run_cli("types", w1, "--", w2, "--fallback=high")
            if ("UNREADABLE" in plain.stdout and "UNREADABLE" not in derived.stdout
                    and "agreement" in derived.stdout):
                return
            outcomes.append(("UNREADABLE" in plain.stdout,
                             "UNREADABLE" in derived.stdout,
                             "agreement" in derived.stdout))
        self.fail(f"no drawn pair of unreadable words was derived by --fallback=high "
                  f"(plain-unreadable, derived-unreadable, agreement): {outcomes} "
                  + replay("types_fallback"))

    def test_g_dropping_preserves_explicit_elision_and_bare_ambiguity(self):
        from lyric_harness import Lexicon
        from quality.phonology.eng import English
        lex = Lexicon()
        tag = f"{TAG}/g_dropping"
        # Seven words a song ends a line on that end in "ing", whose g-less
        # spelling the lexicon ALSO holds as a word of its own, with a
        # reading that is not the g-dropped one: the bare spelling is then
        # ambiguous, and only the apostrophe says which was meant.
        drawn = CL.draw_words(7, tag, lambda w: (
            w.endswith("ing") and len(w) >= 6 and w in lex.entries
            and w[:-1] in lex.entries
            and lex.entries[w][0][:-1] + ["N"] != lex.entries[w[:-1]][0]))
        for word in [d["word"][:-1] for d in drawn]:
            expected = lex.entries[word + "g"][0][:-1] + ["N"]
            self.assertEqual(lex.transcribe_word(word + "'")[0], expected, replay("g_dropping"))
            self.assertEqual(lex.transcribe_word(word + "’")[0], expected, replay("g_dropping"))
            self.assertIn(expected, lex.pronunciation_variants(word), replay("g_dropping"))
            self.assertNotEqual(English(lexicon=lex).reading_status(word)[0], "certain",
                                replay("g_dropping"))
        # A word that really ends in "in" (no "-ing" word of that spelling
        # exists) keeps its own reading when it is written bare.
        real = CL.draw_words(1, tag + "/real_in", lambda w: (
            w.endswith("in") and w in lex.entries
            and w + "g" not in lex.entries))[0]["word"]
        self.assertEqual(lex.transcribe_word(real)[0], lex.entries[real][0],
                         replay("g_dropping/real_in"))

    def test_welsh_attested_glides_and_vocalic_controls(self):
        from quality.phonology.cym import Welsh
        phon = Welsh()
        # Welsh Academy Dictionary, Orthography and Pronunciation, and
        # Morris-Jones §26: attested controls, not values copied from code.
        # The controls are words of the Welsh song files, cited by file and
        # line (a drifted citation fails the count, it is not silently
        # re-chosen): (file, line, word index in that line, syllables).
        hw, my = "cym_song_hwiangerddi.txt", "cym_song_mynyddog.txt"
        controls = [
            (hw, 2263, 1, 1), (hw, 1152, 3, 1), (my, 84, 1, 1),
            (my, 918, 7, 1), (my, 162, 4, 1), (my, 68, 3, 1),
            (hw, 585, 1, 1), (hw, 543, 2, 1),
            ("cym_song_twm_or_nant.txt", 101, 4, 2), (my, 1243, 4, 2),
            (hw, 1868, 1, 1),
        ]
        for name, lineno, index, count in controls:
            word = cited(name, lineno, index).lower()
            self.assertEqual(len(phon.syllabify(word)), count, f"{name}:{lineno}#{index}")

    def test_missing_runtime_lexicon_refuses_without_network(self):
        w1, w2 = [d["word"] for d in CL.draw_words(2, f"{TAG}/missing_lexicon")]
        script = '''
import sys
from unittest.mock import patch
import lyric_harness as lh
sys.argv = ["lyric_harness.py", "scheme", "AA", %r, %r]
with patch.object(lh, "CMUDICT_PATH", "/missing-cmudict.dict"), patch.object(lh, "download_to", side_effect=AssertionError("runtime downloaded")):
    lh.cli()
''' % (w1, w2)
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2, result.stderr + replay("missing_lexicon"))
        self.assertIn("LEXICAL_ASSET_MISSING", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_source_duplicates_refuse_and_unique_order_does_not_matter(self):
        import csv
        from quality.provenance import load_sources
        from quality.audit_corpus import Sources
        source = ROOT / "data/sources.tsv"
        with source.open() as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(len(rows), len({r["source_id"] for r in rows}))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sources.tsv"
            def write(items):
                with path.open("w") as out:
                    writer = csv.DictWriter(out, fieldnames=rows[0], delimiter="\t")
                    writer.writeheader()
                    writer.writerows(items)
            write(list(reversed(rows)))
            self.assertEqual(load_sources(source), load_sources(path))
            conflicting = dict(rows[0], pd_affirmed="true" if rows[0]["pd_affirmed"] != "true" else "false")
            write([rows[0], conflicting])
            for loader in (load_sources, Sources):
                with self.assertRaisesRegex(ValueError, "DUPLICATE_SOURCE_ID"):
                    loader(path)

    def test_literal_draft_keeps_apparatus_shaped_lyrics_and_coordinates(self):
        from lyric_harness import load_draft_lines, load_lyric_lines
        drawn = CL.lines(4, f"{TAG}/apparatus_first_line",
                         CL.filter_from(words="4-8", letters=True, is_readable=True))
        # A bullet number, a bracketed tag and a dashed rule in front of a
        # line the song really has: apparatus-shaped, but sung.
        for prefix in ("#1 ", "[Chorus] ", "--- "):
            lines = [prefix + drawn[0], *drawn[1:]]
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "draft.txt"
                path.write_text("\n".join(lines) + "\n")
                why = replay("apparatus_first_line")
                self.assertEqual(load_draft_lines(path), lines, why)
                self.assertEqual(load_lyric_lines(path), lines[1:], why)
                result, records = run_cli("brief", path, "--groups=1,4", "--relation=class:ASSONANCE")
                self.assertNotIn("outside 1..3", result.stdout, why)
                self.assertTrue(records, result.stdout + result.stderr + why)
                self.assertEqual(records[-1]["final_draft"], lines, why)

    def test_source_format_requires_an_explicit_declaration(self):
        from lyric_harness import load_draft_lines
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.txt"
            sung = CL.lines(2, f"{TAG}/source_format")
            path.write_text("# author: Example\n[VERSE]\n" + "\n".join(sung) + "\n")
            self.assertEqual(len(load_draft_lines(path)), 4, replay("source_format"))
            self.assertEqual(load_draft_lines(path, input_format="source"), sung,
                             replay("source_format"))

    def test_requested_function_refusals_reach_coverage(self):
        from quality.revise import Reviser
        bp = json.loads((ROOT / "quality/fixtures/function_fixture.blueprint.json").read_text())
        bp.pop("hooks", None)
        # The fixture's title is drawn, not typed (its file holds no title): a
        # declared title is what the function draft's refusal is judged with.
        bp["title"] = CL.draw_words(1, f"{TAG}/function_refusals_title")[0]["word"]
        bp["lines"] = [{"text": "", "bar": section["start_bar"], "beat": 1,
                        "duration": 4, "section": section["name"]}
                       for section in bp["sections"]]
        # One sung line, written once for every row of the blueprint.
        line = CL.lines(1, f"{TAG}/function_refusals",
                        CL.filter_from(words="6-10", letters=True, is_readable=True))[0]
        lines = [line for _ in bp["lines"]]
        coverage = []
        findings = Reviser()._function_findings(lines, bp, coverage_out=coverage)
        why = replay("function_refusals")
        self.assertIn("HOOK_UNDECLARED", [f.code for f in findings], why)
        self.assertEqual(next(r["status"] for r in coverage if r["id"] == "function:draft"), "refused")
        self.assertTrue(any(r.get("code") == "HOOK_UNDECLARED" for r in coverage))
        self.assertEqual(next(r["status"] for r in coverage if r["id"] == "shape:draft"), "answered")
        with tempfile.TemporaryDirectory() as tmp:
            blueprint, draft = Path(tmp) / "blueprint.json", Path(tmp) / "draft.txt"
            blueprint.write_text(json.dumps(bp))
            draft.write_text("\n".join(lines))
            result, records = run_cli("song", blueprint, draft, "--groups=1,2",
                                      "--relation=class:ASSONANCE", "--isochronous", "--subdivision=4")
            self.assertTrue(records, result.stdout + result.stderr + why)
            self.assertFalse(records[-1]["coverage"]["certified"], why)
            self.assertIn("function:draft", records[-1]["coverage"]["refused_obligations"])
            self.assertNotEqual(result.returncode, 0)

    def test_bad_interview_answer_can_be_corrected_on_the_same_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            draft, state = Path(tmp) / "draft.txt", Path(tmp) / "state.json"
            tag = f"{TAG}/interview"
            why = replay("interview")
            # Two lines whose end words do not share a rhyme (judged on the
            # pronouncing dictionary), so "rime riche" is not met and the
            # question stays pending. Whether the run then stops with a
            # pending question is the engine's judgement: draw several pairs
            # and take the first the engine holds open.
            cand = CL.lines(12, tag, plain_where(words="2-5", max_chars=40))
            args = None
            for first, second in zip(cand[::2], cand[1::2]):
                if CL.end_key(first, "rhyme") == CL.end_key(second, "rhyme"):
                    continue
                draft.write_text(first + "\n" + second + "\n")
                args = ("revise", draft, "AA", "--relation=type:rime riche",
                        f"--propose=defer:{state}", "--max-rounds=1", "--backtrack=0")
                result, records = run_cli(*args)
                if result.returncode == 4:
                    break
                args = None
            self.assertIsNotNone(args, "no drawn pair left a question pending " + why)
            original = json.loads(state.read_text())
            # The one line limit is 512 characters (issue #851; it was 200):
            # 513 is refused, and so is a line inside the character limit
            # that does not fit the room the run reserved for it (300
            # three-byte characters are 900 bytes; the room is 816).
            # A list is the wrong type for an answer (it wraps a drawn line).
            wrapped = CL.lines(1, tag + "/wrong_type", plain_where(max_chars=60))
            for bad in (wrapped, "x" * 513, "\u4e2d" * 300, "x" * (512 * 1024)):
                current = json.loads(json.dumps(original))
                current["pending"]["answer"] = bad
                state.write_text(json.dumps(current))
                before = state.read_bytes()
                result, records = run_cli(*args)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr + why)
                self.assertIn("INVALID_INTERVIEW_ANSWER", result.stdout, why)
                self.assertIn("at most 512 characters and 816 bytes", result.stdout, why)
                self.assertEqual(state.read_bytes(), before, why)
            # A long line is an answer like any other: 417 characters, the
            # longest line in the corpus, is recorded and the run goes on.
            pieces = CL.lines(24, tag + "/long", plain_where(words="5-10"))
            long_line = " ".join(pieces)[:417].rstrip()
            self.assertGreater(len(long_line), 400, why)
            current = json.loads(json.dumps(original))
            current["pending"]["answer"] = long_line
            state.write_text(json.dumps(current))
            result, records = run_cli(*args)
            self.assertNotIn("JOURNAL_CAPACITY", result.stdout, why)
            self.assertNotIn("INVALID_INTERVIEW_ANSWER", result.stdout, why)
            self.assertIn(long_line, state.read_text(), why)
            original["pending"]["answer"] = CL.lines(
                1, tag + "/answer", plain_where(words="4-8", max_chars=60))[0]
            state.write_text(json.dumps(original))
            result, records = run_cli(*args)
            self.assertNotIn("JOURNAL_CAPACITY", result.stdout, why)
            self.assertNotIn("INVALID_INTERVIEW_ANSWER", result.stdout, why)
            self.assertIn(result.returncode, (0, 2, 3, 4), result.stderr + why)
            self.assertFalse(json.loads(state.read_text()).get("new_run_required"), why)

    def test_placed_returns_use_word_identity_in_public_grade(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.txt"
            tag = f"{TAG}/placed_returns"
            why = replay("placed_returns")
            sized = CL.filter_from(words="5-9", letters=True, is_readable=True)
            # Lines 1 and 3 return the same opening word; the broken draft
            # opens line 3 with another word.
            # The opening word is one of the five most common in the song
            # collection, chosen by seed, so every file pool is wide.
            common = collections.Counter(
                l.split()[0] for ls in CL.pool(sized).values() for l in ls)
            opening = random.Random(f"{CL.seed()}/{tag}").choice(
                [w for w, _ in common.most_common(5)])
            the_lines = CL.lines(2, tag + "/the", lambda l: sized(l)
                                 and l.split()[0] == opening)
            middle = CL.lines(1, tag + "/middle", sized)[0]
            other = CL.lines(1, tag + "/other", lambda l: sized(l)
                             and l.split()[0].lower() != opening.lower())[0]
            for third, broken in ((the_lines[1], False), (other, True)):
                lines = [the_lines[0], middle, third]
                path.write_text("\n".join(lines))
                result, records = run_cli("brief", path, "--groups=1,2",
                                          "--relation=class:ASSONANCE", "--returns=1.head,3.head")
                self.assertTrue(records, result.stdout + result.stderr + why)
                flags = [f for f in records[-1]["findings"] if f["code"] == "RETURN_NOT_VERBATIM"]
                self.assertEqual(bool(flags), broken, result.stdout + why)


if __name__ == "__main__":
    unittest.main()
