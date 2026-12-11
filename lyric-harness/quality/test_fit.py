#!/usr/bin/env python3
"""Regressions for the syllable-to-pulse layer.

The load-bearing tests are the ones that pin a REFUSAL. This module's whole
value is that it answers the questions a declaration supports and declines the
ones it does not, so a change that makes it answer MORE is a defect until the
new coordinate is declared. Four refusals are pinned here and each has a
different cause:

  UNDECLARED_GROUPING   7/8 admits 64 orderings; asserting one is what
                        `meter.py` was built to stop (doctrine 19)
  PROMINENCE_DECLINED   `som` has pitch accent and `msa`'s stress is
                        contested; a plausible pattern for either is a number
                        nobody could catch (doctrine 35)
  NO_SUBDIVISION        how finely a pulse divides is a property of the
                        SETTING, and an assumed sixteenth grid is a number in
                        the output nobody declared
  NO_SETTING / NO_TEMPO which unit sits where, and anything per second

And one hostility: `FitRefusal.__bool__` RAISES, so `if not r:` cannot quietly
become "the line does not fit". It caught this module's own author once during
development, which is the shortest possible argument for it.

Run: python3 quality/test_fit.py
"""

import collections
import functools
import json
import os
import random
import sys
from fractions import Fraction as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from quality import phonology as PH                    # noqa: E402
from quality.fit import (ANSWERABLE, UNANSWERABLE, FitFinding,  # noqa: E402
                         FitRefusal, Isochrony, Placement, SectionFit,
                         Subdivision, _max_prominent_on_heads, _no_tempo,
                         fit_line, fit_song, from_blueprint, from_song,
                         overlap_findings, read_line, report)
from quality.meter import Cycle, MeterDeclarationError  # noqa: E402
from quality import fit as FIT                          # noqa: E402
from quality import corpus_lines as CL                  # noqa: E402
from quality import sourced_tables as ST                # noqa: E402

SONG_DIR = CL.SONG_DIR
ROOT = os.path.dirname(HERE)

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        # Any check may rest on drawn text: say how to draw it again.
        print(f"          replay: LYRIC_DRAW_SEED={CL.seed()}")
        FAILURES.append(name)


def _raises(fn, want=None):
    try:
        fn()
    except Exception as exc:                            # noqa: BLE001
        return want is None or want in str(exc)
    return False


def _codes(fit):
    return {f.code for f in fit.findings}


def _rcodes(fit):
    return {r.code for r in fit.refusals}


# ---------------------------------------------------------------------------
# THE TEXT THIS FILE READS IS DRAWN, NEVER TYPED (owner's rule, 1 Dec 2026)
#
# Every line, word and non-word below comes from `quality/corpus_lines.py`
# (the public-domain song collection, by seed) and every test draws under ONE
# tag, named for the test. A check that rests on a drawn line prints the seed
# when it fails (`check` above), so `LYRIC_DRAW_SEED=<n> python3
# quality/test_fit.py` replays it. Where a test needs the ENGINE's judgement
# of a line ("this line reads certain", "this line has more prominent
# syllables than heads") it draws several candidates and takes the first the
# engine accepts, as `mcp/test_session_repairs.mjs` does; the shortage of
# accepted candidates is itself a failure. Lines read in another language are
# cited from the collection by file, and the one known-answer poem is read
# from `quality/sourced_tables.py`, which cites it, so no test holds its text.
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=None)
def _syl(line):
    """The dictionary's first-reading syllable count of a drawn line."""
    return CL.syllables(line)


_PLAIN_READABLE = CL.filter_from(letters=True, is_readable=True)


@functools.lru_cache(maxsize=None)
def _plain(line):
    """Letters and ordinary punctuation only, every word in the dictionary."""
    return bool(_PLAIN_READABLE(line))


def _where(syl=None, extra=None):
    lo, hi = (syl, syl) if isinstance(syl, int) else (syl or (None, None))

    def where(line):
        if not _plain(line):
            return False
        if lo is not None and not lo <= _syl(line) <= hi:
            return False
        return extra is None or extra(line)
    return where


def _draw(tag, k, syl=None, extra=None):
    """-> k drawn English lines (plain, readable, `syl` syllables: an int or
    (lo, hi)), each from another file while the files last."""
    return CL.lines(k, tag, where=_where(syl, extra))


def _firsts(tag, accept, n=1, syl=None, extra=None, k=150):
    """-> the first n of k drawn lines that `accept` (the ENGINE's judgement)
    takes; fewer than n when it takes fewer."""
    out = []
    for line in _draw(tag, k, syl, extra):
        if line not in out and accept(line):
            out.append(line)
            if len(out) == n:
                break
    return out


def _need(tag, accept, n=1, **kw):
    """-> n accepted lines, or an AssertionError naming the seed."""
    got = _firsts(tag, accept, n, **kw)
    if len(got) < n:
        raise AssertionError(
            f"{tag}: only {len(got)} of the {n} lines asked for were accepted "
            f"by the engine among the drawn candidates (seed {CL.seed()})")
    return got


def _words(tag, n, where=None):
    return [d["word"] for d in CL.draw_words(n, tag, where=where)]


def _certain(line, phon=None):
    """The default reader reads every token of the line and its count is the
    dictionary's own."""
    u = read_line(line) if phon is None else read_line(line, phon)
    return u.certain and u.count == _syl(line)


@functools.lru_cache(maxsize=1)
def _lexicon():
    import lyric_harness as lh
    return lh, lh.Lexicon()


@functools.lru_cache(maxsize=None)
def _parses(word):
    """-> [(syllable count, prominence pattern), ...]: the dictionary's own
    parses of `word`, first-listed first."""
    lh, lex = _lexicon()
    return [(len(lh.syllabify(p)),
             tuple(1 if sy["stress"] in (1, 2) else 0
                   for sy in lh.syllabify(p)))
            for p in lex.entries.get(word, ())]


@functools.lru_cache(maxsize=None)
def _open_kind(word):
    """How the dictionary's parses of a CONTENT word (not on the harness's
    function-word lists) disagree: "count-open" (syllable counts differ),
    "stress-open" (prominence patterns differ), "nucleus-only" (parses
    differ and agree on both) or "plain" (a one-syllable word's stress variants
    count as plain)."""
    lh = _lexicon()[0]
    parses = _parses(word)
    if (word in lh.WEAK_ALWAYS_V2 or word in lh.WEAK_NONFINAL_V2
            or len(parses) < 2):
        return "plain"
    if len({n for n, _ in parses}) > 1:
        return "count-open"
    if len({p for _, p in parses}) > 1:
        # A one-syllable word's stress variants (will, than) are the
        # function-word demotion's business, not a noun/verb stress shift.
        return "stress-open" if parses[0][0] > 1 else "plain"
    return "nucleus-only"


def _kinds(line):
    return {_open_kind(w) for w in CL.words_of(line)}


def _cite(path, lineno):
    """The line at `path` (relative to lyric-harness) and `lineno`, read now."""
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read().splitlines()[lineno - 1]


def _sung_in(lang, prefix, tag):
    """A sung line of the collection's `prefix`* files that phonology `lang`
    reads: a file first, then a line in it, by seed."""
    files = sorted(f for f in os.listdir(SONG_DIR)
                   if f.startswith(prefix) and f.endswith(".txt")
                   and not f.endswith("LICENSE.txt"))
    rng = random.Random(f"{CL.seed()}/{tag}/{lang}")
    name = rng.choice(files)
    with open(os.path.join(SONG_DIR, name), encoding="utf-8") as f:
        lines = CL.sung_lines(f.read())
    for _ in range(400):
        line = rng.choice(lines)
        try:
            if read_line(line, PH.get(lang)).count > 0:
                return line
        except Exception:                               # noqa: BLE001
            continue
    raise AssertionError(f"{tag}: no {lang} line of {name} was read "
                         f"(seed {CL.seed()})")


def _somali(tag):
    """-> (text, syllables, moras): GENERATED, not written. The collection
    holds no Somali (`data/sources.tsv`: no admissible source), so the line
    is built from Somali's own syllable shape, (C)V(V): two words of two
    syllables, two of the four vowels long. Syllables and moras follow from
    the construction (4 and 6), never from the engine."""
    rng = random.Random(f"{CL.seed()}/{tag}/som")
    long_at = set(rng.sample(range(4), 2))
    syl = [rng.choice("btjxdrsgfqklmnwhyc") + rng.choice("aeiou")
           * (2 if i in long_at else 1) for i in range(4)]
    return "".join(syl[:2]) + " " + "".join(syl[2:]), 4, 6


def _song_blueprint(tag):
    """-> the bar-grid fixture song, every word drawn: the shared builder's
    `song()` (`quality/fixtures/drawn_blueprints.py`), so this file and the
    other tests that need the song read one drawn fixture."""
    from quality.fixtures import drawn_blueprints as DB
    return DB.song()


SEVEN = Cycle(pulses=7, unit=8, groups=(3, 2, 2))
SEVEN_UNDECL = Cycle(pulses=7, unit=8)
FOUR = Cycle(pulses=4, unit=4, groups=(2, 2))
SOURCE = "STRUCTURE DEMO — a decision made in this test, not a measurement"


def _place(cycle=SEVEN, bar=1, beat=1, duration=7, bars=14):
    return Placement(cycle=cycle, bar=bar, beat=F(str(beat)),
                     duration=F(str(duration)), section="demo",
                     section_start_bar=1, section_bars=bars)


# ---------------------------------------------------------------------------


def test_the_count_is_in_the_phonologys_own_grid_unit():
    print("\n1. what must be accommodated is `Phonology.grid_unit`, declared")
    tag = "test_fit/count_grid_unit"
    (eng_line,) = _need(tag, _certain, syl=(6, 12))
    eng = read_line(eng_line)
    check("English counts SYLLABLES and the count is exact",
          eng.unit_name == "syllable"
          and eng.count == eng.syllables == _syl(eng_line),
          f"{eng.pattern()}")
    # Somali: no song of it is in the collection, so the line is generated
    # from its syllable shape and its counts known by construction.
    som_text, som_syl, som_mora = _somali(tag)
    som = read_line(som_text, PH.get("som"))
    check("Somali counts MORAS, and they are not the syllable count",
          som.unit_name == "mora" and som.count == som_mora
          and som.syllables == som_syl,
          "quantitative metre — `som` declares grid_unit='mora', so a fit "
          f"against it is {som_mora} units and not {som_syl}")
    check("the mora count is what a density is computed on",
          fit_line(som, _place(duration=som_mora)).count == som_mora)
    # The Tang quatrain 登鸛雀樓, as `sourced_tables` cites it.
    wang = ST.TONAL_WITNESS[0]
    ltc = read_line(wang, PH.get("ltc"))
    check("Middle Chinese counts one syllable per character",
          ltc.unit_name == "syllable" and ltc.count == len(wang))
    # The Kalevala's own refrain line, read from the collection's file.
    kalevala = _cite("corpus/fin_kalevala.txt", 289)
    fin = read_line(kalevala, PH.get("fin"))
    check("Finnish initial stress comes through as the declared prominence",
          fin.pattern() == "/./././.", fin.pattern())


def test_a_refused_token_makes_the_count_a_lower_bound():
    print("\n2. doctrine 79 — a refusal is not a zero and not a failure")
    tag = "test_fit/refused_token_lower_bound"
    base, numbered, whole = _need(tag, _certain, 3, syl=(5, 9))
    # A word no dictionary reads ends a readable line.
    oov = CL.nonword(tag)
    lu = read_line(f"{base} {oov}")
    check("an out-of-lexicon word is NAMED, not silently dropped",
          [r.token for r in lu.refused] == [oov]
          and lu.refused[0].cause == "OUT_OF_LEXICON",
          "`word_syllable_map` contributes no syllables for it; without this "
          f"the line would report a count that holds only the {_syl(base)} "
          "syllables of the readable words")
    check("...and the LineUnits says its count is not certain",
          not lu.certain and lu.count == _syl(base))
    f = fit_line(lu, _place())
    check("the fit refuses the exact-count question and says why",
          "COUNT_IS_A_LOWER_BOUND" in _rcodes(f)
          and "LOWER BOUND" in [r for r in f.refusals
                                if r.code == "COUNT_IS_A_LOWER_BOUND"][0].detail)
    digit = random.Random(f"{CL.seed()}/{tag}").randint(2, 9)   # a filler
    num = read_line(f"{numbered} {digit}")
    check("a NUMERAL is refused too — a defect this cell found",
          [r.cause for r in num.refused] == ["NUMERAL"],
          "with no reading declared for it: under reader scheme v2 `6` is "
          "one sung token that reads only through a declared reading (the "
          "reader expands no numbers); under v1 `line_tokens` matched "
          "[A-Za-z'-]+, so '6' contributed no syllables AND raised no "
          "refusal, which is the silent half of the same gap")
    check("a fully readable line is CERTAIN", read_line(whole).certain)


def test_beat_and_duration_are_read_or_they_raise():
    print("\n3. `Line.beat` and `Line.duration` stop being inert")
    (line,) = _need("test_fit/beat_and_duration", _certain, syl=(4, 9))
    p = _place(beat=1)
    check("beat 1 of bar 1 is pulse 0 of the section",
          p.start == 0 and p.end == 7)
    p2 = _place(bar=3, beat=6.5)
    check("beat 6.5 of bar 3 in 7/8 is pulse 19.5, and the arithmetic is "
          "exact",
          p2.start == F(39, 2) and p2.pickup == F(3, 2) and p2.is_anacrusis,
          "nothing in the repo had ever resolved these two fields into a "
          "position")
    bad = fit_line(line, _place(beat=9))
    check("a beat the bar does not have is UNSATISFIABLE, with a cause",
          "BEAT_OUTSIDE_CYCLE" in _codes(bad) and not bad.satisfiable,
          "7/8 has seven pulses; beat 9 names one it has not got")
    zero = fit_line(line, _place(duration=0))
    check("a non-positive duration is UNSATISFIABLE",
          "ZERO_DURATION" in _codes(zero) and not zero.satisfiable)
    over = fit_line(line, _place(bar=14, beat=5, duration=7, bars=14))
    check("a span that leaves its section is UNSATISFIABLE",
          "OVERRUNS_SECTION" in _codes(over) and not over.satisfiable,
          "the tail is in the next section, whose pulse may be a different "
          "note value")
    check("a Placement REFUSES a bare time signature",
          _raises(lambda: Placement(cycle=(7, 8), bar=1),
                  "must be a quality.meter.Cycle"))


def test_the_declared_start_has_a_note_value_and_never_a_duration():
    print("\n4. note VALUES are declared; note DURATIONS need a tempo")
    p = _place(bar=3, beat=6.5)
    check("beat 6.5 of a 7/8 bar is a SIXTEENTH-note position",
          p.start_subdivision == 2 and p.start_note_value == F(1, 16),
          "the pulse is an eighth; half of it is a sixteenth. This is a fact "
          "the blueprint has always contained and nothing has ever read")
    q = _place(cycle=FOUR, beat=3.5, duration=4, bars=16)
    check("the SAME 0.5 in 4/4 is an eighth — the unit is the coordinate",
          q.start_note_value == F(1, 8))
    check("MISSING.md C-5 refuses missing input, with a working completion route",
          _no_tempo("x").status == "SCHEDULED"
          and "a tempo" in _no_tempo("x").missing
          and "TempoMap" in _no_tempo("x").ends_with)
    check("...and it cannot be read as a negative either",
          _raises(lambda: bool(_no_tempo("x")), "not a verdict"))


def test_an_undeclared_grouping_is_refused_and_never_conventionalised():
    print("\n5. doctrine 19 — 64 orderings, and this cycle has not said which")
    line, poly_line = _need("test_fit/undeclared_grouping", _certain, 2,
                            syl=(5, 9))
    f = fit_line(line, _place(cycle=SEVEN_UNDECL, duration=7))
    check("the head questions REFUSE on an undeclared grouping",
          "UNDECLARED_GROUPING" in _rcodes(f))
    r = [x for x in f.refusals if x.code == "UNDECLARED_GROUPING"][0]
    check("...and the refusal states the size of the space",
          "2^(n-1) = 64" in r.detail, r.detail[:80])
    check("...and NO head finding is produced",
          not any(x.kind == "prominence" for x in f.findings),
          "`conventional_grouping()` exists and is labelled a convention; it "
          "is not consulted here")
    check("the refusal is SCHEDULED and names what ends it",
          r.status == "SCHEDULED" and "declaring the grouping" in r.ends_with)
    poly = fit_line(poly_line, Placement(
        cycle=Cycle(pulses=7, unit=8, groups=(3, 2, 2), origin=None), bar=1,
        duration=F(7), section_bars=4))
    check("a POLYCENTRIC cycle refuses for a DIFFERENT reason and says so",
          "POLYCENTRIC_CYCLE" in _rcodes(poly),
          "origin=None says there is no privileged beat 1 to compose from; "
          "that is not the same gap as 'no composition declared'")


def test_pigeonhole_is_unconditional():
    print("\n6. the one claim that needs no setting and no subdivision")
    tag = "test_fit/pigeonhole"
    p = _place(bar=3, beat=6.5)
    heads = p.cycle.heads_between(p.start, p.end)
    # Drawn lines, judged against the reader's own prominence count: the
    # finding is there exactly when more units are prominent than the span
    # holds heads, whatever the line says.
    drawn = _need(tag, lambda l: _certain(l)
                  and not read_line(l).prominence_undecided, 8, syl=(8, 12))
    over = [l for l in drawn if len(read_line(l).prominent) > len(heads)]
    under = [l for l in drawn if len(read_line(l).prominent) <= len(heads)]
    check("more prominent units than heads -> a COUNT of how many cannot land",
          bool(over) and all("PROMINENCE_EXCEEDS_HEADS" in _codes(
              fit_line(l, p)) for l in over)
          and all("PROMINENCE_EXCEEDS_HEADS" not in _codes(fit_line(l, p))
                  for l in under),
          f"{len(over)} line(s) over {len(heads)} heads, {len(under)} not")
    f = fit_line(over[0], p)
    fin = [x for x in f.findings if x.code == "PROMINENCE_EXCEEDS_HEADS"][0]
    check("...stated with no conditional attached at all",
          fin.conditional_on == "" and "ANY setting" in fin.message,
          "more prominent syllables than group heads in the span — the "
          "shortfall holds however the line is sung")
    check("...and it does NOT claim the declaration is unsatisfiable",
          fin.satisfiable and fin.kind == "prominence",
          "nobody declared 'every prominent unit sits on a group head'. That "
          "is a norm of some repertoires and the opposite of the point in "
          "others (doctrine 96)")
    check("a finding that is not a PLACEMENT one may not claim unsatisfiable",
          _raises(lambda: FitFinding("X", "m", kind="prominence",
                                     satisfiable=False),
                  "smuggle in a norm nobody declared"))
    (word,) = _words(tag, 1, where=lambda w: CL.syllables(w) == 1)
    sparse = fit_line(word, _place(cycle=FOUR, duration=4, bars=4))
    check("fewer units than heads is the other direction — a head with "
          "nothing on it",
          "HEADS_EXCEED_UNITS" in _codes(sparse) and "SPARSE" in _codes(sparse),
          "one syllable, two heads: the line drags across the grouping")


def test_prominence_is_not_stress_and_the_module_says_which():
    print("\n7. doctrine 35 — faking prominence is invisible in the numbers")
    tag = "test_fit/prominence_is_not_stress"
    som_text, som_syl, som_mora = _somali(tag)      # generated: see `_somali`
    som = read_line(som_text, PH.get("som"))
    check("`som` declines a prominence pattern and the reason is ITS OWN",
          som.prominence_refusal is not None
          and "pitch accent" in som.prominence_refusal.detail
          and som.prominence_refusal.status == "PERMANENT")
    check("...so every unit's prominence is None, never 0",
          som.pattern() == "?" * som_syl and not som.prominent,
          "None is a refusal; 0 would be a claim that the syllable is not "
          "prominent, which `som` has explicitly not made")
    f = fit_line(som, Placement(
        cycle=Cycle(pulses=som_mora, unit=8, groups=(3, 3)),
        bar=1, duration=F(som_mora), section_bars=4))
    check("the head question then refuses instead of counting zero prominents",
          "PROMINENCE_DECLINED" in _rcodes(f)
          and "PROMINENCE_EXCEEDS_HEADS" not in _codes(f))
    ltc = read_line(ST.TONAL_WITNESS[0], PH.get("ltc"))
    check("...and its prominence is the 平/仄 binary regulated verse "
          "constrains",
          ltc.pattern() == "..//." and "平" in ltc.prominence_rule,
          "each character is a 平 or 仄 tone class, and calling it stress "
          "would be a number nobody could catch")
    g = fit_line(ltc, Placement(cycle=Cycle(pulses=5, unit=4, groups=(5,)),
                                bar=1, duration=F(5), section_bars=4))
    hit = [x for x in g.findings if x.kind == "prominence"]
    check("Middle Chinese ANSWERS, and the answer is labelled 平/仄, not stress",
          bool(hit) and "NOT stress" in hit[0].evidence
          and "平" in hit[0].evidence,
          hit[0].evidence[-60:] if hit else "no prominence finding")
    evidence = [x.evidence for l in _need(tag, _certain, 6, syl=(8, 12))
                for x in fit_line(l, _place(bar=3, beat=6.5)).findings
                if x.kind == "prominence"]
    check("English carries its function-word rule into the evidence too",
          bool(evidence) and all("WEAK_ALWAYS" in e for e in evidence),
          "doctrine 46 — without the demotion every English monosyllable "
          f"reads as prominent and every `the` gets an accent; "
          f"{len(evidence)} prominence finding(s)")


def test_the_subdivision_is_declared_never_inferred():
    print("\n8. how finely a pulse divides is a property of the SETTING")
    # More syllables than the seven pulses and at most fourteen: two slots
    # per pulse hold it, one does not.
    (line,) = _need("test_fit/subdivision_declared", _certain, syl=(8, 12))
    f = fit_line(line, _place(bar=3, beat=6.5))
    check("with none declared the slot questions refuse",
          "NO_SUBDIVISION" in _rcodes(f) and f.slots is None)
    r = [x for x in f.refusals if x.code == "NO_SUBDIVISION"][0]
    check("...and the refusal reports what the line would DEMAND of one",
          "a half-pulse" in r.detail and "2 slot(s) per pulse" in r.detail,
          "the demand is derivable; the supply is not")
    check("a Subdivision with no source is refused at construction",
          _raises(lambda: Subdivision(2), "has no source"))
    one = Subdivision(1, source=SOURCE)
    g = fit_line(line, _place(bar=3, beat=6.5), subdivision=one)
    check("at one slot per pulse the declared anacrusis is OFF THE GRID",
          "START_OFF_GRID" in _codes(g) and not g.satisfiable,
          "beat 6.5 is a sixteenth-note position in 7/8 and the pulse grid "
          "has no slot there — this is 'does the anacrusis have room', "
          "answered")
    check("...and the syllables do not fit seven slots",
          "SLOTS_EXCEEDED" in _codes(g))
    two = Subdivision(2, source=SOURCE)
    h = fit_line(line, _place(bar=3, beat=6.5), subdivision=two)
    check("at two slots per pulse both go away, and the finding said so",
          h.satisfiable and h.slots == 14)
    check("every subdivision-conditional finding CARRIES the condition",
          all(x.conditional_on for x in g.findings if not x.satisfiable),
          "the same fact at Subdivision(2) is not a fact at all, so an "
          "unconditional statement of it would be false")


def test_alignment_under_a_declared_subdivision_is_order_preserving():
    print("\n9. can every prominent unit REACH a head — decidable, once")
    slots = tuple(range(6))
    heads = {0, 3}
    best = _max_prominent_on_heads(2, [0, 1], slots, lambda j: slots[j] in heads)
    check("two adjacent prominent units can take heads 0 and 3",
          best == 2)
    best3 = _max_prominent_on_heads(4, [0, 1, 2, 3], slots,
                                    lambda j: slots[j] in heads)
    check("four prominent units cannot all reach two heads",
          best3 == 2, "the ceiling is the head count, and order is preserved")
    check("more units than slots is None, not 0",
          _max_prominent_on_heads(7, [0], slots,
                                  lambda j: slots[j] in heads) is None,
          "0 would say 'none can align'; None says 'they do not fit at all'")
    # Lines that fit the ten slots with more prominent units than the two
    # heads the span holds: none of them can all land.
    five = Placement(cycle=Cycle(pulses=5, unit=4, groups=(3, 2)),
                     bar=1, duration=F(5), section_bars=8)
    lines = _need("test_fit/alignment_declared_subdivision",
                  lambda l: _certain(l) and len(read_line(l).prominent) > 2
                  and not read_line(l).prominence_undecided,
                  4, syl=(6, 10))
    fits = [fit_line(l, five, subdivision=Subdivision(2, source=SOURCE))
            for l in lines]
    check("on a real line it reports the MAXIMUM reachable, not a verdict",
          all(f.max_prominent_on_heads is not None
              and "PROMINENCE_CANNOT_ALIGN" in _codes(f) for f in fits),
          "; ".join(f"at most {f.max_prominent_on_heads} of "
                    f"{len(f.units.prominent)} prominent syllables can reach "
                    f"a head" for f in fits))


def test_a_setting_is_declared_and_stamps_its_verdicts():
    print("\n10. which unit sits where — R5's input, or an owned assumption")
    tag = "test_fit/setting_declared"
    nine, grid_line = _need(tag, _certain, 2, syl=(9, 9))
    (short,) = _need(tag, _certain, 1, syl=(5, 8))
    f = fit_line(short, _place(cycle=FOUR, duration=4, bars=16))
    check("with nothing declared the per-unit question refuses, PERMANENTLY",
          "NO_SETTING" in _rcodes(f)
          and [x for x in f.refusals
               if x.code == "NO_SETTING"][0].status == "PERMANENT")
    check("...and the refusal names MISSING.md G-1 and BeatGrid",
          "G-1" in [x for x in f.refusals
                    if x.code == "NO_SETTING"][0].detail)
    check("Isochrony with no source is refused at construction",
          _raises(lambda: Isochrony(), "has no source"))
    iso = Isochrony(source=SOURCE)
    g = fit_line(nine, _place(), assume=iso)
    check("an even division of 9 over a 7/8 bar is a 9-TUPLET",
          "TUPLET_REQUIRED" in _codes(g)
          and g.even_division == F(7, 72),
          "7/72 whole notes each; denominator 72 is not a power of two")
    check("every isochronous verdict is stamped CONDITIONAL",
          all(x.conditional_on for x in g.findings if x.kind == "setting")
          and "assumed coordinate" in [
              x for x in g.findings if x.kind == "setting"][0].conditional_on,
          "doctrine 4 — isochrony is assumed here and is not a measurement")
    check("the landings are reported and are 1 of 9, not a score",
          "EVEN_DIVISION_LANDINGS" in _codes(g))
    from quality.declared_inputs import BeatGrid
    grid = BeatGrid(cycle=SEVEN,
                    positions={(0, 0): F(0), (0, 1): F(3), (0, 2): F(5)},
                    derived_from="notation",
                    source="STRUCTURE DEMO — a score, which is a measurement "
                           "of the notation and not of a performance")
    h = fit_line(grid_line, _place(duration=7), beatgrid=grid, line_index=0)
    check("a partial BeatGrid answers for what it holds and refuses the rest",
          "BEATGRID_INCOMPLETE" in _rcodes(h))
    check("a NOTATION-derived grid carries no isochrony condition",
          all("ASSERTED" not in x.conditional_on for x in h.findings))


def _raised(fn):
    """-> the text of the exception fn raises, or None when it raises none."""
    try:
        fn()
    except Exception as exc:                            # noqa: BLE001
        return str(exc)
    return None


def _label(tag):
    """A GENERATED label (not a typed word): a stable hash of the run's seed and
    a tag, so no argument of a refusal is a word a reader typed."""
    import hashlib
    seed = os.environ.get("LYRIC_DRAW_SEED", "default")
    return "L" + hashlib.sha256(f"{seed}/fit-refusal/{tag}".encode()).hexdigest()[:8]


def test_a_refusal_cannot_be_read_as_a_negative():
    print("\n11. `if not r:` is made impossible, not discouraged")
    code, question, missing = _label("code"), _label("question"), _label("missing")
    r = FitRefusal(code, question, missing, ends_with=_label("ends"))
    raised = _raised(lambda: bool(r))
    check("bool() RAISES", raised is not None)
    check("...and the raised message starts with the refusal as the program renders it",
          raised is not None and raised.startswith(r.render()))
    check("...and the refusal text carries the program's own not-a-negative wording",
          _NOT_A_NEGATIVE in r.render())
    raised_raise = _raised(r.raise_)
    check("raise_() raises the program's rendered refusal",
          raised_raise is not None and raised_raise.startswith(r.render()))

    # The SCHEDULED rule is enforced in two layers. The declared layer's own
    # message is the expectation: its last sentence must end the fit layer's
    # message too (read from the declared layer, not typed here).
    from quality.declared_inputs import Family
    declared = _raised(lambda: Family(code=code, name=_label("name"), needs=_label("needs"),
                                      route="OUTSIDE", why=_label("why"), status="SCHEDULED"))
    check("the declared layer refuses a SCHEDULED entry that names no work",
          declared is not None)
    last = declared.split(". ")[-1] if declared else ""
    fit_msg = _raised(lambda: FitRefusal(code, question, missing, status="SCHEDULED"))
    check("a SCHEDULED refusal that names no work is refused at construction, with the declared layer's closing sentence",
          fit_msg is not None and bool(last) and fit_msg.endswith(last))
    check("a PERMANENT one needs no schedule",
          FitRefusal(code, question, missing, status="PERMANENT").status == "PERMANENT")


# READ FROM THE PROGRAM: the refusal wording is the constant `_NOT_A_NEGATIVE`
# in quality/fit.py; the whole constant is what the check looks for, not a
# piece of it cut out by quoting.
from quality.fit import _NOT_A_NEGATIVE  # noqa: E402


def test_the_boundary_is_a_value_in_the_module():
    print("\n12. what it can and cannot be asked, importable")
    check("the answerable list is non-empty and mentions the declared unit",
          len(ANSWERABLE) >= 10
          and any("declared unit" in q for q in ANSWERABLE))
    whys = " ".join(w for _q, w in UNANSWERABLE)
    check("every impossibility says PERMANENT or SCHEDULED",
          all(("PERMANENT" in w or "SCHEDULED" in w) for _q, w in UNANSWERABLE))
    # THE KEYS ARE PINNED WITH THEIR REGISTER PREFIX, AND THAT IS THE POINT.
    # These two rows are what guards MISSING.md C-4 and C-5 — the entries say
    # so themselves — but `quality/triage.py`'s `m_win` only sees a key with
    # the literal `MISSING` within `MISSING_NEAR` characters of it, and this
    # assertion used to name them bare ("C-4" in whys). So both entries read
    # CITED (a module names it, no test guards it) when they were DECLARED (a
    # test names it and the entry says why), which inflated CITED while
    # emptying DECLARED. C-4 recorded that blind spot on 2026-08-21 and left
    # it, correctly, as its own change; this is that change, made the narrow
    # way. Widening the SCANNER would reshuffle all five triage counts —
    # fixing the SPELLING here moves exactly these two entries, and makes the
    # check stricter on the way: a row that renames its citation now fails.
    check("tempo, groove, melisma, the unsniffed grouping and doctrine 35 are "
          "all on it, each naming its register entry in full",
          "MISSING.md C-5" in whys and "MISSING.md C-4" in whys
          and "melisma" in " ".join(q for q, _w in UNANSWERABLE)
          and "doctrine 19" in whys and "doctrine 35" in whys)

    # G-2's RESIDUE, pinned the same way. The prosodic-fit entry's metric half
    # shipped; what it still owns is one UNANSWERABLE row -- breath, a long
    # vowel on a long note, a word broken across a rest -- and it is SCHEDULED
    # behind MISSING.md F-2 rather than permanent. Pinning the row's own words
    # keeps the entry from outliving its subject: if the row is deleted,
    # reworded off its keys, or promoted out of UNANSWERABLE the day the
    # residue ships, this fails.
    residue = [q for q, w in UNANSWERABLE if "MISSING.md G-2" in w]
    check("G-2's residue is one SCHEDULED row naming its blocker and all "
          "three of its clauses",
          len(residue) == 1
          and "BREATHES" in residue[0].upper()
          and "long note" in residue[0]
          and "broken across" in residue[0]
          and all("SCHEDULED" in w and "MISSING.md F-2" in w
                  for q, w in UNANSWERABLE if "MISSING.md G-2" in w),
          residue)


def _check_overlaps_still_detects(drawn):
    """The blueprint's overlap count is a ZERO now, and a zero is what a
    silently-broken `overlaps()` also returns. Doctrine 94: a suite made of
    positive cases cannot find a rule that is too generous — so the detector
    gets its own constructed fixture, where the answer is known by
    construction and is not zero."""
    c = Cycle(pulses=F(4), unit=4, name="4/4")

    hold, over_top, first, second = drawn

    def line(bar, beat, dur, text):
        p = Placement(cycle=c, bar=bar, beat=F(beat), duration=F(dur),
                      section="fixture", section_start_bar=1,
                      section_bars=4, text=text)
        return fit_line(text, p)

    # A call over a response, which `grid.Line` says is LEGAL: the call runs
    # [0, 6) pulses from the section's downbeat, the response [4, 8). Two
    # pulses of intersection, and the bar in the middle carries both lines.
    sf = SectionFit(name="fixture", cycle=c, bars=4, start_bar=1,
                    lines=[line(1, 1, 6, hold),
                           line(2, 1, 4, over_top)])
    ov = sf.overlaps()
    check("`overlaps()` finds a constructed intersection and MEASURES it",
          ov == [(0, 1, F(2))],
          f"{ov} — the shipped blueprint reports 0 overlaps and that is now "
          f"a fact about the blueprint. This fixture is what makes the zero "
          f"readable: the detector answers (0, 1, 2 pulses) on two spans "
          f"built to intersect by two")

    # Abutting is not overlapping. `hi > lo` and not `hi >= lo` is the whole
    # difference between 'the next line starts where this one ends' — which
    # is what an ordinary lyric does 40 times a song — and a real collision.
    ab = SectionFit(name="fixture", cycle=c, bars=4, start_bar=1,
                    lines=[line(1, 1, 4, first),
                           line(2, 1, 4, second)])
    check("...and abutting spans are NOT an intersection",
          ab.overlaps() == [],
          "[0,4) and [4,8) share the instant 4 and no duration. A detector "
          "that used `hi >= lo` would report every consecutive line pair in "
          "the song, which is 34 findings that mean nothing")


def test_the_shipped_song():
    print("\n13. a real bar-grid blueprint — 16 lines, 16 bars, seven sections")
    tag = "test_fit/shipped_song"
    song_bp = _song_blueprint(tag)
    secs, places = from_blueprint(song_bp)
    check("the blueprint resolves without importing quality/grid.py",
          len(secs) == 7 and len(places) == 16
          and "quality.grid" not in sys.modules,
          "duck-typed on Song instead, so this module has no build dependency "
          "on a file another cell owns")
    # Historical fixture counts declare the first CMU reading explicitly.
    # The production all-readings path has separate ambiguity regressions.
    from quality.phonology.eng import English
    phon = English(readings="first")
    f = fit_song(song_bp, phon=phon)
    rows = {r["section"]: r for r in f.table()}
    check("16 bars and 16 lines survive the round trip",
          sum(r["bars"] for r in rows.values()) == 16
          and sum(r["lines"] for r in rows.values()) == 16)
    check("158 syllables, of which one line's count is a LOWER BOUND",
          sum(r["units"] for r in rows.values()) == 158
          and sum(0 if r["exact"] else 1 for r in rows.values()) == 1,
          "the bridge's first line holds a drawn non-word (out of lexicon)")
    check("every section declares a grouping, so NO line refuses one — "
          "and the declaration BUYS a finding rather than silencing one",
          sum(r["refusals"].get("UNDECLARED_GROUPING", 0)
              for r in rows.values()) == 0
          and rows["chorus"]["fighting"] == 2,
          "doctrine 19: an UNDECLARED (2,2)-style grouping is not assumed. "
          "The blueprint declares one for every section — an authorial "
          "decision stated as one, never `conventional_grouping()` — and "
          "every one of the chorus's 2 lines carries more prominent "
          "syllables than the declared grouping has heads for, which is "
          "what `fighting` counts")
    check("every line is CROWDED",
          sum(r["crowded"] for r in rows.values()) == 16,
          "a 16-syllable chorus line packed into one 4/4 bar is dense by "
          "construction — the fixture was built to be, so `fit` has "
          "something real to measure")
    check("no line's declared placement contradicts itself",
          all(r["unsatisfiable"] == 0 for r in rows.values()),
          "the arithmetic of bar/beat/duration holds everywhere; what it "
          "demands of the setting is the finding")
    one = Subdivision(1, source=SOURCE)
    g = fit_song(song_bp, phon=phon, subdivision=one)
    check("at ONE slot per pulse, every line becomes unsatisfiable",
          sum(r["unsatisfiable"] for r in g.table()) == 16,
          "a quarter-note grid cannot hold even the sparsest of these lines; "
          "the fixture needs the pulse to divide, and now that is a number")
    two = fit_song(song_bp, phon=phon, subdivision=Subdivision(2, source=SOURCE))
    rows2 = {r["section"]: r for r in two.table()}
    check("at TWO the 7/8 verses fit and the 4/4 chorus does not",
          rows2["verse1"]["unsatisfiable"] == 0
          and rows2["verse2"]["unsatisfiable"] == 0
          and rows2["chorus"]["unsatisfiable"] == 2
          and rows2["chorus2"]["unsatisfiable"] == 2,
          "the eighth-note pulse of 7/8 is finer than the quarter-note pulse "
          "of 4/4, so the same subdivision buys the verses more slots than "
          "the chorus — the first thing this project has been able to say "
          "about whether a draft is singable")
    check("uncovered bars are reported per section",
          all(r["uncovered_bars"] == () for r in rows.values()),
          "the fixture places exactly one line per bar, so nothing is "
          "uncovered -- a real draft with sparser placement would show it "
          "here instead of silently passing")
    check("NO declared span in this blueprint intersects another",
          sum(r["overlaps"] for r in rows.values()) == 0,
          "one line per bar, each bounded to its own bar. THIS ASSERTION IS "
          "A ZERO, so it cannot tell a correct blueprint from a broken "
          "`overlaps()` — the next check is the one that can (doctrine 94)")
    _check_overlaps_still_detects(_draw(tag, 4, syl=(3, 6)))
    txt = report(f)
    check("the report prints refusals by cause and marks the bounded counts",
          "REFUSED, by cause" in txt and "*" in txt)


def test_all_nine_declared_phonologies_go_through_it():
    print("\n14. nine phonologies, three grid units, three refusals")
    # One sung line per language, drawn from the collection's files in that
    # language (a file first, then a line in it); Somali has no file there,
    # so its line is generated (`_somali`).
    tag = "test_fit/all_nine_phonologies"
    samples = {lang: _sung_in(lang, f"{lang}_", tag)
               for lang in ("cym", "fas", "fin", "ltc", "msa", "non", "san")}
    samples["eng"] = _need(tag, _certain, syl=(4, 9))[0]
    samples["som"] = _somali(tag)[0]
    seen = {}
    for lang in PH.declared():
        lu = read_line(samples[lang], PH.get(lang))
        seen[lang] = (lu.unit_name,
                      lu.prominence_refusal.code
                      if lu.prominence_refusal is not None else None)
    check("every declared phonology is readable through one entry point",
          len(seen) == 9 and all(v[0] in ("syllable", "mora")
                                 for v in seen.values()),
          str(seen))
    check("the MORA languages are som, fas and san — a declared coordinate",
          {k for k, v in seen.items() if v[0] == "mora"} == {"som", "fas",
                                                             "san"})
    check("the three that decline prominence are som, fas and msa",
          {k for k, v in seen.items() if v[1]} == {"som", "fas", "msa"},
          "and `san` is NOT one of them: its prominence is guru/laghu, a "
          "quantitative binary that its tradition really does constrain")
    check("Sanskrit exposes an authoritative mapped line analysis",
          hasattr(PH.get("san"), "analyse_line") and
          hasattr(PH.get("san"), "syllabify_line"))
    check("...deliberately NOT `line_syllables`, which msa already has and "
          "which returns an int",
          hasattr(PH.get("msa"), "line_syllables")
          and isinstance(PH.get("msa").line_syllables(samples["msa"]), int),
          "a duck-typed hook keys on a NAME; this one collided with an "
          "existing method of a different return type on its first sweep")


def test_the_cycle_helpers_refuse_the_same_way_the_cycle_does():
    print("\n15. quality/meter.py's new head arithmetic")
    check("is_head answers on a declared grouping and None on an undeclared",
          SEVEN.is_head(0) and SEVEN.is_head(3) and not SEVEN.is_head(1)
          and SEVEN_UNDECL.is_head(0) is None)
    check("it WRAPS, so a span crossing a barline is one coordinate",
          SEVEN.is_head(7) and SEVEN.is_head(10) and not SEVEN.is_head(8))
    check("heads_between returns () for a real empty span and None for "
          "undeclared",
          SEVEN.heads_between(1, 3) == ()
          and SEVEN_UNDECL.heads_between(0, 7) is None,
          "() is an answer; None is a refusal, and collapsing them is "
          "doctrine 28")
    check("a span starting mid-bar reports the heads it actually covers",
          SEVEN.heads_between(F(11, 2), F(11, 2) + 7) == (F(7), F(10), F(12)))
    check("group_at separates 3+2+2 from 2+2+3 at the same pulse",
          SEVEN.group_at(4) == (1, F(1))
          and Cycle(pulses=7, unit=8, groups=(2, 2, 3)).group_at(4) == (2, F(0)),
          "pulse 4 is inside group 1 of one meter and the HEAD of group 2 of "
          "the other — the whole reason a grouping is declared")
    check("note_value is exact and reads the declared unit",
          SEVEN.note_value(1) == F(1, 8) and FOUR.note_value(1) == F(1, 4)
          and Cycle(pulses=4, unit=3).note_value(1) == F(1, 3),
          "a non-power-of-two denominator is a note value too")


def test_strip_parens_reaches_the_english_syllable_path():
    print("\n16. `read_line`'s ENGLISH branch reads `strip_parens`, not just "
         "`_chunks` -- FOUND checking a real voice-attribution line, FIXED "
         "in the same round: `_english_lexicon()` was a single cached "
         "Lexicon built with the constructor default, so every call reused "
         "the FIRST `strip_parens` value ever passed regardless of what a "
         "later caller declared")
    (spoken,) = _need("test_fit/strip_parens", _certain, syl=(4, 9))
    voiced = f"({spoken})"
    check("strip_parens=False reads real syllables from a whole-line "
          "parenthetical",
          len(read_line(voiced, strip_parens=False).units) > 0,
          f"{len(read_line(voiced, strip_parens=False).units)} units read")
    check("strip_parens=True (the default) still reads none -- unchanged, "
          "this is a non-sung aside unless declared otherwise",
          len(read_line(voiced).units) == 0)
    check("calling strip_parens=False and then True in either order gives "
          "the same two answers -- the cache is keyed on the value, not "
          "overwritten by whichever call happened first",
          len(read_line(voiced).units) == 0 and
          len(read_line(voiced, strip_parens=False).units) > 0 and
          len(read_line(voiced).units) == 0)


def test_the_placement_codes_no_test_reached():
    """Three codes `fit_song` emits that nothing exercised.

    An audit of all 58 finding codes in this repo found 12 with no test; four
    were this module's. All three below turned out REACHABLE from an ordinary
    blueprint -- the gap was coverage. The fourth, PROMINENCE_OFF_HEAD, is not:
    it needs `beatgrid=`, which `fit_song` does not accept and which exactly
    one caller in the repo passes (test_fit.py, below). That asymmetry is the
    point of pinning these: without a case, an untested code and an unreachable
    one look identical. THE CASE ITSELF is
    `test_prominence_off_head_can_fire_and_can_stay_silent`, immediately after
    this one -- the signature check below says where the code cannot be asked
    and is silent on whether it can fire anywhere, which is the same shape as
    a guard that could never fire at all.

    Note the ownership route. `from_blueprint` reads a TOP-LEVEL "lines" key,
    and a line names its section with "section". That is what lets a line be
    OWNED by a section it starts before -- own it by bar instead and the line
    is silently reassigned, and START_BEFORE_SECTION can never be asked.
    """
    print("\n  the placement codes no test reached")
    sub = Subdivision(slots_per_pulse=2, source="test_fit placement codes")

    def codes(lines):
        # `"meter": "4/4"` at TOP LEVEL is read by nothing — this fixture
        # only ever got 4/4 from the silent section default, which is the
        # defect `ASSUMED_METER` closes. Declared on the section now.
        bp = {"bpm": 120,
              "sections": [{"name": "V", "function": "verse",
                            "start_bar": 5, "bars": 4,
                            "meter": {"beats": 4, "unit": 4}}],
              "lines": lines}
        res = fit_song(bp, subdivision=sub)
        fs = res.findings() if callable(res.findings) else res.findings
        return {f.code for f in fs}

    first, second, third, fourth = _draw("test_fit/placement_codes", 4,
                                         syl=(3, 8))
    c = codes([{"text": first, "bar": 2, "beat": 1,
                "duration": 1, "section": "V"}])
    check("START_BEFORE_SECTION fires when a line precedes its own section",
          "START_BEFORE_SECTION" in c, f"codes: {sorted(c)}")

    c = codes([{"text": second, "bar": 8, "beat": 4,
                "duration": 1, "section": "V"}])
    check("LATE_ENTRY fires on a line entering at the section's end",
          "LATE_ENTRY" in c, f"codes: {sorted(c)}")

    c = codes([{"text": third, "bar": 5, "beat": 1,
                "duration": 16, "section": "V"},
               {"text": fourth, "bar": 5, "beat": 2,
                "duration": 8, "section": "V"}])
    check("OVERLAPPING_SPANS fires when two lines share bar-time",
          "OVERLAPPING_SPANS" in c, f"codes: {sorted(c)}")

    # The asymmetry, pinned so it cannot be mistaken for a coverage gap: the
    # beatgrid tier is API-only. If fit_song ever grows the parameter this
    # check fails, which is the moment to give PROMINENCE_OFF_HEAD a real case.
    import inspect as _inspect
    check("fit_song still takes no beatgrid= (tier 3 is API-only)",
          "beatgrid" not in _inspect.signature(fit_song).parameters,
          "PROMINENCE_OFF_HEAD/BEATGRID_INCOMPLETE are reachable from "
          "fit_line only -- no blueprint and no CLI verb can ask them")


def test_prominence_off_head_can_fire_and_can_stay_silent():
    """The fourth code, and the one the check above only pinned NEGATIVELY.

    "fit_song takes no beatgrid=" says where the code CANNOT be asked. It does
    not say the code can be asked anywhere, and a signature assertion passes
    just as happily against a guard that could never fire (doctrine 48 -- the
    `SINGLE_USE_RECURRED` shape). So this gives tier 3 the case it never had,
    in BOTH directions on ONE line and ONE cycle: the same four syllables under
    two complete BeatGrids, one that puts every prominent unit on a group head
    and one that does not. A check that only ever fires is decoration in the
    other direction.

    The grids are COMPLETE on purpose. The one BeatGrid case this module
    already had (test 10) is PARTIAL, so it reaches BEATGRID_INCOMPLETE and
    stops -- the refusal is raised before `prom_off` has every unit to look at.
    """
    print("\n  PROMINENCE_OFF_HEAD -- tier 3's own case, both directions")
    from quality.declared_inputs import BeatGrid
    p = _place(duration=7)                       # 7/8 as 3+2+2: heads 0, 3, 5

    # A four-syllable line read prominent at indices 1 and 3 (weak, strong,
    # weak, strong): the first drawn line the reader reads that way.
    (road,) = _need("test_fit/prominence_off_head",
                    lambda l: _certain(l) and read_line(l).pattern() == "././",
                    syl=4, k=400)

    def at(pos, derived="notation"):
        return fit_line(road, p, line_index=0, beatgrid=BeatGrid(
            cycle=SEVEN, positions=pos, derived_from=derived,
            source="STRUCTURE DEMO — a setting decided in this test"))

    def hit(f):
        return [x for x in f.findings if x.code == "PROMINENCE_OFF_HEAD"][0]

    OFFGRID = {(0, 0): F(0), (0, 1): F(1), (0, 2): F(2), (0, 3): F(3)}
    off = at(OFFGRID)
    on = at({(0, 0): F(0), (0, 1): F(3), (0, 2): F(4), (0, 3): F(5)})
    check("a prominent unit off a head under a COMPLETE grid is reported",
          "PROMINENCE_OFF_HEAD" in _codes(off)
          and "BEATGRID_INCOMPLETE" not in _rcodes(off),
          hit(off).evidence)
    check("...and the same line on the same cycle is SILENT when the grid "
          "puts both prominent units on heads",
          "PROMINENCE_OFF_HEAD" not in _codes(on),
          "the check can fail, which is what makes the firing case evidence")
    check("the count is a count of UNITS, not of lines or of heads",
          "1 prominent unit(s)" in hit(off).message
          and "unit indices [1]" in hit(off).evidence)
    check("an ASSERTED grid stamps the finding conditional and a NOTATION one "
          "does not — doctrine 4, and it is the same finding either way",
          "ASSERTED" in hit(at(OFFGRID, derived="asserted")).conditional_on
          and not hit(off).conditional_on)


def test_overlap_is_asked_of_a_flat_line_list_not_only_of_a_songfit():
    """OVERLAPPING_SPANS reached ONE surface, and the loop is not it.

    `fit_song` emits this code and `lyric_harness.py`'s `fit` verb calls
    `fit_song`, so the CLI can ask it. `revise.Reviser._meter_findings` -- the
    path EVERY loop verb runs (`brief`, `verify`, `revise`, `song`) and the
    Python API's `Reviser.inspect(blueprint=...)` -- calls `fit_line` per line
    and never builds a `SongFit`, and `fit_line` structurally cannot see a
    relation BETWEEN lines. So a blueprint whose spans collide reports
    OVERLAPPING_SPANS through `fit` and reports nothing at all through the
    revision loop, on the same file. That is this repo's own recurring defect
    (CLAUDE.md, "THE BUILT-AND-TESTED WAS NOT THE REACHABLE").

    `overlap_findings` is the fix's half that lives in this file: the check now
    takes the FLAT list of `LineFit` both callers actually hold, so wiring it
    into `_meter_findings` (that file is not this cell's to write) is a call
    rather than a second copy of the arithmetic.
    """
    print("\n  overlap: the check takes the object BOTH surfaces hold")
    held, over = _draw("test_fit/overlap_flat_list", 2, syl=(6, 10))
    # top-level "meter" is read by nothing; declare it where it is consulted
    bp = {"bpm": 120,
          "sections": [{"name": "V", "function": "verse",
                        "start_bar": 1, "bars": 8,
                        "meter": {"beats": 4, "unit": 4}}],
          "lines": [{"text": held,
                     "bar": 1, "beat": 1, "duration": 16, "section": "V"},
                    {"text": over,
                     "bar": 1, "beat": 2, "duration": 8, "section": "V"}]}
    _secs, places = from_blueprint(bp)
    fits = [fit_line(p.text, p, line_index=i) for i, p in enumerate(places)]
    ov = overlap_findings(fits)
    check("the flat list — what `_meter_findings` holds — answers on its own",
          set(ov) == {0, 1}
          and all(f.code == "OVERLAPPING_SPANS" for fs in ov.values()
                  for f in fs),
          "no SongFit, no SectionFit, no blueprint reader — just the LineFits")
    check("...and it is the SAME answer `fit_song` folds in",
          [f.evidence for f in fit_song(bp).lines[0].findings
           if f.code == "OVERLAPPING_SPANS"] == [f.evidence for f in ov[0]])
    check("both members are told, not just the later one",
          repr(over) in ov[0][0].evidence
          and repr(held) in ov[1][0].evidence)
    # `SectionFit.overlaps()` keeps its own copy of the span arithmetic because
    # `table()` wants a COUNT. Pin the two against each other so they cannot
    # drift into disagreeing about what an intersection is.
    song = fit_song(bp)
    n = sum(1 for l in song.lines for f in l.findings
            if f.code == "OVERLAPPING_SPANS")
    pairs = sum(len(s.overlaps()) for s in song.sections)
    check("`overlaps()` and `overlap_findings` agree on the same song",
          n == 2 * pairs,
          f"{n} findings against {pairs} pair(s), two findings per pair")
    # GAP CLOSED 2026-08-13, and this is the positive check the standing-gap
    # check named as its own replacement. It was written as a NEGATIVE --
    # "`overlap_findings` not in the source of `_meter_findings`" -- so that
    # wiring it would fail loudly rather than leave a stale assertion passing
    # for the wrong reason. It failed on the first run after the wiring, which
    # is the whole point of writing a gap down as an executable fact instead of
    # a comment.
    import lyric_harness as _LH
    import quality.schemes as _SC
    from quality import revise as RV
    _rv = RV.Reviser(_LH.Lexicon(), _LH.Declaration())
    _lines = [l["text"] for l in bp["lines"]]
    _m = _SC.mandate([[1, 2]], n_lines=len(_lines))
    _res = _rv.inspect(_lines, _m, blueprint=bp,
                       subdivision=Subdivision(slots_per_pulse=2,
                                               source="test"))
    _codes = [f.code for fs in _res["per_line"].values() for f in fs]
    check("the revision loop now sees an overlap the `fit` verb sees",
          "OVERLAPPING_SPANS" in _codes,
          "`Reviser.inspect` reached it through `fit.overlap_findings`, the "
          "same function `fit_song` calls -- one check, two surfaces. Before "
          "the wiring `fit` printed `over 1` on this blueprint and `song` "
          "printed five meter findings and never mentioned it")
    check("...and it is a NOTE, because fit.py marks an overlap satisfiable",
          all(f.severity == "note" for fs in _res["per_line"].values()
              for f in fs if f.code == "OVERLAPPING_SPANS"),
          "two vocal parts sharing a pulse is legal; revise.py makes no "
          "severity decision of its own here (doctrine 96)")


def test_uncovered_bars_asked_of_a_flat_list_not_only_of_a_songfit():
    """`uncovered_bars` reached ONE surface, and the loop is not it.

    The identical shape `overlap_findings` was in, one relation further out,
    and it survived the extraction that fixed the other: `SectionFit.
    uncovered_bars` is a METHOD on the object `revise.Reviser._meter_findings`
    never builds, so `SongFit.table` -> `fit.report` -> the `fit` verb was the
    whole of its reach. Coverage is a relation between a SECTION and the lines
    declared in it, so `fit_line` cannot produce it from inside one line —
    which is word for word the argument `overlap_findings`'s own docstring
    makes, ending "Written as a method on `SongFit` this check would have
    stayed unreachable from the revision loop."

    THE THREE THINGS THIS PINS, in the order they can break:
      1. the finding and the table column are ONE definition (`_uncovered_
         bars`), so the `fit` verb's `empty bars` column and the loop's
         finding cannot report two different sets of bars;
      2. the flat `LineFit` list answers on its own, which is what makes the
         wiring in `revise.py` a call and not a second copy;
      3. a section with NO LINES — the archetypal empty instrumental — is
         reachable only through the declared `sections` argument, so dropping
         that argument silently deletes the case the check is named after.
    """
    print("\n  uncovered bars: a SECTION-level relation, taken off the flat "
          "list")
    from quality.fit import _uncovered_bars, uncovered_bar_findings
    tag = "test_fit/uncovered_bars_flat_list"
    first_line, second_line = _draw(tag, 2, syl=(6, 10))
    bp = {"bpm": 120, "meter": "4/4",
          "sections": [{"name": "V", "function": "verse",
                        "start_bar": 1, "bars": 8,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}},
                       {"name": "SOLO", "start_bar": 9, "bars": 4,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": first_line,
                     "bar": 1, "beat": 1, "duration": 8, "section": "V"},
                    {"text": second_line,
                     "bar": 7, "beat": 1, "duration": 8, "section": "V"}]}
    secs, places = from_blueprint(bp)
    fits = [fit_line(p.text, p, line_index=i) for i, p in enumerate(places)]

    ub = uncovered_bar_findings(fits, secs)
    check("the flat list plus the declared sections — what `_meter_findings` "
          "holds — answers on its own",
          [f.code for f in ub] == ["UNCOVERED_BARS", "UNCOVERED_BARS"]
          and "3, 4, 5, 6" in ub[0].message
          and "9, 10, 11, 12" in ub[1].message,
          "no SongFit and no SectionFit: every coordinate it needs "
          "(`section`, `section_start_bar`, `section_bars`, `cycle`) is "
          "already on the Placement. "
          f"{[f.message for f in ub]}")
    check("the LINELESS section is found, and ONLY the `sections` argument "
          "can find it — it contributes no LineFit at all",
          [f.code for f in uncovered_bar_findings(fits)] == ["UNCOVERED_BARS"],
          "dropped, `SOLO` disappears: an 8-bar instrumental declared and "
          "never written to is the archetypal case, and it is exactly the "
          "one a flat-list-only signature cannot see")

    # ONE DEFINITION, NOT TWO THAT AGREE TODAY. `SongFit.table`'s column and
    # the finding must be the same tuple, computed by the same function.
    song = fit_song(bp)
    rows = {r["section"]: r["uncovered_bars"] for r in song.table()}
    check("the `empty bars` table column and the finding are the same bars, "
          "because both go through `_uncovered_bars`",
          rows == {"V": (3, 4, 5, 6), "SOLO": (9, 10, 11, 12)}
          and all(str(b) in f.message
                  for f in song.section_findings for b in rows[
                      f.message.split("section ")[1].split("'")[1]]),
          f"{rows}")
    check("`SectionFit.uncovered_bars` still answers, and the shared helper "
          "reproduces it span for span",
          all(s.uncovered_bars() == _uncovered_bars(
              [(l.placement.start, l.placement.end) for l in s.lines],
              s.cycle.pulses, s.bars, s.start_bar) for s in song.sections))

    # THE COUNT IT MUST NOT INFLATE (doctrine 79/91). `SongFit.findings()` is
    # the per-LINE set; a caller counting it is counting lines with something
    # wrong, and a bar nobody sings is not one of those.
    check("it is NOT folded into `SongFit.findings()` — a section fact in a "
          "per-line count would charge lines that are individually correct",
          "UNCOVERED_BARS" not in {f.code for f in song.findings()}
          and len(song.section_findings) == 2,
          f"{len(song.section_findings)} section finding(s), "
          f"{len(song.findings())} line finding(s)")
    check("SATISFIABLE, always — an empty bar is a rest, a break, or a "
          "melisma this layer declares itself unable to see; calling it a "
          "contradiction would be a norm nobody declared (doctrine 96)",
          all(f.satisfiable for f in song.section_findings)
          and all(f.kind == "placement" for f in song.section_findings))

    # NON-DISCRIMINATING, and it is why the gap survived: every shipped
    # blueprint places at least one line in every bar, so no existing fixture
    # could tell the wiring from its absence (doctrine 94 pointed at a
    # fixture set rather than at a rule).
    clean = fit_song(_song_blueprint(tag))
    check("NON-DISCRIMINATING: the shipped blueprint has NO uncovered bar, "
          "so it reports zero either side of the wiring",
          not clean.section_findings
          and all(r["uncovered_bars"] == () for r in clean.table()),
          "which is why nothing here could see the gap before it was built "
          "a blueprint that could")


def test_the_two_readers_refuse_a_signature_string_identically():
    """The property the shared predicate exists to establish.

    `fit.from_blueprint` and `grid.song_from_blueprint` are DELIBERATELY
    independent readers of one file -- `fit.py` builds `Placement`/`SectionFit`
    (WHERE a line sits), `grid.py` builds `Section`/`Line` with `function`
    (what a section is FOR), and neither imports the other. Independent readers
    that disagree about whether a file is READABLE are a different thing from
    independent readers that build different objects out of it, and only the
    second was ever intended. Both used to reach straight for
    `.get("beats", 4)`, so both raised `AttributeError` on `"meter": "4/4"` --
    agreeing, but by accident and in a form that named nothing. They now agree
    on purpose, through `meter.section_meter`, BYTE FOR BYTE.
    """
    print("\n  a signature STRING: one predicate, one message, two readers")
    from quality.grid import song_from_blueprint
    from quality.meter import MeterDeclarationError
    bad = os.path.join(HERE, "fixtures", "string_meter.blueprint.json")

    def caught(fn):
        try:
            fn()
        except MeterDeclarationError as e:
            return ("MeterDeclarationError", str(e))
        except Exception as e:                              # noqa: BLE001
            return (type(e).__name__, str(e))
        return ("no raise", "")

    a, b = caught(lambda: from_blueprint(bad)), caught(
        lambda: song_from_blueprint(bad))
    check("fit.from_blueprint refuses rather than raising AttributeError",
          a[0] == "MeterDeclarationError", a[0])
    check("grid.song_from_blueprint refuses rather than raising "
          "AttributeError",
          b[0] == "MeterDeclarationError", b[0])
    check("and the two messages are IDENTICAL — `song` and `grid` cannot "
          "answer differently about one file, which is the whole reason the "
          "predicate is shared rather than spelled twice",
          a == b, f"{a[1][:80]!r} vs {b[1][:80]!r}")
    check("the message names the section, the value, and its type",
          "'intro'" in a[1] and '"4/4"' in a[1] and "a string" in a[1], a[1])
    check("`fit_song` takes the same refusal, since it goes through the same "
          "reader",
          caught(lambda: fit_song(bad))[0] == "MeterDeclarationError")
    check("and it is a ValueError, so the CLI's existing blueprint-refusal "
          "handler routes it with no second handler invented",
          issubclass(MeterDeclarationError, ValueError))


def test_fit_song_reads_a_real_grid_song():
    """`from_song`'s branch, executed for the first time.

    `fit_song` has taken a Song since it was written -- `hasattr(obj,
    "sections")` -- and NOTHING in this repo has ever handed it one: every
    caller passes a path or a dict, so the duck-typed branch was live code with
    no exercise at all. `grid.song_from_blueprint` builds a real `grid.Song`
    from the same fixture the dict path reads, which makes the two readers
    directly comparable rather than merely both non-crashing.
    """
    print("\n  fit_song(grid.Song) — the branch nothing had ever taken")
    from quality.grid import Line, Meter, Section, Song, song_from_blueprint
    tag = "test_fit/fit_song_grid_song"
    bp = _song_blueprint(tag)
    song, _hooks = song_from_blueprint(bp)
    sub = Subdivision(2, source=SOURCE)
    a = fit_song(song, subdivision=sub)
    b = fit_song(bp, subdivision=sub)
    check("a grid.Song and the blueprint it was read from give the same "
          "sections and the same line counts",
          [(s.name, s.bars, s.start_bar, len(s.lines)) for s in a.sections]
          == [(s.name, s.bars, s.start_bar, len(s.lines)) for s in b.sections])
    check("...and the same placements, exactly — `from_song` is not a second, "
          "looser reader",
          from_song(song) == from_blueprint(bp))
    check("...and therefore the same findings",
          [(f.code, f.evidence) for f in a.findings()]
          == [(f.code, f.evidence) for f in b.findings()],
          f"{len(a.findings())} findings, "
          f"codes {sorted({f.code for f in a.findings()})}")
    # The one thing the fixture cannot reach: a Song whose lines name no
    # section, so `from_song`'s OWN bar-range fallback has to place them.
    hand = Song(sections=[Section("v", 2, Meter(7, 8, (3, 2, 2))),
                          Section("c", 2, Meter(4, 4, (2, 2)))]).layout()
    wire, reason = _draw(tag, 2, syl=(5, 9))
    hand.lines = [Line(wire, bar=1, beat=F(1), duration=F(7)),
                  Line(reason, bar=3, beat=F(1), duration=F(4))]
    secs, places = from_song(hand)
    check("a line naming no section is owned BY BAR, and a Meter becomes a "
          "meter.Cycle with its declared grouping",
          [p.section for p in places] == ["v", "c"]
          and [s["cycle"].signature for s in secs] == ["7/8", "4/4"]
          and secs[0]["cycle"].groups == (3, 2, 2))



def test_remaining_inert_coordinate_is_measured_not_asserted():
    """The remaining inert prominence coordinate is re-derived, not assumed."""
    print("\n  INERT — prominence remains inert; tempo is wired")
    want = {"fit.PROMINENCE_UNDECIDED"}
    check("remaining entries name their SUBJECTS, and each names one "
          "of the three blockers",
          {e.field for e in FIT.INERT} == want
          and all(e.blocker in ("build", "obtain", "disjoint")
                  for e in FIT.INERT)
          and all(e.reason and e.activates_when and e.measured
                  for e in FIT.INERT),
          {e.field: e.blocker for e in FIT.INERT})

    # MISSING.md C-5 is now live in BOTH directions: seconds or NO_TEMPO.
    from quality.tempo import Tempo, TempoMap
    check("tempo is wired, and no longer declared inert",
          TempoMap(((0, Tempo(120, "1/4", "test")),)).seconds_between(0, 1) == 2
          and TempoMap().seconds_between(0, 1).code == "NO_TEMPO")

    # --- PROMINENCE_UNDECIDED: the branch WORKS; nothing feeds it.
    from quality.phonology import Readings

    class _Syl:
        def __init__(self, text, prom):
            self.text, self.prominence, self.moras = text, prom, 1

    tag = "test_fit/remaining_inert"
    # A drawn line of at least four words, two of which (by position) the
    # constructed phonology reads with an unresolved, two-valued prominence.
    (said,) = _need(tag, lambda l: len(CL.words_of(l)) >= 4, syl=(5, 9))
    said_words = CL.words_of(said)
    marked = set(random.Random(f"{CL.seed()}/{tag}").sample(
        range(len(said_words)), 2))

    class _Undecided:
        language, grid_unit = "eng", "syllable"
        prominence_rule = "constructed for this check"
        def prominences(self, w):
            return "/"
        def syllabify_line(self, text):
            return [_Syl(w, Readings({0, 1}) if i in marked else 0)
                    for i, w in enumerate(text.split())]

    live = FIT.read_line(" ".join(said_words), phon=_Undecided())
    check("the branch is LIVE when fed a multi-valued `Readings` — this is "
          "not dead code, it is code with no producer",
          len(live.prominence_undecided) == 2 and "?" in live.pattern(),
          f"{len(live.prominence_undecided)} undecided, "
          f"pattern {live.pattern()!r}")

    # ...and the shipped English leaves a prominence open only where the
    # dictionary's own parses disagree on it. The lines come from the
    # collection, set apart by what the dictionary's parses of their words
    # disagree on (`_open_kind`): a line whose only open word is STRESS-OPEN
    # (its parses carry more than one prominence pattern), or whose only open
    # word is NUCLEUS-ONLY (its parses differ and carry one).
    def lone(line, k):
        return k in _kinds(line) and _kinds(line) <= {k, "plain"}

    @functools.lru_cache(maxsize=None)
    def open_alone(word):
        """The reader leaves this word's stress open read on its own."""
        return bool(FIT.read_line(word).prominence_undecided)

    # The reader folds some of the dictionary's stress variants away (an
    # adverb's secondary stress, say), so which stress-open words it leaves
    # open is the READER's judgement: the lines drawn are those holding a
    # word it leaves open alone, and the check is that the open stress
    # survives the line around it.
    stress_open = _firsts(
        tag, lambda l: lone(l, "stress-open") and any(
            _open_kind(w) == "stress-open" and open_alone(w)
            for w in CL.words_of(l)), 6, syl=(5, 12), k=8000)
    nucleus_only = _firsts(tag, lambda l: lone(l, "nucleus-only"), 4,
                           syl=(5, 12), k=4000)
    check("the shipped reader preserves an unresolved noun/verb stress",
          len(stress_open) == 6 and all(
              FIT.read_line(l).prominence_undecided for l in stress_open),
          [FIT.read_line(l).pattern() for l in stress_open])
    check("nucleus-only ambiguity leaves its prominence decidable",
          len(nucleus_only) == 4 and not any(
              FIT.read_line(l).prominence_undecided for l in nucleus_only),
          [FIT.read_line(l).pattern() for l in nucleus_only])


def test_the_fit_judges_one_whole_reading_at_a_time():
    """THE ANY-READING RULE (owner ruling 2026-10-01, HANDBOOK.md standing
    rule 5), brought to the meter 2026-10-04: a word whose dictionary
    readings disagree no longer leaves its line unjudged."""
    print("\n  ANY READING — the fit judges a line one whole reading at a time")
    import itertools
    import math
    tag = "test_fit/any_reading"

    def totals(line):
        """-> (first-listed total, shortest total) over the dictionary's
        parses, or None when a word has none."""
        ws = CL.words_of(line)
        if not ws or not all(_parses(w) for w in ws):
            return None
        return (sum(_parses(w)[0][0] for w in ws),
                sum(min(n for n, _ in _parses(w)) for w in ws))

    def disputed_line(l):
        """The dictionary's parses of one of its words disagree on the
        syllable count, no content word is open on stress, the first-listed
        reading fits sixteen slots, and the readings to search stay few."""
        t = totals(l)
        if t is None or not t[1] < t[0] <= 16 or t[1] < 5:
            return False
        if "stress-open" in _kinds(l) or _kinds(l).isdisjoint({"count-open"}):
            return False
        u = read_line(l)
        return (bool(u.disputed) and
                math.prod(len(d.readings) for d in u.disputed) <= 24)

    lines = _need(tag, disputed_line, 4, syl=(7, 14), k=400)
    line = lines[0]
    first, shortest = totals(line)
    lu = read_line(line)
    count_open = {w for w in CL.words_of(line)
                  if _open_kind(w) == "count-open"}
    check("the calibration reader is unchanged: it still leaves the "
          "disputed counts out (meter_bands keeps its population)",
          {r.cause for r in lu.refused} == {"UNRESOLVED_READING"}
          and {s.word.lower() for s in lu.disputed} >= count_open,
          f"{[r.token for r in lu.refused]}")
    sub = Subdivision(1, source=SOURCE)
    roomy = fit_line(line, _place(cycle=FOUR, duration=16, bars=4),
                     subdivision=sub)
    first_listed = [f"{w} = {_parses(w)[0][0]} syllable" for w in count_open]
    check("the fit refuses neither the count nor the stresses, and says "
          "which reading it judged (the first-listed, which fits)",
          not ({"COUNT_IS_A_LOWER_BOUND", "PROMINENCE_UNDECIDED"} & _rcodes(roomy))
          and roomy.count == first
          and all(r in roomy.units.describe_reading().lower()
                  for r in first_listed),
          roomy.units.describe_reading())
    tight = fit_line(line, _place(cycle=FOUR, duration=shortest, bars=4),
                     subdivision=sub)
    shortest_listed = [f"{w} = {min(n for n, _ in _parses(w))} syllable"
                       for w in count_open]
    check("with exactly the shortest reading's slots, the first-listed "
          "reading does not fit and the shortest does, so the line FITS and "
          "no SLOTS_EXCEEDED stands",
          tight.satisfiable and tight.count == shortest < first
          and "SLOTS_EXCEEDED" not in _codes(tight)
          and all(r in tight.units.describe_reading().lower()
                  for r in shortest_listed),
          f"{_codes(tight)} {tight.units.describe_reading()}")
    short = fit_line(line, _place(cycle=FOUR, duration=shortest - 1, bars=4),
                     subdivision=sub)
    check("one slot fewer: no reading fits, and the flag stands",
          "SLOTS_EXCEEDED" in _codes(short) and not short.satisfiable)
    nonword = CL.nonword(tag)
    oov = fit_line(f"{line} {nonword}", _place())
    check("a word no dictionary reads is still refused (the ruling does not "
          "license a guess)", "COUNT_IS_A_LOWER_BOUND" in _rcodes(oov)
          and nonword in [r for r in oov.refusals
                          if r.code == "COUNT_IS_A_LOWER_BOUND"][0].missing)

    # The search tries two readings, not every combination. Checked against
    # every combination: no whole reading fails fewer declarations than the
    # one `fit_line` reports, over lines, spans and subdivisions.
    worse = []
    for text in lines:
        u = read_line(text)
        disputed = u.disputed
        for dur in range(4, 17):
            for s in (None, Subdivision(1, source=SOURCE),
                      Subdivision(2, source=SOURCE)):
                p = _place(cycle=FOUR, duration=dur, bars=4)
                got = sum(not f.satisfiable
                          for f in fit_line(u, p, subdivision=s).findings)
                best = min(
                    sum(not f.satisfiable for f in fit_line(
                        u.whole(lambda seg, c=dict(zip(map(id, disputed), ks)):
                                c[id(seg)]), p, subdivision=s).findings)
                    for ks in itertools.product(
                        *[range(len(d.readings)) for d in disputed]))
                if got != best:
                    worse.append((dur, s and s.s, got, best))
    check("no combination of readings meets more of the declaration than "
          "the one the fit reports", not worse, f"{worse[:3]}")


def test_the_density_notes_count_the_line_not_the_bar():
    """Bug hunt F7 (2026-11-20): CROWDED and SPARSE printed the BAR's pulses
    while their arithmetic used the LINE's span, so an 8-pulse line in 4/4
    read "14 syllables over 4 pulses" and "6 over 4 leaves 2 unaccounted".
    The note now names the span it counts.

    Every witness is drawn by seed: the bar size, the line's span, the
    syllable count, and the words, from the whole dictionary (each has one
    reading of one syllable, so k of them are k syllables)."""
    print("\nF7. the density notes count the line's own pulses")
    import random
    from lyric_harness import Lexicon
    ents = Lexicon().entries
    mono = sorted(w for w, rs in ents.items()
                  if w.isalpha() and w.islower() and len(w) > 1
                  and len(rs) == 1
                  and sum(ph[-1:].isdigit() for ph in rs[0]) == 1)
    rng = random.Random(f"{CL.seed()}/test_fit/F7")
    words = rng.sample(mono, 64)
    bad, n_crowded, n_sparse, n_off_bar = [], 0, 0, 0
    for _ in range(40):
        pulses = rng.randint(2, 9)
        cyc = Cycle(pulses=pulses, unit=rng.choice((4, 8)), groups=(pulses,))
        bars = rng.randint(1, 4)
        span = rng.randint(1, pulses * bars)
        n_off_bar += span != pulses
        place = Placement(cycle=cyc, bar=1, beat=F(1), duration=F(span),
                          section="demo", section_start_bar=1,
                          section_bars=bars)
        counts = [("CROWDED", span + rng.randint(1, span))]
        if span > 1:
            counts.append(("SPARSE", rng.randint(1, span - 1)))
        for code, k in counts:
            line = " ".join(rng.choice(words) for _ in range(k))
            got = [f for f in fit_line(line, place).findings if f.code == code]
            want = f"{k} syllables over {FIT._num(span)} pulses"
            if code == "SPARSE":
                want += f" leaves {FIT._num(span - k)} pulses"
                n_sparse += bool(got)
            else:
                n_crowded += bool(got)
            if not got or not got[0].evidence.startswith(want):
                bad.append((code, pulses, span, k,
                            got[0].evidence[:60] if got else None))
    check("CROWDED and SPARSE name the line's own span, the number their "
          "arithmetic uses, not the bar's pulses (bug hunt F7)",
          not bad and n_crowded and n_sparse and n_off_bar,
          f"{n_crowded} CROWDED, {n_sparse} SPARSE, {n_off_bar} spans off "
          f"the bar's size; wrong: {bad[:3]}")


def test_a_flag_only_the_timing_clears_is_filed_on_the_song():
    """Bug hunt F8 (owner's ruling 2026-11-21: not meter, still blocks).
    ZERO_DURATION, BEAT_OUTSIDE_CYCLE, START_BEFORE_SECTION, OVERRUNS_SECTION
    and START_OFF_GRID say the TIMING a blueprint declares cannot be met,
    whatever words the line holds. They were filed on the line, so the brief
    asked the writer to reword a line no wording can fix. Each is now one
    whole-song flag naming its lines and saying the timing must change;
    SLOTS_EXCEEDED, which fewer syllables do clear, stays on its line. The
    loop's whole-song repair, which asks for new words, is never offered
    for them.

    Every witness is drawn by seed: the meter, the section, the lines and
    their words (from the whole dictionary, one reading of one syllable
    each), which line is broken and by how much."""
    print("\nF8. a flag only the timing can clear is filed on the whole song")
    import random
    import lyric_harness as _LH
    import quality.schemes as _SC
    from quality import loop as LP
    from quality import revise as RV
    lex = _LH.Lexicon()
    mono = sorted(w for w, rs in lex.entries.items()
                  if w.isalpha() and w.islower() and len(w) > 1
                  and len(rs) == 1
                  and sum(ph[-1:].isdigit() for ph in rs[0]) == 1)
    rng = random.Random(f"{CL.seed()}/test_fit/F8")
    words = rng.sample(mono, 64)
    rv = RV.Reviser(lex, _LH.Declaration())
    s = 2
    sub = Subdivision(slots_per_pulse=s, source="test_fit F8")

    def drawn():
        pulses = rng.randint(2, 7)
        start, bars = rng.randint(2, 6), rng.randint(2, 4)
        n = rng.randint(2, 5)
        lines = [{"text": " ".join(rng.choice(words)
                                   for _ in range(rng.randint(1, pulses * s))),
                  "bar": start + i % bars, "beat": 1, "duration": pulses,
                  "section": "V"} for i in range(n)]
        bp = {"bpm": 120, "lines": lines,
              "sections": [{"name": "V", "function": "verse",
                            "start_bar": start, "bars": bars,
                            "meter": {"beats": pulses, "unit": 4}}]}
        return bp, pulses, start, bars

    def broken(code, line, pulses, start, bars):
        if code == "ZERO_DURATION":
            return dict(line, duration=0)
        if code == "BEAT_OUTSIDE_CYCLE":
            return dict(line, beat=pulses + 1 + rng.randint(0, 2),
                        duration=1)
        if code == "START_BEFORE_SECTION":
            return dict(line, bar=start - rng.randint(1, start - 1),
                        duration=1)
        if code == "OVERRUNS_SECTION":
            left = (start + bars - line["bar"]) * pulses
            return dict(line, duration=left + rng.randint(1, pulses))
        beat = rng.randint(1, pulses - 1)
        return dict(line, beat=float(F(2 * beat * s + 1, 2 * s)), duration=1)

    bad, offered = [], []

    def stub_group(gb):
        offered.append(tuple(f.code for f in gb.whole))
        return None

    # A zero length never reaches the grader: the blueprint is refused at
    # the door ("line duration must be positive"), so the codes a blueprint
    # can carry are the other four. The fifth stays in the set for callers
    # of `fit_line` that build a placement themselves.
    bp, pulses, start, bars = drawn()
    bp["lines"][0] = broken("ZERO_DURATION", bp["lines"][0], pulses, start,
                            bars)
    try:
        from_blueprint(bp)
        door = None
    except ValueError as exc:
        door = str(exc)
    check("a zero length is refused with the blueprint, before any grade",
          door == "line duration must be positive", f"{door!r}")
    reachable = sorted(FIT.TIMING_ONLY - {"ZERO_DURATION"})
    for code in reachable:
        for _ in range(3):
            bp, pulses, start, bars = drawn()
            t = rng.randrange(len(bp["lines"]))
            bp["lines"][t] = broken(code, bp["lines"][t], pulses, start, bars)
            bp["lines"][t]["text"] = rng.choice(words)
            lines = [l["text"] for l in bp["lines"]]
            m = _SC.mandate([[1, 2]], n_lines=len(lines))
            res = rv.inspect(lines, m, blueprint=bp, subdivision=sub)
            on_line = [ln for ln, fs in res["per_line"].items()
                       for f in fs if f.code == code]
            song = [f for f in res["whole"] if f.code == code]
            if (on_line or len(song) != 1 or song[0].severity != "flag"
                    or list(song[0].locations) != [t + 1]
                    or RV.TIMING_ONLY_ADVICE not in song[0].message):
                bad.append((code, t + 1, on_line,
                            [(f.severity, f.locations, f.message[:80])
                             for f in song]))
    check("each timing-only flag is one whole-song FLAG naming its line and "
          "saying the timing must change, never a flag on the line "
          "(bug hunt F8)", not bad, f"{bad[:3]}")

    # Control: too many syllables for the slots is the words' to fix.
    bp, pulses, start, bars = drawn()
    t = rng.randrange(len(bp["lines"]))
    bp["lines"][t]["text"] = " ".join(rng.choice(words)
                                      for _ in range(pulses * s + 1))
    lines = [l["text"] for l in bp["lines"]]
    res = rv.inspect(lines, _SC.mandate([[1, 2]], n_lines=len(lines)),
                     blueprint=bp, subdivision=sub)
    check("...while SLOTS_EXCEEDED, which fewer syllables clear, stays a "
          "flag on its own line",
          any(f.code == "SLOTS_EXCEEDED" and f.severity == "flag"
              for f in res["per_line"].get(t + 1, ()))
          and not any(f.code == "SLOTS_EXCEEDED" for f in res["whole"]),
          f"line {t + 1}")

    # The loop: the song's only flag is a timing one, so no line is asked
    # and the whole-song repair is not offered; it still stops unfinished.
    # The draft is drawn again, by the same seed, until it carries no flag
    # before the timing is broken.
    def flags(found):
        return ([f.code for fs in found["per_line"].values() for f in fs
                 if f.severity == "flag"]
                + [f.code for f in found["whole"] if f.severity == "flag"])

    for _ in range(50):
        bp, pulses, start, bars = drawn()
        bp["lines"] = bp["lines"][:bars]
        end = rng.choice(words)
        for l in bp["lines"]:
            l["text"] = rng.choice(words)
        # One group, lines 1 and 2 ending on one word: a word may rhyme
        # with itself (owner's ruling 2026-11-20).
        for l in bp["lines"][:2]:
            l["text"] = f"{rng.choice(words)} {end}"
        lines = [l["text"] for l in bp["lines"]]
        m = _SC.mandate([[1, 2]], n_lines=len(lines))
        if not flags(rv.inspect(lines, m, blueprint=bp, subdivision=sub)):
            break
    t = rng.randrange(len(bp["lines"]))
    code = rng.choice(reachable)
    bp["lines"][t] = broken(code, bp["lines"][t], pulses, start, bars)
    got = LP.revise_loop(rv, lines, m, blueprint=bp, subdivision=sub,
                         propose_group=stub_group)
    check("...and the loop asks no new words for it, yet does not finish: "
          "it stops on the song's standing flag",
          got.stop_reason == "whole_draft_unresolved"
          and code in [f.code for f in got.whole_flags]
          and not any(code in o for o in offered),
          f"{code} on line {t + 1}: stop {got.stop_reason}, offered "
          f"{offered}")

    # No question names it (R2's point, 2026-11-22): a question's words are
    # hashed so a held run can resume, and every line's question lists the
    # whole-draft findings the rewrite must keep. A timing-only flag is
    # left out of that list, as it is left out of the whole-song repair.
    # Drawn: a line given one syllable too many for its room, which the
    # writer is asked about, and another line's timing broken.
    from quality.propose import render_line
    asked, kept = [], []

    def stub_line(brief, lines_now, attempt, reasons=None, whole=()):
        kept.append(tuple(f.code for f in whole))
        asked.append(render_line(brief, lines_now, whole=whole,
                                 attempt=attempt, reasons=reasons))
        return None

    bp, pulses, start, bars = drawn()
    while len(bp["lines"]) < 2:
        bp, pulses, start, bars = drawn()
    t_words, t_time = rng.sample(range(len(bp["lines"])), 2)
    bp["lines"][t_words]["text"] = " ".join(rng.choice(words)
                                            for _ in range(pulses * s + 1))
    code = rng.choice(reachable)
    bp["lines"][t_time] = broken(code, bp["lines"][t_time], pulses, start,
                                 bars)
    lines = [l["text"] for l in bp["lines"]]
    m = _SC.mandate([[1, 2]], n_lines=len(lines))
    offered.clear()
    got = LP.revise_loop(rv, lines, m, blueprint=bp, subdivision=sub,
                         propose=stub_line, propose_group=stub_group)
    named = [q for q in asked
             if code in q or RV.TIMING_ONLY_ADVICE in q]
    check("...and no question the writer is asked names it: a line's "
          "question lists the song's other flags to keep, never this one",
          asked and code in [f.code for f in got.whole_flags]
          and not any(code in k for k in kept)
          and not any(code in o for o in offered) and not named,
          f"{code} on line {t_time + 1}, too many syllables on line "
          f"{t_words + 1}: {len(asked)} question(s), kept {kept[:2]}, "
          f"offered {offered}, named in {len(named)}")


def main():
    for t in (test_the_density_notes_count_the_line_not_the_bar,
              test_the_count_is_in_the_phonologys_own_grid_unit,
              test_a_refused_token_makes_the_count_a_lower_bound,
              test_beat_and_duration_are_read_or_they_raise,
              test_the_declared_start_has_a_note_value_and_never_a_duration,
              test_an_undeclared_grouping_is_refused_and_never_conventionalised,
              test_pigeonhole_is_unconditional,
              test_prominence_is_not_stress_and_the_module_says_which,
              test_the_subdivision_is_declared_never_inferred,
              test_alignment_under_a_declared_subdivision_is_order_preserving,
              test_a_setting_is_declared_and_stamps_its_verdicts,
              test_a_refusal_cannot_be_read_as_a_negative,
              test_the_boundary_is_a_value_in_the_module,
              test_the_shipped_song,
              test_all_nine_declared_phonologies_go_through_it,
              test_the_cycle_helpers_refuse_the_same_way_the_cycle_does,
              test_strip_parens_reaches_the_english_syllable_path,
              test_the_placement_codes_no_test_reached,
              test_prominence_off_head_can_fire_and_can_stay_silent,
              test_overlap_is_asked_of_a_flat_line_list_not_only_of_a_songfit,
              test_uncovered_bars_asked_of_a_flat_list_not_only_of_a_songfit,
              test_the_two_readers_refuse_a_signature_string_identically,
              test_fit_song_reads_a_real_grid_song,
              test_an_undeclared_signature_says_so,
              test_two_sections_may_share_a_name,
              test_an_ambiguous_name_cannot_outrank_the_bar,
              test_remaining_inert_coordinate_is_measured_not_asserted,
              test_the_fit_judges_one_whole_reading_at_a_time,
              # last: it drives the revise loop, which imports
              # quality/grid.py, and test_the_shipped_song checks
              # this module resolves a blueprint without it
              test_a_flag_only_the_timing_clears_is_filed_on_the_song):
        t()
    print("\n" + "=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILURES:")
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    print("all syllable-to-pulse regressions pass")
    return 0


def test_an_undeclared_signature_says_so():
    """`groups` refused an undeclared value; `beats`/`unit` fell to 4/4 silently.

    Half of one declaration failed safe and half failed silent, in the same
    object, under a docstring reading "Arbitrary; nothing here privileges
    4/4". The FIRST fix only disclosed it — kept 4/4, emitted a note — and a
    note is advisory to a human and invisible to an agent in a hurry, which
    swaps a silence for a shrug. The reader refuses now, and `AssumedMeter`
    is the only way past, so 4/4 is still reachable but never anonymous.
    """
    print("\n. an UNDECLARED time signature REFUSES; an assumed one is worn")
    import glob
    from quality import grid as GR
    from quality.fit import AssumedMeter, fit_song

    wire, freight = _draw("test_fit/undeclared_signature", 2, syl=(6, 9))
    bp = {"sections": [
              {"name": "v", "bars": 4, "start_bar": 1,
               "meter": {"beats": 7, "unit": 8, "groups": [3, 2, 2]}},
              {"name": "c", "bars": 4, "start_bar": 5}],
          "lines": [{"text": wire, "bar": 1,
                     "beat": 1, "duration": 4, "section": "v"},
                    {"text": freight, "bar": 5,
                     "beat": 1, "duration": 4, "section": "c"}]}

    check("an undeclared signature with no assumption REFUSES at the reader "
          "rather than falling to common time",
          _raises(lambda: fit_song(bp), "declares no time signature"))
    check("...and it is a ValueError, so the CLI turns it into `REFUSED —` "
          "exit 2 rather than a traceback",
          _raises(lambda: fit_song(bp), "nothing here privileges 4/4"))
    check("the grid reader refuses identically — the `song` verb and the "
          "`grid` verb cannot answer differently about one file",
          _raises(lambda: GR.song_from_blueprint(bp),
                  "declares no time signature"))

    check("an AssumedMeter cannot be built without naming who assumed it "
          "(`_Sourced`, checked at construction so it cannot be walked round)",
          _raises(lambda: AssumedMeter(beats=4, unit=4), "has no source"))

    am = AssumedMeter(beats=4, unit=4, source=SOURCE)
    sf = fit_song(bp, assume_meter=am)
    got = [r for r in sf.refusals() if r.code == "ASSUMED_METER"]
    check("with a SOURCED assumption the run proceeds and fires exactly once "
          "— on the silent section, not the declared one",
          len(got) == 1, f"{len(got)} refusal(s)")
    check("and it carries the source, so the assumption has a name on it",
          got and SOURCE in got[0].detail)
    check("it names what it READ and that the reading was an assumption",
          got and "4/4" in got[0].detail and "NOT because" in got[0].detail)
    check("it names the findings conditional on the assumption rather than "
          "leaving a reader to work out the blast radius",
          got and all(w in got[0].detail
                      for w in ("CROWDED", "SPARSE", "BEAT_OUTSIDE_CYCLE")))
    check("SCHEDULED, naming the key that ends it — the dataclass refuses to "
          "construct a SCHEDULED refusal that names no resolving work",
          got and got[0].status == "SCHEDULED" and "beats" in got[0].ends_with)

    # THE ASYMMETRY THAT PROMPTED THIS: both halves now behave alike.
    silent = {r.code for r in sf.sections[1].lines[0].refusals}
    declared = {r.code for r in sf.sections[0].lines[0].refusals}
    check("the assumed section reports on BOTH halves of its meter",
          "ASSUMED_METER" in silent and "UNDECLARED_GROUPING" in silent,
          sorted(silent))
    check("...and the 7/8 section that declared both reports NEITHER",
          not ({"ASSUMED_METER", "UNDECLARED_GROUPING"} & declared),
          sorted(declared))

    # BOTH READERS, or the two surfaces disagree about one song.
    song, _h = GR.song_from_blueprint(bp, assume_meter=am)
    viasong = [r for r in fit_song(song).refusals()
               if r.code == "ASSUMED_METER"]
    check("`from_song` agrees with `from_blueprint` — one song, one answer, "
          "whichever reader built it",
          len(viasong) == len(got) == 1,
          f"from_song {len(viasong)}, from_blueprint {len(got)}")
    check("`grid.Meter` carries the coordinate, so the grid path is not "
          "deciding this on its own",
          song.sections[0].meter.declared is True
          and song.sections[1].meter.declared is False)
    check("a Meter written BY HAND reports declared — a person choosing "
          "`Meter(5, 4)` HAS declared it; only a reader facing an absent key "
          "cannot tell, which is why the two blueprint readers are the only "
          "sites that ever pass False",
          GR.Meter(5, 4).declared is True)

    # NON-DISCRIMINATING, and this is why the default survived so long.
    # A FIXTURE THAT CANNOT BE READ AT ALL CANNOT DEMONSTRATE A DEFAULT, and
    # `string_meter.blueprint.json` exists precisely to be unreadable -- it is
    # the never-migrated `"meter": "4/4"` string schema, kept as a defect under
    # test. It is SKIPPED here and NAMED below rather than silently excluded,
    # because a glob that quietly drops whatever it cannot load would drop a
    # REAL fixture that broke, which is the failure this check exists to catch.
    unreadable = []
    trips = []
    for p in sorted(glob.glob(os.path.join(HERE, "fixtures",
                                           "*.blueprint.json"))):
        try:
            refs = fit_song(p).refusals()
        except MeterDeclarationError:
            unreadable.append(os.path.basename(p))
            continue
        if [r for r in refs if r.code == "ASSUMED_METER"]:
            trips.append(p)
    check("the only fixture that refuses to load is the one shipped BROKEN "
          "on purpose -- a glob that silently dropped anything it could not "
          "read would drop a real fixture that broke",
          unreadable == ["string_meter.blueprint.json"], unreadable)
    check("NON-DISCRIMINATING: every shipped blueprint declares a meter on "
          "every section, so no existing fixture could ever have shown the "
          "default firing — the cost of refusing was 7 inline test sections "
          "and ZERO shipped blueprints, a number nobody had run",
          not trips, f"{len(trips)} fixture(s) would trip it")


# ---------------------------------------------------------------------------
# TWO SECTIONS MAY SHARE A NAME
# ---------------------------------------------------------------------------

#: verse / chorus / bridge / chorus, with BOTH choruses called `chorus` -- the
#: commonest song form in existence, and the shape under which every keying
#: site in this module answered wrongly. The two choruses are laid out
#: identically inside themselves (line k at bar start+2k), which is what makes
#: them the same tune, and is exactly why a name-keyed comparison reads every
#: line as intersecting its own return: both are 0, 8, 16 and 24 pulses from
#: their OWN downbeat, and 0 == 0.

_M44 = {"beats": 4, "unit": 4, "groups": [2, 2]}


def _repeated_name_blueprint(lines_drawn, second="chorus",
                             name_the_section=True):
    """`lines_drawn`: eleven drawn lines, four for the verse, four for the
    chorus (which returns, word for word), two for the bridge and one spare."""
    verse, chorus, bridge = (lines_drawn[:4], lines_drawn[4:8],
                             lines_drawn[8:10])

    def sec(n, bars, start, fn):
        return {"name": n, "bars": bars, "start_bar": start,
                "meter": dict(_M44), "function": fn}

    def lines(texts, start, owner):
        out = []
        for k, t in enumerate(texts):
            l = {"text": t, "bar": start + 2 * k, "beat": 1, "duration": 8}
            if name_the_section:
                l["section"] = owner
            out.append(l)
        return out

    return {"title": "t",
            "sections": [sec("verse1", 8, 1, "verse"),
                         sec("chorus", 8, 9, "chorus"),
                         sec("bridge", 6, 17, "bridge"),
                         sec(second, 8, 23, "chorus")],
            "lines": (lines(verse, 1, "verse1")
                      + lines(chorus, 9, "chorus")
                      + lines(bridge, 17, "bridge")
                      + lines(chorus, 23, second))}


def test_two_sections_may_share_a_name():
    """A NAME IS NOT AN IDENTITY, and three sites in this module keyed on one.

    `{s["name"]: s for s in secs}` keeps the LAST of two same-named sections
    and drops the first without a word, and `overlap_findings` bucketed on
    `placement.section` -- the name -- while `Placement.start` is measured from
    the SECTION'S OWN first downbeat. Measured on the blueprint above, before
    the fix:

      * `from_blueprint` gave all four lines of the FIRST chorus a section
        start bar of 23, so their offsets came out -56, -48, -40 and -32
        pulses -- a line placed before its own section began, which
        `Placement`'s docstring says can only ever be a pickup
      * `fit_song` filed every chorus line under the SECOND `SectionFit`: the
        first reported 0 lines and the second 8, so `per_bar`, `certain`,
        `uncovered_bars()` and `overlaps()` were all computed off the wrong
        list for both
      * `overlap_findings` reported EIGHT `OVERLAPPING_SPANS`, one per chorus
        line, each against its own repeat fourteen bars later

    The rename is the control and it is what proves this is the KEY and not
    the arithmetic: the identical blueprint with the second section called
    `chorus 2` was clean on every count, before the fix and after it.
    """
    print("\n. a repeated section name is a SONG FORM, not a defect")
    from quality import grid as GR

    drawn = _draw("test_fit/repeated_section_name", 11, syl=(6, 10))
    dup = _repeated_name_blueprint(drawn)
    uniq = _repeated_name_blueprint(drawn, "chorus 2")

    # 1. THE READER. Every line sits at a non-negative offset in its OWN
    #    section, and the two choruses keep their two different downbeats.
    _s, places = from_blueprint(dup)
    check("no line is placed before its own section's first downbeat — the "
          "name-keyed reader put the first chorus at -56 pulses",
          all(p.start >= 0 for p in places),
          f"min offset {min(float(p.start) for p in places)}")
    check("the two same-named choruses keep their two OWN downbeats",
          [p.section_start_bar for p in places[4:8]] == [9] * 4
          and [p.section_start_bar for p in places[10:]] == [23] * 4,
          f"{[p.section_start_bar for p in places]}")

    # 2. RENAME INVARIANCE, the control. A blueprint's meaning cannot depend
    #    on whether the writer numbered the second chorus.
    _s2, uplaces = from_blueprint(uniq)
    check("renaming the second section changes NOTHING about where any line "
          "sits — the control that says this was the key, not the grid",
          [(p.bar, p.beat, p.start, p.end, p.section_start_bar)
           for p in places]
          == [(p.bar, p.beat, p.start, p.end, p.section_start_bar)
              for p in uplaces])

    # 3. `fit_song`'s own filing.
    counts = [(s.name, s.start_bar, len(s.lines))
              for s in fit_song(dup).sections]
    check("each section instance gets ITS OWN lines — the name-keyed dict "
          "filed 0 under the first chorus and 8 under the second",
          counts == [("verse1", 1, 4), ("chorus", 9, 4),
                     ("bridge", 17, 2), ("chorus", 23, 4)], f"{counts}")

    # 4. `overlap_findings`, the eight spurious findings.
    fits = [fit_line(p.text, p, line_index=i) for i, p in enumerate(places)]
    ov = overlap_findings(fits)
    check("a chorus does not overlap its own return — EIGHT "
          "OVERLAPPING_SPANS came out of this blueprint, one per chorus line",
          ov == {}, f"{sum(len(v) for v in ov.values())} finding(s)")
    ufits = [fit_line(p.text, p, line_index=i) for i, p in enumerate(uplaces)]
    check("...and the renamed blueprint answers identically, as it always did",
          overlap_findings(ufits) == ov)

    # 5. THE SAME BLUEPRINT WITH NO `"section"` ON ITS LINES, which is legal
    #    and is the shape the eight findings actually came out of. `owner()`
    #    resolves by BAR there, so the attribution was RIGHT even before the
    #    fix -- both choruses genuinely sit at 0, 8, 16 and 24 pulses from
    #    their own downbeat -- and a bucket keyed on the name puts all eight
    #    in one bag and finds every line intersecting its own repeat. The two
    #    defects mask each other in the shape above and do not here, which is
    #    why both shapes are pinned.
    unnamed = _repeated_name_blueprint(drawn, name_the_section=False)
    _s5, bplaces = from_blueprint(unnamed)
    check("naming the section on each line, or leaving the bar to say it, "
          "puts every line in exactly the same place",
          [(p.section, p.section_start_bar, p.start) for p in bplaces]
          == [(p.section, p.section_start_bar, p.start) for p in places])
    bfits = [fit_line(p.text, p, line_index=i) for i, p in enumerate(bplaces)]
    check("...and NOTHING overlaps: this is the exact file that produced "
          "eight OVERLAPPING_SPANS, one per chorus line, each against its "
          "own return fourteen bars later",
          overlap_findings(bfits) == {},
          f"{sum(len(v) for v in overlap_findings(bfits).values())} finding(s)")
    bcounts = [(s.name, s.start_bar, len(s.lines))
               for s in fit_song(unnamed).sections]
    check("...and `fit_song` files them one instance each here too",
          bcounts == counts, f"{bcounts}")

    # 6. THE CHECK IS NOT SILENCED, which is the half a fix like this gets
    #    wrong: bucketing more finely could have closed the leak by deleting
    #    the category (doctrine 24). A REAL overlap inside one instance of a
    #    repeated name must still fire.
    real = _repeated_name_blueprint(drawn)
    real["lines"].append({"text": drawn[10],
                          "bar": 23, "beat": 3, "duration": 4,
                          "section": "chorus"})
    _s3, rplaces = from_blueprint(real)
    rfits = [fit_line(p.text, p, line_index=i) for i, p in enumerate(rplaces)]
    rov = overlap_findings(rfits)
    check("a GENUINE overlap inside one instance of a repeated name still "
          "fires — the fix narrowed the bucket, it did not delete the check",
          set(rov) == {10, 14}
          and all(f.code == "OVERLAPPING_SPANS" for fs in rov.values()
                  for f in fs),
          f"indices {sorted(rov)}")
    check("...and it is filed against the SECOND chorus, whose bar 23 it "
          "shares, not against the first",
          rplaces[14].section_start_bar == 23 and rplaces[10].bar == 23)

    # 7. BOTH READERS, or `fit` and `song` answer differently about one file.
    song, _h = GR.song_from_blueprint(dup)
    _s4, viasong = from_song(song)
    check("`from_song` resolves a repeated name the same way `from_blueprint` "
          "does — one song, one answer, whichever reader built it",
          [(p.section, p.section_start_bar, p.start) for p in viasong]
          == [(p.section, p.section_start_bar, p.start) for p in places])

    # 8. THE GRID SIDE, which had the same dict and was LATENT: the only
    #    field it read off the resolved owner is `s.name`, identical for both
    #    instances. `lines_in` matches by bar range and was already right, so
    #    this pins the agreement rather than a change.
    check("`grid.Song.lines_in` gives each chorus instance its own four "
          "lines, and the blueprint reader agrees with it",
          [len(song.lines_in(s)) for s in song.sections] == [4, 4, 2, 4])
    check("`lines_in` still REFUSES the repeated name as a string — the "
          "precedent this whole fix is the rest of",
          _raises(lambda: song.lines_in("chorus"), "names 2 sections"))


def test_an_ambiguous_name_cannot_outrank_the_bar():
    """A name used twice names a SET; the bar says which member.

    A name used ONCE still wins over the bar range, and that is doctrine 1 --
    a declared coordinate is not silently outranked by another layer's
    inference. The rule only changes where the declaration stops being one.
    """
    print("\n. an unambiguous name still wins; an ambiguous one cannot")
    from quality import grid as GR
    # Each line says nothing of where it is declared: the four are drawn, and
    # the comments name the case (declared section, bar it sits in).
    t_a, t_c1, t_c2, t_none = _draw("test_fit/ambiguous_name", 4, syl=(5, 9))
    bp = {"sections": [{"name": "a", "bars": 4, "start_bar": 1,
                        "meter": dict(_M44)},
                       {"name": "c", "bars": 4, "start_bar": 5,
                        "meter": dict(_M44)},
                       {"name": "c", "bars": 4, "start_bar": 9,
                        "meter": dict(_M44)}],
          "lines": [{"text": t_a, "bar": 6,           # declared a, sits in c
                     "beat": 1, "duration": 4, "section": "a"},
                    {"text": t_c1, "bar": 6,          # declared c, first c
                     "beat": 1, "duration": 4, "section": "c"},
                    {"text": t_c2,                    # declared c, second c
                     "bar": 10, "beat": 1, "duration": 4, "section": "c"},
                    {"text": t_none, "bar": 2,        # declared c, in neither
                     "beat": 1, "duration": 4, "section": "c"}]}
    bad = dict(bp, lines=[bp["lines"][-1]])
    check("contradictory repeated section ownership refuses in both readers",
          _raises(lambda: from_blueprint(bad), "no unique section") and
          _raises(lambda: GR.song_from_blueprint(bad), "no unique section"))
    bp["lines"] = bp["lines"][:3]
    _s, places = from_blueprint(bp)
    check("a UNIQUE declared name outranks the bar range, unchanged",
          places[0].section == "a" and places[0].section_start_bar == 1,
          f"{places[0].section!r} @ {places[0].section_start_bar}")
    check("a REPEATED name is resolved by the bar, to each instance in turn",
          [p.section_start_bar for p in places[1:3]] == [5, 9],
          f"{[p.section_start_bar for p in places[1:3]]}")
    song, _h = GR.song_from_blueprint(bp)
    check("the grid reader resolves it the same way — pinned even though "
          "only `s.name` is read off the owner there, so it cannot go quietly "
          "wrong the day a second field is",
          [l.section for l in song.lines] == ["a", "c", "c"],
          f"{[l.section for l in song.lines]}")


if __name__ == "__main__":
    sys.exit(main())
