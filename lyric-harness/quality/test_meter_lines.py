#!/usr/bin/env python3
"""The rules the `meter` verb's honest output keeps on real lines (#677 b1),
run over every sung line of the English collection.

Nothing here is drawn, sampled or typed. Each line is read as printed,
capitals and marks included, against the stress of the line before it as
its template, and each expectation is computed from the line's own
per-word record, the declared weak-word sets, or the printed characters,
never from the number under test. A rule that finds a line
breaking it names the line by its file and line number, never by its
text. Each rule prints how many lines it read, and fails if it read none.
The word-level rules over the whole dictionary are
`quality/test_meter_rules.py`'s.

One pass reads every line, so this suite takes a few minutes.

Run: python3 -m unittest quality.test_meter_lines
"""

import collections
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lyric_harness as lh                                # noqa: E402
from quality import catalog_grading as CG                 # noqa: E402
from quality import corpus_lines as CL                    # noqa: E402

#: THE MARKS THE PUNCTUATION RULE COVERS, and where. A comma, period,
#: semicolon, colon, `!` or `?` that ends a word, with a space or the
#: line's end after it, says nothing about stress: taking it out changes
#: no reading. Two places are outside the rule, and each is a premise on
#: the printed characters, not a list of words:
#:   - a mark with anything but a space after it (a closing quote, a
#:     hyphen, another mark, a letter). Taking it out joins what follows
#:     to the word: a closing quote becomes the word's own apostrophe, a
#:     hyphen the word's own hyphen, a letter part of the word.
#:   - a mark before a word that starts with an apostrophe or a single
#:     quote. Taking it out can join a detached `'s` to the word before.
#: RULED 2026-12-11 (the owner's ruling, "leave as is"): ~~which marks a
#: line rule should cover in those two places is the owner's to rule on~~.
#: A mark in either place stays part of the reading, as the reader reads it
#: today, so taking it out may change the reading there and no reader
#: change follows. This rule therefore reads neither place, and prints
#: how many lines hold such a mark.
MARK_AT_WORD_END = re.compile(r"[,.;:!?](?=\s*$|\s+[^\s'‘’])")
MARK = re.compile(r"[,.;:!?]")
#: An aside: a bracketed run with no bracket inside it.
ASIDE = re.compile(r"\([^()]*\)")


def mask(stress, weak=False):
    return "".join("." if weak or c == "0" else "/" for c in stress)


def counted(test, label, n):
    print(f"  {label}: {n}")
    test.assertGreater(n, 0, f"{label}: the rule read no line")


#: The keys a template adds to a `check_meter` entry.
TEMPLATE_KEYS = ("target_syllables", "syllable_match", "strong_position_agreement",
                 "strong_slots", "strong_position_agreement_basis", "overhang",
                 "missing_positions", "template_symbols_read_as_weak")


def legacy(entry, template):
    """`entry` with the legacy keys `check_meter` gives a template: the
    target length, whether the count matches, and the share of the
    template's strong positions the line stresses, rounded to 2 places."""
    out = {k: v for k, v in entry.items() if k not in TEMPLATE_KEYS}
    stress, strong = entry["stress"], template.count("/")
    out["target_syllables"] = len(template)
    out["syllable_match"] = len(stress) == len(template)
    out["strong_position_agreement"] = (
        round(sum(1 for a, b in zip(stress, template) if a == b == "/") / strong, 2)
        if strong else None)
    lh._meter_honesty(out, entry["words"], template)
    return out


class LineRules(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.lex = lh.Lexicon()
        # The declared sets themselves, not the function that picks them.
        assert lh._scheme_of(cls.lex) == "v2", "PREMISE: the default reader is scheme v2"
        cls.always, cls.nonfinal = lh.WEAK_ALWAYS_V2, lh.WEAK_NONFINAL_V2
        cls.miss = collections.defaultdict(list)
        cls.tally = collections.Counter()
        cls.unread = collections.OrderedDict()
        cls.aside_lines = []
        cls.hyphen_lines = []
        last_basis = None
        # Each line is read against the stress of the line before it, so
        # the legacy numbers are read at the values real lines give them.
        template = None
        for name, lines in CL.collection():
            for n, line in enumerate(lines, 1):
                place = f"{name}:{n}"
                e = lh.check_meter(cls.lex, [line], template)[0]
                cls.tally["lines"] += 1
                if e["basis"] is lh.METER_BASIS or e["basis"] is last_basis:
                    cls.miss["basis"].append(place)
                last_basis = e["basis"]
                if "(" in line and ")" in line:
                    cls.aside_lines.append((place, line))
                if re.search(r"(?<![\W\d_])-(?![\W\d_])", line):
                    cls.hyphen_lines.append((place, line))
                cls.read(place, line, e, template)
                template = e["stress"] or None

    @classmethod
    def read(cls, place, line, e, template):
        miss, rows, stress = cls.miss, e["words"], e["stress"]
        # Letter case and the marks at a word's end never change the reading.
        variant = MARK_AT_WORD_END.sub("", line).lower()
        cls.tally["lines with a capital"] += line != line.lower()
        cls.tally["lines with a mark at a word's end"] += bool(MARK_AT_WORD_END.search(line))
        cls.tally["lines with a mark outside the rule"] += (
            len(MARK.findall(line)) > len(MARK_AT_WORD_END.findall(line)))
        heard = (stress, [o.lower() for o in e["oov"]])
        if variant != line and cls.heard(variant) != heard:
            alone = [label for label, other in (("case", line.lower()),
                                                ("marks", MARK_AT_WORD_END.sub("", line)))
                     if other != line and cls.heard(other) != heard]
            for label in alone or ["case", "marks"]:
                miss[label].append(place)
        if rows is None:
            miss["rows"].append(place)
            return
        # The line's stress is its words' streams, secondary stress merged.
        if (mask("".join(r["stream"] for r in rows)) != stress
                or len(stress) != e["syllables"]):
            miss["stress"].append(place)
        last = max((r["token"] for r in rows), default=0)
        for r in rows:
            w = r["word"].lower()
            weak = w in cls.always or (w in cls.nonfinal and r["token"] != last)
            want = "0" * len(r["lexical"]) if weak else r["lexical"]
            if (r["stream"], r["demoted"]) != (want, want != r["lexical"]):
                miss["demotion"].append(place)
                break
        unknown = [r for r in rows if r["source"] == "unknown"]
        if [o.lower() for o in e["oov"]] != [r["word"].lower() for r in unknown]:
            miss["unread"].append(place)
        if unknown:
            cls.tally["lines with an unread word"] += 1
            k = unknown[0]["token"]
            valid = sum(r["syllables"] for r in rows if r["token"] < k)
            if (e["alignment"], e["syllable_count"]) != (
                    {"valid_through_token": k - 1, "valid_syllables": valid},
                    "lower_bound"):
                miss["alignment"].append(place)
            for r in unknown:
                cls.unread.setdefault(r["word"], place)
        else:
            valid = e["syllables"]
            if e["alignment"] != "exact" or sum(r["syllables"] for r in rows) != valid:
                miss["alignment"].append(place)
        if template:
            cls.against(place, e, template, unknown, valid)
        if stress:
            cls.templates(place, e, unknown, valid)

    @classmethod
    def against(cls, place, e, template, unknown, valid):
        """The legacy numbers and the strong slots `check_meter` gives
        against another line's template, by their formulas: the template's
        length, whether the counts match, the share of its strong positions
        the line stresses (rounded to 2 places, over the whole line), and
        the strong slots before the first unread word."""
        cls.tally["lines read against the template of the line before"] += 1
        stress = e["stress"]
        strong = [i for i, c in enumerate(template) if c == "/"]
        want = {"target_syllables": len(template),
                "syllable_match": len(stress) == len(template),
                "strong_position_agreement": round(
                    sum(1 for i in strong if i < len(stress) and stress[i] == "/")
                    / len(strong), 2) if strong else None,
                "strong_slots": {"total": len(strong),
                                 "compared": sum(1 for i in strong if i < valid),
                                 "matched": sum(1 for i in strong
                                                if i < valid and stress[i] == "/")}}
        if not unknown:
            want.update(overhang=max(0, valid - len(template)),
                        missing_positions=max(0, len(template) - valid))
        if any(e.get(k) != v for k, v in want.items()):
            cls.miss["legacy"].append(place)

    @classmethod
    def heard(cls, text):
        phones, _, oov = cls.lex.transcribe(text)
        return lh.stress_string(lh.syllabify(phones)), [o.lower() for o in oov]

    @classmethod
    def templates(cls, place, e, unknown, valid):
        """Against the template of the line's own stress, every compared
        strong slot matches; against its opposite, none does; neither
        compares a slot past the first unread word. The report says how
        far the comparison went and prints the legacy number only when
        it compared the whole line."""
        miss, stress = cls.miss, e["stress"]
        opposite = "".join("." if c == "/" else "/" for c in stress)
        for template, matches in ((stress, True), (opposite, False)):
            g = legacy(e, template)
            reach = template[:valid].count("/")
            if g["strong_slots"] != {"total": template.count("/"), "compared": reach,
                                     "matched": reach if matches else 0}:
                miss["strong slots"].append(place)
        g = legacy(e, stress)
        report = lh.meter_report_lines(g)
        n, strong = len(stress), stress.count("/")
        if unknown:
            k, word = unknown[0]["token"], unknown[0]["word"]
            reach = stress[:valid].count("/")
            want = [f"[syllables partial: {n} read, {n} expected]",
                    f"strong {reach}/{reach} matched of {strong} "
                    f"(compared through token {k - 1} only)"]
            lines = [f"     T{k} '{word}': no reading; alignment stops before it",
                     f"     full-line strong-position agreement not computed: alignment "
                     f"stops before token {k} '{word}' (no reading)"]
            if (not all(x in report[0] for x in want)
                    or not all(x in report for x in lines)
                    or any("legacy strong-pos agreement" in x for x in report)
                    or not g["strong_position_agreement_basis"].startswith(
                        f"misaligned after token {k - 1}")):
                miss["report"].append(place)
        else:
            want = f"[syllables ok: {n}/{n}]"
            if (want not in report[0] or g["strong_position_agreement_basis"] != "aligned"
                    or f"     legacy strong-pos agreement {g['strong_position_agreement']}"
                    not in report):
                miss["report"].append(place)
        for r in e["words"]:
            d = r.get("detail", {})
            if r["source"] == "rule" and (
                    f"     T{r['token']} '{r['word']}': rule-derived ({d.get('rule')} "
                    f"of '{d.get('from')}')") not in report:
                miss["report"].append(place)
                break

    def assertNoMiss(self, rule, label, n):
        counted(self, label, n)
        places = self.miss.get(rule, [])
        self.assertEqual(places[:20], [], f"{rule}: {len(places)} line(s) break it")

    def test_a_lines_stress_is_its_words_streams_with_secondary_stress_merged(self):
        self.assertNoMiss("rows", "lines read", self.tally["lines"])
        self.assertNoMiss("stress", "lines read", self.tally["lines"])

    def test_demotion_follows_the_declared_weak_sets_in_every_line(self):
        self.assertNoMiss("demotion", "lines read", self.tally["lines"])

    def test_alignment_stops_at_the_first_unread_word(self):
        """The unread words are the words the reader reports unread, and the
        comparison stops before the first, with the syllables before it."""
        self.assertNoMiss("unread", "lines read", self.tally["lines"])
        self.assertNoMiss("alignment", "lines with an unread word",
                          self.tally["lines with an unread word"])

    def test_strong_slots_and_the_report_say_how_far_the_comparison_went(self):
        self.assertNoMiss("strong slots", "lines read", self.tally["lines"])
        self.assertNoMiss("report", "lines read", self.tally["lines"])

    def test_the_legacy_numbers_keep_their_formulas_against_another_template(self):
        self.assertNoMiss("legacy", "lines read against the template of the line before",
                          self.tally["lines read against the template of the line before"])

    def test_every_entry_has_its_own_basis(self):
        self.assertNoMiss("basis", "lines read", self.tally["lines"])

    def test_letter_case_never_changes_a_reading(self):
        self.assertNoMiss("case", "lines with a capital", self.tally["lines with a capital"])

    def test_a_mark_at_a_words_end_never_changes_a_reading(self):
        print(f"  lines with a mark outside the rule (not read by it): "
              f"{self.tally['lines with a mark outside the rule']}")
        self.assertNoMiss("marks", "lines with a mark at a word's end",
                          self.tally["lines with a mark at a word's end"])

    def test_an_unread_word_never_counts_as_matched_and_a_guess_is_a_guess(self):
        """Every word the collection holds that the reader cannot read: on
        its own against one strong slot it compares nothing; with the
        guessing fallback it is guessed or still unread, never from the
        dictionary or a rule, and a guess gives no form reading; the
        catalog grader counts it as sung and gives no syllable count."""
        guessing = lh.Lexicon(fallback="low")
        tally = collections.Counter()
        miss = []
        for word, place in self.unread.items():
            alone = lh.check_meter(self.lex, [word], "/")[0]
            if not alone["oov"] or alone["words"] is None:
                tally["read when alone"] += 1
                continue
            guess = lh.check_meter(guessing, [word], "/")[0]
            pairs = list(zip(alone["words"], guess["words"] or []))
            left = [g for a, g in pairs if a["source"] == "unknown"]
            if (alone["strong_slots"] != {"total": 1, "compared": 0, "matched": 0}
                    or len(pairs) != len(alone["words"])
                    or any(g["source"] not in ("guessed", "unknown") for g in left)
                    or any(g["source"] != a["source"] for a, g in pairs
                           if a["source"] != "unknown")
                    or (guess["alignment"] == "exact")
                    != all(g["source"] != "unknown" for g in left)
                    or (any(g["source"] == "guessed" for g in left)
                        and lh._form_reading(guessing, word) != {})
                    or "syllables" in CG._reading(self.lex, word)):
                miss.append(place)
            tally["guessed" if any(g["source"] == "guessed" for g in left)
                  else "still unread"] += 1
        print(f"  unread words read when alone (not read by the rule): {tally['read when alone']}")
        print(f"  unread words the fallback leaves unread: {tally['still unread']}")
        counted(self, "unread words the fallback guesses", tally["guessed"])
        self.assertEqual(miss[:20], [], f"{len(miss)} unread word(s) break it")

    def test_an_aside_is_sung_only_when_asides_are_voiced(self):
        """A line with an aside reads, with asides silent, as the line with
        the aside taken out; with asides voiced, as the line with its
        brackets taken out. A letter the reader cannot read voids the
        line's sung words when sung, and changes nothing in an aside.
        Outside the rule, by the printed characters: a line whose brackets
        do not pair up, and a line where a word after a closing bracket
        starts with an apostrophe or a single quote (taking the bracket out
        can join a detached `'s` or `'ll` to the word before it)."""
        silent = lh.Lexicon(strip_parens=True, reader_scheme="v2")
        voiced = lh.Lexicon(strip_parens=False, reader_scheme="v2")
        keys = ("sungWords", "syllables", "stresses")
        miss, tally = [], collections.Counter()
        for place, line in self.aside_lines:
            cut = ASIDE.sub(" ", line)
            if "(" in cut or ")" in cut or re.search(r"\)\s*['\u2018\u2019]", line):
                tally["outside"] += 1
                continue
            opened = line.replace("(", " ").replace(")", " ")
            s = CG._reading(silent, line)
            sung = CG._reading(silent, line + " 我")
            if ({k: s.get(k) for k in keys}
                    != {k: CG._reading(silent, cut).get(k) for k in keys}
                    or {k: CG._reading(voiced, line).get(k) for k in keys}
                    != {k: CG._reading(voiced, opened).get(k) for k in keys}
                    or sung["sungWords"] is not None or {"syllables", "rhyme"} & set(sung)
                    or CG._reading(silent, line + " (我)")["sungWords"] != s["sungWords"]):
                miss.append(place)
            tally["read"] += 1
        print(f"  lines with an aside outside the rule (not read by it): {tally['outside']}")
        counted(self, "lines with an aside", tally["read"])
        self.assertEqual(miss[:20], [], f"{len(miss)} line(s) break it")

    def test_a_hyphenated_word_is_one_sung_word(self):
        """Each run of letters joined by hyphens, with a space or the line's
        edge on both sides and outside any aside, is one sung word to the
        catalog grader. Outside the rule: a run followed by a word that
        starts with an apostrophe or a single quote, which a detached `'s`
        or `'ll` joins."""
        miss, tally = [], collections.Counter()
        for place, line in self.hyphen_lines:
            chunks = ASIDE.sub(" ", line).split()
            joined = [i for i, c in enumerate(chunks)
                      if re.fullmatch(r"[^\W\d_]+(?:-[^\W\d_]+)+", c)]
            runs = [chunks[i] for i in joined
                    if not (i + 1 < len(chunks) and chunks[i + 1][:1] in "'\u2018\u2019")]
            tally["outside"] += len(runs) < len(joined)
            if not runs:
                continue
            tally["read"] += 1
            sung = lh._form_word_tokens(self.lex, line) or []
            if not all(c in sung for c in runs):
                miss.append(place)
        print(f"  lines with a hyphenated word before an apostrophe-led word "
              f"(not read by the rule): {tally['outside']}")
        counted(self, "lines with a hyphenated word between spaces", tally["read"])
        self.assertEqual(miss[:20], [], f"{len(miss)} line(s) break it")

if __name__ == "__main__":
    unittest.main()
