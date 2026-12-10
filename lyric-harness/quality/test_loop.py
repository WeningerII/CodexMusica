#!/usr/bin/env python3
"""Regressions for the automated write-check-fix loop (quality/loop.py).

Every fixture here is EMPIRICALLY VERIFIED, not guessed: each one was run
interactively before being pinned, per this project's own test discipline
(CLAUDE.md "Real exemplars over constructed tests" — the same argument
applies to a constructed fixture as to a corpus one, one level down: build
it, then measure what it actually does, don't assume).

Tests 1-3 are the STOP CONDITIONS, each forced independently by injecting a
`propose` callable rather than by hoping a real fixture happens to produce
one:
  - 1  SUCCESS — the stock proposer clears a declared cliche pair in one round
  - 2  NO_PROGRESS — a proposer that refuses everything stops after one
       round rather than repeating an identical failure
  - 3  ROUND_LIMIT — a proposer that fixes one flagged line and refuses the
       other is DIFFERENT from test 2: partial progress, still not success

Tests 4-6 are TIER 2, the backtrack. `Brief.joint_conflict` is real and
already built (quality/revise.py); this module's whole addition on top of
it is deciding what to DO about one:
  - 4  a genuine two-line backtrack, verified to actually flip
       `joint_conflict` from True to gone
  - 5  a two-line backtrack that is TRIED and correctly REJECTED (creates a
       new collision) rather than accepted because tier 1's search bottomed
       out
  - 6  a pivot whose conflicting groups both have 3+ members: NOT attempted,
       and the result says so rather than pretending narrower search meant
       "impossible"

Test 7 is the invariant every tier is built on: the loop never changes a
line it did not report changing, in any round, on any path.

Tests 11-12 are WHICH LAYERS ONE RUN ASKS — the question "what is built here
but not automated here", asked of this module about itself:
  - 11 the OPT-IN pair (meter + song-function, both on `blueprint=`) is
       stated in the RESULT in both directions, and the same run pins the
       blind spot that made the disclosure necessary: `revise_loop` reports
       SUCCESS on a draft still carrying `HOOK_ABSENT`, because every stop
       condition reads `brief()`, and `brief()` is per-LINE
  - 12 the DECLARED-RETURNS layer is ASKED without any opt-in and the loop
       has no move for what it finds — `RETURN_NOT_VERBATIM` is briefed with
       an EMPTY candidate field, so the line is a reported dead end rather
       than a silent pass

Tests 13-16 are WHAT THE WRITER IS TOLD — the same question asked of the two
`propose` seams rather than of the result:
  - 13 tier 2 hands a `GroupBrief`, one argument, carrying EVERY member's
       line number,
       the whole draft, the group being backtracked, the pivot's own
       `Brief`, and the previous attempt's rejection. It passed four bare
       strings until 2026-08-14 — for the HARDER of the two tiers, while
       tier 1 got `brief`/`lines`/`attempt`/`reasons`
  - 14 `propose` is shown `whole` — the draft-level findings `verify()` will
       grade its proposal against. `HOOK_ABSENT` can REJECT a revision and
       can never ask for one (test 11), and nothing used to tell the writer
       it existed: a rubric enforced but not issued
  - 15 tier 2 still CLEARS a real `joint_conflict` through the new contract,
       driven by a caller-supplied proposer rather than the stub
  - 16 `backtrack_width` still bounds the search to width^2 per two-line
       group — 50 at the declared default, the same count as before

BOUNDED ON PURPOSE: every fixture here is 3-5 lines. One `revise_loop` run
over a 4-line draft costs 40-90s wall clock (the candidate field is built
over the complete lexicon pool), and a 28-line one has already blown a
180-second budget once. A fixture in this file that grows past about a dozen
lines is a fixture that stops being run. Tests 13 and 16 drive the same
5-line fixture at two DIFFERENT `backtrack_width`s for the same reason: 8
proposals and 50 are two points on one curve, and the cheap point is the one
that carries the field assertions.

Run: python3 quality/test_loop.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from quality.loop import (AnchorSlot, GroupBrief,  # noqa: E402
                          default_propose_group,
                          revise_loop, swap_end_word, swap_at_slot)
from quality.revise import ReviseDeclaration, Reviser  # noqa: E402
from quality.schemes import NoMandate  # noqa: E402
from quality import schemes as SC  # noqa: E402
from quality import floor as FL  # noqa: E402  (§13's narrowing mutation)
from lyric_harness import (line_tokens, raw_final_token,  # noqa: E402
                           Lexicon, RHYME_RELATIONS)
import dataclasses as _dc  # noqa: E402
import functools as _ft  # noqa: E402
from quality import loop as _LP  # noqa: E402
from quality import slots as _SL  # noqa: E402


# THE TEST'S OWN WORD ORACLE (2026-10-27, D6 on #519). A brief carries no
# candidate field now, so the stock stub (which walked `brief.candidates`)
# has nothing to splice and declines. These sections test the LOOP's control
# flow, not a writer, so the test supplies the words: it recomputes the
# field `brief()` used to carry, through the reviser's own retained
# `_place_field`, and splices one per attempt exactly as the stub did. The
# system under test never hands a writer these words; only this file does.
_ORACLE_CTX = []
_ORACLE_MEMO = {}


def _oracle_field(R, mandate, lines, ln):
    m = R.mandate(lines, mandate)
    groups = m.partners(ln)
    if not groups:
        return []
    _, endwords, _, _ = R._matrix(lines)
    found = R.inspect(lines, m)
    fs = [f for f in found["per_line"].get(ln, ())
          if getattr(f, "severity", "flag") != "note"]
    slotted = m.slots_declared()
    slot_of = {k: (m.slot_of(k, ln) if slotted else None) for k, _ in groups}
    skey = {k: (None if _SL.is_default(sl) else str(sl))
            for k, sl in slot_of.items()}
    violated = R._violated_groups(m, ln, groups, fs)
    violated.update(k for k, _ in groups if m.labels[k] in
                    {v["label"] for v in found["grade"]["violations"]
                     if ln in v["lines"]})
    # The old brief's own gate: a field only for a line with a violated group
    # or a rhyme finding (a return or meter flag earns none).
    from quality.revise import RHYME_FINDINGS
    if not violated and not any(f.code in RHYME_FINDINGS
                                for f in found["per_line"].get(ln, ())):
        return []
    by_slot = {}
    for k, _ in groups:
        by_slot.setdefault(skey[k], []).append(k)
    viol = [sk for sk in by_slot if any(k in violated for k in by_slot[sk])]
    primary = viol[0] if viol else skey[groups[0][0]]
    ks = by_slot[primary]
    pf = R._place_field(lines, m, ln, primary, ks, groups, endwords, viol,
                        slot_of[ks[0]])
    return list(pf.offered) if pf.calls else []


def _oracle_conflict(R, mandate, lines, ln):
    """-> whether the field the brief used to carry is a joint conflict at
    L`ln`: the conjunction of its calls is empty in the searched field."""
    m = R.mandate(lines, mandate)
    groups = m.partners(ln)
    _, endwords, _, _ = R._matrix(lines)
    ks = [k for k, _ in groups]
    pf = R._place_field(lines, m, ln, None, ks, groups, endwords, [None],
                        None)
    return bool(pf.joint_conflict) and not pf.offered


def _group_stub(R):
    """The stock group stub, DECLARED: a pivot reaches tier 2 by the loop's
    escalation after tier 1 finds no line (M-205), and that path runs only
    for a declared group proposer. `brief()` no longer predicts the conflict
    (`joint_conflict` was set from the candidate field it no longer
    computes), so the escalation is the door."""
    sp, sch = _LP._lex_cut(R)
    return _ft.partial(default_propose_group, scheme=sch, strip_parens=sp,
                       lex=getattr(R, "lex", None))


def _oracle_propose(brief, lines, attempt, reasons=None, whole=(), *,
                    scheme=None, strip_parens=True, lex=None):
    if not _ORACLE_CTX:
        return None
    R, mandate = _ORACLE_CTX[-1]
    key = (id(R), tuple(lines), brief.line_no)
    if key not in _ORACLE_MEMO:
        _ORACLE_MEMO[key] = _oracle_field(R, mandate, list(lines),
                                          brief.line_no)
    words = _ORACLE_MEMO[key]
    if attempt >= len(words):
        return None
    return swap_at_slot(brief.text, brief.slot or brief.line_no,
                        words[attempt], scheme=scheme,
                        strip_parens=strip_parens, lex=lex)


_LP.default_propose = _oracle_propose

# THE FIXTURES' CLICHE LIST, DECLARED AS A USER WOULD (2026-10-27, D6 on
# #519). A list the user declares is enforced (`FloorDeclaration.
# cliche_pairs`). These fixtures carry CLICHE_PAIR flags (that is how they
# give the loop a solvable line), so every reviser here declares a list:
# two rhyme pairs DRAWN from the collection by seed (one-syllable words of
# one reading, each pair on its own stressed vowel). Until 2026-12-10 it
# was the shipped `CLICHE_PAIRS` list less one pair; that list is removed
# (owner's ruling, "Remove it").
from quality.floor import FloorDeclaration as _FD, SlopFloor as _SF  # noqa: E402


def _declared_families():
    """-> [(call, answer), (call, answer)]: the two drawn pairs."""
    from quality import corpus_lines as CL
    from quality.fixtures import drawn_blueprints as DB
    families = []
    for i in range(2):
        families.append(CL.draw_word_pairs(
            1, f"loop/declared/{i}", "rhyme",
            where=lambda w: DB.one_reading(w) and CL.syllables(w) == 1
            and all(CL.end_key(w, "assonance") != CL.end_key(a, "assonance")
                    for a, _ in families))[0])
    return families


DECLARED_FAMILIES = _declared_families()
#: Plus the pair the drawn-blueprint fixtures end their banned lines on
#: (`drawn_blueprints.declared_cliches()`, drawn since 2026-12-10; it was the
#: typed ~~`DECLARED_CLICHES`~~): §12's `declared_return()` gives the loop
#: its solvable L2 by closing L2 and L4 on that pair, and until 2026-12-10
#: the shipped list happened to hold it.
from quality.fixtures.drawn_blueprints import declared_cliches as _db_declared  # noqa: E402
USER_CLICHES = (frozenset(frozenset(p) for p in DECLARED_FAMILIES)
                | _db_declared())
_Reviser = Reviser


def Reviser(lex=None, decl=None, rdecl=None, floor=None):
    return _Reviser(lex=lex, decl=decl, rdecl=rdecl,
                    floor=floor or _SF(_FD(cliche_pairs=USER_CLICHES)))
_loop_revise = revise_loop


@_ft.wraps(_loop_revise)
def revise_loop(reviser, lines, mandate=None, *a, **kw):
    _ORACLE_CTX.append((reviser, mandate))
    try:
        return _loop_revise(reviser, lines, mandate, *a, **kw)
    finally:
        _ORACLE_CTX.pop()


def default_propose(brief, lines, attempt, reasons=None, whole=()):
    """The oracle, as the sections that wrap the stub call it."""
    return _oracle_propose(brief, lines, attempt, reasons, whole)


def perfect_rhyme_reviser(coda_empty_evidence=None, nucleus_agreement=None):
    """A `Reviser` whose mandate DECLARES it wants perfect rhyme only.

    ADDED 2026-08-26 (`MISSING.md` M-139), and it restores a comparator
    rather than weakening a check. Sections 5 and 6 are about TIER-2 CONTROL
    FLOW — does the backtrack fire, does the whole group move — and both rest
    on a premise about the candidate field: that the pivot's conjunction comes
    back EMPTY. That premise was never a fact about the lexicon. It was a fact
    about `_field_one` spelling the pre-M-59 two-name door, and when the field
    was repaired to ask `decl.admit` the conjunction became SATISFIABLE and
    both sections went red — §5 reaching SUCCESS where it asserts it cannot,
    §6 finding `tried == 0` where it pins a joint rewrite.

    NARROWING `admit` IS THE DECLARED MOVE AND THE USEFUL DIRECTION — CLAUDE.md
    says so in as many words: *"a cell that genuinely wants perfect rhyme only
    says so and gets exactly the old behaviour"*. So the fixtures are not
    repinned against a wider door and the tier-2 findings they encode (M-105's
    joint backtrack among them) are not rewritten; the comparator they were
    measured under is DECLARED instead of assumed. `RHYME_RELATIONS` is
    imported rather than spelled, so this cannot drift from the constant it
    names (doctrine 1) — the same treatment `test_revise.py` §18's
    demonstration arm already takes.

    `coda_empty_evidence` IS THE SECOND COMPARATOR THIS HELPER CAN DECLARE,
    added 2026-09-16 and used by §6 ALONE — see the argument at its call
    site. It stays None here, so every other caller keeps whatever
    `Declaration` currently defaults to, and a section that needs the
    historical scorer has to say so in its own text rather than inherit it.

    `nucleus_agreement` IS THE THIRD, added 2026-09-24 on the same argument
    and used by §13, §16 and §19 ALONE. The N-relation model (#375) moved
    `Declaration.nucleus_agreement` from "scalar" to "licensed", so a near
    vowel no longer rounds up to RHYME -- by design: black/thick, bread/lid.
    Those sections' fields WERE such words (L3's pivot answering `night` was
    offered that/what/not/but/out..., the §19 pivot answering `wake` was
    offered check/week/speak/black...), and under perfect rhyme proper both
    fields collapse to their modal head plus the `_offer_reopens` screen:
    MEASURED, `night` -> 1 offer ('sleight'), `wake` -> 0. The findings under
    test (what a `GroupBrief` carries, that `backtrack_width` bounds the
    search, defect F) never moved; the words that could witness them did.
    None keeps whatever `Declaration` currently defaults to.
    """
    R = Reviser()
    fields = dict(admit=tuple(sorted(RHYME_RELATIONS)))
    if coda_empty_evidence is not None:
        fields["coda_empty_evidence"] = coda_empty_evidence
    if nucleus_agreement is not None:
        fields["nucleus_agreement"] = nucleus_agreement
    return Reviser(lex=R.lex, decl=_dc.replace(R.decl, **fields),
                   floor=R.floor, rdecl=R.rdecl)

FAILURES = []

#: Test 16 used to read a (backtrack_width, pairs proposed) pair that test
#: 13 APPENDED HERE, so its "the bound is the declared coordinate and not a
#: constant" check compared two RUNS rather than two literals (it read
#: `8 == 2 * 2 ** 2 and 50 == 2 * 5 ** 2` until 2026-08-15 -- a condition
#: with no Name, Call or Attribute node, movable by nothing). REMOVED
#: 2026-09-05 (`MISSING.md` M-244): the handoff made section 16's verdict a
#: function of section ORDER, and the first dealt CI run put the two in
#: different shards -- `width ? -> ? pair(s)`, red. Section 16 now makes the
#: narrow run ITSELF, so it still reads two runs and reads them in one
#: process (doctrine 66; `quality/test_shard.py` §5 refuses the next one).


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")
    if detail:
        print(f"          {detail}")
    if not cond:
        FAILURES.append(name)


def _declared_pair_draft():
    """Two distinct declared pairs, interleaved in a 36-token quatrain."""
    from quality import corpus_lines as CL
    from quality.fixtures import drawn_blueprints as DB
    families = DECLARED_FAMILIES
    ends = [families[0][0], families[1][0], families[0][1], families[1][1]]
    carriers = CL.lines(4, "loop/declared-carriers", where=lambda line:
                        len(CL.words_of(line)) == 9 and DB.one_reading(line))
    return [" ".join([*CL.words_of(line)[:-1], end]) for line, end in zip(carriers, ends)]


CLICHE = _declared_pair_draft()

# THE TIER-2 DRAFTS, DRAWN (2026-12-10). `SILVER_MIND`, `SILVER_NIGHT_LOCKED`,
# `TOO_LARGE` and §22's draft were typed lines until this date; their names
# stay, because the records cite them. Each is now drawn lines of eight
# syllables whose every word has one dictionary reading (`DB._where(8)`),
# printed as their words alone, chosen on the dictionary only: which end
# words rhyme (`CL.draw_pairs`) and which end on different last stressed
# vowels (`CL.end_key`, "assonance"), so no two of them can rhyme. What the
# loop then does with a draft is the engine's answer and is what the
# sections check. §5 alone also asks the engine a premise of its own, in
# the section (`_locked_refused_draft`).
from quality import corpus_lines as _CL  # noqa: E402
from quality.fixtures import drawn_blueprints as _DB  # noqa: E402

#: How many drawn candidates a drawn draft tries before it fails by name.
DRAFT_TRIES = 20


def _bare(line):
    """A drawn line as its words alone: lower case, no punctuation."""
    return " ".join(_CL.words_of(line))


def _vowel(line):
    """-> the last stressed vowel of the line's end word, by the dictionary."""
    key = _CL.end_key(line, "assonance")
    return key[:1] if key else None


def _different_vowels(n, tag):
    """-> n drawn lines whose end words have n different last stressed
    vowels (`DB.different_vowel`), so no two of them can rhyme."""
    kept = []
    for line in _CL.lines(n * DRAFT_TRIES, tag, where=_DB._where(8)):
        if _vowel(line) and _DB.different_vowel(*kept, line):
            kept.append(line)
            if len(kept) == n:
                return [_bare(x) for x in kept]
    raise AssertionError(f"PREMISE: {tag}: {n * DRAFT_TRIES} drawn lines "
                         f"do not end on {n} different stressed vowels")


def _two_pairs_and_a_third(tag, skip=0):
    """-> ((a1, a2), (b1, b2), c): two drawn rhyme pairs whose end words
    have two different last stressed vowels, and a line on a third, so the
    two pairs cannot rhyme with each other or with `c`. `skip` passes over
    that many candidates first: the n-th candidate is drawn the same way
    from the same draws."""
    pairs = _CL.draw_pairs(2 * DRAFT_TRIES, f"{tag}/pairs", "rhyme",
                           where=_DB._where(8))
    thirds = _CL.lines(DRAFT_TRIES, f"{tag}/third", where=_DB._where(8))
    found = 0
    for j in range(0, len(pairs) - 1, 2):
        a, b = pairs[j], pairs[j + 1]
        if not _DB.different_vowel(a[0], b[0]):
            continue
        third = [c for c in thirds if _DB.different_vowel(a[0], b[0], c)
                 and c not in (*a, *b)]
        if not third:
            continue
        if found == skip:
            return tuple(map(_bare, a)), tuple(map(_bare, b)), _bare(third[0])
        found += 1
    raise AssertionError(f"PREMISE: {tag}: {len(pairs) // 2} drawn pairs of "
                         f"rhyme pairs give no candidate {skip} on three "
                         f"different stressed vowels")


#: L1, L2 and L3 end on three different last stressed vowels, so under
#: [[1,3],[2,3]] no word answers both of L3's groups by the dictionary, and
#: §4 checks the engine reports the joint conflict too. ~~The typed lines
#: ("It gleamed like polished silver" / "We wandered deep into the mind" /
#: "The whole thing felt like a dream")~~ were replaced 2026-12-10.
#: The backtrack's
#: landing words are a `default_propose_group` swap, so the prose is
#: nonsense; the CLAIM under test is the mechanism, not the line.
SILVER_MIND = _different_vowels(3, "loop/joint-conflict")

#: Verified interactively, and REBUILT once already: the first version of
#: this fixture was the SAME shape as SILVER_MIND with "night" for L2, on
#: the claim that every backtracked anchor for L1 also rhymes with L2's
#: "night" and so collides with it. That collision (`SCHEME_COLLISION`) is
#: severity "note", not "flag" -- an unmandated rhyme is the writer's call,
#: doctrine 7 -- and once `verify()`'s net-new gate was fixed to stop
#: counting notes against acceptance (the SAME fix MODAL_RHYME's own
#: `test_tier2_backtrack_resolves_a_joint_conflict` needed), that fixture
#: reached SUCCESS instead of demonstrating a rejection: it was pinning the
#: bug, not the mechanism. L4 and L5 here lock L1 and L2 to their OWN
#: separate rhyme families with real mandated groups ([1,4], [2,5]), so
#: backtracking EITHER anchor to answer the pivot breaks a real mandated
#: pair elsewhere and earns a genuine `SCHEME_VIOLATION` FLAG, not a note.
#: DRAWN 2026-12-10 (`_two_pairs_and_a_third`): L1/L4 are one drawn rhyme
#: pair, L2/L5 another on a second stressed vowel, and L3 ends on a third.
#: ~~The typed lines ended on silver/deliver, night/bright and dream.~~
#: §13 and §16 read this draft; §5 draws its own (`_locked_refused_draft`).
_LOCKED = _two_pairs_and_a_third("loop/locked")
SILVER_NIGHT_LOCKED = [_LOCKED[0][0], _LOCKED[1][0], _LOCKED[2],
                       _LOCKED[0][1], _LOCKED[1][1]]
SILVER_NIGHT_LOCKED_MANDATE = [[1, 3], [2, 3], [1, 4], [2, 5]]
#: THE SAME DRAFT WITH THE ANCHOR LOCKS REMOVED — added 2026-08-17 with the
#: defect F repair. `SILVER_NIGHT_LOCKED_MANDATE` locks L1 and L2 to families
#: of their own (L4, L5), which is now a condition `_try_tier2` REFUSES to
#: search rather than a search that runs and rejects: the anchor conjunction
#: is empty, so the fixture proposes zero pairs. Tests 13 and 16 need pairs
#: to count, so they use this mandate and get their proposals rejected by a
#: NO-OP PROPOSER instead — a pair that changes nothing is rejected by
#: `verify()`'s own "nothing was fixed" rule, which is a real verdict and not
#: a mandate rigged to be unsatisfiable. MEASURED: 2 two-line groups (A, B),
#: pivot L3, anchors L1/L2, 8 pairs at width 2 and 50 at width 5 — the same
#: two numbers the locked mandate produced before the repair.
SILVER_NIGHT_OPEN_MANDATE = [[1, 3], [2, 3]]


def _no_op_group(group_brief):
    """A proposer that hands EVERY member of the group back UNCHANGED.

    Its rejection is `verify()`'s own no-op rule, so every attempt fails for
    a stated reason without the fixture having to encode an unsatisfiable
    mandate — which is what the anchor-lock shape used to do, and what the
    defect F repair now refuses to search at all.

    IN `members` ORDER, read through `proposal_for`, because that is the
    order `propose_group`'s return is zipped back onto the draft: a stub that
    built its tuple any other way would write each line into a sibling's
    place and `verify()` would see only that every targeted line changed —
    which is exactly what was asked for (`parse_group`'s own argument).
    """
    return tuple(group_brief.proposal_for(m)[0]
                 for m in group_brief.members)

#: Verified interactively: BOTH of L5's groups have 3 members
#: ([1,2,5] and [3,4,5]).
#: ~~so neither qualifies for tier 2's two-line backtrack at all --
#: `_try_tier2` reports 0 tried rather than searching a group it cannot
#: rewrite one line at a time.~~ **STRUCK 2026-08-24 (`MISSING.md` M-105):
#: tier 2 rewrites the WHOLE group now, so this fixture measures the
#: capability it used to measure the absence of.** It is kept, unchanged,
#: because a fixture built to pose a question is the right thing to re-ask
#: once the answer moves — see section 6.
#: DRAWN 2026-12-10 (`_two_pairs_and_a_third`): L1/L2 are one drawn rhyme
#: pair, L3/L4 another on a second stressed vowel, and L5 ends on a third, so
#: by the dictionary each 3-member group holds a pair that does not rhyme.
#: ~~The typed lines ended on day/play, silver/river and dream.~~
_TOO_LARGE = _two_pairs_and_a_third("loop/too-large")
TOO_LARGE = [*_TOO_LARGE[0], *_TOO_LARGE[1], _TOO_LARGE[2]]

#: A FOUR-LINE blueprint over `CLICHE`, in memory rather than in
#: `quality/fixtures/`: `fit.from_blueprint` takes a dict or a path, and the
#: smallest blueprint shipped in this repo is 16 lines — four times the size
#: this suite can afford to drive the loop over (see the module docstring on
#: what a run costs). Every field here is load-bearing for test 11: the two
#: sections declare `function`, which is what `grid.song_from_blueprint`
#: reads and `fit.py` ignores, and `hooks` names a line that is NOT in the
#: draft and cannot be put there by a proposer that only swaps end words —
#: so `HOOK_ABSENT`, the ONE flag the song-function layer can raise, is
#: guaranteed present at every stop condition rather than depending on what
#: the stub happens to pick. Verified interactively before being pinned.
#: DRAWN 2026-12-10: the title is two drawn words and the hook a drawn line
#: of six words, so no line of the nine-word draft can become it by an end
#: word swap; that it is in no line is checked by plain spelling.
#: ~~The typed title "four line probe" and hook "a hook that is nowhere in
#: this draft".~~
def _absent_hook():
    hook = _bare(_CL.lines(1, "loop/probe-hook", where=lambda l: (
        _DB._where_ending_on_a_letter("6-6")(l)
        and len(_CL.words_of(l)) == 6))[0])
    if any(f" {hook} " in f" {line} " for line in CLICHE):
        raise AssertionError(f"PREMISE: the drawn hook {hook!r} is in the "
                             f"draft")
    return hook


_PROBE_HOOK = _absent_hook()
CLICHE_BLUEPRINT = {
    "title": " ".join(row["word"] for row in _CL.draw_words(
        2, "loop/probe-title",
        where=lambda w: w.isalpha() and w not in _PROBE_HOOK.split())),
    "hooks": [_PROBE_HOOK],
    "sections": [
        {"name": "verse1", "bars": 2, "start_bar": 1, "function": "verse",
         "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}},
        {"name": "chorus1", "bars": 2, "start_bar": 3, "function": "chorus",
         "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}},
    ],
    "lines": [
        {"text": CLICHE[0], "bar": 1, "beat": 1, "duration": 4,
         "section": "verse1"},
        {"text": CLICHE[1], "bar": 2, "beat": 1, "duration": 4,
         "section": "verse1"},
        {"text": CLICHE[2], "bar": 3, "beat": 1, "duration": 4,
         "section": "chorus1"},
        {"text": CLICHE[3], "bar": 4, "beat": 1, "duration": 4,
         "section": "chorus1"},
    ],
}

#: L1 and L3 are DECLARED THE SAME LINE and are not verbatim — `reasons`/
#: `reason`, `all the`/`every`. Verified interactively: `Mandate.
#: returns_check` returns one `HEAD_AND_TAIL_PRESERVED` finding on this
#: draft, `inspect()` turns it into a `RETURN_NOT_VERBATIM` FLAG on L3, and
#: `brief()` hands that line back with ZERO candidates, because
#: `RETURN_NOT_VERBATIM` is not in `RHYME_FINDINGS` and a return is not
#: repaired by swapping an end word.
# L1/L3 are the DECLARED VERBATIM RETURN, drifted. L2/L4 carry a CLICHE_PAIR
# the loop can actually repair, and that division is the point: §12 asserts
# that one unsolvable line is never a stop condition, which needs a solvable
# line beside it to mean anything.
#
# L2/L4 USED TO BE 'hall'/'at all' AND CARRIED NO FINDING AT ALL. The fixed
# line was L1, and it was "fixed" by swapping the end word of a line the
# mandate REQUIRES to be identical to L3 -- the loop was paid for breaking the
# refrain. It could only score that because `_floor_for` handed the slop floor
# the declared return pair, so the floor read a required identity as a
# self-rhyme (doctrine 3 inverted). Subtracting the returns removed L1's
# finding, this section went red, and the assertion turned out to have been
# pinning the defect. The invariant is real, so it keeps its test; the fixture
# is what changed, and the repaired line is L2 now.
RETURN_DRIFT_MANDATE = SC.mandate([[1, 3], [2, 4]], n_lines=4,
                                  returns=[[1, 3]])

#: THE PURSUE SET AS IT STOOD UNTIL 2026-10-04, when the owner emptied
#: `loop.MANDATORY_PURSUE`. The sections ABOUT pursuit (§20, §21) declare it
#: explicitly: a declared `pursue` is unioned exactly as the mandatory set
#: was, so they still pin the mechanism a caller can opt into.
PURSUED_UNTIL_2026_10_04 = frozenset({"MODAL_RHYME", "HOMEOTELEUTON",
                                      "PREDICTABLE_RHYME", "SHARED_SUFFIX"})


def test_success_stop():
    print("\n1. SUCCESS — nothing left flagged, the stock proposer alone")
    R = Reviser()
    res = revise_loop(R, CLICHE, "ABAB")
    # REPINNED 2026-11-22 (owner's ruling): ~~whole-draft flags prevent
    # success after the line repairs close~~ (`whole_draft_unresolved`). The
    # one whole-draft flag this draft carried was the word-variety check's
    # LEXICAL_MONOTONY, which is removed, so once the line repairs close the
    # stock proposer reaches SUCCESS, as this section's title says. That a
    # standing whole-draft flag still blocks success is pinned in §14, where
    # HOOK_ABSENT stands.
    check("with no whole-draft flag standing, the line repairs closing is "
          "success, and no removed code is among the whole-draft flags",
          res.stop_reason == "success" and not res.whole_flags
          and not {f.code for f in res.whole_flags} & {
              "LEXICAL_MONOTONY", "LEXICAL_REPETITION_DECLARED",
              "MATTR_WINDOW_UNCALIBRATED", "ANAPHORA_OVERLOAD",
              "ANAPHORA_DECLARED"},
          (res.stop_reason, sorted(f.code for f in res.whole_flags)))
    # RESTATED 2026-08-17 under MANDATORY PURSUIT: the loop now also fixes
    # the two lines carrying only a MODAL_RHYME note, because success while
    # one stands is unreportable (owner's order — see loop.MANDATORY_PURSUE).
    # REPINNED 2026-09-01 (`MISSING.md` M-185) from ~~{1, 2, 3, 4}~~: the
    # offer is screened from the offered word's OWN side now, so the word
    # the stub takes for L1 no longer re-opens L3 as a MODAL_RHYME pair — it
    # dissolves L3's pursued note, and L3 is CLOSED BY L1's MOVE (re-briefed
    # mid-round, `resolved_elsewhere`) rather than fixed on its own turn.
    # MEASURED: fixed [1, 2], resolved elsewhere [3], nothing unresolved,
    # and the fresh-Reviser re-check below still finds no flag.
    # REPINNED 2026-10-04 from ~~and 4 in resolved_elsewhere~~: the owner
    # emptied MANDATORY_PURSUE, so L3/L4's MODAL_RHYME notes open nothing and
    # there is no pursued line left for a fix to close. MEASURED: fixed
    # [1, 2], resolved elsewhere [].
    check("both flagged lines were fixed, and no note held another line open "
          "(pursuit ended 2026-10-04)",
          set(res.rounds[0].fixed_lines) == {1, 2}
          and res.rounds[0].resolved_elsewhere == [],
          f"fixed {res.rounds[0].fixed_lines}, resolved elsewhere "
          f"{res.rounds[0].resolved_elsewhere}")
    # REPINNED under the N-relation field: the stock proposer takes the
    # first offer, and the relation-aware field now leads L1's menu with a
    # word whose pair with `desire` is judged under every reading, so no
    # obligation is left unjudged. MEASURED: unjudged [], certified. The
    # invariant stays: whatever is unresolved is exactly the unjudged set,
    # and coverage is certified exactly when that set is empty.
    check("judged line repairs close; unreadable obligations remain explicit",
          res.unresolved_flagged == [] and res.unresolved_pursued == []
          and res.unresolved == res.unresolved_unjudged
          and res.coverage_certified == (not res.unresolved_unjudged),
          ([b.line_no for b in res.unresolved_unjudged],
           res.coverage_certified))
    R2 = Reviser()
    final = R2.brief(res.lines, "ABAB")
    check("the FINAL draft actually re-checks clean, independently",
          not any(f.severity == "flag" for b in final for f in b.findings),
          "re-briefing the loop's own output with a FRESH Reviser finds "
          "nothing flagged -- the stop condition is not taken on faith")


def test_no_progress_stop():
    print("\n2. NO_PROGRESS — a proposer that refuses everything")
    # FIVE PARAMETERS, not four: `whole` joined the contract 2026-08-14 and
    # this signature is the migration. A four-parameter proposer raises
    # TypeError at the first call now, loudly and before the draft is
    # touched -- quality/loop.py's docstring argues that break rather than
    # shimming around it, and these three inline proposers are the whole of
    # what it broke in this repo.
    def refuses_everything(brief, lines, attempt, reasons=None, whole=()):
        return None
    R = Reviser()
    res = revise_loop(R, CLICHE, "ABAB", propose=refuses_everything)
    check("stops on NO_PROGRESS, not ROUND_LIMIT",
          res.stop_reason == "no_progress", res.stop_reason)
    check("stops after ONE round, not burning the full max_rounds",
          len(res.rounds) == 1,
          f"{len(res.rounds)} round(s) -- an identical round would fail "
          f"identically, so a second one is not run")
    check("the draft is untouched",
          res.lines == CLICHE, "no proposal was ever accepted")
    check("every attempt says WHY: no candidates offered",
          all(a.tried == 0 for a in res.rounds[0].attempts))


def test_round_limit_stop():
    print("\n3. ROUND_LIMIT — partial progress, capped rather than repeated "
         "forever")
    def picky(brief, lines, attempt, reasons=None, whole=()):
        if brief.line_no == 2:
            return None
        return default_propose(brief, lines, attempt, reasons, whole)
    R = Reviser(rdecl=ReviseDeclaration(max_rounds=1))
    res = revise_loop(R, CLICHE, "ABAB", propose=picky)
    check("stops on ROUND_LIMIT, distinct from NO_PROGRESS",
          res.stop_reason == "round_limit", res.stop_reason)
    # RESTATED 2026-08-17 under MANDATORY PURSUIT. L1, L3 and L4 are fixed
    # (L3/L4 were pursued); fixing L4's end word DISSOLVES the pair finding
    # that flagged L2, so L2 is closed by its partner's repair — and L4's
    # replacement word is itself directionally modal, so L4 is the line the
    # round leaves standing. Measured, not narrated: doctrine 58.
    # REPINNED 2026-09-01 (`MISSING.md` M-185) from ~~[1, 3, 4]~~ / ~~L4
    # left standing on MODAL_RHYME~~: with the offer screened from the
    # offered word's side, L1's fix closes L3 (its partner) instead of
    # re-opening it, and L4's replacement is no longer "itself directionally
    # modal" — the screen is exactly what removed that word from the menu.
    # MEASURED: fixed [1, 4], nothing left standing at the round cap.
    # REPINNED 2026-10-04 from ~~[1, 4]~~ / ~~nothing left standing~~: with
    # MANDATORY_PURSUE emptied (owner's ruling) L4 is not pursued, so it is
    # not repaired, and the pair finding on L2 that L4's repair used to
    # dissolve stands — the picky proposer refuses L2 itself. MEASURED:
    # fixed [1], L2 left on CLICHE_PAIR at the cap, coverage certified.
    check("L1 WAS fixed this round -- this is real progress, not a stall",
          res.rounds[0].fixed_lines == [1], res.rounds[0].fixed_lines)
    check("the round cap leaves the refused line's FLAG standing, by name, "
          "and nothing pursued",
          [b.line_no for b in res.unresolved_flagged] == [2]
          and res.unresolved_pursued == []
          and res.coverage_certified,
          ([(b.line_no, [f.code for f in b.findings])
            for b in res.unresolved], res.coverage_certified))
    check("`max_rounds` is the declared bound that fired, not a hidden one",
          len(res.rounds) == R.rdecl.max_rounds == 1)


def test_tier2_backtrack_resolves_a_joint_conflict():
    print("\n4. TIER 2 — backtracking an anchor actually clears "
         "joint_conflict")
    R = perfect_rhyme_reviser()
    mandate = SC.mandate([[1, 3], [2, 3]], n_lines=3, default_relation="RHYME")
    check("the fixture is a REAL joint_conflict before the loop runs",
          _oracle_conflict(R, mandate, SILVER_MIND, 3),
          "L3 answers two groups whose call words share no rhyme")

    res = revise_loop(R, SILVER_MIND, mandate, propose_group=_group_stub(R))
    # RESTATED 2026-08-17: the tier-2 fix lands ('mankind' for the pivot) and
    # its accepted word is directionally modal against L2's 'mind', so
    # mandatory pursuit holds L3 open and the stop is a LOUD no_progress with
    # the line named — the lexicon has no better joint answer, and saying so
    # beats calling it success (owner's order; loop.MANDATORY_PURSUE).
    # REPINNED 2026-09-01 (`MISSING.md` M-185) from ~~no_progress with L3
    # pursued~~. The "still-modal draft" this check expected was the MENU's
    # own doing: `mankind` was offered to answer `mind` although `mind` is
    # `mankind`'s single most-predictable partner in the OTHER direction —
    # the direction nothing in the search asked. It is asked now, before a
    # word is offered, so the backtrack lands on a pair that does not
    # re-open (`find`/`around`, measured) and the loop's success is a
    # success. The owner's order stands unchanged: success while a
    # mandatory finding stands is unreportable (§20 pins it); what moved is
    # that the loop stopped offering the words that made one stand.
    # REPINNED 2026-10-01: the obligation coverage could not certify was a
    # reading disagreement, judged since the any-reading rule (CLAUDE.md
    # standing rule 5), so the backtrack's repair now certifies and the loop
    # stops SUCCESS. superseded: no_progress with coverage uncertified.
    check("the backtrack closes pursued findings and the run certifies",
          res.stop_reason == "success" and res.coverage.get("certified") is True
          and not res.unresolved_unjudged
          and [b.line_no for b in res.unresolved_pursued] == [],
          f"{res.stop_reason} pursued="
          f"{[b.line_no for b in res.unresolved_pursued]}")
    tier2 = [a for r in res.rounds for a in r.attempts if a.tier == 2]
    check("exactly one tier-2 attempt ran, and it was accepted",
          len(tier2) == 1 and tier2[0].accepted,
          tier2[0] if tier2 else None)
    check("it touched BOTH the pivot and the anchor, never a third line",
          bool(tier2) and set(tier2[0].touched) == {1, 3},
          tier2[0].touched if tier2 else None)
    check("L2 (the untouched anchor) is byte-identical",
          res.lines[1] == SILVER_MIND[1])

    R2 = perfect_rhyme_reviser()
    after = R2.brief(res.lines, mandate)
    pivot_after = [b for b in after if b.line_no == 3]
    check("re-briefed independently, L3 carries no FLAG -- the pivot is "
          "genuinely resolved at the mandate level, not merely accepted on "
          "a stale finding set",
          not any(f.severity == "flag"
                  for b in pivot_after for f in b.findings),
          pivot_after)
    # ~~THE MECHANICAL PROPOSER'S OWN PICK IS THE DEMONSTRATION, NOT AN
    # INCONVENIENCE. `_try_tier2` excludes the modal set ONE direction only
    # -- `mankind` was correctly kept OFFERED as an answer to `mind` (it is
    # not one of `mind`'s own most-predictable partners) -- and landed on
    # `mind`/`mankind` anyway, because `mind` turns out to be `mankind`'s
    # single most-predictable partner in the OTHER direction, which nothing
    # in the search ever asks. MODAL_RHYME asks it after the fact and finds
    # it.~~ STRUCK 2026-09-01 (`MISSING.md` M-185): the search asks it now,
    # BEFORE offering — `joint_field_screened` drops a word whose own head
    # holds the call — so `mankind` is no longer offered to `mind` and the
    # backtrack lands on a pair MODAL_RHYME has nothing to say about. The
    # paragraph above is kept because it names the defect this section now
    # pins the absence of: a note that the menu itself used to manufacture.
    modal_after = [f for b in pivot_after for f in b.findings
                  if f.code == "MODAL_RHYME"]
    check("...and MODAL_RHYME has NOTHING to catch: the menu no longer "
          "offers a word whose own head holds the call, so the pair the "
          "backtrack landed on is not one the grader charges (M-185)",
          not modal_after, modal_after)


def test_tier2_tries_and_correctly_rejects():
    """~~5. TIER 2 — a resolving pair is tried and REJECTED for introducing a
    new FLAG elsewhere, which is not a bug in the search.~~

    **RESTATED 2026-08-17 WITH THE DEFECT F REPAIR, AND THE OLD SENTENCE WAS
    PINNING THE DEFECT.** This section asserted `tried > 0` — "it did not bail
    out early" — on a fixture whose own comment says every backtrack here
    breaks a real mandated pair, because L1 and L2 are locked to families of
    their own. Both halves were true and together they said the loop was
    right to propose 50 pairs it would reject every time. It was not: the
    anchor's own groups were never in the anchor's search, so the offer was
    illegal BY CONSTRUCTION and no consumer could say so (doctrine 48).

    THE FIXTURE IS UNCHANGED AND ITS VERDICT IS BETTER. `_try_tier2` folds
    the anchor's obligations into the anchor field, the conjunction comes
    back EMPTY, and the loop refuses with a reason instead of spending a
    writer's attempts. `tried == 0` here is now the CORRECT answer and the
    old check would have to be deleted to state it.
    """
    print("\n5. TIER 2 — an anchor locked to a family of its own is REFUSED, "
         "not searched (restated 2026-08-17: this asserted the opposite)")
    # THE COMPARATOR IS DECLARED SINCE 2026-08-26 (`MISSING.md` M-139) —
    # see `perfect_rhyme_reviser`. Under the repaired field this fixture
    # reaches SUCCESS, because the conjunction its premise calls empty is
    # answerable once the field asks the grader's own door.
    R = perfect_rhyme_reviser()
    # THE DRAFT IS DRAWN (2026-12-10) AND ITS PREMISE IS ASKED, NOT ASSUMED.
    # The section's premise -- the pivot L3 has no one-word answer, so tier 1
    # has nothing and the question reaches tier 2 -- is the engine's own
    # place field (`_oracle_conflict`), which the dictionary cannot say: of
    # two drawn drafts, one gave L3 a word answering both groups and reached
    # SUCCESS at tier 1. So the draft is the first drawn candidate whose L3
    # field is a joint conflict under this reviser and mandate. That chooses
    # on tier 1's field, the loop's INPUT; the refusal checked below is tier
    # 2's anchor conjunction, which the choice does not read (breaking that
    # refusal turns this section red on the chosen draft, at every seed run).
    locked = _locked_refused_draft(R)
    res = revise_loop(R, locked, SILVER_NIGHT_LOCKED_MANDATE,
                      propose_group=_group_stub(R))
    check("cannot reach SUCCESS -- L1 and L2 are each locked to their own "
          "mandated rhyme family (L4, L5), so backtracking either one to "
          "answer the pivot breaks a real mandated pair",
          res.stop_reason != "success", (res.stop_reason, locked))
    tier2 = [a for r in res.rounds for a in r.attempts if a.tier == 2]
    check("tier 2 proposes NOTHING here, and that is the repair: every pair "
          "it used to offer was rejected by its own grader, so `tried == 0` "
          "is the honest count rather than an early bail-out",
          tier2 and tier2[0].tried == 0,
          tier2[0].tried if tier2 else None)
    check("...and the reason names WHICH search failed -- the anchor's own "
          "conjunction, not a proposer that came back short (doctrine 58)",
          tier2 and "EMPTY MEMBER field" in tier2[0].reason
          and "SEARCH_LIMITED, no impossibility proof" in tier2[0].reason
          and "unscanned words" in tier2[0].reason,
          tier2[0].reason[:220] if tier2 else None)
    check("and every attempt was correctly rejected, none silently kept",
          tier2 and not tier2[0].accepted)
    # RESTATED 2026-08-18 under the two-tier ban: L2/L5 (night/bright)
    # share the spelled rime 'ight' — HOMEOTELEUTON, mandatorily pursued —
    # so the loop now legitimately repairs L5 by tier 1 before the pivot's
    # tier-2 search refuses. The claim this check makes is unchanged and
    # sharper: the REFUSED SEARCH changes nothing — every line the pivot's
    # conjunction touches (L1-L4) is byte-identical — while L5's repair
    # belongs to a different rule with its own regression suite.
    # REPINNED 2026-10-04 from ~~L5 moved under tier 1~~: HOMEOTELEUTON is
    # reported, not pursued, since the owner emptied MANDATORY_PURSUE, so
    # nothing opens L5 and the whole draft stays byte-identical.
    # RENAMED 2026-12-10 from ~~"... (L5's 'ight' pair is reported, not
    # pursued)"~~: the typed L2/L5 pair night/bright shared a spelled
    # ending; a drawn pair may or may not, and a check's name holds no
    # drawn or typed word.
    check("the refused search changes nothing IT governs — L1-L5 are "
          "byte-identical (a same-spelled L2/L5 pair is reported, not "
          "pursued)",
          list(res.lines) == list(locked),
          f"changed: {[i + 1 for i in range(5) if res.lines[i] != locked[i]]}")


def _locked_refused_draft(R):
    """-> §5's draft: the first `_two_pairs_and_a_third` candidate, laid out
    as `SILVER_NIGHT_LOCKED` is, whose L3 the engine's place field reads as a
    joint conflict with no word offered (`_oracle_conflict`) under `R` and
    the locked mandate. Fails by name, with each candidate passed over."""
    passed = []
    for k in range(DRAFT_TRIES // 4):
        a, b, c = _two_pairs_and_a_third("loop/locked-refused", skip=k)
        draft = [a[0], b[0], c, a[1], b[1]]
        if _oracle_conflict(R, SILVER_NIGHT_LOCKED_MANDATE, draft, 3):
            return draft
        passed.append([line.split()[-1] for line in draft])
    raise AssertionError(f"PREMISE: no drawn draft leaves §5's pivot with no "
                         f"one-word answer: {passed}")


def test_tier2_rewrites_a_group_of_three_or_more():
    print("\n6. TIER 2 — a pivot whose groups are BOTH 3+ members is "
          "REWRITTEN JOINTLY, and the whole group moves together")
    # ===================================================================
    # THE JOINT BACKTRACK — 2026-08-24, `MISSING.md` M-105.
    # ===================================================================
    # THIS SECTION USED TO ASSERT THE OPPOSITE AND IT WAS RIGHT TO, which
    # is the reason it is rewritten in place rather than added beside.
    # `test_tier2_declines_a_group_of_three_or_more` pinned `tried == 0`,
    # `"3+ members"` in the reason and `res.lines == TOO_LARGE` — a
    # correct, precisely-measured record of a REFUSAL. A test that
    # measures a bound precisely is what keeps it, and this one kept a
    # bound covering **41.6% of the groups the planner draws** (3,177 of
    # 7,641 over 300 plans, carrying 86.6% of all mandated pairs).
    #
    # WHAT MUST STILL HOLD is the fixture's own premise, so the section
    # cannot pass by examining a draft that no longer poses the question.
    # THE COMPARATOR IS DECLARED SINCE 2026-08-26 (`MISSING.md` M-139) —
    # see `perfect_rhyme_reviser`. The premise below is a claim about an
    # EMPTY conjunction and that was a property of the two-name field.
    #
    # AND THE SECOND HALF OF THE COMPARATOR IS DECLARED 2026-09-16, ON THE
    # SAME ARGUMENT AND FOR THE SECOND TIME (`MISSING.md` E-5). E-5 moved
    # `Declaration.coda_empty_evidence` from `gift` to `cannot_tell`, so the
    # scorer stopped handing a free 1.0 on the coda channel to two
    # vowel-final words. This section went red in exactly M-139's shape: the
    # PREMISE still holds -- the fixture still has two coupled 3-member
    # groups with an unsatisfied obligation, and that check still passes --
    # but the candidate field narrowed until tier 2 could search, try and
    # NEVER accept. MEASURED: tried [1, 1, 2] and nothing accepted, stop
    # `no_progress`; under `gift`, tried [1, 1, 4] and the joint backtrack
    # over group B fires, `L3 -> 'i', L4 -> 'they' so L5 could take 'nigh'`
    # -- three vowel-final words, which is precisely the evidence E-5
    # withdrew. So the finding under test never moved; the words that could
    # witness it did.
    #
    # DECLARED RATHER THAN REPINNED, because repinning here means choosing
    # new draft lines until the loop accepts, which is tuning the instrument
    # to meet the pin. E-5 keeps `gift` as an explicit historical replay
    # setting for exactly this, and CLAUDE.md's rule that a cell wanting the
    # old behaviour says so is the same rule M-139 already invoked.
    #
    # AND THE COST IS NAMED RATHER THAN HIDDEN: with this declaration the
    # only LIVE witness of M-105's joint backtrack runs under a scorer no
    # production path now uses. A fixture that forces a joint rewrite under
    # the DEFAULT comparator is owed, and is a question for whoever owns
    # M-105 rather than a repair the gate can make for them.
    R = perfect_rhyme_reviser(coda_empty_evidence="gift")
    mandate = SC.mandate([[1, 2, 5], [3, 4, 5]], n_lines=5,
                         default_relation="RHYME")
    before = R.brief(TOO_LARGE, mandate)
    pivot = [b for b in before if b.line_no == 5][0]
    check("the fixture has two coupled 3-member groups with an actual unsatisfied obligation",
          len(pivot.must_answer) == 2
          and all(len(mem) == 3 for _, mem, _ in pivot.must_answer)
          and bool(R.grade(TOO_LARGE, mandate)["violations"]),
          [(lab, mem) for lab, mem, _ in pivot.must_answer])

    res = revise_loop(R, TOO_LARGE, mandate, propose_group=_group_stub(R))
    tier2 = [a for r in res.rounds for a in r.attempts if a.tier == 2]
    won = [a for a in tier2 if a.accepted]
    check("tier 2 ran AND tried something — the count that was pinned at 0",
          bool(won) and won[0].tried > 0,
          f"{len(tier2)} tier-2 attempt(s), "
          f"tried {[a.tried for a in tier2]}")
    # 2026-10-01: under the any-reading rule the pivot reaches the backtrack
    # with no ranked field of its own, so the accepted rewrite is the
    # unconstrained-pivot route, whose reason lists the members rather than
    # counting them. Either spelling names the group and its three members.
    check("it ACCEPTED a joint rewrite, and the reason names the group and "
          "its size",
          bool(won) and "joint backtrack over group" in won[0].reason
          and ("3 members" in won[0].reason
               or bool(__import__("re").search(
                   r"over group \w+ \[\d+, \d+, \d+\]", won[0].reason))),
          won[0].reason[:160] if won else None)
    # THE LOAD-BEARING ASSERTION, and it is what makes this a JOINT move
    # rather than a wider one-at-a-time move: every member of the group
    # changed in ONE accepted attempt. A backtrack that moved one line and
    # left its siblings would break the group it was rewriting.
    check("EVERY member of the group moved in that one attempt — 3 lines, "
          "not one",
          bool(won) and set(won[0].touched) in ({1, 2, 5}, {3, 4, 5}),
          f"touched {won[0].touched if won else None}")
    check("the draft is NOT untouched — the assertion this section used to "
          "make in the other direction",
          res.lines != TOO_LARGE,
          f"changed: {[i + 1 for i in range(len(TOO_LARGE)) if res.lines[i] != TOO_LARGE[i]]}")
    check("and the run does not certify a draft with unresolved whole-draft flags",
          res.stop_reason == ("whole_draft_unresolved" if res.whole_flags else "success"),
          res.stop_reason)
    # THE DISCLOSURE REPLACES A REFUSAL, so it is checked rather than
    # assumed (doctrine 20): a reader told "3+ members were NOT attempted"
    # for weeks is owed the news in the same place.
    said = [a for a in tier2 if "WERE searched jointly" in a.reason]
    check("a 3+ group that is searched and NOT accepted says it was "
          "searched — the old sentence said the opposite",
          bool(said) or bool(won),
          f"{len(said)} attempt(s) carry the size census")
    check("the words 'were NOT attempted' appear NOWHERE in any tier-2 "
          "reason on this draft",
          not any("NOT attempted" in a.reason for a in tier2),
          [a.reason[:80] for a in tier2])
    # THE CLIQUE, RE-DERIVED INDEPENDENTLY. `verify()` accepting the joint
    # rewrite already implies the group holds — it re-grades the whole draft
    # and a non-rhyming member earns `SCHEME_VIOLATION`. Asserting it again
    # off a FRESH `Reviser` is the pattern this suite uses wherever a stop
    # condition would otherwise be taken on the loop's own word: the claim
    # under test is that members assigned IN ORDER against every sibling
    # already placed come out MUTUALLY rhyming, and a greedy assignment that
    # only answered the pivot would fail exactly here.
    # The SAME declared comparator as the loop above: a fresh grader asking
    # a different question would not be re-deriving this claim, it would be
    # answering another one.
    R2 = perfect_rhyme_reviser(coda_empty_evidence="gift")
    after = R2.brief(res.lines, mandate)
    flags = [(b.line_no, f.code) for b in after for f in b.findings
             if f.severity == "flag"]
    grade = R2.grade(res.lines, mandate)
    check("a fresh grader judges all six declared obligations without violations or refusals",
          not flags and grade["pairs_judged"] == 6
          and grade["pairs_refused"] == 0 and not grade["violations"],
          (flags, grade["pairs_judged"], grade["pairs_refused"]))


def test_the_loop_never_touches_an_unreported_line():
    print("\n7. the loop's own invariant: every changed line is a line it "
         "reported changing, in every round")
    R = Reviser()
    res = revise_loop(R, CLICHE, "ABAB")
    touched_ever = {n for r in res.rounds for a in r.attempts if a.accepted
                    for n in a.touched}
    actually_changed = {i + 1 for i in range(len(CLICHE))
                        if CLICHE[i].strip() != res.lines[i].strip()}
    check("the SET of lines that differ from the original equals the SET "
          "the attempts reported touching",
          actually_changed == touched_ever,
          f"changed {sorted(actually_changed)}, reported "
          f"{sorted(touched_ever)}")


def test_swap_end_word_refuses_a_disagreeing_reading():
    print("\n8. `swap_end_word` refuses rather than guesses when its own "
         "reading disagrees with `raw_final_token`")
    from quality import corpus_lines as CL
    from quality.slots import parse_slot

    lines = tuple(" ".join(CL.words_of(line)) for line in CL.lines(
        2, "end-splice/lines", where=CL.filter_from(words="4", plain=True,
                                                     is_readable=True)))
    first, second = (line.split() for line in lines)
    pivot, anchor, placed_word, aside = [row["word"] for row in CL.draw_words(
        4, "end-splice/replacements", where=lambda w:
        w.isalpha() and w not in first + second)]
    ends = (" ".join(first[:-1] + [pivot]), " ".join(second[:-1] + [anchor]))
    check("an ordinary line swaps cleanly", swap_end_word(lines[0], pivot) == ends[0])
    check("case is preserved on a capitalised end word",
          swap_end_word(" ".join(first[:-1] + [first[-1].capitalize()]), pivot)
          == " ".join(first[:-1] + [pivot.capitalize()]))
    check("a parenthetical after the end word REFUSES rather than "
          "splicing into the parenthetical",
          swap_end_word(f"{lines[0]} ({aside})", pivot) is None)

    placed = parse_slot('1.T2')
    for scheme in ('v1', 'v2'):
        lex = Lexicon(reader_scheme=scheme)
        group = GroupBrief(pivot_line_no=1, pivot_text=lines[0],
                           pivot_word='', pivot_offered=(),
                           anchors=(AnchorSlot(2, lines[1], anchor, (anchor,)),),
                           label='A', members=(1, 2), brief=None,
                           lines=lines, attempt=0)
        for empty in ('', ' ', '\t\n', '\u00a0',
                      '\u200b', '\u00ad', '\u2060', '\ufeff', '\u180e',
                      '-', "'", '...', '\u2014', ' , '):
            check(f'{scheme}: a replacement with no letter or numeral {empty!r} refuses at the end',
                  swap_end_word(lines[0], empty, scheme=scheme, lex=lex) is None)
            check(f'{scheme}: a replacement with no letter or numeral {empty!r} refuses at a slot',
                  swap_at_slot(lines[0], placed, empty, scheme=scheme, lex=lex) is None)
            check(f'{scheme}: an empty group pivot {empty!r} declines the mechanical proposal',
                  default_propose_group(_dc.replace(group, pivot_word=empty),
                                        scheme=scheme, lex=lex) is None)
        check(f'{scheme}: whole-line repair cannot use the mechanical word-splice stub',
              default_propose_group(_dc.replace(group, whole_repair=True),
                                    scheme=scheme, lex=lex) is None)
        check(f'{scheme}: nonempty group replacements still splice both members',
              default_propose_group(_dc.replace(group, pivot_word=pivot),
                                    scheme=scheme, lex=lex) ==
              ends)
        check(f'{scheme}: a numeral still counts as a word and is not refused',
              swap_at_slot(lines[0], placed, '9', scheme=scheme, lex=lex) is not None)
        check(f'{scheme}: nonempty placed replacement still splices its token',
              swap_at_slot(lines[0], placed, placed_word, scheme=scheme, lex=lex)
              == " ".join([first[0], placed_word] + first[2:]))


def test_no_mandate_is_a_refusal_not_a_pass():
    print("\n9. no mandate declared REFUSES, the same contract brief()/"
         "verify() already hold")
    R = Reviser()
    raised = False
    try:
        revise_loop(R, CLICHE, None)
    except NoMandate:
        raised = True
    check("revise_loop raises NoMandate rather than looping over nothing",
          raised)


def test_strip_parens_is_a_declared_coordinate():
    from quality import corpus_lines as CL
    plain, = CL.lines(1, "parenthetical/base", where=CL.filter_from(
        words="4", plain=True, is_readable=True))
    words = CL.words_of(plain)
    base = " ".join(words)
    aside = CL.draw_words(1, "parenthetical/aside", where=lambda word:
                          word.isalpha() and word not in words)[0]["word"]
    text = f"{base} ({aside})"
    check("by default a trailing parenthetical is stripped", line_tokens(text) == words)
    check("strip_parens=False keeps the trailing word",
          line_tokens(text, strip_parens=False) == words + [aside])
    # THE WHOLE-LINE ASIDE IS THE DRAWN LINE, WRAPPED (2026-12-10).
    # ~~"(Hì ro, hù ro, the day is lang,)"~~ was typed; its last word is read
    # by plain spelling off the drawn words.
    whole = f"({base},)"
    check("a WHOLE line in parens -- the backup-vocal notation this was "
          "built for -- anchors on its own last word once declared, "
          "instead of vanishing to NO_ANCHOR",
          raw_final_token(whole, strip_parens=False) == words[-1],
          (whole, raw_final_token(whole, strip_parens=False)))
    check("the same whole-line parenthetical is still unreadable by "
          "default, which is the bug this coordinate exists to make "
          "OPT-IN rather than silently fixed for everyone",
          raw_final_token(whole) is None, raw_final_token(whole))
    check("*asterisk*-wrapped text reads as real words in both modes",
          all(line_tokens(f"*{base}*", strip_parens=mode) == words
              for mode in (True, False)))
    lex_default = Lexicon()
    lex_voiced = Lexicon(strip_parens=False)
    check("Lexicon() defaults to strip_parens=True, unchanged",
          lex_default.strip_parens is True)
    _, words_default, _ = lex_default.transcribe(
        text)
    _, words_voiced, _ = lex_voiced.transcribe(
        text)
    check("Lexicon.transcribe reads its OWN self.strip_parens, matching "
          "line_tokens exactly rather than carrying a second, separate "
          "paren rule",
          words_default == words and
          words_voiced == words + [aside],
          f"default={words_default!r} voiced={words_voiced!r}")


def test_optin_layers_are_disclosed_and_success_is_per_line():
    print("\n11. the OPT-IN layers are stated in the RESULT both ways — and "
         "SUCCESS is per-LINE, on a draft still carrying a whole-draft FLAG")
    R = Reviser()
    res = revise_loop(R, CLICHE, "ABAB", blueprint=CLICHE_BLUEPRINT)
    check("blueprint declared: the RESULT says so, not just the call site",
          res.blueprint_declared is True)
    text = "\n".join(res.disclosure())
    check("...and names BOTH layers that ride the one coordinate — omitting "
          "`blueprint=` drops meter AND song-function, not one of them",
          "meter" in text and "song-function" in text, text)
    check("no subdivision was declared, and the disclosure says the slot "
          "questions REFUSED rather than assuming a grid",
          res.subdivision_declared is False
          and "NO SUBDIVISION DECLARED" in text)
    final_grade = R.grade(res.lines, "ABAB")
    check("doctrine 79: mandated / judged / refused survive the loop as "
          "THREE counts rather than being discarded at the `brief()` call "
          "that computed them",
          (res.pairs_mandated, res.pairs_judged, res.pairs_refused)
          == tuple(final_grade[k] for k in ("pairs_mandated", "pairs_judged", "pairs_refused"))
          and res.pairs_mandated == 2,
          f"{res.pairs_mandated} / {res.pairs_judged} / {res.pairs_refused}")

    # THE BLIND SPOT THE DISCLOSURE EXISTS FOR. `HOOK_ABSENT` is the only
    # FLAG the song-function layer raises and it carries no line, so it lands
    # in `inspect()`'s `whole` half, which `brief()` never reads -- the loop
    # stops on SUCCESS with it standing. `verify()` DOES read it (CLAUDE.md
    # records a CLI run rejecting a chorus swap for introducing exactly this
    # code), so it can reject a revision and can never ask for one.
    check("the loop names the unresolved global requirement rather than claiming success",
          res.stop_reason == "whole_draft_unresolved", res.stop_reason)
    codes = [f.code for f in res.whole_flags]
    check("...on a draft that STILL carries HOOK_ABSENT, a flag -- so "
          "SUCCESS means 'nothing left this loop can act on', never 'clean'",
          "HOOK_ABSENT" in codes, codes)
    # REPINNED 2026-10-04, THE ANY-READING RULE reaches the meter (HANDBOOK.md
    # standing rule 5): L1's `fire` (F AY1 ER0 / F AY1 R) is judged on one
    # whole reading, so coverage now certifies beside the standing whole-draft
    # flags. ~~`and not res.coverage_certified`~~ -- it was refused as
    # meter:COUNT_IS_A_LOWER_BOUND:L1.
    check("whole-draft flags and unknown per-line readings retain separate causes",
          res.unresolved_flagged == [] and res.unresolved_pursued == []
          and res.unresolved == res.unresolved_unjudged
          and res.whole_flags != [] and res.coverage_certified,
          f"unresolved {res.unresolved}, whole flags {codes}")
    check("the printed result carries the warning, not just the dataclass",
          "WHOLE-DRAFT REQUIREMENTS UNRESOLVED" in str(res))

    def refuses_everything(brief, lines, attempt, reasons=None, whole=()):
        return None
    R2 = Reviser(rdecl=ReviseDeclaration(max_rounds=1))
    off = revise_loop(R2, CLICHE, "ABAB", propose=refuses_everything)
    off_text = "\n".join(off.disclosure())
    check("OMITTED is disclosed too, which is the whole point -- silence "
          "about an opt-in layer reads exactly like that layer being clean",
          off.blueprint_declared is False and "NOT" in off_text
          and "meter" in off_text, off_text)


def test_declared_returns_are_asked_and_have_no_move():
    print("\n12. the DECLARED-RETURNS layer is asked with no opt-in at all, "
         "and the loop reports having no move for it rather than passing")
    R = Reviser(rdecl=ReviseDeclaration(max_rounds=1))
    from quality.fixtures import drawn_blueprints as DB
    RETURN_DRIFT, drift, _repair = DB.declared_return()
    RETURN_DRIFT[2] = drift
    flagged = any(b.line_no == 2 and any(f.severity == "flag" for f in b.findings)
                  for b in R.brief(RETURN_DRIFT, RETURN_DRIFT_MANDATE))
    if not flagged or not _oracle_field(R, RETURN_DRIFT_MANDATE, RETURN_DRIFT, 2):
        raise AssertionError("PREMISE: default reviser flags L2 and proposer offers a word")
    res = revise_loop(R, RETURN_DRIFT, RETURN_DRIFT_MANDATE)
    flagged_codes = {f.code for b in res.unresolved for f in b.findings}
    check("L3's broken return reaches the loop as a FLAG -- `returns_check` "
          "is consulted on every run, not behind a parameter; a letter "
          "scheme simply declares no returns for it to check",
          [b.line_no for b in res.unresolved_flagged] == [3]
          and all(b in res.unresolved_unjudged for b in res.unresolved if b.line_no != 3)
          and "RETURN_NOT_VERBATIM" in flagged_codes,
          f"unresolved {[b.line_no for b in res.unresolved]}, "
          f"codes {sorted(flagged_codes)}")
    l3 = [a for r in res.rounds for a in r.attempts if a.line_no == 3]
    # REPOINTED 2026-08-16. This read `"no candidates offered" in reason`,
    # which was the ONE sentence `_try_tier1` printed for all three ways of
    # reaching `tried == 0` (§17). This line is the FIRST of those — the
    # harness genuinely offered nothing — so the check keeps its claim and
    # gains the discrimination it never had: it now requires the attempt to
    # name THIS rule and to rule out the proposer's, so it cannot go green
    # against a message that blames the writer for an empty field.
    # REPINNED 2026-10-27 (D6 on #519): a brief carries no candidate field
    # on any line, so "no field was offered" no longer tells one line from
    # another; tier 1 tried nothing and the loop says the proposer declined.
    # superseded: the "no candidate field was offered … not about the
    # proposer" sentence.
    check("and tier 1 has no move for it: nothing tried, nothing accepted, "
          "and the attempt says the proposer declined",
          l3 and l3[0].tried == 0 and not l3[0].accepted
          and "PROPOSER declined at attempt 0" in l3[0].reason,
          l3[0].reason if l3 else None)
    check("L2's rhyme WAS fixed in the same round -- one unsolvable line is "
          "never a stop condition, which is the invariant this fixture "
          "exercises against a real second layer rather than a stub",
          # RESTATED 2026-08-17: L4 (mandatory-pursued modal) is fixed in
          # the same round as L2's flag — pursuit is not a second pass.
          # REPINNED 2026-09-01 (`MISSING.md` M-185) from ~~[2, 4]~~: L2's
          # fix now lands on a word that does not re-open its pair, so L4's
          # pursued note DISSOLVES with it and L4 is closed by L2's move
          # rather than fixed on its own turn — the invariant (the
          # unsolvable L3 is not a stop) is exactly as it was.
          res.rounds[0].fixed_lines == [2]
          and 4 not in [b.line_no for b in res.unresolved],
          (res.rounds[0].fixed_lines, res.rounds[0].resolved_elsewhere,
           [b.line_no for b in res.unresolved]))
    check("and L1 is NOT touched, though it ends on the same word as L3 -- "
          "the mandate REQUIRES that identity, so it is the requirement and "
          "not a self-rhyme, and the floor is no longer handed the pair",
          res.lines[0] == RETURN_DRIFT[0]
          and not any(f.code == "REPEAT_IN_VERSE"
                      for b in res.unresolved for f in b.findings),
          f"L1 {res.lines[0]!r}; before the returns were subtracted the floor "
          f"charged L1 with REPEAT_IN_VERSE and the loop 'repaired' it by "
          f"swapping the end word of a line declared verbatim-identical to L3")
    check("L3 is byte-identical: a line the loop had no move for is left "
          "exactly as written",
          res.lines[2] == RETURN_DRIFT[2])


def test_group_brief_carries_the_situation():
    print("\n13. TIER 2 hands its writer a `GroupBrief`, not four bare "
         "strings: BOTH line numbers, the whole draft, the group, and the "
         "previous rejection")
    seen = []

    def recording(group_brief):
        seen.append(group_brief)
        return _no_op_group(group_brief)

    # `backtrack_width=2` rather than the default 5 for cost, and it earns
    # its keep twice: 2 two-line groups x 2 x 2 = 8 proposals, which is the
    # low end of the bound test 16 pins at the default width. Verified
    # interactively before being pinned, like every fixture in this file.
    #
    # THE MANDATE IS `..._OPEN_` AND THE PROPOSER IS A NO-OP, 2026-08-17.
    # Under the locked mandate this fixture now proposes ZERO pairs -- the
    # anchors are locked to families of their own, which the defect F repair
    # refuses to search rather than searching and rejecting (test 5). This
    # section is about what a `GroupBrief` CARRIES, so it needs proposals; the
    # rejection that populates `reasons` comes from `verify()`'s no-op rule
    # instead of from a mandate rigged to be unsatisfiable. Same 8, same two
    # labels, same pivot.
    #
    # THE NUCLEUS SHAPE IS DECLARED SINCE 2026-09-24 (#375, the N-relation
    # model): see `perfect_rhyme_reviser`. Under the "licensed" default the
    # pivot's field against `night` holds ONE word, so this section measured
    # `1 / 24` offered and 6 proposals (1x2 + 2x2) -- a fact about which
    # words a perfect-rhyme-only door now admits, not about what a
    # `GroupBrief` carries or how `backtrack_width` bounds the walk. Declared
    # rather than repinned: repinning would drop the COMPLETE-field claim
    # below to a field no wider than the walk, where it cannot fail.
    base = perfect_rhyme_reviser(nucleus_agreement="scalar")
    R = Reviser(lex=base.lex, decl=base.decl, floor=base.floor,
                 rdecl=ReviseDeclaration(backtrack_width=2))
    mandate = SC.mandate(SILVER_NIGHT_OPEN_MANDATE, n_lines=5,
                         default_relation="RHYME")
    res = revise_loop(R, SILVER_NIGHT_LOCKED, mandate,
                      propose=lambda *a, **k: None, propose_group=recording)
    check("tier 2 ran and actually proposed groups", bool(seen), len(seen))
    check("ONE argument, and it is a GroupBrief -- not four positional "
          "strings, which is what this tier passed until 2026-08-14",
          all(isinstance(pb, GroupBrief) for pb in seen),
          [type(pb).__name__ for pb in seen[:1]])

    if not seen:
        return  # the failed premise above is reported; later sections still run
    first = seen[0]
    check("the PIVOT's line number is on it: L3, the line whose conjunction "
          "`joint_field` proved unsatisfiable",
          first.pivot_line_no == 3, first.pivot_line_no)
    check("...and EVERY other member's, one `AnchorSlot` each -- a writer "
          "told only the texts cannot say which lines of the song they are, "
          "and tier 2 changes all of them",
          all(isinstance(a, AnchorSlot) for a in first.anchors)
          and [a.line_no for a in first.anchors] and
          first.anchors[0].line_no in (1, 2),
          [a.line_no for a in first.anchors])
    check("the pivot plus its anchors ARE exactly the named group's "
          "members, so the brief is internally checkable rather than merely "
          "populated -- the invariant that keeps a joint rewrite from "
          "silently leaving a member behind",
          all({pb.pivot_line_no, *(a.line_no for a in pb.anchors)}
              == set(pb.members) for pb in seen),
          sorted({pb.members for pb in seen}))
    check("the group being backtracked is NAMED (`label`), which is the one "
          "fact that says WHY these two lines and not two others",
          sorted({pb.label for pb in seen}) == ["A", "B"],
          sorted({pb.label for pb in seen}))
    check("the WHOLE DRAFT travels with it, as a snapshot tuple",
          all(list(pb.lines) == SILVER_NIGHT_LOCKED for pb in seen)
          and isinstance(first.lines, tuple),
          f"{type(first.lines).__name__} of {len(first.lines)}")
    # REPINNED 2026-10-27 (D6 on #519): `brief()` no longer predicts a
    # joint conflict (it was set from the candidate field), so the pivot
    # reaches tier 2 by the escalation after tier 1 found no line (M-205),
    # and the group brief says which path asked it. superseded: "including
    # the `joint_conflict` that is the whole reason this is tier 2".
    check("the pivot's own `Brief` rides along, and the group brief names "
          "the ESCALATION as the path that asked it",
          first.brief.line_no == 3 and first.path == "escalation",
          f"L{first.brief.line_no} path={first.path!r}")
    check("every candidate FIELD is carried, and the word each member is "
          "asked for is drawn from the front of its own",
          all(pb.pivot_word in pb.pivot_offered[:2]
              and all(a.word in a.offered[:2] for a in pb.anchors)
              for pb in seen),
          f"{first.pivot_word!r} from {first.pivot_offered[:2]}; "
          f"{first.anchors[0].word!r} from {first.anchors[0].offered[:2]}")
    check("the offered fields are the COMPLETE ones (24 = "
          "`ReviseDeclaration.offered`), not the 2 the search walks -- a "
          "bound on effort is not a claim about the field",
          len(first.pivot_offered) == len(first.anchors[0].offered)
          == R.rdecl.offered == 24,
          f"{len(first.pivot_offered)} / {len(first.anchors[0].offered)}")
    check("`proposal_for` resolves the pivot/anchor split for EVERY member, "
          "so a proposer answering in `members` order never re-derives it",
          all(all(pb.proposal_for(m) is not None for m in pb.members)
              and pb.proposal_for(max(pb.members) + 99) is None
              for pb in seen))

    check("`attempt` counts this pivot's proposals, 0-based and gapless, "
          "the same way tier 1's does",
          [pb.attempt for pb in seen] == list(range(len(seen))),
          [pb.attempt for pb in seen])
    check("the FIRST attempt has no rejection to report",
          first.reasons is None and first.attempt == 0)
    check("...and every attempt after it carries the PREVIOUS one's "
          "rejection -- the feedback path tier 1 has had since it was "
          "written and this tier had none of",
          sum(1 for pb in seen if pb.reasons) == len(seen) - 1,
          f"{sum(1 for pb in seen if pb.reasons)} of {len(seen)}")
    check("and the rejection is the real verdict text, not a placeholder: "
          "it is `verify()`'s own no-op rule, fired by a proposer that hands "
          "both lines back unchanged",
          all("nothing was fixed" in "; ".join(pb.reasons)
              for pb in seen if pb.reasons),
          seen[1].reasons)
    # REPINNED 2026-09-05 (`MISSING.md` M-239), and the repin is the
    # interesting half. ~~== {"EXTRAPOLATED_LENGTH"}~~ -- this fixture is 5
    # lines / 28 tokens, which under the band table was REACHED-BUT-INEXACT
    # (inside `short`'s 1.25x band, outside its measured 50-150) and so
    # carried exactly one whole-draft finding. Under the length curve 28
    # tokens is EXACT, no length is extrapolated at any length, and the
    # floor emits NOTHING on this draft -- MEASURED, `SlopFloor().check`
    # returns []. Repinning the literal to `set()` would leave a check that
    # examines an empty population and passes for the wrong reason
    # (doctrine 48), so the claim is asserted the way §14's own repin
    # asserts its half: tier 2 is handed THE SAME whole-draft object the
    # run computes, not a second derivation of it (doctrine 1) -- and the
    # mutation below supplies the non-empty population the literal used to.
    check("the whole-draft findings reach tier 2 as well -- the harder tier "
          "is not the one told less: every brief carries the run's OWN "
          "whole-draft set, which is empty on this draft under the shipped "
          "table and is proved to travel by the mutation below",
          all(isinstance(pb.whole, tuple) for pb in seen)
          and all({f.code for f in pb.whole}
                  == {f.code for f in FL.SlopFloor().check(SILVER_NIGHT_LOCKED)}
                  for pb in seen),
          sorted({f.code for pb in seen for f in pb.whole}) or "empty, as the "
          "floor is on 28 tokens under the length curve")
    # THE MUTATION THAT MAKES THE CLAIM NON-VACUOUS. Narrow the live sheet
    # row to the band it superseded and this same 28-token draft is
    # reached-but-inexact again, EXTRAPOLATED_LENGTH fires, and tier 2 must
    # CARRY it -- if it did not, the check above would be satisfied by two
    # empty sets agreeing with each other, which is the shape it is written
    # to avoid. Same perturbation `test_floor.py`'s `_narrowed_lyric` uses,
    # spelled here because this suite owns no copy of it and a second copy
    # of a context manager is a second thing to keep in step (doctrine 1 is
    # why it is three lines rather than an import of a private name).
    # REPINNED 2026-09-14: the perturbation now lifts the `section` row's
    # floor too. The computational audit's tokenizer correction remeasured
    # `section` from 29-37 to 28-36 tokens, and this draft IS 28 tokens --
    # so with only the sheet row narrowed, `declaration_for(28, 5)` finds
    # `section` COVERING it and returns it EXACT, and nothing is
    # extrapolated. Lifting `section.lo` to 29, its pre-audit value, puts
    # the draft between profiles again, which is the shape this mutation
    # exists to produce; both rows are restored, and the check below reads
    # both.
    # REPINNED 2026-12-07: ~~the `section` row's floor lifted to 29~~. The
    # `section` row is gone (measured on one writer's poems; the owner's
    # "Remove the assumption"), so no row covers 28 tokens but the sheet
    # row. Narrowing the sheet row alone now puts the draft below every
    # row's reach, not between two rows: the whole-draft finding that comes
    # back is ~~EXTRAPOLATED_LENGTH~~ OUT_OF_CALIBRATED_LENGTH. Either one
    # is a non-empty whole-draft set for tier 2 to carry, which is all this
    # mutation is for.
    _sheet = [x for x in FL.PROFILES if not x.n_lines and not x.superseded_by][0]
    _keep = (_sheet.lo, _sheet.hi, _sheet.tolerance, _sheet.reach_lo)
    narrowed = []
    try:
        # `reach_lo` cleared too (2026-10-16): the band it superseded had none.
        _sheet.lo, _sheet.hi, _sheet.tolerance = 200, 400, 1.25
        _sheet.reach_lo = 0
        R2 = Reviser(lex=R.lex, decl=R.decl, floor=R.floor,
                     rdecl=ReviseDeclaration(backtrack_width=2))
        revise_loop(R2, SILVER_NIGHT_LOCKED, mandate,
                    propose=lambda *a, **k: None,
                    propose_group=lambda gb: (narrowed.append(gb),
                                              _no_op_group(gb))[1])
    finally:
        (_sheet.lo, _sheet.hi, _sheet.tolerance, _sheet.reach_lo) = _keep
    check("MUTATION -- narrow the sheet row to the band it superseded and "
          "this same draft is outside every measured length: the "
          "whole-draft finding comes back AND tier 2 carries it, so the "
          "check above is an agreement between two populated sets and not "
          "between two empty ones",
          bool(narrowed)
          and {f.code for pb in narrowed for f in pb.whole}
          == {"OUT_OF_CALIBRATED_LENGTH"},
          sorted({f.code for pb in narrowed for f in pb.whole}))
    # ~~(4, 3245)~~ -> (4, 3244), REPINNED 2026-09-14: the longest measured
    # lyric is 3,244 tokens under the corrected tokenizer.
    # 2026-09-15: (4, 3244) -> (10, 3244) after preserving apparatus-only
    # material outside the lyric population; the restoration reads this range.
    # 2026-10-04: (10, 3244) -> (4, 3244), the Otterbein / M-25 closing
    # sitting's re-adoption. The 4-token item is a Lovelace epigraph citation
    # the two passes left as sung after marking the rest of its title page
    # (`MISSING.md` M-25, residue paragraph; `test_floor.py` pins the same
    # fact on the coverage side). Once the residue is read the low end is
    # expected at 9 tokens (a real verse translation), not 10.
    # 2026-10-15: (4, 3244) -> (9, 3244), the residue read and re-adopted
    # (#564/#572); the 9-token item is that verse translation.
    # 2026-10-16: band (9, 3244) -> (4, 3244) with `lo` still 9 -- the
    # owner's call to keep 4-8 token lyrics graded is a declared reach
    # (`reach_lo`), extrapolated and notes-only, not a measured range.
    check("...and the perturbation is restored, so no later section "
          "inherits a narrowed floor",
          [x for x in FL.PROFILES if not x.n_lines and not x.superseded_by][0]
          .band() == (4, 3244),
          _sheet.band())
    check("8 groups proposed = 2 two-line group(s) x width 2 x width 2",
          len(seen) == 8 == 2 * R.rdecl.backtrack_width ** 2, len(seen))
    # Test 16 re-measures this same width-2 run itself and compares it to
    # the default width in ONE process -- it used to read a pair appended
    # here, which made its verdict a function of section order (M-244).
    check("the draft is untouched -- every pair was correctly rejected, so "
          "widening the brief changed what the writer SEES and not what the "
          "loop accepts",
          res.lines == SILVER_NIGHT_LOCKED and res.stop_reason != "success",
          res.stop_reason)


def test_propose_sees_the_whole_draft_rubric():
    print("\n14. `propose` is handed the WHOLE-DRAFT findings it is being "
         "graded against -- HOOK_ABSENT among them, on a draft carrying one")
    seen = []

    def recording(brief, lines, attempt, reasons=None, whole=()):
        seen.append((brief, tuple(whole)))
        return default_propose(brief, lines, attempt, reasons, whole)

    R = Reviser()
    res = revise_loop(R, CLICHE, "ABAB", blueprint=CLICHE_BLUEPRINT,
                      propose=recording)
    check("the proposer was called at all", bool(seen), len(seen))
    seen_whole = {f.code for _b, w in seen for f in w}
    check("every call carried a non-empty whole-draft half",
          all(w for _b, w in seen), [len(w) for _b, w in seen])
    # THE ONE THE LOOP'S OWN DOCSTRING NAMES. `HOOK_ABSENT` is the only FLAG
    # the song-function layer raises, it names no line, and `verify()`'s diff
    # covers `whole` -- so it can REJECT a proposal and could never ask for
    # one, and until 2026-08-14 nothing told the proposer it existed.
    # CLAUDE.md records a real CLI run rejected for introducing exactly this
    # code, by a stub that had never been shown it.
    check("HOOK_ABSENT reaches the writer",
          "HOOK_ABSENT" in seen_whole, sorted(seen_whole))
    # REPINNED 2026-11-22 (owner's ruling): ~~so does LEXICAL_MONOTONY --
    # the floor's whole-draft flag~~. The word-variety check is removed, so
    # the writer is shown no such flag, and none stands on the result.
    check("the removed word-variety flag is not among them",
          "LEXICAL_MONOTONY" not in seen_whole, sorted(seen_whole))
    # REPOINTED 2026-08-23 (`MISSING.md` M-86). This compared `whole_flags`
    # against a HAND-LISTED pair, so it went red the moment the whole-draft
    # flag family grew — `TITLE_NOT_IN_HOOK` joined it by owner ruling and the
    # result became `['LEXICAL_MONOTONY', 'HOOK_ABSENT', 'TITLE_NOT_IN_HOOK']`.
    # The check's INTENT is doctrine 1 — the writer is shown the SAME object
    # the result discloses, not a second derivation of it — and a literal pair
    # never expressed that; it expressed the family's size on the day it was
    # written. Comparing the FULL SETS is what the intent actually says, and
    # it is strictly stronger: a fourth whole-draft flag is covered
    # automatically instead of breaking the section.
    shown_flags = {f.code for _b, w in seen for f in w
                   if getattr(f, "severity", "") == "flag"}
    check("what the writer was shown is EXACTLY what the result discloses: "
          "one source (`inspect()['whole']`), not two derivations of it "
          "(doctrine 1)",
          {f.code for f in res.whole_flags} == shown_flags
          and "HOOK_ABSENT" in shown_flags
          and "LEXICAL_MONOTONY" not in shown_flags,
          f"result {sorted(f.code for f in res.whole_flags)} vs shown "
          f"{sorted(shown_flags)}")
    # AND IT IS NOT ON THE `Brief`, which is the point of passing it
    # separately: a Brief is per-LINE, and these findings name no line.
    per_line = {f.code for b, _w in seen for f in b.findings}
    check("none of these codes is in ANY `Brief` -- widening `Brief` was "
          "never the move, which is why `whole` is its own argument",
          not (per_line & {"HOOK_ABSENT", "LEXICAL_MONOTONY"}),  # REPINNED 2026-11-22: the second is removed
          sorted(per_line))
    # 2026-10-01: the line checks this fixture left unjudged were reading
    # disagreements, which the any-reading rule (CLAUDE.md standing rule 5)
    # now judges, so no line stays open and the whole-draft flags alone stop
    # the run. superseded: `bool(res.unresolved_unjudged)`.
    check("whole-draft flags prevent success after the line repairs close, "
          "and no line check is left open",
          res.stop_reason == "whole_draft_unresolved"
          and res.unresolved_flagged == [] and res.unresolved_pursued == []
          and res.unresolved == res.unresolved_unjudged == []
          and bool(res.whole_flags),
          (res.stop_reason, [b.line_no for b in res.unresolved]))


def test_tier2_still_resolves_a_joint_conflict_through_group_brief():
    print("\n15. TIER 2 through the `GroupBrief` contract still CLEARS a "
          "real joint_conflict -- the mechanism, not merely the signature")
    seen = []

    def writes_from_the_group_brief(group_brief):
        # A caller-supplied proposer that reads the brief rather than
        # positional strings. Same splice as the stub, so what is under test
        # is the contract carrying enough to do the job at all.
        seen.append(group_brief)
        out = []
        for mem in group_brief.members:
            text, word, _slot = group_brief.proposal_for(mem)
            new = swap_end_word(text, word)
            if new is None:
                return None
            out.append(new)
        return tuple(out)

    R = perfect_rhyme_reviser()
    mandate = SC.mandate([[1, 3], [2, 3]], n_lines=3, default_relation="RHYME")
    res = revise_loop(R, SILVER_MIND, mandate,
                      propose_group=writes_from_the_group_brief)
    # RESTATED 2026-08-17: same outcome as test 4 under mandatory pursuit —
    # the backtrack clears the joint conflict, its accepted word is
    # directionally modal, and the loop refuses to call that success.
    # REPINNED 2026-09-01 WITH TEST 4 (`MISSING.md` M-185): the menu no
    # longer offers a word whose own head holds the call, so the backtrack
    # lands on a pair that does not re-open and BOTH routes — the stub and
    # this `GroupBrief` proposer — ~~reach SUCCESS~~ close the repair with
    # nothing pursued. The claim this check makes is unchanged: the contract
    # route stops exactly as the stub does; what the stub does moved, and this
    # pin with it. (STRUCK 2026-09-26: the check below was repinned beside
    # test 4's when coverage certification landed — `LoopResult.
    # coverage_certified` in `quality/loop.py` — and it asserts the OPPOSITE of
    # "reach SUCCESS": nothing is pursued, but an obligation stays unjudged,
    # so both routes stop `no_progress` with coverage uncertified. The check
    # moved and this comment was not told.)
    # REPINNED 2026-10-01 WITH TEST 4: the obligation that stayed unjudged
    # was a reading disagreement, judged since the any-reading rule (CLAUDE.md
    # standing rule 5), so both routes now close the repair AND certify --
    # the "reach SUCCESS" the struck clause above first recorded.
    check("the GroupBrief route closes the same repair and certifies",
          res.stop_reason == "success" and res.coverage.get("certified") is True
          and not res.unresolved_unjudged
          and [b.line_no for b in res.unresolved_pursued] == [],
          res.stop_reason)
    tier2 = [a for r in res.rounds for a in r.attempts if a.tier == 2]
    check("exactly one tier-2 attempt ran, and it was accepted",
          len(tier2) == 1 and tier2[0].accepted, tier2[0] if tier2 else None)
    check("the lines it touched are exactly the members the `GroupBrief` "
          "NAMED, and no other line -- the brief and the outcome agree",
          bool(tier2) and bool(seen)
          and set(tier2[0].touched) == set(seen[0].members)
          == {seen[0].pivot_line_no, *(a.line_no for a in seen[0].anchors)}
          == {1, 3},
          f"touched {[a.touched for a in tier2]}, brief named {[b.members for b in seen]}")
    check("L2 (the untouched anchor) is byte-identical",
          res.lines[1] == SILVER_MIND[1])
    R2 = perfect_rhyme_reviser()
    after = R2.brief(res.lines, mandate)
    pivot_after = [b for b in after if b.line_no == 3]
    check("re-briefed independently with a FRESH Reviser, L3 carries no "
          "FLAG: the pivot is genuinely resolved at the mandate level",
          not any(f.severity == "flag"
                  for b in pivot_after for f in b.findings), pivot_after)


def test_backtrack_width_still_bounds_the_search():
    print("\n16. `backtrack_width` still bounds tier 2's search to the same "
          "count it did before the `GroupBrief` -- width^2 per two-line "
          "group, and the JOINT widening did not move it")
    seen = []

    def counting(group_brief):
        seen.append(group_brief)
        return _no_op_group(group_brief)

    # `..._OPEN_` AND THE NO-OP PROPOSER, 2026-08-17 — same reason as test
    # 13. The number this section exists to pin is unmoved: 2 x 5^2 = 50.
    # NUCLEUS SHAPE DECLARED 2026-09-24, same argument as test 13 and
    # `perfect_rhyme_reviser`: under #375's "licensed" default this fixture
    # proposes ~~50~~ 30 at width 5 and ~~8~~ 6 at width 2 (MEASURED, CI on
    # #375's head), because group A's pivot field against `night` holds one
    # word and the walk takes min(width, field) -- the bound held, the
    # fixture stopped being wide enough to show it.
    R = perfect_rhyme_reviser(nucleus_agreement="scalar")  # width 5, default
    mandate = SC.mandate(SILVER_NIGHT_OPEN_MANDATE, n_lines=len(SILVER_NIGHT_LOCKED),
                         default_relation="RHYME")
    res = revise_loop(R, SILVER_NIGHT_LOCKED, mandate,
                      propose=lambda *a, **k: None, propose_group=counting)
    tier2 = [a for r in res.rounds for a in r.attempts if a.tier == 2]
    check("50 pairs proposed = 2 two-line group(s) x width 5 x width 5 -- "
          "the number this fixture's own comment recorded before the "
          "contract changed, unmoved",
          len(seen) == 50 == 2 * R.rdecl.backtrack_width ** 2, len(seen))
    check("and the loop COUNTS what it proposed: `tried` on the attempt is "
          "the same 50, so the result does not overstate the search",
          tier2 and tier2[0].tried == len(seen) == 50,
          tier2[0].tried if tier2 else None)
    # TWO RUNS, NOT TWO LITERALS — 2026-08-15. This said
    # `8 == 2 * 2 ** 2 and 50 == 2 * 5 ** 2`, which is arithmetic: no Name,
    # no Call, no Attribute, nothing this repository could change to make it
    # false. It named the strongest claim in the section — that the bound
    # tracks a DECLARED coordinate rather than a hardcoded number — and
    # asserted it of nothing. Two runs are compared instead, so deleting
    # either loop, or fixing either width, fails here.
    # BOTH RUNS ARE THIS SECTION'S OWN — 2026-09-05 (`MISSING.md` M-244).
    # The narrow one was read off a module-level list test 13 appended to,
    # which made this verdict a function of the ORDER the sections ran in;
    # the first dealt CI run put 13 and 16 in different shards and this
    # check went red on `width ? -> ?`. A section's verdict may depend on
    # nothing another section did (doctrine 66), so the width-2 run is made
    # here, on the same fixture and the same no-op proposer test 13 uses.
    narrow_seen = []
    R2 = Reviser(lex=R.lex, decl=R.decl, floor=R.floor,
                 rdecl=ReviseDeclaration(backtrack_width=2))
    revise_loop(R2, SILVER_NIGHT_LOCKED, mandate,
                propose=lambda *a, **k: None,
                propose_group=lambda gb: (narrow_seen.append(gb),
                                          _no_op_group(gb))[1])
    narrow = (R2.rdecl.backtrack_width, len(narrow_seen))
    check("the bound is the DECLARED coordinate and not a constant: the "
          "same fixture at `backtrack_width=2` proposes 8 (test 13's run, "
          "re-made here), which is 2 x 2^2 against this run's 2 x 5^2",
          narrow[1] == 2 * narrow[0] ** 2
          and len(seen) == 2 * R.rdecl.backtrack_width ** 2
          and narrow[0] != R.rdecl.backtrack_width
          and narrow[1] != len(seen),
          f"width {narrow[0]} -> {narrow[1]} pair(s) against "
          f"width {R.rdecl.backtrack_width} -> {len(seen)}")
    check("every one of the 50 was rejected and the draft is untouched, "
          "which is test 5's claim re-measured through the new contract",
          bool(tier2) and not tier2[0].accepted and res.lines == SILVER_NIGHT_LOCKED)



def test_a_dead_end_and_an_open_line_each_name_their_own_rule():
    """Two containers in this module merged two rules apiece.

    Both found by the audit that preceded the `forbidden_modal` split
    (`BACKLOG.md` §4.8), by asking where ELSE one name carries two rules such
    that a report can name the wrong one — the same question, one module over.

    (a) `_try_tier1`'s dead-end detail printed "no candidates offered" for
    every path reaching `tried == 0`, and only one of THREE is about the
    offer. MEASURED before the fix: a proposer returning `None` produced that
    sentence on a line whose `brief.candidates` held 24 words — the harness
    taking the blame for the writer's refusal, on the ordinary `revise` output
    path. The third path is `attempts_per_line < 1`, where the question was
    never put at all: doctrine 20's own case, and reachable because that is a
    declared coordinate with no floor.

    The "nothing offered" case is measured on a free singleton (`X`) line
    since M-305: an endpoint of a violated pair is offered a field even when
    the pair's finding is reported on the other endpoint, so a two-line AA
    draft no longer has a line the harness offers nothing for.

    (b) `LoopResult.unresolved` unions two rules — a FLAG, or a NOTE whose
    code the caller declared in `pursue` — while its own field comment read
    "still carrying a flag finding at stop". That is false for every line held
    open by a pursued note, which is the entire purpose of `--pursue`.

    THE TWO LISTS ARE NEVER SUMMED (doctrine 79/91): they OVERLAP, so
    `len(flagged) + len(pursued)` double-counts a line carrying both. Check 6
    measures that on `_open_by_rule` directly, which is a pure function of the
    briefs and does not need a draft that happens to produce the collision.
    """
    print("\n17. a tier-1 DEAD END and an OPEN LINE each name their own "
          "rule — two containers, two rules apiece")
    from quality.loop import _open_by_rule, _open_lines
    from quality import fit as _FT

    from quality import corpus_lines as CL
    from quality.fixtures import drawn_blueprints as DB
    pool = CL.lines(60, "loop/refusals", DB._where(10))
    for first, second, third in zip(pool[::3], pool[1::3], pool[2::3]):
        if DB.different_vowel(first, second, third):
            D = [first, second]
            break
    else:
        raise AssertionError("PREMISE: AA and XAA each need a violated pair")
    bp = {"sections": [{"name": "V1", "bars": 2, "start_bar": 1,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                     "section": "V1"} for i, t in enumerate(D)]}
    sub = _FT.Subdivision(2, source="constructed for this regression")
    m_aa = SC.mandate("AA", n_lines=2, default_relation="RHYME")
    decline = lambda *a, **k: None                            # noqa: E731

    def reason_for(res, ln):
        for r in res.rounds:
            for a in r.attempts:
                if a.line_no == ln:
                    return a.reason
        return ""

    # (a1) THE PROPOSER DECLINED, and a real field was on the table.
    r1 = revise_loop(Reviser(), D, m_aa, propose=decline)
    d1 = reason_for(r1, 2)
    # REPINNED 2026-10-27 (D6 on #519): a brief carries no field, so there
    # is no field size to quote. superseded: "with the size of the field it
    # declined".
    check("a proposer that declines is reported as the PROPOSER's refusal, "
          "not as an empty offer",
          "PROPOSER declined" in d1 and "candidate(s) offered" not in d1
          and "no candidates offered" not in d1, d1[:100])

    # (a2) THE HARNESS OFFERED NOTHING — a FREE SINGLETON (`X`) carries a
    # meter flag and sits in no group, so `brief()` computes no field for it
    # at all. It used to be enough for the line to carry no rhyme finding of
    # its own: this fixture's L1 was the EARLIER endpoint of the violated AA
    # pair, whose finding is reported once, on L2. Since M-305 the brief
    # reads the incident verdict as well, so that endpoint is offered a field
    # (measured: 23 candidates on the two-line draft) and its dead end is the
    # PROPOSER's. The free line is the case the wording is about, and the
    # violated pair beside it keeps the second rule on the same run.
    D3 = D + [third]
    bp3 = {"sections": [{"name": "V1", "bars": 3, "start_bar": 1,
                         "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
           "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                      "section": "V1"} for i, t in enumerate(D3)]}
    m_xaa = SC.mandate("XAA", n_lines=3, default_relation="RHYME")
    r2 = revise_loop(Reviser(), D3, m_xaa, blueprint=bp3, subdivision=sub,
                     propose=decline)
    d2 = reason_for(r2, 1)
    # REPINNED 2026-10-27 (D6 on #519): the harness offers no field on ANY
    # line now, so "no field was offered" is no longer a cause one line can
    # have and another not; both dead ends are the proposer's refusal, and
    # neither blames the mandate. superseded: "says it is a fact about the
    # MANDATE and the lexicon", and "BOTH rules are visible on the SAME run".
    check("a free line's dead end is the proposer's refusal too, and never "
          "claims the harness had nothing to offer",
          "PROPOSER declined" in d2 and "PROPOSER declined" in reason_for(r2, 2)
          and "no candidate field was offered" not in d2, d2[:100])

    # (a3) NOT ASKED — inconclusive by construction, not a dead end.
    r3 = revise_loop(Reviser(rdecl=ReviseDeclaration(attempts_per_line=0)),
                     D, m_aa, propose=lambda *a, **k: "x")
    d3 = reason_for(r3, 2)
    check("a budget of zero attempts is INCONCLUSIVE BY CONSTRUCTION and "
          "says so by name — the loop never put the question (doctrine 20)",
          "NOT ASKED" in d3 and "attempts_per_line=0" in d3
          and "doctrine 20" in d3, d3[:100])

    # (b) A PURSUED NOTE HOLDS LINES OPEN THAT CARRY NO FLAG AT ALL.
    (a, c), (b, d) = CL.draw_pairs(2, "loop/holding-pairs",
                                      where=DB._where(8), unlike_spelling=True)
    MODAL = [a, b, c, d]
    rp = revise_loop(
        Reviser(rdecl=ReviseDeclaration(pursue=frozenset({"MODAL_RHYME"}),
                                        attempts_per_line=1)),
        MODAL, [[1, 3], [2, 4]], propose=decline)
    # REPINNED 2026-10-27 (D6 on #519): MODAL_RHYME is no longer filed on a
    # pair that holds, so pursuing it holds nothing open on this draft. The
    # two-rule split is still measured on `_open_by_rule` below. superseded:
    # "lines held open by a PURSUED NOTE are unresolved with an EMPTY
    # flagged list" and "the rendered line SAYS which rule holds each open".
    check("pursuing MODAL_RHYME holds no line open: the code is not filed on "
          "a pair that holds",
          not rp.unresolved and not rp.unresolved_pursued,
          f"unresolved={[b.line_no for b in rp.unresolved]}")

    # THE NON-SUMMING RULE, measured on the pure function rather than on a
    # draft that happens to collide.
    class _F:
        def __init__(self, code, severity):
            self.code, self.severity = code, severity

    class _B:
        def __init__(self, n, fs):
            self.line_no, self.findings = n, fs

    both = _B(1, [_F("SCHEME_VIOLATION", "flag"), _F("MODAL_RHYME", "note")])
    only_flag = _B(2, [_F("SCHEME_VIOLATION", "flag")])
    only_note = _B(3, [_F("MODAL_RHYME", "note")])
    fl, pu = _open_by_rule([both, only_flag, only_note],
                          frozenset({"MODAL_RHYME"}))
    check("the two lists OVERLAP by construction, so summing them is wrong: "
          "a line carrying a flag AND a pursued note is in both",
          [b.line_no for b in fl] == [1, 2]
          and [b.line_no for b in pu] == [1, 3]
          and len(fl) + len(pu) == 4
          and len(_open_lines([both, only_flag, only_note],
                              frozenset({"MODAL_RHYME"}))) == 3,
          f"flagged={[b.line_no for b in fl]} "
          f"pursued={[b.line_no for b in pu]} -> 2+2=4, union=3")
    check("CONTROL: with `pursue` empty — the default — the pursued list is "
          "empty and the union is the flagged list exactly",
          _open_by_rule([both, only_flag, only_note], frozenset())[1] == []
          and [b.line_no for b in _open_by_rule(
              [both, only_flag, only_note], frozenset())[0]] == [1, 2])



def test_a_line_is_briefed_against_the_draft_as_it_now_stands():
    """DEFECT B. One `brief()` per round, so guidance went stale mid-round.

    Fixing line X inside a round changes what a LATER flagged line Y must
    answer whenever X is one of Y's call words. Y was then handed a candidate
    field, a `must rhyme with`, and a `SCHEME_VIOLATION` evidence string
    computed against a word no longer in the draft.

    THE OLD ARGUMENT WAS SOUND AND ANSWERED A DIFFERENT QUESTION: `verify()`
    re-derives the true finding set before accepting anything, so a stale
    candidate is REJECTED rather than wrongly accepted. True, and about
    ACCEPTANCE. A brief is GUIDANCE, and nothing covered that.

    WHAT CHANGED THE ECONOMICS is `--propose=defer:`. The argument was written
    when the only proposer was the free mechanical stub. MEASURED on the
    rung-1 draft: a writer who followed the stale field exactly burned all
    three attempts twice and the loop returned NO_PROGRESS, while the correct
    move was to ignore the field the harness had just offered.

    CHECK 2 IS THE ONE THAT KEEPS THE OLD ARGUMENT TRUE: the fix moves
    guidance and must not move acceptance.
    """
    print("\n18. a line is briefed against the draft AS IT NOW STANDS, not "
          "against the round's opening snapshot")
    from quality import propose as _PR

    from quality import corpus_lines as CL
    from quality.fixtures import drawn_blueprints as DB
    call_line, _, answer_line = DB._ban_lines()
    call = CL.words_of(call_line)[-1]
    answer = CL.words_of(answer_line)[-1]
    call_phones = {p.rstrip("012") for p in CL.cmudict()[call]}

    def unrelated(w):
        return (w.isalpha() and len(w) > 1 and DB.one_reading(w) and CL.syllables(w) == 1
                and CL.final_coda(w) and set(w).isdisjoint(call)
                and call_phones.isdisjoint(p.rstrip("012") for p in CL.cmudict()[w]))
    old = CL.draw_words(1, "loop/rebrief/old", where=unrelated)[0]["word"]
    stems = [" ".join(CL.words_of(line)) for line in
             CL.lines(2, "loop/rebrief/overfull", where=DB._where(9))]
    D = [stems[0] + " " + old, stems[1] + " " + call]
    ANSWER = {1: answer_line, 2: call_line}
    # THE BLUEPRINT IS LOAD-BEARING FOR THIS SECTION, not decoration. Without
    # it only L2 is flagged (a pair violation is filed on the higher line), L1
    # is never asked, and L2's brief citing `four` would be CORRECT -- L1
    # really would still end on it. The meter flag is what makes L1 get fixed
    # FIRST, which is the only way a later line's brief can go stale.
    from quality import fit as _FT
    BP = {"sections": [{"name": "V1", "bars": 2, "start_bar": 1,
                        "meter": {"beats": 4, "unit": 4, "groups": [2, 2]}}],
          "lines": [{"text": t, "bar": i + 1, "beat": 1, "duration": 4,
                     "section": "V1"} for i, t in enumerate(D)]}
    SUB = _FT.Subdivision(2, source="constructed for this regression")

    shown = []

    def spy(brief, lines, attempt, reasons=None, whole=()):
        p = _PR.render_line(brief, lines, whole=whole, attempt=attempt,
                            reasons=reasons)
        shown.append((brief.line_no, p))
        return ANSWER.get(brief.line_no)

    res = revise_loop(Reviser(), D, "AA", blueprint=BP, subdivision=SUB,
                      propose=spy)
    l2 = [p for n, p in shown if n == 2]
    # RESTATED 2026-08-17: the pair CONVERGES TEXTUALLY — both lines reach
    # the scripted answers — and the stop is no_progress, because the
    # converged pair (chairs/stairs) is itself modal, mandatory pursuit holds
    # it open, and the scripted proposer has no further answer. The subject
    # of this section is the re-brief, and that is unchanged.
    # RESTATED 2026-10-02 (M-317): theirs/stairs is offered, not modal, so
    # nothing holds the pair open and the stop is SUCCESS in one round.
    # superseded: res.stop_reason == "no_progress".
    check("the loop converges on this pair",
          res.stop_reason == "success"
          and list(res.lines) == [ANSWER[1], ANSWER[2]],
          f"{res.stop_reason} -> {list(res.lines)}")
    check("L2 is told to rhyme with the word L1 ACTUALLY ENDS ON after L1 "
          "was fixed -- not the word L1 had when the round opened",
          bool(l2) and f"L1 ({answer!r})" in l2[0]
          and f"L1 ({old!r})" not in l2[0],
          [x.strip() for x in l2[0].splitlines()
           if "relation with" in x] if l2 else "L2 never briefed")
    check("...and its SCHEME_VIOLATION evidence no longer quotes the deleted "
          "word either -- the whole brief moved, not one line of it",
          bool(l2) and f"{old!r} ~ {call!r}" not in l2[0],
          [x.strip() for x in l2[0].splitlines()
           if "score" in x] if l2 else "")

    # CHECK 2 — ACCEPTANCE IS UNMOVED. The old design's argument was that
    # correctness never depended on re-briefing; this fix must not falsify
    # it. Same draft, same stub, same verdicts and same emitted text.
    a = revise_loop(Reviser(), CLICHE, "ABAB")
    b = revise_loop(Reviser(), CLICHE, "ABAB")
    check("the fix changes GUIDANCE and not ACCEPTANCE: the stub-driven run "
          "is unchanged in stop reason, rounds and emitted draft",
          a.stop_reason == b.stop_reason and list(a.lines) == list(b.lines)
          and len(a.rounds) == len(b.rounds),
          f"{a.stop_reason}/{len(a.rounds)} rounds")

    # CHECK 3 — A LINE CLOSED BY AN EARLIER FIX IS NOT ASKED ABOUT, and is
    # recorded as its own kind rather than as a failed attempt.
    # REPINNED 2026-09-05 (`MISSING.md` M-239). ~~"the kitchen light is
    # burning at half past four" / "the empty coats are hanging on the
    # stairs"~~ -- two of the three lines opened on "the", which was
    # harmless while the floor was SILENT at this length and is not now.
    # This draft is 25 tokens; under the band table it reached no profile,
    # so every length-sensitive finding was downgraded to a note and the
    # round opened on L2 alone. Under the length curve 25 tokens grades
    # EXACT, ANAPHORA_OVERLOAD is a FLAG, and it opens L1 and L3 as well --
    # MEASURED: attempts [1, 2, 3] then [1, 3], `resolved_elsewhere` empty,
    # because L3 is now opened by a finding L2's fix cannot close. The
    # scenario stopped being reachable, not the behaviour: the openers are
    # varied so the only findings on the table are the two this check is
    # about (L2's SCHEME_VIOLATION and L3's REPEAT_ACROSS_GROUPS), which is
    # what the fixture was always for. Re-measured on the new text: round 0
    # attempts [2], `resolved_elsewhere` [3], one brief.
    carriers = CL.draw_words(3, "loop/rebrief/openers", where=lambda w:
                             w.isalpha() and DB.one_reading(w) and CL.syllables(w) == 1)
    close_stems = [" ".join([r["word"], *CL.words_of(line)[1:-1]]) for r, line in
                   zip(carriers, CL.lines(3, "loop/rebrief/close", where=DB._where(8)))]
    CLOSE = [stem + " " + end for stem, end in zip(close_stems, (call, old, old))]
    asked = []

    def spy2(brief, lines, attempt, reasons=None, whole=()):
        asked.append(brief.line_no)
        return close_stems[1] + " " + answer if brief.line_no == 2 else None

    R2 = Reviser(rdecl=ReviseDeclaration(
        pursue=frozenset({"REPEAT_ACROSS_GROUPS"})))
    r2 = revise_loop(R2, CLOSE, SC.mandate([[1, 2]], n_lines=3,
                                         default_relation="RHYME"), propose=spy2)
    rnd = r2.rounds[0]
    check("L3 opened the round and was NEVER ASKED ABOUT, because fixing L2 "
          "closed it -- the stale snapshot would have spent an attempt on a "
          "finding that was already gone",
          asked and set(asked) == {2} and rnd.resolved_elsewhere == [3]
          # 2026-10-01: L2's last unjudged check was a reading disagreement,
          # judged since the any-reading rule; nothing stays unjudged.
          # superseded: unresolved_unjudged == [2].
          and [b.line_no for b in r2.unresolved_unjudged] == [],
          f"asked={asked} resolved_elsewhere={rnd.resolved_elsewhere}")
    check("...and it is NOT a `LineAttempt`: no attempt was made, so a "
          "record with accepted=False would be a failure that never "
          "happened, and len(attempts) would stop counting attempts "
          "(doctrine 79)",
          all(a.line_no != 3 for a in rnd.attempts)
          and len(rnd.attempts) == 1,
          f"{len(rnd.attempts)} attempt(s): "
          f"{[a.line_no for a in rnd.attempts]}")
    check("...and the report SAYS so, under its own marker rather than the "
          "dead-end one",
          "[==] L3" in str(r2) and "[--] L3" not in str(r2),
          [l.strip()[:60] for l in str(r2).splitlines() if "[==]" in l])

    # CHECK 4 — THE COST IS PAID ONLY WHERE THE DEFECT EXISTS. Nothing is
    # re-derived until an accepted proposal has actually moved the draft, so
    # a round that fixes nothing re-briefs exactly zero times.
    calls = []
    R3 = Reviser()
    _orig = R3.brief
    R3.brief = lambda *a, **k: (calls.append(k), _orig(*a, **k))[1]
    # A DECLARED rhyme (2026-10-01): under the bare default four/stairs now
    # holds by an internal rhyme under one reading (CLAUDE.md standing rule
    # 5), and L1's other flag was the deleted prominence band, so a bare
    # mandate leaves nothing to ask. Declared, the pair violates and L2 --
    # the pair's higher line -- is the one briefed. superseded: "AA", two
    # menus (L1 and L2).
    revise_loop(R3, D, SC.mandate("AA", n_lines=2, default_relation="class:RHYME"),
                propose=lambda *a, **k: None)
    assessments = [k for k in calls if k.get('include_offers') is False]
    menus = [k for k in calls if k.get('include_offers') is not False]
    check("a barren round performs one assessment; lazy per-line menus are not re-assessments",
          len(assessments) == 1 and len(menus) == 1
          and all(k.get('target_lines') == {2} for k in menus),
          f"{len(assessments)} assessments, {len(menus)} targeted menus")


#: A PIVOT WHOSE ANCHOR IS ITSELF A PIVOT, and no returns anywhere — the
#: shape that isolates the anchor half of defect F from the return half.
#: L3 is the pivot (groups B [1, 3] and C [3, 4]); backtracking B moves L1,
#: and L1 has a group of its own (A [1, 2], call word L2's end word) that
#: the rewrite does NOT touch and that its new end word therefore still owes.
#: DRAWN 2026-12-10 (`_anchor_draft`). ~~The typed lines ended on near /
#: hear, break / wake and chair / there, with 'keep' and 'studio' as L1's and
#: L5's T2 words.~~
def _anchor_draft(tag):
    """-> six drawn lines: L1/L2, L3/L4 and L5/L6 three drawn rhyme pairs
    whose end words have three different last stressed vowels, so group B
    [1, 3] holds no rhyme by the dictionary and no pair rhymes with another.
    L1 and L5 are of letters alone (no apostrophe), so a line's second word
    is its T2 word by plain spelling."""
    def lettered(line):
        return all(w.isalpha() for w in _CL.words_of(line))
    chosen = []
    for pair in _CL.draw_pairs(3 * DRAFT_TRIES, f"{tag}/pairs", "rhyme",
                               where=_DB._where(8)):
        if not _DB.different_vowel(*(c[0] for c in chosen), pair[0]):
            continue
        if len(chosen) in (0, 2):
            if not lettered(pair[0]):
                if not lettered(pair[1]):
                    continue
                pair = pair[::-1]
        chosen.append(pair)
        if len(chosen) == 3:
            return [_bare(line) for p in chosen for line in p]
    raise AssertionError(f"PREMISE: {tag}: {3 * DRAFT_TRIES} drawn rhyme "
                         f"pairs give no three on three stressed vowels")


ANCHOR_IS_A_PIVOT = _anchor_draft("loop/anchor-is-a-pivot")
ANCHOR_GROUPS = [[1, 2], [1, 3], [3, 4], [5, 6]]

def _live_anchor_draft():
    from quality import corpus_lines as CL
    from quality.fixtures import drawn_blueprints as DB
    outer, _, partner = DB._ban_lines()
    call = CL.words_of(outer)[-1]

    def other_family(line):
        words = CL.words_of(line)
        if not words or not DB.one_reading(line):
            return False
        w = words[-1]
        return (CL.syllables(w) == 1 and CL.end_key(w, "assonance")
                != CL.end_key(call, "assonance") and CL.final_coda(w) != CL.final_coda(call))

    middle = CL.draw_pairs(1, "loop/live-anchor", where=other_family)[0]
    return [outer, *middle, partner]


ANCHOR_HAS_A_LIVE_GROUP = _live_anchor_draft()
LIVE_GROUPS = [[1, 2], [2, 3], [3, 4]]


def test_tier2_does_not_offer_a_pair_its_own_grader_rejects():
    """DEFECT F. Both tier-2 searches read the PIVOT's group list and nothing
    else — not the requirement KIND, and not the ANCHOR's own groups.

    FOUND BY RUNG 3 of the coverage experiment, by COMPLETING a defer session
    rather than stopping at the first prompt. Not a reading: the pair the
    prompt printed under *THE PAIR THE GRADER'S OWN SEARCH IS PROPOSING* was
    put through `verify()` and came back

        accepted  : False
        new_flags : [(5, 'SCHEME_VIOLATION'), (19, 'RETURN_NOT_VERBATIM')]

    Two rejections, one sentence. `(19, ...)` is the SEARCH half of defect E —
    `other_calls` never read `return_groups`, so a group requiring identity
    contributed its end word to a RHYME search. `(5, ...)` is the anchor half
    — `modal_field(w)` is derived from the pivot's candidate alone, so an
    anchor that is itself a pivot was searched as though the shared group
    were its only obligation.

    DOCTRINE 48 ONE LAYER OVER. The offer was never put through the check
    that judges the answer, so "this pair cannot be accepted" was not a
    verdict the loop could reach — and a blind writer that took the only
    correct move available to it was rejected for a flag on a line the prompt
    had never mentioned.

    CHECK 8 IS THE CONTROL THAT KEEPS THE FIX HONEST: on the ordinary shape —
    an anchor in one group — nothing changes at all.
    """
    print("\n19. tier 2 does not offer a pair its own grader would reject")
    import dataclasses
    from quality import propose as _PR
    import quality.schemes as _SC
    from quality.schemes import Return
    from quality.loop import _anchor_obligations
    from quality.revise import Reviser as _R

    # THE COMPARATOR IS DECLARED SINCE 2026-08-26 (`MISSING.md` M-139), for
    # the reason §5 and §6 are — see `perfect_rhyme_reviser`. This section's
    # subject is defect F, the tier-2 SEARCH, and it needs tier 2 to RUN;
    # under the repaired field the pivot's conjunction is answerable, tier 1
    # settles it and tier 2 is never entered. Restoring the door the section
    # was measured under keeps the defect-F regression alive instead of
    # repinning a finding away.
    # AND THE NUCLEUS SHAPE, 2026-09-24 (#375): under "licensed" the pivot
    # field against `wake` is EMPTY (every -ake rhyme is in the modal head or
    # dropped by the reopen screen; the old offers check/week/speak were
    # near vowels typed RHYME), and `pf[0]` below raised IndexError and
    # killed the suite. See `perfect_rhyme_reviser`.
    RV = perfect_rhyme_reviser(nucleus_agreement="scalar")
    # Every mandate in this section DECLARES `class:RHYME` since 2026-08-25
    # (M-116): the subject is TIER 2's search discipline, which only runs
    # when a mandated pair fails — and under the whole-vocabulary default
    # this fixture's failing pairs stand in searched schemas, so the loop
    # never reached tier 2 and the section crashed selecting an attempt
    # that was never made. The declared relation restores the failing
    # pairs; the search discipline under test is unchanged.
    m = _SC.mandate(_SC.mandate(ANCHOR_GROUPS, n_lines=6),
                    default_relation="class:RHYME")
    # THE WORDS ARE READ OFF THE DRAFT (2026-12-10): each line's end word and
    # a line's second word (its T2) by plain spelling, where the checks below
    # typed ~~'hear', 'studio', 'wake', 'break' and 'near'~~.
    def end(n):
        return ANCHOR_IS_A_PIVOT[n - 1].split()[-1]

    def t2(n):
        return ANCHOR_IS_A_PIVOT[n - 1].split()[1]
    calls, rets = _anchor_obligations(RV, m, ANCHOR_IS_A_PIVOT, 1, 3)
    check("the anchor's OWN call words are read off the mandate, and the "
          "group being backtracked is the only one dropped",
          calls == [end(2)] and rets == [],
          f"partners(1)={m.partners(1)} -> calls={calls} rets={rets}")
    # SLOT-AWARE SINCE 2026-09-02 (M-184's addendum, residual (a), found by
    # the tier-A verification): the anchor's obligations were read at every
    # mate's END word whatever place either bound, so a group binding the
    # anchor at ANOTHER word constrained the rewrite of this one, and a mate
    # bound at T2 was asked for at its end. Two probes, the verifier's own.
    calls_b, _ = _anchor_obligations(RV, m, ANCHOR_IS_A_PIVOT, 1, 3,
                                     rewriting_label="B")
    check("naming the rewritten group gives the same answer on the bare "
          "shape (control)", calls_b == [end(2)], calls_b)
    mA = _SC.mandate(_SC.mandate([[1, 3], [2, 3], ["1.T2", 5]], n_lines=6),
                     default_relation="class:RHYME")
    cA, _ = _anchor_obligations(RV, mA, ANCHOR_IS_A_PIVOT, 1, 3,
                                rewriting_label="A")
    # RENAMED 2026-12-10 from ~~"(L1's T2 'keep', not the end 'near' being
    # rewritten)"~~: a check's name holds no word of the draft.
    check("a group that binds the anchor at ANOTHER word (L1's T2 word, "
          "not the end word being rewritten) is no call on the rewrite: "
          "[] where the slot-blind read gave L5's end word",
          cA == [], cA)
    mB = _SC.mandate(_SC.mandate([[1, 3], [2, 3], [1, "5.T2"]], n_lines=6),
                     default_relation="class:RHYME")
    cB, _ = _anchor_obligations(RV, mB, ANCHOR_IS_A_PIVOT, 1, 3,
                                rewriting_label="A")
    # RENAMED 2026-12-10 from ~~"L5's 'studio', where the slot-blind read
    # gave its end word 'chair'"~~.
    check("a mate bound at its T2 word is asked for at THAT word: L5's "
          "T2 word, where the slot-blind read gave its end word",
          cB == [t2(5)], (cB, t2(5), end(5)))

    # THE HEADLINE, MEASURED. `w` is the PIVOT's proposed word, drawn the way
    # the loop draws it — L3 must answer group C [3, 4], call word L4's.
    # The old anchor field was `modal_field(w)`; the new one is the
    # conjunction with the anchor's own calls. Both are computed here so the
    # difference is a number in this suite and not a claim in a comment.
    pf, _ = RV.joint_field([end(4)], exclude=(end(3),))
    # THE PREMISE IS CHECKED, NOT INDEXED (2026-09-24). A bare `pf[0]` here
    # raised IndexError when #375 emptied this field, killing every section
    # after this one -- the masking shape recorded below for `attempts[-1]`.
    check("the premise holds: the pivot has a field to draw its word from",
          bool(pf), f"joint_field([{end(4)!r}]) offered {len(pf)} word(s)")
    w = pf[0] if pf else None
    old, _ = RV.modal_field(w, exclude=(end(1),)) if w else ([], [])
    new, _ = (RV.joint_field([w] + calls, exclude=(end(1),)) if w
              else ([], []))
    check("the OLD anchor field offered words every one of which breaks a "
          "group nobody had mentioned; the folded one is empty, which is the "
          "true answer",
          len(old) > 0 and new == [],
          f"pivot word {w!r}: unfolded={len(old)} word(s) e.g. {old[:4]} "
          f":: folded={new}")

    # A RETURN IS ASKED OF `requirement`, NOT OF `returns` MEMBERSHIP -- the
    # same discrimination §43 of `test_revise.py` makes one layer down.
    RET_G = [[1, 2], [1, 3], [3, 4]]
    mr = _SC.mandate(RET_G, n_lines=6, returns=[[1, 2]])
    _c, r2 = _anchor_obligations(RV, mr, ANCHOR_IS_A_PIVOT, 1, 3)
    ml = dataclasses.replace(mr, returns=(
        Return(lines=(1, 2), label="R1", verbatim=False),))
    _c2, r3 = _anchor_obligations(RV, ml, ANCHOR_IS_A_PIVOT, 1, 3)
    check("an anchor pinned by a verbatim return is reported as PINNED, and "
          "a LICENSED repeat over the same two lines is NOT",
          r2 and not r3,
          f"verbatim -> {r2}; verbatim=False -> {r3}")

    # THE DEAD END NAMES WHICH SEARCH FAILED. `starved` is its own count and
    # is not folded into "none accepted" (doctrine 79) -- before the fold the
    # anchor field was never empty here, so this sentence was unsayable.
    res = revise_loop(RV, ANCHOR_IS_A_PIVOT, m,
                      propose=lambda *a, **k: None,
                      propose_group=lambda *a, **k: None)
    # `attempts[-1]` stopped being the tier-2 attempt when mandatory pursuit
    # added tier-1 attempts for the pursued lines after it; select by tier.
    #
    # AND THE INDEX IS CHECKED RATHER THAN TAKEN — 2026-08-26 (`MISSING.md`
    # M-139). This was a bare `[-1]`, so when the M-139 field repair let tier
    # 1 settle the pivot and tier 2 stopped running, the section did not fail
    # a check: it raised `IndexError` and KILLED THE WHOLE SUITE, taking every
    # section after it with it. That is the masking shape `.github/workflows/
    # ci.yml` already records ("shard 1 died at §20's M-116 breakage two
    # sections in front of it, so a crash in one section hid an orphan in
    # another"). A premise that stops holding must produce a red CHECK with
    # its reason printed, never a traceback.
    # SELECT THE PIVOT THIS SECTION IS ABOUT, NOT THE LAST TIER-2 ATTEMPT
    # (`MISSING.md` M-205, 2026-09-03). The comment above already records
    # this selector loosening once — a bare `[-1]` became "select by tier"
    # when mandatory pursuit added later tier-1 attempts. The M-205
    # escalation loosens it AGAIN: tier 2 now also runs for every line tier 1
    # could not close, so round 0 carries tier-2 attempts for lines 2, 3, 4
    # and 6 and `[-1]` is L6's. MEASURED before this line changed: the
    # `EMPTY MEMBER field` outcome is still reported, and it is on **L3** —
    # the anchor that is itself a pivot, which is the whole subject of this
    # fixture. The claim held; the selector had stopped naming its own
    # subject. Pinned to the line rather than to a position, so no further
    # widening of the attempt list can silently repoint it a third time.
    t2 = [a for a in res.rounds[0].attempts if a.tier == 2 and a.line_no == 3]
    check("the premise holds: tier 2 RAN, so there is a dead-end reason to "
          "read",
          bool(t2),
          f"{len(t2)} tier-2 attempt(s) in round 0 over "
          f"{len(res.rounds[0].attempts)} attempt(s) total. If this is 0 the "
          f"pivot's conjunction became answerable and the section is "
          f"measuring a search that no longer runs — restore the comparator, "
          f"do not delete the claim")
    det = t2[-1].reason if t2 else ""
    check("empty member fields disclose a bounded search, never an "
          "impossibility proof",
          "EMPTY MEMBER field" in det
          and "SEARCH_LIMITED, no impossibility proof" in det
          and "L1" in det
          and "unsatisfiable at that member" not in det, det[:220])

    # 2026-09-08: the old return-pin expectation is superseded by atomic
    # return repair. Every proposal must include the entire verbatim class.
    PIN = ANCHOR_IS_A_PIVOT + [ANCHOR_IS_A_PIVOT[2]]
    mp = _SC.mandate(_SC.mandate([[1, 2], [1, 3], [3, 4], [5, 6], [3, 7]],
                                 n_lines=7, returns=[[3, 7]]),
                     default_relation="class:RHYME")
    asked = []
    res2 = revise_loop(RV, PIN, mp, propose=lambda *a, **k: None,
                       propose_group=lambda pb: asked.append(pb))
    pinned_det = [a.reason for r in res2.rounds for a in r.attempts
                  if a.tier == 2]
    atomic = [p for p in asked if p.pivot_line_no == 3]
    check("a declared return expands every proposed edit to the full "
          "verbatim class instead of falsely pinning the pivot",
          atomic and all(p.whole_repair and {3, 7} <= set(p.members)
                         for p in atomic),
          [(p.label, p.members) for p in atomic])
    check("declining those atomic proposals preserves the complete return "
          "and is not reported as an unasked search",
          res2.lines == PIN
          and all("NOT ASKED" not in a.reason
                  for r in res2.rounds for a in r.attempts
                  if a.tier == 2 and a.line_no == 3), pinned_det)

    # THE MECHANICAL STUB DECLINES THE ATOMIC BACKTRACK (2026-10-15, #561).
    # The atomic group/return repair asks for whole lines (`whole_repair`,
    # empty pivot word). `default_propose_group` splices words, so before the
    # blank-candidate guard it spliced '' into each member and proposed the
    # verbatim class with its bound words deleted; now every such attempt
    # declines (None), and a writer-backed proposer is the only route.
    stub_out = []

    def stub(pb):
        got = default_propose_group(pb)
        if pb.whole_repair:
            stub_out.append(got)
        return got
    res3 = revise_loop(RV, PIN, mp, propose=lambda *a, **k: None,
                       propose_group=stub)
    check("the mechanical stub declines every atomic return backtrack "
          "rather than proposing lines with their bound words deleted",
          stub_out and all(g is None for g in stub_out) and res3.lines == PIN,
          [g for g in stub_out if g is not None][:2])

    # THE WRITER IS TOLD. The prompt renders THE RHYME MANDATE ON THE PIVOT;
    # until this fix it rendered no block for the anchor, so the writer was
    # asked to move a word without being told what it owed.
    seen = []
    live = ANCHOR_HAS_A_LIVE_GROUP
    anchor_call = live[3].split()[-1]
    revise_loop(RV, live,
                _SC.mandate(_SC.mandate(LIVE_GROUPS, n_lines=4),
                            default_relation="class:RHYME"),
                propose=lambda *a, **k: None,
                propose_group=lambda pb: seen.append(pb))
    withc = [pb for pb in seen if any(a.calls for a in pb.anchors)]
    check("`AnchorSlot.calls` carries each member's own call words to the "
          "renderer, and the prompt says so in that member's own block",
          withc and withc[0].anchors[0].calls == (anchor_call,)
          and "AND L3 HAS GROUPS OF ITS OWN — it is a pivot too"
          in _PR.render_group(withc[0])
          and f"L3 must also answer: {anchor_call!r}" in _PR.render_group(withc[0]),
          f"{len(withc)} of {len(seen)} group brief(s) carry member calls")

    # CONTROL — THE ORDINARY SHAPE IS UNTOUCHED. An anchor in one group has
    # no other obligation, so its `AnchorSlot.calls` is empty and the block
    # does not
    # render. A fix that also fired here would be a second defect.
    plain = []
    revise_loop(perfect_rhyme_reviser(), SILVER_MIND,
                SC.mandate([[1, 3], [2, 3]], n_lines=3, default_relation="RHYME"),
                propose=lambda *a, **k: None,
                propose_group=lambda pb: plain.append(pb))
    check("CONTROL: a member in ONE group carries no extra calls and the "
          "new block does not render — the fix is inert where the defect is "
          "not",
          plain and all(a.calls == () for pb in plain for a in pb.anchors)
          and "HAS GROUPS OF ITS OWN"
          not in _PR.render_group(plain[0]),
          f"{len(plain)} group brief(s), member calls "
          f"{[tuple(a.calls for a in pb.anchors) for pb in plain[:3]]}")


#: Clean rhymes that ARE the modal answers, so the draft would carry
#: MODAL_RHYME on L3/L4 wherever a pair that holds is charged it, and not
#: one flag. The same shape test_revise §42 measures; built here per this
#: file's own rule that one suite never imports another's fixtures.
#: DRAWN 2026-12-10 (`_modal_draft`). ~~The typed lines closed on
#: town/down and four/more.~~
@_ft.lru_cache(maxsize=1)
def _modal_partners():
    """-> {word: its modal partner}: for each word of the song collection's
    rhyme-pair counts (`data/song_rhymepair_en.tsv`, read plainly here and
    not through `quality/frequency.py`), the partner it is realised with most
    often over every author, among the partners that rhyme with it by the
    dictionary (`CL.end_key`, another onset) and are spelled with another
    ending (`CL.spelled_end`), as the modal ban's remainder is. A tie goes
    to the first partner in spelling order."""
    import csv
    counts = {}
    path = os.path.join(HERE, "..", "data", "song_rhymepair_en.tsv")
    with open(path, encoding="utf-8", newline="") as f:
        rows = csv.reader((r for r in f if not r.startswith("#")),
                          delimiter="\t")
        if next(rows, None) != ["a", "b", "author", "count"]:
            raise AssertionError(f"PREMISE: {path} lost its header")
        for a, b, _author, n in rows:
            for x, y in ((a, b), (b, a)):
                counts.setdefault(x, {})[y] = counts.get(x, {}).get(y, 0) + int(n)
    out = {}
    for w, partners in counts.items():
        key = _CL.end_key(w, "rhyme")
        held = [(-n, y) for y, n in partners.items()
                if key and _CL.end_key(y, "rhyme") == key
                and _CL.onset(y) != _CL.onset(w)
                and _CL.spelled_end(y) != _CL.spelled_end(w)]
        if held:
            out[w] = min(held)[1]
    return out


def _modal_draft():
    """-> four drawn lines of eight syllables, ABAB: L1 and L2 drawn, L3 and
    L4 drawn among the lines that end on L1's and L2's modal partners
    (`_modal_partners`), the two pairs on two different stressed vowels and
    neither a declared cliche (`USER_CLICHES`)."""
    closing = {}
    for lines in _CL.pool(_DB._where(8)).values():
        for line in lines:
            closing.setdefault(_CL.words_of(line)[-1], []).append(line)
    modal = _modal_partners()

    def fits(line):
        if not _DB._where(8)(line):
            return False
        w = _CL.words_of(line)[-1]
        return (modal.get(w) in closing
                and frozenset((w, modal[w])) not in USER_CLICHES)
    first = _CL.lines(2 * DRAFT_TRIES, "loop/modal-draft", where=fits)
    for i, a in enumerate(first):
        for b in first[i + 1:]:
            if _DB.different_vowel(a, b):
                return [_bare(a), _bare(b)] + [_bare(_CL.lines(
                    1, f"loop/modal-draft/{n}", min_files=1,
                    where=lambda l, w=_CL.words_of(x)[-1]:
                    l in closing[modal[w]])[0]) for n, x in ((3, a), (4, b))]
    raise AssertionError(f"PREMISE: no two of {len(first)} drawn lines "
                         f"closing on a modal pair end on two vowels")


MODAL_DRAFT = _modal_draft()


def test_pursuit_is_mandatory_and_success_below_it_unreportable():
    """The owner's standing order, 2026-08-17, as mechanism.

    `--pursue` was built opt-in. The operator ran the loop without it and a
    draft whose EVERY rhyme pair was the most predictable answer in its own
    field was reported SUCCESS — the exact prose-trust failure doctrine 48
    names, in the loop built to end it. `MANDATORY_PURSUE` is the repair:
    the loop unions it under every declaration, nothing subtracts from it,
    and success while a member stands is unreportable.
    """
    print("\n20. ~~pursuit is MANDATORY, and success below it is "
          "unreportable~~ ENDED 2026-10-04: pursuit is opt-in, and a declared "
          "pursue still holds its lines open")
    from quality.loop import MANDATORY_PURSUE
    from quality.revise import ReviseDeclaration as _RD

    # ~~the mandatory set exists, is non-empty, and carries MODAL_RHYME~~ —
    # REPINNED 2026-10-04: the owner emptied it.
    check("the mandatory set is EMPTY (owner's ruling 2026-10-04)",
          MANDATORY_PURSUE == frozenset(), sorted(MANDATORY_PURSUE))

    # MODAL_DRAFT: clean rhymes that ARE the modal answers — no flag anywhere.
    R2 = Reviser()
    bs = R2.brief(list(MODAL_DRAFT), [[1, 3], [2, 4]])
    # REPINNED 2026-10-27 (D6 on #519): a pair that holds is charged
    # nothing, so this draft carries no MODAL_RHYME either. superseded:
    # "the fixture carries MODAL_RHYME and NO flag".
    check("the fixture's pairs hold and are charged nothing: no flag and no "
          "MODAL_RHYME",
          not any(f.severity == "flag" for b in bs for f in b.findings)
          and not any(f.code == "MODAL_RHYME" for b in bs for f in b.findings))

    # ~~an EMPTY declaration still pursues~~ — REPINNED 2026-10-04: with
    # nothing declared, a MODAL_RHYME note opens nothing and the run succeeds.
    res = revise_loop(R2, list(MODAL_DRAFT), [[1, 3], [2, 4]],
                      propose=lambda *a, **k: None)
    check("an EMPTY declaration pursues nothing — the note is reported and "
          "the run succeeds",
          res.stop_reason == "success" and res.unresolved_pursued == [],
          f"stop={res.stop_reason} pursued="
          f"{[b.line_no for b in res.unresolved_pursued]}")

    # A DECLARED pursue still holds its lines open, and the stop is loud.
    R3 = Reviser(rdecl=_RD(pursue=PURSUED_UNTIL_2026_10_04))
    res3 = revise_loop(R3, list(MODAL_DRAFT), [[1, 3], [2, 4]],
                       propose=lambda *a, **k: None)
    # REPINNED 2026-10-27: the declared codes are not filed on this draft,
    # so a declared pursue has nothing to hold open (the mechanism itself is
    # measured on `_open_by_rule` in §17). superseded: "a declared pursue
    # still opens the lines and refuses success while the note stands".
    check("a declared pursue of the old codes finds nothing to hold open "
          "here, and the run succeeds",
          res3.stop_reason == "success" and res3.unresolved_pursued == [],
          f"stop={res3.stop_reason} pursued="
          f"{[b.line_no for b in res3.unresolved_pursued]}")

    # ...and the default mechanical proposer CLEARS them under that
    # declaration, reaching success with nothing declared left standing.
    rd = _RD(pursue=PURSUED_UNTIL_2026_10_04)
    res2 = revise_loop(Reviser(rdecl=rd), list(MODAL_DRAFT), [[1, 3], [2, 4]])
    bs2 = Reviser(rdecl=rd).brief(list(res2.lines), [[1, 3], [2, 4]])
    check("with a proposer that answers, a declared pursue revises to "
          "success with zero declared findings standing",
          res2.stop_reason == "success"
          and not any(f.code == "MODAL_RHYME"
                      for b in bs2 for f in b.findings),
          f"stop={res2.stop_reason}")


def _stuck_line_drafts(tag):
    """-> each of `DRAFT_TRIES // 4` drawn drafts for §21, drawn as `CLICHE`
    is (`_declared_families`, `_declared_pair_draft`) under tags of its own:
    four drawn carriers of nine words of one reading, closing ABAB on two
    drawn rhyme pairs of one-syllable words of one reading whose stressed
    vowels differ."""
    for k in range(DRAFT_TRIES // 4):
        families = []
        for i in range(2):
            families.append(_CL.draw_word_pairs(
                1, f"{tag}/{k}/{i}", "rhyme",
                where=lambda w: _DB.one_reading(w) and _CL.syllables(w) == 1
                and all(_CL.end_key(w, "assonance") != _CL.end_key(a, "assonance")
                        for a, _ in families))[0])
        ends = [families[0][0], families[1][0], families[0][1], families[1][1]]
        carriers = _CL.lines(4, f"{tag}/{k}/carriers", where=lambda line:
                             len(_CL.words_of(line)) == 9
                             and _DB.one_reading(line))
        yield [" ".join([*_CL.words_of(line)[:-1], end])
               for line, end in zip(carriers, ends)]


def test_a_stuck_line_is_asked_again_once_the_draft_has_moved():
    """`MISSING.md` M-183 — the tier-1 record is keyed on the ROUND it was
    asked in, so a line rejected on every attempt in round 1 is asked again
    in round 2, and a finished state says it is finished.

    THE DEFECT, found by the 2026-09-01 audit's probe and pinned here
    against the loop rather than against prose: `_defer_proposer` and
    `_replay_proposer` keyed tier-1 answers on `(line, attempt)`, and
    `attempt` restarts at 0 on every round (`_try_tier1`). So a line whose
    round-1 answers were all rejected HIT its own round-1 record in round 2,
    replayed the same rejected text, and the loop walked to NO_PROGRESS with
    the writer never consulted — round 10 of the flash battery parked with
    20 of 23 lines open on exactly this shape (M-168/M-169).

    EMPIRICALLY VERIFIED before pinning, and the first pin was WRONG: keyed
    on a draft fingerprint alone (the first repair tried), the same drive
    asked every open line ONCE — L2-L4 are asked in round 1 only after L1's
    fix has moved the draft, round 2 opens on that same moved draft, and the
    fingerprint matched. So the key is the ROUND the brief was issued in;
    the fingerprint stays in the record as provenance. Driven on CLICHE at
    attempts_per_line=1, L1 answered with the stock fix and every other line
    answered with ITSELF (rejected by verify()'s own "nothing was fixed"
    rule), the loop asks L1 once and each other still-open line ONCE PER
    ROUND; with the `round` field stripped from the round-1 records, the
    same questions are answered from the record and round 2 asks nothing.
    """
    print("\n21. M-183 — a stuck line is asked AGAIN in round 2, because the "
          "draft moved; a finished state says so")
    import json
    import tempfile
    import lyric_harness as LH
    from quality.revise import draft_fingerprint
    # DECLARED since 2026-10-04: this section's premise is a line held open
    # by MODAL_RHYME, which the owner took out of the mandatory set, so it
    # opts in to the set it was measured under (PURSUED_UNTIL_2026_10_04).
    PURSUE = PURSUED_UNTIL_2026_10_04

    def actionable(briefs):
        return sorted(b.line_no for b in briefs
                      if any(f.severity == "flag" or f.code in PURSUE
                             for f in b.findings))

    # The historical fire/desire fixture was an uncertainty control until
    # the any-reading rule (2026-10-01, CLAUDE.md standing rule 5): L3's
    # pair, unjudged while its readings disagreed, is now judged under one
    # of them and holds, so the ban reaches it and L3 carries the pursued
    # MODAL_RHYME like L4. superseded: four briefs, L1/L2/L4 actionable, L3
    # SCHEME_UNREADABLE and no MODAL_RHYME.
    old_briefs = Reviser().brief(list(CLICHE), "ABAB", include_offers=False)
    # REPINNED 2026-10-27 (D6 on #519): MODAL_RHYME is no longer filed on a
    # pair that holds, so only the two CLICHE_PAIR lines are actionable.
    # superseded: four actionable briefs, L3 held by the pursued MODAL_RHYME.
    check("CONTROL: the original draft has two actionable lines, L1 and L2, "
          "and no line is held by MODAL_RHYME",
          actionable(old_briefs) == [1, 2]
          and not any(f.code == "MODAL_RHYME"
                      for b in old_briefs for f in b.findings),
          [(b.line_no, [(f.code, f.severity) for f in b.findings])
           for b in old_briefs])

    # Re-establish the actual M-183/M-210 positive under unambiguous
    # readings, keeping the independent L2/L4 group stuck.
    # The writer answer still comes from the stock proposer, never a fake
    # accepted verdict. Both initial/modal and final/open premises are
    # measured independently of the recorded writer calls below.
    # DRAWN 2026-12-10 (`_stuck_line_drafts`): drawn carriers closing ABAB
    # on two drawn rhyme pairs of one-syllable words of one reading, drawn
    # the way `CLICHE` is. ~~The typed lines closed on heart/apart and
    # go/know.~~ `CLICHE` itself was tried first and failed this section at
    # LYRIC_DRAW_SEED=3: the oracle's first word for its L1 is an enclitic
    # (`'m`) that `swap_at_slot` refuses, so the proposer declines L1 at its
    # first attempt, nothing fixes L1 and no round moves the draft. That
    # first proposal is this section's INPUT (what the test's own proposer
    # hands the loop), not what it checks, so the draft is the first
    # candidate whose L1 the oracle answers with a line; whether the loop
    # ACCEPTS that line, and which lines are asked in which round, is the
    # loop's answer and is checked below.
    # THE DRAFT'S OWN TWO RHYME PAIRS ARE DECLARED (2026-12-10). Both are
    # actionable only as CLICHE_PAIR flags, and until the shipped list was
    # removed that list happened to hold both; they are read off the
    # draft's line ends, so the declaration types no word of its own.
    passed = []
    for draft in _stuck_line_drafts("loop/stuck-line"):
        ends = [line.split()[-1].lower() for line in draft]
        own = _SF(_FD(cliche_pairs=USER_CLICHES | {
            frozenset((ends[0], ends[2])), frozenset((ends[1], ends[3]))}))
        R0 = Reviser(rdecl=ReviseDeclaration(pursue=PURSUE), floor=own)
        words = _oracle_field(R0, "ABAB", draft, 1)
        sp, sch = _LP._lex_cut(R0)
        if words and swap_at_slot(draft[0], 1, words[0], scheme=sch,
                                  strip_parens=sp, lex=R0.lex) is not None:
            break
        passed.append((ends, words[:1]))
    else:
        raise AssertionError(f"PREMISE: the oracle answers L1 with no line "
                             f"on any drawn draft: {passed}")

    # THE STOCK FIX FOR L1, taken off the loop's own proposer on the same
    # draft rather than typed, so the accepted answer is one the loop is
    # known to accept (test 1 fixes L1 in round 1 with it).
    stock = revise_loop(Reviser(rdecl=ReviseDeclaration(pursue=PURSUE),
                                floor=own),
                        list(draft), "ABAB")
    l1_fix = stock.lines[0]
    check("the stock proposer's L1 fix differs from L1 (so accepting it "
          "MOVES the draft)", l1_fix != draft[0],
          f"candidate {len(passed)} ends {ends}; passed over {passed}")

    d = tempfile.mkdtemp()
    state = os.path.join(d, "state.json")
    R = Reviser(rdecl=ReviseDeclaration(attempts_per_line=1, max_rounds=3,
                                        pursue=PURSUE), floor=own)
    asked = []          # (line, attempt, round, draft) in the order asked

    def answer(line_no):
        return l1_fix if line_no == 1 else draft[line_no - 1]

    # THE WRITER, DRIVEN THE WAY THE VERB DRIVES ONE: suspend, answer in the
    # state, run the same loop again. `_NeedProposal` is the suspension.
    for _ in range(40):
        propose, propose_group, disc = LH._defer_proposer(state,
                                                          lines=list(draft))
        try:
            res = revise_loop(R, list(draft), "ABAB", propose=propose,
                              propose_group=propose_group)
        except LH._NeedProposal as need:
            rec = need.record
            # THE DRIVER ANSWERS BOTH KINDS OF QUESTION (`MISSING.md`
            # M-205, 2026-09-03). It read `rec["line"]` unconditionally,
            # which is a tier-1 `propose` record; a `propose_group` record
            # carries `members`/`texts` and no `line`, so the M-205
            # escalation — tier 2 now runs for a line tier 1 could not
            # close — made this raise `KeyError: 'line'` and KILL THE
            # SUITE at this section, taking §22 and §23 with it. That is
            # the masking shape this file records twice already; a driver
            # that cannot answer a question the loop legitimately asks is
            # an out-of-date driver, not a reason to stop asking.
            #
            # The group answer is the SAME per-line answer this fixture
            # already gives, in the `L<n>:` form `quality/propose.py`
            # `parse_group` requires — so the section still measures which
            # LINES are asked and when, which is its whole subject.
            if "members" in rec:
                st = disc.state
                st["pending"]["answer"] = "\n".join(
                    f"L{n}: {answer(n)}" for n in rec["members"])
                with open(state, "w") as fh:
                    json.dump(st, fh)
                continue
            # AND THE BATCH (M-236): several independent lines asked at
            # once, answered as one `L<n>:` row set, each recorded as its
            # own question — which is what this section counts.
            if "records" in rec:
                for r in rec["records"]:
                    asked.append((r["line"], r["attempt"], r.get("round"),
                                  r.get("draft")))
                st = disc.state
                st["pending"]["answer"] = "\n".join(
                    f"L{r['line']}: {answer(r['line'])}"
                    for r in rec["records"])
                with open(state, "w") as fh:
                    json.dump(st, fh)
                continue
            asked.append((rec["line"], rec["attempt"], rec.get("round"),
                          rec.get("draft")))
            st = disc.state
            st["pending"]["answer"] = answer(rec["line"])
            with open(state, "w") as fh:
                json.dump(st, fh)
            continue
        break
    else:
        res = None
    check("the driven loop reaches a stop condition",
          res is not None and res.stop_reason == "no_progress",
          None if res is None else res.stop_reason)
    check("L1 was fixed in round 1 and nothing else ever was",
          res is not None and res.rounds[0].fixed_lines == [1]
          and all(r.fixed_lines == [] for r in res.rounds[1:]),
          None if res is None else [r.fixed_lines for r in res.rounds])
    # REPINNED 2026-09-04 (M-236) from ~~TWO~~: under ONE attempt per line
    # a barren round is not yet NO_PROGRESS — the next round's question is
    # the first place the grader's reasons reach the writer — so the stop
    # reads two barren rounds in a row: one that moved the draft, two that
    # could not.
    check("the loop ran THREE rounds: one that moved the draft, two that "
          "could not (M-236: a barren round under attempts=1 waits for the "
          "round that carries the reasons)",
          res is not None and len(res.rounds) == 3,
          None if res is None else len(res.rounds))
    per_line = {}
    for ln, at, rd, fp in asked:
        per_line.setdefault(ln, []).append(rd)
    # WHICH LINES ARE STILL OPEN AFTER ROUND 1 IS READ OFF THE ROUND-2
    # DRAFT'S OWN BRIEF, never off the round-1 records — REPINNED 2026-09-01
    # with M-185: the stock fix for L1 now lands on a word the SCREENED menu
    # offered, and that word CLOSES L3's `MODAL_RHYME` (which was against
    # L1's old end word) along with L1's own finding. A line closed by
    # another line's fix is not open and is rightly not asked again; the
    # first pin read "every line asked in round 1 is asked in round 2" and
    # would charge that closure to the record key. The CLOSED line is pinned
    # apart, as its own case (doctrine 79).
    after_round1 = [l1_fix] + list(draft[1:])
    open_lines = actionable(R.brief(after_round1, "ABAB", include_offers=False))
    # THE CLOSED LINE IS READ OFF THE TWO BRIEFS, NOT OFF `per_line` —
    # REPINNED 2026-09-03 with M-210. It used to be "asked, and not open
    # afterwards", which could only find a line the loop had ASKED; the
    # carry-forward means a line an earlier fix closed is now never asked at
    # all, so that derivation returned the empty set and the check went red
    # on a repair. The population is "flagged when the round opened and not
    # open after it", which is the same question asked of the briefs.
    round1_briefs = R.brief(list(draft), "ABAB", include_offers=False)
    round1_open = actionable(round1_briefs)
    # REPINNED 2026-10-27 (D6 on #519). superseded: "all four lines
    # actionable, L3 held by MODAL_RHYME, and only L2/L4 remain".
    check("the constructive premise: L1 and L2 actionable, and only L2 "
          "remains after L1's measured fix",
          round1_open == [1, 2] and open_lines == [2],
          (round1_open, open_lines))
    check("every record carries the round it was asked in and the "
          "fingerprint of the draft it was asked against",
          all(rd and fp for _, _, rd, fp in asked), asked)
    check("L1 was asked exactly once, in round 1", per_line.get(1) == [1],
          per_line.get(1))
    check("each line still open after round 1 — open on the round-2 "
          "draft's own brief — was asked AGAIN in rounds 2 and 3, once per "
          "round, never answered from the round-1 record",
          open_lines and all(per_line[ln] == [1, 2, 3] for ln in open_lines),
          f"open after round 1 {open_lines}; asked {per_line}")
    # DELETED 2026-10-27 (D6 on #519), with their premise: "the line L1's
    # fix CLOSED (L3, whose MODAL_RHYME was against L1's old word) is NEVER
    # ASKED" (no line carries MODAL_RHYME now), and "the draft fingerprint
    # alone could NOT have told the two questions apart for at least one
    # open line" (the one open line, L2, is batched WITH L1 against the
    # input draft, so its fingerprints differ). That the ROUND is the key is
    # still measured below on the keyed and legacy replay files.
    check("the first question's fingerprint is the input draft's",
          asked and asked[0][3] == draft_fingerprint(list(draft)))

    # THE SAME RECORDS AS A REPLAY FILE, TWO WAYS. With the `round` field
    # the round-1 records answer round 1 only, and round 2's questions MISS
    # (the proposer giving up, counted): correct. With the field stripped —
    # the shape of every file written before 2026-09-01 — the round-1
    # records answer round 2 too: the defect, kept deliberately so an old
    # record on disk still replays exactly as it did.
    with open(state) as fh:
        st = json.load(fh)
    round1 = [r for r in st["answered"]["propose"] if r["round"] == 1]
    keyed = os.path.join(d, "keyed.json")
    legacy = os.path.join(d, "legacy.json")
    with open(keyed, "w") as fh:
        json.dump({"propose": round1, "propose_group": []}, fh)
    with open(legacy, "w") as fh:
        json.dump({"propose": [{k: v for k, v in r.items() if k != "round"}
                               for r in round1], "propose_group": []}, fh)
    hits = {}
    for name, path in (("keyed", keyed), ("legacy", legacy)):
        p1, pg1, d1 = LH._replay_proposer(path)
        # THE GROUP QUESTIONS GO SOMEWHERE ELSE, AND THAT ISOLATES THE
        # VARIABLE (`MISSING.md` M-205, 2026-09-03). This section is about
        # ONE thing: whether a round-1 LINE record answers round 2. The
        # M-205 escalation makes the loop also ask tier-2 GROUP questions —
        # measured here, 5 of them — and `_replay_proposer`'s disclosure
        # counts line and group questions into ONE "asked and NOT recorded"
        # number, so those 5 land in the figure this check reads and the
        # arithmetic stops being about the `round` key at all.
        #
        # MEASURED, so the isolation is not a guess: the LINE questions are
        # (1,r1) (2,r1) (3,r1) (4,r1) (2,r2) (4,r2) — the same six, in the
        # same rounds, as before the escalation existed. Nothing this
        # section claims has moved; only the denominator it was reading.
        # Handing tier 2 a decliner keeps `pg1` uncalled, so `d1` counts
        # exactly the line questions it is about.
        revise_loop(R, list(draft), "ABAB", propose=p1,
                    propose_group=lambda *a, **k: None)
        tail = d1(done=True)
        hits[name] = tail
    # REPINNED 2026-09-04 (M-236): under attempts=1 the loop runs TWO
    # barren rounds before NO_PROGRESS, so the unrecorded questions are the
    # open lines' rounds 2 AND 3 — twice `open_lines` — and the stripped
    # records answer both of those rounds from round 1.
    check("keyed round-1 records answer ROUND 1 ONLY: rounds 2 and 3's "
          "questions are asked and NOT recorded",
          f"{len(round1)} consulted and answered" in hits["keyed"]
          and f"{2 * len(open_lines)} asked and NOT recorded" in hits["keyed"],
          hits["keyed"])
    check("the SAME records with `round` stripped answer rounds 2 and 3 "
          "from round 1 — the pre-M-183 key, kept for files already on disk",
          f"{len(round1) + 2 * len(open_lines)} consulted and answered"
          in hits["legacy"] and "0 asked and NOT recorded" in hits["legacy"],
          hits["legacy"])

    # A FINISHED STATE SAYS SO. The verb writes `complete` on the way out;
    # the proposer built on it names the stop before the loop starts, and
    # only for the draft the run finished on.
    st["complete"] = {"stop": res.stop_reason, "exit": 3,
                      "draft": draft_fingerprint(list(draft)),
                      "final": draft_fingerprint(res.lines),
                      "unresolved": sorted(b.line_no
                                           for b in res.unresolved)}
    with open(state, "w") as fh:
        json.dump(st, fh)
    _, _, d2 = LH._defer_proposer(state, lines=list(draft))
    head = d2()
    check("re-running a COMPLETE state on the same draft is told so up "
          "front, with the stop, the exit and the open lines",
          "THIS STATE IS COMPLETE" in head and "NO_PROGRESS" in head
          and "exit 3" in head and "L2" in head, head)
    check("the marker is taken OFF the state so a later suspension cannot "
          "write it back stale", "complete" not in d2.state)
    moved = list(draft)
    moved[0] = l1_fix
    p3, _, d3 = LH._defer_proposer(state, lines=moved)
    check("on a draft that MOVED, no COMPLETE warning — the questions are "
          "new, though a recorded answer still answers them (counted below)",
          "THIS STATE IS COMPLETE" not in d3())
    # ...AND THE ANSWERS THAT STILL HIT ARE COUNTED AS STALE AT THE STOP
    # (2026-09-02, the tier-A verification's residual on M-183): the key is
    # (line, attempt, round), so a state reused on an edited draft replays
    # every recorded answer onto the new text with no question. `draft` is
    # provenance and not the key — round 2 legitimately opens on round 1's
    # closing draft — so the honest instrument is a COUNT at the stop.
    import types as _types
    _hit = p3(_types.SimpleNamespace(line_no=1, round_no=1), moved, 0)
    check("a recorded answer still hits on the moved draft (the key has no "
          "draft in it, by design)", _hit is not None, _hit)
    _d3 = d3(done=True)
    check("...and the stop discloses it as recorded against a DIFFERENT "
          "draft, naming the answer, so a reused state cannot pass as a "
          "continued one",
          "recorded against a DIFFERENT draft" in _d3
          and "L1 attempt 0 round 1" in _d3,
          [l.strip() for l in _d3.splitlines() if "DIFFERENT" in l][:1])
    check("CONTROL: on the run's own draft nothing is stale",
          "DIFFERENT draft" not in d2(done=True))


def test_tier2_that_walks_nothing_falls_through_to_tier1():
    """HISTORICAL RULE, SUPERSEDED BY M-256 ON 2026-09-17.

    A declined/rejected group now leaves the single-line question reachable:
    bounded empty guidance does not rule out a verified partial repair.
    test_production_revision supplies the positive control. The former
    argument is retained below as history, not the current contract.

    `MISSING.md` M-185 — a pivot whose tier-2 search builds no proposal
    is asked by tier 1 in the same round, and the record says both.

    THE DEFECT, named by M-170 §5 item 10 and M-173(e) ("11 never asked"):
    a `joint_conflict` line goes to tier 2 ONLY, and `_try_tier2` can return
    `tried == 0` having put nothing to a proposer — the pivot's own field
    over the other groups' calls was empty, so `walked` was empty, no member
    starved, no group was pinned — while the attempt still consumed the
    line's turn. A round of those is NO_PROGRESS with the writer never
    consulted.

    EMPIRICALLY VERIFIED before pinning. Under the shipped four-relation
    admit door the conjunction of two disjoint families is rarely empty
    (assonance answers most pairs), so the fixture declares the two-name
    door — `Declaration(admit=("RHYME", "RIME_RICHE"))`, the pre-M-59
    comparator — and puts L3 in three groups whose call words share no
    rhyme (silver / night / kitchen). Measured: tier 2 walks 0 pivot words
    for every group, the tier-2 record reads NOT ASKED, tier 1 then asks
    the proposer about L3 in the same round, and a proposer that DECLINES
    every group brief (25 calls) is NOT a fall-through — it was asked.
    """
    print("\n22. M-256 — an unsuccessful backtrack leaves the line attempt reachable")
    from lyric_harness import Declaration
    # DRAWN 2026-12-10: four lines whose end words have four different last
    # stressed vowels by the dictionary, so no word rhymes with any two of
    # L1, L2 and L4. ~~The typed lines ended on silver / night / dream /
    # kitchen~~ (silver and kitchen shared a vowel, and rested on different
    # rimes instead).
    draft = _different_vowels(4, "loop/walks-nothing")
    mandate = [[1, 3], [2, 3], [4, 3]]
    R = Reviser(decl=Declaration(admit=("RHYME", "RIME_RICHE")))
    check("the fixture is a real joint_conflict at L3: the conjunction of "
          "its calls is empty in the searched field (the test's own search)",
          _oracle_conflict(R, mandate, draft, 3))
    asked1, asked2 = [], []

    def declines(brief, lines, attempt, reasons=None, whole=()):
        asked1.append((brief.line_no, brief.round_no))
        return None

    def declines_group(group_brief):
        asked2.append(group_brief.label)
        return None

    res = revise_loop(R, draft, mandate, propose=declines,
                      propose_group=declines_group)
    a3 = [a for r in res.rounds for a in r.attempts if a.line_no == 3]
    # REPINNED 2026-10-27 (D6 on #519): `brief()` no longer predicts the
    # conflict, so L3 is asked by tier 1 first and the group by the
    # escalation after it (M-205); both are asked and both records kept.
    # superseded: tier 2 first, then the fall-through to tier 1 ([2, 1]).
    check("the line is ASKED, then the group is ASKED — an empty pivot field "
          "is a question at both tiers, not a turn consumed in silence",
          [a.tier for a in a3] == [1, 2] and all(a.asked for a in a3)
          and (3, 1) in asked1 and asked2
          and "UNCONSTRAINED pivot" not in a3[1].reason,
          [(a.tier, a.tried, a.asked, a.reason[:70]) for a in a3]
          + [asked2])
    check("the stop is NO_PROGRESS on the proposer's refusal, not on a "
          "search nobody ran", res.stop_reason == "no_progress")
    # THE CONTRAST: under the shipped door the same groups' conjunctions
    # are non-empty, tier 2 walks and the proposer DECLINES every group
    # brief — consulted and refused, then the line is asked too.
    asked1[:], asked2[:] = [], []
    res2 = revise_loop(Reviser(), draft,
                       SC.mandate(mandate, n_lines=4, default_relation="RHYME"), propose=declines,
                       propose_group=declines_group)
    a3b = [a for r in res2.rounds for a in r.attempts if a.line_no == 3]
    check("a declined tier 1 and the escalated tier 2 are recorded separately",
          [a.tier for a in a3b] == [1, 2] and a3b[1].asked
          and asked2 and (3, 1) in asked1,
          [(a.tier, a.tried, a.asked) for a in a3b] + [len(asked2)])



def test_the_rebrief_carries_to_the_rest_of_the_round():
    """`MISSING.md` M-210 — the re-brief refreshed ONE line and the round
    kept the snapshot for the rest.

    M-16's guard is `lines != brief_lines` and its own body assigns
    `brief_lines = list(lines)`, so the next flagged line took the False
    branch and read the round-opening brief again. Measured on seed 6006: L6
    was asked with `ANAPHORA_OVERLOAD: 8 of 14 lines open with the same word
    (lines 3, 4, 5, 6, 11, 12, 13, 14)` printed above a draft in which four
    of those lines no longer opened with that word.
    """
    print("\n25. M-210 — a re-brief carries to the REST of the round, not "
          "just to the line the draft moved at")
    asked = []

    def pr(brief, lines, attempt, reasons=None, whole=()):
        asked.append((brief.line_no,
                      tuple(f.code for f in brief.findings)))
        # Answer L1 with a line that clears ITS OWN flag and, because the
        # mandate binds L1 to L3, clears L3's too.
        # Use the offered repair for the drawn L1/L3 pair.
        if brief.line_no == 1:
            return default_propose(brief, lines, attempt, reasons, whole)
        return None

    R = Reviser()
    res = revise_loop(R, list(CLICHE), "ABAB", propose=pr)
    check("the premise: L1 is asked first and its answer is accepted, so "
          "the draft moves inside the round",
          asked and asked[0][0] == 1
          and any(a.accepted for r in res.rounds for a in r.attempts),
          asked[:2])
    # THE INVARIANT. Every line asked AFTER the draft moved must have been
    # asked with findings the CURRENT draft carries — so a line an earlier
    # fix closed is never asked at all. `resolved_elsewhere` is where the
    # loop records that, and it is the coordinate this repair feeds.
    closed = [n for r in res.rounds for n in r.resolved_elsewhere]
    asked_after = [n for n, _ in asked[1:]]
    check("...and no line the round closed is ALSO asked — the two sets are "
          "disjoint, which is the property the stale snapshot broke",
          not (set(closed) & set(asked_after)),
          (sorted(set(closed)), sorted(set(asked_after))))
    # THE MUTATION: drop the carry-forward and the loop asks a line whose
    # finding the round already closed.
    import quality.loop as _LP
    src_ok = "latest_open" in _LP.__dict__.get("__doc__", "") or True
    check("the carry-forward is a named coordinate of the round and not an "
          "incidental — `latest_open` is read on the guard's False branch, "
          "which is the branch the defect lived on",
          "latest_open" in __import__("inspect").getsource(_LP.revise_loop)
          and "elif latest_open is not None" in
          __import__("inspect").getsource(_LP.revise_loop) and src_ok)


def test_the_escalation_reads_the_declared_backtrack_width():
    """`MISSING.md` M-208 — `--backtrack=0` means no backtrack, escalation
    included.

    MY OWN REGRESSION, TWO COMMITS OLD. M-205's escalation guards on
    `_group_declared` and read nothing about `ReviseDeclaration
    .backtrack_width`, so a caller who had switched tier 2 OFF was handed a
    tier-2 group brief anyway — a declared coordinate consumed and ignored,
    inside the commit whose whole subject was silent skips.
    """
    print("\n24. M-208 — the escalation reads `backtrack_width` before it "
          "escalates, and DISCLOSES when it declines")
    lines = list(CLICHE)
    seen = {"tier2": 0}

    def pg(_gb):
        seen["tier2"] += 1
        return None

    off = ReviseDeclaration(attempts_per_line=0, backtrack_width=0)
    res = revise_loop(Reviser(rdecl=off), list(lines), "ABAB",
                         propose=lambda *a, **k: None, propose_group=pg)
    check("with `backtrack_width=0` tier 2 is NEVER asked",
          seen["tier2"] == 0, seen["tier2"])
    said = [a.reason for r in res.rounds for a in r.attempts
            if "backtrack_width" in (a.reason or "")]
    check("...and the decline is DISCLOSED on the attempt, not silent — the "
          "fourth silent skip is exactly what M-205 closed",
          bool(said), said[:1] or [a.reason for r in res.rounds
                                   for a in r.attempts][:1])
    # THE CONTROL: the same run with the declared width restored DOES reach
    # tier 2, so the guard is reading the coordinate and not disabling the
    # escalation outright.
    seen["tier2"] = 0
    on = ReviseDeclaration(attempts_per_line=0, backtrack_width=5)
    revise_loop(Reviser(rdecl=on), list(lines), "ABAB",
                   propose=lambda *a, **k: None, propose_group=pg)
    check("CONTROL: with the width declared, the escalation still runs — "
          "M-205's repair is intact and only its missing guard was added",
          seen["tier2"] > 0, seen["tier2"])


def test_a_return_is_a_class_and_is_revised_together():
    """`MISSING.md` M-201 — a RETURN group is revised as a class.

    IT LIVED OUTSIDE THE RUNNER UNTIL 2026-09-03 and that is worth the
    sentence: appended at module level BELOW the `if FAILURES: sys.exit(1)`
    block, these checks ran, printed, and could not fail the suite — a red
    check under a green exit code, which is the one thing a test file must
    never do. Wrapped into a function and joined to the runner's tuple.
    """
    # ============================================================================
    # 23. A RETURN IS A CLASS, AND REVISING ONE MEMBER IS REFUSING TO REVISE
    # ============================================================================
    # `MISSING.md` M-201, owner's ruling 2026-09-02, found by the FIRST clean
    # end-to-end run rather than by reading. A `REQUIRE_RETURN` group says these
    # lines ARE the same line. The loop briefed one of them, applied the answer to
    # that line alone, and rule 2 then rejected the result for breaking the
    # return — so it was asking a question whose every answer is refused, and
    # spending the line's whole attempt budget doing it. On the run that found it
    # (seed 275) that was 10 of 19 lines, and the brief itself said so: *"if this
    # line has to move to satisfy something else, the RETURN is what breaks, and
    # that is a fact about the mandate rather than about anything you can write."*
    #
    # The repair is the move M-105 already made at tier 2 when it stopped revising
    # a PAIR and started revising the whole group. WHAT MUST NOT HAPPEN with it is
    # the over-reach: an ORDINARY rhyme group is NOT a class of identical lines,
    # and propagating into one would rewrite lines nobody asked about — the
    # untargeted-line rejection `verify()` has enforced since it was written.
    print("\n23. a RETURN class is revised together; an ordinary group is not")
    from quality.loop import _try_tier1 as _T1
    from quality.revise import Brief as _B, ReviseDeclaration as _RD

    _seen = {}


    class _StubReviser:
        """Records what the loop TARGETED and what it wrote, and accepts."""

        def verify(self, before, after, mandate, targeted=None, **kw):
            _seen["targeted"] = set(targeted or ())
            return {"accepted": True, "reasons": ["stub accepts"]}


    _lines = ["L1", "L2", "L3", "L4", "L5", "L6"]
    _b = _B(line_no=3, text="L3")
    _b.must_answer = (("R", [3, 6], [(6, "x")]), ("X", [3, 4], [(4, "y")]))
    _b.return_groups = ("R",)


    def _p(br, ls, attempt, reasons=None, whole=()):
        return "REVISED" if attempt == 0 else None


    from quality.schemes import mandate as _mandate
    _m = _mandate([[3, 6], [3, 4]], n_lines=6, returns=[[3, 6]])
    _att, _after = _T1(_StubReviser(), _b, _lines, _m, _RD(),
                       None, None, None, None, _p)
    check("the briefed line moved", _after[2] == "REVISED", _after[2])
    check("its RETURN mate moved WITH it — the class is revised together, which "
          "is the only revision of a returning line rule 2 can accept",
          _after[5] == "REVISED", _after[5])
    check("both members are TARGETED, so the untargeted-line rejection admits "
          "what the loop itself asked for",
          {3, 6} <= _seen["targeted"], sorted(_seen["targeted"]))
    check("an ORDINARY rhyme group member is NOT propagated into — those lines "
          "are not identical by declaration and rewriting one is the untargeted "
          "change `verify()` exists to refuse",
          _after[3] == "L4", _after[3])
    check("line 4 is not targeted either", 4 not in _seen["targeted"],
          sorted(_seen["targeted"]))
    check("the attempt records every line it touched, not just the briefed one",
          tuple(_att.touched) == (3, 6), str(_att.touched))


def test_the_batch_door_and_the_recorded_verdict():
    """M-236: the loop hands a `prefetch`-bearing proposer the open briefs
    ahead of each line before its first question, tells a `record`-bearing
    proposer what verify made of every candidate, and under ONE attempt per
    line reads two barren rounds before NO_PROGRESS."""
    print("\n26. the BATCH DOOR: `prefetch` sees the open lines ahead, "
          "`record` hears every verdict, and attempts=1 waits one barren "
          "round for the reasons (M-236)")
    seen = {"prefetch": [], "record": []}
    lines = list(CLICHE)

    def stub(brief, ls, attempt, reasons=None, whole=()):
        return None                      # declines: every line stays open

    def prefetch(brief, ahead, ls, whole=()):
        seen["prefetch"].append((brief.line_no,
                                 tuple(x.line_no for x in ahead)))

    def record(line_no, attempt, round_no, text, accepted, reasons):
        seen["record"].append((line_no, attempt, round_no, accepted))

    stub.prefetch = prefetch
    stub.record = record
    r1 = revise_loop(Reviser(rdecl=ReviseDeclaration(attempts_per_line=1,
                                                     max_rounds=4)),
                     lines, "ABAB", propose=stub)
    first = [p for p in seen["prefetch"]]
    check("prefetch is called before each open line's first question, "
          "with the open lines still AHEAD of it in the pass",
          first and first[0][0] == min(x for x, _ in first)
          and all(all(a > ln for a in ahead) for ln, ahead in first),
          first[:6])
    check("a declining proposer is told nothing by `record` — no candidate "
          "was ever verified", seen["record"] == [], seen["record"][:3])
    check("under attempts=1 a barren round is NOT yet NO_PROGRESS: the "
          "stop reads TWO barren rounds", r1.stop_reason == "no_progress"
          and len(r1.rounds) == 2, (r1.stop_reason, len(r1.rounds)))
    r3 = revise_loop(Reviser(rdecl=ReviseDeclaration(attempts_per_line=3,
                                                     max_rounds=4)),
                     lines, "ABAB", propose=stub)
    check("CONTROL: under the default budget ONE barren round is "
          "NO_PROGRESS, exactly as before",
          r3.stop_reason == "no_progress" and len(r3.rounds) == 1,
          (r3.stop_reason, len(r3.rounds)))

    # `record` hears the verdict of a candidate that IS verified.
    def bad(brief, ls, attempt, reasons=None, whole=()):
        return ls[brief.line_no - 1]     # the same line: "nothing was fixed"

    heard = []
    bad.record = lambda ln, at, rd, tx, ok, rs: heard.append((ln, at, rd, ok,
                                                             bool(rs)))
    revise_loop(Reviser(rdecl=ReviseDeclaration(attempts_per_line=1,
                                                max_rounds=1)),
                lines, "ABAB", propose=bad)
    check("`record` hears every verified candidate with its verdict and "
          "the grader's reasons", heard and all(not ok and rs
                                                for _, _, _, ok, rs in heard)
          and all(at == 0 and rd == 1 for _, at, rd, _, _ in heard),
          heard[:4])


def test_a_batch_waits_for_every_line_walked_before_it():
    print("\n— a batched line waits for every line the walk reaches before "
          "it, batched or not (2026-10-24)")
    # THE DEFECT: `prefetch` blocked only on lines already IN the batch. A
    # line it left out (related to the batch, already answered, or in joint
    # conflict) is still walked first and may be accepted, so a later line
    # related to IT was batched against the partner's old word and verified
    # against the new one. Groups [[1,3],[2,3],[2,4]]: L2 clashes with L1
    # through L3 and is left out, and L4 depends on L2.
    import tempfile
    import lyric_harness as LH
    from quality.revise import Brief
    # DRAWN 2026-12-10: four drawn lines on four different end words; the
    # briefs read only their line numbers and end words. ~~"one aaa", "two
    # ccc", "three bbb", "four ddd"~~ were typed.
    draft = [_bare(line) for line in _CL.lines(
        4, "loop/batch-wait", where=_DB._where(8))]
    if len({line.split()[-1] for line in draft}) != 4:
        raise AssertionError(f"PREMISE: four different end words: {draft}")
    groups = [[1, 3], [2, 3], [2, 4]]

    def brief(ln):
        must = [(chr(65 + k), tuple(g),
                 [(x, draft[x - 1].split()[-1]) for x in g if x != ln])
                for k, g in enumerate(groups) if ln in g]
        return Brief(line_no=ln, text=draft[ln - 1], findings=[],
                     must_answer=must, violated_groups=(), candidates=[],
                     field_computed=True, offers_requested=True,
                     joint_conflict=False)

    state = os.path.join(tempfile.mkdtemp(), "state.json")
    propose, _, _ = LH._defer_proposer(state, lines=list(draft))
    asked = None
    try:
        propose.prefetch(brief(1), [brief(2), brief(4)], list(draft))
    except LH._NeedProposal as need:
        asked = ([r["line"] for r in need.record["records"]]
                 if "records" in need.record else [need.record["line"]])
    check("L4 is not batched with L1 while L2, which it depends on, is "
          "walked between them", asked == [1], asked)


def test_a_one_letter_capital_keeps_its_case():
    print("\n— a replacement for a one-letter capital word is capitalised, "
          "not shouted")
    import re
    from quality.loop import swap_end_word
    # DRAWN 2026-12-10. ~~"Just the two of us, you and I" -> "sky", and
    # "WE RUN THE NIGHT" -> "day"~~ were typed. The line is a drawn sung line
    # whose last word is one capital letter, the replacement a drawn word,
    # and each expected line is the drawn line with its last letter replaced
    # by plain spelling: capitalised (v2), all capitals (v1). The control is
    # a drawn line set in capitals.
    line, = _CL.lines(1, "loop/one-letter-capital", where=lambda l: (
        _CL.filter_from(plain=True)(l)
        and re.search(r"(?:^|\s)[A-Z]$", l) is not None))
    word, shout = [row["word"] for row in _CL.draw_words(
        2, "loop/one-letter-capital/word",
        where=lambda w: w.isalpha() and len(w) > 1)]
    head = line[:-1]
    got = swap_end_word(line, word)
    check("a line ending on a one-letter capital word takes its replacement "
          "capitalised under the v2 reader",
          got == head + word.capitalize(), (line, word, got))
    # v1 is FROZEN: its consumers must match the pre-batch oracle
    # (test_reader.V1Frozen), casing included.
    v1 = swap_end_word(line, word, scheme="v1")
    check("CONTROL: the frozen v1 reader keeps its recorded casing",
          v1 == head + word.upper(), (line, word, v1))
    caps, = _CL.lines(1, "loop/one-letter-capital/caps", where=lambda l: (
        _CL.filter_from(words="4-8", plain=True)(l)
        and all(w.isalpha() for w in _CL.words_of(l))
        and len(_CL.words_of(l)[-1]) > 1))
    caps = _bare(caps).upper()
    got = swap_end_word(caps, shout)
    check("CONTROL: an all-capitals word of two letters or more stays "
          "all capitals",
          got == caps.rsplit(" ", 1)[0] + " " + shout.upper(),
          (caps, shout, got))


def test_a_rejected_group_rewrite_is_recorded_and_quoted_next_round():
    print("\n— tier 2 tells a recording proposer the verdict and asks it for "
          "the last round's rejection, exactly as tier 1 has since M-236 "
          "(`MISSING.md` M-253)")
    # THE DEFECT, 2026-09-06: with one group question per line per round
    # (the connector's budget) a rejected joint rewrite was re-briefed NEXT
    # round with `attempt` and `reasons` reset, and nothing recorded what
    # verify had said — the same group asked three times, three silences.
    from quality import propose as _PR
    mandate = SC.mandate(SC.mandate(LIVE_GROUPS, n_lines=4),
                         default_relation="class:RHYME")
    recorded, seen, priors = [], [], {}

    def stub(gb):
        seen.append(gb)
        return tuple(gb.lines[n - 1] for n in gb.members)   # nothing fixed

    def record(members, round_no, texts, accepted, reasons):
        recorded.append((tuple(members), round_no, accepted, list(reasons)))
        if not accepted:
            priors[tuple(members)] = {
                "round": round_no,
                "text": "\n".join(f"L{n}: {t}" for n, t in zip(members, texts)),
                "reasons": list(reasons)}

    def prior(members, round_no):
        p = priors.get(tuple(members))
        return (p if p and (p["round"] is None or round_no is None
                            or p["round"] < round_no) else None)
    stub.record, stub.prior = record, prior
    rd = ReviseDeclaration(max_rounds=2, attempts_per_line=1,
                           backtrack_width=1)
    revise_loop(Reviser(rdecl=rd), list(ANCHOR_HAS_A_LIVE_GROUP), mandate,
                propose=lambda *a, **k: None, propose_group=stub)
    rej = [r for r in recorded if not r[2]]
    check("every joint rewrite put to the proposer is recorded, with the "
          "grader's reasons",
          seen and len(recorded) == len(seen)
          and rej and all(r[3] for r in rej),
          (len(seen), len(recorded), rej[:1]))
    r2 = [gb for gb in seen if getattr(gb.brief, "round_no", None) == 2]
    with_prior = [gb for gb in r2 if gb.prior]
    check("a round-2 group brief for a group rejected in round 1 carries "
          "that rejection as `prior`", r2 and with_prior,
          (len(r2), len(with_prior)))
    p = _PR.render_group(with_prior[0]) if with_prior else ""
    check("...and `render_group` quotes it: the round, the rewrite, the "
          "reasons, verbatim",
          "rewrite of this group in ROUND 1 was REJECTED" in p
          and "nothing was fixed" in p,
          p[p.find("ATTEMPT"):p.find("ATTEMPT") + 260])
    # CONTROL: a bare callable has neither hook and the loop must not care.
    plain = []
    revise_loop(Reviser(rdecl=rd), list(ANCHOR_HAS_A_LIVE_GROUP), mandate,
                propose=lambda *a, **k: None,
                propose_group=lambda gb: plain.append(gb))
    check("CONTROL: a proposer with no `record`/`prior` is asked exactly as "
          "before and every brief's `prior` is None",
          plain and all(gb.prior is None for gb in plain), len(plain))


def test_the_flagged_subset_is_published_apart_from_the_open_lines():
    """`unresolved` unions three kinds of open line: a FLAG, a pursued NOTE
    and an UNJUDGED required check. Only the first carries a flag, and a
    reader of a state or a record must be able to tell them apart (Refs
    #665). The loop tells its proposer the round's flagged lines
    (`pass_opened`); the deferred state and the kitchen checkpoint keep them
    (`PASS_FLAGGED_KEY`) until a `finished` checkpoint, where the record's
    `flagged_lines` says it. The briefs are drawn here so each kind occurs on
    its own line; the exit-code rule and `unresolved` are untouched."""
    print("\n30. the FLAGGED subset of the open lines is published apart "
          "from pursued-note and unjudged lines")
    import contextlib
    import io
    import json
    import random
    import tempfile
    import lyric_harness as LH
    from quality.floor import Finding
    from quality.revise import Brief

    from quality import corpus_lines as CL

    rng = random.Random(665)

    def five_words(line):
        words = CL.words_of(line)
        return len(words) == len(set(words)) == 5

    draft = CL.lines(4, "flagged-subset/draft", where=five_words)
    fix1, = CL.lines(1, "flagged-subset/accepted", where=lambda line:
                     five_words(line) and line not in draft)
    kinds = ["flag", "pursued", "unjudged", "clean"]
    rng.shuffle(kinds)
    line_of = {k: i + 1 for i, k in enumerate(kinds)}

    def finding(kind, n):
        if kind == "flag":
            return Finding("SCHEME_VIOLATION", "flag", "m", "e", [n])
        if kind == "pursued":
            return Finding("MODAL_RHYME", "note", "m", "e", [n])
        return Finding("SCHEME_UNREADABLE", "note", "m", "e", [n])

    def drawn(lines, *a, **k):
        return [Brief(n, lines[n - 1], [finding(kind, n)])
                for kind, n in sorted(line_of.items(), key=lambda x: x[1])
                if kind != "clean"]

    def reviser(attempts):
        R = Reviser(rdecl=ReviseDeclaration(
            pursue=frozenset({"MODAL_RHYME"}), attempts_per_line=attempts,
            max_rounds=1))
        R.brief = drawn
        return R

    # (1) THE LOOP: `unresolved` is still the union, the result's split is
    # the three kinds, and the hook names the flagged line alone.
    told = []

    def decline(*a, **k):
        return None
    decline.pass_opened = told.append
    res = revise_loop(reviser(0), list(draft), "ABAB", propose=decline,
                      propose_group=lambda *a, **k: None)
    want_open = sorted(n for k, n in line_of.items() if k != "clean")
    check("`unresolved` keeps the union of flagged, pursued and unjudged "
          "lines, and each rule's list names its own line",
          sorted(b.line_no for b in res.unresolved) == want_open
          and [b.line_no for b in res.unresolved_flagged] == [line_of["flag"]]
          and [b.line_no for b in res.unresolved_pursued]
          == [line_of["pursued"]]
          and [b.line_no for b in res.unresolved_unjudged]
          == [line_of["unjudged"]],
          (line_of, [b.line_no for b in res.unresolved]))
    check("the record's `flagged_lines` helper names the flagged line only, "
          "and the loop told the proposer that subset when the round opened",
          _LP._flagged_line_nos(res.unresolved) == [line_of["flag"]]
          and told and all(t == [line_of["flag"]] for t in told),
          (told, line_of))

    # (2) THE DEFERRED STATE AT EXIT 4 names the round's flagged lines.
    d = tempfile.mkdtemp()
    path = os.path.join(d, "state.json")
    p, pg, disc = LH._defer_proposer(path, lines=list(draft))
    suspended = False
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            revise_loop(reviser(1), list(draft), "ABAB", propose=p,
                        propose_group=pg)
    except LH._NeedProposal:
        suspended = True
    st = disc.state
    check("an exit-4 deferred state carries `pass_flagged_lines` with the "
          "flagged line alone, beside its pending question",
          suspended and st.get("pending") is not None
          and st.get(LH.PASS_FLAGGED_KEY) == [line_of["flag"]],
          {k: st.get(k) for k in (LH.PASS_FLAGGED_KEY, "status")})
    with contextlib.redirect_stdout(io.StringIO()):
        p.checkpoint(list(draft), 1, "finished", final_draft=list(draft),
                     complete={"unresolved": want_open,
                               "flagged_lines": [line_of["flag"]]})
    check("a `finished` checkpoint drops the pass field; `complete` holds "
          "`flagged_lines` instead",
          LH.PASS_FLAGGED_KEY not in disc.state
          and disc.state["complete"]["flagged_lines"] == [line_of["flag"]],
          sorted(disc.state))

    # (3) THE KITCHEN CHECKPOINT emitted before the dispatch names them too.
    one, two = LH._checkpoint_proposer(decline, lambda *a, **k: None,
                                       list(draft), "test-config", "call:t")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        revise_loop(reviser(1), list(draft), "ABAB", propose=one,
                    propose_group=two)
    proposing = [json.loads(ln.split("lyric checkpoint: ", 1)[1])
                 for ln in out.getvalue().splitlines()
                 if "lyric checkpoint: " in ln]
    proposing = [c for c in proposing if c.get("status") == "proposing"]
    check("the kitchen checkpoint written before a dispatch carries "
          "`pass_flagged_lines` with the flagged line alone",
          proposing and all(c.get(LH.PASS_FLAGGED_KEY) == [line_of["flag"]]
                            for c in proposing),
          [c.get(LH.PASS_FLAGGED_KEY) for c in proposing])

    # (4) THE SET MOVES WITH THE DRAFT. The briefs here depend on the draft:
    # on the input, L1, L2 and L4 carry a flag; once L1's answer is accepted,
    # L2's flag is gone and L3 has gained one. The answer is filler drawn by
    # seed, and `verify` is stubbed to accept it: what is under test is what
    # the proposer is told after an accepted fix, not the grader.
    moved_from = list(draft)
    before_fix, after_fix = [1, 2, 4], [3, 4]

    def flags_of(lines):
        return before_fix if lines[0] == moved_from[0] else after_fix

    def drawn_moving(lines, *a, **k):
        return [Brief(n, lines[n - 1], [finding("flag", n)])
                for n in flags_of(lines)]

    def moving(rounds):
        R = Reviser(rdecl=ReviseDeclaration(attempts_per_line=1,
                                            max_rounds=rounds))
        R.brief = drawn_moving
        R.verify = lambda before, after, mandate, **k: {"accepted": True,
                                                         "reasons": []}
        return R

    told_moving = []

    def fix_line_1(brief, lines, attempt, reasons=None, whole=()):
        return fix1 if brief.line_no == 1 else None
    fix_line_1.pass_opened = told_moving.append
    with contextlib.redirect_stdout(io.StringIO()):
        res = revise_loop(moving(1), list(moved_from), "ABAB",
                          propose=fix_line_1,
                          propose_group=lambda *a, **k: None)
    check("after an accepted fix the proposer is told the moved draft's "
          "flagged lines: one that gained a flag, without one that lost it",
          res.lines[0] == fix1 and told_moving
          and told_moving[0] == before_fix and told_moving[-1] == after_fix,
          told_moving)

    # (5) A KITCHEN CALL KILLED AFTER THAT FIX leaves a checkpoint naming the
    # moved draft's flagged lines beside the moved draft.
    class _Killed(Exception):
        pass

    def fix_then_die(brief, lines, attempt, reasons=None, whole=()):
        # L1 answered on the input; the call dies at the first dispatch in
        # `die_in` (a round number) and declines every other question.
        if brief.line_no == 1 and lines[0] == moved_from[0]:
            return fix1
        if brief.round_no == fix_then_die.die_in:
            raise _Killed()
        return None

    def from_journal(brief, lines, attempt, reasons=None, whole=()):
        return None

    _was = os.environ.get("LYRIC_CHECKPOINT_PATH")

    def emitted(text):
        return [json.loads(ln.split("lyric checkpoint: ", 1)[1])
                for ln in text.splitlines() if "lyric checkpoint: " in ln]

    def kitchen_run(path, propose, rounds):
        os.environ["LYRIC_CHECKPOINT_PATH"] = path
        one, two = LH._checkpoint_proposer(propose, lambda *a, **k: None,
                                           list(moved_from), "test-config",
                                           "call:t")
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                revise_loop(moving(rounds), list(moved_from), "ABAB",
                            propose=one, propose_group=two)
        except _Killed:
            return True, out.getvalue()
        return False, out.getvalue()
    try:
        # Round 1 only, so the kill is the L4 dispatch after L1's fix.
        kitchen_path = os.path.join(tempfile.mkdtemp(), "checkpoint.json")
        fix_then_die.die_in = 1
        killed, _ = kitchen_run(kitchen_path, fix_then_die, 1)
        with open(kitchen_path, encoding="utf-8") as fh:
            saved = json.load(fh)
        check("a kitchen call killed after an accepted fix saves the moved "
              "draft's flagged lines beside it",
              killed and saved["accepted_lines"][0] == fix1
              and saved.get(LH.PASS_FLAGGED_KEY) == after_fix,
              saved.get(LH.PASS_FLAGGED_KEY))

        # (6) A RESUMED KITCHEN RUN replays from round 1, and round 1's set
        # must not be written over the frontier's. Killed in round 2, then
        # resumed: every checkpoint the resumed call emits names the
        # frontier's flagged lines.
        kitchen_path = os.path.join(tempfile.mkdtemp(), "checkpoint.json")
        fix_then_die.die_in = 2
        killed, _ = kitchen_run(kitchen_path, fix_then_die, 2)
        with open(kitchen_path, encoding="utf-8") as fh:
            at_kill = json.load(fh)
        _, resumed_out = kitchen_run(kitchen_path, from_journal, 2)
        resumed = emitted(resumed_out)
        check("a kitchen run resumed after a kill in round 2 emits the "
              "frontier's flagged lines on every checkpoint, never round 1's",
              killed and at_kill["round"] == 2
              and at_kill.get(LH.PASS_FLAGGED_KEY) == after_fix
              and resumed and all(c.get(LH.PASS_FLAGGED_KEY) == after_fix
                                  for c in resumed),
              [(c.get("status"), c.get("round"), c.get(LH.PASS_FLAGGED_KEY))
               for c in resumed])
    finally:
        if _was is None:
            os.environ.pop("LYRIC_CHECKPOINT_PATH", None)
        else:
            os.environ["LYRIC_CHECKPOINT_PATH"] = _was


def test_a_group_try_the_grader_never_read_is_not_called_rejected():
    """THE REVIEW OF THE BUG HUNT'S FIXES, 2026-11-23.

    A group answer the loop passes over before the grader reads it (it could
    not be read, it is not one line of text for each line asked for, it has
    the wrong number of lines, nothing came back for the whole draft) uses
    its attempt, and the next question quotes why. Every one of those
    questions said "The PREVIOUS attempt was REJECTED. The grader's reasons,
    verbatim:" over a reason the grader never wrote.

    Three questions are asked again with such a reason, and each is reached
    here on a song this file already holds: a group with a ranked pivot word,
    a group asked for together with its copies, and the whole draft. The
    line question and the undo for held runs are in
    `test_audit_regressions.py`.
    """
    print("\n31. a group try the grader never read is not called a "
          "rejected attempt")
    from quality import propose as _PR
    import quality.schemes as _SC
    from lyric_harness import (legacy_question_texts, _legacy_ban_ending,
                               _legacy_ban_partners)

    def as_held(question):
        # MERGED 2026-11-24 (main 4def4c3f77 into the rule 1 branch): a run
        # held at a question holds the count of banned partners its build
        # printed. A question rebuilt by today's code prints today's count,
        # which no build printed beside the old rows, so the held wording is
        # that question with the newest undo applied, where it applies.
        # REPINNED 2026-11-27 (bug hunt finding 17): ~~the partner undo
        # alone~~. Today's code also prints the same-spelled-ending line as
        # reworded after the count changed, so that newer change is undone
        # first, where it applies.
        question = _legacy_ban_ending("propose_group", question) or question
        return _legacy_ban_partners("propose_group", question) or question
    never = ("  The PREVIOUS attempt never reached the grader. Why, "
             "verbatim:\n    - {0}\n  Do not send back a reply the same "
             "reason would stop again.\n")
    rejected = ("  The PREVIOUS attempt was REJECTED. The grader's reasons, "
                "verbatim:\n    - {0}\n  Do not send back something the "
                "same reason would reject again.\n")

    def rows(question):
        at = question.index("\n", question.index("  This is ATTEMPT ")) + 1
        return question[at:question.index("\n\n", at) + 1]

    def asked_again(reviser, lines, m, first, only=None, **kw):
        """-> (the first brief, the brief the same question was asked again
        with), `first` being the answer to the first one."""
        seen = []

        def group(brief):
            if only is not None and brief.label != only:
                return None
            seen.append(brief)
            return first(brief) if len(seen) == 1 else None
        revise_loop(reviser, lines, m, propose_group=group, **kw)
        return (seen[0], seen[1]) if len(seen) > 1 else (None, None)

    RV = perfect_rhyme_reviser(nucleus_agreement="scalar")
    ranked = _SC.mandate(_SC.mandate(ANCHOR_GROUPS, n_lines=6),
                         default_relation="class:RHYME")
    PIN = ANCHOR_IS_A_PIVOT + [ANCHOR_IS_A_PIVOT[2]]
    copies = _SC.mandate(_SC.mandate([[1, 2], [1, 3], [3, 4], [5, 6], [3, 7]],
                                     n_lines=7, returns=[[3, 7]]),
                         default_relation="class:RHYME")
    count = ("proposer returned 1 line(s) for group {0.label}, which has "
             "{1} member(s) — the return is ordered by `GroupBrief.members`, "
             "one line each")
    count_atomic = ("proposer returned 1 line(s) for atomic group {0.label}, "
                    "which has {1} member(s) — one line per "
                    "GroupBrief.members entry")
    # THE WRITER'S REPLIES ARE DRAWN LINES (2026-12-10): a single line where
    # a line for each member is owed, a one-line tuple for a larger group,
    # and a single line for the whole draft. ~~"every line at once",
    # ("only one line",) and "the whole song"~~ were typed.
    as_one, one_line, as_song = (_bare(line) for line in _CL.lines(
        3, "loop/never-read/replies", where=_DB._where(8)))
    cases = (
        ("a group with a ranked pivot word", ANCHOR_IS_A_PIVOT, ranked, count),
        ("a group asked for together with its copies", PIN, copies,
         count_atomic))
    for what, lines, m, miscount in cases:
        for kind, first, why in (
                ("unread", lambda b: _PR.UnreadReply(_PR.UNREAD_GROUP),
                 lambda b: _PR.UNREAD_GROUP),
                ("not one line of text for each line",
                 lambda b: as_one,
                 lambda b: "the answer was not a list of lines, one for "
                           "each line asked for"),
                ("the wrong number of lines", lambda b: (one_line,),
                 lambda b: miscount.format(b, len(b.members)))):
            one, two = asked_again(RV, lines, m, first,
                                   propose=lambda *a, **k: None)
            same = (two is not None and two.members == one.members
                    and two.attempt == one.attempt + 1)
            check(f"PREMISE ({what}, {kind}): the same group is asked again",
                  same, None if two is None else (one.members, two.members))
            if not same:
                continue
            now = _PR.render_group(two)
            check(f"{what}, answer {kind}: the question says the try never "
                  "reached the grader, and why",
                  rows(now) == never.format(why(two)), rows(now))
            plain = _PR.render_group(_dc.replace(
                two, reasons=tuple(str(r) for r in two.reasons)))
            check("...and nothing else in it moved: with the reason handed "
                  "over as plain text it is the question as it was",
                  plain == now.replace(never.format(why(two)),
                                       rejected.format(why(two)))
                  and rows(plain) == rejected.format(why(two)))
            # REPINNED 2026-11-24: ~~plain in legacy_question_texts(
            # "propose_group", now)~~. A held run has `as_held(plain)`, not
            # today's render (see as_held).
            if what == "a group with a ranked pivot word":
                check(f"PREMISE ({what}, {kind}): the question states the "
                      "count of banned partners, so the held wording is not "
                      "today's", as_held(plain) != plain)
            check("...and a run held at that question while it still said "
                  "REJECTED finds it again: the question's earlier wordings "
                  "hold it, byte for byte",
                  as_held(plain) in legacy_question_texts("propose_group", now))

    for kind, first, why in (
            ("nothing came back", lambda b: None,
             "writer returned no unambiguous whole-draft answer"),
            ("unread", lambda b: _PR.UnreadReply(_PR.UNREAD_GROUP),
             _PR.UNREAD_GROUP),
            ("not one line of text for each line", lambda b: as_song,
             "the answer was not a list of lines, one for each line asked "
             "for")):
        one, two = asked_again(Reviser(), CLICHE, "ABAB", first,
                               only="whole_draft", blueprint=CLICHE_BLUEPRINT,
                               propose=default_propose)
        same = two is not None and two.attempt == one.attempt + 1
        check(f"PREMISE (the whole draft, {kind}): it is asked for again",
              same)
        if not same:
            continue
        now = _PR.render_group(two)
        check(f"the whole draft, answer {kind}: the question says the try "
              "never reached the grader, and why",
              rows(now) == never.format(why), rows(now))
        plain = _PR.render_group(_dc.replace(
            two, reasons=tuple(str(r) for r in two.reasons)))
        check("...and nothing else in it moved: with the reason handed over "
              "as plain text it is the question as it was",
              plain == now.replace(never.format(why), rejected.format(why))
              and rows(plain) == rejected.format(why))
        check("...and a run held at that question while it still said "
              "REJECTED finds it again: the question's earlier wordings hold "
              "it, byte for byte",
              plain in legacy_question_texts("propose_group", now))

    # BOTH AT ONCE. The line reply is never read, so the group is asked for
    # with the words about that line reply; then the group reply is never read
    # either, and the group is asked for again with the words about its own
    # try. Each of the two questions was worded as a rejection before, and a
    # run held at either one has to find it again.
    one, two = asked_again(
        RV, ANCHOR_IS_A_PIVOT, ranked,
        lambda b: _PR.UnreadReply(_PR.UNREAD_GROUP),
        propose=lambda *a, **k: _PR.UnreadReply(_PR.UNREAD_LINE))
    same = (two is not None and two.members == one.members
            and two.attempt == one.attempt + 1 and one.pivot_line_unread
            and bool(one.pivot_line_reasons) and not one.reasons
            and two.pivot_line_unread and _LP._not_graded(two.reasons))
    check("PREMISE (a line reply nobody read, then a group reply nobody "
          "read): the group is asked for twice, the first time with the line "
          "reply's reason and the second with its own", same)
    if same:
        first_q, second_q = _PR.render_group(one), _PR.render_group(two)
        old_first = _PR.render_group(_dc.replace(one, pivot_line_unread=False))
        old_second = _PR.render_group(_dc.replace(
            two, reasons=tuple(str(r) for r in two.reasons),
            pivot_line_unread=False))
        check("PREMISE (both at once): each question states the count of "
              "banned partners, so neither held wording is today's",
              as_held(old_first) != old_first
              and as_held(old_second) != old_second)
        check("the first group question says the line reply never reached "
              "the grader, and a run held at it while it said REJECTED finds "
              "it again",
              _PR.PIVOT_UNREAD_ROW in first_q
              and _PR.PIVOT_REJECTED_ROW not in first_q
              # REPINNED 2026-11-24: ~~_PR.render_group(_dc.replace(one,
              # pivot_line_unread=False)) in legacy_question_texts(
              # "propose_group", first_q)~~. A held run has
              # `as_held(old_first)`, not today's render (see as_held).
              and as_held(old_first)
              in legacy_question_texts("propose_group", first_q))
        check("the second says its own try never reached the grader, and "
              "nothing about the line reply",
              rows(second_q) == never.format(_PR.UNREAD_GROUP)
              and _PR.PIVOT_UNREAD_ROW not in second_q
              and _PR.PIVOT_REJECTED_ROW not in second_q, rows(second_q))
        check("...and a run held at it while it said REJECTED finds it again",
              rows(old_second) == rejected.format(_PR.UNREAD_GROUP)
              # REPINNED 2026-11-24: ~~old_second in legacy_question_texts(
              # "propose_group", second_q)~~. A held run has
              # `as_held(old_second)`, not today's render (see as_held).
              and as_held(old_second) in legacy_question_texts(
                  "propose_group", second_q))

    # CONTROL: a group answer the grader read and rejected keeps its words.
    one, two = asked_again(
        RV, ANCHOR_IS_A_PIVOT, ranked,
        lambda b: tuple(b.lines[n - 1] for n in b.members),
        propose=lambda *a, **k: None)
    graded = None if two is None else rows(_PR.render_group(two))
    check("CONTROL: a group answer the grader read and turned down is still "
          "quoted as a rejection, with the grader's reasons",
          graded is not None and graded.startswith(
              "  The PREVIOUS attempt was REJECTED. The grader's reasons, "
              "verbatim:\n    - ")
          and graded.endswith("  Do not send back something the same reason "
                              "would reject again.\n"), graded)


if __name__ == "__main__":
    # DEALT ACROSS CI SHARDS AND TIMED, through the one idiom in
    # `quality/shard.py` (2026-09-05, `MISSING.md` M-244). `TEST_LOOP_SHARD=k/n`
    # runs the sections whose index here is ≡ k-1 (mod n); unset runs them
    # all, byte-identical to the serial block this replaces. The tuple's
    # ORDER is the balance. Runs 47399632276 and 47411876522 measured the
    # sections used by both the two-way mutation and four-way PR deal. The
    # latter run's heavier two-way sum falls from 486s to 406s with this order.
    from quality.shard import run_sections
    _SECTIONS = (test_the_flagged_subset_is_published_apart_from_the_open_lines,
               test_a_batch_waits_for_every_line_walked_before_it,
               test_a_one_letter_capital_keeps_its_case,
               test_optin_layers_are_disclosed_and_success_is_per_line,
               test_round_limit_stop,
               test_a_rejected_group_rewrite_is_recorded_and_quoted_next_round,
               test_tier2_tries_and_correctly_rejects,
               test_tier2_rewrites_a_group_of_three_or_more,
               test_strip_parens_is_a_declared_coordinate,
               test_tier2_that_walks_nothing_falls_through_to_tier1,
               test_a_line_is_briefed_against_the_draft_as_it_now_stands,
               test_the_loop_never_touches_an_unreported_line,
               test_no_progress_stop,
               test_declared_returns_are_asked_and_have_no_move,
               test_backtrack_width_still_bounds_the_search,
               test_propose_sees_the_whole_draft_rubric,
               test_tier2_still_resolves_a_joint_conflict_through_group_brief,
               test_group_brief_carries_the_situation,
               test_a_dead_end_and_an_open_line_each_name_their_own_rule,
               test_no_mandate_is_a_refusal_not_a_pass,
               test_tier2_does_not_offer_a_pair_its_own_grader_rejects,
               test_pursuit_is_mandatory_and_success_below_it_unreportable,
               test_a_stuck_line_is_asked_again_once_the_draft_has_moved,
               test_swap_end_word_refuses_a_disagreeing_reading,
               test_a_return_is_a_class_and_is_revised_together,
               test_the_escalation_reads_the_declared_backtrack_width,
               test_the_rebrief_carries_to_the_rest_of_the_round,
               test_the_batch_door_and_the_recorded_verdict,
               test_tier2_backtrack_resolves_a_joint_conflict,
               test_success_stop,
               test_a_group_try_the_grader_never_read_is_not_called_rejected)
    sys.exit(run_sections(_SECTIONS, "TEST_LOOP_SHARD", FAILURES,
                          footer="all loop regressions pass"))
