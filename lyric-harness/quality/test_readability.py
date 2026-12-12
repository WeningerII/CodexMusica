#!/usr/bin/env python3
"""Regressions for the recorded refusal on an unreadable word.

The defect these guard: `lyric_harness` refuses correctly at the comparator
(relation NO_ANCHOR) and every consumer then threw the refusal away. An
unreadable end word came out as a VIOLATION reading "below theta_rhyme" in
`check_scheme`, as NOTHING AT ALL in `rhyme_graph`, and as a SILENTLY
SUBSTITUTED rhyme word in `check_qafiya`. All three say something the harness
did not measure.

Test 3 is the one that has to be checked first on any change here: where every
word is readable, NOTHING may move. A fix that quiets the refusals by also
shifting a real score has traded one silent error for another.

Tests 7-9 are the hyphen defect's own. It survived three rounds; the third
produced a wrong answer rather than a refusal (`hill-zide` scored on
`hill`); and no constructed fixture found any of it, because a constructed
fixture encodes what its author already believed about hyphens.

DRAWN, NOT CHOSEN (the owner's ruling of 7 Dec 2026: no line a test reads
is chosen by hand). The lines sections 2, 4-7, 9, 10 and 17 read, the pair
of section 8, the anchor line of section 11 and the apparatus rows of
section 12 are DRAWN by seed from the staged English collection
(`quality/corpus_lines.py`), from a pool a stated rule builds: a line
whose last word holds a hyphen and whose last piece the dictionary does
not read, a line whose end word the dictionary does not read, and so on
(`_piece_end` and its neighbours below). Every expected answer is
computed by this file's own rule from the line that was drawn, never by
asking the module under test. Where the lexicon reads a word the dictionary
file does not list (its plural and elision rules), a drawn line is passed
over by a stated PREMISE and the run prints how many. Where a check's own
subject is that two of the module's readers agree (sections 10 and 17), it
compares one reader with the other, or a built line with the drawn line it
was built from, and that agreement is the whole of its expectation. A shape the
collection holds too rarely is BUILT from a drawn line by a stated edit
(a drawn non-word written over a word, two words joined by a hyphen). The
checks of Welsh and other non-English lines were deleted the same day, by
the owner's ruling that the non-English tests go, and so were the checks
whose point was one fixed-form work, by the ruling that no check reads a
single work or a single artist (section 4 now checks the same engine
property on drawn runs; section 8 measures its class over the whole
collection). The run prints its seed; `LYRIC_DRAW_SEED` draws other lines.

CONVERTED 11 Dec 2026 (sections 1, 3, 13-16). Section 1's constructed
case is built from drawn lines: a drawn closed rhyme pair on drawn carriers
with a drawn non-word written after each end word (`_oov_lines`). Section
3's tripwire reads that drawn pair; its demo block is four drawn carriers
ending on a drawn consonance pair and a drawn rhyme pair, judged against
the cut READ from the declaration, and its syllable map is checked on
drawn lines against the dictionary's own count. Section 14 runs over EVERY
pair of the raw dictionary's open one-syllable words, no draw, and states
the explicit "gift" score against the score with the evidence left out
(the owner's ruling b); sections 15 and 16 read a drawn assonance pair on
different codas, and its near-only verdict fixture labels its records
with drawn pairs of the relation each record states. STILL TYPED, and said so here: the checks of section 12 that test one
declared row of one file's bracket tables, which name their file by its
path and find their line by its printed content. Section 11's were
drawn on 10 Dec 2026: its markup, ligature and supplied-letter lines are
drawn raw sung lines, and its follow-table mutation reads every English
file the table declares.

Run: python3 quality/test_readability.py
"""

import functools
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import (Declaration, Lexicon, best_score,  # noqa: E402
                           check_qafiya, check_scheme, infer_chains,
                           is_apparatus_line,
                           line_anchors, line_readability, raw_final_token,
                           rhyme_graph, word_syllable_map)
from quality import corpus_lines as CL  # noqa: E402
from quality.readability import (corpus_rate, read_lines,  # noqa: E402
                                 report, substitution_report)

print(f"seed {CL.seed()} ({CL.SEED_ENV} to draw others)")

FAILURES = []
LEX = Lexicon()
DECL = Declaration()

CORPUS = os.path.join(HERE, "..", "corpus")
SONG = os.path.join(CORPUS, "song")

#: Every draw's tag starts with this, so this file's draws are its own.
TAG = "test_readability"

#: THIS FILE'S OWN CUT OF A LINE. The rules below read only a `_plain` line:
#: ASCII letters, spaces and ordinary punctuation, a hyphen only between two
#: letters and an apostrophe (straight or curly) only between two letters.
#: On such a line a WORD is a run of letters, apostrophes and hyphens, and
#: its PIECES are what its hyphens part. A piece READS when the staged
#: dictionary lists it (`CL.cmudict`, the curly apostrophe read as straight,
#: case folded), and is VOICED when it reads and its first reading holds a
#: vowel.
_SHAPE = re.compile(r"[A-Za-z][A-Za-z ,.;:!?'\u2019\"-]*")
_WORD_RUN = re.compile(r"[A-Za-z'\u2019-]+")


def _plain(line):
    return (bool(_SHAPE.fullmatch(line))
            and not re.search(r"(?<![A-Za-z])-|-(?![A-Za-z])", line)
            and not re.search(r"(?<![A-Za-z])['\u2019]|['\u2019](?![A-Za-z])",
                              line))


def _words(line):
    return _WORD_RUN.findall(line)


def _pieces(word):
    return word.split("-")


def _fold(text):
    """The curly apostrophe read as straight, as the reader folds it."""
    return text.replace("\u2019", "'")


def _reads(piece):
    return _fold(piece).lower() in CL.cmudict()


def _voiced(piece):
    phones = CL.cmudict().get(_fold(piece).lower())
    return bool(phones) and any(p[-1].isdigit() for p in phones)


def _unread(word):
    """-> the pieces of `word` that do not read, folded, in order."""
    return [_fold(p) for p in _pieces(word) if not _reads(p)]


def _rest_reads(line):
    """Every piece of every word before the last reads."""
    return all(_reads(p) for w in _words(line)[:-1] for p in _pieces(w))


def _piece_end(line):
    """The end word holds a hyphen; its LAST piece does not read and an
    earlier piece is voiced; every word before it reads."""
    ws = _words(line) if _plain(line) else []
    ps = _pieces(ws[-1]) if ws else []
    return (len(ws) >= 2 and len(ps) >= 2 and not _reads(ps[-1])
            and any(_voiced(p) for p in ps[:-1]) and _rest_reads(line))


def _overstates_end(line):
    """The end word holds a hyphen; its LAST piece is voiced and an earlier
    piece does not read; every word before it reads."""
    ws = _words(line) if _plain(line) else []
    ps = _pieces(ws[-1]) if ws else []
    return (len(ws) >= 2 and len(ps) >= 2 and _voiced(ps[-1])
            and any(not _reads(p) for p in ps[:-1]) and _rest_reads(line))


def _interior_only(line):
    """The end word is one piece and voiced; a piece of a word before it does
    not read."""
    ws = _words(line) if _plain(line) else []
    return (len(ws) >= 2 and "-" not in ws[-1] and _voiced(ws[-1])
            and not _rest_reads(line))


def _token_end(line):
    """The end word is one piece the dictionary does not read; a piece of a
    word before it is voiced."""
    ws = _words(line) if _plain(line) else []
    return (len(ws) >= 2 and "-" not in ws[-1] and not _reads(ws[-1])
            and any(_voiced(p) for w in ws[:-1] for p in _pieces(w)))


def _clean_end(line):
    """Every piece reads, and the end word is one voiced piece: a carrier
    for a built end word."""
    ws = _words(line) if _plain(line) else []
    return (len(ws) >= 2 and "-" not in ws[-1] and _voiced(ws[-1])
            and _rest_reads(line))


def _lexicon_agrees(line):
    """THE PREMISE every drawn line is held to: the lexicon reads exactly the
    pieces this file's rule reads. The lexicon also derives readings the
    dictionary file does not list (a plural, an elided `'d`), so a word the
    rule calls unread can read there; such a line is passed over."""
    for w in _words(line):
        for p in _pieces(w):
            phones, oov = LEX.transcribe_word(p)
            if (bool(phones) and not oov) != _reads(p):
                return False
    return True


def _drawn(n, tag, where, spare=12):
    """-> the first n of n + `spare` lines drawn under `where` (`CL.lines`)
    that meet the premise (`_lexicon_agrees`), fewer when too few do. Prints
    how many it passed over; the caller states the premise as a CONTROL."""
    got, passed = [], 0
    for line in CL.lines(n + spare, f"{TAG}/{tag}", where=where):
        if len(got) == n:
            break
        if _lexicon_agrees(line):
            got.append(line)
        else:
            passed += 1
    if passed:
        print(f"  {tag}: {passed} drawn line(s) passed over: the lexicon and "
              f"the dictionary file disagree on a word of each")
    return got


def _swap(line, k, new):
    """`line` with its k-th word (this file's cut; negative counts from the
    end) written over by `new`, its punctuation kept."""
    m = list(_WORD_RUN.finditer(line))[k]
    return line[:m.start()] + new + line[m.end():]


def _nonword(tag, length=5):
    """A drawn non-word (`CL.nonword`), and whether the lexicon leaves it
    unread (a premise: its plural rule could read one that ends in `s`)."""
    w = CL.nonword(f"{TAG}/{tag}", length=length)
    phones, oov = LEX.transcribe_word(w)
    return w, (oov and not phones)


def _substitute(line):
    """-> the word `word_syllable_map` ends on when the end word yields no
    syllable: the last earlier word with a voiced piece, folded."""
    for w in reversed(_words(line)[:-1]):
        if any(_voiced(p) for p in _pieces(w)):
            return _fold(w)
    return None


def _vowelless_words():
    """-> the words the staged dictionary lists with phones and with a vowel
    in none of their readings (all-consonant interjections and
    abbreviations), read from the file itself, every reading."""
    readings = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            readings.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                                []).append(parts[1:])
    return sorted(w for w, rs in readings.items()
                  if not any(p[-1].isdigit() for r in rs for p in r))

@functools.lru_cache(maxsize=1)
def _raw_cmudict():
    """-> {word: set of readings}, every reading, read straight from the
    staged cmudict.dict with no loader in between."""
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                           set()).add(tuple(parts[1:]))
    return out


def _one_syllable(w):
    """-> (onset, vowel, stress digit, coda) of the word's ONE raw reading
    when it has exactly one and that reading holds one vowel (ASCII letters
    only), else None. Stress marks are off the vowel."""
    rs = _raw_cmudict().get(w) if w.isascii() and w.isalpha() else None
    if not rs or len(rs) != 1:
        return None
    r, = rs
    vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
    if len(vs) != 1:
        return None
    at = vs[0]
    return tuple(r[:at]), r[at][:-1], r[at][-1], tuple(r[at + 1:])


def _lexicon_reads_raw(w):
    """THE PREMISE a derived or drawn word is held to: the lexicon's readings
    of `w` are exactly the dictionary file's (it also adds readings the file
    does not list, a Scots vowel among them, and such a word is left out)."""
    return ({tuple(p) for p in LEX.pronunciation_variants(w)}
            == _raw_cmudict().get(w))


def _stressed_mono(w):
    """THE RULE for a one-syllable word this file pairs by its sounds: one
    raw reading, one vowel, primary stress on it, and the lexicon reads it
    so (`_lexicon_reads_raw`)."""
    s = _one_syllable(w)
    return s is not None and s[2] == "1" and _lexicon_reads_raw(w)


def _closed_mono(w):
    """`_stressed_mono` with a coda: a closed rhyme word."""
    return _stressed_mono(w) and bool(_one_syllable(w)[3])


@functools.lru_cache(maxsize=1)
def _rhyme_words():
    """-> a DRAWN closed rhyme pair (`CL.draw_word_pairs`, relation "rhyme",
    both words `_closed_mono`): the same vowel and coda, different onsets,
    so a perfect rhyme by the dictionary, judged without the engine."""
    (a, b), = CL.draw_word_pairs(1, f"{TAG}/closed-rhyme", "rhyme",
                                 where=_closed_mono)
    return a, b


@functools.lru_cache(maxsize=1)
def _rhyme_lines():
    """-> two DRAWN carrier lines (`_clean_end`) with their end words
    written over by the drawn closed rhyme pair (`_rhyme_words`, `_swap`)."""
    carriers = _drawn(2, "closed-rhyme-carriers", _clean_end)
    if len(carriers) != 2:
        raise AssertionError(
            f"PREMISE: two drawn carrier lines the lexicon reads as the "
            f"dictionary file does (seed {CL.seed()}); got {len(carriers)}")
    return tuple(_swap(c, -1, w) for c, w in zip(carriers, _rhyme_words()))


@functools.lru_cache(maxsize=1)
def _assonance_pairs():
    """-> the DRAWN assonance pairs on different codas: of 20 drawn assonance
    pairs (`CL.draw_word_pairs`, relation "assonance", both words
    `_closed_mono`), those whose raw codas differ -- the same stressed vowel
    and another consonant after it, by the dictionary, without the engine."""
    return [(a, b) for a, b in CL.draw_word_pairs(
                20, f"{TAG}/assonance", "assonance", where=_closed_mono)
            if _one_syllable(a)[3] != _one_syllable(b)[3]]


def _assonance_words():
    """-> the first of `_assonance_pairs`."""
    got = _assonance_pairs()
    if not got:
        raise AssertionError(
            f"PREMISE: one of 20 drawn closed assonance pairs (seed "
            f"{CL.seed()}) ends on two different codas")
    return got[0]


def _append(line, new):
    """`line` with `new` written after its last word, its punctuation kept
    after the new end word."""
    m = list(_WORD_RUN.finditer(line))[-1]
    return line[:m.end()] + " " + new + line[m.end():]


@functools.lru_cache(maxsize=1)
def _oov_lines():
    """THE CONSTRUCTED CASE, built from drawn lines: the two rhyme lines
    (`_rhyme_lines`) with one drawn non-word (`_nonword`) written after
    their end words. The rhyme the harness can SEE is the drawn pair, one
    token in from the end -- which is exactly the trap: a path that takes the
    last word it could read reports that pair and calls it the end rhyme."""
    nw, unread = _nonword("oov-end")
    if not unread:
        raise AssertionError(
            f"PREMISE: the drawn non-word {nw!r} (seed {CL.seed()}) is one "
            f"the lexicon leaves unread")
    a, b = _rhyme_lines()
    return _append(a, nw), _append(b, nw), nw


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------------------
def test_constructed_oov_final():
    print("\n1. the constructed case: an unreadable end word is REFUSED, and "
          "the preceding word is not promoted in its place")
    # BUILT FROM DRAWN LINES (`_oov_lines`): a drawn closed rhyme pair on
    # two drawn carrier lines, a drawn non-word written after each end word.
    oov_a, oov_b, nw = _oov_lines()
    ok_a, ok_b = _rhyme_lines()
    seen = _rhyme_words()
    print(f"  built: {oov_a!r} / {oov_b!r}")

    ancs, last, oov = line_anchors(LEX, oov_a)
    check("line_anchors yields no anchor", ancs == [],
          "an anchor here would have to be invented")
    check("the end word reported is the RAW final token, not the last "
          "readable one", last == nw, f"last={last!r}; built end {nw!r}")
    check("raw_final_token agrees", raw_final_token(oov_a) == nw)
    check("the OOV word is in the third return value", oov == [nw],
          f"{oov!r}")

    rec = line_readability(LEX, oov_a)
    check("the record says the line is unreadable",
          rec["final_unreadable"] and not rec["readable"])
    check("the record names the instrument, not the poet",
          "CMUdict" in rec["reason"] and "UNKNOWN, not absent" in rec["reason"],
          rec["reason"])
    check("the record refuses a G2P fallback in so many words",
          "no G2P fallback" in rec["reason"])

    s = best_score(*[line_anchors(LEX, t)[0] for t in (oov_a, oov_b)],
                   DECL, nw, nw)
    check("the comparator refuses rather than scoring",
          s["relations"] == frozenset({"NO_ANCHOR"}))
    # REMOVED 2026-12-11: the REPEAT check repeated the NO_ANCHOR pin just above (relations == {NO_ANCHOR} admits no REPEAT).

    res = check_scheme(LEX, [oov_a, oov_b], "AA", DECL)
    # REMOVED 2026-12-11: the violation, refusal-count, refusal-names and denominator checks here repeated §2 (no violation, pairs_refused 1, pairs_judged 0) and §4 (every refused pair recorded and named, judged + refused == mandated); the per-line record below is asserted nowhere else and stays.
    check("a per-line readability record is attached",
          len(res["readability"]) == 2
          and all(r["final_unreadable"] for r in res["readability"]))

    g = rhyme_graph(LEX, [oov_a, oov_b], DECL)
    check("rhyme_graph names the unreadable nodes rather than dropping them",
          [u["line"] for u in g["unreadable_nodes"]] == [1, 2],
          "the node used to go silent: no edge, no oov, no trace")
    check("rhyme_graph names the refused edge",
          len(g["refused_edges"]) == 1 and g["pairs_judged"] == 0)

    ch = infer_chains(LEX, [ok_a, oov_a, ok_b], DECL)
    fillers = [f for c in ch for f in c["fillers"]]
    unread = [u for c in ch for u in c["unreadable"]]
    check("the unreadable line lands as a FILLER, as it always did",
          fillers == [(2, nw)], f"{fillers!r}")
    check("and its unreadability is now recorded there",
          len(unread) == 1 and unread[0]["role"] == "filler"
          and unread[0]["line"] == 2,
          "the per-chain oov field used to cover MEMBERS only, so it "
          "systematically missed the one role an unreadable line can take")
    check("the chain's oov field covers fillers too",
          any(c["oov"] == [nw] for c in ch))

    q = check_qafiya(LEX, [oov_a, oov_b], DECL)
    endwords = [ew for _, ew, _ in q["audit"]]
    check("check_qafiya does NOT report the readable word before the end "
          "word as the rhyme word",
          not any(str(ew).lower() in seen for ew in endwords),
          f"reported {endwords}, the seen pair {seen} -- this is "
          f"relations.py's _loci('line_final_token') bug, and the shipped "
          f"file had it")
    check("check_qafiya refuses and says so", q["lines_refused"] == 2
          and all("REFUSED" in d[0] for _, _, d in q["audit"]))
    check("a refused line contributes nothing to the established profile",
          q["profile"]["rawi"] is None,
          "one substituted function word used to move the majority rawi for "
          "every other line in the poem")
    check("an unreadable line is NOT reported as a licensed refrain",
          not any("licensed" in d for _, _, ds in q["audit"] for d in ds),
          "None used to mean 'radif/refrain line: licensed'")

    check("no pronunciation was invented for the drawn non-word",
          LEX.transcribe_word(nw) == ([], True))


# ---------------------------------------------------------------------------
def test_real_corpus_line():
    print("\n2. two DRAWN neighbouring lines of one song whose end words the "
          "dictionary does not read")
    # The pool: runs of two neighbouring sung lines of one song (`CL.runs`),
    # each ending on one word the dictionary does not read with a voiced
    # word before it (`_token_end`). The first run the lexicon reads as the
    # dictionary file does is kept (the PREMISE, stated as a CONTROL).
    found = [r["lines"] for r in CL.runs(12, 2, f"{TAG}/couplet",
                                         where=lambda r: all(map(_token_end, r)))]
    pair = next((p for p in found if all(map(_lexicon_agrees, p))), None)
    passed = found.index(pair) if pair in found else len(found)
    if passed:
        print(f"  couplet: {passed} drawn run(s) passed over: the lexicon and "
              f"the dictionary file disagree on a word of each")
    check("CONTROL: a drawn couplet whose words the lexicon reads exactly as "
          "the dictionary file does", pair is not None,
          f"{len(found)} runs drawn")
    if pair is None:
        return
    a, b = pair
    ends = [_fold(_words(x)[-1]) for x in pair]
    check("each line's end word is its own last word, folded",
          [raw_final_token(a), raw_final_token(b)] == ends,
          f"{a!r} / {b!r}")

    # Whether or not the two rhyme, the harness cannot read either end word,
    # and the ONLY honest output is a refusal -- not "they rhyme" and not
    # "they do not".
    res = check_scheme(LEX, [a, b], "AA", DECL)
    check("the couplet is NOT reported as failing to rhyme",
          res["violations"] == [],
          "the harness has no dictionary entry for either end word")
    check("the refusal is recorded", res["pairs_refused"] == 1
          and res["pairs_judged"] == 0)
    check("the harness does not claim they rhyme either",
          all(p["relations"] == ["NO_ANCHOR"] for p in res["pair_scores"]),
          "refusing is not the same as answering no, and not the same as yes")

    subs = substitution_report(LEX, [a, b])
    want = [_substitute(a), _substitute(b)]
    check("both lines would have had their rhyme word substituted, each by "
          "its last earlier word that has a vowel",
          [s["would_have_used"] for s in subs] == want,
          f"{[(s['true_final'], s['would_have_used']) for s in subs]}; "
          f"this file's rule: {want}")

    rep = report(LEX, [a, b])
    check("the report emits an UNREADABLE_END_WORD finding, and beside it "
          "the SUBSTITUTED_END_WORD note that names the word each end word "
          "would have been rhymed on instead (WIRED 2026-08-14; before that "
          "the count reached `main()` and the WORDS reached nothing)",
          [f.code for f in rep["findings"]] == ["UNREADABLE_END_WORD",
                                                "SUBSTITUTED_END_WORD"],
          f"{[f.code for f in rep['findings']]}")
    check("the finding carries the line numbers",
          rep["findings"][0].locations == [1, 2])
    subst = next((f for f in rep["findings"]
                  if f.code == "SUBSTITUTED_END_WORD"), None)
    check("...and it is a NOTE, not a second charge: the LINE is already "
          "flagged above and what this adds is which WORD",
          subst is not None and subst.severity == "note"
          and subst.locations == [1, 2]
          and all(repr(w) in subst.message for w in ends + want),
          f"{subst and subst.severity} {subst and subst.locations} :: "
          f"{subst and subst.message}")


# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _consonance_words():
    """-> a DRAWN consonance pair: 200 song end words drawn by seed
    (`CL.draw_words`) that are `_closed_mono`, grouped by their raw coda; a
    coda held by two different vowels is picked by seed, and a word of each.
    The same coda on different vowels: consonance by the dictionary, judged
    without the engine."""
    by = {}
    for d in CL.draw_words(200, f"{TAG}/consonance", where=_closed_mono):
        _, v, _, coda = _one_syllable(d["word"])
        by.setdefault(coda, {}).setdefault(v, []).append(d["word"])
    codas = sorted(c for c, vs in by.items() if len(vs) >= 2)
    if not codas:
        raise AssertionError(
            f"PREMISE: 200 drawn closed one-syllable end words (seed "
            f"{CL.seed()}) hold a coda on two different vowels")
    rng = random.Random(f"{CL.seed()}/{TAG}/consonance")
    v1, v2 = rng.sample(sorted(by[rng.choice(codas)].items()), 2)
    return rng.choice(v1[1]), rng.choice(v2[1])


def _syllables_settled(line):
    """THE RULE for a line whose syllable count the dictionary settles: a
    `_plain` line of two words or more, no hyphen, every word read by the
    dictionary file, every raw reading of a word holding the same number of
    vowels, and the lexicon's readings of it holding that number too."""
    ws = _words(line) if _plain(line) else []
    if len(ws) < 2 or any("-" in w for w in ws):
        return False
    for w in ws:
        k = _fold(w).lower()
        counts = {sum(p[-1].isdigit() for p in r)
                  for r in _raw_cmudict().get(k, ())}
        counts |= {sum(p[-1].isdigit() for p in r)
                   for r in LEX.pronunciation_variants(k)}
        if len(counts) != 1:
            return False
    return True


#: How many drawn lines the syllable-map tripwire reads.
SYLLABLE_MAP_LINES = 50


def test_readable_pairs_are_untouched():
    print("\n3. TRIPWIRE: where every word is readable, nothing moves")
    # DRAWN (`_rhyme_lines`): a closed rhyme pair by the dictionary on two
    # drawn carrier lines.
    ok_a, ok_b = _rhyme_lines()
    wa, wb = _rhyme_words()
    print(f"  drawn: {ok_a!r} / {ok_b!r}")

    aa, _, _ = line_anchors(LEX, ok_a)
    bb, _, _ = line_anchors(LEX, ok_b)
    s = best_score(aa, bb, DECL, wa, wb)
    check("a drawn closed rhyme pair scores exactly 1.0 and stands in RHYME "
          "(and ASSONANCE and CONSONANCE — a perfect rhyme is all three)",
          s["total"] == 1.0
          and s["relations"] == frozenset({"RHYME", "ASSONANCE",
                                           "CONSONANCE"})
          and s["flags"] == [],
          f"{wa}/{wb}: {s['total']} {sorted(s['relations'])} {s['flags']}")

    res = check_scheme(LEX, [ok_a, ok_b], "AA", DECL)
    check("a readable mandated pair has no violation and no refusal",
          res["violations"] == [] and res["refusals"] == [])
    check("every mandated pair was judged",
          res["pairs_judged"] == res["pairs_mandated"] == 1)
    check("the readability records are clean and carry no reason",
          all(r["readable"] and r["reason"] is None
              for r in res["readability"]))

    # The demo's planted-failure block, BUILT FROM DRAWN LINES: four drawn
    # carriers (`_clean_end`) ending, under AABB, on a drawn consonance pair
    # (`_consonance_words`: the same coda on different vowels) and a drawn
    # closed rhyme pair. The cut is READ from the declaration the engine
    # uses (`DECL.theta_by_relation`), never typed: whether the consonance
    # pair violates a declared scalar door is decided by its own score
    # against that cut, and the check states both branches.
    # REMOVED 2026-12-11: the demo's six pinned pair scores (a measured snapshot of the engine's own output on four typed lines; the E-5 score move it recorded is audit_register.py D18's, run in CI by `audit_register.py --check`).
    carriers = _drawn(4, "demo-carriers", _clean_end)
    if len(carriers) != 4:
        raise AssertionError(
            f"PREMISE: four drawn carrier lines the lexicon reads as the "
            f"dictionary file does (seed {CL.seed()}); got {len(carriers)}")
    (r1, r2), = CL.draw_word_pairs(1, f"{TAG}/demo-rhyme", "rhyme",
                                   where=_closed_mono)
    c1, c2 = _consonance_words()
    demo = [_swap(c, -1, w) for c, w in zip(carriers, (c1, c2, r1, r2))]
    print(f"  demo ends: {c1}/{c2} (consonance), {r1}/{r2} (rhyme)")
    d = check_scheme(LEX, demo, "AABB", DECL)
    _p34 = next(p for p in d["pair_scores"] if p["lines"] == (3, 4))
    _p12 = next(p for p in d["pair_scores"] if p["lines"] == (1, 2))
    cut = DECL.theta_by_relation.get("CONSONANCE", DECL.theta_rhyme)
    # A door judges each relation at that relation's OWN best total
    # (`relation_totals`: a `best_score` search keeps, per relation, the
    # best comparison supporting it), which need not be the pair's score.
    # Read here from the comparator on the same two lines, so the branch is
    # the door's input, not its verdict.
    import lyric_harness as _LH
    _s12 = best_score(line_anchors(LEX, demo[0])[0],
                      line_anchors(LEX, demo[1])[0], DECL, c1, c2)
    cons = _LH.relation_totals(_s12).get("CONSONANCE")
    check("CONTROL: the comparator on the two lines gives the pair's "
          "reported score and a CONSONANCE total",
          _s12["total"] == _p12["score"] and cons is not None,
          f"{_s12['total']} / {_p12['score']}; CONSONANCE {cons}")
    under = cons is not None and cons < cut
    print(f"  {c1}/{c2} scores {_p12['score']}, its CONSONANCE total {cons} "
          f"against the CONSONANCE cut {cut}: "
          f"{'under' if under else 'at or over'} it")
    check("...and every pair's relations include the SCHEMAS it stands in, "
          "not only the coarse ones: the rhyme pair stands in `perfect "
          "rhyme` and `assonance` and `consonance`; the consonance pair in "
          "`consonance` and not `perfect rhyme`",
          {"perfect rhyme", "assonance", "consonance"} <= set(_p34["relations"])
          and "consonance" in _p12["relations"]
          and "perfect rhyme" not in _p12["relations"],
          f"{_p34['relations']} / {_p12['relations']}")
    # Under the whole-vocabulary DEFAULT a pair standing in the consonance
    # schema is satisfied (M-116): under its cut by the rescue, which names
    # the schemas that answered; at or over it by the cut itself.
    check("under the whole-vocabulary DEFAULT the consonance pair is "
          "SATISFIED, and under its cut the pair's schema record names the "
          "schemas it stands in",
          d["violations"] == []
          and (not under
               or any(s["lines"] == (1, 2)
                      and "consonance" in s["satisfied_by"]
                      for s in d["pairs_schema_satisfied"])),
          str(d["violations"]) + " :: "
          + str(d.get("pairs_schema_satisfied")))
    from lyric_harness import Declaration as _Decl
    _scal = check_scheme(LEX, demo, "AABB",
                         _Decl(admit=("CONSONANCE", "RHYME", "RIME_RICHE")))
    _narrow = check_scheme(LEX, demo, "AABB",
                           _Decl(admit=("RHYME", "RIME_RICHE")))
    want = [(1, 2, _p12["score"])]
    check("...and under a DECLARED door the consonance pair is judged by the "
          "door: a rhyme-only door refuses it on the RELATION at its score; "
          "a door that admits CONSONANCE refuses it on the SCALAR exactly "
          "when its score is under the cut read from the declaration, and "
          "admits it otherwise; neither is silently overridden by the "
          "default's rescue (doctrine 1)",
          [v[:3] for v in _narrow["violations"]] == want
          and "is in the declared admit set" in _narrow["violations"][0][3]
          and ([v[:3] for v in _scal["violations"]] == (want if under else [])
               and (not under
                    or "below the cut of every admitted relation it stands "
                       f"in: CONSONANCE {cons} < {cut}"
                       in _scal["violations"][0][3])),
          f"narrowed: {_narrow['violations']!r}; "
          f"scalar-door: {_scal['violations']!r}")
    check("the demo refuses nothing", d["pairs_refused"] == 0)

    # REMOVED 2026-12-11: the demo graph snapshot (one edge, one clique, typed from the engine's own output); the rhyme pair's RHYME+ASSONANCE+CONSONANCE standing is the tripwire check at the top of this section.

    # word_syllable_map must not have moved for readable text: it feeds
    # internal_matches, rhyme_density, consonant_skeleton and cynghanedd.
    # DRAWN lines whose syllable count the dictionary settles
    # (`_syllables_settled`); the count expected is the dictionary's
    # (`CL.syllables`), never the code under test's.
    lines = _drawn(SYLLABLE_MAP_LINES, "syllable-map", _syllables_settled,
                   spare=SYLLABLE_MAP_LINES)
    check(f"CONTROL: {SYLLABLE_MAP_LINES} drawn lines whose words the "
          f"lexicon reads as the dictionary file does",
          len(lines) == SYLLABLE_MAP_LINES, f"{len(lines)} kept")
    off = []
    for line in lines:
        m = word_syllable_map(LEX, line)
        last = _fold(m[-1]["word"]).lower().strip("'\".,;:!?()[]") if m else None
        if len(m) != CL.syllables(line) or last != _fold(_words(line)[-1]).lower():
            off.append((line, len(m), CL.syllables(line), last))
    check("word_syllable_map is unchanged on readable text: one entry per "
          "dictionary syllable, the last on the line's end word",
          not off, f"{len(off)} of {len(lines)} off: {off[:3]!r}")


# ---------------------------------------------------------------------------
#: How many runs of four neighbouring lines §4 draws of each kind, and the
#: scheme each run is held to.
SPLIT_RUNS = 20
SPLIT_SCHEME = "ABAB"


def _end_refused(line):
    """THIS FILE'S RULE for an end word the harness must refuse: a word of
    one piece that is not voiced (unread, or read with no vowel), or a
    compound whose LAST piece does not read."""
    last = _words(line)[-1]
    ps = _pieces(last)
    return not _voiced(last) if len(ps) == 1 else not _reads(ps[-1])


def _split_line(line):
    """A line `_end_refused` can judge: `_plain`, two words or more, and no
    piece of its end word read with no vowel inside a compound (where the
    rule above and the lexicon's compound reading could part)."""
    if not _plain(line) or len(_words(line)) < 2:
        return False
    ps = _pieces(_words(line)[-1])
    return len(ps) == 1 or all(_voiced(p) or not _reads(p) for p in ps)


def _end_agrees(line):
    """THE PREMISE for §4: the lexicon reads the end word's pieces exactly as
    this file's rule does."""
    for p in _pieces(_words(line)[-1]):
        phones, oov = LEX.transcribe_word(p)
        if (bool(phones) and not oov) != _reads(p):
            return False
    return True


def test_refusals_are_split_out_not_deleted():
    print("\n4. drawn runs: the refusals were SPLIT OUT, not deleted")
    # This section read one fixed-form work until 7 Dec 2026, when the
    # owner ruled that no check may read a single work or a single artist.
    # Its pins (how many items the work parses into, how many pairs its
    # scheme mandates, its recorded violation, refusal and judged counts)
    # were facts about that work and were deleted with it. What they
    # guarded is a property of the engine, checked here on drawn runs of
    # four neighbouring lines of one song (`CL.runs`) from the whole English
    # collection, each held to `SPLIT_SCHEME`: half the runs hold an end
    # word this file's rule refuses (`_end_refused`), half are drawn with no
    # such condition. A run is passed over when the lexicon reads an end
    # word otherwise than the rule does (the PREMISE, `_end_agrees`).
    mandated_of = [(i, j) for i in range(4) for j in range(i + 1, 4)
                   if SPLIT_SCHEME[i] == SPLIT_SCHEME[j]]
    runs, passed = [], 0
    for kind, rule in (("refusing", lambda r: all(map(_split_line, r))
                        and any(map(_end_refused, r))),
                       ("any", lambda r: all(map(_split_line, r)))):
        got = 0
        for run in CL.runs(3 * SPLIT_RUNS, 4, f"{TAG}/split/{kind}",
                           where=rule):
            if got == SPLIT_RUNS:
                break
            if all(map(_end_agrees, run["lines"])):
                runs.append(run["lines"])
                got += 1
            else:
                passed += 1
    if passed:
        print(f"  split: {passed} drawn run(s) passed over: the lexicon and "
              f"the dictionary file disagree on an end word")
    check(f"CONTROL: {2 * SPLIT_RUNS} drawn runs whose end words the lexicon "
          f"reads as the dictionary file does", len(runs) == 2 * SPLIT_RUNS,
          f"{len(runs)} kept")
    mandated = judged = refused = violations = 0
    want_refused = lost = mislabelled = miscounted = 0
    unnamed = []
    for lines in runs:
        r = check_scheme(LEX, lines, SPLIT_SCHEME, DECL)
        mandated += r["pairs_mandated"]
        judged += r["pairs_judged"]
        refused += r["pairs_refused"]
        violations += len(r["violations"])
        miscounted += (r["pairs_mandated"] != len(mandated_of)
                       or r["pairs_judged"] + r["pairs_refused"]
                       != r["pairs_mandated"]
                       or len(r["violations"]) > r["pairs_judged"])
        held = {tuple(x["lines"]): x for x in r["refusals"]}
        charged = {tuple(v[:2]) for v in r["violations"]}
        for i, j in mandated_of:
            bad = [k for k in (i, j) if _end_refused(lines[k])]
            if not bad:
                continue
            want_refused += 1
            pair = (i + 1, j + 1)
            if pair not in held:
                lost += 1
            elif held[pair]["unreadable"] != [_fold(_words(lines[k])[-1])
                                              for k in bad]:
                unnamed.append((held[pair]["unreadable"], pair))
            mislabelled += pair in charged
    check("CONTROL: the drawn runs hold mandated pairs this file's rule "
          "refuses and pairs it does not", 0 < want_refused < mandated,
          f"{want_refused} of {mandated} mandated pairs")
    check("every run's mandated pairs are the scheme's, and every one is "
          "accounted for: judged + refused == mandated, violations within "
          "the judged", miscounted == 0 and judged + refused == mandated,
          f"{miscounted} runs miscounted; {judged} judged + {refused} "
          f"refused of {mandated}")
    check("every mandated pair with an end word the rule refuses is REFUSED "
          "— recorded, not deleted", lost == 0 and refused >= want_refused,
          f"{lost} of {want_refused} not recorded as refusals")
    check("...and none of them is counted as a violation — nothing was "
          "invented", mislabelled == 0,
          f"{mislabelled} refused pairs charged as violations; {violations} "
          f"violations in all")
    check("each refusal names the end word(s) that could not be read, as the "
          "line spells them (folded)", not unnamed, f"{unnamed[:3]!r}")


# ---------------------------------------------------------------------------
def test_corpus_song_rate_is_pinned():
    print("\n5. corpus/song/ unreadable-end-word rate — fails if it moves")
    import glob
    # SCOPED TO ENGLISH 2026-08-10, when corpus/song/ stopped being
    # monolingual. This rate is a fact about CMUdict reading English song
    # text. Running it over 花間集 or the Kanteletar would not raise the
    # number, it would make it a category error -- 100% of a Welsh file is
    # "unreadable" to an English dictionary, which says nothing about either.
    # A rate over a mixture reads the mixture (doctrine 8/32), and the file
    # set is part of the number (doctrine 58).
    paths = sorted(glob.glob(os.path.join(SONG, "eng_*.txt")))
    others = sorted(glob.glob(os.path.join(SONG, "*.txt")))
    # REPINNED 2026-08-20: 143 -> 388 (the Scots anthology mass
    # load, rev-2 restage)
    # REPINNED 2026-08-20 (Tier-1 concurrent load): 388 -> 622 files.
    # REPINNED 2026-08-20 (Phase-1): 622 -> 616 -> 1049 files.
    # REPINNED 2026-08-20 (one author's twin file merged): 1049 -> 1048. Every
    # readability RATE below is unmoved: the merge rehoused 6 items and
    # changed no verse byte, so only the file count moves. That the rates
    # hold across a merge is the check that it was a merge.
    # REPINNED 2026-10-04 (the refrain hymn load): 1297 -> 1344, the 47
    # new `eng_hymn_*` files.
    check("1344 ENGLISH song files present", len(paths) == 1344, f"{len(paths)}")
    check("and the corpus is no longer monolingual, which is why the scope "
          "is now explicit", len(others) > len(paths),
          f"{len(others)} files total across "
          f"{len(set(os.path.basename(p).split('_')[0] for p in others))} "
          f"language prefixes; MISSING K-6")
    r = corpus_rate(LEX, paths)
    # Pinned 2026-08-10 against the shipped cmudict.dict and the line
    # definition in quality/readability.read_lines (stripped, non-empty, has a
    # Latin letter) counted over lines that yield at least one word token.
    # Doctrine 58: the setting is written next to the number.
    # REPINNED 2026-08-11 after the attribution cell removed 819 duplicated
    # lines from the two Lyrical Ballads files and one hymn from the Tate
    # file. The interesting part is the DIRECTION: the corpus lost lines and
    # the unreadable RATE went UP, 5.2677% -> 5.2873%, because only 6 of the
    # 819 lines that left had an unreadable end word. The duplicated material
    # was the readable kind, so every rate measured over this corpus before
    # 2026-08-11 was diluted by text that was in it twice.
    #
    # REPINNED AGAIN 2026-08-11, cell AC, after 63 further near-duplicate
    # items came out — the same poem in two printings, which no hash sees.
    # 189,985 -> 188,805 countable, 10,045 -> 10,044 unreadable, 5.2873% ->
    # 5.3198%. THE DIRECTION REPLICATES, and on a population three times the
    # size of the one that first showed it: 1,221 VERSE lines left and only 10
    # of them had an unreadable end word, 0.8% against the corpus's 6.0%.
    #
    # AND THE DENOMINATOR WAS NOT WHAT THE PIN'S NAME SAID IT WAS, which cell
    # AC measured while repinning: `read_lines` was "stripped, non-empty, has
    # a Latin letter" and NOTHING MORE, so the 188,805 "countable lines" were
    #
    #     VERSE                  151,898   9,078 unreadable    5.9764%
    #     [VERSE n] markers       29,990      27               0.09%
    #     --- TITLE: lines         4,930     612              12.41%
    #     other `--- ` lines         449     183              40.76%
    #     `#` header lines         1,538     144               9.36%
    #     ------------------------------------------------------------
    #     TOTAL                  188,805  10,044               5.3198%
    #
    # 19.5% of that denominator was not verse — the headline 5.32% was 5.98%
    # on verse alone, diluted by 29,990 `[VERSE n]` markers that are
    # countable, almost always readable, and are not lines of a poem.
    #
    # FIXED 2026-08-12: `read_lines` now excludes `#`/`--- `/`[`-prefixed
    # apparatus lines, matching every other reader in the project (including
    # `quality/grid.py`'s `read_marked_songs` over these SAME files, which
    # already drew this line). This REPIN is a RULE change, not a corpus
    # change, and it is the one cell AC's own comment predicted almost
    # exactly: 151,898 countable lines and 9,078 token-unreadable at
    # 5.9764% is EXACTLY cell AC's hand-computed "VERSE LINES ONLY" row
    # above, now the denominator `read_lines` itself produces rather than a
    # subset someone had to compute by hand to see the true rate.
    #
    # THE HYPHEN REFUSAL'S price is now 174, not 187 — the other 13 were on
    # `--- TITLE:`/`#` lines that no longer reach the denominator at all
    # (doctrine 91, the count is a coordinate of the rendering, and the
    # rendering just changed).
    #
    # REPINNED 2026-08-13, 151,898 -> 151,894, AND THE REPIN CLOSES A RECORD
    # THAT DISAGREED WITH ITSELF RATHER THAN OPENING ONE. The 2026-08-12 fix
    # above wrote the apparatus rule into `read_lines` a SECOND time instead
    # of calling `lyric_harness.is_apparatus_line`, and it wrote it
    # differently: `--- ` with a trailing space against the centre's `---`.
    # The two agree on `--- TITLE:` and on every ordinary source note and
    # disagree on a RULE, so the divergence sat in the one place a reader
    # would never look — a run of four or more hyphens is not `--- `.
    #
    # THE WHOLE COST, MEASURED BEFORE IT WAS APPLIED: FOUR lines, and all four
    # are epigraphs in one file, each opening on four hyphens and an opening
    # quote. An epigraph is apparatus to every other reader in this repo and
    # was verse to this one alone. Nothing else in 143 files changes, and the
    # battery's file carried no apparatus line under EITHER spelling (0 of
    # 3,005 lines), so that battery was untouched BY CONSTRUCTION and not
    # merely observed to be.
    #
    # AND 151,894 IS NOT A NEW NUMBER — it is the one already recorded in
    # `quality/RESULTS_HYPHEN_REFUSAL.md` (twice), in `quality/readability.py`
    # module docstring, and in `lyric_harness.token_pieces`, whose own
    # docstring said in as many words that `read_lines` "returns 151,898 on
    # the current corpus, matching this figure rather than ...". The record
    # held BOTH figures for a day and this test pinned the minority one; there
    # is one figure now, and it is the one the other four sites already had.
    #
    # NO RATE MOVES MATERIALLY, which is the check that this was a DENOMINATOR
    # correction and not an ingestion change: all four end words (`merely`,
    # `aloud`, `days`, `divine`) are in CMUdict, so 9,078 / 174 / 149 / 8,842
    # are byte-identical and only the divisor falls — 5.97638% -> 5.97654%
    # and 6.09093% -> 6.09109%, both inside the 1e-5 tolerances the two
    # checks below carry. Doctrine 58: the tolerance is part of the pin, so
    # the movement it absorbs is written down instead of being invisible.
    # REPINNED 2026-08-19 (batches 1-2): 151894 -> 152911 -> 153224 lines.
    # REPINNED 2026-08-20 (the Scots anthology mass load, 245 files / 812 songs
    # after the same sitting's rev-2 restage): 153224 -> 179193 countable
    # lines. THE RATE MOVES AND THE MOVE IS THE
    # CORPUS, NOT A RULE: token-unreadable rises 5.94% -> 6.51% because the
    # new files are SCOTS -- kye/waes/gudeman are exactly what CMUdict
    # cannot read, the same reason the Dorset and Scots files were already this
    # corpus's refusal concentration (doctrine 67: measure WHERE it falls).
    # REPINNED 2026-08-20 (Phase-1): 194833 -> 249254 countable lines,
    # and the token rate falls again, 6.23% -> 5.88%: Oxford and Poems
    # of American History are standard literary English, so they
    # dilute the Scots concentration the anthology load created. The
    # direction is the corpus's composition, never a rule change.
    # REPINNED 2026-08-20 (Tier-1 concurrent load): 179193 -> 194935
    # countable lines, and the token rate FALLS 6.51% -> 6.23% — the same
    # doctrine-67 argument in the other direction: the five Tier-1
    # anthologies are mostly standard literary English (American, Victorian,
    # Elizabethan), so the Scots concentration the mass load created is
    # diluted, not repaired.
    # REPINNED 2026-08-21 — THE TOKENISER'S LETTER REPERTOIRE, and every
    # figure in this block moves for one reason. `lyric_harness.line_tokens`
    # and `Lexicon.transcribe` both matched `[A-Za-z...]` until this date, so
    # a printed English word carrying a diacritic was not one word to this
    # harness: a Dorset `A-baggèn` tokenised as `A-bagg` + `n`, `jaÿ` as `ja`,
    # and Welsh printed in an `eng_` file gave `tân` -> `t` + `n`, END WORD
    # `n`. `LATIN_SCRIPT` is the declared repertoire now (0 Latin-named
    # letters in `corpus/` fall outside it) and every count here is the
    # harness looking at the RIGHT WORD for the first time.
    #
    # THE DIRECTION IS UP AND THAT IS THE POINT (doctrine 79 — a refusal is
    # not a failure). The end-word refusal rate rises 5.74% -> 6.2611%
    # because a fragment that CMUdict happened to list (`n`, `ja`) used to
    # read, and the whole word honestly does not. Nothing was lost: the
    # battery's counts were byte-identical either side (1064/1014/50/82)
    # because its file is pure ASCII, which is the control that says this
    # moved only what was already wrong.
    #
    # AND THE TWO HALVES HAD TO MOVE TOGETHER. With `line_tokens` widened and
    # `Lexicon.transcribe` not, the two DISAGREED about what a word is, and
    # `line_anchors` glued transcribe's two letter-name syllables (T-IY,
    # EH-N) onto line_tokens' one word `tân` and reported the line READABLE —
    # anchored on a spelling-out of its own rhyme word. `substituted_silent`
    # went 2 -> 1,462 under the half-fix and is back at 2 with both sites on
    # the one definition, which is the number that proves they agree.
    #
    # -14 on `lines_countable` is NOT this change: it is the 14 pìobaireachd
    # movement headings that stopped being verse lines the same sitting
    # (`MISSING.md` M-25(a)).
    # REPINNED 2026-08-28 (M-47/M-27): the bracket-apparatus reader landed —
    # wrapped Gutenberg notes are followed to their close in the files that
    # declare the convention (423 lines of editorial prose leave the sung
    # stream), footnote anchors stop being end words, the `[oe]` ligature
    # and the PG diacritic markup become their letters, and the orphan
    # caption tails leave. Every moved figure below moves for that one
    # reason and carries its ladder; `unreadable_final_piece` (428) and
    # `rate_token`'s band are measured UNMOVED, which is the control that
    # the reader change landed where it aimed.
    # REPINNED AGAIN 2026-08-28 (M-152, same day): the bracketed-VERSE
    # convention — keep the body, strip the brackets. 282402 -> 282397,
    # and the -5 is three deltas that carry their own signs: +16 sung
    # lines RECOVERED (a hymn file's 14 stanza openers, one in another
    # file, a ballad opera's one `[Music:` opener carrying its first sung
    # line), -18 editorial/direction lines dropped (11 sidenote dialogue
    # lines, 3 stage directions, 2 dedications, an orphan note tail, a gloss
    # close), and -3 from the balanced-close amendment to M-47's own scan.
    # EVERY refusal count below is measured byte-identical across this
    # repin — the convention moved which lines are SUNG and moved no
    # refusal, which is the control that it landed where it aimed (the
    # rates move only in their sixth decimal, inside the pinned 1e-5).
    # REPINNED 2026-09-08 after the reviewed corpus apparatus corrections
    # (CORPUS_EDITORIAL_REVIEW.json). Runtime keeps all editions; this measures
    # the source reader, independently of calibration's one-work weighting.
    # 282397 -> 281903 countable;17255 ->17213 token refusals;428 piece refusals
    # unchanged. Substitutions16686 ->16652, with no remaining silent anchor.
    # REPINNED 2026-09-15 from the complete before/after apparatus census:
    # countable 281903 -> 281764; token refusals 17213 -> 17202; total
    # refusals 17641 -> 17630; substitutions 16652 -> 16650; non-substituted
    # refusals 989 -> 980. Piece refusals remain 428 and silent substitutions
    # remain zero. This source-reader population is not the weighted
    # calibration population. Both full runs are retained with the batch.
    # REPINNED 2026-10-04, ONE LOADING BATCH IN THREE MEASURED STEPS (the
    # base and the first two steps run on worktrees of their commits, the
    # label-pass step on the live tree at HEAD, whose readability inputs are
    # 5b3ba18c's; base f9bc020c reproduces every 2026-09-15 figure exactly):
    #                     base    +hymns      +M-25(a)  +label pass
    #   countable       281764      283404     281834     280510
    #   token refusals   17202       17237      16939      16748
    #   piece refusals     428         429        422        422
    #   total refusals   17630       17666      17361      17170
    #   substitutions    16650       16685      16584      16512
    #   no anchor          980         981        777        658
    #   hyphen pop         638         639        632        632
    # The 73 hymns add 1,640 sung lines and only 36 refusals (2.2%, against
    # the corpus's ~6%: plain hymn diction). The two apparatus passes take
    # 2,894 lines out of the sung stream, and 496 refusals go with them -- a
    # refusal rate of 17% on what left, nearly three times the corpus's.
    # Silent substitutions stay at zero and the report-layer hyphen count
    # stays at 210 throughout.
    # REPINNED 2026-10-13, THE READER BATCH (reader scheme v2; v1 reproduces
    # every figure above, `quality/test_reader.py` section 1), measured with
    # this test's own `corpus_rate` and diffed line by line against v1:
    #                         v1      v2
    #   countable         280510  280511   +1: an all-aside line ends
    #                                       on its margin number `10` now
    #   token refusals     16748   16745   -18 to cause NUMERAL (`considereth;
    #                                       70`, a `Psalm xix. 1.` citation),
    #                                       +15 from PIECE (below)
    #   numeral refusals       0     558   539 lines that READ on the word
    #                                       before a final numeral (`'62`, a
    #                                       file's margin numbers `heart. 10`)
    #                                       + the 18 + the 1
    #   piece refusals       422     407   -15: `us--Pish`, `cometh--Onora`,
    #                                       `you--naething` end on their last
    #                                       word alone, and it does not read
    #   total refusals     17170   17710
    #   substitutions      16512   17066   the numeral end words: the map's
    #                                       last word is the one before them
    #   no anchor            658     644
    #   hyphen pop           632     607   407 + 200: the 15 above, and 10
    #                                       report-layer tokens (`founts--
    #                                       return`, a censored `Sw----s`, and
    #                                       two whose end word is now a margin
    #                                       number) end on a different word
    # Silent substitutions stay at zero.
    # REPINNED 2026-10-15, THE M-25 EDITORIAL RESIDUE (#564/#572): 13 items of
    # editors' notes in three files are now apparatus.
    #   countable 280511 -> 280486, token 16745 -> 16742, numeral 558 -> 557,
    #   piece 407 unchanged, total 17710 -> 17706, substitutions 17066 ->
    #   17062 (all flagged); silent substitutions stay at zero.
    # REPINNED 2026-11-27, THE MARKED-LETTER FOLD (scheme v2): a word written
    # with a mark on a letter is read through its plain spelling where the
    # marks allow (`lyric_harness`, above `normalise_word`). Measured with
    # this test's own `corpus_rate`; countable lines do not move:
    #   token 16742 -> 16243 (-499 end words now read), piece 407 -> 393
    #   (-14 hyphenated end words whose marked last piece now reads; they
    #   join the report layer, 200 -> 230 with 16 more whose unread piece
    #   was elsewhere), total 17706 -> 17193, substitutions 17062 -> 16571
    #   (all flagged), no anchor 644 -> 622, hyphen population 607 -> 623.
    # Silent substitutions stay at zero.
    # REPINNED 2026-12-07, THE SOUNDED -ED (fix pass, R2's r11): a marked e
    # in a final -ed is sung as a syllable of its own, so a reading that
    # ends in D or T without sounding it now ends in IH0 D instead of being
    # dropped (`lyric_harness._sound_the_ed`). Measured with this test's own
    # `corpus_rate`; countable lines do not move:
    #   token 16243 -> 16156 (-87 end words now read), piece 393 -> 391,
    #   total 17193 -> 17104, substitutions 16571 -> 16484 (all flagged),
    #   no anchor 622 -> 620, hyphen population 623 -> 621 = 391 + 230.
    # Silent substitutions stay at zero.
    check("countable lines 280486 — VERSE ONLY, now that apparatus lines "
          "are excluded at the source instead of subtracted by hand, and "
          "under the CENTRE's `---` rather than a second `--- ` of our own",
          r["lines_countable"] == 280486,
          f"{r['lines_countable']}  (280511 before the M-25 residue; 280510 before the reader batch; "
          f"281764 before the hymn / M-25 "
          f"batch; 282402 before the bracketed-verse "
          f"repin; 282731 before the bracket-apparatus "
          f"repin; 282745 before the LATIN_SCRIPT repin; 179193 before the Tier-1 load; 153224 "
          f"before the mass load; 151894 before Pass-1)")
    check("unreadable end word, cause TOKEN, 16156 — the follow rule took "
          "editorial-prose end words out of the population",
          r["unreadable_final_token"] == 16156,
          f"{r['unreadable_final_token']} ({r['rate_token']:.4%})  "
          f"(16243 before the sounded -ed; 16742 before the marked-letter fold; 16745 before the M-25 residue; 16748 before the reader batch; "
          f"17202 before the hymn / M-25 batch; "
          f"17274 before the bracket-apparatus repin; "
          f"15958 before the LATIN_SCRIPT repin; 11658 before the Tier-1 load)")
    check("rate on that quantity is 5.76% — the LATIN_SCRIPT rise from 5.64% "
          "was the harness reading the whole word instead of an ASCII "
          "fragment; this batch then took it down from 6.11% (the hymns to "
          "6.08%, the apparatus passes from there to 5.97%, the marked-letter "
          "fold to 5.79%, the sounded -ed to 5.76%)",
          abs(r["rate_token"] - 16156 / 280486) < 1e-12,
          f"{r['rate_token']:.4%}  (5.7909% before the sounded -ed; 5.9694% before the M-25 residue; 5.9705% before the reader batch; "
          f"6.1051% before the hymn / M-25 "
          f"batch; 5.6440% before the LATIN_SCRIPT repin; "
          f"6.5065% before the Tier-1 load)")
    check("unreadable end word, cause NUMERAL, 557 — a numeral end word with "
          "no declared reading, refused instead of read past",
          r["unreadable_final_numeral"] == 557,
          f"{r['unreadable_final_numeral']}  (558 before the M-25 residue; 0 before the reader batch, "
          f"whose v1 cut dropped the digits)")
    check("unreadable end word, cause PIECE, 391 — the price of the hyphen "
          "refusal on VERSE lines alone",
          r["unreadable_final_piece"] == 391,
          f"{r['unreadable_final_piece']}  (393 before the sounded -ed; 407 before the marked-letter fold; 422 before the reader batch; "
          f"428 before the hymn / M-25 "
          f"batch; 260 before the LATIN_SCRIPT repin)")
    check("so the end-word refusal rate is 6.10% AFTER the rule and 5.76% "
          "before it, and both are printed",
          r["unreadable_final"] == 17104 and abs(r["rate"] - 17104 / 280486) < 1e-12,
          f"{r['unreadable_final']} ({r['rate']:.4%})  (17193 / 6.1298% before the sounded -ed; 17706 / 6.3126% before the marked-letter fold; 17710 / 6.3134% before the M-25 residue; 17170 / 6.1210% before "
          f"the reader batch; 17630 / 6.2570% "
          f"before the hymn / M-25 batch; 17702 / 6.2611% "
          f"before the bracket-apparatus repin)")
    check("16484 of those would have had the rhyme word SUBSTITUTED by an "
          "earlier word", r["substituted_end_word"] == 16484,
          f"{r['substituted_end_word']}  (16571 before the sounded -ed; 17062 before the marked-letter fold; 17066 before the M-25 residue; 16512 before the reader batch; "
          f"16650 before the hymn / M-25 "
          f"batch; 16712 before the "
          f"bracket-apparatus repin; 15405 before the LATIN_SCRIPT repin)")
    # THE SUBSET CLAIM, PINNED 2026-08-14 — and it is pinned because it is
    # FALSE. `substitution_report`'s docstring called itself "a strict subset
    # of the unreadable-final lines" from the day it was written; nothing
    # checked it, and wiring the finding into `report` is what made it worth
    # checking. Two lines of 151,894 are substitutions on a final token that
    # READS: `mm` transcribes to ['M'] and a lone consonant syllabifies to
    # nothing, so `word_syllable_map` drops it exactly as it drops an OOV
    # word while `line_anchors` still returns an anchor built on the previous
    # word. TWO COUNTS, NEVER SUMMED (doctrine 79): the first is the
    # population whose LINE was already flagged and whose WORD was not, the
    # second is the population NOTHING in this module reached before the
    # wiring. If `substituted_silent` ever moves, either the corpus changed
    # or `line_anchors` did, and both are things a reader needs told.
    # ~~16710 + 2~~ -> 16685 + 1, REPINNED 2026-08-28, and the -1 in the
    # SILENT half is the sharpest single line of the whole repin: a line
    # ending `turf,[mm]` was one of the TWO lines nothing in
    # this module reached — `mm` transcribes to ['M'], syllabifies to
    # nothing, and the anchor was built on `turf` while the record claimed
    # READABLE. `[mm]` is footnote anchor 47 of 54, so the declared anchor
    # class DROPS it and the line's end word IS `turf` now — the exact
    # exemplar CLAUDE.md known gap 8 filed as a `word_syllable_map` edge
    # case, closed by reading the page's own apparatus correctly instead.
    check("16484 flagged substitutions and zero silent substitutions after unanchored readings are refused",
          r["substituted_flagged"] == 16484 and r["substituted_silent"] == 0,
          f"{r['substituted_flagged']} already flagged as a LINE by "
          f"UNREADABLE_END_WORD (the gap there was only the WORD) + "
          f"{r['substituted_silent']} reached by nothing "
          f"(a censored `_Sh----_`; a line ending `turf,[mm]` left the class when "
          f"the anchor rule dropped `[mm]`)")
    check("620 unreadable-final lines are not substitutions: the end-word gap has no earlier readable anchor",
          r["unreadable_final"] - r["substituted_flagged"] == 620
          and r["unreadable_final_piece"] == 391,
          f"{r['unreadable_final'] - r['substituted_flagged']}  (622 before "
          f"the sounded -ed; 644 before "
          f"the marked-letter fold; 658 before "
          f"the reader batch; 980 before "
          f"the hymn / M-25 batch; 992 before "
          f"the bracket-apparatus repin)")
    check("the reader's token/piece and substitution partitions conserve their actual populations",
          r["unreadable_final_token"] + r["unreadable_final_piece"]
          + r["unreadable_final_numeral"] == r["unreadable_final"]
          and r["substituted_flagged"] + r["substituted_silent"] == r["substituted_end_word"]
          and sum(row["lines"] for row in r["per_file"]) == r["lines_countable"])
    check("the rate is not uniform across files — a subset rate is a "
          "different number",
          max(d["rate"] for d in r["per_file"]) > 0.20
          and min(d["rate"] for d in r["per_file"]) == 0.0,
          "51.11% (a mass-loaded file of dense Scots — "
          "`leeing`/`preeing`/`kebbocks` — displacing a Lancashire dialect "
          "file's 23.62%) to 0.0% (68 files, all readable); quoting one "
          "corpus-wide figure without the file set is doctrine 58")

    # THE POSITION INVARIANT, CORPUS-WIDE. Test 9 pins it on four drawn and
    # built lines; this pins the population they are drawn from, and it costs
    # nothing because `corpus_rate` computes it in the pass it was already
    # making (a second sweep would derive the population from a second
    # definition, which is how a record and a behaviour drift apart).
    #
    # 323 = 174 + 149 was CLAUDE.md's own split, measured at the 143-file
    # corpus, and it reproduced exactly until the corpus grew. REPINNED
    # 2026-08-20 at the 388-file corpus: 367 = 192 + 175 (the mass-loaded
    # Scots files carry their own hyphenated end words — `heigh-ho` among
    # them). The number that matters is unchanged in kind:
    # `interior_misfiled` is the raw overlap count and 0 of them are
    # unexplained by an earlier token. 0 is what "derived by POSITION" means
    # measured rather than asserted, and it is the direct successor to the
    # 328 of 328.
    # 2026-10-04: 638 -> 632 (+1 hymns, -7 M-25(a)); see the table above.
    # 2026-10-13: 632 -> 607 = 407 + 200, the reader batch (table above).
    # 2026-11-27: 607 -> 623 = 393 + 230, the marked-letter fold (table above).
    # 2026-12-07: 623 -> 621 = 391 + 230, the sounded -ed (table above).
    check("the hyphen population is 621 end tokens with a read piece and an "
          "unread piece (CLAUDE.md's 323 was this figure at the 143-file "
          "corpus)",
          r["final_piece_population"] == 621,
          f"{r['final_piece_population']}  (623 before the sounded -ed)")
    check("split 391 ANCHOR-layer (refused) + 230 REPORT-layer (label "
          "overstates, never refused)",
          r["unreadable_final_piece"] == 391 and r["label_overstates"] == 230,
          f"{r['unreadable_final_piece']} + {r['label_overstates']}")
    check("0 of 323 have an end-word piece misfiled as interior — the "
          "328-of-328 defect, measured at zero",
          r["interior_misfiled_unexplained"] == 0,
          f"{r['interior_misfiled_unexplained']} unexplained of "
          f"{r['interior_misfiled']} raw overlaps")
    check("and the 10 raw overlaps are REAL double occurrences, not "
          "misfilings — reported separately rather than summed (doctrine 79)",
          r["interior_misfiled"] == 10,
          f"{r['interior_misfiled']}: all eight are the same refrain shape — "
          f"one file's `heigh-ho` refrain x4 and a mass-loaded file's "
          f"`heigh-ho` refrain x4 — "
          f"where `heigh` is an interior token's unread piece AND the end "
          f"token's; suppressing them would delete a real interior gap "
          f"(doctrine 24)")

    # ONE RULE, AND THE TEST IS THAT IT IS ONE. The pin above is an
    # ARITHMETIC consequence of the rule; this is the rule itself, and it is
    # the check that stops a third copy of it appearing here the way the
    # second one did. `read_lines` may not have an apparatus opinion — its
    # only opinion is blank/no-Latin-letter — so on every raw line of all 143
    # files, "excluded by `read_lines`" and `is_apparatus_line` must be the
    # SAME predicate. Written as a sweep over the corpus rather than over a
    # fixture because the divergence this closes (`--- ` against `---`) is
    # invisible to any fixture whose author had not already thought of a
    # four-hyphen epigraph, which is CLAUDE.md's "real exemplars" clause
    # applied to a rule instead of to a word.
    # SINCE 2026-08-28 (M-47/M-27) the ONE rule has three components, all
    # exported by `lyric_harness`: `is_apparatus_line` (the whole-line
    # drop, now including the orphan caption tail), `wrapped_apparatus_drops`
    # (a declared file's wrapped-note continuations) and
    # `normalise_bracket_spans` (the declared bracket classes). The sweep
    # asserts `read_lines` equals their CONJUNCTION, not the bare predicate
    # — asserting the bare predicate would red on every declared file for
    # doing exactly what the rule says.
    # AND A FOURTH SINCE M-152 (same date): `bracketed_verse_edits` — the
    # keep-the-body convention. Its edit substitutes for the raw strip
    # BEFORE the apparatus test, exactly as `read_lines` applies it, so
    # the sweep and the reader still state one rule.
    from lyric_harness import (bracketed_verse_edits, is_apparatus_line,
                               normalise_bracket_spans,
                               wrapped_apparatus_drops)
    disagree, letters = [], 0
    for p in paths:
        kept = set()
        for s in read_lines(p):
            kept.add(s)
        with open(p, encoding="utf-8", errors="replace") as fh:
            raw_lines = fh.read().splitlines()
        drops = wrapped_apparatus_drops(raw_lines, p)
        vdrops, vedits = bracketed_verse_edits(raw_lines, p)
        drops |= vdrops
        for ln0, raw in enumerate(raw_lines):
            s = vedits.get(ln0, raw.strip())
            if not s or not re.search(r"[A-Za-z]", s):
                continue
            letters += 1
            norm = normalise_bracket_spans(s, p).strip()
            keepable = (not is_apparatus_line(s) and ln0 not in drops
                        and bool(norm) and bool(re.search(r"[A-Za-z]", norm)))
            if keepable != (norm in kept):
                disagree.append((os.path.basename(p), ln0 + 1, s))
    check("`read_lines` and the declared apparatus rules are the SAME rule "
          "on every one of the corpus's letter-bearing lines — not two "
          "rules that happen to agree",
          not disagree,
          f"{letters:,} letter-bearing lines swept, {len(disagree)} "
          f"disagreements"
          + ("" if not disagree else
             "; first: " + repr(disagree[:3])))

    # THE FOUR LINES THAT MOVED were four epigraphs, each opening on FOUR
    # hyphens. Their rule is checked on built lines, below.
    _epigraphs_are_apparatus()


def _epigraphs_are_apparatus():
    """THE FOUR-HYPHEN EPIGRAPH, BUILT. The repin above moved four lines,
    each an epigraph opening on four hyphens and an opening quote, which
    `--- ` (the second rule this reader once carried) did not match and the
    centre's `---` does. The collection's sung-line rule leaves out every row
    that opens `---`, so no such row can be drawn: each is BUILT from a drawn
    line by writing four hyphens and an opening curly quote before it, the
    way those four were printed. `read_lines` is then given a text of the
    drawn lines with the built ones between them, held in memory (its file
    reader is replaced for the one call), under a file name no declaration
    names."""
    from quality import readability as RD
    drawn = CL.lines(4, f"{TAG}/epigraph", where=_plain)
    built = ["----“" + line for line in drawn]
    check("built four-hyphen epigraphs are apparatus by the CENTRE's rule, "
          "and the drawn lines they were built from are not — the rule is "
          "the centre's, not one this file owns",
          all(map(is_apparatus_line, built))
          and not any(map(is_apparatus_line, drawn)),
          "is_apparatus_line: " + str([is_apparatus_line(t) for t in built])
          + " / drawn " + str([is_apparatus_line(t) for t in drawn]))
    text = "\n".join(t for pair in zip(drawn, built) for t in pair) + "\n"
    held = RD.read_lyric_text
    try:
        RD.read_lyric_text = lambda _path: text
        kept = read_lines("eng_built_epigraphs.txt")
    finally:
        RD.read_lyric_text = held
    check("and `read_lines` excludes every built epigraph and keeps every "
          "drawn line, in order — the four that moved were the whole of the "
          "151,898 - 4 = 151,894 repin",
          kept == drawn,
          f"kept {kept!r}; each built line opens with four hyphens, so `--- ` "
          f"would not match it and `---` does")


def test_zero_syllable_word_has_no_anchor():
    print("\n6. a word with PHONES but no VOWEL is unreadable, not a crash "
          "— found by the full corpus/song/ calibration sweep hitting a "
          "censored name that tokenizes to `sh`. CMUdict lists `sh` as the "
          "interjection, one consonant phone (['SH']), no nucleus for "
          "`syllabify` to find. `line_anchors` used to fall through to "
          "`sylls[-1:]` on the empty syllable list and hand back a hollow, "
          "zero-syllable anchor instead of refusing — the first caller to "
          "index into it (`quality.features.RhymeField.field`) raised "
          "`IndexError`.")
    # The words are read off the staged dictionary by rule (no reading of
    # any of them holds a vowel), not listed by hand.
    vowelless = _vowelless_words()
    check("CONTROL: the staged dictionary lists words with no vowel in any "
          "reading", len(vowelless) > 0, f"{vowelless}")
    transcribed = {w: LEX.transcribe_word(w) for w in vowelless}
    check("every one has phones (the dictionary CAN transcribe it)",
          all(bool(ph) and not oov for ph, oov in transcribed.values()),
          f"{transcribed!r}")
    anchored = [w for w in vowelless if line_anchors(LEX, w)[0] != []]
    check("every one still yields NO anchor — a phone list with no vowel is "
          "exactly the unreadable case, not an exception",
          not anchored, f"anchored: {anchored!r}")

    from quality.features import QualityFeatures, RhymeField  # noqa: E402
    field = RhymeField(LEX, DECL)
    fielded = [w for w in vowelless if field.field(w) != []]
    check("RhymeField.field returns no candidates for any of them rather "
          "than raising IndexError", not fielded, f"{fielded!r}")

    # A drawn couplet of two neighbouring lines of one song, every word read,
    # with each vowelless word in turn written over the first line's last
    # word: the shape of the line that found this.
    couplet = CL.run(2, f"{TAG}/vowelless-couplet",
                     where=lambda r: all(map(_clean_end, r)))["lines"]
    qf = QualityFeatures(lex=LEX, decl=DECL)
    bad = {}
    for word in vowelless:
        line_a = _swap(couplet[0], -1, word)
        try:
            vals = [v for _i, _j, v
                    in qf._predictability([line_a, couplet[1]], [(0, 1)])]
        except Exception as e:  # the defect this guards was a raise
            vals = [f"raised {type(e).__name__}: {e}"]
        if not (vals == [] or all(not isinstance(v, str) and v == v
                                  for v in vals)):
            bad[word] = vals
    check("a drawn couplet ending on a vowelless word scores (or correctly "
          "skips) instead of crashing the whole calibration run, for every "
          "such word", not bad, f"{couplet!r}: {bad!r}")


#: THE CASES, DRAWN. Each code `report()` can emit is exercised on lines
#: drawn from a pool its own rule builds (`_piece_end` and its neighbours,
#: above), never on a line picked because its answer was known.
#:
#: Real lines replaced constructed fixtures here on 2026-08-13, and the
#: reason is this module's own history. CLAUDE.md, "Real exemplars over
#: constructed tests": the hyphen bug survived THREE rounds and the third
#: produced a WRONG ANSWER rather than a refusal -- `hill-zide` scored on
#: `hill`, and the line called READABLE. No invented fixture found it,
#: because an invented fixture encodes what its author already believed
#: about hyphens. A draw over the whole collection carries the compounds
#: poets wrote, dialect and literary alike, and a new seed carries others.
#:
#: (the exact codes, tag, the rule a drawn line meets, what it demonstrates)
CODE_CASES = (
    (("UNREADABLE_END_WORD_PIECE",), "piece", _piece_end,
     "the end word's LAST piece is unread and an earlier one reads, so an "
     "anchor would have been built on a string that is not the rhyme word"),
    (("END_WORD_LABEL_OVERSTATES",), "overstates", _overstates_end,
     "the REPORT-layer half: the last piece reads and IS the rhyme word, so "
     "the anchor is right and only the printed label overstates. Never a "
     "refusal, and never in `rate`"),
    (("UNREADABLE_INTERIOR_WORD",), "interior", _interior_only,
     "the end rhyme is sound; a word before it is unread, so a mosaic anchor "
     "reaching back past it would join phones across a hole"),
    (("SUBSTITUTED_END_WORD", "UNREADABLE_END_WORD"), "token", _token_end,
     "the unknown final word is refused and the earlier word that would "
     "have replaced it is also disclosed"),
)
#: How many lines each case draws.
CASE_LINES = 3

#: A line that ends on a footnote anchor: the line's text, then one
#: bracketed span of letters (`see,[a]`).
_ANCHOR_END = re.compile(r"(.*[A-Za-z][,.;:!?]*)\[([A-Za-z]+)\]")


def _anchor_lines():
    """-> {line: file}: the sung lines of the files that declare their
    letter spans footnote anchors (`lyric_harness.BRACKET_ANCHOR_FILES`)
    that end on one such span, where the span is not one the file declares
    an editor's supplied letters or a ligature (both are kept, not
    dropped), and the text before it is `_clean_end`. The convention is
    declared file by file, so the pool is those files' lines alone."""
    import lyric_harness as LH
    out = {}
    for name in sorted(LH.BRACKET_ANCHOR_FILES):
        kept = (set(LH.BRACKET_SUPPLIED.get(name, ()))
                | set(LH.BRACKET_LIGATURES))
        for line in CL.pool().get(name, []):
            m = _ANCHOR_END.fullmatch(line)
            if m and m.group(2) not in kept and _clean_end(m.group(1)):
                out.setdefault(line, name)
    return out


def _elided_word(tag):
    """-> (a drawn elided word: one piece holding an apostrophe that the
    dictionary does not read and the lexicon leaves unread, how many drawn
    lines were passed over before one held such a word)."""
    def elided(w):
        return "-" not in w and ("'" in _fold(w)) and not _reads(w)
    passed = 0
    for line in CL.lines(12, f"{TAG}/{tag}",
                         where=lambda l: _plain(l)
                         and any(map(elided, _words(l)))):
        for w in filter(elided, _words(line)):
            phones, oov = LEX.transcribe_word(w)
            if oov and not phones:
                return _fold(w), passed
        passed += 1
    return None, passed


def test_every_emitted_code_has_a_case():
    """The three refusal codes this module can emit that nothing exercised.

    An audit of all 58 finding codes in the repo found 12 with no test. Three
    are this module's. All three turned out to be REACHABLE -- the gap was
    coverage, not dead code -- but nothing distinguished that from the fourth
    case elsewhere in the repo, which was a guard no caller could reach. A code
    with no case cannot tell you which of the two it is.

    Every case has an exact expected set. Substitution names the word next
    to the final-word refusal; neither finding may silently replace the other. And
    the roster is READ OUT OF THE SOURCE rather than listed by hand: a fifth
    code added to `report()` without a case fails this test, which is the only
    thing that stops the gap this test closes from reopening (doctrine 48 -- a
    principle that lives only in prose gets followed exactly as often as
    someone remembers it).
    """
    print("\n7. every code report() can emit has a case, and every case is a "
          "DRAWN corpus line")
    import re as _re
    from quality import readability as RD

    def codes(lines):
        return {f.code for f in RD.report(LEX, lines)["findings"]}

    with open(RD.__file__, encoding="utf-8") as f:
        emitted = set(_re.findall(r'code="([A-Z_]+)"', f.read()))
    covered = set().union(*(set(c) for c, *_ in CODE_CASES))
    check("report() emits exactly the five codes this file has cases for",
          emitted == covered,
          f"in source but uncovered: {sorted(emitted - covered)}; "
          f"covered but no longer emitted: {sorted(covered - emitted)}")

    drawn = {}
    for want, tag, rule, why in CODE_CASES:
        drawn[tag] = lines = _drawn(CASE_LINES, f"code/{tag}", rule)
        check(f"CONTROL: {CASE_LINES} drawn {tag} lines whose words the "
              f"lexicon reads exactly as the dictionary file does",
              len(lines) == CASE_LINES, f"{len(lines)} drawn")
        for i, text in enumerate(lines, 1):
            got = codes([text])
            check(f"the exact {sorted(want)} findings fire on drawn {tag} "
                  f"line {i} of {CASE_LINES}",
                  got == set(want), f"{text!r}\n          {why}\n          "
                                    f"codes: {sorted(got)}")

    # THE LABEL-OVERSTATES HALF IS NEVER REFUSED, and its record names the
    # unread pieces: on every drawn line of that case the line reads, and
    # the record's unread pieces are this file's own (`_unread`), while the
    # last piece, which is the rhyme word, stands in the final token.
    for i, text in enumerate(drawn["overstates"], 1):
        rec = line_readability(LEX, text)
        last = _words(text)[-1]
        check(f"drawn overstates line {i} of {CASE_LINES} is NOT refused, "
              f"reads on its LAST piece, and names its unread pieces — the "
              f"price of the hyphen rule on this half is zero",
              not rec["final_unreadable"] and rec["readable"]
              and rec["final_unread_pieces"] == _unread(last)
              and _fold(_pieces(last)[-1]) in (rec["final_token"] or ""),
              f"{text!r} pieces={rec['final_unread_pieces']} "
              f"final_token={rec['final_token']!r}; this file's rule: "
              f"{_unread(last)}")

    # THE TWO APOSTROPHES ARE NOT A TYPO AND THE CHECK WOULD HAVE PASSED
    # WITHOUT NOTICING. A line printed with U+2019 is reported with the
    # piece in ASCII, because `line_tokens` folds apostrophes before the
    # token is ever split on its hyphens: the corpus's spelling and the
    # LEXICON's differ by one codepoint. The collection prints that shape
    # (an unread elided piece before a read one, set curly) too rarely to
    # draw, so it is BUILT: a drawn elided word, set with a curly
    # apostrophe, joined by a hyphen in front of the last word of a drawn
    # line every word of which reads.
    elided, passed = _elided_word("elided")
    if passed:
        print(f"  elided: {passed} drawn line(s) passed over: none held an "
              f"elided word the lexicon leaves unread")
    carrier = _drawn(1, "elided-carrier", _clean_end)
    check("CONTROL: a drawn elided word the lexicon leaves unread, and a "
          "drawn carrier line whose words it reads as the dictionary file "
          "does", elided is not None and len(carrier) == 1,
          f"{elided!r} {carrier!r}")
    if elided is not None and carrier:
        last = _words(carrier[0])[-1]
        curly = elided.replace("'", "’")
        text = _swap(carrier[0], -1, f"{curly}-{last}")
        got = codes([text])
        rec = line_readability(LEX, text)
        check("END_WORD_LABEL_OVERSTATES fires on the built curly-apostrophe "
              "compound, and the line is NOT refused",
              got == {"END_WORD_LABEL_OVERSTATES"}
              and not rec["final_unreadable"] and rec["readable"],
              f"{text!r} codes: {sorted(got)}")
        check("it reads on its LAST piece, which is the rhyme word, and the "
              "overstatement is the elided piece FOLDED — the lexicon's "
              "spelling, not the line's",
              rec["final_unread_pieces"] == [elided] and curly != elided
              and last in (rec["final_token"] or ""),
              f"pieces={rec['final_unread_pieces']} "
              f"final_token={rec['final_token']!r} (the line spells it "
              f"{curly!r})")

    # A FOOTNOTE ANCHOR IS NOT AN END WORD. A line of a file that declares
    # its letter spans footnote anchors, ending on one, is drawn; the
    # file's reader drops the span, so the line reads ending on its own
    # last word and carries no finding.
    import lyric_harness as LH
    anchored = _anchor_lines()
    found = (CL.draw(6, f"{TAG}/anchor", where=lambda l: l in anchored,
                     min_files=1) if anchored else [])
    pick = next((d for d in found if _lexicon_agrees(
        _ANCHOR_END.fullmatch(d["line"]).group(1))), None)
    passed = found.index(pick) if pick is not None else len(found)
    if passed:
        print(f"  anchor: {passed} drawn line(s) passed over: the lexicon and "
              f"the dictionary file disagree on a word of each")
    check("CONTROL: the declared anchor files hold a sung line ending on a "
          "footnote anchor, whose words the lexicon reads as the dictionary "
          "file does",
          pick is not None and pick["file"] in LH.BRACKET_ANCHOR_FILES,
          f"{len(anchored)} lines in the pool, {len(found)} drawn")
    if pick is None:
        return
    line, name = pick["line"], pick["file"]
    text = _ANCHOR_END.fullmatch(line).group(1).strip()
    kept = read_lines(os.path.join(SONG, name))
    check("the drawn verse ends on its own last word after its declared "
          "footnote anchor is removed, and carries no finding",
          text in kept and line not in kept and not codes([text]),
          f"{name}: {line!r} -> {text!r} kept: {text in kept}; "
          f"codes {sorted(codes([text]))}")
    # A VOWELLESS WORD IN THE SPAN, READ WITH NO FILE. The span is kept and
    # its word is the end word; a word with phones and no vowel yields no
    # anchor, so the line is refused and the earlier word that would have
    # replaced it is named. Built: the drawn line's text, then each
    # vowelless dictionary word (`_vowelless_words`) in turn in brackets.
    wrong = {w: sorted(codes([f"{text}[{w}]"])) for w in _vowelless_words()
             if codes([f"{text}[{w}]"])
             != {"SUBSTITUTED_END_WORD", "UNREADABLE_END_WORD"}}
    check("without source provenance, a span holding a vowelless word is "
          "refused rather than silently treated as readable, for every such "
          "word", not wrong, f"{text!r}: {wrong!r}")


def test_the_manufactured_rhyme_is_refused():
    """`a-` participles: the case where the harness INVENTED a relation.

    CLAUDE.md's record calls this the expensive one and says why it is a
    different KIND from the other two hyphen errors -- they produced a refusal,
    this produced a WRONG ANSWER. The mechanism is stated there in one
    sentence: the only piece that reads is the participial prefix whose only
    phone is a schwa, so ANY TWO such participles scored as a rhyme with each
    other on it: the harness was MANUFACTURING rhymes, not mislabelling them.

    That sentence is a measurement. It is made here over the whole English
    collection: every distinct `a-` participle at a line end whose last piece
    is unread yields the IDENTICAL would-be anchor phones, so the count of
    them is the size of the equivalence class the old path would have rhymed
    together. (Until 7 Dec 2026 it was measured over the one file it was
    found in, with that file's count pinned; the owner's ruling that no
    check reads a single artist's file deleted the pin.)
    """
    print("\n8. `a-` participles: the harness was MANUFACTURING rhymes, and "
          "the size of the manufactured class is measured, not asserted")
    # THE CLASS, by this file's own rule: a sung line of the English
    # collection whose last word (letters of any Latin alphabet, joined by
    # apostrophes and hyphens) is `a-` and one more piece the dictionary
    # does not read. A word whose last piece the lexicon reads all the same
    # (its marked-letter fold reads some) is passed over, and counted.
    prefix = list(CL.cmudict()["a"])
    klass, passed = {}, set()
    for _name, kept in CL.collection():
        for text in kept:
            ws = _MARKED_WORD.findall(text)
            ps = _pieces(_fold(ws[-1])) if ws else []
            if len(ps) != 2 or ps[0].lower() != "a" or _reads(ps[1]):
                continue
            phones, oov = LEX.transcribe_word(ps[1])
            if phones and not oov:
                passed.add(ws[-1].lower())
                continue
            klass.setdefault(_fold(ws[-1]).lower(), []).append(text)
    if passed:
        print(f"  a- class: {len(passed)} distinct word(s) passed over: the "
              f"lexicon reads their last piece")
    check("CONTROL: the English collection holds more than one distinct "
          "`a-` participle at a line end with its last piece unread",
          len(klass) > 1, f"{len(klass)}: {sorted(klass)[:6]}")
    phones = {w: tuple(LEX.transcribe(w)[0]) for w in klass}
    distinct = set(phones.values())
    check("and ALL of them would have anchored on the IDENTICAL phone list — "
          "the prefix's one schwa — so the class was mutually 'rhyming' by "
          "construction",
          distinct == {tuple(prefix)},
          f"{len(distinct)} distinct would-be anchors: {sorted(distinct)[:4]}")
    anchored = [t for v in klass.values() for t in v
                if line_anchors(LEX, t)[0]]
    check("the manufactured class is the SIZE of that phone class, not a "
          "handful of pairs, and `line_anchors` now REFUSES every line end "
          "in it",
          not anchored,
          f"{sum(len(v) for v in klass.values())} line ends across "
          f"{len(klass)} distinct participles; anchored: {anchored[:3]!r}")

    # Two lines, two DIFFERENT participles. Before the refusal these scored
    # against each other on `a-`; the only honest answer is NO_ANCHOR. The
    # shape is rare (61 plain line ends in 12 English files when this was
    # written), so the pair is BUILT: two drawn lines, every word of
    # which reads, each with its last word written over by `a-` and a drawn
    # non-word of its own. What the participial prefix reads as is this
    # file's rule too: the dictionary's first reading of `a`.
    carriers = _drawn(2, "a-participle", _clean_end)
    made = [_nonword(f"a-participle/{k}", length=5 + k) for k in range(2)]
    check("CONTROL: two drawn carrier lines whose words the lexicon reads as "
          "the dictionary file does, and two drawn non-words it leaves "
          "unread", len(carriers) == 2 and all(ok for _w, ok in made),
          f"{carriers!r} {made!r}")
    if len(carriers) < 2:
        return
    a, b = (_swap(line, -1, f"a-{w}") for line, (w, _ok) in zip(carriers, made))
    prefix = list(CL.cmudict()["a"])
    check("the two end words are DIFFERENT words with the SAME would-be "
          "phones, the prefix's — this is the manufacturing, stated as a "
          "fact about the lexicon path", raw_final_token(a) != raw_final_token(b)
          and LEX.transcribe(raw_final_token(a))[0]
          == LEX.transcribe(raw_final_token(b))[0] == prefix,
          f"{raw_final_token(a)!r} vs {raw_final_token(b)!r}; the prefix "
          f"reads {prefix}")
    aa, la, _ = line_anchors(LEX, a)
    bb, lb, _ = line_anchors(LEX, b)
    check("`line_anchors` now REFUSES both rather than anchoring on `a-`",
          aa == [] and bb == [], f"{len(aa)} / {len(bb)} anchors")
    s = best_score(aa, bb, DECL, la, lb)
    check("so the comparator returns NO_ANCHOR, not a rhyme it invented",
          s["relations"] == frozenset({"NO_ANCHOR"}) and s["total"] == 0.0,
          f"{sorted(s['relations'])} {s['total']} — it used to pass the band on a "
          f"schwa shared by every such participle")
    res = check_scheme(LEX, [a, b], "AA", DECL)
    check("and the pair is REFUSED, not counted as a violation",
          res["violations"] == [] and res["pairs_refused"] == 1
          and res["pairs_judged"] == 0,
          "a manufactured rhyme deleted is not a rhyme failure created")


#: A line whose last word carries a marked letter, for §10: letters of any
#: Latin alphabet, spaces and ordinary punctuation, a hyphen or an
#: apostrophe only between two letters, every letter's Unicode name LATIN,
#: and a letter outside ASCII in the last word. A WORD here is a run of
#: letters, apostrophes and hyphens; the reader folds a curly apostrophe.
_MARKED_SHAPE = re.compile(r"[^\W\d_](?:[^\W\d_]|[ ,.;:!?'’\"-])*")
_MARKED_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def _marked_end(line):
    import unicodedata
    if not _MARKED_SHAPE.fullmatch(line) or re.search(
            r"(?<![^\W\d_])['’-]|['’-](?![^\W\d_])", line):
        return False
    ws = _MARKED_WORD.findall(line)
    return (len(ws) >= 2 and any(c.isalpha() and ord(c) > 127 for c in ws[-1])
            and all(unicodedata.name(c, "").startswith("LATIN")
                    for w in ws for c in w if c.isalpha()))


#: A pure-ASCII line the old token pattern reads the way the v1 cut does:
#: letters, no digit, bracket or parenthesis, an apostrophe only between two
#: letters, and no spaced enclitic (`there 's`, which both cuts join).
def _ascii_line(line):
    return (line.isascii() and bool(re.search(r"[A-Za-z]", line))
            and not re.search(r"[\d()\[\]]", line)
            and not re.search(r"(?<![A-Za-z])'|'(?![A-Za-z])", line))


#: (tag, the rule): a line with no hyphen, one with a hyphen only inside a
#: word, and one holding a run of two or more hyphens between two letters (a
#: dash, which the two cuts read differently).
_ASCII_KINDS = (
    ("no-hyphen", lambda l: _ascii_line(l) and "-" not in l),
    ("compound", lambda l: _ascii_line(l) and "--" not in l
     and re.search(r"[A-Za-z]-[A-Za-z]", l) is not None
     and not re.search(r"(?<![A-Za-z])-|-(?![A-Za-z])", l)),
    ("dash", lambda l: _ascii_line(l)
     and re.search(r"[A-Za-z]-{2,}[A-Za-z]", l) is not None),
)


def test_the_letter_repertoire_is_declared_and_the_two_sites_agree():
    """§10 — `LATIN_SCRIPT`, added 2026-08-21, and the invariant that makes it
    safe.

    `line_tokens` and `Lexicon.transcribe` each carried their OWN
    `[A-Za-z...]` class. Widening one and not the other is worse than leaving
    both wrong, because the two then DISAGREE ABOUT WHAT A WORD IS: measured
    while it was half-fixed, `line_tokens` said a marked word was one word,
    `transcribe` cut it at the mark, and `line_anchors` glued transcribe's
    LETTER-NAME syllables onto the one word and reported the line READABLE —
    anchored on a spelling-out of its own rhyme word. `substituted_silent`
    went 2 -> 1,462 under that state, which is what caught it.

    So the binding check here is not that either site is Unicode. It is that
    they AGREE, on lines only a widened repertoire can read. Every line here
    is drawn; the checks of Welsh and other non-English text were deleted on
    7 Dec 2026, by the owner's ruling that the non-English tests go."""
    print("\n10. the letter repertoire is DECLARED, and both readers use it")
    import lyric_harness as LH
    import unicodedata

    check("LATIN_SCRIPT is a compiled pattern on lyric_harness, not a local",
          hasattr(LH, "LATIN_SCRIPT") and hasattr(LH.LATIN_SCRIPT, "search"),
          getattr(LH, "LATIN_SCRIPT", None))

    # 1. THE REPERTOIRE IS MEASURED. Over every letter the English collection
    #    prints, not one whose Unicode name begins LATIN falls outside the
    #    declared ranges.
    letters = {c for _name, kept in CL.collection() for line in kept
               for c in line if c.isalpha()}
    latin = {c for c in letters if unicodedata.name(c, "").startswith("LATIN")}
    missed = sorted(c for c in latin if not LH.LATIN_SCRIPT.match(c))
    check("every Latin-script letter the English collection prints is inside "
          "the class", bool(latin) and not missed,
          f"{len(latin)} letters; outside: {missed}")

    # 2. THE INVARIANT. One line, two readers, one answer.
    # THE FIRST DRAFT OF THIS CHECK COULD NOT FAIL, and it is recorded rather
    # than quietly replaced. It called `LEX.transcribe(line)`, DISCARDED the
    # result, and then compared `line_tokens` against a whitespace split — so
    # a check named "line_tokens and transcribe agree" was not asking
    # `transcribe` anything at all. That is the shape this file's own
    # discipline section exists to stop, and it survived mutation M2 (the
    # exact disagreement it is named for) for that reason.
    #
    # THE DISCRIMINATING SIGNAL is that a word `line_tokens` returns as ONE
    # token must reach `transcribe` as one token too. Under an ASCII
    # `transcribe` a marked word is split at its mark, CMUdict lists the
    # fragments as letter names, and the word is absent from transcribe's
    # word list entirely. SINCE THE MARKED-LETTER FOLD (2026-11-27) a marked
    # word is read through its plain spelling where the marks allow; read
    # or not, the whole word is one of the words `transcribe` returns, and
    # no fragment of it is.
    #
    # The lines are drawn: each ends on a word that carries a marked letter
    # (`_marked_end`). The word is this file's own cut of the line's last
    # word, a curly apostrophe folded.
    lex = Lexicon()
    marked = CL.lines(3, f"{TAG}/marked-end", where=_marked_end)
    for i, line in enumerate(marked, 1):
        word = _fold(_MARKED_WORD.findall(line)[-1])
        toks = LH.line_tokens(line)
        _ph, _all, oov = lex.transcribe(line)
        check("line_tokens returns drawn line %d's marked end word as ONE "
              "token and transcribe reads that same whole word — the two "
              "readers agree" % i,
              word in toks and word in _all
              and not set(_all) & {word[:k] for k in range(1, len(word))},
              (line, word, toks, _all, oov))
        check("drawn line %d's end word is the whole marked word, not a "
              "fragment" % i,
              LH.raw_final_token(line) == word,
              (line, LH.raw_final_token(line), word))

    # 3. THE ASCII CONTROL. Nothing that was already right may move — this is
    #    why the battery's counts were byte-identical (1064/1014/50/82). The
    #    repertoire change is a claim about the v1 cut, which keeps the old
    #    joiner discipline; the reader batch's v2 then reads an ASCII dash
    #    run as punctuation, its own measured change (`word--word` is two
    #    words there), and leaves every other ASCII line unmoved too. The
    #    lines are drawn, one of each kind in `_ASCII_KINDS`; the expected
    #    cut is the old pattern's, and under v2 the old pattern's over the
    #    line with each run of two or more hyphens read as a space.
    def old(text):
        return [t for t in re.findall(r"[A-Za-z'\-]+", text)
                if re.search(r"[A-Za-z]", t)]
    for kind, rule in _ASCII_KINDS:
        line = CL.lines(1, f"{TAG}/ascii/{kind}", where=rule)[0]
        check("pure-ASCII line unmoved under v1: a drawn line, %s" % kind,
              LH.line_tokens(line, scheme="v1") == old(line),
              (line, LH.line_tokens(line, scheme="v1"), old(line)))
        want = old(re.sub(r"-{2,}", " ", line))
        check("...and under v2: a drawn line, %s" % kind,
              LH.line_tokens(line) == want, (line, LH.line_tokens(line), want))

    # 4. THE SILENCE HAS A NAME NOW (doctrine 20): `letters_outside_repertoire`
    #    names the scripts it cannot read, and is empty for a line the
    #    repertoire covers. Its check on a line of other scripts was deleted
    #    with the non-English tests; a drawn line every letter of which is
    #    Latin must answer empty.
    covered = CL.lines(1, f"{TAG}/latin-only", where=lambda l: all(
        unicodedata.name(c, "").startswith("LATIN")
        for c in l if c.isalpha()))[0]
    check("letters_outside_repertoire is empty for a drawn line the "
          "repertoire covers",
          LH.letters_outside_repertoire(covered) == {},
          (covered, LH.letters_outside_repertoire(covered)))


#: A word that ends on one of the six clitic forms, read folded.
_CLITIC_WORD = re.compile(r"[A-Za-z]+(?:'s|'ll|'re|'ve|'d|'m)")
#: A word that opens on an apostrophe and then `t` (`'tis`, `'twas`).
_T_ELISION = re.compile(r"(?<![A-Za-z'’])(['’])(t[a-z]+)\b")


def _t_elided(line):
    """A line holding a word that opens on an apostrophe and `t`, and that is
    `_plain` once that apostrophe is taken out."""
    m = _T_ELISION.search(line)
    return bool(m) and _plain(line[:m.start(1)] + line[m.end(1):])


def test_a_spaced_enclitic_joins_its_word_and_an_elided_word_does_not():
    """§17 — `MISSING.md` F-5, wired 2026-09-26. `join_spaced_enclitics` was
    DEFINED AND CALLED NOWHERE: a line with a clitic set off by a space was
    one token too many and `'s` was read as the letter S (EH1 S), a stressed
    syllable the poet never wrote. It is wired into all three places the
    rhyme path cuts a line into words, and the join set is the six clitic
    FORMS: `'t` and `'n` are elided WORDS (`for 't` is "for it", `now 't is`
    is a split `'tis`), and gluing them made `for't`. Each half is asked of
    all three readers, because §10's lesson is that readers which disagree
    about a word are worse than readers which are wrong together.

    Every line and word is drawn. A spaced clitic is BUILT from a drawn line
    by writing a space before the apostrophe of its first clitic word, and
    the other shapes from drawn words around the forms under test; the
    expected cut is this file's own (`_words`)."""
    print("\n17. a spaced enclitic joins its word; an elided word stays a word")
    import lyric_harness as LH
    LEX = Lexicon()

    line = CL.lines(1, f"{TAG}/clitic", where=lambda l: _plain(l)
                    and "-" not in l
                    and any(_CLITIC_WORD.fullmatch(_fold(w))
                            for w in _words(l)))[0]
    k = next(i for i, w in enumerate(_words(line))
             if _CLITIC_WORD.fullmatch(_fold(w)))
    word = _fold(_words(line)[k])
    cut = word.index("'")
    joined = _swap(line, k, word[:cut] + " " + word[cut:])
    want = [_fold(w) for w in _words(line)]
    check("a drawn line's clitic set off by a space is ONE token in "
          "line_tokens", LH.line_tokens(joined) == want,
          (joined, LH.line_tokens(joined), want))
    _ph, words, _oov = LEX.transcribe(joined)
    check("transcribe cuts it the same way (its token INDEX keys for_token)",
          words == LH.line_tokens(joined), words)
    # REPINNED 2026-10-30 on the typed line this check read then: the SQUARE
    # vowel before a coda R is respelled in place (M-322); the token cut is
    # unmoved. The drawn line is read against itself unspaced.
    check("and reads the joined word, not the letter S after its stem: the "
          "phones are the unspaced line's",
          _ph == LEX.transcribe(line)[0], (joined, _ph))

    ws = [d["word"] for d in CL.draw_words(
        10, f"{TAG}/clitic-words", where=lambda w: w.isascii() and w.isalpha())]
    spaced = " ".join(f"{w} {e}" for w, e in zip(ws, LH.ENCLITICS))
    check("every clitic form joins: 'll 're 've 'd 'm 's, each after a drawn "
          "word",
          LH.join_spaced_enclitics(spaced)
          == " ".join(f"{w}{e}" for w, e in zip(ws, LH.ENCLITICS)),
          (spaced, LH.join_spaced_enclitics(spaced)))
    curly = f"{ws[6]} ’s {ws[7]}"
    check("the curly apostrophe is folded first, so the join sees it",
          LH.line_tokens(curly) == [ws[6] + "'s", ws[7]],
          (curly, LH.line_tokens(curly)))

    elided = f"{ws[0]} {ws[1]} 't, {ws[2]}"
    check("the joiner itself leaves a word then `'t` alone (the old set made "
          "one word of them)",
          LH.join_spaced_enclitics(elided) == elided,
          (elided, LH.join_spaced_enclitics(elided)))
    check("a word then `'t` stays TWO words — `'t` is the elided pronoun, "
          "never glued",
          LH.line_tokens(elided) == [ws[0], ws[1], "'t", ws[2]],
          (elided, LH.line_tokens(elided)))
    split = f"{ws[3]} 't is {ws[4]}"
    check("the split `'tis` is not glued to the word before it",
          LH.line_tokens(split) == [ws[3], "'t", "is", ws[4]],
          (split, LH.line_tokens(split)))
    than = f"{ws[5]} 'n {ws[8]} {ws[9]}"
    check("`'n` (than / and) is a word too",
          LH.line_tokens(than) == [ws[5], "'n", ws[8], ws[9]],
          (than, LH.line_tokens(than)))
    check("ENCLITICS is the closed six, the set Check J and the joiner share",
          LH.ENCLITICS == ("'s", "'ll", "'re", "'ve", "'d", "'m"),
          LH.ENCLITICS)
    # A line ENDING in `'t` is rare in the collection (23 lines in 14
    # files), so it is BUILT: a drawn line, its closing punctuation taken
    # off, then the elided pronoun.
    base = CL.lines(1, f"{TAG}/ends-on-t", where=lambda l: _plain(l)
                    and len(_words(l)) >= 2)[0]
    line = base.rstrip(" ,.;:!?\"") + " 't"
    check("raw_final_token agrees with line_tokens on a line ENDING in `'t`",
          LH.raw_final_token(line) == LH.line_tokens(line)[-1] == "'t",
          (line, LH.raw_final_token(line), LH.line_tokens(line)[-1:]))
    # A backtick set for the apostrophe is rarer still (2 files), so it is
    # BUILT: a drawn line holding a word that opens on an apostrophe and
    # `t`, with a backtick written over that apostrophe.
    drawn = CL.lines(1, f"{TAG}/backtick", where=_t_elided)[0]
    m = _T_ELISION.search(drawn)
    line = drawn[:m.start(1)] + "`" + drawn[m.end(1):]
    want = [_fold(w) for w in _words(drawn)]
    check("a backtick set for the apostrophe folds in line_tokens as "
          "raw_final_token folds it",
          LH.line_tokens(line) == want and ("'" + m.group(2)) in want
          and LH.raw_final_token(line) == LH.line_tokens(line)[-1],
          (line, LH.line_tokens(line), want))


def test_interior_is_derived_by_position():
    """The regression test for the 328-of-328 misfiling.

    `interior_unreadable` USED to be "every unreadable string whose folded form
    differs from the WHOLE final token". `transcribe` emits hyphen PIECES, so
    `zide` -- part of the END word -- differs from `hill-zide` and was filed as
    an INTERIOR unreadable. It is derived BY POSITION now (tokens strictly
    before the last), so no string coincidence can move a final piece into it.

    THIS TEST ASSERTS AT THE RECORD LAYER, ON PURPOSE, AND THAT IS THE POINT.
    `report()` builds its interior finding from records with
    `not final_unreadable`, so for the 174 lines where the FINAL piece is the
    unread one the interior finding is filtered out before it is ever reached
    -- a position-blind regression would put `zide` back in
    `interior_unreadable` and `report()` would emit exactly the same codes it
    does now. An assertion phrased over `report()`'s codes therefore cannot
    fail on that half of the population, which is doctrine 48's own case (a
    check that cannot fail is decoration). Check 2 below proves the filtering
    on a built line rather than arguing it.
    """
    print("\n9. `interior_unreadable` is derived by POSITION — pinned at the "
          "RECORD layer, because the report layer cannot see half of it")
    from quality import readability as RD

    def codes(text):
        return {f.code for f in RD.report(LEX, [text])["findings"]}

    # 1. THE CATCHER. A drawn line whose end word's LAST piece is unread
    # (`_piece_end`), every word before it read. Position-blind logic
    # ("spelled differently from the whole final token") puts that piece in
    # `interior_unreadable`; the position rule cannot.
    drawn = _drawn(1, "position/end-piece", _piece_end)
    check("CONTROL: a drawn line ending on an unread last piece, whose words "
          "the lexicon reads as the dictionary file does", len(drawn) == 1)
    if drawn:
        rec = line_readability(LEX, drawn[0])
        want = _unread(_words(drawn[0])[-1])
        check("the unread piece is filed as an END-WORD piece",
              rec["final_unread_pieces"] == want
              and rec["final_unreadable_cause"] == "piece",
              f"{drawn[0]!r}: {rec['final_unread_pieces']} / "
              f"{rec['final_unreadable_cause']}; this file's rule: {want}")
        check("and `interior_unreadable` is EMPTY — the whole regression, "
              "and it is only visible here",
              rec["interior_unreadable"] == [],
              f"{rec['interior_unreadable']}: position-blind logic files the "
              f"end word's piece here, which is what 328 of 328 cases did")

    # 2. WHY IT IS NOT ASSERTED THROUGH `report()`. A line with a refused end
    # word AND genuine interior unreadables: the interior finding is filtered
    # out by `not final_unreadable`, so this code is structurally unreachable
    # for every one of that population. The old assertion in test 7 was
    # phrased over these codes and could not have failed. Few lines in the
    # collection hold both (66 in 17 files), so the line is BUILT: a drawn
    # `_piece_end` line of three words or more, with two drawn non-words
    # written over its first two words.
    drawn = _drawn(1, "position/end-piece-and-interior",
                   lambda l: _piece_end(l) and len(_words(l)) >= 3)
    made = [_nonword("position/interior/1"),
            _nonword("position/interior/2", length=6)]
    check("CONTROL: a drawn carrier whose words the lexicon reads as the "
          "dictionary file does, and two drawn non-words it leaves unread",
          len(drawn) == 1 and all(ok for _w, ok in made), f"{made!r}")
    if drawn:
        (n1, _), (n2, _) = made
        both = _swap(_swap(drawn[0], 1, n2), 0, n1)
        rec2 = line_readability(LEX, both)
        got = codes(both)
        check("this line HAS interior unreadables and a refused end word",
              rec2["interior_unreadable"] == [n1, n2]
              and rec2["final_unreadable"],
              f"{both!r}: {rec2['interior_unreadable']}")
        check("yet report() emits only the end-word code — so an interior "
              "assertion made through report() is decoration on this "
              "population (doctrine 48)",
              got == {"UNREADABLE_END_WORD_PIECE"}, f"codes: {sorted(got)}")

    # 3. THE HALF THE REPORT LAYER *CAN* SEE. A drawn line whose end word
    # reads on its last piece and not on an earlier one (`_overstates_end`),
    # so `final_unreadable` is False and the interior filter does let a
    # finding through -- position-blind logic files the earlier piece as
    # interior and this exact-set assertion catches it.
    drawn = _drawn(1, "position/earlier-piece", _overstates_end)
    check("CONTROL: a drawn line ending on a compound whose earlier piece is "
          "unread, whose words the lexicon reads as the dictionary file "
          "does", len(drawn) == 1)
    if drawn:
        rec3 = line_readability(LEX, drawn[0])
        got3 = codes(drawn[0])
        want = _unread(_words(drawn[0])[-1])
        check("an EARLIER unread piece is a final piece too, never interior",
              rec3["final_unread_pieces"] == want
              and rec3["interior_unreadable"] == [],
              f"{drawn[0]!r}: pieces={rec3['final_unread_pieces']} "
              f"interior={rec3['interior_unreadable']}; this file's rule: "
              f"{want}")
        check("and here the exact code set does catch it",
              got3 == {"END_WORD_LABEL_OVERSTATES"}, f"codes: {sorted(got3)}")

    # 4. THE STRING COINCIDENCE. When the same unread string is an interior
    # word AND the end word's unread piece, the correct answer is BOTH. This
    # catches the naive over-correction (subtract final pieces from
    # interior), which would delete a real interior gap: doctrine 24, a rule
    # that would delete a category must RELABEL instead. One line of the
    # collection held this shape when it was measured, so it is BUILT: a
    # drawn `_overstates_end` line with its end word's first unread piece
    # written over its first word.
    drawn = _drawn(1, "position/both-places", _overstates_end)
    check("CONTROL: a drawn carrier ending on a compound whose earlier piece "
          "is unread, whose words the lexicon reads as the dictionary file "
          "does", len(drawn) == 1)
    if drawn:
        piece = _unread(_words(drawn[0])[-1])[0]
        twice = _swap(drawn[0], 0, piece)
        rec4 = line_readability(LEX, twice)
        got4 = codes(twice)
        check("the SAME unread string is reported in BOTH places, because it "
              "genuinely is in both",
              rec4["final_unread_pieces"] == _unread(_words(twice)[-1])
              and rec4["interior_unreadable"] == [piece],
              f"{twice!r}: pieces={rec4['final_unread_pieces']} "
              f"interior={rec4['interior_unreadable']}")
        check("so both findings fire on one line, and neither is suppressed "
              "by the other", got4 == {"END_WORD_LABEL_OVERSTATES",
                                       "UNREADABLE_INTERIOR_WORD"},
              f"codes: {sorted(got4)}")


#: THE RUNNER IS AN EXPLICIT LIST, AND AN EXPLICIT LIST SILENTLY DROPS A NEW
#: SECTION. `test_the_letter_repertoire_is_declared_and_the_two_sites_agree`
#: was written, was correct, and did not run: the suite printed
#: `all regressions pass` over 111 checks with a whole section unexecuted, and
#: that is indistinguishable from a section that passed. Doctrine 48 inside
#: the file that pins doctrine-48 defects. The list stays (its ORDER is the
#: document's numbered sections, which a `sorted(globals())` sweep would
#: scramble), and the guard below makes the omission loud instead.
def _every_section_runs(listed):
    missing = sorted(k for k, v in globals().items()
                     if k.startswith("test_") and callable(v)
                     and v not in listed)
    check("every `test_*` in this file is in the runner's list — an "
          "explicit list that silently drops a section prints the same "
          "`all pass` as one that ran it", not missing, missing)


#: Project Gutenberg's markup for a letter ASCII cannot print: `[=x]` is x
#: with a macron (U+0304), `[:x]` x with a diaeresis (U+0308); `[oe]` is the
#: ligature, written as its two letters. Declared here from the convention,
#: not read off the normaliser's table.
_PG_DIACRITIC = re.compile(r"\[([=:])([A-Za-z])\]")
_PG_MARKS = {"=": "\u0304", ":": "\u0308"}
_BRACKETED = re.compile(r"\[([^\[\]]+)\]")


def _pg_markup(line):
    """-> the line with PG's diacritic markup and `[oe]` written as letters:
    the letter and its combining mark composed (NFC), the ligature as `oe`."""
    import unicodedata
    out = _PG_DIACRITIC.sub(lambda m: unicodedata.normalize(
        "NFC", m.group(2) + _PG_MARKS[m.group(1)]), line)
    return out.replace("[oe]", "oe")


def _supplied_span(name, line):
    """True when `line`, a sung line of the file `name`, holds one bracketed
    span and the supplied-letter table (`lyric_harness.BRACKET_SUPPLIED`,
    an input of the reader) declares its contents for that file."""
    import lyric_harness as LH
    spans = _BRACKETED.findall(line)
    return len(spans) == 1 and spans[0] in LH.BRACKET_SUPPLIED.get(name, ())


@functools.lru_cache(maxsize=1)
def _supplied_lines():
    """-> the sung lines of the English files `_supplied_span` keeps."""
    return frozenset(line for name, lines in CL.collection()
                     for line in lines if _supplied_span(name, line))


def test_the_bracket_rules_are_declared_and_read():
    """§11 — M-47/M-27 (2026-08-28): every bracket in a sung line is read by
    a DECLARED class, the wrapped note's continuation is followed in the
    files that declare it, and a caller with no file is never touched by
    another file's staging convention. Each half is proven by a MUTATION
    run in place: pull the declaration and the leak must come back.
    """
    print("\n11. the bracket-apparatus declarations "
          "(M-47/M-27, 2026-08-28)")
    import lyric_harness as LH

    # A line of a declared footnote-anchor file that ends on an anchor is
    # drawn (`_anchor_lines`, the pool §7 draws from, under a tag of its
    # own); its reader drops the span, so the kept line ends on the line's
    # own last word and not on the span's letters.
    anchored = _anchor_lines()
    pick = (CL.draw(1, f"{TAG}/anchor-file", where=lambda l: l in anchored,
                    min_files=1)[0] if anchored else None)
    check("CONTROL: the declared anchor files hold a sung line ending on a "
          "footnote anchor", pick is not None, f"{len(anchored)} lines")
    if pick is None:
        return
    anchor_file = os.path.join(SONG, pick["file"])
    m = _ANCHOR_END.fullmatch(pick["line"])
    text, span = m.group(1).strip(), f"[{m.group(2)}]"
    kept = read_lines(anchor_file)
    check("a declared file's footnote anchor is dropped: the drawn line ends "
          "on its own last word, not on the span's letters (68 of the 93 "
          "sized markers were END WORDS)",
          text in kept and pick["line"] not in kept,
          f"{pick['line']!r} -> kept {text in kept}")

    # ~~`1818.]` is no longer the first kept line of a song (one follow
    # file's wrapped publication note, found by its typed close).~~ DELETED
    # 2026-12-10: a repeat of §12's sweep that no kept line of any English
    # song file ends on an orphan `]` (that file among them), read through
    # the reader §5's sweep holds equal to `read_lines`.

    # THE CORPUS-WIDE CONTENT CLASSES, on drawn raw sung lines (DRAWN
    # 2026-12-10; they were `dr[=e]ve` and `Ph[oe]bus`, found by the typed
    # needles "ve light doust" and "bus_ by calling"). The expected text is
    # Project Gutenberg's convention, applied by `_pg_markup` here and never
    # by the normaliser's own table.
    mark = CL.draw(1, f"{TAG}/pg-diacritic",
                   where=lambda l: _PG_DIACRITIC.search(l) is not None,
                   min_files=1)[0]
    want = _pg_markup(mark["line"])
    mark_kept = read_lines(os.path.join(SONG, mark["file"]))
    check("a file's PG diacritic markup becomes the REAL letter — a drawn "
          "line's `[=x]`/`[:x]` reads as the letter with its macron or "
          "diaeresis, inside its word, not three fragments",
          want != mark["line"] and want in mark_kept
          and mark["line"] not in mark_kept,
          f"{mark['line']!r} -> {want!r} ({mark['file']}, {CL.said()})")

    lig = CL.draw(1, f"{TAG}/pg-ligature",
                  where=lambda l: "[oe]" in l, min_files=1)[0]
    lig_want = _pg_markup(lig["line"])
    check("the `[oe]` ligature expands corpus-wide by CONTENT — a drawn "
          "line's `[oe]` reads as the two letters",
          "[oe]" not in lig_want
          and lig_want in read_lines(os.path.join(SONG, lig["file"])),
          f"{lig['line']!r} -> {lig_want!r} ({lig['file']})")

    # AN EDITOR-SUPPLIED LETTER (DRAWN 2026-12-10; it was the `BOWES
    # BARNE[S]` title row, which is apparatus and not sung, so the check
    # read it past its mark). A sung line of a file the supplied-letter
    # table names, whose one bracketed span holds contents that table
    # declares for that file: with the file it reads as the line with those
    # brackets taken off; with no file it keeps them.
    supplied = CL.draw(1, f"{TAG}/supplied",
                       where=_supplied_lines().__contains__, min_files=1)[0]
    given = _BRACKETED.search(supplied["line"]).group(1)
    unbracketed = supplied["line"].replace(f"[{given}]", given)
    check("an editor-supplied letter is KEPT — a drawn line's declared "
          "supplied span reads as its letters, and with no file it keeps "
          "its bracket",
          _supplied_span(supplied["file"], supplied["line"])
          and unbracketed in read_lines(os.path.join(SONG, supplied["file"]))
          and LH.normalise_bracket_spans(supplied["line"], "")
          == supplied["line"],
          f"{supplied['line']!r} -> {unbracketed!r} ({supplied['file']})")

    # The check that the orphan caption tail is apparatus by content read a
    # line of a Welsh file; it was deleted on 7 Dec 2026, by the owner's
    # ruling that the non-English tests go.

    check("a caller with NO FILE reaches only the corpus-wide content "
          "classes — a draft's `[something]` is untouched by a file's "
          "anchor convention, and the drawn `[oe]` line still expands",
          LH.normalise_bracket_spans(pick["line"], "") == pick["line"]
          and LH.normalise_bracket_spans(lig["line"], "") == lig_want,
          f"{pick['line']!r}; {lig['line']!r}")

    # MUTATION 1: pull the drawn line's file from the anchor declaration —
    # the leak returns.
    _old = LH.BRACKET_ANCHOR_FILES
    try:
        LH.BRACKET_ANCHOR_FILES = _old - {pick["file"]}
        leaked = LH.normalise_bracket_spans(pick["line"], anchor_file)
        check("MUTATION: the drawn line's file pulled from "
              "BRACKET_ANCHOR_FILES -> the span survives and would tokenise "
              "to an end word again, so the table is the load-bearing "
              "declaration",
              leaked == pick["line"] and span in leaked, repr(leaked))
    finally:
        LH.BRACKET_ANCHOR_FILES = _old

    # MUTATION 2: pull the follow declaration — the notes' tails leak. Over
    # every English file the table declares (2026-12-10; it read one file,
    # named by its path).
    follow = sorted(n for n in LH.WRAPPED_APPARATUS_FOLLOW
                    if n.startswith("eng_"))
    raws = {n: LH.read_lyric_text(os.path.join(SONG, n)).splitlines()
            for n in follow}
    before = {n: LH.wrapped_apparatus_drops(raws[n], n) for n in follow}
    _oldf = LH.WRAPPED_APPARATUS_FOLLOW
    try:
        LH.WRAPPED_APPARATUS_FOLLOW = frozenset()
        pulled = {n: LH.wrapped_apparatus_drops(raws[n], n) for n in follow}
        check("MUTATION: the follow files' rows pulled from "
              "WRAPPED_APPARATUS_FOLLOW -> zero continuations drop, and the "
              "notes' tails would leak again",
              not any(pulled.values()),
              f"{sum(map(len, pulled.values()))} drops pulled, over "
              f"{len(follow)} files")
    finally:
        LH.WRAPPED_APPARATUS_FOLLOW = _oldf
    after = {n: LH.wrapped_apparatus_drops(raws[n], n) for n in follow}
    check("...and restored, the drops return",
          after == before and any(after.values()),
          f"{sum(map(len, after.values()))} drops over {len(follow)} files")

    # THE EXCLUSIONS ARE DECLARATIONS TOO: the two ballad-opera files are
    # NOT in the follow set because the scan measurably ate sung lines there
    # (thirteen sung lines of one song, and one file's air text) — M-152's
    # class. A row for either is a regression, not a widening.
    check("the two ballad-opera files are OUT of the follow set on purpose "
          "— their unclosed blocks sit beside bracketed SUNG stanzas",
          "eng_hall_thomas_durfey.txt" not in LH.WRAPPED_APPARATUS_FOLLOW
          and "eng_hall_john_gay.txt" not in LH.WRAPPED_APPARATUS_FOLLOW)


#: How many marked apparatus rows §12 draws.
APPARATUS_ROWS = 6
_APPARATUS_MARK = "# APPARATUS:"


def _apparatus_rows(k, tag):
    """-> k (file name, text) pairs: rows an English song file marks
    `# APPARATUS:`, the text after the mark, drawn by seed the way `CL.draw`
    draws (a file first, without replacement, then a row in it). The
    collection's sung-line rule leaves out every `#` row, so `CL` cannot
    draw one. A row is in the pool when its text holds a letter and does
    not also stand unmarked in its file (a sung line the note quotes)."""
    pool = {}
    for name, _kept in CL.collection():
        with open(os.path.join(SONG, name), encoding="utf-8") as f:
            rows = f.read().splitlines()
        marked = sorted({r[len(_APPARATUS_MARK):].strip() for r in rows
                         if r.startswith(_APPARATUS_MARK)})
        if not marked:
            continue
        unmarked = {r.strip() for r in rows if not r.lstrip().startswith("#")}
        texts = [t for t in marked
                 if re.search(r"[A-Za-z]", t) and t not in unmarked]
        if texts:
            pool[name] = texts
    rng = random.Random(f"{CL.seed()}/{tag}")
    return [(name, rng.choice(pool[name]))
            for name in rng.sample(sorted(pool), min(k, len(pool)))]


def _unbracketed(raw):
    """The sung text the bracket conventions keep from a cited raw row,
    worked out by the stated rule (brackets removed, then a `[Music:` or
    `[Sidenote:` cue word dropped from the front), never by the reader under
    test."""
    text = raw.replace("[", "").replace("]", "").strip()
    for cue in ("Music:", "Sidenote:"):
        if text.startswith(cue):
            text = text[len(cue):].strip()
    return text


def test_the_bracketed_verse_convention_keeps_the_body():
    """§12 — M-152 (2026-08-28): a bracket that wraps SUNG text keeps the
    body and loses the brackets. The THIRD declared bracket convention,
    beside M-27's span classes and M-47's wrapped-note follow: per-file
    opener rules (`BRACKETED_VERSE_FILES`), per-block rows keyed on the
    opener's own content (`BRACKET_BLOCK_ROWS`), and per-line rows for
    the orphan brackets no scan can follow (`BRACKET_LINE_EDITS`). Every
    block was read before its file was declared, and each table is proven
    load-bearing by a MUTATION run in place.
    """
    print("\n12. the bracketed-verse convention — keep the body, strip "
          "the brackets (M-152, 2026-08-28)")
    import lyric_harness as LH

    hymn_file = os.path.join(SONG, "eng_hymn_watts.txt")
    wl = read_lines(hymn_file)
    # ~~Copied text of the rows below~~ (2026-12-10): each row is CITED by
    # its place in the collection and its digest (`CL.cite`), and what the
    # reader must keep is worked out by `_unbracketed` from the cited row.
    w_open = CL.cite("song/eng_hymn_watts.txt", 25056, "c0c5a5c8d3")
    w_close = CL.cite("song/eng_hymn_watts.txt", 25059, "5ecf0edfab")
    w_cross = CL.cite("song/eng_hymn_watts.txt", 25186, "11c61a1127")
    check("the declared hymn file's bracketed optional stanza keeps its "
          "OPENING line — "
          "sung verse that was apparatus for as long as the corpus has "
          "been read (14 blocks in the file, every opener a stanza's own "
          "first line)",
          _unbracketed(w_open) in wl, w_open)
    check("...and its close line reads clean: no kept line of that file "
          "ends on a close bracket",
          not any(l.endswith("]") and l.count("]") > l.count("[")
                  for l in wl)
          and _unbracketed(w_close) in wl, w_close)
    check("the two-stanza bracketed passage closes at +8 ACROSS its own "
          "`[VERSE n]` marker — the census read this block as "
          "never-closing because its scan stopped at the marker, and "
          "reading the text refuted the census",
          _unbracketed(w_cross) in wl, w_cross)

    # The two checks of the Malay file's sung colophon were deleted on
    # 7 Dec 2026, by the owner's ruling that the non-English tests go.

    ballad_file = os.path.join(SONG, "eng_hall_thomas_durfey.txt")
    dl = read_lines(ballad_file)
    d_music = CL.cite("song/eng_hall_thomas_durfey.txt", 11553, "4a7711deda")
    d_notes = [CL.cite("song/eng_hall_thomas_durfey.txt", 5547, "db8a5c74b2"),
               CL.cite("song/eng_hall_thomas_durfey.txt", 5437, "b9f078f7d2")]
    d_close = CL.cite("song/eng_hall_thomas_durfey.txt", 612, "dfdcbe67a2")
    check("the ballad file's one `[Music: <text>` opener that CARRIES the "
          "first sung line keeps it, prefix stripped",
          _unbracketed(d_music) in dl, d_music)
    check("its `[Sidenote:` dialogue notes leave the sung stream — "
          "eleven continuation lines across ten notes",
          not any(_unbracketed(n) in l for n in d_notes for l in dl),
          d_notes)
    check("...while the bare `[Music:` cues' SUNG bodies stay, closing "
          "clean on the burden",
          _unbracketed(d_close) in dl, d_close)

    # One file is declared `direction_to_blank`. Every continuation line
    # of the file's never-closing directions is read off the file by this
    # file's own reading of that declaration: a row opening `[` with more
    # `[` than `]`, then the rows after it up to the first blank row or the
    # first row the register does not sing (`#`, `---`, `[`). The whole
    # population is checked, so no line of it is chosen.
    direction_file = os.path.join(SONG, "eng_hall_john_gay.txt")
    with open(direction_file, encoding="utf-8") as f:
        graw = f.read().splitlines()
    openers, continued = 0, []
    for i, row in enumerate(graw):
        s = row.strip()
        if s.startswith("[") and s.count("[") > s.count("]"):
            openers += 1
            for nxt in graw[i + 1:]:
                t = nxt.strip()
                if not t or t.startswith(("#", "---", "[")):
                    break
                continued.append(t)
    gl = read_lines(direction_file)
    check("the direction file's never-closing stage directions drop their "
          "continuation "
          "lines to the first blank — three direction lines across eight "
          "openers, and nothing else",
          (openers, len(continued)) == (8, 3)
          and not any(l in gl for l in continued),
          f"{openers} openers, {len(continued)} continuation lines; kept: "
          f"{[l for l in continued if l in gl]!r}")

    tail_lines = read_lines(os.path.join(
        SONG, "eng_parlour_daniel_decatur_emmett.txt"))
    # The cited row is the orphan tail itself, marked `# APPARATUS:`; its
    # text after the mark must not reach a kept line.
    e_tail = CL.cite("song/eng_parlour_daniel_decatur_emmett.txt", 16,
                     "9da5ecbc7f").split(":", 1)[1].strip()
    check("the orphan tail of a wrapped note whose opener the staging lost "
          "is apparatus by declared content",
          not any(e_tail in l for l in tail_lines), e_tail)

    mark_lines = read_lines(os.path.join(
        SONG, "eng_british_richard_lovelace.txt"))
    check("a printer's quoted-song-end mark is stripped and the sung line "
          "KEPT",
          _unbracketed(CL.cite("song/eng_british_richard_lovelace.txt",
                               1176, "3e176d1cff")) in mark_lines)
    # The reviewed editorial notes (a bibliography and its wrapped gloss
    # among them) are marked `# APPARATUS:` in the staged files.
    # Rows so marked are drawn (`_apparatus_rows`), and none may reach the
    # sung population of its file.
    rows = _apparatus_rows(APPARATUS_ROWS, f"{TAG}/apparatus-rows")
    leaked = [(name, text) for name, text in rows
              if text in read_lines(os.path.join(SONG, name))]
    check("the reviewed editorial notes leave the sung population: no drawn "
          "row marked `# APPARATUS:` is a line its file's reader keeps",
          len(rows) == APPARATUS_ROWS and not leaked,
          f"{len(rows)} drawn; kept: {leaked!r}")

    aside_lines = read_lines(os.path.join(
        SONG, "eng_american_philip_freneau.txt"))
    check("an authorial parenthetical keeps EVERY word — the "
          "bracket characters alone are stripped, because the gloss is "
          "metrically part of the verse",
          all(_unbracketed(CL.cite("song/eng_american_philip_freneau.txt",
                                   n, d)) in aside_lines
              for n, d in ((677, "f21a26f47a"), (678, "24a6f7580d"))))

    # THE SWEEP THAT CLOSES THE CLASS: no kept sung line of an English song
    # file still ends on an orphan `]`. This sweep is the instrument that
    # found the leak below, so it is asserted at ZERO rather than
    # remembered as small. It swept every language's files until 7 Dec
    # 2026; the owner's ruling that the non-English tests go narrowed it to
    # the English collection.
    orphans = []
    for name, _kept in CL.collection():
        for l in LH.load_lyric_lines(os.path.join(SONG, name)):
            if l.endswith("]") and l.count("]") > l.count("["):
                orphans.append((name, l[:60]))
    check("ZERO kept sung lines of the English song files end on an orphan "
          "`]` — the class is closed, and audit_corpus check L guards "
          "new staging", orphans == [], repr(orphans[:3]))

    # AND THE SWEEP'S ONE FINDING OUTSIDE M-152's OWN FILES: a memoir note
    # in one follow file carries a balanced footnote anchor
    # (`character,[399]`) three rows before its close, and M-47's scan —
    # whose close test was `"]" in t` — stopped there, leaking the note's
    # last three lines as verse. The close row's `]` must OUTNUMBER its `[`s
    # now; measured over all fifteen follow files, that file's 260 -> 263
    # drops is the whole delta.
    balanced_file = os.path.join(SONG, "eng_british_felicia_hemans.txt")
    hraw = LH.read_lyric_text(balanced_file).splitlines()
    hdrops = LH.wrapped_apparatus_drops(hraw, balanced_file)
    h_tail = CL.cite("song/eng_british_felicia_hemans.txt", 11246,
                     "c6c7e078f1")
    h_anchor = CL.cite("song/eng_british_felicia_hemans.txt", 11243,
                       "bf3fa00856")
    tail, anchor_row = 11246 - 1, 11243 - 1
    check("PREMISE: the reader's raw rows are the cited rows (a row index "
          "is a line number less one)",
          hraw[tail].strip() == h_tail and hraw[anchor_row].strip() == h_anchor,
          (hraw[tail][:40], hraw[anchor_row][:40]))
    check("the memoir note is followed PAST its balanced footnote anchor "
          "to the real close — all three previously leaking lines drop",
          {anchor_row, tail - 1, tail} <= hdrops
          and not any(_unbracketed(h_tail) in l
                      for l in read_lines(balanced_file)))

    check("a caller with NO FILE is untouched by every table — a draft's "
          "unclosed `[Music:` line is nobody's convention",
          LH.bracketed_verse_edits(["[Music:", "la la]"], "")
          == (set(), {}))

    check("the two follow conventions are DISJOINT — no file may declare "
          "both, because M-47's scan would eat what M-152 declares as "
          "verse (the import-time assertion's own subject)",
          not ((frozenset(LH.BRACKETED_VERSE_FILES)
                | frozenset(LH.BRACKET_BLOCK_ROWS))
               & LH.WRAPPED_APPARATUS_FOLLOW))

    wraw = LH.read_lyric_text(hymn_file).splitlines()
    # MUTATION 1: pull the hymn file's rule — every opener reverts to
    # apparatus and every close keeps its bracket.
    _old = dict(LH.BRACKETED_VERSE_FILES)
    try:
        del LH.BRACKETED_VERSE_FILES["eng_hymn_watts.txt"]
        d, e = LH.bracketed_verse_edits(wraw, hymn_file)
        check("MUTATION: the hymn file's row pulled from "
              "BRACKETED_VERSE_FILES -> "
              "zero edits, so the 14 stanza openers would be apparatus "
              "again — the table is the load-bearing declaration",
              (d, e) == (set(), {}))
    finally:
        LH.BRACKETED_VERSE_FILES.clear()
        LH.BRACKETED_VERSE_FILES.update(_old)
    check("...and restored, the edits return",
          len(LH.bracketed_verse_edits(wraw, hymn_file)[1]) == 28)

    # MUTATION 2: pull the ballad file's `[Sidenote:` row — the dialogue
    # notes' eleven continuation lines would sing again.
    draw = LH.read_lyric_text(ballad_file).splitlines()
    _oldrows = dict(LH.BRACKET_BLOCK_ROWS)
    try:
        LH.BRACKET_BLOCK_ROWS["eng_hall_thomas_durfey.txt"] = tuple(
            r for r in _oldrows["eng_hall_thomas_durfey.txt"]
            if r[1] != "[Sidenote:")
        d, _e = LH.bracketed_verse_edits(draw, ballad_file)
        check("MUTATION: the `[Sidenote:` row pulled from "
              "BRACKET_BLOCK_ROWS -> its eleven note lines leave the "
              "drop set and would leak as verse",
              len(d) == 0, repr(len(d)))
    finally:
        LH.BRACKET_BLOCK_ROWS.clear()
        LH.BRACKET_BLOCK_ROWS.update(_oldrows)

    # MUTATION 3: pull the orphan tail's line row — it sings again.
    eraw = LH.read_lyric_text(
        os.path.join(SONG,
                     "eng_parlour_daniel_decatur_emmett.txt")).splitlines()
    _oldle = dict(LH.BRACKET_LINE_EDITS)
    try:
        del LH.BRACKET_LINE_EDITS["eng_parlour_daniel_decatur_emmett.txt"]
        d, e = LH.bracketed_verse_edits(
            eraw, "eng_parlour_daniel_decatur_emmett.txt")
        check("MUTATION: the orphan tail's row pulled from "
              "BRACKET_LINE_EDITS -> "
              "nothing drops and `Mass.]` would be sung text again",
              (d, e) == (set(), {}))
    finally:
        LH.BRACKET_LINE_EDITS.clear()
        LH.BRACKET_LINE_EDITS.update(_oldle)


def test_a_wordless_score_says_identity_was_not_asked():
    print("\n13. `score()` without the words DISCLOSES that identity was not "
          "asked (`MISSING.md` M-136 (1), ruled 2026-09-01)")
    # Doctrine 3 rides the words: REPEAT and RIME_RICHE need the spellings,
    # so `light`/`light` scored on anchors alone answers RHYME. The verdict
    # is left where it is (forty-eight wordless call sites, most asking a
    # question identity does not bear on) and the omission is on the record.
    import lyric_harness as _LH
    def closed_monosyllable(w):
        return (w.isalpha() and CL.syllables(w) == 1 and CL.final_coda(w)
                and len(LEX.pronunciation_variants(w)) == 1)

    (left, right), = CL.draw_word_pairs(1, "readability/identity", where=closed_monosyllable)
    p1, _, _ = LEX.transcribe(left)
    a = _LH.anchor(_LH.syllabify(p1))
    wordless = _LH.score(a, a, DECL)
    worded = _LH.score(a, a, DECL, left, left)
    check("wordless: RHYME and no REPEAT, with the disclosure on its flags",
          "RHYME" in wordless["relations"]
          and "REPEAT" not in wordless["relations"]
          and "identity: not asked (words omitted)" in wordless["flags"],
          f"{sorted(wordless['relations'])} {wordless['flags']}")
    check("worded: REPEAT (beside the sound relations it also stands in), "
          "and no such flag",
          "REPEAT" in worded["relations"]
          and worded["relations"] - {"REPEAT"} == wordless["relations"]
          and not any("not asked" in f for f in worded["flags"]),
          f"{sorted(worded['relations'])} {worded['flags']}")
    aa, _, _ = line_anchors(LEX, left)
    bb, _, _ = line_anchors(LEX, right)
    s2 = best_score(aa, bb, DECL, left, right)
    check("the tripwire above is untouched: a worded best_score carries no "
          "disclosure and the drawn pair is still a clean 1.0 RHYME",
          s2["total"] == 1.0 and "RHYME" in s2["relations"]
          and s2["flags"] == [])


@functools.lru_cache(maxsize=1)
def _open_monos():
    """-> (sorted words, passed over): EVERY headword of the raw dictionary
    with one reading, of one syllable, its vowel primary-stressed and LAST
    (an open, vowel-final word: no coda), DERIVED from the file with no
    draw. Words the lexicon reads otherwise than the file are passed over
    (`_lexicon_reads_raw`), and counted."""
    kept, passed = [], 0
    for w in sorted(_raw_cmudict()):
        s = _one_syllable(w)
        if s is None or s[2] != "1" or s[3]:
            continue
        if _lexicon_reads_raw(w):
            kept.append(w)
        else:
            passed += 1
    return kept, passed


def _open_pairs():
    """-> (same, different): every pair of `_open_monos` words, split by the
    rule: the same vowel on different onsets (a rhyme by the dictionary: the
    `see`/`free` premise) and different vowels (the `now`/`why` premise)."""
    ws, _ = _open_monos()
    same, diff = [], []
    for i, a in enumerate(ws):
        oa, va = _one_syllable(a)[:2]
        for b in ws[i + 1:]:
            ob, vb = _one_syllable(b)[:2]
            if va != vb:
                diff.append((a, b))
            elif oa != ob:
                same.append((a, b))
    return same, diff


#: How many drawn open pairs §14 screens before its premise fails by name.
SCREEN_OPEN_TRIES = 12


def test_empty_coda_evidence_is_omitted():
    print("\n14. E-5: absent coda evidence is omitted; agreement survives")
    # DERIVED, NO DRAW (owner's ruling b, 2026-12-11): every pair of the raw
    # dictionary's open one-syllable words (`_open_pairs`). The pins this
    # section held on now/why (0.850 with evidence left out, 0.902 under the
    # explicit "gift") become the relation between the two settings on the
    # same pair, with the coda weight READ from the declaration the engine
    # scores with: leaving out an empty/empty coda renormalises the other
    # channels, so gift == w + (1 - w) * left-out, to the 3-place rounding
    # of each total. The 0.850 itself is `audit_register.py` D18's.
    import lyric_harness as _LH

    ws, passed = _open_monos()
    same, diff = _open_pairs()
    print(f"  {len(ws)} open one-syllable words ({passed} passed over: the "
          f"lexicon reads them otherwise than the file); {len(same)} "
          f"same-vowel pairs, {len(diff)} different-vowel pairs")
    check("CONTROL: the raw dictionary holds open one-syllable words of both "
          "kinds of pair", same and diff, f"{len(same)} / {len(diff)}")
    anc = {}
    for w in ws:
        p, _, _ = LEX.transcribe(w)
        anc[w] = _LH.anchor(_LH.syllabify(p))
    gift = _LH.Declaration(coda_empty_evidence="gift")
    w_coda = DECL.channel_weights["coda"]
    rule = DECL.coda_empty_evidence
    cuts = {r: DECL.theta_by_relation.get(r, DECL.theta_rhyme)
            for r in ("RHYME", "ASSONANCE")}
    print(f"  read from the declaration: coda weight {w_coda}, rule "
          f"{rule!r}, nucleus {DECL.nucleus_agreement!r}, cuts {cuts}")
    off_gift, related, undisclosed, over = [], [], [], []
    for a, b in diff:
        s = _LH.score(anc[a], anc[b], DECL, a, b)
        g = _LH.score(anc[a], anc[b], gift, a, b)
        if abs(g["total"] - (w_coda + (1 - w_coda) * s["total"])) > 0.001:
            off_gift.append((a, b, s["total"], g["total"]))
        if s["relations"]:
            related.append((a, b, sorted(s["relations"])))
        cf = [f for f in s["flags"] if f.startswith("coda: no evidence")]
        if not (len(cf) == 1
                and f"{w_coda:.3f} of the historical gift total" in cf[0]
                and "NOT scored here" in cf[0] and rule in cf[0]
                and "1 of 1 syllable" in cf[0]):
            undisclosed.append((a, b, s["flags"]))
        if s["total"] >= min(cuts.values()):
            over.append((a, b, s["total"]))
    # A pair of different vowels scoring at or over a coarse cut is REPORTED
    # (ruling b), never asserted away: under the licensed nucleus it stands
    # in no coarse relation (the check below), whatever its score.
    print(f"  REPORT: {len(over)} of {len(diff)} different-vowel pairs score "
          f"at or over the lower coarse cut {min(cuts.values())} with the "
          f"evidence left out, e.g. {over[:3]!r}")
    check("every different-vowel open pair: the evidence is LEFT OUT — its "
          "total is the explicit-gift total with the coda weight read from "
          "the declaration taken out (gift = w + (1 - w) * left-out)",
          not off_gift, f"{len(off_gift)} of {len(diff)}: {off_gift[:3]!r}")
    check("...and stands in no coarse relation under the licensed nucleus "
          "(never CONSONANCE: no coda consonant on either side)",
          DECL.nucleus_agreement == "licensed" and not related,
          f"{len(related)} of {len(diff)}: {related[:3]!r}")
    check("...and carries ONE disclosure naming the coda weight it would "
          "have been given, that it is NOT scored here, and the adopted "
          "rule read from the declaration",
          not undisclosed, f"{len(undisclosed)} of {len(diff)}: "
                           f"{undisclosed[:3]!r}")
    # REMOVED 2026-12-11: the cat/hat no-flag control repeated §3's tripwire (a drawn closed rhyme pair at 1.0 with flags == []) and §13's worded best_score with no flag.
    # THE AGREEMENT SIDE IS UNTOUCHED: an open same-vowel pair is a rhyme
    # because `coda_agrees` on empty/empty is CORRECT, and the disclosure
    # rides beside that verdict rather than against it.
    bad = []
    for a, b in same:
        f = _LH.score(anc[a], anc[b], DECL, a, b)
        if not (f["total"] == 1.0 and "RHYME" in f["relations"]
                and any(x.startswith("coda: no evidence")
                        for x in f["flags"])):
            bad.append((a, b, f["total"], sorted(f["relations"]), f["flags"]))
    check("every same-vowel open pair on different onsets is still 1.0 "
          "RHYME (the agreement side is correct and untouched) and carries "
          "the same disclosure", not bad,
          f"{len(bad)} of {len(same)}: {bad[:3]!r}")
    # The screen reads the grade's verdict, which now CARRIES the
    # comparator's flags (`quality/revise.py` grade verdicts, `flags`), so
    # a CLEAN row can say what part of it is unsupported.
    # DRAWN by seed from the different-vowel pairs above (the `now`/`why`
    # premise). THE PREMISE, read from the screen row's own attribution
    # before anything is asserted: the winning span is the end word alone
    # on both sides (`spans[side]["endword_only"]`). A winning comparison
    # that reaches into the carrier line aligns other codas, and then there
    # is nothing to disclose (the reviewer's ruling, 2026-12-11). A pair
    # failing the premise is passed over for the next drawn pair; the
    # disclosure expected is the one the comparator itself prints on the
    # pair's own anchors, never typed.
    rng = random.Random(f"{CL.seed()}/{TAG}/screen-open")
    tried, row, pair = [], None, None
    for _ in range(SCREEN_OPEN_TRIES):
        a, b = rng.choice(diff)
        r = _LH.screen_pairs([a, b], lex=LEX, decl=DECL)[0]
        sp = r.get("spans") or {}
        if all((sp.get(k) or {}).get("endword_only") for k in ("a", "b")):
            row, pair = r, (a, b)
            break
        tried.append((a, b))
    if row is None:
        raise AssertionError(
            f"PREMISE: one of {SCREEN_OPEN_TRIES} drawn different-vowel "
            f"open pairs (seed {CL.seed()}) is won on the end words alone in "
            f"the screen; passed over {tried}")
    a, b = pair
    want = [f for f in _LH.score(anc[a], anc[b], DECL, a, b)["flags"]
            if f.startswith("coda: no evidence")]
    print(f"  screen pair: {a}/{b} ({len(tried)} drawn pair(s) passed over: "
          f"the winning span reached past an end word)")
    check("the screen of a drawn different-vowel open pair, won on the end "
          "words alone: the row is CLEAN (why None, no ban) AND "
          "`coda_no_evidence` is set from the verdict's carried flags, which "
          "carry the comparator's own disclosure",
          row["why"] is None and not row["codes"]
          and len(want) == 1 and row["coda_no_evidence"] is True
          and want[0] in row["flags"],
          f"{a}/{b}: why={row['why']!r} codes={row['codes']} "
          f"{row['relations']} {row['score']} {row['flags']}; "
          f"comparator: {want}")
    wa, wb = _rhyme_words()
    rows = _LH.screen_pairs([wa, wb], lex=LEX, decl=DECL)
    check("control: the screen of a drawn closed rhyme pair sets no "
          "`coda_no_evidence` and its verdict-carried flags are empty",
          rows[0]["coda_no_evidence"] is False and rows[0]["flags"] == [],
          f"{wa}/{wb}: {rows[0]['flags']}")


def test_the_assonance_profile_says_the_band_is_off():
    print("\n15. `profile=\"assonance\"` DISCLOSES that the conjunctive band "
          "is off, and the verdict is untouched (`MISSING.md` M-136 (2), "
          "the disclosure half, 2026-09-02)")
    # A zero coda weight switches the band off, so the profile named for
    # the near relation types every pair RHYME. Whether it should emit
    # ASSONANCE is the parked, verdict-moving ruling; this flag lets a
    # reader of RHYME off that profile see the coda was never asked.
    import lyric_harness as _LH

    def _w(x):
        p, _, _ = LEX.transcribe(x)
        return _LH.anchor(_LH.syllabify(p))
    wa, wb = _assonance_words()
    print(f"  drawn: {wa}/{wb}")
    # REMOVED 2026-12-11: the verdict halves (sun/much 1.0 RHYME under the assonance profile, ASSONANCE 0.772 under the default, RHYME with the band declared off) repeat test_band.py §2 (the default ASSONANCE verdict) and §5 (the assonance profile and the band declared off); the flag halves stay, on a drawn pair.
    a = _LH.score(_w(wa), _w(wb), DECL, wa, wb, profile="assonance")
    check("a drawn assonance pair on different codas, under the assonance "
          "profile, carries the band-off disclosure on its flags",
          any(f.startswith("conjunctive band: off (profile coda weight 0.0")
              for f in a["flags"]), a["flags"])
    d = _LH.score(_w(wa), _w(wb), DECL, wa, wb)
    check("control: under the default profile the same pair carries no "
          "band-off flag",
          not any("band: off" in f for f in d["flags"]), d["flags"])
    off = _LH.score(_w(wa), _w(wb),
                    Declaration(conjunctive_band=False), wa, wb)
    check("control: a DECLARATION that switches the band off is not a "
          "profile switching it off — no flag, the declared coordinate "
          "speaks for itself (doctrine 1)",
          not any("band: off" in f for f in off["flags"]), off["flags"])


def test_the_default_doors_are_priced_where_they_answer():
    print("\n16. every relation FAMILY of the one default door carries its "
          "PINNED chance rate where its pairs are reported, and no line "
          "gates (`MISSING.md` M-138 / M-140, the disclosure halves)")
    import lyric_harness as _LH
    from quality import chance_rate as _CR
    n = _CR.SHIPPED.n
    # ONE DOOR, COUNTED PER FAMILY (REPINNED 2026-09-22, N-relation model):
    # `any` is the default door; `admit` (coarse relations at their cuts)
    # and `rhyme` are PRICED by the per-relation cuts (M-138); `schema` and
    # `any`, which contains it, are UNPRICED (M-140). Asserted APART, so a
    # wording that outlives its gap on one family fails here.
    for door, entry, word in (("schema", "M-140", "UNPRICED"),
                              ("any", "M-140", "UNPRICED"),
                              ("admit", "M-138", "PRICED"),
                              ("rhyme", "M-138", "PRICED")):
        lo, hi = _CR.ADOPTED[door]
        note = _LH.door_chance_note(door)
        check(f"`door_chance_note({door!r})` renders the ADOPTED band "
              f"{lo}..{hi} of {n:,}, names {entry} and says {word} — READ "
              f"from `chance_rate.py`, never retyped",
              f"{lo}..{hi} of {n:,}" in note and entry in note
              and f"{lo / n:.1%}" in note and word in note, note)
    check("the families do NOT say the same thing about pricing — the coarse "
          "cuts were priced 2026-09-02 and the schemas were not (doctrine 17)",
          "UNPRICED" in _LH.door_chance_note("schema")
          and "UNPRICED" not in _LH.door_chance_note("admit"))
    check("a list with no pair standing in a schema renders NOTHING "
          "(doctrine 20 in the other direction)",
          _LH.schema_default_disclosure([]) is None
          and _LH.schema_default_disclosure(
              [{"lines": (1, 2), "label": "A",
                "satisfied_by": ["RHYME", "ASSONANCE"]}]) is None)
    sd = _LH.schema_default_disclosure(
        [{"lines": (1, 3), "label": "A",
          "satisfied_by": ["CONSONANCE", "pararhyme", "consonance"]}])
    check("a pair's `SCHEMA RELATIONS` line names the pair and EVERY schema "
          "it stands in (not only the first, and not the coarse names), with "
          "the schema family's chance rate beside it — and no rescue framing",
          sd is not None and "SCHEMA RELATIONS: 1 mandated pair(s)" in sd
          and "L1~L3 (group A): pararhyme, consonance" in sd
          and "CONSONANCE" not in sd.split("—")[1]
          and "rescue" not in sd and "scalar door" not in sd
          and "M-116" in sd and "M-140" in sd
          and f"{_CR.ADOPTED['schema'][0]}..{_CR.ADOPTED['schema'][1]}" in sd,
          sd)

    # MISSING.md M-140, registered in
    # `quality/SCHEMA_END_READING_PREREGISTRATION.md` before it was measured.
    # THE SPLIT IS THE POINT AND IT MUST HAVE BOTH SIDES: a pair reads as
    # END RHYME only when a schema it stands in puts both spans at the
    # line-final token AND requires the nucleus and the coda to agree.
    # Neither `pararhyme` nor `consonance` requires the nucleus.
    check("M-140: a pair standing only in schemas a listener does not hear "
          "as end rhyme is counted apart, and named",
          "0 read as END RHYME and 1 do NOT" in sd
          and "not heard as end rhyme: L1~L3: pararhyme, consonance" in sd
          and "never summed" in sd,
          sd)
    sd_aud = _LH.schema_default_disclosure(
        [{"lines": (2, 4), "label": "B", "schemas": ["perfect rhyme",
                                                     "assonance"]}])
    check("M-140: a pair standing in an AUDIBLE schema lands in the other "
          "half, so the split has both sides (falsifier E2 does not fire); "
          "a record's own `schemas` key is read when present",
          sd_aud is not None
          and "L2~L4 (group B): perfect rhyme, assonance" in sd_aud
          and "1 read as END RHYME and 0 do NOT" in sd_aud
          and "not heard as end rhyme" not in sd_aud,
          sd_aud)
    # A DECLARED relation is stored namespaced. `schema:perfect rhyme` names
    # the registry's `perfect rhyme` and is end rhyme; `class:RHYME` is a
    # coarse relation and names no schema (2026-10-02: the first was reported
    # "not heard as end rhyme" and the second listed as a schema).
    sd_decl = _LH.schema_default_disclosure(
        [{"lines": (1, 2), "label": "A",
          "satisfied_by": ["schema:perfect rhyme"]}])
    check("a declared `schema:` relation is read as its registry schema, so "
          "a declared perfect rhyme reads as END RHYME; a declared `class:` "
          "relation names no schema",
          sd_decl is not None
          and "L1~L2 (group A): perfect rhyme" in sd_decl
          and "1 read as END RHYME and 0 do NOT" in sd_decl
          and _LH.schema_default_disclosure(
              [{"lines": (1, 2), "label": "A",
                "satisfied_by": ["class:RHYME"]}]) is None,
          sd_decl)
    sd_bad = _LH.schema_default_disclosure(
        [{"lines": (1, 2), "label": "C", "satisfied_by": ["no such schema"]}])
    check("M-140: a name the registry cannot resolve counts as NOT audible "
          "rather than raising",
          sd_bad is not None and "0 read as END RHYME and 1 do NOT" in sd_bad,
          sd_bad)
    # Grade verdicts carry EVERY relation (`relations`) and the coarse ones
    # admitted at their cuts (`admitted`). NEAR ONLY names satisfied pairs
    # whose admitted coarse relations include a near relation and NO rhyme
    # relation; a perfect rhyme is also assonance and is not counted.
    # The records' end words are DRAWN pairs of the relation each record
    # states (2026-12-11; were typed): the near-only satisfied pair and the
    # unsatisfied one are drawn assonance pairs on different codas
    # (`_assonance_pairs`), the perfect rhyme a drawn closed rhyme pair
    # (`_rhyme_words`), the consonance pair a drawn one
    # (`_consonance_words`). They are labels the disclosure prints or
    # leaves out; its choice reads the records' other fields only.
    _ass = [p for p in _assonance_pairs() if p != _assonance_words()]
    if not _ass:
        raise AssertionError(
            f"PREMISE: two drawn closed assonance pairs on different codas "
            f"(seed {CL.seed()})")
    near, rhyme, unsat, cons = (_assonance_words(), _rhyme_words(), _ass[0],
                                _consonance_words())
    lab = {k: f"{a}/{b}" for k, (a, b) in
           (("near", near), ("rhyme", rhyme), ("unsat", unsat),
            ("cons", cons))}
    if any(lab[x] in lab[y] for x in ("rhyme", "unsat")
           for y in ("near", "cons")):
        raise AssertionError(
            f"PREMISE: an excluded pair's label is not inside a printed one "
            f"(seed {CL.seed()}): {lab}")
    print(f"  near-only fixture labels: {lab}")
    verd = [
        {"lines": (1, 3), "endwords": near,
         "relations": ["ASSONANCE", "assonance", "family rhyme"],
         "admitted": ["ASSONANCE"], "score": 0.974, "why": None},
        {"lines": (2, 4), "endwords": rhyme,
         "relations": ["ASSONANCE", "CONSONANCE", "RHYME"],
         "admitted": ["ASSONANCE", "CONSONANCE", "RHYME"],
         "score": 1.0, "why": None},
        {"lines": (5, 7), "endwords": unsat,
         "relations": ["ASSONANCE", "assonance"], "admitted": [],
         "score": 0.772, "why": "x"},
        {"lines": (6, 8), "endwords": cons,
         "relations": ["CONSONANCE"], "admitted": ["CONSONANCE"],
         "score": 0.8, "why": None},
    ]
    nd = _LH.near_relation_default_disclosure(verd, 0.75)
    check("the `NEAR ONLY` line counts ONLY satisfied pairs standing in a "
          "near relation and in NO rhyme relation — not the drawn perfect rhyme (a "
          "perfect rhyme is also assonance), not the unsatisfied drawn "
          "assonance pair — by "
          "relation, each printed with its FULL relation set, with the "
          "coarse family's chance rate beside it",
          nd is not None and "NEAR ONLY: 2 mandated pair(s)" in nd
          and "ASSONANCE x1, CONSONANCE x1" in nd
          and f"L1~L3 {lab['near']} ASSONANCE+assonance+family rhyme 0.974" in nd
          and f"L6~L8 {lab['cons']} " in nd
          and lab["unsat"] not in nd and lab["rhyme"] not in nd
          # REPINNED 2026-09-24: the printed ASSONANCE cut is ~~0.82~~ 0.75,
          # re-adopted under the licensed nucleus (#375;
          # `near_relation_pricing.py --check`). Read from the declaration
          # it prints, so a disclosure that stopped printing the live cut
          # still fails.
          and f"ASSONANCE {DECL.theta_by_relation['ASSONANCE']:.2f}" in nd
          and "ASSONANCE 0.75" in nd and "CONSONANCE 0.75" in nd
          and "M-138" in nd and "ADMIT DOOR" not in nd
          and f"{_CR.ADOPTED['admit'][0]}..{_CR.ADOPTED['admit'][1]}" in nd,
          nd)
    check("control: verdicts with no near-only pass render NOTHING",
          _LH.near_relation_default_disclosure(verd[1:3], 0.75) is None)
    # The grade verdict now CARRIES the comparator's flags (E-5 / M-136),
    # and the M-136 (1) disclosure reaches a verdict only when identity was
    # not asked — production passes the words, so on a real pair it is
    # absent, which is the control this pin is worth.
    # DRAWN (`_assonance_words`): the same stressed vowel on different
    # codas, the property the typed pair stood for. What the rule settles is
    # asserted: no RHYME or CONSONANCE among the admitted coarse relations
    # (the codas differ), and the `assonance` schema (the vowels agree).
    wa, wb = _assonance_words()
    rows = _LH.screen_pairs([wa, wb], lex=LEX, decl=DECL)
    check("the grade's verdict carries `flags` and, with the words in "
          "hand, no `identity: not asked` — production asks; the row lists "
          "EVERY relation (its admitted coarse ones and the `assonance` "
          "schema), no RHYME or CONSONANCE, and the pair is not refused",
          isinstance(rows[0]["flags"], list)
          and not any("not asked" in f for f in rows[0]["flags"])
          and not {"RHYME", "CONSONANCE"} & set(rows[0]["coarse_relations"])
          and "assonance" in rows[0]["schema_relations"]
          and set(rows[0]["relations"]) == (set(rows[0]["coarse_relations"])
                                            | set(rows[0]["schema_relations"]))
          and rows[0]["why"] is None,
          f"{wa}/{wb}: {rows[0]['relations']} {rows[0]['flags']} "
          f"why={rows[0]['why']!r}")


# The complete pre-sharding runner inventory, in its original order.
_SECTIONS = (
    test_readable_pairs_are_untouched,
    test_constructed_oov_final,
    test_real_corpus_line,
    test_refusals_are_split_out_not_deleted,
    test_corpus_song_rate_is_pinned,
    test_zero_syllable_word_has_no_anchor,
    test_every_emitted_code_has_a_case,
    test_the_manufactured_rhyme_is_refused,
    test_the_letter_repertoire_is_declared_and_the_two_sites_agree,
    test_interior_is_derived_by_position,
    test_the_bracket_rules_are_declared_and_read,
    test_the_bracketed_verse_convention_keeps_the_body,
    test_a_wordless_score_says_identity_was_not_asked,
    test_empty_coda_evidence_is_omitted,
    test_the_assonance_profile_says_the_band_is_off,
    test_the_default_doors_are_priced_where_they_answer,
    test_a_spaced_enclitic_joins_its_word_and_an_elided_word_does_not,
)


if __name__ == "__main__":
    _every_section_runs(_SECTIONS)
    from quality.shard import run_sections
    sys.exit(run_sections(_SECTIONS, "TEST_READABILITY_SHARD", FAILURES,
                          footer='all readability / recorded-refusal regressions pass'))
