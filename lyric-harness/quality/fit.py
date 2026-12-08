#!/usr/bin/env python3
"""Does the line FIT the bar? — the DECLARED layer, and only the declared layer.

WHAT WAS MISSING

`quality/meter.py` can express a metric cycle exactly: .125/1 through 64/32,
fractional numerators, non-power-of-two denominators, ordered groupings, tālas,
usuls, colotomic cycles. `quality/grid.py` places a line at a bar and a beat and
gives it a duration. **Nothing joined a line's SYLLABLES to the pulses of the
bar it sits in.** So the harness could say a section was fourteen bars of 7/8 as
3+2+2 and could not say whether nine syllables would go in one of those bars,
where they would crowd, or which of them could reach a group head.

That is MISSING.md G-1 (no syllable-to-beat mapping), G-2 (no prosodic fit) and
G-3 (meter templates unconnected to the bar grid). It is also why a real
bar-grid blueprint was gradeable only on rhyme: its `beat` and `duration`
fields were declared by hand and read by nothing, so setting every second
line to an anacrusis cleared `DOWNBEAT_LOCKED` without any check that the
syllables could land there. An inert declared coordinate is the
defect this repo has now found five times — `Span.unit`, `SpanRule.terminator`,
`RelationSchema.traditions`, `search_k`, and these two. Here they drive the
arithmetic or they raise.

THE CONSTRAINT, WHICH IS THE INTERESTING PART

**There is no audio.** Doctrine 4 is explicit that isochrony is an
ASSUMED coordinate here, not a measurement, and that "on the beat" is not a
claim this project can make. MISSING.md C-5 now supplies declared tempo
through `quality.tempo`; that conversion is not a performance measurement.
This module is not a beat detector and contains no onset analysis. It answers one shape of question:

    GIVEN a line, a declared cycle, and a declared placement — how many grid
    units must be accommodated, over how many pulses, at what density, and
    WHERE does the declaration become unsatisfiable?

Every quantity below is a function of the declaration. Anything that would need
a performance is refused by name, in the shape `quality/declared_inputs.py` R5
already uses: the refusal states the missing input, its type, an example that
would satisfy it, and whether the gap is scheduled work or a permanent
boundary — because a caller who reads PERMANENT should stop waiting.

THE THREE TIERS, AND KEEPING THEM APART IS THE POINT

  1. UNCONDITIONAL — true under any setting whatever, by counting.
     Pigeonhole is the whole of it and it is stronger than it looks: a line
     with six prominent syllables in a span covering three group heads has at
     least three prominent syllables off a head NO MATTER HOW IT IS SUNG.
     `PROMINENCE_EXCEEDS_HEADS` and `HEADS_EXCEED_UNITS` are of this kind.

  2. CONDITIONAL ON A DECLARED SUBDIVISION — a `Subdivision` says how many
     slots a pulse carries. With one, "does the declared start sit on a slot"
     and "can every prominent unit reach a head" become decidable; without
     one they are REFUSED, because the answer is a function of a coordinate
     nobody supplied. This is where a declared anacrusis gets checked: the
     blueprint's 7/8 pickups sit at beat 6.5 of an eighth-note pulse, which is
     a SIXTEENTH-note position, and at `Subdivision(1)` they are off-grid.

  3. CONDITIONAL ON A SETTING — which unit sits on which slot. That is a
     `BeatGrid` (R5's declared input) or an explicit `Isochrony` assumption,
     and every verdict computed from the latter carries `conditional_on`
     saying so. Nothing here derives a setting from the text.

PROMINENCE IS NOT ALWAYS STRESS (doctrine 35)

The unit that must be accommodated is `Phonology.grid_unit`, which is declared
per language: the syllable for English, Welsh, Finnish and Middle Chinese, the
MORA for Somali, Persian and Sanskrit. This module counts in whatever the
phonology declares and says which in its output.

`prominence` is read the same way and is never called stress. `som` has pitch
accent and `prominences()` raises rather than returning a pattern; `msa` and
`fas` raise for their own reasons; `ltc`'s binary is 平/仄, which is what
regulated verse constrains and is not stress at all. So a head-alignment
finding here carries the phonology's own `prominence_rule` verbatim in its
evidence, and where the phonology refuses, so does this. A module that returned
a plausible stress pattern for Somali or Middle Chinese would produce numbers
nobody could catch, which is the doctrine.

AN UNDECLARED GROUPING IS REFUSED, NOT GUESSED (doctrine 19)

Which pulses are BEATS is exactly what an ordered composition of the pulse count
declares, and there are 2^(n-1) of them. `Cycle.pulse_groups()` returns None
rather than asserting one and `conventional_grouping()` is labelled a
convention; every head question here returns a `FitRefusal` on a cycle that
declares no grouping. Three of the seven sections of the shipped example declare
none, so seventeen of its forty-one lines get no head finding at all. That is
the correct output, not a shortfall.

WHAT REMAINS IMPOSSIBLE HERE

Seconds are available conditionally from a declared tempo (`quality.tempo`,
MISSING.md C-5). Whether a line is too fast to sing still needs a performance
model. Groove questions in MISSING.md C-4 (pushes, pulls, laid-back placement,
syncopation as a measurement rather than as a declared offset) remain refused.

Run: python3 quality/fit.py BLUEPRINT.json [--subdivision N] [--isochronous] [-v]
"""

import copy
import itertools
import json
import math
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.join(HERE, "..") not in sys.path:
    sys.path.insert(0, os.path.join(HERE, ".."))

from quality.meter import (Cycle, section_meter, validate_blueprint,  # noqa: E402
                           exact_number, exact_integer, guard_expansion,
                           MAX_FIT_DP_CELLS)

# ---------------------------------------------------------------------------
# REFUSALS — the same discipline as quality/declared_inputs.py, one layer over
# ---------------------------------------------------------------------------

_NOT_A_NEGATIVE = (
    "This is a refusal, not a verdict: 'I was not given what I would need to "
    "tell' is not 'the line does not fit'.")

#: route/status carry the same meaning as `declared_inputs.Family`:
#: SCHEDULED work ends the refusal for every caller; PERMANENT means a
#: declaration ends it for one line, one placement, one performance, and never
#: in general.
STATUSES = ("SCHEDULED", "PERMANENT")


class FitError(Exception):
    """Base for everything this module raises."""


class Refused(FitError):
    """A fit question was asked and a declared input for it is absent."""


@dataclass(frozen=True)
class FitRefusal:
    """The non-raising carrier of a refusal, for callers doing a survey.

    `bool()` RAISES, exactly as `declared_inputs.Refusal.__bool__` does: the
    single line that would quietly turn "not given the coordinate" into "does
    not fit" — `if not r:` — is made impossible rather than discouraged.
    """
    code: str
    question: str
    missing: str
    detail: str = ""
    status: str = "SCHEDULED"
    ends_with: str = ""

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        if self.status == "SCHEDULED" and not self.ends_with:
            raise ValueError(
                f"{self.code} is SCHEDULED and names no work that would end "
                f"it. A schedule with nothing on it is an impossibility "
                f"wearing a date.")

    def render(self):
        out = [f"{self.code}: NOT ANSWERED — {self.question}",
               f"  ABSENT  {self.missing}"]
        if self.detail:
            out.append(f"  NOTE    {self.detail}")
        out.append(f"  STATUS  {self.status}")
        if self.ends_with:
            out.append(f"  ENDS BY {self.ends_with}")
        out.append(f"  {_NOT_A_NEGATIVE}")
        return "\n".join(out)

    def __bool__(self):
        raise Refused(self.render() + "\n  (a FitRefusal was used in a "
                                      "boolean test)")

    def raise_(self):
        raise Refused(self.render())

    def __str__(self):
        return self.render()



def _no_tempo(question):
    """A per-second question without its declared tempo (MISSING.md C-5)."""
    return FitRefusal(
        "NO_TEMPO", question,
        missing="a tempo, and a tempo map for any change in it",
        detail=("No tempo was declared for this span. Supply BPM, its beat "
                "value and source; seconds then follow conditionally from "
                "that declaration. There is no audio inference here."),
        status="SCHEDULED",
        ends_with="Declare a quality.tempo.TempoMap or blueprint tempo.")


# ---------------------------------------------------------------------------
# WHAT MUST BE ACCOMMODATED — counted in the phonology's own declared unit
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Unit:
    """One grid unit of a line, in order.

    `prominence` is 1 / 0 / None and None means the phonology declined to say —
    a refusal, never a zero (doctrine 35). `moras` is carried because a
    quantitative tradition's grid unit is the mora and not the syllable.
    """
    index: int
    text: str
    word: str
    widx: int
    prominence: object = None
    moras: int = 1

    @property
    def prominent(self):
        return self.prominence == 1


@dataclass(frozen=True)
class RefusedToken:
    """A token of the line that contributed NOTHING to the count, and why.

    Doctrine 79: a refusal is not a failure and it does not belong in the
    numerator. A line with an unreadable word has a syllable count that is a
    LOWER BOUND, and saying so is the difference between a measurement and a
    number.
    """
    token: str
    cause: str
    detail: str = ""


@dataclass(frozen=True)
class WordReadings:
    """One sung word of a line and its whole dictionary readings, in line
    order: `readings[k]` is a tuple of (nucleus, prominence) per syllable,
    and `readings[0]` is the reading `LineUnits.units` was built from.
    `refusal` is the `UNRESOLVED_READING` token `read_line` filed for the
    word when its readings disagree on the count, else None."""
    word: str
    widx: int
    readings: tuple
    refusal: object = None


@dataclass(frozen=True)
class LineUnits:
    """The demand side: what this line's text asks the bar to hold."""
    text: str
    units: tuple = ()
    refused: tuple = ()
    tokens: tuple = ()
    grid_unit: str = "syllable"
    unit_name: str = "syllable"
    prominence_rule: str = ""
    language: str = ""
    prominence_refusal: object = None    # FitRefusal, or None
    #: THE ANY-READING RULE (owner ruling 2026-10-01, HANDBOOK.md standing
    #: rule 5), brought to the meter 2026-10-04. Every sung word of an
    #: English line as a `WordReadings`, filled only when at least one of
    #: them has readings that disagree on what the bar must hold (the
    #: count or the stresses). `units`/`refused` above still read such a
    #: word the old way -- left out of the count, or `?` -- because the
    #: calibration in `quality/meter_bands.py` measures with this reader
    #: and an instrument keeps its population (the same rule's carve-out).
    #: The FIT reads `whole()`: one whole reading of the line at a time.
    segments: tuple = ()
    #: On a line `whole()` built: ((word, ((nucleus, prominence), ...)), ...)
    #: for each disputed word, the reading this line was read under.
    reading: tuple = ()

    @property
    def disputed(self):
        return tuple(s for s in self.segments if len(s.readings) > 1)

    def whole(self, pick=None):
        """-> LineUnits: this line under ONE whole dictionary reading.

        `pick(word_readings) -> index` chooses each disputed word's reading;
        None takes the one `units` holds (the dictionary's first-listed, or
        the writer's declared one). Units are re-read in line order, and the
        `UNRESOLVED_READING` refusals of the words now read are dropped --
        nothing else is: a word no dictionary reads keeps its refusal."""
        if not self.disputed:
            return self
        units, chosen = [], []
        for seg in self.segments:
            k = pick(seg) if pick is not None and len(seg.readings) > 1 else 0
            for nucleus, prominence in seg.readings[k]:
                units.append(Unit(len(units), nucleus, seg.word, seg.widx,
                                  prominence, 1))
            if len(seg.readings) > 1:
                chosen.append((seg.word, seg.readings[k]))
        read = {id(s.refusal) for s in self.disputed if s.refusal is not None}
        return LineUnits(
            text=self.text, units=tuple(units),
            refused=tuple(r for r in self.refused if id(r) not in read),
            tokens=self.tokens, grid_unit=self.grid_unit,
            unit_name=self.unit_name, prominence_rule=self.prominence_rule,
            language=self.language,
            prominence_refusal=self.prominence_refusal, reading=tuple(chosen))

    def candidates(self):
        """-> the whole readings `fit_line` judges, in the order it tries
        them: the first-listed reading, then -- when it is a different one --
        the reading with the fewest units (per disputed word the shortest
        reading, the first-listed among equals). Every finding `fit_line`
        marks unsatisfiable that reads the units at all is `SLOTS_EXCEEDED`,
        and that one only rises with the count, so if ANY whole reading of
        the line meets the declaration, the fewest-units one does
        (`quality/test_fit.py` checks this against every combination)."""
        if not self.disputed:
            return (self,)
        first = self.whole()
        fewest = self.whole(lambda s: min(range(len(s.readings)),
                                          key=lambda k: (len(s.readings[k]), k)))
        return (first,) if fewest.reading == first.reading else (first, fewest)

    def describe_reading(self):
        """-> '' or "every = 2 syllables /., didn't = 1 syllable /"."""
        return ", ".join(
            f"{w} = {len(r)} syllable{'s' if len(r) != 1 else ''} "
            + "".join("/" if p == 1 else "." for _, p in r)
            for w, r in self.reading)

    @property
    def syllables(self):
        return len(self.units)

    @property
    def count(self):
        """The count in the phonology's DECLARED grid unit."""
        if self.unit_name == "mora":
            return sum(int(u.moras) for u in self.units)
        return len(self.units)

    @property
    def prominent(self):
        return tuple(u for u in self.units if u.prominent)

    @property
    def prominence_undecided(self):
        return tuple(u for u in self.units if u.prominence is None)

    @property
    def certain(self):
        """True when every token of the line was read. False makes `count` a
        LOWER BOUND and every density derived from it one too."""
        return not self.refused

    @property
    def prominence_runs(self):
        """-> (longest prominent run, longest weak run) over the units IN
        ORDER — the ADJACENCY the band's counts cannot see (`MISSING.md`
        M-115). Seven prominent of nine with the stresses adjacent is a
        clot the count passes, and function-word padding down into the
        band strings weak syllables the count equally cannot see; both
        evasions were quoted back by a blind prosody judge on lines the
        band had cleared. An UNDECIDED unit breaks both runs rather than
        joining either — counting it either way would decide a reading
        the phonology refused (doctrine 20)."""
        best_p = best_w = cur_p = cur_w = 0
        for u in self.units:
            if u.prominence is None:
                cur_p = cur_w = 0
                continue
            if u.prominent:
                cur_p += 1
                cur_w = 0
                best_p = max(best_p, cur_p)
            else:
                cur_w += 1
                cur_p = 0
                best_w = max(best_w, cur_w)
        return best_p, best_w

    def pattern(self):
        """The declared prominence pattern. '/' prominent, '.' not, '?' the
        phonology declined. NOT a stress string unless the phonology's
        `prominence_rule` says stress is what it holds."""
        return "".join("?" if u.prominence is None
                       else ("/" if u.prominence == 1 else ".")
                       for u in self.units)


#: COORDINATES THAT ARE DECLARED AND INERT, in the shape `quality/relations.py`
#: settled on (see its `Inert`/`INERT`/`check_inert`). Doctrine 1: a coordinate
#: nobody reads is a stated assumption that is not in force, and doctrine 48: a
#: check that cannot fire is decoration. The three honest ends are WIRE, DELETE,
#: or KEEP IT AND DECLARE IT — and taking the third in prose alone is how a
#: reader ends up believing a dead guard is live.
#:
#: These coordinates were found on 2026-08-17 by sweeping the finding codes no
#: coverage rung had reached (`quality/COVERAGE_PREREGISTRATION.md` §E3b).
#: Tempo was wired for C-5; only the prominence coordinate remains inert.
class InertCoordinate:
    """field, why it is inert, what would activate it, and what BLOCKS it.

    `blocker` is one of relations.py's three, and naming it is the whole
    point: "build the thing" answers only one of them.
      'build'    -- hard to build, and nothing else is in the way.
      'obtain'   -- the input cannot be obtained at all.
      'disjoint' -- both halves exist and never co-occur in one object.
    """
    __slots__ = ("field", "reason", "activates_when", "blocker", "measured")

    def __init__(self, field, reason, activates_when, blocker, measured):
        self.field, self.reason = field, reason
        self.activates_when, self.blocker = activates_when, blocker
        self.measured = measured


INERT = (
    InertCoordinate(
        field="fit.PROMINENCE_UNDECIDED",
        reason=(
            "THE BRANCH WORKS AND NOTHING PRODUCES ITS INPUT. `read_line` "
            "refuses when `_resolve_prominence` sees a multi-valued "
            "`Readings`; fed one deliberately it yields undecided units and a "
            "`?` in `pattern()`, so the code is live. What no shipped "
            "phonology does is produce one. AND WIRING IT NAIVELY WOULD BE A "
            "WRONG ANSWER, which is the finding rather than the excuse: "
            "MEASURED over CMUdict, all five words on this repo's own English "
            "homograph list (wind, live, read, bow, tear) carry ONE "
            "prominence pattern and two NUCLEI -- the ambiguity P11 already "
            "handles for rhyme is never a prominence ambiguity. The entries "
            "that DO disagree on prominence are reduction variants (`our`, "
            "`will`, `can`, `did`), 4.24% of corpus lines, where CMUdict did "
            "not decline to say anything -- it listed two PERFORMANCES of one "
            "word. Reporting those as 'the phonology left it undecided' would "
            "merge two kinds of fact under one count (doctrine 79)."),
        activates_when=(
            "the lexicon marks WHICH multi-parse entries are lexically "
            "ambiguous (two words) as against reduction variants (one word, "
            "two performances). CMUdict does not carry that distinction and "
            "`ENG_HOMOGRAPHS` is five hand-listed words in a test file. With "
            "the mark, a phonology can return `Readings` for the lexical case "
            "only and the refusal becomes true when it fires."),
        blocker="disjoint",
        measured="python3 quality/test_fit.py  (see the INERT section)"),
)


_HAS_DIGIT = re.compile(r"\d")


def _chunks(text, strip_parens=True):
    """Whitespace chunks with edge punctuation stripped.

    `strip_parens=True` (the default) drops parentheticals entirely, the way
    `lyric_harness.line_tokens` does -- see that function's docstring for why
    this is a declared coordinate rather than a fixed rule: the same `(...)`
    means a non-sung aside in this repo's own corpus/song/ and real sung
    words in a second voice under voice-attribution notation. `False` keeps
    the words; the edge-punctuation strip below already peels a lone `(`/`)`
    off a chunk that starts or ends with one, so a whole-line parenthetical
    like `(we'll sing along)` reads its words normally once the blanket
    erasure is skipped."""
    t = _sung_text(text, strip_parens)
    out, word = [], []
    for c in t:
        if unicodedata.category(c)[0] in "LMN" or (word and c in "'’‑-"):
            word.append(c)
        elif word:
            out.append("".join(word).strip("'’‑-"))
            word = []
    if word:
        out.append("".join(word).strip("'’‑-"))
    return [w for w in out if w]


def _sung_text(text, strip_parens=True):
    text = unicodedata.normalize("NFC", str(text))
    return re.sub(r"\([^)]*\)", " ", text) if strip_parens else text


def _resolve_prominence(p):
    """A channel may hold a `Readings` (quality/phonology KNOWLEDGE SETS). Two
    readings that disagree are UNDECIDED, which is None — never a pick."""
    if isinstance(p, frozenset):
        vals = set(p)
        return vals.pop() if len(vals) == 1 else None
    return p


def _probe_prominence(phon):
    """-> FitRefusal when the phonology declines a prominence pattern.

    Asked of the phonology rather than assumed: `som` raises because Somali has
    pitch accent and quantitative metre, `msa` because Malay stress is
    contested, `fas` because ʿarūż counts moras. Their own words are carried
    into the refusal, because they are the ones that know why.
    """
    try:
        phon.prominences("a")
    except Exception as exc:                       # noqa: BLE001
        if type(exc).__name__ == "Unsupported":
            return FitRefusal(
                "PROMINENCE_DECLINED",
                f"which units of this line are prominent, in {phon.language}",
                missing=f"{phon.language} declines a prominence pattern",
                detail=(f"{exc} — doctrine 35: prominence is not always "
                        f"stress, and faking it is invisible in the numbers. "
                        f"The grid unit this phonology declares is "
                        f"{phon.grid_unit!r}."),
                status="PERMANENT")
    except BaseException:                          # pragma: no cover
        raise
    return None


def read_line(text, phon=None, strip_parens=True, reader_scheme=None):
    """-> LineUnits. What the line asks the bar to hold, and what it could not
    read.

    The ENGLISH path goes through `lyric_harness.word_syllable_map` rather than
    `quality.phonology.eng.syllabify`, because the WEAK_ALWAYS / WEAK_NONFINAL
    demotion is a PHRASE-level rule and the per-word entry point cannot see
    phrase position. Doctrine 46: a function-word list is part of a phonology,
    not an optimisation, and without it every English monosyllable reads as
    prominent — which would put a spurious accent on every `the` in this song.
    (Its proper home is a `line_syllables` method on `eng`; that file is not
    owned by this cell, and the patch is in the round's scratch.)

    A phonology that grows such a method is used through it: the hook is
    `phon.syllabify_line(text) -> [Syllable]` and nothing here needs to change.

    THE HOOK IS NOT CALLED `line_syllables`, AND THE NEAR-MISS IS THE POINT.
    `msa.line_syllables` already exists and returns an INT — the pantun's
    syllable COUNT, or None when a word is unreadable. A duck-typed hook of
    that name would have iterated an integer for Malay and crashed, or worse,
    read a count where it wanted syllables. Duck typing keys on a name, so a
    name that is already taken elsewhere in the same package is a collision
    waiting for the one caller that meets it; this one met it on its first run
    over all nine declared phonologies.

    `strip_parens` -- see `_chunks`/`lyric_harness.line_tokens`, whose
    declaration this shares.

    `reader_scheme` -- the English reader's token scheme
    (`lyric_harness.READER_SCHEMES`); None reads the lexicon's. Under `v2`
    the English path reads `lyric_harness.reader_line` once: `tokens` IS the
    `line_tokens` coordinate and `Unit.widx` its index, so the folded-key
    alignment that gave `'em` and a spaced `'s` the index -1 is gone, and a
    numeral is refused (`NUMERAL`) exactly when no declared reading names
    that token. Under `v1` the pre-batch path below runs unchanged.
    """
    from quality import phonology as PH
    phon = phon or PH.get("eng")
    if hasattr(phon, "for_line"):
        phon = phon.for_line(text)
    unit_name = "mora" if str(phon.grid_unit).startswith("mora") else "syllable"
    prom_refusal = _probe_prominence(phon)

    english = (not hasattr(phon, "analyse_line") and not hasattr(phon, "syllabify_line")
               and getattr(phon, "language", "") == "eng")
    lex = None
    if english:
        import lyric_harness as _lh
        lex = getattr(phon, "lexicon", None) or _english_lexicon(
            strip_parens=strip_parens, fallback=getattr(phon, "fallback", None),
            reader_scheme=getattr(phon, "reader_scheme", None))
        if reader_scheme is not None:
            lex = lex.with_reader_scheme(reader_scheme)
    english_v2 = english and _lh._scheme_of(lex) == "v2"

    sung_text = _sung_text(text, strip_parens)
    chunks = _chunks(sung_text, strip_parens=False)
    refused = []
    for c in (() if english_v2 else chunks):
        if _HAS_DIGIT.search(c):
            refused.append(RefusedToken(
                c, "NUMERAL",
                "a numeral is sung as a word and `lyric_harness.line_tokens` "
                "matches LATIN_SCRIPT letters plus `'` and `-` (it was "
                "[A-Za-z'-] until 2026-08-21), so it contributes no "
                "syllables and "
                "raises no refusal. The count without it is a LOWER BOUND."))

    units, segments = [], []
    if english_v2:
        chunks, units, segments, refused = _read_english_v2(
            text, phon, lex, strip_parens, unit_name)
    elif hasattr(phon, "analyse_line"):
        analysis = phon.analyse_line(sung_text)
        chunks = list(analysis.tokens)
        for _, token in analysis.refused:
            refused.append(RefusedToken(token, "UNREADABLE", "line phonology refused this token"))
        for i, (syllable, token_index) in enumerate(zip(analysis.syllables, analysis.token_indices)):
            units.append(Unit(i, syllable.text, analysis.tokens[token_index], token_index,
                              _resolve_prominence(syllable.prominence),
                              _resolve_prominence(syllable.moras) or 1))
    elif hasattr(phon, "syllabify_line"):
        sylls = phon.syllabify_line(sung_text)
        for i, s in enumerate(sylls):
            units.append(Unit(i, getattr(s, "text", ""), getattr(s, "text", ""),
                              -1, _resolve_prominence(getattr(s, "prominence",
                                                              None)),
                              getattr(s, "moras", 1) or 1))
    elif getattr(phon, "language", "") == "eng":
        # Scheme v1: the pre-batch English path, unchanged but for reading
        # the lexicon resolved above.
        mapped = _lh.word_syllable_map(lex, sung_text)
        words = _lh.line_tokens(sung_text, strip_parens=False, scheme="v1")
        uncertain_words = set()
        undecided_stresses = {}
        alternatives, alt_pieces, unresolved = {}, {}, {}
        chunk_indices = {}
        cursor = 0
        for wi, word in enumerate(words):
            key = _lh.fold_apostrophes(word).lower()
            for ci in range(cursor, len(chunks)):
                if _lh.fold_apostrophes(chunks[ci]).lower() == key:
                    chunk_indices[wi] = ci
                    cursor = ci + 1
                    break
            token_phon = phon.for_token(wi) if hasattr(phon, "for_token") else phon
            piece_readings = [token_phon.parses(piece) if hasattr(token_phon, "parses") else
                              [token_phon.syllabify(piece)]
                              for piece in lex.for_token(wi).word_pieces(word) if piece]
            # Every whole reading of the word, demoted exactly as
            # `word_syllable_map` demotes a small word, kept when it asks the
            # bar for something the others do not (`LineUnits.segments`).
            sung_weak = _lh.weak_token(
                lex.for_token(wi),
                _lh.fold_apostrophes(word).lower().strip("'\".,;:!?()[]"),
                phrase_final=wi == len(words) - 1)
            alt_pieces[wi] = piece_readings
            alternatives[wi] = [
                tuple((s.nucleus, 0 if sung_weak else _resolve_prominence(s.prominence))
                      for reading in combo for s in reading)
                for combo in itertools.product(*piece_readings)]
            if any(len({len(r) for r in readings}) > 1 for readings in piece_readings):
                uncertain_words.add(wi)
                refused.append(RefusedToken(word, "UNRESOLVED_READING",
                    "pronunciations disagree on syllable count; no reading was selected"))
                unresolved[wi] = refused[-1]
                continue
            weak = _lh.weak_token(lex.for_token(wi), word,
                                  phrase_final=wi == len(words) - 1)
            offset = 0
            for readings in piece_readings:
                if not readings:
                    continue
                if not weak:
                    for si in range(len(readings[0])):
                        values = {_resolve_prominence(r[si].prominence) for r in readings}
                        if len(values) != 1 or None in values:
                            undecided_stresses[(wi, offset + si)] = None
                offset += len(readings[0])
        firsts = {}
        for s in mapped:
            wi, si = s["widx"], s.get("syl_in_word", 0)
            firsts.setdefault(wi, []).append(
                (s.get("nucleus", ""), 1 if s["stress"] in (1, 2) else 0))
            if wi in uncertain_words:
                continue
            prominence = (None if (wi, si) in undecided_stresses else
                          1 if s["stress"] in (1, 2) else 0)
            units.append(Unit(len(units), s.get("nucleus", ""), s["word"], chunk_indices.get(wi, -1),
                              prominence, 1))
        # The whole readings, per word in line order. The first is the one
        # `mapped` read (the dictionary's first-listed, or the writer's
        # declared reading); the rest are the word's other dictionary
        # readings that differ from it in count or stresses.
        for wi, word in enumerate(words):
            first = tuple(firsts.get(wi, ()))
            readings = [first]
            seen = {tuple(p for _, p in first)}
            for alt in alternatives.get(wi, ()) if first else ():
                shape = tuple(p for _, p in alt)
                # An empty reading is a piece nothing could read, never a
                # zero-syllable way of singing the word.
                if shape and shape not in seen and None not in shape \
                        and all(all(r) for r in alt_pieces[wi]):
                    seen.add(shape)
                    readings.append(alt)
            if first or wi in unresolved:
                segments.append(WordReadings(word, chunk_indices.get(wi, -1),
                                             tuple(readings), unresolved.get(wi)))
        if not any(len(s.readings) > 1 for s in segments):
            segments = []
        # The lexicon's Latin-only tokenizer cannot account for an unsupported
        # script. Check every sung lexical chunk against the same reader.
        by_chunk = {ci: wi for wi, ci in chunk_indices.items()}
        for ci, tok in enumerate(chunks):
            if _HAS_DIGIT.search(tok):
                continue
            wi = by_chunk.get(ci, -1)
            token_phon = phon.for_token(wi) if hasattr(phon, "for_token") else phon
            token = words[wi] if wi >= 0 else tok
            pieces = [piece for piece in lex.for_token(wi).word_pieces(token) if piece]
            if pieces and all(any(token_phon.parses(piece)) if hasattr(token_phon, "parses") else
                              token_phon.syllabify(piece) for piece in pieces):
                continue
            refused.append(RefusedToken(
                tok, "OUT_OF_LEXICON",
                f"{phon.name} could not read it, so it contributed no "
                f"{unit_name}s. Known gap 1 (G2P for OOV)."))
    else:
        k = 0
        for c in chunks:
            if _HAS_DIGIT.search(c):
                continue
            try:
                sylls = phon.syllabify(c)
            except Exception:                      # noqa: BLE001
                sylls = []
            if not sylls:
                refused.append(RefusedToken(
                    c, "UNREADABLE",
                    f"{getattr(phon, 'name', phon.language)} returned no "
                    f"syllables. Empty is a refusal, not a zero-syllable "
                    f"word."))
                continue
            for s in sylls:
                units.append(Unit(
                    k, getattr(s, "text", ""), c, -1,
                    # `is not None`, not a truth test: FitRefusal.__bool__
                    # RAISES, and it caught this very line during development.
                    # That is the design working, one layer earlier than the
                    # caller it was written for.
                    None if prom_refusal is not None else
                    _resolve_prominence(getattr(s, "prominence", None)),
                    _resolve_prominence(getattr(s, "moras", 1)) or 1))
                k += 1

    if prom_refusal is not None:
        units = [Unit(u.index, u.text, u.word, u.widx, None, u.moras)
                 for u in units]

    return LineUnits(
        text=str(text), units=tuple(units), refused=tuple(refused),
        tokens=tuple(chunks), grid_unit=str(phon.grid_unit),
        unit_name=unit_name,
        prominence_rule=str(getattr(phon, "prominence_rule", "")),
        language=str(getattr(phon, "language", "")),
        prominence_refusal=prom_refusal, segments=tuple(segments))


def _read_english_v2(text, phon, lex, strip_parens, unit_name):
    """The English path under reader scheme `v2` -> (tokens, units, segments,
    refused). One `reader_line` cut of the RAW line (so a declaration keyed on
    the exact line binds, and NFC and the paren strip happen once, inside the
    reader); `tokens` is its `line_tokens` coordinate and every `Unit.widx`
    and `WordReadings.widx` indexes it. The per-word reading logic is the v1
    path's own, keyed by token index instead of a folded-key chunk search."""
    import lyric_harness as _lh
    strip = bool(strip_parens or lex.strip_parens)
    if strip != lex.strip_parens:
        lex = copy.copy(lex)
        lex.strip_parens = strip
    rl = _lh.reader_line(text, strip, "v2")
    words = [t.text for t in rl.tokens]
    mapped = _lh.word_syllable_map(lex, text)
    refused, numeral = [], set()
    for wi, tok in enumerate(rl.tokens):
        if tok.numeral and not _lh._declared_token(lex, wi, tok.text):
            numeral.add(wi)
            refused.append(RefusedToken(
                tok.text, "NUMERAL",
                "a numeral token reads only through a reading declared for "
                "this occurrence: the reader does not expand numbers into "
                "words, so it contributes no syllables here and the count "
                "without it is a LOWER BOUND."))
    units, segments = [], []
    uncertain_words = set()
    undecided_stresses = {}
    alternatives, alt_pieces, unresolved = {}, {}, {}
    for wi, word in enumerate(words):
        token_phon = phon.for_token(wi) if hasattr(phon, "for_token") else phon
        piece_readings = [token_phon.parses(piece) if hasattr(token_phon, "parses") else
                          [token_phon.syllabify(piece)]
                          for piece in lex.for_token(wi).word_pieces(word) if piece]
        sung_weak = _lh.weak_token(
            lex.for_token(wi),
            _lh.fold_apostrophes(word).lower().strip("'\".,;:!?()[]"),
            phrase_final=wi == len(words) - 1)
        alt_pieces[wi] = piece_readings
        alternatives[wi] = [
            tuple((s.nucleus, 0 if sung_weak else _resolve_prominence(s.prominence))
                  for reading in combo for s in reading)
            for combo in itertools.product(*piece_readings)]
        if any(len({len(r) for r in readings}) > 1 for readings in piece_readings):
            uncertain_words.add(wi)
            refused.append(RefusedToken(word, "UNRESOLVED_READING",
                "pronunciations disagree on syllable count; no reading was selected"))
            unresolved[wi] = refused[-1]
            continue
        weak = _lh.weak_token(lex.for_token(wi), word,
                              phrase_final=wi == len(words) - 1)
        offset = 0
        for readings in piece_readings:
            if not readings:
                continue
            if not weak:
                for si in range(len(readings[0])):
                    values = {_resolve_prominence(r[si].prominence) for r in readings}
                    if len(values) != 1 or None in values:
                        undecided_stresses[(wi, offset + si)] = None
            offset += len(readings[0])
    firsts = {}
    for s in mapped:
        wi, si = s["widx"], s.get("syl_in_word", 0)
        firsts.setdefault(wi, []).append(
            (s.get("nucleus", ""), 1 if s["stress"] in (1, 2) else 0))
        if wi in uncertain_words:
            continue
        prominence = (None if (wi, si) in undecided_stresses else
                      1 if s["stress"] in (1, 2) else 0)
        units.append(Unit(len(units), s.get("nucleus", ""), s["word"], wi,
                          prominence, 1))
    for wi, word in enumerate(words):
        first = tuple(firsts.get(wi, ()))
        readings = [first]
        seen = {tuple(p for _, p in first)}
        for alt in alternatives.get(wi, ()) if first else ():
            shape = tuple(p for _, p in alt)
            if shape and shape not in seen and None not in shape \
                    and all(all(r) for r in alt_pieces[wi]):
                seen.add(shape)
                readings.append(alt)
        if first or wi in unresolved:
            segments.append(WordReadings(word, wi, tuple(readings), unresolved.get(wi)))
    if not any(len(s.readings) > 1 for s in segments):
        segments = []
    for wi, word in enumerate(words):
        if wi in numeral:
            continue
        token_phon = phon.for_token(wi) if hasattr(phon, "for_token") else phon
        pieces = [piece for piece in lex.for_token(wi).word_pieces(word) if piece]
        if pieces and all(any(token_phon.parses(piece)) if hasattr(token_phon, "parses") else
                          token_phon.syllabify(piece) for piece in pieces):
            continue
        refused.append(RefusedToken(
            word, "OUT_OF_LEXICON",
            f"{phon.name} could not read it, so it contributed no "
            f"{unit_name}s. Known gap 1 (G2P for OOV)."))
    # A printed word the English token class cannot hold (another script, a
    # letter run with a combining mark NFC could not compose) is still
    # refused visibly, as the v1 chunk scan refused it.
    covered = {(tok.text, tok.pieces) for tok in rl.tokens}
    for run in rl.runs:
        if (run.text, run.pieces) in covered:
            continue
        if run.numeral:
            # A numeral run that is not one whole English token (`×2` is the
            # token, `2` the run): no G2P will ever read it, and a declared
            # reading binds a whole token, so the gap is not the lexicon's.
            refused.append(RefusedToken(
                run.text, "NUMERAL",
                "a numeral run that is not one whole English token of this "
                "line: the reader does not expand numbers into words and a "
                "declared reading binds only a whole token, so it contributes "
                f"no {unit_name}s here and the count without it is a LOWER BOUND."))
        else:
            refused.append(RefusedToken(
                    run.text, "OUT_OF_LEXICON",
                    f"{phon.name} could not read it, so it contributed no "
                    f"{unit_name}s. Known gap 1 (G2P for OOV)."))
    return tuple(words), units, segments, refused


_LEX = {}


def _english_lexicon(strip_parens=True, fallback=None, reader_scheme=None):
    """Cached per (`strip_parens`, `fallback`), not a single global -- a
    Lexicon built with the wrong `strip_parens` silently ignores
    `read_line`'s own parameter of that name, which is exactly the bug this
    replaced: `_LEX` used to be one instance built with the constructor
    default (`True`), reused for every call regardless of what
    `read_line`/`_chunks` were told, so a whole-line-parenthetical read
    through `--voices` still lost every word here even though `_chunks`
    (used only for the numeral scan) kept them. See `word_syllable_map`,
    which is what actually turns this Lexicon's `.strip_parens` into
    syllables for the ENGLISH path below.

    `fallback` joined 2026-08-17 for the same reason, one coordinate over:
    `read_line` derives it from the PHONOLOGY it was handed
    (`getattr(phon, "fallback", None)`), so the refusal list
    (`phon.unreadable`) and the syllable source (this Lexicon) can never
    disagree about which words were read. A caller who built
    `English(fallback="low")` and got a no-fallback Lexicon here would see
    a dialect word marked READ while its syllables silently vanished from
    the count — the near-miss shape `read_line`'s own docstring warns
    about, one seam down."""
    import lyric_harness as _lh
    scheme = _lh.resolve_reader_scheme(reader_scheme)
    key = (strip_parens, fallback)
    lex = _LEX.get(key)
    if lex is None:
        lex = _lh.Lexicon(strip_parens=strip_parens, fallback=fallback,
                          reader_scheme=scheme)
        _LEX[key] = lex
    # One CMUdict load per (strip_parens, fallback); a second scheme is a
    # view of it, cached beside it (`reader_scheme` joined 2026-10-13).
    if lex.reader_scheme != scheme:
        lex = _LEX.setdefault(key + (scheme,), lex.with_reader_scheme(scheme))
    return lex


# ---------------------------------------------------------------------------
# THE DECLARED PLACEMENT — where `Line.bar`, `Line.beat` and `Line.duration` go
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Placement:
    """A line's declared coordinates, resolved against a declared cycle.

    Every position below is measured in PULSES from the SECTION's first
    downbeat, and deliberately not from the song's. Pulses are only
    commensurable inside one meter: a 7/8 pulse is an eighth note and a 5/4
    pulse is a quarter, so a song-absolute pulse count across a meter change
    would be a number with two units in it.

    `beat` is 1-based within the bar and may be fractional; it may also be <= 0
    to express a pickup before the section's first downbeat, which is what
    `grid.Line` documents. `duration` is in pulses.
    """
    cycle: object
    bar: int
    beat: Fraction = Fraction(1)
    duration: Fraction = Fraction(4)
    section: str = ""
    section_start_bar: int = 1
    section_bars: object = None
    text: str = ""
    #: Did the SIGNATURE come from a declaration, or from this module's
    #: default? Added 2026-08-14 to close an asymmetry inside one object.
    #: `Cycle`/`Meter` have always refused an undeclared GROUPING —
    #: "Empty means UNDECLARED, and an undeclared grouping is refused rather
    #: than guessed", and `UNDECLARED_GROUPING` is the refusal — while the
    #: BEATS and UNIT beside it defaulted to 4 and 4 in silence, at four
    #: separate sites each spelling the literal. So half of a meter
    #: declaration failed safe and half fell into 4/4 without saying so, and
    #: `grid.Meter`'s own docstring meanwhile reads "A time signature.
    #: Arbitrary; nothing here privileges 4/4."
    #:
    #: Defaults TRUE so no existing caller changes behaviour: only the
    #: blueprint readers, which can actually tell whether the key was there,
    #: ever pass False. The value is not changed — 4/4 is still what an
    #: undeclared section gets — because changing it would break every
    #: blueprint that omits the key. What changes is that it is now SAID.
    meter_declared: bool = True
    #: WHOSE assumption, when the signature was not declared.
    #: Empty and undeclared is now unreachable: the reader
    #: refuses rather than defaulting, so this is either a
    #: declaration or somebody's named guess.
    meter_assumed: str = ""

    def __post_init__(self):
        object.__setattr__(self, "beat", _frac(self.beat))
        object.__setattr__(self, "duration", _frac(self.duration))
        object.__setattr__(self, "bar", exact_integer(self.bar, "line bar", 1))
        if not hasattr(self.cycle, "group_starts"):
            raise ValueError(
                "Placement.cycle must be a quality.meter.Cycle — the period "
                "AND whatever grouping is declared for it. A bare pair of "
                "integers does not say which pulses are beats.")

    # -- the arithmetic the two inert fields now drive ----------------------

    @property
    def pulses(self):
        return Fraction(self.cycle.pulses)

    @property
    def start(self):
        """0-based pulse offset from the section's first downbeat."""
        return (self.bar - self.section_start_bar) * self.pulses + \
            (self.beat - 1)

    @property
    def end(self):
        return self.start + self.duration

    @property
    def section_pulses(self):
        return None if self.section_bars is None else \
            Fraction(self.section_bars) * self.pulses

    @property
    def bars_spanned(self):
        return self.duration / self.pulses

    @property
    def start_subdivision(self):
        """The pulse subdivision the declared start REQUIRES.

        `beat` 6.5 is offset 11/2 pulses, whose denominator is 2, so the start
        sits on a half-pulse. In 7/8 the pulse is already an eighth note, so
        that is a SIXTEENTH-note position — a fact the declaration has always
        contained and nothing has ever read.
        """
        return (self.beat - 1).denominator

    @property
    def start_note_value(self):
        """The note value of the grid the declared start lands on, in whole
        notes. Exact, and NOT a duration — see `_no_tempo`."""
        return self.cycle.note_value(Fraction(1, self.start_subdivision))

    @property
    def pickup(self):
        """Pulses from the declared start to the next barline. 0 when the line
        starts on one."""
        p = self.pulses
        nxt = Fraction(math.ceil(self.start / p)) * p
        return nxt - self.start

    @property
    def is_anacrusis(self):
        """A start off the barline whose span crosses the NEXT one. `beat != 1`
        alone is not an anacrusis: a line entering on beat 3 and stopping
        before the barline is a late entry, not a pickup."""
        pk = self.pickup
        return pk > 0 and pk < self.duration

    def heads(self):
        """Group-head pulses inside the span -> tuple, or a FitRefusal.

        Refuses on an undeclared grouping and on a polycentric cycle, and the
        two are different refusals: the first has not said which composition,
        the second has said there is no privileged beat 1 to compose from.
        """
        if getattr(self.cycle, "polycentric", False):
            return FitRefusal(
                "POLYCENTRIC_CYCLE",
                "which pulses of this span are group heads",
                missing="a canonical origin; this cycle declares origin=None",
                detail=("a polycentric cycle has no privileged beat 1, so "
                        "'the head of the bar' is not a position it holds. "
                        "Each part carries its own phase reference and a "
                        "single head list would assert one of them over the "
                        "others."),
                status="PERMANENT")
        h = self.cycle.heads_between(self.start, self.end)
        if h is None:
            n = int(self.pulses) if self.pulses.denominator == 1 else None
            space = f"2^(n-1) = {2 ** (n - 1)}" if n else "2^(n-1)"
            return FitRefusal(
                "UNDECLARED_GROUPING",
                "which pulses of this span are group heads",
                missing=f"an ordered grouping for {self.cycle.signature}",
                detail=(f"which pulses are BEATS is exactly the ordered "
                        f"composition of the pulse count, and there are "
                        f"{space} of them. `Cycle.pulse_groups()` returns None "
                        f"rather than asserting one and "
                        f"`conventional_grouping()` is labelled a convention "
                        f"(doctrine 19); this refuses for the same reason. "
                        f"Declare `meter.groups` on the section in the blueprint."),
                ends_with="declaring the grouping on the section's meter — a "
                          "declaration, not a measurement")
        return h

    def describe(self):
        return (f"{self.section or '?'} bar {self.bar} beat {_num(self.beat)} "
                f"for {_num(self.duration)} pulses of "
                f"{self.cycle.signature}"
                + (f" as {tuple(self.cycle.groups)}"
                   if self.cycle.groups else " (grouping undeclared)"))


def _frac(x):
    if isinstance(x, Fraction):
        return x
    if isinstance(x, float):
        return Fraction(str(x))
    return Fraction(x)


def _num(f):
    f = Fraction(f)
    return str(f.numerator) if f.denominator == 1 else \
        (f"{float(f):g}" if f.denominator in (2, 4, 8, 16) else str(f))


def _grain(denom):
    """'the pulse itself' / 'a half-pulse' / 'a 1/3 of a pulse'."""
    if denom == 1:
        return "the pulse itself"
    if denom == 2:
        return "a half-pulse"
    return f"a 1/{denom} of a pulse"


def _pos(placement, pulse):
    """A section-relative pulse rendered as bar and beat, which is the
    coordinate the blueprint is written in."""
    P = Fraction(placement.pulses)
    pulse = Fraction(pulse)
    bar = placement.section_start_bar + int(pulse // P)
    return f"b{bar}.{_num(pulse % P + 1)}"


# ---------------------------------------------------------------------------
# THE TWO DECLARED COORDINATES A FIT MAY BE CONDITIONED ON
# ---------------------------------------------------------------------------


class _Sourced:
    """Every declaration here refuses at construction without a `source`.

    The same rule as `meter.register_named` and `declared_inputs._Sourced`: a
    coordinate written from memory is unsourced data in the evidence base, and
    these objects are passed straight into decision functions, so the check has
    to be at construction or it can be walked around.
    """

    def _check_source(self):
        if not getattr(self, "source", ""):
            raise ValueError(
                f"{type(self).__name__} has no source. Say where the "
                f"coordinate came from — a score, an arrangement, a decision "
                f"somebody made — or leave the slot empty and take the "
                f"refusal.")


@dataclass(frozen=True)
class AssumedMeter(_Sourced):
    """A time signature nobody declared, ASSUMED on somebody's authority.

    Added 2026-08-14, replacing a bare default. `beats`/`unit` used to fall to
    4 and 4 at four separate sites with no announcement, while the `groups`
    beside them refused an undeclared value — half of one declaration failing
    safe and half failing silent, under a `grid.Meter` docstring reading "A
    time signature. Arbitrary; nothing here privileges 4/4."

    THE FIRST FIX ONLY DISCLOSED IT, and disclosure was the wrong instrument.
    A whole-draft NOTE is advisory to a human and invisible to an agent in a
    hurry — this repo's own recurring failure is a warning walked past, and
    shipping another one to fix a silent default swaps a silence for a shrug.
    So the reader REFUSES now, and this object is the only way past it.

    Being a `_Sourced`, it cannot be built without saying where the assumption
    came from, and the refusal it silences names that source in every finding
    downstream of it. 4/4 remains available; what is gone is getting it
    without anybody's name on it.
    """
    beats: int = 4
    unit: int = 4
    source: str = ""

    def __post_init__(self):
        self._check_source()

    @property
    def signature(self):
        return f"{self.beats}/{self.unit}"


@dataclass(frozen=True)
class Subdivision(_Sourced):
    """How many SLOTS a pulse carries. A declared coordinate, never inferred.

    A pulse is not the smallest thing a syllable can sit on, and how much
    smaller is a property of the setting rather than of the meter. With this
    declared, "is the declared start on a slot" and "can every prominent unit
    reach a group head" become decidable; without it they are refused, which
    is the honest answer rather than an assumed sixteenth-note grid.
    """
    slots_per_pulse: int = 1
    source: str = ""

    def __post_init__(self):
        self._check_source()
        object.__setattr__(self, "slots_per_pulse",
                           exact_integer(self.slots_per_pulse,
                                         "slots_per_pulse", 1))

    @property
    def s(self):
        return self.slots_per_pulse


@dataclass(frozen=True)
class Isochrony(_Sourced):
    """The ASSUMPTION that a line's units divide its span evenly.

    Declared, never default, and every verdict computed through it is stamped
    `conditional_on`. Doctrine 4: isochrony is an assumed coordinate in this
    project and not a measurement, so this is a way of SAYING the assumption
    out loud, not a way of making it true. Real settings are not isochronous;
    what this answers is what an even division would demand.
    """
    source: str = ""

    def __post_init__(self):
        self._check_source()

    CONDITION = ("a DECLARED ISOCHRONOUS setting — the units are assumed to "
                 "divide the span evenly. There is no audio, so this is an "
                 "assumed coordinate and not a measurement (doctrine 4)")


# ---------------------------------------------------------------------------
# FINDINGS
# ---------------------------------------------------------------------------


#: A finding's KIND, and the distinction is load-bearing.
#:
#:   placement   the declaration contradicts itself — a beat the bar does not
#:               have, a span that leaves its section, more units than the
#:               declared subdivision has slots. `satisfiable` is False here
#:               and ONLY here.
#:   density     an arithmetic consequence of the counts. Crowding is not a
#:               violation: a pulse subdivides, and this says by how much it
#:               would have to.
#:   prominence  a fact about the declared prominence against the declared
#:               grouping. NOT a violation either, and this is the honesty
#:               that matters: nobody declared "every prominent unit sits on a
#:               group head". That is a norm of some repertoires and the
#:               opposite of the point in others, and doctrine 6 says the
#:               exchange rate belongs in a declaration rather than in this
#:               file. So the finding reports the pigeonhole bound and stops.
#:   setting     produced only from a declared setting or a declared
#:               assumption, and always carrying `conditional_on`.
KINDS = ("placement", "density", "prominence", "setting")


#: The placement flags no wording of the line can clear (bug hunt F8; the
#: owner's ruling 2026-11-21: not meter, and still a flag). Each says the
#: TIMING the blueprint declares cannot be met whatever words the line
#: holds: no length, a beat past the bar, a start before the section, an
#: end past it, a start off the declared grid. `revise.Reviser` files them
#: on the whole song, naming their lines, and no repair asks for new words
#: for them. SLOTS_EXCEEDED is not one: fewer syllables clear it.
TIMING_ONLY = frozenset({"ZERO_DURATION", "BEAT_OUTSIDE_CYCLE",
                         "START_BEFORE_SECTION", "OVERRUNS_SECTION",
                         "START_OFF_GRID"})


@dataclass(frozen=True)
class FitFinding:
    """A named cause, never a score.

    `satisfiable=False` means the DECLARATION cannot be met — under any setting
    when `conditional_on` is empty, and under the stated coordinate when it is
    not. Doctrine 6: the features stay a vector and there is no exchange rate
    between them to sum, so nothing here adds up.
    """
    code: str
    message: str
    evidence: str = ""
    kind: str = "density"
    satisfiable: bool = True
    conditional_on: str = ""
    line: object = None

    @property
    def severity(self):
        """-> "flag" | "note". THE one definition of this mapping.

        THIS CLASS HAS ALWAYS DECIDED ITS OWN SEVERITY and never said so in a
        word any reader could find. `satisfiable=False` means the DECLARATION
        CANNOT BE MET — a contradiction, not a style call — so it is a hard
        flag; everything else is a count worth knowing, and doctrine 96 says a
        count is not a verdict.

        The mapping was spelled `"flag" if not f.satisfiable else "note"` at
        TWO separate sites in `quality/revise.py`, whose own docstring says
        "SEVERITY IS NOT RE-DECIDED HERE ... this method does not maintain a
        second opinion" — while maintaining two copies of the opinion
        (doctrine 1). Both now call this.

        And `quality/gate_census.py` could not see the coordinate at all: it
        looked for a field NAMED severity, found none, and filed all 18 of
        this module's codes as UNDECIDABLE. They were decided the whole
        time — 6 unsatisfiable and therefore GATED, 12 notes — under a name
        the census did not know to read.
        """
        return "note" if self.satisfiable else "flag"

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        if not self.satisfiable and self.kind != "placement":
            raise ValueError(
                f"{self.code} is kind {self.kind!r} and claims the "
                f"declaration is unsatisfiable. Only a PLACEMENT finding may: "
                f"a density or a prominence count is a measurement of the "
                f"declaration, not a contradiction in it, and calling one "
                f"unsatisfiable would smuggle in a norm nobody declared.")

    def __str__(self):
        head = f"[{self.code}]"
        if not self.satisfiable:
            head += " UNSATISFIABLE"
        s = f"{head} {self.message}\n    {self.evidence}"
        if self.conditional_on:
            s += f"\n    CONDITIONAL ON: {self.conditional_on}"
        return s


# ---------------------------------------------------------------------------
# THE FIT
# ---------------------------------------------------------------------------


@dataclass
class LineFit:
    """One line against one bar, and everything that follows from that alone."""
    units: LineUnits
    placement: Placement
    findings: list = field(default_factory=list)
    refusals: list = field(default_factory=list)
    heads: object = None                 # tuple of pulses, or FitRefusal
    slots: object = None                 # int, or FitRefusal
    max_prominent_on_heads: object = None
    # `isochronous_positions: tuple = ()` STOOD HERE UNTIL 2026-08-15. BOTH
    # placement paths wrote it and NOTHING EVER READ IT, in this repo or its
    # tests -- neither by attribute nor by name through `getattr`. It was not a
    # broken wiring either: `_place_from_grid` builds `on` and
    # `_place_isochronous` builds `landed`/`prom_on` as LOCALS, and each
    # reports from its own, so removing the field loses no finding and changes
    # no output. What it cost was a reader's belief that a `LineFit` carries
    # its positions for downstream use; it carried a copy nobody collected.

    # -- the quantities, all exact ------------------------------------------

    @property
    def count(self):
        return self.units.count

    @property
    def pulses(self):
        return self.placement.duration

    @property
    def per_pulse(self):
        return Fraction(self.count, 1) / self.pulses if self.pulses else None

    @property
    def per_bar(self):
        b = self.placement.bars_spanned
        return Fraction(self.count, 1) / b if b else None

    @property
    def required_subdivision(self):
        """The smallest slots-per-pulse that holds one unit per slot."""
        if self.pulses <= 0:
            return None
        return math.ceil(Fraction(self.count, 1) / self.pulses)

    @property
    def even_division(self):
        """Whole notes per unit IF the span were divided evenly. Exact, and
        conditional on an assumption nobody has to accept — see `Isochrony`."""
        if not self.count:
            return None
        return self.placement.cycle.note_value(self.pulses) / self.count

    @property
    def satisfiable(self):
        """False when the DECLARATION contradicts itself. Never False because
        the line is crowded or its stresses miss the group heads — those are
        counts, and calling them failures is a norm nobody declared."""
        return all(f.satisfiable for f in self.findings)

    @property
    def prominence_findings(self):
        return [f for f in self.findings if f.kind == "prominence"]

    def describe(self):
        u = self.units
        bound = "" if u.certain else "  (LOWER BOUND — see refusals)"
        if not u.units:
            return "\n".join(
                [self.placement.describe(), f"  {u.text!r}",
                 "  count REFUSED — nothing in the line was read, so it is "
                 "unknown and not 0"]
                + ["  " + r.render().replace("\n", "\n  ")
                   for r in self.refusals])
        dens = ("no density: the declared duration is not positive"
                if self.per_pulse is None else
                f"= {_num(self.per_pulse)} per pulse, "
                f"{_num(self.per_bar)} per bar")
        out = [f"{self.placement.describe()}",
               f"  {u.text!r}",
               f"  {u.count} {u.unit_name}s over {_num(self.pulses)} pulses "
               f"{dens}{bound}"]
        if u.reading:
            out.append(f"  read as: {u.describe_reading()} (one whole "
                       f"dictionary reading)")
        for f in self.findings:
            out.append("  " + str(f).replace("\n", "\n  "))
        for r in self.refusals:
            out.append("  " + r.render().replace("\n", "\n  "))
        return "\n".join(out)


def _slot_positions(placement, sub):
    """Absolute slot pulses inside the span, anchored to the CYCLE origin.

    Anchored to the cycle and not to the line: a grid that started wherever the
    line started could never report a start as off-grid, which is the one thing
    it is for.
    """
    s = sub.s
    lo = math.ceil(placement.start * s)
    hi = math.ceil(placement.end * s)
    guard_expansion(max(0, hi - lo), "fit slots")
    return tuple(Fraction(j, s) for j in range(lo, hi))


def _max_prominent_on_heads(n, prom_idx, slots, is_head):
    """Largest number of prominent units that can sit on a head, over every
    ORDER-PRESERVING assignment of units to distinct slots.

    Order-preserving because a line is sung in its order; distinct because two
    units cannot share a slot at the declared subdivision. Returns None when
    there are not enough slots to hold the units at all.
    """
    S = len(slots)
    if n > S:
        return None
    prom = set(prom_idx)
    # best[i][j] = max hits placing units i.. into slots j..
    NEG = -1
    guard_expansion((n + 1) * (S + 1), "fit prominence DP cells", MAX_FIT_DP_CELLS)
    # Only the following row is needed: O(slots) memory rather than
    # O(units * slots), with an explicit bound on the remaining work.
    following = [0] * (S + 1)
    heads = [is_head(j) for j in range(S)]
    for i in range(n - 1, -1, -1):
        current = [NEG] * (S + 1)
        for j in range(S - 1, -1, -1):
            take = following[j + 1]
            if take >= 0:
                take += int(i in prom and heads[j])
            current[j] = max(current[j + 1], take)
        following = current
    return following[0] if following[0] >= 0 else None


def fit_line(text, placement, phon=None, subdivision=None, assume=None,
             beatgrid=None, line_index=None, strip_parens=True):
    """-> LineFit. Everything that follows from the declaration, and refusals
    for everything that does not.

    `subdivision`  a `Subdivision`. Without one, the slot questions refuse.
    `assume`       an `Isochrony`. Without one, no per-unit position is
                   produced and the setting questions refuse.
    `beatgrid`     a `declared_inputs.BeatGrid` — a REAL setting. Preferred
                   over `assume`, and it is the only path that is not
                   conditional on an assumption when its `derived_from` is
                   'audio' or 'notation'.
    `strip_parens` see `read_line`. Ignored when `text` is already a
                   `LineUnits` (the reading already happened).
    """
    units = text if isinstance(text, LineUnits) else \
        read_line(text, phon, strip_parens=strip_parens)
    # THE ANY-READING RULE (owner ruling 2026-10-01, HANDBOOK.md standing
    # rule 5), brought to the meter 2026-10-04. Until then a word whose
    # dictionary readings disagreed (`every`, `hour`, `didn't` on the count;
    # `somebody`, `because`, `records` on the stresses) left its line
    # unjudged here -- COUNT_IS_A_LOWER_BOUND or PROMINENCE_UNDECIDED -- and
    # a 104-line song with no finding standing came back uncertified on 34
    # such lines. Now the line is judged one whole reading at a time: the
    # first-listed reading unless it fails the declaration, then the
    # fewest-units one (`LineUnits.candidates`), and the reading that meets
    # the declaration, if any does, is the one reported. A word no
    # dictionary reads is still refused, as the ruling says.
    if units.disputed:
        fits = [fit_line(u, placement, phon=phon, subdivision=subdivision,
                         assume=assume, beatgrid=beatgrid,
                         line_index=line_index, strip_parens=strip_parens)
                for u in units.candidates()]
        return min(fits, key=lambda f: sum(not x.satisfiable
                                           for x in f.findings))
    fit = LineFit(units=units, placement=placement)
    p, c = placement, placement.cycle
    F, R = fit.findings, fit.refusals

    # -- 0. was there a signature at all? -----------------------------------
    #
    # THE OTHER HALF OF `UNDECLARED_GROUPING`, added 2026-08-14. That refusal
    # has always fired when a cycle does not say which pulses are heads, on
    # the argument that there are 2^(n-1) orderings and representing one by
    # fiat is doctrine 19's error. The BEATS and UNIT it sits beside were
    # meanwhile defaulted to 4 and 4 in silence, at four separate sites each
    # spelling the literal `4`: `Meter`'s own field defaults, `grid.Meter`'s
    # blueprint reader, `lyric_harness._grid_song`, and `_cycle_of` here.
    #
    # So a blueprint section that declared no meter was graded in common time
    # and told nobody, while the same section declaring no GROUPING refused
    # loudly -- half a declaration failing safe and half failing silent, in
    # one object. `grid.Meter`'s docstring reads "A time signature. Arbitrary;
    # nothing here privileges 4/4" directly above the two fields that do.
    #
    # THE FIRST FIX ONLY DISCLOSED IT, AND DISCLOSURE WAS THE WRONG
    # INSTRUMENT. It kept 4/4 and emitted a whole-draft NOTE, on the argument
    # that refusing would break every blueprint omitting the key. Measured,
    # that cost was SEVEN inline test sections and ZERO shipped blueprints —
    # so the argument was carrying a number nobody had run, which is the error
    # this repo names most often. And a note is advisory to a human and
    # invisible to an agent in a hurry: this session had already established
    # that a warning is walked past, so fixing a silent default with a
    # disclosure swapped a silence for a shrug.
    #
    # SO THE READER REFUSES NOW (`from_blueprint`, a ValueError the CLI turns
    # into `REFUSED …` exit 2, the same path a blueprint/draft length mismatch
    # already takes), and `AssumedMeter` is the only way past it. Being a
    # `_Sourced` it cannot be built without naming who assumed and why, and
    # that name is carried into this refusal and into everything conditional
    # on it. 4/4 is still reachable; what is gone is reaching it with nobody's
    # name on it.
    #
    # This branch is therefore no longer "we defaulted" — it is "somebody
    # declared an assumption", which is a different and answerable state.
    if not getattr(p, "meter_declared", True):
        who = getattr(p, "meter_assumed", "") or "(unattributed)"
        R.append(FitRefusal(
            "ASSUMED_METER",
            "what time signature this section is in",
            missing=f"a `meter` declaring both beats and unit on section "
                    f"{p.section!r}",
            detail=(f"read as {c.signature} on the authority of an "
                    f"`AssumedMeter` whose source is {who!r} — NOT because "
                    f"the blueprint said so. Every finding below that counts "
                    f"pulses (CROWDED, SPARSE, ANACRUSIS, BEAT_OUTSIDE_CYCLE, "
                    f"OVERRUNS_SECTION) is conditional on that assumption. "
                    f"REACHING THIS STATE NOW REQUIRES SOMEBODY TO HAVE NAMED "
                    f"THEMSELVES: an undeclared signature with no assumption "
                    f"REFUSES at the reader rather than falling to common "
                    f"time, the same way the `meter.groups` half of this same "
                    f"declaration has always refused "
                    f"(UNDECLARED_GROUPING)."),
            ends_with=(f"adding \"meter\": {{\"beats\": N, \"unit\": D}} "
                       f"to section {p.section!r}, which replaces "
                       f"{who!r}'s assumption with the writer's own "
                       f"declaration.")))

    # -- 1. is the declared placement even arithmetic? ----------------------

    if p.duration <= 0:
        F.append(FitFinding(
            "ZERO_DURATION",
            "the declared duration is not positive",
            f"duration {_num(p.duration)} pulses with {units.count} "
            f"{units.unit_name}s to place. `Line.duration` is the field that "
            f"says how much room the line gets; at or below zero it says "
            f"none.", kind="placement", satisfiable=False, line=p.text))
        return fit
    if p.beat >= p.pulses + 1:
        F.append(FitFinding(
            "BEAT_OUTSIDE_CYCLE",
            "the declared beat lies past the end of the bar",
            f"beat {_num(p.beat)} in {c.signature}, whose bar spans "
            f"[1, {_num(p.pulses + 1)}) — {_num(p.pulses)} pulses, 1-based. "
            f"This is `Line.beat` read for the first time; nothing had ever "
            f"checked it against the section's meter. The bound is the "
            f"BARLINE, not the last pulse's number: beat "
            f"{_num(p.pulses)}.5 is the second half of the last pulse and is "
            f"inside the bar — in 4/4 that is the 'and of four', the "
            f"commonest pickup position in popular song, and this test "
            f"declared it nonexistent until 2026-08-11.",
            kind="placement", satisfiable=False, line=p.text))
    if p.start < 0:
        F.append(FitFinding(
            "START_BEFORE_SECTION",
            "the line starts before its section's first downbeat",
            f"start {_num(p.start)} pulses relative to bar "
            f"{p.section_start_bar}. A pickup into the FIRST bar of a section "
            f"has to be carried by the previous section, whose meter may "
            f"differ — so the pulses before the barline are not this cycle's "
            f"pulses.", kind="placement", satisfiable=False, line=p.text))
    if p.section_pulses is not None and p.end > p.section_pulses:
        over = p.end - p.section_pulses
        F.append(FitFinding(
            "OVERRUNS_SECTION",
            "the declared span runs past the section's last barline",
            f"ends {_num(over)} pulses past bar "
            f"{p.section_start_bar + int(p.section_bars) - 1}. The tail sits "
            f"in the next section, whose cycle may be a different note value, "
            f"so the density below is computed on THIS cycle and is not a "
            f"single number across the boundary.",
            kind="placement", satisfiable=False, line=p.text))

    if not units.units:
        R.append(FitRefusal(
            "NOTHING_READ",
            "how many units this line asks the bar to hold",
            missing=f"any readable token in {units.text!r}",
            detail=("every token was refused, so the count is not 0 — it is "
                    "unknown. Doctrine 79: a refusal in the numerator charges "
                    "the wrong layer. " +
                    "; ".join(f"{r.token}: {r.cause}" for r in units.refused)),
            ends_with="a G2P fallback for out-of-lexicon words (known gap 1), "
                      "or a phonology that reads this script"))
        return fit

    # -- 2. density, and what the even division would demand ----------------

    if not units.certain:
        R.append(FitRefusal(
            "COUNT_IS_A_LOWER_BOUND",
            "the exact number of units this line asks the bar to hold",
            missing=f"{len(units.refused)} token(s) contributed nothing: "
                    + "; ".join(f"{r.token} ({r.cause})" for r in units.refused),
            detail=("the count and every density derived from it are LOWER "
                    "BOUNDS. Reporting them as measurements would charge the "
                    "ingestion layer's gap to the fit (doctrine 79). "
                    + " ".join(r.detail for r in units.refused)),
            ends_with="a G2P fallback for out-of-lexicon words (known gap 1) "
                      "and a numeral expansion on the tokeniser"))

    # BOTH NOTES NAME THE LINE'S OWN SPAN, `p.duration`, the number their
    # arithmetic uses. ~~`p.pulses`~~, the BAR's pulses, REPLACED 2026-11-21
    # (bug hunt F7): an 8-pulse line in 4/4 read "over 4 pulses".
    if fit.required_subdivision and fit.required_subdivision > 1:
        F.append(FitFinding(
            "CROWDED",
            f"more {units.unit_name}s than pulses — the pulse must divide",
            f"{units.count} {units.unit_name}s over {_num(p.duration)} pulses "
            f"needs at least {fit.required_subdivision} slots per pulse, i.e. "
            f"a {_frac_value_name(c.note_value(Fraction(1, fit.required_subdivision)))} "
            f"grid at the coarsest. Not impossible — a pulse subdivides — but "
            f"it is a demand the declaration makes on the setting.",
            kind="density"))
    elif fit.count < p.duration:
        F.append(FitFinding(
            "SPARSE",
            f"fewer {units.unit_name}s than pulses — pulses with nothing "
            f"declared on them",
            f"{units.count} {units.unit_name}s over {_num(p.duration)} pulses "
            f"leaves {_num(p.duration - units.count)} pulses unaccounted for. "
            f"Where they fall is a setting question and is refused below.",
            kind="density"))

    # -- 3. the anacrusis, and whether the declaration puts it on a grid ----

    if p.is_anacrusis:
        F.append(FitFinding(
            "ANACRUSIS",
            "the declared start is a pickup across the next barline",
            f"{_num(p.pickup)} pulses before the barline, "
            f"{_num(p.duration - p.pickup)} after. The start sits on a "
            f"{_grain(p.start_subdivision)}, which in {c.signature} is a "
            f"{_frac_value_name(p.start_note_value)} position.",
            kind="placement"))
    elif p.beat != 1:
        F.append(FitFinding(
            "LATE_ENTRY",
            "the line starts off the barline and does not cross the next one",
            f"beat {_num(p.beat)}, span {_num(p.duration)} pulses, "
            f"{_num(p.pickup)} pulses to the barline. An entry, not a pickup — "
            f"`grid.uniformity` counts both as 'not downbeat_locked' and they "
            f"are different placements.", kind="placement"))

    # -- 4. the slot grid: refused unless a subdivision is declared ---------

    if subdivision is None:
        R.append(FitRefusal(
            "NO_SUBDIVISION",
            "whether the declared start sits on a slot, and whether the units "
            "fit at all",
            missing="a Subdivision — how many slots a pulse carries",
            detail=("a pulse is not the smallest position a unit can take, "
                    "and how much smaller is a property of the SETTING, not "
                    "of the meter. Assuming a sixteenth-note grid would put a "
                    "number in the output that nobody declared. This line's "
                    f"start needs {_grain(p.start_subdivision)} and its count "
                    f"needs at least {fit.required_subdivision} slot(s) per "
                    f"pulse."),
            ends_with="Subdivision(slots_per_pulse=n, source=...) from the "
                      "arrangement, the score, or an explicit decision"))
    else:
        slots = _slot_positions(p, subdivision)
        fit.slots = len(slots)
        cond = f"Subdivision({subdivision.s}) — {subdivision.source}"
        if (p.start * subdivision.s).denominator != 1:
            F.append(FitFinding(
                "START_OFF_GRID",
                "the declared start is not on any slot of the declared "
                "subdivision",
                f"start {_num(p.start)} pulses at "
                f"{subdivision.s} slot(s) per pulse; the start needs "
                f"{_grain(p.start_subdivision)} "
                f"({_frac_value_name(p.start_note_value)} in {c.signature}). "
                f"Declared source: {subdivision.source}",
                kind="placement", satisfiable=False, conditional_on=cond))
        if units.count > len(slots):
            F.append(FitFinding(
                "SLOTS_EXCEEDED",
                f"more {units.unit_name}s than slots, at the declared "
                f"subdivision",
                f"{units.count} {units.unit_name}s, {len(slots)} slots "
                f"({_num(p.duration)} pulses x {subdivision.s}). No setting "
                f"places them one to a slot.",
                kind="placement", satisfiable=False, conditional_on=cond))

    # -- 5. prominence against the DECLARED grouping -----------------------
    #
    # NONE of this is a violation and none of it sets `satisfiable=False`.
    # "Every prominent unit on a group head" is a norm of some repertoires and
    # is precisely what others play against; declaring it here would be the
    # weighted quality score doctrine 6 forbids, wearing a metric hat. What is
    # reported is the arithmetic: how many CAN reach a head, and how many
    # cannot under any setting whatever.

    heads = p.heads()
    fit.heads = heads
    if isinstance(heads, FitRefusal):
        R.append(heads)
    if units.prominence_refusal is not None:
        R.append(units.prominence_refusal)
    if not isinstance(heads, FitRefusal) and units.prominence_refusal is None:
        prom = units.prominent
        rule = units.prominence_rule or "(the phonology declared no rule)"
        if units.prominence_undecided:
            R.append(FitRefusal(
                "PROMINENCE_UNDECIDED",
                "whether every prominent unit could reach a group head",
                missing=f"{len(units.prominence_undecided)} unit(s) whose "
                        f"prominence the phonology left undecided",
                detail=("a channel holding a `Readings` whose members "
                        "disagree is UNDECIDED, and None is not 0 "
                        "(quality/phonology KNOWLEDGE SETS). Counting an "
                        "undecided unit as unprominent would answer a "
                        "question about a reading nobody declared."),
                ends_with="a declared reading for the ambiguous word, or a "
                          "homograph resolution on the line"))
        if len(prom) > len(heads):
            F.append(FitFinding(
                "PROMINENCE_EXCEEDS_HEADS",
                f"more prominent {units.unit_name}s than group heads in the "
                f"span — at least {len(prom) - len(heads)} must fall off a "
                f"head under ANY setting",
                f"{len(prom)} prominent of {units.count}, pattern "
                f"{units.pattern()}; {len(heads)} head(s) at pulses "
                f"{tuple(_pos(p, h) for h in heads)} of {c.signature} as "
                f"{tuple(c.groups)}. Pigeonhole, so it needs no setting and no "
                f"subdivision — and it is a COUNT, not a complaint. "
                f"PROMINENCE HERE IS: {rule}",
                kind="prominence"))
        if len(heads) > units.count:
            F.append(FitFinding(
                "HEADS_EXCEED_UNITS",
                f"more group heads than {units.unit_name}s — at least "
                f"{len(heads) - units.count} head carries nothing at all",
                f"{units.count} {units.unit_name}s against {len(heads)} heads "
                f"at pulses {tuple(_pos(p, h) for h in heads)}. The line drags "
                f"across the grouping rather than crowding it.",
                kind="prominence"))
        if subdivision is not None and fit.slots and units.count <= fit.slots:
            slots = _slot_positions(p, subdivision)
            headset = {Fraction(h) for h in heads}
            best = _max_prominent_on_heads(
                len(units.units), [u.index for u in units.units if u.prominent],
                slots, lambda j: slots[j] in headset)
            fit.max_prominent_on_heads = best
            if best is not None and best < len(prom):
                F.append(FitFinding(
                    "PROMINENCE_CANNOT_ALIGN",
                    f"no order-preserving setting puts every prominent "
                    f"{units.unit_name} on a group head",
                    f"at most {best} of {len(prom)} can, over "
                    f"{fit.slots} slots at {subdivision.s} per pulse. Units "
                    f"are sung in order and no two share a slot, so this is "
                    f"the maximum over every setting the subdivision permits. "
                    f"PROMINENCE HERE IS: {rule}",
                    kind="prominence",
                    conditional_on=f"Subdivision({subdivision.s}) — "
                                   f"{subdivision.source}"))

    # -- 6. the SETTING: which unit sits where -----------------------------

    if beatgrid is not None:
        _read_beatgrid(fit, beatgrid, line_index)
    elif assume is not None:
        _place_isochronous(fit, assume)
    else:
        R.append(FitRefusal(
            "NO_SETTING",
            f"which {units.unit_name} sits on which pulse",
            missing="a syllable-to-beat map: (line, unit) -> pulse",
            detail=("MISSING.md G-1. `declared_inputs.BeatGrid` is the object "
                    "that accepts one, and R5 is PERMANENT: there is no audio "
                    "here, so the map arrives from a score, an arrangement or "
                    "a decision and never from the text. `Isochrony(source=)` "
                    "declares the even-division ASSUMPTION instead, and every "
                    "verdict through it is stamped conditional (doctrine 4)."),
            status="PERMANENT"))

    return fit


def _read_beatgrid(fit, grid, line_index):
    """Positions from a declared BeatGrid — R5's input, used as R5 defines it."""
    p = fit.placement
    pos, missing = [], []
    for u in fit.units.units:
        key = (line_index, u.index) if line_index is not None else (u.index,)
        v = grid.at(key)
        if v is None:
            missing.append(key)
        else:
            pos.append((u, Fraction(v)))
    if missing:
        fit.refusals.append(FitRefusal(
            "BEATGRID_INCOMPLETE",
            "which unit sits on which pulse",
            missing=f"no beat position for {missing[:4]}"
                    + (" ..." if len(missing) > 4 else ""),
            detail=("a BeatGrid maps (line, unit) -> Fraction pulses from the "
                    "cycle origin. A partial map answers for the units it "
                    "holds and refuses for the rest; it is not filled in."),
            status="PERMANENT"))
    if not pos:
        return
    heads = fit.heads
    on = None
    if not isinstance(heads, FitRefusal):
        hs = {Fraction(h) for h in heads}
        on = [(u.index, v, v in hs) for u, v in pos]
    cond = ("" if getattr(grid, "measured", False) else
            f"an ASSERTED grid ({grid.source}) — isochrony is not measured "
            f"here, so this is a function of the declaration (doctrine 4)")
    if on is not None:
        prom_off = [i for (i, _v, ok) in on
                    if not ok and fit.units.units[i].prominent]
        if prom_off:
            fit.findings.append(FitFinding(
                "PROMINENCE_OFF_HEAD",
                f"{len(prom_off)} prominent unit(s) land off a group head "
                f"under the declared setting",
                f"unit indices {prom_off}; heads at "
                f"{tuple(_pos(p, h) for h in heads)}. From: {grid.source}",
                kind="setting", conditional_on=cond))


def _place_isochronous(fit, assume):
    """Even division of the span. A DECLARED assumption, stamped as one."""
    p, u = fit.placement, fit.units
    n = len(u.units)
    if not n:
        return
    step = p.duration / n
    pos = tuple((k, p.start + step * k) for k in range(n))
    val = fit.even_division
    if val is not None and (val.denominator & (val.denominator - 1)):
        fit.findings.append(FitFinding(
            "TUPLET_REQUIRED",
            "an even division of the declared span is not a notatable note "
            "value",
            f"{n} units over {_num(p.duration)} pulses of "
            f"{p.cycle.signature} is {val} whole notes each — denominator "
            f"{val.denominator} is not a power of two, so the even division "
            f"is a {n}-tuplet across the span. Declared: {assume.source}",
            kind="setting", conditional_on=Isochrony.CONDITION))
    heads = fit.heads
    if isinstance(heads, FitRefusal):
        return
    hs = {Fraction(h) for h in heads}
    landed = [k for k, v in pos if v in hs]
    prom_on = [k for k, v in pos if v in hs and u.units[k].prominent]
    fit.findings.append(FitFinding(
        "EVEN_DIVISION_LANDINGS",
        f"{len(landed)} of {n} units land on a group head under even division",
        f"units {landed} of {n}; {len(prom_on)} of them prominent; heads at "
        f"{tuple(_pos(p, h) for h in heads)}. PROMINENCE HERE IS: "
        f"{u.prominence_rule or '(none declared)'}",
        kind="setting", conditional_on=Isochrony.CONDITION))


_NOTE_NAMES = {1: "whole", 2: "half", 4: "quarter", 8: "eighth",
               16: "sixteenth", 32: "thirty-second", 64: "sixty-fourth",
               128: "hundred-twenty-eighth"}


def _frac_value_name(v):
    """A note VALUE named, never a duration. `1/16 whole note` is declared;
    `125 ms` additionally needs a declared tempo."""
    v = Fraction(v)
    if v.numerator == 1 and v.denominator in _NOTE_NAMES:
        return f"{_NOTE_NAMES[v.denominator]}-note"
    return f"{v} whole-note"


# ---------------------------------------------------------------------------
# SECTIONS AND SONGS
# ---------------------------------------------------------------------------


def _uncovered_bars(spans, pulses, bars, start_bar):
    """-> tuple of ABSOLUTE bar numbers that no span touches.

    `spans` is an iterable of (start, end) pulse offsets measured from the
    SECTION's own first downbeat, which is the only frame in which they are
    commensurable (see `Placement`). The one definition of bar coverage in
    this module: `SectionFit.uncovered_bars` calls it with its own lines'
    placements and `uncovered_bar_findings` calls it with a flat `LineFit`
    list's, so the table column and the finding cannot report two different
    sets of bars.
    """
    P = Fraction(pulses)
    bars = exact_integer(bars, "section bars", 0)
    guard_expansion(bars, "uncovered bars")
    covered = set()
    for a, b in spans:
        k = max(0, int(a // P))
        b = min(b, bars * P)
        while Fraction(k) * P < b:
            if 0 <= k < bars:
                covered.add(k)
            k += 1
    return tuple(start_bar + k for k in range(bars) if k not in covered)


@dataclass
class SectionFit:
    name: str
    cycle: object
    bars: int
    start_bar: int
    lines: list = field(default_factory=list)
    metric_complexity: list = field(default_factory=list)

    @property
    def units(self):
        return sum(l.count for l in self.lines)

    @property
    def unit_name(self):
        return self.lines[0].units.unit_name if self.lines else "syllable"

    @property
    def per_bar(self):
        return Fraction(self.units, self.bars) if self.bars else None

    @property
    def certain(self):
        return all(l.units.certain for l in self.lines)

    @property
    def unsatisfiable(self):
        return [l for l in self.lines if not l.satisfiable]

    def overlaps(self):
        """Pairs of lines whose declared spans intersect -> (i, j, pulses).

        `grid.Line` says lines MAY overlap and means it — two vocal parts, a
        call over a response. For FIT it is still worth naming, because the
        bars in the intersection carry both lines' units and the per-bar
        density there is the SUM, which no per-line number shows.
        """
        out = []
        for i in range(len(self.lines)):
            for j in range(i + 1, len(self.lines)):
                a, b = self.lines[i].placement, self.lines[j].placement
                lo, hi = max(a.start, b.start), min(a.end, b.end)
                if hi > lo:
                    out.append((i, j, hi - lo))
        return out

    def uncovered_bars(self):
        """Bars of the section no line's declared span touches. A grid fact,
        available because the placement is declared.

        The arithmetic moved to `_uncovered_bars` 2026-08-14 and this method
        CALLS it rather than keeping a copy: `uncovered_bar_findings` needs
        the same answer from a flat `LineFit` list (see that function), and
        two spellings of a coverage rule is how the record and the behaviour
        drift apart — the failure `unread_final_piece` was collapsed into one
        predicate to prevent (doctrine 1).
        """
        return _uncovered_bars(
            [(l.placement.start, l.placement.end) for l in self.lines],
            self.cycle.pulses, self.bars, self.start_bar)

    def fighting(self):
        """Lines whose declared prominence cannot all reach the declared
        grouping's heads. A count of lines, not a verdict on any of them."""
        return [l for l in self.lines if l.prominence_findings]

    def crowded(self):
        return [l for l in self.lines
                if any(f.code == "CROWDED" for f in l.findings)]

    def refusal_codes(self):
        out = {}
        for l in self.lines:
            for r in l.refusals:
                out[r.code] = out.get(r.code, 0) + 1
        return out


@dataclass
class SongFit:
    sections: list = field(default_factory=list)
    #: [FitFinding] that belong to a SECTION rather than to any line —
    #: `UNCOVERED_BARS` is the whole population today. Deliberately NOT
    #: folded into `findings()`: that method is the per-LINE set, a caller
    #: counting it is counting lines with something wrong, and a section fact
    #: added to it would inflate that count with something no line did
    #: (doctrine 79/91 — never sum two counts that ask different questions).
    section_findings: list = field(default_factory=list)

    @property
    def lines(self):
        return [l for s in self.sections for l in s.lines]

    def table(self):
        """-> rows: section, meter, grouping, bars, lines, units, units/bar,
        unsatisfiable, fighting-the-grouping, refusal codes."""
        rows = []
        for s in self.sections:
            rows.append({
                "section": s.name,
                "meter": s.cycle.signature,
                "groups": tuple(s.cycle.groups) or None,
                "bars": s.bars,
                "lines": len(s.lines),
                "unit": s.unit_name,
                "units": s.units,
                "per_bar": s.per_bar,
                "exact": s.certain,
                "unsatisfiable": len(s.unsatisfiable),
                "crowded": len(s.crowded()),
                "fighting": len(s.fighting()),
                "overlaps": len(s.overlaps()),
                "uncovered_bars": s.uncovered_bars(),
                "refusals": s.refusal_codes(),
            })
            if s.metric_complexity:
                from quality.metric_complexity import complexity_report
                rows[-1]["metric_complexity"] = complexity_report(
                    s.metric_complexity, s.bars, s.cycle.pulses)
        return rows

    def findings(self):
        return [f for l in self.lines for f in l.findings]

    def refusals(self):
        return [r for l in self.lines for r in l.refusals]


def _cycle_of(raw, section=None):
    # `section_meter` is the SHARED predicate -- `grid.song_from_blueprint`
    # and `lyric_harness._grid_song` read the same field through the same
    # call, so a `"meter": "4/4"` cannot be a refusal there and a traceback
    # here. It returns `{}` for an ABSENT meter, which keeps the defaults
    # below exactly as they were.
    meterdict = section_meter(raw, section)
    return Cycle(pulses=exact_number(meterdict.get("beats", 4), "meter beats"),
                 unit=exact_integer(meterdict.get("unit", 4), "meter unit", 1),
                 groups=tuple(meterdict.get("groups", ()) or ()))


def section_key(placement):
    """-> the hashable IDENTITY of the section instance a `Placement` sits in.

    TWO SECTIONS MAY SHARE A NAME, and verse/chorus/bridge/chorus is the most
    ordinary song form there is. A name is what the writer CALLS a span
    (`grid.Section`'s own docstring: "it is what the writer calls this span,
    and it is deliberately not evidence"), so it identifies a span no better
    than a title identifies a line. `grid.Song.lines_in` already refuses to
    match on it — "Matching by name was wrong and the demo caught it: a song
    with two sections both called 'chorus' collapsed them" — and this is the
    same sentence said in `fit.py`'s own vocabulary, where the collapse is
    arithmetic rather than a count.

    The pair is `(section_start_bar, section)` and the FIRST half is the
    load-bearing one: `Placement.start`/`.end` are pulse offsets FROM THE
    SECTION'S OWN FIRST DOWNBEAT, so two placements' numbers are commensurable
    exactly when they share that downbeat. The name rides along so a caller
    reading a key can see which span it names, and so two spans that somehow
    declare the same start bar under different names stay apart.
    """
    return (placement.section_start_bar, placement.section)


def _owner_of(secs, name, bar, get):
    """-> the section a line belongs to, resolving a REPEATED name by bar.

    `get(section, field)` reads `"name"`/`"start_bar"`/`"bars"` off whatever
    shape the caller's sections are (this module's dicts, or a duck-typed
    `grid.Section`), so one resolution serves both readers here.

    A declared name still wins over the bar range when it is UNAMBIGUOUS —
    that is a declaration, and doctrine 1 says a declared coordinate is not
    silently outranked. It cannot win when the writer used it twice: a
    `{"section": "chorus"}` on a song with two choruses names a SET, and the
    bar is the coordinate that says which member. `{s["name"]: s for s in
    secs}` answered "the last one" there, silently, which put every line of
    the FIRST chorus 14 bars before its own section's downbeat and gave it a
    NEGATIVE offset.
    """
    hits = [s for s in secs if get(s, "name") == name]
    if len(hits) == 1:
        return hits[0]
    for s in hits or ():
        if get(s, "start_bar") <= bar < get(s, "start_bar") + get(s, "bars"):
            return s
    if name:
        raise ValueError(f"line has no unique section {name!r} at bar {bar}")
    owners = [s for s in secs if get(s, "start_bar") <= bar < get(s, "start_bar") + get(s, "bars")]
    if len(owners) != 1:
        raise ValueError(f"line has no unique section at bar {bar}")
    return owners[0]


def from_blueprint(obj, assume_meter=None):
    """-> (sections, placements) from a blueprint dict or path.

    Deliberately does NOT import `quality/grid.py`: a `grid.Song` is accepted
    through `from_song` by duck typing instead, so this module has no build
    dependency on a file another cell owns this round.
    """
    if isinstance(obj, str):
        with open(obj) as fh:
            obj = json.load(fh)
    validate_blueprint(obj)
    secs, bar = [], 1
    for s in obj.get("sections", []):
        # `section_meter` is the SHARED TYPE CHECK, and it runs BEFORE the
        # declaration test rather than instead of it: it turns a
        # `"meter": "4/4"` string into an accurate refusal naming what it
        # found, and answers `{}` for an ABSENT meter -- which is exactly
        # what the undeclared-signature refusal below is for. Two
        # different defects, two different messages, one field.
        md = section_meter(s.get("meter"), s.get("name"))
        # BOTH HALVES, INDEPENDENTLY: a section may legally declare `beats`
        # and default `unit`, and calling that "declared" would hide exactly
        # the half that was guessed.
        declared = ("beats" in md and "unit" in md)
        if declared:
            cyc, assumed = _cycle_of(md), ""
        elif assume_meter is not None:
            cyc = Cycle(pulses=exact_number(assume_meter.beats, "meter beats"),
                        unit=exact_integer(assume_meter.unit, "meter unit", 1),
                        groups=tuple(md.get("groups", ()) or ()))
            assumed = assume_meter.source
        else:
            raise ValueError(
                f"section {s.get('name')!r} declares no time signature, and "
                f"no `assume_meter` was given. This USED to fall to 4/4 in "
                f"silence at four separate sites, which is the one thing "
                f"`Meter`'s own docstring says it does not do: 'Arbitrary; "
                f"nothing here privileges 4/4.' Declare "
                f"\"meter\": {{\"beats\": N, \"unit\": D}} on the section, or "
                f"pass fit.AssumedMeter(beats=..., unit=..., source='who "
                f"decided and why') and wear the assumption in the report. "
                f"5/4, 7/8, 6/8 and 12/8 cost exactly the same to declare.")
        start = int(s.get("start_bar", bar))
        secs.append({"name": s["name"], "cycle": cyc,
                     "bars": int(s["bars"]), "start_bar": start,
                     "meter_declared": declared, "meter_assumed": assumed,
                     "metric_complexity": s.get("metric_complexity", [])})
        bar = start + int(s["bars"])

    def owner(l):
        # NOT `{s["name"]: s for s in secs}` — that silently kept the LAST of
        # two same-named sections, so a verse/chorus/bridge/chorus blueprint
        # measured the first chorus's lines from the second chorus's downbeat.
        return _owner_of(secs, l.get("section"), int(l["bar"]),
                         lambda s, f: s[f])

    places = []
    for l in obj.get("lines", []):
        s = owner(l)
        places.append(Placement(
            cycle=s["cycle"], bar=int(l["bar"]),
            beat=_frac(l.get("beat", 1)), duration=_frac(l.get("duration", 4)),
            section=s["name"], section_start_bar=s["start_bar"],
            section_bars=s["bars"], text=l.get("text", ""),
            meter_declared=s.get("meter_declared", True),
            meter_assumed=s.get("meter_assumed", "")))
    return secs, places


def from_song(song):
    """-> (sections, placements) from anything shaped like a `grid.Song`.

    Duck-typed on `.sections` / `.lines` and their fields, so `grid.Meter`'s
    `beats`/`unit`/`groups` become a `meter.Cycle` here. `grid.Meter.cycle`
    already builds one; this reads the three fields directly so a Song that
    predates that property still works.
    """
    secs, bar = [], 1
    for s in song.sections:
        m = s.meter
        cyc = getattr(m, "cycle", None)
        if cyc is None or not hasattr(cyc, "group_starts"):
            cyc = Cycle(pulses=m.beats, unit=m.unit,
                        groups=tuple(getattr(m, "groups", ()) or ()))
        complexity = getattr(s, "metric_complexity", [])
        if complexity != []:
            from quality.metric_complexity import read_complexity
            read_complexity(complexity, s.bars, cyc.pulses)
        start = exact_integer(getattr(s, "start_bar", bar), "section start_bar", 1)
        # `getattr` with True, duck-typed like everything else here: a Song
        # predating `grid.Meter.declared` reports declared, which is the same
        # answer this function gave before the coordinate existed.
        secs.append({"name": s.name, "cycle": cyc, "bars": exact_integer(s.bars, "section bars", 1),
                     "start_bar": start,
                     "meter_declared": bool(getattr(m, "declared", True)),
                     "meter_assumed": str(getattr(m, "assumed", "") or ""),
                     "metric_complexity": complexity})
        bar = start + exact_integer(s.bars, "section bars", 1)
    places = []
    for l in song.lines:
        # Same resolution `from_blueprint` uses, and for the same reason: a
        # `grid.Song` carries `Line.section` as a NAME, and a name a writer
        # used twice picks out a set of spans rather than one.
        s = _owner_of(secs, getattr(l, "section", ""), int(l.bar),
                      lambda s, f: s[f]) or secs[-1]
        places.append(Placement(
            cycle=s["cycle"], bar=int(l.bar), beat=_frac(l.beat),
            duration=_frac(l.duration), section=s["name"],
            section_start_bar=s["start_bar"], section_bars=s["bars"],
            text=l.text, meter_declared=s.get("meter_declared", True),
            meter_assumed=s.get("meter_assumed", "")))
    return secs, places


def overlap_findings(fits):
    """-> {index: [FitFinding]}, the OVERLAPPING_SPANS findings for a flat list
    of `LineFit` in declared order. Indices are into `fits`.

    Overlap is a relation BETWEEN lines, so it cannot be seen from inside one,
    which is why `fit_line` does not look for it and why this is a second pass.
    It takes the FLAT list rather than a `SongFit` because that is the object
    both callers actually hold: `fit_song` has it before it has sections, and
    `revise.Reviser._meter_findings` — which calls `fit_line` per line and
    never builds a `SongFit` at all — has nothing else. Written as a method on
    `SongFit` this check would have stayed unreachable from the revision loop,
    which is the surface gap it exists to close (doctrine 48: a check nobody
    can reach is decoration, and a check reachable from one surface only is
    that at every other surface).

    Lines are compared WITHIN a section and never across one: a pulse offset is
    measured from the section's own first downbeat (see `Placement`), so two
    numbers from different sections are not commensurable and their
    intersection would be arithmetic on two different units.

    WITHIN A SECTION IS NOT WITHIN A SECTION NAME, and keying on the name broke
    exactly the invariant the paragraph above states. Two sections called
    `chorus` are two spans with two different downbeats; bucketed together,
    every line of the first chorus "intersects" its own return fourteen bars
    later, because both are 0 pulses from their own section's start and 0
    equals 0. Measured on a four-section verse/chorus/bridge/chorus blueprint:
    EIGHT spurious `OVERLAPPING_SPANS`, every one of them a line against its
    own repeat, all of which vanished when the second section was renamed —
    which is what proved it was the key and not the arithmetic. `section_key`
    buckets on the section's own downbeat instead.
    """
    by_section = {}
    for idx, f in enumerate(fits):
        by_section.setdefault(section_key(f.placement), []).append(idx)
    out = {}
    for members in by_section.values():
        for m in range(len(members)):
            for n in range(m + 1, len(members)):
                ia, ib = members[m], members[n]
                a, b = fits[ia], fits[ib]
                pa, pb = a.placement, b.placement
                lo, hi = max(pa.start, pb.start), min(pa.end, pb.end)
                if hi <= lo:
                    continue
                span, both = hi - lo, a.count + b.count
                for i, one, other in ((ia, a, b), (ib, b, a)):
                    out.setdefault(i, []).append(FitFinding(
                        "OVERLAPPING_SPANS",
                        "two declared spans intersect — the shared pulses "
                        "carry both lines",
                        f"{_num(span)} pulses shared with "
                        f"{other.units.text!r}; "
                        f"{both} {one.units.unit_name}s across the two lines "
                        f"over the intersection. Legal — `grid.Line` says "
                        f"lines may overlap — and the per-line density above "
                        f"does not show it.", kind="density"))
    return out


def _sec(s, key):
    """One field of a declared section, whichever shape the caller holds:
    `from_blueprint`/`from_song` hand back dicts, a `SongFit` holds
    `SectionFit` objects, and both are legitimate arguments below."""
    return s[key] if isinstance(s, dict) else getattr(s, key)


def uncovered_bar_findings(fits, sections=()):
    """-> [FitFinding], one per SECTION holding a bar no line's declared span
    touches. NOT keyed to any line, and that is the point.

    THE SAME EXTRACTION `overlap_findings` IS, ONE RELATION FURTHER OUT.
    `SectionFit.uncovered_bars` answers this and `SongFit.table` prints it,
    which made the whole check reachable from the `fit` verb and from nothing
    else: `revise.Reviser._meter_findings` calls `fit_line` per line and never
    builds a `SongFit`, so a bar nobody sings was invisible to `inspect`,
    `brief`, `verify`, `revise` and `song`. Coverage is a relation between a
    SECTION and the lines declared inside it, so `fit_line` structurally
    cannot produce it — the identical argument that moved `overlap_findings`
    out of `SectionFit.overlaps`, and `overlap_findings`'s own docstring
    states the consequence of not making the move: "Written as a method on
    `SongFit` this check would have stayed unreachable from the revision
    loop." `uncovered_bars` was left as a method on `SongFit`, so it stayed
    exactly there.

    `fits` is the flat `LineFit` list in declared order — the object BOTH
    callers already hold — and every coordinate this needs is on the
    `Placement`: `section`, `section_start_bar`, `section_bars` and the
    section's own `cycle`. `sections` is the declared section list
    (`from_blueprint`/`from_song`'s dicts, or a `SongFit`'s `SectionFit`
    objects) and is OPTIONAL, but it is not decoration: a section with NO
    LINES AT ALL contributes nothing to `fits`, so without it the archetypal
    case — an instrumental break declared as bars and never written to —
    would be silently skipped by the check named after it. Supplied, it also
    fixes the order; omitted, sections come out in order of first appearance.

    SATISFIABLE, ALWAYS, AND THAT IS THE SEVERITY DECISION MADE HERE RATHER
    THAN DOWNSTREAM (`_meter_findings` reads `satisfiable` and forms no
    second opinion). An empty bar is not a contradiction in the declaration:
    a rest, an instrumental break, a held note over the bar line, a vamp, a
    section whose words are not written yet. `UNANSWERABLE` in this module
    already says melisma is PERMANENT without a setting, so this layer cannot
    even tell a held syllable from a silent bar — charging the writer for one
    would be a norm nobody declared (doctrine 96), which is the same reason
    `crowded` and `fighting` are counts and not verdicts.
    """
    # Repeated display names are different spans. Keep the same concrete
    # occurrence key as overlap_findings, including wholly empty sections.
    by_section, order = {}, []
    for f in fits:
        key = section_key(f.placement)
        if key not in by_section:
            by_section[key] = []
            order.append(key)
        by_section[key].append(f)
    geometry = {}
    for s in sections:
        key = (int(_sec(s, "start_bar")), _sec(s, "name"))
        geometry[key] = (_sec(s, "cycle").pulses, int(_sec(s, "bars")), key[0])
        if key not in by_section:
            by_section[key] = []
            order.append(key)
    if sections:
        declared = [(int(_sec(s, "start_bar")), _sec(s, "name")) for s in sections]
        order = declared + [key for key in order if key not in set(declared)]
    out = []
    for key in order:
        name = key[1]
        members = by_section[key]
        if key in geometry:
            pulses, bars, start_bar = geometry[key]
        elif members:
            p = members[0].placement
            if p.section_bars is None:
                continue
            pulses, bars = p.cycle.pulses, int(p.section_bars)
            start_bar = int(p.section_start_bar)
        else:                                    # pragma: no cover
            continue
        ub = _uncovered_bars([(m.placement.start, m.placement.end)
                              for m in members], pulses, bars, start_bar)
        if not ub:
            continue
        held = ", ".join(str(b) for b in range(start_bar, start_bar + bars)
                         if b not in ub) or "none"
        out.append(FitFinding(
            "UNCOVERED_BARS",
            f"{len(ub)} of {bars} bar(s) of section {name!r} carry no "
            f"line: {', '.join(str(b) for b in ub)}",
            f"{len(members)} line(s) are declared in this section and their "
            f"spans cover bars {held}"
            f". LEGAL, and named rather than charged: an empty bar is a rest, "
            f"an instrumental break, a held syllable this layer cannot see "
            f"(melisma is PERMANENT without a setting — see UNANSWERABLE), or "
            f"a section whose words are not written yet. It is a fact about "
            f"the DECLARATION — bar, beat and duration — and not about any "
            f"line's WORDS, so no line is named: rewriting one would not "
            f"change the answer. `SongFit.table`'s `empty bars` column is the "
            f"same tuple, computed by the same `_uncovered_bars`.",
            kind="placement"))
    return out


def fit_song(obj, phon=None, subdivision=None, assume=None,
             strip_parens=True, assume_meter=None):
    """-> SongFit. `obj` is a blueprint path, a blueprint dict, or a Song.

    `strip_parens` see `read_line`, forwarded to every line in the song."""
    if hasattr(obj, "sections") and hasattr(obj, "lines"):
        secs, places = from_song(obj)
    else:
        secs, places = from_blueprint(obj, assume_meter=assume_meter)
    guard_expansion(sum(s["bars"] for s in secs), "song bars")
    head_bound = 0
    slot_bound = 0
    for p in places:
        starts = p.cycle.group_starts()
        if starts:
            head_bound += max(0, math.ceil(p.duration / p.cycle.pulses) + 1) * len(starts)
        if subdivision is not None:
            slot_bound += max(0, math.ceil(p.end * subdivision.s) - math.ceil(p.start * subdivision.s))
    guard_expansion(head_bound, "song cycle heads")
    guard_expansion(slot_bound, "song fit slots")
    guard_expansion(sum(len(p.text) for p in places), "song lyric characters", 1_048_576)
    readings = [read_line(p.text, phon, strip_parens=strip_parens) for p in places]
    if subdivision is not None:
        dp_work = 0
        for p, reading in zip(places, readings):
            slots = max(0, math.ceil(p.end * subdivision.s) - math.ceil(p.start * subdivision.s))
            for whole in reading.candidates():
                if len(whole.units) <= slots:
                    dp_work += (len(whole.units) + 1) * (slots + 1)
        guard_expansion(dp_work, "song prominence DP cells", MAX_FIT_DP_CELLS)
    out = SongFit(sections=[SectionFit(name=s["name"], cycle=s["cycle"],
                                       bars=s["bars"], start_bar=s["start_bar"],
                                       metric_complexity=s.get("metric_complexity", []))
                            for s in secs])
    # KEYED ON THE SECTION, NOT ON ITS NAME. `{s.name: s for s in
    # out.sections}` kept the last of two same-named sections, so every line
    # of a repeated chorus was filed under its LAST instance: the first
    # `SectionFit` reported zero lines and the second reported double, and
    # `table()`'s per-bar density, `uncovered_bars()` and `overlaps()` all
    # read off those lists.
    by_sec = {(s.start_bar, s.name): s for s in out.sections}
    fits = []
    for i, p in enumerate(places):
        f = fit_line(readings[i], p, phon=phon, subdivision=subdivision,
                     assume=assume, line_index=i, strip_parens=strip_parens)
        fits.append(f)
        by_sec[section_key(p)].lines.append(f)
    for i, fs in overlap_findings(fits).items():
        fits[i].findings.extend(fs)
    # SECTION-scoped, so it goes on the SongFit and never on a line. The
    # `fit` verb has always had this number as a table column; a caller that
    # reads findings rather than renders a table had no way to reach it.
    out.section_findings.extend(uncovered_bar_findings(fits, secs))
    return out


# ---------------------------------------------------------------------------
# WHAT THIS LAYER CAN AND CANNOT BE ASKED
# ---------------------------------------------------------------------------

#: The deliverable is the boundary as much as the code, so it is a value in the
#: module rather than a paragraph in a report nobody imports.
ANSWERABLE = (
    "how many grid units must this bar accommodate, in the phonology's own "
    "declared unit",
    "how many of the line's tokens could NOT be read, and what that makes the "
    "count a bound on",
    "how many pulses does the declared placement provide, and how many bars",
    "what is the density -- units per pulse and units per bar, exact rationals",
    "what is the smallest slots-per-pulse subdivision that holds one unit per "
    "slot",
    "what note VALUE does the declared start sit on -- a 1/16 position in 7/8 "
    "is a fact about the declaration",
    "is the declared beat a pulse the bar actually has",
    "does the declared span stay inside its section",
    "is the declared start a pickup across the next barline, or a late entry",
    "how many group heads does the span cover, when a grouping is declared",
    "can every prominent unit reach a group head -- NO, by pigeonhole, "
    "whenever there are more of them than heads",
    "at a DECLARED subdivision: does the start sit on a slot, do the units "
    "fit, and can every prominent unit reach a head",
    "under a DECLARED setting or a DECLARED isochrony: which units land on "
    "heads",
    "which bars of a section no declared line touches",
    "do two lines of the same section share bar-time, and how many pulses of "
    "it -- a relation BETWEEN lines, so `fit_line` cannot answer it and "
    "`overlap_findings` is the entry point that can",
)

UNANSWERABLE = (
    ("whether a line is too fast to sing",
     "PERMANENT without a performance model: declared seconds are available "
     "(MISSING.md C-5), but tempo alone does not establish singability"),
    ("whether the singer LANDS on the beat, ahead of it or behind it",
     "PERMANENT: MISSING.md C-4 -- pushes, pulls and laid-back placement are "
     "a performance channel no text carries, and doctrine 4 says 'on the "
     "beat' is not a claim this project can make"),
    ("which unit sits on which pulse, absent a declaration",
     "PERMANENT for the MEASUREMENT (R5), SCHEDULED for the plumbing: "
     "`BeatGrid` accepts a map from a score or an arrangement and this module "
     "reads it"),
    ("whether a syllable is held over several pulses (melisma) or several "
     "syllables share one",
     "PERMANENT without a setting: that IS the setting, and it comes from "
     "notation, not from text"),
    ("which grouping a section 'really' has, when none is declared",
     "PERMANENT: doctrine 19 -- an argmax over the 2^(n-1) compositions is "
     "biased and must be withheld; `conventional_grouping()` exists and is "
     "labelled a convention"),
    ("whether a prominent unit lands on a head, in a phonology that declines "
     "a prominence pattern",
     "PERMANENT: doctrine 35 -- `som` has pitch accent, `ltc`'s binary is "
     "平/仄, and a plausible-looking stress pattern for either is a number "
     "nobody could catch"),
    ("whether the line BREATHES, whether a long vowel sits on a long note, "
     "whether a word is broken across a rest",
     "SCHEDULED in part: MISSING.md G-2. The vowel-length half needs "
     "`Syllable` to carry length (MISSING.md F-2); the rest needs a setting"),
)


# ---------------------------------------------------------------------------


def report(fit, verbose=False):
    rows = fit.table()
    w = max(len(r["section"]) for r in rows) if rows else 8
    out = []
    out.append(f"  {'section'.ljust(w)}  meter  group   bars  line   unit  "
               f"per bar  UNSAT  crowd  fight  over  empty bars")
    for r in rows:
        g = ("+".join(str(x) for x in r["groups"]) if r["groups"]
             else "UNDECL")
        pb = f"{float(r['per_bar']):.2f}" if r["per_bar"] is not None else "-"
        exact = "" if r["exact"] else "*"
        ub = r["uncovered_bars"]
        ubs = (f"{len(ub)}" + (f" {ub[0]}..{ub[-1]}" if ub else "")) if ub \
            else "0"
        out.append(f"  {r['section'].ljust(w)}  {r['meter']:>5}  {g:<6} "
                   f"{r['bars']:>5}  {r['lines']:>4}  {r['units']:>4}{exact:1} "
                   f"{pb:>7}  {r['unsatisfiable']:>5}  {r['crowded']:>5}  "
                   f"{r['fighting']:>5}  {r['overlaps']:>4}  {ubs}")
        if r.get("metric_complexity"):
            out.append("    METRIC COMPLEXITY — declared intent; score-pulse fit above "
                       "does not assign syllables to these events or measure performance")
            out.append("    " + json.dumps(r["metric_complexity"], ensure_ascii=False))
    tot = sum(r["units"] for r in rows)
    bars = sum(r["bars"] for r in rows)
    out.append(f"  {'TOTAL'.ljust(w)}  {'':>5}  {'':<6} {bars:>5}  "
               f"{len(fit.lines):>4}  {tot:>4}")
    out.append("  * the count is a LOWER BOUND: a token was refused "
               "(doctrine 79). UNSAT counts lines whose DECLARATION "
               "contradicts itself;")
    out.append("    `fight` counts lines with more prominent units than the "
               "span has group heads, which is a count and not a verdict.")
    codes = {}
    for s in fit.sections:
        for k, v in s.refusal_codes().items():
            codes[k] = codes.get(k, 0) + v
    out.append("  REFUSED, by cause: "
               + ", ".join(f"{k} x{v}" for k, v in sorted(codes.items())))
    if verbose:
        for s in fit.sections:
            for l in s.lines:
                out.append("")
                out.append(l.describe())
    return "\n".join(out)


def main(argv):
    # A BLUEPRINT IS NAMED, NEVER DEFAULTED (2026-12-08, the owner's rule
    # "seeds, not typed lines"): ~~with no path this fitted the typed
    # fixture `fixtures/mandate_song.blueprint.json`~~, which is deleted.
    if len(argv) < 2 or argv[1].startswith("-"):
        print("usage: python3 quality/fit.py BLUEPRINT.json [--subdivision N] "
              "[--isochronous] [-v]", file=sys.stderr)
        return 2
    path = argv[1]
    sub = None
    if "--subdivision" in argv:
        n = int(argv[argv.index("--subdivision") + 1])
        sub = Subdivision(slots_per_pulse=n,
                          source="command line --subdivision, an explicit "
                                 "decision by whoever ran this")
    assume = None
    if "--isochronous" in argv:
        assume = Isochrony(source="command line --isochronous, an explicit "
                                  "assumption by whoever ran this")
    f = fit_song(path, subdivision=sub, assume=assume)
    print(f"FIT: {os.path.basename(path)}")
    print(report(f, verbose="-v" in argv))
    print("\nWHAT THIS LAYER CAN BE ASKED")
    for q in ANSWERABLE:
        print(f"  ? {q}")
    print("\nWHAT IT CANNOT, AND WHY")
    for q, why in UNANSWERABLE:
        print(f"  X {q}\n      {why}")
    return 0


__all__ = ["Unit", "RefusedToken", "LineUnits", "read_line", "Placement",
           "Subdivision", "Isochrony", "FitFinding", "FitRefusal", "Refused",
           "FitError", "LineFit", "fit_line", "SectionFit", "SongFit",
           "fit_song", "from_blueprint", "from_song", "overlap_findings",
           "uncovered_bar_findings", "report",
           "ANSWERABLE", "UNANSWERABLE"]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
