#!/usr/bin/env python3
"""Tests for quality/phrase_commonplace.py — MISSING.md H-1, phrase slice.

    python3 quality/test_phrase_commonplace.py

    python3 quality/test_phrase_commonplace.py --self-test   # the four, alone

Doctrine 94: a positive-case suite cannot find a rule that is too generous, so
this file pins BOTH directions — a fixture that must FIRE and a fixture that
must stay SILENT. Doctrine 84: the refusal and the way PAST the refusal are
both pinned, because a defect whose demonstration has been optimised away is a
sentence nobody can check.

THE FIXTURES ARE DRAWN, NOT TYPED (2026-12-02). Both are sung lines drawn by
seed from the song collection (`quality/corpus_lines.py`, the owner's ruling
of 1 Dec 2026: no typed lines). They were two typed constants in
`phrase_commonplace.py`, which the song program loads; that module now keeps
no line, and `self_test` takes the two it is given. Which lines qualify is
counted HERE, in plain n-gram counts over the collection (`drawn_fixtures`),
not by `PhraseIndex`: the instrument does not pick its own fixtures, and a
line it then reads differently is red, never a reason to draw again. The
silent fixture was a typed line, a hanging-ballad trope in fresh words; what
it showed about FIGURES is recorded in `quality/RESULTS_PHRASE_CLICHE.md` §7
and is not something a drawn line can show. A drawn line always counts its
own author, so it is silent with that author left out (doctrine 13).

The tokenisation checks' inputs are drawn too (`drawn_words`). Each check
needs only a shape, and each shape is built from words drawn by seed: a word
with an apostrophe inside, written with U+2019; plain words joined by hyphens;
plain words with an elided apostrophe and a bare one between them; plain
words capitalised.

The index is built ONCE over the full corpus. Real exemplars over constructed
tests.
"""

import inspect
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from quality import corpus_lines as CL        # noqa: E402
from quality import phrase_commonplace as PC  # noqa: E402
from quality.phrase_commonplace import (      # noqa: E402
    PhraseIndex, Refusal, blocker, check, tokens, self_test)

FAILED = []
#: The seed every draw in this run uses (`LYRIC_DRAW_SEED`, else the tool's).
DRAW_SEED = CL.seed()


def _files_carrying(n):
    """{n-gram: how many files carry it} over the collection, read with this
    module's `tokens`. The collection is read file by file, so a gram whose
    last file differs from this one is in a new file."""
    last, count = {}, {}
    for name, lines in CL.collection():
        for line in lines:
            ts = tokens(line)
            for i in range(len(ts) - n + 1):
                g = " ".join(ts[i:i + n])
                if last.get(g) != name:
                    last[g] = name
                    count[g] = count.get(g, 0) + 1
    return count


def _grams(ts, n):
    return [" ".join(ts[i:i + n]) for i in range(len(ts) - n + 1)]


def drawn_fixtures():
    """-> (fires, silent), each a `corpus_lines.draw` row (line, file).

    FIRES: a sung line some 4-gram of which three or more files carry, so
    two or more besides its own. SILENT: a sung line of at least 7 tokens
    (so n=6 has a 6-gram to read) none of whose 3-grams another file
    carries, so none of its 4-, 5- or 6-grams either. Each is the line the
    seed draws from the lines that qualify; nothing is redrawn."""
    by3, by4 = _files_carrying(3), _files_carrying(4)

    def fires(line):
        return any(by4[g] >= 3 for g in _grams(tokens(line), 4))

    def silent(line):
        ts = tokens(line)
        return len(ts) >= 7 and all(by3[g] == 1 for g in _grams(ts, 3))

    return (CL.draw(1, "phrase_commonplace/fires", where=fires)[0],
            CL.draw(1, "phrase_commonplace/silent", where=silent)[0])


#: A word `tokens` must keep whole: plain letters, or letters with an
#: apostrophe inside.
_LETTERS = re.compile(r"[a-z]+")
_INNER_APOSTROPHE = re.compile(r"[a-z]+(?:'[a-z]+)+")


def drawn_words():
    """-> (apostrophe word, [nine plain words]), the tokenisation checks'
    inputs, each a word songs end lines on (`corpus_lines.draw_words`)."""
    inner = CL.draw_words(1, "phrase_commonplace/tokens-apostrophe",
                          where=_INNER_APOSTROPHE.fullmatch)[0]["word"]
    plain = [d["word"] for d in CL.draw_words(
        9, "phrase_commonplace/tokens-plain", where=_LETTERS.fullmatch)]
    return inner, plain


def cited(row):
    """`file:line` for a drawn row: where the line is, never the line."""
    with open(os.path.join(CL.SONG_DIR, row["file"]), encoding="utf-8") as f:
        for n, raw in enumerate(f, 1):
            if raw.strip() == row["line"]:
                return f"{row['file']}:{n}"
    return f"{row['file']}:?"


def reader_split():
    """-> (set aside, kept alike): sung lines of the drawing tool's collection
    that the reader (`lyric_reader.normalized_rows`) reads as no lyric row
    in ANY file, and sung lines it reads as a lyric row in the very same
    words. Counted here from the two readings, not by `sung_lines`."""
    from quality.lyric_reader import normalized_rows
    read = {}
    for name, _ in CL.collection():
        read[name] = {r.text for r in normalized_rows(
            os.path.join(CL.SONG_DIR, name)) if r.kind == "lyric"}
    every = set().union(*read.values())
    aside, alike = set(), set()
    for name, lines in CL.collection():
        for line in lines:
            if line in read[name]:
                alike.add(line)
            elif line not in every:
                aside.add(line)
    return aside, alike


def ok(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}"
          + (f"\n        {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


def main():
    print("== tokenisation (doctrines 26, 58) ==")
    inner, plain = drawn_words()
    print(f"  (words drawn at seed {DRAW_SEED})")
    curly = inner.replace("'", "’")
    ok("U+2019 normalised to U+0027",
       tokens(curly) == tokens(inner) == [inner],
       repr(tokens(curly)))
    chain = plain[0:4]
    ok("hyphens BREAK, they do not join",
       tokens("-".join(chain)) == chain, repr(tokens("-".join(chain))))
    a, b, c = plain[4:7]
    elided = f"{a}' {b} ' {c}"
    ok("a bare apostrophe is dropped, not kept as a token",
       tokens(elided) == [a, b, c], repr(tokens(elided)))
    d, e = plain[7:9]
    ok("case folded", tokens(f"{d.capitalize()} {e.upper()}") == [d, e],
       repr(tokens(f"{d.capitalize()} {e.upper()}")))

    print("\n== the blocker is DECLARED, not implied (doctrines 44, 92) ==")
    b = blocker()
    ok("names which of the three blockers", "doctrine 92" in b["which"])
    ok("says it is NOT hard-to-build", bool(b["not_hard_to_build"]))
    ok("says it is NOT unobtainable", bool(b["not_unobtainable"]))
    ok("enumerates what would lift it", len(b["what_would_lift_it"]) >= 3)
    ok("separates the size blocker from the population blocker",
       "size" in b["second_blocker_which_IS_a_size_problem"].lower())

    print("\n== refusal is not a pass (doctrine 20) ==")
    r = check(["any line at all"])
    ok("check() refuses by default", isinstance(r, Refusal))
    ok("the refusal is TRUTHY, so it cannot read as an empty finding list",
       bool(r))
    ok("the refusal names its severity", r.get("severity") == "refusal")
    ok("the refusal carries the blocker", "blocker" in r)

    print("\n== leave-one-author-out is enforceable (doctrine 13) ==")
    idx = PhraseIndex()
    ok("index built over one file per author", len(idx.files) == len(idx.meta))
    # any real corpus line scores >=1 against its OWN author unless excluded
    a0 = next(a for a, ts in idx.by_author.items() if ts)
    line = next(t for t in idx.by_author[a0] if len(t) >= 4)
    inc, _ = idx.dispersion(line, 4, exclude=None)
    exc, _ = idx.dispersion(line, 4, exclude=a0)
    ok("excluding the author cannot RAISE the count", exc <= inc,
       f"included {inc}, excluded {a0} -> {exc}")

    print(f"\n== the two fixtures, drawn by seed {DRAW_SEED} (doctrine 94) ==")
    ok("phrase_commonplace, which the song program loads, keeps no fixture "
       "line: self_test takes the lines it checks",
       not hasattr(PC, "FIXTURE_FIRES") and not hasattr(PC, "FIXTURE_SILENT")
       and list(inspect.signature(self_test).parameters)[:2]
       == ["fires", "silent"])
    fires, silent = drawn_fixtures()
    print(f"     FIRES  {cited(fires)}")
    print(f"     SILENT {cited(silent)}")
    FIRES, SILENT = fires["line"], silent["line"]

    c_fire, w_fire = idx.dispersion(tokens(FIRES), 4,
                                    exclude=idx.files.index(fires["file"]))
    ok("FIRES: with its own author left out, the index finds two or more "
       "authors carrying one of its 4-grams", c_fire >= 2,
       f"got {c_fire} authors, witness {w_fire!r}")
    ok("the firing witness is a real corpus 4-gram",
       w_fire is not None and w_fire in idx.idx)

    own = idx.files.index(silent["file"])
    c_own, _ = idx.dispersion(tokens(SILENT), 4)
    ok("SILENT: counted with its own author, it scores that author alone "
       "(the line is in the index)", c_own == 1, f"got {c_own} authors")
    c_sil, w_sil = idx.dispersion(tokens(SILENT), 4, exclude=own)
    ok("SILENT: with its own author left out, no author carries a 4-gram of "
       "it", c_sil == 0, f"got {c_sil} authors, witness {w_sil!r}")
    # A lower n can still fire on ordinary grammar even when the cliche-level
    # n is silent; the assertion pins silence from n=3 up, not one n.
    ok("SILENT holds at every n from 3 to 6 — not an artifact of one n",
       all(idx.dispersion(tokens(SILENT), n, exclude=own)[0] == 0
           for n in range(3, 7)),
       str([idx.dispersion(tokens(SILENT), n, exclude=own)[0]
            for n in range(3, 7)]))

    print("\n== the sparsity wall is real, not a threshold choice (§2) ==")
    mx5 = max((len(v) for g, v in idx.idx.items() if g.count(" ") == 4),
              default=0)
    ok("n=5 max dispersion is in single digits", mx5 < 10, f"max {mx5}")

    print("\n== the instrument stays REACHABLE past its refusal (doctrine 84) ==")
    forced = check([FIRES], index=idx, force=True)
    ok("force=True returns findings, not a Refusal",
       not isinstance(forced, Refusal) and len(forced) == 1)
    ok("a forced finding is a NOTE and never a flag (doctrines 6, 7)",
       all(f["severity"] == "note" for f in forced))
    ok("a forced finding carries no score, only a count and a witness",
       set(forced[0]) >= {"authors", "witness"}
       and not any("score" in k for k in forced[0]))
    ok("a forced finding says PRE-1931 in its own evidence",
       "1931" in forced[0]["evidence"])
    ok("the silent fixture yields nothing even when forced: its own "
       "author alone is under the threshold of two",
       check([SILENT], index=idx, force=True) == [])

    print("\n== a sung line is a row the reader reads as lyric (r15) ==")
    #: The tables once counted with their own raw filter (a non-blank row
    #: not opening on '#', '---' or '['), the same filter the drawing tool
    #: uses. Lines that filter keeps and the reader sets aside are drawn by
    #: seed and must not be counted; lines both read alike must be.
    aside, alike = reader_split()
    gone = CL.draw(6, "phrase_commonplace/reader-aside",
                   where=aside.__contains__, min_files=5)
    kept = CL.draw(6, "phrase_commonplace/reader-alike",
                   where=alike.__contains__)
    def counted(row):
        return row["line"] in set(PC.sung_lines(
            os.path.join(CL.SONG_DIR, row["file"])))
    ok("a row the reader sets aside is not counted as a sung line",
       not any(counted(r) for r in gone),
       ", ".join(cited(r) for r in gone if counted(r)))
    ok("a row the reader reads alike is still counted",
       all(counted(r) for r in kept),
       ", ".join(cited(r) for r in kept if not counted(r)))

    print("\n== module self-test agrees with this file ==")
    ok("self_test() passes on the drawn lines",
       self_test(fires, silent, index=idx))

    print()
    if FAILED:
        print(f"FAILED {len(FAILED)}: " + "; ".join(FAILED))
        return 1
    print("all tests passed")
    return 0


def self_test_alone():
    """`--self-test`: the module's four fixtures on lines drawn here."""
    fires, silent = drawn_fixtures()
    print(f"fixtures drawn by seed {DRAW_SEED}: FIRES {cited(fires)}, "
          f"SILENT {cited(silent)}")
    return 0 if self_test(fires, silent) else 1


if __name__ == "__main__":
    sys.exit(self_test_alone() if "--self-test" in sys.argv[1:] else main())
