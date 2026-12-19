#!/usr/bin/env python3
"""The PLANNING phase: a song request in, a blueprint and a mandate out.

WHAT THIS IS. The front half of the songwriter — the phase CLAUDE.md's
standing rule §2 records as the hole. It takes a REQUEST (a form, an optional
length, a declared seed) and produces the two artifacts every downstream layer
already demands: a blueprint (sections, bars, meters, line slots) and a
mandate (groups, returns, subdivision), plus a writer brief in the same shape
the coverage experiment's blind seeds used. It writes NO WORDS: the writer is
outside the harness (CLAUDE.md, first page), and the plan's line slots are
empty on purpose.

V2 (2026-08-18) — DERIVED SPACES, NOT TABLES. The owner's finding on v1,
verbatim in effect: a huge bias toward 4 lines and 4/4, because v1 pinned
`LINES_PER_FUNCTION` at constants, listed three meters by hand, and wrote
five patterns as strings. Every one of those tables is replaced by a
GENERATOR over a space the enforcement layers already grade:

- METERS are derived from the cycle grammar — any beat count whose pulse
  grouping is a composition into 2s and 3s (the attested additive-meter
  vocabulary), at any bars-per-line and subdivision, FILTERED by one derived
  envelope. CEILING, in BEATS: a line runs at most `PLANNED_LINE_CHARS`
  beats (200: a line of that many characters, a syllable at least one
  character, a sung line at least one syllable per beat --
  `BEATS_PER_SYLLABLE_MAX`, the one declared step in the chain; the line
  limit itself rose to 512 on 2026-11-12 and the planner's range did not). There is no
  floor beyond the composition grammar's own two beats: a line of one
  syllable is a line. ~~BOTH OF ITS ENDS ARE THE SAME CALIBRATED BAND READ IN
  DIFFERENT UNITS (2026-08-23, `MISSING.md` M-81(B)): the ceiling the
  `DENSITY` band's 12 in beats, the floor its 5 in slots~~ — struck
  2026-09-28 by owner ruling: the 5–12 syllables-per-line band is a survey of
  what is common, not a rule about what a line can be, and it is removed with
  no replacement. ~~the ceiling is the band's ceiling times one declared multiplier
  (`SLOTS_CEILING_X`), beyond which every band-legal line under-fills the
  grid into decoration~~ — struck: it measured emptiness in SLOTS, and a slot
  is a subdivision unit, so it called a twelve-beat line and a forty-eight-
  beat line the same thing and let one lyric line be set across two dozen
  bars.
  THE MEASURE IS BY DERIVATION, NOT BY LEAF — beats per line ~~uniform over
  what the envelope realises~~ under the EQUAL-WEIGHT default over what the
  envelope realises (`beats_weights`, owner ruling 2026-10-21: P(k)
  proportional to ln((k+1)/k), the same mass for every doubling of beats
  per line), the (bars, subdivision) factorisation uniform
  over the ways to make it, the grouping exact-uniform over the resulting
  beat count's compositions. This module's own first smoke run (2026-08-18) convicted
  the leaf measure: compositions of n into {2,3} grow ~1.3247^n, so
  uniform-over-enumerated-cycles hands nearly every plan the largest beat
  count the envelope admits — a weight-by-grouping-count table nobody
  declared, and a bias of exactly the kind v2 exists to remove.
  THE TIME-SIGNATURE DENOMINATOR IS DRAWN, uniformly over the declarable
  note values and independently of the grouping (`_sample_unit`, owner
  ruling 2026-10-19). ~~not sampled wide, because it is not enforced; the
  planner notates its cycle conventionally (4 for simple groupings, 8 for
  compound)~~ — `fit.py`'s slot arithmetic still never reads the unit, but
  what the writer is shown does, and a convention written in as the only
  answer is a hidden restriction on it.
- LINES PER SECTION are sampled UNIFORMLY from the envelope, per function
  kind.
  V3 (2026-08-23) — AND THE ENVELOPE ITSELF IS DERIVED NOW. V2 replaced the
  planner's TABLES with generators and left its BOUNDS as literals: lines per
  section `(1, 16)`, sections `(2, 12)`, total lines `(4, 64)`, bars per line
  `(1, 4)`, body cells `(2, 6)`, anacrusis `(0.0, 0.5, 1.0)`. The owner named
  the first — *"1-16 is weird...should we change it to a variable?"* — under
  the standing rule that a hard number in the generator is a defect. All six
  are functions now:
    * TOKENS PER LINE is read off the floor's own calibration. Each stanza
      profile declares a measured token band AND the line count it was
      measured at (`Profile.n_lines`, declared the same day), so the 4-line
      section profile fixes 7.25-9.25 tokens per line and the 14-line sonnet
      profile fixes 7.71-9.00. They agree, which is the check that this is a
      property of English verse rather than of one profile.
    * THE LINE ENVELOPE IS WHAT THE FLOOR CAN ENFORCE. A draft outside every
      profile's MEASURED range has every length-sensitive finding downgraded
      to a note or skipped, so volunteering that length is volunteering a
      plan the graders cannot hold to anything. ~~Measured across 1-699
      tokens: 39.9% of lengths can produce a flag, 29.8% sit in a tolerance
      band where everything is downgraded, 30.3% reach no profile at all.~~
      `gradeable_line_counts()` is the set that survives, and ~~it is NOT
      contiguous — 6 to 11 lines falls between the section profile's reach
      and the sonnet's.~~ `line_count_gaps()` names that hole in every plan's
      own disclosure, because a gap nobody prints is a calibration request
      nobody makes.
      REPINNED 2026-09-05 (`MISSING.md` M-239): the two fixed-percentile
      band rows are superseded by the `lyric` LENGTH-CURVE profile (4-3,245
      tokens, thresholds that are curves in ln N), so re-measured across
      1-699 tokens **99.6% of lengths grade exactly (696 of 699), 0% sit in
      a tolerance band, 0.4% (3) reach no profile at all**, and
      `gradeable_line_counts()` is **1..447, contiguous, no hole** —
      `line_count_gaps()` returns `[]`. It is kept as the disclosure that
      would name a hole the day a profile is retired or narrowed.
    * THE TOTAL IS DRAWN FIRST and then bounds everything conditioned on it:
      the pattern's cell count (a song of T lines carries at most T sung
      sections) and the per-kind line counts, which are drawn EXACT-UNIFORM
      over the assignments summing to it (`_partition_uniform`, the
      counted-completions move `_composition_uniform` and `_rgs_uniform`
      already use). Drawing each kind independently was measured at 6 plans
      per 200 seeds and, worse, biased the survivors.
    * ANACRUSIS is derived from the grid the section actually drew — k/sub
      beats for k in 0..sub — instead of the sub=2 case written out as a
      tuple. A section at subdivision 4 can now land on the quarter-beat
      pickups its own grid resolves.
  AND A SECTION WITH NO WORDS IS NOT A SECTION WITH NO CONSTRAINTS. V2's own
  sentence here read "instrumental functions carry bars with no lines", and
  the owner refused it: *"instrumental is not free of lines."* A wordless
  section draws a PHRASE count and its bars follow from it exactly as a sung
  section's follow from its line count — see `WORDLESS_FUNCTIONS`. What the
  label removes is the LYRIC half and nothing else, because a section
  carrying no constraint mass is a free token an optimiser can append to
  satisfy any structural rule.
  Schemes come from `schemes.rgs` exactly as before up to
  `EXACT_ENUM_MAX` lines (full enumeration, pool size disclosed); above it,
  an EXACT-UNIFORM set-partition sampler (the Bell-triangle completion
  counts drive each digit, so every partition is equally likely without
  enumerating the pool) with the Bell-number pool size disclosed. So large
  stanzas are not banned by arithmetic — only the enumeration was ever
  bounded, and the sampler removes that bound.
- PATTERNS are generated from the section-function vocabulary's own
  recurrence contracts (`grid.SECTION_FUNCTIONS`), not written as strings:
  once-functions appear once, returning-verbatim functions become return
  classes, new-words functions get fresh groups per instance, and
  instrumental functions carry bars with no lines. The roster below names
  which functions the GENERATOR reaches and why the rest wait; every one of
  the rest is hand-declarable today.
- THE CORPUS SAMPLES NOTHING. Measured distributions as a sampler would
  give the unprecedented shape probability ~zero — a ban wearing statistics
  (the owner's "move 37"). The corpus's role stays what it is on the
  grading side: conventions are DISCLOSED (the shape layer's notes), never
  enforced, and never weighted into the dice. A regression pins that this
  module imports no corpus reader.
  ONE WRITTEN EXCEPTION (owner's ruling, 2026-11-23, made knowing the cost):
  the word a rhyme tie inside a line is named at is picked as often as real
  sung lines have a word there (`fit_type`, through `word_place_lines`, which
  reads `data/word_places_en.tsv` by `quality/word_places.read`). So word 15
  comes up about 1 time in 9,000 and word 22 about 1 time in a million. The
  regression allows `word_places` as this module's one corpus reader and
  holds it to that one function; nothing else here may follow the corpus.

EVERY FREE CHOICE IS SEEDED AND DISCLOSED. Doctrine 66: a tie broken by
nothing is a tie broken by the hash seed, and it does not reproduce. The
request therefore REQUIRES a seed, one `random.Random(seed)` drives every
pick, and the emitted plan echoes each choice beside the set (or the SIZE of
the set) it was chosen from.

REFUSALS, NOT DEFAULTS (doctrine 20). An unknown form is refused by name. A
length outside the envelope is refused naming the envelope. `ghazal` is
refused BY NAME for the stated mechanical reason (the radif licence has no
CLI flag).

Run:  python3 lyric_harness.py plan --seed=N [--form=NAME]
                                    [--lines=N] [--fill=DRAFT] [--out=PATH]
Test: python3 quality/test_plan.py
"""

from bisect import bisect_right
from heapq import heappop, heappush
from collections import Counter
from copy import deepcopy
import os
import json
import shlex
import math
import random
import re
from fractions import Fraction
import contextvars
import inspect
import itertools
from functools import lru_cache
from itertools import accumulate

from quality import schemes as SC
from quality import relations as _RL
from quality import floor as _FL
from quality import slots as _SL
from quality import word_places as _WP
#: THE MOST BEATS THE PLANNER GIVES A LINE, as the character count it was
#: derived from. Until 2026-11-12 this was `propose.MAX_LINE_CHARS`, the one
#: line limit the harness keeps, imported here. Issue #851 raised that limit
#: from 200 to 512 so the program reads and writes the long lines the corpus
#: holds. The planner did NOT follow, on purpose. Its beat ceiling is not a
#: limit on any line: it is the top of the range it DRAWS a line's beats
#: from, and widening that range changes the shape of new songs, which the
#: issue did not ask for. Measured over seeds 1-200 at 16 lines, a ceiling of
#: 512 redrew the meters (seed 4's 2-beat line became 169 beats, seed 11's
#: 421) and gave one plan in twelve a line of over 200 beats -- more
#: syllables than ordinary words fit in 512 characters. At 200 beats the
#: planner already reaches every line real text can make inside the new
#: limit (ordinary English runs about three characters a syllable). So the
#: number is kept here under its own name; `quality/test_plan.py` holds it
#: at or under the line limit, so no planned line is one the writer would be
#: refused. A line longer than a plan's slots is a finding for the grader,
#: as it always was, never a refusal. To let the planner follow the limit,
#: set this to `propose.MAX_LINE_CHARS`: one line.
PLANNED_LINE_CHARS = 200
from quality import narrative as _NV

__all__ = ["PLAN_FORMS", "ENVELOPE", "EXACT_ENUM_MAX",
           "word_place_lines", "longest_line_words",
           "line_count_gaps", "song_line_counts",
           "GENERATOR_ROSTER", "ZERO_LINE_FUNCTIONS", "PlanRefused",
           "SeedRefused", "JointRefused", "ToolUnanswered", "REDRAW_BOUND",
           "make_plan", "fill_plan", "writer_brief", "grading_command",
           "render_song", "section_header", "timing_head",
           "meter_dims", "meter_space_size", "bell",
           "meter_factorisations", "beats_values", "beats_weights",
           "SWEEP_MEASURES", "SWEEP_SETS", "SWEEP_ORDERS",
           "SWEEP_OPS", "parse_sweep_want", "sweep_holds",
           "sweep",
           "BEATS_PER_SYLLABLE_MAX",
           "JOINT_CODES", "LAST_WORD", "placement_word",
           "bound_placements", "bound_token_share", "end_rhyme_groups",
           "line_syllable_ceiling", "line_pulses_and_heads", "joint_findings",
           "class_rule", "PROMOTED_FINAL_WORDS"]


class PlanRefused(ValueError):
    """A request the planner will not guess around. Message is the verdict."""


class SeedRefused(PlanRefused):
    """A refusal about what ONE seed drew, not about the request: another
    seed under the same declaration may plan (P3 F3, #519 6349551161; 3PO
    6349586976). Raised where the message is about the seed's own draw:
    500 draws finding no plan inside the envelope, the group bound finding
    no scheme, a declared relation that cannot bind this plan's placement, a
    declared narrative line-up illegal for the drawn shape, the joint gate
    (`JointRefused`, a subclass), and an exhausted redraw bound. Every other
    planner refusal reads only the declaration and stays `PlanRefused`.
    A subclass, so every `except PlanRefused` still catches it; the sweep
    reads the class to say which kind of refusal a seed met."""


class ToolUnanswered(PlanRefused):
    """A refusal because a tool the planner reads gave no answer (the
    catalog's `node` child, `catalog_order.CountDrawUnread`), not because of
    what a seed drew or what the request asked: nothing was decided about
    either (review of #1126, C). The server names the next call from the
    scope: the same plan call, or for a sweep the next window, whose seeds
    count toward no bound.
    A subclass, so every `except PlanRefused` still catches it; the sweep and
    the plan verb read the class to record the refusal's scope as "repeat"."""


class JointRefused(SeedRefused):
    """The JOINT GATE's refusal of one candidate (`joint_findings`): every
    layer passed on its own and their conjunction did not. `codes` are the
    `JOINT_CODES` it found. A subclass, so every caller that catches
    `PlanRefused` (or `SeedRefused`) still does; `make_plan` alone tells it
    apart, because it is the one seed refusal it REDRAWS past (2026-10-22,
    option (b)); the other seed refusals are not retried. `findings` are its per-line reasons, one
    `{code, line, detail}` each, so a redraw can disclose WHY a candidate
    was refused and not only its code (Jony 6347921225). Both default to
    empty so the exception still pickles across a sweep's worker pool."""

    def __init__(self, message, codes=(), findings=()):
        super().__init__(message)
        self.codes = tuple(codes)
        self.findings = tuple(findings)


#: THE REDRAW BOUND (option (b), 2026-10-22). How many candidate draws a
#: default plan may make past the joint gate before it refuses. The same 64
#: the wants path has always used, so one bound covers both; at the measured
#: refusal rate (572 of 20,000 draws) exhausting it is about 0.0286^64 — a
#: model estimate for a DEFAULT request assuming independent draws, not a
#: guarantee for an arbitrary one — and
#: an exhaustion is still reported as one, never as an unbuildable request.
REDRAW_BOUND = 64


#: The declared forms. ONE for now, plus a named refusal — `ghazal` is listed
#: so the refusal can say "declared but blocked" instead of "unknown", which
#: are different answers (doctrine 28).
PLAN_FORMS = ("open", "verse-chorus")

#: THE FORM A REQUEST GETS WHEN IT NAMES NONE (owner-approved plan, D7,
#: 2026-10-27): `open` requires no section function and no return. A
#: verse-chorus shape, and the chorus coming back, are planned only when the
#: request asks for `verse-chorus`.
DEFAULT_FORM = "open"
BLOCKED_FORMS = {
    "ghazal": ("a ghazal's radif is a LICENSED repeat "
               "(ReviseDeclaration.repeat_licence='refrain'), and no CLI "
               "flag declares that licence — measured 2026-08-17 on a real "
               "ghazal: 15 SCHEME_VIOLATIONs at the default and 0 at "
               "'refrain', the finding unmoved in both. A plan the CLI "
               "cannot grade honestly is refused, and the fix is the flag, "
               "not a workaround."),
}

#: WHAT A NAMED FORM REQUIRES — and the half of it this repo REFUSES to
#: enforce, which is the more important half (2026-08-23).
#:
#: THE DEFECT THIS CLOSES. `make_plan(seed, form=...)` validated `form`
#: against `PLAN_FORMS` and then never passed it to `_sample_pattern`, so
#: every plan printed `form=verse-chorus` and the form constrained NOTHING.
#: Measured over six seeds before the fix: seeds 42, 777 and 2024 produced no
#: verse at all, seed 1 produced none either, seed 100 put the only verse
#: last, and exactly one of the six had a verse before a chorus. A coordinate
#: printed on every run and read by no one is this repo's oldest defect and
#: it was sitting in the one verb between a writer and a shape.
#:
#: WHY IT COULD NOT LIVE IN `grid.SECTION_FUNCTIONS`. That table's own
#: comment on `verse` says it: "the layer only ever denies". Per-function
#: rows state what a section may not do — `requires`, `adjacent_after`,
#: `boundary` — and "a verse-chorus song CONTAINS a verse" is a positive
#: claim about the WHOLE, which no denial about a part can express. So this
#: is a new layer, not a row somebody forgot.
#:
#: MEASURED ON `corpus/song/` BEFORE BEING WRITTEN, because the alternative
#: was inventing it, and inventing a rule about a tradition is the exact
#: mistake this repo made about Welsh vowel length on 2026-08-22 and undid a
#: day later. Over the 1,421 staged files, 178 song items carry a [CHORUS]
#: marker:
#:
#:   MEMBERSHIP   178 of 178 items with a chorus ALSO carry a verse. Nothing
#:                in the corpus is a chorus-without-verse. That is why
#:                `FORM_REQUIRES` is categorical and enforced below.
#:   ORDER        137 of 178 = 77.0% put a verse BEFORE the first chorus.
#:                41 items open on the chorus. So "a verse precedes its
#:                chorus" is a TENDENCY, not a rule, and it is NOT enforced —
#:                see `FORM_TENDENCIES`.
#:
#: CAVEAT ON THE SOURCE, stated because 77% is a number and numbers travel
#: further than their provenance. This corpus is pre-1931 by the provenance
#: gate (doctrine 85) and is anthology verse, not 20th-century popular song:
#: 74,319 [VERSE] markers against 269 [CHORUS]. It is the best evidence this
#: repo HAS about the form and it is not evidence about modern pop. A caller
#: with a sourced modern set should re-measure; what would lift it is the
#: same corpus that lifts `eng-verse` in `quality/frequency.py`.
FORM_REQUIRES = {
    "verse-chorus": ("chorus", "verse"),
}

#: RECURRENCE (`MISSING.md` M-190, ruled 2026-09-01 under the owner's
#: delegation): a function the form requires to come BACK. A chorus drawn
#: once is a section with a chorus's name — `grid.py`'s own sentence, *"a
#: hook is defined by RETURN; one occurrence is a phrase"* — and a plan that
#: drew one could declare no hook slot, so the two hook flags were never
#: askable and a song with no chorus finished at exit 0 (6 of 16 banked
#: songs; three blind judges cut `wheat_mane` for exactly this shape).
#: MEASURED 2026-09-01 over `corpus/song/`: 43 of 792 chorus-bearing blocks
#: print a [CHORUS] marker twice — and that number is the PRINTING
#: convention, not the form: songsters and hymnals print the chorus once
#: and sing it after every verse (A-1 records both placements), so a marker
#: count is not evidence against recurrence and was not used as one.
#: Enforced the way FORM_REQUIRES is: by REJECTION inside the pattern draw,
#: so the draw stays uniform over the admissible set. Seeds whose first
#: admissible pattern already recurred are byte-identical; 28 of 40 seeds
#: (M-190's measurement) draw a different pattern now.
FORM_RECURS = {
    "verse-chorus": ("chorus",),
}


def form_asks_return(form):
    """-> does `form` REQUIRE a section to come back, with a hook line in it?
    Only a form `FORM_RECURS` names a returner for (owner-approved plan, D7,
    2026-10-27: no required chorus return and no hook check unless the
    request asks for one). Under `open` no section has to recur and no line
    is declared the hook. What a section does WHEN it recurs is its own
    row's, not the form's (owner's ruling, 2026-11-15): a function whose row
    returns verbatim comes back word for word in every form."""
    return bool(FORM_RECURS.get(form))


def form_min_sections(form):
    """-> the fewest SUNG sections a plan of `form` can carry: every
    function `FORM_REQUIRES` names once, and every returner `FORM_RECURS`
    names at least twice. DERIVED from the two tables, never typed
    (2026-09-01, `MISSING.md` M-193): the length envelope reads it so the
    planner never volunteers a total its own form cannot fill — a
    six-line verse-chorus song has one stanza-sized cell and needs three.
    """
    need = {}
    for fn in FORM_REQUIRES.get(form, ()):
        need[fn] = max(need.get(fn, 0), 1)
    for fn in FORM_RECURS.get(form, ()):
        need[fn] = max(need.get(fn, 0), 2)
    return sum(need.values())


def fillable_line_counts(form=DEFAULT_FORM):
    """-> `song_line_counts()` restricted to the totals that can hold
    `form_min_sections(form)` sung sections and one rhyme group, so a total
    the pattern draw would reject on every attempt is never drawn and the
    disclosed envelope is a range the planner can actually fill.

    NO STANZA SIZE (owner's ruling, 2026-12-07: "Remove the assumption").
    ~~The bound was `total // stanza_line_floor()` sections, a four-line
    stanza read off a profile measured on one writer's poems.~~ A sung
    section carries at least one line, and every plan carries one group of
    two lines inside one section (the `any(ks[f] >= 2)` acceptance in
    `_make_plan_candidate`), so the form's sections need `need + 1` lines
    when there are any, and a plan needs two lines in any case."""
    need = form_min_sections(form)
    return frozenset(t for t in song_line_counts()
                     if t >= max(2, need + 1))

#: MEASURED, DECLARED, AND DELIBERATELY NOT ENFORCED (doctrine 16/22: an
#: uncalibrated cut is a rate before it is a rule). Each row is a rate over
#: `corpus/song/`, and each is here so that the NEXT person to reach for it
#: finds the measurement instead of an intuition.
#:
#: Enforcing the 77% would make the planner refuse a shape 23% of this
#: repo's own chorus-bearing corpus takes, and the sampler is uniform over
#: the admissible set by design — rate-matching is a different instrument
#: with its own argument to make, not a tweak to this one.
FORM_TENDENCIES = {
    "verse-chorus": (
        ("a verse precedes the first chorus", 137, 178,
         "41 of the 178 open on the chorus. NOT enforced: a planner that "
         "refused those would be refusing a quarter of the corpus it was "
         "measured on."),
    ),
}

#: ~~SLOTS_CEILING_X = 4 — the one declared multiplier in this module. The
#: slots ceiling is the density band's ceiling times this: at 4x, a line at
#: the band's own maximum fills a quarter of its grid, which is where a grid
#: stops discriminating and starts decorating.~~
#: **STRUCK AND DERIVED 2026-08-23 BY OWNER RULING ("now do B"), `MISSING.md`
#: M-81(B).** It was the last hard number in the generator, argued and never
#: measured, and it could not be measured: doctrine 4 makes a bar grid a
#: DECLARED coordinate, `quality/recover.py` REFUSES to infer one from text,
#: and audio is out of this project's vocabulary — so there is no population
#: of grids to take a fill fraction over. Its own sentence is also the reason
#: it had to go: *"a line at the band's own maximum fills a quarter of its
#: grid"* measures emptiness in SLOTS, and a slot is a subdivision unit, not
#: a unit of time. Forty-eight slots is twelve beats at subdivision 4 and
#: FORTY-EIGHT BEATS at subdivision 1, and this multiplier called those the
#: same line.
#:
#: THE ENVELOPE IS STATED IN BEATS NOW. ~~AND BOTH OF ITS ENDS ARE THE SAME
#: CALIBRATED BAND READ IN DIFFERENT UNITS: CEILING — a line runs at most
#: `DENSITY` ceiling BEATS; FLOOR — a line holds at least `DENSITY` floor
#: SLOTS.~~ STRUCK 2026-09-28 by owner ruling: the `DENSITY` band `[5, 12]`
#: syllables per line was a survey of what is common in the corpus, not a
#: rule about what a line can be — a one-syllable line and a line of well
#: over a hundred syllables are both real — and it is removed from the
#: planner with no replacement.
#:   * CEILING — a line runs at most `PLANNED_LINE_CHARS` BEATS: a line of
#:     that many characters (200, the line limit the harness kept until
#:     2026-11-12; see the constant), a syllable at least one character, and
#:     a sung line at least one syllable per beat.
#:   * FLOOR — none beyond the composition grammar's two beats. A line must
#:     hold at least one syllable, and every drawn line does.
#: The step from syllables to beats is DECLARED and is
#: `BEATS_PER_SYLLABLE_MAX` below — the one free choice left in this
#: envelope, named so it can be overruled in one line rather than found in an
#: expression.

#: THE SLOWEST LINE THE PLANNER VOLUNTEERS, in beats per syllable. 1 is the
#: IDENTITY — the point where the grid's own beat is the syllable rate — and
#: it is chosen for the reason exact equality is chosen over a threshold
#: elsewhere in this repo: it is the only value in the range that is not a
#: guess. Above 1 the planner would be volunteering held notes, which is a
#: melodic decision it has no basis to make and a writer makes for
#: themselves; a draft that holds a note is not refused by anything here.
#: A CAPACITY, NOT A REQUIREMENT (the `SPARSE` reading M-79 got wrong): the
#: ceiling is computed against the MOST syllables a line may carry, so a
#: writer who fills a long line with a few syllables gets a slow line and no
#: finding.
BEATS_PER_SYLLABLE_MAX = 1

#: Exact scheme enumeration up to this many lines (Bell(10) = 115,975 —
#: instant); beyond it the exact-uniform sampler serves, with the Bell
#: number disclosed as the pool size. A computational honesty bound on
#: ENUMERATION, not a bound on what is reachable.
EXACT_ENUM_MAX = 10

#: HOW MANY TOKENS A LINE CARRIES — DERIVED, not chosen (2026-08-23).
#:
def line_count_gaps(ok):
    """-> [(lo, hi)] runs of line counts INSIDE a set's span that the set
    leaves out. Disclosed, never silently skipped.

    TAKES THE SET SINCE 2026-08-24 (`MISSING.md` M-106). ~~defaulting to the
    union~~ — REQUIRED since 2026-12-07: the default was
    `gradeable_line_counts()`, the line counts the floor could grade at a
    words-per-line band read off one writer's poems, and that function is
    gone with the band (owner's ruling, "Remove the assumption").
    """
    gaps, run = [], None
    for n in range(min(ok), max(ok) + 1):
        if n in ok:
            if run:
                gaps.append(run)
                run = None
        else:
            run = (run[0], n) if run else (n, n)
    if run:
        gaps.append(run)
    return gaps


#: THE MOST LINES A NEW SONG IS PLANNED WITH: AN OWNER'S CAP, NOT A
#: DERIVATION (John, 2026-11-19, #902: "make the cap 150 lines"; the same
#: day, for writing only). It replaces, for this one number, the standing
#: rule that no line count is hard-coded: the floor's own ceiling was 463
#: lines, and songs that long had plans too big for a client to receive (a
#: 444-line plan of 167,847 characters was never delivered) and grades too
#: big for the server (1,874 MB for one 444-line grade on a 2 GB host).
#: `song_line_counts()` applies it, and through it ENVELOPE: total lines,
#: the section ceiling (cap // stanza) and lines per section. The
#: connector's MAX_WRITE_LINES mirrors it. Reading is not capped: the
#: connector's MAX_LINES stays 463, and `gradeable_line_counts()` is
#: unchanged, so a pasted, checked, recovered or graded text may still hold
#: 463 lines.
SONG_LINE_CAP = 150


@lru_cache(maxsize=None)
def song_line_counts():
    """-> frozenset of line counts a new song may be planned with,
    1..SONG_LINE_CAP (REPINNED 2026-11-22; the last paragraph says why).
    ~~-> frozenset of line counts THE LYRIC-SHEET PROFILE CAN GRADE WITH
    TEETH.~~ (~~THE SONG PROFILE~~ — repinned 2026-09-05, `MISSING.md` M-239:
    the sheet row is `lyric` since 2026-09-04; `song` and `short` are
    superseded and applied nowhere. The function name is unchanged because
    it names the OBJECT this planner emits, a song, not the profile row.)

    THE HOLE IN `gradeable_line_counts()` IS AN ARTEFACT OF UNIONING THREE
    KINDS OF TEXT, AND THIS IS THE REPAIR (2026-08-24, `MISSING.md` M-106,
    the owner's standing rule *"we do not want hard numbers anywhere ... we're
    not supposed to have hard coded numbers for the line count or section
    count or the total length of the song"*).

    `gradeable_line_counts()` answers *"what line counts can ANY floor profile
    grade"* over `section` (a 4-line quatrain), `sonnet` (14 lines) and
    ~~`song`~~ the lyric-sheet row (a lyric sheet). MEASURED, the three reach
    **4–5**, **12–17** and ~~**17–55**~~ ~~**22–55**~~ lines — so the union is
    ~~`{4, 5} | {12..55}`~~ ~~`{4, 5} | {12..17} | {22..55}`~~ and the famous
    **6–11 hole is the space between a quatrain and a sonnet**, which is not
    a fact about songs at all. A SONG planner drawing its length from that
    union was drawing from a set that contains "lengths a QUATRAIN can be"
    and "lengths a SONNET can be", and the hole it then had to reject around
    was one it created by asking the wrong question.
    REPINNED 2026-09-05 (`MISSING.md` M-239): the sheet row is `lyric`, not
    `song` — `song` (200-400 tokens) and `short` (50-150) were superseded on
    2026-09-04 and are never applied — the three LIVE reaches are **4–5**,
    **12–17** and **1–447**, and the union is **`1..447`, no hole**.

    REPINNED 2026-08-26 BY M-131's RE-ADOPTION (`MISSING.md` M-133): the song
    profile's band `lo` went 150 -> 200 tokens and this function READS that
    band, so the reach followed. **THE UNION GAINED A SECOND HOLE, 18–21**,
    once the song floor rose past the sonnet ceiling — the identical species
    as 6–11 at the next seam out, which is this docstring's own argument
    confirmed rather than dented: the holes are facts about which KINDS of
    text were unioned, and a moved band adds one without touching the case.

    THE SONG PROFILE ALONE IS CONTIGUOUS — ~~**17..55, 39 values**~~
    ~~**22..55, 34 values, still no hole**~~ — and it is the profile that
    grades the object this planner emits. **REPINNED 2026-09-01 (`MISSING.md`
    M-193): a SECOND lyric-sheet profile, `short` (50-150 tokens), joined
    the floor, and ~~this function unions every `n_lines == 0` profile by
    construction — so the set is now `{6..20} | {22..55}`, 49 values, with
    ONE hole at 21 (150 tokens at the band's lowest tokens-per-line is 20
    lines; 200 tokens at its highest is 22). The hole is the seam between
    two calibrated bands, the same species as the 6-11 and 18-21 holes this
    docstring already diagnoses.~~ What the PLANNER volunteers is narrower
    than this set: `fillable_line_counts()` intersects it with the totals
    the form's minimum section count can fill (12 and up for verse-chorus),
    and `ENVELOPE["total_lines"]` reads that.**
    REPINNED 2026-09-05 (`MISSING.md` M-239): this function unions every
    LIVE `n_lines == 0` profile — the loop below skips `superseded_by` — and
    since 2026-09-04 there is exactly ONE such row, `lyric`, so the set is
    `1..447`, 447 values, with NO hole; the seam at 21 was the boundary
    between two fixed-percentile bands that no longer grade anything. The
    profile is identified by `n_lines == 0`, which is its own declaration
    that a lyric sheet has no fixed line count, and not by its name: a name
    test would be a second statement of which profile means what (doctrine
    1). ~~`tokens_per_line_band()` one screen up already keys on the same
    field for the opposite reason.~~ (Removed 2026-12-07 with the two
    stanza profiles it read.)

    REPINNED 2026-09-04 (`MISSING.md` M-239, the owner's order *"we need
    something robust enough to work with the entire spectrum of tokens"*):
    the two band rows are SUPERSEDED by one lyric-sheet profile whose
    thresholds are functions of ln N over the whole corpus, 4-3,245 tokens,
    and this function reads only LIVE sheet profiles — so the set is
    **1..447, 447 values, NO HOLE** (4 tokens at the band's highest
    tokens-per-line is 1 line; 3,245 at its lowest is 447). Every seam this
    docstring diagnosed — 6-11, 18-21, 21 — is closed by the same move, and
    for the reason it gave: they were facts about which bands were unioned.
    At the 2026-09-04 adoption, the planner volunteered
    `fillable_line_counts()`, 12..447, with a uniform draw; the owner ruled
    that day that no musical ceiling
    is to be typed in ("55 was wrong, otherwise we wouldn't be here"), and
    that what makes a song 16 lines or 100 is a DECLARATION — a form, a
    sweep predicate, a `--lines` — never a number the planner carries.
    MEASURED over 40 seeds at adoption: median drawn total 201 lines (was
    ~35 under 12..55), min 18, max 418, 0 refused, 440-line plans in ~4 s.

    ~~OPERATIONAL UPDATE 2026-09-08: ... Ordinary `make_plan` draws from its
    intersection with the registry-derived execution budget (currently
    12..31)~~ — STRUCK 2026-09-28: the owner deleted the execution budget
    (the 31-line cap), so `make_plan` draws from this domain whole.

    WHAT THIS COSTS, SAID PLAINLY: ~~a song of fewer than 17 (then 22) lines
    is now outside the planner's envelope — the cost ROSE by five lines with
    the band (M-133), and it rose in the direction this paragraph already
    priced. That is not a narrowing of the harness — a writer hand-declares
    any length and the graders grade it — it is the planner declining to
    volunteer a length the song profile cannot hold to anything.
    `gradeable_line_counts()` is UNCHANGED and still answers its own
    (different) question for any caller that wants the union.~~
    REPINNED 2026-09-05 (`MISSING.md` M-239) — the strike above is flat, and
    both struck claims are false on this tree. (a) NOTHING is priced out at
    the short end for the floor's sake: every length **1..447** is gradeable
    and **12..447** fillable, and the fillable floor of 12 is the FORM's
    minimum (the verse-chorus form's smallest section count, read through
    `fillable_line_counts()`), not a length the floor cannot hold. The
    ceiling 447 is derived from the `lyric` row's `hi` of 3,245 tokens at the
    band's lowest tokens-per-line. (b) `gradeable_line_counts()` is NOT
    unchanged: it now skips superseded rows too, so it returns 1..447 and
    COINCIDES with this function's set rather than answering a different
    question — the union it computes is over `section`, `sonnet` and `lyric`,
    and `lyric` already contains the other two.

    REPINNED 2026-11-22 (owner's ruling: the floor's whole-sheet length
    profiles and their calibration come out). ~~Read off the `lyric` row's
    measured token band at the band's tokens-per-line, then held under the
    owner's cap.~~ The set is now **1..SONG_LINE_CAP** and reads no floor
    profile. It is the same set as before: since #902 the profile's reach
    (1..463) was wider than the cap, so the cap alone decided the set, and
    no seeded draw moves. The fillable floor of 12 is still the form's
    (`fillable_line_counts()`), never this set's.
    """
    return frozenset(range(1, SONG_LINE_CAP + 1))


#: The planner's envelope — what it volunteers by default. NOT the system's
#: bounds: a writer hand-declares anything and the graders grade it.
#:
#: EVERY ENTRY IS DERIVED OR ARGUED, AND NONE IS CHOSEN (2026-08-23, the
#: owner's standing rule: *"we do not want hard numbers anywhere ... meter
#: should be something like x/y and number of lines should be something like
#: N"*). What was here before: `lines_per_section (1, 16)`, `sections
#: (2, 12)`, `total_lines (4, 64)`, `bars_per_line (1, 4)`, `body_cells
#: (2, 6)` and `anacrusis (0.0, 0.5, 1.0)` — six literals with no derivation
#: between them, of which the owner named the first: *"1-16 is weird ...
#: should we change it to a variable?"*. It is a variable now, and so are the
#: other five.
def _envelope():
    # THE SONG'S OWN BAND, NOT THE UNION OF THREE TEXT KINDS (M-106). What
    # this planner emits is a lyric sheet, so the lengths it volunteers come
    # from the profile that grades one. `gradeable_line_counts()` still
    # answers its own question and is still exported; it is simply not the
    # question a SONG planner is asking.
    # AND ONLY THE TOTALS THE DEFAULT FORM CAN FILL (M-193, 2026-09-01):
    # the short-song profile took the gradeable set down to 6 lines, and a
    # six-line verse-chorus song has one stanza-sized cell where the form
    # needs three, so every draw of it was rejected by the pattern loop.
    # The set is intersected with the form's own minimum here, so the
    # envelope this file discloses is one the sampler can fill.
    # REPINNED 2026-09-05 (`MISSING.md` M-239): the `short` row named above
    # is superseded and read by nothing; the gradeable set is 1..447 now, so
    # the intersection bites HARDER (1..11 is unfillable, not just 6..11)
    # and the argument is unchanged — the floor of 12 is the FORM's, never
    # the floor's.
    ok = fillable_line_counts(PLAN_FORMS[0] if PLAN_FORMS else "verse-chorus")
    # ~~TWO ENDS, ONE CALIBRATED BAND, TWO UNITS (`MISSING.md` M-81(B))~~ —
    # the `DENSITY` band left the planner 2026-09-28 by owner ruling. The
    # ceiling is the most syllables the planner gives a line:
    # `PLANNED_LINE_CHARS` (200, the line limit the harness kept until
    # 2026-11-12, #851), one syllable at least one character.
    beats_hi = max(2, int(PLANNED_LINE_CHARS * BEATS_PER_SYLLABLE_MAX))
    return {
        # BEATS PER LINE = bars_per_line x beats_per_bar, and it is the
        # quantity a listener hears as the length of the line. Ceiling
        # DERIVED: a line carries at most `PLANNED_LINE_CHARS` syllables and at
        # least `BEATS_PER_SYLLABLE_MAX` beat each, so it runs at most that
        # many beats. Floor: the composition grammar's own — no cycle has
        # fewer than 2 beats, and a line is at least one bar.
        "beats_per_line": (2, beats_hi),
        # SLOTS PER LINE = beats_per_line x subdivision, so the ceiling
        # FOLLOWS from the beats ceiling and the finest grid this vocabulary
        # models rather than being declared beside it. Floor: one slot, since
        # a line carries at least one syllable and a syllable occupies one
        # slot (`fit.SLOTS_EXCEEDED`); every drawn meter clears it.
        # KEPT AS AN ENTRY because the disclosure reads it — it is the widest
        # span any subdivision admits, not a bound the sampler draws against
        # (see `_sample_meter`, which draws in beats).
        "slots_per_line": (1, beats_hi * max(ENVELOPE_SUBDIVISIONS)),
        # LINES PER SECTION: bounded ONLY by what the whole song may carry.
        # There is no separate per-section calibration to derive a tighter
        # bound from — the floor grades a DRAFT, not a section — so inventing
        # one would be the literal this replaced wearing a derivation. 1 is a
        # real section (a tag, a one-line vamp).
        "lines_per_section": (1, max(ok)),
        # SECTIONS: ~~a sung section carries at least one line, so a song of
        # at most `max(ok)` lines carries at most that many sung sections.~~
        # **REPINNED 2026-08-24 (M-106): that is a SOUND bound and it was
        # being used as a UNIFORM DRAW, which is M-81(A)'s error one layer
        # over.** The ceiling is now what the song can afford at the
        # calibrated stanza size — `max(ok) // stanza_line_floor()` — so a
        # section count is bounded by what makes a section a stanza rather
        # than by what makes it non-empty. 1 is still a real song.
        # **REPINNED 2026-12-07 (owner's ruling, "Remove the assumption"):
        # that stanza size was four lines read off one writer's poems, and
        # nothing replaces it.** A sung section carries at least one line,
        # so a song of at most `max(ok)` lines carries at most that many.
        "sections": (1, max(ok)),
        # TOTAL LINES: the span of the ~~song~~ lyric-sheet profile's own set
        # (`lyric` since 2026-09-04, M-239; `song` when this was written).
        # The set itself is what the sampler rejects against; it is
        # CONTIGUOUS now, and the 6-11 hole it used to carry belonged to the
        # gap between a quatrain and a sonnet rather than to songs (M-106).
        # REPINNED 2026-09-05 (M-239): the span is (12, 447).
        "total_lines": (min(ok), max(ok)),
        # subdivisions the fit layer's grid models (eighth/sixteenth pulse
        # against the beat) — a data-type set, not taste.
        "subdivisions": (1, 2, 4),
        # BARS PER LINE: bounded by the BEATS envelope it feeds. The
        # composition grammar admits no bar under 2 beats, so a line of
        # `bars` bars runs at least `2 * bars` beats and a bars count past
        # `beats_hi // 2` cannot produce a legal line at any meter.
        # ~~`hi // 2` on the SLOTS envelope~~, which read 24 and let one lyric
        # line be set across two dozen bars — the ceiling was a bound on the
        # wrong unit, and M-81(A) measured the median plan spending eight
        # bars on a line because of it.
        "bars_per_line": (1, max(1, beats_hi // 2)),
        # ANACRUSIS is derived PER DRAW from the subdivision, because the
        # pickup has to land on the grid the section actually declared:
        # `_anacrusis_choices(sub)`. The entry here is the widest set any
        # subdivision admits, for the disclosure's denominator.
        "anacrusis": _anacrusis_choices(max(ENVELOPE_SUBDIVISIONS)),
        # BODY CELLS: at least one, and no more than the section ceiling —
        # every cell contributes at least one section, so a draw past that
        # can only be rejected. The pattern's own length check is what
        # actually binds (see `_sample_pattern`).
        "body_cells": (1, max(ok)),
    }


#: Named so `_envelope` can read it before ENVELOPE exists — the subdivision
#: set is the one entry with no dependency on the others.
ENVELOPE_SUBDIVISIONS = (1, 2, 4)


def _anacrusis_choices(sub):
    """-> the pickups a grid of `sub` subdivisions per beat can LAND ON.

    DERIVED from the grid's own resolution: a pickup of k/sub beats for k in
    0..sub, i.e. every grid position from no pickup up to a full beat. The
    literal `(0.0, 0.5, 1.0)` this replaces was the sub=2 case written out,
    which silently denied a sub=4 section the quarter-beat pickups its own
    grid resolves — a table standing in for the arithmetic that produces it.
    """
    return tuple(k / sub for k in range(sub + 1))


ENVELOPE = _envelope()

# ---------------------------------------------------------------- meters

@lru_cache(maxsize=None)
def _compositions_23(n):
    """All ordered compositions of n into parts of {2, 3} — the attested
    additive-meter vocabulary (aksak 2+2+3, Balkan 3+2+2, compound 3+3...).
    n < 2 has none, which is what keeps beats >= 2 without naming a cap.
    The ENUMERATED ground truth: sampling goes through the counter and
    `_composition_uniform` instead, and the tests hold those to this list
    at small n — enumerate-to-verify, count-to-sample."""
    if n < 2:
        return ()
    out = []
    if n == 2:
        out.append((2,))
    if n == 3:
        out.append((3,))
    for first in (2, 3):
        for rest in _compositions_23(n - first):
            out.append((first,) + rest)
    return tuple(out)


def _sample_unit(rng):
    """The time signature's DENOMINATOR, drawn uniformly over
    `melody.NOTE_DENOMINATORS` and independently of the beats and the grouping.

    ~~`_unit_for(groups)`: 8 if any group is 3, else 4~~ — struck 2026-10-19
    by owner ruling (John, relayed on #519 6257697449): *"the planner should
    be allowed to pick 3/4, 5/4, 7/4, cut time and other bottom numbers on its
    own, instead of following the 'any 3 means /8' rule."* The rule was a
    common-practice habit written in as the only answer, so 3/4, 6/4, x/2 and
    x/16 were unreachable for the sampler and every writer was shown the same
    notation for the same grouping. Its docstring called it NOTATION ONLY,
    which held for the slot arithmetic but not for what the writer is told:
    `Cycle.note_value` reads the unit, so fit's note values and grid values
    move with it.

    THE SUPPORT IS THE DECLARABLE SET, not a guess: the power-of-two note
    values through 64 that `melody.validate_melody` accepts, so every sampled
    meter can be declared back by hand. `meter.Cycle` also represents
    non-power-of-two denominators (`Cycle.irrational`); `melody` refuses
    them, so they are not drawn.

    DRAWN ENTROPY-LAST (the narrative line-up's placement): a draw spent on
    the shared stream any earlier would re-deal every later pick of every
    seed, so it is the last draw `_make_plan_candidate` makes and every other
    coordinate of a seeded plan is what it was before this draw existed."""
    from quality.melody import NOTE_DENOMINATORS
    return NOTE_DENOMINATORS[rng.randrange(len(NOTE_DENOMINATORS))]


@lru_cache(maxsize=None)
def _n_compositions_23(n):
    """len(_compositions_23(n)) without building it — the Padovan
    recurrence (first part 2 leaves n-2, first part 3 leaves n-3). The
    counter, not the list, is what sampling needs: at the envelope's top
    beat count the list runs to ~10^5 tuples per beat count."""
    if n < 0:
        return 0
    if n == 0:
        return 1
    return _n_compositions_23(n - 2) + _n_compositions_23(n - 3)


def _composition_uniform(n, rng):
    """One EXACT-uniform composition of n into {2, 3} — each next part
    drawn with probability proportional to the completions it leaves, the
    same counted-completions move as `_rgs_uniform`. Uniform over the
    compositions OF THIS n; the measure across beat counts is the
    derivation's, decided in make_plan."""
    out = []
    while n:
        w2 = _n_compositions_23(n - 2) if n >= 2 else 0
        w3 = _n_compositions_23(n - 3) if n >= 3 else 0
        part = 2 if rng.randrange(w2 + w3) < w2 else 3
        out.append(part)
        n -= part
    return tuple(out)


@lru_cache(maxsize=4096)
def _partition_fits(counts, total):
    """-> can `sum(c_i * k_i) == total` with every `k_i >= 1`? The yes/no
    half of `_partition_count`, by reachable sums, so it stays cheap on a
    long song with many kinds."""
    if total < 0:
        return False
    full = (1 << (total + 1)) - 1
    reach = 1                       # bit x set: x lines are reachable
    for c in counts:
        step, nxt = reach << c, 0
        while step:
            nxt |= step
            step = (step << c) & full
        reach = nxt & full
        if not reach:
            return False
    return bool(reach >> total & 1)


@lru_cache(maxsize=None)
def _partition_count(counts, total):
    """How many line-count assignments realise `total` exactly.

    `counts` is the per-kind instance count as a tuple, in the order the
    draw will walk; a kind appearing c times contributes c x k lines. Counts
    the solutions of `sum(c_i * k_i) == total, k_i >= 1` — the completions,
    not the leaves, which is what makes an exact-uniform draw possible
    without enumerating the space (`_composition_uniform` and `_rgs_uniform`
    use the identical move, and `_n_compositions_23` is the same recurrence
    one dimension down).
    """
    if not counts:
        return 1 if total == 0 else 0
    c, rest = counts[0], counts[1:]
    later = sum(rest)
    n = 0
    k = 1
    while c * k <= total - later:
        n += _partition_count(rest, total - c * k)
        k += 1
    return n


def _partition_uniform(counts, total, rng):
    """One EXACT-UNIFORM assignment of line counts, or None when the shape
    admits none.

    Each next count is drawn with probability proportional to the
    COMPLETIONS it leaves, so every admissible assignment is equally likely.
    The sequential alternative — draw each kind uniform over what remains —
    is NOT uniform and was measured so: it forced later kinds to the floor
    and left 52% of all sections carrying exactly one line.
    """
    total_ways = _partition_count(counts, total)
    if not total_ways:
        return None
    out, rem = [], total
    for i, c in enumerate(counts):
        rest = counts[i + 1:]
        later = sum(rest)
        pick = rng.randrange(_partition_count(counts[i:], rem))
        k = 1
        while True:
            w = _partition_count(rest, rem - c * k)
            if pick < w:
                break
            pick -= w
            k += 1
        out.append(k)
        rem -= c * k
    return out


def meter_dims():
    """-> {(bars_per_line, subdivision): (beats_lo, beats_hi)} — every
    dimension pair whose derived BEATS-PER-BAR range is non-empty under the
    envelope. Pure arithmetic on the envelope; the beat count needs no cap of
    its own — the beats-per-line ceiling implies one.

    Both ends come from the envelope, in the two units M-81(B) separated:
    the floor is the CAPACITY end (this pair must hold at least
    `slots_per_line`'s floor, one syllable, and a syllable occupies one slot)
    and the ceiling is the TIME end (the whole line runs at most the
    beats-per-line ceiling, so one bar of it runs at most that over the bar
    count). ~~BOTH ENDS COME FROM THE DENSITY BAND~~ — struck 2026-09-28 with
    the band itself.
    ~~`b_hi = slots_hi // (sub * bars)`~~ — struck 2026-08-23: dividing the
    SLOTS ceiling by the subdivision let a coarse grid buy length, which is
    how `bars=24, sub=1` became a legal shape for one lyric line.
    """
    s_lo = ENVELOPE["slots_per_line"][0]
    beats_hi = ENVELOPE["beats_per_line"][1]
    dims = {}
    for bars in range(ENVELOPE["bars_per_line"][0],
                      ENVELOPE["bars_per_line"][1] + 1):
        for sub in ENVELOPE["subdivisions"]:
            b_lo = max(2, math.ceil(s_lo / (sub * bars)))
            b_hi = beats_hi // bars
            if b_lo <= b_hi:
                dims[(bars, sub)] = (b_lo, b_hi)
    return dims


def meter_space_size():
    """How many distinct (bars, subdivision, beats, grouping) cycles the
    envelope admits — the disclosure's denominator, counted, never
    enumerated. NOT the sampling measure (see `_sample_meter`)."""
    return sum(_n_compositions_23(b)
               for (lo, hi) in meter_dims().values()
               for b in range(lo, hi + 1))


@lru_cache(maxsize=None)
def meter_factorisations(beats_per_line):
    """-> ((bars, subdivision), ...) every way this envelope can realise a
    line running `beats_per_line` beats.

    `beats_per_bar = beats_per_line // bars` follows, and the `>= 2` is the
    composition grammar's own floor: `_compositions_23` has no composition
    below 2, so a one-beat cycle is not a cycle here. The SUBDIVISION is
    filtered by the CAPACITY end of the envelope — a line must be able to
    hold `slots_per_line`'s floor, and a syllable occupies one slot, so
    `beats_per_line * sub` must clear it. Since the density band left
    (2026-09-28) that floor is one slot and every subdivision clears it:
    ~~a two-beat line exists only at the finest grid, because two beats of
    quarter-notes cannot carry five syllables~~ — five was the band's floor,
    not a fact about lines.
    ~~took `slots` and divided~~ — struck 2026-08-23 with M-81(B). Slots are
    subdivision units, so drawing in them made a line's LENGTH a function of
    its grid resolution: 48 slots was twelve beats at subdivision 4 and
    forty-eight at subdivision 1.
    """
    s_lo = ENVELOPE["slots_per_line"][0]
    out = []
    for bars in range(ENVELOPE["bars_per_line"][0],
                      ENVELOPE["bars_per_line"][1] + 1):
        if beats_per_line % bars or beats_per_line // bars < 2:
            continue
        for sub in ENVELOPE["subdivisions"]:
            if beats_per_line * sub >= s_lo:
                out.append((bars, sub))
    return tuple(out)


@lru_cache(maxsize=None)
def beats_values():
    """-> the beats-per-line counts the envelope can actually REALISE.

    COMPUTED rather than assumed: the moment `bars_per_line`, `subdivisions`
    or the slots floor moves, a count can stop being reachable, and a
    sampler drawing uniformly over counts it cannot realise would silently
    re-weight the ones it can.
    """
    lo, hi = ENVELOPE["beats_per_line"]
    return tuple(n for n in range(lo, hi + 1) if meter_factorisations(n))


@lru_cache(maxsize=None)
def beats_weights():
    """-> P(k) for each count `beats_values()` names, in the same order: the
    EQUAL-WEIGHT default, P(k) proportional to ln((k+1)/k).

    ~~uniform over `beats_values()`~~ — struck 2026-10-21 by owner ruling
    (John, relayed by Jony on #519 6325464833; verified by 3PO 6325563066,
    R2 6325674595 and BB8 6325811786): *"go on the denominator change, use
    the equal-weight default, after you verify with the team."* It replaces
    the uniform draw M-81 set (`MISSING.md`, the owner's *"do A"*) for beats
    per line and nothing else. Uniform over 2..200 put the median line at
    101 beats and more than two thirds of all lines past 64, so a plan
    nobody narrowed was nearly always a very long line.

    WHY THIS WEIGHT. ln((k+1)/k) is the log-length of the unit interval
    [k, k+1), so the weights telescope: counts a..b together carry
    ln((b+1)/a), and every complete doubling a..2a-1 carries ln 2 whatever
    a is. Lines of 2-3, 4-7, 8-15, 16-31, 32-63 and 64-127 beats are equally
    likely; the last interval is truncated by the ceiling (128..200 today)
    and carries ln(201/128), less than a doubling. Over 2..200 the total is
    ln(201/2): median 20, 46.4% of draws at 2-16 beats, 24.5% at 65-200.

    A RE-WEIGHTING, NEVER A CAP: ln((k+1)/k) > 0 for every k, so every
    realisable count stays reachable, the envelope is unchanged, and nothing
    is sampled from the corpus. `beats_per_line` wants still narrow it by
    whole-candidate rejection (`make_plan`), and a declared melody still
    replaces the draw.

    COMPUTED FROM `beats_values()` and normalised by the sum of what it
    returns, never by ln(201/2) written out: if the envelope moves, or a
    count stops being realisable, the weights follow and put no mass on a
    count the sampler cannot make — the argument `beats_values` makes."""
    raw = [math.log1p(1 / k) for k in beats_values()]
    total = math.fsum(raw)
    return tuple(w / total for w in raw)


@lru_cache(maxsize=None)
def _beats_cumulative():
    """Running sums of `beats_weights()`: one inverse-CDF pick per draw."""
    return tuple(accumulate(beats_weights()))


def _meter_for_bars(bars_per_line):
    # Condition the existing measure on the fixed bars coordinate. A beat
    # count's surviving mass is the fraction of its factorizations admitted.
    vals, weights, factors = [], [], {}
    for k, weight in zip(beats_values(), beats_weights()):
        all_factors = meter_factorisations(k)
        keep = tuple(pair for pair in all_factors if pair[0] == bars_per_line)
        if keep:
            vals.append(k)
            weights.append(weight * len(keep) / len(all_factors))
            factors[k] = keep
    if not vals:
        raise PlanRefused("catalog section bars have no native meter realization")
    return vals, weights, factors


def _sample_meter(rng, bars_per_line=None):
    """One meter draw under the DERIVATION measure (module docstring).

    BEATS PER LINE FIRST, then a factorisation of it, then the grouping.
    That order is the module's own rule — *"THE MEASURE IS BY DERIVATION,
    NOT BY LEAF"* — applied to the coordinate the ENVELOPE is stated in, and
    it is the second time this file has had to learn it (`MISSING.md` M-81).
    ~~SLOTS per line first~~ (M-81(A)) got the ORDER right and the UNIT
    wrong: a slot is a subdivision unit, so 48 slots is twelve beats at
    subdivision 4 and forty-eight at subdivision 1, and drawing uniformly
    over slots made a line's length a function of its grid resolution. The
    length a listener hears is BEATS, and that is what the envelope is stated
    in now (M-81(B)).
    ~~dimension pair uniform over what the envelope admits, beat count
    uniform over that pair's derived range~~ was the first correction's
    shape and it moved the bias rather than removing it: `bars_per_line`
    runs to `hi // 2` — a sound BOUND, since past it no band-legal line is
    possible at any meter, and never a claim that all of those values are
    equally musical — and a high-bars pair's beat range COLLAPSES. At
    `bars=24, sub=1` the only legal beat count is 2, so that pair emits the
    envelope's ceiling every time it is drawn. Uniform over PAIRS is
    therefore not uniform over slots per line: MEASURED at median 35 of a
    [5, 48] envelope, with only 4.6% of lines given a grid a band-legal line
    could fill.

    THE BEAT COUNT IS DRAWN UNDER THE EQUAL-WEIGHT DEFAULT (`beats_weights`,
    owner ruling 2026-10-21): ~~uniform over `beats_values()`~~, which
    centred the line on the envelope's midpoint (median 101 of 2..200), is
    replaced by P(k) proportional to ln((k+1)/k) — equal mass per doubling
    of beats per line, median 20 — with one `rng.random()` per draw against
    the precomputed running sums, so a seed still fixes the draw. Every
    realisable count keeps a nonzero weight. The factorisation and the
    grouping below are uniform, as before.

    THE PAIR MARGINAL IS NOW A REALISABILITY SHARE and that is the correct
    direction, not a new bias: a beat count one factorisation can make
    should not be rarer than one six can make, which is exactly what
    weighting by pair did. It is a PREDICTION rather than an accident —
    `P(bars, sub)` is computable from `meter_factorisations` and
    `beats_weights` alone (~~`meter_factorisations` alone~~, while the beat
    count was uniform), and `test_plan.py` §4 holds the sampler to it.

    Uniform over the flat enumeration remains wrong for the reason it always
    was: compositions into {2,3} grow ~1.3247^n, so leaves concentrate on
    the maximal beat count (this module's first smoke run showed it).

    A function of its own so the test file can hold the MEASURE itself to
    its prediction, not just the plans downstream of it. -> (bars, sub,
    beats, groups, (n_beat_values, n_factorisations, beats_per_line)); the
    tail is the disclosure's raw material.
    """
    if bars_per_line is None:
        vals = beats_values()
        cum = _beats_cumulative()
        # Both are cached; if `beats_values()` ever moves without the weights
        # following, the draw would silently re-weight (its own docstring warns
        # of this), so say so here rather than in the tests alone.
        assert len(cum) == len(vals), (len(cum), len(vals))
        # The `min` only guards float rounding at the top: `rng.random()` is
        # below 1, but its product with the total can round up to it.
        per_line = vals[min(bisect_right(cum, rng.random() * cum[-1]),
                            len(vals) - 1)]
        fact = meter_factorisations(per_line)
    else:
        vals, weights, factors = _meter_for_bars(bars_per_line)
        per_line = rng.choices(vals, weights=weights)[0]
        fact = factors[per_line]
    bars, sub = fact[rng.randrange(len(fact))]
    beats = per_line // bars
    groups = _composition_uniform(beats, rng)
    return bars, sub, beats, groups, (len(vals), len(fact), per_line)


# ---------------------------------------------------------------- schemes

@lru_cache(maxsize=None)
def bell(n):
    """Bell number B(n) via the Bell triangle — the LAST element of row n,
    not the first (row n's first element is B(n-1): the off-by-one the
    test file's uniformity pin caught on 2026-08-18, which had every
    above-enumeration scheme pool disclosed at Bell(k-1)-1). Held to the
    enumeration (`schemes.rgs`) at small k in test_plan §4."""
    row = [1]
    for _ in range(n - 1):
        nxt = [row[-1]]
        for v in row:
            nxt.append(nxt[-1] + v)
        row = nxt
    return row[-1] if n else 1


@lru_cache(maxsize=None)
def _rgs_completions(r, m):
    """How many restricted-growth strings of length r complete a prefix
    whose current maximum block index is m-1 (i.e. m blocks so far)."""
    if r == 0:
        return 1
    return m * _rgs_completions(r - 1, m) + _rgs_completions(r - 1, m + 1)


def _rgs_uniform(k, rng):
    """One EXACT-uniform restricted-growth string of length k — every set
    partition equally likely, no enumeration. Each digit is drawn with
    probability proportional to the count of completions it leaves
    (doctrine 66: the rng is the only source of the draw)."""
    code, m = [], 0
    for i in range(k):
        r = k - i - 1
        weights = [_rgs_completions(r, max(m, 1))] * m
        weights.append(_rgs_completions(r, m + 1))
        total = sum(weights)
        pick = rng.randrange(total)
        acc = 0
        for d, w in enumerate(weights):
            acc += w
            if pick < acc:
                code.append(d)
                if d == m:
                    m += 1
                break
    return tuple(code)


def _scheme_for(k, rng):
    """One seeded scheme over k lines -> (code, pool_size).

    k == 1: the only scheme, pool of one (a one-line section mandates no
    pair; the SONG-level pair requirement below is what keeps a plan from
    checking nothing). k <= EXACT_ENUM_MAX: the full enumeration with >=1
    mandated pair, exactly v1's rule. Above: the exact-uniform sampler,
    rejecting the single all-singleton partition, pool = Bell(k) - 1."""
    if k == 1:
        return (0,), 1
    if k <= EXACT_ENUM_MAX:
        pool = [code for code in SC.rgs(k)
                if any(code.count(b) >= 2 for b in set(code))]
        return rng.choice(pool), len(pool)
    while True:
        code = _rgs_uniform(k, rng)
        if any(code.count(b) >= 2 for b in set(code)):
            return code, bell(k) - 1


def _abs_groups(code, first_line):
    """RGS code over a section -> absolute-numbered groups of >=2 lines."""
    blocks = {}
    for i, b in enumerate(code):
        blocks.setdefault(b, []).append(first_line + i)
    return [g for _, g in sorted(blocks.items()) if len(g) >= 2]


def _place_group(group, rng, max_token, used):
    """-> the group's members, each bound at the END of its line.

    NOT CALLED SINCE 2026-10-27 (owner-approved plan, D3): a group's places
    come from its drawn type (`fit_type`). Kept for the history below.

    END RHYME ONLY (2026-10-04, the owner's ruling, reversing 2026-08-23's
    below). A 104-line plan drawn under the old rule tied up to seven words of
    a line to words of other lines — 67 groups, 1,668 mandated pairs — and one
    grade of it took 39.5 minutes against a 10-minute tool limit. Declared as
    plain line-end groups, the same 104 lines checked in under 2 minutes. Every
    member is now the bare line number, which is the default slot: the last
    word. `rng` and `max_token` are kept in the signature so callers and the
    draw order around this call are unchanged.

    SUPERSEDED 2026-10-04 — the 2026-08-23 rule, kept as it was:
    ~~THE PLANNER STOPS PLANNING AROUND END RHYME HERE (2026-08-23, the owner's
    ruling). A group's members were emitted as bare line numbers, which is the
    default slot — the end of the line — so every plan this generator has ever
    produced bound every requirement to the last word of its lines. Not
    because anything chose that: because it was the only thing the
    declaration layer could say.

    A PLACEMENT PER MEMBER, uniform over what the grading path can resolve.
    Per member and not per group, because the mixed case is real and is the
    one no letter scheme can express: ~~8~~ 7 of the registry's ~~77~~ ~~78~~ ~~80~~ 79 schemas
    anchor their two members differently (`spans[0].anchor !=
    spans[-1].anchor`; `choices.placements.measure` prints the live count),
    and linked rhyme binds a line-final to
    a line-INITIAL. Uniform over the vocabulary means `end` is one placement
    among the ones this harness can grade rather than the axis everything
    else is measured against — which is the correction, stated as a measure.

    `T<n>` IS DRAWN WITH ITS INDEX BOUNDED BY WHAT A LINE RELIABLY HAS. The
    bound is the floor's own measured tokens-per-line floor, so the planner
    asks for the n-th word only where the calibration says a line carries
    that many; asking for the fortieth word of a line the grid holds seven
    words of is a binding no writer can fill, and an unfillable plan is the
    "move 37" ban's own shape pointed at placement.~~
    """
    out = []
    for ln in group:
        used.setdefault(ln, set()).add(placement_word("end"))
        out.append(str(ln))
    return out


@lru_cache(maxsize=None)
def _PLACE_POOL(max_token):
    """The placements a plan may draw, with the token indices this line
    length admits. Cached because it is a pure function of one integer."""
    return tuple(_SL.PLANNABLE_PLACEMENTS) + tuple(
        f"T{n}" for n in range(1, max_token + 1))


# ------------------------------------------- per-group type draw (D1, D3, D5)
#
# THE PLAN PICKS EACH GROUP'S TYPE FIRST (owner-approved plan, 2026-10-27,
# D1): every group the scheme draws gets ONE registry type, drawn with equal
# odds from the types this song can use, and the type's own registry fields
# then decide where its words go (D3). The writer is shown the type as a rule
# generated from those same fields, with variables and no names (D5); the
# grader receives the type through the mandate's per-group `relations`, spelled
# `schema:<registry name>`.
#
# ELIGIBILITY READS FORMAL FIELDS ONLY (`type_eligibility`, rules (a)-(e)).
# A type's `name`, `aka` and `note` are never read to decide whether it is
# drawn or how often, and of its `traditions` only each one's language code
# is read (rule (e), the owner's ruling that a type not specifically for
# English does not count for English). The ~~four~~ three types the system
# disowns (homoioteleuton, cynghanedd sain drosgl, fourth lift must not
# alliterate) are exactly the registry rows whose `normative` field is not
# `attested`; they leave the eligible set through that field, never through
# their names, and test_plan pins that the field selects those three and only
# those. (2026-11-22: `trite rhyme`, the fourth, left the registry by the
# owner's ruling.)

#: The `normative` values that disown a type: never drawn, and refused when
#: requested. Eligibility asks the stricter `normative == "attested"` (rule
#: (a) in `type_eligibility`); today the two select the same rows.
DISOWNED_NORMATIVE = _RL.DISOWNED_NORMATIVE

#: THE CAPABILITIES THE GRADE STREAM OF A PLANNED SONG PROVIDES, per language.
#: `Reviser.grade` builds one stream per draft (`build_stream` with the
#: blueprint's sections as stanzas, `declaration={"language": "eng"}`); these
#: are the capabilities that stream reports `provides` for. A declared table
#: and not a probe at import, because building the stream loads the lexicon;
#: test_plan builds the grade stream and holds this table equal to it.
#: NOT `refrain_tail`: `Reviser.grade` marks it from the UNION of every
#: mandated group's lines (`mark_refrain_tail`, at least 60% of them sharing
#: one tail), so one group's own repeated ending is not provided in a plan
#: with other groups, and a type reading it would be refused at grade.
GRADE_STREAM_CAPABILITIES = {
    "eng": frozenset({"lexicon", "morphology", "prominence",
                      "quotient:manner", "quotient:reduced_vowel",
                      "stanza"}),
    # ~~"quotient:trite"~~ — English declares no `trite` quotient since
    # 2026-11-22 (owner's ruling: the declared trite pairs come out).
}

_LANGUAGE_NAMES = {"eng": "English"}

#: Placement kinds the planner realises by choosing WHICH LINES a group binds.
_LINE_KINDS = frozenset({"different_lines", "adjacent_lines",
                         "line_gap_at_most", "across_line_break"})
#: Kinds realised by choosing WHERE IN ITS LINE each member binds; asked
#: through `relations.placement_bindable`, never respelled.
_IN_LINE_KINDS = frozenset(_RL.POSITION_PLACEMENT_KINDS) - {"same_token"}
#: Kinds the bound words themselves meet; the rule states them.
_WORD_KINDS = frozenset({"both_multiword", "word_count_differs",
                         "either_multiword", "mosaic_anchor"})
PLANNABLE_PLACEMENT_KINDS = _LINE_KINDS | _IN_LINE_KINDS | _WORD_KINDS

#: Why a placement kind the planner cannot realise keeps a type out.
_UNPLANNABLE_KIND_REASON = {
    "same_line": ("its members sit inside one line, and the grader judges a "
                  "group between lines"),
    "same_token": ("its members are two halves of one word, and the grader "
                   "judges a group between lines"),
    "adjacent_stanzas": ("its members sit in adjacent sections, and the "
                         "planner draws each group inside one section"),
    "a_is_split_token": ("its first member is a word split across the line "
                         "break, which the grading stream has no reading for"),
}

#: Predicates the feasibility gate (`relations.planning_traits`) has not
#: learned (2026-10-30, `MISSING.md` M-323). A type with a REQUIRED channel
#: judged by one is refused loudly, never planned as if the rule were not
#: there: `planning_traits` would emit a claim the gate cannot read, or none.
#: The interior-schema contract names the planner refusal until the gate
#: learns the predicate; read off the channel's predicate, never the name.
GATE_UNREAD_PREDICATES = ("BothPresent",)

#: The loci a declared token can stand in for (`relations._TOKEN_LOCI`).
_TOKEN_LOCI = ("line_final_token", "line_initial_token", "any_token")


def _schema_of(name):
    """'schema:X' or 'X' -> (registry name, schema) or (None, None)."""
    bare = str(name or "").split(":", 1)[1] if str(name or "").startswith(
        "schema:") else str(name or "")
    sch = _RL.REGISTRY.get(bare)
    return (bare, sch) if sch is not None else (None, None)


def multiword_relations(plan):
    """Required cross-word placements in the relations actually drawn."""
    result = {}
    for relation in dict.fromkeys(plan["relations"].values()):
        name, schema = _schema_of(relation)
        if schema:
            for rule in schema.placement:
                if rule.polarity and rule.kind in _WORD_KINDS:
                    result[name] = rule.kind
    return result


def _domain_cap(sch):
    """-> (largest group this type's Differ claims allow, reason) — a
    pairwise Differ on a channel with d values is a clique needing d distinct
    values (`relations.CHANNEL_DOMAINS`); a present/absent rule is binary."""
    cap, why = None, ""
    for c in sch.channels or ():
        if not c.required:
            continue
        kind = type(c.predicate).__name__
        dom = None
        if kind == "PresentVsAbsent":
            dom = 2
        elif kind == "Differ" and c.channel in _RL.CHANNEL_DOMAINS:
            dom = len(_RL.CHANNEL_DOMAINS[c.channel])
        if dom is not None and (cap is None or dom < cap):
            cap = dom
            why = (f"its rule asks every two members to differ on "
                   f"{_CHANNEL_WORDS.get(c.channel, c.channel)}, which has "
                   f"{dom} values")
    # ~~cap = 2, "which three members cannot all do"~~ REPLACED 2026-11-21
    # (bug hunt F21): three can, by running on further line by line (know /
    # knowing / knowingly). The cap is the owner's fixed number,
    # `relations.OVERHANG_CHAIN_CAP`.
    if _RL.overhang_member(sch) is not None:
        chain = _RL.OVERHANG_CHAIN_CAP
        if cap is None or cap > chain:
            cap = chain
            why = (f"its rule asks each later member to run on past the "
                   f"rhyme further than every earlier one, and a word runs "
                   f"on at most {chain - 1} syllables past its last stressed "
                   f"syllable")
    # A RULE THAT READS ONE MEMBER IN REVERSE BINDS TWO LINES (owner's ruling,
    # 2026-11-15). A group is judged pair by pair, so three members would
    # each have to be the other two read backwards: all three one sound that
    # is the same in both directions. The planner dealt such a group of five
    # (seed 65, 12 lines, verse-chorus); no draft can meet it.
    if (any(c.required and getattr(c.predicate, "reverse_b", False)
            for c in sch.channels or ()) and (cap is None or cap > 2)):
        cap = 2
        why = ("its rule reads one member of every pair from last to first, "
               "so three members would all have to sound the same forwards "
               "and backwards")
    return cap, why


@lru_cache(maxsize=None)
def _bindable_at(name, pos_a, pos_b):
    """`relations.placement_bindable` for one registry type at two in-line
    positions, cached: it builds a probe stream per call, and the answer is a
    pure function of the type and the two positions."""
    return _RL.placement_bindable(_RL.REGISTRY[name], (pos_a, pos_b))


def _member_options(locus, max_token):
    """-> the in-line places a member of this locus may take."""
    if locus == "line_final_token":
        return ["end"]
    if locus == "line_initial_token":
        return ["head"]
    return ["end", "head"] + [f"T{n}" for n in range(2, max_token + 1)]


#: WHERE REAL WORDS SIT (owner's ruling, 2026-11-23). A tied word inside a
#: line is named by its number, and the number forces the line to be at least
#: that long. ~~It was drawn evenly up to the floor's 7 words a line~~: the
#: owner took that ceiling out and ruled that a place is picked as often as
#: real sung lines have a word there. `data/word_places_en.tsv` counts the
#: lines of `corpus/song/eng_*` by how many words they have, numbered as a
#: placement numbers them; `quality/word_places.py --check` recounts it.
@lru_cache(maxsize=None)
def word_place_lines():
    """-> for k = 1 up to the longest line, how many real sung lines have a
    word at place k: the lines with k or more words."""
    held = _WP.read()
    longest = max(n for n, lines in held.items() if lines)
    return tuple(sum(lines for n, lines in held.items() if n >= k)
                 for k in range(1, longest + 1))


def longest_line_words():
    """-> the most words a real sung line has, and so the deepest place a
    tied word may be named at."""
    return len(word_place_lines())


def _place_weight(place):
    """-> how often `place` is picked: the real lines with a word there.
    Every line has a first word and a last word, so `head` and `end` weigh
    what place 1 weighs; `T<k>` weighs the lines with k or more words."""
    at = word_place_lines()
    if place in ("end", "head"):
        return at[0]
    return at[int(place[1:]) - 1]


def _position_of(member):
    """-> 'end', 'head' or 'internal' for a declared-word member
    (`N.end`, `N.endword`, `N.head`, `N.T<k>`), else None (a bare line, or a
    place the draw does not produce)."""
    place = str(member).partition(".")[2]
    if place in ("end", "endword"):
        return "end"
    if place in ("head", "T1"):
        return "head"
    if re.fullmatch(r"T\d+", place):
        return "internal"
    return None


def _position(place):
    return ("end" if place == "end" else "head" if place == "head"
            else "internal")


def catalog_line_rooms(requirements, total, copies=()):
    """-> {line: (count, "words" or "syllables")}: how deep a tied word may
    sit in each catalog line that declares an exact word or syllable count.

    THE GATE'S OWN BOUND (the fixed-syllable repair, 2026-11-27).
    `catalog_shape.line_fit_conflicts` refuses the whole seed when a line's
    ties need more words than the line declares, or more than its exact
    syllables, since every word has at least one: a tied word at place k
    needs k words while the line's last word is free and k + 1 once the last
    word is tied too. So a place past the smaller of the two counts is
    refused whatever the last word does, and that count is the room. The
    rows are read through the gate's own `_validate_line_requirements`,
    which takes a stress pattern's length as the line's syllables; a count
    of stressed syllables bounds no word and is not read. A verbatim
    whole-line copy holds the same words as each line it copies, so it has
    the smallest room among them. A word at the count while the last word
    is tied too is left to the gate, which refuses that seed as before."""
    if not requirements:
        return {}
    from quality.catalog_shape import _validate_line_requirements
    own = {}
    for line, row in _validate_line_requirements(requirements, total).items():
        counts = [(row[unit], unit) for unit in ("words", "syllables") if unit in row]
        if counts:
            own[line] = min(counts)
    classes = {}
    if copies:
        groups = [[str(n) for n in group] for group in copies]
        for item in SC._normalise_returns(groups, total, SC.ReturnRule()):
            if item.verbatim is True and not item.placed:
                classes.update((i, item.lines) for i in item.lines)
    rooms = {}
    for line in range(1, total + 1):
        held = [own[i] for i in classes.get(line, (line,)) if i in own]
        if held:
            rooms[line] = min(held)
    return rooms


def _past_room(lines, places, rooms):
    """-> why a drawn place sits past its catalog line's count
    (`catalog_line_rooms`), else None."""
    for line, place in zip(lines, places):
        if line in rooms and re.fullmatch(r"T\d+", place) and int(place[1:]) > rooms[line][0]:
            count, unit = rooms[line]
            if unit == "words":
                return (f"line {line} has {count} word{'s' * (count != 1)}, so a tied "
                        f"word cannot sit past the {_ordinal(count)}")
            return (f"line {line} is {count} syllable{'s' * (count != 1)} long, so a "
                    f"tied word cannot sit past its {_ordinal(count)} word")
    return None


def fit_type(sch, lines, rng, max_token, section_lines=None, tries=48,
             verbatim_groups=(), reserve_end=False, rooms=None):
    """-> (members, None) when the type can bind this group, else
    (None, reason). `lines` are the group's line numbers in text order,
    `section_lines` every line of the section the group sits in.

    THE TYPE'S PLACEMENT DECIDES (D3). Line facts first — adjacency, gap,
    a figure quantified over a whole section, how many members its Differ
    claims and overhang allow — then where in each line: a member whose locus
    is a token takes a place its locus allows, and every pair is asked
    through `relations.placement_bindable`; a member whose locus is not a
    token (a searched run, a syllable index, a whole line) is the bare line
    number, judged by the grader at the type's own loci. Only the drawn
    type's positions are bound.

    A TIED WORD STAYS INSIDE ITS CATALOG LINE (the fixed-syllable repair,
    2026-11-27). `rooms` (`catalog_line_rooms`) bounds how deep a tied word
    sits in a line with an exact count. A draw that would be returned but
    names a word past its line's count is drawn again on the same weights,
    so the table's odds hold over the places that fit, and a draw that fits
    is returned exactly as before."""
    k = len(lines)
    if k < 2:
        return None, "a group needs two members"
    for p in sch.placement or ():
        if not p.polarity:
            continue
        if p.kind in ("adjacent_lines", "across_line_break") and (
                k != 2 or lines[1] - lines[0] != 1):
            return None, "its members are two lines, the second directly after the first"
        if p.kind == "line_gap_at_most" and lines[-1] - lines[0] > p.args[0]:
            return None, f"its members lie at most {p.args[0]} line(s) apart"
    cap, why = _domain_cap(sch)
    if cap is not None and k > cap:
        return None, why
    loci = (sch.spans[0].locus, sch.spans[-1].locus)
    if not all(lc in _TOKEN_LOCI for lc in loci):
        if verbatim_groups:
            return None, "a relation across verbatim copies needs explicit word positions"
        if _RL.identity_forced(sch):
            return None, ("its identity rule makes the members the same word at "
                          "the line end, which the floor charges as a repeat")
        return [str(ln) for ln in lines], None
    opts = [_member_options(loci[0], max_token)] + [
        _member_options(loci[-1], max_token)] * (k - 1)
    # Copies share the same tokens. Only an agreement-only rule with identical
    # anchors can reuse a word across copies. Every pair is still graded.
    same_word_ok = (verbatim_groups and _RL.identity_forced(sch) and sch.spans[0] == sch.spans[-1]
                    and all(isinstance(c.predicate, _RL.Agree) for c in sch.channels if c.required)
                    and all(isinstance(rule.predicate, _RL.Agree) for rule in sch.identity))
    last = "no in-line places satisfy its placement"
    weights = [[_place_weight(p) for p in o] for o in opts]
    for _ in range(tries):
        # A place with a choice is picked by where real words sit (owner's
        # ruling, 2026-11-23); ~~`rng.choice(o)`, evenly~~. A member with one
        # place keeps `rng.choice`, so its draw is what it was.
        places = [rng.choice(o) if len(o) == 1
                  else rng.choices(o, weights=w)[0]
                  for o, w in zip(opts, weights)]
        if reserve_end and any(placement_word(place) == LAST_WORD for place in places):
            last = "the prescribed ending already binds that word"
            continue
        if verbatim_groups:
            positions = dict(zip(lines, map(placement_word, places)))
            if not same_word_ok and any(len({positions[line] for line in group}) != len(group)
                                        for group in verbatim_groups):
                last = "the relation needs distinct word positions across verbatim copies"
                continue
        if (_RL.identity_forced(sch)
                and sum(1 for p in places if p == "end") >= 2):
            last = ("its identity rule makes the members the same word at the "
                    "line end, which the floor charges as a repeat")
            if all(o == ["end"] for o in opts):
                break
            continue
        if any(p != "end" for p in places) and not _RL.pair_bindable(sch):
            last = "the grader cannot judge it at a declared word"
            break
        if all(_bindable_at(sch.name, _position(places[i]),
                            _position(places[j]))
               for i in range(k) for j in range(i + 1, k)):
            deep = _past_room(lines, places, rooms) if rooms else None
            if deep:
                last = deep
                continue
            # THE LAST WORD IS DECLARED (`N.endword`) for a type the grader
            # can judge at a declared word: its declared-token route reads
            # the type's own anchors, channels and identity at the named
            # word, as the default slot's instance route does, and it costs
            # one pair, where the instance route realises the type over the
            # whole song once per type. Measured equal on every line-end
            # exhibit and contrast the registry carries (17 types, 34 rows);
            # the instance route on a 434-line plan with 33 types took about
            # 2,900 s to grade (test_plan's round trip, seed 0).
            end = "endword" if _RL.pair_bindable(sch) else None
            return [(f"{ln}.{end}" if end else str(ln)) if pl == "end"
                    else f"{ln}.{pl}"
                    for ln, pl in zip(lines, places)], None
        if all(len(o) == 1 for o in opts):
            break
    return None, last


@lru_cache(maxsize=None)
def type_eligibility(language="eng"):
    """-> (eligible names, {refused name: reason}) for a song in `language`.

    THE ONE ELIGIBILITY RULE (D1; the website's type menu,
    `scripts/lyric_type_menu.py`, is to import it rather than restate it).
    A registry type is eligible for a song in `language` when ALL hold:

      (a) its `normative` is `attested` — which leaves out the ~~four~~ three
          disowned types (homoioteleuton, cynghanedd sain drosgl, fourth lift
          must not alliterate), the registry's only rows marked `forbidden`
          or `deprecated` (`trite rhyme` left the registry 2026-11-22);
      (b) every `requires` input is one this language's grade stream
          provides, and
      (c) every channel in `channels` is computable for it — (b) and (c) are
          read together through `capabilities()`, which collects the inputs
          `channels`, `spans`, `placement`, `identity`, `figure` and
          `requires` need, against `GRADE_STREAM_CAPABILITIES`;
      (d) its `placement` is one the planner can place: every placement kind
          it declares is plannable, its figure is one pair judged pair by
          pair (a figure of three or four members joined by separate
          relations, or a rule quantified over a whole stanza or line, has
          no pair placement), and `fit_type` binds it on two consecutive
          lines of a two-line section;
      (e) it is not specifically for another language: excluded only when
          its registry `traditions` name languages and none of them is
          `language`; a type whose traditions name no language is not
          excluded on that ground;
      (f) no required channel is judged by a predicate the feasibility gate
          has not learned (`GATE_UNREAD_PREDICATES`, M-323): today that is
          BOTH-PRESENT, so `internal consonance` is refused by name of its
          rule until `planning_traits` reads it;
      (g) its row states no `unplanned` reason (M-323): a type registered
          for the views and not yet decided for the draw (`internal
          assonance`) says so on the row, and is refused with those words.

    (e) is the owner's ruling (2026-10-27, about 17:35Z), verbatim: "if it's
    not specifically for English then it doesn't count for English", with
    "homoioteleuton stays forbidden", "a Germanic rule should not apply to
    every language" and "keep Trite rhymes out as well". KEEPING a type
    whose `traditions` name no language at all is R2's READING of "if it's
    not specifically for English then it doesn't count for English", not
    the owner's explicit words: such a type is not specifically for any
    other language, so this rule does not exclude it. Only each
    tradition's language code (`lang`) is read; no name, alias, tradition
    name or note decides eligibility or odds."""
    have = GRADE_STREAM_CAPABILITIES.get(language)
    ok, refused = [], {}
    for name in sorted(_RL.REGISTRY):
        sch = _RL.REGISTRY[name]
        if sch.normative != "attested":
            refused[name] = (f"the registry marks it {sch.normative}; a "
                             f"disowned type is never planned")
            continue
        if sch.unplanned:
            refused[name] = sch.unplanned
            continue
        if have is None:
            refused[name] = (f"no grade stream is declared for language "
                             f"{language!r}")
            continue
        langs = sorted({t.lang for t in sch.traditions or ()
                        if getattr(t, "lang", None)})
        if langs and language not in langs:
            refused[name] = (f"its traditions name {', '.join(langs)} and "
                             f"not {_LANGUAGE_NAMES.get(language, language)}"
                             f", and a type not specifically for a song's "
                             f"language does not count for it")
            continue
        missing = [c for c in sch.capabilities() if c not in have]
        if missing:
            refused[name] = (f"it needs {', '.join(missing)}, which the "
                             f"grading stream of a song in "
                             f"{_LANGUAGE_NAMES.get(language, language)} "
                             f"does not provide")
            continue
        fig = sch.figure
        if fig.template is not None or fig.nodes != 2:
            refused[name] = (f"its figure joins {fig.nodes} members through "
                             f"{len(fig.edges)} separate relation(s), and a "
                             f"group is judged pair by pair under one rule")
            continue
        pair = _RL.declared_pair_schema(sch).figure
        if not _RL.pair_scope_representable(_RL.declared_pair_schema(sch)):
            refused[name] = (f"its rule is quantified '{pair.quantifier}' over "
                             f"a whole {pair.frame}, and the grader judges a "
                             f"group pair by pair")
            continue
        bad = [p.kind for p in sch.placement or ()
               if p.kind not in PLANNABLE_PLACEMENT_KINDS]
        if bad:
            refused[name] = _UNPLANNABLE_KIND_REASON.get(
                bad[0], f"its placement {bad[0]} is not one the planner can "
                        f"place")
            continue
        unread = [c for c in sch.channels or () if c.required
                  and type(c.predicate).__name__ in GATE_UNREAD_PREDICATES]
        if unread:
            c = unread[0]
            refused[name] = (f"its {c.channel} rule is "
                             f"{getattr(c.predicate, 'name', '')}, which the "
                             f"planner's feasibility gate cannot read yet, so "
                             f"it is refused rather than planned without it")
            continue
        members, why = fit_type(sch, [1, 2], random.Random(0), 4,
                                section_lines=[1, 2], tries=256)
        if members is None:
            refused[name] = why
            continue
        ok.append(name)
    return tuple(ok), refused


def eligible_types(language="eng"):
    """-> the registry names a group of a `language` song may be drawn."""
    return type_eligibility(language)[0]


def refuse_ineligible(name, language="eng"):
    """Raise `PlanRefused` naming why a requested registry type cannot be
    planned (D1, item 4); a non-registry relation (a coarse class) passes."""
    bare, sch = _schema_of(name)
    if sch is None:
        if str(name or "").startswith("schema:"):
            raise PlanRefused(f"the requested type {name!r} is not in the "
                              f"registry")
        return
    why = type_eligibility(language)[1].get(bare)
    if why:
        raise PlanRefused(f"the requested type {bare!r} cannot be planned for "
                          f"a song in {_LANGUAGE_NAMES.get(language, language)}"
                          f": {why}. It is refused rather than accepted, "
                          f"and no other type is put in its place.")


def _line_reach(sch):
    """-> (most members, widest line gap, consecutive?) the type's own fields
    allow a group: its Differ/overhang cap, its gap placement, and whether
    its members must be two consecutive lines."""
    cap, _ = _domain_cap(sch)
    gap, consecutive = None, False
    for p in sch.placement or ():
        if not p.polarity:
            continue
        if p.kind in ("adjacent_lines", "across_line_break"):
            consecutive, gap, cap = True, 1, 2
        elif p.kind == "line_gap_at_most":
            gap = p.args[0] if gap is None else min(gap, p.args[0])
    return cap, gap, consecutive


def _carve(sch, block, free, trng, max_token, reserve_end=False, rooms=None):
    """-> (members, lines used) for the largest group of this type the block
    can hold, else a pair of consecutive unbound lines of the section, else
    (None, reason). THE TYPE SHAPES ITS GROUP (D2's skew fix, 2026-10-27):
    a type whose own fields cap its group (two members, consecutive lines, a
    gap) takes the part of the drawn block it can bind, and the rest of the
    block draws its own type; it is rejected only when no part of the section
    can carry it."""
    if reserve_end and any(span.locus not in _TOKEN_LOCI for span in (sch.spans[0], sch.spans[-1])):
        return None, "a prescribed end word leaves only explicit nonterminal word positions"
    block = sorted(block)
    members, why = fit_type(sch, block, trng, max_token, reserve_end=reserve_end, rooms=rooms)
    if members is not None:
        return members, block
    cap, gap, consecutive = _line_reach(sch)
    for source in (block, sorted(set(block) | set(free))):
        starts = list(range(len(source)))
        trng.shuffle(starts)
        for i in starts:
            take = [x for x in source[i:]
                    if gap is None or x - source[i] <= gap]
            if cap is not None:
                take = take[:cap]
            if consecutive and (len(take) < 2 or take[1] - take[0] != 1):
                continue
            if len(take) < 2:
                continue
            got, w = fit_type(sch, take, trng, max_token, reserve_end=reserve_end, rooms=rooms)
            if got is not None:
                return got, take
            why = w
    return None, why


def _assign_types(section_blocks, trng, max_token, declared=None,
                  language="eng", per_group=None, reserve_end=False,
                  pool=None, whole=False, rooms=None):
    """-> (groups as member lists, {label: 'schema:name'}, records, unplaced).

    `section_blocks` is one (section lines, drawn blocks) per sung section.
    D1: each block without an explicit choice draws one type, equal odds over
    the eligible set, and the type's placements are tried. A type the block
    cannot carry whole takes the part of the section's unbound lines it can
    bind (`_carve`), and the rest of the block draws again.

    D2'S SKEW FIX (2026-10-27). A type some fields confine — two consecutive
    lines, a short gap, two members — fits fewer drawn blocks, so redrawing
    on rejection alone delivered those types at a third of the others'
    rate (measured over 1,000 plans). So a type no part of the section can
    carry is REJECTED for that block, counted, and CARRIED: every later block
    tries the carried types, oldest first, before it draws a fresh one, so a
    draw is delivered later rather than discarded. A type still carried when
    the song runs out of blocks is returned as `unplaced` and counted.

    An explicit choice (`declared` for the whole song, `per_group` by label,
    in group order) is kept, never redrawn: a group it cannot bind refuses
    the candidate (`JointRefused`, redrawn by seed).

    `pool` narrows the draw (a catalog form's prescribed groups draw only
    types that rhyme at both line endings), and `whole` rejects a type that
    binds only part of a block, so a prescribed group is never split.
    `rooms` keeps every tied word inside its catalog line (`fit_type`)."""
    pool = list(eligible_types(language) if pool is None else pool)
    pool_words = (f"{len(pool)} eligible types" if not whole else
                  f"{len(pool)} eligible types that rhyme at both line endings")
    per_group = dict(per_group or {})
    groups, rels, records = [], {}, []
    carried = []
    for sec_lines, blocks in section_blocks:
        queue = [list(b) for b in blocks]
        used = {ln for b in queue for ln in b}
        free = [ln for ln in sec_lines if ln not in used]
        while queue:
            block = queue.pop(0)
            label = SC.label((len(groups),))
            want = per_group.get(label) or declared
            explicit = bool(want) and str(want).strip().lower() not in (
                "draw", "any", "")
            proposed, rejected, took = [], [], None
            if explicit:
                bare, sch = _schema_of(want)
                if sch is None:
                    # A coarse class (`RHYME`, `ASSONANCE`, ...): carried as
                    # declared, bound at the line ends it is judged at.
                    groups.append([str(ln) for ln in block])
                    rels[label] = want
                    records.append({"group": label, "lines": list(block),
                                    "type": want, "chosen_from": "declared",
                                    "proposed": [], "rejected": []})
                    continue
                unbound = sorted(set(free).union(*queue))
                members, took = _carve(sch, block, unbound, trng, max_token, rooms=rooms)
                if members is None:
                    raise JointRefused(
                        f"the declared type {bare!r} cannot bind group "
                        f"{label} (lines {block}): {took}",
                        codes=("TYPE_DOES_NOT_FIT",),
                        findings=[{"code": "TYPE_DOES_NOT_FIT",
                                   "line": block[0], "detail": took}])
                name, chosen_from = bare, "declared"
                proposed = [bare]
            else:
                name = None
                unbound = sorted(set(free).union(*queue))
                def carve(cand):
                    members, took = _carve(_RL.REGISTRY[cand], block, unbound,
                                           trng, max_token, reserve_end, rooms=rooms)
                    if members is not None and whole and set(took) != set(block):
                        return None, "binds only part of the prescribed group"
                    return members, took
                for cand in list(carried):
                    members, took = carve(cand)
                    if members is not None:
                        carried.remove(cand)
                        name, chosen_from = cand, ("carried from an earlier "
                                                   "group's equal-odds draw")
                        break
                left = list(pool)
                while name is None and left:
                    cand = left.pop(trng.randrange(len(left)))
                    proposed.append(cand)
                    members, took = carve(cand)
                    if members is None:
                        rejected.append({"type": cand, "reason": took})
                        carried.append(cand)
                        continue
                    name = cand
                    chosen_from = f"equal odds over {pool_words}"
                if name is None:
                    raise JointRefused(
                        f"no eligible type can bind group {label} (lines "
                        f"{block})", codes=("TYPE_DOES_NOT_FIT",),
                        findings=[{"code": "TYPE_DOES_NOT_FIT",
                                   "line": block[0],
                                   "detail": "every eligible type was "
                                             "rejected"}])
            # The lines the type took leave every pool; what is left of the
            # drawn block draws again, and a lone line is unbound.
            taken = set(took)
            free = [ln for ln in free if ln not in taken]
            rest = [ln for ln in block if ln not in taken]
            kept = []
            for b in queue:
                b2 = [ln for ln in b if ln not in taken]
                if len(b2) >= 2:
                    kept.append(b2)
                else:
                    free.extend(b2)
            queue = kept
            if len(rest) >= 2:
                queue.insert(0, rest)
            else:
                free.extend(rest)
            free.sort()
            groups.append(members)
            rels[label] = f"schema:{name}"
            records.append({"group": label, "lines": sorted(taken),
                            "drawn_block": list(block), "type": name,
                            "chosen_from": chosen_from,
                            "proposed": proposed, "rejected": rejected})
    absent = sorted(set(per_group) - set(rels),
                    key=lambda x: (len(x), x))
    if absent:
        raise JointRefused(
            f"a type is chosen for group(s) {', '.join(absent)}, and this "
            f"plan draws {len(groups)} group(s)",
            codes=("TYPE_GROUP_ABSENT",),
            findings=[{"code": "TYPE_GROUP_ABSENT", "line": 0,
                       "detail": f"groups chosen: {', '.join(absent)}",
                       # A label back to the group number the request sent
                       # (`SC.label`: a letter, then a multiple of 26).
                       "groups": [ord(x[0]) - 64 + 26 * int(x[1:] or 0)
                                  for x in absent],
                       "drawn": len(groups)}])
    return groups, rels, records, carried


# ------------------------------------------------ the rule a writer is shown
#
# D5. Each group's line in the brief states only a rule GENERATED from its
# type's formal fields (`spans`, `align`, `channels`, `unmatched`,
# `placement`, `identity`, `figure`, `requires`), written with variables:
# P is the bound span on line N, Q the bound span on line M. ~~No type name,
# alias or example word is printed.~~ Since 2026-11-20 (owner's request) the
# type's name stands beside its rule (`group_rules`); no alias or example
# word is printed.

_CHANNEL_WORDS = {
    "onset": "consonant sound(s) before the vowel",
    "nucleus": "vowel sound",
    "coda": "consonant sound(s) after the vowel",
    "prominence": "stress",
    "moras": "vowel length",
    "consonants": "consonant sounds in order",
    "phones": "sounds in order",
    "rime_phones": "sounds in order, each vowel marked stressed or unstressed",
    "token": "word",
    "grapheme": "spelling",
}

#: The capabilities a type `requires`, in a writer's words. ~~Two entries,
#: and every other capability printed as "it is judged with <code>"~~ (bug
#: hunt finding 2's follow-up, 2026-11-22): each capability a registry type
#: requires has its sentence, and `test_plan.py` §F2b fails on a code.
_REQUIRES_WORDS = {
    "refrain_tail": ("the repeated run of end words is read off the group's "
                     "own lines"),
    "stanza": "sections count as stanzas",
    "caesura": "it can be judged only where each line's pause is marked",
    "lifts": ("it can be judged only where each line's strong beats are "
              "marked"),
    "beat": "it can be judged only where each line's beats are marked",
    "stub_resolution": ("it can be judged only where each short repeated "
                        "line is tied to the passage it stands for"),
    "tonal_template": ("it can be judged only where each line's pattern of "
                       "level and changing tones is given"),
    "tone": ("it can be judged only with a pronunciation that marks level "
             "and changing tones"),
    "orthography": "it is judged on the spelling",
    "delivered": ("it can be judged only from a record of how the words are "
                  "delivered"),
    "sung": "it can be judged only from a record of how the words are sung",
    "earlier": ("it can be judged only with an older pronunciation of the "
                "words"),
    "poet": "it can be judged only with the writer's own pronunciation",
    "slang": "it can be judged only with the words the slang stands for",
}


def _requires_clause(r):
    """-> one required capability in a writer's words. A `quotient:<name>`
    capability is a declared table of which sounds count as one."""
    if str(r).startswith("quotient:"):
        return "it is judged by a declared table of which sounds count as one"
    return _REQUIRES_WORDS.get(r, f"it is judged with {r}")


#: The surface a channel is read on, when it is not the pronunciation.
_SURFACE_WORDS = {
    "orthography": "in the spelling",
    "delivered": "as delivered",
    "sung": "as sung",
    "earlier": "in the older pronunciation",
    "poet": "in the writer's own pronunciation",
    "slang": "in the words the slang stands for",
}

_SCOPE_WORDS = {
    "each": "at every lined-up syllable",
    "anchor": "at the stressed syllable",
    "post_anchor": "after the stressed syllable",
    "first": "at the first syllable",
    "last": "at the last syllable",
    "sequence": "taken as one sequence",
    "cluster": "taken as the whole cluster after the vowel",
    "class_skeleton": "taken as a sequence of consonant classes",
    "unmatched_a": "in P's extra material",
    "unmatched_b": "in Q's extra material",
}

_CLASS_WORDS = {
    "manner": ("the same manner of articulation (stop, affricate, fricative, "
               "nasal, liquid, glide)"),
}


#: THE PROMOTED FINAL, AS A ROW STATES IT (bug hunt finding 2's follow-up,
#: 2026-11-22). A declared pair is judged under
#: `relations.declared_pair_schema`, whose end anchor (`PromotedFinalRule`,
#: `MISSING.md` M-319) also takes the line's last syllable alone, read as
#: stressed, when it is unstressed after a stressed one
#: (`relations._promotable_final`). A row that said only "from its last
#: stressed syllable" ruled out pairs the grader passes.
PROMOTED_FINAL_WORDS = ("or at its last syllable alone, counted as "
                        "stressed, when that syllable is unstressed and "
                        "follows a stressed one")

#: Where a member is, for the loci that are not a line's first or last word.
_LOCUS_WORDS = {
    "line_final_token": "the last word of its line",
    "line_initial_token": "the first word of its line",
    "any_token": "the word at its stated position",
    "half_line_a": "the part of its line before the line's pause",
    "half_line_b": "the part of its line after the line's pause",
    "lift": "a word that starts on a strong beat of its line",
    "token_first_half": "the first part of a doubled word",
    "token_second_half": "the second part of the same doubled word",
}


def _span_words(rule, var):
    locus, anchor, mag = rule.locus, rule.anchor, rule.magnitude
    if locus == "free_run":
        lo, hi = mag if isinstance(mag, tuple) else (mag, mag)
        return f"{var} is a run of {lo} to {hi} consecutive syllables"
    if locus == "line_head_index":
        return f"{var} is syllable {mag} counted from the start of its line"
    if locus == "line":
        return f"{var} is the whole line, every syllable in order"
    if locus == "line_refrain_tail":
        return (f"{var} is the run of words that ends its line and ends the "
                f"group's other lines too")
    if locus == "line_final_before_refrain":
        return (f"{var} is the last word before the run of words that ends "
                f"every line of the group")
    where = _LOCUS_WORDS.get(locus, locus)
    read = f"{var} is {where}, read {span_read_words(rule)}"
    if getattr(rule, "promote_final", False):
        read += ", " + PROMOTED_FINAL_WORDS
    return read


#: Where in its word a member is read, by (anchor, magnitude). ONE table: the
#: brief says it to the writer, and the grader says it back when a word has
#: no such place (`revise.py`, the unanchored-member refusal).
_SPAN_READ = {
    ("last_stressed", "to_word_end"):
        "from its last stressed syllable to the end of the word",
    ("word_start", "to_word_end"): "whole",
    ("word_start", "whole"): "whole",
    ("word_end", "whole"): "whole",
    ("word_start", 1): "at its first syllable",
    ("word_end", 1): "at its last syllable",
    ("final_unstressed", 1): "at its final unstressed syllable",
    ("penult", 1): "at its second-to-last syllable",
    ("word_start", "to_frame_edge"):
        "from its first syllable to the end of the line",
    ("last_stressed", 1): "at its last stressed syllable",
}


def span_read_words(rule):
    """-> how a member rule reads its word, in the brief's own words."""
    anchor, mag = rule.anchor, rule.magnitude
    return _SPAN_READ.get((anchor, mag), f"from {anchor} over {mag}")


def _channel_clause(c):
    what = _CHANNEL_WORDS.get(c.channel, c.channel)
    where = _SCOPE_WORDS.get(c.scope, c.scope)
    pred = c.predicate
    kind = type(pred).__name__
    if c.channel == "token" and kind in ("Agree", "SequenceEqual", "Differ"):
        # A WORD IS NOT READ AT A SYLLABLE (bug hunt finding 2's follow-up,
        # 2026-11-22): ~~"P and Q have the same word at the first
        # syllable"~~. The token channel compares the words themselves, so
        # the scope names nothing a writer can act on.
        s = ("P and Q are different words" if kind == "Differ"
             else "P and Q are the same word")
    elif kind == "SequenceEqual" and getattr(pred, "reverse_b", False):
        # The check reads Q's sequence in reverse (relations.SequenceEqual), so
        # the sentence has to say so: without it the writer is told "the same
        # sounds in order", writes a homophone pair, and the grader refuses it
        # (2026-11-14, live retest: a group stalled on exactly that).
        s = f"P's {what} are Q's read from last to first, {where}"
    elif kind in ("Agree", "SequenceEqual"):
        s = f"P and Q have the same {what} {where}"
    elif kind == "Differ":
        s = f"P and Q have different {what} {where}"
    elif kind == "PrefixAgree":
        s = (f"the {what}, {where}, of the shorter of P and Q is the start of "
             f"the longer one's")
    elif kind == "ClassEqual":
        cls = _CLASS_WORDS.get(getattr(pred, "resource", ""),
                               f"the same class ({getattr(pred, 'label', '')})")
        s = f"the {what} of P and Q, {where}, belong to {cls}"
    elif kind == "PresentVsAbsent":
        on = "Q" if getattr(pred, "on", 1) == 1 else "P"
        off = "P" if on == "Q" else "Q"
        s = f"the {what} {where} is present in {on} and absent in {off}"
    elif kind == "BothPresent":
        s = f"the {what} {where} is present in both P and Q"
    elif kind == "SequenceSuffix":
        s = f"the {what} of one of P and Q {where} end the other's"
    elif kind == "SubsequenceOf":
        s = f"the {what} of P {where} occur, in order, within Q's"
    elif kind == "TailPhonesAgree":
        # mosaic rhyme's judge (2026-10-31, M-311 F1)
        s = ("from the first vowel on, P and Q have the same sounds in "
             "order, read straight across word breaks, with an unstressed "
             "`uh` and an unstressed `ih` counting as one vowel")
    else:
        s = (f"the {what} of P and Q {where} are judged by "
             f"{getattr(pred, 'name', kind)}")
    if c.surface != "phonemic":
        s += f" ({_SURFACE_WORDS.get(c.surface, 'as ' + c.surface)})"
    if not c.required:
        s += " (reported, not required)"
    return s


_ALIGN_WORDS = {
    "anchor": "P and Q are lined up at their stressed syllables",
    "flush_left": "P and Q are lined up from their first syllables",
    "flush_right": "P and Q are lined up from their last syllables",
    "none": "P and Q are compared whole, without lining up syllables",
}

_PLACE_WORDS = {
    ("both_line_final", True): "P and Q each end their line",
    ("both_line_final", False): "P and Q do not both end their lines",
    ("a_line_final", True): "P ends its line",
    ("both_line_initial", True): "P and Q each begin their line",
    ("neither_line_final", True): "neither P nor Q ends its line",
    ("exactly_one_line_final", True): "exactly one of P and Q ends its line",
    ("different_lines", True): "N and M are different lines",
    ("adjacent_lines", True): "line M directly follows line N",
    ("across_line_break", True): ("P ends line N and Q begins line M, the "
                                  "line directly after it"),
    ("both_multiword", True): "P and Q each span more than one word",
    ("word_count_differs", True): "P and Q span different numbers of words",
    ("either_multiword", True): "P or Q, or both, spans more than one word",
    # mosaic rhyme's anchor (2026-10-31, M-311 F1, R2's ruling)
    ("mosaic_anchor", True): ("P and Q start at the first syllable pair, "
                              "counting back from the line ends, where both "
                              "syllables are stressed, and after it at least "
                              "one of P and Q has no stressed syllable"),
    # Every other placement a registry type declares (bug hunt finding 2's
    # follow-up, 2026-11-22): ~~printed as its code~~.
    ("same_line", True): "P and Q are in the same line",
    ("adjacent_stanzas", True): "Q's section comes directly after P's",
    ("at_caesura", True): "the line's pause falls between P and Q",
    ("at_lift", True): "P and Q each start on a strong beat of their line",
    ("off_beat", True): "P and Q each start off the beat",
    ("same_token", True): "P and Q are parts of one word",
    ("adjacent_tokens", True): "Q is the word right after P, in the same line",
    ("spans_overlap", True): "P and Q share at least one syllable",
    ("spans_disjoint", True): "P and Q share no syllable",
    ("a_is_split_token", True): ("P is the part of a word, split by the line "
                                 "break, that comes before the break"),
    ("b_starts_mid_word", True): "Q starts inside a word",
    ("text_order", True): "Q comes after P",
    ("different_sections", True): "N and M are in different sections",
    ("same_section", True): "N and M are in the same section",
}


def _place_clause(p):
    """-> one placement in a writer's words. Placements that carry a number
    say it; a negated placement with no sentence of its own negates the
    positive one."""
    if p.kind == "line_gap_at_most":
        return f"line M comes at most {p.args[0]} line(s) after line N"
    if p.kind == "lift_index":
        return (f"{'Q starts' if p.polarity else 'Q does not start'} on "
                f"strong beat number {p.args[0] + 1} of its line")
    if p.kind == "syllable_index_from_head":
        return (f"P {'starts' if p.polarity else 'does not start'} at "
                f"syllable {p.args[0]} of its line")
    got = _PLACE_WORDS.get((p.kind, bool(p.polarity)))
    if got is None and not p.polarity and (p.kind, True) in _PLACE_WORDS:
        got = f"it is not so that {_PLACE_WORDS[(p.kind, True)]}"
    return got or f"{'not ' if not p.polarity else ''}{p.kind}"

_IDENTITY_WORDS = {
    ("token", "Differ"): "P and Q are different words",
    ("token", "Agree"): "P and Q are the same word",
    ("morpheme_root", "Agree"): "P and Q share a root",
    ("morpheme_root", "Differ"): "P and Q have different roots",
    ("morpheme_affix", "Agree"): "P and Q share an ending (affix)",
    ("morpheme_affix", "Differ"): "P and Q have different endings (affixes)",
    ("lexeme_sequence", "Differ"): "lines N and M are made of different words",
    ("lexeme", "Differ"): "P and Q are different words",
    ("sense", "Differ"): "P and Q carry different meanings",
    # Stage 4 (2026-11-16): incremental repetition's one-word rule. The
    # second and third sentences follow from the first and are said once,
    # here in the rule clause, so the brief never needs its own copy.
    ("token", "OneTokenDiffers"): (
        "lines N and M have the same number of words and differ in exactly "
        "one word. An added or dropped word is not one changed word. In a "
        "group of 3 or more lines, every line changes the same word place, "
        "each with a different word"),
}


_UNMATCHED_WORDS = {
    "forbid": "neither P nor Q runs on past the lined-up part",
    "require_a": ("P runs on with one or more syllables past the "
                  "lined-up part, and Q does not"),
    "require_b": ("Q runs on with one or more syllables past the "
                  "lined-up part, and P does not"),
}


def _identity_clause(i):
    return _IDENTITY_WORDS.get((i.level, type(i.predicate).__name__),
                               f"{i.level} {type(i.predicate).__name__}")


def failed_clauses(sch, parts):
    """-> the rule's own clause, as `type_rule` words it for the brief, for
    each part `relations.pair_failed_parts` names: what the grader says back
    to a writer whose pair the rule refused."""
    out = []
    for part in parts:
        if part[0] == "channel":
            out.append(_channel_clause(sch.channels[part[1]]))
        elif part[0] == "unmatched":
            out.append(_UNMATCHED_WORDS[sch.unmatched])
        elif part[0] == "identity":
            out.append(_identity_clause(sch.identity[part[1]]))
    return out


def type_rule(sch):
    """-> the clauses of one type's rule, generated from its formal fields.
    Variables: N and M are two lines of the group (N first), P the bound
    span on line N, Q the bound span on line M."""
    out = [_span_words(sch.spans[0], "P"), _span_words(sch.spans[-1], "Q"),
           _ALIGN_WORDS.get(sch.align, f"P and Q are aligned by {sch.align}")]
    out += [_channel_clause(c) for c in sch.channels or ()]
    out += [_UNMATCHED_WORDS[sch.unmatched]] if sch.unmatched != "exclude" else []
    out += [_place_clause(p) for p in sch.placement or ()]
    for i in sch.identity or ():
        out.append(_identity_clause(i))
    fig = sch.figure
    if fig.canonical_quantifier() == "forall":
        out.append("this holds for every two lines of the group"
                   + (", and the group is a whole section"
                      if fig.frame == "stanza" else ""))
    out += [_requires_clause(r) for r in sch.requires or ()]
    # One clause once: a token channel and a token identity rule can now say
    # the same sentence ("P and Q are the same word").
    return list(dict.fromkeys(out))


# The coarse classes' clauses (`class_rule`). Each is what
# `lyric_harness.score` adds the class for, read over every reading
# `lyric_harness.line_anchors` takes (`best_score` keeps a class any reading
# pair earns), under the default `Declaration`; `test_plan.py` §F2b holds
# every clause against the grader over word pairs drawn by seed, and holds
# the vowel licences named here to the declaration's own.
_CLASS_READ = ("P and Q are each read from a syllable with any stress to the "
               "end: at a line's end, to the end of the line, starting in its "
               "last word or an earlier one; at a word inside the line, to "
               "the end of that word; both readings have the same number of "
               "syllables")
_CLASS_NOT_PROMOTED = ("a last syllable that counts as stressed only because "
                       "it ends the line does not start a reading")
_CLASS_VOWELS = ("P and Q have the same vowel sound at every syllable read, "
                 "an unstressed `uh` and an unstressed `ih` counting as one "
                 "vowel, and so do `ih` and `ee` before an `r`")
_CLASS_AFTER = ("P and Q have the same sounds after the first vowel, to the "
                "end: each consonant sound after a vowel, and each consonant "
                "sound that opens a later syllable")

#: THE FIVE COARSE CLASSES, each with a plain name and its whole rule (bug
#: hunt finding 2's follow-up, 2026-11-22). ~~"P and Q stand in the declared
#: relation class:RHYME"~~: a sentence that stated no rule and printed an
#: internal name, so a writer could send a pair the grader refuses
#: (light/lightly, a promoted final) with nothing in the row against it.
#: The names are not the registry's type names: `assonance` and
#: `consonance` are registry types with rules of their own.
_CLASS_RULES = {
    "RHYME": ("rhyme", [
        _CLASS_READ, _CLASS_NOT_PROMOTED, _CLASS_VOWELS, _CLASS_AFTER,
        "the same word twice also counts"]),
    "RIME_RICHE": ("same-sound rhyme", [
        "P and Q are different words", _CLASS_READ, _CLASS_NOT_PROMOTED,
        "P and Q have exactly the same sounds at every syllable read, the "
        "consonant sound(s) before each vowel included, and no vowel counts "
        "as another"]),
    "PROMOTED_RHYME": ("rhyme on a line's last syllable", [
        "at least one of P and Q is the last syllable of its line alone: an "
        "unstressed syllable that counts as stressed because it ends the "
        "line and follows a stressed one",
        "the other is the last syllable of its own line, which is stressed "
        "or counts as stressed the same way",
        "the two syllables have the same vowel sound, an unstressed `uh` and "
        "an unstressed `ih` counting as one vowel, and so do `ih` and `ee` "
        "before an `r`, and the same consonant sound(s) after it"]),
    "ASSONANCE": ("vowel match", [
        _CLASS_READ, _CLASS_NOT_PROMOTED, _CLASS_VOWELS,
        "the consonant sounds may differ"]),
    "CONSONANCE": ("consonant match", [
        _CLASS_READ, _CLASS_NOT_PROMOTED,
        "P and Q have the same consonant sound(s) after each vowel, and the "
        "same consonant sound(s) opening each later syllable",
        "at least one consonant sound is there to compare",
        "the vowels may differ"]),
}


def class_rule(name):
    """-> (plain name, [clauses]) of one coarse class relation, named
    'class:RHYME' or 'RHYME'. An unknown class is refused (ValueError),
    never given a default rule."""
    bare = str(name or "")
    bare = bare.split(":", 1)[1] if bare.startswith("class:") else bare
    if bare not in _CLASS_RULES:
        raise ValueError(f"no rule for class relation {name!r}: the classes "
                         f"are {', '.join(_CLASS_RULES)}")
    shown, clauses = _CLASS_RULES[bare]
    return shown, list(clauses)


def _member_words(member, token=True):
    ln, _, place = str(member).partition(".")
    if not place:
        return (f"line {ln} at its last word" if token
                else f"line {ln}")
    if place in ("end", "endword"):
        return f"line {ln} at its last word"
    if place == "head":
        return f"line {ln} at its first word"
    return f"line {ln} at word {place[1:]}"


# -------------------------------- joint satisfiability (M-79 / M-80)
#
# EVERY GATE IN THIS MODULE PASSES AND THEIR CONJUNCTION DOES NOT, which is
# the one defect under all four of `MISSING.md` M-79's findings. The meter is
# drawn from a derived cycle space, the bar holds one syllable a slot,
# the schemes are exact-uniform over completions, the placements are bounded
# by a reachable token index — and NO LAYER HOLDS THE CONJUNCTION, so a plan
# whose constraints cannot be met together is emitted, graded as legal, and
# handed to a writer who discovers it three revise rounds in.
#
# This checks the conjunction per LINE.

#: THE WORD A PLACEMENT BINDS, and the sentinel for the last one. RE-EXPORTED
#: FROM `quality/slots.py` AND NOT RE-IMPLEMENTED: that module is the one
#: place a placement name is bound to a rule, and a second answer here to
#: "which word is `headrime`?" is exactly the shape doctrine 1 names. Bound to
#: module-level names so this file reads as though they were local, which is
#: what a re-export is for.
LAST_WORD = _SL.LAST_WORD
placement_word = _SL.placement_word

#: The codes this gate can emit, DECLARED (doctrine 58 — an exclusion nobody
#: writes down is a threshold nobody wrote down). Every one is a REFUSAL and
#: not a note: a plan is the one artifact in this pipeline nobody has spent
#: any writing on yet, so refusing here costs a seed and refusing later costs
#: a draft.
#: How many words of a line the mandate never binds (M-171).
#: DERIVED, not chosen: a line whose every word is dictated by some rhyme
#: family is not a line a writer writes, so the minimal statement of "still
#: writable" is that ONE word is the writer's own. The same reserve
#: `plan_max_token` already holds one coordinate over, for the same reason.
#: Raising it is a taste claim about how much room a writer wants and would
#: need its own argument; lowering it to 0 restores the M-171 defect and is
#: what `test_plan.py`'s mutation does to prove this bound is load-bearing.
WORDS_LEFT_FREE = 1

JOINT_CODES = ("TOKEN_INDEX_UNREACHABLE",
               "WORDS_EXCEED_SPAN", "TWO_GROUPS_ONE_WORD", "NO_FREE_WORD",
               "HOOK_IN_NONRECURRING_SECTION", "GROUP_CONTRADICTS_ITSELF",
               "PLACEMENT_CONTRADICTS_SCHEMA",
               "OVERHANG_EXCEEDS_SPAN")


def line_syllable_ceiling(slots):
    """-> the most syllables a line of `slots` slots may LEGALLY carry.

    `quality/fit.py` refuses more units than slots (`SLOTS_EXCEEDED`,
    `satisfiable=False`), so a line may carry one syllable per slot, and that
    is the number every placement demand below is measured against.
    ~~The conjunction of two layers that never met ... the calibrated density
    band refuses more than its ceiling. A line may carry what BOTH admit,
    which is the smaller~~ — struck 2026-09-28: the density band is removed
    by owner ruling, so the bar is the only layer left to conjoin.

    THE OTHER DIRECTION IS NOT A FLOOR AND MUST NOT BE READ AS ONE. A line
    given MORE slots than its words need is a legitimately SLOWER line —
    `SPARSE`'s own gloss is *"fewer units than pulses"*, so slots are a
    CAPACITY and never a requirement. M-79's Finding 1 read 24 slots against a
    ceiling of 12 as a bar the writer could not legally fill and measured 78%
    of plans that way; the honest reading is that those plans are sparse and
    the unsatisfiable ones are elsewhere (see this module's own gate below).
    """
    return slots


def _overhang_bindings(schema, members):
    """-> [(line, word, extra syllables)] each member of a group under this
    schema must carry past the rhyme, at the least.

    Member order is TEXT order, as in schemes.mandate, not declaration
    order. The schema supplies the direction; placement_word supplies the
    token. ~~A pair only: "Larger groups are refused separately by
    group_satisfiable"~~ (bug hunt F21, 2026-11-21): a group of any size is
    met by a chain whose words run on strictly further line by line, so the
    member at place i of k (from 0) runs on at least i syllables past the
    rhyme (`require_b`), or k - 1 - i (`require_a`). A member that needs
    none is left out. In a pair this is the one member, one syllable.
    """
    side = _RL.overhang_member(schema)
    if side is None or len(members) < 2:
        return []
    ordered = sorted((_SL.parse_slot(str(m)) for m in members),
                     key=lambda s: s.line)
    out = []
    for i, slot in enumerate(ordered):
        extra = i if side == 2 else len(ordered) - 1 - i
        if extra:
            _, _, place = _SL.spell_slot(slot).partition(".")
            out.append((slot.line, placement_word(place or "end"), extra))
    return out


def _overhang_budget(places, overhang_words, slots):
    """(minimum syllables, ceiling, fits) for all demands on ONE line.

    `overhang_words` maps each token required to overhang to the syllables
    it must run on (`_overhang_bindings`); a plain list of tokens asks one
    each. Each required token costs at least one syllable, and each distinct
    token required to overhang costs at least that many MORE. A T4 needs the
    three preceding words too, and an end binding needs a separate final
    word. Aliases of one token never buy or charge a second syllable. This
    is a necessary lower bound, not a lexical witness or a promise of a
    writable song: longer anchors and other schemas can require additional
    material. joint_findings asks it.
    """
    if not hasattr(overhang_words, "items"):
        overhang_words = {w: 1 for w in overhang_words}
    words = {placement_word(p) for p in places}
    top = max((w for w in words if w != LAST_WORD), default=0)
    tokens = top + (1 if LAST_WORD in words else 0)
    need = tokens + sum(overhang_words.values())
    ceiling = line_syllable_ceiling(slots)
    return need, ceiling, need <= ceiling


def line_binding_ceiling(max_token):
    """-> the most DISTINCT bound spans one line may be asked for.

    A binding occupies a SPAN and distinct bindings need distinct spans, so
    the number a line can carry is bounded by its words. `max_token` is the
    highest word index this plan may name — already held under the shortest
    line's own capacity minus the final word (`plan_max_token`) — so a line
    can be asked for that many numbered words plus its last word, less the
    reserve below.
    ~~and the number it is GUARANTEED to carry is bounded by the fewest
    syllables a band-legal line may have, which is the calibrated density
    band's FLOOR~~ — struck 2026-09-28: the density band is removed by owner
    ruling, so there is no band-legal floor to guarantee against; the bound is
    the plan's own lines, the question `plan_max_token` already asks.

    ~~and the ceiling is therefore the floor itself.~~ **STRUCK 2026-08-29
    (`MISSING.md` M-171): THAT BOUND PROTECTS THE LINE'S LENGTH AND NOT THE
    WRITER'S FREEDOM, and the difference is the whole entry.** At the floor
    exactly, a five-syllable line has all five of its words bound — each to a
    different rhyme family, under a different declared relation — and a line
    whose every word is dictated is not a line anybody writes, it is a
    crossword with no free squares. The argument above is untouched and
    correct as far as it goes; it simply stops one short, because it asks
    what the line can HOLD and never what the writer has LEFT.

    MEASURED BEFORE IT WAS CHANGED, 121 seeds / 4,482 lines, every figure
    through this module's own functions: mean 2.91 bindings per line, max 5
    in 120 of the 121 seeds, **15.9% of all lines bound at or above the
    floor** (at least one such line in 120 of 121 seeds) and **1.2% with no
    free word even at their own grid's ceiling**. Seed 88291 — the plan
    behind flash-battery round 10, which parked with 20 of its 23 lines
    unresolved after four rounds and again after eight — draws line 6 as five
    bindings on a FIVE-slot line: zero free words at the line's longest legal
    form. The loop was not slow there and the writer was not lazy; the
    mandate was unwritable and nothing in the tree could say so.

    SO THE RESERVE IS ONE WORD, and it is derived rather than chosen: the
    minimal statement of "a line the writer still writes" is that at least
    one word is theirs. It is also this module's own existing idiom —
    `plan_max_token` already holds `min(caps) - 1` so a placement never names
    a word past what the shortest line can reach — and the same reasoning one
    coordinate over. NOT a retuned threshold (doctrine 58 is not engaged):
    the band floor is a calibrated fact about SYLLABLES and was being used to
    bound a count of BOUND WORDS, which is M-81(B)'s defect exactly — the
    coordinate was in the wrong unit, and a unit error is repaired, not
    recalibrated.

    NOT `joint_findings`' PER-LINE CEILING. That gate asks what THIS line's
    own grid admits at its declared duration; this asks what the plan's
    SHORTEST line admits, so the planner volunteers against the tighter one
    and the gate refuses only the arithmetically impossible.

    COUNTED IN WORDS, not in placement names: `end` and `endword` are one
    word between them and so are `head`, `headrime` and `T1` (M-80).

    EXTRACTED 2026-08-24 (`MISSING.md` M-107). It was spelled inline in the
    web pass, so the END-RHYME pass added beside it did not consult it and
    pushed a line to SIX bindings against a floor of five — caught by
    `test_plan.py`'s own participation check, which is exactly the shape a
    second spelling of one bound produces (doctrine 1).
    """
    return max(1, min(len({placement_word(p) for p in _PLACE_POOL(max_token)}),
                      max_token + 1 - WORDS_LEFT_FREE))


def plan_max_token(plan):
    """-> the highest token index this plan's lines are asked for.

    The same derivation `make_plan` makes, read off the plan so a pure
    function of the emitted dict can ask the same question: the longest real
    sung line (`longest_line_words`), held under the tightest line's syllable
    ceiling so a placement never names a word past what the shortest line can
    reach.

    REPINNED 2026-11-23 (owner's ruling: the per-line word cap comes out, and
    a tied word may be named up to the longest real line). ~~the floor's own
    measured tokens-per-line FLOOR~~, 7 words, no longer bounds it.
    """
    sub = plan["subdivision"]
    caps = [line_syllable_ceiling(float(s["duration"]) * sub)
            for s in plan["line_slots"]] or [1]
    return max(1, min(longest_line_words(), int(min(caps)) - 1))


def bound_token_share(plan):
    """-> per section instance, in plan order: {"section", "function",
    "bound", "capacity", "share"} — how much of the section's token capacity
    the mandate has already spoken for (`MISSING.md` M-112).

    THE NUMBER A SESSION HAD BEEN COMPUTING BY HAND, which is the
    private-instrument shape standing rule 3 exists to end: the series'
    third song cleared every gate and the panel rejected its chorus, and
    the coordinate that separated that chorus from the rest — 23 of ~31
    sung tokens bound, against a song mean of 2.6 bound members a line —
    was derivable from the plan and disclosed by nothing.

    NUMERATOR: distinct bound WORDS per line, summed over the section —
    `bound_placements` is the one reading of `plan["groups"]` and
    `placement_word` is the one word-key (M-80: `end` and `endword` are one
    word, `head`/`headrime`/`T1` are one word). Returns are NOT counted: a
    verbatim return fixes whole LINES, a different constraint, and summing
    the two would hide which layer is heavy (doctrine 79).

    DENOMINATOR: the section's token CAPACITY — each line's
    `line_syllable_ceiling` over its own slots, summed — because a binding
    occupies a token and the ceiling is the most tokens the line may
    legally carry.

    A DISCLOSURE, NOT A GATE, and deliberately so: a ceiling needs a
    calibration, the corpus carries no mandates, and the honest route
    (recovered covers, then the share's distribution, stated as an FPR —
    doctrine 22) is a preregistration this function does not presume.
    Density is measured NOT sufficient to stand in for it (panel run 2:
    ranks 2-5 equally dense and passed), so nothing here refuses.
    """
    at = bound_placements(plan)
    sub = plan["subdivision"]
    order, per = [], {}
    for s in plan["line_slots"]:
        if s["section"] not in per:
            order.append(s["section"])
            per[s["section"]] = (s["function"], [])
        per[s["section"]][1].append(s)
    out = []
    for name in order:
        fn, ss = per[name]
        bound = sum(len({placement_word(p) for p in at.get(s["line"], [])})
                    for s in ss)
        cap = sum(int(line_syllable_ceiling(float(s["duration"]) * sub))
                  for s in ss)
        out.append({"section": name, "function": fn, "bound": bound,
                    "capacity": cap,
                    "share": round(bound / cap, 4) if cap else 0.0})
    return out


def bound_share_rows(shares):
    """-> the rows the `plan` verb prints under BOUND, from
    `bound_token_share`'s list, in plan order.

    SAID ONCE (2026-11-30, the owner's answer 11, "so every setting fits";
    Refs #913). A section whose bound words and capacity are those of the
    first section of its kind has no row of its own: one row after the
    table names every such section and the section it is the same as
    ("VERSE2 to VERSE50: the same as VERSE1"). A song of 100 sections
    printed the same two rows 49 times more each. A section that differs
    from its kind's first keeps its own row, so every number is still
    printed and every section is still named."""
    own = lambda sh: (f"    {sh['section']:<12} {sh['bound']:>3} of "
                      f"{sh['capacity']:>3}  ({sh['share']:.2f})")
    return said_once_rows(shares, lambda sh: sh["section"],
                          lambda sh: (sh["bound"], sh["capacity"]), own,
                          "    ")



def scheme_text(sch):
    """-> what the `plan` verb prints after "SCHEME <section>: " for one
    section's drawn scheme (`choices["schemes"]`)."""
    note = ("with a mandated pair" if len(set(sch["rgs"])) < sch["lines"]
            else "(a one-line section mandates no pair)" if sch["lines"] == 1
            else "(no pair within this section)")
    return (f"{sch['lines']} line(s), rgs {tuple(sch['rgs'])} -- one of "
            f"{sch['chosen_from']} {note}")


def scheme_rows(schemes):
    """-> the SCHEME rows the `plan` verb prints, from `choices["schemes"]`,
    in plan order.

    SAID ONCE PER KIND (2026-11-30, the owner's ruling on #913: "the
    header's SCHEME rows said once per kind: yes, same shape as the bound
    rows"). A section whose scheme row says, after its name, exactly what
    the first section of its kind's says has no row of its own: one row
    after the others names every such section and the section it is the
    same as ("SCHEME VERSE2 to VERSE50: the same as VERSE1"), where that
    row takes fewer characters than the rows it names (`said_once_rows`).
    A section that differs keeps its own row."""
    items = list(schemes.items())
    return said_once_rows(items, lambda it: it[0], lambda it: scheme_text(it[1]),
                          lambda it: f"  SCHEME {it[0]}: {scheme_text(it[1])}",
                          "  SCHEME ")

def said_once_rows(items, name_of, value_of, row_of, indent):
    """-> the rows of a table in which an item whose value is the first
    item's of its kind ("VERSE2" is a VERSE, "VERSE1" its first) has no row
    of its own: one row after the table names every such item of a kind
    and the item it is the same as ("VERSE2 to VERSE50: the same as
    VERSE1"), `indent` before it. An item that differs keeps its row.

    SHORTER ONLY (2026-11-30, the owner's ruling on #913: "Each said-once
    row is used only where it makes that brief shorter"): a kind's row is
    used only where it takes fewer characters than the rows it names, and
    otherwise those rows print as they are."""
    first, same, rows = {}, {}, []
    for item in items:
        named = re.fullmatch(r"([A-Z_]+)(\d+)", name_of(item))
        if named and named.group(1) in first and first[named.group(1)][1] == value_of(item):
            same.setdefault(named.group(1), []).append((int(named.group(2)), item))
            continue
        if named:
            first.setdefault(named.group(1), (name_of(item), value_of(item)))
        rows.append((item, row_of(item)))
    for kind, members in same.items():
        numbers = [n for n, _item in members]
        runs, start = [], numbers[0]
        for prev, here in zip(numbers, numbers[1:] + [None]):
            if here != prev + 1:
                runs.append((start, prev))
                start = here
        names = ", ".join(
            f"{kind}{lo}" if lo == hi else
            f"{kind}{lo}, {kind}{hi}" if hi == lo + 1 else
            f"{kind}{lo} to {kind}{hi}" for lo, hi in runs)
        row = f"{indent}{names}: the same as {first[kind][0]}"
        if len(row) + 1 < sum(len(row_of(item)) + 1 for _n, item in members):
            rows.append((None, row))
        else:
            # Each back in its place in the table, as it would print.
            rows += [(item, row_of(item)) for _n, item in members]
    place = {id(item): k for k, item in enumerate(items)}
    table = sorted((x for x in rows if x[0] is not None), key=lambda x: place[id(x[0])])
    return [r for _it, r in table] + [r for it, r in rows if it is None]


def bound_placements(plan):
    """-> {line: [placement, ...]} — every placement each line already binds.

    THE ONE READING OF `plan["groups"]` AS A PER-LINE MAP. `joint_findings`
    parsed this inline and `end_rhyme_groups` needs exactly the same answer,
    so it is a function rather than a second parse (doctrine 1): the pass that
    ADDS a binding and the gate that REFUSES one have to agree about what is
    already bound, and two spellings of "which words does this line carry" is
    how they stop agreeing.

    A member with no `.placement` is the DEFAULT SLOT — the end of the line —
    which is what a bare line number has always meant.
    """
    at = {}
    for line, place, _group in _bound_members(plan):
        at.setdefault(line, []).append(place)
    return at


def _bound_members(plan):
    """-> [(line, placement, group index)], every member of `plan["groups"]`
    in order. The one parse `bound_placements` and `joint_findings` share;
    the group index is what tells two groups on one word from one group
    reaching the same word twice."""
    out = []
    for gi, group in enumerate(str(plan.get("groups") or "").split(";")):
        for member in group.split(","):
            member = member.strip()
            if not member:
                continue
            num, _, place = member.partition(".")
            out.append((int(num), place or "end", gi))
    return out


def return_roots(plan):
    """-> {line: first line of its return class} for every line a declared
    verbatim return copies. A copy's words ARE its first line's words, so a
    binding on the copy is a binding on that first line's words."""
    roots = {}
    for row in str(plan.get("returns") or "").split(";"):
        members = sorted(int(x) for x in row.split(",") if x.strip())
        for line in members[1:]:
            roots[line] = members[0]
    # A copy of a copy reaches the first line.
    for line in list(roots):
        while roots[line] in roots:
            roots[line] = roots[roots[line]]
    return roots


def end_rhyme_groups(plan):
    """NOT CALLED BY THE PLANNER SINCE 2026-10-27 (D3: only the drawn type's
    positions are bound, with no extra obligations); kept as a reading.

    -> ([[line, ...]], disclosure) — END-bound groups realising each sung
    section's OWN declared scheme at the line ends, wherever the end is free.

    THE OWNER'S ASK, 2026-08-24: *"would it not be possible to take what we
    have and add a step at the end that adds rhymes to the end of the lines in
    order to follow the respective forms of the sections in a way that is
    derived from how the sections line up in our structure of the song as a
    whole for coherence?"* — and, in the same sitting and about the same
    subject, the refusal that bounds it: *"no, end should not be uniform, you
    misunderstood ... do not fuck up what we've already built."*

    SO THIS IS ADDITIVE AND NOTHING ELSE. `_place_group`'s uniform draw over
    the placement vocabulary is untouched: `end` is still one placement among
    the ones this harness can grade, drawn at the rate M-71 measured, and this
    pass never removes, re-places or re-weights a binding that draw produced.
    What it adds is a SECOND realisation of a scheme the plan has ALREADY
    DRAWN — at the ends — which is why it needs no new dice and consumes no
    seed entropy.

    IT IS A PURE FUNCTION OF THE EMITTED PLAN, like `joint_findings`, and for
    the same two reasons: it can be run against a hand-written plan on the
    same terms, and `make_plan`'s own draw cannot be what makes it work. Every
    coordinate it reads is one the plan already discloses —
    `choices["schemes"][fn]["rgs"]`, `line_slots`, `returns`, `groups`,
    `subdivision`.

    WHAT "THE RESPECTIVE FORMS OF THE SECTIONS" RESOLVES TO. Each sung
    function carries ONE drawn RGS code, so every instance of that function
    already has the same scheme SHAPE — the cross-section coherence the ask
    names is a property the planner has, not one this pass has to invent, and
    inventing a binding BETWEEN instances would be this pass deciding that two
    verses share their rhymes, which most songs do not. What is added is
    within-section: the block structure the section's own code declares,
    written at the ends where the ends are free.

    A LATER INSTANCE OF A VERBATIM RETURNER IS SKIPPED, and it is skipped by
    reading `returns` rather than by naming a function. Those lines must be
    the EARLIER LINE word for word, so a rhyme group on them declares a
    requirement about words that are already fixed — and the earlier instance
    carries the identical constraint by being the identical words, which is
    `joint_findings`' own argument for reading `groups` and not `returns`.

    THREE COUNTS, NEVER SUMMED (doctrine 79), and the last two are different
    refusals: `added` is groups emitted; `blocked` is blocks where the
    placement draw had already spent an end, which is a fact about that draw;
    `narrow` is blocks whose lines cannot carry one more distinct span — the
    participation ceiling or the line's own grid — which is a fact about the
    meter. Summing them would report a crowded line and
    a spent placement as one thing, and they are closed by different repairs.
    """
    schemes = (plan.get("choices") or {}).get("schemes") or {}
    at = bound_placements(plan)
    sub = plan["subdivision"]
    span = {s["line"]: float(s["duration"]) * sub
            for s in plan["line_slots"]}
    # THE LINES A DECLARED RETURN PINS — the LATER member of each pair.
    pinned = set()
    for cls in str(plan.get("returns") or "").split(";"):
        mem = [int(x) for x in cls.split(",") if x.strip()]
        pinned.update(mem[1:])

    ceiling = line_binding_ceiling(plan_max_token(plan))

    def _free_end(ln):
        """Can this line take an END binding it does not already carry?"""
        places = at.get(ln, [])
        words = [placement_word(p) for p in places]
        if LAST_WORD in words:
            return False
        # THE PARTICIPATION CEILING, and skipping it was this pass's own
        # first defect. A line already carrying every span the plan's
        # shortest line can hold cannot take another, whatever its own grid
        # admits — see `line_binding_ceiling`.
        if len(set(words)) >= ceiling:
            return False
        # THE SAME ARITHMETIC `joint_findings` REFUSES ON, asked BEFORE the
        # binding is proposed rather than after it is emitted. The last word
        # must be a different word from every numbered one, so a line already
        # naming word `top` needs `top + 1` distinct words to take an end too.
        indices = [w for w in words if w != LAST_WORD]
        top = max(indices) if indices else 0
        return max(1, top + 1) <= line_syllable_ceiling(span.get(ln, 0))

    # SECTION INSTANCES IN ORDER, keyed on the instance NAME, because the
    # scheme applies to each instance's own lines and two instances of one
    # function are two sections.
    order, per = [], {}
    for s in plan["line_slots"]:
        if s["section"] not in per:
            order.append(s["section"])
            per[s["section"]] = (s["function"], [])
        per[s["section"]][1].append(s["line"])

    out = []
    added = blocked = narrow = 0
    for name in order:
        fn, lines = per[name]
        code = (schemes.get(name) or schemes.get(fn) or {}).get("rgs") or ()
        if len(lines) < 2 or len(code) != len(lines):
            continue
        if any(ln in pinned for ln in lines):
            continue
        blocks = {}
        for b, ln in zip(code, lines):
            blocks.setdefault(b, []).append(ln)
        for _b, block in sorted(blocks.items()):
            if len(block) < 2:
                continue
            room = [ln for ln in block if _free_end(ln)]
            if len(room) < 2:
                # WHICH REFUSAL, named apart. A block whose members are all
                # crowded is a meter fact; one whose ends are already spoken
                # for is a fact about the placement draw.
                if any(LAST_WORD in [placement_word(p)
                                     for p in at.get(ln, [])]
                       for ln in block):
                    blocked += 1
                else:
                    narrow += 1
                continue
            out.append([str(ln) for ln in room])
            for ln in room:
                at.setdefault(ln, []).append("end")
            added += 1
    return out, {"added": added, "blocked": blocked, "narrow": narrow,
                 # WHICH GROUPS THIS PASS PUT THERE, and it is a disclosure
                 # rather than bookkeeping. The web pass can draw a group
                 # whose members all land on `end`, so an all-end group in
                 # the emitted plan is NOT evidence this pass produced it —
                 # MEASURED at 3 of 225 on 60 seeds. Without this a reader
                 # (and a check) can only guess which provenance a group has,
                 # and guessing is what the whole `choices` block exists to
                 # end.
                 "groups": [",".join(g) for g in out]}


def joint_findings(plan):
    """-> [(code, line, detail)] every per-line CONJUNCTION this plan asks for
    and cannot get.

    A PURE FUNCTION OF THE EMITTED PLAN, so it checks a hand-written one on
    the same terms as a generated one and so `make_plan`'s own draw cannot be
    what makes it pass. `make_plan` calls it on the finished dict and REFUSES
    on any finding; the generator is separately arranged to satisfy it by
    construction, which is what makes a mutation the only way to fire it.

    THE CAUSES ARE REPORTED APART AND NEVER SUMMED (doctrine 79). They
    ask different things of whoever closes them: ~~the first is a meter that
    left no room after its own pickup~~ (`SPAN_BELOW_DENSITY_FLOOR`, removed
    2026-09-28 with the density band it measured against — every drawn line
    holds at least one syllable), a placement reaching past what the line can
    hold is two more, and two declared rhyme groups landing on ONE word is
    not an arithmetic impossibility at all but the joint question
    `joint_field` answers WITH WORDS, and a plan has none.

    M-79 also checks M-171's existing free-word reserve on the emitted plan.
    This is a declared writing constraint, not a proof that fully bound words
    cannot form a sentence. It uses this line's own maximum capacity, not the
    sampler's more conservative band-floor cap. A clear result is necessary,
    not sufficient, for lexical or grammatical writability.

    IT READS EACH RETURN COPY AS ITS FIRST LINE (bug hunt F23, 2026-11-21).
    ~~"It reads `groups` and not `returns` ... `make_plan` emits groups for a
    returning function's FIRST instance only"~~: that did not hold. A copy
    can carry a group of its own (seed 12 verse-chorus: line 99, the copy of
    line 80, ends in a group line 80's ending is not in), and then one word
    the writer writes once answers two groups while this gate saw two lines.
    A copy's words ARE its first line's words, so every binding on a copy is
    checked on the first line, against the smallest span any line of the
    class has, since the same words must fit every copy. Two members of ONE
    group on the same word are one obligation (a word may rhyme with
    itself), not two groups.
    """
    sub = plan["subdivision"]
    roots = return_roots(plan)
    span = {}
    for s in plan["line_slots"]:
        root = roots.get(s["line"], s["line"])
        slots = float(s["duration"]) * sub
        span[root] = min(slots, span.get(root, slots))
    copied = {}
    for line, root in roots.items():
        copied.setdefault(root, []).append(line)
    # What each line binds is `bound_placements`'s answer, the one reading
    # the passes that add a binding share; which GROUP binds it comes from
    # the same parse.
    at, group_of = {}, {}
    for line, places in bound_placements(plan).items():
        at.setdefault(roots.get(line, line), []).extend(places)
    for line, place, gi in _bound_members(plan):
        group_of.setdefault((roots.get(line, line), placement_word(place)),
                            set()).add(gi)

    out = []
    for ln in sorted(span):
        slots = span[ln]
        ceiling = line_syllable_ceiling(slots)
        places = at.get(ln, [])
        words = [placement_word(p) for p in places]
        landed = {}
        for place, word in zip(places, words):
            landed.setdefault(word, []).append(place)
        for word in sorted(landed, key=str):
            names = landed[word]
            if len(group_of.get((ln, word), ())) > 1:
                where = ("the last word" if word == LAST_WORD
                         else f"word {word}")
                out.append((
                    "TWO_GROUPS_ONE_WORD", ln,
                    f"{len(group_of[(ln, word)])} declared groups bind "
                    f"{where} of this line"
                    + ("" if not copied.get(ln) else
                       f" or of its verbatim cop"
                       f"{'y' if len(copied[ln]) == 1 else 'ies'} (line "
                       f"{', '.join(map(str, sorted(copied[ln])))})")
                    + f" ({', '.join(sorted(names))}). Whether one word "
                    f"answers every family at once is `joint_field`'s "
                    f"question and it needs WORDS; a plan has none, so this "
                    f"is volunteered homework nobody has checked."))
        indices = [w for w in words if w != LAST_WORD]
        top = max(indices) if indices else 0
        if top > ceiling:
            out.append((
                "TOKEN_INDEX_UNREACHABLE", ln,
                f"a placement names word {top} of a line that may carry at "
                f"most {ceiling:g} syllable(s) — {slots:g} slot(s) — and a "
                f"line has no more words than syllables."))
            continue
        need = top
        if LAST_WORD in words:
            # The last word must be a DIFFERENT word from every numbered one,
            # or the two groups meet on it — the collision above, arrived at
            # by arithmetic instead of by name.
            need = max(1, top + 1 if top else 1)
        if need > ceiling:
            out.append((
                "WORDS_EXCEED_SPAN", ln,
                f"the placements on this line need {need} distinct words and "
                f"the line may carry at most {ceiling:g} syllable(s) "
                f"({slots:g} slot(s)); a word is at least one syllable."))
        else:
            # Positions are individually reachable and distinct words fit;
            # their conjunction can still leave no word for the writer.
            # Count word identities, not placement aliases (M-80). A fraction
            # of a slot cannot hold another word. A copy's bindings are
            # counted on its first line (F23). ~~Returns add no new word
            # bindings.~~
            bound = len(set(words))
            capacity = math.floor(ceiling)
            if bound + WORDS_LEFT_FREE > capacity:
                out.append((
                    "NO_FREE_WORD", ln,
                    f"{bound} distinct words are bound in a line that may "
                    f"carry at most {capacity} words ({slots:g} slot(s)). "
                    f"The declared reserve is {WORDS_LEFT_FREE} free "
                    f"word(s); no line within the bar can keep it."))

    # THE FIFTH CAUSE, and it is not per-word at all — it is the one
    # conjunction on this list a writer cannot answer BY WRITING (2026-08-23,
    # `MISSING.md` M-84). A hook slot is legal; a pattern drawing its section
    # once is legal; together they declare a hook in a section that never
    # comes back, and `grid.HOOK_DOES_NOT_RECUR` — a FLAG since the owner's
    # ruling — then charges the draft for it. (2026-11-18: under a plan the
    # grader withholds that flag only where a return class holds the hook
    # line, `Reviser._function_findings`; a section drawn once has no such
    # class, so the flag is still what this shape would draw.) No choice of
    # words makes a section recur, so this must be refused where it is
    # DECIDABLE, which is here. The line reported is the slot itself, so the
    # refusal names the position the plan was about to hand over.
    hook = plan.get("hook_slot")
    if hook:
        fn = next((s["function"] for s in plan["line_slots"]
                   if s["line"] == hook), "")
        n = sum(1 for s in plan["sections"] if s["function"] == fn)
        if n < 2:
            out.append((
                "HOOK_IN_NONRECURRING_SECTION", hook,
                f"the hook is declared at line {hook}, in {fn!r}, and this "
                f"plan draws {fn!r} {n} time(s) — a hook is defined by "
                f"RETURN, so this asks the writer for something no choice of "
                f"words can supply. Declare no hook instead (doctrine 20: "
                f"the plan says WHY in `hook_slot_refused`)."))

    # THE SIXTH CAUSE, and it is the only one that is not about a LINE at all
    # — it is a group contradicting ITSELF (2026-08-30, `MISSING.md` M-174).
    # A schema demanding an overhang (`unmatched` require_a/require_b —
    # semirhyme is the drawable one) imposes an ORDER on its members: every
    # pair wants its later member to overhang and its earlier member not to.
    # ~~On three members or more the middle one is asked for both at once,
    # and it is one word, so C(k-1, 2) of the pairs fail whatever anybody
    # writes.~~ WRONG, bug hunt F21 (2026-11-21): each overhang is against
    # one partner, so the words can run on further line by line. What stops
    # a group is the dictionary: a chain needs as many different run-on
    # lengths as it has members (`relations.unsatisfiable_pairs`), and
    # `relations.OVERHANG_CHAIN_CAP` (5) is how many the owner allows.
    # Reported on the group's FIRST line because a group is not a line and
    # the finding has to hang somewhere a reader can find it; the detail
    # names every member, since the impossibility is a fact about the set.
    _rel = plan.get("relations") or {}
    _groups = [g for g in str(plan.get("groups") or "").split(";") if g.strip()]
    _placed_by_planner = {
        r.get("group") for r in ((plan.get("choices") or {}).get(
            "relations") or {}).get("groups") or ()}
    _overhangs = {}
    for _gi, _g in enumerate(_groups):
        _name = _rel.get(SC.label((_gi,))) or plan.get("relation") or ""
        if not _name.startswith("schema:"):
            continue
        _s = _RL.REGISTRY.get(_name.split(":", 1)[1])
        if _s is None:
            continue
        _mem = [m.strip() for m in _g.split(",") if m.strip()]
        for _ln, _word, _extra in _overhang_bindings(_s, _mem):
            # A copy's words are its first line's (F23): `span` and `at` are
            # keyed by that first line.
            _ln = roots.get(_ln, _ln)
            _row = _overhangs.setdefault(_ln, {}).setdefault(
                _word, {"labels": [], "extra": 0})
            _row["labels"].append(SC.label((_gi,)))
            _row["extra"] = max(_row["extra"], _extra)
        # ~~IDENTITY_AT_TWO_LINE_ENDS~~ -- RETIRED 2026-11-20. Its premise
        # was that `floor.REPEAT_IN_VERSE` charges identical end words as a
        # FLAG; the owner ruled that a word may rhyme with itself, and that
        # finding is a note now, so a group whose identity rule puts the same
        # word at two line ends is writable.
        # THE EIGHTH CAUSE, and it is the one that trapped a real song
        # (2026-09-03, `MISSING.md` M-206). A group whose members ALL sit at
        # DEFAULT slots is judged by the INSTANCES route, and that route
        # enforces `schema.placement` — so a schema whose placement rule two
        # LINE ENDS cannot satisfy is unwritable there whatever anybody
        # writes. A group binding a DECLARED token is judged by the pair
        # route instead, which strips `placement` on purpose (the writer
        # naming the slot IS the override), so the question is asked here
        # only of the all-default case — the exact complement of the
        # `pair_bindable` condition one screen up.
        # A type whose spans are not token-shaped (a searched run, a whole
        # line, a syllable index) is judged at its own loci, where a bare
        # line number names the line and not its last word (D3).
        # AND THE DECLARED-WORD CASE (2026-10-27, D3). The planner binds a
        # type's line-final member as `N.endword` (`fit_type`), and the pair
        # route that judges declared words strips `placement`, so nothing at
        # grade time checks that the places the PLAN chose meet the type's
        # placement rule: the plan must, by construction. This asks the same
        # predicate the draw asks (`_bindable_at`) of the places the plan
        # carries, so a draw that ever placed a type where its own rule
        # forbids is refused here rather than shipped.
        # Asked only of groups the PLANNER placed (recorded in
        # `choices.relations.groups`): a writer who names a slot by hand
        # overrides the placement rule, as the comment below says.
        _pos = [_position_of(_m5) for _m5 in _mem]
        if (SC.label((_gi,)) in _placed_by_planner
                and not all(_SL.is_default_spelling(_m4) for _m4 in _mem)
                and None not in _pos and _RL.pair_bindable(_s)
                and not all(_bindable_at(_s.name, _pos[_i], _pos[_j])
                            for _i in range(len(_pos))
                            for _j in range(_i + 1, len(_pos)))):
            _pl = ", ".join(
                "%s%s" % ("NOT " if not _p.polarity else "", _p.kind)
                for _p in _s.placement
                if _p.kind in _RL.POSITION_PLACEMENT_KINDS)
            out.append((
                "PLACEMENT_CONTRADICTS_SCHEMA",
                min(int(str(m).split(".", 1)[0]) for m in _mem),
                f"group {SC.label((_gi,))} declares {_name!r} over "
                f"{len(_mem)} declared word(s) ({', '.join(_mem)}). That "
                f"schema's own placement rule is {_pl!r}, which those places "
                f"cannot satisfy, and a group of declared words is judged "
                f"without its placement rule, so the plan must place it where "
                f"the rule holds: declare `groups` with the places the type "
                f"allows, on lyric_check, or on lyric_revise for a pasted "
                f"song."))
        elif not all(_SL.is_default_spelling(_m4) for _m4 in _mem):
            pass
        elif not all(_r.locus in _TOKEN_LOCI
                     for _r in (_s.spans[0], _s.spans[-1])):
            pass
        elif not _RL.placement_bindable(_s, ("end", "end")):
            _pl = ", ".join(
                "%s%s" % ("NOT " if not _p.polarity else "", _p.kind)
                for _p in _s.placement
                if _p.kind in _RL.POSITION_PLACEMENT_KINDS)
            out.append((
                "PLACEMENT_CONTRADICTS_SCHEMA",
                min(int(str(m).split(".", 1)[0]) for m in _mem),
                f"group {SC.label((_gi,))} declares {_name!r} over "
                f"{len(_mem)} members ({', '.join(_mem)}), every one of them "
                f"at the DEFAULT slot — the line's last word. That schema's "
                f"own placement rule is {_pl!r}, which a pair of line ENDS "
                f"cannot satisfy at any line length in any vocabulary, and "
                f"an all-default group is judged by the instances route, "
                f"which enforces it. No choice of words closes this group. "
                f"The figure is not refused: declare the placements its own "
                f"definition needs in `groups` ({_mem[0]}.T2,...), on "
                f"lyric_check, or on lyric_revise for a pasted song, and the "
                f"declared-token route judges it at the slots you named."))
        _cap = _RL.OVERHANG_CHAIN_CAP
        _n_bad = _RL.unsatisfiable_pairs(_s, len(_mem))
        if not _n_bad:
            continue
        _ln0 = min(int(str(m).split(".", 1)[0]) for m in _mem)
        # ~~"each middle member must overhang the one before it and not
        # overhang the one after — one word, two opposite demands"~~
        # (bug hunt F21): the limit is the dictionary's, not the group's.
        out.append((
            "GROUP_CONTRADICTS_ITSELF", _ln0,
            f"group {SC.label((_gi,))} declares {_name!r} over {len(_mem)} "
            f"members ({', '.join(_mem)}), and that type asks each later "
            f"member to run on past the rhyme "
            f"{'further' if _RL.overhang_member(_s) == 2 else 'less far'} "
            f"than every earlier one. A word runs on at most {_cap - 1} "
            f"syllables past its last stressed syllable, so at most {_cap} "
            f"members can each run on a different amount, and {_n_bad} of "
            f"the {len(_mem) * (len(_mem) - 1) // 2} pairs fail whatever "
            f"anybody writes. A smaller group meets it."))
    for _ln, _words in sorted(_overhangs.items()):
        _need, _ceiling, _fits = _overhang_budget(
            at.get(_ln, []), {w: d["extra"] for w, d in _words.items()},
            span.get(_ln, 0))
        if not _fits:
            _labels = sorted({label for d in _words.values()
                              for label in d["labels"]})
            out.append((
                "OVERHANG_EXCEEDS_SPAN", _ln,
                f"group(s) {', '.join(_labels)} require "
                f"{sum(d['extra'] for d in _words.values())} extra "
                f"syllable(s) on {len(_words)} distinct bound word(s). "
                f"Together with "
                f"this line's other placements they need at least {_need} "
                f"syllables, but its grid permits at most "
                f"{_ceiling:g}. The required overhang cannot fit."))
    return out


# ---------------------------------------------------------------- pattern

#: WHICH FUNCTIONS THE GENERATOR REACHES, with each row's semantics taken
#: from `grid.SECTION_FUNCTIONS`' own recurrence contract:
#:   "once"              -> at most one instance, and since stage 4 only
#:                          intro, outro and coda (each at an edge, so
#:                          placement keeps the second copy out; this file
#:                          reads no list of "once" rows)
#:   "returns verbatim"  -> instance 2+ is a return class of instance 1
#:   "returns new words" / "returns varied" / "open" -> fresh groups per
#:                          instance, same line count and scheme (the same
#:                          tune). Stage 4 fix round, 2026-11-18 (owner's
#:                          ruling of 18 Nov 2026): only prechorus and drop
#:                          hold "varied" now, and the grader notes one that
#:                          comes back word for word (`RETURNS_WITH_SAME_WORDS`).
#:                          Fresh groups keep a plan-following draft clear of
#:                          that note.
#: ~~"Functions NOT in the roster are hand-declarable today and wait for a
#: stated reason: refrain/burden are line-level per their own glosses (not
#: standalone sections); reprise needs a cross-reference the plan schema does
#: not carry yet; turnaround overlaps a seam; postchorus and false_ending need
#: ordering machinery beyond the cell grammar; hook is covered by the hook
#: SLOT below (a hook is properly a fragment)."~~
#:
#: DERIVED, NOT LISTED — 2026-08-22, owner ruling "all 21 working". The
#: paragraph above excluded functions by hand. Four of them (`postchorus`,
#: `false_ending`, `reprise`, `turnaround`) were excluded for "ordering
#: machinery beyond the cell grammar" when that machinery had ALREADY BEEN
#: BUILT: `grid.placement_findings` enforces `requires`, `adjacent_after`,
#: `adjacent_before`, `needs_before` and `needs_after`, and `_sample_pattern`
#: already rejection-samples on it. `hook` was excluded as "properly a
#: fragment", which its own gloss contradicts: "this entry covers the
#: post-chorus-hook case where a WHOLE SECTION carries it".
#:
#: `refrain` and `burden` WERE STILL HELD OUT until 2026-11-13 by a `kind`
#: label ("line", not "section") that M-56 read off the refrain row's own
#: description. The owner ruled that day that the two are ordinary sections,
#: a short part under its own heading, and that the label helped nobody. The
#: label is gone and the roster is the whole table.
#:
#: So the roster is READ OFF THE VOCABULARY and cannot drift from it.
def _derive_roster():
    """-> every function name in the vocabulary. LAZY IMPORT, like every other
    `grid` reach in this file: `quality/test_plan.py` §4's move-37 guard
    reads this module's AST and allows `grid` only for a named symbol set,
    and a module-level `import grid` would also make `import plan` pay for
    `grid`'s three file opens."""
    from quality import grid as _GR
    return tuple(sorted(_GR.SECTION_FUNCTIONS))


GENERATOR_ROSTER = _derive_roster()


def _vocab_size():
    """The section-function vocabulary's size, read from the table that
    owns it — the disclosure line printed `of 21 functions` as a LITERAL
    until 2026-08-28, when PATTER's entry (M-52) made it stale in the
    one string a plan's reader is told the roster fraction in."""
    from quality import grid as _GR
    return len(_GR.SECTION_FUNCTIONS)

#: Instrumental spans: bars with no lines. `fit.py` reports their bars as
#: uncovered — a note, a rest is not a defect.
#: Functions that carry NO SUNG WORDS. They are NOT zero-structure sections
#: — see `WORDLESS_FUNCTIONS` and the paragraph below it — and the name is
#: kept because `plan.py`'s own API exports it and callers read it.
ZERO_LINE_FUNCTIONS = frozenset({"interlude", "solo"})

#: THE SAME SET, NAMED FOR WHAT IT ACTUALLY MEANS (2026-08-23).
#:
#: A SECTION WITH NO WORDS IS NOT A SECTION WITH NO CONSTRAINTS, and modelling
#: it as one was a hole an optimiser could drive through. The owner named it:
#: *"instrumental is not free of lines. what have you that idea?"* — and the
#: idea came from this module's own v2 paragraph, "instrumental functions
#: carry bars with no lines", repeated uncritically.
#:
#: MUSICALLY IT IS FALSE: an instrumental has bars, a meter, and phrase
#: structure; what it lacks is words. STRUCTURALLY IT IS DANGEROUS: a section
#: carrying no constraint mass is a free token, the cheapest possible version
#: of the two-line outro that "technically satisfied" a variety rule while
#: gaming it. Any structural requirement over sections could be answered by
#: appending constraint-free instrumentals.
#:
#: SO EVERY SECTION CARRIES PHRASES. A wordless section draws a PHRASE count
#: from the same per-section envelope every other section draws its line
#: count from, and its bars follow from that count exactly as a sung
#: section's do. What "wordless" removes is the LYRIC half — no line slots,
#: no rhyme group, nothing for the writer to fill — and nothing else.
WORDLESS_FUNCTIONS = ZERO_LINE_FUNCTIONS

#: Functions whose later instances RETURN VERBATIM (their contract's
#: `returns_as`): the plan realises them as return classes.
def _derive_verbatim_returners():
    """-> every function whose row says it returns verbatim. Read off the
    table (2026-11-13): this was the hand-typed pair `chorus`, `tag`, so the
    planner gave `postchorus`, `turnaround` and `hook` new words on every
    return while their rows and the grader said word for word."""
    from quality import grid as _GR
    return frozenset(n for n, sp in _GR.SECTION_FUNCTIONS.items()
                     if sp.returns_as == "verbatim")


VERBATIM_RETURNERS = _derive_verbatim_returners()

#: The cell grammar: a body is 2..6 cells; each cell is a short run the
#: vocabulary's own adjacencies license (a prechorus is BEFORE a chorus by
#: definition; a build points AT a drop).
#:
#: DERIVED FROM `SECTION_FUNCTIONS` SINCE 2026-08-22, and the comment above
#: is why it had to be: it claimed these runs were "the vocabulary's own
#: adjacencies", and until the placement layer shipped there was no way to
#: check that claim — so the literal below drifted from the vocabulary it
#: named. MEASURED before the change: `grid` declared 21 functions and this
#: tuple reached 11 of them, with eight of the ten missing carrying placement
#: constraints that were declared, validated at import, covered by
#: `quality/test_placement.py` — and consulted by nothing, because the
#: planner drew from the literal instead. That is `MISSING.md` M-59's shape
#: one layer up: a declared coordinate read by nothing.
#:
#: THE DERIVATION, and it is deliberately the SMALLEST one that is honest:
#:   * every section-kind function gets a singleton cell `(f,)`;
#:   * a function declaring `adjacent_before=X` also gets `(f, X)`, and one
#:     declaring `adjacent_after=X` also gets `(X, f)` — that is what those
#:     fields MEAN, and it is where `("prechorus", "chorus")` and
#:     `("build", "drop")` come from rather than from a hand-typed row;
#:   * `("verse", "prechorus", "chorus")` is the one chain, composed by
#:     following `adjacent_before` twice.
#: Nothing else is invented. A cell that violates a `requires` or a boundary
#: is NOT filtered here: `_sample_pattern` already rejection-samples on
#: `grid.placement_findings`, and pruning twice in two places is how the two
#: come to disagree (doctrine 1).


def _derive_cells():
    """-> the cell grammar, from the vocabulary's own adjacency fields."""
    from quality import grid as _GR
    fns = dict(_GR.SECTION_FUNCTIONS)
    cells = {(n,) for n in fns}
    for n, sp in fns.items():
        b = getattr(sp, "adjacent_before", "")
        a = getattr(sp, "adjacent_after", "")
        if b and b in fns:
            cells.add((n, b))
        if a and a in fns:
            cells.add((a, n))
    # THE ONE CHAIN, composed rather than typed: a function whose
    # `adjacent_before` is itself a function with an `adjacent_before`.
    for n, sp in fns.items():
        b = getattr(sp, "adjacent_before", "")
        if not b or b not in fns:
            continue
        for m, sp2 in fns.items():
            if getattr(sp2, "adjacent_after", "") == n and m in fns:
                cells.add((m, n, b))
    return tuple(sorted(cells))


_CELLS = _derive_cells()


#: THE EDGES, DERIVED (2026-08-22, `MISSING.md` M-54). These were the literals
#: `"intro"` and `("outro", "coda")` written into `_sample_pattern`'s control
#: flow, which made "an outro is last" true of the output and stated in no
#: coordinate — so no grader could check it and no table row could extend the
#: roster. They are read off `grid.FunctionSpec.boundary` now, and the same
#: table is what `grid.placement_findings` grades a draft against, so the
#: planner and the grader cannot disagree (doctrine 1).
def _edges():
    from quality import grid as _GR
    first = tuple(sorted(n for n, sp in _GR.SECTION_FUNCTIONS.items()
                         if sp.boundary == "first" and n in GENERATOR_ROSTER))
    last = tuple(sorted(n for n, sp in _GR.SECTION_FUNCTIONS.items()
                        if sp.boundary == "last" and n in GENERATOR_ROSTER))
    return first, last


#: How many times a body may be redrawn before the planner gives up. Rejection
#: sampling from a UNIFORM proposal is uniform over the ACCEPTED set — which is
#: the property the design asked for ("uniform over SOLUTIONS") and the reason
#: this is not a greedy left-to-right collapse: collapsing slot by slot would
#: re-introduce exactly the enumeration bias v2's own smoke run found. A bound
#: is still required, because a constraint set can be unsatisfiable and a
#: sampler that hangs is worse than one that refuses (doctrine 20).
PATTERN_ATTEMPTS = 200


class NoBuiltPattern(PlanRefused):
    """No pattern of the cell grammar carries the stated counts at the
    drawn length: nothing was drawn, so no further draw at that length can
    help (`_sample_pattern`)."""


class CountSearchPastBound(PlanRefused):
    """The search for the fewest cells that carry the stated counts passed
    `_BUILT_STATES` count states (`_built_min_cells`). It is this planner's
    limit and says nothing about whether the counts can be met, so it is
    the request's refusal and never one rejected draw (stage 4 fix round,
    2026-11-18)."""


class CountPolicy(dict):
    """The stated section counts as intervals (stage 4, 2026-11-16).

    `rows[f]` is `[lo, hi]` for every function; `total` is `[lo, hi]` for
    the number of sections; `atoms` are the stated count predicates as the
    request spelled them. `stated` is true when any count was stated: only
    then is anything built into the draw, so a request with no count draws
    exactly as before."""

    @property
    def stated(self):
        return bool(self["atoms"])


def _recurrence_policy(wants, roster=None, form=None, *, generated=True):
    """-> `CountPolicy`: one interval per row and one for the total, from
    the stated `sections` and `sections.<row>` predicates.

    THE LIFT SET IS GONE (stage 4, owner's ruling 16 Nov 2026). Only intro,
    outro and coda are dealt at most once, and all three stand at an edge,
    so there is no "once" preference left to lift. What stays is the PROOF:
    a request the tables prove cannot fit is refused here, before any draw,
    and the refusal names the row, the field or the form and the numbers.
    The length proof needs the song's length and is `_count_length_proof`.
    With `generated=False`, keep the stated intervals and roster checks;
    the resolved catalog, not the generator grammar, proves feasibility.
    """
    from quality import grid as G
    inf = float("inf")
    allowed = set(GENERATOR_ROSTER if roster is None else roster)
    intervals = {f: [0, inf if f in allowed else 0] for f in GENERATOR_ROSTER}
    total = [0, inf]
    count_atoms, named = [], set()
    for name, op, value in wants:
        if name == "sections":
            interval = total
        elif name.startswith("sections.") and name[9:] in intervals:
            interval = intervals[name[9:]]
            named.add(name[9:])
        else:
            continue
        count_atoms.append(f"{name}{op}{value}")
        n = int(value)
        if op in ("=", ">="):
            interval[0] = max(interval[0], n)
        if op in ("=", "<="):
            interval[1] = min(interval[1], n)
    requested = "; ".join(count_atoms)
    for name, (lo, hi) in [("sections", total), *(
            (f"sections.{f}", bounds) for f, bounds in intervals.items())]:
        if lo > hi:
            absent = ("; the declared roster allows at most 0 of this function"
                      if name.startswith("sections.") and name[9:] not in allowed else "")
            raise PlanRefused(
                f"{requested} can't be met: {name} requires at least {lo} and "
                f"at most {hi} after applying nonnegative counts and roster limits{absent}")
    policy = CountPolicy(rows=intervals, total=total, atoms=count_atoms,
                         requested=requested, named=frozenset(named))
    if not generated:
        return policy
    first, last = _edges()
    boundary = set(first) | set(last)
    for position, edge in (("first", first), ("last", last)):
        if sum(intervals[f][0] for f in edge) > 1:
            raise PlanRefused(
                f"{requested} can't be met: the shared {position} boundary slot "
                f"allows at most 1 section; requested minimum is "
                f"{sum(intervals[f][0] for f in edge)}")
    if sum(lo for lo, hi in intervals.values()) > total[1]:
        raise PlanRefused(
            f"{requested} can't be met: named counts require at least "
            f"{sum(lo for lo, hi in intervals.values())} sections, "
            f"but the total allows at most {total[1]}")
    # THE FORM'S OWN NEEDS, read from `FORM_REQUIRES` and `FORM_RECURS`. A
    # count that holds a row below what the form needs is refused here with
    # the form and the table named, instead of 64 candidates of bad luck.
    if form is not None:
        for f in FORM_REQUIRES.get(form, ()):
            if intervals[f][1] < 1:
                raise PlanRefused(
                    f"{requested} can't be met: the form {form!r} needs at "
                    f"least 1 {f} (FORM_REQUIRES), and {f} is held to "
                    f"{intervals[f][1]}")
        for f in FORM_RECURS.get(form, ()):
            if intervals[f][1] < 2:
                raise PlanRefused(
                    f"{requested} can't be met: the form {form!r} brings {f} "
                    f"back, so it needs at least 2 (FORM_RECURS), and {f} is "
                    f"held to {intervals[f][1]}")
    # THE ROWS' OWN PLACEMENT FIELDS. A row that must have another row in
    # the song (`requires`), or must sit right next to one
    # (`adjacent_before`, `adjacent_after`), cannot be dealt N times when
    # that other row is held below what N copies need.
    for f, (lo, hi) in intervals.items():
        if lo < 1:
            continue
        sp = G.SECTION_FUNCTIONS[f]
        for r in sp.requires:
            if intervals[r][1] < 1:
                raise PlanRefused(
                    f"{requested} can't be met: the {f} row's `requires` "
                    f"field names {r} ({sp.placement_evidence!r}), and {r} "
                    f"is held to 0")
        for field, x in (("adjacent_before", sp.adjacent_before),
                         ("adjacent_after", sp.adjacent_after)):
            if x and intervals[x][1] < lo:
                raise PlanRefused(
                    f"{requested} can't be met: the {f} row's `{field}` "
                    f"field puts every {f} right next to a {x} "
                    f"({sp.placement_evidence!r}), so {lo} {f} need at least "
                    f"{lo} {x}, and {x} is held to at most {intervals[x][1]}")
    _whole_count_proof(
        {"rows": intervals, "total": total, "requested": requested},
        form, allowed)
    # ~~`once = set(G.single_use_functions())`, and a row was held to 1
    # below `if f in boundary or f in once`~~ (stage 4 fix round,
    # 2026-11-18). Every "once" row has a `boundary`: the table is refused
    # at load otherwise (`grid.check_recurrence_readers`). So `boundary`
    # already holds each of them to 1, and this file reads no list of
    # "once" rows, as the comment above `_derive_roster` says.

    def capacity():
        caps = {f: min(hi, 1) if f in boundary else hi
                for f, (lo, hi) in intervals.items()}
        # Never add arbitrary-size integer caps to floating infinity.
        # With no unbounded term, all remaining arithmetic stays integer.
        if any(cap == inf for cap in caps.values()):
            return inf
        return (sum(cap for f, cap in caps.items() if f not in boundary)
                + min(1, sum(caps[f] for f in first))
                + min(1, sum(caps[f] for f in last)))

    if total[0] > capacity():
        raise PlanRefused(
            f"{requested} can't be met: at least {total[0]} sections are required, "
            f"but this roster and these caps allow at most {capacity()} sections "
            "(upper capacity)")
    return policy


def _folded_rows(policy, form, why=None):
    """-> the rows' intervals with what they imply folded in: every
    `FORM_REQUIRES` row at least 1, every `FORM_RECURS` row at least 2, a
    row's `requires` row at least 1 when the row is dealt, and a row's
    `adjacent_before` / `adjacent_after` row at least as many as the row.
    `why`, when given, gets for each raised row the table that raised it."""
    from quality import grid as G
    why = {} if why is None else why
    rows = {f: list(v) for f, v in policy["rows"].items()}
    for table, need in ((FORM_REQUIRES, 1), (FORM_RECURS, 2)):
        for f in table.get(form, ()):
            if rows[f][0] < need:
                rows[f][0] = need
                why[f] = (f"the form {form!r}, "
                          f"{'FORM_REQUIRES' if need == 1 else 'FORM_RECURS'}")
    moved = True
    while moved:
        moved = False
        for f, (lo, hi) in list(rows.items()):
            if lo < 1:
                continue
            sp = G.SECTION_FUNCTIONS[f]
            for r, need, field in [(r, 1, "requires") for r in sp.requires] + [
                    (x, lo, name) for x, name in (
                        (sp.adjacent_before, "adjacent_before"),
                        (sp.adjacent_after, "adjacent_after")) if x]:
                if rows[r][0] < need:
                    rows[r][0] = need
                    why[r] = f"the {f} row's `{field}` field"
                    moved = True
    return rows


def _can_stand(sp, at, n):
    """-> may a section of row `sp` stand at the `at` edge ("first" or
    "last") of a song of `n` sections? Read from the row's own placement
    fields, the ones `grid.placement_findings` reads."""
    if n == 1:
        return not (sp.needs_before or sp.needs_after or sp.adjacent_after
                    or sp.adjacent_before)
    if at == "first":
        return not (sp.needs_before or sp.adjacent_after
                    or sp.boundary == "last")
    return not (sp.needs_after or sp.adjacent_before
                or sp.boundary == "first")


def _whole_count_proof(policy, form, allowed):
    """Refuse when the stated total cannot hold what the counts need once
    the form's needs and the rows' own fields are folded in, plus the one
    sung section every plan has (its rhyme group). When the total leaves no
    room at all, the sections are fixed, and the song must still have a
    section that may open it and another that may close it."""
    from quality import grid as G
    hi = policy["total"][1]
    if hi == float("inf"):
        return
    why = {}
    rows = _folded_rows(policy, form, why)
    dealt = {f: lo for f, (lo, h) in rows.items() if lo > 0}
    sung = any(f not in ZERO_LINE_FUNCTIONS for f in dealt)
    # A sung row the roster allows, for the one sung section every plan has.
    free = [f for f in sorted(allowed) if f not in ZERO_LINE_FUNCTIONS]
    need = sum(dealt.values()) + (0 if sung else 1)
    parts = [f"{lo} {f}" + (f" (from {why[f]})" if f in why else "")
             for f, lo in sorted(dealt.items())]
    if not sung:
        parts.append("1 sung section, for the rhyme group every plan has")
    if need > hi:
        raise PlanRefused(
            f"{policy['requested']} can't be met: the counts, with what the "
            f"form and the rows' own fields add, need at least {need} "
            f"sections ({', '.join(parts)}), and the total allows at most "
            f"{hi}")
    if need < hi or not dealt:
        return
    # THE SECTIONS ARE FIXED. The extra sung section, when one is needed,
    # may be any sung row the roster allows, so it is counted as able to
    # stand wherever one of those rows may ("*" below).
    n = need
    spare = [G.SECTION_FUNCTIONS[f] for f in free] if not sung else []

    def may(at):
        edge = [f for f in dealt if G.SECTION_FUNCTIONS[f].boundary == at]
        out = [f for f in (edge or dealt)
               if _can_stand(G.SECTION_FUNCTIONS[f], at, n)]
        if not edge and any(_can_stand(sp, at, n) for sp in spare):
            out.append("*")
        return out

    opens, closes = may("first"), may("last")
    if n == 1:
        ok = bool(opens)
    else:
        ok = any(a != b or (a != "*" and dealt[a] >= 2)
                 for a in opens for b in closes)
    if not ok:
        held = (f"{policy['requested']} can't be met: the total allows "
                f"exactly {n} sections, so the song holds only "
                f"{', '.join(parts)}, and ")
        fields = ("(their `needs_before`, `needs_after`, `adjacent_before`, "
                  "`adjacent_after` or `boundary` fields)")
        if not opens:
            raise PlanRefused(held + f"none of them may open the song {fields}")
        if not closes:
            raise PlanRefused(held + f"none of them may close the song {fields}")
        raise PlanRefused(held + "the one section that may open the song is "
                          "also the one that may close it " + fields)


def _fixed_lengths_proof(policy, form, total, per):
    """-> why `total` lines cannot be shared, or "" when they may be.

    Only when the sung sections are FIXED: the total of sections leaves no
    room for one more, or the lines leave no room for one more sung section
    of `per` lines. Then the song holds exactly the sung sections the
    counts need, every copy of one kind has one length (`ks` is per kind),
    and one kind has 2 lines or more (the rhyme group). Otherwise "" (no
    claim)."""
    why = {}
    rows = _folded_rows(policy, form, why)
    dealt = {f: lo for f, (lo, h) in rows.items() if lo > 0}
    shape = {f: lo for f, lo in dealt.items() if f not in ZERO_LINE_FUNCTIONS}
    if not shape:
        return ""
    need = sum(shape.values())
    room = policy["total"][1] - sum(dealt.values())
    if room >= 1 and total - need * per >= per:
        return ""
    rest = total - (per - 1) * need
    held = (f"{policy['requested']} can't be met: the song holds exactly "
            f"these sung sections: "
            + ", ".join(f"{lo} {f}" + (f" (from {why[f]})" if f in why else "")
                        for f, lo in sorted(shape.items()))
            + ", because " + (
                "the total of sections leaves no room for another"
                if room < 1 else
                f"another sung section of {per} line(s) would not fit")
            + ". Every copy of one kind has one length")
    if not _partition_fits(tuple(shape.values()), rest):
        return (held + f", and no lengths of at least {per} line(s) make "
                f"{total} lines")
    if per == 1 and rest == need:
        return (held + f", and {total} lines leave every section 1 line, so "
                f"no kind has the 2 lines the rhyme group needs")
    return ""


def _sung_minimum(policy, form):
    """-> how many SUNG sections the stated counts need, the form's own
    needs folded in. A wordless row (`ZERO_LINE_FUNCTIONS`) counts 0."""
    return sum(lo for f, (lo, hi) in _folded_rows(policy, form).items()
               if f not in ZERO_LINE_FUNCTIONS)


def _edge_fields(dealt, ends):
    """-> the phrase that names, row by row, the fields keeping every row
    of `dealt` off the edges `ends` ("first", "last") of the song. Moved
    out of `_sung_edges` unchanged (2026-11-18, stage 4 fix round), so
    `_wordless_edges` names the same fields the same way."""
    from quality import grid as G
    SF = G.SECTION_FUNCTIONS
    held = {}
    for at in ends:
        for f in sorted(dealt):
            sp = SF[f]
            held.setdefault(f, []).extend(
                [x for x in (("needs_before", "adjacent_after") if at == "first"
                             else ("needs_after", "adjacent_before"))
                 if getattr(sp, x)]
                + (["boundary"] if sp.boundary == ("last" if at == "first"
                                                   else "first") else []))
    return " and ".join(
        f"the {f} row's " + " and ".join(f"`{x}`" for x in dict.fromkeys(xs))
        + (" fields" if len(set(xs)) > 1 else " field")
        for f, xs in held.items() if xs)


def _sung_edges(rows):
    """-> (n, text): how many SUNG sections the song's two edges add to
    the sections `rows` deal, and the phrase that names them, "" for none
    (2026-11-18, stage 4 fix round). `rows` is `_folded_rows`' answer.

    A song opens with one section and closes with another. When no row
    `rows` deals (its interval starts above 0) may stand at an edge
    (`_can_stand`, which reads `needs_before`, `needs_after`,
    `adjacent_after`, `adjacent_before` and `boundary`), that edge holds a
    section of a row it does not deal. The section is wordless, and takes
    no line, when a wordless row with room left in its interval may stand
    there; otherwise it is one more sung section. A single dealt section
    that may stand alone is a whole song, so it adds nothing. When the
    rows with room cannot fill the edges at all, no claim is made here."""
    from itertools import product
    from quality import grid as G
    SF = G.SECTION_FUNCTIONS
    dealt = {f: lo for f, (lo, hi) in rows.items() if lo > 0}
    if not dealt or (sum(dealt.values()) == 1
                     and _can_stand(SF[next(iter(dealt))], "first", 1)):
        return 0, ""
    room = {f: hi - lo for f, (lo, hi) in rows.items() if hi > lo}
    ends = [at for at in ("first", "last")
            if not any(_can_stand(SF[f], at, 2) for f in dealt)]
    # Each edge takes a wordless row with room, or "" for a sung one. The
    # fewest sung sections over every way the edges can be filled.
    options = []
    for at in ends:
        may = [f for f in sorted(room) if _can_stand(SF[f], at, 2)]
        options.append([f for f in may if f in ZERO_LINE_FUNCTIONS]
                       + ([""] if any(f not in ZERO_LINE_FUNCTIONS
                                      for f in may) else []))
    ways = [p for p in product(*options)
            if all(p.count(f) <= room[f] for f in p if f)]
    sung = min(p.count("") for p in ways) if ways else 0
    if not sung:
        return 0, ""
    fields = _edge_fields(dealt, ends)
    if sung < len(ends):
        return sung, (f"1 that opens or closes the song, from {fields}, as "
                      f"the wordless rows the request allows may fill only "
                      f"one of the two edges")
    return sung, (f"{sung} that "
                  + ({"first": "opens", "last": "closes"}[ends[0]] if sung == 1
                     else "open and close")
                  + f" the song, from {fields}, as no wordless row the request "
                  f"allows may stand there")


def _wordless_edges(policy, form, most_lines, per_section, exact):
    """-> None, or (clause, options) when the counts fit `most_lines` only
    with a wordless section, of a row they do not deal, at an edge of the
    song (2026-11-18, stage 4 fix round).

    `_count_length_proof`'s arithmetic, with the sections the edges add
    (`_sung_edges`) sung or wordless by choice: with each of them sung the
    counts do not fit, or an edge has no sung row that may stand there;
    with `w` of them wordless they fit. `clause` says so, with the fewest
    such `w`. `options` is [(w, rows)] for each `w` that fits, fewest
    first, `rows` being the wordless rows, in table order, with room for
    `w` copies that may stand at those edges. Arithmetic only: which of
    them plans is for the caller to try, and to say."""
    from itertools import combinations
    from quality import grid as G
    SF = G.SECTION_FUNCTIONS
    rows = _folded_rows(policy, form)
    dealt = {f: lo for f, (lo, hi) in rows.items() if lo > 0}
    if not dealt or (sum(dealt.values()) == 1
                     and _can_stand(SF[next(iter(dealt))], "first", 1)):
        return None
    ends = [at for at in ("first", "last")
            if not any(_can_stand(SF[f], at, 2) for f in dealt)]
    room = {f: hi - lo for f, (lo, hi) in rows.items() if hi > lo}
    sung_at = {at: any(f not in ZERO_LINE_FUNCTIONS
                       and _can_stand(SF[f], at, 2) for f in room)
               for at in ends}
    need = _sung_minimum(policy, form)
    sung_lo = [lo for f, (lo, hi) in rows.items()
               if lo and f not in ZERO_LINE_FUNCTIONS]

    def fits(w):
        sung = need + len(ends) - w
        lift = (min([2] + sung_lo + [1] * (len(ends) - w))
                if per_section == 1 and sung else 0)
        return sung * per_section + lift <= most_lines

    def takers(w):
        return [f for f in SF
                if f in ZERO_LINE_FUNCTIONS and room.get(f, 0) >= w
                and any(all(_can_stand(SF[f], at, 2) for at in quiet)
                        and all(sung_at[at] for at in ends if at not in quiet)
                        for quiet in combinations(ends, w))]

    if not ends or (all(sung_at.values()) and fits(0)):
        return None
    options = [(w, takers(w)) for w in range(1, len(ends) + 1) if fits(w)]
    options = [(w, r) for w, r in options if r]
    if not options:
        return None
    what = ({"first": "opens", "last": "closes"}[ends[0]] if len(ends) == 1
            else "opens or closes" if options[0][0] == 1 else "")
    what = (f"a wordless section the counts do not deal {what} the song"
            if what else
            "wordless sections the counts do not deal open and close the song")
    return (f"the counts fit {'' if exact else 'at most '}{most_lines} lines "
            f"only if {what} ({_edge_fields(dealt, ends)})", options)


#: SET WHILE A REFUSAL PLANS ITS OWN REQUEST AGAIN WITH A WORDLESS ROW
#: STATED (`_wordless_tried`), so that inner plan writes its plain text and
#: never plans again itself (2026-11-18, stage 4 fix round; R2).
_WORDLESS_PROBE = contextvars.ContextVar("wordless_probe", default=False)

#: ONE UP-FRONT VERDICT PER REQUEST (2026-11-30; Refs #913). The up-front
#: wordless-edge check in `_make_plan_candidate` reads only refusals raised
#: before anything is drawn, so its verdict is the same at every candidate
#: seed of one request. `make_plan` opens this dict for the length of one
#: call, and the check keys it by every argument the candidate receives but
#: its seed (`_CANDIDATE_KEY`), so a request's candidate draws make the check
#: once, not once each. None outside a `make_plan` call: the check then runs
#: unmemoized.
_EDGE_VERDICTS = contextvars.ContextVar("edge_verdicts", default=None)


def _wordless_tried(options, attempt):
    """-> the clause that says which wordless row, once stated, lets this
    seed plan (2026-11-18, stage 4 fix round). `options` is
    `_wordless_edges`'; `attempt(row, w)` plans the same request with
    `sections.<row>=w` added and answers "" when it plans, else why not.
    At the fewest `w` where any row plans, every row that plans is named,
    in table order. When none does, the first try's reason is quoted."""
    first = None
    for w, rows in options:
        ok = []
        for row in rows:
            token = _WORDLESS_PROBE.set(True)
            try:
                why = attempt(row, w)
            finally:
                _WORDLESS_PROBE.reset(token)
            if not why:
                ok.append(row)
            elif first is None:
                first = (row, w, why)
        if ok:
            return ("with " + " or ".join(f"sections.{r}={w}" for r in ok)
                    + " stated, this seed plans")
    row, w, why = first
    return (f"with sections.{row}={w} stated, this seed does not plan "
            f"either: {why}")


def _wordless_routes_closed(options, attempt):
    """-> (row, w, why) of the first try when EVERY try `_wordless_tried`
    would make is refused before anything was drawn, else None (2026-11-30;
    Refs #913). `options` is `_wordless_edges`'; `attempt(row, w)` is the
    same try the miss makes, answering (why, exc): `exc` the PlanRefused
    that refused it, or None when it planned or only missed the sweep.

    A try is closed only when its refusal carries `before_draw`, which only
    the stated-counts proofs of `_make_plan_candidate` set: a PlanRefused
    raised after the pattern draw is a seed's outcome, whatever its class,
    and leaves the route open."""
    first = None
    for w, rows in options:
        for row in rows:
            token = _WORDLESS_PROBE.set(True)
            try:
                why, exc = attempt(row, w)
            finally:
                _WORDLESS_PROBE.reset(token)
            if exc is None or not getattr(exc, "before_draw", False):
                return None
            if first is None:
                first = (row, w, why)
    return first


def _count_length_proof(policy, form, most_lines, per_section, exact):
    """Refuse when the sung sections the counts need, at `per_section`
    lines each, cannot fit in `most_lines`. Speaks of sections and lines
    only: the cell ceiling is not a proof (stage 4 design, §3).

    THE CAUSE IS WORKED OUT, NOT ASSUMED (2026-11-18, stage 4 fix round).
    ~~One sentence served every refusal, and it always added the lines of
    the rhyme group~~, so `sections.burden=4; lines<=6`, whose 8 sung
    sections cannot fit 6 lines at any length, was blamed on the rhyme
    group. When the sung sections alone do not fit, the refusal names each
    row, the field that added it, and nothing of the rhyme group. The
    rhyme group is named only when the sections fit and the lines that one
    kind of 2 lines takes do not.

    THE EDGES ARE COUNTED (2026-11-18, stage 4 fix round): a section a
    row's fields put at the start or the end of the song, when it must be
    sung (`_sung_edges`). A request whose every fit leaves each sung
    section 1 line is then refused here with the rhyme group's reason,
    where the draw used to miss it on every seed. A wordless section at an
    edge takes no line, so `sections.bridge=1; lines<=2` fits (a wordless
    section, then a bridge of 2 lines) and is not refused here, though the
    draw, held to the fewest sections the counts need, does not reach it.

    -> (need, pair) without the edges, as before this round. The draw
    keeps the totals of at least `need * per_section + pair` lines, so a
    request this proof lets through is drawn exactly as before."""
    why = {}
    rows = _folded_rows(policy, form, why)
    need = _sung_minimum(policy, form)
    every = max(policy["total"][0],
                sum(lo for lo, hi in rows.values()))
    if every > ENVELOPE["sections"][1]:
        raise PlanRefused(
            f"{policy['requested']} can't be met: the counts (with what the "
            f"form and the rows' own fields add) need {every} sections, and "
            f"a plan holds at most "
            f"{ENVELOPE['sections'][1]} (the planner's envelope)")
    # A plan carries one rhyme group, so one kind of section has 2 lines or
    # more. At one line a section that costs at least one line more per copy
    # of that kind: the fewest stated copies, or 2 for a kind dealt once.
    sung_lo = [lo for f, (lo, hi) in rows.items()
               if lo and f not in ZERO_LINE_FUNCTIONS]
    pair = min([2] + sung_lo) if per_section == 1 and need else 0
    # An edge's sung section is of a row dealt once: 1 line more makes it
    # the kind with 2 lines.
    edges, at_edges = _sung_edges(rows)
    sung = need + edges
    lift = (min([2] + sung_lo + [1] * edges)
            if per_section == 1 and sung else 0)
    has = (f"the song has {most_lines} lines" if exact else
           f"the song can have at most {most_lines} lines")
    shown = (f"{policy['requested']} can't be met: the counts need {sung} "
             f"sung sections of at least {per_section} line(s) ("
             + "; ".join([f"{lo} {f}" + (f", from {why[f]}" if f in why else "")
                          for f, (lo, hi) in sorted(rows.items())
                          if lo and f not in ZERO_LINE_FUNCTIONS]
                         + ([at_edges] if at_edges else []))
             + ")")
    # ~~`if need * per_section + pair > most_lines:` and "the counts (with
    # what the form and the rows' own fields add) need {need} sung sections
    # of at least {per_section} line(s), and {pair} line(s) more so one kind
    # of section has 2 lines for the rhyme group; {has}"~~ (2026-11-18,
    # stage 4 fix round): two causes, each said only when it is the one.
    if sung * per_section > most_lines:
        raise PlanRefused(f"{shown}, and {has}")
    if sung * per_section + lift > most_lines:
        raise PlanRefused(
            f"{shown}, and {lift} line(s) more so one kind of section has 2 "
            f"lines for the rhyme group; {has}")
    return need, pair


#: THE BUILT DRAW'S TABLES, kept per request shape: the forward table over
#: the stated rows is the same for every seed of one request.
_BUILT_CACHE = {}

#: THE MOST ENTRIES ONE BUILT TABLE HOLDS, one entry per step and count
#: state (stage 4 fix round, 2026-11-18). ~~The table held every
#: combination of the stated counts at every step, with no bound:
#: `sections.verse<=30; sections<=110; sections.chorus<=30` at 463 lines
#: built 1,735,741 entries (51 s, 4.8 GB), and one more capped row ran out
#: of memory.~~ A request whose whole table holds at most this many entries
#: is built whole, exactly as before. A larger one builds its tightest
#: bounds (`_built_part`), and every stated count is checked on each draw
#: (`_sample_pattern`), so a plan still carries all of them. The cache as a
#: whole holds at most twice this many table entries (`_built_room`), and
#: the search for the fewest cells holds no more count states than this
#: (`_built_min_cells`).
_BUILT_STATES = 50_000

#: How many table entries `_BUILT_CACHE` holds now.
_BUILT_HELD = [0]


def _built_room(size=0):
    """Empty the cache when it holds 64 keys, or when `size` more table
    entries would take it past twice `_BUILT_STATES`. Twice, so that a
    table and the shorter tables of its halved ceilings can stay together
    and are not built again for each seed."""
    if len(_BUILT_CACHE) >= 64 or _BUILT_HELD[0] + size > 2 * _BUILT_STATES:
        _BUILT_CACHE.clear()
    if not _BUILT_CACHE:
        _BUILT_HELD[0] = 0
    _BUILT_HELD[0] += size


def _built_dims(policy, form, max_cells, sung_hi=None):
    """-> (dims, bounds) for the built draw: each stated row, the total
    when it is stated, and the number of sung sections when `sung_hi`
    bounds it. A row is stated when its interval says anything a draw of
    at most `max_cells` cells could miss."""
    reach = 3 * max(1, max_cells) + 2
    # Nothing is built unless a STATED interval binds; only then are the
    # form's and the rows' own needs folded in beside it.
    # A row the roster leaves out is held to 0 without being stated: the
    # roster already pruned its cells, so it is no dim.
    named = policy.get("named", frozenset())
    if not (any(lo > 0 or hi < reach for f, (lo, hi) in policy["rows"].items()
                if f in named)
            or policy["total"][0] > 0 or policy["total"][1] < reach):
        return (), ()
    rows = _folded_rows(policy, form)
    dims, bounds = [], []
    for f in sorted(rows):
        lo, hi = rows[f]
        if lo > 0 or (f in named and hi < reach):
            dims.append(f)
            bounds.append((lo, hi if hi < reach else None))
    lo, hi = policy["total"]
    if lo > 0 or hi < reach:
        dims.append(None)
        bounds.append((lo, hi if hi < reach else None))
    # The sung-section bound rides along only with a stated dim: on its own
    # it would turn a vacuous count into a built draw.
    if dims and sung_hi is not None and sung_hi < reach:
        dims.append("")
        bounds.append((0, sung_hi))
    return tuple(dims), tuple(bounds)


def _vec(dims, fns):
    """-> the count of each dim in `fns`: a row by name, `None` for every
    section, `""` for every sung section."""
    return tuple(len(fns) if d is None else
                 sum(1 for f in fns if f not in ZERO_LINE_FUNCTIONS)
                 if d == "" else sum(1 for f in fns if f == d)
                 for d in dims)


def _built_add(bounds, s, v):
    """-> the counts `s` with one cell's counts `v` added, or None past an
    upper bound. A dim with no upper bound stops counting at its floor."""
    out = []
    for (lo, hi), a, b in zip(bounds, s, v):
        x = a + b
        if hi is None:
            x = min(x, lo)
        elif x > hi:
            return None
        out.append(x)
    return tuple(out)


def _built_size(dims, bounds, cells, max_cells):
    """-> how many entries the forward tables over `dims` hold, one per
    step and count state the cells can reach, or None once that passes
    `_BUILT_STATES`. It counts only: no weight is kept, and no more than
    `_BUILT_STATES` states are held to learn that a table is too large."""
    key = ("size", dims, bounds, cells, max_cells)
    if key in _BUILT_CACHE:
        return _BUILT_CACHE[key]
    vs = {_vec(dims, c) for c in cells}
    states, size = {tuple(0 for _ in dims)}, 1
    for _ in range(max(1, max_cells)):
        nxt = set()
        for s in states:
            nxt.update(t for v in vs
                       for t in (_built_add(bounds, s, v),) if t is not None)
            if size + len(nxt) > _BUILT_STATES:
                break
        states = nxt
        size += len(states)
        if size > _BUILT_STATES:
            size = None
            break
    _built_room()
    _BUILT_CACHE[key] = size
    return size


def _built_part(dims, bounds, cells, max_cells):
    """-> the indexes of the dims the draw BUILDS, in the order of `dims`
    (stage 4 fix round, 2026-11-18).

    EVERY dim when the whole table holds at most `_BUILT_STATES` entries
    (`_built_size`): the draw is then the one made before there was a
    bound. Otherwise the TIGHTEST bounds, as many as fit, and the others
    are left to the check on each draw (`_sample_pattern`).

    How tight a bound is: the room between it and the count that
    `max_cells` free cells give on average, in standard deviations of that
    count. The least room is built first, because a free draw meets that
    bound least often. What fits: one entry per step for every count each
    built dim can hold by that step, which is never fewer than the table
    really holds."""
    key = ("part", dims, bounds, cells, max_cells)
    if key in _BUILT_CACHE:
        return _BUILT_CACHE[key]
    part = tuple(range(len(dims)))
    if _built_size(dims, bounds, cells, max_cells) is None:
        steps = max(1, max_cells)
        vs = [_vec(dims, c) for c in cells]

        def room(i):
            xs = [v[i] for v in vs]
            mean = sum(xs) / len(xs)
            spread = steps * max(0.0, sum(x * x for x in xs) / len(xs)
                                 - mean * mean)
            sd = spread ** 0.5 or 1e-9
            lo, hi = bounds[i]
            return min((steps * mean - lo) / sd if lo else float("inf"),
                       (hi - steps * mean) / sd if hi is not None
                       else float("inf"))

        def entries(idx):
            top = [(bounds[i][0] if bounds[i][1] is None else bounds[i][1],
                    max(v[i] for v in vs)) for i in idx]
            return sum(math.prod(min(most, each * n) + 1 for most, each in top)
                       for n in range(steps + 1))

        built = []
        for i in sorted(part, key=room):
            if entries(built + [i]) <= _BUILT_STATES:
                built.append(i)
        part = tuple(sorted(built))
    _built_room()
    _BUILT_CACHE[key] = part
    return part


def _built_left(policy, form, cells, max_cells, sung_hi=None):
    """-> the stated counts the table leaves to the check on each draw, by
    the name a request gives them: "sections", "sections.<row>"."""
    dims, bounds = _built_dims(policy, form, max_cells, sung_hi)
    part = _built_part(dims, bounds, cells, max_cells)
    return ["sections" if d is None else f"sections.{d}"
            for i, d in enumerate(dims) if i not in part and d != ""]


def _left_named(policy, form, left):
    """-> the counts in `left` (names `_built_left` gave) as the refusal
    prints them: each stated one as the request spelled it, then each one
    the request did not state with its floor and what raised it (#902)."""
    stated = [a for a in policy["atoms"]
              if re.match(r"[\w.]+", a).group(0) in left]
    said = {re.match(r"[\w.]+", a).group(0) for a in stated}
    why = {}
    rows = _folded_rows(policy, form, why)
    for name in sorted(left - said):
        row = name.split(".", 1)[1] if "." in name else None
        # The list is joined with ", ", so the reason carries no comma.
        cause = why.get(row, "")
        if cause.startswith("the form "):
            table = cause.rsplit(", ", 1)[1]
            cause = f"{table} for the form {form!r}"
        stated.append((f"{name}>={rows[row][0]}" if row in rows else name)
                      + (f" (not stated; {cause})" if cause
                         else " (not stated)"))
    return stated


def _built_tables(dims, bounds, cells, max_cells):
    """-> (dp, back, add): the forward table of each step, and how each
    entry was reached. Never past `_BUILT_STATES` entries: `_built_body`
    hands in only the part of the dims that fits (`_built_part`)."""
    key = (dims, bounds, cells, max_cells)
    if key in _BUILT_CACHE:
        return _BUILT_CACHE[key]
    # ~~`if len(_BUILT_CACHE) >= 64: _BUILT_CACHE.clear()`~~ (fix round,
    # 2026-11-18): the cache is bounded by the table entries it holds too.
    size = _built_size(dims, bounds, cells, max_cells)
    assert size is not None, "a built table past _BUILT_STATES entries"
    _built_room(size)
    vs = [_vec(dims, c) for c in cells]
    C = len(cells)

    def add(s, v):
        out = []
        for (lo, hi), a, b in zip(bounds, s, v):
            x = a + b
            if hi is None:
                x = min(x, lo)
            elif x > hi:
                return None
            out.append(x)
        return tuple(out)

    zero = tuple(0 for _ in dims)
    dp, back = [{zero: 1.0}], [None]
    for _ in range(max(1, max_cells)):
        nxt, bk = {}, {}
        for s0, p in dp[-1].items():
            for ci, v in enumerate(vs):
                t = add(s0, v)
                if t is None:
                    continue
                nxt[t] = nxt.get(t, 0.0) + p / C
                bk.setdefault(t, []).append((ci, s0))
        dp.append(nxt)
        back.append(bk)
    _BUILT_CACHE[key] = (dp, back, add)
    return dp, back, add


def _built_ok(bounds, s):
    return all(lo <= x and (hi is None or x <= hi)
               for (lo, hi), x in zip(bounds, s))


def _built_min_cells(policy, form, cells, openers, enders, max_cells,
                     sung_hi=None):
    """-> the fewest body cells (at most `max_cells`) whose sequences can
    carry the stated counts with an opener and a closer from the edge
    slots, or None. ~~A forward pass that stops at the first fit.~~

    A SEARCH THAT TRIES THE NEAREST COUNTS FIRST (stage 4 fix round,
    2026-11-18). The forward pass held every combination of counts the
    cells could reach at each step, so one large floor beside a few caps
    held millions. This search takes next the counts with the fewest cells
    used plus the fewest still needed, where "still needed" is a number no
    fit can do without (`short`). It finds the same fewest cells and goes
    on only from counts that may still lead to a fit in that many. It holds
    at most `_BUILT_STATES` count states; past that it refuses by name, and
    makes no claim about the counts themselves."""
    dims, bounds = _built_dims(policy, form, max_cells, sung_hi)
    if not dims:
        return 1
    key = ("min", dims, bounds, cells, tuple(openers), tuple(enders), max_cells)
    if key in _BUILT_CACHE:
        return _BUILT_CACHE[key]
    _built_room()
    if not cells:
        _BUILT_CACHE[key] = None
        return None
    most = max(1, max_cells)
    vs = sorted({_vec(dims, c) for c in cells})
    edge = sorted({_built_add(bounds, _vec(dims, [o] if o else []),
                              _vec(dims, [e] if e else []))
                   for o in openers for e in enders} - {None})
    # What one cell, and what the two edges, can add at most: to each dim,
    # and to the rows with a floor taken together. `shared` is each set of
    # floored rows one cell adds to at once, when no cell adds 2 to a row.
    rows = [i for i, d in enumerate(dims) if d and bounds[i][0]]
    cell_dim = [max(v[i] for v in vs) for i in range(len(dims))]
    edge_dim = [max(e[i] for e in edge) for i in range(len(dims))]
    cell_rows = max(sum(v[i] for i in rows) for v in vs)
    edge_rows = max(sum(e[i] for i in rows) for e in edge)
    plain = all(v[i] <= 1 for v in vs for i in rows)
    shared = sorted({c for c in (tuple(i for i in rows if v[i]) for v in vs)
                     if plain and len(c) > 1})

    def short(s):
        """-> a number of further cells no fit from `s` can do without.
        Each floor still open needs its gap, at the most one cell adds to
        it. The floored rows together need the sum of their gaps, less what
        the edges add: one cell closes one unit of that, and a cell that
        adds to several open rows at once saves at most the gaps of those
        rows less the largest of them."""
        open_ = [(lo - x - e, c) for (lo, hi), x, c, e
                 in zip(bounds, s, cell_dim, edge_dim) if lo - x - e > 0]
        gap = {i: max(0, bounds[i][0] - s[i]) for i in rows}
        rest = sum(gap.values()) - edge_rows - sum(
            sum(gap[i] for i in c) - max(gap[i] for i in c) for c in shared)
        if rest > 0:
            open_.append((rest, 1 if plain else cell_rows))
        return max([-(-need // c) if c else most + 1 for need, c in open_],
                   default=0)

    # (cells used + cells still needed, cells left to use, counts): nearest
    # first, and among equals the one with the most cells used, so a search
    # with nothing in its way goes straight to its fit.
    best, heap, found = {}, [], None
    for v in vs:
        t = _built_add(bounds, tuple(0 for _ in dims), v)
        if t is not None and t not in best:
            best[t] = 1
            heappush(heap, (1 + short(t), most - 1, t))
    while heap:
        reach, left, s = heappop(heap)
        n = most - left
        if reach > most:
            break
        if best[s] < n:
            continue
        if any((t := _built_add(bounds, s, ev)) is not None
               and _built_ok(bounds, t) for ev in edge):
            found = n
            break
        for v in vs:
            t = _built_add(bounds, s, v)
            if t is not None and n + 1 < best.get(t, most + 2):
                best[t] = n + 1
                heappush(heap, (n + 1 + short(t), left - 1, t))
        if len(best) > _BUILT_STATES:
            raise CountSearchPastBound(
                f"{policy['requested']} is more than this planner searches: "
                f"finding the fewest sections that carry these counts took "
                f"more than {_BUILT_STATES} combinations of section counts. "
                f"State fewer counts, or smaller ones.")
    _BUILT_CACHE[key] = found
    return found


def _built_body(rng, policy, form, cells, openers, enders, max_cells,
                sung_hi=None):
    """-> (opener, [cells], ender) drawn with today's odds (opener, number
    of cells, each cell and closer uniform) restricted to the draws whose
    counts land inside the stated intervals, sampled directly.

    THE INTERVALS THE TABLE HOLDS (stage 4 fix round, 2026-11-18): all of
    them when the whole table fits `_BUILT_STATES`, and then nothing here
    has changed; otherwise the tightest (`_built_part`). `_sample_pattern`
    checks every stated count on the draw either way, and redraws."""
    dims, bounds = _built_dims(policy, form, max_cells, sung_hi)
    part = _built_part(dims, bounds, cells, max_cells)
    dims = tuple(dims[i] for i in part)
    bounds = tuple(bounds[i] for i in part)
    dp, back, add = _built_tables(dims, bounds, cells, max_cells)
    key = ("ends", dims, bounds, cells, tuple(openers), tuple(enders), max_cells)
    if key not in _BUILT_CACHE:
        pairs = [(o, e, add(_vec(dims, [o] if o else []),
                            _vec(dims, [e] if e else [])))
                 for o in openers for e in enders]
        pairs = [(o, e, v) for o, e, v in pairs if v is not None]
        # weight of (n, s, o, e): dp[n][s] when s plus the edges is inside.
        choices, cum, acc = [], [], 0.0
        for n in range(1, len(dp)):
            for s, p in dp[n].items():
                for o, e, v in pairs:
                    t = add(s, v)
                    if t is not None and _built_ok(bounds, t):
                        acc += p
                        choices.append((n, s, o, e))
                        cum.append(acc)
        _BUILT_CACHE[key] = (choices, cum)
    choices, cum = _BUILT_CACHE[key]
    if not choices:
        return None
    n, s, o, e = rng.choices(choices, cum_weights=cum)[0]
    seq = []
    for k in range(n, 0, -1):
        opts = back[k][s]
        ci, prev = rng.choices(opts, weights=[dp[k - 1][s0] for _, s0 in opts])[0]
        seq.append(cells[ci])
        s = prev
    seq.reverse()
    return o, seq, e


def _sample_pattern(rng, roster=None, form=None, max_cells=None,
                    counts=None, fit=None):
    """-> ordered tuple of function names. Edges stay at the edges.

    STAGE 4 (owner's ruling, 16 Nov 2026): any row may be dealt any number
    of times, once included, except the rows the section table deals at
    most once (intro, outro, coda). Those three all stand at an edge, so
    `grid.placement_findings` already refuses a second copy, and this draw
    reads no list of "once" rows: ~~a whole pattern with a "once" row twice
    was thrown away here, and a literal "bridge" kept a second bridge out
    of the cell draw~~. Both checks are gone. The first rejected exactly
    the draws placement rejects, and neither spent the rng, so every plan
    it touched is byte-equal without it (`test_plan.py`, OnceGeneration).

    `counts` is the request's `CountPolicy`. When it states any count, the
    counts are BUILT into the draw: the number of cells and each cell are
    drawn with today's odds restricted to the draws that carry those
    counts, the form's own needs folded in. `fit` is `(total, lines per
    section)`: a built draw is kept only if its sung sections can share
    that total, each kind's copies at one length (`_partition_count`).

    `form` is THE NAMED SHAPE, and it is enforced HERE because nothing else
    could (2026-08-23). It was a parameter of `make_plan` that this function
    never received, so `form=verse-chorus` printed on every plan and denied
    nothing. What it now denies is exactly what `FORM_REQUIRES` declares —
    membership, measured 178 of 178 on `corpus/song/` — and nothing else.
    The ORDER tendency is measured at 77% and left to `FORM_TENDENCIES`,
    unenforced, because a planner that refused the other 23% would be
    refusing a quarter of the corpus the number came from.

    `roster` is THE WRITER'S ALLOW-LIST (`MISSING.md` M-55): when given, no
    function outside it may appear. It is enforced by REJECTION, the same way
    the placement constraints are, so the draw stays uniform over the
    admissible set rather than being steered function by function. A roster
    the cell grammar cannot satisfy exhausts the attempts and REFUSES, which
    is the honest answer -- a planner that quietly widened the roster to find
    a plan would be answering a different request (doctrine 20).

    THE EDGES AND THE ADMISSIBILITY TEST ARE BOTH DERIVED FROM THE VOCABULARY
    (M-54). What was hardcoded: `funcs.append("intro")` before the cell loop
    and `rng.choice((None, "outro", "coda"))` after it. Those two `append`
    calls WERE the rule "an intro is first and an outro is last", enforced by
    the order of statements and written down nowhere — measured true of 84 of
    84 plans carrying an outro, and consultable by nothing.

    AND THE BODY ITSELF WAS UNCHECKED. Measured before this changed: **19 of
    300 plans violated the vocabulary's own definitions**, every one an
    `interlude` opening or closing the song — a span whose gloss is "between
    sung sections", with nothing sung on one side of it. `_CELLS` offers
    `("interlude",)` and `("solo",)` as standalone cells and nothing stopped
    one landing at an edge.
    """
    first_fns, last_fns = _edges()
    need = set(FORM_REQUIRES.get(form, ()))
    from quality import grid as _GR
    # PRUNE THE PROPOSAL, DO NOT STEER THE DRAW. Drawing uniformly from the
    # cells a roster admits is uniform over the admissible set -- the same
    # argument rejection sampling rests on, with the rejections done once
    # here instead of once per attempt. Rejecting cell by cell instead was
    # measured and it is not a tuning question, it is a correctness one:
    # `--functions=verse,chorus,outro` admits 3 of the 12 cells, so a
    # 2-6 cell body survives at ~0.25^n and REFUSED on an ordinary request.
    cells = _CELLS if roster is None else tuple(
        c for c in _CELLS if all(f in roster for f in c))
    if not cells:
        raise PlanRefused(
            f"the declared roster {sorted(roster)} admits NONE of the "
            f"{len(_CELLS)} cells the pattern grammar is built from, so no "
            f"body can be drawn from it at all. The buildable functions are "
            f"{sorted(set().union(*_CELLS))} plus the edges "
            f"{sorted(set(first_fns) | set(last_fns))}.")
    openers = (None,) + tuple(f for f in first_fns
                              if roster is None or f in roster)
    enders = (None,) + tuple(f for f in last_fns
                             if roster is None or f in roster)
    max_cells = ENVELOPE["sections"][1] if max_cells is None \
        else max_cells
    sung_hi = None if fit is None else fit[0] // fit[1]
    # BUILT ONLY WHEN A STATED COUNT CAN BIND THIS DRAW. A count no draw of
    # `max_cells` cells could miss (`sections.verse<=10**309`) changes
    # nothing, so the draw is today's, byte for byte.
    _dims, _bounds = ((), ()) if counts is None or not counts.stated else (
        _built_dims(counts, form, max_cells, sung_hi))
    built = bool(_dims)
    if built:
        if _built_min_cells(counts, form, cells, openers, enders,
                            max_cells, sung_hi) is None:
            raise NoBuiltPattern(
                f"no section pattern the planner builds carries the stated "
                f"counts ({counts['requested']}) at this length"
                + (f" under the declared roster {sorted(roster)}"
                   if roster else ""))
    for _ in range(PATTERN_ATTEMPTS):
        funcs = []
        if built:
            opener, seq, ending = _built_body(rng, counts, form, cells,
                                              openers, enders, max_cells,
                                              sung_hi)
            if opener:
                funcs.append(opener)
            for cell in seq:
                funcs.extend(cell)
            if ending:
                funcs.append(ending)
            # EVERY STATED COUNT IS CHECKED ON THE DRAW (stage 4 fix round,
            # 2026-11-18). The table builds all of them whenever it fits
            # `_BUILT_STATES`, and then this rejects nothing. A larger
            # request builds only its tightest bounds (`_built_part`), and a
            # draw that misses one of the others is redrawn here, so no
            # pattern leaves without every count.
            if not _built_ok(_bounds, _vec(_dims, funcs)):
                continue
            if fit is not None:
                _t, _per = fit
                _shape = tuple(Counter(
                    f for f in funcs if f not in ZERO_LINE_FUNCTIONS).values())
                _rest = _t - (_per - 1) * sum(_shape)
                # ... and one kind must get 2 lines or more, for the rhyme
                # group every plan carries (the `ks[f] >= 2` test below).
                if not _shape or not _partition_fits(_shape, _rest) or (
                        _per == 1 and _rest == sum(_shape)):
                    continue
        else:
            # An opener, drawn uniformly over the boundary='first' rows plus
            # the no-opener case, so adding a row to that table widens this
            # draw.
            opener = rng.choice(openers)
            if opener:
                funcs.append(opener)
            # THE CELL COUNT IS BOUNDED BY THE SONG THIS PLAN IS ALREADY
            # COMMITTED TO. `max_cells` comes from the drawn total: every
            # sung section carries at least one line, so a song of T lines
            # cannot hold more than T sung sections and therefore not more
            # than T cells. That is the derivation the old literal `(2, 6)`
            # stood in for — and it stood in for something real, since the
            # placement vocabulary's admissible fraction decays smoothly
            # with length (measured: 71% of one-cell patterns are
            # admissible, 18% at six, 0.12% at twenty-four). There is no
            # admissible CEILING to derive, only a decay, so the bound comes
            # from the song and the placement layer keeps doing the
            # rejecting.
            n_cells = rng.randint(1, max(1, max_cells))
            for _ in range(n_cells):
                funcs.extend(cells[rng.randrange(len(cells))])
            # AT MOST ONE CLOSER, and it IS derived after all — measured
            # 2026-09-18 while ruling M-54's open half under the owner's
            # delegation: `outro` and `coda` BOTH declare `boundary="last"`,
            # each with `placement_evidence` quoting its own gloss ("closes
            # the song", "a closing section"), so `grid.placement_findings`
            # already refuses either ordering —
            #
            #   ["verse", "chorus", "outro", "coda"] -> SECTION_NOT_AT_BOUNDARY
            #   ["verse", "chorus", "coda", "outro"] -> SECTION_NOT_AT_BOUNDARY
            #
            # The exclusion therefore lives in the vocabulary, one layer
            # down; this line is an optimisation that skips a draw the
            # placement layer is certain to reject.
            ending = rng.choice(enders)
            if ending:
                funcs.append(ending)
        # THE FORM'S OWN MEMBERSHIP, on the same rejection path as the
        # placement constraints. Pruning the cell grammar instead would be
        # steering the draw rather than pruning the proposal, which is the
        # correctness argument the roster block above already makes.
        if need and not need <= set(funcs):
            continue
        # THE FORM'S RECURRENCE (M-190): a required returner must be drawn
        # at least twice, or the pattern is not the form it names.
        if any(funcs.count(fn) < 2 for fn in FORM_RECURS.get(form, ())):
            continue
        if not _GR.placement_findings(list(funcs)):
            return tuple(funcs)
    raise PlanRefused(
        f"no admissible section pattern in {PATTERN_ATTEMPTS} draws"
        + (f" under the declared roster {sorted(roster)}" if roster else "")
        + (f" carrying every function `--form={form}` requires "
           f"({', '.join(sorted(need))})" if need else "")
        + (f" and drawing {', '.join(FORM_RECURS[form])} at least twice "
           f"(the form's recurrence)" if FORM_RECURS.get(form) else "")
        + (f" with the stated counts ({counts['requested']})" if built else "")
        + f". The placement constraints on `grid.SECTION_FUNCTIONS`"
        + (", the declared roster," if roster else "")
        + (", the form's membership," if need else "")
        + f" and the cell grammar `_CELLS` yielded no accepted draw within the bound — REFUSED rather "
        f"than returning a pattern the vocabulary's own definitions reject, "
        f"or quietly widening a roster the writer declared (doctrine 20).")


# ---------------------------------------------------------------- plan

# ------------------------------------------------------- the seed sweep
#
# THE LAST PRIVATE INSTRUMENT, MADE A VERB (2026-08-23, `MISSING.md` M-82,
# owner's ruling *"make it a verb"*). CLAUDE.md's standing rule 3 named this
# one and left it: *"The seed-sweep instrument (looping `make_plan` with
# filters to find a shape) stays manual for now BY THE OWNER'S PENDING
# RULING, and is named here so it cannot become a quiet fourth instrument."*
# The ruling has been made.
#
# WHY IT IS NEEDED AT ALL, and the answer is a property of the planner rather
# than a defect in it. `--functions` is an ALLOW-LIST: it PERMITS a roster and
# cannot COMPEL a draw to use it, because compelling would mean weighting the
# dice, which is the "move 37" ban. The honest way to turn a permit into a
# compel is to DRAW AGAIN — and rejection sampling from a uniform proposal is
# uniform over the accepted set, which is the same argument `_sample_pattern`
# already makes for the placement layer. A sweep is that argument spelled as
# a command.
#
# IT DOES NOT RANK, AND THAT IS THE LOAD-BEARING REFUSAL. Doctrine 7 —
# *"enforce a floor, do not order the permitted region"* — and doctrine 19,
# on an argmax over a swept parameter being biased toward whichever end of the
# sweep has more degrees of freedom. A sweep that returned "the best seed"
# would be exactly that argmax, and the score it ranked by would be the
# weighted quality score doctrine 6 forbids. So this returns the ACCEPTED SET
# in seed order, with its acceptance RATE, and nothing else.
#
# AND IT INVENTS NO CRITERIA. Every predicate reads a coordinate the plan
# ALREADY DISCLOSES, the vocabulary is CLOSED, and there are NO DEFAULTS: a
# sweep with no predicates accepts every seed that plans at all, which is
# honest and useless and is the correct behaviour. The numbers in a predicate
# are the CALLER's — `M-55`'s own principle, that a writer saying *"I want a
# chorus and a postchorus"* is making a declaration about THIS song — and the
# owner's ban on hard numbers is a ban on them in the GENERATOR, not on a
# writer stating what they want.

#: WHAT A SWEEP MAY ASK ABOUT — CLOSED (doctrine 58: an exclusion nobody
#: writes down is a threshold nobody wrote down), and every entry a
#: coordinate the emitted plan already carries. A name outside this table
#: REFUSES and prints the table, rather than being read as a filter that
#: silently matched nothing.
#:
#: The NUMERIC measures answer `<=`, `>=` and `=`; the two SET measures answer
#: `=` alone and take a comma-separated list. `before` is the one ORDER
#: measure and takes exactly two function names.
SWEEP_MEASURES = {
    "story_lineups": ("how many legal story line-ups the shape admits "
                      "— `>=1` is the seed "
                      "filter for shapes that can carry a story at all",
                      lambda p: (p.get("narrative") or {}).get(
                          "lineups", 0)),
    "lines": ("the song's total line count",
              lambda p: p["total_lines"]),
    "sections": ("how many sections the pattern drew",
                 lambda p: len(p["sections"])),
    "lines_per_section": ("the SMALLEST sung section's line count — sections "
                          "carrying no lines are not counted, because a "
                          "wordless section is not a short one",
                          lambda p: min(_sweep_sung(p).values() or [0])),
    "group": ("the deepest rhyme group's member count",
              lambda p: max([len(g.split(",")) for g in
                             str(p.get("groups") or "").split(";") if g]
                            or [0])),
    "bars_per_line": ("bars per lyric line, as drawn",
                      lambda p: p["choices"]["bars_per_line"]),
    "beats_per_line": ("how many beats a lyric line runs — the length a "
                       "listener hears",
                       lambda p: p["choices"]["meter"]["beats_per_line"]),
    "slots_per_line": ("the widest line's slot capacity",
                       lambda p: max([float(s["duration"]) * p["subdivision"]
                                      for s in p["line_slots"]] or [0])),
    "hook": ("the hook's line number, or 0 where this shape declares none. "
             "`hook>=1` asks for a song that HAS a hook, which means a shape "
             "whose hook sits in a function the plan drew more than once — a "
             "hook is defined by RETURN, so a hook slot in a function drawn "
             "once does not answer it",
             lambda p: p.get("hook_slot") or 0),
    "returns": ("how many RETURN CLASSES this plan declares — sets of lines "
                "that must come back WORD FOR WORD. `returns>=1` asks for a "
                "shape whose repeat is structural rather than something the "
                "writer has to arrange by hand, which is what makes a hook "
                "recur without a second set of rhyme pins fighting the first",
                lambda p: len([g for g in str(p.get("returns") or "").split(";")
                               if g.strip()])),
    # "binding_cap" (the density draw's cap, M-191) REMOVED 2026-10-04 with
    # the draw itself: rhymes tie only line ends (owner's ruling).
    "pins_per_line": ("the most words any one line is bound at — a "
                      "disclosure; no calibrated ceiling exists for it",
                      lambda p: max(_sweep_pins(p).values() or [0])),
    # THE MEAN, AND IT IS NOT A SECOND SPELLING OF THE MAX (`MISSING.md`
    # M-181). `pins_per_line` is a MAXIMUM over lines, so it asks "is EVERY
    # line under k" — and over a thirty-line song at a ceiling of four,
    # essentially every draw puts SOME line at the ceiling. Measured:
    # `pins_per_line<=3` accepts 0 of 39 seeds and `<=2` also 0, and the
    # sweep's own refusal then read "unreachable in this range rather than
    # merely rare" (an overclaim, dropped 2026-10-22, P3 F3). A max predicate cannot express a density preference; it
    # can only express a hard per-line cap, which the draw violates almost
    # surely at song length.
    #
    # THE MEAN IS THE COORDINATE THAT ACTUALLY SEPARATED THE SONGS. Over
    # the sixteen banked songs ~~the five a reader called listenable~~ the five
    # of M-181 (struck 2026-09-04, M-238: a reader's reaction is not evidence) measure
    # 0.72-1.50 bound words per line and the rest 2.17-2.97, and at the
    # commit those five were written the seed distribution ran min 0.08,
    # median 2.33, max 3.17 — so all five sit in the BOTTOM QUINTILE of the
    # same distribution the later songs drew from. Nothing regressed; the
    # early sitting was selecting low-density seeds by hand and the later
    # ones took what came. This predicate is that hand-selection made into
    # a verb, which is standing rule 3's whole subject.
    #
    # DENOMINATOR IS EVERY LINE, bound or not, because a plan that leaves
    # lines free is exactly what is being asked for and dropping them would
    # score a sparse plan as though it were dense.
    "bound_words_per_line": ("the MEAN words bound per line, over every "
                             "line — the density coordinate, where "
                             "`pins_per_line` is the per-line cap",
                             lambda p: (sum(_sweep_pins(p).values())
                                        / max(1, p["total_lines"]))),
    # THE THREE SCHEME COORDINATES (`MISSING.md` I-2, 2026-09-18). That
    # entry's worked example — "3 sounds, no adjacencies, at least 2
    # section-crossings" — named coordinates `quality/schemes.py` has
    # computed since it was written and no predicate could ask about. These
    # three are that residue, and they are the M-82 shape and nothing new: a
    # measure READS a coordinate the plan already discloses.
    #
    # READ, NEVER RECOMPUTED. `_sweep_coords` builds the song's partition
    # out of `choices["schemes"][fn]["rgs"]` — the code the planner DREW and
    # PRINTED — and hands it to `schemes.coordinates`, the same function the
    # `partition` verb prints from. Re-deriving the scheme here would be the
    # second planner doctrine 58 refuses, and a sweep and a plan could then
    # disagree about the same seed.
    "n_sounds": ("how many DISTINCT rhyme sounds the drawn scheme asks the "
                 "song to find — `schemes.Coordinates.n_sounds` over the "
                 "whole song, where each section INSTANCE carries its own "
                 "sounds (two verses sharing a scheme SHAPE do not thereby "
                 "share their rhymes)",
                 lambda p: _sweep_coords(p).n_sounds),
    "adjacencies": ("how many rhymes land on CONSECUTIVE lines "
                    "— `adjacencies=0` asks for a shape whose "
                    "rhymes all reach across a line",
                    lambda p: _sweep_coords(p).adjacencies),
    "crossings": ("how many pairs of rhyme blocks INTERLEAVE (each "
                  "block's lines falling between the other's, against "
                  "`nestings`, one block inside the other) — the coordinate "
                  "that separates a shape a listener has heard ten thousand "
                  "times from one nobody has used",
                  lambda p: _sweep_coords(p).crossings),
}

#: MEASURES THAT ARE REAL-VALUED, declared rather than inferred. Every other
#: measure is a COUNT and the parser refuses a non-integer for it, which is
#: the check that caught `bound_words_per_line<=1.5` on its first run. A mean
#: is not a count: refusing its natural spelling would make the coordinate
#: reachable only at integer densities, and the whole band this separates the
#: songs on (0.72-1.50 against 2.17-2.97) lies between two integers.
# Function-specific counts let callers express "five verses, four lines each"
# without private seed-search scripts. These filter draws, never rank them.
for _function in GENERATOR_ROSTER:
    SWEEP_MEASURES[f"sections.{_function}"] = (
        f"number of {_function} section instances",
        lambda p, fn=_function: sum(s["function"] == fn for s in p["sections"]))
    SWEEP_MEASURES[f"min_lines.{_function}"] = (
        f"smallest {_function} section, or zero if absent",
        lambda p, fn=_function: min([_sweep_sung(p).get(s["name"], 0)
            for s in p["sections"] if s["function"] == fn] or [0]))
    SWEEP_MEASURES[f"max_lines.{_function}"] = (
        f"largest {_function} section, or zero if absent",
        lambda p, fn=_function: max([_sweep_sung(p).get(s["name"], 0)
            for s in p["sections"] if s["function"] == fn] or [0]))

SWEEP_REAL = ("bound_words_per_line",)

#: SET measures: `uses=chorus,bridge` asks that the draw REACHED them, which
#: is the compel a roster cannot be.
SWEEP_SETS = {
    "uses": ("the functions the pattern actually drew — a roster PERMITS and "
             "this is how a caller COMPELS, by drawing again rather than by "
             "weighting the dice",
             lambda p: {s["function"] for s in p["sections"]}),
}

#: ORDER measures: `before=verse,chorus` asks that the first instance of the
#: first name precedes the first instance of the second.
#:
#: NOTE WHAT THIS IS NOT. `FORM_TENDENCIES` records that a verse precedes the
#: first chorus in 137 of 178 corpus songs and is DELIBERATELY NOT ENFORCED,
#: because a planner refusing the other 41 would refuse a quarter of the
#: corpus it was measured on. Nothing here changes that: the planner still
#: draws both orders, and a CALLER asking for one is declaring what they want
#: for THIS song. A default here would be the rate-matching that paragraph
#: refuses.
SWEEP_ORDERS = {
    "before": "the first instance of A precedes the first instance of B",
}

SWEEP_OPS = ("<=", ">=", "=")


def _sweep_sung(plan):
    """-> {section name: line count} for sections that carry lines."""
    out = {}
    for s in plan["line_slots"]:
        out[s["section"]] = out.get(s["section"], 0) + 1
    return out


def _sweep_coords(plan):
    """-> `schemes.Coordinates` for the song's own drawn rhyme partition.

    THE SCHEME IS READ OFF THE PLAN, not drawn again. Every line the plan
    sings is assigned the block its section instance's DISCLOSED code
    (`choices["schemes"][fn]["rgs"]`) puts it in, and the partition that
    makes is handed to `quality/schemes.py` — so the coordinates a sweep
    selects on and the coordinates that module reports for the same plan are
    the same numbers by construction.

    KEYED ON THE SECTION INSTANCE, which is the same ruling `end_rhyme_groups`
    makes one layer over: one code per FUNCTION means every instance of a
    function has the same scheme SHAPE, and treating two verses as sharing
    their actual rhyme sounds would be this measure deciding something the
    planner never declared. So VERSE1's `A` and VERSE2's `A` are two sounds.

    A LINE WHOSE INSTANCE HAS NO USABLE CODE IS A SINGLETON, never dropped: a
    scheme layer reads an unrhymed line as its own block (`schemes.parse`,
    "an unrhymed line is a SINGLETON BLOCK, not a missing value"), and
    dropping it would shorten the song the coordinates describe.
    """
    prescribed = (catalog_contract(plan) or {}).get("rhymeGroups")
    if prescribed:
        classes = {line: group for group, members in enumerate(prescribed) for line in members}
        # Each open ending contributes a singleton for partition statistics.
        for line in catalog_contract(plan).get("openRhymeLines", ()):
            classes[line] = -line
        return SC.coordinates(tuple(classes[line] for line in sorted(classes)))
    schemes = (plan.get("choices") or {}).get("schemes") or {}
    per = {}
    for s in plan.get("line_slots") or []:
        per.setdefault(s["section"], []).append(s)
    keys = {}
    for name, slots in per.items():
        slots = sorted(slots, key=lambda s: s["line"])
        code = (schemes.get(name) or schemes.get(slots[0]["function"]) or {}).get("rgs") or ()
        for i, s in enumerate(slots):
            keys[s["line"]] = ((name, code[i]) if len(code) == len(slots)
                               else ("", s["line"]))
    return SC.coordinates(tuple(keys[ln] for ln in sorted(keys)))


def _sweep_pins(plan):
    """-> {line: how many words this line is bound at}."""
    out = {}
    for group in str(plan.get("groups") or "").split(";"):
        for member in group.split(","):
            member = member.strip()
            if member:
                ln = int(member.partition(".")[0])
                out[ln] = out.get(ln, 0) + 1
    return out


def parse_sweep_want(text):
    """'sections<=6' -> ('sections', '<=', '6'). REFUSES anything else.

    The refusal prints the vocabulary, because a predicate silently read as
    matching nothing and a predicate that refuses look identical in the
    accepted set — and the first would have a caller believe their
    declaration was applied (doctrine 20).
    """
    raw = str(text).strip()
    for op in SWEEP_OPS:
        name, sep, val = raw.partition(op)
        if not sep:
            continue
        name, val = name.strip(), val.strip()
        known = set(SWEEP_MEASURES) | set(SWEEP_SETS) | set(SWEEP_ORDERS)
        if name not in known:
            raise PlanRefused(
                f"{raw!r} asks about {name!r}, which is not a coordinate a "
                f"sweep can read. Declared: "
                f"{', '.join(sorted(known))}.")
        if name in SWEEP_SETS or name in SWEEP_ORDERS:
            if op != "=":
                raise PlanRefused(
                    f"{raw!r}: {name!r} answers '=' and nothing else — it "
                    f"names functions, and functions do not compare.")
            # A name no pattern can draw makes the predicate false on every
            # seed: refused by name, as an unknown measure already is.
            fns = [x.strip() for x in val.split(",") if x.strip()]
            unknown = [f for f in fns if f not in GENERATOR_ROSTER]
            if unknown:
                raise PlanRefused(
                    f"{raw!r} names {unknown}, which no plan draws. "
                    f"Drawable: {', '.join(sorted(GENERATOR_ROSTER))}.")
            if name in SWEEP_ORDERS and len(fns) != 2:
                raise PlanRefused(
                    f"{raw!r}: {name!r} takes exactly two functions, A,B.")
        elif name in SWEEP_REAL:
            try:
                if not math.isfinite(float(val)):
                    raise ValueError("non-finite predicate")
            except ValueError:
                raise PlanRefused(
                    f"{raw!r}: {name!r} is a real-valued measure and "
                    f"{val!r} is not a number.")
        elif not re.fullmatch(r"-?[0-9]+", val):
            # `str.isdigit` admits superscripts ("²") that `int` refuses.
            raise PlanRefused(
                f"{raw!r}: {name!r} is a count and {val!r} is not an "
                f"integer.")
        if not val:
            raise PlanRefused(f"{raw!r} declares no value.")
        return name, op, val
    raise PlanRefused(
        f"{raw!r} carries none of {', '.join(SWEEP_OPS)}. A predicate is "
        f"NAME<=N, NAME>=N or NAME=VALUE.")


def sweep_holds(plan, want):
    """-> True if this plan satisfies one parsed predicate."""
    name, op, val = want
    if name in SWEEP_ORDERS:
        a, _, b = val.partition(",")
        fns = [s["function"] for s in plan["sections"]]
        if a.strip() not in fns or b.strip() not in fns:
            return False
        return fns.index(a.strip()) < fns.index(b.strip())
    if name in SWEEP_SETS:
        have = SWEEP_SETS[name][1](plan)
        return all(x.strip() in have for x in val.split(",") if x.strip())
    # A real-valued measure compares as a REAL. `int(val)` here would have
    # silently truncated `<=1.5` to `<=1` — a predicate the caller did not
    # declare, applied without saying so (`MISSING.md` M-181).
    cast = float if name in SWEEP_REAL else int
    got, n = SWEEP_MEASURES[name][1](plan), cast(val)
    return got <= n if op == "<=" else got >= n if op == ">=" else got == n


def sweep(seeds, wants=(), **plan_kw):
    """-> {accepted, refused, planned, wants, seeds, passed, refusals}.

    REJECTION, NOT SELECTION (doctrine 7). `accepted` is every seed whose
    plan satisfies every predicate, IN SEED ORDER — no ranking, no score, no
    "best". A sweep that ordered the permitted region would be the argmax
    doctrine 19 refuses and the weighted quality score doctrine 6 forbids.

    THREE COUNTS, NEVER SUMMED (doctrine 79): `planned` is how many seeds
    produced a plan at all, `refused` how many `make_plan` itself turned down
    (an unattainable request, or the joint gate), and `accepted` how many of
    the planned ones the predicates kept. A refusal is not a rejection and
    charging one to the other would blame the predicates for the envelope.

    WHAT EMPTIED THE WINDOW (P3 F3, #519 6349551161). `passed[i]` is how
    many planned seeds `wants[i]` held for ON ITS OWN, in declared order: a
    window a combination empties shows no zero, but a predicate that alone
    holds for none does. `refusals` groups the refused seeds by the
    planner's reason (its first line, whole) and its scope, "seed" for a
    `SeedRefused` (another seed may plan) or "request" for any other refusal
    (another window refuses the same way until the request changes), each
    group's seeds in seed order; `text` is the complete refusal of the
    group's first seed, for the lines after the first.

    A PLAN IS A PURE FUNCTION OF ITS REQUEST, including the seed and count
    policy. This returns SEEDS and no plans: the caller repeats the same
    request and predicates with an accepted seed to obtain that artifact.
    Sweep does not condition the draw to make a failing predicate pass,
    with one exception since stage 4: stated section counts
    (`sections`, `sections.<row>`) reach every seed's draw through
    `_recurrence_wants` and are built into it, as they are for `make_plan`
    on the same seed, so a sweep and a plan of one seed agree.
    """
    seeds = list(seeds)
    wants = list(wants)
    # THE SEEDS ARE INDEPENDENT AND THE SWEEP IS THE FLOOR OF TWO CI JOBS
    # (2026-09-05, `MISSING.md` M-244). A plan is a pure function of its
    # seed, so the loop below is embarrassingly parallel and was serial:
    # `plan --sweep=1-1600` ran 480 s inside `test_verbs.py` §40 and was that
    # job's longest section — the floor no shard count beats — and
    # `test_plan.py` §10 pays the same loop over 680 seeds. Workers are a
    # SHAPE coordinate and never a semantics one: the result is assembled in
    # SEED ORDER whatever finished first (doctrine 66), each worker sees only
    # its own seed, and `SWEEP_WORKERS=1` is byte-identical to the serial
    # loop. The default is the runner's width capped at four — and ONE when
    # the caller is already inside a parallel pool (the CI `suites` shard
    # sets it), because four workers inside a four-wide loop is the
    # eight-on-four oversubscription M-182 measured.
    _w = int(os.environ.get("SWEEP_WORKERS", "0") or 0) or min(
        4, os.cpu_count() or 1)
    if _w > 1 and len(seeds) >= 2 * _w:
        import concurrent.futures as _cf
        with _cf.ProcessPoolExecutor(max_workers=_w) as _ex:
            rows = list(_ex.map(_sweep_one, ((s, wants, plan_kw)
                                             for s in seeds)))
    else:
        rows = [_sweep_one((s, wants, plan_kw)) for s in seeds]
    accepted = [s for s, st, held, _ in rows if st == "planned" and all(held)]
    planned = sum(1 for _, st, _, _ in rows if st == "planned")
    refused = sum(1 for _, st, _, _ in rows if st == "refused")
    passed = [sum(1 for _, st, held, _ in rows if st == "planned" and held[i])
              for i in range(len(wants))]
    groups = {}
    for s, st, _, why in rows:
        if st == "refused":
            scope, reason, text = why
            groups.setdefault((scope, reason, text), []).append(s)
    refusals = [{"scope": scope, "reason": reason, "text": text,
                 "seeds": seeds}
                for (scope, reason, text), seeds in groups.items()]
    return {"accepted": accepted, "planned": planned, "refused": refused,
            "wants": wants, "seeds": len(seeds), "passed": passed,
            "refusals": refusals}


def _sweep_one(job):
    """-> (seed, 'planned' | 'refused', held, why) for ONE seed of `sweep`.

    `held` is each predicate's own result, every one evaluated rather than
    stopping at the first failure; `why` is (scope, first line of the
    reason, the whole reason) for a refusal. Module-level so a worker process
    can reach it;
    returns plain data so a refusal travels back with its reason rather
    than as an exception stripped of its seed."""
    s, wants, plan_kw = job
    try:
        p = make_plan(seed=s, _recurrence_wants=wants, **plan_kw)
    except PlanRefused as exc:
        scope = ("seed" if isinstance(exc, SeedRefused)
                 else "repeat" if isinstance(exc, ToolUnanswered)
                 else "request")
        # THE REASON IS THE REFUSAL'S WHOLE FIRST LINE (writer plan, stage 2).
        # It was cut at 240 characters, which is mid-word in every refusal a
        # one-function roster draws: a caller read "...with tee" and could
        # ask for no more. The complete text travels beside it.
        text = str(exc)
        return (s, "refused", [], (scope, text.split("\n", 1)[0], text))
    return (s, "planned", [sweep_holds(p, w) for w in wants], None)




def _want_candidates(seed, kw):
    """Yield (candidate seed, plan or SeedRefused) over the bounded candidate
    sequence `make_plan` walks under wants it must condition the draw on.
    A refusal of the REQUEST reads no seed, so another candidate would meet
    it again: it propagates at once, as it does without wants."""
    rng = random.Random(seed)
    for attempt in range(64):
        candidate_seed = seed if attempt == 0 else rng.getrandbits(64)
        try:
            yield candidate_seed, _make_plan_candidate(candidate_seed, **kw)
        except SeedRefused as exc:
            yield candidate_seed, exc


def group_types_to_relations(group_types, relations=None):
    """-> `relations` by group label, with each `group_types` entry added.

    `group_types` is the website's per-group choice (`src/pages/lyrics.js`,
    `[{group, type}]`): `group` is a 1-based group number and `type` a
    REGISTRY INDEX, the type's position in `relations.REGISTRY`, so a type's
    name never travels. Each entry becomes an explicit choice for the plan's
    group of that number, spelled `schema:<registry name>` as the mandate
    carries it. An index outside the registry, a group number below 1, or a
    group named twice with two different types refuses by name."""
    out = dict(relations or {})
    names = list(_RL.REGISTRY)
    for e in group_types or ():
        if not isinstance(e, dict) or "group" not in e or "type" not in e:
            raise PlanRefused(f"group_types entry {e!r} is not "
                              f"{{group: N, type: INDEX}}")
        # INTEGERS ONLY, NEVER COERCED (3PO's review of #630): `int()` would
        # read 1.7 as group 1 and JSON `true` as type 1, a different choice
        # from the one sent. A boolean is refused although Python counts it
        # an int.
        for key in ("group", "type"):
            v = e[key]
            if isinstance(v, bool) or not isinstance(v, int):
                raise PlanRefused(
                    f"group_types entry {e!r}: `{key}` must be a whole number "
                    f"(got {type(v).__name__} {v!r}); it is not rounded or "
                    f"coerced")
        g, t = e["group"], e["type"]
        if g < 1:
            raise PlanRefused(f"group_types names group {g}; groups are "
                              f"numbered from 1")
        if not 0 <= t < len(names):
            raise PlanRefused(f"group_types names type index {t}; the "
                              f"registry's indices run 0 to {len(names) - 1}")
        label = SC.label((g - 1,))
        want = f"schema:{names[t]}"
        if out.get(label) not in (None, want):
            raise PlanRefused(f"group {g} ({label}) is given two different "
                              f"types")
        out[label] = want
    return out


def catalog_contract(plan):
    """-> the catalog contract `plan` was laid out from, or None: the one its
    request named (`request.song_form`), or, when the request named no shape,
    the one its seed drew (`choices.drawn_shape.contract`).

    THE REQUEST RECORDS WHAT WAS SENT (2026-12-08). A plan whose request named
    no shape keeps the contract its seed drew beside the draw, not in the
    request, so the request it records plans it again, the draw included
    (`make_plan(**plan["request"]) == plan`). Every reader of a plan's catalog
    contract reads it here."""
    named = (plan.get("request") or {}).get("song_form")
    if named:
        return named
    return ((plan.get("choices") or {}).get("drawn_shape") or {}).get("contract")


def _want_limits(wants):
    """-> {"maxLines": n, "maxSections": m} from the parsed wants' upper
    bounds on lines and sections (`<=` or `=`), or None when they set none."""
    limits = {}
    for name, op, value in wants or ():
        key = {"lines": "maxLines", "sections": "maxSections"}.get(name)
        if key and op in ("<=", "="):
            limits[key] = min(int(value), limits.get(key, int(value)))
    return limits or None


def _plan_drawn_shape(seed, **kw):
    """-> the plan for `seed` in the first catalog shape, in the seed's own
    order (`catalog_order.order`), that plans this request at this seed.

    The order is fixed by the seed alone, so the same seed and request give
    the same shape every time, at planning and again at grading. A shape
    that refuses is passed over and named in the plan's
    `choices.drawn_shape.refused`; when every shape refuses, the request is
    refused with every distinct reason the shapes gave and how many gave it,
    most first. ~~The first shape's reason alone~~ (2026-12-07): the first
    shape tried is the seed's, not the request's, and its reason could hide
    the one most shapes gave. When any shape refused only what this seed
    drew (`SeedRefused`), another seed may plan the request, and the
    refusal says so by being a `SeedRefused` itself."""
    from quality import catalog_order
    refused = []
    seed_only = False
    limits = None
    taken = None
    # The settings that fit a requested length (3PO's review of #1063):
    # with none requested, every setting, as before.
    lines = kw.get("lines")
    try:
        contracts = catalog_order.order(seed, lines=lines)
    except catalog_order.CountDrawUnread as exc:
        # The catalog's `node` child gave no answer: refused with the same
        # call as the next one, never a traceback.
        raise ToolUnanswered(str(exc)) from None
    if kw.get("wants"):
        # A sweep tries the seed across shapes before conditioning any draw.
        recurrence = kw.get("_recurrence_wants")
        if recurrence is None:
            recurrence = kw["wants"]
        try:
            base = _plan_drawn_shape(seed, **dict(
                kw, wants=(), _recurrence_wants=recurrence))
        except ToolUnanswered:
            raise
        except PlanRefused:
            base = None
        if base is not None and all(sweep_holds(base, w) for w in kw["wants"]):
            # Replay the original setting, keeping the skipped shapes as evidence.
            refused = base["choices"]["drawn_shape"]["refused"]
            contracts = [contracts[len(refused)]]
            # ...and the count setting it took, so the conditioned plan
            # lands on the very setting the sweep accepted.
            taken = (base["choices"]["drawn_shape"].get("counts_draw")
                     or {}).get("tried")
        else:
            # The request's own bounds on lines and sections narrow the range
            # each count is drawn over, so a draw does not land outside them.
            limits = _want_limits(kw["wants"])
    for listed in contracts:
        # A setting with more than one count path takes counts drawn by this
        # seed (`catalog_order.drawn_counts`): the ready settings in the order
        # drawn, the first that plans. The record goes in the plan. A listed
        # setting keeps one entry in `refused` however many were tried, so a
        # sweep's replay above finds it by position.
        try:
            drawn_settings, counts_draw = catalog_order.drawn_counts(
                listed, seed, lines, limits)
        except catalog_order.CountDrawUnread as exc:
            raise ToolUnanswered(str(exc)) from None
        if taken:
            drawn_settings = drawn_settings[taken - 1:taken]
        if not drawn_settings:
            # With no stated length the miss is this seed's draw, and another
            # seed may draw a ready setting. With a stated length the draw
            # ends on the settings the length filter kept, which no seed
            # changes, so an empty answer there is the request's own.
            seed_only = seed_only or lines is None
            refused.append({"id": listed["id"],
                            "variant": listed.get("variant", 0),
                            "reason": ("no count vector of this setting was "
                                       "drawn ready at this seed"
                                       if lines is None else
                                       "no count vector of this setting is "
                                       f"ready at {lines} lines")})
            continue
        plan = None
        reasons = []
        for contract in drawn_settings:
            try:
                plan = make_plan(seed, song_form=contract, **kw)
                break
            except PlanRefused as exc:
                seed_only = seed_only or isinstance(exc, SeedRefused)
                reasons.append(str(exc).split("\n", 1)[0])
        if plan is None:
            # Every drawn setting was tried; each distinct reason is kept,
            # the first one drawn leading.
            refused.append({"id": listed["id"],
                            "variant": listed.get("variant", 0),
                            "reason": reasons[0],
                            **({"reasons": list(dict.fromkeys(reasons))}
                               if len(set(reasons)) > 1 else {})})
            continue
        if counts_draw:
            counts_draw = dict(counts_draw, tried=taken or len(reasons) + 1)
        # The request is what was sent: no shape and no contract, so it
        # draws this one again (`catalog_contract` reads it from here).
        plan["request"]["form"] = None
        drawn = plan["request"].pop("song_form", contract)
        plan["choices"]["drawn_shape"] = {
            "id": contract["id"], "variant": contract.get("variant", 0),
            "policy": "no shape named: catalog forms in an order drawn by "
                      "the seed, one setting each"
                      + (f" of those that fit {lines} lines"
                         if lines is not None else "")
                      + "; the first that plans",
            "refused": refused, "contract": drawn,
            **({"counts_draw": counts_draw} if counts_draw else {})}
        return plan
    counts = Counter(r["reason"] for r in refused)
    said = "; ".join(f"{reason} ({n} shape{'' if n == 1 else 's'})"
                     for reason, n in sorted(counts.items(),
                                             key=lambda kv: (-kv[1], kv[0])))
    # The seed is not in the sentence: one request refused alike at several
    # seeds reads as one reason, which a sweep groups by its text.
    # ~~"all N were refused"~~ (3PO's review of #1063): the draw tries one
    # setting of each form, not every setting, and the refusal says so.
    fit = f" that fit {lines} lines" if lines is not None else ""
    raise (SeedRefused if seed_only else PlanRefused)(
        f"no catalog shape plans this request: one setting of each of the "
        f"{len(refused)} catalog forms{fit} was tried, in this seed's order, "
        f"and all were refused. Their reasons, most first: {said}")


def make_plan(seed, form=None, lines=None, relation=None,
              functions=None, title=None, narrative=None, wants=(), melody=None,
              relations=None, group_types=None, _recurrence_wants=None, song_form=None):
    """Plan under explicit brief predicates; never supply aesthetic defaults.

    The existing closed sweep vocabulary is also accepted at the generation
    entrance. Length, section count and minimum stanza size condition the
    feasible draw directly. Remaining predicates reject complete candidates.
    Candidate seeds and every rejection are disclosed; no candidates are ranked.
    """
    if _EDGE_VERDICTS.get() is None:
        # One dict for this call and the plans it makes, gone when it ends.
        _call = dict(locals())
        token = _EDGE_VERDICTS.set({})
        try:
            return make_plan(**_call)
        finally:
            _EDGE_VERDICTS.reset(token)
    if seed is None:
        raise PlanRefused("a plan needs an explicit integer `seed`, given to "
                          "lyric_plan or lyric_grade")
    if relation:
        # NO WHOLE-SONG RHYME KIND (owner's ruling, 2026-12-07, "Remove the
        # setting"): a plan takes no one rhyme kind for every group. The
        # seed draws each group's kind: a kind that rhymes at both line ends
        # for a group the shape sets at line ends, any eligible kind for
        # every other group. Lyrics someone pasted are graded under a
        # declared relation; a plan is not. The message names no field: the
        # tools no longer take one for this (`test_flag_free_messages`).
        raise PlanRefused(
            f"a song plan takes no single rhyme kind for the whole song "
            f"(here {relation!r}): the seed draws each rhyme's kind. A rhyme "
            f"the shape sets at line ends draws a kind that rhymes at both "
            f"line ends; any other rhyme draws from every eligible kind. "
            f"Plan without a whole-song rhyme kind.")
    if not form and song_form is None:
        # NO SHAPE NAMED: A CATALOG SHAPE DRAWN BY THE SEED (owner's ruling,
        # 2026-12-07, "Yes if one is not named pick with a seed"). ~~`form =
        # form or DEFAULT_FORM`, the built-in `open`~~ gave every such plan
        # one built-in shape.
        # A REQUEST THAT CONTRADICTS ITSELF ON LENGTH is refused before any
        # shape is tried, naming the declarations, as a named shape refuses
        # it (`_make_plan_candidate`): no shape can change the line count a
        # request rules out, and a list of every shape's own reason would
        # hide which declaration to change.
        _ws = ([w for w in wants.split(";") if w.strip()]
               if isinstance(wants, str) else list(wants or ()))
        parsed = [parse_sweep_want(w) if isinstance(w, str)
                  else parse_sweep_want("".join(w)) for w in _ws]
        _len_wants = [x for x in parsed if x[0] == "lines"]
        t_lo, t_hi = ENVELOPE["total_lines"]
        _totals = set(range(t_lo, t_hi + 1))
        for _n, _op, _v in _len_wants:
            _v = int(_v)
            _totals = {k for k in _totals if (k <= _v if _op == "<=" else
                                              k >= _v if _op == ">=" else
                                              k == _v)}
        if _len_wants and (not _totals or (lines is not None
                                           and lines not in _totals)):
            _read = ([f"lines={lines}"] if lines is not None else []) + [
                f"want {n}{op}{v}" for n, op, v in _len_wants]
            raise PlanRefused(
                "the declared line constraints have no feasible total: "
                + "; ".join(_read)
                + " leave(s) no line count any catalog shape can be planned at")
        return _plan_drawn_shape(
            seed, lines=lines, relation=relation, functions=functions,
            title=title, narrative=narrative, wants=parsed, melody=melody,
            relations=relations, group_types=group_types,
            _recurrence_wants=_recurrence_wants)
    if isinstance(wants, str):
        wants = [p for p in wants.split(";") if p.strip()]
    parsed = [parse_sweep_want(w) if isinstance(w, str) else
              parse_sweep_want("".join(w)) for w in wants]
    recurrence_wants = parsed if _recurrence_wants is None else _recurrence_wants
    # NO BUILT-IN FORM UNDER A CATALOG SHAPE (owner's ruling, 2026-12-14:
    # anything not given is drawn by seed). ~~`form = form or DEFAULT_FORM`~~
    # wrote one built-in name into every catalog plan that named none. The
    # catalog shape, named or drawn by the seed, is the form; a built-in form
    # adds requirements only when the request names one, so with none named
    # the plan carries none (`request.form` is None: nobody said) and no
    # built-in requirement is checked.
    form = form or None
    if group_types:
        # THE REQUEST RECORDS WHAT WAS SENT. The plan is drawn from the
        # choices resolved into `relations`; the request also keeps
        # `group_types` as given, so the connector's receipts can hold a later
        # grade or revise to the same choice and put it back on a call that
        # leaves it out. A plan with no `group_types` is unchanged.
        plan = make_plan(seed, form=form, lines=lines, relation=relation,
                         functions=functions, title=title,
                         narrative=narrative, wants=wants, melody=melody,
                         _recurrence_wants=recurrence_wants, song_form=song_form,
                         relations=group_types_to_relations(
                             group_types, relations) or None)
        plan["request"]["group_types"] = [
            {"group": e["group"], "type": e["type"]} for e in group_types]
        return plan
    kw = dict(form=form, lines=lines, relation=relation, functions=functions,
              title=title, narrative=narrative, _wants=parsed, melody=melody,
              _recurrence_wants=recurrence_wants,
              relations=relations)
    if song_form is not None:
        kw["song_form"] = song_form
    if not parsed:
        if melody is not None:
            return _make_plan_candidate(seed, **kw)
        return _redraw_past_joint_gate(seed, kw)
    # THE SEED'S OWN PLAN FIRST. `sweep` judges each seed's plan drawn
    # with recurrence policy but WITHOUT draw conditioning (a filter over
    # seeds, M-79), and the wants below
    # narrow the draw itself, which moves the rng: a seed the sweep accepted
    # came back from `lyric_plan` with the same want as a different song
    # under the same candidate seed, undisclosed (seed 31 under `lines<=60`:
    # 18 lines judged, 12 delivered). So the plan `plan --seed=N` makes is
    # returned whenever it already satisfies every want, and the draw is
    # conditioned only when it does not.
    try:
        base = make_plan(seed, form=form, lines=lines, relation=relation,
                         functions=functions, title=title,
                         narrative=narrative, melody=melody,
                         _recurrence_wants=recurrence_wants, relations=relations, song_form=song_form)
    except SeedRefused:
        base = None
    if base is not None and all(sweep_holds(base, w) for w in parsed):
        # Keep the swept shape, but retain the declarations supplied to this
        # request: the base was generated without wants. Creation receipts
        # and later grading compare this request, not the selection notes.
        base["request"]["wants"] = ["".join(w) for w in parsed]
        redraw = base["choices"].get("seed_redraw")
        attempts = (redraw["refused"] if redraw else []) + [
            {"seed": redraw["candidate_seed"] if redraw else str(seed),
             "status": "accepted", "failed": []}]
        base["choices"]["brief_selection"] = {
            "wants": ["".join(w) for w in parsed], "attempts": attempts,
            "candidate_seed": attempts[-1]["seed"],
            "policy": "the seed's own plan satisfies every want; the draw "
                      "was not conditioned"}
        base["writer_brief"] = writer_brief(base)
        return base
    # Candidate seeds are 64-bit, so they are DISCLOSED as decimal strings,
    # as `_redraw_past_joint_gate` discloses its own: an integer past 2**53
    # is rounded by the connector's JSON.parse and names a different song
    # (Jony 6347921225, 3PO 6348036141). The rng keeps integers.
    attempts, edge = [], None
    for candidate_seed, plan in _want_candidates(seed, kw):
        if isinstance(plan, Exception):
            # The counts fit only with a wordless section at an edge they
            # do not deal (`_wordless_edges`, on the candidate's miss).
            edge = edge or getattr(plan, "wordless_edges", None)
            # THE FACT, NOT THE ADVICE (writer plan, stage 2). A candidate's
            # refusal is quoted by its first line. The line after it says
            # "Another seed may plan", which is true of one candidate and
            # would be false in the mouth of the refusal below: that one is
            # about the request, after 64 candidates.
            attempts.append({"seed": str(candidate_seed), "status": "refused",
                             "reason": str(plan).split("\n", 1)[0]})
            continue
        failed = ["".join(w) for w in parsed if not sweep_holds(plan, w)]
        attempts.append({"seed": str(candidate_seed),
                         "status": "rejected" if failed else "accepted",
                         "failed": failed})
        if failed:
            continue
        plan["request"]["seed"] = seed
        plan["choices"]["brief_selection"] = {
            "wants": ["".join(w) for w in parsed], "attempts": attempts,
            "candidate_seed": str(candidate_seed),
            "policy": "first satisfying candidate; no ranking"}
        plan["writer_brief"] = writer_brief(plan)
        return plan
    # WHAT FITS, AND WHETHER THIS SEED PLANS WITH IT (2026-11-18, stage 4
    # fix round): when the counts fit only with a wordless section at an
    # edge they do not deal, the request is planned again with that row
    # stated, and the refusal says what came of it. Any other miss reads
    # as before.
    said = ""
    if edge and not _WORDLESS_PROBE.get():
        def attempt(row, w):
            extra = [(f"sections.{row}", "=", str(w))]
            try:
                make_plan(seed, form=form, lines=lines, relation=relation,
                          functions=functions, title=title,
                          narrative=narrative, wants=parsed + extra,
                          melody=melody, relations=relations,
                          _recurrence_wants=list(recurrence_wants) + extra)
            except PlanRefused as exc:
                return (str(exc).split("\n", 1)[0]
                        .split("; outcomes=", 1)[0].rstrip("."))
            return ""
        said = f"{edge[0]}, and {_wordless_tried(edge[1], attempt)}; "
    raise PlanRefused(
        f"brief predicates found no accepted plan in {len(attempts)} bounded "
        f"candidate draws; declared wants={[ ''.join(w) for w in parsed ]}; "
        f"{said}outcomes={attempts}")


def _redraw_past_joint_gate(seed, kw):
    """-> the plan for `seed`, or for the first candidate after it that the
    JOINT GATE accepts. Option (b), 2026-10-22.

    WHY. Under the equal-weight beat draw a two-beat line at one bar and
    subdivision 1 can leave a line one slot holding a rhyme binding, which
    the gate refuses (`NO_FREE_WORD`): 572 of 20,000 default seeds. Refusing
    those seeds on every raw surface (exit 2, a message naming no call) is a
    cost the writer pays for a property of the dice, so a refused draw is
    redrawn instead.

    THREE CONDITIONS (BB8 6332268019; 3PO 6332168823, 6332276891):
      1. ONLY the joint gate's refusal (`JointRefused`) is redrawn, and ONLY
         when the meter was drawn: `make_plan` routes a declared melody past
         this function. A refusal of the REQUEST (form, lines, roster, a
         melody) is raised at once, never after 64 draws.
      2. THE REDRAW IS DISCLOSED: `choices.seed_redraw` names every refused
         candidate with its codes, the accepted candidate, the bound and the
         policy, and the plan verb prints it. A plan whose first draw passes
         is returned exactly as the candidate planner made it, byte for byte
         within this tree (its explanatory strings differ from the tree
         before option (b)): only refused seeds re-deal.
      3. `request.seed` STAYS THE CALLER'S, as the wants path keeps it, so
         `plan --seed=N` reproduces the same redraw.
    The candidates are the wants path's own sequence (`seed`, then
    `random.Random(seed).getrandbits(64)` per attempt), so a plan with wants
    at seed N walks the same candidates a sweep walked without them; it
    lands on the same one only when its wants accept that candidate, since
    wants that condition the draw can refuse it (seed 130 with
    `lines<=400`, Jony 6347921225).

    SEEDS ARE DISCLOSED AS STRINGS. A candidate is a 64-bit integer, past
    what a JSON double holds exactly, and the connector parses the plan
    with JSON.parse: an integer would come back rounded and name a
    different song (Jony 6347921225). `request.seed`, the caller's own, is
    unchanged.

    WHAT IT COSTS, STATED: a delivered plan is the draw CONDITIONED ON THE
    GATE ACCEPTING IT — the weighted proposal conditioned on acceptance, not
    exactly the approved draw. A two-beat line falls
    from 8.8% of draws to about 6% of plans, and a two-beat line at one bar,
    subdivision 1 does not appear where a rhyme is bound to it. Exhausting
    the bound raises `PlanRefused` saying so: a sampling outcome, not proof
    that the request cannot be built."""
    rng = random.Random(seed)
    refused = []
    # THE LENGTH THE FIRST CANDIDATE DREW IS KEPT (D7, 3PO's review of #630),
    # on this default (no-wants) path only: with no declared `lines`, every
    # later candidate is handed the first draw's total, so a redraw re-deals
    # the shape and never the length. The wants path is unchanged.
    drawn = {}
    for attempt in range(REDRAW_BOUND):
        candidate_seed = seed if attempt == 0 else rng.getrandbits(64)
        try:
            plan = _make_plan_candidate(
                candidate_seed, **kw,
                _total=(drawn.get("total") if attempt else None),
                _drawn=(drawn if attempt == 0 else None))
        except JointRefused as exc:
            refused.append({"seed": str(candidate_seed), "status": "refused",
                            "codes": list(exc.codes),
                            "findings": list(exc.findings)})
            continue
        if not refused:
            return plan
        plan["request"]["seed"] = seed
        plan["choices"]["seed_redraw"] = {
            "refused": refused, "candidate_seed": str(candidate_seed),
            "bound": REDRAW_BOUND,
            "length_kept": (drawn.get("total")
                            if kw.get("lines") is None else None),
            "policy": ("the joint gate refused the requested seed's draw; "
                       "candidates follow random.Random(seed).getrandbits(64), "
                       "and the first the gate accepts is the plan; no "
                       "ranking; with no declared length every candidate "
                       "keeps the length the first one drew")}
        plan["writer_brief"] = writer_brief(plan)
        return plan
    # A chosen group no candidate drew is the REQUEST's cause, named first
    # (BB8, #519): the group number and the most groups any candidate drew.
    absent = [f for r in refused for f in r["findings"]
              if f.get("code") == "TYPE_GROUP_ABSENT"]
    if absent and len(absent) == len(refused):
        nums = sorted({g for f in absent for g in f.get("groups", ())})
        raise SeedRefused(
            f"a type is chosen for group(s) {', '.join(map(str, nums))}, and "
            f"no candidate draw for seed {seed} has that many groups (the "
            f"most any drew: {max(f['drawn'] for f in absent)}) — choose a "
            f"type for a group the plan draws, or try another seed; "
            f"outcomes={refused}")
    raise SeedRefused(
        f"the joint gate refused all {REDRAW_BOUND} candidate draws for seed "
        f"{seed}; this is a bounded sample, not proof that the request cannot "
        f"be built — try another seed; outcomes={refused}")


def _mandate_limits(_wants):
    _max_sections = min([ENVELOPE["sections"][1]] + [int(v) for n, op, v in _wants
                             if n == "sections" and op in ("<=", "=")])
    # No group-size limit unless the writer declares one (`group<=N`).
    _max_group = min([float("inf")] + [int(v) for n, op, v in _wants
                             if n == "group" and op in ("<=", "=")])
    if _max_sections < 1 or _max_group < 2:
        # NAMES THE BOUND IT READ (writer plan, stage 2): the predicate, not
        # "section/group bounds".
        _read = [f"want {n}{op}{v}" for n, op, v in _wants
                 if op in ("<=", "=") and (
                     (n == "sections" and int(v) < 1)
                     or (n == "group" and int(v) < 2))]
        raise PlanRefused(
            "the declared " + "; ".join(_read) + " cannot carry the required "
            "song mandate: a plan has at least 1 section and one rhyme group "
            "of at least 2 lines")
    return _max_sections, _max_group


def _catalog_sections(catalog, recurrence, _max_sections):
    # A declared sequence can carry wordless sections beyond the drawn
    # grammar's section-per-line ceiling. Its resolver validates the
    # actual placement, form and lengths; counts must describe that
    # sequence, not a hypothetical pattern the sampler could draw.
    # This is a plan refusal, not a seed refusal, and that holds only
    # because the seed never chooses WHICH sections the catalog form
    # has: `resolve_catalog_shape` (quality/catalog_shape.py) takes its
    # section list from the contract as written, and `rng` draws the
    # total, the bars and the line shares alone. The count atoms (`sections`, `sections.<row>`)
    # read that list, so every seed answers them alike. If the resolver
    # ever lets the seed add, drop or choose a section, a miss here
    # depends on the seed and must be raised as `SeedRefused`, as the
    # resolver's tag-length miss is.
    for atom in recurrence["atoms"]:
        want = parse_sweep_want(atom)
        if not sweep_holds(catalog, want):
            observed = SWEEP_MEASURES[want[0]][1](catalog)
            raise PlanRefused(
                f"{atom} can't be met: the declared catalog has "
                f"{want[0]}={observed}")
    if len(catalog["sections"]) > _max_sections:
        raise PlanRefused("requested section limit conflicts with the catalog form")


def _checked_melody(melody):
    from quality.melody import validate_melody
    try:
        melody = validate_melody(melody)
    except ValueError as exc:
        raise PlanRefused(str(exc)) from exc
    return melody


def _catalog_groups(song_form, _max_group):
    terminal_groups = song_form["rhymeGroups"] if song_form else []
    if any(len(g) > _max_group for g in terminal_groups):
        raise PlanRefused("the prescribed rhyme group exceeds the requested group size")
    return terminal_groups


def _terminal_bindings(paired_groups, relations, relation):
    from quality.catalog_shape import terminal_rhyme_relation
    additional_bindings = []
    binding_overrides = dict(relations or {})
    for i in range(len(paired_groups)):
        label = SC.label((i,))
        requested = binding_overrides.get(label)
        if str(requested or "").strip().lower() in ("", "draw", "any"):
            requested = relation or "draw"
        if requested != "draw" and not terminal_rhyme_relation(requested):
            # A positioned registry relation can coexist with the form's
            # terminal obligation. Keep both as native mandate groups.
            if _schema_of(requested)[1] is None:
                raise PlanRefused("the catalog requires rhyme at every selected line ending")
            additional_bindings.append((i, requested))
            requested = "draw"
        binding_overrides[label] = requested
    return binding_overrides, additional_bindings


def _check_lineup(_fns, narrative):
    _probs = _NV.validate_lineup(
        _fns, narrative.get("atoms", ()), narrative.get("junctions", ()))
    if _probs:
        raise SeedRefused(
            "the declared narrative line-up is illegal for this "
            "shape:\n" + "\n".join("  " + p for p in _probs)
            + "\nA declared coordinate is carried, never resampled — "
              "fix the declaration or drop it and the planner draws.")


def _check_catalog_score(song_form, melody):
    if song_form and song_form.get("spokenClose"):
        if melody is not None:
            raise PlanRefused("the selected closing line is spoken")
    if song_form and "closingChord" in song_form:
        if melody is not None:
            raise PlanRefused("the monophonic line melody cannot declare the four-voice closing setting")
    if song_form and "imitationRepeats" in song_form:
        if melody is not None:
            raise PlanRefused("a repeated line melody conflicts with the selected multi-voice score")


def catalog_exclusions(contracts, *, form=None, wants=(), lines=None, functions=None,
                       group_types=None, narrative=None, melody=None):
    """Check fixed catalog alternatives before drawing a plan.

    A request-wide failure raises. Each excluded setting is keyed by its
    position in the supplied population. An unresolved alternative is None
    and remains live. Only a complete population of fixed alternatives can
    establish that every setting failed.
    """
    from quality.catalog_shape import resolve_catalog_shape
    parsed = [parse_sweep_want(w if isinstance(w, str) else "".join(w))
              for w in wants]
    relations = group_types_to_relations(group_types)
    relations, roster, recurrence, totals, minimum = _plan_declarations(
        form or None, lines, functions, relations,
        parsed, None, generated=form is not None)
    max_sections, max_group = _mandate_limits(parsed)
    if melody is not None:
        melody = _checked_melody(melody)
    excluded = {}
    for index, contract in enumerate(contracts):
        if contract is None:
            continue
        try:
            facts = resolve_catalog_shape(
                contract, None, totals=totals, lines=lines, functions=roster,
                form=None, minimum=minimum, check_only=True,
                melody_bars=melody["bars"] if melody is not None else None)
            _catalog_sections(facts, recurrence, max_sections)
            if melody is None and "bars_per_line" in facts:
                _meter_for_bars(facts["bars_per_line"])
            groups = _catalog_groups(contract, max_group)
            if groups:
                _terminal_bindings([g for g in groups if len(g) > 1], relations, None)
            _check_catalog_score(contract, melody)
        except (SeedRefused, CountSearchPastBound, NoBuiltPattern):
            continue
        except PlanRefused as exc:
            excluded[index] = str(exc)
            continue
        # This lineup reads only the contract's fixed roles. The same
        # validator on a generated role sequence is a seed refusal.
        if narrative is not None and narrative != "off":
            try:
                _check_lineup([s["function"] for s in facts["sections"]], narrative)
            except SeedRefused as exc:
                excluded[index] = str(exc)
                continue
        for want in parsed:
            if (want[0] in SWEEP_SETS or want[0] in SWEEP_ORDERS) and not sweep_holds(facts, want):
                excluded[index] = "".join(want)
                break
    return excluded


def _plan_declarations(form, lines, functions, relations, _wants,
                       _recurrence_wants, *, generated):
    if form in BLOCKED_FORMS:
        raise PlanRefused(f"the `form` given to lyric_plan, lyric_sweep or lyric_grade, {form}, is declared "
                          f"and BLOCKED: {BLOCKED_FORMS[form]}")
    if form is not None and form not in PLAN_FORMS:
        raise PlanRefused(
            # NO SHAPE NAMED IN THE ANSWER (owner's ruling, 2026-12-14): a
            # list of built-in names offered here was read as a menu to pick
            # from. The refusal says what to do instead.
            f"the `form` given to lyric_plan, lyric_sweep or lyric_grade, {form!r}, is not a declared "
            f"built-in form. Leave `form` out and the planner draws a catalog "
            f"shape by the seed, or name a catalog form with `catalog_form`.")
    t_lo, t_hi = ENVELOPE["total_lines"]
    if lines is not None and not t_lo <= lines <= t_hi:
        raise PlanRefused(
            f"the `lines` given to lyric_plan, lyric_sweep or lyric_grade, {lines}, is outside the "
            f"planner's envelope "
            f"[{t_lo}, {t_hi}]. The envelope bounds what the planner "
            f"VOLUNTEERS, not what the graders accept — declare a "
            f"blueprint and mandate by hand for a shape outside it.")

    # ~~THE DECLARED RELATION, validated HERE rather than at grade time~~
    # (resolved through `rhyme_types.resolve_relation`, `MISSING.md` M-49,
    # and refused when no grader could pass it). REMOVED 2026-12-07 with the
    # setting (owner's ruling, "Remove the setting"): `make_plan` refuses a
    # whole-song rhyme kind before any candidate is built, and every path
    # here starts there, so none arrives.
    # EACH PER-GROUP CHOICE, validated the same way, and stored in the
    # spelling that re-resolves to the same judge.
    _checked = {}
    for _lab, _want in sorted((relations or {}).items()):
        if str(_want).strip().lower() in ("draw", "any", ""):
            _checked[_lab] = _want
            continue
        refuse_ineligible(_want)
        from quality import schemes as _SC
        try:
            _checked[_lab] = _SC.mandate(
                "AA", n_lines=2, default_relation=_want).default_relation
        except _SC.NoMandate as e:
            raise PlanRefused(f"the relation chosen for group {_lab} "
                              f"({_want!r}) is not declarable: {e}")
    relations = _checked or relations

    # THE DECLARED ROSTER. A song may ask for the functions it wants, and the
    # request is CHECKED against the vocabulary's own definitional
    # constraints: asking for a prechorus and no chorus REFUSES, because the
    # word means before-the-chorus and a roster that cannot contain one is
    # not a novel structure, it is a contradiction (M-54's `requires`).
    roster = None
    if functions:
        from quality import grid as _GR
        want = []
        for f in functions:
            f = str(f).strip()
            if not f:
                continue
            # A SPECIALISATION NAME REFUSES HERE BY NAME (M-57): resolving
            # `middle-eight` to `bridge` and drawing bars from the derived
            # envelope would accept the differentia (bars == 8) and then
            # ignore it — the door-accepts-and-discards defect this
            # coordinate exists to end, one layer out. The planner cannot
            # promise a differentia its own draw does not read, so it says
            # so instead of silently widening to the genus.
            try:
                _sp = _GR.specialisation_of(f)
            except _GR.UnknownFunction as e:
                raise PlanRefused(f"the `functions` given to lyric_plan, lyric_sweep or lyric_grade name {f!r}: "
                                 f"{e}") from e
            if _sp is not None:
                rec, genus = _sp
                raise PlanRefused(
                    f"the `functions` given to lyric_plan, lyric_sweep or lyric_grade name {rec.name!r}, a "
                    f"specialisation of "
                    f"{genus!r} whose claim is {rec.differentia_field} == "
                    f"{rec.differentia_value}. This planner draws "
                    f"{rec.differentia_field} from the derived envelope and "
                    f"cannot promise that value, so accepting the name would "
                    f"silently widen it to {genus!r} (M-57). Request "
                    f"{genus!r}.")
            try:
                want.append(_GR.as_function(f))
            except Exception:
                raise PlanRefused(
                    f"the `functions` given to lyric_plan, lyric_sweep or lyric_grade name {f!r} and there is "
                    f"no such section "
                    f"function. The vocabulary is "
                    f"`quality.grid.SECTION_FUNCTIONS` — "
                    f"{len(_GR.SECTION_FUNCTIONS)} names.")
        unbuildable = sorted(set(want) - set(GENERATOR_ROSTER))
        if unbuildable:
            raise PlanRefused(
                f"the `functions` given to lyric_plan, lyric_sweep or lyric_grade name {unbuildable}, which "
                f"the vocabulary "
                f"declares but this planner cannot BUILD. Its roster is "
                f"{sorted(GENERATOR_ROSTER)} — a declaration the generator "
                f"cannot honour is refused rather than silently dropped "
                f"(doctrine 20).")
        have = set(want)
        for f in want:
            sp = _GR.SECTION_FUNCTIONS[f]
            missing = [r for r in sp.requires if r not in have]
            if missing:
                raise PlanRefused(
                    f"the `functions` given to lyric_plan, lyric_sweep or lyric_grade ask for {f!r} and not for "
                    f"{missing} — and "
                    f"{f!r} REQUIRES {missing} by definition "
                    f"({sp.placement_evidence!r}). A section that cannot "
                    f"stand in the relation its own name states is not a "
                    f"novel structure, it is a mislabelled one. Declare "
                    f"{missing} too, or drop {f!r}.")
        roster = tuple(want)
        # A FORM'S REQUIRED FUNCTION THE ROSTER CANNOT DRAW refuses the
        # request here. `_sample_pattern` would reject every pattern for it,
        # and the draw loop below reads that as one unlucky length, so it
        # surfaced as "500 seeded draws ... try another seed" when no seed
        # can ever carry it. Reachable is what the pattern draw itself can
        # place: a cell the roster admits whole, or an edge it names.
        first_fns, last_fns = _edges()
        reachable = set().union(
            *(c for c in _CELLS if all(f in roster for f in c)),
            (f for f in (*first_fns, *last_fns) if f in roster))
        need = set(FORM_REQUIRES.get(form, ())) | set(FORM_RECURS.get(form, ()))
        if generated and need - reachable:
            raise PlanRefused(
                f"the `form` given to lyric_plan, lyric_sweep or lyric_grade, {form}, requires "
                f"{sorted(need)}, and the declared roster {sorted(roster)} "
                f"can draw none of {sorted(need - reachable)}. Declare them in "
                f"`functions`, "
                f"or declare a form that does not require them.")

    recurrence = _recurrence_policy(
        _wants if _recurrence_wants is None else _recurrence_wants, roster,
        form=form, generated=generated)

    # REJECTION SAMPLING over the generated grammar: uniform over the
    # space, CONDITIONED on the envelope (and on --lines when given).
    # Deterministic — the retries are the same rng stream.
    _GRADEABLE = fillable_line_counts(form)
    for name, op, value in _wants:
        if name == "lines":
            n = int(value)
            _GRADEABLE = {k for k in _GRADEABLE if k <= n} if op == "<=" else {
                k for k in _GRADEABLE if k >= n} if op == ">=" else {
                k for k in _GRADEABLE if k == n}
    if not _GRADEABLE or (lines is not None and lines not in _GRADEABLE):
        # NAMES WHAT IT READ (writer plan, stage 2). This said "declared line
        # constraints have no feasible total" and named none of them, so the
        # caller could not tell which declaration to change.
        _read = ([f"lines={lines}"] if lines is not None else []) + [
            f"want {n}{op}{v}" for n, op, v in _wants if n == "lines"]
        raise PlanRefused(
            "the declared line constraints have no feasible total: "
            + ("; ".join(_read) if _read else f"form={form} alone")
            + (f" leave(s) no line count the form {form!r} can be planned at"
               if form else " leave(s) no line count a plan can carry"))
    _min_section = max([1] + [int(v) for n, op, v in _wants
                             if n == "lines_per_section" and op in (">=", "=")])
    return relations, roster, recurrence, _GRADEABLE, _min_section


def _make_plan_candidate(seed, form=DEFAULT_FORM, lines=None, relation=None,
                         functions=None, title=None, narrative=None, _wants=(), melody=None,
                         relations=None, _total=None, _drawn=None, _recurrence_wants=None, song_form=None):
    """A request -> the plan dict. Refuses rather than guessing.

    `relation`, `functions` and `title` are THE WRITER'S DECLARATION
    (`MISSING.md` M-55) and none of them is sampled. ~~The planner does
    not pick a relation: doing so would put `type:pararhyme` on a group
    nobody asked for, which is the "move 37" ban pointed at rhyme instead
    of at shape.~~ ~~The planner picks no relation: a group the writer
    declared nothing for is judged against EVERY relation~~ — superseded
    2026-10-27 (owner-approved plan, D1): each group the writer declared
    nothing for DRAWS one type, equal odds over `eligible_types()`, and a
    declaration (`relation` for the song, `relations` by group label) is
    carried unchanged, so the one command that grades the draft names each
    group's type.

    THREE LAYERS, AND ONLY THE MIDDLE ONE IS HERE (design doc §2):
    the VOCABULARY says a prechorus requires a chorus and that is
    definitional; the CONVENTION says verse-chorus-verse-chorus and is never
    enforced; and this is the DECLARATION — "chorus and postchorus, no
    prechorus" — which is neither, and had no way to be spelled at all.

    `title` JOINED 2026-08-24. `grid.py`'s `hook_findings` asks "is the title
    in the hook?" and refuses (`TITLE_UNDECLARED`) when `Song.title` is
    empty, and `fill_plan` wrote `"title": ""` into every blueprint it has
    ever built -- so the ONLY way to answer that question was to hand-patch
    the JSON after the planner wrote it. That is standing rule 3's own case:
    a step used in producing a delivered song, with no entrance the system
    owns. A given title is carried, never inferred. ~~`None` stays `""` and
    the finding stays~~ (2026-12-14, owner's ruling that anything not given
    is drawn by seed): with none given the plan draws the line the title
    comes from (`choices.title`) and `fill_plan` draws an unbroken run of
    that line's words, recorded as drawn (`draw_title`).
    """
    _called = dict(locals())
    if seed is None:
        raise PlanRefused(
            "a plan needs a `seed`, given to lyric_plan or lyric_grade — "
            "the pattern, the meter and every "
            "scheme are free choices, and a free choice without a declared "
            "seed is a hidden coordinate (doctrine 66). Any integer; the "
            "same seed reproduces the same plan byte for byte.")
    relations, roster, recurrence, _GRADEABLE, _min_section = _plan_declarations(
        form, lines, functions, relations, _wants, _recurrence_wants,
        generated=song_form is None)
    rng = random.Random(seed)
    # STATED COUNTS ARE BUILT, NOT FILTERED FOR (stage 4). The proofs run
    # first and name what cannot fit; the length is then drawn only from
    # totals that carry the sung sections the counts need.
    def _wordless_try(row, w):
        """-> (why, exc) for this request planned with `sections.<row>=w`
        added to the counts it was asked for: `why` is "" when it plans,
        else why not; `exc` is the PlanRefused that refused it, or None.
        The miss's `_wordless_tried` reads `why`; the proof below reads
        `exc` (`_wordless_routes_closed`)."""
        extra = [(f"sections.{row}", "=", str(w))]
        asked = list(_recurrence_wants if _recurrence_wants is not None
                     else _wants)
        held = list(_wants) + (
            extra if any(n.startswith("sections") for n, _o, _v
                         in _wants) else [])
        try:
            p = _make_plan_candidate(
                seed, form=form, lines=lines, relation=relation,
                functions=functions, title=title,
                narrative=narrative, _wants=held, melody=melody,
                relations=relations, _recurrence_wants=asked + extra)
        except PlanRefused as exc:
            return (str(exc).split("\n", 1)[0]
                    .split("; outcomes=", 1)[0].rstrip(".")), exc
        missed = [n + o + v for n, o, v in held + asked + extra
                  if not sweep_holds(p, (n, o, v))]
        return ("the plan misses " + "; ".join(missed) if missed else ""), None

    if recurrence.stated and song_form is None:
        # RAISED BEFORE ANYTHING WAS DRAWN (2026-11-30; Refs #913): every
        # refusal of this block, and only of this block, carries
        # `before_draw`, which `_wordless_routes_closed` reads. The catalog
        # song-form branch after it draws with `rng` and is not marked.
        try:
            # The bound the proof reads, kept for a miss's text (2026-11-18,
            # stage 4 fix round): `_wordless_edges` reads the same one.
            _most = lines if lines is not None else max(_GRADEABLE)
            _sung_min, _pair = _count_length_proof(
                recurrence, form, _most, _min_section, exact=lines is not None)
            _GRADEABLE = {k for k in _GRADEABLE
                          if k >= _sung_min * _min_section + _pair}
            # FIXED SUNG SECTIONS, FIXED ARITHMETIC: when no further sung
            # section fits, the lengths must share the total kind by kind.
            _why_not = {k: _fixed_lengths_proof(recurrence, form, k, _min_section)
                        for k in ([lines] if lines is not None else _GRADEABLE)}
            _fits = {k for k, why in _why_not.items() if not why}
            if not _fits:
                raise PlanRefused(
                    _why_not[lines] if lines is not None else
                    _why_not[max(_GRADEABLE)].rsplit(", and ", 1)[0]
                    + ", and no length the line bounds allow can be shared that way")
            if lines is None:
                _GRADEABLE = _fits
            # NO PATTERN AT THE LONGEST LENGTH, NONE AT ALL: the cell grammar
            # can carry the counts at a total only if it can at the longest
            # total the bounds allow (more lines bound fewer patterns out).
            _top = lines if lines is not None else max(_GRADEABLE)
            _cells_r = _CELLS if roster is None else tuple(
                c for c in _CELLS if all(f in roster for f in c))
            _ends_r = ((None,) + tuple(f for f in _edges()[0]
                                       if roster is None or f in roster),
                       (None,) + tuple(f for f in _edges()[1]
                                       if roster is None or f in roster))
            if _cells_r and _built_min_cells(
                    recurrence, form, _cells_r, *_ends_r,
                    _top, _top // _min_section) is None:
                # WORDLESS SECTIONS PAST THE LINE BOUND (2026-11-18, stage 4 fix
                # round). The ceiling above counts every section against the
                # lines, a wordless one too, and it stays. ~~It was always "can't
                # be met"~~: `sections.solo=3; lines<=2` fits three solos and a
                # sung section of 2 lines. When the same search finds a pattern
                # once there is room for the wordless sections the counts deal
                # and one at each edge, with the sung sections still held to the
                # lines, the wordless sections are what overflow, and the
                # refusal says that. Otherwise it is unchanged.
                _quiet = sum(lo for f, (lo, hi) in
                             _folded_rows(recurrence, form).items()
                             if f in ZERO_LINE_FUNCTIONS)
                try:
                    _over = _built_min_cells(
                        recurrence, form, _cells_r, *_ends_r,
                        min(ENVELOPE["sections"][1],
                            _top // _min_section + _quiet + 2),
                        _top // _min_section) is not None
                except CountSearchPastBound:
                    _over = False
                if _over:
                    raise PlanRefused(
                        f"{recurrence['requested']} can't be planned: this "
                        f"planner counts wordless sections against the line "
                        f"bound, so no section pattern it builds carries these "
                        f"counts in a song of "
                        + ("" if lines is not None else "at most ")
                        + f"{_top} lines, at {_min_section} line(s) or more per "
                        f"sung section"
                        + (f", under the declared roster {sorted(roster)}"
                           if roster else "")
                        + "; every pattern that carries them holds more sections "
                        "than the song has lines, which only wordless sections "
                        "make possible")
                raise PlanRefused(
                    f"{recurrence['requested']} can't be met: no section pattern "
                    f"the planner builds carries these counts in a song of "
                    + ("" if lines is not None else "at most ")
                    + f"{_top} lines, at {_min_section} line(s) or more per sung "
                    f"section"
                    + (f", under the declared roster {sorted(roster)}"
                       if roster else ""))
            # EVERY WAY TO ADD A WORDLESS EDGE IS CLOSED BEFORE ANY DRAW
            # (2026-11-30; Refs #913). When the counts fit only with a wordless
            # section at an edge they do not deal (`_wordless_edges`), the miss
            # below tries the request again with each such row stated. When
            # every one of those tries is refused here, before anything was
            # drawn, no seed reaches a plan, and the request is refused now
            # instead of missing on every draw and naming the seed.
            if not _WORDLESS_PROBE.get():
                _verdicts = _EDGE_VERDICTS.get()
                _key = repr(tuple((p, _called[p]) for p in _CANDIDATE_KEY))
                if _verdicts is not None and _key in _verdicts:
                    _edge0, _closed = _verdicts[_key]
                else:
                    _edge0 = _wordless_edges(recurrence, form, _most,
                                             _min_section, lines is not None)
                    _closed = (_wordless_routes_closed(_edge0[1], _wordless_try)
                               if _edge0 else None)
                    if _verdicts is not None:
                        _verdicts[_key] = (_edge0, _closed)
                if _closed:
                    _row, _w, _why = _closed
                    raise PlanRefused(
                        f"{recurrence['requested']} can't be planned: "
                        f"{_edge0[0]}, and every way this planner can add "
                        + ("them" if "wordless sections" in _edge0[0]
                           else "one")
                        + f" is refused before any draw: with "
                        f"sections.{_row}={_w} stated, {_why}")
        except PlanRefused as exc:
            # No SeedRefused is raised inside this block today; the check is
            # a defence, so that a seed's refusal can never read as seed-free.
            if not isinstance(exc, SeedRefused):
                exc.before_draw = True
            raise
    _max_sections, _max_group = _mandate_limits(_wants)
    k_lo, k_hi = ENVELOPE["lines_per_section"]
    # THE LENGTH IS DRAWN ONCE (owner-approved plan, D7, 2026-10-27). Until
    # now every rejected shape redrew the TOTAL as well, and a long total is
    # rejected more often than a short one (fewer of its patterns and
    # partitions survive), so the delivered length was the uniform draw
    # conditioned on acceptance: first draws averaged about 229 lines and
    # delivered plans about 199. The total is now kept and only the shape is
    # redrawn, so the delivered length is the uniform draw itself.
    # AND ONCE ACROSS THE DEFAULT PATH'S JOINT-GATE REDRAWS (3PO's review of
    # #630): with no wants, a candidate the joint gate refuses is redrawn
    # under a new candidate seed, and that candidate keeps the length the
    # first one drew (`_total`, handed in by `_redraw_past_joint_gate`), so
    # such a redraw re-deals the shape, never the length. `_drawn` reports
    # the length drawn here back to that caller. NOT the wants path: a
    # declared want conditions the draw (`_want_candidates`), and each of
    # its candidates still draws its own length, unchanged by this.
    catalog = None
    if song_form is not None:
        from quality.catalog_shape import resolve_catalog_shape
        catalog = resolve_catalog_shape(
            song_form, rng, totals=_GRADEABLE, lines=lines if lines is not None else _total,
            functions=roster, form=form, minimum=_min_section,
            melody_bars=melody.get("bars") if isinstance(melody, dict) else None)
        _catalog_sections(catalog, recurrence, _max_sections)
        total = catalog["total"]
    elif lines is not None:
        total = lines
    elif _total is not None:
        total = _total
    else:
        total = rng.choice(sorted(_GRADEABLE))
    # WHERE THE LENGTH CAME FROM, SAID IN THE PLAN (#902): it had no receipt.
    _length_from = (
        "declared" if lines is not None else
        "the length the first candidate drew, kept by the seed redraw" if _total is not None else
        ("the only line total the catalog form can fill" if catalog["total_from"] == 1 else
         f"equal odds over the {catalog['total_from']} line totals the catalog form can fill"
         + ("; a length and split that make the closing ensemble reprise longer than the "
            "solo verse before it are drawn again"
            if song_form["sections"][-1].get("vocalDuty") == "reprise" else ""))
        if catalog is not None else
        f"equal odds over the {len(_GRADEABLE)} line totals this request allows")
    if _drawn is not None:
        _drawn["total"] = total
    _pattern_refused, _pattern_reason = 0, ""
    _built_stop, _built_none = False, False
    # The stated counts a refused built draw checked rather than built
    # (`_built_left`), for the refusal after the loop (fix round, 18 Nov).
    _left_seen = set()
    # BUILT ONLY WHEN A STATED COUNT CAN BIND THE DRAW AT THIS TOTAL (stage 4
    # fix round, 2026-11-18). ~~The raised ceiling, the halved ceiling and
    # the early stop below ran for any stated count.~~ For a count no draw
    # could miss the fewest cells are 1, so two refusals halved the ceiling
    # toward 1 and stopped the 500 draws early, and the plan differed from
    # the plan of the same request with no count (`sections<=1000` at 400
    # lines). The test is the one `_sample_pattern` makes, on the ceiling
    # this total starts from, so that draw is unbuilt exactly when this is
    # false.
    _built = catalog is None and recurrence.stated and bool(_built_dims(
        recurrence, form,
        min(_max_sections, max(1, total // _min_section)),
        total // _min_section)[0])
    for _attempt in range(500):
        if catalog is not None:
            funcs = tuple(section["function"] for section in catalog["sections"])
            ks = {section["function"]: section["lines"] for section in catalog["sections"]}
            phrases, _phrase_from = dict(ks), {}
            for fn in dict.fromkeys(funcs):
                if fn in catalog.get("wordless_phrases", {}):
                    phrases[fn] = catalog["wordless_phrases"][fn]
                    _phrase_from[fn] = "the catalog section's bars"
                elif fn in WORDLESS_FUNCTIONS:
                    _phrase_from[fn] = [k_lo, max(k_lo, max(ks.values()))]
                    phrases[fn] = rng.randint(*_phrase_from[fn])
            _cells_hi = len(funcs)
            break
        # A BUILT DRAW STOPS WHEN IT HAS NOTHING LEFT TO TRY AT THIS TOTAL:
        # it refused at the fewest cells that carry the counts (below), or
        # no pattern carries them at all at this total.
        if _built_stop:
            continue
        # THE LENGTH FIRST. It is the coordinate that decides what the floor
        # can grade, so it is drawn from the gradeable set before anything
        # is conditioned on it — and it then BOUNDS the pattern, since a
        # song of T lines cannot carry more than T sung sections.
        # A DECLARED `--lines` FIXES THE TOTAL; it is not rejection-sampled
        # for (M-239, 2026-09-04). Until the envelope widened to 12..447 the
        # old `if total != lines: continue` cleared in a handful of draws;
        # ~~over 436 values it cleared in 68% of requests and cost 4 s per
        # refusal.~~ REPINNED 2026-09-05 (M-239): the 68% was ARITHMETIC
        # stated as a measurement, and over the wrong denominator. The draw
        # is uniform over `fillable_line_counts()`, and `song_line_counts()`
        # is 447 values (1..447), the fillable set 436 (12..447); the chance
        # that 500 uniform draws hit one named value out of 447 is
        # 1 - (1 - 1/447)^500 = 67.4%. No log banks a per-refusal cost; the
        # only banked figure is a whole 440-line plan in ~4 s.
        # Conditioning a uniform draw on one coordinate IS fixing
        # that coordinate — the distribution over everything else is the
        # same — so the total is set and the rest of the draw is unchanged.
        # WHAT MOVED, SAID PLAINLY (2026-09-05, M-239): the same
        # (seed, --lines) request now yields a DIFFERENT plan than it did at
        # any earlier commit, because the rng stream no longer spends a
        # `rng.choice` and a pattern/partition draw on totals it will throw
        # away. `lines=None` is byte-identical — it consumes the stream
        # exactly as before. A logged plan reproduces at its `harness_commit`,
        # which `song_log.py`'s HEADER stamps on every step.
        # ~~THE CELL CEILING IS WHAT THIS SONG CAN AFFORD AT THE CALIBRATED
        # STANZA SIZE, not what it can afford at one line each (M-106).~~
        # `total` alone is a SOUND bound — a song of T lines cannot hold more
        # than T sung sections. M-106 measured that, used as the ceiling of a
        # uniform draw, it made 31.5% of sung sections one line long, and
        # divided `total` by a four-line stanza read off one writer's poems.
        # REPINNED 2026-12-07: that stanza size is gone (owner's ruling,
        # "Remove the assumption") and nothing replaces it, so the ceiling is
        # `total` again, or `total` over a stated `lines_per_section` floor.
        # Measured at seeds 1-20 of the `open` form: one-line sung sections
        # went from 15 of 118 to 48 of 145; catalog forms are unchanged.
        _cells_hi = min(_max_sections, max(1, total // _min_section))
        # A STATED COUNT RAISES THE CEILING (stage 4, owner's ruling 16 Nov
        # 2026: a section may then have fewer than 4 lines). The ceiling is
        # what the planner volunteers, not what a stated count may ask, so
        # it is raised to the fewest cells that carry the counts, and a
        # built pattern is kept only if its sung sections fit `total` at
        # `_min_section` lines each. ~~`if recurrence.stated:`~~ -> only when
        # a stated count can bind (`_built`, above the loop).
        if _built:
            _cells_fit = _built_min_cells(
                recurrence, form,
                _CELLS if roster is None else tuple(
                    c for c in _CELLS if all(f in roster for f in c)),
                (None,) + tuple(f for f in _edges()[0]
                                if roster is None or f in roster),
                (None,) + tuple(f for f in _edges()[1]
                                if roster is None or f in roster),
                max(_cells_hi, total), total // _min_section)
            if _cells_fit is not None:
                _cells_hi = max(_cells_hi, _cells_fit)
                # HALVED AFTER TWO REFUSALS, DOWN TO THE FLOOR (fix round,
                # 17 Nov). The built draw weighs the number of cells by how
                # many draws carry the counts, so a count only 1 or 2 cells
                # hold pulls it to the ceiling, where placement almost never
                # passes (`sections.verse=6` at 300 lines: 1 of 300 built
                # bodies). A draw that passes at the first ceiling is
                # unchanged; one that does not tries half the ceiling, then
                # half again, never below the fewest cells that carry the
                # counts.
                if _pattern_refused >= 2:
                    _cells_hi = max(_cells_fit,
                                    _cells_hi >> (_pattern_refused - 1))
        try:
            funcs = _sample_pattern(
                rng, roster, form=form, max_cells=_cells_hi,
                counts=recurrence if recurrence.stated else None,
                fit=(total, _min_section) if recurrence.stated else None)
        except PlanRefused as _exc:
            # A REJECTED DRAW, NOT A REFUSED REQUEST. `_sample_pattern`
            # raises when it cannot find an admissible pattern within the
            # cell ceiling it was given, and that ceiling is THIS attempt's
            # drawn total — a four-line song cannot carry a form that
            # requires two sung sections and much else. The outer loop is the
            # rejection sampler, so the honest move is to draw another total;
            # letting the inner refusal escape would report a request as
            # impossible on the strength of one unlucky length.
            # COUNTED, AND ITS REASON KEPT (writer plan, stage 2), for the
            # refusal after the loop: that reason names the declared roster
            # and form, and it used to be dropped here.
            # NOT THE SEARCH'S OWN LIMIT (stage 4 fix round, 2026-11-18):
            # that is no drawn pattern, and no other draw would pass it.
            if isinstance(_exc, CountSearchPastBound):
                raise
            _pattern_refused += 1
            _pattern_reason = str(_exc)
            if _built:
                _left_seen.update(_built_left(
                    recurrence, form,
                    _CELLS if roster is None else tuple(
                        c for c in _CELLS if all(f in roster for f in c)),
                    _cells_hi, total // _min_section))
                _built_none = isinstance(_exc, NoBuiltPattern)
                _built_stop = _built_none or (
                    _pattern_refused >= 2 and (
                        _cells_fit is None or _cells_hi <= _cells_fit))
            continue
        s_lo, s_hi = ENVELOPE["sections"]
        if not s_lo <= len(funcs) <= min(s_hi, _max_sections):
            continue
        shape_view = {"sections": [{"function": f} for f in funcs]}
        if any(not sweep_holds(shape_view, w) for w in _wants
               if w[0] in ("sections", "uses", "before")):
            continue
        # THE TOTAL FIRST, THEN THE PARTITION — the dimension-by-dimension
        # derivation `_sample_meter` already follows, and it is not a
        # convenience: drawing each kind's line count INDEPENDENTLY over the
        # song's whole capacity blows the joint budget almost every time
        # (measured at 6 plans in 200 seeds), and rejecting those draws would
        # bias the survivors toward whichever shapes happen to fit. So the
        # TOTAL is drawn uniform over the gradeable set — which is the
        # distribution that matters, since it decides how long a song this
        # planner volunteers — and the per-kind counts are then drawn to sum
        # to it exactly.
        #
        # A kind appearing c times contributes c x k lines, so each draw is
        # bounded by what remains after every LATER kind takes its minimum of
        # one line per instance. The kind ORDER is shuffled from the same
        # seeded stream, because a fixed order would hand the first kind the
        # widest range on every plan — a bias in the sampler's own bookkeeping
        # rather than in its declared space.
        kinds = [f for f in dict.fromkeys(funcs)
                 if f not in ZERO_LINE_FUNCTIONS]
        counts = {fn: sum(1 for f in funcs if f == fn) for fn in kinds}
        order = list(kinds)
        rng.shuffle(order)
        shape = tuple(counts[f] for f in order)
        # A TAG IS "a short repeated fragment" (its row): no longer than any
        # other sung part of this song, and graded by the same rule
        # (`TAG_NOT_SHORT`). THE PARTITION is what is redrawn for it, not the
        # shape: abandoning the shape left a tag in one plan in twenty,
        # because most partitions hand the tag more lines than some other
        # part. A shape with no tag draws its partition once, as before.
        for _tag_try in range(PATTERN_ATTEMPTS if "tag" in order else 1):
            drawn = _partition_uniform(shape, total - (_min_section - 1) * sum(shape), rng)
            if drawn is None:
                break
            drawn = [k + _min_section - 1 for k in drawn]
            ks = {f: 0 for f in dict.fromkeys(funcs)}
            for fn, k in zip(order, drawn):
                ks[fn] = k
            if not (ks.get("tag") and any(0 < v < ks["tag"]
                                          for f, v in ks.items()
                                          if f != "tag")):
                break
        else:
            continue
        if drawn is None:
            # This (pattern, total) pair admits no assignment at all — every
            # kind needs at least one line per instance and the total cannot
            # cover them, or the arithmetic leaves no whole remainder.
            # Rejected, never rounded: a rounded total is a length the floor
            # was not asked about.
            continue
        # PHRASES FOR THE WORDLESS SECTIONS, from the SAME per-section
        # envelope. They consume no lines — they carry no words — so they
        # are not part of the partition above, but they are not free either:
        # a wordless section's bars follow from its phrase count exactly as
        # a sung section's follow from its line count, so it cannot be a
        # one-bar token an optimiser appends to satisfy a structural rule.
        phrases = dict(ks)
        # AT THIS SONG'S OWN SCALE, not at the envelope's. A wordless
        # section consumes no lines, so nothing in the partition bounds it —
        # and drawn against the global ceiling it produced instrumentals of
        # 984 bars beside verses of four, which is the freebie inverted
        # rather than closed. The scale that IS available is the song's own:
        # the longest sung section this plan drew. An instrumental is as long
        # as this song's sections are, which is a derivation from the plan
        # rather than a number chosen for it.
        _scale = max([v for f, v in ks.items()
                      if f not in WORDLESS_FUNCTIONS] or [k_lo])
        _phrase_from = {}
        for fn in dict.fromkeys(funcs):
            if fn in WORDLESS_FUNCTIONS:
                _phrase_from[fn] = [k_lo, max(k_lo, _scale)]
                phrases[fn] = rng.randint(*_phrase_from[fn])
        # verbatim returners: later instances are copies, so they carry the
        # SAME line count already (ks is per kind) — the drawn total stands.
        assert total == sum(ks[f] for f in funcs), (
            "the partition must sum to the drawn total; a mismatch here "
            "would mean the plan's length is not the length the gradeable "
            "set was asked about")
        #
        # THE SET, NOT THE SPAN. ~~`gradeable_line_counts()` is not
        # contiguous — 6 to 11 lines lands between the section profile's
        # reach and the sonnet's~~ — **and `song_line_counts()` IS contiguous
        # (M-106): that hole was the gap between a quatrain and a sonnet and
        # was never a fact about songs.** The set test is KEPT anyway, because
        # what makes it correct is that the set is the authority and the span
        # is a rendering of it — a span test would go wrong silently the day
        # a second lyric-sheet profile is calibrated at another length.
        # Rejection against the set keeps the draw uniform over what is
        # ACCEPTED, the same argument the placement layer's rejection
        # sampling makes.
        if total not in _GRADEABLE:
            continue
        # UNREACHABLE BY CONSTRUCTION SINCE 2026-09-04 (M-239): the draw
        # above sets `total = lines` when `lines is not None`, so this can
        # never fire. KEPT, not deleted (doctrine 17) — it is the guard that
        # said what the rejection sampler used to do, and it is the check
        # that would catch a future edit that stops fixing the total.
        if lines is not None and total != lines:
            continue
        # at least one mandated pair somewhere: some sung function with
        # k >= 2 (its scheme then carries a pair by _scheme_for's rule).
        if not any(ks[f] >= 2 for f in funcs):
            continue
        break
    else:
        # REPINNED 2026-09-05 (`MISSING.md` M-239). This text said "the song
        # profile" — a row superseded on 2026-09-04 and never applied — and
        # it interpolated the gap list unconditionally, so on a floor with
        # one live sheet profile it printed the empty subtraction "MINUS the
        # uncalibrated runs []". The clause is now emitted only when there is
        # a run to name, and it names the LIVE sheet profile generically.
        _gaps = line_count_gaps(song_line_counts())
        _gap_clause = (
            f" MINUS the uncalibrated runs {_gaps}, which the lyric-sheet "
            f"profile does not grade with teeth"
            if _gaps else
            " with no uncalibrated run inside it — the lyric-sheet profile "
            "grades every length in the span with teeth")
        # WHAT WAS SENT, AND NOTHING THAT WAS NOT (writer plan, stage 2).
        # This ended "try another seed, drop --lines, or declare the shape
        # by hand" whatever the request was: it named a length nobody had
        # declared, never named the roster or the predicates that were, and
        # sent a request no seed can plan under (measured: 7 of 62 drawn
        # rosters, every seed tried) back to the dice. The first line now
        # names each declaration the draws were held to. The second keeps
        # the pattern draw's own reason and says when another seed is the
        # answer and when it is not. The class is unchanged: one seed's 500
        # draws cannot tell the two apart, and a sweep counts the seeds.
        _sent = ([f"functions={','.join(roster)}"] if roster is not None
                 else []) + (
            [f"lines={lines}"] if lines is not None else []) + (
            [f"form={form}"] if form and form != DEFAULT_FORM else []) + [
            f"want {n}{op}{v}" for n, op, v in _wants]
        # WHAT THE BUILT DRAW DID, AND NOTHING IT DID NOT (fix round): when
        # no pattern carries the counts at this length nothing was drawn,
        # so no count of drawn patterns is printed.
        _pattern = (
            (f"No section pattern was drawn: "
             if _built_none else
             f"The built section-pattern draw refused {_pattern_refused} "
             f"times ({PATTERN_ATTEMPTS} patterns each, the last ones held to "
             f"the fewest sections that carry the counts) and stopped: "
             if _built_stop else
             f"The section-pattern draw refused {_pattern_refused} of the "
             f"500: ")
            + f"{_pattern_reason.split('. ')[0].rstrip('.')}. "
            if _pattern_refused else "")
        _edge = (_wordless_edges(recurrence, form, _most, _min_section,
                                 lines is not None)
                 if recurrence.stated and not _WORDLESS_PROBE.get()
                 else None)
        _edge_text = ""
        if _edge:
            def _with(row, w):
                """-> "" when this seed plans with `sections.<row>=w` added
                to the counts it was asked for, else that try's refusal."""
                return _wordless_try(row, w)[0]
            _edge_text = _edge[0] + ", and " + _wordless_tried(_edge[1], _with)
        _miss = SeedRefused(
            "500 seeded draws found no plan for "
            + ("; ".join(_sent) if _sent
               else "this seed, with nothing declared beyond it")
            + f" inside the envelope (sections {ENVELOPE['sections']}, "
            f"lines/section {ENVELOPE['lines_per_section']}, total "
            f"{ENVELOPE['total_lines']}{_gap_clause}"
            f"{', exact total ' + str(lines) if lines is not None else ''})."
            # WHICH COUNTS WERE ONLY CHECKED (fix round, 18 Nov; R2): on the
            # first line, which the request's own refusal quotes, so the
            # caller can see which stated counts to drop or loosen.
            # A COUNT THE REQUEST DID NOT STATE (#902): the form's own
            # recurrence, or a row a stated row needs, is folded into the
            # table too, and may be the part left to the check. It is named
            # with its floor and what raised it; it used to print nothing.
            + (" These counts were checked on each draw, not built into it, "
               "because a table that builds every stated count is past the "
               f"planner's bound of {_BUILT_STATES} entries: "
               + ", ".join(_left_named(recurrence, form, _left_seen))
               + ". State fewer counts, or smaller ones."
               if _left_seen else "")
            + f"\n{_pattern}"
            # A SECTION AT AN EDGE THE COUNTS DO NOT DEAL (2026-11-18, stage
            # 4 fix round). ~~"Another seed may plan" ended every miss~~,
            # also when the counts fit only with a wordless section at an
            # edge they do not deal, which no measured draw added (the 13
            # such misses of the `wide` population, on every seed tried).
            # The miss says what fits, and whether this seed plans with the
            # wordless row stated, as tried here. Any other miss reads as
            # before.
            + (_edge_text[0].upper() + _edge_text[1:] + "."
               if _edge_text else
               "Another seed may plan. "
               + ("If every seed of a sweep is refused this way, the request "
                  "is what refuses: change a declaration named here, or "
                  "declare the shape by hand."
                  if _sent else "Or declare the shape by hand.")))
        _miss.wordless_edges = _edge
        raise _miss
    # The stated counts the pattern draw's table left to the check on each
    # draw, for the disclosure in `choices.pattern` (stage 4 fix round,
    # 2026-11-18). None when the whole table fit `_BUILT_STATES`.
    _left = _built_left(recurrence, form, _cells_r, _cells_hi,
                        total // _min_section) if _built else []

    if melody is not None:
        melody = _checked_melody(melody)
        bars, sub = melody["bars"], melody["subdivision"]
        beats, groups_m = melody["meter"]["beats"], melody["meter"]["groups"]
        beats_pl = bars * beats
        # A DECLARED phrase is not held to the envelope the planner
        # volunteers from: line length is a declaration (owner ruling
        # 2026-09-28), and `validate_melody` already refuses a malformed one.
        n_beats = n_fact = 1
    else:
        bars, sub, beats, groups_m, (n_beats, n_fact, beats_pl) = \
            _sample_meter(rng, (catalog or {}).get("bars_per_line"))
    # `unit` is drawn entropy-last (`_sample_unit`); None until then, so a
    # read before the draw fails loudly instead of seeing a placeholder.
    meter = {"beats": beats, "unit": None, "groups": list(groups_m)}
    if melody is not None:
        meter = dict(melody["meter"])

    # Schemes per function kind (one tune per kind — new words, same
    # shape), and a per-section anacrusis in beats.
    by_func, scheme_meta = {}, {}
    # WHAT THE LINE COUNTS WERE DRAWN FROM (#902): the receipt printed the
    # per-section envelope, which no count is drawn from.
    _sung_kinds = [f for f in dict.fromkeys(funcs) if f not in WORDLESS_FUNCTIONS]
    _lines_from = (
        "the catalog form's section lengths; any it leaves open are split with equal odds"
        + ("; a length and split that make the closing ensemble reprise longer than the "
           "solo verse before it are drawn again"
           if song_form["sections"][-1].get("vocalDuty") == "reprise" else "")
        if catalog is not None else
        f"equal odds over every split of the {total} lines among the "
        f"{len(_sung_kinds)} sung kinds, at least {_min_section} "
        f"{'line' if _min_section == 1 else 'lines'} each"
        + ("; a split that makes the tag longer than another part is drawn again"
           if "tag" in _sung_kinds else ""))
    terminal_groups = _catalog_groups(song_form, _max_group)
    group_of = {line: i for i, g in enumerate(terminal_groups) for line in g}
    if song_form:
        group_of.update({line: -line for line in song_form.get("openRhymeLines", ())})
    prescribed_returns = song_form["returnGroups"] if song_form else []
    if song_form and song_form["sections"][-1].get("vocalDuty") == "reprise":
        width = catalog["sections"][-1]["lines"]
        if width > catalog["sections"][-2]["lines"]:
            raise SeedRefused("the chosen ensemble reprise exceeds the preceding solo verse")
        prescribed_returns = [[n - width, n] for n in range(total - width + 1, total + 1)]
    repeated_carrier = bool(song_form and song_form["sections"][0].get("sourceRole") in ("chant", "call") and not terminal_groups)
    if repeated_carrier:
        # The native verbatim carrier already binds every return in the contract.
        prescribed_returns = []
    return_only = bool(prescribed_returns and not terminal_groups)
    multi_prescribed = bool(terminal_groups) and len(funcs) > 1
    offset = 0
    instance_schemes = multi_prescribed or return_only or bool(catalog and catalog.get("instance_lengths"))
    scheme_sizes = {fn: ks[fn] for fn in dict.fromkeys(funcs)}
    copies_at = {}
    if instance_schemes:
        copies = {line for group in prescribed_returns for line in group[1:]}
        scheme_sizes, occurrences = {}, {}
        first = 1
        for part in catalog["sections"]:
            fn, size = part["function"], part["lines"]
            occurrences[fn] = occurrences.get(fn, 0) + 1
            name = f"{fn.upper()}{occurrences[fn]}"
            scheme_sizes[name] = size
            copies_at[name] = {i for i in range(size) if first + i in copies}
            first += size
    for fn, size in scheme_sizes.items():
        if size == 0:
            continue
        if multi_prescribed or terminal_groups and size > 2:
            labels = [group_of[i] for i in range(offset + 1, offset + size + 1)]
            local = {label: i for i, label in enumerate(dict.fromkeys(labels))}
            code, pool = tuple(local[label] for label in labels), 1
            offset += size
        else:
            for _scheme_attempt in range(500):
                copied = copies_at.get(fn)
                if copied:
                    independent = size - len(copied)
                    free_code, pool = _scheme_for(independent, rng) if independent else ((), 1)
                    fresh = iter(free_code)
                    # Copies receive identity from returns, not a second
                    # sound obligation. Draw only among independent lines.
                    keys = [("copy", i) if i in copied else ("free", next(fresh)) for i in range(size)]
                    labels = {key: n for n, key in enumerate(dict.fromkeys(keys))}
                    code = tuple(labels[key] for key in keys)
                else:
                    code, pool = _scheme_for(size, rng)
                if max(code.count(x) for x in set(code)) <= _max_group:
                    break
            else:
                raise SeedRefused("declared group bound found no scheme in 500 draws")
        by_func[fn] = code
        scheme_meta[fn] = {"rgs": list(code), "chosen_from": pool,
                           "lines": size,
                           "lines_chosen_from": _lines_from}

    # Anacrusis is PER FUNCTION KIND, like the scheme: the pickup is part
    # of the tune, and a kind whose instances differed would hand the
    # grader's own shape layer a RETURN_SLOT_DRIFT on a return this very
    # plan mandates as verbatim (caught by the first round-trip probe,
    # 2026-08-18). Halves need a subdivided grid to land on.
    # DERIVED FROM THE GRID THIS PLAN ACTUALLY DREW, not filtered out of a
    # table: a pickup must land on a grid position, and a section at
    # subdivision `sub` resolves k/sub of a beat. The old filter kept whole
    # beats plus halves-if-subdivided, which is the sub=2 case written out —
    # it denied a sub=4 section the quarter-beat pickups its own grid can
    # land on, and no coordinate said so.
    # AND THE PICKUP IS SUBTRACTED FROM THE SPAN THE ENVELOPE GUARANTEED, so
    # the choices are filtered against what is LEFT (`MISSING.md` M-80). The
    # envelope's floor is derived on `bars x beats x sub` — "fewer slots than
    # the minimum syllable count is unsatisfiable BY CONSTRUCTION", this
    # module's own docstring — and then every line is emitted with
    # `duration = bars * beats - ana`, so a pickup of a whole beat at
    # subdivision 4 removes four slots from a floor that was checked before
    # they were taken. A derivation stated on one quantity and applied to
    # another: measured at 1 plan in 400 landing a line UNDER the density
    # floor, where every legal draft is flagged either by the band (too few
    # syllables) or by `fit.SLOTS_EXCEEDED` (too many for the bar).
    # THE FILTERED SET CANNOT BE EMPTY: `_anacrusis_choices` always contains
    # 0.0, and the envelope has already cleared the un-pickedup span.
    # ~~the density floor~~ — since 2026-09-28 the floor is the envelope's
    # own one slot, because the density band is removed by owner ruling.
    _floor = ENVELOPE["slots_per_line"][0]
    ana_choices = [a for a in ([0.0] if melody is not None else _anacrusis_choices(sub))
                   if (bars * beats - a) * sub >= _floor]
    anacrusis = {fn: (0.0 if melody is not None else rng.choice(ana_choices))
                 for fn in dict.fromkeys(funcs) if ks[fn] > 0}

    # THE WORD INDEX A PLACEMENT MAY NAME. Two bounds, and the second is this
    # plan's own (`MISSING.md` M-80): ~~the floor's measured tokens-per-line
    # floor says what a line of English verse RELIABLY carries~~ the longest
    # real sung line says how deep a tied word may sit at all (REPINNED
    # 2026-11-23, owner's ruling: the per-line word cap comes out), and the
    # shortest line THIS PLAN drew says what it can carry AT ALL. A plan whose
    # sections run seven slots after their pickup was still asking for the
    # seventh word, because the ceiling was a module-level constant computed
    # before the meter was even drawn — measured at 5 plans in 400 naming a
    # word past what the line could hold and 4 more needing more distinct
    # words than syllables.
    # MINUS ONE, because a numbered word and the LAST word must be different
    # words or the two groups binding them meet (`joint_findings`' fourth
    # cause). Reserving the final word is what makes `end` co-drawable with
    # any `T<n>` this pool holds.
    _spans = [(bars * beats - a) * sub for a in anacrusis.values()] \
        or [bars * beats * sub]
    _cap_lo = min(int(line_syllable_ceiling(s)) for s in _spans)
    _max_token = max(1, min(longest_line_words(), _cap_lo - 1))

    # THE DENSITY COORDINATE (`MISSING.md` M-191, ruled 2026-09-01 under the
    # owner's delegation). Each line's participation was drawn uniform over
    # [1, line_binding_ceiling] — E[want] = 2.5 at the ceiling of 4 — so the
    # MEAN bound words per line was pinned near 2.5 by the draw itself and
    # the sparse band ~~the five listenable songs~~ M-181's five songs (struck
    # 2026-09-04, M-238) occupy (<= 1.5, M-181) was
    # unreachable at ANY seed and ANY length: `plan --sweep=1-100
    # --want=bound_words_per_line<=1.5` accepted 0 of 99. The owner refused
    # both extremes — a plan that binds only line ends and one that binds
    # everything — so the count stays DRAWN; what it lacked was a coordinate
    # ABOVE the line. A plan now draws its own cap, uniform over
    # [1, line_binding_ceiling], and every line draws uniform over [1, cap]:
    # a cap of 1 is the classic end-rhyme song with one web binding a line,
    # a cap of 4 is exactly the old draw, and the sweep's
    # `bound_words_per_line` / `binding_cap` can select either.
    # DRAWN FROM A STREAM OF ITS OWN, seeded on (seed, "density"), so the
    # main stream is undisturbed: a seed whose cap draws the ceiling plans
    # byte for byte as it did before this coordinate existed. MEASURED
    # 2026-09-01 over seeds 1-40 against the pre-ruling planner: 8 seeds
    # draw the ceiling, 3 of them are byte-identical (minus the two new
    # disclosure keys), and the other 5 moved at the PATTERN draw — M-190's
    # recurrence rule, each of the five having drawn its chorus once — and
    # not here. The end-rhyme pass is unchanged and still binds free line
    # ends on top of this.
    # ~~The draw above~~ REMOVED 2026-10-04 with the web bindings below: the
    # owner ruled that rhymes tie only line ends, so there is no density to
    # draw. `bound_words_per_line` still measures what a plan binds.

    # Lay out sections and line slots.
    sections, line_slots = [], []
    #: WHICH WORDS EACH LINE ALREADY BINDS. A line may join a further group
    #: only at a word it does not already bind — see the overlap draw below
    #: for why that is what makes an overlapping cover satisfiable without
    #: words.
    #: ~~WHICH PLACEMENTS EACH LINE ALREADY CARRIES~~ — the placement NAME was
    #: the wrong coordinate and it is the whole of `MISSING.md` M-80's fourth
    #: cause: four of the names this pool draws denote only TWO words (`end`
    #: and `endword` are the last, `head`, `headrime` and `T1` the first), so
    #: the invariant this comment states was tested against something that
    #: does not answer it, and 94% of plans landed two declared rhyme groups
    #: on one word. `placement_word` is the coordinate that answers it.
    used = {}
    bar, line_no = 1, 1
    counts = {}
    first_seen = {}
    groups, returns = [], []
    # The first line of each sung section with new words, in order: the
    # spans a reprise may bring back (#902).
    fresh_heads, reprise_draws, reprise_lineless = [], [], []
    reprise_rng = random.Random(f"{seed}/reprise")
    # Singleton classes establish differences in final sound but have no pair to bind.
    paired_groups = [group for group in terminal_groups if len(group) > 1]
    from quality.catalog_shape import rhyme_source_groups
    source_groups = rhyme_source_groups(paired_groups, prescribed_returns)
    if prescribed_returns:
        returns.extend(prescribed_returns)
    _section_blocks = []
    for fn in funcs:
        counts[fn] = counts.get(fn, 0) + 1
        name = f"{fn.upper()}{counts[fn]}"
        scheme_key = name if instance_schemes else fn
        k = scheme_sizes[scheme_key]
        # BARS FOLLOW THE PHRASE COUNT, which for a sung section IS its line
        # count and for a wordless one is its own draw. `max(k, 1)` used to
        # stand here and it is what made an instrumental exactly one line's
        # worth of music whatever else the plan did — the freebie this
        # section's own comment now records.
        n_bars = (k if k else phrases[fn]) * bars
        ana = anacrusis.get(fn, 0.0)
        sections.append({"name": name, "function": fn,
                         "bars": n_bars, "start_bar": bar,
                         "meter": dict(meter)})
        if song_form is not None:
            written_as = song_form["sections"][len(sections) - 1].get("sourceRole")
            if written_as is not None:
                sections[-1]["source_role"] = written_as
            # A PART OF A ROLE WHOSE PARTS DIFFER IN SIZE keeps the
            # catalog's word for it (owner's ruling, 2026-12-08, "Label
            # parts differently"): the brief names the section by it, and
            # the grader compares it only with parts of the same label.
            labelled = song_form["sections"][len(sections) - 1].get("part")
            if labelled is not None:
                sections[-1]["part"] = labelled
        first = line_no
        for i in range(k):
            line_slots.append({
                "line": line_no, "section": name, "function": fn,
                "bar": bar + i * bars, "beat": 1 + ana,
                "duration": bars * beats - ana})
            line_no += 1
        bar += n_bars
        if k == 0:
            continue
        # A SECTION WHOSE ROW RETURNS VERBATIM COMES BACK WORD FOR WORD IN
        # EVERY FORM (owner's ruling, 2026-11-15, replacing the half of D7,
        # 2026-10-27, that planned a second chorus under `open` as new
        # lines). The form decides whether a section MUST recur
        # (`FORM_RECURS`) and whether a hook is declared; what a chorus does
        # when it recurs is `FunctionSpec.returns_as`, the same in any form.
        # Both chat sessions of the 2026-11-14 retests ran under `open` and
        # delivered two choruses with no word in common.
        # A REPRISE IS "a declared return of earlier material, later and
        # changed" (its row): its first line comes back from earlier in the
        # song. That is the function's own definition, not the form's, so it
        # is planned IN EVERY FORM (#671 A7): ~~`REPRISE_BRINGS_NOTHING_BACK`
        # grades a reprise under `open` too~~, and a plan that gave it no
        # return pair drew that note on a draft written to its brief.
        # (2026-11-18: since stage 5 that note is not given under a plan; the
        # pair planned here is judged as RETURN_NOT_VERBATIM.)
        # WHICH LINE COMES BACK (#902): the row names no source, so the
        # source is drawn with equal odds over the first lines of the earlier
        # sung sections with new words. ~~It was always the first chorus
        # line, else line 1.~~ A line the catalog already copies here is
        # its own declared return and is kept. Its row asks only for some
        # section before it, so a reprise may follow wordless sections alone:
        # what comes back then is music, with no sung line to repeat, and it
        # gets no pair. ~~A drawn order with no sung section before the
        # reprise was drawn again~~: that was a second placement rule beside
        # `placement_findings`, which the length proof does not read.
        # SUCH A REPRISE STILL SINGS NEW WORDS (2026-11-23), so its first
        # line is a source for a later reprise, as any sung section's is.
        # ~~It was no source~~, and a second reprise with only it before
        # was planned with no line to bring back.
        copied = any(first in g[1:] for g in prescribed_returns) or (
            fn in VERBATIM_RETURNERS and fn in first_seen)
        if fn == "reprise" and not copied and not fresh_heads:
            reprise_lineless.append(first)
            fresh_heads.append(first)
        elif fn == "reprise" and not copied:
            source = reprise_rng.choice(fresh_heads)
            returns.append([source, first])
            reprise_draws.append({"line": first, "source": source,
                                  "sources": list(fresh_heads)})
        elif not copied:
            fresh_heads.append(first)
        if fn in VERBATIM_RETURNERS and fn in first_seen:
            returns.extend([first_seen[fn] + i, first + i]
                           for i in range(k))
        else:
            if fn in VERBATIM_RETURNERS:
                first_seen[fn] = first
            # Lines only: the TYPE decides the places (D3), and may take part
            # of a drawn block, in `_assign_types` below.
            if not terminal_groups:
                blocks = _abs_groups(by_func[scheme_key], first)
                _section_blocks.append((list(range(first, first + k)), blocks))
            # OVERLAPPING GROUPS, DRAWN AND NOT ONLY DECLARABLE (2026-08-23).
            #
            # Doctrine 2's own sentence is that maximal cliques MAY OVERLAP —
            # "structures with no letter representation" — and the mandate
            # layer has accepted overlapping groups since it was written.
            # The GENERATOR could not produce one: its groups come from an
            # RGS code, which is a PARTITION, so a whole class of structure
            # was declarable and never drawable. On this repository's own
            # rule that the planner is the front door and hand-written
            # mandates are for tests, that is the class of song the system
            # WORKING AS INTENDED can never write — probability exactly zero,
            # which is the "move 37" ban committed by omission rather than by
            # weighting.
            #
            # AND THE PLACEMENT COORDINATE IS WHAT MAKES IT SATISFIABLE. Two
            # groups binding one line at the SAME WORD are a joint constraint
            # on ONE word, and whether any word answers both is
            # `joint_field`'s question — which needs words, and a plan has
            # none. At DIFFERENT words they constrain different words of the
            # line and no such question arises. So a line may join a second
            # group only at a WORD it does not already bind: satisfiable BY
            # CONSTRUCTION rather than by a search a plan cannot run.
            # ~~at a PLACEMENT it does not already carry~~ — struck 2026-08-23
            # (`MISSING.md` M-80). The placement name is not the word: `end`
            # and `endword` are one word between them, `head`, `headrime` and
            # `T1` another, and `headrime`/`T1` are the IDENTICAL SPAN of it.
            # Under the name test this paragraph's own conclusion was false in
            # 94% of plans, which is why `used` keys on `placement_word` and
            # why `joint_findings` checks the conclusion rather than asserting
            # it.
            #
            # DIMENSION BY DIMENSION, never uniform over the leaves: the
            # count first, then each group's size, then its members. Uniform
            # over covers would weight a shape by how many memberships it
            # admits, which is the enumeration bias v2's own smoke run found
            # in the meter sampler.
            # THE WEB DRAW (extra mid-line groups per line, M-191) WAS HERE
            # until 2026-10-04, REMOVED by the owner's ruling that rhymes tie
            # only line ends. It added groups at word positions inside lines
            # on top of the scheme's own groups; the scheme's groups above are
            # now the whole rhyme plan.

    total = line_no - 1

    # The hook SLOT: a line of the first instance of a function this plan
    # actually DREW MORE THAN ONCE, drawn by seed (see below). The plan writes no words, so it
    # declares a POSITION; fill_plan realises the text into the blueprint's
    # hooks list.
    #
    # RECURRENCE IS THE WHOLE CONDITION (2026-08-23, `MISSING.md` M-84, owner's
    # ruling *"promote HOOK_DOES_NOT_RECUR to a flag"*). This read
    # ~~`s["function"] == "chorus"`~~ and stopped, never asking whether that
    # chorus COMES BACK — so a hook was declared in a section drawn once in
    # **219 of 400 seeds (54.8%)**, every one of them a chorus. Once the code
    # is a flag that is a requirement NO WRITER CAN MEET: no choice of words
    # makes a section recur, and `grid`'s own message says so — *"A hook is
    # defined by RETURN; one occurrence is a phrase."* Individually the hook
    # slot is legal and the one-chorus pattern is legal; their CONJUNCTION is
    # unwritable, which is `joint_findings`' subject one layer out.
    #
    # THE PREFERENCE IS THE VOCABULARY'S, NOT A LITERAL. ~~`chorus` wins when
    # a recurring one is present~~ (#902: true only while chorus and tag were
    # the verbatim returners). A returning `hook` section wins, since it IS
    # the hook; then the earliest sung section whose row returns VERBATIM
    # (`FunctionSpec.returns_as`) and that recurs, in song order, whatever its
    # function; then, for a native form only, any recurring sung section.
    # `choices.hook` says which rule chose the line.
    # Reading the drawn `sections` costs no entropy, so every seed's groups,
    # meter and schemes are byte-identical either side of this repair.
    from quality import grid as _GR   # lazy, as everywhere else in this file
    drawn = {}
    for s in sections:
        drawn[s["function"]] = drawn.get(s["function"], 0) + 1
    recurs = {fn for fn, n in drawn.items()
              if n > 1 and fn not in WORDLESS_FUNCTIONS}
    verbatim = {fn for fn in recurs
                if getattr(_GR.SECTION_FUNCTIONS.get(fn), "returns_as", "")
                == "verbatim"}
    hook_slot, hook_refused = None, ""
    # NO HOOK UNLESS THE FORM ASKS FOR A RETURN (D7, 2026-10-27): a hook slot
    # is checked at grade time (`HOOK_ABSENT`), so under `open` none is
    # declared, and the plan says why.
    # A `hook` section "IS the hook" (its row): when one returns, the hook
    # line is in it.
    # A CATALOG FORM ASKS FOR A RETURN BY ITS OWN SECTIONS (#902): it asks
    # when it places a sung section whose row returns word for word more than
    # once. A line it repeats inside new-words sections is not a hook.
    if song_form is not None:
        asks, pools = bool(verbatim), ({"hook"} & verbatim, verbatim)
    else:
        asks = form_asks_return(form)
        pools = ({"hook"} & verbatim, verbatim, recurs)
    # WHICH LINE OF THAT POOL IS THE HOOK IS DRAWN (owner's ruling,
    # 2026-12-14: anything not given is drawn by seed). ~~The first line of
    # the earliest section in the pool~~ was a fixed rule standing in for a
    # draw. The POOL ORDER above is the vocabulary's meaning of "hook" and is
    # kept; within the first pool that holds a sung line, the hook is drawn
    # with equal odds over every sung line of the first occurrence of each
    # function in it. Where the pool's sections return word for word, only a
    # line that comes back (a planned return pair) is a candidate, since a
    # hook is defined by RETURN; where none does, every line of those first
    # occurrences is. A stream of its own, keyed on this candidate's seed, so
    # every other draw of every seed is byte-identical either side of it.
    _hook_rules = ("equal odds over the sung lines of the first returning "
                   "hook section",
                   "equal odds over the sung lines of the first occurrence of "
                   "each sung function whose row returns word for word and "
                   "that recurs",
                   "equal odds over the sung lines of the first occurrence of "
                   "each sung function that recurs")
    _returning = {n for g in returns if len(g) > 1 for n in g}
    hook_rule, hook_candidates = None, []
    for i_rule, (rule, pool) in enumerate(
            zip(_hook_rules, pools if asks else ())):
        firsts = {}
        for s in line_slots:
            if s["function"] in pool:
                firsts.setdefault(s["function"], s["section"])
        heads = set(firsts.values())
        lines_in = [s["line"] for s in line_slots if s["section"] in heads]
        if not lines_in:
            continue
        back = [n for n in lines_in if n in _returning]
        hook_candidates = back if (i_rule < 2 and back) else lines_in
        hook_rule = rule + (
            ", a line that comes back word for word"
            if hook_candidates is back else "")
        hook_slot = (hook_candidates[0] if len(hook_candidates) == 1 else
                     random.Random(f"{seed}/hook").choice(hook_candidates))
        break
    if hook_slot is None and song_form is not None:
        hook_refused = (
            f"the catalog form {song_form['id']!r} places no sung section that "
            f"returns word for word more than once, so no line is the hook")
    elif hook_slot is None and not asks:
        hook_refused = (
            f"the form {form!r} asks for no section to return, and a hook is "
            f"planned only when the request asks for a returning form")
    elif hook_slot is None:
        # A REFUSAL IS NOT AN ABSENCE (doctrine 20). Silence here would read
        # as "this shape has no hook worth naming"; the truth is that nothing
        # in it comes back, so no position can carry one.
        hook_refused = (
            "no function this pattern drew occurs more than once, and a hook "
            "is defined by RETURN — so this shape declares no hook rather "
            "than naming a position no writer could make recur "
            "(`grid.HOOK_DOES_NOT_RECUR`)")

    # Structures: the pool is rows calibrated FOR ENGLISH — this planner
    # plans English songs, and a table fitted on one tradition is not
    # quietly applied to another (doctrine 8; kalevala-alliteration is
    # calibrated ("fin",) and deliberately absent here). A pool of one is
    # a forced pick and consumes no entropy.
    from quality import structures as _ST
    spool = sorted(s.name for s in _ST.STRUCTURES.values()
                   if "eng" in s.calibrated)
    struct_meta = {}
    for fn in dict.fromkeys(funcs):
        if ks[fn] == 0:
            continue
        name = spool[0] if len(spool) == 1 else rng.choice(spool)
        struct_meta[fn] = {"name": name, "chosen_from": list(spool)}

    # EACH GROUP'S TYPE, THEN ITS PLACES (D1, D3). A stream of its own, seeded
    # from the plan's seed, so the shape above is the same whichever types a
    # writer declares for which groups; drawn after the shape, and before the
    # narrative and the denominator, which keep the main stream.
    binding_overrides = relations
    additional_bindings = []
    terminal_pool = None
    if terminal_groups:
        from quality.catalog_shape import terminal_rhyme_relation
        # A prescribed group with no stated type DRAWS one (#902), equal odds
        # over the eligible types that rhyme at both line endings, as every
        # other group draws over the whole eligible set.
        terminal_pool = [name for name in eligible_types() if terminal_rhyme_relation(name)]
        # These are absolute catalog classes, possibly spanning several stanzas.
        # Binding one exact block at a time prevents carving into a different class.
        _section_blocks = [(group, [group]) for group in source_groups]
        binding_overrides, additional_bindings = _terminal_bindings(
            paired_groups, relations, relation)
    # A tied word stays inside a catalog line's exact count (the
    # fixed-syllable repair, `catalog_line_rooms`); a form with no counted
    # line has no rooms, and its draw is untouched.
    line_rooms = (catalog_line_rooms(song_form.get("lineRequirements", ()), total,
                                     prescribed_returns) if song_form else {})
    groups, _type_rels, _type_records, _unplaced = _assign_types(
        _section_blocks, random.Random(f"{seed}/types"), _max_token,
        declared=None if terminal_groups else relation, per_group=binding_overrides,
        reserve_end=bool(song_form and song_form.get("endingWords")),
        pool=terminal_pool, whole=bool(terminal_groups), rooms=line_rooms)
    if terminal_groups and [record["lines"] for record in _type_records] != source_groups:
        raise PlanRefused("the selected rhyme type cannot bind the whole prescribed terminal group")

    bound_copy_lines = set()
    for index, requested in additional_bindings:
        block = paired_groups[index]
        extra_rng = random.Random(f"{seed}/catalog-extra/{index}")
        name, schema = _schema_of(requested)
        copies = [set(block).intersection(group) for group in prescribed_returns]
        copies = [group for group in copies if len(group) > 1]
        for group in copies:
            bound_copy_lines.update(group)
        members, why = fit_type(schema, block, extra_rng, _max_token,
                                verbatim_groups=copies, reserve_end=True, rooms=line_rooms)
        if members is None:
            raise JointRefused(f"the requested additional relation cannot bind the whole catalog group: {why}",
                               codes=("TYPE_DOES_NOT_FIT",),
                               findings=[{"code": "TYPE_DOES_NOT_FIT", "line": block[0], "detail": why}])
        label = SC.label((len(groups),))
        groups.append(members)
        _type_rels[label] = f"schema:{name}"
        _type_records.append({"group": label, "lines": list(block), "drawn_block": list(block),
                              "type": name, "chosen_from": "declared", "proposed": [name], "rejected": []})

    # A COPY HAS ITS FIRST LINE'S ROOM (bug hunt F24; the owner's ruling
    # 2026-11-21, "give the copy equal room"). The start beat is drawn per
    # section kind, so a line that comes back word for word in a section of
    # another kind (a reprise of a chorus line) sat on that kind's start and
    # had fewer slots than the line it repeats: a line inside its own
    # section's limit drew SLOTS_EXCEEDED on its copy, which the writer must
    # copy exactly. Every copy now starts on its first line's beat and runs
    # as long; its bar is its own. Bars per line and the meter are one per
    # plan, so the length fits the copy's bars as it fits the first line's.
    # A section may then start its lines on different beats, and the brief
    # says so line by line (`timing_head`).
    _slot_of = {s["line"]: s for s in line_slots}
    _copies = return_roots(
        {"returns": ";".join(",".join(map(str, g)) for g in returns)})
    for _copy, _root in _copies.items():
        if _copy in _slot_of and _root in _slot_of:
            _slot_of[_copy]["beat"] = _slot_of[_root]["beat"]
            _slot_of[_copy]["duration"] = _slot_of[_root]["duration"]

    plan = {
        "plan_version": 3,
        "request": {"form": form, "lines": lines, "seed": seed,
                    "relation": relation, "relations": dict(relations or {}),
                    "functions": functions, "title": title,
                    "narrative": narrative, "wants": ["".join(w) for w in _wants]},
        "envelope": {k: (list(v) if isinstance(v, tuple) else v)
                     for k, v in ENVELOPE.items()},
        "choices": {
            "pattern": {"functions": list(funcs),
                        "chosen_from": (f"generated grammar: {len(_CELLS)} "
                                        f"cell types x "
                                        f"1..{_cells_hi} cells under the drawn total and declared brief, "
                                        f"optional intro/outro/coda, "
                                        f"roster {len(GENERATOR_ROSTER)} "
                                        f"of {_vocab_size()} functions; "
                                        # CONDITIONED, SAID SO (#902): the
                                        # delivered order is the draw that
                                        # passed placement, not the proposal.
                                        f"an order the placement rules "
                                        f"refuse is drawn again"
                                        + ("; stated counts built into the draw: "
                                           + recurrence["requested"]
                                           if recurrence.stated else "")
                                        # WHAT THE TABLE LEFT TO THE CHECK
                                        # (fix round, 2026-11-18): said only
                                        # when the whole table was past
                                        # `_BUILT_STATES`.
                                        + ("; checked on each draw, not "
                                           "built (the built table holds at "
                                           f"most {_BUILT_STATES} entries): "
                                           + ", ".join(_left)
                                           if _left else ""))},
            "meter": {"value": dict(meter),
                      "beats_per_line": beats_pl,
                      "slots_per_line": beats_pl * sub,
                      "chosen_from": f"{meter_space_size()} derived cycles "
                                     f"(beats envelope "
                                     f"{list(ENVELOPE['beats_per_line'])}, "
                                     f"slots envelope "
                                     f"{list(ENVELOPE['slots_per_line'])}), "
                                     f"measured BY DERIVATION ON THE "
                                     f"DECLARED COORDINATE: 1 of {n_beats} "
                                     f"beats-per-line values, weighted "
                                     f"equally per doubling of beats per line "
                                     f"(P(k) proportional to "
                                     f"ln((k+1)/k)), then 1 of "
                                     f"{n_fact} bars x subdivision "
                                     f"factorisation(s) of {beats_pl} beats, "
                                     f"then 1 of {_n_compositions_23(beats)} "
                                     f"groupings of {beats}. The line runs "
                                     f"{beats_pl} beat(s) — at most "
                                     f"{PLANNED_LINE_CHARS}, the most beats "
                                     f"this planner gives a line "
                                     f"— and holds {beats_pl * sub} "
                                     f"slot(s). The pair share follows from "
                                     f"how many ways each beat count "
                                     f"factorises. The denominator is drawn "
                                     f"separately, last: see "
                                     f"choices.unit. A draw the joint "
                                     f"gate refuses is redrawn and the "
                                     f"redraw disclosed (choices."
                                     f"seed_redraw, or brief_selection "
                                     f"when wants are declared), so a "
                                     f"delivered plan is the draw "
                                     f"conditioned on the gate accepting "
                                     f"it: the weighted proposal "
                                     f"conditioned on acceptance, not "
                                     f"exactly per doubling"},
            # WHERE EACH GROUP BINDS: decided by its type's registry
            # placement (D3), never drawn apart from the type.
            "placements": {"pool": "by type",
                           "measure": "each group's members are placed where "
                                      "its type's spans and placement rules "
                                      "put them; only that type's positions "
                                      "are bound"},
            "schemes": scheme_meta,
            "structures": struct_meta,
            "anacrusis": {fn: {"value": v, "chosen_from": ana_choices}
                          for fn, v in anacrusis.items()},
            "bars_per_line": bars,
            "subdivision": sub,
        },
        "total_lines": total,
        "sections": sections,
        "line_slots": line_slots,
        "hook_slot": hook_slot,
        # WHY there is none, when there is none — never silence (doctrine 20).
        # "" means a hook WAS declared; a sentence means the shape could not
        # carry one and says what about the shape stopped it.
        "hook_slot_refused": hook_refused,
        # THE WRITER'S DECLARATION, echoed so the grading command can name
        # it and so a reader of a stored plan can see what was asked for --
        # `""` and `[]` mean NOBODY SAID, never "the default was chosen".
        "relation": relation or "",
        #: `""` means NOBODY DECLARED A TITLE. ~~`fill_plan` writes that
        #: straight through~~ (2026-12-14): `choices.title` then records the
        #: title draw, and `fill_plan` draws the words from the draft.
        "title": title or "",
        "functions": list(roster) if roster else [],
        #: requested functions the sampled pattern did NOT use. A DISCLOSURE,
        #: not a failure: a roster is an allow-list, and a plan that happens
        #: not to reach `bridge` this seed has not disobeyed anything. Silence
        #: here would let a writer believe they got a section they did not.
        "functions_unused": sorted(set(roster) - set(funcs)) if roster else [],
        # MEMBERS CARRY THEIR PLACEMENT since 2026-08-23: `3` is the end of
        # line 3 (what a bare number has always meant) and `3.head` is its
        # first word. `--groups=` parses both, so a plan that drew all-ends
        # is byte-identical to what this line always emitted.
        "groups": ";".join(",".join(str(x) for x in g) for g in groups),
        "returns": ";".join(",".join(map(str, group)) for group in returns),
        "subdivision": sub,
    }
    # NO SECOND PASS ADDS END GROUPS (D3, 2026-10-27): `end_rhyme_groups`
    # re-realised each section's scheme at the line ends, an obligation no
    # type asked for. Only the drawn type's positions are bound now.
    #
    # EACH GROUP CARRIES ITS TYPE (D1), handed to the grader through the
    # mandate's per-group `relations`, spelled `schema:<registry name>` —
    # internal plan data; the writer is shown the generated rule (D5).
    if catalog is not None:
        plan["request"]["song_form"] = deepcopy(song_form)
        turn_paths = {section["name"]: iter(declared["linePaths"])
                      for section, declared in zip(plan["sections"], song_form["sections"])
                      if "linePaths" in declared}
        for slot in plan["line_slots"]:
            if slot["section"] in turn_paths:
                slot["divisionPath"] = deepcopy(next(turn_paths[slot["section"]]))
        for section, declared in zip(plan["sections"], song_form["sections"]):
            if "divisionPath" in declared:
                section["divisionPath"] = deepcopy(declared["divisionPath"])
        duties = [part.get("vocalDuty") for part in song_form["sections"]]
        if any(duties):
            size = max(duties.count("distinct-solo"), 2 if {"ensemble", "full", "reprise"}.intersection(duties) else 1)
            if any(p.get("sourceRole") == "contrasting-part" for p in song_form["sections"]):
                size = max(size, 3)
            roster = [f"v{i + 1}" for i in range(size)]
            plan["vocal_roster"] = roster
            if {"ensemble", "full"}.intersection(duties):
                plan["choir_roster"] = list(roster)
            owners = iter(roster)
            for section, duty in zip(plan["sections"], duties):
                if duty:
                    section["performers"] = (list(roster) if duty in ("full", "ensemble", "reprise") else
                                             [next(owners)] if duty == "distinct-solo" else [roster[0]])
        plan["choices"]["pattern"]["chosen_from"] = "declared catalog section sequence"
        if "bars_per_line" in catalog and melody is None:
            plan["choices"]["meter"]["chosen_from"] = (
                f"native meter draw conditioned on {bars} bars per line from the catalog section lengths")
    plan["choices"]["total_lines"] = {"value": total, "chosen_from": _length_from}
    if hook_rule:
        plan["choices"]["hook"] = {"value": hook_slot, "chosen_from": hook_rule,
                                   "candidates": list(hook_candidates),
                                   "drawn": len(hook_candidates) > 1}
    # A TITLE NOBODY GAVE IS DRAWN (owner's ruling, 2026-12-14: anything not
    # given is drawn by seed). ~~`None` stays `""` and TITLE_UNDECLARED
    # stands~~ was a fixed fill standing in for a draw. The plan writes no
    # words, so it draws the LINE the title will come from: the hook line
    # when it declares one, since the grader's own rule asks a title to be an
    # unbroken run of the hook line's words (`grid.hook_findings`); else a
    # sung line with equal odds. `fill_plan` draws the run of that line's
    # words once the draft exists (`draw_title`). A stream of its own, so
    # every other draw is byte-identical either side. A given title is
    # carried untouched and draws nothing.
    if not title and line_slots:
        _tstream = f"{seed}/title"
        if hook_slot:
            _tcands = [hook_slot]
            _tfrom = ("the hook line: a title is graded as one unbroken run "
                      "of the hook line's words")
        else:
            _tcands = [s["line"] for s in line_slots]
            _tfrom = "equal odds over the sung lines"
        _tline = (_tcands[0] if len(_tcands) == 1 else
                  random.Random(_tstream).choice(_tcands))
        plan["choices"]["title"] = {
            "line": _tline, "chosen_from": _tfrom,
            "candidates": _tcands, "stream": _tstream,
            "drawn": len(_tcands) > 1,
            "words": TITLE_WORDS_RULE}
    if _phrase_from:
        plan["choices"]["wordless_phrases"] = {
            fn: {"value": phrases[fn], "chosen_from": src} for fn, src in _phrase_from.items()}
    if reprise_draws or reprise_lineless:
        plan["choices"]["reprise"] = {
            "value": [[d["source"], d["line"]] for d in reprise_draws],
            "chosen_from": "for each reprise, equal odds over the first lines "
                           "of the earlier sung sections with new words; a "
                           "reprise with no sung section before it brings "
                           "back no line",
            "sources": [d["sources"] for d in reprise_draws],
            **({"no_line_before": reprise_lineless} if reprise_lineless else {})}
    plan["relations"] = dict(_type_rels)
    plan["choices"]["relations"] = {
        "chosen_from": (
            f"one type per group, equal odds over the "
            f"{len(eligible_types())} eligible types (`type_eligibility`); "
            f"a type with no valid placement for its group is rejected and "
            f"the group redraws, trying a type an earlier group rejected "
            f"first; an explicit choice is kept"
            if terminal_pool is None else
            f"one type per prescribed group, equal odds over the "
            f"{len(terminal_pool)} eligible types that rhyme at both line "
            f"endings (`terminal_rhyme_relation`); a type that cannot bind the "
            f"whole group is rejected and the group redraws, trying a type an "
            f"earlier group rejected first; an explicit choice is kept"),
        "value": dict(_type_rels),
        "groups": _type_records,
        "unplaced": list(_unplaced)}

    # THE JOINT GATE (`MISSING.md` M-80). Every constraint above is
    # individually legal and their CONJUNCTION is what nothing held. Asked of
    # the FINISHED dict rather than of the draw, so it is the same check a
    # hand-written plan gets and so no repair upstream can make it pass by
    # not being asked. Refused BEFORE the brief is built: a brief is what a
    # writer reads, and handing one out is the moment the plan stops costing
    # a seed and starts costing a draft.
    #
    # A fixed lexical length narrows the grid ceiling on this particular draw.
    # Keep the draw's native placements intact and report a conflicting seed.
    catalog_measures = song_form.get("lineRequirements", []) if song_form else []
    if song_form and song_form.get("lineProfile") == "alliterative-long-line":
        catalog_measures = [{"line": n, "stresses": 4} for n in range(1, total + 1)]
    if catalog_measures or bound_copy_lines:
        from quality.catalog_shape import line_fit_conflicts
        conflicts = line_fit_conflicts(plan, catalog_measures, bound_copy_lines)
        if conflicts:
            raise SeedRefused("catalog line requirements conflict with the drawn plan: " +
                              "; ".join(f"L{item['line']} {item['code']}: {item['detail']}"
                                        for item in conflicts))
    if song_form and song_form.get("endingWords"):
        ending_class = {line: index for index, members in enumerate(song_form["endingWords"]["groups"])
                        for line in members}
        for group in groups:
            occupied = set()
            for member in group:
                number, _, place = str(member).partition(".")
                identity = ending_class.get(int(number))
                if identity is None or placement_word(place or "end") != LAST_WORD:
                    continue
                if identity in occupied:
                    raise SeedRefused("a drawn rhyme would bind two required copies of the same ending word")
                occupied.add(identity)
    joint = joint_findings(plan)
    if joint:
        codes = sorted({c for c, _, _ in joint})
        raise JointRefused(
            "this seed's constraints cannot be satisfied together — "
            + f"{len(joint)} finding(s) over {len({ln for _, ln, _ in joint})}"
            + f" line(s), {', '.join(codes)}:\n"
            + "\n".join(f"  L{ln} {code}: {detail}"
                        for code, ln, detail in joint)
            + "\nEach gate this plan passed is a separate layer and no layer "
              "held their conjunction; this one does. Try another seed.",
            codes=codes,
            findings=[{"code": code, "line": ln, "detail": detail}
                      for code, ln, detail in joint])

    # THE NARRATIVE COLLAPSE (M-121, the joker card played). One atom per
    # sung section, one junction per seam, drawn UNIFORM over the legal
    # story line-ups of THIS shape — or carried from the writer, who
    # silences the draw (M-117's precedence, ruled again for this
    # coordinate). Entropy is consumed LAST, after every existing draw
    # and after the joint gate. (No relation is drawn any more, so the
    # line-up reads the stream one relation draw per group earlier than it
    # did: seeded line-ups moved when the relation draw was removed.) A shape
    # admitting NO line-up is DISCLOSED and still ships: the sound plan
    # is writable, the story layer simply has nothing to ask, and the
    # harm-check registration records such seeds as refused-by-layer for
    # the experiment without costing the planner one (doctrine 20 — a
    # disclosure, not an absence). No grader reads this coordinate: the
    # brief is the carrier and the enforcement split is step 5's, after
    # its own sitting.
    _fns = [s["function"] for s in plan["sections"]]
    if narrative == "off":
        plan["narrative"] = {"mode": "off"}
    elif narrative is not None:
        _check_lineup(_fns, narrative)
        _pos, _sfns = _NV.sung_sequence(_fns)
        plan["narrative"] = {
            "mode": "declared",
            "lineups": _NV.count_lineups(_fns),
            # a declaration may spell bare atoms/junctions (the CLI's
            # grammar) or full triples (the API's); both are stored as
            # the triples the brief and the validator read.
            "atoms": [
                list(a) if isinstance(a, (list, tuple))
                else [_pos[k], _sfns[k], a]
                for k, a in enumerate(narrative["atoms"])],
            "junctions": [
                list(j) if isinstance(j, (list, tuple))
                else [_pos[k], _pos[k + 1], j]
                for k, j in enumerate(narrative["junctions"])]}
    else:
        _n_lineups = _NV.count_lineups(_fns)
        if _n_lineups:
            _lu = _NV.draw_lineup(_fns, rng)
            plan["narrative"] = {"mode": "drawn", "lineups": _n_lineups,
                                 "atoms": _lu["atoms"],
                                 "junctions": _lu["junctions"]}
        else:
            plan["narrative"] = {
                "mode": "none", "lineups": 0,
                "reason": "this shape admits NO story line-up under the "
                          "ruled vocabulary — its opening section demands "
                          "an atom that needs a past, or no legal junction "
                          "chain survives. The sound plan is unaffected; "
                          "the writer writes unguided on this axis."}
    plan["choices"]["narrative"] = {
        "chosen_from": (
            "NOT DRAWN — the writer declared the line-up and a declared "
            "coordinate is carried, never sampled over" if narrative
            not in (None,) and narrative != "off" else
            "narrative=off — the writer silenced the layer" if
            narrative == "off" else
            f"uniform over the {plan['narrative'].get('lineups', 0)} "
            f"legal story line-ups of this shape (quality/narrative.py, "
            f"M-121; the count is exact, and the draw comes after every "
            f"other draw but the denominator's, choices.unit)"),
        "value": {k: v for k, v in plan["narrative"].items()
                  if k != "reason"}}
    plan["choices"]["shape_attempts"] = _attempt + 1
    if melody is None:
        from quality.melody import NOTE_DENOMINATORS
        unit = _sample_unit(rng)
        for sec in plan["sections"]:
            sec["meter"]["unit"] = unit
        plan["choices"]["meter"]["value"]["unit"] = unit
        plan["choices"]["unit"] = {
            "value": unit,
            "chosen_from": (
                f"uniform over the {len(NOTE_DENOMINATORS)} declarable "
                f"denominators {list(NOTE_DENOMINATORS)}, independent of the "
                f"beats and the grouping, drawn entropy-last. It names the "
                f"pulse's note value; the slot arithmetic never reads it.")}
    if melody is not None:
        plan["melody"] = melody
        plan["request"]["melody"] = deepcopy(melody)
        plan["choices"]["meter"]["chosen_from"] = "declared melody; no meter draw"
        plan["choices"]["melody"] = {"mode": "declared", "repeat": "each lyric line",
                                      "underlay_certified": False, "pitch_certified": False}
    _check_catalog_score(song_form, melody)
    if song_form and song_form.get("spokenClose"):
        sec, last = plan["sections"][0], plan["line_slots"][-1]
        beats = sec["meter"]["beats"]
        half = sec["bars"] * beats * 2
        cut = rng.randint(1, half - 1)
        pitches = rng.sample(range(105, 290), 2)
        sec["accompaniment"] = {"instrument": "guitar", "figures": [
            [{"start": start, "ticks": cut, "pitch_hz": pitches[0]},
             {"start": start + cut, "ticks": half - cut, "pitch_hz": pitches[1]}]
            for start in (0, half)]}
        start = ((last["bar"] - sec["start_bar"]) * beats + last["beat"] - 1) * 4
        width = last["duration"] * 4
        if start != int(start) or width != int(width):
            raise SeedRefused("the spoken close needs quarter-pulse event boundaries")
        last["speech_event"] = {"start": int(start), "ticks": int(width), "articulation": "speech"}
    if song_form and "closingChord" in song_form:
        sec, last = plan["sections"][0], plan["line_slots"][-1]
        start = ((last["bar"] - sec["start_bar"]) * sec["meter"]["beats"] + last["beat"] - 1) * 4
        width = last["duration"] * 4
        if width < 4 or int(start) != start or int(width) != width:
            raise SeedRefused("the closing chord needs one full pulse on the final line")
        duration = rng.randint(4, int(width))
        root = rng.randint(120, 240)
        plan["vocal_roster"] = [f"v{n}" for n in (1, 2, 3, 4)]
        sec["closing_chord"] = [
            dict(performer=part, start=int(start + width) - duration, ticks=duration, pitch_hz=root * ratio)
            for part, ratio in zip(plan["vocal_roster"], (1, 5/4, 3/2, 2))]
    if song_form and "imitationRepeats" in song_form:
        from quality.melody import assign_imitative_score
        if not assign_imitative_score(rng, plan, song_form["imitationRepeats"]):
            raise SeedRefused("the selected voice entries and loops do not fit this score grid")
    if song_form and any("melodyGroup" in p for p in song_form["sections"]):
        from quality.melody import MelodyValidationError, assign_section_melodies
        try:
            assign_section_melodies(rng, plan["sections"], song_form["sections"], sub)
        except MelodyValidationError as exc:
            # Only these section scores came from the draw. A stated
            # phrase was validated separately before the section layout.
            raise SeedRefused(str(exc)) from exc
        except ValueError as exc:
            raise PlanRefused(str(exc)) from exc
    plan["writer_brief"] = writer_brief(plan)
    return plan


#: Every argument `_make_plan_candidate` receives but its seed, read from its
#: signature so a parameter added later is in the key (`_EDGE_VERDICTS`).
_CANDIDATE_KEY = tuple(p for p in inspect.signature(
    _make_plan_candidate).parameters if p != "seed")


#: How `draw_title` picks the words, said once for the plan and the blueprint.
TITLE_WORDS_RULE = ("equal odds over the unbroken runs of that line's words, "
                    "drawn from the draft's line, again whenever that line "
                    "changes")


def _title_spans(text):
    """-> [(first, last, title)]: every unbroken run of `text`'s
    whitespace words that starts and ends on a word holding a letter or
    digit, and whose graded words (`grid.tokens`) are one unbroken run of the
    line's own, edge punctuation trimmed. A mark standing alone (a dash) is
    no title's edge, so no run is counted twice."""
    from quality import grid as _GR
    words = str(text).split()
    whole = _GR.tokens(text)
    worded = [bool(re.search(r"\w", w)) for w in words]
    out = []
    for i in range(len(words)):
        for j in range(i, len(words)):
            if not (worded[i] and worded[j]):
                continue
            t = re.sub(r"^[^\w]+|[^\w]+$", "", " ".join(words[i:j + 1]))
            tk = _GR.tokens(t) if t else []
            if tk and any(whole[k:k + len(tk)] == tk
                          for k in range(len(whole) - len(tk) + 1)):
                out.append((i, j, t))
    return out


def draw_title(draw, text):
    """-> the drawn title's record for the line `text`, or None when the
    line has no word. `draw` is the plan's `choices.title` (or a blueprint's
    `title_draw`): its `stream` keys the draw, so the same line always gives
    the same title and a changed line gives the title drawn from its new
    words."""
    spans = _title_spans(text)
    if not spans:
        return None
    i, j, t = random.Random(f"{draw['stream']}/words").choice(spans)
    return {"title": t, "line": draw["line"], "span": [i, j],
            "stream": draw["stream"], "drawn": True,
            "chosen_from": draw.get("chosen_from", ""),
            "words": TITLE_WORDS_RULE}


def fill_plan(plan, lines):
    """Plan + the writer's lines -> a complete blueprint dict.

    Count mismatch is refused, not truncated: the blueprint reader correlates
    by POSITION, and a silent zip would misalign every line after the first
    difference — the same argument `quality/fit.py` makes for its own count
    refusal.
    """
    want = plan["total_lines"]
    got = [l for l in lines if l.strip()]
    if len(got) != want:
        raise PlanRefused(f"the plan declares {want} line(s) and the draft "
                          f"carries {len(got)} — they must be the same song.")
    hooks = []
    if plan.get("hook_slot"):
        hooks = [got[plan["hook_slot"] - 1]]
    # A TITLE NOBODY GAVE IS DRAWN FROM THE DRAFT'S OWN WORDS (2026-12-14):
    # the plan drew the line (`choices.title`), and this draws the unbroken
    # run of that line's words by the same stream. A given title is carried.
    title, title_draw = plan.get("title") or "", None
    _td = (plan.get("choices") or {}).get("title")
    if not title and isinstance(_td, dict) and _td.get("line"):
        title_draw = draw_title(_td, got[_td["line"] - 1])
        if title_draw:
            title = title_draw["title"]
    return {
        # CARRIED FROM THE PLAN, not re-derived and never guessed: this was
        # the literal `""` that made `TITLE_UNDECLARED` unanswerable through
        # the verbs (see `make_plan`). ~~A plan with no declared title still
        # writes `""` here~~ (2026-12-14): it writes the title drawn above,
        # and `title_draw` says it was drawn, from which line and words.
        **{k: deepcopy(plan[k]) for k in ("vocal_roster", "choir_roster") if k in plan},
        **({"melody": deepcopy(plan["melody"])} if "melody" in plan else {}),
        **({"song_form": deepcopy(catalog_contract(plan))}
           if catalog_contract(plan) else {}),
        "title": title,
        **({"title_draw": title_draw} if title_draw else {}),
        "hooks": hooks,
        # THE HOOK IS A SLOT, AND THE TEXT ABOVE IS WHAT THE SLOT HOLDS NOW
        # (`MISSING.md` M-212, 2026-09-03). `hooks` is a snapshot of the
        # hook line's words at fill time, and the grader's HOOK_ABSENT looks
        # for that text in the draft it is grading — so once the loop
        # revised the hook line itself, the snapshot occurred 0 times and
        # every legal rewrite of that line was rejected as a new flag. The
        # slot is carried beside the text so `Reviser._function_findings`
        # can re-read the hook from the CURRENT draft's line at that slot;
        # a hand-written blueprint with `hooks` and no `hook_slot` is graded
        # exactly as before.
        "hook_slot": plan.get("hook_slot") or None,
        # WHY THERE IS NO SLOT, WHEN THERE IS NONE (issue #676, 2026-11-12).
        # The plan's own sentence, carried so the grader can tell a hook the
        # PLAN declined to declare from one a writer forgot: with a declared
        # title the second is a requested question left unanswered, and the
        # first is a question nobody asked (`Reviser._function_findings`).
        # "" when a slot was declared, exactly as the plan writes it.
        "hook_slot_refused": plan.get("hook_slot_refused") or "",
        "sections": deepcopy(plan["sections"]),
        "lines": [{"text": got[s["line"] - 1], "bar": s["bar"],
                   "beat": s["beat"], "duration": s["duration"],
                   "section": s["section"],
                   **({"speech_event": deepcopy(s["speech_event"])} if "speech_event" in s else {}),
                   **({"divisionPath": deepcopy(s["divisionPath"])} if "divisionPath" in s else {})}
                  for s in plan["line_slots"]],
    }


def _entry_phrase(beat):
    """-> the bracket clause for lines that start on `beat` of their first
    bar: "" on beat 1, else `, each line starts on beat 2` (`beat 1½`).

    ~~`_pickup_phrase`, ", one-beat pickup"~~ REPLACED 2026-11-21 (bug hunt
    F4): the planner's late start is not a pickup. A line drawn with an
    anacrusis of `a` beats starts on beat 1 + a and runs to its last
    barline (`duration = bars * beats - a`), so nothing is sung before it,
    and fit's own LATE_ENTRY note on that line says "An entry, not a
    pickup". A writer who read "one-beat pickup" put a syllable on the empty
    beat and drew SLOTS_EXCEEDED. The clause now names the beat the grader
    names, in the brief's own fraction style (`_beats_text`).
    """
    if beat == 1:
        return ""
    return f", each line starts on beat {_beats_text(Fraction(beat).limit_denominator(64))}"


def timing_head(lines, beat):
    """-> the row that heads one start's rows in a section whose lines start
    on different beats (bug hunt F24): `lines 3, 7: each starts on beat 2`,
    `line 5: starts on beat 1`. The bracket says only that the lines start
    on different beats; this row names which lines start where, and the rows
    under it give those lines' beats and room. A line that comes back word
    for word keeps its first line's start and length, wherever it lands."""
    at = _beats_text(Fraction(beat).limit_denominator(64))
    ns = sorted(set(lines))
    if len(ns) == 1:
        return f"line {ns[0]}: starts on beat {at}"
    # Consecutive lines as one run (`Lines 3–9`, as the rhyme rows write
    # them), every line named, never cut short.
    runs, start = [], ns[0]
    for a, b in zip(ns, ns[1:] + [None]):
        if b != a + 1:
            runs.append(str(start) if start == a else f"{start}–{a}")
            start = b
    return f"lines {', '.join(runs)}: each starts on beat {at}"


def _end_bound_group(members):
    """-> True when EVERY member of this group binds at the line END.

    ONE DEFINITION (doctrine 1) of the question `audible_share` partitions
    by. A bare line number IS the end in
    another coat (`--groups=` has meant that since the day placements
    were spelled), `<line>.end` is the same slot written out, and
    `<line>.endword` anchors at the word start of that same last word —
    all three are heard at the line's end. Anything else (`head`, `T4`,
    a searched span) puts a member INSIDE a line, and a group with one
    such member is not heard as the line ends binding whatever relation
    it stands in.
    """
    for m in members:
        m = str(m).strip()
        if "." in m and m.split(".", 1)[1] not in ("end", "endword"):
            return False
    return True


def audible_share(plan):
    """-> the plan's END-BOUND groups partitioned by whether a listener
    hears their DECLARED relation as end rhyme (`MISSING.md` M-192). A
    RECORD (M-73).

    An END-BOUND group is one whose every member binds at the line end
    (`end` / `endword`). A group with no declared relation (`bare`) is
    judged against every relation, so which relations its pairs stand in —
    and whether any of them is heard as end rhyme — is decided by the words
    and reported per pair by the grade (`relations.audible_relations`). A
    declared schema counts as audible by `relations.audible_as_end_rhyme` —
    both spans at the line-final token, nucleus AND coda required to agree.
    """
    from quality import relations as _RLa
    rels = plan.get("relations") or {}
    out = {"end_bound": 0, "audible": 0, "bare": 0, "inaudible": [],
           "unclassified": [],
           "audible_names": []}
    for gi, g in enumerate((plan.get("groups") or "").split(";")):
        if not g.strip():
            continue
        members = [m.strip() for m in g.split(",")]
        if not _end_bound_group(members):
            continue
        out["end_bound"] += 1
        name = rels.get(SC.label((gi,))) or plan.get("relation")
        if not name:
            out["bare"] += 1
            continue
        from quality.rhyme_types import resolve_relation
        sname, kind = resolve_relation(name)
        # This inventory's predicate belongs to the schema registry. A
        # class or named type is an explicit different judge, not a bare
        # default and not a schema with the same spelling.
        if kind != 'schema':
            out["unclassified"].append(name)
            continue
        sch = _RLa.REGISTRY.get(sname)
        if sch is not None and _RLa.audible_as_end_rhyme(sch):
            out["audible"] += 1
            out["audible_names"].append(sname)
        else:
            out["inaudible"].append(sname)
    return out


def section_label(sec):
    """The name a section's bracket prints: its function, or for a few
    catalog roles the role, in capitals. A part the catalog labels (one of
    a role's parts that differ in size: an octave and a quatrain, both
    sung as verses) prints its label (2026-12-08, "Label parts
    differently")."""
    if isinstance(sec.get("part"), str) and sec["part"]:
        # One word, as every other bracket name: the label's hyphens print
        # as underscores, which the brief's prose reads as spaces.
        return sec["part"].upper().replace("-", "_").replace(" ", "_")
    if (sec.get("source_role"), sec["function"]) in (("chant", "chorus"), ("call", "chorus"), ("sonnet", "verse"), ("master-sonnet", "verse")):
        return sec["source_role"].upper()
    return sec["function"].upper()


def _ordinal(n):
    """-> 1st, 2nd, 3rd, 4th, 11th, 21st."""
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def section_header(sec, slots):
    """The bracket header for one section — measurements SURFACED from the
    section's own dict and its own line slots, the same numbers the grid
    grades (the owner's rule, 2026-08-18: measured-and-followed means
    required in the output, as implementation, not prose). ONE builder
    serves the writer brief and the rendered song so the two can never
    disagree, and reading per section keeps the rows honest the day
    meters vary between sections."""
    im = sec["meter"]
    size = (f"{sec['bars']} bar{'s' if sec['bars'] != 1 else ''} "
            f"of {im['beats']}/{im['unit']}")
    label = section_label(sec)
    if not slots:
        return f"[{label} — instrumental — {size}, no words]"
    entry = (_entry_phrase(slots[0]["beat"])
             if len({s["beat"] for s in slots}) == 1
             else ", lines start on different beats")
    n = len(slots)
    return (f"[{label} — {n} "
            f"line{'s' if n != 1 else ''} — {size}{entry}]")


def render_blueprint_song(blueprint, lines):
    """Render declared placements with the same headers as a generated plan.

    Match section instances by name AND start bar: repeated chorus names
    must not collect each other's lines. Never infer a missing meter.
    """
    from quality.fit import from_blueprint
    if isinstance(blueprint, str):
        with open(blueprint, encoding="utf-8") as fh:
            blueprint = json.load(fh)
    sections, placements = from_blueprint(blueprint)
    if len(lines) != len(placements):
        raise PlanRefused("blueprint and draft line counts differ")
    out = []
    for declared, sec in zip(blueprint["sections"], sections):
        indices = [i for i, p in enumerate(placements)
                   if (p.section, p.section_start_bar) ==
                   (sec["name"], sec["start_bar"])]
        header = dict(declared, function=declared.get("function") or sec["name"])
        slots = [{"beat": placements[i].beat} for i in indices]
        out.append(section_header(header, slots))
        out.extend(lines[i] for i in indices)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def render_song(plan, lines):
    """The filled song in PERFORMANCE ORDER — every section under its own
    bracket header, every line written out in full, returns included
    verbatim, blank line between sections. This is the copy-paste
    artifact, and it is the SYSTEM'S output now: until 2026-08-18 the
    delivered song text was assembled by hand in an operator's chat
    (Undertow, Count to Five), which is the no-private-instruments flaw
    this function closes. Count mismatch refuses exactly as `fill_plan`
    does and for the same reason."""
    want = plan["total_lines"]
    got = [l for l in lines if l.strip()]
    if len(got) != want:
        raise PlanRefused(f"the plan declares {want} line(s) and the draft "
                          f"carries {len(got)} — they must be the same song.")
    if (catalog_contract(plan) or {}).get("printedParagraphs"):
        return "\n\n".join(got).rstrip() + "\n"
    out = []
    for sec in plan["sections"]:
        slots = [s for s in plan["line_slots"]
                 if s["section"] == sec["name"]]
        out.append(section_header(sec, slots))
        for s in slots:
            out.append(got[s["line"] - 1])
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def line_pulses_and_heads(sec, slot):
    """-> (pulses, group heads) a line spans, or None when its section's
    meter declares no grouping.

    The SAME arithmetic `quality.fit.Placement` does (`pulses` is the slot's
    duration; heads are `meter.Cycle.heads_between` over [start, end)),
    written here because plan.py may not import fit (move-37:
    test_plan's import check). test_plan holds this equal to fit's own
    Placement on every section it plans, so the two cannot drift."""
    m = sec.get("meter") or {}
    groups = m.get("groups") or ()
    if not groups or not m.get("beats"):
        return None
    period = Fraction(m["beats"])
    starts, at = [], Fraction(0)
    for g in groups:
        starts.append(at)
        at += Fraction(g)
    start = ((slot["bar"] - sec["start_bar"]) * period
             + Fraction(slot["beat"]) - 1)
    end = start + Fraction(slot["duration"])
    heads, k = 0, start // period
    while k * period < end:
        heads += sum(1 for s in starts if start <= k * period + s < end)
        k += 1
    return Fraction(slot["duration"]), heads


_VULGAR = {(1, 2): "½", (1, 4): "¼", (3, 4): "¾", (1, 8): "⅛",
           (3, 8): "⅜", (5, 8): "⅝", (7, 8): "⅞", (1, 3): "⅓", (2, 3): "⅔"}


def _beats_text(d):
    """A Fraction of pulses as a writer counts it: 7½, not 7.5."""
    whole, part = math.floor(d), d - math.floor(d)
    if not part:
        return str(whole)
    frac = _VULGAR.get((part.numerator, part.denominator),
                       f" {part.numerator}/{part.denominator}")
    return f"{whole}{frac}" if whole else frac.strip()


def _pulse_rows(sec, slot):
    """-> the brief rows naming a line's beats (pulses) and strong beats
    (group heads), in a writer's words, or []. Disclosure, not instruction:
    every count below is a note fit.py may write (SPARSE, CROWDED,
    PROMINENCE_EXCEEDS_HEADS), and every one of them is a note."""
    got = line_pulses_and_heads(sec, slot)
    if got is None:
        return []
    d, heads = got
    beats = (f"{_beats_text(d)} beat (pulse)" if d <= 1
             else f"{_beats_text(d)} beats (pulses)")
    if heads == 0:
        strong = "none of them strong (no group head falls inside the line)"
        stress = ("no strong beat falls inside the line, so any stressed "
                  "syllable falls off one, a setting choice, not a fault")
    elif heads == 1:
        strong = "1 of them strong (a group head)"
        stress = ("up to 1 stressed syllable can sit on the strong beat; "
                  "any others fall off it, a setting choice, not a fault")
    else:
        strong = f"{heads} of them strong (group heads)"
        stress = (f"up to {heads} stressed syllables can sit on strong "
                  f"beats; any others fall between them, a setting choice, "
                  f"not a fault")
    if d.denominator == 1:
        n = d.numerator
        fit = (f"{n} syllable{'' if n == 1 else 's'} put"
               f"{'s' if n == 1 else ''} one on each beat; fewer leave beats "
               f"open and more divide them, notes about the setting, not "
               f"faults")
    else:
        # A fractional span has no count the density notes leave silent:
        # fewer syllables than pulses is SPARSE, more is CROWDED (fit.py).
        lo, hi = math.floor(d), math.ceil(d)
        head = (f"{lo} syllable{'' if lo == 1 else 's'} leave"
                f"{'s' if lo == 1 else ''} part of a beat open and {hi} "
                f"divide{'s' if hi == 1 else ''} one" if lo else
                "any syllable divides the beat")
        fit = f"{head}; every count is a note about the setting, not a fault"
    return [f"      each line: {beats}, {strong}",
            f"      {fit}; the ceiling below is room, not a target",
            f"      {stress}"]


#: The brief row that carries `plan["narrative"]` as data.
STORY_RECORD_TAG = "Story record (the draft's meaning is not graded against it): "

#: The shape codes that grade a planned song's hook line
#: (`grid.hook_findings`). ~~HOOK_DOES_NOT_RECUR and HOOK_CONFINED stood here
#: too~~ (2026-11-18): the plan returns the hook line, and the grader gives
#: neither where the mandate does (stage 5). A hook that does not come back
#: is RETURN_NOT_VERBATIM, a row of `STOP_RULES` below.
HOOK_CODES = ("HOOK_ABSENT",)


def _graded(codes):
    """-> "CODE (severity), ..." for shape codes, each severity read from
    `grid.severity_of`, the one table that rules on them."""
    from quality import grid as _GR
    return ", ".join(f"{c} ({_GR.severity_of(c)})" for c in codes)


#: COPIES OF TWO GRADER NUMBERS THIS MODULE MAY NOT IMPORT (the move-37
#: import guard in `test_plan.test_the_measure` keeps `sentencehood` and
#: `revise` out of the planner). `test_plan.test_the_stop_rules` holds each
#: copy equal to the grader's own value, so they cannot drift apart.
#: `sentencehood.ADOPTED`, the stacked-draft gate's adopted numbers.
STACKED_DRAFT_ADOPTED = {
    "FUNC_SHARE_MAX": 0.15,
    "COMMAS_PER_TOKEN_MIN": 0.15,
    "MIN_TOKENS": 4,
    "STACKED_FRACTION_MAX": 0.125,
    "MIN_LINES": 8,
}
#: `revise.ReviseDeclaration.modal_exclusion`: at most this many partners
#: per word are banned by the second writing ban.
#: REPINNED 2026-11-22 (owner's ruling): ~~6~~ 3, with the grader's value.
WRITING_BAN_PARTNERS = 3

#: EVERY RULE THAT CAN STOP A PLANNED SONG, one row per blocking code (the
#: gate census's GATED codes plus the reviser's writing bans), as data:
#: `applies` names the condition in `_STOP_APPLIES` under which the rule can
#: stop THIS plan's song, `stop` says how it stops it (`flag`: the grade
#: stands and the song is held back; `ungraded`: the length checks do not
#: run and the draft cannot pass, though the other findings stand;
#: `unjudged`: a coverage obligation is refused and the draft cannot pass;
#: `grid`: read from `grid.severity_of`), and `limit` names the function in
#: `_STOP_LIMITS` that words the rule with the grader's own numbers. A row
#: whose `applies` is `never` carries `never`, the stated reason it cannot
#: fire on a planned song; `test_plan.test_the_stop_rules` checks each reason
#: against the code and holds the keys equal to the census. A row that counts
#: words carries `words`, what its grader's own tokenizer keeps inside a word
#: (`features.QualityFeatures._tokens` for the floor's rows,
#: `sentencehood._tokens` for the stacked-draft row); this module may not
#: import either, so test_plan probes each tokenizer and holds the copy equal.
STOP_RULES = {
    "CATALOG_FORM_MISMATCH": {"applies": "catalog_form", "stop": "flag",
                              "limit": "catalog_form"},
    "OUT_OF_CALIBRATED_LENGTH": {"applies": "always", "stop": "ungraded",
                                 "limit": "length_reach",
                                 "words": {"accented": True,
                                           "straight_apostrophe": True,
                                           "curly_apostrophe": True,
                                           "hyphen": True}},
    "STACKED_DRAFT": {"applies": "stacked_min_lines", "stop": "flag",
                      "limit": "stacked",
                      "words": {"accented": False,
                                "straight_apostrophe": True,
                                "curly_apostrophe": False,
                                "hyphen": False}},
    "SLOTS_EXCEEDED": {"applies": "sung_lines", "stop": "flag",
                       "limit": "syllables"},
    "SCHEME_VIOLATION": {"applies": "groups", "stop": "flag",
                         "limit": "group_rule"},
    "RETURN_NOT_VERBATIM": {"applies": "returns", "stop": "flag",
                            "limit": "returns"},
    # ~~"applies": "hook_slot", "limit": "hook_recurs"~~ (2026-11-18): the
    # row said a hook whose words are in no other line stops a planned song.
    # Since stage 5 the grader gives no such flag where the mandate returns
    # the hook line, and RETURN_NOT_VERBATIM above asks more: the whole class
    # word for word.
    "HOOK_DOES_NOT_RECUR": {"applies": "never", "stop": "grid", "never":
                            "the plan returns the hook line word for word, "
                            "so a hook that does not come back is "
                            "RETURN_NOT_VERBATIM, and the grader gives no "
                            "HOOK_DOES_NOT_RECUR where the mandate returns "
                            "the hook line"},
    "TITLE_NOT_IN_HOOK": {"applies": "hook_slot_and_title", "stop": "grid",
                          "limit": "title_in_hook"},
    # ~~"applies": "groups"~~ (bug hunt F6, 2026-11-22): the grader asks
    # neither writing ban of a pair that repeats its word, so a plan whose
    # every group must repeat its word cannot be stopped by either.
    "HOMEOTELEUTON": {"applies": "ban_groups", "stop": "flag",
                      "limit": "same_spelled_ending"},
    "MODAL_RHYME": {"applies": "ban_groups", "stop": "flag",
                    "limit": "common_partner"},
    # NOT A FLAG AND NOT IN THE CENSUS'S GATED SET: the note the grader
    # files on each line of a pair it could not judge (`Reviser.inspect`,
    # `rep["refusals"]`). The pair's `rhyme` coverage obligation is then
    # refused, the coverage is not certified, and `song` exits 2.
    # `test_plan.test_the_stop_rules` probes the grader for exactly that.
    "SCHEME_UNREADABLE": {"applies": "groups", "stop": "unjudged",
                          "limit": "unjudged_pair", "layer": "rhyme"},
    # The same, one layer over: on a seeded grade the plan is the blueprint,
    # so a line with a word that has no reading refuses that line's `meter`
    # obligation (`Reviser.inspect`, the blueprint's coverage rows), filed
    # as `meter:<CODE>:L<n>` under one of the four codes it names there.
    # `fit.fit_line` files NOTHING_READ when no word of the line has a
    # reading, and COUNT_IS_A_LOWER_BOUND when some word has one.
    "NOTHING_READ": {"applies": "sung_lines", "stop": "unjudged",
                     "limit": "nothing_read", "layer": "meter"},
    "COUNT_IS_A_LOWER_BOUND": {"applies": "sung_lines", "stop": "unjudged",
                               "limit": "unjudged_line", "layer": "meter"},
    # The same, one layer over again (2026-11-23): the song-function
    # questions `grid.song_function_report` asks of a planned song's own
    # sections, each refused on a draft whose words it cannot compare. A
    # refusal here refuses the `function:draft` obligation (`Reviser.inspect`,
    # `blocking`), so the draft cannot pass. Each row names the sections the
    # grader compares in THIS plan (`_compared_sections`), and prints only
    # where it has some.
    "END_WORD_UNREADABLE": {"applies": "compared_sections", "stop": "unjudged",
                            "limit": "end_word_unreadable",
                            "layer": "function"},
    "CHANNEL_NOT_MEASURED": {"applies": "contrasted_sections",
                             "stop": "unjudged",
                             "limit": "channel_not_measured",
                             "layer": "function"},
    "STUB_RETURN": {"applies": "returned_sections", "stop": "unjudged",
                    "limit": "stub_return", "layer": "function"},
    "RETURN_SLOTS_UNRESOLVED": {"applies": "returned_sections",
                                "stop": "unjudged",
                                "limit": "return_slots_unresolved",
                                "layer": "function"},
    "REPRISE_STUB": {"applies": "reprised_sections", "stop": "unjudged",
                     "limit": "reprise_stub", "layer": "function"},
    "REPRISE_SIDE_HAS_NO_WORDS": {"applies": "reprised_sections",
                                  "stop": "unjudged",
                                  "limit": "reprise_no_words",
                                  "layer": "function"},
    "TITLE_LONGER_THAN_HOOK": {"applies": "hook_slot_and_title",
                               "stop": "unjudged",
                               "limit": "title_longer_than_hook",
                               "layer": "function"},
    # The other two meter refusals `Reviser.inspect` names, left out of
    # the brief with the reason each cannot fire on a graded song.
    "PROMINENCE_UNDECIDED": {"applies": "never", "stop": "unjudged",
                             "layer": "meter", "never":
                             "a word whose dictionary readings disagree on "
                             "a syllable's stress gives its line more than "
                             "one whole reading, and `fit.fit_line` judges "
                             "the line one whole reading at a time "
                             "(`LineUnits.candidates`), each with every "
                             "stress decided; no phonology the grader uses "
                             "leaves a stress undecided any other way "
                             "(`fit.INERT`)"},
    "BEATGRID_INCOMPLETE": {"applies": "never", "stop": "unjudged",
                            "layer": "meter", "never":
                            "only a declared beat map with a gap raises it, "
                            "and the grade passes no beat map to "
                            "`fit.fit_line`"},
    "ZERO_DURATION": {"applies": "never", "stop": "flag", "never":
                      "the plan gives every line a length above zero"},
    "BEAT_OUTSIDE_CYCLE": {"applies": "never", "stop": "flag", "never":
                           "the plan starts every line inside its bar"},
    "START_BEFORE_SECTION": {"applies": "never", "stop": "flag", "never":
                             "the plan starts no line before its section"},
    "OVERRUNS_SECTION": {"applies": "never", "stop": "flag", "never":
                         "the plan ends every line inside its section"},
    "START_OFF_GRID": {"applies": "never", "stop": "flag", "never":
                       "the plan starts every line on a slot of its grid"},
    "HOOK_ABSENT": {"applies": "never", "stop": "grid", "never":
                    "the hook is the draft's own hook line, so it is always "
                    "there, and a plan with no hook line asks for no hook"},
    "CLICHE_PAIR": {"applies": "never", "stop": "flag", "never":
                    "the default declaration lists no banned pairs"},
}

#: How each kind of stop reads in the brief.
STOP_KINDS = {"flag": "flag", "ungraded": "ungraded", "unjudged": "unjudged"}


def _stop_kind(code):
    """-> "flag", "ungraded" or "unjudged" for one `STOP_RULES` row."""
    kind = STOP_RULES[code]["stop"]
    if kind == "grid":
        from quality import grid as _GR
        kind = _GR.severity_of(code)
    return STOP_KINDS[kind]


def _floor_pairs(plan):
    """-> the line pairs the grader hands the floor for this plan: the
    plan's mandated pairs bound at both plain line ends, under the default
    structure, under no declared schema whose spans are not both the plain
    end span, and not a verbatim return. The same reading
    `revise._floor_pair_groups` makes, held equal to it by test_plan. A
    schema is read through `_schema_of`, so `rhyme_types` stays confined
    to `audible_share` (`test_plan.test_the_measure`)."""
    from quality import structures as _ST
    groups = [[x for x in g.split(",")]
              for g in str(plan.get("groups") or "").split(";") if g.strip()]
    if not groups:
        return []
    rets = ([[int(x) for x in r.split(",")]
             for r in plan["returns"].split(";")]
            if plan.get("returns") else None)
    m = SC.mandate(groups, n_lines=plan["total_lines"], returns=rets,
                   relations=plan.get("relations"),
                   default_relation=plan.get("relation"))
    end = _SL.parse_slot("1.end").rule
    ident = {(i, j) for i, j, *_ in m.return_pairs()}
    out = set()
    for i, j, k in m.pairs():
        if ((i, j) in ident
                or not _SL.is_default_spelling(_SL.spell_slot(m.slot_of(k, i)))
                or not _SL.is_default_spelling(_SL.spell_slot(m.slot_of(k, j)))
                or m.structure_of(k) != _ST.DEFAULT):
            continue
        rels = (tuple(m.relations_of(k)) if hasattr(m, "relations_of")
                else ((m.relation_of(k),) if m.relation_of(k) else ()))
        off_end = any(sch is not None and sch.spans != (end, end)
                      for _nm, sch in (_schema_of(w) for w in rels))
        if not off_end:
            out.add((i, j))
    return sorted(out)


def _ban_groups(plan):
    """-> True when some group's rule lets its two lines end on different
    words. The writing bans judge only those pairs: `Reviser.earned_pair_ban`
    passes a pair that repeats its word, and a group whose rule makes its
    pair the same word (`relations.identity_forced`) repeats it whenever it
    is met (bug hunt F6)."""
    groups = [g for g in str(plan.get("groups") or "").split(";") if g.strip()]
    rels = plan.get("relations") or {}
    for gi in range(len(groups)):
        _nm, sch = _schema_of(rels.get(SC.label((gi,)), plan.get("relation")))
        if sch is None or not _RL.identity_forced(sch):
            return True
    return False


def _compared_sections(plan):
    """-> what the grader compares in this plan's song, as
    `grid.song_function_report` compares it: the three lists
    `grid.asked_comparisons` gives for the plan's section functions (the one
    place they are built), each read down to the sections compared.

    - "returns": [(first, later)], for each function asked whether it comes
      back the same that the plan gives two or more sections: its first
      section and each later one (`grid.return_findings`). A function the
      convention expects at most once stands at the song's edge and the
      planner deals it once (`test_plan.test_the_planner_reads_no_list_of_
      once_rows`), so it never has a later section here.
      Where the function's sections carry more than one catalog part label
      (an octave and a quatrain, both verses), each label's own sections
      are compared apart, first with each later (`grid.part_groups`).
    - "reprises": [(earlier, later)], for each reprise pair asked: the first
      section of the earlier function and each section of the later one
      that comes after it (`grid.reprise_findings`), where both carry lines.
    - "contrasts": [(function, other)], each pair asked whether the two
      differ (`grid.bridge_contrast`).

    Sections are the plan's own section dicts. test_plan holds the first two
    equal to the report's own detail on seeded plans of every form, so the
    rows cannot name a comparison the grader does not make."""
    from quality import grid as _GR
    secs = plan["sections"]
    asked = _GR.asked_comparisons([s["function"] for s in secs])
    sung = {s["section"] for s in plan.get("line_slots") or ()}
    of = lambda fn: [i for i, s in enumerate(secs) if s["function"] == fn]
    returns = []
    for fn in asked["returns"]:
        at = [secs[k] for k in of(fn)]
        # A part is compared only with parts of its own catalog label
        # (`grid.part_groups`, 2026-12-08), as the report compares it.
        for group in (_GR.part_groups(at, fn,
                                      part_of=lambda s: s.get("part") or "")
                      or [at]):
            if len(group) >= 2:
                returns += [(group[0], later) for later in group[1:]]
    reprises = []
    for later, earlier in asked["reprises"]:
        src = of(earlier)[0]
        reprises += [(secs[src], secs[k]) for k in of(later)
                     if k > src and secs[src]["name"] in sung
                     and secs[k]["name"] in sung]
    return {"returns": returns, "reprises": reprises,
            "contrasts": list(asked["contrasts"])}


def _lines_named(plan, secs):
    """-> "line 11" or "lines 1 to 7", over the lines of `secs` in order;
    sections apart are listed apart ("line 11 and line 15").

    RUNS (2026-11-30, the owner's answer of 29 Nov, "so every setting
    fits"; Refs #913): sections of the same length whose first lines step
    evenly are said as the first two, "and so on every N lines", and the
    last ("line 3, line 6 and so on every 3 lines to line 150"), wherever
    that is shorter than listing them. A reader lists every line from it;
    test_plan reads each run back to the long list."""
    spans = []
    for sec in secs:
        ln = [s["line"] for s in plan["line_slots"]
              if s["section"] == sec["name"]]
        if ln:
            spans.append((ln[0], ln[-1]))
    one = lambda a, b: f"line {a}" if a == b else f"lines {a} to {b}"
    parts, i = [], 0
    while i < len(spans):
        j = i + 1
        while (j < len(spans) and spans[j][1] - spans[j][0] == spans[i][1] - spans[i][0]
               and spans[j][0] - spans[j - 1][0] == spans[i + 1][0] - spans[i][0]):
            j += 1
        listed = [one(*s) for s in spans[i:j]]
        run = (f"{listed[0]}, {listed[1]} and so on every "
               f"{spans[i + 1][0] - spans[i][0]} lines to {listed[-1]}"
               if j - i >= 3 else None)
        if run and len(run) < len(", ".join(listed)):
            parts.append(run)
            i = j
        else:
            parts.append(listed[0])
            i += 1
    return (parts[0] if len(parts) == 1
            else ", ".join(parts[:-1]) + " and " + parts[-1])


def _returns_named(plan, returns):
    """-> one phrase per comparison of a section with a later one of its
    function, in order, from `_compared_sections`' "returns": a first
    section compared with two or more later ones of the same name is ONE
    phrase, "the chorus at line 3 with each later chorus (line 6, line 9
    and so on every 3 lines to line 150)" (2026-11-30, Refs #913), and
    any other is "the chorus at line 3 with the chorus at line 6"."""
    out, k = [], 0
    while k < len(returns):
        first, later = returns[k][0], []
        while k < len(returns) and returns[k][0] is first:
            later.append(returns[k][1])
            k += 1
        name = section_label(first)
        pairs = [f"{_section_named(plan, first)} with "
                 f"{_section_named(plan, b)}" for b in later]
        group = (f"{_section_named(plan, first)} with each later "
                 f"{name.lower().replace('_', ' ')} "
                 f"({_lines_named(plan, later)})")
        # SHORTER ONLY (2026-11-30, the owner's ruling on #913): the group
        # stands where it takes fewer characters than the pairs it names.
        if (len(later) >= 2 and all(section_label(b) == name for b in later)
                and len(group) < len("; ".join(pairs))):
            out.append(group)
        else:
            out += pairs
    return out


def _section_named(plan, sec, first=False):
    """-> "the chorus at line 11", or "the first chorus, at line 11": a
    section by the name its bracket prints (`section_label`) and its
    lines."""
    name = section_label(sec).lower().replace("_", " ")
    return (f"the first {name}, at {_lines_named(plan, [sec])}" if first
            else f"the {name} at {_lines_named(plan, [sec])}")


def _function_named(plan, fn):
    """-> "the chorus (line 11 and line 15)": every section of one function
    and their lines."""
    secs = [s for s in plan["sections"] if s["function"] == fn]
    name = section_label(secs[0]).lower().replace("_", " ")
    return f"the {name} ({_lines_named(plan, secs)})"


_STOP_APPLIES = {
    "catalog_form": lambda plan: bool(catalog_contract(plan)),
    "always": lambda plan: True,
    "never": lambda plan: False,
    "groups": lambda plan: bool(str(plan.get("groups") or "").strip()),
    "ban_groups": _ban_groups,
    "returns": lambda plan: bool(plan.get("returns")),
    "hook_slot_and_title": lambda plan: bool(plan.get("hook_slot")
                                             and plan.get("title")),
    "stacked_min_lines": lambda plan: (plan["total_lines"]
                                       >= STACKED_DRAFT_ADOPTED["MIN_LINES"]),
    "sung_lines": lambda plan: bool(plan.get("line_slots")),
    # A FLOOR PAIR FLAG NEEDS TWO PAIRS: with one pair the floor declines to
    # tell a repeated ending from a refrain and writes a note
    # (`floor.SlopFloor`, "only one rhyme pair here").
    "floor_pairs": lambda plan: len(_floor_pairs(plan)) >= 2,
    "compared_sections": lambda plan: bool(
        _compared_sections(plan)["returns"]
        or _compared_sections(plan)["reprises"]),
    "returned_sections": lambda plan: bool(
        _compared_sections(plan)["returns"]),
    "reprised_sections": lambda plan: bool(
        _compared_sections(plan)["reprises"]),
    "contrasted_sections": lambda plan: bool(
        _compared_sections(plan)["contrasts"]),
}


def _syllable_capacity(plan):
    """-> the most syllables this plan's lines may carry without a
    SLOTS_EXCEEDED flag: each line's `line_syllable_ceiling`, summed (the
    sum `bound_token_share` takes per section). None with no line slots."""
    if not plan.get("line_slots"):
        return None
    sub = plan["subdivision"]
    return sum(int(line_syllable_ceiling(float(s["duration"]) * sub))
               for s in plan["line_slots"])


def _span(vals, fmt):
    """-> "A" or "A to B" for the smallest and largest of `vals`."""
    a, b = fmt(min(vals)), fmt(max(vals))
    return a if a == b else f"{a} to {b}"


def _stacked_floor(n_lines):
    """-> the fewest stacked lines of `n_lines` that stop the song, by the
    grader's own comparison (share >= the adopted fraction)."""
    frac = STACKED_DRAFT_ADOPTED["STACKED_FRACTION_MAX"]
    return min(c for c in range(n_lines + 1) if c / n_lines >= frac)


#: What the floor and the stacked-line test count as grammar words: the
#: closed-class tags (`features.FUNCTION_TAGS`), each named in plain words.
#: A copy this module may not import (the move-37 guard keeps `features`
#: out); `test_plan.test_the_stop_rules` holds its keys equal to the tags.
GRAMMAR_WORD_TAGS = {
    "DT": ("determiners",), "PDT": ("determiners",), "WDT": ("determiners",),
    "PRP": ("pronouns",), "PRP$": ("pronouns",), "WP": ("pronouns",),
    "WP$": ("pronouns",), "EX": ("the placeholder there",),
    "IN": ("prepositions", "conjunctions"), "CC": ("conjunctions",),
    "TO": ("the word to",), "MD": ("modal verbs",),
    "WRB": ("question words",), "RP": ("particles",),
    "POS": ("the possessive 's written as its own word",),
    "UH": ("interjections",),
}
GRAMMAR_WORDS = ("grammar words (" + ", ".join(dict.fromkeys(
    name for names in GRAMMAR_WORD_TAGS.values() for name in names)) + ")")


def _pct(v):
    return f"{100 * v:.1f}%"


def _limit_word_unit(words):
    """-> what one `words` copy in `STOP_RULES` counts as a word, in the
    brief's words."""
    letters = "letters" if words["accented"] else "the letters a to z"
    marks = [("a straight apostrophe", words["straight_apostrophe"]),
             ("a curly apostrophe", words["curly_apostrophe"]),
             ("a hyphen", words["hyphen"])]
    if words["straight_apostrophe"] == words["curly_apostrophe"]:
        marks = [("an apostrophe", words["straight_apostrophe"]), marks[2]]
    kept = [m for m, k in marks if k]
    split = [m for m, k in marks if not k]
    parts = []
    if kept:
        parts.append(f"{' or '.join(kept)} stays inside it")
    if split:
        parts.append(f"{' or '.join(split)} splits it")
    return f"a word is a run of {letters}; " + ", and ".join(parts)


def _limit_length_reach(plan):
    live = [p for p in _FL.PROFILES if not p.superseded_by]
    lo = min(p.band()[0] for p in live)
    hi = max(p.band()[1] for p in live)
    return (f"fewer than {lo} or more than {hi} words in the whole song "
            f"leave the draft ungraded")


def _limit_stacked(plan):
    a = STACKED_DRAFT_ADOPTED
    n = plan["total_lines"]
    return (f"{_stacked_floor(n)} or more of the {n} lines are word lists: "
            f"{a['MIN_TOKENS']} or more words, no finite verb (a verb with a "
            f"tense, a modal, or a command form), at most "
            f"{_pct(a['FUNC_SHARE_MAX'])} grammar words, "
            f"and at least {a['COMMAS_PER_TOKEN_MIN']} commas per word")


def _limit_syllables(plan):
    caps = []
    for sec in plan["sections"]:
        slots = [s for s in plan["line_slots"] if s["section"] == sec["name"]]
        if slots:
            caps.append(int(line_syllable_ceiling(
                slots[0]["duration"] * plan["subdivision"])))
    return (f"a line has more syllables than the \"up to\" number under its "
            f"section ({_span(caps, str)} here)")


def _limit_group_rule(plan):
    # NOTHING MORE IS SAID ABOUT A REPEATED WORD: the grader charges one
    # only when the pair already fails its group's rule (`Reviser.inspect`
    # skips every verdict with no `why`), and many drawn rules ask for it.
    return "two lines of a group do not meet that group's rule above"


def _limit_returns(plan):
    return ("a line that must come back is not its first time word for "
            "word (case, punctuation and spacing aside)")


#: How `grid.hook_findings` finds one line's words inside another: as one
#: unbroken run, in the same order (`hook_occurrences` and the title test
#: both compare contiguous slices of `grid.tokens`).
WORD_RUN = "as one unbroken run, in the same order,"


def _limit_title_in_hook(plan):
    # ~~"; a title of more words than that line leaves this check unjudged,
    # so the draft cannot pass"~~ (2026-11-23): TITLE_LONGER_THAN_HOOK says
    # that in its own row, with what clears it.
    return (f"the title's words are not found {WORD_RUN} inside line "
            f"{plan['hook_slot']}")


#: What ends an unjudged row's stop: the reading the grader takes
#: (`pronunciations`, the field `revise` names in each such refusal).
UNJUDGED_UNTIL = ("until each such word is changed or a reading of it is "
                  "declared in `pronunciations` on lyric_grade")

#: What the meter rows mean by a word the grader cannot read: one
#: `fit.read_line` refuses as a numeral (a run with a digit), or as out of
#: its lexicon, which it reads part by part across a hyphen
#: (`Lexicon.word_pieces`), through the dictionary and the `fallback` the
#: grade sets (`English.parses`). Under a supplement version
#: (`SupplementedLexicon.word_pieces`) a hyphenated word the dictionary
#: lists whole is one word.
UNREAD_WORD = ("a word the grader cannot read (one written with a digit, or "
               "one with a part between hyphens, or with no hyphen the whole "
               "word, that neither the dictionary nor `fallback` on "
               "lyric_grade, where set, reads; under a `lexicon_supplement` "
               "version on lyric_grade, a hyphenated word the dictionary "
               "lists whole is read whole)")

#: The meter rows' other way out: a word with no digit that `fallback`
#: reads is read (`Lexicon(fallback=...)`); a numeral reads only through a
#: declared reading.
FALLBACK_UNTIL = ("or, for a word written with no digit, until `fallback` on "
                  "lyric_grade reads it")

#: What `voices` on lyric_grade changes: the grader then reads the words in
#: parentheses (`Lexicon(strip_parens=not voices)`), and by default it
#: strips them before it reads a line.
UNLESS_VOICES = "unless `voices` is set on lyric_grade"

#: The other line `fit.fit_line` reads nothing of: once the grader strips
#: the words in parentheses, no word is left (a line wholly in parentheses,
#: or punctuation only).
NO_SUNG_WORD = "a line with no word outside parentheses"


def _limit_unjudged_pair(plan):
    return ("a word a group's rule compares has no dictionary reading, has "
            "readings that disagree on what the rule compares, or has none "
            "with the place the rule reads; that pair is left unjudged, and "
            f"the draft cannot pass {UNJUDGED_UNTIL}")


def _limit_nothing_read(plan):
    return (f"no word of a line is read: every word of it is {UNREAD_WORD}, "
            f"or it is {NO_SUNG_WORD}; that line's syllable count is left "
            f"unjudged, and the draft cannot pass "
            f"{UNJUDGED_UNTIL}, {FALLBACK_UNTIL}, or, on {NO_SUNG_WORD}, "
            f"until a word is "
            f"written outside them or, where its words are in parentheses, "
            f"`voices` is set on lyric_grade")


def _limit_unjudged_line(plan):
    return (f"a line holds {UNREAD_WORD} beside a word it reads; that "
            f"line's syllable count is left unjudged, and the draft cannot "
            f"pass {UNJUDGED_UNTIL}, {FALLBACK_UNTIL}")


def _limit_same_spelled_ending(plan):
    # The same word and a homophone are never caught (owner's ruling,
    # 2026-11-20: a word may rhyme with itself).
    # REWORDED 2026-11-27 (bug hunt 2026-11-21, finding 17): ~~"from the
    # stressed vowel on"~~. The ban reads each word from its last stressed
    # vowel, main stress or lighter (`Reviser._spelled_rime`), and the old
    # words read as the main stress alone, so a pair that shares a lighter
    # last syllable looked allowed and was then rejected.
    # REWORDED AGAIN before that wording reached main (the owner's decisions
    # of the same evening): ~~"(the same word, or two words that sound
    # exactly alike, is never caught)"~~. That named whole words that sound
    # alike and nothing else, while the ban also leaves alone every pair
    # that sounds the same from the start of the stressed syllable (one word
    # inside another, or two longer words: 41,358 pairs among the common
    # words, which the owner decided stay allowed) and, by his decision,
    # every pair with a word said letter by letter. A writer told those were
    # stopped lost rhymes the grader accepts.
    # (2026-11-28, still before main: ~~"that vowel's syllable"~~. The
    # sentence may hold no quote mark, apostrophe included: the writer's
    # block is checked to name no word, by its marks.)
    return ("two different paired words whose endings sound alike are also "
            "spelled the same from the last stressed vowel on, main stress "
            "or lighter (never caught: the same word, two words that sound "
            "the same from the start of the syllable that vowel is in, or "
            "a pair with a word said letter by letter)")


def _limit_common_partner(plan):
    return (f"two paired words whose endings sound alike, where one is "
            f"among the {WRITING_BAN_PARTNERS} or fewer differently spelled "
            f"partners most often paired with the other in songs")


#: What the song-function rows mean by a word with no sound to compare: the
#: function layer reads a line's last word through `grid.rime_cmudict`,
#: which looks a word up whole, then part by part across a hyphen, through
#: the dictionary and the `fallback` the grade sets; a numeral has no
#: reading, and a dictionary word read with no vowel ("hmm") has no sound
#: from a stressed vowel on. The brief never says "rhyme" outside a type's
#: own name (`test_plan`), so the sentence names the sound itself.
NO_END_SOUND = ("a word whose sound, from its last stressed vowel on, the "
                "grader cannot read (one written with a digit, one that "
                "neither the dictionary nor `fallback` on lyric_grade, where "
                "set, reads, or one read with no vowel)")

#: The song-function rows' other way out. `fallback` reads only a word the
#: dictionary does not have, so it cannot give a vowel to a dictionary word
#: read with none.
FALLBACK_UNLISTED_UNTIL = ("or, for a word the dictionary does not have and "
                           "that is written with no digit, until `fallback` "
                           "on lyric_grade reads it")

#: The pointers the grader reads at the end of a planned song's line: the
#: English row of `lyric_harness.CHORUS_STUB_FORMS` (a planned song is read
#: as English, `Reviser._relation_phonology`). A copy this module may not
#: import; `test_plan.test_the_stop_rules` holds it equal to that row.
POINTER_SPELLINGS = ("&c.", "etc.")
POINTERS = " or ".join(f"'{p}'" for p in POINTER_SPELLINGS)

#: Where a pointer stands to be one (`lyric_harness._STUB_EDITORIAL_TAIL`
#: and the row's own pattern): last in the line, any case, its last full
#: stop optional, and after it only closing punctuation or a bracketed
#: note of up to 60 characters.
POINTER_PLACE = ("at the end of the line (in capitals or not, with or "
                 "without its last full stop, and with nothing after it but "
                 "closing punctuation or a short note in brackets)")

#: What ends a pointer row's stop.
WRITTEN_OUT_UNTIL = "until those lines are written out in full"


def _first_if_more(plan, sec):
    """True when `sec`'s function has more sections than one in the plan, so
    naming it "the first" says which."""
    return sum(1 for s in plan["sections"]
               if s["function"] == sec["function"]) > 1


def _reprise_pairs_named(plan):
    """-> "the outro at line 16 and the first chorus, at line 11; ..." for
    each reprise comparison, the later side first."""
    return "; ".join(
        f"{_section_named(plan, later)} and "
        f"{_section_named(plan, earlier, _first_if_more(plan, earlier))}"
        for earlier, later in _compared_sections(plan)["reprises"])


def _returned_named(plan):
    """-> "the chorus (line 11 and line 15)", each function the grader
    compares with its first time, in song order, joined by "or"."""
    fns = list(dict.fromkeys(a["function"]
                             for a, _b in _compared_sections(plan)["returns"]))
    return " or ".join(_function_named(plan, fn) for fn in fns)


def _limit_end_word_unreadable(plan):
    c = _compared_sections(plan)
    pairs = (_returns_named(plan, c["returns"])
             + [f"{_section_named(plan, b)} with "
                f"{_section_named(plan, a, _first_if_more(plan, a))}"
                for a, b in c["reprises"]])
    return (f"the last word of a line of a section the grader compares with "
            f"another ({'; '.join(pairs)}) is {NO_END_SOUND}; whether those "
            f"sounds match across that comparison is left unjudged, and "
            f"the draft cannot pass {UNJUDGED_UNTIL}, "
            f"{FALLBACK_UNLISTED_UNTIL}")


def _limit_channel_not_measured(plan):
    pairs = _compared_sections(plan)["contrasts"]
    named = "; ".join(f"{_function_named(plan, a)} and "
                      f"{_function_named(plan, b)}" for a, b in pairs)
    # The bridge and the verse are put to the default call, whose refusal
    # stands whatever else differs; every other pair is answered by any
    # measured channel that separates the two (`song_function_report`).
    bv = ("bridge", "verse") in pairs
    rest = any(p != ("bridge", "verse") for p in pairs)
    when = ("for the bridge and the verse whatever else differs, and for "
            "the others only where nothing else the grader measures tells "
            "them apart" if bv and rest else
            "whatever else differs" if bv else
            "only where nothing else the grader measures tells them apart")
    return (f"the last word of a line in one of two sections the grader "
            f"expects to differ ({named}) is {NO_END_SOUND}, and the last "
            f"words it does read in the two share no such sound; whether "
            f"the two differ is left unjudged ({when}), and the draft cannot "
            f"pass {UNJUDGED_UNTIL}, {FALLBACK_UNLISTED_UNTIL}")


def _limit_stub_return(plan):
    return (f"a line of {_returned_named(plan)}, which the grader compares "
            f"each time it is sung with its first time, has {POINTERS} "
            f"{POINTER_PLACE}, a pointer to lines written elsewhere, and the "
            f"words before the pointer, if any, are not how a copy of that "
            f"section written out in full begins; the grader cannot tell "
            f"which lines it points to, so that comparison is left "
            f"unjudged, and the draft cannot pass {WRITTEN_OUT_UNTIL}")


def _limit_return_slots_unresolved(plan):
    return (f"a line of {_returned_named(plan)}, which the grader compares "
            f"each time it is sung with its first time, has {POINTERS} "
            f"{POINTER_PLACE}, a pointer to lines written elsewhere; the "
            f"grader does not place the lines a pointer stands for on the "
            f"beat, so whether that section lands in the same place each "
            f"time it is sung is left unjudged, and the draft cannot pass "
            f"{WRITTEN_OUT_UNTIL}")


def _limit_reprise_stub(plan):
    return (f"a line of a section the grader compares to see whether the "
            f"later brings the earlier back ({_reprise_pairs_named(plan)}) "
            f"has {POINTERS} {POINTER_PLACE}, a pointer to lines written "
            f"elsewhere, and the words before the pointer, if any, are not "
            f"how a copy of the earlier section written out in full begins; "
            f"that comparison is left unjudged, and the draft cannot pass "
            f"{WRITTEN_OUT_UNTIL}")


def _limit_reprise_no_words(plan):
    return (f"every line of one of two sections the grader compares to see "
            f"whether the later brings the earlier back "
            f"({_reprise_pairs_named(plan)}) is punctuation only, with no "
            f"word; that comparison is left unjudged, and the draft cannot "
            f"pass until a line of each has a word")


def _limit_title_longer_than_hook(plan):
    n = plan["hook_slot"]
    return (f"the title has more words than line {n} (here a word in "
            f"parentheses counts, and two words joined by a hyphen count "
            f"once); the title check on that line is left unjudged, and the "
            f"draft cannot pass until line {n} has at least as many words as "
            f"the title")


_STOP_LIMITS = {
    "catalog_form": lambda plan: (
        f"the draft fails a measured requirement of catalog form {catalog_contract(plan)['id']!r}, "
        f"variant {catalog_contract(plan)['variant']}"),
    "length_reach": _limit_length_reach,
    "stacked": _limit_stacked,
    "syllables": _limit_syllables,
    "group_rule": _limit_group_rule,
    "returns": _limit_returns,
    "title_in_hook": _limit_title_in_hook,
    "unjudged_pair": _limit_unjudged_pair,
    "nothing_read": _limit_nothing_read,
    "unjudged_line": _limit_unjudged_line,
    "same_spelled_ending": _limit_same_spelled_ending,
    "common_partner": _limit_common_partner,
    "end_word_unreadable": _limit_end_word_unreadable,
    "channel_not_measured": _limit_channel_not_measured,
    "stub_return": _limit_stub_return,
    "return_slots_unresolved": _limit_return_slots_unresolved,
    "reprise_stub": _limit_reprise_stub,
    "reprise_no_words": _limit_reprise_no_words,
    "title_longer_than_hook": _limit_title_longer_than_hook,
}



def stop_rules_for(plan):
    """-> [(code, kind, text)] for every `STOP_RULES` row that can stop THIS
    plan's song, in table order. A length-limit row whose limit can flag at
    no word count in the planner's band is left out: there it stops
    nothing."""
    rows = []
    for code, row in STOP_RULES.items():
        if not _STOP_APPLIES[row["applies"]](plan):
            continue
        text = _STOP_LIMITS[row["limit"]](plan)
        if text is None:
            continue
        rows.append((code, _stop_kind(code), text))
    return rows


#: The block's first line, which `test_plan` finds the block by.
#: `ungraded` is the length gate: the checks that read the song's length
#: do not run, every other layer's findings stand, and the draft cannot
#: pass (`lyric_harness.py`, "The rhyme, meter and structure layers above
#: DID report").
STOP_BLOCK_HEAD = ("What stops this song (flag: the grade stands and the "
                   "song is held back; ungraded: the checks that read the "
                   "song's length do not run, the other findings stand, and "
                   "the draft cannot pass; unjudged: a required check is not "
                   "judged, and the draft cannot pass until it is):")




def _stop_block(plan):
    """-> the brief's last block: one row per rule that can stop this
    plan's song, CODE first, then what stops it and its limit."""
    rows = stop_rules_for(plan)
    if not rows:
        return []
    out = [STOP_BLOCK_HEAD]
    # WHAT A WORD IS, PER ROW: each row that counts words is told its own
    # grader's unit, and one sentence names the rows it holds for.
    units = {}
    for code, _k, _t in rows:
        words = STOP_RULES[code].get("words")
        if words:
            units.setdefault(_limit_word_unit(words), []).append(code)
    for unit, codes in units.items():
        named = (codes[0] if len(codes) == 1 else
                 ", ".join(codes[:-1]) + " and " + codes[-1])
        out.append(f"  In {named}, {unit}.")
    for code, kind, text in rows:
        out.append(f"  {code} ({kind}): {text}.")
    return out


def division_text(marks):
    """-> "song 1 / cycle 2 / section 1 · verse": a section's score-division
    labels as the brief prints them, from `brief_sections`' marks."""
    return " / ".join(f"{unit} {number}" + (f" · {role}" if role else "")
                      for unit, number, role in marks)


#: Small counts said in words in the brief's pattern rows.
_COUNT_WORDS = ("zero one two three four five six seven eight nine ten "
                "eleven twelve").split()


def score_division_rows(divisions):
    """-> the score-division row each section prints, in song order, None
    where it prints none, from each section's `brief_sections` marks.

    A PATTERN SAID ONCE (2026-11-30, the owner's answer of 29 Nov, "so every
    setting fits"; Refs #913). Where, from some section on, each section's
    divisions are those of the section a fixed number before it with one
    division's number one higher (a shanty's verse and chorus, cycle after
    cycle), the first of those sections prints one row that says so and how
    many sections it covers: "Score divisions of this section and the next
    97 sections: each the same as the section two before it, but with the
    cycle number one higher". The sections it rests on print their own rows
    first, and a section where the pattern stops prints its own row again,
    so a reader can list every section's divisions from the rows exactly. A
    run must cover three sections or more to be said this way."""
    def step(marks, level):
        unit, number, role = marks[level]
        return marks[:level] + [(unit, str(int(number) + 1), role)] + marks[level + 1:]

    def steps_from(marks, level, unit):
        return (marks is not None and level < len(marks)
                and marks[level][0] == unit and marks[level][1].isdigit()
                and [m[0] for m in marks].count(unit) == 1)

    full = lambda marks: "  Score divisions: " + division_text(marks)
    n, rows, i = len(divisions), [None] * len(divisions), 0
    while i < n:
        if divisions[i] is None:
            i += 1
            continue
        rows[i] = full(divisions[i])
        best = None
        for back in range(1, len(_COUNT_WORDS)):
            if i + back >= n or any(d is None for d in divisions[i:i + back]):
                break
            for level, (unit, _number, _role) in enumerate(divisions[i]):
                run = 0
                while (i + back + run < n
                       and steps_from(divisions[i + run], level, unit)
                       and divisions[i + back + run]
                       == step(divisions[i + run], level)):
                    run += 1
                if run >= 3 and (best is None or run > best[2]):
                    best = (back, level, run)
            if best:
                break
        if best is not None:
            back, level, run = best
            before = ("the section before it" if back == 1 else
                      f"the section {_COUNT_WORDS[back]} before it")
            pattern = (f"  Score divisions of this section and the next "
                       f"{run - 1} sections: each the same as {before}, "
                       f"but with the {divisions[i][level][0]} number one "
                       f"higher")
            # SHORTER ONLY (2026-11-30, the owner's ruling on #913): the
            # pattern stands where it takes fewer characters than the rows
            # of the sections it covers.
            if len(pattern) + 1 >= sum(len(full(divisions[k])) + 1 for k in
                                       range(i + back, i + back + run)):
                best = None
        if best is None:
            i += 1
            continue
        for k in range(i + 1, i + back):
            rows[k] = full(divisions[k])
        rows[i + back] = pattern
        i += back + run
    return rows


def _voice_multiples(sec):
    """-> [(performer, multiple)], one per scored voice of `sec` in order,
    when EVERY voice sings the section's whole-section score note for note
    (same lengths, same rests, same ticks per beat) at one multiple of each
    pitch, exactly as printed; else None. `melody.assign_section_melodies`
    scores voice i at (1 + i/4) times each pitch, a multiple a float holds
    exactly, so the product prints the same digits the brief printed."""
    parts, melody = sec.get("section_parts"), sec.get("section_melody")
    if not parts or not melody:
        return None
    whole, out = melody["notes"], []
    for part in parts:
        notes = part["melody"]["notes"]
        sung = [(n["pitch_hz"], w["pitch_hz"]) for n, w in zip(notes, whole)
                if w["pitch_hz"] is not None and n["pitch_hz"] is not None]
        if (part.get("kind") != "voice" or not sung or not sung[0][1]
                or part["melody"]["subdivision"] != melody["subdivision"]
                or len(notes) != len(whole)):
            return None
        m = sung[0][0] / sung[0][1]
        if not all(n["ticks"] == w["ticks"]
                   and (n["pitch_hz"] is None) == (w["pitch_hz"] is None)
                   and (w["pitch_hz"] is None or n["pitch_hz"] == w["pitch_hz"] * m)
                   for n, w in zip(notes, whole)):
            return None
        out.append((part["performer"], m))
    return out


def multiple_text(m):
    """-> "1", "1.25": a voice's multiple as the brief prints it; `float`
    of the text is the multiple itself, so a reader's product is exact."""
    return str(int(m)) if float(m).is_integer() else repr(float(m))


def _and(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def brief_sections(plan):
    """-> one record per section of `plan`, in song order: every row the
    writer brief can print for that section before any row is said once.

    - "label": the name its bracket prints (`section_label`);
    - "header": its bracket (`section_header`), the builder the rendered
      song uses too;
    - "division": its score divisions as (unit, number, role or None)
      marks, or None;
    - "vocal": its assigned vocal parts row, or None;
    - "pre": the rows between its vocal parts and its bracket (each line's
      turn);
    - "body", "rows", "ceiling": the rows under its bracket (its own
      scores and notes, its beat rows, its syllable ceiling);
    - "catalog": its catalog section row (the last of "body"), or None;
    - "voices": [(performer, multiple)] when every scored voice sings the
      whole-section score at one multiple of each pitch (`_voice_multiples`),
      else None;
    - "turns": each line's role as (its place in the section, counted from
      the section's first line, role), for the lines "pre" names.

    ONE builder for those rows (2026-11-30, Refs #913), so the brief and
    the tests that hold its said-once rows exact read the same rows."""
    records = []
    for sec in plan["sections"]:
        slots = [s for s in plan["line_slots"]
                 if s["section"] == sec["name"]]
        division = ([(mark["unit"], mark["address"].rsplit("[", 1)[1][:-1],
                      mark.get("role")) for mark in sec["divisionPath"]]
                    if "divisionPath" in sec else None)
        pre, turns = [], []
        vocal = ("  Assigned vocal parts: " + ", ".join(sec["performers"])
                 if "performers" in sec else None)
        for place, slot in enumerate(slots, 1):
            if "divisionPath" in slot:
                turn = slot["divisionPath"][-1]["role"]
                pre.append(f"  L{slot['line']} · {turn}")
                turns.append((place, turn))
        body = []
        if "accompaniment" in sec:
            figure = sec["accompaniment"]["figures"][0]
            body.append("    Repeat the guitar figure twice from the opening (four ticks per beat): " +
                        ", ".join(f"{e['pitch_hz']} Hz for {e['ticks']} ticks" for e in figure) + ".")
            speech = slots[-1]["speech_event"]
            body.append(f"    Speak the closing line at section tick {speech['start']} for {speech['ticks']} ticks.")
        if "closing_chord" in sec:
            body.append("    Hold the closing chord to the end of the final line (four ticks per beat).")
            for note in sec["closing_chord"]:
                body.append(f"    {note['performer']}: {note['pitch_hz']} Hz at section tick "
                            f"{note['start']} for {note['ticks']} ticks.")
        if "voice_score" in sec:
            body.append("    Literal imitative score, four ticks per beat; each part enters while the preceding part sounds.")
            for track in sec["voice_score"]["tracks"]:
                events = ", ".join(f"{hz} Hz/{ticks} ticks" for hz, ticks in track["phrases"][0])
                body.append(f"    {track['performer']}: enter at tick {track['start']}; play {events}, "
                            f"{len(track['phrases'])} time(s).")
        if "section_melody" in sec:
            phrase = sec["section_melody"]
            events = ", ".join(f"{note['pitch_hz']} Hz/{note['ticks']}" if note["pitch_hz"] is not None
                               else f"rest/{note['ticks']}" for note in phrase["notes"])
            body.append(f"    Whole-section score for {sec.get('source_role', sec['function'])} at {phrase['subdivision']} ticks per beat: {events}.")
        for part in sec.get("section_parts", ()):
            phrase = part["melody"]
            values = [f"{n['pitch_hz']} Hz/{n['ticks']}" if n['pitch_hz'] is not None else f"rest/{n['ticks']}"
                      for n in phrase['notes']]
            body.append(f"    Scored {part['kind']} {part['performer']} at {phrase['subdivision']} ticks per beat: "
                        + ", ".join(values) + ".")
        if "source_role" in sec:
            body.append(f"    Catalog section: {sec['source_role']}. Native writing function: {sec['function']}.")
        rows, ceiling = [], []
        if slots:
            # THE TWO NUMBERS THE DENSITY AND PROMINENCE NOTES COUNT
            # AGAINST, read FIRST (2026-10-18): four songs written to the
            # ceiling alone ("up to 15", "up to 122 syllables") drew
            # CROWDED, SPARSE or PROMINENCE_EXCEEDS_HEADS on nearly every
            # line, because the ceiling is slots and those notes read pulses
            # and group heads (`quality/fit.py`). The grid leads and the
            # ceiling follows, so the writer meets the beat before the room
            # (Jony's review of #587). Computed as fit's Placement computes
            # them, and held equal to it by test_plan.
            # THE NUMBER SLOTS_EXCEEDED GRADES AGAINST, where the writer reads
            # (`MISSING.md` M-192): the METER row says 8, the line holds 5 after
            # a late start, and the flag is hard. ~~"a line after the
            # pickup"~~ REPLACED 2026-11-21 (bug hunt F4): the count is every
            # syllable of the line, and it was printed under sections with no
            # late start too. Printed UNDER the bracket, never
            # inside it — the bracket is the measurement carrier every gate
            # reads byte for byte (M-97, check_render_form) — or under the
            # earlier bracket a section with the same rows names.
            def _room(slot):
                return int(line_syllable_ceiling(
                    slot["duration"] * plan["subdivision"]))
            # ~~the first line's rows stood for the section~~ (bug hunt F24):
            # a line that comes back word for word keeps its first line's
            # start and length, so a section may start its lines on
            # different beats. Each start then gets its own head row, beats
            # and room, in the order the section first reaches it.
            timings = list(dict.fromkeys((s["beat"], s["duration"])
                                         for s in slots))
            if len(timings) == 1:
                rows = _pulse_rows(sec, slots[0])
                ceiling = [f"      up to {_room(slots[0])} syllables in the "
                           f"whole line"]
            else:
                for beat, dur in timings:
                    these = [s for s in slots
                             if (s["beat"], s["duration"]) == (beat, dur)]
                    rows += (["      " + timing_head(
                                 [s["line"] for s in these], beat)]
                             + _pulse_rows(sec, these[0])
                             + [f"      up to {_room(these[0])} syllables "
                                f"in the whole line"])
        catalog = (f"    Catalog section: {sec['source_role']}. Native writing "
                   f"function: {sec['function']}." if "source_role" in sec else None)
        records.append({"label": section_label(sec),
                        "header": section_header(sec, slots),
                        "division": division, "vocal": vocal, "pre": pre,
                        "body": body, "rows": rows, "ceiling": ceiling,
                        "catalog": catalog, "voices": _voice_multiples(sec),
                        "turns": tuple(turns)})
    return records


def _named_like_first(out, bracket_at, score_at, here, label, first_header,
                      first_label):
    """Rewrite, in `out`, a later section's bracket and score label to name
    its kind's first section's, where each is that section's and naming it
    takes fewer characters; `out[bracket_at]` is the section's bracket row
    and `out[score_at]` its whole-section score row (None when it prints
    none).

    THE BRACKET AND THE SCORE LABEL NAMED (2026-11-30, the owner's ruling on
    #913, "in a later section, the bracket is named when it equals its
    kind's first section's bracket, and the score label is named when it
    equals that section's label, each on its own test; the section always
    keeps its own row naming kind and number, and its own notes"):
    "2nd SOLO, bracket as the 1st SOLO's" stands for the bracket, "Whole-
    section score, label as the 1st SOLO's: <notes>" for the score row, and
    where the score row is the first row under the bracket the two are one
    row, "2nd SOLO, bracket and score label as the 1st SOLO's: <notes>".
    Of the ways that apply, the one that takes fewest characters is used,
    and the rows as they are where none is shorter. The rendered song keeps
    every bracket (`render_song`)."""
    cost = lambda rows: sum(len(r) + 1 for r in rows)
    bracket = out[bracket_at]
    score = out[score_at] if score_at is not None else None
    head, _, notes = (score or "").partition(": ")
    same_bracket = bracket == "  " + first_header
    same_label = score is not None and first_label is not None and head == first_label
    b_row = f"  {here}, bracket as the 1st {label}'s"
    l_row = f"    Whole-section score, label as the 1st {label}'s: {notes}"
    m_row = f"  {here}, bracket and score label as the 1st {label}'s: {notes}"
    kept = [score] if score is not None else []
    choices = [(cost([bracket] + kept), "as they are")]
    if same_bracket:
        choices.append((cost([b_row] + kept), "bracket"))
    if same_label:
        choices.append((cost([bracket, l_row]), "label"))
        if same_bracket:
            choices.append((cost([b_row, l_row]), "both"))
            if score_at == bracket_at + 1:
                choices.append((cost([m_row]), "one row"))
    pick = min(choices, key=lambda c: c[0])[1]
    if pick in ("bracket", "both"):
        out[bracket_at] = b_row
    if pick in ("label", "both"):
        out[score_at] = l_row
    if pick == "one row":
        out[bracket_at] = m_row
        del out[score_at]


def writer_brief(plan):
    """The plan as a blind writer's seed — shape and rhyme plan, nothing
    about the harness (the coverage experiment's bias rule, kept)."""
    m = plan["sections"][0]["meter"]
    out = [f"Write a song: {plan['total_lines']} lines, "
           f"{len(plan['sections'])} sections, in this order:"]
    catalog = catalog_contract(plan)
    if catalog is not None:
        out.append(f"Catalog {catalog['scope']}: {catalog['id']} (variant {catalog['variant']}).")
        if catalog["id"] in ("abac-32-bar", "verse-refrain-with-introductory-verse"):
            widths = [str(s["bars"]) for s in catalog["sections"] if "melodyGroup" in s and "bars" in s]
            out.append("Selected writing arrangement fixes these part lengths in bars: " + ", ".join(widths)
                       + ". The catalog reading compares the total span and allows other subdivisions.")
        if any(part.get("divisionPath") and part["divisionPath"][-1]["unit"] == "metrical-stanza"
               for part in catalog["sections"]):
            out.append("  In each body stanza, match the syllable count and stress pattern of each corresponding line.")
        if catalog["id"] == "pindaric-ode":
            out.append("  English line-aligned setting: in each triad, match the stress and syllable "
                       "patterns of corresponding strophe and antistrophe lines. Give the epode "
                       "a contrasting syllable count on at least one corresponding line.")
        if catalog.get("printedParagraphs"):
            out.append("  Write one unbroken paragraph per slot. End each with sentence punctuation and leave a blank line between paragraphs.")
        if catalog.get("printedSteps"):
            out.append("  Print each logical line as a staircase of sung rows. "
                       "Indent each successive row further than the previous row within that line. "
                       "Rows per logical line, in order: " + ", ".join(map(str, catalog["printedSteps"])) + ".")
        if catalog.get("phraseLines"):
            out.append("  In this arrangement, print each measured phrase on a separate sung line.")
        for i, part in enumerate(catalog["sections"], 1):
            claim = part.get("textualFunction")
            if claim:
                target = f" The corresponding riddle is in section {claim['answersSection']}." if "answersSection" in claim else ""
                out.append(f"  Section {i} · {claim['role']}: {claim['criterion']}{target}")
        if any("textualFunction" in part for part in catalog["sections"]):
            out.append("  These functions need an attributed reading of the submitted draft. "
                       "The first grade supplies the passage identifiers for catalog_function_readings.")
        groups = catalog["rhymeGroups"]
        # ~~"Rhyme the line endings within each class"~~, ~~"all line
        # endings rhyme with each other"~~ (2026-12-08): each group's kind is
        # its own, drawn or declared, and stated once, in its rule below, so
        # these say what the groups are and not what kind binds them, as the
        # sentence for several groups already did.
        if catalog.get("openRhymeLines"):
            out.append("  Match the ending sound within each group of lines: " +
                       "; ".join(", ".join(map(str, group)) for group in groups) + ".")
            out.append("  Unconstrained line endings: " +
                       ", ".join(map(str, catalog["openRhymeLines"])) + ".")
        elif len(groups) == 1:
            out.append(f"  Lines {groups[0][0]}–{groups[0][-1]}: match the ending sound across all of these lines.")
        elif groups:
            out.append("  Match the ending sound within each group of lines and keep it distinct across groups: "
                       + "; ".join(", ".join(map(str, group)) for group in groups) + ".")
        if catalog.get("lineProfile") == "alliterative-long-line":
            out.append("  Mark the pause in each line with / or |. Use two stresses per half. "
                       "The first stressed onset after the pause alliterates with at least one "
                       "before it. The final stress takes a different onset.")
        if catalog.get("lineProfile") == "caesural-rhyme":
            out.append("  In each line mark the mid-line pause with / or |. "
                       "The word immediately before it must rhyme with a different word at the line ending.")
        if catalog.get("lineProfile") == "linked-couplet-echoes":
            out.append("  At each couplet boundary rewrite the previous line, retaining its words in order "
                       "and replacing one word within a line of at least three words. Close by repeating the "
                       "opening or changing one word. This measures printed echoes, not shifts of meaning.")
        if catalog.get("lineProfile") == "english-short-long-five":
            out.append("  Use the English short–long–short–long–long setting within 31 syllables total. "
                       "Each short line has fewer syllables than each long line. This measures an "
                       "English arrangement, with no fixed per-line count or Japanese mora reading.")
        if catalog.get("lineProfile") == "single-phrase-lines":
            out.append("  Write each line as one compact English noun phrase beginning with a determiner, "
                       "with up to two adjectives before its noun. This setting measures linguistic phrasing.")
        if catalog.get("lineProfile") in ("pivot-synonym", "pivot-antonym"):
            ending = catalog["lineProfile"].split("-")[1]
            out.append("  The endpoints must be nouns in the selected " + ending + " relation. Use adjectives "
                       "on lines 2/6 and -ing verbs on 3/5. Place four related nouns on line 4: "
                       "two sharing a noun sense with the opening, then two sharing a noun sense with the closing.")
        if catalog.get("lineProfile") == "didactic-word-roles":
            out.append("  Write a noun, two adjectives, three -ing verbs, one four-word noun phrase, "
                       "and a distinct noun synonymous with the opening. Use a determiner, two adjectives, "
                       "and a noun for the measured phrase setting.")
        if "endingWords" in catalog:
            ending = catalog["endingWords"]
            out.append("  Use one distinct final word per group; repeat that word at each listed line ending: "
                       + "; ".join(", ".join(f"L{n}" for n in group) for group in ending["groups"]) + ".")
            if ending.get("gathered"):
                out.append("  Use every one of these ending words in the closing passage ("
                           + ", ".join(f"L{n}" for n in ending["gathered"]) + "), in any order.")
        for group in catalog["returnGroups"]:
            out.append(f"  Repeat L{group[0]} verbatim at " + ", ".join(f"L{n}" for n in group[1:]) + ".")
        for row in catalog.get("lineRequirements", ()):
            terms = []
            for field, unit in (("words", "word"), ("syllables", "syllable"), ("stresses", "stress")):
                if field in row:
                    terms.append(f"{row[field]} {unit if row[field] == 1 else field}")
            if "shorterThan" in row:
                terms.append(f"fewer sung syllables than L{row['shorterThan']}")
            if "stressEnding" in row:
                terms.append(f"end in lexical stress {row['stressEnding']} (weak ., stressed /)")
            if "wordLetters" in row:
                widths = ", ".join(str(n) if n is not None else "any" for n in row["wordLetters"])
                terms.append(f"letters in each sung word, in order: {widths}")
            if "stress" in row:
                terms.append(f"stress pattern {row['stress']} (weak ., stressed /)")
            out.append(f"  L{row['line']}: " + ", ".join(terms) + ".")
    # SAID ONCE (#902, John: "say repeated lines once"): a section whose
    # rows under its bracket are the same as an earlier section's names
    # that section in one row instead of printing them again, counted among
    # the brackets of its own name ("the 3rd VERSE above"). Where only the
    # beats and strong beats repeat, those rows alone are named. Songs of 68
    # to 115 sections printed the same rows once a section, and their plans
    # grew past what a client was seen to drop.
    # ~~the bracket itself stays as it is (M-97)~~ SUPERSEDED 2026-11-30 by
    # the owner's answer of 29 Nov ("Print each section's melody without the
    # repeats so every setting fits"; Refs #913) for a section whose bracket
    # AND every row under it are byte for byte an earlier section's of the
    # same name: that section is one row of its own, in its place, naming
    # its kind, its number and the section it is the same as ("2nd VERSE:
    # as in the 1st VERSE above"). A bracket that differs in one character
    # is printed whole, and so is the bracket of a section whose rows
    # differ. The rendered song keeps every bracket (`render_song`).
    # SAID ONCE PER KIND (2026-11-30, the owner's answer of 29 Nov; Refs
    # #913): ~~in a section printed under its own bracket, its assigned vocal
    # parts, its catalog section row and its syllable ceiling, where each
    # is the first section of its kind's, are one row naming that section
    # ("Assigned vocal parts, catalog section and syllable ceiling: as in the
    # 1st VERSE above"); a row that differs prints in full~~ REPLACED the same
    # day by the kind's rule below (the owner's ruling on #913). Scored voices
    # that sing the whole-section score at one multiple of each pitch are
    # said once for the song, in the first section that has them; a later
    # section with a whole-section score whose voices follow that rule
    # exactly (the same voices, in order, at the same multiples) prints no
    # row about them, one whose voices differ prints its own scored rows,
    # and one with none says so. Line roles are said once per kind: the
    # first section of a name whose roles a later one of that name repeats
    # place for place (counted from each section's first line) says that
    # every later one has them, a later one that repeats them prints no
    # role row, one that differs prints its own, and one with none says so.
    # SHORTER ONLY (2026-11-30, the owner's ruling on #913: "Each said-once
    # row is used only where it makes that brief shorter"). Every row below
    # that names other rows, and every rule that says once what later
    # sections would print, is used only where it takes fewer characters
    # than what the brief would print without it: a rule's own sentence and
    # each "none" row it needs count against it. Decided in this order, each
    # on what the ones before it left: a section in one row, rows under a
    # bracket that name an earlier section's, then the rules.
    sections = brief_sections(plan)
    n = len(sections)
    divisions = score_division_rows([s["division"] for s in sections])
    cost = lambda rows: sum(len(r) + 1 for r in rows)
    whole_of = lambda s: tuple(s["body"] + s["rows"] + s["ceiling"])
    label_seen, number = {}, []
    for s in sections:
        label_seen[s["label"]] = label_seen.get(s["label"], 0) + 1
        number.append(label_seen[s["label"]])
    named = lambda at: f"{_ordinal(number[at])} {sections[at]['label']}"
    first_at = {}
    for at, s in enumerate(sections):
        first_at.setdefault(s["label"], at)
    score_label = [next((r.partition(": ")[0] for r in s["body"]
                         if r.startswith("    Whole-section score for ")), None)
                   for s in sections]
    twin, said = [None] * n, {}
    for at, s in enumerate(sections):
        first = said.setdefault((s["header"], s["vocal"], whole_of(s)), at)
        row = f"  {named(at)}: as in the {named(first)} above"
        if first != at and len(row) + 1 < cost(
                ([s["vocal"]] if s["vocal"] else []) + ["  " + s["header"]]
                + list(whole_of(s))):
            twin[at] = row
    body_as, body_first = [None] * n, {}
    for at, s in enumerate(sections):
        if twin[at]:
            continue
        first = body_first.setdefault(whole_of(s), at)
        row = f"    as in the {named(first)} above"
        if whole_of(s) and first != at and len(row) + 1 < cost(whole_of(s)):
            body_as[at] = row
    printing = [at for at in range(n) if not twin[at] and not body_as[at]]

    def voices_rule(voices):
        return (f"    Scored voices {_and([p for p, _m in voices])}: "
                f"this section's whole-section score, note for note, "
                f"with each pitch multiplied by "
                + _and([f"{multiple_text(m)} for {p}" for p, m in voices])
                + ". Every later section with a whole-section score has "
                "these scored voices, each made the same way from that "
                "section's own whole-section score, unless the section "
                "prints scored rows of its own or says it has no scored "
                "voices.")
    no_voices = "    No scored voices in this section."
    voice_at = voice_rule = None
    for h in printing:
        if not sections[h]["voices"]:
            continue
        voices, saved = sections[h]["voices"], 0
        spent = len(voices_rule(voices)) + 1
        for at in printing[printing.index(h):]:
            body = sections[at]["body"]
            if sections[at]["voices"] == voices:
                saved += cost([r for r in body if r.startswith("    Scored voice ")])
            elif (not any(r.startswith("    Scored ") for r in body)
                  and any(r.startswith("    Whole-section score for ") for r in body)):
                spent += len(no_voices) + 1
        if spent < saved:
            voice_at, voice_rule = h, voices
            break

    # SAID ONCE PER KIND, AS A RULE (2026-11-30, the owner's ruling on #913,
    # "the two pointer rows said once per kind ... same shape as the line
    # roles"): ~~a later section names its kind's first for its vocal parts,
    # catalog section and syllable ceiling ("Assigned vocal parts, catalog
    # section and syllable ceiling: as in the 1st VERSE above") and for its
    # rows for each line ("each line: as in the 1st VERSE above")~~. The
    # first section of a kind says once that every later one has its
    # assigned vocal parts, catalog section and rows for each line (the
    # beat rows and the syllable ceiling under its bracket); a later one
    # that has them prints none of them, one that differs prints its own,
    # and one that has none says so. Each of the three is in the rule only
    # where the rule, with its "none" rows, takes fewer characters than
    # what the later sections would print without it.
    timing_first = {}
    for at in printing:
        timing_first.setdefault(tuple(sections[at]["rows"]), at)

    def lines_printed(at):
        s, first = sections[at], timing_first[tuple(sections[at]["rows"])]
        pointer = f"      each line: as in the {named(first)} above"
        rows = ([pointer] if s["rows"] and first != at
                and len(pointer) + 1 < cost(s["rows"]) else s["rows"])
        return rows + s["ceiling"]
    fields = (("vocal", "assigned vocal parts"), ("catalog", "catalog section"),
              ("lines", "rows for each line"))
    value = {"vocal": lambda s: s["vocal"], "catalog": lambda s: s["catalog"],
             "lines": lambda s: (tuple(s["rows"]), tuple(s["ceiling"])) if (s["rows"] or s["ceiling"]) else None}

    def kind_rule(label, chosen):
        names = _and([w for f, w in fields if f in chosen])
        return (f"    Every later {label} has this {label}'s {names}, unless "
                f"that {label} prints its own or says it has none.")

    def none_row(missing):
        names = _and([w for f, w in fields if f in missing])
        return f"    {names[0].upper() + names[1:]}: none"

    def kind_rows(at, chosen, first):
        """-> (rows the rule leaves section `at` printing for the three
        fields, the fields it says it has none of)."""
        s, rows, missing = sections[at], [], []
        for f, _w in fields:
            if f != "vocal" and at not in printing:
                continue
            own = value[f](s)
            if f in chosen and own == value[f](sections[first]):
                continue
            if own is None:
                if f in chosen:
                    missing.append(f)
                continue
            rows += ([own] if f != "lines" else lines_printed(at))
        return rows, missing
    kind_said = {}
    for label in dict.fromkeys(s["label"] for s in sections):
        first = next(at for at in range(n) if sections[at]["label"] == label)
        later = [at for at in range(first + 1, n)
                 if sections[at]["label"] == label and not twin[at]]
        held = [f for f, _w in fields if value[f](sections[first]) is not None]

        def spent(chosen):
            total = len(kind_rule(label, chosen)) + 1 if chosen else 0
            for at in later:
                rows, missing = kind_rows(at, chosen, first)
                total += cost(rows) + (len(none_row(missing)) + 1 if missing else 0)
            return total
        best = (spent(()), ())
        for size in range(1, len(held) + 1):
            for chosen in itertools.combinations(held, size):
                if spent(chosen) < best[0]:
                    best = (spent(chosen), chosen)
        if best[1]:
            kind_said[label] = (first, best[1])

    def roles_rule(label):
        return (f"  Every later {label} has these line roles too, line for "
                f"line: each line has the role of the line in the same place "
                f"here, unless that {label} prints its own role rows or says "
                f"it has none.")
    no_roles = "  Line roles: none"
    turn_rule = {}
    for at, (s, division) in enumerate(zip(sections, divisions)):
        if division:
            out.append(division)
        label = s["label"]
        body, rows, ceiling = s["body"], s["rows"], s["ceiling"]
        pre = s["pre"]
        if label in turn_rule:
            if s["turns"] == turn_rule[label]:
                pre = []
            elif not s["turns"]:
                pre = [no_roles]
        elif s["turns"]:
            later = [t for t in sections[at + 1:] if t["label"] == label]
            saved = cost([r for t in later if t["turns"] == s["turns"] for r in t["pre"]])
            spent = len(roles_rule(label)) + 1 + sum(
                len(no_roles) + 1 for t in later if not t["turns"])
            if spent < saved:
                turn_rule[label] = s["turns"]
                pre = pre + [roles_rule(label)]
        if twin[at]:
            out.extend(pre)
            out.append(twin[at])
            continue
        rule = kind_said.get(label)
        later = rule is not None and at != rule[0]
        covered = lambda f: (later and f in rule[1]
                             and value[f](s) == value[f](sections[rule[0]]))
        missing = kind_rows(at, rule[1], rule[0])[1] if later else []
        folded = body_as[at] is not None
        if s["vocal"] and not covered("vocal"):
            out.append(s["vocal"])
        out.extend(pre)
        bracket_at, score_at = len(out), None
        out.append("  " + s["header"])
        if folded:
            out.append(body_as[at])
        else:
            follows = voice_at is not None and at >= voice_at and s["voices"] == voice_rule
            scored = any(r.startswith("    Scored ") for r in body)
            stated = False
            for row in body:
                if covered("catalog") and row == s["catalog"]:
                    continue
                if follows and row.startswith("    Scored voice "):
                    if at == voice_at and not stated:
                        out.append(voices_rule(voice_rule))
                        stated = True
                    continue
                if row.startswith("    Whole-section score for "):
                    score_at = len(out)
                out.append(row)
                if (voice_at is not None and at > voice_at and not scored
                        and not stated
                        and row.startswith("    Whole-section score for ")):
                    out.append(no_voices)
                    stated = True
            if not covered("lines"):
                out.extend(lines_printed(at))
        if missing:
            out.append(none_row(missing))
        if rule is not None and at == rule[0]:
            out.append(kind_rule(label, rule[1]))
        first = first_at[label]
        if at != first:
            _named_like_first(out, bracket_at, score_at, named(at), label,
                              sections[first]["header"], score_label[first])
    # Report the request after the drawn song, without changing its roster,
    # sampling or stored declarations. Blank inputs remain in request only.
    from quality.function_disclosure import disclose_functions
    readings = disclose_functions([
        raw for raw in (plan.get("request", {}).get("functions") or [])
        if str(raw).strip()
    ])
    if readings:
        out.append("The request allowed these functions (as written → resolved name):")
        for row in readings:
            out.append(f"  {json.dumps(row['raw'], ensure_ascii=False)} → "
                       f"{json.dumps(row['canonical'], ensure_ascii=False)}")
        if plan.get("functions_unused"):
            out.append("Not drawn in this song: " +
                       ", ".join(plan["functions_unused"]) + ".")
        out.append("The sections above are the song; do not add or remove "
                   "sections based on this list.")
    out.append(f"Feel: {m['beats']}/{m['unit']} grouped "
               f"{'+'.join(str(g) for g in m['groups'])}.")
    if plan.get("melody"):
        from quality.melody import melody_brief
        out.extend(melody_brief(plan["melody"]))
    out.extend(group_rules(plan))
    # THE STORY LAYER IS A RECORD, NOT A GATE (#671 A1-A3): the planner and
    # the sweep consume the drawn line-up, but no grader judges a draft's
    # meaning against it, so the brief carries its triples as data, tagged
    # so, rather than a gloss telling each section what to mean.
    nar = plan.get("narrative") or {}
    if nar.get("mode") in ("drawn", "declared", "none"):
        out.append(STORY_RECORD_TAG + json.dumps(
            {k: nar[k] for k in ("mode", "atoms", "junctions") if k in nar}))
    # READ OFF THE RETURN PAIRS THEMSELVES: a reprise's pair is planned in
    # every form, so "the plan has returns" no longer says a chorus does.
    _fn_of = {sl["line"]: sl["function"] for sl in plan.get("line_slots", ())}
    _pairs = [(mem[0], b) for mem in (
        [int(x) for x in cls.split(",") if x.strip()]
        for cls in str(plan.get("returns") or "").split(";")) for b in mem[1:]]
    rets = {_fn_of.get(b) for a, b in _pairs
            if _fn_of.get(b) in VERBATIM_RETURNERS
            and _fn_of.get(a) == _fn_of.get(b)}
    for fn in sorted(rets):
        out.append(f"Every {fn} after the first repeats the first {fn} "
                   f"word for word, line for line.")
    for a, b in _pairs:
        if (catalog and catalog["sections"][-1].get("vocalDuty") == "reprise" and
                _fn_of.get(b) == "outro"):
            out.append(f"The ensemble repeats line {a} verbatim on line {b}.")
        if _fn_of.get(b) == "reprise":
            out.append(f"Line {int(b)} opens the reprise by repeating line "
                       f"{int(a)} word for word.")
    # A CONVENTION CHECK IS PRINTED AS ITS CODE AND SEVERITY (#671 A4-A6),
    # read from `grid.SEVERITY`, never as a sentence about the song.
    if any(sec["function"] == "patter" for sec in plan["sections"]):
        out.append("Patter graded by: " + _graded(("PATTER_NOT_DENSER",)))
    if plan.get("hook_slot"):
        out.append(f"Line {plan['hook_slot']} is the hook line. Graded by: "
                   + _graded(HOOK_CODES + (("TITLE_NOT_IN_HOOK",)
                                           if plan.get("title") else ())))
    elif plan.get("hook_slot_refused"):
        out.append(f"NO HOOK IS DECLARED: {plan['hook_slot_refused']}.")
        if plan.get("title"):
            # A TITLE ON A PLAN WITH NO HOOK NAMES THE SONG AND ASKS NOTHING
            # ELSE (issue #676, 2026-11-12). Said here because the writer
            # reads this brief, and the grader now keeps the same promise
            # (`Reviser._function_findings`): the title question needs a
            # hook to be asked of, and this plan declares none.
            out.append(f"The title {plan['title']!r} names the song. \"Is "
                       f"the title in the hook?\" is not asked of this plan, "
                       f"because it declares no hook.")
    # WHAT CAN STOP THIS SONG, LAST (stage 3 box 1): one row per blocking
    # code that applies to this plan, each limit the grader's own number.
    out.extend(_stop_block(plan))
    return "\n".join(out)


def place_gloss(place):
    """-> one placement name in words, DERIVED from the rule `slots.py`
    binds it to (M-192): WHICH word (`slots.word_phrase`, the one
    writer-facing spelling) and HOW MUCH of it is read (the rule's own
    anchor and magnitude). Nothing here is a second table: `T4` is
    'word 4, read as a rhyme span — from its last stressed syllable to
    its end' because that is what `_token_rule` declares, and `head` is
    'the first word, its first syllable' because `REL.HEAD_LINE` is.
    An unparseable name is said to be one rather than glossed."""
    from quality import slots as _SLg
    try:
        slot = _SLg.parse_slot(f"1.{place}")
        who = _SLg.word_phrase(slot)
        rule = slot.rule
    except Exception as exc:                               # noqa: BLE001
        return f"a placement this vocabulary cannot read ({exc})"
    if getattr(rule, "magnitude", None) == "whole":
        how = "every syllable of the line, in order"
    elif rule.anchor == "last_stressed":
        how = ("read as a rhyme span — from its last stressed syllable "
               "to its end")
    elif rule.anchor == "word_start" and rule.magnitude == "to_word_end":
        how = "read whole, from its first syllable"
    elif rule.anchor == "word_start":
        how = "its first syllable — the head-rhyme / alliteration reading"
    else:
        how = f"anchored at {rule.anchor}"
    who = who if who.startswith("word ") else f"the {who}"
    return f"{who}, {how}"


#: How a channel rule's SCOPE reads in the legend. Only spelled out where a
#: schema states two rules on ONE channel (perfect rhyme: onset AGREE after
#: the anchor, onset DIFFER at it) — without it the legend read "agree on
#: onset; differ on onset" (M-214).
_SCOPE_GLOSS = {
    "anchor": "at the stressed syllable",
    "post_anchor": "after the stressed syllable",
    "first": "on the first syllable",
    "last": "on the last syllable",
    "each": "on every syllable",
    "sequence": "in sequence",
    "cluster": ("as the consonants after the vowel, across the syllable "
                "boundary — the shorter word's must open the longer word's"),
    "unmatched_a": "on the first word's extra material",
    "unmatched_b": "on the second word's extra material",
}


def schema_asks(sch):
    """-> the clauses of "what this schema asks of the bound words", derived
    from EVERY required channel rule, the `unmatched` span coordinate and the
    identity rule — not only the Agree/Differ channels.

    UNTIL 2026-09-03 THE LEGEND READ ONLY `Agree` AND `Differ` (`MISSING.md`
    M-214), and the plan's declared relations then read as something they
    are not: `subtractive rhyme` as "agree on nucleus" (its coda rule is
    PRESENT-vs-ABSENT — one word has the coda, the other has none),
    `semirhyme` as "agree on nucleus, coda" (its whole point is
    `unmatched=require_b`: the second word runs on past the rhyme),
    `family rhyme` as "agree on nucleus" (its coda rule is CLASS-EQUAL at the
    manner grain), and `perfect rhyme` as "agree on nucleus, coda, onset,
    prominence; differ on onset" — two scopes collapsed into a
    contradiction. A writer working from that legend wrote `come ~ some`,
    `bell ~ tell` and `light ~ my` for the first three and `screen` said
    VIOLATES on all of them. The legend is derived from the registry so it
    cannot drift from the judge; it now derives from the WHOLE declaration.
    """
    from quality import relations as _RLs
    req = [c for c in sch.channels if c.required]
    agree = [c for c in req if isinstance(c.predicate, _RLs.Agree)]
    differ = [c for c in req if isinstance(c.predicate, _RLs.Differ)]
    both = ({c.channel for c in agree} & {c.channel for c in differ})

    def _ch(c):
        return (f"{c.channel} ({_SCOPE_GLOSS.get(c.scope, c.scope)})"
                if c.channel in both else c.channel)
    bits = []
    if agree:
        bits.append("agree on " + ", ".join(_ch(c) for c in agree))
    if differ:
        bits.append("differ on " + ", ".join(_ch(c) for c in differ))
    for c in req:
        pred = c.predicate
        if isinstance(pred, _RLs.PresentVsAbsent):
            extra = "second" if getattr(pred, "on", 1) == 1 else "first"
            bare = "first" if extra == "second" else "second"
            bits.append(f"{c.channel} present on the {extra} word and "
                        f"absent on the {bare} (the {extra} runs on where "
                        f"the {bare} stops)")
        elif isinstance(pred, _RLs.BothPresent):
            bits.append(f"{c.channel} present on both words")
        elif isinstance(pred, _RLs.ClassEqual):
            label = getattr(pred, "label", "") or "a declared partition"
            bits.append(f"{c.channel} agree by CLASS, not sound "
                        f"({label})")
        elif not isinstance(pred, (_RLs.Agree, _RLs.Differ)):
            nm = getattr(pred, "name", type(pred).__name__)
            bits.append(f"{c.channel} judged by {nm}")
    um = getattr(sch, "unmatched", "exclude")
    # ~~"the second word carries an extra syllable or more after the rhyme"~~
    # (bug hunt F21, 2026-11-21): a group holds up to five members, and
    # each is measured against every partner, so the words run on further
    # line by line.
    if um == "require_b":
        bits.append("each later word carries more syllables after the rhyme "
                    "than every earlier one (bend / ending) — an equal pair "
                    "fails")
    elif um == "require_a":
        bits.append("each earlier word carries more syllables after the "
                    "rhyme than every later one (ending / bend) — an equal "
                    "pair fails")
    elif um == "forbid":
        bits.append("neither word runs on past the rhyme")
    for idr in (getattr(sch, "identity", ()) or ()):
        lvl = getattr(idr, "level", "")
        pred = getattr(idr, "predicate", None)
        if lvl == "token" and isinstance(pred, _RLs.Differ):
            bits.append("different words")
        elif lvl == "token" and isinstance(pred, _RLs.Agree):
            bits.append("the same word")
    return bits


def group_rules(plan):
    """-> the brief's group lines and the rules they cite (D5).

    Each group is stated as a rule GENERATED from its type's formal fields
    (`type_rule`), with variables: N and M are two lines of the group, P the
    bound span on line N, Q the bound span on line M. Rules are numbered in
    order of first use; two groups of one type cite one rule.

    NAMED BESIDE ITS RULE (owner's request, 2026-11-20, amending D5): each
    group line and each rule names the type it states, so a reply can say
    which kind of sound match each group is, not only what it asks. A
    writer reading a numbered rule alone called an assonance group and a
    rhyme across the line break "rhyme pairs" chosen as "a perfect rhyme
    word". D5 dropped names because the brief once printed a bare id
    (`T5`, `headrime`) with nothing a writer could act on; the name now
    stands beside its whole generated rule, never in its place. No alias
    or example word is printed."""
    groups = [g for g in str(plan.get("groups") or "").split(";") if g.strip()]
    if not groups:
        return []
    rels = plan.get("relations") or {}
    rule_no, rules, lines = {}, [], []
    lines.append("Sound plan (line numbers over the whole song). Each group "
                 "must satisfy its rule; N and M are any two lines of the "
                 "group, N first, P the bound span on line N and Q the bound "
                 "span on line M:")
    for gi, g in enumerate(groups):
        name = rels.get(SC.label((gi,))) or plan.get("relation") or ""
        bare, sch = _schema_of(name)
        members = [m.strip() for m in g.split(",") if m.strip()]
        if sch is None and str(name).startswith("class:"):
            # A CLASS STATES ITS OWN RULE (bug hunt finding 2's follow-up,
            # 2026-11-22): ~~"P and Q stand in the declared relation
            # class:RHYME"~~.
            key = name
            shown, clauses = class_rule(name)
            if key not in rule_no:
                rule_no[key] = len(rule_no) + 1
                rules.append((rule_no[key], shown, clauses))
        elif sch is None:
            key = name or "any"
            shown = name or "any relation"
            if key not in rule_no:
                rule_no[key] = len(rule_no) + 1
                rules.append((rule_no[key], shown, [
                    f"P and Q stand in the declared relation {name}"
                    if name else "P and Q stand in any one relation the "
                                 "grader judges"]))
        else:
            key = shown = bare
            if key not in rule_no:
                rule_no[key] = len(rule_no) + 1
                # THE ROW THE GRADER JUDGES (bug hunt finding 2's follow-up,
                # 2026-11-22): ~~`type_rule(sch)`~~, the registry row, which
                # omits the promoted final a declared pair is also judged by
                # (`relations.declared_pair_schema`, the default
                # declaration's promotion).
                rules.append((rule_no[key], shown,
                              type_rule(_RL.declared_pair_schema(sch))))
        token = sch is None or all(r.locus in _TOKEN_LOCI
                                   for r in (sch.spans[0], sch.spans[-1]))
        lines.append(f"  group {SC.label((gi,))}: "
                     + ", ".join(_member_words(m, token) for m in members)
                     + f" must satisfy rule R{rule_no[key]} ({shown})")
    # HOW LONG A LINE A WORD PLACE NEEDS (2026-11-23, with the owner's ruling
    # of that day that a tie inside a line may name any word up to the
    # 22nd). A member `L.Tn` is line L's nth sung word to the grader
    # (`pronunciation.numbered_groups`). ~~It refuses a shorter line whole,
    # before anything is graded~~ (2026-11-23, the owner's ruling "mark the
    # line"): a shorter line gets a flag saying how long it must be, and the
    # draft cannot pass until it is that long (`Reviser.grade`). So the
    # brief says each such line's least
    # length, once, after the group list. The count is the grader's: words
    # in parentheses are left out unless `voices` is set, and a word joined
    # by a hyphen is one word (`lyric_harness.reader_token_spans`).
    least = {}
    for g in groups:
        for m in g.split(","):
            ln, _, place = m.strip().partition(".")
            if re.fullmatch(r"T\d+", place):
                least[int(ln)] = max(least.get(int(ln), 0), int(place[1:]))
    if least:
        each = [f"line {ln} at least {n}" for ln, n in sorted(least.items())]
        each[0] = each[0].replace(" at least ", " needs at least ", 1)
        lines.append("A group that names a word inside a line needs the line "
                     "to have that many words: " + ", ".join(each)
                     + f". Words in parentheses are not counted "
                     f"{UNLESS_VOICES}, and a word joined by a hyphen counts "
                     "once.")
    lines.append("Rules:")
    for n, shown, clauses in rules:
        lines.append(f"  R{n} ({shown}): " + "; ".join(clauses) + ".")
    return lines


def brief_legend(plan):
    """-> nothing since 2026-10-27 (D5): the rule each group cites is stated
    in `group_rules`, generated from its type's fields, so no separate legend
    names a placement or a type. Kept as a function so callers that extend a
    brief with it still compose."""
    return []


def grading_command(plan, draft_path="DRAFT.txt", bp_path="BP.json", input_format="literal"):
    """The exact invocation that grades a draft against this plan.

    **SHELL-QUOTED WITH `shlex.quote`, BECAUSE A RELATION NAME CAN CONTAIN
    AN APOSTROPHE AND THE HAND-ROLLED `'...'` THEN CLOSES ON IT.**
    `schema:Scots vowel-length rhyme (Aitken's Law)` is a declarable name;
    when the planner still drew relations, 48 of 100 seeds printed a
    `GRADE IT:` line `shlex.split` REFUSES.
    **AND THE DEFECT WAS MET BEFORE AND FIXED IN THE WRONG PLACE**:
    `songs/README.md` carries a hand-escaped `(Aitken'"'"'s Law)` for
    `the_frost_ledger`, so somebody hit this, repaired the DOCUMENT, and left
    the INSTRUMENT emitting it — standing rule 3's own shape, and the reason
    this is a code fix rather than another escaped string.
    `shlex.quote` is BYTE-IDENTICAL to the old spelling for every value with
    no apostrophe, so no other printed command moves.
    The connector is immune either way (`execFile`, one argv token, no shell),
    which is exactly why the honest carrier is the half that broke.
    """
    if input_format not in ("literal", "source", "pasted"):
        raise ValueError("input format must be literal, source or pasted")
    parts = [f"python3 lyric_harness.py song {bp_path} {draft_path} --input-format={input_format}"]
    if plan["groups"]:
        parts.append(shlex.quote(f"--groups={plan['groups']}"))
    if plan["returns"]:
        parts.append(shlex.quote(f"--returns={plan['returns']}"))
    # THE DECLARED RELATION REACHES THE GRADE (M-55). Without this line the
    # writer declares a relation, the plan records it, and the one command
    # that grades the draft asks the coarse `Declaration.admit` set instead —
    # a declared coordinate read by nothing, one layer out from M-54's.
    if plan.get("relation"):
        parts.append(shlex.quote(f"--relation={plan['relation']}"))
    # PER-GROUP RELATIONS: each group's type, drawn or declared
    # (2026-10-27, D1), spelled `schema:<registry name>` as the mandate's
    # per-group `relations` carries it. Sorted by label so the command is
    # deterministic.
    if plan.get("relations"):
        _spec = ",".join(f"{k}:{v}"
                         for k, v in sorted(plan["relations"].items()))
        parts.append(shlex.quote(f"--relations={_spec}"))
    parts.append(f"--subdivision={plan['subdivision']}")
    return " ".join(parts)
