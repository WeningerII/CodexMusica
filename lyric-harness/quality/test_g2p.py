#!/usr/bin/env python3
"""Regressions for quality/g2p.py — known gap 1's fallback, and its costs.

WHAT THIS FILE IS FOR

`quality/g2p.py` replaces refusals with answers, which is the most dangerous
kind of change this repo can make: a refusal is visible and a wrong answer is
not. So the tests here are not "does it read this one word". They are:

  1. the tripwire — the fallback is OFF unless asked for (~~and OFF
     reproduces the battery exactly~~: the battery was deleted 2026-12-08);
  2. the three counts, kept as three (doctrine 79);
  3. held-out CMUdict accuracy, on a split this file states (doctrine 13);
  4. ~~accuracy on the REAL refusal population, measured against ground truth
     that no resource of ours supplied — Shakespeare's form (doctrine 37)~~:
     deleted 2026-12-08 by the owner's ruling that no check reads one work;
  5. the canary, which is still a REFUSAL, and the measurement showing that
     every route which answers it answers it WRONG;
  6. that no reading is ever produced without its provenance;
  7. that `lh.Lexicon`'s OWN opt-in wiring to the fallback (§14-20) matches
     everything §1-13 establishes about `Fallback` standing alone -- default
     off, known answers in, coinages still refused, no recursion;
  8. that the letter layer's rules still have a LIVE PRODUCER (§21) and that
     the three counts have a caller (§22-23). Both were built-and-never-run:
     `train_letter_rules` was reachable only from `g2p.py --train`, so the
     shipped `data/g2p_letter_rules.tsv` had nothing regenerating it, and
     `three_counts` was reachable from nothing that prints.

Run: python3 quality/test_g2p.py
     python3 quality/test_g2p.py --slow      # adds the corpus-scale counts
                                             # and the full 65s rule rebuild
"""
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as lh                                       # noqa: E402
import quality.g2p as G                                          # noqa: E402
from quality.phonology import get                                # noqa: E402
from quality.phonology.eng import English, FALLBACK_MODES        # noqa: E402
from quality import corpus_lines as CL                           # noqa: E402

FAILURES = []
LEX = lh.Lexicon()
SLOW = "--slow" in sys.argv


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


class Raw:
    """A lexicon view whose `transcribe_word` is the shipped one. Used wherever
    a test patches the real method, so the fallback's own dictionary layer can
    never recurse into the patch."""
    _orig = lh.Lexicon.transcribe_word

    def __init__(self, lex=LEX):
        self.entries = lex.entries
        self.freq_rank = getattr(lex, "freq_rank", {})
        self._lex = lex

    def transcribe_word(self, w):
        return Raw._orig(self._lex, w)


def fb(mode="high", **kw):
    return G.Fallback(Raw(), min_confidence=mode, **kw)


# ---------------------------------------------------------------------------
# THE WORDS THIS FILE PROBES WITH ARE DRAWN, NOT TYPED (the owner's rule,
# 1 Dec 2026: no typed song text in tests)
#
# A probe here is a word or a line that a layer of the fallback must read,
# refuse or count. Each test names ONE tag; a `Cast` draws the end words of
# real sung lines under that tag (quality/corpus_lines.py), makes the
# candidate form the probe needs (an archaic `-eth`, a British `-our`, a
# dropped final consonant, a plural, a hyphenated compound), and keeps the
# FIRST candidate the fallback itself accepts: the property under test is
# what the engine does with such a form, so the engine, not the draw,
# decides which draw is an example. A refusal is a NONWORD (`CL.nonword`),
# which no dictionary reads. The one set kept typed on purpose is `KNOWN`
# (§5): a closed known-answer table whose every row pairs a spelling with
# the phones it must read as, and which no source file or draw can supply.
# §5b's folded `-le`/`-ly` words (were tingly, singly, jingly) are derived:
# every `-ly` word made on a `-le` headword of cmudict.dict (2026-12-11).
# §5b's unchanged-stem words (were kindly, fondly, strongly) are no longer
# typed: every headword of that shape is read from cmudict.dict and the
# frequency list (2026-12-11).
# ---------------------------------------------------------------------------

def _cited_dialect():
    """-> (Dorset words, Scots words), READ from the header of
    data/eng_elision.tsv, which names the dialect forms the fallback refuses
    on purpose ("Barnes's Dorset (...) and Scots (...)"). Cited at test time
    so this file holds none of them."""
    with open(G.ELISION_PATH, encoding="utf-8") as stream:
        head = " ".join(l.lstrip("#").strip() for l in stream
                        if l.startswith("#"))
    out = []
    for dialect in ("Dorset", "Scots"):
        m = re.search(dialect + r" \(([^)]*)\)", head)
        assert m, f"data/eng_elision.tsv no longer names {dialect} forms"
        out.append([w.strip() for w in m.group(1).split(",") if w.strip()])
    return out


_HIGH = []


def _high():
    """One high-confidence Fallback, built once for the candidate searches."""
    if not _HIGH:
        _HIGH.append(fb())
    return _HIGH[0]


def _tail(phones):
    """The rhyming part of a reading: its phones, stress marks dropped, from
    the last primary-stressed vowel (else the last secondary, else the last
    vowel) to the end. `CL.end_key` on phones instead of on a spelling."""
    vowels = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    stressed = ([i for i in vowels if phones[i][-1] == "1"]
                or [i for i in vowels if phones[i][-1] == "2"])
    at = (stressed or vowels)[-1]
    return tuple(p.rstrip("012") for p in phones[at:])


class Cast:
    """The probe words of ONE test, drawn under that test's one tag."""

    def __init__(self, tag):
        self.tag = tag
        self.used = set()
        self._nonwords = 0

    def take(self, make, accept, where=None, n=150):
        """-> the first candidate `make(stem)` that `accept(candidate, stem)`
        keeps, over end words of sung lines drawn under this tag. Raises
        with the seed so a failure can be replayed."""
        def ok(w):
            return (w.isalpha() and len(w) >= 4 and w in LEX.entries
                    and (where is None or where(w)))
        drawn = None
        while drawn is None:
            try:
                drawn = CL.draw_words(n, self.tag, where=ok)
            except CL.PoolTooSmall:
                # A narrow filter holds fewer different words than asked
                # for: ask for fewer. Under 10 words, or under the file
                # floor, the refusal stands (widen the filter instead).
                if n <= 10:
                    raise
                n //= 2
        for d in drawn:
            stem = d["word"]
            if stem in self.used:
                continue
            cand = make(stem)
            if cand and cand not in self.used and accept(cand, stem):
                self.used.update((stem, cand))
                return cand
        raise AssertionError(f"{self.tag}: none of {n} drawn end words made "
                             f"an accepted probe (seed {CL.seed()})")

    def plain(self):
        """A dictionary word, read as it stands."""
        return self.take(lambda s: s, lambda c, s: True)

    def nonword(self, accept=None):
        """A string no dictionary reads, that `accept` (when given) keeps."""
        while True:
            w = CL.nonword(f"{self.tag}/{self._nonwords}")
            self._nonwords += 1
            if w not in self.used and (accept is None or accept(w)):
                self.used.add(w)
                return w

    def derived(self):
        """An archaic `-eth` form of a dictionary word that the morphology
        layer reads off that word and the default Lexicon refuses."""
        def accept(c, s):
            r = _high().read(c)
            return (c not in LEX.entries and r is not None
                    and r.layer == "morphology" and r.basis == (s,)
                    and LEX.transcribe_word(c) == ([], True))
        return self.take(lambda s: s + "eth", accept)

    def elided(self):
        """A form of data/eng_elision.tsv (the table's own rows, not typed
        here) that the elision layer reads and the default Lexicon refuses."""
        rng = random.Random(f"{CL.seed()}/{self.tag}/elided")
        forms = sorted(G.load_elisions())
        rng.shuffle(forms)
        for form in forms:
            r = _high().read(form)
            if (form not in self.used and r is not None
                    and r.layer == "elision"
                    and LEX.transcribe_word(form) == ([], True)):
                self.used.add(form)
                return form
        raise AssertionError(f"{self.tag}: no elision-table form is read by "
                             f"the elision layer (seed {CL.seed()})")

    def british(self):
        """A British `-our` spelling of a dictionary `-or` word."""
        def accept(c, s):
            r = _high().read(c)
            return (c not in LEX.entries and r is not None
                    and r.layer == "morphology" and r.basis == (s,)
                    and LEX.transcribe_word(c) == ([], True))
        return self.take(lambda s: s[:-2] + "our", accept,
                         where=lambda w: w.endswith("or"))

    def final_elided(self, silent_gh=False):
        """-> (form, the phones it must read as): a dictionary word with its
        last consonant letter (or its silent `gh`) dropped for an
        apostrophe, the phones taken off the DICTIONARY entry directly."""
        def accept(c, s):
            r = _high().read(c)
            return (c not in LEX.entries and r is not None
                    and r.layer == "morphology" and r.basis == (s,)
                    and r.rule.startswith("final elision")
                    and LEX.transcribe_word(c) == ([], True))
        if silent_gh:
            c = self.take(lambda s: s[:-2] + "'", accept,
                          where=lambda w: w.endswith("gh"))
            stem = _high().read(c).basis[0]
            return c, list(LEX.entries[stem][0])
        c = self.take(lambda s: s[:-1] + "'", accept,
                      where=lambda w: not w.endswith("gh"))
        stem = _high().read(c).basis[0]
        return c, list(LEX.entries[stem][0][:-1])

    def reduction(self, kind, rederived_by=None):
        """A form `Lexicon.transcribe_word` has always read by its own
        reduction, without the fallback: "plural" (stem + s), "elided_d"
        (stem + 'd), "g_dropped" (-ing as -in'). With `rederived_by` (a
        `Lexicon(fallback=...)`) the form must also be one the fallback's
        morphology layer re-derives, which is what an overcounting
        instrument charges to the fallback."""
        make, where = {
            "plural": (lambda s: s + "s", None),
            "elided_d": (lambda s: s + "'d",
                         lambda w: w + "ed" in LEX.entries),
            "g_dropped": (lambda s: s[:-1] + "'",
                          lambda w: w.endswith("ing")),
        }[kind]

        def accept(c, s):
            if c in LEX.entries or LEX.transcribe_word(c)[1]:
                return False
            return (rederived_by is None
                    or rederived_by.g2p_fallback.read(c) is not None)
        return self.take(make, accept, where=where, n=300)

    def compound(self):
        """Two dictionary words joined by a hyphen, that the dictionary
        itself has no entry for (the pieces are read, the whole is not)."""
        a, b = self.plain(), self.plain()
        return f"{a}-{b}"


# ---------------------------------------------------------------------------
# 1. THE TRIPWIRE
# ---------------------------------------------------------------------------

def test_default_is_off():
    print("\n1. the fallback is OFF everywhere it was not asked for")
    e = get("eng")
    word = Cast("test_g2p/test_default_is_off").derived()
    check("the REGISTERED eng has no fallback", e.fallback is None,
          "quality.phonology.get('eng') is what every existing caller holds; "
          "if this flips, every recorded number in the repo silently moves")
    check("and it still refuses an archaic form derived from a dictionary word",
          e.syllabify(word) == [],
          f"seed {CL.seed()}; the same refusal test_relations.py pins as "
          f"known gap 1's canary")
    check("`layer_of` says None rather than raising",
          e.layer_of(word) is None,
          "doctrine 28: 'cannot read' is a value in the same range as the "
          "layers, not an exception a caller can forget to catch")
    check("an undeclared mode is refused, not coerced",
          _raises(lambda: English(fallback="yes")),
          f"declared modes: {sorted(k for k in FALLBACK_MODES if k)} or None")


def _raises(fn):
    try:
        fn()
        return False
    except ValueError:
        return True


# 2. THE BATTERY, UNMOVED: DELETED 2026-12-08 by the owner's ruling that no
# check reads one work's text. It re-ran the 152-sonnet battery with the
# fallback off and pinned its counts (`battery.EXPECTED`) and exact pairs
# (`report_slang_oracle.json`); all three were deleted with it. Section 1
# above still holds the property it stood for: the fallback is off unless
# asked for.


# ---------------------------------------------------------------------------
# 3. PROVENANCE — the property that makes the whole thing admissible
# ---------------------------------------------------------------------------

def test_every_reading_carries_its_layer():
    print("\n3. no pronunciation exists here without its provenance")
    f = fb("low")
    cast = Cast("test_g2p/test_every_reading_carries_its_layer")
    derived = cast.derived()
    # An unreadable coinage that the LETTER layer does answer, so the letter
    # layer's provenance (no basis) is looked at rather than a refusal.
    words = [cast.plain(), derived, cast.elided(),
             cast.nonword(lambda w: f.read(w) is not None),
             cast.nonword(), cast.compound()]
    got = [(w, f.read(w)) for w in words]
    check("every non-refusal has a declared layer",
          all(r is None or r.layer in G.LAYERS for _, r in got),
          ", ".join(f"{w}={'REFUSED' if r is None else r.layer}"
                    for w, r in got))
    check("every DICTIONARY-DERIVED reading names the headwords it rests on",
          all(r is None or not r.dictionary_derived or
              (r.basis and all(b in LEX.entries or "-" in b or "'" in b
                               for b in r.basis))
              for _, r in got),
          "morphology and elision must point at a CMUdict entry; a reading "
          "with an empty basis is a reading with no dictionary behind it")
    check("the LETTER layer names no basis, because it has none",
          all(r is None or r.layer != "letter" or r.basis == ()
              for _, r in got))
    check("`dictionary_derived` is not the same predicate as "
          "`layer == 'dictionary'`",
          (lambda r: r is not None and r.dictionary_derived
           and r.layer != "dictionary")(fb().read(derived)),
          f"seed {CL.seed()}: a form derived from a dictionary entry without "
          f"being one")
    check("a Reading cannot be built without a layer",
          _type_error(lambda: G.Reading(("AH0",))),
          "`layer` has no default, so there is no way to hold a reading and "
          "not know where it came from (doctrine 1)")


def _type_error(fn):
    try:
        fn()
        return False
    except TypeError:
        return True


def test_refusal_survives():
    print("\n4. a word no declared layer reads still REFUSES")
    f = fb()
    cast = Cast("test_g2p/test_refusal_survives")
    coinages = [cast.nonword() for _ in range(3)]
    dorset, scots = _cited_dialect()
    for i, w in enumerate(coinages + dorset[:2] + scots[:1]):
        check(f"refusal word {i + 1} refuses", f.read(w) is None,
              f"seed {CL.seed()}")
    check("and refusing is not an exception", fb().read(coinages[0]) is None,
          "None is the answer; a caller records it as a refusal (doctrine 79)")


# ---------------------------------------------------------------------------
# 5. THE MORPHOLOGY LAYER'S KNOWN ANSWERS
#
# Every one of these was a MEASURED refusal in the sonnet battery before this
# module existed. The repo's rule is that a fixed case becomes a permanent
# regression, and the rule matters more than usual here: three of them
# (`deceivest`, `usest`, `dulness`) were produced WRONG by an earlier draft of
# the tie-break and nothing downstream would have said so.
# ---------------------------------------------------------------------------

KNOWN = {
    "viewest": "V Y UW1 IH0 S T",
    "renewest": "R IH0 N UW1 IH0 S T",
    "gazeth": "G EY1 Z IH0 TH",
    "amazeth": "AH0 M EY1 Z IH0 TH",
    "receivest": "R AH0 S IY1 V IH0 S T",
    "deceivest": "D IH0 S IY1 V IH0 S T",
    "usest": "Y UW1 S IH0 S T",
    "grow'st": "G R OW1 S T",
    "dulness": "D AH1 L N AH0 S",
    "fulness": "F UH1 L N AH0 S",
    "meetness": "M IY1 T N AH0 S",
    "savour": "S EY1 V ER0",
    "offence": "AH0 F EH1 N S",
    "outworn": "AW1 T W AO1 R N",
    "unbred": "AH0 N B R EH1 D",
    "o'er": "AO1 R",
    "'gainst": "G EH1 N S T",
    "heav'n": "HH EH1 V N",
    "pow'r": "P AW1 R",
    "groun'": "G R AW1 N",
    "thro'": "TH R UW1",
}


def test_known_answers():
    print("\n5. the morphology and elision layers, on words that were refused")
    f = fb()
    bad = []
    for w, want in KNOWN.items():
        r = f.read(w)
        if r is None or " ".join(r.phones) != want:
            bad.append(f"{w}: want {want}, got "
                       f"{'REFUSED' if r is None else ' '.join(r.phones)}")
    check(f"all {len(KNOWN)} known answers", not bad, "; ".join(bad) or "ok")
    check("the allomorph is conditioned, not constant",
          " ".join(f.read("usest").phones).endswith("IH0 S T")
          and " ".join(f.read("grow'st").phones).endswith("OW1 S T"),
          "`-st` after a sibilant takes the epenthetic vowel and after a vowel "
          "does not; a constant `S T` gave `Y UW1 S S T`, which is not a "
          "possible English word")
    # Dictionary words that a suffix rule COULD also read (their stem is a
    # headword too), drawn: the suffix rule answers each one when asked, and
    # `read` must still return the dictionary's entry, not the rule's.
    cast = Cast("test_g2p/test_known_answers")
    wins = [cast.take(lambda s, k=k: s + k,
                      lambda c, s: (c in LEX.entries
                                    and f._suffix(c) is not None))
            for k in ("s", "ing")]
    check("the DICTIONARY wins over any rule",
          all(f.read(w).layer == "dictionary" for w in wins),
          f"seed {CL.seed()}: a dictionary word whose stem is also a "
          f"headword is read by the suffix rule when asked directly; "
          f"the morphology layer must never be reached for a word the "
          f"dictionary already has")


def _raw_cmudict():
    """-> {word: set of readings} straight from cmudict.dict, no loader."""
    out = {}
    with open(os.path.join(HERE, "..", "cmudict.dict"), encoding="utf-8") as fh:
        for line in fh:
            parts = line.split("#")[0].split()
            if len(parts) < 2 or line.startswith(";;;"):
                continue
            out.setdefault(parts[0].split("(")[0].lower(), set()).add(
                tuple(parts[1:]))
    return out


def _tsv_rank():
    """-> {word: rank} from data/opensubtitles_en_50k.tsv, read with csv."""
    import csv
    rank = {}
    with open(os.path.join(HERE, "..", "data", "opensubtitles_en_50k.tsv"),
              encoding="utf-8", newline="") as fh:
        rows = csv.reader((l for l in fh if not l.startswith("#")),
                          delimiter="\t")
        for row in rows:
            if row and row[0] != "word":
                rank.setdefault(row[0].strip().lower(), len(rank))
    return rank


def _respelled(phones):
    """NEAR, SQUARE and CURE before a coda R (an R after a vowel and before
    no vowel), by the lexicon's own table `lh._RESPELL_BEFORE_CODA_R`."""
    out = list(phones)
    vowel = lambda p: p.rstrip("012") in lh.VOWELS
    for i in range(1, len(out)):
        base = out[i - 1].rstrip("012")
        if (out[i] == "R" and vowel(out[i - 1])
                and (i + 1 == len(out) or not vowel(out[i + 1]))
                and base in lh._RESPELL_BEFORE_CODA_R):
            out[i - 1] = lh._RESPELL_BEFORE_CODA_R[base] + out[i - 1][len(base):]
    return tuple(out)


def _le_ly_population():
    """-> two {word in `-ly`: (its `-le` headword, {expected readings})}:
    the words the fold's frequency gate hands the fold, and the words it may
    hand the unchanged stem (whose expected readings add the stem's own
    + L IY0). See §5b."""
    raw, rank = _raw_cmudict(), _tsv_rank()
    folds, gated = {}, {}
    for le, rs in raw.items():
        if not (le.isalpha() and le.endswith("le")):
            continue
        want = {_respelled(r[:-2] + ("L", "IY0")) for r in rs
                if len(r) >= 3 and r[-2:] == ("AH0", "L")}
        w = le[:-2] + "ly"
        if not want or w in raw:
            continue
        res = w[:-2]
        if res in raw and not (le in rank
                               and rank[le] < rank.get(res, 10 ** 9)):
            gated[w] = (le, want | {_respelled(r + ("L", "IY0"))
                                    for r in raw[res]})
        else:
            folds[w] = (le, want)
    return folds, gated


def _unchanged_stem_ly_words():
    """-> {word: its one raw reading} for every headword in `-ly` of the
    shape §5b's frequency gate decides (see the check that reads it)."""
    raw, rank = _raw_cmudict(), _tsv_rank()
    out = {}
    for w, rs in raw.items():
        if not (w.isalpha() and w.endswith("ly") and len(w) > 4
                and len(rs) == 1):
            continue
        res, le = w[:-2], w[:-2] + "le"
        if len(raw.get(res, ())) != 1 or len(raw.get(le, ())) != 1:
            continue
        (r,), (rr,), (rl,) = rs, raw[res], raw[le]
        if (r == rr + ("L", "IY0") and rl[-2:] == ("AH0", "L")
                and rl[:-2] + ("L", "IY0") != r
                and rank.get(res, 10 ** 9) < rank.get(le, 10 ** 9)):
            out[w] = r
    return out


def test_a_stem_in_le_folds_into_ly():
    print("\n5b. `-le` folds into `-ly` (bug hunt 2026-11-20, finding 15)")
    lex = lh.Lexicon(fallback="high")
    f = lex.g2p_fallback
    # Stripping `-ly` from a word like `tingly` left `ting`, and the longest
    # stem the suffix rule could reach was `tinge` with its `e` restored: the
    # word lost the G its `-le` word has (bug hunt 2026-11-20, finding 15).
    # DERIVED 2026-12-11 (was tingly, jingly, typed; `singly` removed, it
    # only repeated its dictionary entry): every word in `-ly` that is no
    # headword, made from a cmudict.dict headword in `-le` with a reading
    # ending AH0 L by replacing its `le` with `ly`. Expected: such a reading
    # with AH0 L folded into L IY0, NEAR/SQUARE/CURE respelled before a coda
    # R as the lexicon respells every reading (`lh._RESPELL_BEFORE_CODA_R`).
    # The fold's frequency gate (`G.Fallback._le_ly`) is read from the files
    # as a premise: the word is the fold's when its residue is no headword or
    # its `-le` word is the more frequent in data/opensubtitles_en_50k.tsv
    # (read with `csv`). Otherwise the unchanged stem may win, and the word
    # reads either way, never by a restored stem (`tinge`). Red on 8 of 1,033
    # until 2026-12-11's fix: the fold read only an `-le` word's first
    # reading (aisly, ailurophily, nationaly), British `oe-` read before it
    # (oesterly), and its coda R kept the vowel unrespelled (sterily, virily,
    # caroly, buehrly).
    folds, gated = _le_ly_population()
    if not folds or not gated:
        raise AssertionError("PREMISE: no `-ly` word made on a `-le` headword "
                             "on one side of the fold's frequency gate")
    wrong, either = {}, {}
    for pop, out in ((folds, wrong), (gated, either)):
        for w, (le, want) in sorted(pop.items()):
            r = f.read(w)
            basis = (le,) if pop is folds else None
            if (r is None or tuple(r.phones) not in want
                    or r.layer != "morphology"
                    or (basis is not None and (r.basis != basis
                                               or r.rule != f"-ly on {le}"))):
                out[w] = (sorted(" ".join(x) for x in want),
                          "REFUSED" if r is None else
                          f"{' '.join(r.phones)} [{r.layer}: {r.rule}]")
    print(f"          {len(folds)} word(s) the fold claims; {len(gated)} "
          f"more the frequency gate may hand to the unchanged stem")
    show = lambda bad: "; ".join(f"{w}: want {v[0]}, got {v[1]}"
                                 for w, v in list(bad.items())[:20])
    check("every `-ly` word made on a `-le` headword in AH0 L is that word "
          "with its last syllable folded into `-ly`, and the reading says "
          "what it rests on",
          not wrong, f"{len(wrong)} wrong of {len(folds)}: {show(wrong)}")
    check("...and a word the gate may give the unchanged stem reads as the "
          "fold or as that stem + `-ly`, never through a restored stem",
          not either, f"{len(either)} wrong of {len(gated)}: {show(either)}")
    # The other direction (was kindly/fondly, typed). A word in `-ly` whose
    # residue and residue + `le` are both headwords is the unchanged stem's
    # word when the residue is the more frequent: the fold must not win.
    # Every such word is drawn by its spelling and raw phones, not one: one
    # raw reading that is the residue's own one reading + L IY0, a residue +
    # `le` read in AH0 L whose fold would read otherwise, and the residue the
    # more frequent in data/opensubtitles_en_50k.tsv. Each is read from the
    # files here (cmudict.dict and the tsv, through `csv`), never through the
    # lexicon, so its own entry is the answer.
    # STRUCK 2026-12-10 (Boris's ruling on the three questions): `strongly`,
    # which has no `-le` word beside it, guards only that the suffix rule
    # reads stem + `-ly`, which the scoring below already holds for every
    # `-ly` headword ("the fold loses no `-ly` word ...").
    kept_words = _unchanged_stem_ly_words()
    wrong = {w: (" ".join(want), "REFUSED" if r is None else " ".join(r.phones))
             for w, want in kept_words.items()
             if (r := f._suffix(w)) is None or tuple(r.phones) != want}
    check(f"an unchanged stem that is the more frequent word keeps the "
          f"reading, on every such word ({', '.join(sorted(kept_words))})",
          len(kept_words) >= 2 and not wrong,
          f"{len(kept_words)} word(s); wrong: {wrong}")
    # THE RULE SCORED ON EVERY WORD IT CAN BE SCORED ON: each dictionary
    # headword in `-ly`, read by the suffix rule as if it were unknown and
    # compared with its own entry, with the fold and with it switched off.
    entries = f.entries
    words = [w for w in sorted(entries)
             if w.endswith("ly") and w.isalpha() and len(w) > 4]

    def right():
        out = set()
        for w in words:
            r = f._suffix(w)
            if r is not None and tuple(r.phones) in [tuple(v)
                                                    for v in entries[w]]:
                out.add(w)
        return out
    now = right()
    fold = G.Fallback._le_ly
    G.Fallback._le_ly = lambda self, w, best_stem: None
    try:
        before = right()
    finally:
        G.Fallback._le_ly = fold
    check("the fold loses no `-ly` word the suffix rule read right without "
          "it", before <= now, str(sorted(before - now)))
    # 913 -> 914 on 2026-12-11: `curly`, read `-ly on curle` until an `-le`
    # word the frequency list never attests stopped outranking an attested
    # unchanged stem (`G.Fallback._le_ly`).
    check("...and reads 111 more of the dictionary's 1,820 as the dictionary "
          "has them (803 -> 914)",
          (len(words), len(before), len(now)) == (1820, 803, 914),
          f"{len(words)} words, {len(before)} right without the fold, "
          f"{len(now)} with it")


def test_elision_rows_all_apply():
    print("\n6. every row of data/eng_elision.tsv still applies")
    rows = G.load_elisions()
    check("the table loaded", len(rows) >= 10, f"{len(rows)} rows")
    bad = []
    for form, (full, basis, ops, note) in sorted(rows.items()):
        if basis not in LEX.entries:
            bad.append(f"{form}: basis {basis!r} absent from cmudict.dict")
            continue
        try:
            out = G.apply_elision_ops(LEX.entries[basis][0], ops)
        except G.ElisionRowFailed as e:
            bad.append(f"{form}: {e}")
            continue
        if not out:
            bad.append(f"{form}: ops emptied the pronunciation")
    check("all rows resolve against the shipped dictionary", not bad,
          "; ".join(bad) or f"{len(rows)} rows, no hand-written phones in any "
          f"of them")
    import tempfile
    cast = Cast("test_g2p/test_elision_rows_all_apply")
    form = cast.elided()
    absent = cast.nonword()
    with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False) as t:
        t.write(f"{form}\tfull\t{absent}-not-a-headword\t=\tbogus basis\n")
        p = t.name
    try:
        r = G.Fallback(Raw(), elision_path=p).read(form)
        check("a row whose BASIS is missing does not fabricate a reading",
              r is None or r.layer != "elision",
              "the table carries no phones, so a bad row can only refuse")
    finally:
        os.unlink(p)
    # The layer ORDER is load-bearing, and this is the case that proves it.
    # Over every row of the table: with it, the elision layer reads the form;
    # with the table removed some form is still read, by the productive
    # morphology rule, and read DIFFERENTLY. That form is the proof.
    bare = G.Fallback(Raw(), elision_path=os.devnull)
    withtab = {form: fb().read(form) for form in rows}
    without = {form: bare.read(form) for form in rows}
    disputed = sorted(form for form in rows
                      if without[form] is not None
                      and without[form].phones != withtab[form].phones)
    check("THE LAYER ORDER IS LOAD-BEARING: elision must precede morphology",
          (all(r is not None and r.layer in ("elision", "dictionary")
               for r in withtab.values()) and bool(disputed)
           and all(withtab[form].layer == "elision" for form in disputed)),
          f"{len(disputed)} of {len(rows)} table forms are read twice, "
          f"once by the table and once, differently, by morphology: "
          f"{disputed}. "
          "CMUdict lists `o'` (OW1), so with the elision table removed the "
          "morphology layer parses `o'er` as `o'` + `-er` and returns a "
          "TWO-syllable OW1 ER0. Both readings are dictionary-derived and "
          "only one is right, which is why the tiers are ordered rather than "
          "scored against each other: the closed attested table outranks the "
          "productive rule")


def test_dialect_is_refused_on_purpose():
    print("\n7. dialect is REFUSED, and that is the declared answer")
    f = fb("low")
    # The dialect forms the elision table's own header names as refused.
    dor, sco = _cited_dialect()
    hi = fb()
    check("no HIGH-confidence layer reads Dorset",
          all(hi.read(w) is None for w in dor),
          "`zide` is initial fricative voicing, not a misspelling of `side`; "
          "reading it as `side` moves the declaration's dialect coordinate "
          "without saying so (doctrine 1)")
    check("nor Scots", all(hi.read(w) is None or hi.read(w).layer
                           == "dictionary" for w in sco),
          ", ".join(f"{w}={'-' if hi.read(w) is None else hi.read(w).layer}"
                    for w in sco))
    check("the LETTER layer, by contrast, happily answers all of them",
          sum(1 for w in dor if f.read(w) is not None) >= len(dor) - 2,
          "which is the whole objection to it: it has no way to say it does "
          "not know, so a dialect word gets a General American verdict")


# ---------------------------------------------------------------------------
# 8. HELD-OUT CMUdict — doctrine 13's split, stated
# ---------------------------------------------------------------------------

def test_heldout_split_is_declared_and_reproducible():
    print("\n8. held-out CMUdict, on a split this file states")
    tr1, ho1 = G._split_dict(LEX.entries)
    tr2, ho2 = G._split_dict(LEX.entries)
    check("the split reproduces", ho1 == ho2,
          f"seed {G.HOLDOUT_SEED}, fraction {G.HOLDOUT_FRACTION}; "
          f"{len(tr1)} train / {len(ho1)} held out (doctrine 66)")
    check("train and held-out are disjoint", not (set(tr1) & set(ho1)))
    n = 3000 if SLOW else 800
    r = G.evaluate_heldout(LEX, lambda s: G.Fallback(s, min_confidence="high"),
                           limit=n)
    check("the derived layers read a MINORITY of held-out CMUdict",
          0.15 < r["coverage"] < 0.45,
          f"read {r['read']}/{r['heldout']} = {r['coverage']:.1%}. Held-out "
          f"CMUdict is ordinary vocabulary, most of which is not "
          f"morphologically derivable from another entry; this is NOT the "
          f"coverage on the real refusal population and must not be quoted "
          f"as if it were")
    check("and it is RIGHT about most of what it reads",
          r["whole_word_accuracy_of_read"] > 0.60,
          f"whole word (stress included) {r['exact']}/{r['read']} = "
          f"{r['whole_word_accuracy_of_read']:.1%}; phoneme "
          f"{r['phoneme_accuracy_of_read']:.1%}")
    if SLOW:
        rl = G.evaluate_heldout(
            LEX, lambda s: G.Fallback(s, min_confidence="low"), limit=n)
        lr = rl["per_layer"].get("letter", 0)
        le = rl["per_layer_exact"].get("letter", 0)
        check("the LETTER layer reads nearly everything and is right about "
              "little of it", lr and le / lr < 0.25,
              f"letter-only whole word {le}/{lr} = {le/lr:.1%} against the "
              f"derived layers' {r['whole_word_accuracy_of_read']:.1%}. "
              f"Coverage is not the metric; a fallback that answers "
              f"everything and is wrong a lot is worse than a refusal")


# ---------------------------------------------------------------------------
# 9. THE REAL POPULATION and 10. THE LETTER LAYER'S COST: DELETED 2026-12-08
# by the owner's ruling that no check reads one work's text. Both ran the
# 152-sonnet battery under the fallback's modes and pinned which sonnet pairs
# each layer answered wrong; the battery runner (`_patched_battery` and its
# workers) went with them. The letter layer stays off by default
# (`lh.Lexicon`'s wiring, §14-20 below).
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 11. THE CANARY — and it is still a refusal
# ---------------------------------------------------------------------------

def _canary_candidates(tag, want=12):
    """-> up to `want` held-out cases for the canary, each drawn, never typed:
    two sung lines that rhyme by the pronouncing dictionary
    (`CL.draw_pairs`), whose second line ends on a word W that is made
    UNKNOWN to the fallback by taking its entry out of the dictionary it
    sees. A case is kept when, W's entry gone, the HIGH layers refuse W and
    the LETTER layer answers it with a reading whose rhyming part is not
    W's attested one: the situation known gap 1's canary stands for, a
    refusal that a letter guess would turn into a wrong answer. The
    engine's own fallback, not the draw, decides which words are such
    cases. -> [(line, line, word, attested phones, guessed phones)]."""
    where = CL.filter_from(words="3-8", letters=True, is_readable=True)
    hidden = dict(LEX.cmu_raw_entries)

    class Shim:
        entries = hidden

        def transcribe_word(self, w):
            e = hidden.get(w)
            return (list(e[0]), False) if e else ([], True)

    high = G.Fallback(Shim(), min_confidence="high")
    low = G.Fallback(Shim(), min_confidence="low")
    out = []
    for a, b in CL.draw_pairs(80, tag, "rhyme", where=where):
        w = CL.words_of(b)[-1]
        gold = list(LEX.entries[w][0])
        saved = hidden.pop(w, None)
        try:
            if saved is None or high.read(w) is not None:
                continue
            guess = low.read(w)
        finally:
            if saved is not None:
                hidden[w] = saved
        if guess is None or _tail(list(guess.phones)) == _tail(gold):
            continue
        out.append((a, b, w, gold, list(guess.phones)))
        if len(out) == want:
            break
    return out


def test_the_canary_is_still_refused_and_that_is_correct():
    print("\n11. known gap 1's canary: an end word the dictionary lacks, "
          "scored against its rhyme partner")
    decl = lh.Declaration()
    cases = _canary_candidates("test_g2p/test_the_canary", want=16)
    seed_note = f"seed {CL.seed()}"
    check("the draw yields held-out end words that the HIGH layers refuse "
          "and the LETTER layer answers with a different rhyming part",
          len(cases) >= 10, f"{len(cases)} cases; {seed_note}")

    def best(a, b, w, phones):
        entries = dict(LEX.entries)
        entries[w] = [phones]
        saved = LEX.entries
        LEX.entries = entries
        try:
            xs, _, _ = lh.line_anchors(LEX, a)
            ys, _, _ = lh.line_anchors(LEX, b)
            out = {"total": 0.0, "relations": frozenset({"NO_ANCHOR"})}
            for x in (xs or []):
                for y in (ys or []):
                    s = lh.score(x, y, decl)
                    if s["total"] > out["total"]:
                        out = s
            return out
        finally:
            LEX.entries = saved

    guessed = [best(a, b, w, guess)["total"]
               for a, b, w, _, guess in cases]
    gold = [best(a, b, w, true)["total"] for a, b, w, true, _ in cases]
    n = len(cases)
    # THE CANARY CASE ITSELF: one pair whose attested reading is a real
    # relation and whose letter guess is not one. Which pair that is is the
    # ENGINE's judgement, not the dictionary's (a guess with another rhyming
    # part can still be admitted as a near relation), so the cases that
    # have that shape are taken from among the drawn ones.
    canary = [i for i in range(n) if gold[i] > 0.85 and guessed[i] < 0.75]
    check("among the drawn cases the engine gives at least one the canary's "
          "shape: attested a real relation, letter guess a NON-relation — a "
          "verdict, on an invention",
          bool(canary),
          f"{seed_note}; {len(canary)} of {n} cases; (guessed, attested) "
          f"totals {[(round(guessed[i], 3), round(gold[i], 3)) for i in canary[:3]]}")
    check("a letter guess is never a better reading than the attested one, "
          "and a real share of them are not relations at all",
          sum(guessed) < sum(gold) and 5 * len(
              [g for g in guessed if g < 0.75]) >= n,
          f"{seed_note}; guessed totals {sorted(round(g, 3) for g in guessed)}"
          f" against attested {sorted(round(g, 3) for g in gold)}")
    check("while the ATTESTED pronunciation yields a real relation for "
          "nearly every case",
          5 * len([g for g in gold if g > 0.85]) >= 4 * n,
          f"{seed_note}; {len([g for g in gold if g > 0.85])} of {n} above "
          f"0.85. So the canary's remedy is a DICTIONARY "
          "ENTRY, not a G2P: letter-to-sound converts the refusal into a "
          "false 'these do not rhyme', which is strictly worse than the "
          "NO_ANCHOR the gap entry complains about")


# ---------------------------------------------------------------------------
# 12. THE THREE COUNTS
# ---------------------------------------------------------------------------

def test_three_counts_are_three():
    print("\n12. dictionary / fallback / refused, never two of them")
    cast = Cast("test_g2p/test_three_counts_are_three")
    plain, derived, elided = cast.plain(), cast.derived(), cast.elided()
    coinages = [cast.nonword(), cast.nonword()]
    e = English(fallback="high")
    c = e.three_counts([plain, derived, elided] + coinages)
    check("three keys and they sum to the total",
          c["dictionary"] + c["fallback"] + c["refused"] == c["total"] == 5,
          f"{c}; seed {CL.seed()}")
    check("the fallback column is itemised by layer",
          set(c["by_layer"]) == {"morphology", "elision"}, str(c["by_layer"]))
    off = English().three_counts([plain, derived, elided, coinages[0]])
    check("with the fallback off the middle column is empty, not absent",
          off["fallback"] == 0 and "fallback" in off, str(off))
    # A drawn, fully readable sung line, then the probes: the derived form,
    # the elided form and a coinage, in that order.
    line = CL.lines(1, "test_g2p/test_three_counts_are_three",
                    where=CL.filter_from(words="3-8", letters=True,
                                         is_readable=True))[0]
    check("`derived` lists what was answered on an assumption",
          [t for t, _ in English(fallback="high").derived(
              f"{line} {derived} {elided} {coinages[0]}")]
          == [derived, elided],
          f"seed {CL.seed()}: the companion to `unreadable`: one names what "
          f"was refused, the other names what rests on a rule, and a verdict "
          f"needs both")
    # The same fold on a drawn word: a dictionary word that takes `'st` as
    # the morphology layer reads it, written with the typographic apostrophe.
    contracted = cast.take(
        lambda s: s + "'st",
        lambda c, s: (c not in LEX.entries
                      and (_high().read(c) or G.Reading((), "x")).layer
                      == "morphology"
                      and _high().read(c).basis == (s,)))
    check("U+2019 is folded before the token split, not after",
          English(fallback="high").derived(f"{line} " + contracted.replace("'", "’"))
          == [(contracted, "morphology")],
          f"seed {CL.seed()}; doctrine 26: the apostrophe is INSIDE the words "
          f"this layer exists for, so a split that treats it as punctuation "
          f"manufactures the refusals the fallback removes")


def test_corpus_scale_counts():
    if not SLOW:
        print("\n13. corpus-scale three counts — skipped, pass --slow")
        return
    print("\n13. the English song corpus, three counts at corpus scale")
    # NO ABSOLUTE COUNT IS PINNED HERE, deliberately. `corpus/song/eng_*.txt`
    # is owned by the corpus cells and moved twice while this file was being
    # written (a hymn file deleted, three edited), so `quality/test_readability
    # .py`'s 151894 / 9078 are the pins for the corpus and this file must not
    # carry a second, staler copy of them — doctrine 58 the other way round: a
    # count is a coordinate of a file set, so a test that does not own the file
    # set has no business asserting one. What IS this module's property, and is
    # asserted, is the SHAPE: three counts that sum, and a fallback that reads
    # a minority of the song refusals while reading most of the sonnet ones.
    import glob
    from quality.readability import read_lines
    f = fb()
    paths = sorted(glob.glob(os.path.join(HERE, "..", "corpus", "song",
                                          "eng_*.txt")))
    tot = un = resc = 0
    for p in paths:
        for r in lh.readability_records(LEX, read_lines(p)):
            if r["final_token"] is None:
                continue
            tot += 1
            if r["final_unreadable"]:
                un += 1
                if f.read(r["final_token"]) is not None:
                    resc += 1
    check("the three counts sum to the countable lines",
          (tot - un) + resc + (un - resc) == tot,
          f"{len(paths)} files; dictionary {tot - un} / fallback {resc} / "
          f"refused {un - resc} of {tot}")
    check("the refusal rate falls, and does not fall to zero",
          0 < (un - resc) / tot < un / tot,
          f"{un/tot:.2%} -> {(un - resc)/tot:.2%}; the residue is dialect and "
          f"no fallback that stays inside the declared General American "
          f"dialect can remove it")
    check("the fallback reads a MINORITY of the song refusals, against a "
          "majority of the sonnet ones", 0.15 < resc / un < 0.40,
          f"{resc}/{un} = {resc/un:.1%} here against 47/59 = 79.7% on the "
          f"sonnet end words. Same fallback, same dictionary, twice the "
          f"population — the song head is Dorset and Scots and the sonnet "
          f"head is archaic morphology. A fallback measured on one and quoted "
          f"about the other is the defect this cell was told to avoid")


# ---------------------------------------------------------------------------
# 14. THE LEXICON WIRING — `lh.Lexicon(fallback=...)` itself
#
# Everything above tests `Fallback` standing alone, wrapped in `Raw`. None of
# it touches whether `lyric_harness.Lexicon`'s OWN constructor and
# `transcribe_word` actually reach it. This section is that: the opt-in
# coordinate, the tripwire on its default, and the recursion hazard the
# `_DictionaryOnlyLexicon` shim exists to prevent (`Fallback._dictionary`
# calls `lex.transcribe_word`, and the real `Lexicon.transcribe_word` is what
# calls INTO the fallback -- wiring it to itself would recurse forever).
# ---------------------------------------------------------------------------

def test_lexicon_wiring_default_is_untouched():
    print("\n14. lh.Lexicon(): the default reproduces every prior refusal")
    lex = lh.Lexicon()
    check("no fallback object is built", lex.g2p_fallback is None)
    cast = Cast("test_g2p/test_lexicon_wiring_default_is_untouched")
    probes = {"derived archaic form": cast.derived(), "poetic elision": cast.elided(),
              "British spelling": cast.british(),
              "dropped final consonant": cast.final_elided()[0],
              "coinage": cast.nonword()}
    for kind, w in probes.items():
        got = lex.transcribe_word(w)
        check(f"the {kind} still refuses", got == ([], True),
              f"seed {CL.seed()}: {got}")


def test_lexicon_wiring_high_reads_the_known_layers():
    print("\n15. lh.Lexicon(fallback='high'): reads what Fallback reads")
    lex = lh.Lexicon(fallback="high")
    check("a Fallback instance is built and stored",
          isinstance(lex.g2p_fallback, G.Fallback))
    bad = []
    cast = Cast("test_g2p/test_lexicon_wiring_high_reads_the_known_layers")
    probes = [cast.derived(), cast.elided(), cast.british(),
              cast.final_elided()[0], cast.final_elided(silent_gh=True)[0]]
    standalone = fb()
    for w in probes:
        phones, oov = lex.transcribe_word(w)
        r = standalone.read(w)
        want = list(r.phones) if r is not None else None
        if oov or want is None or phones != want:
            bad.append(f"probe {probes.index(w) + 1}: want {want}, got "
                       f"{'OOV' if oov else phones}")
    check("known dictionary-derived OOV words are now readable, and read as "
          "`Fallback` standing alone reads them", not bad,
          f"seed {CL.seed()}: " + ("; ".join(bad) or "ok"))
    for i in range(2):
        got = lex.transcribe_word(cast.nonword())
        check(f"a genuine coinage ({i + 1}) still refuses at 'high'",
              got == ([], True), f"seed {CL.seed()}: {got}")


def test_lexicon_wiring_leaves_existing_heuristics_alone():
    print("\n16. the fallback fires ONLY where the old heuristics already "
          "refused")
    off = lh.Lexicon()
    on = lh.Lexicon(fallback="high")
    # Dictionary hits, the plural-s/'d-elision/g-dropping heuristics, and a
    # plain refusal all have to come out identically with the fallback
    # sitting there unused -- these are not fallback-layer words. Ten drawn
    # dictionary words, not one: this is the word-level stand-in for the
    # population check deleted on 2026-12-08 (section 9).
    cast = Cast("test_g2p/test_lexicon_wiring_leaves_existing_heuristics_alone")
    probes = {f"dictionary word {i + 1}": cast.plain() for i in range(10)}
    probes.update({"plural": cast.reduction("plural"),
                   "'d elision": cast.reduction("elided_d"),
                   "g-dropping": cast.reduction("g_dropped"),
                   "coinage": cast.nonword()})
    for kind, w in probes.items():
        a, b = off.transcribe_word(w), on.transcribe_word(w)
        check(f"the {kind} is unchanged with fallback wired in", a == b,
              f"seed {CL.seed()}: off={a} on={b}")


def test_lexicon_wiring_apostrophe_survives_to_the_fallback():
    print("\n17. `transcribe_word`'s own boundary-apostrophe strip does not "
          "reach the fallback call")
    lex = lh.Lexicon(fallback="high")
    # `groun'`/`thro'` are read via Fallback._final_apostrophe, which keys
    # off a TRAILING apostrophe `transcribe_word`'s local `w` has already
    # stripped by the time the fallback is consulted -- this is only
    # possible if the RAW word (not the locally-stripped one) is what gets
    # passed to `g2p_fallback.read`.
    cast = Cast("test_g2p/test_lexicon_wiring_apostrophe_survives_to_the_fallback")
    # Each form's phones come off its DICTIONARY headword directly: one
    # consonant phone fewer for a dropped consonant, all of them for a
    # dropped silent `gh`.
    for kind, (w, want) in (("consonant", cast.final_elided()),
                            ("silent gh", cast.final_elided(silent_gh=True))):
        phones, oov = lex.transcribe_word(w)
        check(f"the dropped {kind} is read via the elided-final layer",
              not oov and phones == want,
              f"seed {CL.seed()}: {phones}, oov={oov}, want {want}")


def test_lexicon_wiring_counts_are_inspectable():
    print("\n18. lex.g2p_fallback.counts is the SAME tally Fallback keeps, "
          "not a shadow one")
    lex = lh.Lexicon(fallback="high")
    cast = Cast("test_g2p/test_lexicon_wiring_counts_are_inspectable")
    for w in (cast.derived(), cast.elided(), cast.nonword(), cast.plain(),
              cast.nonword()):
        lex.transcribe_word(w)
    c = lex.g2p_fallback.counts
    check("morphology and elision both fired",
          c["morphology"] >= 1 and c["elision"] >= 1, str(c))
    check("refused counted the coinage and the non-word",
          c["refused"] >= 2, str(c))
    check("the dictionary layer never fires through this path",
          c["dictionary"] == 0,
          "every word that reaches `g2p_fallback.read` got there BECAUSE "
          "`Lexicon.transcribe_word` already checked `self.entries` (the "
          "same dict `_DictionaryOnlyLexicon` shares) and failed; "
          "a plain dictionary word returns from that check before the "
          "fallback is "
          "ever called, so it cannot appear in this tally at all")


def test_lexicon_wiring_no_recursion():
    print("\n19. the shim breaks the recursion `Fallback._dictionary` would "
          "otherwise cause")
    lex = lh.Lexicon(fallback="low")   # "low" reaches every layer, incl.
                                        # the letter layer, on a real coinage
    # A coinage the letter layer answers, so the call goes all the way down.
    coinage = Cast("test_g2p/test_lexicon_wiring_no_recursion").nonword(
        lambda w: fb("low").read(w) is not None)
    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(150)
    try:
        got = lex.transcribe_word(coinage)
    finally:
        sys.setrecursionlimit(old_limit)
    check("a genuine coinage resolves without a RecursionError",
          got[1] is False, f"seed {CL.seed()}: {got}")


def test_lexicon_wiring_rejects_undeclared_modes():
    print("\n20. an undeclared fallback value is not silently coerced")
    check("an unknown mode raises rather than defaulting to something",
          _raises_any(lambda: lh.Lexicon(fallback="maximum")),
          "doctrine 1: `fallback` is a declared coordinate with a closed "
          "vocabulary (None / 'high' / 'low'), not free text")


def _raises_any(fn):
    try:
        fn()
        return False
    except (KeyError, ValueError):
        return True


# ---------------------------------------------------------------------------
# 21. THE LETTER LAYER'S RULES HAVE A LIVE PRODUCER
#
# `data/g2p_letter_rules.tsv` is a derived artifact and `train_letter_rules`
# is its only producer. Nothing in this repo called that function outside
# `g2p.py`'s own `--train` branch, so the rules shipped with NOTHING that
# re-derives them on a run -- and an artifact whose producer is never executed
# is one dictionary revision away from being an artifact whose producer no
# longer works, with no signal in between. That is the same shape as a figure
# with no producer at all, arriving slowly.
#
# The decisive check is regenerate-and-diff and it costs 65s, so it is bounded:
# the DEFAULT run proves the producer still executes end to end (on a declared
# subset, ~2s) and that the split it would train on is still the split the
# shipped file's own header declares -- which is the "has the input moved
# under it" question. `--slow` does the full byte-for-byte reproduction.
# ---------------------------------------------------------------------------

_SPLIT_HEADER = re.compile(
    r"Training split = (\d+) CMUdict headwords; (\d+) held out "
    r"\(fraction ([\d.]+), seed (\d+)\)")


def test_letter_rules_have_a_live_producer():
    print("\n21. data/g2p_letter_rules.tsv can still be regenerated")
    import tempfile
    from unittest.mock import patch
    entries = LEX.cmu_raw_entries
    # Exercise the CLI producer without writing its default artifact. A
    # test-only raw input would hide the same broken --train route again.
    with patch.object(G, "train_letter_rules") as train:
        G.main(["g2p.py", "--train"])
    trained = train.call_args.args[0]
    check("--train uses raw CMUdict, independent of derived accent readings",
          trained == entries and trained["here"][0] != LEX.entries["here"][0],
          "raw here: " + str(trained["here"][0])
          + "; runtime here: " + str(LEX.entries["here"][0]))
    # A one-word probe isolates the evaluation's gold coordinate: the raw
    # reading must score exactly even though the runtime vowel is respelled.
    class RawAnswer:
        def __init__(self, hidden):
            self.hidden = hidden
            check("held-out fallback sees raw non-held-out dictionary entries",
                  hidden.entries["near"] == entries["near"]
                  and hidden.entries["near"] != LEX.entries["near"])

        def read(self, word):
            assert word not in self.hidden.entries
            return G.Reading(tuple(entries[word][0]), "letter")

    with patch.object(G, "_split_dict", return_value=([], ["here"])):
        evaluated = G.evaluate_heldout(LEX, RawAnswer)
    check("held-out gold uses the same raw CMUdict as --train",
          evaluated["exact"] == 1 and evaluated["read"] == 1)
    shipped = G.LETTER_RULES_PATH
    check("the shipped rules exist and load", os.path.exists(shipped)
          and G.LetterRules(shipped).loaded, shipped)
    # 1. HAS THE INPUT MOVED UNDER IT? The file states the split it was built
    #    on; `_split_dict` says what that split is today. If cmudict.dict is
    #    edited, these part company and every rule in the file is derived from
    #    a training set that no longer exists.
    head = ""
    with open(shipped, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#"):
                break
            head += line
    m = _SPLIT_HEADER.search(head)
    tr, ho = G._split_dict(entries)
    check("the shipped file declares the split it was built on", m is not None,
          head.strip().splitlines()[1] if m else "NO SPLIT DECLARED")
    check("and that split is still the one the current dictionary produces",
          m is not None and (int(m.group(1)), int(m.group(2)),
                             float(m.group(3)), int(m.group(4)))
          == (len(tr), len(ho), G.HOLDOUT_FRACTION, G.HOLDOUT_SEED),
          f"file says {m.groups() if m else '-'}; cmudict.dict + "
          f"_split_dict say ({len(tr)}, {len(ho)}, {G.HOLDOUT_FRACTION}, "
          f"{G.HOLDOUT_SEED}). Unequal means the rules were derived from a "
          f"training set this repo no longer has, and no test would have said "
          f"so")
    # 2. DOES THE PRODUCER STILL RUN? Bounded: every 50th headword, which is
    #    deterministic (sorted) and ~2.4% of the dictionary, so the EM and the
    #    context back-off both execute on real data in about two seconds.
    #    NEVER writes to data/ -- the shipped artifact is not this test's to
    #    move.
    sub = {w: entries[w] for w in sorted(entries)[::50]}
    tmp = os.path.join(tempfile.mkdtemp(), "letter_rules_subset.tsv")
    G.train_letter_rules(sub, out_path=tmp, verbose=False)
    rules = G.LetterRules(tmp)
    check(f"`train_letter_rules` still executes end to end ({len(sub)} "
          f"headwords)", rules.loaded and os.path.getsize(tmp) > 0,
          f"wrote {os.path.getsize(tmp)} bytes to a temp path; the producer "
          f"is reachable from nowhere but `--train`, so this is the only "
          f"thing in the repo that runs it")
    coinage = Cast("test_g2p/test_letter_rules_have_a_live_producer").nonword(
        lambda w: rules.read(w) is not None)
    check("and what it writes is readable by the loader that consumes it",
          rules.read(coinage) is not None,
          "a producer whose output its own loader refuses is a producer that "
          "does not work, and the file on disk would not say so")
    if not SLOW:
        print("      full regeneration + byte-diff — skipped, pass --slow "
              "(65s over the whole training split)")
        return
    full = os.path.join(tempfile.mkdtemp(), "letter_rules_full.tsv")
    G.train_letter_rules(entries, out_path=full, verbose=False)
    with open(shipped, "rb") as a, open(full, "rb") as b:
        same = a.read() == b.read()
    check("REGENERATED BYTE-IDENTICAL to the shipped file", same,
          "the decisive test: hard-EM alignment, context back-off and the "
          "stress model are all deterministic given the seed, so anything "
          "but equality means the shipped artifact and its producer have "
          "parted company")


# ---------------------------------------------------------------------------
# 22. THE THREE COUNTS HAVE A REPORTING PATH
#
# `Fallback.three_counts` and `English.three_counts` were both built and
# NEITHER WAS EVER CALLED BY ANYTHING THAT REPORTS. A run that opts in with
# `--fallback=high` has doctrine 79's three counts in memory and prints two of
# them at most. This section pins the reporting path that closes it on the
# library side, and -- the load-bearing half -- pins WHICH of the two counting
# instruments a report may use, because they disagree by construction.
# ---------------------------------------------------------------------------

def _mixed(cast, lex):
    """-> a list that hits every column, drawn under `tag`: two plain
    dictionary words, the three reductions `Lexicon.transcribe_word` has
    always had (each one the fallback's morphology layer would re-derive,
    which is what the overcounting instrument charges to it), a hyphenated
    compound, one word per derived layer, and two genuine refusals (one the
    letter layer would answer, so the `low` arm has a letter reading)."""
    return [cast.plain(), cast.plain(),
            cast.reduction("plural", lex), cast.reduction("elided_d", lex),
            cast.reduction("g_dropped", lex), cast.compound(),
            cast.derived(), cast.elided(),
            cast.nonword(lambda w: fb("low").read(w) is not None),
            cast.nonword()]


def test_three_counts_have_a_reporting_path():
    print("\n22. the three counts, counted correctly and rendered")
    # Built once each: a `Lexicon` is 3.6MB of cmudict.dict plus the frequency
    # list, and this section wants three of them, not six.
    lex = lh.Lexicon(fallback="high")
    lex_off = lh.Lexicon()
    lex_low = lh.Lexicon(fallback="low")
    cast = Cast("test_g2p/test_three_counts_have_a_reporting_path")
    MIXED = _mixed(cast, lex)
    seed_note = f"seed {CL.seed()}"
    c = G.lexicon_three_counts(lex, MIXED)
    check("the three counts sum to the total, and the total is not a "
          "denominator",
          c["dictionary"] + c["fallback"] + c["refused"] == c["total"],
          f"{ {k: v for k, v in c.items() if k != 'by_layer'} }; {seed_note}")
    check("`given` accounts for every token handed in",
          c["given"] == c["total"] + c["skipped"] == len(MIXED),
          f"given {c['given']} = total {c['total']} + skipped {c['skipped']}")
    off = G.lexicon_three_counts(lex_off, MIXED)
    low = G.lexicon_three_counts(lex_low, MIXED)
    check("with no fallback declared the middle column is 0 and PRESENT",
          off["fallback"] == 0 and "fallback" in off
          and off["fallback_mode"] is None,
          f"{off['dictionary']} / {off['fallback']} / {off['refused']}; a "
          f"layer that was not asked reports zero answers, which is not the "
          f"same fact as a layer that was asked and found none (doctrine 20)")
    check("the mode that produced the numbers travels with them",
          c["fallback_mode"] == "high" and low["fallback_mode"] == "low",
          "doctrine 1: a count derived under an assumption carries it")

    # THE TWO INSTRUMENTS DISAGREE, AND ONLY ONE MAY BE REPORTED.
    shim = lex.g2p_fallback.three_counts(MIXED)
    eng = English(fallback="high").three_counts(MIXED)
    check("`Fallback.three_counts` bound to the recursion-breaking shim "
          "OVERCOUNTS the fallback column",
          shim["dictionary"] < c["dictionary"]
          and shim["fallback"] > c["fallback"],
          f"shim-bound {shim['dictionary']}/{shim['fallback']}/"
          f"{shim['refused']} against {c['dictionary']}/{c['fallback']}/"
          f"{c['refused']}. `Lexicon(fallback=...)` hands `Fallback` a "
          f"`_DictionaryOnlyLexicon`, which cannot see "
          f"`Lexicon.transcribe_word`'s own reductions (a plural, an elided "
          f"`'d`, a dropped `g`), so those get re-derived by the morphology "
          f"layer and reported as things the fallback ADDED. It added "
          f"nothing: the harness read all three before this module existed")
    check("`lexicon_three_counts` agrees with `English.three_counts` instead, "
          "which is the instrument bound to a real Lexicon",
          (c["dictionary"], c["fallback"], c["refused"], c["by_layer"])
          == (eng["dictionary"], eng["fallback"], eng["refused"],
              eng["by_layer"]),
          f"{c['dictionary']}/{c['fallback']}/{c['refused']} both ways, "
          f"by layer {c['by_layer']}. Two counting instruments that answer "
          f"the same question differently are one instrument and one bug; "
          f"this pins which is which")
    check("a hyphenated compound read whole from CMUdict is DICTIONARY, and "
          "the disclosure says so",
          c["compound_agreement"] >= 1
          and "dictionary" not in c["by_layer"],
          f"compound_agreement {c['compound_agreement']}; a hyphenated "
          f"compound splits on "
          f"the hyphen exactly as `Lexicon.transcribe` splits a LINE and both "
          f"pieces are in CMUdict, so nothing was derived. A `dictionary` key "
          f"inside `by_layer` is the bug this check exists for -- a layer "
          f"name that cannot occur in the column it was printed under")

    # THE RENDERING. The arithmetic doctrine 79 is about is a division, and
    # the defect it was written from was dividing by the wrong denominator.
    out = "\n".join(G.format_three_counts(c))
    read = c["dictionary"] + c["fallback"]
    check("the rendered line prints three numbers, named",
          all(k in out for k in ("dictionary", "fallback", "REFUSED")), out)
    # The fixture has refusals in it on purpose, so `read` and `total` are
    # DIFFERENT numbers and this check has teeth. With no refusals the two
    # denominators coincide and the assertion would pass without testing
    # anything, which is the shape of a check that quietly stops working.
    check("and the derived share divides by dictionary+fallback, never by "
          "total",
          read != c["total"]
          and f"WAS read is {c['fallback']}/{read}" in out
          and f"WAS read is {c['fallback']}/{c['total']}" not in out,
          f"derived share printed over {read} (dictionary+fallback), not "
          f"{c['total']} (total). The sonnet battery divided by the mandated "
          f"total and recorded Shakespeare as failing to rhyme archaic "
          f"forms such as an `-est` verb against its stem; the division is "
          f"done once, here, so a caller cannot "
          f"repeat it. The REFUSAL rate above it is over `total` and that is "
          f"correct -- it is the one rate whose denominator is everything")
    check("a reading from the LETTER layer is flagged in the rendering",
          low["by_layer"].get("letter", 0) >= 1
          and "WARNING" in "\n".join(G.format_three_counts(low)),
          f"by layer {low['by_layer']}; §10 measures that layer as net "
          f"harmful, so a count that includes it may not be printed as though "
          f"it were the same kind of number as a derived one")
    empty = G.format_three_counts(
        G.lexicon_three_counts(lex_off, [cast.nonword(), cast.nonword()]))
    check("nothing read is a finding, not a division by zero",
          any("no rate" in l for l in empty), " / ".join(empty))


def test_the_counts_are_reachable_from_a_command_line():
    print("\n23. `python3 quality/g2p.py --counts=...` prints them")
    import io
    import contextlib
    cast = Cast("test_g2p/test_the_counts_are_reachable_from_a_command_line")
    plain = cast.plain()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = G.main(["g2p.py", "--counts=high", plain, cast.derived(),
                     cast.elided(), cast.nonword()])
    got = buf.getvalue()
    check("the verb runs and exits 0", rc == 0,
          f"seed {CL.seed()}: " + (got.strip() or "(no output)"))
    check("and prints all three counts", "dictionary 1" in got
          and "fallback 2" in got and "REFUSED 1" in got,
          f"seed {CL.seed()}: {got.strip()}")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        rc2 = G.main(["g2p.py", "--counts=maximum", plain])
    check("an undeclared mode REFUSES and exits 2 rather than counting under "
          "a mode nobody declared", rc2 == 2,
          err.getvalue().strip() or f"rc={rc2}")


# 24. THE BATTERY WORKERS' INVENTORY: DELETED 2026-12-08 with the battery
# runner it checked (§9 and §10 above).


_SECTIONS = (
    test_default_is_off,
    test_every_reading_carries_its_layer,
    test_refusal_survives,
    test_known_answers,
    test_a_stem_in_le_folds_into_ly,
    test_elision_rows_all_apply,
    test_dialect_is_refused_on_purpose,
    test_heldout_split_is_declared_and_reproducible,
    test_the_canary_is_still_refused_and_that_is_correct,
    test_three_counts_are_three,
    test_corpus_scale_counts,
    test_lexicon_wiring_default_is_untouched,
    test_lexicon_wiring_high_reads_the_known_layers,
    test_lexicon_wiring_leaves_existing_heuristics_alone,
    test_lexicon_wiring_apostrophe_survives_to_the_fallback,
    test_lexicon_wiring_counts_are_inspectable,
    test_lexicon_wiring_no_recursion,
    test_lexicon_wiring_rejects_undeclared_modes,
    test_letter_rules_have_a_live_producer,
    test_three_counts_have_a_reporting_path,
    test_the_counts_are_reachable_from_a_command_line,
)

if __name__ == "__main__":
    from quality.shard import run_sections
    sys.exit(run_sections(_SECTIONS, "TEST_G2P_SHARD", FAILURES,
                          footer="all g2p / fallback regressions pass"))
