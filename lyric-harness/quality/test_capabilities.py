#!/usr/bin/env python3
"""Regressions for the DECLARED-COORDINATE CONSTRUCTORS — the seven
capabilities that stood between `quality/relations.REGISTRY`'s schemas and a
judge (77 on 2026-08-22), closed 2026-08-22 on the owner's ruling "all 77, no exceptions". The
registry now holds ~~77~~ ~~78~~ ~~80~~ 79 (M-40, a61fe4e69); §8 counts it as
`len(R.REGISTRY)`.

WHAT EVERY SECTION HERE ASSERTS, and it is the same shape each time because
the shape is the point:

  1. UNDECLARED, THE SCHEMA REFUSES — and refuses NAMING the capability, not
     returning an empty result. "Nobody asked about the beat of this draft"
     and "this draft has no offbeat rhymes" are different answers and doctrine
     20 forbids spelling them the same.
  2. DECLARED, THE SCHEMA ANSWERS — and the answer is SELECTIVE, i.e. the
     constructor supplied evidence rather than a rubber stamp. Two schemas in
     this registry (`trite rhyme`, which came out 2026-11-22 by the owner's
     ruling, and `offbeat internal rhyme`) carried a bare
     `requires=` gate and NOTHING that read the resource, so stamping the
     capability would have fired them on every rhyme in the draft —
     `relations.UNPROVIDABLE` predicted that in as many words. Each now has a
     predicate, and §7 is the check that would catch a regression to a stamp.
  3. NOTHING IS INFERRED. Every one of these is a DECLARATION: the writer,
     the editor or the scanner says it. Where this repo could have guessed —
     a stub resolver, a sense inventory, a beat from the meter — it does not,
     and the measurements behind those refusals are quoted at each site.
"""

import collections
import functools
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from quality import relations as R                          # noqa: E402
from quality import schema_witnesses as SW                  # noqa: E402
from quality.phonology import get as get_phon, Syllable     # noqa: E402
from quality.declared_inputs import PeriodPhonology         # noqa: E402
from quality import corpus_lines as CL                      # noqa: E402
import lyric_harness as lh                                  # noqa: E402

# THE OWNER'S RULE (1 Dec 2026): no typed song text in a test. Every line,
# word and rhyme pair this file's fixtures need is DRAWN by seed from the
# song collection through `quality/corpus_lines.py` (one tag per test), and
# the seed is printed on every failing check so a failure replays exactly
# (`LYRIC_DRAW_SEED=<n> python3 quality/test_capabilities.py`). What stays
# typed is placeholders, the `&c.` stub mark itself, schema names and
# nonsense fixtures; the one real poem the sourced-table section grades
# arrives by import (`ST.TONAL_WITNESS`) and is never quoted here.

FAILURES = []


def check(label, ok, evidence=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if evidence:
        print(f"          {evidence}")
    if not ok:
        print(f"          [draw seed {CL.seed()}]")
        FAILURES.append(label)


#: Every drawn line is a plain, dictionary-readable line of 4-10 words, so a
#: fixture is never made of a stray stage direction or an unreadable word.
_PLAIN_LINE = CL.filter_from(words="4-10", letters=True, is_readable=True)


def _BASE_FILTER(line):
    # No hyphen: the engine reads `to-day` as one token, so the last word
    # the dictionary reads (`day`) would not be the one the engine sees.
    return "-" not in line and _PLAIN_LINE(line)


@functools.lru_cache(maxsize=1)
def _base_lines():
    return frozenset(l for _, ls in CL.collection() for l in ls
                     if _BASE_FILTER(l))


def BASE(line):
    """The lines every draw here starts from (computed once, so the many
    draws of one run do not each re-read the whole collection)."""
    return line in _base_lines()


def _and(*fs):
    return lambda x: all(f(x) for f in fs)


def _last(line):
    return CL.words_of(line)[-1]


@functools.lru_cache(maxsize=1)
def _one_reading():
    """-> the words the staged dictionary holds with ONE pronunciation. A
    word with two (a homograph) rhymes with different partners depending on
    the reading, so an eye-rhyme fixture, whose whole point is that the
    sounds differ, takes only words with one."""
    seen, many = set(), set()
    with open(os.path.join(CL.ROOT, "cmudict.dict"), encoding="utf-8") as f:
        for raw in f:
            head = raw.split(" ", 1)[0]
            w = re.sub(r"\(\d+\)$", "", head)
            (many if w in seen else seen).add(w)
    return frozenset(seen - many)


def _eye_word(w):
    """True for a word the dictionary reads with ONE pronunciation whose LAST
    syllable carries the main stress: its spelled rime is then the rime of
    the rhyming syllable, and an eye-rhyme fixture is not fooled by an
    unstressed suffix."""
    ph = CL.cmudict().get(w)
    if not ph or w not in _one_reading():
        return False
    vowels = [p for p in ph if p[-1].isdigit()]
    return bool(vowels) and vowels[-1][-1] == "1"


def _plain_end(line):
    """True when the engine reads the line's last word in ONE way. A word it
    holds with two readings (a vowel left open between two) makes a pair
    UNDECIDED rather than found or not found, which is the engine's honest
    answer and not what these fixtures test, so they draw lines it reads
    plainly."""
    st = _stream([line])
    last = max(u.token for u in st.units)
    return all(isinstance(u.syl.nucleus, str) and isinstance(u.syl.onset,
                                                             tuple)
               for u in st.units if u.token == last)


def _stream(lines):
    return R.build_stream(lines, get_phon("eng"),
                          declaration={"language": "eng"})


def _pairs(st, name):
    return R.line_pairs_for(R.REGISTRY[name], st)


def _refused(out, cap):
    return isinstance(out, R.Refusal) and cap in (out.missing or ())


def _rng(tag):
    return random.Random(f"{CL.seed()}/{tag}/order")


@functools.lru_cache(maxsize=1)
def _survey():
    """-> (files each last word ends a BASE line in, {spelled rime:
    {stressed vowels: files}}): one pass over the collection, from which a
    test picks a word that ends lines in enough files to be drawn."""
    ends = collections.defaultdict(set)
    eye = collections.defaultdict(lambda: collections.defaultdict(set))
    for name, ls in CL.collection():
        for l in ls:
            if not BASE(l):
                continue
            w = _last(l)
            ends[w].add(name)
            k = CL.end_key(l, "assonance")
            if k and _eye_word(w):
                eye[lh.spelled_rime(w)][k[:1]].add(name)
    return ends, eye


def _frequent_ends():
    """-> the sorted words that end BASE lines in at least 2x MIN_FILES
    files, so a draw of lines ending on one of them is never refused."""
    ends, _ = _survey()
    return sorted(w for w, f in ends.items()
                  if len(f) >= 2 * CL.MIN_FILES and w in CL.cmudict())


def _lines_ending(w, n, tag, where=BASE):
    """-> n lines of different files whose LAST word is `w` and which hold
    it once."""
    return CL.lines(n, tag, where=_and(
        where, lambda l: _last(l) == w and CL.words_of(l).count(w) == 1))


def _family_draft(tag):
    """-> four BASE lines on one stressed vowel V: lines 1 and 4 end in a
    T-coda rhyme (two different words), line 2 in a K coda (another stop),
    line 3 in an N coda (a nasal). Judged on the dictionary's phones, not
    the engine's. The vowel is the first of a seeded order whose four pools
    each span enough files."""
    vowels = ["AE", "AA", "AH", "AO", "EH", "IH", "IY", "UW", "OW", "AY",
              "EY", "AW"]
    _rng(tag).shuffle(vowels)
    for v in vowels:
        def key(coda):
            return lambda l: CL.end_key(l, "rhyme") == (v, coda)
        try:
            ts = CL.draw_pairs(24, tag + "/T", "rhyme",
                               where=_and(BASE, key("T")))
            ks = CL.lines(24, tag + "/K", where=_and(BASE, key("K")))
            ns = CL.lines(24, tag + "/N", where=_and(BASE, key("N")))
        except CL.PoolTooSmall:
            continue
        # The engine's own judgement is the precondition: the T pair must
        # be a perfect rhyme AS THE ENGINE reads it, and every end word a
        # plain reading; the claims under test (the stop endings join the
        # family, the nasal does not) are then the dictionary's alone.
        for one, four in ts:
            if (_plain_end(one) and _plain_end(four) and _pairs(
                    _stream([one, four]), "perfect rhyme")
                    == frozenset({(1, 2)})):
                break
        else:
            continue
        two = next((l for l in ks if _plain_end(l)), None)
        three = next((l for l in ns if _plain_end(l)), None)
        if two and three:
            return [one, two, three, four]
    raise CL.PoolTooSmall(f"{tag}: no vowel with T, K and N pools")


def _eye_pairs(tag):
    """-> a generator of candidate pairs of BASE lines whose last words share
    a spelled rime (the engine's own `spelled_rime`) and read with different
    stressed vowels by the DICTIONARY (one reading each, the last syllable
    stressed): eye rhymes by the dictionary, candidates for the engine's
    own judgement, which also reads vowels the dictionary spells two ways."""
    _, eye = _survey()
    options = sorted((r, v) for r, vs in eye.items() if len(r) >= 2
                     for v, f in vs.items() if len(f) >= 2 * CL.MIN_FILES
                     and len(set().union(*[g for u, g in vs.items()
                                           if u != v] or [set()]))
                     >= 2 * CL.MIN_FILES)
    _rng(tag).shuffle(options)
    for r, v in options:
        def rime(l):
            return (lh.spelled_rime(_last(l)) == r
                    and _eye_word(_last(l)))

        def vowel(l):
            return CL.end_key(l, "assonance")[:1]
        try:
            a = CL.lines(1, tag + "/first", where=_and(
                BASE, rime, lambda l: vowel(l) == v))[0]
            b = CL.lines(1, tag + "/second", where=_and(
                BASE, rime, lambda l: vowel(l) != v))[0]
        except CL.PoolTooSmall:
            continue
        yield a, b


def test_orthography():
    print("\n1. `orthography` — eye rhyme")
    # Two drawn lines whose last words are spelled alike and read with
    # different vowels: a rhyme to the eye, not to the ear.
    # THE ENGINE'S OWN JUDGEMENT is the last filter (a vowel the dictionary
    # spells two ways can be one the engine hears as a rhyme): draw several
    # candidates and take the first the engine hears as an eye rhyme and NOT
    # as a perfect rhyme.
    for a, b in _eye_pairs("test_orthography/eye_pair"):
        d = [a, b]
        probe = _stream(d)
        R.declare_orthography(probe, lh.spelled_rime)
        if (_pairs(probe, "eye rhyme") == frozenset({(1, 2)})
                and _pairs(_stream(d), "perfect rhyme") == frozenset()):
            break
    else:
        raise AssertionError("no drawn pair is an eye rhyme and no perfect "
                             f"rhyme (seed {CL.seed()})")
    st = _stream(d)
    check("undeclared, `eye rhyme` REFUSES naming the surface",
          _refused(_pairs(st, "eye rhyme"), "orthography"))
    R.declare_orthography(st, lh.spelled_rime)
    check("declared, it answers — and finds the drawn pair, which is a rhyme "
          "to the EYE and not to the ear",
          _pairs(st, "eye rhyme") == frozenset({(1, 2)}),
          f"{_pairs(st, 'eye rhyme')} for {d}")


def test_delivery():
    print("\n2. `delivered` / `sung` — the surfaces called unobtainable")
    # THE ENGINE'S OWN JUDGEMENT is what the fixture needs: a first line
    # whose last word ends on an UNSTRESSED syllable on the page (the one a
    # delivery can force to take the stress). The dictionary cannot say how
    # the engine syllabifies it, so draw several candidates and take the
    # first the engine reads that way.
    tag = "test_delivery/unstressed_end"
    second = CL.lines(1, tag + "/second", where=BASE)[0]
    word = None
    for first in CL.lines(40, tag + "/first", where=BASE):
        w = _last(first)
        probe = [(u.tok_syl, u.syl.prominence) for u in _stream(
            [first, second]).units if u.line == 0 and u.token_text.lower() == w]
        if len(probe) > 1 and probe[-1][1] == 0:
            word = w
            break
    d = [first, second]
    check("a drawn line ends on a word the engine reads with an unstressed "
          "last syllable (a fixture, found by drawing)", word is not None)
    st = _stream(d)
    check("undeclared, `wrenched rhyme` REFUSES naming `delivered`",
          _refused(_pairs(st, "wrenched rhyme"), "delivered"))
    before = [(u.tok_syl, u.syl.prominence) for u in st.units
              if u.line == 0 and u.token_text.lower() == word]
    R.declare_delivery(st, {word: {"prominence": 1}})
    after = [(u.tok_syl, u.syl.prominence)
             for u in st.alt["delivered"].units
             if u.line == 0 and u.token_text.lower() == word]
    check("the override LANDS on the rhyme-bearing syllable and the PAGE is "
          "untouched — a delivery re-voices, it does not rewrite",
          before != after and before[-1][1] == 0 and after[-1][1] == 1,
          f"page {before} -> delivered {after}")
    check("...and the schema then judges instead of refusing",
          not isinstance(_pairs(st, "wrenched rhyme"), R.Refusal))
    R.declare_delivery(st, {}, name="sung")
    check("`sung` is the same constructor under the other name",
          st.supply("sung").state == "present")
    try:
        R.declare_delivery(st, {"x": {"tempo": 3}})
        ok = False
    except R.NoReferent as e:
        ok = "deliverable" in str(e)
    check("a field that is not deliverable REFUSES — a delivery re-voices "
          "prominence/nucleus/coda/moras and never invents a syllable", ok)


def test_stub_resolution():
    print("\n3. `stub_resolution` — refrain by reference")
    # A chorus line drawn from the collection, two other lines that do not
    # open like it, and the stub: the chorus's first five words and the
    # `&c.` mark (the mark is the editorial convention, not song text).
    tag = "test_stub_resolution/refrain"

    def _opens_with_words(n):
        return lambda l: (len(l.split()) >= n + 2
                          and all(re.fullmatch(r"[A-Za-z]+", w)
                                  for w in l.split()[:n]))

    chorus = CL.lines(1, tag + "/chorus", where=_and(
        BASE, _opens_with_words(5)))[0]
    head = lambda l: R.tokenise(l)[0].lower()               # noqa: E731
    others = CL.lines(2, tag + "/others", where=_and(
        BASE, lambda l: head(l) != head(chorus)))
    stub = " ".join(chorus.split()[:5]) + ", &c."
    d = [chorus, others[0], others[1], stub]
    st = _stream(d)
    check("undeclared, `refrain by reference` REFUSES naming the resolution",
          _refused(_pairs(st, "refrain by reference"), "stub_resolution"))
    st = _stream(d)
    R.declare_stub_resolution(st, {3: (0, 2)})
    check("declared, the stub line resolves and the schema finds it — L4 "
          "stands for the chorus at L1-L2 and now MATCHES L1",
          _pairs(st, "refrain by reference") == frozenset({(1, 4)}),
          str(_pairs(st, "refrain by reference")))
    # THE DERIVED HALF — the 18.7% that resolve uniquely.
    st3 = _stream(d)
    rep = R.search_stub_resolution(st3, is_stub=lh.is_chorus_stub)
    check("`search_stub_resolution` resolves the UNAMBIGUOUS stub with "
          "nothing declared — the incipit matches exactly one earlier line",
          rep["resolved"] == {3: (0, 1)} and not rep["ambiguous"],
          str({k: rep[k] for k in ("stubs", "resolved", "ambiguous",
                                   "unmatched")}) + f" for {d}")
    R.declare_stub_resolution(st3, rep["resolved"])
    check("...and the schema then finds the reference, so the derivation and "
          "the declaration COMPOSE — they are the same map, and the "
          "declaration wins where both speak",
          _pairs(st3, "refrain by reference") == frozenset({(1, 4)}),
          str(_pairs(st3, "refrain by reference")))
    check("the span it returns is ONE LINE, not a guessed chorus length — a "
          "stub stands for a whole chorus and the incipit finds only its "
          "FIRST line; widening it would be inventing the edition's "
          "judgement, which is the thing BLOCKERS says cannot be made here",
          rep["resolved"][3] == (0, 1))

    # NO INCIPIT IS NOT NO MATCH, and the two were one field until 2026-08-23.
    # A bare `&c.` tokenises to a single `c`: it names no line, so incipit
    # matching is not a method that FAILS on it, it is a method that does not
    # APPLY. Counting them together inflated the miss rate — the same
    # doctrine-20 collapse this whole campaign is about, committed in fresh
    # code and caught by measuring the corpus instead of quoting a number.
    st4 = _stream(d + ["&c."])
    rep4 = R.search_stub_resolution(st4, is_stub=lh.is_chorus_stub)
    check("a bare `&c.` is NO_INCIPIT, not a miss — the method does not "
          "apply to it, and that is a third answer",
          rep4["no_incipit"] == [4] and not rep4["unmatched"],
          str({k: rep4[k] for k in ("stubs", "resolved", "unmatched",
                                    "no_incipit")}))
    check("...and the tokeniser is this module's own, so punctuation does "
          "not decide a match: the stub's fifth word, printed before a comma "
          "and the mark, is still a token of its own, which a `str.split()` "
          "fallback got wrong",
          chorus.split()[4].lower() in [t.lower() for t in R.tokenise(stub)],
          f"{stub!r}")

    # THE INCIPIT LENGTH IS NO LONGER A CONSTANT, and the resolution carries
    # WHICH length decided it. ~~STUB_INCIPIT_WORDS = 3~~ was declared with a
    # story and never measured; the measurement (in the function's own
    # docstring) shows no single length is right, because a short incipit
    # reaches more stubs and a long one carries more evidence.
    check("the resolution records its EVIDENCE — the incipit length that "
          "decided it — so a five-word match and a two-word one are not "
          "reported as the same claim",
          rep["evidence"].get(3) == 5,
          f"evidence {rep['evidence']}, lengths tried {rep['lengths_tried']}")
    check("...and it resolves at the LONGEST length the stub can form, not "
          "at a fixed one: this stub carries five words and is decided on "
          "five, having never needed the fallback",
          rep["lengths_tried"] == (5, 4, 3, 2)
          and max(rep["evidence"].values()) == 5)
    check("a caller may still pin ONE length, which is what the measurement "
          "sweep in the docstring was run with",
          R.search_stub_resolution(_stream(d), is_stub=lh.is_chorus_stub,
                                   incipit=3)["lengths_tried"]
          == (3,))
    # THE PROPERTY THE CORPUS MEASUREMENT FOUND, asserted as a property
    # rather than as a corpus number: longest-first can never resolve FEWER
    # than a fixed length, because every fixed length is one of the rungs it
    # falls through. On the corpus it resolved 469 of 989 against the best
    # fixed length's 363; here it is checked on a fixture so the suite does
    # not depend on the corpus being present.
    # A FIXTURE THAT DISCRIMINATES. The first version of this check ran on
    # `d` above, where every strategy resolves the same single stub —
    # `longest-first 1; fixed 2:1, 3:1, 4:1, 5:1` — so it passed and proved
    # nothing. That is the same can-only-pass shape found twice already this
    # session (test_homeoteleuton §5, test_verbs §6), committed in a check
    # written to guard against exactly it.
    #
    # A stub of three words and the mark tokenises to four tokens ending in
    # the mark's `c`, so:
    #   at 5 words it has NO INCIPIT; at 4 the `c` blocks the match against
    #   the chorus's own fourth word; at 3 its three words match uniquely.
    # Fixed-5 and fixed-4 therefore resolve NOTHING and longest-first
    # resolves it on the 3-word rung.
    tag = "test_stub_resolution/discriminating"
    chorus3 = CL.lines(1, tag + "/chorus", where=_and(
        BASE, _opens_with_words(3),
        lambda l: len(R.tokenise(l)) > 3
        and R.tokenise(l)[3].lower() != "c"))[0]
    other3 = CL.lines(1, tag + "/other", where=_and(
        BASE, lambda l: head(l) != head(chorus3)))[0]
    disc = [chorus3, other3, " ".join(chorus3.split()[:3]) + ", &c."]
    def _resolve(**kw):
        return R.search_stub_resolution(_stream(disc),
                                        is_stub=lh.is_chorus_stub, **kw)

    _lf = len(_resolve()["resolved"])
    _fixed = {w: len(_resolve(incipit=w)["resolved"]) for w in (2, 3, 4, 5)}
    check("longest-first never resolves FEWER than any fixed length — every "
          "fixed length is a rung it falls through — and on a stub the long "
          "rungs cannot reach it resolves where fixed 4 and 5 return NOTHING "
          "(on the corpus: 469 of 989 against the best fixed length's 363)",
          _lf >= max(_fixed.values()) and _lf == 1
          and _fixed[5] == 0 and _fixed[4] == 0,
          f"longest-first {_lf}; fixed " + ", ".join(
              f"{w}:{n}" for w, n in sorted(_fixed.items())) + f" for {disc}")
    check("...and it records the rung that decided it, so the weaker "
          "evidence is visible rather than averaged away",
          _resolve()["evidence"] == {2: 3},
          str(_resolve()["evidence"]))

    for bad, why in (({3: 3}, "a span, not a line"),
                     ({3: (3, 4)}, "a span containing itself"),
                     ({3: (0, 99)}, "outside the stream")):
        try:
            R.declare_stub_resolution(_stream(d), bad)
            ok = False
        except R.NoReferent:
            ok = True
        check(f"a resolution that is {why} REFUSES at declaration time", ok)


def _same_word_fixture(tag, want=None, tries=400):
    """-> (word, [a line ending on it, another line of a different file],
    [an ordinary repeat: a drawn phrase said twice in one line]) for each
    frequent end word in a seeded order, as a generator. `want(draft)`, when
    given, keeps only the drafts the engine itself answers as the test needs
    (a derived sense layer is the engine's judgement, not the dictionary's,
    so the test draws several candidates and takes the first it accepts)."""
    words = _frequent_ends()
    _rng(tag).shuffle(words)
    for w in words[:tries]:
        try:
            pair = _lines_ending(w, 2, f"{tag}/{w}")
            phrase = CL.lines(1, f"{tag}/{w}/phrase", where=_and(
                BASE, lambda l: w not in CL.words_of(l)
                and len(l.split()) <= 6))[0]
        except CL.PoolTooSmall:
            continue
        draft = [f"{phrase}, {phrase}"] + pair
        if all(_plain_end(l) for l in pair) and (
                want is None or want(draft, w)):
            yield w, draft


def test_senses():
    print("\n4. `sense` — antanaclasis")
    # The first line says one drawn phrase twice (an ordinary repeat, not a
    # figure); the other two end on one drawn word.
    word, d = next(_same_word_fixture("test_senses/same_end_word"))
    st = _stream(d)
    check("undeclared, `antanaclasis` REFUSES naming `sense`",
          _refused(_pairs(st, "antanaclasis"), "sense"))
    ends = [(ln, max(u.token for u in st.units if u.line == ln))
            for ln in (1, 2)]
    assert all(next(u for u in st.units if (u.line, u.token) == e)
               .token_text.lower() == word for e in ends)
    R.declare_senses(st, {ends[0]: "first sense", ends[1]: "second sense"})
    check("declared per POSITION, the figure is found — one word, two senses",
          _pairs(st, "antanaclasis") == frozenset({(2, 3)}),
          f"{_pairs(st, 'antanaclasis')} for {d}")
    st2 = _stream(d)
    R.declare_senses(st2, {})
    check("...and with NO sense declared for those positions the figure is "
          "NOT found: silence means an ordinary repeat, never a figure — the "
          "safe direction, and the reason a word-keyed map cannot express "
          "this schema at all",
          _pairs(st2, "antanaclasis") == frozenset(),
          str(_pairs(st2, "antanaclasis")))

    # THE DERIVED ROUTE — computed, not declared, and OPT-IN.
    from quality import senses as SEN
    if SEN.available():
        def derived(draft, w):
            got = _pairs(R.build_stream(
                draft, get_phon("eng"),
                declaration={"language": "eng", "derive_senses": True}),
                "antanaclasis")
            return got == frozenset({(2, 3)})
        found = next(_same_word_fixture("test_senses/derived", derived), None)
        check("with `derive_senses=True` the figure is found with NOTHING "
              "declared — WordNet, POS-tagged, simplified Lesk, keyed on the "
              "lexicographer file. This is the half that was declaration-only "
              "until 2026-08-23. The fixture is the first of 400 drawn "
              "candidates (same end word, different files) the derived layer "
              "separates, since only the engine can say which two lines of a "
              "shared word read in two senses",
              found is not None,
              f"{found}")
        # THE POS CONSTRAINT IS LOAD-BEARING. Without it the disambiguator
        # read a past-tense verb as a NOUN reading (a day name) on one line
        # and a verb reading on the next, and the figure fired on an ordinary
        # repeat. Drawn lines the tagger reads a verb in, whose word WordNet
        # also holds as a noun, must come back with a VERB field.
        tag = "test_senses/pos_constraint"
        wn = SEN._load()
        verbs = []
        for line in CL.lines(120, tag, where=BASE):
            sst = _stream([line])
            sense = SEN.sense_resource(sst)
            order = []
            for u in sst.units:
                if u.token not in [t for t, _ in order]:
                    order.append((u.token, u.token_text.lower()))
            tagged = SEN._pos([w for _, w in order])
            for (tk, w), p in zip(order, tagged):
                if (p == "v" and wn.synsets(w, "n")
                        and len(wn.synsets(w, "v")) >= 2):
                    u = next(x for x in sst.units if x.token == tk)
                    verbs.append((w, sense(u)))
        check("the part of speech is constrained: every word the tagger "
              "reads as a VERB, and WordNet also holds as a noun, resolves "
              "to a verb field and never to the noun one",
              len(verbs) >= 5 and all(k.startswith("verb.")
                                      for _, k in verbs),
              f"{len(verbs)} drawn verbs; not verbs: "
              f"{[x for x in verbs if not x[1].startswith('verb.')]}")
        check("the DERIVATION IS NOT THE DEFAULT, and the rate is why: "
              "measured over 40 corpus songs it separates 9.42% of "
              "shared-word line pairs and the samples are refrains, not puns "
              "— so a stream that declares neither still REFUSES (doctrine "
              "16/22: an uncalibrated cut is stated as a rate, not adopted)",
              _refused(_pairs(_stream(d), "antanaclasis"), "sense"))
    else:
        check("WordNet absent — the derived route REFUSES rather than "
              "silently treating every word as monosemous "
              "(`python3 quality/fetch_data.py` stages it)",
              _refused(_pairs(_stream(d), "antanaclasis"), "sense"))


def test_period_surface():
    print("\n5. `earlier` / `poet` — a SOURCED period or dialect reading")

    # Two drawn end words that share NEITHER rhyme nor stressed vowel in
    # the dictionary (so no modern ear hears a rhyme), each ending a drawn
    # line; the constructed period reading below gives both one vowel and
    # one coda.
    tag = "test_period_surface/end_words"
    # One syllable each: the constructed reading below gives a word ONE.
    pool = {w for w in _frequent_ends() if CL.syllables(w) == 1}

    def _engine_reads(line, w):
        return any(u.token_text.lower() == w and u.syl is not None
                   for u in _stream([line]).units)
    # The engine drops some words the dictionary reads, so draw several
    # candidates and take the first pair whose end words the engine reads.
    for w1, w2 in CL.draw_word_pairs(24, tag, "none",
                                     where=pool.__contains__):
        d = [_lines_ending(w1, 1, tag + "/first")[0],
             _lines_ending(w2, 1, tag + "/second")[0]]
        if _engine_reads(d[0], w1) and _engine_reads(d[1], w2):
            break
    else:
        raise AssertionError(f"no drawn pair the engine reads (seed "
                             f"{CL.seed()})")

    class _EarlyModern:
        T = {w1: "UW", w2: "UW"}

        def syllabify(self, w):
            v = self.T.get(w.lower())
            if v is None:
                raise KeyError(w)
            return [Syllable(text=w, onset=("L",), nucleus=v, coda=("V",),
                             prominence=1, moras=1)]

    st = _stream(d)
    check("undeclared, `historical rhyme` REFUSES naming `earlier`",
          _refused(_pairs(st, "historical rhyme"), "earlier"))
    pp = PeriodPhonology(_EarlyModern(), "eng", "1590-1620, London English",
                         reconstruction="constructed fixture (doctrine 94)",
                         source="quality/test_capabilities.py")
    R.declare_period_surface(st, pp, name="earlier")
    check("declared, the drawn end words read as a rhyme on the period "
          "surface and as a NON-rhyme on the modern one, which is the "
          "definition",
          _pairs(st, "historical rhyme") == frozenset({(1, 2)}),
          f"{_pairs(st, 'historical rhyme')} for {d}")
    try:
        PeriodPhonology(_EarlyModern(), "eng", "1590-1620",
                        reconstruction="", source="x")
        ok = False
    except ValueError as e:
        ok = "reconstruction" in str(e)
    check("an UNSOURCED period phonology still refuses to construct — the "
          "constructor joined the seam, it did not open a hole in it", ok)
    try:
        R.declare_period_surface(_stream(d), _EarlyModern(), name="earlier")
        ok = False
    except R.NoReferent as e:
        ok = "PeriodPhonology" in str(e)
    check("...and a BARE phonology is refused here, so the period/"
          "reconstruction/source checks cannot be routed around", ok)


def test_lifts():
    print("\n6. `lifts` — the scanner BLOCKERS said did not exist")
    d = CL.lines(2, "test_lifts/two_lines", where=CL.filter_from(
        words="8-12", letters=True, is_readable=True))
    st = _stream(d)
    check("undeclared, `alliterative long line` REFUSES naming `lifts`",
          _refused(_pairs(st, "alliterative long line"), "lifts"))
    rep = R.search_lifts(st)
    check("`search_lifts` derives a map from PROMINENCE and names its source",
          st.supply("lifts").state == "present"
          and rep["source"].startswith("prominence"),
          f"{rep['lines']} line(s), source={rep['source']!r}")
    check("...and both lift schemas then judge instead of refusing",
          not isinstance(_pairs(st, "alliterative long line"), R.Refusal)
          and not isinstance(
              _pairs(st, "fourth lift must not alliterate"), R.Refusal))
    st2 = _stream(d)
    R.declare_lifts(st2, {0: (0, 2, 4, 6)})
    check("`declare_lifts` takes a hand scansion and does NOT check it "
          "against prominence — a declared scansion is the caller's claim "
          "and a checker outranking it would be doctrine 1 inverted",
          st2.frames.lifts == {0: (0, 2, 4, 6)}
          and st2.frames.lift_source == "declared")
    check("the count per half-line is a PARAMETER, not a fiat — the "
          "alliterative long line's four is a convention of the form",
          R.LIFTS_PER_HALF_LINE == 2 and R.HALVES_PER_LINE == 2)


def test_beat_and_selectivity():
    print("\n7. `beat`, and THE CHECK THAT CATCHES A RUBBER STAMP")
    d = CL.lines(2, "test_beat/two_lines", where=BASE)
    st = _stream(d)
    check("undeclared, `offbeat internal rhyme` REFUSES naming `beat` — "
          "doctrine 4's default is untouched",
          _refused(_pairs(st, "offbeat internal rhyme"), "beat"),
          str(_pairs(st, "offbeat internal rhyme"))[:90])
    by = {}
    for k, u in enumerate(st.units):
        by.setdefault(u.line, []).append(k)
    R.declare_beat(st, {ln: tuple(v[::3]) for ln, v in by.items()})
    check("declared, it answers — doctrine 4 refuses an INFERRED grid and "
          "always allowed 'a declared tempo', which is what this is",
          not isinstance(_pairs(st, "offbeat internal rhyme"), R.Refusal),
          str(_pairs(st, "offbeat internal rhyme")))
    check("the schema keeps BOTH the capability gate and the placement — the "
          "gate is what makes an undeclared grid a refusal, the placement is "
          "what makes a declared one selective, and either alone is one of "
          "the two defects this schema has had",
          "beat" in R.REGISTRY["offbeat internal rhyme"].capabilities()
          and any(p.kind == "off_beat" for p in
                  R.REGISTRY["offbeat internal rhyme"].placement))

    # THE SAME DEFECT, THE OTHER SCHEMA. `trite rhyme` carried
    # `requires=("frequency",)` and two AGREE channels, so a stamped
    # capability would have labelled every perfect rhyme trite —
    # `UNPROVIDABLE`'s `would_manufacture` said exactly that.
    # Two drawn rhyming pairs. Whether the ENGINE hears a pair as a perfect
    # rhyme (homophones and identical onsets are not one) is its judgement,
    # not the dictionary's, so draw several pairs and take the first two it
    # accepts.
    tag = "test_beat/perfect_pairs"
    accepted = [p for p in CL.draw_pairs(24, tag, "rhyme", where=BASE)
                if _pairs(_stream(list(p)), "perfect rhyme")
                == frozenset({(1, 2)})]
    assert len(accepted) >= 2, f"{len(accepted)} of 24 drawn pairs accepted"
    st3 = _stream(list(accepted[0]) + list(accepted[1]))
    # REPINNED 2026-11-22 (owner's ruling: the 30 declared trite pairs come
    # out everywhere, and `trite rhyme` with them). ~~"`trite rhyme` is
    # SELECTIVE: it flags a declared pair and NOT another"~~ and ~~"...and
    # it reads the DECLARED pair list"~~. Two ordinary pairs now show the
    # new truth: both are plain perfect rhymes, and no schema reads the
    # declared list.
    got = _pairs(st3, "perfect rhyme")
    check("both drawn pairs are ordinary perfect rhymes now — no schema "
          "singles out a declared trite pair",
          "trite rhyme" not in R.REGISTRY
          and not isinstance(got, R.Refusal) and {(1, 2), (3, 4)} <= got,
          f"{got} for {accepted[:2]}")
    check("...and nothing reads the declared pair list: no schema names "
          "`quotient:trite`",
          not [n for n, sch in R.REGISTRY.items()
               if "quotient:trite" in sch.capabilities()])

    # THE SIBLING QUOTIENT, WHICH NOTHING WAS EXERCISING (2026-08-23).
    # `eng.English` began declaring BOTH `trite` and `manner` on 2026-08-22.
    # `trite` got the check above (until it came out, 2026-11-22); `manner`
    # got none, and the gap was found
    # by stubbing each function in `quality/quotients.py` one at a time and
    # asking which checks noticed — `manner` was answered by nothing in the
    # tree, because `test_relations.py` exercises `family rhyme` through an
    # `EnglishFixture` that declares no quotients and never touches the
    # SHIPPED partition. A capability with no regression behind it is the
    # same defect as a capability with no predicate behind it, one layer out.
    fam_draft = _family_draft("test_beat/family")
    st4 = _stream(fam_draft)
    fam = _pairs(st4, "family rhyme")
    perf = _pairs(st4, "perfect rhyme")
    check("`family rhyme` runs on the SHIPPED English phonology's own manner "
          "partition — no caller declaration, no fixture",
          not isinstance(fam, R.Refusal)
          and "quotient:manner" in R.REGISTRY["family rhyme"].capabilities(),
          f"{fam}")
    check("...and the partition is doing the work its label claims: it adds "
          "the stop-coda pairs (lines 1~2 and 2~4: a T ending against a K "
          "ending, both stops) to the perfect rhymes — a superset, not a "
          "relabelling",
          fam > perf and (1, 2) in fam and (2, 4) in fam,
          f"family {sorted(fam)} vs perfect {sorted(perf)} for {fam_draft}")
    check("...and it EXCLUDES every pair carrying line 3, whose N is a nasal "
          "— which is the half a stamped capability could never have given, "
          "since a schema that only gates fires on everything or nothing",
          not any(3 in p for p in fam),
          f"pairs touching line 3: "
          f"{sorted(p for p in fam if 3 in p) or 'none'} for {fam_draft}")
    _ph = get_phon("eng")
    _saved = _ph.quotients
    try:
        _ph.quotients = {}
        _bare = R.build_stream(
            fam_draft, _ph, declaration={"language": "eng"})
        _out = R.line_pairs_for(R.REGISTRY["family rhyme"], _bare)
    finally:
        _ph.quotients = _saved
    check("...and withdrawing the phonology's declaration puts the schema "
          "straight back to REFUSING by name — so the shipped partition is "
          "what makes it answer, not the channels it would have anyway",
          isinstance(_out, R.Refusal) and _out.capability == "quotient:manner",
          f"{_out if isinstance(_out, R.Refusal) else sorted(_out)}")


def test_the_whole_registry():
    print("\n8. THE CENSUS — every schema askable, and it is DERIVED")
    print(f"     (the witness tables' contrast words are drawn at seed "
          f"{SW.SEED}; set LYRIC_DRAW_SEED to replay another)")
    from quality import schema_census as CEN
    rep = CEN.census()
    check(f"all {len(R.REGISTRY)} schemas are askable with every declarable coordinate "
          "declared — 0 blocked",
          len(rep["blocked"]) == 0 and len(rep["live"]) == len(R.REGISTRY),
          f"{len(rep['live'])} live / {len(R.REGISTRY)}, "
          f"{len(rep['blocked'])} blocked: {sorted(rep['blocked'])}")
    # REPINNED 2026-09-25 from 21: `broken rhyme` left the roster when
    # `a_is_split_token` stopped counting as an intra-line placement (its
    # partner is the END of the next line), so it is a line-pair relation.
    check("20 of them are INTRA-LINE and are read by the figures route, not "
          "by a mandate — a pair of lines cannot stand in a one-line figure",
          len(rep["intra"]) == 20 and "broken rhyme" not in rep["intra"],
          len(rep["intra"]))
    check("3 answer under their OWN phonology, which is a language "
          "coordinate (M-4) and not a gap in the registry",
          len(rep["other_language"]) == 3, rep["other_language"])
    # M-311. A census-only witness (monorhyme over a stanza, a chain across
    # two, a deprecated schema the draw pool must not certify)
    # is graded with the sections it needs, and must answer exhibit-yes,
    # contrast-no exactly as a DRAWABLE_EXHIBITS row does.
    framed = {n: rep["semantic_status"][n].get("verdicts")
              for n in SW.CENSUS_EXHIBITS}
    check("every CENSUS_EXHIBITS row answers [True, False] through "
          "Reviser.grade with its declared sections, if any (M-311)",
          all(v == [True, False] for v in framed.values()), framed)
    # ...and a recorded grader finding stays a finding only while the grader
    # is still wrong. The day a repair makes a row answer as expected this
    # goes red, so the row moves to the exhibit tables instead of sitting
    # here as evidence of a defect that no longer exists (doctrine 17).
    fixed = [n for n, f in rep["witness_findings"]
             if f["verdicts"] and f["verdicts"] == f["expected"]]
    check("every `schema_witnesses.WITNESS_FINDINGS` row is still graded wrongly "
          "or refused — a repaired one belongs in DRAWABLE_EXHIBITS or "
          "CENSUS_EXHIBITS (M-311)", not fixed, fixed)
    # The check above covers a finding only if the census graded it, so the
    # census must re-grade EVERY name in the table, not the ones it prints.
    graded = sorted(n for n, _ in rep["witness_findings"])
    check("...and the census re-grades every `WITNESS_FINDINGS` name, so the "
          "check above reaches each of them (M-311)",
          graded == sorted(SW.WITNESS_FINDINGS), graded)
    # F7: `enjambed rhyme` was once counted validated on a LINKED-rhyme
    # witness (the same Torry Anderson pair as `linked rhyme`). It must stay
    # out of the exhibit tables and unvalidated while the schema still
    # accepts that linked pair — the row above goes red the day it does not.
    enj = dict(rep["witness_findings"]).get("enjambed rhyme") or {}
    check("`enjambed rhyme` is a finding, not a witness: absent from "
          "DRAWABLE_EXHIBITS, unvalidated, and still accepting the "
          "linked-not-enjambed pair it must refuse (M-311 F7)",
          "enjambed rhyme" not in SW.DRAWABLE_EXHIBITS
          and rep["semantic_status"]["enjambed rhyme"]["status"]
          == "unvalidated"
          and enj.get("verdicts", [None])[0] is True
          and enj.get("expected", [None])[0] is False,
          enj)
    # THE COUNT ABOVE ~~IS 77~~ WAS 77 (IT IS `len(R.REGISTRY)`, 78 SINCE M-40)
    # AND THREE OF THOSE WERE LIVE ON A FIXTURE. That
    # was true before 2026-08-23 too -- `earlier` and `poet` have always been
    # constructed inputs -- and the census did not say so, so "77 askable"
    # read as "77 working". `proest` joined them the day the invented Welsh
    # circumflex rule came out of `cym.Welsh`. Pinned here so the disclosure
    # cannot quietly disappear from the report the way it was never in it.
    #
    # ~~FIVE~~ FOUR SINCE 2026-09-25: `平仄 tonal template` left the list when
    # `quality/sourced_tables.py` shipped Wang Li's 五絕 仄起 pattern and the
    # census began declaring the sourced one. The list SHRINKS only by a
    # table; the other four still name what they wait for. Its witness is
    # graded on the figures route (`quality/figure_exhibits.py`), which
    # declares the sourced table there (review of #396).
    check(f"...and the census NAMES the ones that answer only on a fixture it "
          f"declares itself — {len(R.REGISTRY)} askable is not "
          f"{len(R.REGISTRY)} shipped, and the report has to be the thing "
          f"that says so (doctrine 94)",
          rep["fixture_only"] == ["dialect rhyme", "historical rhyme",
                                  "proest", "rhyming slang"],
          str(rep["fixture_only"]))
    from quality import sourced_tables as ST
    check("...and each of the four has a written SOURCE-NEEDED row naming "
          "the published work that would lift it (doctrine 39)",
          sorted(ST.UNSOURCED) == rep["fixture_only"]
          and all("Not written" in v for v in ST.UNSOURCED.values()),
          str(sorted(ST.UNSOURCED)))
    row = rep["semantic_status"]["平仄 tonal template"]
    from quality import figure_exhibits as FE
    check("...and the schema that left carries a witness AND a contrast "
          "graded through the SOURCED table, not the census fixture, on the "
          "figures route that declares it",
          row["status"] == "witness_and_contrast"
          and row["verdicts"] == [True, False]
          and row["evidence"] == FE.EVIDENCE
          and FE.FIGURE_EXHIBITS["平仄 tonal template"]["declare"]
          == ("tonal_template", ST.TONAL_FORM)
          and FE.DECLARERS["tonal_template"]
          is ST.declare_regulated_template, str(row))
    # NAMING THE COORDINATE, not just the schema. A reason that says "needs
    # more work" is the bare verdict doctrine 20 refuses; a reason that names
    # `earlier`, `poet` or `quotient:vowel_class` tells a caller with the
    # table exactly which declaration lifts it.
    _missing = {n: [c for c in R.REGISTRY[n].capabilities()
                    if c in CEN.FIXTURE_ONLY[n]]
                for n in rep["fixture_only"]}
    check("...and every one of them carries a written reason that NAMES the "
          "capability it is standing in for, so a caller holding the table "
          "knows which declaration lifts it",
          all(_missing[n] and len(CEN.FIXTURE_ONLY[n]) > 80
              for n in rep["fixture_only"]),
          str({n: (_missing[n], len(CEN.FIXTURE_ONLY[n]))
               for n in rep["fixture_only"]}))



def test_semantic_witnesses_m313():
    """9. `MISSING.md` M-313: the repetition figures and the non-English
    pair rhymes — which carry a quoted witness and contrast through the
    grade route, and, for the rest, that each recorded blocker still names
    what actually stops it (doctrine 48: the reason is re-derived, not
    trusted)."""
    print("\n9. M-313 — repetition figures and non-English pair rhymes")
    from quality import schema_census as CEN
    from quality.phonology import declared
    from quality.revise import Reviser
    from quality.schemes import mandate
    rep = CEN.census()
    sem = rep["semantic_status"]
    ok = ("anadiplosis", "polyptoton", "repetition", "epistrophe / radif")
    check("four carry a quoted witness AND an independent contrast through "
          "`Reviser.grade` — verdicts exactly [True, False]",
          all(sem[n]["status"] == "witness_and_contrast" for n in ok),
          {n: sem[n].get("verdicts") for n in ok})
    stale = sorted(n for n in CEN.SEMANTIC_BLOCKERS
                   if sem[n]["status"] != "unvalidated")
    check("every recorded blocker still blocks: a schema that starts "
          "answering has its blocker text removed, not left standing",
          not stale, stale)
    rv = Reviser()

    def _grade(name, lines, *groups):
        m = mandate([list(g) for g in groups], n_lines=len(lines),
                    default_relation="schema:" + name)
        return rv.grade(list(lines), m)
    ep_lines = SW.CONTEXT_CONTROLS["epistrophe / radif"][0]
    g = _grade("epistrophe / radif", ep_lines[1:], ("1", "2"))
    check("WHY epistrophe is a context row: its two-line contrast, alone, "
          "REFUSES on an empty `refrain_tail` frame rather than violating",
          g["refusals"] and "refrain_tail" in g["refusals"][0]["reason"]
          and not g["violations"],
          [r["reason"][:90] for r in g["refusals"]])
    # ON REVIEW: homoioteleuton was counted validated on a contrast pair of
    # the recorded witness,
    # a contrast that differs in rhyme as well as affix and so cannot show
    # the rule over-generous. With two quoted rhymes that are NOT
    # homoioteleuton it is a finding (M-313 F8); this goes red the day the
    # rule stops accepting them, so the row can move back to the witnesses.
    from quality import morphology as MO
    ht = dict(rep["witness_findings"]).get("homoioteleuton") or {}
    check("homoioteleuton is a FINDING, not a witness: `forbidden` (so never "
          "drawable), out of CONTEXT_CONTROLS, unvalidated, and grading "
          "the recorded couplet and pair True where both must be False",
          R.REGISTRY["homoioteleuton"].normative == "forbidden"
          and "homoioteleuton" not in SW.DRAWABLE_EXHIBITS
          and "homoioteleuton" not in SW.CONTEXT_CONTROLS
          and sem["homoioteleuton"]["status"] == "unvalidated"
          and ht.get("verdicts") == [True, False, True, True]
          and ht.get("expected") == [True, False, False, False],
          ht)
    # The four words are CITED from the recorded finding's own rows (the
    # quoted couplet and the quoted pair), never typed here: the last word
    # of each line the row's slots name.
    rows = SW.WITNESS_FINDINGS["homoioteleuton"][1]

    def _tails(row):
        lines, slots = row[0], row[1]
        return [re.findall(r"[A-Za-z]+", lines[int(k) - 1])[-1]
                for k in slots]
    affixed, plain = _tails(rows[2]), _tails(rows[3])
    check("...and the blocker's two premises hold: the couplet's two end "
          "words read one shared `-er`, and the pair's two carry no affix "
          "at all",
          len(affixed) == len(plain) == 2
          and MO.affix(affixed[0]) == MO.affix(affixed[1]) == "-er"
          and MO.affix(plain[0]) == MO.affix(plain[1]) == "",
          [MO.segment(w) for w in affixed + plain])
    for name, cap in (("antanaclasis", "'sense'"),
                      ("refrain by reference", "'stub_resolution'")):
        lines, w, c = SW.CONTEXT_CONTROLS[name]
        g = _grade(name, lines, w, c)
        check(f"{name}: both controls REFUSE and the refusal names {cap} — "
              f"the grade route has no seam to declare it",
              sem[name].get("verdicts") == [None, None]
              and all(cap in r["reason"] for r in g["refusals"]),
              [r["reason"][:90] for r in g["refusals"]])
    # REPINNED (stage 4, 2026-11-16): ~~the canonical one-substitution
    # instance was judged NOT to stand, a finding against the definition~~.
    # The row is the one-word diff now, so the witness stands and its
    # contrast does not.
    check("incremental repetition: the one-substitution witness stands, "
          "its contrast does not",
          sem["incremental repetition"]["status"] == "witness_and_contrast"
          and sem["incremental repetition"].get("verdicts") == [True, False],
          sem["incremental repetition"].get("verdicts"))
    langs = {n: {t.lang for t in R.REGISTRY[n].traditions}
             for n in ("qafiya (before the radif)", "dvitiyakshara-prasa",
                       "monai")}
    have = set(declared())
    check("the language premises: qafiya's traditions are ara/fas/hin; "
          "dvitiyakshara-prasa's and monai's are Dravidian or Sanskrit; of "
          "those only fas and san have a phonology",
          langs["qafiya (before the radif)"] == {"ara", "fas", "hin"}
          and langs["dvitiyakshara-prasa"] == {"tel", "kan", "san", "tam"}
          and langs["monai"] == {"tam"}
          and set().union(*langs.values()) & have == {"fas", "san"},
          (langs, sorted(have)))
    check("the shape premise: monai and dvitiyakshara-prasa quantify over "
          "a stanza, which a two-token mandate cannot carry",
          not R.pair_scope_representable(R.REGISTRY["monai"])
          and not R.pair_scope_representable(
              R.REGISTRY["dvitiyakshara-prasa"]))


def test_sourced_tonal_template():
    print("\n10. THE 平仄 TEMPLATE FROM A SOURCED TABLE (Wang Li, 五絕)")
    from quality import sourced_tables as ST
    from quality.phonology import get as get_phonology
    ltc = get_phonology("ltc")
    tmpl = R.REGISTRY["平仄 tonal template"]

    def held(lines, form=ST.TONAL_FORM, strict=False):
        st = R.build_stream(list(lines), ltc, declaration={"language": "ltc"})
        info = ST.declare_regulated_template(st, form, strict)
        got = R.line_pairs_for(tmpl, st)
        return got, info

    got, info = held(ST.TONAL_WITNESS)
    check("the witness poem fits the SOURCED 仄起 pattern on all four lines, "
          "its 多音字 on a slot the source marks free",
          got.lines == {1, 2, 3, 4} and not got.undecided_lines,
          f"held {sorted(got.lines)}, undecided {sorted(got.undecided_lines)}")
    check("...and the declaration's source names the form and Wang Li, not "
          "the caller", "Wang Li" in info["source"]
          and ST.TONAL_FORM in info["source"], info["source"])
    got, _ = held(ST.TONAL_CONTRAST)
    check("the CONTRAST — each couplet's lines swapped, the same tone "
          "readings — fits on NO line",
          got.lines == set() and not got.undecided_lines,
          f"held {sorted(got.lines)}, undecided {sorted(got.undecided_lines)}")
    got, _ = held(ST.TONAL_WITNESS, strict=True)
    check("the strict 正格 (licences removed) fails the third line and "
          "leaves the 多音字 line undecided: the licence is the source's, "
          "and it is doing work",
          got.lines == {1, 2} and got.undecided_lines == {4},
          f"held {sorted(got.lines)}, undecided {sorted(got.undecided_lines)}")
    # ~~"...and the same poem held to the 平起 pattern fits no line"~~ —
    # struck 2026-09-25 (review of #396): the 平起 forms are no longer
    # shipped, because their 中 licences were not in what was read.
    refused = {}
    for form in ST.REFUSED_FORMS:
        try:
            ST.regulated_template(form)
            refused[form] = "ANSWERED"
        except KeyError as e:
            refused[form] = str(e)
    check("the three 五絕 forms whose licences were not read REFUSE, and say "
          "why, rather than answering on a pattern derived by 對/粘",
          len(ST.REFUSED_FORMS) == 3 and sorted(ST.WUJUE) == [ST.TONAL_FORM]
          and all("REFUSED, not derived" in v for v in refused.values()),
          refused)
    try:
        ST.regulated_template("七絕 仄起 首句入韻")
        ok = False
    except KeyError as e:
        ok = "not a sourced form" in str(e)
    check("a form the table does not source (七言) REFUSES rather than being "
          "derived here", ok)


def test_the_witness_tables_are_not_in_the_engine():
    """THE OWNER'S RULING OF 2026-12-01: no typed writing in the engine. The
    four tables of exhibit, contrast and finding lines are evidence for the
    census and these tests, and nothing the song program runs reads them, so
    they live in `quality/schema_witnesses.py`, outside what `lyric_harness`
    can import, and `relations` holds none of them."""
    print("\n11. THE WITNESS TABLES ARE OUTSIDE THE ENGINE (the owner's "
          "ruling, 2026-12-01)")
    tables = ("DRAWABLE_EXHIBITS", "CENSUS_EXHIBITS", "WITNESS_FINDINGS",
              "CONTEXT_CONTROLS")
    left = [t for t in tables if hasattr(R, t)]
    check("`relations` holds none of the four witness tables",
          not left, f"still in relations: {left or 'none'}")
    from quality import schema_witnesses as SW
    check("`quality/schema_witnesses.py` holds all four",
          all(isinstance(getattr(SW, t, None), dict) for t in tables),
          [t for t in tables if not isinstance(getattr(SW, t, None), dict)])
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "map"))
    import build as map_build
    reach = map_build.import_closure()
    check("the song program's import closure reaches `relations` and not "
          "`schema_witnesses`, so no shipped module holds the tables",
          "quality/relations.py" in reach
          and "quality/schema_witnesses.py" not in reach,
          f"{len(reach)} modules in the closure")


def test_the_witness_rows_read_their_corpus_lines():
    """THE OWNER'S RULING OF 2026-12-01: real source text is cited by file
    and line, never quoted. A row of the witness tables that is a line of a
    corpus file is `schema_witnesses.cite(file, line, digest)`, read from the
    corpus when the module loads, and an edited contrast is that read line
    with one word swapped. The files searched are the corpus files the
    module names, in a citation or a comment: a constructed row that happens
    to match a line of some other file is not a quotation of it. A name is
    any `.txt` file name the module holds, whatever its prefix, and each
    must be exactly one corpus file, so a row read from a file outside the
    `eng_` songs (a file of another language, or one outside `song/`) is
    searched too."""
    print("\n12. A WITNESS ROW THAT IS A REAL LINE READS IT FROM ITS FILE AND "
          "LINE (the owner's ruling, 2026-12-01)")
    import ast
    import glob
    import re
    from quality import corpus_lines as CL
    from quality import schema_witnesses as SW
    with open(os.path.join(HERE, "schema_witnesses.py"),
              encoding="utf-8") as f:
        src = f.read()
    corpus = os.path.join(os.path.dirname(HERE), "corpus")
    named = sorted(set(re.findall(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.txt\b",
                                  src)))
    paths = {n: glob.glob(os.path.join(corpus, "**", n), recursive=True)
             for n in named}
    check("every corpus file the module names is in the corpus",
          all(len(v) == 1 for v in paths.values()),
          sorted(n for n, v in paths.items() if len(v) != 1))
    whole, near = {}, {}
    for name, found in paths.items():
        for p in found:
            with open(p, encoding="utf-8") as f:
                for line in CL.sung_lines(f.read()):
                    ws = tuple(CL.words_of(line))
                    whole.setdefault(ws, name)
                    for i in range(len(ws)) if len(ws) >= 4 else ():
                        near.setdefault(ws[:i] + (None,) + ws[i + 1:], name)
    tables = ("DRAWABLE_EXHIBITS", "CENSUS_EXHIBITS", "WITNESS_FINDINGS",
              "CONTEXT_CONTROLS")
    quoted, edited = [], []
    for node in ast.parse(src).body:
        if not (isinstance(node, ast.Assign) and any(
                getattr(t, "id", "") in tables for t in node.targets)):
            continue
        for n in ast.walk(node.value):
            if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
                continue
            ws = tuple(CL.words_of(n.value))
            if ws and ws in whole:
                quoted.append(f":{n.lineno} {whole[ws]}")
            elif len(ws) >= 4 and any(
                    ws[:i] + (None,) + ws[i + 1:] in near
                    for i in range(len(ws))):
                edited.append(f":{n.lineno}")
    print(f"     ({len(named)} corpus files named, {len(whole)} of their "
          f"lines searched)")
    check("no row quotes a line of those files; each reads it with `cite`",
          not quoted, f"{len(quoted)} quoted: {quoted[:6]}")
    check("no row is one of those lines with one word changed by hand",
          not edited, f"{len(edited)} edited: {edited[:6]}")
    print(f"     (contrast words drawn at seed {getattr(SW, 'SEED', None)}: "
          + "; ".join(f"{t.split('/', 1)[1]} {w}" for t, (w, _)
                      in sorted(getattr(SW, "DRAWN", {}).items())) + ")")
    cite = getattr(SW, "cite", None)
    # The file is drawn by seed from the English song files (7 Dec 2026:
    # the owner's ruling that no check reads one artist's or one work's
    # text); the digest is one no line has.
    song = "song/" + CL.draw(1, "test_capabilities/cite-refusal")[0]["file"]
    try:
        cite(song, 1, "0000000000")
        moved = None
    except Exception as e:  # noqa: BLE001 - the type is what is checked
        moved = e
    check("`cite` refuses a line whose digest does not match, naming the "
          "file and line",
          type(moved).__name__ == "CitationMoved"
          and f"corpus/{song}:1 " in str(moved), repr(moved))


def _segment_without_productivity_test(MO, words):
    """-> {word: segment(word)} with the productivity test taken off EVERY
    row and nothing else changed: the stem-form preference still reads the
    same word list (`words=()` would change that too), so the two readings
    differ only where the test refused a row."""
    saved = list(MO._TABLE)
    MO._TABLE[:] = [(sfx, name, False) for sfx, name, _t in saved]
    try:
        return {w: MO.segment(w) for w in words}
    finally:
        MO._TABLE[:] = saved


def _morphology_rows(MO, G):
    """-> the suffixes of four sets of rows, read from the tables and never
    typed: PLURAL (the inherited `g2p` rows whose allomorph is `g2p`'s -s
    allomorph), SHARED (the other inherited rows whose affix name a
    derivational row also carries: the rows `RELEASE_ALL_INHERITED` decides),
    every INHERITED row, and every DERIVATIONAL row."""
    inherited = [(sfx, allo, name) for sfx, allo, name in G.SUFFIXES
                 if sfx not in MO._EXCLUDED_SUFFIXES]
    names = {name for _s, name in MO.DERIVATIONAL}
    plural = sorted(sfx for sfx, allo, _n in inherited
                    if allo is G._sfx_s and sfx.isalpha())
    shared = sorted(sfx for sfx, _a, name in inherited
                    if name in names and sfx not in plural)
    return (plural, shared, [sfx for sfx, _a, _n in inherited],
            [sfx for sfx, _n in MO.DERIVATIONAL])


def _ends(w, sfx, MO):
    return w.endswith(sfx) and len(w) - len(sfx) >= MO.MIN_ROOT


def _row_population(MO, G, rows, leave_out):
    """-> (members, members on no stem the test's word list holds): every
    alphabetic CMUdict word that ends in one of `rows` on a stem form that is
    itself a CMUdict word, and ends in none of `leave_out`. "On no stem the
    list holds" reads every stem form of those rows, as `segment` does."""
    dic, known = CL.cmudict(), MO._known_words()
    pop, outside = [], []
    for w in sorted(dic):
        if not w.isalpha() or any(w.endswith(s) for s in leave_out):
            continue
        forms = [s for sfx in rows if _ends(w, sfx, MO)
                 for s, _o in G.stem_candidates(w[:-len(sfx)])]
        if any(s in dic for s in forms):
            pop.append(w)
            if not any(s in known for s in forms):
                outside.append(w)
    return pop, outside


def test_morphology_plural_rows_take_no_productivity_test():
    """2026-12-11, the owner's "Fix both": THE PRODUCTIVITY TEST IS CARRIED
    BY THE ROW. It was keyed on the affix NAME, and a DERIVATIONAL row shares
    the plural rows' name, so the inherited plural rows took the test too and
    a plural whose stem the frequency list lacks lost its `-s`.

    THE RULE, over the whole dictionary, under EITHER value of
    `morphology.RELEASE_ALL_INHERITED`: every CMUdict word that ends in a
    plural row's suffix on a stem that is itself a CMUdict word (a stem form
    of that row's residue) segments the SAME way with the productivity test
    as without it, and carries an affix — a plural row is never refused by
    the test. Left out: words that also end in a derivational row's suffix
    (that row keeps the test, so they may legitimately differ; §15 is about
    them) or in a SHARED row's suffix (whether those take the test is the
    switch's, and §14 is about them), so this claim is the plural rows'
    alone."""
    print("\n13. MORPHOLOGY: A PLURAL ROW NEVER TAKES THE PRODUCTIVITY TEST "
          "(2026-12-11)")
    from quality import morphology as MO
    from quality import g2p as G
    plural, shared, _inh, derivational = _morphology_rows(MO, G)
    flags = {sfx: t for sfx, _n, t in MO._TABLE}
    check("every plural row is in the table and takes no productivity test",
          bool(plural) and all(flags.get(sfx) is False for sfx in plural),
          {sfx: flags.get(sfx) for sfx in plural})
    pop, outside = _row_population(MO, G, plural, derivational + shared)
    print(f"     {len(pop)} of {len(CL.cmudict())} dictionary words end in a "
          f"plural row's suffix ({', '.join(plural)}) on a dictionary-word "
          f"stem; {len(outside)} of them on no stem the productivity test's "
          f"word list ({len(MO._known_words())} words) holds")
    check("the population is not empty, and holds words whose stem is "
          "outside the test's word list (the ones a test would refuse)",
          bool(pop) and bool(outside), f"{len(pop)} / {len(outside)}")
    untested = _segment_without_productivity_test(MO, pop)
    differ = [(w, MO.segment(w), untested[w]) for w in pop
              if MO.segment(w) != untested[w]]
    bare = [w for w in pop if not MO.segment(w)[1]]
    check("every one segments the same with the productivity test as "
          "without it, and carries an affix",
          bool(pop) and not differ and not bare,
          f"{len(pop)} read; {len(differ)} differ: {differ[:4]}; "
          f"{len(bare)} carry no affix: {bare[:4]}")


def test_morphology_shared_rows_follow_the_switch():
    """2026-12-11: THE OTHER INHERITED ROWS THE BY-NAME TEST REACHED, kept
    apart from the plural rows because the owner is choosing between
    releasing them too (`RELEASE_ALL_INHERITED = True`, variant 1) and
    leaving them under the test (False, variant 2). These are the SHARED
    rows: inherited rows, not plural, whose affix name a derivational row
    also carries.

    THE RULE, over the whole dictionary: take every CMUdict word that ends
    in a shared row's suffix on a stem that is itself a CMUdict word, and in
    no derivational row's suffix. The words that segment DIFFERENTLY with
    the productivity test than without it are exactly those on no stem the
    test's word list holds when the switch keeps the test on these rows
    (variant 2), and none at all when it releases them (variant 1); and
    under variant 1 every one carries an affix."""
    print("\n14. MORPHOLOGY: THE SHARED INHERITED ROWS TAKE THE TEST EXACTLY "
          "AS `RELEASE_ALL_INHERITED` SAYS (2026-12-11)")
    from quality import morphology as MO
    from quality import g2p as G
    _pl, shared, _inh, derivational = _morphology_rows(MO, G)
    released = MO.RELEASE_ALL_INHERITED
    flags = {sfx: t for sfx, _n, t in MO._TABLE}
    print(f"     RELEASE_ALL_INHERITED = {released} (variant "
          f"{1 if released else 2}); shared rows {shared}")
    check("every shared row is in the table and takes the test exactly when "
          "the switch keeps it",
          bool(shared) and all(flags.get(sfx) is (not released)
                               for sfx in shared),
          {sfx: flags.get(sfx) for sfx in shared})
    pop, outside = _row_population(MO, G, shared, derivational)
    by_row = collections.Counter(
        next(s for s in shared if w.endswith(s)) for w in pop)
    print(f"     {len(pop)} of {len(CL.cmudict())} dictionary words end in a "
          f"shared row's suffix on a dictionary-word stem ({dict(by_row)}); "
          f"{len(outside)} of them on no stem the test's word list holds")
    check("the population is not empty, and holds words whose stem is "
          "outside the test's word list",
          bool(pop) and bool(outside), f"{len(pop)} / {len(outside)}")
    untested = _segment_without_productivity_test(MO, pop)
    differ = {w for w in pop if MO.segment(w) != untested[w]}
    expected = set() if released else set(outside)
    bare = [w for w in pop if not MO.segment(w)[1]] if released else []
    check("the words the test changes are exactly the expected ones "
          f"({'none' if released else 'those on no listed stem'})"
          + (", and every one carries an affix" if released else ""),
          bool(pop) and differ == expected and not bare,
          f"{len(pop)} read; {len(differ)} differ, {len(expected)} "
          f"expected; unexpected {sorted(differ - expected)[:4]}, missing "
          f"{sorted(expected - differ)[:4]}; {len(bare)} carry no affix: "
          f"{bare[:4]}")


def test_morphology_derivational_rows_keep_the_productivity_test():
    """THE CONTROL for §13 and §14: the DERIVATIONAL rows still take the
    test, which is why `quality/morphology.py` has one (a word whose residue
    is no free root, the `-ion` family's monomorphemic words among them,
    takes NO affix rather than a cut at a fragment). It holds under either
    value of `RELEASE_ALL_INHERITED`, because its words end in no inherited
    row's suffix.

    THE RULE, over the whole dictionary: every CMUdict word that ends in a
    derivational row's suffix, in no inherited row's suffix, and on no stem
    form that the test's word list holds, segments as itself with no affix
    — and without the test every one of them would take one."""
    print("\n15. MORPHOLOGY: THE DERIVATIONAL ROWS KEEP THE PRODUCTIVITY "
          "TEST (the control for 13 and 14)")
    from quality import morphology as MO
    from quality import g2p as G
    dic = CL.cmudict()
    known = MO._known_words()
    _pl, _sh, inherited, derivational = _morphology_rows(MO, G)
    pop, by_row = [], collections.Counter()
    for w in sorted(dic):
        if not w.isalpha() or any(_ends(w, s, MO) for s in inherited):
            continue
        rows = [sfx for sfx in derivational if _ends(w, sfx, MO)]
        if rows and not any(s in known for sfx in rows
                            for s, _o in G.stem_candidates(w[:-len(sfx)])):
            pop.append(w)
            by_row[max(rows, key=len)] += 1
    print(f"     {len(pop)} of {len(dic)} dictionary words end only in a "
          f"derivational row's suffix, on no stem the test's word list "
          f"({len(known)} words) holds; by longest row: "
          f"{by_row.most_common(6)}")
    check("the population is not empty", bool(pop), len(pop))
    untested = _segment_without_productivity_test(MO, pop)
    affixed = [(w, MO.segment(w)) for w in pop if MO.segment(w) != (w, "")]
    unrefused = [w for w in pop if not untested[w][1]]
    check("every one takes NO affix, and without the test every one would "
          "take one: the test is what refuses them",
          bool(pop) and not affixed and not unrefused,
          f"{len(pop)} read; {len(affixed)} affixed: {affixed[:4]}; "
          f"{len(unrefused)} bare without the test: {unrefused[:4]}")


if __name__ == "__main__":
    print(f"draw seed {CL.seed()}")
    for fn in (test_orthography, test_delivery, test_stub_resolution,
               test_senses, test_period_surface, test_lifts,
               test_beat_and_selectivity, test_the_whole_registry,
               test_semantic_witnesses_m313,
               test_sourced_tonal_template,
               test_the_witness_tables_are_not_in_the_engine,
               test_the_witness_rows_read_their_corpus_lines,
               test_morphology_plural_rows_take_no_productivity_test,
               test_morphology_shared_rows_follow_the_switch,
               test_morphology_derivational_rows_keep_the_productivity_test):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("every capability the registry names is DECLARABLE, every "
          "declaration is the caller's, and nothing is inferred")
