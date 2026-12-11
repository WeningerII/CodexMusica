#!/usr/bin/env python3
"""Regressions for the bar grid and the structural-cliche detector.

The load-bearing test is test_stanza_lock_fires_on_the_default: a song of six
16-bar 4/4 sections carrying four lines each must trip every check. Everything
this repo had before would certify that structure as clean, because every check
it owned was about words.

No typed song text (the owner's rule of 1 December 2026): every lyric line,
draft line, title and word a test below puts in a song is drawn by seed from
the real song collection through `quality/corpus_lines.py`, one tag per test,
so a failure is replayed with `LYRIC_DRAW_SEED`. A line a test needs exactly
because it is real source text (a corpus title, a printed air, a voice label)
is read from its corpus file at test time, never quoted here. Fuzz built from
the pronouncing dictionary (`_drawn_words`, the Lexicon draws) is generated,
not written, and stays.

Run: python3 quality/test_grid.py
"""

import atexit
import glob
import json
import os
import re
import shutil
import tempfile
import sys
from fractions import Fraction as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from quality import grid as _G                                    # noqa: E402
from quality.grid import SEVERITY, GridFinding, severity_of      # noqa: E402
from quality import schemes as S                                  # noqa: E402
from quality import corpus_lines as CL                            # noqa: E402
from quality.grid import (Line, Meter, Section, Song, UNDECLARED,  # noqa: E402
                          UnknownFunction, VariationDeclaration, line_pickup,
                          phrase_profile, song_from_blueprint, stanza_lock,
                          tokens, uniformity)

FAILURES = []

#: the seven drift channels, named here so a change to the set is a decision
#: rather than a diff nobody read.
CHANNELS = {"four_four", "bars_multiple_of_four", "equal_section_length",
            "equal_line_duration", "downbeat_locked", "uniform_anacrusis",
            "four_lines_per_section"}


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        # Every check that fails prints the seed the drawn text came from, so
        # the failure is replayed with LYRIC_DRAW_SEED=<seed>.
        print(f"          [drawn text: LYRIC_DRAW_SEED={CL.seed()}]")
        FAILURES.append(name)


def _voice_label():
    """-> the voice label `[PART: X]` that Lönnrot's Kanteletar prints most
    often: read from `corpus/song/fin_kanteletar.txt`, never quoted here. A
    test that needs a part mark of a Finnish text, or a voice the corpus
    carries, takes it from the corpus."""
    path = os.path.join(HERE, "..", "corpus", "song", "fin_kanteletar.txt")
    with open(path, encoding="utf-8") as fh:
        found = re.findall(r"^\[PART: (.+?)\]", fh.read(), re.M)
    return max(sorted(set(found)), key=found.count)


def _raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


# ---------------------------------------------------------------------------
# Sung text is DRAWN, never typed (quality/corpus_lines.py). One tag per test.
# ---------------------------------------------------------------------------

def _plain(words="3-8", avoid=(), readable=False):
    """-> the `where` that keeps letters-only lines of `words` words
    (MIN-MAX) none of whose words is in `avoid`; with `readable`, only
    lines every word of which the pronouncing dictionary reads."""
    base = CL.filter_from(words=words, letters=True, is_readable=readable)
    bad = {a.lower() for a in avoid}
    if not bad:
        return base
    return lambda line: base(line) and not bad & set(CL.words_of(line))


def _drawn(tag, n, words="3-8", avoid=(), readable=False):
    """-> `n` sung lines (a different file for each) drawn under `tag`."""
    return CL.lines(n, tag, _plain(words, avoid, readable))


def _one(tag, words="3-8", avoid=()):
    """-> one drawn sung line."""
    return _drawn(tag, 1, words, avoid)[0]


def _apart(tag, n, words="4-9", whole=False, avoid=()):
    """-> `n` drawn lines that share no word with one another, so a test that
    needs two lines to be wholly different, or needs one run of words to be
    the only thing two lines share, gets exactly that. `whole` keeps only
    lines whose words are all different, the first unlike the last.
    Chosen greedily from `40 * n` draws under `tag`."""
    pool, seen, out = _drawn(tag, 40 * max(n, 8), words, avoid), set(), []
    for line in pool:
        ts = tokens(line)
        if whole and (len(set(ts)) != len(ts) or ts[0] == ts[-1]):
            continue
        if seen & set(ts):
            continue
        out.append(line)
        seen |= set(ts)
        if len(out) == n:
            return out
    raise AssertionError(f"{tag}: only {len(out)} of {n} lines apart "
                         f"(seed {CL.seed()})")


def _free_rows():
    """-> the section rows no placement field ties to a place or a
    neighbour, and that may come any number of times, in table order:
    read from `SECTION_FUNCTIONS`. Stage 4 tests draw sections from these
    by seed instead of typing them."""
    return [fn for fn, sp in _G.SECTION_FUNCTIONS.items()
            if sp.recurrence != "once" and not sp.boundary
            and not sp.needs_before and not sp.needs_after
            and not sp.requires and not sp.adjacent_before
            and not sp.adjacent_after]


def _with_copies(rng, fn, copies, body):
    """-> `body` with `copies` copies of `fn` put in at places drawn by
    `rng`."""
    fns = list(body)
    for _ in range(copies):
        fns.insert(rng.randint(0, len(fns)), fn)
    return fns


def _drawn_words(rng, n):
    """-> `n` dictionary words drawn by `rng` from the pronouncing
    dictionary, joined by spaces."""
    with open(os.path.join(HERE, "..", "cmudict.dict"), encoding="utf-8") as fh:
        words = sorted({ln.split()[0] for ln in fh
                        if ln[:1].isalpha() and ln.split()[0].isalpha()
                        and 4 <= len(ln.split()[0]) <= 8})
    return " ".join(rng.sample(words, n))


def cliche_song():
    names = ("verse1", "chorus1", "verse2", "chorus2", "bridge", "chorus3")
    s = Song(sections=[Section(n, 16) for n in names]).layout()
    s.lines = [Line(f"l{i}", bar=sec.start_bar + 4 * k)
               for sec in s.sections for k, i in
               enumerate(range(4))]
    return s


def real_song():
    s = Song(sections=[
        Section("intro", 5), Section("verse", 11),
        Section("turn", 3, Meter(7, 8)), Section("chorus", 14),
        Section("verse", 9), Section("break", 6, Meter(6, 8)),
        Section("chorus", 14), Section("coda", 19, Meter(5, 4))]).layout()
    spec = [(1, 1, 6), (7, 4, 9), (10, 2, 5), (13, F("3/2"), 11), (17, 1, 7),
            (19, F("7/2"), 13), (23, 1, 4), (26, 2, 10), (30, F("5/2"), 6),
            (34, 4, 9), (37, F("3/2"), 14), (42, 1, 3), (44, 4, 8),
            (49, F("7/2"), 13), (53, 1, 4), (56, 2, 10), (60, F("5/2"), 6),
            (63, 1, 15), (67, 3, 7), (70, F("9/2"), 11), (74, 2, 20),
            (79, 1, 5)]
    s.lines = [Line(f"L{i+1}", bar=b, beat=F(bt), duration=F(d))
               for i, (b, bt, d) in enumerate(spec)]
    return s


def test_the_model_cannot_express_a_stanza():
    print("\n1. lines-per-section is EMERGENT — there is no field for it")
    check("Section has no line-count field",
          not any(f in Section.__dataclass_fields__
                  for f in ("lines", "line_count", "n_lines")),
          f"fields are {sorted(Section.__dataclass_fields__)}")
    check("Section is measured in BARS", "bars" in Section.__dataclass_fields__)
    check("a section length need not be a multiple of anything",
          Section("x", 11).bars == 11 and Section("y", 7).bars == 7)


def test_meter_is_arbitrary():
    print("\n2. nothing privileges 4/4")
    check("7/8 exists and is simple", str(Meter(7, 8)) == "7/8"
          and not Meter(7, 8).compound)
    # THESE ASSERTIONS USED TO ENCODE THE DEFECT. pulse_groups ASSERTED
    # (3,3,3) for 9/8 -- the European reading -- where Balkan daichovo is
    # 2+2+2+3, and gave seven single pulses for 7/8, which is not a grouping.
    # There are 2^(n-1) orderings of n pulses; it represented one by fiat.
    check("an UNDECLARED grouping is refused, not guessed",
          Meter(9, 8).pulse_groups is None and Meter(7, 8).pulse_groups is None,
          "None means this cycle has not said which of its 256 or 64 "
          "groupings it is")
    check("a DECLARED grouping is returned exactly",
          Meter(9, 8, groups=(2, 2, 2, 3)).pulse_groups == (2, 2, 2, 3)
          and Meter(7, 8, groups=(3, 2, 2)).pulse_groups == (3, 2, 2),
          "daichovo 9/8 and a 3+2+2 seven are now distinguishable from the "
          "European readings AND from each other")
    check("the convention still exists and is LABELLED a convention",
          Meter(6, 8).conventional_grouping() == (3, 3)
          and Meter(9, 8).conventional_grouping() == (3, 3, 3),
          "available on request, never used as a default")
    check("a cycle knows what it is distinguished FROM",
          len(Meter(9, 8, groups=(2, 2, 2, 3)).variants()) == 255,
          "2^(9-1) = 256 orderings of nine pulses, minus itself")
    check("a declared grouping must exhaust the cycle",
          _raises(lambda: Meter(7, 8, groups=(2, 2)).pulse_groups))
    s = real_song()
    check("meter resolves per BAR and can change mid-song",
          str(s.meter_at(18)) == "7/8" and str(s.meter_at(20)) == "4/4"
          and str(s.meter_at(80)) == "5/4",
          "bar 18 is the turn, bar 20 the chorus, bar 80 the coda")


def test_lines_key_on_bar_range_not_name():
    print("\n3. two sections may share a name — the demo caught this")
    s = real_song()
    check("a repeated section name is refused rather than silently merged",
          _raises(lambda: s.lines_in("chorus")),
          "matching by name collapsed both choruses and doubled the count, "
          "which stopped QUATRAIN_LOCK from firing correctly")
    ch = [x for x in s.sections if x.name == "chorus"]
    check("passing the Section itself works and they differ",
          len(s.lines_in(ch[0])) == 3 and len(s.lines_in(ch[1])) == 4,
          f"{len(s.lines_in(ch[0]))} vs {len(s.lines_in(ch[1]))} lines — the "
          f"same chorus for RHYME, two different spans for the GRID")


def test_stanza_lock_fires_on_the_default():
    print("\n4. THE ONE THAT MATTERS — six 16-bar 4/4 sections, four lines "
          "each, must trip everything")
    fs = stanza_lock(cliche_song())
    codes = {f.code for f in fs}
    for c in ("METER_LOCKED", "SECTION_LENGTH_LOCKED", "QUATRAIN_LOCK",
              "DOWNBEAT_LOCKED", "PHRASE_LENGTH_LOCKED"):
        check(f"{c} fires", c in codes)
    u = uniformity(cliche_song())
    check("and every drift measure reads 100%",
          all(v == 1.0 for v in u.values()),
          str({k: f"{v:.0%}" for k, v in u.items()}))


def test_a_real_structure_clears_it():
    print("\n5. and a song written ON the grid trips none of them")
    s = real_song()
    fs = stanza_lock(s)
    check("no findings", not fs, "; ".join(f.code for f in fs))
    u = uniformity(s)
    check("section lengths are irregular",
          u["bars_multiple_of_four"] == 0.0,
          str([x.bars for x in s.sections]))
    check("line counts per section are irregular",
          u["four_lines_per_section"] < 0.5,
          str([n for _n, _b, _m, n in phrase_profile(s)]) + " — ONE section "
          "landing on 4 lines is not the defect; every section landing on 4 "
          "is, which is why the measure is a fraction and not a flag")
    check("most lines do NOT start on a downbeat",
          u["downbeat_locked"] < 0.5, f"{u['downbeat_locked']:.0%}")
    check("phrase lengths vary", u["equal_line_duration"] < 0.25,
          f"{u['equal_line_duration']:.0%}")
    check("the detector is not vacuous — it separates the two songs",
          len(stanza_lock(cliche_song())) == 5 and len(fs) == 0)


def test_the_grid_hands_off_to_the_scheme_layer_without_chunking():
    print("\n6. grid -> scheme handoff stays per-LINE")
    s = real_song()
    labels = s.line_sections()
    check("one label per line, not one per section",
          len(labels) == len(s.lines) == 22, f"{len(labels)} labels")
    code = S.parse("ABCADEBFDGCHEIFAJGKBHA")
    co = S.coordinates(code, sections=labels)
    check("the scheme is ONE partition over all 22 lines",
          co.n_lines == 22 and co.n_sounds == 11)
    check("it carries long-range rhyme the stanza model forbade",
          co.max_span == 21, f"max_span={co.max_span}")
    check("and rhymes crossing section boundaries",
          co.section_crossing >= 10, f"{co.section_crossing} crossings")
    check("the form has no name, out of 4.5 quadrillion at this length",
          S.identify(code) is None and S.bell(22) > 4e15,
          f"Bell(22) = {S.bell(22):,}")


def test_function_and_bar_range_are_two_different_keys():
    print("\n7. the FUNCTION coordinate and the BAR RANGE do not merge")
    s = Song(sections=[
        Section("verse1", 11, function="verse"),
        Section("chorus", 14, function="chorus"),
        Section("verse2", 9, function="verse"),
        Section("chorus", 14, function="chorus")]).layout()
    s.lines = [Line(f"L{i}", bar=b) for b in (1, 5, 12, 20, 26, 30, 40, 48)
               for i in [b]]
    check("two sections declaring one FUNCTION are two instances, not one",
          len(s.instances_of("chorus")) == 2
          and [x.start_bar for x in s.instances_of("chorus")] == [12, 35],
          "the accessor D-1 was missing: keyed on the declared function, in "
          "bar order")
    check("and lines_in STILL refuses a repeated NAME",
          _raises(lambda: s.lines_in("chorus")),
          "these are two different keys and they must stay two: a chorus is "
          "one thing for FUNCTION and two spans for the GRID, which is the "
          "same sentence the bar-range rule has always made")
    check("adding `function` did not add a line-count field",
          not any(f in Section.__dataclass_fields__
                  for f in ("lines", "line_count", "n_lines")),
          f"fields are {sorted(Section.__dataclass_fields__)}")
    check("and it is not a uniformity channel",
          set(uniformity(s)) == CHANNELS and "function" not in CHANNELS,
          "the anti-cliche measure is about the GRID; a form with two "
          "choruses is not thereby uniform. The channel COUNT moved from six "
          "to seven in the same round for an unrelated reason "
          "(uniform_anacrusis, test 8); `function` is still not one of them, "
          "which is what this line has always asserted")
    check("the drift checks read the declared function, never the name",
          _drift_reads_function())


#: A bar-grid blueprint and its draft, the one whose Song is also built by
#: hand below. DRAWN (the owner's rule of 1 Dec 2026: no written lines in
#: tests or their sample files): the structure is declared in
#: `quality/fixtures/drawn_blueprints.py` and every word is a seeded draw
#: from the song collection. Written to a scratch directory, because the
#: readers under test take a path.
from quality.fixtures import drawn_blueprints as DB  # noqa: E402
_DRAWN_DIR = tempfile.mkdtemp(prefix="test-grid-drawn-")
atexit.register(shutil.rmtree, _DRAWN_DIR, ignore_errors=True)
BLUEPRINT, SONG_TEXT = DB.write(DB.song(), _DRAWN_DIR, "song")
#: The function song, drawn the same way: declared verse, chorus and bridge,
#: three chorus instances alike word for word, the hook in the chorus only.
FUNCTION_SONG = DB.moonlight()


def scene_song():
    import json
    bp = json.load(open(BLUEPRINT, encoding="utf-8"))
    secs = [Section(name=s["name"], bars=int(s["bars"]),
                    start_bar=int(s["start_bar"]),
                    meter=Meter(int(s["meter"]["beats"]),
                                int(s["meter"]["unit"]),
                                tuple(s["meter"]["groups"])))
            for s in bp["sections"]]
    lines = [Line(text=l["text"], bar=int(l["bar"]), beat=F(str(l["beat"])),
                  duration=F(str(l["duration"])), section=l["section"])
             for l in bp["lines"]]
    return Song(sections=secs, lines=lines)


def anacrusis_cheat_song():
    """DOWNBEAT_LOCKED cleared the way this repo's own blueprint cleared it.

    Four sections in four different meters, six lines each, strictly
    alternating beat 1 with ONE CONSTANT pickup of 1.5 pulses. Half the lines
    are off the downbeat, so `downbeat_locked` reads 50% and the old check
    went silent -- on a song in which no line was ever heard against its bar.
    """
    ms = (Meter(4, 4), Meter(7, 8), Meter(5, 4), Meter(6, 8))
    s = Song(sections=[Section(f"s{i}", 12, m) for i, m in enumerate(ms)])
    s.layout()
    for sec in s.sections:
        # beat b such that (b - 1) = pulses - 3/2 -> the same 1.5-pulse pickup
        up = sec.meter.beats - F(1, 2)
        for k in range(6):
            s.lines.append(Line(f"{sec.name}.{k}", bar=sec.start_bar + 2 * k,
                                beat=F(1) if k % 2 == 0 else up,
                                duration=F(sec.meter.beats),
                                section=sec.name))
    return s


def test_a_uniform_anacrusis_is_a_finding_and_not_a_pass():
    print("\n8. DOCTRINE 24 — the check RELABELS instead of going silent")
    cheat = anacrusis_cheat_song()
    u = uniformity(cheat)
    check("the pickup is measured to the BARLINE, so it is meter-relative",
          {line_pickup(cheat, l) for l in cheat.lines} == {F(0), F(3, 2)},
          "beat 3.5 of 4/4, 6.5 of 7/8, 4.5 of 5/4 and 5.5 of 6/8 are FOUR "
          "offsets and ONE pickup — 1.5 pulses of run-up — which is how one "
          "constant hid in four time signatures. Keyed on `beat - 1` this "
          "reads four distinct values and the check never fires")
    check("half the lines are off the downbeat, so DOWNBEAT_LOCKED cannot see "
          "it", u["downbeat_locked"] == 0.5, f"{u['downbeat_locked']:.0%}")
    codes = {f.code for f in stanza_lock(cheat)}
    check("UNIFORM_ANACRUSIS fires instead — the other shape of the defect",
          "UNIFORM_ANACRUSIS" in codes and "DOWNBEAT_LOCKED" not in codes,
          f"{sorted(codes)}; uniform_anacrusis "
          f"{u['uniform_anacrusis']:.0%} — every one of the 12 off-downbeat "
          f"lines carries the same pickup")
    ev = [f for f in stanza_lock(cheat)
          if f.code == "UNIFORM_ANACRUSIS"][0].evidence
    check("...and the finding says what it CANNOT separate (doctrine 17)",
          "CANNOT SEPARATE" in ev and "doctrine 16" in ev,
          "a pickup uniform by fiat and one uniform because English "
          "line-openings are read the same here, and the finding says so "
          "rather than being quoted as if it did not")
    lock = stanza_lock(cliche_song())
    lcodes = {f.code for f in lock}
    check("on an all-downbeat song only DOWNBEAT_LOCKED fires, not both",
          "DOWNBEAT_LOCKED" in lcodes and "UNIFORM_ANACRUSIS" not in lcodes,
          "two shapes of one defect: the check names WHICH one it sees")
    check("uniform_anacrusis is 1.0 when nothing is anacrustic",
          uniformity(cliche_song())["uniform_anacrusis"] == 1.0,
          "this dict measures drift TOWARD the default; a song with no pickup "
          "anywhere has arrived at the default, not departed from it — and "
          "that keeps `all(v == 1.0)` in test 4 meaning what it says")
    real = real_song()
    ua = uniformity(real)["uniform_anacrusis"]
    distinct = len({line_pickup(real, l) for l in real.lines})
    check("...and a song written ON the grid still trips neither",
          not {f.code for f in stanza_lock(real)}
          & {"DOWNBEAT_LOCKED", "UNIFORM_ANACRUSIS"},
          f"uniform_anacrusis {ua:.0%} over {distinct} distinct pickups — "
          f"the check is not vacuous in the other direction")


def test_four_four_does_not_read_the_grouping():
    print("\n9. a DECLARED GROUPING is not a change of meter")
    a = Song(sections=[Section("x", 16, Meter(4, 4)),
                       Section("y", 16, Meter(4, 4))]).layout()
    b = Song(sections=[Section("x", 16, Meter(4, 4, (2, 2))),
                       Section("y", 16, Meter(4, 4, (2, 2)))]).layout()
    check("declaring 4/4 as (2,2) leaves four_four at 100%",
          uniformity(a)["four_four"] == uniformity(b)["four_four"] == 1.0,
          "`s.meter == Meter(4, 4)` read the frozen `groups` field too, so "
          "adding `groups: [2, 2]` to this repo's own chorus dropped "
          "four_four from 29% to 0% with no bar changed — METER_LOCKED "
          "clearable by declaring where the beats are, which says nothing "
          "about whether the song is in four")


def test_the_shipped_blueprint_is_declared_honestly():
    print("\n10. a real bar-grid blueprint, declared rather than inferred")
    s = scene_song()
    check("16 lines over 16 bars in seven sections", len(s.lines) == 16
          and s.total_bars == 16 and len(s.sections) == 7)
    spans = []
    for sec in s.sections:
        P = F(sec.meter.beats)
        spans.append(sorted((l.start_absolute(sec.meter),
                             l.end_beat_absolute(sec.meter))
                            for l in s.lines_in(sec)))
    check("no two declared spans intersect",
          all(a[1] <= b[0] for run in spans for a, b in zip(run, run[1:])),
          "one line per bar, each duration bounded to its own bar -- a real "
          "hand-written blueprint once got exactly this wrong (a genuine "
          "overlap, found and fixed), which is why the check exists rather "
          "than being assumed")
    check("every section declares a grouping",
          all(sec.meter.groups for sec in s.sections),
          f"{[(x.name, x.meter.groups) for x in s.sections]} — 4/4 admits "
          f"eight orderings and [2,2] is a different meter from [4], so "
          f"declaring is a decision (doctrine 19 forbids inferring one)")
    v = [x for x in s.sections if x.name.startswith("verse")]
    c = [x for x in s.sections if x.name.startswith("chorus")]
    check("a RETURN inherits its first instance's tune slot",
          s.slot_profile(v[0]) == s.slot_profile(v[1])
          and s.slot_profile(c[0]) == s.slot_profile(c[1]),
          "a return is the same TUNE with new words, so a repeated section "
          "shares the pickup a different one would otherwise move")
    u = uniformity(s)
    codes = {f.code for f in stanza_lock(s)}
    check("every line opens on the downbeat, so DOWNBEAT_LOCKED fires and "
          "UNIFORM_ANACRUSIS does not — the other shape of the same check, "
          "covered on a mixed-pickup fixture by test 8 above",
          "DOWNBEAT_LOCKED" in codes and "UNIFORM_ANACRUSIS" not in codes
          and u["downbeat_locked"] == 1.0,
          f"downbeat_locked {u['downbeat_locked']:.0%}; codes {sorted(codes)}")
    # The numeral is the digit this test appends to a drawn line.
    counted = _one("test_the_shipped_blueprint/numeral") + " 9"
    check("the numeral survives grid.py's normalisation",
          tokens(counted)[-1] == "9",
          "`lyric_harness.line_tokens` keeps it as one numeral token "
          "(reader scheme v2; v1 dropped it silently) and `quality/fit.py` "
          "REFUSES it as a NUMERAL unless a reading is declared, marking the "
          "count a lower bound (doctrine 79). This layer must not be the "
          "third answer — a token dropped here would make the variation "
          "measurement blind to it too")


# ---------------------------------------------------------------------------
# `song_from_blueprint` -- the reader `song_function_report`'s wiring needs
#
# `scene_song()` above is the hand-rolled version of exactly this reader,
# written before this function existed because nothing needed `.function` or
# hooks from a blueprint yet. These tests hold the new reader to the SAME
# blueprint that one already parses, so a divergence between the two is
# caught rather than shipped as two silently-different readings of one file.
# ---------------------------------------------------------------------------

MOONLIGHT = os.path.join(HERE, "fixtures", "function_fixture.blueprint.json")


def _moonlight_with_drawn_hook():
    """The function fixture with its hook and title DRAWN by seed from the
    collection (one sung line; one dictionary word), written to a temporary
    copy. The fixture file itself carries no hook text. The checks below test
    that the reader hands back what the file holds, so the words only need to
    be some words."""
    with open(MOONLIGHT, encoding="utf-8") as fh:
        declared = json.load(fh)
    declared["hooks"] = [CL.lines(1, "grid/function-hook",
                                  where=lambda l: l.isascii())[0]]
    declared["title"] = CL.draw_words(1, "grid/function-title",
                                      where=lambda w: w.isalpha())[0]["word"]
    # The copy lives in the drawn-lines directory, which is removed at exit.
    path = os.path.join(_DRAWN_DIR, "function_fixture.blueprint.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(declared, fh)
    return path


def test_song_from_blueprint_matches_the_hand_rolled_reader():
    print("\n11. song_from_blueprint agrees with the hand-rolled reader on "
          "a real bar-grid blueprint")
    hand = scene_song()
    got, hooks = song_from_blueprint(BLUEPRINT)
    check("same section count, names, bars, start bars and meters",
          [(s.name, s.bars, s.start_bar, s.meter) for s in hand.sections]
          == [(s.name, s.bars, s.start_bar, s.meter) for s in got.sections])
    check("every section comes back UNDECLARED — this blueprint sets no "
          "\"function\" key and none is inferred from the name",
          all(s.function == UNDECLARED for s in got.sections),
          [(s.name, s.function) for s in got.sections])
    check("same line count, text, bar, beat, duration and section",
          [(l.text, l.bar, l.beat, l.duration, l.section)
           for l in hand.lines]
          == [(l.text, l.bar, l.beat, l.duration, l.section)
              for l in got.lines])
    check("no hooks key in this blueprint -> the empty list, not a KeyError",
          hooks == [])
    check("no title key either -> the empty string, the same UNDECLARED "
          "shape Song.title already uses",
          got.title == "")


STRING_METER = os.path.join(HERE, "fixtures", "string_meter.blueprint.json")


def test_a_signature_string_is_refused_and_named():
    print("\n11b. a `meter` written as a signature STRING is refused by name, "
          "not crashed on")
    from quality.meter import MeterDeclarationError, section_meter
    try:
        song_from_blueprint(STRING_METER)
        raised = None
    except MeterDeclarationError as e:
        raised = e
    except Exception as e:                                  # pragma: no cover
        raised = e
    check("song_from_blueprint raises MeterDeclarationError, NOT the "
          "AttributeError this used to be -- `'str' object has no attribute "
          "'get'` names neither the file, the section, nor the field, and "
          "AttributeError is outside the refusal family, so the CLI "
          "tracebacked at exit 1 instead of refusing at 2",
          isinstance(raised, MeterDeclarationError), repr(raised))
    msg = str(raised)
    check("the message names the SECTION, quotes the VALUE it found, names "
          "its TYPE, and shows the shape this schema wants -- a diagnosis a "
          "writer can act on without opening the reader",
          "'intro'" in msg and '"4/4"' in msg and "a string" in msg
          and '"beats": 4' in msg and '"unit": 4' in msg, msg)
    check("and it does NOT say the section declares no time signature: it "
          "declares one on that very line, and the reader may not assert "
          "otherwise",
          "no time signature" not in msg and "undeclared" not in msg.lower(),
          msg)
    check("an ABSENT meter is still not an error -- it comes back {} and "
          "each reader keeps its own documented default, exactly as "
          "`s.get(\"meter\", {})` did",
          section_meter(None) == {} and section_meter({}) == {})
    check("a dict passes through untouched, so no valid blueprint changes "
          "shape on the way in",
          section_meter({"beats": 7, "unit": 8, "groups": [3, 2, 2]})
          == {"beats": 7, "unit": 8, "groups": [3, 2, 2]})
    for bad, named in ((4, "a number"), ([4, 4], "an array"),
                       (True, "a boolean")):
        try:
            section_meter(bad, "verse")
            got = ""
        except MeterDeclarationError as e:
            got = str(e)
        check(f"{named} is refused the same way and NAMED {named} -- the "
              f"type in the message is JSON's, because JSON is what the "
              f"operator wrote, and the article agrees with it",
              named in got and "'verse'" in got, got[:120])


def test_song_from_blueprint_reads_function_and_hooks():
    print("\n12. song_from_blueprint reads a blueprint that DOES declare "
          "function and hooks")
    moonlight = _moonlight_with_drawn_hook()
    got, hooks = song_from_blueprint(moonlight)
    # The hook and the title are read from the fixture's own JSON (cited, not
    # quoted here): the reader must hand them back as the file holds them.
    with open(moonlight, encoding="utf-8") as fh:
        declared = json.load(fh)
    check("every section's declared function survives",
          [s.function for s in got.sections]
          == ["verse", "verse", "chorus", "verse", "chorus", "bridge",
              "verse", "chorus", "outro"],
          [(s.name, s.function) for s in got.sections])
    check("hooks pass through verbatim, as raw strings",
          bool(declared["hooks"]) and hooks == declared["hooks"], hooks)
    check("title passes through",
          bool(declared["title"]) and got.title == declared["title"])
    check("a path and an already-loaded dict give the same answer",
          song_from_blueprint(moonlight)[0].sections
          == song_from_blueprint(__import__("json").load(open(moonlight)))[0]
          .sections)


def test_song_from_blueprint_rejects_an_undeclared_function():
    print("\n13. an unrecognised \"function\" value RAISES, the same "
          "contract Section() itself holds")
    check("a bogus function name is not silently dropped to UNDECLARED",
          _raises(lambda: song_from_blueprint(
              {"sections": [{"name": "x", "bars": 4, "function": "verse-ish",
                            "meter": {"beats": 4, "unit": 4}}], "lines": []})),
          "doctrine 45's move for `language`: an unknown value raises "
          "rather than being coerced or ignored")


def test_song_from_blueprint_owns_lines_by_bar_when_unnamed():
    print("\n14. an unnamed line is owned by bar; an unknown name refuses")
    named, unnamed, wrong = _drawn("test_song_from_blueprint_owns_lines/lines",
                                   3)
    obj = {"sections": [{"name": "a", "bars": 4, "meter": {"beats": 4, "unit": 4}},
                        {"name": "b", "bars": 4, "start_bar": 5,
                         "meter": {"beats": 4, "unit": 4}}],
           "lines": [{"text": named, "bar": 2, "section": "a"},
                     {"text": unnamed, "bar": 6},
                     {"text": wrong, "bar": 7,
                      "section": "nonexistent"}]}
    check("an unknown section name is refused instead of silently reassigned",
          _raises(lambda: song_from_blueprint(obj)))
    obj["lines"] = obj["lines"][:2]
    song, _ = song_from_blueprint(obj)
    check("a correctly-named line is owned by that section",
          song.lines[0].section == "a")
    check("an unnamed line is owned by whichever section its BAR falls in",
          song.lines[1].section == "b")


def test_song_from_blueprint_float_beats_are_exact():
    print("\n15. a float beat/duration in the JSON becomes the DECIMAL "
          "fraction, not its nearest binary neighbour")
    # DRAWN 2026-12-10 (typed words, round 3): ~~"text": "x"~~.
    obj = {"sections": [{"name": "a", "bars": 4, "meter": {"beats": 4, "unit": 4}}],
           "lines": [{"text": _one(
               "test_song_from_blueprint_float_beats_are_exact"),
               "bar": 1, "beat": 1.1, "duration": 0.1}]}
    song, _ = song_from_blueprint(obj)
    from fractions import Fraction as Fr
    check("beat 1.1 -> exactly 11/10, not the ~3602879701896397/... IEEE "
          "double closest to it",
          song.lines[0].beat == Fr(11, 10), str(song.lines[0].beat))
    check("duration 0.1 -> exactly 1/10",
          song.lines[0].duration == Fr(1, 10), str(song.lines[0].duration))


def _drift_reads_function():
    """Two spans NAMED 'x' and 'y' and both DECLARED chorus, at two lengths:
    the length-drift finding must fire on the declaration."""
    from quality.grid import return_findings
    s = Song(sections=[Section("x", 16, function="chorus"),
                       Section("y", 12, function="chorus")]).layout()
    s.lines = [Line("l", bar=b) for b in (1, 5, 17, 21)]
    f, _, _ = return_findings(s, "chorus")
    return "RETURN_LENGTH_DRIFT" in {x.code for x in f}


def test_a_recurred_single_use_function_is_reported():
    """SINGLE_USE_RECURRED could not fire for the whole life of this module.

    `song_function_report` built its question set from `recurrence == "returns"`
    or `convention.fixed_return`, and every function in `convention.single_use`
    has recurrence "once" and is in neither tuple -- the two are DISJOINT -- so
    `return_findings` was never handed one and the guard at its own line was
    unreachable. Found by declaring two bridges and getting silence.

    The three assertions below are the fix, its scope, and its cost:
    the check fires, it fires for every single-use function and not just the
    one that found it, and a well-formed song gains no new finding or refusal.
    """
    print("\n16. a single-use function declared twice is a finding")
    from quality.grid import (song_from_blueprint, song_function_report,
                              POPULAR_SONG, SECTION_FUNCTIONS)

    # One drawn line is the hook and the text of every section.
    hook = _one("test_a_recurred_single_use_function_is_reported/hook")

    def report(fns):
        # top-level "meter" is read by NOTHING — this fixture only ever
        # got 4/4 from the silent section default the reader now refuses.
        bp = {"bpm": 120, "hooks": [hook],
              "sections": [{"name": f"S{i}", "function": f,
                            "start_bar": 1 + 4 * i, "bars": 4,
                            "meter": {"beats": 4, "unit": 4},
                            "lines": [{"text": hook,
                                       "bar": 1 + 4 * i, "beat": 1,
                                       "duration": 1}]}
                           for i, f in enumerate(fns)]}
        song, hooks = song_from_blueprint(bp)
        return song_function_report(song, hooks=hooks)

    # REPINNED 2026-11-16 (stage 4): a bridge may come any number of times,
    # so the check that found this gap is now asked of a row the table
    # deals at most once, with the row, the body and the places drawn by
    # seed.
    import random
    rng = random.Random("stage4-two-copies")
    once_fn = rng.choice(_G.single_use_functions())
    fns = _with_copies(rng, once_fn, 2,
                       rng.sample(_free_rows(), rng.randint(1, 3)))
    codes = {f.code for f in report(fns)["findings"]}
    check(f"two copies of a once row earn SINGLE_USE_RECURRED ({fns})",
          "SINGLE_USE_RECURRED" in codes, f"codes: {sorted(codes)}")

    # Not just the bridge that found it: every single_use function, or the fix
    # is a patch on one example rather than on the gate.
    missed = []
    for fn in POPULAR_SONG.single_use:
        c = {f.code for f in report(["verse", fn, "chorus", fn])["findings"]}
        if "SINGLE_USE_RECURRED" not in c:
            missed.append(fn)
    check("every single_use function is covered, not only the drawn one",
          not missed,
          f"silent for: {missed}" if missed else
          f"fires for all of {list(POPULAR_SONG.single_use)}")

    # The gate is count>1, not declaredness. A song with one intro must not
    # start paying a SINGLE_INSTANCE refusal for having an ordinary intro.
    clean = report(["intro", "verse", "chorus", "bridge"])
    check("a well-formed song gains no SINGLE_USE_RECURRED",
          "SINGLE_USE_RECURRED" not in {f.code for f in clean["findings"]})
    check("and gains no SINGLE_INSTANCE refusal for its one intro",
          not any(r.code == "SINGLE_INSTANCE" and "intro" in r.message
                  for r in clean["refusals"]),
          "gating on count>1 is what keeps the ordinary case silent")

    # Pin the disjointness that made it unreachable, so a later edit that
    # reintroduces the overlap assumption fails here rather than in silence.
    overlap = set(POPULAR_SONG.fixed_return) & set(POPULAR_SONG.single_use)
    check("fixed_return and single_use are still disjoint", not overlap,
          "the guard is reached by its own branch, not by an overlap")
    once = [f for f in POPULAR_SONG.single_use
            if SECTION_FUNCTIONS[f].recurrence != "once"]
    check("every single_use function still has recurrence 'once'", not once,
          f"otherwise the returns-branch would reach them: {once}")
    # AND THE CONVERSE, WHICH IS THE DIRECTION THAT WAS FALSE. The check above
    # shipped alone, and `reprise` -- declared recurrence "once" in the
    # vocabulary, absent from the tuple -- passed it every time while being
    # unreachable at both gates. Half a set equality is not a set equality.
    unlisted = sorted(fn for fn, s in SECTION_FUNCTIONS.items()
                      if s.recurrence == "once"
                      and fn not in POPULAR_SONG.single_use)
    check("and every recurrence-'once' function is listed in single_use",
          not unlisted,
          f"unreachable at both gates: {unlisted}" if unlisted else
          f"the two spellings of 'expected once' agree on all "
          f"{len(POPULAR_SONG.single_use)} members")


# ---------------------------------------------------------------------------
# THE THREE CLAIMS BELOW WERE AUDIT CLAIMS. Each was reproduced first and each
# reproduced, so each has a fix and a regression here that fails without it.
# ---------------------------------------------------------------------------


def _hook_fixture(tag):
    """-> the lines of the hook song, drawn under `tag`: the hook (the first
    three words of a drawn line), the line that carries it (the hook and one
    more word, so the hook is a fragment inside a line), and two lines that
    do not hold it."""
    a, b, c, d = _apart(tag, 4, words="5-9")
    hook = " ".join(tokens(a)[:3])
    return {"hook": hook, "carrier": f"{hook} {tokens(b)[0]}",
            "first": c, "second": d}


def _hook_song(fx, last_function=None):
    """A hook in two DECLARED choruses and once more in a final section whose
    function is `last_function` -- None meaning nobody declared it."""
    secs = [Section("v1", 4, function="verse"),
            Section("c1", 4, function="chorus"),
            Section("v2", 4, function="verse"),
            Section("c2", 4, function="chorus"),
            Section("last", 4, function=last_function or UNDECLARED)]
    s = Song(sections=secs, title=fx["hook"]).layout()
    s.lines = [Line(fx["first"], bar=1),
               Line(fx["carrier"], bar=5),
               Line(fx["second"], bar=9),
               Line(fx["carrier"], bar=13),
               Line(fx["carrier"], bar=17)]
    return s


def test_hook_confined_and_the_undeclared_landing():
    """HOOK_CONFINED fired on a hook that had LEFT the one function it names.

    `len(fns - {UNDECLARED}) == 1` counts UNDECLARED as no function rather
    than as an unanswerable one, so a hook occurring twice in the chorus and
    once in a section nobody declared reported "returns 3 times and never
    leaves one function". Its own evidence line gave the branch away: it
    printed `occurs only in '' sections`, the UNDECLARED marker, which sorts
    ahead of every real function name.

    Doctrine 28: "confined" and "cannot tell where it went" are two answers,
    and doctrine 79 puts the second in the refusal count -- never in a finding.
    """
    print("\n17. HOOK_CONFINED and the undeclared landing")
    from quality.grid import hook_findings

    fx = _hook_fixture("test_hook_confined_and_the_undeclared_landing")
    hook = fx["hook"]
    f, r = hook_findings(_hook_song(fx))
    check("no hook declared -> the question is refused, not answered",
          [x.code for x in r] == ["HOOK_UNDECLARED"] and not f)

    f, r = hook_findings(_hook_song(fx), [hook])
    codes, rcodes = {x.code for x in f}, {x.code for x in r}
    check("a hook that also lands in an UNDECLARED section is not CONFINED",
          "HOOK_CONFINED" not in codes,
          f"findings {sorted(codes)} — the third occurrence is in a section "
          f"whose function nobody declared, so whether the hook stays in the "
          f"chorus is CANNOT TELL")
    partly = [x.message for x in r
              if x.code == "HOOK_PLACEMENT_PARTLY_UNDECLARED"]
    check("it is a REFUSAL, and it names how many landings are undeclared",
          "HOOK_PLACEMENT_PARTLY_UNDECLARED" in rcodes
          and "1 of those" in partly[0],
          partly[0] if partly else f"refusals: {sorted(rcodes)}")
    check("and no finding ever names the UNDECLARED marker as a function",
          not any("''" in x.evidence or "'' sections" in x.evidence
                  for x in f),
          [x.evidence[:70] for x in f])

    # THE POSITIVE CASE MUST SURVIVE. A hook confined to declared choruses is
    # still confined; a fix that silenced it would trade one wrong answer for
    # another (and `quality/test_revise.py` test 27 asserts this same finding
    # on the moonlight fixture).
    f2, _ = hook_findings(_hook_song(fx, "chorus"), [hook])
    check("with the last section DECLARED a chorus, HOOK_CONFINED fires again",
          "HOOK_CONFINED" in {x.code for x in f2},
          ([x.evidence for x in f2] or ["(no findings)"])[0][:90])
    check("and it names the chorus rather than the empty string",
          any("'chorus' sections" in x.evidence for x in f2
              if x.code == "HOOK_CONFINED"))

    # The hook demonstrably leaving one declared function for another is an
    # ANSWER, not a refusal: nothing about it is undecided.
    f3, r3 = hook_findings(_hook_song(fx, "verse"), [hook])
    check("a hook that leaks into a declared verse is neither confined nor "
          "refused",
          "HOOK_CONFINED" not in {x.code for x in f3}
          and "HOOK_PLACEMENT_PARTLY_UNDECLARED" not in {x.code for x in r3},
          f"findings {sorted({x.code for x in f3})}, "
          f"refusals {sorted({x.code for x in r3})}")


def test_the_three_counts_all_count_questions():
    """`answered` was `asked - len(refusals)` — questions minus RECORDS.

    One question can record more than one refusal: `hook_findings` refuses the
    placement question AND the title question, both inside the single call
    `song_function_report` counts as one ask. The report below asked three
    questions and printed `answered -1`, a negative count of answers, because
    four records were subtracted from three questions.
    """
    print("\n18. asked / answered / refused are three counts of QUESTIONS")
    from quality.grid import song_function_report

    hook, lead = _apart("test_the_three_counts_all_count_questions", 2,
                        words="4-8")
    hook = " ".join(tokens(hook)[:3])
    s = Song(sections=[Section("a", 4), Section("b", 4),
                       Section("c", 4)]).layout()      # no title, nothing
    s.lines = [Line(hook, bar=b) for b in (1, 5, 9)]  # declared
    rep = song_function_report(s, hooks=[hook])
    check("one question that records two refusals is still one question",
          rep["asked"] == 3 and rep["refused"] == 3 and rep["answered"] == 0,
          f"asked {rep['asked']}, answered {rep['answered']}, refused "
          f"{rep['refused']}; records {rep['refusal_records']}")
    check("a count of answers is never negative", rep["answered"] >= 0)
    check("asked == answered + refused",
          rep["asked"] == rep["answered"] + rep["refused"])
    check("the extra RECORD is disclosed rather than folded into the three",
          rep["refusal_records"] == 4 > rep["refused"],
          f"{rep['refusal_records']} records from {rep['refused']} refused "
          f"questions: {[x.code for x in rep['refusals']]} — doctrine 79 "
          f"wants three counts of the same kind of thing, and the list is "
          f"returned in full either way")

    # A question that is answered on six channels and refuses the seventh is
    # counted refused ONCE, not once per channel: the conservative direction.
    s2 = Song(sections=[Section("v", 4, function="verse"),
                        Section("c", 4, function="chorus"),
                        Section("v2", 4, function="verse"),
                        Section("c2", 4, function="chorus"),
                        Section("b", 4, function="bridge")],
              title=hook).layout()
    # five lines that differ only in the numeral after one drawn word
    s2.lines = [Line(f"{tokens(lead)[0]} {i} {hook}", bar=1 + 4 * i)
                for i in range(5)]
    rep2 = song_function_report(s2, hooks=[hook])
    # THREE CONTRAST QUESTIONS SINCE 2026-11-13, each refused ONCE: every
    # pair the table names is asked where the song declares both sides, and
    # this song declares bridge/verse, chorus/verse and bridge/chorus. Its
    # five lines are one line repeated, so no measured channel separates
    # any pair and the unread rhyme channel leaves each answer unknown.
    check("a partly-refused question is one refused question, not several",
          rep2["asked"] == rep2["answered"] + rep2["refused"]
          and rep2["refused"] == 3
          and {x.code for x in rep2["refusals"]} == {"CHANNEL_NOT_MEASURED"},
          f"asked {rep2['asked']}, answered {rep2['answered']}, refused "
          f"{rep2['refused']}: {[x.code for x in rep2['refusals']]} — no "
          f"rhyme key was declared, so `rhyme_inventory` was not measured")


def test_the_ask_gate_reaches_every_function_that_is_expected_once():
    """`reprise` was asked by nothing, ever, and answered by nothing either.

    The gate the SINGLE_USE_RECURRED fix installed reads
    `convention.single_use`, and `reprise` -- `recurrence="once"` in the
    vocabulary since it was written -- was not in that tuple. So a song
    declaring two reprises was neither asked the question nor charged the
    finding: the same defect the fix was for, one member further out, because
    the fix keyed on a hand-copied list rather than on the vocabulary's own
    declaration.

    The five `open` functions stay unasked ON PURPOSE and this test says so:
    "open" is the vocabulary declaring that the convention expects nothing
    about how often they occur, and measuring drift against an expectation
    nobody holds is noise on a correct song (doctrine 7).
    """
    print("\n19. THE ASK GATE — reachable, deliberately unreachable, and the "
          "cost on a well-formed song")
    from quality.grid import (POPULAR_SONG, SECTION_FUNCTIONS,
                              song_from_blueprint, song_function_report)

    hook = _one("test_the_ask_gate_reaches_every_function/hook")

    def report(fns, **kw):
        bp = {"hooks": [hook],
              "sections": [{"name": f"S{i}", "function": f,
                            "start_bar": 1 + 4 * i, "bars": 4 + i,
                            "meter": {"beats": 4, "unit": 4},
                            "lines": [{"text": hook,
                                       "bar": 1 + 4 * i, "beat": 1,
                                       "duration": 1}]}
                           for i, f in enumerate(fns)]}
        song, hooks = song_from_blueprint(bp)
        return song_function_report(song, hooks=hooks, **kw)

    # REPINNED 2026-11-16 (stage 4): reprise is "open" now, so two of them
    # are neither asked nor a note; the question is put to two copies of a
    # row the table deals at most once, the row and the body drawn by seed.
    import random
    rng = random.Random("stage4-asked")
    once_fn = rng.choice(_G.single_use_functions())
    rep = report(_with_copies(rng, once_fn, 2,
                              rng.sample(_free_rows(), rng.randint(1, 3))))
    check("two copies of a once row are ASKED at all",
          once_fn in rep["returns"],
          f"{once_fn}; questions asked: {sorted(rep['returns'])}")
    check("and answered: a recurred single-use function is a finding",
          "SINGLE_USE_RECURRED" in {f.code for f in rep["findings"]},
          f"codes: {sorted({f.code for f in rep['findings']})}")

    # Not one function: EVERY function the vocabulary calls "once".
    once_fns = sorted(fn for fn, s in SECTION_FUNCTIONS.items()
                      if s.recurrence == "once")
    missed = [fn for fn in once_fns
              if "SINGLE_USE_RECURRED" not in
              {f.code for f in report(["verse", fn, "chorus", fn])["findings"]}]
    check("every recurrence-'once' function is reachable, not just the "
          "listed ones", not missed, f"silent for: {missed}" if missed else
          f"all {len(once_fns)} of them: {once_fns}")

    # THE DELIBERATE HALF. Recorded as a decision so a later session reads a
    # choice rather than an omission.
    open_fns = sorted(fn for fn, s in SECTION_FUNCTIONS.items()
                      if s.recurrence == "open")
    still_silent = [fn for fn in open_fns
                    if fn not in report(["verse", fn, "chorus", fn])["returns"]]
    check("the 'open' functions are still not asked, on purpose",
          still_silent == open_fns,
          f"{open_fns} — 'open' means the convention expects nothing about "
          f"how often they occur; a vamp is a repeating figure HELD OPEN and "
          f"reporting that two of them differ in length would be a finding "
          f"against an expectation nobody declared")

    # AND THE COST, MEASURED ON A REAL FIXTURE rather than argued: a
    # well-formed song must report exactly what it reported before. A change
    # that adds a finding here is a regression, not a fix.
    song, hooks = song_from_blueprint(FUNCTION_SONG)
    real = song_function_report(song, hooks=hooks)
    check("the well-formed fixture gains nothing: same findings as before",
          [f.code for f in real["findings"]]
          == ["RETURN_LOCKED", "HOOK_CONFINED", "TITLE_NOT_IN_HOOK"],
          [f.code for f in real["findings"]])
    # THE TRIPLE IS REPINNED (5, 4, 1) -> (5, 4, 1), 2026-08-22: the
    # PLACEMENT question joined the report (`MISSING.md` M-54) and this
    # fixture answers it cleanly, so one more question is asked and one more
    # answered. THE FINDING LIST IS UNMOVED, which is this section's actual
    # subject and is asserted immediately above -- "the well-formed fixture
    # gains nothing" is a claim about FINDINGS and it still holds. A count
    # that moves because a new question is genuinely put is a repin, not a
    # regression (doctrine 58/91).
    # REPINNED (5, 4, 1) -> (7, 6, 1), 2026-11-13: the chorus/verse and
    # bridge/chorus contrasts are now asked (the table names them and the
    # owner ruled that no row's promise stays prose), and on this fixture a
    # measured channel separates both pairs, which answers each question
    # whatever the undeclared rhyme key left unread. The one refusal is the
    # bridge/verse question's, as before. THE FINDING LIST IS UNMOVED,
    # asserted above.
    check("same refusals, and the same three counts",
          [r.code for r in real["refusals"]] == ["CHANNEL_NOT_MEASURED"]
          and (real["asked"], real["answered"], real["refused"]) == (7, 6, 1),
          f"asked {real['asked']}, answered {real['answered']}, refused "
          f"{real['refused']}")


def test_a_section_dealt_once_gets_no_remark():
    """~~RETURN_NEVER_RETURNS shipped with no test anywhere in the repo.~~

    REMOVED IN STAGE 4 (owner's ruling, 16 Nov 2026): any section may be
    dealt once, so "the song declares a chorus and never comes back to it"
    is no longer said. The code is gone from the grader, its severity table
    and the census; a song with one chorus reports a SINGLE_INSTANCE
    refusal (cannot tell) and no finding.
    """
    print("\n20. a declared chorus that comes once gets no remark")
    from quality import gate_census
    from quality.grid import (SEVERITY, return_findings,
                              song_function_report)

    title, text = _drawn("test_a_section_dealt_once_gets_no_remark", 2)
    s = Song(sections=[Section("v1", 8, function="verse"),
                       Section("c", 8, function="chorus"),
                       Section("v2", 8, function="verse")],
             title=title).layout()
    s.lines = [Line(text, bar=b) for b in (1, 9, 17)]
    f, r, _ = return_findings(s, "chorus")
    check("one chorus in the whole song is no finding",
          "RETURN_NEVER_RETURNS" not in {x.code for x in f},
          [x.code for x in f])
    check("the other half of the branch is still a refusal",
          "SINGLE_INSTANCE" in {x.code for x in r})
    check("and the report carries no such code either",
          "RETURN_NEVER_RETURNS" not in {x.code for x in
                                         song_function_report(s)["findings"]})
    here = os.path.dirname(os.path.abspath(__file__))
    left = [name for name in ("grid.py", "gate_census.py", "revise.py",
                              "plan.py")
            if "RETURN_NEVER_RETURNS" in open(os.path.join(here, name),
                                              encoding="utf-8").read()]
    check("no code file names the removed remark",
          not left and "RETURN_NEVER_RETURNS" not in SEVERITY, left)
    # THE SCAN ABOVE IS FOUR CODE FILES (stage 4 fix round, 2026-11-18). A
    # comment in `test_plan.py` and a list in a design note beside it still
    # spoke of the remark as live. So every `.py` and `.md` file in this
    # folder and the one above it is read too. There the remark may be
    # named in struck-through text, or on a line that says it was removed;
    # this test's own lines name it to look for it.
    import inspect
    import re
    own = inspect.getsource(test_a_section_dealt_once_gets_no_remark)
    live = []
    for path in sorted(p for d in (here, os.path.join(here, ".."))
                       for ext in ("*.py", "*.md")
                       for p in glob.glob(os.path.join(d, ext))):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if "RETURN_NEVER_RETURNS" not in text:
            continue
        if os.path.samefile(path, __file__):
            text = text.replace(own, "\n" * own.count("\n"))
        text = re.sub(r"~~.*?~~", lambda m: "\n" * m.group(0).count("\n"),
                      text, flags=re.S)
        live += [f"{os.path.basename(path)}:{n}"
                 for n, line in enumerate(text.splitlines(), 1)
                 if "RETURN_NEVER_RETURNS" in line
                 and "removed" not in line.lower()]
    check("no test or note beside it speaks of the remark as live",
          not live, live)


def test_a_repeated_edge_row_gets_one_note():
    """STAGE 4, ONE FACT ONE NOTE. Only intro, outro and coda are dealt at
    most once, and each stands at an edge, so a repeated one is also out of
    its place. It gets ONE note, `SINGLE_USE_RECURRED`, naming every copy
    off the edge; no `SECTION_NOT_AT_BOUNDARY` for those copies and no
    drift note. One copy in the middle is a different fact and keeps its
    `SECTION_NOT_AT_BOUNDARY`. Positions and counts are drawn by seed."""
    print("\n20b. a repeated intro, outro or coda gets one note")
    import random
    from quality.grid import (POPULAR_SONG, SECTION_FUNCTIONS,
                              song_from_blueprint, song_function_report)

    def report(fns):
        bp = {"sections": [{"name": f"S{i}", "function": f,
                            "start_bar": 1 + 4 * i, "bars": 4 + i % 2,
                            "meter": {"beats": 4, "unit": 4},
                            "lines": [{"text": text,
                                       "bar": 1 + 4 * i, "beat": 1,
                                       "duration": 1}]}
                           for i, f in enumerate(fns)]}
        song, hooks = song_from_blueprint(bp)
        return song_function_report(song, hooks=hooks)

    rng = random.Random("stage4-one-note")
    text = _drawn_words(rng, 3)
    free = _free_rows()
    bad = []
    runs = 0
    for fn in POPULAR_SONG.single_use:
        edge = SECTION_FUNCTIONS[fn].boundary
        for _ in range(20):
            body = [rng.choice(free) for _ in range(rng.randint(1, 4))]
            fns = _with_copies(rng, fn, rng.randint(2, 4), body)
            off = [i for i, f in enumerate(fns) if f == fn and not (
                (edge == "first" and i == 0)
                or (edge == "last" and i == len(fns) - 1))]
            rep = report(fns)
            runs += 1
            notes = [f for f in rep["findings"]
                     if f.code == "SINGLE_USE_RECURRED"]
            moved = [f for f in rep["findings"]
                     if f.code == "SECTION_NOT_AT_BOUNDARY"]
            drift = [f for f in rep["findings"] if f.code.startswith(
                "RETURN_") and fn in f.message]
            named = all(f"section {i + 1}" in notes[0].evidence
                        for i in off) if notes else False
            if len(notes) != 1 or moved or drift or not named:
                bad.append((fns, [f.code for f in rep["findings"]]))
    check(f"one note naming every copy off the edge, in {runs} drawn songs",
          not bad, bad[:3])
    lone = []
    for fn in POPULAR_SONG.single_use:
        rep = report([rng.choice(free), fn, rng.choice(free)])
        codes = [f.code for f in rep["findings"]]
        if codes.count("SECTION_NOT_AT_BOUNDARY") != 1 or \
                "SINGLE_USE_RECURRED" in codes:
            lone.append((fn, codes))
    check("one copy in the middle keeps its own SECTION_NOT_AT_BOUNDARY",
          not lone, lone)


def test_the_recurred_note_says_of_the_table_only_what_it_holds():
    """STAGE 4 FIX ROUND (2026-11-18). `SINGLE_USE_RECURRED` fires on
    `fn in convention.single_use`, and a caller may pass its own list. The
    note said "the section table deals it at most once" whatever the table
    held, so under a caller's list naming an "open" row it gave the table
    two values, one of them false.

    Every row of the table, two copies at places drawn by seed, that row as
    the caller's `single_use`. Each part of the note that names the table
    names the row's own `recurrence` value and no other value."""
    print("\n20c. the recurred note says of the table only what it holds")
    import random
    import re
    from dataclasses import replace
    from quality.grid import (POPULAR_SONG, RECURRENCE_READERS,
                              SECTION_FUNCTIONS, return_findings)

    rng = random.Random("stage4-fix-note-source")
    free = _free_rows()
    silent, false_value, value_unsaid = [], [], []
    for fn, spec in SECTION_FUNCTIONS.items():
        fns = _with_copies(rng, fn, 2, [rng.choice(free)
                                        for _ in range(rng.randint(1, 3))])
        song = Song(sections=[Section(f"S{i}", 4, function=f)
                              for i, f in enumerate(fns)]).layout()
        found, _, _ = return_findings(
            song, fn, convention=replace(POPULAR_SONG, single_use=(fn,)))
        notes = [x for x in found if x.code == "SINGLE_USE_RECURRED"]
        if len(notes) != 1:
            silent.append(fn)
            continue
        # One part is one clause: cut at a sentence end, at ";" and at "and".
        said = f"{notes[0].message}. {notes[0].evidence}"
        parts = [p for p in re.split(r"\.\s+|;\s*|\s+and\s+", said)
                 if re.search(r"\btable\b", p)]
        named = [{v for v in RECURRENCE_READERS if re.search(rf"\b{v}\b", p)}
                 for p in parts]
        if any(n - {spec.recurrence} for n in named):
            false_value.append((fn, spec.recurrence, parts))
        if {spec.recurrence} not in named:
            value_unsaid.append((fn, spec.recurrence, parts))
    check(f"all {len(SECTION_FUNCTIONS)} rows get the note under their own "
          f"single_use list", not silent, silent)
    check("no part that names the table gives a value the row does not hold",
          not false_value, false_value[:3])
    check("and one part gives the row's own value",
          not value_unsaid, value_unsaid[:3])


def test_a_gloss_that_says_contrast_names_what_the_code_compares():
    """STAGE 4 FIX ROUND (2026-11-18). The bridge gloss said the row
    contrasts "with what came before". The code reads `contrasts_with`,
    and `bridge_contrast` compares the row with every copy of those rows
    in the song, wherever each stands; `needs_before` asks only for some
    section first. So a gloss that says its row contrasts names the rows in
    `contrasts_with`. The second half shows why it cannot say "before": the
    contrast is measured the same with the other row first and with it
    last, on bar counts drawn by seed."""
    print("\n20d. a gloss that says contrast names what the code compares")
    import random
    import re
    from quality.grid import SECTION_FUNCTIONS, bridge_contrast

    rng = random.Random("stage4-fix-contrast-gloss")
    said = [fn for fn, sp in SECTION_FUNCTIONS.items()
            if "contrast" in sp.gloss.lower()]
    check("at least one gloss says its row contrasts", bool(said), said)
    unnamed, one_way = [], []
    for fn in said:
        sp = SECTION_FUNCTIONS[fn]
        words = set(re.findall(r"[a-z_]+", sp.gloss.lower()))
        unnamed += [(fn, other) for other in sp.contrasts_with
                    if not {other, other + "s", other + "es"} & words]
        for other in sp.contrasts_with:
            bars = dict(zip((fn, other), rng.sample(range(2, 12), 2)))
            for order in ((other, fn), (fn, other)):
                song = Song(sections=[Section(f"S{i}", bars[f], function=f)
                                      for i, f in enumerate(order)]).layout()
                _, _, channels = bridge_contrast(song, fn, (other,))
                if "bars" not in channels.get("_separating", ()):
                    one_way.append((order, bars))
    check("each such gloss names every row in its `contrasts_with`",
          not unnamed, unnamed)
    check("and the contrast is measured with the other row first or last",
          not one_way, one_way)


def test_every_returns_as_value_has_a_reader():
    """STAGE 4 FIX ROUND (2026-11-18, owner's ruling of 18 Nov 2026). The
    `returns_as` column held four values and code read two of them:
    nothing read "varied" or "n/a". Every value in the column is in
    `RETURNS_AS_READERS` now, and the table does not load with a value that
    has no reader, or with a value on a row nothing asks about its returns.

    The check is run on a changed copy of the table, once for every row:
    with a word drawn by seed that the reader table does not hold, and
    with each value that names a note."""
    print("\n20e. every `returns_as` value has a reader")
    import random
    from dataclasses import replace
    from quality.grid import (RECURRENCE_READERS, RETURNS_AS_READERS,
                              SECTION_FUNCTIONS, check_returns_as_readers)

    def refusal(changed=None, readers=None):
        try:
            check_returns_as_readers(changed, readers)
        except UnknownFunction as e:
            return str(e)
        return ""

    def with_row(fn, **change):
        return dict(SECTION_FUNCTIONS,
                    **{fn: replace(SECTION_FUNCTIONS[fn], **change)})

    held = {sp.returns_as for sp in SECTION_FUNCTIONS.values()}
    check("the values the rows hold are the values that have a reader",
          held == set(RETURNS_AS_READERS),
          f"rows hold {sorted(held)}, readers {sorted(RETURNS_AS_READERS)}")
    named = sorted({c for codes in RETURNS_AS_READERS.values() for c in codes})
    check("every note a value names is a note in the severity table",
          bool(named) and all(SEVERITY.get(c) == "note" for c in named), named)
    check("the table as it stands loads", refusal() == "", refusal())

    rng = random.Random("stage4-fix-returns-as-readers")
    odd = [w for w in _drawn_words(rng, 3 * len(SECTION_FUNCTIONS)).split()
           if w not in RETURNS_AS_READERS]
    values = [v for v in RETURNS_AS_READERS if v]
    unread = [r for r, reader in RECURRENCE_READERS.items()
              if reader != "asked"]
    no_reader, on_unasked, on_asked, moved = [], [], [], []
    for (fn, sp), word in zip(SECTION_FUNCTIONS.items(), odd):
        asked = RECURRENCE_READERS[sp.recurrence] == "asked"
        said = refusal(with_row(fn, returns_as=word))
        if not (repr(fn) in said and repr(word) in said):
            no_reader.append((fn, word, said))
        for value in values:
            said = refusal(with_row(fn, returns_as=value))
            if asked and said:
                on_asked.append((fn, value, said))
            if not asked and not (repr(fn) in said and repr(value) in said):
                on_unasked.append((fn, value, said))
        for recurrence in unread if sp.returns_as else ():
            said = refusal(with_row(fn, recurrence=recurrence))
            if not (repr(fn) in said and repr(sp.returns_as) in said):
                moved.append((fn, recurrence, said))
    check(f"a value with no reader is refused on each of the "
          f"{len(SECTION_FUNCTIONS)} rows, by row and value",
          len(odd) >= len(SECTION_FUNCTIONS) and not no_reader, no_reader[:3])
    check("a value that names a note is refused on every row that is not "
          "asked about its returns", not on_unasked, on_unasked[:3])
    check("and stands on every row that is asked", not on_asked, on_asked[:3])
    check("a row that holds a value is refused once it is no longer asked",
          not moved, moved[:3])
    kept = [v for v in RETURNS_AS_READERS if repr(v) not in refusal(
        readers={k: c for k, c in RETURNS_AS_READERS.items() if k != v})]
    check("each value is refused when its reader is taken out of the table",
          not kept, kept)


def _returning_song(fns, lines):
    """-> the function report of a song with one 4-bar section per name in
    `fns`. Section i holds the lines `lines[i]`, one to a bar."""
    from quality.grid import song_function_report
    bp = {"sections": [{"name": f"S{i}", "function": f,
                        "start_bar": 1 + 4 * i, "bars": 4,
                        "meter": {"beats": 4, "unit": 4}}
                       for i, f in enumerate(fns)],
          "lines": [{"text": text, "bar": 1 + 4 * i + k, "beat": 1,
                     "duration": 4}
                    for i in range(len(fns))
                    for k, text in enumerate(lines[i])]}
    song, hooks = song_from_blueprint(bp)
    return song_function_report(song, hooks=hooks)


def test_a_row_gets_the_return_notes_its_value_names():
    """STAGE 4 FIX ROUND (2026-11-18, owner's ruling of 18 Nov 2026). A
    prechorus or a drop holds "varied", and one that came back word for
    word got no remark. It gets `RETURNS_WITH_SAME_WORDS` now, the note a
    "new words" row gets, with the row's own value in the text. A row that
    holds "" is asked nothing about a return.

    Every row of the table, in two songs drawn by seed: two or three
    copies of the row at drawn places among other rows that come once,
    every line dictionary words drawn by seed. In the first song each
    later copy has the first copy's lines. In the second each copy has its
    own."""
    print("\n20f. a row gets the return notes its value names, and no other")
    import random
    import re
    from quality.grid import RETURNS_AS_READERS, SECTION_FUNCTIONS

    rng = random.Random("stage4-fix-varied-note")
    expected = {"same": {"RETURNS_WITH_SAME_WORDS", "RETURN_LOCKED"},
                "own": {"RETURNS_WITH_NEW_WORDS"}}
    named = {c for codes in RETURNS_AS_READERS.values() for c in codes}
    check("one of the two songs can earn each note the reader table names",
          expected["same"] | expected["own"] == named, sorted(named))
    words = iter(_drawn_words(rng, 6000).split())
    free = _free_rows()
    got, drawn = {}, {}
    for fn in SECTION_FUNCTIONS:
        fns = drawn[fn] = _with_copies(rng, fn, rng.randint(2, 3), rng.sample(
            [f for f in free if f != fn], rng.randint(1, 3)))
        count = rng.randint(1, 3)
        own = [[" ".join(next(words) for _ in range(4)) for _ in range(count)]
               for _ in fns]
        same = [own[fns.index(fn)] if f == fn else ls
                for f, ls in zip(fns, own)]
        for kind, lines in (("same", same), ("own", own)):
            got[fn, kind] = [f for f in _returning_song(fns, lines)["findings"]
                             if f.code in named]

    def codes(fn, kind):
        return sorted(f.code for f in got[fn, kind])

    varied = [fn for fn, sp in SECTION_FUNCTIONS.items()
              if sp.returns_as == "varied"]
    check(f"each \"varied\" row that returns word for word gets the note "
          f"{varied}", bool(varied) and all(
              codes(fn, "same") == ["RETURNS_WITH_SAME_WORDS"]
              for fn in varied), [(fn, codes(fn, "same")) for fn in varied])
    check("and it is a note", all(f.severity == "note" for fn in varied
                                  for f in got[fn, "same"]))
    check("and it gets none when each copy has its own words",
          all(not got[fn, "own"] for fn in varied),
          [(fn, codes(fn, "own")) for fn in varied])
    blank = [fn for fn, sp in SECTION_FUNCTIONS.items() if sp.returns_as == ""]
    noted = [(fn, kind, codes(fn, kind)) for fn in blank
             for kind in expected if got[fn, kind]]
    check(f"each of the {len(blank)} rows whose value is \"\" gets no return "
          f"note, with the same words or its own", bool(blank) and not noted,
          noted[:3])
    wrong = [(fn, kind, codes(fn, kind)) for fn, kind in got
             if set(codes(fn, kind)) != expected[kind] & set(
                 RETURNS_AS_READERS[SECTION_FUNCTIONS[fn].returns_as])]
    check(f"all {len(SECTION_FUNCTIONS)} rows get the notes their value "
          f"names and no other", not wrong, wrong[:3])
    # A copy with no lines under it has no words to repeat: two instrumental
    # drops are not "the same words". The same songs, with every line out.
    can = [fn for fn, sp in SECTION_FUNCTIONS.items()
           if "RETURNS_WITH_SAME_WORDS" in RETURNS_AS_READERS[sp.returns_as]]
    wordless = [fn for fn in can if any(
        f.code == "RETURNS_WITH_SAME_WORDS" for f in _returning_song(
            drawn[fn], [[] for _ in drawn[fn]])["findings"])]
    check(f"a row whose copies have no lines gets no same-words note {can}",
          bool(can) and not wordless, wordless)
    # The same-words note is one text for two values, so it gives the row's
    # own value and names no other. It is text a model reads: no examples.
    untrue = []
    for fn, sp in SECTION_FUNCTIONS.items():
        for f in got[fn, "same"]:
            if f.code != "RETURNS_WITH_SAME_WORDS":
                continue
            said = f"{f.message}. {f.evidence}"
            other = [v for v in RETURNS_AS_READERS if v and v != sp.returns_as
                     and re.search(rf"\b{re.escape(v)}\b", said)]
            if (repr(sp.returns_as) not in said or other or fn not in said
                    or re.search(r"e\.g\.|such as|for example", said)):
                untrue.append((fn, sp.returns_as, said))
    check("the same-words note gives the row's own table value and no other",
          not untrue, untrue[:3])


def test_a_draft_that_follows_the_plan_gets_no_same_words_note():
    """STAGE 4 FIX ROUND (2026-11-18, owner's ruling of 18 Nov 2026). The
    planner gives each copy of a "varied" row its own lines, so a draft
    that follows the plan gets no `RETURNS_WITH_SAME_WORDS`. A draft whose
    later copies of the row repeat the first, line for line, gets one, for
    that row, and it is a note.

    Plans by seed in each form, each "varied" row asked for twice or more
    (`sections.<row>>=2`). Every line is dictionary words drawn by seed; a
    line the plan makes a return of an earlier line repeats that line."""
    print("\n20g. a draft that follows the plan gets no same-words note")
    import random
    from quality import plan as _PL
    from quality.grid import SECTION_FUNCTIONS, song_function_report

    rng = random.Random("stage4-fix-varied-plan")
    bank = _drawn_words(rng, 3000).split()

    def follow(plan):
        back = {int(b): int(a) for a, b in (
            pair.split(",") for pair in plan["returns"].split(";") if pair)}
        lines = []
        for i in range(1, plan["total_lines"] + 1):
            lines.append(lines[back[i] - 1] if i in back
                         else " ".join(bank[i - 1::1000]))
        return lines

    def notes(plan, lines):
        song, hooks = song_from_blueprint(_PL.fill_plan(plan, lines))
        return [f for f in song_function_report(song, hooks=hooks)["findings"]
                if f.code == "RETURNS_WITH_SAME_WORDS"]

    varied = [fn for fn, sp in SECTION_FUNCTIONS.items()
              if sp.returns_as == "varied"]
    followed, copied, uneven, runs = [], [], [], 0
    for form in _PL.PLAN_FORMS:
        for fn in varied:
            for seed in rng.sample(range(1, 10_000), 3):
                plan = _PL.make_plan(seed, form=form,
                                     wants=[f"sections.{fn}>=2"])
                held = [[slot["line"] for slot in plan["line_slots"]
                         if slot["section"] == sec["name"]]
                        for sec in plan["sections"] if sec["function"] == fn]
                first, later = held[0], held[1:]
                if not later or any(len(ls) != len(first) for ls in later):
                    uneven.append((form, fn, seed, [len(ls) for ls in held]))
                    continue
                runs += 1
                lines = follow(plan)
                if notes(plan, lines):
                    followed.append((form, fn, seed))
                for ls in later:
                    for a, b in zip(first, ls):
                        lines[b - 1] = lines[a - 1]
                found = notes(plan, lines)
                if not (len(found) == 1 and found[0].severity == "note"
                        and fn in found[0].message):
                    copied.append((form, fn, seed, [f.message for f in found]))
    check(f"every plan gives the row two or more copies of one length "
          f"({runs} plans, rows {varied})", runs > 0 and not uneven, uneven)
    check(f"no same-words note on the {runs} drafts that follow their plans",
          not followed, followed)
    check("one note, for the row, on each draft whose later copies repeat "
          "the first", not copied, copied[:3])


# ---------------------------------------------------------------------------
# THE VARIATION LADDER — `compare_returns`, and what it costs to collapse it
#
# `VARIATION_KINDS` is the object doctrine 24 is about: the conjunctive coda
# rule RELABELS instead of deleting, and so does this — a chorus that comes
# back one line short is not "the same" and not "different", it is TRUNCATED,
# and the test of the rule is whether the harness can say MORE afterwards.
# Nothing in this repo checked that it still could. Both tests below were
# written against a surviving mutant (`quality/mutate.py` QG1): drop the two
# unmatched-line conditions from the VERBATIM branch and ten test files,
# `test_grid.py` and `test_song_function.py` among them, stayed green.
#
# Doctrine 94 is why they did. Every assertion this repo owned about
# `compare_returns` was somebody writing a verbatim return and checking that
# it reported VERBATIM — and a rule that is too GENEROUS about VERBATIM passes
# every one of those by construction. Nobody had cut a line and looked.
# ---------------------------------------------------------------------------

def _chorus(lines):
    """-> a chorus of four lines out of three drawn ones, the first line
    sung again as the last: the shapes its return can take are written from
    this one chorus so the control and the two defects are literally the same
    words, and the ONLY thing that separates them is a line's presence."""
    a, b, c = lines[:3]
    return [a, b, c, a]


def test_a_return_that_loses_or_gains_a_line_is_not_verbatim():
    """A truncated or extended chorus must not report as an exact return.

    `compare_returns` builds VERBATIM from THREE conditions -- no paired line
    differs, no line of the first is unmatched, no line of the return is --
    and only the first is exercised by a positive case. Drop the other two and
    a return that lost or gained a whole line still reports VERBATIM, because
    every line that survived to be PAIRED is word-for-word identical; the
    difference is the line that is on one side and not the other, which no
    pairwise comparison ever looks at.

    Then the ladder does the rest of the damage. VERBATIM is FIRST in
    `VARIATION_KINDS`, so it wins the `kind` precedence over TRUNCATED_RETURN
    and EXTENDED_RETURN, and those two stop being reportable at all -- three
    named kinds collapsed into one, which is doctrine 24 run backwards.

    ASSERT ON `kind`, NOT ON `qualities`. The qualities set is assembled by
    independent branches and TRUNCATED_RETURN stays in it either way. A check
    written against `qualities` alone passes the exact collapse it exists to
    catch, which is why every assertion below names `kind` and why the
    VERBATIM-is-absent-from-qualities check is written as its own line.
    """
    print("\n21. DOCTRINE 24 INVERTED — a return that LOSES or GAINS a line "
          "is not a VERBATIM return")
    from quality.grid import compare_returns

    # Ten lines that share no word, drawn once under this test's tag: the
    # chorus (three lines, the first sung again), the line added to it, and
    # the verse and the chorus line the blast-radius half below sings.
    drawn = _apart("test_a_return_that_loses_or_gains_a_line_is_not_verbatim",
                   10)
    CHORUS = _chorus(drawn)
    added_line = drawn[3]

    # THE CONTROL, FIRST AND ON THE SAME WORDS. A check that fires on
    # everything is not a check: the risk here is a rule too GENEROUS about
    # VERBATIM, and answering it with one too MEAN would trade one wrong
    # answer for another (test 17 makes the same move for HOOK_CONFINED).
    same = compare_returns(CHORUS, list(CHORUS))
    check("a genuinely verbatim return still reports VERBATIM",
          same.kind == "VERBATIM",
          f"kind={same.kind}, qualities={sorted(same.qualities)} — the same "
          f"four lines, unchanged")

    cut = compare_returns(CHORUS, CHORUS[:3])
    check("a chorus whose return DROPS its last line reports "
          "TRUNCATED_RETURN",
          cut.kind == "TRUNCATED_RETURN",
          f"kind={cut.kind}; all three surviving lines are identical, so "
          f"NO PAIRED LINE DIFFERS — the dropped line is the entire "
          f"difference and it is on neither side of any pair")
    check("...and VERBATIM is not even among its qualities",
          "VERBATIM" not in cut.qualities,
          f"qualities={sorted(cut.qualities)} — asserting the kind alone "
          f"would leave the qualities set free to claim both at once, and a "
          f"caller reading `qualities` is reading the same object")

    # INTERIOR, not just the tail: the LCS alignment is what finds this one,
    # and a rule keyed on "the return is a prefix of the first" would miss it.
    inner = compare_returns(CHORUS, [CHORUS[0], CHORUS[2], CHORUS[3]])
    check("a line dropped from the MIDDLE is truncation too",
          inner.kind == "TRUNCATED_RETURN"
          and inner.invariant_lines == (1, 3, 4),
          f"kind={inner.kind}, invariant={inner.invariant_lines} — lines 1, "
          f"3 and 4 of the first are matched and line 2 is unmatched")

    grew = compare_returns(CHORUS[:3], CHORUS)
    check("the same shape the other way round reports EXTENDED_RETURN",
          grew.kind == "EXTENDED_RETURN" and "VERBATIM" not in grew.qualities,
          f"kind={grew.kind}, qualities={sorted(grew.qualities)}")

    added = compare_returns(CHORUS, CHORUS + [added_line])
    check("...including the added bar on the last return, where every line "
          "of the first survives verbatim",
          added.kind == "EXTENDED_RETURN"
          and added.invariant_lines == (1, 2, 3, 4),
          f"kind={added.kind}, invariant={added.invariant_lines} — all four "
          f"original lines matched, one new line unmatched. This is the case "
          f"a paired-lines-only rule is most sure about and most wrong")

    # THE RECORD MUST NOT CONTRADICT ITSELF. `kind` and the distances are two
    # readings of one comparison, and a VERBATIM return with four word-edits
    # of distance is not a wrong answer plus a right one -- it is one object
    # saying two things. Written as an invariant over every shape above rather
    # than as a fourth fixture, so a NEW collapse is caught by the same line.
    every = [("verbatim", same), ("tail cut", cut), ("interior cut", inner),
             ("extended", grew), ("bar added", added)]
    bad = [(n, r.kind, r.line_distance, r.token_distance) for n, r in every
           if r.kind == "VERBATIM"
           and not (r.line_distance == 0 and r.token_distance == 0)]
    check("VERBATIM and a non-zero distance are never reported together",
          not bad,
          f"contradictory records: {bad}" if bad else
          "; ".join(f"{n}: {r.kind} line={r.line_distance} "
                    f"token={r.token_distance}" for n, r in every))

    # AND THE BLAST RADIUS, at the layer a writer actually reads. This is the
    # half `quality/test_song_function.py` could have caught and did not.
    _returns_with_same_words_is_not_charged_to_a_cut_verse(drawn[4:8], drawn[8])


def _returns_with_same_words_is_not_charged_to_a_cut_verse(verse, hold):
    """The collapse reaches `return_findings`, and it accuses the writer.

    `RETURNS_WITH_SAME_WORDS` gates on `kinds == {"VERBATIM"}` and on nothing
    else, so a verse whose second instance is the first minus a line is told
    "every verse returns with IDENTICAL words" -- a finding about a defect it
    does not have, instead of the truncation it does. (Stage 4 fix round,
    2026-11-18: the note now reads "every verse returns with the same
    words".)

    RETURN_LOCKED is the near miss that explains the silence. Its gate carries
    `all(r.tune_slot_preserved)` as well, and dropping a line always changes
    the slot profile, so a truncated CHORUS keeps reporting RETURN_SLOT_DRIFT
    and no report-level code moves. The report layer was catching the truncated
    chorus on the GRID -- a line count -- and never on the WORDS, which is why
    a suite watching finding codes on a chorus fixture saw nothing at all.
    """
    from quality.grid import (Line, Section, Song, SECTION_FUNCTIONS,
                              return_findings)

    # `verse` is four drawn lines and `hold` the one drawn line both choruses
    # sing (the caller draws them under its own tag).

    def song(second):
        s = Song(sections=[Section("v1", 4, function="verse"),
                           Section("c1", 4, function="chorus"),
                           Section("v2", 4, function="verse"),
                           Section("c2", 4, function="chorus")]).layout()
        s.lines = ([Line(t, bar=1) for t in verse]
                   + [Line(hold, bar=5)]
                   + [Line(t, bar=9) for t in second]
                   + [Line(hold, bar=13)])
        return s

    check("a verse is a 'new words' function, so identical words ARE a "
          "finding about it",
          SECTION_FUNCTIONS["verse"].returns_as == "new words"
          and SECTION_FUNCTIONS["chorus"].returns_as == "verbatim",
          f"verse -> {SECTION_FUNCTIONS['verse'].returns_as!r}, chorus -> "
          f"{SECTION_FUNCTIONS['chorus'].returns_as!r}")

    fs, _, rets = return_findings(song(verse), "verse")
    check("the positive case survives: two identical verses ARE charged "
          "RETURNS_WITH_SAME_WORDS",
          "RETURNS_WITH_SAME_WORDS" in {f.code for f in fs}
          and [r.kind for _, _, r in rets] == ["VERBATIM"],
          f"{sorted(f.code for f in fs)}")

    fs2, _, rets2 = return_findings(song(verse[:3]), "verse")
    codes = {f.code for f in fs2}
    check("a verse that comes back one line SHORT is not charged with "
          "returning with identical words",
          "RETURNS_WITH_SAME_WORDS" not in codes,
          f"kinds {[r.kind for _, _, r in rets2]}, findings {sorted(codes)} "
          f"— the gate is `kinds == {{'VERBATIM'}}` and nothing else, so a "
          f"kind collapsed to VERBATIM hands the writer a finding about a "
          f"defect this verse does not have")
    check("...and the truncation is what the return record actually says",
          [r.kind for _, _, r in rets2] == ["TRUNCATED_RETURN"],
          f"{[r.kind for _, _, r in rets2]}")


def test_a_part_is_compared_with_parts_of_its_own_label():
    """A LABELLED PART RETURNS ONLY AS ITSELF (2026-12-08, owner's ruling
    "Label parts differently"). A catalog shape built of an eight-line part
    and a four-line part, both sung as verses, labels each (`Section.part`);
    the section-return check asks "the same length, the same place, each
    time" of each label's own copies. Unlabelled sections, and two copies of
    one label, are read exactly as before: those are the two controls."""
    from quality.grid import Song, Section, return_findings

    def codes(*secs):
        found, refused, _rets = return_findings(
            Song(sections=list(secs)).layout(), "verse")
        return {f.code for f in found}, {r.code for r in refused}, found

    labelled, refused, _ = codes(Section("v1", 8, function="verse", part="octave"),
                                 Section("v2", 4, function="verse", part="quatrain"))
    check("an octave and a quatrain, both verses, are not one verse that "
          "came back at another length: no length or place note, and the "
          "question is refused as having no second copy of either",
          not labelled & {"RETURN_LENGTH_DRIFT", "RETURN_SLOT_DRIFT"}
          and "SINGLE_INSTANCE" in refused, f"{sorted(labelled)} {sorted(refused)}")
    bare, _, _ = codes(Section("v1", 8, function="verse"),
                       Section("v2", 4, function="verse"))
    check("CONTROL: the same two sections with no label are one verse at "
          "two lengths, as before",
          "RETURN_LENGTH_DRIFT" in bare, sorted(bare))
    same, _, found = codes(Section("v1", 8, function="verse", part="stanza"),
                           Section("v2", 4, function="verse", part="stanza"))
    check("CONTROL: two copies of ONE label at two sizes still draw the "
          "length note, and it names the label",
          "RETURN_LENGTH_DRIFT" in same
          and any(f.code == "RETURN_LENGTH_DRIFT" and "(stanza)" in f.message
                  for f in found), sorted(same))
    paired, _, found = codes(Section("v1", 8, function="verse", part="octave"),
                             Section("v2", 4, function="verse", part="quatrain"),
                             Section("v3", 6, function="verse", part="octave"),
                             Section("v4", 4, function="verse", part="quatrain"))
    check("each label is asked of its own copies: an octave that comes back "
          "at six bars is noted, and the quatrains, which agree, are not",
          [f.message for f in found if f.code == "RETURN_LENGTH_DRIFT"]
          == ["the verse (octave) is not the same length every time"],
          [f.message for f in found])


def test_a_dash_typed_as_hyphens_does_not_change_a_return():
    """Bug hunt F22 (2026-11-20): a declared verbatim return failed
    (RETURN_NOT_VERBATIM, "change either one") when one copy ended with an
    ASCII " --" and the other did not. The em dash and the ellipsis were
    already dropped by the normalisation, but a hyphen survived even where it
    joins no word, so " --" became a token of its own.

    Every line is drawn by seed from the whole dictionary, and each dash is
    placed by seed: trailing, leading, glued to a word's edge, or between two
    words. A hyphen INSIDE a word (two drawn words joined) still counts, and
    a changed word still breaks the return.

    The fold is reader scheme v2's, so the test runs under v2. Under v1 (the
    pre-batch record `quality/test_reader.py` holds frozen) the same dash
    stays in the text, and the test checks that too (2026-11-22)."""
    print("\nF22. a dash typed as hyphens is punctuation, not a word")
    import random
    from quality.grid import compare_returns, normalise_line
    import lyric_harness as LH
    ents = LH.Lexicon().entries
    words = sorted(w for w in ents if w.isalpha() and w.islower() and len(w) > 2)
    rng = random.Random(20261121)
    bad = []
    for _ in range(60):
        line = [rng.choice(words) for _ in range(rng.randint(3, 7))]
        dash = rng.choice(("-", "--", "---"))
        where = rng.choice(("end", "start", "glued_end", "glued_start",
                            "between"))
        copy = list(line)
        if where == "end":
            copy[-1] = copy[-1] + " " + dash
        elif where == "start":
            copy[0] = dash + " " + copy[0]
        elif where == "glued_end":
            copy[-1] = copy[-1] + dash
        elif where == "glued_start":
            copy[0] = dash + copy[0]
        else:
            k = rng.randint(1, len(copy) - 1)
            copy[k] = dash + " " + copy[k]
        a, b = " ".join(line).capitalize(), " ".join(copy).capitalize()
        k = rng.randint(0, len(line) - 2)
        joined = line[:k] + [line[k] + "-" + line[k + 1]] + line[k + 2:]
        other = list(line)
        other[-1] = rng.choice([w for w in words if w != line[-1]])
        with LH.reader_scheme_scope("v2"):
            if (normalise_line(a) != normalise_line(b)
                    or compare_returns([a], [b]).kind != "VERBATIM"):
                bad.append((where, a, b, compare_returns([a], [b]).kind))
            # The controls: a word joined by a hyphen, and a changed word.
            if compare_returns([a], [" ".join(joined)]).kind == "VERBATIM":
                bad.append(("joined", a, " ".join(joined)))
            if compare_returns([a], [" ".join(other) + " " + dash]).kind == \
                    "VERBATIM":
                bad.append(("changed", a, " ".join(other)))
        # Scheme v1 keeps the pre-batch text: the dash stays.
        if normalise_line(a, "v1") == normalise_line(b, "v1"):
            bad.append(("v1 moved", where, a, b))
    check("a dash typed as hyphens, at a line's edge, at a word's edge or "
          "between words, leaves a verbatim return VERBATIM under reader "
          "scheme v2; a hyphen inside a word and a changed word still count; "
          "under v1 the dash stays, as before (bug hunt F22)",
          not bad, f"wrong: {bad[:3]}")


def test_a_dash_between_two_words_with_no_space_is_a_dash_too():
    """The review of the bug hunt's fixes, 2026-11-23 (finding 22). The cases
    above put the dash at a line's edge, at one word's edge, or between two
    words with a space on one side. None joined two words with it and no
    space (two words with two hyphens between them), and the rule's own
    comment said a hyphen between two letters stays. That is true of ONE
    hyphen; two or more are a dash wherever they stand. The reading was
    already right, and nothing held it: a pattern
    that drops only the hyphens with a space or a line's edge beside them
    passes every case above and reads two words so joined as one word.

    Lines and positions are drawn by seed from the whole dictionary."""
    print("\nF22b. a dash typed as hyphens between two words, no space")
    import random
    from quality.grid import compare_returns, normalise_line
    import lyric_harness as LH
    ents = LH.Lexicon().entries
    words = sorted(w for w in ents if w.isalpha() and w.islower() and len(w) > 2)
    rng = random.Random(20261123)
    bad = []
    for _ in range(60):
        line = [rng.choice(words) for _ in range(rng.randint(3, 7))]
        k = rng.randint(0, len(line) - 2)
        dash = rng.choice(("--", "---"))
        plain = " ".join(line).capitalize()
        dashed = " ".join(line[:k] + [line[k] + dash + line[k + 1]]
                          + line[k + 2:]).capitalize()
        joined = " ".join(line[:k] + [line[k] + "-" + line[k + 1]]
                          + line[k + 2:]).capitalize()
        with LH.reader_scheme_scope("v2"):
            if (normalise_line(dashed) != normalise_line(plain)
                    or LH.line_tokens(dashed) != LH.line_tokens(plain)
                    or compare_returns([plain], [dashed]).kind != "VERBATIM"):
                bad.append(("dash", plain, dashed,
                            compare_returns([plain], [dashed]).kind))
            # The control: ONE hyphen between two letters joins a word.
            if (normalise_line(joined) == normalise_line(plain)
                    or compare_returns([plain], [joined]).kind == "VERBATIM"):
                bad.append(("joined", plain, joined))
        # Scheme v1 keeps the pre-batch text: the dash stays.
        if normalise_line(dashed, "v1") == normalise_line(plain, "v1"):
            bad.append(("v1 moved", plain, dashed))
    check("two or three hyphens between two words with no space are a dash "
          "under reader scheme v2 (the line reads, counts and returns as the "
          "plain line does); one hyphen there still joins a word; under v1 "
          "the dash stays (bug hunt F22)",
          not bad, f"wrong: {bad[:3]}")


def test_every_variation_kind_is_reportable():
    """A kind that can never be REPORTED is a check that cannot fail.

    `kind` is `next(k for k, _ in VARIATION_KINDS if k in q)`, so the ladder's
    ORDER decides which observation a reader is shown, and a kind whose every
    input also satisfies something above it is dead vocabulary: present in the
    tuple, glossed in the docstring, never once the answer. Doctrine 48 -- a
    principle that lives only in prose gets followed exactly as often as
    someone remembers it, and the entries of `VARIATION_KINDS` are a
    promise in prose until something asks each of them to be the answer.

    THIS IS THE AUDIT, RUN AS A TEST rather than reported once. It found
    nothing wrong with the shipped ladder: EVERY rung is reportable, so
    nothing was fixed. It fails under QG1 with EXACTLY the two kinds that
    mutation collapses -- TRUNCATED_RETURN and EXTENDED_RETURN -- and the
    other thirteen still reported, which is a sharper fingerprint than "a
    fixture changed answer".

    The fixtures are the evidence and are deliberately minimal: each one is
    the smallest pair that lands on its rung without satisfying a higher one.
    `rime_orthographic` is used for the one rung that needs a phonology
    because this test is about the LADDER and not about English sound -- it is
    a LABELLED proxy (doctrine 45), it says so in its own `declared_name`, and
    reading it as a claim about rhyme would be reading it wrong.
    """
    print("\n22. THE LADDER — every one of its kinds can be the "
          "REPORTED kind")
    from quality.grid import (VARIATION_KINDS, compare_returns,
                              rime_orthographic)

    # EVERY FIXTURE IS BUILT FROM DRAWN LINES (one tag for this test). Twenty
    # lines that share no word are drawn, so the only words two lines of a
    # fixture share are the ones the fixture hands them on purpose, and each
    # rung is the smallest pair that lands on it. A run (a head, a tail, a
    # lone word) is cut from the words of a drawn line.
    pool = _apart("test_every_variation_kind_is_reportable", 24, words="5-9",
                  whole=True)
    L = [" ".join(tokens(x)) for x in pool]       # lines as their words
    W = [tokens(x) for x in pool]                 # the same, as word lists
    chorus = _chorus(pool[0:3])
    head, tail = W[3][:2], W[4][-2:]              # a 2-word run each

    def mid(k):
        """-> the three-word middle drawn line `k` supplies."""
        return W[k][:3]

    def line(*parts):
        return " ".join(w for part in parts for w in part)

    # A pair of orthographic rimes the proxy reads apart, for the one rung
    # that needs a phonology: a line is taken only when its end word's rime
    # (the proxy's own reading) differs from the other line's of its pair.
    rimes = [(k, rime_orthographic(W[k][-1])) for k in range(10, 24)]
    first_two = rimes[0], next(r for r in rimes[1:] if r[1] != rimes[0][1])
    rest = [r for r in rimes if r[0] not in {first_two[0][0], first_two[1][0]}]
    again_two = rest[0], next(r for r in rest[1:] if r[1] != rest[0][1])
    rhymed = ([L[first_two[0][0]], L[first_two[1][0]]],
              [L[again_two[0][0]], L[again_two[1][0]]])

    fixtures = {
        "STUB": ([L[5], L[6]], [L[5] + ", &c."], {}),
        "VERBATIM": (chorus, list(chorus), {}),
        "TRUNCATED_RETURN": (chorus, chorus[:3], {}),
        "EXTENDED_RETURN": (chorus[:3], chorus, {}),
        # two lines, each changed by ONE word, the same word put in each
        "LEXICAL_VARIATION": (
            [L[5], L[6]],
            [line(W[5][:1], W[7][:1], W[5][2:]),
             line(W[6][:1], W[7][:1], W[6][2:])], {}),
        "FRAME_PRESERVED": ([L[8], L[9], L[8]], [L[8], L[10], L[8]], {}),
        "HEAD_AND_TAIL_PRESERVED": (
            [line(head, mid(11), tail), line(head, mid(12), tail)],
            [line(head, mid(13), tail), line(head, mid(14), tail)], {}),
        "TAIL_PRESERVED": (
            [line(mid(11), tail), line(mid(12), tail)],
            [line(mid(13), tail), line(mid(14), tail)], {}),
        "HEAD_PRESERVED": (
            [line(head, mid(11)), line(head, mid(12))],
            [line(head, mid(13)), line(head, mid(14))], {}),
        "RHYME_PRESERVING_REWRITE": (*rhymed, {"rhyme_key": rime_orthographic}),
        "PARTIAL_RETURN": ([L[15], L[16], L[17]], [L[15], L[18], L[19]], {}),
        # the first line keeps ONE word of its opening, the rest shares none
        "ANAPHORIC_RETURN": (
            [line(W[15][:1], mid(16)), L[17]],
            [line(W[15][:1], mid(18)), L[19]], {}),
        # the last line keeps ONE closing word, the rest shares none
        "EPIPHORIC_RETURN": (
            [L[15], line(mid(16), W[17][-1:])],
            [L[18], line(mid(19), W[17][-1:])], {}),
        # the same words said again, each line reversed
        "RESTATEMENT": (
            [L[20], L[21]],
            [line(W[20][::-1]), line(W[21][::-1])], {}),
        "REWRITTEN_RETURN": ([L[20], L[21]], [L[22], L[23]], {}),
        # THE ONLY RUNG REACHED BY A DECLARATION RATHER THAN BY TEXT
        # (`MISSING.md` M-26). Its fixture is a VERBATIM pair: what makes it
        # this kind is `varies_off_text`, so the fixture is identical to
        # VERBATIM's above and the DECLARATION is the whole difference —
        # which is exactly the property §33 exists to pin.
        "TEXT_VERBATIM_CHANNEL_UNREAD": (
            [L[22], L[23]], [L[22], L[23]],
            {"decl": VariationDeclaration(
                varies_off_text="the melodic line (Carnatic sangati)")}),
    }

    ladder = [k for k, _ in VARIATION_KINDS]
    check("every kind in VARIATION_KINDS has a fixture, and every fixture "
          "names a kind",
          sorted(fixtures) == sorted(ladder),
          f"ladder {ladder}\n          fixtures "
          f"{sorted(fixtures)} — half a set equality is not a set equality "
          f"(test 16 learned this the hard way), so a kind added to the "
          f"vocabulary without a fixture fails HERE rather than going "
          f"unreachable in silence")

    unreportable = []
    for kind in ladder:
        first, again, kw = fixtures[kind]
        got = compare_returns(first, again, **kw)
        if got.kind != kind:
            unreportable.append((kind, got.kind, sorted(got.qualities)))
    check("EVERY rung is reachable as the reported kind — no rung of the "
          "ladder is shadowed by the one above it",
          not unreportable,
          "\n          ".join(f"{k} is UNREPORTABLE: its own fixture came "
                              f"back {g}, qualities {q}"
                              for k, g, q in unreportable)
          if unreportable else
          f"{len(ladder)} kinds, {len(ladder)} reported: {ladder}")


# ---------------------------------------------------------------------------
# THE CORPUS READER'S APPARATUS RULE — `read_marked_songs`, and the one
# definition it now calls instead of half-spelling its own
# ---------------------------------------------------------------------------


def test_read_marked_songs_drops_apparatus_by_the_one_rule():
    """`read_marked_songs` scored a stage direction as a lyric, and the reason
    was a bracket with no closing `]`.

    THE THREE STRUCTURAL TESTS AND THE ONE CONTENT TEST, and the whole defect
    is that the fourth was missing. `--- TITLE:` opens a song; `#`/`--- `
    skips a header or source note; `_MARK_RE = ^\\[([^\\]]*)\\]` opens a block.
    All three are about STRUCTURE and their ORDER is load-bearing --
    `[VERSE 1]` IS apparatus by `lyric_harness.is_apparatus_line` and is
    nonetheless the thing that opens a block, so the mark test has to be asked
    first or the reader stops reading blocks at all. The append branch had no
    test whatever, so anything that reached it was a line of the song:

      * `[Exeunt.` has no `]`, so `_MARK_RE` does not match, so it fell
        through and was scored as sung text. Same for `[Drinks.`, `[Rises.`,
        `[Music:` and `[_Exeunt omnes._`.
      * the `#` and `--- ` tests above read the RAW line, so an indented one
        reached the append branch too.
      * and `--- ` is not the centre's rule: a four-hyphen epigraph line is
        apparatus everywhere else in this repo (the same four-hyphen epigraph
        that moved `quality/readability.py`'s denominator by 4).

    THE FIXTURE IS THE FOUR CASES AND THEIR CONTROLS, and the controls are the
    half that matters: a mark must still OPEN a block, a mark's trailing text
    must still be an ANNOTATION, and an ordinary line beginning with a word
    must be untouched. A test that only proved lines get dropped would pass on
    a reader that dropped everything.
    """
    print("\n23. `read_marked_songs` — the apparatus rule is the CENTRE's, "
          "and the mark test still runs first")
    import tempfile
    from lyric_harness import is_apparatus_line
    from quality.grid import read_marked_songs

    # The title, the annotation, the epigraph and the three sung lines are
    # drawn (one tag); the marks, comments and stage directions are the
    # apparatus the rule is about.
    title, note, epigraph, first, second, third = _drawn(
        "test_read_marked_songs_drops_apparatus_by_the_one_rule", 6)
    text = "\n".join([
        "# a header comment, dropped before any song opens",
        f"--- TITLE: {title}",
        "--- Source: nowhere, constructed",
        f"[VERSE 1] ({note})",
        first,
        "[Exeunt.",
        "  # an indented comment, which the raw-line test never saw",
        "  --- an indented source note, likewise",
        f"----“{epigraph}",
        second,
        "[CHORUS]",
        "[Drinks.",
        "[VERSE 2]",
        third,
        "",
    ])
    d = tempfile.mkdtemp(prefix="grid_apparatus_")
    p = os.path.join(d, "eng_fixture.txt")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)

    songs = read_marked_songs(p, language="eng")
    check("one song, opened by `--- TITLE:` and titled from it",
          len(songs) == 1 and songs[0].title == title,
          f"{[s.title for s in songs]}")
    blocks = songs[0].blocks
    check("three blocks, and the marks still OPEN them — the apparatus rule "
          "is asked AFTER `_MARK_RE`, never before it",
          [b.mark for b in blocks] == ["VERSE 1", "CHORUS", "VERSE 2"],
          f"{[b.mark for b in blocks]} — every one of these is apparatus by "
          f"`is_apparatus_line`, so a reader that dropped apparatus first "
          f"would report NO blocks at all")
    check("the mark's trailing text is still an ANNOTATION and not a fifth "
          "line", blocks[0].annotation == f"({note})",
          repr(blocks[0].annotation))
    check("VERSE 1 keeps its two sung lines and drops the four apparatus "
          "lines between them",
          blocks[0].lines == [first, second],
          f"{blocks[0].lines} — dropped `[Exeunt.` (a `[` with no `]`, which "
          f"`_MARK_RE` cannot match), an indented `#`, an indented `---`, "
          f"and a four-hyphen epigraph that `--- ` never matched")
    check("VERSE 2 keeps its one line", blocks[2].lines == [third],
          f"{blocks[2].lines}")

    survivors = [l for b in blocks for l in b.lines if is_apparatus_line(l)]
    check("NO line of any block is apparatus by the one definition — stated "
          "as the invariant rather than as four cases, because the four cases "
          "are what a second spelling of the rule always passes",
          not survivors, f"survivors: {survivors}")

    # THE EMPTIED BLOCK, AND WHAT READS IT. `[CHORUS]` here is followed by
    # `[Drinks.` and nothing else, which is exactly Gay's shape in
    # `eng_hall_john_gay.txt` and 13 more like it corpus-wide. The block is
    # now EMPTY, and that is the correct reading -- a chorus whose whole
    # printed content is a stage direction has no words -- so what has to be
    # shown is that nothing downstream indexes it. Every reader of
    # `Block.lines` in this repo passes the list to `compare_returns`
    # (`quality/test_song_function.py`, two sites); grep found no third.
    check("the emptied block is EMPTY, not absent — the mark is still read, "
          "so the song still has a chorus with no words in it",
          blocks[1].mark == "CHORUS" and blocks[1].lines == [],
          f"{blocks[1].mark}: {blocks[1].lines}")

    from quality.grid import compare_returns, rime_orthographic
    empties = {
        "both sides empty": ([], []),
        "empty return of a real block": ([first, second], []),
        "real return of an empty block": ([], [first, second]),
    }
    landed = {}
    for name, (a, b) in empties.items():
        landed[name] = (compare_returns(a, b).kind,
                        compare_returns(a, b,
                                        rhyme_key=rime_orthographic).kind)
    check("`compare_returns` answers on an empty block from either side, "
          "with and without a phonology — no unguarded index, no exception",
          landed["both sides empty"] == ("VERBATIM", "VERBATIM")
          and landed["empty return of a real block"][0] == "TRUNCATED_RETURN"
          and landed["real return of an empty block"][0] == "EXTENDED_RETURN",
          "; ".join(f"{k} -> {v[0]}/{v[1]}" for k, v in landed.items())
          + " — TRUNCATED and EXTENDED are the honest answers: a return that "
            "prints no lines against one that prints four HAS lost four")


# ---------------------------------------------------------------------------
# THE CROSS-FUNCTION REPRISE — the primitive existed and nothing called it
# this way (CLAUDE.md known gap 7, the half that was still open)
#
# `compare_returns` takes two LINE LISTS. `return_findings` only ever fed it
# `song.instances_of(fn)` — two returns of ONE declared function — so "does
# the outro come back to the intro" was unaskable while the machinery that
# answers it sat in the same file, fully tested, on the wrong pair.
#
# THE DESIGN IS THE ASKED SET, not the comparison. Every ordered pair is 420
# questions on a 21-function vocabulary and is measurably wrong: section 10 of
# `quality/test_song_function.py` runs the rule over `corpus/song/` and finds
# 51 of 889 cross-function block pairs sharing a whole line, none of them a
# reprise. So the set is `FormConvention.reprises`, DECLARED beside the other
# expectations a genre may override, and the tests below are about that field
# as much as about the check.
# ---------------------------------------------------------------------------

def _reprise_fixture(tag):
    """-> the drawn sections of the reprise test, every line out of one draw
    under `tag` and sharing no word with another unless said.

      * `intro`: an intro whose material returns (`SECTION_FUNCTIONS["intro"]`'s
        own gloss says it may, and it is the only entry that says so); two
        lines, the second of six words or more.
      * `reprise`: the outro the gap register named: the intro, plus a close.
        Built from `intro` itself rather than redrawn, so the positive case
        cannot drift away from the thing it is a positive case OF.
      * `fresh`: THE CONTROL. Same line count, and the same closing line as
        the reprise above, and not one line of the intro in it.
      * `echo`: THE FALSE POSITIVE, which is the risk this check actually
        runs. The intro's opening words and the same content words in a
        different order, heavy token overlap: a writer's voice, not a
        reprise. The first line is the intro's with one word put in, the
        second keeps the intro's first two words and says the rest the other
        way round. It lands on a NAMED variation kind (HEAD_PRESERVED), which
        is exactly why the threshold cannot be "the kind is one of these": no
        whole line survives, and a reader asked to check "the outro reprises
        the intro" by eye would find nothing to point at.
      * `verse`, `chorus`: two lines each.
    """
    lines = _apart(tag, 12, words="6-9", whole=True)
    W = [tokens(x) for x in lines]
    close = lines[2]
    intro = [lines[0], lines[1]]
    echo_first = " ".join(W[0][:2] + W[3][:1] + W[0][2:])
    echo_second = " ".join(W[1][:2] + W[1][2:][::-1])
    return {"intro": intro, "close": close,
            "reprise": intro + [close],
            "fresh": [lines[4], lines[5], close],
            "echo": [echo_first, echo_second, close],
            "verse": [lines[6], lines[7]],
            "chorus": [lines[8], lines[9]],
            "title": lines[10]}


def _reprise_song(fx, outro, intro=None, chorus=None, outro_first=False):
    """intro / verse / chorus / outro, laid end to end, one bar per line.

    `outro_first` swaps the two single-use sections' POSITIONS and nothing
    else — the ordered-pair rule has to be tested on a song where the only
    thing wrong is the order.
    """
    intro = fx["intro"] if intro is None else intro
    chorus = list(fx["chorus"] if chorus is None else chorus)
    blocks = [("i", "intro", list(intro)), ("v", "verse", list(fx["verse"])),
              ("c", "chorus", chorus), ("o", "outro", list(outro))]
    if outro_first:
        blocks = [blocks[3], blocks[1], blocks[2], blocks[0]]
    # `layout()` assigns the start bars, so the LINES are placed from the
    # sections afterwards rather than from a second counter that would have
    # to agree with it. A section with no lines still occupies a bar — an
    # instrumental outro is a span of the song.
    s = Song(sections=[Section(n, max(len(t), 1), function=f)
                       for n, f, t in blocks],
             title=fx["title"]).layout()
    s.lines = [Line(t, bar=sec.start_bar + j, duration=F(4))
               for sec, (_, _, texts) in zip(s.sections, blocks)
               for j, t in enumerate(texts)]
    return s


def _codes(fs):
    return sorted({x.code for x in fs})


def test_a_reprise_is_a_relation_between_two_DIFFERENT_functions():
    """Known gap 7's open half: the primitive exists, nothing calls it across
    two functions.

    Four things are under test and only the first is the comparison:
    that `compare_returns` was ALWAYS call-compatible with a cross-function
    pair; that the pair asked is a DECLARED coordinate rather than a list
    baked into the check; that a song sharing a language across two sections
    stays quiet; and that a song with only one side of a pair is not ASKED at
    all rather than refused on every run.
    """
    print("\n24. THE CROSS-FUNCTION REPRISE — does the outro come back to "
          "the intro?")
    import inspect as _inspect
    from quality.grid import (FormConvention, POPULAR_SONG, SECTION_FUNCTIONS,
                              compare_returns, reprise_findings,
                              song_function_report)

    fx = _reprise_fixture(
        "test_a_reprise_is_a_relation_between_two_DIFFERENT_functions")
    INTRO, OUTRO_REPRISE = fx["intro"], fx["reprise"]
    OUTRO_FRESH, OUTRO_ECHO = fx["fresh"], fx["echo"]
    VERSE, CHORUS_LINES = fx["verse"], fx["chorus"]

    # -- 1. the gap's own claim, verified rather than repeated --------------
    params = list(_inspect.signature(compare_returns).parameters)
    check("`compare_returns` takes two LINE LISTS and nothing that names a "
          "section, a function, or an instance index — it was call-compatible "
          "with a cross-function pair from the day it was written",
          params[:2] == ["first", "again"]
          and not ({"section", "function", "instance"} & set(params)),
          f"signature: {params}")
    cross = compare_returns(INTRO, OUTRO_REPRISE)
    check("...and handed one intro and one outro it answers on the same "
          "ladder, with no special case",
          cross.kind == "EXTENDED_RETURN"
          and cross.invariant_lines == (1, 2),
          f"kind={cross.kind}, invariant={list(cross.invariant_lines)} — "
          f"'outro-extends-intro' is EXTENDED_RETURN in the ladder's own "
          f"vocabulary. The primitive was never the missing piece")

    # -- 2. the positive case ----------------------------------------------
    f, r, reps = reprise_findings(_reprise_song(fx, OUTRO_REPRISE))
    check("an outro built on the intro's lines IS found",
          _codes(f) == ["CROSS_FUNCTION_REPRISE"] and not r,
          f"findings {_codes(f)}, refusals {_codes(r)}")
    ev = f[0].evidence if f else ""
    check("and the finding names the KIND, the LINES and the THRESHOLD — not "
          "a boolean",
          "EXTENDED_RETURN" in ev and "[1, 2]" in ev
          and "reprise_min_lines=1" in ev,
          ev[:150])

    # -- 3. the negative case, on the same words ---------------------------
    f2, r2, _ = reprise_findings(_reprise_song(fx, OUTRO_FRESH))
    check("a DIFFERENT outro of the same length comes back clean — no "
          "finding, and no refusal either: this was asked and answered",
          not f2 and not r2,
          f"findings {_codes(f2)}, refusals {_codes(r2)}")

    # -- 4. THE FALSE POSITIVE, which is the real risk ---------------------
    echo = _reprise_song(fx, OUTRO_ECHO)
    f3, r3, reps3 = reprise_findings(echo)
    # NOT `reps3[0]` — a mutant that stops the comparison happening must
    # report a FAILING CHECK, not raise an IndexError out of the assertion
    # written to catch it (a crashed test says the suite is broken; this one
    # has to say which claim is false).
    seen = [(x.kind, len(x.invariant_lines)) for _, _, x in reps3]
    check("two sections that share a LANGUAGE and no whole line stay quiet",
          not f3 and not r3 and seen == [("HEAD_PRESERVED", 0)],
          f"the comparison happened and landed on {seen} — a NAMED variation "
          f"kind with no invariant line. A threshold written as 'the kind is "
          f"one of these six' would report a reprise here; keyed on "
          f"`Return.invariant_lines` it does not")
    check("...and the quiet is not the check being broken: the same song "
          "reports the reprise as soon as ONE line is held",
          _codes(reprise_findings(
              _reprise_song(fx, [INTRO[0]] + OUTRO_ECHO[1:]))[0])
          == ["CROSS_FUNCTION_REPRISE"],
          "one line of OUTRO_ECHO restored to the intro's wording, nothing "
          "else touched")
    # AND THE THRESHOLD IS WHAT IS DOING IT, shown by declaring it away rather
    # than by argument. `reprise_min_lines=0` is a legal declaration -- "every
    # comparison counts" -- and it is the shape of the rule this design
    # REJECTED: any two sections that landed on a named kind. On this fixture
    # that rule reports a reprise between an intro and an outro sharing no
    # whole line, which is the false positive, made visible.
    check("declaring the threshold to 0 makes the SAME song report a reprise "
          "— so the quiet above is the threshold and not the fixture",
          _codes(reprise_findings(
              echo, convention=FormConvention(reprise_min_lines=0))[0])
          == ["CROSS_FUNCTION_REPRISE"],
          "doctrine 94: a positive-case suite cannot find a rule that is too "
          "GENEROUS, so the generous rule is run here on purpose")

    # -- 5. the asked set is a COORDINATE, not a list in the check ---------
    # The task the design answers: a verse does not reprise a chorus, it
    # shares a language with it. Here the verse and the chorus DO share a
    # whole line — the strongest possible case — and the default says nothing,
    # because the pair is not in `reprises`.
    shared = _reprise_song(fx, OUTRO_FRESH,
                           chorus=[VERSE[0]] + CHORUS_LINES[1:])
    rep = song_function_report(shared)
    check("a verse and a chorus sharing a WHOLE LINE report no reprise under "
          "the default convention — the pair is not asked",
          "CROSS_FUNCTION_REPRISE" not in {x.code for x in rep["findings"]}
          and ("chorus", "verse") not in rep["reprises"],
          f"pairs asked: {sorted(rep['reprises'])}; findings "
          f"{_codes(rep['findings'])}")
    declared = FormConvention(reprises=(("chorus", "verse"),))
    rep2 = song_function_report(shared, convention=declared)
    check("...and the SAME song answers it when a convention declares the "
          "pair — which is what makes this a coordinate and not a hard-coded "
          "list",
          "CROSS_FUNCTION_REPRISE" in {x.code for x in rep2["findings"]}
          and ("chorus", "verse") in rep2["reprises"],
          f"pairs asked: {sorted(rep2['reprises'])}; findings "
          f"{_codes(rep2['findings'])} — doctrine 45: the expectation in "
          f"force is declared by whoever is asking, and POPULAR_SONG is one "
          f"answer rather than the only one")

    # -- 6. the ORDER in the ordered pair ----------------------------------
    f4, r4, _ = reprise_findings(_reprise_song(fx, OUTRO_REPRISE,
                                               outro_first=True))
    check("an outro that comes BEFORE the intro is refused, not reported — "
          "the pair is ordered and the bars are what enforce it",
          not f4 and _codes(r4) == ["REPRISE_IS_NOT_LATER"],
          f"findings {_codes(f4)}, refusals {_codes(r4)}. The two sections "
          f"share both lines; what they do not share is an order in which "
          f"one can come back to the other")

    # -- 7. a side with no words -------------------------------------------
    silent = _reprise_song(fx, [])
    f5, r5, _ = reprise_findings(silent)
    check("an instrumental outro REFUSES rather than reporting a reprise — "
          "`compare_returns` reads two empty line lists as VERBATIM and that "
          "is correct arithmetic and a false reprise here",
          not f5 and _codes(r5) == ["REPRISE_SIDE_HAS_NO_WORDS"],
          f"findings {_codes(f5)}, refusals {_codes(r5)} (doctrine 28: "
          f"'no words' and 'no reprise' are two answers)")

    # -- 8. THE COST ON A SONG THAT HAS ONE SIDE OF THE PAIR ---------------
    # The gate is BOTH SIDES PRESENT. Called directly, a missing side
    # refuses; asked through the report, it is not asked at all — otherwise
    # every song with an outro and no intro pays a refusal for not having a
    # section, and the three counts start reporting well-formed songs as
    # partly refused (the same move `SINGLE_USE_RECURRED`'s count>1 gate
    # makes).
    _, r6, _ = reprise_findings(Song(sections=[
        # DRAWN 2026-12-10 (typed words, round 3): ~~Line("x", bar=1)~~.
        Section("o", 2, function="outro")], lines=[Line(_one(
            "test_a_reprise_is_a_relation_between_two_DIFFERENT_functions/"
            "one side"), bar=1)]))
    check("called DIRECTLY with one side missing, it refuses",
          _codes(r6) == ["REPRISE_SIDE_UNDECLARED"], _codes(r6))
    moon, hooks = song_from_blueprint(FUNCTION_SONG)
    real = song_function_report(moon, hooks=hooks)
    check("asked through the report on the well-formed fixture — verse, "
          "chorus, bridge and no intro, outro or reprise — NOTHING is asked "
          "and nothing is refused",
          not real["reprises"]
          and [f.code for f in real["findings"]]
          == ["RETURN_LOCKED", "HOOK_CONFINED", "TITLE_NOT_IN_HOOK"]
          and (real["asked"], real["answered"], real["refused"]) == (7, 6, 1),
          f"pairs asked: {sorted(real['reprises'])}; asked {real['asked']} "
          f"answered {real['answered']} refused {real['refused']} — the same "
          f"three counts section 19 pins, unchanged by this layer")

    # -- 9. the declared set itself ----------------------------------------
    # Pinned in BOTH directions, because half a set check is how `reprise`
    # got past `single_use` for the life of the module (section 16).
    bad = [p for p in POPULAR_SONG.reprises
           if len(p) != 2 or p[0] == p[1]
           or not set(p) <= set(SECTION_FUNCTIONS)]
    check("every declared pair names two DIFFERENT functions and both are in "
          "the vocabulary", not bad,
          f"malformed: {bad}" if bad else
          f"{list(POPULAR_SONG.reprises)} — a pair naming one function twice "
          f"is `return_findings`' question, already asked and answered there")
    check("the threshold is a DECLARED coordinate carrying a number, not an "
          "`if` inside the check (doctrine 58)",
          POPULAR_SONG.reprise_min_lines == 1
          and "reprise_min_lines" in FormConvention.__dataclass_fields__,
          f"reprise_min_lines={POPULAR_SONG.reprise_min_lines}")
    check("and raising it silences the positive case, which is what makes it "
          "a threshold rather than a decoration",
          not reprise_findings(
              _reprise_song(fx, OUTRO_REPRISE),
              convention=FormConvention(reprise_min_lines=3))[0],
          "the intro holds 2 lines; asked for 3, the same song answers no")


def test_a_returns_own_refusals_reach_the_report():
    """`compare_returns` builds a `Return` carrying `.refusals`, and both
    callers read `.kind` off it and dropped the rest.

    STUB_RETURN, NO_RHYME_KEY and END_WORD_UNREADABLE were computed on every
    comparison and reachable only by calling `describe()` on the object by
    hand. No grading path does that, so the refusal list doctrine 79's triple
    is counted from was short by every refusal the comparison itself made.
    """
    print("\n25. a Return's OWN refusals reach the report — three codes that "
          "no grading path could see")
    from quality.grid import (compare_returns, rime_cmudict, return_findings,
                              song_from_blueprint, song_function_report)
    import lyric_harness as LH

    secs = [("verse1", "verse"), ("chorus1", "chorus"),
            ("verse2", "verse"), ("chorus2", "chorus")]
    bp = {"sections": [{"name": n, "bars": 4, "start_bar": 1 + 4 * i,
                        "meter": {"beats": 4, "unit": 4}, "function": fn}
                       for i, (n, fn) in enumerate(secs)],
          "lines": [{"text": "", "bar": 1 + b, "beat": 1, "duration": 4,
                     "section": secs[b // 4][0]} for b in range(16)]}
    # The chorus ends on a word CMUdict cannot read. This is the LIVE case:
    # `Reviser._function_findings` always passes a real rhyme_key, so
    # NO_RHYME_KEY cannot fire through the loop — END_WORD_UNREADABLE can.
    # Twelve lines are drawn (every word of them readable); the chorus's
    # first and last lines end on a word no dictionary reads, drawn by seed.
    drawn = CL.lines(12, "test_a_returns_own_refusals_reach_the_report",
                     CL.filter_from(words="4-8", letters=True,
                                    is_readable=True))
    unread = CL.nonword("test_a_returns_own_refusals_reach_the_report")
    ch = [" ".join(drawn[0].split()[:-1] + [unread]), drawn[1], drawn[2],
          " ".join(drawn[3].split()[:-1] + [unread])]
    lines = (drawn[4:8] + ch + drawn[8:12] + ch)
    song, _h = song_from_blueprint(bp)
    for l, t in zip(song.lines, lines):
        l.text = t
    key = rime_cmudict(LH.Lexicon())

    _f, refs, rets = return_findings(song, "chorus", rhyme_key=key)
    carried = sum(len(r.refusals) for _a, _b, r in rets)
    check("the Return objects carry refusals at all — the thing that was "
          "being computed and thrown away",
          carried > 0, f"{carried} across {len(rets)} comparison(s)")
    check("END_WORD_UNREADABLE now reaches the returned refusal list",
          "END_WORD_UNREADABLE" in [r.code for r in refs],
          [r.code for r in refs])
    check("and it says on how many comparisons it was refused, so the dedupe "
          "hides nothing",
          any("return comparison(s)" in r.evidence for r in refs))

    rep = song_function_report(song, hooks=(), rhyme_key=key)
    check("it survives into `song_function_report`'s refusal list",
          "END_WORD_UNREADABLE" in [r.code for r in rep["refusals"]])
    check("doctrine 79's triple still holds with the new records in it — no "
          "negative count, and the parts do not exceed what was asked",
          rep["answered"] >= 0 and rep["refused"] >= 0
          and rep["answered"] + rep["refused"] <= rep["asked"],
          f"asked {rep['asked']} answered {rep['answered']} "
          f"refused {rep['refused']} records {rep['refusal_records']}")

    # PROVENANCE: empty the Returns' refusals and the code vanishes.
    real = compare_returns
    import quality.grid as _G
    try:
        def _bare(first, again, **kw):
            r = real(first, again, **kw)
            object.__setattr__(r, "refusals", ())
            return r
        _G.compare_returns = _bare
        rev = song_function_report(song, hooks=(), rhyme_key=key)
    finally:
        _G.compare_returns = real
    check("REVERTED, the same song reports it nowhere — so it comes from the "
          "Return and not from a second path that already had it",
          "END_WORD_UNREADABLE" not in [r.code for r in rev["refusals"]],
          f"records reverted {rev['refusal_records']} -> "
          f"head {rep['refusal_records']}")

    # A refusal is not a finding: this may not fail anything.
    check("nothing was promoted to a FINDING by the collection — a refusal "
          "stays a refusal (doctrine 79/20)",
          len(rep["findings"]) == len(rev["findings"]),
          f"{len(rev['findings'])} -> {len(rep['findings'])}")


def test_two_sections_may_share_a_name():
    """§26. `song_from_blueprint` had `{s.name: s for s in secs}` too.

    `Song.lines_in` has refused to key on a name since the demo caught it --
    "Repeated section names are normal and are exactly why this cannot key on
    the name" -- and this reader was still doing exactly that one screen above
    the `Line` it builds, silently dropping the FIRST of two sections called
    `chorus`.

    LATENT HERE, AND SAID SO RATHER THAN OVERSOLD. The only field read off the
    resolved owner is `s.name`, which is the same string for both instances,
    so no output of this function moved and no assertion in this file could
    have caught it. `quality/fit.py` held the identical dict and read
    `cycle`/`start_bar`/`bars` off it, where it was NOT latent: it measured
    the first chorus's lines 56 pulses before their own downbeat, and
    `fit.overlap_findings` -- bucketing on the same name -- then reported
    every chorus line as intersecting its own return. A defect invisible only
    because of what the caller happens to read is one field away from being
    visible, which is why it is fixed and pinned here rather than left.
    """
    print("\n26. a repeated section name is a SONG FORM — the reader owns "
          "lines by the section INSTANCE, not by what it is called")
    M = {"beats": 4, "unit": 4, "groups": [2, 2]}

    def sec(n, bars, start, fn):
        return {"name": n, "bars": bars, "start_bar": start,
                "meter": dict(M), "function": fn}
    # the title, one line for each of the fourteen bars, and four lines for
    # the ambiguous song below, all drawn under one tag
    title, *sung = _drawn("test_two_sections_may_share_a_name", 19)
    amb_texts = sung[14:]
    sung = iter(sung[:14])
    obj = {"title": title,
           "sections": [sec("verse1", 8, 1, "verse"),
                        sec("chorus", 8, 9, "chorus"),
                        sec("bridge", 6, 17, "bridge"),
                        sec("chorus", 8, 23, "chorus")],
           "lines": [{"text": next(sung), "bar": b, "beat": 1,
                      "duration": 8, "section": s}
                     for b, s in [(1, "verse1"), (3, "verse1"), (5, "verse1"),
                                  (7, "verse1"),
                                  (9, "chorus"), (11, "chorus"),
                                  (13, "chorus"), (15, "chorus"),
                                  (17, "bridge"), (19, "bridge"),
                                  (23, "chorus"), (25, "chorus"),
                                  (27, "chorus"), (29, "chorus")]]}
    song, _h = song_from_blueprint(obj)
    check("the reader keeps FOUR sections — two of them called `chorus`",
          [s.name for s in song.sections]
          == ["verse1", "chorus", "bridge", "chorus"])
    check("each chorus instance owns its own four lines, by bar range",
          [len(song.lines_in(s)) for s in song.sections] == [4, 4, 2, 4],
          f"{[len(song.lines_in(s)) for s in song.sections]}")
    check("`instances_of` finds BOTH — the function is the key that may "
          "repeat, and it is keyed on the DECLARED function, never the name",
          [s.start_bar for s in song.instances_of("chorus")] == [9, 23])
    check("`lines_in` still refuses the repeated NAME as a string, which is "
          "the precedent the rest of this fix is written from",
          _raises(lambda: song.lines_in("chorus")))
    check("the two instances occupy the same TUNE SLOT — the measurement a "
          "collapsed pair could not have been asked for",
          song.slot_profile(song.sections[1])
          == song.slot_profile(song.sections[3]))

    # THE RESOLUTION RULE, pinned where it IS observable. A name used once
    # still outranks the bar range (doctrine 1: a declaration is not silently
    # outranked). A name used twice names a SET, so the bar says which member;
    # `by_name` answered "the last one" there, and answered it in silence.
    amb = {"sections": [sec("a", 4, 1, "verse"), sec("c", 4, 5, "chorus"),
                        sec("c", 4, 9, "chorus")],
           # declared into a but sitting in c; into c in the first c; into c
           # in the second c; into c but sitting in neither
           "lines": [{"text": amb_texts[0], "bar": 6,
                      "beat": 1, "duration": 4, "section": "a"},
                     {"text": amb_texts[1], "bar": 6,
                      "beat": 1, "duration": 4, "section": "c"},
                     {"text": amb_texts[2], "bar": 10,
                      "beat": 1, "duration": 4, "section": "c"},
                     {"text": amb_texts[3], "bar": 2,
                      "beat": 1, "duration": 4, "section": "c"}]}
    check("a repeated name with no matching bar refuses before reassignment",
          _raises(lambda: song_from_blueprint(amb)))
    amb["lines"] = amb["lines"][:3]
    asong, _h2 = song_from_blueprint(amb)
    check("a UNIQUE declared name outranks the bar range, unchanged",
          asong.lines[0].section == "a")
    check("a REPEATED name is resolved by the bar, to each instance in turn",
          [len(asong.lines_in(s)) for s in asong.sections] == [0, 2, 1],
          f"{[len(asong.lines_in(s)) for s in asong.sections]}")
    # BOTH READERS OR NEITHER. `quality/fit.py` reads the same blueprint
    # independently, and the repo's own rule is that the two must agree or the
    # `grid` verb and the `song` verb answer differently about one file.
    from quality import fit as FT
    _s, places = FT.from_blueprint(obj)
    check("`quality.fit.from_blueprint` resolves it identically — one file, "
          "one answer, whichever reader is asked",
          [p.section_start_bar for p in places]
          == [song.section_at(l.bar) and
              [s for s in song.sections
               if s.start_bar <= l.bar <= s.end_bar][0].start_bar
              for l in song.lines])
    check("...and no line sits before its own section's downbeat, which is "
          "what the name-keyed reader produced: -56 pulses for the first "
          "chorus, a `pickup` fourteen bars long",
          all(p.start >= 0 for p in places),
          f"min offset {min(float(p.start) for p in places)}")

# ---------------------------------------------------------------------------
# THE SAME OBJECT'S THIRD STATE — `Return.rhyme_scheme_preserved`'s FALSE
# ---------------------------------------------------------------------------

def _sd_lines(tag):
    """-> (chorus, held, broke): one chorus and two candidate returns of it,
    each used in a two-chorus song, drawn under `tag`. The chorus is two
    rhyming couplets (AABB). `held` keeps the first couplet and rewrites the
    second into another couplet that still rhymes, so it keeps the AABB
    partition (the Hanby shape); `broke` is the SAME rewrite with the last
    end word swapped for one that rhymes with nothing before it, so it
    recasts the partition (AABC). The two differ by one line, so nothing but
    the flag can explain a difference in what the callers report. The chorus
    cut to three lines drops a line, which changes the partition BY LENGTH
    and is the case the gate excludes.

    The couplets are pairs the pronouncing dictionary itself rhymes
    (`corpus_lines.draw_pairs`), told apart by `corpus_lines.end_key`, never
    by the engine's judge."""
    where = CL.filter_from(words="4-9", letters=True)
    pairs = CL.draw_pairs(8, tag, "rhyme", where)

    def key(line):
        return CL.end_key(line, "rhyme")
    couplet = pairs[0]
    other = [p for p in pairs[1:] if key(p[0]) != key(couplet[0])]
    sung, rewritten = other[0], other[1]
    odd = next(l for l in CL.lines(60, tag, where)
               if key(l) not in (None, key(couplet[0]), key(rewritten[0])))
    chorus = [*couplet, *sung]
    return (chorus, [*couplet, *rewritten],
            [*couplet, rewritten[0], odd])


def _sd_song(chorus, second):
    return Song(
        sections=[Section("c1", 4, Meter(4, 4), function="chorus"),
                  Section("c2", 4, Meter(4, 4), start_bar=5,
                          function="chorus")],
        lines=[*[Line(t, bar=1 + i, duration=F(4), section="c1")
                 for i, t in enumerate(chorus)],
               *[Line(t, bar=5 + i, duration=F(4), section="c2")
                 for i, t in enumerate(second)]])


def test_a_returns_broken_rhyme_scheme_reaches_the_report():
    """`Return.rhyme_scheme_preserved`'s TRUE reached the quality ladder and
    its FALSE reached nothing at all.

    TRUE adds RHYME_PRESERVING_REWRITE; FALSE added no quality, no kind and
    no finding, and only `describe()` — which no grading path calls — ever
    printed it. Two songs identical but for one end word came back
    byte-identical at every caller.
    """
    print("\n27. a Return's BROKEN rhyme scheme reaches the report — the "
          "answer that was computed on every run and told to nobody")
    from quality.grid import (POPULAR_SONG, VARIATION_KINDS, compare_returns,
                              rime_cmudict, return_findings,
                              song_function_report)
    import lyric_harness as LH
    key = rime_cmudict(LH.Lexicon())
    _SD_CHORUS, _SD_HELD, _SD_BROKE = _sd_lines(
        "test_a_returns_broken_rhyme_scheme_reaches_the_report")

    held = compare_returns(_SD_CHORUS, _SD_HELD, rhyme_key=key)
    broke = compare_returns(_SD_CHORUS, _SD_BROKE, rhyme_key=key)
    check("the fixture isolates the flag and nothing else: same kind of "
          "rewrite, one end word apart, opposite answers",
          held.rhyme_scheme_preserved is True
          and broke.rhyme_scheme_preserved is False
          and held.line_distance == broke.line_distance
          and len(held.varied_lines) == len(broke.varied_lines),
          f"held {held.kind} / broke {broke.kind}; line distance "
          f"{held.line_distance} both, {len(broke.varied_lines)} moved both")

    f_held = {x.code for x in return_findings(
        _sd_song(_SD_CHORUS, _SD_HELD), "chorus", rhyme_key=key)[0]}
    f_broke = {x.code for x in return_findings(
        _sd_song(_SD_CHORUS, _SD_BROKE), "chorus", rhyme_key=key)[0]}
    check("the broken return earns a finding and the held one does not — "
          "which is the asymmetry, closed",
          f_broke - f_held == {"RETURN_SCHEME_DRIFT"} and not f_held - f_broke,
          f"held {sorted(f_held)} -> broke {sorted(f_broke)}")

    ev = [x.evidence for x in return_findings(
        _sd_song(_SD_CHORUS, _SD_BROKE), "chorus", rhyme_key=key)[0]
        if x.code == "RETURN_SCHEME_DRIFT"][0]
    check("the evidence prints BOTH partitions, so the claim is one a reader "
          "checks by eye rather than takes on trust",
          "AABB" in ev and "AABC" in ev, ev[:90])
    check("and NAMES the phonology that produced them (doctrine 45)",
          "CMUdict" in ev)

    # THE GATE. A return that drops a line has a different partition BY
    # ARITHMETIC, and the ladder already names that TRUNCATED_RETURN.
    cut = return_findings(_sd_song(_SD_CHORUS, _SD_CHORUS[:3]), "chorus",
                          rhyme_key=key)[0]
    cutr = compare_returns(_SD_CHORUS, _SD_CHORUS[:3], rhyme_key=key)
    check("a TRUNCATED return is silent here even though its flag is False — "
          "charging a LENGTH fact to the RHYME layer is doctrine 79's own "
          "error, and the kind already says it",
          cutr.rhyme_scheme_preserved is False
          and "RETURN_SCHEME_DRIFT" not in {x.code for x in cut},
          f"{cutr.kind}, flag {cutr.rhyme_scheme_preserved}, findings "
          f"{sorted(x.code for x in cut)} — measured over corpus/song/ the "
          f"gate takes the rule from 24 fires to 4, and all 20 it drops are "
          f"line-count changes (ABCD -> A, A -> AA)")

    # NO PHONOLOGY: this must stay CANNOT TELL, never a NO (doctrine 28/45).
    blind = {x.code for x in return_findings(_sd_song(_SD_CHORUS, _SD_BROKE),
                                             "chorus")[0]}
    check("with no rhyme_key the finding does not fire — a silent default "
          "here would be a claim about a phonology nobody named",
          "RETURN_SCHEME_DRIFT" not in blind, sorted(blind))

    # DOCTRINE 79. A finding is not a refusal and must not move the triple.
    r_held = song_function_report(_sd_song(_SD_CHORUS, _SD_HELD), rhyme_key=key)
    r_broke = song_function_report(_sd_song(_SD_CHORUS, _SD_BROKE), rhyme_key=key)
    check("it reaches `song_function_report`",
          "RETURN_SCHEME_DRIFT" in {x.code for x in r_broke["findings"]})
    check("and the asked/answered/refused triple is UNMOVED — a finding is "
          "not a refusal, and this is the inflation the report's own "
          "docstring records being bitten by (doctrine 79)",
          (r_held["asked"], r_held["answered"], r_held["refused"],
           r_held["refusal_records"])
          == (r_broke["asked"], r_broke["answered"], r_broke["refused"],
              r_broke["refusal_records"]),
          f"held asked {r_held['asked']} answered {r_held['answered']} "
          f"refused {r_held['refused']} records {r_held['refusal_records']}; "
          f"broke asked {r_broke['asked']} answered {r_broke['answered']} "
          f"refused {r_broke['refused']} records "
          f"{r_broke['refusal_records']}")

    # DOCTRINE 24. The negative must not delete the positive's category.
    check("`kind` and `qualities` are untouched — the ladder still answers "
          "WHAT SURVIVED, and a rewrite that broke its rhyme still survived "
          "as PARTIAL_RETURN (doctrine 24)",
          broke.kind == "PARTIAL_RETURN"
          and "RETURN_SCHEME_DRIFT" not in broke.qualities
          and held.kind == "RHYME_PRESERVING_REWRITE",
          f"{broke.kind}, qualities {sorted(broke.qualities)}")
    check("and the name is not the positive's negation — it is a FINDING in "
          "the RETURN_*_DRIFT family and not a rung of the ladder, so no kind "
          "is deleted to make room for it",
          "RETURN_SCHEME_DRIFT" not in dict(VARIATION_KINDS)
          and "RHYME_PRESERVING_REWRITE" in dict(VARIATION_KINDS),
          "RETURN_LENGTH_DRIFT / RETURN_METER_DRIFT / RETURN_SLOT_DRIFT / "
          "RETURN_SCHEME_DRIFT — 'this returning function does not hold one "
          "X across its returns', one channel over")

    # WHERE THE FLAG LIVES. This is a CONVENTION and may not fail a draft.
    #
    # REPOINTED 2026-08-23, AND THE PIN GOT STRONGER FOR IT. It used to grep
    # `revise.py`'s SOURCE for the literal
    # `'"flag" if f.code == "HOOK_ABSENT" else "note"'`, because the whole
    # SHAPE layer's severity was one inline conditional in that consumer. The
    # intent — "a promotion has to fail HERE" — was right and is kept; what
    # moved is WHERE the decision lives. `grid.SEVERITY` now rules on all 21
    # codes in the module that DEFINES them, so this reads the VALUE rather
    # than a spelling: a source grep passes on a file that has the right
    # characters and the wrong behaviour, and it goes stale the moment anyone
    # reformats the line (which is what happened).
    check("`RETURN_SCHEME_DRIFT` is declared a NOTE by `grid.SEVERITY`, in "
          "the module that defines it, so it cannot fail `verify()` — it is "
          "measured against a labelled CONVENTION (doctrine 96)",
          SEVERITY["RETURN_SCHEME_DRIFT"] == "note"
          and GridFinding("RETURN_SCHEME_DRIFT", "m", "e").severity == "note",
          # ~~"`return_findings` is never handed a mandate"~~ (2026-11-18):
          # since stage 5 a planned song tells it so (`planned`), and it then
          # gives no such note.
          f"{POPULAR_SONG.name!r} — `return_findings` measures against this "
          f"convention, so nothing it says is a requirement the writer "
          f"declared; under a plan it does not give this note at all. "
          f"The flag for a REQUIRED return is RETURN_NOT_VERBATIM, from "
          f"`Mandate.returns_check`, one layer down.")
    # REPOINTED 2026-08-23 from ~~`== ["HOOK_ABSENT"]`~~ (`MISSING.md` M-84,
    # owner's ruling *"promote HOOK_DOES_NOT_RECUR to a flag"*). The check's
    # INTENT is unchanged and is the reason it is not simply relaxed to a
    # count: a new finding must not join the flag family by drifting into it.
    # So the pin is on the SET, and the set is now TWO — and the two are the
    # same KIND, which is what makes this a repin rather than a hole. Both are
    # facts about a declared hook and neither is a convention: `HOOK_ABSENT`
    # asks whether the writer's own supplied text occurs at all,
    # `HOOK_DOES_NOT_RECUR` whether it occurs more than once. Apply M-54's
    # per-row test — violate it, NOVEL SONG or MISLABELLED SECTION? — and a
    # hook heard once is a phrase somebody called a hook.
    check("...and the table rules on EVERY shape code, with the flag family "
          "held to a DECLARED SET rather than a count, so a new finding "
          "cannot join it by default — `severity_of` REFUSES an unruled code "
          "rather than defaulting it (doctrine 20)",
          sorted(c for c, v in SEVERITY.items() if v == "flag")
          == ["HOOK_ABSENT", "HOOK_DOES_NOT_RECUR",
              "TITLE_NOT_IN_HOOK"]
          and _unruled_refuses(),
          f"{len(SEVERITY)} codes ruled; all three flags are facts about the "
          f"writer's own supplied hook text, not conventions — every other "
          f"shape code is measured against {POPULAR_SONG.name!r} and stays a "
          f"note (doctrine 96)")


def _unruled_refuses():
    """A shape code nobody has ruled on must REFUSE, not default to a note.

    The whole reason 21 codes were undecidable is that the answer lived in a
    consumer's `else` branch. An `else` branch here would rebuild that: the
    next `GridFinding` would join the convention family without anyone
    deciding it should.
    """
    try:
        severity_of("A_CODE_NOBODY_RULED_ON")
    except KeyError:
        return True
    return False


def test_line_runs_is_surfaced_rather_than_computed_for_nobody():
    """`Return.line_runs` had ZERO readers — production, tests, `describe()`.

    `invariant_runs` is the MINIMUM over it, and a reader shown `(0, 0)` had
    no way to tell one line that shares nothing from a block that shares
    nothing. The minimum is the claim; this is the evidence for it.
    """
    print("\n27b. `Return.line_runs` — computed on every comparison, read by "
          "nothing, now printed under the minimum it explains")
    from quality.grid import compare_returns
    _SD_CHORUS, _, _SD_BROKE = _sd_lines(
        "test_line_runs_is_surfaced_rather_than_computed_for_nobody")
    r = compare_returns(_SD_CHORUS, _SD_BROKE)
    check("it is computed, one row per line that moved",
          len(r.line_runs) == len(r.varied_lines) and r.line_runs,
          f"{r.line_runs}")
    check("`invariant_runs` IS its per-channel minimum — which is why it is "
          "the evidence and not a second measurement",
          r.invariant_runs == (min(h for _l, h, _t in r.line_runs),
                               min(t for _l, _h, t in r.line_runs)),
          f"{r.invariant_runs} over {r.line_runs}")
    d = r.describe()
    check("and `describe()` now prints every one of them",
          all(f"head {h}, tail {t}" in d for _l, h, t in r.line_runs),
          [l for l in d.splitlines() if "word edits" in l])
    # A hand-built `Return` (and a STUB) carries varied_lines with NO
    # line_runs. Zipping the two would print nothing at all there.
    from quality.grid import Return
    was, now = _drawn(
        "test_line_runs_is_surfaced_rather_than_computed_for_nobody", 2)
    bare = Return(
        kind="PARTIAL_RETURN", qualities=frozenset({"PARTIAL_RETURN"}),
        varied_lines=((2, 2, was, now, 2),))
    row = [l for l in bare.describe().splitlines() if "word edits" in l]
    check("a Return with varied lines and NO line_runs — hand-built, or a "
          "STUB — still prints its edits rather than silently printing "
          "nothing",
          row == [f"         ->  {now!r}   (2 word edits)"],
          f"{row} — the per-line runs are looked up by line number, never "
          f"zipped, so a missing row drops the RUNS and not the LINE")

def test_two_refusals_that_nothing_had_ever_asserted_can_fire():
    """`NO_RHYME_KEY` and `REPRISE_STUB` were named in this file and never
    ASSERTED. Both fire; neither had a test that would notice if they stopped.

    Found by a sweep over the 16 finding codes no coverage run had reached
    (`quality/COVERAGE_PREREGISTRATION.md` §E). Thirteen of the sixteen turned
    out to be positively tested somewhere. These two were mentioned only in
    prose and in a comment saying one of them "cannot fire through the loop",
    which is a statement about reachability from ONE caller and says nothing
    about whether the code works.
    """
    print("\n30. two refusals nothing had ever asserted — they fire")
    import quality.grid as _GR

    # NO_RHYME_KEY -- the refusal for "no phonology was declared". A silent
    # default here would make a claim about a language nobody named.
    drawn = _drawn("test_two_refusals_that_nothing_had_ever_asserted_can_fire",
                   6)
    same = drawn[:2]
    r = _GR.compare_returns(same, list(same), rhyme_key=None)
    codes = [x.code for x in r.refusals]
    check("`compare_returns` with no phonology REFUSES the rhyme question "
          "rather than defaulting to one",
          codes == ["NO_RHYME_KEY"] and r.rhyme_scheme_preserved is None,
          f"refusals={codes} preserved={r.rhyme_scheme_preserved}")
    # ...and the CONTROL: given a key it answers instead of refusing.
    r2 = _GR.compare_returns(same, list(same),
                             rhyme_key=lambda w: w[-2:].lower())
    check("...and with a key declared it ANSWERS, so the refusal is a "
          "verdict about the declaration and not a permanent state",
          "NO_RHYME_KEY" not in [x.code for x in r2.refusals]
          and r2.rhyme_scheme_preserved is not None,
          f"refusals={[x.code for x in r2.refusals]} "
          f"preserved={r2.rhyme_scheme_preserved}")

    # REPRISE_STUB -- one side of the reprise POINTS at a block instead of
    # reproducing it. `&c.` is the convention `lyric_harness.is_chorus_stub`
    # recognises; `[Chorus]` is NOT one of its forms, which is worth pinning
    # because it is the shape a reader assumes.
    import lyric_harness as _LH
    check("the stub convention under test is the one the harness actually "
          "recognises, not the one a reader would assume",
          _LH.is_chorus_stub("&c.") and not _LH.is_chorus_stub("[Chorus]"),
          f"&c.={_LH.is_chorus_stub('&c.')} "
          f"[Chorus]={_LH.is_chorus_stub('[Chorus]')}")

    song = Song(sections=[
        Section("intro", 8, Meter(4, 4), function="intro"),
        Section("v1", 8, Meter(4, 4), function="verse"),
        Section("out", 8, Meter(4, 4), function="outro")]).layout()
    song.lines = [
        Line(drawn[2], bar=1, duration=F(4)),
        Line(drawn[3], bar=3, duration=F(4)),
        Line(drawn[4], bar=9, duration=F(4)),
        Line(drawn[5], bar=11, duration=F(4)),
        Line("&c.", bar=17, duration=F(4)),
        Line("&c.", bar=19, duration=F(4))]
    f, ref, out = _GR.reprise_findings(song)
    check("an outro that POINTS at the intro is REFUSED, not graded — a "
          "stub reproduces nothing, so the lines it stands for were never "
          "compared",
          [x.code for x in ref] == ["REPRISE_STUB"] and not f,
          f"findings={[x.code for x in f]} refusals={[x.code for x in ref]}")
    check("...and the comparison it refused is recorded as STUB rather than "
          "silently dropped",
          out and out[0][2].kind == "STUB",
          [(a.name, b.name, r.kind) for a, b, r in out])



#: Words that are marks or headers, so a drawn line that held one would put a
#: marker word in the token stream a test asserts is free of them.
MARKER_WORDS = ("chorus", "verse", "title")

#: The whole staged corpus, so the census below is measured and not asserted.
_SONG_GLOB = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "corpus", "song", "*.txt")

#: MEASURED 2026-08-21 over `corpus/song/`. M-11's own five prefixes and their
#: song counts are the register's, re-derived; the AIRS are the finding.
#: 2026-09-08 raw English TITLE census: 8667 -> 8661 after editorial
#: correction (Whittier -1, Read -1, Hemans -5, Lovelace -1; restored work
#: boundaries Blake +1, D'Urfey +1). This retains every source edition;
#: it is not the separately weighted/nonempty 8545-item calibration set.
# 2026-09-15: nine apparatus-only titles annotated; named airs unchanged.
# 2026-10-04: eng 8652 -> 8725 songs, the 73 Otterbein refrain hymns; none
# names an air, so 539 is unmoved. M-25(a) and the label pass mark lines,
# never titles, and move neither count.
_AIR_EXPECT = {"cym": (391, 13), "eng": (8725, 539), "fas": (8350, 0),
               "fin": (962, 18), "ltc": (10529, 0), "msa": (129, 0),
               # ADDED 2026-08-22 with the K-4 Old Norse staging: 160 vísur,
               # ZERO named airs, and the zero is a reading rather than an
               # absence — skaldic verse quoted inside saga prose carries no
               # tune direction, because it was spoken in a narrative and not
               # sung to a known air. The prefix is pinned precisely so that
               # stays a measured zero: an absent key would read the same
               # (doctrine 20), which is the whole point of the check above.
               "non": (160, 0),
               "san": (25, 0)}


def _corpus_titles(prefix):
    """-> [(file name, line number, value), ...]: the `--- TITLE:` values of
    every `<prefix>_*.txt` under `corpus/song/`, in file order. A title a test
    needs exactly is READ from here (cited by file and line), never quoted."""
    out = []
    for path in sorted(glob.glob(os.path.join(os.path.dirname(_SONG_GLOB),
                                              prefix + "_*.txt"))):
        with open(path, encoding="utf-8") as fh:
            for n, raw in enumerate(fh, 1):
                if raw.startswith("--- TITLE:"):
                    out.append((os.path.basename(path), n,
                                raw[len("--- TITLE:"):].strip()))
    return out


def _air_parts(value):
    """-> (title, air) of a value that ends `[air: X]`, by plain string
    cuts: the answer the splitter has to give."""
    cut = value.index("[air:")
    return value[:cut].strip(), value[cut + len("[air:"):value.rindex("]")
                                      ].strip()


def test_the_named_air_is_a_coordinate_not_a_substring():
    print("\n·  BACKLOG 3.2 / M-11 — the named air")
    import random
    # THE TITLES ARE THE CORPUS'S OWN, picked by seed (one tag), each cited
    # by file and line: a Welsh title with a tune named, a Finnish one, a ci
    # whose air restates its title with and without the `其N` disambiguator,
    # and an English title that names none.
    rng = random.Random(f"{CL.seed()}/"
                        f"test_the_named_air_is_a_coordinate_not_a_substring")

    def pick(prefix, want):
        got = [t for t in _corpus_titles(prefix) if want(t[2])]
        assert got, f"no {prefix} title fits (seed {CL.seed()})"
        return rng.choice(got)

    def ends_in_air(v):
        return v.endswith("]") and v.count("[air:") == 1

    cym = pick("cym", ends_in_air)
    fin = pick("fin", ends_in_air)
    ltc_n = pick("ltc", lambda v: ends_in_air(v) and "\u5176" in v)
    ltc_0 = pick("ltc", lambda v: ends_in_air(v) and "\u5176" not in v)
    none = pick("eng", lambda v: "[" not in v and v)
    cited = [f"{n}:{ln}" for n, ln, _v in (cym, fin, ltc_n, ltc_0, none)]
    # 1. THE SPLIT. The air comes OUT of the title, in both directions.
    spaced = _air_parts(cym[2])
    for k, (value, want) in enumerate((
            (cym[2], _air_parts(cym[2])),
            (fin[2], _air_parts(fin[2])),
            (ltc_n[2], _air_parts(ltc_n[2])),
            (none[2], (none[2], "")),
            # the marker in capitals, spaced, with a space before `]`
            (f"{spaced[0]}  [AIR : {spaced[1]} ]", spaced))):
        got = _G.split_named_air(value)
        check(f"split: case {k}", got == want,
              f"{got!r} (cited {cited}, seed {CL.seed()})")
    # 2. THE TWO KINDS, KEPT APART. A ci's title IS its 詞牌 and the stager
    #    prints one variable into both fields, so `air == title` is guaranteed
    #    by code rather than measured. Summing it with a real air would answer
    #    a question M-11 does not ask (doctrine 79).
    check("an air that differs from the title is DISTINCT",
          _G.named_air_kind(cym[2]) == _G.AIR_DISTINCT, cited)
    check("an air that restates the title is RESTATED, and `其N` does not "
          "make it distinct",
          _G.named_air_kind(ltc_0[2]) == _G.AIR_RESTATED
          and _G.named_air_kind(ltc_n[2]) == _G.AIR_RESTATED, cited)
    check("no air at all is neither kind — an empty string, so a caller "
          "cannot read `unknown` as `none`",
          _G.named_air_kind(none[2]) == "", cited)
    # 3. THE READER CARRIES IT. `MarkedSong.title` used to be the polluted
    #    string for 11,099 songs.
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".txt")
    sung = _one("test_the_named_air_is_a_coordinate_not_a_substring")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(f"--- TITLE: {cym[2]}\n[VERSE 1]\n{sung}\n")
    try:
        songs = _G.read_marked_songs(tmp, language="cym")
    finally:
        os.unlink(tmp)
    check("read_marked_songs puts the air in its own field and leaves the "
          "title clean",
          len(songs) == 1 and (songs[0].title, songs[0].air) == spaced,
          "%r / %r" % (songs[0].title, songs[0].air) if songs else "no song")
    # 4. THE CENSUS, AND THE ZERO IT FALSIFIES. This is the check that fails
    #    if the corpus moves, which is the point: M-11's claim is about the
    #    corpus, so a claim about it that does not read the corpus is not one.
    import glob
    cen = _G.named_air_census(sorted(glob.glob(_SONG_GLOB)))
    check("every staged prefix is in the census — an absent key reads like a "
          "zero (doctrine 20)",
          set(cen) == set(_AIR_EXPECT), sorted(cen))
    for pre, (songs_n, distinct_n) in sorted(_AIR_EXPECT.items()):
        got = cen.get(pre, {})
        check("%s: %d songs, %d with an air of their own"
              % (pre, songs_n, distinct_n),
              got.get("songs") == songs_n
              and got.get(_G.AIR_DISTINCT) == distinct_n,
              "%s" % got)
    five = ("fas", "fin", "cym", "msa", "san")
    n_songs = sum(cen[p]["songs"] for p in five)
    n_air = sum(cen[p][_G.AIR_DISTINCT] for p in five)
    check("M-11's ZERO is FALSE: its own five prefixes carry 31 named airs "
          "over 9,857 songs, all Welsh and Finnish",
          (n_songs, n_air) == (9857, 31)
          and cen["cym"][_G.AIR_DISTINCT] + cen["fin"][_G.AIR_DISTINCT] == 31,
          "songs %d airs %d" % (n_songs, n_air))
    check("...and the 10,529 ci are NOT what falsifies it — every one is a "
          "RESTATED title, so folding them in would answer another question",
          cen["ltc"][_G.AIR_RESTATED] == 10529
          and cen["ltc"][_G.AIR_DISTINCT] == 0
          and sum(c[_G.AIR_RESTATED] for p, c in cen.items() if p != "ltc")
          == 0,
          "ltc %s" % cen["ltc"])


def test_function_aliases_are_claims_on_their_own_rows():
    """The world's names for a function resolve — and each claim lives on
    its row (2026-08-18). The bridge gloss had made the middle-8 claim in
    prose since it was written while `as_function("middle-eight")` REFUSED:
    the claim existed and was not resolvable. `FunctionSpec.aliases` is the
    same move `structures.Structure.aliases` makes for rhyme rows, and the
    map is DERIVED from the rows so a claim cannot exist in the map without
    living on a row.

    HAND-PROVEN MUTATION (2026-08-18): stripping the bridge row's
    `aliases=` reds THREE checks here by name (resolution, the downstream
    spec, the row-claim) — and the proof took two rounds, because this
    section's first draft crashed on the mutant instead of failing: the
    unguarded resolve raised before check() ran, exactly the
    red-by-crash-is-not-red-by-named-check lesson it now documents.
    """
    print("\n31. function aliases — genre dialects resolve, claims live on "
          "rows")
    import quality.grid as _GR
    # caught rather than propagated so a mutant that strips a row's
    # aliases fails THIS check by name instead of crashing the suite —
    # red-by-crash is not red-by-named-check (the M7/M19 lesson, and this
    # section's own first draft repeated it: the stripped-alias mutant
    # survived a `grep -c FAIL` because the comprehension raised).
    got = {}
    for a in ("middle-eight", "middle 8", "Middle_Eight",
              "departure section", "instrumental solo",
              "instrumental-break"):
        try:
            got[a] = _GR.as_function(a)
        except _GR.UnknownFunction:
            got[a] = "REFUSED"
    check("the dialect names resolve to their functions — middle eight IS "
          "bridge, an instrumental solo IS solo, an instrumental break IS "
          "interlude",
          got == {"middle-eight": "bridge", "middle 8": "bridge",
                  "Middle_Eight": "bridge",
                  "departure section": "bridge",
                  "instrumental solo": "solo",
                  "instrumental-break": "interlude"}, got)
    try:
        m8_spec = _GR.Section("m8", 8,
                              function=_GR.as_function("middle 8")).spec
    except _GR.UnknownFunction:
        m8_spec = None
    check("downstream reads the RESOLVED name — a Section declared "
          "'middle 8' carries the bridge spec, so every recurrence and "
          "contrast convention follows the row and never the dialect",
          m8_spec is _GR.SECTION_FUNCTIONS["bridge"])
    check("no alias shadows a declared function (refused at import if one "
          "ever does)",
          not any(a in _GR.SECTION_FUNCTIONS
                  for a in _GR._FUNCTION_ALIASES))
    derived = {}
    for s in _GR.SECTION_FUNCTIONS.values():
        for a in s.aliases:
            derived.setdefault(a, s.name)
    check("the map IS the rows' own declarations — no hand-written entry "
          "can diverge from a row (doctrine 1)",
          derived == _GR._FUNCTION_ALIASES)
    try:
        _GR.as_function("vibes-section")
        check("an unknown name still refuses — aliases widened the "
              "vocabulary's SPELLINGS, never its gate", False)
    except _GR.UnknownFunction:
        check("an unknown name still refuses — aliases widened the "
              "vocabulary's SPELLINGS, never its gate", True)
    # REPOINTED 2026-08-28 (M-57): the claim still lives on the bridge row
    # and it is no longer an ALIAS, because "another name for" and "a kind
    # of" are different claims — middle-eight carries a differentia
    # (bars == 8) that the symmetric field accepted at the door and
    # discarded. It is a `Specialisation` record on the row's `narrower`
    # field now, with the differentia as a checkable coordinate; §33 holds
    # the door behaviour.
    check("the middle-8 claim lives on the bridge row itself, beside the "
          "gloss that has argued it in prose since the row was written — as "
          "a SPECIALISATION with its differentia, not an alias (M-57)",
          any(n.name == "middle-eight" and n.differentia_field == "bars"
              and n.differentia_value == 8
              for n in _GR.SECTION_FUNCTIONS["bridge"].narrower)
          and "middle-eight" not in _GR.SECTION_FUNCTIONS["bridge"].aliases)


def test_the_derived_cover_is_read_against_the_printing():
    """M-28's remainder (2026-08-28): the mandate_from_graph control. The
    compositor's ladder predicts a shared spelled rime at 6.19x and is the
    one channel a derived cover CANNOT have manufactured (doctrine 14 —
    `--cliques` band-passes by construction; the printing is the printer's),
    so whether the cover reproduces it is worth a line whenever the draft
    prints one. `lyric_harness.indent_agreement` is the one definition; the
    CLI's `_say_derived` prints it for a DERIVED mandate only, gated on the
    draft actually printing a ladder — a disclosure about the CALL, never a
    Finding, and never a gate (an indent can mark the rhyme GROUP or the
    rhyme BEARER, opposite conventions in one typography).

    MUTATION, hand-proven: stubbing the disclosure block behind `if False`
    fails exactly the CLI check here while the unit checks and both
    controls stay green — the statistic existing and the verb printing it
    are different halves (M-139's render-site lesson).
    """
    print("\n35. the derived cover is read against the printing (M-28)")
    import subprocess
    import sys as _sys
    import tempfile
    import lyric_harness as LH
    # Unit half: the statistic, both conventions, and its refusals.
    ia = LH.indent_agreement([[1, 3], [2, 4]], [0, 2, 0, 2])
    check("a cover matching the ladder reads 100% same-group / 0% cross",
          ia == (1.0, 0.0, 2, 4), ia)
    # the BEARER convention (Lieber's ABCB indenting only the rhyming
    # line): the rates INVERT and that is a fact, not a defect.
    ib = LH.indent_agreement([[2, 4]], [0, 2, 0, 2])
    check("the bearer convention inverts the rates and is still reported "
          "— low same-rate is typography, never a charge",
          ib is not None and ib[0] == 1.0 and ib[1] < 1.0, ib)
    check("no ladder -> None, never a zero that reads as disagreement "
          "(doctrine 20)",
          LH.indent_agreement([[1, 2]], [0, 0, 0, 0]) is None)
    check("one all-lines group -> None: no cross-group pairs to compare",
          LH.indent_agreement([[1, 2, 3, 4]], [0, 2, 0, 2]) is None)
    check("a placement-suffixed member reads its line number",
          LH.indent_agreement([["1.T2", "3"], ["2", "4"]], [0, 2, 0, 2])
          == (1.0, 0.0, 2, 4))
    # CLI half: the verb prints it for a derived mandate, and only then.
    # The draft is two couplets the dictionary rhymes, interleaved ABAB (so
    # lines 1,3 and 2,4 rhyme) with the second couplet indented: drawn, and
    # told apart by `corpus_lines.end_key`, never by the engine's judge.
    pairs = CL.draw_pairs(
        8, "test_the_derived_cover_is_read_against_the_printing", "rhyme",
        CL.filter_from(words="4-8", letters=True))
    (l1, l3), (l2, l4) = next(
        (p, q) for p in pairs for q in pairs
        if CL.end_key(p[0], "rhyme") != CL.end_key(q[0], "rhyme"))
    with tempfile.TemporaryDirectory() as tmp:
        ladder = os.path.join(tmp, "ladder.txt")
        with open(ladder, "w", encoding="utf-8") as f:
            f.write(f"{l1}\n  {l2}\n{l3}\n  {l4}\n")
        env = dict(os.environ)
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        def run(*argv):
            return subprocess.run(
                [_sys.executable, "lyric_harness.py"] + list(argv),
                cwd=root, capture_output=True, text=True, env=env).stdout
        got = run("brief", ladder, "--cliques")
        check("`brief --cliques` on a printed ladder DISCLOSES the "
              "agreement, in the derived block",
              "THE PRINTING (M-28)" in got
              and "reproduces" in got and "never graded" in got,
              [l for l in got.splitlines() if "PRINTING" in l][:1])
        got_decl = run("brief", ladder, "--groups=1,3;2,4")
        check("a DECLARED mandate prints no printing line — the control is "
              "on the derived cover, and a declaration is not derived",
              "THE PRINTING (M-28)" not in got_decl)
        flat = os.path.join(tmp, "flat.txt")
        with open(flat, "w", encoding="utf-8") as f:
            f.write(f"{l1}\n{l2}\n{l3}\n{l4}\n")
        got_flat = run("brief", flat, "--cliques")
        check("a flat draft prints no line — no ladder, no comparison, "
              "no vacuous zero",
              "THE PRINTING (M-28)" not in got_flat
              and "NOT INDEPENDENT" in got_flat)


def test_a_specialisation_is_kept_and_checked():
    """M-57 (2026-08-28). `FunctionSpec.aliases` models SYNONYMY — symmetric
    — and it was carrying SUBSUMPTION: `Section(bars=13,
    function='middle-eight')` stored 'bridge', the door accepting a
    specialisation and discarding both the claim and its differentia
    (bars == 8, argued in the bridge gloss since the row was written). The
    repair is asymmetric and checkable: `Specialisation` records on the
    genus row (`narrower`), resolution KEEPING the declared name
    (`Section.specialised_as`) and REFUSING a differentia mismatch; and the
    other shape of the same relation — `burden` IS a kind of `refrain`
    while keeping its own row — stated as `specialises` with its own gloss
    quoted, where the table could previously only call the two unrelated.

    TWO MUTATIONS, hand-proven before this section shipped: (a) moving the
    middle-eight family back to `aliases` and emptying `narrower` reds the
    refusal checks (bars=13 stores 'bridge' again) and §31's repointed
    row-claim check beside them; (b) deleting the differentia comparison in
    `Section.__post_init__` alone reds exactly the two refusal checks here
    while resolution and `specialised_as` stay green — the claim being KEPT
    and the claim being CHECKED are different halves and each has its own
    check.
    """
    print("\n34. a specialisation is kept and checked, never widened (M-57)")
    import quality.grid as _GR
    # The claim is KEPT: the very question M-57 records as unanswerable —
    # "was this declared as a middle-eight?" — now has a coordinate.
    s = _GR.Section("m8", 8, function="Middle_Eight")
    check("a section declared 'middle-eight' with bars=8 resolves to the "
          "genus AND keeps the declared name",
          s.function == "bridge" and s.specialised_as == "middle-eight"
          and s.spec is _GR.SECTION_FUNCTIONS["bridge"],
          f"function={s.function!r} specialised_as={s.specialised_as!r}")
    g = _GR.Section("b", 8, function="bridge")
    check("declaring the GENUS makes no specialisation claim — "
          "specialised_as stays empty even at bars=8",
          g.specialised_as == "", repr(g.specialised_as))
    # The claim is CHECKED: M-57's own measurement, inverted. bars=13 and
    # bars=4 stored 'bridge' before; both REFUSE now, naming both halves of
    # the contradiction.
    for bars in (13, 4):
        try:
            _GR.Section("m8", bars, function="middle-eight")
            check(f"bars={bars} declared 'middle-eight' REFUSES rather than "
                  f"silently widening to 'bridge'", False,
                  "accepted — the pre-M-57 behaviour")
        except _GR.SpecialisationMismatch as e:
            check(f"bars={bars} declared 'middle-eight' REFUSES rather than "
                  f"silently widening to 'bridge'",
                  "bars == 8" in str(e) and "middle-eight" in str(e)
                  and "bridge" in str(e), str(e)[:90])
    # The refusal is a ValueError, so every CLI path that renders a
    # blueprint mismatch as `REFUSED …` exit 2 catches this identically.
    check("the mismatch is a ValueError — the CLI refusal family",
          issubclass(_GR.SpecialisationMismatch, ValueError))
    # The other shape: burden ⊂ refrain, stated while staying its own row.
    b = _GR.SECTION_FUNCTIONS["burden"]
    check("burden SPECIALISES refrain while staying its own row — the two "
          "statements the table used to make look exclusive",
          b.specialises == "refrain"
          and b.specialises_evidence in b.gloss
          and _GR.as_function("burden") == "burden",
          f"specialises={b.specialises!r}")
    # Aliases are TRUE synonyms only now; the derived maps stay disjoint.
    check("aliases carry no differentia claims — the middle-eight family "
          "left, departure-section (no differentia) stayed",
          "middle-eight" not in _GR._FUNCTION_ALIASES
          and "departure-section" in _GR._FUNCTION_ALIASES
          and not (set(_GR._SPECIALISATIONS) & set(_GR._FUNCTION_ALIASES)))
    # The planner cannot promise a differentia its draw does not read: a
    # roster naming the specialisation refuses BY NAME (the same defect one
    # layer out — accepting the name and drawing arbitrary bars would be
    # the door discarding the claim again).
    from quality import plan as _PL
    try:
        _PL.make_plan(7, functions=["middle-eight"])
        check("the planner refuses a specialisation in --functions rather "
              "than widening it to the genus", False, "planned")
    except _PL.PlanRefused as e:
        check("the planner refuses a specialisation in --functions rather "
              "than widening it to the genus",
              "bars == 8" in str(e) and "bridge" in str(e), str(e)[:90])


def _table_refusal(old, new):
    """-> what `grid.py` refuses to load with when the one `old` in its
    source reads `new`: the refusal's text, or "" when the table loads.
    The table's checks run at import, so the changed source is loaded;
    no second copy of a check is run."""
    import types
    path = os.path.join(HERE, "grid.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    if src.count(old) != 1:
        raise AssertionError(f"{old!r} is in grid.py {src.count(old)} times")
    name = "quality._grid_changed_source"
    mod = types.ModuleType(name)
    mod.__file__ = path
    sys.modules[name] = mod
    try:
        exec(compile(src.replace(old, new), path, "exec"), mod.__dict__)
    except ValueError as e:
        return str(e)
    finally:
        del sys.modules[name]
    return ""


def test_a_specialisation_refusal_names_the_evidence_it_reads():
    """STAGE 4 FIX ROUND (2026-11-18). Since stage 4 a `narrower` record's
    own `evidence` must name the genus row and the differentia value; the
    genus row's gloss is not read. The refusal still said "no gloss behind
    it". Every record on every row: its value is changed in the source to a
    value drawn by seed that the evidence does not name, the table refuses
    to load, and the refusal names the record, the genus and the evidence,
    and does not send the reader to the gloss."""
    print("\n34b. a specialisation's refusal names the evidence it reads")
    import random
    rng = random.Random("stage4-fix-specialisation-evidence")
    records = [(row, n) for row, sp in _G.SECTION_FUNCTIONS.items()
               for n in sp.narrower]
    check("the table holds a specialisation record to test",
          bool(records), [n.name for _, n in records])
    for row, n in records:
        other = n.differentia_value
        while str(other) in n.evidence.split():
            other = rng.randint(1, 64)
        text = _table_refusal(f"differentia_value={n.differentia_value}",
                              f"differentia_value={other}")
        check(f"{n.name!r} with a value its evidence does not name "
              f"({other}) is refused, naming the record and the genus",
              repr(n.name) in text and repr(row) in text, text[:160])
        check("the refusal names the evidence and not the gloss",
              "evidence" in text and "gloss" not in text, text[:200])


def test_the_printed_indent_survives_ingestion():
    """`Block.indents` and `indent_partition`, added 2026-08-21.

    Every reader in this repo called `.strip()` before anything saw a line, so
    the compositor's indent — which over `eng_*` predicts a shared spelled
    rime at 6.19x against a within-block permutation null (`MISSING.md` M-28)
    — reached nothing. This pins that it survives, that it is a SHAPE rather
    than a column count, and that a `Block` with no printing says so with an
    EMPTY partition rather than a row of zeros (doctrine 20)."""
    print("\ntest: the printed indent survives ingestion")
    import lyric_harness as LH
    # two titles and four lines, drawn under one tag. DRAWN 2026-12-10
    # (typed words, round 3): the indent probe ~~"    x"~~, the deep file's
    # lines ~~a, b, c, d~~ and the blueprint Block's ~~["a", "b"]~~ read
    # these drawn lines too.
    title1, title2, w1, w2, w3, w4 = _drawn(
        "test_the_printed_indent_survives_ingestion", 6)
    check("line_indent counts leading columns",
          LH.line_indent("    " + w1) == 4, LH.line_indent("    " + w1))
    check("a blank line has no indent rather than its own length",
          LH.line_indent("      ") == 0, LH.line_indent("      "))

    tmp = tempfile.mkdtemp(prefix="grid_indent_")
    path = os.path.join(tmp, "eng_indent.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# lang: eng\n\n--- TITLE: {title1}\n[VERSE 1]\n"
                f"{w1}\n"
                f"  {w2}\n"
                f"{w3}\n"
                f"  {w4}\n")
    song = _G.read_marked_songs(path)[0]
    b = song.blocks[0]
    check("the indents are recorded, index-aligned with the lines",
          b.indents == [0, 2, 0, 2] and len(b.indents) == len(b.lines),
          (b.indents, b.lines))
    check("the lines themselves are STILL stripped — the text half is "
          "byte-identical to what every reader saw before",
          b.lines == [w1, w2, w3, w4], b.lines)
    check("indent_partition is a SHAPE, not a column count",
          _G.indent_partition(b) == (0, 1, 0, 1), _G.indent_partition(b))

    # THE SAME SHAPE AT A DIFFERENT DEPTH MUST READ THE SAME, which is what
    # makes two printings comparable — the normalisation a letter scheme
    # already applies to rhyme.
    path2 = os.path.join(tmp, "eng_indent_deep.txt")
    with open(path2, "w", encoding="utf-8") as f:
        f.write(f"# lang: eng\n\n--- TITLE: {title2}\n[VERSE 1]\n"
                f"{w1}\n        {w2}\n{w3}\n        {w4}\n")
    b2 = _G.read_marked_songs(path2)[0].blocks[0]
    check("8 spaces reads the same shape as 2", 
          _G.indent_partition(b2) == _G.indent_partition(b),
          (_G.indent_partition(b2), b2.indents))

    # DOCTRINE 20: a Block built from a blueprint has no printing, and
    # "the printing said nothing" is not "the printing set every line flush".
    _flat = _G.indent_partition(_G.Block(mark="VERSE", base="VERSE", index=1,
                                         function="verse", lines=[w1, w2]))
    check("a Block with no recorded indents returns an EMPTY partition, "
          "never a row of zeros", _flat == (), _flat)


def test_a_return_that_varies_off_the_text():
    """`MISSING.md` M-26 — a declared off-text channel outranks VERBATIM.

    All 15 members of `VARIATION_KINDS` compare WORD CONTENT, so a return
    that holds the text fixed and varies something else scored `VERBATIM` —
    the STRONGEST claim the ladder can make that nothing changed. A kṛti's
    sangati is the defining device of its exposition and holds the sāhitya
    fixed while the melody moves; every one came back `VERBATIM`.

    THIS IS NOT THE HARNESS OVERREACHING ITS TEXT (doctrine 93 — melody is
    not in a lyric sheet and this layer must not claim it). It is the harness
    MISREPORTING ITS SILENCE: `compare_returns` has a refusal channel and no
    member of it could say *the channel this tradition varies is not in the
    text*, so inconclusive-by-construction came back as a null — and as the
    most positive null available (doctrine 20).
    """
    print("\n33. a declared off-text channel outranks VERBATIM (M-26)")
    # Every line of this test is drawn under one tag; the declaration's own
    # words name the CHANNEL (a label), not a song.
    drawn = _apart("test_a_return_that_varies_off_the_text", 8)
    same = drawn[:2]

    # (a) UNDECLARED IS UNCHANGED. This is the control that makes the feature
    # safe to ship: every comparison ever made here reads as it always did.
    plain = _G.compare_returns(same, list(same))
    check("with nothing declared the return is still VERBATIM",
          plain.kind == "VERBATIM"
          and not [r for r in plain.refusals if r.code == "VARIES_OFF_TEXT"],
          plain.kind)

    # (b) THE DECLARED CASE.
    decl = _G.VariationDeclaration(
        varies_off_text="the melodic line (Carnatic sangati)")
    off = _G.compare_returns(same, list(same), decl=decl)
    check("a declared off-text channel relabels the headline",
          off.kind == "TEXT_VERBATIM_CHANNEL_UNREAD", off.kind)
    ref = [r for r in off.refusals if r.code == "VARIES_OFF_TEXT"]
    check("and it REFUSES by name rather than only relabelling", len(ref) == 1)
    check("the refusal names the channel the caller declared, so a reader "
          "learns WHICH question went unanswered",
          ref and "sangati" in ref[0].evidence, ref[0].evidence[:70] if ref
          else "")
    check("...and says it CANNOT TELL, not that the return did not vary",
          ref and "CANNOT TELL" in ref[0].evidence.upper()
          and "doctrine 20" in ref[0].evidence, ref[0].evidence[:90] if ref
          else "")

    # (c) THE MEASUREMENT IS KEPT (doctrine 24 — the rule RELABELS). The words
    # ARE identical and that is true; deleting it would trade one false claim
    # for a missing one.
    check("`qualities` still carries VERBATIM — the underlying measurement "
          "survives the relabel",
          "VERBATIM" in off.qualities, sorted(off.qualities))

    # (d) THE DECLARATION ONLY OUTRANKS VERBATIM. A return whose WORDS moved
    # is graded by the ladder exactly as before — the declaration is about
    # what the harness cannot see, not a blanket silencer.
    moved = _G.compare_returns(same, [same[0], drawn[2]], decl=decl)
    check("a return whose WORDS moved is unaffected by the declaration",
          moved.kind != "TEXT_VERBATIM_CHANNEL_UNREAD"
          and not [r for r in moved.refusals if r.code == "VARIES_OFF_TEXT"],
          moved.kind)

    # (e) THE RANK IS STRUCTURAL. `kind` is the FIRST member of
    # `VARIATION_KINDS` present in the quality set, so the new row must sit
    # ABOVE `VERBATIM` or the relabel silently never happens.
    order = [k for k, _ in _G.VARIATION_KINDS]
    check("the new kind is ranked above VERBATIM in the declared order",
          order.index("TEXT_VERBATIM_CHANNEL_UNREAD") < order.index("VERBATIM"))
    # AND THE EQUIVALENCE THAT MAKES THE CONSUMER REWRITE SAFE: the only OTHER
    # kind above VERBATIM is STUB, which never carries the quality — so
    # `kind == "VERBATIM"` and `"VERBATIM" in qualities` could not disagree
    # before this row existed, and the rewrite below moved nothing.
    stub = _G.compare_returns(drawn[3:5], ["&c."])
    check("STUB — the only other kind above VERBATIM — carries no VERBATIM "
          "quality, so the two readings agreed before this row",
          stub.kind == "STUB" and "VERBATIM" not in stub.qualities,
          "%s %s" % (stub.kind, sorted(stub.qualities)))

    # (f) AND THE TWO CONSUMERS STILL FIRE, which is the half a relabel breaks
    # if nobody looks. Both ask about the WORDS, so both read the QUALITY now;
    # under the old `kinds == {"VERBATIM"}` spelling a caller who declared an
    # off-text channel would have silently lost two true findings.
    verse = drawn[4:8]
    sng = _G.Song(sections=[_G.Section("v1", 4, function="verse"),
                            _G.Section("c1", 4, function="chorus"),
                            _G.Section("v2", 4, function="verse"),
                            _G.Section("c2", 4, function="chorus")]).layout()
    sng.lines = ([_G.Line(t, bar=1) for t in verse]
                 + [_G.Line(drawn[3], bar=5)]
                 + [_G.Line(t, bar=9) for t in verse]
                 + [_G.Line(drawn[3], bar=13)])
    base = {f.code for f in _G.return_findings(sng, "verse")[0]}
    under = {f.code for f in _G.return_findings(sng, "verse", decl=decl)[0]}
    check("RETURNS_WITH_SAME_WORDS fires with the declaration as without — "
          "the words really are identical and that finding is about the words",
          "RETURNS_WITH_SAME_WORDS" in base
          and "RETURNS_WITH_SAME_WORDS" in under,
          "base %s | declared %s" % (sorted(base), sorted(under)))


def test_a_refusal_is_true_in_a_language():
    """`MISSING.md` M-24 — `MARK_REFUSED` is keyed on `(language, mark)`.

    The table was keyed on a bare token, so `MARK_REFUSED["PART"]` read *"a
    speaker or role attribution in the Kalevala wedding songs"* — and that
    sentence is what an Irish tune staged as `[PART A]` would have been
    refused with: true, in the wrong language, about the wrong object.
    Doctrine 45 — a checker that silently picks a language is making a claim
    it never states.

    THE CHECKS BELOW ARE NOT SATISFIED BY THE SHIPPED CORPUS, and that is
    deliberate: measured 2026-08-22, EVERY refused mark occurs in exactly one
    language, so no corpus file can reach the cross-language branch and a
    section built only on real files would pass identically before and after
    the fix (doctrine 20 — an empty population reads like a pass).
    """
    print("\n32. a refusal is true IN A LANGUAGE, not of a token (M-24)")

    # (a) THE TABLE CANNOT HOLD A LANGUAGE-LESS ROW. This is the mechanical
    # half: the coordinate is in the KEY, so a row cannot be added without
    # naming a tradition, and no future lot can reintroduce the bare token by
    # forgetting rather than by deciding (doctrine 48).
    from quality import phonology as _PH
    bad = [k for k in _G.MARK_REFUSED
           if not (isinstance(k, tuple) and len(k) == 2)]
    check("every MARK_REFUSED key is a (language, mark) pair", not bad,
          str(bad))
    undeclared = sorted({k[0] for k in _G.MARK_REFUSED
                         if k[0] not in _PH.declared()})
    check("every key's language is a DECLARED one, not a free string",
          not undeclared, str(undeclared))
    check("and the table is not empty, so the two checks above examined "
          "something", len(_G.MARK_REFUSED) >= 15,
          "%d rows" % len(_G.MARK_REFUSED))

    # (b) THE WORKED CASE FROM THE ENTRY, and the load-bearing assertion is
    # the NEGATIVE one: the Finnish sentence must not appear. A refusal that
    # merely changed its code while still quoting the other tradition would
    # pass a code check and fail the reader.
    fin_reason = _G.MARK_REFUSED[("fin", "PART")]
    voice = _voice_label()
    own = _G.ingest_mark(f"PART: {voice}", "fin")[3]
    check("PART in fin gets fin's own written reason",
          own.code == "MARK_NOT_A_FUNCTION" and own.evidence == fin_reason,
          own.code)
    other = _G.ingest_mark("PART A", "gle")[3]
    check("PART in another language is REFUSED ELSEWHERE, not decided",
          other.code == "MARK_REFUSED_ELSEWHERE", other.code)
    check("and Finland's reason is NOT quoted over it",
          "Kalevala" not in other.evidence
          and "wedding" not in other.evidence, other.evidence[:80])
    check("the refusal NAMES the language that did decide, and the one that "
          "did not", "fin" in other.evidence and "gle" in other.evidence,
          other.evidence[:80])

    # (c) NO LANGUAGE DECLARED IS ITS OWN ANSWER. Every recorded refusal keeps
    # its wording — this is not a behaviour change for the 1,423 staged files
    # — but the reader is told whose sentence it is reading.
    none = _G.ingest_mark(f"PART: {voice}")[3]
    check("with no language the decision still stands, LABELLED with the "
          "tradition it was written for",
          none.code == "MARK_NOT_A_FUNCTION" and fin_reason in none.evidence
          and "fin" in none.evidence.split("]")[0], none.evidence[:70])

    # (d) THE POSITIVE TABLE IS NOT GIVEN THE COORDINATE, and the measurement
    # is the argument rather than an omission: `VERSE` is carried by eng, ltc,
    # fin, cym and san. Keying it per language would be five rows saying one
    # thing.
    check("a shared positive mark reads identically in every language",
          len({_G.ingest_mark("VERSE 2", lg)[:3]
               for lg in ("eng", "san", "ltc", "cym", "fin", "")}) == 1)

    # (e) AND A MARK IN NO TABLE AT ALL IS STILL THE THIRD ANSWER — the fix
    # must not collapse "declared somewhere else" into "never heard of it".
    check("an unrecognised mark is UNRECOGNISED, not REFUSED_ELSEWHERE",
          _G.ingest_mark("ZZZQX", "eng")[3].code == "MARK_UNRECOGNISED")

    # (f) THE DERIVATION, AND ITS LIMIT, STATED. `language_of_path` reads the
    # corpus's own filename prefix and CHECKS it, so a fixture named
    # `marked.txt` yields "" rather than the language `mar`.
    check("a corpus path yields its declared language",
          _G.language_of_path("corpus/song/fin_kanteletar.txt") == "fin")
    check("a non-corpus path yields NO language rather than inventing one",
          _G.language_of_path("quality/fixtures/marked.txt") == "")
    # THE LIMIT IS REAL AND IS ASSERTED SO IT CANNOT BE MISREAD AS CLOSED:
    # `gle` is not a declared phonology, so M-24's own Irish example cannot
    # reach the ELSEWHERE branch BY PATH — only by a caller passing the
    # language. Staging a language this repo has no phonology for is a
    # separate decision and the entry stays open on it.
    check("a language with no phonology does not derive from a path — the "
          "half of M-24 that a coordinate alone does not close",
          _G.language_of_path("corpus/song/gle_tune.txt") == "")

    # (g) AND THE RESOLVER IS REACHED BY THE READER, not merely reachable.
    # This repo has filed the resolver-consulted-by-nobody defect four times;
    # `read_marked_songs` had taken `language=` since it was written and
    # passed it to `ingest_mark` never.
    d = tempfile.mkdtemp()
    # the probe's title and two sung lines, drawn under one tag
    title, fin_line, cym_line = _drawn(
        "test_a_refusal_is_true_in_a_language", 3)
    try:
        f = os.path.join(d, "fin_probe.txt")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(f"--- TITLE: {title}\n[PART: {voice}]\n"
                     f"{fin_line}\n")
        blocks = _G.read_marked_songs(f)[0].blocks
        check("read_marked_songs DERIVES the language from the path and "
              "hands it to ingest_mark",
              blocks[0].refusal.evidence == fin_reason,
              blocks[0].refusal.evidence[:60])
        # THE CONTRAST, on a byte-identical mark in a file whose language
        # decided nothing about it: the same three words, a different answer.
        g = os.path.join(d, "cym_probe.txt")
        with open(g, "w", encoding="utf-8") as fh:
            fh.write(f"--- TITLE: {title}\n[PART: {voice}]\n"
                     f"{cym_line}\n")
        b2 = _G.read_marked_songs(g)[0].blocks[0]
        check("the SAME mark in a cym file is refused elsewhere, not decided",
              b2.refusal.code == "MARK_REFUSED_ELSEWHERE", b2.refusal.code)
    finally:
        shutil.rmtree(d, ignore_errors=True)

    # (h) THE VOCABULARY IS KEPT IN TWO PLACES, and this is the guard that
    # makes the duplication safe rather than the restructuring that would
    # remove it: `audit_corpus.LANG_PREFIX` is a hand-kept dict of the same
    # nine codes `phonology.declared()` returns. Two definitions of one
    # vocabulary (doctrine 1) — recorded in `MISSING.md` M-24 rather than
    # merged here, because that table is read by a pinned audit.
    from quality import audit_corpus as _AC
    check("audit_corpus.LANG_PREFIX and phonology.declared() are the same "
          "vocabulary — asserted, since they are typed twice",
          set(_AC.LANG_PREFIX) == set(_PH.declared()),
          str(set(_AC.LANG_PREFIX) ^ set(_PH.declared())))


def test_the_elaboration_pointer_and_the_rank_that_was_refused():
    """`quality/SECTION_ORDER_PREREGISTRATION.md`, both halves.

    The registration proposed TWO fields and its falsifier fired on one.
    `rank` -- a position in the ladder urlar < siubhal < taorluath <
    crunluath < crunluath a-mach -- is REFUSED: two of three staged
    pìobaireachds are NOT monotone, none is complete, and the top two rungs
    have zero attestation anywhere in the corpus. `elaborates` survived, and
    this pins it.

    THE UNGROUNDED CHECK FIRES ZERO TIMES ON THE SHIPPED CORPUS, so the
    defect is PLANTED here. Doctrine 94: a positive-case suite cannot find a
    rule that is too generous, and 0 of 9 is a measurement about this corpus
    rather than evidence the rule works."""
    print("\ntest: the elaboration pointer, and the rank that was refused")

    # THE REFUSED HALF, PINNED AS REFUSED (doctrine 17: a falsified proposal
    # is recorded, never quietly reintroduced).
    check("no `rank` field was adopted on any section function",
          not any(hasattr(v, "rank") for v in _G.SECTION_FUNCTIONS.values()),
          [k for k, v in _G.SECTION_FUNCTIONS.items() if hasattr(v, "rank")])
    check("the ladder's top two rungs are declared but unattested — the "
          "measurement that refused `rank`",
          {"TAORLUATH", "CRUNLUATH A-MACH"} <= set(_G.MARK_ELABORATES),
          sorted(_G.MARK_ELABORATES))

    # THE ADOPTED HALF, ON THE REAL POPULATION.
    song_dir = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "corpus", "song")
    tot = {"grounded_before": 0, "grounded_after": 0, "ungrounded": 0}
    found = 0
    for path in sorted(glob.glob(os.path.join(song_dir, "*.txt"))):
        for song in _G.read_marked_songs(path):
            fs, c = _G.elaboration_findings(song)
            for k, v in c.items():
                tot[k] += v
            found += len(fs)
    check("9 elaborating sections corpus-wide, 8 grounded BEFORE and 1 after",
          tot == {"grounded_before": 8, "grounded_after": 1, "ungrounded": 0},
          tot)
    check("...and the one grounded AFTER is not charged: `THE PRAISE OF "
          "MORAG` opens on a siubhal because the page prints its first "
          "movement with NO heading at all",
          found == 0, found)

    # THE PLANTED DEFECT. A song whose siubhal varies an urlar it never has.
    tmp = tempfile.mkdtemp(prefix="grid_elab_")
    path = os.path.join(tmp, "eng_planted_elab.txt")
    # two titles and two sung lines, drawn under one tag
    title1, title2, line1, line2 = _drawn(
        "test_the_elaboration_pointer_and_the_rank_that_was_refused", 4)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# lang: eng\n\n--- TITLE: {title1}\n"
                f"[SIUBHAL]\n[VERSE 1]\n{line1}\n")
    song = _G.read_marked_songs(path)[0]
    fs, c = _G.elaboration_findings(song)
    check("a siubhal with no urlar anywhere in the song IS reported",
          len(fs) == 1 and fs[0].code == "ELABORATION_UNGROUNDED",
          [(x.code, x.message) for x in fs])
    # SEVERITY IS THE CONSUMER'S, and asserting it here would be asserting a
    # field this object does not have. The first draft of this check read
    # `fs[0].severity == "note"`; `GridFinding` is `code`/`message`/
    # `evidence`, so it raised rather than passing — which is the good
    # outcome, and the pin is on what the object DOES carry.
    check("it carries a message and evidence, so a reader is told what the "
          "claim was and why it is false — an empty evidence string under a "
          "finding is a verdict with no reason",
          fs and fs[0].message and fs[0].evidence,
          fs and (fs[0].message, fs[0].evidence[:40]))
    check("the counts say ungrounded 1 and nothing else",
          c == {"grounded_before": 0, "grounded_after": 0, "ungrounded": 1}, c)

    # THE CONTROL: add the ground and the finding goes away.
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# lang: eng\n\n--- TITLE: {title2}\n"
                f"[URLAR]\n[VERSE 1]\n{line2}\n"
                f"[SIUBHAL]\n[VERSE 2]\n{line1}\n")
    fs2, c2 = _G.elaboration_findings(_G.read_marked_songs(path)[0])
    check("with the urlar present the finding is gone and the count moves to "
          "grounded_before",
          not fs2 and c2["grounded_before"] == 1, (fs2, c2))


def test_the_section_coordinate_is_supplied():
    """`MISSING.md` M-39. `relations.build_stream` has taken `sections=`
    since it was written, `Unit.section` is populated from it, two Placement
    kinds read it — and nobody ever passed one. This is the supply, and it
    lives here because this module owns the mark vocabulary."""
    print("\n·  M-39 — the section coordinate, supplied")
    # five sung lines, drawn under one tag, none of which is itself one of
    # the marker words the stream must keep out
    l1, l2, l3, l4, l5 = _drawn("test_the_section_coordinate_is_supplied", 5,
                                words="3-6", avoid=MARKER_WORDS)
    raw = ["[VERSE 1]", l1, l2,
           "[CHORUS]", l3, l4,
           "[VERSE 2]", l5]
    sec, status = _G.sections_from_marks(raw, "eng")
    check("a marker line is labelled so a caller can exclude it",
          status[0] == _G.SECTION_MARKER_STATUS and status[1] == "",
          status[:2])
    check("every line carries its section, and the identity is PER "
          "OCCURRENCE — a second [VERSE] is a different section, which is "
          "what the placement predicates ask",
          (sec[1], sec[4], sec[7]) == ("VERSE#0", "CHORUS#1", "VERSE#2"),
          (sec[1], sec[4], sec[7]))
    # DRAWN 2026-12-10 (typed words, round 3): ~~["a", "[VERSE 1]", "b"]~~
    # and the refused mark's ~~"a"~~ below are this test's drawn lines.
    check("lines before the first mark are UNDECLARED, not guessed",
          _G.sections_from_marks([l1, "[VERSE 1]", l2], "eng")[0][0]
          == "")
    cen = _G.section_census(raw, "eng")
    check("the census counts marks and functions from the DECLARED table",
          cen["marks"] == 3 and cen["functions"] == {"verse": 2, "chorus": 1},
          cen)
    # A MARK THIS LANGUAGE REFUSES IS KEPT APART, never dropped and never
    # accepted (doctrine 79) -- BAYT is Persian and MARK_REFUSED says so.
    ref = _G.section_census(["[BAYT 1]", l1], "eng")
    check("a mark another tradition owns is REFUSED and counted apart, not "
          "silently accepted as an English section function",
          ref["refused"] == {"BAYT": 1} and ref["functions"] == {}, ref)
    check("...and it still gets a section identity, so the line is not "
          "orphaned by the refusal",
          _G.sections_from_marks(["[BAYT 1]", l1], "eng")[0][1] == "BAYT#0")
    # END TO END: the coordinate reaches the two predicates that read it.
    from quality import relations as _R
    import lyric_harness as _LH
    phon = _LH._phonology_or_refuse("eng")
    st = _R.build_stream(raw, phon, sections=sec, line_status=status,
                         exclude_status=(_G.SECTION_MARKER_STATUS,))
    check("the marker is OUT of the token stream — unfiltered it becomes the "
          "WORD `CHORUS` and can stand in a `repetition`",
          "CHORUS" not in [u.token_text for u in st.units]
          and "VERSE" not in [u.token_text for u in st.units])
    check("...and the loss is RECORDED, not silent",
          [e[2] for e in st.excluded_lines]
          == ["[VERSE 1]", "[CHORUS]", "[VERSE 2]"],
          st.excluded_lines)
    check("Unit.section is real for the first time",
          len({u.section for u in st.units}) == 3,
          sorted({u.section for u in st.units}))
    a = _R.Span(idx=(0,), anchor_pos=0, direction=1, unit="token")
    b = _R.Span(idx=(len(st.units) - 1,), anchor_pos=0, direction=1,
                unit="token")
    same = _R.Placement(kind="same_section", args=(), polarity=True,
                        requires=()).holds(a, b, st)
    diff = _R.Placement(kind="different_sections", args=(), polarity=True,
                        requires=()).holds(a, b, st)
    check("the two predicates ANSWER, and answer differently — against the "
          "historical all-`\"\"` stream one was always True and the other "
          "always False", (same, diff) == (False, True), (same, diff))
    st0 = _R.build_stream(raw, phon)
    a0 = _R.Span(idx=(0,), anchor_pos=0, direction=1, unit="token")
    b0 = _R.Span(idx=(len(st0.units) - 1,), anchor_pos=0, direction=1,
                 unit="token")
    check("...and WITHOUT the supply they still collapse, which is the "
          "defect this pins rather than a second passing case",
          _R.Placement(kind="different_sections", args=(), polarity=True,
                       requires=()).holds(a0, b0, st0) is False)


def test_the_stanza_ground_is_printed_or_refused():
    """`MISSING.md` M-39, the second half.  A stanza frame that no text
    supplied and a stanza frame of one must not be the same vector."""
    print("\nM-39: the stanza ground is READ FROM THE PAGE, or REFUSED")
    import quality.relations as _R
    import quality.relations_null as _N

    # -- the table answers a question of its own, and not `MARK_FUNCTION`'s.
    check("BAYT/SLOKA/PANTUN are NOT section functions and DO open a group",
          all(_G.ingest_mark(m, lg)[2] == ""
              and _G.MARK_OPENS_GROUP[_G.ingest_mark(m, lg)[0]] is True
              for m, lg in (("BAYT 1", "fas"), ("SLOKA", "san"),
                            ("PANTUN ABAB", "msa"))),
          "each refusal says in its own words that the mark is a couplet-, "
          "stanza- or quatrain-unit; reading MARK_FUNCTION as the group table "
          "would have dropped all three")
    check("RADIF is a rhyme device and opens NOTHING",
          _G.MARK_OPENS_GROUP["RADIF"] is False,
          "'not a span of the song. It has no bars and no return.'")
    # Three sung lines, drawn under this test's tag. DRAWN 2026-12-10
    # (typed words, round 3): the PART probe's ~~"a"~~ is the first of them.
    l1, l2, l3 = _drawn("test_the_stanza_ground_is_printed_or_refused", 3)
    check("PART is ABSENT rather than guessed, so a fin text carrying it "
          "refuses its ground WHOLE",
          "PART" not in _G.MARK_OPENS_GROUP
          and _G.stanza_ground([f"[PART: {_voice_label()}]", l1], "fin")
          == (None, "none", ("PART",)))

    # -- the three outcomes, and the middle one is the whole entry.
    marked = ["[VERSE 1]", l1, l2, "", "[CHORUS]", l3]
    st, src, ref = _G.stanza_ground(marked, "eng")
    check("a marked text grounds, and the mark and the blank line agree",
          (st, src, ref) == ([0, 0, 0, 0, 1, 1], "printed_breaks", ()))
    check("a text printing NO break of any kind supplies NO ground — it does "
          "NOT supply one stanza",
          _G.stanza_ground([l1, l2], "eng") == (None, "none", ()))
    check("stanzas_from_sections maps a section vector to group indices",
          _G.stanzas_from_sections(["", "V#0", "V#0", "C#1"]) == [0, 1, 1, 2])

    # -- and the panel, which is where the collapse was measured.
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    grounds = {}
    for sl in _N.PANEL:
        lines, stanzas, src, refused, refusal = sl.read_grounded(root)
        if refusal is not None:
            continue
        check("%s: the grounded reader returns the SAME lines as the plain "
              "one" % sl.name,
              lines == _N.READERS[sl.reader](os.path.join(root, sl.path),
                                             sl.limit),
              "one walk, not two — a parallel function mirroring the drop "
              "rule would be a second implementation of one question")
        grounds[sl.name] = (src, None if stanzas is None
                            else len(set(stanzas)))
    check("seven of nine panel slices carry a printed ground, and fin/cym "
          "carry none",
          grounds == {"eng": ("printed_breaks", 7),
                      "fin": ("none", None), "cym": ("none", None),
                      "cym_cynghanedd": ("printed_breaks", 1),
                      "non": ("printed_breaks", 5),
                      "san": ("printed_verse_number", 14),
                      "msa": ("printed_breaks", 10),
                      "ltc": ("printed_breaks", 10),
                      "fas": ("printed_breaks", 7)},
          "%s" % grounds)

    # -- the consequence, on the schema that sits second in the admissible set
    from quality.phonology import get as _get_phon
    sl = {x.name: x for x in _N.PANEL}["eng"]
    lines, stanzas, _s, _r, _x = sl.read_grounded(root)
    phon = _get_phon("eng")
    toks = [_R.tokenise(l) for l in lines if l.strip()]
    # 2026-10-30: counted True instances only (30 True, 0 undecided). Since
    # M-322 the poem's -oor/-ore end words carry
    # rhotic, non-rhotic and FORCE readings, read independently per token,
    # so the same 30 pairs are undecided; the claim is about the FRAME (what
    # the stanza ground admits), so it counts the pairs the judge keeps.
    def _inst(ground):
        st = _N._stream_of(toks, phon, "eng", sl.prepare(), ground)
        out = _R.realise(_R.REGISTRY["monorhyme / leash"], st,
                         keep=("true", "none"))
        return (out.capability if isinstance(out, _R.Refusal)
                else sum(1 for i in out if i.verdict is not False))
    check("monorhyme/leash on Poe: 30 instances inside the printed stanzas",
          _inst(stanzas) == 30,
          "it read 268 over one 40-line block — a leash is a run of ONE rhyme "
          "sound inside ONE stanza, and 238 of those pairs no leash contains")
    check("...and with NO ground declared it REFUSES, naming the frame",
          _inst(None) == "stanza",
          "the refusal is the point: an instrument that never looked and one "
          "that looked and found nothing must not print the same thing")


def test_the_cli_reads_the_marks_it_used_to_delete():
    """`MISSING.md` M-39, the piece the stanza commit left open.

    The entry names the asymmetry in one sentence: *"The CLI grounds on BLANK
    LINES only -- `is_apparatus_line` has already dropped the `[VERSE n]` rows
    by the time `build_stream` is called, so a lyric that marks its sections
    and prints no blank line still refuses there. The panel reads both because
    its readers see the marks; the CLI does not."*  `lyric_harness.
    relation_ground` is the supply, and this pins it end to end BECAUSE the
    vocabulary it reads -- `SECTION_MARK`, `MARK_OPENS_GROUP`,
    `GROUP_BREAK_PREFIX` -- is this module's.

    EVERY POSITIVE CHECK BELOW HAS A CONTROL, because a positive-only suite
    cannot find a rule that is too permissive: each one is run a second time
    against the reader as it was (`is_apparatus_line` then `stanzas=None`) or
    against a stream built with the argument withheld, and the control asserts
    the COLLAPSE. Delete the supply and the controls pass while the positives
    fail, which is the pair that makes this a regression rather than a
    snapshot.
    """
    print("\n·  M-39 — the CLI reads the marks it used to delete")
    import lyric_harness as _LH
    from quality import relations as _R

    phon = _LH._phonology_or_refuse("eng")

    def _stream(g):
        return _R.build_stream(g.lines, phon, sections=g.sections,
                               stanzas=g.stanzas,
                               stanza_source=g.stanza_source,
                               line_status=g.line_status,
                               exclude_status=g.exclude_status)

    def _old(text):
        """The reader as it was: apparatus deleted, blank lines the only
        ground. This is the defect, kept runnable so the pins below are a
        DIFFERENCE and not a snapshot."""
        raw = [l.rstrip() for l in text if not _LH.is_apparatus_line(l)]
        return _R.build_stream(raw, phon, stanzas=None)

    # -- 1. what carries a coordinate is KEPT; what carries none is dropped.
    # a title and the sung lines of every text in this test, drawn under one
    # tag: fifteen lines, none of which is itself one of the marker words
    (title, n1, n2, n3, n4, p1, p2, p3, p4, m1, m2, m3, m4, f1, f2,
     ) = _drawn("test_the_cli_reads_the_marks_it_used_to_delete", 15,
                words="3-6", avoid=MARKER_WORDS, readable=True)
    text = ["# author: nobody", f"--- TITLE: {title}", "[VERSE 1]",
            n1, n2, "[CHORUS]", n3, n4,
            "[Exeunt."]
    g = _LH.relation_ground(text, "eng")
    check("the `[MARK]` and `---` rows are KEPT in the line vector and the "
          "`#` comment and the unclosed bracket are dropped",
          (g.marks, g.breaks, g.dropped) == (2, 1, 2)
          and g.lines == [f"--- TITLE: {title}", "[VERSE 1]", n1,
                          n2, "[CHORUS]", n3, n4],
          (g.marks, g.breaks, g.dropped, g.lines))
    check("...and each kept row carries the status that keeps it out of the "
          "token stream, which is what `exclude_status` reads",
          g.line_status == (_LH.SONG_BREAK_STATUS, _G.SECTION_MARKER_STATUS,
                            "", "", _G.SECTION_MARKER_STATUS, "", "")
          and g.exclude_status == (_G.SECTION_MARKER_STATUS,
                                   _LH.SONG_BREAK_STATUS),
          g.line_status)
    check("a `#` header block is dropped rather than kept-and-excluded, "
          "because `stanza_ground` reads any line it cannot classify as "
          "CONTENT and nine lines of `# author:` would become a stanza",
          "# author: nobody" not in g.lines)

    # -- 2. THE SENTENCE M-39 WROTE: marks, no blank line, and it grounds.
    st = _stream(g)
    check("a lyric that marks its sections and prints NO blank line now "
          "grounds on its own marks",
          (st.frames.stanza_source, st.supply("stanza").state,
           st.supply("stanza").n) == ("printed_breaks", "present", 2),
          (st.frames.stanza_source, st.supply("stanza")))
    sto = _old(text)
    check("CONTROL — the reader as it was supplies NO ground for the same "
          "text, which is the refusal M-39 recorded at this seam",
          (sto.frames.stanza_source, sto.supply("stanza").state)
          == ("none", "absent"),
          (sto.frames.stanza_source, sto.supply("stanza")))

    # -- 3. `Unit.section` reaches production, and both predicates answer.
    check("Unit.section is populated by a PRODUCTION caller for the first "
          "time — `sections=` had zero callers anywhere when M-39 was filed",
          sorted({u.section for u in st.units})
          == ["CHORUS#1", "VERSE#0"],
          sorted({u.section for u in st.units}))
    a = _R.Span(idx=(0,), anchor_pos=0, direction=1, unit="token")
    b = _R.Span(idx=(len(st.units) - 1,), anchor_pos=0, direction=1,
                unit="token")
    ans = (_R.Placement(kind="same_section", args=(), polarity=True,
                        requires=()).holds(a, b, st),
           _R.Placement(kind="different_sections", args=(), polarity=True,
                        requires=()).holds(a, b, st))
    check("the two placement predicates ANSWER, and answer differently",
          ans == (False, True), ans)
    bare = _R.build_stream(g.lines, phon, stanzas=g.stanzas,
                           stanza_source=g.stanza_source,
                           line_status=g.line_status,
                           exclude_status=g.exclude_status)
    b0 = _R.Span(idx=(len(bare.units) - 1,), anchor_pos=0, direction=1,
                 unit="token")
    ctl = (_R.Placement(kind="same_section", args=(), polarity=True,
                        requires=()).holds(a, b0, bare),
           _R.Placement(kind="different_sections", args=(), polarity=True,
                        requires=()).holds(a, b0, bare))
    check("CONTROL — withhold `sections=` and they collapse again, one "
          "always True and the other always False over an all-`\"\"` stream",
          len({u.section for u in bare.units}) == 1 and ctl == (True, False),
          ctl)

    # -- 4. the kept rows are POINTERS, not verse. M-39's latent half: an
    #       unfiltered `[CHORUS]` tokenises to the WORD `CHORUS`, and two of
    #       them stand in a `repetition`.
    check("a kept marker contributes NO units — the mark never becomes a word",
          not {"CHORUS", "VERSE", "TITLE"} & {u.token_text for u in st.units})
    check("...and the loss is RECORDED rather than silent",
          [e[2] for e in st.excluded_lines]
          == [f"--- TITLE: {title}", "[VERSE 1]", "[CHORUS]"],
          st.excluded_lines)
    loose = _R.build_stream(g.lines, phon, sections=g.sections)
    check("CONTROL — hand the same lines over with no `exclude_status` and "
          "the marker IS a word, which is the defect the status exists for",
          "CHORUS" in {u.token_text for u in loose.units})

    # -- 5. AN UNDECLARED MARK REFUSES THE GROUND WHOLE, and the blank lines
    #       are NOT substituted for it.
    # The drawn draft of the bar-grid blueprint above, in the layout of the
    # example lyric this block used to open: a `[name]` mark over each of
    # its seven sections and a blank line between them.
    fixture = SONG_TEXT
    ftext = [l.rstrip() for l in _LH.read_lyric_text(fixture).splitlines()]
    fg = _LH.relation_ground(ftext, "eng")
    check("this repo's own example lyric prints three marks "
          "`MARK_OPENS_GROUP` does not declare, and the ground goes WHOLE",
          fg.refused_marks == ("BRIDGE", "OUTRO", "PRE")
          and fg.stanza_source == "none",
          (fg.refused_marks, fg.stanza_source))
    check("CONTROL — the blank lines WOULD have supplied seven groups, and "
          "they are deliberately not asked: a ground refused on the marks "
          "must not be answered by a different instrument (doctrine 45)",
          len(set(_R.stanzas_from_blank_lines(fg.lines))) == 7,
          "if this ever reads 1 the control has stopped controlling")
    fst = _stream(fg)
    check("...so `supply('stanza')` is ABSENT and a stanza-framed schema "
          "REFUSES, naming the frame",
          fst.supply("stanza").state == "absent"
          and getattr(_R.realise(_R.REGISTRY["monorhyme / leash"], fst),
                      "capability", None) == "stanza",
          str(fst.supply("stanza")))
    check("...while the SECTION coordinate still stands — a mark this table "
          "cannot group is still a printed section identity",
          len({u.section for u in fst.units}) == 7,
          sorted({u.section for u in fst.units}))

    # -- 6. THE FALLBACK IS VISIBLE, which is the whole of `stanza_source`.
    #
    #    And it is NARROWER than it looks, which is worth pinning: a text with
    #    no marks at all still goes through `stanza_ground`, because that
    #    function reads the blank line and the `---` row as well as the mark.
    #    So the unmarked-and-stanza'd case is a GROUND (`printed_breaks`), not
    #    a fallback, and `relation_ground` declares nothing (`stanza_source ==
    #    ""`) only where the page printed no break of any kind.
    plain = _LH.relation_ground([p1, p2, "", p3, p4])
    check("no `[MARK]` at all is still a GROUND where the page prints its "
          "stanzas — `stanza_ground` reads the blank line too",
          (plain.stanza_source, plain.marks) == ("printed_breaks", 0)
          and _stream(plain).supply("stanza").n == 2,
          (plain.stanza_source, str(_stream(plain).supply("stanza"))))
    bare2 = _LH.relation_ground([p1, p2])
    check("a page printing no break of any kind supplies NO ground, and the "
          "fallback names it `none` rather than one stanza",
          bare2.stanza_source == ""
          and _stream(bare2).frames.stanza_source == "none"
          and _stream(bare2).supply("stanza").state == "absent")
    # THE ONE PLACE THE TWO DERIVATIONS DISAGREE, PINNED SO IT IS NOT A
    # SURPRISE LATER.  `stanza_ground` requires a break to have SEPARATED
    # something; `build_stream`'s own rule counts any blank line in the text
    # as evidence.  A lyric whose only blank line is a trailing one therefore
    # falls back to `blank_lines` over an all-zero vector -- one stanza,
    # `present`.  That is `relations.build_stream`'s ruling and not this
    # reader's, it is unchanged by M-39's second half, and it is recorded
    # here rather than worked around from the caller (doctrine 20).
    edge = _LH.relation_ground([p1, p2, ""])
    check("RESIDUE — a trailing blank line alone: this reader declares "
          "nothing, and `build_stream`'s derivation calls it `blank_lines` "
          "with ONE stanza. Unchanged behaviour, named so it is visible",
          edge.stanza_source == ""
          and (_stream(edge).frames.stanza_source,
               _stream(edge).supply("stanza").n) == ("blank_lines", 1),
          "`stanza_ground` alone would have said `none` here; the difference "
          "belongs to relations.py's rule, which this cell does not own")

    # -- 7. Real corpus seam: compare the SAME reading policy on both
    # readers. H07 now preserves CMU ambiguity, so a historical unit-count
    # literal does not test section-marker preservation.
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(root, "corpus", "song", "eng_american_a_g_knight.txt")
    ctext = [l.rstrip() for l in _LH.read_lyric_text(path).splitlines()]
    cg = _LH.relation_ground(ctext, "eng")
    cst, cold = _stream(cg), _old(ctext)
    check("printed eight marks supply eight sections and stanzas",
          (cg.marks, len({u.section for u in cst.units}), cst.supply("stanza").n)
          == (8, 8, 8), (cg.marks, cst.supply("stanza")))
    check("the old reader supplied one stanza; preserving markers leaves the same phonology units",
          (cold.frames.stanza_source, cold.supply("stanza").n) == ("blank_lines", 1)
          and [u.syl for u in cst.units] == [u.syl for u in cold.units],
          (len(cst.units), len(cold.units), cold.supply("stanza")))

    leash = _R.REGISTRY["monorhyme / leash"]
    def complete_leashes(st):
        out = _R.assemble(leash, _R.realise(leash, st), st)
        assert not isinstance(out, _R.Refusal)
        return [(frame, edges) for frame, edges, verdict in out if verdict is True]
    bad = []
    for st in (cst, cold):
        for frame, edges in complete_leashes(st):
            covered = {st.units[e.a.head()].line for e in edges} | {st.units[e.b.head()].line for e in edges}
            if covered != _R._forall_population(leash, frame, st):
                bad.append((frame, covered))
    check("every reported leash covers its complete declared stanza; partial edges cannot certify one",
          not bad, bad)

    def inventory(st):
        found, refused = set(), set()
        for name, sch in _R.all_schemas().items():
            out = _R.assemble(sch, _R.realise(sch, st), st)
            if isinstance(out, _R.Refusal):
                refused.add(name)
            # True or undecided (2026-10-30: True only). Since M-322 accent
            # alternates leave pairs undecided that a different line grid can
            # tip either way; this check is about which schemas READ the
            # frame, so a schema kept on the same evidence counts once.
            elif any(verdict is not False for _,_,verdict in out):
                found.add(name)
        return found, refused
    marked, old, absent = inventory(cst), inventory(cold), inventory(fst)
    # REPOINTED 2026-09-24: #375 (the N-relation model, b42287af) gave the
    # three sain figures EXECUTABLE token-member bindings —
    # `relations.TOKEN_MEMBER_SHAPES`, judged per line by `_token_figures` —
    # so they are no longer unbound and are JUDGED on every fixture (two of
    # them are found on the marked/old readers of the Knight lyric). The
    # only unbound template left is the 平仄 one, which reads a pattern only
    # `declare_tonal_template` supplies, and none of these fixtures declares
    # one. superseded: unsupported = {sain, sain gadwynog, sain lafarog,
    # 平仄 tonal template} (#319). Two-sided: the sain family must now be
    # OUT of every refusal set, so a regression that unbinds them fails.
    unsupported = {"平仄 tonal template"}
    bound_sain = set(_R.TOKEN_MEMBER_SHAPES)
    check("full figure findings and refusals are disjoint, and unbound templates refuse in every fixture",
          all(not found & refused and unsupported <= refused
              and not bound_sain & refused
              for found, refused in (marked, old, absent)),
          [(len(found),len(refused)) for found,refused in (marked,old,absent)])
    frame_sensitive = {name for name, sch in _R.all_schemas().items()
                       if "stanza" in sch.capabilities() or "section" in sch.capabilities()}
    changed = (marked[0] ^ old[0]) | (marked[1] ^ old[1])

    # A kept mark row also separates the two lines it stands between, so a
    # schema that pairs ADJACENT lines (linked rhyme, cross rhyme) can change
    # without reading a frame. Allowed only where every instance one reader
    # keeps and the other drops joins two lines a printed mark separates.
    # 2026-10-30: this used to be `changed <= frame_sensitive` alone; on the
    # base tree it passed because no adjacency schema held across a mark.
    # Since M-322 accent alternates leave linked rhyme undecided on
    # chorus-end/verse-start, a pair the marked reader correctly splits.
    marks_between = set()
    kept_rows = [k for k, l in enumerate(ctext) if not _LH.is_apparatus_line(l)]
    for i in range(len(kept_rows) - 1):
        if any(_LH.is_apparatus_line(ctext[k])
               for k in range(kept_rows[i] + 1, kept_rows[i + 1])):
            marks_between.add((ctext[kept_rows[i]].strip(),
                               ctext[kept_rows[i + 1]].strip()))

    def kept_pairs(name, st):
        out = _R.realise(_R.all_schemas()[name], st)
        if isinstance(out, _R.Refusal):
            return None
        text = st.text_lines
        return {(text[st.units[i.a.head()].line].strip(),
                 text[st.units[i.b.head()].line].strip())
                for i in out if i.verdict is not False}

    def across_marks_only(name):
        a, b = kept_pairs(name, cst), kept_pairs(name, cold)
        return (a is not None and b is not None
                and all(tuple(sorted(p)) in {tuple(sorted(q))
                                             for q in marks_between}
                        for p in a ^ b))
    unexplained = sorted(n for n in changed - frame_sensitive
                         if not across_marks_only(n))
    check("retaining only the section marks can change only frame-sensitive "
          "schemas, or an adjacency schema on the lines a mark separates",
          not unexplained, (sorted(changed), unexplained))
    check("when stanza marks are refused, every stanza-dependent schema refuses",
          frame_sensitive <= absent[1], sorted(frame_sensitive - absent[1]))

    # -- 8. THE CALL SITE, and not only the function. Everything above builds
    #    its own stream from `relation_ground`, so it would all still pass
    #    with the verb reverted to `build_stream(raw, phon, stanzas=None)`.
    #    This runs the verb and reads what it says, which is the only check
    #    here that fails if the SUPPLY is dropped from the caller.
    import subprocess
    d = tempfile.mkdtemp()
    try:
        marked = os.path.join(d, "marked.txt")
        with open(marked, "w", encoding="utf-8") as fh:
            fh.write(f"[VERSE 1]\n{m1}\n{m2}\n"
                     f"[CHORUS]\n{m3}\n{m4}\n")
        p = subprocess.run([sys.executable, "lyric_harness.py", "relations",
                            marked], cwd=root, capture_output=True, text=True,
                           timeout=900)
        check("the VERB grounds on the page and says so — this is the check "
              "that fails if `sections=`/`stanzas=` are dropped from the "
              "call site while `relation_ground` keeps working",
              p.returncode == 0
              and "stanza ground: printed_breaks" in p.stdout
              and "2 distinct stanza(s)" in p.stdout
              and "2 distinct Unit.section over the units" in p.stdout,
              (p.returncode,
               [l for l in p.stdout.splitlines()
                if "stanza ground" in l or "section coordinate" in l][:2]))
        plainf = os.path.join(d, "plain.txt")
        with open(plainf, "w", encoding="utf-8") as fh:
            fh.write(f"{f1}\n{f2}\n")
        p2 = subprocess.run([sys.executable, "lyric_harness.py", "relations",
                             plainf], cwd=root, capture_output=True,
                            text=True, timeout=900)
        check("CONTROL — the same verb on a page that declares nothing "
              "reports NO ground and names the fallback, so the two runs are "
              "distinguishable in the output and not only in the code",
              p2.returncode == 0
              and "stanza ground: none" in p2.stdout
              and "FALLBACK" in p2.stdout
              and "0 [MARK] row(s)" in p2.stdout,
              [l for l in p2.stdout.splitlines() if "stanza ground" in l][:1])
    finally:
        shutil.rmtree(d, ignore_errors=True)




def _lock_song(section_lines, bars=None):
    """A song of `section_lines` sections, one bar per line unless `bars` says
    otherwise — so a section's bar span always covers its own lines. A fixture
    that makes a long section look short would answer the WEIGHTING question
    with an arithmetic accident, which is what the first draft of this helper
    did (an 18-line section declared 4 bars read back as 4 lines)."""
    secs, lines, bar = [], [], 1
    for i, k in enumerate(section_lines):
        nm = "S%d" % (i + 1)
        nb = k if bars is None else bars[i]
        secs.append(Section(name=nm, bars=nb, start_bar=bar,
                            meter=Meter(4, 4, groups=())))
        for j in range(k):
            lines.append(Line(f"{nm}.{j}", bar=bar + j,
                              beat=F(1), duration=F(4), section=nm))
        bar += nb
    return Song(title="t", sections=tuple(secs), lines=tuple(lines))


def test_one_short_section_no_longer_silences_the_locks():
    print("\n27. M-75 — a lock is a property of the song's MASS, so a free "
          "token cannot buy silence")
    # THE OWNER'S ANECDOTE, VERBATIM: "I've seen this system say something to
    # the order of 'oh I can't use only quatrains' and then immediately it
    # made all quatrains and ended with a 2 line outro which, technically
    # satisfied it but that's blatantly just gaming the system."
    #
    # Every lock fired on a FRACTION OF SECTIONS, so appending one section
    # moved the denominator by 1/n and silenced it for every song of fewer
    # than ten sections. The statistic was wrong IN KIND, not in its
    # threshold: 0.90 stays exactly where it was, and retuning it would only
    # move the duck from one section to two (doctrine 58).
    def fires(shape, code="QUATRAIN_LOCK", bars=None):
        return code in {f.code for f in stanza_lock(_lock_song(shape, bars))}

    def u4(shape):
        return uniformity(_lock_song(shape))["four_lines_per_section"]

    check("the cliche itself still fires — the repair must not cost the "
          "check its original subject", fires([4] * 6), f"{u4([4] * 6):.3f}")
    check("AND THE OWNER'S SENTENCE FIRES NOW: five quatrains and a two-line "
          "outro is 20 of 22 lines in quatrains, where by section count it "
          "was 5 of 6 and silent",
          fires([4] * 5 + [2]), f"{u4([4] * 5 + [2]):.3f} against 0.833 by "
          f"section count")
    varied = [4, 4, 4, 6, 8, 2, 5, 7, 3, 9, 10, 11]
    check("a genuinely varied form is still SILENT, so the repair did not "
          "buy its reach by charging everything",
          not fires(varied), f"{u4(varied):.3f}")
    check("...and neither does a song whose off-modal section is REAL — two "
          "quatrains beside an eighteen-line section is a form with a shape "
          "of its own, which is what `SECTION_LENGTH_LOCKED`'s own message "
          "asks for", not fires([4, 4, 18]), f"{u4([4, 4, 18]):.3f}")
    # WHAT THE DUCK COSTS NOW, stated rather than claimed away (doctrine 22).
    # It is NOT un-duckable and must never be described as such: at threshold
    # t, silencing k sections of length L needs an appended section longer
    # than kL(1-t)/t — a NINTH of the song at the declared 0.90. What changed
    # is that the price went from a CONSTANT (one section, any size, in any
    # song under ten sections) to a SHARE of the song.
    check("the duck still exists and its price is DERIVED from the declared "
          "threshold: a three-line tag on five quatrains does silence it, "
          "because 3 of 23 lines is more than the ninth that (1-0.90)/0.90 "
          "asks for — and at that size the form has begun to have a shape",
          not fires([4] * 5 + [3]), f"{u4([4] * 5 + [3]):.3f}")
    # THE MUTATION: put the section-count denominator back and the owner's
    # sentence must go quiet again. Without this the checks above read
    # exactly like a suite that would pass against the defect — which is
    # precisely what the whole of this file did before it was written.
    real = uniformity

    def by_section_count(song):
        u = dict(real(song))
        counts = [len(song.lines_in(s)) for s in song.sections]
        u["four_lines_per_section"] = (
            sum(1 for c in counts if c == 4) / len(counts)) if counts else 0.0
        return u

    import quality.grid as _GR
    try:
        _GR.uniformity = by_section_count
        ducked, still = fires([4] * 5 + [2]), fires([4] * 6)
    finally:
        _GR.uniformity = real
    check("weighting by SECTION COUNT instead of by line mass puts the duck "
          "back — the owner's shape goes silent while the plain cliche still "
          "fires, which is the exact asymmetry M-75 names",
          not ducked and still,
          f"5 quatrains + outro fires: {ducked}, 6 quatrains: {still}")
    check("...and the restoration held", fires([4] * 5 + [2]))
    # AND THE METRIC LOCKS TAKE THE SAME REPAIR, weighted by BARS rather than
    # lines, because a metric lock is about bars. Found on a written fixture
    # this repo then carried rather than constructed: its blueprint was
    # 24/8/24/8 bars of 4/4 plus a ONE-BAR outro, and that single bar — 1 of
    # 65 — was worth a fifth of a section-count statistic and silenced
    # METER_LOCKED entirely. The shape is built here from its bar counts.
    metric = _lock_song([12, 8, 12, 8, 1], bars=[24, 8, 24, 8, 1])
    check("a one-bar tag no longer silences METER_LOCKED on a 65-bar song: "
          "64 of 65 bars are a multiple of four where 4 of 5 sections was "
          "0.800",
          "METER_LOCKED" in {f.code for f in stanza_lock(metric)},
          f"{uniformity(metric)['bars_multiple_of_four']:.3f}")
    check("...and the two statistics that were ALREADY per-line stop being "
          "exceptions and become instances of one rule — every uniformity "
          "measure is a share of the mass it is about, and the channel set "
          "is unmoved", set(uniformity(metric)) == CHANNELS,
          f"{len(CHANNELS)} channels")


def test_the_voice_is_a_carried_coordinate():
    """§36 — M-52's close (2026-08-28): `[PART: X]` is a VOICE, carried on
    `Block.voice` and read by `section_census` — WHO sings, never what the
    span is for. And `[PATTER]` reaches the vocabulary's 22nd function
    through `MARK_FUNCTION`, entered on its printed Ruddigore witness."""
    print("\n36. the voice coordinate, and the 22nd function "
          "(M-52, 2026-08-28)")
    import os as _os
    KANT = _os.path.join(_os.path.dirname(__file__), "..",
                         "corpus", "song", "fin_kanteletar.txt")
    GILB = _os.path.join(_os.path.dirname(__file__), "..",
                         "corpus", "song", "eng_hall_ws_gilbert.txt")
    songs = _G.read_marked_songs(KANT)
    voiced = [b for s in songs for b in s.blocks if b.voice]
    check("Lönnrot's antiphonal part labels ride `Block.voice` — the "
          "label holds from its `[PART: X]` mark to the next one",
          len(voiced) > 100
          and any(b.base == "VERSE" and b.voice == _voice_label()
                  for b in voiced))
    wed = next(s for s in songs
               if any(b.base == "PART" for b in s.blocks))
    seq = [(b.base, b.voice) for b in wed.blocks[:4]]
    check("...and the alternation reads exactly as printed: each PART "
          "mark re-voices the blocks that follow it",
          seq[0][1] != seq[2][1] and seq[1][1] == seq[0][1]
          and seq[3][1] == seq[2][1], repr(seq))
    check("a new `--- TITLE:` inherits NOBODY's voice — no song opens "
          "with a voice unless its own first mark declares one",
          not any(s.blocks and s.blocks[0].voice
                  and s.blocks[0].base != "PART" for s in songs))
    check("the PART block itself keeps its function-refusal — a voice "
          "is still not a section function, and no block count moved",
          all(b.refusal is not None for s in songs for b in s.blocks
              if b.base == "PART"))
    cen = _G.section_census(
        open(KANT, encoding="utf-8").read().splitlines(), "fin")
    check("`section_census` reports the voices as their own key, beside "
          "— never inside — the refused count (doctrine 79); an English "
          "file that prints no parts reports none. Deleting the PART "
          "branch empties this dict, which is the mutation that kills "
          "this section",
          cen["voices"].get(_voice_label(), 0) > 10
          and len(cen["voices"]) == 13
          and _G.section_census(
              open(GILB, encoding="utf-8").read().splitlines(),
              "eng")["voices"] == {})
    gsongs = _G.read_marked_songs(GILB)
    pat = [b for s in gsongs for b in s.blocks if b.base == "PATTER"]
    check("the three [PATTER] blocks reach the declared 22nd function — "
          "no longer refused, and each carries its sung stanza",
          len(pat) == 3 and all(b.function == "patter" for b in pat)
          and all(b.refusal is None for b in pat)
          and all(len(b.lines) >= 8 for b in pat),
          f"{[(b.function, len(b.lines)) for b in pat]}")


def test_tradition_scoped_function_names():
    """M-24: names resolve only inside the declared tradition, end to end."""
    import copy
    from dataclasses import asdict
    from quality import plan as P

    check("qualified and explicit tradition resolution agree",
          _G.as_function(" POPULAR_SONG::BRIDGE ") == "bridge"
          and _G.as_function("bridge", tradition="popular_song") == "bridge")
    check("the break name has a scoped instrumental reading",
          _G.as_function("english_song::break") == "interlude")
    for value, reason in (("sonata::bridge", "connective"),
                          ("sonata::exposition", "tonal"),
                          ("fugue::exposition", "fugal"),
                          ("fugue::stretto", "stretto"),
                          ("opera::stretta", "stretta"),
                          ("haitian_drumming::break", "start/stop")):
        try:
            _G.as_function(value)
        except UnknownFunction as e:
            check(f"{value} gets its OWN reason", reason in str(e))
        else:
            check(f"{value} cannot borrow a lyric function", False)
    for name, tradition in (("bridge", "sonatta"), ("bridge", "fugue"),
                            ("middle-eight", "sonata"), ("stretta", "fugue"),
                            ("stretto", "opera"), ("bridge", ""),
                            ("", "popular_song"), ("bridge", None)):
        check(f"undeclared scoped pair {(tradition, name)} refuses",
              _raises(lambda: _G.resolve_function_name(name, tradition)))
    check("a qualified name cannot contradict an explicit tradition",
          _raises(lambda: _G.as_function("popular_song::bridge", "sonata")))
    check("malformed qualifications cannot turn into bare IDs",
          all(_raises(lambda v=v: _G.as_function(v))
              for v in ("::bridge", "popular_song::", "popular_song::x::bridge")))
    # Reject duplicate (tradition, name), even when the target is unchanged.
    row = _G.FunctionName("test_a", "bridge", "bridge", evidence="test")
    other = _G.FunctionName("test_b", "bridge", "interlude", evidence="test")
    rows = _G._index_function_names([row, other])
    check("identical names in different traditions keep distinct targets",
          rows[("test_a", "bridge")].function == "bridge"
          and rows[("test_b", "bridge")].function == "interlude")
    check("duplicate names cannot win by insertion order",
          _raises(lambda: _G._index_function_names([row, row])))
    check("unsupported targets and ungrounded rows cannot enter the table",
          _raises(lambda: _G._index_function_names([
              _G.FunctionName("test", "x", "invented", evidence="test")]))
          and _raises(lambda: _G._index_function_names([
              _G.FunctionName("test", "x", "bridge")])))
    # Preserve ALL existing aliases and differentiae in the qualified path.
    for (tradition, name), row in _G.SECTION_FUNCTION_NAMES.items():
        if row.function:
            check(f"scoped row {tradition}::{name} retains its contract",
                  _G.as_function(f"{tradition}::{name}")
                  == _G.as_function(row.function))
    qualified = Section("display only", 8,
                        function="popular_song::middle-eight")
    check("qualified specialisation retains and enforces its bar claim",
          qualified.function == "bridge"
          and qualified.specialised_as == "middle-eight"
          and qualified.function_name.tradition == "popular_song"
          and _raises(lambda: Section("x", 9,
                      function="popular_song::middle-eight")))
    check("planner sees the qualified specialisation rather than widening it",
          _G.specialisation_of("popular_song::middle-eight")
          == _G.specialisation_of("middle-eight"))
    for value, reason in (("popular_song::middle-eight", "specialisation"),
                          ("sonata::bridge", "connective")):
        try:
            P.make_plan(0, functions=[value])
        except P.PlanRefused as e:
            check(f"planner refuses {value} with the relevant reason",
                  reason in str(e))
        else:
            check(f"planner must refuse {value}", False)
    bp = {"sections": [{"name": "unrelated", "bars": 8,
                        "function": "popular_song::middle-eight",
                        "meter": {"beats": 4, "unit": 4}}], "lines": []}
    before = copy.deepcopy(bp)
    song, _ = song_from_blueprint(bp)
    profile = _G.function_profile(song)
    check("blueprint keeps input and discloses the resolved name coordinate",
          bp == before and profile["counts"] == {"bridge": 1}
          and profile["function_names"] == [{"section_index": 0,
              "section": "unrelated", "tradition": "popular_song",
              "name": "middle-eight", "function": "bridge",
              "specialised_as": "middle-eight"}])
    # The actual report and CLI use this loader, not a parallel resolver.
    from lyric_harness import _grid_song
    loaded = _grid_song(_G, bp)
    check("the CLI loader carries the same resolution and specialisation",
          asdict(loaded.sections[0]) == asdict(song.sections[0]))
    import json
    import subprocess
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "qualified.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(bp, fh)
        cli = [sys.executable, os.path.join(HERE, "..", "lyric_harness.py"),
               "function", path]
        result = subprocess.run(cli, capture_output=True, text=True)
        check("the actual function CLI discloses the name resolution",
              result.returncode == 0
              and "popular_song::middle-eight -> bridge (middle-eight)" in result.stdout,
              result.stderr)
        result = subprocess.run(cli + ["--function=unrelated:sonata::bridge"],
                                capture_output=True, text=True)
        check("CLI override refuses the sonata reading with exit 2 and its reason",
              result.returncode == 2 and "connective" in result.stdout
              and "Traceback" not in result.stderr, result.stderr)
    bp["sections"][0]["function"] = "sonata::bridge"
    check("blueprint loading blocks the historical false pop-bridge reading",
          _raises(lambda: song_from_blueprint(bp)))
    del bp["sections"][0]["function"]
    bp["sections"][0]["name"] = "popular_song::bridge"
    song, _ = song_from_blueprint(bp)
    check("even a qualified DISPLAY name is never inferred as a function",
          song.sections[0].function == UNDECLARED)


def test_the_report_compares_what_asked_comparisons_lists():
    """THE ONE PLACE THE COMPARED SECTIONS ARE LISTED (2026-11-23).
    `asked_comparisons` builds the three lists `song_function_report`
    compares: the functions asked whether they come back the same, the
    (later, earlier) reprise pairs, and the contrast pairs. The planner's
    stop rows ask it too, so the report must ask nothing it does not list
    and leave out nothing it does. Held on rosters of section functions
    drawn by seed, and on seeded plans of every form the plan verb draws:
    `open`, `verse-chorus` and each catalog form the catalog can build. Every
    pair and every asked function the tables name is reached by some draw,
    so no list is equal only because it is empty.

    THE SINGLE-USE NOTE READS THE SAME LIST (2026-11-23). Which single-use
    functions recurred is listed there too (`single_use_recurred`), and the
    report drops a copy's placement note, which SINGLE_USE_RECURRED states
    already, only for the copies of those functions. The report counts
    recurrence nowhere else: a second count is how the two would drift."""
    print("\n37. the report compares exactly what asked_comparisons lists")
    import ast
    import inspect
    import json
    import random
    import re
    import subprocess
    from collections import Counter
    from quality import plan as _PL
    from quality.grid import (MEASURED_CONTRASTS, POPULAR_SONG,
                              SECTION_FUNCTIONS, asked_comparisons,
                              song_function_report)

    rng = random.Random("asked-comparisons-one-place")
    bank = _drawn_words(rng, 3000).split()

    def drawn_line():
        return " ".join(rng.sample(bank, rng.randint(3, 7)))

    def compared(rep):
        return {"returns": sorted(rep["returns"]),
                "reprises": list(rep["reprises"]),
                "contrasts": list(rep["contrasts"])}

    reached = {"returns": set(), "reprises": set(), "contrasts": set()}
    apart, plan_apart = [], []
    recur_apart, drop_apart, dropped_on = [], [], []

    def hold(where, song, hooks=(), plan=None):
        listed = asked_comparisons([s.function for s in song.sections])
        rep = song_function_report(song, hooks=hooks)
        got = compared(rep)
        if got != {k: listed.get(k) for k in got}:
            apart.append((where, [s.function for s in song.sections],
                          got, listed))
        # The single-use functions that recurred, counted here on the
        # sections as declared, and the placement notes the report drops.
        fns = [s.function for s in song.sections]
        own = Counter(s.function for s in song.sections if s.declared)
        recurred = sorted(fn for fn in POPULAR_SONG.single_use if own[fn] > 1)
        if listed.get("single_use_recurred") != recurred:
            recur_apart.append((where, fns, listed.get("single_use_recurred"),
                                recurred))
        placed = [s.function if s.declared else None for s in song.sections]
        if any(placed):
            off = {i for code, i, _e in _G.placement_findings(placed)
                   if code == "SECTION_NOT_AT_BOUNDARY"}
            drop = {i for fn in listed.get("single_use_recurred") or ()
                    for i in _G.single_use_off_edge(song, fn)}
            kept = {int(m.group(1)) - 1 for f in rep["findings"]
                    if f.code == "SECTION_NOT_AT_BOUNDARY"
                    for m in [re.match(r"section (\d+) sits", f.message)] if m}
            if kept != off - drop:
                drop_apart.append((where, fns, sorted(kept),
                                   sorted(off - drop)))
            if drop:
                dropped_on.append(where)
        if plan is not None:
            # THE PLANNER'S STOP ROWS NAME THESE SECTIONS (2026-11-23,
            # `plan._compared_sections`): the pairs the report compares.
            said = _PL._compared_sections(plan)
            if ([(a["name"], b["name"]) for a, b in said["returns"]]
                    != [(a.name, b.name) for rets in rep["returns"].values()
                        for a, b, _r in rets]
                    or [(a["name"], b["name"]) for a, b in said["reprises"]]
                    != [(a.name, b.name) for reps in rep["reprises"].values()
                        for a, b, _r in reps]
                    or said["contrasts"] != list(rep["contrasts"])):
                plan_apart.append(where)
        for key in reached:
            reached[key] |= set(listed[key])

    # Rosters drawn by seed: any function, or none declared, in any order.
    pool = sorted(SECTION_FUNCTIONS) + [UNDECLARED]
    rosters = 0
    for _ in range(400):
        fns = [rng.choice(pool) for _ in range(rng.randint(1, 9))]
        texts = [[drawn_line() for _ in range(rng.randint(1, 4))]
                 for _ in fns]
        s = Song(sections=[Section(f"s{i}", len(t), function=f)
                           for i, (f, t) in enumerate(zip(fns, texts))],
                 title=drawn_line()).layout()
        s.lines = [Line(t, bar=sec.start_bar + j, duration=F(4))
                   for sec, lines in zip(s.sections, texts)
                   for j, t in enumerate(lines)]
        hold("roster", s)
        rosters += 1

    # Plans: each plan form at seeds drawn here, and each catalog form.
    def fill(plan):
        # A return class may hold any number of lines: each later one
        # repeats the class's first.
        back = {}
        for cls in str(plan.get("returns") or "").split(";"):
            members = sorted(int(x) for x in cls.split(",") if x.strip())
            for later in members[1:]:
                back[later] = members[0]
        lines = []
        for i in range(1, plan["total_lines"] + 1):
            lines.append(lines[back[i] - 1] if i in back else drawn_line())
        return lines

    plans, by_form = 0, {}
    for form in _PL.PLAN_FORMS:
        for seed in rng.sample(range(1, 10_000), 12):
            try:
                plan = _PL.make_plan(seed, form=form)
            except _PL.PlanRefused:
                continue
            song, hooks = song_from_blueprint(_PL.fill_plan(plan, fill(plan)))
            hold((form, seed), song, hooks, plan)
            plans += 1
            by_form[form] = by_form.get(form, 0) + 1
    script = os.path.join(HERE, "..", "..", "scripts", "song_forms.mjs")
    forms = json.loads(subprocess.check_output(
        ["node", script, "list"], stdin=subprocess.DEVNULL, text=True))
    built, unbuilt = 0, []
    def create(form_id, counts):
        # -> the catalog's answer for one form; "unreadable" when the
        # catalog script printed no answer, which the check below fails.
        out = subprocess.run(["node", script, "create", form_id],
                             input=json.dumps({"counts": counts}),
                             capture_output=True, text=True).stdout
        try:
            return json.loads(out)
        except ValueError:
            return {"status": "unreadable", "contract": None}

    for entry in forms:
        # A form that needs repeat counts gets each at its least.
        made = create(entry["id"], {})
        if (made.get("status") == "needs-input"
                and all(n["kind"] == "count" for n in made["needs"])):
            made = create(entry["id"],
                          {n["path"]: n["min"] for n in made["needs"]})
        if made.get("contract") is None:
            unbuilt.append((entry["id"], made.get("status")))
            continue
        # A seed the planner refuses for this form is redrawn, a few times.
        plan = None
        for seed in rng.sample(range(1, 10_000), 4):
            try:
                plan = _PL.make_plan(seed, song_form=made["contract"])
                break
            except _PL.PlanRefused:
                continue
        if plan is None:
            unbuilt.append((entry["id"], "planner refused 4 drawn seeds"))
            continue
        song, hooks = song_from_blueprint(_PL.fill_plan(plan, fill(plan)))
        hold((entry["id"], seed), song, hooks, plan)
        built += 1

    # What the tables name, so every one is reached by some draw.
    tabled = {
        "returns": {"chorus"} | {
            fn for fn, sp in SECTION_FUNCTIONS.items()
            if _G.RECURRENCE_READERS[sp.recurrence] == "asked"
            or fn in POPULAR_SONG.fixed_return} | set(POPULAR_SONG.single_use),
        "reprises": {(_G.as_function(a), _G.as_function(b))
                     for a, b in POPULAR_SONG.reprises},
        "contrasts": set(MEASURED_CONTRASTS)}
    unreached = {key: sorted(tabled[key] - reached[key]) for key in tabled
                 if tabled[key] - reached[key]}
    check(f"the report's returns, reprises and contrasts are the lists "
          f"asked_comparisons gives, on {rosters} drawn rosters, {plans} "
          f"plans ({by_form}) and {built} of {len(forms)} catalog forms "
          f"({len(unbuilt)} the catalog or planner could not build: "
          f"{unbuilt[:6]})",
          not apart and all(by_form.get(f) for f in _PL.PLAN_FORMS)
          and built > 0 and built + len(unbuilt) == len(forms)
          and not any(st == "unreadable" for _, st in unbuilt),
          apart[:3])
    check("every function the tables ask about, and every reprise and "
          "contrast pair, is reached by a draw", not unreached, unreached)
    check(f"on every plan above, the sections the planner's stop rows name "
          f"are the sections the report compares ({plans + built} plans)",
          not plan_apart, plan_apart[:4])
    check(f"asked_comparisons lists the single-use functions that recurred, "
          f"and the report drops a placement note only for their copies off "
          f"the edge ({len(dropped_on)} draws drop one)",
          not recur_apart and not drop_apart and dropped_on,
          (recur_apart[:2], drop_apart[:2]))
    # ...and the report reads that list rather than counting on its own.
    src = ast.parse(inspect.getsource(song_function_report).lstrip())
    counted = [n.lineno for n in ast.walk(src) if isinstance(n, ast.Call)
               and getattr(n.func, "id", getattr(n.func, "attr", "")) == "Counter"]
    check("song_function_report counts no recurrence of its own: no Counter "
          "call", not counted, counted)


if __name__ == "__main__":
    for fn in (test_tradition_scoped_function_names,
               test_the_model_cannot_express_a_stanza,
               test_meter_is_arbitrary,
               test_lines_key_on_bar_range_not_name,
               test_stanza_lock_fires_on_the_default,
               test_a_real_structure_clears_it,
               test_the_grid_hands_off_to_the_scheme_layer_without_chunking,
               test_function_and_bar_range_are_two_different_keys,
               test_a_uniform_anacrusis_is_a_finding_and_not_a_pass,
               test_four_four_does_not_read_the_grouping,
               test_the_shipped_blueprint_is_declared_honestly,
               test_song_from_blueprint_matches_the_hand_rolled_reader,
               test_a_signature_string_is_refused_and_named,
               test_song_from_blueprint_reads_function_and_hooks,
               test_song_from_blueprint_rejects_an_undeclared_function,
               test_song_from_blueprint_owns_lines_by_bar_when_unnamed,
               test_song_from_blueprint_float_beats_are_exact,
               test_a_recurred_single_use_function_is_reported,
               test_hook_confined_and_the_undeclared_landing,
               test_the_three_counts_all_count_questions,
               test_the_ask_gate_reaches_every_function_that_is_expected_once,
               test_a_section_dealt_once_gets_no_remark,
               test_a_repeated_edge_row_gets_one_note,
               test_the_recurred_note_says_of_the_table_only_what_it_holds,
               test_a_gloss_that_says_contrast_names_what_the_code_compares,
               test_every_returns_as_value_has_a_reader,
               test_a_row_gets_the_return_notes_its_value_names,
               test_a_draft_that_follows_the_plan_gets_no_same_words_note,
               test_a_return_that_loses_or_gains_a_line_is_not_verbatim,
               test_a_part_is_compared_with_parts_of_its_own_label,
               test_a_dash_typed_as_hyphens_does_not_change_a_return,
               test_a_dash_between_two_words_with_no_space_is_a_dash_too,
               test_every_variation_kind_is_reportable,
               test_read_marked_songs_drops_apparatus_by_the_one_rule,
               test_a_reprise_is_a_relation_between_two_DIFFERENT_functions,
               test_a_returns_own_refusals_reach_the_report,
               test_two_sections_may_share_a_name,
               test_a_returns_broken_rhyme_scheme_reaches_the_report,
               test_line_runs_is_surfaced_rather_than_computed_for_nobody,
               test_two_refusals_that_nothing_had_ever_asserted_can_fire,
               test_function_aliases_are_claims_on_their_own_rows,
               test_the_derived_cover_is_read_against_the_printing,
               test_a_specialisation_is_kept_and_checked,
               test_a_specialisation_refusal_names_the_evidence_it_reads,
               test_the_named_air_is_a_coordinate_not_a_substring,
               test_the_printed_indent_survives_ingestion,
               test_a_return_that_varies_off_the_text,
               test_a_refusal_is_true_in_a_language,
               test_the_elaboration_pointer_and_the_rank_that_was_refused,
               test_the_section_coordinate_is_supplied,
               test_the_stanza_ground_is_printed_or_refused,
               test_the_cli_reads_the_marks_it_used_to_delete,
               test_one_short_section_no_longer_silences_the_locks,
               test_the_voice_is_a_carried_coordinate,
               test_the_report_compares_what_asked_comparisons_lists):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all grid regressions pass")
