#!/usr/bin/env python3
"""draw_capacity_filler.py — the capacity matrix's draft, drawn by seed from
the song collection.

THE OWNER'S RULE (1 Dec 2026). No typed writing in the engine's or the
connector's tests and tools. `scripts/measure_verb_memory.py` grades and
repairs a draft sized to each generated plan; that draft was typed (ten
openings crossed with sixty end words). It is now drawn here, by seed and
tag, with `lyric-harness/quality/corpus_lines.py`.

WHAT IT WRITES. `--out=DIR` gets two files:
  * `filler.txt`: one sung line per row, as many as the largest declared
    workload (`check_lyrics_capacity.SIZES`). A smaller workload takes the
    first lines, as it did from the typed filler.
  * `filler.json`: the receipt. The seed and the tag; the filter; the
    sha256 of the `cmudict.dict` the readability filter read; the sha256
    of the lines; and every drawn line passed over, with its reason.

WHERE IT RUNS. On the CI runner, from the checkout, before the measured
container starts. The image ships no `corpus/` (`quality/release_assets.py`
refuses one in a release), so the draw cannot run inside it.
`.github/workflows/capacity-matrix.yml` copies the image's own
`cmudict.dict` into the checkout first, so the draw reads the dictionary
the measured image reads, and the receipt's sha256 shows it.

THE LINES. Plain lines (letters, spaces and ordinary punctuation, no dash
or double quote) of 6 to 9 words and at most 50 characters, every word of
which the dictionary reads: the shape of the typed filler's lines, which
the grade read whole. A line whose last word an earlier kept line already
ends on is passed over and printed, so no end word repeats, as none
repeated in the typed filler.

EXIT 2, with the reason, when the corpus or the dictionary is missing, or
the draw leaves fewer lines than the largest workload needs. There is no
typed fallback.

Usage:
  python3 scripts/draw_capacity_filler.py --out=DIR [--seed=N]
"""

import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HARNESS = os.path.join(ROOT, "lyric-harness")
TAG = "measure-verb-memory/filler"
WORDS = "6-9"
MAX_CHARS = 50
#: Lines drawn. The draw is keyed by (seed, tag, n), so this stays fixed; a
#: draw that passes over more than DRAWN - largest workload lines refuses.
DRAWN = 64


def largest_workload():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from check_lyrics_capacity import SIZES
    return max(SIZES)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def keep_distinct_ends(drawn, words_of):
    """-> (kept, passed_over): the drawn lines in order, a line passed over
    when its last word is one an earlier kept line already ends on."""
    kept, passed_over, ends = [], [], set()
    for d in drawn:
        words = words_of(d["line"])
        last = words[-1] if words else ""
        if last in ends:
            passed_over.append({"line": d["line"], "file": d["file"],
                                "reason": f"its last word, “{last}”, ends an earlier kept line"})
            continue
        ends.add(last)
        kept.append(d)
    return kept, passed_over


def refuse(reason):
    print(f"REFUSED — {reason}", flush=True)
    return 2


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int)
    args = ap.parse_args(argv)
    sys.path.insert(0, HARNESS)
    from quality import corpus_lines as CL
    if not os.path.isdir(CL.SONG_DIR):
        return refuse(f"the song collection is missing: {CL.SONG_DIR}")
    dictionary = os.path.join(CL.ROOT, "cmudict.dict")
    if not os.path.isfile(dictionary):
        return refuse(f"the pronunciation dictionary is missing: {dictionary}")
    need = largest_workload()
    seed = CL.seed() if args.seed is None else args.seed
    where = CL.filter_from(WORDS, MAX_CHARS, is_readable=True, plain=True)
    try:
        drawn = CL.draw(DRAWN, TAG, where, seed)
    except CL.PoolTooSmall as error:
        return refuse(str(error))
    kept, passed_over = keep_distinct_ends(drawn, CL.words_of)
    for p in passed_over:
        print(f"filler: passed over “{p['line']}” ({p['file']}): {p['reason']} "
              f"(draw seed={seed} tag={TAG})", flush=True)
    if len(kept) < need:
        return refuse(f"the draw kept {len(kept)} lines with distinct last words, fewer than "
                      f"the largest workload's {need} (seed={seed} tag={TAG})")
    lines = [d["line"] for d in kept[:need]]
    text = "\n".join(lines) + "\n"
    receipt = {
        "version": 1, "seed": seed, "tag": TAG,
        "filter": {"words": WORDS, "max_chars": MAX_CHARS, "plain": True, "readable": True},
        "drawn": DRAWN, "lines": need,
        "lines_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "cmudict_sha256": sha256_file(dictionary),
        "files": [d["file"] for d in kept[:need]],
        "passed_over": passed_over,
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "filler.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(args.out, "filler.json"), "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"filler: {need} lines drawn (seed={seed} tag={TAG}), "
          f"{len(passed_over)} passed over, cmudict sha256 {receipt['cmudict_sha256'][:12]}",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
