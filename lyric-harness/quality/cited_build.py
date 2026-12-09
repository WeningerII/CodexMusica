#!/usr/bin/env python3
"""BUILD A LINE FROM CITED ROWS — two helpers, one statement of each.

A fixture that needs a line no staged text holds (a minimal edit of a
witness, a degenerate item) does not type that line. It takes a staged row
by citation and replaces named places in it with words taken, by place, from
other cited rows. The only typed things are row numbers, digests and places;
every word the built line holds is a word of the collection, and a row that
moves or changes fails by name (`corpus_lines.CitationMoved`) instead of
building other words.

Used by `quality/figure_exhibits.py` (the constructed contrasts) and
`quality/fwer_family.py` (the degenerate item).
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quality.corpus_lines import cite                          # noqa: E402

#: A word as these helpers count them: a run of letters, with an inner
#: apostrophe or hyphen kept inside it.
TOKEN = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def word(path, row, digest, place):
    """-> word `place` (counted from 0) of the cited row. The row is read by
    `cite`, so the word moves with its row or fails by name."""
    return TOKEN.findall(cite(path, row, digest))[place]


def swap(line, *swaps):
    """-> `line` with word `place` replaced by `word`, for each (place,
    word); everything between the words is the line's own."""
    spans = [m.span() for m in TOKEN.finditer(line)]
    for place, new in sorted(swaps, reverse=True):
        a, b = spans[place]
        line = line[:a] + new + line[b:]
    return line
