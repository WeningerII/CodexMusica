#!/usr/bin/env python3
"""Mechanical fixture lines: seeded dictionary words in fixed frames.

Added 2026-10-27 with the owner-approved deletion of every AI-written song:
fixtures that quoted those songs are replaced by lines no one wrote. A line
here is a FRAME (a closed list of function words and commas) whose open slots
are seeded draws from the staged dictionary (`phonological_twin`'s pool:
words with one CMUdict reading that the staged frequency list also holds),
filtered by the project's own tagger (`quality/features.py`) for the part of
speech each slot needs, in the fixture's own frames (`_FRAMES`). The same
seed gives the same line on every machine with the same staged assets.

Frames:
  stack(seed)       "N, N, N, N, N"          verbless, function-word-poor,
                                              comma-dense: a noun stack (redrawn
                                              until every word reads as a noun)
  phrase(seed)      "the N of the N"          verbless and function-rich
  clause(seed)      "we V the N"              a finite verb (past tense)
  imperative(seed)  "V it, N, do not V it"    imperatives, comma-spliced

Songs:
  pointed_return_song(lex)   two sections that return word for word, one
                             written out in full and one that points back,
                             each with an end word the lexicon cannot read
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

_POOLS = {}

#: THE FRAMES, one definition: each line below is built from its frame, and
#: `_pool` admits a word only where the tagger reads it as its kind in the
#: frames that hold that kind. A frame is function words, commas and open
#: slots named by kind ("noun", "past", "verb"); it holds no content word.
#: Changed 2026-12-11: the pools were filtered in frames of their own with
#: typed content words ("the N of the night", "N, stone, rope", "we V the
#: door", "V it now"), which no line here uses.
_FRAMES = {
    "stack": ("noun", ",", "noun", ",", "noun", ",", "noun", ",", "noun"),
    "phrase": ("the", "noun", "of", "the", "noun"),
    "clause": ("we", "past", "the", "noun"),
    "imperative": ("verb", "it", ",", "noun", ",", "do", "not", "verb", "it"),
}
_KINDS = ("noun", "past", "verb")


def _pool(kind):
    """Sorted dictionary words the tagger reads as `kind` in a frame."""
    if kind in _POOLS:
        return _POOLS[kind]
    from quality.features import _tagger
    from quality.fixtures.phonological_twin import _load
    readings, _ = _load()
    words = sorted(w for w in readings
                   if w.isalpha() and len(w) >= 4 and len(readings[w]) == 1)
    from quality.fixtures.phonological_twin import BLOCKED, FUNCTION
    words = [w for w in words if w not in BLOCKED and w not in FUNCTION]
    freq = set()
    with open(os.path.join(ROOT, "data", "opensubtitles_en_50k.tsv"),
              encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if not line.startswith("#") and line.strip():
                freq.add(line.split("\t")[0].strip().lower())
            if len(freq) >= 8000:
                break
    words = [w for w in words if w in freq]
    tag = _tagger()

    if kind not in _KINDS:
        raise ValueError(kind)

    def reads(name, w, want):
        """The tagger gives `w` the tag `want` in every `kind` slot of the
        frame `name`, the candidate filling EVERY open slot, so the frame's
        own function words are its only context."""
        frame = _FRAMES[name]
        tags = tag([w if t in _KINDS else t for t in frame])
        return all(tags[i][1] == want for i, t in enumerate(frame) if t == kind)

    if kind == "noun":
        frame = lambda w: (reads("stack", w, "NN") and reads("phrase", w, "NN")
                           and not w.endswith(("ed", "ing", "ly")))
    elif kind == "past":
        frame = lambda w: w.endswith("ed") and reads("clause", w, "VBD")
    else:
        frame = lambda w: reads("imperative", w, "VB")
    _POOLS[kind] = [w for w in words if frame(w)]
    return _POOLS[kind]


def _draw(seed, kind, n):
    rng = random.Random(f"{seed}:{kind}")
    pool = _pool(kind)
    return [rng.choice(pool) for _ in range(n)]


def _cap(s):
    return s[0].upper() + s[1:]


def _line(name, seed, end=None):
    """The frame `name` with each open slot a seeded draw of its kind; with
    `end`, the last open slot holds `end` instead of a draw."""
    frame = _FRAMES[name]
    drawn = {k: iter(_draw(seed, k, frame.count(k))) for k in _KINDS
             if k in frame}
    toks = [next(drawn[t]) if t in _KINDS else t for t in frame]
    if end is not None:
        last = max(i for i, t in enumerate(frame) if t in _KINDS)
        toks[last] = end
    return _cap(" ".join(toks).replace(" ,", ","))


#: How many draws `stack`, and `pointed_return_song` for a readable end
#: word, make before they fail by name. Measured 2026-12-11: 623 of 1,000
#: drawn stacks read as nouns throughout, so 50 draws all failing is a
#: chance under 1 in 10^20.
REDRAWS = 50


def stack(seed):
    """`N, N, N, N, N`, redrawn until the tagger reads EVERY word of the line
    as a noun (an NN tag) in the line as the sentencehood layer reads it
    (`sentencehood._tokens`, which drops the commas). A word that passes the
    frame alone can read otherwise beside four other nouns: measured
    2026-12-11, 207 of 1,000 single draws read as no stack at all. The
    tagger is an input `line_is_stacked` reads, never its verdict."""
    from quality import sentencehood as SH              # noqa: PLC0415
    from quality.features import _tagger                # noqa: PLC0415
    tag = _tagger()
    for k in range(REDRAWS):
        line = _line("stack", seed if k == 0 else f"{seed}:draw{k}")
        if all(t.startswith("NN") for _w, t in tag(SH._tokens(line))):
            return line
    raise ValueError(f"PREMISE: none of {REDRAWS} stacks drawn at seed "
                     f"{seed!r} reads as nouns throughout")


def phrase(seed):
    return _line("phrase", seed)


def clause(seed):
    return _line("clause", seed)


def imperative(seed):
    return _line("imperative", seed)


def draft(seed, n, stacked=()):
    """`n` lines: `stack` at the 1-based positions in `stacked`, otherwise
    alternating `clause` and `phrase`."""
    out = []
    for i in range(1, n + 1):
        s = f"{seed}:{i}"
        if i in stacked:
            out.append(stack(s))
        else:
            out.append(clause(s) if i % 2 else phrase(s))
    return out


#: The tag `pointed_return_song` draws under, beside the run's draw seed
#: (`corpus_lines.seed()`), when the caller names no seed.
POINTED_RETURN_SEED = "a written-out return, then one that points back"


def pointed_return_song(lex, seed=None):
    """-> (lines, blueprint, (the written-out function's unread word, the
    pointing function's unread word)): a song the function layer refuses the
    same way twice.

    Two functions that return word for word. One is written out in full both
    times; the other comes back as its first line and a pointer ("…, &c.").
    Each has an end word the lexicon cannot read (two pool nouns run
    together). The layer then raises the same refusal once for each function:
    the first with every failed word on a draft line, the second with words
    that have no draft line, because a pointer's expanded lines are not
    printed.

    Every line is built from the fixture's own frames (2026-12-11; they were
    the typed "Wait for …", "Sing home", "Walk by …", "Come home"). A
    block's first line is a clause whose noun is the unread word; its second
    is a phrase whose end word the lexicon reads, redrawn until it does, so
    each refusal is about the unread word alone.

    Read by `test_pronunciation_choices.py` and by the connector's
    `mcp/test_verdict_view.mjs`, which pairs the same record's rows with its
    findings. It lives here and not in a module of its own because a module
    only tests import is one the `wiring` verb reports as stranded.
    """
    from quality import grid as G                      # noqa: PLC0415
    if seed is None:
        from quality import corpus_lines as CL         # noqa: PLC0415
        seed = f"{CL.seed()}/{POINTED_RETURN_SEED}"
    rng = random.Random(seed)
    key = G.rime_cmudict(lex)
    nouns = sorted(_pool("noun"))
    unread = []
    while len(unread) < 2:
        word = rng.choice(nouns) + rng.choice(nouns)
        if key(word) is None and word not in unread:
            unread.append(word)
    # The layer asks each function in name order, so the function written
    # out in full is the earlier name and its refusal comes first.
    written, pointed = sorted(rng.sample(sorted(
        f for f, d in G.SECTION_FUNCTIONS.items()
        if d.returns_as == "verbatim"), 2))

    def read_end(tag):
        for k in range(REDRAWS):
            line = phrase(f"{seed}/{tag}/{k}")
            if key(line.split()[-1]) is not None:
                return line
        raise ValueError(f"PREMISE: none of {REDRAWS} phrases drawn at "
                         f"seed {seed!r} ends in a word the lexicon reads")

    opening = [_line("clause", f"{seed}/written", end=unread[0]),
               read_end("written")]
    other = [_line("clause", f"{seed}/pointed", end=unread[1]),
             read_end("pointed")]
    blocks = [(written, opening), (pointed, other), (written, opening),
              (pointed, [other[0] + ", &c."])]
    blueprint, bar = {"sections": [], "lines": []}, 1
    for i, (function, block) in enumerate(blocks):
        blueprint["sections"].append(dict(
            name=f"{function}{i}", function=function, bars=len(block),
            start_bar=bar, meter={"beats": 4, "unit": 4}))
        for text in block:
            blueprint["lines"].append(dict(text=text, bar=bar, beat=1,
                                           duration=4))
            bar += 1
    return [l["text"] for l in blueprint["lines"]], blueprint, tuple(unread)


if __name__ == "__main__":
    for x in draft(int(sys.argv[1]) if len(sys.argv) > 1 else 0, 8, (3,)):
        print(x)
