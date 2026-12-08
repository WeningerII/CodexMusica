#!/usr/bin/env python3
"""The automated write-check-fix loop — quality/revise.py driven to
convergence instead of one round at a time by hand.

Run: python3 lyric_harness.py revise FILE MANDATE

WHAT THIS IS NOT. It does not write lyrics. "The model proposes, this
grades" (CLAUDE.md, first page) is not relaxed here — text generation is a
PLUGGABLE `propose`/`propose_group` callable the caller supplies. The default
shipped here (`swap_end_word`, `swap_at_slot`, `default_propose`,
`default_propose_group`) is
a MECHANICAL stub: it substitutes exactly one word and touches nothing else.
That is enough to prove the loop's own control flow — accept, reject, retry,
backtrack, stop — actually works, without a live model anywhere in the run.
It is not offered as a way to write a good line, and nothing here scores one.

TWO TIERS, matching what a person backspacing through a draft actually does.

  TIER 1 — swap the flagged line's own end word for one of `brief()`'s
  offered candidates, and hand it to `verify()`. This is what
  `Reviser.brief`/`verify` were already built for; this module only adds the
  repetition.

  TIER 2 — BACKTRACK. M-256, 2026-09-17: an empty bounded candidate
  pool is guidance, not an impossibility proof. Try the group first; after
  an unaccepted group attempt, offer the line its ordinary verified attempt.
  A partial repair may help while other obligations remain open.

  HISTORICAL ARGUMENT (superseded): Some pivot lines are not hard, they are IMPOSSIBLE:
  `Brief.joint_conflict` means `joint_field` already searched the complete
  candidate pool and nothing in it answers every group the line is in at
  once. Retrying tier 1 there is not "try harder" — it is re-running a
  search that has already proven empty, on the SAME line, which is why
  `Brief.joint_conflict` says plainly "the mandate, not the line, is what
  needs revising." The fix, when one exists, is upstream: change the word of
  the line THIS one has to match, which changes what the pivot must satisfy.
  ~~Bounded to groups of exactly two lines (the pivot and one ANCHOR) — a
  group of three or more would mean rewriting the whole group at once to
  keep its members mutually rhyming, which is a bigger and structurally
  different move than backtracking one step, and this tier does not attempt
  it. It says so in the result rather than pretending the search was wider
  than it was.~~
  **THE BOUND IS GONE — 2026-08-24, `MISSING.md` M-105. THE WHOLE GROUP IS
  REWRITTEN AT ONCE AND IT IS THE SAME MOVE, NOT A DIFFERENT ONE.** The
  struck sentence has two halves and only the first is true: rewriting the
  group at once IS what keeps its members mutually rhyming, and that turns
  out to be one more member on the same search rather than a structurally
  different one. MEASURED over 300 plans before the widening — 7,641
  declared groups, of which **3,177 (41.6%) have three or more members**,
  carrying **28,912 of the 33,376 mandated pairs (86.6%)**, every one of
  them refused by this tier with the refusal correctly disclosed. The bound
  was written when a group came from an RGS partition and was almost always
  a pair; it stopped being true when placement drawing (M-71/M-80) began
  emitting overlapping covers at a median of 26 groups a song, and nothing
  re-asked it. THE MUTUAL RHYME IS BY CONSTRUCTION rather than by a second
  predicate: members are assigned IN ORDER and each one's field is searched
  against the pivot's word PLUS every sibling already placed, so
  `joint_field`'s intersection is what holds the clique together and there
  is no separate check to drift from the grader (doctrine 1). The cost is
  `width * (k - 1)` searches and `width ** 2` proposals — linear in the
  group, so a group of nineteen is affordable — and the two-member case is
  byte-identical to the pair search it replaces.

TIER 2 ASKED A WRITER TO COMPOSE BLIND, AND IT IS THE HARDER TIER — FIXED
2026-08-14. This module called `propose_pair(pivot_text, anchor_text,
pivot_word, anchor_word)`: FOUR BARE STRINGS, for the task of writing TWO
coupled lines that must rhyme with each other AND keep every other group
they answer — while tier 1, which swaps one word on one line, has always
been handed `propose(brief, lines, attempt, reasons)`. Everything the four
strings left out was IN SCOPE at that call site and thrown away: which
LINES these two are, the draft they sit in, the group being backtracked and
its members, the pivot's own `Brief` (its findings, its `joint_conflict`,
its `field_declaration`), and the previous attempt's rejection — which this
tier did not even keep. And the situation itself needed explaining: tier 2
only fires once `joint_field` has PROVED that no single word answers every
group at once, which is the one thing a writer most needs told and the one
thing four strings cannot say. It is a `PairBrief` now, one argument, and
`propose_pair(pair_brief) -> (str, str) | None` is the contract.
**RENAMED WITH THE BOUND, 2026-08-24: `GroupBrief` and
`propose_group(group_brief) -> tuple[str, ...] | None`, one line per
member in `GroupBrief.members` order.** A pair is a group of two, so two
contracts for one move would be two statements of it (doctrine 1); the
paragraph above is kept unedited because it is the record of why the
argument object exists at all, and every word of it still applies
(doctrine 17).

  THE FOUR-STRING ARITY IS GONE RATHER THAN KEPT BESIDE IT, and that is a
  decision with an argument rather than a shim by reflex. A compatibility
  shim would have to DISPATCH ON SHAPE, and neither end of the call can do
  that honestly. THE CALLEE CANNOT TELL WHICH IT GOT: under a two-shape
  interface `propose_pair(x)` receives either a `PairBrief` or
  `pivot_text`, a `str`, and a proposer written with `*args` — legal, and
  exactly what a decorator or a `functools.partial` wrapper produces — has
  to type-test its own first argument to discover which contract it is in.
  That is one fact read twice, in the caller's own body, with the
  declaration removed: the shape of defect doctrine 1 is about. THE CALLER
  CANNOT TELL EITHER, except through `inspect.signature`, which is
  unreadable for builtins, C callables and `*args`, and which would then be
  a SECOND statement of this contract sitting beside this docstring — the
  thing that drifts. This repo's own answer to "two readings of one input"
  is a DECLARED COORDINATE (`strip_parens`, `fallback`, `subdivision`), not
  a silent adapter, and an adapter is the only shape available here.

  WHAT BREAKS, NAMED RATHER THAN HOPED ABOUT — AND A SECOND SET WAS ADDED
  2026-08-24 BY THE SAME RULE. The `propose_pair=` PARAMETER is gone, not
  deprecated: a caller still passing it gets `TypeError: revise_loop() got
  an unexpected keyword argument`, at the call itself, before a brief is
  built. A callable passed as `propose_group=` that reads `.anchor_line_no`
  / `.anchor_word` / `.anchor_offered` / `.anchor_calls` raises
  `AttributeError` at its first proposal — those four fields are now
  `GroupBrief.anchors[i].line_no` / `.word` / `.offered` / `.calls`, one per
  non-pivot member, because one anchor was the bound and not the shape. The
  set in this repo was enumerated and moved in the same commit:
  `default_propose_group`, `quality/propose.py`'s `ModelProposer`,
  `lyric_harness.py`'s `replay:`/`defer:` proposers, and the inline
  proposers in `test_loop.py`/`test_propose.py`/`test_verbs.py`.
  THE ORIGINAL 2026-08-14 SET, unchanged: any callable passed as
  `propose_pair=` taking four positionals, and any passed as `propose=`
  taking exactly four (`whole` is new and positional-fifth). Both raise
  `TypeError` naming the callable, at the FIRST proposal, before a single
  line of the draft has been touched — this loop mutates nothing until
  `verify()` accepts something, so a break here costs a run and never a
  draft. The set in this repo is enumerable and was enumerated: the two
  stubs below, and `quality/test_loop.py`'s own inline proposers. Nothing
  else passes either parameter — `lyric_harness.py`'s `revise` verb and
  `quality/test_revise.py` both call `revise_loop` without them and take
  the stubs. A loud break at a named call site is worth more than a silent
  adapter that lets a writer go on composing blind.

STOP CONDITIONS, and they are not one thing.

  SUCCESS       `brief()` has nothing left carrying a "flag" finding —
                which is a PER-LINE statement and not a clean bill of
                health; see "THE STOP CONDITIONS ARE PER-LINE SCOPED" below.
  NO_PROGRESS   a whole round fixed nothing; running an identical round
                again would not either, so the loop does not.
  ROUND_LIMIT   `ReviseDeclaration.max_rounds` reached — declared since the
                first commit of `quality/revise.py`, unread by anything
                until this module.

A per-line dead end (tier 1 exhausted; tier 2 exhausted, or not attempted
because every one of a pivot's groups has three or more members) is NOT a
stop condition on its own. The loop keeps going on every OTHER flagged line
and reports the dead end in the result — it does not discard the draft over
one line it could not solve.

WHICH LAYERS ONE RUN ACTUALLY ASKS, AND WHICH IT DOES NOT. Doctrine 48 in
this module's own back yard: a grading layer that is off unless a caller
passes a parameter, and does not SAY it was off, is indistinguishable in the
result from a layer that was asked and came back clean.

  ALWAYS ASKED, whatever the caller passes — the mandate's rhyme grading
  (`Reviser.grade`), the slop floor (`quality/floor.py`), doctrine 9's modal
  exclusion in BOTH of its directions (reactively, as the FORBIDDEN head of
  every candidate field; and proactively, as `MODAL_RHYME` on a pair that
  never failed anything), the declared returns (`Mandate.returns_check`,
  which is VACUOUS rather than skipped when the mandate declares none — a
  letter string declares none, `--returns=` and A-1 notation declare some),
  and the readability REFUSALS of mandated pairs.

  ASKED IS NOT THE SAME AS ACTIONABLE, and the floor is where the two come
  apart furthest. It is called on every run, but its LENGTH-SENSITIVE half
  is gated by doctrine 15: outside a calibrated profile's measured range
  every one of its findings is downgraded to a note, and inside one the two
  that could still be flags — `LEXICAL_MONOTONY`, `FUNCTION_WORD_HEAVY`, gone
  since 2026-11-22 and 2026-12-07 — were whole-draft and invisible below.
  ~~4 lines is 37 tokens and lands in the `section` profile exactly~~ (that
  profile went 2026-12-07; 4 lines grade on `lyric`); ~~8 and 10 lines (74 and 93 tokens)
  fall between two profiles and every floor finding becomes a note~~ —
  REPINNED 2026-09-05 (`MISSING.md` M-239): 74 and 93 tokens land in the
  `lyric` profile EXACTLY (it covers 4-3,245 tokens, thresholds curves in
  ln N), so nothing is downgraded for extrapolation at either length and a
  length-sensitive flag CAN fire there. They fell between profiles until
  2026-09-01 and were covered by the `short` band (50-150) from then until
  the curve row superseded it. What is left
  that can actually start a round is the LENGTH-INDEPENDENT half —
  `CLICHE_PAIR` and `REPEAT_IN_VERSE`, both in `RHYME_FINDINGS`, so both earn
  a candidate field.
  AMENDED 2026-08-14, and the amendment narrows this loop's reach: only
  `REPEAT_IN_VERSE` is a flag at any length now. `CLICHE_PAIR` runs at any
  length and may only REJECT where a false-positive rate for it was
  measured. ~~That is inside the song profile's measured band (6.35% in band
  against 14.74% outside every profile)~~ — REPINNED 2026-09-05 (M-239):
  the rate was measured in the two BAND rows and nowhere else, and they are
  superseded for percentiles but are still the only cliche rates the floor
  has, so the licence is: a FLAG at 50-150 tokens (`short`, 4.02%) and at
  ~~200-400 (`song`, 7.64%)~~ 150-400 (`song`, 6.78%; the band row was
  re-adopted there 2026-09-24 under the N-relation comparator), and at an
  exact STANZA profile, where the
  carry-over was measured; a NOTE at every other length, including the
  lengths the `lyric` row now covers exactly but no cliche rate was ever
  taken at. Measuring it per length bin over 4-3,245 tokens is owed (M-239).
  `quality/floor.py`'s CLICHE_PAIR section and the finding's own evidence
  string carry it. The
  two questions came apart: the membership test is length-blind, its LICENCE
  to reject is not. Priced on this suite's own fixtures, which is the only
  honest way to state it: at 4 lines / 37 tokens the `section` profile covers
  the draft exactly, so a stock pair still starts a round there; ~~at 8 and
  10 lines it is now a note and starts none~~ — repinned 2026-09-05: 74 and
  93 tokens sit inside the superseded `short` band's 50-150, so CLICHE_PAIR
  is a FLAG at both and DOES start a round. The draft that reports SUCCESS
  with a stock rhyme standing is now the one at a length no band row covers
  (151-199 tokens, or over 400), where the finding is a note. That is the
  same shape as the three whole-draft
  flags above — disclosed in `LoopResult`, not acted on. `ANAPHORA_OVERLOAD`
  names lines and so IS briefed, but it is not in `RHYME_FINDINGS`: the line
  comes back with an empty field and the round reports "no candidates
  offered". The same is true of every meter flag and of
  `RETURN_NOT_VERBATIM` — seen, briefed, and left where they are, which is a
  reported dead end rather than a silent pass.

  OPT-IN, and silently absent without the parameter — meter
  (`quality/fit.py`) and song-function (`quality/grid.py`) BOTH ride the one
  `blueprint=` coordinate, so omitting it drops TWO layers, not one;
  `subdivision=` then decides whether meter's slot questions are answered or
  refused; `profile=` picks the comparator every score is read under.
  `LoopResult.disclosure()` states each of them on every run, both ways —
  the same move `Reviser.inspect`'s own `blueprint_declared` key makes one
  level down, and the CLI's `_say_blueprint()` makes one level up. This
  module was the gap between those two: `revise_loop` has taken
  `blueprint=` since meter joined the loop and its RESULT said nothing about
  whether it got one, so a caller holding a `LoopResult` — or reading one
  back later, without the call site in view — could not tell "meter clean"
  from "meter never asked."

  ASKED SINCE 2026-08-14 — `quality/readability.py`'s own report.
  `Reviser.inspect` folds it in, so an unreadable end word on a line the
  mandate leaves FREE reaches this loop, where it used to be invisible: what
  arrived before was only `grade`'s `refusals`, scoped to pairs the MANDATE
  puts together.
  IT ARRIVES AS A NOTE, so nothing in this file's control flow changes. A
  refusal is not a violation (doctrine 79), and `SCHEME_UNREADABLE` — the same
  refusal on a pair the mandate DECLARED — was already a note, so flagging this
  one would make an unreadable word on an UNMANDATED line fail harder than the
  identical word on a mandated one. Measured both ways: as a note the loop
  returns SUCCESS in 0 rounds on a draft whose only defect is an unreadable
  free-line end word; as a flag it returns NO_PROGRESS with that line
  unresolved — and NO_PROGRESS rather than ROUND_LIMIT, because the loop
  notices a barren round before exhausting `max_rounds`.
  ~~NEVER ASKED, from here or from `quality/revise.py`. Not fixed in this
  module: the join belongs in `Reviser.inspect`, which this file does not
  own.~~

THE STOP CONDITIONS ARE PER-LINE SCOPED, WHICH IS THE ONE THING "SUCCESS"
DOES NOT MEAN. `brief()` is built out of `inspect()`'s `per_line` half only,
so a WHOLE-DRAFT finding — one with no single line to hand back — is
structurally invisible to `flagged` below, flag or not. Three codes are
whole-draft AND a flag: `LEXICAL_MONOTONY` and `FUNCTION_WORD_HEAVY` (the
floor's, removed 2026-11-22 and 2026-12-07; while they stood, only where the draft's token count is inside a calibrated
profile's MEASURED range — outside it they are downgraded to notes, so the
loop's blindness to them is invisible at most lengths too), and
`HOOK_ABSENT` (song-function, so only once a blueprint is declared). Every
one of them IS read by `verify()`, whose diff covers `whole` as well as
`per_line` — so a whole-draft flag can REJECT a revision and can never ASK
for one, and `revise_loop` can and does return SUCCESS on a draft still
carrying one. That asymmetry is not closed by widening the stop condition:
this loop's only move is a word swap on a NAMED line, none of the three
names one, and promoting them would spend every round of `max_rounds` on a
defect the loop has no move for and then report ROUND_LIMIT about it. It is
DISCLOSED instead — `LoopResult.whole`/`.whole_flags` carry them out of the
run and `__str__` prints them under the stop reason, so SUCCESS is never
read as "clean" when it means "nothing left that this loop can act on."

AND THE PROPOSER WAS GRADED ON THAT RUBRIC WITHOUT EVER BEING SHOWN IT —
FIXED 2026-08-14. The paragraph above is written from the STOP CONDITION's
side. From the WRITER's side the same asymmetry is worse, because
`verify()`'s half of it is not blindness but ENFORCEMENT: its diff covers
`whole` as well as `per_line`, so a revision that introduces
`HOOK_ABSENT` (and, until removed, the floor's two) — or any of the
codes `_function_findings`/`_meter_findings` file with empty `locations` —
is REJECTED for it, and until now nothing ever told the proposer those
codes existed. `propose(brief, lines, attempt, reasons=None, whole=())` and
`GroupBrief.whole` close that: the rubric a proposal is marked against is
handed to whoever writes it.

  NOT ON `Brief`, and this module's own argument above is why. A `Brief` is
  a per-LINE record; widening it to carry a finding that names no line is
  the move `LoopResult.whole`/`.whole_flags`/`disclosure()` exist precisely
  to avoid. `whole` travels as its own argument, so a proposer can tell
  "this is about MY line" from "this is about the draft" without reading a
  `locations` list to find out which it was handed.

  NO STOP CONDITION MOVES. `flagged` is still built from `brief()`, still
  per-line, and SUCCESS/NO_PROGRESS/ROUND_LIMIT mean exactly what they meant
  before. Showing a writer a defect is not the same as the loop claiming a
  move for it: this tier's only move is still a word swap on a named line,
  and none of these names one.

  ONE SOURCE, NOT A SECOND DERIVATION. `revise_loop` reads
  `inspect()["whole"]` — the same key `_close` reads to fill
  `LoopResult.whole` — rather than re-running the floor and the function
  layer here. Doctrine 1: two derivations of one fact drift, and this file
  has already paid that price once (`blueprint_declared` is READ off
  `inspect()` rather than recomputed from `blueprint is not None`).
  COST: one extra `inspect()` per ROUND, and only on a round that has
  something flagged — the success path returns before it. It is the same
  warm-cache call `_close` already makes for the same reason, and it was
  MEASURED the same way rather than assumed: on this suite's four-line
  fixture the round's own `brief()` costs 7.92s cold and the `inspect()`
  immediately after it costs 0.01s — 0.1% — because `brief()` has just
  filled `Reviser._matrix_cache`/`_field_cache` with this exact draft. The
  whole four-line run is 10.3s.
"""

import collections
import functools
import itertools
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from lyric_harness import (APOSTROPHES, load_lyric_lines, line_tokens,
                           raw_final_token, reader_line,
                           resolve_reader_scheme, _scheme_of)
from quality import slots as _SL  # noqa: E402
from quality.fit import TIMING_ONLY as _TIMING_ONLY  # noqa: E402
from quality.revise import (ReviseDeclaration, Reviser,  # noqa: E402
                            declared_rule_rows, draft_fingerprint)

#: The grader's slot resolution, bound ONCE at import (`slots.resolve`
#: itself, not a copy). A test rig that replaces `slots.resolve` afterwards
#: simulates a grader that disagrees with the loop -- which an acceptance
#: oracle has to CATCH -- rather than silently steering the loop along.
_RESOLVE = _SL.resolve

__all__ = ["LineAttempt", "AnchorSlot", "GroupBrief", "RoundResult",
           "LoopResult",
          "revise_loop", "swap_end_word", "default_propose",
           "default_propose_group"]

#: The CRUDER reading `swap_end_word` uses to find a token's character span
#: under reader scheme `v1` (kept for replay; `v2` reads `reader_line`'s raw
#: pieces instead, so no second reading of "the last word" exists to agree).
#: It must carry the SAME letter repertoire as `lyric_harness.line_tokens`, or
#: the two disagree on every word with a diacritic and this function refuses a
#: swap it could have made: with `line_tokens` widened to `LATIN_SCRIPT` on
#: 2026-08-21 and this left ASCII, `raw_final_token` returned `jaÿ` while this
#: found `ja`, they disagreed, and the reviser lost the ability to swap an end
#: word on any line Barnes actually wrote. Safe (it refuses rather than
#: corrupting) and wrong (doctrine 1).
_WORD_RE = re.compile(r"(?:[A-Za-zÀ-ɏḀ-ỿ]|['\-])+")


def _only_word_material(text, pieces):
    """-> True when the raw span `pieces` (and the gaps a spaced enclitic
    join left between them) hold nothing a splice must keep: every codepoint
    inside a piece is a letter, a mark, a numeral, an apostrophe, a hyphen or
    U+00AD, and a gap holds only whitespace or U+00AD. A printed symbol --
    `𝅗𝅥` (U+1D15E), whose normal form is a symbol plus a combining mark --
    inside the span would be deleted by the splice, so it refuses."""
    def word(ch):
        return (ch.isalpha() or unicodedata.category(ch)[0] in "MN"
                or ch in APOSTROPHES or ch in "'-\u2010\u2011\u00ad")
    for k, (a, b) in enumerate(pieces):
        if not all(word(text[x]) for x in range(a, b)):
            return False
        if k and not all(text[x].isspace() or text[x] == "\u00ad"
                         for x in range(pieces[k - 1][1], a)):
            return False
    return True


def _no_word_in(new_word):
    """-> True when a replacement holds no letter and no numeral: empty,
    whitespace, invisible format characters (U+200B, U+2060, U+FEFF, U+00AD)
    or punctuation alone. The reader counts a token only by its letters and
    numerals, so splicing such a candidate deletes the bound word rather than
    replacing it; both swaps refuse it before either reader-specific splice."""
    return not any(ch.isalpha() or unicodedata.category(ch)[0] == "N"
                   for ch in (new_word or ""))


def _cased(old, new_word):
    # A one-letter capital ("I", "O") is a word's spelling, not shouting:
    # "you and I" -> "you and Sky", never "you and SKY".
    if old.isupper() and len(old) > 1:
        return new_word.upper()
    if old[:1].isupper():
        return new_word.capitalize()
    return new_word.lower()


def swap_end_word(text, new_word, scheme=None, lex=None):
    """-> `text` with its LAST token replaced by `new_word`; `None` if it
    cannot be done without guessing. A replacement with no letter or numeral
    (`_no_word_in`) refuses before either reader-specific splice; the v1 body
    below is unchanged.

    "Last token" is `raw_final_token`'s reading — the ONE definition of a
    line's end word every rhyme lookup in this project has to agree with
    (`lyric_harness.raw_final_token`'s own docstring). This function finds
    that SAME token's character span in the RAW text (not a normalised
    copy) so everything else — leading words, punctuation, whitespace — is
    byte-identical, and refuses rather than guessing when a second, cruder
    reading of "the last word" (the last regex match with no paren-
    stripping) would disagree with the canonical one: a parenthetical after
    the rhyme word is exactly the kind of case doctrine 1 says may not be
    read twice, differently, in one codebase. Under `v1` the two readings
    compare spellings only, so an echo aside whose last word repeats the end
    word (`my love (my love)`) agrees and is spliced inside the aside: a
    pre-existing v1 behaviour, kept for replay (see `swap_at_slot`).

    Under reader scheme `v2` (`scheme`, None = this process's) the span is
    `reader_line`'s own: the last raw run, refused when it is a kept aside or
    is not `raw_final_token`. A token joined across a spaced enclitic is
    replaced from its first piece to its last. The run must also hold the
    line's last token whole: where the printed end is a token the run does
    not cover (`I said ×` ends on the token `×`, after the run `said`) or the
    run is only a fragment of that token (`night` inside `×night`, `2` inside
    `×2`), or it starts inside an earlier token, the end word the grader and
    the relation stream bind is not this run, so the swap is refused (as `v1`
    refuses those lines), never spliced onto another word. The splice is then
    re-read: a run starting exactly where the token before it ends (after
    `×`/`÷`) would fuse the candidate onto that token, and a run whose raw
    span covers a printed symbol would delete it, so both refuse; the re-read
    line must be the old one with exactly its last token replaced.

    `lex` is the GRADING lexicon (the reviser's own, with its declared
    occurrence readings and aside rule). Under `v2`, when it is given, the
    swap also checks the ENDPOINT OCCURRENCE: the token it replaces must be
    the one `line_anchors` (through `slots.resolve`) ends its anchors on --
    the last syllable of every reading carries that token's `widx` and
    spelling. Where the grader binds ZERO syllables on the end (an unread
    word, a numeral, a hyphenated word without a whole reading) the swap
    refuses: no occurrence is bound, so none can be agreed with. Anything
    else refuses too (`_end_occurrence_bound`).
    The anchors may start in an earlier word (a weak end word, a rhyme that
    begins before it); only the endpoint is compared, because that is the
    word this swap replaces. Without `lex` the swap is the protections above
    alone and claims no agreement with a grader: production callers pass it.
    A `scheme` that disagrees with `lex`'s own refuses (a conflicting
    coordinate is never resolved in either direction). Under `v1` `lex` is
    not read: the pre-batch body runs verbatim.
    """
    if _no_word_in(new_word):
        return None
    if lex is not None and scheme is not None and (
            resolve_reader_scheme(scheme) != _scheme_of(lex)):
        return None
    if lex is not None and scheme is None:
        scheme = _scheme_of(lex)
    if resolve_reader_scheme(scheme) == "v2":
        final = raw_final_token(text, scheme="v2")
        rl = reader_line(text, strip_parens=False, scheme="v2")
        runs, tokens = rl.runs, rl.tokens
        if (not runs or not tokens or final is None or runs[-1].aside
                or runs[-1].text != final):
            return None
        start, end = runs[-1].pieces[0][0], runs[-1].pieces[-1][1]
        if not start <= tokens[-1].pieces[0][0] <= tokens[-1].pieces[-1][1] <= end:
            return None
        if len(tokens) > 1 and tokens[-2].pieces[-1][1] > start:
            return None
        if not _only_word_material(text, runs[-1].pieces):
            return None
        cased = _cased(runs[-1].text, new_word)
        new = text[:start] + cased + text[end:]
        # The splice is re-read, not assumed. The run can start exactly where
        # the token before it ends -- after `×` or `÷`, which the token
        # repertoire reads and the run does not (`K1×δQ`, `sing÷δnight`) --
        # and replacing it then fuses the candidate onto that token, so the
        # grader binds `K1×zqx` and the line loses a word. The re-read line
        # must be the old one with exactly its last token replaced.
        before = [t.text for t in tokens]
        after = [t.text for t in reader_line(new, strip_parens=False, scheme="v2").tokens]
        mid = [t.text for t in reader_line(cased, strip_parens=False, scheme="v2").tokens]
        if after != before[:-1] + mid:
            return None
        if lex is not None and not _end_occurrence_bound(lex, text, tokens[-1]):
            return None
        return new
    matches = list(_WORD_RE.finditer(text))
    if not matches:
        return None
    last = matches[-1]
    old = last.group(0)
    if old != raw_final_token(text, scheme="v1"):
        return None
    if old.isupper():
        cased = new_word.upper()
    elif old[:1].isupper():
        cased = new_word.capitalize()
    else:
        cased = new_word.lower()
    return text[:last.start()] + cased + text[last.end():]


def _lex_line(lex, text):
    """-> the grading lexicon as it reads `text`: `for_line` scopes a
    lexicon's declared occurrence readings to this line, exactly as
    `word_syllable_map` and `line_anchors` scope it before they cut."""
    return lex.for_line(text) if hasattr(lex, "for_line") else lex


def _end_occurrence_bound(lex, text, replaced):
    """-> True when `replaced` (the reader token `swap_end_word` replaces, in
    the asides-kept cut it splices in) is the OCCURRENCE the default end slot
    binds under the grading lexicon `lex`. Identity is the token's position
    and raw pieces, never its spelling (`do me a favour, do` has two `do`).

    The binding is `slots.resolve`'s for the default slot, i.e.
    `line_anchors`, called (no second reading of it): every reading's LAST
    syllable must carry the `widx` of the last token of the lexicon's own cut
    and that token's spelling, and that token must be `replaced` (the same
    raw pieces). Where the grader binds ZERO syllables (an unreadable end
    word: an unread word, a numeral, a hyphenated word without a whole
    reading) it refuses, even though `line_anchors` still names an endpoint
    label there: a label is not a binding, and the reviser edits only an
    occurrence the grader binds (3PO #519 6163216518; BB8's 191-per-mode
    unbound default-end edits, #527 6163195621). A reading with an untagged
    last syllable, two readings ending on different words, or an endpoint
    that is not `replaced` refuses too."""
    lx = _lex_line(lex, text)
    toks = reader_line(text, getattr(lx, "strip_parens", True), scheme="v2").tokens
    if not toks:
        return False
    last = toks[-1]
    if last.pieces != replaced.pieces or last.text != replaced.text:
        return False
    try:
        anchors, _, _ = _RESOLVE(lex, text, 1)
    except _SL.SlotUnsupported:
        return False
    if not anchors:
        # ZERO bound syllables: the grader binds nothing on this line's end
        # (an unread word, a numeral, a hyphenated word with no whole
        # reading), so no occurrence is known to agree with and the swap
        # refuses (3PO #519 6163216518). A multi-word anchor that binds
        # syllables never waived this: its endpoint is checked below.
        return False
    for reading in anchors:
        if not reading:
            return False
        syl = reading[-1]
        w = syl.get("widx")
        if (not isinstance(w, int) or isinstance(w, bool) or w != len(toks) - 1
                or syl.get("word") != last.text):
            return False
    return True


def _bound_index(lex, text, slot):
    """-> (widx, tokens): the ONE reader token a NON-DEFAULT slot binds under
    the grading lexicon `lex`, in the lexicon's own cut; None when it binds
    none or cannot be placed on exactly one.

    Read from `slots.resolve` itself -- the grader's resolution, with the
    lexicon's scheme, aside rule and declared occurrence readings -- through
    the `widx` it puts on every syllable it returns. Never by label or text
    equality: a repeated word is told apart by its position. `head`,
    `headrime` and `endword` bind the first/last READABLE word
    (`word_syllable_map` skips an unreadable numeral, dash fragment or
    unread word), so the bound token may not be the literal first/last one;
    `T<n>` keeps the index it declares and binds nothing when that word is
    unreadable. Refused (None): no anchors (the grader refuses the slot), a
    syllable without a `widx` or with a spelling other than its token's,
    readings on more than one token, an index outside the cut, a `T<n>`
    answer on any token but the n-th, a scheme other than `v2`."""
    lx = _lex_line(lex, text)
    if _scheme_of(lx) != "v2":
        return None
    try:
        anchors, _, _ = _RESOLVE(lex, text, slot)
    except _SL.SlotUnsupported:
        return None
    if not anchors:
        return None
    found, words = set(), set()
    for reading in anchors:
        if not reading:
            return None
        for syl in reading:
            w = syl.get("widx")
            if not isinstance(w, int) or isinstance(w, bool):
                return None
            found.add(w)
            words.add(syl.get("word"))
    if len(found) != 1:
        return None
    w = found.pop()
    toks = reader_line(text, getattr(lx, "strip_parens", True), scheme="v2").tokens
    if not 0 <= w < len(toks) or words != {toks[w].text}:
        return None
    if slot.rule.locus == "any_token" and w != _SL._declared_token(slot.rule):
        return None
    return w, toks


def swap_at_slot(text, slot, new_word, scheme=None, strip_parens=None, lex=None):
    """-> `text` with the token the SLOT names replaced; `None` if it cannot
    be done without guessing. A replacement with no letter or numeral
    (`_no_word_in`) refuses before either reader-specific splice, including the
    default end slot.

    The generalisation of `swap_end_word` to the placement coordinate
    (`quality/slots.py`), and the reason it has to exist: `grade()` can flag a
    binding that is NOT at the line's end, and a loop whose only move is an
    end-word swap would answer that flag by rewriting the wrong word — the
    writer told to fix L3's opening and handed a rewrite of its ending. One
    question, two readings (doctrine 1), with the loop acting on the wrong
    one.

    THE DEFAULT SLOT IS `swap_end_word`, CALLED. Same discipline
    `slots.resolve` uses for `line_anchors`: the ordinary case is not
    reimplemented, so every existing run keeps its exact behaviour including
    the paren-stripping refusal that function documents. `lex` goes with it
    (its endpoint-occurrence check under `v2`).

    A slot naming no token in this line returns None — the loop's own "no
    move here" — rather than falling back to a token nearby.

    UNDER READER SCHEME `v2` THE SPLICE IS THE GRADER'S OWN BINDING
    (2026-10-14, BB8's slot-match acceptance at 67889851). A slot edit
    replaces exactly the reader token `slots.resolve(lex, text, slot)` binds
    (`_bound_index`: its syllables' `widx`, in the grading lexicon's cut),
    via that token's raw pieces -- half-open codepoint offsets into the
    original line. It replaced the literal first/last/n-th token before,
    while the grader skips an unreadable token to the nearest readable word:
    `(1) An' teäke ...` sung edited `1` where the grader binds `An'`, a
    margin number `... deed, _110` edited `110` where `endword` binds
    `deed`, `Meinself--und Gott.` edited `Meinself` where `head` binds
    `und`. `lex` is therefore REQUIRED under `v2` for a non-default slot:
    without it no binding is known and the swap refuses (a generic lexicon
    built here would not establish agreement with the reviser's grade).
    The grader refusing the slot, an answer on more than one token, missing
    provenance, a `T<n>` whose word is unreadable (its index is kept, never
    compacted to a neighbour), an unsupported locus (`line`), a raw span
    that holds more than word material, or a re-read line that is not the
    old one with exactly that token replaced (the candidate fused onto a
    neighbour) all refuse. `scheme` or `strip_parens`, when passed beside
    `lex`, must agree with the lexicon's own (its scheme; its aside rule
    under `v2`), else the swap refuses.

    Under `v1` `lex` and `strip_parens` are not read: the pre-batch body
    runs verbatim. A NON-DEFAULT slot there refuses a line whose regex words
    disagree with `line_tokens` -- every line whose aside holds a word. The
    DEFAULT end slot does NOT refuse every aside line: it is `swap_end_word`'s
    v1 body, which compares only the last regex word with `raw_final_token`,
    so on an echo aside that repeats the end word it splices INTO the aside
    (`I give you all my love (my love)` -> `... my love (my dove)`, while the
    grader binds the `love` outside it). That is pre-existing v1 behaviour,
    kept byte-identical for historical replay and disclosed, not repaired
    (`mcp/LYRICS_RUNTIME.md`, pre-existing items); under `v2` the swap
    refuses a kept aside's run and checks the endpoint occurrence.
    """
    if _no_word_in(new_word):
        return None
    if lex is not None and scheme is not None and (
            resolve_reader_scheme(scheme) != _scheme_of(lex)):
        return None
    if lex is not None and scheme is None:
        scheme = _scheme_of(lex)
    if _SL.is_default(slot):
        return swap_end_word(text, new_word, scheme=scheme, lex=lex)
    slot = _SL.as_slot(slot)
    if resolve_reader_scheme(scheme) == "v2":
        if lex is None:
            return None
        if (strip_parens is not None and
                bool(strip_parens) != bool(getattr(_lex_line(lex, text), "strip_parens", True))):
            return None
        if slot.rule.locus not in ("line_final_token", "line_initial_token", "any_token"):
            # `line` covers every token: "replace the word" names no one.
            return None
        bound = _bound_index(lex, text, slot)
        if bound is None:
            return None
        idx, tokens = bound
        sp = getattr(_lex_line(lex, text), "strip_parens", True)
        hit = tokens[idx]
        if not _only_word_material(text, hit.pieces):
            return None
        start, end = hit.pieces[0][0], hit.pieces[-1][1]
        cased = _cased(hit.text, new_word)
        new = text[:start] + cased + text[end:]
        # The splice is checked, not assumed: a token ending in a segment NFC
        # recomposed (`Olọ́run`: `ọ` + U+0301) has a piece that also covers
        # the trailing marks that END it, which are not in its text, and
        # replacing them fuses the candidate onto the next token. The grader
        # would then bind another word, so the move is refused unless the
        # re-read line is the old one with exactly this token replaced.
        before = [t.text for t in tokens]
        after = [t.text for t in reader_line(new, sp, scheme="v2").tokens]
        mid = [t.text for t in reader_line(cased, sp, scheme="v2").tokens]
        tail = len(before) - idx - 1
        if (after[:idx] != before[:idx] or after[idx:len(after) - tail] != mid
                or after[len(after) - tail:] != before[idx + 1:]):
            return None
        return new
    toks = list(_WORD_RE.finditer(text))
    if not toks:
        return None
    # THE TOKEN INDEX IS READ THROUGH `line_tokens`, the one definition of
    # "the words of a line" the rhyme path may use, and then matched back to
    # the RAW span so leading words, punctuation and whitespace stay
    # byte-identical — the property `swap_end_word` refuses rather than
    # loses. A disagreement between the two readings refuses here too.
    words = line_tokens(text, scheme="v1")
    if [m.group(0) for m in toks] != list(words):
        return None
    locus = slot.rule.locus
    if locus == "line_final_token":
        idx = len(toks) - 1
    elif locus == "line_initial_token":
        idx = 0
    elif locus == "any_token":
        idx = _SL._declared_token(slot.rule)
    else:
        # `line` covers every token, so "replace the word" names no single
        # one. The loop has no move for it and says so instead of picking.
        return None
    if idx is None or not 0 <= idx < len(toks):
        return None
    hit = toks[idx]
    old = hit.group(0)
    if old.isupper():
        cased = new_word.upper()
    elif old[:1].isupper():
        cased = new_word.capitalize()
    else:
        cased = new_word.lower()
    return text[:hit.start()] + cased + text[hit.end():]


#: THE MANDATORY PURSUE SET — OWNER'S STANDING ORDER, 2026-08-17, AND IT IS
#: NOT A COORDINATE. `ReviseDeclaration.pursue` can ADD codes; nothing can
#: remove these. The order, verbatim in intent: enforcement must be
#: "mandatory, unskippable — the system passes through grading and revision
#: until nothing it can act on is left standing, no exceptions." The history
#: that earned it: `--pursue` was built as an opt-in flag, the operator ran
#: the loop without it, and a draft whose EVERY rhyme pair was the most
#: predictable answer in its own field was reported SUCCESS. An enforcement
#: that depends on the operator remembering a flag is prose one level up —
#: the exact failure doctrine 48 names — so the set lives here, in the loop,
#: below every invocation. Success while one of these stands is UNREPORTABLE:
#: the loop keeps asking until the finding clears, or it stops loudly with
#: the line named in `unresolved_pursued` and the CLI exits nonzero.
#:
#: `MODAL_RHYME` is a member because it is the per-LINE laziness finding
#: with a built candidate field (doctrine 9's own machinery). ~~the
#: whole-draft `PREDICTABLE_RHYME` fraction empties as a consequence of
#: clearing it and cannot be pursued per-line (it names no line)~~ —
#: SUPERSEDED 2026-08-23, owner ruling, and BOTH clauses were half-true.
#: The overlap is real but not containment: the modal head is a FREQUENCY
#: rank over the field and predictability is a probability over the pair,
#: so a pair can sit above 0.90 predictability with neither word in the
#: other's modal head — clearing every MODAL_RHYME does not empty the
#: fraction. And "it names no line" was a fact about the AGGREGATION, not
#: the measurement: `_predictability` returns (i, j, value) per pair and
#: `SlopFloor.check` threw the lines away. It keeps them now (the
#: CLICHE_PAIR/SHARED_SUFFIX pattern), the finding lands per-line through
#: `inspect()`'s existing locations routing, `PREDICTABLE_RHYME` has been in
#: `RHYME_FINDINGS` since 2026-08-15 so `brief()` hands those lines a
#: candidate field with the modal head marked FORBIDDEN — and the member
#: below makes the loop hold them open. `verify()` is untouched: pursuing
#: changes what the loop ASKS FOR, never what it rejects, and this finding
#: fires only where a measured profile declared its threshold, so a draft
#: inside the band is asked nothing.
#: EMPTIED 2026-10-04 by the owner's ruling: these four codes no longer hold
#: a line open and no longer move an exit code. They are still graded and
#: reported as notes. Was ~~frozenset({"MODAL_RHYME", "HOMEOTELEUTON",
#: "PREDICTABLE_RHYME", "SHARED_SUFFIX"})~~ — on a 104-line pasted song
#: (2026-10-03) the loop took 13 revise calls and 37 recorded answers, kept
#: reopening the same rhyme pairs (L56/L74, L61/L77: fixing one side reopened
#: the other) and stopped on the record cap unfinished; with the set empty and
#: the cap raised, the same draft finished at exit 0 after three answers.
MANDATORY_PURSUE = frozenset()
#: `SHARED_SUFFIX` JOINED 2026-08-23 (`MISSING.md` M-85, owner's ruling to
#: promote it out of disclosed-only). `gate_census` had it as a
#: PROMOTE_CANDIDATE on an argument that is doctrine 1's own: it names THE SAME
#: SONIC EVENT `HOMEOTELEUTON` names — its message says "(homeoteleuton)" in as
#: many words — and that one has been gated through this set since the ban went
#: unskippable, while this one was silent. One repository, two answers about
#: one event.
#:
#: PURSUED AND NOT PROMOTED TO A FLAG, and the tree already paid to learn why.
#: CLAUDE.md on `MODAL_RHYME`: *"re-typing MODAL_RHYME as a flag was wrong
#: twice over: doctrine 7 says a floor may not order the region it already
#: passed and a pair that RHYMES is inside that region, and verify() gates on
#: flags, so a promoted note would begin REJECTING revisions for introducing
#: one — the exact regression new_flags was split out to end."* A shared-suffix
#: pair rhymes, so it sits inside the permitted region on the identical
#: argument. A flag would also make `floor.py`'s own user-facing sentence
#: false — it tells a reader, twice, that *"RADIF_LICENSED and SHARED_SUFFIX
#: are notes at every length"* — and pursuing keeps that true.
#:
#: SO IT CHANGES WHAT THE LOOP ASKS FOR AND NEVER WHAT IT REJECTS: `verify()`
#: is untouched, and this is a GATE by `gate_census`'s own mechanism 2 (a line
#: held open on a pursued note, the CLI exiting nonzero if it stands). The
#: finding already carries its `locations`, so the loop has lines to hold.


# These are text-dependent required checks with no verdict yet. Ask the
# writer for a readable replacement; do not call the unknown text a defect
# or invent a pronunciation. Missing calibration/grid declarations cannot
# be repaired by rewriting lyrics and therefore do not enter this set.
REPAIRABLE_UNJUDGED = frozenset({"SCHEME_UNREADABLE", "PROMINENCE_UNDECIDED"})


def _unjudged_on(brief):
    """Unknown checks this line can change, rather than its readable mate."""
    return any(f.code in REPAIRABLE_UNJUDGED and
               (not f.subject or f.subject[0] not in (
                   "unreadable_anchor", "unanchored_member") or
                brief.line_no in f.subject[1:]) for f in brief.findings)


def _open_lines(briefs, pursue=frozenset()):
    """-> the briefs this loop still has work on. ONE definition, because the
    SUCCESS test and the ROUND_LIMIT tally must not be able to disagree about
    what "unresolved" means — they were two copies of the same comprehension
    and this is what a coordinate added to one of them would have missed.

    A FLAG ALWAYS COUNTS. A NOTE COUNTS ONLY IF ITS CODE WAS DECLARED in
    `ReviseDeclaration.pursue`, which is empty by default — see that field for
    why `MODAL_RHYME` is pursued rather than re-typed as a flag, and why
    pursuing changes what the loop ASKS for and never what `verify()` rejects.
    """
    return [b for b in briefs
            if any(f.severity == "flag" or f.code in pursue
                   for f in b.findings) or _unjudged_on(b)]


def _open_by_rule(briefs, pursue=frozenset()):
    """-> (flagged, pursued), the two rules `_open_lines` unions, kept apart.

    `_open_lines` answers ONE question — has this loop still got work here —
    and that union is the right object for a stop condition. It is the wrong
    object for a REPORT: `LoopResult.unresolved`'s own field comment read
    "still carrying a flag finding at stop", which is FALSE for every line
    held open by a pursued NOTE, and `--pursue` exists precisely to hold lines
    open that carry no flag at all. So a `NO_PROGRESS` could not say which
    rule kept it going (`BACKLOG.md` §4.8, found by the defect-D audit; same
    shape as `forbidden_modal`, one module over).

    THE TWO LISTS OVERLAP AND MUST NEVER BE SUMMED (doctrine 79/91). A line
    carrying a `SCHEME_VIOLATION` flag AND a pursued `MODAL_RHYME` note is in
    both, so `len(flagged) + len(pursued)` counts it twice and is not
    `len(unresolved)`. The union stays the authority on how many lines are
    open; these two say WHY, per line.
    """
    flagged = [b for b in briefs
               if any(f.severity == "flag" for f in b.findings)]
    pursued = [b for b in briefs
               if any(f.severity != "flag" and f.code in pursue
                      for f in b.findings)]
    return flagged, pursued


def _flagged_line_nos(briefs):
    """-> sorted line numbers of the briefs carrying a FLAG: the first list
    `_open_by_rule` returns. Told to a proposer's `pass_opened` hook; a
    finished record reads `LoopResult.unresolved_flagged` instead."""
    return sorted({b.line_no for b in _open_by_rule(briefs)[0]})


def default_propose(brief, lines, attempt, reasons=None, whole=(), *, scheme=None,
                    strip_parens=True, lex=None):
    """-> a replacement line for `brief.line_no`, or `None` to give up.

    The MECHANICAL stub tier 1 ships with: walk `brief.candidates`, one per
    attempt. Since 2026-10-27 (D6 on #519) a brief carries no candidates, so
    on a brief from `Reviser.brief` this stub declines at once: the system
    does not choose the writer's words. A caller (a test) that fills
    `candidates` itself still gets the splice. `reasons` (the previous attempt's rejection, `None` on
    the first try) and `whole` (the draft-level findings `verify()` grades
    this proposal against — see the module docstring) are both accepted and
    both ignored here. A proposer that actually WRITES would read them; this
    one only proves the loop calls it correctly, and ignoring an argument in
    a stub is not the same as the loop declining to pass it.
    """
    if attempt >= len(brief.candidates):
        return None
    # AT THE BRIEF'S OWN BINDING SITE since 2026-08-23. `brief.slot` is None
    # for every line that binds at its end, and `swap_at_slot` calls
    # `swap_end_word` for those, so this is the same splice it has always
    # been on every draft written before the coordinate existed. Where a
    # slot IS declared, splicing the end word would answer a flag about the
    # line's HEAD by rewriting its ending — the stub proving the loop's
    # control flow would be proving it against the wrong word.
    # `scheme`/`strip_parens` are the grading lexicon's cut and `lex` the
    # grading lexicon itself (`revise_loop` binds all three from its
    # reviser), so a slot is spliced on the occurrence the grader binds.
    return swap_at_slot(brief.text, brief.slot or brief.line_no,
                        brief.candidates[attempt], scheme=scheme,
                        strip_parens=strip_parens, lex=lex)


def default_propose_group(group_brief, *, scheme=None, strip_parens=True, lex=None):
    """-> one replacement line per member of the group, or `None`.

    Tier 2's stub, the same mechanism `default_propose` is for tier 1: one
    word spliced on each line of the group. The return is a tuple ordered by
    `group_brief.members` — the MANDATE'S own order, never pivot-first — so
    a proposer never has to work out which index the pivot occupies before it
    can answer, and the loop never has to state that order twice.

    AT EACH MEMBER'S OWN BINDING SLOT, which is a repair this stub needed
    from the day placement became a coordinate. `default_propose_pair`, the
    two-line predecessor, called `swap_end_word` on both lines
    unconditionally — so a group binding at a line's HEAD was answered by
    rewriting its ENDING, the identical defect `swap_at_slot` was written to
    close for tier 1 and which stayed live here because the two stubs were
    repaired a lot apart. It is invisible on any end-bound group, which is
    every group anyone wrote before `Mandate.loci` existed, and that is
    exactly why it survived.

    It reads only `members`, each member's text, its proposed word and its
    slot, and ignores every other field, so the SEARCH this stub drives is
    byte-identical to what it drove as a pair wherever the group has two
    end-bound members. Every other field is there for a proposer that WRITES
    rather than splices.
    """
    out = []
    for m in group_brief.members:
        prop = group_brief.proposal_for(m)
        if prop is None:
            return None
        text, word, slot = prop
        new = swap_at_slot(text, m if slot is None else slot, word, scheme=scheme,
                           strip_parens=strip_parens, lex=lex)
        if new is None:
            return None
        out.append(new)
    return tuple(out)


@dataclass
class AnchorSlot:
    """ONE non-pivot member of the group a joint backtrack is rewriting.

    The pivot is asked for a word that answers its OTHER groups; every other
    member of the shared group then has to move to match it, and each of them
    is a line with obligations of its own. This carries what a writer needs
    about ONE of them and nothing about the others, so a group of nine is
    nine of these rather than one field holding nine of everything.

    `word` IS THE PROPOSAL. The status quo is `text`'s own final token, read
    the one way this project reads an end word — the same reading
    `GroupBrief` documents for the pivot, and the same one
    `quality/propose.py` printed backwards for every real run until
    2026-08-14.

    `offered` is the COMPLETE field `word` was drawn from, in
    `joint_field`'s own ranking with the modal head already excluded
    (doctrine 9). `calls` is every call word this member must STILL answer
    from groups OTHER than the one being rewritten — empty is the ordinary
    case, a member in one group only, and is not a disclosure gap. `slot` is
    where this member BINDS inside the group being rewritten, read from
    `Mandate.slot_of`, so a head-bound member is asked for its head.
    """
    line_no: int
    text: str
    word: str
    offered: tuple
    calls: tuple = ()
    slot: object = None
    #: THE ONE-MOVE MENU (LOOP_REDESIGN.md §2.4, §2.8 G; 2026-10-02): the
    #: words this member could bind on at its place while every other line
    #: keeps its words — `Reviser.member_place_field`, i.e. a line question's
    #: own offer. None when it was not computed (the group-first path, where
    #: the pivot's field was already empty), a tuple (possibly empty) when it
    #: was.
    one_move: object = None
    #: THE RULE OF EACH GROUP BEHIND `calls` THAT DECLARES ONE, as printable
    #: rows (`quality.revise.declared_rule_rows`), in the order of `calls`.
    #: `calls` gives the words this member must still answer and not the
    #: rule each is graded by, so a group question said "must also answer:
    #: 'word'" over a group held to its own type's rule: the weakness of bug
    #: hunt finding 2, on the one block that fix did not reach (2026-11-22).
    #: Empty when none of those groups declares a rule.
    call_rules: tuple = ()


@dataclass
class GroupBrief:
    """What a TIER-2 writer is asked to do: a WHOLE rhyme group, at once.

    The tier-1 counterpart is `quality/revise.py`'s `Brief`, and this is
    deliberately NOT one. A `Brief` is per-LINE — one line, its findings, its
    candidate field — and a backtrack is a statement about a GROUP: offer
    to move its members together. An empty bounded pool does not prove that
    the pivot cannot improve on its own (M-256).

    ~~`PairBrief`, and TWO coupled lines.~~ **SUPERSEDED 2026-08-24, AND THE
    PAIR WAS THE WHOLE LIMITATION (`MISSING.md` M-105).** This tier was
    bounded to groups of exactly two on the argument, written into its own
    module docstring, that "a group of three or more would mean rewriting the
    whole group at once to keep its members mutually rhyming, which is a
    bigger and structurally different move". The first half is true and the
    second is false: rewriting the whole group at once is what this does now,
    and it is the SAME move with one more member, not a different one.
    MEASURED over 300 plans before the widening — 7,641 declared groups, of
    which **3,177 (41.6%) have three or more members**, carrying **28,912 of
    the 33,376 mandated pairs (86.6%)**. Tier 2 refused every one of them and
    said so; the loop's only backtrack could not reach the population the
    planner spends most of its declarations on. The bound was written when a
    group came from an RGS partition and was mostly a pair, and it stopped
    being true when placement drawing (M-71/M-80) started emitting overlapping
    covers with a median of 26 groups a song.

    WHAT IS BEING ASKED, in the fields' own terms. The pivot
    (`pivot_line_no`/`pivot_text`) is in more than one mandated group and
    `joint_field` has already searched the COMPLETE pool and found nothing
    that answers all of them at once — that is `brief.joint_conflict`, and it
    is why this is tier 2 and not another tier-1 retry. So the loop proposes
    to move every OTHER member of one of those groups: with the anchors on
    their proposed words, the pivot's conjunction is satisfiable again and
    `pivot_word` satisfies it. Every line must scan as writing; the words are
    what makes the mandate hold.

    `pivot_word` IS THE PROPOSAL, NOT THE STATUS QUO — the word currently at
    the end of the pivot is `pivot_text`'s own last token. A proposer is free
    to return lines ending elsewhere; `verify()` re-derives the true finding
    set either way and rejects a group that does not actually hold.

    THE OFFERED FIELDS ARE ORDERED, AND SAYING SO IS THE HONEST HALF. The
    loop assembles its own proposal so that it is a CLIQUE BY CONSTRUCTION:
    the pivot's word answers the pivot's other groups, the first anchor's
    field is searched against that word, the second anchor's against both,
    and so on — `joint_field`'s intersection semantics doing the work at each
    step, which is why no post-hoc mutual-rhyme check is needed on what this
    loop itself puts forward. A WRITER reaching past the loop's own pick into
    `anchors[i].offered` is picking from a field computed against every
    member BEFORE i and none after, so two late members can be offered words
    that answer the pivot and not each other. That is disclosed rather than
    silently relied on, and it is not a hole: `verify()` grades the whole
    group and rejects such a pick with a named reason, which reaches the next
    attempt through `reasons`.

    `label`/`members` are the group being rewritten, `members` in the
    mandate's own order and INCLUDING the pivot — which is what
    `propose_group`'s return is ordered by. `brief` is the pivot's own
    `Brief` (its findings, `must_answer`, `joint_conflict` and
    `field_declaration` — the coordinates the empty intersection is a fact
    ABOUT, doctrine 58); `lines` is the whole draft as a snapshot tuple;
    `attempt` is the 0-based index of this proposal within this pivot's
    tier-2 search this round, counting every call including the ones a
    proposer refused, exactly as tier 1's does; `reasons` is `verify()`'s
    rejection of the PREVIOUS attempt (`None` on the first); `whole` is
    `inspect()`'s whole-draft findings — the half no `Brief` can carry and
    `verify()` grades this group against anyway.

    `reasons` and `whole` default the way `LoopResult`'s disclosure fields
    do, and for the same reason: a `GroupBrief` built by hand in a test is
    still a legal one, and the defaults are what a first attempt on a
    clean-at-the-draft-level song actually gets.

    NO `__str__` HERE ON PURPOSE. Rendering one for a human is another
    cell's file (`quality/propose.py`); two renderings of one object is what
    doctrine 1 forbids, and a dataclass's own repr is enough to debug the
    loop with.
    """
    pivot_line_no: int
    pivot_text: str
    pivot_word: str
    pivot_offered: tuple
    anchors: tuple               # AnchorSlot, one per NON-pivot member
    label: str
    members: tuple               # the whole group, pivot included
    brief: object                # the pivot's own `quality.revise.Brief`
    lines: tuple                 # the whole draft, this attempt's snapshot
    attempt: int
    reasons: tuple = None        # the PREVIOUS attempt's rejection, or why
    #                              it never reached the grader (`_NotGraded`)
    whole: tuple = ()            # `inspect()`'s whole-draft findings
    #: WHERE THE PIVOT BINDS inside the group being rewritten, from
    #: `Mandate.slot_of`. `None` is the default slot — the end of the line —
    #: and is what every mandate written before `Mandate.loci` means.
    pivot_slot: object = None
    #: THE LAST ROUND'S REJECTION OF THIS GROUP (M-253, 2026-09-06): a dict
    #: `{"round", "text", "reasons"}` from the recording proposer's own
    #: record, or None. `reasons` carries a rejection INSIDE a round; with
    #: one group question per line per round (the connector's budget) there
    #: is no re-ask inside the round, so without this the same group was
    #: asked again next round with the grader's reasons said nowhere —
    #: the shape M-236 closed for a line, open here until this field.
    prior: object = None
    whole_repair: bool = False
    mandate_description: str = ""
    #: WHICH PATH ASKED THIS GROUP (LOOP_REDESIGN.md §2.4, C13): "escalation"
    #: after the pivot's own line question failed, "group_first" when the
    #: pivot's field was empty and the group was asked before any line
    #: question. The prompt's rule-3 sentence and its menus differ by path.
    path: str = ""
    #: On the escalation path, the pivot's own line-question lists, as
    #: materialized on this draft (S10): what the grader enforces now.
    pivot_line_offered: tuple = ()
    pivot_line_forbidden: tuple = ()
    #: "L<n>'s line question (attempt k, round r)" when that question was
    #: asked on this same draft, else "" (S10).
    pivot_line_question: str = ""
    #: The grader's reasons for rejecting the answer to that line question,
    #: verbatim, and () when no answer to it was rejected. The group question
    #: quotes them (bug hunt 2026-11-20, finding 5).
    pivot_line_reasons: tuple = ()
    #: True when those reasons are not the grader's: the reply to the line
    #: question never reached it (it could not be read, or was not one line),
    #: and the reasons are the reader's own notice. The group question then
    #: says that, and not that the answer was rejected (the review of the bug
    #: hunt's fixes, 2026-11-23).
    pivot_line_unread: bool = False
    #: On the question that repairs the declared requirements together
    #: (`whole_repair`): the rule every group that declares one is graded
    #: by, as printable rows in group order (`declared_rule_rows`). The
    #: mandate description lists each group's lines and no rule (bug hunt
    #: 2026-11-20, finding 2). Every other group question reads its group's
    #: rule off `brief.group_rules`.
    rule_rows: tuple = ()

    def proposal_for(self, line_no):
        """-> (text, proposed word, slot) for one member, or `None`.

        THE ONE PLACE THE PIVOT/ANCHOR SPLIT IS RESOLVED. A proposer answers
        in `members` order and does not care which index the pivot sits at;
        without this every caller would re-derive that split, and a stub that
        got it backwards would splice the pivot's word onto an anchor with no
        error anywhere (doctrine 1).
        """
        if self.whole_repair and line_no in self.members:
            return self.lines[line_no - 1], "", None
        if line_no == self.pivot_line_no:
            return self.pivot_text, self.pivot_word, self.pivot_slot
        for a in self.anchors:
            if a.line_no == line_no:
                return a.text, a.word, a.slot
        return None


@dataclass
class LineAttempt:
    """One line's outcome for one round — accepted or not, and why."""
    line_no: int
    tier: int                    # 1 (word swap) or 2 (backtrack)
    accepted: bool
    tried: int                   # candidates or pairs actually attempted
    reason: str
    touched: tuple = ()          # line number(s) actually changed
    #: False when this tier put NOTHING to a proposer AND refused for no
    #: stated reason — tier 2 walked an empty pivot field, or every walk
    #: broke before a `GroupBrief` was built (`MISSING.md` M-185). A pinned
    #: or starved refusal is a stated reason and stays `asked=True`: the
    #: tier answered, and the answer was "no legal move". The loop reads
    #: this to fall through to tier 1 in the same round, so a line never
    #: reaches NO_PROGRESS without a proposer having been consulted.
    asked: bool = True
    #: The grader's reasons for the LAST answer this tier rejected, verbatim,
    #: and () when it rejected none. `reason` is one sentence for the report;
    #: this is the list a following question quotes (bug hunt 2026-11-20,
    #: finding 5: the group question asked right after a rejected line answer
    #: said nothing had been rejected). Read where the attempt is made and
    #: not saved with a held run's position: a resumed run asks the line
    #: again from the journal and gets the same reasons.
    rejected: tuple = ()
    #: True when `rejected` is NOT the grader's: the last reply never reached
    #: it (`_unread`, `_not_one_line`), and `rejected` holds the reader's own
    #: notice. The field above was filled with that notice and the question
    #: that quoted it called it the grader's rejection (the review of the bug
    #: hunt's fixes, 2026-11-23).
    rejected_unread: bool = False


@dataclass
class RoundResult:
    round_no: int
    attempts: list = field(default_factory=list)     # [LineAttempt]
    fixed_lines: list = field(default_factory=list)   # sorted, this round
    #: Line numbers this round OPENED and never asked about, because an
    #: EARLIER fix in the same round closed them. Added 2026-08-16 with the
    #: per-line re-brief.
    #:
    #: NOT A `LineAttempt`, and that is the whole reason it is a second list:
    #: no attempt was made, so a record with `accepted=False` would be a
    #: failure that never happened, and `len(attempts)` would stop counting
    #: attempts (doctrine 79 — two kinds, never summed into one container).
    resolved_elsewhere: list = field(default_factory=list)


@dataclass
class LoopResult:
    """-> from `revise_loop`. `stop_reason` is one of "success",
    "no_progress", "round_limit", "whole_draft_unresolved", "uncertified".
    The last two were added after the original three-value contract.
    Exhausted text-dependent unknown repairs remain "no_progress" or
    "round_limit" with coverage uncertified and explicit unjudged targets.

    THE FIELDS BELOW `unresolved` ARE THE DISCLOSURE, and they are metadata
    about the CALL, not verdicts about the draft: which optional grading
    layers were asked at all, the three pair counts doctrine 79 says are
    never one number, and the whole-draft findings the per-line stop
    condition is structurally unable to see (this module's own docstring,
    "THE STOP CONDITIONS ARE PER-LINE SCOPED"). They default to the values a
    run that asked nothing optional would produce, so a `LoopResult` built by
    hand in a test is still a legal one.
    """
    stop_reason: str
    lines: list
    rounds: list          # [RoundResult]
    #: [Brief] — the lines this loop still has work on at the stop point.
    #:
    #: ~~still carrying a flag finding at stop~~ — STRUCK 2026-08-16. That
    #: was FALSE for every line held open by a PURSUED NOTE, and `--pursue`
    #: exists precisely to hold open lines carrying no flag at all
    #: (`ReviseDeclaration.pursue`, and `MODAL_RHYME` is the case it was
    #: built for). One list, two rules, and the comment named one.
    #: `unresolved_flagged`/`unresolved_pursued` below say which; this stays
    #: the UNION, because that is the question a stop condition asks.
    unresolved: list
    #: `Reviser.inspect`'s OWN key, read out rather than recomputed here from
    #: `blueprint is not None` — one definition of "was meter asked", so this
    #: module cannot come to disagree with the module it drives (doctrine 1).
    blueprint_declared: bool = False
    #: meter's slot questions are ANSWERED with one and REFUSED without one;
    #: `quality/fit.py` has no default subdivision and must not acquire one.
    subdivision_declared: bool = False
    #: the comparator every score in this run was read under (`None` = the
    #: declared default). Doctrine 45: a checker that silently picks one is
    #: making a claim it never states.
    profile: object = None
    #: WHY each unresolved line is open, as the two rules `unresolved` unions
    #: — a FLAG, or a NOTE whose code the caller DECLARED in
    #: `ReviseDeclaration.pursue`. Added 2026-08-16 with the strike above.
    #:
    #: THEY OVERLAP AND ARE NEVER SUMMED (doctrine 79/91): a line carrying a
    #: `SCHEME_VIOLATION` and a pursued `MODAL_RHYME` is in both, so
    #: `len(flagged) + len(pursued)` double-counts it and is not
    #: `len(unresolved)`. The union remains the count of open lines.
    #:
    #: `pursued` is EMPTY on every run that did not declare `pursue`, which
    #: is the default — so a reader who sees it non-empty knows a note is
    #: holding the loop open, which was previously unsayable.
    unresolved_flagged: list = field(default_factory=list)
    unresolved_pursued: list = field(default_factory=list)
    #: Text-dependent required checks awaiting a verdict, not lyric defects.
    unresolved_unjudged: list = field(default_factory=list)
    #: [Finding] — `inspect()`'s whole-draft half at the stop point. NOT
    #: reachable from `unresolved`, which holds `Brief`s and therefore only
    #: ever holds per-LINE findings.
    whole: list = field(default_factory=list)
    #: doctrine 79, three counts, never summed: a refusal (an end word the
    #: harness could not read) is not a judged pair that came back clean.
    pairs_mandated: int = 0
    pairs_judged: int = 0
    pairs_refused: int = 0
    #: WHICH DRAFT WAS HANDED IN — count and `draft_fingerprint` of the lines
    #: as `revise_loop` received them. This loop is the one caller that
    #: CHANGES the draft, so `lines` above identifies only what came OUT;
    #: without these two fields no reader of the result can say what went in,
    #: and a wrong same-length input produces a plausible result naming
    #: nothing (the collisions-69 misattribution — see
    #: `quality.revise.draft_fingerprint`). Defaults keep a hand-built
    #: `LoopResult` legal, and `disclosure()` prints the absence AS an
    #: absence rather than inventing an identity (doctrine 20).
    input_n: int = 0
    input_fingerprint: str = ""
    coverage: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)

    @property
    def coverage_certified(self):
        """Every declared pair was judged; separate from writing defects."""
        return self.coverage.get("certified", self.pairs_refused == 0)

    @property
    def whole_flags(self):
        """The whole-draft findings that are FLAGS — the ones `stop_reason`
        above was never able to see. ~~`LEXICAL_MONOTONY`, `FUNCTION_WORD_HEAVY`,
        `HOOK_ABSENT` are the only three codes that can appear here.~~ SIX
        since 2026-08-25 (repinned 2026-09-02, M-186's verification): those
        three, `HOOK_DOES_NOT_RECUR` and `TITLE_NOT_IN_HOOK` (M-84/M-86) and
        `STACKED_DRAFT` (M-110). The set is whatever `inspect()` emits at
        flag severity with no line; this list is a record, not a filter."""
        return [f for f in self.whole if f.severity == "flag"]

    def disclosure(self):
        """-> [str]. What was ASKED and what the stop condition could not see.

        Printed by `__str__` on every run, in both directions, for the reason
        `Reviser.inspect`'s `blueprint_declared` key exists: silence about an
        opt-in layer reads exactly like that layer having been checked and
        found clean, and the caller who most needs to know is the one reading
        the result without the call site in view.
        """
        out = []
        # THE DRAFT, BOTH ENDS, FIRST — the loop is the one caller that
        # transforms its input, so its result must identify what went in AND
        # what came out or neither figure below can be tied to a text. The
        # `(UNCHANGED)` marker is load-bearing: a loop that emitted its input
        # verbatim is a fact a reader wants at a glance, and comparing two
        # 12-hex strings by eye is exactly the step that gets skipped.
        fp_out = draft_fingerprint(self.lines)
        if self.input_fingerprint:
            out.append(f"  DRAFT: handed in {self.input_n} line(s), md5 "
                       f"{self.input_fingerprint} — emitted "
                       f"{len(self.lines)} line(s), md5 {fp_out}"
                       + (" (UNCHANGED)"
                          if fp_out == self.input_fingerprint else ""))
        else:
            # A hand-built result (tests do this; the dataclass docstring
            # licenses it) recorded no input. Say so — an absent identity
            # printed as nothing would read exactly like the pre-2026-08-16
            # reports this line exists to end.
            out.append(f"  DRAFT: emitted {len(self.lines)} line(s), md5 "
                       f"{fp_out} — input NOT RECORDED (result built "
                       f"without one; `revise_loop` always records it)")
        if self.blueprint_declared:
            out.append("  LAYERS: rhyme, slop floor, declared returns, AND "
                      "meter + song-function (blueprint declared"
                      + (", subdivision declared)" if self.subdivision_declared
                         else ", NO SUBDIVISION DECLARED — meter's slot "
                              "questions refuse rather than assume one)"))
        else:
            out.append("  LAYERS: rhyme, slop floor and declared returns "
                      "ONLY. NO BLUEPRINT — meter and song-function were NOT "
                      "ASKED, which is not the same as their being clean "
                      "(doctrine 20: a refusal is not a pass)")
        prof = ("declared default" if self.profile is None
                else repr(self.profile))
        out.append(f"  COMPARATOR: profile={prof}")
        out.append(f"  PAIRS: mandated {self.pairs_mandated}, judged "
                  f"{self.pairs_judged}, refused {self.pairs_refused} — three "
                  f"counts, never summed (doctrine 79)")
        if not self.coverage_certified:
            out.append("  COVERAGE UNCERTIFIED: declared obligations remain "
                       "unjudged; this is not an artistic violation")
        if self.whole_flags:
            out.append("  WHOLE-DRAFT REQUIREMENTS UNRESOLVED: " +
                       ", ".join(f.code for f in self.whole_flags))
            out.append("    These required checks remain open after the configured "
                       "repair budget. A whole-draft writer can repair them; "
                       "this result is not successful completion.")
        return out

    def __str__(self):
        out = [f"revise_loop: {self.stop_reason.upper()} after "
              f"{len(self.rounds)} round(s)"]
        for r in self.rounds:
            fixed = ", ".join(f"L{n}" for n in r.fixed_lines) or "none"
            out.append(f"  round {r.round_no}: fixed {fixed}")
            for a in r.attempts:
                mark = "OK" if a.accepted else "--"
                out.append(f"    [{mark}] L{a.line_no} tier{a.tier} "
                          f"({a.tried} tried): {a.reason}")
            # NOT FOLDED INTO THE ATTEMPT LIST ABOVE. A line closed by an
            # earlier fix in the same round was never asked about, so it is
            # neither an accepted attempt nor a failed one, and printing it
            # as `[--]` would report a dead end that never happened.
            if r.resolved_elsewhere:
                out.append(
                    "    [==] "
                    + ", ".join(f"L{n}" for n in r.resolved_elsewhere)
                    + " — opened this round and NOT asked about: an earlier "
                      "fix in the same round closed them (re-briefed against "
                      "the current draft, not the round's opening snapshot)")
        if self.unresolved:
            # WHICH RULE HOLDS EACH LINE OPEN — 2026-08-16. This printed a
            # bare line list under a field whose own comment said "still
            # carrying a flag", and a line held open by a PURSUED NOTE
            # carries none. A reader could not tell a draft the loop failed
            # to repair from one the caller asked it to keep polishing.
            # `flag`/`note` per line, and NOT two totals: the two rules
            # OVERLAP, so summing them double-counts a line carrying both
            # (doctrine 79/91).
            _fl = {b.line_no for b in self.unresolved_flagged}
            _pu = {b.line_no for b in self.unresolved_pursued}
            _uj = {b.line_no for b in self.unresolved_unjudged}

            def _why(n):
                bits = (["flag"] if n in _fl else []) + (["pursued note"]
                                                         if n in _pu else [])
                if n in _uj:
                    bits.append("unjudged required check")
                return "+".join(bits) or "?"
            out.append(f"  unresolved: "
                      + ", ".join(f"L{b.line_no} ({_why(b.line_no)})"
                                  for b in self.unresolved))
        out.extend(self.disclosure())
        return "\n".join(out)


def _close(reviser, stop_reason, lines, rounds, unresolved, mandate,
           blueprint, subdivision, assume, profile, input_n=0, input_fp="",
           pursue=frozenset()):
    """Build the `LoopResult`, and take the disclosure off `inspect()` on the
    way out. Called at all three stop conditions and nowhere else.

    `input_n`/`input_fp` are the ENTRY draft's identity, captured by
    `revise_loop` before its first round — by the time any stop condition
    fires, `lines` has been rebound round by round and the input is gone
    from every local. They default to the not-recorded state only so this
    function's contract matches `LoopResult`'s; `revise_loop` always passes
    them.

    ONE extra `inspect()` per RUN — not per round, not per line — on the
    final draft, at the moment the loop is already holding it. What it reads
    (`blueprint_declared`, the whole-draft finding list, `grade`'s three
    counts) is exactly what `quality/revise.py` already mints and this module
    was throwing away: the loop calls `brief()`, which calls `inspect()` and
    keeps only the `per_line` half. This is deliberately a READ of that
    module's own keys rather than a second computation of the same facts —
    a locally recomputed `blueprint is not None` would be a second definition
    that can drift (doctrine 1), and the three pair counts recomputed here
    would be a second grader.

    THE COST IS BOUNDED BY THE CALL THAT PRECEDES IT, and it was MEASURED
    rather than assumed: every stop condition is reached immediately after
    `brief(lines, ...)` on these same lines, so `Reviser._matrix_cache` and
    `_field_cache` are already holding this exact draft. On the four-line
    fixture this suite uses, a second `inspect()` straight after the first
    costs 0.1s against the first one's 43.6s — 0.2% of a 75s run. The one
    case where that does not hold is NO_PROGRESS after a round with several
    rejected proposals: `verify()` inserts each `after` draft into the
    8-entry matrix cache, so the entry for THESE lines can be evicted and the
    pairwise matrix recomputed. That is O(n^2) `best_score` calls on a draft
    of a few lines, not a rebuild of the candidate field, which is where a
    run's time actually goes.
    """
    found = reviser.inspect(lines, mandate, profile=profile,
                            blueprint=blueprint, subdivision=subdivision,
                            assume=assume)
    g = found["grade"]
    # WHICH RULE HOLDS EACH OPEN LINE, derived HERE from the union this
    # function was handed rather than recomputed at three call sites — one
    # definition, so the report and the stop condition cannot disagree about
    # what "unresolved" contains (doctrine 1, the argument `_open_lines`
    # itself was written for).
    _flagged, _pursued = _open_by_rule(unresolved, pursue)
    if (stop_reason in {"success", "no_progress"} and not (_flagged or _pursued)
            and any(f.severity == "flag" for f in found["whole"])):
        stop_reason = "whole_draft_unresolved"
    if stop_reason == "success" and not found.get("coverage", {}).get("certified", not g["pairs_refused"]):
        stop_reason = "uncertified"
    return LoopResult(
        stop_reason, lines, rounds, unresolved,
        unresolved_flagged=_flagged,
        unresolved_pursued=_pursued,
        unresolved_unjudged=[b for b in unresolved if _unjudged_on(b)],
        blueprint_declared=found["blueprint_declared"],
        subdivision_declared=subdivision is not None,
        profile=profile,
        whole=list(found["whole"]),
        pairs_mandated=g["pairs_mandated"],
        pairs_judged=g["pairs_judged"],
        pairs_refused=g["pairs_refused"],
        input_n=input_n,
        input_fingerprint=input_fp,
        coverage=found.get("coverage", {}),
        findings=[f for fs in found["per_line"].values() for f in fs] + list(found["whole"]))


def _notify_verified(proposer, before, after, members, verdict, round_no):
    """Report an actual verifier decision; application is a later checkpoint.

    A stored provider answer, a declined question, or an unvisited batch
    member never reaches this hook. Recording writers bind the decision to
    the exact question and candidate they just returned.
    """
    record = getattr(proposer, "verified", None)
    if record is not None:
        record(list(before), list(after), tuple(members), verdict, round_no)


def apply_candidate(reviser, lines, mandate, line_no, candidate):
    """-> `(after, targets)`: the draft with one answer applied, and the set
    of line numbers that answer MOVED.

    THE ONE DEFINITION OF WHAT A ONE-LINE ANSWER CHANGES, and it is more than
    the line. A RETURN IS A CLASS, AND REVISING ONE MEMBER OF IT IS REFUSING
    TO REVISE (`MISSING.md` M-201, owner's ruling 2026-09-02, found by the
    first clean end-to-end run). A `REQUIRE_RETURN` group says these lines ARE
    the same line; moving one and not its mates breaks the return, which rule
    2 then rejects — so the loop was ASKING a question whose every answer is
    refused, and spending the line's whole attempt budget doing it. On seed
    275 that was 10 of 19 lines. The move is the one M-105 already made at
    tier 2 when it stopped revising a PAIR and started revising the whole
    group: a set of lines that must move together is revised together, in one
    proposal, and every member is TARGETED so rule 2 admits what it asked for.

    EXTRACTED 2026-09-19 (M-302) SO A SECOND CALLER CANNOT DISAGREE WITH THE
    LOOP ABOUT IT. `tryline` answers "would this line be accepted?" ahead of a
    grading cycle, and a pre-flight that mirrored returns differently from the
    loop would confidently answer about a draft the loop never builds — the
    exact shape of defect doctrine 1 is about. One definition, two callers.
    """
    m = (mandate if hasattr(mandate, "return_of")
         else reviser.mandate(lines, mandate))
    ret = m.return_of(line_no)
    targets = (set(ret.lines) if ret is not None and ret.verbatim is True
               else {line_no})
    after = list(lines)
    for ln in targets:
        after[ln - 1] = candidate
    return after, targets


def _unread(answer):
    """-> why a writer's reply could not be read, or None for an answer.

    A reply that arrived and could not be parsed is NOT `None` (bug hunt
    2026-11-20, finding 25; `quality.propose.UnreadReply`): `None` says the
    writer sent nothing back, and the loop stops asking it; an unread reply
    used one attempt and the next attempt is asked, with this reason in its
    question. Read off the attribute, so this module imports no proposer.
    """
    why = getattr(answer, "unread_reason", None)
    return str(why) if why else None


class _NotGraded(str):
    """One reason the LOOP wrote, for a reply the grader never read.

    A RE-ASKED QUESTION CALLED EVERY REASON THE GRADER'S (the review of the
    bug hunt's fixes, 2026-11-23). A reply that could not be read, was not
    one line of text for each line asked for, or held the wrong number of
    lines uses its attempt, and the next question is told why through the
    same `reasons` a rejection travels in. That question printed "The
    PREVIOUS attempt was REJECTED. The grader's reasons, verbatim:" over all
    of them, and the grader had read none: the reply never reached it.

    So such a reason says whose it is. It is made HERE, where the loop passes
    the reply over, and never worked out from its wording. It is still its
    text (it prints, compares and saves as the same words), and the mark is
    on the reason and not beside it, so the two cannot disagree: a reason
    from `Reviser.verify` takes its place on the next attempt and carries no
    mark. `quality/propose.py:_attempt_block` reads the attribute, the way
    `_unread` above reads a reply's, and imports nothing from this module.
    """
    __slots__ = ()
    not_graded = True


def _not_graded(reasons):
    """-> whether `reasons` are the loop's own (`_NotGraded`), every one."""
    return bool(reasons) and all(getattr(r, "not_graded", False)
                                 for r in reasons)


def _not_one_line(text):
    """-> why `text` cannot stand as one line of a draft, or None when it can.

    NOTHING BUT ONE LINE OF TEXT IS WRITTEN INTO A DRAFT (bug hunt
    2026-11-20, finding 29). The loop wrote whatever a proposer returned. A
    written answer is cut to one line before it reaches here
    (`quality.propose.parse_line`); a recorded one (`--propose=replay:PATH`)
    and anything a caller's own proposer returns are not. A text with a line
    break in it was accepted as ONE line of a draft that then sang one more
    than it counted, and a number, a list or an empty text ended the run on
    an error. Each now uses its attempt and the next question quotes why
    (~~"a rejected attempt with its reason, like any other answer the grader
    turns down"~~, REPLACED 2026-11-23: the grader never reads such an
    answer, and the question says so, `_NotGraded`).
    """
    if not isinstance(text, str):
        return "the answer was not text"
    if not text.strip():
        return "the answer was empty"
    if text.splitlines() != [text]:
        return "the answer was more than one line"
    return None


def _group_misshapen(got, members):
    """-> why a group answer cannot be written into the draft, or None.

    One line of text for each member, in a list (`_not_one_line`). Whether it
    holds the right NUMBER of lines is the caller's check, as it was.
    """
    if not isinstance(got, (list, tuple)):
        return "the answer was not a list of lines, one for each line asked for"
    for line_no, text in zip(members, got):
        why = _not_one_line(text)
        if why is not None:
            return f"L{line_no}: {why}"
    return None


def _try_tier1(reviser, b, lines, mandate, rdecl, blueprint, subdivision,
               assume, profile, propose, whole=()):
    tried = 0
    reasons = None
    for attempt in range(rdecl.attempts_per_line):
        # `whole` LAST AND POSITIONAL, matching the declared contract
        # `propose(brief, lines, attempt, reasons=None, whole=())`. It is
        # what `verify()` two lines below will ALSO read (its diff covers
        # `whole`), so a proposal is now marked against a rubric its author
        # was shown. The stub ignores it; a writer would not.
        candidate = propose(b, lines, attempt, reasons, whole)
        if candidate is None:
            break
        tried += 1
        _why = _unread(candidate)
        if _why is not None:
            # One attempt used, as the question promises; the next one is
            # asked with the reason, and nothing unread reaches the draft.
            reasons = [_NotGraded(_why)]
            continue
        _why = _not_one_line(candidate)
        if _why is not None:
            reasons = [_NotGraded(_why)]
            continue
        after, targets = apply_candidate(reviser, lines, mandate,
                                         b.line_no, candidate)
        res = reviser.verify(lines, after, mandate, targeted=set(targets),
                             profile=profile, blueprint=blueprint,
                             subdivision=subdivision, assume=assume)
        _notify_verified(propose, lines, after, sorted(targets), res,
                         getattr(b, "round_no", None))
        # THE VERDICT, TOLD TO THE PROPOSER THAT OFFERED THE LINE (M-236).
        # A recording proposer (`defer:`) keeps it beside the answer, so a
        # reader of the state file can say what verify made of each line
        # without re-deriving the loop's control flow — and so the NEXT
        # question about this line can quote the last rejection when the
        # attempt budget lets no re-ask happen inside the round. Duck-typed
        # on the callable, as `prefetch` is; a plain function has neither.
        _record = getattr(propose, "record", None)
        if _record is not None:
            _record(b.line_no, attempt, getattr(b, "round_no", None),
                    candidate, bool(res["accepted"]),
                    list(res.get("reasons") or ()))
        if res["accepted"]:
            return LineAttempt(b.line_no, 1, True, tried,
                               "; ".join(res["reasons"]),
                               tuple(sorted(targets))), after
        reasons = res["reasons"]
    detail = f"tried {tried} candidate(s), none accepted"
    if reasons:
        detail += f"; last rejection: {'; '.join(reasons)}"
    elif tried == 0:
        # ===========================================================
        # `tried == 0` IS THREE RULES, AND THIS SAID ONE — FIXED
        # 2026-08-16 (`BACKLOG.md` §4.8, found by the defect-D audit).
        # ===========================================================
        # It read `detail = "no candidates offered"` for every path
        # that reaches here, and only ONE of them is about the offer.
        # MEASURED: driving `revise_loop` with a proposer that returns
        # `None` printed "no candidates offered" on a line whose
        # `brief.candidates` held 24 WORDS. That is the harness taking
        # the blame for the writer's refusal, on the ordinary `revise`
        # output path via `LoopResult.__str__` — doctrine 79's shape
        # (a refusal is not a failure, and putting it in the other
        # layer's numerator charges the wrong one).
        #
        # The three are genuinely different things to tell a caller:
        # nothing to propose FROM, a proposer that declined, and a
        # budget that never let the question be asked. The third is
        # doctrine 20's own case — INCONCLUSIVE BY CONSTRUCTION, not a
        # dead end — and it is reachable, because `attempts_per_line`
        # is a declared coordinate with no floor on it.
        #
        # `_replay_proposer.disclosure` ALREADY keeps the first two
        # apart one layer up, so the repo stated this distinction and
        # then lost it per line.
        if rdecl.attempts_per_line < 1:
            detail = (f"NOT ASKED — attempts_per_line="
                      f"{rdecl.attempts_per_line}, so tier 1 never called "
                      f"the proposer for this line. This is inconclusive by "
                      f"construction, not a line the loop could not fix "
                      f"(doctrine 20)")
        else:
            # A brief carries no candidate field (2026-10-27, D6 on #519),
            # so an empty offer is no longer a cause: the writer returned no
            # line. Whether any rewrite could have fixed it (a verbatim
            # return cannot be fixed by a swap) is the findings' to say.
            detail = "the PROPOSER declined at attempt 0"
    return LineAttempt(b.line_no, 1, False, tried, detail, (),
                       asked=rdecl.attempts_per_line > 0,
                       rejected=tuple(str(r) for r in (reasons or ())),
                       rejected_unread=_not_graded(reasons)), lines


def _anchor_obligations(reviser, mandate, lines, anchor_line, pivot_line,
                        rewriting_label=None, call_labels=None):
    """-> (other call words, return-group labels) for the ANCHOR.

    `call_labels`, when a list is handed in, receives the label of the group
    behind each call word, in step with the words returned, so a caller can
    print the rule each of those groups is graded by (`AnchorSlot.call_rules`).

    SLOT-AWARE SINCE 2026-09-02 (`MISSING.md` M-184's addendum, residual
    (a), found by the tier-A verification): a backtrack rewrites the word
    the anchor binds AT THE PLACE the rewritten group binds it — its end
    word under a bare group, its T2 word under `1.T2`. A group where the
    anchor binds a DIFFERENT word imposes nothing on the rewrite and is
    skipped; and a mate's call word is the word the mate binds in THAT
    group, read at the mate's own slot, never its end word by default.
    `rewriting_label` names the group being rewritten; without it (the
    pre-2026-09-02 call shape) every group containing the pivot is
    dropped and the anchor's rewrite place is its end.

    The anchor of a tier-2 backtrack is a line like any other: it can sit in
    groups of its own, and it can sit in a declared verbatim return. Neither
    was ever asked — `_try_tier2` derived both of its searches from the
    PIVOT's `Brief`, which is written about the pivot — so an anchor that is
    itself a pivot was searched as though the shared group were its only
    obligation (defect F).

    THE GROUP CONTAINING THE PIVOT IS DROPPED, and it is the only one: that
    group is what the backtrack is rewriting, and its call word is the pivot's
    proposed word, which the caller supplies. Everything else the anchor is in
    still holds after the rewrite and every word in it is a call the anchor's
    new end word has to answer too.

    ASKED OF THE MANDATE. `Mandate.partners`/`requirement` is the one object
    that holds both the grouping and the requirement kind; deriving either
    from the words would be a second statement of it (doctrine 1).
    """
    # THE SPEC MAY STILL BE A SPEC. `revise_loop` takes whatever mandate
    # spelling its caller used and hands it down unresolved — `verify()`
    # resolves its own — so this asks `Reviser.mandate` rather than assuming
    # an object, which is the one place in this module that needs the built
    # `Mandate` before `verify()` gets there.
    if not hasattr(mandate, "partners"):
        mandate = reviser.mandate(list(lines), mandate)
    k_rw = None
    if rewriting_label is not None and rewriting_label in mandate.labels:
        k_rw = mandate.labels.index(rewriting_label)
    # THE WORD THE REWRITE MOVES: the anchor's word at its slot in the group
    # being rewritten (the end word when no group is named).
    def token_index(slot):
        token = _SL.token_of(anchor_line if slot is None else slot)
        if token == -1:
            return len(line_tokens(lines[anchor_line - 1], *_lex_cut(reviser))) - 1
        return token
    moved = token_index(_slot_for(mandate, k_rw, anchor_line))
    calls, rets = [], []
    for k, mates in mandate.partners(anchor_line):
        if k_rw is not None:
            if k == k_rw:
                continue
        elif pivot_line in mandate.groups[k]:
            continue
        if any(getattr(mandate.requirement(anchor_line, x), "name", "")
               == "REQUIRE_RETURN" for x in mates):
            rets.append(mandate.labels[k])
            continue
        # A GROUP THAT BINDS THE ANCHOR AT ANOTHER WORD HOLDS AFTER THE
        # REWRITE UNTOUCHED, so it is no call on the new word.
        # Equal spellings at different occurrences impose no constraint on
        # this swap. Conversely, end/T<n> aliases bind the same occurrence.
        # A whole-line span (None) overlaps any moved token; keep its calls
        # and let the complete verifier decide the actual proposal.
        here = token_index(_slot_for(mandate, k, anchor_line))
        if here is not None and moved is not None and here != moved:
            continue
        for x in mates:
            w = reviser._incumbent(lines, x, _slot_for(mandate, k, x))
            if w:
                calls.append(w)
                if call_labels is not None:
                    call_labels.append(mandate.labels[k])
    return calls, sorted(rets)


def _lex_cut(reviser):
    """-> (strip_parens, reader scheme) of the reviser's lexicon: the cut its
    own grading reads a line's words under, so an end word or token index
    taken here is the one the grader binds (a `--voices` run keeps its
    asides under `v2`).

    Under `v1` the cut is the pre-batch call verbatim: `line_tokens` and
    `raw_final_token` at their default `strip_parens=True`, whatever the
    lexicon declares. A v1 replay of a `--voices` run then asks the tier-2
    question the pre-batch harness asked, so its recorded answers (keyed by
    question hash) still apply."""
    lex = getattr(reviser, "lex", None)
    scheme = resolve_reader_scheme(getattr(lex, "reader_scheme", None))
    if scheme == "v1":
        return (True, "v1")
    return (getattr(lex, "strip_parens", True), scheme)


def _slot_for(mandate, group_index, line):
    """-> where `line` binds inside one group, or `None` for the default.

    ASKED OF THE MANDATE (`Mandate.slot_of`), never re-derived: that method
    already resolves an undeclared group, an undeclared member and a `None`
    entry to the same default, and a second copy of that resolution is how a
    loop starts rewriting a different word from the one the grader scored
    (doctrine 1). A group this mandate cannot name answers `None`, which is
    the default slot and is what every mandate written before `Mandate.loci`
    existed means.
    """
    if group_index is None:
        return None
    try:
        return mandate.slot_of(group_index, line)
    except Exception:
        return None


def _promote_of(reviser):
    """-> whether `reviser` grades a line's last syllable as promoted to
    stress (`Reviser._promote`), for the rule rows a question prints.

    `_try_tier2` is also driven by a reviser that implements only the calls
    one search needs (`quality/test_production_revision.py`). One that says
    nothing about promotion grades by the declaration's default, which
    promotes, and that is `declared_rule_rows`' own default."""
    promote = getattr(reviser, "_promote", None)
    return True if promote is None else promote()


def _all_rule_rows(mandate, promote):
    """-> every declared group's rule rows, in the mandate's group order.
    `promote` is the reviser's `_promote()`, so each row is the rule as
    that reviser grades it (`declared_rule_rows`)."""
    rows = declared_rule_rows(mandate, promote=promote)
    return tuple(row for label in getattr(mandate, "labels", ())
                 for row in rows.get(label, ()))


def _changed_members(members, before, after):
    """-> the members of a group whose text an accepted rewrite changed.

    A group answer carries every member, and a member may come back as it
    was. `LineAttempt.touched` is the lines "actually changed", and it was
    every member: the round then reported an unchanged line as fixed, and
    the walk passed it by as rewritten (bug hunt 2026-11-20, finding 28).
    """
    return tuple(m for m in members if before[m - 1] != after[m - 1])


def _try_tier2(reviser, b, lines, mandate, rdecl, blueprint, subdivision,
               assume, profile, propose_group, whole=(), escalated=False,
               pivot_question="", pivot_reasons=(), pivot_unread=False):
    """THE JOINT BACKTRACK — rewrite a WHOLE mandated group at once.

    ~~Bounded to groups of exactly two.~~ **WIDENED 2026-08-24
    (`MISSING.md` M-105).** See `GroupBrief` for the measurement that closed
    the argument; the short form is that 41.6% of the groups this planner
    draws have three or more members and this tier refused all of them.

    THE SEARCH, and it is the two-line one with the members generalised. The
    pivot is asked for a word `w` answering its OTHER groups; then every
    remaining member of the shared group is searched IN ORDER, each against
    `w` PLUS every word already chosen PLUS its own outside obligations. That
    ordering is what makes the loop's own proposal a CLIQUE BY CONSTRUCTION
    rather than a set of words that each rhyme with the pivot and not with
    each other — `joint_field`'s intersection doing the work at every step,
    so no separate mutual-rhyme check exists to drift from the grader's own
    predicate (doctrine 1).

    THE COST IS LINEAR IN THE GROUP AND QUADRATIC IN THE WIDTH, which is why
    a group of nineteen is affordable at all. `backtrack_width` pivot words
    are walked; under each, the first k-2 members take their field's own top
    candidate and only the LAST is walked over `backtrack_width` — so the
    call count is `width * (k - 1)` searches plus `width * width` proposals,
    not `width ** k`. At k=2 that is `width` searches and `width ** 2`
    proposals, which is what this tier has always done: **the two-member case
    is byte-identical to the pair search it replaces**, and
    `test_loop.py` pins that rather than asserting it.

    A WRITER REACHING PAST THE LOOP'S OWN PICK is picking from a field
    computed against every member before it and none after, so a late pick
    can answer the pivot and not a sibling. `GroupBrief`'s docstring
    discloses that; `verify()` grades the whole group and rejects it with a
    named reason, which reaches the next attempt through `reasons`. An offer
    that is never put through the check that judges the answer cannot report
    its own impossibility (doctrine 48, defect F).

    FOUR COUNTS, NEVER SUMMED (doctrine 79): `tried` — groups actually put to
    a proposer; `pinned` — groups REFUSED unsearched because a declared
    verbatim return fixes one of their lines; `starved` — groups where every
    walked pivot word left some member with an EMPTY field, which is a fact
    about the mandate's conjunction and not about a search that came back
    short; and the group-size census, which exists because the sentence this
    tier used to print — "3+ members and were NOT attempted" — was the
    disclosure of a refusal, and a reader owed the news that it now searches
    them is owed it in the same place (doctrine 20).
    """
    if rdecl.backtrack_width < 1:
        return LineAttempt(b.line_no, 2, False, 0,
                           "backtrack_width is 0: tier 2 was not asked",
                           (), asked=False), lines
    groups = [(lab, tuple(mem), cl) for lab, mem, cl in b.must_answer]
    # THE GROUPS AT THE PIVOT'S OWN PLACE (M-184, 2026-09-01). A pivot bound
    # at its end in one group and at its T2 word in another is a pivot at
    # NEITHER place: each place's groups conflict only among themselves.
    # Walking every group and intersecting the others' calls across places
    # is how a stub run rewrote L1 to 'like' so L3 could end on 'cut' — a
    # consonance conjunction over two families the grader never asked to
    # meet — when L3 needed one door-rhyme at one place. Absent on a brief
    # that predates the field (a hand-built stand-in), every group is walked
    # as before.
    _at_place = tuple(getattr(b, "slot_groups", ()) or ())
    if _at_place:
        groups = [g for g in groups if g[0] in _at_place]
    tried = 0
    # ATTEMPT AND REASONS ARE THE PIVOT'S, NOT THE GROUP'S. `attempt` counts
    # every call to `propose_group` this pivot makes this round — including
    # the ones the proposer refused, exactly as tier 1's `attempt` counts a
    # refused candidate — and `reasons` carries the last rejection forward
    # across groups, because the writer is being asked about ONE pivot the
    # whole way down and a rejection is about the group that was tried, not
    # about which group's turn it was.
    attempt = 0
    reasons = None
    # THE VERDICT, TOLD TO THE PROPOSER, AND THE LAST ROUND'S, ASKED OF IT
    # (M-253). Duck-typed on the callable, as tier 1's `record`/`prefetch`
    # are; a plain function has neither and nothing changes for it.
    _record_g = getattr(propose_group, "record", None)
    _prior_g = getattr(propose_group, "prior", None)
    _round = getattr(b, "round_no", None)
    pinned = []
    starved = []
    # THE SKIPS THAT USED TO BE SILENT (`MISSING.md` M-205). Each is its own
    # list and none is summed into another (doctrine 79): "the pivot has no
    # obligation outside this group", "no member of this group can move" and
    # "the pivot's field came back empty" are three different facts, and the
    # first two used to leave `_try_tier2` having recorded NOTHING — the
    # attempt came back `asked=False` with a reason that said the tier walked
    # nothing, which is a description of the symptom and not of the cause.
    unbound = []
    memberless = []
    # THE SPEC MAY STILL BE A SPEC — `revise_loop` hands its caller's mandate
    # down unresolved, and `slot_of`/`partners` need the built object.
    if not hasattr(mandate, "partners"):
        mandate = reviser.mandate(list(lines), mandate)
    labels = list(getattr(mandate, "labels", ()))
    # Each declared group's rule rows, read once: a member's own block of a
    # group question prints those of its other groups (`AnchorSlot.call_rules`).
    _declared_rows = declared_rule_rows(mandate,
                                        promote=_promote_of(reviser))
    for label, members, calls in groups:
        gi = labels.index(label) if label in labels else None
        # A return expands the atomic edit; it does not pin its members.
        closure = set(members)
        for member in tuple(closure):
            ret = mandate.return_of(member)
            if ret is not None and ret.verbatim is True:
                closure.update(ret.lines)
        if any(mandate.return_of(member) is not None and
               mandate.return_of(member).verbatim is True for member in members):
            expanded = tuple(sorted(closure))
            for _ in range(rdecl.backtrack_width):
                gb = GroupBrief(b.line_no, b.text, "", (), (), label, expanded,
                                b, tuple(lines), attempt, whole=tuple(b.findings) + tuple(whole),
                                whole_repair=True, mandate_description=mandate.describe(),
                                rule_rows=_all_rule_rows(
                                    mandate, _promote_of(reviser)),
                                reasons=reasons,
                                prior=(_prior_g(expanded, _round)
                                       if _prior_g is not None else None),
                                # The rejected line answer this question
                                # follows (finding 5). `path` stays unset, as
                                # it always was on this question.
                                pivot_line_question=(pivot_question
                                                     if escalated else ""),
                                pivot_line_reasons=(tuple(pivot_reasons)
                                                    if escalated else ()),
                                pivot_line_unread=bool(escalated
                                                       and pivot_unread))
                got = propose_group(gb)
                attempt += 1
                if got is None:
                    continue
                tried += 1
                _why = _unread(got)
                if _why is not None:
                    # An unread reply used this attempt (finding 25).
                    reasons = (_NotGraded(_why),)
                    continue
                _why = _group_misshapen(got, expanded)
                if _why is not None:
                    reasons = (_NotGraded(_why),)
                    continue
                got = tuple(got)
                if len(got) != len(expanded):
                    reasons = (_NotGraded(
                        f"proposer returned {len(got)} line(s) for atomic "
                        f"group {label}, which has {len(expanded)} member(s) "
                        f"— one line per GroupBrief.members entry"),)
                    continue
                after = list(lines)
                for ln, text in zip(expanded, got):
                    after[ln - 1] = text
                res = reviser.verify(lines, after, mandate, targeted=set(expanded),
                                     profile=profile, blueprint=blueprint,
                                     subdivision=subdivision, assume=assume)
                _notify_verified(propose_group, lines, after, expanded, res, _round)
                if _record_g is not None:
                    _record_g(expanded, _round, list(got), bool(res["accepted"]),
                              list(res.get("reasons", ())))
                if res["accepted"]:
                    return LineAttempt(b.line_no, 2, True, tried,
                                       "atomic group/return repair: " + "; ".join(res["reasons"]),
                                       _changed_members(expanded, lines, after)), after
                reasons = tuple(res["reasons"])
            continue
        # (a) A RETURN PINS A LINE. If this group IS a declared verbatim
        # return, or another of the pivot's groups is, the only legal end
        # word is the one already there — which `exclude` removes — so every
        # word the search could offer breaks the return. Refused with a
        # reason rather than searched: the writer is owed "no legal answer
        # exists", not a field of words each of which is illegal.
        rets = set(getattr(b, "return_groups", ()) or ())
        if label in rets:
            pinned.append(
                f"group {label} {list(members)} is itself a RETURN — its "
                f"lines must be identical, so no member of it is a line this "
                f"tier can move")
            continue
        pivot_ret = sorted(rets - {label})
        if pivot_ret:
            pinned.append(
                f"group {label} {list(members)}: L{b.line_no} is PINNED by "
                f"return group(s) {', '.join(pivot_ret)} — a verbatim return "
                f"fixes the whole line, so no word this tier could offer it "
                f"is legal")
            continue
        other_calls = [w for lab2, _m2, cl2 in groups if lab2 != label
                       for _, w in cl2]
        # AN UNCONSTRAINED PIVOT IS NOT AN UNANSWERABLE ONE (`MISSING.md`
        # M-205). This read `if not other_calls: continue`, and `other_calls`
        # is the calls of the pivot's OTHER groups at this place — so a pivot
        # in exactly ONE group here, which is the ordinary case and EVERY
        # couplet, was skipped without a word being put to anybody. The
        # premise was right and the conclusion inverted: no outside call
        # means the pivot may take ANY word, so this is the case with the
        # MOST freedom, not the least. It is asked below with an empty
        # offered field that says so.
        pivot_free = not other_calls
        if pivot_free:
            unbound.append(
                f"group {label} {list(members)}: L{b.line_no} has no "
                f"obligation outside this group, so no field ranks its "
                f"candidates — every word is legal for it and the members "
                f"follow whatever it takes")
        # (b) EVERY OTHER MEMBER HAS ITS OWN GROUPS, and they are asked of
        # the MANDATE before any search runs (defect F, generalised from the
        # single anchor: a member that is itself a pivot was searched as
        # though the shared group were its only obligation).
        others, pin_hit = [], None
        # THE RULE BEHIND EACH OF THOSE CALLS, for the member's own block of
        # the question (`AnchorSlot.call_rules`), keyed by the member's line.
        other_rules = {}
        for m_line, m_current in calls:
            m_labels = []
            m_other, m_rets = _anchor_obligations(
                reviser, mandate, lines, m_line, b.line_no,
                rewriting_label=label, call_labels=m_labels)
            if m_rets:
                pin_hit = (m_line, m_rets)
                break
            others.append((m_line, m_current, tuple(m_other)))
            other_rules[m_line] = tuple(
                row for lab in dict.fromkeys(m_labels)
                for row in _declared_rows.get(lab, ()))
        if pin_hit is not None:
            m_line, m_rets = pin_hit
            pinned.append(
                f"group {label} {list(members)}: L{m_line} is PINNED by "
                f"return group(s) {', '.join(m_rets)} — that member cannot "
                f"move either, so this group has no joint rewrite available")
            continue
        if not others:
            # NO MEMBER OF THIS GROUP CAN MOVE, so there is no group to
            # rewrite and this tier has no move — which is a REASON and was
            # a silent `continue` (`MISSING.md` M-205). Unlike the two skips
            # around it this one is correctly unasked: a joint backtrack over
            # a group of one is tier 1.
            memberless.append(
                f"group {label} {list(members)}: no member of it besides "
                f"L{b.line_no} carries a readable bound word, so there is no "
                f"joint rewrite to put to anybody")
            continue
        # THE PIVOT'S INCUMBENT AT ITS OWN PLACE, off the brief (M-184):
        # `raw_final_token` is the end word, which is the wrong word for a
        # pivot briefed at T2. The brief's field is empty only when no field
        # was computed, and then the end word is what it always was.
        pivot_current = (getattr(b, "forbidden_incumbent", "")
                         or raw_final_token(b.text, *_lex_cut(reviser)) or "")
        p_offered, _p_forbidden = (
            reviser.joint_field(other_calls, exclude=(pivot_current,),
                                profile=profile)
            if other_calls else ([], []))
        walked = p_offered[:rdecl.backtrack_width]
        # AN EMPTY WALK IS STILL A QUESTION (`MISSING.md` M-205). `walked`
        # is empty on two populations: the pivot is FREE (no outside call to
        # rank against) or its conjunction came back EMPTY. In both the
        # `for w in walked` loop below never runs, nothing reaches a
        # proposer, and the `starved` guard is `if walked and ...` — so the
        # group produced no proposal AND no reason, which is the silence
        # this repairs. The group is real, its members can move, and a
        # WRITER can answer it: it is put ONCE with the pivot field declared
        # empty and WHY, and each member carrying its own outside field.
        # Nothing is invented — an empty offer is an honest offer (doctrine
        # 20), and `verify()` still judges whatever comes back.
        if not walked:
            _anchors = []
            for m_line, m_current, m_other in others:
                _mf, _ = (reviser.joint_field(list(m_other),
                                              exclude=(m_current,),
                                              profile=profile)
                          if m_other else ([], []))
                # NO ONE-MOVE MENU (2026-10-27, D6 on #519; R2's timing and
                # 3PO's trace on #627). This built `member_place_field`, a
                # line question's field for each member whose coupled menu
                # was empty, grading a trial song per candidate word -- and
                # `render_group` prints no `one_move` since D6, so it cost
                # minutes (test_verbs §59 ran 8 min 4 s) for words nobody
                # saw. The question the writer reads is unchanged.
                _anchors.append(AnchorSlot(
                    line_no=m_line, text=lines[m_line - 1], word="",
                    offered=tuple(_mf), calls=tuple(m_other),
                    slot=_slot_for(mandate, gi, m_line), one_move=None,
                    call_rules=other_rules.get(m_line, ())))
            got = propose_group(GroupBrief(
                pivot_line_no=b.line_no, pivot_text=b.text,
                pivot_word="", pivot_offered=(),
                pivot_slot=_slot_for(mandate, gi, b.line_no),
                anchors=tuple(_anchors), label=label, members=members,
                brief=b, lines=tuple(lines), attempt=attempt,
                reasons=reasons, whole=whole,
                prior=(_prior_g(members, _round)
                       if _prior_g is not None else None),
                path="escalation" if escalated else "group_first",
                pivot_line_offered=(tuple(getattr(b, "candidates", ()) or ())
                                    if escalated else ()),
                pivot_line_forbidden=(tuple(getattr(b, "forbidden_modal", ()) or ())
                                      if escalated else ()),
                pivot_line_question=pivot_question if escalated else "",
                pivot_line_reasons=(tuple(pivot_reasons)
                                    if escalated else ()),
                pivot_line_unread=bool(escalated and pivot_unread)))
            attempt += 1
            if got is not None:
                tried += 1
                # An unread reply used this attempt (finding 25), and so
                # does an answer that is not one line of text for each
                # member (finding 29).
                _why = _unread(got) or _group_misshapen(got, members)
                got = () if _why is not None else tuple(got)
                if _why is not None:
                    reasons = (_NotGraded(_why),)
                elif len(got) != len(members):
                    reasons = (_NotGraded(
                        f"proposer returned {len(got)} line(s) for group "
                        f"{label}, which has {len(members)} member(s) — the "
                        f"return is ordered by `GroupBrief.members`, one "
                        f"line each"),)
                else:
                    after = list(lines)
                    for m_line, text in zip(members, got):
                        after[m_line - 1] = text
                    res = reviser.verify(
                        lines, after, mandate, targeted=set(members),
                        profile=profile, blueprint=blueprint,
                        subdivision=subdivision, assume=assume)
                    _notify_verified(propose_group, lines, after, members, res, _round)
                    if _record_g is not None:
                        _record_g(members, _round, list(got),
                                  bool(res["accepted"]),
                                  list(res.get("reasons") or ()))
                    if res["accepted"]:
                        _why = ("the pivot is unconstrained" if pivot_free
                                else "its conjunction came back empty")
                        return LineAttempt(
                            b.line_no, 2, True, tried,
                            f"joint backtrack over group {label} "
                            f"{list(members)} with NO ranked pivot field "
                            f"({_why}): " + "; ".join(res["reasons"]),
                            _changed_members(members, lines, after)), after
                    reasons = tuple(res["reasons"])
            continue
        empty_member = collections.Counter()
        for w in walked:
            # Explore earlier sibling choices as well as the last member.
            # Every accepted assignment remains a clique. The node budget
            # bounds effort and is never described as proving impossibility.
            assignments, searched = [], [0]
            node_cap = max(1, rdecl.backtrack_width ** 2 * len(others))
            def walk(idx, chosen, assigned):
                if len(assignments) >= rdecl.backtrack_width or searched[0] >= node_cap:
                    return
                if idx == len(others):
                    assignments.append(tuple(assigned))
                    return
                searched[0] += 1
                m_line, m_current, m_other = others[idx]
                field, _mf = reviser.joint_field(
                    chosen + list(m_other), exclude=(m_current,), profile=profile)
                if not field:
                    empty_member[m_line] += 1
                    return
                for word in field[:rdecl.backtrack_width]:
                    walk(idx + 1, chosen + [word], assigned + [
                        AnchorSlot(line_no=m_line, text=lines[m_line - 1], word=word,
                                   offered=tuple(field), calls=tuple(m_other),
                                   slot=_slot_for(mandate, gi, m_line),
                                   call_rules=other_rules.get(m_line, ()))])
            walk(0, [w], [])
            for anchors in assignments:
                got = propose_group(GroupBrief(
                    pivot_line_no=b.line_no, pivot_text=b.text,
                    pivot_word=w, pivot_offered=tuple(p_offered),
                    pivot_slot=_slot_for(mandate, gi, b.line_no),
                    anchors=tuple(anchors), label=label, members=members,
                    brief=b, lines=tuple(lines), attempt=attempt,
                    reasons=reasons, whole=whole,
                    prior=(_prior_g(members, _round)
                           if _prior_g is not None else None),
                    path="escalation" if escalated else "group_first",
                    pivot_line_offered=(tuple(getattr(b, "candidates", ()) or ())
                                        if escalated else ()),
                    pivot_line_forbidden=(tuple(getattr(b, "forbidden_modal", ()) or ())
                                          if escalated else ()),
                    pivot_line_question=pivot_question if escalated else "",
                    pivot_line_reasons=(tuple(pivot_reasons)
                                        if escalated else ()),
                    pivot_line_unread=bool(escalated and pivot_unread)))
                attempt += 1
                if got is None:
                    continue
                tried += 1
                _why = _unread(got)
                if _why is not None:
                    # An unread reply used this attempt (finding 25).
                    reasons = (_NotGraded(_why),)
                    continue
                _why = _group_misshapen(got, members)
                if _why is not None:
                    reasons = (_NotGraded(_why),)
                    continue
                got = tuple(got)
                if len(got) != len(members):
                    # A CONTRACT BREACH IS A REJECTION WITH A REASON, not a
                    # crash and not a silent skip: the proposer answered a
                    # different question and the next attempt is told so
                    # through the channel every other rejection uses.
                    reasons = (_NotGraded(
                        f"proposer returned {len(got)} line(s) for group "
                        f"{label}, which has {len(members)} member(s) — the "
                        f"return is ordered by `GroupBrief.members`, one "
                        f"line each"),)
                    continue
                after = list(lines)
                for m_line, text in zip(members, got):
                    after[m_line - 1] = text
                res = reviser.verify(
                    lines, after, mandate,
                    targeted=set(members), profile=profile,
                    blueprint=blueprint, subdivision=subdivision,
                    assume=assume)
                _notify_verified(propose_group, lines, after, members, res, _round)
                if _record_g is not None:
                    _record_g(members, _round, list(got),
                              bool(res["accepted"]),
                              list(res.get("reasons") or ()))
                if res["accepted"]:
                    moved = ", ".join(f"L{a.line_no} -> {a.word!r}"
                                      for a in anchors)
                    return LineAttempt(
                        b.line_no, 2, True, tried,
                        f"joint backtrack over group {label} "
                        f"{list(members)} ({len(members)} members): {moved} "
                        f"so L{b.line_no} could take {w!r}; "
                        + "; ".join(res["reasons"]),
                        _changed_members(members, lines, after)), after
                reasons = tuple(res["reasons"])
        if walked and empty_member:
            where = ", ".join(f"L{ln} x{n}" for ln, n
                              in sorted(empty_member.items()))
            # NAMING THE MEMBERS IS THE POINT, not decoration: this sentence
            # exists to say WHICH search failed, and "a member" says only
            # that one did. The pair version named its single anchor; the
            # joint version names every member the conjunction died at, with
            # the count of pivot words it died under beside each.
            names = " / ".join(f"L{ln}" for ln in sorted(empty_member))
            starved.append(
                f"group {label} {list(members)}: search over {len(walked)} pivot word(s) "
                f"encountered EMPTY member fields ({where}). The node budget per pivot "
                f"was {max(1, rdecl.backtrack_width ** 2 * len(others))}; "
                f"bounded search exhausted those branches, and unscanned words or "
                f"earlier sibling choices may still admit a repair")
    # PINNED IS ITS OWN COUNT AND IS NEVER FOLDED INTO `tried` (doctrine 79):
    # a group the loop REFUSED to search because no legal answer exists is
    # not a group it searched and failed. Reporting them together would say
    # the loop looked and came back empty, which is a claim about the
    # lexicon rather than about the mandate.
    if not groups:
        detail = ("this pivot is in no mandated group, so there is no group "
                  "to rewrite")
    elif pinned and len(pinned) == len(groups):
        # EVERY group refused, so "none accepted" would be the wrong lead: no
        # group was ever put to a proposer, and the outcome is a fact about
        # the MANDATE (doctrine 20 — a refusal is not a failed search).
        detail = (f"NOT ATTEMPTED — all {len(groups)} group(s) are pinned by "
                  f"a declared verbatim return, so this tier has no legal "
                  f"move and the MANDATE is what needs revising: "
                  + "; ".join(pinned))
    else:
        detail = (f"tried {tried} joint rewrite(s) across "
                  f"{len(groups) - len(pinned)} group(s), none accepted")
        if pinned:
            detail += (f"; a further {len(pinned)} group(s) NOT SEARCHED "
                       f"because a declared verbatim return pins a line: "
                       + "; ".join(pinned))
    # WALKED NOTHING, FOR NO STATED REASON (M-185): no group was pinned, no
    # member starved, and still no `GroupBrief` reached a proposer — the
    # pivot's own field over the other groups' calls was empty, or every
    # walk broke at a member before a proposal could be built. That is not
    # a search that came back short and not a refusal with a reason; it is
    # a line whose turn this tier consumed without asking anyone. Said so,
    # and `asked=False` is what the loop falls through on.
    # `attempt`, not `tried`: a proposer that DECLINED every group brief was
    # consulted, and its refusal is its own answer (tier 1's "the PROPOSER
    # declined" rule); only a tier that built no brief at all was silent.
    asked = (bool(attempt) or bool(starved)
             or (pinned and len(pinned) == len(groups))
             or not groups
             # M-205: a group with no movable member is a STATED refusal,
             # not a turn consumed in silence. `attempt` cannot cover it —
             # nothing was put to a proposer and nothing should have been —
             # so it is named here or the M-185 fall-through fires on a
             # line this tier answered correctly.
             or (memberless and len(memberless) + len(pinned) == len(groups)))
    if not asked:
        detail = (f"NOT ASKED — tier 2 walked 0 pivot word(s) and built no "
                  f"joint proposal ({detail}); no group pinned, no member "
                  f"starved, so this is inconclusive by construction "
                  f"(doctrine 20), not a dead end")
    # STARVED IS A THIRD COUNT, and it is the one each member's own groups
    # made sayable: before they were folded in, the search came back full of
    # words that all broke a group nobody had mentioned, so this dead end was
    # reported as a proposer that could not find anything.
    if starved:
        detail += (f"; {len(starved)} group(s) reached an EMPTY MEMBER "
                   f"field — SEARCH_LIMITED, no impossibility proof: "
                   + "; ".join(starved))
    # THE TWO SKIPS THAT USED TO SAY NOTHING (`MISSING.md` M-205). Their own
    # counts, never folded into `tried`, `pinned` or `starved` (doctrine 79),
    # because they are different facts: `unbound` groups WERE asked — with an
    # empty field, because no outside call ranks the pivot — and `memberless`
    # ones correctly were not, there being no second line to move.
    if unbound:
        detail += (f"; {len(unbound)} group(s) have an UNCONSTRAINED pivot "
                   f"and were asked with an empty offered field rather than "
                   f"skipped — no ranking exists, which is freedom and not "
                   f"a dead end: " + "; ".join(unbound))
    if memberless:
        detail += (f"; {len(memberless)} group(s) have NO MOVABLE MEMBER "
                   f"besides the pivot, so a joint rewrite does not exist "
                   f"for them and tier 1 is the whole move: "
                   + "; ".join(memberless))
    # THE SIZE CENSUS, and it is here because the sentence it replaces was a
    # REFUSAL. This tier used to print "N group(s) have 3+ members and were
    # NOT attempted"; a reader owed the news that they are searched now is
    # owed it in the same place, and a silent widening reads exactly like a
    # tier that never had the bound (doctrine 20).
    big = [m for _l, m, _c in groups if len(m) > 2]
    if big:
        detail += (f"; {len(big)} of {len(groups)} group(s) have 3+ members "
                   f"(largest {max(len(m) for m in big)}) and WERE searched "
                   f"jointly — the whole group is rewritten at once")
    return LineAttempt(b.line_no, 2, False, tried, detail, (),
                       asked=bool(asked)), lines


# ---------------------------------------------------------------------------
# THE SAVED POSITION (LOOP_REDESIGN.md §2.0 and §2.8 A; 2026-10-02).
# ---------------------------------------------------------------------------
# A deferred run used to be resumed by replaying every answer from round one,
# re-verifying each — measured at ~94% of one call, and growing with every
# answer (defect 1). The loop now keeps its POSITION in one live dict that a
# recording proposer registers through `propose.position(live)`, and a run is
# resumed from it with `revise_loop(..., resume=position)`. The unit of
# resumption is one line's work in the round's pass: within a unit no question
# is asked after an accepted answer, so every question in it is asked against
# the unit's starting draft (`_try_tier1`/`_try_tier2` return on acceptance).


class CursorMismatch(ValueError):
    """The saved position does not reproduce on this draft and mandate; the
    caller falls back to a full replay (never a guess)."""


def _cursor_key(before, after, targeted, policy=None):
    import hashlib
    h = lambda ls: hashlib.sha256("\n".join(ls).encode("utf-8")).hexdigest()
    key = [h(before), h(after),
           None if targeted is None else sorted(int(t) for t in targeted)]
    return key if policy is None else [*key, policy]


class _VerdictCache:
    """A reviser proxy that remembers this unit's verdicts so a resumed unit
    never re-verifies an answer it already judged (A6). It keeps exactly what
    the loop reads off a verdict on the deferred path: `accepted` and
    `reasons`. Everything else is the inner reviser's.

    IT ALSO HOLDS THE CALL'S SAFE POINTS AND SAVED MENUS (§2.3b, §2.8 A3, E).
    Every costly call — a grade, a verdict, a menu — goes through `deadline`,
    which may stop the run before it starts. A menu (`brief` with
    `target_lines`, `member_place_field`) is kept by the draft it was built
    on, so a batch or a group question whose menus take more than one call is
    built across calls, member by member, to the same bytes."""

    def __init__(self, inner, cache, live, tally=None, deadline=None):
        self._inner, self._cache, self._live = inner, cache, live
        self._tally = tally
        self._deadline = deadline
        self._menus = {}
        self.on_save = None

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def _gate(self, name, fn, *a, **kw):
        if self._deadline is None:
            return fn(*a, **kw)
        return self._deadline.step(name, fn, *a, **kw)

    def menus_on(self, lines):
        """-> the saved menus built on this exact draft, for the cursor. A
        line's saved places are left out once its whole menu is saved."""
        import ast
        h = _draft_key(lines)
        whole = set()
        for k, (dk, _e, _o) in self._menus.items():
            t = ast.literal_eval(k)
            if dk == h and t[0] == "brief":
                whole.update(int(x) for x in t[2])
        rows = []
        for k, (dk, e, _o) in self._menus.items():
            if dk != h:
                continue
            t = ast.literal_eval(k)
            if t[0] == "place" and int(t[2]) in whole:
                continue
            rows.append([k, e])
        return rows

    def _real(self):
        """-> the `Reviser` under any delegating proxy (the replay memo)."""
        o = self._inner
        for _ in range(8):
            if isinstance(o, Reviser):
                return o
            o = getattr(o, "_rv", None) or getattr(o, "_inner", None)
            if o is None:
                return None
        return None

    def _place(self, lines, line, place, build):
        key = repr(("place", _draft_key(lines), int(line), repr(place)))
        return self._menu(key, lines, "place", build)

    def load_menus(self, rows):
        for k, e in rows or ():
            try:
                self._menus[k] = (json_key_draft(k), e, _menu_decode(e))
            except (TypeError, KeyError, AttributeError, ValueError):
                continue

    def _menu(self, key, lines, name, fn, *a, **kw):
        hit = self._menus.get(key)
        if hit is not None:
            return hit[2]
        out = self._gate(name, fn, *a, **kw)
        try:
            enc = _menu_encode(out)
            if _menu_decode(enc) == out:
                self._menus[key] = (_draft_key(lines), enc, out)
                self._live.setdefault("menus", []).append([key, enc])
                # A KILL KEEPS ONLY THE LAST CHECKPOINT (§2.3c), so a saved
                # menu or place is checkpointed at once: a call killed before
                # its next safe point still hands the next call every place
                # it finished.
                if self.on_save is not None:
                    self.on_save()
        except (TypeError, KeyError, AttributeError, ValueError):
            pass
        return out

    def brief(self, lines, mandate, *a, target_lines=None, **kw):
        if target_lines is None:
            return self._gate("grade", self._inner.brief, lines, mandate,
                              *a, **kw)
        key = repr(("brief", _draft_key(lines),
                    sorted(int(t) for t in target_lines)))
        # OPTION B (owner, 2026-10-03): the menu is also saved place by
        # place, so a call may stop between two places and the next builds
        # only the places still missing.
        real = self._real()
        if real is not None:
            real.place_hook = self._place
        try:
            return self._menu(key, lines, "menu", self._inner.brief, lines,
                              mandate, *a, target_lines=target_lines, **kw)
        finally:
            if real is not None:
                real.place_hook = None

    def inspect(self, *a, **kw):
        return self._gate("grade", self._inner.inspect, *a, **kw)

    def member_place_field(self, lines, mandate, line, group_index, **kw):
        key = repr(("member", _draft_key(lines), int(line), int(group_index)))
        return self._menu(key, lines, "member menu",
                          self._inner.member_place_field, lines, mandate,
                          line, group_index, **kw)

    def verify(self, before, after, mandate=None, targeted=None, **kw):
        key = _cursor_key(before, after, targeted,
                          getattr(self._inner, "writing_policy", None))
        hit = self._cache.get(repr(key))
        if hit is not None:
            return {"accepted": hit["accepted"], "reasons": list(hit["reasons"])}
        res = self._gate("verdict", self._inner.verify, before, after, mandate,
                         targeted=targeted, **kw)
        if self._tally is not None:
            self._tally["miss"] = self._tally.get("miss", 0) + 1
        row = {"accepted": bool(res["accepted"]),
               "reasons": [str(r) for r in (res.get("reasons") or ())]}
        self._cache[repr(key)] = row
        self._live.setdefault("unit_verdicts", []).append(
            [key, row["accepted"], row["reasons"]])
        return res


class SafePointStop(Exception):
    """The call's time is nearly up, so the loop stopped BETWEEN two steps
    (LOOP_REDESIGN.md §2.3b; exit 5, owner ruling Q3, 2026-10-02). Nothing
    was half-built: the saved position, the verdicts and the menus already
    made this call resume it. `step` names the call that was not started."""

    def __init__(self, step):
        super().__init__(step)
        self.step = step


class Deadline:
    """When a call must stop, read off an injectable clock (§2.3b, B11).

    `at` is the moment the call is killed, in the clock's own seconds. A step
    is one gated reviser call (a grade, a verdict, or a menu). The loop stops
    before a step when the time left is less than the longest step so far
    plus `stop_cost`, the measured cost of stopping itself (the harness times
    its own checkpoint and state write). No constant is declared: both terms
    are measured in the call that uses them. A test passes its own clock and
    asserts WHERE the run stopped, never how long it took."""

    def __init__(self, at, clock=None):
        import time
        self.at = at
        self.clock = clock if clock is not None else time.time
        self.longest = 0.0
        self.stop_cost = 0.0

    def should_stop(self):
        return (self.at is not None
                and self.at - self.clock() < self.longest + self.stop_cost)

    def step(self, name, fn, *a, **kw):
        # A step's own time excludes the steps inside it: a menu is timed
        # apart from the places it builds, so stopping between two places is
        # judged by the longest PLACE, not by the whole menu around it.
        if self.should_stop():
            raise SafePointStop(name)
        t = self.clock()
        outer, self._nested = getattr(self, "_nested", 0.0), 0.0
        try:
            return fn(*a, **kw)
        finally:
            took = self.clock() - t
            self.longest = max(self.longest, took - self._nested)
            self._nested = outer + took


def _draft_key(lines):
    import hashlib
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


# A SAVED MENU IS THE OBJECT ITSELF, NOT A SUMMARY OF IT (§2.8 A3). A menu is a
# `Brief` or a `SlotField` built by `brief(target_lines=...)` or
# `member_place_field`, and the prompt is rendered from every field of it, so
# it is saved whole and restored whole. Only dataclasses defined in this
# harness are rebuilt, by setting their saved attributes directly: no
# constructor runs and no other type can be named. A menu that does not come
# back equal to itself is not saved; it is rebuilt, which gives the same
# bytes because a menu is a pure function of the draft and the mandate.
def _menu_encode(o):
    import dataclasses
    import math
    if o is None or isinstance(o, (bool, str)):
        return o
    if isinstance(o, int):
        return o
    if isinstance(o, float):
        if not math.isfinite(o):
            return {"$f": repr(o)}
        return o
    if isinstance(o, list):
        return [_menu_encode(x) for x in o]
    if isinstance(o, tuple):
        return {"$t": [_menu_encode(x) for x in o]}
    if isinstance(o, frozenset):
        return {"$fs": [_menu_encode(x) for x in sorted(o, key=repr)]}
    if isinstance(o, set):
        return {"$s": [_menu_encode(x) for x in sorted(o, key=repr)]}
    if isinstance(o, dict):
        return {"$d": [[_menu_encode(k), _menu_encode(v)] for k, v in o.items()]}
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        cls = type(o)
        attrs = (vars(o) if hasattr(o, "__dict__")
                 else {f.name: getattr(o, f.name) for f in dataclasses.fields(o)})
        return {"$dc": f"{cls.__module__}:{cls.__qualname__}",
                "a": {k: _menu_encode(v) for k, v in attrs.items()}}
    raise TypeError(f"a menu holds a {type(o).__name__}, which is not saved")


def json_key_draft(key):
    """-> the draft hash inside a saved menu's key (`repr` of a tuple)."""
    import ast
    return ast.literal_eval(key)[1]


def _menu_class(name):
    import dataclasses
    mod, _, qual = name.partition(":")
    if not (mod.startswith("quality.") or mod in ("lyric_harness", "__main__")):
        raise TypeError(f"{name} is not a harness type")
    obj = sys.modules.get(mod)
    if obj is None:
        raise TypeError(f"{name}: module not loaded")
    for part in qual.split("."):
        obj = getattr(obj, part)
    if not (isinstance(obj, type) and dataclasses.is_dataclass(obj)):
        raise TypeError(f"{name} is not a dataclass")
    return obj


def _menu_decode(v):
    if v is None or isinstance(v, (bool, str, int, float)):
        return v
    if isinstance(v, list):
        return [_menu_decode(x) for x in v]
    if "$f" in v:
        return float(v["$f"])
    if "$t" in v:
        return tuple(_menu_decode(x) for x in v["$t"])
    if "$fs" in v:
        return frozenset(_menu_decode(x) for x in v["$fs"])
    if "$s" in v:
        return {_menu_decode(x) for x in v["$s"]}
    if "$d" in v:
        return {_menu_decode(k): _menu_decode(x) for k, x in v["$d"]}
    cls = _menu_class(v["$dc"])
    obj = cls.__new__(cls)
    for k, x in v["a"].items():
        object.__setattr__(obj, k, _menu_decode(x))
    return obj


def _attempt_to(a):
    return [a.line_no, a.tier, bool(a.accepted), a.tried, a.reason,
            list(a.touched), bool(a.asked)]


def _attempt_from(v):
    return LineAttempt(int(v[0]), int(v[1]), bool(v[2]), int(v[3]), str(v[4]),
                       tuple(int(x) for x in v[5]), bool(v[6]))


def _round_to(r):
    return [r.round_no, [_attempt_to(a) for a in r.attempts],
            list(r.fixed_lines), list(r.resolved_elsewhere)]


def _round_from(v):
    return RoundResult(int(v[0]), [_attempt_from(a) for a in v[1]],
                       [int(x) for x in v[2]], [int(x) for x in v[3]])


def revise_loop(reviser, lines, mandate, blueprint=None, subdivision=None,
                assume=None, profile=None, propose=None, propose_group=None,
                resume=None, deadline=None):
    """Drive `reviser.brief`/`verify` to convergence. -> `LoopResult`.

    `deadline` (a `Deadline`, deferred writer only) lets a call that nears
    its time limit stop between two steps with `SafePointStop` rather than be
    killed mid-step; the saved position resumes it (LOOP_REDESIGN.md §2.3b).

    `reviser` is a caller-supplied `Reviser` (its `.rdecl` supplies
    `max_rounds`/`attempts_per_line`/`backtrack_width`) so a caller can tune
    the loop the same way it already tunes `modal_exclusion` or
    `field_band` — one declaration, not a second set of knobs.

    ~~ONE `brief()` PER ROUND, not one per line fixed. Fixing line X inside a
    round can change what a LATER flagged line Y in the SAME round must
    satisfy (if X is one of Y's call words), so Y's candidate list from this
    round's brief can go stale mid-round. This is deliberately not chased:
    `verify()` always re-derives the true finding set for the CURRENT
    `lines` before accepting anything, so a stale candidate is simply
    rejected rather than wrongly accepted — correctness does not depend on
    re-briefing every line, and Y is re-briefed fresh at the top of the next
    round regardless.~~
    **STRUCK 2026-08-16 — DEFECT B of the rung-1 coverage experiment. EVERY
    WORD OF THAT ARGUMENT IS STILL TRUE AND IT ANSWERS A DIFFERENT QUESTION.**
    It is about ACCEPTANCE: nothing wrong is accepted, which is what it
    claims. A brief is GUIDANCE, and the argument says nothing about that —
    so Y was handed a `must rhyme with`, a candidate field and a
    `SCHEME_VIOLATION` evidence string computed against a word no longer in
    the draft, and on the blind re-run the flag it was briefed to fix had
    ALREADY BEEN REPAIRED by X's own answer, with 24 offered words every one
    of which would have broken the rhyme that now held.
    THE ECONOMICS CHANGED UNDER IT: the argument was written when the only
    proposer was the free mechanical stub, for which a rejected attempt costs
    nothing. `--propose=defer:` made the proposer a person or a model.
    MEASURED on the rung-1 draft — a writer who followed the stale field
    exactly burned all three attempts twice over and the loop returned
    NO_PROGRESS with the line unresolved, while the correct move was to
    ignore the field the harness had just offered. A stale field is cheap to
    reject and expensive to follow.
    A LINE IS NOW RE-BRIEFED IF THE DRAFT MOVED SINCE THE ROUND OPENED, and
    a line an earlier fix CLOSED is not asked about at all
    (`RoundResult.resolved_elsewhere`). COST, MEASURED on the 41-line
    `mandate_song` fixture over two runs each: **30.3–30.8s before, 31.2–33.7s
    after — +0.9 to +2.9s, +3% to +9%** — and the OUTCOME is byte-identical on
    both runs (`no_progress`, 2 rounds, 5 lines fixed, final draft md5
    `ef78e300f1a9`), which is the old argument holding exactly as it always
    did. Nothing is re-derived until an accepted proposal has actually moved
    the draft, so a round that fixes nothing pays zero.
    RAISES `NoMandate` exactly when `brief()`/`verify()`
    already do: a loop with nothing to check against is not this module's
    problem to paper over.

    `blueprint`/`subdivision`/`assume`/`profile` are the OPT-IN coordinates
    and every one of them is restated in the returned `LoopResult` (see
    `LoopResult.disclosure`), so which layers this run asked travels WITH the
    result instead of living only on this call line.

    THE TWO WRITER CONTRACTS, both fixed and both stated here rather than
    left to be read off a call site:

        propose(brief, lines, attempt, reasons=None, whole=()) -> str | None
        propose_group(group_brief) -> tuple[str, ...] | None

    Neither is arity-compatible with what this module called before
    2026-08-14, on purpose and with an argument — see the module docstring,
    "THE FOUR-STRING ARITY IS GONE RATHER THAN KEPT BESIDE IT". A callable
    of the old shape raises `TypeError` at its first call, before any line
    of the draft has been touched.

    `whole` and `GroupBrief.whole` are read ONCE PER ROUND, off
    `inspect()["whole"]` — the same key `_close` reads to fill
    `LoopResult.whole`, not a second derivation of it — and only on a round
    that has something flagged, since the success path returns above it.
    """
    # WAS A GROUP WRITER DECLARED? (`MISSING.md` M-205.) `propose_group`
    # falls back to the stock stub below, and that fallback is fine on the
    # `joint_conflict` path, which has always run with whatever this line
    # leaves. It is NOT fine for the new escalation: a caller who passed
    # only `propose=` declared a LINE writer, and reaching a group writer it
    # never named is substituting an undeclared instrument (doctrine 1).
    # Caught by `quality/test_loop.py` §2 — a fixture whose line proposer
    # refuses everything had its draft REWRITTEN by the stock group stub,
    # so "a proposer that refuses everything" stopped being true of the run.
    if getattr(getattr(reviser, 'lex', None), 'pronunciations', ()):
        # The immutable input owns the occurrence declarations throughout
        # replay. An accepted rewrite can remove an occurrence; it cannot
        # transfer its phones to changed text or excuse a stale input choice.
        reviser = reviser.for_revision(lines)
    _group_declared = propose_group is not None
    # The stock stubs splice under the reviser's own cut (its scheme and, under
    # v2, its aside rule), the coordinate `grade()` resolves a slot in, and
    # carry its GRADING lexicon (declared occurrence readings included) so
    # the splice lands on the occurrence `grade()` binds, or refuses.
    _sp, _sch = _lex_cut(reviser)
    _glex = getattr(reviser, "lex", None)
    propose = propose or functools.partial(default_propose, scheme=_sch,
                                           strip_parens=_sp, lex=_glex)
    propose_group = propose_group or functools.partial(
        default_propose_group, scheme=_sch, strip_parens=_sp, lex=_glex)
    rdecl = reviser.rdecl
    # READ OFF THE DECLARATION, never a parameter of its own: a caller tunes
    # this the way it tunes `modal_exclusion`, and one coordinate has one
    # home (doctrine 1). `frozenset()` is the default, so every stop
    # condition below reads exactly as it did before this existed.
    # THE UNION IS THE ENFORCEMENT. `rdecl.pursue` adds; nothing subtracts —
    # an empty declaration still pursues MANDATORY_PURSUE, which is what
    # makes the owner's order mechanism rather than memory.
    pursue = MANDATORY_PURSUE | frozenset(getattr(rdecl, "pursue", ()) or ())
    # THE INPUT'S IDENTITY, CAPTURED BEFORE THE FIRST ROUND CAN REBIND
    # `lines`. Every accepted proposal below does `attempt, lines = ...`, so
    # by any stop condition the entry draft exists nowhere else — this pair
    # is the only record of what this run was actually asked to revise, and
    # it rides the result (`LoopResult.input_n`/`.input_fingerprint`) for the
    # reason every other coordinate does: the caller who needs it is reading
    # the result without the call site in view.
    input_n, input_fp = len(lines), draft_fingerprint(lines)
    _checkpoint = getattr(propose, "checkpoint", None)
    # THE PASS-BY HOOK (LOOP_REDESIGN.md §2.2 option B, owner's ruling
    # 2026-10-02). A proposer that recorded an answer the walk then passes by
    # without judging is TOLD so, with the reason and the line(s) whose
    # acceptance caused it. The walk itself is unchanged: the hook only
    # reports a skip the walk already made.
    _skipped = getattr(propose, "skipped", None)
    # THE ROUND'S FLAGGED LINES, TOLD TO THE PROPOSER (2026-11-16, Refs
    # #665). `unresolved` is the union of flagged, pursued-note and unjudged
    # lines; a proposer that saves a state mid-pass (exit 4/5, a kitchen
    # checkpoint) publishes the FLAGGED subset of the round it is in, so a
    # reader can tell a line carrying a flag from one held open by a note.
    # Called when a round opens and again at each re-brief after an accepted
    # fix, so the set is the current draft's. Reporting only: the walk is
    # unchanged.
    _pass_opened = getattr(propose, "pass_opened", None)
    # A resumed run emits its own entry checkpoint on the cursor's draft
    # (below); "started" on the INPUT draft would regress `accepted_lines`.
    if _checkpoint is not None and not isinstance(resume, dict):
        _checkpoint(lines, 0, "started")
    rounds = []
    # A BARREN ROUND UNDER ONE ATTEMPT PER LINE IS NOT YET NO PROGRESS
    # (M-236). With `attempts_per_line` 1 the re-ask that carries the
    # grader's reasons does not happen inside the round: the next round's
    # question is the first place the writer can read WHY the line was
    # thrown out (`propose.py` `_attempt_block`'s prior-round clause, fed by
    # the `record` hook). Stopping on the first barren round would stop
    # before that question is ever put. So under attempts of 1 the stop
    # reads TWO barren rounds in a row — the reasons were shown, and still
    # nothing moved — and under every other budget it reads one, exactly as
    # it did: the re-ask has already spent the reasons inside the round,
    # and `--attempts=0` asks nothing and stops honestly on the first.
    _barren, _barren_cap = 0, (2 if rdecl.attempts_per_line == 1 else 1)
    # A CYCLE IS NO PROGRESS (fix pass, 2026-12-07; R2's r17). Each round
    # can accept a repair and still hand back a draft an earlier round
    # already opened on: two group repairs that undo each other, round after
    # round, count as progress every time, and with `max_rounds` None the
    # run never returned (1,129 group questions in 110 s on a drawn
    # three-line draft). A round that OPENS on a draft two earlier rounds
    # opened on stops the run as `no_progress`: the third visit, so a writer
    # whose answer can change with the reasons it was shown gets one return
    # to a draft before the loop calls it a cycle. ~~The record lives in
    # this call only~~ (3PO's review of #1067: an interview writer suspends
    # every round, so a per-call record never reached a third visit): it is
    # carried in the saved position (`opened`) and restored on resume. A
    # position saved as a round OPENS holds the count before that round's
    # visit, because the resumed call opens the round again and counts it;
    # a position saved inside the PASS holds the count with it, because the
    # resumed call does not reopen the round. KEYED BY DIGEST (3PO's
    # re-review of #1067): a draft is recorded as `_draft_key`, the SHA-256
    # of its exact lines the saved menus already key on, never as its text,
    # so the record costs about 70 bytes a draft however long the drafts
    # are and cannot push a saved continuation past its size limit.
    _opened = collections.Counter()
    # THE SAVED POSITION (see `CursorMismatch` above). Only a proposer that
    # registers `position` gets it — the deferred writer; nothing changes for
    # any other caller.
    _position = getattr(propose, "position", None)
    _unit_started = getattr(propose, "unit_started", None)
    _live, _unit_cache = {}, {}
    if _position is not None:
        reviser = _VerdictCache(reviser, _unit_cache, _live,
                                getattr(propose, "verify_tally", None),
                                deadline=deadline)
        reviser.on_save = getattr(propose, "saved", None)
        _position(_live)
    _resume = resume if isinstance(resume, dict) else None
    if _resume is not None and _position is not None:
        reviser.load_menus(_resume.get("menus"))
    _start = 1
    if _resume is not None:
        lines = list(_resume["draft"])
        rounds = [_round_from(r) for r in _resume.get("rounds", ())]
        _barren = int(_resume.get("barren", 0))
        _opened = collections.Counter(
            {str(d): int(n) for d, n in _resume.get("opened", ())})
        _start = int(_resume["round"])
        # THE ENTRY CHECKPOINT (§2.8 B, B8): before any expensive work, so
        # every call that starts leaves a state behind.
        if _checkpoint is not None:
            _checkpoint(lines, _start, "resumed")
    for round_no in (itertools.count(_start) if rdecl.max_rounds is None
                     else range(_start, rdecl.max_rounds + 1)):
        # RESUMING INSIDE THIS ROUND'S PASS: the round-opening code below runs
        # exactly as it did, on the round's OPENING draft, so it rebuilds the
        # same flagged set, `judged_open`, pass and `whole`; the bookkeeping
        # is then restored and the walk continues at the saved unit.
        _here = (_resume if _resume is not None
                 and _resume.get("phase") == "pass"
                 and int(_resume["round"]) == round_no else None)
        _resume = None
        if _here is not None:
            _cursor_draft = list(lines)
            lines = list(_here.get("round_draft") or _cursor_draft)
        _round_draft = list(lines)
        _opened_before = [[d, n] for d, n in _opened.items()]
        if _here is None:
            _visit = _draft_key(lines)
            _opened[_visit] += 1
            if _opened[_visit] > 2:
                return _close(reviser, "no_progress", lines, rounds,
                              _open_lines(reviser.brief(
                                  lines, mandate, profile=profile,
                                  blueprint=blueprint, subdivision=subdivision,
                                  assume=assume, include_offers=False),
                                  pursue),
                              mandate, blueprint, subdivision, assume,
                              profile, input_n=input_n, input_fp=input_fp,
                              pursue=pursue)
        if _position is not None and _here is None:
            _live.clear()
            _live.update(phase="round_open", round=round_no, draft=list(lines),
                         rounds=[_round_to(r) for r in rounds],
                         barren=_barren, opened=_opened_before,
                         menus=reviser.menus_on(lines))
            if _unit_started is not None:
                _unit_started()
        if _checkpoint is not None and _here is None:
            _checkpoint(lines, round_no, "grading")
        briefs = reviser.brief(lines, mandate, profile=profile,
                               blueprint=blueprint, subdivision=subdivision,
                               assume=assume, include_offers=False)
        # THE ROUND IS A COORDINATE OF THE QUESTION (M-183): stamped on the
        # brief, read by the recording proposers, so the same line at the
        # same attempt in a later round is a new question and not a replay.
        for _b in briefs:
            _b.round_no = round_no
        # PER-LINE FLAGS ONLY, and this module's docstring says so out loud
        # rather than leaving it to be inferred from `brief()`'s signature:
        # `briefs` is built from `inspect()`'s `per_line` half, so a
        # whole-draft flag is not in `b.findings` for ANY b and cannot be
        # here. `_close` carries those out in `LoopResult.whole_flags`.
        flagged = _open_lines(briefs, pursue)
        judged_open = any(any(f.severity == "flag" or f.code in pursue
                              for f in b.findings) for b in flagged)
        if _pass_opened is not None:
            _pass_opened(_flagged_line_nos(flagged))
        if not judged_open:
            _found = reviser.inspect(lines, mandate, profile=profile,
                                     blueprint=blueprint, subdivision=subdivision,
                                     assume=assume)
            # A timing-only flag (`fit.TIMING_ONLY`, bug hunt F8) is not
            # offered here: this repair asks for new words, and no words
            # clear it. It still stands, so the stop below names it.
            _global = tuple(f for f in _found["whole"] if f.severity == "flag"
                            and f.code not in _TIMING_ONLY)
            if _global and _group_declared and rdecl.attempts_per_line > 0:
                _members = tuple(range(1, len(lines) + 1))
                _reasons, _moved, _attempts = None, False, []
                for _attempt in range(rdecl.attempts_per_line):
                    _gb = GroupBrief(1, lines[0], "", (), (), "whole_draft", _members,
                                     briefs[0] if briefs else None, tuple(lines), _attempt,
                                     reasons=_reasons, whole=_global + tuple(
                                         f for b in flagged for f in b.findings
                                         if f.code in REPAIRABLE_UNJUDGED), whole_repair=True,
                                     mandate_description=_found["mandate"].describe(),
                                     rule_rows=_all_rule_rows(
                                         _found["mandate"],
                                         _promote_of(reviser)))
                    _got = propose_group(_gb)
                    if _got is None or _unread(_got) is not None:
                        _reasons = (_NotGraded(
                            _unread(_got) or "writer returned no "
                            "unambiguous whole-draft answer"),)
                        continue
                    _shape = _group_misshapen(_got, _members)
                    if _shape is not None:
                        _reasons = (_NotGraded(_shape),)
                        continue
                    _after = list(_got)
                    _v = reviser.verify(lines, _after, mandate, targeted=set(_members),
                                        profile=profile, blueprint=blueprint,
                                        subdivision=subdivision, assume=assume)
                    _notify_verified(propose_group, lines, _after, _members, _v, round_no)
                    _reasons = tuple(_v.get("reasons", ()))
                    _record = getattr(propose_group, "record", None)
                    if _record is not None:
                        _record(_members, round_no, _after, bool(_v["accepted"]), list(_reasons))
                    _changed = tuple(i + 1 for i, (a, b) in enumerate(zip(lines, _after)) if a != b)
                    _attempts.append(LineAttempt(1, 3, bool(_v["accepted"]), _attempt + 1,
                                                 "; ".join(_reasons), _changed))
                    if _v["accepted"]:
                        lines, _moved = _after, True
                        if _checkpoint is not None:
                            _checkpoint(lines, round_no, "accepted")
                        break
                rounds.append(RoundResult(round_no, _attempts,
                                          sorted({n for a in _attempts if a.accepted
                                                  for n in a.touched})))
                if _moved:
                    continue
                return _close(reviser, "whole_draft_unresolved", lines, rounds, flagged, mandate,
                              blueprint, subdivision, assume, profile,
                              input_n=input_n, input_fp=input_fp, pursue=pursue)
            if not flagged:
                return _close(reviser, "success", lines, rounds, [], mandate,
                              blueprint, subdivision, assume, profile,
                              input_n=input_n, input_fp=input_fp,
                              pursue=pursue)

        # THE OTHER HALF OF `inspect()`, READ OFF ITS OWN KEY. `brief()` above
        # calls `inspect()` and keeps only `per_line`; the `whole` half —
        # `HOOK_ABSENT` (the floor's two whole-draft flags are gone) and every
        # finding `_function_findings`/`_meter_findings` file with empty
        # `locations` — is what `verify()` will grade every proposal below
        # against, and it was never shown to whoever writes them. It is READ
        # here, exactly as `_close` reads it for `LoopResult.whole`, rather
        # than recomputed from the floor and the function layer: doctrine 1,
        # two derivations of one fact drift. AFTER the success return, so a
        # round with nothing flagged pays nothing, and after `brief()`, so
        # the caches are warm for this exact draft — the same measured
        # argument `_close`'s own docstring makes for its extra `inspect()`.
        # ~~every whole-draft finding~~ (bug hunt F8): a timing-only flag
        # is left out of what a question lists for the writer to keep, as
        # it is left out of the whole-draft repair. No words move it, so a
        # rewrite cannot keep or break it, and no question names it.
        whole = tuple(f for f in reviser.inspect(
            lines, mandate, profile=profile, blueprint=blueprint,
            subdivision=subdivision, assume=assume)["whole"]
            if f.code not in _TIMING_ONLY)

        attempts, fixed_this_round, touched = [], [], set()
        # Which accepted unit rewrote a line, and the lines the most recent
        # acceptance touched: the `by` of every pass-by record this round.
        # Between two re-briefs only one unit's acceptance lies, because the
        # re-brief fires on the first line after any acceptance.
        _touched_by, _last_accept = {}, ()

        def _skip(line_no, why, by):
            if _skipped is not None:
                _skipped(line_no, 0, round_no, why, by)
        resolved_elsewhere = []
        # THE DRAFT `briefs` AND `whole` WERE BUILT ON. Every accepted
        # proposal below rebinds `lines`, so this is how the loop knows its
        # own guidance has gone stale.
        brief_lines = list(lines)
        #: THE LATEST BRIEF SET THIS ROUND, or None while the round-opening
        #: one is still current (`MISSING.md` M-210). The re-brief below
        #: replaces `b` for the line it fires ON, and the guard it fires on
        #: is `lines != brief_lines` — which that same block then satisfies
        #: by assigning `brief_lines = list(lines)`. So the NEXT line of the
        #: round took the guard's False branch and read the ROUND-OPENING
        #: brief again, however far the draft had moved. One line was
        #: re-briefed per change and the rest of the round was not.
        latest_open = None
        # Resolve judged obligations first. Unknown readings get their own
        # pass once those obligations close, so an unjudgeable neighbor does
        # not preempt the already-issued repair or its bounded backtrack.
        pass_briefs = ([b for b in flagged
                        if any(f.severity == "flag" or f.code in pursue
                               for f in b.findings)] if judged_open else flagged)
        _at = 0
        if _here is not None:
            if ([x.line_no for x in pass_briefs] != [int(x) for x in _here["pass"]]
                    or bool(judged_open) != bool(_here["judged_open"])):
                raise CursorMismatch(
                    "the saved position's round does not reproduce on this "
                    "draft and mandate")
            lines = _cursor_draft
            attempts = [_attempt_from(a) for a in _here.get("attempts", ())]
            fixed_this_round = [int(x) for x in _here.get("fixed", ())]
            touched = {int(x) for x in _here.get("touched", ())}
            resolved_elsewhere = [int(x) for x in _here.get("resolved", ())]
            _touched_by = {int(k): tuple(int(x) for x in v)
                           for k, v in (_here.get("touched_by") or {}).items()}
            _last_accept = tuple(int(x) for x in _here.get("last_accept", ()))
            _at = int(_here["at"])
            _unit_cache.clear()
            for key, acc, why in _here.get("unit_verdicts", ()):
                _unit_cache[repr(key)] = {"accepted": bool(acc),
                                          "reasons": list(why)}
        for _idx, b in enumerate(pass_briefs):
            if _idx < _at:
                continue
            if _position is not None:
                _carried = (list(_here.get("unit_verdicts", ()))
                            if _here is not None and _idx == _at else [])
                if not _carried:
                    _unit_cache.clear()
                _live.clear()
                _live.update(
                    phase="pass", round=round_no, at=_idx,
                    **{"pass": [x.line_no for x in pass_briefs]},
                    judged_open=bool(judged_open), draft=list(lines),
                    round_draft=(None if _round_draft == lines
                                 else list(_round_draft)),
                    touched=sorted(touched), fixed=list(fixed_this_round),
                    resolved=list(resolved_elsewhere),
                    attempts=[_attempt_to(a) for a in attempts],
                    rounds=[_round_to(r) for r in rounds], barren=_barren,
                    opened=[[d, n] for d, n in _opened.items()],
                    touched_by={str(k): list(v) for k, v in _touched_by.items()},
                    last_accept=list(_last_accept),
                    unit_verdicts=_carried, menus=reviser.menus_on(lines))
                if _unit_started is not None:
                    _unit_started()
            if b.line_no in touched:
                _skip(b.line_no, "rewritten", _touched_by.get(b.line_no, ()))
                continue
            # ===========================================================
            # RE-BRIEF WHEN THE DRAFT HAS MOVED — FIXED 2026-08-16.
            # DEFECT B of the rung-1 coverage experiment.
            # ===========================================================
            # This loop briefed ONCE PER ROUND and then walked the flagged
            # lines proposing against that snapshot. Fixing line X inside a
            # round changes what a LATER flagged line Y must answer whenever
            # X is one of Y's call words — so Y was handed a candidate field,
            # a `must rhyme with`, and a `SCHEME_VIOLATION` evidence string
            # computed against a word no longer in the draft.
            #
            # THE OLD ARGUMENT WAS SOUND AND ANSWERED A DIFFERENT QUESTION.
            # It ran: `verify()` always re-derives the true finding set for
            # the CURRENT lines before accepting anything, so a stale
            # candidate is REJECTED rather than wrongly accepted, and
            # correctness does not depend on re-briefing. Every word of that
            # is still true — and it is about ACCEPTANCE. It says nothing
            # about GUIDANCE, and guidance is what a brief is.
            #
            # WHAT CHANGED THE ECONOMICS: `--propose=defer:`. The argument
            # was written when the only proposer was the free mechanical
            # stub, for which a rejected attempt costs nothing. The proposer
            # is now a person or a model, and MEASURED on the rung-1 draft, a
            # writer who followed the stale field exactly burned all three
            # attempts twice over and the loop returned NO_PROGRESS with the
            # line unresolved — while the correct answer was to ignore the
            # field the harness had just offered. A stale field is cheap to
            # reject and expensive to follow.
            #
            # AND THE STALE HALF CAN BE A FLAG THAT IS ALREADY REPAIRED.
            # On the blind re-run, L1's fix repaired the PAIR, and L2 was
            # then briefed to fix a `SCHEME_VIOLATION` that no longer
            # existed, with 24 offered words every one of which would have
            # broken the rhyme that now held.
            #
            # THE COST IS PAID ONLY WHERE THE DEFECT EXISTS: nothing is
            # re-derived until an accepted proposal has actually moved the
            # draft, so a round that fixes nothing, and the whole of the
            # first line of every round, cost exactly what they did before.
            if lines != brief_lines:
                fresh = reviser.brief(lines, mandate, profile=profile,
                                      blueprint=blueprint,
                                      subdivision=subdivision, assume=assume,
                                      include_offers=False)
                for _b in fresh:
                    _b.round_no = round_no
                # THE FLAGGED LINES MOVE WITH THE DRAFT TOO: an accepted fix
                # can give a line a flag or clear one, so the proposer is told
                # the set on these lines, not the one the round opened with.
                if _pass_opened is not None:
                    _pass_opened(_flagged_line_nos(fresh))
                # `whole` is the rubric `verify()` grades against and it
                # moves with the draft too, so it is re-read here rather
                # than left pointing at the top of the round. Cheap by the
                # same measured argument the first read makes: `brief()`
                # above has just warmed the caches for exactly these lines.
                whole = tuple(f for f in reviser.inspect(
                    lines, mandate, profile=profile, blueprint=blueprint,
                    subdivision=subdivision, assume=assume)["whole"]
                    if f.code not in _TIMING_ONLY)
                brief_lines = list(lines)
                still_open = {x.line_no: x
                              for x in _open_lines(fresh, pursue)
                              if not judged_open or any(f.severity == "flag" or
                                                        f.code in pursue
                                                        for f in x.findings)}
                latest_open = still_open
                if b.line_no not in still_open:
                    # AN EARLIER FIX THIS ROUND CLOSED IT. Asking anyway is
                    # what the stale snapshot used to do: it briefed a line
                    # whose finding was gone and spent a writer's attempt on
                    # it. Recorded rather than skipped in silence — and NOT
                    # as a failed `LineAttempt`, because no attempt was made.
                    resolved_elsewhere.append(b.line_no)
                    _skip(b.line_no, "closed", _last_accept)
                    continue
                b = still_open[b.line_no]
            elif latest_open is not None:
                # THE DRAFT HAS NOT MOVED SINCE THE LAST RE-BRIEF, AND THE
                # LAST RE-BRIEF IS NOT THE ROUND-OPENING ONE (M-210). Read
                # the line's brief off THAT rather than off the snapshot the
                # round opened with. MEASURED on seed 6006: L3 and L4 were
                # accepted, L5's finding was closed by them, and L6 was then
                # briefed with `ANAPHORA_OVERLOAD: 8 of 14 lines open with
                # the same word (lines 3, 4, 5, 6, 11, 12, 13, 14)` printed
                # directly above a rendered draft in which lines 3, 4, 11
                # and 12 no longer open with that word at all — 4 of 14, and
                # under the threshold, so the flag was already gone. Nothing
                # was cached and nothing was wrong with `brief()`; the round
                # simply stopped asking it.
                if b.line_no not in latest_open:
                    resolved_elsewhere.append(b.line_no)
                    _skip(b.line_no, "closed", _last_accept)
                    continue
                b = latest_open[b.line_no]
            # Materialize only the imminent writer question. The assessed
            # finding inventory above still covers every line and is
            # refreshed after every accepted edit; the writer receives the
            # same complete verified brief as an explicit brief request.
            def _asks_group_first(_b):
                return _b.joint_conflict or (
                    _group_declared and rdecl.backtrack_width > 0
                    and _b.field_computed and _b.violated_groups and not _b.candidates)

            def _materialize(_b, *, line_only=False):
                _got = _b
                if not getattr(_b, "offers_requested", True):
                    _exact = reviser.brief(lines, mandate, profile=profile,
                                          blueprint=blueprint, subdivision=subdivision,
                                          assume=assume, target_lines={_b.line_no})
                    _got = next((x for x in _exact if x.line_no == _b.line_no), None)
                    if _got is not None:
                        _got.round_no = round_no
                if line_only and _got is not None and _asks_group_first(_got):
                    return None
                return _got

            _selected_line = b.line_no
            # A declared zero/zero diagnostic run cannot ask either writer.
            # Keep its full assessed obligations, but no candidate menu is
            # consumed. A nonzero backtrack budget still needs exact offers
            # even when the line-attempt budget is zero.
            if not (rdecl.attempts_per_line == 0 and rdecl.backtrack_width == 0):
                b = _materialize(b)
            if b is None:
                resolved_elsewhere.append(_selected_line)
                _skip(_selected_line, "no_finding", ())
                continue
            # A single fixed partner can empty a bounded field just as a
            # conjunction can. Ask the declared group writer first in both
            # cases; M-205's after-exhaustion escalation needlessly spent the
            # single-line budget before releasing those partners. This is
            # scheduling guidance, not proof that no single-line repair exists.
            _group_first = _asks_group_first(b)
            # THE BATCH DOOR (M-236). A proposer that asks a writer one
            # question per process (`defer:`) is handed, before THIS line's
            # first question, the briefs of every open line still ahead of
            # it in the pass — re-briefed against the draft as it now stands,
            # exactly as the walk below would brief them one at a time — so
            # it can ask about all the lines that cannot change each other's
            # answer in ONE suspension. The hook returns when this line's
            # first answer is already on record and raises its suspension
            # otherwise; the walk itself is unchanged, and a proposer without
            # the attribute is asked one line at a time as before. Lines
            # that go to tier 2 first (an empty computed field) are not offered:
            # their first question is a group, not a line.
            # `--attempts=0` asks nothing (the tier-1 dead-end disclosure's
            # own case), so the door stays shut under it too.
            _prefetch = getattr(propose, "prefetch", None)
            if _prefetch is not None and not _group_first \
                    and rdecl.attempts_per_line >= 1:
                _ahead = []
                _seen_b = False
                for _x in pass_briefs:
                    if _x.line_no == b.line_no:
                        _seen_b = True
                        continue
                    if not _seen_b or _x.line_no in touched:
                        continue
                    if latest_open is not None:
                        _x = latest_open.get(_x.line_no)
                        if _x is None:
                            continue
                    # A joint-conflict line is still walked before the lines
                    # behind it, so it is offered: `prefetch` keeps it out of
                    # the batch and lets it block what it relates to.
                    _x._materialize = lambda _candidate=_x: _materialize(
                        _candidate, line_only=True)
                    _ahead.append(_x)
                _prefetch(b, _ahead, lines, whole)
            if _group_first:
                attempt, lines = _try_tier2(
                    reviser, b, lines, mandate, rdecl, blueprint,
                    subdivision, assume, profile, propose_group, whole)
                if attempt.accepted:
                    # Its own line answer, if one is on record, was never
                    # judged: the group rewrite closed it first.
                    _skip(b.line_no, "rewritten", attempt.touched)
                if not attempt.accepted:
                    # M-256: an empty bounded menu does not prove a line
                    # unrepairable. A declined/rejected group cannot consume
                    # the line's attempt either: verify may accept a partial
                    # repair while other existing obligations remain open.
                    # Keep both records and the unchanged tier-1 budget.
                    _group_outcome = ("NOT ASKED" if not attempt.asked
                                      else "unaccepted")
                    attempts.append(attempt)
                    attempt, lines = _try_tier1(
                        reviser, b, lines, mandate, rdecl, blueprint,
                        subdivision, assume, profile, propose, whole)
                    attempt = LineAttempt(
                        attempt.line_no, attempt.tier, attempt.accepted,
                        attempt.tried,
                        f"after tier 2 {_group_outcome}, fell through to tier 1: "
                        + attempt.reason, attempt.touched,
                        asked=attempt.asked)
            else:
                attempt, lines = _try_tier1(
                    reviser, b, lines, mandate, rdecl, blueprint,
                    subdivision, assume, profile, propose, whole)
                # THE ESCALATION (`MISSING.md` M-205). `joint_conflict` was
                # the ONLY door to tier 2, and it is
                # `len(calls) > 1 and not offered and not forbidden` — so a
                # two-member group, which gives its member exactly ONE call,
                # could never open it however unsatisfiable it was, and a
                # place with a non-empty offer could not either however
                # useless every word in it turned out to be. The flag
                # PREDICTS that tier 1 has no move; this asks whether it
                # HAD one. A tier-1 line that came back unaccepted is a line
                # tier 1 could not close, and that is the condition the
                # backtrack exists for — so the group is offered to tier 2
                # in the same round rather than waiting for a prediction
                # that cannot be made for its shape.
                #
                # BOTH RECORDS ARE KEPT, NEVER SUMMED (doctrine 79): tier 1
                # was asked and failed, and tier 2 was then asked; folding
                # them would lose which tier the line was actually closed
                # by, and `RoundResult.attempts` is the census the stop
                # condition reads.
                if not attempt.accepted and not any(
                        f.severity == "flag" or f.code in pursue for f in b.findings):
                    # A coverage-only question has no failed rhyme to drive
                    # the candidate-field backtracker. Retain the reading as
                    # unknown when the writer declines/cannot repair it.
                    attempt = LineAttempt(
                        attempt.line_no, attempt.tier, attempt.accepted, attempt.tried,
                        attempt.reason + "; required reading remains unjudged; "
                        "no failed rhyme was supplied to the tier-2 search",
                        attempt.touched, asked=attempt.asked)
                elif not attempt.accepted and rdecl.backtrack_width < 1:
                    # THE DECLARED COORDINATE COMES FIRST (`MISSING.md`
                    # M-208). `--backtrack=0` SAYS do not backtrack, and
                    # M-205's escalation read only `_group_declared`, so a
                    # caller who had switched tier 2 off was handed a group
                    # brief anyway — a declared coordinate consumed and
                    # ignored, which is the family this file records more
                    # than any other, introduced by the commit that closed
                    # four silent skips. DISCLOSED rather than skipped, for
                    # the same reason the clause below is.
                    attempt = LineAttempt(
                        attempt.line_no, attempt.tier, attempt.accepted,
                        attempt.tried,
                        attempt.reason + "; tier 2 was NOT entered — "
                        "`backtrack_width` is 0, so the caller declared no "
                        "backtrack and the escalation may not substitute "
                        "one",
                        attempt.touched, asked=attempt.asked)
                elif not attempt.accepted and not _group_declared:
                    # DISCLOSED, NOT SKIPPED. This is the one place the
                    # escalation declines to run, and saying nothing here
                    # would make it a fourth silent skip — the exact
                    # species this entry exists to close.
                    attempt = LineAttempt(
                        attempt.line_no, attempt.tier, attempt.accepted,
                        attempt.tried,
                        attempt.reason + "; tier 2 was NOT entered — no "
                        "group proposer was DECLARED, and the backtrack "
                        "rewrites several lines at once, so it is not run "
                        "against a writer the caller did not name "
                        "(pass `propose_group=` to reach it)",
                        attempt.touched, asked=attempt.asked)
                elif not attempt.accepted:
                    attempts.append(attempt)
                    # The pivot's line question was asked on THIS draft (a
                    # rejected answer does not move it), so the group question
                    # may cite it; if it was never asked, it says so (S10).
                    _pq = (f"L{b.line_no}'s line question (attempt "
                           f"{max(attempt.tried, 1)}, round {round_no})"
                           if attempt.asked else "")
                    attempt, lines = _try_tier2(
                        reviser, b, lines, mandate, rdecl, blueprint,
                        subdivision, assume, profile, propose_group, whole,
                        escalated=True, pivot_question=_pq,
                        pivot_reasons=attempt.rejected,
                        pivot_unread=attempt.rejected_unread)
                    attempt = LineAttempt(
                        attempt.line_no, attempt.tier, attempt.accepted,
                        attempt.tried,
                        "after tier 1 found no accepted line, escalated to "
                        "tier 2: " + attempt.reason, attempt.touched,
                        asked=attempt.asked)
            attempts.append(attempt)
            if attempt.accepted:
                if _checkpoint is not None:
                    _checkpoint(lines, round_no, "accepted")
                fixed_this_round.extend(attempt.touched)
                touched.update(attempt.touched)
                _last_accept = tuple(attempt.touched)
                for _t in attempt.touched:
                    _touched_by[_t] = _last_accept
        rounds.append(RoundResult(round_no, attempts,
                                  sorted(fixed_this_round),
                                  sorted(resolved_elsewhere)))
        _barren = _barren + 1 if not fixed_this_round else 0
        if _barren >= _barren_cap:
            return _close(reviser, "no_progress", lines, rounds, flagged,
                          mandate, blueprint, subdivision, assume, profile,
                          input_n=input_n, input_fp=input_fp,
                          pursue=pursue)

    briefs = reviser.brief(lines, mandate, profile=profile,
                           blueprint=blueprint, subdivision=subdivision,
                           assume=assume, include_offers=False)
    unresolved = _open_lines(briefs, pursue)
    return _close(reviser, "round_limit", lines, rounds, unresolved, mandate,
                  blueprint, subdivision, assume, profile,
                  input_n=input_n, input_fp=input_fp, pursue=pursue)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        # RHYME AND FLOOR ONLY, said in the usage line rather than left for a
        # reader to infer from the absence of a flag: this runner takes no
        # `--blueprint`, so meter and song-function are never asked through
        # it. `python3 lyric_harness.py revise FILE MANDATE
        # --blueprint=BP.json` is the surface that reaches them. Every run
        # here also prints the same fact under its own result
        # (`LoopResult.disclosure`), so the two cannot come apart.
        print("usage: python3 quality/loop.py FILE MANDATE\n"
              "       rhyme + slop floor + declared returns only; meter and "
              "song-function need a blueprint, which reaches the loop through "
              "`lyric_harness.py revise ... --blueprint=`", file=sys.stderr)
        sys.exit(2)
    # APPARATUS IS `[Section]`, `--- ` OR `#`, ONE DEFINITION — and this
    # runner was the last holdout after `lyric_harness.py`'s own verbs were
    # centralized onto `load_lyric_lines` (CLAUDE.md, 2026-08-12). Its own
    # inline filter kept only the `[` case, so a `# stage direction` or a
    # `--- TITLE:` note under a section header was fed to this module as sung
    # text: tokenized, rhyme-graded, counted toward the floor's MATTR, and
    # eligible to be handed back to a writer as a line to revise.
    lines_ = load_lyric_lines(sys.argv[1])
    R = Reviser(rdecl=ReviseDeclaration(), writing=True)
    result = revise_loop(R, lines_, sys.argv[2])
    print(result)
    print()
    print("\n".join(result.lines))
