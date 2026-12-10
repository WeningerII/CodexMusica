#!/usr/bin/env python3
"""Regressions for the brief-to-prompt renderer (quality/propose.py).

WHAT IS UNDER TEST IS A CONTRACT, NOT A STYLE. `render_line`/`render_group`
produce prose, and prose cannot be asserted word for word without pinning
every future edit. What IS asserted here is the part a proposer would be
crippled without: that the prompt is REPRODUCIBLE, that every forbidden word
reaches it and reaches it LABELLED forbidden, that the previous attempt's
rejection reaches it, and that whole-draft findings reach it marked as not
this line's to fix. Everything else about the wording is free to change.

Sections:
  1  DETERMINISM, twice over — byte-identical across repeated calls in one
     process, and byte-identical across processes started with DIFFERENT
     `PYTHONHASHSEED`s on a brief whose fields are SETS. That second half is
     doctrine 66 as a test: iterating a set to render is a tie broken by the
     hash seed, and it does not reproduce.
  2  the FORBIDDEN modal set — every word present, every word under the
     heading that says taking it is rejected, and the offered field's own
     cap disclosed rather than silently truncating
  3  `reasons` — the previous attempt's rejection, verbatim, plus which
     attempt this is
  4  whole-draft findings, present as constraints a permitted edit may improve,
     with their evidence
  5  parsing: every supported shape accepted, every ambiguous one REFUSED
     with `None`
  6  `ModelProposer` driving a REAL `revise_loop` end to end, twice: a stub
     that answers off the prompt's own offered field reaches SUCCESS, and a
     stub that takes a FORBIDDEN word is REJECTED by `verify()` — which is
     what makes the prompt's constraint text load-bearing rather than
     decorative. The second run also proves the rejection travels back INTO
     the next prompt.
  7  tier 2: the pair prompt states the situation `Brief.joint_conflict`
     actually describes (the MANDATE is what needs revising), carries both
     lines and both option lists, and round-trips through
     `ModelProposer.propose_group`.

THE FORBIDDEN BLOCK IS LOAD-BEARING, AND THAT WAS MEASURED, NOT ASSERTED.
Replacing `render_line`'s `FORBIDDEN — do not end L{n} on any of these`
heading with a bare `AVOID` and re-running kills FOUR checks: two in section
2 (the words are no longer inside a block that says taking one is rejected)
and two in section 6b (the stub can no longer find a forbidden word to take,
so `verify()` never fires the modal rule and the rejection never reaches the
retry prompt). A prompt section nothing would notice the loss of is
decoration, and this one is not.

COST, MEASURED rather than estimated. Section 6 is the only slow part: two
real `revise_loop` runs over the same 4-line fixture `quality/test_loop.py`
uses. Timed per section on this machine — 29.7s for the SUCCESS run (which
pays for building the `Reviser` and its lexicon, then re-briefs the result
with a second fresh one) and 17.2s for the rejection run, against 0.1s for
sections 1-5, 7 and 7b PUT TOGETHER: everything outside section 6 builds no
`Reviser`, touches no lexicon and reads no data file, because
`quality/propose.py` imports nothing but `re`. Whole file: 40-44s with the
machine to itself, 48s measured while `quality/test_loop.py` ran beside it.

SINCE THE LINES ARE DRAWN (the block under the stand-ins), that is no longer
the whole cost: choosing the two drafts runs the engine before section 1,
one `brief()` for each candidate looked at and one loop for each candidate
kept, and the file no longer runs without the lexicon.

Run: python3 quality/test_propose.py
"""

import hashlib
import os
import re
import json
import subprocess
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality import propose  # noqa: E402
from quality.propose import (ModelProposer,  # noqa: E402
                             parse_line, parse_group, render_line,
                             render_group)
from quality import corpus_lines as CL  # noqa: E402
from quality.fixtures import drawn_blueprints as DB  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


# -- stand-ins ----------------------------------------------------------
# `quality/propose.py` imports neither `revise` nor `loop` and reads every
# field with a `getattr` default, so these three classes are enough to
# render. Sections 6-7 use the REAL `Brief` a real `Reviser` mints, which is
# what keeps these from drifting into a shape nothing produces.

class F:
    """A `quality.floor.Finding` stand-in: the five fields render reads."""
    def __init__(self, code, severity, message, evidence, locations=()):
        self.code, self.severity = code, severity
        self.message, self.evidence = message, evidence
        self.locations = list(locations)


class B:
    """A `quality.revise.Brief` stand-in."""
    def __init__(self, **kw):
        self.line_no = kw.get("line_no", 1)
        self.text = kw.get("text", "")
        self.findings = kw.get("findings", [])
        self.must_rhyme_with = kw.get("must_rhyme_with")
        self.candidates = kw.get("candidates", [])
        self.forbidden_modal = kw.get("forbidden_modal", [])
        #: The incumbent rule's own field since 2026-08-16 — see
        #: `quality/revise.py`'s `Brief`. Defaulted so every existing stub
        #: below keeps rendering, which is also the hazard: the renderer
        #: reads it through `getattr`, so a stub that forgets it produces an
        #: empty block rather than an error.
        self.forbidden_incumbent = kw.get("forbidden_incumbent", "")
        self.field_computed = kw.get("field_computed", False)
        #: WHICH CAUSE EMPTIED A COMPUTED HEAD (`MISSING.md` M-310,
        #: 2026-09-24) — one of `revise.EMPTY_HEAD_CAUSES`, or "" when the
        #: stand-in states none. `render_line` reads it through `getattr`,
        #: so a stand-in without it renders the no-cause sentence on every
        #: fixture; §7c below pins it here.
        self.empty_head_cause = kw.get("empty_head_cause", "")
        self.offers_requested = kw.get("offers_requested", True)
        self.keep = kw.get("keep", [])
        self.must_answer = kw.get("must_answer", [])
        #: Labels among `must_answer` whose mandate is REQUIRE_RETURN, added
        #: 2026-08-17 for the same reason as `forbidden_incumbent` above and
        #: caught by the same guard in §7c. `must_answer` carries the group
        #: but not the KIND of requirement, so without this the renderers
        #: printed "must rhyme with" over a declared verbatim return.
        self.return_groups = kw.get("return_groups", ())
        #: The rule each declared group is graded by, as printable rows
        #: (bug hunt 2026-11-20, finding 2). `_mandate_block` reads it
        #: through `getattr`; without it every group renders as the default
        #: obligation, which is the defect the field was added for.
        self.group_rules = kw.get("group_rules", {})
        self.return_members = kw.get("return_members", ())
        self.joint_conflict = kw.get("joint_conflict", False)
        #: WHAT EACH CALL CAN BE ANSWERED BY WHEN THE CONJUNCTION IS EMPTY
        #: (`MISSING.md` M-202, 2026-09-03) — caught by §7c below the moment
        #: `Brief` grew it, which is the third time that guard has paid for
        #: itself. `_mandate_block` reads it through `getattr`, so a
        #: stand-in without it renders the "every call was asked on its own
        #: and came back empty" branch on a fixture whose calls the pool
        #: answers — no error, no red, and the suite pinning the wrong half
        #: of a two-branch sentence.
        self.partial_by_call = kw.get("partial_by_call", ())
        #: WORDS THE BAND ADMITTED AND THE DECLARED RELATION REFUSED
        #: (`MISSING.md` M-204, 2026-09-03) — and §7c below caught this one
        #: too, which is the FOURTH field that guard has paid for. Without
        #: it `render_line` reads `getattr(brief, "schema_refused", ())`,
        #: gets nothing, and the "why the offer is short" sentence renders
        #: on no fixture in this file — no error, no red, and the suite
        #: pinning a prompt that a narrowed offer never produces.
        self.schema_refused = kw.get("schema_refused", ())
        #: WORDS THE BAND ADMITTED THAT THE GRADER COULD NOT JUDGE
        #: (`MISSING.md` M-315) — the FIFTH field §7c has paid for, and it
        #: caught this one within the hour: the field went on `Brief` and not
        #: here, so `render_line`'s `getattr` came back empty and the new
        #: "the grader could no longer JUDGE this pair" sentence rendered on
        #: no fixture in this file. Its own field beside `schema_refused`
        #: because that one's sentence names a DECLARED relation and this
        #: case has none (doctrine 79).
        self.grader_refused = kw.get("grader_refused", ())
        #: THE POINTER AN EMPTY OFFER OWES (`MISSING.md` M-246, 2026-09-05),
        #: and §7c below is what forces it here: `render_line` reads it
        #: through `getattr`, and a stand-in without it renders the OLD
        #: case-(c) sentence — the one that named no move — on every
        #: fixture, no error, no red. Defaulted empty: an offer that is
        #: not empty owes nothing.
        self.offer_emptied_by_ban = kw.get("offer_emptied_by_ban", "")
        #: THE VOWEL-BAND DOOR'S COUNT (`MISSING.md` M-257, round 24):
        #: `render_line` reads it through `getattr` and says, before the
        #: list, that the offered words share the call's vowel and not its
        #: rhyme. Defaulted 0: an offer from the rhyme band owes nothing.
        self.field_widened = kw.get("field_widened", 0)
        #: THE PLACEMENT, added 2026-08-24 — and it was §7c below that found
        #: it, on the first CI run after the workflow started parsing again.
        #: `Brief` grew `slot`/`slot_conflict` at `9ad2dad` (`MISSING.md`
        #: M-67, placement stops being the end-rhyme projection) and
        #: `quality/propose.py` read NEITHER, so every prompt told the writer
        #: to change the END word whatever the mandate bound. Defaulted to
        #: None, which `slot_phrase` renders exactly as this module always
        #: rendered it.
        self.slot = kw.get("slot")
        self.slot_conflict = kw.get("slot_conflict", False)
        #: THE ROUND (`MISSING.md` M-183) and THE PER-PLACE FIELDS (M-184),
        #: both 2026-09-01, both caught by §7c below the moment `Brief` grew
        #: them. `round_no` is read by the recording proposers, not by any
        #: renderer; the four M-184 fields are what `_mandate_block` reads to
        #: say where each group binds the line and whether it holds, so a
        #: stand-in without them renders the old PIVOT sentence — no error,
        #: no red — which is exactly the failure this guard exists for.
        self.round_no = kw.get("round_no", 0)
        self.fields_by_slot = kw.get("fields_by_slot", {})
        self.group_slots = kw.get("group_slots", {})
        self.violated_groups = kw.get("violated_groups", ())
        #: THE HOLDING-BUT-NOTED GROUPS (2026-10-02): read by
        #: `_mandate_block` so a pair that holds with a pursued note is not
        #: labelled VIOLATED.
        self.noted_groups = kw.get("noted_groups", {})
        self.slot_groups = kw.get("slot_groups", ())
        #: THE SCREENED-OUT RHYMES (M-185, the same day): read by
        #: `render_line` to say why the menu is short.
        self.screened_out = kw.get("screened_out", ())
        self.field_declaration = kw.get(
            "field_declaration", "field_depth=complete pool, "
                                 "field_band='grader'")


class SF:
    """A `quality.revise.SlotField` stand-in — the two fields `_mandate_block`
    reads off it (`MISSING.md` M-202).

    `_mandate_block` counts "N of M call(s) here answerable" off the
    SlotField the joint-conflict flag came from, NOT off `must_answer`: a
    line bound at two PLACES answers calls at both, and counting those would
    name a place the sentence is not about — M-184's own defect, one
    renderer over.
    """

    def __init__(self, calls, joint_conflict=True):
        self.calls = tuple(calls)
        self.joint_conflict = joint_conflict


class AS:
    """A `quality.loop.AnchorSlot` stand-in — one non-pivot member."""
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


class PB:
    """A `quality.loop.GroupBrief` stand-in — the field list agreed with the
    sibling that owns `loop.py`. Built here rather than imported so this
    suite does not depend on that module's dataclass having landed.

    `proposal_for` is implemented rather than stubbed, because it is the ONE
    place the pivot/anchor split is resolved and a stand-in that answered it
    differently would let `render_group`/`parse_group` pass against a mapping
    production does not use (doctrine 1)."""
    def __init__(self, **kw):
        self.anchors = ()
        self.pivot_slot = None
        self.whole_repair = False
        self.mandate_description = ""
        for k, v in kw.items():
            setattr(self, k, v)

    def proposal_for(self, line_no):
        if line_no == getattr(self, "pivot_line_no", None):
            return (self.pivot_text, self.pivot_word, self.pivot_slot)
        for a in self.anchors:
            if a.line_no == line_no:
                return (a.text, a.word, getattr(a, "slot", None))
        return None


# -- the drawn words and lines -------------------------------------------
#
# NOTHING BELOW IS WRITTEN HERE (the owner's ruling of 1 Dec 2026). Every
# line and every lyric word this file renders, parses or sends to a loop is
# a seeded draw from the song collection through `quality/corpus_lines.py`:
# `LYRIC_DRAW_SEED` picks another set, and the set in use is printed once
# when the file runs. What stays typed is what is not a lyric: the marks a
# parse case is about (a fence, a `LINE:` marker, a quotation mark, an
# apostrophe), the chat a stub model wraps round its answer, and the
# one-letter placeholders of the set-order checks.
#
# HOW EACH IS CHOSEN.
#   - The two drafts the real loops run on come from the builders in
#     `quality/fixtures/drawn_blueprints.py` (BB8's, shared with
#     `quality/test_loop.py`), each narrowed here by a CONTROL RUN that reads
#     the engine's objects and never a prompt: `_object_run_closes` for the
#     four-line draft, `_object_run_reaches_tier_2` for the three-line one.
#     What those runs establish is a PREMISE of sections 6 and 7d. Their
#     subject is the other route, the same loop driven by a stub that is
#     handed nothing but the prompt, and every result asserted there is
#     about that route.
#   - A stand-in brief's word lists (`candidates`, `forbidden_modal`, the
#     words a search proposed) are lists the prompt must NOT print. Their
#     words are drawn from the collection's line-end words and kept only when
#     no draft line holds them and no string of the modules that write a
#     prompt does, so "the word is not in the prompt" can only
#     fail because a renderer printed the list. The written fixture's modal
#     list began with the line's own end word; a drawn end word can be a
#     word some prompt sentence uses, so the incumbent is carried in its own
#     field alone, as `brief()` carries it.
#   - The lines the parser is shown are letters and spaces alone, so the
#     marks of each case are the only marks in it.

_LETTERS = re.compile(r"[A-Za-z][A-Za-z ]*")


def _plain_line(words):
    base = CL.filter_from(words=words, is_readable=True)
    return lambda line: base(line) and _LETTERS.fullmatch(line) is not None


def _end(line):
    return CL.words_of(line)[-1]


def _calls_of(brief):
    """The words a brief's line must answer, in the order the brief holds
    them: what the mandate block of its prompt is rendered from."""
    return [word for _label, _members, partners in brief.must_answer
            for _n, word in partners]


def _oracle_offer(R, text, calls):
    """-> words a test may swap in for `text`'s end word: the engine's own
    joint field over `calls`, consulted here as an oracle and never shown
    to the writer by the system."""
    from lyric_harness import raw_final_token
    if not text or not calls:
        return []
    here = (raw_final_token(text) or "").lower()
    offered, _head = R.joint_field(calls, exclude=(here,))
    return [w for w in offered if w != here]


class _Runaway(BaseException):
    """A control run asked more questions than any run that closes needs.
    Not an `Exception`, so no handler inside the loop can take it for a
    writer's failure and carry on."""


#: The most questions a control run may ask before it is stopped and its
#: draft passed over. A run that closes asks two (the four-line draft) or a
#: handful (tier 2). `revise_loop` has no bound of its own by default
#: (`max_rounds` is None), and on some drawn three-line drafts the
#: object-driven tier-2 run asks the same four group questions in a cycle
#: without end: seen at seed 3, 1,129 questions in 110 seconds and still
#: going. That is the engine's to fix; this only keeps the draw from waiting
#: on it.
MOST_QUESTIONS = 24
#: The same stop for the two runs under test, the ones driven by a stub that
#: reads the prompt (sections 6 and 7d), set far above anything a run that
#: ends asks: with a renderer fault planted, the 7d run asked about fifty
#: prompts and ended by itself, and its own checks then said what was wrong.
#: Past this the run is stopped and the section fails on a check that says
#: so, where it would otherwise sit until the CI job's time limit.
MOST_PROMPTS = 200


def _object_writer(oracle):
    """A line writer that reads the `Brief` OBJECT and never a prompt: on
    its k-th question for a line it swaps in the k-th word the oracle
    offers for the brief's own calls. Section 6's stub does the same from
    the prompt alone."""
    from quality.loop import swap_end_word
    asked = {}

    def write(brief, lines, attempt, reasons=None, whole=()):
        write.questions += 1
        if write.questions > MOST_QUESTIONS:
            raise _Runaway()
        offered = _oracle_offer(oracle, brief.text, _calls_of(brief))
        if not brief.text or not offered:
            return None
        k = asked.get(brief.text, 0)
        asked[brief.text] = k + 1
        return swap_end_word(brief.text, offered[min(k, len(offered) - 1)])
    write.questions = 0
    return write


_SOURCES = []


def _prompt_sources():
    """The lower-cased text of the modules whose strings reach a prompt."""
    if not _SOURCES:
        text = ""
        for name in ("propose.py", "plan.py", "loop.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                text += f.read().lower()
        _SOURCES.append(text)
    return _SOURCES[0]


_ORACLE = []


def _oracle():
    """One plain `Reviser` for every oracle question the draws ask."""
    if not _ORACLE:
        from quality.revise import Reviser
        _ORACLE.append(Reviser())
    return _ORACLE[0]


def _object_run_closes(fx, why):
    """The premise of section 6: driven by the brief objects, the loop
    fixes exactly L1 and L2 of this draft, each on the first word it is
    offered (two questions asked), ends in success with nothing unresolved
    and no whole-draft flag, and leaves L3 and L4 as drawn. And of 6b: the
    oracle's modal head for the word L1 must answer holds a word L1 does
    not end on. A draft that fails is passed over with what failed, in
    `why`."""
    from quality.loop import revise_loop
    ends = [_end(line) for line in fx.lines]
    writer = _object_writer(_oracle())
    try:
        res = revise_loop(fx.reviser(), fx.lines, "ABAB", propose=writer)
    except _Runaway:
        why.append(f"kept by the builder, passed over here: the "
                   f"object-driven run was stopped after {MOST_QUESTIONS} "
                   f"questions")
        return False
    fx.object_run = res
    fixed = sorted(res.rounds[0].fixed_lines) if res.rounds else []
    failed = [name for name, ok in (
        (f"stop reason {res.stop_reason!r}", res.stop_reason == "success"),
        (f"fixed {fixed}", fixed == [1, 2]),
        (f"{writer.questions} question(s) asked", writer.questions == 2),
        (f"{len(res.unresolved)} line(s) unresolved", not res.unresolved),
        (f"{len(res.whole_flags)} whole-draft flag(s)", not res.whole_flags),
        ("L3 or L4 changed", res.lines[2:] == fx.lines[2:]),
        ("the oracle's modal head holds no other word",
         any(w != ends[0] for w in _oracle().modal_head(ends[2]))),
    ) if not ok]
    if failed:
        why.append("kept by the builder, passed over here: the object-driven "
                   "run gave " + ", ".join(failed))
    return not failed


def _object_run_reaches_tier_2(lines):
    """The premise of section 7d: the default grade answers both pairs of
    this draft and finds both violated, and the loop driven by the
    OBJECT-reading group writer accepts a tier-2 attempt on it.
    -> (what failed, that run): an empty list when the premise is met."""
    from quality.loop import default_propose_group, revise_loop
    from quality.revise import Reviser
    from quality.schemes import mandate
    broad = _oracle().grade(lines, [[1, 3], [2, 3]])
    violated = [tuple(v['lines']) for v in broad['violations']]
    if (broad['refusals'] or broad['pairs_refused']
            or violated != [(1, 3), (2, 3)]):
        return [f"the default grade refuses {broad['pairs_refused']} pair(s) "
                f"and finds {violated} violated"], None
    declared = mandate([[1, 3], [2, 3]], n_lines=3,
                       default_relation='class:RHYME')
    def group_writer(gb):
        group_writer.questions += 1
        if group_writer.questions > MOST_QUESTIONS:
            raise _Runaway()
        return default_propose_group(gb)
    group_writer.questions = 0
    try:
        base = revise_loop(Reviser(), lines, declared,
                           propose_group=group_writer)
    except _Runaway:
        return [f"the object-driven run was stopped after {MOST_QUESTIONS} "
                f"group questions"], None
    if not any(a.accepted and a.tier == 2
               for rr in base.rounds for a in rr.attempts):
        return [f"the object-driven run accepts no tier-2 attempt (stop "
                f"reason {base.stop_reason!r})"], base
    return [], base


def _draw():
    D = types.SimpleNamespace(seed=CL.seed(), why_cliche=[], why_conflict=[],
                              cliche=None, conflict=None, tier2_run=None,
                              absent=[])
    D.cliche = DB.cliche_draft(
        "propose/cliche", lambda fx: _object_run_closes(fx, D.why_cliche),
        D.why_cliche)
    for lines in DB.conflict_drafts("propose/conflict", _oracle(),
                                    D.why_conflict):
        failed, run = _object_run_reaches_tier_2(lines)
        if not failed:
            D.conflict, D.tier2_run = list(lines), run
            break
        D.why_conflict.append("kept by the builder, passed over here: "
                              + ", ".join(failed))
    if D.cliche is None or D.conflict is None:
        return D
    # The lines the parser, the batch question and the repair question are
    # shown: letters and spaces alone, all different. DRAWN 2026-12-10 (typed
    # words, round 3): ~~[:21]~~ -> [:25], four more for the lines that were
    # typed in sections 1 and 7b; the 26 drawn are unchanged, so every line
    # dealt before is dealt as it was.
    D.plain = list(dict.fromkeys(
        CL.lines(26, "propose/plain", _plain_line("5-8"))))[:25]
    if len(D.plain) < 25:
        raise AssertionError(
            f"PREMISE: 25 different lines among the 26 drawn plain lines, "
            f"got {len(D.plain)} (LYRIC_DRAW_SEED={D.seed})")
    drafts = " ".join(D.cliche.lines + D.conflict + D.plain).lower()
    sources = _prompt_sources()

    # Drawn first by length alone, then kept when absent: asking the whole
    # word pool whether the sources hold each word costs half a minute.
    drawn = CL.draw_words(160, "propose/absent",
                          lambda w: len(w) >= 5 and w.isalpha())
    D.absent = [w["word"] for w in drawn
                if w["word"] not in drafts and w["word"] not in sources][:36]
    return D


D = _draw()
if D.cliche is None or D.conflict is None or len(D.absent) < 36:
    print(f"drawn at LYRIC_DRAW_SEED={D.seed}")
    check("a drawn four-line draft exists whose two declared stock pairs "
          "open L1 and L2 and nothing else, and which the object-driven "
          "loop closes", D.cliche is not None, "; ".join(D.why_cliche))
    check("a drawn three-line draft exists whose third line no word can "
          "answer, and on which the object-driven loop accepts a tier-2 "
          "attempt", D.conflict is not None, "; ".join(D.why_conflict))
    if D.cliche is not None and D.conflict is not None:
        check("36 of 160 drawn words are in no draft line and no prompt "
              "string", False, f"{len(D.absent)} kept")
    print("=" * 62)
    print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
    sys.exit(1)

#: The three-line draft: L3 sits in group A with L1 and in group B with L2.
DRAFT = D.conflict
T1, T2, T3 = (_end(line) for line in DRAFT)
#: The four-line draft and its end words; L1/L3 and L2/L4 are the two
#: declared stock pairs.
CLICHE = D.cliche.lines
E1, E2, E3, E4 = (_end(line) for line in CLICHE)
PAIRS_EVIDENCE = f"{E1}/{E3}; {E2}/{E4}"
#: Words no draft line and no prompt string holds, dealt out by role.
_A = iter(D.absent)
CANDIDATES = [next(_A) for _ in range(4)]
MODAL = [next(_A) for _ in range(4)]
PARTIAL_1 = tuple(next(_A) for _ in range(3))
PARTIAL_2 = tuple(next(_A) for _ in range(3))
PIVOT_WORD, PIVOT_ALSO = next(_A), [next(_A), next(_A)]
ANCHOR_WORD, ANCHOR_ALSO = next(_A), (next(_A), next(_A))
SEEDED_CANDIDATES = [next(_A) for _ in range(6)]
SEEDED_MODAL = [next(_A) for _ in range(4)]
UNLISTED = [next(_A) for _ in range(4)]
SWAPPED_END, OTHER_CALL = next(_A), next(_A)
#: Letters-and-spaces lines: nine for the parse cases, three for the repair
#: question, eight for the batch question, one to quote speech from, one a
#: stand-in brief's line, two a chat reply's rows, and one a group reply's
#: only row.
(GOOD, SECOND, THIRD, FOURTH, FIFTH, SIXTH, X, Y, Z) = D.plain[:9]
REPAIR = tuple(D.plain[9:12])
EIGHT = D.plain[12:20]
SPOKEN = D.plain[20].split()
LISTED_LINE = D.plain[21]
CHAT_ROWS = tuple(D.plain[22:24])
ONLY_ROW = D.plain[24]



def _passed_over(why):
    """Candidates passed over: the builder adds a second line for one the
    caller's premise rejects, which is not counted twice."""
    return sum(1 for w in why if not w.startswith("candidate rejected"))


print(f"drawn at LYRIC_DRAW_SEED={D.seed}")
print(f"  three-line draft, passed over {_passed_over(D.why_conflict)}: "
      f"{DRAFT}")
print(f"  four-line draft, passed over {_passed_over(D.why_cliche)}: "
      f"{CLICHE}")
for _why in D.why_conflict + D.why_cliche:
    print(f"    passed over: {_why}")
print(f"  words held out of every prompt: {D.absent}")
print(f"  plain lines: {D.plain}")

PIVOT_BRIEF = B(
    line_no=3, text=DRAFT[2],
    findings=[F("SCHEME_VIOLATION", "flag",
                "L1 and L3 are both in group A [1, 3] but do not stand in the relation it requires",
                f"NO_RELATION (score 0.118; '{T1}' ~ '{T3}')", [1, 3])],
    # `forbidden_modal=[<the incumbent>]` UNTIL 2026-08-16, which encoded a
    # Brief `brief()` can no longer emit: on a joint-conflict pivot the modal
    # head is empty BY CONSTRUCTION (`joint_conflict` is `not candidates and
    # not forbidden_modal`), so the only exclusion such a line ever carries
    # is its INCUMBENT — which is now its own field. Nothing went red on the
    # old spelling, which is exactly why it had to be moved deliberately: a
    # stub that renders a state production cannot reach tests the renderer
    # against a shape no writer will ever see.
    candidates=[], forbidden_modal=[], forbidden_incumbent=T3,
    # `field_computed=True` is the whole point of this fixture's shape: a
    # joint conflict means `joint_field` RAN over both call words and came
    # back empty, so the empty-head branch must NOT say "no modal head was
    # computed" here. It said exactly that until 2026-08-16, eleven lines
    # under this same prompt's "nothing in the lexicon answers all of those
    # groups at once" — the prompt contradicting itself.
    field_computed=True, keep=[],
    # The cause `brief()` states for this shape (2026-09-24, M-310): an
    # empty offer at a joint conflict is NO_ANSWER, read off the brief's
    # own lists by `Reviser.empty_head_cause`.
    empty_head_cause="NO_ANSWER",
    must_answer=[("A", [1, 3], [(1, T1)]),
                 ("B", [2, 3], [(2, T2)])],
    joint_conflict=True,
    # M-202, 2026-09-03. The two call words share no rhyme, so the
    # CONJUNCTION over them is empty — which is what `joint_conflict` says
    # and all it says. Each call SEPARATELY is answered by the pool, and
    # until this field existed the prompt printed neither list and told the
    # writer the search was finished. The two entries below are the shape
    # `brief()` emits, and the SlotField stand-in beside them is what the
    # renderer counts "N of M calls answerable" off.
    fields_by_slot={None: SF((T1, T2))},
    partial_by_call=((T1, PARTIAL_1), (T2, PARTIAL_2)))

PLAIN_BRIEF = B(
    line_no=1, text=CLICHE[0],
    findings=[F("CLICHE_PAIR", "flag", "2 rhyme pair(s) on the stock list",
                PAIRS_EVIDENCE, [1, 2])],
    candidates=list(CANDIDATES),
    forbidden_modal=list(MODAL),
    # THE INCUMBENT, ADDED 2026-08-16. Without it this fixture rendered a
    # `Brief` shape `brief()` cannot emit — every real briefed line with a
    # field carries an incumbent — and the ENTIRE writer-facing statement of
    # rule 2 could be deleted with this suite fully green. `class B`'s field
    # list is pinned to `Brief` by §7c, but a pinned CLASS says nothing about
    # an INSTANCE that leaves the field at its default.
    forbidden_incumbent=E1,
    field_computed=True,
    keep=[3, 4],
    must_answer=[("A", [1, 3], [(3, E3)])])

WHOLE = [F("LEXICAL_MONOTONY", "flag",
           "vocabulary repeats more than human verse did in calibration",
           "MATTR 0.757 < 0.7568 (human 5th percentile, section profile)"),
         F("UNIFORM_LINE_LENGTH", "note",
           "every line is close to the same length",
           "line-length CV 0.047 < 0.0525")]


# -- 1. determinism -----------------------------------------------------

#: Rendered in a SUBPROCESS, twice, under different `PYTHONHASHSEED`s. Every
#: collection here is a `set` on purpose: a renderer that iterates one is
#: emitting an order the hash seed picked, which is doctrine 66's "tie broken
#: by iterating a set" and does not reproduce. The stand-ins are redefined
#: inline because the child process gets no state from this one; the drawn
#: line and words reach it as one JSON argument, and the child builds its
#: sets from those lists.
_SEEDED = r'''
import hashlib, json, sys
sys.path.insert(0, %r)
from quality.propose import render_line

class F:
    def __init__(self, code, severity, message, evidence, locations=()):
        self.code, self.severity = code, severity
        self.message, self.evidence = message, evidence
        self.locations = list(locations)

GIVEN = json.loads(sys.argv[1])

class B:
    line_no = 2
    text = GIVEN["text"]
    findings = {F("CLICHE_PAIR", "flag", "on the stock list", GIVEN["pair"]),
                F("ANAPHORA_OVERLOAD", "flag", "3 of 4 lines open the same",
                  GIVEN["opening"])}
    candidates = set(GIVEN["candidates"])
    forbidden_modal = set(GIVEN["modal"])
    keep = {4, 3, 1}
    must_answer = []
    must_rhyme_with = (4, GIVEN["partner"])
    joint_conflict = False
    field_declaration = "field_depth=complete pool, field_band='grader'"

whole = {F("LEXICAL_MONOTONY", "flag", "repeats", "MATTR 0.757"),
         F("FUNCTION_WORD_HEAVY", "flag", "filler", "ratio 0.62")}
p = render_line(B(), ["a", "b", "c", "d"], whole=whole, attempt=2,
                reasons=["nothing was fixed", GIVEN["reason"]])
sys.stdout.write(hashlib.sha256(p.encode()).hexdigest())
'''


def _render_under_seed(seed):
    env = dict(os.environ, PYTHONHASHSEED=str(seed))
    root = os.path.join(HERE, "..")
    given = {"text": CLICHE[1], "pair": f"{E2}/{E4}", "partner": E4,
             "opening": f"opening '{CLICHE[1].split()[0].lower()}' at 75%",
             "candidates": SEEDED_CANDIDATES, "modal": SEEDED_MODAL,
             "reason": f"L2 took the modal '{SEEDED_MODAL[0]}'"}
    out = subprocess.run([sys.executable, "-c", _SEEDED % root,
                          json.dumps(given)],
                         capture_output=True, text=True, env=env, timeout=120)
    if out.returncode != 0:
        return f"CRASH: {out.stderr[-400:]}"
    return out.stdout.strip()


def test_render_is_deterministic():
    print("\n1. DETERMINISM — the same brief renders byte-identically, and "
          "goes on doing so under a different hash seed")
    a = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                    reasons=["nothing was fixed"])
    b = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                    reasons=["nothing was fixed"])
    check("two calls in one process are byte-identical", a == b,
          f"{len(a)} chars")

    digests = [_render_under_seed(s) for s in (0, 1, 4242)]
    check("three processes with PYTHONHASHSEED 0/1/4242 agree, on a brief "
          "whose findings, candidates, forbidden set and keep list are all "
          "SETS -- a renderer that iterated one would differ here",
          len(set(digests)) == 1 and not digests[0].startswith("CRASH"),
          digests)

    # ...and the same rendering is INSENSITIVE to the order a set was built
    # in, which is the other half of the same guarantee: sorting is what
    # makes it reproducible, not luck about insertion order.
    s1 = B(line_no=1, text="x", candidates={"b", "a"}, keep={2, 1},
           forbidden_modal=["z"], findings=[])
    s2 = B(line_no=1, text="x", candidates={"a", "b"}, keep={1, 2},
           forbidden_modal=["z"], findings=[])
    check("two sets built in opposite orders render the same text",
          render_line(s1, ["x", "y"]) == render_line(s2, ["x", "y"]))

    # AND THE ORDER IS READ OFF THE PRINTED VALUES, NEVER OFF AN ADDRESS.
    # `_ordered`'s fallback was `sorted(seq, key=str)` under a docstring
    # calling that "still reproducible"; `str(x)` on a class inheriting
    # `object.__repr__` is its MEMORY ADDRESS, so a set of findings sorted by
    # where the allocator put them. It varied run to run rather than by hash
    # seed, so the three-seed check above could not name it and went red
    # intermittently instead (CI run #966). The stand-in `F` here is exactly
    # such a class, on purpose -- it is what exercises the fallback.
    a = F("B_CODE", "flag", "m", "e")
    b = F("A_CODE", "note", "m", "e")
    check("the fallback orders un-orderable members by their PRINTED "
          "coordinates, so the same two findings sort the same way whatever "
          "their addresses",
          [f.code for f in propose._ordered({a, b})] == ["A_CODE", "B_CODE"]
          and [f.code for f in propose._ordered({b, a})] == ["A_CODE", "B_CODE"])

    # THE DOCTRINE-20 HALF. A member carrying none of those coordinates and no
    # value `__repr__` can be put in NO reproducible order, and the honest
    # answer is a refusal -- ordering it by address would look exactly like
    # having ordered it.
    class Opaque:
        pass
    try:
        propose._ordered({Opaque(), Opaque()})
        refused, why = False, "returned an order"
    except propose.UnorderableMember as exc:
        refused, why = True, str(exc)[:60]
    check("a member with no printed coordinate and no value __repr__ is "
          "REFUSED rather than ordered by where it happens to sit in memory",
          refused, why)

    # ...and the refusal is NOT overbroad: a class with a real `__repr__` is
    # a value and still orders, so the rule costs nothing to types that can
    # answer it.
    class Valued:
        def __init__(self, n):
            self.n = n
        def __repr__(self):
            return f"Valued({self.n})"
    check("a member with a value __repr__ and no coordinates still orders",
          [v.n for v in propose._ordered({Valued(2), Valued(1)})] == [1, 2])

    # NO WORD LIST IS RENDERED (2026-10-27, D6 on #519), even from a
    # stand-in that still carries `candidates`/`forbidden_modal`: the prompt
    # states the rule and the findings, never which words to use or avoid.
    # DRAWN 2026-12-10 (typed words, round 3): ~~text="x", ["x"]~~ and its
    # incumbent ~~"x"~~: a drawn plain line, and its own last word.
    listed = render_line(
        B(line_no=1, text=LISTED_LINE, candidates=UNLISTED[:2],
          forbidden_modal=UNLISTED[2:],
          forbidden_incumbent=_end(LISTED_LINE)), [LISTED_LINE])
    check("a brief's word lists are not rendered: no OFFERED, FORBIDDEN or "
          "word-already-there block, and none of the words",
          not any(w in listed for w in (*UNLISTED, "OFFERED", "FORBIDDEN",
                                        "THE WORD ALREADY THERE")), listed)


# -- 2. the forbidden modal set -----------------------------------------

def _section(prompt, head):
    """-> the text of the prompt block starting at `head`, up to the next
    blank line followed by a non-indented heading."""
    lines = prompt.split("\n")
    for i, row in enumerate(lines):
        if row.startswith(head):
            out = [row]
            for row2 in lines[i + 1:]:
                if row2 and not row2.startswith(" "):
                    break
                out.append(row2)
            return "\n".join(out)
    return ""


def test_forbidden_words_are_present_and_labelled():
    print("\n2. NO WORD LISTS — a brief's candidate field, modal head and "
          "incumbent never reach the prompt (2026-10-27, D6 on #519)")
    p = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE)
    # The line, its mandate and the grader's findings quote the draft's own
    # words; nothing else in the prompt may name a word from either list.
    rest = p
    for h in ("THE LINE TO REVISE", "THE RHYME MANDATE",
              "WHAT THE GRADER FOUND", "WHOLE-DRAFT FINDINGS"):
        rest = rest.replace(_section(p, h), "")
    words = (list(PLAIN_BRIEF.candidates) + list(PLAIN_BRIEF.forbidden_modal))
    shown = [w for w in words if re.search(rf"\b{re.escape(w)}\b", rest)
             and not any(re.search(rf"\b{re.escape(w)}\b", t) for t in DRAFT)]
    check("no offered or forbidden word appears outside the grader's own "
          "findings, though the brief carries both lists",
          not shown, f"shown {shown}")
    check("no OFFERED, FORBIDDEN or word-already-there block is rendered",
          not any(_section(p, h) for h in
                  ("OFFERED", "FORBIDDEN", "THE WORD ALREADY THERE")))
    check("the rules no longer promise a rejection for moving onto a word",
          "MOVES TO is not one of the FORBIDDEN" not in p
          and "REJECTED OUTRIGHT" not in p)
    jc = render_line(PIVOT_BRIEF, DRAFT)
    check("a joint-conflict pivot is not told about a modal head or a "
          "bounded search either",
          "modal head" not in jc and "bounded search" not in jc)


# -- 3. the previous rejection ------------------------------------------

def test_reasons_reach_the_prompt():
    print("\n3. REASONS — why the last attempt was rejected reaches the "
          "next prompt, verbatim")
    reasons = [f"L1 took the modal candidate '{MODAL[0]}' — it passes the "
               "band and it is the most predictable word in the field",
               "nothing was fixed"]
    p = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                    reasons=reasons)
    check("every reason string is present VERBATIM, not summarised -- a "
          "paraphrase of \"took the modal candidate '<word>'\" loses the "
          "word",
          all(r in p for r in reasons))
    check("and it is labelled as the PREVIOUS attempt's rejection",
          "REJECTED" in _section(p, "ATTEMPT"))
    check("the attempt number is stated (attempt=1 is the second try)",
          "ATTEMPT 2" in p, _section(p, "ATTEMPT").split("\n")[1])
    first = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=0)
    check("a first attempt says there was no rejection rather than leaving "
          "the block out",
          "ATTEMPT 1" in first and "No previous attempt" in first)
    check("a bare string reason is not rendered one character per bullet",
          "- nothing was fixed" in render_line(PLAIN_BRIEF, DRAFT,
                                               reasons="nothing was fixed"))
    # A TRY THE GRADER NEVER READ IS NOT A REJECTED ATTEMPT (the review of the
    # bug hunt's fixes, 2026-11-23). The loop writes some reasons itself: a
    # reply it could not read, one that is not one line of text for each
    # line asked for, one with the wrong number of lines. Each was printed
    # under "The PREVIOUS attempt was REJECTED. The grader's reasons,
    # verbatim:", and the grader had read none of those replies. The loop
    # marks its own reasons (`quality.loop._NotGraded`); this block reads the
    # mark.
    from quality.loop import _NotGraded
    from quality.propose import UNREAD_LINE
    was = ("  The PREVIOUS attempt was REJECTED. The grader's reasons, "
           f"verbatim:\n    - {UNREAD_LINE}\n  Do not send back something "
           "the same reason would reject again.\n")
    now = ("  The PREVIOUS attempt never reached the grader. Why, verbatim:\n"
           f"    - {UNREAD_LINE}\n  Do not send back a reply the same reason "
           "would stop again.\n")
    plain = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                        reasons=[UNREAD_LINE])
    marked = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                         reasons=[_NotGraded(UNREAD_LINE)])
    check("a reason the loop wrote for a reply the grader never read is "
          "printed as that, and not as the grader's reason for rejecting it",
          now in marked and "REJECTED" not in _section(marked, "ATTEMPT")
          and "grader's reasons" not in _section(marked, "ATTEMPT"),
          _section(marked, "ATTEMPT"))
    check("...and nothing else in the question moved: the same reason as "
          "plain text is quoted as a rejection, as it was",
          was in plain and marked.replace(now, was) == plain)
    check("...a bare reason of that kind, not in a list, is read the same",
          render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                      reasons=_NotGraded(UNREAD_LINE)) == marked)
    check("...a set of them is read the same",
          render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                      reasons={_NotGraded(UNREAD_LINE)}) == marked)
    mixed = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE, attempt=1,
                        reasons=[_NotGraded(UNREAD_LINE), "nothing was fixed"])
    check("...and where any reason is the grader's, the block keeps the "
          "words of a rejection",
          "The PREVIOUS attempt was REJECTED" in _section(mixed, "ATTEMPT")
          and "never reached the grader" not in _section(mixed, "ATTEMPT"))


# -- 4. whole-draft findings --------------------------------------------

def test_whole_draft_findings_are_context_not_a_task():
    print("\n4. WHOLE — whole-draft findings reach the prompt, labelled as "
          "constraints a permitted edit may improve")
    p = render_line(PLAIN_BRIEF, DRAFT, whole=WHOLE)
    block = _section(p, "WHOLE-DRAFT FINDINGS")
    check("the heading preserves the constraints rather than forbidding improvement",
          "PRESERVE THESE CONSTRAINTS" in block, block.split("\n")[0])
    check("both codes are present with their EVIDENCE -- the evidence is "
          "the only place the measurement lives",
          all(f.code in block and f.evidence in block for f in WHOLE))
    # REPINNED 2026-11-14 (#671 A9): "a revision that makes one WORSE is
    # rejected" promised a rejection `verify` does not make (only new FLAGS
    # reject), so it is gone and its absence is pinned.
    check("the block permits improvement within the target scope, does not "
          "promise a WORSE rejection verify does not make, and does not demand "
          "every whole finding clear at once",
          "may improve or clear" in block and "only the permitted lines" in block
          and "not required to clear every one" in block and "WORSE" not in block
          and "none of them can be fixed" not in block and "no one-line rewrite clears" not in block)
    check("with no whole findings the section is absent, not an empty "
          "heading",
          "WHOLE-DRAFT FINDINGS" not in render_line(PLAIN_BRIEF, DRAFT))
    check("the per-line findings' evidence is carried too",
          PAIRS_EVIDENCE in _section(p, "WHAT THE GRADER FOUND"))
    check("the WHOLE DRAFT is in the prompt with line numbers, and the "
          "target line is marked",
          all(t in p for t in DRAFT) and f">> L{PLAIN_BRIEF.line_no}" in p)


def test_a_pivot_and_a_joint_conflict_are_stated():
    print("\n4b. the mandate half: every group, the words to answer, and "
          "what a joint conflict means")
    p = render_line(PIVOT_BRIEF, DRAFT, attempt=0)
    block = _section(p, "THE RHYME MANDATE")
    check("BOTH groups are named, with the word each one must answer",
          "group A [1, 3]" in block and "group B [2, 3]" in block
          and f"'{T1}'" in block and f"'{T2}'" in block, block)
    check("the line is called a PIVOT and the conjunction is stated",
          "PIVOT" in block and "EVERY one of them at once" in block)
    # THE JOINT-CONFLICT BLOCK IS GONE (2026-10-27, D6 on #519): it
    # reported a word search and listed each call's own answers.
    check("no search result and no per-call word list is stated",
          "bounded search" not in block
          and "WHAT EACH CALL CAN BE ANSWERED BY" not in block
          and not any(w in block for w in PARTIAL_1 + PARTIAL_2), block)
    # REPOINTED 2026-08-16. This asserted the literal "NOT one of the
    # FORBIDDEN", which was the old item 3 — a sentence that promised a
    # rejection `verify()` does not make: RULE 3 rejects for MOVING TO a modal
    # word and does not reject for KEEPING the word already there. The check
    # now requires the DISTINCTION rather than the old string, so it cannot go
    # green against a prompt that has quietly reverted to the flat claim.
    check("the constraints are stated: one line, no other line, fix "
          "something, and no FORBIDDEN rule",
          # REPINNED 2026-11-14 (#671 A10): the rules are the rows of
          # `VERIFY_REJECTIONS`, the table `verify` writes its reasons from.
          all(s in p for s in ("ONE line back", "ONLY L3 changes",
                               "7. nothing was fixed",
                               "8. introduced <n> new flagged finding(s)"))
          and "FORBIDDEN" not in p,
          [l.strip() for l in p.splitlines() if l.strip()[:2] in ("1.", "3.")])


def test_the_enforced_rules_are_verifys_own_reasons():
    print("\n4c. ENFORCED — every rejection `Reviser.verify` returns is a row "
          "of the one table the prompt lists (#671 A10)")
    import ast
    import inspect
    import textwrap
    from quality import propose as PR
    from quality import revise as RV
    tree = ast.parse(textwrap.dedent(inspect.getsource(RV.Reviser.verify)))
    keys, bare = [], []
    for node in sorted((n for n in ast.walk(tree) if hasattr(n, "lineno")),
                       key=lambda n: n.lineno):
        if not (isinstance(node, ast.If)
                and any(isinstance(st, ast.Return) for st in node.body)):
            continue
        for st in node.body:
            if (isinstance(st, ast.Expr) and isinstance(st.value, ast.Call)
                    and getattr(st.value.func, "attr", "") == "append"):
                arg = st.value.args[0]
                call = arg.left if isinstance(arg, ast.BinOp) else arg
                if (isinstance(call, ast.Call)
                        and getattr(call.func, "id", "") == "verify_reason"):
                    keys.append(call.args[0].value)
                else:
                    bare.append(ast.unparse(arg)[:80])
    check("every early return in verify writes its reason from "
          "VERIFY_REJECTIONS, one row each, in the table's order",
          keys == list(PR.VERIFY_REJECTIONS) and not bare,
          f"keys {keys}, bare {bare}")
    rows = PR._rejection_rows()
    line_q = render_line(PLAIN_BRIEF, DRAFT)
    group_q = render_group(PB(pivot_line_no=3, pivot_text=DRAFT[2],
                              pivot_word=T3, anchors=(), label="A",
                              members=(1, 3), brief=PIVOT_BRIEF, lines=DRAFT,
                              attempt=0, reasons=None, whole=()))
    check("the line question and the group question list every row, with "
          "each field a <placeholder>",
          len(rows) == len(PR.VERIFY_REJECTIONS)
          and all(r in line_q and r in group_q for r in rows)
          and "<before> -> <after>" in line_q, rows[:2])
    check("a reason verify writes is the row with its fields filled",
          PR.verify_reason("line_count", before=4, after=3)
          == "line count changed 4 -> 3; the loop revises lines, it does not "
             "restructure the draft", PR.verify_reason("line_count",
                                                       before=4, after=3))


def test_the_two_writing_bans_are_stated_as_rules():
    print("\n4d. ENFORCED — the question says what the two bans its "
          "writing-ban row names forbid, before the first attempt (bug hunt "
          "2026-11-20, finding 3)")
    # THE DEFECT: the row said only "HOMEOTELEUTON and MODAL_RHYME cannot be
    # traded for a repair". A writer who never saw the plan brief (the
    # website writer, and every pasted-song revise) was told neither what a
    # same-spelled ending is nor that the most common partners are banned,
    # so the first, most natural rhyme fix was rejected.
    from quality import propose as PR
    from quality import plan as PL
    from quality import revise as RV
    same = PL._limit_same_spelled_ending({})
    common = PL._limit_common_partner({})
    line_q = render_line(PLAIN_BRIEF, DRAFT)
    group_q = render_group(PB(pivot_line_no=3, pivot_text=DRAFT[2],
                              pivot_word=T3, anchors=(), label="A",
                              members=(1, 3), brief=PIVOT_BRIEF, lines=DRAFT,
                              attempt=0, reasons=None, whole=()))
    batch_q = PR.render_batch([B(line_no=1, text=DRAFT[0]),
                               B(line_no=2, text=DRAFT[1])], DRAFT)
    for name, q in (("line", line_q), ("group", group_q), ("batch", batch_q)):
        check(f"the {name} question states the same-spelled-ending ban in "
              f"the plan brief's own words",
              f"HOMEOTELEUTON: {same}." in q, same)
        check(f"the {name} question states the common-partner ban in the "
              f"plan brief's own words",
              f"MODAL_RHYME: {common}." in q, common)
        row = next((r for r in PR._rejection_rows()
                    if "prohibited writing rhyme pair" in r), "")
        check(f"...after the rule that names them, inside the enforced block",
              row and q.find(row) < q.find("HOMEOTELEUTON: ")
              and (name == "batch"
                   or q.find("HOMEOTELEUTON: ") < q.find("HOW TO ANSWER")),
              row)
    check("the first attempt carries them: nothing has been rejected yet",
          "No previous attempt was rejected" in line_q
          and "HOMEOTELEUTON: " in line_q)
    check("the two sentences are the plan's, word for word, and the codes "
          "are the grader's writing-ban codes",
          PR.WRITING_BAN_RULES == {"HOMEOTELEUTON": same,
                                   "MODAL_RHYME": common}
          and set(PR.WRITING_BAN_RULES) == set(RV.WRITING_BAN_CODES),
          sorted(PR.WRITING_BAN_RULES))
    # REWORDED 2026-11-27 (bug hunt 2026-11-21, finding 17): the ban reads
    # each word from its last stressed vowel, main stress or lighter, and the
    # sentence says so. ~~"from the stressed vowel on"~~ read as the main
    # stress alone, which told a writer that a pair sharing a lighter last
    # syllable was allowed (`test_audit_regressions` holds the two together
    # and the undo for held runs).
    check("the same-spelled-ending sentence says which stressed vowel the "
          "spelling is compared from",
          "from the last stressed vowel on, main stress or lighter" in same
          and "from the stressed vowel on" not in same, same)
    check("the partner count is the grader's own default",
          PR.WRITING_BAN_PARTNERS
          == RV.ReviseDeclaration().modal_exclusion
          == PL.WRITING_BAN_PARTNERS
          and f"the {PR.WRITING_BAN_PARTNERS} or fewer" in common, common)
    ban_row = list(PR.VERIFY_REJECTIONS).index("writing_ban") + 1
    check("the rule number cited is the writing-ban row's own",
          PR.WRITING_BAN_ROW == ban_row
          and f"Rule {ban_row} names" in line_q
          and f"Rule {ban_row} names" in group_q, f"row {ban_row}")
    # THE RULE IS STATED AND NO WORD IS NAMED (2026-10-27, D6 on #519): the
    # block may not carry a word list.
    block = "\n".join(PR._writing_ban_rows())
    check("the block names no word to use or avoid",
          "'" not in block and '"' not in block and "FORBIDDEN" not in block,
          block)


# -- 5. parsing ---------------------------------------------------------

def test_parse_accepts_the_supported_shapes():
    print("\n5. PARSE — every supported shape, and every ambiguous one "
          "refused")
    good = GOOD
    # The quoted-speech cases are one drawn line with the marks set round
    # its own words: the first word spoken, the last, one in the middle.
    opens = f'"{SPOKEN[0]}," {" ".join(SPOKEN[1:])}'
    closes = f'{" ".join(SPOKEN[:-1])} "{SPOKEN[-1]}"'
    curly = f'“{SPOKEN[0]},” {" ".join(SPOKEN[1:])}'
    middle = f'{" ".join(SPOKEN[:2])} "{SPOKEN[2]}" {" ".join(SPOKEN[3:])}'
    cases = [
        ("bare line", good, good),
        ("bare line with whitespace", f"\n  {good}  \n", good),
        ("fenced block", f"```\n{good}\n```", good),
        ("fenced block with a language tag", f"```text\n{good}\n```", good),
        ("fence after prose", f"Here you go:\n\n```\n{good}\n```\n", good),
        ("LINE: marker", f"LINE: {good}", good),
        ("LINE: marker after prose",
         f"I chose '{_end(good)}'.\nLINE: {good}", good),
        ("lowercase line: marker", f"line: {good}", good),
        ("echoed L3: label", f"L3: {good}", good),
        ("echoed label inside a marker", f"LINE: L3: {good}", good),
        ("fence and marker that AGREE", f"```\n{good}\n```\nLINE: {good}",
         good),
        # DOCTRINE 26 IN THE PARSER. U+2019 is an apostrophe in this
        # codebase, and a line that opens and closes on one is a real lyric
        # shape, so an apostrophe is never read as a wrapper the way a
        # quotation mark is.
        ("a line that opens AND closes on an apostrophe",
         f"'{SECOND}'", f"'{SECOND}'"),
        ("the same with U+2019", f"’{SECOND}’", f"’{SECOND}’"),
        # QUOTED SPEECH AT ONE END IS A LINE, NOT A WRAPPER (bug hunt
        # 2026-11-20, finding 26). `_QUOTE_CHARS`' own comment says a line
        # that both OPENS and CLOSES on a quotation mark is refused; the
        # test was `or`, so a line of dialogue that merely started or ended
        # on one was thrown away unread.
        ("speech that OPENS the line", opens, opens),
        ("speech that CLOSES the line", closes, closes),
        ("curly speech that opens the line", curly, curly),
        ("speech in the middle of the line", middle, middle),
    ]
    for name, raw, want in cases:
        got = parse_line(raw)
        check(f"accepts {name}", got == want, repr(got))

    refusals = [
        ("empty", ""),
        ("whitespace only", "   \n\n  "),
        ("no letters at all", "-- 42 --"),
        ("two bare lines", f"{good}\n{THIRD}"),
        ("prose around a bare line, no marker",
         f"Here is my line:\n{good}\nHope that helps."),
        ("two LINE: markers", f"LINE: {good}\nLINE: {THIRD}"),
        ("two fenced blocks", f"```\n{good}\n```\n```\n{FOURTH}\n```"),
        ("a fence holding two lines", f"```\n{good}\n{FIFTH}\n```"),
        ("an empty fence", "```\n\n```"),
        ("fence and marker that DISAGREE",
         f"```\n{good}\n```\nLINE: {SIXTH}"),
        ("a quote-wrapped line", f'"{good}"'),
        ("a curly-quote-wrapped line", f"“{good}”"),
        ("a backtick-wrapped line", f"`{good}`"),
        # Opens AND closes on a quotation mark: still refused, whatever is
        # between them, because wrapper and speech cannot be told apart.
        ("a line that opens and closes on speech",
         f'"{SPOKEN[0]}," {" ".join(SPOKEN[1:3])}, '
         f'"{" ".join(SPOKEN[3:])}"'),
        ("a marker with nothing after it", "LINE:"),
        ("not a string at all", None),
    ]
    for name, raw in refusals:
        got = parse_line(raw)
        check(f"REFUSES {name} (returns None)", got is None, repr(got))


def test_parse_group_needs_every_marker():
    print("\n5b. PARSE GROUP — k lines are only k lines when it is said "
          "which is which, and the marker is the LINE NUMBER")
    # ~~`PIVOT:`/`ANCHOR:`~~ — `L<n>:` since 2026-08-24 (`MISSING.md`
    # M-105). Two role names cannot address a group of nine, and numbering
    # the roles would put the role-to-line mapping back in the reader's
    # head, which is the guess this parser exists to refuse.
    MEM = (1, 3, 5)
    x, y, z = X, Y, Z
    ok = parse_group(f"L1: {x}\nL3: {y}\nL5: {z}", MEM)
    check("accepts one marker per member, in members order",
          ok == (x, y, z), ok)
    check("accepts it inside a fence",
          parse_group(f"```\nL1: {x}\nL3: {y}\nL5: {z}\n```", MEM)
          == (x, y, z))
    check("accepts the markers in ANY order and returns them in MEMBERS "
          "order -- the marker decides, never the position",
          parse_group(f"L5: {z}\nL1: {x}\nL3: {y}", MEM) == (x, y, z))
    check("a two-member group is just k=2, the case this replaced",
          parse_group(f"L1: {x}\nL3: {y}", (1, 3)) == (x, y))
    # Finding 26, in the group parser, which cleans each member the same way.
    spoken = f'"{SPOKEN[0]}," {" ".join(SPOKEN[1:])}'
    check("accepts a member that opens on quoted speech",
          parse_group(f'L2: {spoken}\nL4: {y}', (2, 4)) == (spoken, y),
          parse_group(f'L2: {spoken}\nL4: {y}', (2, 4)))
    for name, raw, mem in [
            ("bare lines", f"{x}\n{y}\n{z}", MEM),
            ("a MISSING member", f"L1: {x}\nL3: {y}", MEM),
            ("a repeated marker", f"L1: {x}\nL1: {x}\nL3: {y}\nL5: {z}", MEM),
            ("a marker for a line OUTSIDE the group",
             f"L1: {x}\nL3: {y}\nL5: {z}\nL9: {z}", MEM),
            ("two fences",
             f"```\nL1: {x}\n```\n```\nL3: {y}\nL5: {z}\n```", MEM),
            ("a quoted member", f'L1: "{x}"\nL3: {y}\nL5: {z}', MEM),
            ("an EMPTY members list", f"L1: {x}", ()),
            ("nothing", "", MEM)]:
        check(f"REFUSES {name}", parse_group(raw, mem) is None,
              repr(raw[:44]))


# -- 6. end to end, through a real loop ---------------------------------

#: `CLICHE` is drawn (`quality/fixtures/drawn_blueprints.py`, `cliche_draft`):
#: two drawn rhyming pairs set ABAB, inside the section profile's 28-36
#: tokens, where a pair outside that range would be a NOTE and no line would
#: open. Its two pairs are declared as stock pairs the way a user would
#: declare them (the shipped list is not enforced since 2026-10-27, D6 on
#: #519), and `D.cliche.reviser()` is a `Reviser` under that declaration.


_LINE_RE = re.compile(r"^THE LINE TO REVISE\n  L\d+: (.*)$", re.MULTILINE)


def _reads_the_prompt(prompt):
    """-> (line_text, [calls]) pulled back OUT of the prompt: the line asked
    for and the words its mandate block says it must answer.

    The stubs below get nothing but the prompt string. Since 2026-10-27
    (D6 on #519) the prompt names no candidate words, so a stub that wants
    a replacement asks a TEST ORACLE (`_oracle_offer`) for one: the words
    come from this test, never from the system under test.
    """
    line = _LINE_RE.search(prompt)
    calls = re.findall(r"L\d+ \('([^']+)'\)",
                       _section(prompt, "THE RHYME MANDATE"))
    return (line.group(1) if line else None, calls)


def test_model_proposer_drives_a_real_loop_to_success():
    print("\n6. END TO END — a stub `call` answering off the prompt alone "
          "drives a REAL revise_loop; unknown and whole-draft work remain explicit")
    from quality.loop import revise_loop, swap_end_word
    from quality.revise import Reviser

    # RESTATED 2026-08-18 under the TWO-TIER BAN. The stub used to take
    # `offered[0]` on every prompt and reach success in 4 prompts. It
    # stalls now, and the stall is the ban working: the offers are
    # call-directional, so the FIRST offer can be modal FROM THE PARTNER'S
    # side — the grader rejects it and says so in the prompt's REASONS
    # block — and a writer who ignores the reasons re-proposes the same
    # word forever (measured: no_progress, L4 standing, 9 prompts). So the
    # stub now does what the reasons section exists for: on the k-th
    # prompt for the same line it takes the k-th offer. Still driven by
    # the PROMPT alone — its whole state is a count of its own calls.
    seen, asked = [], {}

    oracle = Reviser()

    def call(prompt):
        seen.append(prompt)
        if len(seen) > MOST_PROMPTS:
            raise _Runaway()
        text, calls = _reads_the_prompt(prompt)
        offered = _oracle_offer(oracle, text, calls)
        if text is None or not offered:
            # An unknown-reading question may have no field. Decline it
            # explicitly: a bare sentence is a lyric proposal to this API.
            return None
        k = asked.get(text, 0)
        asked[text] = k + 1
        return f"LINE: {swap_end_word(text, offered[min(k, len(offered) - 1)])}"

    R = D.cliche.reviser()
    try:
        res = revise_loop(R, CLICHE, "ABAB",
                          propose=ModelProposer(call).propose)
    except _Runaway:
        check(f"the prompt-driven run ends within {MOST_PROMPTS} prompts",
              False, "stopped: the loop went on asking")
        return
    # THE DRAFT IS CHOSEN BY THE OBJECT-DRIVEN RUN (`_object_run_closes`): a
    # writer handed each `Brief` itself closes this draft, fixing L1 and L2.
    # That is the premise. Everything below is about THIS run, whose writer
    # is handed the prompt and nothing else.
    control = D.cliche.object_run
    check("a writer reading only the prompt ends on the same lines as one "
          "reading the brief objects, for the same reason",
          res.lines == control.lines
          and res.stop_reason == control.stop_reason,
          f"{res.stop_reason} against {control.stop_reason}")
    # REPINNED under the N-relation field (was: L1/L3 left unjudged): the
    # first word offered for L1 is now judged under every reading, so the
    # per-line work closes with nothing unjudged. MEASURED: unresolved [],
    # certified, whole-draft flags remain. Invariant kept: what is left is
    # exactly the unjudged set, and certification follows it.
    # REPINNED 2026-11-22 (owner's ruling): ~~and retains remaining global
    # work~~ (`whole_draft_unresolved`, whole-draft flags standing). The one
    # whole-draft flag this draft carried was the word-variety check's
    # LEXICAL_MONOTONY, which is removed, so with the per-line work closed
    # the run is a SUCCESS and no whole-draft flag stands. That a standing
    # whole-draft flag still holds a run open is pinned in test_loop §14.
    check("the line writer clears judged per-line work and retains unknown "
          "readings; with no whole-draft flag left on this draft, that is "
          "success",
          res.unresolved == res.unresolved_unjudged
          and res.stop_reason == "success"
          and not res.whole_flags
          and res.coverage['certified'] == (not res.unresolved_unjudged),
          (res.stop_reason, [b.line_no for b in res.unresolved],
           res.coverage['certified']))
    # REPINNED 2026-09-01 (`MISSING.md` M-185) from ~~{1, 2, 3, 4}~~: the
    # offer is now screened from the offered word's OWN side, so the first
    # word this prompt-reader takes for L1 no longer re-opens L3 as a
    # MODAL_RHYME pair — it dissolves L3's pursued note instead, and L3 is
    # closed by its partner's move rather than fixed on its own turn. Same
    # for L2/L4. MEASURED: fixed [1, 2], L3 resolved elsewhere, nothing
    # unresolved, and a fresh Reviser finds no flag (the check below).
    check("both flagged lines were fixed, and both mandatory-pursued lines "
          "were CLOSED BY THOSE FIXES rather than re-opened by them",
          set(res.rounds[0].fixed_lines) == {1, 2}
          and not res.unresolved_flagged and not res.unresolved_pursued,
          f"fixed {res.rounds[0].fixed_lines}, resolved elsewhere "
          f"{res.rounds[0].resolved_elsewhere}, unresolved "
          f"{[b.line_no for b in res.unresolved]}")
    # REPINNED 2026-09-03 with M-210 from ~~`len(seen) >= 4`~~: that floor
    # counted on L3 and L4 each being prompted ONCE before the round noticed
    # their partner's fix had closed them — the stale-snapshot behaviour
    # M-210 ends. The carry-forward reaches them inside the round, so they
    # are never prompted at all, and the honest count is one prompt per
    # line the loop actually FIXED. The closed lines are asserted absent
    # from the prompts, which is the stronger property.
    closed_texts = {CLICHE[n - 1] for n in res.rounds[0].resolved_elsewhere}
    field_prompts = [p for p in seen if 'SCHEME_UNREADABLE' not in p]
    coverage_prompts = [p for p in seen if 'SCHEME_UNREADABLE' in p]
    check("the stub was driven by the PROMPT and nothing else -- it never "
          "saw a Brief, so a prompt missing the line or the offered field "
          "could not have produced these; and a line another line's fix "
          "CLOSED is never prompted (M-210). The later empty-field questions "
          "retain the actual unresolved readings",
          len(field_prompts) == len(res.rounds[0].fixed_lines) >= 2
          and len(coverage_prompts) == len(res.unresolved_unjudged)
          and all('SCHEME_UNREADABLE' in p for p in coverage_prompts)
          and all(_reads_the_prompt(p)[0] for p in seen)
          and not any(_reads_the_prompt(p)[0] in closed_texts for p in seen),
          f"{len(seen)} prompt(s); fixed {res.rounds[0].fixed_lines}; "
          f"closed {res.rounds[0].resolved_elsewhere}")
    check("the loop's output is a real draft, and every changed line was "
          "one the loop had opened — and only those (repinned 2026-09-01, "
          "M-185: L3/L4 are closed by L1/L2's moves and stay as written)",
          all(res.lines[i] != CLICHE[i] for i in (0, 1))
          and all(res.lines[i] == CLICHE[i] for i in (2, 3)),
          res.lines)

    R2 = Reviser()
    final = R2.brief(res.lines, "ABAB")
    check("re-briefed with a FRESH Reviser the result carries no flag -- the "
          "SUCCESS is not taken on the loop's word",
          not any(f.severity == "flag" for b in final for f in b.findings))


def test_a_forbidden_word_is_rejected_by_the_grader():
    print("\n6b. END TO END — a stub that takes the most predictable word is "
          "NOT rejected for it (2026-10-27, D6 on #519: no RULE 3)")
    from quality.loop import revise_loop, swap_end_word
    from quality.revise import ReviseDeclaration, Reviser
    from lyric_harness import raw_final_token

    seen, taken = [], []
    oracle = Reviser()

    def call(prompt):
        seen.append(prompt)
        text, calls = _reads_the_prompt(prompt)
        here = (raw_final_token(text or "") or "").lower()
        # THE ORACLE'S modal head: the word RULE 3 used to reject on sight.
        for c in calls:
            for w in oracle.modal_head(c):
                if w != here:
                    taken.append(w)
                    return swap_end_word(text, w)
        return None

    R = D.cliche.reviser(
        rdecl=ReviseDeclaration(max_rounds=1, attempts_per_line=2))
    res = revise_loop(R, CLICHE, "ABAB", propose=ModelProposer(call).propose)
    reasons = " | ".join(a.reason for r in res.rounds for a in r.attempts)
    check("PREMISE (the draw's): the oracle's modal head held a word for the "
          "stub to take, and it took one",
          bool(taken), f"{len(taken)} taken")
    check("...and no attempt was rejected for taking a predictable word",
          "modal candidate" not in reasons and "doctrine 9" not in reasons,
          reasons[:200])
    check("no prompt names a FORBIDDEN list or a modal rule",
          seen and not any("FORBIDDEN" in p or "modal head" in p
                           for p in seen), f"{len(seen)} prompt(s)")


# -- 7. tier 2 ----------------------------------------------------------

def test_group_prompt_states_the_tier2_situation():
    print("\n7. TIER 2 — the group prompt says the MANDATE is what needs "
          "revising, and round-trips through ModelProposer")
    # THE `_word` FIELDS ARE THE PROPOSAL. This fixture used to set them to
    # the words the two lines ALREADY end on, which made the suite agree
    # with a `render_group` that printed them as `(ends on '<that word>')`
    # and read as correct. On a real `revise_loop` they
    # are the words the search is ASKING FOR, so the rendering was wrong on
    # both lines at once and no test could see it, because the fixture
    # encoded the same misreading. They differ from the current end words
    # here on purpose: that is the only way this section can fail.
    pb = PB(pivot_line_no=3, pivot_text=DRAFT[2], pivot_word=PIVOT_WORD,
            pivot_offered=[PIVOT_WORD, *PIVOT_ALSO],
            anchors=(AS(line_no=1, text=DRAFT[0], word=ANCHOR_WORD,
                        offered=(ANCHOR_WORD, *ANCHOR_ALSO), calls=()),),
            label="A", members=[1, 3], brief=PIVOT_BRIEF, lines=DRAFT,
            attempt=0, reasons=None, whole=WHOLE)
    p = render_group(pb)
    check("the finite search is not falsely presented as an impossibility proof",
          "finite menus do not prove the declaration impossible" in p)
    check("the operation changes the words while preserving the declarations",
          "every overlapping obligation" in p and "all other lines remain fixed" in p)
    check("both lines are present and both numbered",
          all(s in p for s in ("PIVOT   L3:", "MEMBER  L1:")))
    # NO PROPOSAL SET AND NO MENUS (2026-10-27, D6 on #519): the `word`
    # and `offered` fields still ride on the GroupBrief, and none reaches
    # the prompt.
    check("the search's proposed words and every option list stay out of "
          "the group prompt",
          not any(w in p for w in (PIVOT_WORD, *PIVOT_ALSO, ANCHOR_WORD,
                                   *ANCHOR_ALSO))
          and "PROPOSING" not in p and "OPTIONS" not in p
          and "OFFERED" not in p, p[:0])
    _bad7, _seen7 = _end_word_claims(p)
    check("...and the prompt makes NO claim about a current end word at all "
          "— which is a stronger statement than making none it gets wrong",
          _bad7 == [] and _seen7 == 0,
          f"{_seen7} status-quo claim(s) inspected, {len(_bad7)} false")
    # REPINNED 2026-11-14 (#671 A10): the group rules are the
    # `VERIFY_REJECTIONS` rows, the same list the line question prints.
    from quality.propose import _rejection_rows
    check("the group rules are verify's own rejection rows, with no "
          "predictability rule",
          all(r in p for r in _rejection_rows())
          and "most predictable" not in p)
    check("the coupling is stated: the two picks must stand in a relation "
          "with each other",
          "must stand in a relation" in p and "COUPLED" in p)
    # THE GROUP ASKED FOR AFTER A REJECTED LINE ANSWER SAYS SO (bug hunt
    # 2026-11-20, finding 5). On the escalation path the pivot's own line
    # answer has just been rejected, and the ATTEMPT block said "No previous
    # attempt was rejected on this line in this round".
    check("PREMISE: a first try at a group with no rejection behind it says "
          "none was rejected",
          "No previous attempt was rejected on this line in this round." in p)
    cited = "L3's line question (attempt 1, round 1)"
    esc = dict(vars(pb), path="escalation", pivot_line_question=cited,
               pivot_line_reasons=("nothing was fixed",))
    p_esc = render_group(PB(**esc))
    check("after a rejected line answer the group question cites that "
          "question, quotes the grader's reasons, and does not say that no "
          "attempt was rejected",
          f"  {cited} was asked first, and its answer was REJECTED. The "
          "grader's reasons, verbatim:\n    - nothing was fixed\n  This "
          "question is asked because of that rejection" in p_esc
          and "No previous attempt was rejected" not in p_esc,
          p_esc[p_esc.find("ATTEMPT"):][:400])
    check("...and nothing else in the question moved",
          p_esc.replace(
              f"  {cited} was asked first, and its answer was REJECTED. The "
              "grader's reasons, verbatim:\n    - nothing was fixed\n  This "
              "question is asked because of that rejection; do not send back "
              "something the same reason would reject again.",
              "  No previous attempt was rejected on this line in this "
              "round.") == p)
    check("a line question that got no answer has no rejection to quote, so "
          "the sentence stands (nothing was rejected)",
          render_group(PB(**dict(esc, pivot_line_reasons=()))) == p)
    check("a group asked before any line question has none to cite, and "
          "says so as before",
          render_group(PB(**dict(esc, path="group_first", pivot_line_question="",
                                 pivot_line_reasons=()))) == p)
    p_again = render_group(PB(**dict(esc, attempt=1,
                                     reasons=["introduced 1 new flagged finding(s)"])))
    check("a second try quotes the group's own rejection, the latest one",
          "The PREVIOUS attempt was REJECTED" in p_again
          and "was asked first" not in p_again)
    # ...and when that second try follows a group reply the grader never
    # read, the block says so (the review of the bug hunt's fixes,
    # 2026-11-23; `test_reasons_reach_the_prompt` has the line question).
    from quality.loop import _NotGraded
    from quality.propose import UNREAD_GROUP
    p_passed = render_group(PB(**dict(
        esc, attempt=1, reasons=(_NotGraded(UNREAD_GROUP),))))
    check("a second try after a group reply that was never read says the "
          "try never reached the grader, and cites no earlier line question",
          "  The PREVIOUS attempt never reached the grader. Why, verbatim:\n"
          f"    - {UNREAD_GROUP}\n  Do not send back a reply the same reason "
          "would stop again.\n" in p_passed
          and "The PREVIOUS attempt was REJECTED" not in p_passed
          and "was asked first" not in p_passed,
          p_passed[p_passed.find("ATTEMPT"):][:400])
    check("...with the same reason as plain text it is the question as it "
          "was",
          render_group(PB(**dict(esc, attempt=1, reasons=(UNREAD_GROUP,))))
          == p_passed.replace(
              "The PREVIOUS attempt never reached the grader. Why, verbatim:",
              "The PREVIOUS attempt was REJECTED. The grader's reasons, "
              "verbatim:").replace(
              "Do not send back a reply the same reason would stop again.",
              "Do not send back something the same reason would reject "
              "again."))
    # A LINE REPLY THAT WAS NEVER READ IS NOT A REJECTED ANSWER (the review of
    # the bug hunt's fixes, 2026-11-23). The block above was printed over the
    # reader's own notice too: "its answer was REJECTED. The grader's reasons,
    # verbatim:" for a reply the grader never saw.
    from quality.propose import UNREAD_LINE
    unread = dict(esc, pivot_line_reasons=(UNREAD_LINE,))
    p_unread = render_group(PB(**dict(unread, pivot_line_unread=True)))
    unread_rows = (
        f"  {cited} was asked first, and the reply to it never reached the "
        f"grader. Why, verbatim:\n    - {UNREAD_LINE}\n  This question is "
        "asked because that line still has no accepted answer. The reason "
        "above is about the reply to that earlier question; how to answer "
        "this one is stated below.")
    check("after a line reply that was never read, the group question says "
          "the reply never reached the grader and does not call it a "
          "rejected answer",
          unread_rows + "\n" in p_unread
          and "its answer was REJECTED" not in p_unread
          and "No previous attempt was rejected" not in p_unread,
          p_unread[p_unread.find("ATTEMPT"):][:500])
    check("...the notice it quotes is about the earlier question, and how "
          "to answer this one is stated below it, as the row says",
          "\nHOW TO ANSWER\n" in p_unread[p_unread.find(unread_rows):])
    check("...and nothing else in the question moved: with the words of a "
          "rejected answer in those two rows it is the question as it was",
          p_unread.replace(
              unread_rows,
              f"  {cited} was asked first, and its answer was REJECTED. The "
              f"grader's reasons, verbatim:\n    - {UNREAD_LINE}\n  This "
              "question is asked because of that rejection; do not send back "
              "something the same reason would reject again.")
          == render_group(PB(**unread)))
    check("the whole draft and whole-draft findings remain constraints "
          "a permitted group rewrite may improve",
          all(t in p for t in DRAFT) and "PRESERVE THESE CONSTRAINTS" in p
          and "only the permitted lines" in p and "may improve or clear" in p)
    check("the response format demands one L<n>: marker per MEMBER and says "
          "why bare lines are discarded",
          "L1: <the new L1>" in p and "L3: <the new L3>" in p
          and "discarded" in p and "guessing wrong" in p)
    check("the pivot's own findings and evidence are carried",
          "SCHEME_VIOLATION" in p and "score 0.118" in p)

    got = {}
    # The reply a group writer would send: each line with its end word moved
    # to the word the search proposed for it.
    from quality.loop import swap_end_word
    moved_1 = swap_end_word(DRAFT[0], ANCHOR_WORD)
    moved_3 = swap_end_word(DRAFT[2], PIVOT_WORD)

    def call(prompt):
        got["prompt"] = prompt
        return f"L1: {moved_1}\nL3: {moved_3}"
    out = ModelProposer(call).propose_group(pb)
    check("ModelProposer.propose_group returns the lines in `members` "
          "order, NOT in the order the response happened to list them",
          out == (moved_1, moved_3), out)
    check("...off the prompt render_group produced", got["prompt"] == p)

    # REPINNED 2026-11-21 (bug hunt finding 25): ~~`is None`~~ on both. An
    # unparseable reply is still never guessed at and never written into a
    # slot; it comes back as an `UnreadReply`, which uses one attempt, where
    # None is a writer that sent nothing.
    from quality.propose import UnreadReply

    def declines(prompt):
        return "I would rather rewrite the whole verse, honestly."
    check("an unparseable group response is an unread reply, not a guess",
          isinstance(ModelProposer(declines).propose_group(pb), UnreadReply))

    def one_line(prompt):
        return f"LINE: {moved_3}"
    check("a single-line response to a GROUP request is refused rather "
          "than written into one of the k slots",
          isinstance(ModelProposer(one_line).propose_group(pb), UnreadReply))


#: The three-line draft under the name `quality/test_loop.py` gives its own:
#: `DRAFT` above, drawn by `conflict_drafts` so that L3 sits in two groups
#: whose other end words share no last stressed vowel, and no single word
#: answers both. That is the ONLY way into tier 2. The two suites draw their
#: own drafts with the one builder; neither imports the other.
SILVER_MIND = DRAFT


def test_the_stand_in_agrees_with_the_dataclass_it_stands_in_for():
    print("\n7c. `PB`/`AS` are a SECOND statement of `loop.GroupBrief`/"
          "`loop.AnchorSlot`, and they are pinned to the first")
    import dataclasses

    from quality.loop import AnchorSlot, GroupBrief

    # `PB`'s own docstring says it exists so this suite need not wait on the
    # sibling's dataclass to land. IT HAS LANDED, so that reason has expired
    # and what is left is doctrine 1: two statements of one contract, which
    # drift. Keep `PB` — it builds odd cases a frozen dataclass makes
    # awkward — and make the drift a failing test rather than a surprise.
    declared = {f.name for f in dataclasses.fields(GroupBrief)}
    used = {"pivot_line_no", "pivot_text", "pivot_word", "pivot_offered",
            # `anchors` — one `AnchorSlot` per NON-pivot member. It replaced
            # four scalar `anchor_*` fields on 2026-08-24 (`MISSING.md`
            # M-105), because one anchor was tier 2's BOUND and not the
            # shape of the request.
            "anchors",
            "label", "members", "brief", "lines", "attempt", "reasons",
            "whole", "pivot_slot",
            # `prior` — the last round's rejection of THIS group, read by
            # `render_group` and quoted in its ATTEMPT block (M-253).
            "prior", "whole_repair", "mandate_description",
            # `path` and the `pivot_line_*` fields — the escalation path's
            # own block (LOOP_REDESIGN.md §2.4).
            # REPINNED 2026-11-21 (bug hunt 2026-11-20, finding 5): ~~`PB`
            # leaves them at `render_group`'s defaults, so no case here
            # prints that block; `test_loop_redesign.py` (a) renders it
            # through the REAL verb and asserts the cited line question and
            # the group-first path's absence of it.~~ No suite asserted the
            # cited line question, and nothing printed it. The rejected line
            # answer is now rendered and asserted: in this suite's group
            # prompt section through `PB`, and through the real loop in
            # `test_audit_regressions.py`. `pivot_line_reasons` is the field
            # added for it.
            "path", "pivot_line_offered", "pivot_line_forbidden",
            "pivot_line_question", "pivot_line_reasons",
            # `pivot_line_unread` — whether those reasons are the reader's
            # notice for a reply that never reached the grader (the review
            # of the bug hunt's fixes, 2026-11-23). Rendered through `PB` in
            # the group prompt section and through the real loop in
            # `test_audit_regressions.py`.
            "pivot_line_unread",
            # `rule_rows` — every declared group's rule, on the question
            # that repairs the declared requirements (bug hunt 2026-11-20,
            # finding 2). Rendered through `PB` in §7e and through the real
            # loop in `test_audit_regressions.py`.
            "rule_rows"}
    check("every field this suite builds a `PB` out of is a real "
          "`GroupBrief` field", used <= declared, sorted(used - declared))
    check("...and `GroupBrief` has grown no field this suite is blind to",
          declared <= used, sorted(declared - used))
    # THE SAME GUARD ONE LEVEL IN. `AS` is read by `render_group` through
    # `getattr`, so an `AnchorSlot` field the stand-in has not grown renders
    # as an EMPTY BLOCK — no error, no red — which is exactly the failure
    # mode the `B`/`Brief` guard below was written for after it happened.
    a_declared = {f.name for f in dataclasses.fields(AnchorSlot)}
    a_used = {"line_no", "text", "word", "offered", "calls", "slot",
              # `one_move` — the one-move menu (LOOP_REDESIGN.md §2.8 G).
              # Rendered and asserted in `test_loop_redesign.py` (a); an `AS`
              # without it takes `render_group`'s `None`, which prints no
              # block, as an anchor with no menu should.
              "one_move",
              # `call_rules` — the rule of each other group this member must
              # still answer (2026-11-22, the follow-up to bug hunt finding
              # 2). Rendered through `AS` in §7e and through the real loop in
              # `test_audit_regressions.py`.
              "call_rules"}
    check("every field this suite builds an `AS` out of is a real "
          "`AnchorSlot` field", a_used <= a_declared,
          sorted(a_used - a_declared))
    check("...and `AnchorSlot` has grown no field this suite is blind to",
          a_declared <= a_used, sorted(a_declared - a_used))
    check("`render_group` reads the REAL dataclasses, not just the stand-ins",
          render_group(GroupBrief(
              pivot_line_no=3, pivot_text=DRAFT[2], pivot_word=T3,
              pivot_offered=[PIVOT_WORD],
              anchors=(AnchorSlot(line_no=1, text=DRAFT[0], word=T1,
                                  offered=(ANCHOR_WORD,)),),
              label="A", members=[1, 3],
              brief=PIVOT_BRIEF, lines=DRAFT, attempt=0)).count("PIVOT") > 0)

    # THE SAME GUARD FOR `B`/`Brief`, ADDED 2026-08-16 — and the reason is
    # that its absence was demonstrated rather than imagined. `Brief` grew
    # `forbidden_incumbent` that day; `class B` above enumerates the field
    # list BY HAND, and `render_line` reads every field through
    # `getattr(brief, NAME, default)`. So a stub that has not grown the field
    # renders the new rule as an EMPTY BLOCK — no error, no red — and the
    # writer-facing prompt silently loses a rule while this suite reports all
    # pass. That is the exact shape `PB` was pinned against one check above,
    # left open on the sibling class.
    from quality.revise import Brief as _RealBrief
    b_declared = {f.name for f in dataclasses.fields(_RealBrief)}
    b_used = set(vars(B()))
    check("every field this suite builds a `B` out of is a real `Brief` "
          "field", b_used <= b_declared, sorted(b_used - b_declared))
    check("...and `Brief` has grown no field this stand-in is blind to — "
          "which is what stops a new rule rendering as an empty block with "
          "the suite green",
          b_declared <= b_used, sorted(b_declared - b_used))

    # AND THE GUARD'S OWN PREDICTION CAME TRUE, so the fix is checked here
    # rather than only the field list. Carrying the field is necessary and is
    # not sufficient: `render_line` reads through `getattr`, so a stand-in
    # that HAS `slot` and a renderer that never asks for it produce exactly
    # the same prompt. These three checks read the PROMPT.
    from quality import slots as _SL                    # noqa: PLC0415
    from quality.propose import slot_phrase             # noqa: PLC0415
    p_end = render_line(PLAIN_BRIEF, DRAFT)
    head = B(**{**vars(PLAIN_BRIEF), "slot": _SL.parse_slot("1.head")})
    t4 = B(**{**vars(PLAIN_BRIEF), "slot": _SL.parse_slot("1.T4")})
    p_head, p_t4 = render_line(head, DRAFT), render_line(t4, DRAFT)
    check("the DEFAULT placement renders 'end word' — every mandate written "
          "before placement existed is a bare int, so this repair moves no "
          "prompt this repo has ever produced",
          slot_phrase(PLAIN_BRIEF) == "end word"
          and slot_phrase(B(slot=_SL.parse_slot("1.end"))) == "end word"
          and "THE BOUND WORD IS" not in p_end,
          f"{slot_phrase(PLAIN_BRIEF)!r}")
    check("a HEAD-anchored mandate no longer tells the writer to change the "
          "END word — the one word it does not bind",
          slot_phrase(head) == "first word" and "first word" in p_head
          and "THE BOUND WORD IS THE FIRST WORD" in p_head,
          f"{slot_phrase(head)!r}")
    check("...and a numbered token says WHICH, so `1.T4` reads as the fourth "
          "word rather than as the end of the line",
          slot_phrase(t4) == "word 4" and "word 4" in p_t4,
          f"{slot_phrase(t4)!r}")
    check("the three prompts DIFFER — a coordinate that changes no output is "
          "a coordinate the writer cannot act on (doctrine 1)",
          len({p_end, p_head, p_t4}) == 3,
          f"{len({p_end, p_head, p_t4})} distinct prompt(s)")


def test_model_proposer_serves_a_real_tier_2():
    print("\n7d. END TO END — TIER 2. `propose_group` is a DIFFERENT "
          "contract from `propose`, and until 2026-08-14 NOTHING crossed the "
          "two modules on it")
    from quality.loop import revise_loop, swap_end_word
    from quality.revise import Reviser
    from quality.schemes import mandate

    # THE DEFECT THIS PINS, MEASURED BEFORE IT WAS FIXED. `loop.py` called
    # `propose_pair(pivot_text, anchor_text, pivot_word, anchor_word)` — four
    # bare strings — while `ModelProposer.propose_pair` took ONE brief. A
    # `revise_loop` that reached tier 2 through this proposer raised
    # `TypeError: propose_pair() takes 2 positional arguments but 5 were
    # given`, on the first joint conflict, and BOTH suites were green: section
    # 7 above builds its own `PB` and calls the method directly, and
    # `test_loop.py` drives tier 2 with its own stub. Neither one crossed the
    # seam. The only check that could have caught it is a real loop reaching
    # real tier 2 through the real proposer, which is this one.
    seen, briefs = [], []

    def call(prompt):
        seen.append(prompt)
        if len(seen) > MOST_PROMPTS:
            raise _Runaway()
        # THE WORDS COME FROM THE TEST, NOT THE PROMPT (2026-10-27, D6 on
        # #519): the prompt names no proposal, so the stub takes the
        # search's proposal off the GroupBrief the test-side wrapper below
        # kept, which is what `loop.default_propose_group` takes. The rows
        # and their line numbers still come from the prompt.
        gb = briefs[-1]
        want = {getattr(gb, "pivot_line_no", 0): getattr(gb, "pivot_word", "")}
        want.update({getattr(a, "line_no", 0): getattr(a, "word", "")
                     for a in getattr(gb, "anchors", ())})
        rows = [_ROLE_ROW.match(r) for r in prompt.split("\n")]
        got = []
        for m in [x for x in rows if x]:
            n, text = m.group(1), m.group(2).strip()
            w = want.get(int(n))
            if not (text and w):
                return "I cannot answer that."
            spliced = swap_end_word(text, w)
            if spliced is None:
                return "I cannot answer that."
            got.append(f"L{n}: {spliced}")
        if not got:
            return "I cannot answer that."
        return "\n".join(got)

    R = Reviser()
    # 2026-09-08: the broader default retained unresolved pronunciation/
    # schema readings on this historical fixture (judged since 2026-10-01).
    # Its absence of a definite joint conflict cannot exercise the group
    # writer seam. Declare the exact coarse question; keep the default as a
    # control.
    broad = R.grade(SILVER_MIND, [[1, 3], [2, 3]])
    # 2026-10-01, THE ANY-READING RULE (CLAUDE.md standing rule 5): the
    # readings that left this default unresolved are asked one whole reading
    # at a time, so both pairs are now JUDGED. On the written fixture this
    # replaced, (1, 3) violated under every reading and (2, 3) held under
    # one and named it. Still no definite joint conflict, so the declared
    # coarse question below stays.
    # superseded: "the historical default remains explicitly unjudged".
    # 2026-10-02, THE BOUND WORDS (`MISSING.md` M-317, owner ruling): that
    # (2, 3) held only through other words of the two lines under one
    # reading. A group now holds when its BOUND words relate, so both pairs
    # are judged and both violate. The readings witness lives on in
    # `test_production_revision.py`. superseded: (2, 3) held and named its
    # readings. The drawn draft is KEPT for this answer
    # (`_object_run_reaches_tier_2`), so the check below is a premise.
    check("PREMISE (the draw's): the default grade judges this draft at its "
          "end words: both pairs answered, both violated, nothing refused",
          not broad['refusals'] and broad['pairs_refused'] == 0
          and [tuple(v['lines']) for v in broad['violations']]
          == [(1, 3), (2, 3)])
    declared = mandate([[1, 3], [2, 3]], n_lines=3,
                       default_relation='class:RHYME')
    _mp = ModelProposer(call)

    def propose_group(gb):
        briefs.append(gb)
        return _mp.propose_group(gb)
    try:
        res = revise_loop(R, SILVER_MIND, declared,
                          propose_group=propose_group)
    except _Runaway:
        check(f"the prompt-driven tier-2 run ends within {MOST_PROMPTS} "
              f"prompts", False, "stopped: the loop went on asking")
        return
    check("the loop reaches tier 2 through `ModelProposer` at all -- an "
          "arity mismatch here is a TypeError, not a quiet no-op",
          seen, f"{len(seen)} group prompt(s)")
    check("the prompt it was handed is the one `render_group` builds from "
          "that GroupBrief",
          len(seen) == len(briefs)
          and all(p == render_group(gb) for p, gb in zip(seen, briefs)))
    # THIS IS WHERE THE MISREADING SHOWED, and only here: section 7 builds
    # its own `PB`, so it could only ever be as right as the fixture. On a
    # REAL run the loop fills the two `_word` fields with its search's
    # proposal, and the old rendering turned that into "L3 ... (ends on
    # '<the proposed word>')" beside a line ending on another word — wrong
    # on both lines, in every one of these prompts.
    scans = [_end_word_claims(p) for p in seen]
    bad = [c for b, _ in scans for c in b]
    examined = sum(n for _, n in scans)
    check("across every prompt a real loop generated, not one misstates "
          "what a line currently ends on",
          bad == [], bad[:3])
    # AND THE DENOMINATOR, SAID OUT LOUD — 2026-08-15. The line above passed
    # against a `render_pair` carrying the exact 2026-08-14 misstatement,
    # because the shipped rendering makes NO status-quo claim (that IS the
    # fix) and the scanner therefore inspected nothing. "Zero false claims"
    # and "zero claims" are the same bytes and opposite facts, which is
    # doctrine 20 in a test. What the rendering does today is the STRONGER
    # property, so it is the one asserted; the scan above stays as the guard
    # for anyone who re-adds a claim, and the next check proves that guard
    # is alive rather than trusting it.
    check("and it makes NO such claim to begin with — the prompt prints the "
          "line and lets the writer read where it ends",
          examined == 0,
          f"{examined} status-quo claim(s) inspected across {len(seen)} "
          f"prompt(s)")
    pivot_no = next(m.group(1) for row in seen[0].split("\n")
                    for m in [_ROLE_ROW.match(row)] if m)
    planted = seen[0] + (f"\n  as they stand now, L{pivot_no} currently ends "
                         f"on '{PIVOT_WORD}'\n")
    bad_p, examined_p = _end_word_claims(planted)
    check("the guard is LIVE: plant the 2026-08-14 misstatement back into a "
          "real prompt and the scan reports it",
          examined_p == 1 and len(bad_p) == 1,
          f"examined {examined_p}, flagged {len(bad_p)}")

    # THE PROPOSAL IS REAL AND STAYS OUT OF THE PROMPT (2026-10-27, D6 on
    # #519): the search's words differ from what each line ends on now, and
    # no prompt names one of them.
    #
    # HOW "NAMES NONE" IS TESTED CHANGED WITH THE DRAWN DRAFT (2026-12-06).
    # The written fixture's search proposed rare words, so searching each
    # prompt for the proposed word was enough. A drawn draft's search can
    # propose a word the question's own sentences use, or the word another
    # line of the draft ends on, and the search for it then succeeds though
    # nothing named it (seen at seeds 3 and 4). So each prompt is rendered a
    # second time from the same `GroupBrief` with every proposed and offered
    # word replaced by words no prompt holds. A prompt that names a proposal
    # is a prompt those two texts differ in.
    import dataclasses

    def _others(words):
        return type(words)(D.absent[i % len(D.absent)]
                           for i in range(len(words)))
    proposals, naming = 0, []
    for p, gb in zip(seen, briefs):
        rows = [(getattr(gb, "pivot_text", ""), getattr(gb, "pivot_word", ""))]
        rows += [(getattr(a, "text", ""), getattr(a, "word", ""))
                 for a in getattr(gb, "anchors", ())]
        proposals += sum(1 for text, word in rows
                         if text and word and _last_word(text) != word.lower())
        other = dataclasses.replace(
            gb, pivot_word=PIVOT_WORD, pivot_offered=_others(gb.pivot_offered),
            pivot_line_offered=_others(gb.pivot_line_offered),
            pivot_line_forbidden=_others(gb.pivot_line_forbidden),
            anchors=tuple(dataclasses.replace(a, word=ANCHOR_WORD,
                                              offered=_others(a.offered))
                          for a in gb.anchors))
        if render_group(other) != p:
            naming.append(f"L{gb.pivot_line_no}")
    check("every proposal differs from its line's current end word, and no "
          "group prompt names one",
          proposals and not naming,
          f"{proposals} proposal(s); prompt(s) that change with the "
          f"proposed words: {naming}")
    # RESTATED 2026-08-17 under MANDATORY PURSUIT (loop.MANDATORY_PURSUE):
    # the ONE backtrack still lands — same pair, same lines — and the loop
    # then refuses to call the result a success, because the accepted word is
    # directionally modal and the pair proposer has no further move. The
    # subject of this check is that the PROMPT carries what the object does,
    # and it still does: one prompt, one accepted backtrack, byte-identical
    # final lines to `default_propose_group`'s run in test_loop §4.
    # REPINNED 2026-09-01 (`MISSING.md` M-185) from ~~no_progress~~: the
    # "modal residue" this check used to expect was the MENU's own doing —
    # the backtracked word was offered although the pivot's call sat in its
    # own modal head, so the accepted pair re-opened as MODAL_RHYME and the
    # loop refused to bless it. With the offer screened from the offered
    # word's side the same ONE backtrack lands and nothing stands after it.
    # The subject of this check is unchanged: the prompt carries what the
    # object does, and the outcome matches test_loop §4's object-driven run.
    # THE OBJECT-DRIVEN WRITER IS DECLARED, as the prompt-reader is: the
    # loop escalates to tier 2 only for a declared group proposer
    # (`_group_declared`), and since 2026-10-27 no empty offer sends an
    # undeclared run there first.
    # THE OBJECT-DRIVEN RUN IS THE DRAW'S OWN (`_object_run_reaches_tier_2`):
    # the draft was kept because that run accepts a tier-2 attempt, so it is
    # read back here and not run a second time.
    baseline = D.tier2_run
    check("a proposer reading only the prompt has the same accepted artifact and coverage as the object-driven writer",
          res.lines == baseline.lines and res.stop_reason == baseline.stop_reason
          and res.coverage == baseline.coverage
          and any(a.accepted and a.tier == 2 for rr in res.rounds for a in rr.attempts),
          f"{res.stop_reason} after {len(seen)} prompt(s)")
    check("L2 -- in neither backtracked group -- is untouched, so tier 2 "
          "stayed inside the group it named",
          res.lines[1] == SILVER_MIND[1], res.lines)


_ROLE_ROW = re.compile(r"^\s*(?:PIVOT|MEMBER)\s+L(\d+): (.*)$")
#: A STATUS-QUO claim, and the `s`/`ing` is what makes it one. The shipped
#: rendering says `L3 to bind on '<word>'` and `words L1 could bind on` — both
#: PROPOSALS, and both use the bare infinitive, so neither matches. What
#: matches is the present indicative quoting a word: the 2026-08-14 defect's
#: `(ends on '<word>')`, and any later re-phrasing of it (`L3 currently ends
#: on '<word>'`). Keyed on the VERB FORM rather than on one literal layout,
#: because the previous spelling of this scanner pinned two exact phrasings
#: that the fix then removed, and a detector matching nothing reads exactly
#: like a detector finding nothing (doctrine 20).
_ENDS_ON = re.compile(r"end(?:s|ing) on ['\"]([^'\"]+)['\"]")
#: The other half of the same defect: offering the anchor a word "instead of"
#: a word it does not in fact end on.
_INSTEAD = re.compile(r"instead of ['\"]([^'\"]+)['\"]")
_LINE_REF = re.compile(r"\bL(\d+)\b")


def _end_word_claims(prompt):
    """-> (false_claims, examined). Every place the prompt states what a line
    CURRENTLY ends on, and whether that statement is true.

    THE INVARIANT. A tier-2 prompt may say whatever it likes about what a
    line SHOULD end on; it may not misstate what a line DOES end on, because
    a writer answering it is then working from a draft that does not exist.
    Scanned over the RENDERED text rather than the `GroupBrief`, so it holds
    for however `render_group` phrases a claim.

    IT RETURNS ITS OWN DENOMINATOR, and that is the 2026-08-15 repair. The
    previous version returned only the bad list, and the shipped rendering
    makes NO status-quo claim at all — that IS the 2026-08-14 fix — so the
    list was empty because there was nothing to inspect, not because
    everything inspected was true. Same bytes, opposite meanings, which is
    doctrine 20 exactly. The caller now asserts the count as well as the
    verdict.

    ATTRIBUTION IS BY POSITION WITHIN THE ROW, not by the row's role, so a
    claim written anywhere — `... L3 currently ends on 'x' and L1 currently
    ends on 'y'` — is charged to the right line. Each quoted word belongs to
    the last `L<n>` printed before it.
    """
    texts = {}
    for row in prompt.split("\n"):
        m = _ROLE_ROW.match(row)
        if m:
            texts[m.group(1)] = _ENDS_ON.sub("", m.group(2)).strip()
    bad, examined = [], 0
    for row in prompt.split("\n"):
        refs = [(m.start(), m.group(1)) for m in _LINE_REF.finditer(row)]
        for claim in list(_ENDS_ON.finditer(row)) + list(
                _INSTEAD.finditer(row)):
            owner = [n for pos, n in refs if pos < claim.start()]
            if not owner or owner[-1] not in texts:
                continue
            examined += 1
            if _last_word(texts[owner[-1]]) != claim.group(1).lower():
                bad.append(row.strip())
    return bad, examined


def _last_word(text):
    """-> the final letter-bearing token of `text`, lowercased, or ''."""
    words = re.findall(r"[A-Za-z][A-Za-z']*", text)
    return words[-1].lower() if words else ""


def _labelled_line(prompt, marker):
    """-> the line text printed after `marker` in a tier-2 prompt, or None."""
    for row in prompt.split("\n"):
        if marker in row:
            body = row.split(":", 1)[1]
            return body.split("   (ends on")[0].strip()
    return None


def _proposed_word(prompt, marker):
    """-> the word the prompt says the search proposes for `marker`'s line.

    Read out of the rendered `THE SET THE GRADER'S OWN SEARCH IS PROPOSING`
    block by LINE NUMBER, so it cannot accidentally pick up another member's
    word, and so a rendering that stopped carrying the proposal at all makes
    the stub decline rather than silently answer from somewhere else.
    """
    line_no = None
    for row in prompt.split("\n"):
        if marker in row:
            m = re.search(r"L(\d+):", row)
            if m:
                line_no = m.group(1)
            break
    if line_no is None:
        return None
    m = re.search(r"^\s*L%s to bind on '([^']*)'$" % line_no, prompt,
                  re.MULTILINE)
    return m.group(1) if m else None


def test_model_proposer_surface():
    print("\n7b. ModelProposer's own contract")
    calls = []
    # The reply: the brief's own line with its end word moved to a word no
    # list holds.
    from quality.loop import swap_end_word
    swapped = swap_end_word(PLAIN_BRIEF.text, SWAPPED_END)

    def call(prompt):
        calls.append(prompt)
        return f"LINE: {swapped}"
    mp = ModelProposer(call)
    got = mp.propose(PLAIN_BRIEF, DRAFT, 0)
    check("propose(brief, lines, attempt) -> str",
          got == swapped, got)
    check("...and it renders exactly render_line's prompt",
          calls[0] == render_line(PLAIN_BRIEF, DRAFT, whole=(), attempt=0,
                                  reasons=None))
    mp.propose(PLAIN_BRIEF, DRAFT, 2, ["nothing was fixed"], WHOLE)
    check("the full 5-argument form is accepted positionally, and both "
          "extras reach the prompt",
          "nothing was fixed" in calls[1] and "LEXICAL_MONOTONY" in calls[1])
    # REPINNED 2026-11-21 (bug hunt finding 25): ~~"a response nothing can
    # be parsed out of is None, so the loop reads it as 'no further
    # proposal' and moves on"~~. That is what cost a line its whole retry
    # budget for one formatting slip. A reply that came back unreadable is an
    # `UnreadReply`, which uses one attempt; None is a writer that sent
    # nothing.
    from quality.propose import UnreadReply
    # DRAWN 2026-12-10 (typed words, round 3): the two options ~~"A line",
    # "B line"~~ are two drawn plain lines; the stub's chat stays.
    unread = ModelProposer(lambda p: "Sorry, two options:\n"
                           + "\n".join(CHAT_ROWS)
                           ).propose(PLAIN_BRIEF, DRAFT, 0)
    check("a response nothing can be parsed out of is an UnreadReply that "
          "says why, not None",
          isinstance(unread, UnreadReply)
          and "discarded unread" in unread.unread_reason
          and "LINE:" in unread.unread_reason, repr(unread))
    long_line = ModelProposer(lambda p: "x" * (propose.MAX_LINE_CHARS + 1)
                              ).propose(PLAIN_BRIEF, DRAFT, 0)
    check("a line past the limit is an UnreadReply that names the limit",
          isinstance(long_line, UnreadReply)
          and str(propose.MAX_LINE_CHARS) in long_line.unread_reason,
          repr(long_line))
    group = PB(pivot_line_no=3, pivot_text=DRAFT[2], pivot_word=T3,
               anchors=(), label="A", members=(1, 3), brief=PIVOT_BRIEF,
               lines=DRAFT, attempt=0, reasons=None, whole=())
    # DRAWN 2026-12-10 (typed words, round 3): the one row ~~"only one
    # row"~~ is a drawn plain line.
    check("a group response nothing can be parsed out of is an UnreadReply",
          isinstance(ModelProposer(lambda p: f"L1: {ONLY_ROW}"
                                   ).propose_group(group), UnreadReply))
    check("a non-string response is None rather than a crash: nothing came "
          "back, which is the one thing None means",
          ModelProposer(lambda p: None).propose(PLAIN_BRIEF, DRAFT, 0) is None
          and ModelProposer(lambda p: None).propose_group(group) is None)

    def custom(text):
        return text.upper()
    check("`parse=` overrides the tier-1 parser only",
          ModelProposer(call, parse=custom).propose(PLAIN_BRIEF, DRAFT, 0)
          == f"LINE: {swapped}".upper())

    def boom(prompt):
        raise RuntimeError("transport is down")
    try:
        ModelProposer(boom).propose(PLAIN_BRIEF, DRAFT, 0)
        raised = False
    except RuntimeError:
        raised = True
    check("an exception from `call` PROPAGATES -- an outage is not a model "
          "declining, and a loop that cannot tell them apart reports a dead "
          "end for a network failure", raised)

    check("no network, no client, no key: the module imports `re` and "
          "nothing else",
          _imports_of_propose() == {"re"}, _imports_of_propose())


def _imports_of_propose():
    """-> the set of top-level modules `quality/propose.py` imports.

    Read off the SOURCE rather than off `sys.modules`, so this cannot be
    satisfied by an import that happened to run already.
    """
    src = open(os.path.join(HERE, "propose.py"), encoding="utf-8").read()
    mods = set()
    for row in src.split("\n"):
        m = re.match(r"^(?:import|from)\s+([A-Za-z_][\w.]*)", row)
        if m:
            mods.add(m.group(1).split(".")[0])
    return mods


def test_the_offer_carries_no_schema_gap_disclosure():
    """§7e — the candidate field is judged against every relation (coarse
    and registry schemas), so no renderer discloses a schema route the
    field skipped: the brief carries no such coordinate and `propose.py`
    prints no such sentence. The obligation is stated as a relation, not
    as a rhyme."""
    print("\n7e. no schema-gap disclosure; the obligation names relations")
    from quality.revise import Brief
    import dataclasses
    src = open(os.path.join(HERE, "propose.py"), encoding="utf-8").read()
    check("`Brief` carries no schema-route note",
          "schema_route_note" not in {f.name for f in dataclasses.fields(Brief)})
    check("`propose.py` prints no '77-SCHEMA' disclosure",
          "77-SCHEMA" not in src and "schema_route_note" not in src)
    from quality.propose import _mandate_block
    b = B(must_answer=[("A", [1, 3], [(3, OTHER_CALL)])])
    out = "\n".join(_mandate_block(b))
    check("the mandate block says 'must stand in at least one relation with'",
          "must stand in at least one relation with" in out
          and "must rhyme with" not in out, out)
    # A GROUP THAT DECLARES A RULE IS STATED BY IT (bug hunt 2026-11-20,
    # finding 2). The sentence above is the default obligation; it was
    # printed for every group, and a declared group is graded by more.
    row = ("RULE of group A (a declared type), where N and M are any two "
           "lines of the group, N first, P is the part of line N the rule "
           "reads and Q the part of line M: P and Q are the same word.")
    other = row.replace("the same word", "different words")
    ruled = "\n".join(_mandate_block(B(
        must_answer=[("A", [1, 3], [(3, OTHER_CALL)])], group_rules={"A": (row,)})))
    check("a group that declares a rule is stated by that rule, printed "
          "under its row, and not as 'at least one relation'",
          "  group A [1, 3] — this line must satisfy the rule printed under "
          f"this row with each of: L3 ('{OTHER_CALL}')\n    " + row == ruled,
          ruled)
    both = "\n".join(_mandate_block(B(
        must_answer=[("A", [1, 3], [(3, OTHER_CALL)])],
        group_rules={"A": (row, other)})))
    check("a group that declares two is stated by both",
          "  group A [1, 3] — this line must satisfy every rule printed "
          f"under this row with each of: L3 ('{OTHER_CALL}')\n    " + row
          + "\n    " + other == both, both)
    check("a rule declared for another group changes nothing here",
          "\n".join(_mandate_block(B(
              must_answer=[("A", [1, 3], [(3, OTHER_CALL)])],
              group_rules={"B": (row,)}))) == out)
    check("a RETURN is stated as a return whatever rule its label carries",
          "RULE of group" not in "\n".join(_mandate_block(B(
              must_answer=[("A", [1, 3], [(3, OTHER_CALL)])],
              return_groups=("A",), group_rules={"A": (row,)}))))
    from quality.propose import DECLARED_RULES_HEADING, render_group
    repair = dict(whole_repair=True, whole=(), mandate_description="  A: lines [1, 3]",
                  lines=REPAIR, attempt=0, reasons=None, members=(1, 3))
    plain = render_group(PB(**repair))
    with_rows = render_group(PB(**repair, rule_rows=(row,)))
    check("the question that repairs the declared requirements prints "
          "every declared group's rule under the mandate, and nothing "
          "else in it moves",
          with_rows == plain.replace(
              "  A: lines [1, 3]\n\nCURRENT DRAFT",
              "  A: lines [1, 3]\n\n" + DECLARED_RULES_HEADING + "\n  "
              + row + "\n\nCURRENT DRAFT")
          and DECLARED_RULES_HEADING not in plain, with_rows)
    # A MEMBER'S OTHER GROUPS (2026-11-22, the follow-up to finding 2). The
    # block that tells another member what it "must also answer" gave the
    # words of its other groups and never the rule one of them declares.
    coupled = dict(pivot_line_no=3, pivot_text=REPAIR[2], pivot_word="",
                   pivot_offered=(), label="A", members=(1, 3),
                   brief=B(must_answer=[("A", [1, 3],
                                         [(1, _end(REPAIR[0]))])]),
                   lines=REPAIR, attempt=0, reasons=None, whole=())
    member = dict(line_no=1, text=REPAIR[0], word="", offered=(),
                  calls=(OTHER_CALL,))
    bare = render_group(PB(**coupled, anchors=(AS(**member),)))
    ruled_member = render_group(PB(**coupled, anchors=(
        AS(**member, call_rules=(row.replace("group A", "group B"),)),)))
    said = (f"  Besides group A [1, 3], L1 must also answer: "
            f"'{OTHER_CALL}'.\n")
    check("a member's own block prints the rule of each other group it "
          "must still answer, under the row that lists the words, and "
          "nothing else in the question moves",
          said in bare and "RULE of group" not in bare
          and ruled_member == bare.replace(
              said, said + "    " + row.replace("group A", "group B") + "\n"),
          ruled_member)


def test_the_protected_lines_are_every_line_outside_the_question():
    """7f — "LINES THAT MUST NOT CHANGE" names EVERY line the answer may not
    touch, not the lines the grader found nothing on (2026-10-18, BB8's
    straddle run on live `df11e3b7`). An 8-line draft with a NOTE on every
    line but L3, asked a batch question for L5 and L7, printed "L3 — the
    grader found nothing on them" while rule 2 enforced that only the
    batch's lines change: the stored `keep` is "lines with no findings",
    and a line carrying a note is still not this question's to change."""
    print("\n7f. the protected set is every line outside the question")
    from quality.propose import render_batch
    lines = list(EIGHT)
    # The stored field exactly as that run held it: only L3 had no finding.
    b5 = B(line_no=5, text=lines[4], keep=[3])
    b7 = B(line_no=7, text=lines[6], keep=[3])

    def protected(text):
        # The comma-joined L<n> list on the line under each heading.
        rows = text.split("\n")
        out = []
        for i, row in enumerate(rows):
            if row.strip() == "LINES THAT MUST NOT CHANGE":
                out.append(re.findall(r"L(\d+)", rows[i + 1].split("—")[0]))
        return out

    batch = protected(render_batch([b5, b7], lines))
    check("a batch brief protects L1-L4, L6 and L8 under every member",
          batch == [["1", "2", "3", "4", "6", "8"]] * 2, f"{batch}")
    single = protected(render_line(b5, lines))
    check("a single-line brief protects every line but its own",
          single == [["1", "2", "3", "4", "6", "7", "8"]], f"{single}")
    text = render_batch([b5, b7], lines)
    check("the stated reason is the question, not the grader's silence",
          "the grader found nothing on them" not in text, "")
    # A return group's members are all this answer's targets: none of them
    # is listed as protected, every other line is.
    br = B(line_no=2, text=lines[1], keep=[4], return_members=(2, 6))
    ret = protected(render_line(br, lines))
    check("a return group's members are targets, every other line protected",
          ret == [["1", "3", "4", "5", "7", "8"]], f"{ret}")
    # THE ONE CASE THE OLD SENTENCE WAS TRUE, kept byte-identical: a single
    # line asked, no clean line outside it. It printed no list, and "only
    # asked for this one" is what rule 2 enforces. A BATCH with no clean
    # line is not that case: "this one" would be false, so it lists.
    allnoted = render_line(B(line_no=5, text=lines[4], keep=[]), lines)
    check("a single-line question with a note on every other line keeps the "
          "old sentence, byte for byte",
          "  (the grader found something on every line; you are still only "
          "asked for this one)" in allnoted, "")
    bn = protected(render_batch([B(line_no=5, text=lines[4], keep=[]),
                                 B(line_no=7, text=lines[6], keep=[])], lines))
    check("...but a batch with a note on every other line lists them",
          bn == [["1", "2", "3", "4", "6", "8"]] * 2, f"{bn}")


if __name__ == "__main__":
    for fn in (test_render_is_deterministic,
               test_forbidden_words_are_present_and_labelled,
               test_reasons_reach_the_prompt,
               test_whole_draft_findings_are_context_not_a_task,
               test_a_pivot_and_a_joint_conflict_are_stated,
               test_the_enforced_rules_are_verifys_own_reasons,
               test_the_two_writing_bans_are_stated_as_rules,
               test_parse_accepts_the_supported_shapes,
               test_parse_group_needs_every_marker,
               test_group_prompt_states_the_tier2_situation,
               test_the_stand_in_agrees_with_the_dataclass_it_stands_in_for,
               test_the_offer_carries_no_schema_gap_disclosure,
               test_the_protected_lines_are_every_line_outside_the_question,
               test_model_proposer_surface,
               test_model_proposer_serves_a_real_tier_2,
               test_model_proposer_drives_a_real_loop_to_success,
               test_a_forbidden_word_is_rejected_by_the_grader):
        fn()
    print("=" * 62)
    if FAILURES:
        print(f"{len(FAILURES)} FAILING: {', '.join(FAILURES)}")
        sys.exit(1)
    print("all propose regressions pass")
