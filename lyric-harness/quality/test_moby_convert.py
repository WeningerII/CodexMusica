#!/usr/bin/env python3
"""Regressions for THE MOBY CONVERTER (quality/moby_convert.py).

The converter's promise is that a Moby transcription becomes ARPAbet only by
the legend, and that everything the legend does not settle is held or
rejected by name rather than guessed. Each section would fail if that broke.

Sections:
  1  legend rows convert exactly (including the reading PR #531 shipped),
     and the legend table itself is pinned symbol by symbol
  2  what the legend does not settle is held or rejected, never guessed
  3  the counted extensions and conventions are logged, so each can be vetoed
  4  the --check CLI: missing input is CANNOT TELL, a different file refuses
  5  the pinned counts AND output digest on the pinned mpron.txt (staged)

Exit 0 all pass; 1 a failure; 2 CANNOT TELL (section 5's input not staged).
"""

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

from quality import moby_convert as M                            # noqa: E402
from quality import corpus_lines as CL                           # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def conv(word, moby):
    log = set()
    return M.convert(moby, log, "review", "-" in word, "all", word), sorted(log)


# The legend, pinned literally (aaREADME's tables). Section 1 holds the
# module's tables to these symbol by symbol, and every expected reading
# below is read off THESE, never off the module under test.
PINNED_V = {'&': 'AE', '(@)': 'EH', 'A': 'AA', 'eI': 'EY', '@': 'AH',
            '-': 'AH', 'E': 'EH', 'i': 'IY', 'I': 'IH', 'aI': 'AY',
            'Oi': 'OY', 'AU': 'AW', 'O': 'AO', 'oU': 'OW', 'u': 'UW',
            'U': 'UH', '@r': 'ER'}
PINNED_C = {'b': 'B', 'tS': 'CH', 'd': 'D', 'f': 'F', 'g': 'G', 'h': 'HH',
            'hw': 'W', 'dZ': 'JH', 'k': 'K', 'l': 'L', 'm': 'M', 'N': 'NG',
            'n': 'N', 'p': 'P', 'r': 'R', 'S': 'SH', 's': 'S', 'T': 'TH',
            'D': 'DH', 't': 'T', 'v': 'V', 'w': 'W', 'j': 'Y', 'Z': 'ZH',
            'z': 'Z'}

# ~~Typed headwords and transcriptions (thorough, long, how, white, glory,
# bach, qat, lemon, blanc, zinnwaldite, ice_cream)~~: REPLACED 2026-12-10.
# Each rule below is asked of a transcription BUILT from legend symbols
# drawn by seed (one symbol per slot), so no lyric word is typed. The
# consonants are the one-letter legend symbols no other rule reads (no h, w,
# j or r, no N, no two-letter or capital symbol); the vowels are full vowels
# no schwa, r or OW rule reads. The converter ignores the headword except to
# count hyphens, so the headword is empty.
_PLAIN_C = ('b', 'd', 'f', 'g', 'k', 'l', 'm', 'n', 'p', 's', 't', 'v', 'z')
_FULL_V = ('&', 'A', 'eI', 'E', 'i', 'I', 'aI', 'Oi', 'AU', 'O', 'u', 'U')


def _symbols(tag, nc, nv):
    import random
    rng = random.Random(f"{CL.seed()}/moby/{tag}")
    return ([rng.choice(_PLAIN_C) for _ in range(nc)],
            [rng.choice(_FULL_V) for _ in range(nv)])


def _shipped_moby_rows():
    """-> [(word, transcription, cmudict-free expected phones or None)]: the
    Moby rows the v2 supplement QUOTES, read with csv off the tracked file
    (not through the supplement loader). The attested row's `basis` names its
    mpron.txt line and transcription and its `phones` are what PR #531
    shipped; the plural row's `basis` quotes two further mpron.txt rows."""
    import csv
    import re
    path = os.path.join(ROOT, "data", "lexicon_supplement_v2.tsv")
    with open(path, encoding="utf-8") as f:
        rows = list(csv.reader((ln for ln in f if not ln.startswith("#")),
                               delimiter="\t"))
    out = []
    for word, phones, source, basis, *_ in rows:
        if not source.startswith("moby:") and "Moby" not in basis:
            continue
        # The two citation shapes the file uses: "mpron.txt L151586:
        # streetlight 'str/i/t,l/aI/t;" and "light L94971 l/aI/t".
        cited = (re.findall(r"L\d+:\s*([a-z]+)\s+([^\s;]+)", basis)
                 + re.findall(r"\b([a-z]+) L\d+ ([^\s;]+)", basis))
        for w, trans in cited:
            if "/" not in trans:
                continue
            out.append((w, trans.rstrip(";"),
                        tuple(phones.split()) if w == word
                        and source.endswith(":attested") else None))
    return out


def test_legend_rows():
    print("\n1. legend rows convert exactly")
    shipped = _shipped_moby_rows()
    attested = [r for r in shipped if r[2] is not None]
    check("PREMISE: the v2 supplement quotes exactly one attested Moby row "
          "with its shipped phones", len(attested) == 1, attested)
    for w, trans, phones in attested:
        got, _ = conv(w, trans)
        check(f"{w} (read off the v2 supplement's attested row) converts to "
              f"the reading PR #531 shipped as moby:3205:attested",
              got == phones, (trans, got, phones))
    quoted = [r for r in shipped if r[2] is None]
    cmu = CL.cmudict()
    plural = [r for r in quoted if r[0].endswith("s") and r[0] in cmu]
    check("PREMISE: the plural row's basis quotes a plural Moby row the "
          "dictionary also reads", len(plural) >= 1, quoted)
    for w, trans, _ in plural:
        got, _ = conv(w, trans)
        check(f"{w} ({trans}, quoted by the plural row): a monosyllable, "
              f"its final cluster kept, as the dictionary reads it",
              got == cmu[w], (got, cmu[w]))
    (c,), _ = _symbols("er", 1, 0)
    got, _ = conv("", f"'{c}/@r/")
    check(f"@r is the legend's ER, stressed by the preceding apostrophe "
          f"('{c}/@r/, built from drawn legend symbols)",
          got == (PINNED_C[c], "ER1"), got)
    (c,), (v,) = _symbols("ng", 1, 1)
    got, _ = conv("", f"{c}/{v}//N/")
    check(f"the SLASHED /N/ is English ng ({c}/{v}//N/, drawn symbols)",
          got == (PINNED_C[c], PINNED_V[v] + "1", "NG"), got)
    # The legend, pinned literally: a symbol remapped in the table (an
    # AE->AA slip passed every count pin, #534 review) fails here by name.
    check("the vowel legend is aaREADME's, symbol by symbol",
          M.LEGEND_V == PINNED_V)
    check("the consonant legend is aaREADME's, symbol by symbol",
          M.LEGEND_C == PINNED_C)


def test_unsettled_is_not_guessed():
    print("\n2. what the legend does not settle is held or rejected")
    (c1, c2, c3), (v1, v2) = _symbols("unsettled", 3, 2)
    got, log = conv("", f"'{c1}/oU/r/{v1}/")
    check("OW before an intervocalic r is held for review",
          got is None and any(t.startswith("review:OW") for t in log), log)
    got, log = conv("", f"{c1}/{v1}/x")
    check("a foreign sound rejects the row", got is None and "reject:foreign" in log, log)
    got, log = conv("", f"q/{v1}/{c1}")
    check("a character outside the legend rejects the row",
          got is None and "reject:non-legend char" in log, log)
    got, log = conv("", f"{c1}/{v1}/{c2}/{v2}/{c3}")
    check("a polysyllable with no stress mark is held, not given a stress",
          got is None and "review:no primary mark (unmarked)" in log, log)
    got, log = conv("", f"{c1}/{v1}/N")
    check("a BARE N (outside slashes) is the foreign nasal and is rejected, "
          "never read as NG (#534 review)",
          got is None
          and "reject:foreign nasal (bare N; English ng is slashed /N/)" in log, log)
    got, log = conv("", f"{c1}/{v1}/{c2}/{v2}")
    check("unbalanced slashes (an odd count) reject the row",
          got is None and "reject:unbalanced slashes" in log, log)
    got, log = conv("", f"{c1}/{v1}/{c2}_{c3}/{v2}/{c1}")
    check("a phrase with no hyphen in its headword is rejected",
          got is None and "reject:phrase" in log, log)


def test_extensions_are_counted():
    print("\n3. extensions and conventions are logged")
    (c,), _ = _symbols("ext", 1, 0)
    got, log = conv("", f"{c}/&//U/")
    check("/&//U/ (undocumented) reads as AW and is counted as an extension",
          got == (PINNED_C[c], "AW1") and "ext:/&//U/ -> AW" in log, (got, log))
    cmu = CL.cmudict()
    mono = [r for r in _shipped_moby_rows()
            if r[2] is None and not r[0].endswith("s") and r[0] in cmu]
    check("PREMISE: the plural row's basis quotes an unmarked monosyllable "
          "Moby row the dictionary reads", len(mono) >= 1, mono)
    for w, trans, _ in mono:
        got, log = conv(w, trans)
        check(f"an unmarked monosyllable takes primary stress by a counted "
              f"convention ({w} {trans}, quoted by the plural row)",
              got == cmu[w]
              and "convention:monosyllable stress 1 (unmarked in source)" in log,
              (got, log))
    (c,), (v,) = _symbols("hw", 1, 1)
    got, log = conv("", f"hw/{v}/{c}")
    check("the hw->W merger is a logged convention, not a silent mapping",
          got == ("W", PINNED_V[v] + "1", PINNED_C[c])
          and "convention:hw->W (wine/whine merger; CMUdict has no HW)" in log, log)


def test_cli():
    print("\n4. the --check CLI")
    script = os.path.join(HERE, "moby_convert.py")
    missing = os.path.join(tempfile.mkdtemp(), "mpron.txt")
    r = subprocess.run([sys.executable, script, "--check", f"--mpron={missing}"],
                       capture_output=True, text=True)
    check("a missing mpron.txt is CANNOT TELL, exit 2",
          r.returncode == 2 and "CANNOT TELL" in r.stdout, r.stdout.strip())
    with open(missing, "w", encoding="latin-1") as fh:
        (c1, c2), (v,) = _symbols("cli", 2, 1)
        fh.write(f"{CL.nonword('moby/cli-headword')} {c1}/{v}/{c2}\n")
    r = subprocess.run([sys.executable, script, "--check", f"--mpron={missing}"],
                       capture_output=True, text=True)
    check("a file that is not the pinned mpron.txt is refused, exit 1",
          r.returncode == 1 and "REFUSED" in r.stdout, r.stdout.strip())


def test_pinned_counts():
    print("\n5. the pinned counts on the pinned mpron.txt")
    path = M.staged_mpron()
    code, lines = M.check(path)
    if code == 2:
        print("  CANNOT TELL  " + lines[0])
        return False
    check("--check reproduces the pinned counts and the digest of every "
          "converted reading", code == 0, "; ".join(lines))
    return True


if __name__ == "__main__":
    test_legend_rows()
    test_unsettled_is_not_guessed()
    test_extensions_are_counted()
    test_cli()
    staged = test_pinned_counts()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED")
        sys.exit(1)
    if not staged:
        print("CANNOT TELL: sections 1-4 pass; section 5 needs mpron.txt staged")
        sys.exit(2)
    print("ALL PASS")
