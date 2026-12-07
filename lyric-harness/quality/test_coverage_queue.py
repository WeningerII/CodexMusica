#!/usr/bin/env python3
"""Regressions for THE RANKED REVIEW QUEUE (quality/coverage_queue.py).

Sections:
  1  a step credits jointly completable spellings, not single words alone
  2  --attested never lets a step add a spelling the source does not attest
  3  the heuristic classes sort what they say
  4  the queue reads the dev side of the frozen split and nothing else, and
     its readiness is the census's own (non-lexical items never ranked)
  5  a moved population is refused before any unit id is used
  6  the record's identity moves with its attested file and names its sources
  7  a blocker no reading reaches (an end word the tokenizer drops, such as a
     CJK character) is never offered to the queue

No typed song text (the owner's rule, 1 Dec 2026): the spellings of section 3,
the draft line and the unreadable end word of section 7 and the headwords of
section 6 are drawn by seed from the song collection through corpus_lines;
`LYRIC_DRAW_SEED` replays a draw, and the seed is printed with every check
that rests on drawn text.
"""
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

from quality import coverage_queue as Q                          # noqa: E402
from quality import corpus_lines as CL                           # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def test_joint_sets():
    print("\n1. a step credits jointly completable spellings")
    items = [{"a", "b"}] * 3 + [{"c"}] + [set()] * 2
    tokens = collections.Counter({"a": 5, "b": 5, "c": 50})
    steps = Q.rank(items, tokens, top=10)
    check("the pair that completes three items comes before the single word "
          "that completes one (1.5 items per spelling against 1)",
          steps and steps[0]["add"] == ["a", "b"] and steps[0]["completes"] == 3,
          steps[:2])
    check("already-ready items count from the start, and each step adds its "
          "completions", steps[0]["items_lookup_ready"] == 5
          and steps[1]["items_lookup_ready"] == 6)
    check("a word that only ever appears beside another unknown is not "
          "stranded at zero", any("a" in s["add"] for s in steps))


def test_attested_restriction():
    print("\n2. --attested restricts every step")
    items = [{"a", "b"}] * 3 + [{"c"}, {"a"}]
    tokens = collections.Counter({"a": 1, "b": 1, "c": 1})
    steps = Q.rank(items, tokens, allowed={"a", "c"}, top=10)
    added = {t for s in steps for t in s["add"]}
    check("no step adds an unattested spelling", "b" not in added, steps)
    check("items needing an unattested spelling are never claimed complete",
          steps[-1]["items_lookup_ready"] == 2)


_TOKEN = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
_ARCHAIC = re.compile(r"[a-z]+(?:eth|est|st)")


def _spellings(n, tag, has, cmu=None):
    """-> n different tokens with the spelling property `has`, each the first
    such token of a sung line drawn from the collection (a line per file, so
    n poets), never typed. Hyphenated, non-ASCII and elided spellings are not
    among CL.draw_words' end words, so the tokens come from whole lines."""
    out = []
    for line in CL.lines(n + 4, tag, where=lambda l: any(
            has(t) for t in _TOKEN.findall(l))):
        t = next(t for t in _TOKEN.findall(line) if has(t))
        if t not in out:
            out.append(t)
    return out[:n]


def _ascii_lower(t):
    return t.isascii() and t.islower()


def _archaic_stems(t):
    return {t[:-3], t[:-3] + "e", t[:-2], t[:-2] + "e", t[:-1]}


def test_classes():
    print("\n3. the heuristic classes")
    import lyric_harness as LH
    cmu = LH.Lexicon().entries
    # Each spelling is drawn for the property its class names (the spelling
    # rules are the queue's own contract: an apostrophe, a hyphen, a letter
    # beyond ASCII, a capitalised-only form, a stem the dictionary reads).
    tag = "test_classes"
    elision, = _spellings(1, tag + "/elision", lambda t: _ascii_lower(t)
                          and "'" in t and "-" not in t)
    hyphen, = _spellings(1, tag + "/hyphenated", lambda t: _ascii_lower(t)
                         and "-" in t and "'" not in t)
    nonascii, = _spellings(1, tag + "/non-ascii", lambda t: not t.isascii()
                           and t.islower() and "-" not in t and "\u2019" not in t
                           and "'" not in t)
    plain_word = (lambda t: _ascii_lower(t) and t.isalpha()
                  and not _ARCHAIC.fullmatch(t))
    name, plain = _spellings(2, tag + "/name-and-plain", plain_word)
    # The engine's own judgement of "derivable" is a stem the dictionary
    # reads, so candidates are drawn and only those with such a stem kept.
    archaic = _spellings(2, tag + "/archaic-derivable", lambda t: _ascii_lower(t)
                         and t.isalpha() and _ARCHAIC.fullmatch(t) is not None
                         and any(s in cmu for s in _archaic_stems(t) if s))
    case = {name: {"lower": False, "mid_cap": True},
            plain: {"lower": True, "mid_cap": True}}
    want = {elision: "elision", hyphen: "hyphenated", nonascii: "non-ascii",
            "10": "no-letters", name: "name-like", plain: "plain"}
    want.update({t: "archaic-derivable" for t in archaic})
    got = {t: Q.classify(t, case, cmu) for t in want}
    check("each spelling lands in its class", got == want,
          f"seed {CL.seed()}: {got}")


def _dev_scan(kind):
    """Run one complete instrument with its own dictionary in a fresh worker."""
    if kind not in ("queue", "census"):
        raise ValueError(f"unknown dev scan: {kind}")
    from quality.coverage_census import build_lexicon
    lex = build_lexicon("none", "none")
    if kind == "queue":
        return Q.blockers(lex)
    from quality.coverage_split import checked_assignment
    from quality import coverage_census as C
    assignment, _meta = checked_assignment()
    keep = {u for u, side in assignment.items() if side == "dev"}
    paths = sorted({os.path.join(ROOT, u.split("#")[0]) for u in keep})
    return C.census(paths, lex, keep=keep)


def _parallel_dev_scans():
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing
    with ProcessPoolExecutor(max_workers=2,
                             mp_context=multiprocessing.get_context("spawn")) as pool:
        queue = pool.submit(_dev_scan, "queue")
        census = pool.submit(_dev_scan, "census")
        return queue.result(), census.result()


def test_dev_only():
    print("\n4. the queue reads the dev side only")
    from quality.coverage_split import read_split
    from quality.coverage_census import build_lexicon
    assignment, _meta = read_split()
    workers = os.environ.get("TEST_COVERAGE_QUEUE_WORKERS", "1")
    if workers not in ("1", "2"):
        raise ValueError("TEST_COVERAGE_QUEUE_WORKERS must be 1 or 2")
    if workers == "2":
        (items, nonlexical, _tokens, _case), rec = _parallel_dev_scans()
    else:
        lex = build_lexicon("none", "none")
        items, nonlexical, _tokens, _case = Q.blockers(lex)
    dev = sum(1 for side in assignment.values() if side == "dev")
    check("it reads exactly the dev items of the frozen split",
          len(items) + nonlexical == dev,
          f"{len(items)} + {nonlexical} read, {dev} dev")
    from quality import coverage_census as C
    keep = {u for u, side in assignment.items() if side == "dev"}
    paths = sorted({os.path.join(ROOT, u.split("#")[0]) for u in keep})
    if workers == "1":
        rec = C.census(paths, lex, keep=keep)
    ready = sum(1 for s in items if not s)
    check("its ready count is the census's dev lookup readiness, and its "
          "no-endpoint items the census's", ready == rec["items_lookup_ready"]
          and nonlexical == rec["items_blocked_nonlexically"],
          f"{ready} vs {rec['items_lookup_ready']}")


def test_guard():
    print("\n5. a moved population is refused before any unit id is used")
    from quality import coverage_split as CS
    from quality.coverage_census import build_lexicon
    real = CS.read_split
    assignment, meta = real()
    try:
        CS.read_split = lambda path=None: (assignment, dict(meta, inputs_sha256="0" * 64))
        try:
            Q.blockers(build_lexicon("none", "none"))
            refused = False
        except CS.SplitMoved:
            refused = True
    finally:
        CS.read_split = real
    check("the queue refuses a split whose population moved", refused)


def test_identity():
    print("\n6. the record's identity")
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "attested.txt")
    ids = []
    # Headwords are placeholders for the identity test: unreadable drawn
    # non-words, so no song text is typed and none is claimed.
    first, second, third = (CL.nonword(f"test_identity/headword{i}")
                            for i in range(3))
    for body in (f"{first}\n{second}\n", f"{first}\n{third}\n"):
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(body)
        ids.append(Q.attested_identity(p)[1])
    check("replacing the attested file at the same path changes its identity",
          ids[0]["sha256"] != ids[1]["sha256"]
          and ids[0]["headwords_sha256"] != ids[1]["headwords_sha256"]
          and ids[0]["path"] == ids[1]["path"])
    check("the dirtiness check names every source the numbers come from",
          set(Q.QUEUE_SOURCES) == {"quality/coverage_queue.py",
                                   "quality/coverage_census.py",
                                   "quality/coverage_split.py"}
          and all(os.path.exists(os.path.join(ROOT, f)) for f in Q.QUEUE_SOURCES))


def _cjk_char(tag):
    """-> one CJK character from a sung line of a Chinese file of the
    collection, drawn by seed (never typed)."""
    import random
    rng = random.Random(f"{CL.seed()}/{tag}/cjk")
    names = sorted(n for n in os.listdir(CL.SONG_DIR)
                   if n.startswith("ltc_") and n.endswith(".txt"))
    cjk = re.compile("[\u4e00-\u9fff]")
    while True:
        with open(os.path.join(CL.SONG_DIR, rng.choice(names)),
                  encoding="utf-8") as fh:
            chars = [c for line in CL.sung_lines(fh.read())
                     for c in cjk.findall(line)]
        if chars:
            return rng.choice(chars)


def test_unreachable_blocker():
    print("\n7. a blocker no reading reaches is never offered")
    from quality.coverage_census import build_lexicon, item_lookup_blockers
    lex = build_lexicon("none", "none")
    tag = "test_unreachable_blocker"
    # The first line must be lookup-ready by the engine's own judgement, not
    # the dictionary's alone: draw candidates, take the first the census
    # accepts with no blocker at all.
    ready = next(l for l in CL.lines(40, tag + "/ready",
                                     where=CL.filter_from(words="3-8",
                                                          letters=True,
                                                          is_readable=True))
                 if item_lookup_blockers(lex, [l]) == (set(), 0))
    word = CL.draw_words(1, tag + "/word")[0]["word"]
    char = _cjk_char(tag)
    found, nonlexical = item_lookup_blockers(lex, [ready, f"{word} {char}"])
    check("a line ending on a CJK character is non-lexical, and the "
          "character is no candidate",
          nonlexical == 1 and char not in found,
          f"seed {CL.seed()}: {(found, nonlexical)}")


if __name__ == "__main__":
    test_joint_sets()
    test_attested_restriction()
    test_classes()
    test_dev_only()
    test_guard()
    test_identity()
    test_unreachable_blocker()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED")
        sys.exit(1)
    print("ALL PASS")
