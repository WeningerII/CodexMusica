#!/usr/bin/env python3
"""Regressions for the null constructors in `quality/controls.py` (§1-4) and
for the coverage machinery in `quality/relations_null.py` (§5-8).

Every check here is a defect that was FOUND in this code, not a property
somebody thought would be nice to have.

  1. DOCTRINE 66. `rime_pool_redeal` built its candidate lists by iterating
     `set(words)`. Python randomises str hashing per interpreter, so the same
     seed printed `band_pass` 0.4187 on one run and 0.4099 on the next. The
     guard runs the constructor in two SUBPROCESSES with different
     PYTHONHASHSEED, because that is the only place the defect is visible --
     it cannot reproduce inside one interpreter.
  2. THE PRESERVATION CLAIM. `cross_item_redeal` says it preserves the line
     count, the words per line and each word's stress shape. That claim is
     what makes the geometry comparison legitimate, so it is asserted rather
     than documented.
  3. THE IDENTITY-MAP CHECKER. `differs` has to return 0 on a randomisation
     that cannot move, which is the whole point of it existing.
  4. THE DETECTION FLOOR HAS TO MOVE. If `rime_pool_redeal` stops separating
     mono from dispersed, `RESULTS_NULL_SHAPES.md` §3.3 has lost the arms that
     make its null readable, and doctrine 76 says a null without a detection
     floor is an unfalsifiable claim wearing a number.

§5-8 are the relations layer, added when `relations_null.py` grew a census
and a whole-registry sweep. THREE of the schemas in `relations.REGISTRY` (of 77
then) had a hand-written arm; 74 shipped a printed instance count with no matched
control (the registry is ~~77~~ ~~78~~ ~~80~~ 79 since M-40, a61fe4e69, so ~~74~~ ~~75~~ 77 now), and the census exists to say WHICH OF FIVE REASONS applies to each,
because they have five different remedies (doctrine 44).

  5. THE GUARDS MUST NOT DISQUALIFY THE ARMS THE FILE ALREADY REPORTS.
     `statistic_degeneracy` drops a statistic that is constant by
     construction (doctrine 20). If it dropped `internal rhyme ·
     local_fraction@0`, `perfect rhyme · local_fraction@2` or `Kalevala ·
     line_fraction`, it would have deleted this file's own recorded table
     while looking like a tightening.
  6. THE DERIVATION IS NOT THE AUTHORITY (doctrine 68). `null_menu` derives
     `perfect rhyme · count · line_final_permutation` to be an identity map;
     the recorded table measured 89.5% of replicates differing on exactly
     that pair (that row can no longer be measured, #656: its end rhymes are
     now undecided between readings; `OFF_MENU_MOVERS` holds the current
     counterexamples). So the SWEEP must
     run every null anyway, and this asserts the plan does.
  7. THE SECOND RUNNER MUST AGREE WITH THE FIRST. `sweep` shares replicates
     across schemas where `run_many` does not; on the same schema, statistic,
     null, seed and slice the two must return the identical observation and
     the identical replicate values, or one of them is wrong and nothing says
     which. `keep` is asserted not to be a coordinate of any number here for
     the same reason.
  8. `NEVER_PROVIDED` HAS TO STAY FALSE. Three capabilities have no branch in
     `Stream.provides` at all, so three schemas can never produce an
     observation on any text. The day one is implemented that is a
     capability, not a comment, and this fails until the table is updated
     (doctrine 48).

None of these touches the time layer, so the file runs in seconds.

Run: python3 quality/test_null_shapes.py
"""

import functools
import os
import subprocess
import sys
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from lyric_harness import Lexicon, line_tokens, word_syllable_map  # noqa: E402
from quality import corpus_lines as CL                             # noqa: E402
from quality.controls import (cross_item_redeal, differs,          # noqa: E402
                              rime_pool_redeal)
import quality.relations as R                                      # noqa: E402
import quality.relations_null as N                                 # noqa: E402

LEX = Lexicon()
PASS, FAIL = [], []


def check(name, ok, note=""):
    (PASS if ok else FAIL).append(name)
    print("  %s  %s" % ("PASS" if ok else "FAIL", name))
    if note:
        print("          %s" % note)


def shape(w):
    return tuple(s["stress"] for s in word_syllable_map(LEX, w))


def rime(w):
    sy = word_syllable_map(LEX, w)
    return None if not sy else (sy[-1]["nucleus"], tuple(sy[-1]["coda"]))


def _passed(what, why):
    print("passed over (draw seed %s): %r: %s" % (CL.seed(), what, why))


#: The four stress shapes a drawn item's words may have: one syllable, weak
#: or strong, and two with either one strong. `cross_item_redeal` deals a
#: word a same-shaped word from the OTHER items, so a word whose shape no
#: other item holds cannot be dealt one and its line would break the
#: preservation claim for a reason that is the draw's, not the function's.
COMMON_SHAPES = {(0,), (1,), (1, 0), (0, 1)}
#: Lines to an item. At 12 the admissible null's share left its declared
#: band at 1 of 201 draw seeds (1.71x at seed 6); at 18 it stayed inside at
#: all 121 tried.
ITEM_LINES = 18


def _items():
    """-> four drawn items, each ITEM_LINES neighbouring lines of ONE song
    file, the four files different: so each item has its own vocabulary and
    its own rime inventory, which is what §2 and §4 are about.

    THE LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed lines).
    A line is drawn, then the item is the first ITEM_LINES lines from it
    on, in its file's order, that are plain, 4 to 8 words, read in full by
    the dictionary and made of COMMON_SHAPES words (`shape` below, the
    reader's own). A start with too few such lines in the next
    4 x ITEM_LINES, or with one of them twice, is passed over and printed.
    Chosen by the dictionary and the reader's stress shapes, never by the
    redeals under test."""
    base = CL.filter_from("4-8", plain=True, is_readable=True)
    files = dict(CL.collection())

    def fits(line):
        return base(line) and all(shape(w) in COMMON_SHAPES
                                  for w in line_tokens(line))

    out = []
    for row in CL.draw(120, "null-shapes/items", base):
        lines = files[row["file"]]
        at = lines.index(row["line"])
        run = [l for l in lines[at:at + 4 * ITEM_LINES] if fits(l)][:ITEM_LINES]
        if len(run) < ITEM_LINES:
            _passed(row["line"], "only %d fitting lines follow it in %s"
                    % (len(run), row["file"]))
        elif len(set(run)) < ITEM_LINES:
            _passed(row["line"], "a line comes twice among those after it")
        else:
            out.append(run)
            if len(out) == 4:
                return out
    raise SystemExit("draw seed %s: 120 drawn lines start fewer than four "
                     "items" % CL.seed())


ITEMS = _items()

_SUBPROC = r"""
import sys
sys.path.insert(0, %r)
from lyric_harness import Lexicon, line_tokens, word_syllable_map
from quality.controls import rime_pool_redeal, cross_item_redeal
LEX = Lexicon()
shape = lambda w: tuple(s["stress"] for s in word_syllable_map(LEX, w))
def rime(w):
    sy = word_syllable_map(LEX, w)
    return None if not sy else (sy[-1]["nucleus"], tuple(sy[-1]["coda"]))
ITEMS = %r
a = rime_pool_redeal(ITEMS, line_tokens, shape, rime, "mono", 7)
b = rime_pool_redeal(ITEMS, line_tokens, shape, rime, "dispersed", 7)
c, _ = cross_item_redeal(ITEMS, line_tokens, shape, seed=7)
print(repr((a, b, c)))
"""


def run_under(hashseed):
    env = dict(os.environ, PYTHONHASHSEED=str(hashseed))
    out = subprocess.run([sys.executable, "-c", _SUBPROC % (ROOT, ITEMS)],
                         capture_output=True, text=True, env=env, cwd=ROOT)
    if out.returncode:
        raise RuntimeError(out.stderr[-2000:])
    return out.stdout.strip()


def main():
    print("=" * 62)
    print("NULL-SHAPE REGRESSIONS — quality/controls.py")
    print("=" * 62)

    print("\n1. DOCTRINE 66 — the same seed under two PYTHONHASHSEEDs")
    a, b = run_under(0), run_under(12345)
    check("both redeals reproduce across interpreter runs", a == b,
          "a set-iteration tie here printed two different band_pass values "
          "for one seed")

    print("\n2. THE PRESERVATION CLAIM — cross_item_redeal")
    red, stats = cross_item_redeal(ITEMS, line_tokens, shape, seed=7)
    check("line count preserved per item",
          [len(x) for x in red] == [len(x) for x in ITEMS])
    check("words per line preserved",
          all(len(line_tokens(p)) == len(line_tokens(q))
              for it, jt in zip(red, ITEMS) for p, q in zip(it, jt)))
    same_shape = all(shape(p) == shape(q)
                     for it, jt in zip(red, ITEMS)
                     for lp, lq in zip(it, jt)
                     for p, q in zip(line_tokens(lp), line_tokens(lq)))
    check("every word keeps its stress shape (so the grid is identical)",
          same_shape,
          "exact %d, count-only %d, kept %d"
          % (stats["exact"], stats["count_only"], stats["kept"]))
    # LEAVE-ONE-OUT, ASSERTED RATHER THAN ASSUMED. Disjointness is the wrong
    # test -- `the` is in every item and may legitimately come back. The real
    # invariant is that a word occurring ONLY in item i can never appear in
    # item i's redeal, because item i's own counts are subtracted from the
    # pool. That is doctrine 13 in one assertion.
    def words_of(it):
        return [w for l in it for w in line_tokens(l)]

    leaks = []
    for i, it in enumerate(ITEMS):
        elsewhere = {w for j, o in enumerate(ITEMS) if j != i
                     for w in words_of(o)}
        private = set(words_of(it)) - elsewhere
        leaks += [w for w in words_of(red[i]) if w in private]
    check("a word unique to an item never returns to it (doctrine 13)",
          not leaks,
          "%d private word types across the four items; leaks %d"
          % (sum(len(set(words_of(it)) -
                     {w for j, o in enumerate(ITEMS) if j != i
                      for w in words_of(o)})
                 for i, it in enumerate(ITEMS)), len(leaks)))

    print("\n3. THE IDENTITY-MAP CHECKER — differs")
    n, m = differs([3, 1, 2], [[1, 2, 3], [2, 3, 1], [3, 2, 1]], key=sum)
    check("a symmetric statistic reports 0 differing replicates",
          n == 0 and m == 3, "sum() is invariant under permutation")
    n2, _ = differs([3, 1, 2], [[9, 1, 2], [3, 1, 2]], key=sum)
    check("a statistic that moves is counted", n2 == 1)

    print("\n4. THE DETECTION FLOOR HAS TO MOVE (doctrine 76)")
    mono = rime_pool_redeal(ITEMS, line_tokens, shape, rime, "mono", 7)
    disp = rime_pool_redeal(ITEMS, line_tokens, shape, rime, "dispersed", 7)

    def classes(arm):
        return sum(len({rime(w) for l in it for w in line_tokens(l)})
                   for it in arm)

    cm, cd = classes(mono), classes(disp)
    check("mono collapses rime classes below dispersed", cm < cd,
          "distinct rime classes summed over items: mono %d, dispersed %d"
          % (cm, cd))
    check("the floor arms are not each other", mono != disp)

    # MISSING.md L-2 — real sonnets do not separate from scrambled text on
    # event rate, and this is WHY: the admissible null preserves the item's
    # private rime inventory, so the quantity a rate comparison reads barely
    # moves under it. Pinned as RATIOS against the real arm rather than as
    # point values, so a derivation lot that shifts every number leaves the
    # relationship standing (doctrine 58):
    #
    #   cross_item_redeal   ~0.85x real  — inside a declared <=1.5x band
    #   rime_pool mono      ~7.7x  real  — declared inadmissible, far outside
    #   rime_pool dispersed ~0.35x real  — declared inadmissible, far outside
    #
    # Red the day an admissible null actually destroys the private inventory
    # (the ratio leaves the band), and red the day a NEW span-multiset null
    # lands in quality.controls, since the roster clause names the seven
    # public functions the module has.
    import quality.controls as _CTRL

    def _identity_share(arm):
        tot = same = 0
        for it in arm:
            ws = [w for l in it for w in line_tokens(l)]
            for i in range(len(ws)):
                for j in range(i + 1, len(ws)):
                    tot += 1
                    if rime(ws[i]) == rime(ws[j]):
                        same += 1
        return same / tot if tot else 0.0

    _real = _identity_share(ITEMS)
    _xi = _identity_share(cross_item_redeal(ITEMS, line_tokens, shape,
                                            seed=7)[0])
    _mono = _identity_share(mono)
    _disp = _identity_share(disp)
    _public = sorted(n for n in dir(_CTRL)
                     if not n.startswith("_")
                     and callable(getattr(_CTRL, n))
                     and getattr(getattr(_CTRL, n), "__module__", "")
                     == _CTRL.__name__)
    check("the admissible null leaves the item's private rime inventory "
          "nearly intact while both inadmissible floors do not — which is "
          "why a rate comparison cannot separate (MISSING.md L-2)",
          _real > 0
          and 0.5 <= _xi / _real <= 1.5
          and _mono / _real > 3
          and _disp / _real < 0.5
          and _public == ["calibrated_threshold", "cross_item_redeal",
                          "differs", "permuted_label_null",
                          "rime_pool_redeal", "shuffle_twin",
                          "twin_is_degenerate"],
          "real %.4f | cross_item %.4f (%.2fx) | mono %.4f (%.2fx) | "
          "dispersed %.4f (%.2fx)"
          % (_real, _xi, _xi / _real, _mono, _mono / _real,
             _disp, _disp / _real))

    forced_gap_sections()
    relations_sections()

    # 9. THE LEDGER RUNS IN THE SUITE, not only from the CLI. `--verify` is a
    # command someone has to remember, which is the exact failure doctrine 48
    # names -- and EXTENDABLE was a number in a docstring that no code read
    # until the ledger existed. The CHEAP tier only: `--verify --deep` is a
    # full sweep at 2m5s and would break this file's "runs in seconds"
    # promise, so it belongs on a nightly and not here.
    print("\n9. THE EXTENSION LEDGER (doctrine 48)")
    cov, refused = N.ledger_census()
    check("the ledger's declared corpus was actually read", refused is None,
          str(refused) if refused else "")
    bad = N.verify_extension(cov=cov) if refused is None else [str(refused)]
    check("every marker in EXTENSION_LEDGER still says what it said",
          not bad, "\n          ".join(bad))
    if refused is None:
        coverage_refusal_sections(cov)

    print("\n" + "=" * 62)
    if FAIL:
        print("FAILED: %s" % ", ".join(FAIL))
        return 1
    print("%d checks pass — the constructors reproduce and the floor moves"
          % len(PASS))
    return 0


# ---------------------------------------------------------------------------
# §5-8  quality/relations_null.py — the census, the sweep, the planted floor
# ---------------------------------------------------------------------------

def _far():
    """-> an ABCD ABCD text: every rhyme partner is FOUR lines away. The
    wide gap is the point: it puts the observed `local_fraction@2` on the
    floor so the planted arm has somewhere to go, which a quatrain would
    not.

    THE LINES ARE DRAWN (the owner's ruling of 1 Dec 2026: no typed lines):
    four drawn rhyme pairs of plain lines of 5 to 7 words, on four
    different end keys by the pronouncing dictionary (`CL.end_key`), the
    first lines of the pairs and then their partners. A pair is passed
    over (and printed) when its end key is already taken, or when the
    reader gives either last word more than one reading: an end rhyme
    between readings is undecided now (#656), and a text with none decided
    measures nothing. Chosen by the dictionary and the reader's count of
    readings, never by the relations under test."""
    keys, pairs = set(), []
    for pair in CL.draw_pairs(80, "null-shapes/far", "rhyme",
                              where=CL.filter_from("5-7", plain=True)):
        key = CL.end_key(pair[0], "rhyme")
        many = [w for w in (CL.words_of(l)[-1] for l in pair)
                if len(LEX.pronunciation_variants(w)) != 1]
        if key in keys:
            _passed(pair, "its end key is already taken")
        elif many:
            _passed(pair, "the reader gives %s more than one reading"
                    % ", ".join(many))
        else:
            keys.add(key)
            pairs.append(pair)
            if len(pairs) == 4:
                return [a for a, _ in pairs] + [b for _, b in pairs]
    raise SystemExit("draw seed %s: 80 drawn rhyme pairs hold fewer than "
                     "four for the far text" % CL.seed())


FAR = _far()


def _word_twice():
    """-> (a drawn word of one syllable that the reader gives one reading,
    another drawn word of one syllable): the words of the one built line
    that holds a word twice. Chosen by the reader's count of readings and
    syllables, never by the relations under test."""
    def plain_one(word):
        readings = LEX.pronunciation_variants(word)
        return (word.isalpha() and len(readings) == 1
                and sum(p[-1].isdigit() for p in readings[0]) == 1)
    words = [d["word"] for d in CL.draw_words(
        2, "null-shapes/twice", where=plain_one)]
    return words[0], words[1]


@functools.cache
def _lexicon():
    return Lexicon()


def _drawn_no_rhyme_pair():
    """A determinate negative, DRAWN: two words that share neither a rhyme
    nor a stressed vowel by the dictionary (`CL.draw_word_pairs`, relation
    "none"). PREMISE named when the pool gives none."""
    # PREMISE on the rule: each word has exactly one reading in the reader, so the
    # zero stream is a determinate negative, not the two-reading effect.
    pairs = CL.draw_word_pairs(20, "null-shapes/no-rhyme", relation="none",
                               where=lambda w: w.isalpha() and len(w) >= 3
                               and len(_lexicon().pronunciation_variants(w)) == 1)
    if not pairs:
        raise AssertionError("PREMISE: null-shapes/no-rhyme: no drawn pair "
                             "shares neither a rhyme nor a stressed vowel")
    return pairs[0]


def _dictionary_readings():
    """-> {word: [phones, ...]}: EVERY reading of every word in the staged
    `cmudict.dict`, parsed here (`CL.cmudict` keeps only the first)."""
    import re
    out = {}
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as fh:
        for raw in fh:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            word = re.sub(r"\(\d+\)$", "", parts[0]).lower()
            phones = tuple(parts[1:])
            bucket = out.setdefault(word, [])
            if phones not in bucket:
                bucket.append(phones)
    return out


def _reader_readings(w):
    return [tuple(r) for r in _lexicon().pronunciation_variants(w)]


def _reading_verdicts(lines):
    """PREMISE on the program (test_reader's route): every reading combination of
    the first line's end word, the pinned phonology of each, and that reading's
    verdict on the pair of lines under the perfect rhyme. -> (complete, verdicts)."""
    from quality.phonology import get as get_phonology
    phon = get_phonology("eng")
    stream = R.build_stream(lines, phon, declaration={"language": "eng"})
    last = len(stream.lexical_tokens[0]) - 1
    combos, complete = R.reading_combos(stream, {(0, last)})
    if combos is None:
        return False, []
    schema = R.REGISTRY["perfect rhyme"]
    verdicts = []
    for combo in combos:
        pinned = R.pinned_phonology(stream, combo)
        if pinned is None:
            return False, []
        pstream = R.build_stream(lines, pinned, declaration={"language": "eng"})
        verdict, _ = R.resolve_line_pair(schema, pstream, (1, 2),
                                         lambda q: R.build_stream(lines, q, declaration={"language": "eng"}))
        verdicts.append(verdict)
    return complete, verdicts


def _drawn_uncertain_pair():
    """A DRAWN pair (a, b): from the dictionary, a word with two readings in the
    reader and a word with one, drawn by a hash of the run seed. The filter is the
    PREMISE on the program (`_reading_verdicts`): the reading combinations of `a`
    are complete, and the per-reading verdicts disagree (at least one True and one
    False). The claim is then checked on the merged stream. PREMISE named when
    none is found in the draw."""
    import hashlib
    seed = CL.seed()
    def key(*parts):
        return hashlib.sha256("/".join([str(seed), "null-shapes/uncertain", *parts]).encode()).hexdigest()
    words = [w for w in _dictionary_readings() if w.isalpha() and w.islower() and len(w) >= 3]
    def stressed(phones):
        return next(q[:-1] for q in reversed(phones) if q.endswith("1"))
    def vowels(w):
        return {stressed(r) for r in _reader_readings(w) if any(q.endswith("1") for q in r)}
    twos = sorted((w for w in words if len(_reader_readings(w)) == 2), key=lambda w: key("a", w))
    ones = [w for w in words if len(_reader_readings(w)) == 1]
    # Partner candidates: one-reading words that share a stressed vowel with one
    # of a's readings (a dictionary fact that only narrows the search); the
    # program's per-reading verdicts below are the premise that decides the pair.
    one_by_vowel = {}
    for b in ones:
        for v in vowels(b):
            one_by_vowel.setdefault(v, []).append(b)
    tried = 0
    for a in twos:
        cands = sorted({b for v in vowels(a) for b in one_by_vowel.get(v, []) if b != a},
                       key=lambda b: key("b", a, b))
        partners = cands[:40]
        for b in partners:
            tried += 1
            if tried > 3000:
                break
            complete, verdicts = _reading_verdicts([a, b])
            if complete and True in verdicts and False in verdicts:
                return (a, b)
        if tried > 3000:
            break
    raise AssertionError(f"PREMISE: null-shapes/uncertain: no drawn pair among {tried} "
                         "had per-reading verdicts that disagree")


def _drawn_semirhyme_pair():
    """A DRAWN pair of line-end words, each with one reading in the reader, whose
    two-line stream the program's own semirhyme judge (`R.realise`) makes a TRUE
    instance (PREMISE on the judge; the claim is about the endpoint span rule,
    not the judge). Candidates share a stressed vowel with each other (a
    dictionary fact that only narrows the search); the first TRUE instance in a
    hash order of the run seed is taken and printed. PREMISE named when none."""
    import hashlib
    from quality.phonology import get as get_phonology
    phon = get_phonology("eng")
    seed = str(CL.seed())
    def key(*parts):
        return hashlib.sha256("/".join([seed, "null-shapes/semirhyme", *parts]).encode()).hexdigest()
    words = [w for w in _dictionary_readings() if w.isalpha() and w.islower() and len(w) >= 3
             and len(_reader_readings(w)) == 1]
    def stressed(phones):
        return next((q[:-1] for q in reversed(phones) if q.endswith("1")), None)
    by_vowel = {}
    for w in words:
        v = stressed(_reader_readings(w)[0])
        if v:
            by_vowel.setdefault(v, []).append(w)
    tried = 0
    for v in sorted(by_vowel, key=lambda v: key("v", v)):
        group = sorted(by_vowel[v], key=lambda w: key("w", w))[:40]
        for i, a in enumerate(group):
            for b in group[i + 1:i + 5]:
                tried += 1
                stream = R.build_stream([a, b], phon, declaration={"language": "eng"})
                got = R.realise(R.REGISTRY["semirhyme"], stream)
                if not isinstance(got, R.Refusal) and any(x.verdict is True for x in got):
                    print(f"drawn semirhyme pair (seed {seed}): {a} / {b}")
                    return [a, b]
                if tried > 1500:
                    break
            if tried > 1500:
                break
        if tried > 1500:
            break
    raise AssertionError(f"PREMISE: null-shapes/semirhyme: no drawn pair among {tried} "
                         "is a TRUE semirhyme instance under the program's judge")


def _drawn_two_syllable_word():
    """A DRAWN word with one reading in the reader.
    PREMISE named when none is drawn."""
    # PREMISE: exactly one reading in the reader, and at least two syllables by it.
    # (The M-46 "searched" and "asymmetric" spans share a line only for a word of
    # two or more syllables: with no syllable premise, seeds 11, 17 and 29 fail
    # those two checks by name.)
    def two_or_more(w):
        rs = _lexicon().pronunciation_variants(w)
        return len(rs) == 1 and sum(ph[-1].isdigit() for ph in rs[0]) >= 2
    got = CL.draw_words(1, "null-shapes/two-syllables",
                        where=lambda w: w.isalpha() and w.islower() and two_or_more(w))
    if not got:
        raise AssertionError("PREMISE: null-shapes/two-syllables: no drawn "
                             "two-syllable word")
    return got[0]["word"]


def coverage_refusal_sections(cov):
    """An absent implementation, absent declaration, and unknown reading
    require different remedies. Exercise actual judges, not fabricated rows.
    """
    from quality.phonology import get as get_phonology
    phon = get_phonology("eng")
    by = {c.schema: c for c in cov}
    # 2026-09-24: THE FOUR FORMERLY UNIMPLEMENTED FULL FIGURES NOW JUDGE.
    # Until #375 (M-309, "the four unsupported shapes ... now judge") this
    # check read "all four unimplemented full figures require implementation"
    # and asserted cannot_obtain / unsupported_shape / IMPLEMENT for the three
    # sain variants and 平仄. #375 gave them member bindings
    # (`relations.FULL_SHAPES`), so that assertion now describes a state the
    # code deliberately left. The distinction the check exists for is kept:
    # the sain variants MEASURE on the ledger slice (no refusal at all), 平仄
    # now refuses for a DECLARABLE capability (its template, which a caller
    # supplies), and a figure with no member bindings is STILL sent to
    # IMPLEMENT — exercised through the real judge on a copy of a figure
    # under a name outside FULL_SHAPES, since no registry schema is one now.
    # 2026-10-27 (#519 finding c): ~~a name outside FULL_SHAPES~~ — the
    # member bindings are the row's declared `judge`, read by every whole-
    # figure dispatch, so a renamed copy KEEPS its bindings and judges. A
    # figure with none is the copy with no judge.
    # Every cynghanedd sain figure the registry holds (read from the program; the
    # fourth, drosgl, was added after this check's wording was written).
    sain = tuple(sorted(n for n in R.REGISTRY if n.startswith("cynghanedd sain")))
    assert sain, "PREMISE: the registry holds no cynghanedd sain figure"
    tmpl = by["平仄 tonal template"]
    unbound = replace(R.REGISTRY["cynghanedd sain"],
                      name="a figure with no member bindings (test)", judge="")
    assert unbound.name not in R.FULL_SHAPES
    assert unbound.judge not in R.FULL_JUDGES
    got, refusal = N.ledger_slice()
    assert refusal is None, refusal
    ledger_lines, ledger_phon, lang = got
    st = N._stream_of([R.tokenise(l) for l in ledger_lines if l.strip()],
                      ledger_phon, lang)
    ub = N.coverage(st, schemas={unbound.name: unbound})[0]
    check("every sain figure now judges, 平仄 asks for a declaration, and "
          "an unbound figure still requires implementation",
          all(by[n].verdict != "cannot_obtain"
              and by[n].refusal_kind != "unsupported_shape"
              and by[n].instances > 0 for n in sain)
          and tmpl.verdict == "cannot_obtain"
          and tmpl.refusal_kind == "capability"
          and not tmpl.requires_implementation
          and "declare" in tmpl.remedy
          and ub.verdict == "cannot_obtain"
          and ub.refusal_kind == "unsupported_shape"
          and ub.requires_implementation
          and ub.remedy.startswith("IMPLEMENT ")
          and "member" in ub.detail,
          "; ".join(f"{n}: {by[n].verdict}/{by[n].instances}" for n in sain)
          + f"; 平仄: {tmpl.verdict}/{tmpl.refusal_kind}; unbound: "
          f"{ub.verdict}/{ub.refusal_kind}")
    lines = ["cat", "hat", "bat"]
    schema = R.REGISTRY["monorhyme / leash"]
    bare = R.build_stream(lines, phon, declaration={"language": "eng"})
    framed = R.build_stream(lines, phon, declaration={"language": "eng"},
                            stanzas=[1, 1, 1], stanza_source="declared")
    absent = N.coverage(bare, schemas={schema.name: schema})[0]
    present = N.coverage(framed, schemas={schema.name: schema})[0]
    check("an executable figure with a missing frame asks for a declaration",
          absent.verdict == "cannot_obtain"
          and not absent.requires_implementation
          and "declare" in absent.remedy
          and present.instances > 0
          and present.verdict == "extendable")
    for name in ("enjambed rhyme", "linked rhyme"):
        schema = R.REGISTRY[name]
        c = by[name]
        check(name + " preserves unresolved witnesses instead of reporting zero",
              c.verdict == "cannot_obtain" and c.instances == -1
              and c.unresolved_instances > 0 and c.capability == "reading"
              and not c.requires_implementation and "resolve" in c.remedy)
        for keep in ("all", ("true",)):
            values, refused = N._measure(st, schema,
                                        [N.STATISTICS["count"]], keep=keep)
            check(name + " cannot turn unknown into a numeric null observation "
                  + repr(keep), values is None and isinstance(refused, R.Refusal)
                  and refused.capability == "reading")
    zero = R.build_stream(list(_drawn_no_rhyme_pair()), phon,
                          declaration={"language": "eng"})
    schema = R.REGISTRY["perfect rhyme"]
    c = N.coverage(zero, schemas={schema.name: schema})[0]
    values, refused = N._measure(zero, schema, [N.STATISTICS["count"]])
    check("a determinate negative still yields a measured zero",
          c.verdict == "no_instance" and c.instances == 0
          and c.unresolved_instances == 0 and values == [0] and refused is None)
    c = by["paroemion"]
    raw = R.realise(R.REGISTRY[c.schema], st)
    check("partial coverage reports confirmed and unresolved counts separately",
          c.instances > 0 and c.unresolved_instances > 0
          and c.instances == sum(i.verdict is True for i in raw)
          and c.unresolved_instances == sum(i.verdict is None for i in raw))
    panel = {r.schema: r for r in N.panel_census([], {"ledger": (None, cov, None)})}
    # 2026-09-24: the implementation-required side is `refrain by reference`
    # (its capability is in NEVER_PROVIDED) now that #375 bound the four
    # figures this used to name; 平仄 joins the declarable side as the
    # capability remedy, distinct from the reading remedy.
    check("panel aggregation keeps implementation and reading remedies distinct",
          panel["refrain by reference"].verdict
          == "cannot_obtain_never_provided"
          and panel["refrain by reference"].detail.startswith("NEVER PROVIDED")
          and panel["平仄 tonal template"].verdict == "cannot_obtain_declarable"
          and "declare" in panel["平仄 tonal template"].detail
          and "resolve" not in panel["平仄 tonal template"].detail
          and all(panel[n].verdict == "cannot_obtain_declarable"
                  and "resolve" in panel[n].detail
                  for n in ("enjambed rhyme", "linked rhyme")))
    empty_panel = N.panel_census([], {})
    check("an unmeasured panel cannot report an observed absence",
          all(r.verdict == "cannot_obtain_declarable" and r.capability == "corpus"
              and "not an observed absence" in r.detail for r in empty_panel))
    schema = R.REGISTRY["perfect rhyme"]
    uncertain = R.build_stream(list(_drawn_uncertain_pair()), phon,
                               declaration={"language": "eng"})
    uncertain_cov = N.coverage(uncertain, schemas={schema.name: schema})
    zero_cov = N.coverage(zero, schemas={schema.name: schema})
    mixed = {r.schema: r for r in N.panel_census([], {
        "zero": (None, zero_cov, None),
        "unknown": (None, uncertain_cov, None)})}[schema.name]
    check("a measured zero on one slice cannot erase another slice's uncertainty",
          zero_cov[0].verdict == "no_instance"
          and uncertain_cov[0].unresolved_instances > 0
          and mixed.verdict == "cannot_obtain_declarable"
          and "absence is not established" in mixed.detail)

#: The (schema, statistic) pairs `relations_null.ARMS` actually reports. The
#: guard in §5 must pass every one of them: a tightening that disqualifies the
#: results the file already carries is not a tightening.
RECORDED_PAIRS = (
    ("internal rhyme", "count"),
    ("internal rhyme", "local_fraction@0"),
    ("perfect rhyme", "count"),
    ("perfect rhyme", "local_fraction@2"),
    ("Kalevala alliteration (weak)", "line_fraction"),
)


def forced_gap_sections():
    """M-46: distinguish one endpoint span per line from overlapping spans."""
    from quality.phonology import get as get_phonology
    phon = get_phonology("eng")
    schema = R.REGISTRY["semirhyme"]
    lines = _drawn_semirhyme_pair()
    stream = R.build_stream(lines, phon, declaration={"language": "eng"})
    measured, refusal = N._measure(stream, schema,
                                   [N.STATISTICS["local_fraction@0"]])
    check("M-46 endpoint-token pairs have an observed same-line fraction of zero",
          refusal is None and measured == [0.0], str((measured, refusal)))
    check("M-46 the endpoint span rule proves that statistic constant",
          N.forced_gap(schema) == (1, None)
          and bool(N.statistic_degeneracy(schema, "local_fraction@0")))
    results, _ = N.sweep(lines, phon, "eng", n=1, budget=None,
                         schemas={schema.name: schema})
    ran = {r.statistic for r in results if not isinstance(r, R.Refusal)}
    check("M-46 the sweep omits the dead statistic and retains live questions",
          "local_fraction@0" not in ran
          and {"count", "local_fraction@2"} <= ran, str(sorted(ran)))

    # The original proposed table row is false at the actual enumeration
    # boundary: mosaic rhyme can accept two different spans on one line.
    # 2026-10-30: was "door the door". Since M-322 `door` carries rhotic,
    # non-rhotic and FORCE readings read independently per occurrence, so
    # the pair is undecided (2x2 readings) rather than a true instance; the
    # claim is about the span boundary, so a word with one reading carries it.
    # 2026-10-31 (M-311 F1, R2's ruling): the registered mosaic now forbids
    # an overhang (equal syllables from the line end) and declares
    # `different_lines`, so two of its members on one line would be ONE span
    # and it no longer carries this claim. The claim is about the RULE SHAPE
    # -- `both_line_final` with members that differ in extent -- so the shape
    # mosaic was declared with until today carries it, built here.
    # THE LINE IS BUILT FROM DRAWN WORDS (the owner's ruling of 1 Dec 2026:
    # no typed lines; it was a typed line of this shape): a drawn word of
    # one syllable and one reading, a second drawn word, and the first again.
    twice, between = _word_twice()
    overlap = R.build_stream(["%s %s %s" % (twice, between, twice)], phon,
                             declaration={"language": "eng"})
    mosaic = replace(
        R.REGISTRY["mosaic rhyme"],
        spans=(R.SpanRule("line_final_token", "last_stressed", 1, "to_word_end"),
               R.SpanRule("free_run", "searched", 1, (2, 5), cross_word=True)),
        channels=(R.ChannelRule("nucleus", R.AGREE, "each"),
                  R.ChannelRule("coda", R.AGREE, "each")),
        placement=(R.Placement("both_line_final"),), unmatched="exclude")
    found = R.realise(mosaic, overlap)
    check("M-46 a both_line_final judge with unequal members admits "
          "overlapping line-final spans",
          not isinstance(found, R.Refusal)
          and any(i.verdict is True and i.a.idx != i.b.idx
                  and i.a.tail() == i.b.tail() for i in found))
    check("M-46 multiword schemas keep their same-line statistic",
          all(N.forced_gap(s) == (0, None)
              and N.statistic_degeneracy(s, "local_fraction@0") is None
              for s in (mosaic, R.REGISTRY["compound / phrasal rhyme"])))
    check("M-46 the ruled mosaic's gap is its declared different_lines, "
          "read by forced_gap, not inferred from both_line_final",
          N.forced_gap(R.REGISTRY["mosaic rhyme"]) == (1, None)
          and any(p.kind == "different_lines"
                  for p in R.REGISTRY["mosaic rhyme"].placement))

    # Even one endpoint TOKEN can yield several spans when the rule searches,
    # or when the two members use different deterministic anchors.
    for name, spans in (
        ("searched", (R.SpanRule("line_final_token", "searched", 1, (1, 3)),) * 2),
        ("asymmetric", (R.END_WORD, R.END_LAST)),
    ):
        candidate = replace(schema, spans=spans, channels=(), identity=(),
                            unmatched="exclude")
        poly = R.build_stream([_drawn_two_syllable_word()], phon,
                              declaration={"language": "eng"})
        instances = R.realise(candidate, poly)
        check(f"M-46 {name} endpoint spans can share a line and remain eligible",
              N.forced_gap(candidate) == (0, None)
              and not isinstance(instances, R.Refusal)
              and any(i.verdict is True for i in instances))


def relations_sections():
    from quality.phonology import get as get_phonology
    phon = get_phonology("eng")
    toks = [R.tokenise(l) for l in FAR]
    stream = N._stream_of(toks, phon, "eng")

    print("\n5. THE CENSUS — a partition, and it must not disqualify the arms")
    cov = N.coverage()
    names = [c.schema for c in cov]
    check("every declared schema is classified exactly once",
          len(names) == len(set(names)) == len(R.REGISTRY),
          "%d schemas declared, %d classified, %d verdicts"
          % (len(R.REGISTRY), len(names), len(set(c.verdict for c in cov))))
    check("the six verdicts partition the registry",
          sum(sum(1 for c in cov if c.verdict == v) for v in N.VERDICTS)
          == len(cov))
    bad = [(s, st) for s, st in RECORDED_PAIRS
           if N.statistic_degeneracy(R.REGISTRY[s], st)]
    check("no recorded ARM pair is dropped as constant-by-construction",
          not bad, "would have deleted: %s" % (bad,))
    # THE CONSTANT CASES ARE MEASURED, NOT ARGUED. `_GAP_FORCED` is a claim
    # about `Placement._raw`, so the claim is checked against `_raw` running on
    # a real stream rather than against a reading of it.
    kal = R.REGISTRY["Kalevala alliteration (weak)"]
    v, _ref = N._measure(stream, kal, [N.STATISTICS["local_fraction@0"]],
                         keep=("true", "none"))
    check("a `same_line` schema really does sit at local_fraction@0 == 1.0",
          v is not None and v[0] == 1.0, "measured %s" % (v,))
    per = R.REGISTRY["perfect rhyme"]
    v2, _r2 = N._measure(stream, per, [N.STATISTICS["local_fraction@0"]],
                         keep=("true", "none"))
    check("a `different_lines` schema really does sit at "
          "local_fraction@0 == 0.0",
          v2 is not None and v2[0] == 0.0, "measured %s" % (v2,))
    check("`line_fraction` is refused on a plain pair figure "
          "(it is `count` rescaled, not a second statistic)",
          bool(N.statistic_degeneracy(per, "line_fraction")))

    print("\n6. THE DERIVATION IS NOT THE AUTHORITY (doctrine 68)")
    menu = N.null_menu(per, "count")
    check("null_menu DERIVES line_final_permutation to be an identity map "
          "for `perfect rhyme · count`",
          "line_final_permutation" not in menu, "derived menu %s" % (menu,))
    # ...and the recorded table measured 89.5% of replicates differing on it
    # (unmeasurable now, #656; OFF_MENU_MOVERS carries the live counterexamples),
    # so a sweep that trusted the derivation could drop a real arm.
    _res, _cen = N.sweep(FAR, phon, "eng", n=1, budget=None,
                         schemas={"perfect rhyme": per})
    ran = {(r.statistic, r.null) for r in _res if not isinstance(r, R.Refusal)}
    check("the SWEEP runs it anyway", ("count", "line_final_permutation")
          in ran, "sweep ran %s" % (sorted(ran),))
    check("null_menu reproduces the recorded identity-map row: "
          "line_permutation does not move `internal rhyme · count`",
          "line_permutation" not in
          N.null_menu(R.REGISTRY["internal rhyme"], "count"))
    check("null_menu reproduces the recorded identity-map rows: only "
          "global_redeal moves Kalevala `line_fraction`",
          N.null_menu(kal, "line_fraction") == ("global_redeal",),
          "derived %s; the table records 0%% differing under "
          "within_line_shuffle AND line_permutation"
          % (N.null_menu(kal, "line_fraction"),))

    print("\n7. THE SECOND RUNNER AGREES WITH THE FIRST")
    one = N.run_many(FAR, phon, "perfect rhyme", ["count"],
                     null="global_redeal", n=6, language="eng")[0]
    swept, _c = N.sweep(FAR, phon, "eng", n=6, budget=None,
                        schemas={"perfect rhyme": per})
    mine = [r for r in swept if not isinstance(r, R.Refusal)
            and r.statistic == "count" and r.null == "global_redeal"]
    check("sweep and run_many return the same observation",
          len(mine) == 1 and mine[0].observed == one.observed,
          "run_many %s  sweep %s"
          % (one.observed, mine[0].observed if mine else None))
    check("sweep and run_many draw the SAME replicates (doctrine 66)",
          bool(mine) and mine[0].values == one.values,
          "run_many %s\n          sweep    %s"
          % (one.values, mine[0].values if mine else None))
    a_all, _ = N._measure(stream, per, [N.STATISTICS["count"],
                                        N.STATISTICS["local_fraction@2"]],
                          keep="all")
    a_cheap, _ = N._measure(stream, per, [N.STATISTICS["count"],
                                          N.STATISTICS["local_fraction@2"]],
                            keep=("true", "none"))
    check("`keep` is not a coordinate of any statistic here",
          a_all == a_cheap, "keep='all' %s  keep=('true','none') %s"
          % (a_all, a_cheap))

    print("\n8. NEVER_PROVIDED, and the planted floor (doctrines 44, 31/76)")
    # A stream declaring everything a caller CAN declare. If one of these
    # capabilities ever becomes reachable, this fails and the table in
    # relations_null.py has to be corrected rather than quietly outlived.
    rich = R.build_stream(FAR, phon, declaration={
        "language": "eng",
        "resources": ("lexicon", "sense", "morphology", "token", "lexeme")})
    R.search_caesura(rich)
    R.mark_refrain_tail(rich)
    # AND EVERY ALT SURFACE, which this check did not declare until 2026-08-13
    # and which quietly defeated it. `poet` sat in NEVER_PROVIDED while being
    # reachable the moment a caller declared an alt surface -- and this "stream
    # declaring everything a caller CAN declare" declared no `alt` at all, so
    # the one capability the table was wrong about was the one the tripwire
    # could not see. A maximally-declared stream that is not maximally declared
    # is a check that cannot fail (doctrine 48), and it failed to fail on the
    # exact row it existed to guard.
    rich.alt.update({s: rich for s in R.ALT_SURFACES})
    still = [c for c in N.NEVER_PROVIDED if rich.provides(c)]
    check("no capability in NEVER_PROVIDED is reachable from a maximally "
          "declared stream", not still, "now provided: %s" % (still,))
    # ...OR IS A RETIRED ENTRY, which is the third state this check did not
    # have (2026-08-23). `frequency` stopped being asked for when
    # `trite rhyme` was re-founded on `ClassEqual(resource="trite")` (and the
    # schema itself came out 2026-11-22, owner's ruling), and it
    # is still never provided, so its row here is CORRECT while the schema
    # that wanted it has moved on. `relations.RETIRED_UNPROVIDABLE` is where
    # that argument now lives, whole; without this arm the check reports a
    # right table as a wrong one.
    _asked = {c for s in R.REGISTRY.values() for c in s.capabilities()}
    _retired = {e.capability for e in R.RETIRED_UNPROVIDABLE}
    _orphan = sorted(c for c in N.NEVER_PROVIDED
                     if c not in _asked and c not in _retired)
    check("every NEVER_PROVIDED capability is asked for by a schema, or is a "
          "RETIRED entry whose argument is kept in "
          "relations.RETIRED_UNPROVIDABLE",
          not _orphan,
          f"orphans: {_orphan}; retired and correctly still listed: "
          f"{sorted(_retired & set(N.NEVER_PROVIDED))}")
    check("...and every RETIRED capability is one no schema asks for — the "
          "retirement's own claim, checked here as well as in relations.py, "
          "because a row nobody re-measures is how this drifted",
          not (_retired & _asked),
          f"retired {sorted(_retired)}; still asked for "
          f"{sorted(_retired & _asked)}")

    planted, refusal = N.plant_locality(FAR, phon, per, "eng")
    check("the planted text is a PERMUTATION of the same lines, so it is "
          "inside the line_permutation null's own support",
          refusal is None and planted is not None
          and sorted(map(tuple, planted)) == sorted(map(tuple, toks)))
    obs, _ = N._measure(stream, per, [N.STATISTICS["local_fraction@2"]],
                        keep=("true", "none"))
    floor = N.sensitivity(FAR, phon, per, "local_fraction@2", "eng")
    check("the planted floor MOVES the locality statistic (doctrine 76)",
          not isinstance(floor, R.Refusal) and floor is not None
          and obs is not None and floor > obs[0],
          "observed %s  planted %s — a null on a statistic that cannot move "
          "is not a negative result" % (obs[0] if obs else None, floor))


if __name__ == "__main__":
    sys.exit(main())
