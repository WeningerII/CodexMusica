#!/usr/bin/env python3
"""Regenerate `anaphoric.txt`: a 26-line sheet that opens its lines on repeated
words, assembled by seeded draw from the public-domain song collection.

    python3 quality/fixtures/draw_anaphoric.py            # writes anaphoric.txt
    LYRIC_DRAW_SEED=<n> python3 quality/fixtures/draw_anaphoric.py --check

THE SHEET IS DRAWN, NOT TYPED (the owner's rule of 2026-12-01: no typed
writing in tests). Its SHAPE, which `quality/test_floor.py` sections 13, 14,
15 and 17 depend on, is fixed here; its words are drawn:

  * 26 body lines (section 13 counts them);
  * 13 lines open on ONE shared word (half the sheet, as the original did on
    "I");
  * 4 two-word openings, each shared by 2 consecutive lines (8 lines);
  * 5 lines whose opening word is their own, none shared with another group;
  * the groups are laid out in runs, in a seeded order.

HOW A LINE IS BUILT. Every line is a HEAD (the opening words the group
shares, taken from a drawn sung line) followed by the TAIL of another drawn
sung line (that line from its own opening words on). The result is built from
drawn words and is not itself a line of the collection, which section 17
requires: "the scored text is independent of the text that set the cut" (a
sheet of whole collection lines would be inside the calibration set by
construction). `--check` and the writer both assert that no line of the sheet
is a line of the collection.

THE SEED. `LYRIC_DRAW_SEED`, else `corpus_lines.DEFAULT_SEED`; it is recorded
in the header of the committed file with the tags. The file's header lines are
in square brackets because the reader (`test_floor._sheet`) drops those as
section markers. The committed text does not change when a test run sets
another seed: only regenerating it does.
"""
import os
import random
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import corpus_lines as CL  # noqa: E402

OUT = os.path.join(HERE, "anaphoric.txt")
N_MAIN = 13                # lines on the one shared opening word
MAIN_RUNS = (3, 3, 3, 2, 2)
N_PAIR_HEADS = 4           # two-word openings, 2 lines each
N_SINGLE = 5
TAGS = {"tails": "anaphoric_fixture/tails",
        "main": "anaphoric_fixture/head_main",
        "pair": "anaphoric_fixture/head_pair",
        "single": "anaphoric_fixture/head_single",
        "order": "anaphoric_fixture/order"}


def _norm(s):
    s = unicodedata.normalize("NFC", s).replace("’", "'")
    return " ".join(re.sub(r"[^a-z0-9 ']+", " ", s.lower()).split())


def _first(line, k):
    return [w.lower() for w in CL.words_of(line)[:k]]


def _build(seed_value=None):
    """-> (lines, header): the 26 body lines in order and the header lines."""
    s = CL.seed() if seed_value is None else int(seed_value)
    plain = CL.filter_from(words="6-10", letters=True, is_readable=True)
    where = lambda l: plain(l) and "-" not in l  # noqa: E731
    heads_where = lambda l: where(l) and len(l.split()) >= 6  # noqa: E731

    def words(line):
        return line.split()

    # Heads: one word, four two-word phrases, five single words, none of them
    # sharing a first word (case-folded) with another group.
    used = set()

    def take(candidates, k):
        for line in candidates:
            head = tuple(_first(line, k))
            if len(head) == k and head[0] not in used \
                    and head[0].isalpha():
                used.add(head[0])
                return words(line)[:k]
        raise RuntimeError("no head left in the draw; widen it")

    main = take(CL.lines(40, TAGS["main"], heads_where, s), 1)
    pairs = [take(CL.lines(40, f"{TAGS['pair']}/{i}", heads_where, s), 2)
             for i in range(N_PAIR_HEADS)]
    singles = [take(CL.lines(40, f"{TAGS['single']}/{i}", heads_where, s), 1)
               for i in range(N_SINGLE)]

    tail_sources = CL.lines(N_MAIN + 2 * N_PAIR_HEADS + N_SINGLE + 8,
                            TAGS["tails"], where, s)
    heads = ([main] * N_MAIN + [h for h in pairs for _ in range(2)] + singles)
    # A tail is the rest of a drawn line past ITS OWN opening words, so the
    # sheet's openings are the heads and nothing else.
    out_lines = []
    pool = iter(tail_sources)
    built = []
    for head in heads:
        for src in pool:
            tail = words(src)[len(head):]
            if len(tail) >= 3 and _first(src, 1)[0] != head[0].lower():
                built.append(" ".join(head + tail))
                break
        else:
            raise RuntimeError("tail pool exhausted; draw more")
    # Layout in runs: main-word runs, pair-head blocks, single lines.
    n_main = N_MAIN
    main_lines = built[:n_main]
    pair_lines = [built[n_main + 2 * i: n_main + 2 * i + 2]
                  for i in range(N_PAIR_HEADS)]
    single_lines = built[n_main + 2 * N_PAIR_HEADS:]
    units, k = [], 0
    for run in MAIN_RUNS:
        units.append(main_lines[k:k + run])
        k += run
    units += pair_lines + [[x] for x in single_lines]
    random.Random(f"{s}/{TAGS['order']}").shuffle(units)
    out_lines = [l for u in units for l in u]
    header = [
        "[drawn fixture: regenerate with python3 quality/fixtures/"
        "draw_anaphoric.py; do not edit by hand]",
        f"[seed {s}; tags {', '.join(sorted(TAGS.values()))}]",
        "[each line = a shared opening drawn from one public-domain song line "
        "+ the rest of another; 13 lines share one opening word, 4 openings "
        "of two words are shared by 2 lines each, 5 openings stand alone]",
    ]
    return out_lines, header


def _check(lines):
    """Assert the shape the readers rely on and that no line is a collection
    line."""
    assert len(lines) == 26, len(lines)
    firsts = [CL.words_of(l)[0] for l in lines]
    counts = {}
    for w in firsts:
        counts[w] = counts.get(w, 0) + 1
    top = max(counts.values())
    assert top == N_MAIN, ("the shared opening word must open exactly "
                           f"{N_MAIN} lines", counts)
    corpus = set()
    for _name, ls in CL.collection():
        corpus.update(_norm(l) for l in ls)
    shared = [l for l in lines if _norm(l) in corpus]
    assert not shared, f"{len(shared)} lines are whole collection lines"


def _main(argv):
    lines, header = _build()
    _check(lines)
    if "--check" in argv:
        return 0
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(header + lines) + "\n")
    print(f"wrote {OUT}: {len(lines)} lines, seed {CL.seed()}")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
