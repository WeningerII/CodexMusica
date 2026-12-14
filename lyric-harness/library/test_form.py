"""Reader regressions: source identity, native units and honest unknowns.

THE OWNER'S RULE (1 Dec 2026): no typed song text in the engine's tests. Every
line, word and title below is read at test time, by seed, from the real
public-domain collection. English text is DRAWN through
`quality/corpus_lines.py` (one tag per test: `test_form/<test name>`);
Finnish, Persian, Sanskrit and Literary Chinese lines are CITED, read from
`corpus/fin_kalevala.txt`, `corpus/fas_hafez.json`, `corpus/san_dcs_verse.txt`
and `corpus/song/ltc_siku_kr4j0005.txt` by a seed keyed on the test's tag. A
failure names its seed: replay it with `LYRIC_DRAW_SEED=<n>`. What a test
asserts about a line it did not type (its syllables, its moras, its rhyme
spelling) is counted here by a rule written down in this file, never read
back from the engine under test.
"""
import copy
import functools
import json
import os
import random
import re
import sys
import unicodedata
import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)

from library.form import InvalidDeclaration, analyze_form, analyze_language, decode_beatgrid, source_ground
from quality import corpus_lines as CL
from quality.fit import LineFit, LineUnits, Placement, uncovered_bar_findings
from quality.meter import Cycle

CORPUS = os.path.join(HARNESS, "corpus")

# ---- English: drawn from the song collection ------------------------------
#: Plain lines of three to seven words, no apostrophe or hyphen, ending on a
#: letter, so every reader splits them into the same words.
_PLAIN = CL.filter_from(words="3-7", letters=True)


def _english(line):
    return (_PLAIN(line) and line[-1].isalpha()
            and "'" not in line and "-" not in line)


def _rime(word):
    """The spelling rime the orthographic key reads: the last run of vowel
    letters (a e i o u y) to the end of the word."""
    runs = list(re.finditer(r"[aeiouy]+", word))
    return word[runs[-1].start():] if runs else word


# ---- Finnish: cited from the Kalevala --------------------------------------
_FIN_DIPHTHONGS = {"ai", "ei", "oi", "ui", "yi", "\u00e4i", "\u00f6i", "au", "eu", "iu",
                   "ou", "ey", "\u00e4y", "\u00f6y", "iy"}
_FIN_FIRST_SYLLABLE_ONLY = {"ie", "uo", "y\u00f6"}
_FIN_VOWELS = "aeiouy\u00e4\u00f6"


def _fin_syllables(line, ie_everywhere=False):
    """Syllables of a Finnish line by the written rule: one per vowel nucleus,
    a long vowel or a diphthong counting once. ie, uo and yö are diphthongs in
    a word's first syllable only; `ie_everywhere` reads them as diphthongs
    anywhere, so a line where the two readings differ is a line this rule
    cannot settle."""
    total = 0
    for word in re.findall(r"[a-z\u00e4\u00f6]+", line.lower()):
        i = nuclei = 0
        while i < len(word):
            if word[i] in _FIN_VOWELS:
                nuclei += 1
                pair = word[i:i + 2]
                if len(pair) == 2 and pair[1] in _FIN_VOWELS and (
                        pair[0] == pair[1] or pair in _FIN_DIPHTHONGS
                        or (pair in _FIN_FIRST_SYLLABLE_ONLY and (nuclei == 1 or ie_everywhere))):
                    i += 1
            i += 1
        total += nuclei
    return total


@functools.lru_cache(maxsize=1)
def _fin_pool():
    """-> the distinct plain Kalevala lines that count exactly eight
    syllables under both readings of `_fin_syllables`, in file order."""
    seen, out = set(), []
    with open(os.path.join(CORPUS, "fin_kalevala.txt"), encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if (line and not line.startswith("#") and line not in seen
                    and re.fullmatch(r"[A-Za-z\u00e4\u00f6\u00c4\u00d6 ]+[,.;:!?]?", line)
                    and _fin_syllables(line) == 8 == _fin_syllables(line, True)):
                seen.add(line)
                out.append(line)
    return tuple(out)


# ---- Sanskrit: cited from the Digital Corpus of Sanskrit -------------------
_SAN_VOWELS = ("a", "i", "u", "\u1e5b", "\u1e37", "\u0101", "\u012b", "\u016b", "\u1e5d", "e", "o", "ai", "au")
_SAN_LONG = ("\u0101", "\u012b", "\u016b", "\u1e5d", "e", "o", "ai", "au")
_SAN_TOKEN = re.compile("ai|au|[a\u0101i\u012bu\u016b\u1e5b\u1e5d\u1e37eo]|\u1e43|\u1e25|[kgcjt\u1e6dd\u1e0dpb][h]?|"
                        "[\u1e45\u00f1\u1e47nmyrlv\u015b\u1e63sh]|.")


def _san_moras(pada):
    """Moras of a Sanskrit pada in IAST by the quantitative rule: a syllable
    is heavy (2) when its vowel is long (\u0101 \u012b \u016b \u1e5d e o ai au),
    or anusv\u0101ra/visarga or a consonant cluster follows it (across a word
    boundary too), or a consonant closes it before the pause; else light (1)."""
    tokens = []
    for word in unicodedata.normalize("NFC", pada.lower()).split():
        tokens += _SAN_TOKEN.findall(word)
    total = 0
    for i, token in enumerate(tokens):
        if token not in _SAN_VOWELS:
            continue
        j, consonants = i + 1, 0
        while j < len(tokens) and tokens[j] not in _SAN_VOWELS:
            consonants += 2 if tokens[j] in ("\u1e43", "\u1e25") else 1
            j += 1
        heavy = token in _SAN_LONG or consonants >= 2 or (consonants and j == len(tokens))
        total += 2 if heavy else 1
    return total


@functools.lru_cache(maxsize=1)
def _san_pool():
    """-> the distinct padas of the corpus (the recovered ' | ' halves), in
    file order, whose characters the mora rule above knows."""
    seen, out = set(), []
    with open(os.path.join(CORPUS, "san_dcs_verse.txt"), encoding="utf-8") as f:
        for raw in f:
            if raw.startswith("#") or not raw.strip():
                continue
            for pada in raw.rstrip("\n").split("\t")[-1].split(" | "):
                pada = pada.strip()
                if pada and pada not in seen and re.fullmatch(r"[a-z\u0101\u012b\u016b\u1e5b\u1e5d\u1e37\u1e43\u1e25\u1e45\u00f1\u1e6d\u1e0d\u1e47\u015b\u1e63 ]+", pada):
                    seen.add(pada)
                    out.append(pada)
    return tuple(out)


# ---- Persian and Literary Chinese: cited -----------------------------------
@functools.lru_cache(maxsize=1)
def _fas_poems():
    with open(os.path.join(CORPUS, "fas_hafez.json"), encoding="utf-8") as f:
        return tuple(tuple(p["poem"]) for p in json.load(f) if len(p["poem"]) >= 4)


@functools.lru_cache(maxsize=1)
def _ltc_pool():
    """-> the distinct lines of one Song ci collection that are four to eight
    Chinese characters and at most one closing mark."""
    with open(os.path.join(CORPUS, "song", "ltc_siku_kr4j0005.txt"), encoding="utf-8") as f:
        lines = CL.sung_lines(f.read())
    return tuple(dict.fromkeys(l for l in lines if re.fullmatch("[\u4e00-\u9fff]{4,8}[\uff0c\u3002]?", l)))


def source(rows, language="fin", title="t"):
    items, dense = [], 0
    for index, text in enumerate(rows):
        kind = "apparatus" if text.startswith("[") else "lyric" if text else "blank"
        dense += kind == "lyric"
        items.append({"id": f"l{index + 1}", "text": text, "source_text": text,
                      "kind": kind, "physical_line": index + 100,
                      "analysis_line": dense if kind == "lyric" else None,
                      "source_cp_range": [index * 20, index * 20 + len(text)]})
    return {"reading_unit_id": "unit", "reading_revision": "revision", "language": language,
            "title": title, "completeness": "documented_excerpt", "lines": items}


class Drawn(unittest.TestCase):
    """A test that reads its text by seed: the draws are keyed on the test's
    own name, and a failure says which seed to replay."""

    def _callTestMethod(self, method):
        try:
            return method()
        except Exception as exc:
            exc.add_note(f"replay the drawn text with LYRIC_DRAW_SEED={CL.seed()}")
            raise

    def tag(self):
        return f"test_form/{self._testMethodName}"

    def rng(self):
        return random.Random(f"{CL.seed()}/{self.tag()}")

    def fin(self, n):
        """n distinct eight-syllable Kalevala lines."""
        return self.rng().sample(_fin_pool(), n)

    def english(self, n, where=None):
        """n sung English lines from the collection (distinct files)."""
        return CL.lines(n, self.tag(), where=where or _english)

    def words(self, n):
        return [d["word"] for d in CL.draw_words(n, self.tag(), where=str.isalpha)]

    def persian(self):
        """Four consecutive lines of one Hafez ghazal."""
        rng = self.rng()
        poem = rng.choice(_fas_poems())
        start = rng.randrange(len(poem) - 3)
        return list(poem[start:start + 4])

    def chinese(self, n):
        return self.rng().sample(_ltc_pool(), n)

    def sanskrit(self):
        return self.rng().choice(_san_pool())


class FormReaderTests(Drawn):
    def test_unmarked_poem_has_native_units_without_invented_geometry(self):
        first, second = self.fin(2)
        original = source([first, second])
        before = copy.deepcopy(original)
        result = analyze_form(original)
        self.assertEqual(result["sections"], [])
        self.assertIsNone(result["profile"]["total_bars"])
        self.assertTrue(all(v is None for v in result["shape"].values()))
        self.assertEqual(result["rhythm"]["setting"]["coverage"], "not_requested")
        self.assertEqual(result["rhythm"]["prosody"]["lines"][0]["count"], _fin_syllables(first))
        self.assertEqual(result["stanzas"]["coverage"], "refused")
        self.assertEqual(result["completeness"], "documented_excerpt")
        self.assertEqual(original, before)
        json.dumps(result, allow_nan=False)

    def test_repeated_source_names_keep_occurrences_and_source_lines(self):
        first, second = self.fin(2)
        work = source(["[CHORUS]", first, "[VERSE 2]", second, "[CHORUS]", first])
        result = analyze_form(work)
        choruses = [s for s in result["sections"] if s["function"] == "chorus"]
        self.assertEqual(len(choruses), 2)
        self.assertNotEqual(choruses[0]["id"], choruses[1]["id"])
        self.assertEqual(choruses[0]["line_ids"], ["l2"])
        ret = result["returns"]["pairs"][0]
        self.assertEqual(ret["first_line_ids"], ["l2"])
        self.assertEqual(ret["return_line_ids"], ["l6"])
        self.assertEqual(ret["comparison"]["kind"], "VERBATIM")
        self.assertEqual(ret["comparison"]["line_distance"], 0)
        self.assertIsNone(ret["comparison"]["rhyme_scheme_preserved"])
        self.assertIsNone(ret["comparison"]["tune_slot_preserved"])
        self.assertTrue(any(r["code"] == "NO_RHYME_KEY" for r in ret["comparison"]["refusals"]))

    def test_printed_chorus_apparatus_uses_existing_edition_receipts(self):
        one, two, three = self.words(3)
        work = source(["[CHORUS]", "# APPARATUS: Chorus", "[VERSE 38]",
                       one, two, "[VERSE 39]", three], "eng")
        work["source_path"] = "corpus/song/eng_celtic_robert_burns.txt"
        work["lines"][1]["kind"] = "apparatus"
        before = copy.deepcopy(work)
        result = analyze_form(work)
        chorus, verse = result["sections"]
        self.assertEqual((chorus["function"], chorus["annotation"], chorus["line_ids"]),
                         ("chorus", "Chorus", ["l4", "l5"]))
        self.assertEqual((verse["name"], verse["line_ids"]), ("VERSE 39", ["l7"]))
        receipt = chorus["source_interpretation"]
        self.assertEqual(receipt["method"], "quality.grid._printed_chorus_labels")
        self.assertEqual(receipt["line_ids"], ["l1", "l2", "l3"])
        self.assertEqual(len(receipt["source_ranges"]), 3)
        self.assertEqual(result["stanzas"]["lines"], [
            {"line_id": "l4", "stanza": 1}, {"line_id": "l5", "stanza": 1},
            {"line_id": "l7", "stanza": 2}])
        self.assertEqual(work, before)
        # The upstream interpretation is explicitly limited to this edition.
        work["source_path"] = "corpus/song/eng_other_edition.txt"
        result = analyze_form(work)
        self.assertEqual([s["name"] for s in result["sections"]], ["CHORUS", "VERSE 38", "VERSE 39"])
        self.assertEqual(result["sections"][0]["line_ids"], [])
        self.assertNotIn("source_interpretation", result["sections"][0])

    def test_printed_inline_chorus_label_does_not_replace_normalized_lyric_text(self):
        one, two, three = self.words(3)
        work = source(["[VERSE 1]", f"{one} {two}", "[VERSE 2]", three], "eng")
        work["source_path"] = "corpus/song/eng_celtic_robert_burns.txt"
        work["lines"][1]["source_text"] = f"Chorus.--{one} {two}"
        before = copy.deepcopy(work)
        result = analyze_form(work)
        chorus = result["sections"][0]
        self.assertEqual((chorus["name"], chorus["function"], chorus["line_ids"]),
                         ("CHORUS", "chorus", ["l2"]))
        self.assertEqual(chorus["source_interpretation"]["printed_mark"], "[VERSE 1]")
        self.assertEqual(chorus["source_interpretation"]["line_ids"], ["l1", "l2"])
        self.assertEqual(result["rhythm"]["prosody"]["lines"][0]["tokens"], [one, two])
        self.assertEqual(work, before)

    def test_off_text_variation_preserves_the_underlying_verbatim_quality(self):
        line, = self.fin(1)
        work = source(["[CHORUS]", line, "[CHORUS]", line])
        ret = analyze_form(work, {"returns": {"varies_off_text": "melodic line"}})["returns"]["pairs"][0]["comparison"]
        self.assertEqual(ret["kind"], "TEXT_VERBATIM_CHANNEL_UNREAD")
        self.assertIn("VERBATIM", ret["qualities"])
        self.assertTrue(any(r["code"] == "VARIES_OFF_TEXT" for r in ret["refusals"]))

    def test_part_is_a_persistent_voice_and_refuses_guessed_stanza_ground(self):
        first, second = self.fin(2)
        work = source(["[PART: singer A]", "[VERSE]", first,
                       "[PART: singer B]", "[VERSE 2]", second])
        result = analyze_form(work)
        voices = result["voices"]["source_voices"]
        self.assertEqual([(v["label"], v["line_ids"]) for v in voices], [("singer A", ["l3"]), ("singer B", ["l6"])])
        self.assertIsNone(result["stanzas"]["lines"])
        self.assertIn("PART", result["stanzas"]["refused_marks"])

    def test_call_response_uses_exact_ids_and_cannot_cross_blocks(self):
        first, second = self.fin(2)
        work = source(["[VERSE]", first, second])
        link = {"call": "l2", "response": "l3", "kind": "call_and_response", "source": "reader interpretation"}
        result = analyze_form(work, {"line_relations": [link]})
        row = result["voices"]["line_relations"]["rows"][0]
        self.assertEqual((row["call_line_id"], row["response_line_id"]), ("l2", "l3"))
        self.assertIn("semantic reply not inferred", result["voices"]["line_relations"]["basis"])
        cross = source(["[VERSE]", first, "[CHORUS]", second])
        with self.assertRaises(ValueError):
            analyze_form(cross, {"line_relations": [{**link, "response": "l4"}]})
        self.assertEqual(analyze_form(work, {"line_relations": []})["voices"]["line_relations"]["state"], "empty")
        self.assertEqual(analyze_form(work)["voices"]["line_relations"]["state"], "undeclared")

    def test_native_json_couplets_are_source_ground_without_synthetic_marks(self):
        work = source(self.persian(), "fas")
        for i, row in enumerate(work["lines"]):
            row.update(couplet=i // 2 + 1, hemistich=i % 2 + 1)
        result = analyze_form(work)
        self.assertEqual(result["source_marks"], [])
        self.assertEqual([s["native_kind"] for s in result["sections"]], ["couplet", "couplet"])
        self.assertEqual([r["stanza"] for r in result["stanzas"]["lines"]], [0, 0, 1, 1])
        self.assertEqual(result["stanzas"]["source"], "native_couplet")
        self.assertTrue(all(s["function"] is None and s["bars"] is None for s in result["sections"]))

    def test_sanskrit_moras_are_not_relabelled_english_stress(self):
        pada = self.sanskrit()
        result = analyze_form(source([pada], "san"))
        row = result["rhythm"]["prosody"]["lines"][0]
        self.assertEqual(row["unit"], "mora")
        self.assertEqual(row["count"], _san_moras(pada))
        self.assertIn("guru", row["prominence_rule"])
        self.assertIn("NOT stress", row["prominence_rule"])

    def test_narrative_is_declared_grammar_not_semantic_detection(self):
        first, second = self.fin(2)
        work = source(["[VERSE]", first, "[CHORUS]", second])
        result = analyze_form(work, {"narrative": {"source": "reader", "atoms": ["ESTABLISH", "ANCHOR"], "junctions": ["AND_THEN"]}})
        self.assertTrue(result["narrative"]["valid"])
        self.assertEqual(result["narrative"]["semantics"], "unsupported")
        bad = analyze_form(work, {"narrative": {"source": "reader", "atoms": ["TURN", "ANCHOR"], "junctions": ["AND_THEN"]}})
        self.assertFalse(bad["narrative"]["valid"])
        self.assertTrue(any("cannot open" in p for p in bad["narrative"]["problems"]))

    def _setting(self, groups=(2, 2, 3), all_lines=True):
        # Each line is eight syllables in a seven-beat bar (eight over seven).
        first, second = self.fin(2)
        work = source(["[VERSE]", first, second])
        sid = "l1:block"
        declarations = {"setting": {"source": "declared score", "sections": [{"id": sid, "bars": 2,
                        "meter": {"beats": 7, "unit": 8, "groups": list(groups)}}],
                        "lines": [{"line_id": "l2", "section_id": sid, "bar": 1, "beat": 1, "duration": 7}]},
                        "subdivision": {"slots_per_pulse": 2, "source": "declared score"}}
        if all_lines:
            declarations["setting"]["lines"].append({"line_id": "l3", "section_id": sid, "bar": 2, "beat": 1, "duration": 7})
        return work, declarations

    def test_group_order_drives_heads_and_exact_fit_not_source_segmentation(self):
        work, declaration = self._setting()
        a = analyze_form(work, declaration)
        other = copy.deepcopy(declaration)
        other["setting"]["sections"][0]["meter"]["groups"] = [3, 2, 2]
        b = analyze_form(work, other)
        self.assertNotEqual(a["rhythm"]["setting"]["lines"][0]["group_heads"], b["rhythm"]["setting"]["lines"][0]["group_heads"])
        self.assertEqual(a["line_ids"], b["line_ids"])
        self.assertEqual(a["rhythm"]["setting"]["lines"][0]["per_pulse"], {"numerator": 8, "denominator": 7})

    def test_absent_grouping_is_a_refusal_not_an_assumed_group(self):
        work, declaration = self._setting(groups=())
        result = analyze_form(work, declaration)
        row = result["rhythm"]["setting"]["lines"][0]
        self.assertTrue(any(r["code"] == "UNDECLARED_GROUPING" for r in row["refusals"]))

    def test_missing_duration_and_wrong_middle_eight_are_rejected(self):
        work, declaration = self._setting()
        del declaration["setting"]["lines"][0]["duration"]
        with self.assertRaises(InvalidDeclaration):
            analyze_form(work, declaration)
        with self.assertRaises(InvalidDeclaration):
            analyze_form(work, {"form": {"sections": [{"id": "bridge", "line_ids": ["l2", "l3"],
                "name": "middle eight", "function": "middle-eight", "bars": 13, "source": "reader"}]}})

    def test_partial_setting_does_not_claim_a_whole_work_shape(self):
        work, declaration = self._setting(all_lines=False)
        result = analyze_form(work, declaration)
        self.assertEqual(result["rhythm"]["setting"]["unplaced_line_ids"], ["l3"])
        self.assertTrue(all(v is None for v in result["shape"].values()))
        self.assertEqual(result["line_count"], 2)

    def _by_rime(self, rime, n):
        """n sung English lines whose last word ends in the spelling rime
        `rime`, from n different files of the collection."""
        return CL.lines(n, self.tag(), where=lambda l: _english(l) and _rime(CL.words_of(l)[-1]) == rime)

    def _contrast_work(self, verse_one, bridge, verse_two):
        rows = [*verse_one, *bridge, *verse_two]
        ids = [f"l{i + 1}" for i in range(len(rows))]
        groups = (("v1", "verse", ids[0:2]), ("br", "bridge", ids[2:2 + len(bridge)]),
                  ("v2", "verse", ids[2 + len(bridge):]))
        return source(rows, language="eng"), {
            "form": {"sections": [{"id": sid, "line_ids": ls, "function": fn, "name": fn,
                                   "bars": 2, "source": "reader"} for sid, fn, ls in groups]},
            "setting": {"source": "declared score",
                        "sections": [{"id": sid, "bars": 2, "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}
                                     for sid, _, _ in groups],
                        "lines": [{"line_id": l, "section_id": sid, "bar": 2 * g + k + 1, "beat": 1, "duration": 4}
                                  for g, (sid, _, ls) in enumerate(groups) for k, l in enumerate(ls)]},
            "returns": {"rhyme_key": "orthographic"}}

    def _rimes(self, counts):
        """Distinct spelling rimes (`_rime`), one per entry of `counts`, each
        with that many drawn lines ending on it: the candidates are the end
        words' rimes of a seeded draw of lines, taken in draw order. -> the
        rimes and, for each, its lines."""
        rimes, drawn = [], []
        for line in CL.lines(60, self.tag() + "/rimes", where=_english):
            key = _rime(CL.words_of(line)[-1])
            if key in rimes:
                continue
            try:
                got = self._by_rime(key, counts[len(rimes)])
            except CL.PoolTooSmall:
                continue
            rimes.append(key)
            drawn.append(got)
            if len(rimes) == len(counts):
                return rimes, drawn
        raise AssertionError(f"PREMISE: fewer than {len(counts)} drawable spelling rimes "
                             f"(LYRIC_DRAW_SEED={CL.seed()})")

    def test_bridge_contrast_carries_its_rhyme_coverage(self):
        # #676: the Library's form output reports the rhyme channel with its
        # coverage, and a shared key stays the "does not separate" witness.
        # Four different spelling rimes are drawn (`_rime`, the rule written
        # above): the verses end on the first two, the bridge on the other
        # two (apart) or on the first and the third (sharing the first); the
        # words come from the lines, in line order. Each key list is in
        # sorted order, as the inventory lists them.
        (v1, v2, b1, b2), (one, two, three, four) = self._rimes((3, 2, 2, 1))
        end = lambda line: CL.words_of(line)[-1]
        verse_one, verse_two = one[:2], two
        rhyme = analyze_form(*self._contrast_work(verse_one, [three[0], four[0]], verse_two))
        self.assertEqual(rhyme["bridge_contrast"]["rhyme_inventory"],
                         {"bridge": sorted([b1, b2]), "against": sorted([v1, v2]), "shared": [],
                          "coverage": "complete", "unread": 0, "separates": True})
        shared = analyze_form(*self._contrast_work(verse_one, [one[2], three[1]], verse_two))
        # The shared key also comes with its words (#676 follow-up): the
        # bridge's one word on that rime; the verses' words on it.
        self.assertEqual(shared["bridge_contrast"]["rhyme_inventory"],
                         {"bridge": sorted([v1, b1]), "against": sorted([v1, v2]), "shared": [v1],
                          "shared_words": [{"key": v1, "bridge": [end(one[2])],
                                            "against": list(dict.fromkeys(end(l) for l in verse_one))}],
                          "coverage": "complete", "unread": 0, "separates": False})
        self.assertFalse([r for r in shared["refusals"] if r["code"] == "CHANNEL_NOT_MEASURED"])

    def test_unavailable_language_features_remain_null(self):
        line, = self.fin(1)
        result = analyze_language(source([line]))
        self.assertTrue(all(v["value"] is None and v["coverage"] == "refused" for v in result["features"].values()))
        self.assertEqual(result["availability"], "unsupported")
        json.dumps(result, allow_nan=False)

    def test_beatgrid_decodes_full_reading_units_exactly_and_preserves_empty(self):
        first, second = self.fin(2)
        work = source(["[VERSE]", first, "", second])
        declaration = {"source": "printed score", "derived_from": "notation",
                       "meter": {"beats": 7, "unit": 8, "groups": [2, 2, 3]},
                       "positions": [{"line_id": "l4", "unit": 1, "pulse": "1/3"}]}
        grid = decode_beatgrid(work, declaration)
        self.assertEqual(grid.at((1, 0)), Fraction(1, 3))
        self.assertTrue(grid.measured)
        self.assertEqual(decode_beatgrid(work, {**declaration, "positions": []}).positions, {})
        self.assertIsNone(decode_beatgrid(work, None))
        with self.assertRaises(InvalidDeclaration):
            decode_beatgrid(work, {**declaration, "positions": declaration["positions"] * 2})
        with self.assertRaises(InvalidDeclaration):
            decode_beatgrid(work, {**declaration, "positions": [{"line_id": "l1", "unit": 1, "pulse": 0}]})

    def test_complete_and_partial_beatgrids_change_only_the_supported_question(self):
        work, declaration = self._setting()
        declaration["beatgrid"] = {"source": "printed score", "derived_from": "notation",
                                  "meter": {"beats": 7, "unit": 8, "groups": [2, 2, 3]},
                                  "positions": [{"line_id": lid, "unit": u + 1, "pulse": str(Fraction(start * 7) + Fraction(u, 2))}
                                                for start, lid in enumerate(("l2", "l3")) for u in range(8)]}
        full = analyze_form(work, declaration)["rhythm"]["setting"]
        for row in full["lines"]:
            self.assertFalse(any(r["code"] in ("NO_SETTING", "BEATGRID_INCOMPLETE") for r in row["refusals"]))
        declaration["beatgrid"]["positions"] = declaration["beatgrid"]["positions"][:1]
        partial = analyze_form(work, declaration)["rhythm"]["setting"]
        self.assertTrue(all(any(r["code"] == "BEATGRID_INCOMPLETE" for r in row["refusals"]) for row in partial["lines"]))
        declaration["beatgrid"]["positions"] = [{"line_id": "l2", "unit": 9, "pulse": 0}]
        with self.assertRaises(InvalidDeclaration):
            analyze_form(work, declaration)

    def test_complexity_and_tempo_keep_exact_values_and_unknown_rubato(self):
        work, declaration = self._setting()
        declaration["setting"]["sections"][0]["metric_complexity"] = [
            {"kind": "tuplet", "count": 3, "normal": 2, "note_pulses": 1},
            {"kind": "rubato", "span": 7, "anchors": []}]
        declaration["setting"]["tempo"] = {"bpm": 120, "beat_value": "1/4", "source": "printed score"}
        declaration["setting"]["tempo_changes"] = [{"at": "7/8", "bpm": 60, "beat_value": "1/4", "source": "printed score"}]
        setting = analyze_form(work, declaration)["rhythm"]["setting"]
        events = setting["sections"][0]["metric_complexity"]["events"]
        self.assertEqual(events[0]["result"]["note_duration"], {"numerator": 2, "denominator": 3})
        self.assertIsNone(events[1]["result"]["performed_span"])
        self.assertEqual(events[1]["result"]["timing"], "unknown")
        self.assertEqual([r["seconds"] for r in setting["lines"]],
                         [{"numerator": 7, "denominator": 4}, {"numerator": 7, "denominator": 2}])

    def test_contradictory_timing_does_not_erase_the_fit_findings(self):
        work, declaration = self._setting()
        declaration["setting"]["tempo"] = {"bpm": 120, "beat_value": "1/4", "source": "printed score"}
        declaration["setting"]["lines"][1]["duration"] = 14
        row = analyze_form(work, declaration)["rhythm"]["setting"]["lines"][1]
        self.assertFalse(row["satisfiable"])
        self.assertTrue(any(f["code"] == "OVERRUNS_SECTION" for f in row["findings"]))
        self.assertEqual(row["seconds"]["code"], "DECLARED_TIMING_UNREAD")
        self.assertIsNone(row["seconds"]["value"])

    def test_missing_dictionary_is_a_refusal_and_spelling_diversity_still_runs(self):
        from lyric_harness import LexicalAssetUnavailable
        lines = self.english(2)
        work = source(lines, "eng")
        tokens = [w for l in lines for w in CL.words_of(l)]
        with patch("lyric_harness.Lexicon", side_effect=LexicalAssetUnavailable("dictionary unavailable")), \
                patch("quality.sentencehood.report", return_value={"available": False, "findings": [], "stacked": [], "fraction": 0.0, "why": "tagger unavailable"}):
            result = analyze_language(work)
        self.assertEqual(result["features"]["mattr"]["coverage"], "answered")
        self.assertEqual(result["features"]["mattr"]["value"], len(set(tokens)) / len(tokens))
        self.assertTrue(all(v["value"] is None for k, v in result["features"].items() if k != "mattr"))
        self.assertIsNone(result["sentencehood"]["fraction"])
        self.assertEqual(result["sentencehood"]["coverage"], "refused")
        json.dumps(result, allow_nan=False)

    def test_readability_coordinates_preserve_line_ids_and_parenthetical_text(self):
        from library.form import _report_coordinates
        head, tail, other = self.english(3)
        aside, = self.words(1)
        line = f"{head} ({aside}) {tail}"
        work = source(["[VERSE]", line, other], "eng")
        result = _report_coordinates({"records": [{"line": 1, "final_token": CL.words_of(line)[-1]}],
                                      "findings": [{"locations": [2]}], "lines_countable": 0,
                                      "rate_unreadable_final": 0.0}, work["lines"][1:])
        self.assertEqual(result["records"][0]["line_id"], "l2")
        self.assertEqual(result["findings"][0]["line_ids"], ["l3"])
        self.assertEqual(result["records"][0]["source_ranges"][0]["codepoint_range"], work["lines"][1]["source_cp_range"])
        self.assertIsNone(result["rate_unreadable_final"])

    def test_hook_confinement_is_unknown_for_an_undeclared_occurrence(self):
        line, = self.english(1)
        work = source([line, "[CHORUS]", line, "[CHORUS]", line], "eng", title=line)
        hook = analyze_form(work, {"hooks": [{"text": line, "source": "reader"}]})["hooks"]["hooks"][0]
        self.assertTrue(hook["recurs"])
        self.assertTrue(hook["title_in_hook"])
        self.assertEqual(hook["placement_coverage"], "refused")
        self.assertEqual(hook["placement_refusals"][0]["code"], "HOOK_PLACEMENT_PARTLY_UNDECLARED")
        self.assertFalse(any(f["code"] == "HOOK_CONFINED" for f in hook["findings"]))

    def test_duplicate_declared_section_ids_refuse_instead_of_losing_lines(self):
        one, two = self.words(2)
        work = source([one, two], "eng")
        declaration = {"form": {"sections": [
            {"id": "verse", "function": "verse", "line_ids": ["l1"], "source": "reader"},
            {"id": "verse", "function": "verse", "line_ids": ["l2"], "source": "reader"},
        ]}}
        with self.assertRaisesRegex(InvalidDeclaration, "declared section IDs must be unique"):
            analyze_form(work, declaration)
        # The worker-facing traversal must refuse the same declaration.
        from library.test_analysis import complete
        work["text"] = f"{one}\n{two}"
        with self.assertRaisesRegex(InvalidDeclaration, "declared section IDs must be unique"):
            complete(work, declaration, schemas=[], layers=["form"])

    def test_setting_bar_matches_however_the_number_is_written(self):
        # `G.song_from_blueprint` fits `int(bar)`; the line lookup keyed the
        # raw declared value, so a bar written "2" raised KeyError.
        first, second = self.fin(2)
        work = source(["[VERSE]", first, second])
        lines = [{"line_id": "l2", "section_id": "l1:block", "bar": 1, "beat": 1, "duration": 7},
                 {"line_id": "l3", "section_id": "l1:block", "bar": 2, "beat": 1, "duration": 7}]
        sections = [{"id": "l1:block", "bars": 4, "meter": {"beats": 7, "unit": 8, "groups": [2, 2, 3]}}]
        plain = analyze_form(work, {"setting": {"source": "s", "sections": sections, "lines": lines}})
        written = copy.deepcopy(lines)
        written[1]["bar"] = "2"
        as_text = analyze_form(work, {"setting": {"source": "s", "sections": sections, "lines": written}})
        self.assertEqual(as_text["rhythm"]["setting"], plain["rhythm"]["setting"])

    def test_empty_lines_array_reads_the_same_rows_as_the_session(self):
        # `analysis._source_lines` falls back to the text when `lines` is
        # empty; the form layer read the same source as having no lines.
        from library.test_analysis import complete
        first, second = self.fin(2)
        work = {"reading_unit_id": "unit", "reading_revision": "r", "language": "fin",
                "text": f"{first}\n{second}\n", "lines": []}
        absent = dict(work)
        del absent["lines"]
        self.assertEqual(analyze_form(work)["line_count"], analyze_form(absent)["line_count"])
        self.assertEqual(analyze_form(work)["line_count"], 2)
        _, records, _ = complete(work, layers=["form"])
        self.assertEqual(sum(r["kind"] == "line" for r in records), analyze_form(work)["line_count"])

    def test_malformed_declarations_refuse_as_invalid_declarations(self):
        # Each of these crashed with TypeError, which the worker reports as a
        # bare READER_ERROR instead of the caller's own mistake.
        first, second = self.fin(2)
        work = source(["[VERSE]", first, second])
        bad = [
            {"form": {"sections": [{"id": "x", "source": "s", "line_ids": [["l2"]]}]}},
            {"line_relations": [{"source": "s", "call": ["l2"], "response": "l3"}]},
            {"beatgrid": {"source": "s", "derived_from": "score", "positions": [],
                          "meter": {"beats": 7, "unit": 8, "groups": 5}}},
        ]
        for case, declaration in enumerate(bad):
            with self.subTest(case=case, seed=CL.seed()), self.assertRaises(InvalidDeclaration):
                analyze_form(work, declaration)
        with self.assertRaises(InvalidDeclaration):
            analyze_form({"lines": [{"id": ["a"], "text": "x"}]})

    def test_refusal_message_carries_the_code_the_worker_reads(self):
        # mcp/worker.py takes a reader refusal's code from the message prefix.
        with self.assertRaises(InvalidDeclaration) as raised:
            analyze_form(source(self.words(1), "eng"), {"setting": {"source": "s", "sections": 5, "lines": []}})
        self.assertTrue(str(raised.exception).startswith("INVALID_DECLARATION: "))
        self.assertEqual(str(InvalidDeclaration("INVALID_DECLARATION: x")), "INVALID_DECLARATION: x")

    def test_reader_declared_voice_keeps_source_voices_separate(self):
        line, = self.fin(1)
        work = source(["[PART: narrator]", "[VERSE]", line])
        result = analyze_form(work, {"form": {"sections": [{"id": "l2:block", "function": "verse",
            "line_ids": ["l3"], "source": "reader", "voice": "answering singer"}]}})
        self.assertEqual(result["voices"]["source_voices"][0]["label"], "narrator")
        self.assertEqual(result["voices"]["declared_voices"][0]["label"], "answering singer")

    def test_return_slots_use_declared_geometry_without_claiming_melody(self):
        line, = self.fin(1)
        work = source(["[CHORUS]", line, "[CHORUS]", line])
        declaration = {"setting": {"source": "printed score", "sections": [
            {"id": "l1:block", "bars": 1, "meter": {"beats": 7, "unit": 8, "groups": [2, 2, 3]}},
            {"id": "l3:block", "bars": 1, "meter": {"beats": 7, "unit": 8, "groups": [2, 2, 3]}}],
            "lines": [{"line_id": "l2", "section_id": "l1:block", "bar": 1, "beat": 1, "duration": 7},
                      {"line_id": "l4", "section_id": "l3:block", "bar": 2, "beat": 1, "duration": 7}]}}
        same = analyze_form(work, declaration)["returns"]["pairs"][0]["comparison"]
        self.assertTrue(same["tune_slot_preserved"])
        self.assertIsNone(same["rhyme_scheme_preserved"])
        declaration["setting"]["lines"][1].update(beat=2, duration=6)
        changed = analyze_form(work, declaration)["returns"]["pairs"][0]["comparison"]
        self.assertFalse(changed["tune_slot_preserved"])
        del declaration["setting"]["lines"][1]
        partial = analyze_form(work, declaration)["returns"]["pairs"][0]["comparison"]
        self.assertIsNone(partial["tune_slot_preserved"])

    def test_printed_pointer_resolves_only_to_evidenced_full_source_block(self):
        first, second, other = self.english(3)
        work = source(["[CHORUS]", first, second, "[VERSE]", other,
                       "[CHORUS]", f"{first}, &c."], "eng")
        result = analyze_form(work)["returns"]["pairs"][0]["comparison"]
        self.assertEqual(result["kind"], "VERBATIM")
        self.assertEqual(result["again_effective_line_ids"], ["l2", "l3"])
        self.assertEqual(result["source_stub_resolutions"][0]["printed_line_id"], "l7")
        self.assertEqual(result["source_stub_resolutions"][0]["target_section_id"], "l1:block")
        self.assertIsNone(result["tune_slot_preserved"])
        missing = source(["[CHORUS]", f"{first}, &c.", "[CHORUS]", f"{first}, &c."], "eng")
        unresolved = analyze_form(missing)["returns"]["pairs"][0]["comparison"]
        self.assertEqual(unresolved["kind"], "STUB")
        self.assertIsNone(unresolved["line_distance"])
        self.assertEqual(unresolved["source_stub_resolutions"], [])

    def test_declared_native_profile_is_shared_by_prosody_not_silently_reset(self):
        result = analyze_form(source(self.chinese(2), "ltc"), {"phonology": {
            "standard": "qieyun", "variants": False, "overlap": "settled"}})
        profile = result["rhythm"]["prosody"]["phonology"]
        self.assertEqual(profile["standard"], "qieyun")
        self.assertFalse(profile["variant_map"])
        self.assertEqual(profile["overlap"], "settled")
        readable = CL.filter_from(words="2-4", letters=True, is_readable=True)
        head, tail = self.english(2, where=lambda l: _english(l) and readable(l))
        aside, = self.words(1)
        # An aside in parentheses counts its syllables: the words of the line
        # are read by the dictionary's first reading, the setting declared.
        text = f"{head} ({aside}) {tail}"
        english = analyze_form(source([text], "eng"), {"phonology": {"readings": "first"}})
        self.assertEqual(english["rhythm"]["prosody"]["phonology"]["readings"], "first")
        self.assertEqual(english["rhythm"]["prosody"]["lines"][0]["count"], CL.syllables(text))
        with self.assertRaises(InvalidDeclaration):
            analyze_form(source(self.fin(1)), {"phonology": {"readings": "first"}})

    def test_empty_source_blocks_keep_occurrence_order_and_bad_inputs_are_rejected(self):
        first, second = self.fin(2)
        work = source(["[VERSE]", first, "[PART: answer]", "[CHORUS]", second])
        result = analyze_form(work)
        self.assertEqual([s["id"] for s in result["sections"]], ["l1:block", "l3:block", "l4:block"])
        self.assertEqual(len(result["returns"]["kinds"]), 16)
        with self.assertRaises(InvalidDeclaration):
            analyze_form(work, [])
        with self.assertRaises(InvalidDeclaration):
            analyze_form(work, {"form": {"sections": {}}})
        with self.assertRaises(InvalidDeclaration):
            analyze_form(work, {"hooks": [{"text": 3, "source": "reader"}]})

    def test_fallback_line_ids_and_unicode_ranges_match_complete_stream_coordinates(self):
        head, tail = self.fin(2)
        first_text = "😀 " + head
        result = analyze_form({"reading_unit_id": "fallback", "language": "fin",
                               "text": first_text + "\r\n" + tail + "\r\n"})
        self.assertEqual(result["line_ids"], ["line:0", "line:1"])
        first, second = result["rhythm"]["prosody"]["lines"]
        # The emoji is one code point and two UTF-16 units; the line break is two of each.
        start = len(first_text) + 2
        self.assertEqual(first["source_ranges"][0]["codepoint_range"], [0, len(first_text)])
        self.assertEqual(first["source_ranges"][0]["utf16_range"], [0, len(first_text) + 1])
        self.assertEqual(second["source_ranges"][0]["codepoint_range"], [start, start + len(tail)])
        self.assertEqual(second["source_ranges"][0]["utf16_range"], [start + 1, start + 1 + len(tail)])

    def test_form_uses_authoritative_normalized_slice_with_coarse_source_projection(self):
        line, = self.fin(1)
        raw = "x" * 21     # raw typography the reader must not read
        work = {"reading_unit_id": "normalization", "language": "fin", "normalized_text": line,
                "lines": [{"id": "source-row", "kind": "lyric", "text": raw,
                           "source_text": raw, "normalized_cp_range": [0, len(line)],
                           "source_ranges": [{"codepoint_range": [50, 71], "utf16_range": [50, 71], "precision": "row"}]}]}
        result = analyze_form(work)
        read = result["rhythm"]["prosody"]["lines"][0]
        self.assertEqual(read["text"], line)
        self.assertEqual(read["count"], _fin_syllables(line))
        self.assertEqual(read["source_ranges"][0]["precision"], "row")

    def test_missing_native_resource_does_not_claim_the_language_engine_is_missing(self):
        work = source(self.chinese(2), "ltc")
        with patch("quality.fit.read_line", side_effect=FileNotFoundError("native table is not staged")):
            result = analyze_form(work)
        prosody = result["rhythm"]["prosody"]
        self.assertEqual(prosody["availability"], "available")
        self.assertEqual(prosody["coverage"], "refused")
        self.assertEqual(prosody["code"], "LEXICAL_ASSET_MISSING")
        self.assertEqual([r["count"] for r in prosody["lines"]], [None, None])

    def test_capacity_growth_pauses_whole_prosody_without_a_partial_answer(self):
        from quality import fit as F
        line, = self.fin(1)
        work = source([line] * 600)
        original = copy.deepcopy(work)
        native_read = F.read_line
        reads = []

        def tracked_read(*args, **kwargs):
            reads.append(1)
            return native_read(*args, **kwargs)

        with patch.dict(os.environ, {"LIBRARY_READER_MAX_RSS_MIB": "1"}):
            with patch("library.analysis._reader_rss_bytes", side_effect=lambda: len(reads) * 8192):
                with patch("quality.fit.read_line", side_effect=tracked_read):
                    with self.assertRaisesRegex(ValueError, "RESOURCE_LIMIT: native prosody preparation"):
                        analyze_form(work)
        self.assertGreater(len(reads), 0)
        self.assertLess(len(reads), len(work["lines"]))
        self.assertEqual(work, original)
    def test_a_line_ending_names_only_its_printed_end_word(self):
        # FIX PASS r16 (the owner's decision 5 of 4 Dec, #665; 3PO on #1073):
        # sung parentheses that close a line are an ad-lib, not its ending,
        # and a printed end word that is no token -- here a character drawn
        # from a Chinese line -- is an ending nobody names or binds, never
        # the token before it. Every consumer agrees: the language record's
        # line endings, the return key's declared end-word binding,
        # `line_anchors` and the relation stream.
        import lyric_harness as LH
        import quality.relations as RL
        from library.form import _return_key
        from quality.phonology.eng import English
        a, adlib = self.english(2)
        # The end word, its token number and the ad-lib's word, by plain
        # spelling: the drawn lines are plain (`_english`: words split by
        # spaces, no apostrophe or hyphen, ending on a letter), so a line's
        # last word is its last space-separated piece with edge punctuation
        # stripped, as printed, and its token number counts the pieces that
        # hold a letter.
        pieces = [w.strip(".,;:!?\"") for w in a.split()]
        pieces = [w for w in pieces if any(c.isalpha() for c in w)]
        last, k = pieces[-1], len(pieces) - 1
        # The mark: the first character of the drawn Chinese line that the
        # v2 reader's token pattern cannot keep -- read from the program: a
        # kept token holds a `LH.LATIN_SCRIPT` letter or a numeral
        # (`LH._is_numeral`, Unicode category N) -- and is not white space.
        line = self.chinese(4)[0]
        marks = [c for c in line if c.strip() and not LH.LATIN_SCRIPT.match(c)
                 and not LH._is_numeral(c)]
        if not marks:
            raise AssertionError(f"PREMISE: the drawn line {line!r} holds no character outside "
                                 f"the reader's token pattern (LYRIC_DRAW_SEED={CL.seed()})")
        mark = marks[0]
        lex = LH.Lexicon(strip_parens=False)
        tail = adlib.split()[-1].strip(".,;:!?\"")
        cases = {f"{a} ({tail})": last, f"({a})": last,             # named
                 f"{a} {mark} ({tail})": None, f"{a} {mark}": None}  # not
        result = analyze_language(source(list(cases), "eng"))
        self.assertEqual([e["word"] for e in result["line_endings"]], list(cases.values()))
        # The base line's own end word: every case keeps the base line's
        # tokens in front, so its index is the same in each (3PO: not
        # `.index(last)`, which finds an earlier repeat of the word).
        # The declared phones are a drawn word's raw dictionary reading.
        spoken = CL.draw_words(1, self.tag() + "/phones", where=lambda w: w in CL.cmudict() and any(
            p.endswith("1") for p in CL.cmudict()[w]))[0]["word"]
        phones = list(CL.cmudict()[spoken])
        for text, want in cases.items():
            decl = {"returns": {"rhyme_key": "cmudict"}, "pronunciations": [{
                "line": text, "token": k + 1, "word": last, "phones": phones,
                "basis": "declared", "source": "test: end-word binding"}]}
            key = _return_key(decl, English(lexicon=lex), "eng", [{"text": text}])
            self.assertEqual(key(last) is not None, want is not None, text)
            self.assertEqual(LH.line_anchors(lex, text)[0] != [], want is not None, text)
            st = RL.build_stream([text], English(lexicon=lex))
            finals = {u.token_text for u in st.units if u.line_final}
            if want is None:
                self.assertNotIn(last, finals, text)
            else:
                self.assertEqual(finals, {last}, text)


class RepeatedGeometryRegression(unittest.TestCase):
    # The line texts are generated non-words: `uncovered_bar_findings` reads
    # placement, never words.
    def texts(self, n):
        return [CL.nonword(f"test_form/{self._testMethodName}/{i}") for i in range(n)]

    def test_uncovered_bars_is_keyed_by_occurrence_not_repeated_name(self):
        cycle = Cycle(4, 4, (2, 2))
        a = Placement(cycle, bar=1, beat=1, duration=4, section="chorus", section_start_bar=1, section_bars=2)
        b = Placement(cycle, bar=3, beat=1, duration=8, section="chorus", section_start_bar=3, section_bars=3)
        one, two = self.texts(2)
        fits = [LineFit(LineUnits(one), a), LineFit(LineUnits(two), b)]
        sections = [{"name": "chorus", "cycle": cycle, "bars": 2, "start_bar": 1},
                    {"name": "chorus", "cycle": cycle, "bars": 3, "start_bar": 3}]
        findings = uncovered_bar_findings(fits, sections)
        self.assertEqual(len(findings), 2)
        self.assertIn("1 of 2", findings[0].message)
        self.assertTrue(findings[0].message.endswith(": 2"))
        self.assertIn("1 of 3", findings[1].message)
        self.assertTrue(findings[1].message.endswith(": 5"))
        self.assertTrue(all("1 line(s)" in f.evidence and f.satisfiable for f in findings))

    def test_empty_first_occurrence_is_not_filled_by_later_same_name(self):
        cycle = Cycle(4, 4, (2, 2))
        placement = Placement(cycle, bar=3, beat=1, duration=8, section="chorus", section_start_bar=3, section_bars=2)
        sections = [{"name": "chorus", "cycle": cycle, "bars": 2, "start_bar": 1},
                    {"name": "chorus", "cycle": cycle, "bars": 2, "start_bar": 3}]
        text, = self.texts(1)
        findings = uncovered_bar_findings([LineFit(LineUnits(text), placement)], sections)
        self.assertEqual(len(findings), 1)
        self.assertIn("0 line(s)", findings[0].evidence)
        self.assertTrue(findings[0].message.endswith(": 1, 2"))


if __name__ == "__main__":
    unittest.main()
