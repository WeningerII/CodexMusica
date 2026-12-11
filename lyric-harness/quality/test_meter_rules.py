#!/usr/bin/env python3
"""The rules the `meter` verb's honest output keeps (#677 b1) for each
word, run over every word of the pinned pronouncing dictionary spelled in
plain lower-case letters.

Nothing here is drawn, sampled or typed. Each expectation is computed
from the dictionary's own phones, from the spelling, or from the declared
weak-word sets, and never from the output under test. Each rule prints how
many cases it read, and fails if it read none. The same rules on real
lines, over every sung line of the English collection, are
`quality/test_meter_lines.py`'s.

Run: python3 -m unittest quality.test_meter_rules
"""

import collections
import copy
import functools
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lyric_harness as lh                                # noqa: E402
from quality import corpus_lines as CL                    # noqa: E402
from quality import pronunciation as P                    # noqa: E402

#: The plural rule's one branch that adds a syllable: a base ending in one
#: of these takes an unstressed vowel before its -s.
SIBILANT = {"S", "Z", "SH", "ZH", "CH", "JH"}
#: The respelled vowels before R and the rule each belongs to.
RESPELLED = {"IA": "near", "EA": "square", "UA": "cure"}
DROPPED_G = "dropped g (-in')"


@functools.lru_cache(maxsize=1)
def dictionary():
    """-> {word: [phones, ...]}: every reading of every word in the staged
    `cmudict.dict`, in the file's order."""
    out = collections.OrderedDict()
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                           []).append(parts[1:])
    return out


def plain_words():
    """The dictionary words spelled in plain lower-case letters only."""
    return [w for w in dictionary() if re.fullmatch(r"[a-z]+", w)]


def digits(phones):
    return "".join(p[-1] for p in phones if p[-1] in "012")


def mask(stress, weak=False):
    return "".join("." if weak or c == "0" else "/" for c in stress)


def distinct(readings):
    out = []
    for r in readings:
        if list(r) not in out:
            out.append(list(r))
    return out


def counted(test, label, n):
    print(f"  {label}: {n}")
    test.assertGreater(n, 0, f"{label}: the rule read no case")


class WordRules(unittest.TestCase):
    """Each rule over every plain dictionary word, read twice in one line
    (`w w`), so the first copy is mid-line and the second line-final. The
    line is checked against the template its own dictionary reading gives:
    the first reading, merged secondary stress, and the declared weak
    words unstressed."""

    @classmethod
    def setUpClass(cls):
        cls.lex = lh.Lexicon()
        # The declared sets themselves, not the function that picks them.
        assert lh._scheme_of(cls.lex) == "v2", "PREMISE: the default reader is scheme v2"
        cls.always, cls.nonfinal = lh.WEAK_ALWAYS_V2, lh.WEAK_NONFINAL_V2
        cls.words = plain_words()
        cls.template = {}
        for w in cls.words:
            first = digits(dictionary()[w][0])
            cls.template[w] = (mask(first, w in cls.always | cls.nonfinal)
                               + mask(first, w in cls.always))
        by_template = collections.defaultdict(list)
        for w in cls.words:
            by_template[cls.template[w]].append(w)
        cls.entries = {}
        for template, words in by_template.items():
            lines = [f"{w} {w}" for w in words]
            for w, e in zip(words, lh.check_meter(cls.lex, lines, template or None)):
                cls.entries[w] = e
        cls.rows = {w: e["words"] for w, e in cls.entries.items()}

    def two_rows(self, w):
        rows = self.rows[w]
        self.assertTrue(rows is not None and len(rows) == 2, (w, rows))
        return rows

    def test_every_word_is_read_by_its_first_listed_reading(self):
        """The reading a line is heard by is the dictionary's first, and
        the record says how many readings were set aside."""
        n = 0
        for w in self.words:
            first = digits(dictionary()[w][0])
            # The reader lists a reading the file repeats only once.
            listed = len(distinct(dictionary()[w]))
            for r in self.two_rows(w):
                d = r.get("detail", {})
                self.assertEqual((r["source"], d.get("index"), r["lexical"]),
                                 ("dictionary", 0, first), w)
                self.assertGreaterEqual(d.get("readings", 0), listed, w)
            n += 1
        counted(self, "words read", n)
        self.assertIn("first listed reading", lh.METER_BASIS["stress"])

    def test_demotion_follows_the_declared_weak_sets_and_nothing_else(self):
        """A word in the weak-everywhere set is unstressed anywhere; one in
        the mid-line set is unstressed mid-line and keeps its stress at the
        line's end; every other word keeps its stress everywhere."""
        tally = collections.Counter()
        for w in self.words:
            mid, end = self.two_rows(w)
            for r, weak in ((mid, w in self.always or w in self.nonfinal),
                            (end, w in self.always)):
                want = "0" * len(r["lexical"]) if weak else r["lexical"]
                self.assertEqual((r["stream"], r["demoted"]),
                                 (want, want != r["lexical"]), w)
            tally["weak" if w in self.always | self.nonfinal else "other"] += 1
        counted(self, "declared weak words read", tally["weak"])
        counted(self, "other words read", tally["other"])
        self.assertEqual(lh.METER_BASIS["weak_positions"], "not_checked")
        self.assertIn("weak positions not checked", lh.meter_basis_line())

    def test_secondary_stress_is_kept_in_the_record_and_merged_in_the_stress(self):
        n = 0
        for w in self.words:
            first = digits(dictionary()[w][0])
            if "2" not in first or w in self.always | self.nonfinal:
                continue
            e = self.entries[w]
            self.assertEqual(([r["lexical"] for r in e["words"]], e["stress"]),
                             ([first, first], mask(first) * 2), w)
            n += 1
        counted(self, "words with a secondary stress", n)
        self.assertIn("secondary stress merged", lh.METER_BASIS["stress"])

    def test_a_line_matches_its_own_reading_and_none_of_the_opposite(self):
        """Against the template of its own reading, every strong slot is
        compared and matched, the legacy keys keep their meaning, and the
        report says so; against the opposite template no strong slot
        matches. Weak positions are never compared."""
        tally = collections.Counter()
        seen = set()
        for w in self.words:
            t, e = self.template[w], self.entries[w]
            if not t:
                tally["no vowel"] += 1
                continue
            strong = t.count("/")
            self.assertEqual(
                (e["stress"], e["target_syllables"], e["syllable_match"],
                 e["strong_position_agreement"], e["alignment"],
                 e["syllable_count"], e["overhang"], e["missing_positions"],
                 e["strong_slots"], e["strong_position_agreement_basis"]),
                (t, len(t), True, 1.0 if strong else None, "exact", "exact", 0, 0,
                 {"total": strong, "compared": strong, "matched": strong}, "aligned"), w)
            for k in ("line", "text", "syllables", "oov"):
                self.assertIn(k, e)
            self.assertNotIn("template_symbols_read_as_weak", e)
            # Each entry carries its own copy of the basis.
            self.assertEqual(e["basis"], lh.METER_BASIS, w)
            self.assertIsNot(e["basis"], lh.METER_BASIS, w)
            self.assertNotIn(id(e["basis"]), seen, w)
            seen.add(id(e["basis"]))
            report = lh.meter_report_lines(e)
            self.assertTrue(report[0].startswith(
                f"  L{e['line']} [syllables ok: {len(t)}/{len(t)}]  stress {t}"
                + (f"  strong {strong}/{strong} matched of {strong}" if strong else "")), report)
            self.assertIn(f"     legacy strong-pos agreement {1.0 if strong else None}", report, w)
            opposite = "".join("." if c == "/" else "/" for c in t)
            flipped = dict(e)
            lh._meter_honesty(flipped, e["words"], opposite)
            self.assertEqual(flipped["strong_slots"],
                             {"total": len(t) - strong, "compared": len(t) - strong,
                              "matched": 0}, w)
            tally["lines"] += 1
        counted(self, "lines read against their own template", tally["lines"])
        self.assertEqual(lh.METER_BASIS["named_meter"], "not_attempted")

    def test_a_template_symbol_other_than_the_two_is_disclosed_as_weak(self):
        """Every printable character but `/` and `.` in a template is read
        as a weak position, and the entry says so. The line cannot affect
        this, so the line is empty."""
        n = 0
        for c in map(chr, range(0x21, 0x7f)):
            e = lh.check_meter(self.lex, [""], "/" + c)[0]
            self.assertEqual((e.get("template_symbols_read_as_weak"),
                              e["strong_slots"], e["missing_positions"]),
                             (None if c in "/." else [c],
                              {"total": 1 + (c == "/"), "compared": 0, "matched": 0}, 2), c)
            n += 1
        counted(self, "template characters read", n)

    def test_the_reading_label_names_where_the_first_reading_came_from(self):
        """`cmudict` when the first reading is one the file lists; when the
        reader respelled a vowel before R, the respelling rules it used."""
        tally = collections.Counter()
        for w in self.words:
            phones, _ = self.lex.transcribe_word(w)
            label = self.rows[w][0]["detail"]["reading"]
            if phones in dictionary()[w]:
                self.assertEqual(label, "cmudict", w)
                tally["cmudict"] += 1
                continue
            rules = set()
            for r in dictionary()[w]:
                if len(r) != len(phones):
                    continue
                diff = [(a, b, phones[i + 1] if i + 1 < len(phones) else "")
                        for i, (a, b) in enumerate(zip(r, phones)) if a != b]
                if diff and all(b[:-1] in RESPELLED and a[-1] == b[-1] and nxt == "R"
                                for a, b, nxt in diff):
                    rules = {RESPELLED[b[:-1]] for _, b, _ in diff}
                    break
            self.assertTrue(rules, (w, phones))
            self.assertEqual(label, f"accent-derived ({'+'.join(sorted(rules))})", w)
            tally["respelled"] += 1
        counted(self, "first readings the file lists", tally["cmudict"])
        counted(self, "first readings respelled before R", tally["respelled"])

    def test_a_supplement_row_is_named_by_its_source(self):
        """A supplement row whose source is a rule is rule-derived, not an
        accent reading; any other supplement row is the lexicon's."""
        from quality import lexicon_supplement as LS
        try:
            sv2 = LS.supplemented_lexicon(reader_scheme="v2")
        except LS.SupplementUnavailable as exc:
            self.skipTest(str(exc))
        firsts = collections.OrderedDict()
        for r in LS.load_rows(sv2.supplement_path):
            firsts.setdefault(r["word"], r)
        for word, r in firsts.items():
            rec = lh._meter_words(sv2, word)
            self.assertTrue(rec and len(rec) == 1, (word, rec))
            src = r["source"]
            want = (f"rule-derived ({src[5:]})" if src.startswith("rule:")
                    else "lexicon")
            self.assertEqual((rec[0]["source"], rec[0]["detail"]["reading"],
                              rec[0]["lexical"]),
                             ("dictionary", want, digits(r["phones"])), word)
        counted(self, "supplement words read", len(firsts))

    def test_a_plural_reads_its_base_and_names_the_rule(self):
        """`b`+s and `b`+'s, for every base whose plural the file does not
        list: the base's first reading, plus a syllable after a sibilant."""
        tally = collections.Counter()
        for b in self.words:
            # A spelling the file lists is read by its own entry.
            forms = [f for f in (b + "s", b + "'s") if f not in dictionary()]
            if not forms:
                continue
            first = dictionary()[b][0]
            want = digits(first) + ("0" if first[-1] in SIBILANT else "")
            rows = lh._meter_words(self.lex, " ".join(forms))
            self.assertTrue(rows and len(rows) == len(forms), (b, rows))
            for f, r in zip(forms, rows):
                self.assertEqual((r["source"], r.get("detail"), r["lexical"]),
                                 ("rule", {"rule": "plural", "from": b}, want), f)
                phones, _ = self.lex.transcribe_word(f)
                self.assertEqual(lh._reading_provenance(
                    self.lex, f, phones + ["Z"], False), ("unclassified", {}), f)
                tally[f[len(b):]] += 1
        counted(self, "plurals read by the rule", tally["s"])
        counted(self, "possessives read by the rule", tally["'s"])

    def test_an_elided_ed_reads_its_full_spelling_and_claims_nothing_else(self):
        n = 0
        for w in self.words:
            elided = w[:-2] + "'d"
            if not w.endswith("ed") or len(w) < 3 or elided in dictionary():
                continue
            rows = lh._meter_words(self.lex, elided)
            self.assertTrue(rows and len(rows) == 1, (w, rows))
            self.assertEqual((rows[0]["source"], rows[0].get("detail"), rows[0]["lexical"]),
                             ("rule", {"rule": "elision", "from": w},
                              digits(dictionary()[w][0])), w)
            phones, _ = self.lex.transcribe_word(elided)
            self.assertEqual(lh._reading_provenance(
                self.lex, elided, phones + ["Z"], False), ("unclassified", {}), w)
            n += 1
        counted(self, "-ed words read elided", n)

    def test_a_dropped_g_reads_its_ing_spelling_by_either_route(self):
        """`-in'` for every -ing word whose -in spelling the file does not
        list. The reading is the first one ending in an unstressed -ing,
        with its last sound made N; a word with no such reading drops the
        g from its first reading. Both routes name the same rule."""
        tally = collections.Counter()
        for w in self.words:
            readings = dictionary()[w]
            if not w.endswith("ing") or readings[0][-1] != "NG" or w[:-1] in dictionary():
                continue
            unstressed = [r for r in readings if r[-2:] == ["IH0", "NG"]]
            base = (unstressed or readings)[0]
            spelled = w[:-1] + "'"
            rows = lh._meter_words(self.lex, spelled)
            self.assertTrue(rows and len(rows) == 1, (w, rows))
            self.assertEqual((rows[0]["source"], rows[0].get("detail"), rows[0]["lexical"]),
                             ("rule", {"rule": DROPPED_G, "from": w}, digits(base)), w)
            phones, _ = self.lex.transcribe_word(spelled)
            self.assertEqual(lh._reading_provenance(
                self.lex, spelled, phones + ["Z"], False), ("unclassified", {}), w)
            tally["unstressed -ing" if unstressed else "other -ing"] += 1
        counted(self, "-in' read from an unstressed -ing reading", tally["unstressed -ing"])
        counted(self, "-in' read from another -ing reading", tally["other -ing"])

    def readings(self, w):
        """The readings the reader lists for a plain word: its own, then
        each unstressed -ing reading of `w`+g with N for NG, when `w` ends
        in -in."""
        out = [list(r) for r in self.lex.entries.get(w, ())]
        if w.endswith("in"):
            for r in self.lex.entries.get(w + "g", ()):
                r = list(r)
                if r[-2:] == ["IH0", "NG"] and r[:-1] + ["N"] not in out:
                    out.append(r[:-1] + ["N"])
        return out

    def test_a_form_reading_keeps_only_what_every_listed_reading_shares(self):
        """One stress mask when every reading gives the same one; otherwise
        the syllable count and the stress count, each only where every
        reading agrees on it. An aside in a script the reader does not
        read changes nothing; the same letter sung voids the reading."""
        def expect(choices):
            if all(len(c) == 1 for c in choices):
                m = "".join(next(iter(c)) for c in choices)
                return {"syllables": len(m), "stress": m}
            out = {}
            for key, f in (("syllables", len), ("stresses", lambda m: m.count("/"))):
                counts = [{f(m) for m in c} for c in choices]
                if all(len(o) == 1 for o in counts):
                    out[key] = sum(next(iter(o)) for o in counts)
            return out

        tally = collections.Counter()
        for w in self.words:
            rs = self.readings(w)
            mid = {mask(digits(r), w in self.always | self.nonfinal) for r in rs}
            end = {mask(digits(r), w in self.always) for r in rs}
            if "" in end:
                tally["no vowel"] += 1
                continue
            self.assertEqual(lh._form_reading(self.lex, f"{w} {w}", words=self.rows[w]),
                             expect([mid, end]), w)
            self.assertEqual(lh._form_reading(self.lex, f"{w} (山)"), expect([end]), w)
            self.assertEqual(lh._form_reading(self.lex, f"{w} 山"), {}, w)
            tally["one" if len(end) == 1 else "several"] += 1
        counted(self, "words with one stress mask", tally["one"])
        counted(self, "words whose readings differ", tally["several"])

    def test_a_declared_reading_is_named_declared_and_read_as_declared(self):
        """Every word with a second reading, declared by its last one: the
        declaration wins over the first reading and over demotion."""
        n = 0
        for w in self.words:
            rs = distinct(dictionary()[w])
            if len(rs) < 2:
                continue
            lex = copy.copy(self.lex)
            lex.pronunciations = P.validate_choices(
                [dict(line=w, token=1, word=w, phones=rs[-1],
                      basis="dictionary", source="test: the word's last reading")], lex)
            rec = lh._meter_words(lex, w)[0]
            self.assertEqual((rec["source"], rec["lexical"]), ("declared", digits(rs[-1])), w)
            m = mask(digits(rs[-1]))
            self.assertEqual(lh._form_reading(lex, w), {"syllables": len(m), "stress": m}, w)
            n += 1
        counted(self, "words declared by their last reading", n)


if __name__ == "__main__":
    unittest.main()
