#!/usr/bin/env python3
"""The family size is a MEASUREMENT, and it was being read off the wrong set.

WHY THIS FILE EXISTS

`b1d7f64` shipped two changes to the rhyme band -- tail alignment in
`channel_agreement`, and `theta_coda` 0.60 -> 0.80 -- both held out on the
band's own false-positive rate and on the sonnet violation rate. Neither was
ever run against the time layer, and together they broke every assertion in
`quality/test_fwer.py`. The diagnosis was that the comparison family had become
a FUNCTION of the band while the correction treated it as a constant. This file
is the measurement that settles it, and the runner that re-measures the two
constants after any future change to the band, so neither is ever again a
number somebody remembers (doctrine 58).

WHAT IT MEASURES

  --grid        the 2x2: {head, tail} alignment x theta_coda {0.60, 0.80},
                each at family={scored, candidate}. Alignment is monkeypatched
                in-process and theta_coda is a Declaration field, so this needs
                no shadow tree and no disk. Run at a DECLARED scalar nucleus
                and scalar coda (`GRID_NUCLEUS`, 2026-09-24).
  --calibrate   the distribution of the null band-pass rate and of the
                attainable-p / cut ratio over 30 real sonnets, which is where
                `max_null_band_pass` comes from. `--nucleus=scalar` measures
                it at the grid's declared nucleus (`SCALAR_NUCLEUS_GUARD`).
  --fixtures    the two fixtures, `REAL` and `SATURATED`, as drawn at this
                run's seed (`LYRIC_DRAW_SEED`), and the seed to replay them.

THE FINDING, in one line: `m` was measured, but from the pairs that SURVIVED
the band rather than from the comparisons that were MADE, so tightening the
band shrank m, which loosened `1-(1-alpha)^(1/m)`, which raised the corrected
false-event rate ~3x in BOTH alignments.

WHAT THIS FILE DOES NOT ANSWER, and where that answer lives.

This runner measures the family. It does not measure whether an event is
ATTAINABLE once the family is honest, and the `min_p / loosest_cut` ratio it
prints below is an UPPER BOUND on attainability rather than an estimate of it:
`loosest_cut` is the cut at the item's SMALLEST family, a position at the edge
of the item where the best pair almost never sits. Read alone it says the
instrument is 1.7-1.8x off. Against the family a typical position actually has
the gap is 13.4x (2026-12-11; 9.4x when this was written), and 0.0% of
positions are small enough to fire at all.
`quality/time_attainable.py` measures that, and the six levers, and finds none
of them is a route.
"""

import functools
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

import lyric_harness as LH                                     # noqa: E402
from quality import corpus_lines as CL                         # noqa: E402
from lyric_harness import (Declaration, Lexicon,               # noqa: E402
                           cluster_sim, vowel_sim)
from quality.time_layer import (TimeDeclaration,               # noqa: E402
                                _candidate_pairs, _pvalue, _raw_score,
                                grid_index, null_scores, rhyme_events,
                                syllable_stream)

LEX = Lexicon()

# ---------------------------------------------------------------------------
# THE TWO FIXTURES ARE DRAWN, NOT TYPED (the owner's rule of 2026-12-01: no
# typed English in tests or measuring tools; `quality/corpus_lines.py`). Until
# 2026-12-11 both were typed quatrains. Both are now built at import from the
# public-domain song collection at the run's seed (`LYRIC_DRAW_SEED`, else
# `corpus_lines.DEFAULT_SEED`), and each is re-checked against its rule by a
# PREMISE that raises rather than measure an input that is not what its name
# says. A miss is never fixed by choosing a seed. `python3
# quality/fwer_family.py --fixtures` prints both with the seed to replay.
# ---------------------------------------------------------------------------

#: The word count of each REAL line: the typed quatrain's lines held 10-11
#: words, so the drawn item keeps its length and with it the slot and family
#: counts the tables compare against sonnets.
REAL_WORDS = "10-11"
REAL_TAG = "fwer_family/REAL"


@functools.lru_cache(maxsize=None)
def _key(word):
    """A word's perfect-rhyme key (`CL.end_key`), or None."""
    return CL.end_key(word, "rhyme")


def _judged(word):
    """True when the key can say whether `word` rhymes: it has a key, or its
    reading stresses no vowel, which rhymes with nothing. A word
    with a stressed vowel and no key (a stress after the primary one, or
    readings that dispute the stress: `CL.end_key`) cannot be judged."""
    return (_key(word) is not None
            or not any(p[-1] in "12" for p in CL.cmudict()[word]))


def _keyed_pairs(tokens):
    """-> every pair (i, j) of positions in `tokens` whose words share a key.
    A repeated keyed word is a pair too."""
    keyed = [(i, _key(w)) for i, w in enumerate(tokens)]
    keyed = [(i, k) for i, k in keyed if k is not None]
    return [(i, j) for n, (i, a) in enumerate(keyed)
            for j, b in keyed[n + 1:] if a == b]


#: Plain letters, every word read by the dictionary. The word count is the
#: count of `CL.words_of`, the words the key judges (a hyphen parts two), not
#: `filter_from`'s count of space-separated words.
_REAL_LINE = CL.filter_from(letters=True, is_readable=True)
_REAL_LO, _REAL_HI = (int(x) for x in REAL_WORDS.split("-"))


@functools.lru_cache(maxsize=None)
def _plain(line):
    ws = CL.words_of(line)
    return (_REAL_LO <= len(ws) <= _REAL_HI and _REAL_LINE(line)
            and all(_judged(w) for w in ws))


@functools.lru_cache(maxsize=None)
def _keys_of(line):
    """-> the key of each word of the line, None for a word with none."""
    return tuple(_key(w) for w in CL.words_of(line))


#: A CONTENT word is one THE ENGINE'S OWN READER gives a stressed syllable in
#: that line (`time_layer.syllable_stream`, the stream the layer scores). The
#: reason is read, not listed: the time layer starts every span on a stressed
#: syllable, so a word read unstressed (one of the two planted words of the
#: first draw under the earlier tagger rule, 2026-12-11, default seed) never
#: starts a span and its rhyme is never scored. No part-of-speech tag is
#: needed beside it: what makes a pair scorable is the stress, and a tag
#: would only add a second reason that the stream already answers.
@functools.lru_cache(maxsize=None)
def _stressed_tokens(line):
    """-> one bool per word of `CL.words_of(line)`, True where the engine
    reads that word with a stressed syllable, or None when the engine's words
    do not split into the same words (a word is read whole: a hyphen joins two
    `CL` words in one engine word, and both take its stress)."""
    flags, toks = [], []
    words = {}
    for syl in syllable_stream(LEX, [line]):
        w = words.setdefault(syl["widx"], [syl["word"], False])
        w[1] = w[1] or syl["stress"] in (1, 2)
    for _i, (word, stressed) in sorted(words.items()):
        parts = CL.words_of(word)
        toks += parts
        flags += [stressed] * len(parts)
    return tuple(flags) if toks == CL.words_of(line) else None


def _content(line):
    """-> the positions in `CL.words_of(line)` that are content words."""
    flags = _stressed_tokens(line)
    return set() if flags is None else {i for i, f in enumerate(flags) if f}


def _one_internal_rhyme(line):
    """True when the line holds exactly one keyed pair, of two different
    content words with different onsets (a perfect rhyme, not a repeat or
    an identical rhyme)."""
    if not _plain(line):
        return False
    ws = CL.words_of(line)
    pairs = _keyed_pairs(ws)
    if len(pairs) != 1:
        return False
    i, j = pairs[0]
    return (ws[i] != ws[j] and CL.onset(ws[i]) != CL.onset(ws[j])
            and {i, j} <= _content(line))


def _real_premise(lines):
    """Raise unless `lines` meet REAL's rule, re-counted over every word of
    the four lines, never trusting the filters that drew them."""
    def miss(why):
        raise AssertionError(f"PREMISE: REAL {why}; {CL.said()}: {lines!r}")
    if len(lines) != 4:
        miss(f"holds {len(lines)} lines, not 4")
    for line in lines:
        ws = CL.words_of(line)
        if not _REAL_LO <= len(ws) <= _REAL_HI:
            miss(f"line of {len(ws)} words, outside {REAL_WORDS}")
        bad = [w for w in ws if w not in CL.cmudict() or not _judged(w)]
        if bad:
            miss(f"word(s) the rhyme key cannot judge: {bad}")
    tokens = [(n, k, w) for n, line in enumerate(lines)
              for k, w in enumerate(CL.words_of(line))]
    pairs = _keyed_pairs([w for _, _, w in tokens])
    if len(pairs) != 1:
        miss(f"holds {len(pairs)} pairs of words sharing a perfect-rhyme "
             f"key, not exactly 1: "
             f"{[(tokens[i][2], tokens[j][2]) for i, j in pairs]}")
    (la, ka, a), (lb, kb, b) = (tokens[i] for i in pairs[0])
    if la != lb:
        miss(f"rhyme {a}/{b} spans lines {la + 1} and {lb + 1}, not one line")
    if a == b or CL.onset(a) == CL.onset(b):
        miss(f"pair {a}/{b} is a repeat or an identical rhyme, not a "
             f"perfect one")
    if not {ka, kb} <= _content(lines[la]):
        miss(f"pair {a}/{b} is not two words the engine reads stressed")
    return la, a, b


def _draw_real():
    """REAL's draw: the rhyming line, then three lines one at a time, each
    from lines that hold no keyed pair and no key the item already holds."""
    lines = [CL.lines(1, REAL_TAG + "/rhyme_line",
                      where=_one_internal_rhyme)[0]]
    for k in (1, 2, 3):
        held = {_key(w) for line in lines for w in CL.words_of(line)}
        held.discard(None)

        def unrelated(line, held=held):
            if line in lines or not _plain(line):
                return False
            keys = _keys_of(line)
            return (len(set(keys) - {None}) == len(keys) - keys.count(None)
                    and not held & set(keys))
        lines.append(CL.lines(1, f"{REAL_TAG}/plain_{k}",
                              where=unrelated)[0])
    return lines


#: REAL -- ONE PLANTED INTERNAL RHYME AMONG OTHERWISE UNRELATED WORDS, DRAWN.
#: THE RULE. Four sung lines of the collection, each of `REAL_WORDS` words of
#: plain letters that the pronouncing dictionary reads, such that over ALL
#: word tokens of the four lines EXACTLY ONE pair shares a perfect-rhyme key
#: (`CL.end_key(word, "rhyme")`), and that pair
#:   * sits INSIDE ONE LINE: an internal rhyme, as FWER_PREREGISTRATION P3
#:     registered it ("a constructed line with a planted internal rhyme")
#:     and as `test_fwer.py` section 4 tests it. The line's last word may be
#:     one of the two, as in the typed fixture this replaced;
#:   * is two DIFFERENT words with different onsets (`CL.onset`): a perfect
#:     rhyme, not a repeated word or an identical rhyme;
#:   * is two CONTENT words (`_content`: words the engine's reader gives a
#:     stressed syllable in that line): a word read unstressed starts no
#:     span, so its rhyme is never scored.
#: No other pair: no second rhyme, no keyed word repeated, no end rhyme. Every
#: word with a stressed vowel must have a key, so the count covers every word
#: that could rhyme; a near rhyme is not a pair. (The typed fixture's own
#: planted pair was a near rhyme, NOT a perfect pair by this key, and it held
#: a second, line-final perfect pair besides.) The rhyming line is drawn first
#: and leads the item, as in the typed fixture.
#: WHAT THE RULE CANNOT SEE: the key reads a word's END. The time layer
#: compares syllable spans, so a syllable inside a word that rhymes with
#: another word is a pair to it and not to this rule (the first draw, at the
#: default seed, held two such pairs beside the planted one).
REAL = _draw_real()
#: The planted pair, as the PREMISE re-counted it: (line index, word, word).
#: Read only to REPORT whether the layer's events include it; the layer's
#: answer is never a premise.
REAL_PAIR = _real_premise(REAL)


#: SATURATED's SHAPE, declared: 19 content words over 4 lines, the density of
#: the typed fixture this replaced. The lines themselves are drawn.
SAT_LINES = 4
SAT_CONTENT = 19
SAT_TAG = "fwer_family/SATURATED"
#: A source line for SATURATED: plain letters (no hyphen, so the engine's
#: words and `CL`'s are the same words), every word read by the dictionary.
_SAT_LINE = CL.filter_from(plain=True, is_readable=True)


@functools.lru_cache(maxsize=1)
def _class_index():
    """-> {perfect-rhyme key: (sorted different end words, files)}: the last
    word of every sung line of the collection that the dictionary reads and
    keys, by its class."""
    words, files = {}, {}
    for name, kept in CL.collection():
        for line in kept:
            ws = CL.words_of(line)
            if not ws or ws[-1] not in CL.cmudict():
                continue
            k = _key(ws[-1])
            if k is not None:
                words.setdefault(k, set()).add(ws[-1])
                files.setdefault(k, set()).add(name)
    return {k: (tuple(sorted(words[k])), len(files[k])) for k in words}


def _sat_counts():
    """-> the content count each SATURATED line must hold: `SAT_CONTENT`
    spread over `SAT_LINES` as evenly as it goes (19 over 4: one line of 4,
    three of 5), in a seeded order."""
    lo, extra = divmod(SAT_CONTENT, SAT_LINES)
    counts = [lo + 1] * extra + [lo] * (SAT_LINES - extra)
    random.Random(f"{CL.seed()}/{SAT_TAG}/counts").shuffle(counts)
    return counts


def _sat_source_lines(counts):
    """-> one drawn sung line per count, holding exactly that many content
    words (`_content`), each from a different file. The walk visits EVERY
    file's every line, in rounds over the files in a seeded order and each
    file's lines in a seeded order (a file first, then a line, as `CL.draw`
    does), so it fails only when no line of the collection meets a count."""
    rng = random.Random(f"{CL.seed()}/{SAT_TAG}/lines")
    files = [(name, rng.sample(kept, len(kept)))
             for name, kept in CL.collection()]
    rng.shuffle(files)
    out, used = [], set()
    for need in counts:
        found = None
        for r in range(max(len(kept) for _, kept in files)):
            for name, kept in files:
                if r >= len(kept) or name in used:
                    continue
                line = kept[r]
                if (_SAT_LINE(line) and _stressed_tokens(line) is not None
                        and len(_content(line)) == need):
                    found = (name, line)
                    break
            if found:
                break
        if found is None:
            raise AssertionError(
                f"PREMISE: SATURATED: no sung line of the collection holds "
                f"{need} content words; {CL.said()}")
        used.add(found[0])
        out.append(found[1])
    return out


def _saturated_premise(lines, sources, cls):
    """Raise unless `lines` are `sources` with every content word replaced by
    a different word of the class `cls`, and every word the engine reads
    stressed in them is from that class -- re-read from the lines
    themselves, not from the draw."""
    def miss(why):
        raise AssertionError(
            f"PREMISE: SATURATED {why}; {CL.said()}: {lines!r}")
    if len(lines) != SAT_LINES or len(sources) != SAT_LINES:
        miss(f"holds {len(lines)} lines from {len(sources)}, not {SAT_LINES}")
    slots = []
    for line, src in zip(lines, sources):
        ws, orig, content = CL.words_of(line), CL.words_of(src), _content(src)
        if len(ws) != len(orig):
            miss(f"line of {len(ws)} words from a source of {len(orig)}")
        for i, (w, o) in enumerate(zip(ws, orig)):
            if i in content:
                slots.append(w)
            elif w != o:
                miss(f"function word {o!r} of the source became {w!r}")
        flags = _stressed_tokens(line)
        if flags is None:
            miss(f"the engine's words do not split as the line's: {line!r}")
        loud = [w for w, f in zip(ws, flags) if f]
        if any(_key(w) != cls for w in loud):
            miss(f"a word read stressed is outside the class: "
                 f"{[w for w in loud if _key(w) != cls]}")
    if len(slots) != SAT_CONTENT or len(set(slots)) != SAT_CONTENT:
        miss(f"holds {len(set(slots))} different content words in "
             f"{len(slots)} slots, not {SAT_CONTENT}")
    if any(_key(w) != cls for w in slots):
        miss("a content slot holds a word outside the class")


def _generate_saturated():
    """SATURATED's draw: a class, its words, the source lines, then each
    source's content words replaced by the class's words."""
    index = _class_index()
    eligible = {k for k, (ws, f) in index.items()
                if len(ws) >= SAT_CONTENT and f >= CL.MIN_FILES}
    cls = _key(CL.draw_words(1, SAT_TAG + "/class",
                             where=lambda w: _key(w) in eligible)[0]["word"])
    rng = random.Random(f"{CL.seed()}/{SAT_TAG}/words")
    words = iter(rng.sample(index[cls][0], SAT_CONTENT))
    sources = _sat_source_lines(_sat_counts())
    lines = []
    for src in sources:
        content = _content(src)
        lines.append(" ".join(next(words) if i in content else w
                              for i, w in enumerate(CL.words_of(src))))
    _saturated_premise(lines, sources, cls)
    return lines, sources


#: SATURATED -- EVERY CONTENT WORD FROM ONE RHYME CLASS: doctrine 28's
#: degenerate inventory, GENERATED from drawn words in drawn lines.
#: THE RULE.
#:   * THE CLASS. One perfect-rhyme class (`CL.end_key(word, "rhyme")`) is
#:     drawn: a word drawn among the last words of sung lines
#:     (`CL.draw_words`) whose class holds at least `SAT_CONTENT` (19)
#:     different end words and whose end words span at least `CL.MIN_FILES`
#:     files, corpus_lines' own floor against drawing from a handful of poets.
#:   * ITS WORDS. `SAT_CONTENT` of the class's different end words, by a
#:     SEEDED SAMPLE of the whole list (`random.Random` keyed on `CL.seed()`
#:     and the tag, as `CL`'s draws are).
#:   * THE LINES. `SAT_LINES` sung lines of plain letters that the dictionary
#:     reads, from different files, holding between them `SAT_CONTENT`
#:     content words (`_content`: words the engine reads stressed), spread as
#:     evenly as it goes (`_sat_counts`). Each keeps its own function words;
#:     its content words are replaced, in order, by the class sample.
#:   * Every word the engine reads stressed in the result is from the class.
#: THE PREMISES ARE THE RULE ITSELF, and neither draw can fail while they
#: hold. A class with 19 different end words always yields 19 by a sample
#: (until 2026-12-11 the words came from `CL.draw_words`, which draws a file
#: first within a fixed budget of tries; EH N at `LYRIC_DRAW_SEED=3`, 21 words
#: one of them in 377 of its 488 files, ran out of tries). And the line walk
#: visits every line of the collection, so it fails only if no sung line
#: holds 4, or 5, content words. MEASURED over 61 seeds, 20261201 and 0-59:
#: 0 fail.
#: STRICTER THAN THE TYPED FIXTURE, whose content words spanned eight
#: perfect-rhyme classes (near rhymes of one another): here all 19 share one
#: key, so the item is degenerate by the key's own reading.
SATURATED, SATURATED_SOURCES = _generate_saturated()


def print_fixtures():
    print(f"\nFIXTURES, drawn at {CL.said()}")
    for name, lines in (("REAL", REAL), ("SATURATED", SATURATED)):
        print(f"  {name}:")
        for line in lines:
            print(f"    {line}")
    print("  SATURATED's source lines (their function words are kept):")
    for line in SATURATED_SOURCES:
        print(f"    {line}")

TAIL_ALIGNED = LH.channel_agreement

#: THE NUCLEUS SHAPE THE HEAD-VS-TAIL CONTRAST IS RUN AT, DECLARED
#: (2026-09-24). `head_agreement` below replicates the pre-b1d7f64 comparator,
#: whose nucleus predicate is the scalar `min(vowel_sim)`, and it refuses any
#: other shape. Since the N-relation model (#375) the shipped default is
#: `nucleus_agreement="licensed"`, so the 2x2 no longer runs at the default:
#: it runs at a DECLARED `scalar` nucleus and says so, the path the refusal
#: itself names. Porting the licensed shape into `head_agreement` was the
#: other option and was not taken -- the contrast exists to isolate ALIGNMENT,
#: and a port would be a second comparator to keep in step with the first.
GRID_NUCLEUS = "scalar"

#: Doctrine 28's guard AT THAT BAND. `TimeDeclaration.max_null_band_pass` is
#: a coordinate of the band (doctrine 58) and ships calibrated at the licensed
#: nucleus (0.0252); under a scalar nucleus the null passes far more pairs and
#: that guard refuses every item, which would read as a family-size result.
#: MEASURED 2026-09-24 on this tree by the unchanged rule --
#: `python3 quality/fwer_family.py --calibrate --nucleus=scalar`: 2 x max over
#: the first 30 sonnets = 2 x 0.0395 (min 0.0126), tail alignment, theta_coda
#: 0.80, theta 0.80, window 32. It reproduces the 2026-09-22 N-relation
#: scalar figure recorded in `time_layer.py` (0.0790) exactly.
SCALAR_NUCLEUS_GUARD = 0.0790


def head_agreement(anc_a, anc_b, decl):
    """The pre-`b1d7f64` flush-LEFT comparator, reachable ONLY from here.

    It is wrong -- rhyme aligns flush right (doctrine 95) -- and it is kept so
    the 2x2 can separate the alignment's contribution from `theta_coda`'s. The
    answer is that the alignment contributes nothing to the false-event blowup
    and everything to the degenerate-item guard falling silent.

    IT REPLICATES ONE COORDINATE AND ONLY ONE. `channel_agreement` grew a
    `nucleus_agreement` shape after this was written; under any value but
    "scalar" this function would differ from the shipped comparator in TWO
    coordinates at once and the 2x2 would attribute the wrong cause. It refuses
    rather than quietly comparing two different things.
    """
    if getattr(decl, "nucleus_agreement", "scalar") != "scalar":
        raise ValueError(
            f"head_agreement replicates the pre-b1d7f64 comparator, whose "
            f"nucleus predicate is the scalar min(vowel_sim). This "
            f"declaration says nucleus_agreement="
            f"{decl.nucleus_agreement!r}, so a head-vs-tail contrast run "
            f"through it would be confounded with the nucleus shape. Port the "
            f"shape here deliberately, or run the grid at nucleus_agreement="
            f"'scalar' and say so.")
    n = min(len(anc_a), len(anc_b))
    if not n:
        return False, False
    nuc = min(vowel_sim(anc_a[i]["nucleus"], anc_b[i]["nucleus"])
              for i in range(n))
    codas = []
    for i in range(n):
        ca, cb = anc_a[i]["coda"], anc_b[i]["coda"]
        codas.append(1.0 if (not ca and not cb) else cluster_sim(ca, cb))
    return nuc >= decl.theta_nucleus, min(codas) >= decl.theta_coda


def probe(lines, decl, tdecl):
    """Everything the correction uses and everything it should have used."""
    st = syllable_stream(LEX, lines)
    gi = grid_index(st, tdecl.grid_unit)
    slots = [i for i in range(len(st))
             if gi[i] is not None and not st[i]["line_final"]]
    pairs = _candidate_pairs(st, tdecl)
    null, n_valid = null_scores(st, pairs, decl, tdecl, None)

    fam_c, fam_s, ps = {}, {}, []
    uncorrected = set()
    best = 0.0
    for k, (sa, sb) in enumerate(pairs):
        span = list(range(*sa)) + list(range(*sb))
        for pos in span:
            fam_c.setdefault(pos, []).append(k)
        v = _raw_score(st, sa, sb, decl, None)
        if v is None:
            continue
        for pos in span:
            fam_s.setdefault(pos, []).append(k)
        ps.append(_pvalue(v, null, n_valid))
        best = max(best, v)
        if v >= tdecl.theta:
            uncorrected.update(span)

    def med(d):
        xs = sorted(len(v) for v in d.values())
        return xs[len(xs) // 2] if xs else 0

    m_cand, m_scored = med(fam_c), med(fam_s)
    # r: the per-pair false-positive rate at the declared theta, over ALL valid
    # chance draws. This is doctrine 22's currency -- a threshold stated as a
    # rate -- and it is the only quantity in the uncorrected saturation that
    # the band moves.
    r = sum(1 for v in null if v >= tdecl.theta) / n_valid if n_valid else 0.0
    det = {}
    ev = rhyme_events(LEX, st, decl, tdecl, None, det)
    return dict(
        n_slots=len(slots), n_pairs=len(pairs), n_scored=len(ps),
        band_pass=len(null) / n_valid if n_valid else 0.0,
        r=r, m_cand=m_cand, m_scored=m_scored,
        sat_none=len([i for i in slots if i in uncorrected]) / max(1, len(slots)),
        sat_corr=len([i for i in slots if i in ev]) / max(1, len(slots)),
        predicted_none=1 - (1 - r) ** m_cand if m_cand else 0.0,
        min_p=min(ps) if ps else 1.0,
        loosest_cut=det.get("loosest_cut", 1.0),
        refused=("refused" in det), cannot_tell=("cannot_tell" in det))


def scrambled_sonnets(n, seed=7):
    """Word-scramble: vocabulary and phonology preserved, structure destroyed.
    The registered H0 for the false-event rate."""
    from quality.corpus import load_sonnets
    son = [l for _, l in sorted(load_sonnets().items())]
    rng = random.Random(seed)
    out = []
    for i in range(n):
        words = [w for l in son[i] for w in l.split()]
        rng.shuffle(words)
        k = len(words) // 14
        out.append([" ".join(words[j * k:(j + 1) * k]) for j in range(14)])
    return out


def quantile(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def run_grid(n_scram=6):
    tdecl_base = dict(theta=0.80, window=32)
    scram = scrambled_sonnets(n_scram)
    print(f"\nTHE 2x2, plus the family coordinate. alpha=0.05, "
          f"{n_scram} word-scrambled sonnets as H0.")
    print(f"DECLARED: nucleus_agreement={GRID_NUCLEUS!r} (head_agreement "
          f"replicates only that shape; the shipped default is "
          f"{Declaration().nucleus_agreement!r}), coda_agreement='scalar', "
          f"guard max_null_band_pass={SCALAR_NUCLEUS_GUARD}.\n")
    print(f"{'family':10} {'align':5} {'th_coda':>7} | {'H0 rate':>8} "
          f"{'H0 mute':>7} | {'sat_none':>8} {'pred':>6} | {'m':>4} "
          f"{'cut':>9} | {'deg bp':>7} {'deg ref':>7} {'REAL':>6}")
    print("-" * 106)
    rows = []
    for fam in ("scored", "candidate"):
        for align, fn in (("head", head_agreement), ("tail", TAIL_ALIGNED)):
            LH.channel_agreement = fn
            for tc in (0.60, 0.80):
                # DECLARED, not defaulted (2026-09-24): the nucleus shape
                # `head_agreement` replicates, and the scalar coda under
                # which `theta_coda` moves the band at all (the default coda
                # shape is `identity`, which never reads it).
                decl = Declaration(theta_coda=tc, coda_agreement="scalar",
                                   nucleus_agreement=GRID_NUCLEUS)
                t = TimeDeclaration(family=fam,
                                    max_null_band_pass=SCALAR_NUCLEUS_GUARD,
                                    **tdecl_base)
                tno = TimeDeclaration(family=fam, max_null_band_pass=1.01,
                                      **tdecl_base)
                h0s = [probe(s, decl, t) for s in scram]
                h0 = sum(x["sat_corr"] for x in h0s) / len(h0s)
                # An H0 rate of 0 has two causes and they are not the same
                # result: alpha was met, or nothing could ever have fired.
                mute = sum(1 for x in h0s if x["cannot_tell"] or x["refused"])
                p = probe(REAL, decl, t)
                d = probe(SATURATED, decl, tno)
                dg = probe(SATURATED, decl, t)
                m = p["m_scored"] if fam == "scored" else p["m_cand"]
                cut = 1 - 0.95 ** (1.0 / m) if m else 1.0
                real = ("MUTE" if p["cannot_tell"] else f"{p['sat_corr']:.0%}")
                print(f"{fam:10} {align:5} {tc:7.2f} | {h0:8.1%} "
                      f"{mute:3d}/{len(h0s):<3d} | "
                      f"{p['sat_none']:8.1%} {p['predicted_none']:6.1%} | "
                      f"{m:4d} {cut:9.2e} | {d['band_pass']:7.3f} "
                      f"{str(dg['refused']):>7} {real:>6}")
                rows.append((fam, align, tc, h0, mute))
    LH.channel_agreement = TAIL_ALIGNED
    print("\nREAD IT DOWN THE `H0 rate` COLUMN.")
    print("  family=scored:    the rate ~3x's when theta_coda tightens, in "
          "BOTH alignments,")
    print("                    because m is counted over band SURVIVORS. "
          "A better band")
    print("                    shrinks the family, which LOOSENS "
          "1-(1-alpha)^(1/m).")
    print("  family=candidate: the rate is invariant to both coordinates, "
          "because m is")
    print("                    counted over the comparisons MADE. That is "
          "the fix -- and")
    print("                    `H0 mute` says what it costs: every item goes "
          "MUTE, so the")
    print("                    0.0% is a REFUSAL and not an alpha. At the "
          "honest family")
    print("                    size this event set has no power on any item "
          "in this repo,")
    print("                    which is doctrine 30 read in the other "
          "direction.")
    print("  `sat_none` vs `pred`: the uncorrected saturation against "
          "1-(1-r)^m, the")
    print("                    per-position error a per-pair threshold "
          "implies. Same")
    print("                    mechanism, same arithmetic, read forwards.")
    return rows


def run_calibrate(n=30, nucleus=None):
    """Where `max_null_band_pass` comes from -- a distribution, not a guess.

    `nucleus` declares `nucleus_agreement` (default: the shipped shape); it is
    how `SCALAR_NUCLEUS_GUARD` is re-measured."""
    decl = Declaration() if nucleus is None else Declaration(
        nucleus_agreement=nucleus)
    t = TimeDeclaration(theta=0.80, window=32, max_null_band_pass=1.01)
    from quality.corpus import load_sonnets
    son = [l for _, l in sorted(load_sonnets().items())]
    print(f"\nCALIBRATION. nucleus_agreement={decl.nucleus_agreement!r}, "
          f"alignment=tail, theta_coda={decl.theta_coda}, "
          f"theta={t.theta}, window={t.window}, null_samples={t.null_samples}")
    print(f"n = {n} Shakespeare sonnets.\n")
    bp, ratio = [], []
    for i in range(n):
        p = probe(son[i], decl, t)
        bp.append(p["band_pass"])
        ratio.append(p["min_p"] / p["loosest_cut"] if p["loosest_cut"] else 0)
    print(f"  null band-pass rate   min {min(bp):.3f}  p50 "
          f"{quantile(bp, .50):.3f}  p95 {quantile(bp, .95):.3f}  "
          f"max {max(bp):.3f}")
    print(f"  -> max_null_band_pass = 2 x max = {2 * max(bp):.3f}   "
          f"(TimeDeclaration ships "
          f"{TimeDeclaration().max_null_band_pass})")
    print(f"  min attainable p / loosest cut   min {min(ratio):.1f}x  "
          f"p50 {quantile(ratio, .50):.1f}x  max {max(ratio):.1f}x")
    print(f"     every value above 1.0 is an item in which NO event was "
          f"attainable at all,")
    print(f"     and this ratio is an UPPER BOUND on attainability, not an "
          f"estimate of it:")
    print(f"     `loosest_cut` is the cut at the SMALLEST family in the item. "
          f"Against the")
    print(f"     family a typical position has, the gap is 13.4x and 0.0% of "
          f"positions can")
    print(f"     fire. See `python3 quality/time_attainable.py --corpus`.")
    for label, lines in (("REAL (one planted rhyme)", REAL),
                         ("SATURATED (one class)", SATURATED)):
        p = probe(lines, decl, t)
        print(f"  {label:26} band-pass {p['band_pass']:.3f}   "
              f"min_p/cut {p['min_p'] / p['loosest_cut']:.1f}x")
    print("\n  The old 0.25 guard was this same quantity measured flush-LEFT "
          "at theta_coda")
    print("  0.60. It moved when the band moved, and nothing said so; the "
          "guard is now a")
    print("  coordinate of the band, re-measured here.")
    return bp, ratio


def run_arms(n_real=20, n_scram=20):
    """The comparison MISSING L-2 says has never separated: real sonnets
    against their own word-scramble, on event rate. Run at BOTH family sizes,
    because the answer differs and the difference is the whole finding."""
    decl = Declaration()
    from quality.corpus import load_sonnets
    son = [l for _, l in sorted(load_sonnets().items())]
    print(f"\nARMS. real sonnets vs their own word-scramble, n={n_real}/"
          f"{n_scram}, alpha=0.05\n")
    print(f"{'family':10} {'arm':10} | {'mute':>7} {'mean sat':>9} "
          f"{'items>0':>8} {'p50 min_p/cut':>14}")
    print("-" * 66)
    scram = scrambled_sonnets(n_scram)
    out = {}
    for fam in ("scored", "candidate"):
        t = TimeDeclaration(theta=0.80, window=32, family=fam)
        for arm, items in (("real", son[:n_real]), ("scramble", scram)):
            ps = [probe(it, decl, t) for it in items]
            mute = sum(1 for x in ps if x["cannot_tell"] or x["refused"])
            sat = sum(x["sat_corr"] for x in ps) / len(ps)
            pos = sum(1 for x in ps if x["sat_corr"] > 0)
            rat = quantile([x["min_p"] / x["loosest_cut"] for x in ps], .50)
            out[(fam, arm)] = sat
            print(f"{fam:10} {arm:10} | {mute:3d}/{len(ps):<3d} {sat:9.1%} "
                  f"{pos:8d} {rat:13.1f}x")
    print(f"\n  family=scored    real {out[('scored','real')]:.1%} vs "
          f"scramble {out[('scored','scramble')]:.1%}")
    print(f"  family=candidate real {out[('candidate','real')]:.1%} vs "
          f"scramble {out[('candidate','scramble')]:.1%}")
    print("  L-2 recorded 10.9% vs 9.6% and could not tell them apart. The "
          "mechanism is")
    print("  now visible: an item's smallest attainable p is set by how many "
          "CHANCE")
    print("  re-pairings of its OWN spans are perfect rhymes, and a word "
          "scramble")
    print("  preserves the span multiset exactly -- so it preserves that "
          "number too.")
    return out


if __name__ == "__main__":
    args = set(sys.argv[1:])
    nuc = next((a.split("=", 1)[1] for a in sys.argv[1:]
                if a.startswith("--nucleus=")), None)
    args = {a for a in args if not a.startswith("--nucleus=")}
    if not args or "--fixtures" in args:
        print_fixtures()
    if not args or "--grid" in args:
        run_grid()
    if not args or "--calibrate" in args:
        run_calibrate(nucleus=nuc)
    if not args or "--arms" in args:
        run_arms()
