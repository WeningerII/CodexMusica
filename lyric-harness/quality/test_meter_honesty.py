#!/usr/bin/env python3
"""Regressions for the `meter` verb's honest output (#677 b1).

What `check_meter` compares, and how far. Every line and word below is drawn
by seed from the song collection (`LYRIC_DRAW_SEED`), and every expectation
is read off how the test built its line, the staged `cmudict.dict` (all of a
word's readings, parsed here), the declared weak-word sets, the reviewed
supplement table read with csv, or the word's spelling -- never off this
module's output. The legacy keys keep their values; the new keys say what
those values are worth.

The four published lines #677 froze (C1, C2, C3, V1) are rebuilt as drawn
lines that hold the same premises (#1085); each test says which it stands
for.

Run: python3 -m unittest quality.test_meter_honesty
"""

import copy
import csv
import functools
import inspect
import os
import random
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lyric_harness as lh                                # noqa: E402
from quality import pronunciation as P                    # noqa: E402

from quality import corpus_lines as CL                    # noqa: E402
from quality.fixtures.drawn_blueprints import meter_words  # noqa: E402

IAMBIC5 = "./" * 5
TROCHAIC4 = "/." * 4
HEXAMETER = "/.." * 5 + "/."
IAMBIC4 = "./" * 4

#: The declared weak-word sets (scheme v2): a word in them is demoted.
WEAK = lh.WEAK_ALWAYS_V2 | lh.WEAK_NONFINAL_V2
#: Final phones the plural rule answers with an extra syllable.
SIBILANT = {"S", "Z", "SH", "ZH", "CH", "JH"}
#: Short vowels. No accent reading rewrites one: measured 2026-12-10, none
#: of the collection's one-syllable words with such a vowel and no R gains a
#: second reading, so such a word's rime is the dictionary's.
SHORT_VOWELS = {"AE", "AH", "EH", "IH", "UH"}


@functools.lru_cache(maxsize=1)
def readings():
    """-> {word: [phones, ...]}, every reading of every word in the staged
    `cmudict.dict`, in the file's order (`CL.cmudict` keeps the first)."""
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                           []).append(tuple(parts[1:]))
    return out


def digits(phones):
    return "".join(p[-1] for p in phones if p[-1].isdigit())


def first(word):
    """-> the stress digits of the word's first dictionary reading."""
    return digits(readings()[word][0])


def mask(stress):
    """Stress digits as the comparison reads them: 0 weak, 1 and 2 strong."""
    return "".join("." if d == "0" else "/" for d in stress)


def plain(word):
    """Letters only, and not a declared weak word."""
    return word.isalpha() and word not in WEAK


def one_reading(word):
    return len(readings().get(word, ())) == 1


def words(n, tag, premise):
    """-> n different words that end lines in the collection and hold
    `premise`, drawn by seed; a pool too small fails by name."""
    try:
        return [row["word"] for row in CL.draw_words(
            n, tag, where=lambda w: w in readings() and premise(w))]
    except CL.PoolTooSmall as exc:
        raise AssertionError(f"PREMISE: {exc}") from None


def word(tag, premise):
    return words(1, tag, premise)[0]


def word_in_a_line(tag, premise):
    """-> the first word holding `premise` in a line drawn by seed from the
    collection, for a premise no line-ending word can meet."""
    try:
        line, = CL.lines(1, tag, where=lambda text: any(
            premise(w) for w in CL.words_of(text)))
    except CL.PoolTooSmall as exc:
        raise AssertionError(f"PREMISE: {exc}") from None
    return next(w for w in CL.words_of(line) if premise(w))


def stressed_weak(tag):
    """A word the declared sets weaken mid-phrase, whose one dictionary
    reading is stressed, so demotion changes it."""
    return word(tag, lambda w: w.isalpha() and w in lh.WEAK_NONFINAL_V2
                and one_reading(w) and first(w) == "1")


def always_weak(tag):
    """A word the declared sets weaken everywhere, every reading of it one
    syllable and the first stressed, so demotion changes it."""
    return word(tag, lambda w: w.isalpha() and w in lh.WEAK_ALWAYS_V2
                and all(len(digits(p)) == 1 for p in readings()[w])
                and first(w) == "1")


def plural_base(tag, stress):
    """A word read `stress` whose plural the dictionary lacks and whose
    plural adds no syllable, so the plural rule reads it."""
    return word(tag, lambda w: plain(w) and one_reading(w)
                and first(w) == stress and not w.endswith("s")
                and w + "s" not in readings() and w + "'s" not in readings()
                and readings()[w][0][-1] not in SIBILANT)


def short_monosyllables(n, tag):
    """n one-syllable words with one reading, a short vowel and no R, whose
    rimes differ pairwise. -> [(word, rime), ...]."""
    out = []
    for k in range(n):
        taken = {r for _, r in out}
        w = word(f"{tag}/{k}", lambda w: plain(w) and one_reading(w)
                 and len(first(w)) == 1 and "R" not in readings()[w][0]
                 and rime(w).split()[0] in SHORT_VOWELS
                 and rime(w) not in taken)
        out.append((w, rime(w)))
    return out


def rime(word):
    """-> a one-syllable word's vowel (stress mark dropped) and what follows
    it, from its first dictionary reading."""
    phones = readings()[word][0]
    at = next(i for i, p in enumerate(phones) if p[-1].isdigit())
    return " ".join([phones[at][:-1], *phones[at + 1:]])


def by_token(entry):
    return {w["token"]: w for w in entry.get("words") or ()}


def unread_stop_line():
    """#677's C1 premise, drawn and printed as a line is: a word weak
    everywhere, a stressed word, a word weak mid-phrase, a stressed word,
    a word no dictionary reads, then a trochee. The weak words' first
    readings are stressed. Read: 0 1 0 1 | 10, six syllables `././/.`, of
    which the first four align with iambic pentameter. -> (line, the two
    demoted words as printed, the unread word)."""
    a = always_weak("meter/c1-always").capitalize()
    n = stressed_weak("meter/c1-nonfinal")
    m1, m2 = meter_words(2, "1", "meter/c1-stressed")
    u = CL.nonword("meter/c1-unread")
    t, = meter_words(1, "10", "meter/c1-trochee")
    return f"{a} {m1} {n} {m2} {u} {t},", {a, n}, u


def demoted_on_a_weak_slot_line():
    """#677's C2 premise, drawn and printed as a line is: a stressed word, a
    stressed weak word, three trochees. Read: 1 0 10 10 10, trochaic
    tetrameter exactly."""
    m, = meter_words(1, "1", "meter/c2-stressed")
    f = stressed_weak("meter/c2-weak")
    trochees = meter_words(3, "10", "meter/c2-trochees")
    return " ".join([m.capitalize(), f, *trochees]) + ",", f


def first_slot_miss_line():
    """#677's C3 premise, drawn and printed as a line is (its first word in
    capitals, a sentence ending mid-line): a stressed weak word, a trochee,
    four dactyls, and the plural of a word read 2 1 that the dictionary
    lacks. Read: 0 10 100x4 21, seventeen syllables; only the first strong
    slot misses, and the merged secondary stress fills the last one."""
    f = stressed_weak("meter/c3-weak")
    t, = meter_words(1, "10", "meter/c3-trochee")
    d1, d2, d3, d4 = meter_words(4, "100", "meter/c3-dactyls")
    b = plural_base("meter/c3-plural", "21")
    return f"{f.upper()} {t} {d1} {d2}. {d3.capitalize()} {d4} {b}s,", b


class MeterHonesty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lex = lh.Lexicon()

    def one(self, line, template, lex=None):
        return lh.check_meter(lex or self.lex, [line], template)[0]

    # -- the four #677 lines' premises, drawn -------------------------------

    def test_alignment_stops_at_the_unread_word(self):
        line, demoted_words, unread = unread_stop_line()
        e = self.one(line, IAMBIC5)
        # Legacy values unchanged: six syllables read of ten, and the
        # legacy number still counts the shifted stream -- two of its five
        # strong slots hold a stress (the two stressed words; the third
        # holds the trochee's weak syllable).
        self.assertEqual((e["syllables"], e["stress"], e["syllable_match"],
                          e["strong_position_agreement"], e["oov"]),
                         (6, "././/.", False, 0.4, [unread]))
        # Honest values: token 5 has no reading; the comparison is valid
        # through token 4, four syllables, where the two strong slots it
        # reaches both match. Five strong slots in the template.
        self.assertEqual(by_token(e)[5]["source"], "unknown")
        self.assertEqual(e.get("syllable_count"), "lower_bound")
        self.assertEqual(e.get("alignment"), {"valid_through_token": 4,
                                          "valid_syllables": 4})
        self.assertEqual(e.get("strong_slots"),
                         {"total": 5, "compared": 2, "matched": 2})
        self.assertTrue((e.get("strong_position_agreement_basis") or "")
                        .startswith("misaligned after token 4"))
        # Demotion is disclosed per word, never applied silently.
        demoted = {w["word"] for w in e.get("words") or () if w["demoted"]}
        self.assertEqual(demoted, demoted_words)

    def test_weak_slot_demotion_does_not_move_strong_agreement(self):
        line, weak = demoted_on_a_weak_slot_line()
        e = self.one(line, TROCHAIC4)
        self.assertEqual((e["stress"], e["syllable_match"],
                          e["strong_position_agreement"]),
                         ("/./././.", True, 1.0))
        self.assertEqual(e.get("strong_slots"),
                         {"total": 4, "compared": 4, "matched": 4})
        w = by_token(e)[2]
        # Lexical 1, post-demotion 0, at position 2: a weak slot the
        # comparison never reads.
        self.assertEqual((w["word"], w["lexical"], w["stream"], w["demoted"]),
                         (weak, "1", "0", True))
        self.assertEqual(e.get("basis", {}).get("weak_positions", ""), "not_checked")

    def test_only_the_first_strong_slot_misses_and_a_plural_is_a_rule(self):
        line, base = first_slot_miss_line()
        e = self.one(line, HEXAMETER)
        self.assertEqual((e["stress"], e["syllable_match"],
                          e["strong_position_agreement"]),
                         ("./." + "/.." * 4 + "//", True, 0.83))
        self.assertEqual(e.get("strong_slots"),
                         {"total": 6, "compared": 6, "matched": 5})
        plural = by_token(e)[7]
        self.assertEqual(plural["source"], "rule")
        self.assertEqual(plural["detail"], {"rule": "plural", "from": base})
        # Secondary stress is kept in the lexical record; the comparison
        # merges it, so it fills strong slot 16 (position 17, the primary
        # stress, is a weak slot, unchecked).
        self.assertEqual(plural["lexical"], "21")
        self.assertEqual(e["stress"][15:], "//")
        self.assertEqual(HEXAMETER[15:], "/.")

    def test_a_stressed_word_outside_the_weak_sets_keeps_its_stress(self):
        # #677's V1 premise, drawn and printed as a line is: two stressed
        # words outside the declared weak sets, an iamb, a trochee, and the
        # plural of an iamb the dictionary lacks. Read: 1 1 01 10 01, so
        # `//.//../` against iambic tetrameter: strong slots 2, 4 and 8
        # match, 6 does not.
        m1, m2 = meter_words(2, "1", "meter/v1-stressed")
        m1 = m1.capitalize()
        i, = meter_words(1, "01", "meter/v1-iamb")
        t, = meter_words(1, "10", "meter/v1-trochee")
        b = plural_base("meter/v1-plural", "01")
        e = self.one(f"{m1} {m2} {i} {t} {b}s,", IAMBIC4)
        self.assertEqual((e["stress"], e["strong_position_agreement"]),
                         ("//.//../", 0.75))
        self.assertEqual(e.get("strong_slots"),
                         {"total": 4, "compared": 4, "matched": 3})
        rows = by_token(e)
        for k, w in ((1, m1), (2, m2)):
            self.assertEqual((rows.get(k, {}).get("word"), rows.get(k, {}).get("stream"),
                              rows.get(k, {}).get("demoted")), (w, "1", False))
        self.assertEqual(rows[5]["source"], "rule")
        self.assertEqual(rows[5]["detail"]["from"], b)

    # -- synthetic contracts (#677 6587406414 §synthetic) -------------------

    def test_s1_equal_count_opposite_stress_separates_on_strong_slots(self):
        iamb = self.one(" ".join(meter_words(5, "01", "meter/alternating")), IAMBIC5)
        troch = self.one(" ".join(meter_words(5, "10", "meter/opposite")), IAMBIC5)
        self.assertEqual((iamb.get("strong_slots") or {}).get("matched"), 5)
        self.assertEqual((troch.get("strong_slots") or {}).get("matched"), 0)
        self.assertTrue(iamb["syllable_match"] and troch["syllable_match"])

    def test_s2_weak_slot_blind_spot_is_disclosed_not_passed(self):
        all_strong = self.one(
            " ".join(meter_words(10, "1", "meter/all-strong")), IAMBIC5)
        # Every strong slot agrees, exactly as for a true iambic line ...
        self.assertEqual(all_strong.get("strong_slots"),
                         {"total": 5, "compared": 5, "matched": 5})
        # ... and the five stressed weak positions are not checked, which
        # the report says rather than calling the line a full pass.
        self.assertEqual(all_strong.get("basis", {}).get("weak_positions", ""), "not_checked")
        self.assertIn("weak positions not checked", lh.meter_basis_line())

    def test_s3_first_listed_reading_is_named_with_its_alternatives(self):
        w = word("meter/many-readings",
                 lambda w: plain(w) and len(readings()[w]) > 1)
        e = self.one(w, mask(first(w)))
        rec = (e.get("words") or [{}])[0]
        self.assertEqual(rec["source"], "dictionary")
        self.assertEqual(rec["detail"]["index"], 0)
        self.assertGreater(rec["detail"]["readings"], 1)
        self.assertIn("first listed reading", e.get("basis", {}).get("stress", ""))

    def test_s4_unknown_ends_alignment_and_a_guess_is_a_guess(self):
        words_ = meter_words(5, "01", "meter/interrupted")
        words_[2] += CL.nonword("meter/unknown")
        self.assertNotIn(words_[2], CL.cmudict())
        line = " ".join(words_)
        e = self.one(line, IAMBIC5)
        self.assertEqual(e.get("alignment"), {"valid_through_token": 2,
                                          "valid_syllables": 4})
        self.assertEqual((e.get("strong_slots") or {}).get("compared"), 2)
        guessed = self.one(line,
                           IAMBIC5, lex=lh.Lexicon(fallback="low"))
        z = by_token(guessed)[3]
        self.assertEqual(z["source"], "guessed")
        self.assertGreater(z["syllables"], 0)
        self.assertEqual(guessed.get("alignment"), "exact")

    def test_form_observations_require_agreement_on_each_coordinate(self):
        def observe(text):
            return lh._form_reading(self.lex, text)

        def masks(w):
            return {mask(digits(p)) for p in readings()[w]}

        # Every reading the same: syllables and stress.
        same = word("meter/form-agree",
                    lambda w: plain(w) and len(readings()[w]) > 1
                    and len(masks(w)) == 1)
        agreed = mask(first(same))
        self.assertEqual(observe(same),
                         {"syllables": len(agreed), "stress": agreed})
        # The readings stress different syllables of the same count: the
        # counts alone. No line ends on such a word, so it is drawn from
        # inside a line.
        counts = word_in_a_line(
            "meter/form-counts",
            lambda w: plain(w) and len(readings().get(w, ())) > 1
            and len(masks(w)) > 1 and len({len(m) for m in masks(w)}) == 1
            and len({m.count("/") for m in masks(w)}) == 1)
        m = mask(first(counts))
        self.assertEqual(observe(counts),
                         {"syllables": len(m), "stresses": m.count("/")})
        # Different syllable counts, the same stresses: the stresses alone.
        stresses = word("meter/form-stresses",
                        lambda w: plain(w) and len(readings()[w]) > 1
                        and len({len(m) for m in masks(w)}) > 1
                        and len({m.count("/") for m in masks(w)}) == 1)
        self.assertEqual(observe(stresses),
                         {"stresses": mask(first(stresses)).count("/")})
        weak = always_weak("meter/form-weak")
        self.assertEqual(observe(f"{weak} {same}"),
                         {"syllables": 1 + len(agreed), "stress": "." + agreed})
        self.assertEqual(observe(f"{same} {CL.nonword('meter/form-unread')}"), {})
        self.assertEqual(observe(f"{same} 山"), {})
        self.assertEqual(observe(f"{same} (山)"),
                         {"syllables": len(agreed), "stress": agreed})
        self.assertEqual(lh._form_reading(lh.Lexicon(fallback="low"),
                                          CL.nonword("meter/form-guess")), {})

    def test_s5_secondary_stress_kept_in_evidence_merged_in_comparison(self):
        weak = always_weak("meter/secondary-weak")
        w = word("meter/secondary",
                 lambda w: plain(w) and one_reading(w) and "2" in first(w))
        e = self.one(f"{weak} {w}", "." + mask(first(w)))
        rec = by_token(e)[2]
        self.assertEqual(rec["lexical"], first(w))
        self.assertEqual(e["stress"], "." + mask(first(w)))
        self.assertIn("secondary stress merged", e.get("basis", {}).get("stress", ""))

    def test_catalog_count_uses_the_readers_sung_tokens_even_without_a_pronunciation(self):
        from quality.catalog_grading import _reading
        silent = lh.Lexicon(strip_parens=True, reader_scheme="v2")
        voiced = lh.Lexicon(strip_parens=False, reader_scheme="v2")
        (a, _), (b, _) = short_monosyllables(2, "meter/catalog-count")
        text = f"{a} ({b})"
        for lex, tokens, n in ((silent, [a], 1), (voiced, [a, b], 2)):
            record = _reading(lex, text)
            self.assertEqual(record["text"], text)
            self.assertEqual(record["sungWords"], tokens)
            self.assertEqual(record["syllables"], n)
        aside = _reading(silent, f"({b})")
        self.assertEqual((aside["sungWords"], aside["syllables"]), ([], 0))
        unread = CL.nonword("meter/catalog-unread")
        rare = _reading(silent, unread)
        self.assertEqual(rare["sungWords"], [unread])
        self.assertNotIn("syllables", rare)
        outside = _reading(silent, f"{a} 我")
        self.assertIsNone(outside["sungWords"])
        self.assertNotIn("syllables", outside)
        self.assertNotIn("rhyme", outside)
        self.assertEqual(_reading(silent, f"{a} (我)")["sungWords"], [a])
        self.assertEqual(_reading(silent, f"{a}-{b}")["sungWords"], [f"{a}-{b}"])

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
        (w, _), = short_monosyllables(1, "meter/catalog-bars")
        data = {"song_form": {"id": "16-bar-blues", "variant": 1},
                "sections": [{"name": "A", "function": "verse",
                              "meter": {"beats": 4, "unit": 4}}],
                "lines": [{"bar": n, "duration": 4} for n in (1, 3, 5, 7)]}
        for bars, expected in ((16.0, "pass"), ("16", "pass"), ("8", "fail")):
            with self.subTest(bars=bars):
                data["sections"][0]["bars"] = bars
                verdict = inspect_catalog(self.lex, [w] * 4, data,
                                          SimpleNamespace(default_relation="type:perfect"), {})
                check = next(c for c in verdict["checks"] if c["kind"] == "bars")
                self.assertEqual((check["expected"], check["outcome"], verdict["verdict"]),
                                 (16, expected, expected))

    def test_catalog_grades_syllable_rimes_without_terminal_pair_evidence(self):
        from types import SimpleNamespace
        from quality.catalog_grading import inspect_catalog, _reading
        # Three drawn one-syllable words, one reading each, whose rimes
        # differ pairwise, stand in each shape's letters x, y and z.
        (x, rx), (y, _), (z, rz) = short_monosyllables(3, "meter/catalog-rimes")
        sound = {"x": x, "y": y, "z": z}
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
                return inspect_catalog(self.lex, [" ".join(sound.get(c, c) for c in line)
                                                  for line in text], blueprint,
                                       mandate, {"verdicts": []})
            with self.subTest(form=form):
                passed = grade(shapes)
                self.assertEqual(passed["verdict"], "pass", passed)
                altered = [list(s) for s in shapes]
                altered[row][column] = "z"
                self.assertEqual(grade(altered)["verdict"], "fail")
                altered[row][column] = CL.nonword("meter/catalog-rime-unread")
                self.assertEqual(grade(altered)["verdict"], "unknown")
                if form == "luc-bat":
                    collided = [s.replace("y", "x") for s in shapes]
                    checks = grade(collided)["checks"]
                    self.assertTrue(any(c["kind"] == "syllable-rhyme-distinct" and c["outcome"] == "fail"
                                        for c in checks))
        self.assertNotIn("syllableRimes", _reading(self.lex, f"{x} ({y}) {z}"))
        self.assertEqual(_reading(self.lex, f"{x} ({y}) {z}", syllable_rimes=True)["syllableRimes"],
                         [rx, rz])

    def test_stored_contract_skips_subline_reading_but_selectors_and_unknown_shapes_keep_it(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from quality import catalog_grading as cg
        lines = [w for w, _ in short_monosyllables(2, "meter/catalog-contract")]
        contract = {"version": 1, "id": "couplet", "scope": "rule", "variant": 0, "counts": {},
                    "sections": [{"unit": "section", "role": "verse", "lines": 2}],
                    "returnGroups": [], "rhymeGroups": []}
        for selected, expected in ((contract, False), ({"id": "couplet"}, True),
                                   ({**contract, "extension": []}, True)):
            with patch.object(cg, "_reading", wraps=cg._reading) as reader:
                cg.inspect_catalog(self.lex, lines, {"song_form": selected},
                                   SimpleNamespace(default_relation="type:perfect"), {})
            self.assertEqual([call.kwargs["syllable_rimes"] for call in reader.call_args_list],
                             [expected, expected])

    def test_s7_an_unknown_word_never_counts_as_matched(self):
        e = self.one(CL.nonword("meter/never-matched"), "/")
        self.assertEqual(e.get("strong_slots"),
                         {"total": 1, "compared": 0, "matched": 0})

    def test_declared_reading_is_named_declared(self):
        # A word whose second dictionary reading is stressed otherwise than
        # its first, declared on its second.
        w = word("meter/declared",
                 lambda w: plain(w) and len(readings()[w]) > 1
                 and digits(readings()[w][1]) != first(w))
        phones = list(readings()[w][1])
        line = f"{always_weak('meter/declared-weak')} {w}"
        lex = copy.copy(self.lex)
        lex.pronunciations = P.validate_choices(
            [dict(line=line, token=2, word=w, phones=phones,
                  basis="dictionary", source="test: a drawn word's second reading")], lex)
        declared = mask(digits(phones))
        e = self.one(line, "." + declared, lex=lex)
        rec = by_token(e)[2]
        self.assertEqual(lh._form_reading(lex, line),
                         {"syllables": 1 + len(declared), "stress": "." + declared})
        self.assertEqual((rec["source"], rec["lexical"]), ("declared", digits(phones)))

    def test_legacy_template_symbols_are_disclosed(self):
        line = " ".join(meter_words(3, "1", "meter/legacy-template")).capitalize()
        e = self.one(line, "X/x/")
        self.assertEqual(e.get("template_symbols_read_as_weak"), ["X", "x"])
        self.assertEqual(e.get("missing_positions"), 1)

    def test_dropped_g_is_rederived_and_never_assumed(self):
        # Jony (#686): the reduced-reading branch must re-derive -ing -> -in'
        # and claim nothing when it cannot. Two drawn -ing words whose one
        # reading ends IH0 NG and whose -in spellings no dictionary holds.
        bases = words(2, "meter/dropped-g", lambda w: w.endswith("ing")
                      and one_reading(w) and readings()[w][0][-2:] == ("IH0", "NG")
                      and w[:-1] not in readings() and w[:-1] + "'" not in readings())
        e = self.one(" ".join(b[:-1] + "'" for b in bases), "/./")
        src = {w["word"]: (w["source"], w.get("detail", {}).get("from"))
               for w in e["words"]}
        for b in bases:
            self.assertEqual(src[b[:-1] + "'"], ("rule", b))
        reduced = list(readings()[bases[0]][0][:-1]) + ["N"]
        self.assertEqual(lh._reading_provenance(
            self.lex, bases[0][:-1] + "'", reduced + ["Z"], False),
            ("unclassified", {}))

    def test_elision_is_rederived_and_never_assumed(self):
        # 3PO's provenance-parity audit (#677 6641363309): a mutant that
        # changed the elision reading's phones survived every meter test,
        # because no test named the elision rule. A drawn `-ed` word's
        # `-'d` spelling reads as the word's one reading, and anything else
        # is not claimed.
        w = word("meter/elision", lambda w: w.endswith("ed") and w.isalpha()
                 and one_reading(w) and w[:-2] + "'d" not in readings())
        elided = w[:-2] + "'d"
        e = self.one(elided, mask(first(w)))
        rec = by_token(e)[1]
        self.assertEqual((rec["source"], rec.get("detail")),
                         ("rule", {"rule": "elision", "from": w}))
        self.assertEqual(rec.get("lexical"), first(w))
        self.assertEqual(lh._reading_provenance(
            self.lex, elided, list(readings()[w][0]) + ["Z"], False),
            ("unclassified", {}))

    def test_only_an_accent_rule_reading_is_called_accent_derived(self):
        # 3PO's provenance-parity audit (#677 6641363309): supplement rows
        # whose source is `rule:number-compound` were labelled
        # "accent-derived (number-compound)". They are rule-derived, not
        # accent readings. A word whose one reading ends on a NEAR vowel
        # before R is the accent control.
        from quality import lexicon_supplement as LS
        try:
            sv2 = LS.supplemented_lexicon(reader_scheme="v2")
        except LS.SupplementUnavailable as exc:
            self.skipTest(str(exc))

        def reading(lex, word):
            rec = by_token(self.one(word, "./", lex=lex))[1]
            return rec["source"], rec["detail"].get("reading")

        with open(os.path.join(CL.ROOT, "data", "lexicon_supplement_v2.tsv"),
                  encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(
                (line for line in f if not line.startswith("#")), delimiter="\t")
                if r["source"] == "rule:number-compound"]
        compound = random.Random(f"{CL.seed()}/meter/number-compound").choice(rows)
        near = word("meter/near", lambda w: plain(w) and one_reading(w) and len(first(w)) == 1
                    and readings()[w][0][-1] == "R"
                    and readings()[w][0][-2] in ("IY1", "IH1"))
        cmu = word("meter/cmudict", lambda w: plain(w) and one_reading(w)
                   and "R" not in readings()[w][0])
        self.assertEqual(reading(sv2, compound["word"]),
                         ("dictionary", "rule-derived (number-compound)"))
        self.assertEqual(reading(sv2, near),
                         ("dictionary", "accent-derived (near)"))
        self.assertEqual(reading(self.lex, near),
                         ("dictionary", "accent-derived (near)"))
        self.assertEqual(reading(self.lex, cmu),
                         ("dictionary", "cmudict"))

    def test_both_dropped_g_routes_name_one_rule(self):
        # Jony (#686 nit): the reduced-variant route (a reading ending
        # IH0 NG) and the fallback route (one ending on another NG vowel)
        # spell the rule the same way.
        def ing(tag, vowel_ok):
            return word(tag, lambda w: w.endswith("ing") and one_reading(w)
                        and readings()[w][0][-1] == "NG"
                        and vowel_ok(readings()[w][0][-2])
                        and w[:-1] not in readings() and w[:-1] + "'" not in readings())
        reduced = ing("meter/dropped-g-reduced", lambda v: v == "IH0")
        fallback = ing("meter/dropped-g-fallback", lambda v: v != "IH0")
        e = self.one(f"{reduced[:-1]}' {fallback[:-1]}'", "/./.")
        rules = {w["word"]: w.get("detail", {}).get("rule")
                 for w in e["words"]}
        self.assertEqual(rules, {reduced[:-1] + "'": "dropped g (-in')",
                                 fallback[:-1] + "'": "dropped g (-in')"})

    def test_basis_is_not_shared_between_entries(self):
        a, b = lh.check_meter(self.lex, meter_words(2, "01", "meter/basis"), "./")
        a["basis"]["stress"] = "mutated"
        self.assertNotEqual(b["basis"]["stress"], "mutated")
        self.assertNotEqual(lh.METER_BASIS["stress"], "mutated")

    # -- contract pins -------------------------------------------------------

    def test_legacy_keys_and_signature_unchanged(self):
        self.assertEqual(str(inspect.signature(lh.check_meter)),
                         "(lex, lines, template=None)")
        e = self.one(" ".join(meter_words(5, "01", "meter/alternating")), IAMBIC5)
        for k in ("line", "text", "syllables", "stress", "oov",
                  "target_syllables", "syllable_match",
                  "strong_position_agreement"):
            self.assertIn(k, e)
        src = inspect.getsource(lh.check_meter)
        self.assertNotIn("monosyllables count as flexible", src)
        for token in ("quality.grid", "quality.fit", "blueprint", "cycle",
                      "subdivision"):
            self.assertNotIn(token, src)

    def test_human_lines_say_partial_and_name_the_stop(self):
        line, _, unread = unread_stop_line()
        stop = self.one(line, IAMBIC5)
        rows = lh.meter_report_lines(stop)
        self.assertIn("[syllables partial: 6 read, 10 expected]", rows[0])
        self.assertIn("strong 2/2 matched of 5", rows[0])
        self.assertTrue(any(f"'{unread}': no reading; alignment stops before it"
                            in r for r in rows))
        # The legacy number is NOT printed once alignment stops (it stays in
        # the entry for compatibility); the human line says why.
        self.assertFalse(any("0.4" in r for r in rows), rows)
        self.assertTrue(any("full-line strong-position agreement not computed:"
                            f" alignment stops before token 5 '{unread}'" in r
                            for r in rows), rows)
        self.assertEqual(stop["strong_position_agreement"], 0.4)
        # An aligned line still prints its legacy number.
        self.assertTrue(any("legacy strong-pos agreement 1.0" in r
                            for r in lh.meter_report_lines(
                                self.one(demoted_on_a_weak_slot_line()[0],
                                         TROCHAIC4))))
        line, base = first_slot_miss_line()
        rows = lh.meter_report_lines(self.one(line, HEXAMETER))
        self.assertTrue(any("legacy strong-pos agreement 0.83" in r
                            for r in rows))
        self.assertIn("[syllables ok: 17/17]", rows[0])
        self.assertTrue(any(f"rule-derived (plural of '{base}')" in r
                            for r in rows))


if __name__ == "__main__":
    unittest.main()
