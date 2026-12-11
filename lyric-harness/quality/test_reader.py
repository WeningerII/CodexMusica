#!/usr/bin/env python3
"""The English reader's one cut (`lyric_harness.reader_line`, scheme v2) and
its frozen predecessor (scheme v1), as properties over generated lines.

The inputs are `quality/reader_cases.py`'s generated lines (an alphabet that
carries every character class the reader treats specially) plus its
`REGRESSIONS`, the reproductions of the defects the reader batch measured.
No test here is a list of named words the reader must accept.

  1. v1 is the pre-batch reader, byte for byte: the tokenizer, the consumers a
     legacy replay reads, the word-level readers a bare word reaches, the
     refusal text of a mismatched declaration, and CLI stdout, against
     `fixtures/reader_v1_oracle.json` (captured on the pre-batch tree;
     `fixtures/capture_reader_v1_oracle.py`).
  2. Nothing else moves: on lines without a trigger (a numeral, an ASCII dash
     run, U+00AD, U+2010/U+2011, a non-NFC sequence), v2 equals v1.
  3. Numerals: every N character outside a stripped aside sits in exactly one
     numeral token, the end word never skips a trailing numeral, and no
     numeral reaches the g2p fallback or a piece reader undeclared.
  4. Dash runs: no token holds `--`; k >= 2 hyphens split a token in two, one
     never does.
  5. Normalisation: NFD and NFC read alike; U+00AD at any interior position
     of a token (an enclitic's included) changes no text and grows its piece
     by one; U+2010/U+2011 read as `-`; U+2032 does not fold.
  6. Raw spans: pieces are disjoint, ascending and in range, contain no
     whitespace, and rebuild the token's text; beside a Hangul jamo
     composition too, and the Library claims `exact` only for such a span.
  7. One coordinate: line_tokens, Lexicon.transcribe, word_syllable_map,
     line_anchors' tags, English.tokens_for_line (with and without a
     lexicon), the relations stream and fit.read_line agree.
  8. Declarations: a declared reading on any token -- numeral or joined --
     validates and reads, and the grid's end word binds it through the
     reader's own runs; an undeclared numeral is refused visibly on every
     surface, as a numeral.
  9. Legacy replay plumbing: a deferred state or kitchen checkpoint without
     `reader_scheme` resumes as v1 (a pre-batch checkpoint byte for byte); a
     declared `--reader-scheme` that differs refuses, on `tryline`'s
     pre-flight against a deferred state as on the resume (one read-only
     check); a call checkpoint's `answered` block replays on its own
     scheme; the run key is the
     pre-batch key under v1; a request's scheme does not outlive it in a warm
     process; the Gutenberg rows rebind by raw span.
 10. The website mirror's fixture is fresh (`reader_cases.py --check`).
 11. Evidence asked for by the review: real pre-batch deferred states of every
     status resume as v1 through the CLI (`fixtures/reader_v1_defer_states.json`);
     one warm worker (`mcp/worker.py` run_one + run_reader) serves both schemes
     in either order with per-scheme lexicon caches and the Library's rebind;
     a lexicon whose scheme differs from the process's is followed by every
     consumer, and no production cut omits its scheme; the grid refuses a
     numeral end and binds a declared end after a dash run; an appended printed
     endpoint is never read (stream and Library); a declaration never changes
     the token cut; no token or raw run piece crosses whitespace under NFC,
     nor takes in a symbol whose normal form carries a combining mark
     (U+2ADC, the musical note symbols: the line reads as with U+266A).

Run: python3 quality/test_reader.py
"""
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import lyric_harness as LH  # noqa: E402
import reader_cases as RC  # noqa: E402

ORACLE = json.loads((HERE / "fixtures" / "reader_v1_oracle.json").read_text(encoding="utf-8"))
GENERATED = RC.generated_lines() + RC.REGRESSIONS


def _tsv_rows(name):
    """-> the data rows of a shipped supplement file under `data/`, each
    {column: text}, read with `csv` -- never through the supplement's own
    loader, which these tests exercise."""
    import csv
    with open(ROOT / "data" / name, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(
            (line for line in fh if line.strip() and not line.startswith("#")),
            delimiter="\t", quoting=csv.QUOTE_NONE))


def _v2_only_rows():
    """-> the reviewed v2 supplement rows as the shipped files hold them: the
    rows of `data/lexicon_supplement_v2.tsv` whose (word, phones) are not a
    row of `data/lexicon_supplement.tsv` (v1). Words the plain dictionary
    does not hold, each with its reading (`phones`) and provenance
    (`source`)."""
    v1 = {(r["word"], r["phones"]) for r in _tsv_rows("lexicon_supplement.tsv")}
    return [r for r in _tsv_rows("lexicon_supplement_v2.tsv")
            if (r["word"], r["phones"]) not in v1]


#: The voiceless consonants of CMUdict's phone set. The raising rule as
#: M-322 states it (2026-10-30): a PRICE vowel AY straight before one of
#: these gains a raised alternate UI, its stress kept.
VOICELESS = frozenset("P T K F TH S SH CH HH".split())


def _raised(phones):
    """-> `phones` with each AY before a voiceless consonant read UI, or
    None when no AY stands there: the stated rule, on a row's own phones."""
    out = [("UI" + p[2:]) if p[:2] == "AY" and nxt in VOICELESS else p
           for p, nxt in zip(phones, list(phones[1:]) + [""])]
    return out if out != list(phones) else None


def _tail(phones):
    """-> a reading's rhyme tail: its phones from the last stressed vowel
    (primary or secondary) to the end, stress marks dropped. A reviewed
    compound's last element carries secondary stress, and it rhymes there."""
    at = max(i for i, p in enumerate(phones) if p[-1] in "12")
    return tuple(p.rstrip("012") for p in phones[at:])


def _onset_of(phones):
    """-> the consonant just before that last stressed vowel ("" when a
    vowel or nothing stands there), as `corpus_lines.onset` reads a word."""
    at = max(i for i, p in enumerate(phones) if p[-1] in "12")
    before = phones[at - 1] if at else ""
    return "" if before[-1:].isdigit() else before


_RAW = None


def _vehicles(n, tag):
    """-> n different drawn end words of letters, each one CMUdict reads: the
    vehicles around a token whose own characters (a mark, a symbol, an
    apostrophe, an aside's parentheses) are the input a check is about. The
    vehicle is any word; the token under test stays as written."""
    from quality import corpus_lines as CL
    return [r["word"] for r in CL.draw_words(n, "reader/vehicle/" + tag,
                                             where=lambda w: w.isalpha() and len(w) > 1)]


def _raw_readings():
    """-> {word: [phones, ...]}: EVERY reading of every word in the staged
    `cmudict.dict`, parsed plainly (`corpus_lines.cmudict` keeps only the
    first; `Lexicon` is the code under test)."""
    global _RAW
    if _RAW is None:
        _RAW = {}
        with open(ROOT / "cmudict.dict", encoding="utf-8") as fh:
            for raw in fh:
                parts = raw.split("#")[0].split()
                if len(parts) < 2 or raw.startswith(";;;"):
                    continue
                _RAW.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                                []).append(list(parts[1:]))
    return _RAW


def _triggered(text):
    """True when `text` carries a character class scheme v2 reads differently."""
    folded = text.replace("‐", "-").replace("‑", "-").replace("­", "")
    return (LH.has_numeral(text) or "--" in folded or "­" in text
            or "‐" in text or "‑" in text
            # an opening quotation mark leaves its word (2026-10-16)
            or "\u2018" in text or "\u201b" in text
            # a Latin ligature letter is its letters (2026-11-21, bug-hunt
            # finding 14)
            or any("\ufb00" <= c <= "\ufb06" for c in text)
            # a run of apostrophes at a word's edge is one mark (2026-11-23)
            or "''" in LH.normalise_word(text)
            or not unicodedata.is_normalized("NFC", text))


def _closes_on_sung_aside(text, strip_parens):
    """True when, parentheses read as sung, `text` closes on a parenthetical
    after other words: scheme v2's end word is then the word before it
    (`lyric_harness.end_index`, fix-list r16), where v1 read the aside."""
    toks = LH.reader_line(text, strip_parens, "v2").tokens
    return bool(toks) and LH.end_index(toks) != len(toks) - 1


def _texts(rl):
    return [t.text for t in rl.tokens]


class V1Frozen(unittest.TestCase):
    """1. Scheme v1 reproduces the pre-batch reader exactly."""

    @classmethod
    def setUpClass(cls):
        cls.lex = {True: LH.Lexicon(strip_parens=True, reader_scheme="v1"),
                   False: LH.Lexicon(strip_parens=False, reader_scheme="v1")}

    def test_tokenizer_matches_the_pre_batch_oracle(self):
        self.assertEqual([r["text"] for r in ORACLE["tokenizer"]], GENERATED,
                         "the generator moved; the oracle was captured on its old output")
        bad = []
        for row in ORACLE["tokenizer"]:
            for sp, key in ((True, "sp"), (False, "keep")):
                want = row[key]
                got = {"line_tokens": LH.line_tokens(row["text"], sp, scheme="v1"),
                       "raw_final_token": LH.raw_final_token(row["text"], sp, scheme="v1"),
                       "transcribe_words": self.lex[sp].transcribe(row["text"])[1]}
                if got != want:
                    bad.append((row["text"], sp, got, want))
        self.assertEqual(bad[:3], [])

    def test_consumers_match_the_pre_batch_oracle(self):
        import quality.fit as FT
        import quality.relations as RL
        import quality.grid as G
        import quality.loop as loop
        from quality.pronunciation import validate_choices
        sys.path.insert(0, str(HERE / "fixtures"))
        import capture_reader_v1_oracle as CAP
        lex = self.lex[True]
        rck = G.rime_cmudict(lex)
        bad = []
        with LH.reader_scheme_scope("v1"):
            for row in ORACLE["legacy"]:
                got = CAP.consumers(lex, row["text"], LH, FT, RL, G, loop, validate_choices, rck)
                got = json.loads(json.dumps({"text": row["text"], **got}, ensure_ascii=False))
                if got != row:
                    bad.append({k: (got[k], row[k]) for k in row if got.get(k) != row[k]})
        self.assertEqual(bad[:2], [])

    def test_word_level_readers_match_the_pre_batch_oracle(self):
        # A caller handing a bare word to the word-level readers (the
        # `capacity` verb, a word list) under v1 gets the pre-batch answer:
        # the reader-entry normalisation and the numeral guard are v2's.
        import quality.grid as G
        sys.path.insert(0, str(HERE / "fixtures"))
        import capture_reader_v1_oracle as CAP
        lexes = {"none": self.lex[True],
                 "high": LH.Lexicon(fallback="high", reader_scheme="v1"),
                 "low": LH.Lexicon(fallback="low", reader_scheme="v1")}
        words = [r["word"] for r in ORACLE["words"]]
        self.assertEqual(words, CAP.oracle_words(RC))
        with LH.reader_scheme_scope("v1"):
            got = CAP.word_records(words, lexes, LH, G)
            refusals = CAP.declaration_refusals(
                RC.generated_lines()[:200] + RC.REGRESSIONS, self.lex[True])
        bad = [(w, g) for w, g in zip(ORACLE["words"], got) if w != g]
        self.assertEqual(bad[:2], [])
        bad = [(w, g) for w, g in zip(ORACLE["declaration_refusals"], refusals) if w != g]
        self.assertEqual(bad[:2], [])
        self.assertEqual(len(refusals), len(ORACLE["declaration_refusals"]))

    def test_cli_stdout_matches_under_reader_scheme_v1(self):
        env = {k: v for k, v in os.environ.items() if k != "LYRIC_CONTROL_TOKEN"}

        def norm(stdout):
            out = []
            for line in stdout.splitlines():
                if line.startswith("  lyric result: "):
                    rec = json.loads(line[len("  lyric result: "):])
                    rec.pop("reader_scheme", None)
                    out.append(rec)
                else:
                    out.append(line)
            return out
        for case in ORACLE["cli"]:
            r = subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"),
                                "--reader-scheme=v1"] + case["argv"],
                               capture_output=True, text=True, env=env, cwd=ROOT, timeout=600)
            with self.subTest(argv=case["argv"]):
                self.assertEqual(r.returncode, case["exit"])
                self.assertEqual(norm(r.stdout), norm(case["stdout"]))


class NothingElseMoves(unittest.TestCase):
    """2. Without a trigger, v2 is v1."""

    def _lines(self):
        plain = [t for t in RC.generated_lines(4000, seed=99) if not _triggered(t)]
        corpus = []
        for p in sorted((ROOT / "corpus" / "song").glob("eng_*.txt"))[::7]:
            with open(p, encoding="utf-8") as fh:
                corpus += [l.rstrip("\n") for k, l in enumerate(fh) if k % 11 == 0]
        return plain, [t for t in corpus if t.strip() and not _triggered(t)]

    def test_untriggered_lines_read_alike(self):
        plain, corpus = self._lines()
        self.assertGreater(len(plain), 200)
        self.assertGreater(len(corpus), 2000)
        # A line that closes on a sung parenthetical is a trigger for its END
        # WORD only (fix-list r16, the owner's decision 5 of 4 Dec: the
        # ad-lib is sung but is not the end rhyme): its words still read
        # alike, and its v2 end word is the one v1 reads with the
        # parentheses stripped. ~~every untriggered line's end word read
        # alike under both cuts~~
        moved, adlib = [], 0
        for t in plain + corpus:
            for sp in (True, False):
                if LH.line_tokens(t, sp, "v2") != LH.line_tokens(t, sp, "v1"):
                    moved.append((t, sp))
                elif _closes_on_sung_aside(t, sp):
                    adlib += 1
                    if LH.raw_final_token(t, sp, "v2") != LH.raw_final_token(t, True, "v1"):
                        moved.append((t, sp))
                elif LH.raw_final_token(t, sp, "v2") != LH.raw_final_token(t, sp, "v1"):
                    moved.append((t, sp))
        self.assertEqual(moved[:5], [])
        self.assertGreater(adlib, 0)


class Numerals(unittest.TestCase):
    """3. A numeral is one token, refused unless declared."""

    def test_every_numeral_is_inside_exactly_one_numeral_token(self):
        checked = 0
        for text in GENERATED:
            if not unicodedata.is_normalized("NFC", text):
                continue          # a recomposed segment may be shared by two pieces
            kept = LH.reader_line(text, False).tokens
            aside = {i for t in kept if t.aside for a, b in t.pieces for i in range(a, b)}
            for sp in (True, False):
                rl = LH.reader_line(text, sp)
                for i, ch in enumerate(text):
                    if not LH._is_numeral(ch) or (sp and i in aside):
                        continue
                    owners = [t for t in rl.tokens if any(a <= i < b for a, b in t.pieces)]
                    self.assertEqual(len(owners), 1, (text, sp, i))
                    self.assertTrue(owners[0].numeral, (text, owners[0]))
                    checked += 1
        self.assertGreater(checked, 1000)

    def test_the_end_word_never_skips_a_trailing_numeral(self):
        # The tails are generated too: numeral strings drawn from the
        # generator's own numeral alphabet, bare or after Latin letters.
        import random
        rng = random.Random(20261013)
        for text in GENERATED:
            tail = "".join(rng.choice(RC.NUMERALS) for _ in range(rng.randint(1, 4)))
            if rng.random() < 0.4:
                tail = "".join(rng.choice("abcxyz") for _ in range(rng.randint(1, 3))) + tail
            line = text + " " + tail
            self.assertEqual(LH.raw_final_token(line), tail, line)
            self.assertEqual(LH.line_tokens(line)[-1], tail, line)

    def test_no_numeral_reaches_g2p_or_a_piece_reader(self):
        from quality import g2p
        lex = LH.Lexicon(fallback="low")
        seen = []
        real = g2p.Fallback.read

        def spy(self, word):
            seen.append(word)
            return real(self, word)
        g2p.Fallback.read = spy
        try:
            for text in GENERATED[:600]:
                LH.line_anchors(lex, text)
                LH.word_syllable_map(lex, text)
                LH.line_readability(lex, text)
        finally:
            g2p.Fallback.read = real
        self.assertTrue(seen)
        self.assertEqual([w for w in seen if LH.has_numeral(w)], [])
        # And `Fallback.read` refuses one itself, for a caller that bypasses
        # the lexicon.
        self.assertIsNone(lex.g2p_fallback.read("4ever"))
        for text in GENERATED:
            for t in LH.reader_line(text).tokens:
                if t.numeral:
                    self.assertEqual(lex.word_pieces(t.text), [t.text])
                    self.assertEqual(LH.Lexicon.transcribe_word(lex, t.text), ([], True))

    def test_undeclared_numeral_end_word_is_refused_with_its_cause(self):
        lex = LH.Lexicon()
        count = 0
        for text in GENERATED:
            rl = LH.reader_line(text)
            if not (rl.tokens and rl.tokens[-1].numeral and LH.printed_endpoint(rl) is None):
                continue
            count += 1
            anchors, _, oov = LH.line_anchors(lex, text)
            rec = LH.line_readability(lex, text)
            self.assertEqual(anchors, [], text)
            self.assertEqual(rec["final_unreadable_cause"], "numeral", text)
            self.assertIn("declared", rec["reason"])
            self.assertIn(rl.tokens[-1].text, rec["numeral_tokens"])
        self.assertGreater(count, 20)


class DashRuns(unittest.TestCase):
    """4. Two or more hyphens are punctuation; one joins."""

    def test_no_token_holds_a_dash_run(self):
        for text in GENERATED:
            for sp in (True, False):
                rl = LH.reader_line(text, sp)
                for t in rl.tokens + rl.runs:
                    self.assertNotIn("--", t.text, text)

    def test_inserted_runs_split_and_single_hyphens_do_not(self):
        checked = 0
        for text in GENERATED:
            if not unicodedata.is_normalized("NFC", text):
                continue          # whitespace-chunk pieces (see RawSpans)
            for t in LH.reader_line(text, False).tokens:
                if len(t.pieces) != 1 or len(t.text) < 2 or t.text != text[t.pieces[0][0]:t.pieces[0][1]]:
                    continue
                a, b = t.pieces[0]
                cut = next((k for k in range(a + 1, b)
                            if LH.LATIN_SCRIPT.match(text[k - 1]) and LH.LATIN_SCRIPT.match(text[k])), None)
                if cut is None:
                    continue
                for k in (2, 3):
                    new = text[:cut] + "-" * k + text[cut:]
                    toks = [x for x in LH.reader_line(new, False).tokens
                            if x.pieces[0][0] >= a and x.pieces[-1][1] <= b + k]
                    self.assertEqual(len(toks), 2, new)
                    self.assertEqual([p for x in toks for p in x.pieces],
                                     [(a, cut), (cut + k, b + k)], new)
                one = text[:cut] + "-" + text[cut:]
                self.assertEqual(len(LH.reader_line(one, False).tokens),
                                 len(LH.reader_line(text, False).tokens), one)
                checked += 1
                break
        self.assertGreater(checked, 300)


class Normalisation(unittest.TestCase):
    """5. NFC at entry, the hyphen folds, U+00AD ignored, U+2032 kept."""

    @classmethod
    def setUpClass(cls):
        from quality import corpus_lines as CL
        lex = LH.Lexicon()
        def one_stress(word):
            rows = lex.entries.get(word, ())
            return (word.isalpha() and len(rows) == 1
                    and [p[-1] for p in rows[0] if p[-1].isdigit()] == ["1"])
        cls.stem, partner = CL.draw_word_pairs(1, "reader/broken-rhyme",
                                               where=one_stress)[0]
        carriers = CL.lines(4, "reader/broken-carriers",
                            where=CL.filter_from(words="4-8", letters=True,
                                                 is_readable=True))
        cls.prefix = " ".join(CL.words_of(carriers[0])) + ", "
        cls.TAIL = [" ".join(CL.words_of(line)) for line in carriers[1:]]
        cls.TAIL[-1] += " " + partner

    def test_nfd_and_nfc_read_alike(self):
        for text in GENERATED:
            for sp in (True, False):
                self.assertEqual(_texts(LH.reader_line(unicodedata.normalize("NFD", text), sp)),
                                 _texts(LH.reader_line(unicodedata.normalize("NFC", text), sp)), text)

    def test_the_broken_rhyme_split_reads_the_normalised_line(self):
        # Regression: the stream's cross-line split flag (which `broken
        # rhyme` reads) came from an ASCII-only regex on the raw line, so
        # `king-`, `king\u2010`, `king\u2011`, `king-\u00ad` and `king\u00ad-`
        # (one token `king-` to the v2 reader) gave different verdicts.
        import quality.relations as RL
        from quality.phonology.eng import English
        verdicts = {}
        for scheme in ("v2", "v1"):
            with LH.reader_scheme_scope(scheme):
                for h in ("-", "\u2010", "\u2011", "-\u00ad", "\u00ad-"):
                    lines = [self.prefix + self.stem + h] + self.TAIL
                    phon = English(fallback="high")
                    if scheme == "v2":
                        self.assertEqual(LH.line_tokens(lines[0])[-1], self.stem + "-")
                    st = RL.build_stream(lines, phon)
                    verdicts[(scheme, h)] = RL.line_pairs_for(
                        RL.REGISTRY["broken rhyme"], st, keep_refusal=True,
                        requested_pairs={(1, 4)}).verdict((1, 4))
        self.assertEqual({h: v for (sc, h), v in verdicts.items() if sc == "v2"},
                         dict.fromkeys(("-", "\u2010", "\u2011", "-\u00ad", "\u00ad-"), True))
        # v1 keeps the pre-batch raw-line flag.
        self.assertEqual({h: v for (sc, h), v in verdicts.items() if sc == "v1"},
                         {"-": True, "\u2010": False, "\u2011": False,
                          "-\u00ad": False, "\u00ad-": False})

    #: The five spellings the v2 reader folds to the one token `king-`.
    HYPHENS = ("-", "\u2010", "\u2011", "-\u00ad", "\u00ad-")
    def _declared(self, scheme, first):
        """-> {relation: verdict} for L1~L4 through the PRODUCTION relation
        reader (`revise.relation_phonology_for` of a plain lexicon), plus the
        line-1 tokens the stream refused."""
        import quality.relations as RL
        import quality.revise as RV
        with LH.reader_scheme_scope(scheme):
            judge = RV.relation_phonology_for(LH.Lexicon(reader_scheme=scheme))
            st = RL.build_stream([first] + self.TAIL, judge)
            out = {rel: RL.line_pairs_for(RL.REGISTRY[rel], st, keep_refusal=True,
                                          requested_pairs={(1, 4)}).verdict((1, 4))
                   for rel in ("broken rhyme", "perfect rhyme")}
            out["unread"] = [w for (li, _, w) in st.unreadable if li == 0]
            return out

    def test_a_declared_relation_reads_the_word_broken_at_the_line_end(self):
        # BB8 (#527, receipts at de44bd78) and 3PO (#527 6163315071): under v2
        # the REGISTERED relation reader -- what `relation_phonology_for` gives
        # a plain lexicon, fallback refused -- could not read the canonical
        # token `king-` that `line_anchors` reads, so a declared broken rhyme
        # went True -> None (ASCII) or False -> None (the other four
        # spellings), and a declared perfect rhyme True -> None. The stream
        # now reads the printed part of the line-final broken word through the
        # same phonology; v1, numerals, printed boundaries and bare words keep
        # their answers.
        from quality import phonology as PH
        import quality.revise as RV
        with LH.reader_scheme_scope("v2"):
            judge = RV.relation_phonology_for(LH.Lexicon(reader_scheme="v2"))
            # the production relation reader: the grade's own, which reads a
            # word whose readings differ in length (owner ruling 2026-12-07);
            # REPINNED 2026-12-07 from ~~PH.get("eng")~~, which still refuses.
            self.assertIs(judge, RV._relation_phonology())
            self.assertEqual(judge.syllable_disputes, "first")
            self.assertIsNone(judge.fallback)            # its fallback policy
            self.assertIsNone(judge.read(self.stem + "-"))       # no bare-word change
            self.assertEqual(judge.split_final_stem(self.stem + "-"), self.stem)
            self.assertIsNone(judge.split_final_stem(self.stem))
        for h in self.HYPHENS:
            king = self.prefix + self.stem + h
            self.assertEqual(self._declared("v2", king),
                             {"broken rhyme": True, "perfect rhyme": True, "unread": []}, h)
            # v1: the pre-batch raw-line answers, unchanged
            self.assertEqual(self._declared("v1", king),
                             {"broken rhyme": h == "-", "perfect rhyme": True, "unread": []}, h)
            # a numeral broken at the line end stays a refused numeral (D14)
            two = self.prefix + "2" + h
            self.assertEqual(self._declared("v2", two),
                             {"broken rhyme": None, "perfect rhyme": None, "unread": ["2-"]}, h)
        # A printed boundary is never read, the broken word before it neither.
        for first, unread in ((self.prefix + "\u0915-", ["\u0915-"]),
                              (self.prefix + "×" + self.stem + "-", ["×" + self.stem + "-", self.stem + "-"]),
                              (self.prefix + "我" + self.stem + "-", [self.stem + "-", "我" + self.stem + "-"])):
            got = self._declared("v2", first)
            self.assertEqual(got["unread"], unread, first)
            self.assertEqual((got["broken rhyme"], got["perfect rhyme"]), (None, None), first)
        with LH.reader_scheme_scope("v1"):
            self.assertIsNone(PH.get("eng").split_final_stem(self.stem + "-"))

    #: The line ends 3PO #519 6166749777 keeps in the acceptance matrix: a
    #: hyphen followed by punctuation or a closing quote (BB8's earlier packet,
    #: de44bd78: `king-,` and `king-.`). None of them is a split line.
    @property
    def PUNCTUATED(self):
        return tuple(self.stem + suffix for suffix in
                     ("-,", "-.", "-;", "-!", "- ,", "-)", "-—", "-'", "-’", "‐,", "-\u00ad."))

    def test_punctuation_after_the_hyphen_is_read_not_continued(self):
        # `split_final` needs a hyphen followed only by whitespace, so the
        # recovery for `king-` (0af39c6f) never reached `king-,`: under v2 the
        # registered relation reader refused the token, and a declared
        # perfect rhyme went True -> None (broken rhyme False -> None), while
        # `line_anchors` -- the grader's end -- reads `king` there. The stream
        # now reads the printed part of the line's last word whenever it ends
        # in a hyphen, and the punctuation never becomes a continuation: the
        # line is not split, so a declared broken rhyme is False, exactly as
        # v1 answers.
        with LH.reader_scheme_scope("v2"):
            lex = LH.Lexicon(reader_scheme="v2")
            judge = __import__("quality.revise", fromlist=["x"]).relation_phonology_for(lex)
            for end in self.PUNCTUATED:
                first = self.prefix + end
                with self.subTest(end=end):
                    self.assertFalse(judge.split_final(first))      # never split
                    anchors, _, _ = LH.line_anchors(lex, first)
                    self.assertEqual(anchors[0][-1]["word_read"], (self.stem,))
        for end in self.PUNCTUATED:
            first = self.prefix + end
            for scheme in ("v1", "v2"):
                with self.subTest(end=end, scheme=scheme):
                    self.assertEqual(self._declared(scheme, first),
                                     {"broken rhyme": False, "perfect rhyme": True, "unread": []})
        # The split line is still split, and still a broken rhyme; a numeral
        # and a printed boundary before the punctuation stay refused.
        self.assertEqual(self._declared("v2", self.prefix + self.stem + "-"),
                         {"broken rhyme": True, "perfect rhyme": True, "unread": []})
        self.assertEqual(self._declared("v2", self.prefix + "2-,"),
                         {"broken rhyme": None, "perfect rhyme": None, "unread": ["2-"]})
        got = self._declared("v2", self.prefix + "×" + self.stem + "-,")
        self.assertEqual((got["broken rhyme"], got["perfect rhyme"]), (None, None))
        # A hyphen inside the last word is not a line-end hyphen.
        from quality import phonology as PH
        with LH.reader_scheme_scope("v2"):
            self.assertIsNone(PH.get("eng").split_final_stem("king-dom"))
            self.assertIsNone(PH.get("eng").split_final_stem("king-'s"))

    def test_final_stem_recovery_keeps_the_declared_judges_fallback_policy(self):
        # P7 / mutant C: a numeral cannot detect accidentally enabling G2P
        # here. An alphabetic morphology-only stem can, with the same word
        # readable as a positive control under an explicitly enabled fallback.
        import quality.relations as RL
        import quality.revise as RV
        from quality import corpus_lines as CL
        from quality.phonology.eng import English
        # 2026-12-10: ~~`viewest`, carried by a typed `I` and `you`~~. The
        # stem is drawn from the end of a sung line: a word CMUdict lacks,
        # spelled as a CMUdict word plus -est (the spelling and the
        # dictionary decide it); two drawn end words carry it. That the judge
        # refuses it and the fallback reads it off the dictionary is the
        # premise, asserted below.
        raw = _raw_readings()

        def ends_on_est(line):
            ws = CL.words_of(line)
            w = ws[-1] if ws else ""
            return (w.isalpha() and w not in raw and w.endswith("est")
                    and any(s in raw for s in (w[:-3], w[:-2], w[:-3] + "e")))
        stem = CL.words_of(CL.draw(1, "reader/fallback-stem", where=ends_on_est)[0]["line"])[-1]
        first, second = (r["word"] for r in CL.draw_words(
            2, "reader/fallback-carriers", where=str.isalpha))
        with LH.reader_scheme_scope("v2"):
            judge = RV.relation_phonology_for(LH.Lexicon(reader_scheme="v2"))
            fallback_phonology = English(fallback="high", reader_scheme="v2")
            self.assertIsNone(judge.read(stem), stem)
            reading = fallback_phonology.read(stem)
            self.assertIsNotNone(reading, stem)
            self.assertNotEqual(reading.layer, "dictionary")
            for ending in ("-", "-,"):
                lines = [f"{first} {stem}{ending}", f"{second} {stem}"]
                with self.subTest(ending=ending):
                    refused = RL.build_stream(lines, judge)
                    self.assertEqual(refused.unreadable,
                                     [(0, 1, stem + "-"), (1, 1, stem)])
                    allowed = RL.build_stream(lines, fallback_phonology)
                    self.assertEqual(allowed.unreadable, [])
                    for stream, expected in ((refused, None), (allowed, False)):
                        self.assertIs(RL.line_pairs_for(
                            RL.REGISTRY["perfect rhyme"], stream, keep_refusal=True,
                            requested_pairs={(1, 2)}).verdict((1, 2)), expected)
            self.assertEqual(self._declared("v2", self.stem + "-"),
                             {"broken rhyme": True, "perfect rhyme": True, "unread": []})

    def test_a_declared_broken_token_reading_precedes_stem_recovery(self):
        # P7 / mutant F2: a conflicting occurrence declaration must win over
        # the dictionary's king. Check both the displaced and selected rhyme,
        # plus the ordinary undeclared stem recovery as a positive control.
        import quality.relations as RL
        import quality.revise as RV
        from quality import corpus_lines as CL
        # 2026-12-10: ~~king-, wing, hat and the declared K AE1 T, typed~~.
        # The broken word and its rhyme are a drawn rhyme pair; the declared
        # reading is the raw CMUdict reading of a word drawn on another rhyme,
        # and `rhymes_declared` is that word's drawn rhyme partner. Each word
        # has one raw reading and one reading in the v2 lexicon, so the
        # definite verdict is the rhyme's.
        raw = _raw_readings()
        v2 = LH.Lexicon(reader_scheme="v2")

        def one_reading(w):
            return (w.isalpha() and CL.syllables(w) == 1 and len(raw.get(w, ())) == 1
                    and len(v2.pronunciation_variants(w)) == 1)
        broken, rhymes_plain = CL.draw_word_pairs(
            1, "reader/declared-broken/stem", where=one_reading)[0]
        source, rhymes_declared = CL.draw_word_pairs(
            1, "reader/declared-broken/declared", where=lambda w: one_reading(w)
            and CL.end_key(w, "rhyme") != CL.end_key(broken, "rhyme"))[0]
        with LH.reader_scheme_scope("v2"):
            for first in (broken + "-", broken + "-,"):
                declared = LH.Lexicon(reader_scheme="v2", pronunciations=[{
                    "line": first, "token": 1, "word": broken + "-",
                    "phones": list(raw[source][0]), "basis": "declared",
                    "source": "test: conflicting occurrence pronunciation"}])
                plain = LH.Lexicon(reader_scheme="v2")
                for lex, other, expected in ((declared, rhymes_plain, False),
                                             (declared, rhymes_declared, True),
                                             (plain, rhymes_plain, True),
                                             (plain, rhymes_declared, False)):
                    with self.subTest(first=first, declared=lex is declared, other=other):
                        stream = RL.build_stream([first, other], RV.relation_phonology_for(lex))
                        self.assertEqual(stream.unreadable, [])
                        self.assertIs(RL.line_pairs_for(
                            RL.REGISTRY["perfect rhyme"], stream, keep_refusal=True,
                            requested_pairs={(1, 2)}).verdict((1, 2)), expected)

    def test_the_brief_verb_judges_the_declared_broken_word(self):
        # The same through the `brief` verb (the connector's lyric_check), one
        # run per scheme and relation over the five spellings at once (groups
        # 1,4;5,8;...): every pair judged and holding under v2, declared
        # broken, declared perfect and undeclared alike. Under v1 the declared
        # perfect and the undeclared pairs hold, and the declared broken rhyme
        # holds for ASCII `-`; the other four v1 broken-rhyme pairs are False
        # (asserted in-process above), where `brief` runs its candidate search
        # (minutes), so that run is not repeated here.
        work = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, work, True)
        five = work / "five.txt"
        five.write_text("\n\n".join("\n".join([self.prefix + self.stem + h]
                                               + self.TAIL) for h in self.HYPHENS) + "\n",
                        encoding="utf-8")
        one = work / "one.txt"
        one.write_text("\n".join([self.prefix + self.stem + "-"] + self.TAIL) + "\n",
                       encoding="utf-8")
        env = {k: v for k, v in os.environ.items()
               if k not in ("LYRIC_CONTROL_TOKEN", "LYRIC_CHECKPOINT_PATH",
                            "LYRIC_REQUEST_DEADLINE_MS")}

        def brief(scheme, draft, groups, relation):
            r = subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"),
                                f"--reader-scheme={scheme}", "brief", str(draft),
                                f"--groups={groups}"]
                               + ([f"--relation={relation}"] if relation else []),
                               capture_output=True, text=True, env=env, cwd=ROOT, timeout=900)
            row = json.loads([l for l in r.stdout.splitlines()
                              if l.startswith("  lyric result: ")][-1][len("  lyric result: "):])
            return row["reader_scheme"], {
                o["id"]: o["status"] for o in row["coverage"]["obligations"]
                if o["layer"] == "rhyme"}, row["coverage"]["certified"]

        all5 = "1,4;5,8;9,12;13,16;17,20"
        pairs5 = {f"rhyme:{a}:{a + 3}:{k}": "answered" for k, a in enumerate((1, 5, 9, 13, 17))}
        runs = [("v2", five, all5, "schema:broken rhyme", pairs5),
                ("v2", five, all5, "schema:perfect rhyme", pairs5),
                ("v2", five, all5, "", pairs5),
                ("v1", five, all5, "schema:perfect rhyme", pairs5),
                ("v1", five, all5, "", pairs5),
                ("v1", one, "1,4", "schema:broken rhyme", {"rhyme:1:4:0": "answered"})]
        for scheme, draft, groups, relation, want in runs:
            with self.subTest(scheme=scheme, relation=relation, draft=draft.name):
                self.assertEqual(brief(scheme, draft, groups, relation), (scheme, want, True))

    def test_a_supplemented_bare_word_is_normalised_as_a_token_is(self):
        # Regression: SupplementedLexicon.transcribe_word looked a supplement
        # row up under the raw spelling, so a bare-word caller missed the row
        # for a U+00AD, U+2010 or NFD spelling the same lexicon reads in a line.
        # 2026-12-10: ~~`streetlight`, its phones and the carrier `the` (DH
        # AH0) typed~~. Every v2-only row of the shipped files
        # (`_v2_only_rows`), its expected reading the row's `phones` and its
        # provenance the row's `source`, with U+00AD at EVERY interior
        # position; the carrier is a drawn end word.
        import quality.lexicon_supplement as LS
        from quality import corpus_lines as CL
        rows = _v2_only_rows()
        self.assertTrue(rows, "PREMISE: the shipped v2 file adds rows to v1")
        carrier = CL.draw_words(1, "reader/supplement-carrier",
                                where=str.isalpha)[0]["word"]
        lex = LS.SupplementedLexicon(version=LS.canonical_version("v2"), reader_scheme="v2")
        v1 = LS.SupplementedLexicon(version=LS.canonical_version("v2"), reader_scheme="v1")
        lead = lex.transcribe(carrier)[0]
        for row in rows:
            word, want = row["word"], row["phones"].split()
            self.assertEqual(LH.Lexicon().transcribe_word(word), ([], True), word)
            soft = [word[:k] + "\u00ad" + word[k:] for k in range(1, len(word))]
            for spelling in [word] + soft:
                self.assertEqual(lex.transcribe_word(spelling), (want, False), spelling)
                self.assertEqual(lex.transcribe(carrier + " " + spelling)[0], lead + want,
                                 (carrier, spelling))
            # Scheme v1 looks the raw spelling up, as before the batch.
            self.assertEqual(v1.transcribe_word(word), (want, False))
            for spelling in soft:
                self.assertNotEqual(v1.transcribe_word(spelling), (want, False), spelling)
            # MOVED HERE 2026-12-10 from the bare-word test below, where it
            # was typed (streetlight): the row found under the normalised
            # spelling is the one credited (its own source, never CMUdict),
            # through `pronunciation_variants`, `reading_source` and
            # `whole_reading` -- the lookup key (`_entry_word`) the checks
            # above do not reach -- and v1 is unchanged. 2026-10-30 (M-322):
            # the row carries its rule-derived raised reading after it.
            alt = _raised(want)
            for spelling in soft:
                self.assertEqual(lex.pronunciation_variants(spelling),
                                 [want] + ([alt] if alt else []), spelling)
                self.assertEqual(lex.reading_source(spelling, want), row["source"], spelling)
                self.assertEqual(lex.whole_reading(spelling), (want, row["source"]), spelling)
                self.assertEqual(v1.pronunciation_variants(spelling), [], spelling)
                self.assertIsNone(v1.whole_reading(spelling), spelling)
            self.assertEqual(v1.whole_reading(word), (want, row["source"]))

    def test_bare_word_variants_are_normalised_as_a_token_is(self):
        # 3PO #527 6163315071 (BB8's minor): `pronunciation_variants` (and the
        # readers built on it: `English.parses`, `whole_reading`, the `types`
        # verb) looked a bare word up under its raw spelling, while
        # `transcribe_word` and every `reader_line` token are normalised under
        # v2. Now one normalisation, the provenance follows the row actually
        # found, and v1 and declared readings are unchanged.
        import copy as _copy
        from quality import corpus_lines as CL
        from quality.phonology.eng import English
        v2, v1 = LH.Lexicon(reader_scheme="v2"), LH.Lexicon(reader_scheme="v1")
        # 2026-12-10: ~~`read`, `the` (U+00AD) and `x-ray` (U+2010, U+2011),
        # carried by a typed `I`~~. A drawn end word takes U+00AD at every
        # interior position; U+2010 and U+2011 replace the hyphen of a
        # hyphenated word CMUdict holds whole, taken from a drawn sung line
        # (no single-word draw returns a hyphenated word). The INDEPENDENT
        # half is the token: the spelling with U+00AD deleted or U+2010/U+2011
        # read as `-`. The readings are compared with the plain spelling's.
        raw = _raw_readings()
        hyphenated = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)+")
        word = CL.draw_words(1, "reader/bare-soft-hyphen",
                             where=lambda w: w.isalpha() and len(w) > 1)[0]["word"]
        lead = CL.draw_words(1, "reader/bare-carrier", where=str.isalpha)[0]["word"]
        line = CL.draw(1, "reader/bare-unicode-hyphen", where=lambda text: any(
            t.lower() in raw for t in hyphenated.findall(text)))[0]["line"]
        joined = next(t.lower() for t in hyphenated.findall(line) if t.lower() in raw)
        cases = ([(word[:k] + "\u00ad" + word[k:], word) for k in range(1, len(word))]
                 + [(joined.replace("-", ch), joined) for ch in ("\u2010", "\u2011")])
        for spelling, plain in cases:
            want = v2.pronunciation_variants(plain)
            self.assertTrue(want, plain)
            # the token a line reads is the normalised spelling
            self.assertEqual(LH.line_tokens(lead + " " + spelling, True, "v2")[-1], plain)
            self.assertEqual(v2.pronunciation_variants(spelling), want, spelling)
            self.assertEqual(v2.transcribe_word(spelling), (list(want[0]), False))
            self.assertEqual(len(English(lexicon=v2).parses(spelling)), len(want), spelling)
            # scheme v1 looks the raw spelling up, as before the batch
            self.assertEqual(v1.pronunciation_variants(spelling), [], spelling)
        # A declared reading is matched on the spelling it names, unchanged:
        # a drawn word CMUdict reads two ways, declared on its second.
        many = CL.draw_words(1, "reader/bare-declared", where=lambda w:
                             w.isalpha() and len(w) > 1 and len(raw.get(w, ())) > 1)[0]["word"]
        second = raw[many][1]
        decl = _copy.copy(v2)
        decl._pronunciation_choice = {"word": many, "phones": second,
                                      "source": "test: a declared second reading"}
        self.assertEqual(decl.pronunciation_variants(many), [second])
        self.assertEqual(decl.pronunciation_variants(many[:1] + "\u00ad" + many[1:]),
                         v2.pronunciation_variants(many))
        # ~~The supplement: the row found under the normalised spelling is
        # the one credited ... (streetlight, typed)~~ -- 2026-12-10: moved
        # into the test above, read from the shipped file's v2-only rows.

    def test_soft_hyphen_inside_a_token_changes_no_text(self):
        # Every interior position of every piece of every token, joined
        # enclitics included (a soft hyphen beside an enclitic once made or
        # broke the join). A position before a combining mark is skipped:
        # there U+00AD would detach the mark, which is a different text.
        checked = 0
        for text in GENERATED + RC.V2_REGRESSIONS:
            if not unicodedata.is_normalized("NFC", text):
                continue
            for sp in (True, False):
                rl = LH.reader_line(text, sp)
                for k, t in enumerate(rl.tokens):
                    for a, b in t.pieces:
                        for pos in range(a + 1, b):
                            if unicodedata.category(text[pos])[0] == "M":
                                continue
                            new = text[:pos] + "\u00ad" + text[pos:]
                            after = LH.reader_line(new, sp)
                            self.assertEqual(_texts(after), _texts(rl), (new, sp))
                            if len(t.pieces) == 1 and "\u00ad" not in text:
                                self.assertEqual(after.tokens[k].pieces, ((a, b + 1),), new)
                            checked += 1
        self.assertGreater(checked, 10000)
        # Regressions: the enclitic join reads past U+00AD.
        # 2026-12-10: ~~go, There, high~~ -- drawn vehicles; the enclitics
        # 'midst and 's, with U+00AD inside, are the tokens under test.
        lead, host, after = _vehicles(3, "enclitic-soft-hyphen")
        self.assertEqual(LH.line_tokens(f"{lead} 'm\u00adidst"), LH.line_tokens(f"{lead} 'midst"))
        self.assertEqual(LH.line_tokens(f"{host.capitalize()} '\u00ads {after}"),
                         [host.capitalize() + "'s", after])

    def test_unicode_hyphens_fold_and_prime_does_not(self):
        for text in GENERATED:
            if "-" not in text:
                continue
            for ch in ("‐", "‑"):
                self.assertEqual(_texts(LH.reader_line(text.replace("-", ch))),
                                 _texts(LH.reader_line(text)), text)
        # Residual, pinned: U+2032 is a different character and stays a breaker.
        # 2026-12-10: ~~the minute′s mark~~ -- drawn vehicles around ′s.
        a, b, c = _vehicles(3, "prime")
        self.assertEqual(LH.line_tokens(f"{a} {b}\u2032s {c}"), [a, b, "s", c])


class RawSpans(unittest.TestCase):
    """6. Pieces locate every token in the original line."""

    def test_pieces_are_ordered_in_range_and_rebuild_the_text(self):
        # A line NFC changes across characters (Hangul jamo) is read in
        # whitespace chunks: its pieces cover the chunk, so only the order,
        # range and whitespace properties are asked of it.
        for text in GENERATED:
            for sp in (True, False):
                rl = LH.reader_line(text, sp)
                prev_end = 0
                overlap = False
                for t in rl.tokens:
                    last = -1
                    for a, b in t.pieces:
                        self.assertTrue(0 <= a < b <= len(text) and a >= last, (text, t))
                        last = b
                        self.assertFalse(any(c.isspace() for c in text[a:b]), (text, t))
                    overlap = overlap or t.pieces[0][0] < prev_end
                    prev_end = t.pieces[-1][1]
                    raw = "".join(text[a:b] for a, b in t.pieces)
                    if not overlap and unicodedata.is_normalized("NFC", text):
                        self.assertEqual(LH.normalise_word(raw), t.text, (text, t))

    def test_raw_runs_never_cross_whitespace(self):
        # Regression: a space followed by marks in non-canonical order is a
        # segment NFC changes, and every output character mapped to the whole
        # segment, so a run built from the marks took the space into its piece
        # (and the v2 end-word swap deleted it). Marks are inserted after every
        # space of generated lines in both orders.
        marks = ("\u0308\u0327", "\u0327\u0308", "\u0301")
        checked = 0
        for k, text in enumerate(GENERATED[:1500]):
            line = text.replace(" ", " " + marks[k % len(marks)], 1)
            for sp in (True, False):
                for t in LH.reader_line(line, sp).runs + LH.reader_line(line, sp).tokens:
                    for a, b in t.pieces:
                        self.assertFalse(any(c.isspace() for c in line[a:b]), (line, t))
                        checked += 1
        self.assertGreater(checked, 1000)
        from quality.loop import swap_end_word
        # 2026-12-10: ~~we go ... night~~ -- drawn vehicles; the marks before
        # the end letter are the input under test.
        a, b, new = _vehicles(3, "swap-after-marks")
        self.assertEqual(swap_end_word(f"{a} {b} \u0308\u0327b", new), f"{a} {b} {new}")


class NfcAcrossWhitespace(unittest.TestCase):
    """8f. A whitespace starter followed by misordered combining marks: NFC
    reorders the marks but the space composes with nothing, so no token and no
    raw run piece may reach across it."""

    def test_no_token_or_run_piece_crosses_whitespace(self):
        marks = ["\u0301", "\u0327", "\u0323", "\u0308", "\u0345", "\u031b"]
        # U+2000 and U+2001 are spaces NFC replaces (by U+2002, U+2003): the
        # starter changes, and must still map to its own codepoint alone.
        spaces = [" ", "\u00a0", "\t", "\u2003", "\u0085", "\u3000", "\u2000", "\u2001"]
        lines = []
        # 2026-12-10: ~~cafe, night, we, go, love, sing, oh, heart, ever~~ --
        # drawn vehicles; the spaces, the misordered marks, 's, the aside's
        # parentheses, the letter x and the numeral 4 are the inputs.
        w = _vehicles(9, "nfc-whitespace")
        for sp in spaces:
            for a in marks:
                for b in marks:
                    if a == b:
                        continue
                    lines += [f"{w[0]}{sp}{a}{b}{w[1]}", f"{w[2]}{sp}{a}{b}'s {w[3]}",
                              f"{w[4]}{sp}{b}{a}x{a} {w[5]}",
                              f"({w[6]}{sp}{a}{b}) {w[7]} 4{sp}{b}{a}{w[8]}"]
        self.assertGreater(sum(not unicodedata.is_normalized("NFC", t) for t in lines), 300)
        checked = 0
        for text in lines:
            for sp_rule in (True, False):
                rl = LH.reader_line(text, sp_rule)
                for t in list(rl.tokens) + list(rl.runs):
                    for a, b in t.pieces:
                        self.assertFalse(any(text[x].isspace() for x in range(a, b)),
                                         (text, sp_rule, t))
                        checked += 1
                    self.assertFalse(any(c.isspace() for c in t.text), (text, t))
        self.assertGreater(checked, 1000)

    def test_a_symbols_normal_form_mark_stays_outside_the_runs(self):
        # The separator property for a symbol NFC rewrites into a symbol plus
        # a combining mark: no token or raw run piece covers the symbol's
        # codepoint, and no run begins with the mark of its normal form,
        # beside whitespace, a further mark, an aside or an enclitic.
        checked = 0
        for sym in RC.NFC_MARK_SYMBOLS:
            own = unicodedata.normalize("NFC", sym)[1:]
            for text in [t for t in RC.nfc_mark_symbol_lines() if sym in t]:
                self.assertFalse(unicodedata.is_normalized("NFC", text))
                at = [i for i, c in enumerate(text) if c == sym]
                for sp_rule in (True, False):
                    rl = LH.reader_line(text, sp_rule)
                    for t in list(rl.tokens) + list(rl.runs):
                        self.assertFalse(t.text[:1] in own, (text, t))
                        for x, y in t.pieces:
                            self.assertFalse(any(x <= i < y for i in at), (text, sp_rule, t))
                            checked += 1
        self.assertGreater(checked, 300)

    def test_a_punctuation_mark_nfc_replaces_stays_outside_the_runs(self):
        # U+037E -> ';' and U+0387 -> U+00B7 before combining marks: the
        # punctuation keeps its own codepoint, so no raw run swallows it.
        # 2026-12-10: ~~love, night~~ -- drawn vehicles around the punctuation.
        left, right = _vehicles(2, "nfc-punctuation")
        for punct in ("\u037e", "\u0387"):
            for a, b in (("\u0301", ""), ("\u0327", "\u0301"), ("\u0301", "\u0327")):
                text = f"{left}{punct}{a}{b}{right}"
                self.assertFalse(unicodedata.is_normalized("NFC", text))
                for sp_rule in (True, False):
                    rl = LH.reader_line(text, sp_rule)
                    for t in list(rl.tokens) + list(rl.runs):
                        for x, y in t.pieces:
                            self.assertFalse(x <= len(left) < y, (text, t))


class NfcMarkSymbols(unittest.TestCase):
    """8g. A non-letter starter whose normal form carries a combining mark
    (U+2ADC FORKING, the musical note symbols): the stream maps the whole form
    to the symbol's codepoint, and its mark must not start a raw run that
    reaches into the next word. The line reads exactly as it does with U+266A
    in the symbol's place."""

    def test_the_fourteen_are_every_such_starter(self):
        found = []
        for cp in range(0x110000):
            ch = chr(cp)
            if unicodedata.category(ch) == "Cs":
                continue
            nfc = unicodedata.normalize("NFC", ch)
            if (nfc != ch and unicodedata.category(ch)[0] not in "MN" and not ch.isalpha()
                    and any(unicodedata.category(c)[0] == "M" for c in nfc)):
                found.append(ch)
        self.assertEqual(found, RC.NFC_MARK_SYMBOLS)
        self.assertEqual(len(found), 14)

    def test_a_symbol_reads_as_a_plain_symbol_does(self):
        def shape(rl):
            return ([tuple(t) for t in rl.tokens], [tuple(t) for t in rl.runs])
        checked = 0
        for sym in RC.NFC_MARK_SYMBOLS:
            for text in [t for t in RC.nfc_mark_symbol_lines() if sym in t]:
                plain = text.replace(sym, "\u266a")
                for sp in (True, False):
                    self.assertEqual(shape(LH.reader_line(text, sp)),
                                     shape(LH.reader_line(plain, sp)), (text, sp))
                    checked += 1
        self.assertEqual(checked, 14 * 6 * 2)

    def test_the_end_word_after_a_symbol_reads_as_after_a_note(self):
        from quality import relations as R
        from quality.phonology.eng import English
        # 2026-12-10: ~~sing along ...love, above, we sing...tonight~~ --
        # drawn vehicles; the symbol is the input under test.
        a, b, end, other, c, d, last = _vehicles(7, "mark-symbol")
        for sym in RC.NFC_MARK_SYMBOLS:
            for scheme in ("v1", "v2"):
                lex = LH.Lexicon(reader_scheme=scheme)
                text = f"{a} {b} {sym}{end}"
                self.assertEqual(LH.line_anchors(lex, text)[1:],
                                 LH.line_anchors(lex, f"{a} {b} \u266a{end}")[1:], (sym, scheme))
                self.assertEqual(LH.raw_final_token(text, scheme=scheme), end, (sym, scheme))
                stream = R.build_stream([text, other], English(lexicon=lex))
                self.assertEqual(stream.lexical_tokens[0], (a, b, end), (sym, scheme))
            self.assertEqual(LH.raw_final_token(f"{c} {d}{sym}{last}", scheme="v2"), last)


class HangulSegments(unittest.TestCase):
    """6b. A Hangul composition maps as its own segment, not a whole chunk."""

    def test_latin_tokens_keep_exact_spans_beside_a_jamo_composition(self):
        checked = 0
        for text in GENERATED + RC.V2_REGRESSIONS:
            if unicodedata.is_normalized("NFC", text) or not any(
                    LH._is_hangul(c) for c in text):
                continue
            for t in LH.reader_line(text, False).tokens:
                raw = "".join(text[a:b] for a, b in t.pieces)
                self.assertEqual(LH.normalise_word(raw), t.text, (text, t))
                checked += 1
        self.assertGreater(checked, 3)

    def test_the_library_claims_exact_only_for_spans_that_rebuild(self):
        sys.path.insert(0, str(ROOT / "library"))
        import library.test_analysis as TA
        # The last three are regressions: a printed endpoint sharing
        # characters with the token before it gave two overlapping exact
        # ranges, and the analysis read that endpoint (duplicated material)
        # as a word: a readable token, a type for its pair, a reading to
        # declare. It is an unread boundary (D14).
        for text in ["love,night \u1100\u1161 sing", "\u1100\u1161\u11a8 cafe\u0301, night",
                     "go \u043a\u043e\u04425", "love q\u0303uiet", "love \u00d7night"]:
            full = text + "\nthe light"
            _, records, _ = TA.complete(TA.source(full), schemas=[])
            rl = LH.reader_line(text, False)
            if LH.printed_endpoint(rl) is not None:
                end = [r for r in records if r["kind"] == "token"
                       and r["line_id"] == "line:0" and r["token"] == len(rl.tokens)]
                self.assertEqual(len(end), 1, text)
                self.assertEqual(end[0]["text"], LH.printed_endpoint(rl).text, text)
                self.assertFalse(end[0]["readable"], text)
                self.assertEqual(end[0]["reading_status"], "unreadable", text)
                self.assertNotIn("reading_choices", end[0], text)
                pairs = [r for r in records if r["kind"] == "native_pair"]
                self.assertTrue(pairs, text)
                for r in pairs:
                    self.assertNotIn("type_coordinate", r, text)
                    self.assertIn("unread boundary", r["reason"], text)
            spans = []
            covered = set()
            for r in records:
                if r["kind"] != "token":
                    continue
                for rng in r["source_ranges"]:
                    if rng.get("precision") == "exact":
                        a, b = rng["codepoint_range"]
                        self.assertEqual(LH.normalise_word(full[a:b]), r["text"], (text, r))
                        spans.append((a, b))
                        self.assertFalse(covered & set(range(a, b)), (text, r))
                        covered |= set(range(a, b))
            self.assertEqual(len(spans), len(set(spans)), text)


class OneCoordinate(unittest.TestCase):
    """7. Every English surface cuts the line the same way."""

    @classmethod
    def setUpClass(cls):
        from quality.phonology.eng import English
        cls.lex = LH.Lexicon()
        cls.eng_lex = English(lexicon=cls.lex)
        cls.eng_plain = English()

    @staticmethod
    def supplement_partner(key, onset, tag):
        from quality import corpus_lines as CL
        return CL.draw_words(1, "reader/recover/" + tag, min_files=1, where=lambda w:
            w.isalpha() and CL.syllables(w) == 1 and CL.end_key(w, "rhyme") == key
            and CL.onset(w) != onset)[0]["word"]

    def test_recovery_end_schemas_use_the_selected_lexicon(self):
        from quality import recover as REC, relations as RL
        from quality.lexicon_supplement import SupplementedLexicon
        from quality.revise import relation_phonology_for
        plain = LH.Lexicon(reader_scheme="v2")
        selected = SupplementedLexicon(version="v2", reader_scheme="v2")

        def schemas(lines, lex):
            web = REC.recover(lines, lex=lex, placements=("end",))["web"]
            return set().union(*(set(e["relations"]) & set(RL.REGISTRY)
                                 for e in web)) if web else set()

        # Actual shipped entries, not synthetic spelling-shape coverage.
        # 2026-12-10: ~~streetlight, streetlights and their typed tails and
        # onset~~ -- every v2-only row of the shipped files (`_v2_only_rows`),
        # its partner drawn on the row's own tail (`_tail`) with another onset
        # (`_onset_of`), the unrelated partner on a tail no row has.
        # ~~sixty-six and twenty-first~~ (2026-12-10) are deleted: they could
        # not fail for this test's reason. The plain reader reads every
        # `rule:number-compound` word from its CMUdict pieces (the hyphen
        # ruling of 2026-11-24; measured over all 135), and twenty-first is
        # CMUdict's own word, in no supplement row. The rule stays covered by
        # the reviewed rows below, which the plain lexicon does not read.
        from quality import corpus_lines as CL
        reviewed = sorted(_v2_only_rows(), key=lambda r: r["word"])
        self.assertTrue(reviewed, "PREMISE: the shipped v2 file adds rows to v1")
        partners = {r["word"]: self.supplement_partner(
                        _tail(r["phones"].split()), _onset_of(r["phones"].split()),
                        f"reviewed-{i}") for i, r in enumerate(reviewed)}
        tails = {_tail(r["phones"].split()) for r in reviewed}
        different = CL.draw_words(1, "reader/recover/other", where=lambda w:
            w.isalpha() and CL.syllables(w) == 1
            and CL.end_key(w, "rhyme") not in tails)[0]["word"]
        unknown = CL.nonword("reader/recover/unread")
        known_pair = CL.draw_word_pairs(1, "reader/recover/plain")[0]
        carrier = [r["word"] for r in CL.draw_words(6, "reader/recover/carriers",
                                                    where=lambda w: w.isalpha())]
        left, right = " ".join(carrier[:3]), " ".join(carrier[3:])
        first_row = reviewed[0]["word"]
        for a, b in (list(partners.items()) + [known_pair]
                     + [(w, different) for w in partners]
                     + [(unknown, partners[first_row])]):
            lines = [f"{left} {a}", f"{right} {b}"]
            for lex in (plain, selected):
                with self.subTest(words=(a, b), selected=lex is selected):
                    # The rule-5 listing recovery reports (M-322 item 5).
                    expected = dict(RL.whole_vocabulary_pairs(
                        lines, relation_phonology_for(lex),
                        requested_pairs={(1, 2)},
                        bound={(1, 2): (-1, -1)}).listed())
                    self.assertEqual(schemas(lines, lex),
                                     set(expected.get((1, 2), ())))
            # THE SELECTED LEXICON REACHES RECOVERY: a supplement-only word
            # is unread by the plain lexicon and stands in relations under the
            # selected one. 2026-10-30 (M-322): streetlight(s)/night(s) no
            # longer carry a DEFINITE perfect rhyme, ~~asserted for all three
            # pairs~~ -- both words gain the raised reading (AY or UI), and
            # recovery's measurement merges the two channel by channel, so the
            # vowel reads undecided even though each accent's whole readings
            # rhyme. That is recovery's reporting (it drops the undecided
            # set: M-322's open list), not a lost lexicon; sixty-six/tricks,
            # with no raised reading, still carries it.
            # FIXED the same day (M-322 item 5): recovery reports the rule-5
            # listing, so the pair whose two accents each rhyme carries
            # perfect rhyme under one whole reading, all three pairs again.
            # REPINNED 2026-11-24 (the owner's ruling on hyphenated words,
            # "lift it"): `sixty-six` ~~is unread by the plain lexicon~~ is
            # read there from its two dictionary parts
            # (`English._piece_readings`), so it rhymes with `tricks` under
            # both lexicons. The closed compounds the plain dictionary lacks,
            # `streetlight(s)`, are still unread by it, and still witness the
            # selected lexicon reaching recovery.
            if a in partners and b != different:
                self.assertTrue(schemas(lines, selected))
                self.assertEqual(schemas(lines, plain), set())
                self.assertIn("perfect rhyme", schemas(lines, selected))
        for a in partners:
            self.assertNotIn("perfect rhyme", schemas([a, different], selected))
        self.assertEqual(schemas([unknown, partners[first_row]], selected), set())

        # Declared readings are a separate fixture, not reviewed vocabulary.
        # 2026-12-10: ~~the typed tail ("IH", "NG") and the declared reading
        # K AE1 T~~. The broken word and its mate are a drawn rhyme pair; the
        # declared reading is the raw CMUdict reading of a word drawn on
        # another rhyme, and the new mate rhymes with that word.
        raw = _raw_readings()

        def one_reading(w):
            return (w.isalpha() and CL.syllables(w) == 1 and len(raw.get(w, ())) == 1
                    and len(plain.pronunciation_variants(w)) == 1)
        word, mate = CL.draw_word_pairs(1, "reader/recover/broken", where=one_reading)[0]
        source, new_mate = CL.draw_word_pairs(1, "reader/recover/declared", where=lambda w:
            one_reading(w) and CL.end_key(w, "rhyme") != CL.end_key(word, "rhyme"))[0]
        marked = word + "-"
        lines = [marked, new_mate]
        declared = LH.Lexicon(reader_scheme="v2", pronunciations=[{
            "line": marked, "token": 1, "word": marked,
            "phones": list(raw[source][0]), "basis": "declared",
            "source": "test: conflicting occurrence pronunciation"}])
        self.assertIn("perfect rhyme", schemas(lines, declared))
        self.assertNotIn("perfect rhyme", schemas([marked, mate], declared))
        self.assertIn("perfect rhyme", schemas([marked, mate], plain))

        # The same adapter keeps aside/voices endpoints aligned too.
        # day/way since 2026-10-30 (M-322), ~~night/light~~: both of those
        # gain the raised reading, which recovery reads as an undecided vowel
        # (above); day/way carry no derived reading.
        # A closing ad-lib is sung but is not the end word (fix-list r16,
        # the owner's decision 5 of 4 Dec), so both readings rhyme day/way;
        # ~~only the aside-stripping reading did~~. A line that is ALL
        # parenthetical keeps its end word only where it is sung.
        adlib_pair = CL.draw_word_pairs(1, "reader/recover/adlibs", where=lambda w:
            w.isalpha() and len(plain.pronunciation_variants(w)) == 1)[0]
        for strip in (True, False):
            lex = LH.Lexicon(reader_scheme="v2", strip_parens=strip)
            adlibbed = [f"{left} {adlib_pair[0]} ({carrier[3]})",
                        f"{right} {adlib_pair[1]} ({carrier[0]})"]
            got = schemas(adlibbed, lex)
            self.assertIn("perfect rhyme", got, strip)
            bare = [t.rsplit(" (", 1)[0] for t in adlibbed]
            got = schemas([f"({bare[0]})", bare[1]], lex)
            self.assertEqual("perfect rhyme" in got, not strip)

        # Fallback remains the REGISTERED relation reader's policy, not a
        # newly propagated Lexicon fallback setting. Exercise a real derived
        # stem, not a stubbed schema verdict.
        # 2026-12-10: ~~viewest / newest, typed, and `"consonance" in got`
        # under high~~. Two different morphology-only stems drawn from the
        # ends of sung lines (words CMUdict lacks, spelled as a CMUdict word
        # plus -est). Under the registered reader (no fallback) neither is
        # read, so the pair stands in nothing: the half this check exists
        # for. Under an explicit high fallback both are read and the pair
        # stands in some schema, the positive control that keeps the first
        # half from being vacuous. WHICH schema is the fallback's reading's
        # answer (consonance held on 6 of 12 drawn pairs), so it is not named.
        from unittest.mock import patch
        from quality.phonology.eng import English

        def ends_on_est(line, other=None):
            ws = CL.words_of(line)
            w = ws[-1] if ws else ""
            return (w.isalpha() and w not in raw and w.endswith("est") and w != other
                    and any(s in raw for s in (w[:-3], w[:-2], w[:-3] + "e")))
        stem = CL.words_of(CL.draw(1, "reader/recover/fallback-stem",
                                   where=ends_on_est)[0]["line"])[-1]
        stem_mate = CL.words_of(CL.draw(1, "reader/recover/fallback-mate", where=lambda
                                        line: ends_on_est(line, stem))[0]["line"])[-1]
        fallback_lex = LH.Lexicon(reader_scheme="v2", fallback="high")
        for mode in (None, "high"):
            with patch("quality.revise._relation_phonology", return_value=English(
                    fallback=mode, reader_scheme="v2")):
                got = schemas([stem, stem_mate], fallback_lex)
                if mode is None:
                    self.assertEqual(got, set(), (stem, stem_mate))
                else:
                    self.assertTrue(got, (stem, stem_mate))

        # The passed lexicon's v2 coordinate wins over a warm v1 process.
        # 2026-10-30 (M-322): asserted as the v2 answer itself, ~~"perfect
        # rhyme" in it~~ -- under v2 streetlights/nights carry the raised
        # reading and no definite perfect rhyme (above), so the old label
        # would now pass only if v1 won. A v1 lexicon answers nothing here.
        row_word = reviewed[-1]["word"]
        v2_answer = schemas([row_word, partners[row_word]], selected)
        self.assertTrue(v2_answer)
        with LH.reader_scheme_scope("v1"):
            self.assertEqual(schemas([row_word, partners[row_word]], selected), v2_answer)

    def test_recovery_preserves_the_legacy_schema_reader(self):
        from quality import recover as REC
        from quality.lexicon_supplement import SupplementedLexicon
        # Frozen before this repair: v1 supplied rows yielded coarse edges
        # while its historical schema reader ignored the supplement.
        # 2026-12-10: ~~streetlights and its typed tail~~ -- each v2-only row
        # of the shipped files, its partner drawn on the row's own tail.
        reviewed = sorted(_v2_only_rows(), key=lambda r: r["word"])
        self.assertTrue(reviewed, "PREMISE: the shipped v2 file adds rows to v1")
        for active in ("v1", "v2"):
            with LH.reader_scheme_scope(active):
                lex = SupplementedLexicon(version="v2", reader_scheme="v1")
                for i, row in enumerate(reviewed):
                    phones = row["phones"].split()
                    mate = self.supplement_partner(_tail(phones), _onset_of(phones),
                                                   f"legacy-{i}")
                    web = REC.recover([row["word"], mate], lex=lex,
                                      placements=("end",))["web"]
                    self.assertEqual(web, [{"a": "1", "b": "2",
                        "words": (row["word"], mate), "score": 1.0,
                        "relations": ["ASSONANCE", "CONSONANCE", "RHYME"]}])

    def test_consumers_share_the_token_coordinate(self):
        import quality.fit as FT
        import quality.relations as RL
        # 2026-12-10: ~~we go (oh) 's the night~~ -- drawn vehicles around the
        # aside's parentheses and the enclitic 's.
        v = _vehicles(5, "aside-enclitic")
        for text in GENERATED[:700] + [f"{v[0]} {v[1]} ({v[2]}) 's {v[3]} {v[4]}"]:
            words = LH.line_tokens(text)
            self.assertEqual(self.lex.transcribe(text)[1], words, text)
            for s in LH.word_syllable_map(self.lex, text):
                self.assertEqual(words[s["widx"]], s["word"], text)
            anchors, _, _ = LH.line_anchors(self.lex, text)
            for a in anchors:
                for s in a:
                    if "widx" in s:
                        self.assertEqual(words[s["widx"]], s["word"], text)
            rl = LH.reader_line(text)
            endpoint = [LH.printed_endpoint(rl).text] if LH.printed_endpoint(rl) else []
            self.assertEqual(self.eng_lex.tokens_for_line(text), words + endpoint, text)
            self.assertEqual(self.eng_plain.tokens_for_line(text), words + endpoint, text)
            st = RL.build_stream([text], self.eng_plain)
            self.assertEqual(list(st.lexical_tokens[0]), words + endpoint, text)
            self.assertEqual(list(FT.read_line(text).tokens), words, text)

    def test_the_printed_endpoint_never_precedes_the_last_token(self):
        # Regression: `I said ×` (U+00D7 is in the token repertoire, not a
        # letter run) appended `said` again as the stream's boundary, so the
        # stream judged a readable end word line_anchors refuses.
        checked = 0
        # 2026-12-10: ~~I said ×~~ -- drawn vehicles before the symbol.
        a, b = _vehicles(2, "printed-symbol")
        said = f"{a.capitalize()} {b} \u00d7"
        for text in GENERATED + [said, "x \u00d72"]:
            rl = LH.reader_line(text)
            end = LH.printed_endpoint(rl)
            if end is None or not rl.tokens:
                continue
            checked += 1
            self.assertGreaterEqual(end.pieces[-1][1], rl.tokens[-1].pieces[-1][1], text)
        self.assertGreater(checked, 20)
        self.assertEqual(self.eng_plain.tokens_for_line(said), [a.capitalize(), b, "\u00d7"])
        self.assertEqual(LH.line_anchors(self.lex, said)[0], [])

    def test_the_stream_never_judges_an_end_word_line_anchors_does_not(self):
        # Regression: U+00D7/U+00F7 are inside the token repertoire and are no
        # letters, so in `\u00d7night` the token is `\u00d7night` and the last
        # raw run only `night`. The stream appended that run as its boundary
        # and READ it, judging `night` where line_anchors refuses the line.
        # An appended printed endpoint is always an unread boundary (D14).
        # Property, on every generated line under each fallback and aside
        # rule: the word the stream judges at the line end is line_anchors'
        # end word, which line_anchors reads too, or the stream refuses; and
        # a line line_anchors refuses for its end word (the last raw run is
        # not the last token) the stream refuses as well. (The stream may
        # refuse a same-word end line_anchors reads -- an unalignable
        # homograph, a hyphen piece -- and that is a readability question,
        # not which word is the end.)
        import quality.relations as RL
        from quality.phonology.eng import English
        # 2026-12-10: ~~night, love, we go, I said~~ -- drawn vehicles around
        # the symbols U+00D7 and U+00F7.
        v = _vehicles(7, "symbol-ends")
        lines = GENERATED + RC.V2_REGRESSIONS + [
            f"\u00d7{v[0]}", f"{v[1]} \u00d7{v[2]}", f"{v[3]} {v[4]} \u00f7{v[1]}",
            f"{v[5].capitalize()} {v[6]} \u00d7"]
        judged_ends = refused_by_identity = 0
        for fb in (None, "high"):
            for sp in (True, False):
                lex = LH.Lexicon(fallback=fb, strip_parens=sp)
                for phon in (English(fallback=fb, lexicon=lex),) + (
                        (English(),) if fb is None and sp else ()):
                    for text in lines:
                        st = RL.build_stream([text], phon)
                        words = st.lexical_tokens[0]
                        # The END word: before a closing sung ad-lib
                        # (fix-list r16), ~~always the last token~~.
                        e = phon.end_token_for_line(text)
                        end = e if e is not None else len(words) - 1
                        judged = (words[end] if words and end < len(words)
                                  and st.tokens.get((0, end)) else None)
                        anchors, last, _ = LH.line_anchors(lex, text)
                        toks = LH.line_tokens(text, sp)
                        tend = LH.end_token_index(LH.reader_line(text, sp, "v2"))
                        by_identity = (not toks or tend is None or tend >= len(toks)
                                       or toks[tend] != LH.raw_final_token(text, sp))
                        key = (fb, sp, text, judged, last)
                        if judged is not None:
                            judged_ends += 1
                            self.assertEqual(judged, last, key)
                            self.assertTrue(anchors, key)
                        if by_identity:
                            refused_by_identity += 1
                            self.assertIsNone(judged, key)
                            self.assertEqual(anchors, [], key)
                        boundary = phon.printed_boundary(text)
                        if boundary is not None:
                            self.assertEqual(boundary, len(toks))
                            self.assertIn((0, boundary, words[boundary]), st.unreadable, key)
                            self.assertNotIn((0, boundary), st.tokens, key)
        self.assertGreater(judged_ends, 1000)
        self.assertGreater(refused_by_identity, 100)
        from quality import corpus_lines as CL
        lexicon = LH.Lexicon()
        first, end, other, partner = [r["word"] for r in CL.draw_words(
            4, "reader/fragment-boundary", where=lambda w: w.isalpha()
            and w in lexicon.entries)]
        marked = f"{first} ×{end}"
        st = RL.build_stream([marked, f"{other} {partner}"], English())
        self.assertEqual(st.lexical_tokens[0], (first, "×" + end, end))
        self.assertEqual({(li, ti) for li, ti, _ in st.unreadable}, {(0, 1), (0, 2)})
        with LH.reader_scheme_scope("v1"):
            self.assertIsNone(English(lexicon=LH.Lexicon()).printed_boundary(marked))

    def test_the_relation_stream_keeps_the_lexicons_aside_rule(self):
        # Regression: under v2 the declared-relation judge's stream stripped
        # `(...)` even for a `--voices` lexicon (relation_phonology_for handed
        # a plain lexicon the shared reader), so it read another end word than
        # line_anchors. Under v1 the stream reads no aside rule, as before.
        import quality.relations as RL
        from quality.revise import Reviser
        for sp in (True, False):
            lex = LH.Lexicon(strip_parens=sp)
            phon = Reviser(lex)._relation_phonology()
            checked = 0
            for text in GENERATED[:700]:
                rl = LH.reader_line(text, sp)
                end = LH.printed_endpoint(rl)
                want = LH.line_tokens(text, sp) + ([end.text] if end else [])
                self.assertEqual(phon.tokens_for_line(text), want, (sp, text))
                checked += "(" in text
            self.assertGreater(checked, 50)
            # 2026-12-10: ~~I love you (yeah) / and I need you (oh)~~ -- drawn
            # vehicles; the asides' parentheses are the input.
            v = _vehicles(8, "closing-aside")
            pair = [f"{v[0]} {v[1]} {v[2]} ({v[3]})", f"{v[4]} {v[5]} {v[6]} ({v[7]})"]
            st = RL.build_stream(pair, phon)
            self.assertEqual([t[-1] for t in st.lexical_tokens],
                             [v[2], v[6]] if sp else [v[3], v[7]])
        with LH.reader_scheme_scope("v1"):
            phon = Reviser(LH.Lexicon(strip_parens=False))._relation_phonology()
            self.assertIsNone(phon.tokens_for_line(pair[0]))

    def test_the_enclitic_after_an_aside_keeps_its_position(self):
        # Regression: under v1 `" ".join(words[:-1])` re-cut the prefix as
        # `go's`, its phones no longer matched the tokens' and the anchor lost
        # its word tags. v2 reads the prefix by position.
        # KEPT TYPED (2026-12-10, STUCK): the whole line. Which tokens the end
        # anchor spans (here from 's on) is line_anchors' stress answer for
        # "the night"; and the v1 half (no word tags) holds only where v1's
        # re-cut prefix ("go's") reads otherwise than its tokens -- with a
        # drawn prefix word it kept its tags (seed default), so the answer
        # turns on the typed word.
        text = "we go (oh) 's the night"
        words = LH.line_tokens(text)
        self.assertEqual(words, ["we", "go", "'s", "the", "night"])
        anchors, last, _ = LH.line_anchors(self.lex, text)
        self.assertEqual(last, "night")
        self.assertEqual([(s["word"], s["widx"]) for s in anchors[0]],
                         [("'s", 2), ("the", 3), ("night", 4)])
        legacy, _, _ = LH.line_anchors(LH.Lexicon(reader_scheme="v1"), text)
        self.assertTrue(legacy and all("widx" not in s for s in legacy[0]))


class LoopSwaps(unittest.TestCase):
    """The reviser's word swaps splice the token the grader binds."""

    def test_a_slot_swap_counts_asides_as_the_lexicon_does(self):
        # Regression: under v2, swap_at_slot cut the line with asides dropped
        # whatever the lexicon declared, while the grader resolves a slot
        # through word_syllable_map, which counts asides for a `--voices`
        # lexicon. A head or T<n> slot after an aside then spliced a
        # different word than the grader binds, and _anchors_at answered True
        # for a splice that never touched the slot's word.
        from quality import slots as SL
        from quality.loop import swap_at_slot
        from quality.revise import Reviser
        lex = LH.Lexicon(strip_parens=False, reader_scheme="v2")
        # 2026-12-10: ~~(oh) hello world, (oh) hello my world, goodbye,
        # zzzqx~~ -- drawn vehicles, a drawn candidate and a drawn non-word;
        # the aside's parentheses and the slot are the input.
        from quality import corpus_lines as CL
        oh, hello, my, world, goodbye = _vehicles(5, "slot-aside")
        unread = CL.nonword("reader/vehicle/slot-aside-unread")
        for text, slot, bound in ((f"({oh}) {hello} {world}", "1.head", oh),
                                  (f"({oh}) {hello} {my} {world}", "1.T2", hello)):
            s = SL.parse_slot(slot)
            self.assertEqual(SL.resolve(lex, text, s)[1], bound)
            new = swap_at_slot(text, s, goodbye, scheme="v2", strip_parens=False,
                               lex=lex)
            self.assertEqual(SL.resolve(lex, new, s)[1], goodbye, (text, new))
            self.assertTrue(Reviser(lex)._anchors_at(text, s, goodbye))
            # The reviser's own trial splice follows its lexicon's aside rule.
            # T2 of `(oh) zzzqx world` is the unreadable `zzzqx`: the grader
            # binds nothing there, and since the slot-binding repair
            # (2026-10-14) a T<n> splice keeps its index and REFUSES an
            # unreadable word rather than guess (it gave True before).
            self.assertFalse(Reviser(lex)._anchors_at(f"({oh}) {unread} {world}",
                                                      SL.parse_slot("1.T2"), goodbye))
            self.assertTrue(Reviser(lex)._anchors_at(f"({oh}) {hello} {world}",
                                                     SL.parse_slot("1.T2"), goodbye))
            # v1 still refuses every line with an aside.
            self.assertIsNone(swap_at_slot(text, s, goodbye, scheme="v1",
                                           strip_parens=False))
        # Property: whichever aside rule the lexicon declares, the token the
        # splice replaced is the token the grader binds, in the grader's cut
        # (for T<n> the token at its index; for the head the first READABLE
        # token, which `slots.resolve` reports through its `widx`).
        # Plain-letter lines, so a retokenised splice cannot join a mark or a
        # repertoire character next to it (a separate question).
        plain = []
        for p in sorted((ROOT / "corpus" / "song").glob("eng_*.txt"))[::9]:
            with p.open(encoding="utf-8") as fh:
                plain += [ln.strip() for ln in fh
                          if re.fullmatch(r"[A-Za-z' ,.!?;:]+", ln.strip())
                          and len(ln.split()) >= 3]
        checked = 0
        lexes = {True: LH.Lexicon(strip_parens=True, reader_scheme="v2"),
                 False: LH.Lexicon(strip_parens=False, reader_scheme="v2")}
        for k, base in enumerate(plain[:1500]):
            text = ("(oh) " + base) if k % 2 else base.replace(" ", " (ah) ", 1)
            for sp in (True, False):
                before = LH.line_tokens(text, sp, "v2")
                glex = lexes[sp]
                for slot, idx in (("1.head", 0), ("1.T2", 1), ("1.T3", 2)):
                    new = swap_at_slot(text, SL.parse_slot(slot), "zqx",
                                       scheme="v2", strip_parens=sp, lex=glex)
                    if new is None or idx >= len(before):
                        continue
                    anc = SL.resolve(glex, text, SL.parse_slot(slot))[0]
                    idx = anc[0][0]["widx"]
                    after = LH.line_tokens(new, sp, "v2")
                    self.assertEqual(after[idx].lower(), "zqx", (text, sp, slot))
                    self.assertEqual(after[:idx] + after[idx + 1:],
                                     before[:idx] + before[idx + 1:], (text, sp, slot))
                    checked += 1
        self.assertGreater(checked, 500)

    def test_the_loops_stock_stubs_splice_under_the_revisers_cut(self):
        # The default proposer (`revise --propose=stub`, the CLI default) and
        # the group stub splice through swap_at_slot; revise_loop binds them
        # to its reviser's cut, so a `--voices` run splices where it grades.
        import quality.loop as LP
        from quality.revise import Reviser
        seen = []
        real = LP.default_propose

        def recording(brief, lines, attempt, reasons=None, whole=(), **kw):
            seen.append(kw)
            return real(brief, lines, attempt, reasons, whole, **kw)
        # A draft the loop asks a line question about: the kitchen fixture's
        # own two lines under AA. The four-line draft this used carried only
        # the shipped CLICHE_PAIR as a line flag, which is not filed since
        # 2026-10-27 (D6 on #519), so no line was asked anything.
        lines = json.loads((HERE / "fixtures" / "reader_v1_checkpoint.json")
                           .read_text(encoding="utf-8"))["draft"]
        try:
            LP.default_propose = recording
            for sp in (True, False):
                seen.clear()
                lex = LH.Lexicon(strip_parens=sp, reader_scheme="v2")
                LP.revise_loop(Reviser(lex=lex), lines, "AA")
                self.assertTrue(seen)
                self.assertEqual({(k["scheme"], k["strip_parens"]) for k in seen},
                                 {("v2", sp)})
                # ... and the GRADING lexicon itself, so the splice lands on
                # the occurrence the grader binds (slot-binding repair).
                self.assertTrue(all(k["lex"] is lex for k in seen))
        finally:
            LP.default_propose = real
        # And the stub itself splices the token the grader binds.
        from types import SimpleNamespace
        from quality import slots as SL
        voices = LH.Lexicon(strip_parens=False, reader_scheme="v2")
        # 2026-12-10: ~~(oh) hello world, goodbye, zzzqx~~ -- drawn.
        from quality import corpus_lines as CL
        oh, hello, world, goodbye = _vehicles(4, "stub-aside")
        b = SimpleNamespace(text=f"({oh}) {hello} {world}", slot=SL.parse_slot("1.T2"),
                            line_no=1, candidates=[goodbye])
        self.assertEqual(LP.default_propose(b, [b.text], 0, scheme="v2", strip_parens=False,
                                            lex=voices),
                         f"({oh}) {goodbye} {world}")
        # An unreadable T2 binds nothing, so the stub refuses there.
        b.text = f"({oh}) {CL.nonword('reader/vehicle/stub-unread')} {world}"
        self.assertIsNone(LP.default_propose(b, [b.text], 0, scheme="v2", strip_parens=False,
                                             lex=voices))

    def test_an_end_word_swap_never_misses_the_printed_end(self):
        # Regression: the v2 end-word swap replaced the last raw run whenever
        # it equalled raw_final_token, even where that run is not the line's
        # last token (`I said ×` ends on the token `×`) or is a fragment of it
        # (`night` in `×night`, `2` in `×2`). It refuses those, as v1 does.
        from quality.loop import swap_end_word
        from quality import corpus_lines as CL
        words = [r["word"] for r in CL.draw_words(5, "reader/printed-end",
                                                  where=lambda w: w.isalpha())]
        a, b, c, d, replacement = words
        for text in (f"{a} {b} ×", f"{a} ×{b}", f"{a} ×2", f"{a} 我"):
            self.assertIsNone(swap_end_word(text, replacement, scheme="v2"), text)
            self.assertIsNone(swap_end_word(text, replacement, scheme="v1"), text)
        self.assertEqual(swap_end_word(" ".join((a, b, c, d)), replacement, scheme="v2"),
                         " ".join((a, b, c, replacement)))
        # Property: every v2 end-word swap rewrites the line's last token and
        # nothing else: the token count never shrinks (a candidate fused onto
        # the token before, `K1×δQ` -> `K1×zqx`, loses a word) and every
        # token before the last reads as it did.
        swapped = 0
        for text in GENERATED[:3000]:
            new = swap_end_word(text, "zqx", scheme="v2")
            if new is None:
                continue
            old_t, new_t = LH.line_tokens(text, True, "v2"), LH.line_tokens(new, True, "v2")
            self.assertEqual(len(new_t), len(old_t), (text, new))
            self.assertEqual(new_t[-1].lower(), "zqx", (text, new))
            self.assertEqual(new_t[:-1], old_t[:-1], (text, new))
            swapped += 1
        self.assertGreater(swapped, 1000)

    def test_an_end_word_swap_never_fuses_or_deletes_a_symbol(self):
        # Regression (verify round 3): the v2 end-word swap -- also the
        # default-slot path of swap_at_slot -- never re-read its splice. Where
        # the last run starts exactly where the token before it ends (after
        # `×`/`÷`, which the token repertoire reads and the run does not), it
        # fused the candidate onto that token; with a fallback lexicon the
        # reviser then judged the fused word.
        from quality import slots as SL
        from quality.loop import swap_at_slot, swap_end_word
        from quality.revise import Reviser
        end = SL.parse_slot("1.end")
        # 2026-12-10: ~~we sing, night, go, dawn, zebra~~ -- drawn vehicles and
        # a drawn candidate; the symbols (÷, ×, δ, the note symbols) and K1/Q
        # are the input.
        we, sing, night, go, dawn, zebra, tonight = _vehicles(7, "symbol-swap")
        for text in (f"{we} {sing}\u00f7\u03b4{night}", "K1\u00d7\u03b4Q",
                     f"{go} \u00d7\u03b4{dawn}"):
            before = LH.line_tokens(text, True, "v2")
            for new in (swap_end_word(text, zebra, scheme="v2"),
                        swap_at_slot(text, end, zebra, scheme="v2")):
                self.assertTrue(new is None or (
                    len(LH.line_tokens(new, True, "v2")) == len(before)
                    and LH.line_tokens(new, True, "v2")[:-1] == before[:-1]), (text, new))
            self.assertIsNone(swap_end_word(text, zebra, scheme="v2"), text)
            self.assertFalse(Reviser(LH.Lexicon(fallback="low"))._anchors_at(text, end, zebra),
                             text)
        # A symbol whose normal form carries a combining mark (U+2ADC and the
        # musical note symbols) is never deleted or fused: the swap keeps it
        # and replaces the word after it, or refuses.
        for sym in ("\u2adc", "\U0001d15e", "\U0001d160", "\U0001d1bb", "\U0001d1c0"):
            for text in (f"{we} {sing}{sym}{tonight}", f"{we} {sing} {sym}{night}"):
                before = LH.line_tokens(text, True, "v2")
                for new in (swap_end_word(text, zebra, scheme="v2"),
                            swap_at_slot(text, end, zebra, scheme="v2")):
                    self.assertTrue(new is None or (
                        sym in new and LH.line_tokens(new, True, "v2") == before[:-1] + [zebra]),
                        (text, new))

    def test_an_end_word_swap_refuses_a_span_holding_a_printed_symbol(self):
        # The swap's own guard, independent of how the reader cuts: a last
        # run whose raw span covers a printed symbol (what the reader gave
        # `we sing 𝅗𝅥night` before its stream kept a symbol's normal-form
        # mark out of the next word: the run `\U0001d165night` at [8, 14),
        # starting ON U+1D15E) is refused, never spliced over the symbol.
        from unittest import mock
        import quality.loop as LP
        # 2026-12-10: ~~we sing ... night, zebra~~ -- drawn vehicles, the
        # recorded spans worked out from their lengths; U+1D15E is the input.
        we, sing, night, zebra = _vehicles(4, "recorded-span")
        text = f"{we} {sing} \U0001d15e{night}"
        at = len(we) + 1 + len(sing) + 1          # the symbol's codepoint
        T = LH.ReaderToken
        w_span, s_span = (0, len(we)), (len(we) + 1, at - 1)
        recorded = LH.ReaderLine(
            text,
            (T(we, (w_span,), False, False), T(sing, (s_span,), False, False),
             T(night, ((at + 1, at + 1 + len(night)),), False, False)),
            (T(we, (w_span,), False, False), T(sing, (s_span,), False, False),
             T("\U0001d165" + night, ((at, at + 1 + len(night)),), False, False)))
        real = LP.reader_line

        def reader(t, strip_parens=True, scheme=None):
            return recorded if t == text else real(t, strip_parens, scheme)
        with mock.patch.object(LP, "reader_line", reader), \
                mock.patch.object(LP, "raw_final_token", lambda t, *a, **k: "\U0001d165" + night):
            self.assertIsNone(LP.swap_end_word(text, zebra, scheme="v2"))

    def test_an_end_word_swap_keeps_a_space_or_mark_nfc_replaces(self):
        # Regression: U+2000/U+2001 (NFC: U+2002/U+2003), U+037E (';') and
        # U+0387 before combining marks mapped the starter to the whole
        # segment, so the last run's first piece began ON the space or the
        # punctuation, and the splice deleted it and fused the candidate onto
        # the word before.
        from quality.loop import swap_end_word
        for text, sep in (("I love\u2001\u0308night", "\u2001"), ("go\u2000\u0301bed", "\u2000"),
                          ("love\u037e\u0301night", "\u037e"), ("love\u0387\u0301night", "\u0387")):
            new = swap_end_word(text, "zqx", scheme="v2")
            self.assertIsNotNone(new, text)
            head = text[:text.index(sep) + 1]
            self.assertTrue(new.startswith(head), (text, new))
            self.assertEqual(LH.line_tokens(new, True, "v2")[:-1],
                             LH.line_tokens(text, True, "v2")[:-1], (text, new))

    def test_a_slot_swap_never_fuses_onto_the_next_token(self):
        # Regression: a token ending in a segment NFC recomposed (`ọ` +
        # U+0301 from `o` U+0323 U+0301) has a piece covering the U+0301 that
        # ends it; the splice deleted it and the candidate fused with `run`,
        # so the grader bound `Zqxrun` and the slot after it vanished.
        from quality import slots as SL
        from quality.loop import swap_at_slot
        from quality.pronunciation import validate_choices

        def declared(text, k, sp):
            # A declared reading makes the k-th token readable, so the grader
            # binds IT (the splice targets the grader-bound occurrence).
            lex = LH.Lexicon(strip_parens=sp, reader_scheme="v2")
            word = LH.line_tokens(text, sp, "v2")[k - 1]
            lex.pronunciations = validate_choices([{
                "line": text, "token": k, "word": word, "phones": ["OW1", "L", "OW0"],
                "basis": "declared", "source": "test"}], lex)
            return lex
        for text, slot, k in (("Olo\u0323\u0301run love", "1.head", 1),
                              ("my do\u0323\u0301run night", "1.T2", 2)):
            for sp in (True, False):
                new = swap_at_slot(text, SL.parse_slot(slot), "zqx", scheme="v2",
                                   strip_parens=sp, lex=declared(text, k, sp))
                if new is not None:
                    before = LH.line_tokens(text, sp, "v2")
                    after = LH.line_tokens(new, sp, "v2")
                    self.assertEqual(len(after), len(before), (text, new))
        self.assertIsNone(swap_at_slot("Olo\u0323\u0301run love", SL.parse_slot("1.head"),
                                       "zqx", scheme="v2",
                                       lex=declared("Olo\u0323\u0301run love", 1, True)))
        self.assertEqual(swap_at_slot("Olo run love", SL.parse_slot("1.head"), "zqx",
                                      scheme="v2", lex=declared("Olo run love", 1, True)),
                         "Zqx run love")


class SlotBinding(unittest.TestCase):
    """Under v2 the reviser's slot splice replaces the GRADER-BOUND occurrence
    (the reader token whose `widx` `slots.resolve` puts on the syllables it
    binds, with the grading lexicon's scheme, aside rule and declared
    readings) or refuses. BB8's slot-match acceptance at 67889851 found the
    v2 splice replacing the literal first/last token while the grader skips
    an unreadable one (a numeral, a dash fragment, an unread word) to the
    nearest readable word. v1 stays the pre-batch body, its refusals included.

    The expected v1 strings are what `quality.loop.swap_at_slot(text, slot,
    word)` returns on the pre-batch tree fce4bf0f."""

    W = "zqx"

    @classmethod
    def setUpClass(cls):
        cls.st = LH.Lexicon(reader_scheme="v2")
        cls.su = LH.Lexicon(reader_scheme="v2", strip_parens=False)
        cls.v1 = LH.Lexicon(reader_scheme="v1")
        cls.v1s = LH.Lexicon(reader_scheme="v1", strip_parens=False)

        from quality import corpus_lines as CL
        cls.slot_words = [r["word"] for r in CL.draw_words(8, "reader/slot-words",
                          where=lambda w: w.isalpha() and len(w) > 1
                          and w in cls.st.entries and w in cls.v1.entries)]
        gap = CL.nonword("reader/slot-contraction")
        cls.contract = gap[0].upper() + "'" + gap[1:]
        cls.unheard = CL.nonword("reader/slot-unheard")

    def numbered_line(self, change=None):
        head, verb, noun, article, close = self.slot_words[:5]
        first = head.title() + "'"
        second = self.unheard[:2] + "ä" + self.unheard[2:]
        words = [first, second, head + "'", verb, article, noun, close + "'",
                 noun + ",", head + "'", self.unheard]
        if change is not None:
            words[change] = self.W.title() if change == 0 else self.W
        return "(1) " + " ".join(words)

    def swap(self, text, slot, lex, **kw):
        from quality import slots as SL
        from quality.loop import swap_at_slot
        kw.setdefault("scheme", LH._scheme_of(lex))
        kw.setdefault("strip_parens", lex.strip_parens)
        return swap_at_slot(text, SL.parse_slot("1." + slot), self.W, lex=lex, **kw)

    @staticmethod
    def bound_span(lex, text, slot):
        """The oracle: the raw span of the token the grader binds, read from
        `slots.resolve`'s own `widx` tags (never by spelling); None if none."""
        from quality import slots as SL
        anchors, _, _ = SL.resolve(lex, text, SL.parse_slot("1." + slot))
        if not anchors:
            return None
        if slot == "end":
            w = {a[-1]["widx"] for a in anchors}
        else:
            w = {s["widx"] for a in anchors for s in a}
        if len(w) != 1:
            return None
        tok = LH.reader_line(text, lex.strip_parens, "v2").tokens[w.pop()]
        return tok.pieces[0][0], tok.pieces[-1][1]

    def edited_span(self, text, new):
        """-> the (a, b) whose replacement by the cased marker rebuilds `new`
        exactly, from every reader token span (asides kept); None if none."""
        from quality.loop import _cased
        hits = [(t.pieces[0][0], t.pieces[-1][1])
                for t in LH.reader_line(text, False, "v2").tokens
                if text[:t.pieces[0][0]] + _cased(t.text, self.W) + text[t.pieces[-1][1]:] == new]
        return hits[0] if len(hits) == 1 else None

    def assertEditsBound(self, text, slot, lex, expected):
        new = self.swap(text, slot, lex)
        self.assertEqual(new, expected, (text, slot, lex.strip_parens))
        if expected is not None:
            self.assertEqual(self.edited_span(text, new), self.bound_span(lex, text, slot),
                             (text, slot))

    def test_a_numeral_head_edits_the_word_the_grader_binds(self):
        from quality import slots as SL
        text = self.numbered_line()
        # Premise: sung, the aside numeral `1` is token 0 and unreadable, so
        # the grader's head is `An'` (token 1); stripped, `An'` is token 0.
        self.assertEqual(SL.resolve(self.su, text, SL.parse_slot("1.head"))[1], self.slot_words[0].title() + "'")
        self.assertEqual(LH.line_tokens(text, False, "v2")[0], "1")
        for lex in (self.su, self.st):
            self.assertEditsBound(text, "head", lex, self.numbered_line(0))
            self.assertEditsBound(text, "headrime", lex, self.numbered_line(0))
            # `drow` is unread, so `endword` binds the last READABLE word.
            self.assertEditsBound(text, "endword", lex, self.numbered_line(8))
        # T<n> keeps its index: T1 sung is the unreadable `1`, refused, never
        # compacted onto `An'`; T2 sung is `An'`.
        self.assertIsNone(self.swap(text, "T1", self.su))
        self.assertEditsBound(text, "T2", self.su, self.numbered_line(0))
        self.assertIsNone(self.swap(text, "T2", self.st))       # `teäke` is unread
        for lex in (self.v1, self.v1s):
            self.assertEqual(self.swap(text, "head", lex), self.numbered_line(0))
            self.assertEqual(self.swap(text, "T2", lex), self.numbered_line(1))
            self.assertEqual(self.swap(text, "endword", lex), self.numbered_line(9))

    def test_a_trailing_margin_numeral(self):
        from quality import slots as SL
        from quality import corpus_lines as CL
        words = [r["word"] for r in CL.draw_words(5, "reader/slot-margin",
                 where=lambda w: w.isalpha() and w in self.st.entries and w != self.W)]
        prefix = "'" + " ".join([words[0].title(), words[1], words[2].title(),
                                  words[3], words[1]]) + " "
        margin = ",              _110"
        text = prefix + words[4] + margin
        expected = prefix + self.W + margin
        self.assertEqual(LH.line_tokens(text, True, "v2")[-1], "110")
        for lex in (self.st, self.su):
            self.assertEqual(SL.resolve(lex, text, SL.parse_slot("1.endword"))[1], words[4])
            self.assertEditsBound(text, "endword", lex,
                                  expected)
            # The DEFAULT end binds ZERO syllables on the numeral (line_anchors
            # names it as a label only), so the swap refuses: a label is not a
            # binding (3PO #519 6163216518). At 67889851 and 61b6618a it
            # replaced the numeral.
            self.assertEqual(SL.resolve(lex, text, 1)[:2], ([], "110"))
            self.assertIsNone(self.swap(text, "end", lex))
        for lex in (self.v1, self.v1s):
            for slot in ("endword", "end"):
                self.assertEqual(self.swap(text, slot, lex),
                                 expected)

    def test_a_dash_fragment_head(self):
        text = "Meinself--und Gott."
        for lex in (self.st, self.su):
            self.assertEditsBound(text, "head", lex, "Meinself--zqx Gott.")
            self.assertIsNone(self.swap(text, "T1", lex))     # `Meinself` unread
            self.assertEditsBound(text, "T2", lex, "Meinself--zqx Gott.")
            self.assertEditsBound(text, "end", lex, "Meinself--und Zqx.")
        for lex in (self.v1, self.v1s):
            self.assertEqual(self.swap(text, "head", lex), "Zqx Gott.")
            self.assertEqual(self.swap(text, "T2", lex), "Meinself--und Zqx.")

    def test_an_aside_line_the_base_refused(self):
        a, b, c, d = self.slot_words[:4]
        aside = f", {self.unheard}, ({b} {c} {d}'d)"
        text = '"' + a.title() + aside
        self.assertEditsBound(text, "endword", self.st, '"Zqx' + aside)
        # Sung, the closing aside is an ad-lib, not the end word (fix-list
        # r16, the owner's decision 5 of 4 Dec): the end word is `forbear`,
        # unread, and gives way to `Abraham` as it does with the aside
        # stripped. ~~sung, the end word slid into the aside: "(the zqx
        # cry'd)"~~
        self.assertEditsBound(text, "endword", self.su, '"Zqx' + aside)
        for lex in (self.st, self.su):
            self.assertIsNone(self.swap(text, "T2", lex))     # `forbear` unread
        for lex in (self.v1, self.v1s):
            for slot in ("endword", "head", "end", "T1"):
                self.assertIsNone(self.swap(text, slot, lex), (slot, lex.strip_parens))

    def test_the_cases_wrong_before_the_batch(self):
        # grader_elsewhere on fce4bf0f and at 67889851 alike.
        a, b, c, d, e = self.slot_words[:5]
        text = f"{self.contract} {a} {b} ({c} {d} {e}),"
        for lex in (self.st, self.su):
            self.assertEditsBound(text, "head", lex, f"{self.contract} zqx {b} ({c} {d} {e}),")
            self.assertIsNone(self.swap(text, "T1", lex))
        tail = self.contract.lower().replace("'", "’")
        text2 = f"({a.title()} {b} {c} {d} {e} {tail},)"
        self.assertEditsBound(text2, "endword", self.su, f"({a.title()} {b} {c} {d} zqx {tail},)")
        self.assertIsNone(self.swap(text2, "endword", self.st))   # no token outside the aside
        for lex in (self.v1, self.v1s):
            for t in (text, text2):
                for slot in ("head", "endword"):
                    self.assertIsNone(self.swap(t, slot, lex), (t, slot))

    def test_a_token_slot_after_a_numeral(self):
        a, b, c = self.slot_words[:3]
        text = f"1 {a} {b} {c}"
        for lex in (self.st, self.su):
            self.assertIsNone(self.swap(text, "T1", lex))
            self.assertEditsBound(text, "T2", lex, f"1 zqx {b} {c}")
            self.assertEditsBound(text, "head", lex, f"1 zqx {b} {c}")
            self.assertEditsBound(text, "T3", lex, f"1 {a} zqx {c}")
        for lex in (self.v1, self.v1s):
            self.assertEqual(self.swap(text, "T1", lex), f"1 zqx {b} {c}")
            self.assertEqual(self.swap(text, "T2", lex), f"1 {a} zqx {c}")

    def test_repeated_words_bind_by_position_not_spelling(self):
        from unittest import mock
        import quality.loop as LP
        from quality import corpus_lines as CL
        def words(n, length):
            return [r["word"] for r in CL.draw_words(n, f"reader/repeats/{length}",
                    where=lambda w: w.isalpha() and len(w) == length and w in self.st.entries)]
        repeated, middle = words(2, 2)
        short, = words(1, 1)
        long_word, = words(1, 6)
        head, = words(1, 4)
        stem = f"{repeated} {middle} {short} {long_word},"
        text = f"{stem} {repeated}"
        adjacent = f"{head}, {head} {middle} {repeated}"
        for slot in ("end", "endword", "T5"):
            new = self.swap(text, slot, self.st)
            self.assertEqual(new, f"{stem} zqx")
            self.assertEqual(self.edited_span(text, new), (16, 18))
        for slot in ("head", "T1"):
            self.assertEqual(self.edited_span(text, self.swap(text, slot, self.st)), (0, 2))
        self.assertEqual(self.edited_span(adjacent, self.swap(adjacent, "T2", self.st)),
                         (6, 10))
        # A grader that bound the FIRST `do` for `endword` is followed to
        # offsets (0, 2): the occurrence is its widx, not the word `do`.
        real = LP._RESOLVE

        def first(lex, line, member, promote=False):
            anchors, label, oov = real(lex, line, member, promote=promote)
            return [[dict(s, widx=0, word=repeated) for s in a] for a in anchors], label, oov
        with mock.patch.object(LP, "_RESOLVE", first):
            self.assertEqual(self.swap(text, "endword", self.st), f"zqx {middle} {short} {long_word}, {repeated}")
            self.assertIsNone(self.swap(text, "T5", self.st))     # T5 keeps index 4
            self.assertIsNone(self.swap(text, "end", self.st))    # endpoint is not the last token
        # NEGATIVE CONTROL: this oracle catches an edit of the wrong
        # occurrence although its spelling matches the bound word.
        wrong = f"zqx {middle} {short} {long_word}, {repeated}"
        self.assertEqual(text[0:2], text[16:18])
        self.assertNotEqual(self.edited_span(text, wrong), self.bound_span(self.st, text, "endword"))

    def test_aside_modes_normalisation_and_enclitic_pieces(self):
        from quality.pronunciation import validate_choices
        a, b, c, d = self.slot_words[:4]
        text = f"({a}) {b} {c} {d}"
        self.assertEditsBound(text, "T2", self.su, f"({a}) zqx {c} {d}")
        self.assertEditsBound(text, "T2", self.st, f"({a}) {b} zqx {d}")
        self.assertEditsBound(text, "head", self.su, f"(zqx) {b} {c} {d}")
        self.assertEditsBound(text, "head", self.st, f"({a}) zqx {c} {d}")
        # A spaced enclitic is one token in two disjoint pieces; the splice
        # covers both and the gap between them.
        text = f"There 's {c} {d}"
        self.assertEqual(LH.reader_line(text).tokens[0].pieces, ((0, 5), (6, 8)))
        self.assertEditsBound(text, "head", self.st, f"Zqx {c} {d}")
        self.assertEditsBound(text, "T2", self.st, f"There 's zqx {d}")
        # Offsets are codepoints of the ORIGINAL (non-NFC) line: `cafe` +
        # U+0301 is one token over [0, 5). The plain lexicon reads it through
        # its plain spelling (the marked-letter fold, 2026-11-27; until then
        # it was unread and the head bound `night`), so the head binds
        # `café` with or without a declared reading.
        text = f"café {b} {c} {d}"
        self.assertEditsBound(text, "head", self.st, f"zqx {b} {c} {d}")
        lex = copy.copy(self.st)
        lex.pronunciations = validate_choices([{
            "line": text, "token": 1, "word": "café", "phones": ["K", "AE0", "F", "EY1"],
            "basis": "declared", "source": "test"}], lex)
        self.assertEditsBound(text, "head", lex, f"zqx {b} {c} {d}")
        self.assertEditsBound(text, "T1", lex, f"zqx {b} {c} {d}")
        self.assertEditsBound(text, "T1", self.st, f"zqx {b} {c} {d}")

    def test_the_revisers_own_lexicon_decides_the_occurrence(self):
        # A declared occurrence reading makes `O'er` readable for THIS
        # reviser; a generic lexicon would bind `the`. The reviser's splice
        # (`_splice`/`_anchors_at`) follows its own grading lexicon.
        from quality import slots as SL
        from quality.pronunciation import validate_choices
        from quality.revise import Reviser
        a, b, c, d, e = self.slot_words[:5]
        text = f"{self.contract} {a} {b} ({c} {d} {e}),"
        lex = copy.copy(self.st)
        lex.pronunciations = validate_choices([{
            "line": text, "token": 1, "word": self.contract, "phones": ["AO1", "R"],
            "basis": "declared", "source": "test"}], lex)
        head = SL.parse_slot("1.head")
        self.assertEqual(Reviser(lex)._splice(text, head, "zqx"), f"Zqx {a} {b} ({c} {d} {e}),")
        self.assertEqual(Reviser(self.st)._splice(text, head, "zqx"), f"{self.contract} zqx {b} ({c} {d} {e}),")
        self.assertEqual(Reviser(self.st)._splice("Meinself--und Gott.", head, "zqx"),
                         "Meinself--zqx Gott.")
        self.assertTrue(Reviser(self.st)._anchors_at("Meinself--und Gott.", head, "night"))
        # Under v1 the same declared lexicon changes nothing: the pre-batch body.
        v1 = copy.copy(self.v1)
        v1.pronunciations = []
        self.assertIsNone(Reviser(v1)._splice(text, head, "zqx"))

    def test_empty_unread_and_unplaceable_bindings_refuse(self):
        from unittest import mock
        import quality.loop as LP
        from quality import slots as SL
        a, b, c = self.slot_words[:3]
        for text in ("", "zzqx qqzx"):
            for slot in ("head", "headrime", "endword", "T1"):
                self.assertIsNone(self.swap(text, slot, self.st), (text, slot))
        self.assertIsNone(self.swap(f"zzqx {a}", "line", self.st))   # no whole-line move
        real = LP._RESOLVE
        text = f"{a} {b} {c}"

        def rig(kind):
            def resolve(lex, line, member, promote=False):
                anchors, label, oov = real(lex, line, member, promote=promote)
                if kind == "two_words":
                    return anchors + [[dict(s, widx=s["widx"] + 1) for s in anchors[0]]], label, oov
                if kind == "untagged":
                    return [[{k: v for k, v in s.items() if k != "widx"} for s in a] for a in anchors], label, oov
                if kind == "respelled":
                    return [[dict(s, word="xx") for s in a] for a in anchors], label, oov
                if kind == "out_of_range":
                    return [[dict(s, widx=9) for s in a] for a in anchors], label, oov
                raise SL.SlotUnsupported("rigged")
            return resolve
        for kind in ("two_words", "untagged", "respelled", "out_of_range", "unsupported"):
            with mock.patch.object(LP, "_RESOLVE", rig(kind)):
                for slot in ("head", "endword", "T2", "end"):
                    self.assertIsNone(self.swap(text, slot, self.st), (kind, slot))
        self.assertEqual(self.swap(text, "head", self.st), f"zqx {b} {c}")

    def test_the_default_end_checks_its_endpoint_occurrence(self):
        from unittest import mock
        import quality.loop as LP
        from quality import slots as SL
        from quality.loop import swap_at_slot, swap_end_word
        from quality.fixtures import drawn_blueprints as DB
        stem = " ".join(DB.meter_words(4, "1", "reader/endpoint/stem"))
        preceding = stem.split()[-1]
        text = stem + " it"
        anchors, _, _ = SL.resolve(self.st, text, 1)
        # Premise: the anchors start in earlier words (`it` is weak), so the
        # one-token rule of the other slots would refuse; the endpoint is `it`.
        self.assertGreater(len({s["widx"] for a in anchors for s in a}), 1)
        self.assertEqual({a[-1]["widx"] for a in anchors}, {4})
        self.assertEqual(swap_end_word(text, "zqx", lex=self.st), stem + " zqx")
        self.assertEqual(self.swap(text, "end", self.st), stem + " zqx")
        real = LP._RESOLVE

        def ends_early(lex, line, member, promote=False):
            anchors, label, oov = real(lex, line, member, promote=promote)
            return [[dict(s, widx=3, word=preceding) for s in a] for a in anchors], label, oov
        with mock.patch.object(LP, "_RESOLVE", ends_early):
            self.assertIsNone(swap_end_word(text, "zqx", lex=self.st))
            self.assertIsNone(swap_at_slot(text, SL.parse_slot("1.end"), "zqx", lex=self.st))
            # without the grading lexicon the protections alone run, as before
            self.assertEqual(swap_end_word(text, "zqx", scheme="v2"), stem + " zqx")
            # and v1 never reads it
            self.assertEqual(swap_end_word(text, "zqx", lex=self.v1), stem + " zqx")

        def unbound(lex, line, member, promote=False):
            return [], preceding, []
        with mock.patch.object(LP, "_RESOLVE", unbound):
            self.assertIsNone(swap_end_word(text, "zqx", lex=self.st))

        def unbound_named(lex, line, member, promote=False):
            # zero syllables, the endpoint label naming the replaced token
            return [], "it", []
        with mock.patch.object(LP, "_RESOLVE", unbound_named):
            self.assertIsNone(swap_end_word(text, "zqx", lex=self.st))
        # The default slot delegates to swap_end_word, carrying the lexicon.
        seen = []
        real_end = LP.swap_end_word

        def rec(t, w, scheme=None, lex=None):
            seen.append((scheme, lex))
            return real_end(t, w, scheme=scheme, lex=lex)
        with mock.patch.object(LP, "swap_end_word", rec):
            swap_at_slot(text, SL.parse_slot("1.end"), "zqx", lex=self.su)
            swap_at_slot(text, 1, "zqx", scheme="v1")
        self.assertEqual(seen, [("v2", self.su), ("v1", None)])

    def test_a_default_end_binding_zero_syllables_refuses(self):
        # 3PO #519 6163216518: where the grader binds ZERO syllables on the
        # line's end (an unread word, a numeral, a hyphenated word with no
        # whole reading) the default-end splice refuses on every production
        # path; readable ends, multi-word anchors included, splice as before.
        from types import SimpleNamespace
        from quality import slots as SL
        from quality.loop import default_propose, default_propose_group, swap_end_word
        from quality.revise import Reviser
        a, b, c, d = self.slot_words[:4]
        stem = f"{a} {b} {c}"
        unbound = (f"{stem} {self.unheard}", f"{stem} Exmoor", f"{stem} 45",
                   f"{stem} a-heavèn", f"{stem} {d}-{self.unheard}")
        readable = ((f"{stem} it", f"{stem} zqx"),
                    (f"{a} {b} {c}, {a}", f"{a} {b} {c}, zqx"),
                    (f"{stem} {d}", f"{stem} zqx"),
                    (f"(1) {a}' {b} {c} {d}", f"(1) {a}' {b} {c} zqx"))
        for lex in (self.st, self.su):
            for text in unbound:
                anchors, label, _ = SL.resolve(lex, text, 1)
                self.assertEqual(anchors, [], text)       # premise: zero bound
                self.assertEqual(label, LH.reader_line(text, lex.strip_parens, "v2").tokens[-1].text)
                self.assertIsNone(swap_end_word(text, "zqx", lex=lex), text)
                self.assertIsNone(self.swap(text, "end", lex), text)
                b = SimpleNamespace(text=text, slot=None, line_no=1, candidates=["zqx"])
                self.assertIsNone(default_propose(b, [text], 0, scheme="v2",
                                                  strip_parens=lex.strip_parens, lex=lex), text)
                g = SimpleNamespace(members=(1, 2),
                                    proposal_for={1: (readable[2][0], "zqx", None),
                                                  2: (text, "zqx", None)}.get)
                self.assertIsNone(default_propose_group(g, scheme="v2",
                                                        strip_parens=lex.strip_parens, lex=lex))
                self.assertIsNone(Reviser(lex)._splice(text, 1, "zqx"), text)
            for text, want in readable:
                self.assertTrue(SL.resolve(lex, text, 1)[0], text)
                self.assertEqual(swap_end_word(text, "zqx", lex=lex), want)
                self.assertEqual(self.swap(text, "end", lex), want)
                self.assertEqual(Reviser(lex)._splice(text, 1, "zqx"), want)
                self.assertEqual(self.edited_span(text, want), self.bound_span(lex, text, "end"))
        # v1 keeps the pre-batch splice (its unread end words included).
        self.assertEqual(swap_end_word(unbound[0], "zqx", lex=self.v1), f"{stem} zqx")
        self.assertEqual(swap_end_word(unbound[0], "zqx", scheme="v1"), f"{stem} zqx")

    def _declared_on(self, lex, text, token, word):
        from quality.pronunciation import validate_choices
        out = copy.copy(lex)
        out.pronunciations = validate_choices([{
            "line": text, "token": token, "word": word, "phones": ["L", "AH1", "V"],
            "basis": "declared", "source": "test"}], out)
        return out

    def test_a_span_holding_more_than_word_material_refuses(self):
        # `_only_word_material`, pinned (BB8 #527 6164278661: no test caught
        # its removal). A token can hold a printed symbol the token
        # repertoire reads (`love×you`, `lo÷ve`) or one whose normal form is
        # a symbol (U+1FEF GREEK VARIA folds to U+0060, U+1FFD GREEK OXIA to
        # U+00B4). Unread, the grader binds nothing there; with a declared
        # reading it binds that token, and replacing its raw span would
        # delete the symbol (`love×you more` -> `zqx more`). Every path
        # refuses; the same lines without the symbol splice.
        from quality import slots as SL
        from quality.loop import swap_end_word
        from quality.revise import Reviser
        a, b, c, d, e = self.slot_words[:5]
        stem = f"{a} {b} {c} {d}"
        from quality import corpus_lines as CL
        accented = CL.draw_words(1, "reader/slot-accent", where=lambda w:
                                 w.isascii() and w.isalpha() and w in self.st.entries
                                 and any(c in "aeiou" for c in w[1:-1]))[0]["word"]
        mark_at = next(i + 1 for i, c in enumerate(accented) if i and c in "aeiou")
        marked = accented[:mark_at] + "\u0301" + accented[mark_at:]
        broken = e[:1] + "\u1fef" + e[1:]
        cases = ((f"{a}×{b} {c}", 1, "head", f"zqx {c}"),
                 (f"{a}×{b} {c}", 1, "T1", f"zqx {c}"),
                 (f"{c} {a}×{b}", 2, "endword", f"{c} zqx"),
                 (f"{a} {b} {c} {d[:1]}÷{d[1:]}", 4, "T4", f"{a} {b} {c} zqx"),
                 (f"{stem} {broken}", 5, "endword", f"{stem} zqx"))
        for lex0 in (self.st, self.su):
            for text, token, slot, deleted in cases:
                tok = LH.reader_line(text, lex0.strip_parens, "v2").tokens[token - 1]
                lex = self._declared_on(lex0, text, token, tok.text)
                with self.subTest(text=text, slot=slot, sung=not lex0.strip_parens):
                    # premise: the grader binds exactly that token, whose raw
                    # span holds the symbol
                    self.assertEqual(self.bound_span(lex, text, slot),
                                     (tok.pieces[0][0], tok.pieces[-1][1]))
                    self.assertTrue(any(unicodedata.category(c)[0] == "S"
                                        for c in text[tok.pieces[0][0]:tok.pieces[-1][1]]))
                    self.assertIsNone(self.swap(text, slot, lex))
                    self.assertIsNone(Reviser(lex)._splice(text, SL.parse_slot("1." + slot), "zqx"))
            # The default end: the run is the token's whole span, symbol
            # included.
            for text in (f"{stem} {broken}", f"{stem} {e}\u1ffd"):
                tok = LH.reader_line(text, lex0.strip_parens, "v2").tokens[-1]
                lex = self._declared_on(lex0, text, 5, tok.text)
                with self.subTest(text=text, slot="end", sung=not lex0.strip_parens):
                    self.assertTrue(SL.resolve(lex, text, 1)[0])          # bound
                    self.assertIsNone(swap_end_word(text, "zqx", lex=lex))
                    self.assertIsNone(self.swap(text, "end", lex))
                    self.assertIsNone(Reviser(lex)._splice(text, 1, "zqx"))
            # Controls: word material alone (marks, apostrophes, U+00AD) splices.
            for text, slot, want in ((f"{a} {b} {c}", "head", f"zqx {b} {c}"),
                                     (f"{stem} {e}", "end", f"{stem} zqx"),
                                     (f"{stem} {marked}", "endword", f"{stem} zqx")):
                tok = LH.reader_line(text, lex0.strip_parens, "v2").tokens[-1 if slot != "head" else 0]
                idx = len(LH.reader_line(text, lex0.strip_parens, "v2").tokens) if slot != "head" else 1
                lex = self._declared_on(lex0, text, idx, tok.text)
                self.assertEqual(self.swap(text, slot, lex), want, text)

    def test_the_default_end_endpoint_must_be_the_replaced_pieces(self):
        # The endpoint-pieces check of `_end_occurrence_bound` (default end),
        # pinned. The grader's endpoint must be the token the swap replaces,
        # by raw pieces as well as position and spelling: `do me a favour,
        # do` has two `do`, and a token re-read from a respaced copy of the
        # line names the same index and spelling at other offsets. Removing
        # the check makes both agree (the anchors end on the last token's
        # `widx` with its spelling). On the measured 3,990-line population no
        # production splice reaches this check with a mismatch (the asides-
        # kept cut and the lexicon's cut differ at the end on 264 line-modes,
        # and an earlier guard refuses each), so it is defence in depth: the
        # helper is called directly.
        from quality.loop import _end_occurrence_bound
        from quality import corpus_lines as CL
        a, b, c, d = self.slot_words[:4]
        twin = CL.draw_words(1, "reader/same-width", where=lambda w: w != a and
                             w.isalpha() and len(w) == len(a) and w in self.st.entries,
                             min_files=1)[0]["word"]
        stem = f"{a} {b} {c} {d},"
        for lex in (self.st, self.su):
            text = f"{stem} {a}"
            toks = LH.reader_line(text, lex.strip_parens, "v2").tokens
            self.assertTrue(_end_occurrence_bound(lex, text, toks[-1]))
            self.assertEqual(toks[0].text, toks[-1].text)               # premise
            self.assertFalse(_end_occurrence_bound(lex, text, toks[0]))
            shifted = LH.reader_line(f"{stem}  {a}", lex.strip_parens, "v2").tokens[-1]
            self.assertEqual((shifted.text, len(toks)), (toks[-1].text, 5))
            self.assertNotEqual(shifted.pieces, toks[-1].pieces)
            self.assertFalse(_end_occurrence_bound(lex, text, shifted))
            other = LH.reader_line(f"{stem} {twin}", lex.strip_parens, "v2").tokens[-1]
            self.assertEqual(other.pieces, toks[-1].pieces)               # same span, other word
            self.assertFalse(_end_occurrence_bound(lex, text, other))

    def test_the_direct_helper_line_and_group_paths(self):
        from types import SimpleNamespace
        from quality import slots as SL
        from quality.loop import (default_propose, default_propose_group, swap_at_slot)
        text = self.numbered_line()
        head = SL.parse_slot("1.head")
        # Direct helper: no grading lexicon, no known binding -> refuse
        # (the pre-repair v2 splice edited `1` here).
        self.assertIsNone(swap_at_slot(text, head, "zqx", scheme="v2", strip_parens=False))
        self.assertIsNone(swap_at_slot(text, head, "zqx", scheme="v2"))
        # Conflicting coordinates refuse rather than pick one.
        self.assertIsNone(swap_at_slot(text, head, "zqx", scheme="v1", lex=self.su))
        self.assertIsNone(swap_at_slot(text, head, "zqx", strip_parens=True, lex=self.su))
        self.assertEqual(swap_at_slot(text, head, "zqx", lex=self.su),
                         self.numbered_line(0))
        # Line stub.
        b = SimpleNamespace(text=text, slot=head, line_no=1, candidates=["zqx"])
        self.assertEqual(default_propose(b, [text], 0, scheme="v2", strip_parens=False, lex=self.su),
                         self.numbered_line(0))
        self.assertIsNone(default_propose(b, [text], 0, scheme="v2", strip_parens=False))
        # Group stub: every member at its own binding, or None.
        a, b, c = self.slot_words[:3]
        props = {1: (text, "zqx", head), 2: ("Meinself--und Gott.", "zqx", head),
                 3: (f"1 {a} {b} {c}", "zqx", SL.parse_slot("1.T2"))}
        g = SimpleNamespace(members=(1, 2, 3), proposal_for=props.get)
        self.assertEqual(default_propose_group(g, scheme="v2", strip_parens=False, lex=self.su),
                         (self.numbered_line(0),
                          "Meinself--zqx Gott.", f"1 zqx {b} {c}"))
        self.assertIsNone(default_propose_group(g, scheme="v2", strip_parens=False))
        props[3] = (f"1 {a} {b} {c}", "zqx", SL.parse_slot("1.T1"))
        self.assertIsNone(default_propose_group(g, scheme="v2", strip_parens=False, lex=self.su))

    def test_v1_is_unchanged_whatever_lexicon_is_passed(self):
        from quality import slots as SL
        from quality.loop import swap_at_slot
        a, b, c, d = self.slot_words[:4]
        for text, slot, want in ((f"({a}) {b} {c}", "head", None),
                                 ("Meinself--und Gott.", "head", "Zqx Gott."),
                                 (f"1 {a} {b} {c}", "T1", f"1 zqx {b} {c}"),
                                 (f"{a}, {a} {b} {c}", "T2", f"{a}, zqx {b} {c}"),
                                 (f"There 's {b} {c}", "head", None),
                                 (f"{a} {b} ({a} {b}) {c} {d}", "T3", None)):
            s = SL.parse_slot("1." + slot)
            for lex in (self.v1, self.v1s, None):
                for sp in (True, False):
                    self.assertEqual(swap_at_slot(text, s, "zqx", scheme="v1", strip_parens=sp, lex=lex),
                                     want, (text, slot, sp))

    def test_every_v2_edit_lands_on_the_bound_token(self):
        from quality import slots as SL
        # Property over corpus lines (numerals, dashes, asides and unread
        # words included), both aside rules: an edit replaces exactly the
        # token the grader binds; where the grader binds none, it refuses.
        lines = []
        for p in sorted((ROOT / "corpus" / "song").glob("eng_*.txt"))[::7]:
            lines += [ln for ln in LH.load_lyric_lines(str(p))][:120]
        edits = refusals = moved = end_edits = end_unbound = 0
        for text in lines[:1200]:
            for lex in (self.st, self.su):
                toks = LH.reader_line(text, lex.strip_parens, "v2").tokens
                for slot in ("end", "head", "headrime", "endword", "T1", "T2", "T3"):
                    new = self.swap(text, slot, lex)
                    want = self.bound_span(lex, text, slot)
                    if slot == "end" and not SL.resolve(lex, text, 1)[0]:
                        # the default end binds ZERO syllables: it must refuse
                        end_unbound += 1
                        self.assertIsNone(new, (text, lex.strip_parens))
                    if new is None:
                        refusals += 1
                        continue
                    self.assertIsNotNone(want, (text, slot, lex.strip_parens, new))
                    self.assertEqual(self.edited_span(text, new), want, (text, slot, new))
                    edits += 1
                    if slot == "end":
                        end_edits += 1
                        continue
                    lit = toks[0] if slot.startswith("head") else toks[-1] if slot == "endword" else None
                    if lit is not None and (lit.pieces[0][0], lit.pieces[-1][1]) != want:
                        moved += 1
        self.assertGreater(edits, 3000)
        self.assertGreater(refusals, 100)
        self.assertGreater(moved, 10)     # the literal token is not the bound one
        self.assertGreater(end_edits, 1000)   # readable default ends still splice
        self.assertGreater(end_unbound, 10)   # and the unbound ones were exercised


class Declarations(unittest.TestCase):
    """8. A declared reading binds any token, numeral and joined alike."""

    def test_a_declared_reading_binds_every_kind_of_token(self):
        from quality.pronunciation import validate_choices
        import quality.fit as FT
        from quality.phonology.eng import English
        base = LH.Lexicon()
        checked = numerals = 0
        for text in GENERATED[:500]:
            if len(text) > 4000 or any(c in text for c in "\r\n") or not text.strip():
                continue
            rl = LH.reader_line(text)
            # A line whose last letter run is not its last token (a final
            # `×`, which the token repertoire reads and no letter run does)
            # is refused by line_anchors whatever is declared, as before the
            # batch.
            if (not rl.tokens or LH.printed_endpoint(rl) is not None
                    or LH.raw_final_token(text) != rl.tokens[-1].text):
                continue
            k = len(rl.tokens)
            row = {"line": text, "token": k, "word": rl.tokens[-1].text,
                   "phones": ["N", "AY1", "N"], "basis": "declared", "source": "test"}
            lex = copy.copy(base)
            lex.pronunciations = validate_choices([row], lex)
            anchors, _, _ = LH.line_anchors(lex, text)
            self.assertTrue(anchors, text)
            self.assertEqual(anchors[0][-1]["nucleus"], "AY", text)
            rec = LH.line_readability(lex, text)
            self.assertTrue(rec["readable"], text)
            self.assertEqual(rec["numeral_tokens"],
                             [t.text for t in rl.tokens[:-1] if t.numeral], text)
            # The declaration reads the token whole: none of its pieces is an
            # unread piece of the end word.
            self.assertEqual(rec["final_unread_pieces"], [], text)
            lu = FT.read_line(text, English(lexicon=lex))
            self.assertNotIn(rl.tokens[-1].text,
                             [r.token for r in lu.refused if r.cause == "NUMERAL"], text)
            numerals += rl.tokens[-1].numeral
            checked += 1
        self.assertGreater(checked, 50)
        self.assertGreater(numerals, 5)

    def test_the_grid_endpoint_binds_through_the_reader(self):
        # `rime_cmudict.end_occurrence` (the reviser's song-function key)
        # binds a declared reading exactly when the line's last physical run
        # is its last sung token, and then keys the declared phones; any other
        # endpoint stays unbound and keys the run's reader spelling.
        import quality.grid as G
        from quality.pronunciation import validate_choices
        base = LH.Lexicon()
        bound = unbound = refused = 0
        for text in GENERATED + RC.V2_REGRESSIONS:
            if len(text) > 4000 or any(c in text for c in "\r\n") or not text.strip():
                continue
            rl = LH.reader_line(text)
            runs = LH.reader_line(text, False).runs
            if not rl.tokens or not runs:
                continue
            last, tok = runs[-1], rl.tokens[-1]
            row = {"line": text, "token": len(rl.tokens), "word": tok.text,
                   "phones": ["N", "AY1", "N"], "basis": "declared", "source": "test"}
            lex = copy.copy(base)
            lex.pronunciations = validate_choices([row], lex)
            word, token, key = G.rime_cmudict(lex).end_occurrence(text)
            self.assertEqual(word, G.normalise_line(last.text), text)
            if last.pieces == tok.pieces and last.text == tok.text:
                self.assertEqual((token, key), (len(rl.tokens), "AY N"), text)
                bound += 1
            elif tok.pieces[-1][1] > last.pieces[0][0]:
                # The last sung token overlaps the run without being it, or
                # ends after it: no readable end word, so no key.
                self.assertEqual((token, key), (None, None), text)
                refused += 1
            else:
                self.assertIsNone(token, text)
                self.assertEqual(key, G.rime_cmudict(base)(word), text)
                unbound += 1
        self.assertGreater(bound, 500)
        self.assertGreater(unbound, 20)
        self.assertGreater(refused, 20)
        # Regressions: no fragment of a token is ever the end word, and an
        # undeclared numeral endpoint keys nothing.
        rk = G.rime_cmudict(base)
        # A run that is a fragment of the last token, carries a mark NFC
        # cannot compose, or ends before the last token keys nothing (the
        # stream and line_anchors refuse those ends), and _qafiya_parts
        # refuses them too.
        # 2026-12-10: ~~love, night, I said~~ -- drawn vehicles; U+00D7 and
        # U+0333 are the input.
        v = _vehicles(4, "grid-fragments")
        for text in (f"{v[0]} \u00d7{v[1]}", f"{v[0]} {v[1]}\u0333",
                     f"{v[2].capitalize()} {v[3]} \u00d7"):
            self.assertIsNone(rk.end_occurrence(text)[2], text)
            self.assertEqual(LH.line_anchors(base, text)[0], [], text)
            self.assertTrue(LH._qafiya_parts(base, text)["unreadable"], text)
        from quality import corpus_lines as CL
        prefix = [r["word"] for r in CL.draw_words(3, "reader/grid-prefix",
                  where=lambda w: w.isalpha() and w in base.entries)]
        end = CL.draw_words(1, "reader/grid-rime", where=lambda w:
            w.isalpha() and base.entries.get(w, [()])[0][-2:] == ["AY1", "ER0"])[0]["word"]
        first, second, third = prefix
        line = " ".join(prefix + [end])
        self.assertEqual(rk.end_occurrence(line)[1:], (4, "AY ER"))
        self.assertFalse(LH._qafiya_parts(base, line)["unreadable"])
        self.assertEqual(rk.end_occurrence(f"{first} {second} 4‑ever"), ("4-ever", 3, None))
        self.assertEqual(rk.end_occurrence(f"{first} co\u00adoperate")[:2], ("cooperate", 2))
        self.assertEqual(rk.end_occurrence(f"{first} {second} {third} to‑night"),
                         rk.end_occurrence(f"{first} {second} {third} to-night"))

    def test_the_grid_refuses_a_numeral_end_and_binds_after_a_dash_run(self):
        # 8c. `rime_cmudict.end_occurrence`: an undeclared numeral end token
        # is located (its word and token) and keys nothing; a writer's
        # declared reading of the end token after an ASCII dash run binds that
        # token at its v2 position and keys the declared phones -- the v1
        # position never validates.
        import quality.grid as G
        from quality.pronunciation import validate_choices
        base = LH.Lexicon()
        rk = G.rime_cmudict(base)
        # 2026-12-10: ~~the year, heart., we sing~~ -- drawn vehicles before
        # the numerals 1999, 10 and ½ (the input). The declared-1999 fixture
        # below keeps "the year": its line is the declaration's own record.
        v = _vehicles(5, "numeral-ends")
        for text, word, token in ((f"{v[0]} {v[1]} 1999", "1999", 3),
                                  (f"{v[2]}.    10", "10", 2), (f"{v[3]} {v[4]} ½", "½", 3)):
            self.assertEqual(rk.end_occurrence(text), (word, token, None), text)
        lawdy = "U--h, u--h, Lawdy"
        self.assertEqual(LH.line_tokens(lawdy), ["U", "h", "u", "h", "Lawdy"])
        row = {"line": lawdy, "token": 5, "word": "Lawdy", "phones": ["L", "AO1", "D", "IY0"],
               "basis": "declared", "source": "the singer"}
        lex = copy.copy(base)
        lex.pronunciations = validate_choices([row], lex)
        self.assertEqual(G.rime_cmudict(lex).end_occurrence(lawdy), ("lawdy", 5, "AO D IY"))
        with self.assertRaisesRegex(ValueError, "token 3 there is 'u'"):
            validate_choices([dict(row, token=3)], base)
        # A declared numeral end binds the same way.
        year = {"line": "the year 1999", "token": 3, "word": "1999", "basis": "declared",
                "phones": ["N", "AY1", "N", "T", "IY1", "N", "N", "AY1", "N", "T", "IY0"],
                "source": "the singer"}
        lex = copy.copy(base)
        lex.pronunciations = validate_choices([year], lex)
        self.assertEqual(G.rime_cmudict(lex).end_occurrence("the year 1999"),
                         ("1999", 3, "AY N T IY"))

    def test_a_declaration_never_changes_the_token_cut(self):
        # 8e. The same `--voices` line read with and without a pronunciation
        # declaration is cut into the same tokens on every surface the grader
        # reads it through: a declaration narrows one token's reading, never
        # the coordinate it is bound in.
        import quality.fit as FT
        import quality.relations as RL
        from quality.phonology.eng import English
        from quality.pronunciation import validate_choices
        from quality.revise import relation_phonology_for   # what Reviser reads
        plain = LH.Lexicon(strip_parens=False)

        def cut(lex, text):
            eng = English(lexicon=lex)
            words = LH.line_tokens(text, lex.strip_parens, LH._scheme_of(lex))
            # The declared token gains syllables (that is the point of it);
            # every syllable still sits on its own token of the same cut.
            for s in LH.word_syllable_map(lex, text):
                self.assertEqual(words[s["widx"]], s["word"], text)
            return {"line_tokens": words,
                    "transcribe": lex.for_line(text).transcribe(text)[1],
                    "anchor_end": LH.line_anchors(lex, text)[1],
                    "stream": list(RL.build_stream([text], eng).lexical_tokens[0]),
                    "fit": list(FT.read_line(text, phon=eng, strip_parens=False).tokens),
                    "relations": relation_phonology_for(lex).tokens_for_line(text)}
        checked = 0
        # 2026-12-10: ~~I love you (yeah, 4ever--more), we go (oh) 's the night
        # (U--h)~~ -- drawn vehicles; the parentheses, 4ever, the dash runs,
        # 's and U--h are the input.
        v = _vehicles(9, "declared-cut")
        for text in [t for t in GENERATED if "(" in t][:150] + [
                f"{v[0].capitalize()} {v[1]} {v[2]} ({v[3]}, 4ever--{v[4]})",
                f"{v[5]} {v[6]} ({v[7]}) 's {v[8]} {v[4]} (U--h)"]:
            if len(text) > 4000 or any(c in text for c in "\r\n") or not text.strip():
                continue
            toks = LH.line_tokens(text, False)
            if not toks:
                continue
            want = cut(plain, text)
            for k in sorted({0, len(toks) // 2, len(toks) - 1}):
                row = {"line": text, "token": k + 1, "word": toks[k], "basis": "declared",
                       "phones": ["N", "AY1", "N"], "source": "test"}
                lex = copy.copy(plain)
                lex.pronunciations = validate_choices([row], plain)
                self.assertEqual(cut(lex, text), want, (text, k))
                checked += 1
        self.assertGreater(checked, 200)

    def test_an_undeclared_numeral_is_refused_on_every_surface(self):
        import quality.fit as FT
        import quality.relations as RL
        from quality.phonology.eng import English
        # 2026-12-10: ~~we sing~~ -- drawn vehicles before the numeral 4ever.
        a, b = _vehicles(2, "numeral-refused")
        text = f"{a} {b} 4ever"
        lu = FT.read_line(text)
        self.assertEqual([(r.token, r.cause) for r in lu.refused], [("4ever", "NUMERAL")])
        self.assertEqual(LH.line_readability(LH.Lexicon(), text)["final_unreadable_cause"], "numeral")
        st = RL.build_stream([text], English())
        self.assertIn((0, 2, "4ever"), st.unreadable)
        # A numeral end run that is not one whole English token (`×2` is the
        # token, `2` the run) is a numeral refusal too, never a G2P gap.
        for line in ("x \u00d72", "go \u043a\u043e\u04425"):
            rec = LH.line_readability(LH.Lexicon(), line)
            self.assertEqual(rec["final_unreadable_cause"], "numeral", line)
            self.assertNotIn("G2P", rec["reason"], line)
            causes = {r.cause for r in FT.read_line(line).refused}
            self.assertEqual(causes, {"NUMERAL"}, line)


class LexiconCut(unittest.TestCase):
    """8b. A consumer handed a lexicon cuts lines under that lexicon's scheme,
    not this process's (amendment B)."""

    def test_consumers_cut_under_the_lexicons_scheme(self):
        import quality.loop as LP
        from quality.revise import Reviser
        lines = GENERATED[:500] + RC.REGRESSIONS
        moved = 0
        for process, own in (("v2", "v1"), ("v1", "v2")):
            for sp in (True, False):
                lex = LH.Lexicon(reader_scheme=own, strip_parens=sp)
                rv = Reviser(lex=lex)
                # Under v1 the loop's cut is the pre-batch call verbatim
                # (default strip_parens), whatever the lexicon declares (D1).
                loop_sp = True if own == "v1" else sp
                with LH.reader_scheme_scope(process):
                    self.assertEqual(LP._lex_cut(rv), (loop_sp, own))
                    for text in lines:
                        want_end = LH.raw_final_token(text, sp, own)
                        moved += want_end != LH.raw_final_token(text, sp, process)
                        # `_qafiya_parts` names the end word it judged.
                        self.assertEqual(LH._qafiya_parts(lex, text).get("endword"),
                                         want_end, (process, own, text))
                        # The loop's end word and end-token index (tier 2).
                        self.assertEqual(LH.raw_final_token(text, *LP._lex_cut(rv)),
                                         LH.raw_final_token(text, loop_sp, own),
                                         (process, own, text))
                        if own == "v2":
                            self.assertEqual(LH.line_tokens(text, *LP._lex_cut(rv)),
                                             lex.transcribe(text)[1], (process, own, text))
                        else:
                            self.assertEqual(LH.line_tokens(text, *LP._lex_cut(rv)),
                                             LH._line_tokens_v1(text), (process, own, text))
        self.assertGreater(moved, 50)

    def test_a_v1_voices_tier2_cut_is_the_pre_batch_one(self):
        # Regression: `_lex_cut` passed a `--voices` lexicon's strip_parens
        # into the v1 cut, so a v1 replay's tier-2 pivot end word and anchor
        # end-token index read the aside the pre-batch harness stripped, and
        # asked a different group question than the one recorded. The
        # expected values are the pre-batch export's (fce4bf0f) own output.
        import quality.loop as LP
        from quality.revise import Reviser
        from quality import corpus_lines as CL
        from quality.fixtures import drawn_blueprints as DB
        web = DB.mandate_web()
        end, aside, second, third = (CL.words_of(web[i])[-1] for i in (2, 4, 18, 40))
        prefix = [r["word"] for r in CL.draw_words(7, "reader/voices-cut",
                  where=lambda w: w.isalpha() and w not in (end, aside, second, third))]
        text = " ".join(prefix[:6] + [end, f"({prefix[6]} {aside})"])
        lines = [text, web[18], web[40], web[1]]
        want = {(9, "A"): ([], []), (9, "B"): ([], []),
                (7, "A"): ([third], []), (7, "B"): ([second], [])}
        for process in ("v1", "v2"):
            with LH.reader_scheme_scope(process):
                rv = Reviser(lex=LH.Lexicon(strip_parens=False, reader_scheme="v1"))
                self.assertEqual(LH.raw_final_token(text, *LP._lex_cut(rv)), end)
                self.assertEqual(len(LH.line_tokens(text, *LP._lex_cut(rv))) - 1, 6)
                for t in (9, 7):
                    m = rv.mandate(lines, [[1, 2], [f"1.T{t}", 3]])
                    for lab in m.labels:
                        self.assertEqual(
                            LP._anchor_obligations(rv, m, lines, 1, 2, rewriting_label=lab),
                            want[(t, lab)], (process, t, lab))
                # v2 keeps the lexicon's aside rule: the aside is sung, a
                # word of the line, but a closing ad-lib is not the end word
                # (fix-list r16, the owner's decision 5 of 4 Dec).
                rv2 = Reviser(lex=LH.Lexicon(strip_parens=False, reader_scheme="v2"))
                self.assertEqual(LH.raw_final_token(text, *LP._lex_cut(rv2)), end)
                self.assertEqual(LH.line_tokens(text, *LP._lex_cut(rv2))[-1], aside)

    def test_the_any_reading_search_cuts_as_the_stream_does(self):
        # Regression: under a plain `--voices` lexicon the relation stream
        # keeps asides (English(strip_parens=False), no lexicon), but the
        # any-reading search located and pinned occurrences through the
        # shared lexicon, which strips them, so an end word sung inside
        # `(...)` could not be found and the pair stayed undecided.
        import random
        import quality.relations as RL
        from quality import corpus_lines as CL
        from quality.revise import relation_phonology_for
        lex = LH.Lexicon(strip_parens=False)
        phon = relation_phonology_for(lex)
        self.assertFalse(phon._aside_rule())
        self.assertFalse(phon.cut_lexicon().strip_parens)
        # DERIVED 2026-12-11: ~~"we go live" / "they all give", the openers
        # "(oh)" / "(ah)" and the witness "live = L IH1 V"~~, now EVERY
        # one-syllable word of the raw cmudict.dict with two readings whose
        # rhyme tails differ, each set against a partner with one reading
        # that shares exactly one of those tails at another onset: the
        # program's `perfect rhyme` (nucleus and coda agree from the last
        # stressed vowel, the onset there differs), so the search must pin
        # that reading. The witness is that reading as the raw dictionary
        # spells it, so the words are ones the lexicon reads exactly as the
        # raw dictionary lists them (`derive_accent_readings` adds no
        # alternate to either). The words before them and the asides are
        # drawn by seed from the same one-reading words.
        raw = _raw_readings()

        def one_stressed_vowel(w):
            return w.isalpha() and w.islower() and all(
                sum(ph[-1].isdigit() for ph in r) == 1
                and any(ph[-1] == "1" for ph in r) for r in raw[w])

        def as_listed(w):
            return (sorted(map(tuple, lex.pronunciation_variants(w)))
                    == sorted(map(tuple, raw[w])))

        single = {}
        for w, rs in raw.items():
            if len(rs) == 1 and one_stressed_vowel(w) and as_listed(w):
                single.setdefault(_tail(rs[0]), []).append(w)
        fill = sorted(w for ws in single.values() for w in ws)
        pinned = {}
        for w, rs in raw.items():
            if (len(rs) < 2 or not one_stressed_vowel(w)
                    or len({_tail(r) for r in rs}) < 2 or not as_listed(w)):
                continue
            tails = [_tail(r) for r in rs]
            for r in rs:
                if tails.count(_tail(r)) != 1:
                    continue
                partners = sorted(x for x in single.get(_tail(r), ()) if x != w
                                  and _onset_of(raw[x][0]) != _onset_of(r))
                if partners:
                    pinned.setdefault(w, []).append((r, partners))
        self.assertGreater(len(pinned), 100)
        rng = random.Random(f"{CL.seed()}/reader/any-reading")
        # The default aside rule still strips: the word before the aside
        # is that line's end word, and it does not rhyme with the partner.
        stripped = relation_phonology_for(LH.Lexicon())
        for w in sorted(pinned):
            r, partners = rng.choice(pinned[w])
            other = rng.choice(partners)
            f = [x for x in rng.sample(fill, 8) if x not in (w, other)][:6]
            first, second = f"{f[0]} {f[1]} {w}", f"{f[2]} {f[3]} {other}"
            # An end word sung inside `(...)` is now a line that is ALL
            # parenthetical: a closing ad-lib after other words is not the
            # end word (fix-list r16, the owner's decision 5 of 4 Dec).
            for lines in ([f"({first})", second], [first, second],
                          [f"({f[4]}) {first}", f"({f[5]}) {second}"]):
                build = RL.cached_builder(lambda p, lines=lines: RL.build_stream(lines, p))
                self.assertEqual(RL.resolve_line_pair(RL.REGISTRY["perfect rhyme"],
                                                      build(phon), (1, 2), build),
                                 (True, [f"{w} = {' '.join(r)}"]), lines)
                combos, _ = RL.reading_combos(build(phon), {(0, len(build(phon).lexical_tokens[0]) - 1)})
                trial = RL.pinned_phonology(build(phon), combos[0])
                self.assertFalse(trial._aside_rule(), lines)
            before = rng.choice([x for x in fill if _tail(raw[x][0]) != _tail(raw[other][0])])
            lines = [f"{f[0]} {before} ({w})", second]
            build = RL.cached_builder(lambda p, lines=lines: RL.build_stream(lines, p))
            self.assertEqual(RL.resolve_line_pair(RL.REGISTRY["perfect rhyme"],
                                                  build(stripped), (1, 2), build)[0], False,
                             lines)

    def test_no_production_cut_omits_its_scheme(self):
        # Every production call of the four cuts names a scheme (its
        # lexicon's, or an explicit one) or says, on its line or the one
        # above, that it reads the process's scheme because it has no
        # lexicon. A bare call beside a lexicon read the process's cut while
        # the lexicon read its own.
        import ast
        names = {"line_tokens", "raw_final_token", "reader_line", "reader_token_spans"}
        files = ([ROOT / "lyric_harness.py"]
                 + sorted(p for p in (ROOT / "quality").rglob("*.py")
                          if not p.name.startswith("test_")
                          and not {"results", "fixtures", "archive"} & set(p.parts))
                 + sorted(p for p in (ROOT / "library").glob("*.py")
                          if not p.name.startswith("test_")))
        bare = []
        for path in files:
            src = path.read_text(encoding="utf-8")
            lines = src.splitlines()
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(src)
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                fn = n.func
                name = getattr(fn, "attr", None) or getattr(fn, "id", None)
                if name not in names:
                    continue
                if (len(n.args) >= 3 or any(k.arg == "scheme" for k in n.keywords)
                        or any(isinstance(a, ast.Starred) for a in n.args)):
                    continue
                near = " ".join(lines[max(0, n.lineno - 2):n.lineno])
                # KEPT TYPED 2026-12-11: the phrase is a marker production
                # COMMENTS carry, not a word a test chooses; a program name
                # for it could be used at none of its places.
                if "the process's scheme" not in near:
                    bare.append(f"{path.relative_to(ROOT)}:{n.lineno}")
        self.assertEqual(bare, [])

    def test_the_library_language_tokens_and_lexicon_share_a_scheme(self):
        from unittest.mock import patch
        sys.path.insert(0, str(ROOT / "library"))
        import random
        from library.form import analyze_language
        import library.test_form as TF
        from quality import corpus_lines as CL
        # GENERATED 2026-12-11: ~~"Sail the year 1999", "Sail away home"
        # and the end "year"~~, now drawn words with a seeded number after
        # the first three: v1's end word is the last of them, v2's the
        # number.
        words = _vehicles(6, "library-scheme")
        number = str(random.Random(f"{CL.seed()}/reader/library-scheme").randrange(10, 10000))
        work = TF.source([" ".join(words[:3] + [number]), " ".join(words[3:])], "eng")
        # A SCHEME TEST, NOT A CAPACITY ONE. The Library's guard measures the
        # whole process's resident memory against the reader's 1 GB
        # envelope, and this process has run every class before this one
        # (r16's drawn grading alone loads some 200 MB of shared caches). The
        # envelope is measured where it means something -- `WarmWorker`, in a
        # fresh process at the shipped default, which asserts it unmoved --
        # so here it is lifted for this call only.
        for scheme, end in (("v1", words[2]), ("v2", number)):
            with LH.reader_scheme_scope(scheme), \
                    patch.dict(os.environ, {"LIBRARY_READER_MAX_RSS_MIB": "8192"}), \
                    patch("lyric_harness.Lexicon", wraps=LH.Lexicon) as built:
                result = analyze_language(work)
            self.assertEqual(result["line_endings"][0]["word"], end)
            self.assertEqual({c.kwargs.get("reader_scheme") for c in built.call_args_list},
                             {scheme})


class LegacyReplay(unittest.TestCase):
    """9. A run keeps the scheme it was recorded under."""

    def _state(self, payload):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        self.addCleanup(os.unlink, path)
        return path

    def test_a_recorded_state_names_the_scheme_a_resume_reads(self):
        from quality import corpus_lines as CL
        # DRAWN 2026-12-11: ~~the answer "x"~~, now a drawn line.
        answer = CL.lines(1, "reader/recorded-answer")[0]
        resumed = {"version": 1, "answered": {"propose": [[answer]], "propose_group": []},
                   "pending": None}
        self.assertIsNone(LH._recorded_reader_scheme(["revise", "f.txt"]))
        self.assertIsNone(LH._recorded_reader_scheme(
            ["revise", "f.txt", "--propose=defer:/nonexistent/state.json"]))
        # A state FILE is always a record: this build writes the field into
        # every state it creates, so one without it -- even one with no
        # answer, no pending question and no completion marker, like a
        # pre-batch safe-point stop or mid-run save -- predates the field.
        bare = self._state({"version": 1, "answered": {"propose": [], "propose_group": []},
                            "pending": None})
        self.assertEqual(LH._recorded_reader_scheme(["revise", "--propose=defer:" + bare]), "v1")
        legacy = self._state(resumed)
        self.assertEqual(LH._recorded_reader_scheme(["revise", "--propose=defer:" + legacy]), "v1")
        self.assertEqual(LH._recorded_reader_scheme(["revise", "--propose", "defer:" + legacy]), "v1")
        current = self._state({**resumed, "reader_scheme": "v2"})
        self.assertEqual(LH._recorded_reader_scheme(["revise", "--propose=defer:" + current]), "v2")
        # An unreadable or unknown record answers None here (the verb's own
        # output comes first); the deferred proposer refuses it later.
        bogus = self._state({**resumed, "reader_scheme": "v9"})
        self.assertIsNone(LH._recorded_reader_scheme(["revise", "--propose=defer:" + bogus]))
        broken = self._state([1, 2])
        self.assertIsNone(LH._recorded_reader_scheme(["revise", "--propose=defer:" + broken]))
        # A finished run that converged without asking anything records only
        # its completion marker; it is a record, not new work.
        finished = self._state({"version": 1, "answered": {"propose": [], "propose_group": []},
                                "pending": None, "complete": {"stop": "success", "exit": 0}})
        self.assertEqual(LH._recorded_reader_scheme(["revise", "--propose=defer:" + finished]), "v1")
        # A replay file is a finished state's `answered` block: without the
        # field it predates it.
        for payload, want in (({"propose": [], "propose_group": []}, "v1"),
                              ({"propose": [], "propose_group": [], "reader_scheme": "v2"}, "v2"),
                              ({"propose": [], "reader_scheme": "v9"}, None)):
            rp = self._state(payload)
            self.assertEqual(LH._recorded_reader_scheme(["revise", "--propose=replay:" + rp]), want)
        import contextlib
        import io
        # REMOVED 2026-12-11: ~~["a line", "b line"]~~, lines the call never
        # read: `_defer_proposer` refuses on the recorded scheme before it
        # reads any (its `lines` defaults to None).
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            LH._defer_proposer(bogus)
        # READ 2026-12-11: ~~"recorded reader scheme 'v9'"~~, now the
        # program's own refusal (`_malformed_scheme_message`).
        self.assertIn(LH._malformed_scheme_message("", "v9"), out.getvalue())
        # A kitchen checkpoint records it too; absent is v1.
        old = os.environ.get("LYRIC_CHECKPOINT_PATH")
        try:
            for payload, want in (({"version": 1}, "v1"),
                                  ({"version": 1, "reader_scheme": "v2"}, "v2")):
                os.environ["LYRIC_CHECKPOINT_PATH"] = self._state(payload)
                self.assertEqual(LH._recorded_reader_scheme(
                    ["revise", "--propose=call:mod:factory"]), want)
        finally:
            if old is None:
                os.environ.pop("LYRIC_CHECKPOINT_PATH", None)
            else:
                os.environ["LYRIC_CHECKPOINT_PATH"] = old

    def test_pre_batch_states_resume_as_v1_through_the_cli(self):
        # Real states the PRE-BATCH harness wrote (fixtures/
        # reader_v1_defer_states.json, captured on fce4bf0f by
        # capture_reader_v1_defer_states.py): the safe-point stop a call with
        # a deadline writes (`stopped`), and the mid-run saves (`started`,
        # and `grading` with a saved position) -- none holds an answer, a
        # pending question or a completion marker -- and a suspended state
        # whose question is answered, which runs to the end. Resumed through the CLI
        # with no flag, each reads as v1 and keeps v1 in the state it writes
        # back.
        #
        # WHAT IT IS COMPARED WITH, precisely. A saved position (`cursor`) is
        # trusted only under the scorer that took it (`_scorer_identity`, a
        # digest of the harness source, data and Python version -- the rule
        # that predates this batch). Every source change moves that digest, so
        # this build replays a pre-batch state that carries a cursor from
        # round 1 (`cursor_stripped` "run_key"), where the pre-batch harness
        # resuming the IDENTICAL file trusted its own cursor (`resume_*`:
        # `cursor_resumed` true). Against that identical-file resume the
        # output is NOT equal for those states (asserted below): the stdout
        # and the written state's cursor differ, and on a resumed run the
        # checkpoint lines and memo counts too. "Only reader_scheme differs"
        # holds against the pre-batch harness resuming the SAME state with its
        # cursor removed (`replay_*`), which is what each state is compared
        # with: equal once `reader_scheme` and the cursor fields are set
        # aside. For a state without a cursor the two pre-batch records are
        # the same run. This is the scorer-identity rule, not the reader
        # scheme; the scheme is pinned by asserting v1 in every record.
        fx = json.loads((HERE / "fixtures" / "reader_v1_defer_states.json")
                        .read_text(encoding="utf-8"))
        env = {k: v for k, v in os.environ.items()
               if k not in ("LYRIC_CONTROL_TOKEN", "LYRIC_REQUEST_DEADLINE_MS",
                            "LYRIC_CHECKPOINT_PATH")}

        # THE FLAGGED SUBSET IS PUBLISHED AFTER THIS CAPTURE (2026-11-17,
        # #875). This build adds `pass_flagged_lines` to each checkpoint and
        # state, and `flagged_lines` to the lyric result and to `complete`, so
        # the connector can tell a flagged line from a pursued or unjudged one.
        # The recording predates them, so they are set aside on both sides;
        # what they hold is pinned in test_loop's flagged-subset section.
        _flag_keys = ("pass_flagged_lines", "flagged_lines")

        def strip(rec):
            out = {k: v for k, v in rec.items()
                   if k not in ("reader_scheme", "cursor") + _flag_keys
                   and not k.startswith("cursor_")}
            if isinstance(out.get("complete"), dict):
                out["complete"] = {k: v for k, v in out["complete"].items()
                                   if k not in _flag_keys}
            return out

        # THE RECORDED QUESTION OFFERED WORD LISTS, AND THIS BUILD PRINTS NONE
        # (2026-10-27, D6 on #519). The pre-batch harness rendered OFFERED,
        # FORBIDDEN and THE WORD ALREADY THERE blocks and a third rule about
        # moving onto a FORBIDDEN word. Exactly those are set aside on the
        # RECORDED side, the rules after it renumbered, and the rest of the
        # question must still match byte for byte.
        # KEPT TYPED 2026-12-11: the three block headings are copies of the
        # frozen pre-batch recording (fixtures/reader_v1_defer_states.json);
        # no program text holds them any more, and finding them by
        # difference from this build's question would set aside any block
        # this build dropped. DERIVED from them 2026-12-11: ~~the typed
        # rule lines "3. The end word L", "4. The line must FIX" and "5. It
        # may not trade"~~, now the numbered rule that names a set-aside
        # block is dropped with its continuation, and the rules after it in
        # the same list move up by one.
        _d6_heads = ("OFFERED — ", "FORBIDDEN — ", "THE WORD ALREADY THERE — ")
        _d6_names = tuple(h.split(" — ")[0] for h in _d6_heads)
        _rule = re.compile(r"  (\d+)\. ")

        def without_d6(text):
            out, skip, dropping, shift = [], False, False, 0
            for line in text.split("\n"):
                if line.startswith(_d6_heads):
                    skip = True
                    continue
                if skip:
                    skip = line != ""
                    continue
                rule = _rule.match(line)
                if rule and any(name in line for name in _d6_names):
                    dropping, shift = True, shift + 1
                    continue
                if dropping:
                    if not rule and line != "":
                        continue
                    dropping = False
                if line == "":
                    shift = 0
                elif rule and shift:
                    line = f"  {int(rule.group(1)) - shift}. " + line[rule.end():]
                out.append(line)
            return "\n".join(out)

        # THE REGISTRY GREW BY TWO AFTER THIS CAPTURE (2026-10-30, `MISSING.md`
        # M-323: `internal assonance`, `internal consonance`). The pair memo's
        # diagnostic line counts what it judged, and on this build each of
        # its three counts reads two higher where the recorded run judged
        # anything: recorded `42 judged and recorded (70 schema slot(s), 42
        # row(s) held)`, this build 44 / 72 / 44. The fixture is unchanged;
        # only that line is advanced on the recorded side, and nothing else.
        # READ 2026-12-11: ~~the typed memo wording~~, now the program's own
        # line (`relations._PAIR_MEMO_LINE`) from its judged count on.
        import string
        from quality import relations as _RL
        _memo_tail = _RL._PAIR_MEMO_LINE[_RL._PAIR_MEMO_LINE.index("{miss}"):]
        _memo_line = re.compile("".join(
            re.escape(lit) + (r"(\d+)" if field else "")
            for lit, field, _, _ in string.Formatter().parse(_memo_tail)))

        def with_m323(text):
            def bump(m):
                n, s, h = (int(x) for x in m.groups())
                if not n:
                    return m.group(0)
                return _memo_tail.format(miss=n + 2, slots=s + 2, held=h + 2)
            return _memo_line.sub(bump, text)

        # ...AND THEN LOST ONE (2026-11-22, the owner's ruling that the
        # declared trite pairs come out everywhere: the `trite rhyme` pattern
        # that read them is gone from the registry). Each of the same three
        # counts reads one lower than `with_m323` makes it, where the recorded
        # run judged anything: this build 43 / 71 / 43. Applied after
        # `with_m323` on the recorded side, and to that line alone.
        def without_trite(text):
            def drop(m):
                n, s, h = (int(x) for x in m.groups())
                if not n:
                    return m.group(0)
                return _memo_tail.format(miss=n - 1, slots=s - 1, held=h - 1)
            return _memo_line.sub(drop, text)

        # THE LINE LIMIT A QUESTION STATES ROSE AFTER THIS CAPTURE (2026-11-12,
        # #851). The recorded question reads "The line is at most 200
        # characters; a longer one is not accepted." and this build prints
        # 512. Only that sentence is advanced on the recorded side, and each
        # question recorded carries it exactly once. That a run held under the
        # 200 wording still replays its answer is proven on a checkpoint that
        # differs by this rewording alone, in test_audit_regressions'
        # `test_a_question_held_under_the_200_line_limit_replays`.
        # READ 2026-12-11: ~~the two typed sentences~~, now the program's own
        # (`_LINE_LIMIT_BEFORE`, `_LINE_LIMIT_NOW`).
        _limit_then = LH._LINE_LIMIT_BEFORE
        _limit_now = LH._LINE_LIMIT_NOW

        def with_851(text):
            return text.replace(_limit_then, _limit_now)

        # THE SECTION-TYPE ROW GAINED ITS SENTENCE AFTER THIS CAPTURE
        # (2026-11-15, #676). A run with no blueprint puts no song-function
        # question, and the coverage row for that layer now says why: a
        # heading is only a label. The recorded run that reached its final
        # report printed that row three times, once in the COVERAGE line and
        # once in each machine record, each time without the sentence. Only
        # that row is advanced on the recorded side, by exactly those three,
        # and a state whose replay prints no report is untouched. Nothing
        # about resuming moves: the sentence is on a `not_requested` row,
        # which is in no count and withholds nothing.
        # READ 2026-12-11: ~~the typed sentence~~, now the program's own
        # (`revise._SECTION_TYPES_NOT_CHECKED`).
        from quality.revise import _SECTION_TYPES_NOT_CHECKED as _label
        _row_then = ('{"id": "function:draft", "layer": "function", '
                     '"status": "not_requested"}',
                     '{"id":"function:draft","layer":"function",'
                     '"status":"not_requested"}')
        _row_now = ('{"id": "function:draft", "layer": "function", '
                    f'"message": "{_label}", "status": "not_requested"}}',
                    '{"id":"function:draft","layer":"function",'
                    f'"message":"{_label}","status":"not_requested"}}')

        def with_676_label(text):
            for then, now in zip(_row_then, _row_now):
                text = text.replace(then, now)
            return text

        # THIS BUILD'S QUESTION LOST ITS PROSE AFTER THE 851 STEP (2026-11-14,
        # #671 pass 2, A9-A13). That change's own undo
        # (`LEGACY_QUESTION_RENDERINGS`, `_legacy_671_prose`) is applied to
        # THIS build's side, so both sides read as the 851 wording; it
        # restores the old bytes exactly or replay would not accept it.
        # ...AND IT SAYS WHAT THE TWO WRITING BANS FORBID (REPINNED
        # 2026-11-21, bug hunt finding 3: ~~the 671 undo alone~~), a newer
        # change whose own undo is applied first.
        # ...AND IT STATES THE RULE A DECLARED GROUP IS GRADED BY (REPINNED
        # 2026-11-21, bug hunt finding 2: ~~the ban-definitions undo and the
        # 671 undo~~). This run's group declares a relation, so its question
        # and its printed brief carry that rule; the change's own undo
        # (`_legacy_group_rules`) is the newest and is applied first.
        # ...AND IT SAYS THE COMMON-PARTNER BAN BANS 3 PARTNERS, NOT 6
        # (REPINNED 2026-11-23, owner's ruling of 22 Nov 2026: ~~the
        # group-rules undo first~~). The block the ban-definitions undo takes
        # out says 6, so this change's own undo (`_legacy_ban_partners`) is
        # the newest and is applied before every other.
        # ...AND ITS SAME-SPELLED-ENDING LINE SAYS "THE LAST STRESSED VOWEL,
        # MAIN STRESS OR LIGHTER" (REPINNED 2026-11-27, bug hunt finding 17:
        # ~~the partner undo first~~). That line of the same block was
        # reworded after the count changed, so its own undo
        # (`_legacy_ban_ending`) is the newest now and is applied first.
        def undo_671(text):
            text = LH._legacy_ban_ending("propose", text) or text
            text = LH._legacy_ban_partners("propose", text) or text
            text = LH._legacy_group_rules("propose", text) or text
            text = LH._legacy_ban_definitions("propose", text) or text
            return LH._legacy_671_prose("propose", text) or text

        def undo_671_state(state):
            state = dict(state)
            if isinstance(state.get("pending"), dict) and "prompt" in state["pending"]:
                state["pending"] = {**state["pending"],
                                    "prompt": undo_671(state["pending"]["prompt"])}
            return state

        def recorded(rec):
            rec = dict(rec)
            if isinstance(rec.get("pending"), dict) and "prompt" in rec["pending"]:
                self.assertEqual(rec["pending"]["prompt"].count(_limit_then), 1)
                rec["pending"] = {**rec["pending"],
                                  "prompt": with_851(without_d6(rec["pending"]["prompt"]))}
            # A state written at the end of a run holds its coverage, and so
            # the same row (`with_676_label` above).
            if isinstance(rec.get("coverage"), dict):
                _bare = {"id": "function:draft", "layer": "function",
                         "status": "not_requested"}
                rec["coverage"] = {**rec["coverage"], "obligations": [
                    {**o, "message": _label} if o == _bare else o
                    for o in rec["coverage"].get("obligations", [])]}
            return rec

        def norm(stdout):
            out = []
            for line in stdout.splitlines():
                for tag in ("  lyric result: ", "  lyric checkpoint: "):
                    if line.startswith(tag):
                        out.append((tag, strip(json.loads(line[len(tag):]))))
                        break
                else:
                    out.append(line)
            return out
        self.assertEqual([r["name"] for r in fx["states"]],
                         ["stopped", "started", "grading+cursor", "suspended+answer"])
        for rec in fx["states"]:
            work = Path(tempfile.mkdtemp())
            self.addCleanup(__import__("shutil").rmtree, work, True)
            (work / "draft.txt").write_text("\n".join(fx["draft"]) + "\n", encoding="utf-8")
            state = work / "state.json"
            state.write_text(rec["state"], encoding="utf-8")
            self.assertNotIn("reader_scheme", json.loads(rec["state"]))
            # The last is an ordinary continuation: a suspended state with its
            # question answered, resumed to the end of the run (8b).
            self.assertEqual(rec["name"] == "suspended+answer",
                             bool(json.loads(rec["state"]).get("pending")))
            self.assertEqual(LH._recorded_reader_scheme(
                [a.replace("<WORK>", str(work)) for a in fx["verb"]]), "v1")
            r = subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"),
                                *[a.replace("<WORK>", str(work)) for a in fx["verb"]]],
                               capture_output=True, text=True, env=env, cwd=ROOT, timeout=900)
            with self.subTest(state=rec["name"]):
                self.assertEqual(r.returncode, rec["replay_exit"], r.stdout[-600:])
                got = norm(undo_671(r.stdout.replace(str(work), "<WORK>")))
                self.assertEqual(
                    [rec["replay_stdout"].count(t) for t in _row_then],
                    [1, 2] if rec["name"] == "suspended+answer" else [0, 0])
                # REPINNED 2026-11-23: ~~with_m323 alone~~ -- the registry
                # lost the trite rhyme pattern after M-323 grew it
                # (`without_trite` above).
                self.assertEqual(got, norm(with_676_label(with_851(
                    without_trite(with_m323(
                        without_d6(rec["replay_stdout"])))))))
                result = json.loads([l for l in r.stdout.splitlines()
                                     if l.startswith("  lyric result: ")][-1]
                                    [len("  lyric result: "):])
                pre = json.loads([l for l in rec["resume_stdout"].splitlines()
                                  if l.startswith("  lyric result: ")][-1]
                                 [len("  lyric result: "):])
                if "cursor" in json.loads(rec["state"]):
                    # the scorer-identity rule: the pre-batch harness trusted
                    # its cursor, this build replays from round 1 ...
                    self.assertTrue(pre["cursor_resumed"])
                    self.assertEqual((result["cursor_resumed"], result["cursor_stripped"]),
                                     (False, "run_key"))
                    # ... so the identical-file resume is not what it equals
                    self.assertNotEqual(got, norm(with_851(without_d6(
                        rec["resume_stdout"]))))
                else:
                    self.assertEqual(norm(rec["resume_stdout"]), norm(rec["replay_stdout"]))
                self.assertIn('"reader_scheme":"v1"', r.stdout)
                self.assertNotIn('"reader_scheme":"v2"', r.stdout)
                written = json.loads(state.read_text(encoding="utf-8"))
                self.assertEqual(written["reader_scheme"], "v1")
                self.assertNotIn("reader_scheme", written["answered"])
                self.assertEqual(strip(undo_671_state(written)),
                                 strip(recorded(json.loads(rec["replay_written"]))))

    def test_an_explicit_other_scheme_refuses_to_resume(self):
        import contextlib
        import io
        from quality import corpus_lines as CL
        # DRAWN 2026-12-11: ~~the answer "x"~~, now a drawn line.
        answer = CL.lines(1, "reader/recorded-answer")[0]
        legacy = self._state({"version": 1, "pending": None,
                              "answered": {"propose": [[answer]], "propose_group": []}})
        saved = (LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED)
        LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = "v2", True
        try:
            # REMOVED 2026-12-11: ~~["a line", "b line"]~~, lines the call
            # never read: the scheme check refuses before it reads any (its
            # `lines` defaults to None).
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    self.assertRaises(SystemExit):
                LH._defer_proposer(legacy)
        finally:
            LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = saved
        self.assertIn("READER_SCHEME_MISMATCH", out.getvalue())
        self.assertIn("--reader-scheme=v1", out.getvalue())

    def test_tryline_reads_a_deferred_state_under_its_recorded_scheme(self):
        # `tryline --propose=defer:STATE` answers against the state's current
        # draft without resuming it, so it never reached `_defer_proposer`'s
        # scheme refusal: an explicit contrary --reader-scheme, or a recorded
        # scheme this build does not read, was answered under the wrong cut.
        # Both readers of a state now apply one read-only check
        # (`_defer_scheme_check`) with the same words; with no flag the state's
        # recorded scheme is inherited (absent: v1). The state file is never
        # written by the pre-flight, refused or answered.
        work = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, work, True)
        from quality import corpus_lines as CL
        drawn = CL.lines(13, "reader/state-scheme", where=CL.filter_from(
            words="4-6", plain=True, is_readable=True))
        lines, candidate = drawn[:12], drawn[12]
        draft = work / "d12.txt"
        draft.write_text("\n".join(lines) + "\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items()
               if k not in ("LYRIC_CONTROL_TOKEN", "LYRIC_REQUEST_DEADLINE_MS",
                            "LYRIC_CHECKPOINT_PATH")}
        states = {}
        for name, extra in (("legacy", {}), ("v2", {"reader_scheme": "v2"}),
                            ("v9", {"reader_scheme": "v9"})):
            path = work / f"{name}.json"
            path.write_text(json.dumps(dict(
                {"version": 1, "answered": {"propose": [], "propose_group": []},
                 "pending": None, "input_draft": lines, "accepted_lines": lines,
                 "round": 1, "status": "started"}, **extra)), encoding="utf-8")
            states[name] = path

        def refusal(stdout):
            return next((l.strip() for l in stdout.splitlines() if "REFUSED" in l), None)

        def run(verb, state, *flags):
            tail = (["3", candidate] if verb == "tryline" else [])
            before = state.read_bytes()
            r = subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"), *flags,
                                verb, str(draft), *tail, "--seed=7", "--lines=12",
                                f"--propose=defer:{state}"],
                               capture_output=True, text=True, env=env, cwd=ROOT,
                               timeout=900)
            if verb == "tryline":
                self.assertEqual(state.read_bytes(), before, "the pre-flight wrote the state")
            return r

        # READ 2026-12-11: ~~"recorded reader scheme 'v9'" and "(v1, v2)"~~,
        # now the program's own refusal (`_malformed_scheme_message`) on the
        # scheme this state records, and the state it names.
        malformed = LH._malformed_scheme_message("", "v9")
        cases = (("legacy", ("--reader-scheme=v2",), "READER_SCHEME_MISMATCH",
                  "--reader-scheme=v1"),
                 ("v2", ("--reader-scheme=v1",), "READER_SCHEME_MISMATCH",
                  "--reader-scheme=v2"),
                 ("v9", (), malformed, str(states["v9"])),
                 ("v9", ("--reader-scheme=v2",), malformed, str(states["v9"])))
        for name, flags, cause, remedy in cases:
            with self.subTest(state=name, flags=flags):
                r = run("tryline", states[name], *flags)
                self.assertEqual(r.returncode, 2, r.stdout[-600:])
                said = refusal(r.stdout)
                self.assertIsNotNone(said, r.stdout[-600:])
                self.assertIn(cause, said)
                self.assertIn(remedy, said)
                self.assertNotIn("VERDICT", r.stdout)
                # the resuming verb refuses the same state in the same words
                self.assertEqual(refusal(run("finish", states[name], *flags).stdout), said)
        for name, flags, want in (("legacy", (), "v1"), ("legacy", ("--reader-scheme=v1",), "v1"),
                                  ("v2", (), "v2"), ("v2", ("--reader-scheme=v2",), "v2")):
            with self.subTest(inherits=name, flags=flags):
                r = run("tryline", states[name], *flags)
                self.assertIn(r.returncode, (0, 3), r.stdout[-600:])
                self.assertNotIn("REFUSED", r.stdout)
                row = json.loads(next(l for l in r.stdout.splitlines()
                                      if l.startswith("  lyric result: "))
                                 [len("  lyric result: "):])
                self.assertEqual((row["reader_scheme"], row["against"]), (want, "state"))

    def test_main_restores_the_reader_scheme_when_it_ends(self):
        # Stage 4 (2026-11-17): a helper added just above `main` took the
        # `_request_scoped_reader_scheme` decorator from it, so a request's
        # scheme leaked to the next one on a warm worker. `main` must put the
        # scheme back however the request ends, here by a refusal.
        import contextlib
        import io
        from unittest import mock
        from quality import corpus_lines as CL
        saved = (LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED)
        # GENERATED 2026-12-11: ~~"no-such-verb"~~, now a drawn token of
        # letters no dictionary reads, so no verb.
        verb = CL.nonword("reader/no-verb")
        try:
            for before in (("v2", True), ("v1", False)):
                LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = before
                argv = ["lyric_harness.py", "--reader-scheme=v1", verb]
                with mock.patch.object(sys, "argv", argv), \
                        contextlib.redirect_stdout(io.StringIO()), \
                        self.assertRaises(SystemExit):
                    LH.main()
                self.assertEqual(
                    (LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED),
                    before)
            self.assertTrue(hasattr(LH.main, "__wrapped__"))
        finally:
            LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = saved

    def test_the_deferred_scheme_check_writes_nothing(self):
        import contextlib
        import copy as _copy
        import io
        saved = (LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED)
        try:
            for payload, active, declared, want in (
                    ({"answered": {"propose": [], "propose_group": []}}, "v1", False, "v1"),
                    ({"answered": {"propose": []}, "reader_scheme": "v2"}, "v2", True, "v2")):
                path = self._state(payload)
                st = json.loads(Path(path).read_text(encoding="utf-8"))
                snap = _copy.deepcopy(st)
                LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = active, declared
                self.assertEqual(LH._defer_scheme_check(path, st), want)
                self.assertEqual(st, snap)
                self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8")), payload)
            self.assertIsNone(LH._defer_scheme_check("/nonexistent/state.json",
                                                     {"answered": {}}))
            LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = "v2", True
            path = self._state({"answered": {"propose": []}})
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    self.assertRaises(SystemExit):
                LH._defer_scheme_check(path, json.loads(Path(path).read_text()))
            self.assertIn("READER_SCHEME_MISMATCH", out.getvalue())
        finally:
            LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = saved

    def test_a_present_null_scheme_is_malformed_not_pre_batch(self):
        # 3PO #527 6163315071: an ABSENT `reader_scheme` is a pre-batch record
        # (v1); a PRESENT `null` is malformed. A deferred state holding null
        # was resumed under v2 and a call checkpoint holding null refused
        # with advice naming `--reader-scheme=None`. Every reader of a record
        # now refuses a present value it does not read, before it touches
        # the state, in one set of words.
        import contextlib
        import copy as _copy
        import io
        from unittest import mock
        from quality.propose import ProposerUnavailable
        self.assertEqual(LH._record_scheme({}), "v1")
        self.assertIsNone(LH._record_scheme({"reader_scheme": None}))
        self.assertEqual(LH._record_scheme({"reader_scheme": "v9"}), "v9")
        saved = (LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED)
        from quality import corpus_lines as CL
        lines = CL.lines(2, "reader/null-scheme", where=CL.filter_from(words="4-7"))
        # READ 2026-12-11: ~~"recorded reader scheme null is malformed"~~,
        # now the program's own refusal (`_malformed_scheme_message`), and
        # ~~the answer "x"~~ is a drawn line.
        malformed = LH._malformed_scheme_message("", None)
        try:
            for active, declared in (("v2", False), ("v2", True), ("v1", True)):
                LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = active, declared
                for state in ({"answered": {"propose": [], "propose_group": []},
                               "reader_scheme": None},
                              {"version": 1, "answered": {"propose": [lines[:1]], "propose_group": []},
                               "pending": None, "input_draft": lines, "accepted_lines": lines,
                               "reader_scheme": None}):
                    path = self._state(state)
                    before = Path(path).read_bytes()
                    st = json.loads(before)
                    snap = _copy.deepcopy(st)
                    with contextlib.redirect_stdout(io.StringIO()) as out, \
                            self.assertRaises(SystemExit):
                        LH._defer_scheme_check(path, st)
                    self.assertIn(malformed, out.getvalue())
                    self.assertEqual(st, snap)
                    # the resuming proposer refuses before any write
                    with contextlib.redirect_stdout(io.StringIO()) as out, \
                            self.assertRaises(SystemExit):
                        LH._defer_proposer(path, lines)
                    self.assertIn(malformed, out.getvalue())
                    self.assertEqual(Path(path).read_bytes(), before)
                    # main does not inherit a malformed scheme
                    self.assertIsNone(LH._recorded_reader_scheme(
                        ["finish", "d.txt", f"--propose=defer:{path}"]))
                # absent stays the pre-batch v1 record
                path = self._state({"answered": {"propose": [], "propose_group": []}})
                if active == "v1" or not declared:
                    self.assertEqual(LH._defer_scheme_check(path, json.loads(Path(path).read_text())), "v1")
                # a replay file (an `answered` block) holding null refuses alike
                rpath = self._state({"propose": [], "propose_group": [], "reader_scheme": None})
                with contextlib.redirect_stdout(io.StringIO()) as out, \
                        self.assertRaises(SystemExit):
                    LH._replay_proposer(rpath)
                self.assertIn(malformed, out.getvalue())
                # a kitchen checkpoint holding null: malformed, never "resume
                # with --reader-scheme=None"; the file is not rewritten
                cpath = self._state({"version": 1, "input_draft": lines, "reader_scheme": None,
                                     "proposals": [], "answered": {"propose": [], "propose_group": []}})
                before = Path(cpath).read_bytes()
                with mock.patch.dict(os.environ, {"LYRIC_CHECKPOINT_PATH": cpath}), \
                        self.assertRaises(ProposerUnavailable) as caught:
                    LH._checkpoint_proposer(None, None, lines, "k", "call:x")
                self.assertIn(malformed, str(caught.exception))
                self.assertNotIn(str(None), str(caught.exception))
                self.assertEqual(Path(cpath).read_bytes(), before)
        finally:
            LH._ACTIVE_READER_SCHEME, LH._READER_SCHEME_DECLARED = saved

    def test_the_run_key_is_the_pre_batch_key_under_v1(self):
        from quality import replay_memo as RM
        argv = ["revise", "draft.txt", "AA"]
        legacy = RM._digest(json.dumps({"argv": argv, "inputs": []}))
        self.assertEqual(RM.run_key(argv), legacy)
        self.assertEqual(RM.run_key(argv + ["--reader-scheme=v1"], reader_scheme="v1"), legacy)
        v2 = RM.run_key(argv, reader_scheme="v2")
        self.assertNotEqual(v2, legacy)
        self.assertEqual(RM.run_key(["--reader-scheme=v2"] + argv, reader_scheme="v2"), v2)

    def test_pre_policy_checkpoint_parks_only_after_exact_identity_validation(self):
        import copy
        from unittest.mock import Mock, patch
        from quality.propose import ProposerUnavailable

        fx = json.loads((HERE / "fixtures" / "reader_v1_checkpoint.json").read_text(
            encoding="utf-8"))
        prior = json.loads(fx["checkpoint"])
        legacy_key = prior["config_key"]
        current_key = "current-writing-policy-key"
        writer = Mock(side_effect=AssertionError("must not dispatch a writer"))
        path = Path(self._state(prior))

        def admit(record):
            encoded = json.dumps(record)
            path.write_text(encoded, encoding="utf-8")
            return LH._checkpoint_proposer(
                writer, None, fx["draft"], current_key, prior["proposer"],
                legacy_config_key=legacy_key)

        with patch.dict(os.environ, {"LYRIC_CHECKPOINT_PATH": str(path)}), \
                patch.object(LH, "resolve_reader_scheme", return_value="v1"):
            with self.assertRaises(LH._QuestionChanged) as parked:
                admit(prior)
            self.assertEqual(parked.exception.lines, prior["accepted_lines"])
            self.assertEqual(parked.exception.state, prior)
            self.assertIsNone(parked.exception.path)
            self.assertEqual(path.read_text(encoding="utf-8"), json.dumps(prior))

            for changed in ({"config_key": "unrelated-run"},
                            {"proposer": "call:other:factory"},
                            {"input_draft": ["different"]},
                            {"input_fingerprint": "wrong"},
                            {"accepted_lines": ["wrong length"]},
                            {"proposals": [{"kind": "invalid"}]},
                            {"journal_id": "invalid"}):
                with self.subTest(changed=changed), self.assertRaises(ProposerUnavailable):
                    admit(dict(prior, **changed))
                self.assertEqual(path.read_text(encoding="utf-8"),
                                 json.dumps(dict(prior, **changed)))

            current = dict(copy.deepcopy(prior), config_key=current_key)
            one, two = admit(current)
            self.assertEqual(one.checkpoint_state["config_key"], current_key)
            self.assertEqual(one.checkpoint_state["accepted_lines"], prior["accepted_lines"])
            self.assertEqual(path.read_text(encoding="utf-8"), json.dumps(current))
            self.assertIsNone(two)
        writer.assert_not_called()

    def test_a_pre_batch_checkpoint_resumes_byte_for_byte(self):
        # A kitchen (`call:`) checkpoint written on the pre-batch tree
        # (fixtures/reader_v1_checkpoint.json) resumes with no flag and with
        # --reader-scheme=v1, reproducing the pre-batch resume; a contrary
        # flag refuses by name. A checkpoint this build writes under v2
        # resumes with or without --reader-scheme=v2.
        fx = json.loads((HERE / "fixtures" / "reader_v1_checkpoint.json").read_text(encoding="utf-8"))
        work = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, work, True)
        calls = work / "calls.log"
        (work / "stubwriter.py").write_text(
            "def factory():\n    def call(prompt):\n"
            "        open(%r, 'a').write('call\\n')\n"
            "        return %r\n    return call\n"
            % (str(calls), fx["stub_answer"]), encoding="utf-8")
        draft = work / "draft.txt"
        draft.write_text("\n".join(fx["draft"]) + "\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "LYRIC_CONTROL_TOKEN"}
        env["PYTHONPATH"] = str(work)

        def run(ck, *flags):
            e = dict(env, LYRIC_CHECKPOINT_PATH=str(ck))
            return subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"), *flags,
                                   "revise", str(draft), "AA",
                                   "--propose=call:stubwriter:factory"],
                                  capture_output=True, text=True, env=e, cwd=ROOT, timeout=900)

        def norm(stdout):
            out = []
            for line in stdout.splitlines():
                if line.startswith("  lyric result: "):
                    rec = json.loads(line[len("  lyric result: "):])
                    rec.pop("reader_scheme", None)
                    out.append(rec)
                else:
                    out.append(line)
            return out
        # NOT BYTE FOR BYTE SINCE 2026-10-27 (D6 on #519). The checkpoint's
        # journal pins the question it asked, and the pre-batch question
        # offered word lists this build never prints, so the run cannot
        # replay it. It PARKS (3PO's finding on #627): the typed new-run stop
        # the website already offers "Start new work from current draft" on,
        # with the checkpoint's accepted draft as the way forward. What the
        # reader scheme owes still holds: the checkpoint is read as v1 with no
        # flag and with --reader-scheme=v1 (no READER_SCHEME_MISMATCH), no
        # writer request is made, and the checkpoint is left exactly as it was.
        accepted = json.loads(fx["checkpoint"])["accepted_lines"]
        for flags in ((), ("--reader-scheme=v1",)):
            ck = work / "ck.json"
            ck.write_text(fx["checkpoint"], encoding="utf-8")
            calls.unlink(missing_ok=True)
            r = run(ck, *flags)
            with self.subTest(flags=flags):
                self.assertEqual(r.returncode, 3, r.stdout[-600:])
                rec = [json.loads(l[len("  lyric result: "):]) for l in r.stdout.splitlines()
                       if l.startswith("  lyric result: ")][-1]
                self.assertEqual(rec["stop_reason"], "QUESTION_CHANGED")
                self.assertIs(rec["new_run_required"], True)
                self.assertIs(rec["resumable"], False)
                self.assertIs(rec["certified"], False)
                self.assertEqual(rec["accepted_lines"], accepted)
                self.assertEqual(rec["final_draft"], accepted)
                self.assertIn("Continue as new work from the accepted draft", r.stdout)
                self.assertFalse(calls.exists(), "a writer request was made")
                self.assertNotIn("READER_SCHEME_MISMATCH", r.stdout)
                self.assertEqual(ck.read_text(encoding="utf-8"), fx["checkpoint"])
        ck.write_text(fx["checkpoint"], encoding="utf-8")
        r = run(ck, "--reader-scheme=v2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("READER_SCHEME_MISMATCH", r.stdout)
        fresh = work / "fresh.json"
        first = run(fresh)
        self.assertEqual(json.loads(fresh.read_text(encoding="utf-8"))["reader_scheme"], "v2")
        saved = fresh.read_text(encoding="utf-8")
        for flags in ((), ("--reader-scheme=v2",)):
            fresh.write_text(saved, encoding="utf-8")
            r = run(fresh, *flags)
            with self.subTest(v2_flags=flags):
                self.assertEqual(r.returncode, first.returncode, r.stdout[-600:])
                self.assertNotIn("REFUSED", r.stdout)
        fresh.write_text(saved, encoding="utf-8")
        self.assertIn("READER_SCHEME_MISMATCH", run(fresh, "--reader-scheme=v1").stdout)

    def test_a_checkpoint_held_across_a_rewording_resumes(self):
        # #519 finding f (2026-10-27). The fixture's `checkpoint` is the bytes
        # a run wrote before the NO_RELATION reason's default-admit tail was
        # reworded, and its first question quotes that tail. On #626 alone it
        # resumed through `LEGACY_QUESTION_RENDERINGS`. ON THE COMBINED TREE
        # (#627 merged) its questions also offered word lists, which D6
        # removed and no undo restores, so it PARKS with or without the entry
        # (the test above); the entry's own replay is proven on a checkpoint
        # that differs by that rewording alone, in test_audit_regressions'
        # `test_replay_order_undo_then_park_then_refuse`.
        import hashlib
        fx = json.loads((HERE / "fixtures" / "reader_v1_checkpoint.json").read_text(encoding="utf-8"))
        self.assertTrue(hashlib.sha256(fx["checkpoint"].encode("utf-8")).hexdigest()
                        .startswith("b76495d8"))
        now = "x — " + LH._UNADMITTED_DEFAULT_TAIL + "\nL2"
        self.assertEqual(LH.legacy_question_texts("propose", now),
                         ["x — " + LH._UNADMITTED_DEFAULT_TAIL_BEFORE + "\nL2"])
        self.assertEqual(LH.legacy_question_texts("propose", "no tail here"), [])
        work = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, work, True)
        (work / "stubwriter.py").write_text(
            "def factory():\n    def call(prompt):\n        return %r\n    return call\n"
            % fx["stub_answer"], encoding="utf-8")
        draft = work / "draft.txt"
        draft.write_text("\n".join(fx["draft"]) + "\n", encoding="utf-8")
        ck = work / "ck.json"
        ck.write_text(fx["checkpoint"], encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "LYRIC_CONTROL_TOKEN"}
        env.update(PYTHONPATH=str(work), LYRIC_CHECKPOINT_PATH=str(ck))
        code = ("import sys; sys.path.insert(0, %r); import lyric_harness as L; "
                "L.LEGACY_QUESTION_RENDERINGS = (); "
                "sys.argv = ['lyric_harness.py', 'revise', %r, 'AA', "
                "'--propose=call:stubwriter:factory']; L.cli()" % (str(ROOT), str(draft)))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env=env, cwd=ROOT, timeout=900)
        # Without the entry it stops before any writer request, never a
        # resume: #627's typed new-run park (exit 3, QUESTION_CHANGED) on the
        # combined tree; exit 2 is still accepted for a tree without #627.
        out = r.stdout + r.stderr
        self.assertIn(r.returncode, (2, 3), r.stdout[-600:])
        self.assertTrue("checkpoint replay question differs" in out
                        or "QUESTION_CHANGED" in out, r.stdout[-600:])
        self.assertNotIn("SUCCESS", r.stdout)
        self.assertEqual(ck.read_text(encoding="utf-8"), fx["checkpoint"])

    def test_a_call_checkpoints_answered_block_replays_on_its_scheme(self):
        # A kitchen checkpoint's `answered` block is a replay file, as a
        # deferred state's is (quality/test_verbs.py, the answered journal
        # replay): under v2 it names its scheme, so saved as a replay file it
        # replays under v2 with no flag and refuses an explicit v1; a
        # pre-batch checkpoint's block carries none and replays as v1 (and
        # refuses an explicit v2).
        fx = json.loads((HERE / "fixtures" / "reader_v1_checkpoint.json").read_text(encoding="utf-8"))
        work = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, work, True)
        (work / "stubwriter.py").write_text(
            "def factory():\n    def call(prompt):\n        return %r\n    return call\n"
            % fx["stub_answer"], encoding="utf-8")
        draft = work / "draft.txt"
        draft.write_text("\n".join(fx["draft"]) + "\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items()
               if k not in ("LYRIC_CONTROL_TOKEN", "LYRIC_CHECKPOINT_PATH",
                            "LYRIC_REQUEST_DEADLINE_MS")}
        env["PYTHONPATH"] = str(work)

        def run(propose, *flags, checkpoint=None):
            e = dict(env, LYRIC_CHECKPOINT_PATH=str(checkpoint)) if checkpoint else env
            return subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"), *flags,
                                   "revise", str(draft), "AA", propose],
                                  capture_output=True, text=True, env=e, cwd=ROOT, timeout=900)

        def scheme_of(r):
            row = json.loads([l for l in r.stdout.splitlines()
                              if l.startswith("  lyric result: ")][-1][len("  lyric result: "):])
            # Modern replay keeps evidence; legacy replay keeps its frozen shape.
            self.assertEqual("schema_instance_evidence" in row, row["reader_scheme"] == "v2")
            return row["reader_scheme"]
        ck = work / "fresh.json"
        run("--propose=call:stubwriter:factory", checkpoint=ck)
        fresh = json.loads(ck.read_text(encoding="utf-8"))
        self.assertEqual(fresh["reader_scheme"], "v2")
        self.assertTrue(fresh["answered"]["propose"] or fresh["answered"]["propose_group"])
        self.assertEqual(fresh["answered"].get("reader_scheme"), "v2")
        old = json.loads(fx["resumed_checkpoint"])
        self.assertNotIn("reader_scheme", old)
        self.assertNotIn("reader_scheme", old["answered"])
        for name, answered, own, other in (("v2 checkpoint", fresh["answered"], "v2", "v1"),
                                           ("pre-batch checkpoint", old["answered"], "v1", "v2")):
            rep = work / f"replay-{own}.json"
            rep.write_text(json.dumps(answered), encoding="utf-8")
            self.assertEqual(LH._recorded_reader_scheme(["revise", f"--propose=replay:{rep}"]), own)
            with self.subTest(replay=name):
                r = run(f"--propose=replay:{rep}")
                self.assertNotIn("REFUSED", r.stdout, r.stdout[-600:])
                self.assertEqual(scheme_of(r), own)
                r = run(f"--propose=replay:{rep}", f"--reader-scheme={other}")
                self.assertEqual(r.returncode, 2, r.stdout[-600:])
                self.assertIn("READER_SCHEME_MISMATCH", r.stdout)
                self.assertIn(f"--reader-scheme={own}", r.stdout)

    def test_a_request_does_not_leak_its_scheme_into_the_process(self):
        # The warm worker serves lyrics requests through `main` and Library
        # analyses directly; a v1 request must not leave the next analysis
        # reading v1 (nor English's shared lexicon built under v1).
        import contextlib
        import io
        from quality.phonology import eng
        from quality import corpus_lines as CL
        # DRAWN 2026-12-11: ~~"we sing 4ever -- ever"~~, now two drawn lines
        # of plain words on the two sides of `score`: no assertion reads what
        # the request read.
        left, right = CL.lines(2, "reader/request-scheme", CL.filter_from("4-8", plain=True))
        saved_argv = sys.argv
        try:
            sys.argv = ["lyric_harness.py", "--reader-scheme=v1", "score", f"{left} -- {right}"]
            with contextlib.redirect_stdout(io.StringIO()):
                LH.cli()
            self.assertEqual(LH.resolve_reader_scheme(None), "v2")
            self.assertFalse(LH._READER_SCHEME_DECLARED)
            with LH.reader_scheme_scope("v1"):
                self.assertEqual(eng._lexicon().reader_scheme, "v1")
            self.assertEqual(eng._lexicon().reader_scheme, "v2")
        finally:
            sys.argv = saved_argv

    def test_process_memos_tell_the_schemes_apart(self):
        # The grader's process-level memos (`Reviser._decl_lex_key`) carry the
        # lexicon's scheme and the process's, so a warm worker never serves a
        # v2 answer to a v1 replay or the reverse.
        from quality.revise import Reviser
        keys = {}
        for scheme in LH.READER_SCHEMES:
            r = Reviser(lex=LH.Lexicon(reader_scheme=scheme))
            keys[scheme] = (r._decl_lex_key(), r._score_memo_key(None))
            with LH.reader_scheme_scope(scheme):
                keys["process-" + scheme] = Reviser(lex=LH.Lexicon())._decl_lex_key()
        self.assertNotEqual(keys["v1"][0], keys["v2"][0])
        self.assertNotEqual(keys["v1"][1], keys["v2"][1])
        self.assertNotEqual(keys["process-v1"], keys["process-v2"])

    def test_a_legacy_resume_reads_alike_cold_and_after_v2_work(self):
        # worker.py's shape: two requests through `cli` in one process. A
        # pre-batch-shaped state (a v1 state without the field) resumed after
        # v2 work in the same process must give the cold resume's verdict.
        import contextlib
        import io
        work = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, work, True)
        draft = work / "d.txt"
        from quality import corpus_lines as CL
        tag = "reader/legacy-resume"
        first, second, answer = CL.lines(
            3, tag, CL.filter_from("5-8", plain=True, is_readable=True))
        draft.write_text(f"{first.rsplit(None, 1)[0]} {CL.nonword(tag)}\n"
                         f"{second} 4\n", encoding="utf-8")
        verb = ["revise", str(draft), "--groups=1,2", "--relation=class:ASSONANCE",
                "--max-rounds=1", "--attempts=1", "--backtrack=0"]

        def cold(propose, *globals_):
            return subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"), *globals_,
                                   *verb, propose], capture_output=True, text=True, cwd=ROOT,
                                  timeout=900)

        def warm(*flags):
            out = io.StringIO()
            saved = sys.argv
            sys.argv = ["lyric_harness.py", *verb, *flags]
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                    try:
                        LH.cli()
                    except SystemExit:
                        pass
            finally:
                sys.argv = saved
            return out.getvalue()

        def answered(path, legacy):
            # The pre-batch shape: no scheme field, and no saved position this
            # build's scorer trusts (a cursor taken by other code replays from
            # round 1, which is what reaches the memo).
            st = json.loads(path.read_text(encoding="utf-8"))
            if legacy:
                st.pop("reader_scheme", None)
                st.pop("cursor", None)
            st["pending"]["answer"] = answer
            path.write_text(json.dumps(st), encoding="utf-8")

        def verdict(stdout):
            for line in stdout.splitlines():
                if line.startswith("  lyric result: "):
                    rec = json.loads(line[len("  lyric result: "):])
                    return {k: v for k, v in rec.items()
                            if not k.startswith(("memo_", "cursor_"))}
            self.fail(stdout[-600:])
        legacy = work / "legacy.json"
        cold("--propose=defer:" + str(legacy), "--reader-scheme=v1")
        answered(legacy, True)
        saved = legacy.read_text(encoding="utf-8")
        want = verdict(cold("--propose=defer:" + str(legacy)).stdout)
        self.assertEqual(want["reader_scheme"], "v1")
        fresh = work / "fresh.json"
        warm("--propose=defer:" + str(fresh))
        answered(fresh, False)
        self.assertEqual(verdict(warm("--propose=defer:" + str(fresh)))["reader_scheme"], "v2")
        legacy.write_text(saved, encoding="utf-8")
        self.assertEqual(verdict(warm("--propose=defer:" + str(legacy))), want)

    def test_the_flag_refuses_an_undeclared_scheme(self):
        # REMOVED 2026-12-11: ~~the line "a -- b"~~, never read: `main`
        # refuses the flag before it reads the verb's arguments.
        r = subprocess.run([sys.executable, str(ROOT / "lyric_harness.py"),
                            "--reader-scheme=v3", "score"],
                           capture_output=True, text=True, cwd=ROOT, timeout=600)
        self.assertEqual(r.returncode, 2)
        # CODE AND VALUE 2026-12-11: ~~"--reader-scheme wants v1 or v2"~~,
        # now the machine record: a refusal, exit 2, naming the flag and the
        # value this call gave it.
        rec = json.loads(next(l for l in r.stdout.splitlines()
                              if l.startswith("  lyric result: "))[len("  lyric result: "):])
        self.assertEqual((rec["status"], rec["exit"]), ("refused", 2))
        self.assertIn("--reader-scheme", rec["refusal"])
        self.assertIn(repr("v3"), rec["refusal"])

    def test_declarations_rebind_by_raw_span_and_refuse_without_one(self):
        from quality.pronunciation import _NO_SAME_SPAN, rebind_occurrences
        # FIXED 2026-12-11: ~~one typed source line opening "U--h", three
        # declarations on it and their v2 tokens [3, 4, 6]~~, now EVERY
        # declaration row of the shipped pronunciation imports
        # (imports/gutenberg-next-ten/pronunciations, 9,638 rows in 1,030
        # payloads), bound as recorded with asides sung: each moves to the v2
        # token with its raw span and back to itself, or to that span less an
        # opening quotation mark -- a rule `rebind_occurrences` states for a
        # move to v2 only, so such a row does not move back to v1.
        rows_read = moved = unquoted = 0
        for path in sorted((ROOT / "imports" / "gutenberg-next-ten" / "pronunciations")
                           .glob("*.json")):
            for key, payload in json.loads(path.read_text(encoding="utf-8")).items():
                if not isinstance(payload, dict) or "pronunciations" not in payload:
                    continue
                rows = payload["pronunciations"]
                out = rebind_occurrences(rows, "v1", "v2", strip_parens=False)
                same = []
                for row, new in zip(rows, out):
                    span = LH.reader_token_spans(row["line"], False, "v1")[row["token"] - 1][1]
                    there = LH.reader_token_spans(row["line"], False, "v2")[new["token"] - 1][1]
                    where = (path.name, key, row["token"])
                    if there == span:
                        self.assertEqual(new["word"], row["word"], where)
                        same.append((row, new))
                    else:
                        self.assertEqual(there, ((span[0][0] + 1, span[0][1]),) + tuple(span[1:]),
                                         where)
                        with self.assertRaisesRegex(ValueError,
                                                    re.escape(_NO_SAME_SPAN.format("v1"))):
                            rebind_occurrences([new], "v2", "v1", strip_parens=False)
                        unquoted += 1
                    moved += new["token"] != row["token"]
                self.assertEqual(
                    rebind_occurrences([n for _, n in same], "v2", "v1", strip_parens=False),
                    [r for r, _ in same], (path.name, key))
                rows_read += len(rows)
        self.assertGreater(rows_read, 9000)
        self.assertGreater(moved, 0)
        self.assertGreater(unquoted, 0)
        # REMOVED 2026-12-11: ~~the token "thee--Arise", refused~~: repeated by
        # the generated lines below, whose v1 tokens joined by a dash run
        # each refuse, now with the program's cause (`_NO_SAME_SPAN`).
        # On generated lines every v1 token whose raw span survives moves to
        # the v2 token with that span, and only there -- or to the token that
        # is that span less an opening quotation mark v2 leaves out of the
        # word (2026-10-16, `pronunciation.declared_spelling`).
        from quality.pronunciation import declared_spelling
        for text in GENERATED[:400]:
            src = LH.reader_token_spans(text, True, "v1") or []
            dst = LH.reader_token_spans(text, True, "v2")
            for k, (word, pieces) in enumerate(src):
                row = dict(line=text, token=k + 1, word=word, phones=["AH1"],
                           basis="declared", source="x")
                less = ((pieces[0][0] + 1, pieces[0][1]),) + tuple(pieces[1:])
                hits = [j for j, (w, p) in enumerate(dst) if p == pieces and w == word
                        or p == less and declared_spelling(word, w, text, p)]
                if len(hits) == 1:
                    self.assertEqual(rebind_occurrences([row], "v1", "v2")[0]["token"], hits[0] + 1)
                else:
                    with self.assertRaisesRegex(ValueError, re.escape(_NO_SAME_SPAN.format("v2"))):
                        rebind_occurrences([row], "v1", "v2")


class SharedFallback(unittest.TestCase):
    """A phonology with no lexicon of its own reads through the shared one of
    the scheme at the call; its G2P fallback follows that lexicon."""

    def test_a_v1_scope_never_leaves_its_fallback_to_a_v2_read(self):
        # Regression: `meter_bands.measure_line` pins v1; when the v2-keyed
        # shared reader was first used inside it, the reader cached a fallback
        # built on the v1 lexicon and every later v2 read used it.
        from unittest.mock import patch
        import quality.meter_bands as MB
        from quality import corpus_lines as CL
        # DRAWN 2026-12-11: ~~"we sing it 4ever and a day"~~, now a drawn
        # line: under v1 every word of a line reaches the fallback.
        line = CL.lines(1, "reader/shared-fallback", CL.filter_from("4-8", plain=True))[0]
        with patch.object(MB, "_READERS", {}):
            r = MB.reader("fallback-low")
            MB.measure_line(line, r)
            self.assertEqual(r._fallback().lex.reader_scheme, "v2")
            with LH.reader_scheme_scope("v1"):
                self.assertEqual(r._fallback().lex.reader_scheme, "v1")
            self.assertEqual(r._fallback().lex.reader_scheme, "v2")


_WARM_CHILD = "READER_TEST_WARM_WORKER_CHILD"


class WarmWorker(unittest.TestCase):
    """8a. One warm worker process (`mcp/worker.py`: `run_one` for lyrics,
    `run_reader` for the Library) serves both schemes in either order: each
    request reads under its own scheme, the Library rebinds the v1-bound
    Gutenberg set, and every module-level lexicon cache holds lexicons of the
    scheme it is keyed by.

    TEST-PROCESS ISOLATION, NOT A CAPACITY BOUND. Each complete sequential
    scenario runs whole inside one child process of its own
    (`WarmWorkerBody`), as one worker would serve it: a new lyrics request
    then a legacy one then a Library analysis; a legacy lyrics request then
    a Library analysis; a new lyrics request then a Library analysis; and,
    COLD, a legacy lyrics request then a new one, a Library analysis then a
    new lyrics request, and a Library analysis then a legacy one. The Library
    reader guards its resident memory against the deployment envelope
    (`library.analysis._resource_guard`, 1 GiB by default), and inside this
    whole suite's process the other classes' corpora already hold more than
    that, so the guard would refuse for memory the worker never holds. The
    envelope is NOT raised: each child asserts the guard is active at the
    unchanged 1 GiB and that the Library analysis passed through it, and
    reports its peak resident memory (VmHWM); this parent then ASSERTS that
    peak is below that same unchanged 1 GiB envelope (no new threshold) and
    prints it. A pass here says these scenarios fit the envelope in a fresh
    process; it is not a bound on a long-lived worker's memory (measured
    separately on 2026-10-13; that saved measurement was deleted with
    quality/results/ on 2026-12-09). What
    `_caches_hold_their_schemes` checks is SCHEME OWNERSHIP, not a count:
    every lexicon cache entry that exists holds lexicons of the scheme it is
    keyed by, and no cache is keyed by a scheme outside the two. A cache's
    key has other dimensions too (fallback policy, supplement version, aside
    rule), so one cache can hold several entries per scheme -- BB8 counted 4
    entries in `fit._LEX` and 3 in the supplemented-lexicon cache after real
    requests (#527, 6955e342 findings) -- and nothing here bounds that
    number or the worker's memory.

    COLD FIRST USE (BB8 #519 6161601064 F9). Between requests a child only
    READS the caches (`_caches_hold_their_schemes`: every entry present holds
    lexicons of the scheme it is keyed by, and no cache is keyed by a scheme
    beyond the two); it never builds one. So the first request under the other
    scheme builds that scheme's lexicons itself, inside a real request -- the
    path the meter_bands regression took -- instead of finding them primed by
    the check. Only after a scenario's LAST request does `_caches_agree`
    (which builds both schemes' lexicons to compare them) run.

    DURABLE ACKNOWLEDGEMENT (#721). Every Library request here is acknowledged
    as the Node adapter acknowledges it: each step's records are committed to
    a page the next step can read (`_DurableParent`). One more scenario runs
    the same analysis with a step boundary after every record and requires
    the same records and rows."""

    def _child(self, name):
        env = {**os.environ, _WARM_CHILD: "1"}
        r = subprocess.run([sys.executable, "-m", "unittest", "-v",
                            f"quality.test_reader.WarmWorkerBody.{name}"],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=1800)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-4000:])
        # It ran: a skip ("OK (skipped=1)") is not a pass.
        # REMOVED 2026-12-11: ~~"Ran 1 test" in the runner's output, ending
        # "OK"~~: repeated by this method's exit-code check above and its
        # one-peak-record check below; only `_report`, the last step of
        # every scenario, prints that record, and a skipped child prints none.
        peak = re.findall(r"^WARM_WORKER_PEAK_RSS (\{.*\})$", r.stdout, re.M)
        self.assertEqual(len(peak), 1, r.stdout[-2000:])
        rec = json.loads(peak[0])
        self.assertEqual((rec["scenario"], rec["guard_envelope_bytes"]), (name, 1 << 30))
        # A scenario with a Library analysis passed it through the guard.
        if rec["library_analyses"]:
            self.assertGreater(rec["guard_calls"], 0)
        self.assert_within_guard(rec)
        print(f"\n    [test-process isolation] {name}: child peak RSS (VmHWM) "
              f"{rec['peak_rss_bytes']:,} bytes ({rec['peak_rss_bytes'] / 2**20:.0f} MiB) "
              f"against the unchanged {rec['guard_envelope_bytes'] / 2**20:.0f} MiB guard; "
              f"guard checks passed {rec['guard_calls']}; {rec['python']}",
              file=sys.stderr, flush=True)

    def assert_within_guard(self, rec):
        """The child's peak resident memory is below the Library guard's
        UNCHANGED envelope (1 GiB, the value the child asserted it ran under);
        not a new threshold."""
        self.assertEqual(rec["guard_envelope_bytes"], 1 << 30)
        self.assertLess(rec["peak_rss_bytes"], rec["guard_envelope_bytes"],
                        f"{rec['scenario']}: child peak RSS {rec['peak_rss_bytes']:,} bytes is not "
                        f"below the unchanged {rec['guard_envelope_bytes']:,}-byte guard")

    def test_the_peak_assertion_refuses_a_peak_at_the_guard(self):
        """`assert_within_guard` fails a child whose peak reaches the guard."""
        rec = {"scenario": "x", "guard_envelope_bytes": 1 << 30, "peak_rss_bytes": 1 << 30}
        with self.assertRaises(AssertionError):
            self.assert_within_guard(rec)
        self.assert_within_guard({**rec, "peak_rss_bytes": (1 << 30) - 1})

    def test_a_legacy_lyrics_request_then_a_library_analysis(self):
        self._child("test_a_legacy_lyrics_request_then_a_library_analysis")

    def test_cold_a_legacy_lyrics_request_then_a_new_one(self):
        self._child("test_cold_a_legacy_lyrics_request_then_a_new_one")

    def test_cold_a_library_analysis_then_a_new_lyrics_request(self):
        self._child("test_cold_a_library_analysis_then_a_new_lyrics_request")

    def test_cold_a_library_analysis_then_a_legacy_lyrics_request(self):
        self._child("test_cold_a_library_analysis_then_a_legacy_lyrics_request")

    def test_a_new_lyrics_request_then_a_legacy_one(self):
        self._child("test_a_new_lyrics_request_then_a_legacy_one")

    def test_a_new_lyrics_request_then_a_library_analysis(self):
        self._child("test_a_new_lyrics_request_then_a_library_analysis")

    def test_a_library_analysis_resumes_at_every_step_boundary(self):
        self._child("test_a_library_analysis_resumes_at_every_step_boundary")


class _DurableParent:
    """The parent `run_reader` acknowledges to, as the Node adapter
    (`mcp/reader_job_store.js`) is: each checkpoint frame's records are
    committed to a content-addressed page before the ack names it in
    `added_page_paths`, and `run_reader` reads those pages back through
    `load_records`.

    That is the reader's contract (`AnalysisSession`: `load_records` yields
    the caller's committed records; each `step` keeps only its own
    uncommitted tail). An ack that commits nothing passes only while one
    step happens to hold both a whole-figure schema's last edge and its
    assembly; a step cut by its one-second deadline between them resumes
    with counts but no edges and refuses RESULT_EXPIRED (#721)."""

    def __init__(self, request_id, pages, commit=True):
        self.request_id, self.pages, self.commit = request_id, pages, commit
        self.records, self.frames, self._part, self._last = [], 0, "", None

    def write(self, text):
        self._part += text
        while "\n" in self._part:
            line, self._part = self._part.split("\n", 1)
            if line:
                self._last = line
        return len(text)

    def flush(self):
        pass

    def readline(self):
        frame, self._last = json.loads(self._last), None
        assert frame["id"] == self.request_id and frame["event"] == "reader_checkpoint", frame
        records = frame["data"]["records"]
        self.records.extend(records)
        self.frames += 1
        if not self.commit:
            # The acknowledgement the warm-worker test sent before #721.
            return json.dumps({"id": self.request_id, "event": "reader_ack", "continue": True}) + "\n"
        body = json.dumps({"instances": records}, ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8")
        page = self.pages / (hashlib.sha256(body).hexdigest() + ".json")
        page.write_bytes(body)
        return json.dumps({"id": self.request_id, "event": "reader_ack", "continue": True,
                           "added_page_paths": [str(page)]}) + "\n"


@unittest.skipUnless(os.environ.get(_WARM_CHILD) == "1",
                     "run in a process of its own by WarmWorker")
class WarmWorkerBody(unittest.TestCase):
    """The `WarmWorker` scenarios, each run by it in a fresh process."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        import library.analysis as LA
        # The Library guard is active, at the unchanged default envelope, and
        # can read this process's resident memory. Never raised here: an
        # environment that sets another envelope fails this assertion by name.
        envelope = int(os.environ.get("LIBRARY_READER_MAX_RSS_MIB", "1024")) * 1024 * 1024
        assert envelope == 1 << 30, f"LIBRARY_READER_MAX_RSS_MIB moves the guard: {envelope}"
        assert LA._reader_rss_bytes() is not None, "the guard cannot read resident memory"
        cls.guard_calls = [0]
        real_guard = LA._resource_guard

        def counted(phase, extra_bytes=0):
            cls.guard_calls[0] += 1
            return real_guard(phase, extra_bytes)
        cls._real_guard = real_guard
        LA._resource_guard = counted
        cwd = os.getcwd()
        spec = importlib.util.spec_from_file_location(
            "lyric_worker_under_test", ROOT.parent / "mcp" / "worker.py")
        cls.W = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.W)          # chdirs to lyric-harness
        os.chdir(cwd)
        cls.fx = json.loads((HERE / "fixtures" / "reader_v1_defer_states.json")
                            .read_text(encoding="utf-8"))
        batch = ROOT / "imports" / "gutenberg-next-ten" / "pronunciations" / "69378.json"
        payloads = json.loads(batch.read_text(encoding="utf-8"))
        # DERIVED 2026-12-11: ~~the payload with a line opening "U--h"~~, now
        # the first payload with a line holding a run of two or more hyphens
        # between letters: v2 splits that word in two (section 4), so the
        # declarations after it move.
        run = re.compile(r"[^\W\d_]-{2,}[^\W\d_]")
        cls.rows = next(p["pronunciations"] for p in payloads.values()
                        if any(run.search(r["line"]) for r in p["pronunciations"]))

    @classmethod
    def tearDownClass(cls):
        import library.analysis as LA
        LA._resource_guard = cls._real_guard

    def _report(self):
        """Print this child's peak resident memory for `WarmWorker`."""
        import platform
        peak = None
        for row in Path("/proc/self/status").read_text().splitlines():
            if row.startswith("VmHWM:"):
                peak = int(row.split()[1]) * 1024
        if peak is None:
            import resource
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        print("WARM_WORKER_PEAK_RSS " + json.dumps({
            "scenario": self._testMethodName, "peak_rss_bytes": peak,
            "guard_envelope_bytes": int(os.environ.get("LIBRARY_READER_MAX_RSS_MIB",
                                                       "1024")) * 1024 * 1024,
            "guard_calls": self.guard_calls[0],
            "library_analyses": getattr(self, "analyses", 0),
            "python": f"{platform.python_implementation()} {platform.python_version()}"}),
            flush=True)

    def _lyrics(self, state_text):
        """-> the `lyric result` of one revise request through `run_one`,
        resuming `state_text` (None: a new run)."""
        work = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, work, True)
        (work / "draft.txt").write_text("\n".join(self.fx["draft"]) + "\n", encoding="utf-8")
        if state_text is not None:
            (work / "state.json").write_text(state_text, encoding="utf-8")
        argv = [a.replace("<WORK>", str(work)) for a in self.fx["verb"]]
        code, out, _ = self.W.run_one(argv)
        self.assertEqual(code, 4, out[-600:])
        line = next(l for l in out.splitlines() if l.startswith("  lyric result: "))
        written = json.loads((work / "state.json").read_text(encoding="utf-8"))
        return json.loads(line[len("  lyric result: "):]), written

    def _library(self, cut=False, commit=True):
        """-> the rows one Library request bound, through `run_reader`,
        acknowledging every checkpoint as the durable parent does
        (`_DurableParent`). The records it committed are left in
        `self.committed`. `cut` stops every step after its first record, so a
        step boundary falls at every emission, including the one just before
        whole-figure assembly (#721). `commit=False` acknowledges without
        committing anything, to show that boundary needs the pages."""
        from unittest.mock import patch
        import library.analysis as LA
        made = []

        class Recording(LA.AnalysisSession):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                made.append(self)

            def step(self, budget_candidates=256, deadline=None, max_bytes=1048576):
                # A deadline already past: `step` stops once it holds a record.
                return super().step(budget_candidates, 0.0 if cut else deadline, max_bytes)
        lines = list(dict.fromkeys(r["line"] for r in self.rows))
        payload = {"source": {"reading_unit_id": "caller-owned-fixture:eng",
                              "reading_revision": "fixture-v1", "language": "eng",
                              "text": "\n".join(lines)},
                   "declarations": {"pronunciations": self.rows}, "requested": ["sound"]}
        pages = Path(tempfile.mkdtemp(prefix="reader-pages-"))
        self.addCleanup(__import__("shutil").rmtree, pages, True)
        parent = _DurableParent("r", pages, commit)
        saved = sys.stdin, sys.stdout
        sys.stdin = sys.stdout = parent
        try:
            with patch.object(LA, "AnalysisSession", Recording):
                result = self.W.run_reader(payload, "r")
        finally:
            sys.stdin, sys.stdout = saved
        self.assertEqual(result["status"], "complete")
        self.committed, self.steps = parent.records, parent.frames
        return made[0].phon.lexicon.pronunciations

    def _caches_agree(self):
        import quality.fit as FT
        import quality.lexicon_supplement as LS
        from quality.phonology import eng
        from quality.phonology import get as phonology
        self.assertEqual(LH.resolve_reader_scheme(None), "v2")
        self.assertFalse(LH._READER_SCHEME_DECLARED)
        for scheme, lex in eng._LEX.items():
            self.assertEqual(lex.reader_scheme, scheme)
        for key, lex in FT._LEX.items():
            if len(key) == 3:
                self.assertEqual(lex.reader_scheme, key[2])
        for key, lex in LS._SUPPLEMENTED.items():
            self.assertEqual(lex.reader_scheme, key[-1])
        for (scheme, aside), lex in eng._CUT_LEX.items():
            self.assertEqual((lex.reader_scheme, lex.strip_parens), (scheme, aside))
        import quality.meter_bands as MB
        for (mode, scheme), ph in MB._READERS.items():
            with LH.reader_scheme_scope(scheme):
                self.assertIs(MB.reader(mode), ph)
                fb = ph._fallback()
                self.assertEqual(fb.lex.reader_scheme, scheme, (mode, scheme))
        for scheme in LH.READER_SCHEMES:
            with LH.reader_scheme_scope(scheme):
                self.assertEqual(MB.reader(MB.ADOPTED_READER)._fallback().lex.reader_scheme,
                                 scheme)
        for scheme in LH.READER_SCHEMES:
            self.assertEqual(FT._english_lexicon(True, None, scheme).reader_scheme, scheme)
            with LH.reader_scheme_scope(scheme):
                self.assertEqual(eng._lexicon().reader_scheme, scheme)
                self.assertEqual(phonology("eng").reader_scheme, scheme)
        self.assertEqual(eng._lexicon().reader_scheme, "v2")

    def _caches_hold_their_schemes(self):
        """READ-ONLY: every lexicon cache entry that exists holds lexicons of
        the scheme it is keyed by, and no cache is keyed by a scheme beyond
        the two. Ownership only: it does not count entries (a key's other
        dimensions -- fallback, supplement version, aside rule -- can give a
        cache several entries per scheme).
        Builds nothing (no `eng._lexicon()`, `MB.reader`, `phonology` or
        `_fallback()` call), so the next request meets the caches exactly as
        the last one left them."""
        import quality.fit as FT
        import quality.lexicon_supplement as LS
        import quality.meter_bands as MB
        from quality.phonology import eng
        schemes = set(LH.READER_SCHEMES)
        self.assertEqual(LH.resolve_reader_scheme(None), "v2")
        self.assertFalse(LH._READER_SCHEME_DECLARED)
        self.assertLessEqual(set(eng._LEX), schemes)
        for scheme, lex in eng._LEX.items():
            self.assertEqual(lex.reader_scheme, scheme)
        for key, lex in FT._LEX.items():
            if len(key) == 3:
                self.assertIn(key[2], schemes)
                self.assertEqual(lex.reader_scheme, key[2])
        for key, lex in LS._SUPPLEMENTED.items():
            self.assertIn(key[-1], schemes)
            self.assertEqual(lex.reader_scheme, key[-1])
        for (scheme, aside), lex in eng._CUT_LEX.items():
            self.assertEqual((lex.reader_scheme, lex.strip_parens), (scheme, aside))
        for (mode, scheme), ph in MB._READERS.items():
            self.assertIn(scheme, schemes)
            fb = getattr(ph, "_fb", None)
            if fb is not None:
                # A fallback built so far reads through the lexicon it was
                # built on, never the other scheme's.
                built_on = getattr(fb[1], "lex", None)
                base = fb[0].cmu_lexicon() if hasattr(fb[0], "cmu_lexicon") else fb[0]
                self.assertEqual(built_on.reader_scheme, fb[0].reader_scheme, (mode, scheme))
                self.assertEqual(base.reader_scheme, fb[0].reader_scheme, (mode, scheme))

    def _rebound(self, bound):
        from quality.pronunciation import rebind_occurrences
        want = rebind_occurrences(self.rows, "v1", "v2", strip_parens=False)
        self.assertEqual([b["token"] for b in bound], [w["token"] for w in want])
        return sum(b["token"] != r["token"] for b, r in zip(bound, self.rows))

    def _analysed(self):
        """One Library analysis, through the guard: it rebinds and the guard
        was consulted (it is active, not bypassed)."""
        before = self.guard_calls[0]
        self.analyses = getattr(self, "analyses", 0) + 1
        moved = self._rebound(self._library())
        self.assertGreater(self.guard_calls[0], before)
        return moved

    def test_a_legacy_lyrics_request_then_a_library_analysis(self):
        legacy = self.fx["states"][0]["state"]
        rec, written = self._lyrics(legacy)
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v1", "v1"))
        self._caches_hold_their_schemes()
        moved = self._analysed()
        self.assertGreater(moved, 0)
        self._caches_hold_their_schemes()
        self._caches_agree()
        self._report()

    def test_a_new_lyrics_request_then_a_legacy_one(self):
        rec, written = self._lyrics(None)
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v2", "v2"))
        self._caches_hold_their_schemes()
        rec, written = self._lyrics(self.fx["states"][1]["state"])
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v1", "v1"))
        self._caches_hold_their_schemes()
        self.assertGreater(self._analysed(), 0)
        self._caches_hold_their_schemes()
        self._caches_agree()
        self._report()

    def test_a_new_lyrics_request_then_a_library_analysis(self):
        rec, written = self._lyrics(None)
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v2", "v2"))
        self._caches_hold_their_schemes()
        self.assertGreater(self._analysed(), 0)
        self._caches_hold_their_schemes()
        self._caches_agree()
        self._report()

    def test_a_library_analysis_resumes_at_every_step_boundary(self):
        """#721. The same analysis, once with the worker's own step deadlines
        and once with a boundary after every record, commits the same records
        and binds the same rows. The cut run crosses every resume point,
        including the step that first reaches whole-figure assembly, so it
        needs the edges earlier steps committed: a parent that acknowledged
        without committing would refuse it RESULT_EXPIRED."""
        bound = self._library()
        records, steps = self.committed, self.steps
        self.assertEqual(self._library(cut=True), bound)
        self.assertEqual(self.committed, records)
        self.assertGreater(self.steps, steps)
        # The cut run crosses a boundary only committed pages carry it over:
        # acknowledged without them, the same run refuses there. READ
        # 2026-12-11: ~~"RESULT_EXPIRED: committed whole-figure edges"~~, now
        # the program's own refusal (`analysis._RESULT_EXPIRED_EDGES`): six
        # other refusals share its code.
        import library.analysis as LA
        with self.assertRaisesRegex(ValueError, re.escape(LA._RESULT_EXPIRED_EDGES)):
            self._library(cut=True, commit=False)
        self.analyses = 3
        self._report()

    def _cold(self, scheme):
        """No lexicon of `scheme` is cached yet: its first use comes next."""
        from quality.phonology import eng
        self.assertNotIn(scheme, eng._LEX, f"{scheme} was primed before its first request")

    def test_cold_a_legacy_lyrics_request_then_a_new_one(self):
        rec, written = self._lyrics(self.fx["states"][0]["state"])
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v1", "v1"))
        self._caches_hold_their_schemes()
        self._cold("v2")
        rec, written = self._lyrics(None)
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v2", "v2"))
        self._caches_hold_their_schemes()
        self._caches_agree()
        self._report()

    def test_cold_a_library_analysis_then_a_new_lyrics_request(self):
        self.assertGreater(self._analysed(), 0)
        self._caches_hold_their_schemes()
        rec, written = self._lyrics(None)
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v2", "v2"))
        self._caches_hold_their_schemes()
        self._caches_agree()
        self._report()

    def test_cold_a_library_analysis_then_a_legacy_lyrics_request(self):
        self.assertGreater(self._analysed(), 0)
        self._caches_hold_their_schemes()
        rec, written = self._lyrics(self.fx["states"][1]["state"])
        self.assertEqual((rec["reader_scheme"], written["reader_scheme"]), ("v1", "v1"))
        self._caches_hold_their_schemes()
        self._caches_agree()
        self._report()


class NamedPlaceLookup(unittest.TestCase):
    """11. Identical cut, different lookup words (BB8 #519 6161601064, A.2).

    The cause, with the harness's own functions: under v1 `line_anchors`
    re-cuts the words before the last from their space-joined text, which
    joins an enclitic the printed line sets apart by punctuation to the word
    before it; v2 reads each token at its own position. The page's
    named-place notice fires on exactly that condition (`lyLineCutChanged`,
    `CMLyricTokens.v1GraderLookup`).

    Every line here is read from the English song collection when the test
    runs (`quality/named_place_lookup.py`) or built from words drawn by seed
    (`quality/corpus_lines.py`); none is copied into this file. The page
    check (`scripts/check_lyrics_page.js`, section 7) holds the page to the
    same lines over the whole collection."""

    @classmethod
    def setUpClass(cls):
        from quality import corpus_lines as CL
        from quality import named_place_lookup as NPL
        from quality.phonology import eng
        cls.NPL = NPL
        cls.lex = {}
        for scheme in LH.READER_SCHEMES:
            with LH.reader_scheme_scope(scheme):
                cls.lex[scheme] = eng._lexicon()
        cls.found = [line for _, line in NPL.lookup_differs_lines()]
        print(f"draw seed {CL.seed()}", file=sys.stderr)
        cls.drawn = [w["word"] for w in CL.draw_words(
            4, "reader/named-place", where=lambda w: w.isalpha() and w.islower())]

    def cut(self, line):
        old = LH._v1_token_spans(line, True)
        cur = [(t.text, tuple(tuple(p) for p in t.pieces))
               for t in LH.reader_line(line, True, scheme="v2").tokens]
        return old, cur

    def identical(self, line):
        old, cur = self.cut(line)
        return old is not None and [(t, tuple(map(tuple, p))) for t, p in old] == cur

    def recut_reads_differently(self, line):
        """Under the v1 dictionary: the words before the last, re-cut from
        their space-joined text, against the same words read in place."""
        prefix = LH._line_tokens_v1(line, True)[:-1]
        with LH.reader_scheme_scope("v1"):
            joined = self.lex["v1"].transcribe(" ".join(prefix), phrase_final=False)
            in_place = self.lex["v1"].transcribe_tokens(prefix, phrase_final=False)
        return joined[0] != in_place[0]

    def test_the_collection_lines_and_their_cause(self):
        """Every line of the collection the condition names cuts identically,
        and each word its lookup adds is an enclitic the cut kept apart,
        joined to the word before it."""
        self.assertTrue(self.found, "the collection holds no line the condition names")
        for line in self.found:
            self.assertTrue(self.identical(line), line)
            words = LH._line_tokens_v1(line, True)
            joins = {words[i] + words[i + 1] for i in range(len(words) - 1)
                     if words[i + 1].startswith("'")}
            added = [w for w in self.NPL.lookup_words(words) if w not in words]
            self.assertTrue(added, line)
            self.assertTrue(set(added) <= joins, (line, added))

    def test_an_enclitic_set_apart_changes_the_lookup_and_its_sounds(self):
        """Drawn words, an enclitic set apart from its host by punctuation:
        the cut is identical, the lookup joins the enclitic, and the v1
        dictionary reads the re-cut words differently from the same words in
        place, which is how the end binding can move."""
        # READ 2026-12-11: ~~the enclitic "'s"~~, now every enclitic the
        # reader declares (`ENCLITICS`).
        a, b, c, d = self.drawn
        for clitic in LH.ENCLITICS:
            line = f"{a} {b}, {clitic} {c} {d}"
            self.assertTrue(self.identical(line), line)
            self.assertTrue(self.NPL.lookup_differs(LH._line_tokens_v1(line, True)), line)
            self.assertIn(f"{b}{clitic}", self.NPL.lookup_words(LH._line_tokens_v1(line, True)))
            self.assertTrue(self.recut_reads_differently(line), line)

    def test_identical_cut_controls_do_not_fire(self):
        """The same drawn words, plain, with a possessive, and with a spaced
        enclitic (which the cut itself joins): nothing for the lookup to
        join, so the condition does not fire and the sounds do not move."""
        # READ 2026-12-11: ~~the enclitic "'s"~~, now every enclitic the
        # reader declares (`ENCLITICS`).
        a, b, c, d = self.drawn
        for clitic in LH.ENCLITICS:
            for line in (f"{a} {b} {c} {d}", f"{a} {b}{clitic} {c} {d}",
                         f"{a} {b} {clitic} {c} {d}"):
                self.assertTrue(self.identical(line), line)
                self.assertFalse(self.NPL.lookup_differs(LH._line_tokens_v1(line, True)), line)
                self.assertFalse(self.recut_reads_differently(line), line)


class HyphenatedWordsInANamedType(unittest.TestCase):
    """A hyphenated word whose every part is a dictionary word is read in the
    relations stream (the owner's ruling, 2026-11-23: "lift it"). Under v2 a
    line keeps such a word as one token; the stream looked the token up whole,
    found no entry and read nothing, so a named type at that line end was
    left unjudged. Read through `Lexicon.word_pieces`: where the parts stay
    apart, the word sounds as its parts in order, so it rhymes where its last
    part does; where they join to one dictionary spelling, it reads as that
    spelling. A part the dictionary lacks, and a numeral part, stay unread.

    Every witness is drawn by seed from the dictionary, and the stream's own
    verdict on the plain words decides which pairs rhyme."""

    RELATION = "perfect rhyme"

    @classmethod
    def setUpClass(cls):
        import random
        cls.rng = random.Random("hyphenated words in a named type")
        cls.lex = LH.Lexicon(reader_scheme="v2")
        entries = cls.lex.entries

        def stressed(w):
            return all(any(ph.endswith("1") for ph in r) for r in entries[w])

        # One reading each, so a part's sound is not a choice the test makes.
        cls.words = sorted(w for w, rs in entries.items()
                           if w.isalpha() and w.islower() and 3 <= len(w) <= 8
                           and len(rs) == 1 and stressed(w))

        def rime(w):
            r = entries[w][0]
            at = max(i for i, ph in enumerate(r) if ph.endswith("1"))
            return tuple(ph.rstrip("012") for ph in r[at:])

        cls.by_rime = {}
        for w in cls.words:
            cls.by_rime.setdefault(rime(w), []).append(w)
        cls.rime = staticmethod(rime)

    def verdict(self, lines):
        import quality.relations as RL
        import quality.revise as RV
        with LH.reader_scheme_scope("v2"):
            judge = RV.relation_phonology_for(self.lex)
            stream = RL.build_stream(list(lines), judge)
            return RL.line_pairs_for(RL.REGISTRY[self.RELATION], stream,
                                     keep_refusal=True,
                                     requested_pairs={(1, 2)}).verdict((1, 2))

    def partner(self, w):
        """A word that rhymes with `w` by the stream's own verdict, or None."""
        same = [c for c in self.by_rime.get(self.rime(w), ()) if c != w]
        self.rng.shuffle(same)
        x, y = self.rng.sample(self.words, 2)
        for c in same[:6]:
            if self.verdict((f"{x} {w}", f"{y} {c}")) is True:
                return x, y, c
        return None

    def test_a_word_whose_parts_stay_apart_rhymes_where_its_last_part_does(self):
        found = 0
        for _ in range(200):
            if found == 8:
                break
            a, b = self.rng.sample(self.words, 2)
            if self.lex.word_pieces(f"{a}-{b}") != [a, b]:
                continue
            got = self.partner(b)
            if got is None:
                continue
            x, y, c = got
            with self.subTest(word=f"{a}-{b}", partner=c):
                self.assertIs(self.verdict((f"{x} {a}-{b}", f"{y} {c}")), True)
            found += 1
        self.assertEqual(found, 8)

    def test_a_word_whose_parts_join_reads_as_the_joined_spelling(self):
        # The joined spellings are the ones `word_pieces` itself joins.
        entries = self.lex.entries
        pool = sorted(w for w in entries if w.isalpha() and w.islower() and len(w) >= 5)
        self.rng.shuffle(pool)
        found = 0
        for w in pool:
            if found == 4:
                break
            cuts = [k for k in range(2, len(w) - 1)
                    if self.lex.word_pieces(f"{w[:k]}-{w[k:]}") == [w]]
            if not cuts or not all(any(ph.endswith("1") for ph in r) for r in entries[w]):
                continue
            k = self.rng.choice(cuts)
            same = [c for c in self.words if c != w and any(
                self.rime(c) == tuple(ph.rstrip("012") for ph in r[max(
                    i for i, ph in enumerate(r) if ph.endswith("1")):])
                for r in entries[w])]
            if not same:
                continue
            x, y = self.rng.sample(self.words, 2)
            c = self.rng.choice(same)
            whole = self.verdict((f"{x} {w}", f"{y} {c}"))
            if whole is None:
                continue
            with self.subTest(word=f"{w[:k]}-{w[k:]}", partner=c):
                self.assertIs(self.verdict((f"{x} {w[:k]}-{w[k:]}", f"{y} {c}")), whole)
            found += 1
        self.assertEqual(found, 4)

    def test_a_part_the_dictionary_lacks_or_a_numeral_part_stays_unread(self):
        entries = self.lex.entries
        found = 0
        for _ in range(100):
            if found == 4:
                break
            a, b = self.rng.sample(self.words, 2)
            got = self.partner(b)
            if got is None:
                continue
            x, y, c = got
            nonword = "".join(self.rng.choice("bcdfghjklmnpqrstvwxz") for _ in range(6))
            while nonword in entries:
                nonword += self.rng.choice("bcdfghjklmnpqrstvwxz")
            for word in (f"{nonword}-{b}", f"{a}-{self.rng.randrange(2, 100)}"):
                with self.subTest(word=word):
                    self.assertIsNone(self.verdict((f"{x} {word}", f"{y} {c}")))
            found += 1
        self.assertEqual(found, 4)

    def said(self, parts, limit):
        """How many combinations of one reading per part one speaker could
        say (`Lexicon.accents_agree`), counted up to `limit`."""
        import itertools
        lex = self.lex
        per = [list(dict.fromkeys(tuple(r) for r in lex.pronunciation_variants(p)))
               for p in parts]
        agree = (c for c in itertools.product(*per)
                 if lex.accents_agree([(lex, p, list(r)) for p, r in zip(parts, c)]))
        return sum(1 for _ in itertools.islice(agree, limit))

    def compound_of(self, want):
        """A hyphenated word of dictionary words that `word_pieces` keeps
        apart, the dictionary lacks whole, and whose spoken combinations
        `want(count)` accepts; drawn by seed."""
        import quality.relations as RL
        lex, cap = self.lex, RL.READING_COMBO_CAP
        pool = sorted(w for w, rs in lex.entries.items()
                      if w.isalpha() and w.islower() and 3 <= len(w) <= 8
                      and len({tuple(r) for r in lex.pronunciation_variants(w)}) >= 2)
        for _ in range(2000):
            parts = self.rng.sample(pool, self.rng.randrange(2, 9))
            word = "-".join(parts)
            if lex.word_pieces(word) != parts or lex.pronunciation_variants(word):
                continue
            count = self.said(parts, cap + 1)
            if want(count):
                return word, parts, count
        self.fail("no compound drawn")

    def test_past_the_combination_cap_a_word_stays_unread_and_says_why(self):
        # The cap is the any-reading search's own (R2, 2026-11-23): past it
        # the word is not read under a sample of its combinations. The
        # combinations are the ones one speaker could say, as that search
        # combines readings.
        import quality.relations as RL
        from quality.phonology import UNREADABLE
        from quality.revise import relation_phonology_for
        cap = RL.READING_COMBO_CAP
        phon = relation_phonology_for(self.lex)
        with LH.reader_scheme_scope("v2"):
            word, parts, _ = self.compound_of(lambda n: n > cap)
            with self.subTest(word=word):
                self.assertIsNone(phon.read(word))
                self.assertEqual(phon.parses(word), [[]])
                status, note = phon.reading_status(word)
                self.assertEqual(status, UNREADABLE)
                # CODE AND VALUES 2026-12-11: ~~"more than {cap}
                # combinations"~~, now the status above and the values the
                # draw was built from: the drawn parts and the cap it passed.
                self.assertIn(str(cap), note)
                self.assertIn(", ".join(parts), note)
            # Under the cap the same kind of word is read, every combination.
            word, parts, count = self.compound_of(lambda n: 2 <= n <= cap)
            with self.subTest(word=word):
                self.assertIsNotNone(phon.read(word))
                self.assertEqual(len(phon.parses(word)), count)


#: Scheme v1's reading of pronoun-contraction lines, pinned from MAIN
#: (4def4c3f77's lyric tree, before the pronunciation batch), not from this
#: tree: copy `_v1_contraction_lines`, `_v1_reading_digest` and
#: `_v1_meter_digest` below into a file in that tree's lyric-harness
#: directory and print the three values (review of #913, 2026-11-26; the
#: batch's weak-contraction sets had reached v1). A third reader of the weak
#: sets, or anything else that moves v1 on these lines, fails here. That
#: tree has no v2 weak sets: pass `_contraction_parts()` read on this tree
#: to `_v1_contraction_lines` there.
V1_CONTRACTION_LINES = 300
V1_READING_DIGEST = (
    "2dc4383451b8cec32c09a6b60171207fe3393c0976c29275a4f85c14275547a6")
V1_METER_DIGEST = (
    "ef7228d5a6efa2443ce09f4c630a1fd019f5206c1f55c50fda3e3bf8e1b829ea")


def _contraction_parts():
    """-> (hosts, endings) of a pronoun + auxiliary contraction: the hosts of
    the contractions scheme v2 adds to the weak sets (`WEAK_ALWAYS_V2` and
    `WEAK_NONFINAL_V2` less v1's `WEAK_ALWAYS` and `WEAK_NONFINAL`), and the
    enclitics the reader declares (`ENCLITICS`) less their apostrophe."""
    added = ((LH.WEAK_ALWAYS_V2 | LH.WEAK_NONFINAL_V2)
             - (LH.WEAK_ALWAYS | LH.WEAK_NONFINAL))
    return (sorted({w.split("'")[0] for w in added}),
            sorted(e.lstrip("'") for e in LH.ENCLITICS))


def _v1_contraction_lines(seed="scheme v1 is frozen on contraction lines",
                          n=150, parts=None):
    """-> a seeded draw of corpus lines with a pronoun + auxiliary
    contraction: `n` written joined (`they're`) and `n` with a space before
    the apostrophe (`they 're`). A line opening with `-` is left out: the
    meter verb would read it as a flag."""
    import glob
    import random
    # READ 2026-12-11: ~~the typed hosts i|you|he|she|we|they|it and
    # endings re|s|ll|d|ve|m~~, now the program's own sets
    # (`_contraction_parts`): the same seven hosts and six endings, so the
    # draw and its pinned digests are unchanged.
    hosts, endings = parts or _contraction_parts()
    host = "|".join(map(re.escape, hosts))
    ending = "|".join(map(re.escape, endings))
    joined = re.compile(rf"\b({host})['\u2019]({ending})\b", re.I)
    spaced = re.compile(rf"\b({host}) ['\u2019]({ending})\b", re.I)
    paths = sorted(glob.glob("corpus/song/*.txt")) + ["corpus/sonnets.txt",
                                                      "corpus/whitman.txt"]
    seen, one, two = set(), [], []
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        for line in text.split("\n"):
            if not line.strip() or line.lstrip().startswith("-") or line in seen:
                continue
            seen.add(line)
            if spaced.search(line):
                two.append(line)
            elif joined.search(line):
                one.append(line)
    rng = random.Random(seed)
    return (rng.sample(one, min(n, len(one)))
            + rng.sample(two, min(n, len(two))))


def _v1_reading_digest(lines):
    """sha256 of v1's stress string and end anchors, line by line."""
    lex = LH.Lexicon(reader_scheme="v1")
    out = []
    for line in lines:
        ph, _, _ = lex.transcribe(line)
        stress = "".join(p[-1] for p in ph if p[-1:].isdigit())
        ancs = LH.line_anchors(lex, line)[0]
        out.append([stress, [[[s["nucleus"], s["stress"]] for s in a]
                             for a in ancs]])
    return hashlib.sha256(json.dumps(out).encode()).hexdigest()


def _v1_meter_digest(lines):
    """-> (lines reported, sha256 of the stress column) of the `meter` verb
    under `--reader-scheme=v1`, the call the review named."""
    got = subprocess.run([sys.executable, "lyric_harness.py",
                          "--reader-scheme=v1", "meter", "//", *lines],
                         capture_output=True, text=True, timeout=1200).stdout
    col = [re.search(r"stress (\S*)", line).group(1)
           for line in got.splitlines()
           if re.match(r"\s+L\d+ ", line) and "stress" in line]
    return len(col), hashlib.sha256("\n".join(col).encode()).hexdigest()


class SchemeV1IsFrozenOnContractionLines(unittest.TestCase):
    """v1 reads a pronoun contraction as main does: its stress, its end
    anchors and the meter verb's stress column, on a seeded corpus draw."""

    @classmethod
    def setUpClass(cls):
        cls.cwd = os.getcwd()
        os.chdir(ROOT)
        cls.lines = _v1_contraction_lines()

    @classmethod
    def tearDownClass(cls):
        os.chdir(cls.cwd)

    def test_the_draw_is_the_pinned_one(self):
        self.assertEqual(len(self.lines), V1_CONTRACTION_LINES)

    def test_stress_and_end_anchors_are_mains(self):
        self.assertEqual(_v1_reading_digest(self.lines), V1_READING_DIGEST)

    def test_the_meter_verb_is_mains(self):
        self.assertEqual(_v1_meter_digest(self.lines),
                         (V1_CONTRACTION_LINES, V1_METER_DIGEST))


class MirrorFixture(unittest.TestCase):
    """10. The website mirror's agreement fixture is what the reader returns."""

    def test_mirror_fixture_is_fresh(self):
        path = ROOT / RC.MIRROR_FIXTURE
        want = json.dumps(RC.mirror_fixture(), ensure_ascii=False, separators=(",", ":")) + "\n"
        self.assertTrue(path.read_text(encoding="utf-8") == want,
                        "rebuild: python3 quality/reader_cases.py --write")


# THE MARKED-LETTER FOLD (scheme v2, 2026-11-27). The words are drawn from the
# dictionary with a seed and the marks are put on them here, so no test names
# a word the reader must accept. NFC composes a mark onto its letter where a
# precomposed letter exists and leaves it combining where none does; the
# reader reads both alike (section 5), so the draw does not care which.
_ACUTE, _GRAVE, _UMLAUT, _HAT, _TILDE, _CEDILLA, _RING = (
    "́", "̀", "̈", "̂", "̃", "̧", "̊")
_FOLDING_MARKS = (_ACUTE, _UMLAUT, _HAT, _CEDILLA, _RING)


def _marked(word, i, mark):
    return unicodedata.normalize("NFC", word[:i + 1] + mark + word[i + 1:])


def _ends_in_vowel(phones):
    return bool(phones) and phones[-1][-1].isdigit()


class MarkedLetters(unittest.TestCase):
    """A letter carrying a mark is read through its plain spelling, and the
    fold says no where the mark says the plain spelling is another word."""

    @classmethod
    def setUpClass(cls):
        import random
        cls.lex = LH.Lexicon(reader_scheme="v2")
        cls.v1 = LH.Lexicon(reader_scheme="v1")
        words = sorted(w for w in cls.lex.entries
                       if len(w) >= 4 and w.isascii() and w.isalpha())
        cls.rng = random.Random("marked letters")
        cls.words = words
        cls.draw = cls.rng.sample(words, 400)

    def _inner(self, word):
        """-> an index the fold reads plainly: not the last letter, not the e
        of a final -ed, not the letter before a final s."""
        n = len(word)
        bad = {n - 1}
        if word.endswith("ed"):
            bad.add(n - 2)
        if word.endswith("s"):
            bad.add(n - 2)
        return [i for i in range(n) if i not in bad]

    def test_an_inner_mark_reads_as_the_plain_word(self):
        checked = 0
        for word in self.draw:
            i = self.rng.choice(self._inner(word))
            marked = _marked(word, i, self.rng.choice(_FOLDING_MARKS))
            plain = self.lex.pronunciation_variants(word)
            self.assertEqual(self.lex.pronunciation_variants(marked), plain, marked)
            self.assertEqual(self.lex.transcribe_word(marked), (list(plain[0]), False), marked)
            checked += 1
        self.assertEqual(checked, len(self.draw))

    def test_a_grave_mark_inside_a_word_is_refused(self):
        # A grave marks a letter sounded where the plain spelling is silent
        # about it; the plain entry cannot say which reading that is.
        for word in self.draw[:100]:
            marked = _marked(word, self.rng.choice(self._inner(word)), _GRAVE)
            self.assertEqual(self.lex.pronunciation_variants(marked), [], marked)
            self.assertEqual(self.lex.transcribe_word(marked), ([], True), marked)

    def _final_e(self, keep):
        return [w for w in self.words if w.endswith("e")
                and keep([_ends_in_vowel(p) for p in self.lex.entries[w]])]

    def test_a_marked_final_vowel_with_no_sounded_reading_is_refused(self):
        silent = self._final_e(lambda ends: not any(ends))
        self.assertGreater(len(silent), 1000)
        for word in self.rng.sample(silent, 300):
            for mark in (_ACUTE, _UMLAUT, _GRAVE):
                marked = _marked(word, len(word) - 1, mark)
                self.assertEqual(self.lex.pronunciation_variants(marked), [], marked)
                self.assertEqual(self.lex.transcribe_word(marked), ([], True), marked)

    def test_a_marked_final_vowel_keeps_only_its_sounded_readings(self):
        sounded = self._final_e(any)
        self.assertGreater(len(sounded), 50)
        mixed = 0
        for word in sounded:
            marked = _marked(word, len(word) - 1, self.rng.choice((_ACUTE, _UMLAUT)))
            want = [list(p) for p in self.lex.entries[word] if _ends_in_vowel(p)]
            self.assertEqual(self.lex.pronunciation_variants(marked), want, marked)
            mixed += len(want) < len(self.lex.entries[word])
        self.assertGreater(mixed, 0)

    def test_the_plural_of_a_marked_final_vowel_is_guarded_on_its_stem(self):
        # The plain plural is often a dictionary word of its own; it never
        # answers for the marked one. The stem's sounded readings do.
        refused = kept = 0
        for word in self._final_e(lambda ends: True):
            if word + "s" not in self.lex.entries:
                continue
            marked = _marked(word, len(word) - 1, _ACUTE)
            stem = [list(p) for p in self.lex.entries[word] if _ends_in_vowel(p)]
            want = [p + LH.plural_s_tail(p) for p in stem]
            for spelled in (marked + "s", marked + "'s"):
                self.assertEqual(self.lex.pronunciation_variants(spelled), want, spelled)
            refused += not want
            kept += bool(want)
        self.assertGreater(refused, 100)
        self.assertGreater(kept, 10)

    def test_a_marked_e_in_a_final_ed_is_sounded(self):
        # FIX PASS, 2026-12-07 (R2's r11). ~~A marked -ed kept the plain
        # readings that end in a vowel and D~~: that kept vowed V AW1 D,
        # whose vowel is the stem's, so vowèd read one syllable, the plain
        # word's. The -ed a poet marks is sung as a syllable of its own: a
        # reading that already sounds it (an unstressed IH, EH or AH, then
        # D; AH after a stem spelled with a final r is that stem's -er
        # without its r) is kept, and one that ends in D or T without
        # sounding it ends in IH0 D instead. A word with no vowel letter
        # before its -ed (bed) keeps the old rule.
        def sounded(p, word):
            if len(p) < 2 or p[-1] != "D":
                return False
            base = word[:-2]
            if len(base) >= 2 and (base[-1] in "td" or (
                    base[-1] == "r" and base[-2] not in "aeiouy")):
                # t, d or consonant + r: the -ed can only be its own
                # syllable, so any vowel before the D is it
                return p[-2][-1].isdigit()
            return (p[-2] in ("IH0", "EH0", "AH0")
                    and not (p[-2] == "AH0" and base.endswith("r")))

        def vowels(p):
            return sum(ph[-1].isdigit() for ph in p)

        gained = kept = old_rule = 0
        for word in self.words:
            if not word.endswith("ed"):
                continue
            prons = self.lex.entries[word]
            marked = _marked(word, len(word) - 2, self.rng.choice((_GRAVE, _ACUTE)))
            got = self.lex.pronunciation_variants(marked)
            if not any(c in "aeiouy" for c in word[:-2]):
                want = [list(p) for p in prons
                        if len(p) >= 2 and p[-1] == "D" and p[-2][-1].isdigit()]
                self.assertEqual(got, want, marked)
                old_rule += 1
                continue
            want = []
            for p in prons:
                if sounded(p, word):
                    q = list(p)
                elif p and p[-1] in ("D", "T"):
                    q = list(p[:-1]) + ["IH0", "D"]
                else:
                    continue
                if q not in want:
                    want.append(q)
            self.assertEqual(got, want, marked)
            self.assertTrue(all(sounded(q, word) for q in got), marked)
            if prons and not any(sounded(p, word) for p in prons):
                self.assertTrue(got and min(vowels(q) for q in got)
                                == min(vowels(p) for p in prons) + 1, marked)
                gained += 1
            elif got:
                kept += 1
        self.assertGreater(gained, 1000)
        self.assertGreater(kept, 100)
        self.assertGreater(old_rule, 0)

    def test_a_marked_ed_the_spelling_already_sounds_keeps_its_readings(self):
        # 3PO's review of #1071, the independent control: where SPELLING
        # alone makes English sound the -ed (a stem ending in t or d, as in
        # wanted; or in a consonant then r, as in sacred), and every plain
        # dictionary reading ends in a vowel then D, marking the e adds
        # nothing: the marked word reads exactly as the plain word. This
        # reads the dictionary and the spelling only, not the rule above.
        checked = 0
        for word in self.words:
            base = word[:-2]
            if not word.endswith("ed") or len(base) < 2:
                continue
            if not (base[-1] in "td"
                    or (base[-1] == "r" and base[-2] not in "aeiouy")):
                continue
            if not any(c in "aeiouy" for c in base):
                continue
            prons = [list(p) for p in self.lex.entries[word]]
            if not all(len(p) >= 2 and p[-1] == "D" and p[-2][-1].isdigit()
                       for p in prons):
                continue
            marked = _marked(word, len(word) - 2, _GRAVE)
            got = self.lex.pronunciation_variants(marked)
            self.assertEqual(sorted(map(tuple, got)), sorted(set(map(tuple, prons))),
                             marked)
            checked += 1
        self.assertGreater(checked, 1000)

    def test_a_tilde_on_an_inner_letter_but_n_reads_as_the_plain_word(self):
        checked = 0
        for word in self.draw:
            spots = [i for i in self._inner(word) if word[i] != "n"]
            if not spots:
                continue
            marked = _marked(word, self.rng.choice(spots), _TILDE)
            self.assertEqual(self.lex.pronunciation_variants(marked),
                             self.lex.pronunciation_variants(word), marked)
            checked += 1
        self.assertGreater(checked, 300)

    def test_an_n_with_a_tilde_keeps_only_its_n_y_readings(self):
        def ny(p):
            return any(a == "N" and b == "Y" for a, b in zip(p, p[1:]))
        refused = kept = narrowed = 0
        for word in self.draw:
            spots = [i for i in self._inner(word) if word[i] == "n"]
            if not spots:
                continue
            marked = _marked(word, self.rng.choice(spots), _TILDE)
            want = [list(p) for p in self.lex.entries[word] if ny(p)]
            self.assertEqual(self.lex.pronunciation_variants(marked), want, marked)
            refused += not want
            kept += bool(want)
        for word in self.words:
            prons = self.lex.entries[word]
            spots = [i for i in self._inner(word) if word[i] == "n"]
            if spots and any(map(ny, prons)) and not all(map(ny, prons)):
                marked = _marked(word, spots[0], _TILDE)
                self.assertEqual(self.lex.pronunciation_variants(marked),
                                 [list(p) for p in prons if ny(p)], marked)
                narrowed += 1
        self.assertGreater(refused, 50)
        self.assertGreater(narrowed, 10)

    def test_a_folded_reading_is_a_named_rule_and_a_dictionary_choice(self):
        for word in self.draw[:60]:
            marked = _marked(word, self.rng.choice(self._inner(word)), _ACUTE)
            for phones in self.lex.pronunciation_variants(marked):
                self.assertEqual(self.lex.reading_source(marked, phones),
                                 "rule:marked_letter_fold", marked)
            self.assertEqual(self.lex.dictionary_readings(marked),
                             self.lex.pronunciation_variants(marked), marked)
        # A reading the fold turned away is not offered as a dictionary one.
        mixed = [w for w in self._final_e(any) if not all(
            _ends_in_vowel(p) for p in self.lex.entries[w])]
        for word in mixed:
            marked = _marked(word, len(word) - 1, _ACUTE)
            for phones in self.lex.entries[word]:
                if not _ends_in_vowel(phones):
                    self.assertIsNone(self.lex.reading_source(marked, phones), marked)
                    self.assertNotIn(list(phones), self.lex.dictionary_readings(marked))

    def test_the_supplemented_lexicon_folds_alike(self):
        import quality.lexicon_supplement as LS
        sup = LS.SupplementedLexicon(version=LS.canonical_version("v2"), reader_scheme="v2")
        for word in self.draw[:80]:
            if sup.pronunciation_variants(word) != self.lex.pronunciation_variants(word):
                continue
            marked = _marked(word, self.rng.choice(self._inner(word)), _UMLAUT)
            self.assertEqual(sup.pronunciation_variants(marked),
                             self.lex.pronunciation_variants(marked), marked)
            self.assertEqual(sup.dictionary_readings(marked),
                             self.lex.dictionary_readings(marked), marked)

    def test_a_line_reads_its_marked_word_and_keeps_its_spans(self):
        # A mark NFC composes onto its letter: the line's cut keeps a mark it
        # cannot compose apart from the word, in both schemes, which is the
        # token cut's business and not the fold's.
        checked = 0
        for word in self.draw:
            spots = [(i, m) for i in self._inner(word) for m in _FOLDING_MARKS
                     if len(_marked(word, i, m)) == len(word)]
            if not spots:
                continue
            marked = _marked(word, *self.rng.choice(spots))
            checked += 1
            line = f"{self.rng.choice(self.draw)} {marked}"
            phones, words, oov = self.lex.transcribe(line)
            self.assertEqual(oov, [], line)
            self.assertEqual(words[-1], marked, line)
            tok = LH.reader_line(line).tokens[-1]
            self.assertEqual(tok.text, marked)
            self.assertEqual("".join(line[a:b] for a, b in tok.pieces), marked)
        self.assertGreater(checked, 300)

    def test_scheme_v1_is_untouched(self):
        for word in self.draw[:60]:
            marked = _marked(word, self.rng.choice(self._inner(word)), _ACUTE)
            self.assertEqual(self.v1.pronunciation_variants(marked), [], marked)
            self.assertEqual(self.v1.transcribe_word(marked), ([], True), marked)

    def test_a_marked_spelling_ends_as_its_plain_spelling(self):
        # The spelled ending (the same-spelled-ending ban, the capacity
        # table's spelling classes) is read over the plain spelling too, so
        # a mark never makes a spelling class of its own.
        from quality import letter_sound as LS
        from quality.revise import Reviser
        rv = Reviser(self.lex)
        for word in self.draw[:120]:
            i = self.rng.randrange(len(word))
            marked = _marked(word, i, self.rng.choice(_FOLDING_MARKS))
            self.assertEqual(LS.letters_of(marked), word, marked)
            self.assertEqual(LH.spelled_rime(marked), LH.spelled_rime(word),
                             marked)
            j = self.rng.choice(self._inner(word))
            inner = _marked(word, j, self.rng.choice(_FOLDING_MARKS))
            self.assertEqual(rv._spelled_rime(inner), rv._spelled_rime(word),
                             inner)
        # FIXED 2026-12-11: ~~("caf\u00e9s", "cafes"), ("caf\u00e9",
        # "cafe")~~, now EVERY dictionary word ending in e, marked on that e,
        # and every one ending in es, marked on the e before its s: the two
        # places the inner draw above leaves out of the reviser's check.
        import random
        from quality import corpus_lines as CL
        rng = random.Random(f"{CL.seed()}/reader/marked-ends")
        checked = 0
        for word in self.words:
            for i in ([len(word) - 1] if word.endswith("e") else []) + (
                    [len(word) - 2] if word.endswith("es") else []):
                marked = _marked(word, i, rng.choice(_FOLDING_MARKS))
                self.assertEqual(LH.spelled_rime(marked), LH.spelled_rime(word), marked)
                self.assertTrue(rv._spelled_rime(marked).isascii(), marked)
                checked += 1
        self.assertGreater(checked, 15000)
        # A non-English pair, left as typed (the owner's rule): a grave on
        # the e before a final s.
        for marked, plain in (("tr\u00e8s", "tres"),):
            self.assertEqual(LH.spelled_rime(marked), LH.spelled_rime(plain))
            self.assertTrue(rv._spelled_rime(marked).isascii(), marked)

    def test_a_letter_with_no_decomposition_is_not_folded(self):
        # NFD gives some letters no mark to remove (a stroke, a barred or
        # dotless letter, a sharp s): they stay letters of their own.
        from_unicode = [chr(c) for c in range(0x00C0, 0x0250)
                        if chr(c).isalpha() and chr(c).islower()
                        and unicodedata.normalize("NFD", chr(c)) == chr(c)]
        self.assertTrue(from_unicode)
        for word in self.draw[:40]:
            i = self.rng.choice(self._inner(word))
            spelled = word[:i] + self.rng.choice(from_unicode) + word[i + 1:]
            self.assertEqual(self.lex.pronunciation_variants(spelled), [], spelled)



class ASungAdLibIsNotTheEndWord(unittest.TestCase):
    """FIX PASS, 2026-12-08 (R2's r16; the owner's decision 5 of 4 Dec, #665,
    and his words: "ad libs are sung they just don't always count as the end
    rhyme"). Where parentheses are read as sung (`strip_parens=False`,
    `--voices`), a parenthetical that closes the line stays in the line's
    words but is not its end word: the end rhyme is on the word before it.
    A line that is nothing but a parenthetical keeps its own last word.

    Drawn: rhyming pairs of lines (`corpus_lines.draw_pairs`), and for each
    pair two drawn words whose end keys match neither the lines' nor each
    other's, set in parentheses at the end of one line each: an end rhyme
    read on the ad-libs fails."""

    @classmethod
    def setUpClass(cls):
        from quality import corpus_lines as CL
        from quality.revise import Reviser
        cls.CL = CL
        cls.lex = LH.Lexicon(strip_parens=False)
        cls.reviser = Reviser(cls.lex)
        pairs = CL.draw_pairs(6, "reader/sung-adlib",
                              where=CL.filter_from("4-8", plain=True, is_readable=True,
                                                     keyed=True))
        words = [w["word"] for w in CL.draw_words(
            60, "reader/sung-adlib/word",
            where=CL.filter_from(plain=True, is_readable=True, keyed=True))]
        cls.cases = []
        for a, b in pairs:
            key = CL.end_key(a, "rhyme")
            first = next(w for w in words
                         if CL.end_key(w, "rhyme") not in (None, key))
            second = next(w for w in words if CL.end_key(w, "rhyme") not in (
                None, key, CL.end_key(first, "rhyme")))
            cls.cases.append((a, b, first, second))

    def test_the_end_word_is_before_the_ad_lib(self):
        for a, _b, other, _second in self.cases:
            line = f"{a} ({other})"
            self.assertEqual(LH.raw_final_token(line, False),
                             LH.raw_final_token(a, False), line)
            _anchors, label, _oov = LH.line_anchors(self.lex, line)
            self.assertEqual(label, LH.raw_final_token(a, False), line)
            # sung: the ad-lib's word is still a word of the line
            self.assertEqual(LH.line_tokens(line, False)[-1].lower(),
                             other.lower(), line)

    def test_a_rhyme_before_the_ad_lib_holds(self):
        from quality.schemes import mandate
        m = mandate("AA", n_lines=2, default_relation="schema:perfect rhyme")
        for a, b, first, second in self.cases:
            plain = self.reviser.grade([a, b], m)
            sung = self.reviser.grade([f"{a} ({first})", f"{b} ({second})"], m)
            self.assertEqual(len(plain["violations"]), 0, (a, b))
            self.assertEqual(len(sung["violations"]), 0, (a, b, first, second))

    def test_every_end_word_reader_agrees(self):
        # The slot and catalog-grading paths each name the end word on their
        # own; each names the word before the ad-lib, the one the line
        # without it ends on. (The library analysis's is checked in
        # `library/test_analysis.py`, `ASungAdLibIsNotTheEndWord`, whose
        # process already holds that module.)
        from quality import slots as SL
        from quality.catalog_grading import _reading
        slot = SL.parse_slot("1.endword")
        for a, b, first, second in self.cases:
            for bare, sung in ((a, f"{a} ({first})"), (b, f"{b} ({second})")):
                self.assertEqual(SL.resolve(self.lex, sung, slot)[1],
                                 SL.resolve(self.lex, bare, slot)[1], sung)
                self.assertEqual(_reading(self.lex, sung).get("rhymeOptions"),
                                 _reading(self.lex, bare).get("rhymeOptions"), sung)

    def test_a_line_that_is_only_an_ad_lib_keeps_its_last_word(self):
        for a, _b, _first, _second in self.cases:
            line = f"({a})"
            self.assertEqual(LH.raw_final_token(line, False),
                             LH.raw_final_token(a, False), line)


class APastedLyricKeepsItsHashAndBracketRows(unittest.TestCase):
    """FIX PASS, 2026-12-07 (R2's r12; the owner's decision of 4 Dec, #665
    point 3). A pasted lyric keeps and reads a row that opens on `#` or `[`;
    only a row that is one whole bracket (a section marker) or a `---` rule
    is set aside, and a label is not sung while the rest of its row is read. Before this, the connector read a paste as
    the collection's `source` format, which dropped every such row whole.

    Every sung row is a drawn line. Every marker and label is built from the
    declared vocabulary itself (`grid`'s popular-song section names,
    `pasted_reader.PASTED_LABELS`), picked by seed."""

    @classmethod
    def setUpClass(cls):
        import random
        from quality import corpus_lines as CL
        from quality import grid as GR
        from quality import pasted_reader as LR
        cls.LR = LR
        rng = random.Random(f"{CL.seed()}/reader/pasted-rows")
        names = sorted(n for t, n in GR.SECTION_FUNCTION_NAMES
                       if t == "popular_song" and n.isalpha())
        labels = sorted(LR.PASTED_LABELS)
        drawn = CL.lines(8, "reader/pasted-rows",
                         CL.filter_from("4-7", plain=True, is_readable=True))
        who = CL.draw_words(1, "reader/pasted-rows/who")[0]["word"]
        a, b, c, d, e, f, g, h = drawn
        n1, n2, n3, n4 = (rng.choice(names) for _ in range(4))
        label = rng.choice(labels)
        # GENERATED 2026-12-11: ~~the typed counts " 2", " x2" and " 1"~~,
        # now seeded numbers in the same marker shapes.
        k2, k3, k4 = (rng.randrange(1, 10) for _ in range(3))
        # (row as pasted, what a paste sings of it, or None when set aside)
        cls.rows = [
            (f"[{n1.title()}]", None),
            (a, a),
            (f"#{b}", f"#{b}"),
            (f"[{label.title()}] {c}", c),
            (f"[{n2.title()} {k2}]", None),
            # A row that is one whole bracket stays a marker here; whether
            # a sung echo in brackets is sung is still open (#1073, r16,
            # covers parentheses only).
            (f"[{d}]", None),
            # A label that leaves one whole bracket leaves a sung row, read
            # as its words, never as a marker (3PO on #1072: as `[words]`
            # the tools the recovered lines go to dropped it).
            (f"[{label.title()}] [{h}]", h),
            (f"[{n3.title()} x{k3}]", None),
            (f"{e} [{label}]", e),
            (f"[{n4.title()} {k4}: {who}]", None),
            (f"[{n1.title()}] {f}", f),
            ("---", None),
            (g, g),
        ]
        cls.dir = tempfile.mkdtemp()
        cls.path = os.path.join(cls.dir, "pasted.txt")
        with open(cls.path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(r for r, _ in cls.rows) + "\n")
        cls.sung = [want for _, want in cls.rows if want is not None]

    def test_a_paste_sings_its_hash_and_bracket_rows(self):
        self.assertEqual(LH.load_draft_lines(self.path, input_format="pasted"),
                         self.sung)

    def test_a_cue_row_is_no_section_boundary(self):
        # 3PO on #1072: a row holding only performance directions
        # (`[Spoken] [Repeat]`, or one alone) is set aside but is no section
        # mark. Between two lines of a verse it leaves one verse: the same
        # sung lines, numbered alike, and the same two sections as the paste
        # without it.
        import random
        from quality import corpus_lines as CL
        from quality import grid as GR
        from quality.recover import recover_file
        rng = random.Random(f"{CL.seed()}/reader/pasted-cues")
        names = sorted(n for t, n in GR.SECTION_FUNCTION_NAMES
                       if t == "popular_song" and n.isalpha())
        first, second = rng.sample(names, 2)
        cue_a, cue_b = rng.sample(sorted(self.LR.PASTED_LABELS), 2)
        w, x, y, z = CL.lines(4, "reader/pasted-cues",
                              CL.filter_from("4-7", plain=True, is_readable=True))
        control = [f"[{first.title()}]", w, x, f"[{second.title()}]", y, z]
        def read(rows):
            path = os.path.join(self.dir, "cues.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(rows) + "\n")
            rec = recover_file(path, input_format="pasted")
            return (LH.load_draft_lines(path, input_format="pasted"),
                    [(sec["name"], sec["lines"]) for sec in rec["sections"]],
                    [(n, rows_) for n, rows_ in self.LR.pasted_sections(path)],
                    rec.sung_lines,
                    [r["kind"] for r in rec.set_aside])
        want = read(control)
        self.assertEqual(want[1], [(first.title(), 2), (second.title(), 2)])
        for cue in (f"[{cue_a.title()}] [{cue_b.title()}]", f"[{cue_a.title()}]"):
            got = read(control[:2] + [cue] + control[2:])
            self.assertEqual(got[:4], want[:4], cue)
            self.assertEqual(got[4], ["apparatus", "cue", "apparatus"], cue)

    def test_every_pasted_route_numbers_the_same_sung_rows(self):
        from quality.recover import recover_file
        rec = recover_file(self.path, input_format="pasted")
        self.assertEqual(rec.sung_lines, self.sung)
        set_aside = [r["row"] for r in rec.set_aside]
        self.assertEqual(set_aside, [i + 1 for i, (_, want) in enumerate(self.rows)
                                     if want is None])
        starts = LH._printed_paragraph_starts(self.path, "pasted")
        self.assertEqual(len(starts), len(self.sung))

    def test_the_two_old_readings_are_unchanged(self):
        # literal keeps every nonblank row as written; source is the
        # collection's reader and drops every # and [ row (controls).
        self.assertEqual(LH.load_draft_lines(self.path, input_format="literal"),
                         [r for r, _ in self.rows])
        source = LH.load_draft_lines(self.path, input_format="source")
        self.assertFalse(any(r.startswith(("#", "[", "---")) for r in source))
        self.assertLess(len(source), len(self.sung))


if __name__ == "__main__":
    coordinate = os.environ.get("TEST_READER_SHARD", "").strip()
    if coordinate:
        sys.path.insert(0, str(ROOT.parent))
        from scripts.run_unittest import main
        sys.exit(main(["--module=quality.test_reader", "--shard=" + coordinate]))
    unittest.main()
