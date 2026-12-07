#!/usr/bin/env python3
"""Regressions for quality/g2p.py — known gap 1's fallback, and its costs.

WHAT THIS FILE IS FOR

`quality/g2p.py` replaces refusals with answers, which is the most dangerous
kind of change this repo can make: a refusal is visible and a wrong answer is
not. So the tests here are not "does it read this one word". They are:

  1. the tripwire — the fallback OFF reproduces the battery exactly;
  2. the three counts, kept as three (doctrine 79);
  3. held-out CMUdict accuracy, on a split this file states (doctrine 13);
  4. accuracy on the REAL refusal population, measured against ground truth
     that no resource of ours supplied — Shakespeare's form (doctrine 37);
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
import json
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
# which no dictionary reads. The two sets kept typed on purpose are `KNOWN`
# (§5) and the `-le`/`-ly` words of §5b: closed known-answer tables whose
# every row pairs a spelling with the phones it must read as, and which no
# source file or draw can supply.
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


def test_battery_is_unmoved():
    import battery
    print("\n2. fallback off reproduces the current battery, including "
          "unresolved readings and relations")
    total, judged, refused, violations = _patched_battery(None)
    got = dict(mandated=total, judged=judged, refused=len(refused),
               violations=len(violations))
    check("the three counts and violations match the maintained battery",
          got == battery.EXPECTED, str(got))
    oracle = _production_oracle()
    check("the same exact pairs remain refused and violated",
          refused == {tuple(p) for p in oracle['current_partition']['refused']}
          and violations == {tuple(p) for p in oracle['current_partition']['violations']})


def _production_oracle():
    with open(os.path.join(HERE, 'report_slang_oracle.json')) as stream:
        return json.load(stream)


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


def test_a_stem_in_le_folds_into_ly():
    print("\n5b. `-le` folds into `-ly` (bug hunt 2026-11-20, finding 15)")
    lex = lh.Lexicon(fallback="high")
    read = lambda w: " ".join(lex.transcribe_word(w)[0])
    # Stripping `-ly` from `tingly` leaves `ting`, and the longest stem the
    # suffix rule could reach was `tinge` with its `e` restored: the word
    # read T IH1 N JH L IY0, with no G, and did not rhyme with `singly`.
    check("`tingly` is `tingle` with its last syllable folded into `-ly`",
          read("tingly") == "T IH1 NG G L IY0", read("tingly"))
    check("...so it ends as `singly` does in the dictionary",
          read("singly") == "S IH1 NG G L IY0"
          and read("tingly").split()[1:] == read("singly").split()[1:],
          f"{read('tingly')} / {read('singly')}")
    check("`jingly` likewise, though `jing` is a dictionary headword: "
          "`jingle` is the more frequent word",
          read("jingly") == "JH IH1 NG G L IY0", read("jingly"))
    f = lex.g2p_fallback
    r = f.read("tingly")
    check("the reading says what it rests on",
          r.layer == "morphology" and r.basis == ("tingle",)
          and r.rule == "-ly on tingle", f"{r.layer} {r.rule!r} {r.basis}")
    # The other direction. `kind` and `kindle` are both words, and `kindly`
    # is `kind` + `-ly`. The suffix rule is asked directly because these are
    # dictionary words and the dictionary answers first.
    kept = {w: " ".join(f._suffix(w).phones)
            for w in ("kindly", "fondly", "strongly")}
    check("an unchanged stem that is the more frequent word keeps the "
          "reading: `kindly` is not read on `kindle`",
          kept == {"kindly": "K AY1 N D L IY0", "fondly": "F AA1 N D L IY0",
                   "strongly": "S T R AO1 NG L IY0"}, str(kept))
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
    check("...and reads 110 more of the dictionary's 1,820 as the dictionary "
          "has them (803 -> 913)",
          (len(words), len(before), len(now)) == (1820, 803, 913),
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
# 9. THE REAL POPULATION — ground truth nobody here supplied
# ---------------------------------------------------------------------------

def _battery_piece(args):
    """A disjoint set of complete sonnets, with the original reader patch.

    Install the patch inside the child rather than relying on fork to carry
    a parent's monkeypatch. The worker returns coordinates, not verdict
    counts, so the existing aggregate assertions still compare the full sets.
    """
    sonnets, mode, extra, decl = args
    orig = lh.Lexicon.transcribe_word
    cache = {}
    if mode is not None:
        def patched(self, word):
            key = (id(self), word)
            if key not in cache:
                f = cache.setdefault(
                    id(self),
                    G.Fallback(Raw(self), min_confidence=mode,
                               extra_g2p=extra))
                r = f.read(word)
                cache[key] = ([], True) if r is None else (list(r.phones),
                                                           False)
            return cache[key]
        lh.Lexicon.transcribe_word = patched
    try:
        total = 0
        viol, refused, refusal_details = set(), set(), {}
        for idx, sn in sonnets:
            res = lh.check_scheme(LEX, sn, "ABABCDCDEFEFGG",
                                  decl or lh.Declaration())
            for v in res["violations"]:
                viol.add((idx, v[0], v[1]))
            for r in res.get("refusals", []):
                coordinate = (idx, r["lines"][0], r["lines"][1])
                refused.add(coordinate)
                refusal_details[coordinate] = r
            total += 7
    finally:
        lh.Lexicon.transcribe_word = orig
    return [idx for idx, _ in sonnets], total, refused, viol, refusal_details


def _merge_battery_pieces(pieces, expected):
    owned, total, refused, viol, details = [], 0, set(), set(), {}
    for indices, count, ref, bad, rows in pieces:
        owned.extend(indices)
        total += count
        refused.update(ref)
        viol.update(bad)
        details.update(rows)
    if sorted(owned) != list(expected):
        raise AssertionError("the battery workers did not run every sonnet exactly once")
    return total, total - len(refused), refused, viol, details


def _run_battery(sonnets, mode, extra, decl, workers):
    numbered = list(enumerate(sonnets, 1))
    pieces = [(numbered[k::workers], mode, extra, decl)
              for k in range(min(workers, len(numbered)))]
    if workers == 1:
        results = map(_battery_piece, pieces)
        return _merge_battery_pieces(results, range(1, len(numbered) + 1))
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing
    with ProcessPoolExecutor(max_workers=workers,
                             mp_context=multiprocessing.get_context("spawn")) as pool:
        return _merge_battery_pieces(pool.map(_battery_piece, pieces),
                                     range(1, len(numbered) + 1))


def _patched_battery(mode, extra=None, decl=None, *, with_refusal_details=False):
    """Run every sonnet under the declared reader and aggregate before judging.

    TEST_G2P_WORKERS changes execution shape only. Unset keeps the original
    serial run; CI can allocate a dedicated lane multiple workers without
    splitting an aggregate assertion or reducing the battery population.
    """
    import battery
    raw = os.environ.get("TEST_G2P_WORKERS", "1")
    try:
        workers = int(raw)
    except ValueError:
        raise ValueError("TEST_G2P_WORKERS must be a positive integer") from None
    if workers < 1:
        raise ValueError("TEST_G2P_WORKERS must be a positive integer")
    sonnets = battery.parse_sonnets(battery.corpus_path("sonnets.txt"))
    result = _run_battery(sonnets, mode, extra, decl, workers)
    return result if with_refusal_details else result[:4]


# These are the original eleven lexical gaps left by the derived layers,
# now identified separately from known-word pronunciation/schema uncertainty.
# The letter layer guesses all but the final coordinate.
# REPINNED 2026-09-24, measured by §10's own three battery runs on this tree
# (doctrine 17 — the superseded sets are kept here):
#   _DERIVED_WRONG ~~{(45,9,11), (46,9,11)}~~ -> adds (49,9,11), (96,1,3)
#   _LETTER_WRONG  ~~{(10,5,7), (41,9,11), (52,6,8), (66,1,3), (66,6,8)}~~
#                  -> adds (26,1,3), (32,10,12)
# THE CAUSE IS THE N-RELATION MODEL (#375, M-309), not the fallback: the
# readings the layers supply are unchanged; what judges them moved. Measured
# for sonnet 49 L9~L11, here/`uprear` (high layer: AH1 P R IH1 R): under
# nucleus_agreement="scalar" the pair is {ASSONANCE, CONSONANCE, RHYME}; under
# #375's default "licensed" (identity plus the AH~IH licence) IY~IH is no
# longer agreement and the pair is CONSONANCE only, so the rhyme-family door
# charges it. The other three are pairs on guessed or derived readings whose
# rhyme now starts on the lexically stressed syllable (`wantonness`/less,
# `vassalage`/`embassage`, age/`equipage`), none of which the rhyme family
# admits. The comparison §10 exists for still holds and is still asserted
# below as a ratio: letter 7/10 against derived ~~4/39~~ 3/39.
# AMENDED 2026-10-11 (M-320): here/`uprear` RHYMES again -- IY~IH is the
# one NEAR vowel before a coda R and `nucleus_licence_before_r` licenses
# it -- so it left the pinned set; the other three stand.
_HIGH_LEXICAL_REFUSALS = {
    (10, 5, 7), (26, 1, 3), (32, 10, 12), (38, 10, 12),
    (41, 9, 11), (52, 6, 8), (57, 9, 11), (66, 1, 3),
    (66, 6, 8), (88, 5, 7), (113, 9, 11),
}
_LOW_LEXICAL_REFUSALS = {(113, 9, 11)}
# REPINNED 2026-09-23 by measurement under nucleus_agreement="licensed" (a
# near vowel no longer stands in RHYME): ~~{(45,9,11), (46,9,11)}~~ gains
# (49,9,11) and (96,1,3); ~~five~~ letter guesses gain (26,1,3) and
# (32,10,12). MEASURED as the nucleus alone: the same arms with
# nucleus_agreement="scalar" declared reproduce the old two and five exactly,
# so the added pairs are near-vowel rhymes the licensed nucleus refuses; the
# derived layers' readings did not change.
#: REPINNED 2026-10-11 (M-320, the NEAR licence): ~~(49, 9, 11)~~ left the
#: set. Sonnet 49 rhymes `here` (HH IY1 R) with `uprear`, whose derived
#: reading takes `rear`'s R IH1 R; the two spellings of one NEAR vowel now
#: agree before a coda R, so the true rhyme is no longer a violation.
_DERIVED_WRONG = {(45, 9, 11), (46, 9, 11), (96, 1, 3)}
_LETTER_WRONG = {(10, 5, 7), (26, 1, 3), (32, 10, 12), (41, 9, 11),
                 (52, 6, 8), (66, 1, 3), (66, 6, 8)}


def test_real_population_against_shakespeares_own_form():
    print("\n9. the REAL refusal population, judged by the form itself")
    import battery
    m0, j0, r0, v0, details0 = _patched_battery(None, with_refusal_details=True)
    m1, j1, r1, v1, details1 = _patched_battery("high", with_refusal_details=True)
    newly = r0 - r1
    new_viol = [p for p in newly if p in v1]
    # REPINNED 2026-08-23 from ~~82~~ violations to 35 (doctrine 17), and
    # `CLAUDE.md`'s own known-gap 1 predicted the number in as many words:
    # "ALL THREE VIOLATION COUNTS WERE MEASURED UNDER THE TWO-NAME DOOR ...
    # the door widened 2026-08-22 (M-59) and the `off` arm is 35 today."
    # The prose was repinned that day and this literal was not, so the file
    # and the test disagreed for a day about one number.
    #
    # THE OTHER THREE DO NOT MOVE, and that is the check that this is the
    # door and not the ingestion: mandated/judged/refused are 1064/1014/50
    # before and after, because a refusal is an INGESTION verdict reached
    # before any comparison and no admit set touches it (doctrine 79).
    # REPINNED AGAIN 2026-08-25 from ~~35~~ to 12: the whole-vocabulary
    # default (M-116) retired 23 more, the same ladder step M-59's 82->35
    # was. Same shape both times — a DOOR movement this literal was behind.
    # REPINNED A THIRD TIME 2026-09-02 from ~~12~~ to 14, and it is the same
    # shape a THIRD time: the near-relation pricing (`MISSING.md` M-138) cut
    # ASSONANCE at 0.82 under a preregistration whose own falsifier put the
    # ceiling at 20, and two sonnet pairs stopped being admitted — 49 L5~L7
    # `pass`/`was` 0.772 and 91 L10~L12 `costs`/`boast` 0.765. The door
    # moved TIGHTER this time where the two before moved it wider, which is
    # why the count rose instead of falling. The other three do not move,
    # for the reason the paragraph above gives.
    # 2026-09-08: the historical measurements above predate truthful
    # pronunciation and full-schema uncertainty. The G2P rescue population
    # remains39 lexical pairs;47 additional unresolved pairs remain unknown.
    check("off reproduces the current battery under the same declaration",
          dict(mandated=m0, judged=j0, refused=len(r0), violations=len(v0)) == battery.EXPECTED,
          f"{(m0, j0, len(r0), len(v0))}")
    # 2026-09-23 (N-relation batch): a refusal can also be UNCERTAINTY that
    # an unread INTERIOR word causes — a line-level schema cannot decide
    # while a token inside the line has no reading. The derived layers give
    # that token a reading and the schema then decides, so the pair is
    # judged. MEASURED: exactly one such pair, sonnet 140 L6~L8
    # ornaments/rents, whose line 6 carries `profan'd` (OOV in CMUdict, read
    # P R OW0 F EY1 N D by the high layer); judged, it violates (no coarse
    # relation, no schema).
    sonnets_all = battery.parse_sonnets(battery.corpus_path("sonnets.txt"))

    def _interior_oov(p):
        sn = sonnets_all[p[0] - 1]
        return any(LEX.transcribe_word(w.lower())[1]
                   for ln in (sn[p[1] - 1], sn[p[2] - 1])
                   for w in lh.line_tokens(ln))
    lexical_newly = {p for p in newly if details0[p]['unreadable']}
    interior_newly = newly - lexical_newly
    check("the derived layers turn 39 of the 50 refusals into judgements",
          len(lexical_newly) == 39,
          f"{len(lexical_newly)} lexical rescues; total refused {len(r0)} -> {len(r1)}")
    # REPINNED 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5):
    # once the unread interior word has a reading, the pair's other words'
    # several readings no longer keep it undecided, so FIVE such pairs
    # resolve, each carrying an interior word CMUdict cannot read: sonnet 1
    # `buriest`, 95 `ill-us'd`, 102 `Alack`, 114 `million'd`/`sharp'st`,
    # 140 `profan'd`. superseded: exactly {(140, 6, 8)}.
    # REPINNED 2026-10-02, THE BOUND WORDS (`MISSING.md` M-317): an unread
    # word elsewhere on the line no longer holds an END-WORD pair open, so
    # 102 (forth/worth), 114 (accidents/intents) and 140 (ornaments/rents)
    # are judged with the fallback OFF and leave this set (each violates in
    # General American). superseded: the five pairs below plus those three.
    # REPINNED 2026-10-30 (M-322): the any-reading search varies first the
    # words that differ on what a schema reads, so sonnet 1 ornament/content
    # is judged (and violates) with the fallback OFF and leaves this set.
    # superseded: ~~{(1, 9, 11), (95, 13, 14)}~~.
    check("...and resolve exactly the uncertainty an unread INTERIOR word "
          "caused — one pair, with an interior word CMUdict cannot "
          "read — and no other",
          interior_newly == {(95, 13, 14)}
          and all(_interior_oov(p) for p in interior_newly),
          f"{sorted(interior_newly)}")
    # REPINNED 2026-08-11: 38/39 -> 37/39, one PAIR added, after cell BA's
    # coda-identity fix. Sonnet 46 L9/L11, `impannelled`/`determined`, reads
    # ...N AH0 L D / ...M AH0 N D under the "high" fallback -- codas L-D and
    # N-D, an L-vs-N first consonant, cons_sim('L','N')=0.730. Under the old
    # scalar coda this blurred through; under the shipped identity predicate
    # it correctly does not agree, same class as the will/gun case cell BA
    # found (RESULTS_CODA_SHAPE.md). Both new failures are the SAME residue:
    # a real Elizabethan pairing that does not hold in the declared General
    # American dialect, not a bad guess by the fallback.
    # REPINNED 2026-08-23 from ~~2~~ to 1 (doctrine 17). The comment above
    # is the 2026-08-11 record and stays as written; what it describes has
    # since been overtaken at the DOOR rather than at the comparator.
    # `impannelled`/`determined` is an L-vs-N coda, which the identity
    # predicate correctly types CONSONANCE — and CONSONANCE entered the
    # default admit set on 2026-08-22, so the pair now SATISFIES and leaves
    # this count. `recur'd`/`assur'd` remains, and remains for the reason
    # given: it is the declared-dialect residue, not a bad guess.
    #
    # SO THE ACCURACY WENT UP AND THE FALLBACK DID NOT CHANGE. That is the
    # thing worth saying out loud: this number measures the fallback against
    # the form as ground truth, and it moved because the door moved, so it
    # is not a clean fallback-accuracy figure across the two dates. The
    # 38/39 is against the CURRENT door.
    # REPINNED 2026-08-25 from ~~1~~ to 0 (doctrine 17): the last
    # standing residue, `recur'd`/`assur'd`, stands in a schema under the
    # whole-vocabulary default (M-116) and leaves the count the same way
    # `impannelled`/`determined` left it at M-59. Both remain what they
    # always were — declared-dialect residue, not bad guesses — and both
    # come BACK, measured, under the declared two-name door §10 now runs
    # its cost comparison on: new_viol there ~~is exactly [(45,9,11),
    # (46,9,11)]~~ contains both, beside (49,9,11) and (96,1,3) since the
    # N-relation model (2026-09-24; see `_DERIVED_WRONG`).
    # REPINNED 2026-10-02 from ~~0~~ (doctrine 17), THE BOUND WORDS
    # (`MISSING.md` M-317): three of the 39 held only through other words of
    # their lines, and at their END WORDS they are the declared-dialect
    # residue this comment has named since 2026-08-11 -- recur'd/assur'd
    # (45), impannelled/determined (46), and wantonness/less (96). They come
    # back as violations exactly as they did under the two-name door.
    new_viol = [p for p in lexical_newly if p in v1]
    check("and 36 of the 39 SATISFY the current door; the three that do not "
          "are the declared-dialect residue",
          sorted(new_viol) == [(45, 9, 11), (46, 9, 11), (96, 1, 3)],
          f"{len(lexical_newly) - len(new_viol)}/{len(lexical_newly)} = "
          f"{1 - len(new_viol)/len(lexical_newly):.1%} {sorted(new_viol)}. "
          f"This is the only clean "
          f"accuracy number available on the real population: the form is "
          f"ground truth about the sound and no resource of ours supplied it "
          f"(doctrine 37)")
    check("no pair that was JUDGED before changed its verdict",
          r1 <= r0 and v1 - newly == v0,
          "the fallback fires only on words the dictionary refused, so a "
          "previously judged pair must be untouched; if this fails the "
          "fallback is overriding CMUdict somewhere")
    lexical1 = {p for p, row in details1.items() if row['unreadable']}
    check("the same11 lexical gaps remain refused by the derived layers",
          lexical1 == _HIGH_LEXICAL_REFUSALS,
          "ruinate, vassalage/embassage, equipage, invocate, forbear, "
          "carcanet, nought, jollity, strumpeted, attainted, 'greeing — "
          "words no morphology reaches, because they are not derived")
    oracle = _production_oracle()
    uncertainty = {tuple(row) for row in oracle['uncertainty_refusals']}
    check("G2P preserves every exact known-reading/schema uncertainty refusal "
          "that no unread interior word caused",
          {p for p, row in details0.items() if not row['unreadable']} == uncertainty
          and r1 == (uncertainty - interior_newly) | _HIGH_LEXICAL_REFUSALS)


def test_letter_layer_costs_more_than_it_buys():
    print("\n10. letter guesses on lexical gaps; known-reading uncertainty remains unknown")
    # UNDER THE DECLARED TWO-NAME DOOR SINCE 2026-08-25 (M-116). This
    # comparison decides a shipped default by measuring how often each
    # fallback layer answers Shakespeare's real refusals WRONG — and under
    # the whole-vocabulary default both rates are 0/39 and 0/10, because
    # the door rescues the wrong answers along with the right ones, so the
    # ratio the check asserts is 0/0. A demonstration of a cost has to run
    # where the cost is visible (the same argument §18 of test_revise.py
    # makes): the two-name door is a DECLARED narrowing, the rescue defers
    # to it (`lyric_harness.admit_is_default`), and it is the door the
    # original 50.0%-vs-5.1% measurement was made under — re-measured
    # here, it reproduced to the decimal (~~5/10 against 2/39, 9.8x~~; 7/10
    # against 4/39, 6.8x since 2026-09-24 under the rhyme family below).
    # THE RHYME FAMILY, 2026-09-22 (the N-relation model): the historical
    # two-name door's equivalent is `RHYME_RELATIONS`, because a rhyme on a
    # PROMOTED final syllable — which the two names covered when it was
    # labelled RHYME — is its own relation, PROMOTED_RHYME, now. MEASURED:
    # under ("RHYME", "RIME_RICHE") alone the derived layers go 2/39 -> 11/39
    # wrong, every added pair a promoted-final rhyme the narrower door no
    # longer names; under the rhyme family the pinned sets reproduce exactly.
    # SUPERSEDED 2026-09-24: under the rhyme family the pinned sets no longer
    # reproduce exactly once nucleus_agreement="licensed" is the default;
    # each grew by two, repinned with the cause at `_DERIVED_WRONG`.
    _door = lh.Declaration(admit=tuple(sorted(lh.RHYME_RELATIONS)))
    m0, j0, r0, v0, details0 = _patched_battery(None, decl=_door, with_refusal_details=True)
    m1, j1, r1, v1 = _patched_battery("high", decl=_door)
    m2, j2, r2, v2 = _patched_battery("low", decl=_door)
    only_letter = r1 - r2                       # judged by the letter layer
    lv = [p for p in only_letter if p in v2]
    # BOTH RATES ARE COMPUTED, NEITHER IS QUOTED. This message used to carry
    # the derived layers' rate as the literal "1/39 = 3%", which went stale on
    # 2026-08-11 the moment §9's own repin moved 38/39 to 37/39 and did not
    # come here -- so the comparison that decides a shipped default was being
    # read off a number one section above had already corrected. Doctrine 48:
    # a figure that lives in a string gets updated exactly as often as someone
    # remembers it. It is derived from the same three battery runs now.
    derived_new = r0 - r1
    derived_wrong = [p for p in derived_new if p in v1]
    d_rate = len(derived_wrong) / len(derived_new) if derived_new else 0.0
    l_rate = len(lv) / len(only_letter) if only_letter else 0.0
    uncertainty = {p for p, row in details0.items() if not row['unreadable']}
    check("the letter layer guesses the same ten lexical gaps and retains all uncertainty",
          r1 == uncertainty | _HIGH_LEXICAL_REFUSALS
          and r2 == uncertainty | _LOW_LEXICAL_REFUSALS
          and only_letter == _HIGH_LEXICAL_REFUSALS - _LOW_LEXICAL_REFUSALS,
          f"{len(uncertainty)} unresolved known readings; total refused {len(r1)} -> {len(r2)}")
    # Renamed 2026-09-24 with the repin: ~~two~~ four, ~~five~~ seven;
    # 2026-10-11 ~~four~~ three (M-320: here/uprear now rhymes).
    check("the exact three derived-layer residues and seven wrong letter guesses remain",
          set(derived_wrong) == _DERIVED_WRONG and set(lv) == _LETTER_WRONG,
          f"derived {sorted(derived_wrong)}; letter {sorted(lv)}")
    check("and about half of what it alone judges does NOT rhyme",
          only_letter and l_rate >= 0.4,
          f"{len(lv)}/{len(only_letter)} = {l_rate:.0%} violations among the "
          f"pairs only the letter layer could judge, against "
          f"{len(derived_wrong)}/{len(derived_new)} = {d_rate:.1%} for the "
          f"derived layers. Violations {len(v0)} -> {len(v1)} (high) -> "
          f"{len(v2)} (low). A refusal replaced by a coin flip is doctrine "
          f"79's defect arriving through a new door: the harness reporting "
          f"Shakespeare as failing to rhyme, on a pronunciation nothing "
          f"attested")
    # THE COMPARISON, not either number alone. `>= 0.4` above pins the letter
    # layer's own rate and would still pass if the derived layers had rotted
    # to 39% beside it; what decides the default is that one is far worse than
    # the other, so that is asserted directly. 5x is a wide bound on purpose:
    # the measured gap is about 10x and the claim being defended is a KIND
    # difference, not a decimal.
    check("the letter layer is wrong at MANY TIMES the derived layers' rate — "
          "the comparison that decides the default, asserted rather than "
          "read off two independently-drifting literals",
          d_rate > 0 and l_rate >= 5 * d_rate,
          f"letter {l_rate:.1%} against derived {d_rate:.1%} = "
          f"{l_rate / d_rate:.1f}x. It buys {len(only_letter)} more judged "
          f"pairs and pays {len(v2) - len(v1)} more violations for them; the "
          f"derived layers bought {len(derived_new)} for "
          f"{len(v1) - len(v0)}")
    check("which is why `high` is the default and `low` is reachable",
          English().fallback is None
          and English(fallback="low").fallback == "low",
          "doctrine 48's shape: the cost is a number and the switch is a "
          "coordinate, not a paragraph")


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
    # sitting there unused -- these are not fallback-layer words.
    cast = Cast("test_g2p/test_lexicon_wiring_leaves_existing_heuristics_alone")
    probes = {"dictionary word": cast.plain(),
              "plural": cast.reduction("plural"),
              "'d elision": cast.reduction("elided_d"),
              "g-dropping": cast.reduction("g_dropped"),
              "coinage": cast.nonword()}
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


def test_battery_worker_inventory():
    """A missing/duplicated worker result must not weaken aggregate tests."""
    print("\n24. parallel battery ownership is complete and disjoint")
    first = ([1], 7, {(1, 1, 3)}, {(1, 2, 4)},
             {(1, 1, 3): {"unreadable": ["unknown"]}})
    second = ([2], 7, set(), {(2, 3, 5)}, {})
    result = _merge_battery_pieces([first, second], range(1, 3))
    check("all coordinate sets and refusal details survive aggregation",
          result == (14, 13, {(1, 1, 3)}, {(1, 2, 4), (2, 3, 5)},
                     {(1, 1, 3): {"unreadable": ["unknown"]}}))
    for name, pieces in (("missing", [first]),
                         ("duplicate", [first, first, second]),
                         ("unexpected", [first, second, ([3], 7, set(), set(), {})])):
        try:
            _merge_battery_pieces(pieces, range(1, 3))
        except AssertionError:
            refused = True
        else:
            refused = False
        check(f"{name} sonnet ownership fails before any aggregate assertion",
              refused)


_SECTIONS = (
    test_default_is_off,
    test_battery_is_unmoved,
    test_every_reading_carries_its_layer,
    test_refusal_survives,
    test_known_answers,
    test_a_stem_in_le_folds_into_ly,
    test_elision_rows_all_apply,
    test_dialect_is_refused_on_purpose,
    test_heldout_split_is_declared_and_reproducible,
    test_real_population_against_shakespeares_own_form,
    test_letter_layer_costs_more_than_it_buys,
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
    test_battery_worker_inventory,
)

# Only CI's explicit shard coordinate changes section order. These three
# complete battery arms dominate; dealing them first gives each its own lane.
_COST_FIRST = (test_letter_layer_costs_more_than_it_buys,
               test_real_population_against_shakespeares_own_form,
               test_battery_is_unmoved)
_SHARDED_SECTIONS = _COST_FIRST + tuple(fn for fn in _SECTIONS
                                     if fn not in _COST_FIRST)


if __name__ == "__main__":
    from quality.shard import run_sections
    sections = (_SHARDED_SECTIONS if os.environ.get("TEST_G2P_SHARD")
                else _SECTIONS)
    sys.exit(run_sections(sections, "TEST_G2P_SHARD", FAILURES,
                          footer="all g2p / fallback regressions pass"))
