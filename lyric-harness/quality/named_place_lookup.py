"""Identical-cut lines whose v1 lookup words differ from the cut.

BB8 (#519 6161601064, A.2) found lines of the English song collection whose
v1 and v2 cuts are IDENTICAL (the same token texts on the same raw
characters) and whose end binding still changed, so the Lyrics page's
named-place notice (which fired only on a changed cut) said nothing there.

THE CAUSE. Under scheme v1, `line_anchors` reads the words before the last by
re-cutting them joined with single spaces (`lex.transcribe(" ".join(
words[:-1]))`, the v1 body of `Lexicon.transcribe`, which applies
`join_spaced_enclitics`). Re-cutting is not idempotent: an enclitic that the
printed line sets apart from its host by punctuation (`word, 's`) is a word of
its own in the cut, the space join turns it into a SPACED enclitic, and the
re-cut joins it to the word before (`word's`). Scheme v2 reads each token at
its own position (`transcribe_tokens`), so `'s` is read alone. The cut did not
change; the LOOKUP WORDS did.

THE CONDITION (src/pages/lyrics.js lyLineCutChanged, the mirror's
CMLyricTokens.v1GraderLookup): on a line whose cut is identical, the line is
changed when v1's lookup words -- `_line_tokens_v1(" ".join(words[:-1]))`
plus the last word -- differ from the cut. It is computed here with the
harness's own functions, not the mirror.

POPULATION. `corpus/song/eng_*.txt`; a sung line is a stripped non-blank line
that does not begin `#`, `---` or `[` (audit_register's rule); voices off
(asides stripped), as the page reads a draft without the voices row.

NOTHING IS SAVED. The collection is read every time: `quality/test_reader.py`
(NamedPlaceLookup) and `scripts/check_lyrics_page.js` (section 7, A.2) call
this file, and no line of the collection is copied into either.

    python3 quality/named_place_lookup.py

prints {"sung_lines", "identical_cut", "lookup_differs": [[file, line], ...]}.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import lyric_harness as LH  # noqa: E402


def sung_lines(root=ROOT):
    """-> (file name, stripped line) for every sung line of the population."""
    for path in sorted((Path(root) / "corpus" / "song").glob("eng_*.txt")):
        for raw in path.read_text(encoding="utf-8").split("\n"):
            line = raw.strip()
            if not line or line.startswith(("#", "---", "[")):
                continue
            yield path.name, line


def identical_cut(line):
    """-> the cut's words when v1 and v2 cut the line identically, else None."""
    old = LH._v1_token_spans(line, True)
    if old is None:
        return None
    cur = [(t.text, tuple(tuple(p) for p in t.pieces))
           for t in LH.reader_line(line, True, scheme="v2").tokens]
    old = [(t, tuple(tuple(p) for p in ps)) for t, ps in old]
    return [t for t, _ in old] if old == cur else None


def lookup_words(words):
    """-> v1's lookup words: the words before the last, re-cut from their
    space-joined text, then the last word."""
    return LH._line_tokens_v1(" ".join(words[:-1]), True) + words[-1:] if words else []


def lookup_differs(words):
    return bool(words) and lookup_words(words) != words


def lookup_differs_lines(root=ROOT):
    """-> [(file, line)]: every identical-cut line whose lookup words differ.

    Exact without cutting every line: `_v1_token_spans` refuses (None) unless
    its token texts are exactly `_line_tokens_v1`'s, so an identical cut's
    words ARE `_line_tokens_v1(line)`, and a line whose lookup on those words
    does not differ cannot qualify."""
    found = []
    for name, line in sung_lines(root):
        if not lookup_differs(LH._line_tokens_v1(line, True)):
            continue
        words = identical_cut(line)
        if words is not None and lookup_differs(words):
            found.append((name, line))
    return found


def scan(root=ROOT):
    """The whole population: how many lines are sung, how many cut
    identically, and which of those the condition names (in file order)."""
    total = identical = 0
    found = []
    for name, line in sung_lines(root):
        total += 1
        words = identical_cut(line)
        if words is None:
            continue
        identical += 1
        if lookup_differs(words):
            found.append([name, line])
    return {"sung_lines": total, "identical_cut": identical, "lookup_differs": found}


if __name__ == "__main__":
    os.chdir(ROOT)
    print(json.dumps(scan(), ensure_ascii=False))
