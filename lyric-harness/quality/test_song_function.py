#!/usr/bin/env python3
"""Regressions for SECTION FUNCTION, the hook, repetition-with-variation, and
the A-1 refrain notation. `MISSING.md` A-1, A-2, D-1, D-2, D-3.

WHAT THIS FILE IS FOR

Three gaps, and they were one gap. `Section` had `name, bars, meter,
start_bar` and `name` was a free string, so nothing could ask whether a chorus
returns, whether a bridge contrasts, or where a hook lands. `compare_returns`
had no ancestor at all: a chorus that came back with one word changed was
neither the same line nor a different one, and there was no third answer.

THE STANDARD (doctrine 37). The load-bearing tests here are not fixtures. They
are `corpus/song/`. A representation that cannot hold what is already staged
is not finished, so section 6 runs the whole corpus, and section 7 builds the
two return shapes the gap register named as evidence (a chorus rewritten with
its rhyme partition kept, and one held at its first and last lines) from
drawn blocks and reads them through the block reader.

NO LINE IS CHOSEN BY HAND (the owner's rule). No line, block or song this file
reads is named by file and row, cited, or typed. Each one is a seeded draw
over the staged English collection (`quality/corpus_lines.py`; the seed is
`LYRIC_DRAW_SEED`, printed once when this module loads), taken from a pool
that a rule stated in this file builds over the staged rows. A check that
needs every member of such a pool reads them all; the rule still names no
row. Every expected answer is computed by this file's own rule from what was
drawn, never by the module under test, and no draw is passed over for the
answer the check tests. Where the collection holds too few of a shape, the
shape is built from drawn lines by a stated edit, and the comment there says
so. The sweeps of sections 6, 9 and 10 read every line of every staged file
and pick nothing. Checks decided by the lines of other languages alone were
deleted, not converted, by the owner's ruling that those tests go; each place
says so. The whole-collection census pins, which count every language, stay.

Run: python3 quality/test_song_function.py
"""

import functools
import glob
import json
import os
import random
import re
import sys
import collections
import tempfile
from fractions import Fraction as F

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

from lyric_harness import is_apparatus_line as G_APPARATUS         # noqa: E402
from quality import grid as G                                      # noqa: E402
from quality import schemes as S                                   # noqa: E402
from quality import corpus_lines as CL  # noqa: E402
from quality.fixtures import drawn_blueprints as DB  # noqa: E402

#: The seed every draw below is keyed by, printed once so a failure can be
#: replayed with the same lines.
print(f"song-function draws: {CL.said()}")

FAILURES = []
CORPUS = os.path.join(ROOT, "corpus", "song")


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _raises(fn, exc=Exception):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


# ---------------------------------------------------------------------------
# the session's own song, with functions DECLARED (never parsed from names)
# ---------------------------------------------------------------------------

#: The blueprint's section NAMES, and the functions a human declares for them.
#: This mapping lives in the TEST, not in the library, and that is the point:
#: `grid.py` contains no table from name strings to functions, because such a
#: table is the error this cell exists to avoid.
DECLARED = {"verse1": "verse", "pre": "prechorus", "chorus": "chorus",
            "verse2": "verse", "bridge": "bridge", "chorus2": "chorus",
            "outro": "outro"}


#: The bar-grid song those names belong to. DRAWN (the owner's rule of
#: 1 Dec 2026: no written lines in tests or their sample files): its
#: structure is declared in `quality/fixtures/drawn_blueprints.py` and every
#: word is a seeded draw from the song collection.
BAR_GRID_SONG = DB.song()


def _bare(line):
    """A drawn line as its words alone: lower case, no punctuation."""
    return " ".join(CL.words_of(line))


def _plain_line(lo, hi, taken=()):
    """-> a `where` for a plain sung line of `lo` to `hi` words, each word
    read by the dictionary in one way only, with no apostrophe, that is none
    of `taken`."""
    plain = CL.filter_from(f"{lo}-{hi}", plain=True)
    return lambda l: (plain(l) and "'" not in l and DB.one_reading(l)
                      and _bare(l) not in taken)


def _new_words(n, tag, used):
    """-> n drawn words, one reading each, none of them in `used`."""
    return [d["word"] for d in CL.draw_words(
        n, tag, where=lambda w: w not in used and DB.one_reading(w))]


#: A drawn line of six words. A helper below builds sections whose every
#: line is this line and a number, so the sections measure alike.
SIX_WORDS = _bare(CL.lines(1, "song-function/six-words",
                           where=_plain_line(6, 6))[0])


def scene_song(declare=True):
    bp = BAR_GRID_SONG
    secs = [G.Section(
        name=s["name"], bars=s["bars"], start_bar=s["start_bar"],
        meter=G.Meter(s["meter"]["beats"], s["meter"]["unit"],
                      tuple(s["meter"]["groups"])),
        function=DECLARED[s["name"]] if declare else G.UNDECLARED)
        for s in bp["sections"]]
    lines = [G.Line(text=l["text"], bar=l["bar"], beat=F(str(l["beat"])),
                    duration=F(str(l["duration"])), section=l["section"])
             for l in bp["lines"]]
    return G.Song(sections=secs, lines=lines, title=TITLE)


_KEY = [None]


def key():
    if _KEY[0] is None:
        _KEY[0] = G.rime_cmudict()
    return _KEY[0]


# ---------------------------------------------------------------------------
# THIS FILE'S OWN READING OF THE STAGED ROWS. Every pool below is built by a
# rule stated here over the raw rows of the English song files
# (`CL.collection`), never by the block reader under test
# (`grid.read_marked_songs`), so no pool agrees with the reader by being it.
# ---------------------------------------------------------------------------

#: A mark row: a row that opens on a bracketed mark (`[VERSE 2]`), the
#: collection's printed convention for opening a block.
_MARK_ROW = re.compile(r"^\[([^\]]*)\]")
_MARK_WORD = re.compile(r"[A-Za-z][A-Za-z-]*")
_MARK_INDEX = re.compile(r"(\d+)\s*$")
#: The four printed words whose blocks the sweeps of sections 6 and 10 pair,
#: each with the function it names.
_FUNCTION_WORD = {"VERSE": "verse", "CHORUS": "chorus", "BURDEN": "burden",
                  "REFRAIN": "refrain"}
#: A printed pointer: a line that ends on `&c.` or `etc.`, italic marks
#: aside and with nothing after it but closing quotes or punctuation, stands
#: for a block it does not print. One followed by a closing bracket closes an
#: editor's note, so it is the editor's abbreviation and points at no block.
_POINTER = re.compile(r"(?:&c|\betc)\.?[\s\"'”’.,;:!?]*$", re.I)


def _pointer(line):
    """True when the line ends on a printed pointer (`_POINTER`)."""
    return bool(_POINTER.search(line.replace("_", "")))


@functools.lru_cache(maxsize=None)
def _rows(name):
    """-> the rows of the English song file `name`, as the file holds them."""
    with open(os.path.join(CL.SONG_DIR, name), encoding="utf-8") as fh:
        return tuple(fh.read().split("\n"))


@functools.lru_cache(maxsize=None)
def _raw_songs(name):
    """-> ({"title_row", "title", "blocks"}, ...): the songs of one English
    song file, by this file's rule. A row that begins `--- TITLE:` opens a
    song and is its title. Any other row that begins `---` or `#`, and a
    blank row, is no line. A mark row opens a block, which keeps its row,
    its mark, the mark's printed word in capitals and its trailing number (1
    when it carries none). Every other row is a sung line of the block above
    it, unless it opens `[` (a stage direction with no closing bracket)."""
    songs = []
    for number, row in enumerate(_rows(name), 1):
        text = row.strip()
        if row.startswith("--- TITLE:"):
            songs.append({"title_row": number, "title": row, "blocks": []})
            continue
        if not songs or not text or text.startswith(("#", "---")):
            continue
        mark = _MARK_ROW.match(text)
        if mark:
            word = _MARK_WORD.match(mark.group(1).strip())
            index = _MARK_INDEX.search(mark.group(1))
            songs[-1]["blocks"].append({
                "row": number, "mark": mark.group(1),
                "word": word.group(0).upper() if word else "",
                "index": int(index.group(1)) if index else 1, "lines": []})
        elif songs[-1]["blocks"] and not text.startswith("["):
            songs[-1]["blocks"][-1]["lines"].append(text)
    return tuple(songs)


def _draw_from(pool, k, tag):
    """-> k members of `pool` ({file: [member, ...]}): files drawn without
    replacement, then one member of each, keyed by (seed, tag) over the
    sorted files, so no file's size weighs on the draw."""
    rng = random.Random(f"{CL.seed()}/{tag}")
    return [(name, rng.choice(pool[name]))
            for name in rng.sample(sorted(pool), k)]


# ---------------------------------------------------------------------------


def test_function_is_declared_and_never_inferred():
    print("\n1. FUNCTION IS A DECLARED COORDINATE (D-1)")
    check("the vocabulary is declared in one place and is enumerable",
          len(G.SECTION_FUNCTIONS) >= 15
          and {"verse", "chorus", "prechorus", "bridge", "intro", "outro",
               "refrain", "hook", "tag"} <= set(G.SECTION_FUNCTIONS),
          f"{len(G.SECTION_FUNCTIONS)} functions: "
          f"{', '.join(sorted(G.SECTION_FUNCTIONS))}")
    # RESTATED 2026-08-18: the fixture was `middle8`, and the vocabulary
    # moved under it ON PURPOSE — `FunctionSpec.aliases` made the bridge
    # gloss's own middle-8 claim resolvable. The CLAIM this check makes
    # (unknown raises, no fallback to verse) is unchanged; the fixture is
    # now a name no tradition claims, and the old fixture is the positive
    # control pinning the alias.
    check("an unknown function RAISES rather than falling back to verse",
          _raises(lambda: G.Section("x", 4, function="vibes"),
                  G.UnknownFunction),
          "the move check_cynghanedd made for `language` (doctrine 45)")
    # RESTATED AGAIN 2026-08-28 (M-57): this check's fixture was
    # `Section("x", 4, function="middle8")` and its pass was the MEASURED
    # DEFECT — the door accepting a specialisation at bars=4 and storing
    # the genus, the differentia (bars == 8, the bridge gloss's own claim)
    # discarded. `middle8` is a Specialisation now, not an alias: at
    # bars=8 it resolves to the bridge spec AND keeps the declared name;
    # at bars=4 it REFUSES rather than silently widening. Both halves
    # pinned here so the door cannot drift back either way.
    s8 = G.Section("x", 8, function="middle8")
    check("...and `middle8` RESOLVES through the constructor to the bridge "
          "spec — a SPECIALISATION now, kept and checked (M-57)",
          s8.function == "bridge" and s8.specialised_as == "middle-eight")
    check("...and `middle8` at bars=4 REFUSES — the differentia is the "
          "claim, and this check's own pre-M-57 fixture was the defect",
          _raises(lambda: G.Section("x", 4, function="middle8"),
                  G.SpecialisationMismatch))
    check("THE ONE THAT MATTERS — a section NAMED 'chorus' is UNDECLARED",
          G.Section("chorus", 16).function == G.UNDECLARED
          and G.Section("chorus2", 16).function == G.UNDECLARED,
          "a name is not evidence. Inferring the function from the name is "
          "the same error as inferring a tradition from a schema's name, "
          "which this repo made and caught this week.")
    check("and UNDECLARED is not verse, and is distinguishable from it",
          G.UNDECLARED != "verse" and not G.Section("chorus", 16).declared)
    # REPINNED 2026-11-18 (stage 4 fix round, owner's ruling of 18 Nov
    # 2026): ~~("verbatim", "new words", "varied", "n/a")~~. "n/a" is gone,
    # and a row that is not asked about its returns holds "".
    check("every function carries a declared recurrence and return kind",
          all(s.recurrence in ("once", "returns", "open")
              and s.returns_as in ("verbatim", "new words", "varied", "")
              for s in G.SECTION_FUNCTIONS.values()))
    # RESTATED 2026-08-18, and the RULE this check states is UNCHANGED —
    # "claims live in the vocabulary with a gloss" — while its example
    # inverted: `middle-8 -> bridge` IS now such a claim, living on the
    # bridge row as `FunctionSpec.aliases` beside the gloss that had
    # argued it in prose since the row was written. What still refuses is
    # a synonym with NO row behind it.
    check("spelling variants normalise; row-declared aliases resolve; a "
          "claim with no row still refuses",
          G.as_function("PRE-CHORUS") == "prechorus"
          and G.as_function("middle-8") == "bridge"
          and _raises(lambda: G.as_function("the-good-bit"),
                      G.UnknownFunction),
          "`pre-chorus` is a spelling of `prechorus`; `middle-8 -> bridge` "
          "is a CLAIM and it lives in the vocabulary WITH a gloss, which "
          "is exactly where this check always said claims belong")


def test_the_questions_that_needed_a_function():
    print("\n2. THE QUESTIONS A WRITER ASKS, now askable")
    song = scene_song()
    prof = G.function_profile(song)
    check("the FORM is a run of functions, not of names",
          prof["form"] == ("verse", "prechorus", "chorus", "verse", "bridge",
                           "chorus", "outro"),
          str(prof["form"]) + "  — 'chorus' and 'chorus2' are ONE function "
          "with two instances, which no name string could say")
    check("'how many bars until the first chorus' (D-1's own example)",
          prof["bars_until_first_chorus"] == 5
          and prof["bars_until_first_prechorus"] == 4,
          f"{prof['bars_until_first_chorus']} bars, after a 4-bar verse and "
          f"a 1-bar pre-chorus")
    check("'does this song have a pre-chorus' (D-1's other example)",
          prof["has_prechorus"] is True and prof["has_hook"] is False)

    # M-101, RULED 2026-09-18 under the delegation: the profile's membership is
    # DERIVED from the vocabulary's declared `kind`, never a hand-written tuple.
    # This read `("chorus", "prechorus", "bridge", "hook")` -- four of
    # twenty-two names with no recorded reason, which is doctrine 58's unwritten
    # threshold, and it had already steered a plan through `--want=uses=bridge`.
    # These four checks are what a re-hardcoding has to get past. The last of
    # them is the one that matters: a tuple typed back in would have to happen
    # to equal the derivation, and the day the vocabulary gains a section it
    # would stop doing so.
    fns = G.profile_functions()
    check("the profile asks its two questions of EVERY function: `refrain` "
          "and `burden` are ordinary sections (owner ruling 2026-11-13) and "
          "no row carries a `kind` label any more",
          "burden" in fns and "refrain" in fns
          and not hasattr(G.SECTION_FUNCTIONS["refrain"], "kind"),
          f"{len(fns)} names")
    check("the derivation is a SUPERSET of the four it replaced, so every "
          "banked predicate keeps working",
          {"chorus", "prechorus", "bridge", "hook"} <= set(fns),
          "including `bridge`, whose own recurrence is "
          f"{G.SECTION_FUNCTIONS['bridge'].recurrence!r} -- the fact that the "
          "shipped four were never 'the sections that come back'")
    check("the membership is READ, not typed: it equals the vocabulary's own "
          "rows",
          fns == tuple(sorted(G.SECTION_FUNCTIONS)),
          "red the day a tuple is hardcoded back in, or a section is added to "
          "the vocabulary and the profile stops asking about it")
    for fn in fns:
        assert f"has_{fn}" in prof and f"bars_until_first_{fn}" in prof, fn

    f, r, rets = G.return_findings(song, "chorus", rhyme_key=key())
    codes = {x.code for x in f}
    check("does the chorus hold ONE length and ONE meter across returns?",
          not (codes & {"RETURN_LENGTH_DRIFT", "RETURN_METER_DRIFT"}),
          "both instances are 16 bars of 4/4")
    check("does it land in the SAME METRIC POSITION each time?",
          "RETURN_SLOT_DRIFT" not in codes
          and rets[0][2].tune_slot_preserved is True,
          "identical (bar-offset, beat, duration) profile across both "
          "returns — the tune slot is preserved")
    check("and the drift checks are not vacuous — a moved return is caught",
          _slot_drift_fires(),
          "shifting one chorus line by half a beat fires RETURN_SLOT_DRIFT")

    f, r, ch = G.bridge_contrast(song, rhyme_key=key())
    check("does the bridge CONTRAST, or is it a verse wearing a label?",
          not [x for x in f if x.code == "BRIDGE_IS_A_VERSE"]
          and len(ch["_separating"]) >= 4,
          f"separates on {ch['_separating']} — 6/8 against 7/8, 8 bars "
          f"against 14, 4 lines against 8, 5.0 words a line against 7.4")
    check("and THAT check is not vacuous either",
          _bridge_is_a_verse_fires(),
          "a bridge built to the verse's own measurements fires "
          "BRIDGE_IS_A_VERSE")


def _slot_drift_fires():
    song = scene_song()
    ch2 = song.instances_of("chorus")[1]
    for l in song.lines_in(ch2)[:1]:
        l.beat = l.beat + F(1, 2)
    f, _, _ = G.return_findings(song, "chorus")
    return "RETURN_SLOT_DRIFT" in {x.code for x in f}


def _bridge_is_a_verse_fires():
    s = G.Song(sections=[
        G.Section("v1", 8, G.Meter(4, 4), function="verse"),
        G.Section("br", 8, G.Meter(4, 4), function="bridge"),
        G.Section("v2", 8, G.Meter(4, 4), function="verse")]).layout()
    s.lines = [G.Line(f"{SIX_WORDS} {i}", bar=b + 2 * k,
                      duration=F(4))
               for b in (1, 9, 17) for k, i in enumerate(range(4))]
    f, _, _ = G.bridge_contrast(s)
    return "BRIDGE_IS_A_VERSE" in {x.code for x in f}


#: The hook is the drawn chorus's first line, which the chorus's return
#: prints again; `ONCE` is a line the song prints once; `ABSENT` is a drawn
#: line the song does not hold.
_SONG_LINES = [l["text"] for l in BAR_GRID_SONG["lines"]]
HOOK = next(l["text"] for l in BAR_GRID_SONG["lines"]
            if l["section"] == "chorus")
ONCE = _SONG_LINES[1]
ABSENT = _bare(CL.lines(1, "song-function/absent",
                        where=_plain_line(4, 8, _SONG_LINES))[0])
#: The song's title: two drawn words, neither of them a word of the hook. By
#: this file's rule a phrase none of whose words the hook holds does not
#: stand in the hook, so the title is not in the hook.
TITLE = " ".join(w.capitalize() for w in _new_words(
    2, "song-function/title", set(HOOK.split())))


def test_the_hook():
    print("\n3. THE HOOK — a FRAGMENT, not a section (D-2)")
    song = scene_song()
    occ = G.hook_occurrences(song, HOOK)
    check("a hook is found sub-line and located in BARS — TWO of them",
          len(occ) == 2
          and [o.bar for o in occ] == [6, 14]
          and [o.next_downbeat for o in occ] == [6, 14]
          and not any(o.has_pickup for o in occ),
          f"{[(o.bar, o.next_downbeat, o.function) for o in occ]}. Every "
          f"line in this fixture begins on the downbeat, so `bar` and "
          f"`next_downbeat` agree and neither line takes a pickup — the "
          f"pickup case (where the two coordinates disagree) is a real "
          f"possibility this field exists to name, just not one this "
          f"fixture happens to exercise")
    check("and it knows which FUNCTION it landed in",
          {o.function for o in occ} == {"chorus"},
          "which is only sayable because the section declares one")
    f, r = G.hook_findings(song, hooks=[HOOK])
    codes = {x.code for x in f}
    check("'is the title in the hook?' is ANSWERED",
          "TITLE_NOT_IN_HOOK" in codes,
          [x.evidence for x in f if x.code == "TITLE_NOT_IN_HOOK"][0])
    f2, _ = G.hook_findings(song, hooks=[ONCE])
    check("a fragment that occurs once is named a line, not a hook",
          "HOOK_DOES_NOT_RECUR" in {x.code for x in f2})
    # PROMOTED TO A FLAG 2026-08-23 (`MISSING.md` M-84, owner's ruling). The
    # code has fired since it was written; what it could not do was STOP
    # anything. Asserting the severity here — at the emission site, from the
    # finding the layer actually builds — is what makes the promotion a GATE
    # rather than a table entry: `verify()` rejects on `new_flags` and
    # `song`/`revise` exit 3 while one stands.
    #
    # IT IS NOT DOCTRINE 96's CASE, which is why this one and not its
    # neighbours. Every other shape code measures a draft against
    # `POPULAR_SONG`, a convention a writer may depart from. This asks whether
    # a hook the WRITER DECLARED occurs more than once, and the answer is a
    # fact with no convention in it — the same footing `HOOK_ABSENT` stands on.
    hdnr = [x for x in f2 if x.code == "HOOK_DOES_NOT_RECUR"]
    check("...and it is a FLAG, so it can refuse rather than only report — "
          "the severity read off the FINDING the layer built, not off the "
          "table it was read from (doctrine 1: one definition, checked where "
          "it is used)",
          hdnr and hdnr[0].severity == "flag" and G.SEVERITY[
              "HOOK_DOES_NOT_RECUR"] == "flag",
          f"{hdnr[0].severity if hdnr else 'NOT EMITTED'}")
    check("...while the CONVENTION codes beside it stay notes, so the "
          "promotion moved one code and did not open the family (doctrine 96)",
          all(G.SEVERITY[c] == "note" for c in
              ("DOWNBEAT_LOCKED", "QUATRAIN_LOCK", "METER_LOCKED",
               "SECTION_LENGTH_LOCKED", "RETURN_LOCKED")),
          "the locks are measurements against POPULAR_SONG at an "
          "uncalibrated threshold and a writer may depart from them")
    f3, _ = G.hook_findings(song, hooks=[ABSENT])
    check("a hook that is not in the lyric is named",
          "HOOK_ABSENT" in {x.code for x in f3})
    _, r4 = G.hook_findings(song, hooks=())
    check("NO declared hook is a REFUSAL, never 'no hook problems'",
          {x.code for x in r4} == {"HOOK_UNDECLARED"},
          "doctrine 20 — a pass earned by asking nothing")
    check("the harness refuses to decide what your hook is",
          _raises(lambda: G.Hook("   ")))


#: A chorus and its return, built to hold a specific shape: lines 1, 5, 6
#: and 7 return word for word; 2, 3, 4 and 8 are rewritten with the rhyme
#: partition kept. DRAWN (the owner's rule of 1 Dec 2026). The first chorus
#: is four drawn rhyme pairs, one pair to a couplet, each pair on its own
#: rhyme. The return changes a counted number of words in each rewritten
#: line, and every word it puts in is a drawn word neither chorus holds, so
#: the token edits of a line are the words changed in it and nothing is read
#: off the comparison under test:
#:   line 2  five words after its first, its end word kept        5 edits
#:   line 3  three words after its first, and its end word        4 edits
#:   line 4  two words after its first, and its end word          3 edits
#:   line 8  its first four words, its end word kept              4 edits
#: Lines 3 and 4 end on a drawn rhyme pair of their own, so the couplet
#: still rhymes and the partition (aabbccdd) holds.
CHORUS_EDITS = {2: 5, 3: 4, 4: 3, 8: 4}


def _chorus_pair():
    def one_end(line):
        # No R straight after the vowel: the reader under test folds such
        # rhymes into classes of its own, and two of these four could then
        # be one rhyme to it while the dictionary keeps them apart.
        key = CL.end_key(line, "rhyme")
        return (_plain_line(7, 10)(line) and key is not None
                and key[1:2] != ("R",))
    first, keys = [], set()
    for x, y in CL.draw_pairs(40, "song-function/chorus", where=one_end):
        key = CL.end_key(x, "rhyme")
        if key in keys or len(first) == 8:
            continue
        keys.add(key)
        first += [_bare(x), _bare(y)]
    assert len(first) == 8, f"four rhyme pairs (LYRIC_DRAW_SEED={CL.seed()})"
    used = {w for line in first for w in line.split()}
    new_x, new_y = next(
        (x, y) for x, y in CL.draw_word_pairs(40, "song-function/chorus/end")
        if CL.end_key(x, "rhyme") not in keys and not {x, y} & used
        and CL.end_key(x, "rhyme")[1:2] != ("R",)
        and DB.one_reading(x) and DB.one_reading(y))
    fresh = iter(_new_words(14, "song-function/chorus/new",
                            used | {new_x, new_y}))
    again = list(first)

    def rewrite(at, positions, end=None):
        words = first[at - 1].split()
        for k in positions:
            words[k] = next(fresh)
        if end is not None:
            words[-1] = end
        again[at - 1] = " ".join(words)
    rewrite(2, range(1, 6))
    rewrite(3, range(1, 4), new_x)
    rewrite(4, range(1, 3), new_y)
    rewrite(8, range(0, 4))
    return first, again


CHORUS_A, CHORUS_B = _chorus_pair()


def chorus_return_song():
    return G.Song(sections=[
        G.Section("c1", 8, G.Meter(4, 4), function="chorus"),
        G.Section("c2", 8, G.Meter(4, 4), start_bar=9, function="chorus")],
        lines=[*[G.Line(t, bar=1 + i, duration=F(4), section="c1")
                for i, t in enumerate(CHORUS_A)],
               *[G.Line(t, bar=9 + i, duration=F(4), section="c2")
                for i, t in enumerate(CHORUS_B)]])


def test_repetition_with_variation():
    print("\n4. REPETITION WITH VARIATION IS A MEASUREMENT (A-2)")
    song = chorus_return_song()
    _, _, rets = G.return_findings(song, "chorus", rhyme_key=key())
    r = rets[0][2]
    check("there is no boolean: the return resolves to a NAMED kind",
          r.kind == "RHYME_PRESERVING_REWRITE"
          and "same" not in r.kind.lower(),
          f"{r.kind}")
    check("it reports WHICH lines are invariant and which move",
          r.invariant_lines == (1, 5, 6, 7)
          and [v[0] for v in r.varied_lines] == [2, 3, 4, 8],
          f"invariant {list(r.invariant_lines)}, moved "
          f"{[v[0] for v in r.varied_lines]}")
    check("each varied line's own edit distance is reported, not just a set",
          {v[0]: v[4] for v in r.varied_lines} == CHORUS_EDITS,
          f"{CHORUS_A[1]!r} -> {CHORUS_B[1]!r} is "
          f"{CHORUS_EDITS[2]} token edits; {CHORUS_A[2]!r} -> "
          f"{CHORUS_B[2]!r} is {CHORUS_EDITS[3]} "
          f"(LYRIC_DRAW_SEED={CL.seed()})")
    check("edit distance, at both scales",
          r.line_distance == len(CHORUS_EDITS)
          and r.token_distance == sum(CHORUS_EDITS.values()))
    check("preserved-rhyme-scheme flag, with the phonology NAMED",
          r.rhyme_scheme_preserved is True
          and "CMUdict" in r.declaration.rhyme_key,
          f"each couplet still ends on one rhyme; key = "
          f"{r.declaration.rhyme_key[:60]}...")
    check("preserved-tune-slot flag", r.tune_slot_preserved is True)
    check("with NO key declared the rhyme flag is CANNOT TELL, not False",
          G.compare_returns(CHORUS_A[:2], [CHORUS_A[0], CHORUS_B[1]]
                            ).rhyme_scheme_preserved is None,
          "doctrine 28 and doctrine 45: a silent default here would be a "
          "claim about a phonology nobody named")
    check("every declared kind has a gloss, and the residual is NAMED",
          all(k in dict(G.VARIATION_KINDS) for k, _ in G.VARIATION_KINDS)
          and "REWRITTEN_RETURN" in dict(G.VARIATION_KINDS)
          and "DIFFERENT" not in dict(G.VARIATION_KINDS),
          f"{len(G.VARIATION_KINDS)} kinds; doctrine 24 — a rule that would "
          f"delete a category must RELABEL")
    check("a stub return REFUSES a distance rather than reporting a big one",
          _stub_refuses(),
          f"{STUB_POINTER!r} points at a block it does not print; an edit "
          f"distance there measures the printer (LYRIC_DRAW_SEED={CL.seed()})")


#: A return that only points. DRAWN: the first return is two neighbouring
#: sung lines of one song, and the second is one drawn sung line that ends
#: on a printed pointer, which by this file's rule (`_POINTER`) stands for a
#: block it does not print, so its distance from anything is the printer's.
STUB_FIRST = CL.run(2, "song-function/stub/first")["lines"]
STUB_POINTER = CL.lines(1, "song-function/stub/pointer", where=_pointer)[0]


def _stub_refuses():
    r = G.compare_returns(STUB_FIRST, [STUB_POINTER])
    return (r.kind == "STUB" and r.line_distance is None
            and r.refusals and r.refusals[0].code == "STUB_RETURN")


def test_the_a1_notation():
    print("\n5. THE A-1 NOTATION — and the villanelle is now writable")
    v = S.refrain_form("villanelle")
    check("THE VILLANELLE CAN BE WRITTEN DOWN IN THIS REPO",
          v.render().replace(" ", "") == "A1bA2abA1abA2abA1abA2abA1A2",
          v.render())
    check("and it is 19 lines with the refrains in the right places",
          v.n_lines == 19 and v.refrains["A1"] == (1, 6, 12, 18)
          and v.refrains["A2"] == (3, 9, 15, 19))
    check("it round-trips",
          S.parse_refrain(v.render()) == v)
    check("capital means VERBATIM and lowercase means rhyme only",
          len(v.repeat_pairs()) == 12
          and all(lab in ("A1", "A2") for _, _, lab in v.repeat_pairs()),
          "12 REPEAT pairs the partition cannot carry: 6 from each refrain")
    check("the rhyme partition still comes out of parse(), unchanged",
          S.parse(S.REFRAIN_FORMS["villanelle"]) == v.code
          and S.label(v.code) == "ABAABAABAABAABAABAA")
    check("EVERY refrain form in the registry round-trips",
          all(S.parse_refrain(S.refrain_form(k).render())
              == S.refrain_form(k) for k in S.REFRAIN_FORMS),
          f"{len(S.REFRAIN_FORMS)} forms: {', '.join(S.REFRAIN_FORMS)}")
    check("superscripts and the ASCII/caret spellings are one notation",
          S.parse_refrain("A¹bA²").marks == S.parse_refrain("A1bA2").marks
          == S.parse_refrain("A^1bA^2").marks)

    print("\n   5b. THE DEFECT THE NOTATION FOUND ON ITS FIRST DAY")
    check("the registry's villanelle was 22 lines and a villanelle is 19",
          len(S.NAMED[S.parse(S.REFRAIN_FORMS["villanelle"])]
              ["pattern"]) == 19
          and S.identify(S.parse("ABAABAABAABAABAABAABAA")) is None,
          "the old entry 'ABAABAABAABAABAABAABAA' had one tercet too many. "
          "Nothing could catch it: a rhyme-only string has no structure that "
          "pins its length, and `A1bA2 abA1 ...` is over-determined by its "
          "refrain positions")
    check("the triolet was 10 lines and a triolet is 8",
          len(S.NAMED[S.parse(S.REFRAIN_FORMS["triolet"])]["pattern"]) == 8
          and S.identify(S.parse("ABAAABABAB")) is None)

    print("\n   5c. AND IT IS ENFORCEABLE, not merely readable")
    # DRAWN (the owner's rule of 1 Dec 2026): the two refrains are drawn
    # lines, and the drifted one has one word in its middle changed for a
    # drawn word the line does not hold.
    a1, a2 = (_bare(l) for l in CL.lines(
        2, "song-function/villanelle", where=_plain_line(6, 9)))
    # DRAWN 2026-12-10 (typed words, round 3): the eleven other lines were
    # ~~"b", "d", "e", ... "q"~~; they are eleven different drawn lines of
    # the refrains' pool, none of them either refrain.
    fill = [_bare(l) for l in CL.lines(
        11, "song-function/villanelle/filler",
        where=_plain_line(6, 9, (a1, a2)))]
    if len(set(fill)) != 11:
        raise AssertionError("PREMISE: eleven different drawn lines besides "
                             f"the refrains (LYRIC_DRAW_SEED={CL.seed()})")
    good = [a1, fill[0], a2,
            fill[1], fill[2], a1,
            fill[3], fill[4], a2, fill[5], fill[6],
            a1, fill[7], fill[8], a2,
            fill[9], fill[10], a1, a2]
    check("a villanelle whose refrains hold reports nothing",
          v.check_identity(good) == [])
    drift = list(good)
    was = a1.split()
    now = _new_words(1, "song-function/villanelle/word", set(was))[0]
    drift[11] = " ".join(was[:3] + [now] + was[4:])
    bad = v.check_identity(drift)
    check("a refrain that drifted by ONE WORD is caught, and the drift is "
          "given a named KIND",
          len(bad) == 3 and {b[3] for b in bad} == {"LEXICAL_VARIATION"},
          f"{bad[0][0]} L{bad[0][1]}/L{bad[0][2]}: {bad[0][3]} — {was[3]!r} "
          f"-> {now!r}. The rhyme partition passes, the band passes, and "
          f"the line that had to come back did not.")


# ---------------------------------------------------------------------------
# THE CORPUS. Doctrine 37: validate against the tradition, not against your
# own fixtures. Three counts wherever a refusal is possible (doctrine 79).
# ---------------------------------------------------------------------------

_SCAN = [None]


def corpus_scan():
    if _SCAN[0] is not None:
        return _SCAN[0]
    out = {
        "files": 0, "songs": 0, "blocks": 0, "mapped": 0, "refused": 0,
        "refusal_codes": collections.Counter(),
        "refused_marks": collections.Counter(),
        "functions": collections.Counter(),
        "songs_with_returns": 0,
        "pairs": 0, "measured": 0, "pair_refused": 0,
        "kinds": collections.Counter(),
        "kind_by_language": collections.Counter(),
        "variant_pairs": 0,
        "languages": collections.Counter(),
        "eng_repeat": collections.Counter(),
        "blocks_by_language": collections.Counter(),
        # THE APPARATUS RULE'S OWN QUANTITIES (section 9). Carried on the pass
        # section 6 was already making, for the reason the readability sweep
        # gives: a second sweep derives the population from a second
        # definition, and that is how a record and a behaviour drift apart.
        "block_lines": 0,
        "apparatus_survivors": [],
        "empty_blocks": 0,
        "empty_by_language": collections.Counter(),
        "empty_repeat_blocks": 0,
        "empty_marks": collections.Counter(),
        # THE CROSS-FUNCTION QUANTITIES (section 10). Same pass again, same
        # reason: a second sweep would derive the population from a second
        # definition of "the first block of a function", and that is how a
        # record and a behaviour drift apart.
        "cross_pairs": 0,
        "cross_shared": 0,
        "cross_by_pair": collections.Counter(),
        "cross_shared_by_pair": collections.Counter(),
        "cross_kinds": collections.Counter(),
        "cross_examples": [],
    }
    for path in sorted(glob.glob(os.path.join(CORPUS, "*.txt"))):
        out["files"] += 1
        lang = os.path.basename(path)[:3]
        for song in G.read_marked_songs(path, language=lang):
            out["songs"] += 1
            for b in song.blocks:
                out["blocks"] += 1
                out["blocks_by_language"][lang] += 1
                out["block_lines"] += len(b.lines)
                out["apparatus_survivors"].extend(
                    (os.path.basename(path), b.source_line, l)
                    for l in b.lines if G_APPARATUS(l))
                if not b.lines:
                    out["empty_blocks"] += 1
                    out["empty_by_language"][lang] += 1
                    out["empty_marks"][(os.path.basename(path),
                                        b.source_line, b.mark)] += 1
                    if b.function in ("chorus", "burden", "refrain"):
                        out["empty_repeat_blocks"] += 1
                if b.function:
                    out["mapped"] += 1
                    out["functions"][b.function] += 1
                    if lang == "eng" and b.function != "verse":
                        out["eng_repeat"][b.function] += 1
                else:
                    out["refused"] += 1
                    out["refusal_codes"][b.refusal.code] += 1
                    out["refused_marks"][b.base] += 1
            has = False
            for fn in ("chorus", "burden", "refrain"):
                inst = song.instances(fn)
                for idx, bl in sorted(inst.items()):
                    if len(bl) < 2:
                        continue
                    has = True
                    for k in range(1, len(bl)):
                        r = G.compare_returns(bl[0].lines, bl[k].lines)
                        out["pairs"] += 1
                        out["kinds"][r.kind] += 1
                        out["kind_by_language"][(lang, r.kind)] += 1
                        out["languages"][lang] += 1
                        if r.kind == "STUB":
                            out["pair_refused"] += 1
                        else:
                            out["measured"] += 1
                idxs = sorted(inst)
                for x, y in zip(idxs, idxs[1:]):
                    out["variant_pairs"] += 1
            if has:
                out["songs_with_returns"] += 1
            # THE OTHER PAIRING, AND THE ONE NOTHING ASKED (section 10). The
            # loop above compares a function with ITSELF; this compares two
            # DIFFERENT functions in one song, which is what a reprise is.
            # The four functions here are `MARK_FUNCTION`'s whole range —
            # the corpus's printed marks carry no INTRO, OUTRO or REPRISE, so
            # what this measures is the FALSE-POSITIVE side of the rule and
            # not its positive side. That limit is the finding's coordinate,
            # not a caveat on it.
            firsts = {}
            for fn in ("verse", "chorus", "burden", "refrain"):
                inst = song.instances(fn)
                if not inst:
                    continue
                bl = [b for b in inst[sorted(inst)[0]] if b.lines]
                if bl:
                    firsts[fn] = bl[0]
            keys = sorted(firsts)
            for x in range(len(keys)):
                for y in range(x + 1, len(keys)):
                    a, b = keys[x], keys[y]
                    r = G.compare_returns(firsts[a].lines, firsts[b].lines)
                    out["cross_pairs"] += 1
                    out["cross_by_pair"][(a, b)] += 1
                    out["cross_kinds"][r.kind] += 1
                    if r.invariant_lines:
                        out["cross_shared"] += 1
                        out["cross_shared_by_pair"][(a, b)] += 1
                        out["cross_examples"].append(
                            (os.path.basename(path), song.title, a, b, r.kind,
                             firsts[a].lines[r.invariant_lines[0] - 1]))
    _SCAN[0] = out
    return out


def test_the_corpus_holds():
    c = corpus_scan()
    print(f"\n6. THE CORPUS (doctrine 37) — {c['files']} files, and what the "
          f"representation can and cannot express")
    print(f"\n   BLOCKS: {c['blocks']:,} marked blocks in {c['files']} files, "
          f"{c['songs']:,} songs")
    print(f"     mapped to a declared function : {c['mapped']:,}")
    print(f"     REFUSED                       : {c['refused']:,}")
    for code, n in c["refusal_codes"].most_common():
        print(f"       {code:24} {n:>7,}")
    print(f"     top refused marks: "
          f"{dict(c['refused_marks'].most_common(6))}")
    print(f"     functions: {dict(c['functions'])}")
    check("the three counts are separate and they add up (doctrine 79)",
          c["mapped"] + c["refused"] == c["blocks"] and c["refused"] > 0,
          f"{c['mapped']:,} + {c['refused']:,} = {c['blocks']:,}. A refusal "
          f"is not a failure; "
          f"{c['refused_marks']['BAYT'] + c['refused_marks']['RADIF']:,} of "
          f"these blocks are BAYT and RADIF, and mapping a ghazal's couplet "
          f"to `verse` would be this vocabulary claiming a form it does not "
          f"describe")
    check("every refusal carries a REASON, not just a code",
          all(G.ingest_mark(m)[3].evidence
              for m in list(c["refused_marks"])[:40] if m))
    rep_total = sum(c["functions"][k] for k in ("chorus", "burden", "refrain"))
    eng_total = sum(c["eng_repeat"].values())
    print(f"\n   REPEAT BLOCKS, with the counting rule NAMED (doctrine 58): a "
          f"block is one\n   `[MARK]` line and everything under it up to the "
          f"next mark; the mark's own\n   tail is apparatus, not a line; "
          f"marks are read from `corpus/song/*.txt`.")
    print(f"     whole corpus : {rep_total:,}  "
          f"{ {k: c['functions'][k] for k in ('burden', 'refrain', 'chorus')} }")
    print(f"     eng_* only   : {eng_total:,}  {dict(c['eng_repeat'])}")
    print(f"     blocks by language: {dict(c['blocks_by_language'])}")
    # A LOWER bound was the wrong shape and 2026-08-11 proved it. These were
    # written as `>=` so a growing corpus would not break them -- and then the
    # corpus SHRANK, because the attribution cell found nine poems staged
    # under two authors at once and eleven `[BURDEN]` marks left with them.
    # `>=` cannot tell "the corpus grew" from "the corpus was deduplicated",
    # and those want opposite responses: the first is fine, the second is a
    # number that has been wrong in every rate quoted over this corpus. So
    # these are equalities now, and moving one is meant to cost a reading.
    # REPINNED 2026-08-20 (Tier-1 sitting), TWO movements in one repin and
    # they are different kinds. (1) INHERITED: the 2026-08-20 mass-load
    # sitting pinned 2,732/247/713 from its gate run, then RESTAGED the
    # whole load with the rev-2 parser and did not re-run this suite — at
    # the restaged HEAD the corpus measured 2,723/242/709, so these pins
    # were red on arrival (verified per-file: the Tier-1 diff moves NO
    # existing file's mark counts). (2) REAL GROWTH: the Tier-1 war-song
    # books state choruses as 'CHORUS--text' stanza heads; 48 became real
    # [CHORUS] blocks (and their trailing bare 'CHORUS.' repeat POINTERS
    # were stripped as apparatus — an instruction, not a block, the same
    # reading the return machinery gives '&c.'). 2,723 -> 2,771, chorus
    # 242 -> 290; burden and refrain untouched by Tier-1.
    # REPINNED AGAIN 2026-08-11, cell AC. 2,747 -> 2,732 whole corpus,
    # 2,443 -> 2,428 eng_*; BURDEN 1,784 -> 1,772, REFRAIN 716 -> 713.
    # The 15 that went are marks inside 63 near-duplicate items -- the same
    # poem in two printings, which the item-body hash could not see because an
    # editor's comma moved. THE COUNT WAS THEREFORE WRONG IN THE SAME
    # DIRECTION TWICE, from two different duplication mechanisms, and an
    # equality is what makes the second one cost a reading. It is also why
    # this is not a `>=`: a lower bound would have absorbed both silently.
    # REPINNED 2026-09-15 after preserving apparatus-only marks: chorus
    # 290 -> 257 and refrain 709 -> 707, so total 2771 -> 2736. Burden
    # stays 1772. The 33 chorus and two refrain labels remain in the sources.
    # 2026-09-16: one file's explicit printed chorus labels recover three
    # VERSE blocks and reclassify one REFRAIN: chorus +4, refrain -1, repeat
    # total +3.
    # REPINNED 2026-10-04, one loading batch, measured at each stage: one
    # hymnal's refrain hymns add 78 REFRAIN blocks (706 -> 784; total 2739
    # -> 2817), M-25(a) moves no repeat block, and the label and apparatus
    # pass annotates 60 REFRAIN and 4 BURDEN marks that headed apparatus
    # (refrain 784 -> 724, burden 1772 -> 1768). Total 2817 -> 2753; chorus
    # unmoved at 261.
    check("the repeat-block families are all expressible, none collapsed",
          rep_total == 2753 and c["functions"]["chorus"] == 261
          and c["functions"]["burden"] == 1768
          and c["functions"]["refrain"] == 724,
          f"{rep_total:,} repeat blocks held, and BURDEN is kept SEPARATE "
          f"from REFRAIN because the corpus marks them differently "
          f"(doctrine 24). BURDEN was 1,795 until 2026-08-11, then 1,784: the "
          f"first 11 that went were marks inside poems staged twice from "
          f"one printed collection and the next 12 inside near-duplicate "
          f"items, so "
          f"they were being counted twice and no rate over them was right.")
    # REPINNED 2026-08-28 (M-52's close): eng ~~2,467~~ **2,470**, and the
    # +3 is `patter` — a returns-recurrence function since it entered the
    # vocabulary, so its three blocks in one comic opera join the eng repeat
    # census. Chorus/burden/refrain are untouched, and the whole-corpus
    # total above holds because its family list predates patter, which
    # this dict-rendered detail names rather than hides.
    # The same 35 marks leave the English repeat census: 2470 -> 2435.
    # 2026-10-04: 2438 -> 2452 (refrain 594 -> 672 with that hymnal's hymns,
    # then -> 612 after the label pass; burden 1580 -> 1576), the same
    # movements as the whole-corpus pin above, all of them inside `eng_*`.
    check("the current English repeat-block census is 2,452, with its "
          "LANGUAGE SCOPE explicit",
          eng_total == 2452 and c["eng_repeat"]["chorus"] == 261
          and c["eng_repeat"].get("patter") == 3,
          f"eng_* only gives {eng_total:,} "
          f"({dict(c['eng_repeat'])}); the recorded 1,603/604/247 is the "
          f"state at commit ef0baa4 restricted to `eng_*`, and the whole "
          f"corpus now stands at {rep_total:,} across "
          f"{len(c['blocks_by_language'])} language prefixes. Doctrine 58 "
          f"with SCOPE as the coordinate nobody wrote down -- and now with a "
          f"SECOND one: the same scope over a deduplicated corpus gives "
          f"1,580/601/247, so the register's figure needs both a scope and a "
          f"corpus state to be re-derivable.")

    print(f"\n   RETURNS: {c['pairs']:,} return pairs over "
          f"{c['songs_with_returns']:,} songs")
    print(f"     measured : {c['measured']:,}")
    print(f"     REFUSED  : {c['pair_refused']:,} (abbreviated '&c.' returns "
          f"— a pointer, not a text)")
    for k, n in c["kinds"].most_common():
        print(f"       {k:26} {n:>6,}")
    print("\n   by language:")
    for (lang, k), n in sorted(c["kind_by_language"].items()):
        print(f"       {lang}  {k:26} {n:>6,}")
    check("every return pair resolved to a named kind — none fell through",
          sum(c["kinds"].values()) == c["pairs"]
          and set(c["kinds"]) <= set(dict(G.VARIATION_KINDS)),
          f"{len(c['kinds'])} distinct kinds used of "
          f"{len(G.VARIATION_KINDS)} declared")
    check("and the answer is NOT 'they are all verbatim'",
          c["kinds"]["VERBATIM"] < c["pairs"] * 0.75
          and sum(n for k, n in c["kinds"].items()
                  if k not in ("VERBATIM", "STUB")) >= 150,
          f"{c['kinds']['VERBATIM']:,} verbatim, {c['pair_refused']:,} "
          f"refused as stubs, and "
          f"{sum(n for k, n in c['kinds'].items() if k not in ('VERBATIM', 'STUB')):,} "
          f"returns that VARY — every one of which was unrepresentable")
    # RESTATED ON ENGLISH. This read the three kinds off every language, and
    # the witnesses it named were Sanskrit and Persian returns; the owner
    # ruled that the checks of other languages go. The English returns hold
    # all three kinds, so the claim stands on them alone.
    forced = ("ANAPHORIC_RETURN", "HEAD_PRESERVED", "TAIL_PRESERVED")
    check("the English returns forced three kinds that no fixture would have",
          all(c["kind_by_language"].get(("eng", k), 0) > 0 for k in forced),
          f"{ {k: c['kind_by_language'].get(('eng', k), 0) for k in forced} } "
          f"English return pairs: a shared opening on the first line only, "
          f"and a shared head or tail run INSIDE every line that moved")
    # DELETED: "the scheme reaches four languages, and says which". It was
    # decided by the returns of other languages alone, and the owner ruled
    # that those checks go.


# ---------------------------------------------------------------------------
# THE TWO SHAPES A-2 CITED. The gap register named two printed returns as its
# evidence: a chorus that comes back with every line rewritten and its rhyme
# partition kept, and one that comes back held at its first and last lines
# with its interior rewritten. A measurement of the staged English
# collection's marked returns (7 Dec 2026) found one or two of each shape,
# too few to draw from, so each shape is BUILT: a repeat block drawn from
# the collection, and a return made from it by a stated edit
# (`_rewrite`). The block and its return are written as the marked rows of
# one song and read back through the block reader, as a staged song is.
# ---------------------------------------------------------------------------

#: The repeat blocks a return can be built from: blocks whose mark's printed
#: word names a repeat.
_REPEAT_WORDS = ("CHORUS", "REFRAIN", "BURDEN")
#: One word of a line: letters, apostrophes inside them, and punctuation at
#: its edges.
_PIECE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
_EDGE = ".,;:!?\"'“”‘’"
#: The pieces a rewritten line takes new words in: its first two and the one
#: before its last. Its end word stays, so its rhyme stays; its first word is
#: new, so it keeps no leading run of words; the word before its end is new,
#: so it keeps a trailing run of one word only.
_REWRITTEN = (0, 1, -2)


def _carries(line):
    """True when a line can take the edit `_rewrite` makes and be measured
    by count: four or more space-separated pieces, each one word
    (`_PIECE`, edge punctuation aside, so `CL.words_of` reads one word in
    it), no printed pointer, and a last word the dictionary reads, so the
    line's rhyme is read on both sides of a return that keeps that word."""
    pieces = line.split()
    words = CL.words_of(line)
    return (len(pieces) >= 4 and len(words) == len(pieces)
            and all(_PIECE.fullmatch(p.strip(_EDGE)) for p in pieces)
            and not _pointer(line) and words[-1] in CL.cmudict())


@functools.lru_cache(maxsize=1)
def _repeat_blocks():
    """-> {file: [{"title", "word", "lines"}, ...]}: every block of an
    English song file whose mark's printed word is one of `_REPEAT_WORDS`,
    that stands under a `--- TITLE:` row, holds three to eight sung lines,
    and whose every line `_carries` (`_raw_songs` reads the rows)."""
    out = {}
    for name, _ in CL.collection():
        for song in _raw_songs(name):
            for block in song["blocks"]:
                if (block["word"] in _REPEAT_WORDS
                        and 3 <= len(block["lines"]) <= 8
                        and all(_carries(l) for l in block["lines"])):
                    out.setdefault(name, []).append(
                        {"title": song["title"], "word": block["word"],
                         "lines": tuple(block["lines"])})
    return out


def _rewrite(line, fresh):
    """The line with the pieces `_REWRITTEN` names replaced by the next
    words of `fresh`, every other piece kept as printed."""
    pieces = line.split()
    for at in _REWRITTEN:
        pieces[at] = next(fresh)
    return " ".join(pieces)


def _measured_return(block, again, note):
    """-> the `Return` `_find` measures when the block's lines and `again`
    are written as the first and the second instance of one repeat block of
    one song: the block's own `--- TITLE:` row, its mark word over the block,
    and the same word numbered 2 over `again`. The second mark's row carries
    `note`, a drawn sung line: text on a mark's own row is the editor's and
    never a line of the block, so the return holds as many lines as the
    block does."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "eng_drawn_return.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join([block["title"], f"[{block['word']}]",
                                *block["lines"],
                                f"[{block['word']} 2] {note}", *again])
                     + "\n")
        return _find(path, _FUNCTION_WORD[block["word"]])


def _built_return(tag, rewritten):
    """-> (file, block, line numbers rewritten, `Return`): a block drawn
    from `_repeat_blocks` (a file first, then a block in it), its return
    built by `_rewrite` on the lines `rewritten(n, rng)` names, and the pair
    measured by `_measured_return`. The new words are drawn words of one
    reading that the block does not hold."""
    (name, block), = _draw_from(_repeat_blocks(), 1, tag)
    rng = random.Random(f"{CL.seed()}/{tag}/lines")
    moved = rewritten(len(block["lines"]), rng)
    used = {w for l in block["lines"] for w in CL.words_of(l)}
    fresh = iter(_new_words(len(_REWRITTEN) * len(moved), f"{tag}/words",
                            used))
    again = [_rewrite(l, fresh) if k in moved else l
             for k, l in enumerate(block["lines"], 1)]
    note = CL.lines(1, f"{tag}/note")[0]
    return name, block, moved, _measured_return(block, again, note)


def test_the_two_songs_the_gap_register_named():
    print("\n7. THE TWO SHAPES A-2 CITED, built from drawn blocks and "
          "measured through the block reader")
    # THE EXPECTED KINDS, BY THIS FILE'S OWN READING OF THE LADDER: a return
    # takes the first kind in `grid.VARIATION_KINDS`' order that holds of it.
    # Both returns below hold as many lines as their blocks (no cut, no
    # extension), and every line that moves takes three new words, more than
    # the two words a lexical variation allows.
    #   EVERY LINE REWRITTEN. No line is held, so neither a frame nor a
    #   partial return; every moved line's first word is new and so is the
    #   word before its end, so no line keeps two leading or two trailing
    #   words and neither run is a kind; every end word is kept and read by
    #   the dictionary, so the rhyme partition is kept. The first kind left
    #   is the rhyme-preserving rewrite.
    #   ONE INTERIOR LINE REWRITTEN. The first and last lines are held and
    #   the block holds three or more, so the frame is the first kind that
    #   holds.
    width = len(_REWRITTEN)
    name, block, moved, rewrite = _built_return(
        "song-function/register/rewrite",
        lambda n, rng: tuple(range(1, n + 1)))
    n = len(block["lines"])
    check("a return whose every line is rewritten with its end word kept — "
          "the rhyme scheme holds, no line is held, and the words are "
          "rewritten",
          rewrite.kind == "RHYME_PRESERVING_REWRITE"
          and rewrite.rhyme_scheme_preserved is True
          and rewrite.invariant_lines == ()
          and [(v[0], v[4]) for v in rewrite.varied_lines]
          == [(k, width) for k in moved],
          f"{rewrite.kind}: all {n} lines of a drawn {block['word']} block "
          f"of {name} move by {width} words each and the partition survives "
          f"(rhyme kept: {rewrite.rhyme_scheme_preserved}; LYRIC_DRAW_SEED="
          f"{CL.seed()})")
    name2, block2, moved2, frame = _built_return(
        "song-function/register/frame",
        lambda n, rng: (rng.randint(2, n - 1),))
    n2 = len(block2["lines"])
    check("a return held at its first and last lines, one interior line "
          "rewritten — the frame, and only that line moves",
          frame.kind == "FRAME_PRESERVED"
          and frame.invariant_lines
          == tuple(k for k in range(1, n2 + 1) if k not in moved2)
          and [(v[0], v[4]) for v in frame.varied_lines]
          == [(k, width) for k in moved2],
          f"{frame.kind}: of the {n2} lines of a drawn {block2['word']} "
          f"block of {name2}, line {moved2[0]} moves by {width} words and "
          f"the rest are held (invariant {list(frame.invariant_lines)})")
    check("and the two are DIFFERENT kinds — which is the whole point",
          rewrite.kind != frame.kind,
          "'not identical' resolved to two named kinds rather than to "
          "'different' (doctrine 24)")
    # DELETED: 7b, which held one Sanskrit work's dhruva-tail burden to the
    # rule its own header declares. It measured Sanskrit lines alone, and the
    # owner ruled that the checks of other languages go.


def _find(path, function):
    """First measurable return pair of `function` in a song file: the first
    block of its first instance against the first block of its second, read
    through `grid.read_marked_songs`."""
    for song in G.read_marked_songs(path):
        inst = song.instances(function)
        idxs = sorted(inst)
        if len(idxs) >= 2:
            return G.compare_returns(inst[idxs[0]][0].lines,
                                     inst[idxs[1]][0].lines, rhyme_key=key())
    raise AssertionError(f"no return pair for {function} in {path}")


def test_the_report_prints_three_counts():
    print("\n8. THE REPORT — asked, answered, refused, always")
    song = scene_song()
    rep = G.song_function_report(song, hooks=[HOOK],
                                 rhyme_key=key())
    check("three counts, and they are not interchangeable",
          rep["asked"] == rep["answered"] + rep["refused"]
          and rep["refused"] >= 1,
          f"asked {rep['asked']}, answered {rep['answered']}, refused "
          f"{rep['refused']} — the pre-chorus occurs once, so 'does it land "
          f"in the same place each time' is CANNOT TELL, not clean")
    check("the convention in force is named in the result",
          "popular song" in rep["convention"],
          rep["convention"])

    print("\n   8b. WITHOUT declarations, the checks REFUSE — they do not "
          "read the names")
    blind = scene_song(declare=False)
    rep2 = G.song_function_report(blind, hooks=[HOOK])
    check("an undeclared song answers nothing and refuses everything",
          rep2["answered"] == 0 and rep2["refused"] == rep2["asked"] == 3
          and {x.code for x in rep2["findings"]} <= {"TITLE_NOT_IN_HOOK"},
          f"asked {rep2['asked']}, answered {rep2['answered']}, refused "
          f"{rep2['refused']}. The sections are still NAMED 'chorus', "
          f"'chorus2', 'bridge' and the harness says nothing about them — "
          f"which is the difference between this and a name parser. The one "
          f"finding that survives is TITLE_NOT_IN_HOOK, which needs a title "
          f"and a hook and no function at all.")
    check("and the refusal says what is missing",
          any("UNDECLARED" in x.code for x in rep2["refusals"]),
          [x.message for x in rep2["refusals"]][0])


# ---------------------------------------------------------------------------
# THE APPARATUS RULE, PRICED ON THE WHOLE CORPUS
# ---------------------------------------------------------------------------

#: THE BLOCKS THE APPARATUS RULE EMPTIES, FOUND BY A RULE. This was a list of
#: fourteen blocks named by file, row and mark, each with the stage direction
#: that used to be its entire "lyric", and its row numbers were repinned
#: every time a file grew above them. No block is named now. Every block of
#: the shape the rule has to empty is found by `_emptied_blocks`, and every
#: one of them is read (a sweep of a stated rule picks nothing by hand, and a
#: draw of a few could miss the one block a regression stops emptying). The
#: rule finds 15 today: the fourteen the list held, and one more of the same
#: shape that it never named.
@functools.lru_cache(maxsize=1)
def _emptied_blocks():
    """-> ((file, mark row, mark, (stage direction, ...)), ...): every mark
    row of an English song file under which, up to the next mark row or the
    next row that begins `---`, every row that is neither blank nor a `#`
    note opens `[` and holds no `]` (a stage direction with no closing
    bracket, which a reader that asks only for a closing bracket reads as
    the block's lyric), and at least one such row stands."""
    out = []
    for name, _ in CL.collection():
        rows = _rows(name)
        for at, row in enumerate(rows):
            mark = _MARK_ROW.match(row.strip())
            if not mark:
                continue
            held = []
            for below in rows[at + 1:]:
                text = below.strip()
                if text.startswith("---") or _MARK_ROW.match(text):
                    break
                if text and not text.startswith("#"):
                    held.append(text)
            if held and all(t.startswith("[") and "]" not in t for t in held):
                out.append((name, at + 1, mark.group(1), tuple(held)))
    return tuple(out)


def test_the_apparatus_rule_is_the_centres_and_its_price_is_named():
    """`read_marked_songs` half-spelled the apparatus rule, and the half it
    left out scored 133 stage directions as lyrics.

    WHAT WAS WRONG. Three tests decided everything: `--- TITLE:` opens a song,
    a RAW-line `#`/`--- ` skips a header, `_MARK_RE` opens a block. The append
    branch had no test at all, so a line reaching it was a line of the song
    whatever it was. Two consequences, and the second is the expensive one:
    the `#`/`--- ` tests never stripped, so an indented one got through; and a
    `[` WITH NO CLOSING `]` does not match `_MARK_RE`, opens no block, and
    lands in the previous block's lyric.

    MEASURED BEFORE IT WAS APPLIED, over all 260 files: 133 lines in 19 files
    across 130 blocks, of which 14 blocks are emptied outright because a
    one-line stage direction was their whole content. `quality/grid.py`'s
    `read_marked_songs` now calls `lyric_harness.is_apparatus_line` on the
    append branch and nowhere else -- AFTER `_MARK_RE`, because `[VERSE 1]` is
    itself apparatus by that rule and is the thing that opens a block.

    WHAT EMPTYING A BLOCK COSTS, ASKED RATHER THAN ASSUMED. Nothing, and the
    corpus says so twice over. An empty block was ALREADY this corpus's
    ordinary state -- 6,187 of 182,147 blocks before this rule, 5,884 of them
    Persian, where a `[BAYT n]` mark routinely stands alone -- so no consumer
    can ever have been entitled to index one. And none of the 14 is a
    chorus/burden/refrain: `empty_repeat_blocks` is 0 both before and after,
    so the ONE consumer of `Block.lines` in this repo (`compare_returns`, at
    two sites in this file; grep found no third) is never handed one from the
    corpus at all. `quality/test_grid.py` §23 hands it one anyway, from both
    sides and with and without a phonology, and it answers rather than
    raising.

    THE BLOCKS OF THAT SHAPE ARE FOUND BY A RULE NOW (`_emptied_blocks`), not
    named by row, and every one of them is read.
    """
    c = corpus_scan()
    print("\n9. THE APPARATUS RULE — `read_marked_songs` calls the one "
          "definition, and what that cost")
    print(f"     block lines held      : {c['block_lines']:,}   "
          f"(450,396 before the rule; 133 apparatus lines left)")
    print(f"     empty blocks          : {c['empty_blocks']:,} of "
          f"{c['blocks']:,}   {dict(c['empty_by_language'])}")
    print(f"     empty repeat blocks   : {c['empty_repeat_blocks']}")

    check("NO line of any block, in any of the 260 files, is apparatus by "
          "`lyric_harness.is_apparatus_line` — the invariant, not the four "
          "shapes that happen to appear",
          not c["apparatus_survivors"],
          f"{len(c['apparatus_survivors'])} survivors of "
          f"{c['block_lines']:,} block lines"
          + ("" if not c["apparatus_survivors"] else
             f"; first three: {c['apparatus_survivors'][:3]}"))

    # EVERY BLOCK OF THE SHAPE, FOUND BY A RULE (`_emptied_blocks`). The
    # list this replaced named fourteen blocks by row; its checks that each
    # named row still held its direction, and that every direction was the
    # same unclosed `[`, are the rule's own premise now, so one CONTROL
    # stands in their place: the rule finds such blocks at all.
    pool = _emptied_blocks()
    print(f"     blocks whose whole content is a stage direction with no "
          f"closing bracket, by this file's rule: {len(pool)} in "
          f"{len({f for f, _, _, _ in pool})} files")
    check("CONTROL: the collection holds blocks whose whole content is a "
          "stage direction with no closing bracket",
          bool(pool), f"{len(pool)} found")
    empty = {(f, n, m) for (f, n, m) in c["empty_marks"]}
    held = [(f, n, m, d) for f, n, m, d in pool if (f, n, m) not in empty]
    check("every block whose whole content is a stage direction is EMPTY — "
          "a mark whose only content was a stage direction is a block with "
          "no words, and the reader says so instead of printing the "
          "direction as a verse",
          bool(pool) and not held,
          f"{len(pool) - len(held)} of {len(pool)} empty"
          + (f"; NOT EMPTY (a real regression): {held}" if held else ""))
    wrong_rule = [d for _, _, _, ds in pool for d in ds if not G_APPARATUS(d)]
    check("every one of them is apparatus by the CENTRE's rule — none is "
          "dropped by anything `grid.py` decided for itself",
          bool(pool) and not wrong_rule,
          f"all {sum(len(ds) for _, _, _, ds in pool)} satisfy "
          f"is_apparatus_line" if not wrong_rule else str(wrong_rule))

    # THE CONSUMER QUESTION, ANSWERED ON THE CORPUS. `compare_returns` is the
    # only reader of `Block.lines` anywhere in this repo, and it is reached
    # only through `MarkedSong.instances('chorus'|'burden'|'refrain')`.
    check("0 chorus/burden/refrain blocks are empty, so no return pair is "
          "ever built from an emptied block — unchanged by this rule, which "
          "empties only VERSE marks",
          c["empty_repeat_blocks"] == 0,
          f"{c['empty_repeat_blocks']} empty repeat blocks; the {len(pool)} "
          f"blocks of the shape are under {sorted({m for _, _, m, _ in pool})}")
    # DELETED: "an empty block was ALREADY the corpus's ordinary state" and
    # "the 14 additions were English and the 4 from the follow rule are
    # Finnish". Both were decided by the Persian, Finnish and Sanskrit
    # blocks alone, and the owner ruled that the checks of other languages
    # go.


# ---------------------------------------------------------------------------
# THE CROSS-FUNCTION REPRISE, PRICED ON THE CORPUS
#
# `compare_returns` never cared where its two line lists came from. Every
# caller in `grid.py` handed it `song.instances_of(fn)` -- ONE function
# against ITSELF -- so "does the outro reprise the intro" was unaskable with
# the machinery to answer it sitting in the same file (CLAUDE.md known gap 7).
#
# The design question is not the comparison, it is WHICH PAIRS. This section
# is the evidence the answer rests on, and it is the negative half: run the
# rule over every cross-function pair the corpus can supply and count how
# often it would say "reprise" about two sections that are not one.
# ---------------------------------------------------------------------------

#: HITS UNDER THE RATE, FOUND BY A RULE AND DRAWN (doctrine 91: a rate with
#: no instance under it is a bare count). This named one song's burden, the
#: last line of its first verse printed again. It names none now: the hits
#: are the pairs `_cross_hits` finds, and the check draws some of them.
_CROSS_DRAWN = 3


def _first_blocks(song):
    """-> {function: [sung line, ...]}: the first block of each of the four
    paired functions in one song of `_raw_songs`, as the sweep takes it: of
    the blocks of the lowest printed number, the first that holds a line."""
    out = {}
    for word, function in _FUNCTION_WORD.items():
        blocks = [b for b in song["blocks"] if b["word"] == word]
        if not blocks:
            continue
        low = min(b["index"] for b in blocks)
        held = [b for b in blocks if b["index"] == low and b["lines"]]
        if held:
            out[function] = list(held[0]["lines"])
    return out


@functools.lru_cache(maxsize=1)
def _cross_hits():
    """-> {file: [(title row, function, function, (the second's lines)),
    ...]}: every pair of two different functions of one English song whose
    first blocks (`_first_blocks`) print one line in the same text at a
    place the declared pairing aligns: the same place when the two blocks
    hold as many lines, anywhere when they do not (the rule
    `compare_returns` declares). A pair in which either block holds a
    printed pointer (`_pointer`) is left out: a pointer makes the whole pair
    a stub, which measures no line. The functions of a pair are in name
    order, as the sweep keys them, and a line is a sung line that holds a
    word."""
    out = {}
    for name, _ in CL.collection():
        for song in _raw_songs(name):
            firsts = _first_blocks(song)
            names = sorted(firsts)
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    if any(_pointer(l) for l in firsts[a] + firsts[b]):
                        continue
                    x, y = ([l for l in firsts[f] if CL.words_of(l)]
                            for f in (a, b))
                    shared = ([p for p, q in zip(x, y) if p == q]
                              if len(x) == len(y) else
                              [p for p in x if p in y])
                    if shared:
                        out.setdefault(name, []).append(
                            (song["title_row"], a, b, tuple(y)))
    return out


def test_which_pairs_may_be_asked_is_the_whole_design():
    c = corpus_scan()
    rate = c["cross_shared"] / c["cross_pairs"]
    print("\n10. THE CROSS-FUNCTION REPRISE — the asked set, priced")
    print(f"\n   Every UNORDERED pair of two DIFFERENT declared functions "
          f"inside one song,\n   first block against first block, over the "
          f"same {c['files']} files:")
    print(f"     pairs compared           : {c['cross_pairs']:,}")
    print(f"     >= 1 whole line in common: {c['cross_shared']:,}  "
          f"({rate:.1%})")
    for p, n in c["cross_by_pair"].most_common():
        h = c["cross_shared_by_pair"][p]
        print(f"       {p[0]+'/'+p[1]:20} {n:>5} asked  {h:>4} shared  "
              f"{h/n:>6.1%}")
    print(f"     kinds: {dict(c['cross_kinds'].most_common(6))}")

    # REPINNED 2026-08-28 (M-47/M-27): ~~922~~ -> 896. The 26 pairs that
    # left were built on blocks whose lines were a wrapped note's leaking
    # tail — editorial prose compared as though it were a section. NOT ONE
    # of the 61 shared-line pairs left, so the false-positive story below
    # sharpens: the rate RISES to 6.8% because the population shrank by
    # exactly the pairs that were never songs.
    # REPINNED 2026-09-15: 896 -> 888 after apparatus-only mark removal.
    # The 61 shared-line pairs remain, so their rate is now 6.9% (was 6.8%).
    # 2026-09-16: one file's printed-label recovery: 888 -> 896 pairs;
    # 61 -> 60 shared lines after the mislabeled first verse becomes chorus.
    # 2026-10-04: 896 -> 947 pairs. +73 with one hymnal's refrain hymns,
    # -1 after M-25(a), -21 after the
    # label and apparatus pass took apparatus-headed blocks out of songs.
    check("the corpus can supply cross-function pairs at all — four "
          "functions, so six possible pairings",
          c["cross_pairs"] == 947 and len(c["cross_by_pair"]) == 5,
          f"{c['cross_pairs']:,} pairs over {len(c['cross_by_pair'])} of the "
          f"6 possible pairings ({sorted(c['cross_by_pair'])}); "
          f"burden/refrain never co-occur in one song, which is itself the "
          f"corpus saying the two marks are one printer's choice")
    # REPINNED 2026-08-20 (Tier-1): 51 of 889 (5.7%) -> 61 of 922 (6.6%).
    # The 10 new shared lines are the war-song shape — a chorus that sings
    # a line the verse also sings (one such song's own refrain line) — and
    # the check below this one still holds: none lands in the asked set.
    # REPINNED 2026-08-28: 61 of ~~922 (6.6%)~~ 896 (6.8%) — the shared
    # count is UNMOVED and only the denominator fell (M-47's follow rule).
    # REPINNED 2026-10-04: 60 of 896 (6.7%) -> 84 of 947 (8.9%). The 24 new
    # shared lines are ALL that hymnal's refrain hymns (21 new `eng_hymn_*`
    # items, plus three appended to two other hymn files), each pair's
    # shared line listed in the base-vs-HEAD diff of `corpus_scan`'s
    # examples and checked against its hymn on 2026-10-05: the gospel-hymn
    # shape. In 23 the refrain sings a verse's closing line again; in one it
    # sings the verse's opening line -- ~~all 24 the closing line~~,
    # corrected 2026-10-05. Either
    # way it is a verse line the refrain also sings -- the same class as the
    # war-song chorus line below -- and every one is a refrain/verse pair, so
    # the check after this one still holds.
    check("ASKING EVERY PAIR WOULD BE WRONG 8.9% OF THE TIME — this is the "
          "number the declared asked set exists for",
          c["cross_shared"] == 84 and abs(rate - 0.0887) < 0.001,
          f"{c['cross_shared']} of {c['cross_pairs']:,} pairs share a whole "
          f"line under the declared normalisation, and NOT ONE is a reprise: "
          f"they are refrain lines a printer set inside the verse, or a "
          f"war-song chorus line the verse itself sings. On a "
          f"21-function vocabulary that is 420 ordered questions per song at "
          f"this error rate — doctrine 61, a rule that fires more often is "
          f"not a better rule")
    check("and the pairs that carry it are exactly the ones the default "
          "convention does NOT ask",
          not (set(c["cross_shared_by_pair"])
               & {tuple(sorted(p)) for p in G.POPULAR_SONG.reprises}),
          f"measured: {sorted(c['cross_shared_by_pair'])}; asked by "
          f"POPULAR_SONG: {[tuple(p) for p in G.POPULAR_SONG.reprises]} — "
          f"disjoint, so every one of the {c['cross_shared']} is silent under "
          f"the shipped default")

    # THE LIMIT OF THIS EVIDENCE, STATED. `MARK_FUNCTION` reads five marks
    # onto four functions and none of them is an intro, an outro or a
    # reprise, so no printed block in this corpus can WITNESS one of the
    # three pairs the convention does ask. This measurement bounds the false
    # positives and says nothing about the true positives, and pretending
    # otherwise would be doctrine 20 pointed at a corpus.
    check("the corpus cannot witness the asked pairs, and the reason is in "
          "`MARK_FUNCTION` rather than in an argument",
          not ({fn for p in G.POPULAR_SONG.reprises for fn in p}
               & set(G.MARK_FUNCTION.values())
               & {"intro", "outro", "reprise"}),
          f"marks read: {sorted(set(G.MARK_FUNCTION.values()))}; functions "
          f"the asked pairs name: "
          f"{sorted({fn for p in G.POPULAR_SONG.reprises for fn in p})}. The "
          f"printed record marks verses and repetends and does not mark a "
          f"song's opening or its close, so the positive side of this check "
          f"rests on the vocabulary's own glosses and is labelled as doing so")

    # HITS, DRAWN AND LOCATED. A rate with no instance under it is doctrine
    # 58's bare count: a number a later edit can make true again by accident.
    # Each drawn hit must be among the sweep's shared pairs, keyed by its
    # file and its two functions, with a recorded line whose words the
    # second block also sings (the sweep records the first block's line).
    pool = _cross_hits()
    drawn = _draw_from(pool, _CROSS_DRAWN, "song-function/cross-hit")
    lost = [(fname, row, a, b) for fname, (row, a, b, second) in drawn
            if not any(e[0] == fname and (e[2], e[3]) == (a, b)
                       and CL.words_of(e[5]) in [CL.words_of(l)
                                                 for l in second]
                       for e in c["cross_examples"])]
    check("the rate has instances under it: drawn songs whose first blocks "
          "print a shared line are among the sweep's shared pairs",
          not lost,
          f"{len(drawn) - len(lost)} of {len(drawn)} drawn hits located, of "
          f"{sum(len(v) for v in pool.values())} the rule finds in "
          f"{len(pool)} files: "
          f"{[(f, a, b) for f, (_, a, b, _) in drawn]}"
          + (f"; NOT AMONG THE SWEEP'S: {lost}" if lost else "")
          + f" (LYRIC_DRAW_SEED={CL.seed()})")

    # THE PRIMITIVE ITSELF, ON THE CORPUS'S OWN BLOCKS. The claim gap 7 makes
    # is that `compare_returns` was always able to do this and was never
    # asked; the cheapest proof is that the corpus sweep above called it
    # 889 times across two different functions and it answered every one.
    check("`compare_returns` resolved every cross-function pair to a named "
          "kind — the primitive needed nothing added to be asked this",
          sum(c["cross_kinds"].values()) == c["cross_pairs"]
          and set(c["cross_kinds"]) <= set(dict(G.VARIATION_KINDS)),
          f"{len(c['cross_kinds'])} kinds used; the same ladder section 6 "
          f"runs on same-function returns, on pairs it was never handed")


#: A printed label at the head of a line: a capitalised word and a full
#: stop, in italics or not, before the words. This file reads it as the
#: line's speaker; the rule reads only that shape, so a title of address
#: that opens a line (a word like Mr and its full stop) reads as one too.
_LABEL = re.compile(r"_?([A-Z][A-Za-z]*)\._?\s+\S")


@functools.lru_cache(maxsize=1)
def _dialogues():
    """-> {file: [(sung lines, ((call, response), ...)), ...]}: every song of
    an English song file (`_raw_songs`; its sung lines in order, across its
    blocks) that holds six or more sung lines and prints labels at the
    heads of its lines (`_LABEL`), where some labelled line comes next
    after a line with another label. Each pair is (a labelled line, the
    next labelled line) when their labels differ, both counted from 1 among
    the song's sung lines: by this file's rule the second label's line
    answers the first."""
    out = {}
    for name, _ in CL.collection():
        for song in _raw_songs(name):
            lines = tuple(l for b in song["blocks"] for l in b["lines"])
            turns = [(k, _LABEL.match(l).group(1))
                     for k, l in enumerate(lines, 1) if _LABEL.match(l)]
            answers = tuple((c, r) for (c, x), (r, y) in zip(turns, turns[1:])
                            if x != y)
            if len(lines) >= 6 and answers:
                out.setdefault(name, []).append((lines, answers))
    return out


def test_answer_and_call_response_relations():
    """A-2: real printed answers survive the blueprint/report/CLI path."""
    import copy
    import subprocess
    import tempfile
    from quality.line_relations import read_line_relations
    from quality.meter import validate_blueprint
    from quality.fit import from_blueprint

    print("\n11. A-2 directed answer and call-and-response declarations")
    # The exemplar is a song with printed line labels DRAWN from the
    # collection (`_dialogues`: a file first, then a song in it), and the
    # answers declared on it are the pairs this file's rule reads off those
    # labels. Nothing here asks the module which lines answer.
    (fname, (texts, answers)), = _draw_from(_dialogues(), 1,
                                            "song-function/dialogue")
    texts, n = list(texts), len(texts)

    def speaker(k):
        got = _LABEL.match(texts[k - 1])
        return got.group(1) if got else None
    check("CONTROL: the drawn song prints labels at the heads of its lines, "
          "and each declared answer is a line labelled otherwise than its "
          "call",
          n >= 6 and bool(answers)
          and all(c < r and speaker(c) and speaker(r)
                  and speaker(c) != speaker(r) for c, r in answers),
          f"{fname}: {n} lines, {len(answers)} answers "
          f"(LYRIC_DRAW_SEED={CL.seed()})")
    bp = {"sections": [{"name": "verse", "function": "verse", "bars": n,
                        "meter": {"beats": 4, "unit": 4}}],
          "lines": [{"text": t, "bar": i + 1, "section": "verse"}
                    for i, t in enumerate(texts)],
          "line_relations": [{"kind": "answer", "call": c, "response": r,
                              "source": "the song's printed line labels"}
                             for c, r in answers]}
    snapshot = copy.deepcopy(bp)
    song, _ = G.song_from_blueprint(bp)
    report = G.song_function_report(song)["line_relations"]
    check("reader preserves source, direction, role and all corpus words",
          bp == snapshot and report["count"] == len(answers)
          and report["state"] == "present"
          and [(r["call_text"], r["response_text"]) for r in report["rows"]]
          == [(texts[c - 1], texts[r - 1]) for c, r in answers]
          and all(r["response_role"] == "answer" and r["source"]
                  for r in report["rows"]))
    # DRAWN (the owner's rule of 1 Dec 2026): the revised answer is a drawn
    # line the exemplar does not hold, set on the first declared answer.
    revised = CL.lines(1, "song-function/revised-answer",
                       where=lambda l: _plain_line(3, 8)(l) and l not in texts)[0]
    song.lines[answers[0][1] - 1].text = revised
    check("report reads current draft words rather than a stored snapshot",
          song.line_relation_report()["rows"][0]["response_text"] == revised)
    blind = copy.deepcopy(bp)
    del blind["line_relations"]
    empty = dict(blind, line_relations=[])
    check("printed labels and repeated calls do not infer relationships",
          G.song_from_blueprint(blind)[0].line_relation_report()["state"] == "undeclared"
          and G.song_from_blueprint(empty)[0].line_relation_report()["state"] == "empty")
    pair = dict(kind="call_and_response", call=1, response=4,
                source="writer declaration", call_voice="leader", response_voice="group")
    voices = dict(blind, line_relations=[pair, dict(pair, response=2), dict(pair, call=3)])
    rows = G.song_function_report(G.song_from_blueprint(voices)[0])["line_relations"]["rows"]
    check("nonadjacent, shared-call and shared-response links keep voice roles",
          len(rows) == 3 and rows[0]["call_voice"] == "leader"
          and rows[0]["response_voice"] == "group" and rows[0]["response_role"] == "response"
          and rows[0]["response"] == 4)
    malformed = [None, {}, [dict(pair, kind="rhyme")], [dict(pair, kind=[])],
                 [dict(pair, call=True)], [dict(pair, call=1.0)], [dict(pair, call=0)],
                 [dict(pair, response=n + 1)], [dict(pair, response=1)],
                 [dict(pair, call=5)], [dict(pair, source=" ")],
                 [dict(pair, response_voice=[])], [dict(pair, typo=True)], [pair, pair]]
    check("shared validator and both blueprint readers refuse malformed links",
          all(_raises(lambda reader=reader, rows=rows: reader(dict(blind, line_relations=rows)),
                      ValueError)
              for rows in malformed
              for reader in (validate_blueprint, G.song_from_blueprint, from_blueprint)))
    repeated = copy.deepcopy(voices)
    repeated["sections"] = [dict(bp["sections"][0], bars=2),
                             dict(bp["sections"][0], bars=n - 2)]
    check("repeated section names do not permit links across block instances",
          _raises(lambda: G.song_from_blueprint(repeated), ValueError)
          and _raises(lambda: read_line_relations([pair], [None] * n), ValueError))
    # CLI must print the actual link and words, not merely static explanation.
    with tempfile.TemporaryDirectory() as tmp:
        file = os.path.join(tmp, "blueprint.json")
        with open(file, "w") as fh:
            json.dump(voices, fh)
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "lyric_harness.py"),
                               "function", file], capture_output=True, text=True)
    check("function CLI consumes and renders the declared directed relationship",
          proc.returncode == 0 and "call_and_response: L1 -> L4" in proc.stdout
          and "response (group): " + texts[3] in proc.stdout,
          proc.stderr[-1000:])


# ---------------------------------------------------------------------------
# THE CONTRAST TRUTH TABLE (#676). Every expectation below is read off the
# table agreed on #664 (rows 1-8 and decision D1), not off the code: each
# song is built so that the rhyme inventory is the ONLY channel that can
# separate (same meter, bars, line count, duration, downbeat and words per
# line on both sides), and every end word is either a plain CMUdict word or
# a nonsense string no dictionary holds.
#
# DRAWN (the owner's rule of 1 Dec 2026: no written lines or word tables in
# tests). Every end word is a drawn word of one syllable and one dictionary
# reading, each the last word of a sung line of the collection: a family of
# eight on one rhyme (`EIGHT`; the verses end on its first two) and three
# rhyme pairs on three other rhymes (`N1/N2`, the verses' second pair, and
# `H1/H2` and `S1/S2`, a bridge's own). A rhyme key is read off the
# dictionary (`_key`: the word's phones from its vowel, stress marks
# dropped), never off the reader under test and never judged by hand. The
# line every end word closes is a drawn line without its last word. The
# strings no dictionary reads are drawn too. `UNREAD`, the one the rows
# below set among read words, is spelled like a word (`_spelled_nonword`),
# so a reader that guesses a word's sound from its letters reads it and
# fails these rows; the other three have no vowel letter (`CL.nonword`),
# each of its own length so no two are alike.


def _spelled_nonword(tag, pairs=3):
    """-> a drawn string spelled like a word that no dictionary reads:
    `pairs` drawn consonant letters, each followed by a drawn vowel letter.
    It is chosen by the dictionary and its own spelling, never by the reader
    under test. It ends on a vowel letter, so no ending the reader strips
    before it looks a word up is there to strip."""
    rng = random.Random(f"{CL.seed()}/{tag}/spelled-nonword")
    while True:
        w = "".join(rng.choice("bcdfghjklmnpqrstvwxz") + rng.choice("aeiou")
                    for _ in range(pairs))
        if w not in CL.cmudict():
            return w


UNREAD = _spelled_nonword("song-function/contrast/unread/0")
NONSENSE = (UNREAD,) + tuple(
    CL.nonword(f"song-function/contrast/unread/{k}", length=6 + k)
    for k in range(1, 4))


def _mono(w):
    """One syllable, one reading, and no R straight after the vowel. The
    reader under test folds a vowel before R into a class of its own, so
    its key for such a word is not the dictionary's phones, and `_key`
    could not state it."""
    key = CL.end_key(w, "rhyme")
    return (CL.syllables(w) == 1 and DB.one_reading(w)
            and key is not None and key[1:2] != ("R",))


def _key(w):
    return " ".join(CL.end_key(w, "rhyme"))


def _contrast_words():
    size = collections.Counter(
        CL.end_key(w, "rhyme")
        for w in {w for ws in CL._end_words().values() for w in ws}
        if _mono(w))
    first = CL.draw_words(
        1, "song-function/contrast/family",
        where=lambda w: _mono(w) and size[CL.end_key(w, "rhyme")] >= 8
    )[0]["word"]
    key = CL.end_key(first, "rhyme")
    # A partner draw: these seven are drawn from the words that rhyme with
    # the first, which is drawn from the floor of files above. What one
    # drawn word leaves can span fewer files than the floor, so the floor
    # is not asked of it again.
    family = [first] + [d["word"] for d in CL.draw_words(
        7, "song-function/contrast/family/rest", min_files=1,
        where=lambda w: (_mono(w) and w != first
                         and CL.end_key(w, "rhyme") == key))]
    pairs, keys = [], {key}
    for x, y in CL.draw_word_pairs(60, "song-function/contrast/pairs",
                                   where=_mono):
        if CL.end_key(x, "rhyme") not in keys and len(pairs) < 3:
            keys.add(CL.end_key(x, "rhyme"))
            pairs.append((x, y))
    assert len(pairs) == 3, f"three more rhymes (LYRIC_DRAW_SEED={CL.seed()})"
    return family, pairs


EIGHT, ((N1, N2), (H1, H2), (S1, S2)) = _contrast_words()
E1, E2 = EIGHT[:2]
KEY_E, KEY_S = _key(E1), _key(S1)
VERSE_ENDS = [E1, E2, N1, N2]
FRAME = " ".join(_bare(CL.lines(
    1, "song-function/contrast/frame",
    where=_plain_line(6, 8))[0]).split()[:-1])
#: The channels a side with no lines cannot carry (D1), named here from the
#: table rather than imported from the module under test.
LINE_CHANNELS = ("line_duration", "downbeat_rate", "line_length",
                 "rhyme_inventory")


def _contrast_song(bridge_ends, verse_ends=VERSE_ENDS):
    s = G.Song(sections=[G.Section("v1", 8, G.Meter(4, 4), function="verse"),
                         G.Section("br", 8, G.Meter(4, 4), function="bridge"),
                         G.Section("v2", 8, G.Meter(4, 4), function="verse")]
               ).layout()
    lines = []
    for start, ends in ((1, verse_ends), (9, bridge_ends), (17, verse_ends)):
        for k, w in enumerate(ends):
            lines.append(G.Line(f"{FRAME} {w}",
                                bar=start + 2 * k, duration=F(4)))
    s.lines = lines
    return s


def _row(bridge_ends, key=True, **kw):
    song = _contrast_song(bridge_ends, **kw)
    f, r, ch = G.bridge_contrast(song, rhyme_key=G.rime_cmudict() if key
                                 else None)
    rep = G.song_function_report(song, rhyme_key=G.rime_cmudict() if key
                                 else None)
    return ({x.code for x in f}, [x.code for x in r], ch,
            (rep["asked"], rep["answered"], rep["refused"]))


def test_the_contrast_truth_table():
    print("\n12. BRIDGE CONTRAST — the rhyme channel's truth table (#676)")
    check("fixture: NONSENSE[0] has vowel letters and the other three have "
          "none", [any(c in "aeiou" for c in w) for w in NONSENSE]
          == [True, False, False, False], str(NONSENSE))
    for k, w in enumerate(NONSENSE):
        check(f"fixture: NONSENSE[{k}] is unread by the declared reader",
              G.rime_cmudict()(w) is None, repr(w))
    # The report asks five questions of every song below; the two refusals
    # every one of them carries (no chorus, no hook) are the same and not
    # about contrast, so the contrast question alone moves the counts.
    BASE = (5, 3, 2)

    f, r, ch, n = _row([H1, H2, S1, S2], key=False)
    check("row 1: no reader -> rhyme channel refused, unchanged",
          ch["rhyme_inventory"].get("separates") is None
          and r == ["CHANNEL_NOT_MEASURED"] and n == (5, 2, 3), (ch["rhyme_inventory"], r, n))

    f, r, ch, n = _row([E1, H2, S1, S2])
    rc = ch["rhyme_inventory"]
    check("row 2: a shared key, every end word read -> does not separate, "
          "complete, answered",
          rc.get("separates") is False and rc.get("coverage") == "complete"
          and rc.get("shared") == [KEY_E] and "witness" not in rc and not r
          and "BRIDGE_IS_A_VERSE" in f and n == BASE, (rc, r, f, n))

    f, r, ch, n = _row([E1, UNREAD, S1, S2])
    rc = ch["rhyme_inventory"]
    check("row 3: a shared key with an unread end word -> STILL does not "
          "separate (the shared key is a witness), answered with partial "
          "coverage, never refused",
          rc.get("separates") is False and rc.get("coverage") == "partial"
          and rc.get("unread") == 1 and rc.get("witness") == [KEY_E] and not r
          and "BRIDGE_IS_A_VERSE" in f and n == BASE, (rc, r, f, n))

    f, r, ch, n = _row([H1, H2, S1, S2])
    rc = ch["rhyme_inventory"]
    check("row 4: disjoint and complete -> separates, answered",
          rc.get("separates") is True and rc.get("coverage") == "complete"
          and ch["_separating"] == ["rhyme_inventory"] and not r and not f
          and n == BASE, (rc, r, f, n))

    f, r, ch, n = _row([H1, UNREAD, S1, S2])
    rc = ch["rhyme_inventory"]
    check("row 5: disjoint known keys plus an unread end word -> NOT "
          "'separates' (the unread word could be the shared key): not "
          "checked, refused with the count, and it does not vote",
          rc.get("separates") is None and rc.get("unread") == 1
          and f"end words not read (1: {UNREAD!r})" in rc.get("why", "")
          and rc.get("unread_words") == [UNREAD]
          and r == ["CHANNEL_NOT_MEASURED"] and "rhyme_inventory" not in ch["_separating"]
          and n == (5, 2, 3), (rc, r, n))

    f, r, ch, n = _row(list(NONSENSE))
    rc = ch["rhyme_inventory"]
    check("row 6: every bridge end word unread -> NOT 'does not separate' "
          "(an empty known set proves nothing): not checked, refused",
          rc.get("separates") is None and rc.get("unread") == 4
          and rc["bridge"] == [] and r == ["CHANNEL_NOT_MEASURED"]
          and n == (5, 2, 3), (rc, r, n))
    check("rows 5-6: a vote-less rhyme channel leaves the other six to "
          "speak, and they do not separate -- the finding names the gap",
          "BRIDGE_IS_A_VERSE" in f)

    for key in (True, False):
        f, r, ch, n = _row([], key=key)
        na = [c for c in LINE_CHANNELS if ch.get(c, {}).get("applicable") is False]
        check(f"row 7 (D1, advisory, reader={key}): a wordless bridge -> every "
              "line channel is NOT APPLICABLE, with no refusal and no "
              "'no key was declared' reason",
              sorted(na) == sorted(LINE_CHANNELS) and not r
              and all("no sung words in the bridge" in ch[c].get("why", "") for c in na)
              and ch["_separating"] == ["line_count"] and n == BASE,
              (ch, r, n))

    rhyme_only = type("RhymeOnly", (), {"name": "rhyme only",
                                        "contrast_channels": ("rhyme_inventory",)})
    nothing = type("Nothing", (), {"name": "nothing", "contrast_channels": ()})
    song = _contrast_song([E1, E2, N1, N2])
    for label, conv, key in (("every requested channel unmeasured", rhyme_only, None),
                             ("no channel requested", nothing, G.rime_cmudict())):
        f, r, _ = G.bridge_contrast(song, convention=conv, rhyme_key=key)
        check(f"row 8 ({label}): BRIDGE_IS_A_VERSE is NOT emitted on nothing, "
              "and the question is refused rather than passed",
              not f and [x.code for x in r] == ["CHANNEL_NOT_MEASURED"],
              ([x.code for x in f], [x.code for x in r]))
    # D1 meets row 8 (3PO, #685 review): a wordless bridge under a
    # convention asking ONLY line channels. Every requested channel is
    # inapplicable, so the question does not arise: no finding, no refusal,
    # and it is in none of the report's three counts -- unlike a convention
    # that requests nothing, which is refused above.
    wordless = _contrast_song([])
    f, r, ch = G.bridge_contrast(wordless, convention=rhyme_only,
                                 rhyme_key=G.rime_cmudict())
    check("D1 x row 8 (every requested channel inapplicable): not "
          "applicable -- no finding, no refusal",
          not f and not r and ch.get("_not_applicable") is True
          and "not applicable" in ch.get("_outcome", "")
          and ch.get("rhyme_inventory", {}).get("applicable") is False,
          ([x.code for x in f], [x.code for x in r], ch))
    import dataclasses
    rhyme_only_full = dataclasses.replace(
        G.POPULAR_SONG, contrast_channels=("rhyme_inventory",))
    check("D1 x row 8: the outcome names the wordless side -- the bridge here",
          ch.get("_outcome", "").startswith(
              "not applicable: no sung words in the bridge,"),
          ch.get("_outcome"))
    # The comparator wordless, the bridge sung (3PO, #685): the outcome and
    # every channel reason name the verse, never the bridge.
    f, r, chv = G.bridge_contrast(
        _contrast_song([H1, H2, S1, S2], verse_ends=[]),
        convention=rhyme_only, rhyme_key=G.rime_cmudict())
    check("D1 x row 8, comparator wordless: not applicable, and the reason "
          "names the verse, not the bridge",
          not f and not r and chv.get("_not_applicable") is True
          and chv.get("_outcome", "").startswith(
              "not applicable: no sung words in the verse,")
          and "bridge" not in chv.get("_outcome", "")
          and "no sung words in the verse" in
          chv.get("rhyme_inventory", {}).get("why", ""),
          chv)
    rep_na = G.song_function_report(wordless, rhyme_key=G.rime_cmudict(),
                                    convention=rhyme_only_full)
    rep_one = G.song_function_report(_contrast_song([H1, H2, S1,
                                                     S2]),
                                     rhyme_key=G.rime_cmudict(),
                                     convention=rhyme_only_full)
    check("D1 x row 8: the inapplicable contrast is in none of the three "
          "counts (one question fewer than the same convention on a worded "
          "bridge), and refuses nothing",
          (rep_na["asked"], rep_na["answered"], rep_na["refused"])
          == (rep_one["asked"] - 1, rep_one["answered"] - 1,
              rep_one["refused"])
          and "CHANNEL_NOT_MEASURED" not in
          [x.code for x in rep_na["refusals"]],
          ((rep_na["asked"], rep_na["answered"], rep_na["refused"]),
           (rep_one["asked"], rep_one["answered"], rep_one["refused"])))

    # The finding claims equality only on what was measured (3PO, #685).
    f, _, _ = G.bridge_contrast(_contrast_song([E1, E2, N1, N2]),
                                convention=rhyme_only,
                                rhyme_key=G.rime_cmudict())
    ev = next((x.evidence for x in f if x.code == "BRIDGE_IS_A_VERSE"), "")
    check("BRIDGE_IS_A_VERSE names only the channels it measured and claims "
          "nothing about the rest",
          "channels measured: ['rhyme_inventory']" in ev
          and "No measured channel (end-rhyme sounds) establishes "
              "separation from the verse" in ev
          and "meter" not in ev.split("channels measured")[1]
          and "Channels not measured are not judged" in ev,
          ev)
    # Shared but not identical (3PO, #685): the bridge's two rhyme sounds
    # (E1's and S1's) against the verse's (E1's and N1's) share one, E1's,
    # and differ in the other, so the bridge does not separate -- and is not
    # the same.
    f, _, ch = G.bridge_contrast(_contrast_song([E1, S1, S2, E2]),
                                 convention=rhyme_only,
                                 rhyme_key=G.rime_cmudict())
    ev = next((x.evidence for x in f if x.code == "BRIDGE_IS_A_VERSE"), "")
    msg = next((x.message for x in f if x.code == "BRIDGE_IS_A_VERSE"), "")
    rc = ch.get("rhyme_inventory", {})
    check("a shared-but-different rhyme inventory does not separate and is "
          "never described as the same, matching, or label-only",
          rc.get("separates") is False and rc.get("bridge") != rc.get("against")
          and ev and msg and not any(w in t.lower() for t in (ev, msg)
                                     for w in ("same ", "matches",
                                               "is a verse", "does not differ",
                                               "only thing that sets it apart"))
          and "not identity" in ev
          and msg == ("no measured channel establishes separation of the "
                      "bridge from the verse"),
          (rc, msg, ev))

    # The rhyme inventory itself keeps its meaning for every other reader:
    # the KNOWN keys, and only those.
    br = _contrast_song([E1, UNREAD, S1, S2])
    v = G._channel_values(br, br.instances_of("bridge"), G.rime_cmudict())
    check("the inventory is still the known keys; the unread count rides beside it",
          v["rhyme_inventory"] == {KEY_E, KEY_S} and v.get("_rhyme_unread") == 1
          and v.get("_end_words") == 4, v)


def test_the_contrast_truth_table_reaches_certification():
    print("\n13. BRIDGE CONTRAST — what the truth table does to certification")
    from quality.revise import Reviser

    def bp(bridge_ends):
        song = _contrast_song(bridge_ends)
        texts = [l.text for l in song.lines]
        secs = [dict(name=s.name, function=s.function, bars=s.bars,
                     start_bar=s.start_bar, meter={"beats": 4, "unit": 4})
                for s in song.sections]
        return texts, {"sections": secs,
                       "lines": [dict(text=l.text, bar=l.bar, beat=1, duration=4)
                                 for l in song.lines]}

    R = Reviser()
    status = {}
    for name, ends in (("row 3", [E1, UNREAD, S1, S2]),
                       ("row 4", [H1, H2, S1, S2]),
                       ("row 5", [H1, UNREAD, S1, S2]),
                       ("row 7", [])):
        texts, blueprint = bp(ends)
        cov = []
        R._function_findings(texts, blueprint, coverage_out=cov)
        status[name] = next(o["status"] for o in cov if o["id"] == "function:draft")
    check("a witnessed non-separation (row 3), a complete separation (row 4) "
          "and a wordless advisory bridge (row 7) leave the function layer "
          "answered; an unjudged one (row 5) withholds it (report Q20)",
          status == {"row 3": "answered", "row 4": "answered",
                     "row 5": "refused", "row 7": "answered"}, status)


def _ending_on(text, word):
    """The line with its last word replaced by `word`."""
    return " ".join(text.split()[:-1] + [word])


def _witness_song():
    """-> (blueprint, first, second): the drawn function song with the end
    words of its verses and its bridge set by role. Two verse lines end on a
    drawn rhyme pair (`first`, then `second`); the bridge's second line ends
    on `second` too; every other verse line ends on a drawn word of another
    rhyme, and the bridge's first line on a drawn word whose rhyme no verse
    line has. So the bridge and the verses share one rhyme key, with known
    words on each side, and the expectations below follow from this layout
    and from the dictionary (`_key`), not from the reader under test."""
    bp = DB.moonlight()
    first, second = CL.draw_word_pairs(
        1, "song-function/witness/pair", where=_mono)[0]
    shared = CL.end_key(first, "rhyme")
    others = [d["word"] for d in CL.draw_words(
        10, "song-function/witness/verse",
        where=lambda w: (_mono(w) and CL.end_key(w, "rhyme") != shared
                         and w not in (first, second)))]
    taken = {CL.end_key(w, "rhyme") for w in others} | {shared}
    apart = CL.draw_words(
        1, "song-function/witness/bridge",
        where=lambda w: _mono(w) and CL.end_key(w, "rhyme") not in taken
    )[0]["word"]
    verse = [i for i, l in enumerate(bp["lines"])
             if l["section"].startswith("verse")]
    bridge = [i for i, l in enumerate(bp["lines"])
              if l["section"] == "bridge"]
    assert len(verse) == 12 and bridge == [12, 13], (verse, bridge)
    ends = dict(zip(verse, [others[0], first] + others[1:6] + [second]
                    + others[6:]))
    ends.update({bridge[0]: apart, bridge[1]: second})
    for at, word in ends.items():
        bp["lines"][at]["text"] = _ending_on(bp["lines"][at]["text"], word)
    return bp, first, second


def test_the_contrast_witness_names_its_words():
    print("\n#676 follow-up: the shared rhyme keys come with their words, "
          "and the CLI prints the contrast table (Jony's repro 6608139471)")
    import copy
    import subprocess
    import tempfile
    # DRAWN (the owner's rule of 1 Dec 2026): the function song is built by
    # `quality/fixtures/drawn_blueprints.py` and its end words are set by
    # role in `_witness_song`. `W1` and `W2` are the rhyme pair two verse
    # lines end on; the two strings no dictionary reads are drawn too.
    bp, W1, W2 = _witness_song()
    KW = _key(W1)
    Z1 = CL.nonword("song-function/witness/unread")
    Z2 = CL.nonword("song-function/witness/unread-2")
    key = G.rime_cmudict()
    # Lines 12 and 13 are the bridge. The second case ends the bridge's
    # first line on W1; the third ends its second line on an unread string.
    framed = copy.deepcopy(bp)
    framed["lines"][12]["text"] = _ending_on(bp["lines"][12]["text"], W1)
    unread = copy.deepcopy(framed)
    unread["lines"][13]["text"] = _ending_on(bp["lines"][13]["text"], Z1)
    # The expected words follow from the layout: the verses end on W1 and
    # then W2; the bridge ends as each case sets it.
    for label, obj, want in (
            ("as is", bp, {"key": KW, "bridge": [W2],
                           "against": [W1, W2]}),
            ("both", framed, {"key": KW, "bridge": [W1, W2],
                               "against": [W1, W2]}),
            ("unread", unread, {"key": KW, "bridge": [W1],
                               "against": [W1, W2]})):
        song, _ = G.song_from_blueprint(obj)
        row = G.bridge_contrast(song, rhyme_key=key)[2]["rhyme_inventory"]
        check(f"{label}: the shared key comes with the words on each side",
              row.get("shared_words") == [want], str(row.get("shared_words")))
        check(f"{label}: the key lists are unchanged (machines keep them)",
              row.get("shared") == [KW] and row.get("separates") is False,
              str(row))
    for label, obj in (("as is", bp), ("both", framed), ("unread", unread)):
        song, _ = G.song_from_blueprint(obj)
        f = G.bridge_contrast(song, rhyme_key=key)[0]
        check(f"{label}: no BRIDGE_IS_A_VERSE when another channel separates",
              "BRIDGE_IS_A_VERSE" not in {x.code for x in f},
              str([x.code for x in f]))
    # THE #685 ROWS, UNCHANGED SEMANTICS, NOW WITH WORDS. Row 2 (a shared
    # key, complete) and row 3 (the same key witnessed beside an unread end
    # word): the findings, refusals and counts are exactly what the truth
    # table pins, and the words follow from the drawn table -- the bridge
    # ends on E1, the verses on E1 and E2 (KEY_E).
    BASE = (5, 3, 2)
    for label, ends, extra in (
            ("row 2", [E1, H2, S1, S2], {}),
            ("row 3", [E1, UNREAD, S1, S2],
             {"unread_words": [UNREAD], "witness": [KEY_E]})):
        f, r, ch, n = _row(ends)
        rc = ch["rhyme_inventory"]
        check(f"{label}: the shared key names its words on each side",
              rc.get("shared_words") == [{"key": KEY_E, "bridge": [E1],
                                          "against": [E1, E2]}],
              str(rc.get("shared_words")))
        check(f"{label}: findings, refusals and counts are unchanged",
              "BRIDGE_IS_A_VERSE" in f and not r and n == BASE
              and all(rc.get(k) == v for k, v in extra.items()),
              (f, r, n, rc))
        check(f"{label}: an unread end word is never listed as a rhyme word",
              not any(UNREAD in sw["bridge"] + sw["against"]
                      for sw in rc.get("shared_words") or ()))
    # THE CAP: eight verse words on one key are listed as the first six, in
    # line order. Every one of these is of the drawn family (KEY_E).
    eight = list(EIGHT)
    capped = G.Song(sections=[
        G.Section("v1", 16, G.Meter(4, 4), function="verse"),
        G.Section("br", 8, G.Meter(4, 4), function="bridge")]).layout()
    capped.lines = (
        [G.Line(f"{FRAME} {w}", bar=1 + 2 * k,
                duration=F(4)) for k, w in enumerate(eight)]
        + [G.Line(f"{FRAME} {w}", bar=17 + 2 * k,
                  duration=F(4)) for k, w in enumerate(
                      [EIGHT[7], H1, S1, S2])])
    rc = G.bridge_contrast(capped, rhyme_key=key)[2]["rhyme_inventory"]
    # CAPPED WHILE COLLECTING (3PO, #696): duplicates before the cap do not
    # use a slot, and the collected list itself never holds more than six.
    dup = G.Song(sections=[G.Section("v1", 20, G.Meter(4, 4),
                                     function="verse")]).layout()
    dup_words = [E1, E1, E2, E2, EIGHT[2], EIGHT[3], EIGHT[4], EIGHT[5],
                 EIGHT[6], EIGHT[7]]
    dup.lines = [G.Line(f"{FRAME} {w}", bar=1 + 2 * k,
                        duration=F(4)) for k, w in enumerate(dup_words)]
    collected = G._channel_values(dup, dup.sections, key)["_rhyme_words"]
    check("cap: collected while reading -- six distinct, duplicates skipped",
          collected == {KEY_E: [E1, E2, EIGHT[2], EIGHT[3], EIGHT[4], EIGHT[5]]},
          str(collected))
    check("cap: a key's words are capped at six, in line order",
          rc.get("shared_words") == [{"key": KEY_E, "bridge": [EIGHT[7]],
                                      "against": eight[:6]}],
          str(rc.get("shared_words")))
    check("unread: the witness keys still stand beside the words",
          row.get("witness") == [KW]
          and row.get("unread_words") == [Z1], str(row))
    lines = G.contrast_lines(G.bridge_contrast(
        G.song_from_blueprint(unread)[0], rhyme_key=key)[2])
    check("the printed table names the words, with the key in brackets",
          any(f"shared rhyme: {W1!r} (bridge) ~ {W1!r}, {W2!r} (verse)"
              f"   [key {KW}]" in l for l in lines), "\n".join(lines))
    check("the printed table states the aggregate apart from any channel "
          "(Don, #696)",
          "  overall: the bridge stands apart from the verse on bars, "
          "line_count, line_length" in lines, "\n".join(lines))
    row2 = G.contrast_lines(_row([E1, H2, S1, S2])[2])
    check("row 2: measured, nothing separates -> the cautious negative",
          "  overall: no measured channel establishes separation of the "
          "bridge from the verse" in row2, "\n".join(row2))
    # THE AGGREGATE NEVER TURNS "NOT MEASURED" INTO A NEGATIVE (3PO, #696).
    import dataclasses
    only = lambda chans: dataclasses.replace(  # noqa: E731
        G.POPULAR_SONG, contrast_channels=chans)

    def overall(ends, key=True, convention=G.POPULAR_SONG):
        ch = G.bridge_contrast(_contrast_song(ends), convention=convention,
                               rhyme_key=G.rime_cmudict() if key else None)[2]
        return [l for l in G.contrast_lines(ch) if "overall" in l]
    check("unjudged channels stay named beside a measured negative",
          overall([H1, H2, S1, S2], key=False)
          == ["  overall: no measured channel establishes separation of the "
              "bridge from the verse; not checked: rhyme_inventory"],
          str(overall([H1, H2, S1, S2], key=False)))
    check("every requested channel unmeasured -> not checked, not a negative",
          overall([H1, H2, S1, S2], key=False,
                  convention=only(("rhyme_inventory",)))
          == ["  overall: not checked -- no channel was measured"])
    check("no channel requested -> not checked, not a negative",
          overall([E1, H2, S1, S2], convention=only(()))
          == ["  overall: not checked -- no channel was requested"])
    wordless = G.contrast_lines(G.bridge_contrast(
        _contrast_song([]), convention=only(("rhyme_inventory",)),
        rhyme_key=G.rime_cmudict())[2])
    check("all inapplicable -> the not-applicable outcome, no overall line",
          not any("overall" in l for l in wordless)
          and any(l.startswith("  not applicable") for l in wordless),
          "\n".join(wordless))
    both = copy.deepcopy(unread)
    both["lines"][12]["text"] = _ending_on(bp["lines"][12]["text"], Z2)
    lines_both = G.contrast_lines(G.bridge_contrast(
        G.song_from_blueprint(both)[0], rhyme_key=key)[2])
    check("no 'not checked -- not checked' stutter (Don's nit, #696)",
          not any("not checked -- not checked" in l for l in lines_both)
          and any(l.split()[:4] == ["rhyme_inventory", "not", "checked:",
                                    "end"] for l in lines_both),
          "\n".join(lines_both))
    check("the printed table names the unread word",
          any(f"coverage partial: not read: {Z1!r}" in l for l in lines),
          "\n".join(lines))
    check("no reader declared: the rhyme row says not checked, and no words",
          any(l.split()[:3] == ["rhyme_inventory", "not", "checked"]
              for l in G.contrast_lines(G.bridge_contrast(
                  G.song_from_blueprint(bp)[0])[2]))
          and not any("shared rhyme" in l for l in G.contrast_lines(
              G.bridge_contrast(G.song_from_blueprint(bp)[0])[2])))
    # The CLI `function` verb printed findings and returned; the table never
    # reached a person at the command line.
    with tempfile.TemporaryDirectory() as tmp:
        bp_path = os.path.join(tmp, "function_song.blueprint.json")
        with open(bp_path, "w", encoding="utf-8") as fh:
            json.dump(bp, fh)
        proc = subprocess.run(
            [sys.executable, "-B", os.path.join(ROOT, "lyric_harness.py"),
             "function", bp_path, "--rhyme-key=cmudict"],
            cwd=ROOT, capture_output=True, text=True, timeout=600)
    out = proc.stdout
    check("the CLI `function` verb exits 0, as before (3PO, #696)",
          proc.returncode == 0, f"rc {proc.returncode}: {proc.stderr[-800:]}")
    check("the CLI `function` verb prints the contrast table and the words",
          "contrast: the bridge against the verse" in out
          and f"shared rhyme: {W2!r} (bridge) ~ {W1!r}, {W2!r} (verse)" in out
          and "overall: the bridge stands apart from the verse on bars, "
              "line_count, line_length" in out,
          out[-1500:])


#: How many drawn four-line drafts the titled-plan test may try before it
#: fails for want of one the untitled run finishes clean. Measured over 29
#: seeds when this was written: 55 of 84 drawn drafts were passed over, the
#: most at one seed twelve, and the default seed's first draft finishes
#: clean.
OPEN_DRAFT_TRIES = 20


def test_a_titled_plan_with_no_hook_can_finish():
    """ISSUE #676, 2026-11-12. A TITLE ON A PLAN THAT DECLARES NO HOOK.

    Under a form that asks for no return (`open`, the connector's default)
    the planner declares no hook and says why. `Reviser._function_findings`
    treated a declared title as a request for "is the title in the hook?",
    so the planner's own decision became a refused obligation: every titled
    song under the default form stopped at exit 2, and no choice of words
    could move it. Seven of the twenty audited trials could only leave by
    re-planning, which is how their rhyme requirements came to change.

    The earlier tests could not see it because each one stepped around the
    combination: the title tests search for a plan that declares a hook, and
    the open-form tests declare no title. This one is the matrix -- form x
    title -- on the real planner and the real grader, then the same song
    through the real `finish` verb, with the title as the only difference.
    """
    import subprocess
    import tempfile
    from quality import plan as P
    from quality.revise import Reviser
    print("\n14. a titled plan with no hook can finish (#676)")
    rv = Reviser()
    # DRAWN (the owner's rule of 1 Dec 2026): the title is two drawn words
    # and the filler is one drawn line, repeated as the written one was.
    title = " ".join(w.capitalize() for w in _new_words(
        2, "song-function/titled/title", set()))
    filler = CL.lines(1, "song-function/titled/filler",
                      where=_plain_line(6, 9))[0]

    def graded(plan, strip=()):
        lines = [filler] * plan["total_lines"]
        bp = P.fill_plan(plan, lines)
        for key in strip:
            bp.pop(key, None)
        cov = []
        found = rv._function_findings(lines, bp, cov)
        return bp, cov, found

    def row(cov, code):
        return [c["status"] for c in cov if c.get("code") == code]

    def fn_status(cov):
        return next(c["status"] for c in cov if c["id"] == "function:draft")

    # 2026-12-07, the owner: "Make every one of those tests draw catalog
    # forms by seed", and a plan takes no one rhyme kind for the whole song.
    # ~~`form="open"` and `form="verse-chorus"`, 16 lines, `relation=
    # "class:RHYME"`~~. Two catalog shapes drawn by seed stand in their
    # place: one with no section a hook could sit in, whose plan declares no
    # hook with or without a title, and one with a chorus, whose titled plan
    # declares one. Each is the first drawn shape that plans at seed 1.
    from quality import catalog_draw as CD
    hookish = ("chorus", "refrain", "hook", "postchorus")

    def first_planned(tag, where, ok):
        for contract in CD.draw(12, tag, where=where):
            try:
                plain_plan = P.make_plan(1, song_form=contract)
                titled_plan = P.make_plan(1, song_form=contract, title=title)
            except P.PlanRefused:
                continue
            if ok(plain_plan, titled_plan):
                return contract
        raise AssertionError(f"PREMISE: no drawn shape for {tag}")

    no_hook = first_planned(
        "song-function/titled/no-hook",
        lambda c: not any(r in hookish for r in CD.roles(c)),
        lambda a, b: not a.get("hook_slot") and not b.get("hook_slot"))
    with_hook = first_planned(
        "song-function/titled/hook", CD.has_role("chorus"),
        lambda a, b: bool(b.get("hook_slot")))
    for form, contract in ((f"no hook ({no_hook['id']})", no_hook),
                           (f"hook ({with_hook['id']})", with_hook)):
        for t in (None, title):
            plan = P.make_plan(1, song_form=contract, title=t)
            bp, cov, found = graded(plan)
            has_hook = bool(plan.get("hook_slot"))
            titled = "titled" if t else "untitled"
            check(f"{form!r}, {titled}: the function layer is ANSWERED — a "
                  f"planner-admitted declaration is never a refusal no draft "
                  f"could clear",
                  fn_status(cov) == "answered",
                  f"title={t!r} function:draft={fn_status(cov)} "
                  f"hook_slot={plan.get('hook_slot')}")
            check(f"{form!r}, {titled}: the missing hook is "
                  + ("not a question at all (a slot is declared)" if has_hook
                     else "DISCLOSED as not requested, never as answered"),
                  row(cov, "HOOK_UNDECLARED") == ([] if has_hook
                                                  else ["not_requested"]),
                  f"title={t!r} {row(cov, 'HOOK_UNDECLARED')}")
            check(f"{form!r}, {titled}: the blueprint carries the plan's "
                  f"own reason, and only when it declared no hook",
                  bool(bp["hook_slot_refused"]) == (not has_hook)
                  and bp["hook_slot_refused"] == plan["hook_slot_refused"],
                  f"title={t!r} " + repr(bp["hook_slot_refused"])[:120])

    plan = P.make_plan(1, song_form=no_hook, title=title)
    _bp, cov, found = graded(plan)
    note = next(f for f in found if f.code == "HOOK_UNDECLARED")
    check("the refusal note says what became of the title, so a reader of "
          "the report does not have to infer that the question went unasked",
          note.severity == "note" and repr(title) in note.evidence
          and "was not asked" in note.evidence
          and plan["hook_slot_refused"] in note.evidence,
          note.evidence[-220:])
    brief = plan["writer_brief"]
    check("the writer's brief says it too, in the place the writer reads",
          f"The title {title!r} names the song." in brief
          and "is not asked of this plan" in brief)
    check("...and says nothing of the kind without a title, or when a hook "
          "IS declared (then the title question is live, as before)",
          "names the song" not in P.make_plan(
              1, song_form=no_hook)["writer_brief"]
          and "names the song" not in P.make_plan(
              1, song_form=with_hook, title=title)["writer_brief"])

    # THE MUTATION, and the control that keeps the old rule where it belongs.
    # Take the plan's reason off the blueprint and it is the blueprint a
    # WRITER declared by hand: a title, and no hook. That is an omission the
    # writer can repair, the question was asked, and it must still refuse.
    _bp, cov_hand, _found = graded(plan, strip=("hook_slot_refused",))
    check("CONTROL: a blueprint with a title, no hook and NO plan reason "
          "(a hand-declared one) still refuses — the rule moved for the "
          "planner's decision and for nothing else",
          fn_status(cov_hand) == "refused"
          and row(cov_hand, "HOOK_UNDECLARED") == ["refused"],
          f"function:draft={fn_status(cov_hand)} "
          f"{row(cov_hand, 'HOOK_UNDECLARED')}")

    # THE SAME SONG THROUGH THE VERB. ~~Four lines for seed 7's open plan
    # (groups 2,3 under class:RHYME)~~: four lines of the plan found below.
    # Before the repair the titled run ended
    # `exit 2 — UNCERTIFIED … function:draft, function:HOOK_UNDECLARED:3`.
    #
    # DRAWN (the owner's rule of 1 Dec 2026). Lines 2 and 3 are a drawn
    # rhyme pair and lines 1 and 4 are two more drawn lines. The draft used
    # is the first drawn one the UNTITLED run finishes clean, so the control
    # below holds by that choice and says so; what is tested is the titled
    # run on the same draft, which takes no part in the choice. The pair's
    # second word is drawn evenly over the words that rhyme and is spelled
    # differently at its end, since the grade bans the commonest pairings and
    # a shared spelled ending. A draft the untitled run still does not finish
    # clean (a drawn pair can carry another flag of its own) is passed over
    # and printed.
    harness = os.path.join(ROOT, "lyric_harness.py")

    # ~~Seed 7's open plan, groups 2,3 under `--relation=RHYME`~~
    # (2026-12-07): no shape is named, so the plan is the catalog shape its
    # seed draws. The seed is the first from 7 whose four-line plan, titled
    # or not, declares no hook and no return and has one rhyme group, of
    # two line ends, whose drawn type is a perfect rhyme; the drawn pair
    # goes on that group's two lines.
    def four_line_seed():
        for k in range(7, 7 + 120):
            try:
                bare = P.make_plan(k, lines=4)
                named = P.make_plan(k, lines=4, title=title)
            except P.PlanRefused:
                continue
            groups = [g for g in (bare.get("groups") or "").split(";") if g.strip()]
            if (len(groups) != 1 or bare["relations"].get("A") != "schema:perfect rhyme"
                    or bare.get("returns") or bare.get("hook_slot")
                    or named.get("hook_slot")):
                continue
            members = groups[0].split(",")
            if len(members) == 2 and all(
                    "." not in m or m.split(".", 1)[1] in ("end", "endword")
                    for m in members):
                return k, [int(m.split(".")[0]) for m in members]
        return None, None

    seed, at = four_line_seed()
    check("PREMISE: a seed from 7 plans four lines with one perfect-rhyme "
          "pair at two line ends and no hook",
          seed is not None, f"seed={seed} lines={at}")
    if seed is None:
        return

    def finish(draft_lines, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            draft = os.path.join(tmp, "open4.txt")
            with open(draft, "w", encoding="utf-8") as fh:
                fh.write("\n".join(draft_lines) + "\n")
            proc = subprocess.run(
                [sys.executable, "-B", harness, "finish", draft, f"--seed={seed}",
                 "--lines=4",
                 "--attempts=0", "--backtrack=0", "--max-rounds=1", *extra],
                cwd=ROOT, capture_output=True, text=True, timeout=600)
        rows = [ln for ln in proc.stdout.splitlines()
                if ln.lstrip().startswith("lyric result:")]
        result = (json.loads(rows[-1].split("lyric result:", 1)[1])
                  if rows else {})
        return proc.returncode, proc.stdout, result

    def clean(rc, result):
        return (rc == 0 and result.get("stop_reason") == "SUCCESS"
                and result.get("coverage", {}).get("certified") is True)

    draft_lines, passed, rc0, plain = None, [], None, {}
    for k, (x, y) in enumerate(CL.draw_pairs(
            OPEN_DRAFT_TRIES, "song-function/titled/pair",
            where=_plain_line(5, 9), spread=True, unlike_spelling=True)):
        first, last = CL.lines(2, f"song-function/titled/outer/{k}",
                               where=_plain_line(
                                   5, 9, (_bare(x), _bare(y))))
        drafted = [first, last]
        drafted[at[0] - 1:at[0] - 1] = [x]
        drafted[at[1] - 1:at[1] - 1] = [y]
        rc0, _out0, plain = finish(drafted)
        if clean(rc0, plain):
            draft_lines = drafted
            break
        stands = sorted({f.get("code") for f in plain.get("findings") or []
                         if f.get("severity") == "flag"})
        passed.append(f"{CL.words_of(x)[-1]}/{CL.words_of(y)[-1]}: rc={rc0} "
                      f"{plain.get('stop_reason')} {stands}")
    if passed:
        print(f"          drafts passed over: {'; '.join(passed)}")
    check("CONTROL, by the choice of draft: a drawn four-line draft the "
          "untitled run finishes clean (exit 0, certified) was found",
          draft_lines is not None,
          f"{OPEN_DRAFT_TRIES} drawn drafts tried "
          f"(LYRIC_DRAW_SEED={CL.seed()}); passed over: {passed}")
    if draft_lines is None:
        return
    rc1, out1, titled = finish(draft_lines, f"--title={title}")
    cov1 = titled.get("coverage", {})
    check("THE SAME SONG WITH A TITLE finishes clean too: exit 0, SUCCESS, "
          "certified, nothing refused, the draft untouched",
          rc1 == 0 and titled.get("status") == "finished"
          and titled.get("stop_reason") == "SUCCESS"
          and cov1.get("certified") is True
          and cov1.get("refused_obligations") == []
          and titled.get("whole_flags") == []
          and titled.get("final_draft") == draft_lines,
          f"rc={rc1} {titled.get('stop_reason')} "
          f"refused={cov1.get('refused_obligations')}")
    hook_rows = [o for o in cov1.get("obligations", [])
                 if o.get("code") == "HOOK_UNDECLARED"]
    check("...and its coverage still lists the hook question, as NOT "
          "REQUESTED — clean is not earned by hiding the row",
          [o.get("status") for o in hook_rows] == ["not_requested"],
          str(hook_rows))
    check("...and the stamp is the clean one",
          f"[FINISHED — seed {seed} — exit 0 — SUCCESS" in out1,
          out1.strip().splitlines()[-1][:160] if out1.strip() else "")


def test_a_heading_is_only_a_label_and_the_row_says_so():
    """ISSUE #676, 2026-11-15. THE SECTION-TYPE ROW SAYS WHY IT WAS NOT ASKED.

    A pasted song's `[Chorus]` heading is a label. With no section declaring
    a function the song-function questions are never put, and the coverage
    row for that layer carried a status and nothing else: the connector
    printed `function: not requested` and the Lyrics page counted it among
    "checks not requested" without a word. A writer who had headed a section
    could read that as checked. The row now carries the grader's sentence,
    which both surfaces already print for a row that has one.
    """
    from quality import revise as RV
    print("\n15. a heading is only a label, and the coverage row says so (#676)")
    rv = RV.Reviser()
    # DRAWN (the owner's rule of 1 Dec 2026): two drawn rhyme pairs, laid
    # out as the AABB the grade below declares. The row under test is read
    # off the coverage and does not depend on what the lines say.
    lines = [l for pair in CL.draw_pairs(
        2, "song-function/heading", where=_plain_line(5, 9)) for l in pair]

    def fn_row(cov):
        return next(c for c in cov if c["id"] == "function:draft")

    bare = fn_row(rv.inspect(lines, "AABB")["coverage"]["obligations"])
    check("with NO blueprint the row is not_requested and says a heading is "
          "only a label and what would ask the checks",
          bare["status"] == "not_requested"
          and bare.get("message") == RV._SECTION_TYPES_NOT_CHECKED
          and "a heading is only a label" in bare["message"]
          and "A blueprint that gives each section a function" in bare["message"],
          bare)

    def bp(function):
        return {"sections": [dict(name="Chorus", bars=4, start_bar=1,
                                  meter={"beats": 4, "unit": 4},
                                  **({"function": function} if function else {}))],
                "lines": [dict(text=t, bar=i + 1, beat=1, duration=4)
                          for i, t in enumerate(lines)]}

    cov = []
    rv._function_findings(lines, bp(None), coverage_out=cov)
    named = fn_row(cov)
    check("a blueprint whose section is NAMED Chorus and declares no "
          "function gets the same row and the same sentence: the name is a "
          "label there too",
          named["status"] == "not_requested"
          and named.get("message") == RV._SECTION_TYPES_NOT_CHECKED, named)
    cov = []
    rv._function_findings(lines, bp("chorus"), coverage_out=cov)
    declared = fn_row(cov)
    check("...and a section that DECLARES its function is asked, so the row "
          "carries no such sentence",
          declared["status"] != "not_requested" and "message" not in declared,
          declared)


if __name__ == "__main__":
    for fn in (test_function_is_declared_and_never_inferred,
               test_the_questions_that_needed_a_function,
               test_the_hook,
               test_repetition_with_variation,
               test_the_a1_notation,
               test_the_corpus_holds,
               test_the_two_songs_the_gap_register_named,
               test_the_report_prints_three_counts,
               test_the_apparatus_rule_is_the_centres_and_its_price_is_named,
               test_which_pairs_may_be_asked_is_the_whole_design,
               test_answer_and_call_response_relations,
               test_the_contrast_truth_table,
               test_the_contrast_truth_table_reaches_certification,
               test_the_contrast_witness_names_its_words,
               test_a_titled_plan_with_no_hook_can_finish,
               test_a_heading_is_only_a_label_and_the_row_says_so):
        fn()
    print("=" * 70)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all song-function regressions pass")
