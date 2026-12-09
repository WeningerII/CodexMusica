#!/usr/bin/env python3
"""The interior sound schemas, the BOTH-PRESENT guard, and real-consonant
alliteration (2026-10-30, `MISSING.md` M-323).

    python3 quality/test_connection_schemas.py

THE CONTRACT is the "Interior schema contract" of
docs/design/connection-views/spec.md: `internal assonance` and `internal
consonance` take `internal rhyme`'s shape (last stress to the word end, any
token, anchor-aligned, the overhang excluded, at least one member not
line-final). Consonance carries BOTH-PRESENT on the coda at the LAST ALIGNED
PAIR, so two open syllables stop agreeing on nothing.
`alliteration` carries the same guard on the onset (the owner's ruling,
"Require a real consonant"): two vowel-initial words stop counting.

INVENTORY: every fixture runs on this branch's English inventory, where NEAR
is its own vowel (M-322). The assonance positive draws words whose rime has
no R in it, which no split on that branch touches; a KIT word against a NEAR
word is pinned as a NEGATIVE here.

THE TEXT. Nothing a fixture sings is typed (see the comment below the
imports): the words and lines are drawn by seed, and a failure prints the
seed (`LYRIC_DRAW_SEED=<n>`) and what was drawn.
"""

import collections
import functools
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness  # noqa: E402,F401
from quality import corpus_lines as CL  # noqa: E402
from quality import phonology as PH  # noqa: E402
from quality import relations as R  # noqa: E402
from quality.phonology import Readings  # noqa: E402

# NO TYPED SONG TEXT (the owner's rule, 2026-12-01). Every line and word a
# fixture sings is drawn by seed from the real song collection
# (quality/corpus_lines.py); the contract's examples are PROPERTIES of words
# (two open codas, a medial coda against an onset, a word the lexicon reads
# in two syllable counts), so each test states the property, draws words that have it from the dictionary (never
# from the engine under test) and checks the engine on them. Where only the
# engine can say what a word does (how it cuts a syllable, which reading it
# holds), a test draws several candidates and takes the first the engine
# accepts, and says so. A failure prints the seed and the drawn text, so
# `LYRIC_DRAW_SEED=<n> python3 quality/test_connection_schemas.py` replays it.
FAILURES = []
PHON = PH.get("eng")
IA = R.REGISTRY["internal assonance"]
IC = R.REGISTRY["internal consonance"]
AL = R.REGISTRY["alliteration"]
LEX = lyric_harness.Lexicon()
PHONES = CL.cmudict()
CONTEXT = {}


def tag(name):
    """One tag per test: it names the test, never the text it drew."""
    return f"test_connection_schemas/{name}"


def drawn(**what):
    """Record what the running test drew, so a failure can print it."""
    CONTEXT.clear()
    CONTEXT.update(what)


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail is not None and not isinstance(detail, R.Refusal) and detail:
        print(f"          {detail}")
    elif isinstance(detail, R.Refusal):
        print(f"          {detail.detail}")
    if not cond:
        FAILURES.append(name)
        print(f"          replay: LYRIC_DRAW_SEED={CL.seed()}  drawn: {CONTEXT}")


def stream(lines):
    return R.build_stream(lines, PHON, declaration={"language": "eng"})


def word(st, sp):
    return st.units[sp.idx[0]].token_text.lower()


def spans_of(schema, st, text):
    return [sp for sp in R.enumerate_spans(schema.spans[0], st)
            if word(st, sp) == text.lower()]


def judge(schema, lines, wa, wb):
    """The one pair, evaluated directly: no bucket stands between it and the
    judge. -> the Instance, or None when placement excludes the pair (or a
    word has no span at all: `verdict` tells the two apart)."""
    st = stream(lines)
    sa, sb = spans_of(schema, st, wa), spans_of(schema, st, wb)
    if not sa or not sb:
        return None
    return R.evaluate(schema, sa[0], sb[-1], st)


def verdict(schema, lines, wa, wb):
    st = stream(lines)
    if not spans_of(schema, st, wa) or not spans_of(schema, st, wb):
        return "no span"
    inst = judge(schema, lines, wa, wb)
    return "excluded" if inst is None else inst.verdict


def held(schema, lines):
    st = stream(lines)
    return {(word(st, i.a), word(st, i.b)) for i in R.realise(schema, st)
            if i.verdict is True}


# ---- what a drawn word is, read from the pronouncing dictionary ----------

def is_v(p):
    return p[-1].isdigit()


def ph(w):
    return PHONES[w]


def nsyl(w):
    return sum(1 for p in ph(w) if is_v(p))


def stresses(w):
    return tuple(p[-1] for p in ph(w) if is_v(p))


@functools.lru_cache(maxsize=None)
def readings(w):
    """The lexicon's own readings of a word, in its order."""
    return tuple(tuple(r) for r in LEX.pronunciation_variants(w))


def plain(w):
    """A word of letters the lexicon reads exactly one way, so a test about
    one property is not also a test of which reading the stream holds."""
    return w.isalpha() and w in PHONES and len(readings(w)) == 1


def medial(w):
    """The consonants between a two- or three-syllable word's first two
    vowels."""
    p = ph(w)
    v = [i for i, x in enumerate(p) if is_v(x)]
    return tuple(p[v[0] + 1:v[1]])


def medial2(w):
    """The consonants between a word's second and third vowels."""
    p = ph(w)
    v = [i for i, x in enumerate(p) if is_v(x)]
    return tuple(p[v[1] + 1:v[2]])


def mono(w):
    return plain(w) and nsyl(w) == 1


def mono_open(w):
    """One syllable, ending on its stressed vowel (an open coda)."""
    return mono(w) and is_v(ph(w)[-1]) and ph(w)[-1][-1] == "1"


def mono_closed(w):
    """One syllable ending on a consonant that is not R (R is read two ways
    by the rhotic and the non-rhotic accent)."""
    return mono(w) and not is_v(ph(w)[-1]) and ph(w)[-1] != "R"


def plain_rime(w):
    """A one-syllable word whose rime has no R in it: no NEAR/SQUARE/START
    vowel, so a shared vowel is the shared vowel of the plain inventory."""
    p = ph(w)
    v = [i for i, x in enumerate(p) if is_v(x)][-1]
    return mono(w) and p[v][:-1] != "ER" and "R" not in p[v:]


def trochee(w):
    return plain(w) and nsyl(w) == 2 and stresses(w) == ("1", "0")


def initial_consonant(w):
    """A one-syllable word that starts on exactly one consonant."""
    p = ph(w)
    return mono(w) and not is_v(p[0]) and is_v(p[1])


def plain_line(lo=4, hi=9):
    """A drawn sung line made of whole words the dictionary reads, with no
    punctuation inside it."""
    base = CL.filter_from(words=f"{lo}-{hi}", is_readable=True)
    shape = re.compile(r"[A-Za-z]+( [A-Za-z]+)*[,.;:!?]?")

    def where(line):
        return shape.fullmatch(line) is not None and base(line)
    return where


def draw_up_to(n, t, where):
    """-> up to n drawn words `where` keeps: n when the pool holds them,
    else the most of n, 3n/4, n/2 it does. A draw of fewer words is the
    first words of the larger draw (one generator, drawn in order), so a
    seed whose pool holds n draws exactly what it drew before."""
    for k in (n, n * 3 // 4, n // 2):
        try:
            return [d["word"] for d in CL.draw_words(k, t, where=where)]
        except CL.PoolTooSmall:
            last = k
    raise CL.PoolTooSmall(f"{t}: fewer than {last} words")


def fillers(n, t, avoid):
    """n drawn words that carry no part in a test, none of them one it uses."""
    avoid = set(avoid)
    return [d["word"] for d in CL.draw_words(
        n, t, where=lambda w: plain(w) and w not in avoid)]


def first_accepted(candidates, accept):
    """-> (candidate, how many were tried, what accept returned) for the
    first candidate the engine accepts, or (None, tried, None)."""
    tried = 0
    for c in candidates:
        tried += 1
        got = accept(c)
        if got:
            return c, tried, got
    return None, tried, None


def line_of(*words):
    return " ".join(words)


def test_both_present():
    print("\n-- 1. BOTH-PRESENT --")
    bp = R.BOTH_PRESENT
    check("named BOTH-PRESENT and exported", bp.name == "BOTH-PRESENT"
          and "BothPresent" in R.__all__ and "BOTH_PRESENT" in R.__all__)
    r = bp(("T",), ("D", "Z"))
    check("two certain non-empty values -> True, informative",
          r.value is True and r.informative, r)
    for x, y in (((), ("T",)), (("T",), ()), ((), ())):
        r = bp(x, y)
        check(f"a certainly empty side {x!r}~{y!r} -> False, informative",
              r.value is False and r.informative, r)
    r = bp(None, ("T",))
    check("an unreadable side -> None, not informative, 'unreadable'",
          r.value is None and not r.informative and r.note == "unreadable", r)
    r = bp(Readings({("R",), ()}), ("T",))
    check("a set whose readings disagree on presence -> None: unknown is "
          "never read as empty", r.value is None and not r.informative
          and "uncertain" in r.note, r)
    r = bp(Readings({("R",), ("R", "T")}), ("T",))
    check("a set every reading of which is present -> True",
          r.value is True, r)
    r = bp(Readings({("R",), ()}), ())
    check("one side certainly empty decides even when the other is "
          "uncertain -> False", r.value is False and r.informative, r)
    r = bp(frozenset({("R",), None}), ("T",))
    check("an unreadable reading inside a set -> None", r.value is None, r)
    # ONE TRUTH TABLE (3PO's review, #637 6532626626): None is unknown
    # whether it arrives bare or inside a set.
    U = Readings({("R",), ()})
    table = (
        ("None ~ empty", None, (), False),
        ("empty ~ None", (), None, False),
        ("None ~ present", None, ("T",), None),
        ("present ~ None", ("T",), None, None),
        ("{None} ~ empty", frozenset({None}), (), False),
        ("empty ~ {None}", (), frozenset({None}), False),
        ("{None} ~ present", frozenset({None}), ("T",), None),
        ("uncertain set ~ empty", U, (), False),
        ("uncertain set ~ present", U, ("T",), None),
        ("None ~ None", None, None, None),
    )
    for label, x, y, want in table:
        r = bp(x, y)
        check(f"truth table: {label} -> {want}", r.value is want
              and r.informative is (want is not None), r)
    check("a predicate, never an Agree: `_bucket_key` keys only on Agree, so "
          "the guard cannot narrow a bucket",
          not isinstance(bp, R.Agree))


def test_declarations():
    print("\n-- 2. the declarations follow the contract --")
    rule = R.SpanRule("any_token", "last_stressed", 1, "to_word_end")
    for s in (IA, IC):
        check(f"{s.name}: spans, align, unmatched, placement, identity are "
              f"internal rhyme's",
              s.spans == (rule, rule) and s.align == "anchor"
              and s.unmatched == "exclude"
              and s.placement == (R.Placement("both_line_final",
                                              polarity=False),)
              and s.identity == (R.IdentityRule("token", R.DIFFER),))
    check("internal assonance: nucleus AGREE each, nothing else",
          IA.channels == (R.ChannelRule("nucleus", R.AGREE, "each"),))
    check("internal consonance: coda AGREE each + coda BOTH-PRESENT last",
          IC.channels == (R.ChannelRule("coda", R.AGREE, "each"),
                          R.ChannelRule("coda", R.BOTH_PRESENT, "last")))
    check("alliteration: onset AGREE first + onset BOTH-PRESENT first",
          AL.channels == (R.ChannelRule("onset", R.AGREE, "first"),
                          R.ChannelRule("onset", R.BOTH_PRESENT, "first")))
    check("only `alliteration` carries the guard among the alliteration "
          "family",
          not any(type(c.predicate).__name__ == "BothPresent"
                  for n, s in R.REGISTRY.items()
                  if n not in ("alliteration", "internal consonance")
                  for c in s.channels))
    check("line-final consonance is untouched: coda AGREE each alone (E-5 "
          "keeps empty/empty agreement)",
          R.REGISTRY["consonance"].channels
          == (R.ChannelRule("coda", R.AGREE, "each"),))
    check("each new schema is sourced (R5 / R9, English)",
          R.REGISTRY["internal assonance"].traditions
          and R.REGISTRY["internal consonance"].traditions)


def frequent_words(k):
    """The k commonest words of the song collection that the dictionary reads
    one way in one syllable: the function words, found by counting, not typed."""
    count = collections.Counter()
    for _name, lines in CL.collection():
        for line in lines:
            count.update(CL.words_of(line))
    out = []
    for w, _n in count.most_common():
        if mono(w):
            out.append(w)
            if len(out) == k:
                break
    return out


def test_assonance():
    print("\n-- 3. internal assonance --")
    t = tag("assonance")
    pairs = CL.draw_word_pairs(4, t, "assonance", where=plain_rime)
    taken = {w for p in pairs for w in p}
    twins = CL.draw_words(1, t, where=lambda w: plain_rime(w) and w not in taken)
    near_pair = CL.draw_words(1, t, where=lambda w: mono(w) and w not in taken
                              and ph(w)[-1] != "R" and [
                                  x[:-1] for x in ph(w) if is_v(x)] == ["IH"])
    near = CL.draw_words(1, t, where=lambda w: w not in taken
                         and w.isalpha() and w in PHONES and nsyl(w) == 1
                         and ph(w)[-2:] == ("IH1", "R"))
    taken |= {d["word"] for d in twins + near_pair + near}
    fl = fillers(12, t, taken)

    line39 = plain_line(3, 9)
    ends = CL.draw_pairs(8, t, "assonance", where=lambda l: (
        line39(l) and plain(CL.words_of(l)[-1])
        and CL.words_of(l).count(CL.words_of(l)[-1]) == 1))
    freq = frequent_words(60)
    key = lambda w: CL.end_key(w, "assonance")
    fpairs = [(a, b) for i, a in enumerate(freq) for b in freq[i + 1:]
              if key(a) is not None and key(a) == key(b) and nsyl(a) == nsyl(b)]
    random.Random(f"{CL.seed()}/{t}/function words").shuffle(fpairs)
    drawn(pairs=pairs, twin=twins, kit=near_pair, near=near, ends=ends[:3],
          function_pairs=fpairs[:6], fillers=fl)

    got = [verdict(IA, [line_of(fl[2 + i % 2], a, b, fl[4 + i % 3])], a, b)
           for i, (a, b) in enumerate(pairs)]
    check("positive: drawn one-syllable words that share a stressed vowel "
          "(none of them NEAR/KIT) hold inside a line, each of "
          f"{len(pairs)} pairs", all(v is True for v in got), got)

    def final_pair(c):
        (la, lb) = c
        wa, wb = CL.words_of(la)[-1], CL.words_of(lb)[-1]
        if wa in CL.words_of(lb) or wb in CL.words_of(la):
            return None
        return (verdict(R.REGISTRY["assonance"], [la, lb], wa, wb) is True
                and (la, lb, wa, wb))
    got, tried, accepted = first_accepted(ends, final_pair)
    check(f"a drawn pair of lines whose end words line-final `assonance` "
          f"holds was found (the engine's own judgement, first of {tried} "
          f"tried)", got is not None)
    if got is not None:
        la, lb, wa, wb = accepted
        lines = [la, lb]
        v = verdict(IA, lines, wa, wb)
        check("negative: two words that both END their lines -> excluded, "
              "which is line-final assonance's pair", v == "excluded", v)
        check("...and line-final `assonance` still holds it",
              verdict(R.REGISTRY["assonance"], lines, wa, wb) is True)
        check("...and it is absent from the interior run",
              (wa, wb) not in held(IA, lines), held(IA, lines))
    w = twins[0]["word"]
    v = verdict(IA, [line_of(fl[2], w, fl[3], w, fl[4])], w, w)
    check("negative: the same spelling twice -> False on identity", v is False, v)
    kit, nr = near_pair[0]["word"], near[0]["word"]
    v = verdict(IA, [line_of(fl[5], kit, nr, fl[6])], kit, nr)
    check("negative, pinned on this inventory: a KIT word against a NEAR word "
          "(NEAR is its own vowel here)", v is False, v)
    wanted = [(a, b) for a, b in fpairs]
    got = []

    def keeps(c):
        a, b = c
        got.append(verdict(IA, [line_of(fl[7], a, b, fl[8])], a, b))
        return got[-1] is True
    hit, tried, _ = first_accepted(wanted[:6], keeps)
    check("function words are kept (owner: 'keep function words, option 1'): "
          "a pair drawn from the commonest words of the collection holds "
          f"(the engine's own judgement, first of {tried} tried)",
          hit is not None, got)


def test_consonance():
    print("\n-- 4. internal consonance --")
    t = tag("consonance")
    closed = CL.draw_word_pairs(4, t, "rhyme", where=mono_closed)
    opened = CL.draw_word_pairs(4, t, "none", where=mono_open)
    go = CL.draw_words(4, t, where=mono_open)
    home = CL.draw_words(4, t, where=mono_closed)
    rhotic = CL.draw_word_pairs(4, t, "rhyme", where=rhotic_mono)
    used = {w for p in closed + opened for w in p} | {
        d["word"] for d in go + home} | {w for p in rhotic for w in p}
    fl = fillers(16, t, used)

    # CANDIDATES FOR THE SYLLABLE-CUT CHECKS: how the engine cuts a medial
    # consonant into a coda or an onset is its own judgement, so each check
    # below takes the first drawn candidate the engine reads that way.
    twos_open = draw_up_to(
        120, t, lambda w: trochee(w) and is_v(ph(w)[-1])
        and len(medial(w)) >= 2 and w not in used)
    twos_any = [d["word"] for d in CL.draw_words(
        60, t, where=lambda w: trochee(w) and w not in used
        and len(medial(w)) >= 1)]
    monos = [d["word"] for d in CL.draw_words(
        120, t, where=lambda w: mono_closed(w) and w not in used)]
    wash = find_aligned_pair(t, used)
    drawn(closed=closed, opened=opened, go=go, home=home, rhotic=rhotic,
          aligned=wash, fillers=fl)

    got = [verdict(IC, [line_of(fl[0], a, b, fl[1])], a, b)
           for a, b in closed]
    check("positive: drawn one-syllable words that share a closed coda hold, "
          f"each of {len(closed)} pairs", all(v is True for v in got), got)
    reads = []
    for i, (a, b) in enumerate(opened):
        inst = judge(IC, [line_of(fl[2], a, b, fl[3])], a, b)
        reads.append((inst.verdict, [r.value for c, q, r in inst.reads]))
    check("negative: two words whose codas are both OPEN -> False on the "
          "guard while coda AGREE alone is True, each of "
          f"{len(opened)} pairs",
          all(v is False and rv == [True, False] for v, rv in reads), reads)
    got = [verdict(IC, [line_of(fl[4], a["word"], b["word"], fl[5])],
                   a["word"], b["word"]) for a, b in zip(go, home)]
    check("negative: one open and one closed coda", all(v is False for v in got),
          got)

    def open_ends(c):
        a, b = c
        inst = judge(IC, [line_of(fl[6], a, b, fl[7])], a, b)
        return (inst is not None and inst.verdict is False
                and [(q, r.value) for _c, q, r in inst.reads]
                == [(0, True), (1, True), (1, False)])
    by_cluster = collections.defaultdict(list)
    for w in twos_open:
        by_cluster[medial(w)].append(w)
    cands = [(a, b) for ws in by_cluster.values() for i, a in enumerate(ws)
             for b in ws[i + 1:]]
    pick, tried, _ = first_accepted(cands, open_ends)
    check("negative: two words whose medial codas agree and whose word ends "
          "are open -> the guard at the last pair fails (the first of "
          f"{tried} drawn candidates the engine reads that way)",
          pick is not None)

    def open_anchor(c):
        a, b = c
        inst = judge(IC, [line_of(a, b, fl[8])], a, b)
        return (inst is not None and inst.verdict is False
                and inst.reads[0][2].value is False)
    cands = [(a, b) for a in twos_any for b in monos
             if len(medial(a)) == 1 and ph(b)[-1] == medial(a)[0]]
    pick, tried, _ = first_accepted(cands, open_anchor)
    check("negative: a two-syllable word against a one-syllable word does "
          "not hold when the shorter suffix has one syllable, so the compared "
          "pair is the anchors, and the longer word's anchor coda is empty "
          "against the shorter's closed coda (coda AGREE fails there; first "
          f"of {tried} drawn candidates)", pick is not None)

    def overhang(c):
        a, b = c
        inst = judge(IC, [line_of(a, b, fl[9])], a, b)
        return (inst is not None and inst.verdict is True
                and {q for _c, q, r in inst.reads} == {0}
                and inst.alignment.unmatched_a == (1,))
    cands = [(a, b) for a in twos_open for b in monos
             if ph(b)[-1] == medial(a)[0]]
    pick, tried, _ = first_accepted(cands, overhang)
    check("unequal suffix lengths: a two-syllable word holds against a "
          "one-syllable word on the anchors, and the overhang is never read "
          f"(first of {tried} drawn candidates the engine reads that way)",
          pick is not None)

    check("3-syllable against 2-syllable: the last aligned pair is tail "
          "index min(len) - 1 = 1, NOT the anchor; the guard reads index 1 "
          "and the third syllable is overhang (the first of the drawn "
          f"candidates the engine reads that way; {len(wash[1])} tried)",
          wash[0] is not None, wash[0])
    check("...and it holds BECAUSE it reads index 1: the anchors are both "
          "open, so a guard at the anchor would refuse it",
          R.BOTH_PRESENT((), ()).value is False)
    got = []
    for a, b in rhotic:
        st = stream([line_of(fl[10], a, fl[11], b, fl[12])])
        inst = R.evaluate(IC, spans_of(IC, st, a)[0], spans_of(IC, st, b)[0], st)
        got.append((inst.verdict, ("coda", 0) in inst.unknown_channels))
    check("undecided: two words ending in a rhotic R, a merged reading whose "
          "coda varies (rhotic R or none) -> None with coda in "
          "unknown_channels, each of "
          f"{len(rhotic)} pairs", all(g == (None, True) for g in got), got)
    line39 = plain_line(3, 9)
    la, lb = CL.lines(2, t, where=lambda l: line39(l)
                      and CL.words_of(l).count(CL.words_of(l)[-1]) == 1
                      and plain(CL.words_of(l)[-1]))
    wa, wb = CL.words_of(la)[-1], CL.words_of(lb)[-1]
    drawn(lines=(la, lb))
    check("negative both-final placement: two end words are excluded",
          wa != wb and wa not in CL.words_of(lb)
          and wb not in CL.words_of(la)
          and verdict(IC, [la, lb], wa, wb) == "excluded",
          verdict(IC, [la, lb], wa, wb))


def rhotic_mono(w):
    """A one-syllable word whose lexicon readings are exactly its R-final one
    and the same without the R (the non-rhotic accent)."""
    r = readings(w)
    return (w.isalpha() and w in PHONES and nsyl(w) == 1
            and ph(w)[-1] == "R" and len(r) == 2 and r[0][-1] == "R"
            and r[1] == r[0][:-1])


def find_aligned_pair(t, taken):
    """-> (the first (two-syllable, three-syllable) pair the engine reads as
    anchors open and second syllables closed and agreeing, the pairs tried).
    The prefilter is the dictionary's: both first medials one consonant, the
    short word's last consonant the one after the long word's second vowel."""
    twos = [d["word"] for d in CL.draw_words(
        100, t, where=lambda w: trochee(w) and w not in taken
        and len(medial(w)) == 1 and not is_v(ph(w)[-1]))]
    threes = [d["word"] for d in CL.draw_words(
        100, t, where=lambda w: plain(w) and nsyl(w) == 3
        and stresses(w)[:2] == ("1", "0") and len(medial(w)) == 1
        and len(medial2(w)) >= 1 and w not in taken)]
    cands = [(a, b) for a in twos for b in threes if ph(a)[-1] == medial2(b)[0]]
    tried = []
    for a, b in cands:
        tried.append((a, b))
        inst = judge(IC, [line_of(a, b)], a, b)
        if inst is None or inst.verdict is not True:
            continue
        pos = [(q, r.value) for _c, q, r in inst.reads]
        if (pos[-1] == (1, True) and inst.alignment.pairs == ((0, 0), (1, 1))
                and inst.alignment.unmatched_b == (2,)):
            return (a, b), tried
    return None, tried


def vowel_initial(w):
    """All of the lexicon's readings of w start on a vowel."""
    return w in PHONES and all(is_v(r[0]) for r in readings(w))


def test_alliteration():
    print("\n-- 5. alliteration needs a real consonant --")
    t = tag("alliteration")
    vowels = [d["word"] for d in CL.draw_words(
        6, t, where=lambda w: plain(w) and is_v(ph(w)[0]))]
    diff = [p for p in CL.draw_word_pairs(
        6, t, "none", where=lambda w: initial_consonant(w))
        if ph(p[0])[0] != ph(p[1])[0]]
    same = None
    for a in CL.draw_words(12, t, where=initial_consonant):
        try:
            b = CL.draw_words(1, t, where=lambda w: initial_consonant(w)
                              and w != a["word"]
                              and ph(w)[0] == ph(a["word"])[0])
        except CL.PoolTooSmall:
            continue
        same = (a["word"], b[0]["word"])
        break
    taken = set(vowels) | {w for p in diff for w in p} | set(same or ())
    fl = fillers(12, t, taken)
    drawn(vowels=vowels, different=diff[:1], same=same, fillers=fl)
    for k in range(0, 6, 2):
        wa, wb = vowels[k], vowels[k + 1]
        v = verdict(AL, [line_of(wa, wb)], wa, wb)
        check(f"vowel-initial pair {k // 2 + 1} of 3 no longer holds",
              v is False, v)
    wa, wb = diff[0]
    v = verdict(AL, [line_of(fl[0], wa, fl[1], wb, fl[2])], wa, wb)
    check("control: two words that start on different consonants do not "
          "hold", v is False, v)
    wa, wb = same
    v = verdict(AL, [line_of(fl[3], wa, fl[4], wb, fl[5])], wa, wb)
    check("two words that start on the same consonant hold", v is True, v)
    line712 = plain_line(7, 12)
    line = CL.lines(1, t, where=lambda l: line712(l) and sum(
        1 for w in CL.words_of(l) if vowel_initial(w)) >= 2)[0]
    got = held(AL, [line])
    drawn(line=line)
    check("a drawn line with vowel-initial words: none of them holds, and "
          "nothing vowel-initial does", not any(
              vowel_initial(a) or vowel_initial(b) for a, b in got),
          sorted(got))


def test_pruning_is_sound():
    print("\n-- 6. pruned and unpruned evaluation agree --")
    t = tag("pruning")
    lines = CL.lines(4, t, where=plain_line(7, 11))
    drawn(lines=lines)
    st = stream(lines)
    real = R._bucket_key
    total = 0
    for sch in (IA, IC, AL):
        pruned = sorted((i.a.idx, i.b.idx, i.verdict)
                        for i in R.realise(sch, st))
        R._bucket_key = lambda *a, **k: None
        try:
            whole = sorted((i.a.idx, i.b.idx, i.verdict)
                           for i in R.realise(sch, st))
        finally:
            R._bucket_key = real
        total += len(pruned)
        check(f"{sch.name}: every True/None instance is the same with every "
              f"span a wildcard ({len(pruned)} instances)",
              pruned == whole, f"{len(pruned)} vs {len(whole)}")
    check("the drawn lines give the comparison something to compare",
          total > 0, total)


def test_planner():
    print("\n-- 7. the planner and the new rules --")
    traits = R.planning_traits()
    check("the interior schemas are neither line-final nor line-initial, so "
          "planning_traits emits no claims for them",
          traits["internal assonance"]["claims"] == ()
          and traits["internal consonance"]["claims"] == ())
    from quality import plan as PLN
    ok, refused = PLN.type_eligibility("eng")
    check("internal consonance is REFUSED loudly by name of its rule "
          "(BOTH-PRESENT), never planned without it",
          "internal consonance" not in ok
          and "BOTH-PRESENT" in refused.get("internal consonance", ""),
          refused.get("internal consonance"))
    check("internal assonance is refused with the reason its row states "
          "(registered for the views; the draw is not decided), so the "
          "eligible set and every seed's drawn types do not move",
          "internal assonance" not in ok and "internal rhyme" in ok
          and refused.get("internal assonance")
          == IA.unplanned and IA.unplanned, refused.get("internal assonance"))
    check("...and the eligible set is still the 31 it was",
          len(ok) == 31, len(ok))
    check("`unplanned` is neither compared nor printed, so no other row's "
          "repr moves", "unplanned" not in repr(IA))
    check("alliteration keeps its placement refusal (same line)",
          "inside one line" in refused.get("alliteration", ""),
          refused.get("alliteration"))
    words = PLN._channel_clause(IC.channels[1])
    check("the rule wording names the guard", "present in both P and Q"
          in words, words)
    # A check that reads Q in reverse must say so to the writer. Walks every
    # registered rule, so a second reversed rule cannot ship without wording.
    reversed_rules, plain_saying_it = [], []
    for name, sch in R.REGISTRY.items():
        for c in sch.channels or ():
            said = "read from last to first" in PLN._channel_clause(c)
            if getattr(c.predicate, "reverse_b", False):
                reversed_rules.append((name, said))
            elif said:
                plain_saying_it.append(name)
    check("a rule whose check reads Q in reverse tells the writer so",
          reversed_rules == [("amphisbaenic rhyme", True)], reversed_rules)
    check("...and no other rule's wording says it", not plain_saying_it,
          plain_saying_it)
    amph = PLN.type_rule(R.REGISTRY["amphisbaenic rhyme"])
    check("the amphisbaenic sentence the writer reads",
          "P's sounds in order are Q's read from last to first, taken as one "
          "sequence" in amph
          and not any("have the same sounds" in s for s in amph), amph)



def test_pair_channel_reads():
    print("\n-- 8. the shared channel read --")
    t = tag("pair_channel_reads")
    S, F = CL.draw_word_pairs(1, t, "rhyme", where=rhotic_mono)[0]
    taken = {S, F}
    M1, M2 = [d["word"] for d in CL.draw_words(
        2, t, where=lambda w: initial_consonant(w) and w not in taken)]
    taken |= {M1, M2}
    P = CL.draw_words(1, t, where=lambda w: trochee(w) and w not in taken)[
        0]["word"]
    taken.add(P)
    wash, _tried = find_aligned_pair(t, taken)
    check("a drawn two- and three-syllable pair the engine aligns on the "
          "anchor and the next syllable was found", wash is not None)
    if wash is None:
        return
    A2, A3 = wash
    taken |= {A2, A3}
    fl = fillers(6, t, taken)
    lines = [line_of(fl[0], S, fl[1], F, fl[2], A2, A3),
             line_of(fl[3], M1, fl[4], P, fl[5], M2)]
    drawn(lines=lines)
    st = stream(lines)

    def sp(rule, text):
        return [s for s in R.enumerate_spans(rule, st)
                if word(st, s) == text.lower()][0]
    LS = R.CHANNEL_READ_FAMILIES["last_stressed"][0]
    WS = R.CHANNEL_READ_FAMILIES["word_start"][0]
    a, b = sp(LS, A2), sp(LS, A3)
    rec = R.pair_channel_reads(st, a, b, "last_stressed")
    check("the record names its family, alignment, anchors, occurrences, "
          "reading context and versions",
          rec["family"] == "last_stressed"
          and rec["align"] == ((0, 0), (1, 1))
          and rec["anchors"] == (a.anchor_pos, b.anchor_pos)
          and rec["occurrences"][0]["idx"] == a.idx
          and rec["occurrences"][1]["origin"] == b.origin
          and rec["reading_context"]["type"] == "merged"
          and rec["versions"]["channel_reads"] == R.CHANNEL_READ_VERSION,
          {k: v for k, v in rec.items() if k not in ("reads", "syllables")})
    check("overhang absent: the longer word's third syllable is in no read and "
          "no syllable record",
          all(qb in (0, 1) for vals in rec["reads"].values()
              for _qa, qb, _va, _vb in vals)
          and len(rec["syllables"]) == 2)
    inst = R.evaluate(R.REGISTRY["internal consonance"], a, b, st)
    judge_coda = [(q, r) for c, q, r in inst.reads][:2]
    check("values are exactly what the judge reads: coda AGREE over the "
          "record's coda pairs gives the instance's reads",
          [R.AGREE(va, vb).value for _qa, _qb, va, vb in rec["reads"]["coda"]]
          == [r.value for _q, r in judge_coda])
    check("each syllable record carries onset, nucleus, coda and prominence, "
          "equal to the channel reads",
          all(set(sa) == set(sb) == set(R.CHANNEL_READ_CHANNELS)
              for sa, sb in rec["syllables"])
          and rec["syllables"][1][0]["coda"] == rec["reads"]["coda"][1][2])

    # SUBSET ORDER: asking nucleus first and coda later tells the coda
    # caller exactly what a fresh coda request on a fresh stream does.
    st2 = stream(lines)
    a2, b2 = [s for s in R.enumerate_spans(LS, st2)
              if word(st2, s) in (A2, A3)]
    first = R.pair_channel_reads(st2, a2, b2, "last_stressed",
                                 channels=("nucleus",))
    later = R.pair_channel_reads(st2, a2, b2, "last_stressed",
                                 channels=("coda",))
    st3 = stream(lines)
    a3, b3 = [s for s in R.enumerate_spans(LS, st3)
              if word(st3, s) in (A2, A3)]
    fresh = R.pair_channel_reads(st3, a3, b3, "last_stressed",
                                 channels=("coda",))
    check("subset order: coda asked after nucleus equals a fresh coda, and "
          "each caller sees only what it asked for",
          later["reads"] == fresh["reads"] and set(first["reads"])
          == {"nucleus"} and set(later["reads"]) == {"coda"})
    check("...and the cache holds one COMPLETE record for the pair, not one "
          "per caller", len(st2._channel_read_cache) == 1)

    # FAMILY SEPARATION.
    wl, wt = sp(LS, P), sp(LS, M1)
    ref = R.pair_channel_reads(st, wl, wt, "word_start")
    check("a last-stressed span of a polysyllable is refused by the "
          "word_start family, naming the family's rule",
          isinstance(ref, R.Refusal) and "word_start" in ref.detail, ref)
    hw, ht = sp(WS, P), sp(WS, A3)
    ref2 = R.pair_channel_reads(st, hw, ht, "last_stressed")
    check("...and a word_start span is refused by last_stressed",
          isinstance(ref2, R.Refusal), ref2)
    from dataclasses import replace as _replace
    forged = R.pair_channel_reads(st, _replace(a, origin="invented"), b,
                                  "last_stressed")
    check("a span whose origin is not the engine's own is refused (origin is "
          "part of the occurrence identity; 3PO, #637 6533582422)",
          isinstance(forged, R.Refusal), forged)
    check("an unknown family is refused",
          isinstance(R.pair_channel_reads(st, a, b, "rime"), R.Refusal))
    ma, mb = sp(LS, M1), sp(LS, M2)
    na, nb = sp(WS, M1), sp(WS, M2)
    before = len(st._channel_read_cache)
    one = R.pair_channel_reads(st, ma, mb, "last_stressed")
    two = R.pair_channel_reads(st, na, nb, "word_start")
    check("family separation: the same two monosyllables under the two "
          "families are two records under two keys",
          len(st._channel_read_cache) == before + 2
          and one["family"] == "last_stressed"
          and two["family"] == "word_start", len(st._channel_read_cache))

    # UNCERTAIN STAYS A SET.
    sa_, sf = sp(LS, S), sp(LS, F)
    cod = R.pair_channel_reads(st, sa_, sf, "last_stressed")["reads"]["coda"]
    check("uncertain preserved: a rhotic rhotic coda comes back as the "
          "set of its readings, not one value",
          R.uncertain(cod[0][2]) and R.uncertain(cod[0][3])
          and cod[0][2] == frozenset({("R",), ()}), cod)

    # A PINNED WHOLE READING: the record says which readings it was read
    # under, and the uncertain coda becomes the one that reading has.
    # READING CONTEXT, PER MEMBER (3PO's review, #637 6532644831): "pinned"
    # only when both members are read under a pinned whole reading.
    def ctx_under(tokens):
        combos, _complete = R.reading_combos(st, set(tokens))
        pick = [c for c in combos
                if all(c[t][2][-1] == "R" for t in tokens)][0]
        pst = R.build_stream(lines, R.pinned_phonology(st, pick),
                             declaration={"language": "eng"})
        pa = [x for x in R.enumerate_spans(LS, pst)
              if word(pst, x) == S][0]
        pf = [x for x in R.enumerate_spans(LS, pst)
              if word(pst, x) == F][0]
        return R.pair_channel_reads(pst, pa, pf, "last_stressed")
    both = ctx_under([(0, 1), (0, 3)])
    one = ctx_under([(0, 1)])
    none = R.pair_channel_reads(st, sa_, sf, "last_stressed")
    bc, oc, nc = (r["reading_context"] for r in (both, one, none))
    check("both members pinned -> 'pinned', each member naming its witness, "
          "and neither coda is a set any more",
          bc["type"] == "pinned"
          and [m["pinned"] for m in bc["members"]] == [True, True]
          and bc["members"][0]["witness"] == f"{S} = {' '.join(readings(S)[0])}"
          and bc["members"][1]["witness"] == f"{F} = {' '.join(readings(F)[0])}"
          and not R.uncertain(both["reads"]["coda"][0][2])
          and not R.uncertain(both["reads"]["coda"][0][3]), bc)
    check("one member pinned -> 'partial': the first names its witness, the second is "
          "unpinned and keeps its residual reading set",
          oc["type"] == "partial"
          and [m["pinned"] for m in oc["members"]] == [True, False]
          and "witness" not in oc["members"][1]
          and not R.uncertain(one["reads"]["coda"][0][2])
          and R.uncertain(one["reads"]["coda"][0][3]), oc)
    check("no member pinned -> 'merged'",
          nc["type"] == "merged"
          and [m["pinned"] for m in nc["members"]] == [False, False], nc)

    # VERSIONS name the family's span rule and alignment, the ChannelSet,
    # the resource and the reading policy.
    v = rec["versions"]
    check("versions name the span rule, the aligner, the ChannelSet, the "
          "declaration digest and the reading policy",
          v["span_rule"]["locus"] == "any_token"
          and v["span_rule"]["anchor"] == "last_stressed"
          and v["span_rule"]["magnitude"] == "to_word_end"
          and v["align"] == "anchor" and v["channel_set"]
          and v["declaration"] and "readings" in v["policy"]
          and R.pair_channel_reads(st, na, nb, "word_start")["versions"][
              "align"] == "flush_left", dict(v))

    # IMMUTABLE: a caller cannot corrupt what the cache tells the next one.
    got = R.pair_channel_reads(st, a, b, "last_stressed")
    snapshot = (got["syllables"], tuple(got["reads"].items()))
    blocked = 0
    import operator
    for poke in (lambda: operator.setitem(got["syllables"][0][0], "coda", 1),
                 lambda: operator.setitem(got["reads"], "coda", ()),
                 lambda: operator.setitem(got["occurrences"][0], "line", 9),
                 lambda: operator.setitem(got["versions"], "align", "x")):
        try:
            poke()
        except TypeError:
            blocked += 1
    got["family"] = "mutated"
    again = R.pair_channel_reads(st, a, b, "last_stressed")
    # THE BOUND (BB8, #637 6533216090): least recently used out, and an
    # evicted record recomputes identically.
    bst = stream(lines)
    pairs = [(sp2, sp3) for sp2 in R.enumerate_spans(LS, bst)
             for sp3 in R.enumerate_spans(LS, bst) if sp2.idx < sp3.idx][:5]
    first_rec = R.pair_channel_reads(bst, *pairs[0], "last_stressed")
    saved = R.CHANNEL_READ_CACHE
    R.CHANNEL_READ_CACHE = 3
    try:
        for pa_, pb_ in pairs[1:]:
            R.pair_channel_reads(bst, pa_, pb_, "last_stressed")
        held_n = len(bst._channel_read_cache)
        again_rec = R.pair_channel_reads(bst, *pairs[0], "last_stressed")
    finally:
        R.CHANNEL_READ_CACHE = saved
    check("the cache is bounded per stream (3 of 5 records held under a "
          "bound of 3), and the evicted first record recomputes identically",
          held_n == 3 and again_rec == first_rec
          and again_rec["syllables"] == first_rec["syllables"], held_n)
    check("a returned record is read-only below the top level, and mutating "
          "the top level does not change a later call",
          blocked == 4 and again["family"] == "last_stressed"
          and (again["syllables"], tuple(again["reads"].items()))
          == snapshot, blocked)



def hiatus(r):
    """True when the reading's last stressed vowel is followed at once by an
    unstressed vowel (M AY1 AH0 L Z): the stressed syllable is open."""
    vs = [i for i, p in enumerate(r) if p[-1].isdigit()]
    st = [i for i in vs if r[i][-1] in "12"]
    return bool(st) and st[-1] + 1 < len(r) and r[st[-1] + 1][-1] == "0"


def hiatus_vowel(r):
    vs = [i for i, p in enumerate(r) if p[-1].isdigit() and p[-1] in "12"]
    return r[vs[-1]][:-1]


def open_final(r, vowel):
    """True when the reading ends on that stressed vowel itself."""
    return r[-1][:-1] == vowel and r[-1][-1] in "12"


def nsyl_of(r):
    return sum(1 for p in r if p[-1].isdigit())


def disputed(w):
    """A word whose lexicon readings differ in SYLLABLE COUNT so that the
    first-listed one fails to rhyme with an open syllable, while a later one
    (its stressed vowel followed at once by another vowel, M AY1 AH0 L Z)
    holds. -> that hiatus reading's stressed vowel, or None."""
    if not w.isalpha() or w not in PHONES:
        return None
    rs = readings(w)
    if len(rs) < 2 or hiatus(rs[0]) or len({r[0] for r in rs}) != 1:
        return None
    vs = {hiatus_vowel(r) for r in rs[1:] if hiatus(r)
          and nsyl_of(r) != nsyl_of(rs[0])}
    if len(vs) != 1:
        return None
    v = next(iter(vs))
    if any(open_final(r, v) for r in rs):
        return None
    # The merged stream holds every reading of the first one's syllable
    # count. Each must differ from the open syllable with a coda that is
    # certainly there: a bare R is read two ways by the two accents, so a
    # reading ending that way leaves the pair undecided, not False.
    for r in rs:
        if nsyl_of(r) == nsyl_of(rs[0]) and hiatus_vowel(r) == v:
            i = max(j for j, p in enumerate(r) if p[-1] in "12")
            rest = []
            for p in r[i + 1:]:
                if p[-1].isdigit():
                    break
                rest.append(p)
            if not rest or "R" in rest:
                return None
    return v


def rkey(phones):
    """A reading's rhyme part: from its last stressed vowel to its end."""
    vs = [i for i, p in enumerate(phones) if p[-1].isdigit()]
    st = ([i for i in vs if phones[i][-1] == "1"]
          or [i for i in vs if phones[i][-1] == "2"] or vs)
    return tuple(re.sub(r"\d", "", p) for p in phones[st[-1]:])


def svowel(phones):
    """The vowel of a reading's last stressed syllable (what an internal
    rhyme's anchors must share before anything else is compared)."""
    return rkey(phones)[0]


def writer_poem(t):
    """-> the cast of the writer-route test, or None: a poem of 16 lines, 10
    of them whole drawn lines and 6 of them built round the drawn words the
    contract's shapes need.

    D is a disputed word (see `disputed`); O and O2 end on D's open stressed
    vowel in one reading (O is the word the poem repeats: one word, so it cannot
    rhyme with itself; O2 stands once, away from the searched lines); K and S rhyme perfectly and S shares no stressed
    vowel with any reading of D; G starts on another consonant than D; W1
    and W2 start on the same consonant. Every other word is a filler."""
    cands = CL.draw_words(8, t, where=lambda w: disputed(w) is not None)
    for cand in cands:
        D = cand["word"]
        V = disputed(D)
        stressed = {x[:-1] for r in readings(D) for x in r if x[-1] in "12"}
        try:
            Os = [d["word"] for d in CL.draw_words(
                2, t, where=lambda w: mono(w) and ph(w)[-1] == V + "1")]
            pairs = CL.draw_word_pairs(
                8, t, "rhyme", where=lambda w: mono_closed(w))
            ks = [(k, s_) for k, s_ in pairs
                  if svowel(ph(s_)) not in stressed | {V}]
            first = {r[0] for r in readings(D)}
            Gs = CL.draw_words(
                1, t, where=lambda w: initial_consonant(w) and plain(w)
                and ph(w)[0] not in first
                and svowel(ph(w)) not in stressed | {V})
            for a in CL.draw_words(12, t, where=lambda w: initial_consonant(
                    w) and plain(w)):
                try:
                    b = CL.draw_words(
                        1, t, where=lambda w: initial_consonant(w)
                        and plain(w) and w != a["word"]
                        and ph(w)[0] == ph(a["word"])[0])
                except CL.PoolTooSmall:
                    continue
                break
            else:
                continue
        except CL.PoolTooSmall:
            continue
        if not ks:
            continue
        K, S = ks[0]
        G = Gs[0]["word"]
        O, O2 = Os
        W1, W2 = a["word"], b[0]["word"]
        taken = {D, K, S, G, W1, W2} | set(Os)
        # Lines 14, 15 and 16 are searched for ANY internal rhyme between
        # them, and two words can only rhyme when their last stressed
        # syllables share a vowel: so the fillers of those lines are drawn
        # with last stressed vowels no other word of them has (K and S
        # share one, but both end their lines; O repeats, which identity
        # rules out).
        used = {svowel(r) for r in readings(D)} | {
            svowel(ph(w)) for w in (O, K, S, G)}
        pool = fillers(120, t, taken)
        keyed = []
        for w in pool:
            if svowel(ph(w)) not in used:
                used.add(svowel(ph(w)))
                keyed.append(w)
            if len(keyed) == 7:
                break
        if len(keyed) < 7:
            continue
        fl = [w for w in pool if w not in keyed][:19]
        other = CL.lines(10, t, where=plain_line(4, 9))
        it, kt = iter(fl), iter(keyed)
        take = lambda n: [next(it) for _ in range(n)]
        keep = lambda n: [next(kt) for _ in range(n)]
        row = [None] * 16
        row[0] = take(4) + [O, take(1)[0], O, take(1)[0]]
        row[3] = take(1) + [W1] + take(1) + [W2] + take(4)
        row[4] = [O2] + take(6)
        row[13] = keep(1) + [O] + keep(3) + [K]
        row[14] = keep(1) + [D] + keep(1) + [G] + keep(1) + [O, S]
        row[15] = list(row[14])
        spare = iter(other)
        poem = [line_of(*r) if r is not None else next(spare) for r in row]
        return {"poem": poem, "D": D, "V": V, "K": K, "S": S, "G": G,
                "W1": W1, "W2": W2, "O": O, "O2": O2, "tried": cands.index(cand) + 1}
    return None


def test_writer_route_reads_every_shape():
    print("\n-- 9. the writer route searches readings the merged stream "
          "cannot hold (M-324) --")
    t = tag("writer_route")
    cast = writer_poem(t)
    check("a drawn word the lexicon reads in two syllable counts, with the "
          "words the shapes below need, was found", cast is not None)
    if cast is None:
        return
    drawn(**{k: v for k, v in cast.items() if k != "poem"}, poem=cast["poem"])
    poem, D = cast["poem"], cast["D"]
    rs = readings(D)
    hold_readings = [" ".join(r) for r in rs if hiatus(r)]

    def frost(first=False, lexicon=None):
        """The poem on the plain reader (a word whose readings differ in
        syllable count is left out of the stream) or, with `first`, read
        under its first-listed reading. -> (stream, build)."""
        from quality.phonology.eng import English
        from quality.revise import _relation_phonology
        ph_ = PHON
        if first and lexicon is None:
            # The grade's own relation reader reads it under the first.
            ph_ = _relation_phonology()
        elif first or lexicon is not None:
            ph_ = English(fallback=PHON.fallback, lexicon=lexicon,
                          syllable_disputes="first" if first else "refuse")
        build = R.cached_builder(lambda p: R.build_stream(
            poem, p, declaration={"language": "eng"}))
        return build(ph_), build

    IR = R.REGISTRY["internal rhyme"]
    st, build = frost(first=True)
    D_at = (14, 1)
    check("the repro: under its first reading the word is cut one syllable "
          "short of the open one, so the merged O ~ D is a confident False",
          R.pair_satisfies(IR, st, (14, 5), D_at) is False)
    check("...and the lexicon says it has a reading of another syllable "
          "count that the stream does not hold",
          R._unrepresented_tokens(st, {D_at, (14, 5)}) == {D_at})
    O_at = [(0, 4), (0, 6), (4, 0), (13, 1), (14, 5), (15, 5)]
    Ds = [(14, 1), (15, 1)]
    got = {(a, m): R.pair_satisfies_any(IR, st, a, m, build)
           for a in O_at for m in Ds}
    check("pair_satisfies_any: all 12 open-word ~ D pairs hold, each on the "
          "witness of a reading whose stressed syllable is open",
          all(v[0] is True and any(f"{D} = {h}" in v[1]
                                   for h in hold_readings)
              for v in got.values()),
          str({k: v for k, v in got.items() if v[0] is not True}))
    for first in (True, False):
        s2, b2 = frost(first=first)
        res = {p: R.resolve_line_pair(IR, s2, p, b2)[0]
               for p in ((14, 15), (14, 16), (15, 16))}
        check(f"resolve_line_pair ({'first reading' if first else 'plain'} "
              f"reader): lines 14~15, 14~16, 15~16 hold (O ~ D)",
              all(v is True for v in res.values()), res)

    # READING ORDER: the same answer whichever reading the lexicon lists
    # first, though the merged stream then holds the other shape.
    import lyric_harness as LH

    class Reversed(LH.Lexicon):
        def pronunciation_variants(self, word):
            got = super().pronunciation_variants(word)
            return list(reversed(got)) if word.lower() == D else got

    rlex = Reversed()
    s3, b3 = frost(first=True, lexicon=rlex)
    check("reading-order independence: with the word's readings listed the "
          "other way round, both APIs still hold O ~ D",
          R.pair_satisfies_any(IR, s3, (14, 5), D_at, b3)[0] is True
          and R.resolve_line_pair(IR, s3, (14, 15), b3)[0] is True)

    # THE CAP: the open word has one reading and D several, so the search is
    # over D's readings in the lexicon's order; the first reading fails.
    # The boundary is the smallest cap that reaches a reading that holds.
    by_cap = {}
    for cap in range(1, len(rs) + 2):
        by_cap[cap] = R.pair_satisfies_any(IR, st, (14, 5), D_at, build,
                                           cap=cap)
    enough = min((c for c, v in by_cap.items() if v[0] is True), default=None)
    check("cap boundary: a cap that stops short of the first reading that "
          "holds leaves the search incomplete -> undecided (None), never "
          "False; the first cap that reaches it -> True",
          enough is not None and enough >= 2 and all(
              by_cap[c][0] is None for c in range(1, enough)),
          {c: v[0] for c, v in by_cap.items()})
    st_r, b_r = frost(first=True)
    lp1 = R.resolve_line_pair(IR, st_r, (14, 15), b_r, cap=1)[0]
    check("...and resolve_line_pair under a cap the search exceeds is "
          "undecided, not False", lp1 is None, lp1)
    S_at = (14, 6)
    sl2 = R.pair_satisfies_any(IR, st, S_at, D_at, build, cap=len(rs) + 1)
    sl1 = R.pair_satisfies_any(IR, st, S_at, D_at, build, cap=1)
    check("a word that shares no stressed vowel with D holds under no "
          "reading: False after the complete search, undecided when the cap "
          "cuts it short", sl2[0] is False and sl1[0] is None, (sl2, sl1))

    # CONTROLS: pairs over words the stream holds whole do not move.
    PR, AL_ = R.REGISTRY["perfect rhyme"], R.REGISTRY["alliteration"]
    check("control: perfect rhyme holds between two words that rhyme "
          "perfectly, and the open word ~ D does not (the readings that "
          "reach it leave an overhang or a coda perfect rhyme forbids)",
          R.pair_satisfies_any(PR, st, (13, -1), (14, -1), build)[0] is True
          and R.pair_satisfies_any(PR, st, (14, 5), D_at, build)[0]
          is False)
    check("control: alliteration holds between two words that start on one "
          "consonant and not between D and a word that starts on another, "
          "before and after the search",
          R.pair_satisfies_any(AL_, st, (3, 1), (3, 3), build)[0] is True
          and R.pair_satisfies_any(AL_, st, D_at, (14, 3), build)[0]
          is False)
    check("a pair with no word the stream cannot hold answers its merged "
          "verdict with no search",
          R._unrepresented_tokens(st, {(3, 1), (3, 3)}) == set())


def two_lengths(w):
    """A word of letters whose readings in the lexicon differ in syllable
    count (fire: one syllable or two)."""
    return w.isalpha() and len({nsyl_of(r) for r in readings(w)}) > 1


def one_inside(line):
    """Exactly one word of two lengths in the line, with a word either side."""
    ws = CL.words_of(line)
    at = [i for i, w in enumerate(ws) if two_lengths(w)]
    return len(at) == 1 and 0 < at[0] < len(ws) - 1


def test_the_grade_reads_a_word_of_two_lengths():
    print("\n-- 9b. the grade reads a word whose readings differ in syllable "
          "count; it is not skipped (owner ruling 2026-12-07: any "
          "pronunciation works) --")
    from quality.revise import (Reviser, relation_phonology_for,
                                _relation_phonology)
    GRADE = _relation_phonology()
    check("every grade route reads through the one relation reader, which "
          "reads such a word under its first-listed reading: the Reviser's, "
          "a plain lexicon's, no lexicon's, and a --voices lexicon's",
          GRADE.syllable_disputes == "first"
          and Reviser(lex=LEX)._relation_phonology() is GRADE
          and relation_phonology_for(None) is GRADE
          and relation_phonology_for(LEX) is GRADE
          and relation_phonology_for(lyric_harness.Lexicon(
              strip_parens=False)).syllable_disputes == "first",
          GRADE.syllable_disputes)
    check("the registered reader, which meter and structures read through, "
          "still refuses such a word (they are not part of the ruling)",
          PHON.syllable_disputes == "refuse", PHON.syllable_disputes)
    t = tag("two_lengths")
    base = plain_line(5, 10)
    lines = CL.lines(12, t, where=lambda l: base(l) and one_inside(l))
    drawn(lines=lines)
    kept, held, over = 0, [], []
    for line in lines:
        ws = CL.words_of(line)
        d = next(i for i, w in enumerate(ws) if two_lengths(w))
        old = R.build_stream([line], PHON, declaration={"language": "eng"})
        new = R.build_stream([line], GRADE, declaration={"language": "eng"})
        # CONTROL: the registered reader leaves the word out, and the units
        # either side of it then stand next to each other in the stream.
        toks = [w.lower() for w in old.lexical_tokens[0]]
        gone = [ti for _, ti, _ in old.unreadable]
        if toks != ws or gone != [d]:
            over.append((line, "tokens or refusals differ from the draw"))
            continue
        left, right = old.tokens[(0, d - 1)][-1], old.tokens[(0, d + 1)][0]
        if right != left + 1:
            over.append((line, "its neighbours are not adjacent"))
            continue
        kept += 1
        units = new.tokens.get((0, d), ())
        nl, nr = new.tokens[(0, d - 1)][-1], new.tokens[(0, d + 1)][0]
        held.append((ws[d], not new.unreadable
                     and len(units) == nsyl_of(readings(ws[d])[0])
                     and bool(units) and nl < units[0] and units[-1] < nr))
    for line, why in over:
        print(f"          passed over ({why}): {line}")
    check("CONTROL: on most drawn lines the registered reader leaves the word "
          "out and its neighbours read as adjacent", kept >= 8,
          f"{kept} of {len(lines)}")
    check("the grade's reader holds the word, with as many syllables as its "
          "first-listed reading, between its neighbours",
          kept > 0 and all(ok for _, ok in held),
          [w for w, ok in held if not ok])


def test_initial_span_refusal_rechecks_other_lengths():
    """A whole alternate reading can supply a missing final unstressed span."""
    from quality.revise import Reviser, _relation_phonology
    from quality.schemes import mandate
    name = "syllabic rhyme"
    schema = R.REGISTRY[name]
    printer = _relation_phonology()
    families = collections.defaultdict(set)
    for word, entry in LEX.entries.items():
        if not word.isalpha() or len(entry) < 2:
            continue
        prons = LEX.pronunciation_variants(word)
        first = lyric_harness.syllabify(prons[0])
        if len(first) != 1 or not first[0]["stress"]:
            continue
        for raw in prons[1:]:
            ss = lyric_harness.syllabify(raw)
            if len(ss) > 1 and ss[-1]["stress"] == 0:
                families[(ss[-1]["nucleus"], tuple(ss[-1]["coda"]))].add(word)
    eligible = sorted(tuple(sorted(ws)) for ws in families.values() if len(ws) >= 2)
    rng = random.Random(f"{CL.seed()}/{tag('span-alternate')}")
    lines = rng.sample(rng.choice(eligible), 2)
    drawn(lines=lines)
    pair, ends = (1, 2), (-1, -1)
    req, bound = {pair}, {pair: ends}
    build = lambda ph: R.build_stream(lines, ph, declaration={"language": "eng"})
    st = build(printer)
    initial = R.line_pairs_for(schema, st, requested_pairs=req, bound=bound)
    check("the readable first stream genuinely lacks the schema's spans",
          not st.unreadable and isinstance(initial, R.Refusal)
          and initial.kind == "span", initial)
    yes, witness = R.resolve_line_pair(schema, st, pair, build, bound=ends)
    check("a whole alternate reading supplies both bound spans", yes is True and bool(witness), witness)
    check("an exhausted cap stays undecided without a witness",
          R.resolve_line_pair(schema, st, pair, build, cap=1, bound=ends) == (None, None))
    check("the trial shortcut defers a recoverable span to the native search",
          not R._reading_search_open(schema, st, pair, bound=ends))
    control = CL.draw_words(1, tag("span-negative"),
                            where=lambda w: bool(readings(w)) and
                            all(nsyl_of(r) == 1 for r in readings(w)))[0]["word"]
    negative = [lines[0], control]
    def negative_build(ph):
        return R.build_stream(negative, ph, declaration={"language": "eng"})
    negative_stream = negative_build(printer)
    refusal = R.line_pairs_for(schema, negative_stream, requested_pairs=req, bound=bound)
    check("a recoverable span can fail under every compatible reading",
          isinstance(refusal, R.Refusal) and refusal.kind == "span"
          and not R._reading_search_open(schema, negative_stream, pair, bound=ends)
          and R.resolve_line_pair(schema, negative_stream, pair, negative_build,
                                  bound=ends) == (False, None))
    raw = R.whole_vocabulary_pairs(lines, printer, requested_pairs=req,
                                  schemas={name}, bound=bound)
    listed = raw.listed(req)
    check("whole-vocabulary listing retains the pair and its reading witness",
          name in raw.undecided.get(pair, ())
          and listed.get(pair) == [name]
          and listed.readings[pair][name] == witness
          and name not in listed.refused)
    missing = R.REGISTRY["epistrophe / radif"]
    refusal = R.line_pairs_for(missing, st, requested_pairs=req, bound=bound)
    check("an independently missing capability remains refused",
          isinstance(refusal, R.Refusal) and "refrain_tail" in refusal.missing
          and R._reading_search_open(missing, st, pair, bound=ends)
          and R.resolve_line_pair(missing, st, pair, build, bound=ends) == (None, None))
    bad = [lines[0], CL.nonword(tag("span-unreadable"))]

    def unread_build(ph):
        return R.build_stream(bad, ph, declaration={"language": "eng"})

    unread = unread_build(printer)
    check("an unreadable bound endpoint is not supplied by the other line",
          bool(unread.unreadable)
          and R.resolve_line_pair(schema, unread, pair, unread_build,
                                  bound=ends) == (None, None)
          and not R.whole_vocabulary_pairs(bad, printer, requested_pairs=req,
                                           schemas={name}, bound=bound).listed(req))
    want = "schema:" + name
    grade = Reviser().grade(lines, mandate("AA", n_lines=2, default_relation=want))
    check("named native grade judges, credits and discloses the alternate",
          grade["pairs_judged"] == 1 and grade["pairs_refused"] == 0
          and not grade["violations"]
          and grade["verdicts"][0]["satisfied_by"] == [want]
          and grade["verdicts"][0].get("readings", {}).get(want) == witness,
          grade["refusals"])


def test_alternate_length_does_not_keep_a_failed_pair_open():
    from unittest.mock import patch
    from quality.revise import Reviser, _relation_phonology
    from quality.schemes import mandate

    name = "Kalevala alliteration (strong)"
    pair = (1, 2)
    bound = {pair: (-1, -1)}
    words = CL.draw_words(12, tag("alternate-failure"), where=two_lengths)
    controls = CL.draw_words(12, tag("alternate-control"),
                             where=lambda w: w.isalpha() and len(readings(w)) == 1)
    grader = Reviser()
    groups = mandate("AA", n_lines=2)
    for word, control in zip(words, controls):
        lines = [word["word"], control["word"]]
        listing = R.whole_vocabulary_pairs(lines, _relation_phonology(),
                                            requested_pairs={pair}, bound=bound)
        if listing.get(pair) or name not in listing.undecided.get(pair, ()):
            continue
        stream0, build = listing._resolve_ctx()
        native = R.resolve_line_pair(R.REGISTRY[name], stream0, pair, build,
                                     bound=bound[pair])
        if native != (False, None):
            continue
        expected = grader.grade(lines, groups, _verdicts_only=True)
        if not expected["violations"] or expected["pairs_refused"]:
            continue
        drawn(lines=lines)
        # The ordinary grade has already memoised the native answer. Exercise
        # the trial-grade shortcut on a cold pair, as for a newly edited draft.
        with patch.dict(R._RESOLVE_MEMO, clear=True):
            check("a failed bound Kalevala pair needs the native search",
                  not listing.can_stay_open(pair, [name]))
            actual = grader.grade(lines, groups, _verdicts_only=True,
                                  _moot={(1, 2, 0)})
        check("the moot trial grades the failed obligation as a violation",
              actual["violations"] == expected["violations"]
              and actual["pairs_judged"] == 1 and actual["pairs_refused"] == 0)
        return
    check("draw found a bound alternate-length pair that fails its obligation", False)


def test_cached_builder_reads_the_current_declaration():
    from quality.phonology.eng import English

    word = CL.draw_words(1, tag("mutable-reader"), where=two_lengths)[0]["word"]
    drawn(word=word)
    reader = English(syllable_disputes="refuse")
    def build(phon):
        return R.build_stream([word], phon, declaration={"language": "eng"})
    cached = R.cached_builder(build)
    initial = cached(reader)
    reader.syllable_disputes = "first"
    actual = cached(reader)
    fresh = build(reader)
    check("the changed native declaration reads the previously refused word",
          bool(initial.unreadable) and not fresh.unreadable and bool(fresh.units)
          and actual.units == fresh.units and actual.unreadable == fresh.unreadable)
    check("the same current declaration reuses its stream", cached(reader) is actual)


def test_cached_builder_is_bounded():
    """The memo keeps at most `cap` streams, least recently used out, and an
    evicted combination rebuilds identically (the EA-R capacity witness kept
    50,895 streams alive through an unbounded memo, 2026-10-31)."""
    print("§10 cached_builder is bounded")
    built = []

    class P:
        def __init__(self, n):
            self.n = n

        def declaration(self):
            return {"n": self.n}

    def build(p):
        built.append(p.n)
        return ("stream", p.n)
    get = R.cached_builder(build, cap=3)
    for n in range(10):
        get(P(n))
    check("the memo never holds more than cap streams", len(get.memo) == 3)
    check("it keeps the most recent ones",
          list(get.memo) == [json.dumps({"n": n}) for n in (7, 8, 9)])
    before = len(built)
    check("a recent combination is reused, not rebuilt",
          get(P(9)) == ("stream", 9) and len(built) == before)
    check("an evicted combination rebuilds identically",
          get(P(0)) == ("stream", 0) and len(built) == before + 1)
    check("the default cap is the module constant",
          R.CACHED_BUILDER_CAP == 256)
    # Least recently USED, not first in: a hit on the oldest resident keeps
    # it, and the next insert evicts the one after it (3PO, #637 6536326177).
    lru = R.cached_builder(build, cap=3)
    for n in (7, 8, 9):
        lru(P(n))
    lru(P(7))
    lru(P(10))
    check("a hit refreshes the oldest resident, so the next one is evicted",
          list(lru.memo) == [json.dumps({"n": n}) for n in (9, 7, 10)])


if __name__ == "__main__":
    for fn in (test_both_present, test_declarations, test_assonance,
               test_consonance, test_alliteration, test_pruning_is_sound,
               test_planner, test_pair_channel_reads,
               test_writer_route_reads_every_shape,
               test_the_grade_reads_a_word_of_two_lengths,
               test_initial_span_refusal_rechecks_other_lengths,
               test_alternate_length_does_not_keep_a_failed_pair_open,
               test_cached_builder_reads_the_current_declaration,
               test_cached_builder_is_bounded):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all connection-schema checks pass")
