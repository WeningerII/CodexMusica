#!/usr/bin/env python3
"""An unread word never vanishes from a derived sequence (2026-10-31,
`MISSING.md` M-311 F4, doctrine 79).

    python3 quality/test_sequence_unread.py

A word the dictionary cannot read contributes no units, so a sequence-scoped
channel over a member that holds it (`_seq`) used to read the member's
skeleton WITHOUT it. Under `parechesis / general consonance`'s subsequence
test a shorter skeleton is easier to contain, so the unknown manufactured a
True on Kingsley's `And o'er and o'er the sand` / `And round and round the
sand` -- the census witness -- while the same word in the OTHER member made
the pair refuse. Now either member holding an unread word reads None.
BB8's finding, #637 6545548911.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness  # noqa: E402,F401
from quality import phonology as PH  # noqa: E402
from quality import relations as R  # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality.corpus_lines import cite  # noqa: E402

#: REAL LINES, CITED, NOT QUOTED (the owner's ruling of 1 Dec 2026: real
#: source text is cited by file and line, never quoted). Each is read from
#: `corpus/<path>` when this module loads; `cite` fails, naming the file and
#: line, if the corpus line moves or changes.
KINGSLEY_608 = cite("song/eng_british_charles_kingsley.txt", 608, "56aca588eb")
KINGSLEY_609 = cite("song/eng_british_charles_kingsley.txt", 609, "57468430d2")

FAILURES = []
PAR = R.REGISTRY["parechesis / general consonance"]
CHAIN = R.REGISTRY["chain rhyme (rap)"]

#: NO TYPED LINES (the owner's rule, "seeds, not typed lines"). Every line
#: below is drawn from the song collection by seed (LYRIC_DRAW_SEED), and the
#: unread word is `CL.nonword`, drawn too. A draw that cannot meet a test's
#: premise fails by name ("PREMISE: ...") rather than passing silently.
READABLE = CL.filter_from(words="5-8", is_readable=True, plain=True)


def _read_whole(line):
    """True when the engine's stream reads every word of `line`: a word the
    dictionary holds can still be left unread there (one whose readings
    disagree), so `readable` alone is not the premise."""
    return not R.build_stream([line], PH.get("eng"),
                              declaration={"language": "eng"}).unreadable


def _readable_lines(n, tag):
    """-> n drawn sung lines every word of which the stream reads, no two
    sharing a word (so no relation between them is a repeated word)."""
    out, seen = [], set()
    for line in CL.lines(8 * n, tag, where=READABLE):
        ws = set(CL.words_of(line))
        if ws & seen or not _read_whole(line):
            continue
        out.append(line)
        seen |= ws
        if len(out) == n:
            return out
    raise AssertionError(f"PREMISE: {tag}: fewer than {n} readable drawn "
                         f"lines that share no word")


def _insert(line, word, at):
    """`line` with `word` set in as its token `at` (0 = first)."""
    ws = line.split()
    return " ".join(ws[:at] + [word] + ws[at:])


def _chain(lines):
    mk = lambda ph: R.build_stream(lines, ph, declaration={"language": "eng"})  # noqa: E731
    return R.resolve_line_pair(CHAIN, mk(PH.get("eng")), (1, 2),
                               R.cached_builder(mk))[0]


def _chain_words(tag):
    """-> (a, b, c, d): four drawn one-syllable line-end words, a~c and b~d
    rhyming pairs on two different stressed vowels, such that the two-word
    lines `a b` / `c d` hold chain rhyme with every word read. Chosen on the
    inputs (the dictionary pairs and the readable control), never on the
    unread-word verdict the test asserts."""
    one = lambda w: CL.syllables(w) == 1  # noqa: E731
    pairs = CL.draw_word_pairs(40, tag, "rhyme", where=one)
    for i, (a, c) in enumerate(pairs):
        for b, d in pairs[i + 1:]:
            if len({a, b, c, d}) < 4:
                continue
            if (CL.end_key(a, "assonance") == CL.end_key(b, "assonance")):
                continue
            if (_read_whole(f"{a} {b}") and _read_whole(f"{c} {d}")
                    and _chain([f"{a} {b}", f"{c} {d}"]) is True):
                return a, b, c, d
    raise AssertionError(f"PREMISE: {tag}: no two drawn rhyme pairs whose "
                         f"two-word lines hold chain rhyme read whole")


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def grade(a, b):
    from quality.revise import Reviser
    from quality.schemes import mandate
    got = Reviser().grade([a, b], mandate([["1", "2"]], n_lines=2,
                                          default_relation="schema:" + PAR.name))
    return None if got["refusals"] else not got["violations"]


def test_symmetric_unknown():
    kingsley = (KINGSLEY_608, KINGSLEY_609)
    check("the unread word in member 1 refuses (was True)",
          grade(*kingsley) is None)
    check("and in member 2, as before",
          grade(*reversed(kingsley)) is None)
    # The control: a drawn readable pair is judged, and the same pair with a
    # drawn unread word set into its first member refuses, as Kingsley's does.
    tag = "test_sequence_unread/symmetric"
    a, b = _readable_lines(2, tag)
    x = CL.nonword(tag)
    check("a readable pair is still judged",
          grade(a, b) in (True, False), f"{a!r} / {b!r}: {grade(a, b)!r}")
    check("...and the same pair with an unread word in member 1 refuses",
          grade(_insert(a, x, 1), b) is None)


def test_span_reader():
    st = R.build_stream([KINGSLEY_608], PH.get("eng"),
                        declaration={"language": "eng"})
    whole = next(R.enumerate_spans(R.WHOLE_LINE, st))
    check("a whole-line member over an unread word has no sequence",
          R._seq(whole, st, "consonants", R.DEFAULT_CHANNELS, "phonemic",
                 rule=R.WHOLE_LINE) is None)
    tag = "test_sequence_unread/span_reader"
    line, = _readable_lines(1, tag)
    for text, want, name in (
            (line, True, "a readable line keeps its sequence"),
            (_insert(line, CL.nonword(tag), 2), False,
             "the same line with an unread word inside has none")):
        st = R.build_stream([text], PH.get("eng"),
                            declaration={"language": "eng"})
        whole = next(R.enumerate_spans(R.WHOLE_LINE, st))
        seq = R._seq(whole, st, "consonants", R.DEFAULT_CHANNELS, "phonemic",
                     rule=R.WHOLE_LINE)
        check(name, (seq is not None) is want, f"{text!r}: {seq!r}")


def test_every_scope():
    # Jony Ives's review (2026-10-31, F1): an `each`-scope channel read the
    # units either side of unread words as ADJACENT, so a free run across
    # them made `chain rhyme (rap)` True under the any-reading search. A member spanning an unread word is undecided in `evaluate`,
    # for every channel scope, not only in `_seq`.
    # The units either side of an unread word are not adjacent: `evaluate`
    # holds a member that spans one undecided on an aligned channel
    # (`_ALIGNED_SCOPES`). Two drawn rhyme pairs a~c, b~d make the readable
    # lines `a b` / `c d` hold chain rhyme (the premise); the same lines with
    # a drawn unread word between the two words of each line must not.
    tag = "test_sequence_unread/every_scope"
    a, b, c, d = _chain_words(tag)
    x = CL.nonword(tag)
    got = _chain([f"{a} {x} {b}", f"{c} {x} {d}"])
    check("a free run across unread words is undecided on an each-scope "
          "channel (was True)", got is None, f"{a} ? {b} / {c} ? {d}: {got!r}")
    got = _chain([f"{a} {x} {b}", f"{c} {d}"])
    check("...and across an unread word in one member only", got is None,
          f"{a} ? {b} / {c} {d}: {got!r}")
    got = _chain([f"{a} {b} {x}", f"{c} {d} {x}"])
    check("a run beside an unread word, not across it, is still judged",
          got is True, f"{a} {b} ? / {c} {d} ?: {got!r}")


def test_refusal_names_the_unread_word():
    # #656 item 4: the declared-schema refusal said `unreadable: []` while the
    # stream named the unread word on both lines. The row names it now; the
    # verdict (refused, not failed) is unchanged, and a readable pair still
    # names none. Two drawn readable lines; the drawn unread word is set in
    # mid-line in each.
    from quality.revise import Reviser
    from quality.schemes import mandate
    tag = "test_sequence_unread/refusal"
    a, b = _readable_lines(2, tag)
    x = CL.nonword(tag)
    for schema in ("holorhyme", "incremental repetition"):
        mk = lambda: mandate([["1", "2"]], n_lines=2,  # noqa: E731
                             default_relation="schema:" + schema)
        got = Reviser().grade([_insert(a, x, 2), _insert(b, x, 2)], mk())
        rows = got["refusals"]
        check(f"{schema}: the refusal names the unread word",
              [r["unreadable"] for r in rows] == [[x]], str(rows))
        check(f"{schema}: still refused, not failed",
              not got["violations"])
        got = Reviser().grade([a, b], mk())
        check(f"{schema}: a readable pair is judged and names nothing",
              not got["refusals"] and bool(got["violations"]),
              f"{a!r} / {b!r}: {got['refusals']}")
    # Jony (#687): a refusal the unread word did NOT cause names nothing --
    # a placement or declaration refusal on a pair whose mid-line word is
    # unread keeps `unreadable: []`.
    for schema in ("epanalepsis", "monai"):
        got = Reviser().grade([_insert(a, x, 1), b],
                              mandate([["1", "2"]], n_lines=2,
                                      default_relation="schema:" + schema))
        rows = got["refusals"]
        check(f"{schema}: refused for its own reason, names no unread word",
              bool(rows) and all(r["unreadable"] == [] for r in rows),
              str(rows)[:300])


if __name__ == "__main__":
    test_every_scope()
    test_refusal_names_the_unread_word()
    test_span_reader()
    test_symmetric_unknown()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all sequence-unread checks pass")
