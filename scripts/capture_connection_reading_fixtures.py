#!/usr/bin/env python3
"""Capture real Library backend records for the connection views' reading cases.

The three committed connection fixtures (`scripts/fixtures/connection-backend*.json`)
all carry `reading_search.state: not_needed`, no witness, no undecided edge and an
empty `reading_dependent_tokens`, so no real backend record exercises a reading
branch on the frontend. This captures one analysis per reading case from the
backend's own acceptance scenarios (lyric-harness/library/test_analysis.py and
test_connection_acceptance.py), in the same {records, identity, summary} shape:

  witness_first      first compatible reading wins; search partial (zeey)
  combination_cap    EDGE_COMBOS=1: undecided edge, reason combination_cap (zeed)
  reading_dependent  a merged word named in domain.reading_dependent_tokens (zeeta)
  refused_cap        MINI_CAP=0: method refused, refusal.kind reading_combinations
                     (zibbet / zoddet)
  declared_reading   a writer-declared pronunciation: applicable_source declared (zwind)
  unlocatable        a word with no reading: applicable_source unlocatable, a null
                     list (zorbleflax, unpatched)

Every word of a case text is made up and patched into the lexicon as the
backend tests patch theirs (`made_up`); no corpus, network or model is touched.
Re-run from the repository root; the script formats its output with the
repository's Prettier so `format:check` holds:
    python3 scripts/capture_connection_reading_fixtures.py
With `--out=PATH` it writes today's captures to PATH, unformatted, and leaves
the committed fixture alone (`scripts/test_connection_reading_fixture.js` runs
it so). A PATH that is the committed fixture itself is formatted like a plain
re-record.
"""
import functools
import json
import os
import subprocess
import sys
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = os.getcwd()   # `--out` is read against the caller's directory
sys.path.insert(0, os.path.join(ROOT, "lyric-harness"))
os.chdir(os.path.join(ROOT, "lyric-harness"))

from library.analysis import AnalysisSession  # noqa: E402
from library.test_analysis import _with_words, _sound, complete, source  # noqa: E402

OUT = os.path.join(ROOT, "scripts", "fixtures", "connection-backend-reading.json")

# NO WORD OF A CASE TEXT IS A DICTIONARY WORD (the owner's rule of 1 Dec 2026:
# no typed lines in tests or the scripts that feed them). Every token is a
# made-up spelling, checked below to be one the lexicon does not read, and is
# given its readings here. The readings of the words around each probe are
# FILLER's: the sounds the earlier typed lines had, word for word and in the
# same positions, so every case keeps its reading structure (a filler read
# two or three ways still multiplies the combinations a cap counts).
FILLER = {
    "zthe": [["DH", "AH0"], ["DH", "AH1"], ["DH", "IY0"]],
    "zis": [["IH1", "Z"], ["IH0", "Z"]],
    "zome": [["HH", "OW1", "M"], ["HH", "OE1", "M"]],
    "zund": [["AH0", "N", "D"], ["AE1", "N", "D"]],
    "ztu": [["T", "UW1"]],
    "zagen": [["AH0", "G", "EH1", "N"], ["AH0", "G", "EY1", "N"]],
    "zeer": [["HH", "IA1", "R"], ["HH", "IA1"]],
    "zame": [["K", "EY1", "M"], ["K", "EE1", "M"]],
    "zwe": [["W", "IY1"]],
    "zring": [["B", "R", "IH1", "NG"]],
    "zbeta": [["B", "EY1", "T", "AH0"]],
    "zbee": [["B", "IY1"]],
    "zbeet": [["B", "IY1", "T"]],
    "zai": [["AY1"]],
    "zaw": [["S", "AO1"]],
    "zthen": [["DH", "EH1", "N"]],
}

CASES = {
    "shared_sound_alternate": dict(
        words={"zanchor": [["Z", "IY0", "T", "AH1"], ["Z", "IY1", "T", "AH0"]],
               "banchor": [["B", "IY1", "T", "AH0"]], "zeel": [["Z", "IY1", "L"]]},
        text="zanchor zis zeer\nzthe banchor zeel", sound=["vowel"], patches={}),
    "repeated_words": dict(
        words={"zeah": [["Z", "AH0"], ["Z", "IY1"]]},
        text="zeah zis zome\nzund zbee zis ztu\nzeah zagen", schemas=["internal rhyme"],
        patches={}),
    "witness_first": dict(
        words={"zeey": [["Z", "IY1"], ["Z", "AH0"]]},
        text="zeey zis zome\nzund zbee zis ztu", schemas=["internal rhyme"], patches={}),
    "combination_cap": dict(
        words={"zeed": [["Z", "IY1", "D"], ["Z", "UW1", "T"]]},
        text="zeed zis zome\nzund zbeet zis ztu", schemas=["internal rhyme"],
        patches={"EDGE_COMBOS": 1}),
    "reading_dependent": dict(
        words={"zeeta": [["Z", "IY1", "T", "AH0"], ["Z", "IY0", "T", "AH1"]]},
        text="zthe zeeta zame\nzwe zring zthe zbeta zome", schemas=["internal rhyme"],
        patches={}),
    "refused_cap": dict(
        words={"zibbet": [["B", "AH1", "T"], ["AH0", "B", "IY1", "T"]],
               "zoddet": [["D", "EH1", "T"], ["AH0", "D", "IY1", "T"]]},
        text="zai zaw zthe zibbet\nzund zthen zthe zoddet", schemas=["perfect rhyme"],
        patches={"MINI_CAP": 0}),
    "declared_reading": dict(
        words={"zwind": [["W", "AY1", "N", "D"], ["W", "IH1", "N", "D"]],
               "zfind": [["F", "AY1", "N", "D"]]},
        text="zwind\nzfind", schemas=["perfect rhyme"], patches={},
        declarations={"pronunciations": [{"line": "zwind", "token": 1, "word": "zwind",
            "phones": ["W", "IH1", "N", "D"], "basis": "dictionary",
            "source": "caller-owned second reading"}]}),
    "unlocatable": dict(
        words={}, text="zthe zorbleflax zame\nzwe zring zthe zbeta zome",
        schemas=["internal rhyme"], patches={}),
}


@functools.lru_cache(maxsize=1)
def _dictionary():
    """The lexicon's own entries, read once and before any case patches it."""
    import lyric_harness as LH
    return LH.Lexicon().entries


def made_up(case):
    """-> the case's lexicon patch: its own words and the filler words its
    text uses. Refuses a spelling the unpatched lexicon reads: a case text
    holds no dictionary word."""
    tokens = case["text"].split()
    words = dict({w: FILLER[w] for w in tokens if w in FILLER}, **case["words"])
    read = [w for w in tokens if _dictionary().get(w)]
    if read:
        raise SystemExit(f"case text holds dictionary words: {read}")
    return words


def capture(case):
    patches = [patch.object(AnalysisSession, k, v) for k, v in case["patches"].items()]
    words = made_up(case)
    with _with_words(words):
        for p in patches:
            p.start()
        try:
            _, rows, last = (_sound(source(case["text"]), case["sound"]) if "sound" in case
                             else complete(source(case["text"]), case.get("declarations"),
                                           schemas=case["schemas"]))
        finally:
            for p in reversed(patches):
                p.stop()
    return {"records": rows, "identity": last["identity"], "summary": last["summary"]}


def main(argv=None):
    """Re-record the committed fixture, or with `--out=PATH` write today's
    captures to PATH (unformatted) and leave the fixture alone.
    `scripts/test_connection_reading_fixture.js` runs it that way on every
    CI run, so a change that breaks this script, or moves what the backend
    returns for these cases, fails a check instead of waiting for the next
    person who re-records."""
    args = sys.argv[1:] if argv is None else argv
    unknown = [a for a in args if not a.startswith("--out=")]
    if unknown:
        raise SystemExit(f"unknown argument(s) {unknown}; the only one is --out=PATH")
    out = next((os.path.join(START, a.split("=", 1)[1]) for a in args), OUT)
    captures = {name: capture(case) for name, case in CASES.items()}
    doc = {"generator": "scripts/capture_connection_reading_fixtures.py", "captures": captures}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    # The committed fixture is formatted however `--out` spells its path (a
    # relative path, or one reached through a link), so `format:check` holds
    # after any re-record.
    if os.path.realpath(out) == os.path.realpath(OUT):
        subprocess.run(["npx", "prettier", "--write", OUT], cwd=ROOT, check=True,
                       stdout=subprocess.DEVNULL)
    print(f"wrote {os.path.relpath(out, ROOT)}: " + ", ".join(
        f"{n} ({len(c['records'])} records)" for n, c in captures.items()))


if __name__ == "__main__":
    main()
