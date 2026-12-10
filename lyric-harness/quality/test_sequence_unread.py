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
from quality.corpus_lines import cite  # noqa: E402

#: REAL LINES, CITED, NOT QUOTED (the owner's ruling of 1 Dec 2026: real
#: source text is cited by file and line, never quoted). Each is read from
#: `corpus/<path>` when this module loads; `cite` fails, naming the file and
#: line, if the corpus line moves or changes.
KINGSLEY_608 = cite("song/eng_british_charles_kingsley.txt", 608, "56aca588eb")
KINGSLEY_609 = cite("song/eng_british_charles_kingsley.txt", 609, "57468430d2")

FAILURES = []
PAR = R.REGISTRY["parechesis / general consonance"]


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
    check("a readable pair is still judged",
          grade("And over and over the sand,", "And round and round the hill,") is False)


def test_span_reader():
    st = R.build_stream([KINGSLEY_608], PH.get("eng"),
                        declaration={"language": "eng"})
    whole = next(R.enumerate_spans(R.WHOLE_LINE, st))
    check("a whole-line member over an unread word has no sequence",
          R._seq(whole, st, "consonants", R.DEFAULT_CHANNELS, "phonemic",
                 rule=R.WHOLE_LINE) is None)
    st = R.build_stream(["red brick wall"], PH.get("eng"),
                        declaration={"language": "eng"})
    whole = next(R.enumerate_spans(R.WHOLE_LINE, st))
    check("a readable line keeps its sequence",
          R._seq(whole, st, "consonants", R.DEFAULT_CHANNELS, "phonemic",
                 rule=R.WHOLE_LINE) is not None)


def test_every_scope():
    # Jony Ives's review (2026-10-31, F1): an `each`-scope channel read the
    # units either side of unread words as ADJACENT, so a free run across
    # "brillig toves" made `chain rhyme (rap)` True under the any-reading
    # search. A member spanning an unread word is undecided in `evaluate`,
    # for every channel scope, not only in `_seq`.
    # STILL TYPED (typed-lines work, item 1; the plan is in the pull request
    # text): made-up lyric line(s) typed into this test; draw them from the
    # collection by seed (1 place(s) here, the first just below).
    lines = ["the brillig toves did gyre and read",
             "the slithy wabe on fire instead"]
    mk = lambda ph: R.build_stream(lines, ph, declaration={"language": "eng"})  # noqa: E731
    got = R.resolve_line_pair(R.REGISTRY["chain rhyme (rap)"], mk(PH.get("eng")),
                              (1, 2), R.cached_builder(mk))
    check("a free run across unread words is undecided on an each-scope "
          "channel (was True)", got[0] is None, str(got))


def test_refusal_names_the_unread_word():
    # #656 item 4: the declared-schema refusal said `unreadable: []` while the
    # stream named `zzqvx` on both lines. The row names it now; the verdict
    # (refused, not failed) is unchanged, and a readable pair still names none.
    from quality.revise import Reviser
    from quality.schemes import mandate
    for schema in ("holorhyme", "incremental repetition"):
        mk = lambda: mandate([["1", "2"]], n_lines=2,  # noqa: E731
                             default_relation="schema:" + schema)
        got = Reviser().grade(["the cat sat on the zzqvx today",
                               "a dog ran in the zzqvx yard"], mk())
        rows = got["refusals"]
        check(f"{schema}: the refusal names the unread word",
              [r["unreadable"] for r in rows] == [["zzqvx"]], str(rows))
        check(f"{schema}: still refused, not failed",
              not got["violations"])
        got = Reviser().grade(["the cat sat on the soft rug today",
                               "a dog ran in the wet green yard"], mk())
        check(f"{schema}: a readable pair is judged and names nothing",
              not got["refusals"] and bool(got["violations"]),
              str(got["refusals"]))
    # Jony (#687): a refusal the unread word did NOT cause names nothing --
    # a placement or declaration refusal on a pair whose mid-line word is
    # unread keeps `unreadable: []`.
    for schema in ("epanalepsis", "monai"):
        got = Reviser().grade(["the zzqvx cat sat by the door",
                               "a dog ran by the floor"],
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
