"""The reader's opening-quote rule (2026-10-16, `lyric_harness._opening_quotes`).

A word opened by a quoting U+2018 read as that word with an apostrophe in
front, a different word from the word itself, so four line pairs of one
collection counted as internal rhymes of a word with itself. A
token-initial U+2018/U+201B now leaves the word unless the word is a listed
leading elision. Every other apostrophe reads as written.

NO LINE HERE IS CHOSEN (the owner's rule of 1 Dec 2026). The first four
classes once read five cited lines and typed the rest; since 7 Dec 2026:
  * every song line is drawn by seed from the staged English collection
    (`quality/corpus_lines.py`), from a pool this file's own rule builds (a
    line printing a word that one U+2018 opens; a line printing one kind of
    apostrophe or double quotation mark and no U+2018 or U+201B);
  * runs of neighbouring lines of one song are drawn by the same seed
    from every such run of the collection that prints a word one U+2018
    opens (`corpus_lines.runs`);
  * a shape the collection does not print, or prints too seldom to draw
    from (U+201B, a doubled U+2018, a backtick, U+00B4, U+FF07, a curly or
    low double mark, a soft hyphen after the mark, a closing mark at the
    line's end), is BUILT from a drawn line by an edit the check states;
  * the stored declarations are every row of every imported set, and the
    ones on a quotation mark are found by this file's own rule.
Every expected answer follows from the rule: a word one printed U+2018
opens, unless it is a leading elision of the data, reads as the word the
reader read with the rule off, less its first mark; nothing else changes.
The run prints its seed, and `LYRIC_DRAW_SEED` draws other lines.

The classes from `AQuoteMarkBesideAWordsOwnApostrophe` on read no cited
line and are as they were, but for one change of 7 Dec 2026:
`ASavedSpellingWithTheWholeEdgeRunStillBinds` reads only the English song
files, no longer the two files of one artist's or one work's text.

    python3 quality/test_reader_quotes.py
"""
import functools
import json
import os
import random
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import lyric_harness as LH  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402


#: A SHAPE THAT DECIDES NOTHING BUT THE LENGTH (2026-12-07; the owner:
#: "Make every one of those tests draw catalog forms by seed").
#: ~~`plan --form=open`~~: the plan verb takes a catalog contract drawn by
#: seed among those that are one verse section with no rhyme, return or line
#: rule of their own, so the grade below is decided by the groups the test
#: declares and by nothing the shape adds. ONE SECTION: a shape of two
#: sections compares their lines across the seam, and that comparison
#: leaves a split end word unjudged (exit 2, END_WORD_UNREADABLE) on main
#: 59c0befb1 as on this branch: an older gap, recorded, not this test's
#: subject.
_PLAIN_KEYS = {"version", "scope", "id", "variant", "counts", "sections",
               "rhymeGroups", "returnGroups"}


def _plain_shape(contract):
    return (set(contract) <= _PLAIN_KEYS and not contract["rhymeGroups"]
            and not contract["returnGroups"]
            and len(contract["sections"]) == 1
            and all(s["role"] == "verse"
                    and set(s) <= {"unit", "role", "lines", "divisionPath"}
                    for s in contract["sections"]))


def plan_plain(plan, tag):
    """`plan(catalog_arg)` runs the plan verb with that one extra argument;
    -> the run of the first drawn plain shape that plans. A shape that
    cannot plan the request is passed over, as the planner itself does."""
    from quality import catalog_draw as CD
    tried = []
    for contract in CD.draw(12, tag, where=_plain_shape):
        made = plan("--catalog-contract=" + json.dumps(contract))
        if made.returncode == 0:
            return made
        tried.append(contract["id"])
    raise AssertionError(f"PREMISE: no drawn one-verse shape plans this "
                         f"request (tried {tried})")


SEED = CL.seed()


def counted(test, label, n):
    """Print how many cases a whole-population check read, and fail when it
    read none."""
    print(f"  {label}: {n}")
    test.assertGreater(n, 0, f"{label}: the rule read no case")


def texts(line):
    return [t.text for t in LH.reader_line(line).tokens]


def without_the_rule(fn):
    """Run `fn` with the opening-quote rule off: the reader as it was."""
    @functools.wraps(fn)
    def run(*a, **k):
        saved = LH._OPENING_QUOTES
        LH._OPENING_QUOTES = ""
        LH._reader_line_v2.cache_clear()
        try:
            return fn(*a, **k)
        finally:
            LH._OPENING_QUOTES = saved
            LH._reader_line_v2.cache_clear()
    return run


def _data_elisions():
    """-> every headword of the two data files that opens with an
    apostrophe, folded and in lower case: the leading elisions the reader's
    list is held to (`test_the_list_holds_every_apostrophe_headword_of_the_data`)."""
    heads = set()
    dic = ROOT / "cmudict.dict"
    if not dic.exists():
        dic = ROOT / "data" / "cmudict.dict"
    for row in dic.read_text(encoding="utf-8", errors="replace").splitlines():
        w = row.split(" ", 1)[0].split("(", 1)[0]
        if w.startswith("'") and len(w) > 1:
            heads.add(LH.fold_apostrophes(w).lower())
    for row in (ROOT / "data" / "eng_elision.tsv").read_text(encoding="utf-8").splitlines():
        w = row.split("\t", 1)[0]
        if w.startswith("'"):
            heads.add(LH.fold_apostrophes(w).lower())
    return heads


ELISIONS = _data_elisions()

_L = r"[^\W\d_]"
#: What may stand just before a mark that opens a word: anything but a
#: letter, a digit or another mark.
_EDGE = r"(?<![\w'\u2018\u2019`\u00b4\uff07])"
#: Where a quoting U+2018 may stand: at the line's start or after a space.
#: A mark after a dash or another sign (`--‘The`) is read as one token with
#: that sign by the frozen scheme v1, which the declaration checks compare
#: against, so such lines are not drawn.
_OPEN_EDGE = r"(?:^|(?<=\s))"
#: One U+2018 opening a run of at least three letters. Every leading
#: elision of the data spelled with fewer letters (`'em`, `'m`, `'s`) and
#: every enclitic the reader lists is left out by the count alone.
_OPENS = re.compile(_OPEN_EDGE + "\u2018(?=" + _L + "{3})")
#: The same, with the word whole: letters only, closed by no mark.
_QUOTED_WORD = re.compile(_OPEN_EDGE + "\u2018(" + _L + "{3,})(?![\\w'\u2018\u2019])")


def _no_aside(line):
    """No U+201B, and no bracket that would set words aside (`strip_parens`)."""
    return "\u201b" not in line and not set("()[]") & set(line)


def _quoted(line):
    """THE POOL OF QUOTED LINES: every U+2018 of the line opens a word of
    three letters or more, and at least one such word, letters only, is no
    leading elision of the data."""
    return (_no_aside(line)
            and line.count("\u2018") == len(_OPENS.findall(line))
            and any(("'" + m.group(1)).lower() not in ELISIONS
                    for m in _QUOTED_WORD.finditer(line)))


def _plain(line):
    """A line of plain letters, four words or more: what a built line is
    built from."""
    return (bool(re.fullmatch(r"[A-Za-z][A-Za-z ,.;:!?]*", line))
            and len(line.split()) >= 4)


@without_the_rule
def _as_it_was(line, strip_parens=True):
    """-> [(token text, its raw first character)] with the rule off."""
    return [(t.text, line[t.pieces[0][0]])
            for t in LH.reader_line(line, strip_parens=strip_parens).tokens]


def _expected(line):
    """-> the tokens THE RULE gives `line`: each token the reader read with
    the rule off, less its first mark where that mark was a printed U+2018
    and the token is no leading elision of the data."""
    return [text[1:] if raw == "\u2018" and text.lower() not in ELISIONS else text
            for text, raw in _as_it_was(line)]


def _quoted_token(line):
    """-> (index, word): the first token a printed U+2018 opens that reads,
    with the rule off, as the mark and then letters only, and is no leading
    elision of the data; None when the line holds none."""
    for k, (text, raw) in enumerate(_as_it_was(line)):
        if (raw == "\u2018" and text[1:].isalpha() and len(text) >= 4
                and text.lower() not in ELISIONS):
            return k, text[1:]
    return None


PLAIN = CL.lines(3, "test_reader_quotes/plain", where=_plain)
#: The floor of files a quoted pool must span. The collection prints a word
#: one U+2018 opens in 56 files when this was written (53 hold a run of four
#: lines with one), just above the draw's own floor of 50; a floor of 40
#: keeps one edit of the collection from failing this whole file at import.
QUOTED_FLOOR = 40
DRAWN_QUOTED = CL.lines(5, "test_reader_quotes/quoted", where=_quoted,
                        min_files=QUOTED_FLOOR)
#: BUILT as well: each drawn quoted line with the first three words of a
#: drawn plain line written before it, so a quoted word stands inside a
#: line and not only at its start (the collection prints too few lines
#: quoted only inside to draw them from).
QUOTED = DRAWN_QUOTED + [" ".join(PLAIN[0].split()[:3]) + " " + line
                         for line in DRAWN_QUOTED]
#: The quoted lines with their first quoted word, where the reader finds
#: one (a CONTROL in `TheQuotedWordIsTheWord` counts the rest).
QUOTED_AT = [(line, _quoted_token(line)) for line in QUOTED]
FOUND = [(line, k, w) for line, got in QUOTED_AT if got for k, w in [got]]
print(f"seed {SEED} ({CL.SEED_ENV} to draw others): {len(DRAWN_QUOTED)} "
      f"quoted lines drawn, {len(FOUND)} of {len(QUOTED)} with a quoted word found")
#: WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~the drawn
#: lines (`QUOTED`, `FOUND`) alone~~ for the checks on the rule's own
#: reading and the source spans. Every quoted line of the collection, in
#: file and line order, and each with the same drawn three words written
#: before it. The checks that judge relations or bind declarations keep
#: the drawn lines, each with its size stated there.
EVERY_DRAWN = [l for ls in CL.pool(_quoted).values() for l in ls]
EVERY_QUOTED = EVERY_DRAWN + [" ".join(PLAIN[0].split()[:3]) + " " + line
                              for line in EVERY_DRAWN]
EVERY_FOUND = [(line, k, w) for line in EVERY_QUOTED
               for got in [_quoted_token(line)] if got for k, w in [got]]
print(f"every quoted line: {len(EVERY_DRAWN)}, {len(EVERY_FOUND)} of "
      f"{len(EVERY_QUOTED)} with a quoted word found")


def _unquoted(line, k):
    """-> `line` with the U+2018 that opens token `k` taken out: the same
    words, printed without the mark."""
    at = LH.reader_line(line).tokens[k].pieces[0][0] - 1
    assert line[at] == "\u2018", (line, k)
    return line[:at] + line[at + 1:]


def _marked(line, k, mark):
    """-> `line` with `mark` written just before token `k`."""
    at = LH.reader_line(line).tokens[k].pieces[0][0]
    return line[:at] + mark + line[at:]


#: Two runs of four neighbouring lines of one song, each printing a word one
#: U+2018 opens (`_quoted`), with no aside.
QUOTED_RUNS = CL.runs(2, 4, "test_reader_quotes/runs", where=lambda r: (
    any(_quoted(l) for l in r) and all(_no_aside(l) for l in r)),
    min_files=QUOTED_FLOOR)


class TheQuotedWordIsTheWord(unittest.TestCase):
    """The quoted word is the same word as its unquoted repeat."""

    def test_premise_the_draw_holds_quoted_words(self):
        # CONTROL: the pool's own rule finds a quoted word the reader reads,
        # with the rule off, as the mark and then letters, in most of the
        # drawn lines. The ones it does not are passed over below.
        self.assertGreaterEqual(len(FOUND), 6, QUOTED_AT)

    def test_the_quoted_word_is_the_word(self):
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~the
        # drawn `QUOTED` and `FOUND`~~. Every quoted line and its built twin
        # (`EVERY_QUOTED`, `EVERY_FOUND`). Under a second.
        counted(self, "quoted lines read", len(EVERY_QUOTED))
        counted(self, "quoted words found", len(EVERY_FOUND))
        wrong = [line for line in EVERY_QUOTED
                 if texts(line) != _expected(line)]
        wrong += [(line, k, w) for line, k, w in EVERY_FOUND
                  if texts(line)[k] != w]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} line(s) not read "
                         f"as the rule says")

    def test_no_internal_rhyme_of_a_word_with_itself(self):
        # Each drawn run of neighbouring lines: every line pair holds
        # exactly the relations it holds with the opening marks taken out
        # of the text, so no relation is found on a word and its own quoted
        # spelling.
        from quality import relations as RF
        from quality.revise import _relation_phonology
        phon = _relation_phonology()
        for run in QUOTED_RUNS:
            lines = list(run["lines"])
            bare = [_OPENS.sub("", l) for l in lines]
            with self.subTest(file=run["file"], row=run["row"]):
                self.assertNotEqual(bare, lines)
                self.assertEqual(RF.whole_vocabulary_pairs(lines, phon),
                                 RF.whole_vocabulary_pairs(bare, phon))
        # BUILT, because a drawn run seldom repeats its quoted word: each
        # quoted line beside a drawn plain line that opens on the same word
        # unquoted, the shape of the four pairs that once counted a word as
        # rhyming with itself. The pair holds exactly the relations it holds
        # with the line's mark taken out.
        # Too big for a whole-population pass (2026-12-11): every quoted
        # line and its built twin with a quoted word found (`EVERY_FOUND`),
        # 548 at the default seed, about 100 s measured.
        for line, k, w in FOUND:
            partner = " ".join([w] + PLAIN[2].split()[1:])
            pair, bare = [line, partner], [_unquoted(line, k), partner]
            with self.subTest(line=line, partner=partner):
                self.assertEqual(RF.whole_vocabulary_pairs(pair, phon),
                                 RF.whole_vocabulary_pairs(bare, phon))


#: THE POOLS OF LINES THE RULE LEAVES AS THEY WERE: each prints one kind of
#: apostrophe or double quotation mark, and none prints U+2018 or U+201B.
#: One line is drawn from each pool.
def _leading(mark, elision):
    """A word of three letters or more that `mark` opens, letters only,
    that is (or is not) a leading elision of the data. The count leaves out
    every enclitic (`'d`, `'s`), as `_OPENS` does."""
    rx = re.compile(_EDGE + mark + "(" + _L + "{3,})(?![\\w'\u2018\u2019])")
    return lambda l: any((("'" + m.group(1)).lower() in ELISIONS) == elision
                         for m in rx.finditer(l))


_UNCHANGED_POOLS = {
    "listed elision, U+2019": _leading("\u2019", True),
    "listed elision, straight": _leading("'", True),
    "unlisted word, U+2019": _leading("\u2019", False),
    "unlisted word, straight": _leading("'", False),
    "apostrophe inside a word": lambda l: bool(
        re.search(_L + "['\u2019]" + _L, l)),
    "apostrophe ending a word": lambda l: bool(
        re.search(_L + "['\u2019](?![\\w'\u2018\u2019])", l)),
    "spaced enclitic": lambda l: bool(
        re.search(r"(?<=\s)['\u2019](m|re|ve|d|ll|s|t|n)(?![\w'\u2019])", l)),
    "straight double mark": lambda l: '"' in l,
}
UNCHANGED_DRAWN = {
    name: CL.lines(1, "test_reader_quotes/unchanged/" + name, where=lambda l, f=f: (
        _no_aside(l) and "\u2018" not in l and f(l)))[0]
    for name, f in _UNCHANGED_POOLS.items()}


def _wrapped(line, open_mark, close_mark):
    """-> `line` with its first word set between the two marks."""
    first, _, rest = line.partition(" ")
    return f"{open_mark}{first}{close_mark} {rest}"


def _elision_set_with_u2018(line):
    """-> `line` with the U+2019 of its first leading elision of the data
    printed as U+2018 instead."""
    rx = re.compile(_EDGE + "\u2019(" + _L + "+)(?![\\w'\u2018\u2019])")
    m = next(m for m in rx.finditer(line)
             if ("'" + m.group(1)).lower() in ELISIONS)
    return line[:m.start()] + "\u2018" + line[m.start() + 1:]


#: BUILT, because the collection prints these marks in too few files to draw
#: from (the curly double marks) or in none (U+201B, U+00B4, U+FF07, U+201E):
#: a drawn plain line with its first word set between the marks, and a
#: listed elision of a drawn line printed with U+2018 instead of U+2019.
UNCHANGED_BUILT = {
    "curly double marks": _wrapped(PLAIN[0], "\u201c", "\u201d"),
    "low double mark": _wrapped(PLAIN[0], "\u201e", "\u201c"),
    "backticks": _wrapped(PLAIN[1], "`", "`"),
    "acute accents": _wrapped(PLAIN[1], "\u00b4", "\u00b4"),
    "wide apostrophes": _wrapped(PLAIN[2], "\uff07", "\uff07"),
    "straight marks": _wrapped(PLAIN[2], "'", "'"),
    "listed elision, U+2018": _elision_set_with_u2018(
        UNCHANGED_DRAWN["listed elision, U+2019"]),
}
UNCHANGED = {**UNCHANGED_DRAWN, **UNCHANGED_BUILT}
#: WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~one line
#: drawn from each pool (`UNCHANGED_DRAWN`, still the line
#: `test_a_declaration_on_a_kept_mark_binds_as_before` reads)~~. What
#: `test_unchanged_lines` reads: every line of every pool, every line of the
#: U+2019 elision pool with its elision printed as U+2018, and the other
#: built lines. About 32 s.
UNCHANGED_EVERY = {
    **{name: [l for ls in CL.pool(lambda l, f=f: (
        _no_aside(l) and "\u2018" not in l and f(l))).values() for l in ls]
       for name, f in _UNCHANGED_POOLS.items()},
    **{kind: [line] for kind, line in UNCHANGED_BUILT.items()},
}
UNCHANGED_EVERY["listed elision, U+2018"] = [
    _elision_set_with_u2018(l)
    for l in UNCHANGED_EVERY["listed elision, U+2019"]]


class EverythingElseReadsAsWritten(unittest.TestCase):

    def test_unchanged_lines(self):
        for kind, lines in UNCHANGED_EVERY.items():
            counted(self, f"lines read, {kind}", len(lines))
        before = without_the_rule(
            lambda: {k: [LH.reader_line(s) for s in ls]
                     for k, ls in UNCHANGED_EVERY.items()})()
        moved = [(kind, line) for kind, lines in UNCHANGED_EVERY.items()
                 for line, was in zip(lines, before[kind])
                 if LH.reader_line(line) != was]
        self.assertEqual(moved[:5], [], f"{len(moved)} line(s) read "
                         f"otherwise with the rule on")

    def test_a_listed_elision_keeps_its_mark_in_either_typography(self):
        # Every leading elision of the data, set in each of the three marks
        # before a drawn line, reads with its mark.
        for e in sorted(ELISIONS):
            for m in ("\u2018", "\u2019", "'"):
                line = f"{m}{e[1:]} {PLAIN[0]}"
                with self.subTest(line=line):
                    self.assertEqual(texts(line)[0], e)

    def test_the_list_holds_every_apostrophe_headword_of_the_data(self):
        self.assertTrue(ELISIONS)
        self.assertEqual(ELISIONS - LH.LEADING_ELISIONS, set())


class SourceSpans(unittest.TestCase):
    """The mark leaves the word, never the line: every piece slices the raw
    line to the token's text, and the dropped mark sits just before it."""

    #: BUILT from a drawn plain line: a soft hyphen after an opening mark,
    #: a reversed opening mark (U+201B), and a word set between U+2018 and
    #: U+2019, on its first three words.
    @staticmethod
    def built():
        w = PLAIN[1].split(" ")
        return " ".join(["\u2018\u00ad" + w[0], "\u201b" + w[1],
                         "\u2018" + w[2] + "\u2019"] + w[3:])

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~the
    # drawn `QUOTED` and `FOUND`~~. Both checks below read every quoted line
    # and its built twin (`EVERY_QUOTED`, `EVERY_FOUND`). Under a second.
    def test_pieces_slice_the_source(self):
        counted(self, "quoted lines sliced", len(EVERY_QUOTED))
        wrong = []
        for line in EVERY_QUOTED + [self.built()]:
            rl = LH.reader_line(line)
            for t in rl.tokens + rl.runs:
                raw = "".join(line[a:b] for a, b in t.pieces).replace("\u00ad", "")
                if LH.normalise_word(raw) != t.text:
                    wrong.append((line, t.text))
            if rl.text != line:
                wrong.append((line, rl.text))
        for line, k, _w in EVERY_FOUND:
            tok = LH.reader_line(line).tokens[k]
            if line[tok.pieces[0][0] - 1] != "\u2018":
                wrong.append((line, k))
        self.assertEqual(wrong[:5], [], f"{len(wrong)} piece(s) or line(s)")

    def test_the_end_word_and_raw_run_still_agree(self):
        # Each quoted line, and the same line closed by U+2019 after its
        # last character (BUILT: the collection prints too few lines that
        # close so to draw from).
        counted(self, "quoted lines read at the end", len(EVERY_QUOTED))
        wrong = [printed for line in EVERY_QUOTED
                 for printed in (line, line + "\u2019")
                 if LH.printed_endpoint(LH.reader_line(printed)) is not None]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} line(s)")


def _stored_sets():
    """-> [(path, key, rows)]: every imported set of stored declarations."""
    out = []
    for path in sorted(ROOT.glob("imports/**/pronunciations/*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for key, payload in data.items():
            if isinstance(payload, dict):
                out.append((path, key, list(payload.get("pronunciations", ()))))
    return out


def _on_a_mark(row, strip_parens):
    """True when THE RULE takes the declared word's first mark off: the
    word is a token the reader reads with the rule off, its raw first
    character there is U+2018, and it is no leading elision of the data."""
    old = _as_it_was(row["line"], strip_parens)
    words = [text for text, _raw in old]
    if row["word"] not in words:
        return False
    text, raw = old[words.index(row["word"])]
    return raw == "\u2018" and text.lower() not in ELISIONS


class DeclaredPronunciations(unittest.TestCase):
    # Too big for a whole-population pass (2026-12-11): every quoted line
    # and its built twin with a quoted word found (`EVERY_FOUND`), 548 at
    # the default seed, about 450 s measured for this class. It reads the drawn `FOUND`.

    def row(self, line, token, word):
        return {"line": line, "token": token, "word": word, "phones": ["DH", "IH1", "S"],
                "basis": "declared", "source": "the singer"}

    def test_a_declaration_naming_the_quoted_spelling_binds_and_is_read(self):
        from quality.pronunciation import validate_choices
        lex = LH.Lexicon(strip_parens=True, pronunciations=None)
        for line, k, w in FOUND:
            for word in ("\u2018" + w, "'" + w):
                with self.subTest(line=line, word=word):
                    bound = validate_choices([self.row(line, k + 1, word)], lex)
                    self.assertEqual([(b["token"], b["word"]) for b in bound], [(k + 1, w)])
            read = LH.Lexicon(strip_parens=True,
                              pronunciations=[self.row(line, k + 1, "\u2018" + w)])
            reader = read.for_line(line).for_token(k)
            with self.subTest(line=line):
                self.assertEqual(reader.entries[w.lower()], [["DH", "IH1", "S"]])

    def test_the_exception_needs_the_dropped_mark_in_the_source(self):
        # Only the occurrence the reader took a printed opening quote off:
        # the source's own mark or its fold, once. An unquoted token, another
        # leading mark, a doubled one, or a mark the source does not print
        # there is an ordinary spelling, refused as one -- under v2 and v1.
        # U+201B is never word material (the reader does not fold it), so no
        # mark was taken off a word it opens. BUILT from each drawn quoted
        # line: the line with the mark taken out, with U+201B in its place,
        # and with it doubled.
        from quality.pronunciation import validate_choices
        refused = []
        for line, k, w in FOUND:
            bare = _unquoted(line, k)
            refused += [(bare, k + 1, s) for s in (
                "\u2018" + w, "'" + w, "\u2019" + w, "''" + w, "\u2018\u2018" + w, "\u201b" + w)]
            refused += [(line, k + 1, s) for s in (
                "\u2019" + w, "''" + w, "\u2018'" + w, "\u201b" + w, "`" + w)]
            refused += [(_marked(bare, k, "\u201b"), k + 1, s) for s in (
                "\u2018" + w, "\u201b" + w, "'" + w)]
            refused += [(_marked(bare, k, "\u2018\u2018"), k + 1, s) for s in (
                "'" + w, "\u2018" + w)]
        for scheme in ("v2", "v1"):
            lex = LH.Lexicon(strip_parens=True, pronunciations=None, reader_scheme=scheme)
            for line, token, word in refused:
                with self.subTest(scheme=scheme, line=line, word=word):
                    with self.assertRaisesRegex(ValueError, "exact sung token"):
                        validate_choices([self.row(line, token, word)], lex)
        lex = LH.Lexicon(strip_parens=True, pronunciations=None, reader_scheme="v2")
        for line, k, w in FOUND:
            for word in ("\u2018" + w, "'" + w, w):
                with self.subTest(line=line, word=word):
                    got = validate_choices([self.row(line, k + 1, word)], lex)
                    self.assertEqual([(b["token"], b["word"]) for b in got], [(k + 1, w)])

    def test_v1_validation_is_unchanged(self):
        # Under v1 the mark is part of the word: the quoted spelling binds as
        # written and the bare word is refused, exactly as before the rule.
        # CONTROL: v1 reads the quoted token where v2 does, as the mark and
        # the word; a line where it does not is passed over and counted.
        from quality.pronunciation import validate_choices
        lex = LH.Lexicon(strip_parens=True, pronunciations=None, reader_scheme="v1")
        judged = 0
        for line, k, w in FOUND:
            spans = LH.reader_token_spans(line, True, "v1")
            if len(spans) <= k or spans[k][0] != "'" + w:
                print(f"  passed over (v1 reads token {k + 1} otherwise): {line!r}")
                continue
            judged += 1
            with self.subTest(line=line):
                got = validate_choices([self.row(line, k + 1, "'" + w)], lex)
                self.assertEqual([(b["token"], b["word"]) for b in got], [(k + 1, "'" + w)])
                with self.assertRaisesRegex(ValueError, "exact sung token"):
                    validate_choices([self.row(line, k + 1, w)], lex)
        self.assertGreater(judged, 0, "PREMISE: a quoted line v1 reads alike")

    def test_a_rebind_off_an_unquoted_token_is_refused(self):
        # BUILT from each drawn quoted line: the line with the mark taken
        # out, then with U+2019 or two straight marks before that word.
        # CONTROL: v1 reads the bare word at the same token; a line where it
        # does not is passed over and counted.
        from quality.pronunciation import rebind_occurrences
        judged = 0
        for line, k, w in FOUND:
            bare = _unquoted(line, k)
            spans = LH.reader_token_spans(bare, True, "v1")
            if len(spans) <= k or spans[k][0] != w:
                print(f"  passed over (v1 reads token {k + 1} otherwise): {bare!r}")
                continue
            judged += 1
            row = dict(self.row(bare, k + 1, w))
            with self.subTest(line=bare):
                self.assertEqual(rebind_occurrences([row], "v1", "v2")[0]["token"], k + 1)
            for marked in (_marked(bare, k, "\u2019"), _marked(bare, k, "''")):
                with self.subTest(line=marked):
                    got = LH.reader_token_spans(marked, True, "v1")[k][0]
                    bad = dict(self.row(marked, k + 1, got))
                    try:
                        out = rebind_occurrences([bad], "v1", "v2")
                    except ValueError:
                        continue
                    self.assertEqual(LH.reader_token_spans(marked, True, "v2")[out[0]["token"] - 1][0], got)
        self.assertGreater(judged, 0, "PREMISE: a bare line v1 reads alike")

    def test_a_declaration_on_a_kept_mark_binds_as_before(self):
        # A drawn line where a straight mark opens a word that is no leading
        # elision of the data: the reader keeps that mark, and a declaration
        # naming the word with it binds there.
        from quality.pronunciation import validate_choices
        lex = LH.Lexicon(strip_parens=True, pronunciations=None)
        line = UNCHANGED_DRAWN["unlisted word, straight"]
        words = texts(line)
        j = next(i for i, t in enumerate(words)
                 if t.startswith("'") and t[1:].isalpha()
                 and t.lower() not in ELISIONS)
        bound = validate_choices([self.row(line, j + 1, words[j])], lex)
        self.assertEqual([(b["token"], b["word"]) for b in bound], [(j + 1, words[j])])

    def test_every_stored_declaration_still_finds_its_word(self):
        # Every row of every imported set: the word it declares sits at the
        # same token as with the rule off, as written or as its quoted
        # spelling (`declared_spelling`), under either paren declaration.
        from quality.pronunciation import declared_spelling
        rows = [r for _p, _k, rs in _stored_sets() for r in rs]
        self.assertGreater(len(rows), 100)
        quoted, on_mark = [], []
        for sp in (True, False):
            before = without_the_rule(
                lambda: {r["line"]: [t.text for t in LH.reader_line(r["line"], strip_parens=sp).tokens]
                         for r in rows})()
            for r in rows:
                old = before[r["line"]]
                if r["word"] not in old:
                    continue
                j = old.index(r["word"])
                toks = LH.reader_line(r["line"], strip_parens=sp).tokens
                now = [t.text for t in toks]
                with self.subTest(line=r["line"], word=r["word"], strip_parens=sp):
                    self.assertEqual(len(now), len(old))
                    self.assertTrue(now[j] == r["word"] or declared_spelling(
                        r["word"], now[j], r["line"], toks[j].pieces))
                if now[j] != r["word"]:
                    quoted.append((r["line"], r["word"], now[j]))
                if _on_a_mark(r, sp):
                    on_mark.append((r["line"], r["word"], r["word"][1:]))
        # The stored declarations whose word now reads otherwise are exactly
        # the ones THE RULE takes a mark off, each read as the word less it.
        self.assertTrue(on_mark, "PREMISE: a stored declaration on a quotation mark")
        self.assertEqual(sorted(set(quoted)), sorted(set(on_mark)))

    def test_the_pinned_set_on_a_quotation_mark_rebinds_and_binds(self):
        # Every imported set holding a declaration on a quotation mark (this
        # file's own rule, with the asides kept): rebound from v1 to v2, it
        # binds that word less its mark at the same token, with no notice.
        from quality.pronunciation import numbering_of, rebind_occurrences, validate_choices
        judged = 0
        for path, key, rows in _stored_sets():
            marked = [r for r in rows if _on_a_mark(r, False)]
            if not marked:
                continue
            judged += 1
            once = rebind_occurrences(rows, "v1", "v2", strip_parens=False)
            lex = LH.Lexicon(strip_parens=False, pronunciations=None)
            lex._numbering_guard, lex._numbering_notices = True, []
            bound = validate_choices([dict(r, numbering=numbering_of(lex)) for r in once], lex)
            for r in marked:
                with self.subTest(set=f"{path.name}:{key}", word=r["word"]):
                    self.assertIn((r["token"], r["word"][1:]),
                                  [(b["token"], b["word"]) for b in bound])
            self.assertEqual(lex._numbering_notices, [])
        self.assertGreater(judged, 0, "PREMISE: a stored set on a quotation mark")


# DRAWN 2026-12-10 (typed words, round 3): ~~"they said", "we sang it", "the
# night was"; the draft "Down the road past the old mill gate" / "I walk
# alone and I sing it" / "Night holds still with a slow low" / "Dawn comes up
# and the morning is late"~~. The words set around a word under test, and
# the lines of the four-line drafts below, are drawn by seed.
@functools.lru_cache(maxsize=None)
def _readings():
    """-> {word: [phones, ...]}: every reading of every word of the staged
    `cmudict.dict`, read as text (`CL.cmudict` keeps only the first)."""
    dic = ROOT / "cmudict.dict"
    if not dic.exists():
        dic = ROOT / "data" / "cmudict.dict"
    out = {}
    for raw in dic.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.split("#")[0].split()
        if len(parts) < 2 or raw.startswith(";;;"):
            continue
        out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                       []).append(tuple(parts[1:]))
    return out


_WORDS_ONLY = re.compile(r"[A-Za-z]{2,}(?: [A-Za-z]{2,})+")


def _letters_only(line):
    """A line of words of two plain letters or more, single-spaced, every
    one read by the dictionary: no apostrophe, quotation mark, hyphen or
    stop, so each word is a token of its own and joins no neighbour."""
    return bool(_WORDS_ONLY.fullmatch(line)) and CL.readable(line)


def _frame(n, tag, avoid=()):
    """-> the first `n` words, in lower case, of a drawn letters-only line:
    a frame set before (or after) a word under test. Each frame word has a
    stressed first reading, so a frame word that ends a line is no word of
    the unstressed class (`AWordWithNoStressIsHeardStressedAtALineEnd`);
    no word of `avoid` is among them."""
    def where(line):
        ws = line.lower().split()[:n]
        return (_letters_only(line) and len(ws) == n
                and not set(ws) & set(avoid)
                and all(any(p[-1] in "12" for p in CL.cmudict()[w])
                        for w in ws))
    return " ".join(CL.lines(1, tag, where=where)[0].lower().split()[:n])


#: The frame of the single lines (two words), the frame of a line under
#: test that the reader may fuse its end word into (three words), and the
#: frame of its partner line (three words, none of them the other's).
FRAME_SAID = _frame(2, "test_reader_quotes/frame/said")
FRAME_SANG = _frame(3, "test_reader_quotes/frame/sang")
FRAME_NIGHT = _frame(3, "test_reader_quotes/frame/night",
                     avoid=FRAME_SANG.split())


def _outer(line):
    """An outer line of a draft: letters only, six to nine words."""
    return _letters_only(line) and 6 <= len(line.split()) <= 9


def _body(line):
    """A line whose first seven words are a draft line's body."""
    return _letters_only(line) and len(line.split()) >= 8


def _unstressed_rimes():
    """-> the rimes of every dictionary word whose every reading has one
    vowel and no stress: the rimes a class word's partner is drawn on."""
    out = set()
    for rs in _readings().values():
        if all(sum(p[-1].isdigit() for p in r) == 1
               and not any(p[-1] in "12" for p in r) for r in rs):
            for r in rs:
                i = next(k for k, p in enumerate(r) if p[-1].isdigit())
                out.add(tuple(re.sub(r"\d", "", p) for p in r[i:]))
    return out


def _draft_lines():
    """-> (body, tail, outers): the four-line drafts' lines. Body and tail
    are the first seven words of two drawn lines, so the word set after
    them is the line's eighth token; each outer pair is a drawn rhyme pair
    (`CL.draw_pairs`), the A pair of an ABAC draft, ending on no rime a slot
    word or its partner is drawn on. The four lines open on four different
    words."""
    avoid = _unstressed_rimes()
    bodies, opens = [], set()
    for b in CL.lines(8, "test_reader_quotes/draft/body", where=_body):
        if b.split()[0].lower() not in opens and len(bodies) < 2:
            opens.add(b.split()[0].lower())
            bodies.append(" ".join(b.split()[:7]))
    outers = [(head, late) for head, late in CL.draw_pairs(
        12, "test_reader_quotes/draft/outer", where=_outer)
        if CL.end_key(head, "rhyme") not in avoid
        and len({head.split()[0].lower(), late.split()[0].lower()}) == 2
        and not {head.split()[0].lower(), late.split()[0].lower()} & opens]
    if len(bodies) < 2 or not outers:
        raise AssertionError(
            f"PREMISE: no drawn outer pair and bodies open on four different "
            f"words with an outer rime no slot word is drawn on "
            f"({CL.SEED_ENV}={SEED})")
    return bodies[0], bodies[1], outers


def _vowels_and_codas(word):
    """-> (every vowel, every last run of consonants) of every reading of
    `word` and of its spelling without edge marks, from the dictionary."""
    vowels, codas = set(), set()
    for key in {word.lower(), word.lower().strip("'")}:
        for r in _readings().get(key, ()):
            at = [i for i, p in enumerate(r) if p[-1].isdigit()]
            vowels |= {r[i][:-1] for i in at}
            codas.add(tuple(r[at[-1] + 1:]) if at else tuple(r))
    return vowels, codas


def _outer_apart(*words):
    """-> the first drawn outer pair whose end shares no vowel and no last
    consonants with any reading of `words`: the A pair of a draft is then
    no relation of the lines set beside it, as the typed pair was meant to
    be."""
    seen = [_vowels_and_codas(w) for w in words]
    for head, late in OUTERS:
        k = CL.end_key(head, "rhyme")
        if not any(k[0] in v or tuple(k[1:]) in c for v, c in seen):
            return head, late
    raise AssertionError(f"PREMISE: no drawn outer pair stands apart from "
                         f"{words} ({CL.SEED_ENV}={SEED})")


BODY, TAIL, OUTERS = _draft_lines()


# DRAWN 2026-12-11 (the owner's rule allows no KEEP; the reviewer's route):
# ~~KEPT TYPED (owner's ruling, 2026-11-23): 'cause/buzz and 'em/hum are the
# owner's chosen examples~~. The four checks that read those two typed pairs
# (the owner's ruling on the class, 2026-11-23) read two pairs each drawn by
# this rule instead.
def _rime(r):
    """-> (the last vowel without its mark, the sounds after it) of one
    reading, and the vowel's mark; None when the reading has no vowel."""
    at = [i for i, p in enumerate(r) if p[-1].isdigit()]
    if not at:
        return None
    return (r[at[-1]][:-1],) + tuple(r[at[-1] + 1:]), r[at[-1]][-1]


def _onset(r):
    """-> the sounds before a reading's first vowel."""
    at = [i for i, p in enumerate(r) if p[-1].isdigit()]
    return tuple(r[:at[0]]) if at else tuple(r)


@functools.lru_cache(maxsize=None)
def _stressed_rimes():
    """-> {rime: [word, ...]}: every word of plain lower-case letters whose
    first raw `cmudict.dict` reading has one vowel, with primary stress,
    filed under that reading's rime, in the dictionary's order."""
    out = {}
    for w, rs in _readings().items():
        if w.isalpha() and w.islower() and sum(
                p[-1].isdigit() for p in rs[0]) == 1:
            rime, mark = _rime(rs[0])
            if mark == "1":
                out.setdefault(rime, []).append(w)
    return out


def _sung_stress_pairs(words, n, tag, vocabulary):
    """-> n (class word, partner) pairs, drawn by the run's seed and `tag`.

    THE RULE. The class word is drawn from `words`, the class the caller
    computed by rule (one vowel and no stress in its own entry, heard
    stressed at a line's end), among the words of `vocabulary`. Its partner
    is drawn from the raw `cmudict.dict` phones (`_readings`), among the
    words of `vocabulary` too: a word of plain lower-case letters whose first
    reading has one vowel, with primary stress, and ends on the rime (the
    vowel and the sounds after it) of the class word's first reading; no
    reading of it opens on the onset of a reading of the class word or of
    its bare spelling (a different onset), and none is a reading of either
    (no homophone). A class word one of whose own or bare readings already
    ends on that rime under stress is passed over, so the pair rhymes only
    through the stressed hearing. PREMISE: fails when fewer than `n` class
    words have a partner."""
    raw = _readings()
    rng = random.Random(f"{SEED}/test_reader_quotes/{tag}")
    pool = sorted(w for w in words if w in raw and w in vocabulary)
    rng.shuffle(pool)
    out = []
    for w in pool:
        first = raw[w][0]
        if sum(p[-1].isdigit() for p in first) != 1:
            continue
        rime = _rime(first)[0]
        theirs = list(raw[w]) + list(raw.get(w.strip("'"), ()))
        if any(_rime(r) and _rime(r)[0] == rime and _rime(r)[1] in "12"
               for r in theirs):
            continue
        opens = {_onset(r) for r in theirs}
        partners = [p for p in _stressed_rimes().get(rime, ())
                    if p in vocabulary and p != w.strip("'")
                    and not {_onset(r) for r in raw[p]} & opens
                    and not set(raw[p]) & set(theirs)]
        if partners:
            out.append((w, rng.choice(partners)))
            if len(out) == n:
                print(f"  {tag}: drawn pairs {out} ({CL.SEED_ENV}={SEED})")
                return out
    raise AssertionError(f"PREMISE: {len(out)} of {n} class words drawn "
                         f"with a partner ({tag}, {CL.SEED_ENV}={SEED})")


class AQuoteMarkBesideAWordsOwnApostrophe(unittest.TestCase):
    """A word spelled with an apostrophe at its edge, typed with a quotation
    mark beside that apostrophe, is still that word (2026-11-23; found by the
    planner owner in the review of bug hunt finding 18's fix, measured by the
    coordinator, test written by the coordinator).

    The fold makes every apostrophe `'`. So a word that ends in its own
    apostrophe and is closed by a single quotation mark read as a token with
    two marks on its end: no dictionary entry, and for some words a different
    set of readings from the word itself. The same at the front, where an
    opening mark stands before a word that starts with its own apostrophe.
    A double quotation mark in either place was already dropped.

    THE RULE: a run of apostrophes at either edge of a token is one mark, and
    a leading run made only of opening quotation marks leaves the word.
    Scheme v2 only; scheme v1 is frozen.

    Nothing here is a chosen example. The words are every dictionary word
    that ends in an apostrophe and every one that starts with one, spelled
    with letters and apostrophes only.
    """

    CLOSING = ("’", "'")
    OPENING = ("‘", "’", "'")

    @classmethod
    def setUpClass(cls):
        cls.lex = LH.Lexicon(strip_parens=True, pronunciations=None)
        words = sorted(w for w in cls.lex.entries
                       if "'" in w and len(w) > 2
                       and w.replace("'", "").isalpha())
        cls.ends = [w for w in words
                    if w.endswith("'") and not w.startswith("'")]
        cls.fronts = [w for w in words
                      if w.startswith("'") and not w.endswith("'")]
        cls.inner = [w for w in words
                     if not w.startswith("'") and not w.endswith("'")]
        cls.plain = sorted(w for w in cls.lex.entries
                           if w.isalpha() and len(w) > 2)

    @staticmethod
    def tokens(line, scheme="v2"):
        return LH.line_tokens(line, scheme=scheme)

    def reading(self, line):
        """-> the line's end as the rhyme judge hears it, every reading."""
        anchors = LH.line_anchors(self.lex, line)[0]
        return sorted(tuple((s["nucleus"], tuple(s["coda"]), tuple(s["onset"]),
                             s["stress"]) for s in a) for a in anchors)

    def lines(self):
        """-> (the line with a mark beside the word's own apostrophe, the
        line without it), for every word, each mark, at the line's end and
        at its start, beside the drawn frame `FRAME_SAID`."""
        # DRAWN 2026-12-10 (typed words, round 3): ~~they said~~.
        f = FRAME_SAID
        for w in self.ends:
            for m in self.CLOSING:
                yield f"{f} {w}{m}", f"{f} {w}"
                yield f"{w}{m} {f}", f"{w} {f}"
        for w in self.fronts:
            for m in self.OPENING:
                yield f"{f} {m}{w}", f"{f} {w}"
                yield f"{m}{w} {f}", f"{w} {f}"

    def test_the_premise_holds(self):
        # The dictionary has such words, in number, so no check below can
        # pass by having nothing to read.
        self.assertGreater(len(self.ends), 500)
        self.assertGreater(len(self.fronts), 5)
        self.assertGreater(len(self.inner), 5000)

    def test_the_mark_beside_the_apostrophe_leaves_the_word(self):
        wrong = [(marked, self.tokens(marked))
                 for marked, plain in self.lines()
                 if self.tokens(marked) != self.tokens(plain)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} line(s) read as "
                         f"different words with the mark there")

    def test_the_end_word_is_the_word(self):
        wrong = [marked for marked, plain in self.lines()
                 if LH.raw_final_token(marked, scheme="v2")
                 != LH.raw_final_token(plain, scheme="v2")]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} line(s) end on a "
                         f"different word with the mark there")

    def test_it_is_heard_as_the_word_is_heard(self):
        # Before the rule, 7 of the 811 words that end in an apostrophe were
        # heard differently with a closing mark after them (counted on
        # r2/pronunciation-batch at 07c2949b6).
        # DRAWN 2026-12-10 (typed words, round 3): ~~they said~~.
        wrong = [marked for marked, plain in self.lines()
                 if marked.startswith(FRAME_SAID + " ")
                 and self.reading(marked) != self.reading(plain)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} line end(s) heard "
                         f"differently with the mark there")

    def test_the_mark_leaves_the_word_and_not_the_line(self):
        # `SourceSpans` above, on these lines: every token's pieces still
        # slice the raw line to the token's own text.
        for marked, _plain in list(self.lines())[::37]:
            rl = LH.reader_line(marked)
            self.assertEqual(rl.text, marked)
            for t in rl.tokens + rl.runs:
                with self.subTest(line=marked, token=t.text):
                    raw = "".join(marked[a:b] for a, b in t.pieces)
                    self.assertEqual(LH.normalise_word(raw), t.text)

    def test_a_run_of_opening_marks_leaves_the_word(self):
        # Two opening marks open a quotation as one does: every plain word,
        # each count of U+2018 (one, two), reads as the word. A listed
        # leading elision (`LEADING_ELISIONS`) keeps its mark, as it does
        # after one opening mark, so it is left out here.
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`for w in self.plain[::97]`~~, every 97th word. Every plain word
        # of the lexicon, about 22 s.
        words = [w for w in self.plain
                 if ("'" + w).lower() not in LH.LEADING_ELISIONS]
        counted(self, "plain words read after one and two U+2018", len(words))
        # DRAWN 2026-12-10 (typed words, round 3): ~~they said~~.
        wrong = [(w, n) for w in words for n in (1, 2)
                 if self.tokens(f"{chr(0x2018) * n}{w} {FRAME_SAID}")[0] != w]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {2 * len(words)} "
                         f"lines read another first word")

    def test_what_read_right_before_still_does(self):
        # CONTROLS. Each of these held before the rule and must hold after.
        # DRAWN 2026-12-10 (typed words, round 3): ~~they said~~.
        f = FRAME_SAID
        for w in self.ends:
            # One mark at an edge is the word's own, and stays.
            self.assertEqual(self.tokens(f"{f} {w}")[-1], w)
            # A double quotation mark after it was already dropped.
            for m in ('"', "”"):
                self.assertEqual(self.tokens(f"{f} {w}{m}")[-1], w)
        for w in self.fronts:
            self.assertEqual(self.tokens(f"{f} {w}")[-1], w)
            for m in ('"', "“"):
                self.assertEqual(self.tokens(f"{f} {m}{w}")[-1], w)
        for w in self.inner:
            # An apostrophe inside a word is never at its edge: the word
            # reads as spelled, and one closing mark after it is kept as
            # written, as a token-final mark always has been.
            self.assertEqual(self.tokens(f"{f} {w}")[-1], w)
            self.assertEqual(self.tokens(f"{f} {w}’")[-1], w + "'")

    def test_scheme_v1_is_frozen(self):
        # DRAWN 2026-12-10 (typed words, round 3): ~~they said~~.
        for w in self.ends:
            for m in self.CLOSING:
                self.assertEqual(
                    self.tokens(f"{FRAME_SAID} {w}{m}", "v1")[-1], w + "'")
        for w in self.fronts:
            for m in self.OPENING:
                self.assertEqual(
                    self.tokens(f"{FRAME_SAID} {m}{w}", "v1")[-1], "'" + w)


class AWordSpelledWithAnEdgeApostropheKeepsItsOwnEntry(unittest.TestCase):
    """A word the dictionary spells with an apostrophe at its edge is read by
    its own entry (2026-11-23; found by the coordinator while checking a
    search fix for bug hunt finding 18, cause found by the reader's owner).

    `Lexicon.pronunciation_variants` took the mark off the edge and read only
    the entry of the letters that were left. Wherever those letters are a
    dictionary word too, the word's own entry was never read: a line ending
    in such a word was heard as the other word and could not rhyme the way
    the word itself is sung. Where the letters are not a dictionary word, the
    word's own entry was not read either, and the word went to the guesser.

    THE RULE (scheme v2 only; scheme v1 is frozen):
      1. the word's own entry comes first, in the dictionary's order;
      2. then every reading of the same letters without the mark that the own
         entry does not already hold, in the order the reader gives them, so
         no pair that holds today stops holding;
      3. an `-in'` spelling that answers a reduced `-ing` reading answers
         ~~its own entry first, then the reduced readings the entry lacks~~
         its reduced readings first, in the order they had before, then the
         readings of its own entry that the reduced list lacks, and nothing
         else (the bare spelling's readings stay out, as before). REPINNED
         2026-11-23: test_high_report.py:65 pins the plain elision as the
         first reading, and the own entries of five `-in'` spellings are
         not the plain elision;
      4. a word ending in `s'` whose letters without the mark are a
         dictionary word is a possessive, and is read exactly as that word
         is. ~~Rules 1 and 2 covered it~~ (REPINNED 2026-11-23, found in the
         coordinator's review of the rule): the dictionary's own entries for
         these spellings include guesses that are not the word's sound
         (one plural possessive is given another word's vowel), and
         reading them made pairs rhyme that do not rhyme.

    Nothing here is a chosen example. The words are every dictionary word
    with an apostrophe at exactly one edge, spelled with letters and
    apostrophes only; a partner word is drawn from the dictionary by seed.
    """

    SEED = 20261123

    @classmethod
    def setUpClass(cls):
        cls.lex = LH.Lexicon(strip_parens=True, pronunciations=None,
                             reader_scheme="v2")
        cls.old = LH.Lexicon(strip_parens=True, pronunciations=None,
                             reader_scheme="v1")
        entries = cls.lex.entries
        edge = sorted(w for w in entries
                      if len(w) > 2 and w.replace("'", "").isalpha()
                      and w.startswith("'") != w.endswith("'"))
        cls.bare = {w: w.strip("'") for w in edge}
        # Rule 3's words: an -in' spelling whose -ing word has a reading
        # that ends in the weak vowel and NG.
        cls.reduced = {}
        for w in edge:
            if w.endswith("in'"):
                got = [list(p[:-1]) + ["N"]
                       for p in entries.get(w[:-1] + "g", ())
                       if len(p) >= 2 and list(p[-2:]) == ["IH0", "NG"]]
                if got:
                    cls.reduced[w] = got
        # Rule 4's words.
        cls.possessive = [w for w in edge if w.endswith("s'")
                          and w not in cls.reduced and cls.bare[w] in entries]
        cls.possessive_differ = [w for w in cls.possessive
                                 if entries[w] != entries[cls.bare[w]]]
        held_back = set(cls.reduced) | set(cls.possessive)
        cls.ruled = [w for w in edge if w not in held_back]
        # Both spellings in the dictionary, and the two entries differ: the
        # words the rule changes the hearing of.
        cls.differ = [w for w in cls.ruled if cls.bare[w] in entries
                      and entries[w] != entries[cls.bare[w]]]
        cls.same = [w for w in cls.ruled if cls.bare[w] in entries
                    and entries[w] == entries[cls.bare[w]]]
        cls.alone = [w for w in cls.ruled if cls.bare[w] not in entries]

    @staticmethod
    def own(lex, word):
        return [list(p) for p in lex.entries[word]]

    # RAW ANSWER 2026-12-11 (coordinator: pronunciation_variants chooses
    # inputs only): the expected answer of the two checks that read it
    # (`test_the_own_entry_comes_first_and_the_bare_readings_stay`,
    # `test_a_typographic_mark_is_the_same_word`) is ~~said through the
    # reader itself~~ built from the raw `cmudict.dict` phones (`_readings`)
    # wherever the raw phones can supply it, and the reader is asked only
    # for the answer under test.
    #
    # WHERE THE RAW PHONES CANNOT SUPPLY IT. The reader adds accent readings
    # the dictionary does not hold (a raised PRICE or MOUTH vowel, a reading
    # decided by the vowel's spelling, FORCE and CURE said as FORCE), so a
    # word with such a sound in any reading the rule reads has an answer no
    # raw reading gives. A declared filter on the raw phones, never on the
    # reader's answer, sets those words aside: a reading with one of the
    # vowels below, or AO or UH before an R that closes its syllable. A word
    # whose readings the reader marks with an accent the two tables below do
    # not hold is set aside too. Those words stay on the old source
    # (`expected_by_reader`), and each check prints how many and why.
    #
    # R-DROPPED 2026-12-11 (reviewer, on four conditions): ~~an ER, or an R
    # after a vowel and before no vowel, also kept a word out; no table of
    # the vowel respelled before R was declared, as it would rebuild no word
    # without the R-dropped reading~~. Both are declared below as the
    # reader's documentation states them, in `lyric-harness/MISSING.md`,
    # M-322 (2026-10-30): "Respelled in place, in every reading including the
    # first: IH/IY before a coda R -> IA, EH/AE/EY -> EA, UH/UW -> UA" and
    # "Appended alternates, never replacing a reading: non-rhotic (coda R
    # dropped, ER1/2 -> EU, ER0 -> AH0)". The respelling stands in every
    # reading. The R-dropped reading is appended only to the readings of a
    # spelling the reader marks `non-rhotic` (`Lexicon.reading_rules`, the
    # mark is the INPUT: it chooses where the table applies, and the phones
    # are still the raw ones), after every respelled reading of that
    # spelling, in their order, each once. The mark is held to the raw
    # phones (`assert_r_dropped_where_r_closes`): it must stand exactly
    # where a raw reading closes a syllable on R or holds an ER, so a reader
    # that stops dropping the R cannot take the table away with its mark.
    #: The vowels the reader writes an accent reading on: AY and AW
    #: (raised, and smoothed before ER), AA, OW, EY, IY and UW (decided by
    #: the vowel's spelling).
    ACCENT_VOWELS = frozenset(("AY", "AW", "AA", "OW", "EY", "IY", "UW"))
    #: The vowels before an R closing their syllable whose readings gain a
    #: FORCE reading (AO, by spelling) or a CURE-as-FORCE reading (UH, once
    #: respelled UA; UW is an accent vowel above).
    BEFORE_R_KEPT = frozenset(("AO", "UH"))
    #: The vowel respelled before an R that closes its syllable (M-322).
    BEFORE_R = {"IH": "IA", "IY": "IA", "EH": "EA", "AE": "EA", "EY": "EA",
                "UH": "UA", "UW": "UA"}
    #: The R-dropped reading (M-322): an R that closes a syllable is
    #: dropped, and ER is rewritten so.
    R_DROPPED = {"ER1": "EU1", "ER2": "EU2", "ER0": "AH0"}
    #: The reader's marks the two tables account for: the respellings and
    #: the R-dropped reading.
    TABLED_MARKS = frozenset(("near", "square", "cure", "non-rhotic"))

    @staticmethod
    def closes_on_r(p, i):
        """-> whether p[i] is an R after a vowel and before no vowel: an R
        that closes the syllable of the vowel before it."""
        return (p[i] == "R" and i > 0 and p[i - 1][-1] in "012"
                and not (i + 1 < len(p) and p[i + 1][-1] in "012"))

    def marks(self, key):
        """-> the reader's marks on the readings of the dictionary spelling
        `key` (`Lexicon.reading_rules`, each mark split from its partner)."""
        index = self.__dict__.get("_marks")
        if index is None:
            index = {}
            for (w, _), rule in self.lex.reading_rules.items():
                index.setdefault(w, set()).update(
                    rule.replace("+", " ").split())
            self._marks = index
        return index.get(key, set())

    def keys_read(self, word):
        """-> the dictionary spellings the rule reads for `word`: the bare
        spelling, its own entry (not for a rule 4 word), and the bare
        spelling's `-ing` word when the bare spelling ends in `in`."""
        bare = self.bare[word]
        keys = [bare] + ([] if word in self.possessive else [word])
        if bare.endswith("in"):
            keys.append(bare + "g")
        return keys

    def raw_readings_read(self, word):
        """-> every raw `cmudict.dict` reading the rule reads for `word`."""
        raw = _readings()
        return [list(p) for k in self.keys_read(word) for p in raw.get(k, ())]

    def raw_kept(self, word):
        """-> the reasons, from the raw phones and the reader's marks, that
        `word`'s answer is not built from the raw phones (empty: it is)."""
        why = set()
        for p in self.raw_readings_read(word):
            for i, ph in enumerate(p):
                if ph[-1] in "012" and ph[:-1] in self.ACCENT_VOWELS:
                    why.add("a vowel an accent reading is written on")
                if (self.closes_on_r(p, i)
                        and p[i - 1][:-1] in self.BEFORE_R_KEPT):
                    why.add("AO or UH before an R closing a syllable")
        for k in self.keys_read(word):
            if self.marks(k) - self.TABLED_MARKS:
                why.add("a reading the reader marks with an untabled accent")
        return why

    def respelled(self, p):
        """-> raw reading `p` with the vowel before each R that closes its
        syllable respelled (`BEFORE_R`)."""
        out = list(p)
        for i in range(1, len(out)):
            if self.closes_on_r(out, i) and out[i - 1][:-1] in self.BEFORE_R:
                out[i - 1] = self.BEFORE_R[out[i - 1][:-1]] + out[i - 1][-1]
        return out

    def r_dropped(self, p):
        """-> reading `p` with every R that closes a syllable dropped and
        each ER rewritten (`R_DROPPED`)."""
        return [self.R_DROPPED.get(ph, ph) for i, ph in enumerate(p)
                if not self.closes_on_r(p, i)]

    def tabled(self, key):
        """-> the raw readings of `key` through the two tables: every
        reading respelled, in dictionary order, each once; then, where the
        reader marks the spelling `non-rhotic`, the R-dropped form of each
        that differs from it and is not already held."""
        out = []
        for p in _readings().get(key, ()):
            r = self.respelled(p)
            if r not in out:
                out.append(r)
        if "non-rhotic" in self.marks(key):
            for r in list(out):
                d = self.r_dropped(r)
                if d != r and d not in out:
                    out.append(d)
        return out

    def raw_answer(self, word):
        """-> rule 1 then rule 2, or rule 4 for its words, over the raw
        phones through the two tables (`tabled`): the word's own entry in
        dictionary order, then each reading of the bare spelling it lacks;
        when the bare spelling ends in `in`, each reading of its `-ing`
        word that ends in IH0 NG, read with N for NG, follows the bare
        spelling's own (rule 3's reduced reading). A rule 4 word answers
        the bare spelling's readings alone."""
        bare = self.bare[word]
        own = [] if word in self.possessive else self.tabled(word)
        prons = self.tabled(bare)
        if bare.endswith("in"):
            for p in self.tabled(bare + "g"):
                if len(p) >= 2 and p[-2:] == ["IH0", "NG"]:
                    reduced = p[:-1] + ["N"]
                    if reduced not in prons:
                        prons.append(reduced)
        return own + [p for p in prons if p not in own]

    def assert_r_dropped_where_r_closes(self, rebuilt):
        """The reader's `non-rhotic` mark, which chooses where the R-dropped
        table applies, stands on a spelling the rule reads for a rebuilt
        word exactly where a respelled raw reading of it has an R-dropped
        form it does not already hold. Fails (by assertion) when the
        reader keeps an R that closes a syllable, or an ER."""
        wrong = []
        for w in rebuilt:
            for k in self.keys_read(w):
                held = [self.respelled(p) for p in _readings().get(k, ())]
                want = any(self.r_dropped(r) != r
                           and self.r_dropped(r) not in held for r in held)
                if want != ("non-rhotic" in self.marks(k)):
                    wrong.append((w, k, want))
        self.assertEqual(wrong[:5], [], f"{len(wrong)} spelling(s) whose "
                         f"R-dropped reading the reader does not mark where "
                         f"the raw phones close a syllable on R or hold ER")

    def split_raw(self, words, label):
        """-> (rebuilt, kept): the words whose answer the raw phones build,
        and the words kept on the old source; prints both counts and the
        kept words' reasons, and fails when none is rebuilt."""
        rebuilt = [w for w in words if not self.raw_kept(w)]
        kept = [w for w in words if self.raw_kept(w)]
        counted(self, f"{label}: answer rebuilt from raw cmudict", len(rebuilt))
        print(f"  {label}: kept on the old source: {len(kept)}")
        reasons = {}
        for w in kept:
            for r in self.raw_kept(w):
                reasons[r] = reasons.get(r, 0) + 1
        for r, n in sorted(reasons.items()):
            print(f"    {n} with {r}")
        return rebuilt, kept

    def expected_by_reader(self, word):
        """-> rule 1 then rule 2, or rule 4 for its words, said through the
        reader itself: the OLD SOURCE, read only for the words `raw_kept`
        sets aside (RAW ANSWER 2026-12-11, above)."""
        if word in self.possessive:
            return self.lex.pronunciation_variants(self.bare[word])
        own = self.own(self.lex, word)
        return own + [p for p in self.lex.pronunciation_variants(self.bare[word])
                      if p not in own]

    @staticmethod
    def sounds(anchor):
        return tuple((s["nucleus"], tuple(s["coda"]), tuple(s["onset"]),
                      s["stress"]) for s in anchor)

    def heard(self, word, readings=None):
        """-> the line's end as the rhyme judge hears it, every reading in
        order. `readings` asks for the end word read by exactly those.
        DRAWN 2026-12-10 (typed words, round 3): ~~they said~~."""
        anchors = LH.line_anchors(self.lex, f"{FRAME_SAID} {word}",
                                  endpoint_pronunciations=readings)[0]
        return [self.sounds(a) for a in anchors]

    def test_the_premise_holds(self):
        # The dictionary has such words on both edges and in each group, so
        # no check below can pass by having nothing to read.
        self.assertGreater(len([w for w in self.differ if w.startswith("'")]), 2)
        # REPINNED 2026-11-23: ~~more than 100 words marked at the end whose
        # two entries differ, more than 300 whose entries agree~~. Nearly all
        # of both were possessives, which rule 4 now reads; they are counted
        # under their own rule.
        self.assertGreater(len(self.same), 5)
        self.assertGreater(len(self.possessive), 300)
        self.assertGreater(len(self.possessive_differ), 100)
        # Few words stand alone (three on the dictionary as shipped), so
        # that check reads every one of them.
        self.assertGreater(len(self.alone), 0)
        self.assertGreater(len(self.reduced), 5)

    def assert_raw_can_see(self, rebuilt, r_dropped=True):
        # PREMISE: the rebuilt words hold one whose own entry is not its
        # bare spelling's (a reader that drops the own entry differs there)
        # and one with two readings or more (a reader that reorders them
        # differs there), both from the raw phones.
        raw = _readings()
        self.assertTrue(any(w not in self.possessive and w in raw
                            and raw[w] != raw.get(self.bare[w])
                            for w in rebuilt), "PREMISE: own entry")
        self.assertTrue(any(len(self.raw_answer(w)) > 1 for w in rebuilt),
                        "PREMISE: two readings")
        # RAW ANSWER R-DROPPED 2026-12-11: and, where asked, one whose raw
        # phones close a syllable on R or hold an ER, so the R-dropped table
        # is read.
        self.assertTrue(not r_dropped or any(
            any(self.r_dropped(p) != p for p in self.raw_readings_read(w))
            for w in rebuilt), "PREMISE: an R-dropped reading")

    def test_the_own_entry_comes_first_and_the_bare_readings_stay(self):
        # RAW ANSWER 2026-12-11 (coordinator: pronunciation_variants chooses
        # inputs only): ~~every word against `self.expected(w)`~~.
        rebuilt, kept = self.split_raw(self.ruled, "own-entry words")
        # No rebuilt word here reads an R-dropped reading: on the dictionary
        # as shipped, the words of this list that close a syllable on R
        # have AO before it, and are kept.
        self.assert_raw_can_see(rebuilt, r_dropped=False)
        self.assert_r_dropped_where_r_closes(rebuilt)
        wrong = [(w, self.lex.pronunciation_variants(w)) for w in rebuilt
                 if self.lex.pronunciation_variants(w) != self.raw_answer(w)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {len(rebuilt)} "
                         f"word(s) not read as their own raw entry and then "
                         f"the bare spelling's other raw readings")
        wrong = [(w, self.lex.pronunciation_variants(w)) for w in kept
                 if self.lex.pronunciation_variants(w)
                 != self.expected_by_reader(w)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {len(kept)} kept "
                         f"word(s) not read as their own entry and then the "
                         f"bare spelling's other readings (old source)")

    def test_a_possessive_is_read_as_the_word_without_its_mark(self):
        # Rule 4, on every one of its words: the readings, their order and
        # the single reading are the bare word's.
        wrong = [w for w in self.possessive
                 if self.lex.pronunciation_variants(w)
                 != self.lex.pronunciation_variants(self.bare[w])
                 or self.lex.transcribe_word(w)
                 != self.lex.transcribe_word(self.bare[w])]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of "
                         f"{len(self.possessive)} possessive(s) not read as "
                         f"the word without the mark")
        # At the line's end, where the rhyme judge reads it, for every
        # possessive whose own entry differs from the bare word's.
        heard = [w for w in self.possessive_differ
                 if self.heard(w) != self.heard(self.bare[w])]
        self.assertEqual(heard[:5], [], f"{len(heard)} of "
                         f"{len(self.possessive_differ)} line end(s) not "
                         f"heard as the word without the mark")

    def test_a_mark_at_both_edges_reads_as_one_of_them(self):
        # A second mark on the other edge (a quotation mark folded to `'`)
        # leaves the word's reading as it was with one mark: a word marked
        # in front keeps its own entry, and a possessive stays the bare
        # word. Every word of both kinds is read.
        front = [w for w in self.ruled if w.startswith("'")]
        wrong = [w for w in front
                 if self.lex.pronunciation_variants(w + "'")
                 != self.lex.pronunciation_variants(w)]
        wrong += ["'" + w for w in self.possessive
                  if self.lex.pronunciation_variants("'" + w)
                  != self.lex.pronunciation_variants(self.bare[w])]
        self.assertGreater(len(front), 2, "PREMISE")
        self.assertEqual(wrong[:5], [], f"{len(wrong)} word(s)")

    def test_the_single_reading_is_the_words_own(self):
        # `transcribe_word` takes the first reading as the word's one
        # reading; it is the first reading of the word's own entry, and the
        # word is not sent to the guesser.
        wrong = [w for w in self.ruled
                 if self.lex.transcribe_word(w)
                 != (self.own(self.lex, w)[0], False)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} word(s)")

    def test_a_typographic_mark_is_the_same_word(self):
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`self.differ + random.Random(self.SEED).sample(
        # self.possessive_differ, 40)`~~. Every word of both lists.
        words = self.differ + self.possessive_differ
        counted(self, "edge-apostrophe words read with U+2019", len(words))
        # RAW ANSWER 2026-12-11 (coordinator: pronunciation_variants chooses
        # inputs only): ~~every word against `self.expected(w)`~~.
        rebuilt, kept = self.split_raw(words, "U+2019 words")
        self.assert_raw_can_see(rebuilt)
        self.assert_r_dropped_where_r_closes(rebuilt)
        self.assertTrue(any(w in self.possessive for w in rebuilt),
                        "PREMISE: a possessive")
        wrong = [w for w in rebuilt
                 if self.lex.pronunciation_variants(w.replace("'", "’"))
                 != self.raw_answer(w)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {len(rebuilt)} "
                         f"word(s) read otherwise with U+2019 than the raw "
                         f"cmudict answer")
        wrong = [w for w in kept
                 if self.lex.pronunciation_variants(w.replace("'", "’"))
                 != self.expected_by_reader(w)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {len(kept)} kept "
                         f"word(s) read otherwise with U+2019 (old source)")

    def test_the_line_is_heard_by_the_own_entry_and_the_bare_readings(self):
        # At the line's end, where the rhyme judge reads it. Before the rule
        # every one of these lines was heard exactly as the bare spelling's.
        missing_own, missing_bare, not_first = [], [], []
        for w in self.differ:
            got = self.heard(w)
            own = self.heard(w, self.own(self.lex, w))
            if not set(own) <= set(got):
                missing_own.append(w)
            if not set(self.heard(self.bare[w])) <= set(got):
                missing_bare.append(w)
            if own and got[:1] != own[:1]:
                not_first.append(w)
        self.assertEqual(missing_own[:5], [], f"{len(missing_own)} of "
                         f"{len(self.differ)} line end(s) never heard by the "
                         f"word's own entry")
        self.assertEqual(missing_bare[:5], [], f"{len(missing_bare)} line "
                         f"end(s) lost a reading they had")
        self.assertEqual(not_first[:5], [], f"{len(not_first)} line end(s) "
                         f"not heard first by the word's own entry")

    def test_a_word_whose_letters_are_no_word_is_read_and_not_guessed(self):
        unread = [w for w in self.alone
                  if self.heard(w) != self.heard(w, self.own(self.lex, w))]
        self.assertEqual(unread[:5], [], f"{len(unread)} of "
                         f"{len(self.alone)} word(s)")

    #: The two names the judge has for a rhyme on a line's last syllable:
    #: both syllables stressed, or one of them weak.
    END_RHYMES = ("perfect rhyme", "light rhyme")

    def test_the_rhyme_judge_hears_both(self):
        # A pair at the judge, under its any-reading rule, for every word of
        # one syllable whose own entry and bare spelling end on different
        # sounds. A partner that ends as the own entry does rhymes with it:
        # before the rule no such pair did. A partner that ends as the bare
        # spelling does rhymes with it exactly as it rhymes with the bare
        # spelling.
        from quality import relations as RF
        from quality.revise import _relation_phonology
        phon = _relation_phonology()
        entries = self.lex.entries

        def vowels(phones):
            return [i for i, ph in enumerate(phones) if ph[-1] in "012"]

        def tail(phones):
            return tuple(ph.rstrip("012") for ph in phones[vowels(phones)[-1]:])

        def end_rhymes(a, b):
            # DRAWN 2026-12-10 (typed words, round 3): ~~they said~~. One
            # frame on both lines, so only the end words differ.
            got = RF.whole_vocabulary_pairs(
                [f"{FRAME_SAID} {a}", f"{FRAME_SAID} {b}"], phon)
            names = set(got.get((1, 2), []))
            names |= set(got.resolve_readings(
                (1, 2), list(got.undecided.get((1, 2), [])))[0])
            return names & set(self.END_RHYMES)

        plain = sorted(w for w, prons in entries.items()
                       if w.isalpha() and len(w) > 2 and len(prons) == 1
                       and len(vowels(prons[0])) == 1
                       and prons[0][vowels(prons[0])[0]].endswith("1"))
        by_tail = {}
        for w in plain:
            by_tail.setdefault(tail(entries[w][0]), []).append(w)

        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`random.Random(self.SEED).shuffle(plain)`, and the first partner
        # of each kind~~. Every partner of each kind. PREMISE, a declared
        # filter on the raw `cmudict.dict` phones (`_readings`): a rhyme on
        # the last syllable asks for a different onset, so a partner is
        # judged only when no reading of it opens on the onset of a reading
        # of the word or its bare spelling, and none is a reading of either
        # (no homophone). It leaves out pairs such as 'cause/kaus, 'em/emme,
        # jacques'/jack and sons'/suns. About 35 s.
        raw = _readings()

        def onsets(word):
            return {tuple(r[:vowels(r)[0]]) for r in raw.get(word, ())
                    if vowels(r)}

        def apart(partner, *words):
            mine = set(raw.get(partner, ()))
            return all(not onsets(partner) & onsets(x)
                       and not mine & set(raw.get(x, ())) for x in words)

        def partners(w):
            """-> (mines, theirs, left out): every one-syllable word ending
            as the own entry does, and every one ending as the bare
            spelling does, that the premise keeps; None when the word is
            not one this check reads."""
            bare = self.bare[w]
            own, other = self.own(self.lex, w), self.own(self.lex, bare)
            if any(len(vowels(p)) != 1 for p in own + other):
                return None
            own_tails = {tail(p) for p in own}
            bare_tails = {tail(p) for p in other}
            if own_tails & bare_tails:
                return None
            mines = [p for t in sorted(own_tails)
                     for p in by_tail.get(t, []) if p != bare]
            theirs = [p for t in sorted(bare_tails)
                      for p in by_tail.get(t, []) if p != bare]
            if not mines or not theirs:
                return None
            out = ([p for p in mines if apart(p, w, bare)],
                   [p for p in theirs if apart(p, w, bare)])
            left = [(w, p) for p in mines + theirs if not apart(p, w, bare)]
            return out[0], out[1], left

        wrong, judged, words, left_out = [], 0, 0, []
        for w in self.differ:
            got = partners(w)
            if got is None:
                continue
            words += 1
            mines, theirs, left = got
            left_out += left
            bare = self.bare[w]
            for mine in mines:
                judged += 1
                # PREMISE: the bare spelling does not rhyme with this
                # partner, so the rhyme below can only be the own entry's.
                if end_rhymes(bare, mine) != set():
                    wrong.append(("PREMISE bare rhymes", w, mine))
                elif end_rhymes(w, mine) == set():
                    wrong.append(("own entry unheard", w, mine))
            for theirs_ in theirs:
                judged += 1
                held = end_rhymes(bare, theirs_)
                if held == set():
                    wrong.append(("PREMISE bare does not rhyme", w, theirs_))
                elif not held <= end_rhymes(w, theirs_):
                    wrong.append(("bare reading lost", w, theirs_))
        counted(self, "edge-apostrophe words judged against every partner",
                words)
        counted(self, "  their partners judged", judged)

        # RULE 4 AT THE JUDGE. A possessive of one syllable whose own entry
        # ends on other sounds than the bare word: a partner that ends as the
        # own entry does is no rhyme (it is none for the bare word), and a
        # partner that ends as the bare word does rhymes exactly as it does
        # with the bare word.
        p_judged, p_words = 0, 0
        for w in self.possessive_differ:
            got = partners(w)
            if got is None:
                continue
            p_words += 1
            mines, theirs, left = got
            left_out += left
            bare = self.bare[w]
            for mine in mines:
                p_judged += 1
                if end_rhymes(bare, mine) != set():
                    wrong.append(("PREMISE bare rhymes", w, mine))
                elif end_rhymes(w, mine) != set():
                    wrong.append(("possessive heard by own entry", w, mine))
            for theirs_ in theirs:
                p_judged += 1
                held = end_rhymes(bare, theirs_)
                if held == set():
                    wrong.append(("PREMISE bare does not rhyme", w, theirs_))
                elif end_rhymes(w, theirs_) != held:
                    wrong.append(("possessive not heard as bare", w, theirs_))
        counted(self, "possessives judged against every partner", p_words)
        counted(self, "  their partners judged", p_judged)
        print(f"  partners left out by the onset premise: {len(left_out)} "
              f"{left_out[:8]}")
        self.assertEqual(wrong[:6], [], f"{len(wrong)} of "
                         f"{judged + p_judged} pair(s)")

    def test_an_in_spelling_reads_its_reduced_reading_then_its_own_entry(self):
        wrong = []
        for w, reduced in sorted(self.reduced.items()):
            own = self.own(self.lex, w)
            want = reduced + [p for p in own if p not in reduced]
            if self.lex.pronunciation_variants(w) != want:
                wrong.append(w)
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of "
                         f"{len(self.reduced)} word(s)")

    def test_a_word_with_no_mark_at_its_edge_reads_as_before(self):
        # CONTROLS. A bare word, and a word whose apostrophe is inside it,
        # have no other spelling to read: the readings start with the word's
        # own entry, as they always did.
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`random.Random(self.SEED).sample(words, 400)` and the bare
        # spellings of `self.possessive_differ[:40]`~~. Every such word, and
        # the bare spelling of every word of both lists. Under a second.
        words = sorted(w for w in self.lex.entries
                       if w.replace("'", "").isalpha() and len(w) > 2
                       and not w.startswith("'") and not w.endswith("'"))
        words += [self.bare[x] for x in self.differ + self.possessive_differ]
        counted(self, "words with no mark at an edge", len(words))
        wrong = [w for w in words
                 if self.lex.pronunciation_variants(w)[:len(self.own(self.lex, w))]
                 != self.own(self.lex, w)]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {len(words)} "
                         f"word(s) do not start with their own entry")

    def test_scheme_v1_is_frozen(self):
        # Under v1 the mark comes off and the bare spelling is the whole
        # answer, exactly as before the rule.
        old_entries = self.old.entries
        moved = [w for w in self.ruled + self.possessive
                 if self.bare[w] in old_entries
                 and self.old.pronunciation_variants(w)
                 != self.old.pronunciation_variants(self.bare[w])]
        self.assertEqual(moved[:5], [], f"{len(moved)} word(s) read "
                         f"differently under the frozen scheme")
        unread = [w for w in self.ruled if self.bare[w] not in old_entries
                  and not self.bare[w].endswith("in")
                  and self.old.pronunciation_variants(w) != []]
        self.assertEqual(unread[:5], [])


class ASavedSpellingWithTheWholeEdgeRunStillBinds(unittest.TestCase):
    """A pronunciation saved against a token read before 2026-11-23 names the
    token with its whole run of edge apostrophes (two marks before an
    elided word); the reader now cuts that run to one mark. The saved row
    must still bind the same token, bare and stamped `numbering: "v2"` alike, and the row handed
    back carries the token's own text, as the opening-quote path does. The
    source decides: a doubled mark that is not in the line at that edge is an
    ordinary spelling and is refused. Every such line of the corpus
    (review of #913, 2026-11-26)."""

    @classmethod
    def setUpClass(cls):
        import glob
        cls.lex = LH.Lexicon(reader_scheme="v2")
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`rng = random.Random("a saved spelling with the whole edge
        # run")`, both lists shuffled, and the first 12 of each read~~.
        # Every case and every control, in file order.
        # The English song files only (7 Dec 2026: the owner's rulings
        # that the non-English tests go and that no check reads a file of
        # one artist's or one work's text).
        paths = sorted(glob.glob(str(ROOT / "corpus" / "song" / "eng_*.txt")))
        cls.cases, cls.controls = [], []
        for p in paths:
            for line in Path(p).read_text(encoding="utf-8").split("\n"):
                if "''" not in LH.fold_apostrophes(line):
                    continue
                for k, (text, pieces) in enumerate(
                        LH.reader_token_spans(line, True, "v2") or []):
                    a, b = pieces[0][0], pieces[-1][1]
                    if (text.startswith("'") and a >= 1
                            and LH.fold_apostrophes(line[a - 1]) == "'"):
                        cls.cases.append((line, k + 1, "'" + text, text))
                    elif (text.endswith("'") and b < len(line)
                            and LH.fold_apostrophes(line[b]) == "'"):
                        cls.cases.append((line, k + 1, text + "'", text))
                    elif text[:1].isalpha() and "'" not in text:
                        cls.controls.append((line, k + 1, "''" + text, text))

    def row(self, line, token, word, **extra):
        readings = (self.lex.pronunciation_variants(word.strip("'"))
                    or [["AH0"]])
        return dict({"line": line, "token": token, "word": word,
                     "phones": list(readings[0]), "basis": "declared",
                     "source": "test: a saved row from before the edge-run cut"},
                    **extra)

    def bind(self, row, stamped):
        import copy
        from quality import pronunciation as P
        lex = copy.copy(self.lex)
        if stamped:
            lex._numbering_guard = True
            lex._numbering_notices = []
        return P.validate_choices([row], lex)[0]

    def test_the_saved_spelling_binds_the_same_token_bare_and_stamped(self):
        counted(self, "saved spellings with a whole edge run", len(self.cases))
        for line, token, saved, now in self.cases:
            for stamped in (False, True):
                extra = {"numbering": "v2"} if stamped else {}
                with self.subTest(line=line, saved=saved, stamped=stamped):
                    got = self.bind(self.row(line, token, saved, **extra), stamped)
                    self.assertEqual((got["token"], got["word"]), (token, now))

    def test_a_doubled_mark_the_line_does_not_hold_is_refused(self):
        counted(self, "doubled marks the line does not hold", len(self.controls))
        for line, token, spelled, _ in self.controls:
            for stamped in (False, True):
                extra = {"numbering": "v2"} if stamped else {}
                with self.subTest(line=line, spelled=spelled, stamped=stamped):
                    with self.assertRaises(ValueError):
                        self.bind(self.row(line, token, spelled, **extra), stamped)


class AJoinedHyphenatedWordKeepsItsLineEnd(unittest.TestCase):
    """Reading a hyphenated word whole never takes away a sound its last
    piece had at a line's end (the coordinator's review of #913, 2026-11-23).

    Finding 12 reads a hyphenated word the dictionary has whole as that
    word. But a compound read piece by piece can end on its last piece's
    stressed vowel where the dictionary's joined word ends on a weak one:
    joining took away its rhyme with a word ending on that stressed vowel.
    The join now holds only where every reading of the last piece whose
    last syllable is stressed keeps that vowel and what follows it in some
    reading of the joined word; the stress mark itself may change. Scheme v1 is frozen and splits as before.

    The words are every hyphenated spelling in the repo's corpus whose
    joined letters are a dictionary word; nothing here is a chosen example.
    """

    @classmethod
    def setUpClass(cls):
        cls.lex = LH.Lexicon(strip_parens=True, pronunciations=None,
                             reader_scheme="v2")
        import re
        root = Path(LH.__file__).resolve().parent / "corpus"
        seen = set()
        for path in sorted(root.rglob("*.txt")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            seen.update(w.lower() for w in
                        re.findall(r"[A-Za-z']+(?:-[A-Za-z']+)+", text))
        entries = cls.lex.entries
        cls.words = sorted(
            w for w in seen
            if all(len(p.strip("'")) > 1 for p in w.split("-"))
            and "".join(w.split("-")).strip("'") in entries
            and all(p.strip("'") in entries for p in w.split("-")))

    @staticmethod
    def ends(prons):
        out = set()
        for p in prons:
            idx = [i for i, ph in enumerate(p) if ph[-1] in "012"]
            if idx:
                out.add((p[idx[-1]][-1], p[idx[-1]][:-1], tuple(p[idx[-1] + 1:])))
        return out

    def test_the_premise_holds(self):
        joined = [w for w in self.words if len(self.lex.word_pieces(w)) == 1]
        split = [w for w in self.words if len(self.lex.word_pieces(w)) > 1]
        self.assertGreater(len(joined), 500)
        self.assertGreater(len(split), 50)

    def test_a_joined_word_keeps_every_stressed_line_end_of_its_last_piece(self):
        lost = []
        for w in self.words:
            if len(self.lex.word_pieces(w)) != 1:
                continue
            last = self.lex.entries[w.split("-")[-1].strip("'")]
            whole = self.lex.entries["".join(w.split("-")).strip("'")]
            kept = {e[1:] for e in self.ends(whole)}
            if any(e[0] in "12" and e[1:] not in kept for e in self.ends(last)):
                lost.append(w)
        self.assertEqual(lost[:5], [], f"{len(lost)} joined word(s)")

    def test_a_split_word_would_have_lost_one(self):
        # Every word that splits now, among those the syllable rule alone
        # would join, splits because joining would lose a stressed line end.
        kept_joinable = []
        for w in self.words:
            if len(self.lex.word_pieces(w)) == 1:
                continue
            last = self.lex.entries[w.split("-")[-1].strip("'")]
            whole = self.lex.entries["".join(w.split("-")).strip("'")]
            kept = {e[1:] for e in self.ends(whole)}
            if all(e[1:] in kept for e in self.ends(last) if e[0] in "12"):
                kept_joinable.append(w)
        # A split word whose ends all survive was split by the older rules
        # (syllable count), never by this one.
        for w in kept_joinable[:50]:
            pieces = w.split("-")
            counts = [{sum(1 for ph in p if ph[-1] in "012")
                       for p in self.lex.entries[x.strip("'")]} for x in pieces]
            total = (sum(next(iter(c)) for c in counts)
                     if all(len(c) == 1 for c in counts) else None)
            whole = self.lex.entries["".join(pieces).strip("'")]
            self.assertFalse(
                total is not None and all(
                    sum(1 for ph in p if ph[-1] in "012") == total
                    for p in whole), w)

    def test_the_line_end_is_heard_as_the_pieces_when_split(self):
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`random.Random(20261123).sample(split, min(30, len(split)))`~~.
        # Every split word. Under a second.
        split = [w for w in self.words if len(self.lex.word_pieces(w)) > 1]
        counted(self, "hyphenated words the reader splits", len(split))
        wrong = []
        for w in split:
            last = w.split("-")[-1].strip("'")
            # DRAWN 2026-12-10 (typed words, round 3): ~~they said~~.
            got = LH.line_anchors(self.lex, f"{FRAME_SAID} {w}")[0]
            want = LH.line_anchors(self.lex, f"{FRAME_SAID} {last}")[0]
            # The last piece's first reading is among the line end's; the
            # accent variants a bare word gains are not read inside a
            # hyphenated word on main either, so they are not asked for.
            if want[0][-1]["nucleus"] not in {a[-1]["nucleus"] for a in got}:
                wrong.append(w)
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {len(split)} "
                         f"split word(s) lost the last piece's vowel")

    def split_case(self):
        """-> (word, partner): a hyphenated word of `self.words` drawn by
        seed, and a song's end word drawn by seed that rhymes with its last
        piece without sharing its spelled ending (`CL.spelled_end`: a
        same-spelled ending is banned before any judgment), and not with
        the joined word. Read from the dictionary's text:
        the syllable rule alone would join the word (each piece has one
        syllable count, and every reading of the joined word has their
        sum); its last piece has one reading, of one stressed syllable,
        whose vowel and what follows it no reading of the joined word ends
        on, so the join rule splits it."""
        R = _readings()

        def nv(p):
            return sum(1 for ph in p if ph[-1].isdigit())
        cases = []
        for w in self.words:
            pieces = [x.strip("'") for x in w.split("-")]
            last, whole = R[pieces[-1]], R["".join(w.split("-")).strip("'")]
            counts = [{nv(p) for p in R[x]} for x in pieces]
            if (len(last) != 1 or nv(last[0]) != 1
                    or not any(ph[-1] == "1" for ph in last[0])
                    or not all(len(c) == 1 for c in counts)):
                continue
            total = sum(next(iter(c)) for c in counts)
            kept = {e[1:] for e in self.ends(whole)}
            if (all(nv(p) == total for p in whole)
                    and not {e[1:] for e in self.ends(last)} & kept):
                cases.append((w, pieces[-1]))
        random.Random(f"{SEED}/test_reader_quotes/split-word").shuffle(cases)
        for w, last in cases:
            key = CL.end_key(last, "rhyme")
            if key is None:
                continue
            try:
                partner = CL.draw_words(
                    1, "test_reader_quotes/split-word/partner", min_files=1,
                    where=lambda x, k=key, w=w, b=last: (
                        x != b and x not in w and x.isalpha()
                        and CL.end_key(x, "rhyme") == k
                        and CL.spelled_end(x) != CL.spelled_end(b)))[0]["word"]
            except CL.PoolTooSmall:
                continue
            return w, partner
        raise AssertionError(f"PREMISE: no drawn split word has a rhyming "
                             f"partner ({CL.SEED_ENV}={SEED})")

    def test_a_split_word_still_rhymes_in_a_real_grade(self):
        # The coordinator's case, through the real `plan` and `song` verbs: a
        # line ending on a drawn hyphenated word the join rule splits
        # against one ending on a drawn word that rhymes with its last
        # piece, the plan's own group on lines 2 and 3 under its default
        # relation. Joined, the coordinator's typed pair went UNJUDGED
        # (exit 2) and a drawn one may fail it outright; split, it is
        # judged, as on main. The four lines open with four different words
        # so no other check decides the exit.
        # DRAWN 2026-12-10 (typed words, round 3): ~~Down the road ... gate /
        # I walk alone and I carry the sea-men / Night holds still with a
        # slow again / Dawn comes up ... late~~.
        import subprocess
        import tempfile
        word, partner = self.split_case()
        if len(self.lex.word_pieces(word)) < 2:
            raise AssertionError(f"PREMISE: the drawn word {word!r} is not "
                                 f"split ({CL.SEED_ENV}={SEED})")
        harness = Path(LH.__file__).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            draft = os.path.join(tmp, "draft.txt")
            bp = os.path.join(tmp, "bp.json")
            with open(draft, "w", encoding="utf-8") as fh:
                head, late = _outer_apart(word.split("-")[-1], partner)
                fh.write(f"{head}\n{BODY} {word}\n{TAIL} {partner}\n"
                         f"{late}\n")
            run = lambda *a: subprocess.run(
                [sys.executable, str(harness), *a], cwd=str(harness.parent),
                capture_output=True, text=True, timeout=600)
            made = plan_plain(lambda shape: run(
                "plan", "--seed=7", shape, "--lines=4",
                "--input-format=literal", f"--fill={draft}",
                f"--out={bp}"), "split-word-real-grade")
            self.assertEqual(made.returncode, 0, made.stdout[-2000:])
            got = run("song", bp, draft, "--input-format=literal",
                      "--groups=2,3", "--subdivision", "4")
        self.assertNotIn("UNJUDGED", got.stdout)
        self.assertEqual(got.returncode, 0, got.stdout[-2000:])

    def test_scheme_v1_is_frozen(self):
        old = LH.Lexicon(strip_parens=True, pronunciations=None,
                         reader_scheme="v1")
        joined = [w for w in self.words if len(old.word_pieces(w)) == 1]
        self.assertEqual(joined[:5], [])


class ACheckCountsAnEndWordAsSpelled(unittest.TestCase):
    """THE READER READS AN EDGE-MARKED WORD AS SPELLED (scheme v2,
    `AWordSpelledWithAnEdgeApostropheKeepsItsOwnEntry`), and a check that
    counts an end word's readings must count the same ones. The collision
    check (`coarse_relation_consensus`, quantifier "all") and `revise`'s
    test for whether an unpaired pair is ambiguous looked up only the bare
    key, so they judged an `-in'` spelling without its mark where the reader
    reads it with the mark. A collision is a prohibition, charged only when
    every reading collides (owner ruling 2026-10-01); here each reading is
    asked on its own and the verdict must agree with all of them.

    The words are every dictionary word with an apostrophe at its edge whose
    readings as spelled add one its bare spelling lacks, which ends a line as
    itself, and whose bare spelling has a stressed reading. The collision
    verdict reads every partner, every word sharing that stressed reading's
    rime; the revise comparison reads one seeded draw from them."""

    SEED = 913

    @classmethod
    def setUpClass(cls):
        lex = cls.lex = LH.Lexicon(strip_parens=True, pronunciations=None,
                                   reader_scheme="v2")
        cls.v1 = LH.Lexicon(strip_parens=True, pronunciations=None,
                            reader_scheme="v1")
        fold = LH.fold_apostrophes

        def raw(w):
            return fold(w).lower().strip('"“”.,;:!?()[]')

        def stressed(p):
            return any(x[-1] in "12" for x in p)

        def rime(p):
            i = max(k for k, x in enumerate(p) if x[-1] in "12")
            return (p[i][:-1],) + tuple(p[i + 1:])
        by = {}
        for w, prs in lex.entries.items():
            if w.isalpha() and w.islower():
                for p in prs:
                    if stressed(p):
                        by.setdefault(rime(p), set()).add(w)
        rng = random.Random(cls.SEED)
        cls.pairs, cls.every_pair = [], []
        for w in sorted(lex.entries):
            bare = raw(w).strip("'")
            if raw(w) == bare or bare not in lex.entries:
                continue
            own = [p for p in lex.pronunciation_variants(w)
                   if p not in lex.entries[bare]]
            # DRAWN 2026-12-10 (typed words, round 3): ~~we sang it~~.
            line = f"{FRAME_SANG} {w}"
            toks = LH.line_tokens(line, strip_parens=True, scheme="v2")
            heads = [p for p in lex.entries[bare] if stressed(p)]
            if not own or not toks or toks[-1] != w or not heads:
                continue
            partners = sorted(by.get(rime(heads[0]), set()) - {bare})
            if partners:
                cls.pairs.append((w, line, rng.choice(partners)))
                # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
                # ~~one partner per word, `rng.choice(partners)`~~, for the
                # collision verdict: every partner (about 3 s). The drawn
                # one stays in `cls.pairs` for the revise comparison below.
                cls.every_pair += [(w, line, x) for x in partners]
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`random.Random(cls.SEED).sample(rest, cls.CONTROLS)`~~. Every
        # plain lower-case word of the lexicon. Under a second.
        cls.controls = sorted(w for w in lex.entries
                              if w.isalpha() and w.islower())

    def verdict(self, line, partner, phones=None):
        # With `phones`, the end word is asked with that one reading: its own
        # entry and its bare spelling's both hold just it, so the answer does
        # not depend on which of the two a check looks up.
        from quality.rhyme_types import coarse_relation_consensus
        w = line.split()[-1]
        keys = (w, w.strip("'"))
        saved = {k: self.lex.entries.get(k) for k in keys}
        if phones is not None:
            for k in keys:
                self.lex.entries[k] = [list(phones)]
        # DRAWN 2026-12-10 (typed words, round 3): ~~the night was~~.
        try:
            return coarse_relation_consensus(
                self.lex, line, f"{FRAME_NIGHT} {partner}", LH.Declaration(),
                relation={"RHYME"}, min_score=LH.THETA_COLLISION,
                quantifier="all")
        finally:
            for k, v in saved.items():
                if v is None:
                    self.lex.entries.pop(k, None)
                else:
                    self.lex.entries[k] = v

    def test_premise_the_class_is_not_empty(self):
        self.assertTrue(self.pairs, "PREMISE")
        counted(self, "edge-marked end words and partners", len(self.every_pair))
        counted(self, "control words", len(self.controls))

    def test_the_readings_counted_are_the_readings_read(self):
        for w, _, _ in self.pairs:
            self.assertEqual(LH.end_word_readings(self.lex, w),
                             [list(p) for p in
                              self.lex.pronunciation_variants(w)], w)
            self.assertEqual(LH.end_word_readings(self.v1, w),
                             [list(p) for p in self.v1.entries.get(
                                 w.strip("'").lower(), ())], w)
        wrong = [w for w in self.controls
                 if LH.end_word_readings(self.lex, w)
                 != [list(p) for p in self.lex.entries[w]]]
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of "
                         f"{len(self.controls)} control word(s)")

    def test_a_collision_is_charged_only_when_every_reading_collides(self):
        wrong, mixed = [], 0
        for w, line, partner in self.every_pair:
            each = [self.verdict(line, partner, p)
                    for p in self.lex.pronunciation_variants(w)]
            if None in each:
                continue
            mixed += len(set(each)) > 1
            if self.verdict(line, partner) is not all(each):
                wrong.append((w, partner, each))
        self.assertTrue(mixed, "PREMISE: no word whose readings disagree")
        self.assertEqual(wrong, [])


    def collisions(self, line, partner):
        from quality import revise as RV
        from quality import schemes as SC
        # DRAWN 2026-12-10 (typed words, round 3): ~~Down the road ... gate,
        # Dawn comes up ... late, the night was~~.
        # The A pair is the first drawn one that shares no vowel and no
        # last consonants with the word or its partner, as the typed pair
        # was meant to: the lines beside the pair under test are no
        # relation of it.
        head, late = _outer_apart(line.split()[-1], partner)
        lines = [head, line, late, f"{FRAME_NIGHT} {partner}"]
        if hasattr(RV, "_SCORE_MEMO"):
            RV._SCORE_MEMO.clear()
        rev = RV.Reviser()
        graded = {(c[0], c[1]) for c in LH.check_scheme(
            rev.lex, lines, "ABAC", rev.decl)["collisions"]}
        ins = rev.inspect(lines, SC.mandate("ABAC", n_lines=4))
        revised = {tuple(f.locations) for fs in ins["per_line"].values()
                   for f in fs if f.code == "SCHEME_COLLISION"}
        return graded, revised

    def test_revise_charges_the_collisions_the_grade_charges(self):
        # `Reviser._collides_however_sung` decides whether an unpaired pair
        # must be asked again under every reading. Read with the bare key
        # (as before 2026-11-23) it took a word with one bare reading and two
        # as spelled for unambiguous, and charged a collision the grade did
        # not; the bare-key reading is put back at that one place to show it.
        # Too big for a whole-population pass (2026-12-11): every partner of
        # every word (`cls.every_pair`), 1,290 pairs, about 2.8 s a pair and
        # each read twice (the bare-key pass): about 7,100 s, projected from
        # a 6-pair sample.
        wrong, split = [], []
        for w, line, partner in self.pairs:
            graded, revised = self.collisions(line, partner)
            if graded != revised:
                wrong.append((w, partner, graded, revised))
        saved = LH.end_word_readings

        def bare_here(reader, word):
            if sys._getframe(1).f_code.co_name == "_collides_however_sung":
                key = LH.fold_apostrophes(word).lower().strip("'\".,;:!?()[]")
                return list(reader.entries.get(key) or ())
            return saved(reader, word)
        # The words that split are also in the line-end hearing's class
        # (`AWordWithNoStressIsHeardStressedAtALineEnd`), which makes an
        # ending ambiguous by itself, so that hearing is off while the bare
        # key is shown.
        heard = LH.sung_stressed_at_line_end
        LH.end_word_readings = bare_here
        LH.sung_stressed_at_line_end = lambda _r, _w: False
        try:
            for w, line, partner in self.pairs:
                graded, revised = self.collisions(line, partner)
                if graded != revised:
                    split.append(w)
        finally:
            LH.end_word_readings = saved
            LH.sung_stressed_at_line_end = heard
        self.assertEqual(wrong, [])
        self.assertTrue(split, "PREMISE: the bare key changes no answer")


class AWordWithNoStressIsHeardStressedAtALineEnd(unittest.TestCase):
    """THE OWNER'S RULING (2026-11-23): a word whose own entry gives it one
    vowel and no stress ('cause K AH0 Z, 'em AH0 M) may be sung stressed when
    it ends a line, so 'cause/buzz and 'em/hum are full rhymes there.

    THE RULE (scheme v2 only; scheme v1 is frozen): a word whose own
    dictionary entry has exactly one vowel and no stressed syllable in every
    reading, and every one of whose readings has exactly one vowel, is ALSO
    heard with that vowel stressed when it is a line's last token. The
    dictionary reading stays, and stays first (standing rule 5: a word passes
    if any way of singing it works). Inside a line nothing changes. The class
    is computed here from the dictionary by that rule, not listed, and the
    rule is switched off by replacing `sung_stressed_at_line_end`, so every
    reader is compared with itself."""

    SEED = 913

    @classmethod
    def setUpClass(cls):
        cls.lex = LH.Lexicon(strip_parens=True, pronunciations=None,
                             reader_scheme="v2")
        cls.v1 = LH.Lexicon(strip_parens=True, pronunciations=None,
                            reader_scheme="v1")
        lex = cls.lex

        def vowels(r):
            return sum(1 for p in r if p[-1].isdigit())

        def in_class(w):
            own = lex.entries.get(w, ())
            return (bool(own)
                    and all(vowels(r) == 1
                            and not any(p[-1] in "12" for p in r)
                            for r in own)
                    and all(vowels(r) == 1
                            for r in lex.pronunciation_variants(w)))
        cls.words = sorted(w for w in lex.entries if in_class(w))
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`random.Random(cls.SEED).sample(rest, cls.CONTROLS)`~~, 200 of
        # every plain word. The controls are line-end words, so they are
        # every word that ends a sung line of the English collection
        # (`corpus_lines._end_words`), spelled in plain lower-case letters,
        # in the lexicon and outside the class. About 12 s. (Every plain
        # word, 117,493, projects to about two minutes at that rate.)
        ends = {w for ws in CL._end_words().values() for w in ws}
        cls.controls = sorted(w for w in ends
                              if w in lex.entries and w.isalpha()
                              and w.islower() and not in_class(w))

    @staticmethod
    def line_for(w):
        # A word the reader joins to the one before it (`it 'm` is one
        # token) is set alone on its line, where it is the last token too.
        # DRAWN 2026-12-10 (typed words, round 3): ~~we sang it~~.
        line = f"{FRAME_SANG} {w}"
        toks = LH.line_tokens(line, strip_parens=True, scheme="v2")
        return line if toks and toks[-1] == w else w

    @staticmethod
    def shape(anchors):
        return [[(s["word"], s["nucleus"], tuple(s["coda"]), s["stress"])
                 for s in a] for a in anchors]

    def off(self, fn, *args):
        saved = LH.sung_stressed_at_line_end
        LH.sung_stressed_at_line_end = lambda _r, _w: False
        try:
            return fn(*args)
        finally:
            LH.sung_stressed_at_line_end = saved

    def anchors(self, lex, line):
        return self.shape(LH.line_anchors(lex, line)[0])

    def sylmap(self, lex, line):
        return [(s["word"], s["stress"], s.get("sung_alt", {}).get("stress"))
                for s in LH.word_syllable_map(lex, line)]

    def test_premise_the_class_is_not_empty(self):
        self.assertTrue(self.words, "PREMISE")

    def test_at_a_line_end_the_word_is_also_heard_stressed(self):
        wrong = []
        for w in self.words:
            line = self.line_for(w)
            on, off = self.anchors(self.lex, line), self.off(
                self.anchors, self.lex, line)
            heard = any(a and a[-1][3] == 1 and a[-1][0] == w for a in on)
            if not on or on[0] != off[0] or not heard:
                wrong.append((w, "anchors"))
            last = LH.word_syllable_map(self.lex, line)[-1]
            if last["stress"] != 0 or not (
                    last["stress"] in (1, 2)
                    or last.get("sung_alt", {}).get("stress") in (1, 2)):
                wrong.append((w, "syllable map"))
        self.assertEqual(wrong, [])

    def test_inside_a_line_nothing_changes(self):
        wrong = []
        for w in self.words:
            # DRAWN 2026-12-10 (typed words, round 3): ~~we sang it~~.
            line = f"{w} {FRAME_SANG}"
            if (self.anchors(self.lex, line)
                    != self.off(self.anchors, self.lex, line)
                    or self.sylmap(self.lex, line)
                    != self.off(self.sylmap, self.lex, line)):
                wrong.append(w)
        self.assertEqual(wrong, [])

    def test_scheme_v1_is_frozen(self):
        wrong = []
        for w in self.words:
            line = self.line_for(w)
            if (self.anchors(self.v1, line)
                    != self.off(self.anchors, self.v1, line)
                    or self.sylmap(self.v1, line)
                    != self.off(self.sylmap, self.v1, line)):
                wrong.append(w)
        self.assertEqual(wrong, [])
        self.assertFalse(any(LH.sung_stressed_at_line_end(self.v1, w)
                             for w in self.words))

    def test_controls_other_line_end_words_are_unchanged(self):
        counted(self, "line-final words outside the class", len(self.controls))
        wrong = []
        for w in self.controls:
            # DRAWN 2026-12-10 (typed words, round 3): ~~we sang it~~.
            line = f"{FRAME_SANG} {w}"
            if (self.anchors(self.lex, line)
                    != self.off(self.anchors, self.lex, line)
                    or self.sylmap(self.lex, line)
                    != self.off(self.sylmap, self.lex, line)):
                wrong.append(w)
        self.assertEqual(wrong[:5], [], f"{len(wrong)} of {len(self.controls)}")

    def test_the_owners_pairs_are_full_rhymes_in_a_real_grade(self):
        # ~~The owner's own two pairs~~ Two drawn pairs of the owner's kind
        # (`_sung_stress_pairs`), through the real `plan` and `song`
        # verbs on the plan's group 2,3, with no named relation and asked as
        # a perfect rhyme. Before the rule the second exits 3 on
        # SCHEME_VIOLATION for the owner's two pairs.
        import subprocess
        import tempfile
        harness = Path(LH.__file__).resolve()
        run = lambda *a: subprocess.run(
            [sys.executable, str(harness), *a], cwd=str(harness.parent),
            capture_output=True, text=True, timeout=600)
        # DRAWN 2026-12-11 (`_sung_stress_pairs`): ~~the owner's two typed
        # pairs~~, two class words and their partners. A class word the
        # reader joins to the body's last word is set alone on its line.
        for short, full in _sung_stress_pairs(
                self.words, 2, "owners-pairs-real-grade/pairs",
                set(self.lex.freq_rank)):
            line = f"{BODY} {short}"
            toks = LH.line_tokens(line, strip_parens=True, scheme="v2")
            with tempfile.TemporaryDirectory() as tmp:
                draft = os.path.join(tmp, "draft.txt")
                bp = os.path.join(tmp, "bp.json")
                # DRAWN 2026-12-10 (typed words, round 3): ~~Down the road
                # ... gate / I walk alone and I sing it / Night holds still
                # with a slow low / Dawn comes up ... late~~.
                with open(draft, "w", encoding="utf-8") as fh:
                    head, late = _outer_apart(short, full)
                    fh.write(f"{head}\n"
                             + (line if toks and toks[-1] == short
                                else short)
                             + f"\n{TAIL} {full}\n{late}\n")
                made = plan_plain(lambda shape: run(
                    "plan", "--seed=7", shape, "--lines=4",
                    "--input-format=literal", f"--fill={draft}",
                    f"--out={bp}"), "owners-pairs-real-grade")
                self.assertEqual(made.returncode, 0, made.stdout[-2000:])
                for extra in ((), ("--relations=A:schema:perfect rhyme",)):
                    with self.subTest(pair=(short, full), relation=extra):
                        got = run("song", bp, draft, "--input-format=literal",
                                  "--groups=2,3", "--subdivision", "4",
                                  *extra)
                        self.assertNotIn("SCHEME_VIOLATION", got.stdout)
                        self.assertEqual(got.returncode, 0,
                                         got.stdout[-2000:])


class AReadingTheWriterDeclaredIsNotLifted(unittest.TestCase):
    """REVIEW OF #913 (2026-11-26): the line-end hearing ADDS a stressed
    hearing; it never overrides a reading the writer declared. Two faults:

    - the class was asked of a reader narrowed to the declared occurrence,
      whose entry IS the declaration, so a word whose dictionary entry is
      stressed (one syllable, primary stress), declared unstressed, looked
      like a class word and was heard stressed too;
    - a class word declared unstressed (basis `declared`) was lifted anyway.

    A dictionary-basis pick of a class word keeps the added hearing: the
    class has no stressed reading to pick against, so the pick chooses only
    the vowel. OWNER RULING 2026-11-26, to the question "The `'cause`
    ruling: does a dictionary pronunciation the writer picked still rhyme
    fully with "buzz" at a line end? I recommend yes." (asked by Boris, an
    agent handle John assigned, not the person): "yes". A reading with basis
    `declared` is taken exactly as typed. Every word is drawn by seed from the dictionary; the partner
    rhymes by the stream's own verdict on the undeclared word."""

    SEED, N = "a reading the writer declared", 8

    @classmethod
    def setUpClass(cls):
        cls.base = LH.Lexicon(strip_parens=True, pronunciations=None,
                              reader_scheme="v2")
        lex = cls.base

        def vowels(r):
            return sum(1 for p in r if p[-1].isdigit())

        def stress_free(r):
            return not any(p[-1] in "12" for p in r)
        rng = random.Random(cls.SEED)
        plain = sorted(w for w, rs in lex.entries.items()
                       if w.isalpha() and w.islower() and len(rs) == 1)
        # Too big for a whole-population pass (2026-12-11): every plain word
        # with one reading of one stressed vowel, 9,627, about 0.75 s a word
        # (a lexicon built for its declaration): about 7,300 s, projected
        # from a 20-word sample.
        cls.stressed = rng.sample(
            [w for w in plain if vowels(lex.entries[w][0]) == 1
             and not stress_free(lex.entries[w][0])], cls.N)
        cls.klass = sorted(
            w for w, rs in lex.entries.items()
            if rs and all(vowels(r) == 1 and stress_free(r) for r in rs)
            and all(vowels(r) == 1 for r in lex.pronunciation_variants(w))
            and LH.sung_stressed_at_line_end(lex, w))
        # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"):
        # ~~`rng.shuffle(cls.klass)`, and the first `N` read~~. Every class
        # word, about 15 s.

    @staticmethod
    def line_for(w):
        # DRAWN 2026-12-10 (typed words, round 3): ~~we sang it~~.
        line = f"{FRAME_SANG} {w}"
        toks = LH.line_tokens(line, strip_parens=True, scheme="v2")
        return (line, len(toks)) if toks and toks[-1] == w else (w, 1)

    def declared(self, w, phones, basis):
        line, token = self.line_for(w)
        row = {"line": line, "token": token, "word": w, "phones": phones,
               "basis": basis, "source": "test: the writer's own reading"}
        return LH.Lexicon(strip_parens=True, pronunciations=[row],
                          reader_scheme="v2"), line

    def end_stresses(self, lex, line, w):
        return {a[-1]["stress"] for a in LH.line_anchors(lex, line)[0]
                if a and a[-1]["word"] == w}

    def promoted(self, lex, line):
        """-> `relations._promotable_final` on the line's last token, the
        relations stream's line-end promotion, read through `lex`."""
        import types
        import quality.relations as RL
        import quality.revise as RV
        with LH.reader_scheme_scope("v2"):
            stream = RL.build_stream([line], RV.relation_phonology_for(lex))
            last = stream.lines[0][-1]
            ids = tuple(i for i in stream.lines[0]
                        if stream.units[i].token == stream.units[last].token)
            return RL._promotable_final(stream, ids, 0,
                                        types.SimpleNamespace(direction=1))

    def test_a_stressed_word_declared_unstressed_is_heard_as_declared(self):
        for w in self.stressed:
            phones = [p[:-1] + "0" if p[-1:].isdigit() else p
                      for p in self.base.entries[w][0]]
            lex, line = self.declared(w, phones, "declared")
            with self.subTest(word=w, phones=phones):
                self.assertFalse(LH.sung_stressed_at_line_end(
                    lex.for_line(line).for_token(self.line_for(w)[1] - 1), w))
                self.assertEqual(self.end_stresses(lex, line, w), {0})

    def test_a_class_word_declared_unstressed_is_not_lifted(self):
        counted(self, "class words declared unstressed", len(self.klass))
        for w in self.klass:
            lex, line = self.declared(w, list(self.base.entries[w][0]),
                                      "declared")
            with self.subTest(word=w):
                self.assertEqual(self.end_stresses(lex, line, w), {0})
                self.assertFalse(self.promoted(lex, line))

    def test_a_dictionary_pick_of_a_class_word_keeps_the_added_hearing(self):
        counted(self, "class words picked from the dictionary", len(self.klass))
        for w in self.klass:
            lex, line = self.declared(w, list(self.base.entries[w][0]),
                                      "dictionary")
            with self.subTest(word=w):
                self.assertIn(1, self.end_stresses(lex, line, w))
                self.assertTrue(self.promoted(lex, line))


class EachLineEndHearingSiteChangesARealAnswer(unittest.TestCase):
    """ONE INPUT PER SITE (the coordinator's ruling on #913): a place that
    reads `sung_stressed_at_line_end` stays only if some input gets a
    different real answer with that one place switched off. A place is
    switched off by name, so the rule keeps working everywhere else. The
    words are the rule's own class; each partner is a seeded draw from the
    dictionary words whose stressed rime is the class word's rime.

      line_anchors         `screen`: RHYME among the pair's relations
      _promotable_final    `screen --relation`: the declared relation holds
      word_syllable_map    `song` with token groups: the slot is judged
      candidates           `Reviser.inspect`: no collision the grade lacks
      _collides_however_sung  the same, on a word with one reading
      _line_end_stressed_anchor  the rhyme search offers the pair as RHYME

    And with every site off at once, a real grade moves only rhyme findings.

    The fit reader had a site too. No input changed its answer, so it was
    taken out."""

    SEED = 913
    SHIM = ("import sys\n"
            "import lyric_harness as LH\n"
            "off = sys.argv.pop(1)\n"
            "real = LH.sung_stressed_at_line_end\n"
            "def caller():\n"
            "    f = sys._getframe(2)\n"
            "    if f.f_code.co_name == 'sung_stressed_at_line_end':\n"
            "        f = f.f_back\n"
            "    return f.f_code.co_name\n"
            "LH.sung_stressed_at_line_end = lambda r, w: (\n"
            "    False if off == '*' or caller() == off else real(r, w))\n"
            "LH.main()\n")

    @classmethod
    def setUpClass(cls):
        lex = cls.lex = LH.Lexicon(strip_parens=True, pronunciations=None,
                                   reader_scheme="v2")
        cls.words = sorted(w for w in lex.entries
                           if LH.sung_stressed_at_line_end(lex, w))

        def rime(ph):
            i = max(k for k, p in enumerate(ph) if p[-1].isdigit())
            return (ph[i][:-1],) + tuple(ph[i + 1:])
        by = {}
        for w, prs in lex.entries.items():
            if w.isalpha() and w.islower():
                for p in prs:
                    if (sum(x[-1].isdigit() for x in p) == 1
                            and any(x[-1] == "1" for x in p)):
                        by.setdefault(rime(p), set()).add(w)
        rng = random.Random(cls.SEED)
        cls.partner = {w: rng.choice(sorted(by[rime(lex.entries[w][0])]
                                            - {w.strip("'")}))
                       for w in cls.words}
        cls.harness = Path(LH.__file__).resolve()

    def run_verb(self, site, *args):
        import subprocess
        return subprocess.run(
            [sys.executable, "-c", self.SHIM, site or "-", *args],
            cwd=str(self.harness.parent), capture_output=True, text=True,
            timeout=600)

    @staticmethod
    def caller():
        # The place that asked, past `Lexicon.sung_stressed_at_line_end`,
        # through which a module that does not import lyric_harness asks.
        f = sys._getframe(2)
        if f.f_code.co_name == "sung_stressed_at_line_end":
            f = f.f_back
        return f.f_code.co_name

    def site_off(self, site, fn, *args):
        saved = LH.sung_stressed_at_line_end
        LH.sung_stressed_at_line_end = lambda r, w: (
            False if self.caller() == site else saved(r, w))
        try:
            return fn(*args)
        finally:
            LH.sung_stressed_at_line_end = saved

    def lines(self, w, partner_line):
        # DRAWN 2026-12-10 (typed words, round 3): ~~I walk alone and I
        # sing it / Night holds still with a slow low / Down the road ...
        # gate / Dawn comes up ... late~~.
        line = f"{BODY} {w}"
        toks = LH.line_tokens(line, strip_parens=True, scheme="v2")
        tail = f"{TAIL} {self.partner[w]}"
        first, late = _outer_apart(w, self.partner[w])
        head = [first, line if toks and toks[-1] == w else w]
        return head + ([tail, late] if partner_line == 3 else [late, tail])

    def test_premise_every_class_word_has_a_partner(self):
        self.assertTrue(self.words, "PREMISE")
        self.assertEqual(set(self.partner), set(self.words))

    def screen(self, site, short, full):
        got = self.run_verb(site, "screen", short, full,
                            "--relation=schema:perfect rhyme")
        self.assertEqual(got.returncode, 0, got.stdout[-2000:])
        row = next(l for l in got.stdout.splitlines()
                   if l.startswith(f"  {short} ~ {full}"))
        rels = row.split("relation(s):", 1)[1].split("|", 1)[0]
        named = next(l for l in got.stdout.splitlines()
                     if l.strip().startswith("NAMED COUNTS:"))
        return ({r.strip() for r in rels.split(",")},
                "1 satisfies, 0 violates" in named)

    def test_screen_line_anchors_and_the_promoted_final(self):
        # ~~The owner's own two pairs~~ Two drawn pairs of the owner's kind
        # (`_sung_stress_pairs`, DRAWN 2026-12-11). With every site on the
        # screen hears a RHYME and the declared perfect rhyme holds, as the
        # grade says. The screen sets each word after a word of its own, so
        # a class word the reader joins to the word before it is no end
        # word there and the pair is refused unread (seeds 17 and 29 drew
        # one): the draw here takes only class words the reader keeps whole
        # after a drawn frame word. The other sites set such a word alone on
        # its line.
        whole = [w for w in self.words
                 if LH.line_tokens(f"{FRAME_SAID} {w}", strip_parens=True,
                                   scheme="v2")[-1:] == [w]]
        for short, full in _sung_stress_pairs(
                whole, 2, "screen-sites/pairs", set(self.lex.freq_rank)):
            with self.subTest(pair=(short, full)):
                on = self.screen(None, short, full)
                self.assertIn("RHYME", on[0])
                self.assertTrue(on[1])
                anchors_off = self.screen("line_anchors", short, full)
                self.assertNotIn("RHYME", anchors_off[0])
                promoted_off = self.screen("_promotable_final", short, full)
                self.assertFalse(promoted_off[1])

    def test_song_slots_word_syllable_map(self):
        # Words with no stressed reading at all: bound at their own word on
        # each line (T8), the slot is judged only through the sung hearing.
        import tempfile
        bare = [w for w in self.words
                if not any(p[-1] in "12"
                           for r in self.lex.pronunciation_variants(w)
                           for p in r)
                and self.lines(w, 3)[1] != w]
        self.assertTrue(bare, "PREMISE")
        # The drawn bodies are seven tokens each, so the slot word is T8.
        for body in (BODY, TAIL):
            n = len(LH.line_tokens(body, strip_parens=True, scheme="v2"))
            if n != 7:
                raise AssertionError(f"PREMISE: the drawn body {body!r} "
                                     f"reads as {n} tokens, not 7")
        wrong = []
        for w in bare:
            with tempfile.TemporaryDirectory() as tmp:
                draft = os.path.join(tmp, "draft.txt")
                bp = os.path.join(tmp, "bp.json")
                with open(draft, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(self.lines(w, 3)) + "\n")
                made = plan_plain(lambda shape: self.run_verb(
                    None, "plan", "--seed=7", shape, "--lines=4",
                    "--input-format=literal", f"--fill={draft}",
                    f"--out={bp}"), "song-slots-word-syllable-map")
                self.assertEqual(made.returncode, 0, made.stdout[-2000:])
                verb = ("song", bp, draft, "--input-format=literal",
                        "--groups=2.T8,3.T8", "--subdivision", "4")
                on = self.run_verb(None, *verb).returncode
                off = self.run_verb("word_syllable_map", *verb).returncode
                if on == 2 or off != 2:
                    wrong.append((w, self.partner[w], on, off))
        self.assertEqual(wrong, [])

    def collisions(self, lines):
        from quality import revise as RV
        from quality import schemes as SC
        if hasattr(RV, "_SCORE_MEMO"):
            RV._SCORE_MEMO.clear()
        ins = RV.Reviser().inspect(lines, SC.mandate("ABAC", n_lines=4))
        return {tuple(f.locations) for fs in ins["per_line"].values()
                for f in fs if f.code in RV.COLLISION_FINDINGS}

    def test_revise_charges_no_collision_the_grade_does_not(self):
        # Lines 2 and 4 are unpaired. A collision is a prohibition, charged
        # only when every way of singing the pair collides; the weak hearing
        # does not, so neither the grade nor `revise` may charge one.
        from quality import revise as RV
        found = {"candidates": [], "_collides_however_sung": []}
        for w in self.words:
            lines = self.lines(w, 4)
            graded = LH.check_scheme(self.lex, lines, "ABAC",
                                     RV.Reviser().decl)["collisions"]
            self.assertNotIn((2, 4), {(c[0], c[1]) for c in graded}, w)
            self.assertNotIn((2, 4), self.collisions(lines), w)
            for site in found:
                if (2, 4) in self.site_off(site, self.collisions, lines):
                    found[site].append(w)
        self.assertTrue(found["candidates"], found)
        self.assertTrue(found["_collides_however_sung"], found)


    def offered(self, engine, query, want):
        rows = engine.candidates(query, 5000)["candidates"]
        return next((set(r["relations"]) for r in rows
                     if r["word"] == want), set())

    def test_the_rhyme_search_offers_the_pairs(self):
        # The search's query and every candidate it offers are line-end
        # words, so the query is heard both ways and so is each indexed
        # word in the class. Queries outside the class are unchanged.
        decl = LH.Declaration()
        on = LH.CandidateEngine(self.lex, decl)
        off = self.site_off("_line_end_stressed_anchor", LH.CandidateEngine,
                            self.lex, decl)
        # DRAWN 2026-12-11 (`_sung_stress_pairs`): ~~the owner's two typed
        # pairs~~. Both words of a pair are words the search indexes (it
        # offers only words of the frequency list).
        for short, full in _sung_stress_pairs(
                self.words, 2, "rhyme-search/pairs", set(self.lex.freq_rank)):
            for q, want in ((short, full), (full, short)):
                with self.subTest(query=q, offered=want):
                    self.assertIn("RHYME", self.offered(on, q, want))
                    self.assertNotIn("RHYME", self.site_off(
                        "_line_end_stressed_anchor", self.offered, off, q,
                        want))
        pool = sorted(w for w in self.lex.freq_rank
                      if w.isalpha() and w in self.lex.entries
                      and w not in self.words)
        moved = []
        # Too big for a whole-population pass (2026-12-11): every word of
        # the frequency list outside the class (`pool`), 39,414 queries,
        # about 2 s a query asked with the site on and off: about 78,000 s,
        # projected from a 10-query sample.
        for q in random.Random(self.SEED).sample(pool, 30):
            a = on.candidates(q, 50)["candidates"]
            b = self.site_off("_line_end_stressed_anchor", off.candidates,
                              q, 50)["candidates"]
            if a != b:
                moved.append(q)
        self.assertEqual(moved, [])

    def test_a_real_grade_moves_only_rhyme_findings(self):
        # ~~The owner's two pairs~~ Two drawn pairs of the owner's kind
        # (`_sung_stress_pairs`, DRAWN 2026-12-11) and a seeded draw of two
        # more class words, through `plan` and `song` on the plan's group
        # 2,3, with no named relation and asked as a perfect rhyme, every
        # site on and every site off. What moves is a rhyme finding
        # (`revise.RHYME_FINDINGS`).
        import tempfile
        from quality import revise as RV
        drawn = _sung_stress_pairs(self.words, 2,
                                   "sung-stress-real-grade/pairs",
                                   set(self.lex.freq_rank))
        rest = [w for w in self.words if w not in dict(drawn)]
        words = drawn + [
            (w, self.partner[w])
            for w in random.Random(self.SEED).sample(rest, 2)]
        wrong, ever_moved = [], set()
        for short, full in words:
            # DRAWN 2026-12-10 (typed words, round 3): ~~I walk alone and
            # I sing it / Down the road ... gate / Night holds still with a
            # slow low / Dawn comes up ... late~~.
            line = f"{BODY} {short}"
            toks = LH.line_tokens(line, strip_parens=True, scheme="v2")
            with tempfile.TemporaryDirectory() as tmp:
                draft = os.path.join(tmp, "draft.txt")
                bp = os.path.join(tmp, "bp.json")
                with open(draft, "w", encoding="utf-8") as fh:
                    head, late = _outer_apart(short, full)
                    fh.write(f"{head}\n"
                             + (line if toks and toks[-1] == short
                                else short) + "\n"
                             f"{TAIL} {full}\n"
                             f"{late}\n")
                made = plan_plain(lambda shape: self.run_verb(
                    None, "plan", "--seed=7", shape, "--lines=4",
                    "--input-format=literal", f"--fill={draft}",
                    f"--out={bp}"), "sung-stress-real-grade")
                self.assertEqual(made.returncode, 0, made.stdout[-2000:])
                for extra in ((), ("--relations=A:schema:perfect rhyme",)):
                    found = {}
                    for site in (None, "*"):
                        got = self.run_verb(
                            site, "song", bp, draft, "--input-format=literal",
                            "--groups=2,3", "--subdivision", "4", *extra)
                        rec = next((json.loads(l.split("lyric result:", 1)[1])
                                    for l in got.stdout.splitlines()
                                    if l.strip().startswith("lyric result:")),
                                   None)
                        self.assertIsNotNone(rec, got.stdout[-2000:])
                        found[site] = {
                            (f["code"], f["severity"],
                             tuple(map(str, f.get("locations", ()))))
                            for f in rec.get("findings", [])}
                    moved = {f[0] for f in found[None] ^ found["*"]}
                    ever_moved |= moved
                    if moved - set(RV.RHYME_FINDINGS):
                        wrong.append((short, full, extra, sorted(moved)))
        self.assertTrue(ever_moved, "PREMISE: the rule moved nothing")
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    os.chdir(ROOT)
    coordinate = os.environ.get("TEST_READER_QUOTES_SHARD", "").strip()
    if coordinate:
        sys.path.insert(0, str(ROOT.parent))
        from scripts.run_unittest import main
        sys.exit(main(["--module=quality.test_reader_quotes", "--shard=" + coordinate]))
    unittest.main()
