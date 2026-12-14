#!/usr/bin/env python3
"""Regressions for quality/relations.py — one per producer defect fixed.

Every case here was a MEASURED failure before the fix, quoted in the docstring
of the code that fixes it. The naming follows quality/RHYME_COVERAGE.md §4,
"The thirteen defects (no new coordinate)", so a failure here names the row it
reopened.

This file also carries the file's baseline inventory, because the number of
schemas that RUN is the honest measure of the module and the number that are
DECLARED is not. Both are asserted so a change to either is visible.

`relations.py` transcribes nothing: `phon` is any object with `.syllabify()`.
The English adapter below is a TEST FIXTURE over CMUdict, not part of the
module and not a declared phonology — quality/phonology/ has no `eng`, which is
MISSING F-1, and this fixture does not close it.

Run: python3 quality/test_relations.py
"""
import dataclasses
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import lyric_harness as lh                       # noqa: E402
import quality.relations as R                    # noqa: E402
from quality.phonology import Syllable           # noqa: E402
from quality.phonology import fin, som           # noqa: E402
from quality import corpus_lines as CL           # noqa: E402
from quality.fixtures import drawn_blueprints as DB  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# ---------------------------------------------------------------------------
# The fixture phonology
# ---------------------------------------------------------------------------

_LEX = [None]


def _lex():
    if _LEX[0] is None:
        _LEX[0] = lh.Lexicon()
    return _LEX[0]


class EnglishFixture:
    """CMUdict General American, first pronunciation. A fixture, not a
    declaration: it takes one pronunciation per word and therefore cannot
    represent a homograph (defect P11, open — see the last test)."""
    language = "eng"

    def syllabify(self, word):
        w = lh.fold_apostrophes(word).lower()
        prons = _lex().entries.get(w)
        if not prons:
            p, _ = _lex().transcribe_word(word)
            if not p:
                return []
            prons = [p]
        return [Syllable(text="".join([*d["onset"], d["nucleus"], *d["coda"]]),
                         onset=tuple(d["onset"]), nucleus=d["nucleus"],
                         coda=tuple(d["coda"]),
                         prominence=1 if d["stress"] in (1, 2) else 0,
                         moras=1 + len(d["coda"]))
                for d in lh.syllabify(prons[0])]


class HomographFixture(EnglishFixture):
    """CMUdict with EVERY pronunciation kept, as a KNOWLEDGE SET per channel.

    P11's other half, built here rather than in `quality/phonology` because
    `Syllable.nucleus` is a `str` there and that module is not this cell's to
    change. It exists so the knowledge-set path is exercised through
    `realise()` and not only through the predicates — a coordinate reachable
    only from a unit test is the fourth inert coordinate wearing a fix.

    Only single-syllable words with an equal syllable count across
    pronunciations are merged; anything else falls back to the first reading,
    which is a REFUSAL to over-claim rather than an alignment guess.
    """

    def syllabify(self, word):
        w = lh.fold_apostrophes(word).lower()
        prons = _lex().entries.get(w) or []
        readings = [super(HomographFixture, self).syllabify(word)]
        for p in prons[1:]:
            readings.append(
                [Syllable(text="".join([*d["onset"], d["nucleus"],
                                        *d["coda"]]),
                          onset=tuple(d["onset"]), nucleus=d["nucleus"],
                          coda=tuple(d["coda"]),
                          prominence=1 if d["stress"] in (1, 2) else 0,
                          moras=1 + len(d["coda"]))
                 for d in lh.syllabify(p)])
        base = readings[0]
        if len(readings) == 1 or any(len(r) != len(base) for r in readings):
            return base
        out = []
        for i, s in enumerate(base):
            nucs = frozenset(r[i].nucleus for r in readings)
            codas = frozenset(tuple(r[i].coda) for r in readings)
            out.append(Syllable(
                text=s.text, onset=s.onset,
                nucleus=(next(iter(nucs)) if len(nucs) == 1 else nucs),
                coda=(next(iter(codas)) if len(codas) == 1 else codas),
                prominence=s.prominence, moras=s.moras))
        return out


ENG = EnglishFixture()
DECL = {"language": "eng"}


def stream(lines, **kw):
    # M-39: THE FIXTURES DECLARE THEIR OWN STANZA GROUND, and `False` is the
    # declaration "every line is in one stanza".  These fixtures are four-line
    # quatrains, so that is true of them; what it is NOT is the silence that
    # `stanzas=None` now records, and the difference is the whole of M-39.
    # Before `Frames.stanza_source` existed the two were the same vector and a
    # `forall stanza` figure could not tell an unframed stream from a
    # one-stanza poem.  §M-39 below pins the undeclared case.
    kw.setdefault("stanzas", False)
    return R.build_stream(lines, ENG, declaration=dict(DECL, **kw.pop(
        "declaration", {})), **kw)


# ---------------------------------------------------------------------------
# Drawn text (the owner's rule of 1 Dec 2026: no typed song text)
# ---------------------------------------------------------------------------

#: A word as it is spelled: letters joined by apostrophes, the pattern
#: `corpus_lines.words_of` reads with, without the lower-casing. On a plain
#: line (no hyphen, no curly quote) it parts the words as they are printed.
_SPELLED = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")


def _spelled(line):
    """-> the line's words as printed (case kept), by plain spelling."""
    return _SPELLED.findall(line)


def _drawable(words="3-8"):
    """-> a `where` keeping plain readable sung lines of `words` words whose
    every word has one dictionary reading (`DB.one_reading`): the lines this
    file draws, so no fixture turns on a reading the reader leaves open."""
    base = CL.filter_from(words, plain=True, is_readable=True)
    return lambda line: base(line) and DB.one_reading(line)


def _rhyme_pairs(n, tag, where=None):
    """-> n drawn rhyme pairs (`CL.draw_pairs`), no two on one rhyme key, so
    no line of one pair rhymes a line of another by the dictionary."""
    out, keys = [], set()
    for k in range(n):
        pair = CL.draw_pairs(1, f"{tag}/{k}", "rhyme", where=lambda line: (
            (where is None or where(line))
            and CL.end_key(line, "rhyme") not in keys))[0]
        keys.add(CL.end_key(pair[0], "rhyme"))
        out.append(pair)
    return out


#: THE COLLECTION SONG `metidja.txt` COPIED, read at its place in the
#: collection (the owner's team, 2026-12-10: collection text copied into the
#: repo is read from the collection, `CL.cite`): its sixteen sung lines, by
#: row and the first ten hex digits of the row's sha256, in
#: `corpus/song/eng_british_robert_browning.txt` (two verses with their
#: burdens, rows 229-247). The copy differs from
#: the rows in two marks: a comma after row 235's last word, and `--` where
#: the copy prints an em dash on row 243; neither is a word.
METIDJA_SONG = "song/eng_british_robert_browning.txt"
METIDJA_ROWS = ((229, "b2803037f1"), (230, "0e6b57eaaa"), (231, "0090fd75c5"),
                (232, "b2803037f1"), (233, "79f9020a4b"), (234, "c65763814a"),
                (235, "399cc9bc56"), (237, "07086aa0aa"), (239, "f7411e5b94"),
                (240, "bf8162eabb"), (241, "5bff8d62f3"), (242, "e0a63b5638"),
                (243, "bae586da7f"), (244, "b1b06c0c2e"), (245, "3b0ac7d3b2"),
                (247, "e0a63b5638"))


def _metidja_lines():
    """-> the cited song's sixteen sung lines, read from the collection."""
    return [CL.cite(METIDJA_SONG, row, digest) for row, digest in METIDJA_ROWS]


_METIDJA_FILE = [None]


def _metidja_file():
    """-> a temporary file holding the cited lines, one per line, for the
    checks that run `relations.py` on a FILE; removed when the run ends."""
    if _METIDJA_FILE[0] is None:
        import atexit
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as fh:
            fh.write("\n".join(_metidja_lines()) + "\n")
        atexit.register(os.unlink, fh.name)
        _METIDJA_FILE[0] = fh.name
    return _METIDJA_FILE[0]


_READINGS = [None]


def _readings():
    """-> {word: [phones, ...]}: EVERY reading `cmudict.dict` gives a word,
    read as text (`CL.cmudict` keeps only the first)."""
    if _READINGS[0] is None:
        out = {}
        with open(os.path.join(HERE, "..", "cmudict.dict"),
                  encoding="utf-8") as f:
            for raw in f:
                parts = raw.split("#")[0].split()
                if len(parts) < 2 or raw.startswith(";;;"):
                    continue
                out.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(),
                               []).append(tuple(parts[1:]))
        _READINGS[0] = out
    return _READINGS[0]


# ---------------------------------------------------------------------------
# Whole populations (owner, 2026-12-11: "wherever possible"). A check about
# one word, a pair of words or one line runs over every case its rule
# applies to, with nothing drawn: every plain dictionary word, every word
# the English collection ends a sung line on, or every qualifying sung line.
# Expectations come from the raw phones of `cmudict.dict` (`_readings()`),
# the spelling, or the tables declared here; never from the code under test.
# ---------------------------------------------------------------------------

#: The reader's respelling of a stressed vowel before R, DECLARED as a table
#: (as `test_meter_rules.py` declares its RESPELLED): raw EH/AE/EY before R
#: are heard as EA (square), IH/IY before R as IA (near), UH/UW before R as
#: UA (cure). The heard vowel a check expects is computed with it.
HEARD_BEFORE_R = {"EH": "EA", "AE": "EA", "EY": "EA", "IH": "IA", "IY": "IA",
                  "UH": "UA", "UW": "UA"}

_POPULATIONS = {}


def _cached(fn):
    def get():
        if fn.__name__ not in _POPULATIONS:
            _POPULATIONS[fn.__name__] = fn()
        return _POPULATIONS[fn.__name__]
    get.__name__ = fn.__name__
    get.__doc__ = fn.__doc__
    return get


@_cached
def _plain_words():
    """-> every word of `cmudict.dict` spelled in plain lower-case letters,
    in the file's order."""
    return [w for w in _readings() if re.fullmatch(r"[a-z]+", w)]


@_cached
def _end_vocabulary():
    """-> every word the English collection ends a sung line on
    (`CL._end_words()`), sorted."""
    return sorted({w for ws in CL._end_words().values() for w in ws})


def _distinct(readings):
    out = []
    for r in readings:
        if r not in out:
            out.append(r)
    return out


def _one_reading(w):
    """True when `cmudict.dict` gives the word exactly one distinct reading."""
    return len(_distinct(_readings().get(w, ()))) == 1


def _first(w):
    return _readings()[w][0]


def _nsyl(phones):
    return sum(1 for p in phones if p[-1].isdigit())


def _primary(phones):
    """-> the index of the last primary-stressed vowel, or None."""
    at = [i for i, p in enumerate(phones) if p[-1] == "1"]
    return at[-1] if at else None


def _rhyme_key(phones):
    """-> the phones from the last primary-stressed vowel to the end, stress
    marks dropped; None when no vowel is primary-stressed or a stressed vowel
    follows that one."""
    at = _primary(phones)
    if at is None or any(p[-1] in "12" for p in phones[at + 1:]):
        return None
    return tuple(re.sub(r"\d", "", p) for p in phones[at:])


def _onset_before(phones):
    """-> the phone before the last primary-stressed vowel ("" when that
    vowel opens the word or follows a vowel)."""
    at = _primary(phones)
    return "" if at == 0 or phones[at - 1][-1].isdigit() else phones[at - 1]


def _coda(phones):
    """-> the consonant phones after the last vowel."""
    out = []
    for p in reversed(phones):
        if p[-1].isdigit():
            break
        out.append(p)
    return tuple(reversed(out))


def _heard_vowel(phones, at=None):
    """-> the vowel at `at` (by default the last primary-stressed one) as the
    reader hears it: the raw vowel, respelled by `HEARD_BEFORE_R` when an R
    follows it; None when there is no such vowel."""
    at = _primary(phones) if at is None else at
    if at is None:
        return None
    v = phones[at][:-1]
    after = phones[at + 1] if at + 1 < len(phones) else None
    return HEARD_BEFORE_R.get(v, v) if after == "R" else v


def _one_syllable(words):
    """-> the words with one distinct reading of one syllable, in the order
    given."""
    return [w for w in words if _one_reading(w) and _nsyl(_first(w)) == 1]


def _monosyllables(words):
    """-> the one-syllable, one-reading words (`_one_syllable`) whose vowel
    is primary-stressed, in the order given: a rhyme key and a heard stressed
    vowel need one. Prints how many it leaves out."""
    ones = _one_syllable(words)
    out = [w for w in ones if _primary(_first(w)) is not None]
    print(f"        left out, one syllable with no primary stress: "
          f"{len(ones) - len(out)}")
    return out


def _group(words, key):
    out = {}
    for w in words:
        k = key(w)
        if k is not None:
            out.setdefault(k, []).append(w)
    return out


def _pairs_within(groups, keep=lambda a, b: True):
    """-> every pair (a < b) of words in one group that `keep` admits."""
    out = []
    for ws in groups.values():
        ws = sorted(ws)
        out += [(a, b) for i, a in enumerate(ws) for b in ws[i + 1:]
                if keep(a, b)]
    return sorted(out)


def _perfect_pairs(words):
    """-> every perfect-rhyme pair of the words, by their first readings: the
    same rhyme key (`_rhyme_key`) on different onsets (`_onset_before`)."""
    return _pairs_within(
        _group(words, lambda w: _rhyme_key(_first(w))),
        lambda a, b: _onset_before(_first(a)) != _onset_before(_first(b)))


def _first_per_class(pairs, cls):
    """-> the first pair, in sorted order, of each class `cls` names: one
    pair per class, chosen by the rule and not by a seed."""
    out = {}
    for p in sorted(pairs):
        out.setdefault(cls(p), p)
    return list(out.values())


@_cached
def _sung_lines():
    """-> every sung line of the English collection as (file, line), in
    the collection's order."""
    return [(name, line) for name, lines in CL.collection() for line in lines]


def _lines_where(where):
    return [line for _name, line in _sung_lines() if where(line)]


def _counted(label, n):
    """Print how many cases a rule read; a rule that read none fails."""
    print(f"        {label}: {n}")
    if not n:
        check(f"{label}: the rule read no case", False)
    return n


def _opens_on_vowel(phones):
    """True when the reading's first phone is a vowel (no onset)."""
    return bool(phones) and phones[0][-1].isdigit()


@_cached
def _sain_lafarog_triples():
    """-> (homophone triples, homograph triples), each [(x, y, z), ...]: the
    three words of a `cynghanedd sain lafarog` (x ~ y the odl, y ~ z the
    zero-onset link), GENERATED from `cmudict.dict` (TYPED→DRAWN 2026-12-11,
    owner: "figure out how"; it replaces the typed `eight ate in`).

    The pool: the plain words of one syllable and one reading
    (`_monosyllables`) whose reading opens on a vowel. HOMOPHONE triples:
    every ordered pair (x, y) of two pool words whose readings are the same
    phones, so x ~ y agree in vowel and coda and y has no onset. HOMOGRAPH
    triples: every plain word y read two or more distinct ways, each
    reading one syllable opening on a vowel with its vowel primary-stressed,
    the readings on two or more rhyme keys (`_rhyme_key`): x is the first
    plain monosyllable (`_monosyllables`, in sorted order, any onset) other
    than y on the rhyme key of y's FIRST reading, so x ~ y holds on
    one reading of y and not on another. In both, z is the first pool word
    in sorted order that is neither x nor y. A homograph with no such x is
    left out and counted."""
    mono = _monosyllables(_plain_words())
    pool = sorted(w for w in mono if _opens_on_vowel(_first(w)))

    def third(x, y):
        return next(w for w in pool if w not in (x, y))
    homophones = [(x, y, third(x, y))
                  for a, b in _pairs_within(_group(pool, lambda w: tuple(
                      _first(w)))) for x, y in ((a, b), (b, a))]
    by_key = _group(mono, lambda w: _rhyme_key(_first(w)))
    homographs, lone = [], []
    for y in _plain_words():
        rs = _distinct(_readings()[y])
        keys = [_rhyme_key(r) for r in rs]
        if not (len(rs) > 1 and None not in keys and len(set(keys)) > 1
                and all(_nsyl(r) == 1 and _opens_on_vowel(r) for r in rs)):
            continue
        x = next((w for w in sorted(by_key.get(keys[0], ())) if w != y),
                 None)
        if x is None:
            lone.append(y)
        else:
            homographs.append((x, y, third(x, y)))
    print(f"        lafarog homographs left out, no word on their first "
          f"reading's rhyme key: {len(lone)} {lone[:6]}")
    return homophones, homographs




# ---------------------------------------------------------------------------
# 0. The inventory. Measured, not read.
# ---------------------------------------------------------------------------

# TYPED→DRAWN 2026-12-11 (owner: "figure out how"): ~~QUATRAIN = ["The
# cat sat on the mat", "He wore a funny hat", "I sang beneath the moon",
# "And whistled her a tune"]~~. Drawn, under the shape the checks that read
# it need (`_drawn_quatrain`).


def _quatrain():
    """-> a fresh copy of `_drawn_quatrain()`."""
    return list(_drawn_quatrain())


@_cached
def _drawn_quatrain():
    """-> four drawn sung lines in the shape the inventory and the checks
    after it read: AABB, two rhyme pairs drawn by `_rhyme_pairs` on two
    different rhyme keys (`CL.end_key`), each pair on two different onsets
    (`CL.draw_pairs`), so the dictionary gives exactly two perfect rhymes,
    lines 1-2 and 3-4. Every line plain, readable and of one reading per
    word (`_drawable()`), and its last word ONE syllable: the inventory's
    count has `penult` and `final_unstressed` refuse at the SPAN, which
    names nothing in a one-syllable end word."""
    keep = _drawable()

    def one_syllable_end(line):
        return keep(line) and _nsyl(_first(CL.words_of(line)[-1])) == 1
    (a1, a2), (b1, b2) = _rhyme_pairs(2, "relations/quatrain",
                                      one_syllable_end)
    print(f"        drawn quatrain: {[a1, a2, b1, b2]} ({CL.said()})")
    return [a1, a2, b1, b2]


#: THE SUPERSEDED REGISTRY SIZE, and where it may still be written. The
#: registry went 77 -> 78 on 2026-09-15 (a61fe4e69, M-40); 77 is the value a
#: tired edit leaves standing, so it is the one searched for (the pattern is
#: the claim's shapes: `77 schemas`, `77 live`, `all 77`, `the 77`, ...).
#: The compound `77-schema door` is NOT matched: it is M-116's ruling name
#: (2026-08-25) and MISSING.md M-140's title, a name rather than a count.
STALE_REGISTRY_COUNT = 77
_STALE_COUNT = re.compile(
    r"(?<![\d.,~])\b77\b(?!\d|[.,]\d|%|~|-)\s*"
    r"(?:(?:schemas?|SCHEMAS|live|askable|figures|names|NAMES|relations)\b"
    r"|`schema:`)"
    r"|\b(?:all|ALL|All|of the|OF THE|the|THE|its) 77\b(?!\d|[.,]\d|%|~|-)")
_DATE = re.compile(r"20\d\d-\d\d-\d\d")
#: The key form, `schemas:` or `"schemas":` followed by the superseded
#: count, which the prose pattern above does not read (review of #396,
#: 2026-09-25).
_STALE_COUNT_KEY = re.compile(r"\bschemas?\b[`'\"]?\s*:\s*`?77\b(?!\d)")
#: The day the registry went 77 -> 78 (commit a61fe4e69). A date is evidence
#: that a 77 is history only if it is on or before this day: a later date
#: stamped beside an unstruck 77 is a live false claim with a date on it.
_REGISTRY_77_UNTIL = "2026-09-15"
_STRUCK = re.compile(r"~~(?:(?!\n\s*\n).)*?~~", re.S)
#: DATED FILES: a record of the day it names, true of that day's registry.
#: A path carrying a date (`*_2026-..`), a RESULTS or
#: PREREGISTRATION document, the 2026-08-10 coverage report, and the two
#: registers, whose every entry is dated and whose live claims
#: `verify_entries.py` re-derives.
_DATED_FILE = re.compile(r"20\d\d-\d\d-\d\d|RESULTS|PREREGISTRATION|"
                         r"^quality/RHYME_COVERAGE\.md$|^MISSING\.md$|"
                         r"^BACKLOG\.md$")
#: VERBATIM QUOTATIONS of an earlier literal, which a strike would falsify.
STALE_COUNT_QUOTED = {
    "quality/audit_register.py": "The literal here was `traditions declared "
                                 "on\n    %d schemas and populated on ZERO`"
                                 % STALE_REGISTRY_COUNT,
}


def stale_registry_count_sites(root, extra=None):
    """-> (["path:line", ...], files scanned): every line stating the
    superseded registry size as a live claim. A line is history, and passes,
    when the figure is struck (`~~77~~`, a strike may wrap), when the line
    also states the current size, or when a date stamps it — on the line or
    within the three lines above it in the same paragraph (doctrine 17)."""
    import subprocess
    try:
        files = subprocess.run(["git", "ls-files", "*.py", "*.md"], cwd=root,
                               capture_output=True, text=True,
                               check=True).stdout.split("\n")
    except (OSError, subprocess.CalledProcessError):
        files = [os.path.relpath(os.path.join(d, f), root)
                 for d, _, fs in os.walk(root) for f in fs
                 if f.endswith((".py", ".md"))]
    texts = {}
    for rel in sorted(set(f for f in files if f)):
        if _DATED_FILE.search(rel) or rel.startswith("corpus/"):
            continue
        try:
            with open(os.path.join(root, rel), encoding="utf-8") as fh:
                texts[rel] = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
    texts.update(extra or {})
    cur = str(len(R.REGISTRY))
    out = []
    for rel, text in texts.items():
        if rel in STALE_COUNT_QUOTED:
            text = text.replace(STALE_COUNT_QUOTED[rel],
                                "\n" * STALE_COUNT_QUOTED[rel].count("\n"))
        clean = _STRUCK.sub(lambda m: "\n" * m.group(0).count("\n"), text)
        raw, lines = text.split("\n"), clean.split("\n")
        for i, ln in enumerate(lines):
            if not (_STALE_COUNT.search(ln) or _STALE_COUNT_KEY.search(ln)) \
                    or re.search(rf"\b{cur}\b", ln):
                continue
            window = []
            for r in reversed(raw[max(0, i - 3):i + 1]):
                if window and not r.strip().strip("#").strip():
                    break
                window.append(r)
            if not any(d <= _REGISTRY_77_UNTIL for r in window
                       for d in _DATE.findall(r)):
                out.append(f"{rel}:{i + 1}")
    return out, len(texts)


def test_inventory():
    print("\n0. the inventory — DECLARED, REACHABLE and RUNNING are three "
          "different numbers")
    # REPINNED 2026-10-30 (`MISSING.md` M-323): ~~78~~ 80, after `internal
    # assonance` and `internal consonance` were declared.
    # REPINNED 2026-11-22 (owner's ruling: the declared trite pairs come out, and `trite rhyme` with them):
    # ~~80~~ 79.
    check("79 schemas are declared", len(R.REGISTRY) == 79,
          f"{len(R.REGISTRY)} in REGISTRY; all_schemas() is the accessor. "
          f"There is no SCHEMAS attribute and never was.")
    # THE PROSE THAT STATES THE REGISTRY'S SIZE IS HELD TO IT (2026-09-25,
    # doctrine 48). The registry went 77 -> 78 on 2026-09-15 (commit
    # a61fe4e69, `chain rhyme (interlocking scheme)`) and live prose went on
    # saying 77 for ten days, because the pin above was the only instrument
    # and nothing tied a sentence to it. Every live site now carries the
    # superseded figure struck (doctrine 17) and the current one after it;
    # this reads each current figure back, so the next declared schema turns
    # this red at every site that must be re-read, not at none of them.
    _n = len(R.REGISTRY)
    # 2026-10-30 (M-323): a site may strike more than one superseded
    # figure before the current one (`~~77~~ ~~78~~ 80`); `_S` skips them.
    _S = r"(?:~~\d+~~\s+(?:#:\s+)?)*"
    _sites = {
        "lyric_harness.py": r"~~77~~ " + _S + r"(\d+) named relation",
        "HANDBOOK.md": r"~~77~~ " + _S + r"(\d+)",
        "MISSING.md": r"~~77~~ " + _S + r"(\d+) schemas since",
        "quality/figures.py": r"~~77~~ " + _S + r"(\d+)",
        "quality/plan.py": r"~~77~~ " + _S + r"(\d+)",
        "quality/relations.py": r"~~77~~ " + _S + r"(\d+)",
        "quality/relations_null.py": r"~~77~~\s+(?:#:\s+)?" + _S + r"(\d+)",
        "quality/rhyme_types.py": r"~~77~~ " + _S + r"(\d+)",
        "quality/slots.py": r"~~77~~ " + _S + r"(\d+)",
        "quality/test_capabilities.py": r"~~77~~ " + _S + r"(\d+)",
        "quality/test_null_shapes.py": r"~~77~~ " + _S + r"(\d+)",
        "quality/schema_census.py": r"which is (\d+)\s+since",
    }
    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _bad = {}
    for _rel, _pat in _sites.items():
        with open(os.path.join(_root, _rel), encoding="utf-8") as _fh:
            _got = [int(x) for x in re.findall(_pat, _fh.read())]
        if not _got or any(x != _n for x in _got):
            _bad[_rel] = _got
    check(f"every live prose site stating the registry size says {_n}, "
          f"read back from {len(_sites)} files (doctrine 48)", not _bad,
          f"stale or missing: {_bad}")
    # THE NEGATIVE HALF (review of #396, 2026-09-25). The read-back above
    # holds the sites it names; it cannot see a site it does not name, and
    # the review found eleven more still saying 77. So the superseded count
    # is also searched for EVERYWHERE, and may stand only as history.
    _stale, _scanned = stale_registry_count_sites(_root)
    check(f"no live, unstruck '{STALE_REGISTRY_COUNT} schemas' claim in the "
          f"{_scanned} tracked .py/.md files outside the dated records "
          f"(doctrine 17)", _scanned > 100 and not _stale,
          "; ".join(_stale[:8]))
    _planted = stale_registry_count_sites(_root, extra={
        "quality/planted.py": "# the %d schemas are all in the default\n"
                              % STALE_REGISTRY_COUNT,
        # a LATER date does not make an unstruck 77 history
        "quality/planted_dated.py": "# As of 2026-09-25 the registry has "
                                    "%d schemas.\n" % STALE_REGISTRY_COUNT,
        # the key form
        "quality/planted_key.py": "# PINNED already pins `schemas: %d`.\n"
                                  % STALE_REGISTRY_COUNT,
        "quality/planted_ok.py": "# the ~~77~~ 78 schemas, and 77 before "
                                 "2026-09-15\n"})[0]
    check("...and the search can fail: a planted live claim is caught and a "
          "struck or dated one is not, and a date after the 77 -> 78 day "
          "does not excuse one",
          sorted(_planted) == ["quality/planted.py:1",
                               "quality/planted_dated.py:1",
                               "quality/planted_key.py:1"], _planted)
    _gone = [p for p in STALE_COUNT_QUOTED if not os.path.exists(
        os.path.join(_root, p))]
    check("...and every verbatim-quotation exemption still names a real "
          "file", not _gone, _gone)
    check("4 named QUERIES are recorded as NOT types", len(R.QUERIES) == 4)
    check("the entry point is build_stream(), not Stream.from_lines",
          not hasattr(R.Stream, "from_lines") and callable(R.build_stream))

    st = stream(_quatrain())
    rep = R.capability_report(st)
    ran = refused = raised = 0
    findings = {}
    for name, s in R.REGISTRY.items():
        try:
            res = R.realise(s, st)
        except Exception as e:                                # noqa: BLE001
            raised += 1
            print(f"        RAISED {name}: {type(e).__name__}: {e}")
            continue
        if isinstance(res, R.Refusal):
            refused += 1
        else:
            ran += 1
            findings[name] = len(res)
    check("nothing raises on a plain English quatrain", raised == 0,
          f"ran={ran} refused={refused} raised={raised}")
    # REPINNED 2026-09-22 from 46/32: the three sain figures now JUDGE
    # (token-member figures in `_full_shape`) and the 平仄 template refuses
    # for its declared inputs (`tonal_template`, `tone`), not for want of
    # member bindings. No schema refuses as an unsupported shape any more.
    _shape_refusals = [n for n, s in R.REGISTRY.items()
                       if isinstance(R.realise(s, st), R.Refusal)
                       and R.realise(s, st).kind == "unsupported_shape"]
    check("no schema refuses as an unsupported shape",
          _shape_refusals == [], str(_shape_refusals))
    # REPINNED 2026-10-30 (`MISSING.md` M-323) from ~~49 of 78~~: the two
    # interior schemas run on the quatrain; nothing else moved.
    # REPINNED 2026-10-31 (M-311 F1, R2's mosaic ruling) from ~~51 of 80~~:
    # mosaic rhyme compares under the phonology's `reduced_vowel` quotient,
    # which this fixture phonology does not declare, so it refuses by name
    # with the four P14 schemas below.
    # REPINNED 2026-11-22 (owner's ruling: the declared trite pairs come out, and `trite rhyme` with them):
    # ~~50 of 80~~, refused ~~30~~ 29. It refused here for the `trite`
    # quotient this fixture never declared; nothing that ran moved.
    check("50 of 79 run; the rest refuse for capabilities and spans",
          ran == 50 and refused == 29,
          f"ran={ran} refused={refused}; capability_report says "
          f"{len(rep['reachable'])} reachable "
          f"(2 of those refuse at the SPAN, which is correct: 'penult' and "
          f"'final_unstressed' name nothing at a one-syllable end word). "
          f"WAS 53/24 until P14: `family rhyme`, `multisyllabic rhyme`, "
          f"`proest` and the 同用 schema compare a channel at a DECLARED "
          f"GRAIN, and a plain English declaration supplies none of the three "
          f"quotients, so they refuse by name instead of answering at the "
          f"identity. Four schemas moved from the wrong column to the honest "
          f"one; nothing else in the inventory moved.")
    _q = {n: getattr(R.realise(R.REGISTRY[n], st), "capability",
                     "<RAN — did not refuse>")
          for n in ("family rhyme", "multisyllabic rhyme", "proest",
                    "Middle Chinese end rhyme (同用 group)")}
    check("...and the four are refused for the QUOTIENT they name, not for "
          "some other missing capability",
          _q == {"family rhyme": "quotient:manner",
                 "multisyllabic rhyme": "quotient:manner",
                 "proest": "quotient:vowel_class",
                 "Middle Chinese end rhyme (同用 group)": "quotient:同用"},
          f"{_q}. "
          "M-15 was that the 同用 schema fired on four lines of English and "
          "nothing in the output could say the tradition had not matched. It "
          "is structural now: an English declaration authorises no 平水韻 "
          "grouping, so the schema cannot run at all rather than running and "
          "being labelled RULE SHAPE ONLY afterwards.")
    nonzero = {k: v for k, v in findings.items() if v}
    # TYPED→DRAWN 2026-12-11 (owner: "figure out how"): RESTATED, ~~"a
    # four-line AABB quatrain yields findings for >= 15 schemas"~~. On the
    # typed quatrain 19 schemas fired; on drawn ones the count is a property
    # of the draw (11 to 23 over 40 draws), so a floor on it is no claim
    # about the instrument. What the drawn shape ENTAILS is read from the
    # registry instead: every schema whose two spans are one span rule at
    # the line-final token; whose every channel is an AGREE on `nucleus` or
    # `coda`; which requires no capability; which does not require an
    # unmatched remainder on one side (`require_a`/`require_b`: a syllable a
    # one-syllable end word lacks); and whose placements only place lines
    # (`both_line_final`, `different_lines`, `line_gap_at_most`), which two
    # adjacent lines meet. A perfect rhyme of one-syllable end words agrees
    # on both channels over the whole word, so each of them must find
    # something on the drawn couplets.
    _placing = ("both_line_final", "different_lines", "line_gap_at_most")
    entailed = sorted(
        n for n, sch in R.REGISTRY.items()
        if sch.spans[0] == sch.spans[-1]
        and sch.spans[0].locus == "line_final_token"
        and sch.channels and not sch.requires
        and not str(sch.unmatched).startswith("require")
        and all(p.kind in _placing and p.polarity for p in sch.placement)
        and all(isinstance(c.predicate, R.Agree)
                and c.channel in ("nucleus", "coda") for c in sch.channels))
    check("a drawn AABB quatrain yields findings for every schema its two "
          "end rhymes entail by declaration",
          bool(entailed) and set(entailed) <= set(nonzero),
          f"entailed {entailed}; silent "
          f"{sorted(set(entailed) - set(nonzero))}; {len(nonzero)} schemas "
          f"found something")
    check("perfect rhyme finds the two drawn couplets' end rhymes, and "
          "nothing else", findings.get("perfect rhyme") == 2)


# ---------------------------------------------------------------------------
# P0. line_final vs the line_final_token locus — the largest single loss
# ---------------------------------------------------------------------------

def test_p0_unreadable_final_token():
    print("\nP0. declared lexical endpoints survive unreadability without moving")
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~a drawn
    # rhyme pair of lines, `CL.draw_pairs(1, "relations/p0", "rhyme",
    # where=_drawable())`~~. Every perfect-rhyme pair (`_perfect_pairs`) of
    # the line-final words with one dictionary reading, each word a line of
    # its own. The whole dictionary's pairs (1.7 million) are too many; the
    # claim is about a line's END word, so the line-final words keep it. The
    # non-word put after each line's word and, below, before it is drawn
    # (`CL.nonword`), as before: it is the defect, not the population.
    nw = CL.nonword("relations/p0")
    pairs = _perfect_pairs([w for w in _end_vocabulary() if _one_reading(w)])
    _counted("perfect-rhyme pairs of one-reading line-final words",
             len(pairs))
    print(f"        drawn non-word: {nw!r} ({CL.said()})")
    perfect = R.REGISTRY["perfect rhyme"]
    bad = {k: [] for k in ("borrow", "final", "count", "bridge", "head")}
    for a, b in pairs:
        st = stream([f"{a} {nw}", f"{b} {nw}"])
        if not (len(R.realise(perfect, st)) == 0
                and len(R.realise(perfect, stream([a, b]))) == 1):
            bad["borrow"].append((a, b))
        if [u.token_text for u in st.units if u.line_final] != []:
            bad["final"].append((a, b))
        if not ({u.line_tokens for u in st.units} == {2}
                and st.unreadable == [(0, 1, nw), (1, 1, nw)]):
            bad["count"].append((a, b))
        if R.line_pairs_for(perfect, st).verdict((1, 2)) is not None:
            bad["bridge"].append((a, b))
        st2 = stream([f"{nw} {a}", f"{nw} {b}"])
        if [u.token_text for u in st2.units if u.line_initial] != []:
            bad["head"].append((a, b))

    def said(k):
        return f"{len(pairs)} pairs read; {len(bad[k])} fail: {bad[k][:4]}"
    check("an unreadable final token cannot borrow the preceding rhyme",
          bool(pairs) and not bad["borrow"], said("borrow"))
    check("line_final remains at the declared lexical boundary",
          bool(pairs) and not bad["final"], said("final"))
    check("the raw token count and unreadable evidence remain exact",
          bool(pairs) and not bad["count"], said("count"))
    check("a missing endpoint is unjudged through the mandate bridge",
          bool(pairs) and not bad["bridge"], said("bridge"))
    check("the same boundary rule holds at the line head",
          bool(pairs) and not bad["head"], said("head"))


# ---------------------------------------------------------------------------
# P1. ChannelRule.required
# ---------------------------------------------------------------------------

def test_p1_required():
    print("\nP1. `required=False` is REPORTED, not ENFORCED (Snorri's fegra)")
    base = dict(spans=(R.END_ANCHOR, R.END_ANCHOR), align="anchor",
                placement=(R.Placement("both_line_final"),),
                identity=(R.DISTINCT,))
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~two drawn
    # rhyming one-syllable words, `CL.draw_word_pairs(1, "relations/p1",
    # "rhyme", ...)`~~. Every perfect-rhyme pair of the plain dictionary
    # words of one syllable and one reading, so their codas are the same.
    pairs = _perfect_pairs(_monosyllables(_plain_words()))
    _counted("perfect-rhyme pairs of one-syllable plain words", len(pairs))

    soft = R.RelationSchema(
        name="probe-soft",
        channels=(R.ChannelRule("nucleus", R.AGREE, "anchor"),
                  R.ChannelRule("coda", R.DIFFER, "anchor", required=False)),
        **base)
    hard = R.RelationSchema(
        name="probe-hard",
        channels=(R.ChannelRule("nucleus", R.AGREE, "anchor"),
                  R.ChannelRule("coda", R.DIFFER, "anchor")),
        **base)

    hard_bad, soft_bad, kept_bad = [], [], []
    for pair in pairs:
        st = stream(list(pair))
        si = R.realise(soft, st, keep="all")
        hi = R.realise(hard, st, keep="all")
        if not (len(hi) == 1 and hi[0].verdict is False):
            hard_bad.append(pair)
        if not (len(si) == 1 and si[0].verdict is True):
            soft_bad.append((pair, [i.verdict for i in si]))
        elif not (("coda", 0, si[0].reads[1][2]) == si[0].reads[1]
                  and si[0].reads[1][2].value is False):
            kept_bad.append(pair)
    check("a required channel that reads False fails the pair",
          bool(pairs) and not hard_bad,
          f"{len(pairs)} pairs read; {len(hard_bad)} fail: {hard_bad[:4]}")
    check("a required=False channel that reads False does NOT",
          bool(pairs) and not soft_bad,
          f"{len(pairs)} pairs read; {len(soft_bad)} with a soft verdict "
          f"other than True (was False): {soft_bad[:4]}")
    check("the non-required read is still on the Instance",
          bool(pairs) and not soft_bad and not kept_bad,
          f"filtered out of the verdict, kept in the record; {len(kept_bad)} "
          f"fail: {kept_bad[:4]}")


# ---------------------------------------------------------------------------
# P3. assemble(): forall
# ---------------------------------------------------------------------------

def test_p3_forall():
    print("\nP3. `forall` must actually quantify — monorhyme means ONE sound")
    mono = R.REGISTRY["monorhyme / leash"]

    from quality.fixtures import drawn_blueprints as DB
    web = DB.mandate_web()
    family = [web[n] for n in (2, 4, 18, 40)]
    two_sounds = stream(family[:2] + [web[1], web[3]])
    edges = R.realise(mono, two_sounds, keep="all")
    check("two distinct rhyme families give two TRUE edges", len(edges) == 2)
    check("...and is NOT monorhyme: two components, no finding",
          R.assemble(mono, edges, two_sounds) == [],
          "was one frame finding covering two different rhyme sounds")

    real = stream(family)
    e2 = R.assemble(mono, R.realise(mono, real, keep="all"), real)
    check("a real monorhyme IS found", len(e2) == 1 and len(e2[0][1]) == 6)
    check("the finding carries a verdict", e2[0][2] is True,
          f"(frame, edges, verdict) = ({e2[0][0]}, {len(e2[0][1])}, "
          f"{e2[0][2]}) — it used to be a 2-tuple with no verdict at all")

    partial = stream(family[:3] + [web[1]])
    e3 = R.assemble(mono, R.realise(mono, partial, keep="all"), partial)
    check("one line outside the leash defeats the forall", e3 == [],
          "3 of 4 lines rhyming is not a monorhyme over the frame")


# ---------------------------------------------------------------------------
# P4 / P5. identity
# ---------------------------------------------------------------------------

# TYPED→DRAWN 2026-12-11 (owner: "figure out how"): ~~ROOTS, a typed root
# table of seven words~~. The roots P4 declares are read from the
# dictionary now (`_verb_exceptions`) or derived by rule (`w` ~ `w`+ing).


@_cached
def _verb_exceptions():
    """-> [(form, lemma), ...]: every row of WordNet's verb exception list
    (`corpora/wordnet/verb.exc` under `quality.features.nltk_data_dir()`,
    the staged directory `quality/fetch_data.py --research` fills and
    `quality/senses.py` reads its WordNet release from: the inflected forms
    WordNet's suffix rules do not reach) that names one lemma, both words
    plain dictionary words whose first reading holds a vowel, in the file's
    order. No list found is no rows, which the check counts as a rule that
    read no case."""
    from quality.features import nltk_data_dir
    words = set(_plain_words())
    out = []
    try:
        fh = open(os.path.join(nltk_data_dir(), "corpora", "wordnet",
                               "verb.exc"), encoding="utf-8")
    except OSError:
        return out
    with fh:
        for raw in fh:
            parts = raw.split()
            if (len(parts) == 2 and parts[0] != parts[1]
                    and all(w in words and _nsyl(_first(w)) for w in parts)):
                out.append(tuple(parts))
    return out


def test_p4_identity_resource():
    print("\nP4. an identity RESOURCE is a fact about a WORD, not a syllable")
    sch = R.RelationSchema(
        name="probe-root", spans=(R.END_WORD, R.END_WORD), align="flush_right",
        identity=(R.IdentityRule("morpheme_root", R.AGREE),))

    def verdict(a, b, roots, key="morphology"):
        def root(u):
            return roots.get(u.token_text.lower(), u.token_text.lower())
        st = stream([a, b], declaration={"resources": {key: root}})
        res = R.realise(sch, st, keep="all")
        if isinstance(res, R.Refusal):
            return f"REFUSAL({res.capability})"
        return res[0].verdict if res else "no pair"

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~sing ~
    # singing and love ~ loving, typed, read through `ROOTS`~~. Every plain
    # dictionary word `w` whose `w`+ing is also a plain dictionary word, with
    # the root resource declaring `w` the root of both. Filter: `w`'s first
    # reading holds a vowel (a word with none, sh, is no syllable to carry a
    # root).
    words = set(_plain_words())
    stems = [w for w in _plain_words() if w + "ing" in words]
    pairs = [(w, w + "ing") for w in stems if _nsyl(_first(w))]
    _counted("w ~ w+ing pairs read", len(pairs))
    print(f"        left out, w having no vowel: {len(stems) - len(pairs)} "
          f"{[w for w in stems if not _nsyl(_first(w))]}")
    by_key = {"morphology": [], "morpheme_root": [], "none": []}
    for a, b in pairs:
        roots = {a: a, b: a}
        for key in ("morphology", "morpheme_root"):
            st = stream([a, b], declaration={"resources": {key: lambda u, r=roots: r.get(
                u.token_text.lower(), u.token_text.lower())}})
            res = R.realise(sch, st, keep="all")
            if isinstance(res, R.Refusal) or not res or res[0].verdict is not True:
                by_key[key].append((a, b))
        if not isinstance(R.realise(sch, stream([a, b])), R.Refusal):
            by_key["none"].append((a, b))

    def said(key, more=""):
        return (f"{len(pairs)} pairs read; {len(by_key[key])} fail: "
                f"{by_key[key][:4]}{more}")
    check("every w ~ w+ing agrees on its declared root (sing ~ singing, "
          "love ~ loving)", bool(pairs) and not by_key["morphology"],
          said("morphology", "; was False: ('sing',) compared against "
               "('sing','sing')"))
    # TYPED→DRAWN 2026-12-11 (owner: "figure out how"): ~~sing ~ sung,
    # typed, read through `ROOTS`~~. Every irregular form ~ its lemma in
    # WordNet's verb exception list (`_verb_exceptions`), the lemma declared
    # the root of both: forms WordNet's own suffix rules do not reach (sang,
    # abode, abetted), so no ending stripped makes them one word.
    irregular = _verb_exceptions()
    _counted("WordNet verb exceptions, form ~ lemma", len(irregular))
    apart = [(f, l, v) for f, l in irregular
             for v in [verdict(f, l, {f: l, l: l})] if v is not True]
    check("every irregular form ~ its lemma agrees on the declared root",
          bool(irregular) and not apart,
          f"{len(irregular)} pairs read; {len(apart)} fail: {apart[:4]}")
    # ~~sing ~ love, typed~~. Every stem of the w ~ w+ing population against
    # the next stem in the file's order, each declared its own root. Every
    # pair of stems is 4,034,220 pairs (2,841 stems), past the 60 s bound by
    # far; the next-stem rule reads each stem twice, in 2,840 pairs.
    voiced = [a for a, _b in pairs]
    neighbours = list(zip(voiced, voiced[1:]))
    _counted("stem ~ next stem pairs", len(neighbours))
    joined = [(a, b, v) for a, b in neighbours
              for v in [verdict(a, b, {})] if v is not False]
    check("two different stems, each its own declared root, do NOT agree",
          bool(neighbours) and not joined,
          f"{len(neighbours)} pairs read; {len(joined)} fail: {joined[:4]}")

    check("`resources` keyed on the CAPABILITY name resolves",
          bool(pairs) and not by_key["morphology"], said("morphology"))
    check("`resources` keyed on the LEVEL name resolves too",
          bool(pairs) and not by_key["morpheme_root"],
          said("morpheme_root", "; capabilities()/provides() demanded "
               "'morphology' and evaluate() looked up 'morpheme_root'; no "
               "declaration could satisfy both"))
    check("with no resource at all it REFUSES, naming the capability",
          bool(pairs) and not by_key["none"], said("none"))


def test_p5_token_identity():
    print("\nP5. token identity collapses by COORDINATE, never by string")
    sch = R.RelationSchema(
        name="probe-tok", spans=(R.WHOLE_LINE, R.WHOLE_LINE),
        align="flush_left", identity=(R.IdentityRule("token", R.AGREE),))

    def verdict(a, b):
        st = stream([a, b])
        res = R.realise(sch, st, keep="all")
        return res[0].verdict if res and not isinstance(res, R.Refusal) else None

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~one drawn
    # line said twice against itself said once, and one drawn line holding a
    # word of two or more syllables against itself (`CL.lines(1,
    # "relations/p5/...", _drawable("2-6"))`)~~. Every sung line of two to
    # six words whose every word has one reading (`_drawable("2-6")`), and of
    # those every line holding a word of two or more syllables.
    keep = _drawable("2-6")
    lines = _lines_where(keep)
    poly = [l for l in lines if any(CL.syllables(w) >= 2
                                    for w in CL.words_of(l))]
    _counted("sung lines of two to six one-reading words", len(lines))
    _counted("...of which hold a word of two or more syllables", len(poly))
    twice = [l for l in lines if verdict(f"{l} {l}", l) is not False]
    once = [l for l in lines if verdict(l, l) is not True]
    polys = [l for l in poly if verdict(l, l) is not True]
    check("a line said twice is NOT the same token sequence as the line said "
          "once",
          bool(lines) and not twice,
          f"{len(lines)} lines read; {len(twice)} fail: {twice[:4]}. "
          "was True — dict.fromkeys deduped the repeat away, which is exactly "
          "the distinction a refrain or an incremental repetition rests on")
    check("a line IS the same token sequence as itself",
          bool(lines) and not once,
          f"{len(lines)} lines read; {len(once)} fail: {once[:4]}")
    check("a repeat still collapses its own syllables",
          bool(poly) and not polys,
          f"two syllables of one token are one token; {len(poly)} lines "
          f"read; {len(polys)} fail: {polys[:4]}")


# ---------------------------------------------------------------------------
# P6. PresentVsAbsent
# ---------------------------------------------------------------------------

def test_p6_present_vs_absent():
    print("\nP6. additive / subtractive rhyme is an EXTENSION, not an absence")
    add, sub = R.REGISTRY["additive rhyme"], R.REGISTRY["subtractive rhyme"]

    def v(schema, a, b):
        st = stream([a, b])
        res = R.realise(schema, st, keep="all")
        return res[0].verdict if res and not isinstance(res, R.Refusal) else None

    # RHYME_COVERAGE.md's own ADDITIVE PAIR LIST, cited by NAME rather than by
    # line number: the number this used to carry pointed at the subtractive
    # line before §2 grew and missed by two after it.
    from pathlib import Path
    import re
    from quality import corpus_lines as CL
    record = (Path(__file__).with_name("RHYME_COVERAGE.md")).read_text()
    match = re.search(r"^- additive `([^`]+)` → \*\*5/5", record, re.M)
    if match is None:
        raise AssertionError("the published five-case additive record is missing")
    examples = [tuple(pair.split("/")) for pair in match[1].split(", ")]
    assert len(examples) == 5
    for a, b in examples:
        check(f"additive: {a}/{b}", v(add, a, b) is True,
              "all five read False before the fix")
    a, b = next((a, b) for a, b in examples if CL.final_coda(a))
    check("...and the same pair is NOT subtractive in that order", v(sub, a, b) is False)
    check("subtractive is the same structure with the members exchanged", v(sub, b, a) is True)
    a, b = next((a, b) for a, b in examples if not CL.final_coda(a))
    check("the total-absence case still passes", v(add, a, b) is True,
          "proper extension is strictly weaker than the old emptiness test")
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~a drawn
    # perfect rhyme of closed one-syllable line-final words, and a drawn word
    # on the first's vowel with another one-consonant coda
    # (`CL.draw_word_pairs(1, "relations/additive/perfect", ...)`,
    # `CL.draw_words(1, "relations/additive/divergent", ...)`)~~. The plain
    # dictionary words of one syllable and one reading closed by ONE
    # consonant: every perfect-rhyme pair of them; and, for the divergent
    # codas, one pair per (heard vowel, pair of codas): the first such pair
    # in sorted order, the vowel heard by `HEARD_BEFORE_R`. Every pair of the
    # second kind is 1.9 million; the verdict reads only the vowel and the
    # two codas, so one pair per class asks every distinct question.
    closed = [w for w in _monosyllables(_plain_words())
              if len(_coda(_first(w))) == 1]
    perfect = _perfect_pairs(closed)
    divergent = _first_per_class(
        _pairs_within(_group(closed, lambda w: _heard_vowel(_first(w))),
                      lambda a, b: _coda(_first(a)) != _coda(_first(b))),
        lambda p: (_heard_vowel(_first(p[0])),
                   frozenset(_coda(_first(w)) for w in p)))
    _counted("perfect-rhyme pairs of closed one-syllable words", len(perfect))
    _counted("(heard vowel, coda pair) classes, one pair each",
             len(divergent))
    bad = [p for p in perfect if v(add, *p) is not False]
    check("a perfect rhyme is NOT additive", bool(perfect) and not bad,
          f"{len(perfect)} pairs read; {len(bad)} fail: {bad[:4]}")
    bad = [p for p in divergent if v(add, *p) is not False]
    check("a coda that is not an extension is not additive",
          bool(divergent) and not bad,
          f"{len(divergent)} pairs read; {len(bad)} fail: {bad[:4]}")


# ---------------------------------------------------------------------------
# P7. _project across a second declaration
# ---------------------------------------------------------------------------

def test_p7_project():
    print("\nP7. a second SURFACE that re-tokenises cannot be read "
          "position-wise, and must say so")
    import re as _re
    # DRAWN 2026-12-10 (typed words, round 3): ~~"it's my birthday
    # today"~~. A drawn line holding a word with an apostrophe inside it,
    # which the second surface below cuts in two.
    keep = _drawable()

    def apostrophe_splits(line):
        """Doctrine 65: the mark belongs to the DECLARATION. A second surface
        cutting the line differently is the intended usage."""
        return _re.findall(r"[^\W\d_]+", line)

    class Graphemic:
        def syllabify(self, w):
            parts = _re.findall(r"[^aeiouy]*[aeiouy]+[^aeiouy]*", w.lower())
            return [Syllable(text=p, onset=(), nucleus=p, coda=())
                    for p in (parts or [w])]

    # PREMISE 2026-12-11: ~~any drawn line holding an apostrophe word~~.
    # The draw keeps only a line holding at least one word (as `R.tokenise`
    # cuts it, the tokens both surfaces below are built on) whose vowel-letter
    # groups (`Graphemic`) are as many as its dictionary syllables (`ENG`):
    # `_project` aligns a unit only where the two counts agree, so a line
    # with no such word has no position to project, whatever the guard does.
    # Measured over the 760 lines below: 758 kept, 2 excluded
    # ("Columbia's glorious name.", "Hope's passionate farewell.").
    def _aligns(line):
        g = Graphemic()
        return any(len(g.syllabify(t)) == len(ENG.syllabify(t))
                   for t in R.tokenise(line))

    TXT = CL.lines(1, "relations/p7", lambda l: keep(l) and any(
        "'" in w for w in CL.words_of(l)) and _aligns(l))
    print(f"        drawn: {TXT} ({CL.said()})")

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible") for the
    # refusal: ~~the drawn line above~~. Every sung line of three to eight
    # one-reading words holding a word with an apostrophe inside it.
    apostrophe_lines = _lines_where(lambda l: keep(l) and any(
        "'" in w for w in CL.words_of(l)))
    _counted("sung lines holding a word with an apostrophe inside it",
             len(apostrophe_lines))
    read_wrong = []
    for line in apostrophe_lines:
        base = stream([line])
        base.alt["orthography"] = R.build_stream(
            [line], Graphemic(), tokeniser=apostrophe_splits,
            declaration={"language": "eng-ortho"})
        got = [R.DEFAULT_CHANNELS.read(u, "grapheme", base, "orthography")
               for u in base.units]
        if got != [None] * len(base.units):
            read_wrong.append((line, got))
    check("every read on the divergent surface refuses",
          bool(apostrophe_lines) and not read_wrong,
          f"{len(apostrophe_lines)} lines read; {len(read_wrong)} fail: "
          f"{read_wrong[:3]}. was graphemes read off the wrong tokens — once "
          f"the apostrophe split a word in two, every later word read the "
          f"grapheme of the token before it, silently")

    # the guard is on DIVERGENCE, not on having a second surface at all.
    # PREMISE 2026-12-11: ~~KEPT ON THE DRAWN LINE: over every line above,
    # two project nothing ... A finding about the fixture, reported; the
    # check keeps its draw.~~ Over every line above, two ("Columbia's
    # glorious name.", "Hope's passionate farewell.") project nothing,
    # because this fixture's graphemic syllables (vowel-letter groups)
    # differ in number from the dictionary's on every word of them (`name`:
    # two letter groups, one syllable), so no position aligns. That is the
    # claim's precondition, not its failure: the draw is narrowed to
    # `_aligns` above, the drawn line is checked against it by name, and
    # over the whole population the rule is shown to be exactly the
    # precondition — every kept line projects, every excluded one does not.
    check("PREMISE: the drawn line holds a word whose vowel-letter groups "
          "are as many as its dictionary syllables, so some position aligns",
          bool(TXT) and _aligns(TXT[0]), f"{TXT}")

    def _projects(lines):
        agree = stream(lines)
        agree.alt["orthography"] = R.build_stream(
            lines, Graphemic(), declaration={"language": "eng-ortho"})
        return [R.DEFAULT_CHANNELS.read(u, "grapheme", agree, "orthography")
                for u in agree.units]
    ok = _projects(TXT)
    check("a surface that agrees on the tokenisation still projects",
          any(v is not None for v in ok),
          f"{ok}")
    aligned = [line for line in apostrophe_lines if _aligns(line)]
    unaligned = [line for line in apostrophe_lines if not _aligns(line)]
    _counted("of them, lines holding a word the two surfaces syllabify "
             "alike (kept by the draw)", len(aligned))
    print(f"        excluded by the draw: {len(unaligned)} {unaligned[:4]}")
    bad = ([("kept, projects nothing", line) for line in aligned
            if all(v is None for v in _projects([line]))]
           + [("excluded, projects", line) for line in unaligned
              if any(v is not None for v in _projects([line]))])
    check("...and over every such line the rule is exactly the projection's "
          "precondition: each kept line projects, each excluded one does not",
          bool(aligned) and not bad,
          f"{len(aligned)} kept, {len(unaligned)} excluded; {len(bad)} fail: "
          f"{bad[:3]}")

    # ── P7b. MISSING.md F-3 — dialect orthography is a per-dialect SYSTEM ──
    # Pinned rather than cited. The two readers disagree on EVERY such sung line
    # about what a dialect elision mark IS: relations.tokenise strips every
    # one, lyric_harness.line_tokens keeps every one, and nothing discloses
    # the divergence. (Until 2026-08-21 they ALSO disagreed on the diaeresis;
    # that half closed with F-4a and the entry's transcript was corrected on
    # 2026-09-09, so only the elision half is live — asserting the dead half
    # would be a guard that is red on day one.) The seam the remedy needs
    # exists and is unused: build_stream takes tokeniser=, and every
    # occurrence in production is that DEFAULT, never a caller overriding it.
    import glob as _glob
    import os as _os
    # DRAWN 2026-12-10 (typed words, round 3): ~~"The greäve wer wide my
    # Jeäne an' a-vallen o' the sky i'th' hall 'ithin 'twer"~~, a composite
    # of dialect words no song prints on one line. A drawn line holding a
    # word that opens or closes on an elision mark and a lower-case word
    # with a diaeresis; both read off the line by plain spelling. Such lines
    # sit in few files, so the draw asks for one.
    def _words(line):
        return [t.strip(",.;:!?") for t in line.split()]

    def _elided(line):
        return tuple(t for t in _words(line) if "'" in t[:1] + t[-1:]
                     and _SPELLED.fullmatch(t.strip("'")))

    def _diaeresis(line):
        return [t for t in _words(line) if t.isalpha() and t == t.lower()
                and any(c in "äëïöü" for c in t)]

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~one drawn
    # such line, `CL.lines(1, "relations/p7b", ..., min_files=1)`~~. Every
    # sung line of the collection that meets the same rule.
    _dialects = _lines_where(lambda line: (
        all(c.isalpha() or c in " ,.;:!?'" for c in line)
        and _elided(line) and _diaeresis(line)
        # a spaced enclitic (`There 's`) is a word's own ending, not a mark
        and not set(_words(line)) & {"'s", "'ll", "'re", "'ve", "'d", "'m"}))
    _counted("sung lines with an elision mark and a diaeresis",
             len(_dialects))
    _disagree = []
    for _dialect in _dialects:
        _rel = R.tokenise(_dialect)
        _lh = lh.line_tokens(_dialect)
        _marks = _elided(_dialect)
        _umlaut = _diaeresis(_dialect)[0]
        if not (all(m not in _rel for m in _marks)
                and all(m in _lh for m in _marks)
                and _umlaut in _rel and _umlaut in _lh):
            _disagree.append((_dialect, _marks, _umlaut))
    _root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    _overrides = []
    for _f in _glob.glob(_os.path.join(_root, "quality", "*.py")) + [
            _os.path.join(_root, "lyric_harness.py")]:
        if _os.path.basename(_f).startswith("test_"):
            continue
        for _n, _line in enumerate(open(_f, encoding="utf-8"), 1):
            if "tokeniser=" in _line and "tokenise" not in _line.split(
                    "tokeniser=", 1)[1][:20]:
                _overrides.append(f"{_os.path.basename(_f)}:{_n}")
    check("two readers, every staged line, opposite decisions about a "
          "dialect elision mark — and the per-dialect seam is present and "
          "unused (MISSING.md F-3)",
          bool(_dialects) and not _disagree and _overrides == [],
          f"{len(_dialects)} lines read: tokenise stripped every line's "
          f"marks, line_tokens kept them, both kept its diaeresis word; "
          f"{len(_disagree)} fail: {_disagree[:3]}; tokeniser= overrides in "
          f"production: {_overrides or 'none'}")


# ---------------------------------------------------------------------------
# P8. stanza
# ---------------------------------------------------------------------------

def test_p8_stanza():
    print("\nP8. the stanza is a coordinate READ FROM THE PAGE, not the "
          "constant 0")
    # `stanzas=None` DEFEATS THE FIXTURE HELPER'S DECLARATION on purpose: this
    # section is about the blank-line DERIVATION, so it has to be the thing
    # under test rather than a default the helper supplied (M-39).
    # DRAWN 2026-12-10 (typed words, round 3): ~~"a cat", "a hat", "", "the
    # moon", "a tune"~~. Two drawn rhyme pairs on different keys, one per
    # stanza, parted by a printed blank line.
    (a1, a2), (b1, b2) = _rhyme_pairs(2, "relations/p8", _drawable())
    page = [a1, a2, "", b1, b2]
    print(f"        drawn: {page} ({CL.said()})")
    st = stream(page, stanzas=None)
    check("a blank line ends a stanza", {u.stanza for u in st.units} == {0, 1},
          "was {0} for every text in the repo")
    check("...and the derivation RECORDS that it had evidence",
          st.frames.stanza_source == "blank_lines"
          and st.supply("stanza").state == "present",
          f"M-39: source={st.frames.stanza_source!r}")
    check("stanza 0 is the first two lines",
          {u.token_text for u in st.units if u.stanza == 0}
          == set(_spelled(a1)) | set(_spelled(a2)))
    # SUPERSEDED 2026-08-22 (M-39, doctrine 17).  This used to read "a text
    # with no blank line is one stanza" and assert `{0}` off the derivation.
    # The vector is still {0} and the CLAIM was wrong: a text printing no
    # blank line did not tell the derivation anything, and calling that "one
    # stanza" is the sentence that let five `frame="stanza"` schemas be
    # quantified over a frame that could not vary on all nine panel slices.
    undeclared = stream(_quatrain(), stanzas=None)
    check("a text with no blank line SUPPLIES NO STANZA GROUND",
          {u.stanza for u in undeclared.units} == {0}
          and undeclared.frames.stanza_source == "none"
          and undeclared.supply("stanza").state == "absent",
          f"was asserted to be 'one stanza'; source is now "
          f"{undeclared.frames.stanza_source!r}")
    check("...so a stanza-framed schema REFUSES on it, naming the frame",
          isinstance(R.realise(R.REGISTRY["monorhyme / leash"], undeclared),
                     R.Refusal)
          and R.realise(R.REGISTRY["monorhyme / leash"],
                        undeclared).capability == "stanza",
          "it used to return edges over one frame and report a number")
    check("stanzas=False keeps the old behaviour, on purpose",
          {u.stanza for u in R.build_stream(
              [a1, "", a2], ENG, declaration=DECL,
              stanzas=False).units} == {0})
    check("a declared per-line stanza wins over the page",
          {u.stanza for u in R.build_stream(
              [a1, a2], ENG, declaration=DECL,
              stanzas=[3, 7]).units} == {3, 7})

    mono = R.REGISTRY["monorhyme / leash"]
    st2 = stream(page, stanzas=None)
    found = R.assemble(mono, R.realise(mono, st2, keep="all"), st2)
    check("two stanzas, each a monorhyme, are two findings — P3 and P8 "
          "together", len(found) == 2 and {f[0] for f in found} == {0, 1},
          f"{[(f[0], len(f[1]), f[2]) for f in found]}")


# ---------------------------------------------------------------------------
# P14. ClassEqual's partition was the IDENTITY on four of its five channels
#
# NUMBERED 14 AND 15, NOT 12 AND 13, and the reason is a finding of its own:
# quality/RHYME_COVERAGE.md numbers the same set TWICE and the two disagree by
# one — §4's table runs P0..P12 (thirteen rows) while its own §2 prose calls
# them "13 producer defects (P1–P13)". Both readings therefore already claim
# P12 and P13, so a new defect taking either label would name a row that
# exists. Starting at 14 collides with neither; renaming a shipped row to make
# room would be worse (doctrine 48's own failure mode, and every P-number in
# this file names a row a reader can go and check).
# ---------------------------------------------------------------------------

#: Welsh proest pairs. The coda agrees, the vowels differ, and the vowels are
#: of one quantity — RHYME_CANON R11's spec. The circumflex is what marks
#: Welsh length in the orthography, so `tân`/`tôn` is the pair that needs no
#: length rule to be read as two long vowels.
PROEST = [("tân", "tôn"), ("llon", "llan"), ("mab", "heb"), ("dydd", "budd"),
          ("gwyn", "gwn"), ("cant", "gwynt")]

_LONG = "âêîôûŵŷ"


def _quantity(v):
    """A DECLARED Welsh vowel quantity, supplied by this test and by nothing
    in the repo: the circumflex marks a long vowel and its absence here means
    short. It is deliberately NOT shipped in quality/phonology/cym.py — Welsh
    length is largely predictable from the following consonant and is not a
    fact this repo has sourced (doctrine 44: the blocker is the TABLE, not the
    difficulty), and a test fixture that declared it in the module would be
    the harness inventing the tradition's own rule."""
    return "long" if any(c in _LONG for c in (v or "")) else "short"


#: A DECLARED English manner partition, likewise a fixture. CMUdict phones,
#: coda position, four classes and everything else its own class.
_MANNER = {"P": "stop", "B": "stop", "T": "stop", "D": "stop", "K": "stop",
           "G": "stop", "M": "nasal", "N": "nasal", "NG": "nasal",
           "F": "fric", "V": "fric", "S": "fric", "Z": "fric", "TH": "fric",
           "DH": "fric", "SH": "fric", "ZH": "fric", "L": "liquid",
           "R": "liquid"}


def _manner(v):
    return tuple(_MANNER.get(p, p) for p in (v or ()))


def test_p14_identity_partition():
    print("\nP14. a quotient nobody declared is not the identity — proest was "
          "UNSATISFIABLE, family rhyme fired on a perfect rhyme, 同用 read "
          "流/樓 False")
    from quality.phonology import cym as _cym, ltc as _ltc
    CYM, MC = _cym.Welsh(), _ltc.MiddleChinese()

    def cym_stream(a, b, **decl):
        return R.build_stream([a, b], CYM,
                              declaration=dict({"language": "cym"}, **decl))

    # -- the demonstration, kept runnable: the OLD channel pair, on real Welsh
    old = R.RelationSchema(
        name="probe-proest-identity",
        spans=(R.END_ANCHOR, R.END_ANCHOR), align="anchor",
        channels=(R.ChannelRule("coda", R.AGREE, "anchor"),
                  R.ChannelRule("nucleus", R.DIFFER, "anchor"),
                  R.ChannelRule("nucleus", R.ClassEqual(
                      partition=lambda v: v, label="identity"), "anchor")),
        placement=(R.Placement("both_line_final"),), identity=(R.DISTINCT,))
    verdicts = []
    for a, b in PROEST:
        res = R.realise(old, cym_stream(a, b), keep="all")
        verdicts += [i.verdict for i in res]
    check("the identity partition makes proest UNSATISFIABLE, and it is not a "
          "matter of degree: MUST-DIFFER and CLASS-EQUAL are each other's "
          "negation under it",
          len(verdicts) == 6 and set(verdicts) == {False},
          f"{len(PROEST)} real Welsh proest pairs, {verdicts}. Either the "
          f"nuclei are equal (DIFFER reads False) or they are not (CLASS-EQUAL "
          f"reads False), so no input of any kind can read True — the schema "
          f"was not strict, it was empty, and it answered FALSE rather than "
          f"refusing, which is a WRONG ANSWER and not a missing one.")

    # -- and the shipped schema now REFUSES for want of the declared class
    got = R.realise(R.REGISTRY["proest"], cym_stream("tân", "tôn"))
    check("the shipped proest REFUSES on a declaration that names no vowel "
          "class, instead of answering False",
          isinstance(got, R.Refusal) and got.capability == "quotient:vowel_class",
          f"{got if isinstance(got, R.Refusal) else [i.verdict for i in got]}")

    # -- DECLARED, it is satisfiable, and the class does real work
    def proest(a, b):
        res = R.realise(R.REGISTRY["proest"],
                        cym_stream(a, b, quotients={"vowel_class": _quantity}),
                        keep="all")
        return res[0].verdict if res and not isinstance(res, R.Refusal) else None

    check("with the quantity DECLARED, tân/tôn is proest — the first True this "
          "schema has ever been able to return", proest("tân", "tôn") is True)
    check("...and so is llon/llan, two SHORT vowels under one coda",
          proest("llon", "llan") is True)
    check("...and tân/llon is not: long answered by short is the fault the "
          "class requirement exists to catch", proest("tân", "llon") is False)
    check("...and tôn/tôn is not either: the vowels must still DIFFER, so the "
          "class agreement did not swallow the other predicate",
          proest("tôn", "tôn") is False)

    # -- family rhyme: the same identity, the opposite symptom
    fam = R.REGISTRY["family rhyme"]
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~a drawn
    # perfect rhyme (`CL.draw_word_pairs(1, "relations/p14/perfect", ...)`),
    # a drawn one-syllable word and two drawn partners on its stressed vowel,
    # one whose coda is of the same manner class and one of another
    # (`relations/p14/family`, `/same-manner`, `/other-manner`)~~. Over the
    # plain dictionary words of one syllable and one reading: every
    # perfect-rhyme pair of them; and, of those with a coda, one pair per
    # (heard vowel, pair of codas), the first in
    # sorted order, the vowel heard by `HEARD_BEFORE_R`: each pair whose two
    # codas are of one manner class (`_MANNER`) must be family rhyme and each
    # pair of two classes must not. Every pair of the second kind is 7.5
    # million; the verdict reads only the vowel and the two codas.
    perfect = _perfect_pairs(_monosyllables(_plain_words()))
    closed = [w for w in _monosyllables(_plain_words()) if _coda(_first(w))]
    kin = _first_per_class(
        _pairs_within(_group(closed, lambda w: _heard_vowel(_first(w))),
                      lambda a, b: _coda(_first(a)) != _coda(_first(b))),
        lambda p: (_heard_vowel(_first(p[0])),
                   frozenset(_coda(_first(w)) for w in p)))
    same = [p for p in kin if _manner(_coda(_first(p[0])))
            == _manner(_coda(_first(p[1])))]
    other = sorted(set(kin) - set(same))
    _counted("perfect-rhyme pairs of one-syllable plain words", len(perfect))
    _counted("(heard vowel, coda pair) classes of one manner class",
             len(same))
    _counted("(heard vowel, coda pair) classes of two manner classes",
             len(other))
    fired = []
    for pair in perfect:
        got = R.realise(fam, stream(list(pair)))
        if not (isinstance(got, R.Refusal)
                and got.capability == "quotient:manner"):
            fired.append(pair)
    check("family rhyme no longer fires on a perfect rhyme — it REFUSES for "
          "want of the manner partition its own label names",
          bool(perfect) and not fired,
          f"{len(perfect)} pairs read; {len(fired)} fail: {fired[:4]}. "
          "it read True on an ordinary perfect rhyme, as a FAMILY relation, "
          "because coda CLASS-EQUAL under the identity IS coda AGREE. Every "
          "instance the schema has ever reported was tail rhyme at the finest "
          "grain wearing a label about manner classes.")

    def family(a, b):
        st = stream([a, b],
                    declaration={"quotients": {"manner": _manner}})
        res = R.realise(fam, st, keep="all")
        return res[0].verdict if res and not isinstance(res, R.Refusal) else None

    bad = [p for p in same if family(*p) is not True]
    check("DECLARED, the partition does the work the label claims: two "
          "words whose codas differ within one manner class are family rhyme",
          bool(same) and not bad,
          f"{len(same)} pairs read; {len(bad)} fail: {bad[:4]}")
    bad = [p for p in other if family(*p) is not False]
    check("...and two whose codas are of different manner classes are NOT",
          bool(other) and not bad,
          f"{len(other)} pairs read; {len(bad)} fail: {bad[:4]}. "
          "the identity partition read a same-manner pair False and a "
          "perfect rhyme True — exactly backwards for a relation defined on "
          "manner classes.")

    # -- 同用: the table existed the whole time and nothing handed it over
    ltc_st = R.build_stream(["黃河入海流", "更上一層樓"], MC,
                            declaration={"language": "ltc"})
    res = R.realise(R.REGISTRY["Middle Chinese end rhyme (同用 group)"],
                    ltc_st, keep="all")
    check("流/樓 — the rhyme of 登鸛雀樓 — is TRUE at the relation layer, and "
          "agrees with the phonology that owns the table",
          len(res) == 1 and res[0].verdict is True
          and MC.rhymes("流", "樓") is True,
          f"{[i.verdict for i in res]} against ltc.rhymes -> "
          f"{MC.rhymes('流', '樓')}. The nuclei are 尤 and 侯, two 廣韻 "
          f"categories the 平水韻 同用 grouping merges; comparing them at the "
          f"identity is doctrine 36's own error, and the schema is NAMED for "
          f"the grouping it was not consulting.")
    from quality.phonology import declared as _declared
    _lang_imports = [m for m in _relations_import_paths()
                     if m.startswith("quality.phonology.")
                     and m.rsplit(".", 1)[1] in set(_declared())]
    check("...and the grouping reaches the schema from the PHONOLOGY, not "
          "from a table copied into relations.py",
          "同用" in getattr(MC, "quotients", {})
          and MC.quotients["同用"]("侯") == MC.quotients["同用"]("尤") == "尤"
          and not _lang_imports,
          f"doctrine 84 and rhyme_types.py's own move: where a phonology "
          f"declares the relation, the producer asks it instead of "
          f"re-deriving one. relations.py imports no LANGUAGE "
          f"({_lang_imports or 'none'}) — `quality.phonology.get` in main() "
          f"is the registry accessor and names no language — so the 平水韻 "
          f"table stays in the one module that owns it and `phon.quotients` "
          f"is the seam. Copying it here would have given the repo two "
          f"sources for one grouping, which is the defect the fix is not "
          f"allowed to trade for.")
    raw = R.build_stream(["黃河入海流", "更上一層樓"],
                         _ltc.MiddleChinese(standard="qieyun"),
                         declaration={"language": "ltc"})
    got = R.realise(R.REGISTRY["Middle Chinese end rhyme (同用 group)"], raw)
    check("...and a declaration that authorises NO grouping refuses rather "
          "than firing: standard='qieyun' is the raw rime class",
          isinstance(got, R.Refusal) and got.capability == "quotient:同用",
          "'qieyun' means finer than any poet worked to, and 流/樓 being "
          "False under it is doctrine 36's demonstration — which `rhymes()` "
          "still gives. A schema named for the 同用 group has nothing to ask "
          "for there, and saying so is not the same as answering False.")


# ---------------------------------------------------------------------------
# P15. `unmatched`'s vocabulary named a value nothing implements
# ---------------------------------------------------------------------------

def test_p15_unmatched_vocabulary():
    print("\nP15. `unmatched` declared 'differ', implemented it nowhere, and "
          "omitted the two values evaluate() actually branches on")
    branches = {c for c in R.evaluate.__code__.co_consts if isinstance(c, str)}
    check("the four values are MEASURED against evaluate()'s own branches, "
          "not recalled",
          getattr(R, "UNMATCHED", ()) ==
          ("exclude", "forbid", "require_a", "require_b")
          and {"forbid", "require_a", "require_b"} <= branches
          and "differ" not in branches,
          f"the field's comment read `exclude | differ | forbid`. 'differ' is "
          f"in no branch of evaluate() and on none of the {len(R.REGISTRY)} "
          f"schemas; 'require_a'/'require_b' are two branches and two schemas "
          f"(apocopated rhyme, semirhyme) and were not in the vocabulary at "
          f"all. A MUST-DIFFER on the matched material is a CHANNEL rule — "
          f"pararhyme states it as ChannelRule('nucleus', DIFFER) — so the "
          f"honest close of the value is a DELETION, not a wiring.")
    used = {s.unmatched for s in R.REGISTRY.values()}
    check("...and every schema in the registry declares one of the four",
          used <= set(R.UNMATCHED) and used == {"exclude", "forbid",
                                                "require_a", "require_b"},
          f"{sorted(used)}")
    raised = None
    try:
        R.RelationSchema(name="probe-unmatched",
                         spans=(R.END_ANCHOR, R.END_ANCHOR),
                         unmatched="differ")
    except ValueError as e:                                   # noqa: BLE001
        raised = str(e)
    check("an undeclared value REFUSES at construction rather than taking the "
          "'exclude' path in silence", raised is not None
          and "unmatched must be one of" in raised,
          f"{raised!r} — it used to build fine and behave as 'exclude', so a "
          f"typo and a policy read the same, which is doctrine 16's failure "
          f"mode: an undeclared setting failing toward whoever guessed.")


# ---------------------------------------------------------------------------
# build_stream is O(total syllables), as its own docstring says
# ---------------------------------------------------------------------------

def test_build_stream_is_linear():
    print("\nbuild_stream(): the token map is built from the token, not by "
          "rescanning the song")
    import time
    # CITED 2026-12-10: was read from `metidja.txt`, a copy of these rows.
    src = _metidja_lines()
    # DRAWN 2026-12-10 (typed words, round 3): ~~"warm"~~. Any word: the
    # call only pays the dictionary load before the timing starts.
    ENG.syllabify(CL.draw_words(1, "relations/linear")[0]["word"])
    times = []
    # The cited song is a shorter base text than this repo's earlier fixture,
    # so the multipliers are scaled up to land at the same absolute unit
    # count (~30k) the threshold below was calibrated against -- too small
    # an absolute scale makes the ratio noise-dominated rather than
    # complexity-dominated.
    for mult in (80, 320):
        lines = src * mult
        t0 = time.time()
        st = R.build_stream(lines, ENG, declaration=DECL)
        times.append((len(st.units), time.time() - t0))
    (n1, t1), (n2, t2) = times
    ratio = (t2 / t1) if t1 else 0
    check("4x the units costs well under 4x the time squared",
          ratio < 8.0,
          f"{n1} units {t1:.2f}s -> {n2} units {t2:.2f}s, ratio {ratio:.1f}x "
          f"(quadratic would be ~16x; it measured 11.9s at 30k units before)")
    check("30k units build in under 3 seconds", n2 < 40000 and t2 < 3.0,
          f"{n2} units in {t2:.2f}s")


# ---------------------------------------------------------------------------
# The design-2 behaviour a design-3 report called broken. It is not.
# ---------------------------------------------------------------------------

def test_sequence_predicates_are_implemented():
    print("\n[REGRESSION GUARD] the three sequence predicates are implemented "
          "here and must not be ported backwards")
    for cls in (R.SequenceEqual, R.SequenceSuffix, R.SubsequenceOf):
        check(f"{cls.__name__} defines __call__",
              "__call__" in cls.__dict__)
    check("SequenceEqual is total and ordered",
          R.SequenceEqual()(("K", "A", "T"), ("K", "A", "T")).value is True
          and R.SequenceEqual()(("K", "A", "T"), ("T", "A", "K")).value is False)
    check("reverse_b reverses the ELEMENT stream (amphisbaenic: step/pets)",
          R.SequenceEqual(reverse_b=True)(
              ("S", "T", "E", "P"), ("P", "E", "T", "S")).value is True,
          "reversing a one-syllable span's index selection is a no-op, which "
          "is why the reversal has to happen inside the derived sequence")
    check("SequenceSuffix requires the bridge (croes vs traws)",
          R.SequenceSuffix()(("K", "T"), ("X", "K", "T")).value is True
          and R.SequenceSuffix()(("K", "T"), ("K", "T")).value is False)
    check("SubsequenceOf is order-preserving containment",
          R.SubsequenceOf()(("K", "T"), ("K", "A", "B", "T")).value is True
          and R.SubsequenceOf()(("T", "K"), ("K", "A", "B", "T")).value is False)
    check("all three propagate None rather than deciding",
          all(p(None, ("A",)).value is None for p in
              (R.SequenceEqual(), R.SequenceSuffix(), R.SubsequenceOf())))


def test_head_anchored_relations_are_reachable():
    """Deliberately does NOT import rhyme_types. That file is a sibling's and
    a regression here must fail only for reasons inside relations.py."""
    print("\n[THE HEADLINE CLAIM] a head-anchored relation is reachable, "
          "which is what a suffix comparator cannot do")
    FIN = fin.Finnish()
    check("the phonology says kukka/kalevala alliterate",
          FIN.alliterates("kukka", "kalevala") is True)
    sa, sb = FIN.syllabify("kukka"), FIN.syllabify("kalevala")
    check("a suffix comparator cannot see it: the tails share nothing",
          [(s.onset, s.nucleus, s.coda) for s in sa[-2:]] !=
          [(s.onset, s.nucleus, s.coda) for s in sb[-2:]],
          f"sa[-2:]={[s.text for s in sa[-2:]]} vs "
          f"sb[-2:]={[s.text for s in sb[-2:]]} — this is what a producer "
          f"computing sa[-n:] against sb[-n:] compares, whatever `position` "
          f"is passed")
    st = R.build_stream(["kukka kalevala"], FIN, declaration={"language": "fin"})
    res = R.realise(R.REGISTRY["alliteration"], st, keep="all")
    check("relations.py finds it, because the anchor is per MEMBER",
          not isinstance(res, R.Refusal) and len(res) == 1
          and res[0].verdict is True,
          res if isinstance(res, R.Refusal) else
          [i.describe(st) for i in res])
    check("the span it found is HEAD-anchored, one syllable, word-initial",
          not isinstance(res, R.Refusal)
          and len(res[0].a) == 1
          and st.units[res[0].a.head()].word_initial
          and st.units[res[0].b.head()].word_initial)


def test_refusal_is_not_false():
    print("\n[THE HEADLINE CLAIM] a missing capability is a Refusal naming "
          "it, never a False")
    st = R.build_stream(["hooyo macaan", "hooyo macaan"], som.Somali(),
                        declaration={"language": "som"})
    check("a phonology with no prominence supplies none", not
          st.provides("prominence"))
    res = R.realise(R.REGISTRY["perfect rhyme"], st)
    check("perfect rhyme refuses on 'prominence'",
          isinstance(res, R.Refusal) and res.capability == "prominence")
    try:
        bool(res)
        check("a Refusal has no truth value", False)
    except TypeError:
        check("a Refusal has no truth value", True,
              "so it cannot be coerced into the False it is not")


# ---------------------------------------------------------------------------
# The refusal was FIRST-HIT. Three sections, from a census run 2026-08-13 of
# all 77 schemas:
#
#   1. `realise()` named the alphabetically-first missing capability and
#      returned, so a schema wanting two reported one.
#   2. `poet` had no branch in `Stream.provides` at all, which made `dialect
#      rhyme` refusable on every text under every declaration.
#   3. `frequency` and `stub_resolution` are the same shape and are NOT fixed
#      here — they are declared, with the blocker each one is.
# ---------------------------------------------------------------------------


def test_refusal_names_every_missing_capability():
    """§1. FIRST-HIT -> COMPLETE.

    `RelationSchema.capabilities()` returns `tuple(sorted(...))`, so the
    capability `realise()` used to report was whichever name sorted first.
    Measured before the fix on the som stream below:

        family rhyme  ('prominence', 'quotient:manner')      -> 'prominence'
        proest        ('prominence', 'quotient:vowel_class') -> 'prominence'

    -- and in both cases the quotient is the capability NO declaration of that
    language supplies, while `prominence` is one a different phonology has.
    Naming only the first names the cheaper blocker and hides the structural
    one, which inverts the remedy (doctrine 44).
    """
    print("\nR1. a refusal names EVERY missing capability, not the first one "
          "to sort")
    st = R.build_stream(["hooyo macaan", "hooyo macaan"], som.Somali(),
                        declaration={"language": "som"})

    got = {}
    # REPINNED 2026-11-22: ~~`"trite rhyme"`~~ left this list when the
    # schema came out (owner's ruling); the other three still refuse here.
    for n in ("family rhyme", "proest", "dialect rhyme"):
        res = R.realise(R.REGISTRY[n], st)
        got[n] = (res.capability, res.missing)

    check("a schema needing TWO capabilities reports two",
          got["family rhyme"][1] == ("prominence", "quotient:manner")
          and got["proest"][1] == ("prominence", "quotient:vowel_class"),
          f"{ {k: v[1] for k, v in got.items()} } — before the fix each of "
          f"these returned after the FIRST failing capability and `.missing` "
          f"did not exist")
    check("...and `.capability` still holds the first, so it stays a stable "
          "grouping key",
          all(m and cap == m[0] for cap, m in got.values()),
          "relations_null.Coverage buckets cannot_obtain rows on it; a key "
          "that silently changed shape would make every stored census "
          "incomparable with the next one")
    check("the detail names all of them, not just the key",
          all(m and all(c in R.realise(R.REGISTRY[n], st).detail for c in m)
              for n, (_, m) in got.items()),
          "a reader of the message gets the same set as a reader of the field")

    # THE MECHANICAL CROSS-CHECK: `missing` must equal what `provides` says,
    # for every schema on this stream. A hand-listed expectation would only
    # test the four above.
    disagree = []
    for n, s in R.REGISTRY.items():
        want = tuple(c for c in s.capabilities() if not st.provides(c))
        out = R.realise(s, st)
        if want and (not isinstance(out, R.Refusal) or out.missing != want):
            disagree.append(n)
    check(f"`missing` equals `provides`'s own answer for all "
          f"{len(R.REGISTRY)} schemas",
          not disagree, f"disagreements: {disagree}")

    check("`.complete` separates a capability refusal from every other kind",
          R.realise(R.REGISTRY["family rhyme"], st).complete,
          "doctrine 28 at the scale of one dataclass: a span refusal or "
          "relations_null's 'denominator' refusal leaves `missing` empty, and "
          "empty must not read as 'nothing was missing'")
    check("a Refusal built the old three-argument way still constructs",
          R.Refusal("x", "denominator", "d").missing == ()
          and not R.Refusal("x", "denominator", "d").complete,
          "quality/relations_null.py builds one that way and this file may "
          "not edit it")


class DialectFixture(EnglishFixture):
    """A SECOND DECLARATION, and a fixture — not a dialect claim.

    It exists to prove that `poet` is a real surface read through
    `Stream.alt`, and it holds exactly one merge: one word takes the nucleus
    of another that shares its coda and differs in its stressed vowel. That
    is a pair whose class reads as CONSONANCE in the declared General
    American dialect, and the pair is one the repo has already located
    (quality/RESULTS_REDTEAM.md and quality/RESULTS_CODA_SHAPE.md record it;
    the CLAUDE.md passage this docstring used to cite no longer holds it)
    rather than one invented for a test.

    It is NOT a declared phonology and must never be read as one. A real
    dialect coordinate goes through `quality.declared_inputs.PeriodPhonology`,
    which REFUSES to construct without a named reconstruction and a source —
    which is precisely the blocker that remains after the wiring below.
    """
    MERGES = {"prove": "love"}

    def syllabify(self, word):
        base = super().syllabify(word)
        src = self.MERGES.get(lh.fold_apostrophes(word).lower())
        if not src:
            return base
        other = super().syllabify(src)
        if len(base) != len(other):
            return base
        return [dataclasses.replace(s, nucleus=o.nucleus)
                for s, o in zip(base, other)]


def test_poet_is_an_alt_surface():
    """§2. `poet` had NO BRANCH, so `dialect rhyme` was unrefusable-by-anyone.

    Measured before the fix: `Stream.provides('poet')` fell through every
    branch to the closing `return False`, on every stream, under every
    declaration — including one declaring an `alt` under that exact name. So
    `dialect rhyme` could not produce an observation on any text and therefore
    could not have a matched null either.
    """
    print("\nR2. `poet` is a SECOND-DECLARATION surface, like `earlier`")
    check("`poet` is in ALT_SURFACES, and that tuple is the only gate",
          "poet" in R.ALT_SURFACES and "earlier" in R.ALT_SURFACES,
          f"{R.ALT_SURFACES}")

    # THE SCHEMAS ARE THE SAME SCHEMA UP TO THE SURFACE NAME. Asserted
    # mechanically, because that is the argument for wiring one exactly as the
    # other already was, and an argument stated in prose is not checked.
    d, h = R.REGISTRY["dialect rhyme"], R.REGISTRY["historical rhyme"]
    check("`dialect rhyme` and `historical rhyme` differ ONLY in the surface "
          "their channels read",
          d.spans == h.spans and d.align == h.align
          and d.placement == h.placement and d.identity == h.identity
          and [(c.channel, c.predicate, c.scope) for c in d.channels]
          == [(c.channel, c.predicate, c.scope) for c in h.channels]
          and [c.surface for c in d.channels] == ["poet", "poet", "phonemic"]
          and [c.surface for c in h.channels] == ["earlier", "earlier",
                                                  "phonemic"],
          "so nothing distinguished them that could justify wiring one and "
          "not the other")

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~"my love",
    # "i cannot prove", typed, with the fixture's one merge prove -> love~~.
    # Over the plain dictionary words of one syllable and one reading with a
    # primary-stressed vowel: one pair per (coda, pair of heard vowels), the
    # first in sorted order, the vowel heard by `HEARD_BEFORE_R`; each pair a
    # line per word, the fixture merging the second word onto the first's
    # nucleus. Every such pair is 2.4 million; what the checks read is the
    # coda and the two vowels, so one pair per class asks every distinct
    # question.
    words = _monosyllables(_plain_words())
    pairs = _first_per_class(
        _pairs_within(_group(words, lambda w: _coda(_first(w))),
                      lambda a, b: _heard_vowel(_first(a))
                      != _heard_vowel(_first(b))),
        lambda p: (_coda(_first(p[0])),
                   frozenset(_heard_vowel(_first(w)) for w in p)))
    _counted("(coda, heard vowel pair) classes, one pair each", len(pairs))
    bad = {k: [] for k in ("inert", "refuses", "report", "supplies", "fires",
                           "second", "same")}
    for src, merged in pairs:
        # INERT BY DEFAULT. A capability nobody declared must not move a
        # count.
        plain = stream([src, merged])
        if plain.provides("poet"):
            bad["inert"].append((src, merged))
        if R.realise(d, plain).capability != "poet":
            bad["refuses"].append((src, merged))
        if not any("poet" in k for k in R.capability_report(plain)["refused"]):
            bad["report"].append((src, merged))
        # AND THE SURFACE IS GENUINELY READ. Not a flag: the verdict comes
        # from the second stream's nuclei, and flipping the merge off flips
        # the answer.
        fixture = DialectFixture()
        fixture.MERGES = {merged: src}
        poet = R.build_stream([src, merged], fixture,
                              declaration={"language": "eng",
                                           "dialect": "fixture"})
        plain.alt["poet"] = poet
        out = R.realise(d, plain)
        if not plain.provides("poet"):
            bad["supplies"].append((src, merged))
        if not (not isinstance(out, R.Refusal) and len(out) == 1
                and out[0].verdict is True):
            bad["fires"].append((src, merged, out.capability
                                 if isinstance(out, R.Refusal)
                                 else [i.verdict for i in out]))
        if not (poet.units[poet.lines[1][-1]].syl.nucleus
                == poet.units[poet.lines[0][-1]].syl.nucleus
                != plain.units[plain.lines[1][-1]].syl.nucleus):
            bad["second"].append((src, merged))
        # THE BLOCKER THAT REMAINS, stated so the wiring is not mistaken for
        # a capability the repo can use.
        plain.alt["poet"] = R.build_stream([src, merged], ENG,
                                           declaration={"language": "eng"})
        flat = R.realise(d, plain)
        if not (not isinstance(flat, R.Refusal) and len(flat) == 0):
            bad["same"].append((src, merged))

    def said(k, more=""):
        return (f"{len(pairs)} pairs read; {len(bad[k])} fail: {bad[k][:4]}"
                + (f". {more}" if more else ""))
    check("with no alt declared, `poet` is still not supplied",
          bool(pairs) and not bad["inert"], said("inert"))
    check("...and `dialect rhyme` still refuses, naming it",
          bool(pairs) and not bad["refuses"], said("refuses"))
    check("...and `capability_report` still lists it under 'poet'",
          bool(pairs) and not bad["report"], said("report"))
    check("a declared `poet` surface supplies the capability",
          bool(pairs) and not bad["supplies"], said("supplies"))
    check("...and `dialect rhyme` FIRES on every pair the declared dialect "
          "merges, each CONSONANCE in the declared one (love/prove)",
          bool(pairs) and not bad["fires"], said("fires"))
    check("...on the SECOND declaration's nuclei, not the first's",
          bool(pairs) and not bad["second"],
          said("second", "the schema wants nucleus AGREE on `poet` AND "
               "nucleus DIFFER on the anchor in the declared one; a bare "
               "flag could satisfy neither"))
    check("an alt that is the SAME phonology finds nothing, which is why the "
          "wiring is not the capability",
          bool(pairs) and not bad["same"],
          said("same", "doctrine 44: the build was one name in a tuple; the "
               "blocker is a SOURCED dialect phonology, and this repo has "
               "none"))


def _retired_readmitted():
    """Put a RETIRED capability back into a schema's `requires` and ask
    `check_unprovidable` what it says. A retirement is a CLAIM -- "no schema
    asks for this any more" -- and the way that claim went wrong the first
    time was that nothing re-measured it. The registry is restored before
    this returns; nothing on disk is touched."""
    import dataclasses
    import random
    cap = R.RETIRED_UNPROVIDABLE[0].capability
    # REPINNED 2026-11-22: ~~`name = R.RETIRED_UNPROVIDABLE[0].schemas[0]`~~,
    # which was `trite rhyme`. That pattern left the registry (owner's
    # ruling: the declared trite pairs come out), and the entry still names
    # it as history. Any schema that asks for a retired capability is the
    # finding, so the one given the capability is drawn by seed.
    name = random.Random(1).choice(sorted(R.REGISTRY))
    real = R.REGISTRY[name]
    R.REGISTRY[name] = dataclasses.replace(
        real, requires=tuple(real.requires) + (cap,))
    try:
        return R.check_unprovidable(None)
    finally:
        R.REGISTRY[name] = real


def test_unprovidable_is_declared_and_measured():
    """§3. `frequency` and `stub_resolution` are DECLARED, not built.

    Both gate on a bare `requires=` and NEITHER is read by any channel, so
    wiring either as a flag makes its schema fire on the channels it already
    has and label the output with a property it never measured. That is
    measured here rather than argued, on both schemas.
    """
    print("\nR3. the two capabilities that stay unprovidable, and why wiring "
          "them would MANUFACTURE")
    st = stream(_quatrain())
    check("check_unprovidable finds nothing wrong with the table",
          R.check_unprovidable(st) == [], R.check_unprovidable(st))
    check("every entry's blocker is one of doctrine 44/92's three",
          all(e.blocker in ("build", "obtain", "disjoint")
              for e in R.UNPROVIDABLE),
          f"{ {e.capability: e.blocker for e in R.UNPROVIDABLE} }")
    # REPINNED 2026-08-23. Was `== {"frequency", "stub_resolution"}`.
    # `frequency` left the LIVE table when `trite rhyme` stopped requiring it
    # -- the schema gated on a bare `requires=("frequency",)` that it read on
    # no channel, and now carries `ClassEqual(resource="trite")` over the
    # repo's own declared CLICHE_PAIRS. `check_unprovidable` caught the stale
    # entry the same day and said what to do with it (doctrine 17: the
    # argument is retired whole, not deleted).
    # REPINNED 2026-09-22. Was `== {"stub_resolution"}`. The resolution is
    # SUPPLIED now: declared (`declare_stub_resolution`), or derived from a
    # declared `line_status` (unique incipit matches only), so `refrain by
    # reference` judges and the live table is empty.
    check("`poet`, `frequency` and `stub_resolution` are NOT in the live "
          "table — the last was supplied, not argued away",
          {e.capability for e in R.UNPROVIDABLE} == set(),
          f"{sorted(e.capability for e in R.UNPROVIDABLE)}")
    # DRAWN 2026-12-10 (typed words, round 3): ~~"and so we sang of home",
    # "we walked away", "and so we sang, &c."~~ and the shorter lines below.
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~two drawn
    # lines, `CL.lines(2, "relations/r3", _drawable("6-9"))`, the draft
    # refused when the second opened on the first's incipit~~. Every sung
    # line of six to nine one-reading words, its first four words as the
    # incipit a printed stub points back with (`&c.` is the edition's mark),
    # paired with the next such line of its collection file that does not
    # open on that incipit; a line with no such later line is passed over and
    # counted.
    keep = _drawable("6-9")
    by_song = {}
    for name, line in _sung_lines():
        if keep(line):
            by_song.setdefault(name, []).append(line)
    cases, alone = [], 0
    for lines in by_song.values():
        for i, ref in enumerate(lines):
            incipit = " ".join(ref.split()[:4]).rstrip(",.;:!?")
            other = next((l for l in lines[i + 1:] if CL.words_of(l)[:4]
                          != CL.words_of(incipit)), None)
            if other is None:
                alone += 1
            else:
                cases.append((ref, other, incipit))
    _counted("sung lines of six to nine one-reading words with a later "
             "unrelated line in their file", len(cases))
    print(f"        passed over, no later unrelated line in the file: {alone}")
    bad = {k: [] for k in ("judges", "none", "refuses")}
    for _ref, _other, _incipit in cases:
        _lines = [_ref, _other, f"{_incipit}, &c."]
        _decl = R.build_stream(_lines, ENG, declaration={"language": "eng"},
                               line_status=("", "", "stub"))
        _got = R.line_pairs_for(R.REGISTRY["refrain by reference"], _decl)
        if not (not isinstance(_got, R.Refusal) and set(_got) == {(1, 3)}
                and _decl.frames.stub_source == "none"):
            bad["judges"].append((_ref, _other, str(_got)))
        _plain = R.build_stream([_incipit, _other, _incipit], ENG,
                                declaration={"language": "eng"},
                                line_status=("", "", ""))
        _none = R.line_pairs_for(R.REGISTRY["refrain by reference"], _plain)
        if not (not isinstance(_none, R.Refusal) and set(_none) == set()):
            bad["none"].append((_incipit, _other, str(_none)))
        _undecl = R.line_pairs_for(R.REGISTRY["refrain by reference"],
                                   stream([_incipit, f"{_incipit}, &c."]))
        if not (isinstance(_undecl, R.Refusal)
                and _undecl.missing == ("stub_resolution",)):
            bad["refuses"].append((_incipit, str(_undecl)))

    def said(k):
        return f"{len(cases)} drafts read; {len(bad[k])} fail: {bad[k][:3]}"
    check("`refrain by reference` JUDGES once the text says which lines are "
          "pointers: the stub resolves to line 1 and the pair (1, 3) holds",
          bool(cases) and not bad["judges"], said("judges"))
    check("...and a verbatim repeat with NO stub stands in no refrain BY "
          "REFERENCE (looked, none) — the inversion the flag caused is gone",
          bool(cases) and not bad["none"], said("none"))
    check("...and with no stub status declared at all it still REFUSES by "
          "name — which lines are pointers is the edition's to say (P10)",
          bool(cases) and not bad["refuses"], said("refuses"))
    check("...and `frequency` is RETIRED WHOLE rather than deleted — the "
          "reason a capability cannot be supplied does not stop being true "
          "because the schema that wanted it was re-founded",
          {e.capability for e in R.RETIRED_UNPROVIDABLE} == {"frequency"}
          and len(R.RETIRED_UNPROVIDABLE[0].detail) > 800,
          f"{sorted(e.capability for e in R.RETIRED_UNPROVIDABLE)}, "
          f"detail {len(R.RETIRED_UNPROVIDABLE[0].detail)} chars")
    check("a retirement is checked in the OTHER direction too: a schema "
          "asking for a retired capability again is a finding, not a silence",
          any("asks for it again" in f for f in _retired_readmitted()),
          str(_retired_readmitted())[:120])

    # A MAXIMALLY DECLARED STREAM still supplies neither.
    rich = R.build_stream(_quatrain(), ENG, declaration={
        "language": "eng",
        "resources": ("lexicon", "sense", "morphology", "token", "lexeme"),
        "quotients": {"manner": lambda v: v, "vowel_class": lambda v: v}})
    R.search_caesura(rich)
    R.mark_refrain_tail(rich)
    rich.alt.update({s: rich for s in R.ALT_SURFACES})
    still = [e.capability for e in R.UNPROVIDABLE if rich.provides(e.capability)]
    check("nothing in the live table is reachable from a stream declaring "
          "everything a caller CAN declare — including every alt surface",
          not still, f"now provided: {still}")
    R.declare_stub_resolution(rich, {3: (0, 1)})

    # THE MANUFACTURING, MEASURED. Force the flag and compare.
    #
    # PATCHED AT `supply`, NOT AT `provides` (2026-08-22). The capability gate
    # in `realise()` reads the three-valued `Stream.supply` now and `provides`
    # is a thin `state == 'present'` on top of it, so a stub that forces
    # `provides` True is a stub the gate never calls — and this section went
    # green-then-TypeError, which is the honest failure. Forcing the SUPPLY
    # keeps the measurement pointed at the same claim: what does the schema
    # report when the capability is handed to it.
    def forced(cap, name, on=st):
        orig = R.Stream.supply
        R.Stream.supply = lambda self, c: (
            R.Supply(cap, "present", 1, "FORCED", "test stub")
            if c == cap else orig(self, c))
        try:
            return R.realise(R.REGISTRY[name], on)
        finally:
            R.Stream.supply = orig

    # THE DEMONSTRATION, AND WHAT IT DEMONSTRATES NOW (2026-08-23).
    #
    # HISTORICALLY, and this is why the section exists: `trite rhyme` gated on
    # a bare `requires=("frequency",)` and read it on NO channel, so forcing
    # the flag returned EXACTLY `perfect rhyme`'s two instances -- the
    # quatrain's two end-rhyme pairs, in no cliche list, alongside the ones that are, with nothing
    # in the output able to tell them apart. That measurement is the whole
    # argument of RETIRED_UNPROVIDABLE and it is kept verbatim above.
    #
    # THE SCHEMA WAS RE-FOUNDED, so the demonstration has to be repointed at
    # what is true now rather than left asserting a shape the code no longer
    # has. `trite rhyme` carries `ClassEqual(resource="trite")` on its token
    # channel, so its capability is `quotient:trite` and it is READ, not
    # gated. The consequence is the one the section was arguing for: forcing
    # `frequency` now buys NOTHING. A flag nothing reads cannot manufacture a
    # result, and this is the check that says so.
    #
    # THE SCHEMA ITSELF CAME OUT (2026-11-22, owner's ruling): the 30
    # declared trite pairs go everywhere, and `trite rhyme` read them
    # through `quotient:trite`. REPINNED 2026-11-22, the two checks below:
    # ~~"forcing `frequency` no longer makes `trite rhyme` fire — it
    # REFUSES for want of `quotient:trite`"~~ and ~~"...and the capability
    # it DOES name is one of its own channels'"~~. What stays true, and is
    # asked of the whole registry instead of one schema: forcing
    # `frequency` changes no schema's answer, because none reads it; and
    # no schema reads the declared trite-pair list at all.
    perfect = R.realise(R.REGISTRY["perfect rhyme"], st)

    def pairs(x):
        return sorted((i.a.idx, i.b.idx, i.verdict) for i in x)

    def answer(x):
        return (("refused", x.capability) if isinstance(x, R.Refusal)
                else ("ran", pairs(x)))

    from quality import quotients as _QT
    moved = [n for n in sorted(R.REGISTRY)
             if answer(forced("frequency", n))
             != answer(R.realise(R.REGISTRY[n], st))]
    check("forcing `frequency` changes no schema's answer on this stream — "
          "no schema reads it, so a forced flag cannot manufacture a result",
          not moved,
          f"moved: {moved}; `perfect rhyme` on the same stream returns "
          f"{len(perfect)} instances, which is what the old wiring copied")
    _trite_readers = [n for n, s in R.REGISTRY.items()
                      if "quotient:trite" in s.capabilities()
                      or any(getattr(c.predicate, "resource", None) == "trite"
                             for c in s.channels)]
    check("no schema reads the declared trite-pair list: `trite rhyme` is "
          "gone from the registry (owner's ruling, 2026-11-22), no schema "
          "names `quotient:trite`, and English declares no `trite` quotient",
          "trite rhyme" not in R.REGISTRY and not _trite_readers
          and "trite" not in _QT.ENG_QUOTIENTS,
          f"readers {_trite_readers}; English quotients "
          f"{sorted(_QT.ENG_QUOTIENTS)}")

    # A PLAIN REFRAIN and A REAL STUB, side by side under the forced flag.
    # The stub line is what the schema is FOR and it is the one that finds
    # nothing, which is the whole objection to wiring the flag.
    plain_refrain = stream([_incipit, _other, _incipit])
    real_stub = stream([_incipit, _other, f"{_incipit}, &c."])
    hit = forced("stub_resolution", "refrain by reference", plain_refrain)
    miss = forced("stub_resolution", "refrain by reference", real_stub)
    check("a flagged `stub_resolution` fires on ORDINARY verbatim repetition",
          not isinstance(hit, R.Refusal) and len(hit) > 0,
          f"{len(hit)} instances on a plainly repeated line — which is "
          f"`refrain/chorus`, a schema this registry already has")
    check("...and finds NOTHING on the line that actually carries the stub",
          not isinstance(miss, R.Refusal) and len(miss) == 0,
          f"{len(miss)} instances: `&c.` tokenises to `c`, so the pointer "
          f"line is not equal to the line it points at and never will be "
          f"until something RESOLVES it. The flag inverts the schema — it "
          f"reports the cases the schema is not for and misses every case it "
          f"is for.")

    # THE SECOND, INDEPENDENT BLOCKER on `refrain by reference`, cross-checked
    # against the null module rather than asserted here.
    try:
        import quality.relations_null as N
    except Exception as exc:                                  # noqa: BLE001
        check("relations_null imports", False, str(exc))
        return
    check("`refrain by reference`'s `count` statistic has NO null in NULLS",
          N.null_menu(R.REGISTRY["refrain by reference"], "count") == (),
          "so wiring the capability would start a schema firing with nothing "
          "behind it that could fail — doctrine 63/68. Its positional "
          "statistics DO have a menu: local_fraction@2 -> "
          f"{N.null_menu(R.REGISTRY['refrain by reference'], 'local_fraction@2')}")

    # THE TWO TABLES MUST NOT DRIFT. relations_null.py is not editable from
    # here; this pins the edit that is owed there and stays green after it.
    # A ROW THERE HAS THREE LEGITIMATE STATES, not two (2026-08-23). It can
    # answer a LIVE `UNPROVIDABLE` entry; it can be one this file has since
    # made REACHABLE; or its entry can be RETIRED -- still unprovidable,
    # still correctly listed there, but no longer asked for by any schema.
    # Before the third existed, retiring `frequency` turned this check red
    # while both tables were saying exactly the right thing.
    retired = {e.capability for e in R.RETIRED_UNPROVIDABLE}
    extra = [c for c in N.NEVER_PROVIDED
             if c not in {e.capability for e in R.UNPROVIDABLE}
             and c not in retired]
    check("every capability relations.py calls unprovidable is also in "
          "relations_null.NEVER_PROVIDED",
          {e.capability for e in R.UNPROVIDABLE} <= set(N.NEVER_PROVIDED),
          "the reverse containment is NOT required while a row there is being "
          "retired")
    check("a RETIRED capability keeps its NEVER_PROVIDED row and is still "
          "not provided by even a maximally declared stream — retiring the "
          "entry retires the SCHEMA'S CLAIM ON IT, not the blocker",
          all(c in N.NEVER_PROVIDED and not rich.provides(c)
              for c in retired),
          f"retired: {sorted(retired)}; in NEVER_PROVIDED "
          f"{sorted(c for c in retired if c in N.NEVER_PROVIDED)}; provided "
          f"by the rich stream {sorted(c for c in retired if rich.provides(c))}")
    check("...and every EXTRA row there is one this file has since made "
          "REACHABLE, never a gap relations.py forgot",
          all(rich.provides(c) for c in extra),
          f"extra rows: {extra} — OWED IN quality/relations_null.py (this "
          f"file may not edit it): drop the 'poet' row from NEVER_PROVIDED, "
          f"because `dialect rhyme` is now `historical rhyme`'s case — "
          f"blocked on a SOURCED dialect phonology, not on a branch that does "
          f"not exist. Its `cannot_obtain` remedy string currently reads "
          f"'BUILD it: no stream field carries the writer's dialect', which "
          f"is the wrong remedy now; the right one is its own 'declare the "
          f"capability on the stream'. Empty list here = the edit has landed.")


# ---------------------------------------------------------------------------
# What is still broken. These assert the DEFECT, so they fail when it closes.
# ---------------------------------------------------------------------------

def test_rhyme_constraints_unreadable_nucleus():
    """The sibling module in this triage. One defect, same class as the rest:
    a coordinate that exists and was read wrongly."""
    print("\nrhyme_constraints.py — an UNREADABLE nucleus is not an EMPTY one")
    import quality.rhyme_constraints as C
    from quality.phonology import fas

    utt = C.build(["گل", "دل"], fas.PERSIAN)
    vals = [C.read_channel(utt, "nucleus",
                           C.Extent(sites=(s.i,), unit="syllable", slot=0))
            for s in utt.sites]
    check("fas writes no short vowel, so the nucleus is None",
          all(s.nucleus is None for s in fas.PERSIAN.syllabify("گل")))
    check("...and the knowledge read is UNREADABLE, not a certain absence",
          all(v == (None,) for v in vals),
          f"{vals} — was (frozenset({{'∅'}}),), which two syllables then AGREE "
          f"on at (True, False)")
    check("agree() on two unreadables refuses",
          C.agree(None, None) == (None, False))
    check("agree() on two genuinely ABSENT codas still agrees, muted "
          "(doctrine 25: see/free)",
          C.agree(C.ABS, C.ABS) == (True, False))
    # DRAWN 2026-12-10 (typed words, round 3): ~~"cat"~~ and its nucleus
    # ~~"AE"~~.
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~a drawn
    # one-syllable word with one dictionary reading, `CL.draw_words(1,
    # "relations/certain-nucleus", ...)`, its vowel read off that reading
    # with the stress mark dropped~~. Every plain dictionary word of one
    # syllable and one reading; its vowel is the one HEARD (`_heard_vowel`:
    # the raw vowel, respelled before R by the declared `HEARD_BEFORE_R`).
    # The raw vowel alone was a latent red: 405 of these words have a vowel
    # the reader respells before R, and the old draw over line-final words
    # landed on one at seeds 54, 63, 83, 146 and 190 (year, swear, fear,
    # there, fair).
    words = _one_syllable(_plain_words())
    _counted("one-syllable one-reading plain words", len(words))
    bad = []
    for word in words:
        phones = _first(word)
        heard = _heard_vowel(phones, at=[i for i, p in enumerate(phones)
                                         if p[-1].isdigit()][0])
        got = C.read_channel(C.build([word], ENG), "nucleus",
                             C.Extent(sites=(0,), unit="syllable", slot=0))
        if got != (frozenset({heard}),):
            bad.append((word, heard, got))
    check("an English nucleus is still certain knowledge",
          bool(words) and not bad,
          f"{len(words)} words read; {len(bad)} fail: {bad[:4]}")


def test_traditions():
    """M-15, until 2026-08-11: `traditions` was declared on 77 schemas and
    populated on ZERO."""
    print("\nM-15. traditions — SOURCED, honestly EMPTY, and the four scopes")
    sourced = [n for n, s in R.REGISTRY.items() if s.traditions]
    check(f"every one of the {len(R.REGISTRY)} schemas is either SOURCED "
          "or listed in UNSOURCED with a reason",
          # 2026-10-30 (M-323): ~~78~~ 80. 2026-11-22: ~~80~~ 79,
          # `trite rhyme` left the registry (owner's ruling).
          len(sourced) + len(R.UNSOURCED) == 79
          and not (set(sourced) & set(R.UNSOURCED))
          and all(R.UNSOURCED.values()),
          f"{len(sourced)} sourced, {len(R.UNSOURCED)} honestly empty "
          f"({', '.join(sorted(R.UNSOURCED))}). The import-time builder "
          f"RAISES on a schema in neither, so a new schema cannot ship an "
          f"empty `traditions` by accident.")
    check("every Tradition cites a RHYME_CANON entry that exists, and the "
          "entry carries its `from:` line",
          all(e in R.CANON and R.CANON[e][1].strip()
              for s in R.REGISTRY.values() for e in R.canon_entries(s)),
          "a tradition read off a schema NAME is the gabay higaad error "
          "(RHYME_CANON §0): that entry was reconstructed from this repo's "
          "own modules and read back as external confirmation.")
    check(f"SOMALI is scoped to ZERO of the {len(R.REGISTRY)}, which is "
          "what the source says",
          R.tradition_report("som")["in_tradition"] == [],
          "RHYME_CANON §0 and §5.4: `gabay higaad` has no source in the 601 "
          "at all and Somali appears in no inventory cell. The mechanical "
          "form of that is a zero, not a plausible-looking list.")
    check("M-15's three named cases are RULE SHAPE ONLY on English",
          all(R.tradition_scope(R.REGISTRY[n], "eng") == "rule_shape"
              for n in ("Middle Chinese end rhyme (同用 group)", "pantun ABAB",
                        "Scots vowel-length rhyme (Aitken's Law)")),
          "they are not wrong — the rule shape matched. Before this nothing "
          "in the output could say so (doctrine 43).")
    check("...and each is IN TRADITION on its own language",
          R.tradition_scope(R.REGISTRY["Middle Chinese end rhyme (同用 group)"],
                            "ltc") == "in_tradition"
          and R.tradition_scope(R.REGISTRY["pantun ABAB"],
                                "msa") == "in_tradition"
          and R.tradition_scope(R.REGISTRY["cynghanedd groes"],
                                "cym") == "in_tradition")
    check("a FOURTH scope exists, because 'the source cannot say' is not "
          "'the source says no'",
          R.tradition_scope(R.REGISTRY["internal rhyme"], "fin") ==
          "cell_cited" and set(R.SCOPES) == {
              "in_tradition", "cell_cited", "rule_shape", "unsourced"},
          "R71 cites G63 — the germanic/finnic cell — and names no tradition "
          "in it. Reporting `rule_shape` there would assert an absence the "
          "canon does not support.")
    check("`named_cells` is ENTRY-scoped, not schema-scoped",
          R.tradition_scope(R.REGISTRY["Middle Chinese end rhyme (同用 group)"],
                            "eng") != "cell_cited",
          "the schema cites R1, whose from-line includes English indices — "
          "but R1's English tradition is named, under `perfect rhyme`, at "
          "grain=identity. Computed per SCHEMA this returned 'cannot say' "
          "where the source says plainly where English lives.")
    check("the report gives THREE counts for the run, not two (doctrine 79)",
          set(("refused", "ran_found_nothing", "ran_and_fired")) <=
          set(R.relation_report(stream(_quatrain()))),
          "a schema the instrument REFUSED for want of a capability is not a "
          "schema that ran and found nothing.")
    rep = R.relation_report(stream(_quatrain()))
    check("...and three counts over INSTANCES as well, with UNDECIDED kept",
          set(rep["instances"]) == {"true", "false", "undecided"},
          f"{rep['instances']}")
    check("search_k is CONSUMED: a searched span rule reports its k",
          R.search_burden(R.REGISTRY["chain rhyme (rap)"],
                          stream(_quatrain()))["mean_k"] > 1
          and R.search_burden(R.REGISTRY["perfect rhyme"],
                              stream(_quatrain()))["mean_k"] == 1.0,
          "doctrine 56. `Span.search_k` was carried from the first commit and "
          "nothing read it, so a count obtained by SEARCH looked identical to "
          "one obtained by lookup.")


def test_tradition_provenance():
    """M-15a. `Tradition.source` was an `R<n>` pointer into a document whose
    own `from:` lines pointed at an array that was not in the repository.

    Every check here was a MEASURED failure of the first repair attempt, and
    two of them would have shipped a FABRICATED citation, which is worse than
    the gap they were closing.
    """
    from quality import canon_sources as CS
    print("\nM-15a. the survey index, inlined — and the ways it went wrong")

    check("the index is present and complete over the six DECLARED cells",
          CS.loaded() and len(CS.index()) == sum(n for _, _, n in CS.DECLARED)
          == 601,
          f"{len(CS.index())} rows. `loaded()` False would make every witness "
          f"below `None` — cannot tell — which is not `no witness`.")

    # CANNOT TELL IS NOT FAILED — corrected 2026-08-14, found by CI.
    #
    # This asserted `rows is not None`, which turns the ABSENCE OF THE
    # TRANSCRIPT STORE into a test failure. That store lives at
    # `CS.TRANSCRIPT_GLOB`, outside the repository, untracked and machine-local
    # — and `canon_sources.py`'s own docstring has always said so: `verified`
    # is "a property of THIS MACHINE that expires with it". So off that machine
    # the refusal is the DOCUMENTED, EXPECTED answer, and this check was
    # reading it as a defect. On a CI runner it failed at file 37 of 42 and
    # took the five after it down with it.
    #
    # Doctrine 20/28, which this suite enforces elsewhere: "no transcript" and
    # "the rebuild disagrees with the prose" are two states and must not
    # collapse. `rebuild()` already distinguishes them in `why`; only the
    # caller was summing them. The POSITION_CHECKS half is a property of the
    # committed table and is asserted either way.
    rows, why = CS.rebuild(write=False)
    _absent = rows is None and "no transcript" in (why or "")
    check("the POSITIONAL reading is checked against the canon's own prose, "
          "or REFUSES because the transcripts are not on this machine",
          (rows is not None or _absent) and len(CS.POSITION_CHECKS) >= 30,
          ("REFUSED, not failed: %s. Set CANON_TRANSCRIPTS to a session store "
           "to run the rebuild." % why) if _absent else (why or ""))

    # The shift that a head-only check set cannot see.
    check("the checks reach PAST the first sourceless indic entry (position 32)",
          any(i[0] == "I" and int(i[1:]) > 32 for i, _ in CS.POSITION_CHECKS),
          "18 of the indic cell's 74 entries carry no `source` key and are "
          "INTERLEAVED from 32, so a source-keyed reader renumbers the tail "
          "while I1 and I6 still look right. It put `chan (ฉันท์)` on I47, "
          "where the array holds `syair monorhyme quatrain`.")

    check("`md` is NOT a top-level domain here",
          not CS.HOST.search("CLAUDE.md doctrine 18"),
          "with Moldova in the TLD list, `CLAUDE.md doctrine 18` parses as a "
          "hostname and six names — anaphora, epistrophe, repetend, "
          "repetition, refrain/burden/chorus, cynghanedd in English — read as "
          "externally attested on a citation to this repo's own doctrine file.")

    ix = CS.index()
    check("four witness states, and the last two are not `no`",
          {r["witness"] for r in ix.values()} <= set(CS.WITNESSES)
          and {"external", "project", "unrecorded"}
          <= {r["witness"] for r in ix.values()},
          "doctrine 28: `we checked and it is us` and `nobody recorded a "
          "witness` are different sentences with different remedies.")

    bases = set(r["basis"] for r in ix.values())
    check("`unrecorded` splits into an APPEAL and a missing FIELD",
          {"unrecorded/appeal"} and "no_source_field" in bases
          and "appeal" in bases,
          "`standard rhetorical taxonomy` and `no source key at all` both "
          "resolve to nothing, and only one of them is answerable by reading "
          "harder.")

    check("every ADJUDICATED override names the entry it expects",
          all(len(v) == 4 and v[0] for v in CS.ADJUDICATED.values()),
          "the first draft was keyed on position alone, and when the recovery "
          "was corrected the `Thai named rhyme faults` override landed on "
          "`talibun and seloka`. An index is a position; a position is not an "
          "identity. `adjudicate()` raises on drift and on a no-op override.")

    prim = CS.check_primary()
    check("every PRIMARY_IN_REPO citation is still quotable from its file",
          prim and all(p["state"] == "quoted" for p in prim),
          "; ".join("%s %s" % (p["idx"], p["state"]) for p in prim
                    if p["state"] != "quoted")
          or f"{len(prim)} rows, each re-checked by running its own grep — "
             f"Snorri's Háttatal c. 1222-25 in quality/phonology/non.py and "
             f"平水韻 (1252) / 詞林正韻 (1821) in quality/phonology/ltc.py. "
             f"Doctrine 62: the primary source is a spec.")

    prov = R.tradition_provenance()
    check("THREE counts over the traditions, never two (doctrine 79)",
          prov["external"] + prov["project"] + prov["cannot_tell"]
          == prov["distinct"] and prov["cannot_tell"] > 0,
          f"external {prov['external']}, THIS PROJECT'S OWN "
          f"{prov['project']}, cannot tell {prov['cannot_tell']}, of "
          f"{prov['distinct']} distinct on {prov['attachments']} attachments.")

    check("`attested()` is True/False/None and never collapses the last two",
          {t.attested() for s in R.REGISTRY.values() for t in s.traditions}
          == {True, False, None},
          "None PROPAGATES. A schema nobody could attribute and a schema "
          "whose tradition this project invented are different values.")

    check("the traditions this project invented are LABELLED, not dropped",
          prov["project"] > 0
          and all(c["tradition"] and c["cites"] for c in prov["coined"]),
          "an invented name that says it was invented is fine; an invented "
          "name that reads as attested is the defect. "
          + ", ".join(c["tradition"] for c in prov["coined"][:4]) + " …")

    # The false-attribution guard, which is the one that would fabricate.
    attributed = [(t, s) for s in R.REGISTRY.values() for t in s.traditions
                  if t.why.startswith("attributed")]
    bad = [t.name for t, _ in attributed
           if not (CS._distinctive(t.name)
                   & CS._distinctive(ix[t.cites[0]]["name"]))]
    check("every attribution shares a distinctive token with the survey "
          "entry's own NAME, not merely with its tradition field",
          attributed and not bad,
          f"{len(attributed)} attributions, {len(bad)} matched on the "
          f"tradition field alone: {bad[:4]}. Filtering by language BEFORE "
          f"testing uniqueness put `English refrain / burden / chorus` on "
          f"`E3 repetition (same-word rhyme)` and `Finnish Kalevala vahva "
          f"alkusointu` (vahva = STRONG) on `G82 Kalevala WEAK alliteration`.")

    check("a name whose only cell candidate contradicts its language gloss is "
          "NOT attributed",
          CS.attribute("Vietnamese vần chân", ["I61"]) is None,
          "`I61` is `chan (ฉันท์) quantitative template`, Thai. Folding "
          "diacritics makes `chân` and `chan` the same token, and a filter "
          "that can only delete is what stops that becoming a citation.")

    # REWRITTEN 2026-08-13. This pinned the literal 781 and went red when
    # `canon_blocks` was fixed to end a block at a `## ` heading as well as at
    # the next entry: the correct count is 654, and 781 was 127 of §3's own
    # non-relation declarations being read as R112's. The check's INTENT was
    # never stale -- the multi-line reader does still find more than the
    # single-line one -- so it is written as the RELATION now, computed on both
    # sides. A literal here could only ever re-stale on the next canon edit,
    # and this test's own subject is a number that went wrong by being copied.
    _multi = sum(len(CS.refs_in(f)) for _, _, _, f in CS.canon_blocks())
    _single = sum(len(CS.first_line_refs(f)) for _, _, _, f in CS.canon_blocks())
    check("the multi-line `from:` reader finds more than the single-line one",
          _multi > _single,
          "multi-line %d, single-line %d. audit_register.py --provenance "
          "counted the single-line reading with a regex on the first "
          "occurrence only. R1's from-line runs onto a second line, R29's onto "
          "three, and §H/§I write `from:` inline. Doctrine 58 inside the "
          "adversary built to find doctrine-58 errors -- and the 781 this "
          "check used to pin was itself a doctrine-58 error one layer further "
          "in, since a block that ran past `## 3.` counted another section's "
          "declarations as its own." % (_multi, _single))

    check("RHYME_CANON.md now carries publication YEARS, and they are the "
          "real ones",
          all(y in open(CS.CANON_MD, encoding="utf-8").read()
              for y in ("1222-25", "1252", "1821")),
          "the audit's sharpest single finding was `0 publication-year tokens "
          "in 94 KB`. Every year in §8 comes from a repo file that prints it, "
          "never from recollection (doctrine 39).")


def test_null_module():
    """BACKLOG §2.6. The counts had no matched control."""
    print("\n§2.6. the matched control — and the null that is the IDENTITY MAP")
    import quality.relations_null as N
    check("every null states what it PRESERVES and what it DESTROYS "
          "(doctrine 63)",
          all(n.preserves and n.destroys for n in N.NULLS.values()),
          f"{len(N.NULLS)} nulls: {', '.join(sorted(N.NULLS))}")
    check("the seed is FIXED and STATED (doctrine 66)", N.SEED == 20260811)
    # DRAWN 2026-12-10 (typed words, round 3): ~~"I found a cat", "she wore
    # a hat", ...~~. Three drawn rhyme pairs on different keys, so the count
    # has something to keep or move.
    poem = [line for pair in _rhyme_pairs(3, "relations/null/poem",
                                          _drawable()) for line in pair]
    r = N.run(poem, ENG, "perfect rhyme", "count", "line_permutation",
              n=20, language="eng")
    if not r.observed:
        raise AssertionError(f"PREMISE: the drawn poem's end rhymes are "
                             f"observed, so `differing == 0` is not vacuous; "
                             f"observed {r.observed} on {poem} ({CL.said()})")
    check("LINE PERMUTATION is the IDENTITY MAP for a schema with no bounded "
          "line-distance placement",
          r.differing == 0.0 and r.gap_to_max == 0,
          f"observed {r.observed}, null max {r.null_max}, "
          f"{r.differing * 100:.0f}% of replicates differ. This is the null "
          f"this repo uses for Whitman, the Kalevala and BilhaN{'a'}. "
          f"Doctrines 63/68 in a third mechanism.")
    check("...and the derivation SAYS SO before the measurement does "
          "(doctrine 75, per PREDICATE)",
          N.predicted_degeneracy(R.REGISTRY["perfect rhyme"],
                                 N.STATISTICS["count"],
                                 N.NULLS["line_permutation"]) is True
          and N.predicted_degeneracy(R.REGISTRY["perfect rhyme"],
                                     N.STATISTICS["count"],
                                     N.NULLS["within_line_shuffle"])
          is False,
          "derived from the schema's own placement tuple, not from the "
          "corpus. The measurement is still the authority (doctrine 68), and "
          "`report()` prints a disagreement AS a disagreement — one is "
          "already on record: `local_fraction@0` was first given "
          "`line_distance` and derived as biting under line_permutation, and "
          "moved 0 of 20 replicates. The table was corrected to match the "
          "measurement, not the other way round.")
    check("a fraction statistic with no denominator REFUSES rather than "
          "reporting 0.0",
          # DRAWN 2026-12-10 (typed words, round 3): ~~"zzzqx wuggle",
          # "frimble zzzqx"~~. Drawn non-words the dictionary does not read.
          isinstance(N.run([f"{CL.nonword('relations/null/a')} "
                            f"{CL.nonword('relations/null/b')}",
                            f"{CL.nonword('relations/null/c')} "
                            f"{CL.nonword('relations/null/a')}"], ENG,
                           "perfect rhyme", "local_fraction@2",
                           "line_final_permutation", n=2, language="eng"),
                     R.Refusal),
          "doctrine 79: no instances is not a placement of zero.")
    check("the result reports the GAP TO THE NULL MAX and the p RESOLUTION "
          "side by side (doctrine 57)",
          hasattr(r, "gap_to_max") and abs(r.resolution - 1 / 21) < 1e-9,
          "an empirical p at 1/(n+1) reports the resolution, not the effect.")
    check("the observation is built by the SAME pipeline as the replicates "
          "(doctrine 91)",
          N.NULLS["identity"].fn([["a", "b"]], None) == [["a", "b"]],
          "`identity` is not a control; it exists so a difference between "
          "observed and null can never be the rendering.")


def _relations_import_paths():
    """The FULL dotted path of every import in relations.py, where the helper
    below keeps only the top-level package. `from quality import
    rhyme_constraints` and `import quality.phonology.ltc` are both `quality`
    to that one and they are not the same claim: the first is a sibling in the
    quality layer, the second would be this module reaching into a LANGUAGE,
    which is the thing its own docstring says it never does."""
    import ast
    with open(os.path.join(HERE, "relations.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out |= {f"{node.module}.{a.name}" for a in node.names}
    return out


def _relations_imports():
    """Every module relations.py imports, read from its AST rather than by
    grepping — a comment that NAMES lyric_harness is not an import of it, and
    the P10 close deliberately names it in prose."""
    import ast
    with open(os.path.join(HERE, "relations.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module.split(".")[0])
    return out


def _stub_excluded(stub_line):
    """P10's close, exercised end to end with the CALLER'S predicate."""
    # DRAWN 2026-12-10 (typed words, round 3): ~~"a cat", "a hat"~~. Two
    # drawn lines around the stub; their end words are read off by spelling.
    first, last = CL.lines(2, "relations/p10/around-stub", _drawable())
    lines = [first, stub_line, last]
    st = R.build_stream(
        lines, ENG, declaration=dict(DECL),
        line_status=R.line_status_from(lines, lh.is_chorus_stub,
                                       "chorus_stub"),
        exclude_status=("chorus_stub",))
    return ([u.token_text for u in st.units if u.line_final]
            == [_spelled(first)[-1], _spelled(last)[-1]]
            and st.excluded_lines == [(1, "chorus_stub", stub_line)]
            and st.provides("line_status") is True
            and len(st.lines) == 3 and st.lines[1] == ())


def _lyric_stream():
    """A real, public-domain text (Browning, 'Through the Metidja'; see
    data/sources.tsv), which is where the text-order convention's cost was
    MEASURED. Kept in one place so the numbers below and the ones in
    relations.py's docstring come from the same object."""
    # CITED 2026-12-10: was read from `metidja.txt`, a copy of these rows.
    raw = _metidja_lines()
    return R.build_stream(raw, ENG, declaration=dict(
        channels=("nucleus", "coda", "onset", "prominence"), prominence=True))


def test_known_open_defects():
    import quality.rhyme_constraints as C
    print("\nThe five defects §2.8 left OPEN, each now at ONE of the three "
          "honest ends — wired, deleted, or declared inert with the reason. "
          "All five are asserted, so RE-OPENING one is a test failure that "
          "has to be read, exactly as closing one used to be.")

    # ---- P2. CLOSED 2026-08-11 BY DELETION. ------------------------------
    # The assertion that stood here pinned `terminator` as present-and-unread
    # and said in its own note that "the honest close is a deletion". It was
    # right, and the measurement below is what turned that from a preference
    # into a fact: the field was a strict FUNCTION of `magnitude` across all
    # 154 member rules, so it carried zero information, and `_spans_at` has no
    # edge left for it to select between because `ids` IS the locus.
    _rules = [r for s in R.REGISTRY.values() for r in s.spans]
    _mags = {}
    for _r in _rules:
        _mags.setdefault(str(_r.magnitude), set()).add(
            getattr(_r, "terminator", None))
    check("P2 CLOSED by DELETION: SpanRule has no `terminator`, and nothing "
          "in the registry lost a distinction",
          "terminator" not in R.SpanRule.__dataclass_fields__
          # 2026-10-30 (M-323): ~~156~~ 160, two interior schemas.
          # 2026-11-22: ~~160~~ 158, `trite rhyme`'s two members left with
          # it (owner's ruling).
          and len(_rules) == 158
          and all(len(v) == 1 for v in _mags.values())
          and "terminator" not in R.__dict__["_spans_at"].__code__.co_names,
          f"{len(_rules)} member rules over {len(R.REGISTRY)} schemas. Before "
          f"deletion: 153 carried the default 'word_edge' and 1 carried "
          f"'frame_edge', and NO magnitude mapped to two terminators — the "
          f"field was a function of `magnitude` and could not distinguish "
          f"anything. The single non-default was `broken rhyme`, whose "
          f"magnitude 'to_frame_edge' already says it. Deleting a duplicate "
          f"is the close; wiring one would have INVENTED a semantics no "
          f"schema and no canon entry asks for. This assertion now fails if "
          f"the field comes back OR if a magnitude ever needs two of them.")

    # ---- Span.unit. CLOSED 2026-08-11 AS A DECLARED INERT COORDINATE. ----
    check("Span.unit: still inert, and now DECLARED inert in the code rather "
          "than only in this test",
          "unit" in R.Span.__dataclass_fields__
          and "unit" not in R.SpanRule.__dataclass_fields__
          and any(e.field == "Span.unit" for e in R.INERT),
          "doctrine 1: a coordinate nobody reads is a stated assumption that "
          "is not in force, so the declaration lies about what the analysis "
          "depends on. The three honest ends are wire, delete, or KEEP IT AND "
          "DECLARE IT — and the third was previously being taken in a test "
          "file that a reader of relations.py never opens. relations.py §10a "
          "now carries the entry, with the reason and the activation "
          "condition.")
    _un = R.INERT[[e.field for e in R.INERT].index("Span.unit")]
    check("...and its blocker is named as one of doctrine 44/92's three, and "
          "it is `disjoint` — NOT `build`",
          _un.blocker == "disjoint"
          and all(e.blocker in ("build", "obtain", "disjoint")
                  for e in R.INERT),
          "this is the whole content of the entry and the reason 'build the "
          "granularity ladder' is the wrong instruction. Three of the nine "
          "shipped phonologies (fas, san, som) DECLARE grid_unit='mora', so "
          "the declaration half exists; all nine return Syllables from "
          "syllabify() and build_stream indexes those, so the stream half is "
          "the syllable for every one of them INCLUDING those three; and the "
          "consumer half exists in rhyme_constraints.read_channel, in a "
          "module whose own registry never sets the field. Every piece is "
          "built and no two are in one object.")
    _bad = R.check_inert(stream(_quatrain()))
    check("...and the declaration is MEASURED, not asserted — check_inert() "
          "re-derives it and fails in BOTH directions",
          _bad == [],
          "doctrine 48: 'declared inert, with the reason' is a principle that "
          "lives only in prose and gets followed exactly as often as somebody "
          "remembers it. check_inert() enumerates every span the registry can "
          "produce and fails if a declared-inert field has GAINED a value — "
          "so a later session that starts setting Span.unit gets a failing "
          "test instead of a field quietly acquiring a semantics nobody "
          "declared. It also fails if the field is deleted while its entry "
          "survives. Run: python3 quality/relations.py --inert FILE "
          "(any lyric draft)")
    check("...and the sixth inert coordinate this repo has found is IN the "
          "table: rhyme_constraints.Span.unit, where the read is DEAD",
          any(e.field == "rhyme_constraints.Span.unit" for e in R.INERT)
          and len({m.span.unit for c in C.REGISTRY.values()
                   for m in c.members}) == 1,
          "read_channel() branches on `extent.unit != 'syllable'` into "
          "_phone_projection, so a grep for a read finds one. Measured over "
          "that module's registry, 40 of 40 member spans declare 'syllable' "
          "and the branch is unreachable from any shipped constraint. A read "
          "whose values do not exist is not a wiring — which is why the "
          "inventory of inert coordinates has to be MEASURED and not grepped.")
    _reach = [m for c in C.REGISTRY.values() for m in c.members
              if not isinstance(m.span.magnitude, str)]
    check("...and the SEVENTH shape, which neither a grep nor a coverage "
          "report can find: a branch that RUNS and cannot branch",
          any(e.field == "rhyme_constraints.Span.terminator@branch"
              for e in R.INERT)
          and len(_reach) == 11
          and not any(m.span.terminator == "locus_edge" for m in _reach)
          and {m.span.terminator for c in C.REGISTRY.values()
               for m in c.members} == {"count", "locus_edge", "frame_edge"},
          f"`_extent_from` reads terminator to choose the locus edge over the "
          f"frame edge, and the read is reachable only on the {len(_reach)} "
          f"of 40 member spans with an INT magnitude. None of those "
          f"{len(_reach)} declares 'locus_edge', and 'count' and 'frame_edge' "
          f"both take the frame side — so three declared values and full line "
          f"coverage produce ONE behaviour, on every reachable member, every "
          f"time. check_inert() censuses the BRANCH each value selects "
          f"rather than the values, because counting values would report this "
          f"field LIVE while its behaviour is a constant.")

    # ---- text-order. CLOSED 2026-08-11 BY WIRING, and the DECLINE it -----
    # replaces was FALSE. It was recorded as "a NAMING decision, not a defect:
    # the convention is correct ... for no measurable gain". Measured, the
    # gain is 114 instances on a real draft, 72 of them TRUE.
    _ord = R.realise(R.REGISTRY["perfect rhyme"], stream(_quatrain()),
                     keep="all")
    check("text-order, half 1: a SYMMETRIC schema is byte-identical — the "
          "skip really was exact de-duplication there",
          all(i.a.head() <= i.b.head() for i in _ord)
          and R.order_burden(R.REGISTRY["perfect rhyme"],
                             stream(_quatrain()))["recovered_instances"] == 0,
          f"{sum(1 for s in R.REGISTRY.values() if s.spans[0] == s.spans[1])}"
          f" of the {len(R.REGISTRY)} schemas have spans[0] == spans[1], so "
          "A and B are the same list and (b, a) is always enumerated too. Every count this "
          "repo has taken over a symmetric schema is unmoved, which is the "
          "precondition for touching this at all.")
    _ls = _lyric_stream()
    _asym = [n for n, s in R.REGISTRY.items() if s.spans[0] != s.spans[1]]
    _burd = {n: R.order_burden(R.REGISTRY[n], _ls) for n in R.REGISTRY}
    _rec = {n: b for n, b in _burd.items() if b["recovered_instances"]}
    check("text-order, half 2: the DECLINE was FALSE — on an ASYMMETRIC "
          "schema the skip DELETED instances, and only there",
          # 2026-10-31 (M-311 F1, R2's mosaic ruling): ~~17~~ 16 asymmetric,
          # ~~409 / 383~~ 26 / 0 recovered. Mosaic rhyme's two members are
          # now one rule (equal free runs from the line ends), so it has no
          # text-order skip; and on this fixture phonology it refuses for the
          # `reduced_vowel` quotient. amphisbaenic (22 / 0) and cynghanedd
          # lusg (4 / 0) are unmoved.
          len(_asym) == 16
          # REPINNED 2026-09-25 from 103 / 65 over four schemas: cynghanedd sain drosgl stopped firing: since 2026-09-25 it is sain's three-node figure with the answering edge relocated to a non-initial stressed syllable, where it was the bare onset edge that any two words of an English line could satisfy, and
          # a full figure has no text-order skip to recover from.
          # REPINNED 2026-10-30 from 88 / 62 (M-322 item 4, G1): `_bucket_key` keyed a flush_right `each` channel at the span's FIRST unit, so mosaic rhyme's free run was filed under its first syllable and every pair the judge accepts on the last was pruned before it was judged. Keyed at the last unit, mosaic rhyme recovers 383 (was 62); amphisbaenic rhyme (22 / 0) and cynghanedd lusg (4 / 0) are unmoved.
          and sum(b["recovered_instances"] for b in _burd.values()) == 26
          and sum(b["recovered_true"] for b in _burd.values()) == 0
          and not any(b["symmetric"] for b in _rec.values()),
          f"metidja.txt, all {len(R.REGISTRY)} schemas: "
          f"{sum(b['recovered_instances'] for b in _burd.values())} "
          f"instances recovered over {len(_rec)} schemas "
          f"({', '.join(sorted(_rec))}), {sum(b['recovered_true'] for b in _burd.values())} "
          f"of them TRUE, and ZERO on any of the "
          f"{len(R.REGISTRY) - len(_asym)} symmetric schemas. On an "
          f"asymmetric schema the two members come from DIFFERENT rules, so "
          f"(b, a) is generally not enumerated and there was nothing to "
          f"de-duplicate — the skip was pure loss. `mirrored()` drops a "
          f"reversed pair only where the mirror is genuinely a candidate.")
    # THE CONCRETE CASE, HISTORY (2026-10-31, M-311 F1). Until R2's ruling
    # mosaic rhyme carried this: its members came from DIFFERENT rules (a
    # line-final word against a free run), and 383 of its 714 TRUE instances
    # on these lines existed only because the positional skip was removed --
    # the single-word member printed after the run. Those instances were end
    # rhymes with a word before them, which the ruled rule does not admit,
    # and its two members are now ONE rule, so the claim has no carrier
    # there; the general claim above stands on amphisbaenic rhyme.
    _mo = R.REGISTRY["mosaic rhyme"]
    check("...and the concrete case's schema is symmetric now: `mosaic rhyme` "
          "has no text-order skip to recover from",
          _mo.spans[0] == _mo.spans[1]
          and _burd["mosaic rhyme"]["recovered_instances"] == 0,
          str(_burd["mosaic rhyme"]))
    check("...and `cynghanedd lusg` recovers candidates that still read "
          "FALSE, so 'recovered' and 'TRUE' are not the same claim",
          _burd["cynghanedd lusg"]["recovered_instances"] == 4
          and _burd["cynghanedd lusg"]["recovered_true"] == 0
          and len(R.realise(R.REGISTRY["cynghanedd lusg"], _ls,
                            keep="all")) == 19,
          "doctrine 20: a schema can gain candidates the old skip deleted "
          "and still judge every one of them False. The recovered pairs "
          "here are wrong for a phonological reason, not hidden by the "
          "ordering bug being also correct — the two questions (was this "
          "candidate EVALUATED, and did it PASS) stay separate on purpose.")
    check("...and the loss is COUNTED from now on, from realise()'s own "
          "tally rather than a re-derived loop",
          set(R.order_burden(R.REGISTRY["mosaic rhyme"], _ls))
          >= {"symmetric", "instances", "deduplicated_candidates",
              "recovered_instances", "recovered_true"},
          "doctrine 56's sibling: search_burden() counts hypotheses, "
          "order_burden() counts what the convention costs. Counting the raw "
          "A x B cross product instead would be a different denominator "
          "dressed as the same one — it skips the frame and bucket join and "
          "reads 9,044 where the schema reports 15 (adversary 7).")
    # P10 CLOSED 2026-08-11 as a DECLARED COORDINATE. The assertion that used
    # to stand here said the stream had no field for a line status, and
    # closing it had to fail a test somebody reads. It did. What replaces it
    # pins the three properties the close must PRESERVE, because the easy
    # wrong fix -- a `&c.` regex inside relations.py -- would satisfy the
    # headline and break all three.
    # CITED 2026-12-10: a printed chorus stub, read at its place in the
    # collection rather than copied (rows 39 and 48 print it again).
    STUB = CL.cite("song/eng_parlour_benjamin_hanby.txt", 30, "ea7c751949")
    # THE LAST CONJUNCT USED TO BE A NAME GREP -- no callable in `dir(R)`
    # with "stub" in its name -- and on 2026-08-23 it went red for two
    # reasons at once, only one of which was a defect. `declare_stub_
    # resolution` and `search_stub_resolution` are about RESOLUTION, which is
    # a different question from DETECTION and is exactly what this module
    # should offer; the grep could not tell them apart. What it DID correctly
    # catch was `search_stub_resolution` doing `import lyric_harness` and
    # calling `is_chorus_stub` -- shipping a detector by reference instead of
    # by regex, the same defect at one remove. The import is gone and the
    # predicate is now the caller's, the way `declare_orthography` takes the
    # rime rule. The conjunct is BEHAVIOURAL now: ask the module to resolve
    # stubs with nobody having said which lines are stubs, and it must
    # REFUSE. A name cannot tell you that; a call can.
    # DRAWN 2026-12-10 (typed words, round 3): ~~"a plain line"~~ and ~~"a
    # cat"~~ below. A drawn line; its end word is read off by spelling.
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~one drawn
    # line, `CL.lines(1, "relations/p10/plain", _drawable())`~~. Every sung
    # line of three to eight one-reading words (`_drawable()`).
    _lines = _lines_where(_drawable())
    _counted("sung lines of three to eight one-reading words", len(_lines))
    _guessed, _moved = [], []
    for _line in _lines:
        _undeclared = R.search_stub_resolution(stream([STUB, _line]))
        if not (isinstance(_undeclared, R.Refusal)
                and _undeclared.capability == "line_status"):
            _guessed.append((_line, _undeclared))
        _plain = stream([_line, STUB])
        if not ([u.token_text for u in _plain.units if u.line_final]
                == [_spelled(_line)[-1], "c"]
                and _plain.provides("line_status") is False):
            _moved.append(_line)
    check("P10 closed: relations.py holds a LINE STATUS and ships no detector",
          "line_status" in R.Stream.__dataclass_fields__
          and R.tokenise(STUB)[-1] == "c"
          and "lyric_harness" not in _relations_imports()
          and bool(_lines) and not _guessed,
          "the stub is a LINE STATUS and the stream now has the field. The "
          "TOKENISER is unchanged and still reads '&c' as 'c' — that is "
          "correct, because it is a pointer, not a word, and deciding which "
          "printed mark is a pointer is the EDITION's business (BACKLOG §2.4: "
          "Finnish prints 'j. n. e.', Malay 'd. s. b.'). relations.py ships "
          "no pattern, imports nothing from lyric_harness, and REFUSES to "
          f"guess, on {len(_lines)} lines; {len(_guessed)} did not: "
          f"{_guessed[:3]}")
    check("...and the caller's own predicate excludes it, with the loss "
          "RECORDED",
          _stub_excluded(STUB),
          "build_stream(line_status=..., exclude_status=('chorus_stub',)) "
          "with lyric_harness.is_chorus_stub as the declared predicate: 'c' "
          "stops being an end word, and the dropped line lands in "
          "Stream.excluded_lines rather than vanishing (doctrine 79).")
    check("...and a stream that declares nothing is unchanged, byte for byte",
          bool(_lines) and not _moved,
          "the coordinate is INERT by default. A capability nobody declared "
          f"must not change a single count. {len(_lines)} lines read; "
          f"{len(_moved)} fail: {_moved[:4]}")

    # P11 CLOSED 2026-08-11 ON BOTH HALVES AND ON THE SEAM BETWEEN THEM. The
    # assertion below is unchanged and still passes; its TITLE was false from
    # the moment `quality/phonology/__init__.py` landed, because
    # `Syllable.nucleus` is annotated `object` there now and
    # `Phonology.parses()` is the declared hook that produces a two-reading
    # syllable. What the assertion actually pins is a different and still-live
    # fact -- that the SHIPPED `eng`, and this file's fixture over it, declare
    # ONE reading -- which is the pin that keeps every other count in this file
    # honest. Retitled rather than deleted: a check whose title outruns its
    # assertion is doctrine 17's error in miniature.
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~"wind",
    # typed~~. Every plain dictionary word `cmudict.dict` reads two or more
    # distinct ways: the lexicon lists at least that many readings (it adds
    # its accent alternates, so it lists more for 4,035 of them), and the
    # fixture reads the word in the first reading's number of syllables,
    # each nucleus one string.
    _homographs = [w for w in _plain_words()
                   if len(_distinct(_readings()[w])) >= 2]
    _counted("plain words with two or more readings", len(_homographs))
    _one_declared = []
    for w in _homographs:
        syl = ENG.syllabify(w)
        if not (len(_lex().entries.get(w, ())) >= len(_distinct(_readings()[w]))
                and len(syl) == _nsyl(_first(w))
                and all(isinstance(x.nucleus, str) for x in syl)):
            _one_declared.append((w, len(_lex().entries.get(w, ())),
                                  len(_distinct(_readings()[w])), len(syl),
                                  _nsyl(_first(w))))
    # TYPED→DRAWN 2026-12-11 (owner: "figure out how"): ~~the typed pin
    # beside the population, `len(_lex().entries["wind"]) == 2`, one
    # syllable, one nucleus string~~. DROPPED: the population above reads
    # that word with every other homograph, and the syllable and nucleus
    # halves of the pin are its own. Its `== 2` is not kept as a population
    # either: the stricter "every raw reading is in the lexicon" fails on
    # 189 words as written and on 323 after the before-R table (e.g.
    # america, aguirre). The lexicon also respells a vowel before an R that
    # a vowel follows, so ">=" is the most the test can claim without
    # copying the reader's rule.
    check("P11's production half is CLOSED, and the shipped `eng` still "
          "declares ONE reading — which is what keeps this fixture honest",
          bool(_homographs) and not _one_declared,
          f"{len(_homographs)} words read; {len(_one_declared)} fail "
          f"(word, lexicon readings, raw readings, syllables read, first "
          f"reading's syllables): {_one_declared[:4]}. "
          "`quality.phonology.Syllable` can hold a knowledge set as of "
          "2026-08-11 and `Phonology.parses()` is the hook that produces one. "
          "The DEFAULT is still the single reading, in eng and in this "
          "fixture, so nothing here moves. See quality/test_homograph.py for "
          "the same fixture wired the other way, where a homograph's rhyme "
          "stops being a perfect rhyme and becomes UNDECIDED.")
    A, D = R.Agree(), R.Differ()
    both = frozenset({"IH", "AY"})
    check("P11 closed (comparison half): a channel may hold a KNOWLEDGE SET "
          "and an unresolved homograph reads UNDECIDED",
          A(both, "IH").value is None and D(both, "IH").value is None,
          "mined from rhyme_constraints.py's frozenset-per-channel (M-16's "
          "one genuine advance, stranded in a file with no caller). Before "
          "this, one reading was picked and a verdict returned on a reading "
          "nobody declared.")
    check("...and set algebra still DECIDES where the readings agree on the "
          "answer",
          A(both, "UW").value is False
          and A(frozenset({"IH"}), "IH").value is True,
          "disjoint readings cannot agree; a singleton set is certain "
          "knowledge. UNDECIDED is reserved for genuine ambiguity.")
    check("...and an uncertain read is a WILDCARD in the candidate index, "
          "never pruned",
          R.uncertain(both) and not R.uncertain(frozenset({"IH"}))
          and not R.uncertain(("N", "D")),
          "a tuple is ONE value (a cluster), not a set of readings. Bucketing "
          "a homograph on one reading would delete exactly the pairs P11 is "
          "about — the Persian pruning failure arriving from the other side.")
    check("...and doctrine 25 survives it: two ABSENT codas still agree, "
          "muted",
          A((), ()) == R.Read(True, False, "")
          and D((), ()).value is False,
          "a quarter of the sonnets' mandated pairs have two empty codas. A "
          "set-algebra rewrite that lost this would delete them all.")
    # ...and the whole path, through realise(), not only the predicate. A
    # coordinate that is only reachable from a unit test is the fourth inert
    # coordinate wearing a fix.
    # DRAWN 2026-12-10 (typed words, round 3): ~~"the wind", "I could not
    # find"~~. A drawn one-syllable word that `cmudict.dict` reads two or
    # more ways, every reading stressed and one syllable long, with stressed
    # vowels that differ; and a drawn partner that rhymes with its FIRST
    # reading (`CL.end_key`) on another onset. Such words end lines in few
    # files, so the partner draw asks for one.
    def _homograph(w):
        rs = _readings().get(w, ())
        return (len(rs) > 1
                and all([p[-1] for p in r if p[-1].isdigit()] == ["1"]
                        for r in rs)
                and len({p for r in rs for p in r if p[-1].isdigit()}) > 1)

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~a drawn
    # homograph (`relations/p11/homograph`) and a drawn partner
    # (`relations/p11/partner`) among line-final words~~. Every plain
    # dictionary word meeting `_homograph`, paired with every plain word of
    # one syllable and one reading that rhymes with its FIRST reading
    # (`_rhyme_key`) on another onset (`_onset_before`).
    _partners = _group(_monosyllables(_plain_words()),
                       lambda w: _rhyme_key(_first(w)))
    _cases = sorted((h, f) for h in _plain_words() if _homograph(h)
                    for f in _partners.get(_rhyme_key(_first(h)), ())
                    if f != h and _onset_before(_first(f))
                    != _onset_before(_first(h)))
    _counted("homograph ~ first-reading rhyme pairs", len(_cases))
    _undecided, _named = [], []
    for _h, _f in _cases:
        hom = R.realise(R.REGISTRY["perfect rhyme"],
                        R.build_stream([_h, _f], HomographFixture(),
                                       declaration=dict(DECL)), keep="all")
        cert = R.realise(R.REGISTRY["perfect rhyme"],
                         R.build_stream([_h, _f], ENG,
                                        declaration=dict(DECL)), keep="all")
        if not (len(hom) == 1 and hom[0].verdict is None
                and len(cert) == 1 and cert[0].verdict is True):
            _undecided.append((_h, _f, [i.verdict for i in hom],
                               [i.verdict for i in cert]))
        if not (len(hom) == 1 and any(r.value is None and "homograph" in r.note
                                      for _, _, r in hom[0].reads)):
            _named.append((_h, _f))
    check("P11, END TO END: a two-reading phonology makes a homograph's "
          "rhyme UNDECIDED through realise(), where the one-reading fixture "
          "asserts a VERDICT",
          bool(_cases) and not _undecided,
          f"{len(_cases)} pairs read; {len(_undecided)} fail (homograph, "
          f"partner, knowledge-set verdicts, single-pronunciation verdicts): "
          f"{_undecided[:3]}. The single-pronunciation "
          f"fixture reports each pair as a PERFECT "
          f"RHYME on the first reading — correct for that reading, wrong for "
          f"the others, and nothing in the output said which one it had "
          f"read. That is a "
          f"false positive on a homograph, not merely a missing feature. The "
          f"pair is not PRUNED either: an uncertain nucleus is a wildcard in "
          f"the candidate index, so the homograph survives to be refused "
          f"instead of being deleted from the sample.")
    check("...and the refusal names itself on the Instance's reads",
          bool(_cases) and not _named,
          f"{len(_cases)} pairs read; {len(_named)} fail: {_named[:4]}")
    # MISSING F-1 CLOSED 2026-08-10. This check used to assert the gap was
    # open; closing a gap must fail a test that has to be read, and it did.
    # What replaces it pins the two properties that make `eng` usable here --
    # it exists, and it REFUSES rather than guessing.
    from quality.phonology import get as _get, declared as _declared
    check("an `eng` phonology is declared (MISSING F-1 closed)",
          "eng" in _declared(),
          f"declared: {_declared()}")
    _e = _get("eng")
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~"hypotenuse"
    # (typed) refused, a drawn word (`relations/f1/read`) read, and a drawn
    # rhyme pair (`relations/f1/rhymes`) for `rhymes()`~~. REFUSED: every
    # plain word the English collection ends a sung line on that
    # `cmudict.dict` does not list and that is not derived by a stated rule
    # (`w` = a listed word + s, or a listed -ing word with its g dropped,
    # -in). READ: every plain dictionary word whose readings, in
    # `cmudict.dict` and in the reader's lexicon with its accent alternates
    # (`Lexicon.pronunciation_variants`, a filter on the input only), are of
    # one length and hold a vowel: a word whose readings differ in length is
    # left out of its stream by design (M-324). `rhymes()`: every pair of
    # `_perfect_pairs` over the one-reading plain dictionary words.
    _listed = _readings()
    _oov = sorted({w for _name, line in _sung_lines()
                   for w in CL.words_of(line)[-1:]
                   if re.fullmatch(r"[a-z]+", w) and w not in _listed})
    _derived = [w for w in _oov if (w.endswith("s") and w[:-1] in _listed)
                or (w.endswith("in") and w + "g" in _listed)]
    _unlisted = sorted(set(_oov) - set(_derived))
    _counted("unlisted plain line-final words, none derived by -s or -in'",
             len(_unlisted))
    print(f"        left out, derived by -s or -in': {len(_derived)}")
    _guessed = [w for w in _unlisted if _e.syllabify(w) != []]

    def _one_length(w):
        n = {_nsyl(r) for r in [*_listed[w],
                                *_lex().pronunciation_variants(w)]}
        return len(n) == 1 and min(n) > 0
    _readable = [w for w in _plain_words() if _one_length(w)]
    _counted("plain words of one reading length with a vowel", len(_readable))
    print(f"        left out, readings of more than one length or no vowel: "
          f"{len(_plain_words()) - len(_readable)}")
    _refused = [w for w in _readable if not _e.syllabify(w)]
    check("eng REFUSES an out-of-dictionary word rather than guessing",
          bool(_unlisted) and not _guessed and bool(_readable)
          and not _refused,
          f"known gap 1's canary. An empty syllabification is a refusal, not a "
          f"zero-syllable word, and doctrine 79 says it must not land in a "
          f"violation numerator. {len(_unlisted)} unlisted words read, "
          f"{len(_guessed)} guessed: {_guessed[:4]}; {len(_readable)} listed "
          f"words read, {len(_refused)} refused: {_refused[:4]}")
    _pairs = _perfect_pairs([w for w in _plain_words() if _one_reading(w)])
    _counted("perfect-rhyme pairs of one-reading plain words", len(_pairs))
    _answered = [p for p in _pairs if _e.rhymes(*p) is not None]
    check("eng leaves `rhymes()` as the inherited stub, deliberately",
          bool(_pairs) and not _answered,
          "doctrine 84: a phonology that DECLARES a relation wins over the "
          "channels. English's rhyme relation IS the channel comparison under "
          "Declaration's theta, so implementing it here would hard-code one "
          "threshold inside the phonology and hide it from the declaration "
          f"tuple (doctrine 1). {len(_pairs)} pairs read; {len(_answered)} "
          f"answered: {_answered[:4]}")


# ---------------------------------------------------------------------------
# X. THE SURFACES THAT HAD NEVER RUN.  An execution-trace differential found
#    `print_inert_report`, `print_relation_report` and the caesura/refrain
#    frame writers with no live caller anywhere in the repository, while
#    `quality/RESULTS_CYM_RHYME.md` §10a and METHOD doctrine 56 both publish
#    answers obtained from them.  Doctrine 48: a principle is only real once
#    it is mechanical, and a check that cannot fail is decoration.  Every
#    number below is MEASURED by running the thing.
# ---------------------------------------------------------------------------

# CITED 2026-12-10: was the path of `metidja.txt`, a copy of the cited
# Browning rows (`METIDJA_ROWS`); the checks that run `relations.py` on a
# FILE now run it on those rows written to a temporary file.


def _capture(fn, *a, **kw):
    """-> (return value, printed text). The renderers are the never-executed
    half, so their OUTPUT has to be looked at, not only their exit code."""
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = fn(*a, **kw)
    return out, buf.getvalue()


def _cym_stream(name):
    """-> (raw lines, Stream) for one staged Welsh file, through the real
    `cym` phonology rather than the English fixture. Blank lines and the
    printed gwant are KEPT: `mark_printed_caesura` reads `text_lines`."""
    from quality.phonology import get as _get
    raw = [l.rstrip() for l in
           open(os.path.join(HERE, "..", "corpus", name),
                encoding="utf-8").read().splitlines()]
    # M-39: the derivation is `build_stream`'s to make.  Pre-computing it and
    # passing the result labelled the absence of blank lines as a declaration.
    return raw, R.build_stream(raw, _get("cym"),
                               declaration={"language": "cym"})


def test_inert_command_runs_and_can_fail():
    """X1. `relations.py --inert` — the command every `Inert.measured` field
    names, RUN.

    `print_inert_report`'s own docstring promises "Exit 1 on any finding, so a
    declaration that has become false is a failing command and not a paragraph
    somebody reads", and until 2026-08-13 the command had never once been
    invoked. Both halves are pinned here: that it exits 0 on the file its own
    entries name, and that it CAN exit 1 — because a check that cannot fail is
    decoration and the promise is worth exactly what its falsifier is worth.
    """
    print("\nX1. --inert: the published answer, and the falsifier that makes "
          "it worth publishing")
    import inspect
    rc, text = _capture(R.main, ["--inert", _metidja_file()])
    check("`relations.py --inert metidja.txt` RUNS and exits 0 — the three "
          "declared-inert coordinates all still hold",
          rc == 0 and "VERDICT: every declaration holds" in text
          and "FAIL" not in text,
          "measured: Span.unit 1 value over 5,761 observations, "
          "rhyme_constraints.Span.unit 1 over 40, "
          "rhyme_constraints.Span.terminator@branch 1 (frame side) over 11, "
          "and 0 SYMMETRIC schemas recovering a deleted instance. This is "
          "the command in every INERT entry's `measured` field and nothing "
          "in this repository had ever run it.")
    _q = stream(_quatrain())
    _rcq, _ctext = _capture(R.print_inert_report, _q)
    _census = R.inert_census(_q)
    check("...and the census it PRINTS is the one check_inert() reads, so "
          "the number a reader sees and the verdict cannot drift",
          _rcq == 0 and _ctext.count("MEASURED  :") == len(R.INERT) == 3
          and all(f"{len(v)} value(s) over {n} observations" in _ctext
                  for n, v in _census.values()),
          f"{len(R.INERT)} entries, {_ctext.count('MEASURED  :')} MEASURED "
          f"rows, census {[(n, v) for n, v in _census.values()]} — doctrine "
          f"58: the count is taken over the text in hand, never recorded in "
          f"the entry.")

    # THE FALSIFIER, ARM 1: real input, no patching. A stream with no spans
    # tests nothing, and doctrine 20 says not-tested is not a pass.
    rc0, t0 = _capture(R.print_inert_report, stream([]))
    check("EXIT 1 IS REACHABLE ON REAL INPUT: a stream with no observations "
          "fails rather than passing vacuously",
          rc0 == 1 and "not a pass" in t0,
          "doctrine 20. `Span.unit: no observations on this stream, so the "
          "inertness claim was not tested`. Verified end to end through the "
          "CLI as well: `python3 quality/relations.py --inert EMPTY` exits 1.")

    # THE FALSIFIER, ARM 2: the direction that actually matters — somebody
    # starts SETTING the field and the entry silently becomes a lie.
    _orig = R.enumerate_spans

    def _two_valued(rule, stream_, **kw):
        for n, sp in enumerate(_orig(rule, stream_, **kw)):
            yield dataclasses.replace(sp, unit="phone") if n % 3 == 0 else sp
    R.enumerate_spans = _two_valued
    try:
        bad = R.check_inert(stream(_quatrain()))
        rc1, t1 = _capture(R.print_inert_report, stream(_quatrain()))
    finally:
        R.enumerate_spans = _orig
    check("...and EXIT 1 on the direction that matters — a declared-inert "
          "field that GAINS a second value",
          rc1 == 1 and any("Span.unit" in b and "LIVE now" in b for b in bad),
          f"{bad[:1]} — so a later session that wires Span.unit gets a "
          f"failing command, not a field quietly acquiring a semantics "
          f"nobody declared. Restored afterwards: check_inert is clean "
          f"again ({R.check_inert(stream(_quatrain()))}).")
    check("...and the run is clean again once the patch is removed, so this "
          "test cannot leave the module poisoned",
          R.check_inert(stream(_quatrain())) == [])

    # The unread coordinate INSIDE the unread-coordinate checker.
    check("check_inert() takes (stream) alone — its `chans` parameter was "
          "declared and never read, and is gone",
          list(inspect.signature(R.check_inert).parameters) == ["stream"],
          f"{inspect.signature(R.check_inert)} — an unread parameter in the "
          f"one function whose job is to catch unread coordinates. No caller "
          f"passed it; doctrine 1's three honest ends are wire, delete or "
          f"declare, and nothing declares it.")

    # WHAT --inert DOES NOT ANSWER, so the citation in the record is not
    # mistaken for this command's own output.
    check("the INERT table is THREE span-shaped fields, and none of them is "
          "an anchor / diacritic / glide coordinate",
          {e.field for e in R.INERT} == {
              "Span.unit", "rhyme_constraints.Span.unit",
              "rhyme_constraints.Span.terminator@branch"},
          "quality/RESULTS_CYM_RHYME.md §10a is headed "
          "'None of the four declared coordinates is inert "
          "(`relations.py --inert`'s question)' and its four coordinates are "
          "anchor depth, anchor rule, diacritics and glide — measured by "
          "quality/cym_rhyme_rate.py over pair verdicts, not by this "
          "command, which reports three entirely different fields. The "
          "shared name is `relations.py`'s OWN §10a (the INERT section, and "
          "what this report's header prints); the two are different "
          "questions and only one of them has a command.")


def test_relation_report_renderer_runs():
    """X2. `print_relation_report` — the module's default human-facing output,
    never executed in any traced scenario.

    A renderer nothing runs is a renderer whose KeyError nobody has met. The
    unsourced branch is the one that reads a second dict by schema name, so
    it is exercised on a real text where an unsourced schema actually fires.
    """
    print("\nX2. the default report path, RUN — and its printed numbers "
          "checked against the dict it renders")
    rep = R.relation_report(stream(_quatrain()))
    _, text = _capture(R.print_relation_report, rep)
    check("print_relation_report() runs and prints doctrine 79's three "
          "counts as the dict holds them",
          f"REFUSED {rep['refused']}" in text
          and f"RAN AND FOUND NOTHING {rep['ran_found_nothing']}" in text
          and f"RAN AND FIRED {rep['ran_and_fired']}" in text,
          "the renderer and relation_report() are two objects and only the "
          "dict had a test; a renderer that quietly printed the wrong field "
          "would have been invisible.")
    check("...and the three INSTANCE counts too, UNDECIDED included",
          f"decided-true {rep['instances']['true']}" in text
          and f"UNDECIDED {rep['instances']['undecided']}" in text
          and "A COUNT HERE IS NOT EVIDENCE" in text,
          f"{rep['instances']} — the ternary this module exists to preserve, "
          f"and the pointer to the matched control, both reach stdout.")

    # THE WHOLE VERB, on a real public-domain text, through main().
    rc, out = _capture(R.main, [_metidja_file()])
    check("`python3 quality/relations.py metidja.txt` RUNS end to end and "
          "exits 0",
          rc == 0 and "phonology eng   schemas declared 79" in out
          and "REFUSED 27 (capability 27 · EMPTY DECLARED FRAME 0 · OTHER 0)"
          in out and "RAN AND FOUND NOTHING 28" in out
          and "RAN AND FIRED 24" in out,
          "REFUSED 27 · RAN AND FOUND NOTHING 28 · RAN AND FIRED 24, "
          "REPINNED 2026-11-26 (main 300c21c536 merged into the Rule 1 "
          "branch) from FOUND NOTHING ~~29~~: the two repins below stack. "
          "`trite rhyme` leaves the declared schemas and FOUND NOTHING, and "
          "`reverse rhyme` moves from FOUND NOTHING to FIRED, so each took "
          "30 to 29 on its own tree and the merged tree reads 28; measured "
          "on the merged tree, 27 + 28 + 24 = 79 declared. "
          "REPINNED 2026-11-24 (the owner's ruling on hyphenated words, "
          "\"lift it\") from FOUND NOTHING ~~30~~ and FIRED ~~23~~: line 5's "
          "`double-eyed` is read from its two dictionary parts now (units "
          "92 -> 95, unreadable tokens 5 -> 4), so it rhymes with the "
          "poem's other `-ide` ends (perfect rhyme 76 -> 89 instances) and "
          "reverse rhyme fires once (1 true of 16); measured "
          "against 74861ec95d with eng.py alone put back, it is the only "
          "schema that moved between the counts. "
          "REPINNED 2026-11-22 (owner's ruling: the declared trite pairs "
          "come out, and `trite rhyme` with them) from declared ~~80~~ and "
          "FOUND NOTHING ~~30~~: it ran on Browning's lines and found "
          "nothing, so it leaves that count and no other; measured against "
          "main, decided-false falls by its 91 pairs and nothing else moves. "
          "REPINNED 2026-11-20 (owner's ruling: a word may rhyme with "
          "itself) from FOUND NOTHING ~~31~~ and FIRED ~~22~~: rime riche "
          "no longer requires different words, so it fires on the 15 "
          "repeated words `repetition` also finds; measured against main, "
          "it is the only schema that moved. "
          "REPINNED 2026-11-16 (stage 4) from FOUND NOTHING ~~30~~ and FIRED "
          "~~23~~: incremental repetition is the one-word diff now, and the "
          "12 instances it found were lines repeated word for word, which "
          "the rule no longer admits; it runs and finds nothing. "
          "REPINNED 2026-10-31 (M-311 F1, R2's mosaic ruling) from FOUND "
          "NOTHING ~~29~~ and FIRED ~~24~~: mosaic rhyme's 714 instances on "
          "Browning's lines were end rhymes with a word before them, which "
          "the ruled rule does not admit, and no member crosses a word "
          "boundary at a stressed anchor; it runs and finds nothing. "
          "REPINNED 2026-10-30 (`MISSING.md` M-323) from declared ~~78~~ and "
          "FIRED ~~22~~: `internal assonance` and `internal consonance` are "
          "declared and both fire on Browning's lines; alliteration still "
          "fires (4 instances), so no count moved out of FIRED. "
          "REPINNED 2026-09-25 from 27 · 28 · 23 on both trees: cynghanedd sain drosgl stopped firing: since 2026-09-25 it is sain's three-node figure with the answering edge relocated to a non-initial stressed syllable, where it was the bare onset edge that any two words of an English line could satisfy. "
          "REPINNED 2026-09-22 by running this verb on both trees: at "
          "f05dbf71 it read REFUSED 30 (4 OTHER — the unsupported shapes) · "
          "25 · 23. The three sain figures now judge (and find nothing in "
          "Browning's lines) and the 平仄 template refuses for its declared "
          "inputs, so OTHER goes 4 -> 0, capability 26 -> 27 and found-"
          "nothing 25 -> 28. The assertion pinned FIRED 20 while the prose "
          "said 24 and the tree measured 23 — stale before this change. "
          "Earlier: REFUSED 24 · RAN AND FOUND NOTHING 29 · RAN AND FIRED 24. "
          "REPINNED 2026-08-23 from ~~31 · 26 · 20~~ (2026-08-22, M-39) and "
          "before that ~~26 · 27 · 24~~ (2026-08-13). SEVEN SCHEMAS STOPPED "
          "REFUSING on this text, and the move is the capability work of "
          "2026-08-22/23, not drift. THREE of the seven are attributable "
          "here by measurement rather than by argument: withdrawing "
          "`eng.English.quotients` in memory and re-running this same verb "
          "gives REFUSED 27 · RAN AND FIRED 22, so the shipped manner and "
          "trite partitions account for 3 refusals and 2 of the extra "
          "firings (the trite partition came out 2026-11-22). The other four are the stub, sense, lift, beat and "
          "delivery seams that landed in the same window. M-39's own note "
          "still holds and is why the number is not simply back at 26: "
          "`metidja.txt` prints NO blank line, so it supplies no stanza "
          "ground and the five `frame=\"stanza\"` schemas refuse on it "
          "instead of quantifying over one frame.")

    # THE UNSOURCED BRANCH MOVED TO A FIXTURE WHERE IT FIRES FOR A REASON.
    # This used to read `"[UNSOURCED] blues AAB stanza" in out` off the
    # metidja run above, and M-39 showed that hit for what it was: metidja is
    # sixteen lines of Browning with no stanza break, the collapsed frame put
    # all sixteen in one stanza, and a schema that wants an AAB TRIPLET found
    # one across a poem that has no triplet in it. The branch was exercised by
    # an artefact. It is exercised here by an actual AAB stanza — two of
    # them, so the `forall stanza` figure has something to quantify over —
    # and the fixture declares its ground the way the corpus does, with a
    # printed blank line.
    # DRAWN 2026-12-10 (typed words, round 3): ~~two typed twelve-bar
    # stanzas~~. Each stanza is a drawn line said twice and then the drawn
    # line that rhymes with it; the two stanzas are on different keys.
    (a1, a2), (b1, b2) = _rhyme_pairs(2, "relations/x2/aab", _drawable())
    aab = [a1, a1, a2, "", b1, b1, b2]
    print(f"        drawn: {aab} ({CL.said()})")
    blues_st = R.build_stream(aab, ENG, declaration={"language": "eng"})
    check("the AAB fixture supplies a stanza ground from its printed blank "
          "line, and TWO stanzas — not one, which is what made the old hit "
          "meaningless",
          blues_st.frames.stanza_source == "blank_lines"
          and blues_st.supply("stanza").n == 2,
          f"{blues_st.supply('stanza')}")
    _, btext = _capture(R.print_relation_report, R.relation_report(blues_st))
    check("...and the UNSOURCED branch — a second dict read by schema name — "
          "is exercised rather than merely present",
          "[UNSOURCED] blues AAB stanza" in btext
          and "no tradition sourced:" in btext,
          "the only branch in the renderer that indexes UNSOURCED[schema]. "
          "`UNSOURCED` has exactly two members and the other, `refrain by "
          "reference`, needs `stub_resolution`, which nothing in this repo "
          "provides — so this schema on a real AAB stanza is the only route "
          "to the branch that is not an artefact.")

    # THE APPARATUS FILTER, which this reader was the last holdout of.
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as fh:
        fh.write("# (instrumental fade, 7/8)\n--- TITLE: probe\n"
                 + open(_metidja_file(), encoding="utf-8").read())
        probe = fh.name
    try:
        _, tagged = _capture(R.main, [probe])
        _, plain = _capture(R.main, [_metidja_file()])
    finally:
        os.unlink(probe)
    check("a `#` stage direction and a `--- TITLE:` note are APPARATUS here "
          "too — this reader kept only the `[` case",
          "lines 16   units 95" in tagged and "lines 16   units 95" in plain,
          "REPINNED 2026-11-24, units ~~92~~ 95: `double-eyed` is read from "
          "its parts (the owner's ruling \"lift it\"); the claim is that "
          "the two texts read alike, and they still do. "
          "`lyric_harness.py`'s relations verb was centralised onto "
          "is_apparatus_line on 2026-08-12 and this module's own main() was "
          "not, so the same file read through the two surfaces was two "
          "different texts — the stage direction tokenised, rhyme-graded and "
          "counted into the stanza frame on one of them. Spelled inline, not "
          "imported: P10's invariant is that relations.py imports nothing "
          "from lyric_harness, and readability.py / grid.py carry their own "
          "copy for the same reason. BLANK lines still go through, which is "
          "why load_lyric_lines would be wrong here even if it were "
          "importable — relations.py derives the stanza frame from them.")


def test_caesura_layer_reconciled():
    """X3. Doctrine 56, and the 10.6 that `search_caesura` claimed as its own.

    `quality/RHYME_COVERAGE.md` §11 holds `search_caesura` up as the REFERENCE
    IMPLEMENTATION other languages should copy, and its docstring quoted
    "k averaged 10.6 hypotheses per line". Nothing had ever called it. Run on
    the very edition METHOD doctrine 56 measures 10.6 against, it returns
    4.02 — the 10.6 belongs to a DIFFERENT search in a different module, and
    the difference is the three-part `sain` placements.
    """
    print("\nX3. the caesura search: three k's, three denominators, one "
          "published number")
    from quality.phonology import get as _get
    cym = _get("cym")
    raw, alun = _cym_stream("cym_alun_strict.txt")
    res = R.search_caesura(alun)
    ks = [len(alun.frames.caesura[li]) for li in sorted(alun.frames.caesura)]
    two_and_three = sum(k + k * (k - 1) / 2 for k in ks) / len(ks)
    tried = [cym.cynghanedd_scan(l)["positions_tried"]
             for l in raw if l.strip()]
    scan_mean = sum(tried) / sum(1 for t in tried if t)

    check("search_caesura() RUNS on the staged Welsh strict-metre edition, "
          "and its own k is 4.02 per line — NOT the 10.6 it used to quote",
          res["lines"] == 1558 and round(res["mean_k"], 2) == 4.02,
          f"corpus/cym_alun_strict.txt: mean_k {res['mean_k']:.4f} over "
          f"{res['lines']} lines. k is the count of word-initial units after "
          f"the first, i.e. the TWO-part cuts, because half_line_a / "
          f"half_line_b is the only caesura locus in this registry.")
    check("...and the 10.6 REPRODUCES, from cym.cynghanedd_scan()'s "
          "positions_tried — a different module and a wider search",
          round(scan_mean, 1) == 10.6,
          f"{scan_mean:.4f} over the same 1,558 lines. "
          f"`python3 quality/cynghanedd_rate.py corpus/cym_alun_strict.txt 1` "
          f"prints `mean placements tried = 10.6` beside `868/1558 = 55.7%` "
          f"(~~890/1558 = 57.1%~~ until 7d1ded93; repinned 2026-09-23 -- "
          f"`tried` did not move), which is METHOD doctrine 56's own Alun "
          f"figure.")
    check("...and the gap is exactly the THREE-part sain cuts: mean of "
          "k + C(k,2) lands on the scanner's number",
          round(two_and_three, 1) == 10.7
          and abs(two_and_three - scan_mean) < 0.1,
          f"k+C(k,2) = {two_and_three:.4f} against the scanner's "
          f"{scan_mean:.4f}; the residue is the two modules' tokenisers "
          f"(relations.tokenise against cym.WORD_RE/normalise). So a null "
          f"built on THIS k under-corrects a three-part rule by ~2.6x, which "
          f"is doctrine 56's own failure mode one level in.")

    # THE THIRD k, and the reason no printed number has ever contained it.
    _, twm = _cym_stream("cym_twm_or_nant_cywydd.txt")
    caesura_schemas = [n for n, s in R.REGISTRY.items()
                       if "caesura" in s.capabilities()]
    before = {n: R.search_burden(R.REGISTRY[n], twm)["members"]
              for n in caesura_schemas}
    refused = {n: isinstance(R.realise(R.REGISTRY[n], twm), R.Refusal)
               for n in caesura_schemas}
    check("with no caesura declared all four caesura schemas REFUSE and "
          "their search burden is literally zero members",
          len(caesura_schemas) == 4 and all(refused.values())
          and set(before.values()) == {0},
          f"{sorted(caesura_schemas)} — so the mean_k the `relations` verb "
          f"prints live has never contained one caesura hypothesis on any "
          f"input, because nothing in this repository calls search_caesura "
          f"and the schemas that would carry it refuse first.")
    twm_res = R.search_caesura(twm)
    burden = R.search_burden(R.REGISTRY["cynghanedd draws"], twm)
    tks = [len(twm.frames.caesura[li]) for li in sorted(twm.frames.caesura)]
    check("declaring the search moves them from REFUSED to firing, and the "
          "caesura's k enters search_burden() for the first time",
          not isinstance(R.realise(R.REGISTRY["cynghanedd draws"], twm),
                         R.Refusal)
          and burden["members"] == 1280 and burden["searched"] == 1278
          and burden["max_k"] == 15,
          f"corpus/cym_twm_or_nant_cywydd.txt: REFUSED 26 -> 22, fired "
          f"41 -> 44, decided-true 13,715 -> 13,773. `cynghanedd draws` "
          f"returns 50 true instances where it returned a refusal.")
    check("...and search_burden()'s mean_k is a THIRD statistic — size-biased "
          "over member spans, not per line",
          round(twm_res["mean_k"], 2) == 4.10
          and round(burden["mean_k"], 2) == 4.99
          and burden["members"] == 2 * sum(tks)
          and abs(burden["mean_k"]
                  - sum(k * k for k in tks) / sum(tks)) < 1e-9,
          f"per line {twm_res['mean_k']:.4f}; per member span "
          f"{burden['mean_k']:.4f}. Each line contributes 2k spans (one per "
          f"half), so the span mean is sum(k^2)/sum(k) and a long line counts "
          f"more than once. Two denominators, never a ratio (doctrine 79/91) "
          f"— and neither of them is the 10.6.")


def test_printed_caesura_reads_none_of_welsh():
    """X4. Doctrine 55 names THREE printed caesura marks and this function's
    default carries two — measured, so the omission is not implicit.

    The one it drops is the gwant `--`, which is the only printed caesura mark
    that occurs anywhere in this repository's staged Welsh corpora.
    """
    print("\nX4. the printed caesura: doctrine 55's third mark, and what its "
          "absence from the default costs")
    from quality.phonology import get as _get
    _cymphon = _get("cym")
    raw, alun = _cym_stream("cym_alun_strict.txt")
    R.mark_printed_caesura(alun)
    default_hits = len(alun.frames.caesura)
    alun.frames.caesura.clear()
    R.mark_printed_caesura(alun, marks=("--", "/", "|"))
    gwant_hits = len(alun.frames.caesura)
    printed = sum(1 for l in raw if "--" in l)
    check("the shipped default reads ZERO printed caesurae on the edition "
          "that prints 228 of them",
          default_hits == 0 and printed == 228,
          "corpus/cym_alun_strict.txt, e.g. `Ust! y ffrwd,--pa sibrwd sydd?`. "
          "The default is `('/', '|')` and the gwant is neither.")
    check("...and declaring the gwant reads 100 of them",
          gwant_hits == 100,
          f"{gwant_hits} of {printed}: the other {printed - gwant_hits} print "
          f"the gwant line-final, where no unit follows it — the same "
          f"trailing-dash case cym._marked_parts drops rather than reporting "
          f"the whole line unreadable.")
    check("`marks` can hold a multi-character mark at all — a bare string is "
          "still iterated per character, which is what '/|' meant",
          bool(_cymphon.caesura_re(("--", "/", "|")).match("--"))
          and bool(_cymphon.caesura_re(("--", "/", "|")).match("/"))
          and not _cymphon.caesura_re(("--", "/", "|")).match("-"),
          "cym.caesura_re builds the split pattern for any DECLARED mark set "
          "(M-7): `--` means a RUN of dashes and never a single hyphen. A "
          "caller spelling the gwant into the old string default got `-`, "
          "which fires on every hyphenated compound in a language that JOINS "
          "on the hyphen (doctrine 65) — so the mark was not merely absent "
          "from the default, it was inexpressible through the documented "
          "type.")
    check("and since M-7 the TWO defaults are the SAME two marks — cym's own "
          "`caesura='marked'` reads the dash only when an edition declares "
          "it, the rule this function has carried since 2026-08-13",
          _cymphon.CAESURA_MARKS == R.mark_printed_caesura.__defaults__[0]
          == ("/", "|"),
          f"cym.CAESURA_MARKS = {_cymphon.CAESURA_MARKS!r}; the dash was "
          f"promoted to gwant on ONE edition's evidence, and across five "
          f"further Welsh files it is punctuation 72 of 72 times "
          f"(MISSING.md M-7).")
    check("the default stays TWO marks on purpose: an English em-dash is "
          "punctuation, and punctuation is not metre",
          R.mark_printed_caesura.__defaults__[0] == ("/", "|"),
          "doctrine 55's own case was a printed COMMA selecting which rule "
          "each of 1,558 lines was tested against. Adding `--` to the default "
          "would move that defect one glyph over for every non-Welsh stream; "
          "the mark inventory is a DECLARATION (doctrine 1) and the caller "
          "makes it.")


def _first_word_leonine(line, lex):
    """True when the line's FIRST word is a leonine partner of its last by
    the dictionary: the two are spelled differently, the first word's rhyme
    key (`CL.end_key`, the phones from the last primary-stressed vowel on)
    is the line's, and both words are SURE -- one dictionary reading
    (`DB.one_reading`), one reading in the reader's lexicon, accent
    alternates included (`Lexicon.pronunciation_variants`), and on neither
    of the function-word lists the English phonology demotes from stress
    (`lyric_harness.WEAK_ALWAYS_V2`, `WEAK_NONFINAL_V2`). Read from the
    dictionary and the reader's word lists, never from a schema."""
    weak = lh.WEAK_ALWAYS_V2 | lh.WEAK_NONFINAL_V2

    def sure(word):
        return (DB.one_reading(word) and word not in weak
                and len(lex.pronunciation_variants(word)) == 1)
    ws = CL.words_of(line)
    key = CL.end_key(line, "rhyme")
    return (len(ws) >= 2 and key is not None and ws[0] != ws[-1]
            and CL.end_key(ws[0], "rhyme") == key
            and sure(ws[-1]) and sure(ws[0]))


def test_a_leonine_member_on_the_first_word_is_a_sub_span():
    """X4b. `Placement('at_caesura')` decides a WHOLE half from the schema's
    span rule, not from where the member sits (owner: "Fix both",
    2026-12-11).

    The one-cut rule (2026-09-25) read "both members span a whole half" off
    POSITION -- A at the line head, B at the line end -- so leonine rhyme,
    whose members are its halves' last stressed words (`to_word_end`, a
    SUB-span), had a first-word member refused unless its partner opened
    the second half. Measured 2026-12-11 over the English sung collection
    (272,640 distinct lines, one-line streams under the searched caesura):
    835 lines went from no leonine witness to one under the fix and none
    the other way; cynghanedd groes and draws, the two schemas whose members
    ARE whole halves (`HALF_A`/`HALF_B`), changed no instance on any line.

    THE POPULATION, WHOLE: every plain readable keyed sung line of the
    collection (`CL.filter_from`) whose first word is a leonine partner of
    its last by the dictionary (`_first_word_leonine`). Each is read as a
    one-line stream under the searched caesura, and the pair (first word,
    last word) must stand as a TRUE leonine instance. Some of those pairs
    were never refused (a first word stressed after its first syllable does
    not start at the line head), so the check also counts the confirmed
    pairs the positional reading (`holds` asked with no span rules)
    refuses, and fails if there are none: a population the old rule passed
    whole would not test the fix."""
    print("\nX4b. a leonine member on the first word is a sub-span, not a "
          "whole half")
    from quality.phonology import get as _get
    phon = _get("eng")
    lex = _lex()
    plain = CL.filter_from(plain=True, is_readable=True, keyed=True)
    pop = {name: lines for name, lines in CL.pool(lambda line: (
        plain(line) and _first_word_leonine(line, lex))).items()}
    lines = sorted({line for kept in pop.values() for line in kept})
    leo = R.REGISTRY["leonine rhyme"]
    at = next(p for p in leo.placement if p.kind == "at_caesura")
    confirmed, missed, positional_refused = 0, [], 0
    for line in lines:
        st = R.build_stream([line], phon, declaration={"language": "eng"})
        R.search_caesura(st)
        res = R.realise(leo, st, keep="all")
        U = st.units
        last = U[st.lines[0][-1]].token if st.lines and st.lines[0] else None
        hit = None if isinstance(res, R.Refusal) else next((
            i for i in res if i.verdict is True
            and {U[k].token for k in i.a.idx} == {0}
            and {U[k].token for k in i.b.idx} == {last}), None)
        if hit is None:
            missed.append(line)
            continue
        confirmed += 1
        if at.holds(hit.a, hit.b, st) is False:
            positional_refused += 1
    print(f"        population: {len(lines)} lines from {len(pop)} files "
          f"(the whole collection, no draw); confirmed {confirmed}; the "
          f"positional reading refuses {positional_refused} of the "
          f"confirmed pairs")
    check("the population is not empty, and the positional reading refuses "
          "some of its pairs",
          bool(lines) and positional_refused > 0,
          f"{len(lines)} lines, {positional_refused} positionally refused")
    check("every sung line whose first word is a leonine partner of its last "
          "by the dictionary holds that pair as a TRUE leonine instance",
          bool(lines) and not missed,
          f"{confirmed} of {len(lines)} confirmed; unconfirmed "
          f"{len(missed)}: {missed[:5]}")


def test_whole_halves_still_meet_at_one_cut():
    """X4c. The control for X4b: the schemas whose members ARE whole halves
    (`HALF_A`/`HALF_B`: cynghanedd groes and draws) keep the one-cut rule
    exactly (2026-12-11).

    Over every Welsh sung line of the collection (`CL.pool(language="cym")`,
    one stream per file under the searched caesura), each candidate pair a
    whole-half schema enumerates on a line is asked `at_caesura` twice: with
    the schema's span rules (what `evaluate` asks) and with none (the
    positional reading the rule had before). The answers must agree on every
    pair, and the pairs the one-cut rule excludes -- some cut lies between
    the halves, yet B does not open where A ends, counted off the caesura
    frame and not through `holds` -- must exist, or the agreement says
    nothing. Every instance realised must partition its line.
    """
    print("\nX4c. whole halves still meet at one cut")
    from quality.phonology import get as _get
    phon = _get("cym")
    half = ("half_line_a", "half_line_b")
    at_schemas = sorted(n for n, s in R.REGISTRY.items()
                        if any(p.kind == "at_caesura"
                               for p in (s.placement or ())))
    whole = [n for n in at_schemas
             if R.REGISTRY[n].spans == (R.HALF_A, R.HALF_B)]
    check("the at_caesura schemas are leonine rhyme and the two whole-half "
          "schemas, cynghanedd groes and draws",
          at_schemas == ["cynghanedd draws", "cynghanedd groes",
                         "leonine rhyme"]
          and whole == ["cynghanedd draws", "cynghanedd groes"]
          and all(r.locus in half for n in at_schemas
                  for r in R.REGISTRY[n].spans),
          f"at_caesura: {at_schemas}; whole halves: {whole}")
    files = CL.pool(language="cym")
    n_lines, pairs, disagree, excluded, insts, broken = 0, 0, [], 0, 0, []
    for name, lines in sorted(files.items()):
        st = R.build_stream(list(lines), phon, declaration={"language": "cym"})
        R.search_caesura(st)
        U = st.units
        n_lines += len(lines)
        for n in whole:
            sch = R.REGISTRY[n]
            at = next(p for p in sch.placement if p.kind == "at_caesura")
            by_line = [{}, {}]
            for side, rule in enumerate(sch.spans):
                for sp in R.enumerate_spans(rule, st):
                    by_line[side].setdefault(U[sp.head()].line, {})[sp.idx] = sp
            for li, aa in by_line[0].items():
                for a in aa.values():
                    for b in by_line[1].get(li, {}).values():
                        pairs += 1
                        v_rule = at.holds(a, b, st, sch.spans)
                        v_pos = at.holds(a, b, st)
                        if v_rule != v_pos:
                            disagree.append((n, name, li, v_rule, v_pos))
                        cuts = st.frames.caesura.get(li, ())
                        cuts = cuts if isinstance(cuts, tuple) else (cuts,)
                        if v_pos is False and any(
                                a.tail() < x <= b.head() for x in cuts):
                            excluded += 1
            res = R.realise(sch, st, keep="all")
            if isinstance(res, R.Refusal):
                broken.append((n, name, "refused", res.capability))
                continue
            for i in res:
                insts += 1
                line = st.lines[U[i.a.head()].line]
                if not (i.a.head() == line[0] and i.b.tail() == line[-1]
                        and i.b.head() == i.a.tail() + 1):
                    broken.append((n, name, U[i.a.head()].line))
    print(f"        population: {n_lines} Welsh sung lines in {len(files)} "
          f"files; {pairs} candidate pairs asked; {excluded} excluded by the "
          f"one-cut rule; {insts} instances realised")
    check("the population is not empty and the one-cut rule excludes pairs "
          "on it",
          n_lines > 0 and pairs > 0 and excluded > 0 and insts > 0,
          f"{n_lines} lines, {pairs} pairs, {excluded} excluded, "
          f"{insts} instances")
    check("a whole-half schema's at_caesura answer with its span rules is "
          "the positional answer on every candidate pair",
          pairs > 0 and not disagree,
          f"{len(disagree)} of {pairs} disagree: {disagree[:5]}")
    check("every whole-half instance partitions its line at one cut",
          insts > 0 and not broken, f"{len(broken)} broken: {broken[:5]}")


def _prominence_class(unit):
    """-> the reading of one unit's prominence, as the ORACLE for
    `Span.anchor_basis`: "stressed" (definitely 1), "stand_in" (definitely
    0) or "either" (uncertain, 1 among its readings); anything else is named
    as it is. Read off the unit, never off `_anchor_pos`."""
    p = unit.syl.prominence
    alts = R._alts(p)
    if alts == {1}:
        return "stressed"
    if alts == {0}:
        return "stand_in"
    if 1 in alts and 0 in alts:
        return "either"
    return f"other:{p!r}"


def test_a_leonine_member_names_what_its_anchor_stood_on():
    """X4d. `Span.anchor_basis` labels every leonine member by the reading
    itself (owner ruling 2026-12-11: count every match and label the kinds
    separately): "stressed", "stand_in" (the half holds no stressed
    syllable, so `_anchor_pos` fell back to its first) or "either" (that
    fallback over an uncertain prominence), on member A and member B alike.

    THE ORACLE is the anchor unit's own prominence
    (`stream.units[span.idx[span.anchor_pos]]`), read here and never
    through `_anchor_pos`, which sets the field. Measured 2026-12-11 the two
    agree on every leonine instance and the definitely-0 anchors all sit at
    a half's head with no syllable there even possibly stressed, so the
    unit's prominence IS the fallback decision.

    THE POPULATION, WHOLE: every distinct English sung line (`CL.pool()`)
    and every distinct Welsh one (`CL.pool(language="cym")` with the two
    staged editions X3 reads), 200 lines to a stream, under the searched
    caesura, every instance `keep="all"` -- not only the true ones. Fails on
    an empty population, on any member whose field is not its oracle, and
    unless each of the three labels occurs somewhere: today the English
    reading stresses a line-initial "I" (AY1) and gives true instances no
    stand-in, and Welsh true instances no "either", so the check is across
    both languages and all verdicts.

    THE LABEL IS PRINTED WHERE THE INSTANCE DETAIL IS: each member of a
    census record (`schema_instance_evidence.from_stream`, the grade's and
    the Library's `_span` detail) carries `anchor_basis`, and it must equal
    the same oracle read off the record's own anchor unit
    (`unit_ids[anchor_position]`). Asked of every Welsh stream and the first
    twenty English ones (4,000 lines). The grade's own census declares no
    caesura, so leonine refuses there today and prints no label."""
    print("\nX4d. a leonine member names what its anchor stood on")
    from collections import Counter
    from quality.phonology import get as _get
    from quality import schema_instance_evidence as SIE
    leo = R.REGISTRY["leonine rhyme"]
    cym = sorted({line for kept in CL.pool(language="cym").values()
                  for line in kept}
                 | {line for name in ("cym_alun_strict.txt",
                                      "cym_twm_or_nant_cywydd.txt")
                    for line in CL.sung_lines(open(
                        os.path.join(HERE, "..", "corpus", name),
                        encoding="utf-8").read())})
    eng = sorted({line for kept in CL.pool().values() for line in kept})
    seen, mismatched = set(), []
    printed, misprinted = Counter(), []
    for lang, lines in (("eng", eng), ("cym", cym)):
        phon = _get(lang)
        every, true = Counter(), Counter()
        n_inst = n_true = 0
        for k in range(0, len(lines), 200):
            st = R.build_stream(lines[k:k + 200], phon, stanzas=False,
                                declaration={"language": lang})
            R.search_caesura(st)
            res = R.realise(leo, st, keep="all")
            if isinstance(res, R.Refusal):
                continue
            if lang == "cym" or k < 200 * 20:
                rep = SIE.from_stream(st, phon, declarations={},
                                      provenance={}, schemas=[leo.name],
                                      max_records=10 ** 6,
                                      max_bytes=10 ** 9)
                for rec in rep["records"]:
                    for side in ("a", "b"):
                        m = rec[side]
                        unit = st.units[int(m["unit_ids"][
                            m["anchor_position"]].split(":")[1])]
                        got = m.get("anchor_basis", "MISSING")
                        printed[(lang, got)] += 1
                        if got != _prominence_class(unit):
                            misprinted.append((lang, side, got,
                                               _prominence_class(unit)))
            for inst in res:
                n_inst += 1
                n_true += inst.verdict is True
                for side, m in (("A", inst.a), ("B", inst.b)):
                    want = _prominence_class(st.units[m.idx[m.anchor_pos]])
                    if m.anchor_basis != want:
                        mismatched.append((lang, side, inst.describe(st),
                                           m.anchor_basis, want))
                    every[(side, m.anchor_basis)] += 1
                    if inst.verdict is True:
                        true[(side, m.anchor_basis)] += 1
                    seen.add(m.anchor_basis)
        print(f"        {lang}: {len(lines)} lines; {n_inst} leonine "
              f"instances, {n_true} true")
        for side in ("A", "B"):
            print(f"          member {side}, all: "
                  + ", ".join(f"{b} {every[(side, b)]}"
                              for b in ("stressed", "stand_in", "either"))
                  + "; true: "
                  + ", ".join(f"{b} {true[(side, b)]}"
                              for b in ("stressed", "stand_in", "either")))
        check(f"the {lang} population is not empty and holds leonine "
              f"instances", bool(lines) and n_inst > 0,
              f"{len(lines)} lines, {n_inst} instances")
    check("every leonine member's anchor_basis is its anchor unit's reading "
          "(stressed / stand_in / either), on A and B",
          not mismatched,
          f"{len(mismatched)} mismatched: {mismatched[:5]}")
    check("all three labels occur across the two populations",
          {"stressed", "stand_in", "either"} <= seen, f"seen {sorted(map(str, seen))}")
    print(f"        census records' members printed: {dict(printed)}")
    check("every census record prints each member's anchor_basis, and it is "
          "the reading of the record's own anchor unit",
          sum(printed.values()) > 0 and not misprinted
          and {"stressed", "stand_in", "either"}
          <= {b for (_, b) in printed},
          f"{sum(printed.values())} printed, {len(misprinted)} wrong: "
          f"{misprinted[:5]}")


def test_refrain_tail_documented_call_was_impossible():
    """X5. `mark_refrain_tail`'s own docstring named a call that returns None
    on every ghazal in the corpus, silently, and nothing had ever run it.

    `lines=` is a set of LINE INDICES; `fas.ghazal_rhyme_lines(hemistichs)`
    returns hemistich TEXTS. Strings tested against integer indices match
    nothing, `refrain_source` is set to 'computed' regardless, and the two
    refrain schemas go from REFUSED to a measured ZERO — doctrine 20's
    collapse produced by an argument type.
    """
    print("\nX5. the refrain tail: the documented call could not work, and "
          "failed without an error")
    import json
    from quality.phonology import get as _get
    from quality.phonology import fas as fas_mod
    fas = _get("fas")
    data = json.load(open(os.path.join(HERE, "..", "corpus",
                                       "fas_hafez.json"), encoding="utf-8"))
    poem = data[0]["poem"]
    texts = fas_mod.ghazal_rhyme_lines(poem)
    check("fas.ghazal_rhyme_lines() returns hemistich TEXTS, and "
          "mark_refrain_tail wants indices — the mismatch is a fact about "
          "the two signatures",
          all(isinstance(x, str) for x in texts) and len(texts) == 8,
          "`[h[0]] + h[1::2]` over 14 hemistichs. Both are correct on their "
          "own; the docstring joining them was not.")
    st = R.build_stream(poem, fas, declaration={"language": "fas"})
    try:
        R.mark_refrain_tail(st, lines=texts)
        raised = ""
    except R.NoReferent as exc:
        raised = str(exc)
    check("passing it REFUSES by name now, where it used to return None on "
          "495 of 495 ghazals with no error",
          "LINE INDICES" in raised and "ghazal_rhyme_lines" in raised,
          raised or "NOTHING RAISED — the silent path is back")

    idx = [0] + list(range(1, len(poem), 2))
    st2 = R.build_stream(poem, fas, declaration={"language": "fas"})
    before = {n: isinstance(R.realise(R.REGISTRY[n], st2), R.Refusal)
              for n in R.REGISTRY if "refrain_tail" in
              R.REGISTRY[n].capabilities()}
    got = R.mark_refrain_tail(st2, lines=idx)
    radif = R.realise(R.REGISTRY["epistrophe / radif"], st2)
    check("...and with the INDICES it finds Hafez's radif, which is what the "
          "function is for",
          got is not None and got["depth"] == 1 and got["run"] == ("ها",)
          and len(got["lines"]) == 6,
          f"{got and got['run']} over {got and len(got['lines'])} "
          f"rhyme-bearing hemistichs of ghazal 1. MEASURED over the whole "
          f"corpus: it fires on 66 of the 495 ghazals in "
          f"corpus/fas_hafez.json (ghazal 2 `کجا`, ghazals 3 and 4 `را`) and "
          f"on 0 of 495 through the call the docstring named.")
    check("...and the two schemas that ride refrain_tail move from REFUSED "
          "to instances, not from REFUSED to a measured zero",
          set(before.values()) == {True}
          and sum(1 for i in radif if i.verdict is True) == 15,
          f"before: {sorted(before)} all REFUSED. after: `epistrophe / "
          f"radif` {sum(1 for i in radif if i.verdict is True)} true "
          f"instances. Through the documented call both schemas ran and "
          f"reported 0 — a refusal turned into a null by a type error nobody "
          f"could see (doctrine 20).")


# ---------------------------------------------------------------------------
# X6. THE VACUOUS FRAME. A source is not a population, and a declared-empty
#     frame is a third state.
# ---------------------------------------------------------------------------

#: The staged English item the defect was measured on. 24 lines, 204 units,
#: and the split ~~30 FIRED / 26 REFUSED / 21 RAN AND FOUND NOTHING~~
#: **31 / 26 / 20** before either frame-supplier is called — REPINNED
#: 2026-08-27 (doctrine 17, the superseded figures kept visible): the M-148
#: P1 repair made `_seq` read the post-vocalic CLUSTER for the skothending
#: schema's vowel-anchored sequence, and that one schema crossed from
#: RAN-AND-FOUND-NOTHING to FIRED on this item (12 true instances,
#: oppression~constellation the first — shared post-stress SH, EH/EY nuclei
#: differing). One schema moved and it is the repaired one; the REFUSED
#: count is untouched, which is this section's own subject.
VACUITY_ITEM = "song/eng_american_dan_e_townsend.txt"

#: The six schemas that rode the two shipped frame-suppliers into a silent
#: zero. Four want `caesura`, two want `refrain_tail`.
VACUOUS_SIX = ("cynghanedd groes", "cynghanedd draws",
               "cynghanedd groes o gyswllt", "leonine rhyme",
               "epistrophe / radif", "qafiya (before the radif)")


def _eng_corpus_stream(name):
    """-> (raw lines, Stream) for one staged English item through the fixture.

    Apparatus is dropped the same way `relations.main` drops it, and blank
    lines are KEPT because the stanza frame is derived from them.
    """
    raw = [l.rstrip() for l in
           open(os.path.join(HERE, "..", "corpus", name),
                encoding="utf-8").read().splitlines()
           if not l.strip().startswith(("[", "---", "#"))]
    # M-39, as above.
    return raw, R.build_stream(raw, ENG, declaration={"language": "eng"})


def _split(st):
    """(fired, refused, ran-and-found-nothing) over all ~~77~~ 78
    (`len(R.REGISTRY)`), doctrine 79."""
    f = r = n = 0
    for s in R.REGISTRY.values():
        out = R.realise(s, st, keep="all")
        if isinstance(out, R.Refusal):
            r += 1
        elif any(i.verdict is True for i in out):
            f += 1
        else:
            n += 1
    return f, r, n


class _PreFixGate:
    """The gate as it stood before 2026-08-22: `provides` reads the SOURCE.

    The mutant this section fails against. It restores exactly one sentence —
    a declared source is a supplied capability — and nothing else, so a check
    that survives it was never testing the fix.
    """

    def __enter__(self):
        self.orig = R.Stream.supply

        def supply(self, cap):
            got = self.orig_supply(cap)
            if got.state == "empty":
                return R.Supply(cap, "present", got.n, got.source,
                                "PRE-FIX: source declared, population unread")
            return got
        R.Stream.orig_supply = self.orig
        R.Stream.supply = supply
        return self

    def __exit__(self, *exc):
        R.Stream.supply = self.orig
        del R.Stream.orig_supply
        return False


def test_vacuous_frame_is_not_a_null():
    """X6. `mark_printed_caesura` on English declares a source and marks
    NOTHING, and six schemas went from REFUSED to a measured zero.

    Doctrine 20: an instrument that has not fired is not an instrument that
    fired and found nothing — and a DECLARED-BUT-EMPTY frame is a third thing
    that had no name. Every span rule reading such a frame enumerates zero
    loci, so the zero was inconclusive BY CONSTRUCTION.

    TEN CHECKS. Four fail under `_PreFixGate` (the three states collapse, the
    six stop refusing, the report's fourth count goes to 0, and the split
    moves). The other six are controls that must pass on BOTH trees: the
    never-looked state, the two positive cases, the Refusal contract, and the
    partition arithmetic.
    """
    print("\nX6. the vacuous frame — a declared source is not a population "
          "(doctrine 20)")
    raw, st = _eng_corpus_stream(VACUITY_ITEM)
    before = _split(st)
    # REPINNED 2026-09-22 (28, 30, 20) -> (31, 27, 20), measured on both
    # trees: the three sain figures stopped refusing as unsupported shapes
    # and JUDGE — and fire on this text — while the 平仄 template moved from
    # the unsupported-shape refusal to a capability refusal.
    # REPINNED 2026-09-25 (31, 27, 20) -> (30, 27, 21), measured on both
    # trees: cynghanedd sain drosgl stopped firing: since 2026-09-25 it is sain's three-node figure with the answering edge relocated to a non-initial stressed syllable, where it was the bare onset edge that any two words of an English line could satisfy.
    # REPINNED 2026-10-30 (30, 27, 21) -> (30, 27, 23), `MISSING.md` M-323:
    # `internal assonance` and `internal consonance` are declared and fire.
    # REPINNED 2026-10-31 (M-311 F1) (30, 27, 23) -> (29, 28, 23): mosaic
    # rhyme refuses on this fixture for the `reduced_vowel` quotient it does
    # not declare (FIRED -> REFUSED, a capability refusal).
    # REPINNED 2026-11-20 (owner's ruling: a word may rhyme with itself)
    # (29, 28, 23) -> (30, 28, 22): rime riche no longer requires different
    # words and fires on this fixture's repeated words (FOUND NOTHING ->
    # FIRED); measured against main, it is the only schema that moved.
    # REPINNED 2026-11-22 (owner's ruling: the declared trite pairs come out, and `trite rhyme` with them)
    # (30, 28, 22) -> (30, 27, 22): it refused on this fixture for the
    # `trite` quotient (REFUSED, a capability refusal), and nothing else
    # moved.
    check("the staged item reproduces the measured split (30, 27, 22)",
          before == (30, 27, 22),
          f"{before} on corpus/{VACUITY_ITEM}: {len(raw)} raw lines, "
          f"{len(st.units)} units. PREMISE — it must hold on both trees.")

    # -- STATE 1. NEVER LOOKED.
    s1 = st.supply("caesura")
    r1 = R.realise(R.REGISTRY["cynghanedd groes"], st)
    check("STATE 1 never looked: supply is `absent` with source 'none', and "
          "the refusal's kind is 'capability'",
          s1.state == "absent" and s1.source == "none" and s1.n == 0
          and isinstance(r1, R.Refusal) and r1.kind == "capability"
          and r1.vacuous == () and r1.missing == ("caesura",),
          f"{s1} — the remedy here IS to declare a source.")

    # -- STATE 2. LOOKED, AND THE FRAME IS EMPTY.
    cae = R.mark_printed_caesura(st)
    ref = R.mark_refrain_tail(st)
    check("both shipped frame-suppliers RUN on this text and mark NOTHING, "
          "and both now say so in their return",
          cae["found"] == 0 and ref["found"] == 0
          and st.frames.caesura_source == "printed"
          and st.frames.refrain_source == "computed",
          f"caesura {cae}; refrain {ref}. MISSING M-28 is why: English "
          f"prints no caesura, and the 1,628 lines carrying an internal run "
          f"of 2+ spaces are line-number columns and speaker gaps. The "
          f"SOURCE is still declared on purpose — deleting it would make "
          f"'the instrument ran and found none' read as 'nobody looked'.")
    s2 = st.supply("caesura")
    s2r = st.supply("refrain_tail")
    check("STATE 2 looked-and-empty: supply is `empty`, n=0, and the SOURCE "
          "survives — so state 2 is distinguishable from state 1",
          s2.state == "empty" and s2.n == 0 and s2.source == "printed"
          and s2r.state == "empty" and s2r.source == "computed"
          and s1.state != s2.state and s1.source != s2.source,
          f"{s2} / {s2r}")
    outs = {n: R.realise(R.REGISTRY[n], st, keep="all") for n in VACUOUS_SIX}
    _shown = str({n: (o.kind, o.vacuous) if isinstance(o, R.Refusal)
                  else "RAN — %d instances" % len(o)
                  for n, o in outs.items()})
    check("...and all SIX schemas REFUSE with kind 'vacuous_frame', naming "
          "the empty frame on `.vacuous` — not an empty list",
          all(isinstance(o, R.Refusal) and o.kind == "vacuous_frame"
              and o.vacuous == o.missing for o in outs.values())
          and {o.vacuous[0] for o in outs.values()}
          == {"caesura", "refrain_tail"},
          _shown)
    after = _split(st)
    # 2026-10-30 (M-323): ~~30/27/21~~ ~~30/21/27~~, two fired schemas more.
    # REPINNED 2026-11-20: ~~29/28/23~~ ~~29/22/29~~, rime riche fires.
    # REPINNED 2026-11-22: ~~30/28/22~~ ~~30/22/28~~, `trite rhyme` left.
    check("...so calling both markers moves NOTHING: the split is still "
          "30/27/22, where it used to become 30/21/28",
          after == before == (30, 27, 22),
          f"before {before} after {after}. Six schemas crossing from REFUSED "
          f"to RAN AND FOUND NOTHING is the collapse; the counts are the "
          f"cheapest place to see it.")

    # -- THE REPORT CARRIES THE FOURTH COUNT.
    rep = R.relation_report(st)
    check("relation_report separates the two refusals and the partition "
          "still closes",
          # 2026-10-31 (M-311 F1): capability ~~21~~ 22, refused ~~27~~ 28 --
          # mosaic rhyme's `quotient:reduced_vowel`, not declared here.
          # 2026-11-22: capability ~~22~~ 21, refused ~~28~~ 27 -- `trite
          # rhyme`'s `quotient:trite` refusal left with it (owner's ruling).
          rep["refused_vacuous"] == 6 and rep["refused_capability"] == 21
          and rep["refused_other"] == 0
          and rep["refused"] == 27
          and (rep["refused"] + rep["ran_found_nothing"]
               # 2026-10-30 (M-323): ~~78~~ 80. 2026-11-22: ~~80~~ 79.
               + rep["ran_and_fired"]) == rep["declared"] == 79
          and {r[0] for r in rep["vacuous_refusals"]} == set(VACUOUS_SIX)
          and all(len(r) == 4 for r in rep["refusals"]),
          f"refused {rep['refused']} = capability "
          f"{rep['refused_capability']} + EMPTY FRAME "
          f"{rep['refused_vacuous']}; ran-found-nothing "
          f"{rep['ran_found_nothing']}; fired {rep['ran_and_fired']}")

    # -- STATE 3. LOOKED, THE FRAME IS POPULATED, AND A REAL FINDING SURVIVES.
    #    This is the half that proves the rule cannot swallow anything.
    # DRAWN 2026-12-10 (typed words, round 3): ~~"The queen was seen / a
    # light was green", ...~~. Two drawn rhyme pairs on different keys, each
    # pair printed as the two halves of one line around a printed caesura.
    from quality import corpus_lines as CL
    (l1, l2), (l3, l4) = _rhyme_pairs(2, "relations/x6/leonine",
                                      _drawable("2-5"))
    print(f"        drawn: {[l1, l2, l3, l4]} ({CL.said()})")
    lein = stream([f"{l1} / {l2}", f"{l3} / {l4}"])
    got = R.mark_printed_caesura(lein)
    s3 = lein.supply("caesura")
    leo = R.realise(R.REGISTRY["leonine rhyme"], lein, keep="all")
    groes_st = stream(["A cat may sit / a cot my seat",
                       "A dog will run / a dig well ran"])
    R.mark_printed_caesura(groes_st)
    groes = R.realise(R.REGISTRY["cynghanedd groes"], groes_st, keep="all")
    check("STATE 3 looked-and-populated: supply is `present` with n>0, and "
          "the caesura schemas RUN AND FIRE",
          s3.state == "present" and s3.n == 2 and got["found"] == 2
          and not isinstance(leo, R.Refusal)
          and sum(1 for i in leo if i.verdict is True) == 2
          and not isinstance(groes, R.Refusal)
          and sum(1 for i in groes if i.verdict is True) == 2,
          f"{s3}; leonine rhyme "
          f"{sum(1 for i in leo if i.verdict is True)} true, cynghanedd "
          f"groes {sum(1 for i in groes if i.verdict is True)} true on the "
          f"consonant-skeleton pair. THE RULE MAY NOT SWALLOW A FINDING: a "
          f"gate keyed on the population must open the moment the population "
          f"is non-zero.")
    from quality import corpus_lines as CL
    from quality.fixtures import drawn_blueprints as DB
    web = DB.mandate_web()
    # Four distinct rhyming words immediately precede the identical tail.
    ends = [CL.words_of(web[i])[-1] for i in (2, 4, 18, 40)]
    tail = CL.words_of(web[1])[-6:]
    rst = stream([" ".join([CL.words_of(web[3])[0], end] + tail) for end in ends])
    rgot = R.mark_refrain_tail(rst)
    epi = R.realise(R.REGISTRY["epistrophe / radif"], rst, keep="all")
    qaf = R.realise(R.REGISTRY["qafiya (before the radif)"], rst, keep="all")
    check("...and the refrain schemas do the same on a text that HAS a "
          "shared tail",
          rgot["found"] == 4 and rst.supply("refrain_tail").state == "present"
          and sum(1 for i in epi if i.verdict is True) == 6
          and sum(1 for i in qaf if i.verdict is True) == 6,
          f"{rgot}; epistrophe {sum(1 for i in epi if i.verdict is True)} "
          f"true, qafiya {sum(1 for i in qaf if i.verdict is True)} true — "
          f"the miscounted case, still counted.")

    # -- THE CONTRACTS THE FIX MAY NOT BREAK.
    raised = []
    for obj in (r1, outs["cynghanedd groes"], s1, s2, s3):
        try:
            bool(obj)
            raised.append(f"{type(obj).__name__} has a truth value")
        except TypeError:
            pass
    check("neither a Refusal nor a Supply has a truth value, and `.capability`"
          " is still `missing[0]`",
          not raised
          and all(o.capability == o.missing[0] for o in outs.values())
          and r1.capability == "caesura" and r1.complete
          and R.Refusal("x", "denominator", "d").kind == ""
          and R.Refusal("x", "denominator", "d").vacuous == (),
          f"{raised or 'both raise TypeError'}. `kind` defaults to '' — a "
          f"Refusal built outside realise() has passed through no gate here "
          f"and labelling it 'capability' would be a claim about one.")
    check("`Supply.declared` is TRUE for both looked-at states and False only "
          "for never-looked",
          s2.declared and s3.declared and not s1.declared
          and set(R.SUPPLY_STATES) == {"absent", "empty", "present"}
          and "vacuous_frame" in R.REFUSAL_KINDS,
          "'declared and not provided' is the vacuous state, in one read.")

    # -- THE MUTANT. Restore the pre-fix sentence and watch the defect return.
    with _PreFixGate():
        mut_outs = {n: R.realise(R.REGISTRY[n], st, keep="all")
                    for n in VACUOUS_SIX}
        mut_split = _split(st)
        mut_rep = R.relation_report(st)
        mut_state = st.supply("caesura").state
    check("MUTANT: with `provides` reading the SOURCE again, all six stop "
          "refusing and return an empty list, the split moves to 30/21/28 "
          "(~~30/22/28~~ before `trite rhyme` left the registry, 2026-11-22; "
          "~~29/22/29~~ before rime riche fired on this fixture under the "
          "owner's 2026-11-20 self-rhyme ruling; ~~30/21/27~~ before M-323's two schemas, 2026-10-30; ~~30/21/29~~ "
          "before mosaic rhyme refused on this fixture, 2026-10-31), "
          "and the fourth count goes to zero",
          all(not isinstance(o, R.Refusal) and len(o) == 0
              for o in mut_outs.values())
          and mut_split == (30, 21, 28) and mut_rep["refused_vacuous"] == 0
          and mut_state == "present",
          f"{mut_split} under the mutant against {after} at head; "
          f"{ {n: len(o) for n, o in mut_outs.items()} }. Six schemas, six "
          f"zeros, and nothing in the output able to say the frames were "
          f"empty — that is the state this section exists to make illegal.")
    check("...and the mutant is REVERSIBLE — head is restored, so the "
          "measurement above was not an artefact of the patch",
          st.supply("caesura").state == "empty" and _split(st) == before,
          f"{st.supply('caesura')}")


# ---------------------------------------------------------------------------
# X7. THE ORTHOGRAPHIC SURFACE — the first ALT_SURFACE a caller can build
# ---------------------------------------------------------------------------

def _eye_draft():
    """-> four drawn lines: a drawn carrier line (holding a word of two or
    more syllables) with a drawn end word put after it. Lines 1-2 end on an
    EYE pair: one-syllable words with the same spelled rime
    (`CL.spelled_end`) and different stressed vowels. Lines 3-4 end on a
    like-spelled perfect rhyme (`CL.draw_word_pairs(like_spelling=True)`),
    whose spelled rime is not the eye pair's. All of it read off the
    dictionary and the spelling. The eye pair's partner is drawn among the
    few words that spell like the first, so that draw asks for one file."""
    def one(w):
        return CL.syllables(w) == 1 and DB.one_reading(w) and w.isalpha()

    vowels = {}
    for w in {w for ws in CL._end_words().values() for w in ws}:
        if one(w):
            vowels.setdefault(CL.spelled_end(w), set()).add(
                CL.end_key(w, "assonance"))
    eye = CL.draw_words(1, "relations/x7/eye", where=lambda w: (
        one(w) and len(vowels.get(CL.spelled_end(w), ())) > 1))[0]["word"]
    eye2 = CL.draw_words(1, "relations/x7/eye-partner", where=lambda w: (
        one(w) and CL.spelled_end(w) == CL.spelled_end(eye)
        and CL.end_key(w, "assonance") != CL.end_key(eye, "assonance")),
        min_files=1)[0]["word"]
    r1, r2 = CL.draw_word_pairs(1, "relations/x7/rhyme", "rhyme", where=(
        lambda w: one(w) and CL.spelled_end(w) != CL.spelled_end(eye)),
        like_spelling=True)[0]
    keep = _drawable("2-5")
    carriers = CL.lines(4, "relations/x7/carrier", lambda l: keep(l) and any(
        CL.syllables(w) >= 2 for w in CL.words_of(l)))
    return [f"{c.rstrip(',.;:!?')} {w}"
            for c, w in zip(carriers, (eye, eye2, r1, r2))]


# DRAWN 2026-12-10 (typed words, round 3): ~~"I never learned to love", "the
# engine will not move", "the poet made a rhyme", "we never had the
# time"~~.
EYE_DRAFT = _eye_draft()


def test_orthography_surface_is_declarable():
    """X7. `eye rhyme` refused on every text under every declaration because
    nothing could build the surface it names. `declare_orthography` can.

    NINE CHECKS AND A PREMISE (2026-12-11: the feminine draw's). Three
    fail without the surface (the refusal stands, no
    instance exists, the eye pair is not found); the rest are the contract:
    the rime rule is the CALLER'S, the surface is a projection of the primary
    segmentation, an empty rime rule is a VACUOUS surface and not a null, and
    nothing about the phonemic reading moved.
    """
    print("\nX7. the orthographic surface — declared by the caller, because "
          "a rime rule is a fact about a spelling system (doctrine 45/65)")
    eye, eye2, r1, r2 = (CL.words_of(line)[-1] for line in EYE_DRAFT)
    words = sum(len(CL.words_of(line)) for line in EYE_DRAFT)
    syllables = sum(CL.syllables(line) for line in EYE_DRAFT)
    print(f"        drawn: {EYE_DRAFT} ({CL.said()})")
    st = stream(EYE_DRAFT)
    before = R.realise(R.REGISTRY["eye rhyme"], st)
    check("`eye rhyme` REFUSES on a plain English stream, naming "
          "'orthography' — the state this closes",
          isinstance(before, R.Refusal) and before.missing == ("orthography",)
          and before.kind == "capability"
          and st.supply("orthography").state == "absent",
          f"{before.capability}; MISSING E-2. PREMISE — true on both trees.")

    got = R.declare_orthography(st, lh.spelled_rime)
    sup = st.supply("orthography")
    check("...and DECLARING it supplies the capability, with a population",
          sup.state == "present" and sup.n == got["graphemes"] == words
          and got["units"] == syllables and sup.source == "declared",
          f"{got}; {sup}. {words} of {syllables} units carry a grapheme — "
          f"one per word; the others are the non-word-final syllables of "
          f"the longer words, and they read UNKNOWN rather than empty.")
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~the eye
    # pair and the like-spelled rhyme pair that end `EYE_DRAFT`'s lines,
    # drawn by `_eye_draft()`~~. EYE PAIRS: every pair of the line-final
    # words of one syllable and one reading (letters only, the vowel
    # primary-stressed) with the same spelled rime (`CL.spelled_end`) and
    # different HEARD vowels (`_heard_vowel`, by the declared
    # `HEARD_BEFORE_R`). The plain dictionary's are 850,000; the claim is
    # about rhyme words, which end lines, so the line-final words keep it.
    # Read by the heard vowel, not by `CL.end_key`'s assonance, which keeps
    # V and V+R apart where the reader merges them: 536 of `_eye_draft`'s
    # pairs (awed/bored) are one vowel to the reader, so no eye rhyme.
    # LIKE-SPELLED: every perfect-rhyme pair of the plain dictionary words of
    # one syllable and one reading (letters only) with the same spelled rime.
    # Each pair is a two-line stream, one word a line, the orthography
    # declared by `lh.spelled_rime`.
    def eye_verdict(pair):
        s = stream(list(pair))
        R.declare_orthography(s, lh.spelled_rime)
        got = R.realise(R.REGISTRY["eye rhyme"], s, keep="all")
        if isinstance(got, R.Refusal) or len(got) != 1:
            return got
        return got[0].verdict
    alpha = [w for w in _monosyllables(_end_vocabulary()) if w.isalpha()]
    eyes = _pairs_within(
        _group(alpha, CL.spelled_end),
        lambda a, b: _heard_vowel(_first(a)) != _heard_vowel(_first(b)))
    like = [(a, b) for a, b in _perfect_pairs(
        [w for w in _monosyllables(_plain_words()) if w.isalpha()])
        if CL.spelled_end(a) == CL.spelled_end(b)]
    _counted("eye pairs of one-syllable line-final words", len(eyes))
    _counted("like-spelled perfect-rhyme pairs of one-syllable plain words",
             len(like))
    bad = [(p, v) for p in eyes for v in [eye_verdict(p)] if v is not True]
    check("...and the schema RUNS and finds the eye pair: same spelled rime, "
          "different nucleus",
          bool(eyes) and not bad,
          f"{len(eyes)} pairs read; {len(bad)} fail: {bad[:4]}")
    bad = [(p, v) for p in like for v in [eye_verdict(p)] if v is not False]
    check("...and the like-spelled rhyme pair, which SHARES the sound, is "
          "correctly NOT an eye rhyme — the schema is not `perfect rhyme` "
          "wearing a surface",
          bool(like) and not bad,
          f"{len(like)} pairs read; {len(bad)} fail: {bad[:4]}: the grapheme "
          f"channel agrees on the spelled rime and the nucleus DIFFER channel "
          f"is False, which is the conjunction doing its job.")

    # THE RULE IS THE CALLER'S, AND THE ANCHOR IS TOO.
    check("this module ships NO rime rule and refuses a non-callable by "
          "name",
          not any("rime" in n.lower() for n in dir(R) if not n.startswith("_")
                  and n != "declare_orthography")
          and isinstance(_raises(R.declare_orthography, st, "ove"),
                         R.NoReferent),
          "y is a vowel letter and w is not; a final silent -e folds. Those "
          "are ENGLISH, and relations.py serves nine languages — a built-in "
          "default would be a checker silently picking a coordinate.")
    # DRAWN 2026-12-10 (typed words, round 3): ~~"a bowl of molten silver",
    # "the letters they deliver"~~. Two drawn words stressed on the syllable
    # before the last that share their bare spelled rime (`CL.spelled_end`)
    # and differ in the rime spelled from that stressed syllable. Both rimes
    # are read off the spelling here (`_rime_at`).
    def _groups(w):
        """-> the start of each vowel-letter group, a final silent e left
        out, as `lh.spelled_rime` counts them."""
        end = len(w) - 1 if len(w) > 1 and w[-1] == "e" \
            and w[-2] not in "aeiouy" else len(w)
        return [i for i in range(end)
                if w[i] in "aeiouy" and (i == 0 or w[i - 1] not in "aeiouy")]

    def _rime_at(w, k):
        return w[_groups(w)[-k]:]

    def _penult(w):
        marks = [p[-1] for p in CL.cmudict().get(w, ()) if p[-1].isdigit()]
        return (w.isalpha() and w == w.lower() and DB.one_reading(w)
                and len(marks) >= 2 and marks[-2:] == ["1", "0"]
                and len(_groups(w)) == len(marks) and w[0] != "y"
                and not w.endswith("ee"))

    # PREMISE 2026-12-11: ~~KEPT AS A DRAW ... Reported, not narrowed.~~
    # Over every plain dictionary word `_penult` admitted (49,303), 111
    # words ending -ee (alcee, attlee, ahwahnee) carry another bare grapheme
    # than `CL.spelled_end` reads, and 23 of them another anchored one than
    # `_rime_at`: `lh.spelled_rime` folds a final all-e group as a silent e
    # even when it is `ee` (committee -> `ittee`), where `CL.spelled_end` and
    # `_groups` look past only one e after a consonant (committee -> `ee`).
    # Every disagreement ends -ee and every -ee word disagrees, the same with
    # the `spelled_end` of 0462aba11 (its change reads only words whose one
    # vowel letter is a final e, none of them `_penult`'s). Two are line-final
    # (committee, levee), so the draw was seed-fragile. `_penult` now takes
    # no word ending -ee, and the check below names the premise the draw then
    # stands on: on every line-final word it keeps, the two readers of the
    # spelling agree, bare and anchored.
    finals = {w for ws in CL._end_words().values() for w in ws}
    pool = sorted(w for w in finals if _penult(w))
    _counted("line-final words stressed on the syllable before the last "
             "(no -ee end)", len(pool))
    apart = [w for w in pool
             if CL.spelled_end(w) != lh.spelled_rime(w)
             or _rime_at(w, 2) != lh.spelled_rime(w, stress_from_end=2)]
    check("PREMISE: on every word the feminine draw may take, corpus_lines "
          "and lyric_harness spell the rime alike, bare and anchored",
          bool(pool) and not apart,
          f"{len(pool)} words read; {len(apart)} apart: {apart[:6]}")
    rimes = {}
    for w in pool:
        rimes.setdefault(CL.spelled_end(w), set()).add(_rime_at(w, 2))
    f1 = CL.draw_words(1, "relations/x7/feminine", where=lambda w: (
        _penult(w) and len(rimes.get(CL.spelled_end(w), ())) > 1))[0]["word"]
    f2 = CL.draw_words(1, "relations/x7/feminine-partner", where=lambda w: (
        _penult(w) and CL.spelled_end(w) == CL.spelled_end(f1)
        and _rime_at(w, 2) != _rime_at(f1, 2)), min_files=1)[0]["word"]
    print(f"        drawn: {f1!r} / {f2!r}")
    FEM = [f1, f2]

    def _end_graphemes(rime):
        s = stream(FEM)
        R.declare_orthography(s, rime)
        alt = s.alt["orthography"]
        return tuple(alt.units[ids[-1]].syl.text
                     for ids in s.lines if ids)

    bare = _end_graphemes(lh.spelled_rime)
    anchored = _end_graphemes(
        lambda w: lh.spelled_rime(w, stress_from_end=2))
    check("...and `stress_from_end` is visibly the caller's: the SAME draft "
          "carries different graphemes on the surface under the two rules",
          bare == (CL.spelled_end(f1), CL.spelled_end(f2))
          and anchored == (_rime_at(f1, 2), _rime_at(f2, 2))
          and bare != anchored,
          f"bare {bare} vs anchored {anchored}. Bare, the two share "
          f"{bare[0]!r} and the ENTIRE unstressed -er/-ing/-ed space collapses "
          f"into one grapheme class — `spelled_rime`'s own docstring calls "
          f"that over-reach, and the anchor rule that fixes it is the "
          f"harness's (last primary stress), not this module's. Choosing "
          f"either here would be a coordinate nobody declared. Read at the "
          f"SURFACE rather than through `eye rhyme`'s verdict on purpose: "
          f"both readings verdict False on this pair because the nucleus "
          f"DIFFER channel refuses it either way, and a check that could not "
          f"see the difference would be asserting the wrong layer.")

    # A SURFACE THAT ANSWERS NOTHING IS VACUOUS, NOT NULL — X6's rule, one
    # seam over, and it is the reason this is not a bare `alt[name] = ...`.
    dead = stream(EYE_DRAFT)
    R.declare_orthography(dead, lambda w: "")
    d_sup = dead.supply("orthography")
    d_out = R.realise(R.REGISTRY["eye rhyme"], dead)
    check("a rime rule that answers nothing leaves the surface DECLARED AND "
          "EMPTY, which refuses by name rather than running over unreadable "
          "positions",
          d_sup.state == "empty" and d_sup.n == 0
          and d_sup.source == "declared"
          and isinstance(d_out, R.Refusal) and d_out.kind == "vacuous_frame"
          and d_out.vacuous == ("orthography",),
          f"{d_sup}. Defect P7 is the same shape with a real second "
          f"phonology: a surface that re-tokenises projects to None at every "
          f"position, so every read is None and the schema reports a zero.")
    alt = st.alt["orthography"]
    projected = sum(1 for u in st.units if R._project(u, alt) is not None)
    check("the surface PROJECTS the primary segmentation rather than "
          "re-reading the text, so `_project` aligns at EVERY position and "
          "the surface's own phon refuses to syllabify",
          projected == len(st.units) == syllables
          and [u.i for u in alt.units] == [u.i for u in st.units]
          and isinstance(_raises(alt.phon.syllabify, eye), R.NoReferent),
          f"{projected} of {len(st.units)} units project. A second "
          f"declaration that re-tokenised would project to None everywhere "
          f"(defect P7) and read as declared-and-empty here, which is why "
          f"the surface is built by re-labelling and not by re-reading.")
    plain = stream(EYE_DRAFT)
    check("...and declaring it moves NO phonemic count: `perfect rhyme` is "
          "byte-identical with and without the surface",
          [(i.a.idx, i.b.idx, i.verdict)
           for i in R.realise(R.REGISTRY["perfect rhyme"], st, keep="all")]
          == [(i.a.idx, i.b.idx, i.verdict)
              for i in R.realise(R.REGISTRY["perfect rhyme"], plain,
                                 keep="all")],
          "a second declaration is read only where a ChannelRule names its "
          "surface; nothing else in the registry does.")


def _raises(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except Exception as e:                                    # noqa: BLE001
        return e
    return None


# ---------------------------------------------------------------------------
# X8. `frequency` STAYS REFUSED, and the refusal is MEASURED against all
#     three shipped tables rather than argued from one.
# ---------------------------------------------------------------------------


def test_frequency_refusal_is_measured_against_the_shipped_tables():
    """X8. The two sources a reader reaches for next are doctrine 92's two
    HALVES, and they disagree.

    `quality/frequency.py` already declares `eng-verse` to have NO INDEPENDENT
    SOURCE — the cell needs the right POSITION, the right MEDIUM and the
    right PERIOD, and nothing here has all three. This measures that on the two
    tables the repo does hold, so the UNPROVIDABLE entry is a test and not a
    paragraph (doctrine 48).

    SIX CHECKS. Four fail if the entry is deleted or `frequency` is wired; two
    are the arithmetic of the two tables and hold regardless.
    """
    print("\nX8. `frequency`: the two shipped tables are doctrine 92's two "
          "halves, and they order the cliche vocabulary differently")
    import collections
    st = stream(_quatrain())
    # READS THE RETIRED TABLE SINCE 2026-08-23, and the move is the point of
    # the repin rather than an accident of it. `trite rhyme` stopped
    # REQUIRING `frequency` -- it gated on a bare `requires=` it read on no
    # channel, and now carries `ClassEqual(resource="trite")` -- so the entry
    # left `UNPROVIDABLE`, where `check_unprovidable` correctly reports an
    # entry that outlived its schema. NOTHING BELOW CHANGES: the four checks
    # that fail if the argument is weakened, and the two that are the
    # arithmetic of the two tables, all still run, because the argument is
    # about the FREQUENCY ROUTE and that route is exactly as blocked as it
    # was. This section is why the entry was retired WHOLE instead of
    # deleted.
    entry = next(e for e in R.RETIRED_UNPROVIDABLE
                 if e.capability == "frequency")
    check("`frequency` is still unprovidable and blocker 'disjoint', no "
          "stream supplies it, and the schema it names has stopped asking — "
          "which is what RETIRED means and why it is not in the live table",
          entry.blocker == "disjoint"
          and st.supply("frequency").state == "absent"
          and entry.schemas == ("trite rhyme",)
          # REPINNED 2026-11-22: ~~`"trite rhyme" in R.REGISTRY and
          # "frequency" not in its capabilities`~~ — the schema the entry
          # names came out (owner's ruling), so the record keeps its name as
          # history and the claim is asked of the whole registry: no schema
          # asks for `frequency`.
          and "trite rhyme" not in R.REGISTRY
          and not [n for n, sch in R.REGISTRY.items()
                   if "frequency" in sch.capabilities()]
          and entry.capability not in {e.capability
                                       for e in R.UNPROVIDABLE},
          f"{st.supply('frequency')}; schemas asking for `frequency`: "
          f"{[n for n, sch in R.REGISTRY.items() if 'frequency' in sch.capabilities()]}")

    tot = collections.Counter()
    authors = collections.defaultdict(set)
    path = os.path.join(HERE, "..", "data", "song_endword_en.tsv")
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or line.rstrip("\n") == "word\tauthor\tcount":
            continue
        w, a, c = line.rstrip("\n").split("\t")
        tot[w] += int(c)
        authors[w].add(a)
    top = [w for w, _ in tot.most_common(20)]
    # REPINNED 2026-08-28 (M-47/M-27, the bracket-apparatus rebuild of the
    # table): `me` ~~2948~~ -> 2947 and `thee` ~~2031~~ -> 2033, and BOTH
    # moves are Byron's, measured in the table diff: the `me` that left was
    # `craving[me]`'s FOOTNOTE ANCHOR counted as the word `me` (the line
    # really ends on `craving`), and the two `thee`s that returned are
    # lines whose printed end word had been a bracketed footnote letter.
    # The head order and the author spread were unmoved in that rebuild.
    # 2026-09-08: current corpus curation and work deduplication measure
    # me=2907 across 482 authors and thee=2016. Literal `word` rows are data:
    # the old prefix-header test silently excluded all 407 occurrences.
    # 2026-09-15: apparatus annotations move the complete table from
    # 13856 types / 248628 tokens to 13836 / 248513. All 407 literal
    # `word` occurrences remain; the header regression still pins those.
    # 2026-10-04 (the Otterbein / M-25 closing sitting's final rebuild):
    # 13836 / 248513 -> 13663 types / 247781 tokens, and literal `word`
    # 407 -> 412: +7 line-final `word` in the Otterbein hymns (Faber 1,
    # Baltzell 2, David Nelson 1, Hankey 1, Stockton 1, Whittle 1) and -2 in
    # Watts: two lines the label and apparatus pass (5b3ba18c) marked
    # `# APPARATUS:`, not M-25(a). Still all counted.
    # 2026-10-15 (the M-25 editorial residue, #564/#572): 13663 / 247781
    # -> 13660 types / 247762 tokens; literal `word` unchanged at 412.
    check("the exact TSV header does not consume literal `word` entries",
          tot["word"] == 412 and len(tot) == 13660
          and sum(tot.values()) == 247762,
          f"literal word={tot['word']}; {len(tot)} types / {sum(tot.values())} tokens")
    check("the ONLY line-final source is pre-1931 and its head is `me` and "
          "`thee`",
          # 2026-10-04: me 2907 -> 2968 over 482 -> 503 authors, thee
          # 2016 -> 2051 -- the Otterbein hymns' own line endings, net of
          # the apparatus the two passes marked. The head order is unmoved.
          top[:2] == ["me", "thee"] and tot["me"] == 2968
          and tot["thee"] == 2051 and len(authors["me"]) == 503,
          f"data/song_endword_en.tsv: {len(tot)} distinct line-final words, "
          f"{sum(tot.values())} tokens. A commonness cut on it flags `thee` "
          f"as one of the two tritest line-endings in English.")

    # ~~"...and the CONTEMPORARY source orders the same words differently:
    # Spearman 0.32"~~: removed 2026-12-10 with `lyric_harness.CLICHE_PAIRS`,
    # whose 60 words were its population (owner's ruling, "Remove it"). The
    # 0.319 it re-derived stays in `RETIRED_UNPROVIDABLE`'s `frequency` entry
    # as the record of what was measured.

    try:
        import quality.frequency as F
        unavailable = F.unavailable("eng-verse")
    except Exception as exc:                                  # noqa: BLE001
        unavailable = ""
        check("quality/frequency.py imports", False, str(exc))
    check("...which is `frequency.NO_INDEPENDENT_SOURCE['eng-verse']` stating "
          "the same thing one module over",
          bool(unavailable) and "post-1960" in unavailable
          and "nothing can" in unavailable,
          "position + medium + period, and no source has all three. The "
          "refusal is not this file's opinion.")

    check("the table is NOT INDEPENDENT of the corpus (doctrine 13), so even "
          "reading it needs a DECLARED author a Stream does not carry",
          sum(1 for a in authors.values()
              if "eng_american_dan_e_townsend" in a) == 20
          and not hasattr(R.Stream, "author")
          and "author" not in R.Stream.__dataclass_fields__,
          "the item X6 measures the vacuity on has 20 rows IN the table; "
          "`quality/frequency.py` refuses to serve it for a contained author "
          "unless `leave_out=` is passed, and there is nothing on the stream "
          "to pass.")
    check("...and the entry says all of this in `detail`, so a reader who "
          "never runs this file still gets the numbers",
          "0.319" in entry.detail and "song_endword_en.tsv" in entry.detail
          and "opensubtitles" in entry.detail
          and "leave-one-author-out" in entry.detail,
          "doctrine 48: a principle that lives only in prose gets followed "
          "exactly as often as somebody remembers it.")


_MEMO_DRAFT = [None]


def _memo_draft():
    """-> six drawn lines for the memo sections (X9, X9b, X9c): four drawn
    short readable lines (three to five words, so not every pair of lines
    shares a sound by chance; X9c needs some pairs to fail), then the grade's two screen carriers
    (`lh._SCREEN_CARRIERS`) ending on a drawn pair of one-syllable words
    that share their first and last consonant sounds (`CL.initial_onset`,
    `CL.final_coda`) and differ in their stressed vowel. Drawn once, so the
    three sections ask about one draft. The partner is drawn among the few
    words that frame the first one's vowel alike, so it asks for one file."""
    if _MEMO_DRAFT[0] is None:
        def one(w):
            return (CL.syllables(w) == 1 and DB.one_reading(w)
                    and bool(CL.initial_onset(w)) and bool(CL.final_coda(w)))

        frames = {}
        for w in {w for ws in CL._end_words().values() for w in ws}:
            if one(w):
                frames.setdefault((CL.initial_onset(w), CL.final_coda(w)),
                                  set()).add(CL.end_key(w, "assonance"))

        def frame(w):
            return CL.initial_onset(w), CL.final_coda(w)
        a = CL.draw_words(1, "relations/x9/frame", where=lambda w: (
            one(w) and len(frames.get(frame(w), ())) > 1))[0]["word"]
        b = CL.draw_words(1, "relations/x9/frame-partner", where=lambda w: (
            one(w) and frame(w) == frame(a)
            and CL.end_key(w, "assonance") != CL.end_key(a, "assonance")),
            min_files=1)[0]["word"]
        _MEMO_DRAFT[0] = tuple(
            CL.lines(4, "relations/x9/lines", CL.filter_from(
                "3-5", is_readable=True))
            + [c.format(w=w) for c, w in zip(lh._SCREEN_CARRIERS, (a, b))])
        print(f"        drawn: {_MEMO_DRAFT[0]} ({CL.said()})")
    return _MEMO_DRAFT[0]


def test_the_judge_memo_answers_identical_calls_only():
    """X9. `whole_vocabulary_pairs`' memo (M-155): a hit is the recorded
    answer to an IDENTICAL call, the key reads every coordinate that moves
    the answer, and the memo is demonstrably LIVE — a check that could not
    tell a memo from a recompute would be the vacuous-check family.

    SIX CHECKS. The poison check is the non-vacuity proof: a planted wrong
    value COMES BACK for its own key (so the memo is read, not decoration)
    and for NO OTHER key (so a nearby call cannot be served a stale answer).
    """
    import quality.relations as RT
    from quality import phonology as PH
    phon = PH.get("eng")
    # DRAWN 2026-12-10 (typed words, round 3): ~~"the river took the bridge
    # at dawn", ...~~. Any four readable lines.
    lines = _memo_draft()[:4]
    RT._WVP_MEMO.clear()
    a = RT.whole_vocabulary_pairs(lines, phon)
    check("the first call computes and records exactly one entry",
          len(RT._WVP_MEMO) == 1, f"{len(RT._WVP_MEMO)} entries")
    b = RT.whole_vocabulary_pairs(lines, phon)
    check("a hit equals the fresh compute, key for key and name for name",
          a == b)
    check("...and is a fresh copy, not the stored object — a caller's "
          "mutation cannot poison a later reader",
          a is not b and all(a[k] is not b[k] for k in a))
    c = RT.whole_vocabulary_pairs(lines, phon, bearing={0, 1})
    check("a changed bearing is a DIFFERENT call and records its own entry",
          len(RT._WVP_MEMO) == 2, f"{len(RT._WVP_MEMO)} entries")
    # THE POISON: plant a wrong answer under the bare key and ask again.
    key = RT._wvp_key(lines, phon, None, None)
    check("the key is spellable for the phonology's own declaration",
          key is not None)
    RT._WVP_MEMO[key] = RT.VocabularyPairResults({(1, 99): ("planted",)})
    poisoned = RT.whole_vocabulary_pairs(lines, phon)
    with_bearing = RT.whole_vocabulary_pairs(lines, phon, bearing={0, 1})
    check("the memo is LIVE (the planted answer comes back for its own "
          "key) and SCOPED (the bearing call is untouched by it)",
          poisoned == {(1, 99): ["planted"]} and with_bearing == c)
    RT._WVP_MEMO.clear()


def test_a_schema_subset_is_the_full_answer_restricted():
    """X9b. `whole_vocabulary_pairs(..., schemas=S)` (2026-09-25, `MISSING.md`
    M-312): the candidate field asks the judge about the one or two schemas
    its end-token screen found, and the answer must be the FULL call's answer
    read at S -- the same pairs, undecided pairs, refusals and line figures
    for every name in S, and nothing for any name outside it.

    FOUR CHECKS, each killed by a one-line mutant: ignoring `schemas` gives
    names outside S (check 2); keying the memo without it serves the
    restricted answer to the next full caller (check 3). Check 1 is the
    non-vacuity proof: S is drawn from what the full call FOUND, so the
    comparison examines true pairs, not an empty dict against an empty dict.
    ~~FOUR~~ FIVE CHECKS since the review (2026-09-25): check 5 asks for a
    name `REGISTRY` does not hold, which must raise `ValueError` naming it
    rather than a bare `KeyError` from inside the loop.
    """
    import quality.relations as RT
    from quality import phonology as PH
    phon = PH.get("eng")
    # DRAWN 2026-12-10 (typed words, round 3): ~~"the river took the bridge
    # at dawn", ..., "and no one had to tell us about wall"~~ (`_memo_draft`).
    lines = _memo_draft()
    RT._WVP_MEMO.clear()
    full = RT.whole_vocabulary_pairs(lines, phon)
    found = sorted({n for v in full.values() for n in v})
    subset = set(found[::2]) | set(sorted(full.refused)[:1]) \
        | {sorted(set(RT.REGISTRY) - set(found) - set(full.refused))[0]}

    def at(d):
        out = {}
        for k, v in d.items():
            kept = [n for n in v if n in subset]
            if kept:
                out[k] = kept
        return out

    RT._WVP_MEMO.clear()
    sub = RT.whole_vocabulary_pairs(lines, phon, schemas=subset)
    check("the subset examines real verdicts: at least two schemas true of "
          "some pair, and a refusing schema, are in it",
          len(found[::2]) >= 2 and len(sub) >= 1 and bool(sub.refused),
          f"{len(found)} schemas true of some pair on the full call; "
          f"subset {sorted(subset)}")
    check("each asked schema's answer is the full call's, and no other "
          "schema appears",
          dict(sub) == at(full) and sub.undecided == at(full.undecided)
          and sub.lines == at(full.lines)
          and sorted(sub.refused) == sorted(n for n in full.refused
                                            if n in subset),
          f"subset {dict(sub)} against the full call read at the subset "
          f"{at(full)}")
    again = RT.whole_vocabulary_pairs(lines, phon)
    check("the memo keeps the two apart: a full call after a restricted one "
          "is answered in full",
          dict(again) == dict(full) and sorted(again.refused)
          == sorted(full.refused), f"{len(again)} pairs against {len(full)}")
    sub2 = RT.whole_vocabulary_pairs(lines, phon, schemas=sorted(subset))
    check("and the subset is a SET: its order and spelling do not move the "
          "answer or the key",
          dict(sub2) == dict(sub) and len(RT._WVP_MEMO) == 2,
          f"{len(RT._WVP_MEMO)} memo entries")
    try:
        RT.whole_vocabulary_pairs(lines, phon, schemas={"no such schema"})
        err = ""
    except ValueError as e:
        err = str(e)
    check("an unknown schema name is refused by name, not a bare KeyError",
          "'no such schema'" in err, err or "no ValueError raised")
    RT._WVP_MEMO.clear()


def test_a_settled_question_has_the_full_answer():
    """X9c. `whole_vocabulary_pairs(..., settle=True)` (2026-10-01): a trial
    grade in `Reviser.declared_offer` reads only whether a pair stands in a
    schema that may satisfy a group, so the judge stops asking a pair once
    one such schema holds it and skips the whole-song schemas when every
    pair has settled. Measured cost on a 24-line draft with one line
    changed: `chain rhyme (rap)` alone is 3.4 s of the 5.5 s fan.

    The claims: every pair's PASS/FAIL is the full call's; a pair nothing
    satisfies is asked of every schema, so its list and its undecided names
    are the full call's exactly; a settled pair's list is a subset of the
    full one; the memo keeps the two answers apart; and a call whose pairs
    all settle asks no whole-song schema. The grade itself is then checked
    end to end: its violations and refusals are the same with the mode on
    and forced off.
    """
    import quality.relations as RT
    from quality import phonology as PH
    phon = PH.get("eng")
    # DRAWN 2026-12-10 (typed words, round 3): ~~the six lines of X9b~~,
    # now the same drawn draft (`_memo_draft`).
    lines = _memo_draft()
    every = {(i, j) for i in range(1, 7) for j in range(i + 1, 7)}

    def counts(names):
        return any(RT.REGISTRY[n].normative not in ("forbidden", "deprecated")
                   for n in names)
    RT._WVP_MEMO.clear()
    full = RT.whole_vocabulary_pairs(lines, phon, requested_pairs=every)
    passed = {p for p in every if counts(full.get(p, ()))}
    failed = every - passed
    RT._WVP_MEMO.clear()
    st = RT.whole_vocabulary_pairs(lines, phon, requested_pairs=every,
                                   settle=True)
    check("the comparison examines both kinds: some pairs pass and some "
          "fail on the full call",
          bool(passed) and bool(failed),
          f"{len(passed)} pass, {len(failed)} fail of {len(every)}")
    check("every pair passes or fails exactly as on the full call",
          {p for p in every if counts(st.get(p, ()))} == passed,
          f"settled {sorted(p for p in every if counts(st.get(p, ())))} "
          f"against {sorted(passed)}")
    check("a pair nothing satisfies is asked of every schema: its list and "
          "its undecided names are the full call's",
          all(sorted(st.get(p, ())) == sorted(full.get(p, ()))
              and sorted(st.undecided.get(p, ()))
              == sorted(full.undecided.get(p, ())) for p in failed),
          {p: (st.get(p), full.get(p)) for p in failed
           if sorted(st.get(p, ())) != sorted(full.get(p, ()))})
    check("a settled pair's list is a subset of the full one",
          all(set(st.get(p, ())) <= set(full.get(p, ())) for p in passed),
          "")
    again = RT.whole_vocabulary_pairs(lines, phon, requested_pairs=every)
    check("the memo keeps the two apart: a full call after a settled one is "
          "answered in full",
          dict(again) == dict(full), f"{len(again)} against {len(full)}")
    asked, real = [], RT.line_pairs_for

    def spy(schema, *a, **k):
        asked.append(schema.name)
        return real(schema, *a, **k)
    RT._WVP_MEMO.clear()
    RT.line_pairs_for = spy
    try:
        RT.whole_vocabulary_pairs(lines, phon, requested_pairs=passed,
                                  settle=True)
    finally:
        RT.line_pairs_for = real
    whole_song = sorted(n for n in RT.REGISTRY
                        if not RT.pair_scope_representable(RT.REGISTRY[n]))
    check("when every pair settles, no whole-song schema is asked",
          bool(asked) and not set(asked) & set(whole_song),
          f"asked {len(asked)}; whole-song asked "
          f"{sorted(set(asked) & set(whole_song))}")
    # End to end: the trial grade's answer with the mode on and forced off.
    from quality.revise import Reviser
    from quality import schemes as SC
    R = Reviser()
    m = SC.mandate([[1, 2, 3, 4, 5, 6]], n_lines=6)

    def verdict():
        RT._WVP_MEMO.clear()
        g = R.grade(list(lines), m, _verdicts_only=True)
        return (sorted((tuple(v["lines"]), v["group"])
                       for v in g["violations"]),
                sorted(map(tuple, g.get("refused_obligations", ()))))
    on = verdict()
    keep = RT.whole_vocabulary_pairs
    try:
        RT.whole_vocabulary_pairs = (
            lambda *a, **k: keep(*a, **{**k, "settle": False}))
        off = verdict()
        # Control: with the fan answering nothing the grade must differ, or
        # the comparison above never reached the fan at all.
        RT.whole_vocabulary_pairs = (
            lambda *a, **k: RT.VocabularyPairResults({}, {}, {}, {}))
        none = verdict()
    finally:
        RT.whole_vocabulary_pairs = keep
    check("the trial grade's violations and refusals are the same with the "
          "mode on and forced off, and the fan moved them",
          on == off and none != on,
          f"on {on} off {off} fan-silent {none}")
    RT._WVP_MEMO.clear()


def test_a_remembered_reading_answer_is_the_computed_one():
    """X9d. `VocabularyPairResults.resolve_readings` remembers each
    (stream, pair, schema) answer in `_RESOLVE_MEMO` (2026-10-01): a `verify`
    on the 16-line fixture song spent 97.5% of its time resolving the same
    undecided pairs again for every grade of the same draft. The claims: a
    remembered answer is the computed one, a second grade of the same draft
    computes nothing, and a different draft is not answered from the memo.
    """
    import quality.relations as RT
    from quality import phonology as PH
    phon = PH.get("eng")
    # DRAWN 2026-12-10 (typed words, round 3): ~~"i read the letter by the
    # window", "the wind will read it back to me", ...~~, the edited line
    # ~~"i read the letter by the door"~~ and the unread word ~~"qzzxv"~~.
    # Four drawn lines, each holding a word that `cmudict.dict` reads two or
    # more ways, every reading stressed, with stressed vowels that differ (so
    # pairs can turn on a reading, not on a small word's weak form); the
    # first line with its last word swapped for a drawn word; a drawn
    # non-word put after the first line's first word.
    def _two_ways(w):
        rs = _readings().get(w, ())
        stressed = [tuple(p[:-1] for p in r if p[-1] in "12") for r in rs]
        return all(stressed) and len(set(stressed)) > 1

    lines = tuple(CL.lines(4, "relations/x9d/lines", lambda l: (
        CL.filter_from("4-9", plain=True, is_readable=True)(l)
        and any(_two_ways(w) for w in CL.words_of(l)))))
    swap = CL.draw_words(1, "relations/x9d/edit", where=lambda w: (
        DB.one_reading(w) and w != CL.words_of(lines[0])[-1]))[0]["word"]
    nw = CL.nonword("relations/x9d/unread")
    print(f"        drawn: {lines}; {swap!r}; {nw!r} ({CL.said()})")
    every = {(i, j) for i in range(1, 5) for j in range(i + 1, 5)}
    RT._WVP_MEMO.clear()
    RT._RESOLVE_MEMO.clear()
    w = RT.whole_vocabulary_pairs(lines, phon, requested_pairs=every)
    asked = {p: list(n) for p, n in w.undecided.items() if n}
    calls, real = [], RT.resolve_line_pair

    def spy(*a, **k):
        calls.append(a[2])
        return real(*a, **k)
    RT.resolve_line_pair = spy
    try:
        first = {p: w.resolve_readings(p, n) for p, n in asked.items()}
        n_first = len(calls)
        RT._WVP_MEMO.clear()
        w2 = RT.whole_vocabulary_pairs(lines, phon, requested_pairs=every)
        second = {p: w2.resolve_readings(p, n) for p, n in asked.items()}
        n_second = len(calls) - n_first
        RT._RESOLVE_MEMO.clear()
        fresh = {p: w2.resolve_readings(p, n) for p, n in asked.items()}
        other = list(lines)
        other[0] = " ".join(lines[0].split()[:-1] + [swap])
        RT._WVP_MEMO.clear()
        before = len(calls)
        w3 = RT.whole_vocabulary_pairs(other, phon, requested_pairs=every)
        for p, n in w3.undecided.items():
            if n:
                w3.resolve_readings(p, n)
        n_other = len(calls) - before
    finally:
        RT.resolve_line_pair = real
    check("the comparison examines real undecided pairs",
          bool(asked) and n_first > 0,
          f"{len(asked)} pair(s) undecided, {n_first} resolution(s)")
    check("a second grade of the same draft resolves nothing again, and its "
          "answers are the first grade's",
          n_second == 0 and second == first, f"{n_second} recomputed")
    check("a remembered answer is the one a cold memo computes",
          fresh == first, f"{fresh} against {first}")
    check("a different draft is not answered from the memo",
          n_other > 0 or not any(w3.undecided.values()),
          f"{n_other} resolution(s) on the changed draft")
    # A lexicon whose readings change without its declaration changing must
    # not be answered from the memo: `test_g2p.py` §9 patches
    # `Lexicon.transcribe_word` to read the sonnets' unread words, and the
    # declared key alone served its fallback arm the no-fallback answers.
    import lyric_harness as lh
    head, *rest = lines[0].split()
    oov = (" ".join([head, nw] + rest),) + lines[1:]
    RT._WVP_MEMO.clear()
    plain_key = RT.whole_vocabulary_pairs(oov, phon,
                                          requested_pairs=every
                                          )._full_resolve_key()
    orig = lh.Lexicon.transcribe_word

    def patched(self, word):
        if word.lower() == nw:
            return (["K", "W", "IH1", "Z"], False)
        return orig(self, word)
    lh.Lexicon.transcribe_word = patched
    try:
        RT._WVP_MEMO.clear()
        patched_key = RT.whole_vocabulary_pairs(oov, phon,
                                                requested_pairs=every
                                                )._full_resolve_key()
    finally:
        lh.Lexicon.transcribe_word = orig
    check("a lexicon that reads a word differently, under the same "
          "declaration, keys a different memo entry",
          plain_key is not None and patched_key is not None
          and plain_key[0] == patched_key[0] and plain_key != patched_key,
          f"declared keys equal: {plain_key[0] == patched_key[0]}")
    RT._WVP_MEMO.clear()
    RT._RESOLVE_MEMO.clear()


def test_a_pair_local_answer_is_keyed_on_its_two_lines():
    """X9g. A pair-local schema's any-reading answer is remembered under the
    pair's OWN two lines (`relations._local_stream_digest`, 2026-10-02,
    M-317): every trial draft `declared_offer` grades moves one line, and
    the pairs it does not touch were being re-resolved from scratch -- 16
    resolutions of about 1.4 s per trial on a 24-line revise. The claims: an
    edit to another line reuses the answer, the reused answer is the one a
    cold memo computes for EVERY pair of the edited draft, and a pair that
    contains the edited line is computed again.
    """
    import quality.relations as RT
    from quality import phonology as PH
    phon = PH.get("eng")
    from quality import corpus_lines as CL
    lex = phon.cut_lexicon()
    drawn = [r["word"] for r in CL.draw_words(8, "relations/local-digest",
             where=lambda w: w.isalpha() and len(lex.pronunciation_variants(w)) == 1)]
    # Keep the ambiguous function words at the original reader coordinates.
    # They are the two dictionary entries whose readings the memo must resolve.
    prefix = [drawn[0], drawn[1], "the", drawn[2], "to", "the"]
    lines = tuple(" ".join(prefix + [end]) for end in drawn[3:7])
    every = {(i, j) for i in range(1, 5) for j in range(i + 1, 5)}
    bound = {p: (3, 5) for p in every}

    def resolve_all(text):
        w = RT.whole_vocabulary_pairs(text, phon, requested_pairs=every,
                                      bound=bound)
        return {p: w.resolve_readings(p, n)
                for p, n in sorted(w.undecided.items()) if n}
    calls, real = [], RT.resolve_line_pair

    def spy(*a, **k):
        calls.append(a[2])
        return real(*a, **k)
    edited = list(lines)
    edited[3] = " ".join(prefix[:3] + [drawn[7]] + prefix[4:] + [drawn[6]])
    RT._WVP_MEMO.clear()
    RT._RESOLVE_MEMO.clear()
    RT.resolve_line_pair = spy
    try:
        first = resolve_all(lines)
        n_first = len(calls)
        RT._WVP_MEMO.clear()
        warm = resolve_all(edited)
        warm_calls = list(calls[n_first:])
        RT._WVP_MEMO.clear()
        RT._RESOLVE_MEMO.clear()
        cold = resolve_all(edited)
    finally:
        RT.resolve_line_pair = real
        RT._WVP_MEMO.clear()
        RT._RESOLVE_MEMO.clear()
    untouched = [p for p in first if 4 not in p]
    check("the comparison examines real undecided pairs on both sides of the "
          "edit", bool(untouched) and any(4 in p for p in cold),
          f"{len(first)} undecided pair(s), {n_first} resolution(s)")
    check("an edit to another line reuses a pair's answer: no pair without "
          "L4 is resolved again",
          not any(4 not in tuple(sorted(p)) for p in warm_calls),
          sorted({tuple(sorted(p)) for p in warm_calls}))
    check("the reused answers are the ones a cold memo computes, for every "
          "pair of the edited draft", warm == cold,
          [p for p in cold if warm.get(p) != cold[p]])
    check("...and a pair containing the edited line is computed again",
          any(4 in tuple(sorted(p)) for p in warm_calls))


def test_a_whole_song_schema_is_asked_last():
    """X9f. `resolve_readings` asks the pair-local schemas first and a
    whole-song one only while none has held (2026-10-02): every caller
    passes a pair once ANY schema holds, and on the 31-line capacity draft
    `chain rhyme (rap)` cost 55 of the grade's 67 resolving seconds on pairs
    another schema already held. The claims: the whole-song schema is not
    asked once a pair-local one holds, it IS asked when none does, and its
    answer is then reported as before.
    """
    import quality.relations as RT
    from quality import phonology as PH
    local, whole = "internal rhyme", "chain rhyme (rap)"
    check("the two names sit on either side of the line",
          RT.pair_scope_representable(RT.REGISTRY[local])
          and not RT.pair_scope_representable(RT.REGISTRY[whole]))
    RT._WVP_MEMO.clear()
    RT._RESOLVE_MEMO.clear()
    # DRAWN 2026-12-10 (typed words, round 3): ~~"the cat sat down", "a hat
    # fell down"~~, and the stubbed answers ~~"cat = K AE1 T"~~ and ~~"hat =
    # HH AE1 T"~~. Two drawn lines (the stub answers for them, so no word of
    # them reaches a judge), and each answer names a line's last word with
    # its dictionary reading.
    pair = tuple(CL.lines(2, "relations/x9f", CL.filter_from(
        is_readable=True)))
    said_a, said_b = (f"{w} = {' '.join(CL.cmudict()[w])}"
                      for w in (CL.words_of(line)[-1] for line in pair))
    w = RT.whole_vocabulary_pairs(pair, PH.get("eng"))
    asked, real = [], RT.resolve_line_pair

    def stub(answers):
        def spy(schema, stream, pair, build, cap=RT.READING_COMBO_CAP,
                bound=None):
            asked.append(schema.name)
            return answers[schema.name]
        return spy
    try:
        RT.resolve_line_pair = stub({local: (True, [said_a]),
                                     whole: (None, None)})
        held = w.resolve_readings((1, 2), [whole, local])
        first = list(asked)
        RT._RESOLVE_MEMO.clear()
        asked.clear()
        RT.resolve_line_pair = stub({local: (False, None),
                                     whole: (True, [said_b])})
        fell = w.resolve_readings((1, 2), [whole, local])
        second = list(asked)
    finally:
        RT.resolve_line_pair = real
        RT._WVP_MEMO.clear()
        RT._RESOLVE_MEMO.clear()
    check("a pair-local schema that holds leaves the whole-song one unasked",
          first == [local] and held == ({local: [said_a]}, []),
          f"asked {first}, answered {held}")
    check("with no pair-local schema holding, the whole-song one is asked "
          "and its answer reported",
          second == [local, whole]
          and fell == ({whole: [said_b]}, []),
          f"asked {second}, answered {fell}")


def test_a_remembered_edge_is_the_evaluated_one():
    """X9e. `line_pairs_for` serves a whole-song figure's edges between two
    unchanged lines from the edge memo (2026-10-02), evaluating only the
    pairs that touch a changed line: a trial grade re-judged `chain rhyme
    (rap)` over every pair of a 31-line draft, 2 s a call. The claims: the
    memo is used, every edge it serves is the edge a fresh `realise` finds
    -- after an edit that SHIFTS every later unit index -- and every
    whole-song verdict is the uncached one.
    """
    import os
    import quality.relations as RT
    from quality import phonology as PH
    phon = PH.get("eng")
    from quality import corpus_lines as CL
    # A shared multiple-reading token supplies the pinned phonology below.
    eligible = CL.filter_from(words="6-8", plain=True, is_readable=True)
    lines = CL.lines(6, "edge-memo/draft", where=lambda line: eligible(line)
                     and "the" in CL.words_of(line))
    edited = list(lines)
    inserted = CL.draw_words(1, "edge-memo/insertion", where=lambda w:
                             w.isalpha() and CL.syllables(w) == 3)[0]["word"]
    parts = edited[1].split()
    parts.insert(2, inserted)
    edited[1] = " ".join(parts)
    names = [n for n, s in RT.REGISTRY.items()
             if RT.figure_pair_representable(s)
             and not RT.pair_scope_representable(s)]

    def build(ls):
        return RT.build_stream(ls, phon, declaration={"language": "eng"})

    def snap(res):
        if isinstance(res, RT.Refusal):
            return ("refused", res.missing, res.kind)
        return (frozenset(res), frozenset(res.undecided))

    def edges(res):
        return sorted((e.a.idx, e.b.idx, e.a.origin, e.b.origin, e.verdict)
                      for e in res)
    seen, real = [], RT.assemble

    def spy(schema, es, stream):
        seen.append(edges(es))
        return real(schema, es, stream)
    saved = os.environ.get("LYRIC_PAIR_MEMO")
    RT.assemble = spy
    try:
        os.environ["LYRIC_PAIR_MEMO"] = "1"
        RT.pair_memo_clear()
        for n in names:
            RT.line_pairs_for(RT.REGISTRY[n], build(lines))
        hits = RT._EDGE_MEMO_TALLY["hit"]
        seen.clear()
        warm = {n: snap(RT.line_pairs_for(RT.REGISTRY[n], build(edited)))
                for n in names}
        warm_edges, hits = list(seen), RT._EDGE_MEMO_TALLY["hit"] - hits
        os.environ["LYRIC_PAIR_MEMO"] = "0"
        seen.clear()
        cold = {n: snap(RT.line_pairs_for(RT.REGISTRY[n], build(edited)))
                for n in names}
        cold_edges = list(seen)
    finally:
        RT.assemble = real
        if saved is None:
            os.environ.pop("LYRIC_PAIR_MEMO", None)
        else:
            os.environ["LYRIC_PAIR_MEMO"] = saved
        RT.pair_memo_clear()
    shifted = len(build(edited).lines[1]) != len(build(lines).lines[1])
    check("the comparison examines served edges after a shifting edit",
          bool(names) and hits > 0 and shifted
          and any(e for e in cold_edges),
          f"{len(names)} schema(s), {hits} pair(s) served, shifted {shifted}")
    check("every edge the memo serves is the edge a fresh realise finds",
          warm_edges == cold_edges,
          f"{sum(map(len, warm_edges))} against {sum(map(len, cold_edges))}")
    check("every whole-song verdict is the uncached one", warm == cold,
          f"{[n for n in names if warm[n] != cold[n]]}")
    # A stream read under one combination of readings opens no memo slot:
    # its declaration is unique to the combination, and on the 18-line
    # capacity draft those slots evicted the draft's own (2026-10-02).
    st = build(lines)
    word = next(((li, ti) for li, toks in enumerate(st.lexical_tokens or ())
                 for ti, w in enumerate(toks) if w.lower() == "the"), None)
    combos, _ = (RT.reading_combos(st, {word}) if word is not None
                 else (None, False))
    pinned = RT.pinned_phonology(st, combos[0]) if combos else None
    saved = os.environ.get("LYRIC_PAIR_MEMO")
    try:
        os.environ["LYRIC_PAIR_MEMO"] = "1"
        RT.pair_memo_clear()
        trial = (RT._pair_memo_slot(RT.REGISTRY["chain rhyme (rap)"],
                                    RT.build_stream(lines, pinned,
                                                    declaration={
                                                        "language": "eng"}))
                 if pinned is not None else "unbuilt")
        own = RT._pair_memo_slot(RT.REGISTRY["chain rhyme (rap)"], st)
    finally:
        if saved is None:
            os.environ.pop("LYRIC_PAIR_MEMO", None)
        else:
            os.environ["LYRIC_PAIR_MEMO"] = saved
        RT.pair_memo_clear()
    check("a stream read under one combination of readings opens no memo "
          "slot, and the draft's own stream still does",
          pinned is not None and trial is None and own is not None,
          f"pinned built: {pinned is not None}, trial slot: {trial!r:.40}")
    # BUT THE EDGE MEMO READS THE DRAFT'S OWN SLOT FOR IT (2026-10-07): each
    # pair a pinned word sits on re-asks a whole-song figure under the same
    # combination, and re-evaluating every edge killed PR #460's 24-line
    # revise at the deadline. The claims: the trial is handed the draft's
    # slot and no other, edges are served to it, and every edge and every
    # whole-song verdict under the pinned reading is the uncached one.
    saved = os.environ.get("LYRIC_PAIR_MEMO")
    RT.assemble = spy
    try:
        os.environ["LYRIC_PAIR_MEMO"] = "1"
        RT.pair_memo_clear()
        tst = (RT.build_stream(lines, pinned, declaration={"language": "eng"})
               if pinned is not None else None)
        orphan = (RT._pair_memo_slot(RT.REGISTRY["chain rhyme (rap)"], tst,
                                     base_ok=True)
                  if tst is not None else "unbuilt")
        own = RT._pair_memo_slot(RT.REGISTRY["chain rhyme (rap)"], st)
        based = (RT._pair_memo_slot(RT.REGISTRY["chain rhyme (rap)"], tst,
                                    base_ok=True)
                 if tst is not None else None)
        for n in names:
            RT.line_pairs_for(RT.REGISTRY[n], st)
        hits = RT._EDGE_MEMO_TALLY["hit"]
        seen.clear()
        warm = ({n: snap(RT.line_pairs_for(RT.REGISTRY[n], tst))
                 for n in names} if tst is not None else {})
        warm_edges, hits = list(seen), RT._EDGE_MEMO_TALLY["hit"] - hits
        os.environ["LYRIC_PAIR_MEMO"] = "0"
        seen.clear()
        cold = ({n: snap(RT.line_pairs_for(RT.REGISTRY[n], tst))
                 for n in names} if tst is not None else {})
        cold_edges = list(seen)
    finally:
        RT.assemble = real
        if saved is None:
            os.environ.pop("LYRIC_PAIR_MEMO", None)
        else:
            os.environ["LYRIC_PAIR_MEMO"] = saved
        RT.pair_memo_clear()
    check("a pinned stream's edge memo is the draft's own slot, and none "
          "before the draft has one",
          tst is not None and orphan is None and based is own,
          f"orphan {orphan!r:.40}, same slot {based is own}")
    check("edges are served to the pinned stream, and every one is the edge "
          "a fresh realise finds",
          hits > 0 and warm_edges == cold_edges,
          f"{hits} pair(s) served; {sum(map(len, warm_edges))} against "
          f"{sum(map(len, cold_edges))}")
    check("every whole-song verdict under the pinned reading is the "
          "uncached one", bool(warm) and warm == cold,
          f"{[n for n in names if warm.get(n) != cold.get(n)]}")


# ---------------------------------------------------------------------------
# X10. The pair guard fires BEFORE `evaluate()` — M-244's cost, closed
# ---------------------------------------------------------------------------

def _guard_lines():
    from quality import corpus_lines as CL
    # The guard buckets by nucleus. Preserve the measured line and token
    # boundaries and all alternate nuclei, independent of the guard itself.
    contour = (
        'AH AE AE AA AH AE',
        'IY AO AH AH.IY AE',
        'AY AE IH.IY AH UW',
        'AH IH.AH ER AH UW',
        'AH EY EY AW AH EY',
        'IY AE AH.AO AH EY',
        'AH ER UW AE AH IH',
        'AH AO.ER AH.IH IH',
        'IY AW AH OW.AH IH',
        'AH ER AH AY IH',
        'AH OW AA AO AH AY',
        'IY AO AH.AO AH AY',
    )
    def nuclei(word):
        return ".".join("+".join(sorted(s.nucleus)) if isinstance(s.nucleus, frozenset)
                        else s.nucleus for s in ENG.syllabify(word))
    from collections import Counter
    counts = Counter(key for row in contour for key in row.split())
    eligible = {}
    for word in sorted({w for ws in CL._end_words().values() for w in ws}):
        if word.isalpha():
            key = nuclei(word)
            if key in counts:
                eligible.setdefault(key, set()).add(word)
    draws = {}
    for key, count in counts.items():
        pool = eligible[key]
        draws[key] = [r["word"] for r in CL.draw_words(min(count, len(pool)),
                      "relations/guard/" + key, where=pool.__contains__, min_files=1)]
    from itertools import cycle
    words = {key: cycle(group) for key, group in draws.items()}
    return [" ".join(next(words[key]) for key in row.split()) for row in contour]


def _realise_pre_guard_move(schema, st, chans=None, max_pairs=2_000_000,
                            keep=("true", "none"), tally=None,
                            skip_line_pairs=None):
    """THE ORACLE: `realise()`'s candidate loop as it stood before the guard
    moved in front of `evaluate()`, frozen here verbatim.

    Not a second implementation to keep in step — a RECORD of the loop every
    count in this repo was taken over, so "nothing moved but WHEN the refusal
    is raised" is a comparison and not an assurance. It starts after the
    capability check, which the move did not touch; the caller skips schemas
    that refuse. `R.evaluate` is looked up at call time on purpose, so the
    spy below counts this loop's evaluations too.
    """
    chans = R.DEFAULT_CHANNELS if chans is None else chans
    A = list(R.enumerate_spans(schema.spans[0], st))
    B = (A if schema.spans[0] == schema.spans[1]
         else list(R.enumerate_spans(schema.spans[1], st)))
    a_keys = {s.idx for s in A}
    b_keys = a_keys if B is A else {s.idx for s in B}
    idx = {}
    for s in B:
        idx.setdefault((R._frame_key(schema, s, st),
                        R._bucket_key(schema, s, st, chans,
                                      rule=schema.spans[1])), []).append(s)
    wild = {}
    for (f, k), v in idx.items():
        if k is None:
            wild.setdefault(f, []).extend(v)
    out, seen, n = [], set(), 0
    for a in A:
        fk = R._frame_key(schema, a, st)
        ka = R._bucket_key(schema, a, st, chans, rule=schema.spans[0])
        cands = []
        if ka is None:
            for (f, k), v in idx.items():
                if fk is None or f is None or f == fk:
                    cands.extend(v)
        else:
            cands.extend(idx.get((fk, ka), []))
            if fk is not None:
                cands.extend(idx.get((None, ka), []))
            cands.extend(wild.get(fk, []))
            if fk is not None:
                cands.extend(wild.get(None, []))
        for b in cands:
            if a.idx == b.idx or (a.idx, b.idx) in seen:
                continue
            seen.add((a.idx, b.idx))
            reversed_pair = a.head() > b.head()
            if reversed_pair and R.mirrored(a, b, a_keys, b_keys):
                if tally is not None:
                    tally["deduplicated_candidates"] = (
                        tally.get("deduplicated_candidates", 0) + 1)
                continue
            if skip_line_pairs:
                la, lb = R._span_line(a, st), R._span_line(b, st)
                if (la != lb and la is not None and lb is not None
                        and (min(la, lb), max(la, lb)) in skip_line_pairs):
                    continue
            n += 1
            if n > max_pairs:
                raise RuntimeError("candidate explosion; tighten the schema")
            inst = R.evaluate(schema, a, b, st, chans)
            if inst is None:
                continue
            if reversed_pair and tally is not None:
                tally["recovered_instances"] = (
                    tally.get("recovered_instances", 0) + 1)
                if inst.verdict is True:
                    tally["recovered_true"] = tally.get("recovered_true", 0) + 1
            tag = {True: "true", False: "false", None: "none"}[inst.verdict]
            if keep == "all" or tag in keep:
                out.append(inst)
    return out


class _EvaluateSpy:
    """Counts `relations.evaluate` calls and passes every one through.

    The mutation-style probe: a check that a refusal is CHEAP cannot be read
    off a stopwatch on a loaded machine, so it is read off the call count of
    the one expensive thing the loop does.
    """

    def __enter__(self):
        self.calls = 0
        self._real = R.evaluate

        def spy(*a, **kw):
            self.calls += 1
            return self._real(*a, **kw)

        R.evaluate = spy
        return self

    def __exit__(self, *exc):
        R.evaluate = self._real
        return False


def test_the_pair_guard_refuses_before_it_evaluates():
    """X10. `max_pairs` used to be counted INSIDE the candidate loop and
    raised on candidate max_pairs + 1 — so a draft the guard REFUSES paid for
    two million evaluations first (`MISSING.md` M-240's wall). MEASURED
    2026-09-05 on `test_plan._round_trip_one(2)`, the walled 222-line seed:
    2,000,000 `evaluate()` calls inside the refused call, and 3.4 s of the
    seed's 75 s of CPU. Seconds, not the minutes M-240 read into it — which
    is why the checks below are call COUNTS and not a stopwatch.

    EIGHT CHECKS, and the last four are the ones that make the first four
    worth having: a guard that fires early is only an improvement if it
    refuses the same inputs and answers the others identically.
    """
    print("\nX10. the pair guard refuses BEFORE it evaluates, and refuses "
          "the same inputs")
    st = stream(_guard_lines())
    sch = R.REGISTRY["chain rhyme (rap)"]

    # THE FIXTURE'S OWN NUMBER, so every cap below is a measurement.
    with _EvaluateSpy() as spy:
        ref = _realise_pre_guard_move(sch, st, keep="all")
    exact = spy.calls
    # REPINNED 2026-10-30 from 2,961 (G1, M-322 item 4): `_bucket_key` now
    # keys this schema's flush_right `each` nucleus at the LAST unit every
    # partner aligns, not the first. Net 677 fewer candidates: every pair the
    # sharper key drops was judged False, and the pairs the first-syllable key
    # had wrongly split now reach the judge. No TRUE instance is lost
    # (48 -> 142 TRUE on this fixture); the instances are 1,403 -> 1,233.
    check("the fixture reaches 2,284 candidate pairs on `chain rhyme (rap)` "
          "— enough to test a cap against", exact == 2284,
          f"{exact} candidates, {len(ref)} instances")

    # (i) OVER THE CAP: the same refusal, and not one evaluation paid for it.
    with _EvaluateSpy() as spy:
        e = _raises(R.realise, sch, st, keep="all", max_pairs=50)
    check("a stream over the cap still raises RuntimeError with the message "
          "`test_plan.py` and `mcp/lyric_tools.js` match on, byte for byte",
          isinstance(e, RuntimeError)
          and str(e) == "candidate explosion; tighten the schema",
          f"{type(e).__name__}: {e}")
    check("...and `evaluate` was never called — the refusal is free",
          spy.calls == 0, f"{spy.calls} evaluations")
    with _EvaluateSpy() as old:
        _raises(_realise_pre_guard_move, sch, st, keep="all", max_pairs=50)
    check("...where the frozen pre-move loop paid for exactly `max_pairs` "
          "evaluations before raising the same error (the probe: 0 is a "
          "number this check could have failed to reach)", old.calls == 50,
          f"{old.calls} evaluations before the raise")

    # (ii) THE BOUNDARY. The cheap upper bound (5,637 here before G1, not
    # re-derived since) is the candidate
    # count BEFORE de-duplication, so it is never below the exact count —
    # a cap between the two must NOT refuse, or the guard would have started
    # refusing inputs it used to answer.
    # 2026-10-02 superseded: `spy.calls == exact`. The evaluating pass now
    # skips a candidate whose required line gap fails, which `evaluate`
    # answered None; `chain rhyme (rap)`'s only placement is that gap, so
    # it evaluates exactly the candidates it keeps (~~1,403 of 2,961~~ 1,233
    # of 2,284 here since G1, 2026-10-30).
    with _EvaluateSpy() as spy:
        at_cap = R.realise(sch, st, keep="all", max_pairs=exact)
    check("a cap ABOVE the exact count and BELOW the bound answers in full, "
          "instance for instance — the bound alone never refuses",
          not isinstance(at_cap, R.Refusal) and repr(at_cap) == repr(ref)
          and spy.calls == len(ref) < exact,
          f"{spy.calls} evaluations, {len(at_cap)} instances")
    e = _raises(R.realise, sch, st, keep="all", max_pairs=exact - 1)
    check("...and one below the exact count refuses, as it did before",
          isinstance(e, RuntimeError)
          and str(e) == "candidate explosion; tighten the schema",
          f"{type(e).__name__}: {e}")

    # (iii) UNDER THE CAP: every schema that runs answers identically, and
    # the tally the guard's pass must not touch is identical with it.
    drift = []
    ran = 0
    for name, s in R.REGISTRY.items():
        if name in R.TOKEN_MEMBER_SHAPES + R.TEMPLATE_SHAPES:
            # Judged whole by `_full_shape` (token members / a template),
            # never through the pair-candidate loop this section freezes.
            continue
        t_new, t_old = {}, {}
        got = R.realise(s, st, keep="all", tally=t_new)
        if isinstance(got, R.Refusal):
            continue
        exp = _realise_pre_guard_move(s, st, keep="all", tally=t_old)
        ran += 1
        if repr(got) != repr(exp) or t_new != t_old:
            drift.append((name, len(got), len(exp), t_new, t_old))
    check(f"all {ran} running schemas return the SAME instances in the SAME "
          "order as the frozen loop, and the same "
          "deduplicated_candidates / recovered_instances / recovered_true",
          not drift and ran >= 40, f"{len(drift)} drifted: {drift[:3]}")

    # (iv) the `skip_line_pairs` memo is inside the shared generator now;
    # a skip that is never exercised would make (iii) say nothing about it.
    skip = {(0, 1), (2, 3), (4, 7)}
    t_new, t_old = {}, {}
    got = R.realise(sch, st, keep="all", tally=t_new, skip_line_pairs=skip)
    exp = _realise_pre_guard_move(sch, st, keep="all", tally=t_old,
                                  skip_line_pairs=skip)
    check("a `skip_line_pairs` call is identical too, and the skip is LIVE "
          "(it drops instances the unskipped call found)",
          repr(got) == repr(exp) and t_new == t_old and len(got) < len(ref),
          f"{len(got)} instances against {len(ref)} unskipped; "
          f"tally {t_new}")


# ---------------------------------------------------------------------------
# X11. N RELATIONS PER PAIR, JUDGED AGAINST THE WHOLE REGISTRY (2026-09-22)
# ---------------------------------------------------------------------------

def test_every_schema_judges_and_no_differ_only_excludes():
    """X11. The five schemas that used to refuse now JUDGE over their
    inputs; `whole_vocabulary_pairs` answers every schema for every pair; the
    registry carries no Differ whose only job is to keep a schema disjoint
    from a stronger relation.
    """
    print("\nX11. every schema judges; a pair stands in every relation its "
          "sound supports")
    from quality.phonology import get as _get
    cym, eng, ltc = _get("cym"), _get("eng"), _get("ltc")

    # -- THE SAIN FAMILY, judged per line over ordered token tuples.
    st = R.build_stream(["Y gŵr wrth y dŵr a'i dyrau", "Mae'r ferch yn wych"],
                        cym, declaration={"language": "cym"})
    sain = R.line_pairs_for(R.REGISTRY["cynghanedd sain"], st)
    fig = [(li, e.tokens, v) for li, e, v in
           R._full_shape(R.REGISTRY["cynghanedd sain"], st)]
    check("cynghanedd sain JUDGES: line 1 holds (gŵr ~ dŵr odl, dŵr ~ dyrau "
          "alliteration) and line 2 does not; as a LINE figure it holds of "
          "no pair",
          not isinstance(sain, R.Refusal) and set(sain) == set()
          and sain.lines == {1} and (0, (1, 4, 6), True) in fig,
          f"lines {sorted(sain.lines)}; figures {fig[:3]}")
    gad = R.line_pairs_for(R.REGISTRY["cynghanedd sain gadwynog"], st)
    # REPINNED 2026-10-30 (`MISSING.md` M-323) from `gad.lines == {1}`: the
    # figure's (1,3) edge is the registry's `alliteration`, which now needs a
    # real onset consonant on both words. Line 1 held only through
    # vowel-initial edges (wrth ~ a'i, y ~ a'i: empty onsets agreeing), so it
    # no longer holds. The figure still JUDGES; it is not refused.
    check("cynghanedd sain gadwynog JUDGES its interleaved figure (0,2) odl "
          "+ (1,3) alliteration, and line 1 no longer holds (its only "
          "alliteration edges were empty onsets)",
          not isinstance(gad, R.Refusal) and gad.lines == set(),
          f"{sorted(gad.lines)}")
    from quality import corpus_lines as CL
    from quality.fixtures import drawn_blueprints as DB
    filler = DB.meter_words(8, "1", "relations/vocabulary/carriers")
    consonants = [r["word"] for r in CL.draw_words(5, "relations/vocabulary/onsets",
                  where=lambda w: DB.one_reading(w) and CL.syllables(w) == 1
                  and bool(CL.initial_onset(w)))]
    # TYPED→DRAWN 2026-12-11 (owner: "figure out how"): ~~`eight ate in`,
    # typed homophones and a typed vowel-initial word, between the drawn
    # carriers~~. GENERATED, over the whole population the earlier note
    # called too big (244,000 lines, 262 s) once the third word is chosen by
    # rule rather than crossed with every candidate: every homophone and
    # homograph triple of `_sain_lafarog_triples()` (x ~ y odl, y ~ z the
    # zero-onset link), one draft each, `filler[0] x y z filler[1]` above the
    # drawn consonant line. A homograph y (the typed `ate` was one through
    # its accent reading) is undecided over its readings; a homophone pair
    # may be too, through the reader's accent alternates.
    # 2026-10-30 (M-322): was `laf.lines == {1}`; the line figure may be
    # UNDECIDED over the readings, not failed; it never holds of the Welsh
    # line.
    _homophones, _homographs = _sain_lafarog_triples()
    _triples = _homophones + _homographs
    _counted("sain lafarog triples, homophone and homograph",
             len(_triples))
    _not_held = []
    for _x, _y, _z in _triples:
        est = R.build_stream([" ".join([filler[0], _x, _y, _z, filler[1]]),
                              " ".join(consonants)], eng,
                             declaration={"language": "eng"})
        laf = R.line_pairs_for(R.REGISTRY["cynghanedd sain lafarog"], est)
        if (laf.lines | laf.undecided_lines) != {1}:
            _not_held.append((_x, _y, _z, sorted(laf.lines),
                              sorted(laf.undecided_lines)))
    laf_cym = R.line_pairs_for(R.REGISTRY["cynghanedd sain lafarog"], st)
    check("cynghanedd sain lafarog JUDGES: x ~ y is odl and y ~ z is the "
          "zero-onset link, on every generated triple; the Welsh line, whose "
          "answering words carry onsets, does not hold",
          bool(_triples) and not _not_held
          and laf_cym.lines == set() and laf_cym.undecided_lines == set(),
          f"{len(_triples)} triples read; {len(_not_held)} fail (x, y, z, "
          f"held, undecided): {_not_held[:3]}; "
          f"cym {sorted(laf_cym.lines)}")

    # -- THE 平仄 TEMPLATE, over a tone-bearing phonology and a DECLARED
    #    pattern. 登鸛雀樓: 白日依山盡 is 仄仄平平仄.
    poem = ["白日依山盡", "黃河入海流", "欲窮千里目", "更上一層樓"]
    lst = R.build_stream(poem, ltc, declaration={"language": "ltc"})
    und = R.line_pairs_for(R.REGISTRY["平仄 tonal template"], lst)
    check("the 平仄 template refuses for its INPUT, not its shape, when no "
          "pattern is declared",
          isinstance(und, R.Refusal) and und.missing == ("tonal_template",)
          and und.kind == "capability", str(und))
    R.declare_tonal_template(lst, {0: "仄仄平平仄", 1: "平平仄仄平",
                                   2: "仄仄平平仄", 3: "中仄仄平平"})
    tt = R.line_pairs_for(R.REGISTRY["平仄 tonal template"], lst)
    check("...and JUDGES once declared: lines 1-2 match, line 3 (欲窮千里目 "
          "is 仄平平仄仄) fails, line 4 matches with 更 (a 多音字) left free "
          "by 中",
          tt.lines == {1, 2, 4} and tt.undecided_lines == set(),
          f"held {sorted(tt.lines)}, undecided {sorted(tt.undecided_lines)}")
    R.declare_tonal_template(lst, {3: "平仄仄平平"})
    tu = R.line_pairs_for(R.REGISTRY["平仄 tonal template"], lst)
    check("...and a slot on a 多音字 whose readings split 平/仄 is UNDECIDED, "
          "never a guess",
          tu.lines == set() and tu.undecided_lines == {4},
          f"held {sorted(tu.lines)}, undecided {sorted(tu.undecided_lines)}")
    est2 = R.build_stream([" ".join(filler[:3])], eng, declaration={"language": "eng"})
    R.declare_tonal_template(est2, {0: "平平平"})
    tn = R.line_pairs_for(R.REGISTRY["平仄 tonal template"], est2)
    check("...and an English stream's STRESS is never read as tone",
          isinstance(tn, R.Refusal) and tn.missing == ("tone",), str(tn))

    # -- ANALYSED RHYME keeps its crossing: four full rhymes are not it.
    groups, readings = {}, {}
    for w in {w for ws in CL._end_words().values() for w in ws}:
        if w.isalpha() and CL.syllables(w) == 1 and DB.one_reading(w):
            groups.setdefault(CL.end_key(w, "rhyme"), set()).add(w)
            readings.setdefault(tuple(CL.cmudict()[w]), set()).add(w)
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~four drawn
    # words of one rhyme group (`relations/vocabulary/family`, `/four`), each
    # after a drawn carrier word~~. Over the plain dictionary words of one
    # syllable and one reading: for every rhyme key (`_rhyme_key`) holding
    # four words or more, its first four in sorted order, one word a line.
    fours = [tuple(sorted(ws)[:4]) for ws in _group(
        _monosyllables(_plain_words()),
        lambda w: _rhyme_key(_first(w))).values() if len(ws) >= 4]
    _counted("rhyme keys of four words or more, four words each", len(fours))
    crossed = []
    for four in sorted(fours):
        got = R.line_pairs_for(R.REGISTRY["analysed rhyme"],
                               stream(list(four)))
        if isinstance(got, R.Refusal) or set(got) != set():
            crossed.append((four, str(got)))
    check("analysed rhyme's crossing is definitional: four lines that all "
          "fully rhyme do NOT stand in it",
          bool(fours) and not crossed,
          f"{len(fours)} quartets read; {len(crossed)} fail: {crossed[:3]}")

    # -- THE DIFFER AUDIT, per schema, on the registry itself.
    def differs(name):
        return sorted((c.channel, c.scope) for c in R.REGISTRY[name].channels
                      if isinstance(c.predicate, R.Differ))
    check("exclusion-only Differs are gone: assonance, consonance, cluster "
          "consonance, reverse rhyme and multisyllabic rhyme require nothing "
          "of the other channel",
          all(differs(n) == [] for n in (
              "assonance", "consonance", "cluster consonance / skothending span",
              "reverse rhyme", "multisyllabic rhyme")),
          str({n: differs(n) for n in ("reverse rhyme", "multisyllabic rhyme")}))
    check("...while definitional Differs stay: perfect rhyme's onset, "
          "pararhyme's vowel, light/wrenched rhyme's stress, eye/historical/"
          "dialect rhyme's sound, rhyming reduplication's onset, proest's "
          "vowel",
          differs("perfect rhyme") == [("onset", "anchor")]
          and differs("pararhyme") == [("nucleus", "each")]
          and differs("light rhyme") == [("prominence", "last")]
          and ("prominence", "last") in differs("wrenched rhyme")
          and differs("eye rhyme") == [("nucleus", "last")]
          and differs("historical rhyme") == [("nucleus", "anchor")]
          and differs("dialect rhyme") == [("nucleus", "anchor")]
          and differs("rhyming reduplication") == [("onset", "first")]
          and ("nucleus", "anchor") in differs("proest"))
    homophones = {w for group in readings.values() if len(group) > 1 for w in group}
    left = CL.draw_words(1, "relations/vocabulary/homophone", where=homophones.__contains__)[0]["word"]
    partners = readings[tuple(CL.cmudict()[left])] - {left}
    right = CL.draw_words(1, "relations/vocabulary/mate", where=partners.__contains__, min_files=1)[0]["word"]
    # The drawn homophones stay for the whole-vocabulary draft below.
    rich = [filler[4] + " " + left, filler[5] + " " + right]
    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~the drawn
    # homophones `left`/`right` above, each after a drawn carrier word~~.
    # Every pair of plain dictionary words of one syllable and one reading
    # whose readings are the same phones, one word a line.
    homophone_pairs = _pairs_within(_group(_one_syllable(_plain_words()),
                                           lambda w: tuple(_first(w))))
    _counted("homophone pairs of one-syllable plain words",
             len(homophone_pairs))
    unlike = []
    for pair in homophone_pairs:
        rr = stream(list(pair))
        if not ((1, 2) in R.line_pairs_for(R.REGISTRY["reverse rhyme"], rr)
                and (1, 2) in R.line_pairs_for(R.REGISTRY["rime riche"], rr)
                and (1, 2) not in R.line_pairs_for(R.REGISTRY["pararhyme"],
                                                   rr)):
            unlike.append(pair)
    check("reverse rhyme now holds of a pair that is ALSO rime riche "
          "(sea/see), and pararhyme still does not (the vowels agree)",
          bool(homophone_pairs) and not unlike,
          f"{len(homophone_pairs)} pairs read; {len(unlike)} fail: "
          f"{unlike[:4]}")

    # -- THE WHOLE-VOCABULARY JUDGE.
    R._WVP_MEMO.clear()
    # Preserve the overlapping raised-GOAT reading and matching spelled rime.
    # TYPED→DRAWN 2026-12-11 (owner: "figure out how"): ~~a drawn
    # like-spelled pair of the -old words on `CL.end_key("cold", "rhyme")`,
    # a typed word and a typed spelling~~. The rhyme keys are DERIVED from
    # the program's own spelled-alternate table (`lh._SPELLED_ALTERNATES`,
    # its `toe` row: GOAT spelled o/oa/oe has the raised reading), and the
    # check runs over the whole population of them: every like-spelled
    # (`CL._like_spelled`) perfect-rhyme pair, on different onsets, of the
    # one-syllable, one-reading line-final words of `groups` on a rhyme key
    # opening on that row's vowel, both words carrying the row's reading
    # (the row's own letter test, `lh._spelled`), and neither spelled with
    # a final s. The s rule was MEASURED first and then stated: run with
    # the s, 28 of 793 pairs stood in no homoioteleuton (foes/throes,
    # boats/oats, ...), every one of them spelled with a final s, the -s/-es
    # ending the morphology resource segments word by word, so the two can
    # differ in affix. They are excluded by spelling, and are a morphology
    # finding of their own, not tested here. Each pair is one two-line
    # draft after drawn carrier words; the first pair's draft also carries
    # the homophone lines.
    toe = next(a for a in lh._SPELLED_ALTERNATES if a[0] == "toe")

    def raised(w):
        ph = list(CL.cmudict()[w])
        alt = lh._spelled(w, ph, lh._vowel_letters(w, ph), *toe[1:])
        return alt is not None and alt != ph and not w.endswith("s")
    raised_pairs = sorted(
        (a, b) for k, ws in groups.items() if k is not None and k[0] == toe[1]
        for a in sorted(ws) for b in sorted(ws)
        if a < b and raised(a) and raised(b) and CL._like_spelled(a, b)
        and CL.onset(a) != CL.onset(b))
    _counted("like-spelled raised-GOAT rhyme pairs of line-final words",
             len(raised_pairs))
    pair = raised_pairs[0]
    lines = [filler[6] + " " + pair[0], filler[7] + " " + pair[1], *rich]
    res = R.whole_vocabulary_pairs(lines, eng)
    asked = set(n for v in res.values() for n in v) | set(res.refused) \
        | set(n for v in res.undecided.values() for n in v)
    check("whole_vocabulary_pairs answers or reports EVERY schema — a "
          "refusal is listed by name, never dropped",
          all(n in asked or not isinstance(R.line_pairs_for(
              R.REGISTRY[n], R.build_stream(lines, eng)), R.Refusal)
              for n in R.REGISTRY)
          and all(isinstance(v, R.Refusal) for v in res.refused.values()),
          f"{len(res.refused)} refused by name")
    # 2026-10-30 (M-322), STANDING RULE 5: cold/bold now also read with the
    # toe vowel (K OE1 L D), so perfect rhyme, assonance and homoioteleuton
    # are UNDECIDED across the readings and hold under one whole reading;
    # was `set(res.get((1, 2), ()))` alone. What the pair stands in is what
    # it holds plus what its readings resolve.
    several, banned = [], []
    for a, b in raised_pairs:
        R._WVP_MEMO.clear()
        got = R.whole_vocabulary_pairs([filler[6] + " " + a,
                                        filler[7] + " " + b], eng)
        held = set(got.get((1, 2), ())) | set(got.resolve_readings(
            (1, 2), got.undecided.get((1, 2), ()))[0])
        if not {"perfect rhyme", "assonance", "consonance"} <= held:
            several.append((a, b, sorted(held)))
        if "homoioteleuton" not in held:
            banned.append((a, b, sorted(held)))
    check("...and every raised-GOAT pair stands in several schemas at once: "
          "perfect rhyme, assonance, consonance",
          bool(raised_pairs) and not several,
          f"{len(raised_pairs)} pairs read; {len(several)} fail: "
          f"{several[:3]}")
    check("...including a forbidden or deprecated one — banning is a "
          "separate layer from standing in a relation",
          bool(raised_pairs) and not banned
          and R.REGISTRY["homoioteleuton"].normative == "forbidden",
          f"{len(raised_pairs)} pairs read; {len(banned)} fail: "
          f"{banned[:3]}")
    wst = R.whole_vocabulary_pairs(["Y gŵr wrth y dŵr a'i dyrau",
                                    "Mae'r ferch yn wych"], cym)
    check("...under the PHONOLOGY'S OWN language (cym here, never a "
          "hard-coded eng), with line-level figures on `.lines`",
          "cynghanedd sain" in wst.lines.get(1, ()), str(wst.lines))
    R._WVP_MEMO.clear()

    # -- THE PLANNER NO LONGER DRAWS, so nothing keeps a draw pool.
    check("no draw pool survives: DRAWABLE_SCHEMAS and its derivation are "
          "gone, and the feasibility traits cover every registry schema",
          not hasattr(R, "DRAWABLE_SCHEMAS")
          and not hasattr(R, "derive_drawable_schemas")
          and set(R.planning_traits()) == set(R.REGISTRY))
    check("audibility is read over a pair's relation SET",
          R.audible_relations(["assonance", "perfect rhyme", "RHYME"])
          == ("perfect rhyme",))


# ---------------------------------------------------------------------------
# X12. A LONG LINE'S TOKEN FIGURES ARE SEARCHED, NOT ENUMERATED (2026-11-12)
# ---------------------------------------------------------------------------

def test_a_token_figure_search_is_the_exhaustive_answer():
    """X12. `_token_figures` finds the sain figures of a line by search, and
    what it returns is what reading every ordered tuple returns (#851).

    A line may now be 512 characters. Reading every ordered tuple of a line's
    words, and evaluating each tuple's edges afresh, cost an 80-word line
    1.6 million four-word tuples and 40 seconds a call; a 100-word line, 80.
    The claims: (a) the search's answer is the exhaustive one -- the same
    tuples in the same order, with the same edges and verdicts -- on lines
    that hold each of the four figures, lines that hold none, a repeated
    word, and a word whose span cannot be read; (b) on a line of 112 words
    or more no two words are evaluated twice for one edge, COUNTED, not
    timed.
    """
    print("\nX12. a line's token figures: the search returns the exhaustive "
          "answer, and evaluates a pair of words once per edge")
    import itertools
    from quality.phonology import get as _get
    shapes = [R.REGISTRY[n] for n in R.TOKEN_MEMBER_SHAPES]

    def spans_of(sch, li, ta, tb, stream):
        got = []
        for rule, ti in ((sch.spans[0], ta), (sch.spans[-1], tb)):
            try:
                found = list(R._spans_at(rule, stream,
                                         stream.tokens.get((li, ti), ()),
                                         f"L{li}.T{ti}"))
            except R.NoReferent:
                found = []
            got.append(found[0] if found else None)
        return got

    def exhaustive(schema, stream):
        """The definition, read off one ordered tuple at a time."""
        defs = [(ai, bi, R._token_edge_schema(lab, schema))
                for ai, bi, lab in schema.figure.edges]
        by_line, out = {}, []
        for (li, ti), ids in stream.tokens.items():
            if ids:
                by_line.setdefault(li, []).append(ti)
        for li in sorted(by_line):
            for members in itertools.combinations(sorted(by_line[li]),
                                                  schema.figure.nodes):
                edges, values = [], []
                for ai, bi, (sch, extra) in defs:
                    sa, sb = spans_of(sch, li, members[ai], members[bi],
                                      stream)
                    if sa is None or sb is None:
                        values.append(None)
                        continue
                    e = R.evaluate(sch, sa, sb, stream)
                    v = False if e is None else e.verdict
                    if extra is not None and v is not False \
                            and not extra(sa, sb, stream):
                        v = False
                    values.append(v)
                    if v is False:
                        break
                    edges.append(dataclasses.replace(e, schema=schema.name,
                                                     verdict=v))
                if R.tri_and(values) is not False:
                    out.append((li, (li + 1,), members, edges,
                                R.tri_and(values)))
        return out

    def searched(schema, stream):
        return [(li, e.members, e.tokens, list(e), v)
                for li, e, v in R._token_figures(schema, stream)]

    # TYPED→DRAWN 2026-12-11 (owner: "figure out how"): ~~six typed English
    # drafts: "old eight ate in arms" / "the cat sat by the door", "a dog
    # delivered log today" / "the cat combined that kind", "he delivered a
    # deliberate determined defeat to the deceit", "she said the red bread
    # fed the dead ... ahead", "la la la la la la la la la la", and "a" / ""
    # / "an owl" / "ate eight apples in arms on ice"~~. Each is GENERATED by
    # the rule it showed; the Welsh drafts are the edition's and stay.
    #   sain lafarog, x y z: every triple of `_sain_lafarog_triples()`, one
    #     line each (a homophone x ~ y settles; a homograph y is undecided
    #     over its readings, as the typed `ate` was).
    #   sain gadwynog, r1 a1 r2 a2: eight drawn line-final rhyme pairs
    #     (`CL.draw_word_pairs`, "rhyme") interleaved with eight drawn
    #     alliterating pairs ("alliteration"), one line each; with the pair
    #     unlike in onset and vowel, most hold no other figure.
    #   a repeated word: the first drawn alliterating word, ten times.
    #   short lines and a blank line: a homophone triple's x; a blank line;
    #     x y; and x y z followed by the next four words of the homophone
    #     triples, in their order, a line of seven vowel-initial words.
    #   the unread case below: four drawn carrier words, then a homophone
    #     triple, so x is token 4 and stands in a figure.
    homophones, homographs = _sain_lafarog_triples()
    rhymes = CL.draw_word_pairs(8, "relations/x12/odl", "rhyme")
    alliterating = CL.draw_word_pairs(8, "relations/x12/alliteration",
                                      "alliteration")
    print(f"        drawn: {rhymes} / {alliterating} ({CL.said()})")
    x, y, z = homophones[0]
    vowel_words = list(dict.fromkeys(w for t in homophones for w in t))
    carriers = DB.meter_words(4, "1", "relations/x12/carriers")
    unread_case = [" ".join([*carriers, x, y, z])]
    unread_at = len(carriers)
    cases = [
        ("cym", ["Y gŵr wrth y dŵr a'i dyrau", "Mae'r ferch yn wych"]),
        ("cym", ["Y marchog dyledog daid", "Y marchog blodeuog blaid"]),
        *[("eng", [" ".join(t)]) for t in homophones + homographs],
        *[("eng", [f"{r1} {a1} {r2} {a2}"])
          for (r1, r2), (a1, a2) in zip(rhymes, alliterating)],
        ("eng", [" ".join([alliterating[0][0]] * 10)]),
        ("eng", [x, "", f"{x} {y}", " ".join(
            [x, y, z, *[w for w in vowel_words if w not in (x, y, z)][:4]])]),
        ("eng", unread_case),
    ]
    differing, held, verdicts, tuples = [], set(), set(), 0
    for lang, lines in cases:
        st = R.build_stream(lines, _get(lang), declaration={"language": lang})
        for sch in shapes:
            want, got = exhaustive(sch, st), searched(sch, st)
            tuples += len(want)
            if want != got:
                differing.append((sch.name, lines[0]))
            if want:
                held.add(sch.name)
            verdicts |= {v for *_rest, v in want}
    check("the search returns the exhaustive answer -- tuples, order, edges "
          "and verdicts -- and the lines compared hold every one of the four "
          "figures, some settled and some undecided",
          not differing and held == set(R.TOKEN_MEMBER_SHAPES)
          and verdicts == {True, None},
          f"{tuples} figure(s) over {len(cases)} draft(s); differing "
          f"{differing}; held {sorted(held)}; verdicts {verdicts}")

    # A word whose span cannot be read leaves its edges unanswered (None),
    # not failed: the tuple survives undecided. Blank one word for both sides.
    st = R.build_stream(unread_case, _get("eng"),
                        declaration={"language": "eng"})
    real_spans = R._spans_at

    def unread(rule, stream, ids, origin):
        return [] if origin == f"L0.T{unread_at}" else real_spans(
            rule, stream, ids, origin)
    R._spans_at = unread
    try:
        blank = [(exhaustive(s, st), searched(s, st)) for s in shapes]
    finally:
        R._spans_at = real_spans
    through = [t for want, _got in blank for t in want if unread_at in t[2]]
    check("...and with one word unreadable: its tuples survive undecided, "
          "the same in both",
          all(want == got for want, got in blank) and through
          and all(t[4] is None for t in through),
          f"{len(through)} tuple(s) through the unread word")

    # Too big for a whole-population pass (2026-12-11): claim (a) over every
    # readable sung line, 201,122 lines, about 1,360 s measured (its longest
    # lines alone, 13 words or more, 1,859 lines, about 104 s). It keeps the
    # drafts above, generated by rule since 2026-12-11.

    # (b) COUNTED. At least 112 words in at most 512 characters: a legal
    # line.
    # DRAWN 2026-12-10 (typed words, round 3): ~~a typed 112-word line of
    # short words~~. Drawn readable lines of short words, their words joined
    # in draw order while the line stays within 512 characters; the word
    # count is read off the line by plain spelling. Every word's readings
    # have one length, in `cmudict.dict` and in the reader's lexicon with its
    # accent alternates (`Lexicon.pronunciation_variants`, as X9g draws), so
    # the phonology reads it: a word whose readings differ in length is left
    # out of its stream by design (M-324).
    short = CL.filter_from("6-14", is_readable=True)

    def one_length(w):
        return len({sum(1 for p in r if p[-1].isdigit())
                    for r in [*_readings()[w],
                              *_lex().pronunciation_variants(w)]}) == 1
    long_words = []
    for line in CL.lines(60, "relations/x12/long", lambda l: short(l) and (
            sum(map(len, CL.words_of(l))) <= 3 * len(CL.words_of(l)))
            and all(one_length(w) for w in CL.words_of(l))):
        if len(" ".join(long_words + CL.words_of(line))) <= 512:
            long_words += CL.words_of(line)
    long_line = " ".join(long_words)
    if len(long_words) < 112:
        raise AssertionError(f"PREMISE: the drawn long line holds 112 words "
                             f"or more; it holds {len(long_words)} "
                             f"({CL.said()})")
    st = R.build_stream([long_line], _get("eng"),
                        declaration={"language": "eng"})
    words = len([1 for (_li, _ti), ids in st.tokens.items() if ids])
    pairs = words * (words - 1) // 2
    real_evaluate, calls, found = R.evaluate, {}, 0

    def counting(schema, a, b, stream, *rest):
        key = (schema.name, schema.spans, a.idx, b.idx)
        calls[key] = calls.get(key, 0) + 1
        return real_evaluate(schema, a, b, stream, *rest)
    R.evaluate = counting
    try:
        spent = []
        for sch in shapes:
            calls.clear()
            found += len(R._token_figures(sch, st))
            spent.append((sch.name, sum(calls.values()), len(calls),
                          len(sch.figure.edges) * pairs))
    finally:
        R.evaluate = real_evaluate
    check("on a line of 112 words or more each edge evaluates a pair of "
          "words at most once, where the exhaustive reading visits every "
          "tuple",
          len(long_line) <= 512 and words == len(long_words) and found > 0
          and all(0 < n == distinct <= bound
                  for _name, n, distinct, bound in spent)
          and words * (words - 1) * (words - 2) // 6 > 10 * max(
              bound for *_rest, bound in spent),
          f"{words} words, {found} figure(s); per figure (evaluations, "
          f"distinct, bound) {[s[1:] for s in spent]}; three-word tuples "
          f"{words * (words - 1) * (words - 2) // 6}")


def test_a_refused_pair_names_its_word_and_its_clause():
    """A PAIR THE RULE REFUSES SAYS WHY (2026-11-15, a 100-line song on a
    drawn plan).

    Two answers gave a writer nothing to act on. A pair was left UNJUDGED
    because one bound word lacks the place its type reads, and the report
    said "a member the phonology refuses, or an indeterminate classification"
    and listed that line's two-reading words. A pair FAILED its rule and the
    report named the rule and no clause of it. `pair_unanchored_any` names
    the member and `pair_failed_parts_any` the parts that say no, the grader
    says both back in the brief's own words (`plan.span_read_words`,
    `plan.failed_clauses`), and the unanchored member travels as data on the
    finding. No pair below is chosen: the words are drawn by seed, and every
    registry row that binds one word per member is asked.
    """
    print("\na refused pair names its word and its clause")
    import json
    import random
    import subprocess
    import tempfile
    from quality import plan as PL
    from quality.revise import relation_phonology_for
    lex = lh.Lexicon()
    phon = relation_phonology_for(lex)
    names = list(R.REGISTRY)
    rows = [n for n in names if R.pair_bindable(R.REGISTRY[n])
            and R.pair_scope_representable(R.REGISTRY[n])]
    stray = []
    for n in rows:
        sch = R.REGISTRY[n]
        rule = PL.type_rule(sch)
        parts = ([("channel", i) for i, c in enumerate(sch.channels)
                  if c.required]
                 + ([("unmatched",)] if sch.unmatched != "exclude" else [])
                 + [("identity", i) for i in range(len(sch.identity))])
        stray += [(n, p) for p in parts
                  if PL.failed_clauses(sch, [p])[0] not in rule]
        stray += [(n, var) for var, r in (("P", sch.spans[0]),
                                          ("Q", sch.spans[-1]))
                  if not PL._span_words(r, var).endswith(PL.span_read_words(r))]
    check(f"every part of all {len(rows)} one-word-per-member rows is said "
          "back in a clause of that row's own rule, and each member's place "
          "in the brief's own words", bool(rows) and not stray, stray[:4])

    # Too big for a whole-population pass (2026-12-11): every ordered pair
    # of the lexicon's words of three to nine letters, 9.5e9 pairs (97,501
    # words), 35 ms a pair measured (its successor pairs alone, 97,500, about
    # 3,444 s). It keeps its seeded draw.
    rng = random.Random(20261115)
    words = sorted(w for w in lex.entries if w.isalpha() and 3 <= len(w) <= 9)
    draws = [(rng.choice(words), rng.choice(words)) for _ in range(12)]
    lacking, failing, unnamed, judged = [], [], [], []
    for a, b in draws:
        lines = [c.format(w=w) for c, w in zip(lh._SCREEN_CARRIERS, (a, b))]
        stream = R.build_stream(lines, phon, declaration={"language": "eng"})
        build = R.cached_builder(lambda ph, lines=lines: R.build_stream(
            lines, ph, declaration={"language": "eng"}))
        for n in rows:
            sch = R.declared_token_schema(R.REGISTRY[n])
            ans, _ = R.pair_satisfies_any(sch, stream, (0, -1), (1, -1), build)
            if isinstance(ans, R.Refusal):
                continue
            un = R.pair_unanchored_any(sch, stream, (0, -1), (1, -1), build)
            if un:
                lacking.append((n, a, b, un))
                if ans is not None:
                    judged.append((n, a, b, ans))
            if ans is False:
                parts = R.pair_failed_parts_any(sch, stream, (0, -1), (1, -1),
                                                build)
                (failing if parts else unnamed).append((n, a, b, parts))
    check(f"a member that supplies no span is never a judged pair "
          f"({len(lacking)} drawn case(s) over "
          f"{len({x[0] for x in lacking})} row(s))",
          bool(lacking) and not judged, judged[:3])
    check(f"every plain no names at least one part that says no "
          f"({len(failing)} drawn case(s) over "
          f"{len({x[0] for x in failing})} row(s), {len(unnamed)} unnamed)",
          len({x[0] for x in failing}) > len(rows) // 2 and not unnamed,
          unnamed[:3])

    def graded(n, a, b):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as fh:
            fh.write("".join(c.format(w=w) + "\n"
                             for c, w in zip(lh._SCREEN_CARRIERS, (a, b))))
        try:
            p = subprocess.run(
                [sys.executable, "lyric_harness.py", "--no-instance-evidence",
                 "brief", fh.name, "--groups=1.endword,2.endword",
                 "--group-types=" + json.dumps(
                     [{"group": 1, "type": names.index(n)}])],
                cwd=os.path.dirname(os.path.abspath(lh.__file__)),
                capture_output=True, text=True, timeout=600)
        finally:
            os.unlink(fh.name)
        rec = [json.loads(x.split("lyric result: ", 1)[1])
               for x in p.stdout.splitlines() if "lyric result: " in x]
        return (rec[-1].get("findings") or []) if rec else []

    said = None
    for n, a, b, un in lacking[:4]:
        notes = [f for f in graded(n, a, b)
                 if f["code"] == "SCHEME_UNREADABLE"
                 and (f.get("subject") or [""])[0] == "unanchored_member"]
        if notes:
            said = (n, a, b, un, notes[0])
            break
    ok = False
    if said:
        n, a, b, un, note = said
        want = [x for m, rule in un
                for x in (m + 1, (a, b)[m], PL.span_read_words(rule))]
        ok = (note["subject"][1:] == want
              and all(PL.span_read_words(rule) in note["evidence"]
                      and repr((a, b)[m]) in note["evidence"]
                      for m, rule in un)
              and "change the word" in note["evidence"])
    check("the grader says it: the unjudged pair's note names the line, the "
          "word and the place its type reads, as data and in the sentence",
          ok, said and (said[0], said[4]["subject"], said[4]["evidence"][:160]))

    said = None
    for n, a, b, parts in failing[:4]:
        notes = [f for f in graded(n, a, b)
                 if f["code"] == "SCHEME_VIOLATION"
                 and "it fails: " in f["evidence"]]
        if notes:
            said = (n, notes[0]["evidence"])
            break
    ok = False
    if said:
        n, evidence = said
        tail = evidence.split("it fails: ", 1)[1].split(" (score ", 1)[0]
        rule = PL.type_rule(R.declared_token_schema(R.REGISTRY[n]))
        left = tail
        for clause in sorted(rule, key=len, reverse=True):
            left = left.replace(clause, "")
        ok = bool(tail) and not left.strip("; ")
    check("...and the failed pair's finding names the clause(s) it fails, "
          "each one a clause of that row's own rule",
          ok, said and (said[0], said[1][:260]))


def test_a_word_said_once_is_not_said_twice():
    """EPANALEPSIS NEEDS THE WORD TWICE (2026-12-07). The figure is a line
    that opens and closes on one word. Its head span (the line's first
    syllable) and its end span (the line's last word) were free to overlap,
    so a line of ONE word of two or more syllables held it: both spans sat
    on that word, and a word agrees with itself. MEASURED before the fix:
    11 of 40 drawn one-word lines were reported true, and every one of the
    11 was a word of two or more syllables. The row now requires its two
    spans to share no syllable (`Placement("spans_disjoint")`).

    NO LINE HERE IS CHOSEN. Words and lines are drawn by seed from the staged
    English collection. The pools keep a word only when every reading the
    dictionary gives it has the same number of syllables, so the merged
    stream reads it (a word whose readings differ in length is left out of
    that stream by design, M-324). The one-word lines are drawn words of
    two or more syllables; the repeated lines are drawn lines with their
    first word said again at their end. What the figure must answer follows
    from those two edits, never from the words.
    """
    print("\nepanalepsis needs the word twice")
    import collections
    from quality import corpus_lines as CL
    from quality import phonology as PH
    phon = PH.get("eng")
    shipped = R.REGISTRY["epanalepsis"]
    # The row as it stood before the fix: the same row with the new
    # placement taken off, so the premise below is asked of the defect.
    before = dataclasses.replace(shipped, placement=tuple(
        p for p in shipped.placement if p.kind != "spans_disjoint"))

    counts = collections.defaultdict(set)
    with open(os.path.join(HERE, "..", "cmudict.dict"),
              encoding="utf-8") as f:
        for raw in f:
            parts = raw.split("#")[0].split()
            if len(parts) < 2 or raw.startswith(";;;"):
                continue
            counts[re.sub(r"\(\d+\)$", "", parts[0]).lower()].add(
                sum(1 for p in parts[1:] if p[-1].isdigit()))

    def one_length(word, at_least=1):
        n = counts.get(word.lower())
        return bool(n) and len(n) == 1 and min(n) >= at_least

    def instances(schema, texts):
        st = R.build_stream(list(texts), phon,
                            declaration={"language": "eng"})
        got = R.realise(schema, st, keep="all")
        got = [] if isinstance(got, R.Refusal) else list(got)
        return st, got

    # WHOLE POPULATION 2026-12-11 (owner: "wherever possible"): ~~twelve
    # drawn words, `CL.draw_words(12, "test_relations/epanalepsis-one-word",
    # where=lambda w: one_length(w, at_least=2))`~~. Every plain dictionary
    # word whose readings all have the same number of syllables, two or
    # more, each a one-word line, read in streams of twelve lines as the
    # draw was.
    words = [w for w in _plain_words() if one_length(w, at_least=2)]
    _counted("plain words of one reading length, two syllables or more",
             len(words))
    kept, unread_words, not_held, holds = 0, [], [], []
    for at in range(0, len(words), 12):
        chunk = words[at:at + 12]
        st, old = instances(before, chunk)
        unread = {li for li, _, _ in st.unreadable}
        unread_words += [chunk[li] for li in sorted(unread)]
        held = {st.units[i.a.idx[0]].line for i in old
                if i.verdict is True and set(i.a.idx) & set(i.b.idx)}
        kept += len(chunk) - len(unread)
        not_held += [chunk[li] for li in range(len(chunk))
                     if li not in unread and li not in held]
        _, new = instances(shipped, chunk)
        holds += [(chunk[st.units[i.a.idx[0]].line], i.verdict)
                  for i in new if i.verdict is not False]
    print(f"          passed over, the stream does not read the word: "
          f"{len(unread_words)} {unread_words[:6]}")
    check(f"CONTROL: under the row as it stood, every one-word line of two "
          f"or more syllables held the figure on one word "
          f"({kept - len(not_held)} of {kept})",
          kept > 0 and not not_held, not_held[:4])
    check("no one-word line holds epanalepsis now, true or undecided",
          kept > 0 and not holds, holds[:4])

    # Too big for a whole-population pass (2026-12-11): every plain readable
    # sung line of three words or more whose first word has one reading
    # length, its first word said again at its end, 162,915 lines, 159 s
    # measured. It keeps its seeded draw.
    drawn = CL.lines(12, "test_relations/epanalepsis-repeated",
                     lambda line: (CL.filter_from(plain=True,
                                                  is_readable=True)(line)
                                   and len(CL.words_of(line)) >= 3
                                   and one_length(CL.words_of(line)[0])))
    repeated = [line.rstrip(" ,.;:!?") + " " + line.split()[0]
                for line in drawn]
    st, got = instances(shipped, repeated)
    # The figure reads the line's first and last word only, so a line is
    # passed over when the stream leaves either of THOSE out.
    unread = {li for li, ti, _ in st.unreadable
              if ti in (0, len(st.lexical_tokens[li]) - 1)}
    kept = [li for li in range(len(repeated)) if li not in unread]
    for li in sorted(unread):
        print(f"          passed over (draw seed {CL.seed()}): "
              f"{repeated[li]!r}: the stream does not read its repeated "
              f"word")
    held = {st.units[i.a.idx[0]].line for i in got
            if i.verdict is True and not set(i.a.idx) & set(i.b.idx)}
    check(f"a drawn line with its first word said again at its end still "
          f"holds the figure, on two words ({len(held)} of {len(kept)})",
          len(kept) >= 8 and held == set(kept),
          [repeated[li] for li in kept if li not in held][:4])


if __name__ == "__main__":
    test_inventory()
    test_p0_unreadable_final_token()
    test_p1_required()
    test_p3_forall()
    test_p4_identity_resource()
    test_p5_token_identity()
    test_p6_present_vs_absent()
    test_p7_project()
    test_p8_stanza()
    test_p14_identity_partition()
    test_p15_unmatched_vocabulary()
    test_build_stream_is_linear()
    test_sequence_predicates_are_implemented()
    test_head_anchored_relations_are_reachable()
    test_refusal_is_not_false()
    test_refusal_names_every_missing_capability()
    test_poet_is_an_alt_surface()
    test_unprovidable_is_declared_and_measured()
    test_rhyme_constraints_unreadable_nucleus()
    test_traditions()
    test_tradition_provenance()
    test_null_module()
    test_known_open_defects()
    test_inert_command_runs_and_can_fail()
    test_relation_report_renderer_runs()
    test_caesura_layer_reconciled()
    test_printed_caesura_reads_none_of_welsh()
    test_a_leonine_member_on_the_first_word_is_a_sub_span()
    test_whole_halves_still_meet_at_one_cut()
    test_a_leonine_member_names_what_its_anchor_stood_on()
    test_refrain_tail_documented_call_was_impossible()
    test_vacuous_frame_is_not_a_null()
    test_orthography_surface_is_declarable()
    test_frequency_refusal_is_measured_against_the_shipped_tables()
    test_the_judge_memo_answers_identical_calls_only()
    test_a_schema_subset_is_the_full_answer_restricted()
    test_a_settled_question_has_the_full_answer()
    test_a_remembered_reading_answer_is_the_computed_one()
    test_a_pair_local_answer_is_keyed_on_its_two_lines()
    test_a_whole_song_schema_is_asked_last()
    test_a_remembered_edge_is_the_evaluated_one()
    test_the_pair_guard_refuses_before_it_evaluates()
    test_every_schema_judges_and_no_differ_only_excludes()
    test_a_token_figure_search_is_the_exhaustive_answer()
    test_a_refused_pair_names_its_word_and_its_clause()
    test_a_word_said_once_is_not_said_twice()
    print("=" * 66)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING:")
        for f in FAILURES:
            print(f"  - {f}")
        sys.exit(1)
    print("all relations regressions pass")
